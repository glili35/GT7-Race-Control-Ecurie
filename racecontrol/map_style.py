"""Géométrie de la carte : tracé découpé par secteur et placement des numéros.

Fonctions pures, testables sans fenêtre : coordonnées GT7 en entrée et en sortie.
"""
from __future__ import annotations

import math
from typing import Sequence

# Couleurs des secteurs, dans l'esprit des plans de circuit (rouge, bleu, jaune…).
SECTOR_COLORS = ("#ef4444", "#38bdf8", "#facc15", "#a78bfa", "#34d399", "#fb923c", "#f472b6", "#94a3b8", "#e5e7eb")
TRACK_COLOR = "#66869d"


def nearest_index(line: Sequence[tuple[float, float]], point: Sequence[float]) -> int:
    return min(range(len(line)), key=lambda i: (line[i][0] - point[0]) ** 2 + (line[i][1] - point[1]) ** 2)


def _forward(start: int, end: int, size: int) -> int:
    return (end - start) % size


def driving_order(line: Sequence[tuple[float, float]], finish: Sequence[float] | None,
                  boundaries: Sequence[Sequence[float]], heading: Sequence[float] | None = None):
    """Ligne réordonnée depuis l'arrivée dans le sens de course, ou ``None``.

    Le sens vient du cap relevé sur la ligne d'arrivée ; à défaut, de l'ordre des
    limites de secteur (le secteur 1 se termine avant le secteur 2).
    """
    points = [(float(x), float(z)) for x, z in line]
    if len(points) < 4 or finish is None:
        return None
    if math.dist(points[0], points[-1]) > 60:
        return None  # Ligne ouverte : la reboucler inventerait un raccord.
    start = nearest_index(points, finish)
    if math.dist(points[start], finish[:2]) > 80:
        return None
    reverse = False
    if heading is not None and len(heading) >= 2:
        nxt = points[(start + 1) % len(points)]
        reverse = (nxt[0] - points[start][0]) * heading[0] + (nxt[1] - points[start][1]) * heading[1] < 0
    elif len(boundaries) >= 2:
        first, second = (nearest_index(points, b) for b in boundaries[:2])
        reverse = _forward(start, first, len(points)) > _forward(start, second, len(points))
    if reverse:
        points = points[::-1]
        start = len(points) - 1 - start
    return points[start:] + points[:start + 1]


def sector_runs(line: Sequence[tuple[float, float]], finish: Sequence[float] | None,
                boundaries: Sequence[Sequence[float]], heading: Sequence[float] | None = None):
    """Morceaux de ligne consécutifs, un par secteur, depuis la ligne d'arrivée."""
    ordered = driving_order(line, finish, boundaries, heading)
    if ordered is None or not boundaries:
        return None
    cuts = []
    for boundary in boundaries:
        index = nearest_index(ordered, boundary)
        if math.dist(ordered[index], boundary[:2]) > 80 or (cuts and index <= cuts[-1]):
            return None
        cuts.append(index)
    marks = [0, *cuts, len(ordered) - 1]
    return [ordered[a:b + 1] for a, b in zip(marks, marks[1:])]


def outward(line: Sequence[tuple[float, float]], point: Sequence[float], span_m: float = 40.0):
    """Direction unitaire vers l'extérieur du virage au point le plus proche.

    Le milieu de la corde entre deux points situés de part et d'autre du sommet
    se trouve à l'intérieur de la courbe : l'extérieur est à l'opposé.
    """
    if len(line) < 5:
        return None
    i = nearest_index(line, point)
    size = len(line)

    def walk(step):
        k, total = i, 0.0
        while total < span_m:
            nxt = (k + step) % size
            total += math.dist(line[k], line[nxt])
            k = nxt
            if k == i:
                break
        return line[k]
    before, after = walk(-1), walk(1)
    mx, mz = (before[0] + after[0]) / 2, (before[1] + after[1]) / 2
    dx, dz = line[i][0] - mx, line[i][1] - mz
    norm = math.hypot(dx, dz)
    if norm < 1.0:  # Ligne droite : aucune direction privilégiée.
        return None
    return dx / norm, dz / norm


def tangent(line: Sequence[tuple[float, float]], index: int):
    size = len(line)
    a, b = line[(index - 1) % size], line[(index + 1) % size]
    dx, dz = b[0] - a[0], b[1] - a[1]
    norm = math.hypot(dx, dz) or 1.0
    return dx / norm, dz / norm
