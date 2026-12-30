---
name: creator-screening-and-audit
description: Screens KOL/creator shortlists using viral-skew detection (Mean/Median > 2.5), boosted-post exclusion, trimmed organic baselines, and audience-fit weighted eCPM, paired with a 3-anchor timestamped script & rough-cut QA framework.
---

# Creator Screening & Script/Cut Audit

> **干什么的**：用确定性统计脚本穿透达人近期数据的“单条爆款均值幻觉”和“买量加热注水（Boosted Posts）”，自动计算中位数偏度比（Mean/Median > 2.5 标记单条异常值）、剔除加热帖后的修剪自然基线（Trimmed Organic Baseline）与受众匹配加权 eCPM，并结合三锚点（首现品牌 / 首次实操 / 首次价值验证）审核脚本与粗剪。
> **适用落地场景与交付物**：适用于 SaaS / 工具产品 KOL 投放选号议价、爆款单条素材买断决策、达人脚本与视频粗剪验收；交付结构化选号决策表（`REBOOK_CREATOR` / `LICENSE_WINNING_CLIP_ONLY` / `REQUEST_AUDIENCE_SCREENSHOT` / `PASS`）及秒级粗剪修改单。

## Agent Execution Spec

### 1. Input Contract
- **Mode A — Creator Shortlist Screening (`csv_path`)**:
  CSV containing `creator_handle`, `platform`, `niche`, `quote_usd`, `audience_fit_score` (`0.0`–`1.0`), `audience_screenshot_verified` (`true` | `false`), `recent_views_pipe` (pipe-delimited recent post views, e.g. `41000|38500|...`), `boosted_flags_pipe` (`0` = organic, `1` = paid boost/Spark), `winning_clip_views`.
- **Mode B — Script & Rough-Cut 3-Anchor Audit**:
  Draft creator script or timestamped rough-cut transcript + visual log, audited against the 3 mandatory retention anchors:
  1. **`First Brand Sight`** (Target: `<= 3.0s` short-form / `<= 15.0s` mid-form integration)
  2. **`First Product Action`** (Target: `<= 7.0s` short-form / `<= 25.0s` mid-form — real cursor/UI action, never static logo talk)
  3. **`First Value Proof`** (Target: `<= 13.0s` short-form / `<= 40.0s` mid-form — visible before/after output delta)

### 2. Step-by-Step Workflow
1. **Run Deterministic Creator Evaluator First (Mode A)**
   Never divide a creator's quote by their raw average views. Execute:
   ```bash
   python3 skills/creator-screening-and-audit/scripts/evaluate_creators.py \
     <path/to/creator_shortlist.csv> \
     --max-weighted-ecpm 45.0 \
     --min-organic-views 8000 \
     --format markdown
   ```
2. **Enforce Decision Tag Rules**
   - **`REBOOK_CREATOR`**: Consistent repeatable organic baseline (`Viral Skew <= 2.5`), `Weighted eCPM <= threshold`, high niche fit (`>= 0.70`), AND verified audience demographics screenshot on file.
   - **`LICENSE_WINNING_CLIP_ONLY`**: Triggered when `Viral Skew > 2.5` (`SINGLE_HIT_OUTLIER`) or paid boost inflation distorts raw mean, **if** the creator owns a proven high-reach product/workflow clip (`>= 100k views`) worth licensing for paid whitelisting/ads rather than paying a full organic post fee.
   - **`REQUEST_AUDIENCE_SCREENSHOT`**: Unit economics pass on organic baseline, but first-party analytics screenshot (geo / job-role split) has not been verified yet. Hold contract signature until verified.
   - **`PASS`**: Trimmed organic baseline falls below floor, weighted eCPM exceeds ceiling without a licensable hit clip, or audience fit is misaligned.
3. **Audit Script or Rough Cut Against the 3 Anchors (Mode B)**
   Log exact timestamps (`MM:SS`) for `First Brand Sight`, `First Product Action`, and `First Value Proof` (see `examples/script_cut_review_case.md`). Flag throat-clearing intros, feature-list monologues without UI motion, or delayed payoff frames.

### 3. Hard Guardrails
- **NEVER price sponsorships on Raw Mean Views**: A single `900k` viral meme across nine `7k` posts produces a `96k` mean that overstates expected next-post delivery by `> 12x`. Always price on **Trimmed Organic Baseline**.
- **NEVER include boosted/Spark posts in organic baseline calculations**: Paid amplification inflates historical view counts without guaranteeing organic distribution on future posts.
- **NEVER approve wire/contract execution without audience screenshot verification**: Unverified geo/persona fit stays locked at `REQUEST_AUDIENCE_SCREENSHOT`.
- **Zero Fabricated Creator Metrics**: Only cite view counts, skew ratios, and eCPMs emitted by `evaluate_creators.py` or timestamps explicitly present in the provided script/cut.

### 4. Output Schema
```markdown
## 1. Creator Shortlist Verdict Table
<Embed deterministic Markdown table from evaluate_creators.py>

## 2. Deal & Negotiation Directives
- **`@handle` (`<DECISION_TAG>`)**: `[OBSERVED FACT]` <Skew Ratio, Boosted Post Count, Trimmed Organic Baseline, Weighted eCPM> -> **Concrete Deal Action** (Target counter-offer USD at threshold eCPM, clip-licensing terms, or screenshot request).

## 3. 3-Anchor Script / Rough-Cut Audit (When Script/Video Provided)
| Anchor | Target Window | Observed Timestamp | Status | Concrete Frame/Line Edit |
| :--- | :---: | :---: | :---: | :--- |
| First Brand Sight | `<= 00:03` | `<MM:SS>` | `PASS/FAIL` | `<exact cut>` |
| First Product Action | `<= 00:07` | `<MM:SS>` | `PASS/FAIL` | `<exact UI action>` |
| First Value Proof | `<= 00:13` | `<MM:SS>` | `PASS/FAIL` | `<exact before/after proof>` |
```

### 5. Reference Examples
- 6-creator shortlist dataset (viral outlier, boosted trap, unverified audience hold, niche winners): `skills/creator-screening-and-audit/examples/creator_shortlist.csv`
- 3-anchor Before/After rough-cut audit case for **SnapLayer**: `skills/creator-screening-and-audit/examples/script_cut_review_case.md`
- Quick verification:
  ```bash
  python3 skills/creator-screening-and-audit/scripts/evaluate_creators.py \
    skills/creator-screening-and-audit/examples/creator_shortlist.csv
  ```
