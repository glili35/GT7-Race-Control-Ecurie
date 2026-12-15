"""Secteurs d'un circuit et chronométrage par secteur, côté ingénieur.

GT7 affiche des temps par secteur (écran de course, « Session Best », écran
« Driving Data » du contre-la-montre), mais le paquet de télémétrie ne contient
aucune information de secteur. Le nombre de secteurs dépend du circuit : le
manuel officiel montre par exemple deux secteurs à BB Raceway.

Les limites viennent donc, par ordre de priorité :

1. d'un calage fait par l'utilisateur à partir des temps de secteur lus dans
   GT7 pour un tour enregistré (« calé sur GT7 ») ;
2. de la bibliothèque communautaire embarquée (limites placées à la main,
   à vérifier) ;
3. à défaut, de tiers du tour calculés sur la ligne de référence à partir de
   la ligne d'arrivée relevée.

Les instants de passage sont interpolés entre deux échantillons. Le compteur de
paquets GT7 (environ 60 par seconde) sert d'horloge quand il est disponible :
il ne dépend pas des délais de transmission entre le PC pilote et l'ingénieur.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
import sys
from typing import Any, Iterable, Sequence

from .strategy import activity_state, finite_number, integer

SECTORS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "circuits_gt7" / "sectors.json"
MAX_SECTORS_BYTES = 2_000_000
MAX_BOUNDARIES = 20  # Nürburgring 24h : 16 secteurs dans GT7.
GATE_RADIUS_M = 35.0
MAX_SAMPLE_STEP_M = 150.0
PACKETS_PER_SECOND = 60.0
MAX_TRACE_POINTS = 20_000
MAX_SECTOR_LAPS = 500
# Écart toléré entre la somme des temps saisis et le tour enregistré.
CALIBRATION_TOLERANCE_S = 0.5

SOURCE_CALIBRATED = "calé sur GT7"
SOURCE_INGAME = "secteurs GT7 relevés en jeu"
SOURCE_LIBRARY = "bibliothèque communautaire · secteurs GT7 non vérifiés, à caler sur le jeu"
SOURCE_COUNT = "nombre de secteurs GT7 · limites approchées, à caler sur le jeu"
SOURCE_THIRDS = "tiers du tour · secteurs GT7 pas encore relevés, à caler sur le jeu"


@dataclass(frozen=True)
class SectorLayout:
    """Limites de fin de secteur ; le dernier secteur se termine sur la ligne."""

    boundaries: tuple[tuple[float, float], ...]
    finish: tuple[float, float] | None = None
    source: str = ""

    @property
    def count(self) -> int:
        return len(self.boundaries) + 1


@dataclass(frozen=True)
class SectorLap:
    lap: int
    times_ms: tuple[int, ...]

    @property
    def total_ms(self) -> int:
        return sum(self.times_ms)


@dataclass(frozen=True)
class SectorState:
    count: int = 0
    source: str = ""
    current: int | None = None          # Secteur en cours, 1 à count.
    laps: tuple[SectorLap, ...] = ()
    best_ms: tuple[int | None, ...] = ()
    optimal_ms: int | None = None
    # Dernier secteur bouclé du tour en cours : (numéro, temps, écart au meilleur).
    last_split: tuple[int, int, int | None] | None = None


def _finite_point(value: Any) -> tuple[float, float] | None:
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        return None
    x, z = finite_number(value[0]), finite_number(value[1])
    if x is None or z is None or abs(x) > 1_000_000 or abs(z) > 1_000_000:
        return None
    return float(x), float(z)


def load_library(path: Path | str | None = None) -> dict[str, dict]:
    """Limites embarquées par identifiant GT7 ; vide si la ressource manque."""
    target = Path(path) if path is not None else SECTORS
    try:
        if target.stat().st_size > MAX_SECTORS_BYTES:
            return {}
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    entries = data.get("configurations") if isinstance(data, dict) else None
    if not isinstance(entries, dict):
        return {}
    result = {key: dict(value) for key, value in entries.items() if isinstance(key, str) and isinstance(value, dict)}
    # Découpage relevé dans GT7 (temps de secteur affichés par le jeu), prioritaire.
    ingame_path = target.with_name("sectors_ingame.json")
    for key, count in _read_counts(ingame_path).items():
        result.setdefault(key, {"boundaries": []})["ingame_count"] = count
    for key, value in _read_entries(ingame_path).items():
        bounds, finish = value.get("boundaries"), value.get("finish")
        if (not isinstance(bounds, list) or not 1 <= len(bounds) <= MAX_BOUNDARIES
                or value.get("count") != len(bounds) + 1):
            continue
        entry = result.setdefault(key, {"boundaries": []})
        entry["ingame_boundaries"] = bounds
        if not (isinstance(entry.get("finish"), list) and len(entry["finish"]) == 4):
            entry["finish"] = finish
    return result


def _read_counts(path: Path) -> dict[str, int]:
    try:
        if path.stat().st_size > MAX_SECTORS_BYTES:
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    counts = data.get("counts") if isinstance(data, dict) else None
    if not isinstance(counts, dict):
        return {}
    return {key: value for key, value in counts.items()
            if isinstance(key, str) and type(value) is int and 2 <= value <= MAX_BOUNDARIES + 1}


def _read_entries(path: Path) -> dict[str, dict]:
    try:
        if path.stat().st_size > MAX_SECTORS_BYTES:
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    entries = data.get("configurations") if isinstance(data, dict) else None
    if not isinstance(entries, dict):
        return {}
    return {key: value for key, value in entries.items() if isinstance(key, str) and isinstance(value, dict)}


def _cumulative(points: Sequence[tuple[float, float]]) -> list[float]:
    total, result = 0.0, [0.0]
    for a, b in zip(points, points[1:]):
        total += math.hypot(b[0] - a[0], b[1] - a[1])
        result.append(total)
    return result


def thirds_layout(centerline: Sequence[Sequence[float]], finish: Sequence[float],
                  count: int = 3, source: str = SOURCE_THIRDS) -> SectorLayout | None:
    """Secteurs de longueur égale (trois par défaut), depuis la ligne d'arrivée."""
    points = [p for p in (_finite_point(v) for v in centerline) if p is not None]
    if len(points) < 10 or finish is None or len(finish) < 4:
        return None
    fx, fz, hx, hz = (float(v) for v in finish[:4])
    start = min(range(len(points)), key=lambda i: (points[i][0] - fx) ** 2 + (points[i][1] - fz) ** 2)
    if math.hypot(points[start][0] - fx, points[start][1] - fz) > 60:
        return None
    nxt = points[(start + 1) % len(points)]
    if (nxt[0] - points[start][0]) * hx + (nxt[1] - points[start][1]) * hz < 0:
        points = points[::-1]
        start = len(points) - 1 - start
    ordered = points[start:] + points[:start]
    lengths = _cumulative(ordered)
    total = lengths[-1]
    if total < 300:
        return None
    boundaries = []
    for n in range(1, count):
        target = total * n / count
        i = next(k for k, s in enumerate(lengths) if s >= target)
        boundaries.append(ordered[i])
    return SectorLayout(tuple(boundaries), (fx, fz), source)


