# central multi-theme palette, font definitions, and soft Disco-inspired rounded ttk styling

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk


class AppTheme:
    """encapsulates multiple soft UI color palettes and applies clean rounded ttk themes."""

    # attributes (shared semantic defaults, updated dynamically on apply)
    BG_APP = "#F4F6F8"
    BG_CARD = "#FFFFFF"
    BG_HEADER = "#DCE0E6"
    BG_SIDEBAR = "#EAECEF"
    BG_SUBTLE = "#F8FAFC"
    BORDER = "#D1D5DB"

    TEXT_PRIMARY = "#1E293B"
    TEXT_SECONDARY = "#64748B"
    TEXT_LIGHT = "#F8FAFC"
    HEADER_TEXT = "#1E293B"
    HEADER_SUBTEXT = "#475569"

    ACCENT = "#3B73B9"
    ACCENT_HOVER = "#2D5F9E"
    ACCENT_PRESSED = "#234C80"
    ZEBRA_ROW = "#F4F8FC"
    SELECT_BG = "#DBEAFE"
    EVIDENCE_BG = "#FEF3C7"

    SUCCESS = "#15803D"
    SUCCESS_BG = "#DCFCE7"
    DANGER = "#B91C1C"
    DANGER_BG = "#FEE2E2"
    WARNING = "#B45309"
    WARNING_BG = "#FEF3C7"

    FONT_FAMILY = "Helvetica"
    DEFAULT_THEME = "Disco Soft"
    _current_theme_name = DEFAULT_THEME

    THEMES = {
        "Disco Soft": {
            "IS_DARK": False,
            "BG_APP": "#F4F6F8",
            "BG_CARD": "#FFFFFF",
            "BG_HEADER": "#DCE0E6",
            "BG_SIDEBAR": "#EAECEF",
            "BG_SUBTLE": "#F8FAFC",
            "BORDER": "#D1D5DB",
            "TEXT_PRIMARY": "#1E293B",
            "TEXT_SECONDARY": "#64748B",
            "HEADER_TEXT": "#1E293B",
            "HEADER_SUBTEXT": "#475569",
            "ACCENT": "#3B73B9",
            "ACCENT_HOVER": "#2D5F9E",
            "ACCENT_PRESSED": "#234C80",
            "ACCENT_DISABLED": "#94A3B8",
            "ZEBRA_ROW": "#F4F8FC",
            "SELECT_BG": "#DCE9F7",
            "EVIDENCE_BG": "#FEF3C7",
            "SIDEBAR_ACTIVE_BG": "#3B73B9",
            "SIDEBAR_ACTIVE_FG": "#FFFFFF",
            "SIDEBAR_HOVER_BG": "#DDE3EA",
            "NAV_ACTIVE_BG": "#FFFFFF",
            "NAV_ACTIVE_FG": "#1E293B",
            "NAV_HOVER_BG": "#CFD5DC",
            "HEADER_BTN_BG": "#EAEEF3",
            "HEADER_BTN_HOVER": "#CBD3DD",
            "HEADER_BTN_PRESSED": "#B6C0CC",
            "HEADER_BTN_DISABLED": "#E4E7EC",
            "HEADER_BTN_OUTLINE": "#C4CBD4",
            "HEADER_BTN_FG": "#1E293B",
            "HEADER_BTN_DISABLED_FG": "#94A3B8",
            "BTN_SEC_BG": "#EAEEF2",
            "BTN_SEC_HOVER": "#D9E0E8",
            "BTN_SEC_PRESSED": "#C5CFD9",
            "BTN_SEC_DISABLED": "#F1F5F9",
            "BTN_SEC_OUTLINE": "#D1D5DB",
            "BTN_SEC_FG": "#1E293B",
            "BTN_SEC_DISABLED_FG": "#94A3B8",
            "INPUT_BG": "#FFFFFF",
            "TAB_BG": "#E2E6EC",
        },
        "Midnight Dark": {
            "IS_DARK": True,
            "BG_APP": "#111827",
            "BG_CARD": "#1E293B",
            "BG_HEADER": "#0B1120",
            "BG_SIDEBAR": "#172030",
            "BG_SUBTLE": "#0F172A",
            "BORDER": "#334155",
            "TEXT_PRIMARY": "#F1F5F9",
            "TEXT_SECONDARY": "#94A3B8",
            "HEADER_TEXT": "#F8FAFC",
            "HEADER_SUBTEXT": "#94A3B8",
            "ACCENT": "#3B82F6",
            "ACCENT_HOVER": "#2563EB",
            "ACCENT_PRESSED": "#1D4ED8",
            "ACCENT_DISABLED": "#475569",
            "ZEBRA_ROW": "#182334",
            "SELECT_BG": "#1E3A5F",
            "EVIDENCE_BG": "#78350F",
            "SIDEBAR_ACTIVE_BG": "#3B82F6",
            "SIDEBAR_ACTIVE_FG": "#FFFFFF",
            "SIDEBAR_HOVER_BG": "#253349",
            "NAV_ACTIVE_BG": "#1E293B",
            "NAV_ACTIVE_FG": "#F8FAFC",
            "NAV_HOVER_BG": "#1E293B",
            "HEADER_BTN_BG": "#1E293B",
            "HEADER_BTN_HOVER": "#334155",
            "HEADER_BTN_PRESSED": "#475569",
            "HEADER_BTN_DISABLED": "#151E2E",
            "HEADER_BTN_OUTLINE": "#334155",
            "HEADER_BTN_FG": "#F1F5F9",
            "HEADER_BTN_DISABLED_FG": "#64748B",
            "BTN_SEC_BG": "#283548",
            "BTN_SEC_HOVER": "#334155",
            "BTN_SEC_PRESSED": "#475569",
            "BTN_SEC_DISABLED": "#1A2434",
            "BTN_SEC_OUTLINE": "#3B4B62",
            "BTN_SEC_FG": "#F1F5F9",
            "BTN_SEC_DISABLED_FG": "#64748B",
            "INPUT_BG": "#0F172A",
            "TAB_BG": "#172030",
        },
        "Nordic Mist": {
            "IS_DARK": False,
            "BG_APP": "#ECEFF4",
            "BG_CARD": "#FFFFFF",
            "BG_HEADER": "#2E3440",
            "BG_SIDEBAR": "#E5E9F0",
            "BG_SUBTLE": "#F5F7FA",
            "BORDER": "#CBD5E1",
            "TEXT_PRIMARY": "#2E3440",
            "TEXT_SECONDARY": "#4C566A",
            "HEADER_TEXT": "#ECEFF4",
            "HEADER_SUBTEXT": "#D8DEE9",
            "ACCENT": "#5E81AC",
            "ACCENT_HOVER": "#4C6E96",
            "ACCENT_PRESSED": "#3E5B7D",
            "ACCENT_DISABLED": "#94A3B8",
            "ZEBRA_ROW": "#F4F7FA",
            "SELECT_BG": "#D8E4F2",
            "EVIDENCE_BG": "#FEF3C7",
            "SIDEBAR_ACTIVE_BG": "#5E81AC",
            "SIDEBAR_ACTIVE_FG": "#FFFFFF",
            "SIDEBAR_HOVER_BG": "#D8DEE9",
            "NAV_ACTIVE_BG": "#ECEFF4",
            "NAV_ACTIVE_FG": "#2E3440",
            "NAV_HOVER_BG": "#3B4252",
            "HEADER_BTN_BG": "#3B4252",
            "HEADER_BTN_HOVER": "#4C566A",
            "HEADER_BTN_PRESSED": "#434C5E",
            "HEADER_BTN_DISABLED": "#272C36",
            "HEADER_BTN_OUTLINE": "#4C566A",
            "HEADER_BTN_FG": "#ECEFF4",
            "HEADER_BTN_DISABLED_FG": "#6C778B",
            "BTN_SEC_BG": "#E5E9F0",
            "BTN_SEC_HOVER": "#D8DEE9",
            "BTN_SEC_PRESSED": "#CBD2DF",
            "BTN_SEC_DISABLED": "#F1F3F7",
            "BTN_SEC_OUTLINE": "#CBD5E1",
            "BTN_SEC_FG": "#2E3440",
            "BTN_SEC_DISABLED_FG": "#8A94A6",
            "INPUT_BG": "#FFFFFF",
            "TAB_BG": "#DCE2EB",
        },
        "Warm Paper": {
            "IS_DARK": False,
            "BG_APP": "#FAF8F5",
            "BG_CARD": "#FFFFFF",
            "BG_HEADER": "#E8E2D7",
            "BG_SIDEBAR": "#F1EDE5",
            "BG_SUBTLE": "#FCFBF9",
            "BORDER": "#DDD5C8",
            "TEXT_PRIMARY": "#292524",
            "TEXT_SECONDARY": "#78716C",
            "HEADER_TEXT": "#292524",
            "HEADER_SUBTEXT": "#57534E",
            "ACCENT": "#B45309",
            "ACCENT_HOVER": "#92400E",
            "ACCENT_PRESSED": "#78350F",
            "ACCENT_DISABLED": "#C7BDB1",
            "ZEBRA_ROW": "#FBF6EE",
            "SELECT_BG": "#FDE6C4",
            "EVIDENCE_BG": "#FEF08A",
            "SIDEBAR_ACTIVE_BG": "#B45309",
            "SIDEBAR_ACTIVE_FG": "#FFFFFF",
            "SIDEBAR_HOVER_BG": "#E7E0D4",
            "NAV_ACTIVE_BG": "#FFFFFF",
            "NAV_ACTIVE_FG": "#292524",
            "NAV_HOVER_BG": "#DDD5C7",
            "HEADER_BTN_BG": "#F5F1EB",
            "HEADER_BTN_HOVER": "#DFD7CA",
            "HEADER_BTN_PRESSED": "#CFC4B4",
            "HEADER_BTN_DISABLED": "#EFEAE1",
            "HEADER_BTN_OUTLINE": "#D3C9BA",
            "HEADER_BTN_FG": "#292524",
            "HEADER_BTN_DISABLED_FG": "#A8A29E",
            "BTN_SEC_BG": "#EFEBE3",
            "BTN_SEC_HOVER": "#E4DDD1",
            "BTN_SEC_PRESSED": "#D6CDBD",
            "BTN_SEC_DISABLED": "#F6F3ED",
            "BTN_SEC_OUTLINE": "#DDD5C8",
            "BTN_SEC_FG": "#292524",
            "BTN_SEC_DISABLED_FG": "#A8A29E",
            "INPUT_BG": "#FFFFFF",
            "TAB_BG": "#EBE5DA",
        },
        "Forest Sage": {
            "IS_DARK": False,
            "BG_APP": "#F3F7F4",
            "BG_CARD": "#FFFFFF",
            "BG_HEADER": "#DCE5DF",
            "BG_SIDEBAR": "#E7EFE9",
            "BG_SUBTLE": "#F7FAF8",
            "BORDER": "#C9D7CE",
            "TEXT_PRIMARY": "#1C2E24",
            "TEXT_SECONDARY": "#4B6356",
            "HEADER_TEXT": "#1C2E24",
            "HEADER_SUBTEXT": "#3D5548",
            "ACCENT": "#2F6F4E",
            "ACCENT_HOVER": "#24573D",
            "ACCENT_PRESSED": "#1B432F",
            "ACCENT_DISABLED": "#9FB3A7",
            "ZEBRA_ROW": "#F2F8F4",
            "SELECT_BG": "#D3EAD9",
            "EVIDENCE_BG": "#FEF3C7",
            "SIDEBAR_ACTIVE_BG": "#2F6F4E",
            "SIDEBAR_ACTIVE_FG": "#FFFFFF",
            "SIDEBAR_HOVER_BG": "#D8E4DC",
            "NAV_ACTIVE_BG": "#FFFFFF",
            "NAV_ACTIVE_FG": "#1C2E24",
            "NAV_HOVER_BG": "#CFDAD2",
            "HEADER_BTN_BG": "#EDF3EF",
            "HEADER_BTN_HOVER": "#CEDAD2",
            "HEADER_BTN_PRESSED": "#B9C9BE",
            "HEADER_BTN_DISABLED": "#E4ECE7",
            "HEADER_BTN_OUTLINE": "#C1D0C6",
            "HEADER_BTN_FG": "#1C2E24",
            "HEADER_BTN_DISABLED_FG": "#8DA095",
            "BTN_SEC_BG": "#E6EEE8",
            "BTN_SEC_HOVER": "#D5E2D9",
            "BTN_SEC_PRESSED": "#C2D3C7",
            "BTN_SEC_DISABLED": "#F0F5F2",
            "BTN_SEC_OUTLINE": "#C9D7CE",
            "BTN_SEC_FG": "#1C2E24",
            "BTN_SEC_DISABLED_FG": "#8DA095",
            "INPUT_BG": "#FFFFFF",
            "TAB_BG": "#DFEAE2",
        },
    }

    # getters
    @classmethod
    def get_theme_names(cls):
        return list(cls.THEMES.keys())

    @classmethod
    def get_current_theme_name(cls):
        return cls._current_theme_name

    @classmethod
    def get_palette(cls, theme_name=None):
        target = theme_name if theme_name in cls.THEMES else cls._current_theme_name
        return dict(cls.THEMES[target])

    # methods
    @staticmethod
    def _create_rounded_button_image(
        root,
        fill_color,
        outline_color=None,
        bg_color=(0, 0, 0, 0),
        width=76,
        height=34,
        radius=16,
    ):
        """render a 2x supersampled anti-aliased pill button sprite for 9-slice ttk styling."""
        scale = 2
        img = Image.new("RGBA", (width * scale, height * scale), bg_color)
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
    def _register_rounded_button_style(
        cls,
        root,
        style,
        style_name,
        elem_name,
        imgs,
        container_bg,
        pad,
        fg_normal,
        fg_disabled,
        font,
        extra_fg_map=None,
    ):
        """register one flat, outline-free 9-slice pill button style."""
        if not hasattr(root, "_theme_images"):
            root._theme_images = []
        root._theme_images.extend(imgs.values())

        if not hasattr(root, "_created_theme_elements"):
            root._created_theme_elements = set()

        if elem_name not in root._created_theme_elements:
            try:
                style.element_create(
                    elem_name,
                    "image",
                    imgs["normal"],
                    ("disabled", imgs["disabled"]),
                    ("pressed", imgs["pressed"]),
                    ("active", imgs["active"]),
                    border=(17, 16, 17, 16),
                    padding=pad,
                    sticky="nsew",
                )
                root._created_theme_elements.add(elem_name)
            except tk.TclError:
                pass

        style.layout(
            style_name,
            [
                (
                    elem_name,
                    {
                        "sticky": "nsew",
                        "children": [("Button.label", {"sticky": "nsew"})],
                    },
                )
            ],
        )
        fg_map = list(extra_fg_map) if extra_fg_map else []
        fg_map.append(("disabled", fg_disabled))

        style.configure(
            style_name,
            foreground=fg_normal,
            font=font,
            padding=0,
            borderwidth=0,
            relief="flat",
            focusthickness=0,
            focuscolor=container_bg,
            background=container_bg,
            bordercolor=container_bg,
            lightcolor=container_bg,
            darkcolor=container_bg,
            anchor="center",
        )
        style.map(
            style_name,
            foreground=fg_map,
            background=[
                ("active", container_bg),
                ("pressed", container_bg),
                ("disabled", container_bg),
            ],
            relief=[("pressed", "flat"), ("active", "flat")],
        )

    @classmethod
    def _apply_rounded_button_styles(cls, root, style, palette, slug):
        """register all pill-shaped button styles for the active theme without square outlines."""
        primary_imgs = {
            "normal": cls._create_rounded_button_image(root, palette["ACCENT"]),
            "active": cls._create_rounded_button_image(root, palette["ACCENT_HOVER"]),
            "pressed": cls._create_rounded_button_image(root, palette["ACCENT_PRESSED"]),
            "disabled": cls._create_rounded_button_image(root, palette["ACCENT_DISABLED"]),
        }
        secondary_imgs = {
            "normal": cls._create_rounded_button_image(
                root, palette["BTN_SEC_BG"], outline_color=palette["BTN_SEC_OUTLINE"]
            ),
            "active": cls._create_rounded_button_image(
                root, palette["BTN_SEC_HOVER"], outline_color=palette["BORDER"]
            ),
            "pressed": cls._create_rounded_button_image(
                root, palette["BTN_SEC_PRESSED"], outline_color=palette["TEXT_SECONDARY"]
            ),
            "disabled": cls._create_rounded_button_image(
                root, palette["BTN_SEC_DISABLED"], outline_color=palette["BTN_SEC_OUTLINE"]
            ),
        }
        header_primary_imgs = {
            "normal": cls._create_rounded_button_image(
                root, palette["ACCENT"], bg_color=palette["BG_HEADER"]
            ),
            "active": cls._create_rounded_button_image(
                root, palette["ACCENT_HOVER"], bg_color=palette["BG_HEADER"]
            ),
            "pressed": cls._create_rounded_button_image(
                root, palette["ACCENT_PRESSED"], bg_color=palette["BG_HEADER"]
            ),
            "disabled": cls._create_rounded_button_image(
                root, palette["ACCENT_DISABLED"], bg_color=palette["BG_HEADER"]
            ),
        }
        header_secondary_imgs = {
            "normal": cls._create_rounded_button_image(
                root,
                palette["HEADER_BTN_BG"],
                outline_color=palette["HEADER_BTN_OUTLINE"],
                bg_color=palette["BG_HEADER"],
            ),
            "active": cls._create_rounded_button_image(
                root,
                palette["HEADER_BTN_HOVER"],
                outline_color=palette["HEADER_BTN_OUTLINE"],
                bg_color=palette["BG_HEADER"],
            ),
            "pressed": cls._create_rounded_button_image(
                root,
                palette["HEADER_BTN_PRESSED"],
                outline_color=palette["HEADER_BTN_OUTLINE"],
                bg_color=palette["BG_HEADER"],
            ),
            "disabled": cls._create_rounded_button_image(
                root,
                palette["HEADER_BTN_DISABLED"],
                outline_color=palette["HEADER_BTN_OUTLINE"],
                bg_color=palette["BG_HEADER"],
            ),
        }
        nav_imgs = {
            "normal": cls._create_rounded_button_image(
                root, palette["BG_HEADER"], bg_color=palette["BG_HEADER"]
            ),
            "active": cls._create_rounded_button_image(
                root, palette["NAV_HOVER_BG"], bg_color=palette["BG_HEADER"]
            ),
            "pressed": cls._create_rounded_button_image(
                root, palette["NAV_ACTIVE_BG"], bg_color=palette["BG_HEADER"]
            ),
            "disabled": cls._create_rounded_button_image(
                root, palette["BG_HEADER"], bg_color=palette["BG_HEADER"]
            ),
        }
        nav_active_imgs = {
            "normal": cls._create_rounded_button_image(
                root, palette["NAV_ACTIVE_BG"], bg_color=palette["BG_HEADER"]
            ),
            "active": cls._create_rounded_button_image(
                root, palette["NAV_ACTIVE_BG"], bg_color=palette["BG_HEADER"]
            ),
            "pressed": cls._create_rounded_button_image(
                root, palette["NAV_ACTIVE_BG"], bg_color=palette["BG_HEADER"]
            ),
            "disabled": cls._create_rounded_button_image(
                root, palette["NAV_ACTIVE_BG"], bg_color=palette["BG_HEADER"]
            ),
        }
        sidebar_imgs = {
            "normal": cls._create_rounded_button_image(
                root, palette["BG_SIDEBAR"], bg_color=palette["BG_SIDEBAR"], radius=12
            ),
            "active": cls._create_rounded_button_image(
                root, palette["SIDEBAR_HOVER_BG"], bg_color=palette["BG_SIDEBAR"], radius=12
            ),
            "pressed": cls._create_rounded_button_image(
                root, palette["SIDEBAR_ACTIVE_BG"], bg_color=palette["BG_SIDEBAR"], radius=12
            ),
            "disabled": cls._create_rounded_button_image(
                root, palette["BG_SIDEBAR"], bg_color=palette["BG_SIDEBAR"], radius=12
            ),
        }
        sidebar_active_imgs = {
            "normal": cls._create_rounded_button_image(
                root, palette["SIDEBAR_ACTIVE_BG"], bg_color=palette["BG_SIDEBAR"], radius=12
            ),
            "active": cls._create_rounded_button_image(
                root, palette["SIDEBAR_ACTIVE_BG"], bg_color=palette["BG_SIDEBAR"], radius=12
            ),
            "pressed": cls._create_rounded_button_image(
                root, palette["SIDEBAR_ACTIVE_BG"], bg_color=palette["BG_SIDEBAR"], radius=12
            ),
            "disabled": cls._create_rounded_button_image(
                root, palette["SIDEBAR_ACTIVE_BG"], bg_color=palette["BG_SIDEBAR"], radius=12
            ),
        }

        bold_font = (cls.FONT_FAMILY, 10, "bold")
        regular_font = (cls.FONT_FAMILY, 10)

        cls._register_rounded_button_style(
            root, style, "Primary.TButton", f"RoundedPrimary_{slug}.bg",
            primary_imgs, palette["BG_CARD"], (14, 6), "white", "#E2E8F0", bold_font,
        )
        cls._register_rounded_button_style(
            root, style, "AppPrimary.TButton", f"RoundedAppPrimary_{slug}.bg",
            primary_imgs, palette["BG_APP"], (14, 6), "white", "#E2E8F0", bold_font,
        )
        cls._register_rounded_button_style(
            root, style, "Secondary.TButton", f"RoundedSecondary_{slug}.bg",
            secondary_imgs, palette["BG_CARD"], (12, 5),
            palette["BTN_SEC_FG"], palette["BTN_SEC_DISABLED_FG"], regular_font,
        )
        cls._register_rounded_button_style(
            root, style, "AppSecondary.TButton", f"RoundedAppSecondary_{slug}.bg",
            secondary_imgs, palette["BG_APP"], (12, 5),
            palette["BTN_SEC_FG"], palette["BTN_SEC_DISABLED_FG"], regular_font,
        )
        cls._register_rounded_button_style(
            root, style, "HeaderPrimary.TButton", f"RoundedHeaderPrimary_{slug}.bg",
            header_primary_imgs, palette["BG_HEADER"], (14, 6), "white", "#CBD5E1", bold_font,
        )
        cls._register_rounded_button_style(
            root, style, "HeaderSecondary.TButton", f"RoundedHeaderSecondary_{slug}.bg",
            header_secondary_imgs, palette["BG_HEADER"], (12, 5),
            palette["HEADER_BTN_FG"], palette["HEADER_BTN_DISABLED_FG"], regular_font,
        )
        cls._register_rounded_button_style(
            root, style, "Nav.TButton", f"RoundedNav_{slug}.bg",
            nav_imgs, palette["BG_HEADER"], (14, 6),
            palette["HEADER_TEXT"], palette["HEADER_SUBTEXT"], regular_font,
        )
        cls._register_rounded_button_style(
            root, style, "NavActive.TButton", f"RoundedNavActive_{slug}.bg",
            nav_active_imgs, palette["BG_HEADER"], (14, 6),
            palette["NAV_ACTIVE_FG"], palette["NAV_ACTIVE_FG"], bold_font,
        )
        cls._register_rounded_button_style(
            root, style, "SidebarItem.TButton", f"RoundedSidebar_{slug}.bg",
            sidebar_imgs, palette["BG_SIDEBAR"], (12, 7),
            palette["TEXT_PRIMARY"], palette["TEXT_SECONDARY"], regular_font,
        )
        cls._register_rounded_button_style(
            root, style, "SidebarItemActive.TButton", f"RoundedSidebarActive_{slug}.bg",
            sidebar_active_imgs, palette["BG_SIDEBAR"], (12, 7),
            palette["SIDEBAR_ACTIVE_FG"], palette["SIDEBAR_ACTIVE_FG"], bold_font,
        )

    @classmethod
    def apply(cls, root, theme_name=None):
        """configure the selected ttk palette on the root window (live-switch safe)."""
        if theme_name in cls.THEMES:
            cls._current_theme_name = theme_name
        palette = cls.get_palette(cls._current_theme_name)
        slug = cls._current_theme_name.lower().replace(" ", "_")

        # sync semantic class attributes for helpers referencing AppTheme.*
        cls.BG_APP = palette["BG_APP"]
        cls.BG_CARD = palette["BG_CARD"]
        cls.BG_HEADER = palette["BG_HEADER"]
        cls.BG_SIDEBAR = palette["BG_SIDEBAR"]
        cls.BG_SUBTLE = palette["BG_SUBTLE"]
        cls.BORDER = palette["BORDER"]
        cls.TEXT_PRIMARY = palette["TEXT_PRIMARY"]
        cls.TEXT_SECONDARY = palette["TEXT_SECONDARY"]
        cls.HEADER_TEXT = palette["HEADER_TEXT"]
        cls.HEADER_SUBTEXT = palette["HEADER_SUBTEXT"]
        cls.ACCENT = palette["ACCENT"]
        cls.ACCENT_HOVER = palette["ACCENT_HOVER"]
        cls.ACCENT_PRESSED = palette["ACCENT_PRESSED"]
        cls.ZEBRA_ROW = palette["ZEBRA_ROW"]
        cls.SELECT_BG = palette["SELECT_BG"]
        cls.EVIDENCE_BG = palette["EVIDENCE_BG"]

        style = ttk.Style(root)
        available_themes = style.theme_names()
        if "clam" in available_themes:
            style.theme_use("clam")

        root.configure(bg=palette["BG_APP"])

        style.configure(
            ".",
            background=palette["BG_APP"],
            foreground=palette["TEXT_PRIMARY"],
            font=(cls.FONT_FAMILY, 10),
        )
        style.configure("TFrame", background=palette["BG_APP"])
        style.configure("Sidebar.TFrame", background=palette["BG_SIDEBAR"], relief="flat")
        style.configure("Card.TFrame", background=palette["BG_CARD"], relief="flat")
        style.configure("KpiCard.TFrame", background=palette["BG_CARD"], bordercolor=palette["BORDER"], relief="solid")
        style.configure(
            "Card.TLabelframe",
            background=palette["BG_CARD"],
            bordercolor=palette["BORDER"],
            relief="solid",
            borderwidth=1,
        )
        style.configure(
            "Card.TLabelframe.Label",
            background=palette["BG_CARD"],
            foreground=palette["TEXT_PRIMARY"],
            font=(cls.FONT_FAMILY, 10, "bold"),
        )

        style.configure(
            "TLabel",
            background=palette["BG_APP"],
            foreground=palette["TEXT_PRIMARY"],
        )
        style.configure(
            "Title.TLabel",
            background=palette["BG_HEADER"],
            foreground=palette["HEADER_TEXT"],
            font=(cls.FONT_FAMILY, 15, "bold"),
        )
        style.configure(
            "Subtitle.TLabel",
            background=palette["BG_HEADER"],
            foreground=palette["HEADER_SUBTEXT"],
            font=(cls.FONT_FAMILY, 9),
        )
        style.configure(
            "SidebarTitle.TLabel",
            background=palette["BG_SIDEBAR"],
            foreground=palette["TEXT_SECONDARY"],
            font=(cls.FONT_FAMILY, 9, "bold"),
        )
        style.configure(
            "SidebarText.TLabel",
            background=palette["BG_SIDEBAR"],
            foreground=palette["TEXT_PRIMARY"],
            font=(cls.FONT_FAMILY, 10),
        )
        style.configure(
            "CardTitle.TLabel",
            background=palette["BG_CARD"],
            foreground=palette["TEXT_SECONDARY"],
            font=(cls.FONT_FAMILY, 9, "bold"),
        )
        style.configure(
            "KpiValue.TLabel",
            background=palette["BG_CARD"],
            foreground=palette["TEXT_PRIMARY"],
            font=(cls.FONT_FAMILY, 15, "bold"),
        )
        style.configure(
            "CardText.TLabel",
            background=palette["BG_CARD"],
            foreground=palette["TEXT_PRIMARY"],
            font=(cls.FONT_FAMILY, 10),
        )
        style.configure(
            "Muted.TLabel",
            background=palette["BG_CARD"],
            foreground=palette["TEXT_SECONDARY"],
            font=(cls.FONT_FAMILY, 9),
        )
        style.configure(
            "SectionHeader.TLabel",
            background=palette["BG_APP"],
            foreground=palette["TEXT_PRIMARY"],
            font=(cls.FONT_FAMILY, 12, "bold"),
        )

        # inputs & toggles
        style.configure(
            "TEntry",
            fieldbackground=palette["INPUT_BG"],
            foreground=palette["TEXT_PRIMARY"],
            bordercolor=palette["BORDER"],
            insertcolor=palette["TEXT_PRIMARY"],
        )
        style.configure(
            "TCombobox",
            fieldbackground=palette["INPUT_BG"],
            background=palette["BTN_SEC_BG"],
            foreground=palette["TEXT_PRIMARY"],
            bordercolor=palette["BORDER"],
            arrowcolor=palette["TEXT_PRIMARY"],
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", palette["INPUT_BG"]), ("disabled", palette["BG_SIDEBAR"])],
            foreground=[("readonly", palette["TEXT_PRIMARY"]), ("disabled", palette["TEXT_SECONDARY"])],
        )
        style.configure(
            "TSpinbox",
            fieldbackground=palette["INPUT_BG"],
            background=palette["BTN_SEC_BG"],
            foreground=palette["TEXT_PRIMARY"],
            bordercolor=palette["BORDER"],
            arrowcolor=palette["TEXT_PRIMARY"],
        )
        style.configure(
            "TCheckbutton",
            background=palette["BG_CARD"],
            foreground=palette["TEXT_PRIMARY"],
        )
        style.configure(
            "TRadiobutton",
            background=palette["BG_CARD"],
            foreground=palette["TEXT_PRIMARY"],
        )
        style.configure("TPanedwindow", background=palette["BG_APP"])

        style.configure(
            "TButton",
            relief="flat",
            borderwidth=0,
            focusthickness=0,
            padding=0,
        )
        cls._apply_rounded_button_styles(root, style, palette, slug)

        style.configure(
            "TNotebook",
            background=palette["BG_APP"],
            borderwidth=0,
        )
        style.configure(
            "TNotebook.Tab",
            background=palette["TAB_BG"],
            foreground=palette["TEXT_SECONDARY"],
            padding=(14, 7),
            font=(cls.FONT_FAMILY, 10, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", palette["BG_CARD"])],
            foreground=[("selected", palette["ACCENT"])],
        )

        style.configure(
            "Treeview",
            background=palette["BG_CARD"],
            fieldbackground=palette["BG_CARD"],
            foreground=palette["TEXT_PRIMARY"],
            bordercolor=palette["BORDER"],
            rowheight=26,
            font=(cls.FONT_FAMILY, 9),
        )
        style.configure(
            "Treeview.Heading",
            background=palette["BG_SIDEBAR"],
            foreground=palette["TEXT_PRIMARY"],
            bordercolor=palette["BORDER"],
            font=(cls.FONT_FAMILY, 9, "bold"),
            padding=(8, 5),
        )
        style.map(
            "Treeview",
            background=[("selected", palette["SELECT_BG"])],
            foreground=[("selected", palette["TEXT_PRIMARY"])],
        )
