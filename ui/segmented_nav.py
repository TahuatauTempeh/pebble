# segmented sliding-pill navigation bar inspired by Chrona's capsule tab bar
# renders a darker recessed rounded track with a smoothly sliding highlighted active pill

import tkinter as tk

from PIL import Image, ImageDraw, ImageTk

from ui.theme import AppTheme


class SegmentedPillNav(tk.Canvas):
    """custom Canvas segmented pill control with sliding active highlight and live theming."""

    # constructor
    def __init__(
        self,
        parent,
        labels,
        on_select,
        segment_width=112,
        height=38,
        track_padding=4,
    ):
        # attributes
        self._labels = list(labels)
        self._on_select = on_select
        self._segment_width = int(segment_width)
        self._track_padding = int(track_padding)
        self._bar_height = int(height)
        self._bar_width = (len(self._labels) * self._segment_width) + (2 * self._track_padding)

        palette = AppTheme.get_palette()
        super().__init__(
            parent,
            width=self._bar_width,
            height=self._bar_height,
            bg=palette["BG_HEADER"],
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )

        self._active_index = 0
        self._hover_index = None
        self._thumb_x = float(self._track_padding)
        self._anim_job = None

        self._track_photo = None
        self._thumb_photo = None
        self._hover_photo = None
        self._track_id = None
        self._hover_id = None
        self._thumb_id = None
        self._label_ids = []

        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)

        self.apply_theme(palette)

    # getters
    def get_active_index(self):
        return self._active_index

    # methods
    def set_active(self, index, animate=True):
        """move the active pill highlight to index and update tab text styles."""
        if not (0 <= index < len(self._labels)):
            return
        self._active_index = index
        self._update_text_colors()

        target_x = float(self._track_padding + (index * self._segment_width))
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except tk.TclError:
                pass
            self._anim_job = None

        if not animate or abs(target_x - self._thumb_x) < 1.0:
            self._thumb_x = target_x
            if self._thumb_id is not None:
                self.coords(self._thumb_id, self._thumb_x, self._track_padding)
            return

        start_x = self._thumb_x
        steps = 7

        def step(frame):
            progress = frame / float(steps)
            eased = 1.0 - ((1.0 - progress) ** 3)
            self._thumb_x = start_x + ((target_x - start_x) * eased)
            if self._thumb_id is not None:
                self.coords(self._thumb_id, self._thumb_x, self._track_padding)
            if frame < steps:
                self._anim_job = self.after(14, lambda: step(frame + 1))
            else:
                self._thumb_x = target_x
                self._anim_job = None

        step(1)

    def apply_theme(self, palette=None):
        """re-render the recessed capsule track, sliding thumb, and labels for the active theme."""
        active_palette = palette or AppTheme.get_palette()
        self.configure(bg=active_palette["BG_HEADER"])

        thumb_w = self._segment_width
        thumb_h = self._bar_height - (2 * self._track_padding)

        self._track_photo = self._render_pill_sprite(
            width=self._bar_width,
            height=self._bar_height,
            fill_color=active_palette["NAV_TRACK_BG"],
            outline_color=active_palette["NAV_TRACK_BORDER"],
            bg_color=active_palette["BG_HEADER"],
        )
        self._thumb_photo = self._render_pill_sprite(
            width=thumb_w,
            height=thumb_h,
            fill_color=active_palette["NAV_ACTIVE_BG"],
            outline_color=active_palette["NAV_ACTIVE_BORDER"],
            bg_color=(0, 0, 0, 0),
        )
        self._hover_photo = self._render_pill_sprite(
            width=thumb_w,
            height=thumb_h,
            fill_color=active_palette["NAV_HOVER_BG"],
            outline_color=active_palette["NAV_TRACK_BORDER"],
            bg_color=(0, 0, 0, 0),
        )

        self.delete("all")
        self._track_id = self.create_image(0, 0, image=self._track_photo, anchor="nw")
        self._hover_id = self.create_image(
            self._track_padding,
            self._track_padding,
            image=self._hover_photo,
            anchor="nw",
            state="hidden",
        )
        self._thumb_x = float(self._track_padding + (self._active_index * self._segment_width))
        self._thumb_id = self.create_image(
            self._thumb_x,
            self._track_padding,
            image=self._thumb_photo,
            anchor="nw",
        )

        self._label_ids = []
        center_y = self._bar_height / 2.0
        for idx, text in enumerate(self._labels):
            center_x = self._track_padding + (idx * self._segment_width) + (self._segment_width / 2.0)
            item_id = self.create_text(
                center_x,
                center_y,
                text=text,
                anchor="center",
            )
            self._label_ids.append(item_id)

        self._update_text_colors(active_palette)

    def _update_text_colors(self, palette=None):
        active_palette = palette or AppTheme.get_palette()
        for idx, item_id in enumerate(self._label_ids):
            is_active = idx == self._active_index
            self.itemconfigure(
                item_id,
                fill=active_palette["NAV_ACTIVE_FG"] if is_active else active_palette["NAV_INACTIVE_FG"],
                font=(AppTheme.FONT_FAMILY, 10, "bold" if is_active else "normal"),
            )

    def _index_at_x(self, x_pos):
        rel_x = x_pos - self._track_padding
        if rel_x < 0 or rel_x >= len(self._labels) * self._segment_width:
            return None
        idx = int(rel_x // self._segment_width)
        return idx if 0 <= idx < len(self._labels) else None

    def _on_click(self, event):
        idx = self._index_at_x(event.x)
        if idx is None:
            return
        self.set_active(idx, animate=True)
        if self._on_select is not None:
            self._on_select(idx)

    def _on_motion(self, event):
        idx = self._index_at_x(event.x)
        if idx is None or idx == self._active_index:
            if self._hover_id is not None:
                self.itemconfigure(self._hover_id, state="hidden")
            self._hover_index = None
            return
        if idx != self._hover_index and self._hover_id is not None:
            self._hover_index = idx
            hx = self._track_padding + (idx * self._segment_width)
            self.coords(self._hover_id, hx, self._track_padding)
            self.itemconfigure(self._hover_id, state="normal")

    def _on_leave(self, _event):
        self._hover_index = None
        if self._hover_id is not None:
            self.itemconfigure(self._hover_id, state="hidden")

    def _render_pill_sprite(self, width, height, fill_color, outline_color, bg_color):
        scale = 2
        img = Image.new("RGBA", (width * scale, height * scale), bg_color)
        draw = ImageDraw.Draw(img)
        inset = scale
        radius = max(4, (height - 2) // 2) * scale
        draw.rounded_rectangle(
            [inset, inset, width * scale - inset - 1, height * scale - inset - 1],
            radius=radius,
            fill=fill_color,
            outline=outline_color,
            width=scale,
        )
        resized = img.resize((width, height), Image.Resampling.LANCZOS)
        return ImageTk.PhotoImage(resized, master=self)
