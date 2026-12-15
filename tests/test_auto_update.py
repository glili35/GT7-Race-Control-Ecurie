"""Mises à jour automatiques : recherche, téléchargement puis installation
silencieuse au bon moment. Aucun réseau ni installateur réel (Xvfb sous Linux).
"""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import threading
import time
import tkinter as tk
import unittest
from unittest.mock import patch

from racecontrol.updates import UpdateInfo
from test_update_ui import ControlledClient


INFO = UpdateInfo(
    version="9.0.0", tag="test-v9.0.0", asset_name="GT7-Race-Control-Ecurie-Setup-9.0.0-test.exe",
    download_url="https://github.com/glili35/GT7-Race-Control-Ecurie/releases/download/test-v9.0.0/x.exe",
    size_bytes=10, sha256="0" * 64,
    release_url="https://github.com/glili35/GT7-Race-Control-Ecurie/releases/tag/test-v9.0.0",
    release_notes="Stratégie chrono et alertes.",
)


def _require_display():
    try:
        probe = tk.Tk()
        probe.withdraw()
        probe.destroy()
    except tk.TclError as exc:
        raise unittest.SkipTest("Affichage Tk indisponible : lancer avec Xvfb ou sur un bureau Windows.") from exc


class AutoUpdatePanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _require_display()
        from racecontrol.update_ui import UpdatePanel
        cls.Panel = UpdatePanel

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.profile = Path(directory.name)
        self.fake = ControlledClient(self.profile / "setup.exe")
        self.fake.check_result = INFO
        self.block_reason = None
        self.installed = []
        for target, value in (("UpdateClient", self.fake), ("launch_installer", object())):
            patcher = patch("racecontrol.update_ui." + target, return_value=value)
            mock = patcher.start()
            self.addCleanup(patcher.stop)
            if target == "launch_installer":
                self.launch = mock
        self.root = tk.Tk()
        self.root.withdraw()
        self.enabled = tk.BooleanVar(master=self.root, value=True)
        self.panel = self.Panel(self.root, data_dir=self.profile, can_install=lambda: self.block_reason,
                                on_installed=lambda: self.installed.append(True), log=lambda _: None,
                                auto_enabled=self.enabled, auto_supported=True)
        self.addCleanup(self._close)

    def _close(self):
        self.fake.check_release.set()
        self.fake.download_release.set()
        self.panel.request_close()
        if self.panel._worker is not None:
            self.panel._worker.join(timeout=4)
        for timer in self.root.tk.call("after", "info"):
            self.root.after_cancel(timer)
        self.root.destroy()

    def wait_for(self, predicate, timeout=3):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.panel.poll()
            if predicate():
                return
            time.sleep(0.005)
        self.fail("État attendu non atteint")

    def test_new_version_is_downloaded_without_any_click_then_waits(self):
        self.assertTrue(self.panel.auto_check())
        self.wait_for(lambda: self.panel.auto_ready)
        self.assertEqual(self.fake.check_calls, 1)
        self.assertEqual(self.fake.download_calls, 1)
        self.launch.assert_not_called()  # L'application choisit le moment.
        self.assertIn("9.0.0", self.panel.status.get())

    def test_silent_install_with_relaunch(self):
        self.panel.auto_check()
        self.wait_for(lambda: self.panel.auto_ready)
        self.assertTrue(self.panel.install_auto(relaunch=True))
        self.wait_for(lambda: self.installed)
        _, kwargs = self.launch.call_args
        self.assertEqual(kwargs, {"silent": True, "relaunch": True})
        self.assertFalse(self.panel.auto_ready)

    def test_install_refused_during_capture(self):
        self.panel.auto_check()
        self.wait_for(lambda: self.panel.auto_ready)
        self.block_reason = "Arrête la capture."
        self.assertFalse(self.panel.install_auto())
        self.launch.assert_not_called()
        self.assertTrue(self.panel.auto_ready)

    def test_up_to_date_or_disabled_does_nothing(self):
        self.fake.check_result = None
        self.panel.auto_check()
        self.wait_for(lambda: not self.panel.busy)
        self.assertFalse(self.panel.auto_ready)
        self.assertEqual(self.fake.download_calls, 0)
        self.enabled.set(False)
        self.assertFalse(self.panel.auto_check())
        self.assertEqual(self.fake.check_calls, 1)

    def test_unsupported_build_never_checks(self):
        self.panel.auto_supported = False
        self.assertFalse(self.panel.auto_check())
        self.panel.start_auto(0)
        self.assertIsNone(self.panel._auto_timer)

    def test_install_on_exit_is_silent_without_relaunch(self):
        self.panel.auto_check()
        self.wait_for(lambda: self.panel.auto_ready)
        self.assertTrue(self.panel.install_on_exit())
        _, kwargs = self.launch.call_args
        self.assertEqual(kwargs, {"silent": True, "relaunch": False})

    def test_failed_install_does_not_retry_in_a_loop(self):
        self.panel.auto_check()
        self.wait_for(lambda: self.panel.auto_ready)
        self.launch.side_effect = RuntimeError("échec")
        self.panel.install_auto()
        self.wait_for(lambda: not self.panel.busy)
        self.assertFalse(self.panel.auto_ready)


class AutoUpdateAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _require_display()
        from racecontrol.app import RaceControlApp, UPDATE_COUNTDOWN_S
        cls.App = RaceControlApp
        cls.countdown = UPDATE_COUNTDOWN_S

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {"GT7RC_DATA_DIR": directory.name})
        env.start()
        self.addCleanup(env.stop)
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = self.App(self.root, auto_updates=False)
        self.addCleanup(self._close)
        self.calls = []
        self.app.updates.auto_ready = True
        self.app.updates.info = INFO
        self.app.updates.install_auto = lambda relaunch=True: self.calls.append(relaunch) or True
        self.app.updates.install_on_exit = lambda: self.calls.append("exit") or True

    def _close(self):
        for timer in self.root.tk.call("after", "info"):
            self.root.after_cancel(timer)
        if not self.app.closed:
            self.app.updates.auto_ready = False
            self.app.close()

    def test_countdown_then_install_and_relaunch(self):
        self.app.refresh_update_bar(now=100.0)
        self.assertTrue(self.app.update_bar.winfo_manager())
        self.assertIn(f"dans {self.countdown} s", self.app.update_message.cget("text"))
        self.app.refresh_update_bar(now=100.0 + self.countdown - 1)
        self.assertEqual(self.calls, [])
        self.app.refresh_update_bar(now=100.0 + self.countdown + .1)
        self.assertEqual(self.calls, [True])

    def test_never_installs_during_a_capture(self):
        self.app.pilot = type("Running", (), {"running": True, "stop": lambda self: None})()
        self.app.refresh_update_bar(now=0.0)
        self.app.refresh_update_bar(now=10_000.0)
        self.assertEqual(self.calls, [])
        self.assertIn("dès l'arrêt", self.app.update_message.cget("text"))
        self.app.pilot = None
        self.app.refresh_update_bar(now=10_001.0)
        self.assertIn("dans", self.app.update_message.cget("text"))

    def test_deferred_update_installs_on_close(self):
        self.app.defer_update()
        self.app.refresh_update_bar(now=10_000.0)
        self.assertEqual(self.calls, [])
        self.assertIn("fermeture", self.app.update_message.cget("text"))
        self.app.close()
        self.assertEqual(self.calls, ["exit"])

    def test_no_install_on_close_while_capturing(self):
        self.app.pilot = type("Running", (), {"running": True, "stop": lambda self: None,
                                              "recording_active": False})()
        self.app.close()
        self.assertEqual(self.calls, [])

    def test_auto_update_setting_is_saved(self):
        self.app.auto_updates.set(False)
        self.app.save_settings(quiet=True)
        import json
        self.assertFalse(json.loads(self.app.config_file.read_text(encoding="utf-8"))["auto_updates"])


if __name__ == "__main__":
    unittest.main()
