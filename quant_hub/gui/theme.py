"""Design tokens and the generated stylesheet: every color, font and size.

One dark navy look (D31). Widgets never carry hex constants or font sizes;
they set a ``role`` dynamic property (``card``, ``title``, ``muted`` …) and
the stylesheet below styles each role once. Charts read the same ``PALETTE``.

Color provenance:
* Series colors keep D13's validated dark categorical steps (blue, orange,
  aqua), re-checked against the navy card surface ``#0f1522`` with the
  data-viz validator: all-pairs CVD ΔE ≥ 9.4, normal-vision ΔE ≥ 20.9,
  contrast ≥ 3:1.
* ``categorical`` extends them to eight lines (the Overlay page, D134) with
  the data-viz reference palette's dark steps for slots 4–8 (yellow,
  magenta, green, violet, red), in its fixed order. As lines they're
  checked on adjacent pairs, on ``#0f1522``: worst CVD ΔE 8.5,
  normal-vision ΔE 20.7, every slot ≥ 3:1. Past three, all-pairs fails
  (orange and yellow), so a chart of more than three keeps a legend and a
  table beside the color. Assign them in order, never cycled.
* Status and text inks were chosen by WCAG contrast on that surface: text
  15.5:1, secondary 8.2:1, muted 5.0:1, good 7.7:1, warning 8.5:1, critical
  5.7:1 (all ≥ 4.5:1 for small text). Status colors mean *state* only and
  always ship with a sign, label or icon, never color alone.
* White on the accent button is 4.6:1.
* ``tag_ink`` is the text of a filled tag on a chart's axis (D200): on
  ``good`` 8.1:1, on ``critical`` 6.0:1, on ``alert`` 7.0:1.
* ``alert`` is the categorical yellow, 6.6:1 on the chart: a watched level
  (D202). ``trade`` is the text's own color, so your trades say which way by
  their shape alone, and never look like the green and red of a candle.
* ``drawing`` is the text's color too, for a line you drew (D205), and its
  tag on the axis is ``drawing_tag``, on which text is 10.6:1.
* Links in the user guide (D166) are ``accent_hover``, 5.5:1 on the
  surface the guide is read on. ``apply_theme`` sets them as the palette's
  link colors, visited or not, which Qt's Markdown reads as it loads a
  file; its own default, ``#0000ff``, is about 2:1 there.
* ``diverging`` is the day's change on the Heatmap (D143): four red steps
  (down), a gray midpoint (the data-viz reference's dark neutral), four
  blue steps (up, the sequential ramp's first four). Each red step matches
  its blue step's OKLab lightness, rising from the gray's 0.34 through
  0.43, 0.53, 0.62 and 0.72. Matched pairs on ``#0f1522``: CVD ΔE ≥ 15.5,
  normal-vision ΔE ≥ 21.4. The two faintest steps are 2.1–2.3:1 against
  the surface, so every tile big enough carries its signed change and the
  page has a table view. ``diverging_ink`` is each step's text ink, page
  or text, whichever clears 4.5:1 (4.6:1 at worst).
"""

from __future__ import annotations

from dataclasses import dataclass

