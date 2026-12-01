# Design Direction: miaw-citra

Dial: ENERGY 2 / RHYTHM 2 / MOTION 1
Reading this as: Desktop image and video processing workbench for students and reviewers, in a native Windows desktop style (light mode only, neutral surfaces, one blue action color), dial ENERGY 2 / RHYTHM 2 / MOTION 1.

## 1. Visual Identity and Product Purpose

`miaw-citra` is an interactive image processing workbench built with CustomTkinter. Every surface exists to frame two things clearly: the visual transformation between the original and processed media, and the real-time intensity histogram beneath them.

- **Theme (Light Mode Only):** V1 ships one light theme that looks like a standard Windows desktop tool: neutral gray canvas, white panels, 1px gray dividers, and native-sized controls. There is no dark mode and no theme toggle, so no control in the UI switches appearance.
- **Identity Motif:** Split Before/After inspection paired with synchronized Before/After histograms, framed by 1px neutral dividers and a single warm amber signal (`accent.signal`) reserved for live state, the active pipeline step, and Otsu threshold markers.

## 2. Color System (Neutral Light + `black-pearl` Action Blue)

Neutral grays carry the surfaces so processed image colors are judged against a quiet frame. The `black-pearl` scale supplies the action and text blues, and one warm amber accent marks live state.

### Theme Tokens (Light Mode, single hex per token)

Contrast ratios below were computed with the WCAG 2.x relative luminance formula (AA: 4.5:1 normal text, 3.0:1 large text and control boundaries).

| Semantic Token | Hex | Use | Measured Contrast |
|---|---|---|---|
| `bg.canvas` | `#f3f5f7` | App root background | Base surface |
| `bg.surface` | `#ffffff` | Panels, viewport frames, histogram canvas | Elevated surface |
| `bg.subtle` | `#eef2f5` | Pipeline step cards, slider track, secondary button hover | Secondary fill |
| `bg.selected` | `#e1e8ee` | Pressed / selected secondary state | `text.primary` on it: 14.03:1 |
| `bg.accent.subtle` | `#d6e8f5` | Selected segment in segmented controls (hover `#c5def0`) | `text.primary` on it: 13.82:1 |
| `slider.progress` | `#9cc6e2` | Filled part of slider track | Slider knob `#0f6495` on it: 3.54:1, on track `#d5dde4`: 4.67:1 |
| `border.divider` | `#d5dde4` | Panel outlines and separators (decorative) | 1.37:1 on white (not a control boundary) |
| `border.control` | `#8494a1` | Outline of secondary buttons, menus, checkboxes | 3.12:1 on `bg.surface` |
| `border.focus` | `#0f6495` | 2px keyboard focus ring | 6.41:1 on `bg.surface` |
| `text.primary` | `#081c2a` | Body text, values | 17.36:1 on surface, 15.88:1 on canvas |
| `text.secondary` | `#134767` | Section headers | 9.88:1 on surface, 9.04:1 on canvas |
| `text.muted` | `#4b5d6b` | Labels, hints, metric captions | 6.82:1 on surface, 6.24:1 on canvas |
| `text.disabled` | `#6b7b88` | Disabled control text | 3.88:1 on `bg.subtle` (disabled text is exempt from AA) |
| `action.primary.bg` | `#0f6495` | Primary button fill, slider knob | `action.primary.fg` on it: 6.41:1 |
| `action.primary.fg` | `#ffffff` | Text on primary fill | 6.41:1 |
| `action.primary.hover` | `#134767` | Primary hover | `#ffffff` on it: 9.88:1 |
| `accent.signal` | `#b45309` | Live dot, active step, Otsu $T$ marker | 5.02:1 on white |
| `status.error` | `#b91c1c` | Error text and banner border | 6.47:1 on white, 5.90:1 on `status.error.bg` |
| `status.error.bg` | `#fdf2f2` | Error banner fill | Background |
| `hist.red` | `#b91c1c` | Histogram R channel | 6.47:1 on white |
| `hist.green` | `#15803d` | Histogram G channel | 5.02:1 on white |
| `hist.blue` | `#1d4ed8` | Histogram B channel | 6.70:1 on white |
| `hist.luma` | `#081c2a` | Histogram luminance curve | 17.36:1 on white |

