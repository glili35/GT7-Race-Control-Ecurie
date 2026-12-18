"""Onglets « Séance » (arrêts, relais, fil des événements) et « Virages »."""
from __future__ import annotations

import csv
from pathlib import Path
import time

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from .laps_view import fill_row, lap_text, make_table
from .qtui import Combo, StringVar, bound_label, text_label, titled, help_badge

EVENT_FILTERS = {
    "Tous les événements": None,
    "Incidents": {"spin", "off_track", "lockup", "wheelspin"},
    "Arrêts au stand": {"pit"},
    "Meilleurs tours": {"best_lap", "team_best"},
}
EVENT_COLORS = {"spin": "#f87171", "off_track": "#f87171", "lockup": "#fbbf24", "wheelspin": "#fbbf24",
                "pit": "#38bdf8", "best_lap": "#a78bfa", "team_best": "#c084fc"}
CORNER_METRICS = {
    "Vitesse mini (km/h)": "min", "Vitesse d'entrée (km/h)": "entry",
    "Vitesse de sortie (km/h)": "exit", "Début du freinage (m avant le repère)": "brake",
}
MAX_EVENT_ROWS = 500


def duration_text(seconds) -> str:
    if seconds is None:
        return "—"
    seconds = int(round(seconds))
    hours, rest = divmod(seconds, 3600)
    return f"{hours}:{rest // 60:02d}:{rest % 60:02d}" if hours else f"{rest // 60}:{rest % 60:02d}"


def stop_summary(stop) -> str:
    parts = [f"{stop.duration_s:.1f} s"]
    if stop.fuel_added_percent is not None:
        parts.append(f"+{stop.fuel_added_percent:.0f} %")
    if stop.tyres_changed:
        parts.append("pneus")
    return " · ".join(parts)


class EventRecorder:
    """Fil des événements enregistré en CSV, un fichier par séance."""

    def __init__(self, sessions_dir: Path, log=None):
        self.sessions_dir = Path(sessions_dir)
        self.log = log or (lambda _: None)
        self.path: Path | None = None
        self.error: str | None = None

    def new_session(self) -> None:
        self.path = None
        self.error = None

    def write(self, events, names) -> None:
        if not events or self.error:
            return
        try:
            if self.path is None:
                self.sessions_dir.mkdir(parents=True, exist_ok=True)
                self.path = self.sessions_dir / time.strftime("evenements_%Y%m%d_%H%M%S.csv")
                with open(self.path, "w", newline="", encoding="utf-8-sig") as stream:
                    csv.writer(stream, delimiter=";").writerow(
                        ["heure", "voiture", "pilote", "tour", "evenement", "virage", "detail"])
                self.log("Fil des événements enregistré dans " + str(self.path))
            with open(self.path, "a", newline="", encoding="utf-8-sig") as stream:
                writer = csv.writer(stream, delimiter=";")
                for e in events:
                    writer.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e.wall)), e.car,
                                     names[e.car - 1] if 0 < e.car <= len(names) else "",
                                     "" if e.lap is None else e.lap, e.label,
                                     "" if e.corner is None else e.corner, e.text])
        except OSError as exc:
            self.error = str(exc)
            self.log("Fil des événements non enregistré : " + self.error)


