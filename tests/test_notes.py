"""Messages ingénieur → pilote : logique pure, connexion directe HTTPS et relais chiffré."""
from __future__ import annotations

from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest

from racecontrol.fleet import FleetMonitor
from racecontrol.notes import (
    MAX_NOTES_PER_DELIVERY, MAX_TEXT, NOTE_TTL_S, NoteBoard, NoteInbox, clean_text,
)
from racecontrol.relay_protocol import (
    RelayProtocolError, decrypt_note, encrypt_note, new_secret, parse_invitation,
    validate_ack_frame, validate_note_frame,
)
from racecontrol.relay_client import RelayEngineerSession, RelayPilotLink
from racecontrol.relay_server import RelayServer
from racecontrol.transport import EngineerHub, PilotLink, _notes_header


def wait_for(predicate, timeout=6):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError('Message non remis dans le délai prévu')


def sample(speed=100.):
    return SimpleNamespace(speed_kmh=speed, fuel_level=50., fuel_capacity=100., current_lap=2,
                           position_x=1., position_z=2.)


class NoteLogicTests(unittest.TestCase):
    def test_clean_text_is_one_short_line(self):
        self.assertEqual(clean_text('  box\n\tce   tour \x07'), 'box ce tour')
        self.assertEqual(len(clean_text('x' * 500)), MAX_TEXT)
        for bad in ('', '   ', '\n', None, 12):
            with self.assertRaises(ValueError):
                clean_text(bad)

    def test_board_resends_until_acknowledged_and_expires(self):
        now = [0.]
        board = NoteBoard(clock=lambda: now[0])
        first = board.send(2, 'POUSSE')
        second = board.send(2, 'BOX CE TOUR')
        self.assertEqual([n.text for n in board.pending(2)], ['POUSSE', 'BOX CE TOUR'])
        self.assertEqual(board.pending(1), [])
        board.acknowledge(2, 'f' * 16, second.id)          # Mauvaise époque : ignoré.
        self.assertEqual(len(board.pending(2)), 2)
        board.acknowledge(2, board.epoch, first.id)
        self.assertEqual([n.text for n in board.pending(2)], ['BOX CE TOUR'])
        self.assertIsNotNone(first.delivered)
        now[0] = NOTE_TTL_S + 1
        self.assertEqual(board.pending(2), [])
        self.assertTrue(board.expired(second))
        self.assertIs(board.latest(2), second)
        with self.assertRaises(ValueError):
            board.send(5, 'x')

    def test_board_limits_one_delivery(self):
        board = NoteBoard()
        for index in range(10):
            board.send(1, f'message {index}')
        pending = board.pending(1)
        self.assertEqual(len(pending), MAX_NOTES_PER_DELIVERY)
        self.assertEqual(pending[-1].text, 'message 9')

    def test_inbox_delivers_each_message_once_and_resets_on_new_epoch(self):
        received = []
        inbox = NoteInbox(lambda text, when: received.append(text))
        self.assertEqual(inbox.header(), '0' * 16 + ':0')
        epoch = 'a' * 16
        self.assertEqual(inbox.receive(epoch, [{'id': 2, 'text': 'B'}, {'id': 1, 'text': 'A'}]), 2)
        self.assertEqual(inbox.receive(epoch, [{'id': 2, 'text': 'B'}]), 2)
        self.assertEqual(received, ['A', 'B'])
        self.assertEqual(inbox.header(), epoch + ':2')
        inbox.receive('b' * 16, [{'id': 1, 'text': 'C'}])
        self.assertEqual(received, ['A', 'B', 'C'])

    def test_inbox_rejects_malformed_delivery_without_partial_effect(self):
        received = []
        inbox = NoteInbox(lambda text, when: received.append(text))
        for epoch, notes in (('xyz', []), ('a' * 16, {}), ('a' * 16, [{'id': 1}]),
                             ('a' * 16, [{'id': 1, 'text': 'ok'}, {'id': '2', 'text': 'x'}]),
                             ('a' * 16, [{'id': 1, 'text': 'ok', 'extra': 1}]),
                             ('a' * 16, [{'id': 0, 'text': 'x'}]),
                             ('a' * 16, [{'id': n, 'text': 'x'} for n in range(1, 7)])):
            with self.assertRaises(ValueError):
                inbox.receive(epoch, notes)
        self.assertEqual(received, [])
        self.assertEqual(inbox.header(), '0' * 16 + ':0')

    def test_notes_header_parser(self):
        self.assertEqual(_notes_header('0123456789abcdef:12'), ('0123456789abcdef', 12))
        for bad in (None, '', 'ABCDEF0123456789:1', '0123456789abcdef:-1', '0123456789abcdef', 'x' * 200):
            self.assertIsNone(_notes_header(bad))


