import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.coverage import moisture_g_kg, REQUIRED
from backend.engine import Engine
from backend.server import Application
from backend.simulator import generate
from scripts import field, commission


def sample(i, **values):
    return dict(seq=i, ts=f'2026-10-01T00:00:{i*5:02d}Z', source='hardware', **values)


class Trial(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        field.initialize(self.root)
        self.folder = self.root / 'A'
        self.config = json.loads(field.check_config(self.folder).read_text())

    def test_environment_only(self):
        r = Engine(self.config).update(sample(0, return_c=23, supply_c=15, filter_pa=43))
        self.assertEqual(r['health'], 'INSUFFICIENT_DATA')
        self.assertEqual(r['values']['split_c'], -8)
        self.assertEqual(set(r['rule_blockers']), set(REQUIRED))
        self.assertTrue(all(r['rule_blockers'].values()))
        self.assertIsNone(r['metrics']['duty_cycle'])
        self.assertIsNone(r['metrics']['compressor_runtime_s'])

    def test_control_observation_needs_verification_and_persistence(self):
        for verified in (True, False):
            engine = Engine(dict(self.config, r_input_verified=verified))
            for i in range(7):
                r = engine.update(sample(i, R=False))
                self.assertEqual(bool(r['alerts']), verified and i==6)
            if verified:
                self.assertEqual(r['alerts'][0]['id'], 'control_signal_absent')
                self.assertIsNone(r['alerts'][0]['confidence'])
            r = engine.update(sample(7))
            self.assertFalse(r['alerts'])
            self.assertIn('R', r['rule_blockers']['control_signal_absent'])
            self.assertFalse(engine.update(sample(8, R=False))['alerts'])

    def test_float_independent(self):
        engine = Engine(self.config)
        for i in range(3):
            r = engine.update(sample(i, condensate=True))
        self.assertEqual(r['health'], 'Critical')
        self.assertEqual(r['alerts'][0]['id'], 'condensate')

    def test_unknown_defrost_and_polarity(self):
        engine = Engine(dict(equipment_type='heat_pump'))
        for f in generate('no_response', count=200):
            f['defrost'] = None
            r = engine.update(f)
            self.assertFalse(r['alerts'])
        self.assertEqual(r['mode'], 'unknown')
        self.assertIn('defrost active or unknown',r['rule_blockers']['no_response'])
        self.assertEqual(Engine(self.config).update(sample(0, defrost=False, Y=True, OB=True))['mode'],'unknown')

    def test_unknown_is_not_off(self):
        engine = Engine()
        for f, amps in zip(generate(), (0, 9, None, 9, 9, 0)):
            f['compressor_a'] = amps
            r = engine.update(f)
        m = r['metrics']
        self.assertEqual(m['cycles_last_hour'], 1)
        self.assertEqual(m['observed_window_s'], 15)
        self.assertAlmostEqual(m['known_fraction'], .6)
        self.assertAlmostEqual(m['duty_cycle'], 2/3)
        self.assertIsNone(m['average_cycle_s'])

    def test_moisture_can_fall_while_rh_rises(self):
        self.assertLess(moisture_g_kg(21,70,93), moisture_g_kg(25,66,93))
        self.assertIsNone(moisture_g_kg(20,70,None))

    def test_guard_baselines_and_simulation(self):
        with self.assertRaises(ValueError):
            Engine(self.config, {'buckets': {}})
        with self.assertRaises(ValueError):
            commission.train('unused',self.config)
        with self.assertRaises(ValueError):
            Application(':memory:', self.config, 'dirty_filter')
        app = Application(':memory:', self.config, None, hardware=True)
        self.addCleanup(app.store.close)
        with self.assertRaises(ValueError):
            app.ingest(next(generate()))

    def test_local_journals(self):
        field.record(self.folder, 'history', 'reported silent')
        field.initialize(self.root)
        self.assertIn('reported silent', (self.folder/'events.jsonl').read_text())
        self.assertFalse((self.root/'B'/'events.jsonl').read_text())
        self.config['unit_id'] = 'B'
        (self.folder/'config.json').write_text(json.dumps(self.config))
        with self.assertRaises(ValueError):
            field.check_config(self.folder)

    def test_monitor_selects_device_specific_paths(self):
        with patch.object(field,'ROOT',self.root), patch.object(field.server,'main') as run:
            for unit in ('A','B'):
                field.main(['monitor',unit,'--source','uno'])
                args = run.call_args.args[0]
                self.assertIn(str(self.root/unit/'observations.sqlite3'), args)
                self.assertIn(str(field.UNITS[unit]), args)

    def test_raw_and_corrected_export_and_db_guard(self):
        db = self.folder/'observations.sqlite3'
        self.config['calibration'] = {'return_c': {'offset': 1}}
        app = Application(db,self.config,None,hardware=True)
        try:
            app.ingest(sample(0,return_c=24,supply_c=17))
            self.assertEqual(app.status()['unit_id'],'A')
            self.assertEqual(field.export(self.folder),1)
            with (self.folder/'measurements.csv').open() as source:
                row = next(csv.DictReader(source))
            self.assertEqual(row['raw_return_c'],'24')
            self.assertEqual(float(row['cal_return_c']),25)
            self.assertEqual(float(row['split_c']),-8)
            self.assertEqual(row['raw_R'],'')
        finally:
            app.store.close()
        with self.assertRaises(ValueError):
            Application(db,dict(self.config,unit_id='B'),None,hardware=True)

    def test_filter_bench(self):
        from scripts.filter_bench import compare
        rows = [dict(run_id=str(i), group=group, airflow_l_s=q, filter_pa=p)
                for i,(group,q,p) in enumerate([
                    ('reference',80,64),('reference',100,100),('reference',120,144),
                    ('clean',120,144),('restricted',80,96),('clean',130,169)])]
        result = compare(rows)
        self.assertEqual(result['outside_range'],1)
        self.assertEqual(result['counts']['fixed'],dict(TP=0,TN=0,FP=1,FN=1))
        self.assertEqual(result['counts']['flow_adjusted'],dict(TP=1,TN=1,FP=0,FN=0))
        with self.assertRaises(ValueError):
            compare(rows + rows)
