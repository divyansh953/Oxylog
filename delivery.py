"""SMTP and HTTPS delivery for the USB host."""
from datetime import datetime, timezone
from email.message import EmailMessage
import json
import smtplib
import ssl
import time
from urllib.request import Request, urlopen

from oxylog import Unconfirmed


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec='seconds')


class AlertSMTP(smtplib.SMTP_SSL):
    submitting = False

    def getreply(self):
        code, reply = super().getreply()
        # SMTP 354 invites the client to transmit the message body.
        if code == 354:
            self.claim()
            self.submitting = True
        return code, reply


def notify(cfg, event, claim):
    smtp = AlertSMTP(cfg['server'], 465, timeout=15, context=ssl.create_default_context())
    try:
        smtp.claim = claim
        smtp.login(cfg['user'], cfg['password'])
        delayed = event['delayed'] or time.time() - event['start'] > 15 or event['end'] is not None
        msg = EmailMessage()
        msg['From'], msg['To'] = cfg['user'], cfg['recipient']
        msg['Subject'] = ('Delayed | ' if delayed else '') + f"Oxylog incident #{event['id']}"
        state = 'Open at last observation' if event['end'] is None else 'Resolved ' + utc(event['end'])
        msg.set_content(f"""MQ-2 alert on the USB monitor
First observed {utc(event['start'])}
Trigger: {event['reason']}
Recorded peak: {event['peak']} raw ADC counts
State: {state}

Lab prototype. Use certified alarms for safety.""")
        try:
            smtp.send_message(msg)
        except (smtplib.SMTPServerDisconnected, TimeoutError) as exc:
            if smtp.submitting:
                raise Unconfirmed() from exc
            raise
    finally:
        smtp.close()


def upload(config, batch):
    url = config['url']
    if not url.startswith('https://'):
        raise ValueError('HTTPS required')
    request = Request(url + '?action=upload', json.dumps(batch).encode(),
                      {'Authorization': 'Bearer ' + config['upload'],
                       'Content-Type': 'application/json'})
    with urlopen(request, timeout=20) as response:
        if json.load(response).get('saved') is not True:
            raise ValueError('Upload not confirmed')
