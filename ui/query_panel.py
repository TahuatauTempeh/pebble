# general-purpose case query & analysis panel (F03-F07 + variants, date/duration filters, sublog chaining/export)
# uses lightweight 200-row paginated tables, treeview reuse, and lazy evidence rendering

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core.analyzers.preset_factory import AnalysisPresetFactory
from core.case_explorer import CaseExplorerService
from core.exporter import CaseListCsvExporter, SummaryCsvExporter, XesSublogExporter
from ui.base_panel import BasePanel


class QueryPanel(BasePanel):
    """general-purpose polymorphic case analyzer interface with sublog export & presets."""

    _PAGE_SIZE = 200
    _RULE_OPTIONS = [
        ("All Cases & Cycle Time", "all_cases"),
        ("Contains Activity", "contains"),
        ("Does Not Contain Activity", "not_contains"),
        ("Endpoint Activity (First / Last / Both)", "endpoint"),
        ("Repeated Activity (Min Occurrences)", "repeated"),
        ("Repeated by Same Resource", "same_resource"),
        ("Eventually Follows (A -> B)", "eventually_follows"),
        ("Date / Timeframe Filter", "date_range"),
        ("Activity-to-Activity Duration (A -> B)", "activity_duration"),
        ("Case Duration Threshold", "case_duration"),
        ("Event Activity Filter (Prefix / Contains)", "event_activity_filter"),
        ("Lifecycle Filter (Transitions)", "lifecycle_filter"),
        ("Attribute Filter (Numeric / Text)", "attribute_filter"),
        ("Top-K Frequent Variants", "top_variants"),
    ]

    # constructor
    def __init__(self, parent, app_controller):
        # attributes
        self._case_explorer_service = CaseExplorerService()
        self._summary_exporter = SummaryCsvExporter()
        self._case_list_exporter = CaseListCsvExporter()
        self._xes_exporter = XesSublogExporter()

        self._label_to_rule = {label: code for label, code in self._RULE_OPTIONS}
        self._rule_to_label = {code: label for label, code in self._RULE_OPTIONS}

        self._presets = AnalysisPresetFactory.get_fbpm_chapter11_presets()
        self._preset_by_label = {item["label"]: item for item in self._presets}

        self._current_analyzer = None
        self._current_result = None
        self._suite_results = []
        self._filtered_cases_df = None
        self._cases_page = 0
        self._cases_total_pages = 1
        self._cases_columns = []

        self._evidence_page = 0
        self._evidence_total_pages = 1
        self._evidence_columns = []
        self._evidence_dirty = False

        self._filtered_events_df = None
        self._events_page = 0
        self._events_total_pages = 1
        self._events_columns = []
        self._events_dirty = False

        # tk state variables
        self._rule_label_var = tk.StringVar(value=self._RULE_OPTIONS[1][0])
        self._activity_a_var = tk.StringVar(value="")
        self._activity_b_var = tk.StringVar(value="")
        self._position_var = tk.StringVar(value="last")
        self._min_occ_var = tk.StringVar(value="2")
        self._lifecycle_var = tk.StringVar(value="any")

        # date & duration parameters
        self._start_date_var = tk.StringVar(value="")
        self._end_date_var = tk.StringVar(value="")
        self._date_mode_var = tk.StringVar(value="events")
        self._tz_mode_var = tk.StringVar(value="original")
        self._duration_op_var = tk.StringVar(value="none")
        self._threshold_days_var = tk.StringVar(value="3")
        self._pair_mode_var = tk.StringVar(value="first_to_last")

        # event pattern, attribute & top-k variant parameters
        self._pattern_var = tk.StringVar(value="")
        self._pattern_mode_var = tk.StringVar(value="prefix")
        self._case_sensitive_var = tk.BooleanVar(value=False)
        self._exclude_matches_var = tk.BooleanVar(value=False)
        self._attr_col_var = tk.StringVar(value="")
        self._attr_mode_var = tk.StringVar(value="numeric_range")
        self._attr_scope_var = tk.StringVar(value="case")
        self._attr_min_var = tk.StringVar(value="")
        self._attr_max_var = tk.StringVar(value="")
        self._top_k_var = tk.StringVar(value="5")

        self._preset_var = tk.StringVar(value=self._presets[0]["label"])
        self._case_search_var = tk.StringVar(value="")

        # kpi variables
        self._matched_count_var = tk.StringVar(value="-")
        self._denominator_var = tk.StringVar(value="-")
        self._percentage_var = tk.StringVar(value="-")
        self._matched_events_var = tk.StringVar(value="-")
        self._unique_activities_var = tk.StringVar(value="-")
        self._variants_count_var = tk.StringVar(value="-")
        self._mean_cycle_var = tk.StringVar(value="-")
        self._median_cycle_var = tk.StringVar(value="-")
        self._rule_summary_var = tk.StringVar(
            value="Configure a general-purpose query above (or choose a preset) and click 'Run Query'."
        )
        self._cases_hint_var = tk.StringVar(value="")
        self._evidence_hint_var = tk.StringVar(value="")
        self._events_hint_var = tk.StringVar(value="")

        super().__init__(parent, app_controller)

    # getters
    def get_tab_title(self):
        return "2. Case Query & Analysis"

    def get_current_result(self):
        return self._current_result

    # methods
    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)

        # row 0: general-purpose query builder card
        builder_card = ttk.Labelframe(
            self,
            text="General-Purpose Case Query & Sublog Builder (Works on Any Event Log)",
            style="Card.TLabelframe",
            padding=(12, 8),
        )
        builder_card.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 6))
        for col_index in range(6):
            builder_card.columnconfigure(col_index, weight=1 if col_index in (1, 3, 5) else 0)

        # query row 0: Rule, Activity A, Lifecycle
        ttk.Label(builder_card, text="Rule Type:", style="CardText.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 6), pady=3
        )
        self._rule_combo = ttk.Combobox(
            builder_card,
            textvariable=self._rule_label_var,
            values=[label for label, _code in self._RULE_OPTIONS],
            state="readonly",
            width=32,
        )
        self._rule_combo.grid(row=0, column=1, sticky="ew", padx=(0, 12), pady=3)
        self._rule_combo.bind("<<ComboboxSelected>>", lambda _e: self._update_control_states())

        ttk.Label(builder_card, text="Activity A:", style="CardText.TLabel").grid(
            row=0, column=2, sticky="w", padx=(0, 6), pady=3
        )
        self._activity_a_combo = ttk.Combobox(
            builder_card,
            textvariable=self._activity_a_var,
            width=26,
        )
        self._activity_a_combo.grid(row=0, column=3, sticky="ew", padx=(0, 12), pady=3)

        ttk.Label(builder_card, text="Lifecycle:", style="CardText.TLabel").grid(
            row=0, column=4, sticky="w", padx=(0, 6), pady=3
        )
        self._lifecycle_combo = ttk.Combobox(
            builder_card,
            textvariable=self._lifecycle_var,
            values=["any", "complete", "start", "schedule", "abort"],
            width=14,
        )
        self._lifecycle_combo.grid(row=0, column=5, sticky="ew", pady=3)

        # query row 1: Activity B, Endpoint Position, Min Occurrences
        ttk.Label(builder_card, text="Activity B (Follows/Dur):", style="CardText.TLabel").grid(
            row=1, column=0, sticky="w", padx=(0, 6), pady=3
        )
        self._activity_b_combo = ttk.Combobox(
            builder_card,
            textvariable=self._activity_b_var,
            width=32,
        )
        self._activity_b_combo.grid(row=1, column=1, sticky="ew", padx=(0, 12), pady=3)

        ttk.Label(builder_card, text="Endpoint Position:", style="CardText.TLabel").grid(
            row=1, column=2, sticky="w", padx=(0, 6), pady=3
        )
        self._position_combo = ttk.Combobox(
            builder_card,
            textvariable=self._position_var,
            values=["last", "first", "both"],
            state="readonly",
            width=14,
        )
        self._position_combo.grid(row=1, column=3, sticky="w", padx=(0, 12), pady=3)
        self._position_combo.bind("<<ComboboxSelected>>", lambda _e: self._update_control_states())

        ttk.Label(builder_card, text="Min Occurrences:", style="CardText.TLabel").grid(
            row=1, column=4, sticky="w", padx=(0, 6), pady=3
        )
        self._min_occ_spin = ttk.Spinbox(
            builder_card,
            from_=1,
            to=100,
            textvariable=self._min_occ_var,
            width=12,
        )
        self._min_occ_spin.grid(row=1, column=5, sticky="w", pady=3)

        # query row 2: Start Date, End Date, Date Mode & Timezone
        ttk.Label(builder_card, text="Start Date:", style="CardText.TLabel").grid(
            row=2, column=0, sticky="w", padx=(0, 6), pady=3
        )
        self._start_date_entry = ttk.Entry(
            builder_card,
            textvariable=self._start_date_var,
            width=22,
        )
        self._start_date_entry.grid(row=2, column=1, sticky="ew", padx=(0, 12), pady=3)

        ttk.Label(builder_card, text="End Date:", style="CardText.TLabel").grid(
            row=2, column=2, sticky="w", padx=(0, 6), pady=3
        )
        self._end_date_entry = ttk.Entry(
            builder_card,
            textvariable=self._end_date_var,
            width=22,
        )
        self._end_date_entry.grid(row=2, column=3, sticky="ew", padx=(0, 12), pady=3)

        ttk.Label(builder_card, text="Date Mode / TZ:", style="CardText.TLabel").grid(
            row=2, column=4, sticky="w", padx=(0, 6), pady=3
        )
        date_opts_box = ttk.Frame(builder_card, style="Card.TFrame")
        date_opts_box.grid(row=2, column=5, sticky="ew", pady=3)
        date_opts_box.columnconfigure(0, weight=1)
        self._date_mode_combo = ttk.Combobox(
            date_opts_box,
            textvariable=self._date_mode_var,
            values=["events", "cases_with_events", "cases_starting", "cases_contained"],
            state="readonly",
            width=15,
        )
        self._date_mode_combo.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self._tz_mode_combo = ttk.Combobox(
            date_opts_box,
            textvariable=self._tz_mode_var,
            values=["original", "utc"],
            state="readonly",
            width=8,
        )
        self._tz_mode_combo.grid(row=0, column=1, sticky="e")

        # query row 3: Duration Operator, Threshold (days), Pair Occurrence Mode
        ttk.Label(builder_card, text="Duration Condition:", style="CardText.TLabel").grid(
            row=3, column=0, sticky="w", padx=(0, 6), pady=3
        )
        self._duration_op_combo = ttk.Combobox(
            builder_card,
            textvariable=self._duration_op_var,
            values=["none", "<=", "<", ">=", ">"],
            state="readonly",
            width=12,
        )
        self._duration_op_combo.grid(row=3, column=1, sticky="w", padx=(0, 12), pady=3)
        self._duration_op_combo.bind("<<ComboboxSelected>>", lambda _e: self._update_control_states())

        ttk.Label(builder_card, text="Threshold (days):", style="CardText.TLabel").grid(
            row=3, column=2, sticky="w", padx=(0, 6), pady=3
        )
        self._threshold_entry = ttk.Entry(
            builder_card,
            textvariable=self._threshold_days_var,
            width=14,
        )
        self._threshold_entry.grid(row=3, column=3, sticky="w", padx=(0, 12), pady=3)

        ttk.Label(builder_card, text="A -> B Pair Mode:", style="CardText.TLabel").grid(
            row=3, column=4, sticky="w", padx=(0, 6), pady=3
        )
        self._pair_mode_combo = ttk.Combobox(
            builder_card,
            textvariable=self._pair_mode_var,
            values=["first_to_last", "first_to_first"],
            state="readonly",
            width=16,
        )
        self._pair_mode_combo.grid(row=3, column=5, sticky="ew", pady=3)

        # query row 4: Event Activity Pattern Filter & Top-K Variants
        ttk.Label(builder_card, text="Pattern / Match:", style="CardText.TLabel").grid(
            row=4, column=0, sticky="w", padx=(0, 6), pady=3
        )
        pattern_box = ttk.Frame(builder_card, style="Card.TFrame")
        pattern_box.grid(row=4, column=1, sticky="ew", padx=(0, 12), pady=3)
        pattern_box.columnconfigure(1, weight=1)
        self._pattern_mode_combo = ttk.Combobox(
            pattern_box,
            textvariable=self._pattern_mode_var,
            values=["prefix", "contains", "suffix", "exact"],
            state="readonly",
            width=9,
        )
        self._pattern_mode_combo.grid(row=0, column=0, sticky="w", padx=(0, 4))
        self._pattern_entry = ttk.Entry(
            pattern_box,
            textvariable=self._pattern_var,
            width=16,
        )
        self._pattern_entry.grid(row=0, column=1, sticky="ew")

        ttk.Label(builder_card, text="Pattern Flags:", style="CardText.TLabel").grid(
            row=4, column=2, sticky="w", padx=(0, 6), pady=3
        )
        flags_box = ttk.Frame(builder_card, style="Card.TFrame")
        flags_box.grid(row=4, column=3, sticky="w", padx=(0, 12), pady=3)
        self._exclude_check = ttk.Checkbutton(
            flags_box,
            text="Exclude",
            variable=self._exclude_matches_var,
        )
        self._exclude_check.pack(side="left", padx=(0, 8))
        self._case_sens_check = ttk.Checkbutton(
            flags_box,
            text="Case Sensitive",
            variable=self._case_sensitive_var,
        )
        self._case_sens_check.pack(side="left")

        ttk.Label(builder_card, text="Top-K Variants:", style="CardText.TLabel").grid(
            row=4, column=4, sticky="w", padx=(0, 6), pady=3
        )
        self._top_k_spin = ttk.Spinbox(
            builder_card,
            from_=1,
            to=500,
            textvariable=self._top_k_var,
            width=12,
        )
        self._top_k_spin.grid(row=4, column=5, sticky="w", pady=3)

        # query row 5: General Attribute Filter
        ttk.Label(builder_card, text="Attribute Column:", style="CardText.TLabel").grid(
            row=5, column=0, sticky="w", padx=(0, 6), pady=3
        )
        self._attr_col_combo = ttk.Combobox(
            builder_card,
            textvariable=self._attr_col_var,
            width=28,
        )
        self._attr_col_combo.grid(row=5, column=1, sticky="ew", padx=(0, 12), pady=3)

        ttk.Label(builder_card, text="Attr Rule / Scope:", style="CardText.TLabel").grid(
            row=5, column=2, sticky="w", padx=(0, 6), pady=3
        )
        attr_mode_box = ttk.Frame(builder_card, style="Card.TFrame")
        attr_mode_box.grid(row=5, column=3, sticky="ew", padx=(0, 12), pady=3)
        self._attr_mode_combo = ttk.Combobox(
            attr_mode_box,
            textvariable=self._attr_mode_var,
            values=["numeric_range", "equals", "contains"],
            state="readonly",
            width=13,
        )
        self._attr_mode_combo.pack(side="left", padx=(0, 4))
        self._attr_mode_combo.bind("<<ComboboxSelected>>", lambda _e: self._update_control_states())
        self._attr_scope_combo = ttk.Combobox(
            attr_mode_box,
            textvariable=self._attr_scope_var,
            values=["case", "event"],
            state="readonly",
            width=7,
        )
        self._attr_scope_combo.pack(side="left")

        ttk.Label(builder_card, text="Min or Val / Max:", style="CardText.TLabel").grid(
            row=5, column=4, sticky="w", padx=(0, 6), pady=3
        )
        attr_val_box = ttk.Frame(builder_card, style="Card.TFrame")
        attr_val_box.grid(row=5, column=5, sticky="ew", pady=3)
        attr_val_box.columnconfigure(0, weight=1)
        attr_val_box.columnconfigure(1, weight=1)
        self._attr_min_entry = ttk.Entry(
            attr_val_box,
            textvariable=self._attr_min_var,
            width=10,
        )
        self._attr_min_entry.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self._attr_max_entry = ttk.Entry(
            attr_val_box,
            textvariable=self._attr_max_var,
            width=10,
        )
        self._attr_max_entry.grid(row=0, column=1, sticky="ew")

        # query row 6: action buttons + optional FBPM Ch. 11 presets
        action_bar = ttk.Frame(builder_card, style="Card.TFrame")
        action_bar.grid(row=6, column=0, columnspan=6, sticky="ew", pady=(8, 2))

        ttk.Button(
            action_bar,
            text="Run Query",
            style="Primary.TButton",
            command=self._run_single_query,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            action_bar,
            text="Reset Results",
            style="Secondary.TButton",
            command=self.reset_view,
        ).pack(side="left", padx=(0, 14))

        ttk.Label(
            action_bar,
            text="FBPM Ch. 11 Preset:",
            style="CardText.TLabel",
        ).pack(side="left", padx=(0, 6))
        self._preset_combo = ttk.Combobox(
            action_bar,
            textvariable=self._preset_var,
            values=[item["label"] for item in self._presets],
            state="readonly",
            width=40,
        )
        self._preset_combo.pack(side="left", padx=(0, 6))
        ttk.Button(
            action_bar,
            text="Load & Run Preset",
            style="Secondary.TButton",
            command=self._load_and_run_preset,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            action_bar,
            text="Run Full Ch. 11 Suite",
            style="Primary.TButton",
            command=self._run_fbpm_suite,
        ).pack(side="left")

        # row 1: kpi strip (8 cards including Filtered Events & Unique Activities)
        kpi_row = ttk.Frame(self, padding=(12, 4, 12, 4))
        kpi_row.grid(row=1, column=0, sticky="ew")
        for col_index in range(8):
            kpi_row.columnconfigure(col_index, weight=1)

        kpis = [
            ("Matched Cases", self._matched_count_var),
            ("Total Cases (Denom.)", self._denominator_var),
            ("Percentage (%)", self._percentage_var),
            ("Filtered Events", self._matched_events_var),
            ("Unique Activities", self._unique_activities_var),
            ("Unique Variants", self._variants_count_var),
            ("Mean Duration (days)", self._mean_cycle_var),
            ("Median Duration (days)", self._median_cycle_var),
        ]
        for col_index, (title, variable) in enumerate(kpis):
            card = self.create_kpi_card(kpi_row, title, variable)
            card.grid(row=0, column=col_index, sticky="nsew", padx=(0 if col_index == 0 else 6, 0))

        # row 2: applied rule + sublog chaining / export bar
        rule_card = ttk.Frame(self, style="Card.TFrame", padding=(12, 8))
        rule_card.configure(borderwidth=1, relief="solid")
        rule_card.grid(row=2, column=0, sticky="ew", padx=12, pady=(2, 6))
        rule_card.columnconfigure(0, weight=1)

        ttk.Label(
            rule_card,
            textvariable=self._rule_summary_var,
            style="CardText.TLabel",
            wraplength=700,
            justify="left",
        ).grid(row=0, column=0, sticky="w")

        export_box = ttk.Frame(rule_card, style="Card.TFrame")
        export_box.grid(row=0, column=1, sticky="e", padx=(12, 0))
        ttk.Button(
            export_box,
            text="Use as Active Log",
            style="Primary.TButton",
            command=self._activate_current_sublog,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            export_box,
            text="Export Sublog (.xes / .gz)",
            style="Secondary.TButton",
            command=self._export_sublog_xes,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            export_box,
            text="Export Summary CSV",
            style="Secondary.TButton",
            command=self._export_summary_csv,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            export_box,
            text="Export Cases CSV",
            style="Secondary.TButton",
            command=self._export_cases_csv,
        ).pack(side="left")

        # row 3: results notebook (Matched Cases, Event Evidence, Batch Suite Summary)
        self._result_tabs = ttk.Notebook(self)
        self._result_tabs.grid(row=3, column=0, sticky="nsew", padx=12, pady=(0, 12))
        self._result_tabs.bind("<<NotebookTabChanged>>", self._on_result_tab_changed)

        # tab A: matched cases (paginated)
        cases_tab = ttk.Frame(self._result_tabs, padding=8)
        cases_tab.rowconfigure(1, weight=1)
        cases_tab.columnconfigure(0, weight=1)

        cases_toolbar = ttk.Frame(cases_tab)
        cases_toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(cases_toolbar, text="Search Case ID:").pack(side="left", padx=(0, 6))
        case_search_entry = ttk.Entry(
            cases_toolbar,
            textvariable=self._case_search_var,
            width=26,
        )
        case_search_entry.pack(side="left", padx=(0, 6))
        case_search_entry.bind("<Return>", lambda _e: self._apply_matched_case_search())
        ttk.Button(
            cases_toolbar,
            text="Filter",
            style="Secondary.TButton",
            command=self._apply_matched_case_search,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            cases_toolbar,
            text="Open Selected Case in Explorer",
            style="Primary.TButton",
            command=self._open_selected_case,
        ).pack(side="left", padx=(0, 10))

        ttk.Button(
            cases_toolbar,
            text="Next >",
            style="Secondary.TButton",
            command=lambda: self._change_cases_page(1),
        ).pack(side="right")
        ttk.Button(
            cases_toolbar,
            text="< Prev",
            style="Secondary.TButton",
            command=lambda: self._change_cases_page(-1),
        ).pack(side="right", padx=(0, 4))
        ttk.Label(cases_toolbar, textvariable=self._cases_hint_var).pack(side="right", padx=(0, 10))

        self._cases_table_holder = ttk.Frame(cases_tab)
        self._cases_table_holder.grid(row=1, column=0, sticky="nsew")
        self._cases_table_holder.rowconfigure(0, weight=1)
        self._cases_table_holder.columnconfigure(0, weight=1)
        self._cases_tree = None
        self._ensure_cases_treeview(
            ["case_id", "variant_name", "event_count", "duration_days", "start_time", "end_time"]
        )

        self._result_tabs.add(cases_tab, text="Matched Cases")

        # tab B: event evidence (paginated + lazy-rendered)
        evidence_tab = ttk.Frame(self._result_tabs, padding=8)
        evidence_tab.rowconfigure(1, weight=1)
        evidence_tab.columnconfigure(0, weight=1)

        evidence_bar = ttk.Frame(evidence_tab)
        evidence_bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(
            evidence_bar,
            text="Event rows proving why the matched cases satisfied the rule.",
        ).pack(side="left")
        ttk.Button(
            evidence_bar,
            text="Next >",
            style="Secondary.TButton",
            command=lambda: self._change_evidence_page(1),
        ).pack(side="right")
        ttk.Button(
            evidence_bar,
            text="< Prev",
            style="Secondary.TButton",
            command=lambda: self._change_evidence_page(-1),
        ).pack(side="right", padx=(0, 4))
        ttk.Label(evidence_bar, textvariable=self._evidence_hint_var).pack(side="right", padx=(0, 10))

        self._evidence_holder = ttk.Frame(evidence_tab)
        self._evidence_holder.grid(row=1, column=0, sticky="nsew")
        self._evidence_holder.rowconfigure(0, weight=1)
        self._evidence_holder.columnconfigure(0, weight=1)
        self._evidence_tree = None
        self._ensure_evidence_treeview(["case_id", "timestamp", "activity", "lifecycle", "resource"])

        self._result_tabs.add(evidence_tab, text="Event Evidence")

        # tab C: batch suite results (for FBPM Chapter 11 summary)
        suite_tab = ttk.Frame(self._result_tabs, padding=8)
        suite_tab.rowconfigure(1, weight=1)
        suite_tab.columnconfigure(0, weight=1)
        ttk.Label(
            suite_tab,
            text="Click any row below to inspect its matched cases and event evidence.",
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))

        suite_container, self._suite_tree = self.create_scrollable_treeview(
            suite_tab,
            columns=(
                "Analysis",
                "Matched Cases",
                "Total Cases (Denominator)",
                "Percentage (%)",
                "Unique Variants",
                "Mean Duration (days)",
                "Rule",
            ),
            headings=(
                "Analysis / Exercise",
                "Matched Cases",
                "Denominator",
                "Percentage (%)",
                "Variants",
                "Mean Duration (days)",
                "Rule Applied",
            ),
            column_widths=(260, 100, 95, 105, 80, 125, 340),
        )
        suite_container.grid(row=1, column=0, sticky="nsew")
        self._suite_tree.bind("<<TreeviewSelect>>", self._on_suite_row_selected)
        self._result_tabs.add(suite_tab, text="Batch Suite Summary")

        # tab D: filtered event log preview (paginated + lazy-rendered)
        events_tab = ttk.Frame(self._result_tabs, padding=8)
        events_tab.rowconfigure(1, weight=1)
        events_tab.columnconfigure(0, weight=1)

        events_bar = ttk.Frame(events_tab)
        events_bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(
            events_bar,
            text="Paginated preview of events retained by the current filter (lazy-loaded).",
        ).pack(side="left")
        ttk.Button(
            events_bar,
            text="Next >",
            style="Secondary.TButton",
            command=lambda: self._change_events_page(1),
        ).pack(side="right")
        ttk.Button(
            events_bar,
            text="< Prev",
            style="Secondary.TButton",
            command=lambda: self._change_events_page(-1),
        ).pack(side="right", padx=(0, 4))
        ttk.Label(events_bar, textvariable=self._events_hint_var).pack(side="right", padx=(0, 10))

        self._events_holder = ttk.Frame(events_tab)
        self._events_holder.grid(row=1, column=0, sticky="nsew")
        self._events_holder.rowconfigure(0, weight=1)
        self._events_holder.columnconfigure(0, weight=1)
        self._events_tree = None
        self._ensure_events_treeview(
            ["case:concept:name", "concept:name", "time:timestamp", "lifecycle:transition", "org:resource"]
        )

        self._result_tabs.add(events_tab, text="Filtered Event Log")

        self._update_control_states()

    def on_log_loaded(self, event_log):
        self._event_log = event_log
        activities = event_log.get_unique_activities()
        lifecycles = ["any"] + event_log.get_unique_lifecycles()
        available_columns = event_log.get_available_columns()

        self._activity_a_combo["values"] = activities
        self._activity_b_combo["values"] = activities
        self._lifecycle_combo["values"] = lifecycles
        self._attr_col_combo["values"] = available_columns

        if activities:
            self._activity_a_var.set(activities[0])
            self._activity_b_var.set(activities[-1] if len(activities) > 1 else activities[0])
        else:
            self._activity_a_var.set("")
            self._activity_b_var.set("")

        if available_columns:
            preferred_cols = [
                col for col in available_columns
                if col != event_log.get_case_column()
                and col != event_log.get_timestamp_column()
            ]
            self._attr_col_var.set(preferred_cols[0] if preferred_cols else available_columns[0])
        else:
            self._attr_col_var.set("")

        self._lifecycle_var.set("any")
        self.reset_view()

    def reset_view(self):
        self._current_analyzer = None
        self._current_result = None
        self._suite_results = []
        self._filtered_cases_df = None
        self._filtered_events_df = None
        self._cases_page = 0
        self._evidence_page = 0
        self._events_page = 0
        self._evidence_dirty = False
        self._events_dirty = False
        self._case_search_var.set("")
        self._matched_count_var.set("-")
        self._denominator_var.set("-")
        self._percentage_var.set("-")
        self._matched_events_var.set("-")
        self._unique_activities_var.set("-")
        self._variants_count_var.set("-")
        self._mean_cycle_var.set("-")
        self._median_cycle_var.set("-")
        self._cases_hint_var.set("")
        self._evidence_hint_var.set("")
        self._events_hint_var.set("")
        self._rule_summary_var.set(
            "Configure a general-purpose query above (or choose a preset) and click 'Run Query'."
        )
        if self._cases_tree is not None:
            self._cases_tree.delete(*self._cases_tree.get_children())
        if self._evidence_tree is not None:
            self._evidence_tree.delete(*self._evidence_tree.get_children())
        if self._events_tree is not None:
            self._events_tree.delete(*self._events_tree.get_children())
        self._suite_tree.delete(*self._suite_tree.get_children())

    def _update_control_states(self):
        rule_code = self._label_to_rule.get(self._rule_label_var.get(), "all_cases")
        pos_val = self._position_var.get().strip().lower()
        attr_mode = self._attr_mode_var.get().strip().lower()

        needs_a = rule_code in (
            "contains",
            "not_contains",
            "endpoint",
            "repeated",
            "same_resource",
            "eventually_follows",
            "activity_duration",
        )
        needs_b = (
            rule_code in ("eventually_follows", "activity_duration")
            or (rule_code == "endpoint" and pos_val == "both")
        )
        needs_pos = rule_code == "endpoint"
        needs_min = rule_code in ("repeated", "same_resource")
        needs_lifecycle = rule_code in (
            "contains",
            "not_contains",
            "repeated",
            "same_resource",
            "eventually_follows",
            "activity_duration",
            "lifecycle_filter",
        )
        needs_dates = rule_code == "date_range"
        needs_dur_op = rule_code in ("activity_duration", "case_duration")
        needs_pair_mode = rule_code == "activity_duration"
        needs_pattern = rule_code == "event_activity_filter"
        needs_top_k = rule_code == "top_variants"
        needs_attr = rule_code == "attribute_filter"
        needs_case_sens = (
            rule_code == "event_activity_filter"
            or (rule_code == "attribute_filter" and attr_mode != "numeric_range")
        )

        # ensure case_duration always uses a comparison operator instead of 'none'
        if rule_code == "case_duration" and self._duration_op_var.get() == "none":
            self._duration_op_var.set("<=")

        # when switching to lifecycle filter, move off 'any' if concrete values exist
        if rule_code == "lifecycle_filter" and self._lifecycle_var.get().strip().lower() == "any":
            combo_values = [
                str(val)
                for val in self._lifecycle_combo["values"]
                if str(val).strip().lower() != "any"
            ]
            if combo_values:
                preferred = next(
                    (val for val in combo_values if val.strip().lower() == "complete"),
                    combo_values[0],
                )
                self._lifecycle_var.set(preferred)

        needs_threshold = (
            rule_code == "case_duration"
            or (rule_code == "activity_duration" and self._duration_op_var.get() != "none")
        )

        self._activity_a_combo.configure(state="normal" if needs_a else "disabled")
        self._activity_b_combo.configure(state="normal" if needs_b else "disabled")
        self._position_combo.configure(state="readonly" if needs_pos else "disabled")
        self._min_occ_spin.configure(state="normal" if needs_min else "disabled")
        self._lifecycle_combo.configure(state="normal" if needs_lifecycle else "disabled")
        self._start_date_entry.configure(state="normal" if needs_dates else "disabled")
        self._end_date_entry.configure(state="normal" if needs_dates else "disabled")
        self._date_mode_combo.configure(state="readonly" if needs_dates else "disabled")
        self._tz_mode_combo.configure(state="readonly" if needs_dates else "disabled")
        self._duration_op_combo.configure(state="readonly" if needs_dur_op else "disabled")
        self._threshold_entry.configure(state="normal" if needs_threshold else "disabled")
        self._pair_mode_combo.configure(state="readonly" if needs_pair_mode else "disabled")

        self._pattern_mode_combo.configure(state="readonly" if needs_pattern else "disabled")
        self._pattern_entry.configure(state="normal" if needs_pattern else "disabled")
        self._exclude_check.configure(state="normal" if needs_pattern else "disabled")
        self._case_sens_check.configure(state="normal" if needs_case_sens else "disabled")
        self._top_k_spin.configure(state="normal" if needs_top_k else "disabled")

        self._attr_col_combo.configure(state="normal" if needs_attr else "disabled")
        self._attr_mode_combo.configure(state="readonly" if needs_attr else "disabled")
        self._attr_scope_combo.configure(state="readonly" if needs_attr else "disabled")
        self._attr_min_entry.configure(state="normal" if needs_attr else "disabled")
        self._attr_max_entry.configure(
            state="normal" if (needs_attr and attr_mode == "numeric_range") else "disabled"
        )

    def _run_single_query(self, custom_title=None):
        if self._event_log is None:
            messagebox.showwarning("No Dataset", "Please open an XES event log first.")
            return

        rule_code = self._label_to_rule.get(self._rule_label_var.get(), "all_cases")
        try:
            min_occ = int(self._min_occ_var.get()) if self._min_occ_var.get() else 2
            threshold_val = self._threshold_days_var.get().strip()
            analyzer = AnalysisPresetFactory.build_analyzer(
                rule_type=rule_code,
                activity_a=self._activity_a_var.get().strip(),
                activity_b=self._activity_b_var.get().strip(),
                position=self._position_var.get().strip(),
                min_occurrences=min_occ,
                lifecycle=self._lifecycle_var.get().strip() or "any",
                start_date=self._start_date_var.get().strip(),
                end_date=self._end_date_var.get().strip(),
                date_mode=self._date_mode_var.get().strip(),
                timezone_mode=self._tz_mode_var.get().strip() or "original",
                occurrence_mode=self._pair_mode_var.get().strip(),
                threshold_operator=self._duration_op_var.get().strip(),
                threshold_days=threshold_val if threshold_val else None,
                match_mode=self._pattern_mode_var.get().strip(),
                pattern=self._pattern_var.get().strip(),
                case_sensitive=self._case_sensitive_var.get(),
                exclude_matches=self._exclude_matches_var.get(),
                lifecycle_values=self._lifecycle_var.get().strip(),
                attribute_name=self._attr_col_var.get().strip(),
                attr_match_mode=self._attr_mode_var.get().strip(),
                min_value=self._attr_min_var.get().strip() or None,
                max_value=self._attr_max_var.get().strip() or None,
                expected_value=self._attr_min_var.get().strip(),
                attr_scope=self._attr_scope_var.get().strip(),
                top_k=self._top_k_var.get().strip() or 5,
                custom_title=custom_title,
            )
        except Exception as error:
            messagebox.showerror("Invalid Query", str(error))
            return

        event_log = self._event_log

        def task(report):
            report(f"Running analysis: {analyzer.get_title()}...")
            return analyzer, analyzer.run(event_log)

        def on_done(payload):
            used_analyzer, result = payload
            self._current_analyzer = used_analyzer
            self._display_single_result(result)

        self._app.run_background_task(
            task_function=task,
            on_success=on_done,
        )

    def _load_and_run_preset(self):
        if self._event_log is None:
            messagebox.showwarning("No Dataset", "Please open an XES event log first.")
            return

        preset = self._preset_by_label.get(self._preset_var.get())
        if preset is None:
            return

        available = self._event_log.get_unique_activities()
        resolved_a = AnalysisPresetFactory.resolve_activity_name(preset["activity_a"], available)
        resolved_b = AnalysisPresetFactory.resolve_activity_name(preset["activity_b"], available)

        self._rule_label_var.set(self._rule_to_label[preset["rule_type"]])
        self._activity_a_var.set(resolved_a)
        self._activity_b_var.set(resolved_b)
        self._position_var.set(preset["position"])
        self._min_occ_var.set(str(preset["min_occurrences"]))
        self._lifecycle_var.set(preset["lifecycle"])
        self._update_control_states()

        missing = [
            name
            for name in (resolved_a, resolved_b)
            if name and name not in available
        ]
        if missing:
            messagebox.showinfo(
                "Preset Notice",
                f"The selected FBPM Chapter 11 preset references activity {missing}, "
                f"which does not appear in '{self._event_log.get_file_name()}'.\n\n"
                "The query will still run dynamically (returning 0 matches). "
                "You can pick any activity from the dropdowns to query this dataset instead.",
            )

        self._run_single_query(custom_title=preset["label"])

    def _run_fbpm_suite(self):
        if self._event_log is None:
            messagebox.showwarning("No Dataset", "Please open an XES event log first.")
            return

        event_log = self._event_log
        analyzers = AnalysisPresetFactory.build_fbpm_suite(
            event_log.get_unique_activities()
        )

        def task(report):
            results = []
            for index, analyzer in enumerate(analyzers, start=1):
                report(f"Running suite ({index}/{len(analyzers)}): {analyzer.get_title()}...")
                results.append((analyzer, analyzer.run(event_log)))
            return results

        def on_done(paired_results):
            self._suite_results = paired_results
            self._suite_tree.delete(*self._suite_tree.get_children())
            for idx, (_analyzer, result) in enumerate(paired_results):
                summary = result.to_summary_dict()
                self._suite_tree.insert(
                    "",
                    tk.END,
                    iid=str(idx),
                    values=(
                        summary["Analysis"],
                        f"{summary['Matched Cases']:,}",
                        f"{summary['Total Cases (Denominator)']:,}",
                        f"{summary['Percentage (%)']:.4f}%",
                        f"{summary['Unique Variants']:,}",
                        summary["Mean Duration (days)"],
                        summary["Rule"],
                    ),
                )
            if paired_results:
                self._current_analyzer, first_result = paired_results[0]
                self._display_single_result(first_result)
                self._result_tabs.select(2)
            self._app.set_status(
                f"Completed all {len(paired_results)} FBPM Chapter 11 analyses dynamically."
            )

        self._app.run_background_task(task_function=task, on_success=on_done)

    def _on_suite_row_selected(self, _event):
        selected = self._suite_tree.selection()
        if not selected:
            return
        index = int(selected[0])
        if 0 <= index < len(self._suite_results):
            self._current_analyzer, result = self._suite_results[index]
            self._display_single_result(result)

    def _on_result_tab_changed(self, _event):
        selected_index = self._result_tabs.index(self._result_tabs.select())
        if selected_index == 1 and self._evidence_dirty:
            self._render_evidence_page()
        elif selected_index == 3 and self._events_dirty:
            self._render_filtered_events_page()

    def _display_single_result(self, result):
        self._current_result = result
        self._app.set_latest_analysis_result(result)

        self._matched_count_var.set(f"{result.get_matched_case_count():,}")
        self._denominator_var.set(f"{result.get_total_case_count():,}")
        self._percentage_var.set(f"{result.get_percentage():.4f}%")
        self._matched_events_var.set(f"{result.get_matched_event_count():,}")
        self._unique_activities_var.set(f"{result.get_unique_activity_count():,}")
        self._variants_count_var.set(f"{result.get_unique_variant_count():,}")

        mean_val = result.get_mean_cycle_time_days()
        median_val = result.get_median_cycle_time_days()
        self._mean_cycle_var.set(f"{mean_val:.4f}" if mean_val is not None else "N/A")
        self._median_cycle_var.set(f"{median_val:.4f}" if median_val is not None else "N/A")

        notes_text = " | ".join(result.get_notes())
        duration_label = result.get_duration_metric_label()
        header_line = (
            f"[{result.get_analysis_title()}]  ({duration_label})  Rule: {result.get_rule_description()}"
        )
        self._rule_summary_var.set(
            f"{header_line}\nAudit Notes: {notes_text}" if notes_text else header_line
        )

        self._case_search_var.set("")
        self._cases_page = 0
        self._evidence_page = 0
        self._events_page = 0
        self._filtered_events_df = None
        self._apply_matched_case_search()

        self._evidence_dirty = True
        self._events_dirty = True
        selected_index = self._result_tabs.index(self._result_tabs.select())
        if selected_index == 1:
            self._render_evidence_page()
        elif selected_index == 3:
            self._render_filtered_events_page()

        self._app.set_status(
            f"Finished '{result.get_analysis_title()}': "
            f"{result.get_matched_case_count():,} / {result.get_total_case_count():,} cases, "
            f"{result.get_matched_event_count():,} events, "
            f"{result.get_unique_activity_count():,} activities, "
            f"{result.get_unique_variant_count():,} variants."
        )

    def _build_current_sublog(self):
        if self._event_log is None or self._current_result is None:
            raise ValueError("Run a query first before creating or exporting a sublog.")
        if self._current_analyzer is not None:
            return self._current_analyzer.build_sublog(self._event_log, self._current_result)

        override = self._current_result.get_sublog_override()
        if override is not None:
            return override
        matched_df = self._current_result.get_matched_cases_ref()
        return self._event_log.create_sublog_from_case_ids(
            case_ids=matched_df["case_id"].tolist(),
            label_suffix=self._current_result.get_analysis_title(),
        )

    def _activate_current_sublog(self):
        try:
            sublog = self._build_current_sublog()
        except Exception as error:
            messagebox.showinfo("Sublog Unavailable", str(error))
            return
        self._app.activate_sublog(sublog)

    def _export_sublog_xes(self):
        try:
            sublog = self._build_current_sublog()
        except Exception as error:
            messagebox.showinfo("Sublog Unavailable", str(error))
            return

        output_path = filedialog.asksaveasfilename(
            title="Export Filtered Sublog (.xes or .xes.gz)",
            defaultextension=".xes.gz",
            filetypes=[
                ("Compressed XES (.xes.gz)", "*.xes.gz"),
                ("Plain XES (.xes)", "*.xes"),
            ],
            initialfile="filtered_sublog.xes.gz",
        )
        if not output_path:
            return

        def task(report):
            report("Exporting filtered sublog with PM4Py...")
            return self._xes_exporter.export(sublog, output_path)

        def on_saved(saved_path):
            messagebox.showinfo(
                "Sublog Exported",
                f"Saved {sublog.get_total_cases():,} cases ({sublog.get_total_events():,} events) to:\n{saved_path}",
            )
            self._app.set_status(f"Exported sublog to {saved_path}")

        self._app.run_background_task(task_function=task, on_success=on_saved)

    def _apply_matched_case_search(self):
        if self._current_result is None:
            return

        self._cases_page = 0
        self._filtered_cases_df = self._case_explorer_service.filter_cases_by_query(
            self._current_result.get_matched_cases_ref(),
            self._case_search_var.get(),
        )
        self._render_cases_page()

    def _change_cases_page(self, delta):
        if self._filtered_cases_df is None or self._filtered_cases_df.empty:
            return
        new_page = max(0, min(self._cases_total_pages - 1, self._cases_page + delta))
        if new_page != self._cases_page:
            self._cases_page = new_page
            self._render_cases_page()

    def _render_cases_page(self):
        if self._filtered_cases_df is None:
            return

        columns = (
            list(self._filtered_cases_df.columns)
            if not self._filtered_cases_df.empty
            else ["case_id", "variant_name", "event_count", "duration_days", "start_time", "end_time"]
        )
        display_columns = [
            col for col in columns
            if col not in ("duration_seconds", "variant_trace")
        ]
        self._ensure_cases_treeview(display_columns)

        formatters = {
            "duration_days": lambda value: f"{float(value):.4f}" if value != "" else "",
            "activity_duration_days": lambda value: f"{float(value):.4f}" if value != "" else "",
            "activity_duration_hours": lambda value: f"{float(value):.2f}" if value != "" else "",
            "event_count": lambda value: f"{int(value):,}" if value != "" else "",
        }
        page, total_pages, start_row, end_row, total = self.populate_treeview_page(
            self._cases_tree,
            self._filtered_cases_df,
            display_columns,
            page_index=self._cases_page,
            page_size=self._PAGE_SIZE,
            formatters=formatters,
        )
        self._cases_page = page
        self._cases_total_pages = total_pages
        if total == 0:
            self._cases_hint_var.set("0 matched cases")
        else:
            self._cases_hint_var.set(
                f"Page {page + 1}/{total_pages} ({start_row:,}-{end_row:,} of {total:,})"
            )

    def _change_evidence_page(self, delta):
        if self._current_result is None:
            return
        new_page = max(0, min(self._evidence_total_pages - 1, self._evidence_page + delta))
        if new_page != self._evidence_page:
            self._evidence_page = new_page
            self._render_evidence_page()

    def _render_evidence_page(self):
        if self._current_result is None:
            return

        self._evidence_dirty = False
        evidence_df = self._current_result.get_evidence_ref()
        columns = (
            list(evidence_df.columns)
            if not evidence_df.empty
            else ["case_id", "timestamp", "activity", "lifecycle", "resource"]
        )
        self._ensure_evidence_treeview(columns)
        page, total_pages, start_row, end_row, total = self.populate_treeview_page(
            self._evidence_tree,
            evidence_df,
            columns,
            page_index=self._evidence_page,
            page_size=self._PAGE_SIZE,
        )
        self._evidence_page = page
        self._evidence_total_pages = total_pages
        if total == 0:
            self._evidence_hint_var.set("0 evidence rows")
        else:
            self._evidence_hint_var.set(
                f"Page {page + 1}/{total_pages} ({start_row:,}-{end_row:,} of {total:,})"
            )

    def _ensure_cases_treeview(self, columns):
        if self._cases_tree is not None and list(columns) == self._cases_columns:
            return

        self._cases_columns = list(columns)
        for child in self._cases_table_holder.winfo_children():
            child.destroy()

        headings = [col.replace("_", " ").title() for col in columns]
        container, self._cases_tree = self.create_scrollable_treeview(
            self._cases_table_holder,
            columns=columns,
            headings=headings,
            column_widths=[155 for _ in columns],
        )
        container.grid(row=0, column=0, sticky="nsew")
        self._cases_tree.bind("<Double-1>", lambda _e: self._open_selected_case())

    def _ensure_evidence_treeview(self, columns):
        if self._evidence_tree is not None and list(columns) == self._evidence_columns:
            return

        self._evidence_columns = list(columns)
        for child in self._evidence_holder.winfo_children():
            child.destroy()

        headings = [col.replace("_", " ").title() for col in columns]
        container, self._evidence_tree = self.create_scrollable_treeview(
            self._evidence_holder,
            columns=columns,
            headings=headings,
            column_widths=[160 for _ in columns],
        )
        container.grid(row=0, column=0, sticky="nsew")

    def _change_events_page(self, delta):
        if self._current_result is None:
            return
        new_page = max(0, min(self._events_total_pages - 1, self._events_page + delta))
        if new_page != self._events_page:
            self._events_page = new_page
            self._render_filtered_events_page()

    def _render_filtered_events_page(self):
        if self._current_result is None:
            return

        self._events_dirty = False
        if self._filtered_events_df is None:
            override = self._current_result.get_sublog_override()
            if override is not None:
                source_log = override
                events_df = override.get_dataframe()
            elif self._event_log is not None:
                source_log = self._event_log
                matched_df = self._current_result.get_matched_cases_ref()
                if matched_df.empty:
                    events_df = self._event_log.get_dataframe().iloc[0:0]
                else:
                    matched_ids = set(matched_df["case_id"].astype(str).tolist())
                    case_col = self._event_log.get_case_column()
                    events_df = self._event_log.get_dataframe()[
                        self._event_log.get_dataframe()[case_col].isin(matched_ids)
                    ]
            else:
                source_log = None
                events_df = None

            if events_df is not None and source_log is not None:
                internal_cols = {
                    source_log.get_order_column(),
                    source_log.get_local_timestamp_column(),
                }
                display_cols = [col for col in events_df.columns if col not in internal_cols]
                self._filtered_events_df = events_df[display_cols].reset_index(drop=True)

        if self._filtered_events_df is None or self._filtered_events_df.empty:
            self._events_hint_var.set("0 filtered events")
            if self._events_tree is not None:
                self._events_tree.delete(*self._events_tree.get_children())
            return

        columns = list(self._filtered_events_df.columns)
        self._ensure_events_treeview(columns)
        page, total_pages, start_row, end_row, total = self.populate_treeview_page(
            self._events_tree,
            self._filtered_events_df,
            columns,
            page_index=self._events_page,
            page_size=self._PAGE_SIZE,
        )
        self._events_page = page
        self._events_total_pages = total_pages
        self._events_hint_var.set(
            f"Page {page + 1}/{total_pages} ({start_row:,}-{end_row:,} of {total:,} events)"
        )

    def _ensure_events_treeview(self, columns):
        if self._events_tree is not None and list(columns) == self._events_columns:
            return

        self._events_columns = list(columns)
        for child in self._events_holder.winfo_children():
            child.destroy()

        headings = [col.replace("_", " ").title() for col in columns]
        container, self._events_tree = self.create_scrollable_treeview(
            self._events_holder,
            columns=columns,
            headings=headings,
            column_widths=[145 for _ in columns],
        )
        container.grid(row=0, column=0, sticky="nsew")

    def _open_selected_case(self):
        if self._cases_tree is None:
            return
        selected = self._cases_tree.selection()
        if not selected:
            messagebox.showinfo("Select a Case", "Please select a case row to inspect.")
            return
        values = self._cases_tree.item(selected[0], "values")
        if values:
            self._app.open_case_in_explorer(
                str(values[0]),
                analysis_result=self._current_result,
            )

    def _export_summary_csv(self):
        if self._suite_results:
            data_to_export = [result for _analyzer, result in self._suite_results]
        else:
            data_to_export = self._current_result

        if not data_to_export:
            messagebox.showinfo("Nothing to Export", "Run an analysis before exporting.")
            return

        output_path = filedialog.asksaveasfilename(
            title="Export Analysis Summary CSV",
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile="analysis_summary.csv",
        )
        if not output_path:
            return

        try:
            saved_path = self._summary_exporter.export(data_to_export, output_path)
            messagebox.showinfo("Export Complete", f"Saved summary CSV to:\n{saved_path}")
        except Exception as error:
            messagebox.showerror("Export Failed", str(error))

    def _export_cases_csv(self):
        if self._current_result is None:
            messagebox.showinfo("Nothing to Export", "Run an analysis before exporting cases.")
            return

        output_path = filedialog.asksaveasfilename(
            title="Export Matched Cases CSV",
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile="matched_cases.csv",
        )
        if not output_path:
            return

        try:
            saved_path = self._case_list_exporter.export(self._current_result, output_path)
            messagebox.showinfo("Export Complete", f"Saved matched cases CSV to:\n{saved_path}")
        except Exception as error:
            messagebox.showerror("Export Failed", str(error))
