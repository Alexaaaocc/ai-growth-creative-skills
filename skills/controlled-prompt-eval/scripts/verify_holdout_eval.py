#!/usr/bin/env python3
"""Deterministic Scientific Prompt & Rule Evaluation Verifier.

Enforces:
1. Single-variable change per trial (len(changed_variables) == 1).
2. Strict disjointness between induction/training cases and blind holdout cases:
   - Exact case_id disjointness
   - Normalized SHA-256 prompt_input hash disjointness
   - Token-level Jaccard near-duplicate check (>= 0.85 flags paraphrase leakage)
3. Win / Neutral / Regression delta calculation across induction and blind holdout sets.
4. Hard freeze gate: blocks rule freeze if confounded, leaked, holdout count < 3, regressions > 0, or wins == 0.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Dict, List, Set, Tuple


def normalize_prompt(text: str) -> str:
    lowered = text.strip().lower()
    lowered = re.sub(r"\s+", " ", lowered)
    return lowered


def sha256_short(text: str) -> str:
    norm = normalize_prompt(text)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def token_set(text: str) -> Set[str]:
    return set(re.findall(r"[a-z0-9_]+", text.lower()))


def jaccard_similarity(a: Set[str], b: Set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def audit_leakage(
    induction_cases: List[Dict[str, str]],
    holdout_cases: List[Dict[str, str]],
    near_dup_threshold: float = 0.85,
) -> Tuple[List[str], List[Dict[str, str]]]:
    leakage_errors: List[str] = []
    hash_manifest: List[Dict[str, str]] = []

    ind_by_id: Dict[str, str] = {}
    ind_by_hash: Dict[str, str] = {}
    ind_tokens: Dict[str, Set[str]] = {}

    for c in induction_cases:
        cid = str(c["case_id"])
        txt = str(c["prompt_input"])
        h = sha256_short(txt)
        ind_by_id[cid] = txt
        ind_by_hash[h] = cid
        ind_tokens[cid] = token_set(txt)
        hash_manifest.append({"split": "induction", "case_id": cid, "sha256_16": h})

    seen_holdout_hashes: Dict[str, str] = {}
    for c in holdout_cases:
        cid = str(c["case_id"])
        txt = str(c["prompt_input"])
        h = sha256_short(txt)
        hash_manifest.append({"split": "blind_holdout", "case_id": cid, "sha256_16": h})

        if cid in ind_by_id:
            leakage_errors.append(f"Case ID overlap: '{cid}' appears in both induction and blind_holdout.")
        if h in ind_by_hash:
            leakage_errors.append(
                f"Exact SHA-256 input leakage: holdout '{cid}' matches induction '{ind_by_hash[h]}' (hash={h})."
            )
        if h in seen_holdout_hashes:
            leakage_errors.append(
                f"Duplicate holdout case: '{cid}' duplicates holdout '{seen_holdout_hashes[h]}' (hash={h})."
            )
        seen_holdout_hashes[h] = cid

        htoks = token_set(txt)
        for ind_id, itoks in ind_tokens.items():
            sim = jaccard_similarity(htoks, itoks)
            if sim >= near_dup_threshold and h not in ind_by_hash:
                leakage_errors.append(
                    f"Paraphrase leakage: holdout '{cid}' has {sim:.2f} token Jaccard similarity with induction '{ind_id}' (>= {near_dup_threshold:.2f})."
                )

    return leakage_errors, hash_manifest


def tally_deltas(
    expected_ids: List[str], score_map: Dict[str, Dict[str, float]]
) -> Dict[str, object]:
    wins = 0
    neutrals = 0
    regressions = 0
    missing: List[str] = []
    regressed_ids: List[str] = []
    net_delta = 0.0

    for cid in expected_ids:
        if cid not in score_map:
            missing.append(cid)
            continue
        pair = score_map[cid]
        base = float(pair["baseline"])
        cand = float(pair["candidate"])
        diff = cand - base
        net_delta += diff
        if diff > 1e-9:
            wins += 1
        elif diff < -1e-9:
            regressions += 1
            regressed_ids.append(cid)
        else:
            neutrals += 1

    evaluated_n = len(expected_ids) - len(missing)
    mean_delta = (net_delta / evaluated_n) if evaluated_n > 0 else 0.0
    return {
        "wins": wins,
        "neutrals": neutrals,
        "regressions": regressions,
        "regressed_case_ids": regressed_ids,
        "missing_case_ids": missing,
        "mean_score_delta": round(mean_delta, 3),
    }


def verify_log(
    payload: Dict[str, object], min_holdout: int = 3, near_dup_threshold: float = 0.85
) -> Dict[str, object]:
    induction_cases = list(payload.get("induction_cases", []))
    holdout_cases = list(payload.get("blind_holdout_cases", []))
    trials = list(payload.get("trials", []))

    leakage_errors, hash_manifest = audit_leakage(
        induction_cases, holdout_cases, near_dup_threshold=near_dup_threshold
    )
    ind_ids = [str(c["case_id"]) for c in induction_cases]
    hold_ids = [str(c["case_id"]) for c in holdout_cases]

    trial_reports: List[Dict[str, object]] = []
    approved_trials: List[str] = []

    for t in trials:
        tid = str(t["trial_id"])
        parent = str(t.get("parent_version", payload.get("baseline_version", "v0")))
        changed_vars = list(t.get("changed_variables", []))
        rule_summary = str(t.get("rule_summary", ""))

        ind_tally = tally_deltas(ind_ids, t.get("induction_scores", {}))
        hold_tally = tally_deltas(hold_ids, t.get("holdout_scores", {}))

        block_reasons: List[str] = []
        gate_code = "FREEZE_APPROVED"

        if len(changed_vars) != 1:
            gate_code = "BLOCKED_CONFOUNDED"
            block_reasons.append(
                f"Changed {len(changed_vars)} variables ({', '.join(changed_vars) or 'none'}); scientific isolation requires exactly 1."
            )
        if leakage_errors:
            if gate_code == "FREEZE_APPROVED":
                gate_code = "BLOCKED_DATA_LEAKAGE"
            block_reasons.extend(leakage_errors)
        if len(hold_ids) < min_holdout or hold_tally["missing_case_ids"]:
            if gate_code == "FREEZE_APPROVED":
                gate_code = "BLOCKED_HOLDOUT_LT_3"
            block_reasons.append(
                f"Evaluated {len(hold_ids) - len(hold_tally['missing_case_ids'])} blind holdout case(s); minimum required is {min_holdout} with 0 missing."
            )
        if hold_tally["regressions"] > 0:
            if gate_code == "FREEZE_APPROVED":
                gate_code = "BLOCKED_HOLDOUT_REGRESSION"
            block_reasons.append(
                f"Caused {hold_tally['regressions']} blind holdout regression(s) on: {', '.join(hold_tally['regressed_case_ids'])}."
            )
        if hold_tally["wins"] < 1:
            if gate_code == "FREEZE_APPROVED":
                gate_code = "BLOCKED_NO_HOLDOUT_GAIN"
            block_reasons.append("Zero wins on blind holdout cases.")

        if gate_code == "FREEZE_APPROVED":
            approved_trials.append(tid)

        trial_reports.append(
            {
                "trial_id": tid,
                "parent_version": parent,
                "changed_variables": changed_vars,
                "changed_variable_count": len(changed_vars),
                "rule_summary": rule_summary,
                "induction_delta": ind_tally,
                "holdout_delta": hold_tally,
                "freeze_gate": gate_code,
                "block_reasons": block_reasons,
            }
        )

    return {
        "task_domain": payload.get("task_domain", ""),
        "baseline_version": payload.get("baseline_version", "v0"),
        "induction_count": len(ind_ids),
        "blind_holdout_count": len(hold_ids),
        "min_holdout_required": min_holdout,
        "leakage_clean": len(leakage_errors) == 0,
        "leakage_errors": leakage_errors,
        "hash_manifest": hash_manifest,
        "approved_trials": approved_trials,
        "recommended_freeze": approved_trials[-1] if approved_trials else None,
        "trials": trial_reports,
    }


def format_markdown(log_path: Path, report: Dict[str, object]) -> str:
    leak_badge = (
        "CLEAN (`0` ID/SHA-256/Jaccard collisions)"
        if report["leakage_clean"]
        else f"LEAKAGE_DETECTED (`{len(report['leakage_errors'])}` collision(s))"
    )
    rec = report["recommended_freeze"] or "NONE (All candidate trials blocked)"

    lines = [
        f"# Controlled Prompt & Rule Holdout Evaluation: `{log_path.name}`",
        "",
        f"- **Task Domain**: {report['task_domain']}",
        f"- **Dataset Split**: `{report['induction_count']}` Induction Cases vs. `{report['blind_holdout_count']}` Blind Holdout Cases (Required `>= {report['min_holdout_required']}`)",
        f"- **Disjointness & Hash Audit**: {leak_badge}",
        f"- **Recommended Freeze Candidate**: `{rec}`",
        "",
        "## 1. Trial Progression & Freeze Gate Matrix",
        "",
        "| Trial ID | Parent | Changed Variable(s) | Induction (W / N / R, Mean Δ) | Blind Holdout (W / N / R, Mean Δ) | Freeze Gate Verdict |",
        "| :--- | :---: | :--- | :---: | :---: | :--- |",
    ]
    for t in report["trials"]:
        ind = t["induction_delta"]
        hol = t["holdout_delta"]
        vars_str = ", ".join(f"`{v}`" for v in t["changed_variables"]) + f" ({t['changed_variable_count']})"
        ind_str = f"`+{ind['wins']} / {ind['neutrals']} / -{ind['regressions']}` ({ind['mean_score_delta']:+.2f})"
        hol_str = f"`+{hol['wins']} / {hol['neutrals']} / -{hol['regressions']}` ({hol['mean_score_delta']:+.2f})"
        lines.append(
            f"| **{t['trial_id']}** | `{t['parent_version']}` | {vars_str} | {ind_str} | {hol_str} | `{t['freeze_gate']}` |"
        )

    lines.extend(["", "## 2. SHA-256 Input Disjointness Manifest", ""])
    ind_hashes = [
        f"`{m['case_id']}:{m['sha256_16']}`"
        for m in report["hash_manifest"]
        if m["split"] == "induction"
    ]
    hol_hashes = [
        f"`{m['case_id']}:{m['sha256_16']}`"
        for m in report["hash_manifest"]
        if m["split"] == "blind_holdout"
    ]
    lines.append(f"- **Induction Hashes**: {', '.join(ind_hashes)}")
    lines.append(f"- **Blind Holdout Hashes**: {', '.join(hol_hashes)}")

    lines.extend(["", "## 3. Per-Trial Scientific Audit Notes", ""])
    for t in report["trials"]:
        if t["freeze_gate"] == "FREEZE_APPROVED":
            lines.append(
                f"- **{t['trial_id']}** (`FREEZE_APPROVED`): Single-variable rule ({t['rule_summary']}) achieved +{t['holdout_delta']['wins']} blind holdout wins with 0 regressions."
            )
        else:
            reasons = " | ".join(t["block_reasons"])
            lines.append(f"- **{t['trial_id']}** (`{t['freeze_gate']}`): {reasons}")

    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify scientific single-variable prompt evaluation & blind holdout freeze gates.")
    ap.add_argument("eval_log_json_path", type=Path, help="Path to evaluation log JSON.")
    ap.add_argument(
        "--min-holdout",
        type=int,
        default=3,
        help="Minimum blind holdout case count required to unlock rule freeze (default: 3).",
    )
    ap.add_argument(
        "--near-dup-threshold",
        type=float,
        default=0.85,
        help="Token Jaccard similarity threshold flagging paraphrase leakage (default: 0.85).",
    )
    ap.add_argument(
        "--require-approved-trial",
        action="store_true",
        help="Exit non-zero if zero trials achieve FREEZE_APPROVED.",
    )
    ap.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    args = ap.parse_args()

    if not args.eval_log_json_path.is_file():
        print(f"Error: Evaluation JSON file not found: {args.eval_log_json_path}", file=sys.stderr)
        return 2

    payload = json.loads(args.eval_log_json_path.read_text(encoding="utf-8"))
    report = verify_log(
        payload,
        min_holdout=args.min_holdout,
        near_dup_threshold=args.near_dup_threshold,
    )

    if args.format == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_markdown(args.eval_log_json_path, report))

    if not report["leakage_clean"]:
        return 1
    if args.require_approved_trial and not report["approved_trials"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
