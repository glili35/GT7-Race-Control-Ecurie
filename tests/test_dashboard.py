"""Tableau de bord en panneaux déplaçables : visibilité, verrou et disposition enregistrée."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from qt_support import close_app, pump, qt_app, shown


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_app()
        from racecontrol.app import RaceControlApp
        cls.App = RaceControlApp

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)
        env = patch.dict(os.environ, {"GT7RC_DATA_DIR": str(self.data)})
        env.start()
        self.addCleanup(env.stop)
        self.app = None

    def _open(self, demo=True):
        self.app = self.App(demo=demo)
        self.addCleanup(close_app, self.app)
        self.app.root.resize(1440, 960)
        self.app.root.show()
        pump(0.05)
        self.app.tick()
        pump(0.05)
        return self.app

    def _restart(self, demo=True):
        close_app(self.app)
        return self._open(demo=demo)

    def test_default_layout_shows_map_cars_and_messages(self):
        app = self._open()
        board = app.dashboard
        for key in ("map", "car1", "car2", "car3", "car4", "notes", "fuel"):
            self.assertTrue(board.is_open(key), key)
        self.assertFalse(board.is_open("standings"))
        self.assertFalse(board.is_open("events"))
        self.assertTrue(shown(app.canvas))
        self.assertTrue(shown(app.note_entry))
        # Carte au centre, voitures 1 et 3 à gauche, 2 et 4 à droite.
        x = {k: board.panels[k].dock.geometry().center().x() for k in ("car1", "car3", "map", "car2", "car4")}
        self.assertLess(x["car1"], x["map"])
        self.assertLess(x["map"], x["car2"])
        self.assertAlmostEqual(x["car1"], x["car3"], delta=4)

    def test_car_panels_follow_transmitting_cars(self):
        app = self._open(demo=False)
        board = app.dashboard
        self.assertTrue(all(board.is_open(f"car{i}") for i in range(1, 5)))
        from test_app_relay import sample  # Mesure GT7 complète d'une voiture.
        app.fleet.ingest(3, sample())
        app.tick()
        pump()
        self.assertTrue(board.is_open("car3"))
        self.assertFalse(board.is_open("car1"))
        self.assertFalse(board.is_open("car4"))

    def test_closed_panel_stays_closed_until_reopened(self):
        app = self._open()
        board = app.dashboard
        board.panels["car2"].bar.close_button.click()
        app.layout_key = None
        app.tick()
        self.assertFalse(board.is_open("car2"))
        app = self._restart()
        self.assertFalse(app.dashboard.is_open("car2"))
        app.dashboard.show_panel("car2")
        app.layout_key = None
        app.tick()
        self.assertTrue(app.dashboard.is_open("car2"))

    def test_optional_panels_open_and_fill(self):
        app = self._open()
        board = app.dashboard
        board.show_panel("standings")
        board.show_panel("events")
        for _ in range(3):
            app.tick()
        self.assertTrue(board.is_open("standings"))
        self.assertEqual(app.standings.table.rowCount(), 4)
        self.assertEqual(app.standings.table.item(0, 0).text(), "P1")
        app = self._restart()
        self.assertTrue(app.dashboard.is_open("standings"))
        self.assertTrue(app.dashboard.is_open("events"))

    def test_lock_removes_moving_and_survives_restart(self):
        from PySide6.QtWidgets import QDockWidget
        app = self._open()
        app.toggle_layout_lock()
        dock = app.dashboard.panels["map"].dock
        self.assertEqual(dock.features(), QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self.assertFalse(shown(app.dashboard.panels["map"].bar.close_button))
        app = self._restart()
        self.assertTrue(app.dashboard.locked)
        self.assertIn("verrouillée", app.lock_button.text())
        app.toggle_layout_lock()
        self.assertTrue(app.dashboard.panels["map"].dock.features()
                        & QDockWidget.DockWidgetFeature.DockWidgetMovable)

    def test_moved_panel_is_restored_and_reset_brings_default_back(self):
        from PySide6.QtCore import Qt
        app = self._open()
        board = app.dashboard
        board.removeDockWidget(board.panels["notes"].dock)
        board.addDockWidget(Qt.DockWidgetArea.TopDockWidgetArea, board.panels["notes"].dock)
        board.panels["notes"].dock.show()
        pump(0.05)
        self.assertEqual(board.dockWidgetArea(board.panels["notes"].dock), Qt.DockWidgetArea.TopDockWidgetArea)
        app = self._restart()
        board = app.dashboard
        self.assertEqual(board.dockWidgetArea(board.panels["notes"].dock), Qt.DockWidgetArea.TopDockWidgetArea)
        app.reset_layout()
        self.assertEqual(board.dockWidgetArea(board.panels["notes"].dock), Qt.DockWidgetArea.BottomDockWidgetArea)
        self.assertFalse(board.is_open("standings"))

    def test_floating_panel_can_be_reattached(self):
        app = self._open()
        bar = app.dashboard.panels["map"].bar
        bar.float_button.click()
        pump(0.05)
        self.assertTrue(app.dashboard.panels["map"].dock.isFloating())
        bar.float_button.click()
        pump(0.05)
        self.assertFalse(app.dashboard.panels["map"].dock.isFloating())

    def test_invalid_saved_layout_falls_back_to_default(self):
        for saved in ({"version": 99, "state": "AAAA"}, {"version": 1, "state": "%%%"}, "x", {"version": 1}):
            with self.subTest(saved=saved):
                (self.data / "settings.json").write_text(json.dumps({"dashboard": saved}), encoding="utf-8")
                app = self._open()
                self.assertTrue(app.dashboard.is_open("map"))
                self.assertTrue(app.dashboard.is_open("notes"))
                close_app(app)

    def test_settings_panel_collapse_is_remembered(self):
        app = self._open()
        app.toggle_engineer_controls()
        app = self._restart()
        self.assertTrue(app.controls_collapsed)
        self.assertFalse(shown(app.circuit_controls))

    def test_fuel_panel_follows_consumption(self):
        from racecontrol import demo as demo_data
        app = self._open()
        t = 0.0
        while t < 70:
            for car in range(1, 5):
                app.fleet.ingest(car, demo_data.sample(car, t))
            t += 0.25
        app.demo = False  # Garder les mesures injectées.
        app.tick()
        panel = app.fuel_panel
        for car in range(1, 5):
            row = panel.rows[car]
            self.assertFalse(row.isHidden())
            self.assertRegex(row.values["average"].text(), r"^\d+\.\d\d %/t$")
            self.assertRegex(row.values["last"].text(), r"^\d+\.\d\d %$")
            self.assertRegex(row.values["range"].text(), r"tours$")
            self.assertTrue(row.bars.laps)
            self.assertIsNotNone(row.gauge.state[0])
        self.assertTrue(panel.empty.isHidden())
        # La place inutile revient à la carte.
        self.assertLessEqual(app.dashboard.panels["fuel"].dock.height(),
                             panel.maximumHeight() + 60)

    def test_fuel_panel_waits_for_cars(self):
        app = self._open(demo=False)
        self.assertTrue(all(row.isHidden() for row in app.fuel_panel.rows.values()))
        self.assertFalse(app.fuel_panel.empty.isHidden())

    def test_short_card_keeps_lap_times_and_alert(self):
        from racecontrol.app import CarCard
        card = CarCard(1)
        self.addCleanup(card.deleteLater)
        card.resize(320, 190)
        pump()
        card._fit()
        self.assertTrue(card.pedals.isHidden())
        self.assertFalse(card.times.isHidden())
        self.assertFalse(card.alert.isHidden())
        card.resize(320, 600)
        card._fit()
        self.assertFalse(card.pedals.isHidden())
        self.assertFalse(card.engine.isHidden())

    def test_window_geometry_is_remembered(self):
        app = self._open(demo=False)
        app.root.resize(1250, 840)
        pump(0.05)
        app.save_settings(quiet=True)
        saved = json.loads((self.data / "settings.json").read_text(encoding="utf-8"))
        self.assertIsInstance(saved.get("window"), str)
        close_app(app)
        with patch("PySide6.QtWidgets.QMainWindow.restoreGeometry", autospec=True, return_value=True) as restore:
            app = self.App(demo=False)      # La géométrie enregistrée est reprise au démarrage.
        self.addCleanup(close_app, app)
        restore.assert_called_once()
        self.assertEqual(bytes(restore.call_args.args[-1].toBase64()).decode("ascii"), saved["window"])
        # (L'écran hors écran des tests est trop petit pour vérifier la taille : Qt la recadre.)
        self.assertFalse(app._restore_window_geometry("pas du base64 !"))
        self.assertFalse(app._restore_window_geometry(12))

    def test_small_window_folds_settings_once_a_car_transmits(self):
        app = self._open(demo=False)
        app.root.resize(1120, 800)
        pump(0.05)
        app.hub = object()          # Réception ouverte (factice).
        self.addCleanup(setattr, app, "hub", None)
        cars = [SimpleNamespace(number=1, connected=True, has_data=True)] + [
            SimpleNamespace(number=n, connected=False, has_data=False) for n in (2, 3, 4)]
        app.update_layout(cars)
        self.assertTrue(app.controls_collapsed)
        app.toggle_engineer_controls()            # Rouvert à la main : on ne le referme plus.
        app.layout_key = None
        app.update_layout(cars)
        self.assertFalse(app.controls_collapsed)
        saved = json.loads((self.data / "settings.json").read_text(encoding="utf-8"))
        self.assertFalse(saved.get("controls_collapsed"))


class ConnectionStateTests(unittest.TestCase):
    def test_pilot_state_names_the_first_broken_link(self):
        from racecontrol.app import BAD, GOOD, WAIT, pilot_state
        self.assertEqual(pilot_state(False, 0, False, False, "", True)[0], "HORS LIGNE")
        self.assertEqual(pilot_state(True, 1, False, False, "", True), ("RECHERCHE DE LA PS5…", WAIT))
        self.assertEqual(pilot_state(True, 30, False, False, "", True), ("PS5 INTROUVABLE", BAD))
        self.assertEqual(pilot_state(True, 30, True, False, "Télémétrie transmise", True)[0], "RECONNEXION PS5…")
        self.assertEqual(pilot_state(True, 30, True, True, "Invitation refusée : demande une nouvelle invitation",
                                     True), ("INVITATION REFUSÉE", BAD))
        self.assertEqual(pilot_state(True, 30, True, True, "Ingénieur injoignable : reconnexion automatique",
                                     True), ("INGÉNIEUR INJOIGNABLE", BAD))
        self.assertEqual(pilot_state(True, 30, True, True, "Télémétrie transmise à l’ingénieur", True),
                         ("TRANSMIS À L'INGÉNIEUR", GOOD))
        self.assertEqual(pilot_state(True, 30, True, True, "", False)[0], "PS5 OK · ESSAI LOCAL")

    def test_engineer_state(self):
        from racecontrol.app import BAD, GOOD, WAIT, engineer_state
        self.assertEqual(engineer_state(False, False, "", 0, False)[0], "RÉCEPTION FERMÉE")
        self.assertEqual(engineer_state(True, False, "", 0, False), ("EN ATTENTE DES PILOTES", WAIT))
        self.assertEqual(engineer_state(True, False, "", 2, False), ("RÉCEPTION OUVERTE", GOOD))
        self.assertEqual(engineer_state(True, True, "Relais injoignable : reconnexion automatique du poste "
                                        "ingénieur.", 2, False), ("RELAIS : RECONNEXION…", BAD))
        self.assertEqual(engineer_state(True, True, "Accès ingénieur refusé. Vérifie…", 0, False)[0],
                         "ACCÈS RELAIS REFUSÉ")


if __name__ == "__main__":
    unittest.main()
