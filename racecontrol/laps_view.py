"""Onglet « Tours et écarts » : rythme de chaque pilote et historique des tours."""
from __future__ import annotations

import csv
from pathlib import Path
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .qtui import StringVar, bound_label, text_label

MUTED = "#8fa3b8"


def lap_text(ms) -> str:
    if ms is None or ms != ms or ms <= 0:
        return "—"
    ms = int(round(ms))
    return f"{ms // 60000}:{(ms % 60000) / 1000:06.3f}"


def sector_text(ms) -> str:
    if ms is None or ms <= 0:
        return "—"
    return lap_text(ms) if ms >= 60000 else f"{ms / 1000:.3f}"


def delta_text(ms) -> str:
    if ms is None:
        return ""
    return f"{'+' if ms > 0 else '−' if ms < 0 else '±'}{abs(ms) / 1000:.3f}"


def sectors_line(values) -> str:
    return " · ".join(sector_text(v) for v in values) if values else "—"


def live_split_text(state) -> str:
    """« S2 25.001 (−0.123) » : dernier secteur bouclé et écart au meilleur."""
    if not state.last_split:
        return "—"
    number, value, delta = state.last_split
    suffix = f" ({delta_text(delta)})" if delta is not None else ""
    return f"S{number} {sector_text(value)}{suffix}"


def gap_text(snapshot) -> str:
    if snapshot.gap_laps is None:
        return "—"
    if snapshot.gap_laps > 0:
        return f"+{snapshot.gap_laps} tour{'s' if snapshot.gap_laps > 1 else ''}"
    if snapshot.gap_s is None:
        return "—"
    return "En tête" if snapshot.gap_s < 0.05 else f"+{snapshot.gap_s:.1f} s"


def make_table(columns, *, rows=0, stretch_from=0) -> QTableWidget:
    """Tableau en lecture seule, au style de l'application."""
    table = QTableWidget(rows, len(columns))
    table.setHorizontalHeaderLabels([title for _, title, _ in columns])
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.verticalHeader().setDefaultSectionSize(28)
    header = table.horizontalHeader()
    for index, (_, _, width) in enumerate(columns):
        table.setColumnWidth(index, width)
        if index >= stretch_from:
            header.setSectionResizeMode(index, QHeaderView.ResizeMode.Stretch)
    return table


def table_values(table: QTableWidget) -> list[tuple[str, ...]]:
    """Contenu affiché, ligne par ligne (utilisé par les tests et l'export)."""
    return [tuple(table.item(r, c).text() if table.item(r, c) else "" for c in range(table.columnCount()))
            for r in range(table.rowCount())]


def fill_row(table: QTableWidget, row: int, values, *, color=None, bold=False, left=(0,)) -> None:
    for column, value in enumerate(values):
        item = table.item(row, column)
        if item is None:
            item = QTableWidgetItem()
            table.setItem(row, column, item)
        item.setText(str(value))
        item.setTextAlignment((Qt.AlignmentFlag.AlignLeft if column in left else Qt.AlignmentFlag.AlignCenter)
                              | Qt.AlignmentFlag.AlignVCenter)
        item.setForeground(QColor(color) if color else QColor("#ecf3fa"))
        font = item.font()
        font.setBold(bold)
        item.setFont(font)


