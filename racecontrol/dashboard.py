"""Tableau de bord du mur des stands fait de panneaux déplaçables.

Chaque panneau (carte, voitures, classement, messages…) est un ``QDockWidget``
d'une fenêtre principale intégrée à l'onglet « Poste ingénieur » : on le
déplace en glissant son titre, on le pose à côté d'un autre, on les empile en
onglets ou on le détache dans sa propre fenêtre (un second écran par
exemple). La disposition est enregistrée avec les préférences.

Les panneaux des voitures s'affichent seuls quand une voiture transmet ; un
panneau fermé par l'utilisateur reste fermé jusqu'à ce qu'il le rouvre.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QDockWidget, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QLayout, QMainWindow, QMenu, QPushButton, QSizePolicy, QTableWidget, QTabWidget,
                               QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

from .qtui import BG, COLORS, MUTED, font

# Version du format de disposition : l'incrémenter quand les panneaux changent.
LAYOUT_VERSION = 2
CAR_KEYS = tuple(f"car{i}" for i in range(1, 5))


@dataclass
class Panel:
    key: str
    title: str
    dock: QDockWidget
    bar: "DockTitle"
    default_visible: bool = True
    auto: bool = False  # visibilité pilotée par l'activité de la voiture
    wanted: bool = True  # dernier souhait de l'application pour les panneaux automatiques
    extras: list = field(default_factory=list)


class DockTitle(QWidget):
    """Barre de titre d'un panneau : poignée de déplacement et boutons sobres."""

    def __init__(self, dashboard: "Dashboard", key: str, title: str, *, badge: str | None = None,
                 color: str | None = None, title_label: QLabel | None = None):
        super().__init__()
        self.dashboard = dashboard
        self.key = key
        self.setObjectName("dockTitle")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 4, 6, 4)
        row.setSpacing(8)
        if badge is not None:
            mark = QLabel(badge)
            mark.setFont(font(10.5, True))
            mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
            mark.setFixedSize(34, 22)
            mark.setStyleSheet(f"background: {color}; color: {BG}; border-radius: 6px;")
            row.addWidget(mark)
        elif color:
            dot = QLabel()
            dot.setFixedSize(8, 8)
            dot.setStyleSheet(f"background: {color}; border-radius: 4px;")
            row.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self.label = title_label or QLabel(title.upper())
        self.label.setObjectName("dockTitleText")
        row.addWidget(self.label, 1)
        self.extras = QHBoxLayout()
        self.extras.setSpacing(8)
        row.addLayout(self.extras, 0)
        self.float_button = self._tool("⧉", "Détacher dans une fenêtre / rattacher")
        self.float_button.clicked.connect(self._toggle_float)
        row.addWidget(self.float_button)
        self.close_button = self._tool("✕", "Masquer ce panneau (le rouvrir depuis « Panneaux »)")
        self.close_button.clicked.connect(lambda: dashboard.hide_panel(key))
        row.addWidget(self.close_button)

    @staticmethod
    def _tool(text, tip):
        tool = QToolButton()
        tool.setObjectName("dockButton")
        tool.setText(text)
        tool.setToolTip(tip)
        tool.setCursor(Qt.CursorShape.PointingHandCursor)
        tool.setAutoRaise(True)
        return tool

    def add_extra(self, widget: QWidget) -> None:
        if self.property("inline"):
            # Le contenu prend la largeur ; le titre se contente de sa place.
            layout = self.layout()
            layout.setStretchFactor(self.label, 0)
            layout.setStretchFactor(self.extras, 1)
        self.extras.addWidget(widget, 1 if self.property("inline") else 0)

    def set_locked(self, locked: bool) -> None:
        self.float_button.setVisible(not locked)
        self.close_button.setVisible(not locked)
        self.setCursor(Qt.CursorShape.ArrowCursor if locked else Qt.CursorShape.OpenHandCursor)

    def _toggle_float(self):
        dock = self.dashboard.panels[self.key].dock
        dock.setFloating(not dock.isFloating())

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        if not self.dashboard.locked:
            self._toggle_float()
        event.accept()


