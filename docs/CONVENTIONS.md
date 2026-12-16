# Code conventions

The working conventions for three areas of the code: the workflow scripts
under `modules/realityscan_interface/RS_CLI/`, the execution layer and the
stage drivers that call it, and the test suite. Each bullet ends with its
source in brackets. The hard rules these build on are in `CONTRIBUTING.md`
("Hard rules"); a citation such as "CONVENTIONS, Workflow scripts" means the
matching section below.

## Workflow scripts (RS_CLI)

Applies to `RS_CLI/Scripts`, `RS_CLI/Errors` and `RS_CLI/Metadata`.

- **CRLF, always.** cmd resolves `call :label` by byte offset; an LF `.bat`
  found `:run` ten times, then "cannot find the batch label".
  `.gitattributes` pins it; after editing a `.bat` or `.vbs`, check that the
  CRLF count equals the LF count. [rs-reference 12 `F-62`]
- **Every operation goes through the shared `:run` subroutine**: `-delegateTo
  %RS_INSTANCE%` -> grace -> `-waitCompleted` -> grace -> `-waitCompleted` ->
  size test on `errors_%RS_INSTANCE%.txt`. A `-waitCompleted` issued before
  the instance dequeues the command returns at once, hence the double wait.
  [CONTRIBUTING.md hard rule 1; rs-reference 11 sec. 2.1-2.2]
- **One command per `-delegateTo`.** It hands ONE operation to the FIFO queue
  and returns at hand-over; its exit code says nothing, and chaining hides
  which command failed. [rs-reference 11 sec. 2.2]
- **Never gate completion on `results_<inst>.log` growing.** Heartbeat
  processes write it; a growth check raced ahead of a running `-align`.
  [rs-reference 11 sec. 2.2; README "How RealityScan execution works" item 3]
- **Lists cross the boundary as files, settings as `key:value`.** cmd splits
  unquoted `; , =`; `subprocess` quotes only on whitespace; RealityScan logs
  `err:7155` and applies nothing. `.complist`/`.imagelist` for lists;
  `key:value` -> `-set "key=value"` inside. [CONTRIBUTING.md hard rule 8;
  NA167 B5]
- **Clear `progress_*` / `errors_*` / `results_*` only via `RealityScanCLI`.**
  Never `del` them in a script; an expected failure MOVES the errors file to
  `expected_<reason>_<inst>.txt` (`try_delete_model`). [CONTRIBUTING.md hard
  rule 4; rs-reference 11 sec. 2.3]
- **The errors file is STICKY.** It holds the last error from ANY source all
  session, so `:run` blames whatever ran last and one tolerated failure fails
  every later `:run`. An optional step is a SKIP or an `expected_*` move,
  never a caught error. [FINDINGS `[NA165] 2026-09-02`]
- **Every workflow script gates, through `SetVariables.bat`.** A
  production script does `set "RS_WORKFLOW=%~nx0"` (an attach-only one
  also `set "RS_PREFLIGHT_MODE=attach"`), `call "%~dp0SetVariables.bat"`,
  `if errorlevel 1 exit /b %errorlevel%` - and only then
  `call "%~dp0startRealityScan.bat" gated`. Non-zero = STOP: 1 no
  RealityScan.exe, 2 blocked, 3 absent, 4 asked wrongly, 5 the gate could
  not run (no interpreter, no `modules\rs_preflight.py`, a negative code);
  any other positive code of a gate that crashed passes through as itself,
  so a gate that dies on an import also stops with 1. Never a negative
  code (`if errorlevel 1` is false for one). The interpreter in
  `RS_PYTHON_CMD` is invoked `call %RS_PYTHON_CMD% -m ...` from
  `pushd "%RS_REPO_ROOT%"` - no quotes around it, always `call`,
  errorlevel saved before `popd`. `ProbeExportFrames.bat`, the one probe
  left in Scripts, names itself and has a `WORKFLOWS` row; a probe with no
  row clears `RS_WORKFLOW` instead (base scope). A NEW script also needs a
  row in `rs_preflight.WORKFLOWS`. A hand run writes no
  `rs_preflight_*.json` (the gate runs without `--log-dir`); the verdict is
  on the console. [SetVariables.bat header and :preflightStopped, cmd traps
  measured 2026-10-02; startRealityScan.bat usage; ProbeExportFrames.bat]
