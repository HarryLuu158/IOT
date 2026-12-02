"""CoreIOT gateway MQTT protocol. PUBACK gates deletion of each persistent message."""
import json
import logging
import os
import threading

from .store import SENSOR, FAN


def answer_rpc(store, request):
    if request.get("device") != FAN:
        return {"error": "unknown device"}
    data = request.get("data", {})
    if data.get("method") == "getMode":
        return {"mode": store.snapshot()["mode"]}
    if data.get("method") != "setMode" or not isinstance(data.get("params"), dict):
        return {"error": "expected setMode with an object containing mode"}
    try:
        return store.set_mode(data["params"].get("mode"))
    except ValueError as err:
        return {"error": str(err)}


class Bridge:
    def __init__(self, store):
        import paho.mqtt.client as mqtt
        self.store = store
        self.ready = threading.Event()
        self.stop = threading.Event()
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.username_pw_set(os.environ["COREIOT_TOKEN"])
        secure = os.getenv("COREIOT_TLS","1") == "1"
        if secure:
            self.client.tls_set(ca_certs=os.getenv("COREIOT_CA") or None)
        self.client.on_connect = self.connected
        self.client.on_disconnect = lambda *_: self.ready.clear()
        self.client.on_message = self.received
        self.client.connect_async(os.getenv("COREIOT_HOST","app.coreiot.io"),
                                  int(os.getenv("COREIOT_PORT", "8883" if secure else "1883")))
        self.client.reconnect_delay_set(1, 30)
        self.client.loop_start()
        self.thread = threading.Thread(target=self.pump,daemon=True)
        self.thread.start()

    def connected(self, client, userdata, flags, reason, properties):
        if reason.is_failure:
            logging.error("CoreIOT refused connection: %s", reason)
            return
        client.subscribe("v1/gateway/rpc", qos=1)
        for name in (SENSOR,FAN):
            client.publish("v1/gateway/connect", json.dumps({"device":name,"type":"Cabinet"}),qos=1)
        self.ready.set()

    def received(self, client, userdata, msg):
        try:
            req = json.loads(msg.payload)
            if isinstance(req, dict) and "id" in req:
                return  # Some brokers echo our own response on the shared RPC topic.
            response = {"device":req["device"], "id":req["data"]["id"], "data":answer_rpc(self.store,req)}
            client.publish("v1/gateway/rpc",json.dumps(response),qos=1)
        except (ValueError, KeyError, TypeError, AttributeError) as err:
            logging.warning("Invalid gateway RPC: %s",err)

    def pump(self):
        while not self.stop.is_set():
            if not self.ready.wait(.3):
                continue
            row = self.store.next_message()
            if row is None:
                self.stop.wait(.2)
                continue
            try:
                info = self.client.publish(row["topic"],row["payload"],qos=1)
                info.wait_for_publish(timeout=5)
                if info.is_published():
                    self.store.delivered(row["id"])
            except (ValueError, RuntimeError) as err:
                logging.warning("MQTT delivery deferred: %s",err)
                self.stop.wait(1)

    def close(self):
        self.stop.set()
        self.thread.join()
        if self.ready.is_set():
            for name in (SENSOR,FAN):
                self.client.publish("v1/gateway/disconnect",json.dumps({"device":name}),qos=1)
        self.client.disconnect()
        self.client.loop_stop()
