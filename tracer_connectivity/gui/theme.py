"""Visual identity of the desktop application: a light theme ("Atlas": cool white and
slate, one cobalt accent) and a dark theme ("Graphite": neutral dark grey, soft periwinkle
accent). Figures keep their white background in both. Every colour is a token in COLORS;
the small SVG indicators used by the stylesheet are generated from the same values.
"""

import tempfile
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / "assets"
FONTS = ASSETS / "fonts"

THEMES = {
    "light": {"name": "Light", "dark": False, "glow": 0.1, "shadow": 34,
              "logo": {"tile": "#1f4fb8", "edge_a": "#ffffff", "edge_b": "#c9d7f5",
                       "node": "#ffffff", "hub": "#ffffff"},
              "colors": {
                "rail": "#eef1f6", "bg": "#f6f8fb", "panel": "#ffffff", "surface": "#ffffff",
                "surface2": "#f2f5f9", "surface3": "#e3e9f1", "border": "#e2e7ee",
                "border2": "#cdd5e0", "text": "#0f1c30", "text2": "#4a5770", "muted": "#8792a6",
                "accent": "#1f4fb8", "accent2": "#1f4fb8", "accent_text": "#ffffff",
                "accent_soft": "#e8eefa", "blue_soft": "#e8eefa", "warning": "#b4620b",
                "warning_soft": "#fdf1e2", "danger": "#b42318", "danger_soft": "#fde8e6",
                "success": "#1f4fb8", "lightbox": "#ffffff", "canvas": "#eef1f6",
                "tile": "rgba(255, 255, 255, 0.94)", "accent_border": "#bccdf0",
                "accent_hover": "#2c5fd0", "accent2_hover": "#2c5fd0",
                "notice_border": "#f0d2a8",
                "danger_border": "#f0b8b2", "hover_border": "#bcc6d4", "focus_bg": "#ffffff",
                "alt_row": "#f8fafc", "on_highlight": "#ffffff",
              }},
    "dark": {"name": "Dark", "dark": True, "glow": 0.22, "shadow": 130,
             "logo": {"tile": "#26272c", "edge_a": "#9db8ff", "edge_b": "#6f86c4",
                      "node": "#ececee", "hub": "#9db8ff"},
             "colors": {
                "rail": "#111214", "bg": "#16171a", "panel": "#1a1b1e", "surface": "#1f2024",
                "surface2": "#26272c", "surface3": "#2f3036", "border": "#2a2b30",
                "border2": "#3a3b42", "text": "#ececee", "text2": "#a3a5ab", "muted": "#70737b",
                "accent": "#9db8ff", "accent2": "#9db8ff", "accent_text": "#0e1528",
                "accent_soft": "#252f46", "blue_soft": "#232c41", "warning": "#e0b25e",
                "warning_soft": "#322918", "danger": "#ee7b7b", "danger_soft": "#3a2224",
                "success": "#9db8ff", "lightbox": "#ffffff", "canvas": "#121315",
                "tile": "rgba(31, 32, 36, 0.9)", "accent_border": "#3a4a70",
                "accent_hover": "#b6caff",
                "accent2_hover": "#b6caff", "notice_border": "#5a4a2a", "danger_border": "#6a3638",
                "hover_border": "#4a4b53", "focus_bg": "#22232a", "alt_row": "#1b1c20",
                "on_highlight": "#0e1528",
             }},
}
CHOICES = ("system", "light", "dark")
COLORS = dict(THEMES["dark"]["colors"])   # the colours in use (updated in place by use())
CURRENT = "dark"
GLOW = THEMES["dark"]["glow"]             # strength of glows and halos (0 = flat)
SHADOW_ALPHA = THEMES["dark"]["shadow"]   # shadow under the figure in the viewer
LOGO = THEMES["dark"]["logo"]             # colours of the logo

FONT_UI = "Inter"
FONT_DISPLAY = "Inter Display"
FONT_MONO = "JetBrains Mono"
RADIUS = 10


