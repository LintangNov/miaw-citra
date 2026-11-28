# Design Direction: miaw-citra

Dial: ENERGY 2 / RHYTHM 2 / MOTION 1
Reading this as: Desktop image and video processing workbench for students and reviewers, in a technical darkroom-inspired Minimalist Swiss style, dial ENERGY 2 / RHYTHM 2 / MOTION 1.

## 1. Visual Identity and Product Purpose

`miaw-citra` is an interactive image processing workbench built with CustomTkinter. Every surface exists to frame two things clearly: the visual transformation between the original and processed media, and the real-time intensity histogram beneath them.

- **Theme Support (R-21, R-34):** Both Dark Mode (default at launch, suited for inspecting pixel brightness and color accuracy without screen glare) and Light Mode (for bright classroom projectors and daytime use) are fully supported via a persistent header toggle.
- **Identity Motif:** Split Before/After inspection paired with synchronized Before/After histograms, framed by crisp 1px structural borders and a single warm amber signal (`accent-signal`) reserved strictly for live active state, active pipeline focus, and Otsu threshold markers.

## 2. Color System (`black-pearl` + Complementary Signal)

Core palette derived from the `black-pearl` scale, expanded with one deliberate warm amber accent (R-29: 1 core family + 1 accent + semantic channel colors for RGB histograms).

### Base `black-pearl` Scale

| Token | Hex | Role |
|---|---|---|
| `black-pearl-50` | `#f1f9fe` | Light mode canvas background, Dark mode primary text |
| `black-pearl-100` | `#e2f1fc` | Light mode secondary panel and subtle hover fill |
| `black-pearl-200` | `#bfe4f8` | Dark mode secondary text, Light mode border highlight |
| `black-pearl-300` | `#87cef2` | Dark mode muted label, Dark mode primary button hover |
| `black-pearl-400` | `#47b5e9` | Dark mode primary action fill |
| `black-pearl-500` | `#1f9cd8` | Focus ring (Dark mode), active slider track |
| `black-pearl-600` | `#117db8` | Border accent / active border (never used for small text on `50`) |
| `black-pearl-700` | `#0f6495` | Light mode primary action fill, Light mode link/icon accent |
| `black-pearl-800` | `#11557b` | Dark mode elevated border and secondary button hover |
| `black-pearl-900` | `#134767` | Dark mode border / Light mode secondary text |
| `black-pearl-950` | `#081c2a` | Dark mode base canvas, Light mode primary text |

### Verified Theme Tokens (CustomTkinter `(light, dark)` Tuples)

All text and UI pairings below were verified with `antislop-human/contrast-check.py` against WCAG 2.x AA (minimum 4.5:1 normal text, 3.0:1 large text and non-text boundaries).

| Semantic Token | Light Mode Hex | Dark Mode Hex | Verified Contrast Ratio |
|---|---|---|---|
| `bg.canvas` (app root) | `#f1f9fe` | `#081c2a` | Base surface |
| `bg.surface` (panels, viewport frame) | `#ffffff` | `#0c2538` | Elevated surface |
| `bg.subtle` (pipeline card, slider track bg) | `#e2f1fc` | `#134767` | Secondary fill |
| `border.default` | `#87cef2` | `#11557b` | >= 3.0:1 boundary separation |
| `border.focus` | `#0f6495` | `#47b5e9` | Visible 2px keyboard focus ring |
| `text.primary` | `#081c2a` | `#f1f9fe` | 16.30:1 on canvas, 17.36:1 / 14.75:1 on surface |
| `text.secondary` | `#134767` | `#bfe4f8` | 9.28:1 (Light on `50`), 11.72:1 (Dark on `#0c2538`) |
| `text.muted` | `#11557b` | `#87cef2` | 7.56:1 (Light on `50`), 9.08:1 (Dark on `#0c2538`) |
| `action.primary.bg` | `#0f6495` | `#47b5e9` | 6.41:1 / 7.48:1 with `action.primary.fg` |
| `action.primary.fg` | `#ffffff` | `#081c2a` | Meets AA on primary button |
| `action.primary.hover` | `#134767` | `#87cef2` | 9.28:1 / 10.03:1 |
| `accent.signal` (Live / Otsu $T$ / Active step) | `#b45309` | `#f59e0b` | 5.02:1 (`#ffffff` text) / 8.08:1 (`#081c2a` text) |
| `status.error` | `#b91c1c` | `#f87171` | 6.08:1 (on `#f1f9fe`) / 6.27:1 (on `#081c2a`) |
| `hist.red` | `#b91c1c` | `#f87171` | 6.08:1 / 6.27:1 |
| `hist.green` | `#15803d` | `#4ade80` | 4.71:1 / 9.96:1 |
| `hist.blue` | `#1d4ed8` | `#60a5fa` | 6.29:1 / 6.83:1 |
| `hist.luma` | `#081c2a` | `#f1f9fe` | 16.30:1 / 16.30:1 |

**Critical Color Guardrail:** Never use `black-pearl-600` (`#117db8`) as small text on `black-pearl-50` (`#f1f9fe`). Measured contrast is `4.24:1`, which fails WCAG AA normal text. Always use `black-pearl-700` (`#0f6495`, `6.02:1`) or darker in Light Mode.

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
| [miaw-citra]  Input: [Foto] [Video] [Live Cam] [Live Video]   [Theme] [Save] |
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
| `black-pearl` Dark Mode default + Light toggle | Dark slate-blue prevents bright surround glare while inspecting image contrast, while Light Mode ensures readability on classroom projectors. |
| Single warm amber accent (`accent.signal`) | Separates live status, active pipeline step, and Otsu $T$ markers from the cool blue UI chrome without scattering multiple competing colors. |
| `Segoe UI` + `Consolas` pairing | Native Windows rendering gives sharp text without asset setup, and fixed-width `Consolas` stops live FPS/histogram readouts from shifting horizontally. |
| Persistent bottom Histogram Dock | Keeps the mandatory Before/After histogram comparison visible across all 8 methods and multi-step pipelines without switching tabs. |
| Explicit Up/Down buttons in Pipeline Builder | Guarantees full keyboard accessibility and deterministic reordering in CustomTkinter compared to drag-and-drop alone. |
| Solid status indicator without pulse animation | Matches `MOTION 1` dial so UI chrome never distracts from live video frames or causes motion fatigue. |
| Text-only labels without decorative emojis | Keeps technical workbench controls scannable and free of visual noise. |

## 8. Pre-Implementation UI Checklist (Delivery Gate Reference)

Before any UI PR is merged into `main`, verify:
- [ ] Both Light and Dark modes work cleanly with zero unreadable text or clipped controls (R-34).
- [ ] Every interactive button, dropdown, checkbox, and slider performs a real action (R-26).
- [ ] Empty, loading, and error states are implemented and tested for all 4 input modes (R-27).
- [ ] All controls are reachable via `Tab` and key shortcuts work (`Space`, `Ctrl+O`, `Ctrl+S`, `Ctrl+R`, `Esc`) (R-32).
- [ ] Zero em dashes (`U+2014`), zero decorative emojis, and zero invented metrics exist in UI text (R-02, R-04, R-17).
