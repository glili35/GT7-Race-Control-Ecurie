"""Numérotation de dernier recours : sens inverses, variantes et tracés sans relevé."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from racecontrol import circuits

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "circuits_gt7"


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


class CornerDerivedTests(unittest.TestCase):
    def setUp(self):
        self.library = circuits.CircuitLibrary(Path(tempfile.mkdtemp()) / "cache")
        self.catalog = {e["official_id"]: e for e in load("index.json")["configurations"]}

    def test_every_configuration_with_a_gt7_line_is_numbered(self):
        lines = {p["official_id"] for p in load("track_paths.json")["paths"]}
        missing = [self.catalog[i]["official_name"] for i in sorted(lines)
                   if not self.library.annotations_virages(self.catalog[i]["official_name"]).points]
        self.assertEqual(missing, [])

    def test_derived_numbers_never_replace_surveyed_ones(self):
        main = {k for k, v in load("corners.json")["configurations"].items() if v.get("status") != "missing"}
        surveyed = main | set(load("corners_supplement.json")["configurations"])
        derived = load("corners_derived.json")["configurations"]
        self.assertFalse(surveyed & set(derived))
        for identifier, item in derived.items():
            numbers = [c["n"] for c in item["corners"]]
            self.assertEqual(numbers, list(range(1, len(numbers) + 1)), identifier)
            if item["expected_turns"]:
                self.assertLessEqual(len(numbers), item["expected_turns"], identifier)
            self.assertIn(item["status"], ("derived", "computed"))

    def test_statuses_are_exposed_to_the_app(self):
        reverse = self.library.annotations_virages("Trial Mountain Circuit")
        self.assertEqual(reverse.status, "derived")
        self.assertEqual(len(reverse.points), 15)
        computed = self.library.annotations_virages("Autumn Ring - Mini")
        self.assertEqual(computed.status, "computed")
        spa24 = self.library.annotations_virages("Spa 24h Layout")
        spa = self.library.annotations_virages("Circuit de Spa-Francorchamps")
        self.assertEqual([(c.x, c.z) for c in spa24.points], [(c.x, c.z) for c in spa.points])

    def test_brands_hatch_indy_uses_public_corner_names(self):
        names = [c.name for c in self.library.annotations_virages("Brands Hatch Indy Circuit").points]
        self.assertEqual(names, ["Paddock Hill Bend", "Druids", "Graham Hill Bend", "Clearways", "Clark Curve"])

    def test_generator_reproduces_the_embedded_file(self):
        temp = Path(tempfile.mkdtemp())
        for name in ("index.json", "corners.json", "corners_supplement.json", "sectors.json", "track_paths.json"):
            shutil.copy(ROOT / name, temp / name)
        subprocess.run([sys.executable, "-I", str(REPO / "scripts" / "build_derived_corners.py"),
                        "--data-dir", str(temp)], check=True, capture_output=True)
        self.assertEqual((temp / "corners_derived.json").read_bytes(), (ROOT / "corners_derived.json").read_bytes())

    def test_invalid_derived_file_is_ignored(self):
        temp = Path(tempfile.mkdtemp())
        for name in ("index.json", "corners.json", "corners_supplement.json"):
            shutil.copy(ROOT / name, temp / name)
        (temp / "corners_derived.json").write_text("[]", encoding="utf-8")
        library = circuits.CircuitLibrary(temp / "cache", temp / "index.json")
        self.assertEqual(library.annotations_virages("Trial Mountain Circuit").points, ())
        self.assertEqual(len(library.annotations_virages("Fuji International Speedway").points), 16)


if __name__ == "__main__":
    unittest.main()
