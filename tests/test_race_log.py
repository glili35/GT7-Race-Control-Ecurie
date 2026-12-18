"""Arrêts au stand, relais, événements et virages déduits des mesures GT7."""
from __future__ import annotations

import math
from types import SimpleNamespace
import unittest

from racecontrol.fleet import FleetMonitor
from racecontrol.race_log import SessionLog, TrackReference, format_ms

DRIVING = 1  # Indicateur GT7 « en piste ».


def sample(**values):
    base = dict(speed_kmh=150.0, fuel_level=60.0, fuel_capacity=100.0, current_lap=2, last_lap_ms=0,
                flags=DRIVING, position_x=0.0, position_z=0.0, throttle_percent=80.0, brake_percent=0.0,
                tyre_temperatures=(80.0, 80.0, 80.0, 80.0))
    base.update(values)
    return SimpleNamespace(**base)


class Drive:
    """Fait rouler une voiture à 10 mesures par seconde."""

    def __init__(self, fleet, car=1):
        self.fleet, self.car, self.t = fleet, car, 0.0

    def feed(self, seconds=0.1, **values):
        for _ in range(max(1, round(seconds * 10))):
            self.t += 0.1
            self.fleet.ingest(self.car, sample(**values), now=self.t)

    def snapshot(self):
        return self.fleet.snapshots(now=self.t)[self.car - 1]


def kinds(fleet):
    return [e.kind for e in fleet.all_events()]


class PitStopTests(unittest.TestCase):
    def test_refuel_while_stopped_is_a_pit_stop_with_stints_and_time_lost(self):
        fleet = FleetMonitor(timeout_s=5)
        drive = Drive(fleet)
        times = {2: 90_000, 3: 90_200, 4: 89_800, 5: 95_000, 6: 112_000, 7: 90_100, 8: 90_000}
        fuel = 60.0
        for lap in range(2, 7):
            drive.feed(1.0, current_lap=lap, last_lap_ms=times.get(lap - 1, 0), fuel_level=fuel)
            fuel -= 3
        # Arrêt dans le tour 6 : immobile 8 s, le carburant remonte progressivement.
        for step in range(80):
            drive.feed(0.1, current_lap=6, last_lap_ms=times[5], speed_kmh=0.0, fuel_level=fuel + step * 0.5,
                       tyre_temperatures=(55.0,) * 4 if step > 40 else (80.0,) * 4)
        self.assertTrue(drive.snapshot().stationary)
        drive.feed(0.5, current_lap=6, last_lap_ms=times[5], speed_kmh=40.0, fuel_level=fuel + 40)
        snapshot = drive.snapshot()
        self.assertFalse(snapshot.stationary)
        self.assertEqual(len(snapshot.pit_stops), 1)
        stop = snapshot.pit_stops[0]
        self.assertEqual(stop.lap, 6)
        self.assertAlmostEqual(stop.duration_s, 8.0, delta=0.3)
        self.assertAlmostEqual(stop.fuel_added_percent, 39.5, delta=0.6)
        self.assertTrue(stop.tyres_changed)
        self.assertIsNone(stop.lost_s)
        self.assertEqual(kinds(fleet).count("pit"), 1)
        self.assertIn("pneus changés", fleet.all_events()[-1].text)
        # Relais : le premier est terminé, le second en cours.
        self.assertEqual([s.end_lap for s in snapshot.stints], [6, None])
        first = snapshot.stints[0]
        self.assertEqual(first.start_lap, 2)
        self.assertEqual(first.laps, 4)           # Tours 2 à 5 bouclés.
        self.assertEqual(first.best_ms, 89_800)
        self.assertAlmostEqual(first.fuel_used_percent, 15.0, delta=0.1)
        # Les tours 7 et 8 bouclés : le temps perdu est calculé (tours 5 et 6 lents).
        for lap in (7, 8, 9):
            drive.feed(1.0, current_lap=lap, last_lap_ms=times[lap - 1], fuel_level=90.0)
        stop = drive.snapshot().pit_stops[0]
        self.assertAlmostEqual(stop.lost_s, (95_000 - 90_000 + 112_000 - 90_000) / 1000, delta=0.3)
        self.assertEqual(drive.snapshot().stints[-1].start_lap, 6)

    def test_stop_without_refuel_or_tyres_is_not_a_pit_stop(self):
        fleet = FleetMonitor(timeout_s=5)
        drive = Drive(fleet)
        drive.feed(1.0)
        drive.feed(5.0, speed_kmh=0.0)            # Grille de départ, attente, accident…
        drive.feed(1.0, speed_kmh=60.0)
        self.assertEqual(drive.snapshot().pit_stops, ())
        self.assertNotIn("pit", kinds(fleet))

    def test_pause_does_not_end_a_stop(self):
        fleet = FleetMonitor(timeout_s=5)
        drive = Drive(fleet)
        drive.feed(1.0)
        drive.feed(2.0, speed_kmh=0.0, fuel_level=60.0)
        drive.feed(1.0, speed_kmh=120.0, flags=DRIVING | 2)   # Jeu en pause : mesure ignorée.
        drive.feed(2.0, speed_kmh=0.0, fuel_level=70.0)
        drive.feed(0.3, speed_kmh=30.0, fuel_level=70.0)
        stops = drive.snapshot().pit_stops
        self.assertEqual(len(stops), 1)
        self.assertAlmostEqual(stops[0].duration_s, 5.0, delta=0.3)  # Pause comprise.

    def test_current_stint_freezes_when_the_car_stops_transmitting(self):
        fleet = FleetMonitor(timeout_s=5)
        drive = Drive(fleet)
        drive.feed(3.0)
        last = drive.t
        for stint in fleet.snapshots(now=last + 3600)[0].stints:
            self.assertLessEqual(stint.duration_s, last + 0.01)
        # Une heure sans mesure : le relais reste figé à la dernière mesure reçue.
        self.assertLessEqual(fleet._cars[1].analysis.current_stint(last + 3600, []).duration_s, last + 0.01)

    def test_time_lost_is_unknown_without_a_slow_lap(self):
        fleet = FleetMonitor(timeout_s=5)
        drive = Drive(fleet)
        fuel = 60.0
        for lap in range(2, 6):
            drive.feed(1.0, current_lap=lap, last_lap_ms=90_000 + lap * 10 if lap > 2 else 0, fuel_level=fuel)
        for step in range(40):
            drive.feed(0.1, current_lap=5, last_lap_ms=90_050, speed_kmh=0.0, fuel_level=fuel + step)
        drive.feed(0.5, current_lap=5, last_lap_ms=90_050, speed_kmh=40.0, fuel_level=fuel + 40)
        for lap in range(6, 12):
            drive.feed(1.0, current_lap=lap, last_lap_ms=90_000 + lap * 10, fuel_level=95.0)
        stop = drive.snapshot().pit_stops[0]
        self.assertIsNone(stop.lost_s)            # Jamais « 0.0 s » : inconnu.
        self.assertTrue(stop.lost_settled)


