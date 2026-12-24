import tempfile
import unittest
from pathlib import Path

from oxylog import Monitor


class MonitorTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'test.sqlite3'
        self.start()
        self.addCleanup(lambda: self.app.close())

    def start(self):
        self.app = Monitor(self.path, limit=500, jump=100, ready=True)

    def feed(self, values, offset=0):
        for i, value in enumerate(values, offset):
            self.app.receive(f'{i},{value}', 1000 + i)

    def test_one_incident_across_restart_and_gap(self):
        self.feed([100]*5 + [600, 700])
        self.app.close()
        self.start()
        self.feed([550, 200, 600], 30)
        incidents = self.app.snapshot()['events']
        self.assertEqual(len(incidents), 1)
        self.assertEqual(incidents[0]['peak'], 700)
        self.assertIsNone(incidents[0]['end'])
        self.assertEqual(incidents[0]['reason'], 'Limit + spike')
        self.assertEqual(incidents[0]['mail'], 'Pending')

    def test_sample_validation_and_rearm(self):
        for line in ['booting', '1,-4', '0,1024', '2,NaN']:
            self.assertFalse(self.app.receive(line, 990))
        self.feed([100]*5 + [200] + [100]*5 + [500])
        self.assertFalse(self.app.receive('11,500', 1011.1))
        current, previous = self.app.snapshot()['events']
        self.assertEqual(previous['reason'], 'Spike')
        self.assertEqual(previous['end'], 1010)
        self.assertEqual(current['start'], 1011)

    def test_start_high_and_disarmed(self):
        self.app.configure(None, 30)
        self.feed([800])
        self.assertFalse(self.app.snapshot()['events'])
        self.app.configure(500, 90)
        self.feed([500], 1)
        self.assertEqual(self.app.snapshot()['events'][0]['reason'], 'Limit')

    def test_delivery_survives_retry(self):
        self.feed([600])
        def offline(event, claim):
            raise ConnectionError('offline')
        with self.assertRaises(ConnectionError):
            self.app.deliver(offline)
        self.app.close()
        self.start()
        sent = []
        self.app.deliver(lambda event, claim: sent.append(event))
        self.app.deliver(lambda event, claim: sent.append(event))
        self.assertEqual([e['start'] for e in sent], [1000])
        self.assertEqual(self.app.snapshot()['events'][0]['mail'], 'Accepted')

    def test_offline_sync_preserves_peak_and_first_timestamp(self):
        self.feed([100]*4 + [600] + [100]*5)
        def offline(*args):
            raise TimeoutError()
        with self.assertRaises(TimeoutError):
            self.app.sync(1011, offline)
        self.app.close()
        self.start()
        batches = []
        self.app.sync(1011, batches.append)
        self.app.sync(1011, batches.append)
        self.assertEqual(len(batches), 1)
        self.assertEqual(batches[0]['samples'][0]['high'], 600)
        self.assertEqual(batches[0]['samples'][0]['value'], 100)
        self.assertEqual(batches[0]['events'][0]['start'], 1004)

    def test_lost_confirmation_does_not_retry(self):
        from oxylog import Unconfirmed
        self.feed([501])
        def lost(event, claim):
            claim()
            raise Unconfirmed()
        with self.assertRaises(Unconfirmed):
            self.app.deliver(lost)
        self.assertFalse(self.app.deliver(self.fail))
        self.assertEqual(self.app.snapshot()['events'][0]['mail'], 'Unconfirmed')

    def test_settings_save_preserves_baseline(self):
        self.feed([100]*5)
        self.app.configure(500, 100)
        self.feed([250], 5)
        self.assertEqual(self.app.snapshot()['events'][0]['reason'], 'Spike')

    def test_backward_clock_cannot_skip_unsent_readings(self):
        self.app.receive('0,700', 1025)
        self.app.receive('1,100', 1005)
        batches = []
        self.app.sync(1028, batches.append)
        self.app.sync(1035, batches.append)
        self.assertEqual(sorted(r['value'] for b in batches for r in b['samples']), [100,700])

    def test_crash_before_submission_keeps_pending(self):
        self.feed([550])
        def crash(event, claim):
            raise SystemExit()
        with self.assertRaises(SystemExit):
            self.app.deliver(crash)
        self.app.close()
        self.start()
        self.assertTrue(self.app.deliver(lambda event, claim: self.assertTrue(event['delayed'])))
