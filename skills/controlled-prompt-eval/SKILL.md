---
name: controlled-prompt-eval
description: Enforces scientific single-variable prompt and system-rule iteration with SHA-256 + token-Jaccard data-leakage detection between induction and blind holdout cases, win/regression/neutral delta matrices, and hard freeze blocks when holdout N < 3 or regressions > 0.
---

# Controlled Prompt & Rule Holdout Evaluation

> **干什么的**：为 Prompt 与 Agent 规则迭代提供严格的实验科学门禁，自动校验每次实验是否仅改动单一变量（Single-Variable Isolation）、用 SHA-256 哈希与词集相似度阻断训练集（Induction）与盲测集（Blind Holdout）的数据泄露、统计胜负平增量表，并在盲测样本 `< 3` 或出现任何盲测回退（`regressions > 0`）时硬性阻止规则冻结上线。
> **适用落地场景与交付物**：适用于生成式创意 Prompt 优化、代码生成/动效规则调优、Agent System Prompt 升级回归测试；交付防过拟合实验审计表与可冻结规则签发结论（`FREEZE_APPROVED` / `BLOCKED_*`）。

## Agent Execution Spec

### 1. Input Contract
- **`eval_log_json_path`** *(required)*: Path to a JSON evaluation log containing:
  - `task_domain` & `baseline_version`
  - `induction_cases[]`: `{case_id, prompt_input}` used to inspect errors and formulate candidate rules
  - `blind_holdout_cases[]`: `{case_id, prompt_input}` held strictly unseen during rule authoring (`>= 3` required)
  - `trials[]`: `{trial_id, parent_version, changed_variables[], rule_summary, induction_scores: {case_id: {baseline, candidate}}, holdout_scores: {case_id: {baseline, candidate}}}`
- **`min_holdout_cases`** *(optional, default `3`)*: Minimum required disjoint blind holdout cases.

### 2. Step-by-Step Workflow
1. **Run Deterministic Holdout & Leakage Verifier**
   Before recommending any prompt or system-rule merge, execute:
   ```bash
   python3 skills/controlled-prompt-eval/scripts/verify_holdout_eval.py \
     <path/to/eval_log.json> \
     --min-holdout 3 \
     --format markdown
   ```
2. **Audit the Four Scientific Invariants**
   - **Invariant 1 — Single-Variable Isolation**: `len(changed_variables) == 1`. Changing timing + layout + tone simultaneously makes credit assignment impossible (`BLOCKED_CONFOUNDED`).
   - **Invariant 2 — Zero Holdout Leakage**: Zero shared `case_id`, zero canonical SHA-256 input collisions, and zero `>= 0.85` token-Jaccard near-duplicates between `induction_cases` and `blind_holdout_cases` (`BLOCKED_DATA_LEAKAGE`).
   - **Invariant 3 — Blind Holdout Sample Floor**: `len(blind_holdout_cases) >= 3` (`BLOCKED_HOLDOUT_LT_3`).
   - **Invariant 4 — Zero Blind Holdout Regression + Positive Lift**: `holdout_regressions == 0` AND `holdout_wins >= 1` (`BLOCKED_HOLDOUT_REGRESSION` / `BLOCKED_NO_HOLDOUT_GAIN`).
3. **Authorize Freeze Only on `FREEZE_APPROVED`**
   If a trial wins on `induction_cases` (`+4 / 0 / 0`) but causes even `1` regression on `blind_holdout_cases`, reject the freeze, isolate the failing holdout boundary condition without moving that holdout prompt into the induction text verbatim, and run a new single-variable trial.

### 3. Hard Guardrails
- **NEVER freeze a prompt rule tested only on the cases that inspired it**: Induction-only wins measure memorization/overfitting, not generalization.
- **NEVER bundle multiple rule edits into one trial**: Split multi-knob prompt rewrites into sequential single-variable trials.
- **NEVER copy or lightly paraphrase a blind holdout prompt into the induction set or few-shot examples**: `verify_holdout_eval.py` hashes normalized inputs and checks token Jaccard overlap (`>= 0.85`) to catch leakage.
- **NEVER excuse a holdout regression via average score increase**: A candidate rule that raises mean score while breaking an existing passing holdout case remains `BLOCKED_HOLDOUT_REGRESSION`.

### 4. Output Schema
```markdown
## 1. Dataset Integrity & Leakage Audit
- **Induction Set**: `<N>` cases | **Blind Holdout Set**: `<M>` cases (Min required: `3`)
- **Hash & Near-Duplicate Leakage Check**: `CLEAN (0 collisions)` | `LEAKAGE_DETECTED (<details>)`

## 2. Trial Progression & Freeze Gate Matrix
<Markdown table from verify_holdout_eval.py showing Changed Variables, Induction W/N/R, Holdout W/N/R, and Freeze Gate Status>

## 3. Release Decision & Next Iteration Directive
- **Approved Rule to Freeze**: `<trial_id + rule_summary>` (or `NONE — ALL CANDIDATES BLOCKED`)
- **Blocked Trial Diagnostics**: `<exact reason each rejected trial was blocked and how to isolate the next single-variable test>`
```

### 5. Reference Example
- 3-trial UI motion-callout prompt rule iteration log for **SnapLayer** (demonstrating a confounded multi-knob trial, an overfit regression trial, and a clean holdout-verified freeze): `skills/controlled-prompt-eval/examples/motion_rule_eval_log.json`
- Quick verification:
  ```bash
  python3 skills/controlled-prompt-eval/scripts/verify_holdout_eval.py \
    skills/controlled-prompt-eval/examples/motion_rule_eval_log.json
  ```