def gradient(direction="h", a=None, b=None):
    a, b = a or COLORS["accent"], b or COLORS["accent2"]
    end = "x2:1, y2:0" if direction == "h" else "x2:1, y2:1"
    return f"qlineargradient(x1:0, y1:0, {end}, stop:0 {a}, stop:1 {b})"


# ---- generated indicator images ---------------------------------------------------------

def _indicators():
    c = COLORS
    svgs = {
        "switch_off": f'<svg xmlns="http://www.w3.org/2000/svg" width="36" height="20">'
                      f'<rect x="0.5" y="0.5" width="35" height="19" rx="9.5" '
                      f'fill="{c["surface2"]}"'
                      f' stroke="{c["border2"]}"/><circle cx="10" cy="10" r="6.5" '
                      f'fill="{c["muted"]}"/></svg>',
        "switch_on": f'<svg xmlns="http://www.w3.org/2000/svg" width="36" height="20">'
                     f'<defs><linearGradient id="g"><stop offset="0" stop-color="{c["accent"]}"/>'
                     f'<stop offset="1" stop-color="{c["accent2"]}"/></linearGradient></defs>'
                     f'<rect x="0" y="0" width="36" height="20" rx="10" fill="url(#g)"/>'
                     f'<circle cx="26" cy="10" r="7" fill="#ffffff"/></svg>',
        "switch_disabled": f'<svg xmlns="http://www.w3.org/2000/svg" width="36" height="20">'
                           f'<rect x="0.5" y="0.5" width="35" height="19" rx="9.5" '
                           f'fill="{c["panel"]}" stroke="{c["border"]}"/><circle cx="10" cy="10" '
                           f'r="6.5" fill="{c["border2"]}"/></svg>',
        "radio_off": f'<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18">'
                     f'<circle cx="9" cy="9" r="7.5" fill="{c["surface2"]}" '
                     f'stroke="{c["border2"]}" stroke-width="1.5"/></svg>',
        "radio_on": f'<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18">'
                    f'<circle cx="9" cy="9" r="7.5" fill="{c["surface2"]}" stroke="{c["accent"]}"'
                    f' stroke-width="1.5"/><circle cx="9" cy="9" r="4" '
                    f'fill="{c["accent"]}"/></svg>',
    }
    for name, colour in (("chevron_down", c["text2"]), ("chevron_up", c["text2"]),
                         ("branch_closed", c["muted"]), ("branch_open", c["muted"])):
        d = {"chevron_down": "M3 5 L7 9 L11 5", "chevron_up": "M3 9 L7 5 L11 9",
             "branch_closed": "M5 3 L9 7 L5 11", "branch_open": "M3 5 L7 9 L11 5"}[name]
        svgs[name] = (f'<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14">'
                      f'<path d="{d}" stroke="{colour}" stroke-width="1.6" fill="none" '
                      f'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    folder = Path(tempfile.gettempdir()) / "tracer_connectivity_theme"
    folder.mkdir(exist_ok=True)
    paths = {}
    for name, svg in svgs.items():
        path = folder / f"{name}_{CURRENT}.svg"        # per theme: Qt caches images by path
        if not path.exists() or path.read_text(encoding="utf-8") != svg:
            path.write_text(svg, encoding="utf-8")
        paths[name] = path.as_posix()
    return paths


def logo_path():
    """The logo, in the theme's colours when LOGO is set."""
    source = ASSETS / "logo.svg"
    if not LOGO:
        return source
    svg = source.read_text(encoding="utf-8")
    for old, key in (("#0f1730", "tile"), ("#3ff0a8", "hub"), ("#4c8dff", "edge_b"),
                     ("#eaf2ff", "node")):
        svg = svg.replace(old, LOGO[key])
    svg = svg.replace('stop offset="0" stop-color="' + LOGO["hub"] + '"/>',
                      'stop offset="0" stop-color="' + LOGO["edge_a"] + '"/>', 1)
    out = Path(tempfile.gettempdir()) / "tracer_connectivity_theme" / f"logo_{CURRENT}.svg"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg, encoding="utf-8")
    return out


