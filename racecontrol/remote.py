"""Pilotes à distance sans frais : la connexion directe à travers Tailscale.

Tailscale crée un réseau privé chiffré entre les PC, sans ouvrir de port sur la
box et même derrière une adresse partagée par l'opérateur (CGNAT, 4G/5G). La
liaison du logiciel ne change pas : l'invitation désigne simplement l'adresse
Tailscale du PC de l'ingénieur (plage 100.64.0.0/10) et l'empreinte du
certificat reste vérifiée de bout en bout. Ce module ne lance ni ne règle
Tailscale : il repère son adresse et explique les étapes.
"""
from __future__ import annotations

import ipaddress
import socket
from typing import Callable

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .qtui import text_label

TAILSCALE_NETWORK = ipaddress.ip_network("100.64.0.0/10")
TAILSCALE_DNS = "100.100.100.100"          # Service DNS interne de Tailscale, jamais l'adresse d'un PC.
DOWNLOAD_URL = "https://tailscale.com/download"
MACHINES_URL = "https://login.tailscale.com/admin/machines"

ENGINEER_STEPS = (
    ("Installe Tailscale sur ce PC",
     "Crée un compte gratuit et connecte ce PC. Aucun réglage de box, aucun port à ouvrir."),
    ("Partage ce PC avec chaque pilote",
     "Console Tailscale › Machines › menu « ⋯ » de ce PC › « Share… » : un lien d'invitation par pilote. "
     "Le pilote n'accède qu'à ce PC, pas au reste de ton réseau."),
    ("Utilise l'adresse Tailscale",
     "Bouton ci-dessous, puis « Ouvrir la réception ». Si Windows demande l'accès au réseau, autorise-le "
     "(réseaux privés et publics)."),
    ("Envoie les invitations",
     "« Copier l'invitation » pour chaque voiture. Une invitation déjà envoyée avec l'ancienne adresse "
     "doit être recopiée."),
)

PILOT_STEPS = (
    ("Installe Tailscale", "Compte gratuit, puis ouvre le lien de partage envoyé par ton ingénieur et accepte-le."),
    ("Laisse Tailscale connecté", "Pendant toute la course, sur le PC relié à la PS5."),
    ("Colle ton invitation", "Comme d'habitude, onglet « Poste pilote » : rien d'autre ne change."),
)


def is_tailscale(host: str | None) -> bool:
    try:
        address = ipaddress.ip_address((host or "").strip())
    except ValueError:
        return False
    return address.version == 4 and address in TAILSCALE_NETWORK and str(address) != TAILSCALE_DNS


def _candidates() -> list[str]:
    found = []
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    try:
        # Un « connect » UDP n'envoie rien : il demande seulement au système quelle
        # adresse locale servirait à joindre le réseau Tailscale.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect((TAILSCALE_DNS, 53))
            found.append(probe.getsockname()[0])
    except OSError:
        pass
    return found


def tailscale_address(candidates: Callable[[], list[str]] = _candidates) -> str | None:
    """Adresse Tailscale de ce PC, ou None si Tailscale n'est pas connecté."""
    return next((address for address in candidates() if is_tailscale(address)), None)


def unreachable_hint(host: str | None, local: str | None) -> str:
    """Conseil à ajouter quand le poste ingénieur est injoignable par Tailscale."""
    if not is_tailscale(host):
        return ""
    if local is None:
        return (" Cette invitation passe par Tailscale : lance Tailscale sur ce PC et accepte le partage "
                "envoyé par ton ingénieur.")
    return " Tailscale est actif : vérifie que l'ingénieur a ouvert la réception et que son PC est connecté."


def _step(number: int, title: str, text: str) -> QWidget:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 3, 0, 3)
    layout.setSpacing(12)
    badge = QLabel(str(number))
    badge.setObjectName("guideNumber")
    badge.setFixedSize(28, 28)
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
    body = QVBoxLayout()
    body.setSpacing(2)
    body.addWidget(text_label(title, bold=True))
    body.addWidget(text_label(text, muted=True, wrap=True))
    layout.addLayout(body, 1)
    return row


class RemoteDialog(QDialog):
    """Étapes Tailscale ; ``on_use(adresse)`` reçoit l'adresse choisie par l'ingénieur."""

    def __init__(self, parent=None, *, current_host: str = "", on_use: Callable[[str], None] | None = None,
                 detect: Callable[[], str | None] | None = None):
        super().__init__(parent)
        self.setObjectName("guide")
        self.setWindowTitle("Pilotes à distance")
        self.setMinimumWidth(620)
        self.on_use = on_use
        self.detect = detect or (lambda: tailscale_address())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(6)
        layout.addWidget(text_label("PILOTES À DISTANCE, SANS FRAIS", role="heading"))
        layout.addWidget(text_label(
            "Tes pilotes sont chez eux ? Tailscale (gratuit pour un usage personnel) relie vos PC par un réseau "
            "privé chiffré, même quand la box ne permet pas d'ouvrir un port. La télémétrie reste chiffrée et "
            "vérifiée par le logiciel comme en connexion directe.", wrap=True))
        separator = QFrame()
        separator.setObjectName("separator")
        layout.addWidget(separator)
        layout.addWidget(text_label("INGÉNIEUR", role="subheading"))
        for number, (title, text) in enumerate(ENGINEER_STEPS, 1):
            layout.addWidget(_step(number, title, text))
        layout.addWidget(text_label("CHAQUE PILOTE", role="subheading"))
        for number, (title, text) in enumerate(PILOT_STEPS, 1):
            layout.addWidget(_step(number, title, text))
        layout.addSpacing(6)
        status_row = QHBoxLayout()
        self.status = text_label("", wrap=True)
        status_row.addWidget(self.status, 1)
        self.refresh_button = QPushButton("Rechercher à nouveau")
        self.refresh_button.clicked.connect(self.refresh)
        status_row.addWidget(self.refresh_button)
        self.use_button = QPushButton("Utiliser l'adresse Tailscale")
        self.use_button.setProperty("primary", True)
        self.use_button.clicked.connect(self._use)
        status_row.addWidget(self.use_button)
        layout.addLayout(status_row)
        row = QHBoxLayout()
        for text, url in (("Télécharger Tailscale", DOWNLOAD_URL), ("Console Tailscale (partage)", MACHINES_URL)):
            link = QPushButton(text)
            link.clicked.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u)))
            row.addWidget(link)
        row.addStretch(1)
        close = QPushButton("Fermer")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        layout.addLayout(row)
        self.current_host = current_host
        self.address = None
        self.refresh()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        # Textes sur plusieurs lignes : hauteur calculée pour la largeur réelle.
        needed = self.heightForWidth(self.width())
        if needed > self.height():
            self.resize(self.width(), needed)

    def refresh(self) -> None:
        self.address = self.detect()
        if self.address is None:
            self.status.setText("Tailscale n'est pas connecté sur ce PC. Installe-le ou connecte-le, puis "
                                "« Rechercher à nouveau ».")
        elif self.address == self.current_host:
            self.status.setText(f"Adresse Tailscale de ce PC : {self.address} · déjà utilisée.")
        else:
            self.status.setText(f"Adresse Tailscale de ce PC : {self.address}")
        self.use_button.setEnabled(self.address is not None and self.address != self.current_host)

    def _use(self) -> None:
        if self.address is None:
            return
        self.current_host = self.address
        if self.on_use is not None:
            self.on_use(self.address)
        self.refresh()
