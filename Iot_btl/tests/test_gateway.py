import json
import tempfile
import unittest
from pathlib import Path
from gateway.cloud import answer_rpc
from gateway.store import Cabinet, FAN
from ai.train import synthetic, train


class Controls(unittest.TestCase):
    def setUp(self):
        self.now = 1000
        self.s = Cabinet(":memory:",cloud=True,clock=lambda: self.now)
        self.addCleanup(self.s.db.close)

    def sample(self, t):
        self.s.sample({"temperature":t,"humidity":50,"condition":"normal"})

    def test_hysteresis_and_confirmation(self):
        for t,expected in [(34.99,False),(35,True),(34,True),(32,False)]:
            self.sample(t)
            self.assertEqual(self.s.heartbeat(False),expected)
            self.assertIs(self.s.snapshot()["fan"],False)
            self.now += 5
        self.assertEqual(len([e for e in self.s.snapshot()["events"] if "Nhiệt độ" in e["message"]]),2)

    def test_fallback_and_recovery(self):
        self.assertTrue(self.s.heartbeat(False))
        self.sample(30)
        self.now += 15
        self.assertTrue(self.s.heartbeat(False))
        self.assertFalse(self.s.snapshot()["sensor_online"])
        self.sample(30)
        self.assertFalse(self.s.heartbeat(True))

    def test_rpc(self):
        def command(device,method,params):
            return answer_rpc(self.s,dict(device=device,data=dict(id=2,method=method,params=params)))
        self.assertIn("error",command("other","setMode",{"mode":"off"}))
        self.assertIn("error",command(FAN,"setMode",{"mode":False}))
        self.assertTrue(command(FAN,"setMode",{"mode":"off"})["accepted"])
        self.assertFalse(self.s.heartbeat(True))
        self.assertEqual(command(FAN,"getMode",{}),{"mode":"off"})

    def test_invalid_sample_is_atomic(self):
        for t in (float("nan"),True,"31",400):
            with self.assertRaises(ValueError):
                self.sample(t)
        self.assertIsNone(self.s.next_message())
        self.assertFalse(self.s.snapshot()["history"])

    def test_prediction_and_cloud_payload(self):
        for t in [29,30,31,32]:
            self.sample(t)
            self.now += 2
        self.assertEqual(self.s.snapshot()["sample"]["predicted"],37)
        self.assertTrue(any("Dự báo" in r["message"] for r in self.s.snapshot()["events"]))
        for _ in range(3):
            self.s.delivered(self.s.next_message()["id"])
        msg=json.loads(self.s.next_message()["payload"])["Cabinet-Sensor"][0]
        self.assertEqual(msg["values"]["forecast10s"],37)
        self.assertTrue(msg["values"]["forecastWarning"])
        self.now+=20
        self.sample(31)
        self.assertIsNone(self.s.snapshot()["sample"]["predicted"])

    def test_restart_and_outbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"cabinet.db"
            s=Cabinet(path,cloud=True)
            s.set_mode("on")
            first=s.next_message()["id"]
            s.db.close()
            s=Cabinet(path,cloud=True)
            self.assertEqual(s.snapshot()["mode"],"on")
            self.assertEqual(s.next_message()["id"],first)
            s.delivered(first)
            self.assertIsNone(s.next_message())
            s.db.close()

    def test_training_reproducible(self):
        _,matrix=train(synthetic())
        self.assertEqual(sum(map(sum,matrix)),60)
        self.assertEqual(sum(r[i] for i,r in enumerate(matrix)),57)
