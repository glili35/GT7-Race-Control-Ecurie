"""Numérote les virages des configurations GT7 qui n'ont aucune annotation.

Sans accès réseau, à partir des seules ressources embarquées :

* ``corners.json`` et ``corners_supplement.json`` : repères relevés ;
* ``track_paths.json`` : lignes de référence ordonnées ;
* ``sectors.json`` : ligne d'arrivée, pour commencer le tour au bon endroit ;
* ``index.json`` : nombre de virages annoncé par GT7 pour chaque configuration.

Pour chaque configuration sans repère, trois méthodes sont tentées, de la plus
sûre à la moins sûre :

1. ``reverse`` : sens inverse d'une configuration numérotée ; mêmes virages,
   renumérotés dans le sens de roulage.
2. ``transfer`` : virages repris des autres configurations numérotées du même
   circuit, quand la ligne passe sur eux et y tourne réellement.
3. ``geometry`` : virages détectés sur la courbure de la ligne GT7, pour
   compléter jusqu'au nombre annoncé par GT7.

Le résultat est écrit dans ``corners_derived.json``. Il n'est utilisé par le
logiciel qu'en dernier recours, après les annotations relevées.

    python3 -I scripts/build_derived_corners.py --data-dir circuits_gt7
"""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

STEP_M = 5.0
SIGMA_M = 16.0
ON_LINE_M = 15.0
CLUSTER_M = 20.0
FILL_CLEARANCE_M = 40.0
MIN_TURN_DEG = 8.0
DONOR_TURN_DEG = 5.0
GENERIC_NAME = re.compile(r"^(turn|t|virage)\s*\d+[a-z]?$", re.IGNORECASE)
# Noms publics des virages, quand la reprise depuis une autre configuration ne
# fournit qu'un numéro générique (« Turn 12 ») devenu faux après renumérotation.
NAMES = {
    "4ff578": {1: "Paddock Hill Bend", 2: "Druids", 3: "Graham Hill Bend", 4: "Clearways", 5: "Clark Curve"},
}
ALIASES = {
    # Même tracé que Spa-Francorchamps ; seuls les stands et la grille changent.
    "d60ebc": "3c4be1",
    # Même boucle que la Nordschleife, parcourue en mode touriste.
    "8dd16b": "12ceac",
}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def resample(points, step=STEP_M):
    pts = [(float(p[0]), float(p[1])) for p in points]
    closed = math.dist(pts[0], pts[-1]) < 60.0
    if closed and pts[0] != pts[-1]:
        pts.append(pts[0])
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    out, j, s = [], 0, 0.0
    while s < cum[-1]:
        while cum[j + 1] < s:
            j += 1
        span = cum[j + 1] - cum[j] or 1.0
        t = (s - cum[j]) / span
        out.append((pts[j][0] + (pts[j + 1][0] - pts[j][0]) * t,
                    pts[j][1] + (pts[j + 1][1] - pts[j][1]) * t))
        s += step
    return out, closed


def smooth(values, sigma, closed):
    radius = max(1, int(3 * sigma))
    weights = [math.exp(-(k * k) / (2 * sigma * sigma)) for k in range(-radius, radius + 1)]
    n, out = len(values), []
    for i in range(n):
        total = acc = 0.0
        for k, w in zip(range(-radius, radius + 1), weights):
            j = i + k
            if closed:
                j %= n
            elif not 0 <= j < n:
                continue
            acc += values[j] * w
            total += w
        out.append(acc / total)
    return out


class Line:
    def __init__(self, points, start=None):
        pts, self.closed = resample(points)
        if start is not None and self.closed:
            k = min(range(len(pts)), key=lambda i: math.dist(pts[i], start))
            pts = pts[k:] + pts[:k]
        self.pts = pts
        n = len(pts)
        sigma = SIGMA_M / STEP_M
        xs = smooth([p[0] for p in pts], sigma, self.closed)
        zs = smooth([p[1] for p in pts], sigma, self.closed)
        heading = []
        for i in range(n):
            a, b = (i - 1) % n if self.closed else max(i - 1, 0), (i + 1) % n if self.closed else min(i + 1, n - 1)
            heading.append(math.atan2(zs[b] - zs[a], xs[b] - xs[a]))
        self.heading = heading
        curv = []
        for i in range(n):
            a, b = (i - 1) % n if self.closed else max(i - 1, 0), (i + 1) % n if self.closed else min(i + 1, n - 1)
            d = (heading[b] - heading[a] + math.pi) % (2 * math.pi) - math.pi
            curv.append(d / (STEP_M * max(1, (b - a) % n if self.closed else b - a)))
        self.curv = curv

    def __len__(self):
        return len(self.pts)

    def nearest(self, p):
        best = min(range(len(self.pts)), key=lambda i: math.dist(self.pts[i], p))
        return best, math.dist(self.pts[best], p)

    def turn_deg(self, i, half_window_m=40.0):
        k = int(half_window_m / STEP_M)
        n, total = len(self), 0.0
        for j in range(i - k, i + k + 1):
            if self.closed:
                total += self.curv[j % n]
            elif 0 <= j < n:
                total += self.curv[j]
        return abs(math.degrees(total * STEP_M))

    def tangent(self, i):
        h = self.heading[i]
        return math.cos(h), math.sin(h)

    def gap(self, i, j):
        d = abs(i - j)
        if self.closed:
            d = min(d, len(self) - d)
        return d * STEP_M


