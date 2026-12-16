"""Outils communs aux tests de l'interface Qt, sans écran réel.

Les tests utilisent la plateforme Qt « offscreen » : aucune fenêtre n'apparaît
et aucun serveur d'affichage n'est nécessaire. Sans PySide6 utilisable, les
classes concernées sont ignorées avec un motif explicite.
"""
from __future__ import annotations

import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def qt_app():
    """Application Qt partagée ; lève SkipTest si Qt est indisponible."""
    try:
        from racecontrol.qtui import ensure_app
        return ensure_app()
    except Exception as exc:  # pragma: no cover - dépend de la machine
        raise unittest.SkipTest(f"Interface Qt indisponible : {exc}") from exc


def pump(seconds: float = 0.0) -> None:
    """Traite les événements Qt en attente, éventuellement pendant une durée."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    deadline = time.monotonic() + seconds
    while True:
        app.processEvents()
        if time.monotonic() >= deadline:
            return
        time.sleep(0.01)


def shown(widget) -> bool:
    """Le widget fait partie de l'affichage (non masqué explicitement, ni ses parents)."""
    return widget.isVisibleTo(widget.window()) and not widget.isHidden()


def show_window(app, width: int = 1440, height: int = 940) -> None:
    app.root.resize(width, height)
    app.root.show()
    pump(0.05)


def close_app(app) -> None:
    """Ferme l'application sans laisser de minuterie active pour le test suivant."""
    if app is None:
        return
    if not app.closed:
        app.busy = False
        app.catalog_busy = False
        app.close()
    pump()


def capture_errors(test: unittest.TestCase) -> list:
    """Collecte les exceptions levées dans les rappels Qt pendant le test."""
    import sys
    errors = []
    previous = sys.excepthook
    sys.excepthook = lambda kind, value, trace: errors.append(value)
    test.addCleanup(setattr, sys, "excepthook", previous)
    return errors