import pyqtgraph as pg
import qtawesome as qta
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontDatabase,
    QIcon,
    QPalette,
    QTextCursor,
    QTextDocument,
    QTextFormat,
    QTextFrameFormat,
)
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Palette:
    # Surfaces, darkest to lightest
    page: str = "#0a0e17"           # window background
    sidebar: str = "#0b101b"
    surface: str = "#0f1522"        # cards, chart backgrounds
    raised: str = "#141c2b"         # inputs, table headers, segmented track
    hover: str = "#18223a"
    border: str = "#1c2538"         # card hairlines
    border_strong: str = "#283350"  # input outlines, focus-adjacent
    grid: str = "#172033"           # chart gridlines
    # Ink
    text: str = "#e8edf5"
    text_secondary: str = "#a3afc2"
    muted: str = "#7a879c"
    # Accent (interactive) — distinct from the series blue below
    accent: str = "#1f6feb"
    accent_hover: str = "#388bfd"
    accent_soft: str = "#12213b"    # active nav item, icon tiles
    accent_soft_border: str = "#1d3a6b"
    # Series (validated categorical slots 1-3, dark steps)
    series: str = "#3987e5"
    series_light: str = "#6da7ec"   # ordinal step 300: medians, info badges (6.5:1)
    # Ordinal ramp of the series hue (D13's validated --ordinal steps): ordered
    # curves such as time to expiry, step 0 first (darkest = longest).
    ramp: tuple[str, ...] = ("#3987e5", "#6da7ec", "#9ec5f4", "#cde2fb")
    # Sequential ramp for magnitude (heatmaps), dark -> light so low values
    # recede into the dark surface; one hue, validated (D13, --ordinal).
    sequential: tuple[str, ...] = ("#184f95", "#256abf", "#3987e5", "#6da7ec", "#9ec5f4",
                                   "#cde2fb")
    series_2: str = "#d95926"
    series_3: str = "#199e70"
    # Eight lines in a fixed order: slots 1-3 above, then the reference
    # palette's dark yellow, magenta, green, violet and red (module docstring).
    categorical: tuple[str, ...] = ("#3987e5", "#d95926", "#199e70", "#d28e05", "#e24d8b",
                                    "#0aac23", "#9887ef", "#eb6263")
    # The day's change, ≤ −3% to ≥ 3% in nine bins (module docstring, D143).
    diverging: tuple[str, ...] = ("#e48481", "#d75758", "#b13e41", "#892b2e", "#383838",
                                  "#184f95", "#256abf", "#3987e5", "#6da7ec")
    diverging_ink: tuple[str, ...] = ("#0a0e17", "#0a0e17", "#e8edf5", "#e8edf5", "#e8edf5",
                                      "#e8edf5", "#e8edf5", "#0a0e17", "#0a0e17")
    # Status (state only)
    good: str = "#2fbf71"
    warning: str = "#e5a50a"
    critical: str = "#f0605a"
    # Tinted fills behind status text (badges, error notes)
    good_soft: str = "#10301f"
    warning_soft: str = "#33270a"
    critical_soft: str = "#2a1517"
    critical_border: str = "#4a2326"
    # Text on a tag filled with a status color, on a chart's axis (D200)
    tag_ink: str = "#0a0e17"
    # Your marks on the candles (D202)
    alert: str = "#d28e05"
    trade: str = "#e8edf5"
    # Your lines on them (D205)
    drawing: str = "#e8edf5"
    drawing_tag: str = "#283350"


PALETTE = Palette()

FONT_UI = "Segoe UI Variable Text"
FONT_DISPLAY = "Segoe UI Variable Display"
FONT_MONO = "Cascadia Mono"
_FALLBACKS = {FONT_UI: "Segoe UI", FONT_DISPLAY: "Segoe UI", FONT_MONO: "Consolas"}

# Spacing scale (px). Layout margins/spacings use these, never ad-hoc numbers.
SPACE_XS = 4
SPACE_S = 8
SPACE_M = 12
SPACE_L = 16
SPACE_XL = 24
RADIUS = 10          # cards
RADIUS_S = 7         # buttons, inputs, nav items

# Control sizing: every input, select, segment and button is one height, and
# fields come in three widths, so rows of controls line up across pages.
CONTROL_HEIGHT = 34
FIELD_S = 88         # short numbers (alpha, seed, days)
FIELD_M = 128        # symbols, sources, most numbers
FIELD_L = 176        # free text
SIDE_PANEL_WIDTH = 340   # right-hand inspector column on every page
TOOLBAR_HEIGHT = 40      # a page's one row of controls over its chart (D200)
SYMBOL_LIST_WIDTH = 236  # the list of names beside a chart (D200)
DOCK_TITLE_HEIGHT = 30   # a docked page's title bar (D55)
DOCK_BUTTON = 24         # its float and close buttons, square
GRID_COLUMNS = 12        # a page's card grid (D56): columns across the page
GRID_ROW = 24            # and the height of one row; cards snap to both
GUIDE_WIDTH = 480        # the user guide's dock (D166): its narrowest, and its width on opening
# The guide's headings, # to ######, in px: the hero symbol's size, the card
# title's, the page subtitle's, then the body's, bold. Its code is 12 px,
# as mono_font's default.
GUIDE_HEADINGS = (22, 17, 15, 13, 13, 13)
GUIDE_CODE = 12


