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
            "NAV_ACTIVE_BORDER": "#9AA5B4",
            "NAV_HOVER_BG": "#CFD5DC",
            "NAV_TRACK_BG": "#C4CBD4",
            "NAV_TRACK_BORDER": "#AEB7C4",
            "NAV_INACTIVE_FG": "#334155",
            "HEADER_BTN_BG": "#EAEEF3",
            "HEADER_BTN_HOVER": "#CBD3DD",
            "HEADER_BTN_PRESSED": "#B6C0CC",
            "HEADER_BTN_DISABLED": "#E4E7EC",
            "HEADER_BTN_OUTLINE": "#B8C1CE",
            "HEADER_BTN_FG": "#1E293B",
            "HEADER_BTN_DISABLED_FG": "#94A3B8",
            "BTN_SEC_BG": "#EAEEF2",
            "BTN_SEC_HOVER": "#D9E0E8",
            "BTN_SEC_PRESSED": "#C5CFD9",
            "BTN_SEC_DISABLED": "#F1F5F9",
            "BTN_SEC_OUTLINE": "#A9B4C2",
            "BTN_OUTLINE": "#94A3B8",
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
            "NAV_ACTIVE_BG": "#253449",
            "NAV_ACTIVE_FG": "#F8FAFC",
            "NAV_ACTIVE_BORDER": "#60A5FA",
            "NAV_HOVER_BG": "#1E293B",
            "NAV_TRACK_BG": "#151F31",
            "NAV_TRACK_BORDER": "#2E3F5B",
            "NAV_INACTIVE_FG": "#94A3B8",
            "HEADER_BTN_BG": "#1E293B",
            "HEADER_BTN_HOVER": "#334155",
            "HEADER_BTN_PRESSED": "#475569",
            "HEADER_BTN_DISABLED": "#151E2E",
            "HEADER_BTN_OUTLINE": "#3E4F69",
            "HEADER_BTN_FG": "#F1F5F9",
            "HEADER_BTN_DISABLED_FG": "#64748B",
            "BTN_SEC_BG": "#283548",
            "BTN_SEC_HOVER": "#334155",
            "BTN_SEC_PRESSED": "#475569",
            "BTN_SEC_DISABLED": "#1A2434",
            "BTN_SEC_OUTLINE": "#4B5D78",
            "BTN_OUTLINE": "#526582",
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
            "NAV_ACTIVE_BORDER": "#D8DEE9",
            "NAV_HOVER_BG": "#3B4252",
            "NAV_TRACK_BG": "#1F242D",
            "NAV_TRACK_BORDER": "#434C5E",
            "NAV_INACTIVE_FG": "#D8DEE9",
            "HEADER_BTN_BG": "#3B4252",
            "HEADER_BTN_HOVER": "#4C566A",
            "HEADER_BTN_PRESSED": "#434C5E",
            "HEADER_BTN_DISABLED": "#272C36",
            "HEADER_BTN_OUTLINE": "#5E6B82",
            "HEADER_BTN_FG": "#ECEFF4",
            "HEADER_BTN_DISABLED_FG": "#6C778B",
            "BTN_SEC_BG": "#E5E9F0",
            "BTN_SEC_HOVER": "#D8DEE9",
            "BTN_SEC_PRESSED": "#CBD2DF",
            "BTN_SEC_DISABLED": "#F1F3F7",
            "BTN_SEC_OUTLINE": "#A8B5C8",
            "BTN_OUTLINE": "#81A1C1",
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
            "NAV_ACTIVE_BORDER": "#B0A494",
            "NAV_HOVER_BG": "#DDD5C7",
            "NAV_TRACK_BG": "#CFC5B6",
            "NAV_TRACK_BORDER": "#BCB09E",
            "NAV_INACTIVE_FG": "#44403C",
            "HEADER_BTN_BG": "#F5F1EB",
            "HEADER_BTN_HOVER": "#DFD7CA",
            "HEADER_BTN_PRESSED": "#CFC4B4",
            "HEADER_BTN_DISABLED": "#EFEAE1",
            "HEADER_BTN_OUTLINE": "#C2B6A4",
            "HEADER_BTN_FG": "#292524",
            "HEADER_BTN_DISABLED_FG": "#A8A29E",
            "BTN_SEC_BG": "#EFEBE3",
            "BTN_SEC_HOVER": "#E4DDD1",
            "BTN_SEC_PRESSED": "#D6CDBD",
            "BTN_SEC_DISABLED": "#F6F3ED",
            "BTN_SEC_OUTLINE": "#BEB3A2",
            "BTN_OUTLINE": "#ADA08E",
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
            "NAV_ACTIVE_BORDER": "#8EA597",
            "NAV_HOVER_BG": "#CFDAD2",
            "NAV_TRACK_BG": "#BFCFC5",
            "NAV_TRACK_BORDER": "#A7BAB0",
            "NAV_INACTIVE_FG": "#284033",
            "HEADER_BTN_BG": "#EDF3EF",
            "HEADER_BTN_HOVER": "#CEDAD2",
            "HEADER_BTN_PRESSED": "#B9C9BE",
            "HEADER_BTN_DISABLED": "#E4ECE7",
            "HEADER_BTN_OUTLINE": "#A8BCB0",
            "HEADER_BTN_FG": "#1C2E24",
            "HEADER_BTN_DISABLED_FG": "#8DA095",
            "BTN_SEC_BG": "#E6EEE8",
            "BTN_SEC_HOVER": "#D5E2D9",
            "BTN_SEC_PRESSED": "#C2D3C7",
            "BTN_SEC_DISABLED": "#F0F5F2",
            "BTN_SEC_OUTLINE": "#A6BBB0",
            "BTN_OUTLINE": "#90A89A",
            "BTN_SEC_FG": "#1C2E24",
            "BTN_SEC_DISABLED_FG": "#8DA095",
            "INPUT_BG": "#FFFFFF",
            "TAB_BG": "#DFEAE2",
        },
        "Twilight Mocha": {
            "IS_DARK": True,
            "BG_APP": "#1C1917",
            "BG_CARD": "#262220",
            "BG_HEADER": "#151210",
            "BG_SIDEBAR": "#211D1B",
            "BG_SUBTLE": "#1A1715",
            "BORDER": "#3F3834",
            "TEXT_PRIMARY": "#EDE6DF",
            "TEXT_SECONDARY": "#A89B90",
            "HEADER_TEXT": "#F5EFE9",
            "HEADER_SUBTEXT": "#B8ABA0",
            "ACCENT": "#B97A4B",
            "ACCENT_HOVER": "#9F6337",
            "ACCENT_PRESSED": "#7F4D28",
            "ACCENT_DISABLED": "#574C44",
            "ZEBRA_ROW": "#2B2623",
            "SELECT_BG": "#4A3628",
            "EVIDENCE_BG": "#6B4E24",
            "SIDEBAR_ACTIVE_BG": "#B97A4B",
            "SIDEBAR_ACTIVE_FG": "#FFFFFF",
            "SIDEBAR_HOVER_BG": "#302A26",
            "NAV_ACTIVE_BG": "#352E2A",
            "NAV_ACTIVE_FG": "#FAF5F0",
            "NAV_ACTIVE_BORDER": "#D99B66",
            "NAV_HOVER_BG": "#2A2421",
            "NAV_TRACK_BG": "#1E1A18",
            "NAV_TRACK_BORDER": "#3E3631",
            "NAV_INACTIVE_FG": "#B5A89D",
            "HEADER_BTN_BG": "#292421",
            "HEADER_BTN_HOVER": "#3A332F",
            "HEADER_BTN_PRESSED": "#4A413C",
            "HEADER_BTN_DISABLED": "#1F1B19",
            "HEADER_BTN_OUTLINE": "#463E39",
            "HEADER_BTN_FG": "#F2EBE4",
            "HEADER_BTN_DISABLED_FG": "#756960",
            "BTN_SEC_BG": "#312C29",
            "BTN_SEC_HOVER": "#3E3733",
            "BTN_SEC_PRESSED": "#4C443F",
            "BTN_SEC_DISABLED": "#231F1D",
            "BTN_SEC_OUTLINE": "#4A423C",
            "BTN_OUTLINE": "#5C524B",
            "BTN_SEC_FG": "#EDE6DF",
            "BTN_SEC_DISABLED_FG": "#756960",
            "INPUT_BG": "#191614",
            "TAB_BG": "#231F1D",
        },
        "Deep Pine": {
            "IS_DARK": True,
            "BG_APP": "#131B18",
            "BG_CARD": "#1B2622",
            "BG_HEADER": "#0E1512",
            "BG_SIDEBAR": "#17201C",
            "BG_SUBTLE": "#121A17",
            "BORDER": "#2E4039",
            "TEXT_PRIMARY": "#E4EFE9",
            "TEXT_SECONDARY": "#91ADA0",
            "HEADER_TEXT": "#ECF5F0",
            "HEADER_SUBTEXT": "#9BB8AA",
            "ACCENT": "#3D8B68",
            "ACCENT_HOVER": "#317355",
            "ACCENT_PRESSED": "#255942",
            "ACCENT_DISABLED": "#3E544A",
            "ZEBRA_ROW": "#1E2B26",
            "SELECT_BG": "#234939",
            "EVIDENCE_BG": "#5C4D1F",
            "SIDEBAR_ACTIVE_BG": "#3D8B68",
            "SIDEBAR_ACTIVE_FG": "#FFFFFF",
            "SIDEBAR_HOVER_BG": "#23322C",
            "NAV_ACTIVE_BG": "#263831",
            "NAV_ACTIVE_FG": "#F0F7F4",
            "NAV_ACTIVE_BORDER": "#58A67D",
            "NAV_HOVER_BG": "#1E2B25",
            "NAV_TRACK_BG": "#151E1A",
            "NAV_TRACK_BORDER": "#2E4038",
            "NAV_INACTIVE_FG": "#9BB8AA",
            "HEADER_BTN_BG": "#1D2A24",
            "HEADER_BTN_HOVER": "#2A3B33",
            "HEADER_BTN_PRESSED": "#364C42",
            "HEADER_BTN_DISABLED": "#151F1B",
            "HEADER_BTN_OUTLINE": "#354940",
            "HEADER_BTN_FG": "#E4EFE9",
            "HEADER_BTN_DISABLED_FG": "#5E786C",
            "BTN_SEC_BG": "#22302A",
            "BTN_SEC_HOVER": "#2C3E36",
            "BTN_SEC_PRESSED": "#374D43",
            "BTN_SEC_DISABLED": "#18221E",
            "BTN_SEC_OUTLINE": "#374C42",
            "BTN_OUTLINE": "#466155",
            "BTN_SEC_FG": "#E4EFE9",
            "BTN_SEC_DISABLED_FG": "#5E786C",
            "INPUT_BG": "#111815",
            "TAB_BG": "#17211D",
        },
        "Dusk Lavender": {
            "IS_DARK": True,
            "BG_APP": "#181825",
            "BG_CARD": "#222234",
            "BG_HEADER": "#12121D",
            "BG_SIDEBAR": "#1C1C2B",
            "BG_SUBTLE": "#161622",
            "BORDER": "#373752",
            "TEXT_PRIMARY": "#E9E8F6",
            "TEXT_SECONDARY": "#A09FC0",
            "HEADER_TEXT": "#F1F0FA",
            "HEADER_SUBTEXT": "#A8A7C8",
            "ACCENT": "#7560D1",
            "ACCENT_HOVER": "#614CB8",
            "ACCENT_PRESSED": "#4C3B96",
            "ACCENT_DISABLED": "#4C4966",
            "ZEBRA_ROW": "#26263A",
            "SELECT_BG": "#3A3363",
            "EVIDENCE_BG": "#5F4B28",
            "SIDEBAR_ACTIVE_BG": "#7560D1",
            "SIDEBAR_ACTIVE_FG": "#FFFFFF",
            "SIDEBAR_HOVER_BG": "#2A2A40",
            "NAV_ACTIVE_BG": "#2E2E47",
            "NAV_ACTIVE_FG": "#F6F5FC",
            "NAV_ACTIVE_BORDER": "#9B87F5",
            "NAV_HOVER_BG": "#232338",
            "NAV_TRACK_BG": "#1A1A29",
            "NAV_TRACK_BORDER": "#393957",
            "NAV_INACTIVE_FG": "#A5A4C4",
            "HEADER_BTN_BG": "#222235",
            "HEADER_BTN_HOVER": "#30304B",
            "HEADER_BTN_PRESSED": "#3E3E60",
            "HEADER_BTN_DISABLED": "#191928",
            "HEADER_BTN_OUTLINE": "#404062",
            "HEADER_BTN_FG": "#E9E8F6",
            "HEADER_BTN_DISABLED_FG": "#69688A",
            "BTN_SEC_BG": "#2A2A40",
            "BTN_SEC_HOVER": "#363652",
            "BTN_SEC_PRESSED": "#434366",
            "BTN_SEC_DISABLED": "#1E1E2E",
            "BTN_SEC_OUTLINE": "#434366",
            "BTN_OUTLINE": "#555580",
            "BTN_SEC_FG": "#E9E8F6",
            "BTN_SEC_DISABLED_FG": "#69688A",
            "INPUT_BG": "#151521",
            "TAB_BG": "#1D1D2C",
        },
        "Obsidian Neon": {
            "IS_DARK": True,
            "BG_APP": "#090B10",
            "BG_CARD": "#121620",
            "BG_HEADER": "#05070B",
            "BG_SIDEBAR": "#0D1119",
            "BG_SUBTLE": "#0B0E15",
            "BORDER": "#2E3A50",
            "TEXT_PRIMARY": "#FFFFFF",
            "TEXT_SECONDARY": "#A5B4CF",
            "HEADER_TEXT": "#FFFFFF",
            "HEADER_SUBTEXT": "#94A3B8",
            "ACCENT": "#0891B2",
            "ACCENT_HOVER": "#06B6D4",
            "ACCENT_PRESSED": "#0E7490",
            "ACCENT_DISABLED": "#334155",
            "ZEBRA_ROW": "#161C29",
            "SELECT_BG": "#124257",
            "EVIDENCE_BG": "#6B4212",
            "SIDEBAR_ACTIVE_BG": "#0891B2",
            "SIDEBAR_ACTIVE_FG": "#FFFFFF",
            "SIDEBAR_HOVER_BG": "#1A2233",
            "NAV_ACTIVE_BG": "#162030",
            "NAV_ACTIVE_FG": "#FFFFFF",
            "NAV_ACTIVE_BORDER": "#22D3EE",
            "NAV_HOVER_BG": "#111824",
            "NAV_TRACK_BG": "#0E131D",
            "NAV_TRACK_BORDER": "#2B384E",
            "NAV_INACTIVE_FG": "#94A3B8",
            "HEADER_BTN_BG": "#141A26",
            "HEADER_BTN_HOVER": "#1F293B",
            "HEADER_BTN_PRESSED": "#2B3850",
            "HEADER_BTN_DISABLED": "#0D1119",
            "HEADER_BTN_OUTLINE": "#3B4B66",
            "HEADER_BTN_FG": "#FFFFFF",
            "HEADER_BTN_DISABLED_FG": "#64748B",
            "BTN_SEC_BG": "#19202E",
            "BTN_SEC_HOVER": "#242E42",
            "BTN_SEC_PRESSED": "#313F59",
            "BTN_SEC_DISABLED": "#10151F",
            "BTN_SEC_OUTLINE": "#3B4C69",
            "BTN_OUTLINE": "#4F668C",
            "BTN_SEC_FG": "#FFFFFF",
            "BTN_SEC_DISABLED_FG": "#64748B",
            "INPUT_BG": "#0A0D14",
            "TAB_BG": "#0E131C",
        },
        "Cobalt Crisp": {
            "IS_DARK": False,
            "BG_APP": "#F5F7FA",
            "BG_CARD": "#FFFFFF",
            "BG_HEADER": "#0F172A",
            "BG_SIDEBAR": "#E8EDF5",
            "BG_SUBTLE": "#F8FAFC",
            "BORDER": "#94A3B8",
            "TEXT_PRIMARY": "#090D16",
            "TEXT_SECONDARY": "#334155",
            "HEADER_TEXT": "#FFFFFF",
            "HEADER_SUBTEXT": "#CBD5E1",
            "ACCENT": "#1D4ED8",
            "ACCENT_HOVER": "#1E40AF",
            "ACCENT_PRESSED": "#1E3A8A",
            "ACCENT_DISABLED": "#94A3B8",
            "ZEBRA_ROW": "#EEF3FA",
            "SELECT_BG": "#BFDBFE",
            "EVIDENCE_BG": "#FDE047",
            "SIDEBAR_ACTIVE_BG": "#1D4ED8",
            "SIDEBAR_ACTIVE_FG": "#FFFFFF",
            "SIDEBAR_HOVER_BG": "#D8E1EE",
            "NAV_ACTIVE_BG": "#FFFFFF",
            "NAV_ACTIVE_FG": "#0F172A",
            "NAV_ACTIVE_BORDER": "#60A5FA",
            "NAV_HOVER_BG": "#1E293B",
            "NAV_TRACK_BG": "#090E1A",
            "NAV_TRACK_BORDER": "#334155",
            "NAV_INACTIVE_FG": "#CBD5E1",
            "HEADER_BTN_BG": "#1E293B",
            "HEADER_BTN_HOVER": "#334155",
            "HEADER_BTN_PRESSED": "#475569",
            "HEADER_BTN_DISABLED": "#151F33",
            "HEADER_BTN_OUTLINE": "#475569",
            "HEADER_BTN_FG": "#FFFFFF",
            "HEADER_BTN_DISABLED_FG": "#64748B",
            "BTN_SEC_BG": "#E2E8F0",
            "BTN_SEC_HOVER": "#CBD5E1",
            "BTN_SEC_PRESSED": "#94A3B8",
            "BTN_SEC_DISABLED": "#F1F5F9",
            "BTN_SEC_OUTLINE": "#64748B",
            "BTN_OUTLINE": "#475569",
            "BTN_SEC_FG": "#090D16",
            "BTN_SEC_DISABLED_FG": "#64748B",
            "INPUT_BG": "#FFFFFF",
            "TAB_BG": "#DCE3EE",
        },
        "Crimson Ink": {
            "IS_DARK": False,
            "BG_APP": "#F4F4F5",
            "BG_CARD": "#FFFFFF",
            "BG_HEADER": "#18181B",
            "BG_SIDEBAR": "#E4E4E7",
            "BG_SUBTLE": "#FAFAFA",
            "BORDER": "#A1A1AA",
            "TEXT_PRIMARY": "#09090B",
            "TEXT_SECONDARY": "#3F3F46",
            "HEADER_TEXT": "#FFFFFF",
            "HEADER_SUBTEXT": "#D4D4D8",
            "ACCENT": "#DC2626",
            "ACCENT_HOVER": "#B91C1C",
            "ACCENT_PRESSED": "#991B1B",
            "ACCENT_DISABLED": "#A1A1AA",
            "ZEBRA_ROW": "#F4F4F6",
            "SELECT_BG": "#FECACA",
            "EVIDENCE_BG": "#FDE047",
            "SIDEBAR_ACTIVE_BG": "#DC2626",
            "SIDEBAR_ACTIVE_FG": "#FFFFFF",
            "SIDEBAR_HOVER_BG": "#D4D4D8",
            "NAV_ACTIVE_BG": "#FFFFFF",
            "NAV_ACTIVE_FG": "#09090B",
            "NAV_ACTIVE_BORDER": "#F87171",
            "NAV_HOVER_BG": "#27272A",
            "NAV_TRACK_BG": "#09090B",
            "NAV_TRACK_BORDER": "#3F3F46",
            "NAV_INACTIVE_FG": "#D4D4D8",
            "HEADER_BTN_BG": "#27272A",
            "HEADER_BTN_HOVER": "#3F3F46",
            "HEADER_BTN_PRESSED": "#52525B",
            "HEADER_BTN_DISABLED": "#1D1D21",
            "HEADER_BTN_OUTLINE": "#52525B",
            "HEADER_BTN_FG": "#FFFFFF",
            "HEADER_BTN_DISABLED_FG": "#71717A",
            "BTN_SEC_BG": "#E4E4E7",
            "BTN_SEC_HOVER": "#D4D4D8",
            "BTN_SEC_PRESSED": "#A1A1AA",
            "BTN_SEC_DISABLED": "#F4F4F5",
            "BTN_SEC_OUTLINE": "#71717A",
            "BTN_OUTLINE": "#52525B",
            "BTN_SEC_FG": "#09090B",
            "BTN_SEC_DISABLED_FG": "#71717A",
            "INPUT_BG": "#FFFFFF",
            "TAB_BG": "#DEDEE2",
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
            "normal": cls._create_rounded_button_image(
                root, palette["ACCENT"], outline_color=palette["ACCENT_PRESSED"]
            ),
            "active": cls._create_rounded_button_image(
                root, palette["ACCENT_HOVER"], outline_color=palette["ACCENT_PRESSED"]
            ),
            "pressed": cls._create_rounded_button_image(
                root, palette["ACCENT_PRESSED"], outline_color=palette["ACCENT_PRESSED"]
            ),
            "disabled": cls._create_rounded_button_image(
                root, palette["ACCENT_DISABLED"], outline_color=palette["BTN_SEC_OUTLINE"]
            ),
        }
        secondary_imgs = {
            "normal": cls._create_rounded_button_image(
                root, palette["BTN_SEC_BG"], outline_color=palette["BTN_OUTLINE"]
            ),
            "active": cls._create_rounded_button_image(
                root, palette["BTN_SEC_HOVER"], outline_color=palette["TEXT_SECONDARY"]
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
                root,
                palette["ACCENT"],
                outline_color=palette["ACCENT_PRESSED"],
                bg_color=palette["BG_HEADER"],
            ),
            "active": cls._create_rounded_button_image(
                root,
                palette["ACCENT_HOVER"],
                outline_color=palette["ACCENT_PRESSED"],
                bg_color=palette["BG_HEADER"],
            ),
            "pressed": cls._create_rounded_button_image(
                root,
                palette["ACCENT_PRESSED"],
                outline_color=palette["ACCENT_PRESSED"],
                bg_color=palette["BG_HEADER"],
            ),
            "disabled": cls._create_rounded_button_image(
                root,
                palette["ACCENT_DISABLED"],
                outline_color=palette["HEADER_BTN_OUTLINE"],
                bg_color=palette["BG_HEADER"],
            ),
        }
        header_secondary_imgs = {
            "normal": cls._create_rounded_button_image(
                root,
                palette["HEADER_BTN_BG"],
                outline_color=palette["BTN_OUTLINE"],
                bg_color=palette["BG_HEADER"],
            ),
            "active": cls._create_rounded_button_image(
                root,
                palette["HEADER_BTN_HOVER"],
                outline_color=palette["TEXT_SECONDARY"],
                bg_color=palette["BG_HEADER"],
            ),
            "pressed": cls._create_rounded_button_image(
                root,
                palette["HEADER_BTN_PRESSED"],
                outline_color=palette["TEXT_SECONDARY"],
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
                root,
                palette["NAV_ACTIVE_BG"],
                outline_color=palette["NAV_ACTIVE_BORDER"],
                bg_color=palette["BG_HEADER"],
            ),
            "active": cls._create_rounded_button_image(
                root,
                palette["NAV_ACTIVE_BG"],
                outline_color=palette["NAV_ACTIVE_BORDER"],
                bg_color=palette["BG_HEADER"],
            ),
            "pressed": cls._create_rounded_button_image(
                root,
                palette["NAV_ACTIVE_BG"],
                outline_color=palette["NAV_ACTIVE_BORDER"],
                bg_color=palette["BG_HEADER"],
            ),
            "disabled": cls._create_rounded_button_image(
                root,
                palette["NAV_ACTIVE_BG"],
                outline_color=palette["NAV_ACTIVE_BORDER"],
                bg_color=palette["BG_HEADER"],
            ),
        }
        sidebar_imgs = {
            "normal": cls._create_rounded_button_image(
                root, palette["BG_SIDEBAR"], bg_color=palette["BG_SIDEBAR"], radius=12
            ),
            "active": cls._create_rounded_button_image(
                root,
                palette["SIDEBAR_HOVER_BG"],
                outline_color=palette["BTN_OUTLINE"],
                bg_color=palette["BG_SIDEBAR"],
                radius=12,
            ),
            "pressed": cls._create_rounded_button_image(
                root,
                palette["SIDEBAR_ACTIVE_BG"],
                outline_color=palette["ACCENT_PRESSED"],
                bg_color=palette["BG_SIDEBAR"],
                radius=12,
            ),
            "disabled": cls._create_rounded_button_image(
                root, palette["BG_SIDEBAR"], bg_color=palette["BG_SIDEBAR"], radius=12
            ),
        }
        sidebar_active_imgs = {
            "normal": cls._create_rounded_button_image(
                root,
                palette["SIDEBAR_ACTIVE_BG"],
                outline_color=palette["ACCENT_PRESSED"],
                bg_color=palette["BG_SIDEBAR"],
                radius=12,
            ),
            "active": cls._create_rounded_button_image(
                root,
                palette["SIDEBAR_ACTIVE_BG"],
                outline_color=palette["ACCENT_PRESSED"],
                bg_color=palette["BG_SIDEBAR"],
                radius=12,
            ),
            "pressed": cls._create_rounded_button_image(
                root,
                palette["SIDEBAR_ACTIVE_BG"],
                outline_color=palette["ACCENT_PRESSED"],
                bg_color=palette["BG_SIDEBAR"],
                radius=12,
            ),
            "disabled": cls._create_rounded_button_image(
                root,
                palette["SIDEBAR_ACTIVE_BG"],
                outline_color=palette["ACCENT_PRESSED"],
                bg_color=palette["BG_SIDEBAR"],
                radius=12,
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
