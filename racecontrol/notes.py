"""Messages courts de l'ingénieur vers les pilotes (« BOX CE TOUR », « POUSSE »…).

Le poste ingénieur numérote chaque message pour une voiture et le garde
quelques minutes ; il est renvoyé tant que le pilote n'en a pas accusé
réception. Le pilote ignore les doublons. Ces classes ne font aucun accès
réseau : la connexion directe et le relais les transportent dans leur canal
chiffré respectif.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import secrets
import threading
import time
from typing import Callable

MAX_TEXT = 80
NOTE_TTL_S = 180.0
MAX_NOTES_PER_CAR = 12
MAX_NOTES_PER_DELIVERY = 4

# (libellé court du bouton, message affiché chez le pilote)
QUICK_MESSAGES = (("BOX", "BOX CE TOUR"), ("BOX +1", "BOX AU PROCHAIN TOUR"), ("POUSSE", "POUSSE"),
                  ("ÉCART", "GÈRE L'ÉCART"), ("CARBU", "ÉCONOMISE LE CARBURANT"),
                  ("TRAFIC", "ATTENTION TRAFIC"), ("BRAVO", "BIEN JOUÉ"))

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def clean_text(text) -> str:
    """Texte affichable : une ligne, sans caractère de contrôle, 80 caractères au plus."""
    if not isinstance(text, str):
        raise ValueError("Message attendu sous forme de texte.")
    value = " ".join(_CONTROL.sub(" ", text).split())
    if not value:
        raise ValueError("Message vide.")
    return value[:MAX_TEXT]


def valid_epoch(value) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{16}", value) is not None


@dataclass
class Note:
    id: int
    car: int
    text: str
    created: float          # Horloge monotone du poste ingénieur.
    wall: float             # Heure murale, pour l'affichage et le journal.
    delivered: float | None = None


class NoteBoard:
    """Côté ingénieur : messages en attente par voiture et accusés de réception."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.epoch = secrets.token_hex(8)
        self._clock = clock
        self._lock = threading.Lock()
        self._next = 1
        self._notes: dict[int, list[Note]] = {n: [] for n in range(1, 5)}

    def send(self, car: int, text: str) -> Note:
        if type(car) is not int or not 1 <= car <= 4:
            raise ValueError("Numéro de voiture attendu : 1 à 4.")
        text = clean_text(text)
        with self._lock:
            note = Note(self._next, car, text, self._clock(), time.time())
            self._next += 1
            notes = self._notes[car]
            notes.append(note)
            del notes[:-MAX_NOTES_PER_CAR]
            return note

    def pending(self, car: int, acked: int = 0) -> list[Note]:
        """Messages récents non confirmés après ``acked``, du plus ancien au plus récent."""
        now = self._clock()
        with self._lock:
            notes = [n for n in self._notes.get(car, ()) if n.id > acked and n.delivered is None
                     and now - n.created <= NOTE_TTL_S]
        return notes[-MAX_NOTES_PER_DELIVERY:]

    def acknowledge(self, car: int, epoch: str, last_id: int) -> None:
        """Le pilote a reçu tous les messages jusqu'à ``last_id`` de cette époque."""
        if epoch != self.epoch or type(last_id) is not int or last_id <= 0:
            return
        now = self._clock()
        with self._lock:
            for note in self._notes.get(car, ()):
                if note.id <= last_id and note.delivered is None:
                    note.delivered = now

    def latest(self, car: int) -> Note | None:
        with self._lock:
            notes = self._notes.get(car)
            return notes[-1] if notes else None

    def expired(self, note: Note) -> bool:
        return note.delivered is None and self._clock() - note.created > NOTE_TTL_S


class NoteInbox:
    """Côté pilote : dédoublonne et remet chaque message une seule fois."""

    def __init__(self, on_note: Callable[[str, float], None] | None = None):
        self._on_note = on_note
        self._lock = threading.Lock()
        self.epoch = ""
        self.last_id = 0

    def header(self) -> str:
        with self._lock:
            return f"{self.epoch or '0' * 16}:{self.last_id}"

    def receive(self, epoch: str, notes) -> int:
        """Traite une livraison ; retourne le dernier identifiant reçu (pour l'accusé)."""
        if not valid_epoch(epoch) or not isinstance(notes, list) or len(notes) > MAX_NOTES_PER_DELIVERY:
            raise ValueError("Livraison de messages invalide.")
        items = []
        for item in notes:
            if (not isinstance(item, dict) or set(item) != {"id", "text"}
                    or type(item["id"]) is not int or not 0 < item["id"] < 2**53):
                raise ValueError("Message invalide.")
            items.append((item["id"], clean_text(item["text"])))
        fresh = []
        with self._lock:
            if epoch != self.epoch:
                # Poste ingénieur redémarré : nouvelle numérotation.
                self.epoch, self.last_id = epoch, 0
            for ident, text in sorted(items):
                if ident > self.last_id:
                    self.last_id = ident
                    fresh.append(text)
            last = self.last_id
        if self._on_note is not None:
            for text in fresh:
                try:
                    self._on_note(text, time.time())
                except Exception:
                    pass
        return last
