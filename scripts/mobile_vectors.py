"""Vecteurs de test partagés entre le poste PC (Python) et l'appli mobile (Kotlin).

Usage : python scripts/mobile_vectors.py [sortie.json]
Par défaut : mobile/core/src/test/resources/vectors.json

Les paquets PS5 sont fabriqués et chiffrés ici comme le fait GT7 ; les sorties
attendues viennent du code réel du poste PC. Les secrets générés sont fictifs.
"""
from __future__ import annotations

import base64
import json
import math
from pathlib import Path
import random
import struct
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from Crypto.Cipher import Salsa20  # noqa: E402

from racecontrol.telemetry.decoder import decode_packet  # noqa: E402
from racecontrol.telemetry.protocol import GT7_KEY, GT7_MAGIC_BYTES, FORMAT_CONSTANTS  # noqa: E402
from racecontrol.transport import telemetry_payload, _parse_invitation  # noqa: E402
from racecontrol import relay_protocol  # noqa: E402

SIZES = {'A': 296, 'B': 316, '~': 344, 'C': 368}


def sample_values(rng: random.Random, lap: int = 3) -> dict:
    """Valeurs plausibles d'une voiture en piste."""
    speed = rng.uniform(20, 80)
    return {
        'position': (rng.uniform(-900, 900), rng.uniform(-5, 40), rng.uniform(-900, 900)),
        'velocity': (rng.uniform(-60, 60), rng.uniform(-1, 1), rng.uniform(-60, 60)),
        'rotation': (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)),
        'angular_velocity': (rng.uniform(-1, 1), rng.uniform(-2, 2), rng.uniform(-1, 1)),
        'body_height': rng.uniform(0.05, 0.12),
        'rpm': rng.uniform(3000, 8500),
        'fuel_level': rng.uniform(10, 100), 'fuel_capacity': 100.0,
        'speed_ms': speed, 'boost': rng.uniform(0, 1.5),
        'oil_pressure': rng.uniform(3, 6), 'water_temperature': rng.uniform(80, 95),
        'oil_temperature': rng.uniform(90, 110),
        'tyre_temperatures': tuple(rng.uniform(60, 95) for _ in range(4)),
        'packet_id': rng.randrange(1, 2**31), 'current_lap': lap, 'total_laps': 12,
        'best_lap_ms': rng.randrange(85_000, 95_000), 'last_lap_ms': rng.randrange(85_000, 99_000),
        'time_of_day_ms': rng.randrange(0, 86_400_000), 'race_position': 2, 'race_position_total': 4,
        'rpm_alert_min': 7200, 'rpm_alert_max': 8400, 'calculated_max_speed': 287,
        'flags': 0b11 | (rng.randrange(0, 2) << 4), 'gear': (rng.randrange(1, 7) | (rng.randrange(1, 7) << 4)),
        'throttle_raw': rng.randrange(0, 256), 'brake_raw': rng.randrange(0, 256),
        'wheel_angular_speeds': tuple(-speed / 0.33 + rng.uniform(-1, 1) for _ in range(4)),
        'tyre_radii': (0.33, 0.33, 0.34, 0.34),
        'suspension_heights': tuple(rng.uniform(0.02, 0.08) for _ in range(4)),
        'clutch_pedal': 0.0, 'clutch_engagement': 1.0, 'gearbox_rpm': rng.uniform(3000, 8500),
        'transmission_top_speed': rng.uniform(2, 4),
        'gear_ratios': tuple(rng.uniform(0.7, 3.5) for _ in range(8)),
        'car_id': rng.randrange(1000, 4000),
    }


