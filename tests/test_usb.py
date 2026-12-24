import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from device import Settings
from oxylog import Monitor
from runtime import listen


class UsbTest(unittest.TestCase):
    def test_reconnect_preserves_incident_and_marks_gap(self):
        with tempfile.TemporaryDirectory() as directory:
            stop = threading.Event()
            settings = Settings(Path(directory) / 'settings.json')
            app = Monitor(Path(directory) / 'test.sqlite3', 500, 100, True)
            uno = SimpleNamespace(device='COM7', vid=0x2341, pid=0x43)
            data = iter([b'0,600\r\n', None, b'0,700\r\n', b'1,420\r\n'])

            def read(size):
                item = next(data)
                if item is None:
                    raise OSError('unplugged')
                if item.startswith(b'1,'):
                    stop.set()
                return item

            try:
                with patch('runtime.devices', return_value=[uno]), patch('serial.Serial') as port, \
                     patch.object(stop, 'wait', return_value=False):
                    port.return_value.__enter__.return_value.read_until.side_effect = read
                    listen(app, settings, {}, stop, {})
                self.assertEqual(port.call_count, 2)
                port.assert_called_with('COM7', 9600, timeout=2)
                state = app.snapshot()
                self.assertEqual([r['gap'] for r in state['samples']], [1, 1, 0])
                self.assertEqual([e['peak'] for e in state['events']], [700])
            finally:
                app.close()
