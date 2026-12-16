# overview panel (F01, F02, F08) styled with a clean Disco-inspired views sidebar
# displays global metrics, activity frequencies, paginated/sortable case durations, variants, and attributes

import tkinter as tk
from tkinter import ttk

from core.case_explorer import CaseExplorerService
from core.log_overview import LogOverviewCalculator
from ui.base_panel import BasePanel
from ui.theme import AppTheme


class OverviewPanel(BasePanel):
    """shows imported xes summary metrics, variants, attributes, activities, and case durations."""

    _PAGE_SIZE = 200
    _SIDEBAR_VIEWS = [
        ("overview", "Global Statistics", "Summary metrics, extremes & log mapping"),
        ("activities", "Activity Frequencies", "Event share & case coverage per activity"),
        ("resources", "Resources", "Event share & case coverage per mapped resource"),
        ("durations", "Case Durations", "Searchable & sortable trace durations"),
        ("variants", "Case Variants", "Unique activity sequences ranked by frequency"),
        ("attributes", "Available Attributes", "Detected XES columns, types & completeness"),
        ("attribute_values", "Attribute Values", "Distinct value frequency table for any column"),
    ]

    # constructor
    def __init__(self, parent, app_controller):
        # attributes
        self._overview_calculator = LogOverviewCalculator()
        self._case_explorer_service = CaseExplorerService()
        self._filtered_cases_df = None
        self._case_page = 0
        self._case_total_pages = 1

        self._variants_df = None
        self._variant_page = 0
        self._variant_total_pages = 1

        self._active_view_key = "overview"
        self._sidebar_buttons = {}
        self._view_frames = {}
        self._resources_dirty = False
        self._attr_values_dirty = False

        self._total_cases_var = tk.StringVar(value="-")
        self._total_events_var = tk.StringVar(value="-")
        self._unique_activities_var = tk.StringVar(value="-")
        self._unique_variants_var = tk.StringVar(value="-")
        self._mean_cycle_var = tk.StringVar(value="-")
        self._median_cycle_var = tk.StringVar(value="-")
        self._view_title_var = tk.StringVar(value="Global Statistics")
        self._view_subtitle_var = tk.StringVar(value="Summary metrics, extremes & log mapping")
        self._meta_info_var = tk.StringVar(
            value="No event log loaded. Click 'Import XES / .GZ...' in the top bar to begin."
        )
        self._case_search_var = tk.StringVar(value="")
        self._case_sort_var = tk.StringVar(value="Original Order")
        self._case_count_hint_var = tk.StringVar(value="")
        self._variant_hint_var = tk.StringVar(value="")
        self._resource_hint_var = tk.StringVar(
            value="Load an event log to inspect resource frequencies."
        )
        self._attr_val_col_var = tk.StringVar(value="")
        self._attr_val_search_var = tk.StringVar(value="")
        self._attr_val_hint_var = tk.StringVar(value="")
        self._attr_val_df = None

        super().__init__(parent, app_controller)

    # getters
    def get_tab_title(self):
        return "Overview"

    # methods
    def _build_ui(self):
        palette = AppTheme.get_palette()
        self.columnconfigure(2, weight=1)
        self.rowconfigure(0, weight=1)

        # left sidebar: Disco-style section selector
        self._sidebar_frame = ttk.Frame(self, style="Sidebar.TFrame", padding=(12, 14), width=220)
        self._sidebar_frame.grid(row=0, column=0, sticky="ns")
        self._sidebar_frame.grid_propagate(False)
        self._sidebar_frame.columnconfigure(0, weight=1)

        ttk.Label(
            self._sidebar_frame,
            text="STATISTICS VIEWS",
            style="SidebarTitle.TLabel",
        ).grid(row=0, column=0, sticky="w", padx=4, pady=(0, 10))

        for idx, (view_key, label, _subtitle) in enumerate(self._SIDEBAR_VIEWS, start=1):
            btn = ttk.Button(
                self._sidebar_frame,
                text=label,
                style="SidebarItem.TButton",
                command=lambda k=view_key: self.select_view(k),
            )
            btn.grid(row=idx, column=0, sticky="ew", pady=3)
            self._sidebar_buttons[view_key] = btn

        # hairline divider between sidebar and stage
        self._sidebar_divider = tk.Frame(self, width=1, bg=palette["BORDER"])
        self._sidebar_divider.grid(row=0, column=1, sticky="ns")

        # right content stage
        stage = ttk.Frame(self, padding=(18, 14))
        stage.grid(row=0, column=2, sticky="nsew")
        stage.columnconfigure(0, weight=1)
        stage.rowconfigure(1, weight=1)

        header_row = ttk.Frame(stage)
        header_row.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        ttk.Label(
            header_row,
            textvariable=self._view_title_var,
            style="SectionHeader.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            header_row,
            textvariable=self._view_subtitle_var,
        ).pack(anchor="w", pady=(2, 0))

        self._stage_stack = ttk.Frame(stage)
        self._stage_stack.grid(row=1, column=0, sticky="nsew")
        self._stage_stack.columnconfigure(0, weight=1)
        self._stage_stack.rowconfigure(0, weight=1)

        # view 1: global statistics (spacious 3x2 KPI grid + metadata card)
        overview_view = ttk.Frame(self._stage_stack)
        overview_view.grid(row=0, column=0, sticky="nsew")
        overview_view.columnconfigure(0, weight=1)

        self._kpi_grid = ttk.Frame(overview_view)
        self._kpi_grid.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        for col_idx in range(3):
            self._kpi_grid.columnconfigure(col_idx, weight=1)

        cards = [
            ("Total Cases", self._total_cases_var),
            ("Total Events", self._total_events_var),
            ("Unique Activities", self._unique_activities_var),
            ("Case Variants", self._unique_variants_var),
            ("Mean Cycle Time (days)", self._mean_cycle_var),
            ("Median Cycle Time (days)", self._median_cycle_var),
        ]
        for idx, (title, variable) in enumerate(cards):
            row_pos = idx // 3
            col_pos = idx % 3
            card = self.create_kpi_card(self._kpi_grid, title, variable)
            card.grid(
                row=row_pos,
                column=col_pos,
                sticky="nsew",
                padx=(0 if col_pos == 0 else 10, 0),
                pady=(0 if row_pos == 0 else 10, 0),
            )

        self._meta_frame = ttk.Labelframe(
            overview_view,
            text="Dataset Status, Longest / Shortest Cases & Attribute Mapping",
            style="Card.TLabelframe",
            padding=(14, 12),
        )
        self._meta_frame.grid(row=1, column=0, sticky="ew")
        ttk.Label(
            self._meta_frame,
            textvariable=self._meta_info_var,
            style="CardText.TLabel",
            justify="left",
            wraplength=920,
        ).pack(anchor="w")
        self._view_frames["overview"] = overview_view

        # view 2: activity frequencies
        activity_view = ttk.Frame(self._stage_stack)
        activity_view.grid(row=0, column=0, sticky="nsew")
        activity_view.rowconfigure(0, weight=1)
        activity_view.columnconfigure(0, weight=1)
        activity_container, self._activity_tree = self.create_scrollable_treeview(
            activity_view,
            columns=("activity", "event_count", "case_count", "event_share_pct", "case_coverage_pct"),
            headings=("Activity Name", "Event Count", "Unique Cases", "Event Share (%)", "Case Coverage (%)"),
            column_widths=(360, 120, 120, 140, 150),
        )
        activity_container.grid(row=0, column=0, sticky="nsew")
        self._view_frames["activities"] = activity_view

        # view 3: paginated case durations with search & sorting
        case_view = ttk.Frame(self._stage_stack)
        case_view.grid(row=0, column=0, sticky="nsew")
        case_view.rowconfigure(1, weight=1)
        case_view.columnconfigure(0, weight=1)

        search_bar = ttk.Frame(case_view, padding=(0, 0, 0, 8))
        search_bar.grid(row=0, column=0, sticky="ew")
        ttk.Label(search_bar, text="Search Case ID:").pack(side="left", padx=(0, 6))
        self._case_search_entry = ttk.Entry(search_bar, textvariable=self._case_search_var, width=24)
        self._case_search_entry.pack(side="left", padx=(0, 6))
        self._case_search_entry.bind("<Return>", lambda _event: self._apply_case_search())
        ttk.Button(
            search_bar,
            text="Filter",
            style="AppSecondary.TButton",
            command=self._apply_case_search,
        ).pack(side="left", padx=(0, 12))

        ttk.Label(search_bar, text="Sort:").pack(side="left", padx=(0, 6))
        self._sort_combo = ttk.Combobox(
            search_bar,
            textvariable=self._case_sort_var,
            values=["Original Order", "Longest First", "Shortest First"],
            state="readonly",
            width=15,
        )
        self._sort_combo.pack(side="left", padx=(0, 10))
        self._sort_combo.bind("<<ComboboxSelected>>", lambda _event: self._apply_case_search())

        self._inspect_case_btn = ttk.Button(
            search_bar,
            text="Inspect Case",
            style="AppPrimary.TButton",
            command=self._inspect_selected_case,
        )
        self._inspect_case_btn.pack(side="left", padx=(0, 10))

        ttk.Button(
            search_bar,
            text="Next >",
            style="AppSecondary.TButton",
            command=lambda: self._change_case_page(1),
        ).pack(side="right")
        ttk.Button(
            search_bar,
            text="< Prev",
            style="AppSecondary.TButton",
            command=lambda: self._change_case_page(-1),
        ).pack(side="right", padx=(0, 6))
        ttk.Label(search_bar, textvariable=self._case_count_hint_var).pack(side="right", padx=(0, 10))

        case_container, self._case_tree = self.create_scrollable_treeview(
            case_view,
            columns=("case_id", "variant_name", "event_count", "duration_days", "start_time", "end_time"),
            headings=("Case ID", "Variant", "Events", "Cycle Time (days)", "Start Timestamp", "End Timestamp"),
            column_widths=(170, 100, 75, 130, 220, 220),
        )
        case_container.grid(row=1, column=0, sticky="nsew")
        self._case_tree.bind("<Double-1>", lambda _event: self._inspect_selected_case())
        self._view_frames["durations"] = case_view

        # view 4: case variants (paginated)
        variant_view = ttk.Frame(self._stage_stack)
        variant_view.grid(row=0, column=0, sticky="nsew")
        variant_view.rowconfigure(1, weight=1)
        variant_view.columnconfigure(0, weight=1)

        variant_bar = ttk.Frame(variant_view, padding=(0, 0, 0, 8))
        variant_bar.grid(row=0, column=0, sticky="ew")
        ttk.Label(
            variant_bar,
            text="Unique activity sequences ranked by frequency.",
        ).pack(side="left")
        ttk.Button(
            variant_bar,
            text="Next >",
            style="AppSecondary.TButton",
            command=lambda: self._change_variant_page(1),
        ).pack(side="right")
        ttk.Button(
            variant_bar,
            text="< Prev",
            style="AppSecondary.TButton",
            command=lambda: self._change_variant_page(-1),
        ).pack(side="right", padx=(0, 6))
        ttk.Label(variant_bar, textvariable=self._variant_hint_var).pack(side="right", padx=(0, 10))

        variant_container, self._variant_tree = self.create_scrollable_treeview(
            variant_view,
            columns=("variant_name", "case_count", "case_share_pct", "mean_duration_days", "variant_trace"),
            headings=("Variant Name", "Cases", "Share (%)", "Mean Cycle (days)", "Activity Sequence"),
            column_widths=(115, 85, 95, 130, 620),
        )
        variant_container.grid(row=1, column=0, sticky="nsew")
        self._view_frames["variants"] = variant_view

        # view 5: available attributes
        attr_view = ttk.Frame(self._stage_stack)
        attr_view.grid(row=0, column=0, sticky="nsew")
        attr_view.rowconfigure(0, weight=1)
        attr_view.columnconfigure(0, weight=1)
        attr_container, self._attr_tree = self.create_scrollable_treeview(
            attr_view,
            columns=("attribute", "dtype", "non_null_count", "missing_pct", "unique_values"),
            headings=("Attribute Column", "Data Type", "Non-Null Rows", "Missing (%)", "Unique Values"),
            column_widths=(280, 180, 130, 120, 130),
        )
        attr_container.grid(row=0, column=0, sticky="nsew")
        self._view_frames["attributes"] = attr_view

        # view 6: resource frequencies
        res_view = ttk.Frame(self._stage_stack)
        res_view.grid(row=0, column=0, sticky="nsew")
        res_view.rowconfigure(1, weight=1)
        res_view.columnconfigure(0, weight=1)
        ttk.Label(
            res_view,
            textvariable=self._resource_hint_var,
            style="Muted.TLabel",
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))
        res_container, self._resource_tree = self.create_scrollable_treeview(
            res_view,
            columns=("resource", "event_count", "case_count", "event_share_pct", "case_coverage_pct"),
            headings=("Resource", "Event Count", "Unique Cases", "Event Share (%)", "Case Coverage (%)"),
            column_widths=(360, 120, 120, 140, 150),
        )
        res_container.grid(row=1, column=0, sticky="nsew")
        self._view_frames["resources"] = res_view

        # view 7: attribute value distribution
        attr_val_view = ttk.Frame(self._stage_stack)
        attr_val_view.grid(row=0, column=0, sticky="nsew")
        attr_val_view.rowconfigure(1, weight=1)
        attr_val_view.columnconfigure(0, weight=1)

        av_bar = ttk.Frame(attr_val_view, padding=(0, 0, 0, 8))
        av_bar.grid(row=0, column=0, sticky="ew")
        ttk.Label(av_bar, text="Attribute Column:").pack(side="left", padx=(0, 6))
        self._attr_val_combo = ttk.Combobox(
            av_bar,
            textvariable=self._attr_val_col_var,
            state="readonly",
            width=26,
        )
        self._attr_val_combo.pack(side="left", padx=(0, 12))
        self._attr_val_combo.bind(
            "<<ComboboxSelected>>",
            lambda _e: self._refresh_attribute_value_dist(),
        )
        ttk.Label(av_bar, text="Search Value:").pack(side="left", padx=(0, 6))
        av_search_entry = ttk.Entry(
            av_bar,
            textvariable=self._attr_val_search_var,
            width=20,
        )
        av_search_entry.pack(side="left", padx=(0, 6))
        av_search_entry.bind("<Return>", lambda _e: self._render_attribute_value_table())
        ttk.Button(
            av_bar,
            text="Filter",
            style="AppSecondary.TButton",
            command=self._render_attribute_value_table,
        ).pack(side="left", padx=(0, 10))
        ttk.Label(av_bar, textvariable=self._attr_val_hint_var, style="Muted.TLabel").pack(side="right")

        av_container, self._attr_val_tree = self.create_scrollable_treeview(
            attr_val_view,
            columns=("value", "event_count", "case_count", "event_share_pct", "case_coverage_pct"),
            headings=("Value", "Event Count", "Unique Cases", "Event Share (%)", "Case Coverage (%)"),
            column_widths=(360, 120, 120, 140, 150),
        )
        av_container.grid(row=1, column=0, sticky="nsew")
        self._view_frames["attribute_values"] = attr_val_view

        self.select_view("overview")

    def select_view(self, view_key):
        """switch the active sidebar section view cleanly and flush lazy views on demand."""
        if view_key not in self._view_frames:
            return
        self._active_view_key = view_key
        for key, label, subtitle in self._SIDEBAR_VIEWS:
            if key == view_key:
                self._view_title_var.set(label)
                self._view_subtitle_var.set(subtitle)
                break
        if view_key == "resources" and self._resources_dirty and self._event_log is not None:
            self._resources_dirty = False
            self._populate_resource_distribution()
        elif view_key == "attribute_values" and self._attr_values_dirty and self._event_log is not None:
            self._attr_values_dirty = False
            self._populate_attribute_value_choices()
        for key, frame in self._view_frames.items():
            if key == view_key:
                frame.grid(row=0, column=0, sticky="nsew")
            else:
                frame.grid_remove()
        self._refresh_sidebar_styles()

    def _refresh_sidebar_styles(self):
        for key, btn in self._sidebar_buttons.items():
            btn.configure(
                style="SidebarItemActive.TButton" if key == self._active_view_key else "SidebarItem.TButton"
            )

    def apply_theme(self, palette=None):
        super().apply_theme(palette)
        active_palette = palette or AppTheme.get_palette()
        self._sidebar_divider.configure(bg=active_palette["BORDER"])
        self._refresh_sidebar_styles()

    def get_callout_hints(self):
        hints = [
            (
                self._sidebar_buttons.get("overview", self._sidebar_frame),
                "Statistics Views",
                "Switch between Global KPIs, Activities, Case Durations, Variants & Attributes.",
                "right",
            )
        ]
        if self._active_view_key == "overview":
            hints.append((
                self._kpi_grid,
                "Summary Metrics",
                "High-level counts and cycle time statistics across the active log.",
                "bottom",
            ))
            hints.append((
                self._meta_frame,
                "Log Extremes & Mapping",
                "Shows time span, shortest/longest cases, and detected XES columns.",
                "bottom",
            ))
        elif self._active_view_key == "durations":
            hints.append((
                self._sort_combo,
                "Search & Sort Cases",
                "Filter by Case ID or sort Longest/Shortest first, then inspect any trace.",
                "bottom",
            ))
            hints.append((
                self._inspect_case_btn,
                "Inspect Case",
                "Opens the selected case in the Case Explorer view.",
                "bottom",
            ))
        elif self._active_view_key == "activities":
            hints.append((
                self._activity_tree,
                "Activity Frequencies",
                "Event volume, share %, and case coverage for each distinct activity.",
                "top",
            ))
        elif self._active_view_key == "variants":
            hints.append((
                self._variant_tree,
                "Case Variants",
                "Unique activity sequences ordered from most common to rarest.",
                "top",
            ))
        elif self._active_view_key == "attributes":
            hints.append((
                self._attr_tree,
                "Detected Attributes",
                "Every XES column found in the log with completeness and unique counts.",
                "top",
            ))
        elif self._active_view_key == "resources":
            hints.append((
                self._resource_tree,
                "Resource Frequencies",
                "Workload distribution across resources (use 'Column Map...' if your log uses org:group).",
                "top",
            ))
        elif self._active_view_key == "attribute_values":
            hints.append((
                self._attr_val_combo,
                "Inspect Any Column",
                "Pick any event/case attribute to view all value frequencies and missing counts.",
                "bottom",
            ))
        return hints

    def on_log_loaded(self, event_log):
        self._event_log = event_log
        self._case_search_var.set("")
        self._case_page = 0
        self._variant_page = 0

        cached = event_log.get_cached_overview()
        if cached is not None and len(cached) == 4:
            summary, activity_df, attribute_df, variants_df = cached
        elif cached is not None and len(cached) == 3:
            summary, activity_df, attribute_df = cached
            variants_df = self._overview_calculator.build_variants_table(event_log)
        else:
            summary = self._overview_calculator.build_summary(event_log)
            activity_df = self._overview_calculator.build_activity_frequency_table(event_log)
            attribute_df = self._overview_calculator.build_attribute_info_table(event_log)
            variants_df = self._overview_calculator.build_variants_table(event_log)

        self._variants_df = variants_df

        self._total_cases_var.set(f"{summary['total_cases']:,}")
        self._total_events_var.set(f"{summary['total_events']:,}")
        self._unique_activities_var.set(f"{summary['unique_activities']:,}")
        self._unique_variants_var.set(f"{summary.get('unique_variants', 0):,}")
        self._mean_cycle_var.set(f"{summary['mean_cycle_time_days']:.4f}")
        self._median_cycle_var.set(f"{summary['median_cycle_time_days']:.4f}")

        lifecycle_status = (
            f"Detected ({summary['lifecycle_column']})"
            if summary["has_lifecycle"]
            else "Not present"
        )
        resource_status = (
            f"Detected ({summary['resource_column']})"
            if summary["has_resource"]
            else "Not present"
        )

        longest_case = summary.get("longest_case")
        shortest_case = summary.get("shortest_case")
        extremes_line = ""
        if longest_case and shortest_case:
            extremes_line = (
                f"\nLongest Case: '{longest_case['case_id']}' ({longest_case['duration_days']:.4f} days, "
                f"{longest_case['variant_name']})   |   "
                f"Shortest Case: '{shortest_case['case_id']}' ({shortest_case['duration_days']:.4f} days, "
                f"{shortest_case['variant_name']})"
            )

        self._meta_info_var.set(
            f"File: {summary['file_name']}   |   "
            f"Time Range: {summary['start_timestamp']}  ->  {summary['end_timestamp']}\n"
            f"Mapping: case='{summary['case_column']}', activity='{summary['activity_column']}', "
            f"timestamp='{summary['timestamp_column']}'   |   "
            f"Lifecycle: {lifecycle_status}   |   Resource: {resource_status}   |   "
            f"Dropped Invalid Rows: {summary['dropped_rows']:,}"
            f"{extremes_line}"
        )

        self.populate_treeview(
            self._activity_tree,
            activity_df,
            ["activity", "event_count", "case_count", "event_share_pct", "case_coverage_pct"],
            max_rows=500,
            formatters={
                "event_count": lambda value: f"{int(value):,}",
                "case_count": lambda value: f"{int(value):,}",
                "event_share_pct": lambda value: f"{float(value):.2f}%",
                "case_coverage_pct": lambda value: f"{float(value):.2f}%",
            },
        )
        self.populate_treeview(
            self._attr_tree,
            attribute_df,
            ["attribute", "dtype", "non_null_count", "missing_pct", "unique_values"],
            max_rows=300,
            formatters={
                "non_null_count": lambda value: f"{int(value):,}",
                "missing_pct": lambda value: f"{float(value):.2f}%",
                "unique_values": lambda value: f"{int(value):,}",
            },
        )
        self._render_variant_page()
        self._apply_case_search()
        self._resources_dirty = True
        self._attr_values_dirty = True
        if self._active_view_key == "resources":
            self._resources_dirty = False
            self._populate_resource_distribution()
        elif self._active_view_key == "attribute_values":
            self._attr_values_dirty = False
            self._populate_attribute_value_choices()

    def reset_view(self):
        self._case_search_var.set("")
        self._case_sort_var.set("Original Order")
        self._attr_val_search_var.set("")
        self._case_page = 0
        self._variant_page = 0
        if self._event_log is not None:
            self._apply_case_search()
            self._render_attribute_value_table()

    def _populate_resource_distribution(self):
        if self._event_log is None:
            return
        if not self._event_log.has_resource():
            self._resource_hint_var.set(
                "No resource column is mapped in this log. Click 'Column Map...' in the sub-header to map e.g. 'org:group'."
            )
            self._resource_tree.delete(*self._resource_tree.get_children())
            return

        res_col = self._event_log.get_resource_column()
        resource_df = self._overview_calculator.build_resource_frequency_table(self._event_log)
        self._resource_hint_var.set(
            f"Mapped resource column: '{res_col}' ({len(resource_df):,} distinct value(s))"
        )
        self.populate_treeview(
            self._resource_tree,
            resource_df,
            ["resource", "event_count", "case_count", "event_share_pct", "case_coverage_pct"],
            max_rows=500,
            formatters={
                "event_count": lambda value: f"{int(value):,}",
                "case_count": lambda value: f"{int(value):,}",
                "event_share_pct": lambda value: f"{float(value):.2f}%",
                "case_coverage_pct": lambda value: f"{float(value):.2f}%",
            },
        )

    def _populate_attribute_value_choices(self):
        if self._event_log is None:
            return
        cols = self._event_log.get_available_columns()
        self._attr_val_combo.configure(values=cols)
        current = self._attr_val_col_var.get()
        if not current or current not in cols:
            default_col = self._event_log.get_activity_column()
            if default_col not in cols and cols:
                default_col = cols[0]
            self._attr_val_col_var.set(default_col or "")
        self._refresh_attribute_value_dist()

    def _refresh_attribute_value_dist(self):
        if self._event_log is None:
            return
        col_name = self._attr_val_col_var.get().strip()
        if not col_name:
            self._attr_val_df = None
            self._attr_val_tree.delete(*self._attr_val_tree.get_children())
            self._attr_val_hint_var.set("")
            return

        dist_df, total_unique = self._overview_calculator.build_attribute_value_distribution(
            self._event_log,
            col_name,
        )
        self._attr_val_df = dist_df
        self._attr_val_total_unique = total_unique
        self._render_attribute_value_table()

    def _render_attribute_value_table(self):
        if self._attr_val_df is None:
            self._attr_val_tree.delete(*self._attr_val_tree.get_children())
            return

        df = self._attr_val_df
        query = self._attr_val_search_var.get().strip().lower()
        if query and not df.empty:
            df = df[df["value"].astype(str).str.lower().str.contains(query, regex=False)]

        self.populate_treeview(
            self._attr_val_tree,
            df,
            ["value", "event_count", "case_count", "event_share_pct", "case_coverage_pct"],
            max_rows=500,
            formatters={
                "event_count": lambda value: f"{int(value):,}",
                "case_count": lambda value: f"{int(value):,}",
                "event_share_pct": lambda value: f"{float(value):.2f}%",
                "case_coverage_pct": lambda value: f"{float(value):.2f}%",
            },
        )
        total_unique = getattr(self, "_attr_val_total_unique", len(self._attr_val_df))
        if query:
            self._attr_val_hint_var.set(f"{len(df):,} matching of {total_unique:,} unique value(s)")
        else:
            self._attr_val_hint_var.set(f"{total_unique:,} unique value(s)")

    def _apply_case_search(self):
        if self._event_log is None:
            return

        self._case_page = 0
        filtered_df = self._case_explorer_service.filter_cases_by_query(
            self._event_log.get_case_durations_ref(),
            self._case_search_var.get(),
        )
        sort_mode = self._case_sort_var.get()
        if not filtered_df.empty:
            if sort_mode == "Longest First":
                filtered_df = filtered_df.sort_values(
                    by=["duration_seconds", "case_id"],
                    ascending=[False, True],
                ).reset_index(drop=True)
            elif sort_mode == "Shortest First":
                filtered_df = filtered_df.sort_values(
                    by=["duration_seconds", "case_id"],
                    ascending=[True, True],
                ).reset_index(drop=True)

        self._filtered_cases_df = filtered_df
        self._render_case_page()

    def _change_case_page(self, delta):
        if self._filtered_cases_df is None or self._filtered_cases_df.empty:
            return
        new_page = max(0, min(self._case_total_pages - 1, self._case_page + delta))
        if new_page != self._case_page:
            self._case_page = new_page
            self._render_case_page()

    def _render_case_page(self):
        page, total_pages, start_row, end_row, total = self.populate_treeview_page(
            self._case_tree,
            self._filtered_cases_df,
            ["case_id", "variant_name", "event_count", "duration_days", "start_time", "end_time"],
            page_index=self._case_page,
            page_size=self._PAGE_SIZE,
            formatters={
                "event_count": lambda value: f"{int(value):,}",
                "duration_days": lambda value: f"{float(value):.4f}",
            },
        )
        self._case_page = page
        self._case_total_pages = total_pages
        if total == 0:
            self._case_count_hint_var.set("0 matching cases")
        else:
            self._case_count_hint_var.set(
                f"Page {page + 1}/{total_pages} ({start_row:,}-{end_row:,} of {total:,})"
            )

    def _change_variant_page(self, delta):
        if self._variants_df is None or self._variants_df.empty:
            return
        new_page = max(0, min(self._variant_total_pages - 1, self._variant_page + delta))
        if new_page != self._variant_page:
            self._variant_page = new_page
            self._render_variant_page()

    def _render_variant_page(self):
        page, total_pages, start_row, end_row, total = self.populate_treeview_page(
            self._variant_tree,
            self._variants_df,
            ["variant_name", "case_count", "case_share_pct", "mean_duration_days", "variant_trace"],
            page_index=self._variant_page,
            page_size=self._PAGE_SIZE,
            formatters={
                "case_count": lambda value: f"{int(value):,}",
                "case_share_pct": lambda value: f"{float(value):.2f}%",
                "mean_duration_days": lambda value: f"{float(value):.4f}",
            },
        )
        self._variant_page = page
        self._variant_total_pages = total_pages
        if total == 0:
            self._variant_hint_var.set("0 variants")
        else:
            self._variant_hint_var.set(
                f"Page {page + 1}/{total_pages} ({start_row:,}-{end_row:,} of {total:,})"
            )

    def _inspect_selected_case(self):
        selected_items = self._case_tree.selection()
        if not selected_items:
            return
        values = self._case_tree.item(selected_items[0], "values")
        if values:
            self._app.open_case_in_explorer(str(values[0]), analysis_result=None)
