# RealityScan_CLI — ROV Photogrammetry Pipeline for RealityScan 2.2

Processing pipeline for underwater ROV photogrammetry: extract and
georeference dive imagery, batch it, and drive **RealityScan 2.2**
(Epic Games, formerly RealityCapture) through its CLI to align images and
generate textured models.

## Guided workflow (start here)

Six steps take a dive from raw data to published models. Run every
command from the repository folder in a terminal (`cd /d` to it first).
Commands use `py -3.13`; on a machine without the `py` launcher use
`python` instead. `D:\dive` stands for your results folder.

Rule of thumb: **after every stage, run the verify step (Step 4).** An exit
code of 0 only says a program ended; verify counts what is actually on disk.

### Step 1 - Preflight: can RealityScan run here?

```
py -3.13 -m modules.rs_preflight --check
```

- Success: the last line reads `Result: OK (0 BLOCK, ...)`. WARN lines
  (for example "GUI reference export still outstanding") are notes and do
  not stop a run.
- Failure: a `[BLOCK]` line names the problem and the file to fix. Repair
  what can be repaired with `py -3.13 -m modules.rs_preflight --fix`, then
  run `--check` again. Exit 2 = blocked, 3 = RealityScan not found, 4 =
  the command was typed wrongly.

### Step 2 - Plan: describe the dive and choose the stages

Start `py -3.13 -m wildscan D:\dive` (the full-screen guide) or write a run charter
with `py -3.13 -m modules.run_charter --init`. To check a charter without
running anything:

```
py -3.13 -m wildscan.plan --charter <charter> --validate
```

- Success: the plan lists the stages in order and ends without an error.
- Failure: the message names the charter line that is wrong. Fix the
  charter and validate again; nothing has run yet.

### Step 3 - Run the stages

Either let WildScan run them, or run the processing chain by hand:

```
py -3.13 main.py
py -3.13 merge_zones.py --components_root D:\dive\aligned_components --images_root D:\dive\batched_images_by_zone --output D:\dive\merged
py -3.13 run_models.py --workspace D:\dive
```

- Success: each driver ends with a line saying what it finished; run_models
  prints `model N of M: c_000X: done after N min`.
- Failure: the log names the failing step and, for refusals, says
  "NOT started". Fix the cause and run the same command again: finished
  work is skipped (merge_zones resumes with `--resume true`; run_models
  skips models already done). Never stop a driver without checking whether
  RealityScan is still busy (Task Manager, or `RealityScan.exe -getStatus
  RS1`).

### Step 4 - Verify: did it work?

```
py -3.13 -m modules.verify --workspace D:\dive
```

Verdicts (the first line of the report) and exit codes:

| Verdict | Exit | Meaning | What to do |
|---|---|---|---|
| OK | 0 | Nothing is blocked and every required stage is done | Go on to Step 5 |
| INCOMPLETE | 1 | A required stage is missing or partial | Run that stage again; it resumes |
| BLOCKED | 2 | A silent failure was detected (mixed frames, wrong scale, zones that disagree) | Do not export. Read the BLOCKING lines |
| ABSENT | 3 | The folder does not exist | Check the path you typed |

An empty folder also prints OK (exit 0) but the report then says **NOTHING
STARTED**: that means the path is wrong or no stage has run yet, not that the
dive is processed. A `*` beside a stage means it is required for the verdict.
Add `--json` for machine-readable output.

### Step 5 - Export deliverables

```
py -3.13 modules/export_deliverables.py --project D:/dive/final_assembly/assembly/Assembly.rsproj --exports D:/dive/exports --names D:/dive/exports/components.names --crs epsg:32653 --flight-log D:/dive/flight_log_53N_UTM.txt
```

- Success: every component folder passes the export oracle (it proves the
  files match the preset and sit in the coordinate system you named).
- Failure: a `[BLOCK]` line names the folder. Format folders must be empty
  before an export: move the named folder aside (rename it), fix what the
  line says, then export again. Check the coordinate system (`--crs`) before
  you start: a wrong one is not caught until the oracle runs.

### Step 6 - Publish

Try a dry run first; it uploads nothing:

```
py -3.13 publish_batch.py --workspace D:\dive --prefix "NA167 H2075" --dry-run
py -3.13 publish_batch.py --workspace D:\dive --prefix "NA167 H2075"
```

- Success: the last line reads `Published N of N component(s)`; the asset
  links are in `D:\dive\publish_report.json`.
- Failure: the last line is an ERROR naming each component and destination
  that failed (`Published 2 of 3 ... FAILED: c_0000003 (Nira, exit 1)`); the
  lines above it say why. Fix the cause and run the same command again. If
  it says "Nothing to publish to", set `CESIUM_ION_TOKEN` and/or
  `NIRACLIENT_DIR`, or keep `--dry-run`.

### Glossary

| Term | Meaning |
|---|---|
| Workspace | The results folder for one dive (the `D:\dive` above) |
| Component | One connected piece of the aligned scene; it becomes one model |
| Instance | One running RealityScan, known by name (RS1, RS2); `*` means whichever single one is open |
| Oracle | A checker that reads the files on disk and says whether a result is right (`modules.verify`, `modules.export_oracle`) |
| Preflight | The read-only check, before every launch, that RealityScan's install and settings are usable |
| Relabel | Changing the zone name stored with an export (`modules.hemisphere_relabel`), never done unasked |
| Census | The stage-by-stage count of what exists on disk, which verify reports |

