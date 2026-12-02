"""Run a private loopback gateway and time complete HTTP transactions."""
import csv
import json
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from http.server import ThreadingHTTPServer
from gateway.__main__ import handler
from gateway.store import Cabinet


def measure():
    with tempfile.TemporaryDirectory() as tmp:
        store=Cabinet(Path(tmp)/"bench.db")
        with ThreadingHTTPServer(("127.0.0.1",0),handler(store,"bench",False,None)) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            def call(path,body=None,key="bench"):
                req=Request(f"http://127.0.0.1:{server.server_port}/api/{path}",
                            None if body is None else json.dumps(body).encode(),
                            {"Content-Type":"application/json","X-Node-Key":key})
                with urlopen(req,timeout=3) as r:
                    return json.loads(r.read())
            try:
                try:
                    call("mode",{"mode":"off"},"wrong")
                except HTTPError as err:
                    assert err.code==403
                else:
                    raise AssertionError("bad key accepted")
                writer=csv.writer(sys.stdout)
                writer.writerow(["trial","sensor_to_state_ms","mode_to_confirmed_state_ms"])
                fan=False
                for i in range(30):
                    t=30 + i/20
                    start=time.perf_counter()
                    call("sensor",dict(temperature=t,humidity=55,condition="normal"))
                    assert call("state")["sample"]["temperature"]==t
                    sample_ms=(time.perf_counter()-start)*1000
                    start=time.perf_counter()
                    call("mode",{"mode":"off" if fan else "on"})
                    target=bool(call("fan",{"fan":fan}))
                    assert target!=fan
                    call("fan",{"fan":target})
                    assert call("state")["fan"]==target
                    fan=target
                    writer.writerow([i+1,round(sample_ms,3),round((time.perf_counter()-start)*1000,3)])
            finally:
                server.shutdown()
                thread.join()
        store.db.close()

if __name__=="__main__":
    measure()
