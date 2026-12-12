"""Two independent, private heat-pump observation logs. No control outputs."""
import argparse
import csv
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from backend import server
from backend.validation import RANGES, SIGNALS

UNITS = {'A': 8765, 'B': 8766}
ROOT = Path(__file__).resolve().parents[1] / 'field-data'


def initialize(root):
    for unit in UNITS:
        folder = root / unit
        folder.mkdir(parents=True, exist_ok=True)
        config = dict(unit_id=unit, manufacturer='Goodman', model=None,
                      equipment_type='heat_pump', observation_only=True,
                      ob_energized_in_cooling=None, r_input_verified=False,
                      station_pressure_kpa=None, calibration={})
        path = folder / 'config.json'
        if not path.exists():
            with path.open('x', encoding='utf-8') as out:
                json.dump(config, out, indent=2)
        (folder / 'events.jsonl').touch(exist_ok=True)


def check_config(folder):
    path = folder / 'config.json'
    config = json.loads(path.read_text(encoding='utf-8'))
    if (config.get('unit_id') != folder.name or config.get('observation_only') is not True
            or config.get('equipment_type') != 'heat_pump'):
        raise ValueError('Wrong unit or unsafe trial configuration')
    return path


def record(folder, kind, note):
    if not note.strip():
        raise ValueError('Empty note')
    event = dict(recorded_utc=datetime.now(timezone.utc).isoformat(),
                 unit_id=folder.name, kind=kind, note=note)
    with (folder / 'events.jsonl').open('a', encoding='utf-8') as out:
        out.write(json.dumps(event) + '\n')
    return event


def export(folder):
    """One CSV across all sessions on this device. Empty cells mean unknown."""
    db = folder / 'observations.sqlite3'
    if not db.is_file():
        raise ValueError('No hardware database yet')
    path = folder / 'measurements.csv'
    fields = ['ts', 'seq', 'stage', *RANGES, *SIGNALS]
    connection = sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)
    count = 0
    try:
        rows = connection.execute('SELECT session_id,payload FROM hvac_state ORDER BY timestamp')
        with path.with_suffix('.tmp').open('w', newline='', encoding='utf-8') as out:
            writer = csv.writer(out)
            writer.writerow(['unit_id', 'session', *('raw_' + k for k in fields),
                             *('cal_' + k for k in RANGES), 'split_c', 'alerts'])
            for session, data in rows:
                r = json.loads(data)
                if r.get('unit_id') != folder.name or r['source'] != 'hardware':
                    raise ValueError('Unexpected unit or source in trial database')
                writer.writerow([folder.name, session, *(r['raw_values'].get(k) for k in fields),
                                 *(r['values'][k] for k in RANGES), r['values']['split_c'],
                                 '|'.join(a['id'] for a in r['alerts'])])
                count += 1
        path.with_suffix('.tmp').replace(path)
    finally:
        connection.close()
    return count


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('init')
    for action in ('note', 'show', 'monitor', 'export'):
        cmd = sub.add_parser(action)
        cmd.add_argument('unit', choices=UNITS)
        if action == 'note':
            cmd.add_argument('kind', choices=['history','symptom','service','reference','placement','repair'])
            cmd.add_argument('text')
        elif action == 'monitor':
            cmd.add_argument('--source', required=True, choices=['uno','pi','jsonl'])
    args = parser.parse_args(argv)
    if args.action == 'init':
        initialize(ROOT)
        print('A and B ready at', ROOT)
        return
    folder = ROOT / args.unit
    try:
        config = check_config(folder)
        if args.action == 'note':
            print(record(folder, args.kind, args.text))
        elif args.action == 'show':
            print(config.read_text(encoding='utf-8'))
            print((folder / 'events.jsonl').read_text(encoding='utf-8'))
        elif args.action == 'export':
            print(export(folder), 'frames in', folder / 'measurements.csv')
        else:
            options = ['--config', str(config), '--db', str(folder / 'observations.sqlite3'),
                       '--port', str(UNITS[args.unit]), '--source', args.source]
            if args.source == 'jsonl':
                spool = folder / 'live.jsonl'
                if not spool.exists() or spool.stat().st_size:
                    parser.error('Start with an empty live.jsonl in the unit folder. Archive prior runs.')
                options.extend(['--input', str(spool)])
            server.main(options)
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
