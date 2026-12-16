# process discovery and model quality evaluation panel (F09-F12)
# supports Alpha Miner and Inductive Miner on any loaded xes log,
# interactive zoom/fit petri net visualization, png/svg export, soundness, and 4 quality metrics

import os
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from core.discovery.alpha_miner import AlphaProcessMiner
from core.discovery.discovery_worker import (
    run_compare_all_job,
    run_discovery_job,
    run_evaluation_job,
    run_render_job,
)
from core.discovery.heuristics_miner import HeuristicsProcessMiner
from core.discovery.inductive_miner import InductiveProcessMiner
from core.discovery.model_evaluator import PetriNetEvaluator
from core.discovery.petri_net_renderer import PetriNetRendererFactory
from core.exporter import (
    DiscoveryMetricsCsvExporter,
    PnmlModelExporter,
    RunSummaryJsonExporter,
)
from core.log_overview import LogOverviewCalculator
from ui.base_panel import BasePanel
from ui.theme import AppTheme


class DiscoveryPanel(BasePanel):
    """gui tab for process discovery, petri net visualization, soundness, and quality metrics."""

    # constructor
    def __init__(self, parent, app_controller):
        # attributes
        self._evaluator = PetriNetEvaluator()
        self._metrics_exporter = DiscoveryMetricsCsvExporter()
        self._pnml_exporter = PnmlModelExporter()
        self._json_exporter = RunSummaryJsonExporter()
        self._overview_calculator = LogOverviewCalculator()

        self._current_discovery = None
        self._evaluated_log = None
        self._comparison_results = []
        self._comparison_payloads = []
        self._pil_image = None
        self._tk_photo = None
        self._zoom_level = 1.0
        self._temp_image_path = None
        self._drag_start = None
        self._zoom_redraw_job = None
        self._hq_redraw_job = None
        self._pending_zoom_anchor = None

        # controls variables
        self._algorithm_var = tk.StringVar(value="Alpha Miner")
        self._param_label_var = tk.StringVar(value="Parameter (N/A):")
        self._noise_threshold_var = tk.StringVar(value="0.0")
        self._scope_var = tk.StringVar(value="Full Event Log")
        self._subset_size_var = tk.StringVar(value="200")
        self._timeout_var = tk.StringVar(value="20")
        self._fast_eval_var = tk.BooleanVar(value=True)
        self._renderer_var = tk.StringVar(value="Auto")
        self._layout_dir_var = tk.StringVar(value="Left-to-Right (LR)")

        # metadata and metric variables
        self._meta_var = tk.StringVar(
            value="Load an XES event log, pick Alpha / Heuristics / Inductive Miner, and click 'Run Discovery'."
        )
        self._soundness_var = tk.StringVar(value="-")
        self._fitness_var = tk.StringVar(value="-")
        self._precision_var = tk.StringVar(value="-")
        self._generalization_var = tk.StringVar(value="-")
        self._simplicity_var = tk.StringVar(value="-")
        self._zoom_label_var = tk.StringVar(value="100%")

        super().__init__(parent, app_controller)

    # getters
    def get_tab_title(self):
        return "Discovery"

    # methods
    def _build_ui(self):
        palette = AppTheme.get_palette()
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        # row 0: controls bar
        control_card = ttk.Labelframe(
            self,
            text="Process Discovery & Evaluation Controls",
            style="Card.TLabelframe",
            padding=(14, 10),
        )
        control_card.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 8))

        top_controls = ttk.Frame(control_card, style="Card.TFrame")
        top_controls.pack(fill="x", pady=(0, 6))

        ttk.Label(top_controls, text="Algorithm:", style="CardText.TLabel").pack(side="left", padx=(0, 6))
        self._algo_combo = ttk.Combobox(
            top_controls,
            textvariable=self._algorithm_var,
            values=["Alpha Miner", "Heuristics Miner", "Inductive Miner"],
            state="readonly",
            width=18,
        )
        self._algo_combo.pack(side="left", padx=(0, 12))
        self._algo_combo.bind("<<ComboboxSelected>>", lambda _e: self._sync_control_states())

        ttk.Label(top_controls, textvariable=self._param_label_var, style="CardText.TLabel").pack(
            side="left", padx=(0, 6)
        )
        self._noise_entry = ttk.Entry(
            top_controls,
            textvariable=self._noise_threshold_var,
            width=8,
        )
        self._noise_entry.pack(side="left", padx=(0, 14))

        ttk.Label(top_controls, text="Log Scope:", style="CardText.TLabel").pack(side="left", padx=(0, 6))
        self._scope_combo = ttk.Combobox(
            top_controls,
            textvariable=self._scope_var,
            values=["Full Event Log", "Case Subset (First N)"],
            state="readonly",
            width=20,
        )
        self._scope_combo.pack(side="left", padx=(0, 6))
        self._scope_combo.bind("<<ComboboxSelected>>", lambda _e: self._sync_control_states())

        self._subset_entry = ttk.Entry(
            top_controls,
            textvariable=self._subset_size_var,
            width=8,
        )
        self._subset_entry.pack(side="left", padx=(0, 14))

        ttk.Label(top_controls, text="Renderer:", style="CardText.TLabel").pack(side="left", padx=(0, 6))
        ttk.Combobox(
            top_controls,
            textvariable=self._renderer_var,
            values=["Auto", "PM4Py Graphviz", "Built-in Layered"],
            state="readonly",
            width=16,
        ).pack(side="left", padx=(0, 10))

        ttk.Label(top_controls, text="Layout:", style="CardText.TLabel").pack(side="left", padx=(0, 6))
        layout_combo = ttk.Combobox(
            top_controls,
            textvariable=self._layout_dir_var,
            values=["Left-to-Right (LR)", "Top-to-Bottom (TB)"],
            state="readonly",
            width=18,
        )
        layout_combo.pack(side="left", padx=(0, 12))
        layout_combo.bind("<<ComboboxSelected>>", lambda _e: self._rerender_current_model())

        ttk.Label(top_controls, text="Timeout (s):", style="CardText.TLabel").pack(side="left", padx=(0, 4))
        ttk.Entry(
            top_controls,
            textvariable=self._timeout_var,
            width=6,
        ).pack(side="left")

        btn_bar = ttk.Frame(control_card, style="Card.TFrame")
        btn_bar.pack(fill="x")

        self._discover_btn = ttk.Button(
            btn_bar,
            text="1. Run Discovery",
            style="Primary.TButton",
            command=self._run_discovery,
        )
        self._discover_btn.pack(side="left", padx=(0, 8))
        self._eval_btn = ttk.Button(
            btn_bar,
            text="2. Evaluate Soundness & Quality",
            style="Primary.TButton",
            command=self._run_evaluation,
        )
        self._eval_btn.pack(side="left", padx=(0, 8))
        self._compare_btn = ttk.Button(
            btn_bar,
            text="Compare All 3 Miners",
            style="Primary.TButton",
            command=self._run_compare_all_miners,
        )
        self._compare_btn.pack(side="left", padx=(0, 14))
        self._export_menu = tk.Menu(self, tearoff=0)
        self._export_menu.add_command(
            label="Export PNG...",
            command=lambda: self._export_diagram("png"),
        )
        self._export_menu.add_command(
            label="Export SVG...",
            command=lambda: self._export_diagram("svg"),
        )
        self._export_menu.add_command(
            label="Export PNML...",
            command=self._export_pnml,
        )
        self._export_menu.add_separator()
        self._export_menu.add_command(
            label="Export Metrics CSV...",
            command=self._export_metrics_csv,
        )
        self._export_menu.add_command(
            label="Export Run Summary JSON...",
            command=self._export_run_summary_json,
        )
        self._export_btn = ttk.Button(
            btn_bar,
            text="Export ▾",
            style="Secondary.TButton",
            command=self._open_export_menu,
        )
        self._export_btn.pack(side="left", padx=(0, 12))
        self._fast_eval_check = ttk.Checkbutton(
            btn_bar,
            text="Fast Eval (cooler)",
            variable=self._fast_eval_var,
        )
        self._fast_eval_check.pack(side="left", padx=(0, 8))
        ttk.Button(
            btn_bar,
            text="Clear Model",
            style="Secondary.TButton",
            command=self.reset_view,
        ).pack(side="right")

        # row 1: model metadata strip
        meta_frame = ttk.Frame(self, style="KpiCard.TFrame", padding=(14, 10))
        meta_frame.configure(borderwidth=1, relief="solid")
        meta_frame.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 8))
        ttk.Label(
            meta_frame,
            textvariable=self._meta_var,
            style="CardText.TLabel",
            justify="left",
            wraplength=1120,
        ).pack(anchor="w")

        # row 2: main split area (left: soundness + 4 quality metrics, right: petri net viewer)
        paned = ttk.Panedwindow(self, orient="horizontal")
        paned.grid(row=2, column=0, sticky="nsew", padx=14, pady=(0, 12))

        # left panel: evaluation metrics
        eval_panel = ttk.Frame(paned)
        eval_panel.columnconfigure(0, weight=1)
        eval_panel.rowconfigure(2, weight=1)

        soundness_card = ttk.Labelframe(
            eval_panel,
            text="Correctness — Soundness (pm4py.check_soundness)",
            style="Card.TLabelframe",
            padding=(10, 8),
        )
        soundness_card.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self._soundness_label = ttk.Label(
            soundness_card,
            textvariable=self._soundness_var,
            style="KpiValue.TLabel",
        )
        self._soundness_label.pack(anchor="w")

        quality_card = ttk.Labelframe(
            eval_panel,
            text="Four Model Quality Dimensions (PM4Py Defaults)",
            style="Card.TLabelframe",
            padding=(10, 8),
        )
        quality_card.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        quality_card.columnconfigure(1, weight=1)

        metric_rows = [
            ("Fitness (log_fitness):", self._fitness_var),
            ("Precision (TBR):", self._precision_var),
            ("Generalization (TBR):", self._generalization_var),
            ("Simplicity (Arc Degree):", self._simplicity_var),
        ]
        for row_idx, (label_text, variable) in enumerate(metric_rows):
            ttk.Label(
                quality_card,
                text=label_text,
                style="CardTitle.TLabel",
            ).grid(row=row_idx, column=0, sticky="w", pady=4, padx=(0, 8))
            ttk.Label(
                quality_card,
                textvariable=variable,
                style="CardText.TLabel",
                wraplength=220,
            ).grid(row=row_idx, column=1, sticky="w", pady=4)

        diag_card = ttk.Labelframe(
            eval_panel,
            text="Soundness Diagnostics & Evaluation Notes",
            style="Card.TLabelframe",
            padding=8,
        )
        diag_card.grid(row=2, column=0, sticky="nsew")
        diag_card.rowconfigure(0, weight=1)
        diag_card.columnconfigure(0, weight=1)

        self._diagnostics_text = tk.Text(
            diag_card,
            width=34,
            wrap="word",
            font=("Menlo", 9),
            bg=palette["BG_SUBTLE"],
            fg=palette["TEXT_PRIMARY"],
            relief="flat",
        )
        self._diagnostics_text.grid(row=0, column=0, sticky="nsew")
        self._diagnostics_text.configure(state="disabled")

        # right panel: notebook with Petri Net Visualization and Miner Comparison Table
        self._right_tabs = ttk.Notebook(paned)

        viewer_card = ttk.Frame(self._right_tabs, padding=8)
        viewer_card.rowconfigure(1, weight=1)
        viewer_card.columnconfigure(0, weight=1)

        zoom_bar = ttk.Frame(viewer_card, style="Card.TFrame")
        zoom_bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Button(
            zoom_bar,
            text="Zoom In (+)",
            style="Secondary.TButton",
            command=lambda: self._adjust_zoom(1.25),
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            zoom_bar,
            text="Zoom Out (-)",
            style="Secondary.TButton",
            command=lambda: self._adjust_zoom(0.8),
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            zoom_bar,
            text="Fit to Window",
            style="Secondary.TButton",
            command=self._fit_image_to_canvas,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            zoom_bar,
            text="100%",
            style="Secondary.TButton",
            command=self._reset_zoom_100,
        ).pack(side="left", padx=(0, 12))
        ttk.Label(zoom_bar, text="Zoom:", style="Muted.TLabel").pack(side="left", padx=(0, 4))
        ttk.Label(zoom_bar, textvariable=self._zoom_label_var, style="CardText.TLabel").pack(side="left")
        ttk.Label(
            zoom_bar,
            text="Scroll / Trackpad to zoom  •  Drag to pan",
            style="Muted.TLabel",
        ).pack(side="right")

        canvas_holder = ttk.Frame(viewer_card)
        canvas_holder.grid(row=1, column=0, sticky="nsew")
        canvas_holder.rowconfigure(0, weight=1)
        canvas_holder.columnconfigure(0, weight=1)

        self._canvas = tk.Canvas(
            canvas_holder,
            bg="white",
            highlightthickness=1,
            highlightbackground=AppTheme.BORDER,
        )
        v_scroll = ttk.Scrollbar(canvas_holder, orient="vertical", command=self._canvas.yview)
        h_scroll = ttk.Scrollbar(canvas_holder, orient="horizontal", command=self._canvas.xview)
        self._canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)

        self._canvas.grid(row=0, column=0, sticky="nsew")
        v_scroll.grid(row=0, column=1, sticky="ns")
        h_scroll.grid(row=1, column=0, sticky="ew")

        # drag-to-pan and scroll/trackpad zoom bindings
        self._canvas.bind("<ButtonPress-1>", self._on_canvas_drag_start)
        self._canvas.bind("<B1-Motion>", self._on_canvas_drag_move)
        self._canvas.bind("<MouseWheel>", self._on_mouse_wheel)
        self._canvas.bind("<Button-4>", lambda event: self._zoom_at_point(1.12, event.x, event.y))
        self._canvas.bind("<Button-5>", lambda event: self._zoom_at_point(1 / 1.12, event.x, event.y))
        try:
            self._canvas.bind("<Magnify>", self._on_trackpad_magnify)
        except tk.TclError:
            pass

        self._right_tabs.add(viewer_card, text="Petri Net Visualization")

        # sub-tab 2: side-by-side comparison across Alpha, Heuristics, Inductive
        compare_tab = ttk.Frame(self._right_tabs, padding=8)
        compare_tab.rowconfigure(1, weight=1)
        compare_tab.columnconfigure(0, weight=1)
        ttk.Label(
            compare_tab,
            text="Click any miner row below to inspect its Petri net, soundness diagnostics, and quality details.",
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))

        compare_container, self._compare_tree = self.create_scrollable_treeview(
            compare_tab,
            columns=(
                "algorithm",
                "parameters",
                "discovery_s",
                "places",
                "visible_transitions",
                "silent_transitions",
                "arcs",
                "soundness",
                "fitness",
                "precision",
                "generalization",
                "simplicity",
            ),
            headings=(
                "Algorithm",
                "Parameters",
                "Time (s)",
                "Places",
                "Visible",
                "Silent",
                "Arcs",
                "Soundness",
                "Fitness",
                "Precision",
                "Generalization",
                "Simplicity",
            ),
            column_widths=(125, 165, 65, 55, 55, 55, 55, 85, 85, 85, 95, 85),
        )
        compare_container.grid(row=1, column=0, sticky="nsew")
        self._compare_tree.bind("<<TreeviewSelect>>", self._on_compare_row_selected)
        self._right_tabs.add(compare_tab, text="Miner Comparison Table")

        paned.add(eval_panel, weight=1)
        paned.add(self._right_tabs, weight=3)

        self._sync_control_states()

    def apply_theme(self, palette=None):
        super().apply_theme(palette)
        active_palette = palette or AppTheme.get_palette()
        self._diagnostics_text.configure(
            bg=active_palette["BG_SUBTLE"],
            fg=active_palette["TEXT_PRIMARY"],
        )
        self._canvas.configure(highlightbackground=active_palette["BORDER"])

    def get_callout_hints(self):
        return [
            (
                self._algo_combo,
                "Algorithm & Scope",
                "Pick Alpha, Heuristics, or Inductive Miner, or limit to First N cases.",
                "bottom",
            ),
            (
                self._compare_btn,
                "Compare All 3 Miners",
                "Discovers Alpha, Heuristics & Inductive models and compares their metrics.",
                "bottom",
            ),
            (
                self._fast_eval_check,
                "Fast Eval (cooler)",
                "Evaluates quality on 1,000 sampled cases & skips slow precision on unsound nets.",
                "bottom",
            ),
            (
                self._right_tabs,
                "Petri Net & Comparison",
                "Zoom/pan the Petri net or click any row in the Comparison Table to inspect it.",
                "left",
            ),
        ]

    def on_log_loaded(self, event_log):
        self._event_log = event_log
        self.reset_view()

    def reset_view(self):
        self._cancel_zoom_jobs()
        self._current_discovery = None
        self._evaluated_log = None
        self._comparison_results = []
        self._cleanup_comparison_images()
        self._comparison_payloads = []
        self._pil_image = None
        self._tk_photo = None
        self._zoom_level = 1.0
        self._zoom_label_var.set("100%")
        self._canvas.delete("all")
        self._compare_tree.delete(*self._compare_tree.get_children())
        self._cleanup_temp_image()

        self._meta_var.set(
            "Select Alpha, Heuristics, or Inductive Miner and click '1. Run Discovery' (or 'Compare All 3 Miners')."
        )
        self._clear_evaluation_display()

    def _clear_evaluation_display(self):
        self._soundness_var.set("-")
        self._soundness_label.configure(foreground=AppTheme.TEXT_PRIMARY)
        self._fitness_var.set("-")
        self._precision_var.set("-")
        self._generalization_var.set("-")
        self._simplicity_var.set("-")
        self._set_diagnostics_text("")

    def _sync_control_states(self):
        algorithm = self._algorithm_var.get()
        is_subset = self._scope_var.get() == "Case Subset (First N)"

        if algorithm == "Inductive Miner":
            self._param_label_var.set("Noise Threshold:")
            if self._noise_threshold_var.get().strip() in ("0.0", "0.5"):
                self._noise_threshold_var.set("0.2")
            self._noise_entry.configure(state="normal")
        elif algorithm == "Heuristics Miner":
            self._param_label_var.set("Dep. Threshold:")
            if self._noise_threshold_var.get().strip() in ("0.0", "0.2"):
                self._noise_threshold_var.set("0.5")
            self._noise_entry.configure(state="normal")
        else:
            self._param_label_var.set("Parameter (N/A):")
            self._noise_entry.configure(state="disabled")

        self._subset_entry.configure(state="normal" if is_subset else "disabled")

    def _build_selected_miner(self):
        algorithm = self._algorithm_var.get()
        if algorithm == "Alpha Miner":
            return AlphaProcessMiner()
        if algorithm == "Heuristics Miner":
            dep_value = float(self._noise_threshold_var.get().strip())
            return HeuristicsProcessMiner(dependency_threshold=dep_value)

        noise_value = float(self._noise_threshold_var.get().strip())
        return InductiveProcessMiner(noise_threshold=noise_value)

    def _parse_timeout_seconds(self):
        raw_text = self._timeout_var.get().strip()
        if not raw_text:
            return 0
        try:
            seconds = int(raw_text)
        except ValueError as error:
            raise ValueError("Timeout (s) must be a whole number (0 disables timeout).") from error
        if seconds < 0:
            raise ValueError("Timeout (s) cannot be negative (use 0 to disable).")
        return seconds

    def _get_renderer_pref(self):
        selection = self._renderer_var.get()
        if selection == "PM4Py Graphviz":
            return "graphviz"
        if selection in ("Built-in Layered", "Built-in Matplotlib"):
            return "matplotlib"
        return "auto"

    def _get_rankdir(self):
        return "TB" if "TB" in self._layout_dir_var.get() else "LR"

    def _build_selected_renderer(self):
        return PetriNetRendererFactory.create_renderer(
            self._get_renderer_pref(),
            rankdir=self._get_rankdir(),
        )

    def _rerender_current_model(self):
        """re-render the already discovered Petri net when layout direction changes."""
        if self._current_discovery is None:
            return

        discovery_result = self._current_discovery

        def on_success(payload):
            png_path, renderer_name = payload
            self._cleanup_temp_image()
            self._temp_image_path = png_path
            self._pil_image = Image.open(png_path).copy()
            self._set_initial_readable_zoom()
            self._app.set_status(f"Re-rendered diagram using {renderer_name}.")

        self._app.run_process_task(
            worker_fn=run_render_job,
            args=(
                discovery_result,
                self._get_renderer_pref(),
                self._get_rankdir(),
                120,
            ),
            on_success=on_success,
        )

    def _resolve_target_log(self):
        if self._scope_var.get() == "Case Subset (First N)":
            subset_size = int(self._subset_size_var.get().strip())
            return self._event_log.create_case_subset(subset_size)
        return self._event_log

    def _run_discovery(self):
        if self._event_log is None:
            messagebox.showwarning("No Dataset", "Please open an XES event log first.")
            return

        try:
            miner = self._build_selected_miner()
            target_log = self._resolve_target_log()
            param_value = (
                float(self._noise_threshold_var.get().strip())
                if miner.get_name() in ("Heuristics Miner", "Inductive Miner")
                else 0.0
            )
        except Exception as error:
            messagebox.showerror("Invalid Configuration", str(error))
            return

        # clear previous model immediately so stale outputs are never confused for new results
        self.reset_view()
        self._meta_var.set(f"Running {miner.get_name()} on {target_log.get_file_name()}...")

        slim_df = target_log.get_slim_dataframe()
        case_col = target_log.get_case_column()
        activity_col = target_log.get_activity_column()
        timestamp_col = target_log.get_timestamp_column()
        dataset_label = target_log.get_file_name()

        def on_success(payload):
            discovery_result, png_path, renderer_name = payload
            self._comparison_results = []
            self._comparison_payloads = []
            self._compare_tree.delete(*self._compare_tree.get_children())
            self._display_discovery_model(discovery_result, target_log, png_path, renderer_name)
            self._right_tabs.select(0)
            self._set_diagnostics_text(
                "Discovery complete. Click '2. Evaluate Soundness & Quality' to run "
                "pm4py.check_soundness and the four quality dimensions."
            )
            self._app.set_status(
                f"{discovery_result.get_algorithm_name()} completed in "
                f"{discovery_result.get_discovery_seconds():.4f}s."
            )

        def on_error(error):
            self.reset_view()
            self._meta_var.set(f"Discovery failed: {error}")
            messagebox.showerror("Discovery Failed", f"Process discovery failed:\n{error}")

        def on_cancelled():
            self.reset_view()
            self._meta_var.set("Process discovery was cancelled.")

        self._app.run_process_task(
            worker_fn=run_discovery_job,
            args=(
                slim_df,
                case_col,
                activity_col,
                timestamp_col,
                dataset_label,
                miner.get_name(),
                param_value,
                self._get_renderer_pref(),
                self._get_rankdir(),
            ),
            on_success=on_success,
            on_error=on_error,
            on_cancelled=on_cancelled,
        )

    def _display_discovery_model(self, discovery_result, used_log, png_path, renderer_name):
        # do not delete cached comparison images when switching rows
        cached_paths = {entry[4] for entry in self._comparison_payloads if entry[4]}
        if self._temp_image_path and self._temp_image_path not in cached_paths:
            self._cleanup_temp_image()

        self._current_discovery = discovery_result
        self._evaluated_log = used_log
        self._temp_image_path = png_path

        self._meta_var.set(
            f"Algorithm: {discovery_result.get_algorithm_name()}   |   "
            f"Parameters: {discovery_result.get_parameters()}   |   "
            f"Dataset: {discovery_result.get_dataset_label()}\n"
            f"Evaluated: {discovery_result.get_evaluated_cases():,} cases, "
            f"{discovery_result.get_evaluated_events():,} events   |   "
            f"Discovery Time: {discovery_result.get_discovery_seconds():.4f} s   |   "
            f"PM4Py: {discovery_result.get_pm4py_version()}\n"
            f"Petri Net Structure: {discovery_result.get_place_count()} places, "
            f"{discovery_result.get_transition_count()} transitions "
            f"({discovery_result.get_visible_transition_count()} visible, "
            f"{discovery_result.get_silent_transition_count()} silent), "
            f"{discovery_result.get_arc_count()} arcs   |   Renderer: {renderer_name}"
        )

        self._pil_image = Image.open(png_path).copy()
        self._set_initial_readable_zoom()

    def _run_compare_all_miners(self):
        if self._event_log is None:
            messagebox.showwarning("No Dataset", "Please open an XES event log first.")
            return

        try:
            target_log = self._resolve_target_log()
            timeout_seconds = self._parse_timeout_seconds()
            dep_val = 0.5
            noise_val = 0.2
            if self._algorithm_var.get() == "Heuristics Miner":
                dep_val = float(self._noise_threshold_var.get().strip())
            elif self._algorithm_var.get() == "Inductive Miner":
                noise_val = float(self._noise_threshold_var.get().strip())
            # validate parameters upfront
            HeuristicsProcessMiner(dependency_threshold=dep_val)
            InductiveProcessMiner(noise_threshold=noise_val)
        except Exception as error:
            messagebox.showerror("Invalid Configuration", str(error))
            return

        self.reset_view()
        self._meta_var.set(f"Comparing Alpha, Heuristics, and Inductive Miners on {target_log.get_file_name()}...")

        slim_df = target_log.get_slim_dataframe()
        case_col = target_log.get_case_column()
        activity_col = target_log.get_activity_column()
        timestamp_col = target_log.get_timestamp_column()
        dataset_label = target_log.get_file_name()

        def on_success(payload):
            comparison_entries, first_png, renderer_name = payload
            self._comparison_results = [entry[0] for entry in comparison_entries]
            self._comparison_payloads = [
                [
                    entry[0],
                    target_log,
                    entry[1],
                    entry[2],
                    first_png if idx == 0 else None,
                    renderer_name,
                ]
                for idx, entry in enumerate(comparison_entries)
            ]

            self._compare_tree.delete(*self._compare_tree.get_children())
            for idx, (disc_res, soundness, metrics) in enumerate(comparison_entries):
                row_tag = "evenrow" if idx % 2 == 0 else "oddrow"
                self._compare_tree.insert(
                    "",
                    tk.END,
                    iid=str(idx),
                    values=(
                        disc_res.get_algorithm_name(),
                        str(disc_res.get_parameters()),
                        f"{disc_res.get_discovery_seconds():.4f}",
                        disc_res.get_place_count(),
                        disc_res.get_visible_transition_count(),
                        disc_res.get_silent_transition_count(),
                        disc_res.get_arc_count(),
                        soundness.get_status_label(),
                        metrics.format_metric("fitness"),
                        metrics.format_metric("precision"),
                        metrics.format_metric("generalization"),
                        metrics.format_metric("simplicity"),
                    ),
                    tags=(row_tag,),
                )

            if self._comparison_payloads:
                first_res, first_log, first_sound, first_metrics, cached_png, r_name = self._comparison_payloads[0]
                self._display_discovery_model(first_res, first_log, cached_png, r_name)
                self._display_evaluation_results(first_res, first_sound, first_metrics)
                self._right_tabs.select(1)

            self._app.set_status(
                f"Completed comparison of all 3 miners on {target_log.get_total_cases():,} cases."
            )

        def on_error(error):
            self.reset_view()
            self._meta_var.set(f"Model comparison failed: {error}")
            messagebox.showerror("Comparison Failed", f"Model comparison failed:\n{error}")

        def on_cancelled():
            self.reset_view()
            self._meta_var.set("Model comparison was cancelled.")

        self._app.run_process_task(
            worker_fn=run_compare_all_job,
            args=(
                slim_df,
                case_col,
                activity_col,
                timestamp_col,
                dataset_label,
                dep_val,
                noise_val,
                self._get_renderer_pref(),
                self._get_rankdir(),
                timeout_seconds,
                bool(self._fast_eval_var.get()),
            ),
            on_success=on_success,
            on_error=on_error,
            on_cancelled=on_cancelled,
        )

    def _on_compare_row_selected(self, _event):
        selected = self._compare_tree.selection()
        if not selected or not self._comparison_payloads:
            return
        index = int(selected[0])
        if not (0 <= index < len(self._comparison_payloads)):
            return

        payload_entry = self._comparison_payloads[index]
        disc_res, used_log, soundness, metrics, png_path, renderer_name = payload_entry
        self._display_evaluation_results(disc_res, soundness, metrics)

        if png_path and os.path.exists(png_path):
            self._display_discovery_model(disc_res, used_log, png_path, renderer_name)
            return

        # lazy render in child process when this row is viewed for the first time
        def on_rendered(render_payload):
            new_png, new_renderer = render_payload
            payload_entry[4] = new_png
            payload_entry[5] = new_renderer
            self._display_discovery_model(disc_res, used_log, new_png, new_renderer)
            self._app.set_status(f"Loaded {disc_res.get_algorithm_name()} diagram.")

        self._app.run_process_task(
            worker_fn=run_render_job,
            args=(disc_res, self._get_renderer_pref(), self._get_rankdir(), 120),
            on_success=on_rendered,
        )

    def _run_evaluation(self):
        if self._current_discovery is None or self._evaluated_log is None:
            messagebox.showinfo(
                "No Discovered Model",
                "Please run process discovery first (Step 1).",
            )
            return

        try:
            timeout_seconds = self._parse_timeout_seconds()
        except Exception as error:
            messagebox.showerror("Invalid Timeout", str(error))
            return

        # clear previous evaluation values before starting
        self._clear_evaluation_display()
        discovery_result = self._current_discovery
        target_log = self._evaluated_log

        slim_df = target_log.get_slim_dataframe()
        case_col = target_log.get_case_column()
        activity_col = target_log.get_activity_column()
        timestamp_col = target_log.get_timestamp_column()

        def on_success(payload):
            soundness, metrics = payload
            discovery_result.set_soundness_result(soundness)
            discovery_result.set_quality_metrics(metrics)
            self._display_evaluation_results(discovery_result, soundness, metrics)
            self._app.set_status(
                f"Evaluation finished for {discovery_result.get_algorithm_name()} "
                f"(Soundness: {soundness.get_status_label()})."
            )

        def on_error(error):
            self._clear_evaluation_display()
            self._set_diagnostics_text(f"Evaluation failed: {error}")
            messagebox.showerror("Evaluation Failed", f"Model evaluation failed:\n{error}")

        def on_cancelled():
            self._clear_evaluation_display()
            self._set_diagnostics_text("Evaluation was cancelled by user.")

        self._app.run_process_task(
            worker_fn=run_evaluation_job,
            args=(
                slim_df,
                case_col,
                activity_col,
                timestamp_col,
                discovery_result,
                timeout_seconds,
                bool(self._fast_eval_var.get()),
            ),
            on_success=on_success,
            on_error=on_error,
            on_cancelled=on_cancelled,
        )

    def _display_evaluation_results(self, discovery_result, soundness, metrics):
        status_label = soundness.get_status_label()
        self._soundness_var.set(status_label)

        if status_label == "Sound":
            self._soundness_label.configure(foreground=AppTheme.SUCCESS)
        elif status_label == "Not Sound":
            self._soundness_label.configure(foreground=AppTheme.DANGER)
        else:
            self._soundness_label.configure(foreground=AppTheme.WARNING)

        self._fitness_var.set(metrics.format_metric("fitness"))
        self._precision_var.set(metrics.format_metric("precision"))
        self._generalization_var.set(metrics.format_metric("generalization"))
        self._simplicity_var.set(metrics.format_metric("simplicity"))

        lines = [
            f"Model: {discovery_result.get_algorithm_name()}",
            f"Soundness Status: {status_label}",
            "",
            "Diagnostics:",
            soundness.format_diagnostics_text(),
        ]

        fitness_details = metrics.get_fitness_details()
        if fitness_details:
            lines.append("")
            lines.append("Token-Based Replay Fitness Details:")
            for key, value in fitness_details.items():
                if isinstance(value, float):
                    lines.append(f"- {key}: {value:.4f}")
                else:
                    lines.append(f"- {key}: {value}")

        errors = metrics.get_errors()
        if errors:
            lines.append("")
            lines.append("Metric Errors (reported as N/A, never 0):")
            for metric_key, reason in errors.items():
                lines.append(f"- {metric_key}: {reason}")

        self._set_diagnostics_text("\n".join(lines))

    def _export_diagram(self, extension):
        if self._current_discovery is None:
            messagebox.showinfo("No Model", "Run process discovery before exporting an image.")
            return

        ext_upper = extension.upper()
        default_name = (
            f"{self._current_discovery.get_algorithm_name().lower().replace(' ', '_')}_petri_net.{extension}"
        )
        output_path = filedialog.asksaveasfilename(
            title=f"Export Petri Net as {ext_upper}",
            defaultextension=f".{extension}",
            filetypes=[(f"{ext_upper} files", f"*.{extension}")],
            initialfile=default_name,
        )
        if not output_path:
            return

        renderer = self._build_selected_renderer()
        try:
            renderer.render_to_file(self._current_discovery, output_path, dpi=180)
            messagebox.showinfo("Export Complete", f"Saved Petri net {ext_upper} to:\n{output_path}")
        except Exception as error:
            messagebox.showerror("Export Failed", str(error))

    def _open_export_menu(self):
        x_pos = self._export_btn.winfo_rootx()
        y_pos = self._export_btn.winfo_rooty() + self._export_btn.winfo_height()
        try:
            self._export_menu.tk_popup(x_pos, y_pos)
        finally:
            self._export_menu.grab_release()

    def _export_pnml(self):
        if self._current_discovery is None:
            messagebox.showinfo("No Model", "Run process discovery before exporting PNML.")
            return

        default_name = (
            f"{self._current_discovery.get_algorithm_name().lower().replace(' ', '_')}_petri_net.pnml"
        )
        output_path = filedialog.asksaveasfilename(
            title="Export Petri Net as PNML",
            defaultextension=".pnml",
            filetypes=[("PNML files", "*.pnml")],
            initialfile=default_name,
        )
        if not output_path:
            return

        try:
            saved_path = self._pnml_exporter.export(self._current_discovery, output_path)
            messagebox.showinfo("Export Complete", f"Saved Petri net PNML to:\n{saved_path}")
        except Exception as error:
            messagebox.showerror("Export Failed", str(error))

    def _export_run_summary_json(self):
        if self._current_discovery is None:
            messagebox.showinfo("No Model", "Run process discovery before exporting a run summary.")
            return

        default_name = (
            f"{self._current_discovery.get_algorithm_name().lower().replace(' ', '_')}_run_summary.json"
        )
        output_path = filedialog.asksaveasfilename(
            title="Export Run Summary JSON",
            defaultextension=".json",
            filetypes=[("JSON files", "*.json")],
            initialfile=default_name,
        )
        if not output_path:
            return

        filter_stack = (
            self._app.get_filter_stack()
            if hasattr(self._app, "get_filter_stack")
            else None
        )
        payload = {
            "discovery_result": self._current_discovery,
            "filter_stack": filter_stack,
            "environment": self._overview_calculator.get_environment_info(),
        }
        try:
            saved_path = self._json_exporter.export(payload, output_path)
            messagebox.showinfo("Export Complete", f"Saved Run Summary JSON to:\n{saved_path}")
        except Exception as error:
            messagebox.showerror("Export Failed", str(error))

    def _export_metrics_csv(self):
        export_target = (
            self._comparison_results
            if self._comparison_results
            else self._current_discovery
        )
        if not export_target:
            messagebox.showinfo("No Model", "Run process discovery before exporting metrics.")
            return

        output_path = filedialog.asksaveasfilename(
            title="Export Discovery Metrics CSV",
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile="discovery_metrics.csv",
        )
        if not output_path:
            return

        try:
            saved_path = self._metrics_exporter.export(export_target, output_path)
            messagebox.showinfo("Export Complete", f"Saved discovery metrics to:\n{saved_path}")
        except Exception as error:
            messagebox.showerror("Export Failed", str(error))

    def _render_canvas_image(self, high_quality=True, anchor=None):
        if self._pil_image is None:
            return

        orig_width, orig_height = self._pil_image.size
        target_width = max(1, int(orig_width * self._zoom_level))
        target_height = max(1, int(orig_height * self._zoom_level))

        resample_mode = (
            Image.Resampling.LANCZOS if high_quality else Image.Resampling.BILINEAR
        )
        resized = self._pil_image.resize((target_width, target_height), resample_mode)
        self._tk_photo = ImageTk.PhotoImage(resized)

        scroll_w = target_width + 24
        scroll_h = target_height + 24

        self._canvas.delete("all")
        self._canvas.create_image(12, 12, anchor="nw", image=self._tk_photo)
        self._canvas.configure(scrollregion=(0, 0, scroll_w, scroll_h))
        self._zoom_label_var.set(f"{int(round(self._zoom_level * 100))}%")

        # keep the point under the cursor fixed when zooming
        if anchor is not None:
            rel_x, rel_y, view_x, view_y = anchor
            new_canvas_x = 12 + rel_x * target_width
            new_canvas_y = 12 + rel_y * target_height
            if scroll_w > 0:
                self._canvas.xview_moveto(max(0.0, (new_canvas_x - view_x) / scroll_w))
            if scroll_h > 0:
                self._canvas.yview_moveto(max(0.0, (new_canvas_y - view_y) / scroll_h))

    def _capture_zoom_anchor(self, view_x, view_y):
        """record the image-relative point currently underneath (view_x, view_y)."""
        if self._pil_image is None:
            return None
        orig_w, orig_h = self._pil_image.size
        cur_w = max(1.0, orig_w * self._zoom_level)
        cur_h = max(1.0, orig_h * self._zoom_level)
        canvas_x = self._canvas.canvasx(view_x)
        canvas_y = self._canvas.canvasy(view_y)
        rel_x = (canvas_x - 12.0) / cur_w
        rel_y = (canvas_y - 12.0) / cur_h
        return (rel_x, rel_y, view_x, view_y)

    def _adjust_zoom(self, factor):
        if self._pil_image is None:
            return
        self._cancel_zoom_jobs()
        center_x = self._canvas.winfo_width() / 2.0
        center_y = self._canvas.winfo_height() / 2.0
        anchor = self._capture_zoom_anchor(center_x, center_y)
        self._zoom_level = max(0.10, min(5.0, self._zoom_level * factor))
        self._render_canvas_image(high_quality=True, anchor=anchor)

    def _zoom_at_point(self, factor, view_x, view_y):
        """smoothly zoom toward the pointer during scroll wheel or trackpad gestures."""
        if self._pil_image is None:
            return

        anchor = self._capture_zoom_anchor(view_x, view_y)
        new_zoom = max(0.10, min(5.0, self._zoom_level * factor))
        if abs(new_zoom - self._zoom_level) < 1e-4:
            return

        self._zoom_level = new_zoom
        self._pending_zoom_anchor = anchor
        self._zoom_label_var.set(f"{int(round(self._zoom_level * 100))}%")

        # coalesce rapid trackpad ticks into fast bilinear previews, then sharpen with lanczos
        if self._zoom_redraw_job is None:
            self._zoom_redraw_job = self.after(20, self._flush_fast_zoom_redraw)
        if self._hq_redraw_job is not None:
            self.after_cancel(self._hq_redraw_job)
        self._hq_redraw_job = self.after(150, self._flush_hq_zoom_redraw)

    def _flush_fast_zoom_redraw(self):
        self._zoom_redraw_job = None
        self._render_canvas_image(high_quality=False, anchor=self._pending_zoom_anchor)

    def _flush_hq_zoom_redraw(self):
        self._hq_redraw_job = None
        self._render_canvas_image(high_quality=True, anchor=self._pending_zoom_anchor)
        self._pending_zoom_anchor = None

    def _cancel_zoom_jobs(self):
        if self._zoom_redraw_job is not None:
            self.after_cancel(self._zoom_redraw_job)
            self._zoom_redraw_job = None
        if self._hq_redraw_job is not None:
            self.after_cancel(self._hq_redraw_job)
            self._hq_redraw_job = None
        self._pending_zoom_anchor = None

    def _on_mouse_wheel(self, event):
        """zoom smoothly on macOS trackpad two-finger scroll and Windows mouse wheel."""
        if self._pil_image is None or event.delta == 0:
            return "break"

        # Windows emits multiples of 120; macOS trackpad emits small signed integers (1..10)
        if abs(event.delta) >= 120:
            steps = event.delta / 120.0
            factor = 1.12 ** steps
        else:
            clamped_delta = max(-6, min(6, event.delta))
            factor = 1.0 + (0.045 * clamped_delta)
            factor = max(0.75, min(1.30, factor))

        self._zoom_at_point(factor, event.x, event.y)
        return "break"

    def _on_trackpad_magnify(self, event):
        """handle native macOS trackpad pinch-to-zoom gestures when supported by Tk."""
        if self._pil_image is None:
            return "break"
        delta = getattr(event, "delta", 0)
        if delta != 0:
            factor = max(0.75, min(1.30, 1.0 + (delta * 0.01)))
            self._zoom_at_point(factor, event.x, event.y)
        return "break"

    def _reset_zoom_100(self):
        if self._pil_image is None:
            return
        self._cancel_zoom_jobs()
        self._zoom_level = 1.0
        self._render_canvas_image(high_quality=True)

    def _set_initial_readable_zoom(self):
        """open large diagrams at a readable zoom (at least 55%) ready to pan, or fit if smaller."""
        if self._pil_image is None:
            return
        self._cancel_zoom_jobs()
        self.update_idletasks()
        canvas_w = max(self._canvas.winfo_width() - 24, 300)
        canvas_h = max(self._canvas.winfo_height() - 24, 240)
        img_w, img_h = self._pil_image.size
        fit_scale = min(canvas_w / img_w, canvas_h / img_h, 1.0)
        self._zoom_level = min(1.0, max(fit_scale, 0.55))
        self._render_canvas_image(high_quality=True)

    def _fit_image_to_canvas(self):
        if self._pil_image is None:
            return
        self._cancel_zoom_jobs()
        self.update_idletasks()
        canvas_w = max(self._canvas.winfo_width() - 24, 300)
        canvas_h = max(self._canvas.winfo_height() - 24, 240)
        img_w, img_h = self._pil_image.size
        scale = min(canvas_w / img_w, canvas_h / img_h, 1.0)
        self._zoom_level = max(0.10, scale)
        self._render_canvas_image(high_quality=True)

    def _on_canvas_drag_start(self, event):
        self._canvas.scan_mark(event.x, event.y)

    def _on_canvas_drag_move(self, event):
        self._canvas.scan_dragto(event.x, event.y, gain=1)

    def _set_diagnostics_text(self, content):
        self._diagnostics_text.configure(state="normal")
        self._diagnostics_text.delete("1.0", tk.END)
        self._diagnostics_text.insert("1.0", content)
        self._diagnostics_text.configure(state="disabled")

    def _cleanup_comparison_images(self):
        for entry in self._comparison_payloads:
            png_path = entry[4]
            if png_path and os.path.exists(png_path):
                try:
                    os.remove(png_path)
                except OSError:
                    pass

    def _cleanup_temp_image(self):
        if self._temp_image_path and os.path.exists(self._temp_image_path):
            try:
                os.remove(self._temp_image_path)
            except OSError:
                pass
        self._temp_image_path = None