class Dashboard(QMainWindow):
    """Fenêtre principale intégrée qui héberge les panneaux déplaçables."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Widget)
        self.setObjectName("dashboard")
        self.setDockOptions(QMainWindow.DockOption.AnimatedDocks | QMainWindow.DockOption.AllowNestedDocks
                            | QMainWindow.DockOption.AllowTabbedDocks)
        self.setDockNestingEnabled(True)
        self.setTabPosition(Qt.DockWidgetArea.AllDockWidgetAreas, QTabWidget.TabPosition.North)
        self.panels: dict[str, Panel] = {}
        self.user_hidden: set[str] = set()
        self.locked = False
        self.on_change = None

    # --- Panneaux -----------------------------------------------------------
    def add_panel(self, key: str, title: str, widget: QWidget, *, badge=None, color=None,
                  title_label=None, default_visible=True, auto=False, inline=False) -> Panel:
        """``inline`` : le contenu tient dans la barre de titre (panneau d'une seule ligne)."""
        dock = QDockWidget(title, self)
        dock.setObjectName(f"panel-{key}")
        bar = DockTitle(self, key, title, badge=badge, color=color, title_label=title_label)
        dock.setTitleBarWidget(bar)
        if inline:
            bar.setProperty("inline", True)
            bar.add_extra(widget)
            body = QWidget()
            body.setFixedHeight(0)
        else:
            body = QFrame()
            body.setObjectName("dockBody")
            layout = QVBoxLayout(body)
            layout.setContentsMargins(0, 0, 0, 0)
            # Un contenu de hauteur bornée (carburant) borne aussi son panneau.
            layout.setSizeConstraint(QLayout.SizeConstraint.SetMaximumSize)
            layout.addWidget(widget)
        dock.setWidget(body)
        dock.topLevelChanged.connect(lambda floating, d=dock: self._floating_changed(d, floating))
        dock.dockLocationChanged.connect(lambda _area: self._changed())
        panel = Panel(key, title, dock, bar, default_visible=default_visible, auto=auto)
        self.panels[key] = panel
        return panel

    def _floating_changed(self, dock, floating):
        if floating:
            dock.setWindowTitle(f"{dock.windowTitle().split(' · ')[0]} · Race Control")
        else:
            dock.setWindowTitle(dock.windowTitle().split(" · ")[0])
        self._changed()

    def _changed(self):
        if self.on_change is not None:
            self.on_change()

    def hide_panel(self, key: str) -> None:
        self.user_hidden.add(key)
        self.panels[key].dock.hide()
        self._changed()

    def show_panel(self, key: str) -> None:
        self.user_hidden.discard(key)
        panel = self.panels[key]
        if not panel.auto or panel.wanted:
            panel.dock.show()
            panel.dock.raise_()
        self._changed()

    def is_open(self, key: str) -> bool:
        """Le panneau est ouvert (affiché ou rangé dans une pile d'onglets)."""
        return not self.panels[key].dock.isHidden()

    def set_auto_visible(self, key: str, wanted: bool) -> None:
        """Affichage décidé par l'application (voiture active), sauf refus de l'utilisateur."""
        panel = self.panels[key]
        panel.wanted = wanted
        visible = wanted and key not in self.user_hidden
        if panel.dock.isHidden() == visible:
            panel.dock.setVisible(visible)

    def set_locked(self, locked: bool) -> None:
        self.locked = locked
        features = (QDockWidget.DockWidgetFeature.NoDockWidgetFeatures if locked else
                    QDockWidget.DockWidgetFeature.DockWidgetMovable
                    | QDockWidget.DockWidgetFeature.DockWidgetFloatable
                    | QDockWidget.DockWidgetFeature.DockWidgetClosable)
        for panel in self.panels.values():
            panel.dock.setFeatures(features)
            panel.bar.set_locked(locked)

    def menu(self, parent=None) -> QMenu:
        """Liste des panneaux à cocher, recalculée à chaque ouverture."""
        menu = QMenu(parent)
        menu.setObjectName("panelMenu")
        menu.aboutToShow.connect(lambda: self._fill_menu(menu))
        return menu

    def _fill_menu(self, menu: QMenu) -> None:
        menu.clear()
        info = menu.addAction("Glisser un titre : déplacer · double-clic : détacher")
        info.setEnabled(False)
        menu.addSeparator()
        for key, panel in self.panels.items():
            action = menu.addAction(panel.title)
            action.setCheckable(True)
            action.setChecked(key not in self.user_hidden and (self.is_open(key) or (panel.auto and not panel.wanted)))
            if panel.auto and not panel.wanted:
                action.setText(f"{panel.title}  (s'affiche quand la voiture transmet)")
            action.toggled.connect(lambda checked, k=key: self.show_panel(k) if checked else self.hide_panel(k))

    # --- Disposition ----------------------------------------------------------
    def apply_default_layout(self) -> None:
        """Voitures 1 et 3 à gauche, carte au centre, 2 et 4 à droite, messages en bas."""
        p = self.panels
        for panel in p.values():
            panel.dock.setFloating(False)
            self.removeDockWidget(panel.dock)
        self.user_hidden.clear()
        left = Qt.DockWidgetArea.LeftDockWidgetArea
        horizontal, vertical = Qt.Orientation.Horizontal, Qt.Orientation.Vertical
        self.addDockWidget(left, p["car1"].dock)
        self.splitDockWidget(p["car1"].dock, p["map"].dock, horizontal)
        self.splitDockWidget(p["map"].dock, p["car2"].dock, horizontal)
        self.splitDockWidget(p["car1"].dock, p["car3"].dock, vertical)
        self.splitDockWidget(p["car2"].dock, p["car4"].dock, vertical)
        # Carburant sous la carte ; classement et événements, masqués d'abord, à côté.
        self.splitDockWidget(p["map"].dock, p["fuel"].dock, vertical)
        self.splitDockWidget(p["fuel"].dock, p["standings"].dock, horizontal)
        self.splitDockWidget(p["standings"].dock, p["events"].dock, horizontal)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, p["notes"].dock)
        for key, panel in p.items():
            panel.dock.setVisible(panel.default_visible and (not panel.auto or panel.wanted))
            if not panel.default_visible:
                self.user_hidden.add(key)
        self._pending_sizes = True
        self._apply_default_sizes()
        self.set_locked(self.locked)
        self._changed()

    def _apply_default_sizes(self) -> None:
        """Largeurs des colonnes et hauteur du carburant, une fois la fenêtre à sa taille."""
        if not getattr(self, "_pending_sizes", False) or not self.isVisible() or self.height() < 200:
            return
        self._pending_sizes = False
        p = self.panels
        self.resizeDocks([p["car1"].dock, p["map"].dock, p["car2"].dock], [330, 640, 330],
                         Qt.Orientation.Horizontal)
        fuel = p["fuel"].dock
        if not fuel.isHidden():
            wanted = fuel.widget().sizeHint().height() + fuel.titleBarWidget().sizeHint().height()
            self.resizeDocks([fuel], [min(wanted, int(self.height() * 0.45))], Qt.Orientation.Vertical)

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._apply_default_sizes()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._apply_default_sizes()

    def save_layout(self) -> dict:
        return {"version": LAYOUT_VERSION, "state": bytes(self.saveState(LAYOUT_VERSION).toBase64()).decode("ascii"),
                "hidden": sorted(self.user_hidden), "locked": self.locked}

    def restore_layout(self, data) -> bool:
        """Reprend une disposition enregistrée ; ignore une disposition d'un autre format."""
        if not isinstance(data, dict) or data.get("version") != LAYOUT_VERSION:
            return False
        state = data.get("state")
        if not isinstance(state, str) or len(state) > 200_000:
            return False
        try:
            raw = QByteArray.fromBase64(state.encode("ascii"))
        except UnicodeEncodeError:
            return False
        if not self.restoreState(raw, LAYOUT_VERSION):
            return False
        self._pending_sizes = False
        hidden = data.get("hidden")
        if isinstance(hidden, list):
            self.user_hidden = {k for k in hidden if isinstance(k, str) and k in self.panels}
        for key, panel in self.panels.items():
            if panel.auto:
                self.set_auto_visible(key, panel.wanted)
            elif key in self.user_hidden:
                panel.dock.hide()
        self.set_locked(data.get("locked") is True)
        return True


