"""Rapport de fin de course : une page HTML autonome (aucune ressource externe).

Contenu : synthèse par pilote, graphique des temps au tour, relais et arrêts,
consommation, secteurs, virages et fil des événements. Le fichier s'ouvre
dans n'importe quel navigateur et peut être imprimé ou envoyé tel quel.
"""
from __future__ import annotations

from html import escape
import math
from pathlib import Path
import time

from . import __version__
from .laps_view import lap_text, sectors_line

COLORS = ("#38bdf8", "#c084fc", "#fbbf24", "#34d399")   # Couleurs des voitures dans l'appli.
MARKERS = ("circle", "square", "triangle", "diamond")      # Second repère, indépendant de la couleur.
CORNER_METRICS = (("min", "Vitesse mini (km/h)"), ("entry", "Vitesse d'entrée (km/h)"),
                  ("exit", "Vitesse de sortie (km/h)"), ("brake", "Début du freinage (m avant le repère)"))

STYLE = """
:root { color-scheme: dark; }
* { box-sizing: border-box; }
body { margin: 0; background: #0b1220; color: #ecf3fa; font: 14px/1.45 "Segoe UI", system-ui, sans-serif; }
main { max-width: 1180px; margin: 0 auto; padding: 28px 28px 60px; }
h1 { font-size: 26px; letter-spacing: .5px; margin: 0 0 4px; }
h2 { font-size: 17px; margin: 34px 0 10px; letter-spacing: .4px; }
.muted { color: #8fa3b8; }
.note { color: #8fa3b8; font-size: 12.5px; margin: 6px 0 0; }
table { border-collapse: collapse; width: 100%; background: #152233; border-radius: 10px; overflow: hidden; }
th, td { padding: 7px 10px; text-align: center; white-space: nowrap; }
th { background: #1b2c40; color: #b8c7d6; font-weight: 600; font-size: 12.5px; }
td:first-child, th:first-child { text-align: left; }
tr:nth-child(even) td { background: #182739; }
.swatch { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 6px; }
.best { color: #34d399; font-weight: 700; }
.chart { background: #152233; border-radius: 10px; padding: 10px 6px 4px; }
.legend { display: flex; gap: 18px; margin: 4px 12px 8px; flex-wrap: wrap; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.scroll { overflow-x: auto; }
.ev-spin, .ev-off_track { color: #f87171; } .ev-lockup, .ev-wheelspin { color: #fbbf24; }
.ev-pit { color: #38bdf8; } .ev-best_lap, .ev-team_best { color: #c4b5fd; }
@media print { body { background: #fff; color: #111; } table, .chart { background: #fff; }
  th { background: #eee; color: #222; } tr:nth-child(even) td { background: #f6f6f6; } .muted, .note { color: #555; } }
"""


def _e(value) -> str:
    return escape(str(value), quote=True)


def _marker(shape: str, x: float, y: float, color: str, title: str, hollow=False) -> str:
    fill = "#152233" if hollow else color
    common = f'fill="{fill}" stroke="{color if hollow else "#152233"}" stroke-width="2"'
    if shape == "circle":
        mark = f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" {common}/>'
    elif shape == "square":
        mark = f'<rect x="{x - 4:.1f}" y="{y - 4:.1f}" width="8" height="8" rx="1.5" {common}/>'
    elif shape == "triangle":
        mark = f'<path d="M{x:.1f},{y - 5.5:.1f} L{x + 5:.1f},{y + 3.5:.1f} L{x - 5:.1f},{y + 3.5:.1f} Z" {common}/>'
    else:
        mark = f'<path d="M{x:.1f},{y - 5.5:.1f} L{x + 5:.1f},{y:.1f} L{x:.1f},{y + 5.5:.1f} L{x - 5:.1f},{y:.1f} Z" {common}/>'
    # Zone de survol plus grande que le repère, avec l'info-bulle du navigateur.
    return (f'<g><title>{_e(title)}</title><circle cx="{x:.1f}" cy="{y:.1f}" r="10" fill="transparent"/>'
            f'{mark}</g>')


def _legend_icon(shape: str, color: str) -> str:
    return (f'<svg width="14" height="14" viewBox="-7 -7 14 14" aria-hidden="true">'
            f'{_marker(shape, 0, 0, color, "")}</svg>')


