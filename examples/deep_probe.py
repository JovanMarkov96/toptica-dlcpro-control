"""
Deep probe of all DLC Pro parameter paths using the CORRECT SDK namespaces.

An earlier probe used 'laser1:lock:*' which is wrong.
The correct paths are 'laser1:dl:lock:*' for the lock subsystem.

Run this script with the DLC Pro connected to confirm which parameters are
available on the specific firmware installed on your unit.

Usage:
    python examples/deep_probe.py
    python examples/deep_probe.py --port COM3
    python examples/deep_probe.py --host 192.168.178.1
"""

import argparse
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from toptica.lasersdk.client import Client, SerialConnection, NetworkConnection, DecopError

LASER = 'laser1'

PROBE_PATHS = [
    # ── System ────────────────────────────────────────────────────────────────
    ('fw-ver',                                               'r'),
    ('serial-number',                                        'r'),
    ('uptime-txt',                                           'r'),
    ('system-health-txt',                                    'r'),
    ('system-type',                                          'r'),

    # ── Temperature controller (DTC 110) ──────────────────────────────────────
    (f'{LASER}:dl:tc:temp-act',                              'r'),
    (f'{LASER}:dl:tc:temp-set',                              'r'),
    (f'{LASER}:dl:tc:enabled',                               'r'),
    (f'{LASER}:dl:tc:status',                                'r'),

    # ── Current controller (DCC 110) ──────────────────────────────────────────
    (f'{LASER}:dl:cc:current-act',                           'r'),
    (f'{LASER}:dl:cc:current-set',                           'r'),
    (f'{LASER}:dl:cc:enabled',                               'r'),
    (f'{LASER}:dl:cc:emission',                              'r'),

    # ── Piezo controller (PC) ─────────────────────────────────────────────────
    (f'{LASER}:dl:pc:voltage-act',                           'r'),
    (f'{LASER}:dl:pc:voltage-set',                           'r'),
    (f'{LASER}:dl:pc:voltage-min',                           'r'),
    (f'{LASER}:dl:pc:voltage-max',                           'r'),
    (f'{LASER}:dl:pc:enabled',                               'r'),

    # ── Scan generator (SC 110) ───────────────────────────────────────────────
    (f'{LASER}:scan:enabled',                                'r'),
    (f'{LASER}:scan:frequency',                              'r'),
    (f'{LASER}:scan:amplitude',                              'r'),
    (f'{LASER}:scan:offset',                                 'r'),
    (f'{LASER}:scan:signal-type',                            'r'),
    (f'{LASER}:scan:shape',                                  'r'),
    (f'{LASER}:scan:output-channel',                         'r'),
    (f'{LASER}:scan:hold',                                   'r'),

    # ── Lock — top level (laser1:dl:lock:*) ───────────────────────────────────
    (f'{LASER}:dl:lock:state',                               'r'),
    (f'{LASER}:dl:lock:state-txt',                           'r'),
    (f'{LASER}:dl:lock:lock-enabled',                        'r'),
    (f'{LASER}:dl:lock:type',                                'r'),
    (f'{LASER}:dl:lock:error-channel',                       'r'),
    (f'{LASER}:dl:lock:error-channel-inverted',              'r'),
    (f'{LASER}:dl:lock:setpoint',                            'r'),
    (f'{LASER}:dl:lock:spectrum-input-channel',              'r'),
    (f'{LASER}:dl:lock:hold',                                'r'),
    (f'{LASER}:dl:lock:locking-delay',                       'r'),

    # ── Lock-in (modulation demodulator) ─────────────────────────────────────
    (f'{LASER}:dl:lock:lockin:modulation-enabled',           'r'),
    (f'{LASER}:dl:lock:lockin:frequency',                    'r'),
    (f'{LASER}:dl:lock:lockin:amplitude',                    'r'),
    (f'{LASER}:dl:lock:lockin:phase-shift',                  'r'),
    (f'{LASER}:dl:lock:lockin:input-channel',                'r'),
    (f'{LASER}:dl:lock:lockin:modulation-output-channel',    'r'),
    (f'{LASER}:dl:lock:lockin:lock-level',                   'r'),
    (f'{LASER}:dl:lock:lockin:auto-lir:state',               'r'),
    (f'{LASER}:dl:lock:lockin:auto-lir:progress',            'r'),

    # ── PID 1 ─────────────────────────────────────────────────────────────────
    (f'{LASER}:dl:lock:pid1:enabled',                        'r'),
    (f'{LASER}:dl:lock:pid1:gain:all',                       'r'),
    (f'{LASER}:dl:lock:pid1:gain:p',                         'r'),
    (f'{LASER}:dl:lock:pid1:gain:i',                         'r'),
    (f'{LASER}:dl:lock:pid1:gain:d',                         'r'),
    (f'{LASER}:dl:lock:pid1:gain:i-cutoff',                  'r'),
    (f'{LASER}:dl:lock:pid1:gain:i-cutoff-enabled',          'r'),
    (f'{LASER}:dl:lock:pid1:input-channel',                  'r'),
    (f'{LASER}:dl:lock:pid1:output-channel',                 'r'),
    (f'{LASER}:dl:lock:pid1:setpoint',                       'r'),
    (f'{LASER}:dl:lock:pid1:lock-state',                     'r'),
    (f'{LASER}:dl:lock:pid1:hold-state',                     'r'),
    (f'{LASER}:dl:lock:pid1:regulating-state',               'r'),
    (f'{LASER}:dl:lock:pid1:sign',                           'r'),

    # ── PID 2 ─────────────────────────────────────────────────────────────────
    (f'{LASER}:dl:lock:pid2:enabled',                        'r'),
    (f'{LASER}:dl:lock:pid2:gain:p',                         'r'),
    (f'{LASER}:dl:lock:pid2:gain:i',                         'r'),
    (f'{LASER}:dl:lock:pid2:gain:d',                         'r'),
    (f'{LASER}:dl:lock:pid2:input-channel',                  'r'),
    (f'{LASER}:dl:lock:pid2:output-channel',                 'r'),
    (f'{LASER}:dl:lock:pid2:setpoint',                       'r'),
    (f'{LASER}:dl:lock:pid2:lock-state',                     'r'),

    # ── Relock ────────────────────────────────────────────────────────────────
    (f'{LASER}:dl:lock:relock:enabled',                      'r'),
    (f'{LASER}:dl:lock:relock:output-channel',               'r'),
    (f'{LASER}:dl:lock:relock:frequency',                    'r'),
    (f'{LASER}:dl:lock:relock:amplitude',                    'r'),
    (f'{LASER}:dl:lock:relock:delay',                        'r'),

    # ── Lock window ───────────────────────────────────────────────────────────
    (f'{LASER}:dl:lock:window:enabled',                      'r'),
    (f'{LASER}:dl:lock:window:input-channel',                'r'),
    (f'{LASER}:dl:lock:window:level-high',                   'r'),
    (f'{LASER}:dl:lock:window:level-low',                    'r'),
    (f'{LASER}:dl:lock:window:level-hysteresis',             'r'),

    # ── Lockpoint ─────────────────────────────────────────────────────────────
    (f'{LASER}:dl:lock:lockpoint:type',                      'r'),

    # ── Scope (signal display) ────────────────────────────────────────────────
    (f'{LASER}:scope:variant',                               'r'),
    (f'{LASER}:scope:update-rate',                           'r'),
    (f'{LASER}:scope:timescale',                             'r'),
    (f'{LASER}:scope:channel1:signal',                       'r'),
    (f'{LASER}:scope:channel1:enabled',                      'r'),
    (f'{LASER}:scope:channel1:name',                         'r'),
    (f'{LASER}:scope:channel2:signal',                       'r'),
    (f'{LASER}:scope:channel2:enabled',                      'r'),
    (f'{LASER}:scope:channel2:name',                         'r'),
    (f'{LASER}:scope:channelx:xy-signal',                    'r'),
    (f'{LASER}:scope:channelx:name',                         'r'),
    (f'{LASER}:scope:data',                                  'rb'),  # binary

    # ── Wide scan ─────────────────────────────────────────────────────────────
    (f'{LASER}:wide-scan:state',                             'r'),
    (f'{LASER}:wide-scan:state-txt',                         'r'),
    (f'{LASER}:wide-scan:scan-begin',                        'r'),
    (f'{LASER}:wide-scan:scan-end',                          'r'),
    (f'{LASER}:wide-scan:speed',                             'r'),
    (f'{LASER}:wide-scan:value-act',                         'r'),
    (f'{LASER}:wide-scan:offset',                            'r'),
    (f'{LASER}:wide-scan:amplitude',                         'r'),
    (f'{LASER}:wide-scan:output-channel',                    'r'),
    (f'{LASER}:wide-scan:continuous-mode',                   'r'),
    (f'{LASER}:wide-scan:recorder-sample-count',             'r'),
    (f'{LASER}:wide-scan:recorder-stepsize',                 'r'),
    (f'{LASER}:wide-scan:recorder-sampling-rate',            'r'),

    # ── Laser 2 equivalent (quick check) ──────────────────────────────────────
    ('laser2:dl:tc:temp-act',                                'r'),
    ('laser2:dl:pc:voltage-act',                             'r'),
    ('laser2:dl:lock:state-txt',                             'r'),
    ('laser2:dl:lock:lock-enabled',                          'r'),
    ('laser2:dl:lock:lockin:frequency',                      'r'),
    ('laser2:dl:lock:pid1:gain:p',                           'r'),
    ('laser2:scan:enabled',                                  'r'),
    ('laser2:scope:data',                                    'rb'),
]


