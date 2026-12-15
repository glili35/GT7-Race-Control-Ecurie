"""0.11 : toutes les données GT7 du paquet de base, jusqu'au mur des stands."""
from __future__ import annotations

import json
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from racecontrol.telemetry.decoder import flag
from racecontrol.transport import LEGACY_FIELDS, PilotLink, _validate_telemetry, telemetry_payload


def full_sample(**values):
    base = dict(speed_kmh=150.0, rpm=7000.0, current_gear=4, throttle_percent=80.0, brake_percent=0.0,
                fuel_level=50.0, fuel_capacity=100.0, current_lap=3, total_laps=10, best_lap_ms=90_000,
                last_lap_ms=91_000, race_position=2, race_position_total=8, position_x=1.0, position_y=2.0,
                position_z=3.0, flags=1 | (1 << 4) | (1 << 11), car_id=1234,
                tyre_temperatures=(70.0, 71.0, 72.0, 73.0), boost=1.8, oil_pressure=4.5,
                water_temperature=88.0, oil_temperature=105.0, suggested_gear=5,
                rpm_alert_min=7200, rpm_alert_max=8000, calculated_max_speed=290,
                time_of_day_ms=13 * 3600_000, body_height=0.08, clutch_pedal=0.0,
                clutch_engagement=1.0, gearbox_rpm=7000.0, transmission_top_speed=0.9,
                suspension_heights=(0.05, 0.05, 0.06, None), wheel_angular_speeds=(130.0,) * 4,
                tyre_radii=(0.33,) * 4, gear_ratios=(3.2, 2.3, 1.8, 1.4, 1.1, 0.9, None, None))
    base.update(values)
    return SimpleNamespace(**base)


class PayloadTests(unittest.TestCase):
    def test_full_payload_keeps_every_gt7_field(self):
        payload = telemetry_payload(full_sample())
        for name in ("water_temperature", "oil_temperature", "oil_pressure", "boost", "suggested_gear",
                     "rpm_alert_min", "calculated_max_speed", "time_of_day_ms", "suspension_heights",
                     "gear_ratios", "clutch_engagement"):
            self.assertIn(name, payload)
        json.dumps(payload, allow_nan=False)

    def test_legacy_payload_matches_version_0_10(self):
        payload = telemetry_payload(full_sample(), legacy=True)
        self.assertLessEqual(set(payload), LEGACY_FIELDS)
        self.assertNotIn("water_temperature", payload)

    def test_empty_optional_arrays_are_not_sent(self):
        payload = telemetry_payload(full_sample(suspension_heights=(None,) * 4))
        self.assertNotIn("suspension_heights", payload)

    def test_flags(self):
        flags = 1 | (1 << 4) | (1 << 5) | (1 << 10)
        self.assertTrue(flag(flags, "has_turbo"))
        self.assertTrue(flag(flags, "rev_limiter"))
        self.assertTrue(flag(flags, "asm_active"))
        self.assertFalse(flag(flags, "tcs_active"))
        self.assertIsNone(flag(None, "tcs_active"))


class _Response:
    def __init__(self, status):
        self.status = status

    def read(self, _):
        return b""


class _LegacyEngineer:
    """Poste ingénieur 0.10 : refuse tout champ inconnu, comme son validateur."""
    def __init__(self):
        self.bodies = []

    def request(self, method, url, body, headers):
        self.bodies.append(json.loads(body))

    def getresponse(self):
        telemetry = self.bodies[-1]["telemetry"]
        return _Response(204 if set(telemetry) <= LEGACY_FIELDS else 400)

    def close(self):
        pass


