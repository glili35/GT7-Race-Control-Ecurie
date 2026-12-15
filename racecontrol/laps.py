"""Historique des tours par voiture, rythme et écarts entre les voitures.

Les tours sont détectés côté ingénieur à partir des champs GT7 déjà décodés
(``current_lap`` et ``last_lap_ms``). L'instant de passage sur la ligne est
l'heure de réception locale, commune aux quatre voitures : elle permet de
calculer un écart entre deux voitures qui bouclent le même tour. Cet écart
inclut les délais de transmission (généralement bien inférieurs à 0,5 s).
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from statistics import median, pstdev
from typing import Any

from .strategy import activity_state, integer

MAX_LAPS = 500
PACE_WINDOW = 5
# Un tour plus lent que la médiane de ce facteur (arrêt aux stands, incident,
# drapeau) est conservé dans l'historique mais exclu du rythme moyen.
OUTLIER_FACTOR = 1.12
# Si GT7 ne met pas à jour last_lap_ms en même temps que le compteur de tours,
# la valeur reçue après ce délai est acceptée.
LAP_TIME_GRACE_S = 2.0


@dataclass(frozen=True)
class LapRecord:
    lap: int
    time_ms: int
    crossed_at: float
    outlier: bool = False


@dataclass(frozen=True)
class PaceSummary:
    laps: tuple[LapRecord, ...] = ()
    best_ms: int | None = None
    average_ms: float | None = None
    consistency_ms: float | None = None
    last_ms: int | None = None


def _lap_ms(value: Any) -> int | None:
    result = integer(value, minimum=1)
    return None if result is None or result == 0xFFFFFFFF else result


class LapHistory:
    """Tours bouclés d'une voiture ; l'appelant assure la synchronisation."""

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self._laps: list[LapRecord] = []
        self._lap: int | None = None
        self._last_time: int | None = None
        self._pending: tuple[int, float, int | None] | None = None
        self._lap_started_at: float | None = None

    @property
    def laps(self) -> tuple[LapRecord, ...]:
        return tuple(self._laps)

    @property
    def lap_started_at(self) -> float | None:
        """Heure de réception du dernier passage sur la ligne."""
        return self._lap_started_at

    def update(self, telemetry: Any, now: float) -> LapRecord | None:
        """Retourne le tour qui vient d'être enregistré, le cas échéant."""
        if activity_state(telemetry) in ("loading", "inactive"):
            return None
        lap = integer(getattr(telemetry, "current_lap", None), maximum=32767)
        last = _lap_ms(getattr(telemetry, "last_lap_ms", None))
        if lap is None:
            return None
        if self._lap is None or lap < self._lap:
            # Première mesure ou nouvelle séance (redémarrage, nouvelle course).
            if self._lap is not None:
                self.reset()
            self._lap, self._last_time = lap, last
            return None
        if lap == self._lap + 1:
            self._lap_started_at = now
            if self._lap >= 1:  # Le passage 0 → 1 est le départ, pas un tour bouclé.
                self._pending = (self._lap, now, self._last_time)
        elif lap != self._lap:
            self._pending = None  # Passages manqués : aucun temps attribuable.
            self._lap_started_at = now
        recorded = None
        if self._pending is not None:
            finished, crossed_at, previous = self._pending
            fresh = last is not None and last != previous
            late = last is not None and now - crossed_at >= LAP_TIME_GRACE_S
            if fresh or late:
                recorded = self._record(finished, last, crossed_at)
                self._pending = None
        self._lap = lap
        if last is not None:
            self._last_time = last
        return recorded

    def _record(self, lap: int, time_ms: int, crossed_at: float) -> LapRecord:
        reference = [r.time_ms for r in self._laps[-10:] if not r.outlier]
        outlier = bool(reference) and time_ms > median(reference) * OUTLIER_FACTOR
        record = LapRecord(lap=lap, time_ms=time_ms, crossed_at=crossed_at, outlier=outlier)
        self._laps.append(record)
        del self._laps[:-MAX_LAPS]
        return record

    def crossing(self, lap: int) -> float | None:
        for record in reversed(self._laps):
            if record.lap == lap:
                return record.crossed_at
        return None

    def summary(self) -> PaceSummary:
        laps = tuple(self._laps)
        if not laps:
            return PaceSummary()
        clean = [r.time_ms for r in laps if not r.outlier]
        recent = clean[-PACE_WINDOW:]
        return PaceSummary(
            laps=laps,
            best_ms=min(r.time_ms for r in laps),
            average_ms=sum(recent) / len(recent) if recent else None,
            consistency_ms=pstdev(recent) if len(recent) >= 3 else None,
            last_ms=laps[-1].time_ms,
        )


def gaps_to_leader(histories: dict[int, LapHistory]) -> dict[int, tuple[int, float] | None]:
    """Écart de chaque voiture à la voiture de l'équipe la plus avancée.

    Retourne ``(tours_de_retard, secondes)`` : à tours égaux, les secondes sont
    la différence d'heure de passage sur le dernier tour commun ; avec un tour
    ou plus de retard, seul le nombre de tours est significatif.
    """
    last_laps = {n: h.laps[-1].lap for n, h in histories.items() if h.laps}
    if not last_laps:
        return {n: None for n in histories}
    leader_lap = max(last_laps.values())
    candidates = [n for n, lap in last_laps.items() if lap == leader_lap]
    leader = min(candidates, key=lambda n: histories[n].crossing(leader_lap) or math.inf)
    result: dict[int, tuple[int, float] | None] = {}
    for number, history in histories.items():
        if number not in last_laps:
            result[number] = None
            continue
        behind = leader_lap - last_laps[number]
        if behind:
            result[number] = (behind, math.nan)
            continue
        mine = history.crossing(leader_lap)
        theirs = histories[leader].crossing(leader_lap)
        result[number] = (0, max(0.0, mine - theirs) if mine is not None and theirs is not None else math.nan)
    return result
