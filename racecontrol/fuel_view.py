"""Panneau « Carburant » du mur des stands : niveau et consommation de chaque voiture.

Pour chaque voiture qui transmet : une jauge du réservoir graduée en tours
restants, le repère du carburant nécessaire pour finir, la consommation moyenne,
celle du dernier tour et du tour en cours, l'autonomie, le plan d'arrivée et un
histogramme des derniers tours. Tout vient des valeurs GT7 (niveau et capacité
du réservoir) : les pourcentages sont des pourcentages du réservoir.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from .qtui import BG, COLORS, MUTED, font

GOOD, WARN, BAD = "#34d399", "#fbbf24", "#f43f5e"
TRACK = "#1d2b3d"


def level_color(percent, remaining_laps=None) -> str:
    if remaining_laps is not None:
        return GOOD if remaining_laps > 5 else (WARN if remaining_laps > 2 else BAD)
    if percent is None:
        return MUTED
    return GOOD if percent > 25 else (WARN if percent > 10 else BAD)


def percent_text(value, decimals=1, suffix=" %") -> str:
    return "—" if value is None else f"{value:.{decimals}f}{suffix}"


def plan_text(s) -> tuple[str, str]:
    """Plan d'arrivée, court, et sa couleur, à partir de la stratégie calculée par la flotte."""
    if s.stops_needed:
        text = f"+{s.fuel_to_add_percent:.0f} % À AJOUTER"
        if s.last_lap_before_stop:
            text = f"ARRÊT ≤ T{s.last_lap_before_stop} · " + text
        if s.stops_needed > 1:
            text += f" · {s.stops_needed} ARRÊTS"
        return text, BAD
    if s.stops_needed == 0 and s.measured_laps >= 2:
        if s.fuel_percent is not None and s.fuel_needed_percent is not None:
            return f"ARRIVÉE OK · MARGE {max(0., s.fuel_percent - s.fuel_needed_percent):.1f} %", GOOD
        return "ARRIVÉE OK", GOOD
    if s.measured_laps:
        return "ESTIMATION PROVISOIRE", MUTED
    return "EN ATTENTE DE TOURS", MUTED


