---
name: paid-funnel-diagnostics
description: Deterministic paid vs. organic acquisition funnel analyzer with Simpson's-paradox-safe aggregation, zero-denominator NA guards, Wilson 95% confidence intervals, two-proportion z-tests, and hard INSUFFICIENT_SAMPLE locks when conversions < 15 or p >= 0.05.
---

# Paid Funnel & Variant Diagnostics

> **干什么的**：对多市场、多素材变体的投放与自然流量漏斗 CSV 进行确定性归因诊断，严格隔离付费（Paid）与自然（Organic）流量，先聚合分子分母再算转化率，内置零分母 `NA` 保护、Wilson 95% 置信区间与双比例 Z 检验，在转化数 `< 15` 或 `p >= 0.05` 时强制触发 `INSUFFICIENT_SAMPLE` 样本锁，杜绝大模型把小样本噪音吹成“爆款赢家”。
> **适用落地场景与交付物**：适用于周度/季度买量复盘、A/B 素材与落地页漏斗断层定位（Hook CTR 暴跌 vs 落地页 CVR 暴跌）、多地区预算调配；交付分层统计诊断表与受统计护栏约束的预算/迭代建议。

## Agent Execution Spec

### 1. Input Contract
- **`csv_path`** *(required)*: Path to a CSV file containing columns:
  `date`, `channel_type` (`paid` | `organic`), `market`, `campaign`, `variant`, `is_control` (`true` | `false`), `spend_usd`, `impressions`, `link_clicks`, `signups`.
- **`min_conversions`** *(optional, default `15`)*: Minimum conversion count required in **both** control and treatment arms before unlocking winner/loser claims.
- **`alpha`** *(optional, default `0.05`)*: Two-sided significance threshold (`p < alpha`) for two-proportion z-tests.

### 2. Step-by-Step Workflow
1. **Execute Deterministic Funnel Math Script**
   Never compute CTR, CVR, CPA, or p-values manually in prose. Run:
   ```bash
   python3 skills/paid-funnel-diagnostics/scripts/analyze_funnel.py \
     <path/to/funnel_data.csv> \
     --min-conversions 15 \
     --alpha 0.05 \
     --format markdown
   ```
2. **Inspect Paid vs. Organic Separation**
   Review the Paid Cohort table and Organic Cohort table independently. Confirm zero organic impressions, clicks, or signups leaked into Paid CPA or Paid Signups/1k Impressions.
3. **Locate the Exact Funnel Breakpoint on Unlocked Variants**
   - **`SIGNIFICANT_HOOK_DROPOFF` / `SIGNIFICANT_HOOK_WIN`**: Driven by `Link CTR` divergence (`p_ctr < 0.05`) while `Click-to-Signup CVR` remains stable -> Action belongs in **ad creative / thumb-stop hook / audience targeting**, NOT landing page redesign.
   - **`SIGNIFICANT_LANDING_DROPOFF` / `SIGNIFICANT_LANDING_WIN`**: Driven by `Click-to-Signup CVR` divergence (`p_cvr < 0.05`) -> Action belongs in **message match / landing page load & CTA clarity**.
   - **`SIGNIFICANT_E2E_WINNER` / `SIGNIFICANT_E2E_DROP`**: End-to-end `Signups / 1k Impr` shift passes both `conversions >= 15` and `p_e2e < 0.05`.
4. **Respect Hard Sample Locks**
   For every row tagged `INSUFFICIENT_SAMPLE` or `ZERO_DENOMINATOR_NA`, explicitly report that budget reallocation is **locked** pending additional sample accumulation (or instrumentation verification for zero-click rows).

### 3. Hard Guardrails
- **NEVER average daily percentages**: All rates (`Link CTR`, `Click-to-Signup CVR`, `Signups/1k Impr`, `CPA`) must come from summed cohort numerators divided by summed cohort denominators.
- **NEVER crown a small-sample winner**: Even if a variant exhibits `3x` higher apparent CVR or `50%` lower CPA, if `signups < 15` or `p >= 0.05`, declaring it a "winning creative" or recommending budget scaling is a critical failure.
- **NEVER divide by zero or coerce zero denominators to `0.00%`**: Zero impressions or zero link clicks must render as `NA`.
- **Strict Fact vs. Hypothesis Separation**: Reported rates, Wilson CIs, and p-values are **`[OBSERVED FACT]`**; root-cause explanations for *why* creative fatigue or locale mismatch happened must be tagged **`[HYPOTHESIS]`**.

### 4. Output Schema
Structure every diagnostic response as follows:

```markdown
## 1. Executive Statistical Summary
- **Unlocked Statistically Significant Findings**: `<count & 1-line headline per unlocked variant>`
- **Locked Small-Sample / Noise Variants (`INSUFFICIENT_SAMPLE`)**: `<list variants blocked from scaling>`
- **Instrumentation / Zero-Denominator Flags (`NA`)**: `<list any 0-click or 0-signup cohorts>`

## 2. Paid Funnel Cohort Table (Deterministic Math)
<Markdown table from analyze_funnel.py including Wilson 95% CI, p-values, CPA, and Verdict Tag>

## 3. Organic Baseline Reference (Unblended)
<Separate Organic table from analyze_funnel.py>

## 4. Guarded Next Actions & Hypotheses
- **[OBSERVED FACT]** `<metric delta + CI + p-value>` -> **Allowed Operational Action** (`Pause / Scale / Hold for Sample`).
- **[HYPOTHESIS]** `<creative or landing-page root cause hypothesis + next controlled test>`.
```

### 5. Reference Example
- Multi-market (`US`, `JP`, `DE`) paid + organic dataset for **SnapLayer**: `skills/paid-funnel-diagnostics/examples/q4_paid_social.csv`
- Quick verification:
  ```bash
  python3 skills/paid-funnel-diagnostics/scripts/analyze_funnel.py \
    skills/paid-funnel-diagnostics/examples/q4_paid_social.csv
  ```
