"""Interface pilote et mur des stands, sur le même moteur de télémétrie (Qt)."""
from __future__ import annotations

import ipaddress
import json
import math
import os
from pathlib import Path
import queue
import socket
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

from PySide6.QtCore import QByteArray, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMainWindow, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy,
                               QTabWidget, QVBoxLayout, QWidget)

from racecontrol import APP_NAME, __version__, demo as demo_data, diagnostic
from racecontrol.circuits import CircuitLibrary
from racecontrol.fuel_view import FuelPanel
from racecontrol.dashboard import (CAR_KEYS, Dashboard, FuelBar, Logo, RecentEventsPanel, RevBar,
                                   StandingsPanel, StatusPill, panel_button)
from racecontrol.fleet import FleetMonitor
from racecontrol.race_plan import RaceClock
from racecontrol.laps_view import LapsPanel, lap_text
from racecontrol.telemetry_view import TelemetryPanel, engine_line
from racecontrol.session_view import CORNER_METRICS, EVENT_COLORS, CornersPanel, SessionPanel
from racecontrol.report import build_report, save_report
from racecontrol.runtime import PilotSession
from racecontrol.notes import QUICK_MESSAGES, MAX_TEXT
from racecontrol import sectors as sector_data
from racecontrol import map_style
from racecontrol.qtui import (BG, COLORS, FG, MUTED, BooleanVar, Combo,
                              MapCanvas, StringVar, bound_check, bound_entry, bound_label,
                              ensure_app, font, help_badge, messagebox, text_label)
from racecontrol.transport import EngineerHub, check_invitation
from racecontrol.local_trial import LocalTrial
from racecontrol.track_matcher import TrackMatcher
from racecontrol.track_paths import TrackPaths
from racecontrol.update_ui import CHANNEL_LABELS, UpdatePanel, channel_key
from racecontrol.guide import GuideDialog
from racecontrol.relay_client import RelayEngineerSession, check_relay_invitation
from racecontrol.relay_trial import RelayLocalTrial
from racecontrol import remote as remote_access

FONT = "Segoe UI" if os.name == "nt" else "Helvetica"


def profile_dir() -> Path:
    override = os.environ.get("GT7RC_DATA_DIR")
    if override:
        return Path(override)
    base = Path(os.environ.get("APPDATA") or (Path.home() / ".config"))
    return base / "GT7-Race-Control-Ecurie-Test"


def number(value, decimals=0, suffix=""):
    try:
        value = float(value)
        return f"{value:.{decimals}f}{suffix}" if math.isfinite(value) else "—"
    except (TypeError, ValueError, OverflowError):
        return "—"


def lap_time(value):
    if value is None or value <= 0 or value == 0xFFFFFFFF:
        return "—:—.———"
    return f"{int(value) // 60000}:{(value % 60000) / 1000:06.3f}"


def clock_text(seconds):
    if seconds is None:
        return "—"
    seconds = int(max(0, seconds) + .999)
    hours, rest = divmod(seconds, 3600)
    return f"{hours}:{rest // 60:02d}:{rest % 60:02d}" if hours else f"{rest // 60}:{rest % 60:02d}"


def parse_clock(text):
    """« 42:13 », « 1:05:00 » ou « 45 » (minutes) → secondes."""
    parts = text.strip().split(":")
    try:
        values = [float(p) for p in parts]
    except ValueError:
        return None
    if not values or any(v < 0 or v != v for v in values) or len(values) > 3:
        return None
    if len(values) == 1:
        return values[0] * 60
    if any(v >= 60 for v in values[1:]):
        return None
    total = 0.0
    for value in values:
        total = total * 60 + value
    return total


def strategy_line(s):
    """Résumé carburant affiché en bas de fiche, du plus urgent au plus neutre."""
    plan = ""
    if s.stops_needed:
        plan = (f"ARRÊT AVANT FIN T{s.last_lap_before_stop} · " if s.last_lap_before_stop else "") + \
               f"AJOUTER {s.fuel_to_add_percent:.0f} %" + (f" · {s.stops_needed} ARRÊTS" if s.stops_needed > 1 else "")
    elif s.stops_needed == 0 and s.measured_laps >= 2:
        plan = f"CARBURANT OK JUSQU'À L'ARRIVÉE · {s.laps_needed:.1f} T"
    if s.alerts:
        return " · ".join(s.alerts) + (" · " + plan if plan and s.stops_needed else "")
    return plan or s.strategy_status


def tyre_color(value):
    if value is None:
        return "#64748b"
    if value < 60:
        return "#3498db"
    if value < 80:
        return "#34d399"
    if value < 100:
        return "#fbbf24"
    return "#fb7185"


def local_address():
    try:
        addresses = socket.gethostbyname_ex(socket.gethostname())[2]
        return next((a for a in addresses if not a.startswith("127.")), "127.0.0.1")
    except OSError:
        return "127.0.0.1"


class PedalBars(QWidget):
    """Accélérateur et frein, en barres arrondies."""

    def __init__(self):
        super().__init__()
        self.values = (None, None)
        self.setFixedHeight(30)

    def set_values(self, throttle, brake):
        values = (throttle, brake)
        if values != self.values:
            self.values = values
            self.update()

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(font(7.5, True))
        width = max(40, self.width() - 40)
        for (y, label, color), value in zip(((3, "ACC", "#34d399"), (17, "FRE", "#fb7185")), self.values):
            painter.setPen(QColor(MUTED))
            painter.drawText(QRectF(0, y - 2, 34, 12), int(Qt.AlignmentFlag.AlignVCenter), label)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#22354a"))
            painter.drawRoundedRect(QRectF(36, y, width, 8), 4, 4)
            if value is not None:
                fraction = max(0, min(100, value)) / 100
                if fraction > 0:
                    painter.setBrush(QColor(color))
                    painter.drawRoundedRect(QRectF(36, y, max(8, width * fraction), 8), 4, 4)
        painter.end()


class TyreMap(QWidget):
    """Silhouette de la voiture et températures des quatre pneus."""

    def __init__(self):
        super().__init__()
        self.values = (None,) * 4
        self.setFixedSize(116, 62)

    def set_values(self, values):
        values = tuple(values or (None,) * 4)
        if values != self.values:
            self.values = values
            self.update()

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#52687d"), 2))
        painter.setBrush(QColor("#1b2a3c"))
        painter.drawRoundedRect(QRectF(44, 6, 28, 50), 8, 8)
        painter.setFont(font(7.5, True))
        for value, (x, y) in zip(self.values, ((22, 14), (94, 14), (22, 48), (94, 48))):
            rect = QRectF(x - 17, y - 9, 34, 18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tyre_color(value)))
            painter.drawRoundedRect(rect, 5, 5)
            painter.setPen(QColor(BG))
            painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), number(value))
        painter.end()


