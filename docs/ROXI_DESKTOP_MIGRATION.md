# ROXI Windows Desktop Application Migration Plan & Architecture (Tauri 2)

## 1. Executive Summary

This document specifies the technical architecture for converting ROXI's desktop interface into a standalone native Windows desktop application powered by **Tauri 2**, **React 19**, **TypeScript**, and the existing **Stitch Cyber-HUD design system**, backed by the resident Python AI operating system.

---

## 2. Desktop Framework Evaluation: Tauri 2 vs Electron vs WebView2 Direct

| Evaluation Criterion | Tauri 2 (Recommended) | Electron | Native WebView2 Direct |
| :--- | :--- | :--- | :--- |
| **Binary Footprint** | **~10–18 MB** | ~150–220 MB | ~15 MB |
| **Idle Memory (RAM)** | **~40–60 MB** | ~250–450 MB | ~50 MB |
| **Windows 11 Integration** | Built-in via `windows-sys` & `tao` | Node.js native addons | Direct Win32 C/C++ or PyWebView |
| **Custom Frameless Window** | Native window decoration controls | BrowserWindow frame | Manual HWND subclassing |
| **System Tray & Autostart** | Built-in `tray-icon` & `tauri-plugin-autostart` | Tray API | PySystray (can clash with GUI thread) |
| **Security Sandbox** | Strict IPC isolation, allowlist APIs | Node integration security risks | Manual process communication |
| **Build & Toolchain** | Rust 1.96 + Cargo + Node 24 (verified present) | Node + Electron-builder | Python C-extensions |

**Conclusion:** **Tauri 2** provides the optimal desktop runtime for ROXI on Windows 11. It delivers zero runtime bloat, low RAM consumption (<60MB), and native Windows notifications, system tray, and frameless window controls without conflicting with the GPU-heavy Python AI backend.

---

## 3. System Architecture & Process Topology

```
┌────────────────────────────────────────────────────────────────────────┐
│                   ROXI Native Windows Application                      │
│                                                                        │
│   ┌────────────────────────────────────────────────────────────────┐   │
│   │               Tauri 2 Windows Host (Rust Core)                 │   │
│   │  - Frameless Win32 Window with Custom Cyber-HUD Titlebar       │   │
│   │  - Windows System Tray (Minimize to Tray, Quick Actions)       │   │
│   │  - Native Windows 11 Toast Notifications                       │   │
│   │  - Autostart with Windows Registry Manager                     │   │
│   │  - Python Backend Process Lifecycle & Health Watchdog          │   │
│   └───────────────┬───────────────────────────────┬────────────────┘   │
│                   │ Webview2 Core                 │ Process IPC / HTTP │
│                   ▼                               ▼                    │
│   ┌──────────────────────────────┐ ┌────────────────────────────────┐  │
│   │   React 19 + TypeScript UI   │ │     Python AI Operating System │  │
│   │  - Stitch Cyber-HUD Views    │ │  - Ollama LLM Model Router     │  │
│   │  - Robotic Display Eyes      │ │  - Faster-Whisper STT (CUDA)   │  │
│   │  - Real-Time FFT Audio Visual│ │  - Edge TTS & Streaming Audio  │  │
│   │  - Live Voice Studio         │ │  - Computer & Browser Control  │  │
│   │  - Voice Training Studio     │ │  - Autonomous Task Engine      │  │
│   │  - Model Training Studio     │ │  - Security & Permission Gate  │  │
│   └───────────────┬──────────────┘ └────────────────┬───────────────┘  │
│                   │                                 │                  │
│                   └────── Loopback WebSocket ───────┘                  │
│                          (127.0.0.1:8765 + Token)                      │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 4. Desktop Requirements Implementation Matrix

### 4.1 Native Windows Window & Frameless Controls
- `tauri.conf.json`:
  ```json
  "windows": [{
    "title": "ROXI Synthetic Intelligence Shell",
    "width": 1400,
    "height": 900,
    "minWidth": 1100,
    "minHeight": 720,
    "resizable": true,
    "fullscreen": false,
    "decorations": false,
    "transparent": false,
    "shadow": true
  }]
  ```
- Window control buttons (Minimize, Maximize/Restore, Close) mapped via Tauri Window API (`getCurrentWindow().minimize()`, etc.) directly into the Cyber-HUD top bar.

### 4.2 Application Icon & Assets
- Custom ROXI holographic robot eye icon generated in `.ico` format containing 16x16, 32x32, 48x48, 64x64, 128x128, and 256x256 mipmaps.
- Placed in `src-tauri/icons/icon.ico` and `src-tauri/icons/icon.png`.

### 4.3 System Tray & Background Operation
- Configured via `tauri::tray::TrayIconBuilder`.
- Options:
  - *Show ROXI Workstation* (restores and focuses window).
  - *Toggle Live Voice* (starts/stops continuous voice listening in the background).
  - *Emergency Kill-Switch* (triggers Security Gateway L3 emergency halt).
  - *Settings & Diagnostics*.
  - *Quit ROXI* (initiates graceful system shutdown).
- Minimize-to-tray on close: Window close event hides window instead of killing process unless explicit "Quit" is triggered.

### 4.4 Startup with Windows (Autostart)
- Managed via `tauri-plugin-autostart`.
- Adds or removes registry entry under `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run`.

### 4.5 Application Settings Persistence
- Preferences (audio input device, active personality, default intelligence mode, autostart toggle, minimization preferences) persisted via `tauri-plugin-store` into `%APPDATA%\ROXI\settings.json`.

---

## 5. Backend Process Lifecycle & Inter-Process Communication (IPC)

### 5.1 Python Process Management & Health Checks
1. **Startup Coordination**:
   - On Tauri initialization (`tauri::Builder`), Tauri launches the Python backend using `std::process::Command` pointing to the bundled or local Python interpreter (`python -m app.main` or `python run.py`).
   - Generates an ephemeral cryptographic token `ROXI_IPC_TOKEN`.
   - Tauri polls loopback endpoint `http://127.0.0.1:8765/health` with a 15-second timeout.
   - Once healthy, the React frontend connects via authenticated WebSocket `ws://127.0.0.1:8765/ws?token=<token>`.
