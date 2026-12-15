"""Extrait les limites de secteur et la ligne d'arrivée des bundles source.

Aucun accès réseau : --source-dir est un relevé local du dépôt
gt7-datalogger-track-data au commit indiqué. Les limites de secteur sont
saisies à la main par les contributeurs de la source (« sector n ends here ») ;
elles ne sont pas émises par GT7 et peuvent différer du découpage du jeu.
Le logiciel permet de les recaler sur les temps de secteur affichés par GT7.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
from statistics import median

UPSTREAM = "https://raw.githubusercontent.com/jbhoorasingh/gt7-datalogger-track-data"


def _point(value) -> list[float] | None:
    if not isinstance(value, dict):
        return None
    x, z = value.get("x"), value.get("z")
    if any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 1_000_000 for v in (x, z)):
        return None
    return [round(float(x), 1), round(float(z), 1)]


def finish_line(crossings) -> list[float] | None:
    """Position médiane des passages relevés et cap moyen normalisé."""
    points = []
    for item in crossings if isinstance(crossings, list) else []:
        p = _point(item)
        hx, hz = (item.get("hx"), item.get("hz")) if isinstance(item, dict) else (None, None)
        if p and all(type(v) in (int, float) and math.isfinite(v) for v in (hx, hz)):
            points.append((p[0], p[1], float(hx), float(hz)))
    if not points:
        return None
    x, z = median(p[0] for p in points), median(p[1] for p in points)
    # Les passages aberrants (autre portion de piste) sont écartés.
    near = [p for p in points if math.hypot(p[0] - x, p[1] - z) <= 40] or points
    hx, hz = sum(p[2] for p in near), sum(p[3] for p in near)
    norm = math.hypot(hx, hz)
    if norm < 1e-6:
        return None
    return [round(median(p[0] for p in near), 1), round(median(p[1] for p in near), 1),
            round(hx / norm, 4), round(hz / norm, 4)]


def build(source: Path, output: Path, revision: str) -> dict:
    if re.fullmatch(r"[0-9a-f]{40}", revision) is None:
        raise ValueError("Un commit source SHA-1 complet est obligatoire")
    index = json.loads((source / "index.json").read_text(encoding="utf-8"))
    result = {}
    for entry in index["configurations"]:
        bundle = entry.get("bundle")
        if not bundle:
            continue
        filename = bundle["file"]
        if re.fullmatch(r"tracks/[a-z0-9][a-z0-9_.-]*\.json", filename) is None:
            raise ValueError("Chemin de bundle incorrect : " + filename)
        data = json.loads((source / filename).read_text(encoding="utf-8"))
        official = (data.get("meta") or {}).get("official") or {}
        if official.get("official_id") not in (None, entry["official_id"]):
            continue  # Bundle d'une autre configuration : rien n'est transféré.
        finish = finish_line(data.get("finish_crossings"))
        boundaries = []
        for item in sorted(data.get("sectors") or [], key=lambda s: s.get("n", 0)):
            point = _point(item.get("end")) if isinstance(item, dict) else None
            if point is None:
                boundaries = []
                break
            boundaries.append(point)
        if finish is None and not boundaries:
            continue
        result[entry["official_id"]] = {
            "source": f"{UPSTREAM}/{revision}/{filename}",
            "finish": finish,
            "boundaries": boundaries,
        }
    document = {"schema_version": 1, "revision": revision, "configurations": result}
    output.mkdir(parents=True, exist_ok=True)
    (output / "sectors.json").write_text(json.dumps(document, ensure_ascii=False, separators=(",", ":")),
                                         encoding="utf-8")
    return {"configurations": len(result),
            "with_sectors": sum(1 for v in result.values() if v["boundaries"]),
            "with_finish": sum(1 for v in result.values() if v["finish"])}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.source_dir, args.output_dir, args.revision), ensure_ascii=False))


if __name__ == "__main__":
    main()