class SessionPanel(QWidget):
    STOPS = (("car", "Voiture", 80), ("driver", "Pilote", 150), ("n", "Arrêt", 60), ("lap", "Tour", 60),
             ("still", "Immobile", 90), ("fuel", "Carburant", 90), ("tyres", "Pneus", 90),
             ("lost", "Perdu ≈", 90))
    STINTS = (("car", "Voiture", 80), ("driver", "Pilote", 150), ("n", "Relais", 60),
              ("laps", "Tours", 90), ("count", "Bouclés", 70), ("best", "Meilleur", 100),
              ("avg", "Moyenne", 100), ("fuel", "Carbu.", 80), ("time", "Durée", 90))
    EVENTS = (("time", "Heure", 80), ("car", "Voiture", 140), ("lap", "Tour", 60),
              ("kind", "Événement", 190), ("detail", "Détail", 300))

    def __init__(self, parent=None, *, sessions_dir: Path, log=None, on_report=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.recorder = EventRecorder(sessions_dir, log)
        self.record = True
        self.events: list = []
        self._names: tuple = ()
        self._signature = None
        self._event_signature = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)
        bar = QHBoxLayout()
        bar.addWidget(text_label("SÉANCE", role="subheading"))
        bar.addWidget(help_badge("Rapport de fin de course : tours, relais, consommation, secteurs, virages "
                                 "et événements dans une page à ouvrir ou envoyer. Enregistré aussi "
                                 "automatiquement à l'arrêt de la réception."))
        bar.addStretch(1)
        self.report_status = StringVar("")
        bar.addWidget(bound_label(self.report_status, muted=True))
        self.report_button = QPushButton("Rapport de fin de course")
        self.report_button.setProperty("primary", True)
        if on_report is not None:
            self.report_button.clicked.connect(lambda: on_report())
        bar.addWidget(self.report_button)
        layout.addLayout(bar)
        top = QHBoxLayout()
        top.setSpacing(16)
        left, right = QVBoxLayout(), QVBoxLayout()
        left.addLayout(titled("ARRÊTS AU STAND",
                              "Arrêt reconnu quand le carburant remonte (ou que les pneus refroidissent nettement), "
                              "voiture immobile : GT7 ne signale pas l'entrée aux stands. Temps perdu : excès des "
                              "tours autour de l'arrêt sur la médiane des tours représentatifs, calculé deux tours "
                              "après (« … » en attente, « — » inconnu). « pneus changés ? » : déduit de la baisse "
                              "de température.", alone=True))
        self.stops = make_table(self.STOPS, stretch_from=1)
        left.addWidget(self.stops, 1)
        right.addLayout(titled("RELAIS", "Relais en vert : en cours. Sa durée s'arrête à la dernière mesure "
                                         "reçue si la voiture n'émet plus.", alone=True))
        self.stints = make_table(self.STINTS, stretch_from=1)
        right.addWidget(self.stints, 1)
        top.addLayout(left, 1)
        top.addLayout(right, 1)
        layout.addLayout(top, 2)
        head = QHBoxLayout()
        head.addLayout(titled("FIL DES ÉVÉNEMENTS",
            "Tête-à-queue : rotation de la voiture au-delà de 2,2 rad/s. Sortie de piste : plus de 20 m de "
            "la trajectoire de référence du circuit. Blocage et patinage : vitesse des roues comparée à "
            "celle de la voiture. Ces détections restent indicatives."))
        self.event_filter = StringVar("Tous les événements")
        head.addWidget(Combo(self.event_filter, tuple(EVENT_FILTERS), width=20,
                             on_select=lambda: self._refresh_events(force=True)))
        head.addStretch(1)
        self.file_status = StringVar("")
        head.addWidget(bound_label(self.file_status, muted=True))
        layout.addSpacing(4)
        layout.addLayout(head)
        self.feed = make_table(self.EVENTS, stretch_from=4)
        layout.addWidget(self.feed, 3)

    def new_session(self) -> None:
        self.events = []
        self.recorder.new_session()
        self._refresh_events(force=True)

    def add_events(self, events, names) -> None:
        if not events:
            return
        self._names = tuple(names)
        self.events.extend(events)
        del self.events[:-2000]
        if self.record:
            self.recorder.write(events, names)
        self._refresh_events(force=True)

    def _refresh_events(self, force=False) -> None:
        wanted = EVENT_FILTERS.get(self.event_filter.get())
        shown = [e for e in reversed(self.events) if wanted is None or e.kind in wanted][:MAX_EVENT_ROWS]
        signature = (len(self.events), self.event_filter.get(), self._names)
        if not force and signature == self._event_signature:
            return
        self._event_signature = signature
        self.feed.setRowCount(len(shown))
        names = self._names
        for row, e in enumerate(shown):
            name = names[e.car - 1] if 0 < e.car <= len(names) else ""
            fill_row(self.feed, row, (time.strftime("%H:%M:%S", time.localtime(e.wall)),
                                      f"{e.car:02d} · {name}", "—" if e.lap is None else e.lap,
                                      e.label, e.text),
                     color=EVENT_COLORS.get(e.kind), left=(1, 3, 4))
        if self.recorder.error:
            self.file_status.set("Fichier non enregistré · voir Diagnostic")
        elif self.recorder.path is not None:
            self.file_status.set(f"Enregistré : {self.recorder.path.name}")
        else:
            self.file_status.set("")

    def update_data(self, cars, names) -> None:
        signature = (tuple((len(s.pit_stops), tuple((p.lost_s, p.lost_settled) for p in s.pit_stops),
                            tuple((st.laps, st.end_lap, int(st.duration_s) // 5) for st in s.stints))
                           for s in cars), tuple(names))
        if signature == self._signature:
            return
        self._signature = signature
        self._names = tuple(names)
        stops = [(s.number, p) for s in cars for p in s.pit_stops]
        stops.sort(key=lambda item: item[1].wall, reverse=True)
        self.stops.setRowCount(len(stops))
        for row, (car, p) in enumerate(stops):
            fill_row(self.stops, row, (
                f"{car:02d}", names[car - 1], p.number, "—" if p.lap is None else p.lap,
                f"{p.duration_s:.1f} s",
                "—" if p.fuel_added_percent is None else f"+{p.fuel_added_percent:.0f} %",
                "changés ?" if p.tyres_changed else "—",
                ("—" if p.lost_settled else "…") if p.lost_s is None else f"{p.lost_s:.1f} s"), left=(1,))
        stints = [(s.number, st) for s in cars for st in s.stints]
        self.stints.setRowCount(len(stints))
        for row, (car, st) in enumerate(stints):
            laps = "—" if st.start_lap is None else (
                f"{st.start_lap} → {st.end_lap}" if st.end_lap is not None else f"{st.start_lap} →")
            fill_row(self.stints, row, (
                f"{car:02d}", names[car - 1], st.number, laps, st.laps, lap_text(st.best_ms),
                lap_text(st.average_ms),
                "—" if st.fuel_used_percent is None else f"{st.fuel_used_percent:.0f} %",
                duration_text(st.duration_s)), left=(1,), color=None if st.end_lap is not None else "#b9f6d6")
        self._refresh_events()


class CornersPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self._signature = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)
        head = QHBoxLayout()
        head.addLayout(titled("ANALYSE VIRAGE PAR VIRAGE",
            "Chaque case : dernier passage (meilleur de la séance). En vert, le meilleur pilote du virage. "
            "Entrée et sortie : vitesse en entrant et en sortant d'un rayon de 70 m autour du repère du virage. "
            "Freinage : distance au repère quand la pédale de frein dépasse 15 % ; plus petit = plus tard. "
            "Mesures à environ 10 par seconde, à comparer entre pilotes plutôt qu'en valeur absolue."))
        self.metric = StringVar("Vitesse mini (km/h)")
        head.addWidget(Combo(self.metric, tuple(CORNER_METRICS), width=32, on_select=self._metric_changed))
        head.addStretch(1)
        self.status = StringVar("Sélectionne un circuit dont les virages sont numérotés.")
        head.addWidget(bound_label(self.status, muted=True))
        layout.addLayout(head)
        columns = (("corner", "Virage", 80),) + tuple((str(n), f"Voiture {n}", 170) for n in range(1, 5)) + (
            ("gap", "Écart max", 110),)
        self.table = make_table(columns, stretch_from=1)
        layout.addWidget(self.table, 1)

    def _metric_changed(self):
        self._signature = None

    def update_data(self, fleet, names, *, corners_known=True) -> None:
        metric = CORNER_METRICS.get(self.metric.get(), "min")
        rows = fleet.corner_table(metric)
        signature = (metric, tuple((n, tuple(sorted(cells.items()))) for n, cells in rows), tuple(names),
                     corners_known)
        if signature == self._signature:
            return
        self._signature = signature
        self.table.setHorizontalHeaderLabels(["Virage"] + [f"{n:02d} · {name}" for n, name in enumerate(names, 1)]
                                             + ["Écart max"])
        if not corners_known:
            self.status.set("Sélectionne un circuit dont les virages sont numérotés.")
        elif not rows:
            self.status.set("En attente des premiers passages en virage.")
        else:
            self.status.set(f"{len(rows)} virages mesurés")
        unit = " m" if metric == "brake" else ""
        self.table.setRowCount(len(rows))
        for row, (n, cells) in enumerate(rows):
            values = [f"V{n}"]
            for car in range(1, 5):
                cell = cells.get(car)
                values.append("—" if cell is None else f"{cell[0]:.0f}{unit}  ({cell[1]:.0f})")
            lasts = [c[0] for c in cells.values()]
            values.append(f"{max(lasts) - min(lasts):.0f}{unit}" if len(lasts) > 1 else "—")
            fill_row(self.table, row, values, left=())
            if len(cells) > 1:
                best = (min if metric == "brake" else max)(cells, key=lambda car: cells[car][0])
                self.table.item(row, best).setForeground(QColor("#34d399"))