- **App pins come from `rs_preflight --pins`, never from parsing
  `AppSettingsPins.xml`.** Which pins reach a running instance is a policy
  (`RS_PREFLIGHT_REPAIR`); each pin is one `-delegateTo` with the double
  wait (`:applyPins` in startRealityScan.bat and ModelToFinal.bat).
  `RS_PREFLIGHT=off` is the only bypass, compared after SetVariables.bat
  normalises it. [startRealityScan.bat `:applyPins`]
- **A retired script leaves Scripts for `archive/legacy_scripts/`** with a
  `::` header saying why, its README row, and its `WORKFLOWS` row and tests
  removed - never left in place unrun. Moved with a plain file move, body
  byte-identical under the header, its caller archived with it;
  `test_rs_preflight.py` `ARCHIVED_SCRIPTS` then holds it out of Scripts
  and out of the table. **Archive only what the owner's answer covers**: a
  met condition or anyone's reading of one is a question for the owner,
  not a go. Scripts holds the ten production scripts and
  `ProbeExportFrames.bat`; the owner's untracked
  `GenerateModel.bat.before-7pass-adaptive` was removed on 2026-12-16 at
  the owner's word and must not return. [archive/legacy_scripts/README.md; FINDINGS
  2026-10-03, 2026-10-04 and 2026-10-06 [HARNESS]]
- **Export presets are probe-proven and test-pinned.** No preset carries
  `MvsExportcoordinatesystemtype=3`; the deliverable meshes and dense PLY
  are type 2 with zero rotation and unit scale, the LAS type 1, the
  `Local_*` twins and every other export preset type 0; every
  georeferenced profile has an export row with `frame=` in
  `_gui_reference/manifest.xml`. A value changes only on probe evidence
  (FINDINGS 2026-10-02, export-frame probe; re-run
  `tools/probe_export_frames.py`) and with `test_export_presets.py` and
  `test_export_wiring.py` updated in the same change; the gate rewrites a
  value that drifts from its `<require>` or frame. Comments: no double
  quotes, no `--`. A set-list file (AlignmentParams.xml,
  ReconstructionParams.xml) is one `<entry key=".." value=".."/>` per line,
  key first. [test_export_presets.py header; rs_preflight `_CMD_LOOP_REMEDY`]
- **Export frame: ONE variable.** `ExportDeliverables.bat`:
  `RS_ALLOW_UNPINNED_CRS=1` (one token, exactly `1`) = the `Local_*`
  presets, no LAS; anything else = georeferenced, and `RS_PROJECT_CRS` is
  REQUIRED and pinned as project and output CRS. Format folders must be
  empty before the boot. The tail runs `modules\export_oracle.py`: exit 6
  BLOCKED, 7 exported and not verified (georeferenced, no interpreter).
  Remedy (A) (owner decision 2026-10-03, NA167): `RS_EXPORT_RELABEL_TO`
  (the real UTM CRS) + `RS_PROJECT_CRS` (its twin) +
  `RS_EXPORT_RELABEL_REASON` + `RS_EXPORT_FLIGHT_LOG`, all four or the
  script refuses before the boot; the tail relabels EVERY format folder
  through `modules\hemisphere_relabel` BEFORE the oracle, which then
  verifies under `RS_EXPORT_RELABEL_TO` - 6 on a relabel refusal, 7 with no
  interpreter. The reason is never expanded with `%...%` (a `"` in it
  would expose the rest to cmd): the tool reads it by name
  (`--reason-env`), the blank check uses delayed expansion in a
  subroutine. `RS_EXPORT_FLIGHT_LOG` (required under a relabel, optional
  otherwise; made absolute with `%%~fF` before it is checked, since the
  tail runs from the checkout root) goes quoted to the tail's relabel and
  oracle. `RS_EXPORT_KEEP_PROJECT=1` skips the "Model N" sweep and the
  `-save`; any value but 1 or 0 is refused. `ModelToFinal.bat` is FRAME:
  LOCAL (every preset type 0); its tail exits 6 on a BLOCK.
  [ExportDeliverables.bat / ModelToFinal.bat headers; FINDINGS 2026-10-03]
