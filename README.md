# AI Growth & Creative Engineering Skills (`ai-growth-creative-skills`)

Deterministic, zero-dependency agent skills for **SaaS Conversion QA, Paid Funnel Attribution, KOL/Creator Screening, Social Carousel Layout Linting, and Scientific Prompt Evaluation**.

> **项目定位（中文速览）**：告别只有几行口水话提示词的“建议型 Wrapper”。本仓库中的每一个 Agent Skill 都将**领域决策规范（AI-First Execution Spec）**与**零第三方依赖的 Python 3 标准库确定性脚本（`scripts/*.py`）**深度绑定，用精确的 DOM 解析、Wilson 置信区间与 Z 检验小样本锁、中位数偏度去水、WCAG 相对亮度对比度公式及 SHA-256 盲测集防泄露哈希，彻底消除大模型在增长与创意质检中的数学幻觉与过拟合结论。

---

## Why Deterministic Skills Beat Raw LLM Prompts

Raw LLMs routinely fail growth and creative QA workflows in predictable ways:
1. **Small-Sample Hallucinations**: Crowning a `6-signup` ad micro-test as a "winning variant" or blending zero-spend organic viral traffic into paid CPA benchmarks.
2. **Creator Mean-View Traps**: Pricing influencer sponsorships off raw average views inflated by a single `920k` viral meme (`Mean/Median > 12x`) or paid Spark boosts.
3. **Canvas Typography & Safe-Zone Blindness**: Approving `22px` text on a `1080px` carousel slide (which renders at an unreadable `7.6px` inside a `375px` mobile feed) or placing copy underneath `9:16` Reels/TikTok UI chrome.
4. **Overfit Prompt Tweaks**: Bundling 3 prompt edits into one trial and declaring victory without checking for regressions on disjoint blind holdout cases.

Every skill in this repository pairs an explicit **Input Contract + Hard Anti-Hallucination Guardrails + Output Schema** (`SKILL.md`) with a **Python 3 stdlib CLI verifier** (`scripts/*.py`) and **realistic SaaS reference datasets** (`examples/*`, grounded in **SnapLayer** and **FlowNote**).

---

## Skill Matrix

| Skill | Core Deterministic Guardrail (`scripts/*.py`) | Primary Input -> Deliverable |
| :--- | :--- | :--- |
| [`landing-page-conversion-qa`](skills/landing-page-conversion-qa/SKILL.md) | [`audit_landing_page.py`](skills/landing-page-conversion-qa/scripts/audit_landing_page.py) — Audits `<meta viewport>`, single-focus primary CTA hierarchy, broken `#anchor` DOM targets, unattributed social proof, keyboard/`:focus-visible` ARIA semantics, Before/After toggle symmetry, and `1.35x` i18n string expansion budgets. | `.html` landing page -> `SHIP_READY` / `BLOCKED` DOM matrix & minimal patch plan |
| [`paid-funnel-diagnostics`](skills/paid-funnel-diagnostics/SKILL.md) | [`analyze_funnel.py`](skills/paid-funnel-diagnostics/scripts/analyze_funnel.py) — Splits Paid vs. Organic cohorts, sums numerators/denominators before dividing, guards zero denominators as `NA`, computes Wilson 95% CIs & two-proportion z-test p-values, and locks cohorts as `INSUFFICIENT_SAMPLE` when `conversions < 15` or `p >= 0.05`. | Multi-market funnel `.csv` -> Unblended cohort diagnostics & statistically unlocked action plan |
| [`creator-screening-and-audit`](skills/creator-screening-and-audit/SKILL.md) | [`evaluate_creators.py`](skills/creator-screening-and-audit/scripts/evaluate_creators.py) — Computes Mean vs. Median views, flags `Viral Skew > 2.5x` outliers, strips boosted posts into a Trimmed Organic Baseline, calculates Audience-Fit Weighted eCPM, and emits deal tags + 3-anchor rough-cut QA (`First Brand Sight` / `First Product Action` / `First Value Proof`). | Creator shortlist `.csv` + draft script/cut -> `REBOOK_CREATOR` / `LICENSE_WINNING_CLIP_ONLY` / `REQUEST_AUDIENCE_SCREENSHOT` / `PASS` |
| [`social-carousel-layout`](skills/social-carousel-layout/SKILL.md) | [`lint_carousel_spec.py`](skills/social-carousel-layout/scripts/lint_carousel_spec.py) — Validates `1:1`, `4:5`, and `9:16` JSON specs against IEC 61966-2-1 WCAG contrast ratios, `375px` mobile-feed rendered font floors, platform UI overlay safe zones, `<= 1` visual-delta cognitive budgets, and `en`/`de`/`ja` line-wrap bounds. | Multi-aspect carousel `.json` -> `EXPORT_READY` / `BLOCKED` pixel & contrast lint report |
| [`controlled-prompt-eval`](skills/controlled-prompt-eval/SKILL.md) | [`verify_holdout_eval.py`](skills/controlled-prompt-eval/scripts/verify_holdout_eval.py) — Enforces single-variable trial isolation, SHA-256 + token-Jaccard disjointness between induction and blind holdout prompts, Win/Neutral/Regression delta tables, and hard rule-freeze blocks when `holdout_count < 3` or `regressions > 0`. | Experiment log `.json` -> `FREEZE_APPROVED` / `BLOCKED_*` scientific release gate |

