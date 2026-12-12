# Skill Guide 01: Tauri 2 Transparent Always-On-Top Overlay on Windows

**Target Runtime:** Tauri `2.12.5` (`tauri-utils 2.10.2`), Rust `1.90+`, Windows 10/11 WebView2 (`x86_64-pc-windows-gnu`)  
**Scope:** Converting a heavy multi-page desktop shell into a sleek, transparent, always-on-top floating bot / top-center notch overlay.

---

## 1. Core Concepts: How Transparent Overlays Work on Windows 11

On Windows, a Tauri 2 window combines two layers:
1. **OS Native Window (`tao` / Win32 HWND):** Controls position, dimensions, z-order (`HWND_TOPMOST`), taskbar visibility (`WS_EX_TOOLWINDOW`), frame chrome, and drop shadows.
2. **WebView2 Surface (`wry` / Edge Chromium):** Renders HTML/CSS/Canvas and composites its alpha buffer onto the Win32 window.

### Essential `tauri.conf.json` Flags
From verified `tauri-utils-2.10.2/src/config.rs`:
- `"decorations": false` — Removes title bar and native window borders.
- `"transparent": true` — Enables per-pixel alpha compositing between CSS/Canvas and desktop apps below.
- `"shadow": false` — **Critical on Windows 11:** With `transparent: true` + `decorations: false`, `shadow: true` can cause DWM to paint a faint rectangular frame around the transparent bounding box. Disabling `shadow` ensures only the CSS pill/bot's own `box-shadow` / glow renders.
- `"noRedirectionBitmap": true` — Sets `WS_EX_NOREDIRECTIONBITMAP` so Windows does not flash an opaque white rectangle when the transparent window first appears.
- `"alwaysOnTop": true` — Keeps the bot/notch pinned above other active applications (`HWND_TOPMOST`).
- `"skipTaskbar": true` — Prevents cluttering the Windows taskbar; ROXI lives cleanly in the System Tray and on-screen notch/float layer.
- `"resizable": false` — Prevents accidental mouse border dragging on invisible pixels while still allowing explicit programmatic resizing from Rust via `window.set_size(...)`.

### WebView2 Alpha Background Rule
Both layers must agree on full transparency:
1. CSS: `html, body { background: transparent !important; margin: 0; overflow: hidden; }`
2. Rust startup: `window.set_background_color(Some(tauri::window::Color(0, 0, 0, 0)))` ensures WebView2 clears its backing color to `rgba(0,0,0,0)` instead of opaque white.

---

## 2. Tight Bounding-Box Sizing & Dynamic Resize State Machine

A naive transparent fullscreen window (`1920x1080`) blocks clicks to underlying applications on Windows unless cursor-passthrough regions are carefully synced. A **tight-bounding-box + dynamic resize** pattern is vastly simpler, zero-glitch, and works reliably across multi-DPI monitors:

| UI State | Window Size (Logical px) | Layout Contents | Behavior |
| :--- | :--- | :--- | :--- |
| **`idle_notch`** (default) | `184 × 62` | Top-center dark pill + animated Canvas bot + tiny active-agent badge | Non-intrusive; sits centered at screen top (`y = 0` or `y = 6`). |
| **`idle_float`** | `96 × 96` | Compact circular orb/pod with animated character + hover ring | Draggable anywhere (`start_dragging()` / custom drag region). |
| **`bubble`** | `390 × 300` | Bot pill/orb + translucent quick command input & streaming response card | Expands below the notch (or near the orb) on left-click / hotkey / reply. |
| **`settings_modal`** (on-demand) | Separate `WebviewWindow` (`380 × 520`) | Compact translucent control panel | Opened only from right-click menu; never permanently open. |

### Notch Positioning Formula (Multi-DPI Safe)
Using Tauri `current_monitor()` / `primary_monitor()`:
```rust
if let Ok(Some(monitor)) = window.current_monitor() {
    let scale = monitor.scale_factor();
    let mon_pos = monitor.position(); // PhysicalPosition<i32>
    let mon_size = monitor.size();    // PhysicalSize<u32>
    let logical_mon_w = mon_size.width as f64 / scale;
    let logical_mon_x = mon_pos.x as f64 / scale;
    let x = logical_mon_x + (logical_mon_w - target_width_logical) / 2.0;
    let y = (mon_pos.y as f64 / scale) + 6.0;
    let _ = window.set_size(tauri::LogicalSize::new(target_width_logical, target_height_logical));
    let _ = window.set_position(tauri::LogicalPosition::new(x, y));
}
```
Notice why resetting horizontal centering during **Notch Mode** resize (`184` → `390`) is crucial: if the top-left `x` stays fixed while width widens from `184` to `390`, the notch expands unevenly to the right instead of symmetrically downward from top-center! Recomputing `x` keeps the bot locked at top-center while expanding downward.

In **Free-Float Mode**, changing window size keeps the anchor center (or top-left clamped inside `monitor` work bounds) instead of snapping back to top-center.

---

## 3. Native Context Menu & Right-Click Behavior

Instead of rendering an oversized menu inside the tiny `184×62` WebView bounds (which would clip or require pre-allocating a huge window), Tauri 2.12 provides:
- `tauri::menu::{Menu, Submenu, MenuItem, CheckMenuItem, PredefinedMenuItem}`
- `window.popup_menu(&menu)`

Clicking **Right Mouse Button** on the bot calls `invoke("show_context_menu", { state })`, which dynamically constructs a native OS popup menu directly at the cursor—zero clipping outside the WebView, native Windows dark/light styling, instant dismissal on blur.

### Context Menu Actions Supported
1. **Switch Mode:** Notch Mode (Top Docked) vs. Free-Float Mode (Draggable)
2. **Active Agent Submenu:** Auto (ROXI Jarvis Head) + ATLAS (Career), JARVIS-DEV (Coder), ATHENA (Teacher), NOVA (Creator), FRIDAY (System)
3. **Toggle Quick Input / Bubble**
4. **Voice Mute / Unmute & Live Voice Session**
5. **App-Awareness On / Off**
6. **Open Compact Settings** (spawns/focuses on-demand `settings` `WebviewWindow` loading `index.html?view=settings`)
7. **Restart Backend / Hide to Tray / Quit ROXI**

In standalone browser preview (`http://127.0.0.1:8765/`), when `window.__TAURI__` is absent, a lightweight DOM context menu renders on right-click so all functionality works in tests and browser mode too.

---

## 4. Capabilities & Security Hygiene (`src-tauri/capabilities/default.json`)
Keeping window resize, positioning, mode switching, context menus, and autostart strictly inside Rust `#[tauri::command]` functions avoids exposing broad frontend OS permissions. Only `core:default` (plus `settings` window label) is needed in `capabilities/default.json`.
