"""Thread-safe state and independent fuel strategy for four GT7 sources."""
from __future__ import annotations

from dataclasses import dataclass, field
from threading import RLock
from time import monotonic
from typing import Any

from .laps import LapHistory, LapRecord, gaps_to_leader
from .race_log import CarAnalysis, PitStop, RaceEvent, SessionLog, Stint, TrackReference, corner_rows
from .race_plan import RaceClock, fuel_plan, timed_laps_needed
from .sectors import SectorLayout, SectorState, SectorTimer
from .telemetry.decoder import FLAG_NAMES, flag
from .strategy import FuelEstimate, FuelStrategy, activity_state, finite_number, fuel_value, integer


@dataclass(frozen=True)
class CarSnapshot:
    number: int
    connected: bool
    age_s: float | None
    speed_kmh: float | None
    fuel_l: float | None  # Legacy raw value: the name does not certify litre units.
    lap: int | None
    position_x: float | None
    position_z: float | None
    alerts: tuple[str, ...]
    rpm: float | None = None
    current_gear: int | None = None
    throttle_percent: float | None = None
    brake_percent: float | None = None
    fuel_percent: float | None = None
    tyre_temperatures: tuple[float | None, ...] | None = None
    total_laps: int | None = None
    last_lap_ms: int | None = None
    best_lap_ms: int | None = None
    race_position: int | None = None
    consumption_percent_per_lap: float | None = None
    remaining_laps: float | None = None
    fuel_needed_percent: float | None = None
    measured_laps: int = 0
    strategy_status: str = "EN ATTENTE DE TOURS COMPLETS"
    has_data: bool = False
    activity_state: str = "unknown"
    lap_history: tuple[LapRecord, ...] = ()
    average_lap_ms: float | None = None
    consistency_ms: float | None = None
    gap_laps: int | None = None
    gap_s: float | None = None
    race_remaining_s: float | None = None
    laps_needed: float | None = None
    fuel_to_add_percent: float | None = None
    stops_needed: int | None = None
    last_lap_before_stop: int | None = None
    # Informations GT7 complémentaires (0.11) : nom → valeur, absentes si inconnues.
    gt7: dict = field(default_factory=dict, compare=False)
    # Temps par secteur (0.12) : secteur en cours, tours, meilleurs secteurs.
    sectors: SectorState = field(default_factory=SectorState, compare=False)
    # Arrêts au stand et relais détectés (0.15) ; le dernier relais peut être en cours.
    pit_stops: tuple[PitStop, ...] = field(default=(), compare=False)
    stints: tuple[Stint, ...] = field(default=(), compare=False)
    stationary: bool = False
    # Carburant par tour (0.16) : tours complets mesurés (tour, %) et tour en cours.
    fuel_laps: tuple[tuple[int, float], ...] = field(default=(), compare=False)
    fuel_this_lap: float | None = None

    @property
    def current_lap(self) -> int | None:
        return self.lap


@dataclass
class _CarState:
    last_seen: float | None = None
    telemetry: Any = None
    strategy: FuelStrategy = field(default_factory=FuelStrategy)
    estimate: FuelEstimate = field(default_factory=FuelEstimate)
    history: LapHistory = field(default_factory=LapHistory)
    sectors: SectorTimer = field(default_factory=SectorTimer)
    analysis: CarAnalysis | None = None


def _field(t: Any, name: str, minimum: float | None = None, maximum: float | None = None) -> float | None:
    value = finite_number(getattr(t, name, None))
    if value is not None and (minimum is None or value >= minimum) and (maximum is None or value <= maximum):
        return value
    return None


_GT7_SCALARS = ("rpm", "boost", "oil_pressure", "water_temperature", "oil_temperature", "suggested_gear",
                "rpm_alert_min", "rpm_alert_max", "calculated_max_speed", "time_of_day_ms", "body_height",
                "clutch_pedal", "clutch_engagement", "gearbox_rpm", "transmission_top_speed",
                "race_position_total", "car_id", "position_y")
