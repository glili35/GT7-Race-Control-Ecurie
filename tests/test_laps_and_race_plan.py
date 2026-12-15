"""Historique des tours, écarts, chrono de course et plan carburant."""
from __future__ import annotations

import math
from types import SimpleNamespace
import unittest

from racecontrol.fleet import FleetMonitor
from racecontrol.laps import LAP_TIME_GRACE_S, LapHistory, gaps_to_leader
from racecontrol.race_plan import RaceClock, fuel_plan, timed_laps_needed


def packet(lap, last_ms=0xFFFFFFFF, fuel=80.0, flags=1, total=0, best=None):
    return SimpleNamespace(current_lap=lap, last_lap_ms=last_ms, best_lap_ms=best or last_ms,
                           fuel_level=fuel, fuel_capacity=100.0, flags=flags, total_laps=total,
                           car_id=1, speed_kmh=150.0)


class LapHistoryTests(unittest.TestCase):
    def test_records_lap_when_time_updates_with_counter(self):
        h = LapHistory()
        h.update(packet(1), 0.0)
        record = h.update(packet(2, 90_000), 90.0)
        self.assertEqual((record.lap, record.time_ms, record.crossed_at), (1, 90_000, 90.0))

    def test_waits_for_delayed_lap_time(self):
        h = LapHistory()
        h.update(packet(1, 88_000), 0.0)
        self.assertIsNone(h.update(packet(2, 88_000), 90.0))  # Ancienne valeur.
        record = h.update(packet(2, 91_500), 90.1)
        self.assertEqual(record.time_ms, 91_500)
        self.assertEqual(record.crossed_at, 90.0)

    def test_identical_lap_time_accepted_after_grace(self):
        h = LapHistory()
        h.update(packet(1, 90_000), 0.0)
        h.update(packet(2, 90_000), 90.0)
        record = h.update(packet(2, 90_000), 90.0 + LAP_TIME_GRACE_S)
        self.assertEqual(record.lap, 1)

    def test_start_is_not_a_lap_and_skipped_laps_are_ignored(self):
        h = LapHistory()
        h.update(packet(0), 0.0)
        self.assertIsNone(h.update(packet(1, 5_000), 10.0))
        self.assertEqual(h.lap_started_at, 10.0)
        h.update(packet(4, 90_000), 300.0)  # Passages manqués.
        self.assertEqual(h.laps, ())

    def test_new_session_resets_history_and_menus_are_ignored(self):
        h = LapHistory()
        h.update(packet(1), 0.0)
        h.update(packet(2, 90_000), 90.0)
        self.assertIsNone(h.update(packet(3, 1, flags=4), 100.0))  # Chargement.
        h.update(packet(1), 200.0)
        self.assertEqual(h.laps, ())

    def test_pace_excludes_pit_laps(self):
        h = LapHistory()
        h.update(packet(1), 0.0)
        times = [90_000, 91_000, 90_500, 120_000, 90_200]
        now = 0.0
        for lap, t in enumerate(times, start=2):
            now += t / 1000
            h.update(packet(lap, t), now)
        summary = h.summary()
        self.assertEqual(len(summary.laps), 5)
        self.assertTrue(summary.laps[3].outlier)
        self.assertAlmostEqual(summary.average_ms, (90_000 + 91_000 + 90_500 + 90_200) / 4)
        self.assertEqual(summary.best_ms, 90_000)
        self.assertIsNotNone(summary.consistency_ms)

    def test_gaps_on_same_lap_and_lapped_cars(self):
        histories = {n: LapHistory() for n in range(1, 5)}
        for n, h in histories.items():
            h.update(packet(1), 0.0)
        histories[1].update(packet(2, 90_000), 90.0)
        histories[2].update(packet(2, 92_400), 92.4)
        histories[3].update(packet(2, 95_000), 95.0)
        histories[3].update(packet(3, 95_100), 190.0)
        gaps = gaps_to_leader(histories)
        self.assertEqual(gaps[3], (0, 0.0))
        self.assertEqual(gaps[1][0], 1)
        self.assertTrue(math.isnan(gaps[1][1]))
        self.assertIsNone(gaps[4])
        histories[1].update(packet(3, 99_000), 189.0)
        gaps = gaps_to_leader(histories)
        self.assertEqual(gaps[1], (0, 0.0))
        self.assertAlmostEqual(gaps[3][1], 1.0)
        self.assertEqual(gaps[2][0], 1)


