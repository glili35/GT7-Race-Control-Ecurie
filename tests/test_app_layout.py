"""Mise en page du mur des stands : rien d'essentiel ne doit être rogné.

Ces tests mesurent la géométrie réelle des widgets Tk (Xvfb sous Linux).
"""
from __future__ import annotations

import os
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch


class LayoutTests(unittest.TestCase):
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
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"GT7RC_DATA_DIR": str(Path(temp.name))})
        env.start()
        self.addCleanup(env.stop)
        self.root = tk.Tk()
        self.app = self.App(self.root, demo=True)
        self.addCleanup(self._close)

    def _close(self):
        for timer in self.root.tk.call("after", "info"):
            self.root.after_cancel(timer)
        if not self.app.closed:
            self.app.close()

    def _show(self, geometry):
        self.root.geometry(geometry)
        self.root.update()
        self.app.update_layout(self.app.fleet.snapshots())
        for _ in range(3):
            self.root.update()

    @staticmethod
    def _bottom(widget, ancestor):
        y = widget.winfo_rooty() - ancestor.winfo_rooty()
        return y + widget.winfo_height()

    def _assert_visible_inside(self, widget, container):
        self.assertTrue(widget.winfo_ismapped())
        self.assertGreater(widget.winfo_height(), 1)
        self.assertLessEqual(self._bottom(widget, container), container.winfo_height())

    def test_default_window_shows_whole_cards_and_footer(self):
        self._show("1440x940")
        if self.root.winfo_height() < 940 or self.root.winfo_width() < 1440:
            self.skipTest("Écran trop petit pour la fenêtre par défaut (serveur CI)")
        if self.app.cards[1].winfo_reqheight() > 240:
            # Polices Windows plus grandes : les réglages réduits libèrent la place.
            self.app.toggle_engineer_controls()
            self._show("1440x940")
        footer = self.app.footer
        self.assertTrue(footer.winfo_ismapped())
        self.assertGreater(footer.winfo_height(), 20)
        self.assertEqual(self._bottom(footer, self.root), self.root.winfo_height())
        for card in self.app.cards.values():
            self.assertGreaterEqual(card.winfo_height(), card.winfo_reqheight())
            self._assert_visible_inside(card.alert, card)
            self._assert_visible_inside(card.times, card)

    def test_status_line_survives_minimum_window(self):
        self._show("1120x800")
        for card in self.app.cards.values():
            self._assert_visible_inside(card.alert, card)
            self._assert_visible_inside(card.times, card)

    def test_collapsed_settings_give_cards_their_full_height(self):
        self._show("1120x800")
        self.app.toggle_engineer_controls()
        self._show("1120x800")
        self.assertFalse(self.app.circuit_controls.winfo_ismapped())
        self.assertFalse(self.app.direct_controls.winfo_ismapped())
        self.assertIn("Afficher", self.app.collapse_button.cget("text"))
        for card in self.app.cards.values():
            self.assertGreaterEqual(card.winfo_height(), card.winfo_reqheight())

        self.app.toggle_engineer_controls()
        self.root.update()
        order = [w for w in self.app.mode_controls.master.pack_slaves()]
        expected = [self.app.mode_controls, self.app.direct_controls, self.app.invite_controls,
                    self.app.circuit_controls, self.app.recognition_controls]
        self.assertEqual(order[:5], expected)
        self.assertIn("Réduire", self.app.collapse_button.cget("text"))

    def test_mode_change_while_collapsed_keeps_rows_hidden(self):
        self.app.toggle_engineer_controls()
        self.app.connection_mode.set("Relais hébergé")
        self.app.change_connection_mode()
        self.root.update()
        self.assertFalse(self.app.relay_controls.winfo_ismapped())
        self.app.toggle_engineer_controls()
        self.root.update()
        order = self.app.mode_controls.master.pack_slaves()
        self.assertEqual(order[1], self.app.relay_controls)
        self.assertNotIn(self.app.direct_controls, order)


if __name__ == "__main__":
    unittest.main()