# --- Petits éléments graphiques ---------------------------------------------
class RevBar(QWidget):
    """Compte-tours en diodes, avec la zone de passage annoncée par GT7."""

    SEGMENTS = 18

    def __init__(self):
        super().__init__()
        self.state = (None, None, None)
        self.setFixedHeight(14)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_values(self, rpm, low, high):
        state = (None if rpm is None else int(rpm // 50), low, high)
        if state != self.state:
            self.state = state
            self._rpm, self._low, self._high = rpm, low, high
            self.update()

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rpm, low, high = getattr(self, "_rpm", None), getattr(self, "_low", None), getattr(self, "_high", None)
        gap = 3
        width = (self.width() - gap * (self.SEGMENTS - 1)) / self.SEGMENTS
        lit = 0
        start = 0.
        if rpm is not None and high and high > 0:
            start = high * 0.45
            lit = max(0., min(1., (rpm - start) / max(1., high - start))) * self.SEGMENTS
        shift = rpm is not None and high and rpm >= high
        for i in range(self.SEGMENTS):
            fraction = (i + 1) / self.SEGMENTS
            if low and high and high > start and start + fraction * (high - start) >= low:
                color = "#f43f5e" if fraction > 0.92 else "#fbbf24"
            else:
                color = "#34d399"
            painter.setPen(Qt.PenStyle.NoPen)
            if shift:
                painter.setBrush(QColor("#38bdf8"))
            elif i < lit:
                painter.setBrush(QColor(color))
            else:
                painter.setBrush(QColor("#1d2b3d"))
            painter.drawRoundedRect(QRectF(i * (width + gap), 2, width, self.height() - 4), 2.5, 2.5)
        painter.end()


class FuelBar(QWidget):
    """Jauge de carburant, avec le repère de ce qu'il faut pour finir quand il est connu."""

    def __init__(self):
        super().__init__()
        self.values = (None, None)
        self.setFixedHeight(10)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_values(self, percent, needed):
        values = (None if percent is None else round(percent, 1), None if needed is None else round(needed, 1))
        if values != self.values:
            self.values = values
            self.update()

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        percent, needed = self.values
        rect = QRectF(0, 1, self.width(), self.height() - 2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#1d2b3d"))
        painter.drawRoundedRect(rect, 4, 4)
        if percent is not None:
            fraction = max(0., min(100., percent)) / 100
            color = "#34d399" if fraction > 0.25 else ("#fbbf24" if fraction > 0.1 else "#f43f5e")
            if fraction > 0:
                painter.setBrush(QColor(color))
                painter.drawRoundedRect(QRectF(0, 1, max(8., rect.width() * fraction), rect.height()), 4, 4)
        if needed is not None and 0 < needed <= 100:
            x = rect.width() * needed / 100
            painter.setPen(QPen(QColor("#f8fafc"), 2))
            painter.drawLine(int(x), 0, int(x), self.height())
        painter.end()


# --- Panneaux compacts ---------------------------------------------------------
def _cell(text, *, color=None, bold=False, align=Qt.AlignmentFlag.AlignCenter):
    item = QTableWidgetItem(str(text))
    item.setTextAlignment(align | Qt.AlignmentFlag.AlignVCenter)
    if color:
        item.setForeground(QColor(color))
    if bold:
        item.setFont(font(10, True))
    return item


def compact_table(headers) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setObjectName("compactTable")
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().hide()
    table.setShowGrid(False)
    table.setAlternatingRowColors(True)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    table.verticalHeader().setDefaultSectionSize(24)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    table.horizontalHeader().setMinimumSectionSize(28)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    table.setWordWrap(False)
    return table


class StandingsPanel(QWidget):
    """Classement de l'écurie : position GT7, tours, derniers temps et écarts."""

    HEADERS = ("Pos", "N°", "Pilote", "Tour", "Dernier", "Meilleur", "Écart")

    def __init__(self, lap_text):
        super().__init__()
        self.lap_text = lap_text
        self._signature = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 8)
        self.table = compact_table(self.HEADERS)
        header = self.table.horizontalHeader()
        for column in range(len(self.HEADERS)):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)

    def update_data(self, cars, names):
        active = [s for s in cars if s.has_data]
        active.sort(key=lambda s: (s.race_position is None, s.race_position or 0, s.number))
        best = min((s.best_lap_ms for s in active if s.best_lap_ms), default=None)
        rows = []
        for s in active:
            if s.gap_laps:
                gap = f"+{s.gap_laps} T"
            elif s.gap_s is not None and s.gap_s >= 0.05:
                gap = f"+{s.gap_s:.1f} s"
            else:
                gap = "—" if s.gap_s is None else "tête"
            rows.append((s.number, "—" if s.race_position is None else f"P{s.race_position}",
                         names[s.number - 1], "—" if s.lap is None else s.lap,
                         self.lap_text(s.last_lap_ms), self.lap_text(s.best_lap_ms),
                         gap, bool(best and s.best_lap_ms == best), s.connected))
        signature = tuple(rows)
        if signature == self._signature:
            return
        self._signature = signature
        self.table.setRowCount(len(rows))
        for row, (car, pos, name, lap, last, best_text, gap, team_best, live) in enumerate(rows):
            color = COLORS[car - 1]
            values = (_cell(pos, bold=True), _cell(f"{car:02d}", color=color, bold=True),
                      _cell(name, align=Qt.AlignmentFlag.AlignLeft, color=None if live else MUTED),
                      _cell(lap), _cell(last), _cell(best_text, color="#c084fc" if team_best else None,
                                                     bold=team_best), _cell(gap, color=MUTED))
            for column, item in enumerate(values):
                self.table.setItem(row, column, item)


class RecentEventsPanel(QWidget):
    """Derniers événements de la séance, du plus récent au plus ancien."""

    LIMIT = 40

    def __init__(self, colors):
        super().__init__()
        self.colors = colors
        self.events = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 8)
        self.table = compact_table(("Heure", "Voiture", "Événement", "Détail"))
        header = self.table.horizontalHeader()
        for column in (0, 1, 2):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)

    def clear(self):
        self.events = []
        self.table.setRowCount(0)

    def add_events(self, events):
        if not events:
            return
        self.events = (self.events + list(events))[-self.LIMIT:]
        shown = list(reversed(self.events))
        self.table.setRowCount(len(shown))
        for row, e in enumerate(shown):
            color = self.colors.get(e.kind)
            values = (_cell(time.strftime("%H:%M:%S", time.localtime(e.wall)), color=MUTED),
                      _cell(f"{e.car:02d}", color=COLORS[e.car - 1] if 0 < e.car <= 4 else None, bold=True),
                      _cell(e.label, color=color, bold=True, align=Qt.AlignmentFlag.AlignLeft),
                      _cell(e.text, align=Qt.AlignmentFlag.AlignLeft))
            for column, item in enumerate(values):
                self.table.setItem(row, column, item)


