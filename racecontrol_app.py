"""Point d'entrée commun du logiciel et de l'installateur Windows."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

from racecontrol import __version__


def run_legacy() -> int:
    """Ancienne interface V4 (Tk), lancée dans son propre processus."""
    from race_control_live_V4_INTERFACE import main as legacy_main
    legacy_main()
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Race Control Écurie")
    parser.add_argument("--demo", action="store_true", help="Afficher quatre voitures simulées")
    parser.add_argument("--legacy", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--smoke-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--smoke-report", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.legacy:
        return run_legacy()
    temporary = None
    qt_app = None
    app = None
    report = {"ok": False, "version": __version__}
    code = 1
    previous_hook = sys.excepthook
    try:
        if args.smoke_test and not os.environ.get("GT7RC_DATA_DIR"):
            temporary = tempfile.TemporaryDirectory(prefix="gt7rc-smoke-")
            os.environ["GT7RC_DATA_DIR"] = temporary.name
        from PySide6.QtCore import QTimer
        from racecontrol.qtui import ensure_app, messagebox
        qt_app = ensure_app()
        from racecontrol.app import RaceControlApp
        app = RaceControlApp(demo=args.demo or args.smoke_test)
        callback_errors = []

        def callback_error(exc_type, exc, tb):
            # Une erreur dans un rappel Qt ne doit ni tuer l'application ni passer inaperçue.
            traceback.print_exception(exc_type, exc, tb)
            callback_errors.append(str(exc))
            app.log("Erreur d'interface : " + exc_type.__name__)
            if args.smoke_test:
                QTimer.singleShot(0, qt_app.quit)
            else:
                messagebox.showerror("Erreur d'interface", str(exc), parent=app.root)

        sys.excepthook = callback_error
        if os.name == "nt" and not args.smoke_test:
            # Le mur des stands profite de tout l'écran ; l'utilisateur peut
            # toujours restaurer la fenêtre à sa taille par défaut.
            app.root.showMaximized()
        else:
            app.root.show()
        if app.first_run and not args.smoke_test and not args.demo:
            QTimer.singleShot(400, app.show_guide)
        if args.smoke_test:
            def exercise_views():
                # Les vues pilote, tours et télémétrie sont dessinées au moins une fois.
                for page in (app.pilot_tab, app.laps_panel, app.telemetry_panel, app.engineer_tab):
                    app.select_tab(page)
                    app.tick()
            QTimer.singleShot(500, exercise_views)
            QTimer.singleShot(1200, app.close)
        qt_app.exec()
        if callback_errors:
            raise RuntimeError("Échec d'un événement graphique : " + callback_errors[0])
        report["ok"] = True
        code = 0
    except Exception as exc:
        report["error"] = str(exc)
        if not args.smoke_test:
            try:
                from racecontrol.qtui import ensure_app, messagebox
                ensure_app()
                messagebox.showerror("Démarrage impossible", str(exc))
            except Exception:
                pass
        traceback.print_exc()
    finally:
        sys.excepthook = previous_hook
        if app is not None and not app.closed:
            try:
                app.busy = app.catalog_busy = False
                app.close()
            except Exception:
                pass
        if args.smoke_report:
            args.smoke_report.parent.mkdir(parents=True, exist_ok=True)
            args.smoke_report.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        if temporary is not None:
            temporary.cleanup()
    return code


if __name__ == "__main__":
    sys.exit(main())
