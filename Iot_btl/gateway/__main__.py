import argparse
import hmac
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .store import Cabinet
from .cloud import Bridge
from .demo import simulate


def handler(store, key, demo, bridge):
    page = Path(__file__).with_name("dashboard.html").read_bytes()
    class HTTP(BaseHTTPRequestHandler):
        def reply(self, status, data, content="application/json"):
            blob = data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type",content+"; charset=utf-8")
            self.send_header("Content-Length",str(len(blob)))
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            self.wfile.write(blob)

        def do_GET(self):
            if self.path == "/":
                return self.reply(200,page,"text/html")
            if self.path == "/api/state":
                return self.reply(200,dict(store.snapshot(), demo=demo,
                    cloud=("online" if bridge.ready.is_set() else "waiting") if bridge else "off"))
            self.reply(404, {"error":"unknown route"})

        def do_POST(self):
            if self.path not in ("/api/mode","/api/sensor","/api/fan"):
                return self.reply(404, {"error":"unknown route"})
            if not hmac.compare_digest(self.headers.get("X-Node-Key","").encode(), key.encode()):
                return self.reply(403, {"error":"invalid key"})
            try:
                n = int(self.headers.get("Content-Length","0"))
                if not 0 < n <= 4096:
                    raise ValueError("invalid payload length")
                data = json.loads(self.rfile.read(n))
                if not isinstance(data, dict):
                    raise ValueError("expected JSON object")
                if self.path == "/api/mode":
                    self.reply(200,store.set_mode(data.get("mode")))
                elif self.path == "/api/sensor":
                    store.sample(data)
                    self.reply(200,{"accepted":True})
                else:
                    self.reply(200,b"1" if store.heartbeat(data.get("fan")) else b"0","text/plain")
            except (ValueError, TypeError, OverflowError) as err:
                self.reply(400,{"error":str(err)})
        def log_message(self, fmt, *args):
            if len(args)>1 and str(args[1]).startswith(("4","5")):
                super().log_message(fmt,*args)
    return HTTP


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo",action="store_true")
    parser.add_argument("--cloud",action="store_true")
    parser.add_argument("--host",default="127.0.0.1")
    parser.add_argument("--port",type=int,default=8080)
    parser.add_argument("--db",type=Path)
    a = parser.parse_args()
    key = os.getenv("NODE_KEY")
    if not key:
        if a.demo and a.host=="127.0.0.1":
            key = "demo"
        else:
            parser.error("Set NODE_KEY for physical devices or LAN access")
    if a.cloud and not os.getenv("COREIOT_TOKEN"):
        parser.error("Set COREIOT_TOKEN")
    db = a.db or Path("data/demo.sqlite3" if a.demo else "data/cabinet.sqlite3")
    db.parent.mkdir(parents=True,exist_ok=True)
    store = Cabinet(db,cloud=a.cloud)
    bridge = Bridge(store) if a.cloud else None
    stopped=threading.Event()
    with ThreadingHTTPServer((a.host,a.port),handler(store,key,a.demo,bridge)) as server:
        if a.demo:
            addr = "127.0.0.1" if a.host=="0.0.0.0" else a.host
            threading.Thread(target=simulate,args=(f"http://{addr}:{server.server_port}",key,stopped),daemon=True).start()
        print(f"Gateway http://{a.host}:{server.server_port}  |  {'simulation' if a.demo else 'hardware'}  |  {db}",flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stopped.set()
            if bridge:
                bridge.close()


if __name__ == "__main__":
    main()