def panel_button(text, menu=None, command=None) -> QPushButton:
    widget = QPushButton(text)
    widget.setProperty("toolbar", True)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if menu is not None:
        widget.setMenu(menu)
    if command is not None:
        widget.clicked.connect(command)
    return widget


def paint_logo(painter: QPainter, side: float) -> None:
    """Emblème : drapeau à damier sur un écusson dégradé (aussi l'icône du logiciel)."""
    from PySide6.QtGui import QLinearGradient
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    gradient = QLinearGradient(0, 0, side, side)
    gradient.setColorAt(0, QColor("#0ea5e9"))
    gradient.setColorAt(1, QColor("#6366f1"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawRoundedRect(QRectF(0, 0, side, side), side * 0.26, side * 0.26)
    cell = side * 0.17
    left, top = side * 0.27, side * 0.20
    painter.setPen(QPen(QColor("#f8fafc"), max(1.5, side * 0.05)))
    painter.drawLine(QPointF(left, top), QPointF(left, side * 0.84))
    painter.setPen(Qt.PenStyle.NoPen)
    for row in range(3):
        for column in range(3):
            painter.setBrush(QColor("#f8fafc" if (row + column) % 2 == 0 else "#0b1220"))
            painter.drawRect(QRectF(left + column * cell, top + row * cell, cell, cell))


class Logo(QWidget):
    """Emblème de l'application dans l'en-tête."""

    def __init__(self, size=38):
        super().__init__()
        self.setFixedSize(size, size)

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        paint_logo(painter, self.width())
        painter.end()


class StatusPill(QLabel):
    """Pastille d'état de l'en-tête (voitures en direct, réception…)."""

    def __init__(self, text=""):
        super().__init__(text)
        self.setObjectName("statusPill")
        self._color = None
        self.set_state(text, MUTED)

    def set_state(self, text, color):
        if text != self.text():
            self.setText(text)
        if color != self._color:
            self._color = color
            self.setStyleSheet(f"QLabel#statusPill {{ color: {color}; border: 1px solid {color}; }}")
