# interactive Help & User Guide dialog window for Pebble
# displays structured tutorials for every workflow alongside the active visual theme

import tkinter as tk
from tkinter import ttk

from ui.theme import AppTheme


class HelpDialog(tk.Toplevel):
    """two-pane guide & tutorial window explaining Pebble workflows."""

    _TOPICS = [
        (
            "getting_started",
            "Getting Started",
            "Welcome to Pebble",
            [
                ("Overview", "Pebble is a general-purpose desktop process mining application built on PM4Py. It works with any standard .xes or compressed .xes.gz event log."),
                ("Quick Workflow", (
                    "1. Click 'Import XES / .GZ...' in the top bar and pick any event log file.\n"
                    "2. Explore activity counts, durations, and variants in Overview.\n"
                    "3. Slice traces or events in Filter & Query, or promote a filter as the Active Log.\n"
                    "4. Inspect individual ordered traces in Cases.\n"
                    "5. Discover Petri nets and compare Alpha, Heuristics, and Inductive miners in Discovery."
                )),
                ("Page Hints (?) vs Help", (
                    "• Click the '?' button in the top-right bar anytime to pop up floating arrows pointing directly to controls on the current page.\n"
                    "• Click 'Help' to open this full workflow guide."
                )),
            ],
        ),
        (
            "overview",
            "1. Overview & Statistics",
            "Exploring Your Loaded Log",
            [
                ("Statistics Views Sidebar", (
                    "Use the left sidebar in Overview to focus on one clean table at a time:\n"
                    "• Global Statistics: Total cases, events, unique activities, variants, cycle times, and shortest/longest case extremes.\n"
                    "• Activity Frequencies: Event counts, share %, and case coverage %.\n"
                    "• Case Durations: Searchable, sortable (Original / Longest / Shortest), paginated case table.\n"
                    "• Case Variants: Distinct activity sequences ranked by frequency.\n"
                    "• Available Attributes: All XES columns, types, and completeness %."
                )),
                ("Jump Straight to a Case", "Double-click any row in Case Durations (or select it and click 'Inspect Case') to open its step-by-step trace in Cases."),
            ],
        ),
        (
            "filtering",
            "2. Filter & Query Rules",
            "Filtering Cases, Events & Attributes",
            [
                ("Context-Aware Rule Builder", "Selecting a Rule Type in the left sidebar automatically shows only the parameters needed for that rule."),
                ("Case & Pattern Rules", (
                    "• Contains / Does Not Contain Activity: Include or exclude cases with an activity.\n"
                    "• Endpoint Activity (First / Last / Both): Filter by start activity, end activity, or both.\n"
                    "• Repeated / Same Resource: Find rework (N+ occurrences, optionally by the same resource).\n"
                    "• Eventually Follows (A -> B): Non-adjacent sequence pattern within traces.\n"
                    "• Date / Timeframe Filter: Filter in Original log timezone or UTC across events, cases_with_events, cases_starting, or cases_contained.\n"
                    "• Event Activity Filter: Trim individual events matching prefix, contains, suffix, or exact text.\n"
                    "• Lifecycle Filter: Keep selected lifecycle:transition values and see which activities disappeared.\n"
                    "• Attribute Filter: Filter any column by inclusive numeric range, equals, or contains.\n"
                    "• Top-K Frequent Variants: Retain cases from the top K variants."
                )),
                ("Chaining & Exporting", "Click 'Use as Active Log' to chain additional filters or run Process Discovery strictly on the filtered sublog. Click 'Restore Log' in the top bar to return to the full dataset."),
            ],
        ),
        (
            "cases",
            "3. Case Explorer",
            "Inspecting Individual Traces",
            [
                ("Source Switcher", "Toggle between 'All Cases' in the active log or 'Latest Analysis Cases' from your most recent Filter & Query run."),
                ("Trace & Evidence Highlighting", "Steps matching your latest rule (such as endpoints or A -> B evidence pairs) are highlighted automatically in the ordered trace table and summarized in the evidence box below."),
            ],
        ),
        (
            "discovery",
            "4. Process Discovery",
            "Discovering & Comparing Miners",
            [
                ("Single Miner vs Compare All 3", (
                    "• Pick Alpha Miner, Heuristics Miner (dependency threshold), or Inductive Miner (noise threshold) and run Step 1 (Discovery) + Step 2 (Evaluation).\n"
                    "• Or click 'Compare All 3 Miners' to build a side-by-side table of Places, Visible/Silent transitions, Arcs, Soundness, Fitness, Precision, Generalization, and Simplicity."
                )),
                ("Navigating Petri Nets", "Scroll/pinch with a trackpad or mouse wheel (or use Zoom In / Out / Fit) and drag anywhere on the canvas to pan. Export models as PNG, SVG, or Metrics CSV."),
            ],
        ),
        (
            "performance",
            "5. Fast Eval & Cool Mode",
            "Keeping Large Logs Fast & Laptop Cool",
            [
                ("Fast Eval (cooler)", (
                    "Checked by default on Discovery:\n"
                    "• Fitness & Generalization share a single token-based replay pass instead of replaying twice.\n"
                    "• Quality metrics sample up to 1,000 evenly spaced cases on large logs (while Discovery still runs on 100% of the active log).\n"
                    "• Precision replay is skipped automatically on unsound models so Alpha/Heuristics models don't burn CPU until timeout."
                )),
                ("Inductive Miner Noise Threshold", "Compare All 3 Miners defaults to Inductive Miner noise_threshold = 0.2 (IMf) to produce cleaner, faster Petri nets on noisy real-world logs. Set it to 0.0 manually if you want strict Inductive Miner."),
                ("Exact 100% Evaluation", "Uncheck 'Fast Eval (cooler)' and increase Timeout (s) whenever you need exact precision/fitness across every single trace in a large dataset."),
            ],
        ),
    ]

    # constructor
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Pebble Help & User Guide")
        self.geometry("920x580")
        self.minsize(720, 440)

        self._active_topic_key = self._TOPICS[0][0]
        self._topic_buttons = {}
        self._topic_lookup = {key: (label, heading, sections) for key, label, heading, sections in self._TOPICS}

        self._heading_var = tk.StringVar(value="")

        self._build_ui()
        self.select_topic(self._active_topic_key)
        self._center_over_parent(parent)

    # methods
    def _build_ui(self):
        palette = AppTheme.get_palette()
        self.configure(bg=palette["BG_APP"])
        self.columnconfigure(2, weight=1)
        self.rowconfigure(0, weight=1)

        # left sidebar
        sidebar = ttk.Frame(self, style="Sidebar.TFrame", padding=(12, 14), width=230)
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)
        sidebar.columnconfigure(0, weight=1)

        ttk.Label(sidebar, text="GUIDE TOPICS", style="SidebarTitle.TLabel").grid(
            row=0, column=0, sticky="w", padx=4, pady=(0, 10)
        )

        for idx, (key, label, _h, _s) in enumerate(self._TOPICS, start=1):
            btn = ttk.Button(
                sidebar,
                text=label,
                style="SidebarItem.TButton",
                command=lambda target=key: self.select_topic(target),
            )
            btn.grid(row=idx, column=0, sticky="ew", pady=3)
            self._topic_buttons[key] = btn

        divider = tk.Frame(self, width=1, bg=palette["BORDER"])
        divider.grid(row=0, column=1, sticky="ns")

        # right content pane
        right = ttk.Frame(self, padding=(18, 16))
        right.grid(row=0, column=2, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        ttk.Label(
            right,
            textvariable=self._heading_var,
            style="SectionHeader.TLabel",
        ).grid(row=0, column=0, sticky="w", pady=(0, 10))

        card = ttk.Frame(right, style="KpiCard.TFrame", padding=12)
        card.configure(borderwidth=1, relief="solid")
        card.grid(row=1, column=0, sticky="nsew")
        card.rowconfigure(0, weight=1)
        card.columnconfigure(0, weight=1)

        self._body_text = tk.Text(
            card,
            wrap="word",
            font=(AppTheme.FONT_FAMILY, 10),
            bg=palette["BG_CARD"],
            fg=palette["TEXT_PRIMARY"],
            relief="flat",
            padx=6,
            pady=4,
            spacing2=3,
        )
        scroll = ttk.Scrollbar(card, orient="vertical", command=self._body_text.yview)
        self._body_text.configure(yscrollcommand=scroll.set)
        self._body_text.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

        self._body_text.tag_configure(
            "section",
            foreground=palette["ACCENT"],
            font=(AppTheme.FONT_FAMILY, 11, "bold"),
            spacing1=8,
            spacing3=3,
        )
        self._body_text.tag_configure(
            "body",
            foreground=palette["TEXT_PRIMARY"],
            font=(AppTheme.FONT_FAMILY, 10),
            spacing3=8,
        )

        footer = ttk.Frame(right, padding=(0, 12, 0, 0))
        footer.grid(row=2, column=0, sticky="ew")
        ttk.Button(
            footer,
            text="Close",
            style="AppPrimary.TButton",
            command=self.destroy,
        ).pack(side="right")

    def select_topic(self, topic_key):
        """display the chosen guide section and update sidebar highlight."""
        if topic_key not in self._topic_lookup:
            return
        self._active_topic_key = topic_key
        _label, heading, sections = self._topic_lookup[topic_key]
        self._heading_var.set(heading)

        for key, btn in self._topic_buttons.items():
            btn.configure(
                style="SidebarItemActive.TButton" if key == topic_key else "SidebarItem.TButton"
            )

        self._body_text.configure(state="normal")
        self._body_text.delete("1.0", tk.END)
        for sec_title, sec_body in sections:
            self._body_text.insert(tk.END, f"{sec_title}\n", "section")
            self._body_text.insert(tk.END, f"{sec_body}\n", "body")
        self._body_text.configure(state="disabled")

    def _center_over_parent(self, parent):
        try:
            self.update_idletasks()
            pw = parent.winfo_width()
            ph = parent.winfo_height()
            if pw > 100 and ph > 100:
                px = parent.winfo_rootx() + (pw - 920) // 2
                py = parent.winfo_rooty() + (ph - 580) // 2
                self.geometry(f"+{max(20, px)}+{max(20, py)}")
        except tk.TclError:
            pass
