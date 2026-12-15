"""Ingénieur vocal : annonces parlées à partir de la télémétrie.

Deux modes : « pilote » (une voiture, tutoiement, annonce à chaque tour) et
« ingénieur » (quatre voitures, seulement les évènements importants pour ne
pas saturer l'écoute). Les règles ne font qu'annoncer des changements d'état
déjà affichés à l'écran ; elles ne décident jamais d'un arrêt.

Sous Windows, la synthèse vocale intégrée (System.Speech, sans dépendance)
est pilotée par un processus PowerShell unique qui lit les phrases sur son
entrée standard. Ailleurs, les phrases sont seulement journalisées.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import os
import subprocess
import threading
from typing import Callable

MODES = ("Désactivé", "Pilote (ma voiture)", "Ingénieur (toutes les voitures)")
MAX_QUEUE = 4
CLOCK_CALLS = (30 * 60, 15 * 60, 10 * 60, 5 * 60, 2 * 60, 60)

_POWERSHELL_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$v = $s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'fr*' } | Select-Object -First 1
if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }
$s.Rate = 1
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
while ($null -ne ($line = [Console]::In.ReadLine())) { if ($line.Trim()) { $s.Speak($line) } }
"""


def spoken_lap(ms: int | float | None) -> str:
    """« 1 minute 52 secondes 3 » : lisible par une synthèse vocale."""
    if ms is None or ms != ms or ms <= 0:
        return ""
    tenths = int(round(ms / 100))
    minutes, rest = divmod(tenths, 600)
    seconds, tenth = divmod(rest, 10)
    text = f"{seconds} secondes {tenth}" if tenth else f"{seconds} secondes"
    if minutes:
        prefix = f"{minutes} minute{'s' if minutes > 1 else ''}"
        text = prefix if not seconds and not tenth else f"{prefix} {text}"
    return text


def spoken_minutes(seconds: float) -> str:
    minutes = int(round(seconds / 60))
    return "dernière minute" if minutes <= 1 else f"{minutes} minutes restantes"


class SpeechOutput:
    """Synthèse Windows dans un processus dédié ; ne bloque jamais l'interface."""

    def __init__(self, log: Callable[[str], None] | None = None):
        self.log = log or (lambda _: None)
        self._process: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self.available = os.name == "nt"

    def say(self, text: str) -> bool:
        if not self.available:
            self.log("Ingénieur vocal : " + text)
            return False
        with self._lock:
            try:
                if self._process is None or self._process.poll() is not None:
                    self._process = subprocess.Popen(
                        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                         "-Command", _POWERSHELL_SCRIPT],
                        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                self._process.stdin.write((text.replace("\n", " ") + "\n").encode("utf-8"))
                self._process.stdin.flush()
                return True
            except OSError as exc:
                self.available = False
                self.log("Synthèse vocale indisponible : " + str(exc))
                return False

    def close(self) -> None:
        with self._lock:
            process, self._process = self._process, None
        if process is not None:
            try:
                process.stdin.close()
                process.terminate()
            except OSError:
                pass


@dataclass
class _CarMemory:
    seen: bool = False
    connected: bool = False
    fuel_band: int = 2          # 2 : > 20 %, 1 : < 20 %, 0 : < 10 %
    last_fuel: float | None = None
    insufficient: bool = False
    box_called_for: int | None = None
    laps: int = 0
    best_ms: int | None = None
    started: bool = False


