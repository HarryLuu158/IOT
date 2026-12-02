import json
import math
import sqlite3
import threading
import time
from contextlib import contextmanager

from .forecast import forecast

SENSOR, FAN = "Cabinet-Sensor", "Cabinet-Fan"
MODES = ("auto", "on", "off")


class Cabinet:
    def __init__(self, filename, cloud=False, clock=time.time):
        self.clock, self.cloud = clock, cloud
        self.lock = threading.RLock()
        self.db = sqlite3.connect(filename, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS samples(id INTEGER PRIMARY KEY, ts REAL, temperature REAL, humidity REAL, condition TEXT);
            CREATE TABLE IF NOT EXISTS predictions(sample_id INTEGER PRIMARY KEY, predicted REAL, warning INTEGER);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ts REAL, message TEXT);
            CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY, mode TEXT, hot INTEGER, fan INTEGER, fan_ts REAL);
            INSERT OR IGNORE INTO state VALUES (1,'auto',0,NULL,NULL);
            CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY, topic TEXT, payload TEXT);
        """)

    @contextmanager
    def transaction(self):
        with self.lock, self.db:
            yield self.db

    def event(self, db, now, message):
        db.execute("INSERT INTO events(ts,message) VALUES (?,?)", (now,message))

    def queue(self, db, name, now, values):
        if self.cloud:
            payload = {name: [{"ts": round(now*1000), "values": values}]}
            db.execute("INSERT INTO outbox(topic,payload) VALUES (?,?)",
                       ("v1/gateway/telemetry", json.dumps(payload)))

    def sample(self, data):
        t, h, condition = (data.get(k) for k in ("temperature", "humidity", "condition"))
        if any(type(x) not in (float,int) or not math.isfinite(x) for x in (t,h)):
            raise ValueError("temperature and humidity must be finite numbers")
        if not -45 <= t <= 130 or not 0 <= h <= 100 or condition not in ("normal","warm","humid"):
            raise ValueError("measurement or condition outside range")
        now = self.clock()
        with self.transaction() as db:
            hot = bool(db.execute("SELECT hot FROM state").fetchone()[0])
            new_hot = t > 32 if hot else t >= 35
            sample_id = db.execute("INSERT INTO samples(ts,temperature,humidity,condition) VALUES (?,?,?,?)", (now,t,h,condition)).lastrowid
            if new_hot != hot:
                self.event(db, now, ("Nhiệt độ cao" if new_hot else "Nhiệt độ đã hạ") + f" · {t:.1f} °C")
                db.execute("UPDATE state SET hot=?", (new_hot,))
            recent = db.execute("SELECT ts,temperature FROM samples WHERE ts>=? ORDER BY id DESC LIMIT 32", (now-60,)).fetchall()[::-1]
            predicted = forecast(recent)
            warning = predicted is not None and predicted >= 35 and t < 35
            previous = db.execute("SELECT warning FROM predictions ORDER BY sample_id DESC LIMIT 1").fetchone()
            if warning and not (previous and previous[0]):
                self.event(db, now, "Dự báo vượt 35 °C trong 10 giây")
            db.execute("INSERT INTO predictions VALUES (?,?,?)", (sample_id,predicted,warning))
            values = dict(temperature=t, humidity=h, condition=condition, hot=new_hot, forecastWarning=warning)
            if predicted is not None:
                values["forecast10s"] = predicted
            self.queue(db, SENSOR, now, values)

    def set_mode(self, mode):
        if mode not in MODES:
            raise ValueError("mode must be auto, on or off")
        with self.transaction() as db:
            if db.execute("SELECT mode FROM state").fetchone()[0] != mode:
                db.execute("UPDATE state SET mode=?", (mode,))
                self.event(db, self.clock(), "Chế độ quạt · " + mode)
            self.queue(db, FAN, self.clock(), {"mode": mode})
        return {"accepted": True, "mode": mode}

    @staticmethod
    def desired(state, sample, now):
        if state["mode"] != "auto":
            return state["mode"] == "on"
        return sample is None or now - sample["ts"] >= 15 or bool(state["hot"])

    def heartbeat(self, actual):
        if type(actual) is not bool:
            raise ValueError("fan must be boolean")
        now = self.clock()
        with self.transaction() as db:
            state = db.execute("SELECT * FROM state").fetchone()
            latest = db.execute("SELECT ts FROM samples ORDER BY id DESC LIMIT 1").fetchone()
            if state["fan"] != actual:
                self.event(db, now, "Node xác nhận đầu ra " + ("bật" if actual else "tắt"))
            db.execute("UPDATE state SET fan=?,fan_ts=?", (actual,now))
            target = self.desired(state, latest, now)
            self.queue(db, FAN, now, {"fan": actual, "target": target, "mode": state["mode"]})
            return target

    def snapshot(self):
        now = self.clock()
        with self.transaction() as db:
            state = db.execute("SELECT * FROM state").fetchone()
            history = [dict(row) for row in db.execute("SELECT samples.*,predicted FROM samples LEFT JOIN predictions ON sample_id=id ORDER BY id DESC LIMIT 60")][::-1]
            sample = history[-1] if history else None
            return dict(now=now, sample=sample, history=history, mode=state["mode"], hot=bool(state["hot"]),
                        target=self.desired(state,sample,now), fan=None if state["fan"] is None else bool(state["fan"]),
                        sensor_online=bool(sample and now-sample["ts"]<15),
                        fan_online=state["fan_ts"] is not None and now-state["fan_ts"]<15,
                        events=[dict(r) for r in db.execute("SELECT * FROM events ORDER BY id DESC LIMIT 30")])

    def next_message(self):
        with self.transaction() as db:
            return db.execute("SELECT * FROM outbox ORDER BY id LIMIT 1").fetchone()

    def delivered(self, message_id):
        with self.transaction() as db:
            db.execute("DELETE FROM outbox WHERE id=?", (message_id,))
