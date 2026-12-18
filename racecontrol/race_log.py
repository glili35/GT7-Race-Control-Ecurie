"""Analyse de séance côté ingénieur : arrêts au stand, relais, événements, virages.

Tout est déduit des mesures GT7 déjà reçues (environ 10 par seconde et par
voiture). GT7 ne transmet ni l'entrée aux stands, ni la surface sous les
roues : les arrêts sont reconnus quand le carburant remonte voiture arrêtée,
une sortie de piste quand la voiture s'écarte nettement de la trajectoire de
référence du circuit. Ces déductions sont présentées comme « probables ».
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
from statistics import median
import time
from typing import Any, Sequence

from .strategy import activity_state, finite_number, fuel_value, integer

# Arrêt : voiture immobile, puis repartie.
STOP_SPEED_KMH = 3.0
MOVE_SPEED_KMH = 8.0
MIN_REFUEL_PERCENT = 1.0
TYRE_CHANGE_DROP_C = 15.0
SLOW_LAP_FACTOR = 1.03
# Incidents (seuils prudents : un virage serré reste sous 1,2 rad/s).
SPIN_YAW_RATE = 2.2
SPIN_MIN_SPEED = 25.0
LOCKUP_SLIP = -0.25
WHEELSPIN_SLIP = 0.25
OFF_TRACK_M = 20.0
OFF_TRACK_MIN_SPEED = 40.0
INCIDENT_SAMPLES = 2
OFF_TRACK_SAMPLES = 5
EVENT_COOLDOWN_S = 6.0
MAX_EVENTS = 2000
# Virages.
CORNER_RADIUS_M = 70.0
BRAKE_ON = 15.0
BRAKE_OFF = 5.0
BRAKE_MEMORY_S = 8.0
MAX_PASSES_PER_CORNER = 60

EVENT_LABELS = {
    "pit": "Arrêt au stand", "best_lap": "Meilleur tour", "team_best": "Meilleur tour de l'équipe",
    "spin": "Tête-à-queue probable", "off_track": "Sortie de piste probable",
    "lockup": "Blocage de roue", "wheelspin": "Patinage",
}


@dataclass(frozen=True)
class PitStop:
    car: int
    number: int
    lap: int | None
    wall: float
    duration_s: float
    fuel_added_percent: float | None
    tyres_changed: bool
    lost_s: float | None = None
    lost_settled: bool = False   # True : calcul terminé (lost_s None = inconnu).


@dataclass(frozen=True)
class Stint:
    car: int
    number: int
    start_lap: int | None
    end_lap: int | None          # None : relais en cours.
    laps: int
    best_ms: int | None
    average_ms: float | None
    fuel_used_percent: float | None
    duration_s: float


@dataclass(frozen=True)
class RaceEvent:
    wall: float
    car: int
    kind: str
    lap: int | None
    text: str
    corner: int | None = None

    @property
    def label(self) -> str:
        return EVENT_LABELS.get(self.kind, self.kind)


@dataclass(frozen=True)
class CornerPass:
    corner: int
    lap: int | None
    entry_kmh: float
    min_kmh: float
    exit_kmh: float
    brake_m: float | None


def format_ms(value: float | None) -> str:
    if value is None:
        return "—"
    minutes, seconds = divmod(value / 1000.0, 60)
    return f"{int(minutes)}:{seconds:06.3f}"


def _fuel_percent(t: Any) -> float | None:
    fuel = fuel_value(t)
    capacity = finite_number(getattr(t, "fuel_capacity", None))
    if fuel is None or capacity is None or capacity <= 0 or not 0 <= fuel <= capacity * 1.01:
        return None
    return fuel / capacity * 100.0


def _mean_tyre(t: Any) -> float | None:
    values = getattr(t, "tyre_temperatures", None)
    if not isinstance(values, (list, tuple)) or len(values) != 4:
        return None
    numbers = [finite_number(v) for v in values]
    return None if any(v is None for v in numbers) else sum(numbers) / 4


def _slips(t: Any, speed: float) -> tuple[float | None, ...] | None:
    wheels, radii = getattr(t, "wheel_angular_speeds", None), getattr(t, "tyre_radii", None)
    if speed <= 20 or not isinstance(wheels, (list, tuple)) or not isinstance(radii, (list, tuple)):
        return None
    if len(wheels) != 4 or len(radii) != 4:
        return None
    result = []
    for w, r in zip(wheels, radii):
        w, r = finite_number(w), finite_number(r)
        result.append(None if w is None or r is None or r <= 0 else abs(w) * r * 3.6 / speed - 1.0)
    return tuple(result)


class TrackReference:
    """Trajectoire de référence (coordonnées GT7) et repères de virage numérotés."""

    def __init__(self, line: Sequence[Sequence[float]] = (), corners: Sequence[Any] = ()):
        points = []
        for p in line or ():
            try:
                x, z = float(p[0]), float(p[-1] if len(p) == 2 else p[1])
            except (TypeError, ValueError, IndexError):
                continue
            if math.isfinite(x) and math.isfinite(z):
                points.append((x, z))
        self.line = tuple(points)
        self.corners = tuple((int(c.n), float(c.x), float(c.z)) for c in corners or ()
                             if math.isfinite(getattr(c, "x", math.nan)) and math.isfinite(getattr(c, "z", math.nan)))
        # Index grossier : on ne garde qu'un point sur quatre pour la recherche initiale.
        self._coarse = self.line[::4]

    def distance_to_line(self, x: float, z: float) -> float | None:
        if len(self.line) < 2:
            return None
        best_i = min(range(len(self._coarse)), key=lambda i: (self._coarse[i][0] - x) ** 2 + (self._coarse[i][1] - z) ** 2)
        centre = best_i * 4
        lo, hi = max(0, centre - 8), min(len(self.line) - 1, centre + 8)
        best = math.inf
        for i in range(lo, hi):
            (ax, az), (bx, bz) = self.line[i], self.line[i + 1]
            dx, dz = bx - ax, bz - az
            length = dx * dx + dz * dz
            u = 0.0 if length == 0 else max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / length))
            best = min(best, math.hypot(ax + u * dx - x, az + u * dz - z))
        return best

    def nearest_corner(self, x: float, z: float, radius: float = CORNER_RADIUS_M):
        best, best_d = None, radius
        for n, cx, cz in self.corners:
            d = math.hypot(cx - x, cz - z)
            if d <= best_d:
                best, best_d = (n, cx, cz), d
        return best


class CarAnalysis:
    """Analyse d'une voiture ; l'appelant (FleetMonitor) assure la synchronisation."""

    def __init__(self, car: int):
        self.car = car
        self.pit_stops: list[PitStop] = []
        self.stints: list[Stint] = []
        self.corner_passes: dict[int, deque[CornerPass]] = {}
        self._stop_started: float | None = None
        self._stop_fuel: float | None = None
        self._stop_fuel_max: float | None = None
        self._stop_tyre: float | None = None
        self._stop_tyre_min: float | None = None
        self._stop_lap: int | None = None
        self._pending_loss: list[int] = []
        self._stint_start: tuple[float, int | None, float | None] | None = None
        self._last_fuel: float | None = None
        self._last_seen: float | None = None
        self._counters: dict[str, int] = {}
        self._last_event: dict[str, float] = {}
        self._corner: tuple[int, float, float] | None = None
        self._corner_entry = self._corner_min = 0.0
        self._corner_lap: int | None = None
        self._brake_down = True
        self._brake_onset: tuple[float, float, float] | None = None
        self._corner_brake: float | None = None
        self.stationary = False

    # --- relais -------------------------------------------------------
    def current_stint(self, now: float, laps) -> Stint | None:
        """Relais en cours, figé à la dernière mesure reçue si la voiture n'émet plus."""
        if self._stint_start is None:
            return None
        if self._last_seen is not None:
            now = min(now, self._last_seen)
        return self._make_stint(len(self.stints) + 1, now, laps, None)

    def _make_stint(self, number: int, now: float, laps, end_lap: int | None) -> Stint:
        started, start_lap, start_fuel = self._stint_start
        mine = [r for r in laps if start_lap is not None and r.lap >= start_lap
                and (end_lap is None or r.lap < end_lap)]
        clean = [r.time_ms for r in mine if not r.outlier]
        used = None
        if start_fuel is not None and self._last_fuel is not None:
            used = max(0.0, start_fuel - (self._stop_fuel if end_lap is not None and self._stop_fuel is not None
                                          else self._last_fuel))
        return Stint(self.car, number, start_lap, end_lap, len(mine),
                     min((r.time_ms for r in mine), default=None),
                     sum(clean) / len(clean) if clean else None, used, max(0.0, now - started))

    # --- mise à jour ----------------------------------------------------
    def update(self, t: Any, now: float, laps, reference: TrackReference | None) -> list[RaceEvent]:
        events: list[RaceEvent] = []
        state = activity_state(t)
        if state in ("paused", "loading"):
            return events
        speed = finite_number(getattr(t, "speed_kmh", None))
        if speed is None:
            return events
        self._last_seen = now
        lap = integer(getattr(t, "current_lap", None), maximum=32767)
        fuel = _fuel_percent(t)
        if self._stint_start is None and state == "driving" and speed > MOVE_SPEED_KMH:
            self._stint_start = (now, lap, fuel)
        if fuel is not None:
            self._last_fuel = fuel
        events += self._update_stop(t, now, speed, lap, fuel, laps)
        self._settle_losses(laps)
        if state == "driving":
            events += self._update_incidents(t, now, speed, lap, reference)
            if reference is not None and reference.corners:
                self._update_corners(t, now, speed, lap, reference)
        return events

    def _update_stop(self, t, now, speed, lap, fuel, laps) -> list[RaceEvent]:
        tyre = _mean_tyre(t)
        if self._stop_started is None:
            if speed < STOP_SPEED_KMH:
                self.stationary = True
                self._stop_started, self._stop_lap = now, lap
                self._stop_fuel = self._stop_fuel_max = fuel
                self._stop_tyre = self._stop_tyre_min = tyre
            return []
        if fuel is not None:
            self._stop_fuel_max = fuel if self._stop_fuel_max is None else max(self._stop_fuel_max, fuel)
            if self._stop_fuel is None:
                self._stop_fuel = fuel
        if tyre is not None:
            self._stop_tyre_min = tyre if self._stop_tyre_min is None else min(self._stop_tyre_min, tyre)
            if self._stop_tyre is None:
                self._stop_tyre = tyre
        if speed < MOVE_SPEED_KMH:
            return []
        # La voiture repart.
        self.stationary = False
        started, stop_lap = self._stop_started, self._stop_lap
        added = (None if self._stop_fuel is None or self._stop_fuel_max is None
                 else self._stop_fuel_max - self._stop_fuel)
        tyres = (self._stop_tyre is not None and self._stop_tyre_min is not None
                 and self._stop_tyre - self._stop_tyre_min >= TYRE_CHANGE_DROP_C)
        refuel = added is not None and added >= MIN_REFUEL_PERCENT
        events = []
        if refuel or tyres:
            if self._stint_start is not None:
                self.stints.append(self._make_stint(len(self.stints) + 1, started, laps, stop_lap))
            stop = PitStop(self.car, len(self.pit_stops) + 1, stop_lap, time.time() - (now - started),
                           now - started, added if refuel else None, tyres)
            self.pit_stops.append(stop)
            if stop_lap is not None:
                self._pending_loss.append(len(self.pit_stops) - 1)
            parts = [f"immobile {stop.duration_s:.1f} s"]
            if refuel:
                parts.append(f"+{added:.0f} % carburant")
            if tyres:
                parts.append("pneus changés (probable)")
            events.append(self._event("pit", stop_lap, "Arrêt n°%d · " % stop.number + " · ".join(parts), force=True))
            self._stint_start = (now, lap, fuel)
        self._stop_started = None
        self._stop_fuel = self._stop_fuel_max = None
        return events

    def _settle_losses(self, laps) -> None:
        """Temps perdu : excédent des tours autour de l'arrêt sur le rythme de référence."""
        if not self._pending_loss or not laps:
            return
        times = {r.lap: r.time_ms for r in laps}
        remaining = []
        for index in self._pending_loss:
            stop = self.pit_stops[index]
            window = (stop.lap - 1, stop.lap, stop.lap + 1)
            if max(times) < window[-1]:
                remaining.append(index)
                continue
            reference = [r.time_ms for r in laps if r.lap < window[0] and not r.outlier][-10:]
            if not reference:
                reference = [r.time_ms for r in laps if r.lap > window[-1] and not r.outlier][:10]
            if not reference:
                if laps[-1].lap < window[-1] + 3:
                    remaining.append(index)
                else:
                    self.pit_stops[index] = PitStop(**{**stop.__dict__, "lost_settled": True})
                continue
            ref = median(reference)
            lost = sum(times[n] - ref for n in window if n in times and times[n] > ref * SLOW_LAP_FACTOR) / 1000.0
            # Un arrêt coûte toujours du temps : sans tour lent mesuré, la perte est inconnue.
            self.pit_stops[index] = PitStop(**{**stop.__dict__, "lost_s": lost if lost > 0 else None,
                                               "lost_settled": True})
        self._pending_loss = remaining

    # --- incidents -----------------------------------------------------
    def _event(self, kind, lap, text, corner=None, *, now=None, force=False) -> RaceEvent | None:
        if not force and now is not None:
            if now - self._last_event.get(kind, -math.inf) < EVENT_COOLDOWN_S:
                return None
            self._last_event[kind] = now
        return RaceEvent(time.time(), self.car, kind, lap, text, corner)

    def _sustained(self, name: str, active: bool, needed: int) -> bool:
        count = self._counters.get(name, 0) + 1 if active else 0
        self._counters[name] = count
        return count == needed

    def _update_incidents(self, t, now, speed, lap, reference) -> list[RaceEvent]:
        events = []
        x, z = finite_number(getattr(t, "position_x", None)), finite_number(getattr(t, "position_z", None))
        corner = None
        if reference is not None and x is not None and z is not None:
            near = reference.nearest_corner(x, z, radius=150.0)
            corner = None if near is None else near[0]
        where = f" · virage {corner}" if corner else ""
        angular = getattr(t, "angular_velocity", None)
        yaw = finite_number(angular[1]) if isinstance(angular, (list, tuple)) and len(angular) == 3 else None
        if self._sustained("spin", yaw is not None and speed > SPIN_MIN_SPEED and abs(yaw) > SPIN_YAW_RATE,
                           INCIDENT_SAMPLES):
            events.append(self._event("spin", lap, f"Rotation {abs(yaw):.1f} rad/s à {speed:.0f} km/h{where}",
                                      corner, now=now))
        slips = _slips(t, speed)
        brake = finite_number(getattr(t, "brake_percent", None)) or 0.0
        throttle = finite_number(getattr(t, "throttle_percent", None)) or 0.0
        front = [s for s in (slips or ())[:2] if s is not None]
        rear = [s for s in (slips or ())[2:] if s is not None]
        if self._sustained("lockup", bool(front) and brake > 30 and speed > 40 and min(front) < LOCKUP_SLIP,
                           INCIDENT_SAMPLES):
            events.append(self._event("lockup", lap, f"Roue avant bloquée au freinage à {speed:.0f} km/h{where}",
                                      corner, now=now))
        if self._sustained("wheelspin", bool(rear) and throttle > 50 and max(rear) > WHEELSPIN_SLIP,
                           INCIDENT_SAMPLES):
            events.append(self._event("wheelspin", lap, f"Roues arrière qui patinent à {speed:.0f} km/h{where}",
                                      corner, now=now))
        distance = None if reference is None or x is None or z is None else reference.distance_to_line(x, z)
        if self._sustained("off", distance is not None and speed > OFF_TRACK_MIN_SPEED and distance > OFF_TRACK_M,
                           OFF_TRACK_SAMPLES):
            events.append(self._event("off_track", lap, f"À {distance:.0f} m de la trajectoire{where}",
                                      corner, now=now))
        return [e for e in events if e is not None]

    # --- virages -------------------------------------------------------
    def _update_corners(self, t, now, speed, lap, reference: TrackReference) -> None:
        x, z = finite_number(getattr(t, "position_x", None)), finite_number(getattr(t, "position_z", None))
        if x is None or z is None:
            return
        brake = finite_number(getattr(t, "brake_percent", None))
        if brake is not None:
            if brake < BRAKE_OFF:
                self._brake_down = True
            elif brake >= BRAKE_ON and self._brake_down:
                self._brake_down = False
                self._brake_onset = (now, x, z)
        near = reference.nearest_corner(x, z)
        current = self._corner
        if current is not None and (near is None or near[0] != current[0]):
            self._finish_corner(speed)
        if near is not None and (self._corner is None or near[0] != self._corner[0]):
            self._corner = near
            self._corner_entry = self._corner_min = speed
            self._corner_lap = lap
            onset = self._brake_onset
            self._corner_brake = (math.hypot(near[1] - onset[1], near[2] - onset[2])
                                  if onset is not None and now - onset[0] <= BRAKE_MEMORY_S else None)
            self._brake_onset = None
        elif self._corner is not None:
            self._corner_min = min(self._corner_min, speed)

    def _finish_corner(self, speed: float) -> None:
        n = self._corner[0]
        passes = self.corner_passes.setdefault(n, deque(maxlen=MAX_PASSES_PER_CORNER))
        passes.append(CornerPass(n, self._corner_lap, self._corner_entry, min(self._corner_min, speed), speed,
                                 self._corner_brake))
        self._corner = None