- **`ModelToFinal.bat` is the one attach exception**: no
  `startRealityScan.bat` (it would `-newScene -deleteAutosave` the scene
  being finished), delegates to `%RS_TARGET%`, accepts `*`, gates on
  `-getStatus` `lastError:`/`rev:` as a GUI instance writes no
  `errors_<inst>.txt`. Copy it nowhere. [docs/ARCHITECTURE.md]
- **Test structurally, never by booting**: extend the stub-exe,
  no-subprocess assertions in `testing/test_cmd_boundary_guards.py`.
  [its header, 2026-08-07]

## Execution layer and drivers

Applies to `modules/realityscan_interface/*.py`, the stage drivers at the
repository root (`main.py`, `grow_zone.py`, `merge_zones.py`,
`run_models.py`, `run_decimate.py`, `finish_model.py`),
`module_base/rs_module.py`, `modules/rs_preflight.py`,
`modules/export_deliverables.py`, `modules/export_oracle.py` and
`modules/hemisphere_relabel.py`.

- **`RealityScanCLI` is the only launcher.** New RealityScan-invoking code
  extends `realityscan_cli.py` (`run_batch_script` / `run_attach_script`)
  and the `:run` pattern - never a second `subprocess` path, never
  `tasklist` completion. [CONTRIBUTING.md hard rules 1 and 2]
- **No overall timeouts on RealityScan operations** - 10+ h runs are
  normal. Startup and shutdown are the only bounds; their values are the
  constants `SHUTDOWN_VERIFY_TIMEOUT_SECONDS` / `STATUS_CALL_TIMEOUT_SECONDS`
  in `realityscan_cli.py`, never a new `timeout=`. [CONTRIBUTING.md hard
  rule 3]
- **Verify by census, never by exit status.** RealityScan exits SUCCESS
  while merging nothing, applying no setting, exporting zero files; a
  verdict is a count read from disk (`modules.verify`). [rs-reference 12
  sec. 1]
- **Snapshot `RealityScan.log` inside the driver, right after the failing
  call returns.** It is global and truncated on every boot; the reason
  behind a generic `0x8000FFFF` lives only until then.
  `merge_zones.snapshot_rs_log`, validated by a run-unique token (splice
  risk). [FINDINGS 2026-07-27]
- **`assert_bat_safe` is the boundary.** Both launch paths call it; an
  argument with cmd metacharacters is a `ValueError` - rename, or pass by
  file/env var, never escape. [CONTRIBUTING.md hard rule 8; audit
  2026-08-07]
- **Every launcher gates.** `run_batch_script` / `run_attach_script` call
  `rs_preflight.gate()` right after `assert_bat_safe`, before the lock, a
  marker or the instance; `run_decimate.Rs` gates on construction; each
  stage driver gates its workflows in `drive()` before prompts or boot;
  `main.py` asks `RSModule.preflight()` of every enabled module before the
  first runs. A new launch path gates the same way, and a new workflow
  script gets a row in `rs_preflight.WORKFLOWS` (without one the gate
  checks only the params paths passed, `workflow-unknown`).
  [realityscan_cli.py "Preflight"; rs_preflight.py; plan 2026-10-02 sec. 2]
- **A refusal propagates as `PreflightError`.** Never catch it and carry
  on, never fold it into `WorkflowResult(success=False)` (merge_zones'
  auto-model loop and run_models record a failed result and walk past it),
  and never retry an `instance-restart` (the gate keeps refusing until the
  instance is restarted). Only a driver's `main()` catches it: log the
  report, return `exc.exit_code` (2 blocked, 3 RealityScan absent, 4 asked
  wrongly), never 1, never 0. A driver's exit 2 is also argparse's for a
  rejected command line, so nothing downstream may read 2 as "the gate"
  without the log (`wildscan/app.py on_run_finished`). Only the
  launch-level gates write `rs_preflight_<stamp>.json` (`run_batch_script`
  / `run_attach_script` pass `log_dir`; `run_decimate.Rs` writes into
  `work`); a `drive()` or `RSModule.preflight()` gate leaves the log lines
  only. [realityscan_cli.py run_batch_script comment; driver `main()`
  docstrings; rs_preflight._record_gate]
