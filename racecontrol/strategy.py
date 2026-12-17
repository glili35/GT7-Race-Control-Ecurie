"""Fuel estimates from complete laps, expressed as tank percentages.

GT7's raw fuel values are used as a ratio to its reported capacity; no litre
unit is assumed. Estimates are advisory and do not model timed-race finish rules.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
from typing import Any


def finite_number(value: Any) -> float | None:
    """Accept actual finite numeric values, never bools or numeric strings."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        result = float(value)
    except (OverflowError, ValueError):
        return None
    return result if math.isfinite(result) else None


def integer(value: Any, *, minimum: int = 0, maximum: int = 2**32 - 1) -> int | None:
    number = finite_number(value)
    if number is None or not number.is_integer() or not minimum <= number <= maximum:
        return None
    return int(number)


def fuel_value(telemetry: Any) -> float | None:
    """Prefer the real decoder field while supporting the historical fleet API."""
    value = getattr(telemetry, "fuel_level", None)
    if value is None:
        value = getattr(telemetry, "fuel", None)
    return finite_number(value)


def activity_state(telemetry: Any) -> str:
    """Interpret only the flags already exposed by the existing GT7 decoder."""
    flags = integer(getattr(telemetry, "flags", None), maximum=65535)
    if flags is None:
        return "unknown"
    if flags & (1 << 2):
        return "loading"
    if flags & (1 << 1):
        return "paused"
    return "driving" if flags & 1 else "inactive"


@dataclass(frozen=True)
class FuelEstimate:
    consumption_percent_per_lap: float | None = None
    remaining_laps: float | None = None
    fuel_needed_percent: float | None = None
    measured_laps: int = 0
    status: str = "EN ATTENTE DE TOURS COMPLETS"
    insufficient: bool = False


class FuelStrategy:
    """Bounded, per-car lap history; callers provide their own synchronization."""

    def __init__(self, window: int = 5):
        if isinstance(window, bool) or not isinstance(window, int) or not 1 <= window <= 100:
            raise ValueError("La fenêtre de consommation doit contenir de 1 à 100 tours")
        self._consumptions: deque[float] = deque(maxlen=window)
        # Consommation de chaque tour complet mesuré, pour l'affichage (tour, %).
        self._lap_log: deque[tuple[int, float]] = deque(maxlen=60)
        self.reset()

    def reset(self) -> None:
        self._consumptions.clear()
        self._lap_log.clear()
        self._lap: int | None = None
        self._lap_start: float | None = None
        self._last_fuel: float | None = None
        self._fuel_low: float | None = None
        self._capacity: float | None = None
        self._car_id: int | None = None
        self._total_laps: int | None = None
        self._complete_start = False
        self._refuelled = False
        self._measured_laps = 0
        self._estimate = FuelEstimate()

    @property
    def lap_log(self) -> tuple[tuple[int, float], ...]:
        """Tours complets mesurés : (numéro du tour, carburant utilisé en % du réservoir)."""
        return tuple(self._lap_log)

    @property
    def current_lap_percent(self) -> float | None:
        """Carburant utilisé depuis le début du tour en cours, si aucun plein n'est intervenu."""
        if (self._lap_start is None or self._last_fuel is None or self._capacity is None
                or self._refuelled or self._lap is None or self._lap < 1):
            return None
        used = (self._lap_start - self._last_fuel) / self._capacity * 100.0
        return used if 0 <= used <= 100 else None

    def update(self, telemetry: Any) -> FuelEstimate:
        fuel = fuel_value(telemetry)
        capacity = finite_number(getattr(telemetry, "fuel_capacity", None))
        lap = integer(getattr(telemetry, "current_lap", None), maximum=32767)
        total = integer(getattr(telemetry, "total_laps", None), maximum=32767)
        car_id = integer(getattr(telemetry, "car_id", None))
        activity = activity_state(telemetry)
        # A menu/loading interval cannot complete an observed driving lap.
        # A pause freezes the previous estimate without discarding its history.
        if activity in ("loading", "inactive"):
            self.reset()
            return self._estimate
        if activity == "paused":
            return self._estimate

        if fuel is None or capacity is None or capacity <= 0 or not 0 <= fuel <= capacity or lap is None:
            return FuelEstimate()

        changed = (
            (self._capacity is not None and not math.isclose(capacity, self._capacity, rel_tol=1e-5))
            or (self._car_id is not None and car_id is not None and self._car_id != car_id)
            or (self._total_laps is not None and total is not None and self._total_laps != total)
            or (self._lap is not None and lap < self._lap)
        )
        if changed:
            self.reset()
        self._capacity = capacity
        if car_id is not None:
            self._car_id = car_id
        if total is not None:
            self._total_laps = total

        # Small per-packet increases can add up to a real refuel at 60 Hz.
        # Compare with the low-water mark, never sum positive noise/oscillations.
        if self._fuel_low is None:
            self._fuel_low = fuel
        refuelled_now = fuel - self._fuel_low > capacity * 0.001
        if refuelled_now:
            self._consumptions.clear()
            self._measured_laps = 0
            self._refuelled = True
            self._fuel_low = fuel
        else:
            self._fuel_low = min(self._fuel_low, fuel)

        if self._lap is None:
            self._lap = lap
            self._lap_start = fuel
            self._complete_start = False  # First observed lap can be partial/out-lap.
        elif lap != self._lap:
            if lap == self._lap + 1:
                if self._complete_start and not self._refuelled and self._lap_start is not None:
                    used_percent = (self._lap_start - fuel) / capacity * 100.0
                    if 0.01 < used_percent <= 100.0:
                        self._consumptions.append(used_percent)
                        self._lap_log.append((self._lap, used_percent))
                        self._measured_laps += 1
                # Lap 0 and the first lap following it may be an out-lap.
                self._complete_start = self._lap >= 1
            else:
                # Missing lap crossings cannot yield a per-lap consumption.
                self._consumptions.clear()
                self._measured_laps = 0
                self._complete_start = False
            self._lap = lap
            self._lap_start = fuel
            self._refuelled = refuelled_now

        self._last_fuel = fuel
        if not self._consumptions:
            self._estimate = FuelEstimate()
            return self._estimate

        consumption = sum(self._consumptions) / len(self._consumptions)
        fuel_percent = fuel / capacity * 100.0
        autonomy = fuel_percent / consumption
        needed = None
        if total is not None and total > 0 and lap > 0:
            # Conservative: the current lap is counted in full. No pit command
            # or exact finish prediction is inferred from this estimate.
            needed = consumption * max(0, total - lap + 1)
        insufficient = self._measured_laps >= 2 and needed is not None and needed > fuel_percent
        if self._measured_laps < 3:
            status = "ESTIMATION PROVISOIRE"
        else:
            status = "ESTIMATION SUR TOURS COMPLETS"
        if insufficient:
            status = "CARBURANT ESTIMÉ INSUFFISANT"
        self._estimate = FuelEstimate(
            consumption_percent_per_lap=consumption,
            remaining_laps=autonomy,
            fuel_needed_percent=needed,
            measured_laps=self._measured_laps,
            status=status,
            insufficient=insufficient,
        )
        return self._estimate
