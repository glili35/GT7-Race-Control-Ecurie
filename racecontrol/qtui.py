"""Socle de l'interface Qt : thème, variables liées aux champs et carte dessinée.

Les variables reprennent l'usage de ``StringVar`` (``get``/``set``) pour que la
logique de l'application reste indépendante des widgets. La carte est un
canevas à éléments conservés, dessiné avec QPainter et lissé, dont les éléments
statiques (tracé, secteurs, virages) sont mis en cache : seules les voitures
sont redessinées à chaque rafraîchissement.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath,
                           QPen, QPixmap, QPolygonF)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QToolTip, QWidget)

BG = "#0b1220"
SURFACE = "#111b2b"
PANEL = "#152233"
RAISED = "#1c2c41"
BORDER = "#25394e"
FG = "#ecf3fa"
MUTED = "#9db0c5"
ACCENT = "#38bdf8"
MAP_BG = "#0f1a28"
COLORS = ("#38bdf8", "#c084fc", "#fbbf24", "#34d399")
FONT = "Segoe UI" if os.name == "nt" else ""


STYLESHEET = f"""
* {{ color: {FG}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget#page {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QLabel[muted="true"] {{ color: {MUTED}; }}
QLabel#helpBadge {{ color: {MUTED}; border: 1px solid {MUTED}; border-radius: 9px; font-size: 8pt; font-weight: bold; }}
QLabel#guideNumber {{ background: {ACCENT}; color: {BG}; border-radius: 14px; font-weight: 800; }}
QPushButton#guideChoice {{ text-align: left; padding: 8px 16px; font-size: 10.5pt; }}
QLabel#helpBadge:hover {{ color: {FG}; border-color: {FG}; }}
QLabel[accent="true"] {{ color: {ACCENT}; }}
QLabel[heading="true"] {{ font-size: 17pt; font-weight: 700; letter-spacing: 0.5px; }}
QLabel[subheading="true"] {{ font-size: 12pt; font-weight: 700; color: {FG}; }}
QLabel#appTitle {{ font-size: 17pt; font-weight: 800; letter-spacing: 1.5px; }}
QLabel#appSubtitle {{ color: {MUTED}; font-size: 8pt; font-weight: 700; letter-spacing: 2px; }}
QLabel#statusPill {{ font-weight: 800; font-size: 8.5pt; padding: 4px 12px; border-radius: 12px;
                     background: rgba(255, 255, 255, 0.03); letter-spacing: 0.5px; }}
QLabel#version {{ color: {ACCENT}; font-weight: 700; padding: 3px 10px;
                  border: 1px solid #1f4d68; border-radius: 10px; background: #0f2a3b; }}
QLabel#banner {{ background: #4a3511; color: #ffe2a3; font-weight: 700; padding: 8px;
                 border-radius: 8px; border: 1px solid #7a5a1d; }}
QPushButton[quick="true"] {{ padding: 7px 9px; }}
QFrame#pilotNote {{ background: #5a3a06; border: 2px solid #f59e0b; border-radius: 10px; }}
QLabel#pilotNoteText {{ color: #fff3c4; font-size: 26pt; font-weight: 800; letter-spacing: 1px; }}
QLabel#pilotNoteTime {{ color: #fcd34d; font-weight: 700; }}
QFrame#updateBar {{ background: #103325; border: 1px solid #1d6a4c; border-radius: 8px; }}
QLabel#updateMessage {{ color: #b9f6d6; font-weight: 700; }}
QFrame#card {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#mapFrame {{ background: {MAP_BG}; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#controls {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#controls QWidget[blockStart="true"] {{ border-top: 1px solid {BORDER}; }}
QLabel#sectionTag {{ color: {ACCENT}; font-size: 8pt; font-weight: 700; letter-spacing: 1px; }}
QFrame#separator {{ background: {BORDER}; max-height: 1px; min-height: 1px; }}
QPushButton {{ background: {RAISED}; border: 1px solid #2c4560; border-radius: 8px;
               padding: 7px 14px; font-weight: 600; }}
