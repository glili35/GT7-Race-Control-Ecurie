"""Interface pilote et mur des stands, sur le même moteur de télémétrie."""
from __future__ import annotations

import ipaddress
import json
import math
import os
from pathlib import Path
import queue
import socket
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from racecontrol import __version__, demo as demo_data
from racecontrol.circuits import CircuitLibrary
from racecontrol.fleet import FleetMonitor
from racecontrol.race_plan import RaceClock
from racecontrol.laps_view import LapsPanel, lap_text, live_split_text
from racecontrol.telemetry_view import TelemetryPanel, engine_line
from racecontrol.runtime import PilotSession
from racecontrol import sectors as sector_data
from racecontrol import map_style
from racecontrol.transport import EngineerHub, check_invitation
from racecontrol.local_trial import LocalTrial
from racecontrol.track_matcher import TrackMatcher
from racecontrol.track_paths import TrackPaths
from racecontrol.update_ui import UpdatePanel
from racecontrol.relay_client import RelayEngineerSession, check_relay_invitation
from racecontrol.relay_trial import RelayLocalTrial

BG = "#0c1420"
PANEL = "#152233"
FG = "#ecf3fa"
MUTED = "#9db0c5"
FONT = "Segoe UI" if os.name == "nt" else "Helvetica"
COLORS = ("#38bdf8", "#c084fc", "#fbbf24", "#34d399")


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


class CarCard(tk.Frame):
    def __init__(self, parent, car):
        super().__init__(parent, bg=PANEL, padx=13, pady=5,
                         highlightthickness=1, highlightbackground="#25394e")
        self.car = car
        self.values = {}
        header = tk.Frame(self, bg=PANEL)
        header.pack(fill="x")
        tk.Label(header, text=f" {car:02d} ", bg=COLORS[car - 1], fg=BG,
                 font=(FONT, 13, "bold")).pack(side="left")
        self.name = tk.Label(header, text=f"PILOTE {car}", bg=PANEL, fg=FG,
                             font=(FONT, 11, "bold"))
        self.name.pack(side="left", padx=8)
        self.status = tk.Label(header, text="EN ATTENTE", bg=PANEL, fg=MUTED,
                               font=(FONT, 9))
        self.status.pack(side="right")
        # The bottom lines are packed before the middle block: when the window
        # is short, Tk shrinks the last packed widgets first, so the strategy
        # status and lap times stay readable instead of being clipped.
        self.alert = tk.Label(self, text="En attente de télémétrie", bg=PANEL, fg=MUTED,
                              anchor="w", font=(FONT, 9), wraplength=285)
        self.alert.pack(side="bottom", fill="x")
        self.times = tk.Label(self, text="DERNIER —  ·  MEILLEUR —", bg=PANEL, fg=MUTED,
                              anchor="w", font=(FONT, 9))
        self.times.pack(side="bottom", fill="x", pady=(3, 0))
        self.engine = tk.Label(self, text="", bg=PANEL, fg="#a5b4c8", anchor="w", font=(FONT, 9))
        self.engine.pack(side="bottom", fill="x", pady=(2, 0))
        line = tk.Frame(self, bg=PANEL)
        line.pack(fill="x", pady=(2, 0))
        self.speed = tk.Label(line, text="—", bg=PANEL, fg=FG,
                              font=(FONT, 26, "bold"))
        self.speed.pack(side="left")
        tk.Label(line, text="km/h", bg=PANEL, fg=MUTED, font=(FONT, 10)).pack(side="left", padx=5)
        race_info = tk.Frame(line, bg=PANEL)
        race_info.pack(side="right")
        self.gear = tk.Label(race_info, text="RAPPORT —", bg=PANEL, fg=MUTED,
                             anchor="e", font=(FONT, 11, "bold"))
        self.gear.pack(fill="x")
        self.race = tk.Label(race_info, text="TOUR —  ·  P—", bg=PANEL, fg=MUTED,
                             anchor="e", font=(FONT, 9))
        self.race.pack(fill="x")
        self.pedals = tk.Canvas(self, bg=PANEL, height=25, highlightthickness=0)
        self.pedals.pack(fill="x")
        details = tk.Frame(self, bg=PANEL)
        details.pack(fill="x")
        self.tyres = tk.Canvas(details, bg=PANEL, width=110, height=52, highlightthickness=0)
        self.tyres.pack(side="right")
        metrics = tk.Frame(details, bg=PANEL)
        metrics.pack(side="left", fill="both", expand=True)
        for key, title in (("fuel", "Carburant"), ("consumption", "Conso / tour"), ("range", "Autonomie")):
            row = tk.Frame(metrics, bg=PANEL)
            row.pack(fill="x", pady=0)
            tk.Label(row, text=title, bg=PANEL, fg=MUTED,
                     font=(FONT, 9)).pack(side="left")
            value = tk.Label(row, text="—", bg=PANEL, fg=FG, font=(FONT, 10, "bold"))
            value.pack(side="right", padx=6)
            self.values[key] = value

    def update_data(self, snapshot, name):
        s = snapshot
        self.name.config(text=name[:22])
        activity = getattr(s, "activity_state", "unknown")
        live_state = {"paused": "EN PAUSE", "loading": "CHARGEMENT", "inactive": "HORS PISTE"}.get(activity, "EN DIRECT")
        status = live_state if s.connected else ("SIGNAL PERDU" if s.has_data else "EN ATTENTE")
        color = ("#34d399" if activity in ("driving", "unknown") else "#fbbf24") if s.connected else ("#fb7185" if s.has_data else MUTED)
        self.status.config(text=status, fg=color)
        self.speed.config(text=number(s.speed_kmh))
        gear = "R" if s.current_gear == 0 else number(s.current_gear)
        self.gear.config(text=f"RAPPORT {gear}")
        total = number(s.total_laps)
        if s.total_laps == 0:
            total = "DURÉE" if s.race_remaining_s is not None else "LIBRE"
        gap = ""
        if s.connected and s.gap_laps:
            gap = f"  ·  +{s.gap_laps} T"
        elif s.connected and s.gap_laps == 0 and s.gap_s is not None and s.gap_s >= 0.05:
            gap = f"  ·  +{s.gap_s:.1f} s"
        self.race.config(text=f"TOUR {number(s.lap)} / {total}  ·  P{number(s.race_position)}{gap}")
        self.values["fuel"].config(text=number(s.fuel_percent, 1, " %"))
        self.values["consumption"].config(text=number(s.consumption_percent_per_lap, 2, " %"))
        self.values["range"].config(text=number(s.remaining_laps, 1, " tours"))
        times = f"DERNIER {lap_time(s.last_lap_ms)}  ·  MEILLEUR {lap_time(s.best_lap_ms)}"
        if s.connected and s.average_lap_ms:
            times += f"  ·  MOY {lap_text(s.average_lap_ms)}"
        self.times.config(text=times)
        alert = strategy_line(s)
        self.engine.config(text=engine_line(s) if s.connected else "")
        if s.connected and activity in ("loading", "inactive"):
            alert = "Chargement en cours" if activity == "loading" else "En attente du retour sur la piste"
        self.alert.config(text=alert, fg="#fbbf24" if s.alerts else MUTED)
        self.pedals.delete("all")
        width = max(80, self.pedals.winfo_width() - 44)
        for y, label, value, color in ((2, "ACC", s.throttle_percent, "#34d399"),
                                       (14, "FRE", s.brake_percent, "#fb7185")):
            self.pedals.create_text(0, y + 5, anchor="w", text=label, fill=MUTED, font=(FONT, 8))
            self.pedals.create_rectangle(33, y, 33 + width, y + 8, fill="#23364b", outline="")
            if value is not None:
                self.pedals.create_rectangle(33, y, 33 + width * max(0, min(100, value)) / 100,
                                             y + 8, fill=color, outline="")
        self.tyres.delete("all")
        self.tyres.create_rectangle(43, 8, 68, 44, outline="#52687d", width=2)
        tyres = s.tyre_temperatures or (None,) * 4
        for i, (x, y) in enumerate(((22, 9), (88, 9), (22, 43), (88, 43))):
            self.tyres.create_rectangle(x - 14, y - 8, x + 14, y + 8,
                                        fill=tyre_color(tyres[i]), outline="")
            self.tyres.create_text(x, y, text=number(tyres[i]), fill=BG,
                                   font=(FONT, 8, "bold"))


