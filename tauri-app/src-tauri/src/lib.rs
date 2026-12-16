use serde::Serialize;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Condvar, Mutex};
use tauri::{Manager, RunEvent};

#[derive(Clone, Serialize)]
pub struct BackendConfig {
    pub port: u16,
    pub token: String,
}

enum BackendStatus {
    Starting,
    Ready(BackendConfig),
    Failed(String),
}

struct BackendState {
    status: Arc<(Mutex<BackendStatus>, Condvar)>,
    child: Arc<Mutex<Option<Child>>>,
}

#[tauri::command]
async fn get_backend_config(state: tauri::State<'_, BackendState>) -> Result<BackendConfig, String> {
    let status_pair = Arc::clone(&state.status);
    tauri::async_runtime::spawn_blocking(move || {
        let (lock, cvar) = &*status_pair;
        let mut guard = lock
            .lock()
            .map_err(|_| "Backend state lock poisoned".to_string())?;
        loop {
            match &*guard {
                BackendStatus::Starting => {
                    guard = cvar
                        .wait(guard)
                        .map_err(|_| "Backend state lock poisoned".to_string())?;
                }
                BackendStatus::Ready(cfg) => return Ok(cfg.clone()),
                BackendStatus::Failed(err) => return Err(err.clone()),
            }
        }
    })
    .await
    .map_err(|err| format!("Failed awaiting backend readiness: {err}"))?
}

#[tauri::command]
fn open_external_url(url: String) -> Result<(), String> {
    if !url.starts_with("https://github.com/TahuatauTempeh/pebble/") {
        return Err("Refusing to open untrusted external URL".to_string());
    }

    #[cfg(target_os = "macos")]
    let spawn_result = Command::new("open").arg(&url).spawn();

    #[cfg(target_os = "windows")]
    let spawn_result = Command::new("cmd").args(["/C", "start", "", &url]).spawn();

    #[cfg(target_os = "linux")]
    let spawn_result = Command::new("xdg-open").arg(&url).spawn();

    spawn_result
        .map(|_| ())
        .map_err(|err| format!("Failed to open browser: {err}"))
}

fn find_project_root() -> Result<PathBuf, String> {
    if let Ok(explicit) = std::env::var("PEBBLE_ROOT") {
        let candidate = PathBuf::from(explicit);
        if candidate.join("backend").join("server.py").is_file() {
            return Ok(candidate);
        }
    }

    let mut seeds: Vec<PathBuf> = Vec::new();
    if let Ok(cwd) = std::env::current_dir() {
        seeds.push(cwd);
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(parent) = exe.parent() {
            seeds.push(parent.to_path_buf());
        }
    }
    seeds.push(PathBuf::from(env!("CARGO_MANIFEST_DIR")));

    for seed in seeds {
        let mut cursor = Some(seed.as_path());
        while let Some(dir) = cursor {
            if dir.join("backend").join("server.py").is_file() {
                return Ok(dir.to_path_buf());
            }
            cursor = dir.parent();
        }
    }

    Err("Unable to locate Pebble backend/server.py".to_string())
}

fn find_python_executable() -> String {
    if let Ok(explicit) = std::env::var("PEBBLE_PYTHON") {
        if !explicit.trim().is_empty() {
            return explicit;
        }
    }

    let candidates = [
        "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3",
        "python3",
        "python",
    ];
    for candidate in candidates {
        if Command::new(candidate)
            .arg("--version")
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status()
            .map(|status| status.success())
            .unwrap_or(false)
        {
            return candidate.to_string();
        }
    }
    "python3".to_string()
}

fn find_bundled_sidecar(resource_dir: Option<&Path>) -> Option<PathBuf> {
    let sidecar_name = if cfg!(windows) {
        "pebble-backend.exe"
    } else {
        "pebble-backend"
    };

    if let Some(exe_dir) = std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|d| d.to_path_buf()))
    {
        let onedir_candidate = exe_dir.join("pebble-backend").join(sidecar_name);
        if onedir_candidate.is_file() {
            return Some(onedir_candidate);
        }
    }

    if let Some(res_dir) = resource_dir {
        let res_candidate = res_dir.join("pebble-backend").join(sidecar_name);
        if res_candidate.is_file() {
            return Some(res_candidate);
        }
    }

    if let Some(exe_dir) = std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|d| d.to_path_buf()))
    {
        let legacy_candidate = exe_dir.join(sidecar_name);
        if legacy_candidate.is_file() {
            return Some(legacy_candidate);
        }
    }

    None
}

