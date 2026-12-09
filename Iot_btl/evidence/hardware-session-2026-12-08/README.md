# Hardware session, 8 December 2026 (15:39–16:12, UTC+7)

Raw data behind Table 4.1 rows 4–8, Section 3.5 (live TinyML labels), Section 4.3 and Figure 4.1 of the report.
Exported from the gateway log `data/cabinet.sqlite3` (git-ignored). Only measurement tables were exported;
the file holds no keys, passwords, IP addresses or personal data.

| File | Rows | Content |
|---|---|---|
| `samples.csv` | 373 | One row per DHT20 sample received by the gateway |
| `events.csv` | 63 | Gateway event log (mode changes, confirmed fan output, threshold crossings, early warnings) |
| `outbox_at_end.csv` | 1 | Telemetry still waiting for CoreIOT when the session ended |

`samples.csv` columns: `sample_id`, `ts_unix` (gateway receive time, s), `time_utc7`, `temperature_c`, `humidity_rh`,
`tinyml_label` (computed on the sensor node), `forecast10s_c` (gateway forecast 10 s ahead; empty until enough history),
`forecast_warning` (1 = forecast ≥ 35 °C while the reading is below 35 °C).

`events.csv` columns: `event_id`, `ts_unix`, `time_utc7`, `event_type`, `message_vi` (text shown on the local dashboard).
Event types: `mode_on`, `mode_off`, `mode_auto`, `fan_confirmed_on`, `fan_confirmed_off`, `threshold_high`,
`threshold_recovered`, `forecast_warning`.

## Recompute the results

From the project folder (Python 3, standard library only; matplotlib optional for the figure):

```
python tests/reproduce_hardware_results.py
python tests/reproduce_hardware_results.py --figure fig4_1.png
```

Definitions used by the script:
- Row 4: time from a `mode_on`/`mode_off` event to the next `fan_confirmed_on`/`fan_confirmed_off` with the requested state, unless a newer mode event comes first.
- Row 5: time from `threshold_high`/`threshold_recovered` to the next confirmed `on`/`off`.
- Row 6: temperatures written in the threshold event messages.
- Row 7: median gap between consecutive samples.
- Row 8: |forecast − reading of the first sample 9.5–13 s later|; P90 = 90th value of the sorted errors.
- Outage window (Section 4.3): samples stored between 16:06:59 and 16:09:51, the Internet outage shown in the demo video.