def font_family(preferred: str) -> str:
    """The preferred family if installed (Windows 11 ships all three),
    else its classic Windows fallback."""
    return preferred if preferred in QFontDatabase.families() else _FALLBACKS[preferred]


def mono_font(px: int = 12) -> QFont:
    font = QFont(font_family(FONT_MONO))
    font.setPixelSize(px)
    return font


def style_document(document: QTextDocument, p: Palette = PALETTE) -> None:
    """Style a Markdown document Qt has just loaded: the user guide in its
    dock (D163, D166). The viewer calls it after each load and carries no
    color or size of its own.

    What Qt's importer leaves, and what this sets instead:
    - **headings** are bold, a relative step larger, with no space above,
      so sections run together: they take ``GUIDE_HEADINGS`` in the
      display font, ``SPACE_XL`` above a ``#`` or ``##`` and ``SPACE_L``
      above the rest, ``SPACE_S`` below;
    - **code**, a span or a block, is only a change of font, to the generic
      "monospace": it takes the theme's mono font on ``raised``;
    - **tables** have 1-px gray outset borders, 4 px of padding and no
      header fill: borders in ``border``, solid and collapsed, ``SPACE_S``
      of padding, and the header row on ``raised``;
    - **paragraphs** have no space between them, so a bold lead such as
      "Needs:" runs on from the list above it: each takes ``SPACE_S``
      above (not a list's items, nor a table's cells);
    - the document's margin is ``SPACE_L``.

    Links need nothing here: the importer gives them the palette's link
    color, which ``apply_theme`` sets. Every change is gathered in one pass
    over the blocks and made after it, so the pass never walks fragments
    it has just split."""
    document.setDocumentMargin(SPACE_L)
    display, mono = font_family(FONT_DISPLAY), font_family(FONT_MONO)
    raised = QBrush(QColor(p.raised))
    blocks, chars, tables = [], [], {}
    block = document.begin()
    while block.isValid():
        shape = block.blockFormat()
        level = shape.headingLevel()
        table = QTextCursor(block).currentTable()
        if table is not None:
            tables[table.firstPosition()] = table
        if level:
            shape.setTopMargin(SPACE_XL if level <= 2 else SPACE_L)
            shape.setBottomMargin(SPACE_S)
            blocks.append((block.position(), shape))
        elif shape.hasProperty(QTextFormat.BlockCodeFence):
            shape.setBackground(raised)
            blocks.append((block.position(), shape))
        elif block.textList() is None and table is None:
            shape.setTopMargin(SPACE_S)
            blocks.append((block.position(), shape))
        fragments = block.begin()
        while not fragments.atEnd():
            fragment = fragments.fragment()
            ink = fragment.charFormat()
            if level:
                ink.clearProperty(QTextFormat.FontSizeAdjustment)
                ink.setFontFamilies([display])
                ink.setProperty(QTextFormat.FontPixelSize, GUIDE_HEADINGS[level - 1])
                ink.setFontWeight(QFont.DemiBold)
            if ink.fontFixedPitch():
                ink.setFontFamilies([mono])
                ink.setProperty(QTextFormat.FontPixelSize, GUIDE_CODE)
                ink.setBackground(raised)
            if level or ink.fontFixedPitch():
                chars.append((fragment.position(), fragment.length(), ink))
            fragments += 1
        block = block.next()

    cursor = QTextCursor(document)
    cursor.beginEditBlock()
    for position, shape in blocks:
        cursor.setPosition(position)
        cursor.setBlockFormat(shape)
    for position, length, ink in chars:
        cursor.setPosition(position)
        cursor.setPosition(position + length, QTextCursor.KeepAnchor)
        cursor.setCharFormat(ink)
    for table in tables.values():
        frame = table.format()
        frame.setBorder(1)
        frame.setBorderBrush(QBrush(QColor(p.border)))
        frame.setBorderStyle(QTextFrameFormat.BorderStyle_Solid)
        frame.setBorderCollapse(True)
        frame.setCellPadding(SPACE_S)
        frame.setCellSpacing(0)
        frame.setHeaderRowCount(1)          # a Markdown table's first row is its header
        table.setFormat(frame)
        for column in range(table.columns()):
            cell = table.cellAt(0, column)
            fill = cell.format().toTableCellFormat()
            fill.setBackground(raised)
            cell.setFormat(fill)
    cursor.endEditBlock()


