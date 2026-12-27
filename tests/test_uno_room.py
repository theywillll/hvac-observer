import csv
import io
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from backend.server import Application
from scripts.uno_room import CONFIG, capture, parse


class UnoRoom(unittest.TestCase):
    @patch('scripts.uno_room.datetime')
    def test_sensor_error_and_recovery(self, clock):
        clock.now.side_effect = [datetime(2026, 1, 1, 12, 0, s, tzinfo=timezone.utc) for s in (0, 3, 6)]
        app = Application(':memory:', CONFIG, None, hardware=True)
        self.addCleanup(app.store.close)
        out = io.StringIO()
        for i, line in enumerate(['DHT11,1,24.5,40.0\r\n','DHT11,2,ERROR\n','DHT11,3,22.0,52.0\n']):
            capture(app, [line], csv.writer(out), out)
            r = app.status()['latest']
            self.assertEqual(r['health'], 'INSUFFICIENT_DATA')
            self.assertFalse(r['alerts'])
            self.assertIsNone(r['values']['return_c'])
            self.assertIsNone(r['values']['split_c'])
            self.assertEqual(r['values']['bench_c'], [24.5,None,22][i])
        self.assertEqual(app.store.history()[0]['values']['bench_rh'],40)
        self.assertEqual(list(csv.reader(io.StringIO(out.getvalue())))[1][1:],['2','','','sensor_error'])
        app.acquisition_failed('Disconnected')
        self.assertTrue(app.status()['latest']['live_limited'])

    def test_reject_bad_frames(self):
        for line in ('Hello','DHT11,1,51.0,60.0','DHT11,1,20.0,101.0','DHT11,1,NaN,10.0','DHT11,1,23.0,50.0,1'):
            with self.subTest(line=line), self.assertRaises(ValueError):
                parse(line)

    @patch('scripts.uno_room.datetime')
    def test_reset_stops_recording(self, clock):
        clock.now.side_effect = [datetime(2026, 1, 1, 12, 0, s, tzinfo=timezone.utc) for s in (0, 3)]
        app = Application(':memory:', CONFIG, None, hardware=True)
        self.addCleanup(app.store.close)
        app.ingest(parse('DHT11,100,22.0,48.0'))
        with self.assertRaises(ValueError):
            app.ingest(parse('DHT11,1,22.0,48.0'))
