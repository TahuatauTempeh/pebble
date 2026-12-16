# main desktop application controller window
# coordinates polymorphic BasePanel tabs, xes loading, background tasks, and status bar

import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core.log_loader import EventLogLoader
from core.log_overview import LogOverviewCalculator
from ui.case_explorer_panel import CaseExplorerPanel
from ui.discovery_panel import DiscoveryPanel
from ui.overview_panel import OverviewPanel
from ui.query_panel import QueryPanel
from ui.theme import AppTheme
from ui.worker import BackgroundTaskRunner, ProcessTaskRunner


class ProcessMiningApp:
    """main controller class for the general-purpose pm4py desktop application."""

    # constructor
    def __init__(self, root):
        # attributes
        self._root = root
        self._root.title("Process Mining Workbench — PM4Py (General-Purpose XES Analyzer & Discovery)")
        self._root.geometry("1260x820")
        self._root.minsize(1040, 680)

        AppTheme.apply(self._root)

        self._log_loader = EventLogLoader()
        self._overview_calculator = LogOverviewCalculator()
        self._task_runner = BackgroundTaskRunner(self._root)
        self._process_runner = ProcessTaskRunner(self._root)

        self._original_log = None
        self._active_log = None
        self._panels = []
        self._dirty_panels = set()
        self._elapsed_job = None
        self._task_start_time = 0.0

        self._file_badge_var = tk.StringVar(value="Active Log: None")
        self._status_var = tk.StringVar(value="Ready. Open an XES or XES.GZ event log to start.")
        self._elapsed_var = tk.StringVar(value="")

        self._build_layout()
        self._root.protocol("WM_DELETE_WINDOW", self._on_close)

    # getters
    def get_active_log(self):
        return self._active_log

    # methods
    def _build_layout(self):
        self._root.columnconfigure(0, weight=1)
        self._root.rowconfigure(1, weight=1)

        # header bar
        header = tk.Frame(self._root, bg=AppTheme.BG_HEADER, padx=16, pady=10)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)

        title_box = tk.Frame(header, bg=AppTheme.BG_HEADER)
        title_box.grid(row=0, column=0, sticky="w")
        ttk.Label(
            title_box,
            text="Process Mining Workbench",
            style="Title.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            title_box,
            text="General-Purpose XES Analytics, Case Explorer, Process Discovery & Model Evaluation (PM4Py)",
            style="Subtitle.TLabel",
        ).pack(anchor="w")

        ttk.Label(
            header,
            textvariable=self._file_badge_var,
            style="Subtitle.TLabel",
        ).grid(row=0, column=1, sticky="e", padx=(12, 16))

        header_actions = tk.Frame(header, bg=AppTheme.BG_HEADER)
        header_actions.grid(row=0, column=2, sticky="e")

        self._open_btn = ttk.Button(
            header_actions,
            text="Import XES / .GZ...",
            style="HeaderPrimary.TButton",
            command=self._prompt_open_xes,
        )
        self._open_btn.pack(side="left", padx=(0, 8))

        self._restore_btn = ttk.Button(
            header_actions,
            text="Restore Original Log",
            style="HeaderSecondary.TButton",
            command=self._restore_original_log,
            state="disabled",
        )
        self._restore_btn.pack(side="left", padx=(0, 8))

        ttk.Button(
            header_actions,
            text="About / Versions",
            style="HeaderSecondary.TButton",
            command=self._show_about_dialog,
        ).pack(side="left")

        # main tabbed notebook (manages all BasePanel subclasses polymorphically)
        self._notebook = ttk.Notebook(self._root)
        self._notebook.grid(row=1, column=0, sticky="nsew", padx=8, pady=(8, 4))

        self._overview_panel = OverviewPanel(self._notebook, self)
        self._query_panel = QueryPanel(self._notebook, self)
        self._explorer_panel = CaseExplorerPanel(self._notebook, self)
        self._discovery_panel = DiscoveryPanel(self._notebook, self)

        self._panels = [
            self._overview_panel,
            self._query_panel,
            self._explorer_panel,
            self._discovery_panel,
        ]
        for panel in self._panels:
            self._notebook.add(panel, text=panel.get_tab_title())
        self._notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        # bottom status bar + elapsed timer + cancel button + indeterminate progress bar
        status_bar = ttk.Frame(self._root, padding=(12, 6))
        status_bar.grid(row=2, column=0, sticky="ew")
        status_bar.columnconfigure(0, weight=1)

        ttk.Label(status_bar, textvariable=self._status_var).grid(row=0, column=0, sticky="w")
        ttk.Label(status_bar, textvariable=self._elapsed_var).grid(
            row=0, column=1, sticky="e", padx=(8, 8)
        )
        self._cancel_btn = ttk.Button(
            status_bar,
            text="Cancel",
            style="AppSecondary.TButton",
            command=self._cancel_active_process,
            state="disabled",
        )
        self._cancel_btn.grid(row=0, column=2, sticky="e", padx=(0, 8))
        self._progress_bar = ttk.Progressbar(
            status_bar,
            mode="indeterminate",
            length=180,
        )
        self._progress_bar.grid(row=0, column=3, sticky="e")

    def set_status(self, message):
        self._status_var.set(message)

    def set_latest_analysis_result(self, analysis_result):
        """share the most recent analysis output with the Case Explorer tab."""
        self._explorer_panel.set_analysis_context(analysis_result)

    def open_case_in_explorer(self, case_id, analysis_result=None):
        """switch to the Case Explorer tab and load a specific case trace."""
        self._flush_panel_if_dirty(self._explorer_panel)
        self._explorer_panel.inspect_case(case_id, analysis_result=analysis_result)
        self._notebook.select(self._explorer_panel)

    def _on_tab_changed(self, _event):
        if self._active_log is None or not self._dirty_panels:
            return
        selected_idx = self._notebook.index(self._notebook.select())
        if 0 <= selected_idx < len(self._panels):
            self._flush_panel_if_dirty(self._panels[selected_idx])

    def _flush_panel_if_dirty(self, panel):
        if panel in self._dirty_panels and self._active_log is not None:
            self._dirty_panels.discard(panel)
            panel.on_log_loaded(self._active_log)

    def run_background_task(self, task_function, on_success=None, on_error=None):
        """execute a lightweight task in a background thread with busy progress indicator."""
        if self._task_runner.is_busy() or self._process_runner.is_busy():
            self.set_status("Another operation is currently running. Please wait or Cancel.")
            return

        self._begin_busy_ui(allow_cancel=False)

        def handle_error(error):
            self.set_status(f"Error: {error}")
            if on_error is not None:
                on_error(error)
            else:
                messagebox.showerror("Operation Failed", str(error))

        def handle_finally():
            self._end_busy_ui()

        started = self._task_runner.run_task(
            task_function=task_function,
            on_success=on_success,
            on_error=handle_error,
            on_status=self.set_status,
            on_finally=handle_finally,
        )
        if not started:
            self._end_busy_ui()

    def run_process_task(
        self,
        worker_fn,
        args=(),
        on_success=None,
        on_error=None,
        on_cancelled=None,
    ):
        """execute a heavy PM4Py task in a separate spawned process (zero GUI freeze)."""
        if self._task_runner.is_busy() or self._process_runner.is_busy():
            self.set_status("Another operation is currently running. Please wait or Cancel.")
            return

        self._begin_busy_ui(allow_cancel=True)

        def handle_error(error):
            self.set_status(f"Error: {error}")
            if on_error is not None:
                on_error(error)
            else:
                messagebox.showerror("Operation Failed", str(error))

        def handle_cancelled():
            self.set_status("Operation cancelled by user.")
            if on_cancelled is not None:
                on_cancelled()

        def handle_finally():
            self._end_busy_ui()

        started = self._process_runner.run_task(
            worker_fn=worker_fn,
            args=args,
            on_success=on_success,
            on_error=handle_error,
            on_status=self.set_status,
            on_cancelled=handle_cancelled,
            on_finally=handle_finally,
        )
        if not started:
            self._end_busy_ui()

    def _begin_busy_ui(self, allow_cancel=False):
        self._progress_bar.start(12)
        self._open_btn.configure(state="disabled")
        self._restore_btn.configure(state="disabled")
        self._cancel_btn.configure(state="normal" if allow_cancel else "disabled")
        self._task_start_time = time.perf_counter()
        self._elapsed_var.set("Elapsed: 0s")
        self._tick_elapsed_timer()

    def _end_busy_ui(self):
        if self._elapsed_job is not None:
            try:
                self._root.after_cancel(self._elapsed_job)
            except Exception:
                pass
            self._elapsed_job = None
        self._elapsed_var.set("")
        self._progress_bar.stop()
        self._open_btn.configure(state="normal")
        self._cancel_btn.configure(state="disabled")
        self._sync_restore_button()

    def _tick_elapsed_timer(self):
        if self._task_runner.is_busy() or self._process_runner.is_busy():
            seconds = int(time.perf_counter() - self._task_start_time)
            self._elapsed_var.set(f"Elapsed: {seconds}s")
            self._elapsed_job = self._root.after(1000, self._tick_elapsed_timer)
        else:
            self._elapsed_job = None

    def _cancel_active_process(self):
        if self._process_runner.is_busy():
            self._process_runner.cancel()

    def _on_close(self):
        if self._process_runner.is_busy():
            self._process_runner.cancel()
        self._root.destroy()

    def _sync_restore_button(self):
        can_restore = (
            self._original_log is not None
            and self._active_log is not None
            and self._active_log is not self._original_log
        )
        self._restore_btn.configure(state="normal" if can_restore else "disabled")

    def _precompute_overview_cache(self, event_log):
        overview_payload = (
            self._overview_calculator.build_summary(event_log),
            self._overview_calculator.build_activity_frequency_table(event_log),
            self._overview_calculator.build_attribute_info_table(event_log),
            self._overview_calculator.build_variants_table(event_log),
        )
        event_log.set_cached_overview(overview_payload)

    def _apply_active_log(self, event_log, is_sublog=False):
        self._active_log = event_log
        prefix = "Active Sublog" if is_sublog else "Active Log"
        self._file_badge_var.set(
            f"{prefix}: {event_log.get_file_name()} "
            f"({event_log.get_total_cases():,} cases, "
            f"{event_log.get_total_events():,} events, "
            f"{event_log.get_unique_variant_count():,} variants)"
        )
        self._dirty_panels = set(self._panels)
        current_idx = self._notebook.index(self._notebook.select())
        if 0 <= current_idx < len(self._panels):
            self._flush_panel_if_dirty(self._panels[current_idx])
        self._sync_restore_button()

    def activate_sublog(self, sublog_data):
        """promote a filtered EventLogData sublog to be the active working log."""
        if sublog_data is None:
            return

        def task(report):
            report("Preparing sublog overview and variant summary...")
            if sublog_data.get_cached_overview() is None:
                self._precompute_overview_cache(sublog_data)
            return sublog_data

        def on_ready(prepared_sublog):
            self._apply_active_log(prepared_sublog, is_sublog=True)
            self.set_status(
                f"Sublog active: '{prepared_sublog.get_file_name()}' "
                f"({prepared_sublog.get_total_cases():,} cases, "
                f"{prepared_sublog.get_unique_variant_count():,} variants)."
            )

        self.run_background_task(task_function=task, on_success=on_ready)

    def _restore_original_log(self):
        if self._original_log is None:
            return
        self._apply_active_log(self._original_log, is_sublog=False)
        self.set_status(
            f"Restored original log '{self._original_log.get_file_name()}' "
            f"({self._original_log.get_total_cases():,} cases)."
        )

    def _prompt_open_xes(self):
        file_path = filedialog.askopenfilename(
            title="Select an Event Log File (.xes or .xes.gz)",
            filetypes=[
                ("XES / GZ Event Logs", ("*.xes", "*.gz")),
                ("All Files", "*.*"),
            ],
        )
        if not file_path:
            return

        def task(report):
            event_log = self._log_loader.load_from_file(file_path, status_callback=report)
            report("Precomputing overview statistics, variants, and attributes...")
            self._precompute_overview_cache(event_log)
            return event_log

        def on_loaded(event_log):
            self._original_log = event_log
            self._apply_active_log(event_log, is_sublog=False)
            self.set_status(
                f"Successfully loaded '{event_log.get_file_name()}' "
                f"({event_log.get_total_cases():,} cases, "
                f"{event_log.get_total_events():,} events, "
                f"{event_log.get_unique_variant_count():,} variants)."
            )

        self.run_background_task(task_function=task, on_success=on_loaded)

    def _show_about_dialog(self):
        env_info = self._overview_calculator.get_environment_info()
        about_message = (
            "Process Mining Workbench (PM4Py)\n"
            "General-Purpose Desktop Application — Stage 1 & Stage 2\n\n"
            "Environment Versions (Reproducibility):\n"
            f"- Python: {env_info['python_version']}\n"
            f"- PM4Py: {env_info['pm4py_version']}\n"
            f"- Pandas: {env_info['pandas_version']}\n"
            f"- Matplotlib: {env_info['matplotlib_version']}\n"
            f"- Platform: {env_info['platform']}\n\n"
            "Capabilities:\n"
            "- XES / XES.GZ import, validation, and trace sorting\n"
            "- General-purpose case query builder, variants, date/duration filters & Ch. 11 presets\n"
            "- Sublog chaining and .xes / .xes.gz export\n"
            "- Case Explorer with full ordered traces and CSV export\n"
            "- Process Discovery (Alpha Miner, Heuristics Miner & Inductive Miner)\n"
            "- Petri net visualization (zoom/fit + PNG/SVG export)\n"
            "- Soundness check, 4 quality dimensions & multi-miner comparison table"
        )
        messagebox.showinfo("About Process Mining Workbench", about_message)
