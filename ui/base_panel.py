# abstract base panel for every workspace view in Pebble
# enables ProcessMiningApp to manage views and theme switches polymorphically

from abc import ABC, abstractmethod
import tkinter as tk
from tkinter import ttk

from ui.theme import AppTheme


class BasePanel(ttk.Frame, ABC):
    """abstract base class shared by all workspace panels in the gui."""

    # constructor
    def __init__(self, parent, app_controller):
        super().__init__(parent)
        # attributes
        self._app = app_controller
        self._event_log = None
        self._tracked_treeviews = []

        self._build_ui()

    # getters
    @abstractmethod
    def get_tab_title(self):
        """return the label displayed for this workspace view."""

    def get_event_log(self):
        return self._event_log

    # methods
    @abstractmethod
    def _build_ui(self):
        """construct and lay out all child widgets for this panel."""

    @abstractmethod
    def on_log_loaded(self, event_log):
        """refresh the panel whenever a new EventLogData is imported."""

    @abstractmethod
    def reset_view(self):
        """reset filters and displayed results without unloading the dataset."""

    def get_callout_hints(self):
        """return context-aware (widget, title, description, preferred_side) hints."""
        return []

    def apply_theme(self, palette=None):
        """update dynamic widget tags and non-ttk surfaces when the theme changes."""
        active_palette = palette or AppTheme.get_palette()
        for tree in self._tracked_treeviews:
            try:
                if tree.winfo_exists():
                    self.configure_treeview_zebra(tree, active_palette)
            except tk.TclError:
                pass

    # shared ui helpers
    @staticmethod
    def create_kpi_card(parent, title_text, value_var):
        """build a soft white/surface metric card with a title label and dynamic value."""
        card_frame = ttk.Frame(parent, style="KpiCard.TFrame", padding=(14, 10))
        card_frame.configure(borderwidth=1, relief="solid")

        title_label = ttk.Label(card_frame, text=title_text, style="CardTitle.TLabel")
        title_label.pack(anchor="w")

        value_label = ttk.Label(card_frame, textvariable=value_var, style="KpiValue.TLabel")
        value_label.pack(anchor="w", pady=(3, 0))
        return card_frame

    @staticmethod
    def configure_treeview_zebra(tree, palette=None):
        """apply subtle alternating row shading matching the active theme."""
        active_palette = palette or AppTheme.get_palette()
        tree.tag_configure("evenrow", background=active_palette["BG_CARD"])
        tree.tag_configure("oddrow", background=active_palette["ZEBRA_ROW"])

    def register_treeview(self, tree):
        """track a treeview so theme switches automatically refresh its zebra tags."""
        self.configure_treeview_zebra(tree)
        if tree not in self._tracked_treeviews:
            self._tracked_treeviews.append(tree)
        return tree

    def create_scrollable_treeview(self, parent, columns, headings, column_widths=None):
        """create a ttk.Treeview paired with vertical/horizontal scrollbars and zebra tags."""
        container = ttk.Frame(parent)
        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)

        tree = ttk.Treeview(
            container,
            columns=columns,
            show="headings",
            selectmode="browse",
        )
        for index, col_key in enumerate(columns):
            heading_text = headings[index] if index < len(headings) else col_key
            width = column_widths[index] if column_widths and index < len(column_widths) else 130
            tree.heading(col_key, text=heading_text)
            tree.column(col_key, width=width, minwidth=60, anchor="w")

        self.register_treeview(tree)

        v_scroll = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
        h_scroll = ttk.Scrollbar(container, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)

        tree.grid(row=0, column=0, sticky="nsew")
        v_scroll.grid(row=0, column=1, sticky="ns")
        h_scroll.grid(row=1, column=0, sticky="ew")

        return container, tree

    @staticmethod
    def populate_treeview(tree, dataframe, column_keys, max_rows=200, formatters=None):
        """replace all items in a treeview from a pandas dataframe (capped for ui speed)."""
        tree.delete(*tree.get_children())
        if dataframe is None or dataframe.empty:
            return 0, 0

        total_rows = len(dataframe)
        display_df = dataframe.iloc[:max_rows]
        formatters = formatters or {}

        columns_data = [
            display_df[col_key].tolist() if col_key in display_df.columns else [""] * len(display_df)
            for col_key in column_keys
        ]
        for row_idx in range(len(display_df)):
            values = []
            for col_idx, col_key in enumerate(column_keys):
                raw_val = columns_data[col_idx][row_idx]
                if col_key in formatters:
                    values.append(formatters[col_key](raw_val))
                else:
                    values.append("" if raw_val is None else str(raw_val))
            row_tag = "evenrow" if row_idx % 2 == 0 else "oddrow"
            tree.insert("", tk.END, values=values, tags=(row_tag,))

        return len(display_df), total_rows

    @staticmethod
    def populate_treeview_page(
        tree,
        dataframe,
        column_keys,
        page_index=0,
        page_size=200,
        formatters=None,
    ):
        """render one lightweight page of rows into a treeview.

        returns (clamped_page, total_pages, start_row, end_row, total_rows).
        """
        tree.delete(*tree.get_children())
        if dataframe is None or dataframe.empty:
            return 0, 1, 0, 0, 0

        total_rows = len(dataframe)
        total_pages = max(1, (total_rows + page_size - 1) // page_size)
        clamped_page = max(0, min(page_index, total_pages - 1))

        start_idx = clamped_page * page_size
        end_idx = min(start_idx + page_size, total_rows)
        page_df = dataframe.iloc[start_idx:end_idx]
        formatters = formatters or {}

        columns_data = [
            page_df[col_key].tolist() if col_key in page_df.columns else [""] * len(page_df)
            for col_key in column_keys
        ]
        for row_idx in range(len(page_df)):
            values = []
            for col_idx, col_key in enumerate(column_keys):
                raw_val = columns_data[col_idx][row_idx]
                if col_key in formatters:
                    values.append(formatters[col_key](raw_val))
                else:
                    values.append("" if raw_val is None else str(raw_val))
            row_tag = "evenrow" if row_idx % 2 == 0 else "oddrow"
            tree.insert("", tk.END, values=values, tags=(row_tag,))

        return clamped_page, total_pages, start_idx + 1, end_idx, total_rows
