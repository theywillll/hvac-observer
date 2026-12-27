# Local API and acquisition contract

The server binds **127.0.0.1 only**, port 8765 by default. It has no internet-facing authentication layer and no write API. All values use SI-like engineering units named in fields; time is normalized to UTC ISO 8601.

| Method and path | Response |
|---|---|
| GET `/api/status` | Live-projected `latest`, `current_live`, `stale`, `age_s`, `error`, `simulation`, `scenario` |
| GET `/api/history?limit=720` | Current session result list, chronological; limit clamped to 1…2000 |
| GET `/api/profiles` | Profile catalog with parameter citations and explicit unknowns |
| GET `/api/profile?manufacturer=...&model=...` | Case-insensitive exact identity match, or null |
| GET `/` | Dashboard; `/app.js` and `/style.css` served locally |
| POST anywhere | 405; no equipment control/remote ingestion endpoint |

Unknown paths return 404; invalid history limits return 400. The acquisition adapter calls the service in-process. SQLite writes and API reads use one application lock. JSON output rejects NaN/infinity. Unhandled acquisition exceptions stop the stream and show an error; last good data is marked stale after 15 wall-clock seconds.

Example input frame (other sensors omitted = null):

```json
{"ts":"2026-10-06T06:00:00Z","seq":12,"source":"hardware","stage":1,"return_c":25.0,"supply_c":15.0,"indoor_rh":52.0,"outdoor_c":32.0,"compressor_a":null,"blower_a":null,"filter_pa":42.0,"Y":true,"Y2":false,"W":false,"W2":false,"G":true,"OB":false,"R":true,"condensate":false,"defrost":false}
```

`seq` must increase during a session; restart service after device reset. `source` is `hardware`, `simulator` or `replay`; simulation is selected explicitly at service startup. Temperature fields are °C, currents A RMS, pressure Pa, power real W, voltage V RMS, vibration dynamic g RMS, airflow proxy dimensionless with 1.0 representing the commissioned reference. Thermostat fields are bool/null. Stage is integer 1 or 2. Unknown keys and booleans masquerading as numbers are rejected.

Numeric hardware currents now require the strict [current-quality schema](../firmware/current-wire.md).
Unavailable channels must be null with failure reasons. Legacy hardware frames
with no numeric current remain accepted; explicit simulator/replay examples can
keep legacy numbers. Quality metadata is retained in state/history payloads.
Do not configure server calibration for current fields when `current_quality`
is present: these measurements already declare MCU calibration ownership.
The current serializer is tested with synthetic fixtures but is not connected
to the environmental sketch or live sampling. Declared snapshot age alone does
not bound transport delay or how long a consumer displays the received value.

The UNO adapter now applies [bounded receipt/replay checks](../firmware/current-receiver.md):
896-byte ASCII snapshot text, duplicate/nonfinite JSON rejection, increasing
uint32 frame sequences and conservative request/receipt budgets for numeric
current windows. Session/policy/calibration changes require acquisition restart.
These checks assume the producer creates a fresh current snapshot during each
request; they do not cancel a hung RPC or expire later consumer/display copies.
The MCU sketch still publishes no current values. JSONL/Pi behavior is unchanged.

[Live current expiry](../firmware/current-live.md) now carries trusted process-local
UNO deadlines through ingestion/status. Expired/error currents become null;
`current_live` lists channel availability, reason and remaining microseconds.
Copied `latest` may mark `live_limited`, withhold derived diagnostics and retain
a float warning as last-observation context. `raw_values` is in history, not live
status. Reads never rewrite history or engine state. Numeric hardware currents
passed to `Application.ingest` need the receiver's non-JSON receipt context;
a generic JSONL dictionary cannot create a trusted host lease. Environment-only
hardware and explicit simulation/replay remain supported. Browser fetch/expiry
checks are not a hard real-time guarantee.

[Persistent current sessions](../firmware/current-sessions.md) now require any
nonnull UNO current session to match an independently reserved host ID. Paired
`--current-session-ledger` and `--current-session-authority` flags reserve from
an explicitly initialized dedicated local ledger. No ledger is auto-created or
reset. Without these flags, legacy environment-only/unconfigured data still
works; configured current data is rejected. The service does not yet configure
or negotiate an MCU current session. These are acquisition options, not an API
write endpoint or equipment controls.

Field status includes `unit_id`. On each result, `rule_blockers` maps each rule to a list of missing inputs or gates. An empty list means eligible for evaluation, including during persistence. No verified health assessment is implied. `health` with no alerts is `INSUFFICIENT_DATA` or `No active alerts`. Live projection can also report `Unknown`. Legacy `confidence` is null. `known_fraction` measures compressor coverage within the retained window, which restarts after gaps. When control monitoring is verified the R channel reports presence, absence or unknown. Missing frames are never interpreted as absence.

`latest` contains state, quality, measured values, active alerts, newly emitted alert events, feature metrics and gap flag. Each alert contains severity, timestamp, rule ID, categorical evidence type, evidence, explanation, possible causes, recommended next action, threshold provenance and anomaly score. Anomaly score is a normalized deviation (0…1), not fault probability.

`/api/history` is intentionally scoped to the active session, even though SQLite retains earlier sessions. Alert event rows log activations, while state payloads preserve the active alert set at each time. Acknowledgement/escalation/outbound messaging, user accounts and multi-installation routing are not implemented.
