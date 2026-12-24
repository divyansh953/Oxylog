"""Exercise SMTP commands against a loopback receiver. No external SMTP or TLS credentials."""
from email import message_from_bytes
from email.policy import default
import smtplib
from socketserver import StreamRequestHandler, TCPServer
import threading
import time
import unittest
from unittest.mock import patch

from delivery import AlertSMTP, notify
from oxylog import Monitor


class Inbox(StreamRequestHandler):
    def handle(self):
        self.wfile.write(b'220 test inbox\r\n')
        for line in self.rfile:
            if line.lower().startswith(b'ehlo'):
                self.wfile.write(b'250-test\r\n250 AUTH PLAIN\r\n')
            elif line.lower().startswith(b'auth'):
                self.wfile.write(b'235 OK\r\n')
            elif line.lower().startswith(b'data'):
                if self.server.disconnect:
                    self.server.disconnect = False
                    return
                self.wfile.write(b'354 send\r\n')
                body = b''.join(iter(self.rfile.readline, b'.\r\n'))
                self.server.received.append(message_from_bytes(body, policy=default))
                self.wfile.write(b'250 accepted\r\n')
            else:
                self.wfile.write(b'250 OK\r\n')


class ReceiverTest(unittest.TestCase):
    def test_disconnect_before_body_and_immediate_retry(self):
        with TCPServer(('127.0.0.1', 0), Inbox) as inbox:
            inbox.received = []
            inbox.disconnect = True
            threading.Thread(target=inbox.serve_forever, daemon=True).start()
            app = Monitor(':memory:', 500, 100, True)
            cfg = dict(user='oxy@example.org', password='example',
                       recipient='test@example.org', server='127.0.0.1')
            app.receive('0,550', time.time())
            def send(event, claim):
                notify(cfg, event, claim)
            def connect(smtp, host, port, timeout):
                return smtplib.SMTP._get_socket(smtp, host, inbox.server_address[1], 3)
            try:
                with patch.object(AlertSMTP, '_get_socket', connect):
                    with self.assertRaises(smtplib.SMTPServerDisconnected):
                        app.deliver(send)
                    self.assertTrue(app.deliver(send))
                    self.assertFalse(app.deliver(send))
                self.assertEqual(len(inbox.received), 1)
                msg = inbox.received[0]
                self.assertIn('Delayed', msg['Subject'])
                self.assertEqual(msg['To'], cfg['recipient'])
                self.assertIn('550 raw ADC', msg.get_content())
            finally:
                inbox.shutdown()
                app.close()
