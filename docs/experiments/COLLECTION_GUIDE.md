# Data collection guide (home, one person)

Goal: the dataset the paper still needs (ROADMAP R1, R3, R4; `paper/README.md`, "What is still needed"):
10+ appliances, 30+ switch-ons each, 5+ days, 2 houses, ground truth from a smart plug (never from
the model or memory). The formal rules are in `DATASET_PROTOCOL.md`, `PILOT_PROTOCOL.md`,
`TEST_MATRIX.csv` and `METRICS.md`; this page is the practical version.

> Command lines were checked against `--help` of `tools/plug_logger.py`, `tools/match_events.py` and
> `experiments/refresh.py`. `tools/record.py` has no `--help`: its usage is `PORT SECONDS OUTFILE [--reset] [--raw]`.

## 1. What to buy

| Item | How many | Notes |
| --- | --- | --- |
| Energy-monitoring smart plug, Tasmota-flashed or Tasmota-compatible (e.g. Athom/Nous A1T/Blitzwolf SHP6 with Tasmota) | 5 per house (see section 8: the schedule needs 5 plug slots; with 3 you need about 17 sessions) | Needs a local HTTP API (`/cm?cmnd=Status%208`) so the PC can poll power every 1-2 s. Check the plug rating covers your heaviest appliance |
| Alternative: TP-Link Tapo P110 | same | No Tasmota. Use the app's energy history export (CSV, coarse, about 1 min), so it gives on/off truth and energy totals but weak timing. Fine for R4, poor for R3 |
| Extension lead with separate sockets | 1 per plug (or one 5-way lead plus plugs) | One appliance per plug; the board's clip-on CT goes around the lead feeding all plugs |
| Spare appliances | see section 3 | Borrow, do not buy |
| Notebook or the session sheet (section 5) | 1 | Paper is fine |

Why plugs: each appliance sits behind its own plug, so the plug log says exactly when each one was
on. The CT then sees the sum, like a real home.

## 2. Safety (read first)

- The clip-on CT goes around **one conductor only** (live or neutral, never both) of an appliance
  extension lead, or at a point a **qualified electrician approves** and fits.
- Never open the distribution board, never touch bare mains conductors, never modify wiring.
- Keep every plug and lead within its rating (sum of the appliances on one lead below the lead's
  rating, normally 10 A or 13 A). Heater plus hair dryer plus microwave on one lead is too much; split
  them over two leads or two wall sockets and put the CT on a lead that carries them all only if its
  rating allows it.
- Do not leave heaters, hair dryers or power tools running unattended. Keep sessions short.
- Do not run a flashing/serial/upload job while the CT is on mains; unplug the board from the PC when in doubt.

## 3. Appliances (at least 10)

The model knows 9 classes: Fan, HairDryer, Heater, IncandescentLamp, LEDLight, Microwave, Mixer,
PowerTool, VacuumCleaner. Pick at least 7 that map to them and **at least 3 that do not** (unknowns,
for E2 unknown rejection).

| Appliance | Class | Remark |
| --- | --- | --- |
| Desk/pedestal fan | Fan | |
| Hair dryer | HairDryer | Use both heat settings in different switch-ons |
| Room/fan heater | Heater | Short ON periods, 1-2 min |
| Incandescent bulb (or halogen) | IncandescentLamp | Hard to find; a lamp with a 40-60 W bulb |
| LED bulb or LED strip | LEDLight | Very small current; note rated watts |
| Microwave | Microwave | Run with a cup of water, 30-60 s |
| Hand mixer or blender | Mixer | |
| Drill or other power tool | PowerTool | Run unloaded, short bursts |
| Vacuum cleaner | VacuumCleaner | |
| Kettle | unknown (resistive, like Heater) | Not a class; good hard case |
| Rice cooker, iron, toaster, humidifier, TV, laptop charger, fridge, washing machine, AC | unknown | Take three or more that you have |

Do not cherry-pick. Write down the make, model and rated power of each in `data/local/appliances.csv`
(one row per **physical unit**: `fan` and `fan2` are two units; put the physical model in `model`, so
a second unit of the same model is visible). Per `DATASET_PROTOCOL.md`, membership is frozen by
household, then physical model, then unit, session and recording. Unknown families must be **disjoint
between tuning and final trials**: decide before collecting which unknown appliances (for example
kettle, iron) are tuning-only and which (for example toaster, rice cooker) are final-test-only, record
that in `notes`, and never switch an unknown between the two groups. Logs with a blank `house` must not
enter a household split, so always fill `house`.
Test each appliance at its normal setting first; repeat with a second setting if it has one.