class RelayNoteCryptoTests(unittest.TestCase):
    def test_note_round_trip_and_tamper(self):
        key, room = new_secret(), 'b' * 32
        frame = encrypt_note(room, 3, key, 'a' * 32, 1, 'c' * 16, [{'id': 1, 'text': 'POUSSE'}])
        validate_note_frame(frame, with_car=False)
        self.assertNotIn('POUSSE', str(frame))
        self.assertEqual(decrypt_note(room, 3, key, frame), ('c' * 16, [{'id': 1, 'text': 'POUSSE'}]))
        with self.assertRaises(RelayProtocolError):
            decrypt_note(room, 2, key, frame)               # Autre voiture.
        with self.assertRaises(RelayProtocolError):
            decrypt_note(room, 3, key, {**frame, 'sequence': 2})

    def test_ack_frame_validation(self):
        validate_ack_frame({'v': 1, 'op': 'ack', 'epoch': 'c' * 16, 'id': 4}, with_car=False)
        validate_ack_frame({'v': 1, 'op': 'ack', 'epoch': 'c' * 16, 'id': 4, 'car': 2}, with_car=True)
        for bad in ({'v': 1, 'op': 'ack', 'epoch': 'C' * 16, 'id': 4},
                    {'v': 1, 'op': 'ack', 'epoch': 'c' * 16, 'id': '4'},
                    {'v': 1, 'op': 'ack', 'epoch': 'c' * 16, 'id': 4, 'x': 1}):
            with self.assertRaises(RelayProtocolError):
                validate_ack_frame(bad, with_car=False)


class DirectNoteTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.hub = EngineerHub(lambda number, telemetry: None, Path(self.directory.name),
                               host='127.0.0.1', port=0)
        self.hub.start()
        self.links = []

    def tearDown(self):
        for link in self.links:
            link.stop()
        self.hub.stop()
        self.directory.cleanup()

    def link(self, car, received):
        link = PilotLink(self.hub.invitation(car, '127.0.0.1'),
                         on_note=lambda text, when: received.append(text))
        self.links.append(link)
        link.start()
        return link

    def drive(self, links, predicate, timeout=6):
        deadline, speed = time.monotonic() + timeout, 50.
        while time.monotonic() < deadline:
            speed += 1
            for link in links:
                link.publish(sample(speed))
            if predicate():
                return
            time.sleep(0.03)
        raise AssertionError('Message non remis en connexion directe')

    def test_note_reaches_only_its_car_once_and_is_acknowledged(self):
        one, two = [], []
        links = [self.link(1, one), self.link(2, two)]
        note = self.hub.send_note(1, 'BOX CE TOUR')
        self.drive(links, lambda: note.delivered is not None)
        self.assertEqual(one, ['BOX CE TOUR'])
        self.assertEqual(two, [])
        with self.assertRaises(AssertionError):           # Renvois éventuels : aucun doublon.
            self.drive(links, lambda: False, timeout=0.5)
        self.assertEqual(one, ['BOX CE TOUR'])
        everyone = [self.hub.send_note(car, 'POUSSE') for car in (1, 2)]
        self.drive(links, lambda: all(n.delivered is not None for n in everyone))
        self.assertEqual(one, ['BOX CE TOUR', 'POUSSE'])
        self.assertEqual(two, ['POUSSE'])


class RelayNoteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        bootstrap = new_secret()
        self.server = RelayServer(self.root / 'server', bootstrap, host='127.0.0.1', port=0)
        self.server.start()
        self.engineer = RelayEngineerSession(f'ws://127.0.0.1:{self.server.port}/relay/v1', bootstrap,
                                             self.root / 'engineer', FleetMonitor())
        self.pilots = []
        self.engineer.start()
        self.assertTrue(self.engineer.wait_ready())

    def tearDown(self):
        for pilot in self.pilots:
            pilot.stop()
        self.engineer.stop()
        self.server.stop()
        self.temp.cleanup()

    def pilot(self, car, received):
        connected = threading.Event()
        pilot = RelayPilotLink(self.engineer.invitation(car),
                               on_status=lambda text: text.startswith('Relais connecté') and connected.set(),
                               on_note=lambda text, when: received.append(text))
        self.pilots.append(pilot)
        pilot.start()
        self.assertTrue(connected.wait(timeout=5))
        return pilot

    def test_encrypted_note_reaches_its_pilot_and_is_acknowledged(self):
        one, three = [], []
        self.pilot(1, one)
        self.pilot(3, three)
        note = self.engineer.send_note(3, 'ATTENTION TRAFIC')
        wait_for(lambda: note.delivered is not None)
        self.assertEqual(three, ['ATTENTION TRAFIC'])
        self.assertEqual(one, [])
        time.sleep(2)                                      # Plus d'une période de renvoi.
        self.assertEqual(three, ['ATTENTION TRAFIC'])
        key = parse_invitation(self.engineer.invitation(3)).key
        server_files = b''.join(p.read_bytes() for p in (self.root / 'server').rglob('*') if p.is_file())
        self.assertNotIn(key.encode(), server_files)

    def test_note_sent_before_pilot_connects_is_delivered_later(self):
        received = []
        note = self.engineer.send_note(2, 'POUSSE')
        time.sleep(0.3)
        self.pilot(2, received)
        wait_for(lambda: note.delivered is not None)
        self.assertEqual(received, ['POUSSE'])


if __name__ == '__main__':
    unittest.main()
