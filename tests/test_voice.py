"""Ingénieur vocal : annonces sans répétition, sans synthèse réelle."""
from __future__ import annotations

from dataclasses import replace
import unittest
from unittest.mock import patch

from racecontrol.fleet import CarSnapshot
from racecontrol.laps import LapRecord
from racecontrol.voice import MODES, RaceEngineerVoice, SpeechOutput, spoken_lap, spoken_minutes

NAMES = ["Alice", "Bruno", "Chloé", "David"]


def car(number=1, **values):
    base = dict(number=number, connected=True, age_s=0.1, speed_kmh=150.0, fuel_l=50.0, lap=5,
                position_x=0.0, position_z=0.0, alerts=(), fuel_percent=50.0, has_data=True,
                activity_state="driving", remaining_laps=10.0)
    base.update(values)
    return CarSnapshot(**base)


def laps(*times):
    return tuple(LapRecord(lap=i, time_ms=t, crossed_at=float(i)) for i, t in enumerate(times, 1))


class SpokenTextTests(unittest.TestCase):
    def test_lap_and_minutes(self):
        self.assertEqual(spoken_lap(112_345), "1 minute 52 secondes 3")
        self.assertEqual(spoken_lap(130_000), "2 minutes 10 secondes")
        self.assertEqual(spoken_lap(59_960), "1 minute")
        self.assertEqual(spoken_lap(61_200), "1 minute 1 secondes 2")
        self.assertEqual(spoken_lap(None), "")
        self.assertEqual(spoken_minutes(600), "10 minutes restantes")
        self.assertEqual(spoken_minutes(60), "dernière minute")


class VoiceRulesTests(unittest.TestCase):
    def setUp(self):
        self.said = []
        self.voice = RaceEngineerVoice(say=self.said.append, mode=MODES[2])

    def observe(self, *cars, remaining=None):
        return self.voice.observe(cars, NAMES, remaining_s=remaining)

    def test_disabled_says_nothing(self):
        self.voice.set_mode(MODES[0])
        self.observe(car(fuel_percent=5.0))
        self.assertEqual(self.said, [])

    def test_first_observation_is_silent_then_fuel_thresholds_once(self):
        self.assertEqual(self.observe(car(fuel_percent=25.0)), [])
        self.assertEqual(self.observe(car(fuel_percent=19.0)), ["Alice, carburant bas, 19 pour cent."])
        self.assertEqual(self.observe(car(fuel_percent=18.0)), [])
        self.assertEqual(self.observe(car(fuel_percent=9.0)), ["Alice, carburant critique, 9 pour cent."])
        self.assertEqual(self.observe(car(fuel_percent=8.0)), [])
        self.assertIn("Alice, ravitaillement détecté.", self.observe(car(fuel_percent=95.0)))
        self.assertEqual(self.observe(car(fuel_percent=19.5)), ["Alice, carburant bas, 20 pour cent."])

    def test_stop_plan_and_box_call(self):
        self.observe(car())
        short = car(alerts=("CARBURANT ESTIMÉ INSUFFISANT",), last_lap_before_stop=8, lap=6)
        self.assertEqual(self.observe(short),
                         ["Alice, il faudra ravitailler, au plus tard à la fin du tour 8."])
        self.assertEqual(self.observe(short), [])
        self.assertEqual(self.observe(replace(short, lap=8)), ["Alice, rentre au stand à la fin de ce tour."])
        self.assertEqual(self.observe(replace(short, lap=8)), [])

    def test_engineer_mode_announces_only_personal_bests(self):
        self.observe(car(lap_history=laps(91_000)))
        self.assertEqual(self.observe(car(lap_history=laps(91_000, 92_000))), [])
        self.assertEqual(self.observe(car(lap_history=laps(91_000, 92_000, 90_400))),
                         ["Alice, meilleur tour, 1 minute 30 secondes 4."])

    def test_pilot_mode_reads_each_lap_with_fuel(self):
        self.voice.set_mode(MODES[1])
        self.observe(car(lap_history=laps(91_000)))
        self.assertEqual(self.observe(car(lap_history=laps(91_000, 92_000), remaining_laps=7.6)),
                         ["1 minute 32 secondes. Carburant pour 8 tours."])
        self.assertEqual(self.observe(car(lap_history=laps(91_000, 92_000, 90_000))),
                         ["Meilleur tour ! 1 minute 30 secondes. Carburant pour 10 tours."])

    def test_signal_lost_once(self):
        self.observe(car(number=3))
        self.assertEqual(self.observe(car(number=3, connected=False)), ["Chloé, signal perdu."])
        self.assertEqual(self.observe(car(number=3, connected=False)), [])

    def test_clock_calls_skip_thresholds_already_passed(self):
        self.assertEqual(self.observe(car(), remaining=1200), [])  # 30 min déjà dépassées.
        self.assertEqual(self.observe(car(), remaining=899), ["15 minutes restantes."])
        self.assertEqual(self.observe(car(), remaining=898), [])
        self.assertEqual(self.observe(car(), remaining=59), ["Dernière minute."])

    def test_new_session_resets_lap_memory(self):
        self.observe(car(lap_history=laps(91_000, 90_000)))
        self.observe(car(lap_history=()))
        self.assertEqual(self.observe(car(lap_history=laps(95_000))), [])


class SpeechOutputTests(unittest.TestCase):
    def test_non_windows_only_logs(self):
        logs = []
        with patch("racecontrol.voice.os.name", "posix"):
            speech = SpeechOutput(log=logs.append)
        self.assertFalse(speech.say("Bonjour"))
        self.assertEqual(logs, ["Ingénieur vocal : Bonjour"])

    def test_windows_uses_one_hidden_powershell_process(self):
        with patch("racecontrol.voice.os.name", "nt"):
            speech = SpeechOutput()
        with patch("racecontrol.voice.subprocess.Popen") as popen:
            popen.return_value.poll.return_value = None
            self.assertTrue(speech.say("Box, box"))
            self.assertTrue(speech.say("Meilleur tour"))
        popen.assert_called_once()
        self.assertEqual(popen.call_args.args[0][0], "powershell.exe")
        writes = [c.args[0] for c in popen.return_value.stdin.write.call_args_list]
        self.assertEqual(writes, ["Box, box\n".encode(), "Meilleur tour\n".encode()])
        speech.close()
        popen.return_value.terminate.assert_called_once()

    def test_missing_powershell_disables_voice(self):
        with patch("racecontrol.voice.os.name", "nt"):
            speech = SpeechOutput(log=lambda _: None)
        with patch("racecontrol.voice.subprocess.Popen", side_effect=OSError("absent")):
            self.assertFalse(speech.say("test"))
        self.assertFalse(speech.available)


if __name__ == "__main__":
    unittest.main()