## 4. Naming files

- Board log: the recorder does not choose a name; you give the output path:
  `data/local/logs/session_YYYYMMDD_HHMM_<house>.log`. Never edit logs.
- Plug logs: `plugs_YYYYMMDD_HHMM_<house>.csv`, in `data/local/plugs/`. Create the folders once: `mkdir data/local/plugs data/local/sheets`.
- Session sheet: copy `data/local/session_sheet_template.csv` to
  `data/local/sheets/sheet_YYYYMMDD_HHMM_<house>.csv`.
- House code: `A` (own home), `B` (second house). Appliance names: short and consistent
  (`kettle`, `hairdryer1`), same as the `appliance` column in `labels.csv`.

## 5. One session (30-45 min)

1. **Set up.** Plugs on the extension leads, appliances plugged in but switched off at the plug's
   own socket switch. CT clip around one conductor of the main lead. Board powered.
2. **Start the board recorder** with an explicit output path and a duration longer than the session
   (60 min session: 4200 s). `--reset` restarts the board so the zero calibration is clean; keep all
   appliances OFF for the first seconds:
   ```
   python tools/record.py COM12 4200 data/local/logs/session_20261101_1900_A.log --reset
   ```
   Leave about 30 s of quiet baseline. Note the wall-clock time.
3. **Start the plug logger** (one terminal):
   ```
   # --plug NAME=IP:APPLIANCE, repeatable; --interval seconds (default see --help); Ctrl+C stops
   python tools/plug_logger.py --plug kettle=192.168.1.21:kettle --plug fan=192.168.1.22:fan --out data/local/plugs/plugs_20261101_1900_A.csv
   ```
4. **Sync clocks.** `tools/record.py` sends the PC clock to the board (`time <unix>`), so the board `ts` is PC time, and the plug logger also uses the PC clock, so keep one PC for
   both. Then give a **sync pulse**: switch one appliance ON for 10 s, OFF, and write the exact times
   in the sheet's first row (action `sync`). This lets us check for offset later.
5. **Follow a randomised schedule.** Before the session, shuffle the order of the appliances and
   repeat blocks (a spreadsheet `RAND()` sort is enough). Each appliance gets **8 switch-ons** per
   session (see section 8 for the arithmetic). Rules:
   - at least **10 s between switches** (use a timer; 20-30 s is better)
   - each appliance ON at least 5 s, with a meaningful ON period (microwave 30 s, heater 60 s)
   - include **overlaps**: with 5 plugs, one plugged appliance (fan or LED) stays ON as the background
     load in half of the blocks while the other four are switched; sometimes switch two within 10-15 s.
     Unplugged loads (fridge, TV) are extra background: then do not use `--all-loads-plugged`
   - one switch per row in the sheet, written as it happens (time, appliance, ON/OFF, loads still ON)
6. **Write down anything unusual**: door opened, fridge compressor kicked in, power dip, you
   missed a switch time, a plug lost Wi-Fi. Notes are cheap; guessing later is not.
7. **Stop** the plug logger (Ctrl+C), then let the board recorder finish (or Ctrl+C). Check the board log contains `"type":"event"`
   lines. Do not unplug mid-recording.
8. **Same evening**: run the matcher and fill `sessions.csv` (sections 6 and 7).

## 6. Matching plug logs to board events

```
python tools/match_events.py --board data/local/logs/session_20261101_1900_A.log --plug-csv data/local/plugs/plugs_20261101_1900_A.csv --labels-out data/local/proposed_labels_20261101_1900.csv --report-out data/local/match_report_20261101_1900.json
```

Add `--all-loads-plugged` only if **every** load in the session was behind a plug (otherwise
unmatched events are not necessarily false detections). Read the report: matched events, missed
switches, board events with no plug explanation. A match rate far below 100 percent usually means a clock
offset or a plug that did not report. Copy only the rows you trust from `proposed_labels_*.csv` into
`data/local/labels.csv` with `label_source=smart_plug` and fill `other_loads_on`.
Check: `python tools/check_data.py`.