2. **Crash & Connection Loss Recovery**:
   - If the Python process terminates unexpectedly, Tauri captures the stderr log, emits a desktop notification, updates UI status to `BACKEND_RESTARTING`, and attempts automatic restart with exponential backoff (up to 3 retries).
3. **Safe Shutdown Protocol**:
   - On desktop application exit, Tauri transmits a shutdown signal over WebSocket (`{"type": "system:shutdown"}`), waits up to 2 seconds for clean file flushes and task checkpoint saves, and terminates the child process tree using Windows Win32 `TerminateProcess` if still active.

---

## 6. Migration Status & Phase 1 Accomplishments

As selected by architectural directive (**Option B**), ROXI's desktop application directly packages the verified **Stitch Cyber-HUD** interface from `app/ui/web/` without an unnecessary React rewrite, preserving all robotic eyes, three-panel layouts, audio visualizers, and WebSocket integrations.

### 6.1 Toolchain & Linking Resolution
- **Target**: `x86_64-pc-windows-gnu` powered by `MartinStorsjo.LLVM-MinGW.UCRT`.
- **PE Symbol Export Limit Resolved**: Corrected `crate-type` in `Cargo.toml` from `["cdylib"]` to `["lib"]`, eliminating the 65,535 symbol ceiling violation on Windows PE.
- **Embedded Static Assets**: Tauri bundles `app/ui/web/` directly into the binary with zero node runtime dependencies.

### 6.2 Implemented Capabilities
1. **Frameless Desktop Shell**: Custom window controls with window dragging (`data-tauri-drag-region`) on the Cyber-HUD header.
2. **Native Window Controls**:
   - `minimize_window` -> Minimizes to taskbar.
   - `toggle_maximize_window` -> Toggles fullscreen/maximized state.
   - `close_window` -> Minimizes cleanly to Windows system tray.
   - `quit_app` -> Initiates complete system termination and cleans up all processes.
3. **Windows System Tray**:
   - Show ROXI Workstation.
   - Minimize to Tray.
   - Restart Backend.
   - Quit ROXI.
   - Left-click tray icon toggle (toggle show/hide).
4. **Python Process Lifecycle Supervisor**:
   - Auto-checks port 8765.
   - Spawns `python main.py --serve websocket` with `CREATE_NO_WINDOW` (0x08000000) so no console window flickers.
   - Terminates child process tree using `taskkill /F /T /PID` upon application exit, guaranteeing zero orphaned Python processes.

### 6.3 Generated Binaries & Release Packages
- **Standalone Release Executable**: `src-tauri/target/x86_64-pc-windows-gnu/release/roxi.exe` (27.7 MiB)
- **Windows MSI Installer**: `src-tauri/target/x86_64-pc-windows-gnu/release/bundle/msi/ROXI_1.0.0_x64_en-US.msi` (11.59 MiB)
- **Windows NSIS Setup**: `src-tauri/target/x86_64-pc-windows-gnu/release/bundle/nsis/ROXI_1.0.0_x64-setup.exe` (9.46 MiB)
- **Quick Desktop Launcher**: `run_desktop.bat` (one-click root launch)
