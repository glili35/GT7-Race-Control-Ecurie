"""Complément de numérotation relevé sur des plans publiés (Wikimedia Commons)."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from racecontrol import circuits

ROOT = Path(__file__).resolve().parents[1] / "circuits_gt7"


class CornerSupplementTests(unittest.TestCase):
    def setUp(self):
        self.library = circuits.CircuitLibrary(Path(tempfile.mkdtemp()) / "cache")

    def test_fuji_gets_sixteen_numbered_corners_with_names(self):
        result = self.library.annotations_virages("Fuji International Speedway")
        self.assertEqual([c.n for c in result.points], list(range(1, 17)))
        self.assertEqual(result.status, "documented")
        self.assertIn("commons.wikimedia.org", result.source)
        names = {c.n: c.name for c in result.points}
        self.assertEqual(names[1], "1st")
        self.assertEqual(names[16], "Panasonic")

    def test_laguna_seca_keeps_the_8a_label(self):
        result = self.library.annotations_virages("WeatherTech Raceway Laguna Seca")
        texts = [c.text for c in result.points]
        self.assertIn("8a", texts)
        self.assertEqual(texts.count("8"), 1)
        self.assertEqual(result.status, "partial")

    def test_corner_text_defaults_to_number(self):
        point = circuits.CornerPoint(3, "", 1.0, 2.0)
        self.assertEqual(point.text, "3")

    def test_supplement_entries_never_shadow_main_annotations(self):
        overlay = json.loads((ROOT / "corners.json").read_text(encoding="utf-8"))
        supplement = json.loads((ROOT / "corners_supplement.json").read_text(encoding="utf-8"))
        main = overlay["configurations"]
        for identifier in supplement["configurations"]:
            item = main.get(identifier) if isinstance(main, dict) else None
            if item is not None:
                self.assertEqual(item.get("status"), "missing", identifier)

    def test_invalid_supplement_is_ignored_without_breaking_the_catalogue(self):
        temp = Path(tempfile.mkdtemp())
        for name in ("index.json", "corners.json"):
            shutil.copy(ROOT / name, temp / name)
        (temp / "corners_supplement.json").write_text("{broken", encoding="utf-8")
        library = circuits.CircuitLibrary(temp / "cache", temp / "index.json")
        self.assertIsNone(library.erreur_catalogue)
        result = library.annotations_virages("Fuji International Speedway")
        self.assertEqual(result.points, ())
        spa = library.annotations_virages("Circuit de Spa-Francorchamps")
        self.assertEqual(len(spa.points), 19)


if __name__ == "__main__":
    unittest.main()