class IncidentTests(unittest.TestCase):
    def test_spin_needs_a_sustained_high_yaw_rate_and_has_a_cooldown(self):
        fleet = FleetMonitor(timeout_s=5)
        drive = Drive(fleet)
        drive.feed(1.0, angular_velocity=(0.0, 1.0, 0.0))     # Virage normal.
        drive.feed(0.1, angular_velocity=(0.0, 3.0, 0.0))     # Pointe isolée.
        drive.feed(0.5, angular_velocity=(0.0, 0.5, 0.0))
        self.assertNotIn("spin", kinds(fleet))
        drive.feed(0.5, speed_kmh=80.0, angular_velocity=(0.0, -3.5, 0.0))
        self.assertEqual(kinds(fleet).count("spin"), 1)
        drive.feed(0.5, angular_velocity=(0.0, 0.2, 0.0))
        drive.feed(0.5, speed_kmh=80.0, angular_velocity=(0.0, 3.5, 0.0))
        self.assertEqual(kinds(fleet).count("spin"), 1)       # Même incident.
        drive.feed(7.0, angular_velocity=(0.0, 0.2, 0.0))
        drive.feed(0.5, speed_kmh=80.0, angular_velocity=(0.0, 3.5, 0.0))
        self.assertEqual(kinds(fleet).count("spin"), 2)

    def test_lockup_and_wheelspin_from_wheel_speeds(self):
        fleet = FleetMonitor(timeout_s=5)
        drive = Drive(fleet)
        radius = 0.33
        free = 150 / 3.6 / radius
        drive.feed(1.0, wheel_angular_speeds=(free,) * 4, tyre_radii=(radius,) * 4)
        self.assertEqual(kinds(fleet), [])
        drive.feed(0.3, brake_percent=90.0, throttle_percent=0.0,
                   wheel_angular_speeds=(free * 0.3, free, free, free), tyre_radii=(radius,) * 4)
        drive.feed(0.3, throttle_percent=100.0,
                   wheel_angular_speeds=(free, free, free * 1.6, free * 1.6), tyre_radii=(radius,) * 4)
        self.assertEqual(kinds(fleet), ["lockup", "wheelspin"])

    def test_off_track_against_reference_line_with_corner(self):
        fleet = FleetMonitor(timeout_s=5)
        line = [(x * 10.0, 0.0) for x in range(100)]
        fleet.set_track_reference(line, [SimpleNamespace(n=3, x=500.0, z=0.0)])
        drive = Drive(fleet)
        drive.feed(1.0, position_x=480.0, position_z=5.0)
        drive.feed(0.3, position_x=490.0, position_z=30.0)    # Trop court pour compter.
        drive.feed(1.0, position_x=480.0, position_z=5.0)
        self.assertNotIn("off_track", kinds(fleet))
        drive.feed(1.0, position_x=495.0, position_z=35.0)
        events = [e for e in fleet.all_events() if e.kind == "off_track"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].corner, 3)
        self.assertIn("virage 3", events[0].text)

    def test_best_laps_and_team_best(self):
        log = SessionLog()
        lap = lambda n, ms: SimpleNamespace(lap=n, time_ms=ms)
        log.lap_completed(1, lap(1, 92_000))     # Premier tour : aucun événement.
        log.lap_completed(2, lap(1, 93_000))
        log.lap_completed(2, lap(2, 92_500))     # Record personnel.
        log.lap_completed(1, lap(2, 91_000))     # Record de l'équipe.
        log.lap_completed(1, lap(3, 91_500))
        self.assertEqual([(e.car, e.kind) for e in log.events], [(2, "best_lap"), (1, "team_best")])
        self.assertIn("1:31.000", log.events[-1].text)
        self.assertEqual(log.since(1), [log.events[-1]])
        self.assertEqual(format_ms(None), "—")


