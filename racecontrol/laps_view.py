"""Onglet « Tours et écarts » : rythme de chaque pilote et historique des tours."""
from __future__ import annotations

import csv
from pathlib import Path
import time
import tkinter as tk
from tkinter import ttk

MUTED = "#8fa3b8"


def lap_text(ms) -> str:
    if ms is None or ms != ms or ms <= 0:
        return "—"
    ms = int(round(ms))
    return f"{ms // 60000}:{(ms % 60000) / 1000:06.3f}"


def sector_text(ms) -> str:
    if ms is None or ms <= 0:
        return "—"
    return lap_text(ms) if ms >= 60000 else f"{ms / 1000:.3f}"


def delta_text(ms) -> str:
    if ms is None:
        return ""
    return f"{'+' if ms > 0 else '−' if ms < 0 else '±'}{abs(ms) / 1000:.3f}"


def sectors_line(values) -> str:
    return " · ".join(sector_text(v) for v in values) if values else "—"


def live_split_text(state) -> str:
    """« S2 25.001 (−0.123) » : dernier secteur bouclé et écart au meilleur."""
    if not state.last_split:
        return "—"
    number, value, delta = state.last_split
    suffix = f" ({delta_text(delta)})" if delta is not None else ""
    return f"S{number} {sector_text(value)}{suffix}"


def gap_text(snapshot) -> str:
    if snapshot.gap_laps is None:
        return "—"
    if snapshot.gap_laps > 0:
        return f"+{snapshot.gap_laps} tour{'s' if snapshot.gap_laps > 1 else ''}"
    if snapshot.gap_s is None:
        return "—"
    return "En tête" if snapshot.gap_s < 0.05 else f"+{snapshot.gap_s:.1f} s"


