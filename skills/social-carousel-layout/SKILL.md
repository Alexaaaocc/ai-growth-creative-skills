---
name: social-carousel-layout
description: Deterministic JSON layout linter for 1:1, 4:5, and 9:16 social carousels and launch posters. Enforces WCAG 2.1 hex contrast ratios, 375px mobile-feed rendered font legibility, platform UI overlay safe zones, single-delta-per-slide cognitive budgets, and multi-locale text overflow checks.
---

# Social Carousel & Poster Layout Linter

> **干什么的**：对 `1:1`、`4:5`、`9:16` 社媒多图（Carousel）与功能发布海报的 JSON 排版规范做确定性几何与可读性校验，精确计算 WCAG 2.1 十六进制色彩对比度、手机信息流 `375px` 缩放后的真实渲染字号、平台 UI 遮挡安全区（Reels/TikTok/小红书/LinkedIn 顶底与右侧按钮区）、单页单一视觉变量（Single-Delta）认知负荷及多语言最长文案换行溢出。
> **适用落地场景与交付物**：适用于 SaaS 新功能发布多图、小红书/Instagram/LinkedIn 增长图文与竖版海报排产前质检；交付逐页逐变体的排版合规矩阵与精确像素级坐标/字号/色值修正值。

## Agent Execution Spec

### 1. Input Contract
- **`spec_json_path`** *(required)*: Path to a JSON carousel specification declaring `product`, `locales`, and `variants` (`1:1` = `1080x1080`, `4:5` = `1080x1350`, `9:16` = `1080x1920`), where each slide contains `background_hex`, `visual_deltas` (integer count of state changes shown on that slide), `focal_elements`, and `elements[]` (`id`, `role` in `headline|body|badge`, `font_px`, `font_weight`, `line_height`, `max_lines`, `fg_hex`, `bg_hex`, `box: {x, y, width, height}`, `copy_by_locale`).

### 2. Step-by-Step Workflow
1. **Run Deterministic Layout & Contrast Linter**
   Never estimate contrast ratios or mobile legibility visually from raw pixel integers. Run:
   ```bash
   python3 skills/social-carousel-layout/scripts/lint_carousel_spec.py \
     <path/to/carousel_spec.json> \
     --mobile-viewport-px 375 \
     --format markdown
   ```
2. **Audit All 5 Geometric & Perceptual Invariants**
   - **`WCAG_CONTRAST`**: Normal text requires `>= 4.5:1` (`AA`); large text (`>= 24px` at `375px` viewport, or `>= 18.66px` bold `>= 700`) requires `>= 3.0:1`.
   - **`MOBILE_375_FONT_SIZE`**: Canvas `font_px * (375 / canvas_width)` must be `>= 20.0px` for `headline`, `>= 13.5px` for `body`, and `>= 11.0px` for `badge`.
   - **`SAFE_ZONE_MARGINS`**:
     - `1:1` (`1080x1080`): `left/right >= 64px`, `top >= 72px`, `bottom >= 96px`
     - `4:5` (`1080x1350`): `left/right >= 64px`, `top >= 80px`, `bottom >= 110px`
     - `9:16` (`1080x1920`): `top >= 220px`, `bottom >= 380px`, `left >= 64px`, `right >= 132px` (clears Reels/Shorts/TikTok chrome & action rail)
   - **`COGNITIVE_LOAD_BUDGET`**: `visual_deltas <= 1` per slide, `focal_elements <= 3`, total words per slide `<= 28` in every locale.
   - **`LOCALE_OVERFLOW`**: CJK-aware glyph width projection across all `copy_by_locale` entries must fit within `max_lines` and `box.height`.
3. **Patch Coordinates / Tokens & Re-Verify**
   Adjust offending `font_px`, `box` coordinates, hex pairs, or bloated slide copy, then re-run `lint_carousel_spec.py` until `0 FAIL`.

### 3. Hard Guardrails
- **NEVER use desktop/web CSS pixel intuition (`16px`–`24px`) on `1080px` canvases**: `20px` on a `1080px` slide shrinks to `6.9px` on a `375px` phone feed—completely illegible. Always verify `375px` scaled pixel sizes (`>= 39px` canvas body, `>= 58px` canvas headline).
- **NEVER reuse `4:5` bottom coordinates directly on `9:16`**: Anything placed below `y = 1540` (`1920 - 380`) or right of `x = 948` (`1080 - 132`) on `9:16` will collide with caption drawers and engagement icons.
- **NEVER pack two feature deltas onto a single carousel slide**: Split multi-delta slides into consecutive slides so `visual_deltas == 1`.
- **Zero Guessed Contrast Numbers**: Report exact contrast ratios calculated via IEC 61966-2-1 relative luminance from `lint_carousel_spec.py`.

### 4. Output Schema
```markdown
## 1. Layout Lint Verdict
- **Overall Status**: `EXPORT_READY` | `EXPORT_WITH_WARNINGS` | `BLOCKED`
- **Variants Audited**: `<e.g. 4:5 (1080x1350), 9:16 (1080x1920)>`
- **Locales Audited**: `<e.g. en, de, ja>`

## 2. Slide-by-Slide Verification Table
<Markdown table from lint_carousel_spec.py reporting min WCAG ratio, min 375px font size, safe-zone clearance, cognitive budget, and locale line fit>

## 3. Exact Pixel / Hex / Copy Corrections
- **[Variant · Slide N · Element ID]** `<violation>` -> `<exact replacement coordinate, font_px, hex, or shortened copy>`.
```

### 5. Reference Example
- 5-slide multi-variant (`4:5` + `9:16`), trilingual (`en`, `de`, `ja`) launch spec for **FlowNote 3.0**: `skills/social-carousel-layout/examples/product_launch_carousel.json`
- Quick verification:
  ```bash
  python3 skills/social-carousel-layout/scripts/lint_carousel_spec.py \
    skills/social-carousel-layout/examples/product_launch_carousel.json
  ```
