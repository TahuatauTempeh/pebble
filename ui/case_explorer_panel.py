# case explorer panel (F07): lets users search paginated cases and inspect
# full ordered event traces in O(1) time without UI freezes

import tkinter as tk
from tkinter import ttk

from core.case_explorer import CaseExplorerService
from ui.base_panel import BasePanel
from ui.theme import AppTheme


class CaseExplorerPanel(BasePanel):
    """interactive trace inspector for any case in the loaded log or latest analysis."""

    _PAGE_SIZE = 200

    # constructor
    def __init__(self, parent, app_controller):
        # attributes
        self._explorer_service = CaseExplorerService()
        self._active_analysis = None
        self._filtered_cases_df = None
        self._current_page = 0
        self._total_pages = 1
        self._selected_variant_name = None
        self._variant_rows_df = None
        self._variant_page = 0
        self._variant_total_pages = 1

        self._source_mode_var = tk.StringVar(value="all")
        self._search_var = tk.StringVar(value="")
        self._case_header_var = tk.StringVar(
            value="Select a case on the left to inspect its ordered event trace."
        )
        self._evidence_header_var = tk.StringVar(value="No active analysis evidence.")
        self._list_hint_var = tk.StringVar(value="")
        self._variant_hint_var = tk.StringVar(value="")

        super().__init__(parent, app_controller)

    # getters
    def get_tab_title(self):
        return "Cases"

    # methods
    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        paned = ttk.Panedwindow(self, orient="horizontal")
        paned.grid(row=0, column=0, sticky="nsew", padx=14, pady=12)

        # left pane 1: variant drilldown filter
        variant_frame = ttk.Labelframe(
            paned,
            text="Variants",
            style="Card.TLabelframe",
            padding=10,
        )
        variant_frame.rowconfigure(0, weight=1)
        variant_frame.columnconfigure(0, weight=1)

        var_container, self._variant_tree = self.create_scrollable_treeview(
            variant_frame,
            columns=("variant_name", "case_count"),
            headings=("Variant", "Cases"),
            column_widths=(125, 65),
        )
        var_container.grid(row=0, column=0, sticky="nsew")
        self._variant_tree.bind("<<TreeviewSelect>>", self._on_variant_selected)

        var_pager = ttk.Frame(variant_frame, style="Card.TFrame")
        var_pager.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        ttk.Label(
            var_pager,
            textvariable=self._variant_hint_var,
            style="Muted.TLabel",
        ).pack(side="left")
        ttk.Button(
            var_pager,
            text=">",
            style="Secondary.TButton",
            width=3,
            command=lambda: self._change_variant_page(1),
        ).pack(side="right")
        ttk.Button(
            var_pager,
            text="<",
            style="Secondary.TButton",
            width=3,
            command=lambda: self._change_variant_page(-1),
        ).pack(side="right", padx=(0, 4))

        # middle pane: paginated searchable case list
        left_frame = ttk.Labelframe(
            paned,
            text="Cases",
            style="Card.TLabelframe",
            padding=10,
        )
        left_frame.rowconfigure(2, weight=1)
        left_frame.columnconfigure(0, weight=1)

        self._mode_bar = ttk.Frame(left_frame, style="Card.TFrame")
        self._mode_bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Radiobutton(
            self._mode_bar,
            text="All Cases",
            variable=self._source_mode_var,
            value="all",
            command=self._refresh_case_list,
        ).pack(side="left", padx=(0, 8))
        ttk.Radiobutton(
            self._mode_bar,
            text="Latest Analysis Cases",
            variable=self._source_mode_var,
            value="analysis",
            command=self._refresh_case_list,
        ).pack(side="left")

        search_bar = ttk.Frame(left_frame, style="Card.TFrame")
        search_bar.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        search_bar.columnconfigure(0, weight=1)
        search_entry = ttk.Entry(search_bar, textvariable=self._search_var)
        search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        search_entry.bind("<Return>", lambda _e: self._refresh_case_list())
        self._search_btn = ttk.Button(
            search_bar,
            text="Search",
            style="Secondary.TButton",
            command=self._refresh_case_list,
        )
        self._search_btn.grid(row=0, column=1)

        list_container, self._case_list_tree = self.create_scrollable_treeview(
            left_frame,
            columns=("case_id", "event_count", "duration_days"),
            headings=("Case ID", "Events", "Days"),
            column_widths=(150, 65, 80),
        )
        list_container.grid(row=2, column=0, sticky="nsew")
        self._case_list_tree.bind("<<TreeviewSelect>>", self._on_case_selected)

        # footer pagination bar
        pager_bar = ttk.Frame(left_frame, style="Card.TFrame")
        pager_bar.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        ttk.Label(
            pager_bar,
            textvariable=self._list_hint_var,
            style="Muted.TLabel",
        ).pack(side="left")
        ttk.Button(
            pager_bar,
            text=">",
            style="Secondary.TButton",
            width=3,
            command=lambda: self._change_page(1),
        ).pack(side="right")
        ttk.Button(
            pager_bar,
            text="<",
            style="Secondary.TButton",
            width=3,
            command=lambda: self._change_page(-1),
        ).pack(side="right", padx=(0, 4))

        # right pane: case trace & evidence
        right_frame = ttk.Frame(paned)
        right_frame.columnconfigure(0, weight=1)
        right_frame.rowconfigure(1, weight=3)
        right_frame.rowconfigure(2, weight=1)

        header_card = ttk.Frame(right_frame, style="KpiCard.TFrame", padding=(14, 10))
        header_card.configure(borderwidth=1, relief="solid")
        header_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(
            header_card,
            textvariable=self._case_header_var,
            style="CardText.TLabel",
            justify="left",
            wraplength=760,
        ).pack(anchor="w")

        trace_card = ttk.Labelframe(
            right_frame,
            text="Ordered Event Trace (Timestamp + Original Tie-Break Order)",
            style="Card.TLabelframe",
            padding=8,
        )
        trace_card.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
        trace_card.rowconfigure(0, weight=1)
        trace_card.columnconfigure(0, weight=1)

        trace_container, self._trace_tree = self.create_scrollable_treeview(
            trace_card,
            columns=("step", "timestamp", "activity", "lifecycle", "resource"),
            headings=("Step", "Timestamp (UTC)", "Activity", "Lifecycle", "Resource"),
            column_widths=(55, 220, 260, 110, 140),
        )
        trace_container.grid(row=0, column=0, sticky="nsew")
        palette = AppTheme.get_palette()
        self._trace_tree.tag_configure("evidence", background=palette["EVIDENCE_BG"])

        evidence_card = ttk.Labelframe(
            right_frame,
            text="Analysis Evidence for Selected Case",
            style="Card.TLabelframe",
            padding=10,
        )
        evidence_card.grid(row=2, column=0, sticky="nsew")
        evidence_card.rowconfigure(1, weight=1)
        evidence_card.columnconfigure(0, weight=1)

        ttk.Label(
            evidence_card,
            textvariable=self._evidence_header_var,
            style="Muted.TLabel",
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))

        self._evidence_text = tk.Text(
            evidence_card,
            height=5,
            wrap="word",
            font=("Menlo", 9),
            bg=palette["BG_SUBTLE"],
            fg=palette["TEXT_PRIMARY"],
            relief="flat",
        )
        self._evidence_text.grid(row=1, column=0, sticky="nsew")
        self._evidence_text.configure(state="disabled")

        paned.add(variant_frame, weight=1)
        paned.add(left_frame, weight=1)
        paned.add(right_frame, weight=3)

    def apply_theme(self, palette=None):
        super().apply_theme(palette)
        active_palette = palette or AppTheme.get_palette()
        self._trace_tree.tag_configure("evidence", background=active_palette["EVIDENCE_BG"])
        self._evidence_text.configure(
            bg=active_palette["BG_SUBTLE"],
            fg=active_palette["TEXT_PRIMARY"],
        )

    def get_callout_hints(self):
        return [
            (
                self._variant_tree,
                "Variant Drilldown",
                "Click Complete Log or any Variant to filter the Cases list by trace sequence.",
                "right",
            ),
            (
                self._mode_bar,
                "Case Source",
                "Browse every case in the active log or only cases from your latest query.",
                "right",
            ),
            (
                self._search_btn,
                "Search Case ID",
                "Filter the case list by typing a full or partial Case ID.",
                "right",
            ),
            (
                self._trace_tree,
                "Ordered Event Trace",
                "Step-by-step trace of the selected case; matching evidence rows are highlighted.",
                "left",
            ),
        ]

    def on_log_loaded(self, event_log):
        self._event_log = event_log
        self._active_analysis = None
        self._selected_variant_name = None
        self._source_mode_var.set("all")
        self._search_var.set("")
        self._current_page = 0
        self._variant_page = 0
        self.reset_view()
        self._refresh_variant_list()
        self._refresh_case_list()

    def reset_view(self):
        self._case_header_var.set(
            "Select a case on the left to inspect its ordered event trace."
        )
        self._evidence_header_var.set("No active analysis evidence.")
        self._trace_tree.delete(*self._trace_tree.get_children())
        self._set_evidence_text("")

    def set_analysis_context(self, analysis_result):
        """store the latest AnalysisResult so the user can filter to its matched cases."""
        self._active_analysis = analysis_result
        if self._source_mode_var.get() == "analysis" and self._event_log is not None:
            self._refresh_case_list()

    def inspect_case(self, case_id, analysis_result=None):
        """display the trace and optional analysis evidence for a specific case_id."""
        if self._event_log is None:
            return

        if analysis_result is not None:
            self._active_analysis = analysis_result
            self._selected_variant_name = None
            self._source_mode_var.set("analysis")
            self._search_var.set(str(case_id))
            self._refresh_case_list()

        self._show_case_details(str(case_id))

    def _refresh_variant_list(self):
        if self._event_log is None:
            self._variant_rows_df = None
            self._variant_tree.delete(*self._variant_tree.get_children())
            self._variant_hint_var.set("")
            return

        import pandas as pd

        variants_df = self._event_log.get_variants_summary_ref()
        complete_row = pd.DataFrame([
            {
                "variant_name": "Complete Log",
                "case_count": self._event_log.get_total_cases(),
            }
        ])
        if variants_df is not None and not variants_df.empty:
            self._variant_rows_df = pd.concat(
                [complete_row, variants_df[["variant_name", "case_count"]]],
                ignore_index=True,
            )
        else:
            self._variant_rows_df = complete_row
        self._variant_page = 0
        self._render_variant_page()

    def _change_variant_page(self, delta):
        if self._variant_rows_df is None or self._variant_rows_df.empty:
            return
        new_page = max(0, min(self._variant_total_pages - 1, self._variant_page + delta))
        if new_page != self._variant_page:
            self._variant_page = new_page
            self._render_variant_page()

    def _render_variant_page(self):
        page, total_pages, start_row, end_row, total = self.populate_treeview_page(
            self._variant_tree,
            self._variant_rows_df,
            ["variant_name", "case_count"],
            page_index=self._variant_page,
            page_size=self._PAGE_SIZE,
            formatters={"case_count": lambda value: f"{int(value):,}"},
        )
        self._variant_page = page
        self._variant_total_pages = total_pages
        if total == 0:
            self._variant_hint_var.set("0 variants")
        else:
            self._variant_hint_var.set(f"{page + 1}/{total_pages} ({total:,})")

    def _on_variant_selected(self, _event):
        selected = self._variant_tree.selection()
        if not selected:
            return
        values = self._variant_tree.item(selected[0], "values")
        if not values:
            return
        chosen = str(values[0])
        self._selected_variant_name = None if chosen == "Complete Log" else chosen
        self._refresh_case_list()

    def _refresh_case_list(self):
        if self._event_log is None:
            return

        if self._source_mode_var.get() == "analysis" and self._active_analysis is not None:
            source_df = self._active_analysis.get_matched_cases_ref()
        else:
            source_df = self._event_log.get_case_durations_ref()

        if (
            self._selected_variant_name is not None
            and not source_df.empty
            and "variant_name" in source_df.columns
        ):
            source_df = source_df[source_df["variant_name"] == self._selected_variant_name]

        self._current_page = 0
        self._filtered_cases_df = self._explorer_service.filter_cases_by_query(
            source_df,
            self._search_var.get(),
        )
        self._render_case_list_page()

    def _change_page(self, delta):
        if self._filtered_cases_df is None or self._filtered_cases_df.empty:
            return
        new_page = max(0, min(self._total_pages - 1, self._current_page + delta))
        if new_page != self._current_page:
            self._current_page = new_page
            self._render_case_list_page()

    def _render_case_list_page(self):
        page, total_pages, start_row, end_row, total = self.populate_treeview_page(
            self._case_list_tree,
            self._filtered_cases_df,
            ["case_id", "event_count", "duration_days"],
            page_index=self._current_page,
            page_size=self._PAGE_SIZE,
            formatters={
                "event_count": lambda value: f"{int(value):,}",
                "duration_days": lambda value: f"{float(value):.3f}",
            },
        )
        self._current_page = page
        self._total_pages = total_pages
        if total == 0:
            self._list_hint_var.set("0 cases")
        else:
            self._list_hint_var.set(
                f"Page {page + 1}/{total_pages} ({start_row:,}-{end_row:,} of {total:,})"
            )

    def _on_case_selected(self, _event):
        selected = self._case_list_tree.selection()
        if not selected:
            return
        values = self._case_list_tree.item(selected[0], "values")
        if values:
            self._show_case_details(str(values[0]))

    def _show_case_details(self, case_id):
        summary = self._explorer_service.get_case_summary(self._event_log, case_id)
        if summary is None:
            self._case_header_var.set(f"Case '{case_id}' was not found in the active log.")
            self._trace_tree.delete(*self._trace_tree.get_children())
            self._set_evidence_text("")
            return

        self._case_header_var.set(
            f"Case ID: {summary['case_id']}   |   Variant: {summary.get('variant_name', '-')}   |   "
            f"Events: {summary['event_count']:,}   |   "
            f"Cycle Time: {summary['duration_days']:.4f} days ({summary['duration_hours']:.2f} hours)\n"
            f"Start: {summary['start_time']}   ->   End: {summary['end_time']}"
        )

        trace_df = self._explorer_service.get_case_trace(self._event_log, case_id)
        evidence_df = self._explorer_service.get_evidence_for_case(
            self._active_analysis,
            case_id,
        )

        highlight_steps = set()
        highlight_timestamps = set()
        if not evidence_df.empty:
            if "first_step" in evidence_df.columns:
                highlight_steps.update(int(x) for x in evidence_df["first_step"].dropna())
            if "second_step" in evidence_df.columns:
                highlight_steps.update(int(x) for x in evidence_df["second_step"].dropna())
            if "timestamp" in evidence_df.columns:
                highlight_timestamps.update(str(x) for x in evidence_df["timestamp"].dropna())

        self._trace_tree.delete(*self._trace_tree.get_children())
        steps = trace_df["step"].tolist()
        timestamps = trace_df["timestamp"].tolist()
        activities = trace_df["activity"].tolist()
        lifecycles = trace_df["lifecycle"].tolist()
        resources = trace_df["resource"].tolist()

        for row_idx, (step, ts, act, lc, res) in enumerate(zip(steps, timestamps, activities, lifecycles, resources)):
            is_evidence = (int(step) in highlight_steps) or (str(ts) in highlight_timestamps)
            tags = ("evidence",) if is_evidence else ("evenrow" if row_idx % 2 == 0 else "oddrow",)
            self._trace_tree.insert("", tk.END, values=(step, ts, act, lc, res), tags=tags)

        if self._active_analysis is None:
            self._evidence_header_var.set("No active analysis selected.")
            self._set_evidence_text("Run a query in Tab 2 to inspect matching evidence here.")
        elif evidence_df.empty:
            self._evidence_header_var.set(
                f"Active Analysis: {self._active_analysis.get_analysis_title()}"
            )
            self._set_evidence_text("No specific event evidence rows recorded for this case.")
        else:
            self._evidence_header_var.set(
                f"Active Analysis: {self._active_analysis.get_analysis_title()} "
                f"({len(evidence_df)} evidence row(s); highlighted in yellow above)"
            )
            self._set_evidence_text(evidence_df.to_string(index=False))

    def _set_evidence_text(self, content):
        self._evidence_text.configure(state="normal")
        self._evidence_text.delete("1.0", tk.END)
        self._evidence_text.insert("1.0", content)
        self._evidence_text.configure(state="disabled")
