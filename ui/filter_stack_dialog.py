# modal dialog for inspecting, reordering, saving (.json), and loading FilterStack pipelines

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core.filter_stack import FilterStack
from ui.theme import AppTheme


class FilterStackDialog(tk.Toplevel):
    """dialog letting users edit, reorder, save, load, and apply a FilterStack."""

    # constructor
    def __init__(self, parent, filter_stack, on_apply_callback):
        super().__init__(parent)
        self.title("Pebble — Filter Stack Pipeline")
        self.geometry("760x480")
        self.minsize(620, 380)
        self.transient(parent)

        # attributes
        self._working_stack = filter_stack.clone()
        self._on_apply_callback = on_apply_callback
        self._detail_var = tk.StringVar(value="Select a filter step above to inspect its parameters.")

        self._build_ui()
        self._refresh_list()
        self.grab_set()

    # methods
    def _build_ui(self):
        palette = AppTheme.get_palette()
        self.configure(bg=palette["BG_APP"])
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        header = ttk.Frame(self, padding=(16, 12, 16, 6))
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text="Active Filter Stack (Applied Top -> Bottom)", style="SectionHeader.TLabel").pack(
            anchor="w"
        )
        ttk.Label(
            header,
            text="Each rule filters the output of the step above it. Save recipes to JSON for fast exam or presentation demos.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        body = ttk.Frame(self, padding=(16, 6))
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        list_card = ttk.Frame(body, style="KpiCard.TFrame", padding=8)
        list_card.configure(borderwidth=1, relief="solid")
        list_card.grid(row=0, column=0, sticky="nsew")
        list_card.columnconfigure(0, weight=1)
        list_card.rowconfigure(0, weight=1)

        self._listbox = tk.Listbox(
            list_card,
            font=(AppTheme.FONT_FAMILY, 10),
            bg=palette["BG_CARD"],
            fg=palette["TEXT_PRIMARY"],
            selectbackground=palette["ACCENT_PRIMARY"],
            selectforeground="white",
            activestyle="none",
            borderwidth=0,
            highlightthickness=0,
        )
        self._listbox.grid(row=0, column=0, sticky="nsew")
        self._listbox.bind("<<ListboxSelect>>", self._on_select_step)

        scroll = ttk.Scrollbar(list_card, orient="vertical", command=self._listbox.yview)
        self._listbox.configure(yscrollcommand=scroll.set)
        scroll.grid(row=0, column=1, sticky="ns")

        side_btns = ttk.Frame(body, padding=(10, 0, 0, 0))
        side_btns.grid(row=0, column=1, sticky="ns")

        ttk.Button(
            side_btns,
            text="Move Up",
            style="AppSecondary.TButton",
            command=self._move_up,
        ).pack(fill="x", pady=(0, 6))
        ttk.Button(
            side_btns,
            text="Move Down",
            style="AppSecondary.TButton",
            command=self._move_down,
        ).pack(fill="x", pady=(0, 6))
        ttk.Button(
            side_btns,
            text="Remove Step",
            style="AppSecondary.TButton",
            command=self._remove_selected,
        ).pack(fill="x", pady=(0, 6))
        ttk.Button(
            side_btns,
            text="Clear All",
            style="AppSecondary.TButton",
            command=self._clear_all,
        ).pack(fill="x", pady=(0, 14))

        ttk.Button(
            side_btns,
            text="Load JSON...",
            style="AppSecondary.TButton",
            command=self._load_json,
        ).pack(fill="x", pady=(0, 6))
        ttk.Button(
            side_btns,
            text="Save JSON...",
            style="AppSecondary.TButton",
            command=self._save_json,
        ).pack(fill="x")

        detail_card = ttk.Frame(self, style="KpiCard.TFrame", padding=(12, 8))
        detail_card.configure(borderwidth=1, relief="solid")
        detail_card.grid(row=2, column=0, sticky="ew", padx=16, pady=(6, 8))
        ttk.Label(
            detail_card,
            textvariable=self._detail_var,
            style="CardText.TLabel",
            wraplength=700,
            justify="left",
        ).pack(anchor="w")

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
            text="Apply Stack",
            style="AppPrimary.TButton",
            command=self._apply_and_close,
        ).pack(side="right", padx=(0, 8))

    def _refresh_list(self, select_idx=None):
        self._listbox.delete(0, tk.END)
        steps = self._working_stack.get_steps()
        if not steps:
            self._listbox.insert(tk.END, "(Empty stack — Original Event Log will be active)")
            self._detail_var.set("Add rules from 'Filter & Query' -> 'Add to Stack', or load a saved JSON stack.")
            return

        for idx, step in enumerate(steps, start=1):
            self._listbox.insert(tk.END, f"{idx}. [{step.get_rule_type()}]  {step.get_label()}")

        if select_idx is not None and 0 <= select_idx < len(steps):
            self._listbox.selection_set(select_idx)
            self._listbox.see(select_idx)
            self._show_step_detail(select_idx)

    def _selected_index(self):
        if self._working_stack.is_empty():
            return None
        selection = self._listbox.curselection()
        if not selection:
            return None
        return int(selection[0])

    def _on_select_step(self, _event):
        idx = self._selected_index()
        if idx is not None:
            self._show_step_detail(idx)

    def _show_step_detail(self, idx):
        steps = self._working_stack.get_steps()
        if 0 <= idx < len(steps):
            step = steps[idx]
            non_empty_params = {
                k: v for k, v in step.get_params().items()
                if v not in (None, "", "none", False)
            }
            self._detail_var.set(
                f"Rule: {step.get_rule_type()}  |  Parameters: {non_empty_params or 'defaults'}"
            )

    def _move_up(self):
        idx = self._selected_index()
        if idx is not None:
            new_idx = self._working_stack.move_up(idx)
            self._refresh_list(select_idx=new_idx)

    def _move_down(self):
        idx = self._selected_index()
        if idx is not None:
            new_idx = self._working_stack.move_down(idx)
            self._refresh_list(select_idx=new_idx)

    def _remove_selected(self):
        idx = self._selected_index()
        if idx is not None:
            self._working_stack.remove_step(idx)
            remaining = self._working_stack.get_step_count()
            self._refresh_list(select_idx=min(idx, remaining - 1) if remaining else None)

    def _clear_all(self):
        self._working_stack.clear()
        self._refresh_list()

    def _save_json(self):
        if self._working_stack.is_empty():
            messagebox.showinfo("Empty Stack", "Add at least one filter step before saving.")
            return
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Save Filter Stack (.json)",
            defaultextension=".json",
            filetypes=[("JSON Files", "*.json")],
            initialfile="pebble_filter_stack.json",
        )
        if not path:
            return
        try:
            self._working_stack.save_to_file(path)
            messagebox.showinfo("Saved", f"Filter stack saved to:\n{path}", parent=self)
        except Exception as error:
            messagebox.showerror("Save Failed", str(error), parent=self)

    def _load_json(self):
        path = filedialog.askopenfilename(
            parent=self,
            title="Load Filter Stack (.json)",
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")],
        )
        if not path:
            return
        try:
            loaded = FilterStack.load_from_file(path)
            self._working_stack = loaded
            self._refresh_list(select_idx=0 if not loaded.is_empty() else None)
        except Exception as error:
            messagebox.showerror("Load Failed", str(error), parent=self)

    def _apply_and_close(self):
        callback = self._on_apply_callback
        stack_copy = self._working_stack.clone()
        self.destroy()
        callback(stack_copy)
