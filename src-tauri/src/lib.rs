use serde::{Deserialize, Serialize};
use std::fs;
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::os::windows::process::CommandExt;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU16, AtomicU64, Ordering};
use std::sync::Mutex;
use std::time::Duration;
use tauri::{
    menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem, Submenu},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    window::Color,
    Emitter, LogicalPosition, LogicalSize, Manager, PhysicalPosition, WebviewUrl, WebviewWindow,
    WebviewWindowBuilder, Window, WindowEvent,
};

const CREATE_NO_WINDOW: u32 = 0x08000000;
const PORT_RANGE_START: u16 = 18765;
const PORT_RANGE_END: u16 = 18775;

static BACKEND_PORT: AtomicU16 = AtomicU16::new(PORT_RANGE_START);
static IS_EXPANDED: AtomicBool = AtomicBool::new(false);
static IS_TYPING_ACTIVE: AtomicBool = AtomicBool::new(false);
static CURSOR_SEQ: AtomicU64 = AtomicU64::new(0);
static BACKEND_PROCESS: Mutex<Option<ChildState>> = Mutex::new(None);
static POS_STATE: Mutex<SavedPosition> = Mutex::new(SavedPosition {
    x: None,
    y: None,
    locked: false,
});

struct ChildState {
    child: Child,
    pid: u32,
    port: u16,
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, Default)]
struct SavedPosition {
    x: Option<f64>,
    y: Option<f64>,
    locked: bool,
}

#[cfg(target_os = "windows")]
mod win_hotkey {
    use super::*;
    use std::thread;

    #[repr(C)]
    struct POINT {
        x: i32,
        y: i32,
    }

    #[repr(C)]
    struct MSG {
        hwnd: isize,
        message: u32,
        wparam: usize,
        lparam: isize,
        time: u32,
        pt: POINT,
    }

    #[link(name = "user32")]
    unsafe extern "system" {
        fn RegisterHotKey(hwnd: isize, id: i32, fs_modifiers: u32, vk: u32) -> i32;
        fn GetMessageW(lp_msg: *mut MSG, hwnd: isize, msg_min: u32, msg_max: u32) -> i32;
    }

    const WM_HOTKEY: u32 = 0x0312;
    const MOD_CONTROL: u32 = 0x0002;
    const MOD_SHIFT: u32 = 0x0004;
    const MOD_NOREPEAT: u32 = 0x4000;
    const VK_SPACE: u32 = 0x20;

    pub fn spawn_hotkey_listener(app: tauri::AppHandle) {
        thread::spawn(move || unsafe {
            if RegisterHotKey(0, 101, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_SPACE) == 0 {
                return;
            }
            let mut msg: MSG = std::mem::zeroed();
            while GetMessageW(&mut msg as *mut MSG, 0, 0, 0) > 0 {
                if msg.message == WM_HOTKEY && msg.wparam == 101 {
                    if let Some(win) = app.get_webview_window("main") {
                        let _ = win.show();
                        let _ = win.set_focus();
                    }
                    let _ = app.emit("roxi://toggle-bubble", true);
                }
            }
        });
    }
}

fn appdata_dir() -> Option<PathBuf> {
    std::env::var_os("APPDATA").map(|p| PathBuf::from(p).join("ROXI"))
}

fn appdata_root_marker() -> Option<PathBuf> {
    appdata_dir().map(|d| d.join("project_root.txt"))
}

fn appdata_pos_file() -> Option<PathBuf> {
    appdata_dir().map(|d| d.join("window_pos.json"))
}

fn appdata_log_file() -> Option<PathBuf> {
    appdata_dir().map(|d| d.join("backend.log"))
}

fn persist_project_root(root: &PathBuf) {
    if let Some(marker) = appdata_root_marker() {
        if let Some(parent) = marker.parent() {
            let _ = fs::create_dir_all(parent);
        }
        let _ = fs::write(marker, root.to_string_lossy().as_bytes());
    }
}

