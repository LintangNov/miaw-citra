# Design Direction: miaw-citra

Dial: ENERGY 2 / RHYTHM 2 / MOTION 2
Reading this as: Desktop image and video processing workbench for students, reviewers, and non-technical users, in a calm native Windows style (light mode, soft neutral grays with one slate action color, segmented pills, method cards, draggable layers), dial ENERGY 2 / RHYTHM 2 / MOTION 2.

## 1. Visual Identity and Product Purpose

`miaw-citra` is an image processing workbench built with CustomTkinter. The interface frames two things: the change between the original and processed media, and the histogram that explains it.

- **Soft neutral chrome:** Soft charcoal text, white panels on a light gray window, one muted slate color for primary actions and selection. No pure black, so the UI feels calm instead of stiff. The only saturated color on screen comes from the media and the histogram curves.
- **Light mode only:** One theme, no toggle.
- **Desktop, not web:** Panels separated by 1px dividers, a status bar, native Windows fonts, controls sized for a mouse.
- **Simple for everyone, including older users:** Plain Indonesian labels, text next to every icon, one obvious path: open a photo, click a method card, move a slider.

## 2. Color System

Contrast ratios computed with the WCAG 2.x relative luminance formula (AA: 4.5:1 text, 3.0:1 control boundaries).

| Semantic Token | Hex | Use | Measured Contrast |
|---|---|---|---|
| `bg.window` | `#f4f5f7` | Window background | Base |
| `bg.surface` | `#ffffff` | Top bar, sidebars, panels, cards, status bar | Elevated |
| `bg.track` | `#eceef1` | Segmented track, slider track, drop zone | `text.primary` 11.58:1, `text.muted` 4.98:1 |
| `bg.hover` | `#e6e9ed` | Hover on cards, rows, ghost buttons | |
| `bg.selected` | `#eaeef4` | Selected card, selected layer | `text.primary` 11.56:1, `text.muted` 4.97:1 |
| `border.divider` | `#e3e6ea` | Panel edges and separators (decorative) | Not a control boundary |
| `border.control` | `#848a93` | Outline of secondary buttons, inputs, drop zone dashes | 3.48:1 on surface, 3.19:1 on window |
| `text.primary` | `#2a2f37` | Labels, values, selected segment | 13.46:1 on surface, 12.34:1 on window |
| `text.secondary` | `#454b55` | Section titles | 8.78:1 on surface |
| `text.muted` | `#5f6671` | Hints, captions, unselected segment, status bar | 5.79:1 on surface, 5.31:1 on window |
| `text.disabled` | `#a3a8b0` | Disabled control text | Exempt from AA |
| `action.primary` | `#44546a` | Primary button, selected card edge, slider knob, switch on, focus ring | `#ffffff` on it 7.71:1; on surface 7.71:1 |
| `action.primary.hover` | `#55667e` | Primary hover | `#ffffff` on it 5.85:1 |

**Status without color:** Errors and live states use icon shape and text (`Gagal:`, `Live`, `Dijeda`), never color alone.

**Histogram canvas:** Rendered by the `histogram` module with its own `HISTOGRAM_PALETTE["light"]`; R, G, B curves keep their colors because they encode data.

## 3. Typography, Icons, Spacing, Motion

- **UI font:** `Segoe UI Variable Text` (Windows 11), fallback `Segoe UI`. Numbers in `Consolas`.
- **Sizes:** Section title `14px` bold, body `13px`, captions and status bar `12px`.
- **Icons:** Only where the symbol is recognized at any age, always next to text: the 4 input sources, `Simpan hasil`, `Putar`/`Jeda`, error/info marks. From `Segoe Fluent Icons` (fallback `Segoe MDL2 Assets`), `16px`. No downloads, no emoji.
- **Spacing:** 4/8 grid, panel padding `12px`, control gap `8px`.
- **Radius:** `10px` panels and cards, `8px` buttons, segments, and layers. Rounder corners keep the UI soft.
- **Motion (MOTION 2):** Short ease-out movement that explains a change, never decoration.
  - Segmented pill: the white selection slides to the new segment in `160ms`.
  - Layers: a dragged layer follows the pointer 1:1; other layers slide out of the way in `120ms`; on release the layer settles into its slot in `140ms`.
  - No looping or pulsing animation. Image frames update instantly.

## 4. Layout Structure

```text
+------------------------------------------------------------------------------+
| ( Foto | Video | Kamera | Rekam Kamera )                    [ Simpan hasil ] |
+----------------+-----------------------------------------+-------------------+
| Metode         |  Asli               Hasil               | ( Satu | Pipeline)|
| Enhancement    | +---------------+  +---------------+    |                   |
| [Bright ][Neg  ]| |  drop zone:   |  | Hasil muncul  |    | Layer             |
| [Gamma  ][Hist ]| |  [Pilih foto] |  | di sini.      |    |  = 1 Gamma    on  |
| Restoration    | |  atau seret   |  |               |    |  = 2 Negative on  |
| [Noise  ][Sharp]| +---------------+  +---------------+    |                   |
| Segmentation   |  [Putar] ------o------ 00:12 / 00:45    | Gamma Transform   |
| [Tepi  ][Ambang| +-------------------------------------+ | Gamma [1.20] --o  |
|                | | Histogram   ( Grayscale | RGB )     | | [Reset]           |
+----------------+-----------------------------------------+-------------------+
| Foto  |  900 x 600  |  3.2 ms  |  30 FPS  |  Otsu T 111                       |
+------------------------------------------------------------------------------+
```