class LegacyFallbackTests(unittest.TestCase):
    def test_pilot_falls_back_to_base_data_for_an_older_engineer(self):
        statuses = []
        with patch("racecontrol.transport._parse_invitation",
                   return_value={"car": 2, "token": "t", "host": "127.0.0.1", "port": 1, "pin": "x"}):
            link = PilotLink("invitation", on_status=statuses.append)
        engineer = _LegacyEngineer()
        link._connect = lambda: engineer
        link.publish(full_sample())
        self.assertFalse(link._send(link._pending))
        self.assertIn("version antérieure", statuses[-1])
        link.publish(full_sample())
        self.assertTrue(link._send(link._pending))
        self.assertLessEqual(set(engineer.bodies[-1]["telemetry"]), LEGACY_FIELDS)

    def test_new_engineer_receives_everything(self):
        with patch("racecontrol.transport._parse_invitation",
                   return_value={"car": 1, "token": "t", "host": "127.0.0.1", "port": 1, "pin": "x"}):
            link = PilotLink("invitation")
        sent = []

        class Modern(_LegacyEngineer):
            def getresponse(self):
                _validate_telemetry(self.bodies[-1]["telemetry"])
                sent.append(self.bodies[-1]["telemetry"])
                return _Response(204)

        link._connect = Modern
        link.publish(full_sample())
        self.assertTrue(link._send(link._pending))
        self.assertEqual(sent[0]["water_temperature"], 88.0)
        self.assertEqual(sent[0]["gear_ratios"][:2], [3.2, 2.3])


if __name__ == "__main__":
    unittest.main()


class DecoderOffsetsTests(unittest.TestCase):
    def decode(self, data):
        from racecontrol.telemetry.decoder import decode_packet
        from racecontrol.telemetry.protocol import DecryptionResult, GT7PacketFormat
        result = DecryptionResult(plaintext=bytes(data), packet_format=GT7PacketFormat.A,
                                  nonce=bytes(8), constant=0xDEADBEAF)
        with patch("racecontrol.telemetry.decoder.decrypt_packet", return_value=result):
            return decode_packet(bytes(296))

    def plaintext(self):
        import sys, os
        sys.path.insert(0, os.path.dirname(__file__))
        from test_decoder import make_plaintext
        return bytearray(make_plaintext())

    def test_additional_fields_offsets(self):
        data = self.plaintext()
        struct.pack_into("<fff", data, 0x1C, 0.1, 0.2, 0.3)
        struct.pack_into("<f", data, 0x38, 0.07)
        struct.pack_into("<i", data, 0x70, 4242)
        struct.pack_into("<i", data, 0x80, 45_000_000)
        struct.pack_into("<hhh", data, 0x88, 7000, 7800, 287)
        struct.pack_into("<ffff", data, 0xC4, 0.05, 0.06, 0.07, 0.08)
        struct.pack_into("<fff", data, 0xF4, 0.25, 0.75, 6500.0)
        struct.pack_into("<f", data, 0x100, 0.8)
        struct.pack_into("<8f", data, 0x104, 3.5, 2.5, 1.9, 1.5, 1.2, 1.0, 0.0, 0.0)
        t = self.decode(data)
        self.assertAlmostEqual(t.rotation[2], 0.3, places=5)
        self.assertAlmostEqual(t.body_height, 0.07, places=5)
        self.assertEqual((t.packet_id, t.time_of_day_ms), (4242, 45_000_000))
        self.assertEqual((t.rpm_alert_min, t.rpm_alert_max, t.calculated_max_speed), (7000, 7800, 287))
        self.assertAlmostEqual(t.suspension_heights[3], 0.08, places=5)
        self.assertAlmostEqual(t.clutch_engagement, 0.75)
        self.assertEqual(t.gearbox_rpm, 6500.0)
        self.assertAlmostEqual(t.gear_ratios[0], 3.5)
        self.assertEqual(t.car_id, 12345)

    def test_invalid_additional_value_does_not_reject_the_packet(self):
        data = self.plaintext()
        struct.pack_into("<f", data, 0xC4, float("nan"))
        struct.pack_into("<f", data, 0xF8, float("inf"))
        t = self.decode(data)
        self.assertIsNone(t.suspension_heights[0])
        self.assertIsNone(t.clutch_engagement)
        self.assertEqual(t.rpm, 8000.0)
        telemetry_payload(t)  # Toujours transmissible.
