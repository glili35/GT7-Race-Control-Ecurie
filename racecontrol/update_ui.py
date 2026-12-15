"""Mises à jour du canal Test : à la demande ou automatiques.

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
from tkinter import ttk
import tkinter as tk
from typing import Callable

from . import __version__
from .update_install import InstallerFileError, launch_installer
from .updates import UpdateCancelled, UpdateClient


AUTO_FIRST_CHECK_MS = 10_000
AUTO_INTERVAL_MS = 30 * 60_000


def auto_updates_supported() -> bool:
    """Seule l'application Windows installée peut s'installer elle-même."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


class UpdatePanel(ttk.Frame):
    def __init__(self, parent, *, data_dir: Path,
                 can_install: Callable[[], str | None],
                 on_installed: Callable[[], None], log: Callable[[str], None],
                 auto_enabled: tk.BooleanVar | None = None,
                 auto_supported: bool | None = None):
        super().__init__(parent, padding=20)
        self.auto_enabled = auto_enabled if auto_enabled is not None else tk.BooleanVar(value=False)
        self.auto_supported = auto_updates_supported() if auto_supported is None else auto_supported
        self.auto_mode = False      # Opération en cours lancée par le mode automatique.
        self.auto_ready = False     # Installateur vérifié, en attente d'installation.
        self._auto_timer = None
        self.client = UpdateClient(current_version=__version__, data_dir=data_dir)
        self.can_install = can_install
        self.on_installed = on_installed
        self.log = log
        self.info = None
        self.downloaded = None
        self.busy = False
        self.installing = False
        self._worker = None
        self._events = queue.SimpleQueue()
        self._cancel = threading.Event()
        self._close_requested = False
        self._last_progress = 0.0
        self.status = tk.StringVar(value=("Recherche automatique au démarrage puis toutes les 30 minutes"
                                          if self.auto_supported and self.auto_enabled.get()
                                          else "Recherche à la demande"))
        self.release = tk.StringVar(value="")
        self.progress = tk.DoubleVar(value=0)
        ttk.Label(self, text="MISES À JOUR", font=("Segoe UI", 18, "bold")).pack(anchor="w", pady=(0, 12))
        ttk.Label(self, text=f"Version installée : {__version__} · Canal Test").pack(anchor="w", pady=5)
        ttk.Label(self, text="Les prochaines versions se téléchargent ici, sans compte GitHub ni recherche de fichiers.",
                  wraplength=1000).pack(anchor="w", pady=6)
        ttk.Checkbutton(self, text="Télécharger et installer automatiquement les nouvelles versions "
                                   "(jamais pendant une capture ou une réception)",
                        variable=self.auto_enabled,
                        command=self._auto_setting_changed).pack(anchor="w", pady=(8, 0))
        if not self.auto_supported:
            ttk.Label(self, text="Mode automatique actif uniquement dans l'application Windows installée.",
                      foreground="#8fa3b8").pack(anchor="w")
        row = ttk.Frame(self)
        row.pack(fill="x", pady=18)
        self.check_button = ttk.Button(row, text="Vérifier les mises à jour", command=self.check)
        self.check_button.pack(side="left")
        self.install_button = ttk.Button(row, text="Télécharger et installer", command=self.update, state="disabled")
        self.install_button.pack(side="left", padx=12)
        self.cancel_button = ttk.Button(row, text="Annuler le téléchargement", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="left")
        ttk.Label(self, textvariable=self.status, wraplength=1050).pack(anchor="w", pady=8)
        ttk.Progressbar(self, variable=self.progress, maximum=100).pack(fill="x", pady=9)
        ttk.Label(self, textvariable=self.release, wraplength=1050).pack(anchor="w", pady=(12, 5))
        self.notes = tk.Text(self, height=10, bg="#152233", fg="#ecf3fa", relief="flat",
                             wrap="word", state="disabled", font=("Segoe UI", 10))
        self.notes.pack(fill="both", expand=True, pady=8)
        ttk.Label(self, text="Arrête la réception et la capture avant l'installation. Tes réglages, sessions et circuits sont conservés.",
                  wraplength=1050).pack(anchor="w", pady=10)

    def _spawn(self, action, kind):
        if self.busy or self._close_requested:
            return
        self.busy = True
        self._cancel.clear()
        self.check_button.config(state="disabled")
        self.install_button.config(state="disabled")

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
            self.check_button.config(state="normal")
            self.status.set("Impossible de démarrer la mise à jour. Réessaie après avoir fermé les tâches en cours.")

    # --- Mode automatique -------------------------------------------------
    def start_auto(self, first_delay_ms: int = AUTO_FIRST_CHECK_MS):
        """Programme les recherches automatiques (sans effet hors Windows installé)."""
        if self.auto_supported and self._auto_timer is None and not self._close_requested:
            self._auto_timer = self.after(first_delay_ms, self._auto_tick)

    def _auto_tick(self):
        self._auto_timer = None
        if self._close_requested:
            return
        self.auto_check()
        self._auto_timer = self.after(AUTO_INTERVAL_MS, self._auto_tick)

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

    def _download(self, info):
        self.status.set(f"Téléchargement de la version {info.version}…")
        self.progress.set(0)
        self._last_progress = 0
        self.cancel_button.config(state="normal")
        self._spawn(lambda: self.client.download(info, on_progress=self._progress, cancel=self._cancel), "downloaded")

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
        self.notes.config(state="normal")
        self.notes.delete("1.0", "end")
        self.notes.insert("1.0", text[:12000])
        self.notes.config(state="disabled")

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
            self.install_button.config(text="Installer maintenant", state="normal")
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
        if self._auto_timer is not None:
            try:
                self.after_cancel(self._auto_timer)
            except tk.TclError:
                pass
            self._auto_timer = None

    def poll(self):
        """Appelé uniquement depuis la boucle Tk principale."""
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
            self.cancel_button.config(state="disabled")
            if self._close_requested:
                continue
            if kind == "downloaded" and self._cancel.is_set():
                kind, result = "cancelled", None
            self.check_button.config(state="normal")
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
                    self.install_button.config(text="Télécharger et installer", state="normal")
            elif kind == "downloaded":
                self.downloaded = result
                self.progress.set(100)
                if auto:
                    self.auto_ready = True
                    self.status.set(f"Version {self.info.version} prête · installation automatique "
                                    "dès que le logiciel est libre")
                    self.install_button.config(text="Installer maintenant", state="normal")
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
                    self.install_button.config(state="normal")
            elif kind == "invalid_installer":
                self.auto_ready = False
                self.downloaded = None
                self.progress.set(0)
                self.status.set(result)
                self.log("Mise à jour : " + result)
                if self.info is not None:
                    self.install_button.config(text="Télécharger à nouveau", state="normal")
            elif kind == "error":
                # Pas de nouvel essai automatique en boucle : le bouton reste disponible.
                self.auto_ready = False
                self.status.set(result)
                self.log("Mise à jour : " + result)
                if self.info is not None:
                    self.install_button.config(text="Réessayer l'installation" if self.downloaded else "Réessayer le téléchargement", state="normal")
