"""Interface 0.10 : chrono de course, plan carburant affiché et onglet des tours."""
from __future__ import annotations

import json
import os
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from racecontrol.fleet import CarSnapshot


class HelperTests(unittest.TestCase):
    def test_clock_parsing_and_formatting(self):
        from racecontrol.app import clock_text, parse_clock
        self.assertEqual(parse_clock("45"), 2700)
        self.assertEqual(parse_clock("42:13"), 2533)
        self.assertEqual(parse_clock("1:05:00"), 3900)
        for bad in ("", "abc", "1:75", "-3", "1:2:3:4"):
            self.assertIsNone(parse_clock(bad), bad)
        self.assertEqual(clock_text(2533), "42:13")
        self.assertEqual(clock_text(3900), "1:05:00")
        self.assertEqual(clock_text(None), "—")

    def test_strategy_line_priorities(self):
        from racecontrol.app import strategy_line
        base = CarSnapshot(number=1, connected=True, age_s=0, speed_kmh=0, fuel_l=0, lap=10,
                           position_x=None, position_z=None, alerts=(), measured_laps=3)
        self.assertEqual(strategy_line(base), base.strategy_status)
        ok = CarSnapshot(**{**base.__dict__, "stops_needed": 0, "laps_needed": 12.4})
        self.assertIn("CARBURANT OK", strategy_line(ok))
        stop = CarSnapshot(**{**base.__dict__, "stops_needed": 1, "fuel_to_add_percent": 42.0,
                              "last_lap_before_stop": 16,
                              "alerts": ("CARBURANT ESTIMÉ INSUFFISANT",)})
        line = strategy_line(stop)
        self.assertTrue(line.startswith("CARBURANT ESTIMÉ INSUFFISANT"))
        self.assertIn("FIN T16", line)
        self.assertIn("AJOUTER 42 %", line)


class RaceUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            probe = tk.Tk()
            probe.withdraw()
            probe.destroy()
        except tk.TclError as exc:
            raise unittest.SkipTest("Affichage Tk indisponible : lancer avec Xvfb ou sur un bureau Windows.") from exc
        from racecontrol.app import RaceControlApp
        cls.App = RaceControlApp

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.profile = Path(directory.name)
        env = patch.dict(os.environ, {"GT7RC_DATA_DIR": directory.name})
        env.start()
        self.addCleanup(env.stop)
        for target in ("showerror", "showinfo", "showwarning"):
            guard = patch("racecontrol.app.messagebox." + target)
            self.addCleanup(guard.stop)
            setattr(self, target, guard.start())
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = self.App(self.root)
        self.addCleanup(self._close)

    def _close(self):
        for timer in self.root.tk.call("after", "info"):
            self.root.after_cancel(timer)
        if not self.app.closed:
            self.app.close()

    def test_timed_race_clock_start_resync_stop(self):
        self.app.race_duration.set("45")
        self.app.toggle_race_clock()
        clock = self.app.fleet.race_clock
        self.assertEqual(self.app.race_format.get(), "Durée fixe")
        self.assertTrue(clock.running)
        self.assertTrue(self.app.race_clock_text.get().startswith("RESTE 4"))
        self.app.race_resync.set("30:00")
        self.app.resync_race_clock()
        self.assertAlmostEqual(clock.remaining(time.monotonic()), 1800, delta=1)
        self.app.toggle_race_clock()
        self.assertFalse(clock.running)
        self.assertIn("DURÉE 45:00", self.app.race_clock_text.get())
        self.app.race_format.set("Au nombre de tours")
        self.app.race_format_changed()
        self.assertIsNone(clock.duration_s)
        self.assertEqual(self.app.race_clock_text.get(), "")

    def test_invalid_duration_falls_back_to_lap_race(self):
        self.app.race_duration.set("abc")
        self.app.race_format.set("Durée fixe")
        self.app.race_format_changed()
        self.assertEqual(self.app.race_format.get(), "Au nombre de tours")
        self.showinfo.assert_called()

    def test_race_settings_are_saved_and_restored(self):
        self.app.race_duration.set("90")
        self.app.race_format.set("Durée fixe")
        self.app.race_format_changed()
        self.app.save_settings(quiet=True)
        saved = json.loads(self.app.config_file.read_text(encoding="utf-8"))
        self.assertEqual((saved["race_format"], saved["race_duration"]), ("Durée fixe", "90"))
        self._close()
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = self.App(self.root)
        self.assertEqual(self.app.fleet.race_clock.duration_s, 5400)

    def test_laps_tab_lists_laps_and_exports_csv(self):
        def packet(lap, ms):
            return SimpleNamespace(current_lap=lap, last_lap_ms=ms, best_lap_ms=ms, total_laps=10,
                                   fuel_level=50.0, fuel_capacity=100.0, flags=1, car_id=1, speed_kmh=100.0)
        now = time.monotonic()
        self.app.fleet.ingest(2, packet(1, 0xFFFFFFFF), now=now - 3)
        self.app.fleet.ingest(2, packet(2, 91_234), now=now - 2)
        self.app.fleet.ingest(2, packet(3, 90_500), now=now - 1)
        self.app.tick()
        panel = self.app.laps_panel
        rows = [panel.summary.item(i, "values") for i in panel.summary.get_children()]
        self.assertEqual(rows[1][2], "2")
        self.assertEqual(rows[1][4], "1:30.500")
        history = [panel.history.item(i, "values") for i in panel.history.get_children()]
        self.assertEqual([r[0] for r in history], ["2", "1"])
        self.assertEqual(history[0][2], "★ 1:30.500")
        path = panel.export_csv()
        content = path.read_text(encoding="utf-8-sig")
        self.assertIn("2;PILOTE 2;1;91234;1:31.234;non", content)
        self.assertEqual(path.parent, self.profile / "sessions")

    def test_race_clock_survives_demo_and_new_fleets(self):
        self.app.race_duration.set("30")
        self.app.toggle_race_clock()
        self.app.toggle_demo()
        self.assertEqual(self.app.fleet.race_clock.duration_s, 1800)
        self.assertTrue(self.app.fleet.race_clock.running)
        self.app.toggle_demo()
        self.assertIs(self.app.fleet.race_clock, self.app.race_clock)

    def test_gt7_telemetry_tab_and_engine_line(self):
        self.app.toggle_demo()
        self.app.tabs.select(self.app.telemetry_panel)
        self.app.tick()
        table = self.app.telemetry_panel.table
        rows = {table.item(i, "values")[0]: table.item(i, "values") for i in table.get_children()}
        self.assertIn("°C", rows["Température d'eau"][1])
        self.assertIn("bar", rows["Turbo"][2])
        self.assertIn("tr/min", rows["Témoin de passage"][3])
        self.assertIn("EAU", self.app.cards[1].engine.cget("text"))
        self.app.toggle_demo()
        self.app.tick()
        rows = {table.item(i, "values")[0]: table.item(i, "values") for i in table.get_children()}
        self.assertEqual(rows["Turbo"][1], "hors ligne")
        self.assertEqual(self.app.cards[1].engine.cget("text"), "")

    def test_export_without_laps_is_refused(self):
        self.app.tick()
        self.assertIsNone(self.app.laps_panel.export_csv())
        self.assertIn("Aucun tour", self.app.laps_panel.export_status.get())


if __name__ == "__main__":
    unittest.main()
