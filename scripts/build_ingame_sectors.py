"""Limites de secteur relevées dans GT7, à partir d'un clone local de la source.

Source : dépôt eincode/gt7-telemetry-server au commit indiqué. Pour chaque
tracé, son auteur a roulé un tour en notant les temps de secteur affichés par
GT7 ; les limites sont placées à l'endroit où la voiture se trouvait à ces
temps-là. Seuls des faits mesurés sont repris : le nombre de secteurs, la
position de chaque limite et le départ du tour (coordonnées GT7 X/Z).

    python3 -I scripts/build_ingame_sectors.py --source-dir <clone> \
        --revision <sha> --output circuits_gt7/sectors_ingame.json
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re

REPOSITORY = "https://github.com/eincode/gt7-telemetry-server"
# Tracé de la source -> identifiant GT7 du catalogue embarqué. Chaque
# correspondance a été vérifiée : nom, longueur et limites sur la ligne GT7.
LAYOUTS = {
    "autopolis": "1d0c5e",
    "autopolis-short": "2c2c67",
    "bb-raceway": "1fb373",
    "brands-hatch-gp": "3f4c16",
    "brands-hatch-indy": "4ff578",
    "spa-24h": "d60ebc",
    "daytona-road-course": "c58e28",
    "deep-forest": "0457d4",
    "dragon-trail-seaside": "36a3db",
    "fuji": "d066e4",
    "grand-valley-highway": "c2fd94",
    "high-speed-ring": "65e108",
    "kyoto-yamagiwa": "6dfca5",
    "kyoto-miyabi": "53f1ef",
    "kyoto-yamagiwa-miyabi": "6d5688",
    "bathurst": "ec1eb6",
    "nurburgring-gp": "2066d9",
    "red-bull-ring": "f3f7f9",
    "sugo": "4bf61b",
    "suzuka": "6e378b",
    "suzuka-east": "4414cb",
    "tokyo-central-clockwise": "5aeb53",
    "tokyo-east-clockwise": "779efe",
    "tokyo-south-counter-clockwise": "80ef82",
    "trial-mountain": "802508",
    "tsukuba": "f18da2",
    "laguna-seca": "6cdd45",
}


def _xz(value) -> list[float]:
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("Position 3D attendue")
    x, z = value[0], value[2]
    if any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 1_000_000 for v in (x, z)):
        raise ValueError("Coordonnée incorrecte")
    return [round(float(x), 1), round(float(z), 1)]


def convert(track: dict) -> dict:
    count = track.get("sectorCount")
    bounds = track.get("sectorBoundaries")
    if type(count) is not int or not 2 <= count <= 9 or not isinstance(bounds, list) or len(bounds) != count - 1:
        raise ValueError("Nombre de secteurs incohérent")
    fractions = [b.get("arcFraction") for b in bounds]
    if any(type(f) not in (int, float) or not 0 < f < 1 for f in fractions) or fractions != sorted(fractions):
        raise ValueError("Limites hors ordre")
    centerline = track.get("centerline")
    start, after = _xz(centerline[0]), _xz(centerline[1])
    hx, hz = after[0] - start[0], after[1] - start[1]
    norm = math.hypot(hx, hz)
    if norm == 0:
        raise ValueError("Départ du tour sans direction")
    return {
        "count": count,
        "finish": [start[0], start[1], round(hx / norm, 4), round(hz / norm, 4)],
        "boundaries": [_xz(b.get("position")) for b in bounds],
        "fractions": [round(f, 4) for f in fractions],
    }


def build(source: Path, revision: str) -> dict:
    if re.fullmatch(r"[0-9a-f]{40}", revision) is None:
        raise ValueError("Un commit source SHA-1 complet est obligatoire")
    result = {}
    for layout, identifier in sorted(LAYOUTS.items()):
        track = json.loads((source / "tracks" / layout / "track.json").read_text(encoding="utf-8"))
        item = convert(track)
        item["source"] = f"{REPOSITORY}/blob/{revision}/tracks/{layout}/track.json"
        result[identifier] = item
    return {"schema_version": 1, "revision": revision, "repository": REPOSITORY, "configurations": result}


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source-dir", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", default="circuits_gt7/sectors_ingame.json")
    args = parser.parse_args(argv)
    data = build(Path(args.source_dir), args.revision)
    Path(args.output).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(data["configurations"]), "configurations avec secteurs relevés en jeu")


if __name__ == "__main__":
    main()