def icon(name: str, color: str | None = None, on: str | None = None) -> QIcon:
    """A Phosphor/MDI icon tinted with theme ink. ``on`` tints the checked
    state (nav items), so one QIcon serves both."""
    options = {"color": color or PALETTE.text_secondary}
    if on is not None:
        options |= {"color_on": on, "color_on_active": on}
    return qta.icon(name, **options)


def stylesheet(p: Palette = PALETTE) -> str:
    ui, display = font_family(FONT_UI), font_family(FONT_DISPLAY)
    return f"""
* {{ font-family: "{ui}"; font-size: 13px; color: {p.text}; outline: none; }}
QMainWindow, QWidget#appRoot {{ background: {p.page}; }}
QWidget#page, QScrollArea#pageScroll, QWidget#pageBody {{ background: {p.page}; border: none; }}
QToolTip {{ background: {p.raised}; color: {p.text}; border: 1px solid {p.border_strong};
            padding: 4px 8px; border-radius: 4px; }}

/* ---- text roles -------------------------------------------------------- */
QLabel {{ background: transparent; }}
QLabel[role="pageTitle"] {{ font-family: "{display}"; font-size: 28px; font-weight: 600; }}
QLabel[role="pageSubtitle"] {{ font-size: 15px; color: {p.text_secondary}; }}
QLabel[role="cardTitle"] {{ font-family: "{display}"; font-size: 17px; font-weight: 600; }}
QLabel[role="cardSubtitle"] {{ font-size: 12px; color: {p.text_secondary}; }}
QLabel[role="kpiLabel"] {{ font-size: 12px; color: {p.text_secondary}; }}
QLabel[role="kpiValue"] {{ font-family: "{display}"; font-size: 24px; font-weight: 600; }}
QLabel[role="secondary"] {{ color: {p.text_secondary}; }}
QLabel[role="muted"] {{ color: {p.muted}; font-size: 12px; }}
QLabel[role="section"] {{ color: {p.muted}; font-size: 11px; font-weight: 600;
                          letter-spacing: 1px; }}
QLabel[role="rowTitle"] {{ font-size: 13px; font-weight: 600; }}
QLabel[role="emptyTitle"] {{ font-family: "{display}"; font-size: 16px; font-weight: 600; }}
QLabel[role="brand"] {{ font-family: "{display}"; font-size: 20px; font-weight: 600; }}
QLabel[role="kbd"] {{ color: {p.muted}; font-size: 11px; border: 1px solid {p.border_strong};
                      border-radius: 4px; padding: 0px 5px; }}
QLabel[role="readout"] {{ color: {p.text_secondary}; font-size: 12px; }}
QLabel[role="fieldCaption"] {{ color: {p.text_secondary}; font-size: 12px; }}
QLabel[role="groupTitle"] {{ color: {p.muted}; font-size: 11px; font-weight: 600;
                             letter-spacing: 1px; }}
QLabel[role="statCaption"] {{ color: {p.text_secondary}; }}
QLabel[role="statValue"] {{ color: {p.text}; font-weight: 600; }}
QLabel[role="statValue"][tone="good"] {{ color: {p.good}; }}
QLabel[role="statValue"][tone="critical"] {{ color: {p.critical}; }}
QLabel[role="statTruth"] {{ color: {p.text_secondary}; }}
QLabel[role="statHeader"] {{ color: {p.muted}; font-size: 11px; font-weight: 600;
                             letter-spacing: 1px; }}
QLabel[role="statusInfo"] {{ color: {p.muted}; font-size: 12px; }}
QLabel[role="statusError"] {{ color: {p.critical}; font-size: 12px; }}
QLabel[role="heroSymbol"] {{ font-family: "{display}"; font-size: 22px; font-weight: 600; }}
QLabel[role="heroValue"] {{ font-family: "{display}"; font-size: 30px; font-weight: 600; }}
QLabel[role="badge"] {{ border-radius: 5px; padding: 2px 8px; font-size: 11px;
                        font-weight: 600; letter-spacing: 0.5px; }}
QLabel[role="badge"][tone="good"] {{ color: {p.good}; background: {p.good_soft}; }}
QLabel[role="badge"][tone="warning"] {{ color: {p.warning}; background: {p.warning_soft}; }}
QLabel[role="badge"][tone="critical"] {{ color: {p.critical}; background: {p.critical_soft}; }}
QLabel[role="badge"][tone="info"] {{ color: {p.series_light}; background: {p.accent_soft}; }}
QLabel[role="badge"][tone="neutral"] {{ color: {p.text_secondary}; background: {p.raised}; }}
QFrame[role="note"] {{ background: {p.critical_soft}; border: 1px solid {p.critical_border};
                      border-radius: 8px; }}
QFrame[role="note"][tone="info"] {{ background: {p.accent_soft};
                                    border: 1px solid {p.accent_soft_border}; }}
QFrame[role="note"] QLabel {{ color: {p.text}; }}

/* ---- cards & tiles ----------------------------------------------------- */
QFrame[role="card"] {{ background: {p.surface}; border: 1px solid {p.border};
                       border-radius: {RADIUS}px; }}
QFrame[role="iconTile"] {{ background: {p.accent_soft}; border: 1px solid {p.accent_soft_border};
                           border-radius: 9px; }}
QFrame[role="navRow"] {{ background: transparent; border: 1px solid {p.border};
                         border-radius: 9px; }}
QFrame[role="navRow"]:hover {{ background: {p.hover}; border-color: {p.border_strong}; }}
QFrame[role="cover"] {{ background: {p.surface}; border: none; }}
QFrame[role="divider"] {{ background: {p.border}; border: none; max-height: 1px; }}
QFrame[role="vdivider"] {{ background: {p.border_strong}; border: none; max-width: 1px; }}

/* ---- shell ------------------------------------------------------------- */
QFrame#sidebar {{ background: {p.sidebar}; border-right: 1px solid {p.border}; }}
QScrollArea#navScroll, QScrollArea#navScroll > QWidget#qt_scrollarea_viewport,
QWidget#navList {{ background: transparent; border: none; }}
QFrame#topBar {{ background: {p.page}; border-bottom: 1px solid {p.border}; }}
QFrame#statusBar {{ background: {p.sidebar}; border-top: 1px solid {p.border}; }}
QFrame#logDrawer {{ background: {p.sidebar}; border-top: 1px solid {p.border}; }}

/* ---- docked pages (D55): title bars, splitters, tab strips ------------- */
QDockWidget {{ background: {p.page}; border: none; }}
QDockWidget[floating="true"] {{ border: 1px solid {p.accent_soft_border}; }}
QFrame[role="dockTitle"] {{ background: {p.sidebar}; border-bottom: 1px solid {p.border}; }}
QFrame[role="dockTitle"][floating="true"] {{ background: {p.accent_soft};
    border: 1px solid {p.accent_soft_border}; }}
QLabel[role="dockTitleText"] {{ color: {p.text_secondary}; font-weight: 600; }}
QMainWindow::separator {{ background: {p.border}; width: 4px; height: 4px; }}
QMainWindow::separator:hover {{ background: {p.accent}; }}
QFrame[role="gridGhost"] {{ background: {p.accent_soft}; border: 1px dashed {p.series};
    border-radius: {RADIUS}px; }}
QTabBar {{ background: {p.sidebar}; }}
QTabBar::tab {{ background: {p.sidebar}; color: {p.text_secondary}; border: none;
    border-top: 2px solid transparent; padding: 6px 16px; }}
QTabBar::tab:hover {{ background: {p.hover}; color: {p.text}; }}
QTabBar::tab:selected {{ background: {p.page}; color: {p.text}; border-top-color: {p.accent}; }}

QPushButton[nav="true"] {{ background: transparent; border: 1px solid transparent;
    border-radius: {RADIUS_S}px; padding: 9px 12px; text-align: left; font-size: 14px;
    color: {p.text_secondary}; }}
QPushButton[nav="true"]:hover {{ background: {p.hover}; color: {p.text}; }}
QPushButton[nav="true"]:checked {{ background: {p.accent_soft};
    border: 1px solid {p.accent_soft_border}; color: {p.text}; font-weight: 600; }}

/* ---- buttons ----------------------------------------------------------- */
QPushButton {{ background: {p.raised}; border: 1px solid {p.border_strong};
    border-radius: {RADIUS_S}px; padding: 6px 14px; color: {p.text}; }}
QPushButton:hover {{ background: {p.hover}; }}
QPushButton:pressed {{ background: {p.border}; }}
QPushButton:disabled {{ color: {p.muted}; }}
QPushButton[variant="primary"] {{ background: {p.accent}; border: 1px solid {p.accent};
    color: #ffffff; font-weight: 600; padding: 7px 18px; }}
QPushButton[variant="primary"]:hover {{ background: {p.accent_hover}; border-color: {p.accent_hover}; }}
QPushButton[variant="primary"]:disabled {{ background: {p.raised}; border-color: {p.border_strong};
    color: {p.muted}; }}
QPushButton[variant="ghost"] {{ background: transparent; border: none; padding: 4px 6px;
    color: {p.text_secondary}; }}
QPushButton[variant="ghost"]:hover {{ background: {p.hover}; color: {p.text}; }}
QPushButton[variant="ghost"]:disabled {{ color: {p.muted}; }}
QPushButton[variant="segment"] {{ background: {p.raised}; border: 1px solid {p.border};
    border-radius: 6px; padding: 0px 12px; min-width: 22px; color: {p.text_secondary};
    font-size: 12px; }}
QPushButton[variant="segment"]:hover {{ background: {p.hover}; color: {p.text}; }}
QPushButton[variant="segment"]:checked {{ background: {p.accent}; border-color: {p.accent};
    color: #ffffff; }}
QPushButton[variant="select"] {{ background: {p.surface}; border: 1px solid {p.border_strong};
    min-height: 32px; padding: 0px; }}
QPushButton[variant="select"]:hover {{ border-color: {p.muted}; }}
QPushButton::menu-indicator {{ width: 0px; image: none; }}

/* ---- inputs ------------------------------------------------------------ */
QLineEdit, QComboBox {{ background: {p.surface}; border: 1px solid {p.border_strong};
    border-radius: {RADIUS_S}px; padding: 6px 10px; selection-background-color: {p.accent}; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {p.accent}; }}
QPlainTextEdit[role="editor"] {{ background: {p.surface}; color: {p.text};
    border: 1px solid {p.border_strong}; border-radius: {RADIUS_S}px; padding: 8px; }}
QPlainTextEdit[role="editor"]:focus {{ border-color: {p.accent}; }}
QLineEdit#search {{ background: {p.surface}; padding-left: 6px; }}
QLineEdit:disabled {{ color: {p.muted}; background: {p.page}; border-color: {p.border}; }}
QLineEdit[invalid="true"] {{ border-color: {p.critical}; }}
QLabel:disabled {{ color: {p.muted}; }}
QPushButton[variant="select"]:disabled {{ background: {p.page}; border-color: {p.border}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox QAbstractItemView, QListView#completerPopup {{ background: {p.raised};
    border: 1px solid {p.border_strong}; selection-background-color: {p.accent_soft};
    selection-color: {p.text}; padding: 4px; outline: none; }}

/* ---- tables ------------------------------------------------------------ */
QTableWidget {{ background: transparent; border: none; gridline-color: transparent;
    selection-background-color: {p.accent_soft}; selection-color: {p.text}; }}
QTableWidget::item {{ border-bottom: 1px solid {p.border}; padding: 0px 8px; }}
QTableWidget::item:hover {{ background: {p.hover}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {p.raised}; color: {p.text_secondary}; border: none;
    border-bottom: 1px solid {p.border}; padding: 7px 8px; font-size: 12px; }}

/* ---- menus ------------------------------------------------------------- */
QMenu {{ background: {p.raised}; border: 1px solid {p.border_strong}; border-radius: 8px;
    padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: {p.accent_soft}; }}

/* ---- scrolling --------------------------------------------------------- */
QScrollArea[role="cardScroll"] {{ background: transparent; border: none; }}
QScrollArea[role="cardScroll"] > QWidget#qt_scrollarea_viewport,
QWidget#cardScrollBody {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p.border_strong}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {p.muted}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {p.border_strong}; border-radius: 3px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QCheckBox {{ color: {p.text_secondary}; spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px;
    border: 1px solid {p.border_strong}; background: {p.surface}; }}
QCheckBox::indicator:hover {{ border-color: {p.muted}; }}
QCheckBox::indicator:checked {{ background: {p.accent}; border-color: {p.accent};
    image: none; }}

QSlider::groove:horizontal {{ height: 4px; background: {p.raised}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {p.accent}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 16px; height: 16px; margin: -6px 0; border-radius: 8px;
    background: {p.text}; border: 2px solid {p.accent}; }}
QSlider::handle:horizontal:hover {{ background: #ffffff; }}

QLabel[role="metricCaption"] {{ color: {p.text_secondary}; font-size: 12px; }}
QLabel[role="metricValue"] {{ font-family: "{display}"; font-size: 20px; font-weight: 600; }}
QLabel[role="metricValue"][tone="good"] {{ color: {p.good}; }}
QLabel[role="metricValue"][tone="critical"] {{ color: {p.critical}; }}
QLabel[role="metricHint"] {{ color: {p.muted}; font-size: 11px; }}

QPlainTextEdit#log {{ background: transparent; border: none; color: {p.text_secondary};
    selection-background-color: {p.accent}; }}

/* ---- Filing compare's text (D196): reading_style colors the changes ---- */
QTextBrowser[role="reading"] {{ background: transparent; border: none;
    selection-background-color: {p.accent}; }}

/* ---- the user guide (D166): style_document styles what it shows ------- */
QTextBrowser[role="guide"] {{ background: {p.surface}; border: none; border-top: 1px solid {p.border};
    selection-background-color: {p.accent}; }}
"""


