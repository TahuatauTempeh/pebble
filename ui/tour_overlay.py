# spotlight coach-mark overlay for Pebble
# places numbered pins directly on each page control and shows one aligned callout with pointer arrow

import tkinter as tk
from tkinter import ttk

from ui.theme import AppTheme


class CoachMarkOverlay:
    """manages numbered widget pins and a single precisely aligned callout card."""

    # constructor
    def __init__(self, root):
        # attributes
        self._root = root
        self._visible = False
        self._hints = []
        self._active_index = 0

        self._pin_widgets = []
        self._highlight_bars = []
        self._callout_widgets = []
        self._bindings = []

    # getters
    def is_visible(self):
        return self._visible

    def get_active_index(self):
        return self._active_index

    def get_active_bubbles(self):
        return list(self._pin_widgets) + list(self._callout_widgets)

    # methods
    def toggle(self, hints):
        """toggle page hints on or off for the provided list of widget hints."""
        if self._visible:
            self.hide()
            return False
        self.show(hints)
        return True

    def show(self, hints):
        """place numbered pins on every visible target and focus the first hint."""
        self.hide()
        if not hints:
            return

        self._root.update_idletasks()
        resolved = []
        for hint in hints:
            widget, title, description = hint[0], hint[1], hint[2]
            preferred_side = hint[3] if len(hint) > 3 else "bottom"
            if widget is not None and widget.winfo_exists() and widget.winfo_ismapped():
                resolved.append((widget, title, description, preferred_side))

        if not resolved:
            return

        self._visible = True
        self._hints = resolved
        self._active_index = 0

        self._bindings = [
            ("<Escape>", self._root.bind("<Escape>", lambda _e: self.hide(), add="+")),
            ("<Left>", self._root.bind("<Left>", lambda _e: self.focus_step(self._active_index - 1), add="+")),
            ("<Right>", self._root.bind("<Right>", lambda _e: self.focus_step(self._active_index + 1), add="+")),
        ]

        self._render_pins()
        self.focus_step(0)

    def focus_step(self, index):
        """highlight hint index with an outline box, exact pointer triangle, and single card."""
        if not self._visible or not self._hints:
            return

        self._active_index = max(0, min(len(self._hints) - 1, int(index)))
        self._update_pin_styles()
        self._clear_callout()

        self._root.update_idletasks()
        root_w = max(self._root.winfo_width(), 800)
        root_h = max(self._root.winfo_height(), 500)
        root_rx = self._root.winfo_rootx()
        root_ry = self._root.winfo_rooty()
        palette = AppTheme.get_palette()

        widget, title, description, preferred_side = self._hints[self._active_index]
        if not widget.winfo_exists() or not widget.winfo_ismapped():
            return

        ww = max(widget.winfo_width(), widget.winfo_reqwidth(), 24)
        wh = max(widget.winfo_height(), widget.winfo_reqheight(), 20)
        wx = widget.winfo_rootx() - root_rx
        wy = widget.winfo_rooty() - root_ry

        # 1. draw 4 thin accent border bars hugging the focused widget
        self._draw_highlight_box(wx, wy, ww, wh, palette["ACCENT"])

        # 2. build callout card
        card_bg = palette["BG_CARD"]
        border_col = palette["ACCENT"]
        card = tk.Frame(
            self._root,
            bg=card_bg,
            highlightbackground=border_col,
            highlightthickness=2,
            padx=12,
            pady=9,
        )

        header_row = tk.Frame(card, bg=card_bg)
        header_row.pack(fill="x", anchor="w")

        step_badge = tk.Label(
            header_row,
            text=str(self._active_index + 1),
            bg=border_col,
            fg="#FFFFFF",
            font=(AppTheme.FONT_FAMILY, 8, "bold"),
            width=2,
            pady=1,
        )
        step_badge.pack(side="left", padx=(0, 6))

        tk.Label(
            header_row,
            text=title,
            bg=card_bg,
            fg=border_col,
            font=(AppTheme.FONT_FAMILY, 10, "bold"),
        ).pack(side="left")

        tk.Label(
            card,
            text=description,
            bg=card_bg,
            fg=palette["TEXT_PRIMARY"],
            font=(AppTheme.FONT_FAMILY, 9),
            wraplength=255,
            justify="left",
        ).pack(anchor="w", pady=(5, 8))

        footer = tk.Frame(card, bg=card_bg)
        footer.pack(fill="x")

        tk.Label(
            footer,
            text=f"{self._active_index + 1} / {len(self._hints)}",
            bg=card_bg,
            fg=palette["TEXT_SECONDARY"],
            font=(AppTheme.FONT_FAMILY, 8, "bold"),
        ).pack(side="left")

        btn_font = (AppTheme.FONT_FAMILY, 8, "bold")
        close_btn = tk.Label(
            footer,
            text="✕",
            bg=palette["BTN_SEC_BG"],
            fg=palette["TEXT_PRIMARY"],
            font=btn_font,
            padx=6,
            pady=2,
            cursor="hand2",
        )
        close_btn.pack(side="right", padx=(4, 0))
        close_btn.bind("<Button-1>", lambda _e: self.hide())

        if self._active_index < len(self._hints) - 1:
            next_btn = tk.Label(
                footer,
                text="Next >",
                bg=border_col,
                fg="#FFFFFF",
                font=btn_font,
                padx=8,
                pady=2,
                cursor="hand2",
            )
            next_btn.pack(side="right", padx=(4, 0))
            next_btn.bind("<Button-1>", lambda _e: self.focus_step(self._active_index + 1))

        if self._active_index > 0:
            prev_btn = tk.Label(
                footer,
                text="< Prev",
                bg=palette["BTN_SEC_BG"],
                fg=palette["TEXT_PRIMARY"],
                font=btn_font,
                padx=8,
                pady=2,
                cursor="hand2",
            )
            prev_btn.pack(side="right")
            prev_btn.bind("<Button-1>", lambda _e: self.focus_step(self._active_index - 1))

        card.update_idletasks()
        cw = max(card.winfo_reqwidth(), 240)
        ch = max(card.winfo_reqheight(), 85)

        # anchor near top portion of very tall panels so card stays close to headers/tabs
        anchor_y = wy + min(wh // 2, 72) if wh > 160 else wy + (wh // 2)
        anchor_x = wx + (ww // 2)

        side = self._choose_side(preferred_side, wx, wy, ww, wh, cw, ch, root_w, root_h)
        gap = 10

        if side == "bottom":
            cx = max(12, min(root_w - cw - 12, anchor_x - (cw // 2)))
            cy = max(12, min(root_h - ch - 12, wy + wh + gap))
            ax = max(cx + 12, min(cx + cw - 24, anchor_x - 7))
            ay = wy + wh + 1
            pts = (0, 9, 7, 0, 14, 9)
            aw, ah = 14, 9
        elif side == "top":
            cx = max(12, min(root_w - cw - 12, anchor_x - (cw // 2)))
            cy = max(12, wy - ch - gap)
            ax = max(cx + 12, min(cx + cw - 24, anchor_x - 7))
            ay = wy - 10
            pts = (0, 0, 7, 9, 14, 0)
            aw, ah = 14, 9
        elif side == "right":
            cx = min(root_w - cw - 12, wx + ww + gap)
            cy = max(12, min(root_h - ch - 12, anchor_y - (ch // 3)))
            ax = wx + ww + 1
            ay = max(cy + 12, min(cy + ch - 24, anchor_y - 7))
            pts = (9, 0, 0, 7, 9, 14)
            aw, ah = 9, 14
        else:
            cx = max(12, wx - cw - gap)
            cy = max(12, min(root_h - ch - 12, anchor_y - (ch // 3)))
            ax = wx - 10
            ay = max(cy + 12, min(cy + ch - 24, anchor_y - 7))
            pts = (0, 0, 9, 7, 0, 14)
            aw, ah = 9, 14

        card.place(x=cx, y=cy)
        card.lift()
        self._callout_widgets.append(card)

        arrow_canvas = tk.Canvas(
            self._root,
            width=aw,
            height=ah,
            bg=palette["BG_APP"],
            highlightthickness=0,
            bd=0,
        )
        arrow_canvas.create_polygon(
            *pts,
            fill=border_col,
            outline=border_col,
        )
        arrow_canvas.place(x=ax, y=ay)
        tk.Misc.lift(arrow_canvas)
        self._callout_widgets.append(arrow_canvas)

        for pin_btn in self._pin_widgets:
            pin_btn.lift()

    def hide(self):
        """destroy all pins, highlight bars, and the active callout card."""
        self._clear_callout()
        for pin in self._pin_widgets:
            try:
                if pin.winfo_exists():
                    pin.destroy()
            except tk.TclError:
                pass
        self._pin_widgets.clear()
        self._hints = []
        self._visible = False
        for seq, funcid in self._bindings:
            try:
                self._root.unbind(seq, funcid)
            except tk.TclError:
                pass
        self._bindings = []

    def _render_pins(self):
        root_rx = self._root.winfo_rootx()
        root_ry = self._root.winfo_rooty()
        root_w = max(self._root.winfo_width(), 800)
        root_h = max(self._root.winfo_height(), 500)

        for idx, (widget, _title, _desc, _side) in enumerate(self._hints):
            wx = widget.winfo_rootx() - root_rx
            wy = widget.winfo_rooty() - root_ry
            ww = max(widget.winfo_width(), widget.winfo_reqwidth(), 24)
            wh = max(widget.winfo_height(), widget.winfo_reqheight(), 20)

            # place badge on top-right edge for compact buttons, or top-left header for large frames
            if ww <= 260 and wh <= 60:
                px = min(root_w - 26, wx + ww - 12)
                py = max(4, wy - 9)
            else:
                px = max(6, min(root_w - 26, wx + 8))
                py = max(6, min(root_h - 26, wy + 6))

            badge = tk.Label(
                self._root,
                text=str(idx + 1),
                font=(AppTheme.FONT_FAMILY, 8, "bold"),
                width=2,
                pady=1,
                cursor="hand2",
                relief="solid",
                borderwidth=1,
            )
            badge.bind("<Button-1>", lambda _e, target=idx: self.focus_step(target))
            badge.place(x=px, y=py)
            badge.lift()
            self._pin_widgets.append(badge)

    def _update_pin_styles(self):
        palette = AppTheme.get_palette()
        for idx, badge in enumerate(self._pin_widgets):
            is_active = idx == self._active_index
            badge.configure(
                bg=palette["ACCENT"] if is_active else palette["BG_CARD"],
                fg="#FFFFFF" if is_active else palette["ACCENT"],
            )

    def _draw_highlight_box(self, wx, wy, ww, wh, color):
        pad = 2
        x1 = max(0, wx - pad)
        y1 = max(0, wy - pad)
        x2 = wx + ww + pad
        y2 = wy + wh + pad
        thickness = 2
        bars = [
            (x1, y1, max(1, x2 - x1), thickness),
            (x1, max(0, y2 - thickness), max(1, x2 - x1), thickness),
            (x1, y1, thickness, max(1, y2 - y1)),
            (max(0, x2 - thickness), y1, thickness, max(1, y2 - y1)),
        ]
        for bx, by, bw, bh in bars:
            bar = tk.Frame(self._root, bg=color, width=bw, height=bh)
            bar.place(x=bx, y=by, width=bw, height=bh)
            bar.lift()
            self._highlight_bars.append(bar)

    def _clear_callout(self):
        for widget in self._callout_widgets + self._highlight_bars:
            try:
                if widget.winfo_exists():
                    widget.destroy()
            except tk.TclError:
                pass
        self._callout_widgets.clear()
        self._highlight_bars.clear()

    @staticmethod
    def _choose_side(preferred_side, wx, wy, ww, wh, cw, ch, root_w, root_h):
        fits_bottom = wy + wh + 12 + ch <= root_h - 10
        fits_top = wy - 12 - ch >= 10
        fits_right = wx + ww + 12 + cw <= root_w - 10
        fits_left = wx - 12 - cw >= 10

        order_map = {
            "bottom": ("bottom", "top", "right", "left"),
            "top": ("top", "bottom", "right", "left"),
            "right": ("right", "left", "bottom", "top"),
            "left": ("left", "right", "bottom", "top"),
        }
        fits_map = {
            "bottom": fits_bottom,
            "top": fits_top,
            "right": fits_right,
            "left": fits_left,
        }
        for candidate in order_map.get(preferred_side, ("bottom", "top", "right", "left")):
            if fits_map[candidate]:
                return candidate
        return preferred_side
