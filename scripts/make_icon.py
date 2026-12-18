"""Génère l'icône du logiciel à partir de l'emblème dessiné dans l'en-tête.

    python scripts/make_icon.py

Produit racecontrol/assets/race-control.ico (exécutable, raccourcis, barre des
tâches, installateur) et race-control.png (icône des fenêtres). Le fichier ICO
contient chaque taille en PNG, format accepté par Windows depuis Vista.
"""
from __future__ import annotations

import os
from pathlib import Path
import struct
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
ASSETS = ROOT / "racecontrol" / "assets"


def render(size: int) -> bytes:
    from racecontrol.dashboard import paint_logo
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    paint_logo(painter, size)
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def ico(images: dict[int, bytes]) -> bytes:
    header = struct.pack("<HHH", 0, 1, len(images))
    entries, offset = b"", 6 + 16 * len(images)
    for size, png in images.items():
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
    return header + entries + b"".join(images.values())


def main():
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    images = {size: render(size) for size in SIZES}
    ASSETS.mkdir(parents=True, exist_ok=True)
    (ASSETS / "race-control.ico").write_bytes(ico(images))
    (ASSETS / "race-control.png").write_bytes(images[256])
    print("Icône écrite dans", ASSETS)


if __name__ == "__main__":
    main()
