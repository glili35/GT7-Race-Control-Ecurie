"""Régressions d'intégration de l'interface Qt, sans PS5 ni serveur extérieur.

Les tests utilisent la plateforme Qt hors écran : aucune fenêtre n'apparaît.
Les profils et secrets éventuels sont exclusivement dans un dossier temporaire.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from qt_support import close_app, pump, qt_app, shown


class AppIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_app()
        from racecontrol.app import RaceControlApp
        from racecontrol.demo import sample
        from racecontrol.telemetry import TelemetryDiagnostics

        cls.App = RaceControlApp
        cls.sample = staticmethod(sample)
        cls.Diagnostics = TelemetryDiagnostics

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.profile = Path(self.temp.name)
        env = patch.dict(os.environ, {"GT7RC_DATA_DIR": str(self.profile)})
        env.start()
        self.addCleanup(env.stop)
        for target in ("showerror", "showinfo", "showwarning"):
            guard = patch("racecontrol.app.messagebox." + target)
            guard.start()
            self.addCleanup(guard.stop)
        self.windows = []
        self.addCleanup(self._close_windows)
        self.root, self.app = self._new_app()

    def _new_app(self):
        app = self.App()
        self.windows.append(app)
        pump()
        return app.root, app

    @staticmethod
    def _close_window(root, app):
        close_app(app)

    def _close_windows(self):
        while self.windows:
            close_app(self.windows.pop())
        self.root = None
        self.app = None

    def _attach_local_pilot(self):
        diagnostics = self.Diagnostics()
        self.app.pilot = SimpleNamespace(
            running=True,
            car_number=1,
            diagnostics=diagnostics,
            rows_written=0,
            stop=lambda: None,
        )
        return diagnostics

    def test_engineer_note_buttons_target_cars_and_pilot_banner_shows_message(self):
        from racecontrol.notes import NoteBoard
        self.app.note_bar.show()
        self.app.send_note("POUSSE")
        self.assertIn("Ouvre la réception", self.app.note_status.text())
        board = NoteBoard()
        self.app.hub = SimpleNamespace(notes=board, send_note=board.send)
        self.app.send_note("POUSSE")
        self.assertEqual([len(board.pending(car)) for car in range(1, 5)], [1, 1, 1, 1])
        self.app.note_target_combo.select_text(self.app.note_target_combo.values()[2])
        self.app.names[1].set("ALICE")
        self.assertEqual(self.app.note_target.get(), "Voiture 2 · ALICE")
        self.app.note_entry.setText("  Rentre   au stand ")
        self.app.send_note()
        self.assertEqual(self.app.note_entry.text(), "")
        self.assertEqual([n.text for n in board.pending(2)], ["POUSSE", "Rentre au stand"])
        self.assertEqual(len(board.pending(1)), 1)
        board.acknowledge(2, board.epoch, board.latest(2).id)
        self.app.tick()
        self.assertIn("V2 reçu ✓", self.app.note_status.text())
        # Chaque fiche montre le dernier message de sa voiture et son état.
        cards = self.app.cards
        self.assertIn("« Rentre au stand »", cards[2].note.text())
        self.assertIn("REÇU ✓", cards[2].note.text())
        self.assertIn("« POUSSE »", cards[1].note.text())
        self.assertNotIn("REÇU", cards[1].note.text())
        self.assertFalse(cards[3].note.isHidden())
        self.app.send_note("   ")
        self.assertIn("vide", self.app.note_status.text())
        self.app.hub = None
        self.assertFalse(self.app.pilot_note.isVisible())
        self.app.pilot_note_received("BOX CE TOUR", time.time())
        self.app.tick()
        pump()
        self.assertTrue(shown(self.app.pilot_note))
        self.assertEqual(self.app.pilot_note_text.text(), "BOX CE TOUR")
        self.assertIn("Message de l'ingénieur : BOX CE TOUR", self.app.journal.toPlainText())
        self.app.dismiss_pilot_note()
        self.assertFalse(self.app.pilot_note.isVisible())

    def test_session_tab_lists_pit_stop_events_and_saves_feed_and_corners_tab_compares(self):
        from racecontrol.laps_view import table_values
        fleet = self.app.fleet
        fleet.set_track_reference((), [SimpleNamespace(n=1, x=0.0, z=0.0)])
        t = 0.0

        def feed(car, **values):
            nonlocal t
            t += 0.1
            data = dict(speed_kmh=150.0, fuel_level=50.0, fuel_capacity=100.0, current_lap=2, flags=1,
                        position_x=500.0, position_z=0.0, brake_percent=0.0, throttle_percent=80.0)
            data.update(values)
            fleet.ingest(car, SimpleNamespace(**data), now=t)

        for _ in range(10):
            feed(1)
        for step in range(30):
            feed(1, speed_kmh=0.0, fuel_level=50.0 + step)
        feed(1, speed_kmh=30.0, fuel_level=80.0)
        for car, low in ((1, 90.0), (2, 100.0)):
            for x in range(-200, 200, 10):
                feed(car, position_x=float(x), speed_kmh=low if abs(x) < 20 else 180.0)
        self.app.tick()
        self.app.select_tab(self.app.session_panel)
        self.app.tick()
        stops = table_values(self.app.session_panel.stops)
        self.assertEqual(stops[0][:6], ("01", "Pilote 1", "1", "2", "3.0 s", "+30 %"))
        feed_rows = table_values(self.app.session_panel.feed)
        self.assertEqual(feed_rows[0][3], "Arrêt au stand")
        files = list((self.profile / "sessions").glob("evenements_*.csv"))
        self.assertEqual(len(files), 1)
        self.assertIn("Arrêt au stand", files[0].read_text(encoding="utf-8-sig"))
        self.app.session_panel.event_filter.set("Incidents")
        self.app.session_panel._refresh_events(force=True)
        self.assertEqual(table_values(self.app.session_panel.feed), [])
        self.app.select_tab(self.app.corners_panel)
        self.app.corners = (SimpleNamespace(n=1, x=0.0, z=0.0),)
        self.app.tick()
        row = table_values(self.app.corners_panel.table)[0]
        self.assertEqual(row[:3], ("V1", "90  (90)", "100  (100)"))
        self.assertEqual(row[-1], "10")
        fleet.reset()
        self.app.tick()
        self.assertEqual(self.app.session_panel.events, [])

    def test_report_button_opens_page_and_stopping_saves_report_automatically(self):
        fleet = self.app.fleet
        t = 0.0
        for lap, last in ((1, 0), (2, 0), (3, 91_000), (4, 90_500)):
            for _ in range(5):
                t += 0.5
                fleet.ingest(1, SimpleNamespace(speed_kmh=150.0, current_lap=lap, last_lap_ms=last, flags=1,
                                                fuel_level=50.0, fuel_capacity=100.0), now=t)
        self.assertTrue(fleet.snapshots(now=t)[0].lap_history)
        with patch("racecontrol.app.QDesktopServices.openUrl") as opened:
            self.app.session_panel.report_button.click()
        opened.assert_called_once()
        reports = list((self.profile / "sessions").glob("rapport_*.html"))
        self.assertEqual(len(reports), 1)
        self.assertIn("Rapport de fin de course", reports[0].read_text(encoding="utf-8"))
        self.assertIn(reports[0].name, self.app.session_panel.report_status.get())
        for path in reports:
            path.unlink()
        with patch("racecontrol.app.QDesktopServices.openUrl") as opened:
            self.app._hub_stopped()
        opened.assert_not_called()
        self.assertEqual(len(list((self.profile / "sessions").glob("rapport_*.html"))), 1)
        self.assertFalse(fleet.snapshots()[0].lap_history)

    def test_demo_populates_four_cards_without_starting_network_or_capture(self):
        with patch("racecontrol.app.EngineerHub") as hub, \
             patch("racecontrol.app.PilotSession") as pilot, \
             patch("socket.socket") as socket_factory:
            self.app.toggle_demo()
            self.app.tick()
            pump()
        self.assertTrue(self.app.demo)
        self.assertEqual(sum(car.connected for car in self.app.fleet.snapshots()), 4)
        self.assertIn("4 / 4", self.app.summary.get())
        self.assertIn("simulées", self.app.summary.get())
        self.assertIn("SIMULÉES", self.app.banner.text())
        self.assertTrue(shown(self.app.banner))
        for card in self.app.cards.values():
            self.assertNotEqual(card.speed.text(), "—")
            self.assertTrue(shown(card))
        hub.assert_not_called()
        pilot.assert_not_called()
        socket_factory.assert_not_called()
        self.assertIsNone(self.app.hub)
        self.assertIsNone(self.app.pilot)
        self.assertFalse((self.profile / "sessions").exists())
        self.assertFalse((self.profile / "reception").exists())

    def test_leaving_demo_clears_simulated_data_before_real_session(self):
        self.app.toggle_demo()
        self.app.tick()
        self.assertTrue(any(car.has_data for car in self.app.fleet.snapshots()))
        self.app.toggle_demo()
        self.app.tick()
        self.assertFalse(self.app.demo)
        self.assertFalse(shown(self.app.banner))
        self.assertTrue(all(not car.has_data for car in self.app.fleet.snapshots()))
        self.assertIn("0 / 4 voitures connectées", self.app.summary.get())
        for card in self.app.cards.values():
            self.assertEqual(card.speed.text(), "—")
            self.assertEqual(card.status.text(), "EN ATTENTE")

    def test_preferences_are_written_and_reloaded_by_a_new_window(self):
        self.app.names[0].set("Écurie bleue / Léa")
        self.app.names[3].set("Voiture endurance")
        self.app.ps5_ip.set("192.168.0.44")
        self.app.host.set("ingenieur.example.test")
        self.app.port.set("8877")
        self.app.local_car.set("4")
        self.app.rotation.set("270")
        self.app.circuit.set(self.app.library.noms[0])
        self.app.invitation.set("invitation-de-test-conservee-dans-le-profil")
        self.app.save_settings(quiet=True)
        saved = json.loads((self.profile / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["driver_1"], "Écurie bleue / Léa")
        self.assertEqual(saved["rotation"], "270")
        if os.name != "nt":
            self.assertEqual((self.profile / "settings.json").stat().st_mode & 0o777, 0o600)
        self._close_window(self.root, self.app)
        _, restored = self._new_app()
        self.assertEqual(restored.names[0].get(), "Écurie bleue / Léa")
        self.assertEqual(restored.names[3].get(), "Voiture endurance")
        self.assertEqual(restored.ps5_ip.get(), "192.168.0.44")
        self.assertEqual(restored.host.get(), "ingenieur.example.test")
        self.assertEqual(restored.port.get(), "8877")
        self.assertEqual(restored.local_car.get(), "4")
        self.assertEqual(restored.rotation.get(), "270")
        self.assertEqual(restored.circuit.get(), saved["circuit"])
        self.assertEqual(restored.invitation.get(), saved["invitation"])

    def test_completion_reaches_widgets_even_when_diagnostic_queue_is_full(self):
        for i in range(400):
            self.app.log(f"Diagnostic fréquent {i}")
        self.assertTrue(self.app.events.full())
        self.app.work(lambda: "Terminé et visible", self.app.hub_status.set)
        deadline = time.monotonic() + 2
        while self.app.actions.empty() and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertFalse(self.app.actions.empty(), "Le thread de travail n'a pas envoyé sa fin.")
        self.assertTrue(self.app.events.full(), "Le journal doit encore être saturé avant le traitement Tk.")
        self.app.tick()
        self.assertEqual(self.app.hub_status.get(), "Terminé et visible")
        self.assertFalse(self.app.busy)

    def test_recent_invalid_datagrams_do_not_hide_loss_of_valid_ps5_data(self):
        diagnostics = self._attach_local_pilot()
        self.app.fleet.ingest(1, self.sample(1, 5), now=time.monotonic() - 4)
        diagnostics.record_datagram("192.168.0.44")
        diagnostics.record_packet_format_error("Paquet de test invalide")
        self.app.tick()
        self.assertLess(diagnostics.snapshot().last_packet_age_seconds, 1)
        self.assertIn("Signal PS5 interrompu", self.app.pilot_status.get())
        self.assertEqual(self.app.cards[1].status.text(), "SIGNAL PERDU")
        self.assertEqual(self.app.cards[1].speed.text(), "—")
        self.assertIn("1 erreurs", self.app.diagnostic.get())
        self.app.fleet.ingest(1, self.sample(1, 6))
        diagnostics.record_decoded()
        self.app.tick()
        self.assertEqual(self.app.pilot_status.get(), "PS5 en direct")
        self.assertEqual(self.app.cards[1].status.text(), "EN DIRECT")

    def test_engineer_link_status_is_separate_from_ps5_and_general_logs(self):
        self._attach_local_pilot()
        self.app.fleet.ingest(1, self.sample(1, 5))
        self.app.pilot_message("Télémétrie transmise au poste ingénieur")
        self.app.pilot_message("Récepteur GT7 démarré sur le réseau local")
        self.app.tick()
        self.assertEqual(self.app.pilot_status.get(), "PS5 en direct")
        self.assertEqual(self.app.link_status.get(), "Télémétrie transmise au poste ingénieur")
        self.app.pilot_message("Ingénieur injoignable · nouvelle tentative")
        self.app.pilot_message("Enregistrement CSV poursuivi")
        self.app.tick()
        self.assertEqual(self.app.pilot_status.get(), "PS5 en direct")
        self.assertEqual(self.app.link_status.get(), "Ingénieur injoignable · nouvelle tentative")
        journal = self.app.journal.toPlainText()
        self.assertIn("Récepteur GT7 démarré", journal)
        self.assertIn("Enregistrement CSV poursuivi", journal)


if __name__ == "__main__":
    unittest.main()