# ---- stylesheet -------------------------------------------------------------------------

def stylesheet():
    c = dict(COLORS, r=RADIUS, r2=RADIUS - 4, ui=FONT_UI, display=FONT_DISPLAY,
             mono=FONT_MONO, grad=gradient(), grad_d=gradient("d"),
             grad_hover=gradient(a=COLORS["accent_hover"], b=COLORS["accent2_hover"]),
             **_indicators())
    return """
* {{ font-family: "{ui}"; }}
QMainWindow, QDialog, QMessageBox {{ background: {bg}; }}
QWidget {{ color: {text}; font-size: 10pt; }}
QLabel {{ background: transparent; }}
QToolTip {{ background: {surface2}; color: {text}; border: 1px solid {border2};
            padding: 6px 9px; border-radius: 6px; }}

/* ---- navigation rail ---- */
#rail {{ background: {rail}; border-right: 1px solid {border}; }}
#rail QToolButton {{ background: transparent; border: none; border-radius: 10px;
    color: {muted}; padding: 7px 2px 5px 2px; font-size: 8pt; font-weight: 600; }}
#rail QToolButton:hover {{ background: {surface}; color: {text}; }}
#rail QToolButton:checked {{ background: {accent_soft}; color: {accent}; }}
#railMark {{ background: {grad}; min-width: 3px; max-width: 3px; border-radius: 1px; }}

/* ---- setup column ---- */
#setup {{ background: {panel}; border-right: 1px solid {border}; }}
#setupScroll, #setupInner {{ background: {panel}; border: none; }}
#setupTitle {{ font-family: "{display}"; font-size: 15pt; font-weight: 700; }}
#setupSubtitle {{ color: {muted}; }}

/* ---- cards ---- */
QFrame[card="true"] {{ background: {surface}; border: 1px solid {border};
                       border-radius: {r}px; }}
QFrame[card="true"]:hover {{ border-color: {border2}; }}
#cardTitle {{ font-family: "{display}"; font-size: 11.5pt; font-weight: 600; }}
#stepBadge {{ background: {grad_d}; color: {accent_text}; border-radius: 11px;
    font-weight: 700; font-size: 9pt; min-width: 22px; max-width: 22px; min-height: 22px;
    max-height: 22px; }}
#sectionLabel {{ color: {muted}; font-weight: 700; font-size: 8pt; letter-spacing: 1px; }}
#hint {{ color: {muted}; font-size: 9pt; }}
#mono {{ font-family: "{mono}"; color: {text2}; }}

/* ---- stage ---- */
#stage {{ background: {bg}; }}
#runTitle {{ font-family: "{display}"; font-size: 20pt; font-weight: 700; }}
#runMeta {{ color: {muted}; font-family: "{mono}"; font-size: 9pt; }}
#kpi {{ background: {surface}; border: 1px solid {border}; border-radius: {r}px; }}
#kpi:hover {{ border-color: {border2}; }}
#kpiValue {{ font-family: "{display}"; font-size: 19pt; font-weight: 700; color: {text}; }}
#kpiLabel {{ color: {muted}; font-size: 8.5pt; font-weight: 600; }}
#kpiBar {{ background: {grad}; min-height: 2px; max-height: 2px; border-radius: 1px; }}

/* ---- welcome ---- */
#heroTitle {{ font-family: "{display}"; font-size: 30pt; font-weight: 700; }}
#heroAccent {{ font-family: "{display}"; font-size: 30pt; font-weight: 700; color: {accent}; }}
#stepTile {{ background: {tile}; border: 1px solid {border};
             border-radius: {r}px; }}
#stepNumber {{ font-family: "{mono}"; color: {accent}; font-size: 10pt; font-weight: 600; }}
#stepHead {{ font-family: "{display}"; font-size: 12pt; font-weight: 600; }}
#stepText {{ color: {text2}; }}
#notice {{ background: {warning_soft}; border: 1px solid {notice_border}; border-radius: {r}px; }}
#notice QLabel {{ color: {warning}; }}

/* ---- buttons ---- */
QPushButton {{ background: {surface2}; color: {text}; border: 1px solid {border2};
               border-radius: {r2}px; padding: 7px 14px; font-weight: 600; }}
QPushButton:hover {{ background: {surface3}; border-color: {accent2}; }}
QPushButton:pressed {{ background: {blue_soft}; }}
QPushButton:disabled {{ color: {muted}; background: {surface}; border-color: {border}; }}
QPushButton:focus {{ outline: none; }}
QPushButton[flat="true"] {{ background: transparent; border: 1px solid transparent;
    color: {text2}; padding: 5px 9px; }}
QPushButton[flat="true"]:hover {{ background: {surface2}; color: {text}; border-color: {border}; }}
QPushButton[flat="true"]:checked {{ background: {accent_soft}; color: {accent};
    border-color: {accent_border}; }}
QPushButton#primary {{ background: {grad}; color: {accent_text}; border: none;
    font-family: "{display}"; font-size: 11.5pt; font-weight: 700; padding: 12px 18px;
    border-radius: {r}px; }}
QPushButton#primary:hover {{ background: {grad_hover}; }}
QPushButton#primary:pressed {{ background: {accent}; }}
QPushButton#primary:disabled {{ background: {surface2}; color: {muted}; }}
QPushButton#secondary {{ background: transparent; border: 1px solid {accent}; color: {accent}; }}
QPushButton#secondary:hover {{ background: {accent_soft}; }}
QPushButton#danger {{ background: transparent; color: {danger};
    border: 1px solid {danger_border}; }}
QPushButton#danger:hover {{ background: {danger_soft}; border-color: {danger}; }}
QPushButton::menu-indicator {{ image: none; width: 0px; }}

/* ---- inputs ---- */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{ background: {surface2}; color: {text};
    border: 1px solid {border2}; border-radius: {r2}px; padding: 6px 9px;
    selection-background-color: {accent2}; selection-color: white; }}
QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover {{
    border-color: {hover_border}; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border: 1px solid {accent}; background: {focus_bg}; }}
QLineEdit:disabled {{ color: {muted}; background: {panel}; }}
QSpinBox, QDoubleSpinBox {{ font-family: "{mono}"; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url({chevron_down}); }}
QComboBox QAbstractItemView {{ background: {surface2}; color: {text}; border: 1px solid {border2};
    selection-background-color: {surface3}; selection-color: {accent}; outline: 0; padding: 4px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::down-button {{ border: none; width: 20px; background: transparent; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({chevron_up}); }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({chevron_down}); }}

QCheckBox {{ spacing: 11px; color: {text}; }}
QCheckBox::indicator {{ width: 36px; height: 20px; image: url({switch_off}); }}
QCheckBox::indicator:checked {{ image: url({switch_on}); }}
QCheckBox::indicator:disabled {{ image: url({switch_disabled}); }}
QCheckBox:disabled {{ color: {muted}; }}
QRadioButton {{ spacing: 7px; }}
QRadioButton::indicator {{ width: 18px; height: 18px; image: url({radio_off}); }}
QRadioButton::indicator:checked {{ image: url({radio_on}); }}

/* ---- trees, lists, tables ---- */
QTreeWidget, QListWidget, QTableView, QPlainTextEdit, QTextBrowser {{ background: {surface};
    color: {text}; border: 1px solid {border}; border-radius: {r2}px; outline: 0;
    selection-background-color: {surface3}; selection-color: {text}; }}
QTreeWidget {{ background: {panel}; }}
QTreeWidget::item {{ padding: 4px 2px; border-radius: 4px; }}
QTreeWidget::item:hover {{ background: {surface}; }}
QTreeWidget::item:selected {{ background: {accent_soft}; color: {accent}; }}
QTreeView::branch {{ background: transparent; }}
QTreeView::branch:has-children:!has-siblings:closed,
QTreeView::branch:closed:has-children:has-siblings {{ image: url({branch_closed}); }}
QTreeView::branch:open:has-children:!has-siblings,
QTreeView::branch:open:has-children:has-siblings {{ image: url({branch_open}); }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {surface}; color: {muted}; border: none;
    border-bottom: 1px solid {border}; padding: 7px 9px; font-weight: 700; font-size: 8.5pt; }}
QTableView {{ gridline-color: {border}; alternate-background-color: {alt_row};
              font-family: "{mono}"; font-size: 9pt; }}
QTableView::item {{ padding: 4px 8px; }}
QTableView::item:selected {{ background: {surface3}; color: {text}; }}
QTableCornerButton::section {{ background: {surface}; border: none; }}

QListWidget#chips {{ background: transparent; border: none; }}
QListWidget#chips::item {{ background: {accent_soft}; color: {accent};
    border: 1px solid {accent_border};
    border-radius: 13px; padding: 4px 12px; margin: 3px; font-family: "{mono}";
    font-weight: 600; }}
QListWidget#chips::item:hover {{ border-color: {accent}; }}
QListWidget#chips::item:selected {{ background: {accent}; color: {accent_text}; }}

QListWidget#thumbs {{ background: {panel}; border: none; border-right: 1px solid {border};
    border-radius: 0px; padding: 8px; }}
QListWidget#thumbs::item {{ border-radius: 8px; padding: 7px; margin: 3px 0px; color: {text2};
    border: 1px solid transparent; }}
QListWidget#thumbs::item:hover {{ background: {surface}; }}
QListWidget#thumbs::item:selected {{ background: {surface}; color: {accent};
    border: 1px solid {accent}; }}

QTabBar#segments {{ background: {surface}; border-radius: 9px; }}
QTabBar#segments::tab {{ background: transparent; color: {text2}; padding: 7px 10px;
    margin: 3px; border-radius: 7px; font-weight: 600; }}
QTabBar#segments::tab:selected {{ background: {surface3}; color: {text}; }}
QTabBar#segments::tab:hover:!selected {{ color: {text}; }}
QWidget#panelInner {{ background: transparent; }}
QFrame#railLine {{ background: {border}; }}
QPlainTextEdit#log {{ background: {rail}; font-family: "{mono}"; font-size: 9pt; color: {text2};
                      padding: 10px; border: 1px solid {border}; }}
QTextBrowser {{ padding: 6px; }}
QGraphicsView#lightbox {{ background: {rail}; border: 1px solid {border}; border-radius: {r}px; }}

/* ---- progress ---- */
QProgressBar {{ background: {surface2}; border: none; border-radius: 3px; max-height: 6px;
                min-height: 6px; color: transparent; }}
QProgressBar::chunk {{ background: {grad}; border-radius: 3px; }}
#statusText {{ color: {text2}; }}
#percent {{ font-family: "{mono}"; color: {accent}; font-weight: 600; }}

#noteWarn {{ background: {warning_soft}; color: {warning}; border-radius: {r2}px; }}

/* ---- toast ---- */
#toast {{ background: {surface2}; border: 1px solid {border2}; border-radius: {r}px; }}
#toastTitle {{ font-weight: 700; }}
#toastMark {{ background: {grad}; border-radius: 2px; min-width: 4px; max-width: 4px; }}

/* ---- scroll bars, splitters, menus ---- */
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 3px 2px; }}
QScrollBar::handle:vertical {{ background: {border2}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {muted}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px 3px; }}
QScrollBar::handle:horizontal {{ background: {border2}; border-radius: 3px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QSplitter::handle {{ background: {border}; }}
QMenu {{ background: {surface2}; border: 1px solid {border2}; padding: 5px; border-radius: 8px; }}
QMenu::item {{ padding: 7px 26px 7px 14px; border-radius: 6px; color: {text}; }}
QMenu::item:selected {{ background: {surface3}; color: {accent}; }}
QMenu::separator {{ height: 1px; background: {border2}; margin: 5px 8px; }}
QMessageBox QLabel {{ color: {text}; }}
QDialog QTextBrowser {{ background: {surface}; }}
""".format(**c)