@dataclass
class RaceEngineerVoice:
    """Transforme les instantanés de la flotte en annonces, sans répétition."""

    say: Callable[[str], object]
    mode: str = MODES[0]
    _cars: dict[int, _CarMemory] = field(default_factory=dict)
    _queue: deque = field(default_factory=lambda: deque(maxlen=MAX_QUEUE))
    _clock_called: set = field(default_factory=set)

    def reset(self) -> None:
        self._cars.clear()
        self._queue.clear()
        self._clock_called.clear()

    def set_mode(self, mode: str) -> None:
        if mode not in MODES:
            mode = MODES[0]
        if mode != self.mode:
            self.mode = mode
            self.reset()

    @property
    def enabled(self) -> bool:
        return self.mode != MODES[0]

    def observe(self, cars, names, *, remaining_s: float | None = None) -> list[str]:
        """Analyse les voitures suivies et prononce les nouvelles annonces."""
        if not self.enabled:
            return []
        pilot = self.mode == MODES[1]
        messages: list[str] = []
        for car in cars:
            messages.extend(self._car_messages(car, names[car.number - 1], pilot))
        if remaining_s is not None:
            for limit in CLOCK_CALLS:
                if remaining_s <= limit and limit not in self._clock_called:
                    self._clock_called.add(limit)
                    # Seuils déjà dépassés au démarrage du chrono : pas récités.
                    if remaining_s > limit - 30:
                        messages.append(spoken_minutes(limit).capitalize() + ".")
        else:
            self._clock_called.clear()
        for message in messages:
            self._queue.append(message)
        spoken = []
        while self._queue:
            text = self._queue.popleft()
            self.say(text)
            spoken.append(text)
        return spoken

    def _car_messages(self, car, name: str, pilot: bool) -> list[str]:
        memory = self._cars.setdefault(car.number, _CarMemory())
        who = "" if pilot else f"{name}, "
        out: list[str] = []
        if not car.has_data:
            return out
        if memory.seen and memory.connected and not car.connected:
            out.append(f"{who}signal perdu." if who else "Signal perdu.")
        memory.connected = car.connected
        first = not memory.seen
        memory.seen = True
        if not car.connected or car.activity_state in ("loading", "inactive"):
            return out
        # Carburant : seuils franchis une seule fois par relais.
        fuel = car.fuel_percent
        if fuel is not None:
            if memory.last_fuel is not None and fuel > memory.last_fuel + 5:
                memory.fuel_band, memory.insufficient, memory.box_called_for = 2, False, None
                if not first:
                    out.append(f"{who}ravitaillement détecté." if who else "Ravitaillement reçu.")
            band = 0 if fuel < 10 else 1 if fuel < 20 else 2
            if band < memory.fuel_band and not first:
                if band == 0:
                    out.append(f"{who}carburant critique, {fuel:.0f} pour cent.")
                else:
                    out.append(f"{who}carburant bas, {fuel:.0f} pour cent.")
            memory.fuel_band = min(memory.fuel_band, band) if not first else band
            memory.last_fuel = fuel
        # Plan d'arrêt.
        insufficient = "CARBURANT ESTIMÉ INSUFFISANT" in car.alerts
        if insufficient and not memory.insufficient and car.last_lap_before_stop:
            out.append(f"{who}il faudra ravitailler, au plus tard à la fin du tour {car.last_lap_before_stop}.")
        memory.insufficient = insufficient
        if (car.last_lap_before_stop and car.lap == car.last_lap_before_stop
                and memory.box_called_for != car.lap):
            memory.box_called_for = car.lap
            out.append(f"{who}rentre au stand à la fin de ce tour." if who else "Box, box. Rentre au stand à la fin de ce tour.")
        # Tours bouclés.
        laps = car.lap_history
        if len(laps) < memory.laps:
            memory.laps, memory.best_ms = 0, None
        for record in laps[memory.laps:]:
            if first:
                continue
            previous_best = memory.best_ms
            is_best = previous_best is not None and record.time_ms < previous_best
            if pilot:
                text = spoken_lap(record.time_ms)
                if is_best:
                    text = "Meilleur tour ! " + text
                if car.remaining_laps is not None and record is laps[-1]:
                    text += f". Carburant pour {car.remaining_laps:.0f} tours"
                out.append(text + ".")
            elif is_best:
                out.append(f"{name}, meilleur tour, {spoken_lap(record.time_ms)}.")
        if laps:
            memory.best_ms = min(r.time_ms for r in laps)
        memory.laps = len(laps)
        return out