**Critical Color Guardrail:** Never use `black-pearl-600` (`#117db8`) or lighter blues as small text on light surfaces. Use `#0f6495` or darker.

## 3. Typography and Spacing Scale

Designed for native Windows CustomTkinter rendering without bundling external font assets.

- **Primary UI Font:** `Segoe UI` (system native on Windows, crisp hinting at small control labels and dense sidebar widths).
- **Numeric / Telemetry Font:** `Consolas` (fixed-width digits prevent layout jitter when FPS, histogram peak, gamma $\gamma$, or Otsu threshold $T$ values update live at 30+ FPS).
- **Type Hierarchy:**
  - App Title: `15px` Bold (`Segoe UI`)
  - Section Header: `13px` Semibold (`Segoe UI`)
  - Control Label / Body: `12px` Regular (`Segoe UI`)
  - Numeric Readout / Badge / Shortcut: `11px` Regular (`Consolas`)
- **Density (8/10 Dense Workbench):**
  - Outer window padding: `12px`
  - Gap between major regions (sidebar, viewport, histogram): `10px`
  - Internal panel padding: `12px`
  - Control row vertical gap: `8px`
  - Border radius: `8px` for main panels, `6px` for buttons and pipeline step cards, `4px` for compact badges (avoid pill-shaping every control, per R-11).

## 4. Layout Structure (Content-Driven Workbench)

The window avoids generic "4 stat cards + decorative sidebar" templates. Every pixel maps to the core user workflow: **Select Input -> Configure Single Method or Pipeline -> Compare Before/After + Histogram**.

```text
+------------------------------------------------------------------------------+
| [miaw-citra]  Input: [Foto] [Video] [Live Cam] [Live Video]           [Save] |
+----------------------+-------------------------------------------------------+
| CONTROL RAIL (310px) | VIEWPORT STAGE (Fluid)                                |
|                      | +-------------------------+-------------------------+ |
| Mode:                | | ORIGINAL (BEFORE)       | PROCESSED (AFTER)       | |
| [Single] [Pipeline]  | |                         |                         | |
|                      | |   Media Preview Frame   |   Media Preview Frame   | |
| (Single Mode)        | |   (aspect-preserved)    |   (aspect-preserved)    | |
| - Method Dropdown    | +-------------------------+-------------------------+ |
| - Dynamic Sliders    | [Video Controls: Play/Pause | Seek Bar | 00:12 / 00:45]|
| - Reset Params       +-------------------------------------------------------+
|                      | HISTOGRAM DOCK (210px height, always visible)         |
| (Pipeline Mode)      | Mode: [Grayscale] [RGB]   | Otsu T: 124   | FPS: 30   |
| - [+ Add Step]       | +-------------------------+-------------------------+ |
| - Ordered Step List  | | Histogram Before        | Histogram After         | |
|   1. Hist Eq  [^][v] | | (0..255 distribution)   | (0..255 + T marker)     | |
|   2. Gamma    [^][v] | +-------------------------+-------------------------+ |
|   3. Negative [x]    |   Mean: 112.4 | Std: 48.1 | Mean: 127.8 | Std: 64.2   |
+----------------------+-------------------------------------------------------+
```

### Key Layout Rules
1. **Single Focal Point:** The Before/After viewport occupies at least 60% of the window area. Sidebars and docks stay quiet so processed image colors are judged accurately.
2. **Always-On Histogram Dock:** Because histogram visualization is mandatory across every feature, the bottom dock never hides behind a secondary tab. Switching between Single Mode and Pipeline Mode updates the After histogram immediately.
3. **Pipeline Builder Affordances:** Each pipeline step displays: step order (`1.`, `2.`), method name, enable/disable checkbox, move up (`^`), move down (`v`), remove (`x`), and collapsible/inline parameter sliders. Every step action is a real button reachable via keyboard (not drag-and-drop only).

## 5. Required UI States and Interaction Affordances (R-27, R-32, R-39)