**Formal trial output.** `labels.csv` is the exploratory local format. For anything that goes into a
`nilm-trial-1` bundle, `DATASET_PROTOCOL.md` instead requires `truth.csv` with
`timestamp_s,event_type,appliance,appliance_instance,label_source,reference_w` (allowed sources:
`reference_meter`, `smart_plug`, `video`, `relay_logger`; `reference_w` from the plug's power right
after the transition) plus `capture.csv` and a hashed `manifest.json`. This guide produces the plug
CSV and `labels.csv`; converting to `truth.csv` is a later step, and this guide does **not** by itself
create a protocol-conformant bundle (home use, no independent reference meter or electrician sign-off,
no consent process: see `PILOT_PROTOCOL.md`). Report these recordings as local development data.

To regenerate the study tables after labels change (does not touch hardware):
```
python -m experiments.refresh experiments/runs/study-002
```
(Choose a new run directory for each refresh; do not overwrite `study-001`.)

## 7. Filling sessions.csv

One row per log file, following `data/README.md`. For these sessions also fill:

| Column | Value |
| --- | --- |
| `ground_truth` | `smart_plug` (one allowed value only; the checker rejects combinations such as `smart_plug+user_report`; mention unplugged loads in `notes`) |
| `location` | Room, e.g. `kitchen`, `bedroom`; one value per session |
| `house` | `A` or `B` (same codes as file names) |
| `appliances` | `;`-separated list of appliances switched |
| `notes` | Plug brand, circuit, whether `--all-loads-plugged` was used, anything unusual |

Leave unknown cells blank; do not guess.

## 8. Schedule (3 weeks)

Target: **30+ switch-ons per appliance**, **5+ different days**, 2 houses.

Arithmetic: 12 appliances (9 known-class + 3 unknown), 5 plug slots per session, **8 switch-ons per
appliance per session**. Each appliance
must appear in at least **4 sessions** (4 x 8 = 32). That is 12 x 4 = 48 appliance-sessions, i.e.
10 sessions of 5 appliances (50 slots; some appliances appear 5 times). Each session has about
5 x 8 = 40 switch-ons at 60-90 s each, so plan **60-75 min**. With only 3 plugs you would need about
16 such sessions, so buy 5 plugs.

**Rotation.** Number the appliances 1-12 and fill the 5 slots cyclically, continuing where the
previous session stopped:

| Session | Appliances |
| --- | --- |
| S1 | 1 2 3 4 5 |
| S2 | 6 7 8 9 10 |
| S3 | 11 12 1 2 3 |
| S4 | 4 5 6 7 8 |
| S5 | 9 10 11 12 1 |
| S6 | 2 3 4 5 6 |
| S7 | 7 8 9 10 11 |
| S8 | 12 1 2 3 4 |
| S9 | 5 6 7 8 9 |
| S10 | 10 11 12 1 2 |

Every appliance appears 4 or 5 times. Sessions S1-S6 run at house A on 5+ different days, S7-S10 at
house B; so 6 of the 12 appliances must be available at both houses (borrow where needed), else add
sessions. Appliances that cannot move between houses should use house-A sessions only: count their
switch-ons separately and add house-A sessions until they reach 30.

| Day | What |
| --- | --- |
| 1 (house A) | Setup, dry run with 2-3 appliances, check plug logger, match and see the report. Collect the few-shot **support** (section 9) |
| 2-9 (house A) | S1-S6 on different evenings, vary the background load |
| 10 | Review: count switch-ons per appliance (`labels.csv`), find gaps |
| 11-15 (house B) | S7-S10 on different days |
| 16-21 | Fill gaps; repeat any session that failed; do the energy test below |

**Energy test (R4)**: once, run a long session (1-2 h) with 3 appliances in normal use and record
plug kWh per appliance at start and end. This is the reference for per-appliance energy.

## 9. Few-shot protocol (E3)

- **Support**: from each appliance's **first** session label 3-5 switch-ons (from plug logs). Only these may be used
  as few-shot examples.
- **Query**: all later sessions (and the other house if house is the split). Never use later days' labels to adapt the model.
- Record in `notes` which session is support and which is query. Do not reorder after seeing results.

## 10. Checklist

Before a session:
- [ ] Plugs reachable (open `http://<ip>/` in a browser), within rating, appliances off
- [ ] CT on one conductor only, board powered, recorder running with quiet baseline
- [ ] Plug logger running; sync pulse written down
- [ ] Randomised schedule printed, timer ready, gaps at least 10 s

After a session:
- [ ] Both recorders stopped, files named as in section 4
- [ ] Sheet complete, odd events in notes
- [ ] `match_events` run, report read, trusted rows added to `labels.csv`
- [ ] Row added to `sessions.csv` (house, location, ground_truth)
- [ ] `python tools/check_data.py` passes
- [ ] Counts per appliance updated (goal 30+, 5+ days)