## Requirements

- Windows 10/11 (RealityScan is Windows-only; the data-prep scripts are
  Windows-oriented too)
- RealityScan 2.2 — the scripts auto-detect the executable under
  `C:\Program Files\Epic Games\RealityScan_2.2\` (and fall back to 2.1/2.0
  and `Capturing Reality` install folders). Override with the
  `RS_EXECUTABLE` environment variable or `"realityscan": {"executable": ...}`
  in `rs_settings.json`.
- Python 3.13 (`py -3.13`; 3.11+ works) with `inquirer`, `tqdm`, and the imaging/geo dependencies used
  by the individual modules. Python is needed by the hand-run `.bat`
  workflows too: each one passes the RealityScan preflight (see
  [The preflight gate](#the-preflight-gate---checked-before-every-launch))
  and stops with exit 5 rather than run unchecked when no interpreter
  answers. It tries `RS_PYTHON`, then `py -3`, then `python`; the gate
  itself needs only the standard library.
- One or more CUDA GPUs. RealityScan uses **all** GPUs by default; see
  [Multi-GPU](#multi-gpu) to pin instances to specific GPUs.

## Repository layout

| Path | Purpose |
|---|---|
| `main.py` | Interactive orchestrator: Extract Images → Georeference → Preprocess Images → Batch Directory → RealityScan Alignment (per-zone `AlignZone.bat`; `RS_MODULES`/`RS_NO_INTERACTIVE` env vars for non-interactive runs; a failed module stops the chain) |
| `wildscan/` | WildScan, the interactive TUI portal over the whole pipeline (`py -3.13 -m wildscan <workspace>`): session setup, resume-aware stage picking, parameter wizard, live run screen, pipeline census + final-components browser — always launching stages through the canonical drivers |
| `merge_zones.py` | Iterative component-merge driver: imports every per-zone component into a fresh scene and escalates mechanism/flags (georef merge → align+rematch → +High overlap) until the registration target is met; writes `merge_report.json` |
| `grow_zone.py` | Within-zone component growth driver: on a zone's ORIGINAL aligned scene, checkpointed global re-align → rigid `-mergeComponents` → per-component grow passes, each accepted or rolled back on the never-shrink invariant; writes `grow_report.json` |
| `run_models.py` | Models every final component of a workspace's assembly via `GenerateModel.bat`, scale-gated (metric-scale oracle per component) and smallest-first; resumable via `models_report.json` |
| `publish_batch.py` | Publishes every exported component (`exports/<comp>/obj`) to Cesium ion and/or Nira — whichever credentials are present — by driving the two publishers below; writes `publish_report.json` |
| `publish_cesium.py` | Uploads one mesh export (OBJ) to Cesium ion as a tiled 3D asset via ion's REST flow — the scripted equivalent of the GUI-only "Share to Cesium ion" button. Refuses an export it cannot place: local (coordinate type 0), Earth-centred (type 3), or in the wrong hemisphere of its UTM zone |
| `publish_nira.py` | Uploads one mesh export, and its LAS point cloud (`--pointcloud-dir`), to Nira through the official `niraclient` (Enterprise plan required), building the explicit typed file list Nira's docs recommend. Every sidecar goes through the export oracle first and any BLOCK refuses the upload: a mesh must be coordinate type 2, a point cloud type 1. No bypass flag |
| `finish_model.py` | Finishes a mesh that already exists in a RUNNING instance through `ModelToFinal.bat` (attach-only; see [Finishing a model](#finishing-a-model-in-a-running-instance)) |
| `run_decimate.py` | Decimates the components of a project loaded in a running instance to a triangle budget and exports one OBJ each - coordinate type 2 with `--crs`/`--flight-log`, type 0 with `--local-frame` - verified by the export oracle |
| `modules/rs_preflight.py` | The preflight gate every launch passes: checks (and by default repairs) what RealityScan will read before it runs. `python -m modules.rs_preflight --check` |
| `modules/export_oracle.py` | Verifies an export against the preset that produced it, from the `.rsInfo` sidecars RealityScan writes. `python -m modules.export_oracle <folder> --preset <xml> --crs epsg:NNNNN` |
| `modules/hemisphere_relabel.py` | The one sanctioned edit of an export's georeferencing labels (owner decision 2026-10-03, NA167 remedy (A)): relabels an export made under one hemisphere's twin of a UTM zone to the other, verified by the export oracle, recorded in `hemisphere_relabel.json` for a byte-identical `--undo`. `python -m modules.hemisphere_relabel <folder> --from epsg:32753 --to epsg:32653 --reason TEXT` |
| `modules/camera_registry.py` | Single source of truth for the four physical rig cameras (lens, calibration groups, XMP content, filename families) |
| `tools/geoall.py` | Standalone georeferencing (ROV nav CSV → RealityScan flight logs). The most up-to-date georeferencing implementation. |
| `tools/poses2flightlog.py` | Post-alignment: rewrite camera locations back to UTM from the computed poses (XMP sidecars), producing a refined flight log + per-image nav-error QC |
| `tools/decimator.py` | Copy a percentage of images to a new folder (dataset thinning; interactive only - it prompts for its inputs) |
| `tools/timestamp_rename.py` | Rename `cam*_TIMESTAMP.jpg` → `TIMESTAMP_cam*.jpg` and validate JPEG integrity (was the misnamed `masking.py` — it never masked; renamed 2026-08-07) |
| `tools/organize_by_date.py` | Sort images into per-date subfolders (was `test.py`) |
| `tools/scale_oracle.py` | Metric-scale report for a components folder against its flight log: one row per component with the scale gate's verdict (`py -3.13 tools/scale_oracle.py <components_dir> <flight_log>`; the oracle itself is `modules/scale_oracle.py`) |
| `tools/probe_export_frames.py` | Export-frame probe driver: runs a matrix of scratch export presets on one component through `ProbeExportFrames.bat` and reports what RealityScan actually wrote (coordinate type, offset, number format, layers). Evidence-gathering only; never touches a deliverable preset |
| `module_base/` | Framework: `RSModule` base class, `Parameter`, `SettingsStore` |
| `modules/realityscan_interface/` | Everything that talks to RealityScan — see below |
| `modules/extract_images/`, `modules/georeference/`, `modules/preprocess_images/`, `modules/image_batcher/` | Pipeline modules used by `main.py` |
| `archive/` | Retired code kept as citation targets, never wired back in: `colmap/` (COLMAP scripts), `campaign_drivers/` (one-off campaign and probe drivers), `legacy_scripts/` (retired workflow `.bat` scripts); `archive/README.md` indexes them and describes `colmap/`, the other two folders have their own README |
| `flightlogs.xml`, `calibration.xml` | Custom RealityScan import/export FORMATS. These are **merged into the RealityScan install directory** by `modules/flightlog_format.py` — RealityScan resolves format GUIDs against its own copies and reverts them on update. A missing format does not error, it silently drops columns. An older layout of one of the repo's own formats is replaced in place; a stock RealityScan format never is. A hand-merge made before the first repair cannot be told from stock: vouch for it once with `python -m modules.flightlog_format --install --replace GUID` (recorded in `<install file>.vouched`). `--install-dir DIR` names a non-standard install; `repair=False` on `assert_format_installed` / `assert_calibration_format_installed` checks without touching the install and names the repair command. The module is also the one reader of params XML content, `read_entries()`: a duplicate key, an entry without a key or a value, a non-`<entry>` child or a nested entry is a `ParamsXmlError`, never a silently shorter dict |
| `archive/sensorsdb.xml` | RealityScan reference data (moved out of the repo root 2026-10-02; nothing in the pipeline reads it) |
| `docs/` | Living design and operations documents (`ARCHITECTURE.md`, `CONVENTIONS.md`, `AGENT_OPERATIONS.md`, `FLIGHTLOG_ARCHITECTURE.md`, `WORKFLOW_WALKTHROUGH.md`, the working queues `PRODUCT_READINESS.md` and `VERIFICATION_BACKLOG.md`) and `rs-reference/`, the RealityScan documentation of record; `docs/README.md` indexes them |
| `docs/log/` | The running logs: `HANDOFF.md` (current state and next steps) and `FINDINGS.md` (every established fact, dated, with how it was found); entries before 2026-10-01 are frozen in `FINDINGS-2026-Q3.md` |
| `docs/history/` | Dated and frozen records: reviews, audits, run records, the historical test plans, the NA167 session notes, earlier handoff sections. `docs/history/code-review-2026-07.md` explains what the first-machine validation changed and why (read before trusting older assumptions about the CLI layer) |
| `testing/` | The test suite (`py -3.13 -m pytest testing -q`) |
| `CONTRIBUTING.md` | Hard rules, environment, lint standard, test baseline and where everything lives - read before changing code |
| `pyproject.toml` | Lint configuration (`py -3.13 -m ruff check --no-cache .`) |
| `requirements.txt`, `LICENSE` | Python dependencies; licence |

### Preprocessing default

`Preprocess Images` applies CLAHE (clip 2.0, 8×8 tiles, L channel in LAB)
to copies under `<output>/preprocessed_images`, leaving the originals in
place — align on the processed copies, texture from the originals. The
default was A/B-measured on a zone_9 400-image subset (2026-07-21, by the
harness now in `archive/campaign_drivers/run_zone9_tests.py`, archived
2026-10-04 with the deprecated workflow it drove): baseline registered 0% (no component at
all), CLAHE 2.0/8×8 registered 59.8% and beat every neighboring clip/tile
setting; gray-world white balance *reduced* registration (~34%) and is
off by default.

### Known duplication

`tools/geoall.py` (standalone) and `modules/georeference/georeference_images.py`
(pipeline module) implement the same georeferencing workflow. The standalone
is the newer, faster implementation (multiprocessing + binary-search
timestamp matching); the module is the version wired into `main.py`. Prefer
`tools/geoall.py` for standalone runs. When the module needs improvements, port
them from `tools/geoall.py` rather than diverging further.

## Persisted settings (`rs_settings.json`)

All standalone scripts and `main.py` prompts remember your last answers.
Values are stored in `rs_settings.json` at the repo root (gitignored,
human-editable) via `module_base/settings_store.py`, and offered as the
default on the next run — press Enter to reuse them.

Reserved section `"realityscan"`:

```json
{
  "realityscan": {
    "executable": "C:\\Program Files\\Epic Games\\RealityScan_2.2\\RealityScan.exe",
    "instance_name": "RS1",
    "gpu_devices": "0,1"
  }
}
```

All keys are optional; omit the file entirely for auto-detection and
defaults.

## How RealityScan execution works (read before touching it)

**Every** RealityScan run goes through one execution layer —
`modules/realityscan_interface/realityscan_cli.py` on the Python side and
the shared `:run` pattern in the `RS_CLI/Scripts/*.bat` workflow scripts.
Do not add new code that shells out to RealityScan directly; reuse this
layer so monitoring and race-condition handling stay uniform.

The design (informed by hard-won lessons — see
[Lessons learned](#lessons-learned)):

1. `startRealityScan.bat` boots one persistent **headless** instance named
   `RS1` (`-setInstanceName`), or attaches to it with a fresh scene if it
   already exists, and waits for readiness by polling `-getStatus` (bounded
   at 120 s).
2. The instance is started with RealityScan's built-in monitoring hooks
   (all marker files are namespaced per instance so parallel instances
   stay isolated):
   - `-writeProgress Errors\progress_<instance>.txt 600` — progress
     stream, tailed live by `RealityScanCLI` for logging and stall
     warnings;
   - `appProcessAction=ExecuteProgram` + `appProcessExecCmd` →
     `Errors\ErrorWriter.bat` — RealityScan itself reports every finished
     process (`$(processResult)`, `$(processId)`, `$(processDuration)`).
     Completions append to `results_<instance>.log`; failures (result
     codes other than 0/1) append to `errors_<instance>.txt`;
   - `-silent <Errors dir>` so crash dialogs can never hang an unattended
     run (a crash exits with code 3 and a minidump instead).
3. Workflow scripts execute every operation through the `:run` subroutine:
   `-delegateTo <instance> <cmd>` → grace delay → `-waitCompleted` twice
   with a second grace between them (`-waitCompleted` alone can return
   prematurely before the instance picks the queued command up) → abort
   the workflow if `errors_<instance>.txt` is non-empty. Do NOT gate on
   `results_<instance>.log` growth: RealityScan 2.2 emits heartbeat
   processes through the same trigger, so "the log grew" does not mean
   "our command finished" (that check raced ahead of a running `-align`
   and was removed). The results log is history/diagnostics; the errors
   marker is the abort trigger. One command per delegation, always.
4. `RealityScanCLI.run_batch_script()` wraps the whole workflow:
   - a per-instance **lock file** (with PID liveness check) prevents two
     orchestrators from driving the same instance name concurrently;
   - a leftover instance from an interrupted run is shut down (never
     silently attached to) before the workflow starts;
   - marker files are cleared before each run so stale state can never be
     misread, and read back only **after** verified shutdown so a failure
     in the final save can never be missed;
   - **no overall timeout** — alignment/reconstruction on large datasets
     legitimately runs 10+ hours; a stall only logs a warning after 2 h of
     silence;
   - after the workflow ends, the instance is verified to have actually
     shut down via `-getStatus` before the next run may start, so
     consecutive runs can never share a scene.
5. Completion is never inferred from process names. (Historical bug: the
   old code polled `tasklist` for `RealityCapture.exe` after the executable
   had been renamed `RealityScan.exe`, so the wait always returned
   immediately and raced ahead of the CLI.)
6. **Boot mode refuses `*` as an instance name.** `*` means "first
   available instance" and a GUI/Epic-Launcher RealityScan answers it —
   so booting against it would `-quit` and then `-newScene
   -deleteAutosave` somebody's live interactive scene. Only *attach* mode
   (`finish_model.py` / `run_attach_script`) accepts `*`; it never boots
   and never resets.
7. **Workflow arguments are validated before they reach `cmd`.** Python's
   `list2cmdline` quotes only on whitespace and `cmd` re-parses even a
   quoted argument, so `& ^ | < > ( ) = , ; % ! " ` ` in a path are
   silently split, eaten, or *executed* — with the process still
   returning 0. `RealityScanCLI` raises a `ValueError` naming the
   argument instead. If an expedition folder is called `NA167, dive 2` or
   `Wreck & Debris`, rename it or pass the value through a file/env var
   (hard rule 8).
8. **Every launch passes the preflight gate first** - below.

### The preflight gate - checked before every launch

RealityScan does exactly what a params file says and exits 0, including
when the file says the wrong thing. NA167 H2075 (2026-10-01) exported every
deliverable in LOCAL coordinates because the export presets carried
`MvsExportcoordinatesystemtype=0`, and nothing had ever read a preset's
content. So every launch now goes through `modules/rs_preflight.py`
before RealityScan is asked anything: the Python launchers
(`RealityScanCLI`, `run_decimate.py`, every stage driver, and `main.py`
before its first module) and every hand-run `.bat` (the end of
`SetVariables.bat`). It checks that RealityScan.exe resolves and which
build the registry names; that RealityScan has been started once under
this Windows account (a fresh install waits behind its sign-in dialog
forever); that every format GUID the params files name is in the
install's `flightlogs.xml` / `calibration.xml` with this repo's layout;
that each params file the workflow reads exists, parses, carries the
values `Metadata/_gui_reference/manifest.xml` pins (the coordinate type
of every export profile among them; no preset may carry the legacy
type 3) and names every key of its dialog (the owner's GUI exports in
`Metadata/_gui_reference`); and that the app settings in
`Metadata/AppSettingsPins.xml` are what the registry holds.

Run it yourself, from the repository root:

```
python -m modules.rs_preflight --check                    # every workflow; reads only
python -m modules.rs_preflight --check --workflow ExportDeliverables.bat --json
python -m modules.rs_preflight --fix                      # repair what can be repaired
```

Exit codes: 0 ok, 2 blocked, 3 RealityScan not found, 4 the command was
wrong. A hand-run `.bat` stops with the same codes, plus 1 (no
RealityScan.exe - or a gate that crashed: `SetVariables.bat` passes any
positive code through, and a Python that dies on an import exits 1) and 5
(the gate could not run at all - no Python, or no
`modules\rs_preflight.py`).
`ExportDeliverables.bat` and `ModelToFinal.bat` add 6 (exported, and the
export oracle BLOCKED the files), and `ExportDeliverables.bat` 7
(exported and NOT verified - no interpreter at its tail - on a
georeferenced run).

**What a refusal looks like.** One line per problem, each ending with what
to do; this is an export preset left in the local frame, checked with
`RS_PREFLIGHT_REPAIR=refuse` (paths shortened):

```
[BLOCK  ] params-xml     ModelExportParamsOBJ_NiraParts.xml: MvsExportcoordinatesystemtype=0 (Grid plane (local)); this profile must carry 2 (Shifted project output). Checked only (RS_PREFLIGHT_REPAIR=refuse); nothing was changed. Run: cd /d "<repo>" && "<python>" -m modules.rs_preflight --fix ...
Result: BLOCKED (1 BLOCK, 0 FIXABLE, 0 FIXED, 3 WARN, 9 OK)
```

A driver logs the same lines (`RealityScan preflight BLOCKED <workflow>:
...`), does not start the refused workflow and exits with the gate's code.
A launch through `RealityScanCLI` also writes its verdict as
`rs_preflight_<stamp>.json` into the run's log folder, beside that
launch's `output_<stamp>.txt` (a refused launch leaves only the report; a
`display_output` launch writes no `output_` file), and `run_decimate.py`
writes its report into `_decimate_work`. The other gates leave no report
file, only the lines in the log or on the console: a hand-run `.bat`
(`SetVariables.bat` runs the gate without `--log-dir`), and the gate each
stage driver and `main.py` run before their first launch - and since
those gate first, that is where a refusal normally surfaces. Exit 2 from
a driver is not always the gate: argparse also exits 2 on a command line
it rejects (that prints usage, not a report). Fix what the line names - or
run the `--fix` command it prints - and re-run. `[FIXABLE]` lines need
nothing from you: the gate repairs them before the run and logs
`[FIXED]`. `[WARN]` lines are said, not stopped for (for example a GUI
export of a dialog that is still owed).

**Repair policy.** By default (`auto`, the owner's decision of 2026-10-02)
the gate repairs everything it can, on every launch: a drifted value in a
Metadata preset (keeping a one-time `<file>.xml.bak`), a missing or stale
repo format in the install's `flightlogs.xml` / `calibration.xml` (under
Program Files that needs Administrator rights; without them a run that
needs the format stops and prints the one elevated command to run), and
the five app pins, applied with `-set` on a booted instance, on a reused
one and on one it attaches to. Those pins are app-global and PERSIST into
your next GUI session (`appAutoSaveMode=false` among them).
`set RS_PREFLIGHT_REPAIR=hybrid` keeps them off an instance that was
already running (files are still repaired); `refuse` repairs no file:
a drifted preset is a BLOCK that names the `--fix` command, a missing or
stale install format the run needs a BLOCK that names the
`flightlog_format` repair command (one it does not need stays a WARN),
and a pin that differs on a reused or attached instance a BLOCK that says
to set it in the RealityScan GUI or run with `RS_PREFLIGHT_REPAIR=auto`.
A booted instance still gets all five pins under every policy - they were
always on the boot line (`rs_preflight.pins_applied`). When a format the
run names was written into an install file underneath a running
instance, a reuse or attach is refused (`instance-restart`) until every
RealityScan started from that `RealityScan.exe` before the file was
written has been restarted - save first. A reuse or attach whose workflow
names no flight-log or registration format (`ModelToFinal.bat`,
`ExportDeliverables.bat`) is not refused for it.

**The only bypass is `set RS_PREFLIGHT=off`.** It prints a banner and
verifies NOTHING - not the install, not the presets, not the formats, not
the app settings - and no app pin beyond the four on the boot line is
applied. `RS_PREFLIGHT_DONE` is an internal handshake between a launcher
and the script it starts, honoured only while that launcher's token
exists; set by hand it changes nothing.

### The input image folder is WRITTEN INTO

Alignment does not treat the folder you hand it as read-only, and this
matters when you point the pipeline at your own imagery rather than a
pipeline-made zone tree:

- the in-session identity harvest **MOVES** every pose-bearing `.xmp`
  sidecar out of the tree into `<output>/identity_r<K>` and does not put
  it back (leftover pose sidecars auto-import as exact-pose priors on any
  later add — bug B7);
- remaining sidecars are **rewritten** to calibration-only content, or
  **deleted** when the filename matches no known camera;
- missing calibration sidecars are **regenerated** for recognised
  cameras.

A run whose input folder already contains pose sidecars logs a loud
warning naming the count before anything moves. Copy the folder first if
those sidecars are yours.

### Multi-GPU

RealityScan uses every CUDA GPU by default (`sfmGPUAcceleration=true` in
`Metadata/AlignmentParams.xml`) — a single instance already benefits from
the multi-GPU machine with no configuration.

To run **parallel instances pinned to specific GPUs** (e.g. two zones at
once), give each its own instance name and GPU set:

- Python: `RealityScanCLI(logger, instance_name="RS_GPU0")` and
  `run_batch_script(..., gpu_devices="0")`, or set `instance_name` /
  `gpu_devices` in `rs_settings.json`;
- Batch: set `RS_INSTANCE=RS_GPU0` and `RS_GPU_DEVICES=0` before calling a
  workflow script (`RS_GPU_DEVICES` is exported as `CUDA_VISIBLE_DEVICES`
  for the launched instance).

The per-instance lock makes concurrent same-instance runs fail fast instead
of corrupting each other.

## Lessons learned

Collected from prior iterations of this repo (some of which only survive in
git history — see `git log`):

- **Delegation pickup race**: `-waitCompleted` returns prematurely when
  called before the instance has picked up the queued command. Mitigation
  (the `:run` pattern): `-delegateTo` → grace delay → `-waitCompleted`
  twice with a second grace between them. Never infer completion from
  `results_<instance>.log` growth — RealityScan 2.2 emits heartbeat
  processes through the same trigger, so a log-growth gate races ahead of
  a running `-align` (that check existed and was removed). The results
  log is history/diagnostics; `errors_<instance>.txt` is the abort
  trigger.
- **No operation timeouts**: 10+ hour alignments are normal on these
  datasets. Only *startup* (120 s) and *shutdown* (300 s) are bounded.
- **Never detect completion by process name** — see the
  `RealityCapture.exe`/`RealityScan.exe` bug above.
- **Suppress dialogs for unattended runs**: `-silent` + `appAutoSaveMode=false`;
  a modal dialog on a headless box hangs the pipeline forever. The app
  settings every workflow needs live in `Metadata/AppSettingsPins.xml`
  and are applied on boot, on a reused instance and on attach - a reused
  instance used to keep whatever a GUI session had changed.
- **A params file governs only the keys it names, and RealityScan applies
  it without a word**: a wrong value, a forgotten key or a preset that was
  never read all exit 0 (NA167 H2075 exported every deliverable in the
  local frame, 2026-10-01). Read what RealityScan will read before the run
  (the preflight gate) and what it wrote after (the export oracle reads
  the `.rsInfo` echo).
- **`-set` keys changed with the RealityScan rename**: the app settings are
  `appQuitOnError`, `appProcessAction`, `appProcessExecCmd`,
  `appProcessActionTime` — the legacy `RealityCapture*` key names the old
  scripts used are not valid in 2.x.
- **Network drives are slow for RealityScan file operations** — export to a
  local disk first, then copy to network storage.
- **One instance, one orchestrator** — enforced by the lock file.

## Typical workflows

**Driving a run against a dataset** — the charter/plan/run/verify protocol
in `docs/AGENT_OPERATIONS.md` (summary and hard rules: `CONTRIBUTING.md`).
Write and validate the run charter (`python -m modules.run_charter --init`,
then `--validate`; the owner signs off before any write), prove the plan
headless (`python -m wildscan.plan --charter <charter> --validate`), and
read the state of a run from disk (`python -m modules.verify --workspace
<ws> --json`).

**WildScan** — the interactive console over the whole pipeline (Wild
Technology branding, cross-platform; RealityScan stages run on Windows,
inspection/exports review works anywhere). It censuses a results folder,
shows every stage as done/partial/pending, previews exactly what a stage
will execute (command, settings, estimate) before launching it through the
canonical drivers, streams progress, and browses the final components with
their measured scales, models and exports:

```
py -3.13 -m pip install -r wildscan/requirements.txt
py -3.13 -m wildscan F:/na156_h2024_v2
```

Deliverable export (per component: the OBJ by parts per Nira guidance, the
FBX by parts for Unreal, the dense coloured PLY, and the LAS point cloud
Nira takes) and publishing:

```
py -3.13 modules/export_deliverables.py --project D:/dive/final_assembly/assembly/Assembly.rsproj --exports D:/dive/exports --names D:/dive/exports/components.names --crs epsg:32653 --flight-log D:/dive/flight_log_53N_UTM.txt
py -3.13 publish_cesium.py --name "IN-401 hull" --dir D:/dive/exports/<comp>/obj --flight-log D:/dive/flight_log_53N_UTM.txt --poll --verify
py -3.13 publish_nira.py --name "IN-401 hull" --dir D:/dive/exports/<comp>/obj --pointcloud-dir D:/dive/exports/<comp>/las --preset modules/realityscan_interface/RS_CLI/Metadata/ModelExportParamsOBJ_NiraParts.xml --pointcloud-preset modules/realityscan_interface/RS_CLI/Metadata/ModelExportParamsLAS_ProjectOutput.xml --crs epsg:32653 --flight-log D:/dive/flight_log_53N_UTM.txt --niraclient C:/tools/niraclient
py -3.13 publish_batch.py --workspace D:/dive --prefix "IN-401" --dry-run
```

`publish_batch.py` runs each publisher whose credentials are present
(`CESIUM_ION_TOKEN`, `NIRACLIENT_DIR`) for every exported component, and
hands `publish_nira.py` the presets, the `las/` folder, the CRS and the
flight log itself. Run by hand, `ExportDeliverables.bat` takes the CRS
from the environment: `set RS_PROJECT_CRS=epsg:32653` first, then
`ExportDeliverables.bat "<project>.rsproj" "<exports>" "<names file>"`.

**The export frame is part of the command** (2026-10-02). A georeferenced
export does not start without the dive's coordinate system: `--crs
epsg:NNNNN`, a zone-tagged `--flight-log` (its name,
`flight_log_<zone><band>_UTM.txt`, sets the CRS; any flight log also
bounds where the exported offsets may land), or `RS_PROJECT_CRS`; a
`--crs` that disagrees with the flight log's zone is refused. The CRS is
pinned as the project AND output coordinate system. Meshes and the dense
PLY go out as coordinate type 2 "Shifted project output" (vertices
centred, the offset in the `.rsInfo`, zero rotation, unit scale), the LAS
as type 1 (a LAS reader takes its coordinates from the file). A campaign
that is deliberately NOT georeferenced says so with `--local-frame` (it
sets `RS_ALLOW_UNPINNED_CRS=1`): type 0 exports, no LAS, nothing
publishable. `--frame-from-workspace <root>` reads the frame from a
workspace at launch (the zone-tagged flight log, else `--local-frame`).
`finish_model.py` and `run_decimate.py` take the same `--crs` /
`--flight-log` / `--local-frame`.

The deliverable profiles' departures from the owner's own GUI export -
rotation 0 0 0 instead of -90 -90 0, UDIM off (tile type 0), the unwrap
layer off, number format 2 as Nira's "Decimal 6 (trimmed)" - were signed
off by the owner on 2026-10-03, and the large-triangle thresholds stay the
owner's 238 (texture) and 400 (unwrap), Nira's 250 declined (FINDINGS
2026-10-03, owner decisions; `docs/rs-reference/10-...` sec. 13.6).

**An alignment georeferenced in the wrong hemisphere** (NA167 H2075: its
53N numbers were imported under UTM 53 SOUTH, FINDINGS 2026-10-02) is
exported with `--relabel-to <the dive's real CRS>` - the owner's remedy
(A), 2026-10-03, and only on that explicit flag. The export is pinned to
the zone's other-hemisphere twin, where the survey's numbers are the
nav's own, then every format folder is relabelled to the real CRS by
`modules/hemisphere_relabel.py` (labels only; a record per folder,
`--undo` restores the originals) and verified under it. The dive's flight
log and the owner's reason are required with it: only the nav envelope
catches a wrong zone, and the record says why THIS dive was relabelled.
For NA167:

```
py -3.13 modules/export_deliverables.py --project <NA167 smoothed .rsproj> --exports <empty dir> --names <list> --relabel-to epsg:32653 --flight-log <dive>/raw/nav/flight_log_53N.txt --relabel-reason "owner decision 2026-10-03, remedy (A), FINDINGS 2026-10-03 [NA167 H2075]" --keep-project --mesh-suffix Smoothed_Textured
```

`--keep-project` (`RS_EXPORT_KEEP_PROJECT=1` for a hand run) skips the
residual "Model N" sweep and the save, so the export never modifies the
project - NA167 holds 6 stray "Model N" whose deletion is the owner's call.
`--mesh-suffix SUFFIX` (`RS_EXPORT_MESH_SUFFIX` for a hand run) exports the
OBJ and FBX from `<comp>_SUFFIX` instead of `<comp>_Simplified_Textured`:
NA167's deliverable mesh is `<comp>_Smoothed_Textured`, the owner's smooth
pass. Letters, digits and underscores only; the point clouds stay
`<comp>_HighPoly_Raw`.

Each format folder (`<comp>/obj`, `fbx`, `ply`, `las`) must be EMPTY
before an export: an earlier export left there would be verified - and
uploaded - as this one, so the run refuses it before RealityScan starts;
move the old folders aside. After the export every folder is verified by
the export oracle against the preset that wrote it (`python -m
modules.export_oracle <folder> --preset <xml> --crs epsg:NNNNN` does the
same by hand); a BLOCK fails the run and leaves the files for inspection.
`RS_EXPORT_SKIP_PLY=1` skips the dense PLY AND the LAS - the Nira asset
then has no point cloud, and one cannot be added after its first upload.

(Cesium ion and Nira both recommend the OBJ; Nira scripted upload needs an
Enterprise-plan API key, and Nira does not accept PLY point clouds — LAS/
LAZ/E57 only. `publish_nira.py` refuses every export-oracle BLOCK, uploads
the `.rsInfo` and only the textures the geometry references, refuses an
OBJ of 2 GiB or more, more than 200 M faces or a texture side over 32768,
and has no bypass flag; `--dry-run` runs every check without `niraclient`.
`publish_cesium.py` refuses a local or Earth-centred export, and one whose
coordinates sit in the other hemisphere of their UTM zone - every
georeferenced NA167 H2075 export, FINDINGS 2026-10-02 - with the cause
and the remedy in the message. Both publishers accept a folder relabelled
by `modules/hemisphere_relabel.py`, log its provenance, and refuse a file
edited, added or lost after the relabel - and a LAS whose own GeoKeys
disagree with its sidecar, since a LAS reader never opens the sidecar.)

**Unreal** takes the FBX by parts (`<comp>/fbx`, type 2, one FBX and one
`.rsInfo` per part). Unreal 5.7.4 imports it as Nanite (FINDINGS
2026-10-02, Unreal entry: a whole probe FBX of 3,480,635 triangles and
one by-parts part), with three things to do by hand:

- **Turn "Convert Scene Unit" ON.** The classic FBX importer leaves it
  OFF and reads RealityScan's metres as centimetres: the mesh lands 100x
  small (about 2 cm across instead of about 4 m).
- **Place the actor from the `.rsInfo`.** The type 2 offset is not in the
  FBX, only in the part's `.rsInfo` (`<transformToModel>`, translation in
  the last column), so the actor goes at (N, E, Z) x 100 cm from a local
  site origin - not at raw UTM in centimetres. Unreal X = north, Y = east,
  Z = up.
- **A scripted import** (`UnrealEditor-Cmd -run=pythonscript`) needs
  `Interchange.FeatureFlags.Import.FBX False`: 5.7 routes FBX through
  Interchange, which asserts inside a commandlet. The interactive editor
  is unaffected; whether Interchange converts units by default is still
  open.

Full interactive pipeline (extraction through per-zone alignment):

```
py -3.13 main.py
```

Merge the per-zone components, then build the model on the merged result:

```
py -3.13 merge_zones.py --components_root D:\dive\aligned_components --images_root D:\dive\batched_images_by_zone --output D:\dive\merged
py -3.13 run_models.py --workspace D:\dive
```

### Finishing a model in a running instance

`ModelToFinal.bat` takes an **already-computed** mesh through the model
back half on its own — texture → (optional simplify) → unwrap →
reproject → export → save — against a scene open in a **running**
instance (e.g. a reconstruction computed interactively in the GUI). It
never calculates a mesh and never creates a scene. Canonical example
(from `modules\realityscan_interface\RS_CLI\Scripts`):

```
ModelToFinal.bat "*" "<outdir>" <name> 4x8k true objmetric false false
```

Arguments: target instance (`*` = "first available" — the way to reach a
GUI-launched instance, which answers no named lookup), export directory,
model name, texture preset (`4x8k` = the default 8K cap), simplify
true/false, export format (`objmetric` exports the same OBJ as `obj` but
at **true scale 1.0** instead of the stock preset's Unreal-oriented
scale 100), cull polygons, correct colors. Set the `RS_SAVE_PATH`
environment variable to save the finished project to an explicit path
(bare `-save` writes back to the project's original location, which a
scene built interactively and never saved does not have).

Safety property: this workflow **attaches** to the running instance and
deliberately never calls `startRealityScan.bat` — that script issues
`-newScene -deleteAutosave` when it finds an instance already running,
which would destroy the very scene this workflow exists to finish.

**FRAME: LOCAL** (2026-10-02). Every export preset `ModelToFinal.bat`
picks is coordinate type 0, RealityScan's local scene frame: what it
writes is an engine or inspection model and NEVER a deliverable for
Cesium or Nira (those come from the export above).
`set RS_PROJECT_CRS=epsg:NNNNN` pins the project and output coordinate
system before the export so the `.rsInfo` names the dive's CRS - as a
label; the vertices stay local. After the save the export folder is
verified as a local export: a BLOCK exits 6 (the scene is saved and the
files are left for inspection). Give each run an export folder of its
own - the check reads the whole folder against the run's one preset. The
driver sets the CRS from `--crs` (or a zone-tagged `--flight-log`),
verifies the export again, and refuses an `--outdir` that already holds
another export before it attaches:

```
py -3.13 finish_model.py --instance "*" --outdir <outdir> --name <name> --source-model <model> --crs epsg:NNNNN
```

The attach passes the preflight in attach mode, and under the default
repair policy the five app pins are set on that instance - they persist
into the GUI session it belongs to. `set RS_PREFLIGHT_REPAIR=hybrid`
first to leave its settings alone.

Standalone zone alignment (from `modules/realityscan_interface/RS_CLI/Scripts`):

```
AlignZone.bat "D:\zones\zone_01" "D:\dive\aligned_components\zone_01" "D:\zones\zone_01\flight_log_4Q_UTM.txt" "..\Metadata\FlightLogParams.xml" zone_01 50
```

Standalone georeferencing:

```
py -3.13 tools/geoall.py
```

All prompts default to your previous answers (see `rs_settings.json`).
Set `RS_HEADLESS=0` to boot the RealityScan instance with its GUI
visible; alignment settings always come from
`modules/realityscan_interface/RS_CLI/Metadata/AlignmentParams.xml`,
never instance defaults. Design
rationale for the settings and the merge strategy:
`docs/history/settings-evaluation-2026-07.md`. The owner's policy for every
accuracy RealityScan is given (2026-10-03, accepting the port of
AlignZone's all-keys loop): "We always want to err on the side of
conservative for accuracies with RealityScan" - every align applies the
accuracies `AlignmentParams.xml` names, never an instance's leftovers.
Ruled the same day ("Should I loosen the prior accuracies? Yes"): a
stated accuracy is never tighter than the evidence supports. Each global
in `AlignmentParams.xml` is the larger of RealityScan's default and the
loosest per-image value the flight-log writers state - camera prior X/Y/Z
10 / 10 / 20 m (were 5 / 5 / 0.5), yaw/pitch/roll 15 / 30 / 15 deg (were
10), defined distance 0.1 (was 0.001). The legacy mounts' pitch
accuracies (camupper/cammid 10, camlower 5 deg until then) were raised
to the 15 deg floor by the owner's decision of 2026-10-06 (HANDOFF
2026-10-03 decision 9; FINDINGS 2026-10-06) (`docs/AGENT_OPERATIONS.md`,
working practices; `docs/rs-reference/07-alignment.md` sec. 3.2).