fn load_saved_position() -> SavedPosition {
    if let Some(path) = appdata_pos_file() {
        if let Ok(raw) = fs::read_to_string(path) {
            if let Ok(parsed) = serde_json::from_str::<SavedPosition>(&raw) {
                return parsed;
            }
        }
    }
    SavedPosition::default()
}

fn write_saved_position(pos: SavedPosition) {
    if let Some(path) = appdata_pos_file() {
        if let Some(parent) = path.parent() {
            let _ = fs::create_dir_all(parent);
        }
        if let Ok(json) = serde_json::to_string_pretty(&pos) {
            let _ = fs::write(path, json);
        }
    }
}

fn is_tcp_port_open(port: u16) -> bool {
    let Ok(addr) = format!("127.0.0.1:{}", port).parse::<SocketAddr>() else {
        return false;
    };
    TcpStream::connect_timeout(&addr, Duration::from_millis(150)).is_ok()
}

fn is_roxi_backend_healthy(port: u16) -> bool {
    let Ok(addr) = format!("127.0.0.1:{}", port).parse::<SocketAddr>() else {
        return false;
    };
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, Duration::from_millis(250)) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(450)));
    let _ = stream.set_write_timeout(Some(Duration::from_millis(250)));

    let req = format!(
        "GET /health HTTP/1.1\r\nHost: 127.0.0.1:{}\r\nConnection: close\r\n\r\n",
        port
    );
    if stream.write_all(req.as_bytes()).is_err() {
        return false;
    }

    let mut resp = String::new();
    let _ = stream.read_to_string(&mut resp);
    resp.contains("200 OK") && resp.contains("jarvis-floating-bot")
}

fn select_backend_port() -> u16 {
    for p in PORT_RANGE_START..=PORT_RANGE_END {
        if is_roxi_backend_healthy(p) {
            return p;
        }
    }
    for p in PORT_RANGE_START..=PORT_RANGE_END {
        if !is_tcp_port_open(p) {
            return p;
        }
    }
    PORT_RANGE_START
}

