# Two independent heat-pump trials

## Record history today

From the checkout root with Python 3.11+ (no new dependencies):

```sh
python -m scripts.field init
python -m scripts.field note A history "Reported symptom and approximate date. Cause unknown."
python -m scripts.field note B history "Separate report. Model not yet verified."
python -m scripts.field show A
python -m scripts.field show B
```

Initialization preserves existing journals and configuration. Each local folder under
`field-data/A` or `field-data/B` has a config and an append-only-by-convention JSONL journal.
These are ignored by Git, not encrypted or backed up. Keep names, addresses and serial numbers
out of public commits. Timestamp is entry time in UTC. Write the actual event time and zone
in each note. Supported kinds are history, symptom, service, reference, placement and repair.

Give each physical system a stable A or B label. Have a qualified technician confirm which
thermostat and ducts belong to which unit. Record model and equipment configuration separately.
Never copy one unit's calibration, operating limits or reference readings onto the other.

## Before any rooftop or equipment work

Get owner/site authorization. Leave roof access, isolation, disconnects, electrical tests,
refrigerant work, cabinet access, duct penetrations and installation to qualified personnel.
Do not repeatedly restart a failed machine, bypass protections or create faults. Follow
[hardware safety guidance](safety.md). A battery-powered thermostat display cannot prove control
voltage. A silent unit does not identify a fuse, transformer, board or compressor fault.

Ask for an as-found service report per unit with the technician's independently measured
supply/control status, thermostat demand, equipment response, fault indications, confirmed
cause or unresolved findings, repair and post-service operation. Record what was actually
measured, units, instrument, time, and who verified it. Keep pre-repair data out of training.
Neither unit is a known-good control. Do not operate an uncleared system for a test.

## Bench first

Use a separate bench checkout or simulator database. Compare two co-located probes with
a reference, record offsets and swap positions. Verify unplugged probes report missing.
Check power-cycle recovery, timestamp order and a gap over 15 seconds. Test any isolated
control interface with independent instrumentation on a supervised bench before installation.
Power the logger independently of the monitored control supply. Loss of logger power or
communications is missing evidence. No alerts leave this machine.

## Log after approval

Edit the local config only with verified information. Leave O/B polarity null, R verification
false and station pressure null until measured. The stock UNO Q sketch disables controls and
float. Enabling a software flag cannot install or validate hardware. For an independently
qualified R channel, set r_input_verified true. A sustained explicit false for 30 s indicates
absent input or failed sensing path. A high independent float for 10 s is a separate warning.
Neither replaces factory safety devices. Missing defrost is unknown. Observation mode cannot
train or load baselines. It never infers a failed part.

Run on the corresponding device with the existing [adapter prerequisites](installation.md).
Each UNO command needs its own board and local Bridge environment. For one logger, stop
with Ctrl+C and move it between approved sessions, checking the unit label each time.

```sh
python -m scripts.field monitor A --source uno
python -m scripts.field monitor B --source uno
```

Local dashboards use http://127.0.0.1:8765 for A and http://127.0.0.1:8766 for B on
their respective hosts. Stop the default simulator first. No LAN access. Pi supports
temperature/RH only via `--source pi`. A separate hardware writer may use `--source jsonl`
with an initially empty live.jsonl in that unit's folder and fresh [API frames](api.md)
marked hardware. Append complete lines only. Never replay old samples or inject currents.
Archive the spool before restart. Unit identity rests on correct physical assignment.

Start with one service-cleared unit and one observed normal cycle. Record the technician's
mode, exact times of demand, airflow, supply/return response, auxiliary heat or defrost,
and shutdown independently. Log sensor locations and compare readings with reference probes.
Do not infer condition from temperatures alone. Repeat with B only after its own clearance.

```sh
python -m scripts.field export A
python -m scripts.field export B
```

Each export refreshes the local measurements.csv from all sessions in that unit's SQLite
database. Blank means missing. Keep a copy before moving the logger. Raw and calibrated
columns are separate. The local database includes the session configuration.

## Offline filter experiment

Use an independent airflow bench, never restrict a working heat pump. Prepare a CSV with
columns `run_id,group,airflow_l_s,filter_pa`. Each row is a distinct steady run. Use
`reference` for clean calibration at three or more different independently measured flows,
then `clean` and `restricted` for held-out, independently labeled runs. Randomize order.
Keep fixtures and filter types separate. Record instrument uncertainties. Include both
classes at comparable flows. Never derive reference airflow from the filter pressure.

Run `python -m scripts.filter_bench field-data/bench.csv`. It compares the 1.40 pressure
ratio against the median clean pressure and against a fitted clean power law at observed flow.
Both use the same in-range evaluation set. Check outside_range and TP/FP/TN/FN. The threshold
is experimental. A small sample or missing class cannot establish accuracy. This analysis
does not enable a live filter alarm.