def layout_for(identifier: str | None, library: dict[str, dict], centerline=(),
               override: dict | None = None) -> SectorLayout | None:
    """Choisit le calage utilisateur, le relevé en jeu, la bibliothèque, puis les tiers."""
    entry = library.get(identifier) if identifier else None
    finish = None
    if entry is not None and isinstance(entry.get("finish"), list) and len(entry["finish"]) == 4:
        values = [finite_number(v) for v in entry["finish"]]
        finish = None if any(v is None for v in values) else values
    if isinstance(override, dict):
        bounds = [_finite_point(p) for p in override.get("boundaries", [])]
        if bounds and all(bounds) and len(bounds) <= MAX_BOUNDARIES:
            return SectorLayout(tuple(bounds), None if finish is None else (finish[0], finish[1]), SOURCE_CALIBRATED)
    if entry is not None:
        bounds = [_finite_point(p) for p in entry.get("ingame_boundaries", [])]
        if bounds and all(bounds) and len(bounds) <= MAX_BOUNDARIES:
            return SectorLayout(tuple(bounds), None if finish is None else (finish[0], finish[1]), SOURCE_INGAME)
        bounds = [_finite_point(p) for p in entry.get("boundaries", [])]
        known = entry.get("ingame_count")
        # Une bibliothèque qui contredit le nombre de secteurs du jeu est écartée.
        if bounds and all(bounds) and len(bounds) <= MAX_BOUNDARIES and known in (None, len(bounds) + 1):
            return SectorLayout(tuple(bounds), None if finish is None else (finish[0], finish[1]), SOURCE_LIBRARY)
    known = entry.get("ingame_count") if entry is not None else None
    if finish is None and centerline:
        finish = _line_start(centerline)
    if finish is not None and centerline:
        if type(known) is int and 2 <= known <= MAX_BOUNDARIES + 1:
            return thirds_layout(centerline, finish, known, SOURCE_COUNT)
        return thirds_layout(centerline, finish)
    return None


def expected_count(identifier: str | None, library: dict[str, dict]) -> int | None:
    """Nombre de secteurs affichés par GT7 pour ce tracé, s'il est connu."""
    entry = library.get(identifier) if identifier else None
    count = entry.get("ingame_count") if entry else None
    return count if type(count) is int else None