_GT7_ARRAYS = ("suspension_heights", "wheel_angular_speeds", "tyre_radii", "gear_ratios")


def gt7_details(t: Any) -> dict:
    """Toutes les informations GT7 disponibles pour une voiture, sans valeur inventée."""
    if t is None:
        return {}
    result = {}
    for name in _GT7_SCALARS:
        value = finite_number(getattr(t, name, None))
        if value is not None:
            result[name] = value
    for name in _GT7_ARRAYS:
        values = getattr(t, name, None)
        if isinstance(values, (list, tuple)) and any(finite_number(v) is not None for v in values):
            result[name] = tuple(finite_number(v) for v in values)
    flags = integer(getattr(t, "flags", None), maximum=65535)
    if flags is not None:
        for name in FLAG_NAMES.values():
            result[name] = flag(flags, name)
    speed = finite_number(getattr(t, "speed_kmh", None))
    wheels, radii = result.get("wheel_angular_speeds"), result.get("tyre_radii")
    if speed is not None and speed > 20 and wheels and radii:
        # Glissement de chaque roue : vitesse périphérique / vitesse de la voiture.
        result["wheel_slip"] = tuple(
            None if w is None or r is None else abs(w) * r * 3.6 / speed - 1.0
            for w, r in zip(wheels, radii))
    return result


def _lap_time(value: Any) -> int | None:
    result = integer(value, minimum=1)
    return None if result == 0xFFFFFFFF else result