class RaceClockTests(unittest.TestCase):
    def test_countdown_and_resync(self):
        clock = RaceClock()
        self.assertIsNone(clock.remaining(0.0))
        with self.assertRaises(ValueError):
            clock.start(0.0)
        clock.configure(3600)
        clock.start(100.0)
        self.assertEqual(clock.remaining(700.0), 3000.0)
        clock.set_remaining(700.0, 2990.0)
        self.assertAlmostEqual(clock.remaining(710.0), 2980.0)
        self.assertEqual(clock.remaining(10_000.0), 0.0)
        clock.configure(None)
        self.assertFalse(clock.running)

    def test_invalid_duration(self):
        for value in (0, -5, math.inf, 49 * 3600):
            with self.assertRaises(ValueError):
                RaceClock().configure(value)


class PlanTests(unittest.TestCase):
    def test_timed_laps_conservative_without_lap_progress(self):
        self.assertAlmostEqual(timed_laps_needed(900, 90, None), 11.0)

    def test_timed_laps_with_lap_progress(self):
        # 30 s restants dans le tour en cours, puis 870 s → 10 tours complets
        # (le dernier commence avant zéro et doit être terminé).
        self.assertAlmostEqual(timed_laps_needed(900, 90, 60), 30 / 90 + 10)
        # Le temps s'écoule pendant le tour en cours : on termine seulement celui-ci.
        self.assertAlmostEqual(timed_laps_needed(10, 90, 60), 30 / 90)

    def test_plan_without_stop(self):
        plan = fuel_plan(5.0, 80.0, 10, 10)
        self.assertEqual((plan.stops, plan.fuel_to_add_percent, plan.last_lap_before_stop), (0, 0.0, None))
        self.assertEqual(plan.fuel_needed_percent, 50.0)

    def test_plan_with_stops_and_latest_lap(self):
        plan = fuel_plan(5.0, 40.0, 10, 30)  # 150 % nécessaires, 40 % à bord.
        self.assertEqual(plan.stops, 2)
        self.assertAlmostEqual(plan.fuel_to_add_percent, 113.0)
        # (40 - 3) / 5 = 7,4 tours couverts, tour en cours compris → fin du tour 16.
        self.assertEqual(plan.last_lap_before_stop, 16)


class FleetTimedRaceTests(unittest.TestCase):
    def drive(self, fleet, car, lap, now, last_ms=0xFFFFFFFF, fuel=80.0):
        fleet.ingest(car, packet(lap, last_ms, fuel=fuel), now=now)

    def test_clock_starts_on_lap_one_and_feeds_timed_strategy(self):
        fleet = FleetMonitor(timeout_s=500)
        fleet.race_clock.configure(30 * 60)
        self.drive(fleet, 1, 0, 0.0)
        self.assertFalse(fleet.race_clock.running)
        self.drive(fleet, 1, 1, 5.0, fuel=99.0)
        self.assertTrue(fleet.race_clock.running)
        fuel, now = 99.0, 5.0
        for lap in range(2, 6):
            now += 90.0
            fuel -= 4.0
            self.drive(fleet, 1, lap, now, last_ms=90_000 + lap, fuel=fuel)
        car = fleet.snapshots(now=now)[0]
        self.assertAlmostEqual(car.race_remaining_s, 1800 - (now - 5.0))
        self.assertAlmostEqual(car.average_lap_ms, 90_003.5)
        self.assertAlmostEqual(car.consumption_percent_per_lap, 4.0)
        # 1440 s restants au passage : 16 tours × 4 % = 64 %, 83 % à bord.
        self.assertAlmostEqual(car.laps_needed, 1 + 15)
        self.assertEqual(car.stops_needed, 0)
        self.assertEqual(car.gap_laps, 0)
        self.assertEqual(len(car.lap_history), 4)

    def test_timed_shortage_raises_alert(self):
        fleet = FleetMonitor(timeout_s=500)
        fleet.race_clock.configure(60 * 60)
        self.drive(fleet, 2, 0, 0.0)
        fuel, now = 60.0, 0.0
        for lap in range(1, 6):
            now += 90.0
            self.drive(fleet, 2, lap, now, last_ms=90_000 + lap, fuel=fuel)
            fuel -= 5.0
        car = fleet.snapshots(now=now)[1]
        self.assertGreater(car.stops_needed, 0)
        self.assertIn("CARBURANT ESTIMÉ INSUFFISANT", car.alerts)
        self.assertIsNotNone(car.last_lap_before_stop)

    def test_lap_race_plan(self):
        fleet = FleetMonitor(timeout_s=500)
        fuel, now = 90.0, 0.0
        for lap in range(1, 6):
            fleet.ingest(3, packet(lap, 90_000 + lap, fuel=fuel, total=30), now=now)
            now += 90.0
            fuel -= 3.0
        car = fleet.snapshots(now=now)[2]
        self.assertEqual(car.laps_needed, 26.0)
        self.assertEqual(car.stops_needed, 0)  # 26 tours × 3 % = 78 % à bord.
        self.assertIsNone(car.race_remaining_s)


if __name__ == "__main__":
    unittest.main()