---

## Quick Start & Zero-Dependency Verification

Requires **Python 3.9+** (100% standard library — zero `pip install` needed). Run all 5 deterministic verifiers from the repository root:

```bash
# 1. SaaS Landing Page Conversion & Accessibility QA (SnapLayer interactive Before/After hero)
python3 skills/landing-page-conversion-qa/scripts/audit_landing_page.py \
  skills/landing-page-conversion-qa/examples/snaplayer_hero.html \
  --require-before-after

# 2. Paid vs. Organic Funnel Attribution & Small-Sample Lock Diagnostics
python3 skills/paid-funnel-diagnostics/scripts/analyze_funnel.py \
  skills/paid-funnel-diagnostics/examples/q4_paid_social.csv

# 3. KOL / Creator Shortlist Viral-Skew & Weighted eCPM Screening
python3 skills/creator-screening-and-audit/scripts/evaluate_creators.py \
  skills/creator-screening-and-audit/examples/creator_shortlist.csv

# 4. Multi-Aspect (4:5 + 9:16) & Trilingual (EN/DE/JA) Social Carousel Layout Linting
python3 skills/social-carousel-layout/scripts/lint_carousel_spec.py \
  skills/social-carousel-layout/examples/product_launch_carousel.json

# 5. Single-Variable Prompt Iteration & Blind Holdout Disjointness Verification
python3 skills/controlled-prompt-eval/scripts/verify_holdout_eval.py \
  skills/controlled-prompt-eval/examples/motion_rule_eval_log.json \
  --require-approved-trial
```

Every CLI tool also supports `--format json` for structured agent-to-agent pipelines.

---

## Repository Layout

```text
ai-growth-creative-skills/
├── README.md
├── LICENSE
└── skills/
    ├── landing-page-conversion-qa/
    │   ├── SKILL.md
    │   ├── scripts/audit_landing_page.py
    │   └── examples/snaplayer_hero.html
    ├── paid-funnel-diagnostics/
    │   ├── SKILL.md
    │   ├── scripts/analyze_funnel.py
    │   └── examples/q4_paid_social.csv
    ├── creator-screening-and-audit/
    │   ├── SKILL.md
    │   ├── scripts/evaluate_creators.py
    │   └── examples/
    │       ├── creator_shortlist.csv
    │       └── script_cut_review_case.md
    ├── social-carousel-layout/
    │   ├── SKILL.md
    │   ├── scripts/lint_carousel_spec.py
    │   └── examples/product_launch_carousel.json
    └── controlled-prompt-eval/
        ├── SKILL.md
        ├── scripts/verify_holdout_eval.py
        └── examples/motion_rule_eval_log.json
```

---

## Installation for AI Coding & Growth Agents

Copy any skill folder (or the entire `skills/` directory) into your agent's skill discovery path:

```bash
cp -R skills/* ~/.agents/skills/
```

## License

Released under the [MIT License](LICENSE).
