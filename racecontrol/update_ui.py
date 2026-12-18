"""Mises à jour, canal Stable ou Test : à la demande ou automatiques.

En mode automatique (application Windows installée), la recherche a lieu peu
après le démarrage puis périodiquement. Une nouvelle version est téléchargée
et vérifiée en arrière-plan ; l'application décide ensuite du moment de
l'installation silencieuse, jamais pendant une capture ou une réception.
"""
from __future__ import annotations

from pathlib import Path
import queue
import sys
import threading
import time
from typing import Callable

from . import __version__
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QHBoxLayout, QPlainTextEdit, QProgressBar, QPushButton,
                               QVBoxLayout, QWidget)

from .qtui import BooleanVar, Combo, StringVar, Var, bound_check, bound_label, help_badge, text_label
from .update_install import InstallerFileError, launch_installer
from .updates import UpdateCancelled, UpdateClient

CHANNEL_LABELS = {"stable": "Stable", "test": "Test"}
CHANNEL_HELP = ("Stable : versions déjà éprouvées en course, conseillé pour les pilotes. "
                "Test : chaque nouveauté dès qu'elle a passé les contrôles automatiques, "
                "pour essayer avant l'équipe.")


def notice_path(name: str) -> Path:
    """Notice livrée à côté de l'exécutable installé, ou à la racine des sources."""
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
    return base / name


def open_notice(name: str) -> bool:
    path = notice_path(name)
    return path.is_file() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def channel_key(label: str) -> str:
    return next((k for k, v in CHANNEL_LABELS.items() if v == label), "test")


AUTO_FIRST_CHECK_MS = 10_000
AUTO_INTERVAL_MS = 30 * 60_000