def lap_chart(cars, names) -> str:
    """Temps au tour de chaque voiture ; les tours d'arrêt ou d'incident sont en creux."""
    series = [(s, [r for r in s.lap_history]) for s in cars if s.lap_history]
    if not series:
        return '<p class="muted">Aucun tour bouclé.</p>'
    clean = [r.time_ms for _, laps in series for r in laps if not r.outlier] or \
            [r.time_ms for _, laps in series for r in laps]
    low, high = min(clean) / 1000, max(clean) / 1000
    pad = max(0.5, (high - low) * 0.12)
    low, high = low - pad, high + pad
    first = min(r.lap for _, laps in series for r in laps)
    last = max(r.lap for _, laps in series for r in laps)
    width, height = 1120, 380
    left, right, top, bottom = 64, 110, 18, 36
    plot_w, plot_h = width - left - right, height - top - bottom

    def px(lap):
        return left + (0.5 if last == first else (lap - first) / (last - first)) * plot_w

    def py(seconds):
        return top + (1 - (min(max(seconds, low), high) - low) / (high - low)) * plot_h

    parts = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
             f'aria-label="Temps au tour par voiture">']
    # Grille discrète et axes.
    step = next((v for v in (0.2, 0.5, 1, 2, 5, 10, 20, 30, 60) if (high - low) / v <= 6), 120)
    value = math.ceil(low / step) * step
    while value <= high + 1e-9:
        y = py(value)
        parts.append(f'<line x1="{left}" x2="{left + plot_w}" y1="{y:.1f}" y2="{y:.1f}" stroke="#24374d" '
                     f'stroke-width="1"/>')
        label = lap_text(value * 1000)[:-4] if step >= 1 else lap_text(value * 1000)[:-2]
        parts.append(f'<text x="{left - 8}" y="{y + 4:.1f}" fill="#8fa3b8" font-size="11" '
                     f'text-anchor="end">{_e(label)}</text>')
        value += step
    tick = max(1, round((last - first) / 12))
    for lap in range(first, last + 1, tick):
        parts.append(f'<text x="{px(lap):.1f}" y="{top + plot_h + 18}" fill="#8fa3b8" font-size="11" '
                     f'text-anchor="middle">{lap}</text>')
    parts.append(f'<text x="{left + plot_w / 2:.1f}" y="{height - 2}" fill="#8fa3b8" font-size="11" '
                 f'text-anchor="middle">Tour</text>')
    labels = []
    for s, laps in series:
        index = (s.number - 1) % 4
        color, shape = COLORS[index], MARKERS[index]
        name = names[s.number - 1]
        points = " ".join(f"{px(r.lap):.1f},{py(r.time_ms / 1000):.1f}" for r in laps)
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2" '
                     f'stroke-linejoin="round" stroke-linecap="round"/>')
        for r in laps:
            off = r.time_ms / 1000 > high or r.time_ms / 1000 < low
            note = " · tour exclu du rythme" if r.outlier else ""
            note += " · hors échelle" if off else ""
            parts.append(_marker(shape, px(r.lap), py(r.time_ms / 1000), color,
                                 f"{name} · tour {r.lap} · {lap_text(r.time_ms)}{note}", hollow=r.outlier))
        end = laps[-1]
        labels.append([py(end.time_ms / 1000), px(end.lap), f"{s.number:02d} {name}", color])
    # Étiquettes directes en bout de courbe, écartées pour ne pas se chevaucher.
    labels.sort()
    for i in range(1, len(labels)):
        labels[i][0] = max(labels[i][0], labels[i - 1][0] + 15)
    for y, x, text, color in labels:
        parts.append(f'<text x="{left + plot_w + 10}" y="{y + 4:.1f}" fill="#ecf3fa" font-size="12">'
                     f'<tspan fill="{color}">■</tspan> {_e(text[:16])}</text>')
    parts.append("</svg>")
    legend = "".join(f'<span>{_legend_icon(MARKERS[(s.number - 1) % 4], COLORS[(s.number - 1) % 4])}'
                     f'{s.number:02d} · {_e(names[s.number - 1])}</span>' for s, _ in series)
    return (f'<div class="chart"><div class="legend">{legend}<span class="muted">Repère en creux : arrêt ou '
            f'incident (exclu du rythme)</span></div>{"".join(parts)}</div>')


