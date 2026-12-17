"""Contrôle d'interopérabilité : client pilote mobile (Kotlin) ↔ poste ingénieur (Python).

Une fausse PS5 locale envoie des paquets GT7 chiffrés au client Kotlin, qui
les transmet au vrai poste ingénieur, en direct (HTTPS épinglé) puis via le
vrai relais WebSocket. On vérifie les mesures reçues, le test de liaison et
la remise des messages de l'ingénieur avec accusé de réception.

Usage : python scripts/check_mobile_interop.py [chemin du client]
Le client se construit avec : (cd mobile && gradle :core:installDist)
Tout reste sur 127.0.0.1 ; les secrets sont éphémères.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import random
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

from mobile_vectors import packet, sample_values  # noqa: E402
from racecontrol.relay_client import RelayEngineerSession  # noqa: E402
from racecontrol.relay_server import RelayServer  # noqa: E402
from racecontrol.transport import EngineerHub  # noqa: E402

DEFAULT_CLI = ROOT / 'mobile/core/build/install/core/bin/' / ('core.bat' if os.name == 'nt' else 'core')
RUN_SECONDS = 6
NOTE_TEXT = 'BOX ce tour'


class FakePs5:
    """Répond au heartbeat « A » par un flux de paquets GT7 chiffrés (20 Hz)."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(('127.0.0.1', 0))
        self.sock.settimeout(0.05)
        self.port = self.sock.getsockname()[1]
        self.car_id = 2468
        self.heartbeats = 0
        self.sent = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        rng = random.Random(11)
        target, next_send = None, 0.
        while not self._stop.is_set():
            try:
                data, source = self.sock.recvfrom(64)
                if data == b'A':
                    self.heartbeats += 1
                    target = source
            except socket.timeout:
                pass
            if target is not None and time.monotonic() >= next_send:
                next_send = time.monotonic() + 0.05
                values = sample_values(rng)
                values['car_id'] = self.car_id
                values['flags'] = 1
                self.sock.sendto(packet(values, rng.randrange(2**32)), target)
                self.sent += 1

    def close(self):
        self._stop.set()
        self._thread.join(1)
        self.sock.close()


def free_udp_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def write_secret(directory: Path, text: str) -> Path:
    path = directory / 'invitation.txt'
    path.write_text(text, encoding='utf-8')
    os.chmod(path, 0o600)
    return path


def cli(command, *args, timeout=60):
    return subprocess.run([str(command), *map(str, args)], capture_output=True, text=True, timeout=timeout)


