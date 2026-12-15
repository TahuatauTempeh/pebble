# central color palette, font definitions, and rounded ttk theme styling for the desktop gui

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk


class AppTheme:
    """encapsulates visual styling constants and applies a clean modern ttk theme."""

    # attributes (palette)
    BG_APP = "#F1F5F9"
    BG_CARD = "#FFFFFF"
    BG_HEADER = "#0F172A"
    BG_SUBTLE = "#F8FAFC"
    BORDER = "#CBD5E1"

    TEXT_PRIMARY = "#0F172A"
    TEXT_SECONDARY = "#475569"
    TEXT_LIGHT = "#F8FAFC"

    ACCENT = "#2563EB"
    ACCENT_HOVER = "#1D4ED8"
    SUCCESS = "#15803D"
    SUCCESS_BG = "#DCFCE7"
    DANGER = "#B91C1C"
    DANGER_BG = "#FEE2E2"
    WARNING = "#B45309"
    WARNING_BG = "#FEF3C7"

    FONT_FAMILY = "Helvetica"

    # methods
    @staticmethod
    def _create_rounded_button_image(
        root,
        fill_color,
        outline_color=None,
        width=64,
        height=34,
        radius=9,
    ):
        """render a 2x supersampled anti-aliased rounded button sprite for 9-slice ttk styling."""
        scale = 2
        img = Image.new("RGBA", (width * scale, height * scale), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        inset = 1 * scale
        draw.rounded_rectangle(
            [inset, inset, width * scale - inset - 1, height * scale - inset - 1],
            radius=radius * scale,
            fill=fill_color,
            outline=outline_color,
            width=scale if outline_color else 0,
        )

        resized = img.resize((width, height), Image.Resampling.LANCZOS)
        return ImageTk.PhotoImage(resized, master=root)

    @classmethod
    def _apply_rounded_button_styles(cls, root, style):
        """register smooth 9-slice rounded button layouts for Primary.TButton and Secondary.TButton."""
        primary_imgs = {
            "normal": cls._create_rounded_button_image(root, "#2563EB"),
            "active": cls._create_rounded_button_image(root, "#1D4ED8"),
            "pressed": cls._create_rounded_button_image(root, "#1E40AF"),
            "disabled": cls._create_rounded_button_image(root, "#94A3B8"),
        }
        secondary_imgs = {
            "normal": cls._create_rounded_button_image(root, "#E2E8F0", outline_color="#CBD5E1"),
            "active": cls._create_rounded_button_image(root, "#CBD5E1", outline_color="#94A3B8"),
            "pressed": cls._create_rounded_button_image(root, "#94A3B8", outline_color="#64748B"),
            "disabled": cls._create_rounded_button_image(root, "#F1F5F9", outline_color="#E2E8F0"),
        }

        # keep references on root so PhotoImages are never garbage collected
        root._theme_images = list(primary_imgs.values()) + list(secondary_imgs.values())

        for elem_name, imgs, pad in (
            ("RoundedPrimary.bg", primary_imgs, (12, 6)),
            ("RoundedSecondary.bg", secondary_imgs, (10, 5)),
        ):
            try:
                style.element_create(
                    elem_name,
                    "image",
                    imgs["normal"],
                    ("disabled", imgs["disabled"]),
                    ("pressed", imgs["pressed"]),
                    ("active", imgs["active"]),
                    border=10,
                    padding=pad,
                    sticky="nsew",
                )
            except tk.TclError:
                pass

        style.layout(
            "Primary.TButton",
            [
                (
                    "RoundedPrimary.bg",
                    {
                        "sticky": "nsew",
                        "children": [("Button.label", {"sticky": "nsew"})],
                    },
                )
            ],
        )
        style.layout(
            "Secondary.TButton",
            [
                (
                    "RoundedSecondary.bg",
                    {
                        "sticky": "nsew",
                        "children": [("Button.label", {"sticky": "nsew"})],
                    },
                )
            ],
        )

    @classmethod
    def apply(cls, root):
        """configure ttk styles on the root window."""
        style = ttk.Style(root)
        available_themes = style.theme_names()
        if "clam" in available_themes:
            style.theme_use("clam")

        root.configure(bg=cls.BG_APP)

        style.configure(
            ".",
            background=cls.BG_APP,
            foreground=cls.TEXT_PRIMARY,
            font=(cls.FONT_FAMILY, 10),
        )
        style.configure("TFrame", background=cls.BG_APP)
        style.configure("Card.TFrame", background=cls.BG_CARD, relief="flat")
        style.configure(
            "Card.TLabelframe",
            background=cls.BG_CARD,
            bordercolor=cls.BORDER,
            relief="solid",
            borderwidth=1,
        )
        style.configure(
            "Card.TLabelframe.Label",
            background=cls.BG_CARD,
            foreground=cls.TEXT_PRIMARY,
            font=(cls.FONT_FAMILY, 10, "bold"),
        )

        style.configure(
            "Title.TLabel",
            background=cls.BG_HEADER,
            foreground=cls.TEXT_LIGHT,
            font=(cls.FONT_FAMILY, 14, "bold"),
        )
        style.configure(
            "Subtitle.TLabel",
            background=cls.BG_HEADER,
            foreground="#CBD5E1",
            font=(cls.FONT_FAMILY, 9),
        )
        style.configure(
            "CardTitle.TLabel",
            background=cls.BG_CARD,
            foreground=cls.TEXT_SECONDARY,
            font=(cls.FONT_FAMILY, 9, "bold"),
        )
        style.configure(
            "KpiValue.TLabel",
            background=cls.BG_CARD,
            foreground=cls.TEXT_PRIMARY,
            font=(cls.FONT_FAMILY, 15, "bold"),
        )
        style.configure(
            "CardText.TLabel",
            background=cls.BG_CARD,
            foreground=cls.TEXT_PRIMARY,
            font=(cls.FONT_FAMILY, 10),
        )
        style.configure(
            "Muted.TLabel",
            background=cls.BG_CARD,
            foreground=cls.TEXT_SECONDARY,
            font=(cls.FONT_FAMILY, 9),
        )

        cls._apply_rounded_button_styles(root, style)

        style.configure(
            "Primary.TButton",
            foreground="white",
            font=(cls.FONT_FAMILY, 10, "bold"),
            padding=(12, 6),
            borderwidth=0,
            anchor="center",
        )
        style.map(
            "Primary.TButton",
            foreground=[("disabled", "#E2E8F0")],
        )

        style.configure(
            "Secondary.TButton",
            foreground=cls.TEXT_PRIMARY,
            font=(cls.FONT_FAMILY, 10),
            padding=(10, 5),
            borderwidth=0,
            anchor="center",
        )
        style.map(
            "Secondary.TButton",
            foreground=[("disabled", "#94A3B8")],
        )

        style.configure(
            "TNotebook",
            background=cls.BG_APP,
            borderwidth=0,
        )
        style.configure(
            "TNotebook.Tab",
            background="#E2E8F0",
            foreground=cls.TEXT_SECONDARY,
            padding=(16, 8),
            font=(cls.FONT_FAMILY, 10, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", cls.BG_CARD)],
            foreground=[("selected", cls.ACCENT)],
        )

        style.configure(
            "Treeview",
            background=cls.BG_CARD,
            fieldbackground=cls.BG_CARD,
            foreground=cls.TEXT_PRIMARY,
            rowheight=24,
            font=(cls.FONT_FAMILY, 9),
        )
        style.configure(
            "Treeview.Heading",
            background="#E2E8F0",
            foreground=cls.TEXT_PRIMARY,
            font=(cls.FONT_FAMILY, 9, "bold"),
            padding=(6, 4),
        )
        style.map(
            "Treeview",
            background=[("selected", "#DBEAFE")],
            foreground=[("selected", cls.TEXT_PRIMARY)],
        )
