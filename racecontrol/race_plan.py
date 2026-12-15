"""Chrono des courses à durée fixe et plan carburant (tours ou durée).

GT7 ne transmet pas le temps restant d'une course chronométrée : l'ingénieur
saisit la durée et le chrono démarre au passage du tour 1 ou à la main.
Les calculs restent des estimations prudentes : ils ne décident jamais d'un
arrêt et ne connaissent ni les pénalités ni l'usure des pneus.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

# Marge visée à l'arrivée d'un relais avant l'arrêt (en % du réservoir).
PIT_RESERVE_PERCENT = 3.0


class RaceClock:
    """Chrono d'une course à durée fixe, commun aux quatre voitures."""

    def __init__(self):
        self.duration_s: float | None = None
        self._started_at: float | None = None
        self._offset_s = 0.0

    @property
    def running(self) -> bool:
        return self._started_at is not None

    def configure(self, duration_s: float | None) -> None:
        if duration_s is not None and (not math.isfinite(duration_s) or not 0 < duration_s <= 48 * 3600):
            raise ValueError("Durée de course attendue : de 1 minute à 48 heures")
        self.duration_s = duration_s
        if duration_s is None:
            self.stop()

    def start(self, now: float) -> None:
        if self.duration_s is None:
            raise ValueError("Renseigne la durée de la course avant le départ")
        self._started_at = now
        self._offset_s = 0.0

    def stop(self) -> None:
        self._started_at = None
        self._offset_s = 0.0

    def set_remaining(self, now: float, remaining_s: float) -> None:
        """Recale le chrono sur le temps affiché dans GT7."""
        if self.duration_s is None or self._started_at is None:
            raise ValueError("Le chrono n'est pas démarré")
        if not math.isfinite(remaining_s) or remaining_s < 0:
            raise ValueError("Temps restant invalide")
        self._offset_s = (self.duration_s - remaining_s) - (now - self._started_at)

    def remaining(self, now: float) -> float | None:
        if self.duration_s is None or self._started_at is None:
            return None
        return max(0.0, self.duration_s - (now - self._started_at) - self._offset_s)


def timed_laps_needed(remaining_s: float, average_lap_s: float, lap_elapsed_s: float | None) -> float:
    """Tours (fraction du tour en cours comprise) à couvrir jusqu'au drapeau.

    Quand le temps est écoulé, le tour en cours est terminé. Sans connaître
    la progression dans le tour, l'estimation la plus prudente est
    ``restant / moyenne + 1``.
    """
    if average_lap_s <= 0 or not math.isfinite(average_lap_s):
        raise ValueError("Temps au tour moyen invalide")
    remaining_s = max(0.0, remaining_s)
    if lap_elapsed_s is None or lap_elapsed_s < 0:
        return remaining_s / average_lap_s + 1.0
    current_left = max(0.0, average_lap_s - lap_elapsed_s)
    after_current = math.ceil((remaining_s - current_left) / average_lap_s) if remaining_s > current_left else 0
    return current_left / average_lap_s + after_current


@dataclass(frozen=True)
class FuelPlan:
    laps_needed: float
    fuel_needed_percent: float
    fuel_to_add_percent: float
    stops: int
    last_lap_before_stop: int | None


def fuel_plan(consumption_percent: float, fuel_percent: float, current_lap: int | None,
              laps_needed: float) -> FuelPlan:
    """Besoin jusqu'à l'arrivée, nombre d'arrêts et dernier tour avant l'arrêt."""
    if consumption_percent <= 0 or not math.isfinite(consumption_percent):
        raise ValueError("Consommation invalide")
    laps_needed = max(0.0, laps_needed)
    needed = consumption_percent * laps_needed
    to_add = max(0.0, needed - fuel_percent + PIT_RESERVE_PERCENT * (needed > fuel_percent))
    per_stop = 100.0 - PIT_RESERVE_PERCENT
    stops = 0 if to_add <= 0 else math.ceil(to_add / per_stop)
    last_lap = None
    if stops and current_lap is not None:
        # Tours encore couverts par le carburant à bord, réserve comprise.
        autonomy = max(0.0, (fuel_percent - PIT_RESERVE_PERCENT) / consumption_percent)
        last_lap = current_lap + max(0, math.floor(autonomy) - 1)
    return FuelPlan(laps_needed=laps_needed, fuel_needed_percent=needed,
                    fuel_to_add_percent=to_add, stops=stops, last_lap_before_stop=last_lap)
