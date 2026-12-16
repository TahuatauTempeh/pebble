# unified entrypoint for Pebble
# launches the Tauri desktop UI by default (or the Tkinter fallback with --tk)

import argparse
import multiprocessing
import os
import shutil
import subprocess
import sys


def _project_root():
    return os.path.dirname(os.path.abspath(__file__))


def _build_launch_env(project_root):
    env = os.environ.copy()
    env["PEBBLE_ROOT"] = project_root
    env["PEBBLE_PYTHON"] = sys.executable

    extra_bins = [
        os.path.join(os.path.expanduser("~"), ".cargo", "bin"),
        "/opt/homebrew/bin",
        "/usr/local/bin",
    ]
    current_path = env.get("PATH", "")
    existing_parts = current_path.split(os.pathsep) if current_path else []
    prefix = [p for p in extra_bins if os.path.isdir(p) and p not in existing_parts]
    if prefix:
        env["PATH"] = os.pathsep.join(prefix + existing_parts)
    return env


def _newest_source_mtime(tauri_dir):
    newest = 0.0
    for rel_dir in ("src", os.path.join("src-tauri", "src")):
        root_dir = os.path.join(tauri_dir, rel_dir)
        if not os.path.isdir(root_dir):
            continue
        for current_root, _, filenames in os.walk(root_dir):
            for name in filenames:
                file_path = os.path.join(current_root, name)
                try:
                    newest = max(newest, os.path.getmtime(file_path))
                except OSError:
                    pass
    return newest


def _find_compiled_tauri_binary(tauri_dir):
    exe_name = "pebble.exe" if sys.platform.startswith("win") else "pebble"
    release_path = os.path.join(tauri_dir, "src-tauri", "target", "release", exe_name)
    if not (os.path.isfile(release_path) and os.access(release_path, os.X_OK)):
        return None
    try:
        binary_mtime = os.path.getmtime(release_path)
    except OSError:
        return None
    if binary_mtime < _newest_source_mtime(tauri_dir):
        return None
    return release_path


def launch_tkinter():
    import tkinter as tk
    from ui.main_window import ProcessMiningApp

    root = tk.Tk()
    ProcessMiningApp(root)
    root.mainloop()


def launch_tauri(force_dev=False):
    project_root = _project_root()
    tauri_dir = os.path.join(project_root, "tauri-app")
    if not os.path.isdir(tauri_dir):
        print("Tauri workspace not found; falling back to Tkinter UI.")
        launch_tkinter()
        return

    env = _build_launch_env(project_root)

    if not force_dev:
        binary_path = _find_compiled_tauri_binary(tauri_dir)
        if binary_path is not None:
            try:
                completed = subprocess.run([binary_path], cwd=project_root, env=env, check=False)
                raise SystemExit(completed.returncode)
            except KeyboardInterrupt:
                return

    npm_cmd = shutil.which("npm.cmd" if sys.platform.startswith("win") else "npm", path=env.get("PATH"))
    if npm_cmd is None:
        raise FileNotFoundError(
            "npm was not found on PATH. Install Node.js or run with 'python3 main.py --tk'."
        )

    try:
        completed = subprocess.run([npm_cmd, "run", "dev"], cwd=tauri_dir, env=env, check=False)
        raise SystemExit(completed.returncode)
    except KeyboardInterrupt:
        return


def main(argv=None):
    if getattr(sys, "frozen", False):
        launch_tkinter()
        return

    parser = argparse.ArgumentParser(description="Launch Pebble Process Mining desktop app.")
    parser.add_argument("--tk", action="store_true", help="Launch the classic Tkinter UI instead of Tauri.")
    parser.add_argument("--dev", action="store_true", help="Force launching Tauri via 'npm run dev'.")
    args = parser.parse_args(argv)

    if args.tk:
        launch_tkinter()
    else:
        launch_tauri(force_dev=args.dev)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