fn spawn_python_backend(
    resource_dir: Option<&Path>,
    app_version: &str,
    child_slot: &Arc<Mutex<Option<Child>>>,
) -> Result<BackendConfig, String> {
    let mut cmd = if let Some(sidecar_bin) = find_bundled_sidecar(resource_dir) {
        let mut c = Command::new(&sidecar_bin);
        if let Some(parent) = sidecar_bin.parent() {
            c.current_dir(parent);
        }
        c
    } else {
        let project_root = find_project_root()?;
        let script_path = project_root.join("backend").join("server.py");
        let python_bin = find_python_executable();

        let mut c = Command::new(&python_bin);
        c.arg("-u")
            .arg(&script_path)
            .current_dir(&project_root);
        c
    };

    cmd.env("PYTHONUNBUFFERED", "1")
        .env("PM4PY_SHOW_PROGRESS_BAR", "False")
        .env("PEBBLE_APP_VERSION", app_version)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());

    let mut child = cmd
        .spawn()
        .map_err(|err| format!("Failed to start Pebble backend: {err}"))?;

    if let Some(stderr) = child.stderr.take() {
        std::thread::spawn(move || {
            let reader = BufReader::new(stderr);
            for line in reader.lines().map_while(Result::ok) {
                eprintln!("[pebble-backend] {line}");
            }
        });
    }

    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| "Backend stdout pipe missing".to_string())?;

    if let Ok(mut guard) = child_slot.lock() {
        *guard = Some(child);
    }

    let mut reader = BufReader::new(stdout);
    let mut line = String::new();
    let bytes = reader
        .read_line(&mut line)
        .map_err(|err| format!("Failed reading backend startup banner: {err}"))?;
    if bytes == 0 {
        return Err("Python backend exited before reporting port".to_string());
    }

    let parts: Vec<&str> = line.trim().split_whitespace().collect();
    if parts.len() != 3 || parts[0] != "PEBBLE_BACKEND_READY" {
        return Err(format!("Unexpected backend handshake: {}", line.trim()));
    }
    let port: u16 = parts[1]
        .parse()
        .map_err(|err| format!("Invalid backend port '{}': {err}", parts[1]))?;
    let token = parts[2].to_string();

    Ok(BackendConfig { port, token })
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let status_pair = Arc::new((Mutex::new(BackendStatus::Starting), Condvar::new()));
    let child_slot: Arc<Mutex<Option<Child>>> = Arc::new(Mutex::new(None));

    let status_for_setup = Arc::clone(&status_pair);
    let child_for_setup = Arc::clone(&child_slot);

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(BackendState {
            status: Arc::clone(&status_pair),
            child: Arc::clone(&child_slot),
        })
        .setup(move |app| {
            let resource_dir = app.path().resource_dir().ok();
            let app_version = app.package_info().version.to_string();
            let status_clone = Arc::clone(&status_for_setup);
            let child_clone = Arc::clone(&child_for_setup);

            std::thread::spawn(move || {
                let result =
                    spawn_python_backend(resource_dir.as_deref(), &app_version, &child_clone);
                let (lock, cvar) = &*status_clone;
                if let Ok(mut guard) = lock.lock() {
                    *guard = match result {
                        Ok(cfg) => BackendStatus::Ready(cfg),
                        Err(err) => BackendStatus::Failed(err),
                    };
                    cvar.notify_all();
                }
            });

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![get_backend_config, open_external_url])
        .build(tauri::generate_context!())
        .expect("error while building Pebble Tauri application");

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            let state = app_handle.state::<BackendState>();
            if let Ok(mut guard) = state.child.lock() {
                if let Some(mut proc_child) = guard.take() {
                    let _ = proc_child.kill();
                    let _ = proc_child.wait();
                }
            };
        }
    });
}