def build_plaintext(v: dict, size: int = 368) -> bytearray:
    p = bytearray(size)
    p[:4] = GT7_MAGIC_BYTES

    def f(offset, value):
        struct.pack_into('<f', p, offset, value)

    def fs(offset, values):
        for i, value in enumerate(values):
            f(offset + 4 * i, value)

    fs(0x04, v['position']); fs(0x10, v['velocity']); fs(0x1C, v['rotation'])
    fs(0x2C, v['angular_velocity']); f(0x38, v['body_height']); f(0x3C, v['rpm'])
    f(0x44, v['fuel_level']); f(0x48, v['fuel_capacity']); f(0x4C, v['speed_ms'])
    f(0x50, v['boost']); f(0x54, v['oil_pressure']); f(0x58, v['water_temperature'])
    f(0x5C, v['oil_temperature']); fs(0x60, v['tyre_temperatures'])
    struct.pack_into('<i', p, 0x70, v['packet_id'])
    struct.pack_into('<hh', p, 0x74, v['current_lap'], v['total_laps'])
    struct.pack_into('<II', p, 0x78, v['best_lap_ms'], v['last_lap_ms'])
    struct.pack_into('<i', p, 0x80, v['time_of_day_ms'])
    struct.pack_into('<hhhhhH', p, 0x84, v['race_position'], v['race_position_total'],
                     v['rpm_alert_min'], v['rpm_alert_max'], v['calculated_max_speed'], v['flags'])
    struct.pack_into('<BBB', p, 0x90, v['gear'], v['throttle_raw'], v['brake_raw'])
    fs(0xA4, v['wheel_angular_speeds']); fs(0xB4, v['tyre_radii']); fs(0xC4, v['suspension_heights'])
    f(0xF4, v['clutch_pedal']); f(0xF8, v['clutch_engagement']); f(0xFC, v['gearbox_rpm'])
    f(0x100, v['transmission_top_speed']); fs(0x104, v['gear_ratios'])
    struct.pack_into('<I', p, 0x124, v['car_id'])
    return p


def encrypt(plaintext: bytes, iv1: int) -> bytes:
    """Chiffrement Salsa20 de GT7 ; l'IV reste en clair à l'offset 0x40."""
    fmt = {size: name for name, size in SIZES.items()}[len(plaintext)]
    iv2 = iv1 ^ FORMAT_CONSTANTS[fmt]
    cipher = Salsa20.new(key=GT7_KEY, nonce=struct.pack('<II', iv2, iv1))
    data = bytearray(cipher.encrypt(bytes(plaintext)))
    struct.pack_into('<I', data, 0x40, iv1)
    return bytes(data)


def packet(values: dict, iv1: int, size: int = 368) -> bytes:
    return encrypt(build_plaintext(values, size), iv1)


def _jsonable(payload):
    if payload is None:
        return None
    return {k: list(v) if isinstance(v, tuple) else v for k, v in payload.items()}


def _expected(datagram: bytes) -> dict:
    try:
        t = decode_packet(datagram)
    except Exception:
        return {'hex': datagram.hex(), 'ok': False}
    return {'hex': datagram.hex(), 'ok': True,
            'payload': _jsonable(telemetry_payload(t)), 'legacy': _jsonable(telemetry_payload(t, legacy=True)),
            'speed_kmh': t.speed_kmh, 'throttle_percent': t.throttle_percent, 'brake_percent': t.brake_percent,
            'on_track': t.on_track, 'paused': t.paused, 'loading': t.loading}


