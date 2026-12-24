"""Oxylog USB host. Run with Python 3.11+ on the computer connected to the Uno."""
import argparse
import csv
from datetime import datetime, timezone
from email.message import EmailMessage
import io
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import smtplib
import sqlite3
import ssl
import threading
import time
import tomllib
import os
import webbrowser
import subprocess
from device import Settings, devices, choose
from urllib.request import Request, urlopen

from oxylog import Monitor, Unconfirmed

ROOT = Path(__file__).resolve().parent
WEB = ROOT / 'web'


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec='seconds')


def csv_rows(rows):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(['received_utc', 'raw_adc', 'gap_before'])
    writer.writerows((utc(s['t']), s['value'], s['gap']) for s in rows)
    return out.getvalue()


def notify(cfg, event):
    delayed = time.time() - event['start'] > 15 or event['end'] is not None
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
    smtp = smtplib.SMTP_SSL(cfg['server'], 465, timeout=15, context=ssl.create_default_context())
    try:
        smtp.login(cfg['user'], cfg['password'])
        try:
            smtp.send_message(msg)
        except (smtplib.SMTPServerDisconnected, TimeoutError) as exc:
            raise Unconfirmed() from exc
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


def flash(port):
    executable = ROOT / '.tools/cli/arduino-cli.exe'
    env = dict(os.environ, ARDUINO_DIRECTORIES_DATA=str(ROOT / '.tools/data'),
               ARDUINO_DIRECTORIES_USER=str(ROOT / '.tools/libraries'))
    sketch = ROOT / 'firmware/Oxylog'
    subprocess.run([str(executable), 'compile', '--fqbn', 'arduino:avr:uno',
                    '--upload', '--verify', '--port', port, str(sketch)], env=env, check=True, timeout=150)


def listen(app, settings, status, stop, commands):
    import serial
    while not stop.is_set():
        try:
            ports = devices()
            status['ports'] = [p.device for p in ports]
            port = choose(ports, settings.port)
            status['connectedPort'] = port
            if commands.get('flash'):
                target = commands.pop('flash')
                if target != port:
                    status['firmware'] = 'Port changed. Upload cancelled.'
                    continue
                status['usb'] = 'Uploading'
                status['firmware'] = 'Uploading sketch. Keep the board connected.'
                try:
                    flash(port)
                    status['firmware'] = 'Sketch uploaded. Waiting for new readings.'
                except (OSError, subprocess.SubprocessError):
                    status['firmware'] = 'Upload failed. Close Serial Monitor or use the Arduino IDE.'
                continue
            if not port:
                status['usb'] = 'Select port' if ports else 'Waiting for Uno'
                stop.wait(2)
                continue
            selected = settings.port
            with serial.Serial(port, 9600, timeout=2) as stream:
                status['usb'] = 'Waiting for data'
                app.disconnect()
                while not stop.is_set() and settings.port == selected and not commands.get("flash"):
                    raw = stream.read_until(size=64)
                    if not raw.endswith(b'\n'):
                        status['usb'] = 'No complete reading'
                        app.disconnect()
                        continue
                    valid = app.receive(raw.decode('ascii', 'replace'), time.time())
                    status['usb'] = 'Connected' if valid else 'Invalid reading'
                    if valid and status.get('firmware','').startswith('Sketch uploaded'):
                        status['firmware'] = ''
        except (OSError, serial.SerialException, sqlite3.Error) as error:
            status['usb'] = 'Storage error' if isinstance(error, sqlite3.Error) else 'Disconnected'
            app.disconnect()
            stop.wait(3)


def mail_loop(app, settings, status, stop):
    backoff = 5
    while not stop.wait(1):
        if not settings.enabled:
            status['email'] = 'Not configured'
            continue
        if status['email'] == 'Not configured':
            status['email'] = 'Ready'
        try:
            if app.deliver(lambda event: notify(settings.mail, event)):
                status['email'] = 'Accepted'
                backoff = 5
        except Unconfirmed:
            status['email'] = 'Unconfirmed'
        except (OSError, ValueError, KeyError, sqlite3.Error):
            status['email'] = 'Retry pending'
            stop.wait(backoff)
            backoff = min(backoff * 2, 900)


def sync_loop(app, config, status, stop, interval):
    deadline, backoff = 0, 5
    while not stop.wait(1):
        try:
            if time.monotonic() < deadline and not app.changes():
                continue
            def send(batch):
                upload(config, batch)
                status['sync'] = 'Synced ' + time.strftime('%H:%M:%S')

            while app.sync(time.time(), send):
                if stop.wait(0.5):
                    return
            deadline = time.monotonic() + interval
            backoff = 5
        except (OSError, ValueError, KeyError, sqlite3.Error):
            status['sync'] = 'Retry pending'
            stop.wait(backoff)
            backoff = min(backoff * 2, 900)


