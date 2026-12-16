use serde::Serialize;
use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use tauri::{Manager, RunEvent};

#[derive(Clone, Serialize)]
pub struct BackendConfig {
    pub port: u16,
    pub token: String,
}

struct BackendState {
    config: BackendConfig,
    child: Mutex<Option<Child>>,
}

#[tauri::command]
fn get_backend_config(state: tauri::State<'_, BackendState>) -> BackendConfig {
    state.config.clone()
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

fn find_bundled_sidecar() -> Option<PathBuf> {
    let exe_path = std::env::current_exe().ok()?;
    let exe_dir = exe_path.parent()?;
    let sidecar_name = if cfg!(windows) {
        "pebble-backend.exe"
    } else {
        "pebble-backend"
    };
    let candidate = exe_dir.join(sidecar_name);
    if candidate.is_file() {
        Some(candidate)
    } else {
        None
    }
}

fn spawn_python_backend() -> Result<(BackendConfig, Child), String> {
    let mut cmd = if let Some(sidecar_bin) = find_bundled_sidecar() {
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

    Ok((BackendConfig { port, token }, child))
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let (config, child) =
        spawn_python_backend().expect("Failed to launch Pebble Python process mining backend");

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(BackendState {
            config,
            child: Mutex::new(Some(child)),
        })
        .invoke_handler(tauri::generate_handler![get_backend_config])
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