# ---- icons ------------------------------------------------------------------------------

ICONS = {     # 24x24 line icons: SVG elements drawn with the icon colour
    "setup": '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
    "summary": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>'
               '<path d="M14 2v6h6M16 13H8M16 17H8M10 9H8"/>',
    "figures": '<path d="M3 3v18h18"/><path d="M7 15l4-5 3 3 5-7"/>',
    "tables": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M3 15h18M9 3v18"/>',
    "log": '<path d="M4 17l6-6-6-6M12 19h8"/>',
    "open": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.9 4.9l2.1 2.1M17 17l2.1 '
                '2.1M2 12h3M19 12h3M4.9 19.1L7 17M17 7l2.1-2.1"/>',
    "help": '<circle cx="12" cy="12" r="10"/>'
            '<path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3M12 17h.01"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
    "play": '<path d="M7 4l13 8-13 8z" fill="COLOR"/>',
    "window": '<path d="M15 3h6v6M10 14L21 3M21 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5'
              'a2 2 0 0 1 2-2h5"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5'
              'a2 2 0 0 1-2-2z"/>',
    "sliders": '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
    "fit": '<path d="M3 9V3h6M21 9V3h-6M3 15v6h6M21 15v6h-6"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "one": '<path d="M4 4h16v16H4z"/><path d="M10 9l2-1v8"/>',
    "download": '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
    "panel": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18"/>',
    "check": '<path d="M20 6L9 17l-5-5"/>',
    "x": '<path d="M18 6L6 18M6 6l12 12"/>',
    "group": '<rect x="3" y="3" width="7" height="7" rx="1"/>'
             '<rect x="14" y="3" width="7" height="7" rx="1"/>'
             '<rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 17.5h7M17.5 14v7"/>',
    "trash": '<path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14"/>',
    "palette": '<path d="M12 3a9 9 0 1 0 0 18c1.1 0 1.8-.8 1.8-1.7 0-.5-.2-.9-.5-1.2-.3-.3-.5-.7'
               '-.5-1.2 0-.9.8-1.7 1.7-1.7H16a5 5 0 0 0 5-5c0-4-4-7.2-9-7.2z"/>'
               '<circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/>'
               '<circle cx="14.5" cy="7" r="1"/>',
    "redraw": '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>',
}


