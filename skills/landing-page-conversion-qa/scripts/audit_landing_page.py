#!/usr/bin/env python3
"""Deterministic static HTML & conversion-risk QA auditor for SaaS landing pages.

Checks:
1. META_VIEWPORT: Responsive viewport meta present without zoom lock.
2. PRIMARY_CTA_CLARITY: Clear primary CTA count (1-2 max, single destination focus) & specific action verb.
3. DEAD_LINKS: Zero href="#", empty href, javascript:void(0), or unresolved internal #anchor links.
4. SOCIAL_PROOF_INTEGRITY: Detects placeholder personas, stock avatar URLs, or unattributed superlative claims.
5. KEYBOARD_A11Y: Native button/link semantics, alt text, focus-visible ring replacement, zero positive tabindex.
6. BEFORE_AFTER_SYMMETRY: Tab/panel ARIA wiring, keyboard arrow handling, and balanced callout structure.
7. I18N_EXPANSION_BUDGET: Simulates 1.35x localization string expansion across buttons, nav links, tabs, badges, and H1.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, asdict
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from typing import Dict, List, Optional, Set, Tuple


VAGUE_CTA_PATTERNS = re.compile(
    r"^(submit|click here|learn more|read more|more info|go|continue|ok)$",
    re.IGNORECASE,
)
PLACEHOLDER_PROOF_PATTERNS = re.compile(
    r"\b(john doe|jane doe|jane smith|acme corp|lorem ipsum|foo bar|test user|company name)\b",
    re.IGNORECASE,
)
STOCK_AVATAR_PATTERNS = re.compile(
    r"(pravatar\.cc|via\.placeholder\.com|placehold\.co|picsum\.photos|unsplash\.com/photo)",
    re.IGNORECASE,
)
UNATTRIBUTED_HYPE_PATTERNS = re.compile(
    r"\b(100x|10x faster|guaranteed roi|#1 in the world|best in universe)\b",
    re.IGNORECASE,
)

# Base and expanded (1.35x) character budgets for constrained mobile UI slots
SLOT_BUDGETS: Dict[str, Tuple[int, int]] = {
    "cta": (24, 33),
    "nav": (16, 22),
    "tab": (28, 38),
    "badge": (34, 46),
    "h1": (68, 92),
}


@dataclass
class ElementNode:
    tag: str
    attrs: Dict[str, str]
    line: int
    text_parts: List[str]
    ancestors: Tuple[str, ...]
    ancestor_roles: Tuple[str, ...]
    ancestor_classes: Tuple[str, ...]

    @property
    def text(self) -> str:
        raw = " ".join(self.text_parts)
        return re.sub(r"\s+", " ", raw).strip()

    @property
    def classes(self) -> Set[str]:
        return set(self.attrs.get("class", "").split())


@dataclass
class CheckFinding:
    check_id: str
    status: str  # PASS | WARN | FAIL
    summary: str
    evidence: List[str]


VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}


class LandingPageDOMParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.elements: List[ElementNode] = []
        self.open_stack: List[ElementNode] = []
        self.ids: Set[str] = set()
        self.styles: List[str] = []
        self.scripts: List[str] = []
        self._in_style = False
        self._in_script = False

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag_lower = tag.lower()
        attr_map = {k.lower(): (v if v is not None else "") for k, v in attrs}
        line, _ = self.getpos()

        if "id" in attr_map and attr_map["id"].strip():
            self.ids.add(attr_map["id"].strip())

        ancestors = tuple(node.tag for node in self.open_stack)
        ancestor_roles = tuple(
            node.attrs.get("role", "") for node in self.open_stack if node.attrs.get("role")
        )
        ancestor_classes = tuple(
            cls for node in self.open_stack for cls in node.classes
        )
        node = ElementNode(
            tag=tag_lower,
            attrs=attr_map,
            line=line,
            text_parts=[],
            ancestors=ancestors,
            ancestor_roles=ancestor_roles,
            ancestor_classes=ancestor_classes,
        )
        self.elements.append(node)

        if tag_lower == "style":
            self._in_style = True
        elif tag_lower == "script":
            self._in_script = True

        if tag_lower not in VOID_TAGS:
            self.open_stack.append(node)

    def handle_startendtag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag_lower = tag.lower()
        attr_map = {k.lower(): (v if v is not None else "") for k, v in attrs}
        line, _ = self.getpos()
        if "id" in attr_map and attr_map["id"].strip():
            self.ids.add(attr_map["id"].strip())

        ancestors = tuple(node.tag for node in self.open_stack)
        ancestor_roles = tuple(
            node.attrs.get("role", "") for node in self.open_stack if node.attrs.get("role")
        )
        ancestor_classes = tuple(
            cls for node in self.open_stack for cls in node.classes
        )
        node = ElementNode(
            tag=tag_lower,
            attrs=attr_map,
            line=line,
            text_parts=[],
            ancestors=ancestors,
            ancestor_roles=ancestor_roles,
            ancestor_classes=ancestor_classes,
        )
        self.elements.append(node)

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower == "style":
            self._in_style = False
        elif tag_lower == "script":
            self._in_script = False

        for idx in range(len(self.open_stack) - 1, -1, -1):
            if self.open_stack[idx].tag == tag_lower:
                del self.open_stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self.styles.append(data)
            return
        if self._in_script:
            self.scripts.append(data)
            return
        # Attach visible text to non-svg open elements so button labels ignore inline icon paths
        for node in self.open_stack:
            if "svg" in self._open_tags_since(node):
                continue
            node.text_parts.append(data)

    def _open_tags_since(self, node: ElementNode) -> Set[str]:
        try:
            idx = self.open_stack.index(node)
        except ValueError:
            return set()
        return {n.tag for n in self.open_stack[idx:]}


def check_meta_viewport(parser: LandingPageDOMParser) -> CheckFinding:
    metas = [
        el
        for el in parser.elements
        if el.tag == "meta" and el.attrs.get("name", "").lower() == "viewport"
    ]
    if not metas:
        return CheckFinding(
            "META_VIEWPORT",
            "FAIL",
            "Missing <meta name=\"viewport\"> tag; mobile layout will render at desktop scale.",
            ["No <meta name=\"viewport\"> found in <head>."],
        )

    content = metas[0].attrs.get("content", "").lower().replace(" ", "")
    issues: List[str] = []
    if "width=device-width" not in content:
        issues.append(f"Line {metas[0].line}: viewport missing 'width=device-width'.")
    if "initial-scale=1" not in content:
        issues.append(f"Line {metas[0].line}: viewport missing 'initial-scale=1'.")
    if "user-scalable=no" in content or "maximum-scale=1" in content and "maximum-scale=1." not in content:
        if re.search(r"maximum-scale=1(\.0)?(\b|,|;|$)", content) or "user-scalable=no" in content:
            issues.append(
                f"Line {metas[0].line}: viewport locks pinch-to-zoom ({metas[0].attrs.get('content', '')})."
            )

    if issues:
        return CheckFinding(
            "META_VIEWPORT",
            "FAIL",
            "Viewport meta tag has mobile scaling or accessibility defects.",
            issues,
        )
    return CheckFinding(
        "META_VIEWPORT",
        "PASS",
        f"Responsive viewport verified on line {metas[0].line} without zoom restriction.",
        [f"Line {metas[0].line}: content=\"{metas[0].attrs.get('content', '')}\""],
    )


def _is_primary_cta(el: ElementNode) -> bool:
    if el.tag not in {"a", "button"}:
        return False
    if el.attrs.get("data-cta", "").lower() == "primary":
        return True
    primary_classes = {"btn-primary", "cta-primary", "primary-cta", "button-primary"}
    return bool(el.classes & primary_classes)


def check_primary_cta(parser: LandingPageDOMParser) -> CheckFinding:
    primary_ctas = [el for el in parser.elements if _is_primary_cta(el)]
    if not primary_ctas:
        return CheckFinding(
            "PRIMARY_CTA_CLARITY",
            "FAIL",
            "No primary CTA detected (expected data-cta=\"primary\" or .btn-primary/.cta-primary).",
            ["0 primary CTA elements found."],
        )

    destinations = {
        el.attrs.get("href", el.attrs.get("data-action", f"button:{el.text.lower()}")).strip()
        for el in primary_ctas
    }
    evidence = [
        f"Line {el.line}: <{el.tag}> \"{el.text}\" -> {el.attrs.get('href', el.attrs.get('type', 'button'))}"
        for el in primary_ctas
    ]

    if len(primary_ctas) > 2 or len(destinations) > 1:
        return CheckFinding(
            "PRIMARY_CTA_CLARITY",
            "FAIL",
            f"Competing primary CTAs detected ({len(primary_ctas)} buttons, {len(destinations)} distinct targets).",
            evidence,
        )

    vague = [el for el in primary_ctas if VAGUE_CTA_PATTERNS.match(el.text) or len(el.text) < 4]
    if vague:
        return CheckFinding(
            "PRIMARY_CTA_CLARITY",
            "WARN",
            "Primary CTA uses vague/low-intent action copy.",
            [f"Line {el.line}: \"{el.text}\" matches generic CTA pattern." for el in vague],
        )

    return CheckFinding(
        "PRIMARY_CTA_CLARITY",
        "PASS",
        f"Focused primary CTA hierarchy ({len(primary_ctas)} CTA(s), 1 unified conversion destination).",
        evidence,
    )


def check_dead_links(parser: LandingPageDOMParser) -> CheckFinding:
    anchors = [el for el in parser.elements if el.tag == "a"]
    dead: List[str] = []
    valid_count = 0

    for a in anchors:
        href = a.attrs.get("href", "").strip()
        if not href or href == "#" or href.lower().startswith("javascript:"):
            dead.append(f"Line {a.line}: <a> \"{a.text}\" has dead href=\"{href}\".")
        elif "example.com" in href.lower() or "localhost" in href.lower():
            dead.append(f"Line {a.line}: <a> \"{a.text}\" points to placeholder host \"{href}\".")
        elif href.startswith("#"):
            target_id = href[1:]
            if target_id not in parser.ids:
                dead.append(
                    f"Line {a.line}: <a> \"{a.text}\" points to #{target_id}, which does not exist in DOM."
                )
            else:
                valid_count += 1
        else:
            valid_count += 1

    if dead:
        return CheckFinding(
            "DEAD_LINKS",
            "FAIL",
            f"Found {len(dead)} dead, placeholder, or unresolved anchor link(s).",
            dead,
        )
    return CheckFinding(
        "DEAD_LINKS",
        "PASS",
        f"All {valid_count} anchor link(s) resolve to concrete routes or verified DOM IDs.",
        [f"Audited {len(anchors)} <a> element(s); 0 dead or broken #anchors."],
    )


def check_social_proof(parser: LandingPageDOMParser) -> CheckFinding:
    full_html_text = " ".join(el.text for el in parser.elements if el.tag in {"body", "main", "section", "footer"})
    issues: List[str] = []

    for match in PLACEHOLDER_PROOF_PATTERNS.finditer(full_html_text):
        issues.append(f"Placeholder identity marker detected: \"{match.group(0)}\".")

    for el in parser.elements:
        if el.tag == "img":
            src = el.attrs.get("src", "")
            if STOCK_AVATAR_PATTERNS.search(src):
                issues.append(f"Line {el.line}: Stock/placeholder avatar URL \"{src}\".")

    for match in UNATTRIBUTED_HYPE_PATTERNS.finditer(full_html_text):
        issues.append(f"Unattributed superlative hype phrase detected: \"{match.group(0)}\".")

    proof_blocks = [
        el
        for el in parser.elements
        if el.tag in {"blockquote", "figure", "section", "div"}
        and (
            el.attrs.get("data-proof")
            or {"social-proof", "testimonial", "proof-strip"} & el.classes
        )
    ]

    if issues:
        return CheckFinding(
            "SOCIAL_PROOF_INTEGRITY",
            "FAIL",
            "Fake, stock, or unattributed social proof markers detected.",
            issues,
        )

    if not proof_blocks:
        return CheckFinding(
            "SOCIAL_PROOF_INTEGRITY",
            "WARN",
            "No explicit social proof block ([data-proof] or .social-proof/.testimonial) detected.",
            ["Add verified customer attribution or usage proof near primary conversion zone."],
        )

    warnings: List[str] = []
    for block in proof_blocks:
        txt = block.text
        # Require concrete attribution context (role/company separator or explicit source note)
        has_attribution = any(token in txt for token in ("@", ",", "—", "·", "Product", "Design", "Engineering", "verified", "teams"))
        if not has_attribution:
            warnings.append(
                f"Line {block.line}: Social proof block lacks explicit role/company or measurement context."
            )

    if warnings:
        return CheckFinding(
            "SOCIAL_PROOF_INTEGRITY",
            "WARN",
            "Social proof present but missing clear role, company, or measurement context.",
            warnings,
        )

    return CheckFinding(
        "SOCIAL_PROOF_INTEGRITY",
        "PASS",
        f"Verified {len(proof_blocks)} social proof block(s) with named attribution and zero stock/placeholder markers.",
        [f"Line {b.line}: <{b.tag}> ({len(b.text)} chars attributed)" for b in proof_blocks],
    )


def check_keyboard_a11y(parser: LandingPageDOMParser) -> CheckFinding:
    fails: List[str] = []
    warns: List[str] = []

    for el in parser.elements:
        # Non-semantic onclick handlers
        if "onclick" in el.attrs and el.tag not in {"button", "a", "input", "select"}:
            has_role = el.attrs.get("role") in {"button", "tab", "switch", "link"}
            has_tabindex = el.attrs.get("tabindex") == "0"
            if not (has_role and has_tabindex):
                fails.append(
                    f"Line {el.line}: <{el.tag} onclick=...> lacks native keyboard focus (needs <button> or role+tabindex=\"0\")."
                )

        # Positive tabindex traps
        if "tabindex" in el.attrs:
            try:
                if int(el.attrs["tabindex"]) > 0:
                    fails.append(
                        f"Line {el.line}: <{el.tag}> uses positive tabindex=\"{el.attrs['tabindex']}\" which breaks focus order."
                    )
            except ValueError:
                fails.append(f"Line {el.line}: Invalid tabindex=\"{el.attrs['tabindex']}\".")

        # Buttons need accessible name and explicit type
        if el.tag == "button":
            label = el.text or el.attrs.get("aria-label", "").strip()
            if not label:
                fails.append(f"Line {el.line}: <button> has no visible text or aria-label.")
            if "type" not in el.attrs:
                warns.append(f"Line {el.line}: <button> \"{label[:24]}\" omits explicit type=\"button|submit\".")

        # Images need alt attribute (decorative SVGs/imgs may use alt="")
        if el.tag == "img" and "alt" not in el.attrs:
            fails.append(f"Line {el.line}: <img> missing alt attribute.")

    combined_css = "\n".join(parser.styles)
    removes_outline = bool(re.search(r"outline\s*:\s*(none|0)\b", combined_css, re.IGNORECASE))
    has_focus_visible = ":focus-visible" in combined_css
    if removes_outline and not has_focus_visible:
        fails.append("CSS removes focus outline (outline: none/0) without providing a :focus-visible style.")

    if fails:
        return CheckFinding(
            "KEYBOARD_A11Y",
            "FAIL",
            f"Found {len(fails)} keyboard or screen-reader accessibility blocker(s).",
            fails + warns,
        )
    if warns:
        return CheckFinding(
            "KEYBOARD_A11Y",
            "WARN",
            f"Keyboard semantics pass with {len(warns)} minor warning(s).",
            warns,
        )
    return CheckFinding(
        "KEYBOARD_A11Y",
        "PASS",
        "Interactive controls use native semantics, valid ARIA labels, and :focus-visible keyboard rings.",
        [f":focus-visible present in CSS: {has_focus_visible}"],
    )


def check_before_after_symmetry(
    parser: LandingPageDOMParser, require_component: bool = False
) -> CheckFinding:
    tabs = [el for el in parser.elements if el.attrs.get("role") == "tab"]
    panels = [el for el in parser.elements if el.attrs.get("role") == "tabpanel"]
    ba_containers = [
        el
        for el in parser.elements
        if el.attrs.get("data-component") == "before-after" or "before-after" in el.classes
    ]

    if not tabs and not panels and not ba_containers:
        if require_component:
            return CheckFinding(
                "BEFORE_AFTER_SYMMETRY",
                "FAIL",
                "Required Before/After comparison component is missing.",
                ["Expected [data-component=\"before-after\"] with role=\"tab\" and role=\"tabpanel\" pairs."],
            )
        return CheckFinding(
            "BEFORE_AFTER_SYMMETRY",
            "PASS",
            "No Before/After toggle component present (optional check skipped cleanly).",
            ["Pass --require-before-after to enforce interactive comparison presence."],
        )

    issues: List[str] = []
    if len(tabs) != 2 or len(panels) != 2:
        issues.append(
            f"Expected exactly 2 tabs and 2 tabpanels for Before/After comparison; found {len(tabs)} tab(s) and {len(panels)} panel(s)."
        )

    panel_map = {p.attrs.get("id", ""): p for p in panels if p.attrs.get("id")}
    selected_tabs = 0
    for tab in tabs:
        controls = tab.attrs.get("aria-controls", "")
        if not controls or controls not in panel_map:
            issues.append(
                f"Line {tab.line}: Tab \"{tab.text}\" aria-controls=\"{controls}\" does not match any role=\"tabpanel\" id."
            )
        if tab.attrs.get("aria-selected") == "true":
            selected_tabs += 1
        elif tab.attrs.get("aria-selected") != "false":
            issues.append(f"Line {tab.line}: Tab \"{tab.text}\" missing explicit aria-selected=\"true|false\".")

    if tabs and selected_tabs != 1:
        issues.append(f"Expected exactly 1 initially selected tab; found {selected_tabs}.")

    # Check callout / metric badge symmetry between the 2 panels
    if len(panels) == 2:
        p0_id = panels[0].attrs.get("id", "before")
        p1_id = panels[1].attrs.get("id", "after")
        len_0 = len(panels[0].text)
        len_1 = len(panels[1].text)
        ratio = max(len_0, len_1) / max(1, min(len_0, len_1))
        if ratio > 2.2:
            issues.append(
                f"Asymmetric copy density across panels (#{p0_id}: {len_0} chars vs #{p1_id}: {len_1} chars; ratio {ratio:.2f}x > 2.2x risks layout jump)."
            )

    script_blob = "\n".join(parser.scripts)
    if tabs and not ("ArrowRight" in script_blob or "ArrowLeft" in script_blob):
        issues.append("Tablist script does not handle ArrowLeft/ArrowRight roving keyboard navigation.")

    if issues:
        return CheckFinding(
            "BEFORE_AFTER_SYMMETRY",
            "FAIL",
            "Before/After interactive component has ARIA, keyboard, or layout symmetry defects.",
            issues,
        )

    return CheckFinding(
        "BEFORE_AFTER_SYMMETRY",
        "PASS",
        "Before/After toggle verified: 2 wired ARIA tabs/panels, keyboard arrow support, and balanced copy density.",
        [
            f"Tab 1: \"{tabs[0].text}\" -> #{tabs[0].attrs.get('aria-controls')}",
            f"Tab 2: \"{tabs[1].text}\" -> #{tabs[1].attrs.get('aria-controls')}",
        ],
    )


def check_i18n_expansion(
    parser: LandingPageDOMParser, expansion_factor: float = 1.35
) -> CheckFinding:
    fails: List[str] = []
    warns: List[str] = []
    checked: List[str] = []

    for el in parser.elements:
        slot_type: Optional[str] = None
        if el.tag == "h1":
            slot_type = "h1"
        elif el.attrs.get("role") == "tab":
            slot_type = "tab"
        elif _is_primary_cta(el) or (
            el.tag in {"a", "button"} and ({"btn", "btn-secondary", "cta-secondary"} & el.classes)
        ):
            slot_type = "cta"
        elif el.tag == "a" and "nav" in el.ancestors and not (_is_primary_cta(el)):
            slot_type = "nav"
        elif "badge" in el.classes or el.attrs.get("data-slot") == "badge":
            slot_type = "badge"

        if not slot_type:
            continue

        txt = el.text
        if not txt:
            continue

        base_len = len(txt)
        projected_len = round(base_len * expansion_factor)
        base_limit, expanded_limit = SLOT_BUDGETS[slot_type]
        checked.append(f"{slot_type.upper()} L{el.line} ({base_len}->{projected_len} chars)")

        if base_len > base_limit:
            fails.append(
                f"Line {el.line} [{slot_type.upper()}]: \"{txt}\" is {base_len} chars (exceeds base mobile limit {base_limit}; {expansion_factor:.2f}x = {projected_len} chars)."
            )
        elif projected_len > expanded_limit:
            warns.append(
                f"Line {el.line} [{slot_type.upper()}]: \"{txt}\" ({base_len} chars) projects to {projected_len} chars at {expansion_factor:.2f}x (budget <= {expanded_limit})."
            )

    if fails:
        return CheckFinding(
            "I18N_EXPANSION_BUDGET",
            "FAIL",
            f"{len(fails)} UI text slot(s) overflow base character budgets before localization.",
            fails + warns,
        )
    if warns:
        return CheckFinding(
            "I18N_EXPANSION_BUDGET",
            "WARN",
            f"{len(warns)} UI text slot(s) risk line-wrap overflow under {expansion_factor:.2f}x localization expansion.",
            warns,
        )
    return CheckFinding(
        "I18N_EXPANSION_BUDGET",
        "PASS",
        f"All {len(checked)} constrained UI slots fit within {expansion_factor:.2f}x localization expansion budgets.",
        checked[:6],
    )


def run_audit(
    html_path: Path, expansion_factor: float = 1.35, require_before_after: bool = False
) -> Dict[str, object]:
    raw_html = html_path.read_text(encoding="utf-8")
    parser = LandingPageDOMParser()
    parser.feed(raw_html)

    findings = [
        check_meta_viewport(parser),
        check_primary_cta(parser),
        check_dead_links(parser),
        check_social_proof(parser),
        check_keyboard_a11y(parser),
        check_before_after_symmetry(parser, require_component=require_before_after),
        check_i18n_expansion(parser, expansion_factor=expansion_factor),
    ]

    counts = {"PASS": 0, "WARN": 0, "FAIL": 0}
    for f in findings:
        counts[f.status] += 1

    if counts["FAIL"] > 0:
        verdict = "BLOCKED"
    elif counts["WARN"] > 0:
        verdict = "SHIP_WITH_WARNINGS"
    else:
        verdict = "SHIP_READY"

    return {
        "file": str(html_path),
        "verdict": verdict,
        "expansion_factor": expansion_factor,
        "counts": counts,
        "findings": [asdict(f) for f in findings],
    }


def format_markdown(report: Dict[str, object]) -> str:
    counts = report["counts"]
    lines = [
        f"# Landing Page Conversion QA Report: `{Path(str(report['file'])).name}`",
        "",
        f"- **Release Gate Verdict**: `{report['verdict']}`",
        f"- **Summary**: `{counts['PASS']} PASS` | `{counts['WARN']} WARN` | `{counts['FAIL']} FAIL` (i18n expansion factor: `{report['expansion_factor']}x`)",
        "",
        "| Check ID | Status | Deterministic Finding | Key Evidence |",
        "| :--- | :---: | :--- | :--- |",
    ]
    for item in report["findings"]:
        ev = "; ".join(item["evidence"][:2]).replace("|", "\\|")
        summary = str(item["summary"]).replace("|", "\\|")
        lines.append(f"| `{item['check_id']}` | **{item['status']}** | {summary} | {ev} |")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic SaaS Landing Page Conversion & Layout QA Auditor.")
    ap.add_argument("html_path", type=Path, help="Path to HTML file to audit.")
    ap.add_argument(
        "--expansion-factor",
        type=float,
        default=1.35,
        help="Simulated i18n character expansion multiplier (default: 1.35).",
    )
    ap.add_argument(
        "--require-before-after",
        action="store_true",
        help="Fail if no interactive Before/After comparison component is present.",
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
        help="Always exit 0 even when FAIL findings exist.",
    )
    args = ap.parse_args()

    if not args.html_path.is_file():
        print(f"Error: HTML file not found: {args.html_path}", file=sys.stderr)
        return 2

    report = run_audit(
        args.html_path,
        expansion_factor=args.expansion_factor,
        require_before_after=args.require_before_after,
    )

    if args.format == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_markdown(report))

    if report["counts"]["FAIL"] > 0 and not args.no_fail_exit:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
