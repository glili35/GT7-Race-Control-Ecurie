"""Rapport de fin de course : page HTML autonome."""
from __future__ import annotations

import re
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest

from racecontrol.fleet import FleetMonitor
from racecontrol.race_log import RaceEvent
from racecontrol.report import build_report, lap_chart, save_report


def race():
    fleet = FleetMonitor(timeout_s=1000)
    fleet.set_track_reference((), [SimpleNamespace(n=1, x=0.0, z=0.0)])
    t = 0.0
    for lap in range(1, 9):
        for car in (1, 2):
            for x in range(-100, 101, 20):
                t += 0.05
                fleet.ingest(car, SimpleNamespace(
                    speed_kmh=90.0 + car if abs(x) < 10 else 180.0, position_x=float(x), position_z=0.0,
                    current_lap=lap, last_lap_ms=0 if lap == 1 else 90_000 + car * 500 + lap * 10 + (15_000 if lap == 6 else 0),
                    flags=1, fuel_level=80.0 - lap * 3, fuel_capacity=100.0), now=t)
    return fleet


class ReportTests(unittest.TestCase):
    def test_report_has_every_section_escapes_names_and_loads_nothing_external(self):
        fleet = race()
        names = ["<script>alert(1)</script>", "BOB", "PILOTE 3", "PILOTE 4"]
        events = [RaceEvent(0.0, 2, "spin", 3, "Rotation <3.0> rad/s", 1)]
        html = build_report(fleet.snapshots(now=1000), names, events=events,
                            corner_tables={"min": fleet.corner_table("min")}, circuit="Suzuka & co")
        for title in ("Synthèse", "Temps au tour", "Relais et consommation", "Arrêts au stand", "Secteurs",
                      "Virages", "Événements"):
            self.assertIn(f"<h2>{title}</h2>", html)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("Suzuka &amp; co", html)
        self.assertIn("Rotation &lt;3.0&gt; rad/s", html)
        self.assertIsNone(re.search(r"(src|href)=|https?://|@import|url\(", html))
        self.assertIn("default-src 'none'", html)
        self.assertIn("1:30.520", html)
        self.assertIn("1:45.560 (S)", html)        # Tour d'incident de la voiture 1.

    def test_chart_draws_one_line_and_marker_per_lap_and_hollow_outliers(self):
        cars = race().snapshots(now=1000)
        svg = lap_chart([c for c in cars if c.lap_history], ["A", "B", "C", "D"])
        self.assertEqual(svg.count("<polyline"), 2)
        self.assertEqual(svg.count("<title>"), 2 * 7 + 2)  # Repères + icônes de légende.
        self.assertEqual(svg.count("exclu du rythme"), 2 + 1)   # Deux tours en creux + la légende.
        self.assertIn("Aucun tour", lap_chart([], ["A"] * 4))

    def test_empty_session_and_save(self):
        html = build_report(FleetMonitor().snapshots(), ["A", "B", "C", "D"])
        self.assertIn("Aucune voiture n&#x27;a transmis de données.", html)
        with tempfile.TemporaryDirectory() as directory:
            path = save_report(Path(directory) / "sessions", html)
            self.assertTrue(path.name.startswith("rapport_") and path.suffix == ".html")
            self.assertEqual(path.read_text(encoding="utf-8"), html)


if __name__ == "__main__":
    unittest.main()
