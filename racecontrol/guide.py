"""Guide de démarrage : ingénieur, pilote ou démonstration, en quelques étapes.

Ouvert automatiquement au premier lancement (aucune préférence enregistrée),
puis à tout moment par le bouton « Guide » de l'en-tête. Il ne règle rien
lui-même : il explique, puis amène sur le bon onglet.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

from . import APP_NAME
from .qtui import text_label

ENGINEER_STEPS = (
    ("Nomme tes pilotes", "Onglet « Équipe » : un nom par voiture, puis « Enregistrer mes préférences »."),
    ("Choisis le circuit", "Bloc CIRCUIT du poste ingénieur. « Reconnaître le circuit » peut le proposer "
                           "pendant que les pilotes roulent."),
    ("Ouvre la réception", "Bloc CONNEXION, connexion directe. Pilotes chez eux : bouton « Pilotes à "
                           "distance… » (Tailscale, gratuit, aucun port à ouvrir). Sinon : un port ouvert sur "
                           "ta box, ou un relais hébergé."),
    ("Envoie les invitations", "Choisis la voiture 1, « Copier l'invitation » et envoie-la au pilote 1 ; "
                               "recommence pour chaque voiture. Une invitation par voiture, à ne pas publier."),
    ("Pendant la course", "La pastille en haut indique l'état de la réception. Messages rapides en bas "
                          "(BOX, POUSSE…), « Verrouiller la disposition » pour ne rien déplacer par erreur."),
)

PILOT_STEPS = (
    ("Même réseau que la PS5", "Le PC doit être sur la même box que la console. GT7 doit être lancé."),
    ("Colle ton invitation", "Onglet « Poste pilote » : l'invitation envoyée par ton ingénieur. Vide : essai "
                             "local, sans transmission. Ton ingénieur utilise Tailscale ? Installe-le et accepte "
                             "son lien de partage avant."),
    ("Adresse de la PS5", "Facultatif. Sur la PS5 : Paramètres › Réseau › État de la connexion › Afficher "
                          "l'état de la connexion, ligne « Adresse IPv4 ». Vide : recherche automatique."),
    ("Vérifie puis connecte", "« Vérifier l'invitation », puis « Connecter la PS5 » et roule. Pastille verte "
                              "« TRANSMIS À L'INGÉNIEUR » : c'est bon."),
    ("En cas de souci", "La pastille dit quel maillon coince (PS5 introuvable, invitation refusée, ingénieur "
                        "injoignable). Onglet « Diagnostic » : « Exporter un diagnostic » pour demander de l'aide."),
)


def _step(number: int, title: str, text: str) -> QWidget:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 4, 0, 4)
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


class GuideDialog(QDialog):
    """``on_done(role)`` reçoit « engineer », « pilot », « demo » ou None (fermé)."""

    def __init__(self, parent=None, *, on_done: Callable[[str | None], None] | None = None):
        super().__init__(parent)
        self.setObjectName("guide")
        self.setWindowTitle(f"Bienvenue dans {APP_NAME}")
        self.setMinimumWidth(600)
        self.on_done = on_done
        self.role = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        self.pages = QStackedWidget()
        layout.addWidget(self.pages)
        self.pages.addWidget(self._welcome())
        self.pages.addWidget(self._steps("POSTE INGÉNIEUR", ENGINEER_STEPS, "engineer",
                                         "Aller au poste ingénieur"))
        self.pages.addWidget(self._steps("POSTE PILOTE", PILOT_STEPS, "pilot", "Aller au poste pilote"))

    def _welcome(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(text_label(f"BIENVENUE DANS {APP_NAME.upper()}", role="heading"))
        layout.addWidget(text_label("Un mur des stands pour suivre jusqu'à quatre pilotes de ton écurie sur "
                                    "Gran Turismo 7. Le même logiciel sert à l'ingénieur et aux pilotes : "
                                    "quel est ton rôle aujourd'hui ?", wrap=True))
        layout.addSpacing(6)
        for role, title, text in (
                ("engineer", "Je suis l'ingénieur", "Je reçois les voitures, je suis la course et j'envoie "
                                                    "les messages."),
                ("pilot", "Je suis pilote", "Je relie ma PS5 au poste de mon ingénieur."),
                ("demo", "Je veux d'abord voir", "Quatre voitures simulées, sans PS5 ni réseau.")):
            button = QPushButton(f"{title}\n{text}")
            button.setObjectName("guideChoice")
            button.setMinimumHeight(58)
            button.clicked.connect(lambda _=False, r=role: self._choose(r))
            setattr(self, f"{role}_button", button)
            layout.addWidget(button)
        layout.addSpacing(4)
        later = QPushButton("Plus tard")
        later.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addWidget(text_label("Ce guide reste accessible par le bouton « Guide » en haut.", muted=True))
        row.addStretch(1)
        row.addWidget(later)
        layout.addLayout(row)
        return page

    def _steps(self, title, steps, role, finish_text) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(text_label(title, role="heading"))
        separator = QFrame()
        separator.setObjectName("separator")
        layout.addWidget(separator)
        for number, (name, text) in enumerate(steps, 1):
            layout.addWidget(_step(number, name, text))
        layout.addStretch(1)
        row = QHBoxLayout()
        back = QPushButton("← Retour")
        back.clicked.connect(lambda: self.pages.setCurrentIndex(0))
        row.addWidget(back)
        row.addStretch(1)
        finish = QPushButton(finish_text)
        finish.setProperty("primary", True)
        finish.clicked.connect(lambda: self._finish(role))
        setattr(self, f"{role}_finish", finish)
        row.addWidget(finish)
        layout.addLayout(row)
        return page

    def _choose(self, role: str) -> None:
        if role == "demo":
            self._finish(role)
            return
        self.pages.setCurrentIndex(1 if role == "engineer" else 2)

    def _finish(self, role: str) -> None:
        self.role = role
        self.accept()

    def done(self, result):  # noqa: D401 - surcharge Qt
        super().done(result)
        if self.on_done is not None:
            callback, self.on_done = self.on_done, None
            callback(self.role)