def detect(line: Line, wanted: int):
    """Virages par courbure : zones de même sens, fusionnées, les plus marquées."""
    k, n = line.curv, len(line)
    best = sig = []
    thr = 0.002
    while thr < 0.03:
        cand, i = [], 0
        while i < n:
            if abs(k[i]) > thr:
                sign, j = math.copysign(1, k[i]), i
                while j < n and abs(k[j]) > thr * 0.5 and math.copysign(1, k[j]) == sign:
                    j += 1
                angle = abs(sum(k[i:j])) * STEP_M
                apex = max(range(i, j), key=lambda m: abs(k[m]))
                cand.append([angle, apex, i, j])
                i = j
            else:
                i += 1
        merged = []
        for c in cand:
            if (merged and c[2] - merged[-1][3] < 30 / STEP_M
                    and math.copysign(1, k[c[1]]) == math.copysign(1, k[merged[-1][1]])):
                last = merged[-1]
                apex = last[1] if abs(k[last[1]]) >= abs(k[c[1]]) else c[1]
                merged[-1] = [last[0] + c[0], apex, last[2], c[3]]
            else:
                merged.append(c)
        sig = [c for c in merged if c[0] > math.radians(6)]
        # Seuil retenu : le plus élevé qui donne le nombre voulu, sinon celui
        # qui sépare le plus de virages (un seuil bas fusionne les enchaînements).
        if len(sig) >= wanted or len(sig) >= len(best):
            best = sig
        thr *= 1.07
    chosen = best or sig
    chosen = sorted(chosen, key=lambda c: -c[0])[:wanted]
    return sorted((c[1], math.degrees(c[0])) for c in chosen)


def donor_points(identifier, catalog, overlays, lines):
    """Repères relevés des autres configurations du même circuit."""
    track = catalog[identifier]["track"]
    out = []
    for other, entry in catalog.items():
        if other == identifier or entry.get("track") != track:
            continue
        item = overlays.get(other)
        if not item:
            continue
        donor_line = lines.get(other)
        for corner in item["corners"]:
            p = (corner["apex"]["x"], corner["apex"]["z"])
            tangent = None
            if donor_line is not None:
                i, d = donor_line.nearest(p)
                if d < ON_LINE_M:
                    tangent = donor_line.tangent(i)
            out.append({"p": p, "name": corner.get("name", ""), "donor": other,
                        "tangent": tangent, "documented": item["status"] == "documented"})
    return out


def clean_name(name):
    name = (name or "").strip()
    return "" if GENERIC_NAME.match(name) else name


def twin_of(identifier, catalog, overlays):
    entry = catalog[identifier]
    for other, item in catalog.items():
        if (other != identifier and other in overlays and item.get("track") == entry.get("track")
                and item.get("layout") == entry.get("layout") and item.get("reverse") != entry.get("reverse")):
            return other
    return None


def derive_reverse(identifier, twin, catalog, overlays, lines, sources):
    """Sens inverse : tous les virages du jumeau, renumérotés dans le sens de roulage."""
    line = lines[identifier]
    picked = []
    for corner in overlays[twin]["corners"]:
        p = (corner["apex"]["x"], corner["apex"]["z"])
        i, d = line.nearest(p)
        if d <= 25.0:
            picked.append((i, corner.get("name", ""), p))
    if not picked:
        return None
    picked.sort()
    status = overlays[twin].get("status")
    return {
        "status": "computed" if status == "computed" else "derived", "method": "reverse", "source": sources,
        "expected_turns": catalog[identifier].get("turns") if isinstance(catalog[identifier].get("turns"), int) else None,
        "computed_corners": 0, "donors": [catalog[twin]["official_name"]],
        "corners": [{"n": n, "name": clean_name(name), "apex": {"x": round(p[0], 1), "z": round(p[1], 1)}}
                    for n, (_, name, p) in enumerate(picked, 1)],
    }