def vectors() -> dict:
    rng = random.Random(7)
    packets = []
    for index, (fmt, size) in enumerate(SIZES.items()):
        packets.append(_expected(packet(sample_values(rng, index + 1), rng.randrange(2**32), size)))
    for _ in range(4):
        packets.append(_expected(packet(sample_values(rng), rng.randrange(2**32))))
    # Mesures complémentaires inconnues ou aberrantes : nulles, l'envoi continue.
    odd = sample_values(rng)
    odd.update(body_height=math.nan, angular_velocity=(500.0, 0.5, math.inf), gear_ratios=(math.nan,) * 8)
    packets.append(_expected(packet(odd, 0xCAFEBABE)))
    # Paquets refusés : régime aberrant, mauvais marqueur, mauvaise taille.
    bad = sample_values(rng)
    bad['rpm'] = 40_000.0
    packets.append(_expected(packet(bad, 1)))
    plain = build_plaintext(sample_values(rng))
    plain[:4] = b'XXXX'
    packets.append(_expected(encrypt(bytes(plain), 99)))
    packets.append(_expected(packet(sample_values(rng), 5)[:300]))

    # Invitations fictives.
    token = base64.urlsafe_b64encode(bytes(range(32))).decode().rstrip('=')
    direct = {'v': 1, 'host': '192.168.1.20', 'port': 47800, 'car': 3, 'token': token, 'fingerprint': 'ab' * 32}
    direct_text = 'gt7rc://' + base64.urlsafe_b64encode(json.dumps(direct, separators=(',', ':')).encode()).decode().rstrip('=')
    _parse_invitation(direct_text)
    key = base64.urlsafe_b64encode(bytes(range(100, 132))).decode().rstrip('=')
    room = '0123456789abcdef0123456789abcdef'
    relay_text = relay_protocol.make_invitation('wss://relais.example.net/relay/v1', room, 2, token, key)
    invalid = [
        'gt7rc://' + base64.urlsafe_b64encode(json.dumps({**direct, 'port': 0}).encode()).decode(),
        'gt7rc://' + base64.urlsafe_b64encode(json.dumps({**direct, 'extra': 1}).encode()).decode(),
        # ws:// n'est accepté que vers la machine locale.
        'gt7relay://' + base64.urlsafe_b64encode(json.dumps(
            {'v': 1, 'url': 'ws://relais.example.net/relay/v1', 'room': room, 'car': 2, 'token': token, 'key': key},
            separators=(',', ':')).encode()).decode().rstrip('='),
        'http://example.net', '',
    ]

    # Trames de relais chiffrées par le code Python.
    session = 'fedcba9876543210fedcba9876543210'
    challenge = '00112233445566778899aabbccddeeff'
    payload = packets[4]['payload']
    sample = relay_protocol.encrypt_sample(room, 2, key, session, 7, challenge, dict(payload), 12.5)
    simple = {'speed_kmh': 100.5, 'rpm': 6000.25, 'current_gear': 3, 'throttle_percent': 50.0,
              'brake_percent': 0.0, 'fuel_level': 40.0, 'fuel_capacity': 100.0, 'current_lap': 2,
              'total_laps': 10, 'best_lap_ms': 90000, 'last_lap_ms': 91000, 'race_position': 1,
              'race_position_total': 4, 'position_x': 1.5, 'position_y': 2.0, 'position_z': -3.25,
              'flags': 3, 'car_id': 1234, 'tyre_temperatures': [70.0, 71.5, 72.0, 73.25]}
    simple_frame = relay_protocol.encrypt_sample(room, 2, key, session, 8, challenge, dict(simple), 3.5)
    notes = [{'id': 4, 'text': 'BOX ce tour'}, {'id': 5, 'text': 'Pousse  \n fort'}]
    note = relay_protocol.encrypt_note(room, 2, key, session, 9, '0123456789abcdef', notes)
    return {
        'packets': packets,
        'invitations': {'direct': direct_text, 'direct_fields': direct, 'relay': relay_text,
                        'relay_fields': {'url': 'wss://relais.example.net/relay/v1', 'room': room, 'car': 2,
                                         'token': token, 'key': key},
                        'invalid': invalid},
        'relay': {'sample': sample, 'sample_telemetry': payload, 'sample_age_ms': 12.5,
                  'simple_frame': simple_frame, 'simple_telemetry': simple, 'simple_age_ms': 3.5,
                  'session': session, 'challenge': challenge,
                  'note': note, 'note_epoch': '0123456789abcdef', 'notes': notes},
    }


def main():
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'mobile/core/src/test/resources/vectors.json'
    target.write_text(json.dumps(vectors(), indent=1, sort_keys=True, allow_nan=False) + '\n', encoding='utf-8')
    print(target)


if __name__ == '__main__':
    main()
