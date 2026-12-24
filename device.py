"""USB selection and private settings, local to this computer."""
import ctypes
import json
import os
import re
from pathlib import Path

from oxylog import validate_rules
from serial.tools.list_ports import comports


def devices():
    return [p for p in comports() if p.vid is not None or 'arduino' in p.description.lower()]


def choose(ports, selected):
    if selected != 'auto':
        return next((p.device for p in ports if p.device == selected), None)
    boards = [p.device for p in ports if p.vid in (0x2341, 0x2A03) and p.pid in (1, 0x43)]
    return boards[0] if len(boards) == 1 else None


def protect(value, decode=False):
    """Windows DPAPI ties stored app passwords to the logged-in Windows user."""
    if not value:
        return ''
    if os.name != 'nt':
        raise ValueError("Use local.toml to configure mail outside Windows")

    class Blob(ctypes.Structure):
        _fields_ = [('size', ctypes.c_uint32), ('data', ctypes.c_void_p)]

    raw = bytes.fromhex(value) if decode else value.encode()
    buf = ctypes.create_string_buffer(raw)
    src, dst = Blob(len(raw), ctypes.addressof(buf)), Blob()
    api = ctypes.windll.crypt32
    crypt = api.CryptUnprotectData if decode else api.CryptProtectData
    if not crypt(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
        raise ValueError('Windows credential storage failed. Re-enter your app password.')
    try:
        result = ctypes.string_at(dst.data, dst.size)
        return result.decode() if decode else result.hex()
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.data))


class Settings:
    def __init__(self, path, defaults=None):
        self.path = Path(path)
        defaults = defaults or {}
        saved = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.limit = saved.get('limit', defaults.get('limit'))
        self.jump = saved.get('jump', defaults.get('jump'))
        self.port = saved.get('port', 'auto')
        self.ready = False
        self.mail = defaults.get('mail') or {}
        self.enabled = saved.get('email', bool(self.mail))
        self.cipher = saved.get('cipher', '')
        self.mail_error = ''
        if self.cipher:
            try:
                self.mail = dict(user=saved['user'], recipient=saved['recipient'],
                                 password=protect(self.cipher, True), server='smtp.gmail.com')
            except (KeyError, ValueError, OSError):
                self.enabled = False
                self.mail_error = 'Re-enter password'
                self.mail = {}
                self.cipher = ''

    def public(self):
        return dict(port=self.port, user=self.mail.get('user',''),
                    recipient=self.mail.get('recipient',''), email=self.enabled,
                    saved=bool(self.mail.get('password')),limit=self.limit,
                    jump=self.jump, ready=self.ready)

    def update(self, body):
        limit, jump = body.get('limit'), body.get('jump')
        ready = body.get('ready') is True
        port = body.get('port','auto')
        if port not in ('auto',self.port) and port not in [p.device for p in devices()]:
            raise ValueError('Choose an available USB port.')
        validate_rules(limit, jump)
        if ready and not (limit and jump):
            raise ValueError('Set both rules between 1 and 1023 before arming alerts.')
        enabled = body.get('email') is True
        mail, cipher = self.mail, self.cipher
        if enabled:
            sender, recipient = body.get('user',''), body.get('recipient','')
            if not all(re.fullmatch(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-zA-Z]{2,}', v)
                       for v in (sender,recipient)):
                raise ValueError('Check both email addresses.')
            password = body.get('password','').strip()
            if password:
                cipher = protect(password)
                mail = dict(user=sender,recipient=recipient,password=password,server='smtp.gmail.com')
            elif not mail.get('password') or sender != mail.get('user'):
                raise ValueError('Enter a Gmail app password for this sender.')
            elif not cipher and recipient != mail.get('recipient'):
                raise ValueError('Update the recipient in local.toml.')
            else:
                mail = dict(mail,recipient=recipient)
        data = dict(limit=limit, jump=jump, port=port, email=enabled,
                    user=mail.get('user'),recipient=mail.get('recipient'),cipher=cipher)
        self.path.parent.mkdir(exist_ok=True)
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data))
        tmp.replace(self.path)
        self.limit, self.jump, self.port, self.ready = limit, jump, port, ready
        self.enabled, self.mail, self.cipher = enabled, mail, cipher
        self.mail_error = ''