def _line_start(centerline) -> list[float] | None:
    """Les lignes GT7 sont des tours relevés : elles partent de la ligne d'arrivée."""
    points = [p for p in (_finite_point(v) for v in centerline) if p is not None]
    if len(points) < 10 or math.hypot(points[0][0] - points[-1][0], points[0][1] - points[-1][1]) > 300:
        return None
    dx, dz = points[1][0] - points[0][0], points[1][1] - points[0][1]
    norm = math.hypot(dx, dz)
    if norm == 0:
        return None
    return [points[0][0], points[0][1], dx / norm, dz / norm]


def gate_crossing(prev: tuple[float, float, float], cur: tuple[float, float, float],
                  gate: tuple[float, float], radius: float = GATE_RADIUS_M) -> float | None:
    """Instant où le segment parcouru passe au plus près de la limite.

    La limite est la droite perpendiculaire au déplacement, passant par le
    point de la limite ; elle n'est franchie que si la voiture en passe à
    moins de ``radius`` mètres.
    """
    (x0, z0, t0), (x1, z1, t1) = prev, cur
    dx, dz = x1 - x0, z1 - z0
    length2 = dx * dx + dz * dz
    if length2 < 0.01 or length2 > MAX_SAMPLE_STEP_M ** 2:
        return None
    f = ((gate[0] - x0) * dx + (gate[1] - z0) * dz) / length2
    if not 0.0 < f <= 1.0:
        return None
    cx, cz = x0 + f * dx, z0 + f * dz
    if math.hypot(cx - gate[0], cz - gate[1]) > radius:
        return None
    return t0 + f * (t1 - t0)


class SectorTimer:
    """Temps par secteur d'une voiture ; l'appelant assure la synchronisation."""

    def __init__(self, layout: SectorLayout | None = None):
        self.layout = layout
        self.reset()

    def reset(self) -> None:
        self._laps: list[SectorLap] = []
        self._lap: int | None = None
        self._prev: tuple[float, float, float] | None = None
        self._lap_start: float | None = None
        self._splits: list[float] = []
        self._finish_at: float | None = None
        self._trace: list[tuple[float, float, float]] = []
        self.last_trace: tuple[tuple[float, float, float], ...] = ()
        self.last_trace_lap: int | None = None
        self._clock: tuple[int, float] | None = None
        self._last_split: tuple[int, int, int | None] | None = None

    def set_layout(self, layout: SectorLayout | None) -> None:
        self.layout = layout
        self.reset()

    def _time(self, telemetry: Any, now: float) -> float:
        """Horloge GT7 (compteur de paquets) recalée sur l'heure locale."""
        packet = integer(getattr(telemetry, "packet_id", None), maximum=2 ** 32 - 1)
        if packet is None:
            self._clock = None
            return now
        if self._clock is not None:
            base_packet, base_now = self._clock
            estimate = base_now + (packet - base_packet) / PACKETS_PER_SECOND
            if packet >= base_packet and abs(estimate - now) <= 1.0:
                return estimate
        self._clock = (packet, now)
        return now

    def update(self, telemetry: Any, now: float) -> SectorLap | None:
        if activity_state(telemetry) in ("loading", "inactive"):
            self._prev = None
            return None
        lap = integer(getattr(telemetry, "current_lap", None), maximum=32767)
        x = finite_number(getattr(telemetry, "position_x", None))
        z = finite_number(getattr(telemetry, "position_z", None))
        if lap is None or x is None or z is None:
            return None
        t = self._time(telemetry, now)
        cur = (float(x), float(z), t)
        layout = self.layout
        completed = None
        if self._prev is not None and layout is not None:
            if layout.finish is not None:
                crossing = gate_crossing(self._prev, cur, layout.finish)
                if crossing is not None:
                    self._finish_at = crossing
            index = len(self._splits)
            if self._lap_start is not None and index < len(layout.boundaries):
                crossing = gate_crossing(self._prev, cur, layout.boundaries[index])
                if crossing is not None and crossing > self._lap_start:
                    self._splits.append(crossing)
                    self._note_split(index)
        if self._lap is None or lap < self._lap:
            self._lap, self._lap_start, self._splits = lap, None, []
        elif lap == self._lap + 1:
            start = t
            if self._finish_at is not None and 0 <= t - self._finish_at <= 2.0:
                start = self._finish_at
            if self._lap_start is not None and self._lap >= 1:
                completed = self._complete(self._lap, start)
            self._lap, self._lap_start, self._splits = lap, start, []
            self._trace = []
            self._last_split = None
        elif lap != self._lap:
            self._lap, self._lap_start, self._splits, self._trace = lap, None, [], []
        if self._lap_start is not None and len(self._trace) < MAX_TRACE_POINTS:
            self._trace.append((t - self._lap_start, cur[0], cur[1]))
        self._prev = cur
        return completed

    def _note_split(self, index: int) -> None:
        start = self._lap_start if index == 0 else self._splits[index - 1]
        time_ms = round((self._splits[index] - start) * 1000)
        best = self.best_ms()
        reference = best[index] if index < len(best) else None
        self._last_split = (index + 1, time_ms, None if reference is None else time_ms - reference)

    def _complete(self, lap: int, finished_at: float) -> SectorLap | None:
        self.last_trace = tuple(self._trace)
        self.last_trace_lap = lap
        layout = self.layout
        if layout is None or len(self._splits) != len(layout.boundaries):
            return None
        marks = [self._lap_start, *self._splits, finished_at]
        times = tuple(round((b - a) * 1000) for a, b in zip(marks, marks[1:]))
        if any(value <= 0 for value in times):
            return None
        record = SectorLap(lap, times)
        best = self.best_ms()
        index = len(times)
        self._laps.append(record)
        del self._laps[:-MAX_SECTOR_LAPS]
        reference = best[index - 1] if index - 1 < len(best) else None
        self._last_split = (index, times[-1], None if reference is None else times[-1] - reference)
        return record

    def align_with_lap_time(self, lap: int, time_ms: int) -> None:
        """Ajuste le dernier secteur pour que la somme égale le temps officiel GT7."""
        for i in range(len(self._laps) - 1, -1, -1):
            record = self._laps[i]
            if record.lap != lap:
                continue
            last = time_ms - sum(record.times_ms[:-1])
            if last > 0 and abs(last - record.times_ms[-1]) <= 1000:
                self._laps[i] = SectorLap(lap, record.times_ms[:-1] + (last,))
            return

    def best_ms(self) -> tuple[int | None, ...]:
        count = self.layout.count if self.layout else 0
        best: list[int | None] = [None] * count
        for record in self._laps:
            if len(record.times_ms) != count:
                continue
            for i, value in enumerate(record.times_ms):
                if best[i] is None or value < best[i]:
                    best[i] = value
        return tuple(best)

    def state(self) -> SectorState:
        layout = self.layout
        if layout is None:
            return SectorState()
        best = self.best_ms()
        optimal = sum(best) if best and all(v is not None for v in best) else None
        current = None if self._lap_start is None else min(len(self._splits) + 1, layout.count)
        return SectorState(layout.count, layout.source, current, tuple(self._laps), best, optimal,
                           self._last_split)


