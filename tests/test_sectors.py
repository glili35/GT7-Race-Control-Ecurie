"""Temps par secteur : franchissement des limites, horloge GT7 et calage."""
import json
import math
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from racecontrol import sectors
from racecontrol.fleet import FleetMonitor
from racecontrol.sectors import (SectorLayout, SectorTimer, calibrate, gate_crossing, layout_for,
                                 parse_times, thirds_layout)

RADIUS = 300.0
LAP_S = 60.0  # Un tour de cercle en 60 s exactement.


def position(t):
    angle = 2 * math.pi * (t % LAP_S) / LAP_S
    return RADIUS * math.cos(angle), RADIUS * math.sin(angle)


def at_angle(fraction):
    angle = 2 * math.pi * fraction
    return RADIUS * math.cos(angle), RADIUS * math.sin(angle)


def sample(t, *, packet=True, start_offset=0.0):
    x, z = position(t)
    lap = int((t + start_offset) // LAP_S) + 1
    return SimpleNamespace(position_x=x, position_z=z, current_lap=lap, speed_kmh=113.0, flags=1,
                           packet_id=round(t * 60) if packet else None, last_lap_ms=None)


LAYOUT = SectorLayout((at_angle(0.25), at_angle(0.5)), at_angle(0.0), "test")


class GateTests(unittest.TestCase):
    def test_crossing_is_interpolated_between_samples(self):
        self.assertAlmostEqual(gate_crossing((-10, 0, 1.0), (10, 0, 2.0), (0, 5)), 1.5)

    def test_far_or_backward_segments_do_not_cross(self):
        self.assertIsNone(gate_crossing((-10, 0, 1.0), (10, 0, 2.0), (0, 80)))
        self.assertIsNone(gate_crossing((-10, 0, 1.0), (-5, 0, 2.0), (0, 0)))
        self.assertIsNone(gate_crossing((0, 0, 1.0), (0, 0, 2.0), (0, 0)))


class TimerTests(unittest.TestCase):
    def drive(self, timer, duration, step=0.1, *, packet=True, jitter=0.0):
        laps = []
        t = 0.0
        while t <= duration:
            # L'heure de réception peut être bruitée ; le compteur GT7 ne l'est pas.
            now = t + (jitter if round(t * 10) % 2 else 0.0)
            record = timer.update(sample(t, packet=packet), now)
            if record:
                laps.append(record)
            t = round(t + step, 6)
        return laps

    def test_three_sectors_of_a_constant_speed_lap(self):
        timer = SectorTimer(LAYOUT)
        laps = self.drive(timer, 3 * LAP_S + 1)
        # Le premier tour commence avant la première mesure : il n'est pas chronométré.
        self.assertEqual([lap.lap for lap in laps], [2, 3])
        for lap in laps:
            self.assertEqual(len(lap.times_ms), 3)
            for value, expected in zip(lap.times_ms, (15000, 15000, 30000)):
                self.assertAlmostEqual(value, expected, delta=120)
        state = timer.state()
        self.assertEqual(state.count, 3)
        self.assertIn(state.current, (1, 2, 3))
        self.assertIsNotNone(state.optimal_ms)
        self.assertAlmostEqual(state.optimal_ms, 60000, delta=300)

    def test_packet_counter_absorbs_network_jitter(self):
        timer = SectorTimer(LAYOUT)
        laps = self.drive(timer, 2 * LAP_S + 1, jitter=0.25)
        self.assertTrue(laps)
        self.assertAlmostEqual(laps[0].times_ms[0], 15000, delta=120)

    def test_two_sector_track_like_bb_raceway(self):
        timer = SectorTimer(SectorLayout((at_angle(0.5),), at_angle(0.0), "test"))
        laps = self.drive(timer, 2 * LAP_S + 1)
        self.assertEqual(len(laps[0].times_ms), 2)
        self.assertAlmostEqual(laps[0].times_ms[0], 30000, delta=120)

    def test_official_lap_time_sets_the_last_sector(self):
        timer = SectorTimer(LAYOUT)
        laps = self.drive(timer, 2 * LAP_S + 1)
        timer.align_with_lap_time(laps[0].lap, 60123)
        self.assertEqual(timer.state().laps[0].total_ms, 60123)

    def test_without_layout_nothing_is_timed(self):
        timer = SectorTimer(None)
        self.assertEqual(self.drive(timer, 2 * LAP_S + 1), [])
        self.assertEqual(timer.state().count, 0)

    def test_live_split_compares_with_the_best_sector(self):
        timer = SectorTimer(LAYOUT)
        self.drive(timer, 2 * LAP_S + 16)
        number, value, delta = timer.state().last_split
        self.assertEqual(number, 1)
        self.assertAlmostEqual(value, 15000, delta=120)
        self.assertAlmostEqual(delta, 0, delta=150)


class CalibrationTests(unittest.TestCase):
    def test_boundaries_are_placed_at_the_gt7_sector_times(self):
        timer = SectorTimer(LAYOUT)
        TimerTests.drive(None, timer, 2 * LAP_S + 1)
        bounds = calibrate(timer.last_trace, [20.0, 40.0], 60.0)
        self.assertEqual(len(bounds), 1)
        expected = at_angle(20 / 60)
        self.assertLess(math.dist(bounds[0], expected), 8)

    def test_wrong_sum_is_refused(self):
        timer = SectorTimer(LAYOUT)
        TimerTests.drive(None, timer, 2 * LAP_S + 1)
        with self.assertRaises(ValueError):
            calibrate(timer.last_trace, [20.0, 30.0], 60.0)
        with self.assertRaises(ValueError):
            calibrate(timer.last_trace, [60.0], 60.0)

    def test_parse_times(self):
        self.assertEqual(parse_times("29.540 25,036"), [29.54, 25.036])
        self.assertEqual(parse_times("1'15.500 ; 0:30.25"), [75.5, 30.25])


class LayoutTests(unittest.TestCase):
    def test_priority_is_calibration_then_library_then_thirds(self):
        library = {"abc": {"finish": [300.0, 0.0, 0.0, 1.0], "boundaries": [[0.0, 300.0], [-300.0, 0.0]]}}
        line = [at_angle(i / 200) for i in range(200)]
        self.assertEqual(layout_for("abc", library, line).source, sectors.SOURCE_LIBRARY)
        calibrated = layout_for("abc", library, line, {"boundaries": [[0.0, -300.0]]})
        self.assertEqual((calibrated.source, calibrated.count), (sectors.SOURCE_CALIBRATED, 2))
        thirds = layout_for("abc", {"abc": {"finish": [300.0, 0.0, 0.0, 1.0], "boundaries": []}}, line)
        self.assertEqual((thirds.source, thirds.count), (sectors.SOURCE_THIRDS, 3))
        # Sans ligne d’arrivée relevée, le tour part du début de la ligne GT7.
        self.assertEqual(layout_for("zzz", library, line).source, sectors.SOURCE_THIRDS)
        self.assertIsNone(layout_for("zzz", library, ()))

    def test_thirds_follow_the_finish_heading(self):
        line = [at_angle(i / 300) for i in range(300)]
        layout = thirds_layout(line, [300.0, 0.0, 0.0, 1.0])
        self.assertLess(math.dist(layout.boundaries[0], at_angle(1 / 3)), 15)
        reverse = thirds_layout(line, [300.0, 0.0, 0.0, -1.0])
        self.assertLess(math.dist(reverse.boundaries[0], at_angle(2 / 3)), 15)

    def test_embedded_library_has_finish_lines_and_sectors(self):
        library = sectors.load_library()
        self.assertGreaterEqual(len(library), 90)
        self.assertGreaterEqual(sum(1 for v in library.values() if v["boundaries"]), 60)

    def test_missing_or_invalid_resource_gives_an_empty_library(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(sectors.load_library(Path(directory) / "absent.json"), {})
            bad = Path(directory) / "bad.json"
            bad.write_text("{", encoding="utf-8")
            self.assertEqual(sectors.load_library(bad), {})


class FleetTests(unittest.TestCase):
    def test_fleet_exposes_sector_times_and_the_last_lap_trace(self):
        fleet = FleetMonitor(timeout_s=60)
        fleet.set_sector_layout(LAYOUT)
        t = 0.0
        while t <= 2 * LAP_S + 1:
            fleet.ingest(2, sample(t), now=t)
            t = round(t + 0.1, 6)
        snapshot = fleet.snapshots(now=t)[1]
        self.assertEqual(snapshot.sectors.count, 3)
        self.assertEqual(len(snapshot.sectors.laps), 1)
        trace, lap, _ = fleet.last_lap_trace(2)
        self.assertEqual(lap, 2)
        self.assertGreater(len(trace), 500)
        fleet.reset(2)
        self.assertEqual(fleet.snapshots(now=t)[1].sectors.count, 3)  # La disposition est conservée.



class LineStartFallbackTests(unittest.TestCase):
    def test_line_without_surveyed_finish_starts_at_its_first_point(self):
        import math
        from racecontrol import sectors
        circle = [(500 * math.cos(t / 100 * 2 * math.pi), 500 * math.sin(t / 100 * 2 * math.pi)) for t in range(100)]
        layout = sectors.layout_for("inconnu", {}, circle)
        self.assertIsNotNone(layout)
        self.assertEqual(layout.count, 3)
        self.assertEqual(layout.source, sectors.SOURCE_THIRDS)
        self.assertAlmostEqual(layout.finish[0], 500)
        open_line = circle[:40]
        self.assertIsNone(sectors.layout_for("inconnu", {}, open_line))


class InGameSectorTests(unittest.TestCase):
    def setUp(self):
        import json
        root = Path(__file__).resolve().parents[1] / "circuits_gt7"
        self.library = sectors.load_library()
        self.catalog = {e["official_name"]: e["official_id"]
                        for e in json.loads((root / "index.json").read_text(encoding="utf-8"))["configurations"]}
        self.paths = {p["official_id"]: [tuple(q) for q in p["path"]]
                      for p in json.loads((root / "track_paths.json").read_text(encoding="utf-8"))["paths"]}

    def layout(self, name):
        identifier = self.catalog[name]
        return sectors.layout_for(identifier, self.library, self.paths.get(identifier, ()))

    def test_in_game_split_counts_override_the_community_library(self):
        for name, count in (("Brands Hatch Grand Prix Circuit", 5), ("BB Raceway", 2),
                            ("Kyoto Driving Park - Yamagiwa+Miyabi", 7), ("Suzuka Circuit", 4),
                            ("Tokyo Expressway - East Clockwise", 5), ("Spa 24h Layout", 3)):
            layout = self.layout(name)
            self.assertEqual((layout.count, layout.source), (count, sectors.SOURCE_INGAME), name)
            self.assertIsNotNone(layout.finish, name)

    def test_in_game_boundaries_lie_on_the_gt7_line(self):
        import math
        for name in ("Suzuka Circuit", "Daytona Road Course", "Kyoto Driving Park - Yamagiwa+Miyabi"):
            line = self.paths[self.catalog[name]]
            for point in self.layout(name).boundaries:
                self.assertLess(min(math.dist(point, q) for q in line), 15, name)

    def test_calibration_still_wins_and_unknown_tracks_fall_back(self):
        identifier = self.catalog["Suzuka Circuit"]
        override = {"boundaries": [[0.0, 0.0], [10.0, 10.0]]}
        self.assertEqual(sectors.layout_for(identifier, self.library, (), override).source,
                         sectors.SOURCE_CALIBRATED)
        # Le Mans : la bibliothèque donne 3 secteurs, GT7 en affiche 7.
        le_mans = self.layout("24 Heures du Mans Racing Circuit")
        self.assertEqual((le_mans.count, le_mans.source), (7, sectors.SOURCE_COUNT))
        self.assertEqual(self.layout("Nürburgring Nordschleife").count, 12)
        self.assertEqual(self.layout("Nürburgring 24h").count, 16)
        self.assertEqual(self.layout("Alsace - Village").source, sectors.SOURCE_LIBRARY)
        self.assertEqual(sectors.expected_count(self.catalog["24 Heures du Mans Racing Circuit"], self.library), 7)
        self.assertIsNone(sectors.expected_count(self.catalog["Alsace - Village"], self.library))

    def test_two_independent_in_game_surveys_agree(self):
        import json
        root = Path(__file__).resolve().parents[1] / "circuits_gt7"
        data = json.loads((root / "sectors_ingame.json").read_text(encoding="utf-8"))
        confirmed = [v for v in data["configurations"].values() if "confirmed_by" in v]
        self.assertGreaterEqual(len(confirmed), 5)
        self.assertGreaterEqual(len(data["configurations"]), 56)
        self.assertGreaterEqual(len(data["counts"]), 96)


class PacketClockTransportTests(unittest.TestCase):
    def test_packet_id_reaches_the_engineer_but_not_a_legacy_post(self):
        from types import SimpleNamespace
        from racecontrol.transport import telemetry_payload
        sample = SimpleNamespace(speed_kmh=120.0, packet_id=4242)
        self.assertEqual(telemetry_payload(sample)["packet_id"], 4242)
        self.assertNotIn("packet_id", telemetry_payload(sample, legacy=True))


if __name__ == "__main__":
    unittest.main()