class SessionLog:
    """Événements des quatre voitures et meilleurs tours ; synchronisé par FleetMonitor."""

    def __init__(self):
        self.events: deque[RaceEvent] = deque(maxlen=MAX_EVENTS)
        self.count = 0           # Nombre total d'événements depuis le début (pour le suivi).
        self._best: dict[int, int] = {}
        self._team_best: int | None = None

    def add(self, event: RaceEvent | None) -> None:
        if event is not None:
            self.events.append(event)
            self.count += 1

    def lap_completed(self, car: int, record) -> None:
        previous = self._best.get(car)
        if previous is not None and record.time_ms >= previous:
            return
        self._best[car] = record.time_ms
        if self._team_best is None or record.time_ms < self._team_best:
            first = self._team_best is None
            self._team_best = record.time_ms
            if not first:
                self.add(RaceEvent(time.time(), car, "team_best", record.lap,
                                   f"Tour {record.lap} en {format_ms(record.time_ms)}"))
                return
        if previous is not None:
            self.add(RaceEvent(time.time(), car, "best_lap", record.lap,
                               f"Tour {record.lap} en {format_ms(record.time_ms)} "
                               f"({(record.time_ms - previous) / 1000:+.3f} s)"))

    def since(self, count: int) -> list[RaceEvent]:
        """Événements ajoutés après le compteur ``count`` (ceux encore en mémoire)."""
        missing = self.count - count
        if missing <= 0:
            return []
        return list(self.events)[-min(missing, len(self.events)):]


def corner_rows(analyses: dict[int, CarAnalysis], metric: str = "min") -> list[tuple[int, dict]]:
    """Tableau virage → voiture → (dernier passage, meilleur de la séance)."""
    pick = {"entry": lambda p: p.entry_kmh, "min": lambda p: p.min_kmh, "exit": lambda p: p.exit_kmh,
            "brake": lambda p: p.brake_m}[metric]
    corners = sorted({n for a in analyses.values() for n in a.corner_passes})
    rows = []
    for n in corners:
        cells = {}
        for car, analysis in analyses.items():
            passes = analysis.corner_passes.get(n)
            if not passes:
                continue
            values = [pick(p) for p in passes if pick(p) is not None]
            if not values:
                continue
            last = pick(passes[-1])
            # Meilleur : vitesse la plus haute, ou freinage le plus tardif (le plus court).
            best = min(values) if metric == "brake" else max(values)
            cells[car] = (last, best, len(passes))
        rows.append((n, cells))
    return rows


__all__ = ["CarAnalysis", "CornerPass", "EVENT_LABELS", "PitStop", "RaceEvent", "SessionLog", "Stint",
           "TrackReference", "corner_rows", "format_ms"]