def calibrate(trace: Iterable[tuple[float, float, float]], sector_times_s: Sequence[float],
              lap_time_s: float | None = None) -> tuple[tuple[float, float], ...]:
    """Positions des limites à partir des temps de secteur lus dans GT7.

    ``trace`` contient (temps depuis la ligne, x, z) pour un tour bouclé ;
    ``sector_times_s`` tous les temps de secteur du même tour, dans l'ordre.
    """
    points = sorted(trace)
    times = [float(v) for v in sector_times_s]
    if len(times) < 2 or len(times) > MAX_BOUNDARIES + 1 or any(not math.isfinite(v) or v <= 0 for v in times):
        raise ValueError("Saisis tous les temps de secteur du tour, par exemple 29.540 25.036")
    if len(points) < 20:
        raise ValueError("Aucun tour complet enregistré pour cette voiture")
    total = sum(times)
    duration = points[-1][0]
    reference = lap_time_s if lap_time_s else duration
    if abs(total - reference) > CALIBRATION_TOLERANCE_S:
        raise ValueError(f"La somme des secteurs ({total:.3f} s) ne correspond pas au tour enregistré "
                         f"({reference:.3f} s) : vérifie la saisie et le tour choisi")
    scale = duration / total if total > 0 else 1.0
    result = []
    elapsed = 0.0
    for value in times[:-1]:
        elapsed += value
        target = elapsed * scale
        for (t0, x0, z0), (t1, x1, z1) in zip(points, points[1:]):
            if t0 <= target <= t1:
                f = 0.0 if t1 == t0 else (target - t0) / (t1 - t0)
                result.append((round(x0 + f * (x1 - x0), 1), round(z0 + f * (z1 - z0), 1)))
                break
        else:
            raise ValueError("Le tour enregistré est incomplet")
    return tuple(result)


def parse_times(text: str) -> list[float]:
    """« 29.540 25.036 » ou « 1'15.339 ; 29,5 » → secondes."""
    values = []
    for token in text.replace(";", " ").replace("|", " ").split():
        token = token.replace(",", ".")
        minutes = 0.0
        for separator in ("'", ":"):
            if separator in token:
                head, token = token.split(separator, 1)
                minutes = float(head)
        values.append(minutes * 60 + float(token))
    return values
