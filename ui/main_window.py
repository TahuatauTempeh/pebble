# main desktop application controller window for Pebble
# coordinates Disco-inspired workspace views, xes loading, live themes, and background tasks

import os
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from core.filter_stack import FilterStack
from core.log_loader import EventLogLoader
from core.log_overview import LogOverviewCalculator
from ui.case_explorer_panel import CaseExplorerPanel
from ui.column_mapping_dialog import ColumnMappingDialog
from ui.discovery_panel import DiscoveryPanel
from ui.filter_stack_dialog import FilterStackDialog
from ui.help_dialog import HelpDialog
from ui.overview_panel import OverviewPanel
from ui.process_map_panel import ProcessMapPanel
from ui.query_panel import QueryPanel
from ui.segmented_nav import SegmentedPillNav
from ui.theme import AppTheme
from ui.tour_overlay import CoachMarkOverlay
from ui.worker import BackgroundTaskRunner, ProcessTaskRunner


class ProcessMiningApp:
    """main controller class for the Pebble process mining desktop application."""

    _NAV_LABELS = ("Overview", "Map", "Filter & Query", "Cases", "Discovery")

    # constructor
    def __init__(self, root):
        # attributes
        self._root = root
        self._root.title("Pebble — Process Mining")
        self._root.geometry("1320x840")
        self._root.minsize(1080, 680)

        AppTheme.apply(self._root, AppTheme.DEFAULT_THEME)

        self._log_loader = EventLogLoader()
        self._overview_calculator = LogOverviewCalculator()
        self._task_runner = BackgroundTaskRunner(self._root)
        self._process_runner = ProcessTaskRunner(self._root)

        self._original_log = None
        self._active_log = None
        self._filter_stack = FilterStack()
        self._panels = []
        self._segmented_nav = None
        self._active_panel_index = 0
        self._dirty_panels = set()
        self._elapsed_job = None
        self._busy_ui_active = False
        self._task_start_time = 0.0
        self._brand_logo_photo = None
        self._tour_overlay = CoachMarkOverlay(self._root)
        self._help_dialog = None

        self._file_badge_var = tk.StringVar(value="No log loaded")
        self._stack_btn_var = tk.StringVar(value="Filter Stack (0)...")
        self._status_var = tk.StringVar(value="Ready. Import an XES or XES.GZ event log to start.")
        self._elapsed_var = tk.StringVar(value="")
        self._theme_var = tk.StringVar(value=AppTheme.get_current_theme_name())

        self._build_layout()
        self._root.protocol("WM_DELETE_WINDOW", self._on_close)

    # getters
    def get_active_log(self):
        return self._active_log

    def get_filter_stack(self):
        return self._filter_stack

    # methods
    def _build_layout(self):
        palette = AppTheme.get_palette()
        self._root.columnconfigure(0, weight=1)
        self._root.rowconfigure(4, weight=1)

        # top bar: soft Disco-inspired unified header + navigation + theme selector
        self._header_bar = tk.Frame(self._root, bg=palette["BG_HEADER"], padx=8, pady=10)
        self._header_bar.grid(row=0, column=0, sticky="ew")
        self._header_bar.columnconfigure(1, weight=1)

        # left cluster: brand + import/restore
        self._header_left = tk.Frame(self._header_bar, bg=palette["BG_HEADER"])
        self._header_left.grid(row=0, column=0, sticky="w")

        self._brand_label = ttk.Label(
            self._header_left,
            text="Pebble",
            style="Title.TLabel",
            compound="image",
        )
        self._refresh_brand_logo(palette)
        self._brand_label.pack(side="left", padx=(0, 8))

        self._open_btn = ttk.Button(
            self._header_left,
            text="Import XES...",
            style="HeaderPrimary.TButton",
            command=self._prompt_open_xes,
        )
        self._open_btn.pack(side="left", padx=(0, 4))

        self._restore_btn = ttk.Button(
            self._header_left,
            text="Restore",
            style="HeaderSecondary.TButton",
            command=self._restore_original_log,
            state="disabled",
        )
        self._restore_btn.pack(side="left")

        # center cluster: clean Disco-style view switchers
        self._nav_container = tk.Frame(self._header_bar, bg=palette["BG_HEADER"])
        self._nav_container.grid(row=0, column=1, padx=4)

        # right cluster: theme switcher + ?, Help, About
        self._header_right = tk.Frame(self._header_bar, bg=palette["BG_HEADER"])
        self._header_right.grid(row=0, column=2, sticky="e")

        self._theme_combo = ttk.Combobox(
            self._header_right,
            textvariable=self._theme_var,
            values=AppTheme.get_theme_names(),
            state="readonly",
            width=11,
        )
        self._theme_combo.pack(side="left", padx=(0, 4))
        self._theme_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_theme_changed())

        self._hints_btn = ttk.Button(
            self._header_right,
            text="?",
            style="HeaderSecondary.TButton",
            command=self._toggle_page_hints,
            width=2,
        )
        self._hints_btn.pack(side="left", padx=(0, 4))

        self._help_btn = ttk.Button(
            self._header_right,
            text="Help",
            style="HeaderSecondary.TButton",
            command=self._show_help_dialog,
            width=5,
        )
        self._help_btn.pack(side="left", padx=(0, 4))

        ttk.Button(
            self._header_right,
            text="About",
            style="HeaderSecondary.TButton",
            command=self._show_about_dialog,
            width=5,
        ).pack(side="left")

        # subtle hairline border below header
        self._header_divider = tk.Frame(self._root, height=1, bg=palette["BORDER"])
        self._header_divider.grid(row=1, column=0, sticky="ew")

        # slim sub-header bar for active dataset badge + filter stack & column mapping triggers
        self._dataset_bar = tk.Frame(self._root, bg=palette["BG_SUBTLE"], padx=16, pady=4)
        self._dataset_bar.grid(row=2, column=0, sticky="ew")
        self._dataset_bar.columnconfigure(0, weight=1)
        self._dataset_label = tk.Label(
            self._dataset_bar,
            textvariable=self._file_badge_var,
            bg=palette["BG_SUBTLE"],
            fg=palette["TEXT_SECONDARY"],
            font=(AppTheme.FONT_FAMILY, 9),
            anchor="w",
        )
        self._dataset_label.grid(row=0, column=0, sticky="ew")

        self._stack_btn = ttk.Button(
            self._dataset_bar,
            textvariable=self._stack_btn_var,
            style="AppSecondary.TButton",
            command=self.open_filter_stack_dialog,
            state="disabled",
        )
        self._stack_btn.grid(row=0, column=1, sticky="e", padx=(8, 6))

        self._mapping_btn = ttk.Button(
            self._dataset_bar,
            text="Column Map...",
            style="AppSecondary.TButton",
            command=self.open_column_mapping_dialog,
            state="disabled",
        )
        self._mapping_btn.grid(row=0, column=2, sticky="e")

        self._dataset_divider = tk.Frame(self._root, height=1, bg=palette["BORDER"])
        self._dataset_divider.grid(row=3, column=0, sticky="ew")

        # main workspace container holding all polymorphic BasePanel views
        self._content_frame = ttk.Frame(self._root)
        self._content_frame.grid(row=4, column=0, sticky="nsew")
        self._content_frame.columnconfigure(0, weight=1)
        self._content_frame.rowconfigure(0, weight=1)

        self._overview_panel = OverviewPanel(self._content_frame, self)
        self._map_panel = ProcessMapPanel(self._content_frame, self)
        self._query_panel = QueryPanel(self._content_frame, self)
        self._explorer_panel = CaseExplorerPanel(self._content_frame, self)
        self._discovery_panel = DiscoveryPanel(self._content_frame, self)

        self._panels = [
            self._overview_panel,
            self._map_panel,
            self._query_panel,
            self._explorer_panel,
            self._discovery_panel,
        ]
        for panel in self._panels:
            panel.grid(row=0, column=0, sticky="nsew")
            panel.grid_remove()

        self._segmented_nav = SegmentedPillNav(
            self._nav_container,
            labels=self._NAV_LABELS,
            on_select=self.select_panel,
            segment_width=86,
        )
        self._segmented_nav.pack()

        self._root.bind_class(
            "TCombobox",
            "<<ComboboxSelected>>",
            self._on_combobox_selected_clear_highlight,
            add="+",
        )

        self.select_panel(0)

        # subtle hairline border above status bar
        self._status_divider = tk.Frame(self._root, height=1, bg=palette["BORDER"])
        self._status_divider.grid(row=5, column=0, sticky="ew")

        # bottom status bar + elapsed timer + cancel button + progress bar
        status_bar = ttk.Frame(self._root, padding=(14, 7))
        status_bar.grid(row=6, column=0, sticky="ew")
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
            length=170,
        )
        self._progress_bar.grid(row=0, column=3, sticky="e")

    def select_panel(self, panel_or_index):
        """switch the active workspace view cleanly and unmap hidden views for higher FPS."""
        if isinstance(panel_or_index, int):
            target_idx = panel_or_index
        else:
            target_idx = self._panels.index(panel_or_index)

        if not (0 <= target_idx < len(self._panels)):
            return

        self._tour_overlay.hide()
        self._active_panel_index = target_idx
        target_panel = self._panels[target_idx]
        for panel in self._panels:
            if panel is not target_panel:
                panel.grid_remove()
        target_panel.grid(row=0, column=0, sticky="nsew")
        self._flush_panel_if_dirty(target_panel)
        self._refresh_nav_styles()

    def _toggle_page_hints(self):
        """show or hide floating callout bubbles pointing to controls on the active view."""
        if self._tour_overlay.is_visible():
            self._tour_overlay.hide()
            return

        hints = [
            (
                self._open_btn,
                "Import Event Log",
                "Open any .xes or .xes.gz log file to analyze in Pebble.",
                "bottom",
            ),
            (
                self._theme_combo,
                "Switch Theme",
                "Pick from 11 themes: light, soft night-eye, or high-contrast styles.",
                "bottom",
            ),
        ]
        if 0 <= self._active_panel_index < len(self._panels):
            hints.extend(self._panels[self._active_panel_index].get_callout_hints())

        self._tour_overlay.show(hints)

    def _show_help_dialog(self):
        """open (or focus) the multi-topic Help & User Guide tutorial window."""
        if self._help_dialog is not None:
            try:
                if self._help_dialog.winfo_exists():
                    self._help_dialog.lift()
                    self._help_dialog.focus_set()
                    return
            except tk.TclError:
                pass
        self._help_dialog = HelpDialog(self._root)

    def _refresh_nav_styles(self):
        if self._segmented_nav is not None:
            self._segmented_nav.set_active(
                self._active_panel_index,
                animate=True,
            )

    def _on_combobox_selected_clear_highlight(self, event):
        """clear default Tk combobox selection highlight right after choosing an item."""
        widget = getattr(event, "widget", None)
        if widget is None:
            return

        def _clear():
            try:
                if not widget.winfo_exists():
                    return
                widget.selection_clear()
                widget.icursor("end")
                if str(widget.cget("state")) == "readonly":
                    self._root.focus_set()
            except tk.TclError:
                pass

        _clear()
        try:
            widget.after_idle(_clear)
        except tk.TclError:
            pass

    def _on_theme_changed(self):
        """apply a newly selected visual theme across every panel in real time."""
        self._theme_combo.selection_clear()
        self._root.focus_set()
        self.apply_theme(self._theme_var.get())

    def apply_theme(self, theme_name):
        """programmatically switch the active application theme."""
        self._tour_overlay.hide()
        AppTheme.apply(self._root, theme_name)
        self._theme_var.set(AppTheme.get_current_theme_name())
        palette = AppTheme.get_palette()

        for frame in (
            self._header_bar,
            self._header_left,
            self._nav_container,
            self._header_right,
        ):
            frame.configure(bg=palette["BG_HEADER"])

        for divider in (self._header_divider, self._dataset_divider, self._status_divider):
            divider.configure(bg=palette["BORDER"])

        self._dataset_bar.configure(bg=palette["BG_SUBTLE"])
        self._dataset_label.configure(
            bg=palette["BG_SUBTLE"],
            fg=palette["TEXT_SECONDARY"],
        )

        self._refresh_brand_logo(palette)
        if self._segmented_nav is not None:
            self._segmented_nav.apply_theme(palette)
        for panel in self._panels:
            panel.apply_theme(palette)
        self.set_status(f"Switched theme to '{AppTheme.get_current_theme_name()}'.")

    def _refresh_brand_logo(self, palette):
        """load assets/pebble_logo.png, tint it to HEADER_TEXT, and display it in the header."""
        source_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        bundle_root = getattr(sys, "_MEIPASS", source_root)
        logo_path = os.path.join(bundle_root, "assets", "pebble_logo.png")
        if not os.path.exists(logo_path):
            logo_path = os.path.join(source_root, "assets", "pebble_logo.png")
        if not os.path.exists(logo_path):
            self._brand_logo_photo = None
            self._brand_label.configure(image="", compound="none")
            return

        try:
            rgba = Image.open(logo_path).convert("RGBA")
            target_height = 30
            target_width = max(1, int(round(rgba.width * (target_height / rgba.height))))
            resized = rgba.resize((target_width, target_height), Image.Resampling.LANCZOS)
            alpha = resized.getchannel("A")

            hex_color = palette["HEADER_TEXT"].lstrip("#")
            rgb = tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
            tinted = Image.new("RGBA", resized.size, rgb + (0,))
            tinted.putalpha(alpha)

            self._brand_logo_photo = ImageTk.PhotoImage(tinted, master=self._root)
            self._brand_label.configure(image=self._brand_logo_photo, compound="image")
        except Exception:
            self._brand_logo_photo = None
            self._brand_label.configure(image="", compound="none")

    def set_status(self, message):
        self._status_var.set(message)

    def set_latest_analysis_result(self, analysis_result):
        """share the most recent analysis output with the Case Explorer view."""
        self._explorer_panel.set_analysis_context(analysis_result)

    def open_case_in_explorer(self, case_id, analysis_result=None):
        """switch to the Cases view and load a specific case trace."""
        self._flush_panel_if_dirty(self._explorer_panel)
        self._explorer_panel.inspect_case(case_id, analysis_result=analysis_result)
        self.select_panel(self._explorer_panel)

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
        if self._elapsed_job is not None:
            try:
                self._root.after_cancel(self._elapsed_job)
            except Exception:
                pass
            self._elapsed_job = None

        self._busy_ui_active = True
        self._progress_bar.start(12)
        self._open_btn.configure(state="disabled")
        self._restore_btn.configure(state="disabled")
        self._stack_btn.configure(state="disabled")
        self._mapping_btn.configure(state="disabled")
        self._cancel_btn.configure(state="normal" if allow_cancel else "disabled")
        self._task_start_time = time.perf_counter()
        self._elapsed_var.set("Elapsed: 0s")
        self._elapsed_job = self._root.after(250, self._tick_elapsed_timer)

    def _end_busy_ui(self):
        self._busy_ui_active = False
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
        if self._busy_ui_active:
            seconds = int(time.perf_counter() - self._task_start_time)
            if seconds >= 60:
                mins, secs = divmod(seconds, 60)
                self._elapsed_var.set(f"Elapsed: {mins}m {secs:02d}s")
            else:
                self._elapsed_var.set(f"Elapsed: {seconds}s")
            self._elapsed_job = self._root.after(250, self._tick_elapsed_timer)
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
        has_log = self._original_log is not None
        self._stack_btn.configure(state="normal" if has_log else "disabled")
        self._mapping_btn.configure(state="normal" if has_log else "disabled")
        self._stack_btn_var.set(f"Filter Stack ({self._filter_stack.get_step_count()})...")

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
        if is_sublog and self._original_log is not None:
            total_orig = self._original_log.get_total_cases()
            pct = (event_log.get_total_cases() / total_orig * 100.0) if total_orig > 0 else 0.0
            self._file_badge_var.set(
                f"Sublog: {event_log.get_file_name()} "
                f"({event_log.get_total_cases():,} of {total_orig:,} cases, {pct:.2f}% · "
                f"{event_log.get_total_events():,} events)"
            )
        else:
            self._file_badge_var.set(
                f"Log: {event_log.get_file_name()} "
                f"({event_log.get_total_cases():,} cases, "
                f"{event_log.get_total_events():,} events)"
            )
        self._dirty_panels = set(self._panels)
        if 0 <= self._active_panel_index < len(self._panels):
            self._flush_panel_if_dirty(self._panels[self._active_panel_index])
        self._sync_restore_button()

    def activate_sublog(self, sublog_data, filter_step=None):
        """promote a filtered EventLogData sublog to be the active working log."""
        if sublog_data is None:
            return

        if filter_step is not None:
            self._filter_stack.add_step(filter_step)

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

    def add_filter_step_and_apply(self, filter_step):
        """append a FilterStep to the pipeline stack and replay from the original log."""
        if self._original_log is None:
            messagebox.showwarning("No Dataset", "Please open an XES event log first.")
            return
        self._filter_stack.add_step(filter_step)
        self.apply_filter_stack()

    def apply_filter_stack(self, new_stack=None):
        """apply the active FilterStack sequentially onto the original loaded log."""
        if new_stack is not None:
            self._filter_stack = new_stack.clone()

        if self._original_log is None:
            return
        if self._filter_stack.is_empty():
            self._restore_original_log()
            return

        original = self._original_log
        stack_copy = self._filter_stack.clone()

        def task(report):
            filtered_log, summaries = stack_copy.apply_to_log(original, status_callback=report)
            report("Precomputing filtered overview and variants...")
            if filtered_log.get_cached_overview() is None:
                self._precompute_overview_cache(filtered_log)
            return filtered_log, summaries

        def on_applied(payload):
            filtered_log, summaries = payload
            self._apply_active_log(filtered_log, is_sublog=True)
            self.set_status(
                f"Applied {len(summaries)} filter step(s): "
                f"{filtered_log.get_total_cases():,} cases, {filtered_log.get_total_events():,} events remain."
            )

        self.run_background_task(task_function=task, on_success=on_applied)

    def open_filter_stack_dialog(self):
        if self._original_log is None:
            messagebox.showinfo("No Dataset", "Open an XES event log first.")
            return
        FilterStackDialog(
            self._root,
            filter_stack=self._filter_stack,
            on_apply_callback=self.apply_filter_stack,
        )

    def open_column_mapping_dialog(self):
        if self._original_log is None:
            messagebox.showinfo("No Dataset", "Open an XES event log first.")
            return
        ColumnMappingDialog(
            self._root,
            event_log=self._original_log,
            on_apply_callback=self._apply_column_mapping,
        )

    def _apply_column_mapping(self, mapping_payload):
        if self._original_log is None:
            return
        source_log = self._original_log

        def task(report):
            report("Re-mapping columns and rebuilding trace caches...")
            remapped = self._log_loader.remap_log(
                event_log=source_log,
                case_column=mapping_payload["case_column"],
                activity_column=mapping_payload["activity_column"],
                timestamp_column=mapping_payload["timestamp_column"],
                lifecycle_column=mapping_payload["lifecycle_column"],
                resource_column=mapping_payload["resource_column"],
                status_callback=report,
            )
            self._precompute_overview_cache(remapped)
            return remapped

        def on_mapped(remapped):
            self._filter_stack.clear()
            self._original_log = remapped
            self._apply_active_log(remapped, is_sublog=False)
            self.set_status(
                f"Applied column mapping (case={remapped.get_case_column()}, "
                f"activity={remapped.get_activity_column()}, "
                f"resource={remapped.get_resource_column() or 'none'})."
            )

        self.run_background_task(task_function=task, on_success=on_mapped)

    def _restore_original_log(self):
        if self._original_log is None:
            return
        self._filter_stack.clear()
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
            self._filter_stack.clear()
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
            "Pebble — Process Mining Desktop Workbench (PM4Py)\n"
            f"Active Theme: {AppTheme.get_current_theme_name()}\n\n"
            "Environment Versions (Reproducibility):\n"
            f"- Python: {env_info['python_version']}\n"
            f"- PM4Py: {env_info['pm4py_version']}\n"
            f"- Pandas: {env_info['pandas_version']}\n"
            f"- Matplotlib: {env_info['matplotlib_version']}\n"
            f"- Platform: {env_info['platform']}\n\n"
            "Capabilities:\n"
            "- XES / XES.GZ import with timezone preservation, custom column mapping & trace sorting\n"
            "- Global, Activity, Resource, Variant & Attribute Value distributions\n"
            "- Interactive Directly-Follows Process Map (DFG) with frequency & performance sliders\n"
            "- Composable Filter Stack (.json save/load) & .xes/.xes.gz sublog export\n"
            "- Variant-to-Case drilldown with full ordered traces and evidence highlighting\n"
            "- Process Discovery (Alpha, Heuristics & Inductive Miners) with side-by-side comparison\n"
            "- Interactive Petri net viewer + PNG, SVG, PNML, CSV & Run Summary JSON exports"
        )
        messagebox.showinfo("About Pebble", about_message)