class LapsPanel(QWidget):
    SUMMARY = (("car", "Voiture", 80), ("driver", "Pilote", 170), ("laps", "Tours", 70),
               ("last", "Dernier", 100), ("best", "Meilleur", 100), ("avg", "Moyenne 5 tours", 130),
               ("spread", "Régularité ±", 110), ("gap", "Écart équipe", 110))

    SECTORS = (("car", "Voiture", 80), ("current", "En cours", 90), ("live", "Dernier secteur", 160),
               ("last", "Secteurs du dernier tour", 250), ("best", "Meilleurs secteurs", 250),
               ("optimal", "Tour optimal", 110))

    def __init__(self, parent=None, *, sessions_dir: Path, log=None, on_calibrate=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.on_calibrate = on_calibrate
        self.sessions_dir = sessions_dir
        self.log = log or (lambda _: None)
        self._signature = None
        self._sector_signature = None
        self._cars = ()
        self._names = ()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(text_label("RYTHME DES PILOTES", role="subheading"))
        head.addStretch(1)
        self.export_status = StringVar("")
        head.addWidget(bound_label(self.export_status, muted=True))
        export = QPushButton("Exporter les tours (CSV)")
        export.clicked.connect(self.export_csv)
        head.addWidget(export)
        layout.addLayout(head)
        self.summary = make_table(self.SUMMARY, rows=4, stretch_from=1)
        self.summary.setFixedHeight(4 * 28 + 40)
        layout.addWidget(self.summary)
        layout.addWidget(text_label("Moyenne et régularité sur les 5 derniers tours représentatifs : les tours "
                                    "d'arrêt ou d'incident (plus de 12 % au-dessus de la médiane) sont exclus. "
                                    "L'écart compare les passages sur la ligne reçus par ce poste.",
                                    muted=True, wrap=True))
        head = QHBoxLayout()
        head.addWidget(text_label("TEMPS PAR SECTEUR", role="subheading"))
        self.sector_info = StringVar("Secteurs : sélectionne un circuit")
        head.addWidget(bound_label(self.sector_info, muted=True))
        head.addStretch(1)
        if self.on_calibrate is not None:
            calibrate = QPushButton("Caler sur les secteurs GT7…")
            calibrate.clicked.connect(self.on_calibrate)
            head.addWidget(calibrate)
        layout.addSpacing(6)
        layout.addLayout(head)
        self.sectors = make_table(self.SECTORS, rows=4, stretch_from=2)
        self.sectors.setFixedHeight(4 * 28 + 40)
        layout.addWidget(self.sectors)
        layout.addWidget(text_label("Temps chronométrés par ce poste au passage des limites de secteur, avec "
                                    "l'horloge du jeu ; le dernier secteur est ajusté sur le temps du tour "
                                    "donné par GT7. Tour optimal : somme des meilleurs secteurs (« OPT. » dans GT7).",
                                    muted=True, wrap=True))
        layout.addSpacing(6)
        layout.addWidget(text_label("HISTORIQUE DES TOURS", role="subheading"))
        columns = (("lap", "Tour", 80),) + tuple((str(n), f"Voiture {n}", 180) for n in range(1, 5))
        self.history = make_table(columns, stretch_from=1)
        layout.addWidget(self.history, 1)
        layout.addWidget(text_label("★ meilleur tour du pilote · (S) tour exclu du rythme (arrêt ou incident)",
                                    muted=True))

    def update_data(self, cars, names) -> None:
        self._update_sectors(cars)
        signature = (tuple((s.number, len(s.lap_history), s.lap_history[-1].lap if s.lap_history else None,
                            s.gap_laps, None if s.gap_s is None else round(s.gap_s, 1)) for s in cars),
                     tuple(names))
        if signature == self._signature:
            return
        self._signature = signature
        self._cars, self._names = tuple(cars), tuple(names)
        self.summary.setRowCount(len(cars))
        for row, (s, name) in enumerate(zip(cars, names)):
            fill_row(self.summary, row, (
                f"{s.number:02d}", name, len(s.lap_history),
                lap_text(s.lap_history[-1].time_ms if s.lap_history else None),
                lap_text(min((r.time_ms for r in s.lap_history), default=None)),
                lap_text(s.average_lap_ms),
                "—" if s.consistency_ms is None else f"{s.consistency_ms / 1000:.2f} s",
                gap_text(s)), left=(1,))
        self.history.setHorizontalHeaderLabels(["Tour"] + [f"{n:02d} · {name}" for n, name in enumerate(names, 1)])
        rows: dict[int, list[str]] = {}
        for s in cars:
            best = min((r.time_ms for r in s.lap_history), default=None)
            for record in s.lap_history:
                cells = rows.setdefault(record.lap, ["—"] * 4)
                text = lap_text(record.time_ms)
                if record.time_ms == best:
                    text = "★ " + text
                elif record.outlier:
                    text += " (S)"
                cells[s.number - 1] = text
        laps = sorted(rows, reverse=True)
        self.history.setRowCount(len(laps))
        for row, lap in enumerate(laps):
            fill_row(self.history, row, (lap, *rows[lap]), left=())

    def _update_sectors(self, cars) -> None:
        rows = []
        for s in cars:
            state = getattr(s, "sectors", None)
            if state is None or not state.count:
                rows.append((f"{s.number:02d}", "—", "—", "—", "—", "—"), )
                continue
            last = state.laps[-1].times_ms if state.laps else ()
            rows.append((f"{s.number:02d}", "—" if state.current is None or not s.connected else f"S{state.current}",
                         live_split_text(state), sectors_line(last), sectors_line(state.best_ms),
                         lap_text(state.optimal_ms)))
        signature = tuple(rows)
        if signature == self._sector_signature:
            return
        self._sector_signature = signature
        self.sectors.setRowCount(len(rows))
        for index, (s, row) in enumerate(zip(cars, rows)):
            state = getattr(s, "sectors", None)
            delta = state.last_split[2] if state is not None and state.last_split else None
            color = None if delta is None else "#a78bfa" if delta <= 0 else "#fbbf24"
            fill_row(self.sectors, index, row, color=color, left=())

    def export_csv(self) -> Path | None:
        if not any(s.lap_history for s in self._cars):
            self.export_status.set("Aucun tour bouclé à exporter.")
            return None
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        path = self.sessions_dir / time.strftime("tours_%Y%m%d_%H%M%S.csv")
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.writer(stream, delimiter=";")
                count = max((getattr(s, "sectors", None).count for s in self._cars
                             if getattr(s, "sectors", None) is not None), default=0)
                writer.writerow(["voiture", "pilote", "tour", "temps_ms", "temps", "exclu_du_rythme",
                                 *[f"secteur_{n}_ms" for n in range(1, count + 1)]])
                for s, name in zip(self._cars, self._names):
                    state = getattr(s, "sectors", None)
                    by_lap = {lap.lap: lap.times_ms for lap in state.laps} if state is not None else {}
                    for r in s.lap_history:
                        split = list(by_lap.get(r.lap, ()))
                        writer.writerow([s.number, name, r.lap, r.time_ms, lap_text(r.time_ms),
                                         "oui" if r.outlier else "non",
                                         *(split + [""] * (count - len(split)))])
        except OSError as exc:
            self.export_status.set("Export impossible : " + str(exc))
            return None
        self.export_status.set(f"Exporté : {path.name}")
        self.log("Tours exportés : " + str(path))
        return path