def _table(headers, rows, *, empty="Aucune donnée.") -> str:
    if not rows:
        return f'<p class="muted">{_e(empty)}</p>'
    head = "".join(f"<th>{_e(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def _car(number, names) -> str:
    return (f'<span class="swatch" style="background:{COLORS[(number - 1) % 4]}"></span>'
            f'{number:02d} · {_e(names[number - 1])}')


def build_report(cars, names, *, events=(), corner_tables=None, circuit="", generated=None) -> str:
    generated = time.time() if generated is None else generated
    active = [s for s in cars if s.has_data or s.lap_history]
    corner_tables = corner_tables or {}
    team_best = min((r.time_ms for s in active for r in s.lap_history), default=None)
    summary = []
    for s in active:
        best = min((r.time_ms for r in s.lap_history), default=None)
        summary.append((
            _car(s.number, names), len(s.lap_history),
            f'<span class="best">{lap_text(best)}</span>' if best is not None and best == team_best else lap_text(best),
            lap_text(s.average_lap_ms),
            "—" if s.consistency_ms is None else f"{s.consistency_ms / 1000:.2f} s",
            lap_text(getattr(s.sectors, "optimal_ms", None)), len(s.pit_stops),
            "—" if s.consumption_percent_per_lap is None else f"{s.consumption_percent_per_lap:.1f} %"))
    laps = sorted({r.lap for s in active for r in s.lap_history})
    by_car = {s.number: {r.lap: r for r in s.lap_history} for s in active}
    best_by_car = {s.number: min((r.time_ms for r in s.lap_history), default=None) for s in active}
    lap_rows = []
    for lap in laps:
        cells = [str(lap)]
        for s in active:
            r = by_car[s.number].get(lap)
            if r is None:
                cells.append("—")
            elif r.time_ms == best_by_car[s.number]:
                cells.append(f'<span class="best">{lap_text(r.time_ms)}</span>')
            else:
                cells.append(lap_text(r.time_ms) + (" (S)" if r.outlier else ""))
        lap_rows.append(cells)
    stint_rows = [(_car(s.number, names), st.number,
                   "—" if st.start_lap is None else f"{st.start_lap} → {st.end_lap if st.end_lap else 'fin'}",
                   st.laps, lap_text(st.best_ms), lap_text(st.average_ms),
                   "—" if st.fuel_used_percent is None else f"{st.fuel_used_percent:.0f} %",
                   "—" if not st.fuel_used_percent or not st.laps else f"{st.fuel_used_percent / st.laps:.1f} %",
                   f"{int(st.duration_s // 60)} min {int(st.duration_s % 60):02d} s")
                  for s in active for st in s.stints]
    stop_rows = [(_car(s.number, names), p.number, "—" if p.lap is None else p.lap,
                  time.strftime("%H:%M:%S", time.localtime(p.wall)), f"{p.duration_s:.1f} s",
                  "—" if p.fuel_added_percent is None else f"+{p.fuel_added_percent:.0f} %",
                  "changés (probable)" if p.tyres_changed else "—",
                  "—" if p.lost_s is None else f"{p.lost_s:.1f} s")
                 for s in active for p in s.pit_stops]
    sector_rows = []
    for s in active:
        state = s.sectors
        if not getattr(state, "count", 0):
            continue
        last = state.laps[-1].times_ms if state.laps else ()
        sector_rows.append((_car(s.number, names), _e(sectors_line(state.best_ms)), lap_text(state.optimal_ms),
                            _e(sectors_line(last))))
    corner_html = ""
    by_metric = {key: dict(corner_tables.get(key) or []) for key, _ in CORNER_METRICS}
    corners = sorted(set().union(*(set(rows) for rows in by_metric.values())))
    if corners:
        table_rows = []
        for n in corners:
            mins = {car: cell[1] for car, cell in by_metric["min"].get(n, {}).items()}
            leader = max(mins, key=mins.get) if len(mins) > 1 else None
            line = [f"V{n}"]
            for s in active:
                best = {key: by_metric[key].get(n, {}).get(s.number) for key, _ in CORNER_METRICS}
                if best["min"] is None:
                    line.append("—")
                    continue
                speeds = " → ".join("—" if best[k] is None else f"{best[k][1]:.0f}" for k in ("entry", "min", "exit"))
                if s.number == leader:
                    speeds = f'<span class="best">{speeds}</span>'
                brake = best["brake"]
                line.append(speeds + ("" if brake is None else f' <span class="muted">· frein {brake[1]:.0f} m</span>'))
            table_rows.append(line)
        corner_html = _table(["Virage"] + [f"{s.number:02d} · {names[s.number - 1]}" for s in active], table_rows)
    event_rows = [(time.strftime("%H:%M:%S", time.localtime(e.wall)), _car(e.car, names),
                   "—" if e.lap is None else e.lap, f'<span class="ev-{_e(e.kind)}">{_e(e.label)}</span>', _e(e.text))
                  for e in events]
    stamp = time.strftime("%d/%m/%Y à %H:%M", time.localtime(generated))
    title = "Rapport de fin de course" + (f" · {circuit}" if circuit else "")
    sections = [
        f"<h1>{_e(title)}</h1>",
        f'<p class="muted">Généré le {_e(stamp)} par GT7 Race Control Écurie {_e(__version__)} · données '
        f'reçues par le poste ingénieur.</p>',
        "<h2>Synthèse</h2>",
        _table(["Pilote", "Tours", "Meilleur", "Moyenne 5 tours", "Régularité ±", "Tour optimal", "Arrêts",
                "Conso / tour"], summary, empty="Aucune voiture n'a transmis de données."),
        '<p class="note">En vert : meilleur tour de l\'équipe. Tour optimal : somme des meilleurs secteurs.</p>',
        "<h2>Temps au tour</h2>", lap_chart(active, names),
        _table(["Tour"] + [f"{s.number:02d} · {names[s.number - 1]}" for s in active], lap_rows,
               empty="Aucun tour bouclé."),
        '<p class="note">(S) tour exclu du rythme (arrêt ou incident) · en vert : meilleur tour du pilote.</p>',
        "<h2>Relais et consommation</h2>",
        _table(["Pilote", "Relais", "Tours", "Bouclés", "Meilleur", "Moyenne", "Carburant", "Par tour", "Durée"],
               stint_rows, empty="Aucun relais mesuré."),
        "<h2>Arrêts au stand</h2>",
        _table(["Pilote", "Arrêt", "Tour", "Heure", "Immobile", "Carburant", "Pneus", "Temps perdu ≈"],
               stop_rows, empty="Aucun arrêt détecté."),
        '<p class="note">Arrêt reconnu quand le carburant remonte (ou que les pneus refroidissent nettement) '
        'voiture immobile. Temps perdu : excès des tours autour de l\'arrêt sur le rythme de référence.</p>',
        "<h2>Secteurs</h2>",
        _table(["Pilote", "Meilleurs secteurs", "Tour optimal", "Dernier tour"], sector_rows,
               empty="Secteurs non disponibles pour ce circuit."),
        "<h2>Virages</h2>",
        corner_html or '<p class="muted">Aucun passage en virage mesuré (circuit sans virages numérotés).</p>',
        '<p class="note">Meilleures valeurs de la séance : vitesse d\'entrée → mini → sortie (km/h) et début du '
        'freinage (m avant le repère, plus petit = plus tard). En vert : vitesse mini la plus haute du virage.</p>',
        "<h2>Événements</h2>",
        _table(["Heure", "Pilote", "Tour", "Événement", "Détail"], event_rows, empty="Aucun événement."),
        '<p class="note">Détections indicatives : GT7 ne transmet ni la surface sous les roues ni l\'entrée '
        'aux stands.</p>',
    ]
    return ("<!DOCTYPE html>\n<html lang=\"fr\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            f"<title>{_e(title)}</title><style>{STYLE}</style></head><body><main>"
            + "\n".join(sections) + "</main></body></html>\n")


def save_report(directory: Path, html: str) -> Path:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / time.strftime("rapport_%Y%m%d_%H%M%S.html")
    path.write_text(html, encoding="utf-8")
    return path