class FuelGauge(QWidget):
    """Réservoir horizontal : niveau, une graduation par tour d'autonomie, repère d'arrivée."""

    def __init__(self):
        super().__init__()
        self.state = None
        self.setMinimumSize(150, 26)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_values(self, percent, consumption, needed, remaining_laps):
        state = tuple(None if v is None else round(v, 1) for v in (percent, consumption, needed, remaining_laps))
        if state != self.state:
            self.state = state
            self.update()

    def paintEvent(self, _event):  # noqa: N802
        percent, consumption, needed, remaining = self.state or (None,) * 4
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        tank = QRectF(1, 3, w - 2, h - 6)
        marker = (tank.left() + 2 + (tank.width() - 4) * needed / 100
                  if needed is not None and 0 < needed <= 100 else None)
        painter.setPen(QPen(QColor("#2c4560"), 1))
        painter.setBrush(QColor(TRACK))
        painter.drawRoundedRect(tank, 7, 7)
        if percent is not None:
            fraction = max(0., min(100., percent)) / 100
            fill = QRectF(tank.left() + 2, tank.top() + 2, max(0., (tank.width() - 4) * fraction), tank.height() - 4)
            if fill.width() > 0:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(level_color(percent, remaining)))
                painter.drawRoundedRect(fill, 5, 5)
            # Une graduation par tour : ce qu'il reste, tour par tour.
            if consumption and consumption > 0.05:
                laps = int(percent / consumption)
                if laps <= 60:
                    painter.setPen(QPen(QColor(11, 18, 32, 80), 1))
                    for lap in range(1, laps + 1):
                        x = tank.left() + 2 + (tank.width() - 4) * (percent - lap * consumption) / 100
                        painter.drawLine(int(x), int(fill.top() + 3), int(x), int(fill.bottom() - 3))
            # Niveau lisible dans une pastille, au bout du remplissage.
            painter.setFont(font(9.5, True))
            label = f"{percent:.1f} %"
            text_width = painter.fontMetrics().horizontalAdvance(label) + 14
            x = min(max(tank.left() + 4, fill.right() - text_width - 2), tank.right() - text_width - 4)
            if marker is not None and x - 4 < marker < x + text_width + 4:
                # La pastille s'écarte du repère « besoin » pour que les deux restent lisibles.
                before = marker - text_width - 6
                x = before if before >= tank.left() + 4 else min(marker + 6, tank.right() - text_width - 4)
            pill = QRectF(x, tank.top() + 3, text_width, tank.height() - 6)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(11, 18, 32, 200))
            painter.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
            painter.setPen(QColor("#f8fafc"))
            painter.drawText(pill, int(Qt.AlignmentFlag.AlignCenter), label)
        if marker is not None:
            x = marker
            painter.setPen(QPen(QColor("#f8fafc"), 2))
            painter.drawLine(int(x), 0, int(x), h)
            painter.setBrush(QColor("#f8fafc"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QRectF(x - 3, 0, 6, 6))
        painter.end()


class LapBars(QWidget):
    """Consommation des derniers tours complets, avec la moyenne en pointillé."""

    LAPS = 10

    def __init__(self):
        super().__init__()
        self.laps = ()
        self.average = None
        self.setFixedSize(120, 42)
        self.setToolTip("Consommation des derniers tours complets (barres) et moyenne (pointillé)")

    def set_values(self, laps, average):
        laps = tuple((lap, round(used, 2)) for lap, used in laps[-self.LAPS:])
        average = None if average is None else round(average, 2)
        if (laps, average) != (self.laps, self.average):
            self.laps, self.average = laps, average
            self.update()

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        chart = QRectF(0, 2, w, h - 14)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#0f1a29"))
        painter.drawRoundedRect(chart, 5, 5)
        painter.setFont(font(7, True))
        if not self.laps:
            painter.setPen(QColor(MUTED))
            painter.drawText(chart, int(Qt.AlignmentFlag.AlignCenter), "aucun tour mesuré")
            painter.end()
            return
        top = max(used for _, used in self.laps) * 1.15
        if self.average:
            top = max(top, self.average * 1.15)
        slot = chart.width() / self.LAPS
        bar = slot * 0.62
        for index, (lap, used) in enumerate(self.laps):
            x = chart.left() + slot * (self.LAPS - len(self.laps) + index) + (slot - bar) / 2
            height = (chart.height() - 6) * used / top
            color = "#38bdf8"
            if self.average:
                color = BAD if used > self.average * 1.05 else (GOOD if used < self.average * 0.95 else "#38bdf8")
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(QRectF(x, chart.bottom() - 3 - height, bar, height), 2, 2)
            if index == len(self.laps) - 1 or index == 0:
                painter.setPen(QColor(MUTED))
                painter.drawText(QRectF(x - 8, chart.bottom(), bar + 16, 12), int(Qt.AlignmentFlag.AlignCenter),
                                 f"T{lap}")
        if self.average:
            y = chart.bottom() - 3 - (chart.height() - 6) * self.average / top
            pen = QPen(QColor("#f8fafc"), 1, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawLine(int(chart.left() + 2), int(y), int(chart.right() - 2), int(y))
        painter.end()


class FuelRow(QFrame):
    """Une voiture : jauge, consommations, autonomie, plan d'arrivée et histogramme."""

    def __init__(self, car):
        super().__init__()
        self.car = car
        self.setObjectName("fuelRow")
        color = COLORS[car - 1]
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 3, 8, 3)
        row.setSpacing(10)
        badge = QLabel(f"{car:02d}")
        badge.setFont(font(10.5, True))
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedSize(34, 22)
        badge.setStyleSheet(f"background: {color}; color: {BG}; border-radius: 6px;")
        row.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        middle = QVBoxLayout()
        middle.setSpacing(2)
        # Le nom du pilote est sur sa fiche ; ici le numéro suffit (nom en info-bulle).
        self.badge = badge
        self.name = f"Pilote {car}"
        self.plan = QLabel("")
        self.plan.setFont(font(8.5, True))
        self.plan.setMinimumWidth(40)
        self.plan.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        middle.addWidget(self.plan)
        self.gauge = FuelGauge()
        middle.addWidget(self.gauge)
        row.addLayout(middle, 1)
        stats = QGridLayout()
        stats.setHorizontalSpacing(6)
        stats.setVerticalSpacing(0)
        self.values = {}
        for index, (key, title) in enumerate((("average", "Moy."), ("last", "Dernier"),
                                              ("current", "Ce tour"), ("range", "Autonomie"))):
            label = QLabel(title)
            label.setProperty("muted", True)
            label.setFont(font(8.5))
            value = QLabel("—")
            value.setFont(font(10, True))
            value.setAlignment(Qt.AlignmentFlag.AlignRight)
            value.setMinimumWidth(62)
            row_index, column = index % 2, (index // 2) * 2
            stats.addWidget(label, row_index, column)
            stats.addWidget(value, row_index, column + 1)
            self.values[key] = value
        stats.setColumnMinimumWidth(2, 60)
        row.addLayout(stats)
        self.bars = LapBars()
        row.addWidget(self.bars, 0, Qt.AlignmentFlag.AlignVCenter)

    @staticmethod
    def _set(label, text):
        if label.text() != text:
            label.setText(text)

    def update_data(self, s, name):
        if name != self.name:
            self.name = name
            self.badge.setToolTip(name)
        live = s.connected
        consumption = s.consumption_percent_per_lap
        self.gauge.set_values(s.fuel_percent, consumption if live else None,
                              s.fuel_needed_percent if live else None, s.remaining_laps if live else None)
        last = s.fuel_laps[-1][1] if s.fuel_laps else None
        self._set(self.values["average"], percent_text(consumption, 2, " %/t"))
        self._set(self.values["last"], percent_text(last, 2))
        self._set(self.values["current"], percent_text(s.fuel_this_lap, 2))
        self._set(self.values["range"], percent_text(s.remaining_laps, 1, " tours"))
        color = MUTED
        if last is not None and consumption:
            color = BAD if last > consumption * 1.05 else (GOOD if last < consumption * 0.95 else "#e2e8f0")
        self.values["last"].setStyleSheet(f"color: {color};")
        text, plan_color = plan_text(s) if live else ("SIGNAL PERDU" if s.has_data else "EN ATTENTE", MUTED)
        self._set(self.plan, text)
        self.plan.setToolTip(text)
        self.plan.setStyleSheet(f"color: {plan_color};")
        self.bars.set_values(s.fuel_laps, consumption)


class FuelPanel(QWidget):
    """Carburant de toute l'écurie : une ligne par voiture qui transmet."""

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)
        self.rows = {car: FuelRow(car) for car in range(1, 5)}
        for row in self.rows.values():
            layout.addWidget(row)
        self.empty = QLabel("Les voitures apparaissent ici dès qu'elles transmettent.")
        self.empty.setProperty("muted", True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.empty)
        legend = QLabel("Graduations : un tour d'autonomie chacune · trait blanc : carburant pour finir · "
                        "% du réservoir")
        legend.setProperty("muted", True)
        legend.setFont(font(8))
        legend.setWordWrap(True)
        layout.addWidget(legend)
        self._fit_height()

    def _fit_height(self):
        """Pas plus haut que son contenu : la place restante revient à la carte."""
        layout = self.layout()
        layout.activate()
        self.setMaximumHeight(max(80, layout.sizeHint().height()))

    def update_data(self, cars, names):
        active = {s.number for s in cars if s.has_data}
        changed = False
        for s in cars:
            row = self.rows[s.number]
            visible = s.number in active
            if row.isHidden() == visible:
                row.setVisible(visible)
                changed = True
            if visible:
                row.update_data(s, names[s.number - 1])
        if self.empty.isHidden() == (not active):
            self.empty.setVisible(not active)
            changed = True
        if changed:
            self._fit_height()
