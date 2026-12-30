#!/usr/bin/env python3
"""Deterministic Paid vs. Organic Funnel Diagnostics CLI.

Features:
- Strict Paid vs. Organic separation (zero blended CPA / CTR distortion).
- Numerator/denominator summation prior to rate computation (prevents Simpson's / unweighted-average bias).
- Zero-denominator 'NA' guards on Link CTR, Click-to-Signup CVR, Signups/1k Impr, and CPA.
- Wilson 95% confidence intervals and two-proportion pooled z-test p-values vs. campaign control.
- Hard INSUFFICIENT_SAMPLE lock whenever conversions < min_conversions (default 15) or p >= alpha (0.05).
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, asdict
import json
import math
from pathlib import Path
import sys
from typing import Dict, List, Optional, Tuple


Z_95 = 1.959963984540054


@dataclass
class CohortAgg:
    channel_type: str
    market: str
    campaign: str
    variant: str
    is_control: bool
    rows_merged: int = 0
    spend_usd: float = 0.0
    impressions: int = 0
    link_clicks: int = 0
    signups: int = 0


def wilson_ci(successes: int, trials: int, z: float = Z_95) -> Optional[Tuple[float, float]]:
    if trials <= 0 or successes < 0 or successes > trials:
        return None
    p = successes / trials
    z2 = z * z
    denom = 1.0 + z2 / trials
    center = (p + z2 / (2.0 * trials)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * trials)) / trials)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def two_prop_p_value(s1: int, n1: int, s2: int, n2: int) -> Optional[float]:
    """Two-sided pooled two-proportion z-test p-value."""
    if n1 <= 0 or n2 <= 0:
        return None
    p_pool = (s1 + s2) / (n1 + n2)
    if p_pool <= 0.0 or p_pool >= 1.0:
        return 1.0
    se = math.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n2))
    if se == 0.0:
        return 1.0
    z = ((s1 / n1) - (s2 / n2)) / se
    return math.erfc(abs(z) / math.sqrt(2.0))


def fmt_pct(val: Optional[float]) -> str:
    return "NA" if val is None else f"{val * 100:.2f}%"


def fmt_ci(ci: Optional[Tuple[float, float]]) -> str:
    if ci is None:
        return "NA"
    return f"[{ci[0] * 100:.2f}%, {ci[1] * 100:.2f}%]"


def fmt_rate_with_ci(val: Optional[float], ci: Optional[Tuple[float, float]]) -> str:
    if val is None or ci is None:
        return "NA"
    return f"{fmt_pct(val)} {fmt_ci(ci)}"


def fmt_num(val: Optional[float], prefix: str = "") -> str:
    return "NA" if val is None else f"{prefix}{val:.2f}"


def fmt_p(p: Optional[float]) -> str:
    if p is None:
        return "NA"
    if p < 0.0001:
        return "<0.0001"
    return f"{p:.4f}"


def parse_bool(raw: str) -> bool:
    return raw.strip().lower() in {"true", "1", "yes", "y", "control"}


def load_and_aggregate(csv_path: Path) -> List[CohortAgg]:
    grouped: Dict[Tuple[str, str, str, str], CohortAgg] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        required = {
            "channel_type",
            "market",
            "campaign",
            "variant",
            "is_control",
            "spend_usd",
            "impressions",
            "link_clicks",
            "signups",
        }
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"CSV missing required columns: {sorted(missing)}")

        for row in reader:
            ch = row["channel_type"].strip().lower()
            if ch not in {"paid", "organic"}:
                raise ValueError(f"Invalid channel_type '{ch}' (expected 'paid' or 'organic').")
            mkt = row["market"].strip().upper()
            camp = row["campaign"].strip()
            var = row["variant"].strip()
            key = (ch, mkt, camp, var)

            if key not in grouped:
                grouped[key] = CohortAgg(
                    channel_type=ch,
                    market=mkt,
                    campaign=camp,
                    variant=var,
                    is_control=parse_bool(row["is_control"]),
                )
            agg = grouped[key]
            agg.is_control = agg.is_control or parse_bool(row["is_control"])
            agg.rows_merged += 1
            agg.spend_usd += float(row["spend_usd"] or 0.0)
            agg.impressions += int(row["impressions"] or 0)
            agg.link_clicks += int(row["link_clicks"] or 0)
            agg.signups += int(row["signups"] or 0)

    return list(grouped.values())


def evaluate_cohorts(
    cohorts: List[CohortAgg], min_conversions: int = 15, alpha: float = 0.05
) -> List[Dict[str, object]]:
    # Index control per (channel_type, market, campaign)
    controls: Dict[Tuple[str, str, str], CohortAgg] = {}
    for c in cohorts:
        gkey = (c.channel_type, c.market, c.campaign)
        if c.is_control and gkey not in controls:
            controls[gkey] = c

    results: List[Dict[str, object]] = []
    for c in cohorts:
        ctr = (c.link_clicks / c.impressions) if c.impressions > 0 else None
        cvr = (c.signups / c.link_clicks) if c.link_clicks > 0 else None
        signups_per_1k = ((c.signups / c.impressions) * 1000.0) if c.impressions > 0 else None
        cpa = (
            (c.spend_usd / c.signups)
            if (c.channel_type == "paid" and c.signups > 0)
            else None
        )

        ctr_ci = wilson_ci(c.link_clicks, c.impressions)
        cvr_ci = wilson_ci(c.signups, c.link_clicks)

        ctrl = controls.get((c.channel_type, c.market, c.campaign))
        p_ctr: Optional[float] = None
        p_cvr: Optional[float] = None
        p_e2e: Optional[float] = None

        if c.impressions == 0 or c.link_clicks == 0:
            verdict = "ZERO_DENOMINATOR_NA"
            note = "Zero impressions or link clicks; rate math returns NA."
        elif ctrl is None:
            if c.signups < min_conversions:
                verdict = "INSUFFICIENT_SAMPLE"
                note = f"Standalone cohort has {c.signups} signups (< {min_conversions} minimum)."
            else:
                verdict = "STANDALONE_BASELINE"
                note = "No separate control arm in campaign; standalone benchmark."
        elif c.variant == ctrl.variant:
            if c.signups < min_conversions:
                verdict = "INSUFFICIENT_SAMPLE"
                note = f"Control arm only has {c.signups} signups (< {min_conversions} required)."
            else:
                verdict = "CONTROL_BASELINE"
                note = f"Reference control ({c.signups} signups)."
        else:
            p_ctr = two_prop_p_value(c.link_clicks, c.impressions, ctrl.link_clicks, ctrl.impressions)
            p_cvr = two_prop_p_value(c.signups, c.link_clicks, ctrl.signups, ctrl.link_clicks)
            p_e2e = two_prop_p_value(c.signups, c.impressions, ctrl.signups, ctrl.impressions)

            min_p = min(p for p in (p_ctr, p_cvr, p_e2e) if p is not None)
            if c.signups < min_conversions or ctrl.signups < min_conversions:
                verdict = "INSUFFICIENT_SAMPLE"
                note = (
                    f"LOCKED: conversions below floor (variant={c.signups}, control={ctrl.signups}, "
                    f"required>={min_conversions}). Do not crown winner/loser."
                )
            elif min_p >= alpha:
                verdict = "INSUFFICIENT_SAMPLE"
                note = (
                    f"LOCKED: delta within noise (p_ctr={fmt_p(p_ctr)}, p_cvr={fmt_p(p_cvr)}, "
                    f"p_e2e={fmt_p(p_e2e)} >= {alpha})."
                )
            else:
                ctrl_ctr = ctrl.link_clicks / ctrl.impressions
                ctrl_cvr = ctrl.signups / ctrl.link_clicks if ctrl.link_clicks > 0 else 0.0
                ctrl_e2e = ctrl.signups / ctrl.impressions

                if p_ctr is not None and p_ctr < alpha and ctr is not None and ctr < ctrl_ctr:
                    verdict = "SIGNIFICANT_HOOK_DROPOFF"
                    note = f"Thumb-stop/hook CTR dropped vs control ({fmt_pct(ctr)} vs {fmt_pct(ctrl_ctr)}, p={fmt_p(p_ctr)})."
                elif p_cvr is not None and p_cvr < alpha and cvr is not None and cvr < ctrl_cvr:
                    verdict = "SIGNIFICANT_LANDING_DROPOFF"
                    note = f"Post-click signup CVR dropped vs control ({fmt_pct(cvr)} vs {fmt_pct(ctrl_cvr)}, p={fmt_p(p_cvr)})."
                elif p_e2e is not None and p_e2e < alpha and (c.signups / c.impressions) > ctrl_e2e:
                    verdict = "SIGNIFICANT_WINNER"
                    note = f"Verified end-to-end lift in Signups/1k Impr (p_e2e={fmt_p(p_e2e)})."
                elif p_ctr is not None and p_ctr < alpha and ctr is not None and ctr > ctrl_ctr:
                    verdict = "SIGNIFICANT_HOOK_WIN"
                    note = f"Hook CTR outperformed control (p_ctr={fmt_p(p_ctr)}); monitor downstream CVR."
                elif p_cvr is not None and p_cvr < alpha and cvr is not None and cvr > ctrl_cvr:
                    verdict = "SIGNIFICANT_LANDING_WIN"
                    note = f"Landing CVR outperformed control (p_cvr={fmt_p(p_cvr)})."
                else:
                    verdict = "SIGNIFICANT_E2E_DROP"
                    note = f"Significant end-to-end efficiency drop (p_e2e={fmt_p(p_e2e)})."

        results.append(
            {
                **asdict(c),
                "link_ctr": ctr,
                "link_ctr_wilson_95": ctr_ci,
                "click_to_signup_cvr": cvr,
                "cvr_wilson_95": cvr_ci,
                "signups_per_1k_impr": signups_per_1k,
                "cpa_usd": cpa,
                "p_value_ctr": p_ctr,
                "p_value_cvr": p_cvr,
                "p_value_e2e": p_e2e,
                "verdict": verdict,
                "diagnostic_note": note,
            }
        )
    return results


def render_table(rows: List[Dict[str, object]], is_paid: bool) -> str:
    if not rows:
        return "_No rows in cohort._"
    headers = [
        "Market",
        "Campaign / Variant",
        "Spend",
        "Impr",
        "Clicks",
        "Signups",
        "Link CTR (95% CI)",
        "Signup CVR (95% CI)",
        "Signups/1k",
        "CPA" if is_paid else "Channel",
        "p (CTR / CVR / E2E)",
        "Statistical Verdict",
    ]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | :--- | :--- | ---: | ---: | :--- | :--- |",
    ]
    for r in rows:
        ctrl_tag = " *(ctrl)*" if r["is_control"] else ""
        spend_str = f"${r['spend_usd']:,.2f}" if is_paid else "$0.00"
        cpa_col = fmt_num(r["cpa_usd"], "$") if is_paid else "ORGANIC"
        p_col = f"{fmt_p(r['p_value_ctr'])} / {fmt_p(r['p_value_cvr'])} / {fmt_p(r['p_value_e2e'])}"
        lines.append(
            "| "
            + " | ".join(
                [
                    str(r["market"]),
                    f"`{r['campaign']}` / **{r['variant']}**{ctrl_tag}",
                    spend_str,
                    f"{r['impressions']:,}",
                    f"{r['link_clicks']:,}",
                    f"{r['signups']:,}",
                    fmt_rate_with_ci(r["link_ctr"], r["link_ctr_wilson_95"]),
                    fmt_rate_with_ci(r["click_to_signup_cvr"], r["cvr_wilson_95"]),
                    fmt_num(r["signups_per_1k_impr"]),
                    cpa_col,
                    p_col,
                    f"`{r['verdict']}`",
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def format_markdown(
    csv_path: Path, evaluated: List[Dict[str, object]], min_conversions: int, alpha: float
) -> str:
    paid = [r for r in evaluated if r["channel_type"] == "paid"]
    organic = [r for r in evaluated if r["channel_type"] == "organic"]

    lines = [
        f"# Funnel Diagnostics Report: `{csv_path.name}`",
        "",
        f"- **Guardrail Thresholds**: `min_conversions >= {min_conversions}` | two-sided `alpha = {alpha}` | Paid (`{len(paid)}` cohorts) strictly isolated from Organic (`{len(organic)}` cohorts)",
        "",
        "## 1. Paid Acquisition Cohorts (Unblended)",
        "",
        render_table(paid, is_paid=True),
        "",
        "## 2. Organic Baseline Cohorts (Excluded from Paid CPA/CTR)",
        "",
        render_table(organic, is_paid=False),
        "",
        "## 3. Cohort Diagnostic Notes",
        "",
    ]
    for r in evaluated:
        lines.append(
            f"- **[{r['channel_type'].upper()} · {r['market']} · {r['variant']}]** `{r['verdict']}` — {r['diagnostic_note']}"
        )
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic Paid vs. Organic Funnel Analyzer.")
    ap.add_argument("csv_path", type=Path, help="Input funnel CSV path.")
    ap.add_argument(
        "--min-conversions",
        type=int,
        default=15,
        help="Minimum conversions in both control and variant to unlock claims (default: 15).",
    )
    ap.add_argument(
        "--alpha",
        type=float,
        default=0.05,
        help="Two-sided p-value threshold (default: 0.05).",
    )
    ap.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    args = ap.parse_args()

    if not args.csv_path.is_file():
        print(f"Error: CSV file not found: {args.csv_path}", file=sys.stderr)
        return 2

    cohorts = load_and_aggregate(args.csv_path)
    evaluated = evaluate_cohorts(cohorts, min_conversions=args.min_conversions, alpha=args.alpha)

    if args.format == "json":
        payload = {
            "file": str(args.csv_path),
            "min_conversions": args.min_conversions,
            "alpha": args.alpha,
            "paid_cohorts": [r for r in evaluated if r["channel_type"] == "paid"],
            "organic_cohorts": [r for r in evaluated if r["channel_type"] == "organic"],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(format_markdown(args.csv_path, evaluated, args.min_conversions, args.alpha))
    return 0


if __name__ == "__main__":
    sys.exit(main())