### Mandatory States for Viewport and Histogram
- **Empty State:** Before any file or camera is loaded, both viewports display a direct instruction ("Pilih sumber input di bilah atas: unggah foto, unggah video, atau aktifkan live kamera.") plus quick-action buttons (`Pilih Foto`, `Pilih Video`, `Buka Kamera`). Histogram shows flat zero-baseline axes with label "Menunggu input citra".
- **Loading State:** Opening a webcam or large video displays explicit text ("Membuka kamera 0..." or "Memuat video...") instead of a silent freeze.
- **Error State:** Camera permission denial, missing webcam index, unsupported file codec, or export write failure renders an inline banner using `status.error` paired with an error prefix (`Gagal: ...`) and a concrete recovery action (`Coba Lagi` or `Pilih Sumber Lain`). Never rely on color alone.
- **Live Active State:** Live Kamera and Live Video display a clear text status (`LIVE`, `PLAYING`, `PAUSED`) alongside a solid `accent.signal` indicator dot (no infinite pulsing animation, per R-19).

### Keyboard Navigation and Cursor Affordances
- **Tab Order:** Top Input Bar -> Control Rail (Mode switch -> Method/Pipeline controls -> Parameter sliders) -> Video Transport -> Histogram Mode toggle.
- **Visible Focus:** Every button, segmented control, checkbox, and entry shows a `2px` border using `border.focus` when focused.
- **Keyboard Shortcuts:**
  - `Space`: Play / Pause video or pause live camera freeze-frame.
  - `Ctrl+O`: Open file dialog (foto/video depending on active mode).
  - `Ctrl+S`: Export processed frame or video.
  - `Ctrl+R`: Reset active method or pipeline parameters.
  - `Esc`: Close open dialogs or cancel active export.
- **Pointer Cursor:** All clickable buttons, segmented tabs, checkboxes, and reorder buttons use `cursor="hand2"` in CustomTkinter. Disabled controls use default arrow cursor and explicit disabled styling.

## 6. Copywriting Rules (antislop-copywriting)

- **Direct Bahasa Indonesia UI Copy:** Use concrete action verbs (`Unggah Foto`, `Buka Kamera`, `Simpan Hasil`, `Tambah Langkah`, `Turunkan Urutan`) rather than generic labels (`Mulai Sekarang`, `Jelajahi`).
- **No Buzzwords or Em Dashes:** Avoid decorative exclamation claims, marketing adjectives, emoji icons on buttons/headers, and em dash characters (`U+2014`) anywhere in labels, tooltips, or error messages.
- **Honest Telemetry:** Display only real measured values (`FPS`, `Resolusi`, `Mean`, `Std Dev`, `Ambang Otsu T`). When no media is loaded, show `--` rather than fake numbers.

## 7. Design Decision Log (R-31 Compliance)

| Decision | One-Line Reason |
|---|---|
| Light mode only, neutral gray surfaces | Matches the look of standard Windows desktop tools, reads well on classroom projectors, and removes a theme toggle the team would have to test twice. |
| Single warm amber accent (`accent.signal`) | Separates live status, active pipeline step, and Otsu $T$ markers from the blue action color without scattering competing colors. |
| `Segoe UI` + `Consolas` pairing | Native Windows rendering gives sharp text without asset setup, and fixed-width `Consolas` stops live FPS/histogram readouts from shifting horizontally. |
| Persistent bottom Histogram Dock | Keeps the mandatory Before/After histogram comparison visible across all 8 methods and multi-step pipelines without switching tabs. |
| Explicit Up/Down buttons in Pipeline Builder | Guarantees full keyboard accessibility and deterministic reordering in CustomTkinter compared to drag-and-drop alone. |
| Solid status indicator without pulse animation | Matches `MOTION 1` dial so UI chrome never distracts from live video frames or causes motion fatigue. |
| Text-only labels without decorative emojis | Keeps technical workbench controls scannable and free of visual noise. |

## 8. Pre-Implementation UI Checklist (Delivery Gate Reference)

Before any UI PR is merged into `main`, verify:
- [ ] Light mode works cleanly with zero unreadable text or clipped controls, and every color comes from the token table in section 2.
- [ ] Every interactive button, dropdown, checkbox, and slider performs a real action (R-26).
- [ ] Empty, loading, and error states are implemented and tested for all 4 input modes (R-27).
- [ ] All controls are reachable via `Tab` and key shortcuts work (`Space`, `Ctrl+O`, `Ctrl+S`, `Ctrl+R`, `Esc`) (R-32).
- [ ] Zero em dashes (`U+2014`), zero decorative emojis, and zero invented metrics exist in UI text (R-02, R-04, R-17).
