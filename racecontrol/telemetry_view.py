"""Onglet « Télémétrie GT7 » : toutes les informations du jeu, voiture par voiture.

Les valeurs sont celles transmises par Gran Turismo 7, converties en unités
lisibles. Certaines voitures ou situations renvoient des valeurs constantes
(températures d'eau et d'huile notamment) : elles sont affichées telles quelles.
"""
from __future__ import annotations

from PySide6.QtWidgets import QVBoxLayout, QWidget

from .laps_view import fill_row, make_table
from .qtui import text_label

MUTED = "#8fa3b8"
WHEELS = ("AvG", "AvD", "ArG", "ArD")


def _num(value, decimals=0, suffix=""):
    if value is None:
        return "—"
    return f"{value:.{decimals}f}{suffix}"


def _wheels(values, scale=1.0, decimals=0, suffix=""):
    if not values:
        return "—"
    return "  ".join("—" if v is None else f"{v * scale:.{decimals}f}" for v in values) + suffix


def _yes(value):
    return "—" if value is None else ("OUI" if value else "non")


def _time_of_day(ms):
    if ms is None or ms < 0:
        return "—"
    minutes = int(ms // 60000) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _boost(d):
    if d.get("has_turbo") is False:
        return "sans turbo"
    value = d.get("boost")
    # GT7 transmet la pression absolue : 1,0 correspond à la pression atmosphérique.
    return "—" if value is None else f"{value - 1:+.2f} bar"


def _shift(d):
    low, high = d.get("rpm_alert_min"), d.get("rpm_alert_max")
    if low is None or high is None or high <= 0:
        return "—"
    return f"{low:.0f} – {high:.0f} tr/min"


def _clutch(d):
    pedal, engaged = d.get("clutch_pedal"), d.get("clutch_engagement")
    if pedal is None and engaged is None:
        return "—"
    return f"pédale {_num(None if pedal is None else pedal * 100, 0, ' %')} · engagé {_num(None if engaged is None else engaged * 100, 0, ' %')}"


def _ratios(values):
    if not values:
        return "—"
    shown = [f"{v:.2f}" for v in values if v not in (None, 0)]
    return " / ".join(shown) or "—"


# (section, libellé, fonction (instantané, détails GT7) -> texte)
ROWS = (
    ("MOTEUR", "Régime", lambda s, d: _num(d.get("rpm"), 0, " tr/min")),
    ("MOTEUR", "Témoin de passage", lambda s, d: _shift(d)),
    ("MOTEUR", "Rapport engagé / conseillé",
     lambda s, d: f"{'R' if s.current_gear == 0 else _num(s.current_gear)} / "
                  f"{'—' if not d.get('suggested_gear') or d.get('suggested_gear') >= 15 else _num(d.get('suggested_gear'))}"),
    ("MOTEUR", "Turbo", lambda s, d: _boost(d)),
    ("MOTEUR", "Pression d'huile", lambda s, d: _num(d.get("oil_pressure"), 2, " bar")),
    ("MOTEUR", "Température d'eau", lambda s, d: _num(d.get("water_temperature"), 0, " °C")),
    ("MOTEUR", "Température d'huile", lambda s, d: _num(d.get("oil_temperature"), 0, " °C")),
    ("MOTEUR", "Embrayage", lambda s, d: _clutch(d)),
    ("MOTEUR", "Régime boîte", lambda s, d: _num(d.get("gearbox_rpm"), 0, " tr/min")),
    ("PILOTAGE", "Accélérateur / frein",
     lambda s, d: f"{_num(s.throttle_percent, 0, ' %')} / {_num(s.brake_percent, 0, ' %')}"),
    ("PILOTAGE", "Vitesse / vitesse max calculée",
     lambda s, d: f"{_num(s.speed_kmh, 0)} / {_num(d.get('calculated_max_speed'), 0, ' km/h')}"),
    ("PILOTAGE", "TCS actif", lambda s, d: _yes(d.get("tcs_active"))),
    ("PILOTAGE", "ASM actif", lambda s, d: _yes(d.get("asm_active"))),
    ("PILOTAGE", "Rupteur", lambda s, d: _yes(d.get("rev_limiter"))),
    ("PILOTAGE", "Frein à main", lambda s, d: _yes(d.get("handbrake"))),
    ("PILOTAGE", "Phares", lambda s, d: "—" if d.get("lights") is None else
     ("pleins phares" if d.get("high_beam") else "codes" if d.get("low_beam") or d.get("lights") else "éteints")),
    ("PNEUS ET CHÂSSIS", f"Températures pneus ({' '.join(WHEELS)})",
     lambda s, d: _wheels(s.tyre_temperatures, 1, 0, " °C")),
    ("PNEUS ET CHÂSSIS", "Glissement des roues", lambda s, d: _wheels(d.get("wheel_slip"), 100, 0, " %")),
    ("PNEUS ET CHÂSSIS", "Hauteur des suspensions", lambda s, d: _wheels(d.get("suspension_heights"), 1000, 0, " mm")),
    ("PNEUS ET CHÂSSIS", "Hauteur de caisse", lambda s, d: _num(None if d.get("body_height") is None else d["body_height"] * 1000, 0, " mm")),
    ("PNEUS ET CHÂSSIS", "Rayon des pneus", lambda s, d: _wheels(d.get("tyre_radii"), 100, 1, " cm")),
    ("COURSE", "Tour", lambda s, d: f"{_num(s.lap)} / {'—' if s.total_laps is None else s.total_laps or 'libre'}"),
    ("COURSE", "Position / participants",
     lambda s, d: f"{_num(s.race_position)} / {_num(d.get('race_position_total'))}"),
    ("COURSE", "Heure dans la course", lambda s, d: _time_of_day(d.get("time_of_day_ms"))),
    ("COURSE", "Carburant", lambda s, d: _num(s.fuel_percent, 1, " %")),
    ("COURSE", "Altitude", lambda s, d: _num(d.get("position_y"), 1, " m")),
    ("VOITURE", "Identifiant GT7 de la voiture", lambda s, d: _num(d.get("car_id"))),
    ("VOITURE", "Rapports de boîte", lambda s, d: _ratios(d.get("gear_ratios"))),
    ("VOITURE", "Rapport de vitesse max", lambda s, d: _num(d.get("transmission_top_speed"), 3)),
)


class TelemetryPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)
        layout.addWidget(text_label("TÉLÉMÉTRIE GRAN TURISMO 7", role="subheading"))
        layout.addWidget(text_label("Toutes les informations envoyées par le jeu pour chaque voiture. "
                                    "Les postes pilotes doivent utiliser 0.11 ou ultérieure pour transmettre "
                                    "les données moteur et châssis. Certaines valeurs (températures d'eau et "
                                    "d'huile) peuvent rester constantes selon la voiture.", muted=True, wrap=True))
        columns = (("label", "Mesure", 330),) + tuple((str(n), f"Voiture {n}", 200) for n in range(1, 5))
        self.table = make_table(columns, stretch_from=1)
        self.table.setAlternatingRowColors(False)
        layout.addWidget(self.table, 1)
        self._rows = []   # Indice de ligne de chaque mesure.
        section = None
        row = 0
        for row_section, label, _ in ROWS:
            if row_section != section:
                section = row_section
                self.table.insertRow(row)
                fill_row(self.table, row, (section, "", "", "", ""), color="#7dd3fc", bold=True)
                row += 1
            self.table.insertRow(row)
            fill_row(self.table, row, (label, "—", "—", "—", "—"))
            self._rows.append(row)
            row += 1
        self._last = None

    def update_data(self, cars, names) -> None:
        self.table.setHorizontalHeaderLabels(["Mesure"] + [f"{n:02d} · {name}" for n, name in enumerate(names, 1)])
        rows = []
        for (_, label, render), row in zip(ROWS, self._rows):
            cells = []
            for car in cars:
                if not car.connected or car.activity_state in ("loading", "inactive"):
                    cells.append("hors ligne" if not car.connected else "—")
                    continue
                try:
                    cells.append(render(car, car.gt7))
                except (TypeError, ValueError, KeyError):
                    cells.append("—")
            rows.append((row, (label, *cells)))
        if rows == self._last:
            return
        self._last = rows
        for row, values in rows:
            fill_row(self.table, row, values)


def engine_line(snapshot) -> str:
    """Résumé moteur affiché sur la fiche : seulement ce que GT7 a transmis."""
    d = snapshot.gt7
    parts = []
    if d.get("water_temperature") is not None:
        parts.append(f"EAU {d['water_temperature']:.0f}°")
    if d.get("oil_temperature") is not None:
        oil = f"HUILE {d['oil_temperature']:.0f}°"
        if d.get("oil_pressure") is not None:
            oil += f" {d['oil_pressure']:.1f} bar"
        parts.append(oil)
    if d.get("has_turbo") and d.get("boost") is not None:
        parts.append(f"TURBO {d['boost'] - 1:+.1f}")
    aids = [name for key, name in (("tcs_active", "TCS"), ("asm_active", "ASM"),
                                   ("rev_limiter", "RUPTEUR"), ("handbrake", "FREIN À MAIN")) if d.get(key)]
    parts.extend(aids)
    return "  ·  ".join(parts)
