import unittest
from types import SimpleNamespace as Port
from device import choose, Settings
import tempfile
from pathlib import Path

class DeviceTests(unittest.TestCase):
    def test_no_automatic_open_of_unrelated_ports(self):
        uno = Port(device='COM3', vid=0x2341, pid=0x0043, description='Uno')
        clone = Port(device='COM4', vid=0x1a86, pid=0x7523, description='CH340')
        self.assertIsNone(choose([clone], 'auto'))
        self.assertEqual(choose([clone,uno],'auto'), 'COM3')
        self.assertIsNone(choose([uno,uno],'auto'))
        self.assertEqual(choose([clone],'COM4'), 'COM4')
        self.assertIsNone(choose([uno],'COM4'))

    def test_settings_round_trip_and_redaction(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'settings.json'
            settings = Settings(path)
            settings.update(dict(limit=400, jump=25, port='auto', ready=True,
                                 user='a@example.org', recipient='b@example.org',
                                 password='example-secret', email=True))
            saved = Settings(path)
            self.assertEqual(saved.mail['password'],'example-secret')
            self.assertNotIn('example-secret',str(saved.public()))
            self.assertFalse(saved.ready)
            self.assertEqual(saved.limit,400)
            with self.assertRaises(ValueError):
                saved.update(dict(limit=1050,jump=0,port='auto'))
