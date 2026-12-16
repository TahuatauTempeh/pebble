# modal dialog for custom XES column role mapping (Case ID, Activity, Timestamp, Lifecycle, Resource)

import tkinter as tk
from tkinter import messagebox, ttk

from ui.theme import AppTheme


class ColumnMappingDialog(tk.Toplevel):
    """lets users remap Case, Activity, Timestamp, Lifecycle, and Resource columns cleanly."""

    # constructor
    def __init__(self, parent, event_log, on_apply_callback):
        super().__init__(parent)
        self.title("Pebble — Column Role Mapping")
        self.geometry("760x470")
        self.minsize(640, 380)
        self.transient(parent)

        # attributes
        self._event_log = event_log
        self._on_apply_callback = on_apply_callback
        columns = event_log.get_available_columns()
        optional_columns = ["(none)"] + columns

        self._case_var = tk.StringVar(value=event_log.get_case_column())
        self._activity_var = tk.StringVar(value=event_log.get_activity_column())
        self._timestamp_var = tk.StringVar(value=event_log.get_timestamp_column())
        self._lifecycle_var = tk.StringVar(value=event_log.get_lifecycle_column() or "(none)")
        self._resource_var = tk.StringVar(value=event_log.get_resource_column() or "(none)")

        self._required_choices = columns
        self._optional_choices = optional_columns

        self._build_ui()
        self.grab_set()

    # methods
    def _build_ui(self):
        palette = AppTheme.get_palette()
        self.configure(bg=palette["BG_APP"])
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        header = ttk.Frame(self, padding=(16, 12, 16, 6))
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text="Map Event Log Columns", style="SectionHeader.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="Useful when an XES log stores resources in 'org:group' (e.g. Sepsis) or uses custom attribute names.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        form_card = ttk.Labelframe(
            self,
            text="Column Assignments",
            style="Card.TLabelframe",
            padding=(14, 10),
        )
        form_card.grid(row=1, column=0, sticky="ew", padx=16, pady=6)
        form_card.columnconfigure(1, weight=1)
        form_card.columnconfigure(3, weight=1)

        fields = [
            (0, 0, "Case ID (required):", self._case_var, self._required_choices),
            (0, 2, "Activity (required):", self._activity_var, self._required_choices),
            (1, 0, "Timestamp (required):", self._timestamp_var, self._required_choices),
            (1, 2, "Lifecycle (optional):", self._lifecycle_var, self._optional_choices),
            (2, 0, "Resource (optional):", self._resource_var, self._optional_choices),
        ]
        for row_idx, col_idx, label, var, choices in fields:
            ttk.Label(form_card, text=label, style="CardText.TLabel").grid(
                row=row_idx, column=col_idx, sticky="w", padx=(0, 8), pady=5
            )
            ttk.Combobox(
                form_card,
                textvariable=var,
                values=choices,
                state="readonly",
            ).grid(
                row=row_idx,
                column=col_idx + 1,
                sticky="ew",
                padx=(0, 14 if col_idx == 0 else 0),
                pady=5,
            )

        preview_card = ttk.Labelframe(
            self,
            text="Sample Rows Preview (First 8 Events)",
            style="Card.TLabelframe",
            padding=8,
        )
        preview_card.grid(row=2, column=0, sticky="nsew", padx=16, pady=(6, 8))
        preview_card.rowconfigure(0, weight=1)
        preview_card.columnconfigure(0, weight=1)

        preview_cols = self._required_choices[:8]
        tree = ttk.Treeview(preview_card, columns=preview_cols, show="headings", height=7)
        for col in preview_cols:
            tree.heading(col, text=col)
            tree.column(col, width=120, minwidth=70, anchor="w")

        sample_df = self._event_log.get_dataframe().iloc[:8]
        for _idx, row in sample_df.iterrows():
            tree.insert(
                "",
                tk.END,
                values=["" if row[c] is None else str(row[c]) for c in preview_cols],
            )

        v_scroll = ttk.Scrollbar(preview_card, orient="vertical", command=tree.yview)
        h_scroll = ttk.Scrollbar(preview_card, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        v_scroll.grid(row=0, column=1, sticky="ns")
        h_scroll.grid(row=1, column=0, sticky="ew")

        footer = ttk.Frame(self, padding=(16, 4, 16, 14))
        footer.grid(row=3, column=0, sticky="ew")
        ttk.Button(
            footer,
            text="Cancel",
            style="AppSecondary.TButton",
            command=self.destroy,
        ).pack(side="right")
        ttk.Button(
            footer,
            text="Apply Mapping",
            style="AppPrimary.TButton",
            command=self._apply,
        ).pack(side="right", padx=(0, 8))

    def _apply(self):
        case_col = self._case_var.get().strip()
        act_col = self._activity_var.get().strip()
        ts_col = self._timestamp_var.get().strip()
        if not case_col or not act_col or not ts_col:
            messagebox.showwarning(
                "Invalid Mapping",
                "Case ID, Activity, and Timestamp columns are all required.",
                parent=self,
            )
            return

        lifecycle_col = self._lifecycle_var.get().strip()
        resource_col = self._resource_var.get().strip()
        payload = {
            "case_column": case_col,
            "activity_column": act_col,
            "timestamp_column": ts_col,
            "lifecycle_column": None if lifecycle_col == "(none)" else lifecycle_col,
            "resource_column": None if resource_col == "(none)" else resource_col,
        }
        callback = self._on_apply_callback
        self.destroy()
        callback(payload)