def probe(client: Client) -> dict:
    working, failed = [], []

    for path, mode in PROBE_PATHS:
        try:
            if mode == 'rb':
                value = client.get(path, bytes)
                display = f"<binary {len(value)} bytes>" if value else "<empty bytes>"
            else:
                value = client.get(path)
                display = repr(value)
            print(f"  ✓  {path:<60} = {display}")
            working.append({'path': path, 'value': None if mode == 'rb' else value,
                            'bytes_len': len(value) if mode == 'rb' and value else None})
        except DecopError as e:
            short_err = str(e).split('\n')[0][:60]
            print(f"  ✗  {path:<60}   [{short_err}]")
            failed.append({'path': path, 'error': str(e)})

    return {'working': working, 'failed': failed}


def main():
    parser = argparse.ArgumentParser(description='DLC Pro deep parameter probe')
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument('--port', default='COM3', help='Serial port (default: COM3)')
    grp.add_argument('--host', help='IP address for Ethernet connection')
    args = parser.parse_args()

    if args.host:
        conn = NetworkConnection(args.host)
        label = f'Network {args.host}'
    else:
        conn = SerialConnection(args.port)
        label = f'Serial {args.port}'

    print(f"\n{'='*70}")
    print(f"DLC Pro Deep Probe — {label}")
    print(f"{'='*70}\n")

    client = Client(conn)
    try:
        client.open()
        results = probe(client)
    finally:
        client.close()

    n_ok = len(results['working'])
    n_fail = len(results['failed'])
    print(f"\n{'='*70}")
    print(f"Result: {n_ok} working / {n_fail} failed / {n_ok + n_fail} total")
    print(f"{'='*70}")

    if results['working']:
        print("\n-- Working parameters summary --")
        for r in results['working']:
            v = r.get('value')
            b = r.get('bytes_len')
            val_str = f"<{b} bytes>" if b is not None else repr(v)
            print(f"  {r['path']}: {val_str}")

    return results


if __name__ == '__main__':
    main()