- **App pins are delivered once, from `AppSettingsPins.xml`, by `-set`.**
  `startRealityScan.bat :applyPins` (boot/reuse), the script's own
  `:applyPins` where `WORKFLOWS` says `attach_pins` (ModelToFinal), else
  `apply_preflight_pins()`. Never a second delivery, never a registry
  write; `Report.pin_set_args()` already applies the repair policy
  (`hybrid`/`refuse` keep pins off a running instance).
  [realityscan_cli.py module docstring; docs/AGENT_OPERATIONS.md sec. 6]
- **`rs_preflight` stays stdlib-only at import and fails closed.** The
  hand-run `.bat` files call it with whatever Python they find, so a
  package import there stops every workflow - and with exit 1, not 5: the
  failed import is an uncaught exception, and `SetVariables.bat
  :preflightStopped` passes any positive code through (only a code below 1
  becomes 5), so the run stops under the code its contract labels
  "RealityScan.exe not found". Exit 5 means only no interpreter, no
  `modules\rs_preflight.py`, or a negative code. A check that could not
  read its input is a BLOCK or WARN with a remedy, never an OK.
  [rs_preflight.py module docstring; SetVariables.bat :preflightStopped;
  test_bat_preflight_gate.py
  test_any_other_gate_exit_stops_the_caller_and_is_never_negative]
- **Export drivers pin the frame before the gate, verify after.**
  `export_deliverables.resolve_frame()` / `apply_frame()`, shared by
  finish_model and run_decimate: `--crs`, a zone-tagged `--flight-log` or
  `RS_PROJECT_CRS`, or `--local-frame` - never neither. `apply_frame()`
  sets `RS_ALLOW_UNPINNED_CRS=1` for a local frame and REMOVES it
  otherwise, so a shell value cannot turn an export local. Earlier exports
  are refused before the boot (export_deliverables: non-empty format
  folders; finish_model: another export in `--outdir`); after it, every
  export goes through `export_oracle` against the preset that wrote it,
  and a BLOCK is a failed run with the files kept. `--relabel-to <real
  CRS>` (remedy (A), owner decision 2026-10-03) pins the UTM twin,
  REQUIRES `--flight-log` and `--relabel-reason` (no default reason;
  without the nav a wrong zone relabels clean, review 2026-10-03), refuses
  before the boot unless `hemisphere_relabel` loads and its `preflight()`
  is clean, relabels every format folder after the run, THEN verifies
  under the real CRS with the nav envelope; a refusal fails the run with
  files and records kept. `apply_relabel()` removes `RS_EXPORT_RELABEL_TO`
  / `_REASON` / `RS_EXPORT_FLIGHT_LOG` without the flag, so a shell value
  never relabels. `--keep-project` skips the "Model N" sweep and the
  `-save`. [export_deliverables.py docstring; FINDINGS 2026-10-02,
  2026-10-03]
