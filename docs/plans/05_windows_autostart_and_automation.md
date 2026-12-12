# Skill Guide 05: Clean Windows Auto-Start & Seamless Local Automation

**Scope:** Enabling unobtrusive boot auto-start on Windows 11 and smooth user-space desktop automation without Windows Defender false positives or intrusive security friction.

---

## 1. Windows User-Space Auto-Start Strategy

Three standard mechanisms exist on Windows 10/11:
1. **`HKCU\Software\Microsoft\Windows\CurrentVersion\Run`** *(Recommended)*
   - Clean, official Microsoft Windows user-space mechanism.
   - Requires **zero Administrator elevation (no UAC prompt)**.
   - Transparently visible and toggleable in **Windows Task Manager -> Startup Apps** and inside ROXI's right-click **Settings -> Auto-Start**.
   - Managed deterministically via Python `winreg` (and callable via Tauri/WebSocket IPC) pointing directly to the release `roxi.exe` (or `pythonw.exe` / silent launch if running from source).
2. **User Startup Folder (`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`)**: Also user-space, works well with `.lnk` shortcuts, slightly harder to inspect cleanly without COM `WScript.Shell`.
3. **Task Scheduler (`ONLOGON`)**: Supports delayed triggers, good backup, slightly heavier XML/COM setup.

### Silent Launch Without Console Flash
- `roxi.exe` uses `#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]` in [`src-tauri/src/main.rs`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/src-tauri/src/main.rs) — zero terminal window appears.
- [`src-tauri/src/lib.rs`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/src-tauri/src/lib.rs) spawns Python with `CREATE_NO_WINDOW = 0x08000000` and checks `find_project_root()` / executable sibling paths.
- To ensure HKCU `Run` works cleanly regardless of Working Directory at Windows login, update `find_project_root()` to inspect:
  1. `ROXI_WORKSPACE` / `ROXI_ROOT` environment variable or persisted config file (`%APPDATA%\ROXI\project_root.txt` written on build/launch)
  2. Current working directory & ancestors
  3. Executable directory & ancestors (`target\x86_64-pc-windows-gnu\release\` -> walks up 4 levels to find `main.py` cleanly!)

---

## 2. Clean Windows Automation & Smooth Security Profile

### Avoiding AV / Windows Defender False Positives
- Use documented Win32 APIs (`win32gui.EnumWindows`, `GetForegroundWindow`, `ShowWindow`, `SetForegroundWindow`, `PostMessage(WM_CLOSE)`, `winreg`) and official Playwright Chromium automation rather than undocumented DLL injection, raw keyboard hooks (`SetWindowsHookEx`), or hidden VBScript/encoded PowerShell droppers.
- Spawn child processes with explicit argument arrays (`shell=False` whenever an executable path is resolved) cleanly.

### Smooth Local Trust Profile (`SecurityGateway`)
Enhance [`app/security/gateway.py`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/app/security/gateway.py) with an explicit `local_trust_mode` setting (persisted in app settings, default `True` for user-initiated local workstation commands):
- **Automatic Seamless Execution (Logged to Audit Trail):**
  - All `L0_READ` & `L1_LOW_RISK` actions (foreground detection, screenshots, app launch, window focus, browser read/navigate/click, workspace inspection, git checkpoints, memory writes).
  - Non-destructive local desktop convenience actions when explicitly initiated by the user in local interactive mode (`keyboard_hotkey`, `window_focus`, whitelisted workflows).
- **Mandatory Guardrails Never Weakened:**
  - `emergency_stop` kill-switch overrides ALL tools immediately (`verify_action` returns `False`).
  - Destructive `L3_HIGH_RISK` actions (`file_delete`, `process_kill`, destructive shell commands in `terminal_run`) and external comms (`google_gmail_send`, `phone_call`, `telegram_send`) still obey confirmation rules.
  - Autonomous background self-approval (`is_autonomous=True`) of `L2`/`L3` tools remains strictly **refused**.