QPushButton:hover {{ background: #26405b; border-color: {ACCENT}; }}
QPushButton:pressed {{ background: #1a3047; }}
QPushButton:disabled {{ color: #5d7186; background: #142133; border-color: #1e2f43; }}
QPushButton[primary="true"] {{ background: #0e7490; border-color: #22a6c8; }}
QPushButton[primary="true"]:hover {{ background: #0f86a6; }}
QLineEdit, QComboBox {{ background: #0f1a29; border: 1px solid #2a4058; border-radius: 7px;
                        padding: 5px 8px; selection-background-color: #0e7490; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox:disabled, QLineEdit:disabled {{ color: #5d7186; }}
QComboBox QAbstractItemView {{ background: #0f1a29; border: 1px solid #2a4058;
                               selection-background-color: #0e7490; outline: none; }}
QCheckBox {{ spacing: 7px; background: transparent; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px;
                        border: 1px solid #3a5672; background: #0f1a29; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QTabWidget::pane {{ border: none; top: -1px; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 8px 13px; margin-right: 2px;
                border: none; border-bottom: 2px solid transparent; font-weight: 600; }}
QTabBar::tab:hover {{ color: {FG}; }}
QTabBar::tab:selected {{ color: {FG}; border-bottom: 2px solid {ACCENT}; }}
QTableWidget {{ background: {PANEL}; alternate-background-color: #1a2b3f; border: 1px solid {BORDER};
                border-radius: 10px; gridline-color: transparent; }}
QTableWidget::item {{ padding: 2px 6px; }}
QHeaderView::section {{ background: {RAISED}; color: {FG}; border: none; padding: 7px;
                        font-weight: 700; }}
QPlainTextEdit {{ background: {PANEL}; color: {MUTED}; border: 1px solid {BORDER}; border-radius: 10px;
                  font-family: Consolas, "DejaVu Sans Mono", monospace; padding: 6px; }}
QProgressBar {{ background: #0f1a29; border: 1px solid #2a4058; border-radius: 6px; height: 12px;
                text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 5px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #2c4560; border-radius: 4px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #2c4560; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollArea {{ background: transparent; border: none; }}
QToolTip {{ background: {RAISED}; color: {FG}; border: 1px solid {BORDER}; padding: 6px; }}
QMainWindow#dashboard {{ background: {BG}; }}
QMainWindow#dashboard::separator {{ background: transparent; width: 8px; height: 8px; }}
QMainWindow#dashboard::separator:hover {{ background: #1f4d68; }}
QDockWidget {{ color: {FG}; }}
QWidget#dockTitle {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1b2b40, stop:1 #172538);
                     border: 1px solid {BORDER}; border-bottom: 1px solid #1e3046;
                     border-top-left-radius: 10px; border-top-right-radius: 10px; }}
QWidget#dockTitle[inline="true"] {{ border-bottom: 1px solid {BORDER}; border-radius: 10px; }}
QLabel#dockTitleText {{ font-weight: 800; font-size: 10.5pt; letter-spacing: 0.6px; color: {FG}; }}
QToolButton#dockButton {{ color: {MUTED}; background: transparent; border: none; border-radius: 6px;
                          padding: 1px 5px; font-size: 11pt; }}
QToolButton#dockButton:hover {{ color: {FG}; background: #26405b; }}
QFrame#dockBody {{ background: {PANEL}; border: 1px solid {BORDER}; border-top: none;
                   border-bottom-left-radius: 10px; border-bottom-right-radius: 10px; }}
QFrame#dockBody > QFrame#card, QFrame#dockBody > QFrame#mapFrame {{ border-top: none; border-right: none;
                   border-bottom: none; border-top-left-radius: 0; border-top-right-radius: 0; }}
QFrame#dockBody > QFrame#mapFrame {{ border-left: none; }}
QFrame#card {{ background: {PANEL}; }}
QLabel#gear {{ background: #0b1626; border: 2px solid #2c4560; border-radius: 10px; color: {FG}; }}
QLabel#position {{ color: {FG}; }}
QPushButton[toolbar="true"] {{ background: transparent; border: 1px solid {BORDER}; border-radius: 14px;
                               padding: 4px 12px; color: {MUTED}; font-weight: 600; }}
QPushButton[toolbar="true"]:hover {{ color: {FG}; border-color: {ACCENT}; }}
QPushButton[toolbar="true"]:checked {{ color: #fde68a; border-color: #b45309; background: #3a2a0c; }}
QPushButton[toolbar="true"]::menu-indicator {{ width: 0; }}
QMainWindow#dashboard QTabBar::tab {{ background: #142133; color: {MUTED}; padding: 6px 14px; margin-right: 2px;
                                      border: 1px solid {BORDER}; border-bottom: none;
                                      border-top-left-radius: 8px; border-top-right-radius: 8px; }}
QMainWindow#dashboard QTabBar::tab:selected {{ background: #1c2c41; color: {FG}; border-color: {ACCENT}; }}
QFrame#fuelRow {{ background: #172538; border: 1px solid #1e3046; border-radius: 8px; }}
QTableWidget#compactTable {{ border: none; border-radius: 0; background: {PANEL}; }}
QTableWidget#compactTable QHeaderView::section {{ padding: 5px 4px; font-size: 9pt; }}
QTableWidget#compactTable::item {{ padding: 1px 3px; }}
QMenu {{ background: {SURFACE}; border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 26px; border-radius: 6px; }}
QMenu::item:selected {{ background: #1f3a55; }}
QMenu::indicator {{ width: 14px; height: 14px; left: 6px; border-radius: 4px; border: 1px solid #3a5672; }}
QMenu::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
"""


ICON_PATH = Path(__file__).resolve().parent / "assets" / "race-control.ico"
APP_USER_MODEL_ID = "RaceControlEcurie.Desktop"


def set_app_icon(app) -> bool:
    """Icône des fenêtres et de la barre des tâches (le fichier .exe porte la même)."""
    if sys.platform == "win32":
        try:
            # Sans identifiant propre, Windows groupe la fenêtre sous l'icône de Python.
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except (AttributeError, OSError):
            pass
    if not ICON_PATH.is_file():
        return False
    from PySide6.QtGui import QIcon
    icon = QIcon(str(ICON_PATH))
    if icon.isNull():
        return False
    app.setWindowIcon(icon)
    return True


def ensure_app() -> QApplication:
    """Application Qt unique du processus, avec le thème de l'écurie."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv[:1])
        app.setApplicationName("Race Control Écurie")
        set_app_icon(app)
        app.setStyle("Fusion")
        font = app.font()
        if FONT:
            font.setFamily(FONT)
        font.setPointSizeF(10)
        app.setFont(font)
        app.setStyleSheet(STYLESHEET)
    return app


def font(size: float, bold: bool = False) -> QFont:
    value = QFont(QApplication.font())
    value.setPointSizeF(size)
    value.setBold(bold)
    return value


def after(ms: int, callback: Callable[[], None]) -> None:
    QTimer.singleShot(ms, callback)


# --- Variables liées ---------------------------------------------------------
class Var:
    """Valeur observable : ``get``/``set`` et rappels à l'écriture."""

    def __init__(self, value=""):
        self._value = value
        self._callbacks: list[Callable] = []

    def get(self):
        return self._value

    def set(self, value):
        if value == self._value:
            return
        self._value = value
        for callback in list(self._callbacks):
            callback(value)

    def trace_add(self, _mode: str, callback: Callable) -> None:
        """Compatibilité : le rappel reçoit la nouvelle valeur."""
        self._callbacks.append(callback)

    def watch(self, callback: Callable) -> None:
        self._callbacks.append(callback)


class StringVar(Var):
    def __init__(self, value=""):
        super().__init__(str(value))

    def set(self, value):
        super().set(str(value))


class BooleanVar(Var):
    def __init__(self, value=False):
        super().__init__(bool(value))

    def set(self, value):
        super().set(bool(value))


def bound_label(var: Var, *, muted=False, accent=False, wrap=False, size=None, bold=False,
                color=None) -> QLabel:
    label = QLabel(str(var.get()))
    if muted:
        label.setProperty("muted", True)
    if accent:
        label.setProperty("accent", True)
    if wrap:
        label.setWordWrap(True)
    if size is not None or bold:
        label.setFont(font(size or 10, bold))
    if color:
        label.setStyleSheet(f"color: {color};")
    var.watch(lambda value: label.setText(str(value)))
    return label


def text_label(text: str, *, muted=False, wrap=False, size=None, bold=False, role=None) -> QLabel:
    label = QLabel(text)
    if muted:
        label.setProperty("muted", True)
    if role:
        label.setProperty(role, True)
    if wrap:
        label.setWordWrap(True)
    if size is not None or bold:
        label.setFont(font(size or 10, bold))
    return label


class HelpBadge(QLabel):
    """Pastille « ? » : l'explication s'affiche au survol ou au clic.

    L'infobulle est affichée explicitement : Qt n'affiche pas les infobulles
    ordinaires dans une fenêtre inactive (panneau détaché, jeu au premier plan…).
    """

    def __init__(self, text: str):
        super().__init__("?")
        self.help_text = f"<p>{text}</p>"
        self.setObjectName("helpBadge")
        self.setFixedSize(18, 18)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setToolTip(self.help_text)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self.setCursor(Qt.CursorShape.WhatsThisCursor)

    def show_help(self) -> None:
        if not self.isVisible():
            return
        point = self.mapToGlobal(self.rect().bottomLeft())
        QToolTip.showText(point, self.help_text, self, self.rect(), 20000)

    def enterEvent(self, event):  # noqa: N802
        super().enterEvent(event)
        self.show_help()

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            if QToolTip.isVisible():
                QToolTip.hideText()
            else:
                self.show_help()
            event.accept()
            return
        super().mousePressEvent(event)


def help_badge(text: str) -> QLabel:
    """Pastille « ? » : l'explication s'affiche au survol au lieu d'encombrer la page."""
    return HelpBadge(text)


def titled(title: str, help_text: str, *, alone=False):
    """Sous-titre suivi de sa pastille d'aide ; ``alone`` : ligne à part entière (pastille collée au titre)."""
    row = QHBoxLayout()
    row.setSpacing(6)
    row.addWidget(text_label(title, role="subheading"))
    row.addWidget(help_badge(help_text))
    if alone:
        row.addStretch(1)
    return row


def bound_entry(var: Var, *, width: int | None = None, password=False) -> QLineEdit:
    edit = QLineEdit(str(var.get()))
    if width:
        edit.setFixedWidth(int(width * 9 + 22))
    if password:
        edit.setEchoMode(QLineEdit.EchoMode.Password)
    edit.textEdited.connect(var.set)
    var.watch(lambda value: edit.text() != value and edit.setText(str(value)))
    return edit


class Combo(QComboBox):
    """Liste déroulante liée à une variable ; ``on_select`` seulement au choix de l'utilisateur."""

    def __init__(self, var: Var, values=(), *, width: int | None = None, on_select=None):
        super().__init__()
        self.var = var
        self._on_select = on_select
        self._updating = False
        if width:
            self.setMinimumWidth(int(width * 8 + 34))
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.set_values(values)
        self.activated.connect(self._activated)
        var.watch(lambda _: self._sync())

    def values(self) -> tuple[str, ...]:
        return tuple(self.itemText(i) for i in range(self.count()))

    def set_values(self, values) -> None:
        self._updating = True
        try:
            self.clear()
            self.addItems([str(v) for v in values])
        finally:
            self._updating = False
        self._sync()

    def _sync(self) -> None:
        self._updating = True
        try:
            index = self.findText(str(self.var.get()))
            self.setCurrentIndex(index)
        finally:
            self._updating = False

    def _activated(self, index: int) -> None:
        if self._updating or index < 0:
            return
        self.var.set(self.itemText(index))
        if self._on_select is not None:
            self._on_select()

    def select_text(self, text: str) -> None:
        """Simule un choix de l'utilisateur (tests et raccourcis)."""
        index = self.findText(text)
        if index >= 0:
            self.setCurrentIndex(index)
            self._activated(index)


def bound_check(text: str, var: BooleanVar, command=None) -> QCheckBox:
    box = QCheckBox(text)
    box.setChecked(bool(var.get()))

    def toggled(state: bool) -> None:
        if bool(var.get()) == state:
            return
        var.set(state)
        if command is not None:
            command()

    box.toggled.connect(toggled)
    var.watch(lambda value: box.isChecked() != value and box.setChecked(bool(value)))
    return box


# --- Boîtes de message -------------------------------------------------------
def _box(icon, title, text, parent=None):
    box = QMessageBox(icon, title, str(text), QMessageBox.StandardButton.Ok, parent)
    box.exec()


messagebox = SimpleNamespace(
    showinfo=lambda title, text, parent=None: _box(QMessageBox.Icon.Information, title, text, parent),
    showwarning=lambda title, text, parent=None: _box(QMessageBox.Icon.Warning, title, text, parent),
    showerror=lambda title, text, parent=None: _box(QMessageBox.Icon.Critical, title, text, parent),
)


# --- Carte -------------------------------------------------------------------
class _Item:
    __slots__ = ("id", "kind", "coords", "options", "tags")

    def __init__(self, ident, kind, coords, options, tags):
        self.id = ident
        self.kind = kind
        self.coords = [float(v) for v in coords]
        self.options = options
        self.tags = tags


def _flatten(values):
    out = []
    for value in values:
        if isinstance(value, (list, tuple)):
            out.extend(_flatten(value))
        else:
            out.append(value)
    return out


class MapCanvas(QWidget):
    """Canevas à éléments conservés, à la manière du canevas Tk, rendu par QPainter.

    Les éléments étiquetés ``dynamic_tag`` (les voitures) sont dessinés à chaque
    rafraîchissement ; tout le reste est mis en cache dans une image.
    """

    def __init__(self, parent=None, *, background=MAP_BG, dynamic_tag="cars"):
        super().__init__(parent)
        self.background = QColor(background)
        self.dynamic_tag = dynamic_tag
        self._items: dict[int, _Item] = {}
        self._next = 1
        self._cache: QPixmap | None = None
        self._static_dirty = True
        self._bindings: dict[tuple[str, str], Callable] = {}
        self._hovered: int | None = None
        self.on_resize: Callable[[], None] | None = None
        self.setMouseTracking(True)
        self.setMinimumSize(120, 120)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    # Création -------------------------------------------------------------
    def _tags(self, tags):
        if tags is None:
            return ()
        return (tags,) if isinstance(tags, str) else tuple(tags)

    def _add(self, kind, coords, options, tags):
        ident = self._next
        self._next += 1
        item = _Item(ident, kind, _flatten(coords), options, self._tags(tags))
        self._items[ident] = item
        self._touch(item)
        return ident

    def create_line(self, *coords, fill="#ffffff", width=1, capstyle="butt", joinstyle="miter", tags=None):
        return self._add("line", coords, {"fill": fill, "width": width, "capstyle": capstyle,
                                          "joinstyle": joinstyle}, tags)

    def create_oval(self, x0, y0, x1, y1, fill="", outline="", width=1, tags=None):
        return self._add("oval", (x0, y0, x1, y1), {"fill": fill, "outline": outline, "width": width}, tags)

    def create_rectangle(self, x0, y0, x1, y1, fill="", outline="", width=1, tags=None):
        return self._add("rectangle", (x0, y0, x1, y1), {"fill": fill, "outline": outline, "width": width}, tags)

    def create_polygon(self, *coords, fill="", outline="", width=1, tags=None):
        return self._add("polygon", coords, {"fill": fill, "outline": outline, "width": width}, tags)

    def create_text(self, x, y, text="", fill=FG, font=None, anchor="center", justify="center", tags=None):
        return self._add("text", (x, y), {"text": str(text), "fill": fill, "font": font,
                                           "anchor": anchor, "justify": justify}, tags)

    # Requêtes, à la manière de Tk ----------------------------------------
    def _matching(self, tag):
        if isinstance(tag, int):
            item = self._items.get(tag)
            return [item] if item else []
        if tag == "all":
            return list(self._items.values())
        return [item for item in self._items.values() if tag in item.tags]

    def find_withtag(self, tag) -> tuple[int, ...]:
        return tuple(item.id for item in self._matching(tag))

    def find_all(self) -> tuple[int, ...]:
        return tuple(self._items)

    def coords(self, tag) -> list[float]:
        items = self._matching(tag)
        return list(items[0].coords) if items else []

    def type(self, tag) -> str | None:
        items = self._matching(tag)
        return items[0].kind if items else None

    def itemcget(self, tag, option):
        items = self._matching(tag)
        if not items:
            return ""
        value = items[0].options.get(option, "")
        return "" if value is None else str(value) if not isinstance(value, str) else value

    def gettags(self, tag) -> tuple[str, ...]:
        items = self._matching(tag)
        return items[0].tags if items else ()

    def delete(self, tag) -> None:
        for item in self._matching(tag):
            del self._items[item.id]
            self._touch(item)

    def tag_bind(self, tag: str, sequence: str, callback: Callable) -> None:
        self._bindings[(tag, sequence)] = callback

    def _touch(self, item):
        if self.dynamic_tag not in item.tags:
            self._static_dirty = True
        self.update()

    # Survol ---------------------------------------------------------------
    def _bound_tags(self, item):
        return [tag for tag in item.tags if (tag, "<Enter>") in self._bindings
                or (tag, "<Leave>") in self._bindings]

    def _contains(self, item, x, y) -> bool:
        if item.kind in ("oval", "rectangle"):
            x0, y0, x1, y1 = item.coords
            return min(x0, x1) - 1 <= x <= max(x0, x1) + 1 and min(y0, y1) - 1 <= y <= max(y0, y1) + 1
        if item.kind == "text":
            return self._text_rect(item).adjusted(-2, -2, 2, 2).contains(QPointF(x, y))
        return False

    def hover_at(self, x: float, y: float) -> None:
        """Survol de la souris à la position donnée (appelé aussi par les tests)."""
        target = None
        for item in reversed(list(self._items.values())):
            if self._bound_tags(item) and self._contains(item, x, y):
                target = item
                break
        ident = target.id if target else None
        if ident == self._hovered:
            return
        had = self._hovered is not None
        previous = self._items.get(self._hovered) if had else None
        self._hovered = ident
        if had:
            leave = next((self._bindings[(t, "<Leave>")] for t in (previous.tags if previous else ())
                          if (t, "<Leave>") in self._bindings), None)
            if leave is None and previous is None:
                # L'élément survolé a été effacé entre-temps : rétablir le texte par défaut.
                leave = next((cb for (_, seq), cb in self._bindings.items() if seq == "<Leave>"), None)
            if leave is not None:
                leave(None)
        if target is not None:
            enter = next((self._bindings[(t, "<Enter>")] for t in target.tags
                          if (t, "<Enter>") in self._bindings), None)
            if enter is not None:
                enter(None)

    def mouseMoveEvent(self, event):  # noqa: N802 (API Qt)
        position = event.position()
        self.hover_at(position.x(), position.y())
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self.hover_at(-1000, -1000)
        super().leaveEvent(event)

    # Rendu ----------------------------------------------------------------
    def resizeEvent(self, event):  # noqa: N802
        self._static_dirty = True
        super().resizeEvent(event)
        if self.on_resize is not None:
            self.on_resize()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if self.on_resize is not None:
            self.on_resize()

    @staticmethod
    def _qfont(spec):
        if isinstance(spec, QFont):
            return spec
        result = QFont(QApplication.font())
        if isinstance(spec, (tuple, list)) and spec:
            if len(spec) > 1:
                result.setPointSizeF(float(spec[1]))
            result.setBold("bold" in spec[2:])
        return result

    def _text_rect(self, item) -> QRectF:
        metrics = QFontMetricsF(self._qfont(item.options.get("font")))
        lines = item.options["text"].split("\n")
        width = max((metrics.horizontalAdvance(line) for line in lines), default=0)
        height = metrics.height() * len(lines)
        x, y = item.coords[:2]
        anchor = item.options.get("anchor", "center")
        left = x - width / 2
        if anchor in ("w", "nw", "sw"):
            left = x
        elif anchor in ("e", "ne", "se"):
            left = x - width
        top = y - height / 2
        if anchor in ("n", "nw", "ne"):
            top = y
        elif anchor in ("s", "sw", "se"):
            top = y - height
        return QRectF(left, top, width, height)

    def _paint_item(self, painter: QPainter, item: _Item) -> None:
        o = item.options
        c = item.coords
        if item.kind == "line":
            if len(c) < 4:
                return
            pen = QPen(QColor(o["fill"]), float(o["width"]))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap if o["capstyle"] == "round" else Qt.PenCapStyle.FlatCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin if o["joinstyle"] == "round" else Qt.PenJoinStyle.MiterJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            path = QPainterPath(QPointF(c[0], c[1]))
            for i in range(2, len(c) - 1, 2):
                path.lineTo(c[i], c[i + 1])
            painter.drawPath(path)
            return
        if item.kind == "text":
            painter.setPen(QColor(o["fill"]))
            painter.setFont(self._qfont(o.get("font")))
            flags = Qt.AlignmentFlag.AlignVCenter | {
                "left": Qt.AlignmentFlag.AlignLeft, "right": Qt.AlignmentFlag.AlignRight
            }.get(o.get("justify"), Qt.AlignmentFlag.AlignHCenter)
            painter.drawText(self._text_rect(item).adjusted(-1, 0, 1, 0), int(flags), o["text"])
            return
        outline = o.get("outline")
        pen = QPen(QColor(outline), float(o.get("width") or 1)) if outline else Qt.PenStyle.NoPen
        painter.setPen(pen)
        painter.setBrush(QBrush(QColor(o["fill"])) if o.get("fill") else Qt.BrushStyle.NoBrush)
        if item.kind == "oval":
            painter.drawEllipse(QRectF(QPointF(c[0], c[1]), QPointF(c[2], c[3])).normalized())
        elif item.kind == "rectangle":
            painter.drawRect(QRectF(QPointF(c[0], c[1]), QPointF(c[2], c[3])).normalized())
        elif item.kind == "polygon":
            painter.drawPolygon(QPolygonF([QPointF(c[i], c[i + 1]) for i in range(0, len(c) - 1, 2)]))

    def _render_static(self) -> None:
        ratio = self.devicePixelRatioF() or 1.0
        size = self.size()
        pixmap = QPixmap(max(1, int(size.width() * ratio)), max(1, int(size.height() * ratio)))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(self.background)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        for item in self._items.values():
            if self.dynamic_tag not in item.tags:
                self._paint_item(painter, item)
        painter.end()
        self._cache = pixmap
        self._static_dirty = False

    def paintEvent(self, _event):  # noqa: N802
        if self._static_dirty or self._cache is None:
            self._render_static()
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._cache)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        for item in self._items.values():
            if self.dynamic_tag in item.tags:
                self._paint_item(painter, item)
        painter.end()

    def grab_image(self):
        """Image de la carte, pour les captures et diagnostics."""
        return self.grab()

