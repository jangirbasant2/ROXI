use std::net::{SocketAddr, TcpStream};
use std::os::windows::process::CommandExt;
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::Mutex;
use std::time::Duration;
use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    Manager, Window,
};

const CREATE_NO_WINDOW: u32 = 0x08000000;

static BACKEND_PROCESS: Mutex<Option<ChildState>> = Mutex::new(None);

struct ChildState {
    child: Child,
    pid: u32,
}

fn is_port_listening(port: u16) -> bool {
    let addr: SocketAddr = format!("127.0.0.1:{}", port).parse().unwrap();
    TcpStream::connect_timeout(&addr, Duration::from_millis(300)).is_ok()
}

fn find_project_root() -> Option<PathBuf> {
    // 1. Current working directory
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
    // 2. Executable parent directories
    if let Ok(exe_path) = std::env::current_exe() {
        let mut curr = exe_path.parent();
        while let Some(dir) = curr {
            if dir.join("main.py").exists() {
                return Some(dir.to_path_buf());
            }
            curr = dir.parent();
        }
    }
    None
}

fn start_python_backend() -> bool {
    if is_port_listening(8765) {
        log::info!("Backend already listening on port 8765.");
        return true;
    }

    let Some(root) = find_project_root() else {
        log::error!("Could not locate project root containing main.py");
        return false;
    };

    log::info!("Starting Python backend from: {:?}", root);
    match Command::new("python")
        .args(["main.py", "--serve", "websocket"])
        .current_dir(&root)
        .creation_flags(CREATE_NO_WINDOW)
        .spawn()
    {
        Ok(child) => {
            let pid = child.id();
            log::info!("Spawned Python backend process with PID: {}", pid);
            if let Ok(mut state) = BACKEND_PROCESS.lock() {
                *state = Some(ChildState { child, pid });
            }
            true
        }
        Err(err) => {
            log::error!("Failed to spawn python backend: {}", err);
            false
        }
    }
}

fn stop_python_backend() {
    if let Ok(mut state) = BACKEND_PROCESS.lock() {
        if let Some(mut child_state) = state.take() {
            log::info!("Terminating Python backend PID: {}", child_state.pid);
            // Kill child process tree on Windows
            let _ = Command::new("taskkill")
                .args(["/F", "/T", "/PID", &child_state.pid.to_string()])
                .creation_flags(CREATE_NO_WINDOW)
                .output();
            let _ = child_state.child.kill();
            let _ = child_state.child.wait();
        }
    }
}

#[tauri::command]
fn minimize_window(window: Window) {
    let _ = window.minimize();
}

#[tauri::command]
fn toggle_maximize_window(window: Window) {
    if let Ok(is_max) = window.is_maximized() {
        if is_max {
            let _ = window.unmaximize();
        } else {
            let _ = window.maximize();
        }
    }
}

#[tauri::command]
fn close_window(window: Window) {
    let _ = window.hide();
}

#[tauri::command]
fn quit_app(app_handle: tauri::AppHandle) {
    stop_python_backend();
    app_handle.exit(0);
}

#[tauri::command]
fn get_backend_status() -> serde_json::Value {
    let listening = is_port_listening(8765);
    let managed_pid = BACKEND_PROCESS
        .lock()
        .ok()
        .and_then(|s| s.as_ref().map(|c| c.pid));

    serde_json::json!({
        "listening": listening,
        "managed": managed_pid.is_some(),
        "pid": managed_pid
    })
}

#[tauri::command]
fn restart_backend() -> bool {
    stop_python_backend();
    std::thread::sleep(Duration::from_millis(500));
    start_python_backend()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .setup(|app| {
            if cfg!(debug_assertions) {
                app.handle().plugin(
                    tauri_plugin_log::Builder::default()
                        .level(log::LevelFilter::Info)
                        .build(),
                )?;
            }

            // Start Python backend supervisor if needed
            start_python_backend();

            // Create tray menu
            let show_i = MenuItem::with_id(app, "show", "Show ROXI", true, None::<&str>)?;
            let hide_i = MenuItem::with_id(app, "hide", "Minimize to Tray", true, None::<&str>)?;
            let restart_i = MenuItem::with_id(app, "restart", "Restart Backend", true, None::<&str>)?;
            let quit_i = MenuItem::with_id(app, "quit", "Quit ROXI", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&show_i, &hide_i, &restart_i, &quit_i])?;

            let _tray = TrayIconBuilder::new()
                .icon(app.default_window_icon().unwrap().clone())
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "show" => {
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.show();
                            let _ = window.set_focus();
                        }
                    }
                    "hide" => {
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.hide();
                        }
                    }
                    "restart" => {
                        restart_backend();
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
                                let _ = window.set_focus();
                            }
                        }
                    }
                })
                .build(app)?;

            // Ensure window is shown and focused on startup
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.show();
                let _ = window.set_focus();
            }

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            minimize_window,
            toggle_maximize_window,
            close_window,
            quit_app,
            get_backend_status,
            restart_backend
        ])
        .build(tauri::generate_context!())
        .expect("error while building tauri application");

    app.run(|_app_handle, event| {
        if let tauri::RunEvent::ExitRequested { .. } = event {
            stop_python_backend();
        }
    });
}