def icon(name, color=None, active=None, size=20):
    """QIcon for a line icon: `color` normally, `active` when checked or hovered."""
    from PySide6.QtCore import QByteArray, QSize, Qt
    from PySide6.QtGui import QIcon, QPainter, QPixmap
    from PySide6.QtSvg import QSvgRenderer

    def pixmap(colour):
        body = ICONS[name].replace("COLOR", colour)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
               f'stroke="{colour}" stroke-width="1.8" stroke-linecap="round" '
               f'stroke-linejoin="round">{body}</svg>')
        renderer = QSvgRenderer(QByteArray(svg.encode()))
        pm = QPixmap(QSize(size * 2, size * 2))
        pm.fill(Qt.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.Antialiasing)
        renderer.render(painter)
        painter.end()
        pm.setDevicePixelRatio(2)
        return pm

    color = color or COLORS["text2"]
    active = active or COLORS["accent"]
    result = QIcon()
    result.addPixmap(pixmap(color), QIcon.Normal, QIcon.Off)
    result.addPixmap(pixmap(active), QIcon.Normal, QIcon.On)
    result.addPixmap(pixmap(COLORS["text"]), QIcon.Active, QIcon.Off)
    result.addPixmap(pixmap(active), QIcon.Active, QIcon.On)
    result.addPixmap(pixmap(COLORS["border2"]), QIcon.Disabled, QIcon.Off)
    return result


