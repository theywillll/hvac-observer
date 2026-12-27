import csv
import io
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from backend.server import Application
from scripts.uno_room import CONFIG, capture, parse
from backend.thermistor import DEFAULT_NTC, bench_values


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
        self.assertEqual(list(csv.reader(io.StringIO(out.getvalue())))[1][1:],['2','','','sensor_error','','','','','absent'])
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

    def test_transfer_and_polarity(self):
        mid = bench_values(512, 25, DEFAULT_NTC)
        self.assertAlmostEqual(mid['ntc_c'], 25, delta=0.1)
        self.assertAlmostEqual(mid['ntc_ohm'], 10000, delta=25)
        self.assertGreater(bench_values(620, 25, DEFAULT_NTC)['dht_minus_ntc_c'], 0)
        self.assertLess(bench_values(410, 25, DEFAULT_NTC)['dht_minus_ntc_c'], 0)

    @patch('scripts.uno_room.datetime')
    def test_independent_probes(self, clock):
        clock.now.side_effect = [datetime(2026, 1, 1, 12, 0, s, tzinfo=timezone.utc) for s in (0,3,6,9)]
        app = Application(':memory:', CONFIG, None, hardware=True)
        self.addCleanup(app.store.close)
        lines = ['DHT11,1,25.0,30.0,A0,512', 'DHT11,2,ERROR,A0,620',
                 'DHT11,3,24.0,32.0,A0,1023', 'DHT11,4,24.0,32.0,A0,0']
        out = io.StringIO()
        capture(app, lines, csv.writer(out), out)
        recorded = list(csv.reader(io.StringIO(out.getvalue())))
        self.assertEqual(recorded[1][5], '620')
        self.assertEqual(recorded[1][8], '')
        stored = app.store.history()
        self.assertIsNotNone(stored[0]['bench']['dht_minus_ntc_c'])
        self.assertIsNotNone(stored[1]['bench']['ntc_c'])
        self.assertEqual(stored[2]['bench']['ntc_status'], 'near_5v')
        self.assertEqual(stored[3]['bench']['ntc_status'], 'near_ground')
        for row in stored[1:]:
            self.assertIsNone(row['bench']['dht_minus_ntc_c'])
            self.assertIsNone(row['values']['split_c'])
            self.assertFalse(row['alerts'])

    def test_bad_adc(self):
        for code in ('1024','-1','nan','1.0','','512,A0,445'):
            with self.assertRaises(ValueError):
                parse('DHT11,1,20.0,30.0,A0,'+code)
        self.assertIsNone(bench_values(15,22,DEFAULT_NTC)['ntc_c'])
