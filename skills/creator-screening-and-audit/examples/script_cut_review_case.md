# 3-Anchor Script & Rough-Cut Audit Case: SnapLayer 45s Short-Form Integration

- **Creator**: `@ui_craft_hana` (YouTube Shorts / 9:16 Vertical)
- **Product**: **SnapLayer** — Browser extension converting live UI screenshots into editable SVG/Figma vector layers
- **Format Window Targets (Short-Form <= 60s)**:
  - `First Brand Sight <= 00:03`
  - `First Product Action <= 00:07`
  - `First Value Proof <= 00:13`

---

## 1. Rough-Cut v1 Audit (REJECTED — Delayed Payoff & Monologue Intro)

### Observed Timeline Log
- `00:00 – 00:09`: Talking-head intro at desk: *"Hey designers, have you ever been in a sprint review where a PM drops a super blurry screenshot in Slack and asks you to tweak two buttons?"* (Zero UI on screen)
- `00:09 – 00:16`: Cut to static SnapLayer Chrome Web Store listing page while explaining pricing tiers. (**First Brand Sight at `00:09`**)
- `00:16 – 00:24`: Opens a live SaaS checkout screen and clicks the SnapLayer toolbar shortcut `Cmd+Shift+S`. (**First Product Action at `00:18`**)
- `00:24 – 00:35`: Pastes captured frame into Figma and expands the editable auto-layout layer tree. (**First Value Proof at `00:27`**)
- `00:35 – 00:45`: Verbal CTA to try SnapLayer free.

### Deterministic 3-Anchor Verdict (Rough-Cut v1)

| Anchor | Target Window | Observed Timestamp | Status | Retention Risk Diagnosis |
| :--- | :---: | :---: | :---: | :--- |
| **First Brand Sight** | `<= 00:03` | `00:09` | **FAIL** (`+6s` late) | 9 seconds of generic talking-head setup causes >45% swipe-away before product context appears. |
| **First Product Action** | `<= 00:07` | `00:18` | **FAIL** (`+11s` late) | Static Chrome Web Store screenshot at `00:09` shows installation friction instead of core workflow motion. |
| **First Value Proof** | `<= 00:13` | `00:27` | **FAIL** (`+14s` late) | The vector layer-tree reveal—the single highest-curiosity visual—is buried past the midpoint of the clip. |

---

## 2. Revised Cut v2 (APPROVED — Front-Loaded Visual Proof)

### Frame-Level Edit Prescription Applied
1. **Cold-Open Swap (`00:00 – 00:03`)**: Start on split-screen macro capture—top half blurry zoomed PNG (`checkout.png`), bottom half live **SnapLayer** HUD badge snapping DOM bounds into crisp `#6366F1` vector guides.
   - *VO*: *"Stop rebuilding blurry PM screenshots in Figma by hand."* -> **`First Brand Sight` at `00:01.5` (`PASS`)**
2. **Immediate Shortcut Trigger (`00:03 – 00:06`)**: Cursor hits `Cmd+Shift+S` on a live web pricing card; **SnapLayer** overlay highlights 18 detected DOM vector nodes in real time.
   - *VO*: *"Hit one SnapLayer shortcut on any live web UI..."* -> **`First Product Action` at `00:04.0` (`PASS`)**
3. **Instant Paste Payoff (`00:06 – 00:11`)**: Hard cut to blank Figma canvas -> `Cmd+V` -> full editable auto-layout frame pops in; cursor double-clicks button label and edits live Inter text + `16px` padding token.
   - *VO*: *"...and paste real editable SVG text and auto-layout padding straight onto your canvas."* -> **`First Value Proof` at `00:09.5` (`PASS`)**
4. **Workflow Depth & Credible Proof (`00:11 – 00:36`)**: Shows local-only DOM serialization (safe for private staging apps) and automatic WCAG contrast token check.
5. **Single Focused CTA (`00:36 – 00:42`)**: On-screen pinned comment pointer: *"Grab the free SnapLayer Chrome extension—link in pinned comment."*

### Post-Revision 3-Anchor Verification

| Anchor | Target Window | Revised Timestamp | Status | Verified Frame Evidence |
| :--- | :---: | :---: | :---: | :--- |
| **First Brand Sight** | `<= 00:03` | `00:01.5` | **PASS** | SnapLayer capture HUD + brand pill visible in cold-open split screen. |
| **First Product Action** | `<= 00:07` | `00:04.0` | **PASS** | Live `Cmd+Shift+S` DOM bounding-box capture on checkout card. |
| **First Value Proof** | `<= 00:13` | `00:09.5` | **PASS** | `Cmd+V` onto Figma canvas revealing editable `<text>` and `16px` auto-layout guides. |
