import unittest
from unittest.mock import patch
from runtime import notify, csv_rows


class OutputTest(unittest.TestCase):
    def test_delayed_mail(self):
        with patch('delivery.AlertSMTP') as smtp:
            notify(dict(server='example.invalid', user='from@example.invalid',
                        password='example', recipient='to@example.invalid'),
                   dict(start=1000, end=2000, reason='Limit', peak=566, id=42, delayed=False), lambda: None)
        msg = smtp.return_value.send_message.call_args.args[0]
        self.assertEqual(msg['To'], 'to@example.invalid')
        self.assertIn('Delayed', msg['Subject'])
        self.assertIn('1970-01-01T00:16:40', msg.get_content())
        self.assertIn('Resolved', msg.get_content())

    def test_raw_csv(self):
        result = csv_rows([dict(t=1000, value=545, gap=1)])
        self.assertIn('1970-01-01T00:16:40+00:00,545,1', result)
