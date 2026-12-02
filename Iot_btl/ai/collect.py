"""Capture fresh observations and an operator-supplied reference label."""
import argparse
import csv
import json
import time
from pathlib import Path
from urllib.request import urlopen

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("label",choices=["normal","warm","humid"])
    p.add_argument("csv",type=Path)
    p.add_argument("--url",default="http://127.0.0.1:8080")
    p.add_argument("--count",type=int,default=25)
    a=p.parse_args()
    fresh = not a.csv.exists() or a.csv.stat().st_size == 0
    with a.csv.open("a",newline="") as file:
        writer=csv.writer(file)
        if fresh:
            writer.writerow(["timestamp","temperature","humidity","label"])
        last, count = None, 0
        while count<a.count:
            with urlopen(a.url+"/api/state",timeout=3) as response:
                state=json.load(response)
            row=state["sample"]
            if state["sensor_online"] and row["id"]!=last:
                writer.writerow([row["ts"],row["temperature"],row["humidity"],a.label])
                file.flush()
                last=row["id"]
                count+=1
            time.sleep(1)
