"""Pastilles « ? » : l'aide doit s'afficher même dans une fenêtre inactive."""
from __future__ import annotations

import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QEnterEvent, QMouseEvent
from PySide6.QtWidgets import QApplication, QWidget

from racecontrol.qtui import ensure_app, help_badge, titled


class HelpBadgeTest(unittest.TestCase):
    def setUp(self):
        ensure_app()
        self.window = QWidget()
        self.window.setLayout(titled("Titre", "Explication détaillée"))
        self.window.show()
        QApplication.processEvents()
        self.badge = self.window.findChild(QWidget, "helpBadge")

    def tearDown(self):
        self.window.close()

    def test_hover_shows_the_text_without_waiting_for_an_active_window(self):
        self.assertTrue(self.badge.testAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips))
        with patch("racecontrol.qtui.QToolTip.showText") as show:
            local = QPointF(5, 5)
            self.badge.enterEvent(QEnterEvent(local, local, QPointF(self.badge.mapToGlobal(QPoint(5, 5)))))
        self.assertIn("Explication détaillée", show.call_args.args[1])

    def test_click_toggles_the_help(self):
        point = QPointF(5, 5)
        press = QMouseEvent(QMouseEvent.Type.MouseButtonPress, point, point, Qt.MouseButton.LeftButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        with patch("racecontrol.qtui.QToolTip.isVisible", return_value=False), \
                patch("racecontrol.qtui.QToolTip.showText") as show:
            self.badge.mousePressEvent(press)
        show.assert_called_once()
        self.assertTrue(press.isAccepted())
        with patch("racecontrol.qtui.QToolTip.isVisible", return_value=True), \
                patch("racecontrol.qtui.QToolTip.hideText") as hide:
            self.badge.mousePressEvent(press)
        hide.assert_called_once()

    def test_hidden_badge_shows_nothing(self):
        badge = help_badge("x")
        with patch("racecontrol.qtui.QToolTip.showText") as show:
            badge.show_help()
        show.assert_not_called()


if __name__ == "__main__":
    unittest.main()