def reading_style() -> str:
    """The styles of a filing's text beside another's (Filing compare, D196).
    A change has a mark besides its color: underlined when new, struck
    through when dropped."""
    p = PALETTE
    return (f"p {{ color: {p.text}; margin: 0 0 {SPACE_S}px 0; }}"
            f".caption {{ color: {p.muted}; }} .aside {{ color: {p.muted}; }}"
            f".new {{ color: {p.good}; background-color: {p.good_soft}; "
            "text-decoration: underline; }"
            f".gone {{ color: {p.critical}; background-color: {p.critical_soft}; "
            "text-decoration: line-through; }")


def apply_theme(app: QApplication) -> None:
    """Install the style, palette, stylesheet and pyqtgraph defaults.

    Idempotent: re-applying a stylesheet re-polishes every live widget, so a
    second app build in one process (tests, scripts) skips the work."""
    if app.property("quant_hub_theme"):
        return
    app.setProperty("quant_hub_theme", True)
    p = PALETTE
    # Fusion is the one built-in style that fully honors stylesheets and a
    # custom QPalette identically on every platform.
    app.setStyle("Fusion")
    palette = QPalette()
    for role, color in (
        (QPalette.Window, p.page), (QPalette.Base, p.surface),
        (QPalette.AlternateBase, p.raised), (QPalette.Text, p.text),
        (QPalette.WindowText, p.text), (QPalette.Button, p.raised),
        (QPalette.ButtonText, p.text), (QPalette.Highlight, p.accent),
        (QPalette.HighlightedText, "#ffffff"), (QPalette.ToolTipBase, p.raised),
        (QPalette.ToolTipText, p.text), (QPalette.PlaceholderText, p.muted),
        # The guide's links, read by Qt's Markdown as it loads (module docstring).
        (QPalette.Link, p.accent_hover), (QPalette.LinkVisited, p.accent_hover),
    ):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet(p))
    # mouseRateLimit=0: pyqtgraph otherwise *drops* (not defers) mouse moves
    # closer than 10 ms apart, so the crosshair can stop one step behind the
    # cursor. Our hover handlers are a binary search + setPos, and Qt already
    # coalesces queued mouse moves, so no limit is needed.
    pg.setConfigOptions(antialias=True, background=p.surface, foreground=p.muted,
                        mouseRateLimit=0)
