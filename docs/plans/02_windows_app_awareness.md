# Skill Guide 02: Active Application Awareness & Cross-App Interaction (Windows)

**Dependencies Used:** `pywin32` (`win32gui`, `win32process`, `win32con`), `psutil`, `pyautogui`, `playwright`  
**Existing Modules Extended:** [`app/computer/windows.py`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/app/computer/windows.py), [`app/computer/input.py`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/app/computer/input.py), [`app/browser/`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/app/browser/__init__.py)

---

## 1. Lightweight Foreground Window Tracking

Polling Windows foreground metadata at `~1.0 Hz` via Win32 user-space APIs consumes `<0.1%` CPU and zero GPU VRAM:

1. `hwnd = win32gui.GetForegroundWindow()`
2. `title = win32gui.GetWindowText(hwnd).strip()`
3. `_, pid = win32process.GetWindowThreadProcessId(hwnd)`
4. `rect = win32gui.GetWindowRect(hwnd)` → `(left, top, right, bottom)`
5. `process_name = psutil.Process(pid).name()` (e.g., `Code.exe`, `chrome.exe`, `MATLAB.exe`, `acad.exe`, `explorer.exe`).

### The "Self-Focus" Trap & Solution
When the user clicks on ROXI's floating notch or input bubble, Windows transfers foreground focus to `roxi.exe`. If the tracker naively overwrites active context with `roxi.exe`, commands like *"summarize this page"* or *"run the script in VS Code"* would lose track of the app the user was just looking at.

**Solution:** Maintain **two** fields in the foreground tracker (`ForegroundAppWatcher`):
- `current_foreground`: actual Win32 foreground window (`roxi.exe` if user is typing to ROXI).
- `target_app`: **last non-ROXI foreground window** (`hwnd`, `process_name`, `title`, `category`, `rect`).

When the user triggers **FRIDAY** or **JARVIS-DEV** to act on *"this app"*, ROXI automatically restores focus (`focus_window(target_app["hwnd"])`) before sending keystrokes/clicks or running Playwright actions!

---

## 2. Deterministic Application Category Classification

Zero LLM calls are needed for visual reactivity. A fast lookup table maps `process_name` + title hints to clean semantic categories:

| Process Examples | Category | Subtle Bot Reaction | Preferred Context Specialist |
| :--- | :--- | :--- | :--- |
| `Code.exe`, `devenv.exe`, `pycharm64.exe`, `cursor.exe` | `coding` | `app-reacting` (`coding`) subtle posture + Indigo hint | **JARVIS-DEV** (when help requested) |
| `chrome.exe`, `msedge.exe`, `firefox.exe`, `brave.exe` | `browser` | `app-reacting` (`browsing`) curious gaze | **FRIDAY** / **ATHENA** / **NOVA** |
| `AcroRd32.exe`, `SumatraPDF.exe`, `WINWORD.EXE`, `POWERPNT.EXE`, `Notion.exe` | `study_docs` | `app-reacting` (`studying`) Violet tint | **ATHENA** |
| `acad.exe`, `SLDWORKS.exe`, `MATLAB.exe`, `ansys*.exe` | `engineering` | `app-reacting` (`engineering`) precision reticle | **JARVIS-DEV** / **ATHENA** |
| `WindowsTerminal.exe`, `powershell.exe`, `cmd.exe`, `wt.exe` | `terminal` | `app-reacting` (`terminal`) scan state | **JARVIS-DEV** / **FRIDAY** |
| `explorer.exe` | `files` | `app-reacting` (`files`) | **FRIDAY** |

Broadcast over WebSocket (`roxi:app_context`) **only on state change** (when `hwnd` or `title` changes) to avoid noisy traffic.

---

## 3. Clean Cross-App Interaction Flow

1. **Direct Win32 Control (`app/computer/`):**
   - `focus_window(hwnd)` brings target app to foreground using `ShowWindow(SW_RESTORE)` + `SetForegroundWindow(hwnd)`.
   - `keyboard_type()` / `keyboard_hotkey()` / `mouse_action()` run with `pyautogui.FAILSAFE = True` and sensitive-text filtering (blocking `password`, `otp`, `pin`, `captcha`).
2. **Selected Text Capture / Clipboard Context (User-Initiated Only):**
   - Only when explicitly asked (*"read what's on screen"*, *"explain this code"*), FRIDAY or Screen Perception captures a screenshot via `mss` or sends clean app metadata without background keylogging or unauthorized clipboard sniffing.
3. **Browser Automation (`app/browser/`):**
   - Uses official Playwright Chromium APIs (`browser_navigate`, `browser_extract`, `browser_click`, `browser_type`, `browser_screenshot`) rather than brittle blind coordinates whenever browser automation is requested.
