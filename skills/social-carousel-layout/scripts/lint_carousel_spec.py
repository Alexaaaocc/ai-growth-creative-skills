#!/usr/bin/env python3
"""Deterministic Social Carousel & Launch Poster Layout Spec Linter.

Validates across 1:1 (1080x1080), 4:5 (1080x1350), and 9:16 (1080x1920):
1. WCAG 2.1 relative luminance & hex contrast ratio math (AA / AAA).
2. Mobile 375px-feed minimum rendered font-size legibility.
3. Platform UI overlay safe-zone margins.
4. Single-delta-per-slide cognitive load budget (visual_deltas <= 1, focal_elements <= 3, word count <= 28).
5. Multi-locale (Latin + CJK) bounding-box line & height overflow checks.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import sys
import unicodedata
from typing import Dict, List, Tuple


EXPECTED_CANVAS: Dict[str, Tuple[int, int]] = {
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "9:16": (1080, 1920),
}

# Safe-zone insets in canvas pixels: (top, right, bottom, left)
SAFE_ZONES: Dict[str, Tuple[int, int, int, int]] = {
    "1:1": (72, 64, 96, 64),
    "4:5": (80, 64, 110, 64),
    "9:16": (220, 132, 380, 64),
}

# Minimum rendered pixel height at 375px mobile viewport width
MIN_RENDERED_PX: Dict[str, float] = {
    "headline": 20.0,
    "body": 13.5,
    "badge": 11.0,
}


def parse_hex_rgb(hex_color: str) -> Tuple[float, float, float]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if len(h) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        raise ValueError(f"Invalid hex color: {hex_color}")
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    return (r, g, b)


def relative_luminance(hex_color: str) -> float:
    def linearize(c: float) -> float:
        return (c / 12.92) if c <= 0.04045 else (((c + 0.055) / 1.055) ** 2.4)

    r, g, b = parse_hex_rgb(hex_color)
    return 0.2126 * linearize(r) + 0.7152 * linearize(g) + 0.0722 * linearize(b)


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = relative_luminance(fg_hex)
    l2 = relative_luminance(bg_hex)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def is_cjk_char(ch: str) -> bool:
    return unicodedata.east_asian_width(ch) in {"W", "F"}


def estimate_text_lines(text: str, font_px: float, box_width: float) -> int:
    if not text.strip():
        return 0
    if box_width <= 0:
        return 999
    # Empirical glyph width model: wide CJK = 1.02 em, space = 0.30 em, narrow punctuation = 0.34 em, average Latin = 0.54 em
    pixel_width = 0.0
    for ch in text.strip():
        if is_cjk_char(ch):
            pixel_width += 1.02 * font_px
        elif ch.isspace():
            pixel_width += 0.30 * font_px
        elif ch in "iIl1|.,:;!'":
            pixel_width += 0.32 * font_px
        else:
            pixel_width += 0.54 * font_px
    # Add 8% word-wrap slack for non-CJK spaces
    has_spaces = " " in text.strip()
    effective_width = pixel_width * (1.08 if has_spaces else 1.02)
    return max(1, math.ceil(effective_width / box_width))


def count_slide_words(text: str) -> int:
    # Count Latin words + CJK semantic bigrams (2 CJK chars ~= 1 word equivalent)
    cjk_chars = sum(1 for ch in text if is_cjk_char(ch))
    non_cjk = "".join(" " if is_cjk_char(ch) else ch for ch in text)
    latin_words = len([w for w in non_cjk.split() if w.strip()])
    return latin_words + math.ceil(cjk_chars / 2.2)


def lint_spec(spec: Dict[str, object], mobile_viewport_px: float = 375.0) -> Dict[str, object]:
    locales: List[str] = list(spec.get("locales", ["en"]))
    variants: List[Dict[str, object]] = list(spec.get("variants", []))

    slide_reports: List[Dict[str, object]] = []
    counts = {"PASS": 0, "WARN": 0, "FAIL": 0}

    for variant in variants:
        ratio = str(variant["aspect_ratio"])
        canvas_w = int(variant["canvas_width"])
        canvas_h = int(variant["canvas_height"])
        scale = mobile_viewport_px / canvas_w

        geom_errors: List[str] = []
        if ratio not in EXPECTED_CANVAS:
            geom_errors.append(f"Unsupported aspect_ratio '{ratio}' (expected 1:1, 4:5, or 9:16).")
        elif (canvas_w, canvas_h) != EXPECTED_CANVAS[ratio]:
            exp_w, exp_h = EXPECTED_CANVAS[ratio]
            geom_errors.append(
                f"Canvas {canvas_w}x{canvas_h} mismatches standard {ratio} ({exp_w}x{exp_h})."
            )

        safe_top, safe_right, safe_bottom, safe_left = SAFE_ZONES.get(ratio, (80, 64, 110, 64))

        for slide in variant.get("slides", []):
            slide_num = int(slide["slide_index"])
            slide_bg = str(slide["background_hex"])
            visual_deltas = int(slide.get("visual_deltas", 1))
            focal_elements = int(slide.get("focal_elements", 1))

            fails: List[str] = list(geom_errors)
            warns: List[str] = []

            if visual_deltas > 1:
                fails.append(
                    f"COGNITIVE_LOAD: visual_deltas={visual_deltas} exceeds single-delta-per-slide rule (<= 1)."
                )
            if focal_elements > 3:
                fails.append(
                    f"COGNITIVE_LOAD: focal_elements={focal_elements} exceeds max 3 focal anchors."
                )

            min_contrast = float("inf")
            min_rendered_map: Dict[str, float] = {}
            max_line_util = 0.0
            words_by_locale: Dict[str, int] = {loc: 0 for loc in locales}

            for el in slide.get("elements", []):
                el_id = str(el["id"])
                role = str(el["role"]).lower()
                font_px = float(el["font_px"])
                font_weight = int(el.get("font_weight", 400))
                line_height = float(el.get("line_height", 1.25))
                max_lines = int(el.get("max_lines", 3))
                fg_hex = str(el["fg_hex"])
                bg_hex = str(el.get("bg_hex", slide_bg))
                box = el["box"]
                bx, by, bw, bh = float(box["x"]), float(box["y"]), float(box["width"]), float(box["height"])

                # 1. WCAG Contrast
                cr = contrast_ratio(fg_hex, bg_hex)
                min_contrast = min(min_contrast, cr)
                rendered_px = font_px * scale
                is_large = rendered_px >= 24.0 or (rendered_px >= 18.66 and font_weight >= 700)
                aa_req = 3.0 if is_large else 4.5
                if cr < aa_req:
                    fails.append(
                        f"WCAG_CONTRAST [{el_id}]: {fg_hex} on {bg_hex} = {cr:.2f}:1 (< {aa_req:.1f}:1 AA)."
                    )

                # 2. Mobile 375px legibility
                role_floor = MIN_RENDERED_PX.get(role, 12.0)
                min_rendered_map[role] = min(min_rendered_map.get(role, rendered_px), rendered_px)
                if rendered_px < role_floor:
                    fails.append(
                        f"MOBILE_375_FONT [{el_id}]: {font_px:.0f}px canvas -> {rendered_px:.1f}px @ {mobile_viewport_px:.0f}px (< {role_floor:.1f}px {role} floor)."
                    )

                # 3. Safe-zone check
                if bx < safe_left:
                    fails.append(f"SAFE_ZONE [{el_id}]: x={bx:.0f} encroaches left safe margin ({safe_left}px).")
                if by < safe_top:
                    fails.append(f"SAFE_ZONE [{el_id}]: y={by:.0f} encroaches top UI safe zone ({safe_top}px).")
                if bx + bw > canvas_w - safe_right:
                    fails.append(
                        f"SAFE_ZONE [{el_id}]: right edge {bx + bw:.0f} exceeds max x {canvas_w - safe_right} ({ratio} right inset {safe_right}px)."
                    )
                if by + bh > canvas_h - safe_bottom:
                    fails.append(
                        f"SAFE_ZONE [{el_id}]: bottom edge {by + bh:.0f} exceeds max y {canvas_h - safe_bottom} ({ratio} bottom inset {safe_bottom}px)."
                    )

                # 4. Locale overflow check
                copy_map: Dict[str, str] = el.get("copy_by_locale", {})
                for loc in locales:
                    txt = copy_map.get(loc, "")
                    words_by_locale[loc] += count_slide_words(txt)
                    est_lines = estimate_text_lines(txt, font_px, bw)
                    req_height = est_lines * font_px * line_height
                    max_line_util = max(max_line_util, (est_lines / max(1, max_lines)) * 100.0)
                    if est_lines > max_lines:
                        fails.append(
                            f"LOCALE_OVERFLOW [{el_id} · {loc}]: estimated {est_lines} lines > max_lines={max_lines} (\"{txt}\")."
                        )
                    elif req_height > bh:
                        fails.append(
                            f"LOCALE_OVERFLOW [{el_id} · {loc}]: {est_lines} lines need {req_height:.0f}px height > box.height={bh:.0f}px."
                        )

            max_locale, max_words = max(words_by_locale.items(), key=lambda kv: kv[1])
            if max_words > 28:
                fails.append(
                    f"COGNITIVE_LOAD: Slide word count in '{max_locale}' is {max_words} words (> 28 max)."
                )
            elif max_words > 23:
                warns.append(
                    f"COGNITIVE_LOAD: Slide word count in '{max_locale}' is {max_words} words (approaching 28-word cap)."
                )

            if fails:
                status = "FAIL"
            elif warns:
                status = "WARN"
            else:
                status = "PASS"
            counts[status] += 1

            rendered_summary = ", ".join(
                f"{k}:{v:.1f}px" for k, v in sorted(min_rendered_map.items())
            )
            wcag_tier = "AAA" if min_contrast >= 7.0 else ("AA" if min_contrast >= 4.5 else "LOW")

            slide_reports.append(
                {
                    "aspect_ratio": ratio,
                    "canvas": f"{canvas_w}x{canvas_h}",
                    "slide_index": slide_num,
                    "slide_title": slide.get("title", f"Slide {slide_num}"),
                    "status": status,
                    "min_contrast_ratio": round(min_contrast, 2),
                    "wcag_tier": wcag_tier,
                    "rendered_375_px": rendered_summary,
                    "visual_deltas": visual_deltas,
                    "focal_elements": focal_elements,
                    "max_words": f"{max_words} ({max_locale})",
                    "max_line_utilization_pct": round(max_line_util, 1),
                    "fails": fails,
                    "warns": warns,
                }
            )

    if counts["FAIL"] > 0:
        verdict = "BLOCKED"
    elif counts["WARN"] > 0:
        verdict = "EXPORT_WITH_WARNINGS"
    else:
        verdict = "EXPORT_READY"

    return {
        "product": spec.get("product", "Unnamed Product"),
        "campaign": spec.get("campaign", ""),
        "locales": locales,
        "mobile_viewport_px": mobile_viewport_px,
        "verdict": verdict,
        "counts": counts,
        "slides": slide_reports,
    }


def format_markdown(spec_path: Path, report: Dict[str, object]) -> str:
    counts = report["counts"]
    lines = [
        f"# Social Carousel Layout Lint Report: `{spec_path.name}`",
        "",
        f"- **Product / Campaign**: **{report['product']}** — `{report['campaign']}`",
        f"- **Export Verdict**: `{report['verdict']}` (`{counts['PASS']} PASS` | `{counts['WARN']} WARN` | `{counts['FAIL']} FAIL`)",
        f"- **Locales Checked**: `{', '.join(report['locales'])}` @ `{report['mobile_viewport_px']:.0f}px` mobile feed width",
        "",
        "| Variant | Slide | Status | Min WCAG Contrast | 375px Rendered Sizes | Deltas / Focal | Peak Words | Line Fit |",
        "| :---: | :--- | :---: | :---: | :--- | :---: | :---: | :---: |",
    ]
    for s in report["slides"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    f"`{s['aspect_ratio']}`",
                    f"#{s['slide_index']} {s['slide_title']}",
                    f"**{s['status']}**",
                    f"{s['min_contrast_ratio']:.2f}:1 ({s['wcag_tier']})",
                    s["rendered_375_px"],
                    f"{s['visual_deltas']} / {s['focal_elements']}",
                    s["max_words"],
                    f"{s['max_line_utilization_pct']:.0f}%",
                ]
            )
            + " |"
        )

    issues = [
        (s, msg)
        for s in report["slides"]
        for msg in (s["fails"] + s["warns"])
    ]
    if issues:
        lines.extend(["", "## Findings & Required Adjustments", ""])
        for s, msg in issues:
            lines.append(f"- **[{s['aspect_ratio']} · Slide #{s['slide_index']}]** {msg}")
    else:
        lines.extend(
            [
                "",
                "## Findings",
                "",
                "- All slides across every aspect ratio and locale satisfy WCAG contrast, 375px mobile font floors, UI overlay safe zones, and single-delta cognitive budgets.",
            ]
        )
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic Social Carousel & Poster JSON Layout Linter.")
    ap.add_argument("spec_json_path", type=Path, help="Path to carousel layout JSON spec.")
    ap.add_argument(
        "--mobile-viewport-px",
        type=float,
        default=375.0,
        help="Reference mobile feed viewport width in CSS pixels (default: 375).",
    )
    ap.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    ap.add_argument(
        "--no-fail-exit",
        action="store_true",
        help="Exit 0 even if FAIL findings are present.",
    )
    args = ap.parse_args()

    if not args.spec_json_path.is_file():
        print(f"Error: Spec JSON file not found: {args.spec_json_path}", file=sys.stderr)
        return 2

    spec = json.loads(args.spec_json_path.read_text(encoding="utf-8"))
    report = lint_spec(spec, mobile_viewport_px=args.mobile_viewport_px)

    if args.format == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_markdown(args.spec_json_path, report))

    if report["counts"]["FAIL"] > 0 and not args.no_fail_exit:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