class LapsPanel(ttk.Frame):
    SUMMARY = (("car", "Voiture", 70), ("driver", "Pilote", 170), ("laps", "Tours", 60),
               ("last", "Dernier", 100), ("best", "Meilleur", 100), ("avg", "Moyenne 5 tours", 130),
               ("spread", "Régularité ±", 100), ("gap", "Écart équipe", 110))

    SECTORS = (("car", "Voiture", 70), ("current", "En cours", 80), ("live", "Dernier secteur", 160),
               ("last", "Secteurs du dernier tour", 250), ("best", "Meilleurs secteurs", 250),
               ("optimal", "Tour optimal", 110))

    def __init__(self, parent, *, sessions_dir: Path, log=None, on_calibrate=None):
        super().__init__(parent, padding=12)
        self.on_calibrate = on_calibrate
        self.sessions_dir = sessions_dir
        self.log = log or (lambda _: None)
        self._signature = None
        self._cars = ()
        self._names = ()
        head = ttk.Frame(self)
        head.pack(fill="x", pady=(0, 8))
        ttk.Label(head, text="RYTHME DES PILOTES", font=("Segoe UI", 14, "bold")).pack(side="left")
        ttk.Button(head, text="Exporter les tours (CSV)", command=self.export_csv).pack(side="right")
        self.export_status = tk.StringVar(value="")
        ttk.Label(head, textvariable=self.export_status, foreground=MUTED).pack(side="right", padx=10)
        self.summary = ttk.Treeview(self, columns=[c for c, _, _ in self.SUMMARY], show="headings",
                                    height=4, selectmode="none")
        for key, title, width in self.SUMMARY:
            self.summary.heading(key, text=title)
            self.summary.column(key, width=width, anchor="w" if key == "driver" else "center", stretch=True)
        self.summary.pack(fill="x")
        ttk.Label(self, text="Moyenne et régularité sur les 5 derniers tours représentatifs : les tours "
                             "d'arrêt ou d'incident (plus de 12 % au-dessus de la médiane) sont exclus. "
                             "L'écart compare les passages sur la ligne reçus par ce poste.",
                  foreground=MUTED, wraplength=1100).pack(anchor="w", pady=(6, 12))
        head = ttk.Frame(self)
        head.pack(fill="x")
        ttk.Label(head, text="TEMPS PAR SECTEUR", font=("Segoe UI", 12, "bold")).pack(side="left")
        self.sector_info = tk.StringVar(value="Secteurs : sélectionne un circuit")
        ttk.Label(head, textvariable=self.sector_info, foreground=MUTED).pack(side="left", padx=12)
        if self.on_calibrate is not None:
            ttk.Button(head, text="Caler sur les secteurs GT7…", command=self.on_calibrate).pack(side="right")
        self.sectors = ttk.Treeview(self, columns=[c for c, _, _ in self.SECTORS], show="headings",
                                    height=4, selectmode="none")
        for key, title, width in self.SECTORS:
            self.sectors.heading(key, text=title)
            self.sectors.column(key, width=width, anchor="center", stretch=True)
        self.sectors.tag_configure("faster", foreground="#a78bfa")
        self.sectors.tag_configure("slower", foreground="#fbbf24")
        self.sectors.pack(fill="x", pady=(6, 0))
        ttk.Label(self, text="Temps chronométrés par ce poste au passage des limites de secteur, avec "
                             "l'horloge du jeu ; le dernier secteur est ajusté sur le temps du tour "
                             "donné par GT7. Tour optimal : somme des meilleurs secteurs (« OPT. » dans GT7).",
                  foreground=MUTED, wraplength=1100).pack(anchor="w", pady=(6, 12))
        ttk.Label(self, text="HISTORIQUE DES TOURS", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True, pady=(6, 0))
        self.history = ttk.Treeview(frame, columns=("lap", "1", "2", "3", "4"), show="headings",
                                    selectmode="none")
        self.history.heading("lap", text="Tour")
        self.history.column("lap", width=70, anchor="center", stretch=False)
        for n in range(1, 5):
            self.history.heading(str(n), text=f"Voiture {n}")
            self.history.column(str(n), width=180, anchor="center")
        self.history.tag_configure("odd", background="#1b2e43")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.history.yview)
        self.history.configure(yscrollcommand=scroll.set)
        self.history.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        ttk.Label(self, text="★ meilleur tour du pilote · (S) tour exclu du rythme (arrêt ou incident)",
                  foreground=MUTED).pack(anchor="w", pady=(6, 0))

    def update_data(self, cars, names) -> None:
        self._update_sectors(cars)
        signature = (tuple((s.number, len(s.lap_history), s.lap_history[-1].lap if s.lap_history else None,
                            s.gap_laps, None if s.gap_s is None else round(s.gap_s, 1)) for s in cars),
                     tuple(names))
        if signature == self._signature:
            return
        self._signature = signature
        self._cars, self._names = tuple(cars), tuple(names)
        self.summary.delete(*self.summary.get_children())
        for s, name in zip(cars, names):
            self.summary.insert("", "end", values=(
                f"{s.number:02d}", name, len(s.lap_history),
                lap_text(s.lap_history[-1].time_ms if s.lap_history else None),
                lap_text(min((r.time_ms for r in s.lap_history), default=None)),
                lap_text(s.average_lap_ms),
                "—" if s.consistency_ms is None else f"{s.consistency_ms / 1000:.2f} s",
                gap_text(s)))
        for n, name in enumerate(names, 1):
            self.history.heading(str(n), text=f"{n:02d} · {name}")
        rows: dict[int, list[str]] = {}
        for s in cars:
            best = min((r.time_ms for r in s.lap_history), default=None)
            for record in s.lap_history:
                cells = rows.setdefault(record.lap, ["—"] * 4)
                text = lap_text(record.time_ms)
                if record.time_ms == best:
                    text = "★ " + text
                elif record.outlier:
                    text += " (S)"
                cells[s.number - 1] = text
        self.history.delete(*self.history.get_children())
        for i, lap in enumerate(sorted(rows, reverse=True)):
            self.history.insert("", "end", values=(lap, *rows[lap]), tags=("odd",) if i % 2 else ())

    def _update_sectors(self, cars) -> None:
        rows = []
        for s in cars:
            state = getattr(s, "sectors", None)
            if state is None or not state.count:
                rows.append((f"{s.number:02d}", "—", "—", "—", "—", "—"), )
                continue
            last = state.laps[-1].times_ms if state.laps else ()
            rows.append((f"{s.number:02d}", "—" if state.current is None or not s.connected else f"S{state.current}",
                         live_split_text(state), sectors_line(last), sectors_line(state.best_ms),
                         lap_text(state.optimal_ms)))
        signature = tuple(rows)
        if signature == getattr(self, "_sector_signature", None):
            return
        self._sector_signature = signature
        self.sectors.delete(*self.sectors.get_children())
        for s, row in zip(cars, rows):
            state = getattr(s, "sectors", None)
            delta = state.last_split[2] if state is not None and state.last_split else None
            tag = () if delta is None else ("faster",) if delta <= 0 else ("slower",)
            self.sectors.insert("", "end", values=row, tags=tag)

    def export_csv(self) -> Path | None:
        if not any(s.lap_history for s in self._cars):
            self.export_status.set("Aucun tour bouclé à exporter.")
            return None
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        path = self.sessions_dir / time.strftime("tours_%Y%m%d_%H%M%S.csv")
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.writer(stream, delimiter=";")
                count = max((getattr(s, "sectors", None).count for s in self._cars
                             if getattr(s, "sectors", None) is not None), default=0)
                writer.writerow(["voiture", "pilote", "tour", "temps_ms", "temps", "exclu_du_rythme",
                                 *[f"secteur_{n}_ms" for n in range(1, count + 1)]])
                for s, name in zip(self._cars, self._names):
                    state = getattr(s, "sectors", None)
                    by_lap = {lap.lap: lap.times_ms for lap in state.laps} if state is not None else {}
                    for r in s.lap_history:
                        split = list(by_lap.get(r.lap, ()))
                        writer.writerow([s.number, name, r.lap, r.time_ms, lap_text(r.time_ms),
                                         "oui" if r.outlier else "non",
                                         *(split + [""] * (count - len(split)))])
        except OSError as exc:
            self.export_status.set("Export impossible : " + str(exc))
            return None
        self.export_status.set(f"Exporté : {path.name}")
        self.log("Tours exportés : " + str(path))
        return path
