"""Icône du logiciel : fichier ICO multi-tailles et icône des fenêtres."""
from __future__ import annotations

from pathlib import Path
import struct
import unittest

from qt_support import qt_app

ROOT = Path(__file__).resolve().parent.parent


class AppIconTests(unittest.TestCase):
    def test_ico_holds_every_windows_size(self):
        data = (ROOT / "racecontrol" / "assets" / "race-control.ico").read_bytes()
        reserved, kind, count = struct.unpack_from("<HHH", data)
        self.assertEqual((reserved, kind), (0, 1))
        sizes = set()
        for index in range(count):
            width, _h, _c, _r, _p, _b, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * index)
            self.assertEqual(data[offset:offset + 8], b"\x89PNG\r\n\x1a\n")
            self.assertLessEqual(offset + length, len(data))
            sizes.add(width or 256)
        self.assertTrue({16, 24, 32, 48, 256} <= sizes)

    def test_windows_use_the_application_icon(self):
        app = qt_app()
        from racecontrol.qtui import set_app_icon
        self.assertTrue(set_app_icon(app))
        self.assertFalse(app.windowIcon().isNull())

    def test_build_and_installer_reference_the_icon(self):
        build = (ROOT / "build_windows.ps1").read_text(encoding="utf-8")
        self.assertIn('--icon "racecontrol\\assets\\race-control.ico"', build)
        self.assertIn('--add-data "racecontrol\\assets;racecontrol\\assets"', build)
        self.assertIn("SetupIconFile=racecontrol\\assets\\race-control.ico",
                      (ROOT / "installer.iss").read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    unittest.main()