def load_fonts():
    from PySide6.QtGui import QFontDatabase

    for path in sorted(FONTS.glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))


# ---- light / dark ------------------------------------------------------------------------

_BOUND = []         # (widget, method, icon arguments): icons redrawn when the theme changes
_LISTENERS = []     # functions called after the theme changes


def is_dark():
    return THEMES[CURRENT]["dark"]


def system_theme():
    """'dark' or 'light' from the operating system (light if it cannot be read)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    try:
        scheme = QGuiApplication.styleHints().colorScheme()
        return "dark" if scheme == Qt.ColorScheme.Dark else "light"
    except AttributeError:          # Qt older than 6.5
        return "light"


def resolve(choice):
    return system_theme() if choice == "system" else (choice if choice in THEMES else "dark")


def use(name):
    """Make `name` ("light" or "dark") the current colours (widgets are not touched)."""
    global CURRENT, GLOW, SHADOW_ALPHA, LOGO
    spec = THEMES[name]
    CURRENT, GLOW, SHADOW_ALPHA, LOGO = name, spec["glow"], spec["shadow"], spec["logo"]
    COLORS.clear()
    COLORS.update(spec["colors"])


def bind_icon(widget, name, color=None, active=None, size=20, method="setIcon"):
    """Set a line icon whose colours are tokens ("muted", "accent"...), redrawn when the
    theme changes."""
    _BOUND.append((widget, method, name, color, active, size))
    _set_icon(widget, method, name, color, active, size)
    return widget


def _set_icon(widget, method, name, color, active, size):
    getattr(widget, method)(icon(name, COLORS.get(color, color), COLORS.get(active, active),
                                 size))


def on_change(function):
    _LISTENERS.append(function)


def saved_choice():
    from PySide6.QtCore import QSettings
    value = QSettings("Tracer Connectivity", "Tracer Connectivity").value("theme", "system")
    return value if value in CHOICES else "system"


def switch(app, choice, save=True):
    """Change the theme of the running application ("system", "light" or "dark")."""
    if save:
        from PySide6.QtCore import QSettings
        QSettings("Tracer Connectivity", "Tracer Connectivity").setValue("theme", choice)
    use(resolve(choice))
    _apply(app)
    alive = []
    for entry in _BOUND:
        try:
            _set_icon(entry[0], *entry[1:])
            alive.append(entry)
        except RuntimeError:        # the widget has been deleted
            pass
    _BOUND[:] = alive
    for function in list(_LISTENERS):
        function()


def apply(app, choice=None):
    """Set up the application with the saved (or given) theme."""
    use(resolve(choice or saved_choice()))
    _apply(app)


def _apply(app):
    from PySide6.QtGui import QColor, QFont, QIcon, QPalette

    load_fonts()
    app.setStyle("Fusion")
    font = QFont(FONT_UI)
    font.setPointSizeF(10)
    font.setHintingPreference(QFont.PreferNoHinting)
    app.setFont(font)
    palette = app.palette()
    c = COLORS
    for role, colour in ((QPalette.Window, c["bg"]), (QPalette.Base, c["surface"]),
                         (QPalette.AlternateBase, c["alt_row"]), (QPalette.Text, c["text"]),
                         (QPalette.WindowText, c["text"]), (QPalette.Button, c["surface2"]),
                         (QPalette.ButtonText, c["text"]), (QPalette.Highlight, c["accent2"]),
                         (QPalette.HighlightedText, c["on_highlight"]),
                         (QPalette.ToolTipBase, c["surface2"]),
                         (QPalette.ToolTipText, c["text"]), (QPalette.PlaceholderText, c["muted"]),
                         (QPalette.Link, c["accent"])):
        palette.setColor(role, QColor(colour))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet())
    app.setWindowIcon(QIcon(str(logo_path())))