def run_pilot(command, invitation_file, on_link, send_note):
    """Lance le client ; envoie un message dès que la télémétrie arrive."""
    ps5 = FakePs5()
    args = [command, 'run', invitation_file, '127.0.0.1', free_udp_port(), ps5.port, RUN_SECONDS]
    process = subprocess.Popen([str(a) for a in args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    events = []
    note_sent = False
    try:
        for line in process.stdout:
            line = line.strip()
            if not line.startswith('{'):
                continue
            event = json.loads(line)
            events.append(event)
            if event.get('event') == 'link':
                on_link(event['status'])
            if not note_sent and event.get('event') == 'link' and 'transmise' in event['status']:
                send_note()
                note_sent = True
        process.wait(timeout=20)
    finally:
        if process.poll() is None:
            process.kill()
        ps5.close()
    errors = process.stderr.read()
    return events, ps5, process.returncode, errors


def expect(condition, message, detail=''):
    if not condition:
        if detail:
            print(detail[-2000:], file=sys.stderr)
        raise SystemExit('ÉCHEC : ' + message)
    print('  ok  ' + message)


def check_direct(command, workspace: Path):
    print('Liaison directe (HTTPS épinglé)')
    received = []
    hub = EngineerHub(lambda car, t: received.append((car, t)), workspace / 'hub', host='127.0.0.1', port=0)
    hub.start()
    try:
        invitation = write_secret(workspace, hub.invitation(3, '127.0.0.1'))
        result = json.loads(cli(command, 'check', invitation).stdout)
        expect(result['ok'] and result['code'] == 'ok', 'test de liaison accepté')
        statuses = []
        events, ps5, code, errors = run_pilot(command, invitation, statuses.append, lambda: hub.send_note(3, NOTE_TEXT))
        expect(code == 0, 'client terminé proprement', errors)
        expect(ps5.heartbeats >= 1, f'heartbeat reçu par la PS5 ({ps5.heartbeats})')
        expect(len(received) >= 20, f'mesures reçues par l’ingénieur ({len(received)} / {ps5.sent} envoyées)')
        expect(all(car == 3 for car, _ in received), 'toutes les mesures attribuées à la voiture 3')
        last = received[-1][1]
        expect(last.car_id == ps5.car_id and last.angular_velocity is not None, 'mesures complètes (identifiant, gyro)')
        expect(any(e.get('event') == 'note' and e['text'] == NOTE_TEXT for e in events), 'message ingénieur affiché')
        note = hub.notes.latest(3)
        deadline = time.monotonic() + 2
        while note.delivered is None and time.monotonic() < deadline:
            time.sleep(0.05)
        expect(note.delivered is not None, 'accusé de réception du message')
        wrong = write_secret(workspace, hub.invitation(3, '127.0.0.1').replace('gt7rc://', 'gt7rc://x', 1))
        expect(json.loads(cli(command, 'check', wrong).stdout)['code'] == 'invalid_invitation', 'invitation altérée refusée')
    finally:
        hub.stop()


class Recorder:
    def __init__(self):
        self.items = []

    def ingest(self, car, telemetry, now=None):
        self.items.append((car, telemetry))

    def reset(self):
        pass


def check_relay(command, workspace: Path):
    print('Relais WebSocket chiffré')
    bootstrap = secrets.token_urlsafe(32)
    server = RelayServer(workspace / 'relay', bootstrap, host='127.0.0.1', port=0)
    server.start()
    fleet = Recorder()
    engineer = RelayEngineerSession(f'ws://127.0.0.1:{server.port}/relay/v1', bootstrap, workspace / 'engineer', fleet)
    engineer.start()
    try:
        expect(engineer.wait_ready(timeout=6), 'ingénieur connecté au relais')
        invitation = write_secret(workspace, engineer.invitation(2))
        result = json.loads(cli(command, 'check', invitation).stdout)
        expect(result['ok'] and result['code'] == 'ok', 'test de liaison relais accepté')
        statuses = []
        events, ps5, code, errors = run_pilot(command, invitation, statuses.append, lambda: engineer.send_note(2, NOTE_TEXT))
        expect(code == 0, 'client terminé proprement', errors)
        expect(len(fleet.items) >= 20, f'mesures déchiffrées par l’ingénieur ({len(fleet.items)} / {ps5.sent} envoyées)')
        expect(all(car == 2 for car, _ in fleet.items), 'toutes les mesures attribuées à la voiture 2')
        expect(fleet.items[-1][1].car_id == ps5.car_id, 'mesures complètes')
        expect(any(e.get('event') == 'note' and e['text'] == NOTE_TEXT for e in events), 'message ingénieur affiché')
        note = engineer.notes.latest(2)
        deadline = time.monotonic() + 3
        while note.delivered is None and time.monotonic() < deadline:
            time.sleep(0.05)
        expect(note.delivered is not None, 'accusé de réception du message')
    finally:
        engineer.stop()
        server.stop()


def main():
    command = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CLI
    if not command.exists():
        raise SystemExit(f'Client introuvable : {command}\nConstruis-le : (cd mobile && gradle :core:installDist)')
    with tempfile.TemporaryDirectory(prefix='interop-mobile-') as directory:
        workspace = Path(directory)
        check_direct(command, workspace)
        check_relay(command, workspace)
    print('Interopérabilité mobile ↔ PC : OK')


if __name__ == '__main__':
    main()
