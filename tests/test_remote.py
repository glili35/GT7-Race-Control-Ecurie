"""Pilotes à distance : détection de l'adresse Tailscale et fenêtre d'aide."""
from __future__ import annotations

import unittest
from unittest.mock import patch

from racecontrol import remote
from racecontrol.qtui import ensure_app


class TailscaleAddressTest(unittest.TestCase):
    def test_recognises_only_tailscale_addresses(self):
        for host in ("100.64.0.1", "100.101.102.103", "100.127.255.254"):
            self.assertTrue(remote.is_tailscale(host), host)
        for host in ("100.100.100.100", "100.63.255.255", "100.128.0.1", "192.168.1.20", "",
                     None, "pc.example.fr", "fd7a:115c:a1e0::1"):
            self.assertFalse(remote.is_tailscale(host), host)

    def test_picks_the_tailscale_address_among_local_addresses(self):
        self.assertEqual(remote.tailscale_address(lambda: ["192.168.1.20", "100.90.1.2"]), "100.90.1.2")
        self.assertIsNone(remote.tailscale_address(lambda: ["192.168.1.20", "10.0.0.3"]))

    def test_detection_survives_network_errors(self):
        with patch("racecontrol.remote.socket.gethostbyname_ex", side_effect=OSError), \
                patch("racecontrol.remote.socket.socket", side_effect=OSError):
            self.assertIsNone(remote.tailscale_address())

    def test_hint_for_an_unreachable_engineer(self):
        self.assertEqual(remote.unreachable_hint("192.168.1.20", None), "")
        self.assertIn("lance Tailscale", remote.unreachable_hint("100.90.1.2", None))
        self.assertIn("ouvert la réception", remote.unreachable_hint("100.90.1.2", "100.80.1.1"))


class RemoteDialogTest(unittest.TestCase):
    def setUp(self):
        ensure_app()

    def test_use_button_sets_the_address(self):
        used = []
        dialog = remote.RemoteDialog(current_host="192.168.1.20", on_use=used.append, detect=lambda: "100.90.1.2")
        self.assertTrue(dialog.use_button.isEnabled())
        self.assertIn("100.90.1.2", dialog.status.text())
        dialog.use_button.click()
        self.assertEqual(used, ["100.90.1.2"])
        self.assertFalse(dialog.use_button.isEnabled())
        self.assertIn("déjà utilisée", dialog.status.text())
        dialog.close()

    def test_without_tailscale_the_dialog_explains_what_to_do(self):
        address = [None]
        dialog = remote.RemoteDialog(current_host="192.168.1.20", detect=lambda: address[0])
        self.assertFalse(dialog.use_button.isEnabled())
        self.assertIn("pas connecté", dialog.status.text())
        address[0] = "100.90.1.2"
        dialog.refresh_button.click()
        self.assertTrue(dialog.use_button.isEnabled())
        dialog.close()


if __name__ == "__main__":
    unittest.main()