def auto_updates_supported() -> bool:
    """Seule l'application Windows installée peut s'installer elle-même."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


class UpdatePanel(QWidget):
    def __init__(self, parent=None, *, data_dir: Path,
                 can_install: Callable[[], str | None],
                 on_installed: Callable[[], None], log: Callable[[str], None],
                 auto_enabled: BooleanVar | None = None,
                 auto_supported: bool | None = None,
                 channel: StringVar | None = None):
        super().__init__(parent)
        self.setObjectName("page")
        self.auto_enabled = auto_enabled if auto_enabled is not None else BooleanVar(False)
        self.auto_supported = auto_updates_supported() if auto_supported is None else auto_supported
        self.auto_mode = False      # Opération en cours lancée par le mode automatique.
        self.auto_ready = False     # Installateur vérifié, en attente d'installation.
        self._auto_timer = QTimer(self)
        self._auto_timer.setSingleShot(True)
        self._auto_timer.timeout.connect(self._auto_tick)
        self.channel = channel if channel is not None else StringVar(CHANNEL_LABELS["test"])
        self.data_dir = data_dir
        self.client = UpdateClient(current_version=__version__, data_dir=data_dir,
                                   channel=channel_key(self.channel.get()))
        self.can_install = can_install
        self.on_installed = on_installed
        self.log = log
        self.on_channel_changed = None
        self.info = None
        self.downloaded = None
        self.busy = False
        self.installing = False
        self._worker = None
        self._events = queue.SimpleQueue()
        self._cancel = threading.Event()
        self._close_requested = False
        self._last_progress = 0.0
        self.status = StringVar("Recherche automatique au démarrage puis toutes les 30 minutes"
                                if self.auto_supported and self.auto_enabled.get()
                                else "Recherche à la demande")
        self.release = StringVar("")
        self.progress = Var(0.0)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(8)
        layout.addWidget(text_label("MISES À JOUR", role="heading"))
        row = QHBoxLayout()
        self.installed = text_label("")
        row.addWidget(self.installed)
        row.addSpacing(16)
        row.addWidget(text_label("Canal de mise à jour"))
        self.channel_combo = Combo(self.channel, tuple(CHANNEL_LABELS.values()), width=8,
                                   on_select=self._channel_changed)
        row.addWidget(self.channel_combo)
        row.addWidget(help_badge(CHANNEL_HELP))
        row.addStretch(1)
        layout.addLayout(row)
        self._show_installed()
        layout.addWidget(text_label("Les prochaines versions se téléchargent ici, sans compte GitHub ni "
                                    "recherche de fichiers.", wrap=True))
        layout.addWidget(bound_check("Télécharger et installer automatiquement les nouvelles versions "
                                     "(jamais pendant une capture ou une réception)",
                                     self.auto_enabled, self._auto_setting_changed))
        if not self.auto_supported:
            layout.addWidget(text_label("Mode automatique actif uniquement dans l'application Windows installée.",
                                        muted=True))
        row = QHBoxLayout()
        self.check_button = QPushButton("Vérifier les mises à jour")
        self.check_button.setProperty("primary", True)
        self.check_button.clicked.connect(self.check)
        self.install_button = QPushButton("Télécharger et installer")
        self.install_button.clicked.connect(self.update)
        self.install_button.setEnabled(False)
        self.cancel_button = QPushButton("Annuler le téléchargement")
        self.cancel_button.clicked.connect(self.cancel)
        self.cancel_button.setEnabled(False)
        for button in (self.check_button, self.install_button, self.cancel_button):
            row.addWidget(button)
        row.addStretch(1)
        layout.addSpacing(8)
        layout.addLayout(row)
        layout.addWidget(bound_label(self.status, wrap=True))
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setTextVisible(False)
        self.progress.watch(lambda value: self.progress_bar.setValue(int(float(value) * 10)))
        layout.addWidget(self.progress_bar)
        layout.addWidget(bound_label(self.release, wrap=True, bold=True))
        self.notes = QPlainTextEdit()
        self.notes.setReadOnly(True)
        layout.addWidget(self.notes, 1)
        layout.addWidget(text_label("Arrête la réception et la capture avant l'installation. Tes réglages, "
                                    "sessions et circuits sont conservés.", muted=True, wrap=True))
        legal = QHBoxLayout()
        legal.addWidget(text_label("© 2026 glili35 · Race Control Écurie est un outil indépendant, non affilié "
                                   "à Sony Interactive Entertainment ni à Polyphony Digital.", muted=True))
        legal.addStretch(1)
        for title, name in (("Licence", "LICENSE.txt"), ("Composants tiers", "THIRD_PARTY_NOTICES.txt")):
            link = QPushButton(title)
            link.clicked.connect(lambda _=False, n=name: open_notice(n))
            legal.addWidget(link)
        layout.addLayout(legal)

    def _spawn(self, action, kind):
        if self.busy or self._close_requested:
            return
        self.busy = True
        self._cancel.clear()
        self.check_button.setEnabled(False)
        self.install_button.setEnabled(False)

        def run():
            try:
                result = action()
                self._events.put((kind, result))
            except UpdateCancelled:
                self._events.put(("cancelled", None))
            except InstallerFileError as exc:
                self._events.put(("invalid_installer", str(exc)))
            except Exception as exc:
                self._events.put(("error", str(exc)))

        self._worker = threading.Thread(target=run, name="GT7-Update", daemon=True)
        try:
            self._worker.start()
        except RuntimeError:
            self._worker = None
            self.busy = False
            self.installing = False
            self.check_button.setEnabled(True)
            self.status.set("Impossible de démarrer la mise à jour. Réessaie après avoir fermé les tâches en cours.")

    # --- Mode automatique -------------------------------------------------
    def start_auto(self, first_delay_ms: int = AUTO_FIRST_CHECK_MS):
        """Programme les recherches automatiques (sans effet hors Windows installé)."""
        if self.auto_supported and not self._auto_timer.isActive() and not self._close_requested:
            self._auto_timer.start(first_delay_ms)

    def _auto_tick(self):
        if self._close_requested:
            return
        self.auto_check()
        self._auto_timer.start(AUTO_INTERVAL_MS)

    def _auto_setting_changed(self):
        if self.auto_enabled.get():
            self.status.set("Mode automatique activé")
            self.start_auto(1_000)
        else:
            self.status.set("Mode automatique désactivé · recherche à la demande")

    def auto_check(self):
        """Recherche silencieuse ; ne remplace pas un fichier déjà prêt."""
        if (not self.auto_supported or not self.auto_enabled.get() or self.busy
                or self._close_requested or self.auto_ready or self.installing):
            return False
        self.auto_mode = True
        self.check()
        return True

    def install_auto(self, *, relaunch: bool = True):
        """Installation silencieuse du fichier prêt ; refusée pendant une capture."""
        if not self.auto_ready or self.busy or self._close_requested:
            return False
        reason = self.can_install()
        if reason:
            self.status.set("Mise à jour prête. " + reason)
            return False
        self.installing = True
        self.status.set(f"Installation de la version {self.info.version}…")
        info, path = self.info, self.downloaded
        self._spawn(lambda: launch_installer(self.client, info, path, silent=True, relaunch=relaunch), "installed")
        return True

    def install_on_exit(self):
        """Lance l'installation silencieuse pendant la fermeture, sans relance."""
        if not self.auto_ready or self.installing or self.downloaded is None:
            return False
        try:
            launch_installer(self.client, self.info, self.downloaded, silent=True, relaunch=False)
        except Exception as exc:
            self.log("Mise à jour à la fermeture impossible : " + str(exc))
            return False
        self.auto_ready = False
        return True

    def _enable_install(self, text):
        self.install_button.setText(text)
        self.install_button.setEnabled(True)

    def _download(self, info):
        self.status.set(f"Téléchargement de la version {info.version}…")
        self.progress.set(0)
        self._last_progress = 0
        self.cancel_button.setEnabled(True)
        self._spawn(lambda: self.client.download(info, on_progress=self._progress, cancel=self._cancel), "downloaded")

    def _show_installed(self):
        self.installed.setText(f"Version installée : {__version__}")

    def _channel_changed(self):
        """Nouveau canal : la recherche repart de zéro ; refusé pendant un téléchargement."""
        key = channel_key(self.channel.get())
        if key == self.client.channel:
            return
        if self.busy:
            self.channel.set(CHANNEL_LABELS[self.client.channel])
            self.status.set("Attends la fin de l'opération en cours avant de changer de canal.")
            return
        self.client = UpdateClient(current_version=__version__, data_dir=self.data_dir, channel=key)
        self.auto_ready = False
        self.info = None
        self.downloaded = None
        self.install_button.setEnabled(False)
        self.release.set("")
        self._set_notes("")
        self.status.set(f"Canal {CHANNEL_LABELS[key]} choisi.")
        self.log(f"Canal de mise à jour : {CHANNEL_LABELS[key]}")
        if self.on_channel_changed is not None:
            self.on_channel_changed()

    def check(self):
        if self.busy or self._close_requested:
            return
        self.auto_ready = False
        self.info = None
        self.downloaded = None
        self.progress.set(0)
        self.status.set("Recherche d'une nouvelle version…")
        self.release.set("")
        self._set_notes("")
        self._spawn(self.client.check, "checked")

    def _set_notes(self, text):
        self.notes.setPlainText(text[:12000])

    def _progress(self, downloaded, total):
        now = time.monotonic()
        if downloaded == total or now - self._last_progress >= 0.15:
            self._last_progress = now
            self._events.put(("progress", (downloaded, total)))

    def update(self):
        if self.busy or self._close_requested or self.info is None:
            return
        reason = self.can_install()
        if reason:
            self.status.set(reason)
            return
        if sys.platform != "win32" or not getattr(sys, "frozen", False):
            self.status.set("L'installation est disponible depuis l'application Windows installée.")
            return
        self.auto_mode = False
        if self.downloaded is not None:
            self._install()
            return
        self._download(self.info)

    def _install(self):
        if self._close_requested:
            return
        self.auto_ready = False
        reason = self.can_install()
        if reason:
            self.status.set("Fichier prêt. " + reason)
            self._enable_install("Installer maintenant")
            return
        self.installing = True
        self.status.set("Fichier vérifié · ouverture de l'installateur Windows…")
        info, path = self.info, self.downloaded
        self._spawn(lambda: launch_installer(self.client, info, path), "installed")

    def cancel(self):
        if self.busy and not self.installing:
            self.auto_mode = False
            self._cancel.set()
            self.status.set("Annulation du téléchargement…")

    def request_close(self):
        self._close_requested = True
        self._cancel.set()
        self._auto_timer.stop()

    def poll(self):
        """Appelé uniquement depuis la boucle Qt principale."""
        for _ in range(40):
            try:
                kind, result = self._events.get_nowait()
            except queue.Empty:
                break
            if kind == "progress":
                done, total = result
                self.progress.set(min(100, done * 100 / total) if total else 0)
                if not self._cancel.is_set():
                    self.status.set(f"Téléchargement : {done / 1048576:.1f} / {total / 1048576:.1f} Mo")
                continue
            if self._worker is not None:
                self._worker.join(timeout=0.2)
                if self._worker.is_alive():
                    self._events.put((kind, result))
                    break
                self._worker = None
            self.busy = False
            self.installing = False
            self.cancel_button.setEnabled(False)
            if self._close_requested:
                continue
            if kind == "downloaded" and self._cancel.is_set():
                kind, result = "cancelled", None
            self.check_button.setEnabled(True)
            auto = self.auto_mode
            if kind not in ("checked",):
                self.auto_mode = False
            if kind == "checked":
                self.info = result
                if result is None:
                    self.auto_mode = False
                    self.status.set(f"Tu utilises la dernière version disponible : {__version__}.")
                elif auto:
                    self.release.set("Évolutions de cette version")
                    self._set_notes(result.release_notes)
                    self.log(f"Mise à jour {result.version} trouvée · téléchargement automatique.")
                    self._download(result)
                else:
                    self.status.set(f"Nouvelle version disponible : {result.version}")
                    self.release.set("Évolutions de cette version")
                    self._set_notes(result.release_notes)
                    self._enable_install("Télécharger et installer")
            elif kind == "downloaded":
                self.downloaded = result
                self.progress.set(100)
                if auto:
                    self.auto_ready = True
                    self.status.set(f"Version {self.info.version} prête · installation automatique "
                                    "dès que le logiciel est libre")
                    self._enable_install("Installer maintenant")
                else:
                    self.status.set("Téléchargement terminé · fichier vérifié")
                    self._install()
            elif kind == "installed":
                self.auto_ready = False  # Ne pas relancer l'installateur à la fermeture.
                self.status.set("Installateur lancé · fermeture de l'application")
                self.on_installed()
                break
            elif kind == "cancelled":
                self.status.set("Téléchargement annulé. La version actuelle reste disponible.")
                if self.info is not None:
                    self.install_button.setEnabled(True)
            elif kind == "invalid_installer":
                self.auto_ready = False
                self.downloaded = None
                self.progress.set(0)
                self.status.set(result)
                self.log("Mise à jour : " + result)
                if self.info is not None:
                    self._enable_install("Télécharger à nouveau")
            elif kind == "error":
                # Pas de nouvel essai automatique en boucle : le bouton reste disponible.
                self.auto_ready = False
                self.status.set(result)
                self.log("Mise à jour : " + result)
                if self.info is not None:
                    self._enable_install("Réessayer l'installation" if self.downloaded else "Réessayer le téléchargement")
