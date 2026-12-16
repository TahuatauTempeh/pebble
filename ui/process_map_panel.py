# disco-style directly-follows graph (dfg) process map workspace panel
# provides frequency and performance overlays, activity/path sliders, zoom/pan, and png/svg export

import os
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from core.process_map import ProcessMapBuilder, ProcessMapRendererFactory
from ui.base_panel import BasePanel
from ui.theme import AppTheme


class ProcessMapPanel(BasePanel):
    """interactive Disco-style Directly-Follows Graph viewer with Activity and Path sliders."""

    _METRIC_OPTIONS = [
        ("Absolute Frequency", "frequency_abs"),
        ("Case Frequency", "frequency_case"),
        ("Performance (Mean)", "perf_mean"),
        ("Performance (Median)", "perf_median"),
        ("Performance (Min)", "perf_min"),
        ("Performance (Max)", "perf_max"),
        ("Performance (Total)", "perf_total"),
    ]

    # constructor
    def __init__(self, parent, app_controller):
        # attributes
        self._builder = ProcessMapBuilder()
        self._label_to_metric = {label: code for label, code in self._METRIC_OPTIONS}

        self._current_map_data = None
        self._cache = {}
        self._temp_files = []
        self._pil_image = None
        self._tk_photo = None
        self._zoom_level = 1.0
        self._zoom_redraw_job = None
        self._hq_redraw_job = None
        self._pending_zoom_anchor = None

        self._metric_label_var = tk.StringVar(value=self._METRIC_OPTIONS[0][0])
        self._activity_pct_var = tk.IntVar(value=100)
        self._path_pct_var = tk.IntVar(value=20)
        self._activity_pct_text_var = tk.StringVar(value="100%")
        self._path_pct_text_var = tk.StringVar(value="20%")
        self._layout_dir_var = tk.StringVar(value="Left-to-Right (LR)")
        self._renderer_var = tk.StringVar(value="Auto")
        self._summary_var = tk.StringVar(
            value="Load an XES event log to explore the Directly-Follows Process Map."
        )
        self._zoom_label_var = tk.StringVar(value="100%")

        super().__init__(parent, app_controller)

    # getters
    def get_tab_title(self):
        return "Map"

    def get_current_map_data(self):
        return self._current_map_data

    # methods
    def _build_ui(self):
        palette = AppTheme.get_palette()
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        # row 0: controls card
        control_card = ttk.Labelframe(
            self,
            text="Process Map Controls (Directly-Follows Graph)",
            style="Card.TLabelframe",
            padding=(14, 10),
        )
        control_card.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 8))

        row1 = ttk.Frame(control_card, style="Card.TFrame")
        row1.pack(fill="x", pady=(0, 8))

        ttk.Label(row1, text="Overlay Metric:", style="CardText.TLabel").pack(side="left", padx=(0, 6))
        self._metric_combo = ttk.Combobox(
            row1,
            textvariable=self._metric_label_var,
            values=[label for label, _code in self._METRIC_OPTIONS],
            state="readonly",
            width=22,
        )
        self._metric_combo.pack(side="left", padx=(0, 12))
        self._metric_combo.bind("<<ComboboxSelected>>", lambda _e: self._rebuild_map())

        ttk.Label(row1, text="Layout:", style="CardText.TLabel").pack(side="left", padx=(0, 6))
        self._layout_combo = ttk.Combobox(
            row1,
            textvariable=self._layout_dir_var,
            values=["Left-to-Right (LR)", "Top-to-Bottom (TB)"],
            state="readonly",
            width=18,
        )
        self._layout_combo.pack(side="left", padx=(0, 12))
        self._layout_combo.bind("<<ComboboxSelected>>", lambda _e: self._rebuild_map())

        ttk.Label(row1, text="Renderer:", style="CardText.TLabel").pack(side="left", padx=(0, 6))
        self._renderer_combo = ttk.Combobox(
            row1,
            textvariable=self._renderer_var,
            values=["Auto", "Graphviz", "Built-in Layered"],
            state="readonly",
            width=16,
        )
        self._renderer_combo.pack(side="left", padx=(0, 14))
        self._renderer_combo.bind("<<ComboboxSelected>>", lambda _e: self._rebuild_map())

        self._refresh_btn = ttk.Button(
            row1,
            text="Refresh Map",
            style="Primary.TButton",
            command=self._rebuild_map,
        )
        self._refresh_btn.pack(side="left", padx=(0, 8))

        ttk.Button(
            row1,
            text="Export PNG",
            style="Secondary.TButton",
            command=lambda: self._export_map("png"),
        ).pack(side="left", padx=(0, 6))

        ttk.Button(
            row1,
            text="Export SVG",
            style="Secondary.TButton",
            command=lambda: self._export_map("svg"),
        ).pack(side="left")

        # row 2 of controls: Disco-style Activities & Paths sliders
        row2 = ttk.Frame(control_card, style="Card.TFrame")
        row2.pack(fill="x")
        row2.columnconfigure(1, weight=1)
        row2.columnconfigure(4, weight=1)

        ttk.Label(row2, text="Activities:", style="CardTitle.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 6)
        )
        self._activity_scale = ttk.Scale(
            row2,
            from_=10,
            to=100,
            orient="horizontal",
            variable=self._activity_pct_var,
            command=lambda _v: self._on_slider_drag(),
        )
        self._activity_scale.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        self._activity_scale.bind("<ButtonRelease-1>", lambda _e: self._rebuild_map())
        ttk.Label(
            row2,
            textvariable=self._activity_pct_text_var,
            style="CardText.TLabel",
            width=5,
        ).grid(row=0, column=2, sticky="w", padx=(0, 20))

        ttk.Label(row2, text="Paths:", style="CardTitle.TLabel").grid(
            row=0, column=3, sticky="w", padx=(0, 6)
        )
        self._path_scale = ttk.Scale(
            row2,
            from_=5,
            to=100,
            orient="horizontal",
            variable=self._path_pct_var,
            command=lambda _v: self._on_slider_drag(),
        )
        self._path_scale.grid(row=0, column=4, sticky="ew", padx=(0, 6))
        self._path_scale.bind("<ButtonRelease-1>", lambda _e: self._rebuild_map())
        ttk.Label(
            row2,
            textvariable=self._path_pct_text_var,
            style="CardText.TLabel",
            width=5,
        ).grid(row=0, column=5, sticky="w")

        # row 1: summary strip
        summary_card = ttk.Frame(self, style="KpiCard.TFrame", padding=(14, 9))
        summary_card.configure(borderwidth=1, relief="solid")
        summary_card.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 8))
        ttk.Label(
            summary_card,
            textvariable=self._summary_var,
            style="CardText.TLabel",
            justify="left",
            wraplength=1120,
        ).pack(anchor="w")

        # row 2: interactive zoom/pan viewer
        viewer_frame = ttk.Frame(self, style="KpiCard.TFrame", padding=8)
        viewer_frame.configure(borderwidth=1, relief="solid")
        viewer_frame.grid(row=2, column=0, sticky="nsew", padx=14, pady=(0, 12))
        viewer_frame.rowconfigure(1, weight=1)
        viewer_frame.columnconfigure(0, weight=1)

        zoom_bar = ttk.Frame(viewer_frame, style="Card.TFrame")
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
            text="Scroll / Trackpad to zoom  •  Drag to pan  •  Sliders only hide sparse items cleanly",
            style="Muted.TLabel",
        ).pack(side="right")

        canvas_holder = ttk.Frame(viewer_frame)
        canvas_holder.grid(row=1, column=0, sticky="nsew")
        canvas_holder.rowconfigure(0, weight=1)
        canvas_holder.columnconfigure(0, weight=1)

        self._canvas = tk.Canvas(
            canvas_holder,
            bg="white",
            highlightthickness=1,
            highlightbackground=palette["BORDER"],
        )
        v_scroll = ttk.Scrollbar(canvas_holder, orient="vertical", command=self._canvas.yview)
        h_scroll = ttk.Scrollbar(canvas_holder, orient="horizontal", command=self._canvas.xview)
        self._canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)

        self._canvas.grid(row=0, column=0, sticky="nsew")
        v_scroll.grid(row=0, column=1, sticky="ns")
        h_scroll.grid(row=1, column=0, sticky="ew")

        self._canvas.bind("<ButtonPress-1>", lambda e: self._canvas.scan_mark(e.x, e.y))
        self._canvas.bind("<B1-Motion>", lambda e: self._canvas.scan_dragto(e.x, e.y, gain=1))
        self._canvas.bind("<MouseWheel>", self._on_mouse_wheel)
        self._canvas.bind("<Button-4>", lambda e: self._zoom_at_point(1.12, e.x, e.y))
        self._canvas.bind("<Button-5>", lambda e: self._zoom_at_point(1 / 1.12, e.x, e.y))
        try:
            self._canvas.bind("<Magnify>", self._on_trackpad_magnify)
        except tk.TclError:
            pass

    def apply_theme(self, palette=None):
        super().apply_theme(palette)
        active_palette = palette or AppTheme.get_palette()
        self._canvas.configure(highlightbackground=active_palette["BORDER"])

    def get_callout_hints(self):
        return [
            (
                self._metric_combo,
                "Frequency & Performance",
                "Switch between Absolute/Case counts or Mean/Median/Min/Max/Total durations.",
                "bottom",
            ),
            (
                self._activity_scale,
                "Activities & Paths Sliders",
                "Simplify complex spaghetti logs without changing the active dataset.",
                "bottom",
            ),
            (
                self._canvas,
                "Interactive Process Map",
                "Scroll/pinch to zoom toward the cursor or click-drag anywhere to pan.",
                "top",
            ),
        ]

    def on_log_loaded(self, event_log):
        self._event_log = event_log
        self._clear_cache()
        self._rebuild_map()

    def reset_view(self):
        self._cancel_zoom_jobs()
        self._clear_cache()
        self._current_map_data = None
        self._pil_image = None
        self._tk_photo = None
        self._canvas.delete("all")
        self._zoom_label_var.set("100%")
        self._summary_var.set("Load an XES event log to explore the Directly-Follows Process Map.")

    def _on_slider_drag(self):
        act_pct = max(10, min(100, int(round(float(self._activity_pct_var.get())))))
        path_pct = max(5, min(100, int(round(float(self._path_pct_var.get())))))
        self._activity_pct_text_var.set(f"{act_pct}%")
        self._path_pct_text_var.set(f"{path_pct}%")

    def _rebuild_map(self):
        if self._event_log is None:
            return

        act_pct = max(10, min(100, int(round(float(self._activity_pct_var.get())))))
        path_pct = max(5, min(100, int(round(float(self._path_pct_var.get())))))
        self._activity_pct_var.set(act_pct)
        self._path_pct_var.set(path_pct)
        self._activity_pct_text_var.set(f"{act_pct}%")
        self._path_pct_text_var.set(f"{path_pct}%")

        metric_mode = self._label_to_metric.get(self._metric_label_var.get(), "frequency_abs")
        rankdir = "TB" if "TB" in self._layout_dir_var.get() else "LR"
        renderer_pref = self._renderer_var.get()
        cache_key = (id(self._event_log), metric_mode, act_pct, path_pct, rankdir, renderer_pref)

        cached_entry = self._cache.get(cache_key)
        if cached_entry is not None and os.path.exists(cached_entry[1]):
            map_data, png_path = cached_entry
            self._display_rendered_map(map_data, png_path)
            return

        event_log = self._event_log

        def task(report):
            report("Building Directly-Follows Process Map...")
            map_data = self._builder.build_map(
                event_log=event_log,
                metric_mode=metric_mode,
                activity_pct=act_pct,
                path_pct=path_pct,
            )
            report("Rendering Process Map diagram...")
            renderer = ProcessMapRendererFactory.create_renderer(
                preferred=renderer_pref,
                rankdir=rankdir,
            )
            fd, png_path = tempfile.mkstemp(suffix=".png")
            os.close(fd)
            renderer.render_to_file(map_data, png_path, dpi=115)
            return map_data, png_path, renderer.get_renderer_name()

        def on_done(payload):
            map_data, png_path, renderer_name = payload
            self._temp_files.append(png_path)
            self._cache[cache_key] = (map_data, png_path)
            while len(self._cache) > 6:
                oldest_key = next(iter(self._cache))
                _old_data, old_png = self._cache.pop(oldest_key)
                if old_png and os.path.exists(old_png):
                    try:
                        os.remove(old_png)
                    except OSError:
                        pass
            self._display_rendered_map(map_data, png_path)
            self._app.set_status(
                f"Process Map ready ({renderer_name}): "
                f"{len(map_data.get_activities()):,} activities, {len(map_data.get_edges()):,} paths."
            )

        self._app.run_background_task(task_function=task, on_success=on_done)

    def _display_rendered_map(self, map_data, png_path):
        self._current_map_data = map_data
        self._summary_var.set(map_data.build_summary_text())
        with Image.open(png_path) as loaded:
            self._pil_image = loaded.convert("RGB")
        self._set_initial_readable_zoom()

    def _export_map(self, file_format):
        if self._current_map_data is None:
            messagebox.showinfo("No Map", "Load an event log to generate a Process Map first.")
            return

        ext = file_format.lower()
        output_path = filedialog.asksaveasfilename(
            title=f"Export Process Map ({ext.upper()})",
            defaultextension=f".{ext}",
            filetypes=[(f"{ext.upper()} Files", f"*.{ext}")],
            initialfile=f"process_map.{ext}",
        )
        if not output_path:
            return

        map_data = self._current_map_data
        rankdir = "TB" if "TB" in self._layout_dir_var.get() else "LR"
        renderer_pref = self._renderer_var.get()

        def task(report):
            report(f"Exporting Process Map as {ext.upper()}...")
            renderer = ProcessMapRendererFactory.create_renderer(
                preferred=renderer_pref,
                rankdir=rankdir,
            )
            return renderer.render_to_file(map_data, output_path, dpi=180)

        def on_saved(saved_path):
            messagebox.showinfo("Export Complete", f"Process Map saved to:\n{saved_path}")
            self._app.set_status(f"Exported Process Map to {saved_path}")

        self._app.run_background_task(task_function=task, on_success=on_saved)

    # interactive zoom & pan helpers
    def _render_canvas_image(self, high_quality=True, anchor=None):
        if self._pil_image is None:
            return
        orig_width, orig_height = self._pil_image.size
        target_width = max(1, int(orig_width * self._zoom_level))
        target_height = max(1, int(orig_height * self._zoom_level))

        resample_mode = Image.Resampling.LANCZOS if high_quality else Image.Resampling.BILINEAR
        resized = self._pil_image.resize((target_width, target_height), resample_mode)
        self._tk_photo = ImageTk.PhotoImage(resized)

        scroll_w = target_width + 24
        scroll_h = target_height + 24
        self._canvas.delete("all")
        self._canvas.create_image(12, 12, anchor="nw", image=self._tk_photo)
        self._canvas.configure(scrollregion=(0, 0, scroll_w, scroll_h))
        self._zoom_label_var.set(f"{int(round(self._zoom_level * 100))}%")

        if anchor is not None:
            rel_x, rel_y, view_x, view_y = anchor
            new_canvas_x = 12 + rel_x * target_width
            new_canvas_y = 12 + rel_y * target_height
            if scroll_w > 0:
                self._canvas.xview_moveto(max(0.0, (new_canvas_x - view_x) / scroll_w))
            if scroll_h > 0:
                self._canvas.yview_moveto(max(0.0, (new_canvas_y - view_y) / scroll_h))

    def _capture_zoom_anchor(self, view_x, view_y):
        if self._pil_image is None:
            return None
        orig_w, orig_h = self._pil_image.size
        cur_w = max(1.0, orig_w * self._zoom_level)
        cur_h = max(1.0, orig_h * self._zoom_level)
        canvas_x = self._canvas.canvasx(view_x)
        canvas_y = self._canvas.canvasy(view_y)
        return ((canvas_x - 12.0) / cur_w, (canvas_y - 12.0) / cur_h, view_x, view_y)

    def _adjust_zoom(self, factor):
        if self._pil_image is None:
            return
        self._cancel_zoom_jobs()
        anchor = self._capture_zoom_anchor(
            self._canvas.winfo_width() / 2.0,
            self._canvas.winfo_height() / 2.0,
        )
        self._zoom_level = max(0.10, min(5.0, self._zoom_level * factor))
        self._render_canvas_image(high_quality=True, anchor=anchor)

    def _zoom_at_point(self, factor, view_x, view_y):
        if self._pil_image is None:
            return
        anchor = self._capture_zoom_anchor(view_x, view_y)
        new_zoom = max(0.10, min(5.0, self._zoom_level * factor))
        if abs(new_zoom - self._zoom_level) < 1e-4:
            return

        self._zoom_level = new_zoom
        self._pending_zoom_anchor = anchor
        self._zoom_label_var.set(f"{int(round(self._zoom_level * 100))}%")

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
        if self._pil_image is None or event.delta == 0:
            return "break"
        if abs(event.delta) >= 120:
            factor = 1.12 ** (event.delta / 120.0)
        else:
            clamped = max(-6, min(6, event.delta))
            factor = max(0.75, min(1.30, 1.0 + (0.045 * clamped)))
        self._zoom_at_point(factor, event.x, event.y)
        return "break"

    def _on_trackpad_magnify(self, event):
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
        self._zoom_level = max(0.10, min(canvas_w / img_w, canvas_h / img_h, 1.0))
        self._render_canvas_image(high_quality=True)

    def _clear_cache(self):
        self._cache.clear()
        for temp_path in self._temp_files:
            if temp_path and os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
        self._temp_files.clear()
