import json
import math
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError
import logging
from ai.train import predict


def simulate(url, key, stopped):
    model = json.loads((Path(__file__).resolve().parents[1]/"ai/model.json").read_text())
    def post(route, body):
        req = Request(url + route, json.dumps(body).encode(),
                      {"X-Node-Key":key, "Content-Type":"application/json"})
        with urlopen(req, timeout=3) as response:
            return response.read()
    tick, fan = 0, True
    while not stopped.is_set():
        try:
            if tick % 2 == 0:
                t = round(32 + 6*math.sin(tick*math.pi/18),2)
                h = round(60 - 13*math.sin(tick*math.pi/18),2)
                post("/api/sensor",dict(temperature=t,humidity=h,condition=predict(model,t,h)))
            fan = post("/api/fan", {"fan":fan}) == b"1"
            tick += 1
        except (OSError, URLError) as err:
            logging.warning("Simulator: %s", err)
        stopped.wait(1)
