"""Guide de démarrage et archive de diagnostic (sans secret)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from qt_support import close_app, pump, qt_app

from racecontrol import diagnostic

INVITATION = "gt7rc://" + "A" * 120
RELAY = "gt7relay://" + "B" * 90


class DiagnosticModuleTests(unittest.TestCase):
    def test_redaction_removes_invitations_tokens_and_home(self):
        text = (f"Invitation {INVITATION} copiée · relais {RELAY} · jeton {'c' * 64} · "
                f"dossier {Path.home()}/sessions · Tour 3 en 1:31.204")
        clean = diagnostic.redact(text)
        for secret in (INVITATION, RELAY, "c" * 64, str(Path.home())):
            self.assertNotIn(secret, clean)
        self.assertIn("Tour 3 en 1:31.204", clean)

    def test_settings_lose_access_and_addresses(self):
        clean = diagnostic.safe_settings({"invitation": INVITATION, "relay_access": "secret-code",
                                          "relay_url": "wss://relais.example", "host": "82.1.2.3",
                                          "driver_1": "Lilou", "port": "8765",
                                          "dashboard": {"version": 2, "state": "QUFB" * 50, "locked": True}})
        self.assertEqual(clean["invitation"], "[masqué]")
        self.assertEqual(clean["relay_access"], "[masqué]")
        self.assertEqual(clean["host"], "[masqué]")
        self.assertEqual(clean["relay_url"], "[masqué]")
        self.assertEqual(clean["driver_1"], "Lilou")
        self.assertTrue(clean["dashboard"]["locked"])
        self.assertNotIn("QUFB", json.dumps(clean))

    def test_export_writes_an_archive_without_secrets(self):
        with tempfile.TemporaryDirectory() as folder:
            path = diagnostic.export(Path(folder), version="9.9.9", journal=f"12:00  {INVITATION}\n",
                                     settings={"invitation": INVITATION}, extra={"Mode": "direct"})
            with zipfile.ZipFile(path) as archive:
                names = set(archive.namelist())
                content = "".join(archive.read(n).decode("utf-8") for n in names)
            self.assertEqual(names, {"LISEZMOI.txt", "systeme.txt", "journal.txt", "reglages.json"})
            self.assertIn("9.9.9", content)
            self.assertIn("Mode : direct", content)
            self.assertNotIn(INVITATION, content)
            self.assertFalse(list(Path(folder).glob("*.tmp")))


class GuideAndExportInAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_app()
        from racecontrol.app import RaceControlApp
        cls.App = RaceControlApp

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        env = patch.dict(os.environ, {"GT7RC_DATA_DIR": str(self.data)})
        env.start()
        self.addCleanup(env.stop)

    def open(self, demo=False):
        app = self.App(demo=demo)
        self.addCleanup(close_app, app)
        app.root.resize(1440, 960)
        app.root.show()
        pump(0.05)
        return app

    def test_remote_pilots_window_sets_the_tailscale_address(self):
        app = self.open()
        self.assertTrue(app.remote_button.isVisible())
        with patch("racecontrol.remote.tailscale_address", return_value="100.90.1.2"), \
                patch("racecontrol.remote.RemoteDialog.exec", lambda dialog: dialog.use_button.click()):
            app.show_remote_help()
        self.assertEqual(app.host.get(), "100.90.1.2")

    def test_unreachable_tailscale_engineer_gets_a_hint(self):
        from racecontrol.transport import ConnectionCheck

        app = self.open()
        app.invitation.set("gt7rc://x")
        failed = ConnectionCheck(False, "unreachable", "Poste ingénieur injoignable.", host="100.90.1.2")
        with patch("racecontrol.app.check_invitation", return_value=failed), \
                patch("racecontrol.remote.tailscale_address", return_value=None):
            app.test_connection()
            for _ in range(100):
                pump(0.02)
                if "Tailscale" in app.connection_status.get():
                    break
        self.assertIn("lance Tailscale", app.connection_status.get())

    def test_first_launch_only_then_role_opens_its_tab(self):
        app = self.open()
        self.assertTrue(app.first_run)
        guide = app.show_guide()
        self.assertIs(app.show_guide(), guide)       # Un seul guide à la fois.
        guide.pilot_button.click()
        self.assertEqual(guide.pages.currentIndex(), 2)
        guide.pilot_finish.click()
        pump()
        self.assertIsNone(app.guide)
        self.assertIs(app._current_tab(), app.pilot_tab)
        self.assertTrue((self.data / "settings.json").exists())
        close_app(app)
        self.assertFalse(self.open().first_run)

    def test_demo_choice_starts_the_demonstration(self):
        app = self.open()
        guide = app.show_guide()
        guide.demo_button.click()
        pump()
        self.assertTrue(app.demo)
        self.assertIs(app._current_tab(), app.engineer_tab)

    def test_later_closes_without_changing_tab(self):
        app = self.open()
        tab = app._current_tab()
        app.show_guide().reject()
        pump()
        self.assertIsNone(app.guide)
        self.assertIs(app._current_tab(), tab)

    def test_export_diagnostic_from_the_app(self):
        app = self.open()
        app.invitation.set(INVITATION)
        app.save_settings(quiet=True)
        app.log("Message de test " + INVITATION)
        app.tick()                       # Le journal se remplit depuis la file d'événements.
        path = app.export_diagnostic(open_folder=False)
        self.assertEqual(path.parent, self.data / "diagnostics")
        with zipfile.ZipFile(path) as archive:
            journal = archive.read("journal.txt").decode("utf-8")
            settings = json.loads(archive.read("reglages.json"))
            system = archive.read("systeme.txt").decode("utf-8")
        self.assertIn("Message de test", journal)
        self.assertNotIn(INVITATION, journal)
        self.assertEqual(settings["invitation"], "[masqué]")
        self.assertIn("Canal de mise à jour", system)
        self.assertIn(path.name, app.diagnostic_status.text())


if __name__ == "__main__":
    unittest.main()
