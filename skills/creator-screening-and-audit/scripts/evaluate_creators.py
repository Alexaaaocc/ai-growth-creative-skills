#!/usr/bin/env python3
"""Deterministic Creator Shortlist Screening & eCPM Auditor.

Computes:
- Raw Mean vs. Median Views across recent posts
- Viral Skew Ratio (Mean / Median; > 2.5 flags SINGLE_HIT_OUTLIER)
- Trimmed Organic Baseline (excludes boosted posts, then trims min & max when organic N >= 5)
- Raw Mean eCPM vs. Audience-Fit Weighted Organic eCPM
- Structured Decision Tag:
  REBOOK_CREATOR | LICENSE_WINNING_CLIP_ONLY | REQUEST_AUDIENCE_SCREENSHOT | PASS
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import statistics
import sys
from typing import Dict, List, Optional


def parse_bool(raw: str) -> bool:
    return raw.strip().lower() in {"true", "1", "yes", "y"}


def parse_int_pipe(raw: str) -> List[int]:
    parts = [p.strip() for p in raw.strip().split("|") if p.strip() != ""]
    return [int(p) for p in parts]


def compute_trimmed_organic_baseline(views: List[int], boosted_flags: List[int]) -> Optional[float]:
    organic = [v for v, b in zip(views, boosted_flags) if b == 0]
    if not organic:
        return None
    organic_sorted = sorted(organic)
    if len(organic_sorted) >= 5:
        trimmed = organic_sorted[1:-1]
        return sum(trimmed) / len(trimmed)
    return float(statistics.median(organic_sorted))


def evaluate_row(
    row: Dict[str, str],
    max_weighted_ecpm: float,
    min_organic_views: int,
    skew_threshold: float,
    min_licensable_clip_views: int,
) -> Dict[str, object]:
    handle = row["creator_handle"].strip()
    platform = row["platform"].strip()
    niche = row["niche"].strip()
    quote_usd = float(row["quote_usd"])
    fit_score = float(row["audience_fit_score"])
    verified = parse_bool(row["audience_screenshot_verified"])
    views = parse_int_pipe(row["recent_views_pipe"])
    boosted = parse_int_pipe(row["boosted_flags_pipe"])
    winning_clip_views = int(row.get("winning_clip_views") or max(views))

    if not views or len(views) != len(boosted):
        raise ValueError(
            f"Creator {handle}: recent_views_pipe ({len(views)}) and boosted_flags_pipe ({len(boosted)}) must be non-empty and equal length."
        )

    mean_views = sum(views) / len(views)
    median_views = float(statistics.median(views))
    skew_ratio = (mean_views / median_views) if median_views > 0 else float("inf")
    is_viral_outlier = skew_ratio > skew_threshold

    boosted_count = sum(1 for b in boosted if b != 0)
    trimmed_organic = compute_trimmed_organic_baseline(views, boosted)

    raw_mean_ecpm = (quote_usd / (mean_views / 1000.0)) if mean_views > 0 else None
    organic_ecpm = (
        (quote_usd / (trimmed_organic / 1000.0))
        if (trimmed_organic is not None and trimmed_organic > 0)
        else None
    )
    weighted_organic_views = (
        trimmed_organic * fit_score if (trimmed_organic is not None and fit_score > 0) else None
    )
    weighted_ecpm = (
        (quote_usd / (weighted_organic_views / 1000.0))
        if (weighted_organic_views is not None and weighted_organic_views > 0)
        else None
    )

    flags: List[str] = []
    if is_viral_outlier:
        flags.append(f"SINGLE_HIT_OUTLIER(skew={skew_ratio:.2f}x)")
    if boosted_count > 0:
        flags.append(f"BOOSTED_POSTS_EXCLUDED({boosted_count}/{len(views)})")
    if not verified:
        flags.append("UNVERIFIED_AUDIENCE_DEMO")

    has_licensable_clip = winning_clip_views >= min_licensable_clip_views and fit_score >= 0.65
    fair_fee_cap = (
        (weighted_organic_views / 1000.0) * max_weighted_ecpm
        if weighted_organic_views is not None
        else 0.0
    )

    # Deterministic Decision Tree
    if trimmed_organic is None or trimmed_organic < min_organic_views:
        if is_viral_outlier and has_licensable_clip:
            decision = "LICENSE_WINNING_CLIP_ONLY"
            rationale = (
                f"Trimmed organic baseline ({trimmed_organic or 0:,.0f}) is below {min_organic_views:,} floor due to {skew_ratio:.2f}x skew, "
                f"but {winning_clip_views:,}-view clip qualifies for paid ad whitelisting/licensing."
            )
        else:
            decision = "PASS"
            rationale = (
                f"Trimmed organic baseline ({trimmed_organic or 0:,.0f} views) falls below {min_organic_views:,} minimum floor."
            )
    elif fit_score < 0.60:
        decision = "PASS"
        rationale = f"Audience fit score ({fit_score:.2f}) is below 0.60 ICP relevance floor."
    elif is_viral_outlier or (
        weighted_ecpm is not None and weighted_ecpm > max_weighted_ecpm and boosted_count >= 2
    ):
        if has_licensable_clip:
            decision = "LICENSE_WINNING_CLIP_ONLY"
            rationale = (
                f"Raw mean ({mean_views:,.0f}) inflated by {'viral outlier' if is_viral_outlier else 'paid boosts'} "
                f"(Weighted eCPM ${weighted_ecpm:.2f} > ${max_weighted_ecpm:.2f}); license {winning_clip_views:,}-view clip or cap fee at ${fair_fee_cap:,.0f}."
            )
        else:
            decision = "PASS"
            rationale = (
                f"Inflated view distribution with Weighted eCPM ${weighted_ecpm:.2f} (> ${max_weighted_ecpm:.2f}) and no >= {min_licensable_clip_views:,}-view asset."
            )
    elif weighted_ecpm is None or weighted_ecpm > max_weighted_ecpm:
        decision = "PASS"
        rationale = (
            f"Weighted Organic eCPM (${weighted_ecpm:.2f}) exceeds ${max_weighted_ecpm:.2f} threshold (fair fee cap <= ${fair_fee_cap:,.0f})."
        )
    elif not verified:
        decision = "REQUEST_AUDIENCE_SCREENSHOT"
        rationale = (
            f"Strong unit economics (Weighted eCPM ${weighted_ecpm:.2f}, skew {skew_ratio:.2f}x), "
            "but contract locked until first-party geo/role audience screenshot is verified."
        )
    else:
        decision = "REBOOK_CREATOR"
        rationale = (
            f"Consistent organic delivery ({trimmed_organic:,.0f} baseline, skew {skew_ratio:.2f}x) at ${weighted_ecpm:.2f} Weighted eCPM with verified ICP audience."
        )

    return {
        "creator_handle": handle,
        "platform": platform,
        "niche": niche,
        "quote_usd": quote_usd,
        "audience_fit_score": fit_score,
        "audience_screenshot_verified": verified,
        "post_count": len(views),
        "boosted_post_count": boosted_count,
        "mean_views": round(mean_views, 1),
        "median_views": round(median_views, 1),
        "viral_skew_ratio": round(skew_ratio, 2),
        "trimmed_organic_baseline": round(trimmed_organic, 1) if trimmed_organic is not None else None,
        "raw_mean_ecpm_usd": round(raw_mean_ecpm, 2) if raw_mean_ecpm is not None else None,
        "organic_ecpm_usd": round(organic_ecpm, 2) if organic_ecpm is not None else None,
        "weighted_ecpm_usd": round(weighted_ecpm, 2) if weighted_ecpm is not None else None,
        "fair_fee_cap_usd": round(fair_fee_cap, 2),
        "winning_clip_views": winning_clip_views,
        "risk_flags": flags,
        "decision": decision,
        "rationale": rationale,
    }


def format_markdown(
    csv_path: Path,
    results: List[Dict[str, object]],
    max_weighted_ecpm: float,
    min_organic_views: int,
    skew_threshold: float,
) -> str:
    lines = [
        f"# Creator Shortlist Screening Report: `{csv_path.name}`",
        "",
        f"- **Policy Guardrails**: `Max Weighted eCPM <= ${max_weighted_ecpm:.2f}` | `Min Trimmed Organic Views >= {min_organic_views:,}` | `Viral Skew Outlier > {skew_threshold:.1f}x`",
        "",
        "| Creator (Platform) | Quote | Mean vs. Median | Skew Ratio | Boosted | Trimmed Organic | Fit | Raw -> Weighted eCPM | Decision Tag |",
        "| :--- | ---: | :--- | ---: | :---: | ---: | ---: | :--- | :--- |",
    ]
    for r in results:
        org_str = f"{r['trimmed_organic_baseline']:,.0f}" if r["trimmed_organic_baseline"] is not None else "NA"
        raw_ecpm = f"${r['raw_mean_ecpm_usd']:.2f}" if r["raw_mean_ecpm_usd"] is not None else "NA"
        w_ecpm = f"${r['weighted_ecpm_usd']:.2f}" if r["weighted_ecpm_usd"] is not None else "NA"
        skew_badge = f"**{r['viral_skew_ratio']:.2f}x** (!)" if r["viral_skew_ratio"] > skew_threshold else f"{r['viral_skew_ratio']:.2f}x"
        lines.append(
            "| "
            + " | ".join(
                [
                    f"**{r['creator_handle']}** ({r['platform']})",
                    f"${r['quote_usd']:,.0f}",
                    f"{r['mean_views']:,.0f} / {r['median_views']:,.0f}",
                    skew_badge,
                    f"{r['boosted_post_count']}/{r['post_count']}",
                    org_str,
                    f"{r['audience_fit_score']:.2f}",
                    f"{raw_ecpm} -> **{w_ecpm}**",
                    f"`{r['decision']}`",
                ]
            )
            + " |"
        )

    lines.extend(["", "## Per-Creator Audit & Negotiation Notes", ""])
    for r in results:
        flag_str = f" [{' · '.join(r['risk_flags'])}]" if r["risk_flags"] else " [CLEAN_DISTRIBUTION]"
        lines.append(f"- **{r['creator_handle']}** -> `{r['decision']}`{flag_str}: {r['rationale']}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic KOL/Creator Screening & eCPM Auditor.")
    ap.add_argument("csv_path", type=Path, help="Path to creator shortlist CSV.")
    ap.add_argument(
        "--max-weighted-ecpm",
        type=float,
        default=45.0,
        help="Maximum acceptable Audience-Fit Weighted Organic eCPM in USD (default: 45.0).",
    )
    ap.add_argument(
        "--min-organic-views",
        type=int,
        default=8000,
        help="Minimum Trimmed Organic Baseline views required (default: 8000).",
    )
    ap.add_argument(
        "--skew-threshold",
        type=float,
        default=2.5,
        help="Mean/Median skew threshold flagging single-hit viral outliers (default: 2.5).",
    )
    ap.add_argument(
        "--min-licensable-clip-views",
        type=int,
        default=100000,
        help="Minimum views on a proven clip to recommend clip licensing (default: 100000).",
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

    results: List[Dict[str, object]] = []
    with args.csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            results.append(
                evaluate_row(
                    row,
                    max_weighted_ecpm=args.max_weighted_ecpm,
                    min_organic_views=args.min_organic_views,
                    skew_threshold=args.skew_threshold,
                    min_licensable_clip_views=args.min_licensable_clip_views,
                )
            )

    if args.format == "json":
        print(
            json.dumps(
                {
                    "file": str(args.csv_path),
                    "policy": {
                        "max_weighted_ecpm": args.max_weighted_ecpm,
                        "min_organic_views": args.min_organic_views,
                        "skew_threshold": args.skew_threshold,
                    },
                    "creators": results,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print(
            format_markdown(
                args.csv_path,
                results,
                max_weighted_ecpm=args.max_weighted_ecpm,
                min_organic_views=args.min_organic_views,
                skew_threshold=args.skew_threshold,
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