UPDATE_COUNTDOWN_S = 20
# Distance maximale entre une voiture et un repère pour l'associer à ce virage.
CORNER_RADIUS_M = 90.0
RACE_FORMATS = ("Au nombre de tours", "Durée fixe")


class RaceControlApp:
    def __init__(self, root, *, demo=False, auto_updates=None):
        self.root = root
        self.data_dir = profile_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.config_file = self.data_dir / "settings.json"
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
        self._auto_updates_supported = auto_updates
        self._update_deadline = None
        self._update_deferred = False
        self._install_on_exit = False
        root.title(f"GT7 Race Control Écurie · {__version__} Test")
        root.geometry("1440x940")
        root.minsize(1120, 800)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._styles()
        self.names = [tk.StringVar(value=str(self.settings.get(f"driver_{i}", f"PILOTE {i}"))) for i in range(1, 5)]
        self.circuit = tk.StringVar(value=self.settings.get("circuit", ""))
        self.host = tk.StringVar(value=self.settings.get("host", local_address()))
        self.port = tk.StringVar(value=str(self.settings.get("port", 8765)))
        mode = self.settings.get("connection_mode", "Connexion directe")
        if mode not in ("Connexion directe", "Relais hébergé"):
            mode = "Connexion directe"
        self.connection_mode = tk.StringVar(value=mode)
        self._previous_mode = mode
        self.relay_url = tk.StringVar(value=str(self.settings.get("relay_url", "")))
        self.relay_access = tk.StringVar(value=str(self.settings.get("relay_access", "")))
        self.trial_transport = tk.StringVar(value="Direct")
        self.slot = tk.StringVar(value="1")
        self.ps5_ip = tk.StringVar(value=self.settings.get("ps5_ip", ""))
        self.invitation = tk.StringVar(value=self.settings.get("invitation", ""))
        local_car = str(self.settings.get("local_car", 1))
        self.local_car = tk.StringVar(value=local_car if local_car in ("1", "2", "3", "4") else "1")
        self.record = tk.BooleanVar(value=True)
        rotation = str(self.settings.get("rotation", "0"))
        self.rotation = tk.StringVar(value=rotation if rotation in ("0", "90", "180", "270") else "0")
        mirror = self.settings.get("mirror_horizontal", True)
        self.mirror_horizontal = tk.BooleanVar(value=mirror if type(mirror) is bool else True)
        show_corners = self.settings.get("show_corners", True)
        self.show_corners = tk.BooleanVar(value=show_corners if type(show_corners) is bool else True)
        race_format = self.settings.get("race_format", "Au nombre de tours")
        self.race_format = tk.StringVar(value=race_format if race_format in RACE_FORMATS else RACE_FORMATS[0])
        duration = self.settings.get("race_duration", "60")
        self.race_duration = tk.StringVar(value=str(duration)[:8])
        self.race_resync = tk.StringVar(value="")
        self.race_status = tk.StringVar(value="Courses au nombre de tours : le total vient de GT7.")
        self.race_clock_text = tk.StringVar(value="")
        auto_updates_setting = self.settings.get("auto_updates", True)
        self.auto_updates = tk.BooleanVar(value=auto_updates_setting if type(auto_updates_setting) is bool else True)
        self.hub_status = tk.StringVar(value="Réception fermée")
        self.pilot_status = tk.StringVar(value="Prêt à connecter ta PS5")
        self.link_status = tk.StringVar(value="Transmission ingénieur inactive")
        self.circuit_status = tk.StringVar(value="Sélectionne le circuit de la séance")
        self.map_info = tk.StringVar(value=self.corner_info)
        self.recognition = tk.BooleanVar(value=False)
        self.recognition_status = tk.StringVar(value="Reconnaissance parmi les cartes disponibles")
        self.suggested = tk.StringVar(value="")
        self.connection_status = tk.StringVar(value="Invitation non vérifiée")
        self.trial_status = tk.StringVar(value="Un seul PC suffit pour vérifier la chaîne avec ta PS5.")
        self.summary = tk.StringVar(value="0 / 4 voitures connectées")
        self._build()
        if self.track_paths.error:
            self.log("Cartes embarquées indisponibles : " + self.track_paths.error)
        if self.circuit.get() in self.library.entrees:
            self.select_circuit()
        if demo:
            self.toggle_demo()
        self.updates.start_auto()
        self.root.after(100, self.tick)

    def _styles(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=FG, font=(FONT, 10))
        style.configure("TButton", background="#263c53", foreground=FG, padding=(12, 7), font=(FONT, 10))
        style.map("TButton", background=[("active", "#365673")])
        style.configure("TEntry", fieldbackground="#1d2d40", foreground=FG, insertcolor=FG, padding=5)
        style.configure("TCombobox", fieldbackground="#1d2d40", background="#263c53", foreground=FG, padding=4)
        style.map("TCombobox", fieldbackground=[("readonly", "#1d2d40")], foreground=[("readonly", FG)])
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background="#17283a", foreground=MUTED, padding=(20, 10))
        style.map("TNotebook.Tab", background=[("selected", "#263c53")], foreground=[("selected", FG)])
        style.configure("TCheckbutton", background=BG, foreground=FG)
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG,
                        rowheight=24, font=(FONT, 10), borderwidth=0)
        style.configure("Treeview.Heading", background="#263c53", foreground=FG,
                        font=(FONT, 10, "bold"), relief="flat")
        style.map("Treeview.Heading", background=[("active", "#365673")])
        style.configure("Vertical.TScrollbar", background="#263c53", troughcolor=PANEL, arrowcolor=FG)

    def _build(self):
        top = tk.Frame(self.root, bg=BG, padx=22, pady=14)
        top.pack(fill="x")
        tk.Label(top, text="GT7  /  RACE CONTROL ÉCURIE", bg=BG, fg=FG,
                 font=(FONT, 21, "bold")).pack(side="left")
        ttk.Button(top, text="Démonstration", command=self.toggle_demo).pack(side="right")
        ttk.Button(top, text="Mises à jour", command=self.open_updates).pack(side="right", padx=8)
        tk.Label(top, text=f"{__version__} TEST", bg=BG, fg=COLORS[0], font=(FONT, 10, "bold")).pack(side="right", padx=18)
        self.banner = tk.Label(self.root, text="", bg="#533b12", fg="#ffe2a3",
                               font=(FONT, 11, "bold"), pady=7)
        # Packed before the notebook so a short window never hides it.
        footer = self.footer = tk.Frame(self.root, bg=BG, padx=20, pady=7)
        footer.pack(side="bottom", fill="x")
        tk.Label(footer, textvariable=self.summary, bg=BG, fg=MUTED,
                 font=(FONT, 10)).pack(side="left")
        tk.Label(footer, text="Pneus : couleurs indicatives · Stratégie : estimation", bg=BG, fg=MUTED,
                 font=(FONT, 9)).pack(side="right")
        self.update_bar = tk.Frame(self.root, bg="#123a2c", padx=12, pady=5)
        self.update_message = tk.Label(self.update_bar, text="", bg="#123a2c", fg="#b9f6d6",
                                       font=(FONT, 10, "bold"), anchor="w")
        self.update_message.pack(side="left", fill="x", expand=True)
        self.update_later_button = ttk.Button(self.update_bar, text="À la fermeture",
                                              command=self.defer_update)
        self.update_later_button.pack(side="right")
        self.update_now_button = ttk.Button(self.update_bar, text="Installer maintenant",
                                            command=self.install_update_now)
        self.update_now_button.pack(side="right", padx=8)
        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=16)
        engineer, pilot, settings, journal = (ttk.Frame(self.tabs, padding=12) for _ in range(4))
        self.pilot_tab = pilot
        self.laps_panel = LapsPanel(self.tabs, sessions_dir=self.data_dir / "sessions", log=self.log,
                                    on_calibrate=self.open_sector_calibration)
        self.sector_info = self.laps_panel.sector_info
        self.telemetry_panel = TelemetryPanel(self.tabs)
        for frame, title in ((engineer, "Poste ingénieur"), (self.laps_panel, "Tours et écarts"),
                              (self.telemetry_panel, "Télémétrie GT7"),
                              (pilot, "Poste pilote"), (settings, "Équipe et affichage"),
                              (journal, "Diagnostic")):
            self.tabs.add(frame, text=title)
        self._engineer_controls(engineer)
        self._dashboard(engineer)
        self._pilot_controls(pilot)
        self._settings_controls(settings)
        self.journal = tk.Text(journal, bg=PANEL, fg=MUTED, insertbackground=FG,
                               font=("Consolas", 10), relief="flat", state="disabled", wrap="word")
        self.journal.pack(fill="both", expand=True)
        self.updates = UpdatePanel(self.tabs, data_dir=self.data_dir,
                                   can_install=self.update_install_blocker,
                                   on_installed=self.close, log=self.log,
                                   auto_enabled=self.auto_updates,
                                   auto_supported=self._auto_updates_supported)
        self.tabs.add(self.updates, text="Mises à jour")

    def _engineer_controls(self, parent):
        self.mode_controls = ttk.Frame(parent)
        self.mode_controls.pack(fill="x", pady=(0, 5))
        ttk.Label(self.mode_controls, text="Connexion de l'équipe").pack(side="left")
        modes = ttk.Combobox(self.mode_controls, textvariable=self.connection_mode,
                            values=("Connexion directe", "Relais hébergé"), width=21, state="readonly")
        modes.pack(side="left", padx=9)
        modes.bind("<<ComboboxSelected>>", lambda _: self.change_connection_mode())
        self.controls_collapsed = False
        self.collapse_button = ttk.Button(self.mode_controls, text="Réduire les réglages ▲",
                                          command=self.toggle_engineer_controls)
        self.collapse_button.pack(side="right")
        row = ttk.Frame(parent)
        self.direct_controls = row
        row.pack(fill="x", pady=(0, 5))
        ttk.Label(row, text="Adresse joignable par les pilotes").pack(side="left")
        ttk.Entry(row, textvariable=self.host, width=24).pack(side="left", padx=7)
        ttk.Label(row, text="Port").pack(side="left")
        ttk.Entry(row, textvariable=self.port, width=6).pack(side="left", padx=7)
        self.hub_button = ttk.Button(row, text="Ouvrir la réception", command=self.toggle_hub)
        self.hub_button.pack(side="left", padx=7)
        ttk.Label(row, textvariable=self.hub_status).pack(side="left", padx=8)
        self.relay_controls = ttk.Frame(parent)
        ttk.Label(self.relay_controls, text="Adresse du relais").pack(side="left")
        ttk.Entry(self.relay_controls, textvariable=self.relay_url, width=40).pack(side="left", padx=7)
        ttk.Label(self.relay_controls, text="Code d'accès ingénieur").pack(side="left")
        ttk.Entry(self.relay_controls, textvariable=self.relay_access, width=25, show="•").pack(side="left", padx=7)
        self.relay_button = ttk.Button(self.relay_controls, text="Connecter le relais", command=self.toggle_hub)
        self.relay_button.pack(side="left", padx=7)
        invites = ttk.Frame(parent)
        self.invite_controls = invites
        invites.pack(fill="x", pady=(0, 5))
        ttk.Label(invites, text="Invitation pour la voiture").pack(side="left")
        ttk.Combobox(invites, textvariable=self.slot, values=(1, 2, 3, 4), width=3,
                     state="readonly").pack(side="left", padx=7)
        ttk.Button(invites, text="Copier l'invitation", command=self.copy_invitation).pack(side="left")
        ttk.Button(invites, text="Renouveler l'accès", command=self.rotate_invitation).pack(side="left", padx=7)
        self.network_hint = ttk.Label(invites, text="", foreground=MUTED)
        self.network_hint.pack(side="left", padx=5)
        self.change_connection_mode(initial=True)
        circuit_row = ttk.Frame(parent)
        self.circuit_controls = circuit_row
        circuit_row.pack(fill="x", pady=(0, 5))
        ttk.Label(circuit_row, text="Circuit").pack(side="left")
        self.circuit_combo = ttk.Combobox(circuit_row, textvariable=self.circuit,
                                         values=self.library.noms, width=39, state="readonly")
        self.circuit_combo.pack(side="left", padx=7)
        self.circuit_combo.bind("<<ComboboxSelected>>", lambda _: self.select_circuit())
        self.download_circuit_button = ttk.Button(circuit_row, text="Tracé détaillé",
                                                 command=self.download_circuit, state="disabled")
        self.download_circuit_button.pack(side="left")
        count = sum(self.library.est_disponible(n) for n in self.library.noms)
        ttk.Button(circuit_row, text=f"Tracés détaillés ({count})", command=self.download_all_circuits).pack(side="left", padx=7)
        ttk.Label(circuit_row, textvariable=self.circuit_status, foreground=MUTED).pack(side="left", padx=10)
        recognition_row = ttk.Frame(parent)
        self.recognition_controls = recognition_row
        recognition_row.pack(fill="x", pady=(0, 6))
        ttk.Checkbutton(recognition_row, text="Reconnaître le circuit", variable=self.recognition,
                        command=self.toggle_matching).pack(side="left")
        self.suggestion_combo = ttk.Combobox(recognition_row, textvariable=self.suggested,
                                             values=(), width=29, state="readonly")
        self.suggestion_combo.pack(side="left", padx=8)
        ttk.Button(recognition_row, text="Appliquer", command=self.apply_suggestion).pack(side="left")
        ttk.Label(recognition_row, textvariable=self.recognition_status,
                  foreground=MUTED).pack(side="left", padx=10)
        race_row = ttk.Frame(parent)
        self.race_controls = race_row
        race_row.pack(fill="x", pady=(0, 6))
        ttk.Label(race_row, text="Course").pack(side="left")
        formats = ttk.Combobox(race_row, textvariable=self.race_format, values=RACE_FORMATS,
                               width=18, state="readonly")
        formats.pack(side="left", padx=7)
        formats.bind("<<ComboboxSelected>>", lambda _: self.race_format_changed())
        ttk.Label(race_row, text="Durée (min)").pack(side="left")
        self.duration_entry = ttk.Entry(race_row, textvariable=self.race_duration, width=6)
        self.duration_entry.pack(side="left", padx=7)
        self.clock_button = ttk.Button(race_row, text="Démarrer le chrono", command=self.toggle_race_clock)
        self.clock_button.pack(side="left")
        ttk.Label(race_row, text="Recaler sur").pack(side="left", padx=(12, 0))
        ttk.Entry(race_row, textvariable=self.race_resync, width=8).pack(side="left", padx=7)
        ttk.Button(race_row, text="Recaler", command=self.resync_race_clock).pack(side="left")
        ttk.Label(race_row, textvariable=self.race_status, foreground=MUTED).pack(side="left", padx=10)
        self.race_format_changed(initial=True)

    def _dashboard(self, parent):
        self.body = tk.Frame(parent, bg=BG)
        self.body.pack(fill="both", expand=True)
        self.body.columnconfigure(0, weight=1, minsize=290)
        self.body.columnconfigure(1, weight=2, minsize=390)
        self.body.columnconfigure(2, weight=1, minsize=290)
        for row in (0, 1):
            self.body.rowconfigure(row, weight=1)
        self.cards = {i: CarCard(self.body, i) for i in range(1, 5)}
        map_frame = tk.Frame(self.body, bg="#101d2b", highlightthickness=1,
                             highlightbackground="#25394e")
        map_frame.grid(row=0, column=1, rowspan=2, sticky="nsew", padx=10, pady=4)
        map_header = tk.Frame(map_frame, bg="#101d2b", padx=12, pady=10)
        map_header.pack(fill="x")
        tk.Label(map_header, text="CARTE DE LA SÉANCE", bg="#101d2b", fg=MUTED,
                 font=(FONT, 11, "bold")).pack(side="left")
        tk.Checkbutton(map_header, text="Virages", variable=self.show_corners,
                       command=self.map_orientation_changed, bg="#101d2b", fg=MUTED,
                       activebackground="#101d2b", activeforeground=FG,
                       selectcolor=PANEL, font=(FONT, 9)).pack(side="right")
        self.clock_label = tk.Label(map_header, textvariable=self.race_clock_text, bg="#101d2b",
                                    fg="#fbbf24", font=(FONT, 15, "bold"))
        self.clock_label.pack(side="right", padx=14)
        self.canvas = tk.Canvas(map_frame, bg="#101d2b", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.draw_track())
        tk.Label(map_frame, textvariable=self.map_info, bg="#101d2b", fg=MUTED,
                 font=(FONT, 9), wraplength=370, pady=5).pack(fill="x")
        tk.Label(map_frame, text="Les quatre pilotes doivent rouler sur le circuit sélectionné.",
                 bg="#101d2b", fg=MUTED, font=(FONT, 9), wraplength=370,
                 pady=10).pack(fill="x")

    def _pilot_controls(self, outer):
        self.pilot_map_info = tk.StringVar(value=self.corner_info)
        self.pilot_corner = tk.StringVar(value="")
        map_frame = tk.Frame(outer, bg="#101d2b", highlightthickness=1, highlightbackground="#25394e")
        map_frame.pack(side="right", fill="both", expand=True, padx=(16, 0))
        header = tk.Frame(map_frame, bg="#101d2b", padx=12, pady=8)
        header.pack(fill="x")
        tk.Label(header, text="CIRCUIT", bg="#101d2b", fg=MUTED, font=(FONT, 11, "bold")).pack(side="left")
        self.pilot_circuit_combo = ttk.Combobox(header, textvariable=self.circuit, values=self.library.noms,
                                                width=34, state="readonly")
        self.pilot_circuit_combo.pack(side="left", padx=8)
        self.pilot_circuit_combo.bind("<<ComboboxSelected>>", lambda _: self.select_circuit())
        tk.Label(map_frame, textvariable=self.pilot_corner, bg="#101d2b", fg="#fbbf24",
                 font=(FONT, 16, "bold"), anchor="w", padx=12).pack(fill="x")
        self.pilot_sector = tk.StringVar(value="")
        tk.Label(map_frame, textvariable=self.pilot_sector, bg="#101d2b", fg=FG,
                 font=(FONT, 12, "bold"), anchor="w", padx=12).pack(fill="x")
        self.pilot_canvas = tk.Canvas(map_frame, bg="#101d2b", highlightthickness=0, width=420)
        self.pilot_canvas.pack(fill="both", expand=True)
        self.pilot_canvas.bind("<Configure>", lambda _: self.draw_track(self.pilot_canvas))
        tk.Label(map_frame, textvariable=self.pilot_map_info, bg="#101d2b", fg=MUTED,
                 font=(FONT, 9), wraplength=420, pady=6).pack(fill="x")
        parent = ttk.Frame(outer)
        parent.pack(side="left", fill="y")
        ttk.Label(parent, text="TA PS5 → TON PC → LE POSTE INGÉNIEUR", font=(FONT, 18, "bold")).pack(anchor="w", pady=(8, 20))
        ttk.Label(parent, text="Connecte ce PC au même réseau que ta console et lance GT7 sur la piste.").pack(anchor="w", pady=5)
        grid = ttk.Frame(parent)
        grid.pack(fill="x", pady=20)
        for row, (label, var) in enumerate((("Adresse IPv4 de la PS5", self.ps5_ip),
                                            ("Invitation reçue de l'ingénieur", self.invitation))):
            ttk.Label(grid, text=label).grid(row=row, column=0, sticky="w", pady=10)
            ttk.Entry(grid, textvariable=var, width=46, show="" if row == 0 else "•").grid(row=row, column=1, sticky="ew", padx=20)
        grid.columnconfigure(1, weight=1)
        ttk.Label(parent, text="Adresse PS5 vide : recherche sur le réseau local. Invitation vide : essai local sans transmission.",
                  foreground=MUTED, wraplength=620).pack(anchor="w")
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=18)
        ttk.Label(row, text="Voiture dans l'aperçu local").pack(side="left")
        ttk.Combobox(row, textvariable=self.local_car, values=(1, 2, 3, 4), width=3,
                     state="readonly").pack(side="left", padx=12)
        ttk.Checkbutton(row, text="Enregistrer la télémétrie complète en CSV", variable=self.record).pack(side="left", padx=20)
        connection = ttk.Frame(parent)
        connection.pack(fill="x", pady=8)
        self.pilot_button = ttk.Button(connection, text="Connecter la PS5", command=self.toggle_pilot)
        self.pilot_button.pack(side="left")
        ttk.Button(connection, text="Vérifier l'invitation", command=self.test_connection).pack(side="left", padx=12)
        ttk.Label(parent, textvariable=self.connection_status, foreground=MUTED).pack(anchor="w", pady=4)
        ttk.Label(parent, textvariable=self.pilot_status, font=(FONT, 12)).pack(anchor="w", pady=15)
        ttk.Label(parent, textvariable=self.link_status, foreground=COLORS[0]).pack(anchor="w", pady=4)
        self.diagnostic = tk.StringVar(value="Aucun paquet reçu")
        ttk.Label(parent, textvariable=self.diagnostic, foreground=MUTED).pack(anchor="w", pady=4)
        ttk.Button(parent, text="Ouvrir le dossier des sessions", command=self.open_sessions).pack(anchor="w", pady=15)
        ttk.Separator(parent).pack(fill="x", pady=12)
        ttk.Label(parent, text="ESSAI COMPLET SUR UN SEUL PC", font=(FONT, 13, "bold")).pack(anchor="w", pady=6)
        ttk.Label(parent, text="Ta PS5 fournit les données. Elles traversent la liaison chiffrée avant d'arriver au mur des stands.",
                  foreground=MUTED, wraplength=620).pack(anchor="w", pady=5)
        trial_options = ttk.Frame(parent)
        trial_options.pack(fill="x", pady=5)
        ttk.Label(trial_options, text="Chemin à vérifier").pack(side="left")
        ttk.Combobox(trial_options, textvariable=self.trial_transport, values=("Direct", "Relais local"),
                     width=18, state="readonly").pack(side="left", padx=12)
        self.trial_button = ttk.Button(parent, text="Démarrer l'essai complet", command=self.toggle_local_trial)
        self.trial_button.pack(anchor="w", pady=7)
        ttk.Label(parent, textvariable=self.trial_status, foreground=COLORS[0]).pack(anchor="w", pady=5)
        ttk.Label(parent, text="Les invitations sont propres à chaque voiture. Le numéro reçu par l'ingénieur est fixé par son invitation.",
                  foreground=MUTED, wraplength=620).pack(anchor="w", pady=12)

    def _settings_controls(self, parent):
        ttk.Label(parent, text="TON ÉQUIPE", font=(FONT, 18, "bold")).pack(anchor="w", pady=(10, 20))
        for i, name in enumerate(self.names, 1):
            row = ttk.Frame(parent)
            row.pack(fill="x", pady=6)
            ttk.Label(row, text=f"Voiture {i:02d}", width=15).pack(side="left")
            ttk.Entry(row, textvariable=name, width=30).pack(side="left")
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=20)
        ttk.Label(row, text="Rotation de la carte").pack(side="left")
        combo = ttk.Combobox(row, textvariable=self.rotation, values=("0", "90", "180", "270"), width=5, state="readonly")
        combo.pack(side="left", padx=15)
        combo.bind("<<ComboboxSelected>>", lambda _: self.draw_track())
        ttk.Checkbutton(row, text="Miroir horizontal du tracé et des voitures",
                        variable=self.mirror_horizontal,
                        command=self.map_orientation_changed).pack(side="left", padx=15)
        ttk.Label(parent, text="L'affichage s'adapte aux voitures connectées : une de chaque côté à deux, deux de chaque côté à quatre.",
                  foreground=MUTED).pack(anchor="w", pady=8)
        ttk.Button(parent, text="Enregistrer mes préférences", command=self.save_settings).pack(anchor="w", pady=12)
        ttk.Button(parent, text="Ouvrir l'interface historique V4", command=self.open_legacy).pack(anchor="w", pady=(35, 5))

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
            self.hub_button.config(text="Fermer la réception")
            self.hub_status.set(f"Réception chiffrée ouverte · port {hub.port}")
            self.log("Réception ingénieur ouverte. Une invitation distincte est disponible pour chaque voiture.")
            self.save_settings(quiet=True)

        self.work(start, started)

    def _hub_stopped(self):
        self.hub = None
        self.fleet.reset()
        self.hub_button.config(text="Ouvrir la réception")
        self.hub_status.set("Réception fermée")

    def change_connection_mode(self, initial=False):
        if not initial and (self.busy or self.hub or self.relay_engineer or (self.pilot and self.pilot.running)):
            self.connection_mode.set(self._previous_mode)
            messagebox.showinfo("Connexion", "Arrête la connexion en cours avant de changer de mode.", parent=self.root)
            return
        self._previous_mode = self.connection_mode.get()
        if self.controls_collapsed:
            self.direct_controls.pack_forget()
            self.relay_controls.pack_forget()
        elif self.connection_mode.get() == "Relais hébergé":
            self.direct_controls.pack_forget()
            self.relay_controls.pack(after=self.mode_controls, fill="x", pady=(0, 5))
            self.network_hint.config(text="Relais à configurer · chaque poste s'y connecte depuis l'application.")
        else:
            self.relay_controls.pack_forget()
            self.direct_controls.pack(after=self.mode_controls, fill="x", pady=(0, 5))
            self.network_hint.config(text="À distance : cette adresse et ce port doivent être accessibles depuis Internet.")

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
                self.duration_entry.config(state="normal")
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
            self.clock_button.config(text="Démarrer le chrono")
            return
        remaining = clock.remaining(time.monotonic())
        if remaining is None:
            self.race_clock_text.set(f"DURÉE {clock_text(clock.duration_s)}")
            self.race_status.set("Le chrono démarre au passage du tour 1, ou avec le bouton.")
            self.clock_button.config(text="Démarrer le chrono")
        else:
            self.race_clock_text.set(f"RESTE {clock_text(remaining)}")
            self.race_status.set("Chrono en cours · recale-le sur l'affichage GT7 si besoin.")
            self.clock_button.config(text="Arrêter le chrono")

    def toggle_engineer_controls(self):
        """Give the pit wall the full height once the session is configured."""
        self.controls_collapsed = not self.controls_collapsed
        rows = (self.invite_controls, self.circuit_controls, self.recognition_controls, self.race_controls)
        if self.controls_collapsed:
            for row in rows:
                row.pack_forget()
            self.change_connection_mode(initial=True)
            self.collapse_button.config(text="Afficher les réglages ▼")
        else:
            self.change_connection_mode(initial=True)
            previous = self.direct_controls if self.direct_controls.winfo_manager() else self.relay_controls
            for row, pady in zip(rows, ((0, 5), (0, 5), (0, 6), (0, 6))):
                row.pack(after=previous, fill="x", pady=pady)
                previous = row
            self.collapse_button.config(text="Réduire les réglages ▲")

    def relay_message(self, text):
        self.log(text)
        self.post("relay_message", text)

    def start_relay_engineer(self):
        url, access = self.relay_url.get().strip(), self.relay_access.get().strip()
        if not url:
            messagebox.showinfo("Relais", "Renseigne l'adresse du relais de l'équipe. Pour un essai sur ce PC, utilise Relais local dans Poste pilote.", parent=self.root)
            return
        self.fleet.reset()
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
            self.relay_button.config(text="Déconnecter le relais")
            self.hub_status.set("Relais connecté · invitations prêtes")
            self.network_hint.config(text="Relais connecté · copie une invitation distincte pour chaque voiture.")
            self.save_settings(quiet=True)

        self.work(start, started)

    def _relay_stopped(self):
        self.relay_engineer = None
        self.relay_button.config(text="Connecter le relais")
        self.fleet.reset()
        self.hub_status.set("Relais déconnecté")
        self.network_hint.config(text="Relais déconnecté")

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
            self.root.clipboard_clear()
            self.root.clipboard_append(invite)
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
                self.root.clipboard_clear()
                self.root.clipboard_append(invite)
                self.network_hint.config(text=f"Nouvelle invitation voiture {car} copiée · l'ancienne est révoquée.")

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
            pilot = PilotSession(fleet, self.data_dir, car_number=car, on_status=self.pilot_message)
            pilot.start(ip or None, invitation=invitation, record=record)
            return pilot

        def started(pilot):
            self.pilot = pilot
            self.pilot_button.config(text="Arrêter la connexion")
            self.pilot_status.set("À l'écoute de la PS5 · démarre le roulage dans GT7")
            if not invitation:
                self.link_status.set("Essai local · aucune transmission à l'ingénieur")
            self.save_settings(quiet=True)

        self.work(start, started)

    def _pilot_stopped(self):
        self.fleet.reset()
        self.pilot_button.config(text="Connecter la PS5")
        self.pilot_status.set("Connexion arrêtée · session CSV fermée")
        self.link_status.set("Transmission ingénieur arrêtée")

    def _validated_ps5_ip(self):
        value = self.ps5_ip.get().strip()
        if value:
            ipaddress.IPv4Address(value)
        return value or None

    def test_connection(self):
        if self.busy:
            return
        invitation = self.invitation.get().strip()
        self.connection_status.set("Vérification de la liaison chiffrée…")

        def checked(result):
            self.connection_status.set(result.message)
            self.log("Vérification de l'invitation : " + result.message)

        checker = check_relay_invitation if invitation.startswith("gt7relay://") else check_invitation
        self.work(lambda: checker(invitation), checked)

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
                self.banner.pack_forget()
                self.trial_button.config(text="Démarrer l'essai complet")
                self.relay_button.config(text="Connecter le relais")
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
            trial = factory(fleet, self.data_dir, car_number=car, on_status=self.pilot_message)
            trial.start(ip, record=record)
            return trial

        def started(trial):
            self.local_trial = trial
            self.pilot, self.hub = trial.pilot, trial.hub
            self.trial_button.config(text="Arrêter l'essai complet")
            self.pilot_button.config(text="Arrêter l'essai complet")
            self.hub_button.config(text="Arrêter l'essai complet")
            self.relay_button.config(text="Arrêter l'essai complet")
            self.hub_status.set("Essai sur ce PC · réception locale chiffrée")
            self.pilot_status.set("À l'écoute de ta PS5")
            self.trial_status.set("Lance le roulage : le mur des stands attend les données reçues par la liaison chiffrée.")
            self.banner.config(text=("ESSAI RELAIS LOCAL · VRAIE PS5 · AUCUN HÉBERGEMENT DISTANT" if relay_trial
                                     else "ESSAI LOCAL · VRAIE PS5 · TRANSMISSION CHIFFRÉE SUR CE PC"))
            self.banner.pack(before=self.tabs, fill="x", padx=16, pady=(0, 8))
            self.save_settings(quiet=True)

        self.work(start, started)

    def _new_fleet(self):
        fleet = FleetMonitor(race_clock=self.race_clock)
        fleet.set_sector_layout(self.sector_layout)
        return fleet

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
        window = tk.Toplevel(self.root)
        window.title("Caler les secteurs sur GT7")
        window.configure(bg=BG)
        window.transient(self.root)
        frame = ttk.Frame(window, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="CALER LES SECTEURS SUR CEUX DE GT7", font=(FONT, 14, "bold")).pack(anchor="w")
        ttk.Label(frame, wraplength=560, foreground=MUTED, justify="left", text=(
            "GT7 n'envoie pas ses secteurs dans la télémétrie, et leur nombre change selon le circuit "
            "(deux à BB Raceway, par exemple). Après un tour complet, lis les temps de secteur de ce "
            "tour dans le jeu : multi-affichage « Session Best » pendant la course, ou écran "
            "« Driving Data » à la fin d'un contre-la-montre. Saisis-les tous, dans l'ordre. "
            "Le logiciel place les limites là où se trouvait la voiture à ces instants.")).pack(anchor="w", pady=(6, 12))
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text="Voiture du tour", width=18).pack(side="left")
        car = tk.StringVar(value=self.local_car.get() if self.pilot and self.pilot.running else "1")
        ttk.Combobox(row, textvariable=car, values=["1", "2", "3", "4"], width=4, state="readonly").pack(side="left")
        last = tk.StringVar()

        def refresh(*_):
            trace, lap, lap_ms = self.fleet.last_lap_trace(int(car.get()))
            last.set("Aucun tour complet enregistré pour cette voiture." if not trace else
                     f"Dernier tour enregistré : tour {lap}" + (f" en {lap_text(lap_ms)}" if lap_ms else ""))
        car.trace_add("write", refresh)
        refresh()
        ttk.Label(frame, textvariable=last, foreground=MUTED).pack(anchor="w", pady=(2, 8))
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text="Temps de secteur GT7", width=18).pack(side="left")
        times = tk.StringVar()
        entry = ttk.Entry(row, textvariable=times, width=36)
        entry.pack(side="left")
        ttk.Label(frame, text="Exemple : 29.540 25.036   ou   0'31.204 ; 0'42.118 ; 0'28.930",
                  foreground=MUTED).pack(anchor="w")
        expected = sector_data.expected_count(self.circuit_identifier(), self.sector_library)
        if expected:
            ttk.Label(frame, text=f"Sur ce circuit, GT7 affiche {expected} temps de secteur.",
                      font=(FONT, 10, "bold")).pack(anchor="w", pady=(4, 0))
        status = tk.StringVar(value=self.sector_info.get())
        ttk.Label(frame, textvariable=status, wraplength=560).pack(anchor="w", pady=(10, 6))

        def apply():
            try:
                status.set(self.calibrate_sectors(int(car.get()), times.get()))
            except ValueError as exc:
                status.set(str(exc))

        def reset():
            self.reset_sector_calibration()
            status.set(self.sector_info.get())
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(buttons, text="Caler", command=apply).pack(side="left")
        ttk.Button(buttons, text="Revenir aux secteurs embarqués", command=reset).pack(side="left", padx=8)
        ttk.Button(buttons, text="Fermer", command=window.destroy).pack(side="right")
        entry.focus_set()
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
            self.banner.config(text="DÉMONSTRATION · QUATRE VOITURES SIMULÉES · AUCUNE PS5 CONNECTÉE")
            self.banner.pack(before=self.tabs, fill="x", padx=16, pady=(0, 8))
            self.points = demo_data.circuit_points()
            self.reference_line = tuple((x, z) for x, z, _ in self.points)
            self.centerline = ()
            self.corners = ()
            self.corner_info = "Démonstration · aucune numérotation de circuit réel."
            self.map_info.set(self.corner_info)
            self.pilot_map_info.set(self.corner_info)
            self.circuit_status.set("Circuit fictif de démonstration")
            self.apply_sector_layout()
        else:
            self.banner.pack_forget()
            self.select_circuit()
        self.circuit_combo.config(state="disabled" if self.demo else "readonly")
        if self.demo:
            self.download_circuit_button.config(state="disabled")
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
        self.download_circuit_button.config(state="normal" if detailed else "disabled")
        self.map_info.set(self.corner_info)
        self.pilot_map_info.set(self.corner_info)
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
        self.suggestion_combo.config(values=())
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
            self.suggestion_combo.config(values=())
            self.recognition_status.set("Reconnaissance désactivée")
            return
        if self.demo:
            self.recognition_status.set("La reconnaissance utilise les données réelles, hors démonstration")
            return
        if self.busy:
            self.root.after(300, self.toggle_matching)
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
        self.suggestion_combo.config(values=())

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
        self.suggestion_combo.config(values=candidates)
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
        """Dessine le circuit sur la carte ingénieur, et sur la carte pilote."""
        if self.closed:
            return
        if canvas is None:
            self.draw_track(self.canvas)
            if getattr(self, "pilot_canvas", None) is not None:
                self.draw_track(self.pilot_canvas)
            return
        for tag in ("track", "track-outline", "sector-line", "sector-mark", "finish", "legend", "corners", "cars"):
            canvas.delete(tag)
        self._set_transform(canvas, None)
        w, h = canvas.winfo_width(), canvas.winfo_height()
        coordinates = ([(x, z) for x, z, _ in self.points] if self.points else self.centerline)
        if not coordinates or w < 20 or h < 20:
            canvas.create_text(max(140, w / 2), max(80, h / 2),
                                     text="Sélectionne le circuit de la séance.\nLes tracés détaillés se téléchargent si disponibles.",
                                     fill=MUTED, justify="center", font=(FONT, 11), tags="track")
            return
        rotated = [self._rotate(x, z) for x, z in coordinates]
        xs, zs = zip(*rotated)
        xmin, xmax, zmin, zmax = min(xs), max(xs), min(zs), max(zs)
        scale = min((w - 54) / max(1, xmax - xmin), (h - 54) / max(1, zmax - zmin))
        cx, cz = (xmin + xmax) / 2, (zmin + zmax) / 2
        transform = lambda x, z: (w / 2 + (x - cx) * scale, h / 2 - (z - cz) * scale)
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
        last = getattr(self, "_drawn_cars", {}).get(str(canvas))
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
        if not hasattr(self, "_sector_marks"):
            self._sector_marks = {}
        self._sector_marks[str(canvas)] = marks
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
        if canvas is self.canvas:
            self.transform = transform
        else:
            self.pilot_transform = transform

    def _transform_for(self, canvas):
        return self.transform if canvas is self.canvas else getattr(self, "pilot_transform", None)

    def draw_corners(self, width, height, canvas=None):
        canvas = self.canvas if canvas is None else canvas
        transform = self._transform_for(canvas)
        info = self.map_info if canvas is self.canvas else self.pilot_map_info
        if not self.show_corners.get() or transform is None:
            return
        placed = list(getattr(self, "_sector_marks", {}).get(str(canvas), ()))
        radius = 10
        runs = self.current_sector_runs()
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
                    if radius + 3 <= lx <= width - radius - 3 and radius + 3 <= ly <= height - radius - 3:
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

    def update_pilot_map(self, cars):
        local = int(self.local_car.get())
        if self.pilot and self.pilot.running:
            local = self.pilot.car_number
            cars = getattr(self.pilot, "fleet", self.fleet).snapshots()
        if self.tabs.select() == str(self.pilot_tab):
            self.draw_cars(cars, self.pilot_canvas, highlight=local)
        car = cars[local - 1]
        state = getattr(car, "sectors", None)
        if car.connected and state is not None and state.count and state.current:
            split = live_split_text(state)
            self.pilot_sector.set(f"SECTEUR {state.current} / {state.count}" + ("" if split == "—" else "   ·   " + split))
        else:
            self.pilot_sector.set("")
        corner = self.nearest_corner(car.position_x, car.position_z) if car.connected else None
        if corner is None:
            self.pilot_corner.set("")
        else:
            self.pilot_corner.set(f"VIRAGE {corner.text}" + (f" · {corner.name}" if corner.name and
                                                              corner.name != f"Turn {corner.n}" else ""))

    def nearest_corner(self, x, z, limit_m=CORNER_RADIUS_M):
        """Repère de virage documenté le plus proche d'une position, s'il est assez près."""
        if x is None or z is None or not self.corners:
            return None
        corner = min(self.corners, key=lambda c: (c.x - x) ** 2 + (c.z - z) ** 2)
        return corner if math.hypot(corner.x - x, corner.z - z) <= limit_m else None

    def draw_cars(self, cars, canvas=None, highlight=None):
        canvas = self.canvas if canvas is None else canvas
        canvas.delete("cars")
        if not hasattr(self, "_drawn_cars"):
            self._drawn_cars = {}
        self._drawn_cars[str(canvas)] = (cars, highlight)
        transform = self._transform_for(canvas)
        if transform is None:
            return
        for s in cars:
            if not s.connected or s.position_x is None or s.position_z is None:
                continue
            x, y = transform(*self._rotate(s.position_x, s.position_z))
            if not (0 <= x <= canvas.winfo_width() and 0 <= y <= canvas.winfo_height()):
                continue
            size = 16 if s.number == highlight else 13
            canvas.create_oval(x - size, y - size, x + size, y + size,
                               fill=COLORS[s.number - 1], outline=FG if s.number == highlight else BG,
                               width=3 if s.number == highlight else 2, tags="cars")
            canvas.create_text(x, y, text=str(s.number), fill=BG,
                               font=(FONT, 10, "bold"), tags="cars")

    def update_layout(self, cars):
        shown = [s.number for s in cars if s.connected or s.has_data]
        if not shown:
            shown = [1, 2, 3, 4]
        key = tuple(shown)
        if self.layout_key == key:
            return
        self.layout_key = key
        for card in self.cards.values():
            card.grid_forget()
        positions = ((0, 0), (0, 2), (1, 0), (1, 2))
        for i, car in enumerate(shown):
            row, col = positions[i]
            self.cards[car].grid(row=row, column=col, sticky="nsew", pady=4)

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
                self.network_hint.config(text=value)
            elif kind == "circuit_progress":
                self.circuit_status.set(value)
            elif kind == "log":
                self.journal.config(state="normal")
                self.journal.insert("end", time.strftime("%H:%M:%S") + "  " + value + "\n")
                if int(self.journal.index("end-1c").split(".")[0]) > 350:
                    self.journal.delete("1.0", "40.0")
                self.journal.see("end")
                self.journal.config(state="disabled")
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
        if self.tabs.select() == str(self.telemetry_panel):
            self.telemetry_panel.update_data(cars, names)
        self.refresh_race_clock()
        self.draw_cars(cars)
        self.update_pilot_map(cars)
        self.update_recognition(cars)
        connected = sum(s.connected for s in cars)
        self.summary.set(f"{connected} / 4 voitures {'simulées' if self.demo else 'connectées'}")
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
        self.root.after(100, self.tick)

    def save_settings(self, quiet=False):
        config = {"ps5_ip": self.ps5_ip.get().strip(), "host": self.host.get().strip(),
                  "port": self.port.get(), "circuit": self.circuit.get(),
                  "connection_mode": self.connection_mode.get(), "relay_url": self.relay_url.get().strip(),
                  "relay_access": self.relay_access.get().strip(),
                  "rotation": self.rotation.get(), "local_car": self.local_car.get(),
                  "mirror_horizontal": self.mirror_horizontal.get(),
                  "show_corners": self.show_corners.get(),
                  "auto_updates": self.auto_updates.get(),
                  "race_format": self.race_format.get(),
                  "race_duration": self.race_duration.get().strip()[:8],
                  "invitation": self.invitation.get().strip(),
                  "sector_calibrations": self.sector_calibrations()}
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
        self.tabs.select(self.updates)
        self.updates.check()

    def refresh_update_bar(self, now=None):
        """Bandeau de mise à jour prête et compte à rebours d'installation."""
        updates = self.updates
        if not getattr(updates, "auto_ready", False) or updates.installing or self._closing:
            self._update_deadline = None
            if self.update_bar.winfo_manager():
                self.update_bar.pack_forget()
            return
        if not self.update_bar.winfo_manager():
            self.update_bar.pack(before=self.tabs, fill="x", padx=16, pady=(0, 8))
        version = updates.info.version if updates.info else "?"
        now = time.monotonic() if now is None else now
        if self._update_deferred:
            self._update_deadline = None
            self.update_message.config(text=f"Version {version} prête · installation à la fermeture du logiciel.")
            self.update_later_button.pack_forget()
            return
        if self.update_install_blocker() is not None:
            # Jamais pendant une course : on attend la fin de la capture.
            self._update_deadline = None
            self.update_message.config(text=f"Version {version} prête · installation automatique dès l'arrêt "
                                            "de la capture et de la réception, ou à la fermeture.")
            return
        if self._update_deadline is None:
            self._update_deadline = now + UPDATE_COUNTDOWN_S
        remaining = self._update_deadline - now
        if remaining <= 0:
            self._update_deadline = None
            self.install_update_now()
            return
        self.update_message.config(text=f"Version {version} prête · installation automatique dans "
                                        f"{int(remaining + .999)} s, puis le logiciel redémarre.")

    def install_update_now(self):
        if self.updates is not None and self.updates.install_auto(relaunch=True):
            self.update_message.config(text="Installation de la mise à jour…")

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
        for window, _ in self.legacy_windows:
            try:
                if window.winfo_exists():
                    return "Ferme l'interface historique avant l'installation."
            except tk.TclError:
                pass
        return None

    def open_legacy(self):
        if self._closing or (self.updates and self.updates.installing) or self.busy or self.catalog_busy or self.hub or self.relay_engineer or self.demo or (self.pilot and self.pilot.running):
            messagebox.showinfo("Interface historique", "Arrête les connexions et la démonstration avant d'ouvrir l'ancienne interface.", parent=self.root)
            return
        from race_control_live_V4_INTERFACE import RaceControlLive
        window = tk.Toplevel(self.root)
        app = RaceControlLive(window)
        self.legacy_windows.append((window, app))
        self.root.withdraw()

        def return_to_app():
            app.fermer_application()
            self.root.deiconify()

        window.protocol("WM_DELETE_WINDOW", return_to_app)

    def close(self):
        if self.closed:
            return
        if not self._closing and getattr(self.updates, "auto_ready", False):
            # Décidé avant la fermeture : une capture en cours empêche l'installation.
            self._install_on_exit = self.update_install_blocker() is None
        self._closing = True
        if self.updates is not None:
            self.updates.request_close()
            if self.updates.busy:
                self.root.after(100, self.close)
                return
        if self.busy or self.catalog_busy:
            self._bulk_cancel.set()
            self.root.after(200, self.close)
            return
        self.save_settings(quiet=True)
        self.closed = True
        for window, app in self.legacy_windows:
            try:
                if window.winfo_exists():
                    app.fermer_application()
            except tk.TclError:
                pass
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
            self.root.destroy()


def sys_platform_windows():
    return os.name == "nt"