def handler(app, status, settings, commands, db_path):

    class Dashboard(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            host = f'127.0.0.1:{self.server.server_port}'
            if (self.headers.get('Host') != host or self.headers.get('Origin') != 'http://' + host
                    or self.headers.get('Content-Type') != 'application/json'):
                return self.send_error(403)
            try:
                size = int(self.headers.get('Content-Length', 0))
                if not 0 < size <= 4096:
                    return self.send_error(400)
                values = json.loads(self.rfile.read(size))
                if self.path == '/settings':
                    with app.lock:
                        settings.update(values)
                        app.configure(settings.limit, settings.jump)
                        app.ready = settings.ready
                elif self.path == '/flash':
                    target = status.get('connectedPort')
                    if not target or values.get('confirm') != target or not status['canFlash']:
                        raise ValueError('Connect and select your Uno first.')
                    settings.ready = app.ready = False
                    commands['flash'] = target
                else:
                    return self.send_error(404)
            except (TypeError, AttributeError, OSError, ValueError) as exc:
                msg = str(exc) if isinstance(exc, ValueError) else 'Unable to save settings'
                self.send_response(400)
                self.end_headers()
                self.wfile.write(msg.encode())
                return
            self.send_response(204)
            self.end_headers()

        def do_GET(self):
            if self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}':
                return self.send_error(403)
            target = self.path.split('?')[0]
            if target == '/data':
                data = json.dumps(dict(app.snapshot(), settings=settings.public(), **status)).encode()
                mime = 'application/json'
            elif target == '/export.csv':
                self.send_response(200)
                self.send_header('Content-Type', 'text/csv')
                self.send_header('Content-Disposition', 'attachment; filename="oxylog-raw.csv"')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                db = sqlite3.connect(db_path)
                db.row_factory = sqlite3.Row
                try:
                    results = db.execute('SELECT t,value,gap FROM samples ORDER BY id')
                    first = True
                    while rows := results.fetchmany(2000):
                        chunk = csv_rows(rows)
                        self.wfile.write((chunk if first else chunk.split('\n', 1)[1]).encode())
                        first = False
                    if first:
                        self.wfile.write(csv_rows([]).encode())
                finally:
                    db.close()
                return
            elif target == '/':
                data = (WEB/'index.html').read_bytes().replace(b'demo.js', b'local.js').replace(
                    b'Sample data', b'Local monitor')
                mime = 'text/html'
            elif target in ('/view.js', '/local.js', '/styles.css', '/tokens.css', '/base.css'):
                data = (WEB/target[1:]).read_bytes()
                mime = 'text/javascript' if target.endswith('js') else 'text/css'
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header('Content-Type', mime + '; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
    return Dashboard


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--open', action='store_true', help='Open the local dashboard')
    parser.add_argument('--port', default=None, help='Serial port, for example COM7')
    parser.add_argument('--http', type=int, default=8765)
    parser.add_argument('--ready', action='store_true', help='Confirm sensor readiness for this run')
    parser.add_argument('--live', action='store_true', help='10-second Neon updates during lab sessions')
    args = parser.parse_args()
    path = ROOT / 'local.toml'
    config = tomllib.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}
    secret = ROOT / 'secrets' / 'host.json'
    cloud = json.loads(secret.read_text(encoding='utf8')) if secret.exists() else None
    settings = Settings(ROOT/'secrets/settings.json', config)
    settings.port = args.port or settings.port
    settings.ready = args.ready
    commands = {}
    status = dict(usb='Connecting', sync='Waiting' if cloud else 'Disabled',
                  canFlash=(ROOT/'.tools/cli/arduino-cli.exe').exists(),
                  ports=[], connectedPort=None, email='Ready' if settings.enabled else 'Not configured')
    stop = threading.Event()
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.http), BaseHTTPRequestHandler)
    except OSError:
        if not args.open:
            raise
        address = f'http://127.0.0.1:{args.http}'
        with urlopen(address + '/data', timeout=2) as response:
            if {'samples', 'events', 'usb', 'canFlash'} <= json.load(response).keys():
                webbrowser.open(address)
                return
        raise
    db_path = ROOT/'monitor.sqlite3'
    app = Monitor(db_path, settings.limit, settings.jump, settings.ready)
    server.RequestHandlerClass = handler(app, status, settings, commands, db_path)
    jobs = [(listen, (app, settings, status, stop, commands)),
            (mail_loop, (app, settings, status, stop))]
    if cloud:
        jobs.append((sync_loop, (app, cloud, status, stop, 10 if args.live else 1800)))
    threads = [threading.Thread(target=fn, args=values, daemon=True) for fn, values in jobs]
    for thread in threads:
        thread.start()
    print(f'Local monitor http://127.0.0.1:{server.server_port}', flush=True)
    if args.open:
        webbrowser.open(f'http://127.0.0.1:{server.server_port}')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()
        for thread in threads:
            thread.join(25)
        app.close()


if __name__ == '__main__':
    main()