class CarCard(QFrame):
    """Fiche d'une voiture. Le nom et l'état vont dans la barre de titre du panneau."""

    def __init__(self, car, parent=None):
        super().__init__(parent)
        self.car = car
        self.values = {}
        self.setObjectName("card")
        self.setMinimumWidth(280)
        # Plus bas que son contenu : la fiche retire alors le secondaire (voir _fit).
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        color = COLORS[car - 1]
        self.setStyleSheet(f"QFrame#card {{ border-left: 3px solid {color}; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(4)
        # Placés dans la barre de titre du panneau par le tableau de bord.
        self.name = QLabel(f"Pilote {car}")
        self.name.setObjectName("dockTitleText")
        self.status = QLabel("EN ATTENTE")
        self.status.setFont(font(8, True))
        self._status_color = None
        self._set_status_color(MUTED)
        # Dernier message envoyé à cette voiture et son état de remise.
        self.note = QLabel("")
        self.note.setObjectName("cardNote")
        self.note.setWordWrap(True)
        self.note.setFont(font(9, True))
        self.note.hide()
        self._note_state = None
        layout.addWidget(self.note)
        line = QHBoxLayout()
        line.setSpacing(6)
        self.speed = QLabel("—")
        self.speed.setObjectName("speed")
        self.speed.setFont(font(30, True))
        line.addWidget(self.speed, 0, Qt.AlignmentFlag.AlignBottom)
        unit = text_label("km/h", muted=True)
        line.addWidget(unit, 0, Qt.AlignmentFlag.AlignBottom)
        line.addStretch(1)
        race_info = QVBoxLayout()
        race_info.setSpacing(0)
        self.position = QLabel("P—")
        self.position.setObjectName("position")
        self.position.setFont(font(15, True))
        self.position.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.race = QLabel("TOUR —  ·  P—")
        self.race.setProperty("muted", True)
        self.race.setFont(font(8.5, True))
        self.race.setAlignment(Qt.AlignmentFlag.AlignRight)
        race_info.addWidget(self.position)
        race_info.addWidget(self.race)
        line.addLayout(race_info)
        line.addSpacing(6)
        self.gear = QLabel("—")
        self.gear.setObjectName("gear")
        self.gear.setAccessibleName("Rapport engagé")
        self.gear.setFont(font(20, True))
        self.gear.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.gear.setFixedSize(46, 46)
        line.addWidget(self.gear, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(line)
        self.revs = RevBar()
        layout.addWidget(self.revs)
        self.pedals = PedalBars()
        layout.addWidget(self.pedals)
        details = QHBoxLayout()
        details.setSpacing(10)
        metrics = QGridLayout()
        metrics.setVerticalSpacing(1)
        metrics.setHorizontalSpacing(8)
        for row, (key, title) in enumerate((("fuel", "Carburant"), ("consumption", "Conso / tour"),
                                            ("range", "Autonomie"))):
            metrics.addWidget(text_label(title, muted=True), row * 2 if row else 0, 0)
            value = QLabel("—")
            value.setFont(font(10.5, True))
            value.setAlignment(Qt.AlignmentFlag.AlignRight)
            metrics.addWidget(value, row * 2 if row else 0, 1)
            self.values[key] = value
            if row == 0:
                self.fuel_bar = FuelBar()
                metrics.addWidget(self.fuel_bar, 1, 0, 1, 2)
        details.addLayout(metrics, 1)
        self.tyres = TyreMap()
        details.addWidget(self.tyres, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(details)
        self.engine = QLabel("")
        self.engine.setStyleSheet("color: #a5b4c8;")
        self.engine.setFont(font(8.5))
        layout.addWidget(self.engine)
        self.times = QLabel("DERNIER —  ·  MEILLEUR —")
        self.times.setProperty("muted", True)
        self.times.setWordWrap(True)
        self.times.setFont(font(9))
        layout.addWidget(self.times)
        self.alert = QLabel("En attente de télémétrie")
        self.alert.setObjectName("alert")
        self.alert.setWordWrap(True)
        self.alert.setFont(font(9))
        self._alert_color = None
        self._set_alert_color(MUTED)
        layout.addWidget(self.alert)
        layout.addStretch(1)
        # Lignes retirées dans l'ordre quand le panneau est trop bas pour tout montrer.
        self._optional = (self.engine, self.pedals, self.revs)
        self._dropped = set()
        self._shape = None

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        """Garde visibles l'essentiel (temps, alerte) en retirant d'abord le secondaire."""
        layout = self.layout()
        for widget in self._dropped:
            widget.show()
        self._dropped = set()

        def needed():
            layout.invalidate()
            if layout.hasHeightForWidth():
                return layout.totalHeightForWidth(self.width())
            return layout.totalSizeHint().height()

        for widget in self._optional:
            if needed() <= self.height():
                break
            widget.hide()
            self._dropped.add(widget)

    NOTE_COLORS = {"reçu ✓": "#34d399", "non reçu ✗": "#f43f5e"}

    def set_note(self, text, wall, state):
        """Message envoyé à la voiture : texte, heure d'envoi et état (envoi…, reçu ✓…)."""
        value = (text, int(wall), state)
        if value == self._note_state:
            return
        self._note_state = value
        color = self.NOTE_COLORS.get(state, "#fbbf24")
        sent = time.strftime("%H:%M", time.localtime(wall))
        self.note.setText(f"✉  « {text} »  ·  {sent}  ·  {state.upper()}")
        self.note.setToolTip(f"Message envoyé à {sent} : {text}")
        self.note.setStyleSheet(f"QLabel#cardNote {{ color: {color}; border: 1px solid {color}; "
                                f"background: rgba(0, 0, 0, 0.22); border-radius: 7px; padding: 3px 8px; }}")
        if self.note.isHidden():
            self.note.show()

    def _set_status_color(self, color):
        if color != self._status_color:
            self._status_color = color
            self.status.setStyleSheet(f"color: {color}; border: 1px solid {color}; border-radius: 9px; "
                                      "padding: 1px 8px; background: rgba(0, 0, 0, 0.18);")

    def _set_alert_color(self, color):
        if color != self._alert_color:
            self._alert_color = color
            self.alert.setStyleSheet(f"color: {color};" + (
                " background: rgba(251, 191, 36, 0.10); border-radius: 6px; padding: 3px 6px;"
                if color != MUTED else ""))

    @staticmethod
    def _set(label, text):
        if label.text() != text:
            label.setText(text)

    def update_data(self, snapshot, name):
        s = snapshot
        self._set(self.name, name[:22])
        activity = getattr(s, "activity_state", "unknown")
        live_state = {"paused": "EN PAUSE", "loading": "CHARGEMENT", "inactive": "HORS PISTE"}.get(activity, "EN DIRECT")
        status = live_state if s.connected else ("SIGNAL PERDU" if s.has_data else "EN ATTENTE")
        color = ("#34d399" if activity in ("driving", "unknown") else "#fbbf24") if s.connected else ("#fb7185" if s.has_data else MUTED)
        self._set(self.status, status)
        self._set_status_color(color)
        self._set(self.speed, number(s.speed_kmh))
        gear = "R" if s.current_gear == 0 else number(s.current_gear)
        self._set(self.gear, gear)
        total = number(s.total_laps)
        if s.total_laps == 0:
            total = "DURÉE" if s.race_remaining_s is not None else "LIBRE"
        gap = ""
        if s.connected and s.gap_laps:
            gap = f"  ·  +{s.gap_laps} T"
        elif s.connected and s.gap_laps == 0 and s.gap_s is not None and s.gap_s >= 0.05:
            gap = f"  ·  +{s.gap_s:.1f} s"
        self._set(self.race, f"TOUR {number(s.lap)} / {total}{gap}")
        self._set(self.position, f"P{number(s.race_position)}")
        self._set(self.values["fuel"], number(s.fuel_percent, 1, " %"))
        self._set(self.values["consumption"], number(s.consumption_percent_per_lap, 2, " %"))
        self._set(self.values["range"], number(s.remaining_laps, 1, " tours"))
        # Espaces insécables : un libellé reste collé à son temps au retour à la ligne.
        times = f"DERNIER\u00a0{lap_time(s.last_lap_ms)}  ·  MEILLEUR\u00a0{lap_time(s.best_lap_ms)}"
        if s.connected and s.average_lap_ms:
            times += f"  ·  MOY\u00a0{lap_text(s.average_lap_ms)}"
        self._set(self.times, times)
        alert = strategy_line(s)
        self._set(self.engine, engine_line(s) if s.connected else "")
        if s.connected and activity in ("loading", "inactive"):
            alert = "Chargement en cours" if activity == "loading" else "En attente du retour sur la piste"
        self._set(self.alert, alert)
        self._set_alert_color("#fbbf24" if s.alerts else MUTED)
        self.pedals.set_values(s.throttle_percent, s.brake_percent)
        self.tyres.set_values(s.tyre_temperatures)
        live = s.connected
        self.revs.set_values(s.rpm if live else None, s.gt7.get("rpm_alert_min") if live else None,
                             s.gt7.get("rpm_alert_max") if live else None)
        self.fuel_bar.set_values(s.fuel_percent, s.fuel_needed_percent if live else None)
        # Un texte qui passe sur deux lignes change la hauteur utile : on refait la place.
        shape = (alert, len(times), bool(self.engine.text()), self.note.isHidden(), self.note.text())
        if shape != self._shape:
            self._shape = shape
            self._fit()


UPDATE_COUNTDOWN_S = 20
# Distance maximale entre une voiture et un repère pour l'associer à ce virage.
CORNER_RADIUS_M = 90.0
RACE_FORMATS = ("Au nombre de tours", "Durée fixe")


class MainWindow(QMainWindow):
    """Fenêtre principale : la fermeture passe par l'application (sauvegarde, arrêts)."""

    def __init__(self):
        super().__init__()
        self.app = None
        self.allow_close = False

    def closeEvent(self, event):  # noqa: N802
        if self.allow_close or self.app is None:
            event.accept()
            return
        event.ignore()
        self.app.close()


def row_widget(*, margins=(0, 0, 0, 0), section=None, block_start=False):
    """Rangée de réglages ; ``section`` : étiquette de bloc à gauche ("" pour aligner sans titre)."""
    widget = QWidget()
    layout = QHBoxLayout(widget)
    layout.setContentsMargins(*margins)
    layout.setSpacing(8)
    if block_start:
        widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        widget.setProperty("blockStart", True)
        layout.setContentsMargins(margins[0], margins[1] + 6, margins[2], margins[3])
    if section is not None:
        tag = QLabel(section)
        tag.setObjectName("sectionTag")
        tag.setFixedWidth(SECTION_TAG_WIDTH)
        layout.addWidget(tag)
    return widget, layout


SECTION_TAG_WIDTH = 92

GOOD, WAIT, BAD = "#34d399", "#fbbf24", "#f87171"
PS5_SEARCH_S = 6.0   # Délai sans paquet avant d'annoncer « PS5 introuvable ».


def pilot_state(running, seconds_running, has_data, connected, link_text, invitation):
    """État du poste pilote en quelques mots et une couleur : le problème le plus en amont d'abord."""
    if not running:
        return "HORS LIGNE", MUTED
    if not has_data:
        return ("RECHERCHE DE LA PS5…", WAIT) if seconds_running < PS5_SEARCH_S else ("PS5 INTROUVABLE", BAD)
    if not connected:
        return "RECONNEXION PS5…", WAIT
    if not invitation:
        return "PS5 OK · ESSAI LOCAL", GOOD
    link = link_text or ""
    if link.startswith(("Invitation refusée", "Invitation relais refusée", "Certificat ingénieur")):
        return "INVITATION REFUSÉE", BAD
    if link.startswith(("Ingénieur injoignable", "Relais injoignable")):
        return "INGÉNIEUR INJOIGNABLE", BAD
    if link.startswith("Emplacement relais indisponible"):
        return "RELAIS : NOUVELLE TENTATIVE…", WAIT
    if link.startswith("Ingénieur en version antérieure"):
        return "TRANSMIS · INGÉNIEUR À METTRE À JOUR", WAIT
    if link.startswith(("Télémétrie transmise", "Télémétrie chiffrée transmise", "Transmission via relais")):
        return "TRANSMIS À L'INGÉNIEUR", GOOD
    return "CONNEXION À L'INGÉNIEUR…", WAIT


def engineer_state(hub_open, relay, relay_text, connected, demo):
    """État de la réception côté ingénieur."""
    if demo:
        return "DÉMONSTRATION", MUTED
    if not hub_open:
        return "RÉCEPTION FERMÉE", MUTED
    text = relay_text or ""
    if relay and text.startswith(("Accès ingénieur refusé", "Impossible de préparer", "Le profil privé")):
        return "ACCÈS RELAIS REFUSÉ", BAD
    if relay and text.startswith(("Relais déconnecté", "Relais injoignable", "Salle relais indisponible")):
        return "RELAIS : RECONNEXION…", BAD
    if not connected:
        return "EN ATTENTE DES PILOTES", WAIT
    return ("RELAIS CONNECTÉ" if relay else "RÉCEPTION OUVERTE"), GOOD
AUTO_COLLAPSE_HEIGHT = 900   # Hauteur de fenêtre en dessous de laquelle les réglages se replient.


def button(text, command, *, primary=False):
    widget = QPushButton(text)
    widget.clicked.connect(lambda _=False: command())
    if primary:
        widget.setProperty("primary", True)
    return widget


class RaceControlApp:
    def __init__(self, root=None, *, demo=False, auto_updates=None):
        ensure_app()
        self.root = root if root is not None else MainWindow()
        if isinstance(self.root, MainWindow):
            self.root.app = self
        self.data_dir = profile_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.config_file = self.data_dir / "settings.json"
        # Premier lancement : aucune préférence encore enregistrée → guide de démarrage.
        self.first_run = not self.config_file.exists()
        self.guide = None
        try:
            config = json.loads(self.config_file.read_text(encoding="utf-8"))
            self.settings = config if isinstance(config, dict) else {}
        except (OSError, ValueError):
            self.settings = {}
        self.race_clock = RaceClock()
        self.sector_library = sector_data.load_library()
        self.sector_layout = None
        self.fleet = self._new_fleet()
        self.library = CircuitLibrary(cache_dir=self.data_dir / "circuits")
        if self.library.erreur_catalogue:
            raise RuntimeError(self.library.erreur_catalogue)
        self.track_paths = TrackPaths(index_path=self.library.index_path)
        self.hub = None
        self.pilot = None
        self.local_trial = None
        self.sent_notes = []
        self.car_notes = {}
        self.relay_engineer = None
        self._bulk_cancel = threading.Event()
        self.matcher = None
        self._match_car = None
        self.demo = False
        self.demo_start = 0.
        self.closed = False
        self._closing = False
        self._retired_pilots = []
        self.updates = None
        self.busy = False
        self.catalog_busy = False
        self.events = queue.Queue(maxsize=200)
        self.actions = queue.SimpleQueue()
        self.points = []
        self.centerline = ()
        self.reference_line = ()
        self.corners = ()
        self.corner_info = "Sélectionne un circuit pour afficher ses virages."
        self.transform = None
        self.layout_key = None
        self.legacy_windows = []
        self._drawn_cars = {}
        self._sector_marks = {}
        self.calibration_window = None
        self._auto_updates_supported = auto_updates
        self._update_deadline = None
        self._update_deferred = False
        self._install_on_exit = False
        root = self.root
        root.setWindowTitle(f"{APP_NAME} · {__version__}")
        root.resize(1440, 960)
        root.setMinimumSize(1120, 800)
        self._restore_window_geometry(self.settings.get("window"))
        self.names = [StringVar(str(self.settings.get(f"driver_{i}", f"Pilote {i}"))) for i in range(1, 5)]
        self.circuit = StringVar(self.settings.get("circuit", ""))
        self.host = StringVar(self.settings.get("host", local_address()))
        self.port = StringVar(str(self.settings.get("port", 8765)))
        mode = self.settings.get("connection_mode", "Connexion directe")
        if mode not in ("Connexion directe", "Relais hébergé"):
            mode = "Connexion directe"
        self.connection_mode = StringVar(mode)
        self._previous_mode = mode
        self.relay_url = StringVar(str(self.settings.get("relay_url", "")))
        self.relay_access = StringVar(str(self.settings.get("relay_access", "")))
        self.trial_transport = StringVar("Direct")
        self.slot = StringVar("1")
        self.ps5_ip = StringVar(self.settings.get("ps5_ip", ""))
        self.invitation = StringVar(self.settings.get("invitation", ""))
        local_car = str(self.settings.get("local_car", 1))
        self.local_car = StringVar(local_car if local_car in ("1", "2", "3", "4") else "1")
        self.record = BooleanVar(True)
        rotation = str(self.settings.get("rotation", "0"))
        self.rotation = StringVar(rotation if rotation in ("0", "90", "180", "270") else "0")
        mirror = self.settings.get("mirror_horizontal", True)
        self.mirror_horizontal = BooleanVar(mirror if type(mirror) is bool else True)
        show_corners = self.settings.get("show_corners", True)
        self.show_corners = BooleanVar(show_corners if type(show_corners) is bool else True)
        race_format = self.settings.get("race_format", "Au nombre de tours")
        self.race_format = StringVar(race_format if race_format in RACE_FORMATS else RACE_FORMATS[0])
        duration = self.settings.get("race_duration", "60")
        self.race_duration = StringVar(str(duration)[:8])
        self.race_resync = StringVar("")
        self.race_status = StringVar("Courses au nombre de tours : le total vient de GT7.")
        self.race_clock_text = StringVar("")
        auto_updates_setting = self.settings.get("auto_updates", True)
        self.auto_updates = BooleanVar(auto_updates_setting if type(auto_updates_setting) is bool else True)
        channel = self.settings.get("update_channel", "test")
        self.update_channel = StringVar(CHANNEL_LABELS.get(channel if isinstance(channel, str) else "", "Test"))
        self.hub_status = StringVar("Réception fermée")
        self.pilot_status = StringVar("Prêt à connecter ta PS5")
        self.link_status = StringVar("Transmission ingénieur inactive")
        self.circuit_status = StringVar("Sélectionne le circuit de la séance")
        self.map_info = StringVar(self.corner_info)
        self.recognition = BooleanVar(False)
        self.recognition_status = StringVar("Reconnaissance parmi les cartes disponibles")
        self.suggested = StringVar("")
        self.connection_status = StringVar("Invitation non vérifiée")
        self.trial_status = StringVar("Un seul PC suffit pour vérifier la chaîne avec ta PS5.")
        self.summary = StringVar("0 / 4 voitures connectées")
        self._build()
        if self.track_paths.error:
            self.log("Cartes embarquées indisponibles : " + self.track_paths.error)
        if self.circuit.get() in self.library.entrees:
            self.select_circuit()
        if demo:
            self.toggle_demo()
        self.updates.start_auto()
        self._timer = QTimer(self.root)
        self._timer.timeout.connect(self.tick)
        self._timer.start(100)

    # --- Construction de l'interface -------------------------------------
    def _build(self):
        central = QWidget()
        central.setObjectName("page")
        self.root.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(18, 12, 18, 8)
        outer.setSpacing(8)
        top = QHBoxLayout()
        top.addWidget(Logo(40))
        top.addSpacing(6)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        title = QLabel("RACE CONTROL ÉCURIE")
        title.setObjectName("appTitle")
        titles.addWidget(title)
        subtitle = QLabel("MUR DES STANDS · GRAN TURISMO 7")
        subtitle.setObjectName("appSubtitle")
        titles.addWidget(subtitle)
        top.addLayout(titles)
        top.addSpacing(10)
        version = QLabel("")
        version.setObjectName("version")
        self.version_label = version
        self.update_channel.watch(lambda _: self._show_version())
        self._show_version()
        top.addWidget(version, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addStretch(1)
        self.link_pill = StatusPill("RÉCEPTION FERMÉE")
        self.link_pill.setToolTip("État de la réception des pilotes")
        top.addWidget(self.link_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        self.cars_pill = StatusPill("0 / 4 EN DIRECT")
        top.addWidget(self.cars_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addSpacing(6)
        top.addWidget(button("Guide", self.show_guide))
        top.addWidget(button("Mises à jour", self.open_updates))
        top.addWidget(button("Démonstration", self.toggle_demo))
        outer.addLayout(top)
        self.banner = QLabel("")
        self.banner.setObjectName("banner")
        self.banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.banner.hide()
        outer.addWidget(self.banner)
        self.update_bar = QFrame()
        self.update_bar.setObjectName("updateBar")
        bar = QHBoxLayout(self.update_bar)
        bar.setContentsMargins(12, 6, 12, 6)
        self.update_message = QLabel("")
        self.update_message.setObjectName("updateMessage")
        bar.addWidget(self.update_message, 1)
        self.update_now_button = button("Installer maintenant", self.install_update_now, primary=True)
        bar.addWidget(self.update_now_button)
        self.update_later_button = button("À la fermeture", self.defer_update)
        bar.addWidget(self.update_later_button)
        self.update_bar.hide()
        outer.addWidget(self.update_bar)
        self.pilot_note = QFrame()
        self.pilot_note.setObjectName("pilotNote")
        note_row = QHBoxLayout(self.pilot_note)
        note_row.setContentsMargins(16, 8, 12, 8)
        self.pilot_note_time = QLabel("")
        self.pilot_note_time.setObjectName("pilotNoteTime")
        note_row.addWidget(self.pilot_note_time)
        note_row.addSpacing(12)
        self.pilot_note_text = QLabel("")
        self.pilot_note_text.setObjectName("pilotNoteText")
        self.pilot_note_text.setWordWrap(True)
        note_row.addWidget(self.pilot_note_text, 1)
        note_row.addWidget(button("OK", self.dismiss_pilot_note, primary=True))
        self.pilot_note.hide()
        outer.addWidget(self.pilot_note)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        outer.addWidget(self.tabs, 1)
        engineer, pilot, settings, journal = (QWidget() for _ in range(4))
        for page in (engineer, pilot, settings, journal):
            page.setObjectName("page")
        self.engineer_tab = engineer
        self.pilot_tab = pilot
        self.laps_panel = LapsPanel(sessions_dir=self.data_dir / "sessions", log=self.log,
                                    on_calibrate=self.open_sector_calibration)
        self.sector_info = self.laps_panel.sector_info
        self.telemetry_panel = TelemetryPanel()
        self.session_panel = SessionPanel(sessions_dir=self.data_dir / "sessions", log=self.log,
                                          on_report=self.export_report)
        self.corners_panel = CornersPanel()
        self._event_log = None
        self.event_count = 0
        self._engineer_controls(engineer)
        self._pilot_controls(pilot)
        self._settings_controls(settings)
        journal_layout = QVBoxLayout(journal)
        journal_layout.setContentsMargins(14, 14, 14, 14)
        bar = QHBoxLayout()
        bar.addWidget(text_label("JOURNAL", role="subheading"))
        bar.addWidget(help_badge("Pour demander de l'aide : « Exporter un diagnostic » crée une archive sur ce PC "
                                 "(journal, version, système, réglages). Invitations, clés, codes d'accès et "
                                 "adresses de connexion en sont retirés. Envoie-la à qui tu veux."))
        bar.addStretch(1)
        self.diagnostic_status = text_label("", muted=True)
        bar.addWidget(self.diagnostic_status)
        bar.addWidget(button("Exporter un diagnostic", self.export_diagnostic, primary=True))
        journal_layout.addLayout(bar)
        self.journal = QPlainTextEdit()
        self.journal.setReadOnly(True)
        self.journal.setMaximumBlockCount(350)
        journal_layout.addWidget(self.journal)
        for page, title in ((engineer, "Poste ingénieur"), (self.laps_panel, "Tours"),
                            (self.session_panel, "Séance"), (self.corners_panel, "Virages"),
                            (self.telemetry_panel, "Télémétrie"),
                            (self._scrolled(pilot), "Poste pilote"), (self._scrolled(settings), "Équipe"),
                            (journal, "Diagnostic")):
            self.tabs.addTab(page, title)
        self.updates = UpdatePanel(data_dir=self.data_dir,
                                   can_install=self.update_install_blocker,
                                   on_installed=self.close, log=self.log,
                                   auto_enabled=self.auto_updates,
                                   auto_supported=self._auto_updates_supported,
                                   channel=self.update_channel)
        self.updates.on_channel_changed = self._channel_changed
        self.tabs.addTab(self.updates, "Mises à jour")
        footer = QHBoxLayout()
        footer.addWidget(bound_label(self.summary, muted=True))
        footer.addSpacing(18)
        self.note_status = text_label("", muted=True)
        footer.addWidget(self.note_status)
        footer.addStretch(1)
        footer.addWidget(text_label("Pneus : couleurs indicatives · Stratégie : estimation", muted=True))
        self.footer = footer
        outer.addLayout(footer)

    @staticmethod
    def _scrolled(page):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(page)
        return area

    def _engineer_controls(self, parent):
        layout = QVBoxLayout(parent)
        layout.setContentsMargins(4, 6, 4, 2)
        layout.setSpacing(6)
        panel = QFrame()
        panel.setObjectName("controls")
        self.controls_panel = panel
        rows = QVBoxLayout(panel)
        rows.setContentsMargins(14, 8, 14, 8)
        rows.setSpacing(4)
        layout.addWidget(panel)
        self.mode_controls, row = row_widget(section="CONNEXION")
        self.mode_combo = Combo(self.connection_mode, ("Connexion directe", "Relais hébergé"), width=21,
                                on_select=self.change_connection_mode)
        row.addWidget(self.mode_combo)
        row.addStretch(1)
        self.controls_collapsed = False
        self.collapse_button = button("Réduire les réglages ▲", self.toggle_engineer_controls)
        row.addWidget(self.collapse_button)
        rows.addWidget(self.mode_controls)
        self.direct_controls, row = row_widget(section="")
        row.addWidget(text_label("Adresse joignable par les pilotes"))
        row.addWidget(bound_entry(self.host, width=22))
        row.addWidget(text_label("Port"))
        row.addWidget(bound_entry(self.port, width=6))
        self.remote_button = button("Pilotes à distance…", self.show_remote_help)
        self.remote_button.setToolTip("Pilotes chez eux, sans ouvrir de port : réseau privé gratuit Tailscale")
        row.addWidget(self.remote_button)
        self.hub_button = button("Ouvrir la réception", self.toggle_hub, primary=True)
        row.addWidget(self.hub_button)
        row.addWidget(bound_label(self.hub_status), 1)
        rows.addWidget(self.direct_controls)
        self.relay_controls, row = row_widget(section="")
        row.addWidget(text_label("Adresse du relais"))
        row.addWidget(bound_entry(self.relay_url, width=36))
        row.addWidget(text_label("Code d'accès ingénieur"))
        row.addWidget(bound_entry(self.relay_access, width=20, password=True))
        self.relay_button = button("Connecter le relais", self.toggle_hub, primary=True)
        row.addWidget(self.relay_button)
        row.addStretch(1)
        rows.addWidget(self.relay_controls)
        self.invite_controls, row = row_widget(section="")
        row.addWidget(text_label("Invitation pour la voiture"))
        row.addWidget(Combo(self.slot, ("1", "2", "3", "4"), width=3))
        row.addWidget(button("Copier l'invitation", self.copy_invitation))
        row.addWidget(button("Renouveler l'accès", self.rotate_invitation))
        self.network_hint = text_label("", muted=True)
        row.addWidget(self.network_hint, 1)
        rows.addWidget(self.invite_controls)
        self.change_connection_mode(initial=True)
        self.circuit_controls, row = row_widget(section="CIRCUIT", block_start=True)
        self.circuit_combo = Combo(self.circuit, self.library.noms, width=38, on_select=self.select_circuit)
        row.addWidget(self.circuit_combo)
        self.download_circuit_button = button("Tracé détaillé", self.download_circuit)
        self.download_circuit_button.setEnabled(False)
        row.addWidget(self.download_circuit_button)
        count = sum(self.library.est_disponible(n) for n in self.library.noms)
        row.addWidget(button(f"Tracés détaillés ({count})", self.download_all_circuits))
        row.addWidget(bound_label(self.circuit_status, muted=True), 1)
        rows.addWidget(self.circuit_controls)
        self.recognition_controls, row = row_widget(section="")
        row.addWidget(bound_check("Reconnaître le circuit", self.recognition, self.toggle_matching))
        self.suggestion_combo = Combo(self.suggested, (), width=28)
        row.addWidget(self.suggestion_combo)
        row.addWidget(button("Appliquer", self.apply_suggestion))
        row.addWidget(bound_label(self.recognition_status, muted=True), 1)
        rows.addWidget(self.recognition_controls)
        self.race_controls, row = row_widget(section="COURSE", block_start=True)
        row.addWidget(Combo(self.race_format, RACE_FORMATS, width=18, on_select=self.race_format_changed))
        row.addWidget(text_label("Durée (min)"))
        self.duration_entry = bound_entry(self.race_duration, width=5)
        row.addWidget(self.duration_entry)
        self.clock_button = button("Démarrer le chrono", self.toggle_race_clock)
        row.addWidget(self.clock_button)
        row.addSpacing(10)
        row.addWidget(text_label("Recaler sur"))
        row.addWidget(bound_entry(self.race_resync, width=7))
        row.addWidget(button("Recaler", self.resync_race_clock))
        row.addWidget(bound_label(self.race_status, muted=True), 1)
        rows.addWidget(self.race_controls)
        self.race_format_changed(initial=True)
        if self.settings.get("controls_collapsed") is True:
            self.toggle_engineer_controls()
        self._note_controls()
        self._dashboard(layout)

    def _note_controls(self):
        """Messages courts vers les pilotes : un panneau du tableau de bord."""
        self.note_bar, row = row_widget(margins=(6, 0, 4, 0))
        row.addWidget(text_label("À", muted=True))
        self.note_target = StringVar("Toutes les voitures")
        self.note_target_combo = Combo(self.note_target, self._note_targets(), width=20)
        row.addWidget(self.note_target_combo)
        for name in self.names:
            name.watch(lambda _: self._refresh_note_targets())
        for label, text in QUICK_MESSAGES:
            widget = button(label, lambda _=False, t=text: self.send_note(t))
            widget.setProperty("quick", True)
            widget.setToolTip(f"Envoyer « {text} »")
            row.addWidget(widget)
        self.note_entry = QLineEdit()
        self.note_entry.setMaxLength(MAX_TEXT)
        self.note_entry.setPlaceholderText("Message libre")
        self.note_entry.setMinimumWidth(120)
        self.note_entry.returnPressed.connect(lambda: self.send_note())
        row.addWidget(self.note_entry, 1)
        row.addWidget(button("Envoyer", lambda: self.send_note(), primary=True))

    def _note_targets(self):
        return ("Toutes les voitures",) + tuple(
            f"Voiture {n} · {self.names[n - 1].get()}" for n in range(1, 5))

    def _refresh_note_targets(self):
        targets = self._note_targets()
        car = self._note_target_car()
        self.note_target.set(targets[car or 0])
        self.note_target_combo.set_values(targets)

    def _note_target_car(self):
        target = self.note_target.get()
        return int(target.split()[1]) if target.startswith("Voiture") else None

    def note_sender(self):
        """Poste qui remet les messages : réception directe, relais, ou essai local."""
        if self.local_trial is not None:
            return getattr(self.local_trial, "engineer", None) or self.local_trial.hub
        return self.relay_engineer or self.hub

    def send_note(self, text=None):
        sender = self.note_sender()
        if sender is None:
            self.note_status.setText("Ouvre la réception ou le relais pour envoyer un message.")
            return
        text = self.note_entry.text() if text is None else text
        target = self.note_target.get()
        car = self._note_target_car()
        cars = [car] if car else list(range(1, 5))
        notes = []
        try:
            for car in cars:
                notes.append(sender.send_note(car, text))
        except ValueError as exc:
            self.note_status.setText(str(exc))
            return
        if self.note_entry.text() == text:
            self.note_entry.clear()
        self.sent_notes = [(n.car, n) for n in notes]
        for note in notes:
            self.car_notes[note.car] = note
        self.log(f"Message envoyé ({target}) : {notes[0].text}")
        self.refresh_note_status()

    def refresh_note_status(self):
        """État de remise des messages, sur la fiche de chaque voiture et en pied de fenêtre."""
        sender = self.note_sender()
        if not self.car_notes or sender is None:
            return
        board = sender.notes
        connected = {s.number for s in self.fleet.snapshots() if s.connected}
        states = {}
        for car, note in self.car_notes.items():
            if note.delivered is not None:
                state = "reçu ✓"
            elif board.expired(note):
                state = "non reçu ✗"
            elif car in connected:
                state = "envoi…"
            else:
                state = "en attente"
            states[car] = state
            self.cards[car].set_note(note.text, note.wall, state)
        notes = self.sent_notes
        if notes:
            parts = [f"V{car} {states.get(car, '')}" for car, _ in notes]
            self.note_status.setText(f"« {notes[0][1].text} » · " + " · ".join(parts))

    def pilot_note_received(self, text, when):
        self.post("note", (text, when))

    def show_pilot_note(self, text, when):
        self.pilot_note_time.setText("INGÉNIEUR · " + time.strftime("%H:%M:%S", time.localtime(when)))
        self.pilot_note_text.setText(text)
        self.pilot_note.show()
        self.pilot_note_shown = time.monotonic()
        self._append_journal("Message de l'ingénieur : " + text)
        QApplication.alert(self.root, 4000)

    def dismiss_pilot_note(self):
        self.pilot_note.hide()

    def _dashboard(self, parent_layout):
        """Panneaux déplaçables : carte, voitures, messages, classement et événements."""
        self.dashboard = Dashboard()
        dashboard = self.dashboard
        menu = dashboard.menu()
        hint = ("Glisse le titre d'un panneau pour le déplacer, le poser contre un autre ou l'empiler en "
                "onglets ; double-clic sur le titre pour le détacher dans sa propre fenêtre.")
        self.panels_button = panel_button("Panneaux ▾", menu)
        self.panels_button.setToolTip(hint)
        self.layout_hint = hint
        self.lock_button = panel_button("Verrouiller la disposition", command=self.toggle_layout_lock)
        self.lock_button.setCheckable(True)
        self.lock_button.setToolTip("Empêche de déplacer ou fermer les panneaux par erreur pendant la course")
        reset = panel_button("Disposition par défaut", command=self.reset_layout)
        row = self.mode_controls.layout()
        index = row.indexOf(self.collapse_button)
        for offset, widget in enumerate((self.panels_button, self.lock_button, reset)):
            row.insertWidget(index + offset, widget)
        row.insertSpacing(index + 3, 12)
        self.cards = {i: CarCard(i) for i in range(1, 5)}
        for i, card in self.cards.items():
            panel = dashboard.add_panel(f"car{i}", f"Voiture {i}", card, badge=f"{i:02d}", color=COLORS[i - 1],
                                        title_label=card.name, auto=True)
            panel.bar.add_extra(card.status)
        frame = QFrame()
        frame.setObjectName("mapFrame")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(12, 6, 12, 8)
        layout.setSpacing(4)
        self.clock_label = bound_label(self.race_clock_text, size=15, bold=True, color="#fbbf24")
        self.corner_toggle = bound_check("Virages", self.show_corners, self.map_orientation_changed)
        self.canvas = MapCanvas()
        self.canvas.on_resize = lambda: self.draw_track(self.canvas)
        layout.addWidget(self.canvas, 1)
        layout.addWidget(bound_label(self.map_info, muted=True, wrap=True))
        panel = dashboard.add_panel("map", "Carte de la séance", frame, color="#38bdf8")
        panel.bar.add_extra(self.clock_label)
        panel.bar.add_extra(self.corner_toggle)
        panel.bar.add_extra(help_badge("Les quatre pilotes doivent rouler sur le circuit sélectionné. "
                                       "Rotation et miroir de la carte : onglet « Équipe »."))
        dashboard.add_panel("notes", "Message au pilote", self.note_bar, color="#f59e0b", inline=True)
        self.fuel_panel = FuelPanel()
        dashboard.add_panel("fuel", "Carburant", self.fuel_panel, color="#34d399")
        self.standings = StandingsPanel(lap_text)
        dashboard.add_panel("standings", "Classement de l'écurie", self.standings, color="#a78bfa",
                            default_visible=False)
        self.recent_events = RecentEventsPanel(EVENT_COLORS)
        dashboard.add_panel("events", "Derniers événements", self.recent_events, color="#f87171",
                            default_visible=False)
        dashboard.apply_default_layout()
        saved = self.settings.get("dashboard")
        if saved is not None and not dashboard.restore_layout(saved):
            dashboard.apply_default_layout()
        self.lock_button.setChecked(dashboard.locked)
        self._refresh_lock_button()
        parent_layout.addWidget(dashboard, 1)

    def toggle_layout_lock(self):
        self.dashboard.set_locked(not self.dashboard.locked)
        self._refresh_lock_button()
        self.save_settings(quiet=True)

    def _refresh_lock_button(self):
        locked = self.dashboard.locked
        self.lock_button.setChecked(locked)
        self.lock_button.setText("Disposition verrouillée" if locked else "Verrouiller la disposition")

    def reset_layout(self):
        self.dashboard.apply_default_layout()
        self.layout_key = None
        self.update_layout(self.fleet.snapshots())
        self.save_settings(quiet=True)

    def _pilot_controls(self, outer):
        main = QHBoxLayout(outer)
        main.setContentsMargins(14, 14, 14, 14)
        main.setSpacing(16)
        form = QWidget()
        form.setMaximumWidth(760)
        parent = QVBoxLayout(form)
        parent.setContentsMargins(0, 0, 0, 0)
        parent.setSpacing(6)
        main.addWidget(form, 1)
        main.addStretch(0)
        parent.addWidget(text_label("TA PS5 → TON PC → LE POSTE INGÉNIEUR", role="heading"))
        parent.addWidget(text_label("Connecte ce PC au même réseau que ta console et lance GT7 sur la piste.",
                                    wrap=True))
        grid = QGridLayout()
        grid.setVerticalSpacing(10)
        grid.setHorizontalSpacing(16)
        for row, (label, var) in enumerate((("Adresse IPv4 de la PS5", self.ps5_ip),
                                            ("Invitation reçue de l'ingénieur", self.invitation))):
            grid.addWidget(text_label(label), row, 0)
            grid.addWidget(bound_entry(var, password=row == 1), row, 1)
        grid.setColumnStretch(1, 1)
        parent.addSpacing(10)
        parent.addLayout(grid)
        parent.addWidget(text_label("Adresse PS5 vide : recherche sur le réseau local. Invitation vide : essai "
                                    "local sans transmission.", muted=True, wrap=True))
        row = QHBoxLayout()
        row.addWidget(text_label("Voiture sans invitation (essai local)"))
        row.addWidget(Combo(self.local_car, ("1", "2", "3", "4"), width=3))
        row.addSpacing(16)
        row.addWidget(bound_check("Enregistrer la télémétrie complète en CSV", self.record))
        row.addStretch(1)
        parent.addSpacing(8)
        parent.addLayout(row)
        row = QHBoxLayout()
        self.pilot_button = button("Connecter la PS5", self.toggle_pilot, primary=True)
        row.addWidget(self.pilot_button)
        row.addWidget(button("Vérifier l'invitation", self.test_connection))
        row.addStretch(1)
        parent.addSpacing(6)
        parent.addLayout(row)
        self.pilot_pill = StatusPill("HORS LIGNE")
        self.pilot_pill.setToolTip("PS5 → ce PC → poste ingénieur : le premier maillon en défaut est affiché")
        pill_row = QHBoxLayout()
        pill_row.addWidget(self.pilot_pill)
        pill_row.addStretch(1)
        parent.addSpacing(4)
        parent.addLayout(pill_row)
        parent.addWidget(bound_label(self.connection_status, muted=True, wrap=True))
        parent.addWidget(bound_label(self.pilot_status, size=12, wrap=True))
        parent.addWidget(bound_label(self.link_status, accent=True, wrap=True))
        self.diagnostic = StringVar("Aucun paquet reçu")
        parent.addWidget(bound_label(self.diagnostic, muted=True, wrap=True))
        row = QHBoxLayout()
        row.addWidget(button("Ouvrir le dossier des sessions", self.open_sessions))
        row.addStretch(1)
        parent.addLayout(row)
        separator = QFrame()
        separator.setObjectName("separator")
        parent.addSpacing(8)
        parent.addWidget(separator)
        parent.addSpacing(8)
        parent.addWidget(text_label("ESSAI COMPLET SUR UN SEUL PC", role="subheading"))
        parent.addWidget(text_label("Ta PS5 fournit les données. Elles traversent la liaison chiffrée avant "
                                    "d'arriver au mur des stands.", muted=True, wrap=True))
        row = QHBoxLayout()
        row.addWidget(text_label("Chemin à vérifier"))
        row.addWidget(Combo(self.trial_transport, ("Direct", "Relais local"), width=16))
        row.addStretch(1)
        parent.addLayout(row)
        row = QHBoxLayout()
        self.trial_button = button("Démarrer l'essai complet", self.toggle_local_trial)
        row.addWidget(self.trial_button)
        row.addStretch(1)
        parent.addLayout(row)
        parent.addWidget(bound_label(self.trial_status, accent=True, wrap=True))
        parent.addWidget(text_label("Les invitations sont propres à chaque voiture. Le numéro reçu par "
                                    "l'ingénieur est fixé par son invitation.", muted=True, wrap=True))
        parent.addStretch(1)

    def _settings_controls(self, parent):
        layout = QVBoxLayout(parent)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(8)
        layout.addWidget(text_label("TON ÉQUIPE", role="heading"))
        layout.addSpacing(8)
        grid = QGridLayout()
        grid.setVerticalSpacing(8)
        for i, name in enumerate(self.names, 1):
            badge = QLabel(f"{i:02d}")
            badge.setFixedSize(40, 26)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setFont(font(11, True))
            badge.setStyleSheet(f"background: {COLORS[i - 1]}; color: {BG}; border-radius: 7px;")
            grid.addWidget(badge, i, 0)
            grid.addWidget(text_label(f"Voiture {i:02d}"), i, 1)
            grid.addWidget(bound_entry(name, width=28), i, 2)
        grid.setColumnStretch(3, 1)
        layout.addLayout(grid)
        layout.addSpacing(12)
        row = QHBoxLayout()
        row.addWidget(text_label("Rotation de la carte"))
        row.addWidget(Combo(self.rotation, ("0", "90", "180", "270"), width=4, on_select=self.draw_track))
        row.addSpacing(16)
        self.mirror_toggle = bound_check("Miroir horizontal du tracé et des voitures", self.mirror_horizontal,
                                         self.map_orientation_changed)
        row.addWidget(self.mirror_toggle)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addWidget(text_label("L'affichage s'adapte aux voitures connectées : une de chaque côté à deux, "
                                    "deux de chaque côté à quatre.", muted=True, wrap=True))
        row = QHBoxLayout()
        row.addWidget(button("Enregistrer mes préférences", lambda: self.save_settings(), primary=True))
        row.addStretch(1)
        layout.addSpacing(6)
        layout.addLayout(row)
        layout.addSpacing(24)
        row = QHBoxLayout()
        row.addWidget(button("Ouvrir l'interface historique V4", self.open_legacy))
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(1)

    def post(self, kind, value):
        if self.closed:
            return
        if kind != "log":
            self.actions.put((kind, value))
            return
        try:
            self.events.put_nowait((kind, value))
        except queue.Full:
            pass

    def log(self, text):
        self.post("log", str(text))

    def pilot_message(self, text):
        self.log(text)
        self.post("pilot_message", text)

    def work(self, operation, success, *, catalog=False):
        if self._closing or (self.updates is not None and self.updates.installing):
            return
        if (catalog and self.catalog_busy) or (not catalog and self.busy):
            return
        if catalog:
            self.catalog_busy = True
        else:
            self.busy = True

        def run():
            try:
                result = operation()
                self.post("catalog_done" if catalog else "done", (success, result))
            except Exception as exc:
                self.post("catalog_failure" if catalog else "failure", str(exc))

        try:
            threading.Thread(target=run, name="GT7-Action", daemon=True).start()
        except RuntimeError:
            if catalog:
                self.catalog_busy = False
            else:
                self.busy = False
            self.post("catalog_failure" if catalog else "failure", "Impossible de démarrer l'action. Réessaie après avoir fermé les connexions inutilisées.")

    def toggle_hub(self):
        if self.busy:
            return
        if self.local_trial:
            self.toggle_local_trial()
            return
        if self.demo or (self.pilot and self.pilot.running):
            messagebox.showinfo("Réception", "Arrête la démonstration ou la connexion pilote avant d'ouvrir la réception.", parent=self.root)
            return
        if self.relay_engineer is not None:
            self.work(self.relay_engineer.stop, lambda _: self._relay_stopped())
            return
        if self.connection_mode.get() == "Relais hébergé":
            self.start_relay_engineer()
            return
        if self.hub:
            hub = self.hub
            self.work(hub.stop, lambda _: self._hub_stopped())
            return
        try:
            port = int(self.port.get())
            if not 1024 <= port <= 65535:
                raise ValueError
        except ValueError:
            messagebox.showerror("Port", "Choisis un port compris entre 1024 et 65535.", parent=self.root)
            return
        self.hub_status.set("Ouverture…")

        def start():
            hub = EngineerHub(self.fleet.ingest, self.data_dir / "reception", port=port)
            hub.start()
            return hub

        def started(hub):
            self.hub = hub
            self.hub_button.setText("Fermer la réception")
            self.hub_status.set(f"Réception chiffrée ouverte · port {hub.port}")
            self.log("Réception ingénieur ouverte. Une invitation distincte est disponible pour chaque voiture.")
            self.save_settings(quiet=True)

        self.work(start, started)

    def _hub_stopped(self):
        self.hub = None
        self.end_session()
        self.hub_button.setText("Ouvrir la réception")
        self.hub_status.set("Réception fermée")

    def change_connection_mode(self, initial=False):
        if not initial and (self.busy or self.hub or self.relay_engineer or (self.pilot and self.pilot.running)):
            self.connection_mode.set(self._previous_mode)
            messagebox.showinfo("Connexion", "Arrête la connexion en cours avant de changer de mode.", parent=self.root)
            return
        self._previous_mode = self.connection_mode.get()
        relay = self.connection_mode.get() == "Relais hébergé"
        self.direct_controls.setVisible(not self.controls_collapsed and not relay)
        self.relay_controls.setVisible(not self.controls_collapsed and relay)
        if self.controls_collapsed:
            return
        if relay:
            self.network_hint.setText("Relais à configurer · chaque poste s'y connecte depuis l'application.")
        else:
            self.network_hint.setText("À distance : « Pilotes à distance… » (Tailscale, gratuit) ou un port ouvert sur la box.")

    # --- Course à durée fixe --------------------------------------------
    def race_format_changed(self, initial=False):
        clock = self.fleet.race_clock
        if self.race_format.get() == "Durée fixe":
            seconds = parse_clock(self.race_duration.get())
            if seconds is None or not 60 <= seconds <= 48 * 3600:
                if not initial:
                    messagebox.showinfo("Course", "Durée attendue en minutes, par exemple 60.", parent=self.root)
                self.race_format.set(RACE_FORMATS[0])
                clock.configure(None)
            else:
                clock.configure(seconds)
                self.duration_entry.setEnabled(True)
        else:
            clock.configure(None)
        self.refresh_race_clock()

    def toggle_race_clock(self):
        clock = self.fleet.race_clock
        if clock.running:
            clock.stop()
        else:
            if self.race_format.get() != "Durée fixe":
                self.race_format.set("Durée fixe")
            self.race_format_changed()
            if clock.duration_s is not None:
                clock.start(time.monotonic())
        self.refresh_race_clock()

    def resync_race_clock(self):
        seconds = parse_clock(self.race_resync.get())
        clock = self.fleet.race_clock
        if seconds is None or not clock.running:
            messagebox.showinfo("Course", "Démarre le chrono puis saisis le temps restant affiché "
                                          "dans GT7, par exemple 42:13.", parent=self.root)
            return
        clock.set_remaining(time.monotonic(), seconds)
        self.race_resync.set("")
        self.refresh_race_clock()

    def refresh_race_clock(self):
        clock = self.fleet.race_clock
        if clock.duration_s is None:
            self.race_clock_text.set("")
            self.race_status.set("Courses au nombre de tours : le total vient de GT7.")
            self.clock_button.setText("Démarrer le chrono")
            return
        remaining = clock.remaining(time.monotonic())
        if remaining is None:
            self.race_clock_text.set(f"DURÉE {clock_text(clock.duration_s)}")
            self.race_status.set("Le chrono démarre au passage du tour 1, ou avec le bouton.")
            self.clock_button.setText("Démarrer le chrono")
        else:
            self.race_clock_text.set(f"RESTE {clock_text(remaining)}")
            self.race_status.set("Chrono en cours · recale-le sur l'affichage GT7 si besoin.")
            self.clock_button.setText("Arrêter le chrono")

    def _auto_collapse_controls(self):
        """Petit écran : réglages réduits dès qu'une voiture transmet (une fois par lancement)."""
        if (getattr(self, "_auto_collapsed", False) or self.controls_collapsed
                or not (self.hub or self.relay_engineer) or self.root.height() >= AUTO_COLLAPSE_HEIGHT):
            return
        self._auto_collapsed = True
        self.toggle_engineer_controls(save=False)
        self.log("Réglages réduits pour laisser la place aux voitures (bouton « Afficher les réglages »).")

    def toggle_engineer_controls(self, save=True):
        """Give the pit wall the full height once the session is configured."""
        self.controls_collapsed = not self.controls_collapsed
        rows = (self.invite_controls, self.circuit_controls, self.recognition_controls, self.race_controls)
        for row in rows:
            row.setVisible(not self.controls_collapsed)
        self.change_connection_mode(initial=True)
        self.collapse_button.setText("Afficher les réglages ▼" if self.controls_collapsed
                                     else "Réduire les réglages ▲")
        if save and hasattr(self, "dashboard"):
            self.save_settings(quiet=True)

    def relay_message(self, text):
        self.log(text)
        self.post("relay_message", text)

    def start_relay_engineer(self):
        url, access = self.relay_url.get().strip(), self.relay_access.get().strip()
        if not url:
            messagebox.showinfo("Relais", "Renseigne l'adresse du relais de l'équipe. Pour un essai sur ce PC, utilise Relais local dans Poste pilote.", parent=self.root)
            return
        self.end_session()
        fleet = self.fleet
        self.hub_status.set("Connexion au relais…")

        def start():
            session = RelayEngineerSession(url, access, self.data_dir / "relais", fleet, on_status=self.relay_message)
            try:
                session.start()
                if not session.wait_ready(timeout=6):
                    raise RuntimeError("Connexion au relais impossible. Vérifie l'adresse et le code d'accès dans Diagnostic.")
                return session
            except Exception:
                session.stop()
                raise

        def started(session):
            self.relay_engineer = session
            self.relay_button.setText("Déconnecter le relais")
            self.hub_status.set("Relais connecté · invitations prêtes")
            self.network_hint.setText("Relais connecté · copie une invitation distincte pour chaque voiture.")
            self.save_settings(quiet=True)

        self.work(start, started)

    def _relay_stopped(self):
        self.relay_engineer = None
        self.relay_button.setText("Connecter le relais")
        self.end_session()
        self.hub_status.set("Relais déconnecté")
        self.network_hint.setText("Relais déconnecté")

    def copy_invitation(self):
        if self.local_trial:
            messagebox.showinfo("Essai local", "L'invitation de cet essai reste sur ce PC. Arrête l'essai pour préparer les invitations de l'équipe.", parent=self.root)
            return
        source = self.relay_engineer or self.hub
        if not source:
            messagebox.showinfo("Invitation", "Ouvre d'abord la réception ingénieur.", parent=self.root)
            return
        try:
            invite = (self.relay_engineer.invitation(int(self.slot.get())) if self.relay_engineer
                      else self.hub.invitation(int(self.slot.get()), self.host.get().strip()))
            QApplication.clipboard().setText(invite)
            self.hub_status.set(f"Invitation voiture {self.slot.get()} copiée")
        except ValueError as exc:
            messagebox.showerror("Invitation", str(exc), parent=self.root)

    def rotate_invitation(self):
        if self.busy:
            return
        if self.local_trial:
            messagebox.showinfo("Essai local", "L'accès de l'essai local est géré automatiquement. Arrête l'essai pour gérer les invitations de l'équipe.", parent=self.root)
            return
        if self.relay_engineer:
            car = int(self.slot.get())

            def rotated(invite):
                QApplication.clipboard().setText(invite)
                self.network_hint.setText(f"Nouvelle invitation voiture {car} copiée · l'ancienne est révoquée.")

            self.work(lambda: self.relay_engineer.rotate_token(car), rotated)
            return
        if not self.hub:
            return
        self.hub.rotate_token(int(self.slot.get()))
        self.copy_invitation()
        self.log(f"Accès renouvelé pour la voiture {self.slot.get()} ; utiliser sa nouvelle invitation.")

    def toggle_pilot(self):
        if self.busy:
            return
        if self.local_trial:
            self.toggle_local_trial()
            return
        if self.demo or self.hub or self.relay_engineer:
            messagebox.showinfo("Poste pilote", "Arrête la démonstration ou ferme la réception ingénieur avant de connecter une PS5.", parent=self.root)
            return
        if self.pilot and self.pilot.running:
            self.work(self.pilot.stop, lambda _: self._pilot_stopped())
            return
        self.remember_recording(self.pilot)
        ip = self.ps5_ip.get().strip()
        if ip:
            try:
                ipaddress.IPv4Address(ip)
            except ValueError:
                messagebox.showerror("PS5", "Entre une adresse IPv4 valide, ou laisse le champ vide pour la recherche locale.", parent=self.root)
                return
        invitation = self.invitation.get().strip() or None
        car = int(self.local_car.get())
        record = self.record.get()
        self.fleet = self._new_fleet()
        fleet = self.fleet
        self.reset_recognition_history()
        self.pilot_status.set("Connexion en cours…")

        def start():
            pilot = PilotSession(fleet, self.data_dir, car_number=car, on_status=self.pilot_message,
                                 on_note=self.pilot_note_received)
            pilot.start(ip or None, invitation=invitation, record=record)
            return pilot

        def started(pilot):
            self.pilot = pilot
            self.pilot_started = time.monotonic()
            self.pilot_button.setText("Arrêter la connexion")
            self.pilot_status.set("À l'écoute de la PS5 · démarre le roulage dans GT7")
            if not invitation:
                self.link_status.set("Essai local · aucune transmission à l'ingénieur")
            self.save_settings(quiet=True)

        self.work(start, started)

    def _pilot_stopped(self):
        self.end_session()
        self.pilot_button.setText("Connecter la PS5")
        self.pilot_status.set("Connexion arrêtée · session CSV fermée")
        self.link_status.set("Transmission ingénieur arrêtée")

    def _validated_ps5_ip(self):
        value = self.ps5_ip.get().strip()
        if value:
            ipaddress.IPv4Address(value)
        return value or None

    def show_remote_help(self):
        """Fenêtre Tailscale : étapes et adresse de ce PC à mettre dans les invitations."""
        def use(address):
            self.host.set(address)
            self.log(f"Adresse des invitations : {address} (Tailscale). Recopie les invitations déjà envoyées.")

        dialog = remote_access.RemoteDialog(self.root, current_host=self.host.get().strip(), on_use=use)
        self.remote_dialog = dialog
        dialog.exec()

    def test_connection(self):
        if self.busy:
            return
        invitation = self.invitation.get().strip()
        self.connection_status.set("Vérification de la liaison chiffrée…")

        def check():
            result = checker(invitation)
            hint = ""
            if not result.ok and result.code == "unreachable" and remote_access.is_tailscale(result.host):
                hint = remote_access.unreachable_hint(result.host, remote_access.tailscale_address())
            return result, hint

        def checked(outcome):
            result, hint = outcome
            message = result.message + hint
            self.connection_status.set(message)
            self.log("Vérification de l'invitation : " + message)

        checker = check_relay_invitation if invitation.startswith("gt7relay://") else check_invitation
        self.work(check, checked)

    def toggle_local_trial(self):
        if self.busy:
            return
        if self.local_trial:
            trial = self.local_trial
            retained_pilot = trial.pilot

            def stopped(_):
                self.remember_recording(retained_pilot)
                self.local_trial = None
                self.pilot = None
                self._hub_stopped()
                self._pilot_stopped()
                self.banner.hide()
                self.trial_button.setText("Démarrer l'essai complet")
                self.relay_button.setText("Connecter le relais")
                self.trial_status.set("Essai arrêté · les sessions CSV ont été fermées.")

            self.work(trial.stop, stopped)
            return
        if self.demo or self.hub or self.relay_engineer or (self.pilot and self.pilot.running):
            messagebox.showinfo("Essai complet", "Arrête les connexions ou la démonstration avant de commencer l'essai complet.", parent=self.root)
            return
        self.remember_recording(self.pilot)
        try:
            ip = self._validated_ps5_ip()
        except ValueError:
            messagebox.showerror("PS5", "Entre une adresse IPv4 valide, ou laisse le champ vide pour la recherche locale.", parent=self.root)
            return
        self.fleet = self._new_fleet()
        fleet, car, record = self.fleet, int(self.local_car.get()), self.record.get()
        relay_trial = self.trial_transport.get() == "Relais local"
        self.reset_recognition_history()
        self.trial_status.set("Ouverture de la capture et de la liaison chiffrée…")

        def start():
            factory = RelayLocalTrial if relay_trial else LocalTrial
            trial = factory(fleet, self.data_dir, car_number=car, on_status=self.pilot_message,
                            on_note=self.pilot_note_received)
            trial.start(ip, record=record)
            return trial

        def started(trial):
            self.local_trial = trial
            self.pilot, self.hub = trial.pilot, trial.hub
            self.trial_button.setText("Arrêter l'essai complet")
            self.pilot_button.setText("Arrêter l'essai complet")
            self.hub_button.setText("Arrêter l'essai complet")
            self.relay_button.setText("Arrêter l'essai complet")
            self.hub_status.set("Essai sur ce PC · réception locale chiffrée")
            self.pilot_status.set("À l'écoute de ta PS5")
            self.trial_status.set("Lance le roulage : le mur des stands attend les données reçues par la liaison chiffrée.")
            self.banner.setText(("ESSAI RELAIS LOCAL · VRAIE PS5 · AUCUN HÉBERGEMENT DISTANT" if relay_trial
                                     else "ESSAI LOCAL · VRAIE PS5 · TRANSMISSION CHIFFRÉE SUR CE PC"))
            self.banner.show()
            self.save_settings(quiet=True)

        self.work(start, started)

    def _new_fleet(self):
        fleet = FleetMonitor(race_clock=self.race_clock)
        fleet.set_sector_layout(self.sector_layout)
        fleet.set_track_reference(*self._track_reference())
        return fleet

    def _track_reference(self):
        """Trajectoire (coordonnées GT7) et virages pour l'analyse de séance."""
        if getattr(self, "demo", False):
            return (), ()
        points = getattr(self, "points", None)
        line = [(p[0], p[1]) for p in points] if points else (getattr(self, "reference_line", ()) or
                                                               getattr(self, "centerline", ()))
        return line, getattr(self, "corners", ())

    def apply_track_reference(self):
        line, corners = self._track_reference()
        fleets = [self.fleet]
        pilot_fleet = getattr(self.pilot, "fleet", None) if self.pilot else None
        if pilot_fleet is not None and pilot_fleet is not self.fleet:
            fleets.append(pilot_fleet)
        for fleet in fleets:
            fleet.set_track_reference(line, corners)

    def circuit_identifier(self):
        entry = self.library.entrees.get(self.circuit.get())
        return entry.get("official_id") if entry else None

    def apply_sector_layout(self):
        """Secteurs du circuit choisi : calage GT7, bibliothèque ou tiers du tour."""
        if self.demo:
            layout = demo_data.sector_layout()
        else:
            identifier = self.circuit_identifier()
            override = self.settings.get("sector_calibrations", {}).get(identifier) if identifier else None
            layout = sector_data.layout_for(identifier, self.sector_library, self.reference_line, override)
        self.sector_layout = layout
        fleets = [self.fleet]
        pilot_fleet = getattr(self.pilot, "fleet", None) if self.pilot else None
        if pilot_fleet is not None and pilot_fleet is not self.fleet:
            fleets.append(pilot_fleet)
        trial_fleet = getattr(self.local_trial, "local_fleet", None) if self.local_trial else None
        if trial_fleet is not None:
            fleets.append(trial_fleet)
        for fleet in fleets:
            fleet.set_sector_layout(layout)
        self.apply_track_reference()
        text = "Secteurs : aucun relevé pour ce circuit" if layout is None else \
            f"{layout.count} secteurs · {layout.source}"
        if hasattr(self, "sector_info"):
            self.sector_info.set(text)

    def sector_calibrations(self) -> dict:
        stored = self.settings.get("sector_calibrations")
        if not isinstance(stored, dict):
            return {}
        return {key: value for key, value in list(stored.items())[:300]
                if isinstance(key, str) and len(key) <= 32 and isinstance(value, dict)}

    def calibrate_sectors(self, car: int, text: str) -> str:
        """Cale les limites sur les temps de secteur lus dans GT7 ; retourne un message."""
        identifier = self.circuit_identifier()
        if self.demo or not identifier:
            raise ValueError("Sélectionne d'abord le circuit de la séance (hors démonstration).")
        times = sector_data.parse_times(text)
        expected = sector_data.expected_count(identifier, self.sector_library)
        if expected and len(times) != expected:
            raise ValueError(f"GT7 affiche {expected} temps de secteur sur ce circuit : "
                             f"{len(times)} saisis. Saisis-les tous, dans l'ordre.")
        trace, lap, lap_ms = self.fleet.last_lap_trace(car)
        boundaries = sector_data.calibrate(trace, times, None if lap_ms is None else lap_ms / 1000)
        calibrations = self.sector_calibrations()
        calibrations[identifier] = {"boundaries": [list(p) for p in boundaries],
                                    "times_s": [round(v, 3) for v in times], "lap": lap}
        self.settings["sector_calibrations"] = calibrations
        self.save_settings(quiet=True)
        self.apply_sector_layout()
        self.draw_track()
        self.log(f"Secteurs calés sur GT7 pour {self.circuit.get()} : {len(times)} secteurs (tour {lap}, voiture {car}).")
        return f"{len(times)} secteurs calés sur le tour {lap} de la voiture {car}."

    def reset_sector_calibration(self) -> None:
        identifier = self.circuit_identifier()
        calibrations = self.sector_calibrations()
        if identifier in calibrations:
            del calibrations[identifier]
            self.settings["sector_calibrations"] = calibrations
            self.save_settings(quiet=True)
        self.apply_sector_layout()
        self.draw_track()


    def open_sector_calibration(self):
        window = QDialog(self.root)
        window.setWindowTitle("Caler les secteurs sur GT7")
        window.setFixedWidth(640)
        layout = QVBoxLayout(window)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(8)
        layout.addWidget(text_label("CALER LES SECTEURS SUR CEUX DE GT7", role="subheading"))
        explanation = text_label(
            "GT7 n'envoie pas ses secteurs dans la télémétrie, et leur nombre change selon le circuit "
            "(deux à BB Raceway, par exemple). Après un tour complet, lis les temps de secteur de ce "
            "tour dans le jeu : multi-affichage « Session Best » pendant la course, ou écran "
            "« Driving Data » à la fin d'un contre-la-montre. Saisis-les tous, dans l'ordre. "
            "Le logiciel place les limites là où se trouvait la voiture à ces instants.", muted=True, wrap=True)
        # Hauteur du texte replié à la largeur de la fenêtre, pour qu'il ne soit jamais rogné.
        explanation.setMinimumHeight(explanation.heightForWidth(640 - 40) + 4)
        layout.addWidget(explanation)
        row = QHBoxLayout()
        label = text_label("Voiture du tour")
        label.setFixedWidth(160)
        row.addWidget(label)
        car = StringVar(self.local_car.get() if self.pilot and self.pilot.running else "1")
        row.addWidget(Combo(car, ["1", "2", "3", "4"], width=3))
        row.addStretch(1)
        layout.addLayout(row)
        last = StringVar("")

        def refresh(*_):
            trace, lap, lap_ms = self.fleet.last_lap_trace(int(car.get()))
            last.set("Aucun tour complet enregistré pour cette voiture." if not trace else
                     f"Dernier tour enregistré : tour {lap}" + (f" en {lap_text(lap_ms)}" if lap_ms else ""))
        car.trace_add("write", refresh)
        refresh()
        layout.addWidget(bound_label(last, muted=True))
        row = QHBoxLayout()
        label = text_label("Temps de secteur GT7")
        label.setFixedWidth(160)
        row.addWidget(label)
        times = StringVar("")
        entry = bound_entry(times)
        row.addWidget(entry, 1)
        layout.addLayout(row)
        layout.addWidget(text_label("Exemple : 29.540 25.036   ou   0'31.204 ; 0'42.118 ; 0'28.930", muted=True))
        expected = sector_data.expected_count(self.circuit_identifier(), self.sector_library)
        if expected:
            layout.addWidget(text_label(f"Sur ce circuit, GT7 affiche {expected} temps de secteur.", bold=True))
        status = StringVar(self.sector_info.get())
        layout.addWidget(bound_label(status, wrap=True))

        def apply():
            try:
                status.set(self.calibrate_sectors(int(car.get()), times.get()))
            except ValueError as exc:
                status.set(str(exc))

        def reset():
            self.reset_sector_calibration()
            status.set(self.sector_info.get())
        buttons = QHBoxLayout()
        buttons.addWidget(button("Caler", apply, primary=True))
        buttons.addWidget(button("Revenir aux secteurs embarqués", reset))
        buttons.addStretch(1)
        buttons.addWidget(button("Fermer", window.close))
        layout.addSpacing(6)
        layout.addLayout(buttons)
        entry.returnPressed.connect(apply)
        window.calibration = SimpleNamespace(car=car, times=times, status=status, apply=apply, reset=reset)
        window.adjustSize()
        window.show()
        entry.setFocus()
        self.calibration_window = window
        return window

    def toggle_demo(self):
        if self.busy or self.hub or self.relay_engineer or (self.pilot and self.pilot.running):
            messagebox.showinfo("Démonstration", "Arrête les connexions en cours avant de changer de mode.", parent=self.root)
            return
        self.demo = not self.demo
        self.fleet = self._new_fleet()
        self.reset_recognition_history()
        self.demo_start = time.monotonic()
        if self.demo:
            self.banner.setText("DÉMONSTRATION · QUATRE VOITURES SIMULÉES · AUCUNE PS5 CONNECTÉE")
            self.banner.show()
            self.points = demo_data.circuit_points()
            self.reference_line = tuple((x, z) for x, z, _ in self.points)
            self.centerline = ()
            self.corners = ()
            self.corner_info = "Démonstration · aucune numérotation de circuit réel."
            self.map_info.set(self.corner_info)
            self.circuit_status.set("Circuit fictif de démonstration")
            self.apply_sector_layout()
        else:
            self.banner.hide()
            self.select_circuit()
        self.circuit_combo.setEnabled(not self.demo)
        if self.demo:
            self.download_circuit_button.setEnabled(False)
        self.layout_key = None
        self.draw_track()

    def select_circuit(self):
        if self.demo:
            return
        name = self.circuit.get()
        self.points = []
        self.centerline = ()
        self.reference_line = ()
        self.corners = ()
        self.corner_info = "Sélectionne un circuit pour afficher ses virages."
        if name in self.library.entrees:
            self.points = self.library.charger_points(name)
            annotations = self.library.annotations_virages(name)
            self.corners = annotations.points
            if self.corners:
                if annotations.status == "derived":
                    self.corner_info = f"{len(self.corners)} virages · repris d'un autre tracé du circuit."
                elif annotations.status == "computed":
                    self.corner_info = f"{len(self.corners)} virages · numérotation calculée sur le tracé GT7."
                else:
                    suffix = " · couverture à confirmer" if annotations.status == "partial" else ""
                    self.corner_info = f"{len(self.corners)} repères de virage documentés{suffix}."
            elif annotations.status == "invalid":
                self.corner_info = "Annotations de virage indisponibles · voir Diagnostic."
                self.log("Annotations des virages : " + (self.library.erreur_cache(name) or name))
            else:
                self.corner_info = "Virages non documentés pour cette configuration."
            self.reference_line = tuple(self.track_paths.load(name) or ())
            if not self.points:
                self.centerline = self.reference_line
            if self.points:
                self.circuit_status.set("Tracé détaillé installé")
            elif self.centerline:
                self.circuit_status.set("Carte embarquée · ligne de piste")
            elif self.library.est_disponible(name):
                self.circuit_status.set("Tracé disponible à télécharger")
            else:
                self.circuit_status.set("Carte non disponible pour cette configuration")
        else:
            self.circuit_status.set("Sélectionne le circuit de la séance")
        detailed = name in self.library.entrees and self.library.est_disponible(name)
        self.download_circuit_button.setEnabled(detailed)
        self.map_info.set(self.corner_info)
        self.apply_sector_layout()
        self.draw_track()

    def download_circuit(self):
        if self.demo or self.catalog_busy:
            return
        name = self.circuit.get()
        if name not in self.library.entrees or not self.library.est_disponible(name):
            messagebox.showinfo("Circuit", "Choisis un circuit dont le tracé est disponible.", parent=self.root)
            return
        self.circuit_status.set("Téléchargement en cours…")
        self.work(lambda: self.library.installer(name), lambda _: self._circuits_updated(), catalog=True)

    def _circuits_updated(self):
        self.select_circuit()
        self.matcher = None
        self.suggested.set("")
        self.suggestion_combo.set_values(())
        if self.recognition.get():
            self.toggle_matching()

    def download_all_circuits(self):
        if self.demo or self.catalog_busy:
            return
        self._bulk_cancel.clear()
        self.circuit_status.set("Installation des tracés disponibles…")

        def progress(done, total, name, status):
            self.post("circuit_progress", f"{done}/{total} · {status} · {name}")

        def finished(result):
            self._circuits_updated()
            total = len(result.installed) + len(result.already_present)
            self.circuit_status.set(f"{total} tracés prêts · {len(result.failed)} échecs")
            self.log(f"Circuits : {len(result.installed)} installés, {len(result.already_present)} déjà présents, {len(result.failed)} échecs.")
            for name in result.failed:
                self.log(f"Circuit non installé : {name}. Une nouvelle tentative reste possible.")

        self.work(lambda: self.library.installer_tous(progress=progress, cancel=self._bulk_cancel), finished, catalog=True)

    def toggle_matching(self):
        if not self.recognition.get():
            self.matcher = None
            self.suggested.set("")
            self.suggestion_combo.set_values(())
            self.recognition_status.set("Reconnaissance désactivée")
            return
        if self.demo:
            self.recognition_status.set("La reconnaissance utilise les données réelles, hors démonstration")
            return
        if self.busy:
            QTimer.singleShot(300, self.toggle_matching)
            return
        self.recognition_status.set("Lecture des tracés installés…")

        def ready(matcher):
            if self.recognition.get() and not self.demo:
                self.matcher = matcher
                self._match_car = None
                self.recognition_status.set("Roule quelques virages pour obtenir une proposition")

        self.work(lambda: TrackMatcher(self.library, paths=self.track_paths), ready)

    def apply_suggestion(self):
        suggestion = self.suggested.get()
        if not self.demo and suggestion in self.library.entrees:
            self.circuit.set(suggestion)
            self.select_circuit()
            self.log("Circuit choisi depuis la proposition de reconnaissance : " + suggestion)

    def reset_recognition_history(self):
        if self.matcher is not None:
            self.matcher.reset(keep_stable=False)
        self._match_car = None
        self.suggested.set("")
        self.suggestion_combo.set_values(())

    def update_recognition(self, cars):
        if self.demo or not self.recognition.get() or self.matcher is None:
            return
        source = next((s for s in cars if s.connected and getattr(s, "activity_state", "unknown") in ("driving", "unknown")
                       and s.position_x is not None and s.position_z is not None), None)
        if source is None:
            if self._match_car is not None:
                self.reset_recognition_history()
            self.recognition_status.set("En attente de coordonnées réelles")
            return
        if source.number != self._match_car:
            self.matcher.reset(keep_stable=False)
            self._match_car = source.number
        result = self.matcher.observe(source.position_x, source.position_z)
        self.recognition_status.set(result.message)
        candidates = result.candidates if result.status in ("candidate", "ambiguous") else ()
        self.suggestion_combo.set_values(candidates)
        if result.status == "candidate" and result.candidate:
            self.suggested.set(result.candidate)
        elif self.suggested.get() not in candidates:
            self.suggested.set("")

    def _rotate(self, x, z):
        angle = math.radians(float(self.rotation.get()))
        rotated_x = x * math.cos(angle) - z * math.sin(angle)
        rotated_z = x * math.sin(angle) + z * math.cos(angle)
        return (-rotated_x if self.mirror_horizontal.get() else rotated_x, rotated_z)

    def map_orientation_changed(self):
        self.draw_track()
        self.save_settings(quiet=True)

    def draw_track(self, canvas=None):
        """Dessine le circuit sur la carte du poste ingénieur."""
        if self.closed:
            return
        if canvas is None:
            self.draw_track(self.canvas)
            return
        for tag in ("track", "track-outline", "sector-line", "sector-mark", "finish", "legend", "corners", "cars"):
            canvas.delete(tag)
        self._set_transform(canvas, None)
        w, h = canvas.width(), canvas.height()
        coordinates = ([(x, z) for x, z, _ in self.points] if self.points else self.centerline)
        if not coordinates or w < 20 or h < 20:
            canvas.create_text(max(140, w / 2), max(80, h / 2),
                                     text="Sélectionne le circuit de la séance.\nLes tracés détaillés se téléchargent si disponibles.",
                                     fill=MUTED, justify="center", font=(FONT, 11), tags="track")
            return
        rotated = [self._rotate(x, z) for x, z in coordinates]
        xs, zs = zip(*rotated)
        xmin, xmax, zmin, zmax = min(xs), max(xs), min(zs), max(zs)
        # Bande réservée en haut à la légende des secteurs, pour que le tracé
        # et les numéros de virage ne passent jamais dessous.
        top = 28 if self.sector_layout is not None else 0
        scale = min((w - 54) / max(1, xmax - xmin), (h - 54 - top) / max(1, zmax - zmin))
        cx, cz = (xmin + xmax) / 2, (zmin + zmax) / 2
        middle = top + (h - top) / 2
        transform = lambda x, z: (w / 2 + (x - cx) * scale, middle - (z - cz) * scale)
        self._set_transform(canvas, transform)
        if self.points:
            stride = max(1, len(rotated) // 6000)
            for i in range(0, len(rotated), stride):
                px, pz = transform(*rotated[i])
                canvas.create_oval(px - 1, pz - 1, px + 1, pz + 1,
                                   fill="#66869d", outline="", tags="track")
        elif len(rotated) > 1:
            pixels = [value for point in rotated for value in transform(*point)]
            # Les lignes embarquées sont ordonnées ; leurs extrémités ne sont
            # pas reliées si la source ne fournit pas un tour fermé.
            canvas.create_line(*pixels, fill="#0b1622", width=11, capstyle="round", joinstyle="round",
                               tags="track-outline")
            canvas.create_line(*pixels, fill=map_style.TRACK_COLOR, width=6, capstyle="round",
                               joinstyle="round", tags="track")
        self.draw_sectors(canvas, transform)
        self.draw_corners(w, h, canvas)
        # Un redimensionnement ne doit pas effacer les voitures jusqu'au tick suivant.
        last = self._drawn_cars.get(canvas)
        if last is not None:
            self.draw_cars(last[0], canvas, highlight=last[1])

    def _finish_heading(self):
        if self.demo:
            return (0.0, 1.0)
        entry = self.sector_library.get(self.circuit_identifier() or "")
        finish = entry.get("finish") if entry else None
        return finish[2:4] if isinstance(finish, list) and len(finish) == 4 else None

    def current_sector_runs(self):
        layout = self.sector_layout
        if not self.reference_line or layout is None or layout.finish is None:
            return None
        key = (id(self.reference_line), layout)
        if getattr(self, "_runs_key", None) != key:
            self._runs_key = key
            self._runs = map_style.sector_runs(self.reference_line, layout.finish, layout.boundaries,
                                               self._finish_heading())
        return self._runs

    def draw_sectors(self, canvas, transform):
        """Tracé coloré par secteur, limites, ligne d'arrivée en damier et sens de course."""
        layout = self.sector_layout
        runs = self.current_sector_runs()
        to_px = lambda p: transform(*self._rotate(p[0], p[1]))
        marks = []
        self._sector_marks[canvas] = marks
        if runs:
            width = 3 if self.points else 6
            for index, run in enumerate(runs):
                pixels = [v for point in run for v in to_px(point)]
                if len(pixels) >= 4:
                    canvas.create_line(*pixels, fill=map_style.SECTOR_COLORS[index % len(map_style.SECTOR_COLORS)],
                                       width=width, capstyle="round", joinstyle="round", tags="sector-line")
            for number, run in enumerate(runs[1:], 2):
                self._perpendicular_mark(canvas, to_px, run, 0, 9, "#f8fafc", 3, "sector-mark")
                (x0, y0), (nx, ny) = self._mark_frame(to_px, run, 0)
                marks.append((x0, y0))
                # L'étiquette va du côté le moins encombré par les virages proches.
                side = 1
                near = [to_px((c.x, c.z)) for c in self.corners]
                if near:
                    score = lambda k: sum(max(0, 60 - math.hypot(x0 + nx * 20 * k - cx, y0 + ny * 20 * k - cy))
                                          for cx, cy in near)
                    side = 1 if score(1) <= score(-1) else -1
                lx, ly = x0 + nx * 20 * side, y0 + ny * 20 * side
                marks.append((lx, ly))
                canvas.create_text(lx, ly, text=f"S{number}", fill="#f8fafc",
                                   font=(FONT, 8, "bold"), tags="sector-mark")
            (fx, fy), _ = self._mark_frame(to_px, runs[0], 0)
            marks.append((fx, fy))
            self._finish_marker(canvas, to_px, runs[0])
        elif layout is not None and layout.finish is not None and transform is not None:
            x, y = to_px(layout.finish)
            canvas.create_rectangle(x - 4, y - 4, x + 4, y + 4, fill="#f8fafc", outline="#0b1622", tags="finish")
        if layout is not None and runs:
            x, y = 14, 14
            canvas.create_text(x, y, text="SECTEURS", anchor="w", fill=MUTED, font=(FONT, 8, "bold"), tags="legend")
            for index in range(layout.count):
                cx = x + 66 + index * 34
                canvas.create_line(cx, y, cx + 14, y, width=6, capstyle="round",
                                   fill=map_style.SECTOR_COLORS[index % len(map_style.SECTOR_COLORS)], tags="legend")
                canvas.create_text(cx + 18, y, text=str(index + 1), anchor="w", fill=FG, font=(FONT, 8, "bold"),
                                   tags="legend")

    @staticmethod
    def _mark_frame(to_px, run, index):
        a = to_px(run[index])
        b = to_px(run[min(index + 2, len(run) - 1)])
        dx, dy = b[0] - a[0], b[1] - a[1]
        norm = math.hypot(dx, dy) or 1.0
        return a, (-dy / norm, dx / norm)

    def _perpendicular_mark(self, canvas, to_px, run, index, half, color, width, tag):
        (x, y), (nx, ny) = self._mark_frame(to_px, run, index)
        canvas.create_line(x - nx * half, y - ny * half, x + nx * half, y + ny * half,
                           fill=color, width=width, tags=tag)

    def _finish_marker(self, canvas, to_px, run):
        (x, y), (nx, ny) = self._mark_frame(to_px, run, 0)
        dx, dy = ny, -nx  # Sens de course, perpendiculaire à la ligne d'arrivée.
        size = 3.2
        for row in range(2):
            for col in range(-3, 3):
                cx = x + nx * (col + .5) * size + dx * (row - .5) * size
                cy = y + ny * (col + .5) * size + dy * (row - .5) * size
                color = "#f8fafc" if (row + col) % 2 else "#0b1622"
                canvas.create_polygon(cx - size / 2 * (nx + dx), cy - size / 2 * (ny + dy),
                                      cx + size / 2 * (nx - dx), cy + size / 2 * (ny - dy),
                                      cx + size / 2 * (nx + dx), cy + size / 2 * (ny + dy),
                                      cx - size / 2 * (nx - dx), cy - size / 2 * (ny - dy),
                                      fill=color, outline="", tags="finish")
        # Flèche du sens de course, à côté de la ligne.
        ax, ay = x - nx * 22 + dx * 6, y - ny * 22 + dy * 6
        canvas.create_polygon(ax + dx * 12, ay + dy * 12, ax - dx * 4 + nx * 6, ay - dy * 4 + ny * 6,
                              ax - dx * 4 - nx * 6, ay - dy * 4 - ny * 6, fill="#f87171", outline="", tags="finish")

    def _set_transform(self, canvas, transform):
        self.transform = transform

    def _transform_for(self, canvas):
        return self.transform

    def draw_corners(self, width, height, canvas=None):
        canvas = self.canvas if canvas is None else canvas
        transform = self._transform_for(canvas)
        info = self.map_info
        if not self.show_corners.get() or transform is None:
            return
        placed = list(self._sector_marks.get(canvas, ()))
        radius = 10
        runs = self.current_sector_runs()
        legend = 24 if runs and self.sector_layout is not None else 0  # Légende des secteurs.
        line = self.reference_line
        # Le tracé lui-même est un obstacle : un numéro ne doit pas le recouvrir.
        track_px = []
        if line:
            step = max(1, len(line) // 400)
            track_px = [transform(*self._rotate(x, z)) for x, z in line[::step]]
        for corner in self.corners:
            x, y = transform(*self._rotate(corner.x, corner.z))
            if not (0 <= x <= width and 0 <= y <= height):
                continue
            preferred = None
            out = map_style.outward(line, (corner.x, corner.z)) if line else None
            if out is not None:
                ox, oy = transform(*self._rotate(corner.x + out[0] * 10, corner.z + out[1] * 10))
                preferred = math.atan2(oy - y, ox - x)
            choices = []
            for distance in (22, 30, 40, 52):
                for angle in range(0, 360, 30):
                    a = math.radians(angle)
                    lx, ly = x + distance * math.cos(a), y + distance * math.sin(a)
                    if radius + 3 <= lx <= width - radius - 3 and legend + radius + 3 <= ly <= height - radius - 3:
                        overlap = sum(max(0, 25 - math.hypot(lx - px, ly - py)) for px, py in placed)
                        crowd = sum(max(0, 14 - math.hypot(lx - px, ly - py)) for px, py in track_px)
                        turn = 0 if preferred is None else abs(math.remainder(a - preferred, math.tau))
                        choices.append((overlap * 100 + crowd * 6 + turn * 12 + distance * .6, lx, ly))
            if not choices:
                continue
            _, lx, ly = min(choices)
            placed.append((lx, ly))
            ring = "#152233"
            if runs:
                sector = min(range(len(runs)), key=lambda k: min(
                    (p[0] - corner.x) ** 2 + (p[1] - corner.z) ** 2 for p in runs[k][::3] or runs[k]))
                ring = map_style.SECTOR_COLORS[sector % len(map_style.SECTOR_COLORS)]
            canvas.create_line(x, y, lx, ly, fill="#9aaebe", width=1,
                               tags=("corners", f"turn-anchor-{corner.n}"))
            canvas.create_oval(lx - radius, ly - radius, lx + radius, ly + radius,
                               fill="#f1f5f9", outline=ring, width=2,
                               tags=("corners", f"turn-{corner.n}"))
            canvas.create_text(lx, ly, text=corner.text, fill="#152233",
                               font=(FONT, 9, "bold"),
                               tags=("corners", f"turn-label-{corner.n}"))
            description = f"Virage {corner.text}" + (f" · {corner.name}" if corner.name else "")
            for tag in (f"turn-{corner.n}", f"turn-label-{corner.n}"):
                canvas.tag_bind(tag, "<Enter>", lambda _, text=description, v=info: v.set(text))
                canvas.tag_bind(tag, "<Leave>", lambda _, v=info: v.set(self.corner_info))

    def nearest_corner(self, x, z, limit_m=CORNER_RADIUS_M):
        """Repère de virage documenté le plus proche d'une position, s'il est assez près."""
        if x is None or z is None or not self.corners:
            return None
        corner = min(self.corners, key=lambda c: (c.x - x) ** 2 + (c.z - z) ** 2)
        return corner if math.hypot(corner.x - x, corner.z - z) <= limit_m else None

    def draw_cars(self, cars, canvas=None, highlight=None):
        canvas = self.canvas if canvas is None else canvas
        canvas.delete("cars")
        self._drawn_cars[canvas] = (cars, highlight)
        transform = self._transform_for(canvas)
        if transform is None:
            return
        for s in cars:
            if not s.connected or s.position_x is None or s.position_z is None:
                continue
            x, y = transform(*self._rotate(s.position_x, s.position_z))
            if not (0 <= x <= canvas.width() and 0 <= y <= canvas.height()):
                continue
            size = 16 if s.number == highlight else 13
            canvas.create_oval(x - size, y - size, x + size, y + size,
                               fill=COLORS[s.number - 1], outline=FG if s.number == highlight else BG,
                               width=3 if s.number == highlight else 2, tags="cars")
            canvas.create_text(x, y, text=str(s.number), fill=BG,
                               font=(FONT, 10, "bold"), tags="cars")

    def update_layout(self, cars):
        """Panneaux des voitures qui transmettent ; les quatre tant qu'aucune ne transmet."""
        shown = [s.number for s in cars if s.connected or s.has_data]
        if shown and any(s.connected for s in cars):
            self._auto_collapse_controls()
        if not shown:
            shown = [1, 2, 3, 4]
        key = tuple(shown)
        if self.layout_key == key:
            return
        self.layout_key = key
        for car, panel in zip(range(1, 5), CAR_KEYS):
            self.dashboard.set_auto_visible(panel, car in shown)

    def _current_tab(self):
        """Page affichée, en retirant l'éventuelle zone de défilement."""
        page = self.tabs.currentWidget()
        if isinstance(page, QScrollArea):
            return page.widget()
        return page

    def select_tab(self, page):
        for index in range(self.tabs.count()):
            widget = self.tabs.widget(index)
            if widget is page or (isinstance(widget, QScrollArea) and widget.widget() is page):
                self.tabs.setCurrentIndex(index)
                return

    def _append_journal(self, text):
        self.journal.appendPlainText(time.strftime("%H:%M:%S") + "  " + text)

    def tick(self):
        if self.closed:
            return
        if self.updates is not None:
            self.updates.poll()
            if self.closed:
                return
            self.refresh_update_bar()
            if self.closed:
                return
        self._check_legacy()
        for _ in range(100):
            try:
                kind, value = self.actions.get_nowait()
            except queue.Empty:
                try:
                    kind, value = self.events.get_nowait()
                except queue.Empty:
                    break
            if kind == "done":
                self.busy = False
                callback, result = value
                callback(result)
            elif kind == "catalog_done":
                self.catalog_busy = False
                callback, result = value
                callback(result)
            elif kind == "catalog_failure":
                self.catalog_busy = False
                self.circuit_status.set("Installation interrompue · voir Diagnostic")
                self.log("Installation de circuits interrompue : " + value)
                messagebox.showerror("Circuits", value, parent=self.root)
            elif kind == "failure":
                self.busy = False
                self.log("Action interrompue : " + value)
                self.hub_status.set("Action impossible · voir Diagnostic")
                self.pilot_status.set("Action impossible · voir Diagnostic")
                messagebox.showerror("Action impossible", value, parent=self.root)
            elif kind == "pilot_message":
                if value.startswith(("Télémétrie transmise", "Ingénieur injoignable", "Invitation refusée",
                                     "Certificat ingénieur", "Transmission arrêtée", "En attente des données",
                                     "En attente de données", "Mesure PS5 invalide", "Relais", "Transmission via relais",
                                     "Télémétrie chiffrée transmise", "Invitation relais refusée",
                                     "Emplacement relais indisponible", "Transmission relais arrêtée",
                                     "Ingénieur en version antérieure")):
                    self.link_status.set(value)
            elif kind == "relay_message":
                self.hub_status.set(value)
                self.network_hint.setText(value)
            elif kind == "note":
                self.show_pilot_note(*value)
            elif kind == "circuit_progress":
                self.circuit_status.set(value)
            elif kind == "log":
                self._append_journal(value)
        if self.demo:
            elapsed = time.monotonic() - self.demo_start
            for i in range(1, 5):
                self.fleet.ingest(i, demo_data.sample(i, elapsed))
        cars = self.fleet.snapshots()
        for s in cars:
            self.cards[s.number].update_data(s, self.names[s.number - 1].get())
        self.update_layout(cars)
        names = [n.get() for n in self.names]
        self.laps_panel.update_data(cars, names)
        if self.dashboard.is_open("fuel"):
            self.fuel_panel.update_data(cars, names)
        if self.dashboard.is_open("standings"):
            self.standings.update_data(cars, names)
        self.refresh_session(cars, names)
        if self._current_tab() is self.telemetry_panel:
            self.telemetry_panel.update_data(cars, names)
        self.refresh_race_clock()
        self.refresh_note_status()
        self.draw_cars(cars)
        self.update_recognition(cars)
        connected = sum(s.connected for s in cars)
        self.cars_pill.set_state(f"● {connected} / 4 {'SIMULÉES' if self.demo else 'EN DIRECT'}",
                                 "#34d399" if connected else MUTED)
        self.summary.set(f"{connected} / 4 voitures {'simulées' if self.demo else 'connectées'}")
        self.refresh_connection_pills(connected)
        if self.pilot and self.pilot.running:
            d = self.pilot.diagnostics.snapshot()
            errors = d.packet_format_errors + d.decryption_errors + d.decode_errors
            self.diagnostic.set(f"{d.decoded_packets} paquets décodés · {d.packets_per_second:.1f} Hz · "
                                f"{errors} erreurs · {self.pilot.rows_written} lignes CSV")
            recording_error = getattr(self.pilot, "recording_error", None)
            rows_dropped = getattr(self.pilot, "rows_dropped", 0)
            if recording_error or rows_dropped:
                self.diagnostic.set(self.diagnostic.get() + " · CSV incomplet : voir Diagnostic")
            local_fleet = getattr(self.pilot, "fleet", self.fleet)
            local = local_fleet.snapshots()[self.pilot.car_number - 1]
            if local.has_data:
                activity = getattr(local, "activity_state", "unknown")
                game_state = {"paused": "PS5 connectée · jeu en pause", "loading": "PS5 connectée · chargement",
                              "inactive": "PS5 connectée · hors piste"}.get(activity, "PS5 en direct")
                self.pilot_status.set(game_state if local.connected else "Signal PS5 interrompu · reconnexion en attente")
            if self.local_trial:
                remote = cars[self.pilot.car_number - 1]
                if local.connected and remote.connected:
                    path = "relais local" if isinstance(self.local_trial, RelayLocalTrial) else "liaison chiffrée"
                    self.trial_status.set(f"Chaîne locale complète en direct : PS5 → capture → {path} → ingénieur")
                elif local.connected:
                    self.trial_status.set("PS5 reçue · en attente de la transmission chiffrée")
                elif local.has_data:
                    self.trial_status.set("Signal PS5 interrompu · aucune ancienne donnée présentée comme récente")

    def refresh_connection_pills(self, connected):
        relay = self.relay_engineer is not None
        hub_open = (self.hub is not None or relay) and self.local_trial is None
        self.link_pill.set_state(*engineer_state(hub_open, relay, self.hub_status.get(), connected, self.demo))
        pilot = self.pilot
        running = bool(pilot and pilot.running)
        has_data = live = False
        if running:
            local = getattr(pilot, "fleet", self.fleet).snapshots()[pilot.car_number - 1]
            has_data, live = local.has_data, local.connected
        since = time.monotonic() - getattr(self, "pilot_started", time.monotonic())
        self.pilot_pill.set_state(*pilot_state(running, since, has_data, live, self.link_status.get(),
                                               bool(self.invitation.get().strip())))

    def build_report(self):
        names = [n.get() for n in self.names]
        tables = {key: self.fleet.corner_table(key) for key in CORNER_METRICS.values()}
        circuit = "Démonstration" if self.demo else self.circuit.get()
        return build_report(self.fleet.snapshots(), names, events=self.fleet.all_events(),
                            corner_tables=tables, circuit=circuit)

    def export_report(self, *, open_file=True):
        """Rapport de fin de course en page HTML autonome, dans le dossier des sessions."""
        try:
            path = save_report(self.data_dir / "sessions", self.build_report())
        except OSError as exc:
            self.session_panel.report_status.set("Rapport impossible : " + str(exc))
            self.log("Rapport de fin de course non enregistré : " + str(exc))
            return None
        self.session_panel.report_status.set(f"Rapport : {path.name}")
        self.log("Rapport de fin de course : " + str(path))
        if open_file:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        return path

    def end_session(self):
        """Fin de séance : rapport enregistré automatiquement s'il y a des tours, puis remise à zéro."""
        if not self.demo and not self._closing and any(s.lap_history for s in self.fleet.snapshots()):
            self.export_report(open_file=False)
        self.fleet.reset()

    def refresh_session(self, cars, names):
        log = self.fleet.session_log
        if log is not self._event_log:
            self._event_log, self.event_count = log, 0
            self.session_panel.new_session()
            self.recent_events.clear()
        events, self.event_count = self.fleet.events_since(self.event_count)
        self.recent_events.add_events(events)
        self.session_panel.record = not self.demo
        self.session_panel.add_events(events, names)
        current = self._current_tab()
        if current is self.session_panel:
            self.session_panel.update_data(cars, names)
        elif current is self.corners_panel:
            self.corners_panel.update_data(self.fleet, names, corners_known=bool(self.corners))

    def show_guide(self):
        """Guide de démarrage, non bloquant ; amène ensuite sur l'onglet du rôle choisi."""
        if self.guide is not None:
            self.guide.raise_()
            self.guide.activateWindow()
            return self.guide
        self.guide = GuideDialog(self.root, on_done=self._guide_done)
        self.guide.open()
        return self.guide

    def _guide_done(self, role):
        self.guide = None
        self.first_run = False
        if role == "engineer":
            self.select_tab(self.engineer_tab)
        elif role == "pilot":
            self.select_tab(self.pilot_tab)
        elif role == "demo" and not self.demo:
            self.select_tab(self.engineer_tab)
            self.toggle_demo()
        self.save_settings(quiet=True)

    def export_diagnostic(self, open_folder=True):
        """Archive locale, sans secret, à joindre à une demande d'aide."""
        cars = self.fleet.snapshots()
        screen = self.root.screen()
        extra = {
            "Canal de mise à jour": self.update_channel.get(),
            "Mode": "démonstration" if self.demo else self.connection_mode.get(),
            "Réception ouverte": bool(self.hub or self.relay_engineer),
            "Poste pilote actif": bool(self.pilot and self.pilot.running),
            "Voitures en direct": sum(s.connected for s in cars),
            "Fenêtre": f"{self.root.width()} × {self.root.height()}",
            "Écran": (f"{screen.size().width()} × {screen.size().height()} à {screen.devicePixelRatio():g}x"
                      if screen is not None else "inconnu"),
            "Circuit": self.circuit.get(),
        }
        if self.pilot and self.pilot.running:
            d = self.pilot.diagnostics.snapshot()
            extra["PS5"] = (f"{d.decoded_packets} paquets · {d.packets_per_second:.1f} Hz · "
                            f"{d.packet_format_errors + d.decryption_errors + d.decode_errors} erreurs")
        settings = dict(self.settings)
        try:
            settings.update(json.loads(self.config_file.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        try:
            path = diagnostic.export(self.data_dir / "diagnostics", version=__version__,
                                     journal=self.journal.toPlainText(), settings=settings, extra=extra)
        except OSError as exc:
            self.diagnostic_status.setText("Export impossible : " + str(exc))
            return None
        self.diagnostic_status.setText(f"Diagnostic enregistré : {path.name}")
        self.log(f"Diagnostic exporté : {path.name}")
        if open_folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        return path

    def _show_version(self):
        channel = channel_key(self.update_channel.get())
        self.version_label.setText(__version__ + (" TEST" if channel == "test" else ""))

    def _channel_changed(self):
        self.save_settings(quiet=True)

    def _window_geometry(self):
        """Taille, position et écran de la fenêtre, une fois affichée ; sinon la valeur déjà enregistrée."""
        if not self.root.isVisible():
            return self.settings.get("window") if isinstance(self.settings.get("window"), str) else None
        return bytes(self.root.saveGeometry().toBase64()).decode("ascii")

    def _restore_window_geometry(self, value):
        """Qt replace la fenêtre sur un écran disponible si l'écran enregistré a disparu."""
        if not isinstance(value, str) or not value or len(value) > 4096:
            return False
        try:
            data = QByteArray.fromBase64(value.encode("ascii"))
        except (UnicodeEncodeError, ValueError):
            return False
        return bool(data) and self.root.restoreGeometry(data)

    def save_settings(self, quiet=False):
        config = {"ps5_ip": self.ps5_ip.get().strip(), "host": self.host.get().strip(),
                  "port": self.port.get(), "circuit": self.circuit.get(),
                  "connection_mode": self.connection_mode.get(), "relay_url": self.relay_url.get().strip(),
                  "relay_access": self.relay_access.get().strip(),
                  "rotation": self.rotation.get(), "local_car": self.local_car.get(),
                  "mirror_horizontal": self.mirror_horizontal.get(),
                  "show_corners": self.show_corners.get(),
                  "auto_updates": self.auto_updates.get(),
                  "update_channel": channel_key(self.update_channel.get()),
                  "race_format": self.race_format.get(),
                  "race_duration": self.race_duration.get().strip()[:8],
                  "invitation": self.invitation.get().strip(),
                  "sector_calibrations": self.sector_calibrations(),
                  "dashboard": self.dashboard.save_layout(),
                  "controls_collapsed": self.controls_collapsed}
        window = self._window_geometry()
        if window:
            config["window"] = window
        config.update({f"driver_{i}": name.get()[:32] for i, name in enumerate(self.names, 1)})
        try:
            path = self.config_file.with_suffix(".tmp")
            with open(path, "w", encoding="utf-8", opener=lambda p, f: os.open(p, f, 0o600)) as stream:
                json.dump(config, stream, ensure_ascii=False, indent=2)
            path.replace(self.config_file)
            if not quiet:
                self.log("Préférences enregistrées.")
        except OSError:
            self.log("Impossible d'enregistrer les préférences.")

    def open_sessions(self):
        path = self.data_dir / "sessions"
        path.mkdir(parents=True, exist_ok=True)
        if sys_platform_windows():
            os.startfile(str(path))
        else:
            messagebox.showinfo("Sessions", str(path), parent=self.root)

    def open_updates(self):
        if self._closing:
            return
        self.tabs.setCurrentWidget(self.updates)
        self.updates.check()

    def refresh_update_bar(self, now=None):
        """Bandeau de mise à jour prête et compte à rebours d'installation."""
        updates = self.updates
        if not getattr(updates, "auto_ready", False) or updates.installing or self._closing:
            self._update_deadline = None
            if not self.update_bar.isHidden():
                self.update_bar.hide()
            return
        if self.update_bar.isHidden():
            self.update_bar.show()
        version = updates.info.version if updates.info else "?"
        now = time.monotonic() if now is None else now
        if self._update_deferred:
            self._update_deadline = None
            self.update_message.setText(f"Version {version} prête · installation à la fermeture du logiciel.")
            self.update_later_button.hide()
            return
        if self.update_install_blocker() is not None:
            # Jamais pendant une course : on attend la fin de la capture.
            self._update_deadline = None
            self.update_message.setText(f"Version {version} prête · installation automatique dès l'arrêt "
                                        "de la capture et de la réception, ou à la fermeture.")
            return
        if self._update_deadline is None:
            self._update_deadline = now + UPDATE_COUNTDOWN_S
        remaining = self._update_deadline - now
        if remaining <= 0:
            self._update_deadline = None
            self.install_update_now()
            return
        self.update_message.setText(f"Version {version} prête · installation automatique dans "
                                    f"{int(remaining + .999)} s, puis le logiciel redémarre.")

    def install_update_now(self):
        if self.updates is not None and self.updates.install_auto(relaunch=True):
            self.update_message.setText("Installation de la mise à jour…")

    def defer_update(self):
        self._update_deferred = True
        self.refresh_update_bar()

    def remember_recording(self, pilot):
        if pilot is not None and getattr(pilot, "recording_active", False):
            if pilot not in self._retired_pilots:
                self._retired_pilots.append(pilot)

    def update_install_blocker(self):
        if self._closing:
            return "L'application est en cours de fermeture."
        if self.busy or self.catalog_busy:
            return "Attends la fin de l'action en cours avant l'installation."
        if self.hub is not None or self.relay_engineer is not None or self.local_trial is not None or (self.pilot and self.pilot.running):
            return "Arrête la capture et ferme la réception ingénieur avant d'installer la mise à jour."
        self._retired_pilots = [p for p in self._retired_pilots if getattr(p, "recording_active", False)]
        if getattr(self.pilot, "recording_active", False) or self._retired_pilots:
            return "Le fichier de session est encore en cours de fermeture. Patiente avant l'installation."
        if any(process.poll() is None for process in self.legacy_windows):
            return "Ferme l'interface historique avant l'installation."
        return None

    # --- Interface historique V4 (Tk), dans son propre processus ---------
    @staticmethod
    def legacy_command():
        if getattr(sys, "frozen", False):
            return [sys.executable, "--legacy"]
        launcher = Path(__file__).resolve().parent.parent / "racecontrol_app.py"
        return [sys.executable, str(launcher), "--legacy"]

    def open_legacy(self):
        if self._closing or (self.updates and self.updates.installing) or self.busy or self.catalog_busy or self.hub or self.relay_engineer or self.demo or (self.pilot and self.pilot.running):
            messagebox.showinfo("Interface historique", "Arrête les connexions et la démonstration avant d'ouvrir l'ancienne interface.", parent=self.root)
            return
        if any(process.poll() is None for process in self.legacy_windows):
            return
        try:
            process = subprocess.Popen(self.legacy_command())
        except OSError as exc:
            messagebox.showerror("Interface historique", str(exc), parent=self.root)
            return
        self.legacy_windows.append(process)
        self.log("Interface historique V4 ouverte ; le mur des stands revient à sa fermeture.")
        self.root.hide()

    def _check_legacy(self):
        if not self.legacy_windows:
            return
        running = [process for process in self.legacy_windows if process.poll() is None]
        if not running:
            self.legacy_windows = []
            self.root.show()

    def close(self):
        if self.closed:
            return
        if not self._closing and getattr(self.updates, "auto_ready", False):
            # Décidé avant la fermeture : une capture en cours empêche l'installation.
            self._install_on_exit = self.update_install_blocker() is None
        if not self._closing and not self.demo and any(s.lap_history for s in self.fleet.snapshots()):
            self.export_report(open_file=False)  # Fermeture en fin de course : rien n'est perdu.
        self._closing = True
        if self.updates is not None:
            self.updates.request_close()
            if self.updates.busy:
                QTimer.singleShot(100, self.close)
                return
        if self.busy or self.catalog_busy:
            self._bulk_cancel.set()
            QTimer.singleShot(200, self.close)
            return
        self.save_settings(quiet=True)
        self.closed = True
        self._timer.stop()
        for process in self.legacy_windows:
            if process.poll() is None:
                process.terminate()
        try:
            if self.local_trial:
                self.local_trial.stop()
            else:
                try:
                    if self.pilot:
                        self.pilot.stop()
                finally:
                    if self.hub:
                        self.hub.stop()
                    if self.relay_engineer:
                        self.relay_engineer.stop()
        finally:
            if self._install_on_exit and self.updates is not None:
                self.updates.install_on_exit()
            if self.calibration_window is not None:
                self.calibration_window.close()
            self.root.allow_close = True
            self.root.close()
            self.root.deleteLater()


def sys_platform_windows():
    return os.name == "nt"
