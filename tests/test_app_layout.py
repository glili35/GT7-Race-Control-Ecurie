"""Mise en page du mur des stands : rien d'essentiel ne doit être rogné.

Ces tests mesurent la géométrie réelle des widgets Qt (plateforme hors écran).
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from qt_support import close_app, pump, qt_app, shown


class LayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_app()
        from racecontrol.app import RaceControlApp
        cls.App = RaceControlApp

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"GT7RC_DATA_DIR": str(Path(temp.name))})
        env.start()
        self.addCleanup(env.stop)
        self.app = self.App(demo=True)
        self.root = self.app.root
        self.addCleanup(close_app, self.app)

    def _show(self, width, height):
        self.root.resize(width, height)
        self.root.show()
        pump(0.05)
        self.app.tick()
        for _ in range(3):
            pump(0.02)

    @staticmethod
    def _bottom(widget, ancestor):
        return widget.mapTo(ancestor, widget.rect().bottomLeft()).y() + 1

    def _assert_visible_inside(self, widget, container):
        self.assertTrue(shown(widget))
        self.assertGreater(widget.height(), 1)
        self.assertLessEqual(self._bottom(widget, container), container.height())

    def _visible_rows(self):
        layout = self.app.controls_panel.layout()
        widgets = [layout.itemAt(i).widget() for i in range(layout.count())]
        return [w for w in widgets if w is not None and not w.isHidden()]

    def test_default_window_shows_whole_cards_and_footer(self):
        self._show(1440, 940)
        if self.app.cards[1].minimumSizeHint().height() > 260:
            # Polices plus grandes : les réglages réduits libèrent la place.
            self.app.toggle_engineer_controls()
            self._show(1440, 940)
        central = self.root.centralWidget()
        self.assertLessEqual(self._bottom(self.app.tabs, central), central.height())
        for card in self.app.cards.values():
            self.assertGreaterEqual(card.height(), card.minimumSizeHint().height())
            self._assert_visible_inside(card.alert, card)
            self._assert_visible_inside(card.times, card)

    def test_status_line_survives_minimum_window(self):
        self._show(1120, 800)
        for card in self.app.cards.values():
            self._assert_visible_inside(card.alert, card)
            self._assert_visible_inside(card.times, card)

    def test_collapsed_settings_give_cards_their_full_height(self):
        self._show(1120, 800)
        heights = {n: card.height() for n, card in self.app.cards.items()}
        self.app.toggle_engineer_controls()
        self._show(1120, 800)
        self.assertFalse(shown(self.app.circuit_controls))
        self.assertFalse(shown(self.app.direct_controls))
        self.assertIn("Afficher", self.app.collapse_button.text())
        for n, card in self.app.cards.items():
            self.assertGreaterEqual(card.height(), card.minimumSizeHint().height())
            self.assertGreater(card.height(), heights[n])

        self.app.toggle_engineer_controls()
        pump()
        expected = [self.app.mode_controls, self.app.direct_controls, self.app.invite_controls,
                    self.app.circuit_controls, self.app.recognition_controls]
        self.assertEqual(self._visible_rows()[:5], expected)
        self.assertIn("Réduire", self.app.collapse_button.text())

    def test_mode_change_while_collapsed_keeps_rows_hidden(self):
        self.app.toggle_engineer_controls()
        self.app.connection_mode.set("Relais hébergé")
        self.app.change_connection_mode()
        pump()
        self.assertFalse(shown(self.app.relay_controls))
        self.app.toggle_engineer_controls()
        pump()
        order = self._visible_rows()
        self.assertEqual(order[1], self.app.relay_controls)
        self.assertNotIn(self.app.direct_controls, order)


if __name__ == "__main__":
    unittest.main()
