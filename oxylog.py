"""Local capture. Values are raw ADC counts, timestamps are UTC epoch seconds."""
import re
import sqlite3
import statistics
from collections import deque
from threading import RLock

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=FULL;
CREATE TABLE IF NOT EXISTS progress (name TEXT PRIMARY KEY, last_id INTEGER);
INSERT OR IGNORE INTO progress VALUES('sync',0);
CREATE TABLE IF NOT EXISTS device (key TEXT);
INSERT INTO device SELECT lower(hex(randomblob(16))) WHERE NOT EXISTS(SELECT 1 FROM device);
CREATE TABLE IF NOT EXISTS samples (
  id INTEGER PRIMARY KEY, t REAL NOT NULL, value INTEGER NOT NULL, gap INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sample_time ON samples(t);
CREATE TABLE IF NOT EXISTS incidents (
  id INTEGER PRIMARY KEY, start REAL, end REAL, peak INTEGER, reason TEXT,
  reference REAL, mail TEXT, dirty INTEGER DEFAULT 1
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open ON incidents((1)) WHERE end IS NULL;
"""


def validate_rules(limit, jump):
    if any(v is not None and (type(v) is not int or not 1 <= v <= 1023)
           for v in (limit, jump)):
        raise ValueError("Use whole numbers from 1 to 1023 for alert settings.")


class Unconfirmed(Exception):
    """The remote host may already have accepted this message."""


class Monitor:
    def __init__(self, path, limit=None, jump=None, ready=False):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        if 'delayed' not in {r[1] for r in self.db.execute('PRAGMA table_info(incidents)')}:
            self.db.execute('ALTER TABLE incidents ADD COLUMN delayed INTEGER DEFAULT 0')
        self.lock = RLock()
        self.history = deque(maxlen=5)
        self.ready = False
        self.limit = self.jump = None
        self.configure(limit, jump, ready)
        self.disconnect()

    def close(self):
        self.db.close()

    def configure(self, limit, jump, ready=None):
        validate_rules(limit, jump)
        with self.lock:
            ready = self.ready if ready is None else ready
            if (self.limit, self.jump, self.ready) == (limit, jump, ready):
                return
            self.limit, self.jump, self.ready = limit, jump, ready
            self.history.clear()
            self.lows = 0

    def disconnect(self):
        with self.lock:
            self.history.clear()
            self.last = None
            self.lows = 0

    def receive(self, line, now):
        match = re.fullmatch(r'([0-9]{1,10}),([0-9]{1,4})', line.rstrip('\r\n'))
        if not match:
            return False
        seq, value = map(int, match.groups())
        if value > 1023 or seq > 4294967295:
            return False
        with self.lock, self.db:
            if self.last and self.last[0] == seq and now - self.last[1] < 3:
                return False
            gap = (self.last is None or seq != self.last[0] + 1
                   or not 0 < now - self.last[1] <= 2.5)
            if gap:
                self.disconnect()
            self.db.execute("INSERT INTO samples(t,value,gap) VALUES(?,?,?)", (now, value, gap))
            if self.ready and self.limit and self.jump:
                self._evaluate(value, now)
            self.history.append(value)
            self.last = seq, now
            return True

    def _evaluate(self, value, now):
        active = self.db.execute("SELECT * FROM incidents WHERE end IS NULL").fetchone()
        base = active['reference'] if active else (
            statistics.median(self.history) if len(self.history) == 5 else None)
        high = value >= self.limit
        spike = base is not None and value - base >= self.jump
        if active:
            self.lows = 0 if high or spike else self.lows + 1
            if self.lows >= 5 or value > active['peak']:
                self.db.execute("UPDATE incidents SET peak=max(peak,?),end=?,dirty=1 WHERE id=?",
                                (value, now if self.lows >= 5 else None, active['id']))
            if self.lows >= 5:
                self.lows = 0
        elif high or spike:
            reason = 'Limit + spike' if high and spike else 'Limit' if high else 'Spike'
            self.db.execute("""INSERT INTO incidents(start, peak, reason, reference, mail)
                               VALUES(?,?,?,?,'Pending')""", (now, value, reason, base))

    def snapshot(self):
        with self.lock:
            readings = self.db.execute(
                "SELECT t,value,gap FROM samples ORDER BY id DESC LIMIT 900").fetchall()
            events = self.db.execute(
                "SELECT id,start,end,peak,reason,mail FROM incidents ORDER BY id DESC LIMIT 200")
            return dict(samples=[dict(s) for s in reversed(readings)],
                        events=[dict(e) for e in events], limit=self.limit, jump=self.jump,
                        ready=bool(self.ready and self.limit and self.jump))

    def _mark(self, key, status):
        with self.lock, self.db:
            self.db.execute('UPDATE incidents SET mail=?, dirty=1 WHERE id=?', (status, key))

    def deliver(self, send):
        # A failed attempt before DATA is safe to retry, even after a restart.
        with self.lock, self.db:
            event = self.db.execute(
                "SELECT * FROM incidents WHERE mail='Pending' ORDER BY id LIMIT 1").fetchone()
            if event is None:
                return False
            self.db.execute('UPDATE incidents SET delayed=1 WHERE id=?', (event['id'],))

        def claim():
            with self.lock, self.db:
                changed = self.db.execute("""UPDATE incidents SET mail='Unconfirmed', dirty=1
                                           WHERE id=? AND mail='Pending'""", (event['id'],))
                if not changed.rowcount:
                    raise Unconfirmed()

        try:
            send(dict(event), claim)
        except Unconfirmed:
            raise
        except Exception:
            self._mark(event['id'], 'Pending')
            raise
        self._mark(event['id'], 'Accepted')
        return True

    def changes(self):
        with self.lock:
            return self.db.execute('SELECT 1 FROM incidents WHERE dirty=1 LIMIT 1').fetchone()

    def sync(self, now, upload):
        # Closed UTC buckets only. Never hold the acquisition lock during network I/O.
        with self.lock:
            device = self.db.execute('SELECT key FROM device').fetchone()[0]
            # Only advance over a contiguous prefix, even if the PC clock moved backwards.
            cursor = self.db.execute("SELECT last_id FROM progress WHERE name='sync'").fetchone()[0]
            cutoff = self.db.execute("SELECT min(id) FROM samples WHERE id>? AND t>=?",
                                     (cursor, int(now//10)*10)).fetchone()[0]
            rows = self.db.execute("""
                SELECT max(id) AS last_id, max(t) AS t, min(value) AS low, max(value) AS high,
                       max(gap) AS gap, count(*) AS n, cast(t/10 AS integer) AS bucket
                FROM samples WHERE id > ? AND id < ?
                GROUP BY bucket ORDER BY last_id LIMIT 500
            """, (cursor, cutoff or 9223372036854775807)).fetchall()
            samples = []
            for r in rows:
                value = self.db.execute("SELECT value FROM samples WHERE id=?", (r['last_id'],)).fetchone()[0]
                samples.append(dict(r, value=value))
            changes = [dict(r) for r in self.db.execute(
                "SELECT id,start,end,reason,peak,mail FROM incidents WHERE dirty=1 LIMIT 200")]
            batch = dict(device=device, samples=samples, events=changes, limit=self.limit,
                         jump=self.jump, ready=bool(self.ready and self.limit and self.jump))
        if samples or changes:
            upload(batch)
            with self.lock, self.db:
                if samples:
                    self.db.execute("UPDATE progress SET last_id=? WHERE name='sync'",
                                    (samples[-1]['last_id'],))
                for e in changes:
                    self.db.execute("""UPDATE incidents SET dirty=0
                        WHERE id=:id AND peak=:peak AND end IS :end AND mail=:mail""", e)
        return len(samples) == 500 or len(changes) == 200
