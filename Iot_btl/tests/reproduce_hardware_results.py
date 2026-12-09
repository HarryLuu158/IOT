"""Recompute the hardware-session results in the report (Table 4.1 rows 4-8,
Section 3.5 live TinyML labels, Section 4.3 outage figures and Figure 4.1).

Input: evidence/hardware-session-2026-12-08/{samples,events,outbox_at_end}.csv,
exported from the gateway SQLite log (data/cabinet.sqlite3) of 8 December 2026.
Only the Python standard library is needed; matplotlib is optional (Figure 4.1).

Run from the project folder:
    python tests/reproduce_hardware_results.py
    python tests/reproduce_hardware_results.py --figure fig4_1.png
"""
import argparse
import csv
import statistics as st
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "evidence" / "hardware-session-2026-12-08"
UTC7 = timezone(timedelta(hours=7))


def load(name):
    with open(DATA / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def summary(values):
    return f"n={len(values)} mean={st.mean(values):.2f} min={min(values):.2f} max={max(values):.2f}"


def first_after(events, i, wanted, stop_prefix):
    """Delay from event i to the next event of type `wanted`, unless a newer
    event starting with `stop_prefix` (a newer request) comes first."""
    t0 = events[i]["t"]
    for e in events[i + 1:]:
        if e["event_type"] == wanted:
            return e["t"] - t0
        if stop_prefix and e["event_type"].startswith(stop_prefix):
            return None
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--figure", help="write Figure 4.1 to this PNG file (needs matplotlib)")
    args = ap.parse_args()

    samples = load("samples.csv")
    events = load("events.csv")
    outbox = load("outbox_at_end.csv")
    for s in samples:
        s["t"] = float(s["ts_unix"])
        s["temp"] = float(s["temperature_c"])
        s["rh"] = float(s["humidity_rh"])
        s["pred"] = float(s["forecast10s_c"]) if s["forecast10s_c"] else None
        s["warn"] = s["forecast_warning"] == "1"
    for e in events:
        e["t"] = float(e["ts_unix"])
    clock = lambda t: datetime.fromtimestamp(t, UTC7).strftime("%H:%M:%S")

    print(f"Session: {clock(samples[0]['t'])}-{clock(samples[-1]['t'])} (UTC+7), "
          f"{len(samples)} samples, {len(events)} events")

    # Row 4: mode command -> fan node confirms the requested output
    lat = []
    for i, e in enumerate(events):
        if e["event_type"] in ("mode_on", "mode_off"):
            want = "fan_confirmed_" + e["event_type"][5:]
            d = first_after(events, i, want, "mode_")
            if d is not None:
                lat.append(d)
    print("Row 4  mode command -> confirmed fan output (s):", summary(lat))

    # Row 5: threshold crossing -> confirmed output
    th = []
    for i, e in enumerate(events):
        if e["event_type"] in ("threshold_high", "threshold_recovered"):
            want = "fan_confirmed_on" if e["event_type"] == "threshold_high" else "fan_confirmed_off"
            d = first_after(events, i, want, None)
            if d is not None:
                th.append(d)
    print("Row 5  threshold crossing -> confirmed output (s):", summary(th))

    # Row 6: switching points (temperature written in the event message)
    num = lambda m: float(m.split("·")[-1].replace("°C", "").strip()) if "·" in m else None
    on = [num(e["message_vi"]) for e in events if e["event_type"] == "threshold_high"]
    off = [num(e["message_vi"]) for e in events if e["event_type"] == "threshold_recovered"]
    print(f"Row 6  switching points: on {on} / off {off}")

    # Row 7: sampling interval
    gaps = [b["t"] - a["t"] for a, b in zip(samples, samples[1:])]
    print(f"Row 7  sampling interval: n={len(gaps)} median={st.median(gaps):.2f} s; "
          f"gaps > 8 s: {[(clock(a['t']), round(b['t'] - a['t'], 1)) for a, b in zip(samples, samples[1:]) if b['t'] - a['t'] > 8]}")

    # Row 8: forecast error against the first sample 9.5-13 s later
    err = []
    for i, s in enumerate(samples):
        if s["pred"] is None:
            continue
        for later in samples[i + 1:]:
            dt = later["t"] - s["t"]
            if dt >= 9.5:
                if dt <= 13:
                    err.append(abs(s["pred"] - later["temp"]))
                break
    p90 = sorted(err)[int(0.9 * len(err))]
    print(f"Row 8  10-s forecast absolute error (degC): n={len(err)} mean={st.mean(err):.2f} "
          f"median={st.median(err):.2f} P90={p90:.2f}")

    warned = [s for s in samples if s["warn"]]
    print(f"Early warnings: {len(warned)} flagged samples, "
          f"{sum(e['event_type'] == 'forecast_warning' for e in events)} warning events; "
          f"readings when flagged: {[s['temp'] for s in warned]}")

    # Section 3.5: live TinyML labels
    for label in ("normal", "warm", "humid"):
        rows = [s for s in samples if s["tinyml_label"] == label]
        print(f"TinyML {label:6s}: {len(rows):3d} samples, "
              f"T {min(r['temp'] for r in rows):.1f}-{max(r['temp'] for r in rows):.1f} degC, "
              f"RH {min(r['rh'] for r in rows):.1f}-{max(r['rh'] for r in rows):.1f} %")

    # Section 4.3: Internet outage seen in the demo video (16:06:59 - 16:09:51)
    day = datetime.fromtimestamp(samples[0]["t"], UTC7).date()
    t_a = datetime(day.year, day.month, day.day, 16, 6, 59, tzinfo=UTC7).timestamp()
    t_b = datetime(day.year, day.month, day.day, 16, 9, 51, tzinfo=UTC7).timestamp()
    print(f"Samples stored during the outage window: {sum(t_a <= s['t'] <= t_b for s in samples)}; "
          f"outbox rows still pending at the end: {len(outbox)}")

    if args.figure:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import matplotlib.dates as md
        T = lambda t: datetime.fromtimestamp(t, UTC7).replace(tzinfo=None)
        fig, ax = plt.subplots(figsize=(11.2, 4.2), dpi=100)
        ax.plot([T(s["t"]) for s in samples], [s["temp"] for s in samples], color="#1f6f5c", lw=1.8, label="Measured temperature")
        pr = [s for s in samples if s["pred"] is not None]
        ax.plot([T(s["t"]) for s in pr], [s["pred"] for s in pr], color="#c8743a", lw=1, ls="--", label="10-s forecast (gateway)")
        ax.axhline(35, color="#b03a2e", lw=1, ls=":")
        ax.axhline(32, color="#2e5fb0", lw=1, ls=":")
        for e in events:
            if e["event_type"] == "threshold_high":
                ax.axvline(T(e["t"]), color="#b03a2e", alpha=0.25, lw=4)
            if e["event_type"] == "threshold_recovered":
                ax.axvline(T(e["t"]), color="#2e5fb0", alpha=0.25, lw=4)
        ax.xaxis.set_major_formatter(md.DateFormatter("%H:%M"))
        ax.set_xlabel("Time, 8 December 2026 (UTC+7)")
        ax.set_ylabel("°C")
        ax.legend(loc="upper left", frameon=False, fontsize=9, ncol=2)
        fig.tight_layout()
        fig.savefig(args.figure)
        print("Figure written to", args.figure)


if __name__ == "__main__":
    main()
