"""Archive de diagnostic à joindre à une demande d'aide.

Elle reste sur le PC : l'utilisateur choisit à qui l'envoyer. Les invitations,
clés, codes d'accès et adresses de connexion sont retirés, du journal comme des
réglages, avant l'écriture.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import platform
import re
import sys
import time
import zipfile

# Réglages jamais exportés : ils ouvrent l'accès à l'équipe ou la localisent.
SECRET_SETTINGS = frozenset({"invitation", "relay_access", "relay_url", "host"})
_INVITATION = re.compile(r"gt7(?:rc|relay)://\S+", re.IGNORECASE)
_LONG_TOKEN = re.compile(r"\b[A-Za-z0-9_\-=]{40,}")
MAX_JOURNAL_CHARS = 400_000


def redact(text: str) -> str:
    """Retire les invitations et les longues chaînes qui ressemblent à des clés."""
    text = _INVITATION.sub("[invitation masquée]", text)
    text = _LONG_TOKEN.sub("[clé masquée]", text)
    home = str(Path.home())
    if len(home) > 3:
        text = text.replace(home, "~")
    return text


def safe_settings(settings: dict) -> dict:
    result = {}
    for key, value in settings.items():
        if key in SECRET_SETTINGS:
            result[key] = "[masqué]" if value else ""
        elif key == "dashboard" and isinstance(value, dict):
            result[key] = {k: v for k, v in value.items() if k != "state"} | {"state": "[disposition omise]"}
        elif isinstance(value, str):
            result[key] = redact(value)
        else:
            result[key] = value
    return result


def system_summary(version: str, extra: dict | None = None) -> str:
    lines = [f"Race Control Écurie {version}",
             f"Créé le {time.strftime('%Y-%m-%d %H:%M:%S')}",
             f"Système : {platform.platform()}",
             f"Python : {platform.python_version()} ({'application installée' if getattr(sys, 'frozen', False) else 'sources'})"]
    try:
        from PySide6 import __version__ as pyside
        lines.append(f"Qt for Python : {pyside}")
    except Exception:
        pass
    for key, value in (extra or {}).items():
        lines.append(f"{key} : {redact(str(value))}")
    return "\n".join(lines) + "\n"


def export(directory: Path, *, version: str, journal: str, settings: dict, extra: dict | None = None) -> Path:
    """Écrit ``diagnostic_AAAAMMJJ_HHMMSS.zip`` dans ``directory`` et retourne son chemin."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / time.strftime("diagnostic_%Y%m%d_%H%M%S.zip")
    temporary = path.with_suffix(".tmp")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("LISEZMOI.txt",
                         "Diagnostic Race Control Écurie. Invitations, clés, codes d'accès et adresses de "
                         "connexion ont été retirés. Joins ce fichier à ta demande d'aide.\n")
        archive.writestr("systeme.txt", system_summary(version, extra))
        archive.writestr("journal.txt", redact(journal[-MAX_JOURNAL_CHARS:]))
        archive.writestr("reglages.json", json.dumps(safe_settings(settings), ensure_ascii=False, indent=2))
    os.replace(temporary, path)
    return path
