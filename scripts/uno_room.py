"""Run the UNO R3 desk logger with Python and Windows' built-in serial port."""
import argparse
import csv
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import subprocess
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from urllib.parse import urlparse

from backend.server import Application, handler_for
from backend.storage import ROOT
from backend.validation import validate
from backend.thermistor import DEFAULT_NTC

CONFIG = dict(unit_id='UNO-R3-BENCH', equipment_type='bench', observation_only=True,
              ntc_model=DEFAULT_NTC)
COLUMNS = ['received_utc','sequence','temperature_c','rh_percent','status',
           'a0_count','ntc_ohm','ntc_estimate_c','dht_minus_ntc_c','ntc_status']
SERIAL_READER = r"""
$ErrorActionPreference='Stop'
$p = New-Object System.IO.Ports.SerialPort($env:UNO_ROOM_PORT,9600,'None',8,'One')
try {
    $p.ReadTimeout=10000
    $p.DtrEnable=$true
    $p.Open()
    $p.DiscardInBuffer()
    while ($true) {
        $line=$p.ReadLine()
        if ($p.BytesToRead -gt 64) {
            $p.DiscardInBuffer()
            continue
        }
        [Console]::WriteLine($line.TrimEnd([char]13))
    }
} finally { $p.Dispose() }
"""


def parse(line):
    head, marker, count = line.partition(',A0,')
    if marker and not re.fullmatch(r'[0-9]{1,4}', count):
        raise ValueError('Invalid A0 count')
    match = re.fullmatch(r'DHT11,([1-9][0-9]{0,9}),(?:ERROR|([0-9]{1,2}\.[0-9]),([0-9]{1,3}\.[0-9]))', head)
    if not match:
        raise ValueError('Unexpected USB message. Upload UnoPair or UnoRoom and select its port.')
    seq, temp, rh = match.groups()
    frame = dict(source='hardware', seq=int(seq), ts=datetime.now(timezone.utc).isoformat(),
                 bench_c=float(temp) if temp else None, bench_rh=float(rh) if rh else None)
    if marker:
        frame['bench_adc'] = int(count)
    validate(frame)
    return frame


def handler(app):
    class RoomHandler(handler_for(app)):
        def do_GET(self):
            path = urlparse(self.path).path
            if path in ('/', '/room.js'):
                name, mime = ('room.html','text/html') if path == '/' else ('room.js','text/javascript')
                return self.respond(200, (ROOT/'dashboard'/name).read_bytes(), mime+'; charset=utf-8')
            return super().do_GET()
    return RoomHandler


def capture(app, lines, writer, output):
    for line in lines:
        if app.stop.is_set():
            return
        frame = parse(line.rstrip('\r\n'))
        ntc = app.ingest(frame)['bench']
        writer.writerow([frame['ts'], frame['seq'], frame['bench_c'], frame['bench_rh'],
                         'ok' if frame['bench_c'] is not None else 'sensor_error',
                         frame.get('bench_adc'), ntc['ntc_ohm'], ntc['ntc_c'],
                         ntc['dht_minus_ntc_c'], ntc['ntc_status']])
        output.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', help='USB port shown in Arduino IDE, e.g. COM11')
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('The included USB reader requires Windows.')
    port = (args.port or input('Close Serial Monitor. Enter the Uno port (e.g. COM11): ')).strip().upper()
    if not re.fullmatch(r'COM[1-9][0-9]{0,3}', port):
        parser.error('Use the COM number shown in Arduino IDE.')
    folder = ROOT / 'field-data' / 'bench'
    folder.mkdir(parents=True, exist_ok=True)
    app = Application(folder/'room.sqlite3', CONFIG, None, hardware=True)
    target = folder / datetime.now(timezone.utc).strftime('room-%Y%m%d-%H%M%S-%f.csv')
    powershell = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    with ThreadingHTTPServer(('127.0.0.1', 0), handler(app)) as server:
        proc = subprocess.Popen([str(powershell), '-NoProfile', '-NonInteractive', '-Command', SERIAL_READER],
                                env=dict(os.environ, UNO_ROOM_PORT=port), stdout=subprocess.PIPE,
                                text=True, encoding='ascii', errors='replace')
        def worker():
            try:
                with target.open('x', encoding='utf-8', newline='') as out:
                    writer = csv.writer(out)
                    writer.writerow(COLUMNS)
                    capture(app, proc.stdout, writer, out)
                if not app.stop.is_set():
                    app.acquisition_failed('USB stopped. Close Serial Monitor, check the port and restart.')
            except Exception as error:
                app.acquisition_failed(str(error))
            finally:
                if proc.poll() is None:
                    proc.terminate()

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        url = f'http://127.0.0.1:{server.server_port}/'
        print(f'{url}\nSaving to {target}\nKeep this window open. Ctrl+C stops logging.')
        try:
            webbrowser.open(url)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            app.stop.set()
            if proc.poll() is None:
                proc.terminate()
            proc.wait()
            thread.join()
            proc.stdout.close()
            app.store.close()


if __name__ == '__main__':
    main()