- **A sidecar or LAS label changes ONLY through
  `modules.hemisphere_relabel`**, only on an explicit request (`--reason` /
  `--reason-env`, or `--relabel-to` on the driver's command line), never by
  hand, never as a default, never for a dive the owner did not name. It is
  the one sanctioned edit of RealityScan's own export record: it needs the
  dive's flight log, checks the result with `export_oracle` before and
  after writing, rolls back byte-identically, and leaves
  `hemisphere_relabel.json` for `--undo`; the oracle BLOCKs any file that
  disagrees with that record or that it lists and is gone, and a LAS whose
  own GeoKeys disagree with its sidecar (a LAS reader never opens the
  sidecar). An edit by any other path is indistinguishable from
  RealityScan's output and defeats every check built on the sidecar.
  Reading a file while planning is a refusal (exit 2), never a traceback.
  [hemisphere_relabel.py docstring; FINDINGS 2026-10-03 [NA167 H2075]]
- **Markers are cleared by `RealityScanCLI` only**, pre-run; attach mode
  never clears a foreign instance's markers and never touches
  `progress_<inst>.txt` (held open by `-writeProgress`). [CONTRIBUTING.md
  hard rule 4]
- **The identity switch, stated once:** `RS_LEGACY_XMP_IDENTITY` unset or
  `1` (main's default) runs the in-session `-exportXMP` harvest, which
  writes sidecars into the image tree; `RS_LEGACY_XMP_IDENTITY=0` selects
  the non-destructive `-exportRegistration` CSV capture. Which one
  RealityScan honours is open decision D1: flip no default and delete no
  branch until the probe result is in the findings log (`[RECON]
  2026-09-03`). [CONTRIBUTING.md hard rule 0 note]

## Test suite

Applies to `testing/`.

- **Unit tests never boot RealityScan.** Stub `run_batch_script` /
  `run_attach_script`, or write a stub executable and stub workflow `.bat`
  into `tmp_path` - CRLF on Windows, because an LF stub intermittently
  breaks cmd's label search even at three lines. Copy
  `testing/test_attach_mode.py` (`_write_script`, `_stub_exe`,
  `_stub_workflow`, `FakeStore`); `test_cmd_boundary_guards.py` goes
  further and makes any `subprocess` call an assertion failure.
  [CONTRIBUTING.md hard rule 1; test_attach_mode.py header]
- **Tests never write into the checkout.** Marker and lock files go to
  `tmp_path`, never the checkout's `RS_CLI/Errors`: written there, tests
  created and deleted files beside a live run's markers, and two suite runs
  in one tree raced each other over the same names (review 2026-10-02).
- **`SettingsStore` takes a `tmp_path` path, never the default.** The suite
  once wrote `rs_settings.json` into the repository root
  (`test_preprocess_module.py` calling `SettingsStore()`; found while
  baselining 2026-09-03). A shared store also lets one test's persisted
  answer feed the next through the same path that caused the
  stored-merge-options incident. [docs/AGENT_OPERATIONS.md sec. 5,
  2026-07-29]
- **The preflight gate is OFF for the suite; a test ABOUT it injects
  everything.** `testing/conftest.py` sets `RS_PREFLIGHT=off` for every
  test (the stub launches exercise the real bypass path) and clears every
  other variable the gate or the export drivers read (`PREFLIGHT_ENV`,
  `EXPORT_ENV`) - a stray `RS_ALIGN_PARAMS` in a shell once failed four
  gate tests on an unchanged tree. A gate test takes the `preflight_on`
  fixture or passes its own `env=`, and injects `install_dir`,
  `metadata_dir` and `registry_reader`: it never reads this machine's
  registry, install or Metadata. A new variable `rs_preflight` reads goes
  into `PREFLIGHT_ENV` (`test_rs_preflight.py` checks the list against the
  module). [conftest.py header, review 2026-10-02]
- **Preset tests read the repository's own Metadata on purpose.**
  `test_export_presets.py` holds every export preset to what the
  export-frame probe showed (FINDINGS 2026-10-02) and starts nothing; a
  preset change and its test change land together. [its header]
- **The suite count lives in `CONTRIBUTING.md` ("Test baseline"), nowhere
  else.** Update that line in the same change that moves it; a stale count
  is how a broken tree gets inherited.
- **Run `python -m pytest testing -q`** (`py -3.13` is absent on some
  boxes; one offline skip, the geoid grid). ASCII-only output - the cp1252
  console crashes otherwise. [CONTRIBUTING.md "Environment"]
- **Campaign drivers and frozen notes are citation targets, not tests.**
  The `run_on2026_*.py` drivers (hardcoded data paths), the calibration
  ladder, the zone_9 harness and the Cesium depth probe were archived to
  `archive/campaign_drivers/` on 2026-10-04 (owner answer); a test never
  imports one - what a test needs from a driver moves into a module first
  (`feature_merge.plan_features` from run2's stage F).
  `docs/history/NA167_SESSION_NOTES.md` is frozen. Do not "fix" them into
  the unit suite. [CONTRIBUTING.md hard rule 9;
  archive/campaign_drivers/README.md]
- **`tools/probe_export_frames.py` is a live probe driver, not a test.** It
  boots RealityScan (instance `RSPROBE`) through `run_batch_script` and
  loads a real project; its `--out` is refused inside the repository,
  inside the project's folder or when not empty, and its evidence lives
  with the dive (`<NA167>/_run/probe_export_frames_2026-10-02`). Its unit
  tests are `test_probe_export_frames.py`: no RealityScan, a byte copy of
  the workflow script driving a fake executable. [both module docstrings]