class FleetMonitor:
    """State for exactly four cars, each with its own source and lap history."""

    def __init__(self, timeout_s: float = 3.0, race_clock: RaceClock | None = None):
        timeout = finite_number(timeout_s)
        if timeout is None or timeout <= 0:
            raise ValueError("timeout_s doit être positif et fini")
        self.timeout_s = timeout
        self.sector_layout = None
        self._cars = {number: _CarState(analysis=CarAnalysis(number)) for number in range(1, 5)}
        self._lock = RLock()
        self.session_log = SessionLog()
        self.track_reference: TrackReference | None = None
        self.race_clock = race_clock if race_clock is not None else RaceClock()
        # Départ du chrono (course à durée fixe) au premier passage 0 → 1.
        self.auto_start_clock = True
        self.sector_layout: SectorLayout | None = None

    def set_sector_layout(self, layout: SectorLayout | None) -> None:
        """Change les secteurs du circuit ; les temps par secteur repartent de zéro."""
        with self._lock:
            self.sector_layout = layout
            for state in self._cars.values():
                state.sectors.set_layout(layout)

    def set_track_reference(self, line=(), corners=()) -> None:
        """Trajectoire et virages du circuit (coordonnées GT7) pour l'analyse de séance."""
        reference = TrackReference(line, corners)
        with self._lock:
            self.track_reference = reference if reference.line or reference.corners else None

    def events_since(self, count: int) -> tuple[list[RaceEvent], int]:
        with self._lock:
            return self.session_log.since(count), self.session_log.count

    def all_events(self) -> list[RaceEvent]:
        with self._lock:
            return list(self.session_log.events)

    def corner_table(self, metric: str = "min"):
        with self._lock:
            return corner_rows({n: s.analysis for n, s in self._cars.items()}, metric)

    def last_lap_trace(self, number: int) -> tuple[tuple, int | None, int | None]:
        """Trajectoire horodatée du dernier tour bouclé, son numéro et son temps GT7."""
        with self._lock:
            state = self._cars[number]
            lap = state.sectors.last_trace_lap
            record = next((r for r in reversed(state.history.laps) if r.lap == lap), None)
            return state.sectors.last_trace, lap, None if record is None else record.time_ms

    def ingest(self, number: int, telemetry: Any, *, now: float | None = None) -> None:
        if isinstance(number, bool) or not isinstance(number, int) or number not in self._cars:
            raise ValueError("Numéro de voiture attendu : 1 à 4")
        timestamp = monotonic() if now is None else finite_number(now)
        if timestamp is None:
            raise ValueError("Horodatage invalide")
        with self._lock:
            state = self._cars[number]
            if state.last_seen is not None:
                if timestamp < state.last_seen:
                    return  # A delayed callback must not replace newer data.
                if timestamp - state.last_seen > self.timeout_s:
                    state.strategy.reset()  # New observation after a signal loss.
            state.estimate = state.strategy.update(telemetry)
            previous_lap = integer(getattr(state.telemetry, "current_lap", None), maximum=32767)
            lap = integer(getattr(telemetry, "current_lap", None), maximum=32767)
            if (self.auto_start_clock and previous_lap == 0 and lap == 1
                    and self.race_clock.duration_s is not None and not self.race_clock.running
                    and activity_state(telemetry) == "driving"):
                self.race_clock.start(timestamp)
            state.sectors.update(telemetry, timestamp)
            record = state.history.update(telemetry, timestamp)
            if record is not None:
                state.sectors.align_with_lap_time(record.lap, record.time_ms)
                self.session_log.lap_completed(number, record)
            for event in state.analysis.update(telemetry, timestamp, state.history.laps, self.track_reference):
                self.session_log.add(event)
            state.telemetry = telemetry
            state.last_seen = timestamp

    def reset(self, number: int | None = None) -> None:
        """Clear a session, for example when stopping a receiver or demo."""
        if number is not None and (isinstance(number, bool) or not isinstance(number, int) or number not in self._cars):
            raise ValueError("Numéro de voiture attendu : 1 à 4")
        with self._lock:
            for target in self._cars if number is None else (number,):
                self._cars[target] = _CarState(sectors=SectorTimer(self.sector_layout),
                                               analysis=CarAnalysis(target))
            if number is None:
                self.session_log = SessionLog()

    @staticmethod
    def _fuel_percent(t: Any) -> float | None:
        fuel = fuel_value(t)
        capacity = _field(t, "fuel_capacity", minimum=0)
        if fuel is None or capacity is None or capacity <= 0 or not 0 <= fuel <= capacity:
            return None
        return fuel / capacity * 100.0

    @staticmethod
    def _make_alerts(t: Any, estimate: FuelEstimate | None = None) -> tuple[str, ...]:
        alerts = []
        percent = FleetMonitor._fuel_percent(t)
        if percent is not None:
            if percent < 10:
                alerts.append("CARBURANT CRITIQUE")
            elif percent < 20:
                alerts.append("CARBURANT BAS")
        if estimate is not None and estimate.insufficient:
            alerts.append("CARBURANT ESTIMÉ INSUFFISANT")
        return tuple(alerts)

    def snapshots(self, *, now: float | None = None) -> tuple[CarSnapshot, ...]:
        timestamp = monotonic() if now is None else finite_number(now)
        if timestamp is None:
            raise ValueError("Horodatage invalide")
        with self._lock:
            result = []
            gaps = gaps_to_leader({n: state.history for n, state in self._cars.items()})
            remaining = self.race_clock.remaining(timestamp)
            for number, state in self._cars.items():
                age = None if state.last_seen is None else max(0.0, timestamp - state.last_seen)
                online = age is not None and age <= self.timeout_s
                activity = activity_state(state.telemetry) if online else "unknown"
                visible = online and activity not in ("loading", "inactive")
                t = state.telemetry if visible else None
                estimate = state.estimate if visible else FuelEstimate()
                tyres = getattr(t, "tyre_temperatures", None)
                if isinstance(tyres, (list, tuple)) and len(tyres) == 4:
                    tyres = tuple(finite_number(temperature) for temperature in tyres)
                else:
                    tyres = None
                raw_fuel = fuel_value(t)
                if raw_fuel is not None and raw_fuel < 0:
                    raw_fuel = None
                pace = state.history.summary()
                gap = gaps.get(number)
                plan = None
                lap = integer(getattr(t, "current_lap", None), maximum=32767)
                total = integer(getattr(t, "total_laps", None), maximum=32767)
                fuel_now = self._fuel_percent(t)
                consumption = estimate.consumption_percent_per_lap
                needed_laps = None
                if visible and remaining is not None and pace.average_ms:
                    started = state.history.lap_started_at
                    needed_laps = timed_laps_needed(remaining, pace.average_ms / 1000,
                                                    None if started is None else timestamp - started)
                elif visible and total and lap:
                    needed_laps = float(max(0, total - lap + 1))
                if needed_laps is not None and consumption and fuel_now is not None:
                    plan = fuel_plan(consumption, fuel_now, lap, needed_laps)
                if plan is not None and remaining is not None:
                    insufficient = estimate.measured_laps >= 2 and plan.stops > 0
                    estimate = FuelEstimate(
                        consumption_percent_per_lap=estimate.consumption_percent_per_lap,
                        remaining_laps=estimate.remaining_laps,
                        fuel_needed_percent=plan.fuel_needed_percent,
                        measured_laps=estimate.measured_laps,
                        status="CARBURANT ESTIMÉ INSUFFISANT" if insufficient else estimate.status,
                        insufficient=insufficient,
                    )
                result.append(CarSnapshot(
                    number=number,
                    connected=online,
                    age_s=age,
                    speed_kmh=_field(t, "speed_kmh", minimum=0, maximum=1000),
                    fuel_l=raw_fuel,
                    lap=integer(getattr(t, "current_lap", None), maximum=32767),
                    position_x=_field(t, "position_x"),
                    position_z=_field(t, "position_z"),
                    alerts=self._make_alerts(t, estimate) if visible else (("SIGNAL PERDU",) if not online and state.last_seen is not None else ()),
                    rpm=_field(t, "rpm", minimum=0, maximum=30000),
                    current_gear=integer(getattr(t, "current_gear", None), maximum=15),
                    throttle_percent=_field(t, "throttle_percent", minimum=0, maximum=100),
                    brake_percent=_field(t, "brake_percent", minimum=0, maximum=100),
                    fuel_percent=self._fuel_percent(t),
                    tyre_temperatures=tyres,
                    total_laps=integer(getattr(t, "total_laps", None), maximum=32767),
                    last_lap_ms=_lap_time(getattr(t, "last_lap_ms", None)),
                    best_lap_ms=_lap_time(getattr(t, "best_lap_ms", None)),
                    race_position=integer(getattr(t, "race_position", None), minimum=1, maximum=32767),
                    consumption_percent_per_lap=estimate.consumption_percent_per_lap,
                    remaining_laps=estimate.remaining_laps,
                    fuel_needed_percent=estimate.fuel_needed_percent,
                    measured_laps=estimate.measured_laps,
                    strategy_status=estimate.status,
                    has_data=state.last_seen is not None,
                    activity_state=activity,
                    lap_history=pace.laps,
                    average_lap_ms=pace.average_ms,
                    consistency_ms=pace.consistency_ms,
                    gap_laps=None if gap is None else gap[0],
                    gap_s=None if gap is None or gap[1] != gap[1] else gap[1],
                    race_remaining_s=remaining,
                    laps_needed=needed_laps,
                    fuel_to_add_percent=None if plan is None else plan.fuel_to_add_percent,
                    stops_needed=None if plan is None else plan.stops,
                    last_lap_before_stop=None if plan is None else plan.last_lap_before_stop,
                    gt7=gt7_details(t),
                    sectors=state.sectors.state(),
                    pit_stops=tuple(state.analysis.pit_stops),
                    stints=tuple(state.analysis.stints) + tuple(
                        s for s in (state.analysis.current_stint(timestamp, state.history.laps),) if s),
                    stationary=visible and state.analysis.stationary,
                    fuel_laps=state.strategy.lap_log if visible else (),
                    fuel_this_lap=state.strategy.current_lap_percent if visible else None,
                ))
            return tuple(result)