def derive(identifier, catalog, overlays, lines, sources):
    entry = catalog[identifier]
    line = lines[identifier]
    twin = twin_of(identifier, catalog, overlays)
    if twin is not None:
        result = derive_reverse(identifier, twin, catalog, overlays, lines, sources)
        if result:
            return result
    wanted = entry.get("turns") if isinstance(entry.get("turns"), int) else None
    picked = []
    for donor in donor_points(identifier, catalog, overlays, lines):
        i, d = line.nearest(donor["p"])
        if d > ON_LINE_M or line.turn_deg(i) < DONOR_TURN_DEG:
            continue
        same = None
        if donor["tangent"] is not None:
            t = line.tangent(i)
            same = t[0] * donor["tangent"][0] + t[1] * donor["tangent"][1] > 0
        picked.append({**donor, "i": i, "same": same, "turn": line.turn_deg(i)})
    # Un virage relevé par plusieurs configurations ne compte qu'une fois.
    picked.sort(key=lambda c: (c["same"] is not True, not c["documented"], -c["turn"]))
    kept = []
    for c in picked:
        if all(line.gap(c["i"], k["i"]) > CLUSTER_M for k in kept):
            kept.append(c)
    method_donors = sorted({c["donor"] for c in kept})
    if wanted is not None and len(kept) > wanted:
        kept = sorted(kept, key=lambda c: (c["same"] is not True, -c["turn"]))[:wanted]
    computed = 0
    if wanted is None:
        wanted = len(kept) if kept else len(detect(line, 999))
    if len(kept) < wanted:
        for i, angle in sorted(detect(line, wanted * 3), key=lambda c: -c[1]):
            if len(kept) >= wanted:
                break
            if all(line.gap(i, k["i"]) > FILL_CLEARANCE_M for k in kept) and angle >= MIN_TURN_DEG:
                kept.append({"i": i, "name": "", "donor": None, "same": None, "turn": angle})
                computed += 1
    kept.sort(key=lambda c: c["i"])
    if not kept:
        return None
    reverse_twin = any(catalog[d]["layout"] == entry["layout"] for d in method_donors)
    if computed == 0:
        method = "reverse" if reverse_twin and len(method_donors) == 1 else "transfer"
    elif computed == len(kept):
        method = "geometry"
    else:
        method = "mixed"
    corners = []
    for n, c in enumerate(kept, 1):
        x, z = line.pts[c["i"]]
        name = NAMES.get(identifier, {}).get(n) or clean_name(c["name"])
        item = {"n": n, "name": name, "apex": {"x": round(x, 1), "z": round(z, 1)}}
        corners.append(item)
    donor_names = [catalog[d]["official_name"] for d in method_donors]
    return {
        "status": ("derived" if method in ("reverse", "transfer")
                   and all(overlays[d].get("status") in ("documented", "partial") for d in method_donors)
                   else "computed"),
        "method": method,
        "source": sources,
        "expected_turns": entry.get("turns") if isinstance(entry.get("turns"), int) else None,
        "computed_corners": computed,
        "donors": donor_names,
        "corners": corners,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="circuits_gt7")
    args = parser.parse_args(argv)
    root = Path(args.data_dir)
    catalog = {e["official_id"]: e for e in load(root / "index.json")["configurations"]}
    main_overlay = load(root / "corners.json")
    supplement = load(root / "corners_supplement.json")
    sectors = load(root / "sectors.json")
    sectors = sectors.get("configurations", sectors)
    overlays = {k: v for k, v in main_overlay["configurations"].items() if v.get("status") != "missing"}
    overlays.update(supplement["configurations"])
    lines = {}
    for path in load(root / "track_paths.json")["paths"]:
        identifier = path["official_id"]
        finish = (sectors.get(identifier) or {}).get("finish")
        lines[identifier] = Line(path["path"], tuple(finish[:2]) if finish else None)
    sources = "Dérivé des ressources embarquées par scripts/build_derived_corners.py"
    result = {}
    # Sens normal d'abord : un sens inverse reprend ensuite les virages de son jumeau.
    for identifier in sorted(catalog, key=lambda k: (bool(catalog[k].get("reverse")), k)):
        if identifier in overlays:
            continue
        known = {**overlays, **result}
        if identifier in ALIASES and ALIASES[identifier] in known:
            base = known[ALIASES[identifier]]
            result[identifier] = {
                "status": "computed" if base.get("status") == "computed" else "derived",
                "method": "alias", "source": sources,
                "expected_turns": catalog[identifier].get("turns"), "computed_corners": 0,
                "donors": [catalog[ALIASES[identifier]]["official_name"]],
                "corners": [{"n": c["n"], "name": c.get("name", ""), "apex": dict(c["apex"]),
                             **({"label": c["label"]} if c.get("label") else {})}
                            for c in base["corners"]],
            }
            continue
        if identifier not in lines:
            continue
        derived = derive(identifier, catalog, {**overlays, **result}, lines, sources)
        if derived:
            result[identifier] = derived
    output = {"schema_version": 1, "revision": "derived-" + str(main_overlay.get("revision", ""))[:12]
              + "-" + str(supplement.get("revision", "")),
              "configurations": result}
    (root / "corners_derived.json").write_text(json.dumps(output, ensure_ascii=False, indent=1) + "\n",
                                              encoding="utf-8")
    for identifier, item in result.items():
        print(f"{catalog[identifier]['official_name'][:48]:48} {item['method']:9} "
              f"{len(item['corners']):3}/{item['expected_turns']} calc={item['computed_corners']}")
    print(len(result), "configurations numérotées")


if __name__ == "__main__":
    main()
