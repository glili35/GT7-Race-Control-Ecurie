"""Données fictives pour découvrir l'interface, sans ouvrir de socket."""
from __future__ import annotations

import math
from types import SimpleNamespace


def circuit_points():
    return [(600 * math.cos(i * math.tau / 240),
             350 * math.sin(i * math.tau / 240), "L") for i in range(240)]


def sector_layout():
    """Trois secteurs fictifs, ligne d'arrivée à l'angle 0 du circuit de démonstration."""
    from .sectors import SectorLayout
    points = tuple((600 * math.cos(a * math.tau), 350 * math.sin(a * math.tau)) for a in (0.31, 0.64))
    return SectorLayout(points, (600.0, 0.0), "démonstration")


def _lap_ms(number: int, lap: int) -> int:
    """Temps fictif variable d'un tour à l'autre, pour l'historique de démonstration."""
    return int((18 + number) * 1000 + 260 * math.sin(lap * 1.7 + number) + 90 * math.cos(lap * 3.1))


def sample(number: int, elapsed: float) -> SimpleNamespace:
    """Tour accéléré de 18 s, explicitement réservé à la démonstration."""
    lap_duration = 18 + number
    progress = elapsed / lap_duration + (number - 1) * .12
    angle = progress * math.tau
    return SimpleNamespace(
        speed_kmh=145 + 65 * math.sin(angle * 2), rpm=6800 + 1800 * math.sin(angle * 2),
        current_gear=3 + int(2 * (1 + math.sin(angle * 2)) / 2),
        throttle_percent=max(0, 90 * math.sin(angle * 2 + 1)),
        brake_percent=max(0, -65 * math.sin(angle * 2 + 1)),
        fuel_level=max(3, 88 - progress * (3.7 + number * .2)), fuel_capacity=100,
        tyre_temperatures=tuple(65 + 12 * math.sin(angle + n * .3) for n in range(4)),
        current_lap=int(progress) + 1, total_laps=20,
        last_lap_ms=_lap_ms(number, int(progress) - 1) if progress >= 1 else 0xFFFFFFFF,
        best_lap_ms=min((_lap_ms(number, lap) for lap in range(int(progress))), default=0xFFFFFFFF),
        race_position=number, position_x=600 * math.cos(angle),
        position_z=350 * math.sin(angle), flags=1 | (1 << 3) | (1 << 4) | ((1 << 11) if math.sin(angle * 2 + 1) > .85 else 0), on_track=True, paused=False,
        loading=False, car_id=1000 + number,
        boost=1.0 + max(0.0, 1.1 * math.sin(angle * 2 + 1)), oil_pressure=4.2 + .4 * math.sin(angle),
        water_temperature=84 + number, oil_temperature=104 + number, suggested_gear=4,
        rpm_alert_min=7600, rpm_alert_max=8400, calculated_max_speed=268 + 4 * number,
        time_of_day_ms=int(14 * 3600_000 + elapsed * 1000), body_height=0.072,
        clutch_pedal=0.0, clutch_engagement=1.0, gearbox_rpm=6800 + 1800 * math.sin(angle * 2),
        suspension_heights=tuple(.055 + .006 * math.sin(angle * 2 + n) for n in range(4)),
        wheel_angular_speeds=tuple((145 + 65 * math.sin(angle * 2)) / 3.6 / .33 * (1 + .01 * n) for n in range(4)),
        tyre_radii=(.33,) * 4, gear_ratios=(3.1, 2.3, 1.8, 1.45, 1.2, 1.0, 0.0, 0.0),
        transmission_top_speed=0.84, packet_id=int(elapsed * 60),
    )
