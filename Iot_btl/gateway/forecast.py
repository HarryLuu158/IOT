"""Fit a linear trend to the last minute and extrapolate the next 10 seconds."""
import statistics


def forecast(rows):
    if len(rows) < 4 or rows[-1]["ts"] - rows[0]["ts"] < 6:
        return None
    # A sensor outage breaks the observed trend.
    if any(b["ts"] - a["ts"] >= 15 for a,b in zip(rows, rows[1:])):
        return None
    times = [r["ts"] - rows[-1]["ts"] for r in rows]
    temps = [r["temperature"] for r in rows]
    x, y = statistics.mean(times), statistics.mean(temps)
    slope = sum((t-x)*(v-y) for t,v in zip(times,temps)) / sum((t-x)**2 for t in times)
    return round(y + slope*(10-x),2)