1. **Top bar:** Segmented pill for the 4 sources (icon + label). Choosing a source switches the canvas to that source; it does not open a dialog by itself. A camera menu appears while `Kamera` or `Rekam Kamera` is active. It lists the real device names reported by Windows (for example `Integrated Camera`, `OBS Virtual Camera`), like the camera picker in video call apps; duplicate names get a number suffix and very long names are shortened with `...`. Right: primary `Simpan hasil`.
2. **Method sidebar (left, default 264px, resizable 220..420px):** Method cards in 2 columns, grouped under `Enhancement`, `Restoration`, `Segmentation`. Long names wrap dynamically to the sidebar width. Click uses the method (Satu metode) or adds a layer (Pipeline).
3. **Canvas (center):** `Asli` and `Hasil` side by side; when the center is narrower than `720px` they stack vertically. The app opens in Foto mode with a drop zone inside `Asli`: `Pilih foto` button plus "atau seret file ke sini". Video mode shows `Pilih video`, Kamera shows `Nyalakan kamera`, and Rekam Kamera shows `Mulai rekam` (auto-recording processed frames to `Videos\miaw-citra`). When media is loaded, the `Asli` header shows `Ganti` (files) or `Matikan kamera` (camera/record). Transport bar under the panels for video, camera, and auto-record (`Jeda rekam`/`Lanjut rekam`, elapsed time and file size, `Berhenti & Simpan`). Histogram panel at the bottom.
4. **Inspector (right, default 300px, resizable 260..480px):** Segmented `Satu metode | Pipeline`. Pipeline shows `Layer`: rows with a drag handle, order number, name, and on/off switch, applied top to bottom. Drag a row to reorder; keyboard users select a layer and press `Alt+Up`/`Alt+Down`. Layer list and parameter controls update incrementally without tearing down unaffected rows. Below: the selected method or layer title (wraps dynamically, never overlaps), action buttons on their own row (`Reset`, `Hapus layer`), then parameters.
5. **Status bar (bottom):** State, resolution, process time, FPS, Otsu T; `--` without media.

Drag and drop of files works anywhere on the window: an image file opens as Foto, a video file opens as Video.

## 5. States and Interaction

- **Empty:** Drop zone in `Asli`, "Hasil muncul di sini." in `Hasil`, histogram "Menunggu input citra".
- **Loading:** "Memuat foto...", "Memuat video...", "Membuka kamera 0..."; status bar `Memuat`.
- **Error:** Banner at the top of the canvas with error icon, `Gagal: <cause>`, and recovery buttons.
- **Live:** Status text `Live`, `Diputar`, `Dijeda`.
- **Focus:** The focus ring appears only when the user navigates with the keyboard (`Tab`), not after a mouse click. Arrow keys move sliders; `Alt+Up`/`Alt+Down` move the selected layer.
- **Shortcuts:** `Space` play/pause or freeze, `Ctrl+O` open file for the current source, `Ctrl+S` save, `Ctrl+R` reset parameters, `Esc` cancel saving or close the banner.
- **Responsive:** Minimum window `1024x680`. Text wraps instead of being cut or overlapping other controls.

## 6. Copywriting Rules

- Short Indonesian labels in sentence case: `Simpan hasil`, `Pilih foto`, `Hapus layer`, `Reset`.
- No prefixes that restate the obvious, no em dash (`U+2014`), no emoji, no marketing words.
- Only real measured values; `--` when nothing is loaded.

## 7. Design Decision Log

| Decision | One-Line Reason |
|---|---|
| Soft charcoal and slate instead of black | Same clarity with a calmer, less rigid look. |
| Method cards in 2 columns | All 8 methods visible at once with large click targets. |
| Pipeline as layers | People know layers from phone and photo apps; dragging the order is direct. |
| Drop zone inside `Asli` | The place where the photo will appear is the place to add it. |
| Short ease-out motion only | Movement explains where things went without slowing anyone down. |
| Few icons, always with text | Text is clearer than abstract symbols for every age. |

## 8. UI Delivery Checklist

- [ ] Every color comes from section 2 and all text pairs meet AA.
- [ ] Every button, segment, card, layer, switch, and slider performs a real action.
- [ ] Empty, loading, and error states work for all 4 sources; drag and drop opens files.
- [ ] Nothing overlaps or gets cut at `1024x680` and at full screen.
- [ ] Keyboard: `Tab` reaches every control with a visible ring; shortcuts in section 5 work.
- [ ] Zero em dashes, zero emoji, zero invented metrics.