class TransmissionTests(unittest.TestCase):
    def test_angular_velocity_is_transmitted_and_absurd_values_dropped(self):
        from racecontrol.transport import telemetry_payload, LEGACY_FIELDS
        payload = telemetry_payload(sample(angular_velocity=(0.1, 3.0, 1e9)))
        self.assertEqual(payload["angular_velocity"], (0.1, 3.0, None))
        self.assertNotIn("angular_velocity", telemetry_payload(sample(angular_velocity=(None,) * 3)))
        self.assertNotIn("angular_velocity", LEGACY_FIELDS)


class CornerTests(unittest.TestCase):
    def test_entry_min_exit_and_braking_point_per_corner_and_car(self):
        fleet = FleetMonitor(timeout_s=5)
        fleet.set_track_reference((), [SimpleNamespace(n=1, x=0.0, z=0.0), SimpleNamespace(n=2, x=400.0, z=0.0)])
        for car, brake_at, low in ((1, -150.0, 80.0), (2, -110.0, 90.0)):
            drive = Drive(fleet, car)
            for lap in (2, 3):
                x = -300.0
                while x <= 120.0:
                    near = abs(x) <= 70
                    braking = brake_at <= x < -40
                    speed = low if abs(x) < 15 else (120.0 if near else 200.0)
                    drive.feed(0.1, current_lap=lap, position_x=x, speed_kmh=speed,
                               brake_percent=80.0 if braking else 0.0)
                    x += 5.0
        rows = dict(fleet.corner_table("min"))
        self.assertEqual(set(rows), {1})
        self.assertEqual(rows[1][1][0], 80.0)
        self.assertEqual(rows[1][2][0], 90.0)
        self.assertEqual(rows[1][1][2], 2)                       # Deux passages.
        brake = dict(fleet.corner_table("brake"))[1]
        self.assertAlmostEqual(brake[1][0], 150.0, delta=6)
        self.assertAlmostEqual(brake[2][0], 110.0, delta=6)
        entry = dict(fleet.corner_table("entry"))[1]
        self.assertEqual(entry[1][0], 120.0)
        exit_ = dict(fleet.corner_table("exit"))[1]
        self.assertEqual(exit_[2][0], 200.0)

    def test_reference_distance_and_nearest_corner(self):
        reference = TrackReference([(0, 0), (100, 0), (100, 100)], [SimpleNamespace(n=4, x=100.0, z=0.0)])
        self.assertAlmostEqual(reference.distance_to_line(50, 12), 12.0)
        self.assertAlmostEqual(reference.distance_to_line(112, 50), 12.0)
        self.assertEqual(reference.nearest_corner(90, 5)[0], 4)
        self.assertIsNone(reference.nearest_corner(0, 0))
        self.assertIsNone(TrackReference([(math.nan, 1)]).distance_to_line(0, 0))


if __name__ == "__main__":
    unittest.main()