fn find_project_root() -> Option<PathBuf> {
    if let Ok(env_root) = std::env::var("ROXI_ROOT") {
        let p = PathBuf::from(env_root.trim());
        if p.join("main.py").exists() {
            return Some(p);
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        if cwd.join("main.py").exists() {
            return Some(cwd);
        }
        if let Some(parent) = cwd.parent() {
            if parent.join("main.py").exists() {
                return Some(parent.to_path_buf());
            }
        }
    }
    if let Ok(exe_path) = std::env::current_exe() {
        let mut curr = exe_path.parent();
        while let Some(dir) = curr {
            if dir.join("main.py").exists() {
                return Some(dir.to_path_buf());
            }
            curr = dir.parent();
        }
    }
    if let Some(marker) = appdata_root_marker() {
        if let Ok(raw) = fs::read_to_string(marker) {
            let p = PathBuf::from(raw.trim());
            if p.join("main.py").exists() {
                return Some(p);
            }
        }
    }
    None
}

fn start_python_backend(app_opt: Option<&tauri::AppHandle>) -> bool {
    let port = select_backend_port();
    BACKEND_PORT.store(port, Ordering::SeqCst);

    if is_roxi_backend_healthy(port) {
        log::info!("ROXI Python backend already healthy on port {}.", port);
        if let Some(app) = app_opt {
            let _ = app.emit("roxi://backend-ready", port);
        }
        return true;
    }

    let Some(root) = find_project_root() else {
        log::error!("Could not locate project root containing main.py");
        return false;
    };
    persist_project_root(&root);

    log::info!("Starting Python backend on port {} from: {:?}", port, root);

    let candidates = ["python", "pythonw"];
    for py_bin in candidates {
        let mut cmd = Command::new(py_bin);
        cmd.args(["main.py", "--serve", "websocket"])
            .env("WS_PORT", port.to_string())
            .env("PYTHONUNBUFFERED", "1")
            .current_dir(&root)
            .creation_flags(CREATE_NO_WINDOW);

        if let Some(log_path) = appdata_log_file() {
            if let Some(parent) = log_path.parent() {
                let _ = fs::create_dir_all(parent);
            }
            if let Ok(file) = fs::File::create(&log_path) {
                if let Ok(err_file) = file.try_clone() {
                    cmd.stdout(Stdio::from(file));
                    cmd.stderr(Stdio::from(err_file));
                }
            }
        }

        match cmd.spawn() {
            Ok(child) => {
                let pid = child.id();
                log::info!("Spawned Python backend ({}) PID={} on port={}", py_bin, pid, port);
                if let Ok(mut state) = BACKEND_PROCESS.lock() {
                    *state = Some(ChildState { child, pid, port });
                }
                if let Some(app) = app_opt {
                    let app_clone = app.clone();
                    std::thread::spawn(move || {
                        for _ in 0..45 {
                            if is_roxi_backend_healthy(port) {
                                let _ = app_clone.emit("roxi://backend-ready", port);
                                return;
                            }
                            std::thread::sleep(Duration::from_millis(150));
                        }
                    });
                }
                return true;
            }
            Err(_) => continue,
        }
    }
    log::error!("Failed to spawn Python backend via python or pythonw.");
    false
}

fn stop_python_backend() {
    if let Ok(mut state) = BACKEND_PROCESS.lock() {
        if let Some(mut child_state) = state.take() {
            log::info!(
                "Terminating Python backend PID={} (port={})",
                child_state.pid,
                child_state.port
            );
            let _ = Command::new("taskkill")
                .args(["/F", "/T", "/PID", &child_state.pid.to_string()])
                .creation_flags(CREATE_NO_WINDOW)
                .output();
            let _ = child_state.child.kill();
            let _ = child_state.child.wait();
        }
    }
}

fn monitor_bounds(win: &WebviewWindow) -> Option<(f64, f64, f64, f64)> {
    let mon = win
        .current_monitor()
        .ok()
        .flatten()
        .or_else(|| win.primary_monitor().ok().flatten())?;
    let scale = mon.scale_factor();
    let pos = mon.position();
    let size = mon.size();
    Some((
        pos.x as f64 / scale,
        pos.y as f64 / scale,
        size.width as f64 / scale,
        size.height as f64 / scale,
    ))
}

fn default_face_origin(win: &WebviewWindow, face_w: f64) -> (f64, f64) {
    if let Some((mon_x, mon_y, mon_w, _)) = monitor_bounds(win) {
        (mon_x + (mon_w - face_w) / 2.0, mon_y + 10.0)
    } else {
        (600.0, 10.0)
    }
}

fn place_main_window(win: &WebviewWindow, width: f64, height: f64, expanded: bool) {
    let face_w = 108.0;
    let face_h = 96.0;

    let saved = POS_STATE.lock().ok().map(|g| *g).unwrap_or_default();
    let (base_x, base_y) = match (saved.x, saved.y) {
        (Some(x), Some(y)) => (x, y),
        _ => default_face_origin(win, face_w),
    };

    let (mut target_x, mut target_y) = if width > face_w {
        // Keep the top-center floating character anchored in its exact screen spot
        (base_x + (face_w - width) / 2.0, base_y)
    } else {
        (base_x, base_y)
    };

    if let Some((mon_x, mon_y, mon_w, mon_h)) = monitor_bounds(win) {
        let max_x = (mon_x + mon_w - width - 6.0).max(mon_x + 4.0);
        let max_y = (mon_y + mon_h - height - 6.0).max(mon_y + 4.0);
        target_x = target_x.clamp(mon_x + 4.0, max_x);
        target_y = target_y.clamp(mon_y + 4.0, max_y);
    }

    let _ = win.set_size(LogicalSize::new(width, height));
    let _ = win.set_position(LogicalPosition::new(target_x, target_y));

    if !expanded {
        if let Ok(mut guard) = POS_STATE.lock() {
            if guard.x.is_none() || guard.y.is_none() {
                guard.x = Some(target_x);
                guard.y = Some(target_y);
            }
        }
    }
    let _ = face_h;
}

#[tauri::command]
fn get_ws_port() -> u16 {
    BACKEND_PORT.load(Ordering::SeqCst)
}

#[tauri::command]
fn get_position_state() -> serde_json::Value {
    let saved = POS_STATE.lock().ok().map(|g| *g).unwrap_or_default();
    serde_json::json!(saved)
}

#[tauri::command]
fn set_position_locked(app: tauri::AppHandle, locked: bool) -> serde_json::Value {
    let expanded = IS_EXPANDED.load(Ordering::SeqCst);
    let mut updated = POS_STATE.lock().ok().map(|g| *g).unwrap_or_default();
    updated.locked = locked;

    if let Some(win) = app.get_webview_window("main") {
        if let (Ok(outer), Ok(scale)) = (win.outer_position(), win.scale_factor()) {
            let cur_x = outer.x as f64 / scale;
            let cur_y = outer.y as f64 / scale;
            if !expanded {
                updated.x = Some(cur_x);
                updated.y = Some(cur_y);
            } else if updated.x.is_none() || updated.y.is_none() {
                updated.x = Some(cur_x + (392.0 - 108.0) / 2.0);
                updated.y = Some(cur_y);
            }
        }
    }

    if let Ok(mut guard) = POS_STATE.lock() {
        *guard = updated;
    }
    write_saved_position(updated);

    let val = serde_json::json!(updated);
    let _ = app.emit("roxi://position-state", &val);
    val
}

#[tauri::command]
fn save_window_position(
    app: tauri::AppHandle,
    x: Option<f64>,
    y: Option<f64>,
    locked: bool,
) -> serde_json::Value {
    let mut updated = POS_STATE.lock().ok().map(|g| *g).unwrap_or_default();
    if let Some(xv) = x {
        updated.x = Some(xv);
    }
    if let Some(yv) = y {
        updated.y = Some(yv);
    }
    updated.locked = locked;

    if let Ok(mut guard) = POS_STATE.lock() {
        *guard = updated;
    }
    write_saved_position(updated);

    if !IS_EXPANDED.load(Ordering::SeqCst) {
        if let Some(win) = app.get_webview_window("main") {
            place_main_window(&win, 108.0, 96.0, false);
        }
    }

    let val = serde_json::json!(updated);
    let _ = app.emit("roxi://position-state", &val);
    val
}

#[tauri::command]
fn set_bot_layout(app: tauri::AppHandle, _mode: String, expanded: bool) {
    let Some(win) = app.get_webview_window("main") else {
        return;
    };

    let was_expanded = IS_EXPANDED.swap(expanded, Ordering::SeqCst);
    // Capture collapsed origin right before expanding if not recorded yet
    if !was_expanded && expanded {
        if let (Ok(outer), Ok(scale)) = (win.outer_position(), win.scale_factor()) {
            if let Ok(mut guard) = POS_STATE.lock() {
                guard.x = Some(outer.x as f64 / scale);
                guard.y = Some(outer.y as f64 / scale);
                write_saved_position(*guard);
            }
        }
    }

    let typing = IS_TYPING_ACTIVE.load(Ordering::SeqCst);
    let (w, h) = if expanded {
        if typing { (392.0, 424.0) } else { (392.0, 386.0) }
    } else if typing {
        (200.0, 152.0)
    } else {
        (108.0, 96.0)
    };
    place_main_window(&win, w, h, expanded);

    if expanded {
        let _ = win.set_focus();
    }
}

#[tauri::command]
fn set_typing_keyboard(app: tauri::AppHandle, active: bool) {
    IS_TYPING_ACTIVE.store(active, Ordering::SeqCst);
    let Some(win) = app.get_webview_window("main") else {
        return;
    };
    let expanded = IS_EXPANDED.load(Ordering::SeqCst);
    let (w, h) = if expanded {
        if active { (392.0, 424.0) } else { (392.0, 386.0) }
    } else if active {
        (200.0, 152.0)
    } else {
        (108.0, 96.0)
    };
    place_main_window(&win, w, h, expanded);
}

#[tauri::command]
async fn show_action_cursor(app: tauri::AppHandle, x: f64, y: f64, action: String) {
    let seq = CURSOR_SEQ.fetch_add(1, Ordering::SeqCst) + 1;
    let win = if let Some(existing) = app.get_webview_window("cursor") {
        existing
    } else {
        let builder = WebviewWindowBuilder::new(
            &app,
            "cursor",
            WebviewUrl::App("index.html?view=cursor".into()),
        )
        .title("ROXI Cursor")
        .inner_size(72.0, 72.0)
        .resizable(false)
        .decorations(false)
        .transparent(true)
        .shadow(false)
        .no_redirection_bitmap(true)
        .always_on_top(true)
        .skip_taskbar(true)
        .focused(false)
        .focusable(false);

        match builder.build() {
            Ok(w) => {
                let _ = w.set_background_color(Some(Color(0, 0, 0, 0)));
                let _ = w.set_ignore_cursor_events(true);
                w
            }
            Err(_) => return,
        }
    };

    let scale = win.scale_factor().unwrap_or(1.0);
    let half_px = (36.0 * scale).round() as i32;
    let px_x = x.round() as i32 - half_px;
    let px_y = y.round() as i32 - half_px;
    let _ = win.set_ignore_cursor_events(true);
    let _ = win.set_position(PhysicalPosition::new(px_x, px_y));
    let _ = win.show();
    let payload = serde_json::json!({ "x": x, "y": y, "action": action, "seq": seq });
    let _ = app.emit("roxi://cursor-pulse", &payload);

    let app_hide = app.clone();
    std::thread::spawn(move || {
        std::thread::sleep(Duration::from_millis(950));
        if CURSOR_SEQ.load(Ordering::SeqCst) == seq {
            if let Some(cwin) = app_hide.get_webview_window("cursor") {
                let _ = cwin.hide();
            }
        }
    });
}

#[tauri::command]
fn start_drag(window: Window) -> bool {
    let locked = POS_STATE.lock().ok().map(|g| g.locked).unwrap_or(false);
    if locked {
        return false;
    }
    let _ = window.start_dragging();
    true
}

fn open_or_focus_settings_window(app: &tauri::AppHandle) {
    if let Some(existing) = app.get_webview_window("settings") {
        let _ = existing.show();
        let _ = existing.set_focus();
        return;
    }

    let builder = WebviewWindowBuilder::new(
        app,
        "settings",
        WebviewUrl::App("index.html?view=settings".into()),
    )
    .title("ROXI Settings")
    .inner_size(380.0, 575.0)
    .resizable(false)
    .decorations(false)
    .transparent(true)
    .shadow(false)
    .no_redirection_bitmap(true)
    .always_on_top(true)
    .skip_taskbar(true)
    .center();

    if let Ok(win) = builder.build() {
        let _ = win.set_background_color(Some(Color(0, 0, 0, 0)));
        let _ = win.show();
        let _ = win.set_focus();
    }
}

#[tauri::command]
async fn open_settings_window(app: tauri::AppHandle) {
    open_or_focus_settings_window(&app);
}

#[tauri::command]
fn close_settings_window(app: tauri::AppHandle) {
    if let Some(win) = app.get_webview_window("settings") {
        let _ = win.close();
    }
}

#[tauri::command]
fn broadcast_settings_patch(app: tauri::AppHandle, patch: serde_json::Value) {
    let _ = app.emit("roxi://settings-updated", patch);
}

#[tauri::command]
fn show_context_menu(
    window: Window,
    app: tauri::AppHandle,
    active_agent: String,
    intel_mode: String,
    voice_enabled: bool,
    desktop_mode: bool,
    position_locked: bool,
) -> Result<(), String> {
    let toggle_bubble = MenuItem::with_id(
        &app,
        "ctx:toggle_bubble",
        "Toggle Chat (Ctrl+Shift+Space)",
        true,
        None::<&str>,
    )
    .map_err(|e| e.to_string())?;
    let sep1 = PredefinedMenuItem::separator(&app).map_err(|e| e.to_string())?;

    let ag_roxi = CheckMenuItem::with_id(&app, "ctx:agent:roxi", "Auto · ROXI (Jarvis Head)", true, active_agent == "roxi", None::<&str>).map_err(|e| e.to_string())?;
    let ag_atlas = CheckMenuItem::with_id(&app, "ctx:agent:atlas", "ATLAS · Career Coach", true, active_agent == "atlas", None::<&str>).map_err(|e| e.to_string())?;
    let ag_dev = CheckMenuItem::with_id(&app, "ctx:agent:jarvis_dev", "JARVIS-DEV · Coder", true, active_agent == "jarvis_dev", None::<&str>).map_err(|e| e.to_string())?;
    let ag_athena = CheckMenuItem::with_id(&app, "ctx:agent:athena", "ATHENA · Teacher", true, active_agent == "athena", None::<&str>).map_err(|e| e.to_string())?;
    let ag_nova = CheckMenuItem::with_id(&app, "ctx:agent:nova", "NOVA · Creator & Video", true, active_agent == "nova", None::<&str>).map_err(|e| e.to_string())?;
    let ag_friday = CheckMenuItem::with_id(&app, "ctx:agent:friday", "FRIDAY · System & Apps", true, active_agent == "friday", None::<&str>).map_err(|e| e.to_string())?;

    let agents_sub = Submenu::with_items(
        &app,
        "Active Agent",
        true,
        &[&ag_roxi, &ag_atlas, &ag_dev, &ag_athena, &ag_nova, &ag_friday],
    )
    .map_err(|e| e.to_string())?;

    let fast_item = CheckMenuItem::with_id(&app, "ctx:mode_fast", "Fast Mode (Low Latency)", true, intel_mode != "accurate", None::<&str>).map_err(|e| e.to_string())?;
    let acc_item = CheckMenuItem::with_id(&app, "ctx:mode_accurate", "Accurate Mode (Deep)", true, intel_mode == "accurate", None::<&str>).map_err(|e| e.to_string())?;
    let voice_item = CheckMenuItem::with_id(&app, "ctx:toggle_voice", "Voice / Mute Enabled", true, voice_enabled, None::<&str>).map_err(|e| e.to_string())?;
    let desktop_item = CheckMenuItem::with_id(&app, "ctx:toggle_desktop", "Desktop / App-Awareness Mode", true, desktop_mode, None::<&str>).map_err(|e| e.to_string())?;

    let sep2 = PredefinedMenuItem::separator(&app).map_err(|e| e.to_string())?;
    let unlock_item = CheckMenuItem::with_id(
        &app,
        "ctx:unlock_position",
        "Move / Unlock Position",
        true,
        !position_locked,
        None::<&str>,
    )
    .map_err(|e| e.to_string())?;
    let lock_save_item = MenuItem::with_id(
        &app,
        "ctx:lock_position",
        "Save & Lock Position",
        true,
        None::<&str>,
    )
    .map_err(|e| e.to_string())?;
    let settings_item = MenuItem::with_id(&app, "ctx:open_settings", "Settings...", true, None::<&str>).map_err(|e| e.to_string())?;

    let sep3 = PredefinedMenuItem::separator(&app).map_err(|e| e.to_string())?;
    let restart_item = MenuItem::with_id(&app, "ctx:restart_backend", "Restart Backend", true, None::<&str>).map_err(|e| e.to_string())?;
    let hide_item = MenuItem::with_id(&app, "ctx:hide", "Hide to System Tray", true, None::<&str>).map_err(|e| e.to_string())?;
    let quit_item = MenuItem::with_id(&app, "ctx:quit", "Quit ROXI", true, None::<&str>).map_err(|e| e.to_string())?;

    let menu = Menu::with_items(
        &app,
        &[
            &toggle_bubble,
            &sep1,
            &agents_sub,
            &fast_item,
            &acc_item,
            &voice_item,
            &desktop_item,
            &sep2,
            &unlock_item,
            &lock_save_item,
            &settings_item,
            &sep3,
            &restart_item,
            &hide_item,
            &quit_item,
        ],
    )
    .map_err(|e| e.to_string())?;

    window.popup_menu(&menu).map_err(|e| e.to_string())?;
    Ok(())
}

#[tauri::command]
fn minimize_window(window: Window) {
    let _ = window.minimize();
}

#[tauri::command]
fn close_window(window: Window) {
    let _ = window.hide();
}

#[tauri::command]
async fn quit_app(app_handle: tauri::AppHandle) {
    let _ = tauri::async_runtime::spawn_blocking(stop_python_backend).await;
    app_handle.exit(0);
}

#[tauri::command]
fn get_backend_status() -> serde_json::Value {
    let port = BACKEND_PORT.load(Ordering::SeqCst);
    let listening = is_roxi_backend_healthy(port);
    let managed_pid = BACKEND_PROCESS
        .lock()
        .ok()
        .and_then(|s| s.as_ref().map(|c| c.pid));

    serde_json::json!({
        "listening": listening,
        "port": port,
        "managed": managed_pid.is_some(),
        "pid": managed_pid
    })
}

#[tauri::command]
async fn restart_backend(app: tauri::AppHandle) -> bool {
    tauri::async_runtime::spawn_blocking(move || {
        stop_python_backend();
        std::thread::sleep(Duration::from_millis(350));
        start_python_backend(Some(&app))
    })
    .await
    .unwrap_or(false)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let loaded_pos = load_saved_position();
    if let Ok(mut guard) = POS_STATE.lock() {
        *guard = loaded_pos;
    }

    let app = tauri::Builder::default()
        .setup(|app| {
            if cfg!(debug_assertions) {
                app.handle().plugin(
                    tauri_plugin_log::Builder::default()
                        .level(log::LevelFilter::Info)
                        .build(),
                )?;
            }

            // Start Python backend quietly on verified clean ROXI port (18765+)
            start_python_backend(Some(app.handle()));

            // Configure minimal transparent floating character window
            if let Some(main_win) = app.get_webview_window("main") {
                let _ = main_win.set_background_color(Some(Color(0, 0, 0, 0)));
                let _ = main_win.set_always_on_top(true);
                let _ = main_win.set_skip_taskbar(true);
                place_main_window(&main_win, 108.0, 96.0, false);
                let _ = main_win.show();

                let main_for_events = main_win.clone();
                let app_for_events = app.handle().clone();
                main_win.on_window_event(move |event| {
                    if let WindowEvent::Moved(phys) = event {
                        if !IS_EXPANDED.load(Ordering::SeqCst) {
                            let locked = POS_STATE.lock().ok().map(|g| g.locked).unwrap_or(false);
                            if !locked {
                                if let Ok(scale) = main_for_events.scale_factor() {
                                    let lx = phys.x as f64 / scale;
                                    let ly = phys.y as f64 / scale;
                                    let updated = SavedPosition {
                                        x: Some(lx),
                                        y: Some(ly),
                                        locked: false,
                                    };
                                    if let Ok(mut guard) = POS_STATE.lock() {
                                        *guard = updated;
                                    }
                                    write_saved_position(updated);
                                    let _ = app_for_events
                                        .emit("roxi://position-state", serde_json::json!(updated));
                                }
                            }
                        }
                    }
                });

                main_win.on_menu_event(|window, event| {
                    let id = event.id().as_ref();
                    let app_h = window.app_handle();
                    match id {
                        "ctx:open_settings" => {
                            let app_spawn = app_h.clone();
                            tauri::async_runtime::spawn(async move {
                                open_or_focus_settings_window(&app_spawn);
                            });
                        }
                        "ctx:unlock_position" => {
                            let cur_locked = POS_STATE.lock().ok().map(|g| g.locked).unwrap_or(false);
                            set_position_locked(app_h.clone(), !cur_locked);
                        }
                        "ctx:lock_position" => {
                            set_position_locked(app_h.clone(), true);
                        }
                        "ctx:restart_backend" => {
                            let app_spawn = app_h.clone();
                            tauri::async_runtime::spawn(async move {
                                let _ = restart_backend(app_spawn).await;
                            });
                        }
                        "ctx:hide" => {
                            let _ = window.hide();
                        }
                        "ctx:quit" => {
                            stop_python_backend();
                            app_h.exit(0);
                        }
                        _ if id.starts_with("ctx:") => {
                            let action = id.trim_start_matches("ctx:");
                            let _ = app_h.emit("roxi://menu-action", action);
                        }
                        _ => {}
                    }
                });
            }

            #[cfg(target_os = "windows")]
            win_hotkey::spawn_hotkey_listener(app.handle().clone());

            // Tray Menu
            let show_i = MenuItem::with_id(app, "show", "Show ROXI Face", true, None::<&str>)?;
            let bubble_i = MenuItem::with_id(app, "toggle_bubble", "Toggle Chat", true, None::<&str>)?;
            let unlock_i = MenuItem::with_id(app, "unlock_pos", "Move / Unlock Position", true, None::<&str>)?;
            let lock_i = MenuItem::with_id(app, "lock_pos", "Save & Lock Position", true, None::<&str>)?;
            let settings_i = MenuItem::with_id(app, "settings", "Settings...", true, None::<&str>)?;
            let hide_i = MenuItem::with_id(app, "hide", "Hide to Tray", true, None::<&str>)?;
            let restart_i = MenuItem::with_id(app, "restart", "Restart Backend", true, None::<&str>)?;
            let quit_i = MenuItem::with_id(app, "quit", "Quit ROXI", true, None::<&str>)?;
            let tray_menu = Menu::with_items(
                app,
                &[
                    &show_i,
                    &bubble_i,
                    &unlock_i,
                    &lock_i,
                    &settings_i,
                    &hide_i,
                    &restart_i,
                    &quit_i,
                ],
            )?;

            let _tray = TrayIconBuilder::new()
                .icon(app.default_window_icon().unwrap().clone())
                .menu(&tray_menu)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, event| match event.id().as_ref() {
                    "show" => {
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.show();
                            let _ = window.set_always_on_top(true);
                        }
                    }
                    "toggle_bubble" => {
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.show();
                            let _ = window.set_focus();
                        }
                        let _ = app.emit("roxi://toggle-bubble", true);
                    }
                    "unlock_pos" => {
                        set_position_locked(app.clone(), false);
                    }
                    "lock_pos" => {
                        set_position_locked(app.clone(), true);
                    }
                    "settings" => {
                        let app_spawn = app.clone();
                        tauri::async_runtime::spawn(async move {
                            open_or_focus_settings_window(&app_spawn);
                        });
                    }
                    "hide" => {
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.hide();
                        }
                    }
                    "restart" => {
                        let app_spawn = app.clone();
                        tauri::async_runtime::spawn(async move {
                            let _ = restart_backend(app_spawn).await;
                        });
                    }
                    "quit" => {
                        stop_python_backend();
                        app.exit(0);
                    }
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event
                    {
                        let app = tray.app_handle();
                        if let Some(window) = app.get_webview_window("main") {
                            if window.is_visible().unwrap_or(false) {
                                let _ = window.hide();
                            } else {
                                let _ = window.show();
                                let _ = window.set_always_on_top(true);
                            }
                        }
                    }
                })
                .build(app)?;

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            get_ws_port,
            get_position_state,
            set_position_locked,
            save_window_position,
            set_bot_layout,
            start_drag,
            open_settings_window,
            close_settings_window,
            broadcast_settings_patch,
            show_context_menu,
            minimize_window,
            close_window,
            quit_app,
            get_backend_status,
            restart_backend,
            set_typing_keyboard,
            show_action_cursor
        ])
        .build(tauri::generate_context!())
        .expect("error while building tauri application");

    app.run(|_app_handle, event| {
        if let tauri::RunEvent::ExitRequested { .. } = event {
            stop_python_backend();
        }
    });
}
