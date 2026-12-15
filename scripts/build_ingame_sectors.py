"""Secteurs relevés dans GT7, à partir de clones locaux de deux sources.

* eincode/gt7-telemetry-server et Nikhil-1421/gt7-endurance-dashboard : pour
  chaque tracé, un tour roulé en notant les temps de secteur affichés par GT7 ;
  les limites sont placées là où se trouvait la voiture à ces temps-là.
* Nikhil-1421/gt7-endurance-dashboard : tableau du nombre de secteurs affichés
  par GT7 pour chaque tracé qui n'en a pas trois.

Seuls des faits mesurés sont repris : nombre de secteurs, position de chaque
limite et départ du tour (coordonnées GT7 X/Z). Aucun code des sources n'est
exécuté ; le tableau est lu comme un littéral Python.

    python3 -I scripts/build_ingame_sectors.py \
        --source-dir <clone eincode> --revision <sha> \
        --nikhil-dir <clone Nikhil-1421> --nikhil-revision <sha>
"""
from __future__ import annotations

import argparse
import ast
import json
import math
from pathlib import Path
import re

REPOSITORY = "https://github.com/eincode/gt7-telemetry-server"
NIKHIL = "https://github.com/Nikhil-1421/gt7-endurance-dashboard"
# Noms du tableau de Nikhil-1421 qui diffèrent du catalogue embarqué.
NIKHIL_NAMES = {
    "Circuit de Barcelona-Catalunya National": "d84128",
    "Circuit de Barcelona-Catalunya Rallycross": "3bee8b",
    "Broad Bean Raceway": "1fb373",
    "Broad Bean Raceway Reverse": "092b5e",
    "Nurburgring Nordschleife Tourist Layout": "8dd16b",
}
# Écart maximal toléré entre deux relevés d'un même tracé.
AGREEMENT_M = 15.0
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


def slug(name: str) -> str:
    name = name.lower().replace("\u00fc", "u").replace("\u00f3", "o").replace("+", " ")
    name = name.replace("(reverse)", "reverse")
    return "_".join(re.sub(r"[^a-z0-9]+", " ", name).split())


def nikhil_tracks(source: Path, revision: str, catalog: dict[str, str]) -> dict:
    data = json.loads((source / "src/gt7endurance/sectors/sector_map.json").read_text(encoding="utf-8"))
    result = {}
    for key, track in sorted(data["tracks"].items()):
        identifier = catalog.get(slug(track["name"]))
        if identifier is None:
            raise ValueError(f"Tracé inconnu du catalogue : {track['name']}")
        count, bounds, line = track["sectors"], track["boundaries"], track["line"]
        if type(count) is not int or not 2 <= count <= 9 or len(bounds) != count - 1:
            raise ValueError(f"Nombre de secteurs incohérent : {key}")
        start, after = _xz(line[0]), _xz(line[1])
        hx, hz = after[0] - start[0], after[1] - start[1]
        norm = math.hypot(hx, hz)
        result[identifier] = {
            "count": count,
            "finish": [start[0], start[1], round(hx / norm, 4), round(hz / norm, 4)],
            "boundaries": [_xz(b["xyz"]) for b in bounds],
            "fractions": [round(b["at_frac"], 4) for b in bounds],
            "source": f"{NIKHIL}/blob/{revision}/src/gt7endurance/sectors/sector_map.json",
        }
    return result


def nikhil_counts(source: Path, catalog: dict[str, str]) -> dict[str, int]:
    text = (source / "src/gt7endurance/tools/sector_capture.py").read_text(encoding="utf-8")
    start = text.index("SECTORS = {") + len("SECTORS = ")
    table = ast.literal_eval(text[start:text.index("\n}\n", start) + 2])
    counts = {}
    for count, names in table.items():
        for name in names:
            identifier = NIKHIL_NAMES.get(name) or catalog.get(slug(name))
            if identifier is None or type(count) is not int or not 2 <= count <= 30:
                raise ValueError(f"Entrée du tableau incorrecte : {name}")
            counts[identifier] = count
    return counts


def build(source: Path, revision: str, nikhil: Path | None = None, nikhil_revision: str = "",
          catalog_path: Path = Path("circuits_gt7/index.json")) -> dict:
    for value in (revision, nikhil_revision) if nikhil else (revision,):
        if re.fullmatch(r"[0-9a-f]{40}", value) is None:
            raise ValueError("Un commit source SHA-1 complet est obligatoire")
    result = {}
    for layout, identifier in sorted(LAYOUTS.items()):
        track = json.loads((source / "tracks" / layout / "track.json").read_text(encoding="utf-8"))
        item = convert(track)
        item["source"] = f"{REPOSITORY}/blob/{revision}/tracks/{layout}/track.json"
        result[identifier] = item
    counts = {}
    sources = [REPOSITORY]
    if nikhil is not None:
        sources.append(NIKHIL)
        catalog = {slug(e["official_name"]): e["official_id"]
                   for e in json.loads(catalog_path.read_text(encoding="utf-8"))["configurations"]}
        for identifier, item in nikhil_tracks(nikhil, nikhil_revision, catalog).items():
            other = result.get(identifier)
            if other is None:
                result[identifier] = item
                continue
            # Deux relevés indépendants du même tracé doivent concorder.
            if other["count"] != item["count"] or any(
                    math.dist(a, b) > AGREEMENT_M for a, b in zip(other["boundaries"], item["boundaries"])):
                raise ValueError(f"Relevés en désaccord pour {identifier}")
            other["confirmed_by"] = item["source"]
        counts = nikhil_counts(nikhil, catalog)
    for identifier, item in result.items():
        counts[identifier] = item["count"]  # Un relevé en jeu prime sur le tableau.
    return {"schema_version": 1, "revisions": {REPOSITORY: revision, **({NIKHIL: nikhil_revision} if nikhil else {})},
            "sources": sources, "counts": dict(sorted(counts.items())), "configurations": result}


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source-dir", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--nikhil-dir")
    parser.add_argument("--nikhil-revision", default="")
    parser.add_argument("--catalog", default="circuits_gt7/index.json")
    parser.add_argument("--output", default="circuits_gt7/sectors_ingame.json")
    args = parser.parse_args(argv)
    data = build(Path(args.source_dir), args.revision, Path(args.nikhil_dir) if args.nikhil_dir else None,
                 args.nikhil_revision, Path(args.catalog))
    Path(args.output).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(data["configurations"]), "configurations avec secteurs relevés en jeu,",
          len(data["counts"]), "avec le nombre de secteurs GT7")


if __name__ == "__main__":
    main()
