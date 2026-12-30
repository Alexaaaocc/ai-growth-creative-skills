---
name: landing-page-conversion-qa
description: Deterministic HTML static & conversion-risk QA for SaaS landing pages. Audits viewport responsiveness, above-the-fold CTA hierarchy, broken/dead anchor targets, unattributed social proof, keyboard/ARIA accessibility, interactive Before/After toggle symmetry, and 1.35x localization text-expansion budgets.
---

# Landing Page Conversion & Layout Risk QA

> **干什么的**：对 SaaS 落地页 HTML 进行确定性转化漏斗与前端布局风险审计，用标准库 DOM 解析器替代大模型“凭感觉看代码”，精准拦截失效锚点、主按钮焦点分散、无出处虚假背书、键盘无障碍缺失、Before/After 交互面板不对称及多语言 1.35 倍字符膨胀溢出。
> **适用落地场景与交付物**：适用于产品上线前自检、AI 生成落地页验收、多语言出海改版 QA；交付结构化审计报告（PASS/WARN/FAIL 矩阵 + 精确行号/元素定位 + 最小化修复补丁）。

## Agent Execution Spec

### 1. Input Contract
- **`html_path`** *(required)*: Path to a local `.html` file containing a full page or self-contained hero/section document.
- **`target_locale_expansion`** *(optional, default `1.35`)*: Multiplier simulating EN -> DE/FR/ES string expansion in constrained UI slots (buttons, nav links, toggle tabs, badges, hero H1).
- **`require_before_after`** *(optional, boolean, default `false`)*: Enforce presence and structural symmetry of an interactive Before/After value-proof component.

### 2. Step-by-Step Workflow
1. **Run Deterministic Static & DOM Audit First**
   Execute the zero-dependency auditor before writing any qualitative critique:
   ```bash
   python3 skills/landing-page-conversion-qa/scripts/audit_landing_page.py \
     <path/to/page.html> \
     --expansion-factor 1.35 \
     --format markdown
   ```
   *(Append `--format json` when chaining into automated repair loops, or `--require-before-after` for interactive product-comparison heroes.)*
2. **Triage Deterministic Findings by Severity**
   - **`FAIL` ( Ship-Blocker )**: Missing/zoom-locked `<meta name="viewport">`, zero primary CTAs or `> 2` competing primary CTA destinations, dead `href="#"` / unresolved `#anchor` targets, non-semantic click handlers lacking keyboard focus/ARIA, broken Before/After `aria-controls` -> panel `id` wiring, or base copy already overflowing mobile slot budgets.
   - **`WARN` ( Conversion / i18n Friction )**: Generic primary CTA verbs (`Submit`, `Learn More`, `Click Here`), social proof quotes missing role/company or concrete workflow metric attribution, or copy that fits in English but exceeds slot capacity at `1.35x` localization expansion.
3. **Formulate Conversion Hypotheses Separately**
   Only after reporting deterministic DOM facts may you propose copywriting or visual-hierarchy improvements—and every subjective suggestion must be labeled **`[HYPOTHESIS]`** with an explicit test metric (e.g., Hero Primary CTA Click-Through Rate).
4. **Verify Post-Fix Cleanliness**
   After applying any HTML/CSS edits, re-run `audit_landing_page.py` and confirm `0 FAIL` (exit code `0`) before declaring QA complete.

### 3. Hard Guardrails
- **NEVER eyeball character counts or anchor validity**: Always trust `audit_landing_page.py` measurements over token-level estimation.
- **NEVER fabricate social proof to fix an attribution warning**: If a testimonial lacks a real name, role, company, or verified source, instruct the user to supply verified customer evidence or remove the unattributed claim—never invent fictional customer quotes or metrics.
- **NEVER remove focus outlines without `:focus-visible` replacement**: Removing browser focus rings (`outline: none`) without an explicit `:focus-visible` rule fails keyboard accessibility QA.
- **Strict Fact vs. Hypothesis Separation**: DOM violations (`missing id="pricing" for href="#pricing"`) are **`[OBSERVED FACT]`**; predicted conversion lift numbers are strictly forbidden unless backed by measured experiment data.

### 4. Output Schema
Return your final QA review in the following four-section Markdown structure:

```markdown
## 1. Release Gate Verdict
- **Status**: `SHIP_READY` | `SHIP_WITH_WARNINGS` | `BLOCKED`
- **Summary Counts**: `<N> PASS` | `<N> WARN` | `<N> FAIL`

## 2. Deterministic Audit Matrix (Observed Facts)
<Embed or summarize the table emitted by audit_landing_page.py with check IDs, statuses, and exact element evidence>

## 3. Required Code Fixes (Deterministic Blockers & Warnings)
- **[Check ID]** `<selector / line>` -> Concrete minimal HTML/CSS/ARIA patch.

## 4. Conversion Optimization Hypotheses (Non-Blocking)
- **[HYPOTHESIS]** `<observation>` -> `<proposed A/B change>` (Target metric: `<e.g. Hero CTA CTR / Toggle Engagement Rate>`).
```

### 5. Reference Example
- Clean passing interactive SaaS hero: `skills/landing-page-conversion-qa/examples/snaplayer_hero.html`
- Quick verification:
  ```bash
  python3 skills/landing-page-conversion-qa/scripts/audit_landing_page.py \
    skills/landing-page-conversion-qa/examples/snaplayer_hero.html
  ```
