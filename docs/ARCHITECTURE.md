# Architecture — RealityScan_CLI

The module-by-module map of the repo. It is REFERENCE material: content
you look up when you touch a subsystem rather than something you must know
before the first change. `CONTRIBUTING.md` keeps the invariants and routes
here.

Grep this file; do not read it through.

---

**Entry points**

- `main.py` — interactive orchestrator over the `RSModule` framework
  (`module_base/rs_module.py`): Extract Images → Georeference → Preprocess
  Images → Batch Directory → RealityScan Alignment. `RS_MODULES` /
  `RS_NO_INTERACTIVE` env vars select modules without a TTY; a module
  reporting Success=False stops the chain (exit 1). Before the first
  module runs, `preflight_modules()` calls `RSModule.preflight()` on every
  enabled module (a no-op by default; `RealityScanAlignment.preflight()`
  gates `AlignZone.bat` - or the `RS_ALIGN_SCRIPT` variant - with the
  alignment, registration-export and flight-log params the run will read)
  and, if any refuses, exits with the gate's code (2 blocked, 3
  RealityScan absent, 4 asked wrongly) instead of the 1 of a failed
  module. A `PreflightError` raised later by a launch inside `run()` stops
  the chain with the same codes (`main.py` docstrings, 2026-10-02).
- `wildscan/` — TUI interaction portal (`py -3.13 -m wildscan`): intake,
  runnable model/export/publish stages over the same drivers. It CHECKS
  and never repairs: `session.run_preflight()` runs
  `rs_preflight.check()` over the union of the enabled stages' workflow
  scripts (`STAGE_WORKFLOWS`) plus the merge driver's two flight-log
  templates (`STAGE_PARAMS`), in the environment the children will see
  (`DRIVER_SET_ENV` dropped). `RunScreen` stops on a BLOCK before the
  first stage; `wildscan.plan` puts the verdict in `plan["preflight"]`,
  and each BLOCK is also a `preflight [BLOCK] ...` line in
  `plan["warnings"]`, which fails `--validate` (FIXABLE and WARN do not).
  The launchers gate - and repair - for real; a stage that exits 2, 3 or 4
  is reported as "Stage REFUSED, not run" with the gate's reading of the
  code (`app.PREFLIGHT_REFUSALS`) - offered, not asserted, since a
  rejected command line also exits 2. An export stage planned
  behind an earlier stage carries `--frame-from-workspace <root>`, so the
  driver reads the frame at launch (`session.planned_export_frame`).
- `merge_zones.py` — iterative component-merge driver (escalating
  mechanism/flags, per-attempt RealityScan.log snapshots + census,
  `merge_report.json`). `--resume` (default true) reuses converged clusters from a prior
  `merge_report.json` whose `run_fingerprint` matches the current inputs and
  settings (sidecars branch 2026-09-03; `testing/test_merge_resume.py`).
- `grow_zone.py` — incremental grow-from-neighbor driver, the workaround
  for zones that fail to align standalone.
- `run_models.py` — per-component model generation, scale-gated.
- `run_decimate.py` - decimates each component of a project ALREADY
  loaded in a running instance to a triangle budget, re-bakes adaptive 4K
  and exports one OBJ, by delegation through `Rs` - the one delegation
  path outside `RealityScanCLI`, which campaign drivers (NA167 `_run`)
  also build directly. `Rs(exe, name, work, workflow=, params=)` gates in
  ATTACH mode on construction (report in `work`), hands the app pins to
  the instance ahead of its first delegated command
  (`apply_preflight_pins`), and `Rs.export()` verifies the sidecars it
  wrote with `export_oracle` in the frame the driver set (`rs.frame`).
  Exports with `ModelExportParamsObj_MetricShifted.xml` (type 2) after
  pinning project and output CRS; `--local-frame` exports
  `ModelExportParamsObj_Metric.xml` (type 0). Exit 0 every component ok
  or skipped, 1 otherwise or a frame refusal, 2/3/4 a preflight refusal.
- The stage drivers (`merge_zones.py`, `grow_zone.py`, `run_models.py`,
  `finish_model.py`, `modules/export_deliverables.py`, `run_decimate.py`)
  share one shape since 2026-10-02: `drive()` gates the workflows it will
  launch as soon as its arguments are known - before prompts, scale
  measurement, checkpoints or the boot - and `main()` turns a
  `PreflightError`, from that gate or from any later launch, into the
  logged report and the gate's exit code (2/3/4): never a traceback, never
  the 1 that means "ran and failed". The launchers gate every launch
  again; an in-process memo makes an unchanged repeat free. Exit 2 is not
  the gate's alone: every driver parses with argparse, which exits 2 on a
  rejected command line (`export_deliverables` `parser.error()` for
  `--frame-from-workspace` with `--crs`; a missing required flag; a bad
  `choices` value in `finish_model`) - the log shows a report or a usage
  message (`wildscan/app.py on_run_finished` says the same). A refusal
  from a LATER launch comes after earlier workflows ran; only the refused
  one was not started.
- `publish_nira.py` / `publish_cesium.py` / `publish_batch.py` —
  deliverable publishers. Nira wants OBJ (not FBX) and refuses PLY point
  clouds. Cesium ion takes raw OBJ as `sourceType=3D_CAPTURE`, placed by
  `options.position` — see `modules/cesium_placement.py` below, and never
  publish without `--verify`. `publish_nira.py` (2026-10-02) runs
  `modules/export_oracle.py` on every sidecar and REFUSES on any BLOCK -
  a mesh must be coordinate type 2, a LAS/LAZ/E57 type 1 - uploads the
  `.rsInfo`/`.rcInfo` (the old filter took `.rcinfo` only) and only the
  textures the geometry references (no orphan `_unwrap` pages), refuses
  an OBJ of 2 GiB or more, over 200 M faces or a texture side over 32768,
  and has no bypass flag. `--dir` is ONE mesh folder; `--pointcloud-dir`
  adds the LAS (a point cloud can only join a Nira asset in its first
  upload); `--preset` / `--pointcloud-preset` / `--crs` / `--flight-log`
  feed the oracle; `--dry-run` needs no `nira.py`. `publish_batch.py`
  passes all of it per component (the georeferenced presets, `--crs` or
  the CRS of the zone-tagged flight log, `las/` when it holds a file).
  Both publishers read a hemisphere relabel record
  (`export_oracle.relabel_findings`, 2026-10-03): its provenance is logged
  as a WARN (`publish_cesium` also puts it in `--plan-json`), and a file
  edited or added after the relabel refuses the upload.

**RealityScan execution — the ONLY place RealityScan is executed**

`modules/realityscan_interface/`:

- `realityscan_cli.py` — unified execution layer (`RealityScanCLI`). All
  new RealityScan-invoking code goes through it. Owns executable discovery,
  per-instance lock files, marker-file hygiene (60 s retry for the
  getStatus/teardown handle race), progress tailing, stall warnings
  (`#timeout`-aware), and verified instance shutdown.
- **The preflight gate sits on every launch path** (2026-10-02; the
  checks are `modules/rs_preflight.py`, under Domain modules). A blocked
  gate raises `PreflightError` and NOTHING is started. It is never folded
  into a failed `WorkflowResult` - merge_zones' auto-model loop and
  run_models record a failed result and walk on - so only a driver's
  `main()` turns it into an exit code.
  - `RealityScanCLI.run_batch_script` (mode `boot`) and
    `run_attach_script` (mode `attach`) gate right after
    `assert_bat_safe`, before the lock, the leftover-instance `-quit` and
    the marker clear; the report is `rs_preflight_<stamp>.json` beside
    that launch's `output_<stamp>.txt` (a refused launch leaves only the
    report there; a `display_output` launch writes no `output_` file, so
    a report without a partner does not prove nothing started).
    `run_decimate.Rs` writes its report into its `work` folder. Every
    other gate passes no `log_dir` and leaves NO report file
    (`rs_preflight._record_gate`): the early gate in each driver's
    `drive()`, `RSModule.preflight()` and the hand-run `.bat` gate
    (`SetVariables.bat` runs `--gate` without `--log-dir`) - the lines in
    the log or on the console are their only record. The child's
    environment gets `RS_WORKFLOW`, `RS_PREFLIGHT_MODE`, `RS_PYTHON`
    (this interpreter, unless already
    set) and the handshake `RS_PREFLIGHT_DONE=<workflow>:<pid>:<nonce>`,
    which `SetVariables.bat` passes to Python and Python honours only
    while the launcher's token `%TEMP%\rs_preflight_handshake\<nonce>.json`
    exists and names the same workflow, pid and export frame, and that pid
    is alive. The token is removed when the child exits; a value left in
    a shell excuses nothing.
  - Hand-run `.bat`: the end of `SetVariables.bat` (its header is the
    contract). A production script sets `RS_WORKFLOW=%~nx0` (the
    attach-only `ModelToFinal.bat` also sets
    `RS_PREFLIGHT_MODE=attach`), calls it, and stops on a non-zero return:
    1 no RealityScan.exe, 2 blocked, 3 RealityScan absent, 4 asked
    wrongly, 5 the gate could not RUN (no interpreter proven with
    `-c "import sys"` - `RS_PYTHON`, then `py -3`, then `python` - or no
    `modules\rs_preflight.py`). Any other gate exit passes through as
    itself (`:preflightStopped`), so a gate that dies on an import stops
    the script with Python's 1, the code the contract gives "no
    RealityScan.exe"; only a code below 1 becomes 5. Never negative: `if
    errorlevel 1` is false for one. Boot versus reuse is MEASURED with
    `-getStatus`, never taken
    on trust. `startRealityScan.bat gated` boots or reuses only when
    `RS_PF_RC` is `0` (or the bypass is set) and the verdict was boot or
    reuse.
  - App pins are delivered ONCE per execution: `startRealityScan.bat`
    `:applyPins` on boot and on the reuse branch (one verified
    `-delegateTo` per pin, the list from `rs_preflight --pins --mode`,
    never parsed from the xml); the script's own `:applyPins` for
    `ModelToFinal.bat` (`attach_pins` in its `WORKFLOWS` row; the
    launcher only announces them); otherwise
    `apply_preflight_pins()` from `run_attach_script` and
    `run_decimate.Rs`, which raises `PreflightError` when a pin cannot be
    handed over. The boot line keeps its four `-set` as the floor for a
    bypassed gate.
  - The other hooks - `run_decimate.Rs`, `main.py`
    (`RSModule.preflight`), the stage drivers, wildscan - are in their
    entries above.
- `RS_CLI/Scripts/*.bat` — workflow definitions. Every operation runs
  through the shared `:run` subroutine: `-delegateTo %RS_INSTANCE%` →
  double `-waitCompleted` with a grace period → abort if
  `RS_CLI/Errors/errors.txt` is non-empty.
  - Production: `AlignZone` (canonical per-zone align — adds the zone,
    pins both CRS scopes from `RS_PROJECT_CRS`, replays the
    `RS_PRIOR_GROUPS_FILE` command file, applies EVERY
    `AlignmentParams.xml` key (refusing `app*` keys), imports the flight
    log LAST, aligns, saves the scene, then
    by DEFAULT runs the destructive in-session identity loop: per lap
    `-exportXMP` stems are harvested to `identity_r<K>`, the maximal
    component is renamed `<zone>_c<K>`, exported and deleted; membership
    = successive difference, census = manifest sum; quits WITHOUT saving;
    NO model generation. `RS_LEGACY_XMP_IDENTITY=0` selects the
    non-destructive alternative instead — `-exportLatestComponents`, then
    per component `-selectComponent` / `-renameSelectedComponent` /
    `-exportRegistration` into `<output>/identity/<zone>_c<K>.csv` using
    `RegistrationExportParams.xml`, read back by
    `capture_component_identities` (layout-driven). Which one is the
    default is open decision D1 — see hard rule 0),
    `MergeZoneComponents` (`.complist` of in-place `.rsalign` paths;
    merge|align mode; min size; `key:value` settings — driven iteratively
    by `merge_zones.py`), `GenerateModel` (mesh/cull/texture/simplify
    ONCE, on the merged component; applies `ReconstructionParams.xml`
    before `-calculateHighModel` once it exists; the deliverable unwrap is
    `Unwrapping_Simplified_AdaptiveTexel_16k.xml`, owner decision
    2026-10-02 "16K per Nira"), `ExportDeliverables` (per component, in
    one session: the Nira OBJ by parts, the Unreal FBX by parts, the dense
    coloured PLY and the Nira point cloud, into
    `<out>/<comp>/{obj,fbx,ply,las}`. The frame is ONE variable:
    `RS_ALLOW_UNPINNED_CRS=1` exports the type 0 `Local_*` twins and no
    LAS; anything else exports type 2 meshes and PLY and a type 1 LAS and
    REQUIRES `RS_PROJECT_CRS`, pinned as project and output CRS. A format
    folder that already holds files is refused before the boot. The tail
    runs `export_oracle` over every folder: exit 6 = exported and BLOCKED,
    7 = exported and NOT verified (no interpreter, georeferenced); an
    unverified local export still exits 0, since no publisher accepts
    type 0. `RS_EXPORT_SKIP_PLY` skips the PLY and the LAS together;
    `RS_EXPORT_MESH_SUFFIX` names the `<comp>_<suffix>` the OBJ and FBX
    come from - default `Simplified_Textured`, letters, digits and
    underscores only, else refused before the boot),
    `SaveProjectCopy`.
  - Boot/env: `startRealityScan`, `SetVariables`. Boot honors
    `RS_HEADLESS=0` for a GUI-visible instance.
  - Supporting/testing: `GrowZone`, `FlushCache` (sets retention 0 during
    the clear — the 7-day default kept 918 GB), and `ProbeExportFrames` (the
    export-frame probe of FINDINGS 2026-10-02, launched only by
    `tools/probe_export_frames.py` through `run_batch_script`: the
    driver writes one SCRATCH preset per case and a case-list file into
    its `--out` - refused inside the repo, inside the project's folder or
    when not empty - and the script loads the project, runs every case,
    and quits WITHOUT saving; a failed case is recorded and the session
    goes on. The driver fingerprints the registry Workspace values around
    the session through `rs_preflight.read_workspace_value` (`--snapshot`
    writes only into a directory that holds a probe plan; `--log-dir` is
    refused in the repo and the project's folder too), defaults to
    instance `RSPROBE`, and with `--analyse DIR` redoes only the analysis
    into `probe_results.json` / `probe_report.md`. The one probe left in
    Scripts, and the one with a `WORKFLOWS` row). `AlignImageList`,
    `SequentialAlignGrow`
    and the `ProbeSubsetAlign*` / `ProbeLockAlign` probes now live in
    `archive/legacy_scripts/`, and so, since 2026-10-03, does `NightGrow`
    (the attach-only seed-growth primitives of ONE overnight campaign,
    2026-08-11/12, whose only caller `run_workbench_night.py` is in
    `archive/campaign_drivers/`): its mode dispatch had been broken since
    ef4a331 - seedpass / mergefinal / addorphans / deletesecond ran an
    inline censuslight copy, reported OK and left `-exportXMP` poses in the
    image tree - and nothing in production reached it (FINDINGS 2026-10-03
    [HARNESS]). Since 2026-10-04 (owner answer "yes" to archiving the other
    one-offs; FINDINGS 2026-10-04 [HARNESS]) so do `GuiWorkbench` (an
    orphan of the same campaign), `CalibCellAlign` (the closed ON2026
    calibration ladder; its driver `run_calib_ladder.py` is in
    `archive/campaign_drivers/`), the seven `ProbeCalibGroups*` /
    `ProbeExportSettings` / `ProbeFlightlog5-6` probes of 2026-08-08 (they
    cleared `RS_WORKFLOW` and gated base scope), `AlignImagesFromFolder`
    (DEPRECATED since 2026-07-23; its only caller, the zone_9 harness
    `run_zone9_tests.py`, is archived with it). Each lost its `WORKFLOWS`
    row with the move; `test_rs_preflight.py` `ARCHIVED_SCRIPTS` holds each
    out of Scripts. `ComputeModel` (the mesh-only
    front half of the ON2026 per-feature chain; the one script with
    `RS_MESH_DETAIL=normal`) followed on 2026-10-06 (owner "Accept all
    three open"; FINDINGS 2026-10-06 [HARNESS]). Not archived: the owner's
    untracked `GenerateModel.bat.before-7pass-adaptive` backup, which stays
    in Scripts until the owner says otherwise (its condition, "once the
    7-pass recipe is committed", is met as of 2026-12-16 and is an open owner
    question).
  - **`ModelToFinal` is the one exception to the `:run` boot pattern.** It
    finishes a mesh that ALREADY exists (texture → simplify → unwrap →
    reproject → export → save) and **attaches** to a running instance
    instead of booting one: it deliberately does NOT call
    `startRealityScan.bat`, because that script issues
    `-newScene -deleteAutosave` when `-getStatus` finds an instance already
    running, which would destroy the very scene it was asked to finish. It
    delegates to `%RS_TARGET%` (not `%RS_INSTANCE%`), accepts `*` as the
    instance, and gates on the `lastError:` + `rev:` fields of `-getStatus`
    rather than `errors_<instance>.txt` — that marker file only exists for
    an instance booted by `startRealityScan.bat`, so a GUI or Epic-Launcher
    instance never writes one. `finish_model.py` is its driver. Use
    `GenerateModel` for the normal path where the pipeline owns the
    instance and computes the mesh itself. **FRAME: LOCAL** (2026-10-02):
    every export preset it picks is coordinate type 0
    (`testing/test_export_wiring.py` holds them to it), so what it writes
    is an engine or inspection model and never a publishable deliverable.
    `RS_PROJECT_CRS` (`finish_model.py --crs`) pins project and output CRS
    before the export, as a label. After the save the tail verifies the
    export folder with `export_oracle` as a local export: a BLOCK exits 6
    (scene saved, files left); with no interpreter it says EXPORT NOT
    VERIFIED and exits 0. `finish_model.py` verifies again, reads the
    frame from the preset BEFORE the attach (a georeferenced one would need
    a CRS; `--local-frame` against one is refused), and refuses an
    `--outdir` that already holds another export - the oracle reads the
    whole folder against the run's one preset.
- `RS_CLI/Errors/ErrorWriter.bat` — invoked by RealityScan itself
  (`appProcessAction=ExecuteProgram`); appends every completion to
  `results.log`, failures to `errors.txt`. `ErrorWriterLaunch.vbs` is the
  GUI-subsystem launcher that keeps console windows from popping.
- `RS_CLI/Metadata/*.xml` — parameter presets passed to CLI commands.
  Documented profile by profile in
  `docs/rs-reference/09-xml-parameter-files.md`.
  `RegistrationExportParams.xml` (sidecars branch, 2026-09-03) is the
  `-exportRegistration` preset for the non-destructive identity capture:
  its `calexFileFormatId` resolves against `calibration.xml` in the
  RealityScan INSTALL dir, so `flightlog_format.install_all_managed()` +
  `assert_calibration_format_installed()` run before every AlignZone;
  override the path with `RS_REGISTRATION_PARAMS`.
  Since 2026-10-02 the preflight reads their CONTENT.
  `Metadata/_gui_reference/manifest.xml` gives each preset one row
  (`file`, `panel`, `style`, `rules` = `strict` | `legacy` | `export`,
  `frame` on export rows, `<require key= value=/>` pins), and the owner's
  GUI exports beside it, committed verbatim as `<panel>_<style>.xml`, are
  the key UNIVERSES a preset must name in full - per style, never
  borrowed from another style; a missing one is one WARN naming the
  export still owed. A new case is one GUI export plus one row. The
  manifest's own shape is checked (`load_manifest`): an unknown element
  or attribute, a row named twice, a `<require>` without key and value,
  or an export row without `frame` stops every check that needs it
  (`manifest-invalid`, BLOCK) - a misspelled attribute is a check not
  made.
  `AppSettingsPins.xml` holds the five app-global pins the launchers
  apply (never the instance-specific `appProcessExecCmd`).
  `ReconstructionParams.xml` does not exist until the owner exports the
  Reconstruction panel (a WARN until then). Export profiles: type 2
  "Shifted project output", zero rotation, unit scale for the
  deliverable meshes and the dense PLY (`OBJ_NiraParts`, `FBX_Parts`,
  `PLY_DensePoints`, `Obj_MetricShifted`), type 1 for
  `LAS_ProjectOutput`, type 0 for the `Local_*` twins and every other
  export preset (`Obj`, `Obj_Metric`, `ModelExportParams.xml`, the
  FBX/GLB variants ModelToFinal uses); no preset may carry 3. The values
  are probe-proven (FINDINGS 2026-10-02, export-frame probe) and
  test-pinned (`testing/test_export_presets.py`); the deviations the
  owner signed off on 2026-10-03 are listed in the manifest under "THE
  OWNER SIGN-OFFS, GIVEN 2026-10-03". The gate rewrites a drifted
  `<require>` or frame on the next run (one-time `<file>.xml.bak`, gitignored), so a hand edit
  against the manifest does not survive. Preset comments carry no double
  quotes (the `.bat` side's `for /f` splits on them) and no `--` (an XML
  comment cannot hold one).

**Domain modules**

- `modules/camera_registry.py` — single source of truth for the FOUR
  physical rig cameras (Zeuss rect 23mm, Port fisheye 14mm, Cinema rect
  17mm, Starboard fisheye 14mm; legacy cammid/camlower/camupper and WCA
  P/C/S###C filename families). Calibration XMP content and the pose-sidecar
  sanitize/census live here. Mount geometry stays per-cruise in the
  georeference module.
- `modules/flight_logs.py` — flight-log discovery (`find_flight_log`, the
  ONLY way any stage locates a log on disk) and per-cruise CRS generation
  (`write_flight_log_params`: UTM zone parsed from the log's filename tag →
  EPSG → FlightLogParams XML; never hand-edit the template's zone).
  Consumers match by NORMALIZED BASENAME. Architecture and the P1/P3/P4
  probe closures: `docs/FLIGHTLOG_ARCHITECTURE.md`.
- `modules/flightlog_format.py` — guarantees the flight-log FORMAT is
  installed where RealityScan looks. Format GUIDs (`gpsLogFileFormat`)
  resolve against `flightlogs.xml` **in the RealityScan install
  directory**, not this repo, and a missing GUID does NOT error — the
  import falls back and silently DROPS the columns that format defined.
  `assert_format_installed()` runs before every import and SELF-HEALS by
  merging the repo's formats. It also manages `calibration.xml`
  (registration export). Both install files are reverted by RealityScan
  updates, which is why repair is code, not a chore (this bug shipped
  twice — see FINDINGS 2026-08-16). Since 2026-10-02 presence is not
  enough: a repo format the install carries with an OLDER layout under the
  same GUID resolves, then parses by the old columns, exit 0 - so that one
  block is REPLACED (`mismatched_formats`; text-level splice, verified,
  atomic swap with an in-place fallback). A STOCK format - one the
  one-time `<file>.bak`, the file as first found, defines - is never
  rewritten; a hand-merge that predates any `.bak` cannot be told from
  stock, so the operator vouches for it once with `python -m
  modules.flightlog_format --install --replace GUID`, recorded in
  `<install file>.vouched` so every later repair still treats it as ours.
  `--install-dir DIR` names a non-standard install (`INSTALL_DIRS` is
  derived from `realityscan_cli.EXECUTABLE_CANDIDATES`); `repair=False` on
  both asserts checks without touching the install and names the repair
  command. A refused write says WHY: a sharing violation (RealityScan
  holds the file - close it) is told apart from a missing elevation (the
  one-line Administrator command). It is also the one reader of params
  XML CONTENT, `read_entries()`: a duplicate key, an entry without a key
  or a value, a non-`<entry>` child or a nested entry is a
  `ParamsXmlError`, never a silently shorter dict. `modules/rs_preflight.py`
  reaches the install repair through it.
- `modules/rs_preflight.py` - verifies, BEFORE RealityScan is asked to
  do anything, that it will read the settings the pipeline believes it
  gives it (NA167, 2026-10-01: every deliverable exported in local
  coordinates off a preset nobody had read, exit 0). Stdlib-only at
  import - the hand-run `.bat` files call it with whatever Python they
  find. Six tiers: `install` (RealityScan.exe resolves in
  `RealityScanCLI.find_executable`'s order; the registry's build - an
  unknown one is a WARN, never a dead end), `first-launch`
  (`lastRunVersion` / `isCleanInstall`: a RealityScan never started under
  this account BLOCKS a boot - a headless instance would wait behind its
  first-run dialog forever), `install-xml` (every format GUID an
  in-scope params file names, plus the repo's own formats, checked
  against the install's `flightlogs.xml` / `calibration.xml`:
  `format-missing` / `format-stale` FIXABLE; `format-stock-differs` (the
  pristine `.bak` defines it) / `format-unproven` (no `.bak`) never
  rewritten, a BLOCK when the execution names the format and a WARN
  otherwise - vouch with `--replace GUID`; `format-undefined` BLOCK),
  `params-xml` (exists, parses, no BOM, no duplicate key; the format key a
  flight-log or registration params file must name; a set-list file read
  the way its workflow's `for /f` loop reads it - `cmd_set_list()`
  emulates both loops in the tree, and a file the loop would read
  differently from `read_entries()` is `params-cmd-unreadable` (BLOCK), an
  `app*` key in a file the every-key loop applies `params-app-key`
  (BLOCK: that loop stops the workflow on it after the boot); the
  manifest's frame (`export-frame`) and `<require>` values
  (`params-drift`), both FIXABLE on a Metadata file the manifest has a
  row for (a type 3 or unknown type with no row is a BLOCK to edit);
  every key of its universe), `app-settings` (`AppSettingsPins.xml`
  against the stored `appConfig`, read KEY_READ through an alias map,
  never written; `pin-differs` FIXABLE where the pins are applied, else a
  WARN under `hybrid` and a BLOCK under `refuse`) and `reconstruction`
  (for the workflows that run `-calculate*Model`). Severities BLOCK /
  FIXABLE (the
  gate repairs it) / FIXED / WARN / OK. `check()` only reads; `gate()`
  repairs what the policy allows, logs each repair `[FIXED]`, and raises
  `PreflightError` when anything still blocks.
  - Policy: `REPAIR_POLICY = 'auto'` (owner decision 2026-10-02: repair
    everything repairable, every execution, unattended - no manual step in
    the loop).
    `RS_PREFLIGHT_REPAIR=hybrid` still repairs files but keeps the app
    pins off a reused or attached instance; `refuse` repairs no file
    (`_fixable`): a drifted Metadata value or frame is a BLOCK naming the
    `--fix` command, an install format the execution names a BLOCK naming
    the `flightlog_format` repair command, one it does not name a WARN
    (`soft`), and a `pin-differs` on a reused or attached instance a BLOCK
    that says to set the value in the RealityScan GUI or run with
    `RS_PREFLIGHT_REPAIR=auto`. A boot gets all five pins under every
    policy (`pins_applied()`: `mode == 'boot' or policy == 'auto'`; FIXABLE,
    applied by `startRealityScan.bat :applyPins`). Any other value is a
    usage error, never a silent default.
  - Repairs: a drifted manifest value, frame or BOM in a Metadata params
    file (text-level, comments kept, one-time `.bak`); a missing or stale
    repo format in the install xml (through `flightlog_format`). The app
    pins are `-set` arguments the LAUNCHERS apply. In reuse or attach mode
    a format THIS EXECUTION NAMES (in-scope params) that was written
    underneath a running instance BLOCKS (`instance-restart`) on every
    call while a RealityScan process running from this execution's
    `RealityScan.exe` is older than the file (`_instances_predating`) -
    restarting it clears it; a WARN (`instance-age-unknown`) when that age
    cannot be read. A repo format nothing in scope names is at most a WARN
    on the call that repaired it and is not compared with running
    instances after that, and a named format the pristine `.bak` defines
    is not judged - so a reuse or attach of a
    workflow that names no flight-log or registration format
    (`ModelToFinal.bat`, `ExportDeliverables.bat`) is not refused for it.
  - Scope = what the execution reads: the params paths the launcher
    passes (`params_in_args`), plus the script's `WORKFLOWS` row -
    `params`, argument-dependent `fallback` (only when the caller passes
    none), env `overrides` (`RS_ALIGN_PARAMS`, `RS_REGISTRATION_PARAMS`,
    `RS_GROW_FLIGHT_LOG_PARAMS`, `RS_MERGE_FLIGHT_LOG_PARAMS`),
    `set_list_keys` (no shipped row has one since 2026-10-03: GrowZone
    carries AlignZone's every-key loop - so did CalibCellAlign and
    AlignImagesFromFolder until they were archived 2026-10-04 - owner
    decision "conservative
    accuracies"; a row that brings the old `sfm`/`lis` filter back gets
    `params-partly-applied`, a WARN, and `test_rs_preflight`'s loop
    census refuses one in the tree), `attach_pins` (ModelToFinal, the
    one attach script since NightGrow was archived 2026-10-03: the script
    delivers the pins itself, so
    `run_attach_script` asks `applies_attach_pins()` and only announces
    them - one delivery), and `local_frame` twins
    picked by `RS_ALLOW_UNPINNED_CRS` exactly as the script picks them
    (`export_frame()`). An `RS_ALIGN_SCRIPT` variant is scoped as
    AlignZone. A script with no row is a WARN (`workflow-unknown`): a new
    workflow gets a row.
  - Memo: in-process, keyed on exe, mode, scope, policy, the registry
    digest and `(mtime_ns, size)` of every file in scope; a blocked or
    repairing result is never memoised.
  - CLI: `python -m modules.rs_preflight --check | --gate | --fix |
    --pins | --verify-export DIR`, with `--workflow NAME|all|base`
    (repeatable), `--params XML`, `--mode boot|reuse|attach`,
    `--metadata-dir`, `--install-dir`, `--exe`, `--log-dir`, `--json`.
    Exit 0 ok, 2 blocked, 3 RealityScan absent, 4 usage (5 comes only
    from `SetVariables.bat`, and so does 1 - except the 1 of an
    interpreter that crashed, an uncaught exception). `--check` defaults
    to every workflow and
    never writes; `--gate` defaults to `RS_WORKFLOW`, else base; `--fix`
    forces `auto` and ignores a bypass or handshake left in the shell;
    `--pins` prints the pins for `--mode` (nothing when the policy keeps
    them off it); `--verify-export` hands the folder to `export_oracle`.
  - Bypass: `RS_PREFLIGHT=off` (one word, any case) and nothing else - a
    banner, a report marked BYPASSED, nothing verified. `bypassed()` is
    the one definition (blanks stripped); `gate()` and
    `wildscan.session` ask it, and `SetVariables.bat`, which has to decide
    before any interpreter exists, normalises the value the same way. The
    handshake is under `realityscan_cli.py` above.
  - `EXPORT_PROFILE_SEVERITY = BLOCK` since the export-frame probe; `WARN`
    is the staging value for the next time a profile has to stay wrong
    until a probe says what is right.
- `modules/export_oracle.py` - did RealityScan export what the preset
  asked for. RealityScan exits 0 while applying no setting, and the only
  record of what an export did is the `<ModelExport>` echo in its
  `<model>.<ext>.rsInfo`; this compares that echo with the preset that
  produced it and checks the frame the export landed in, from files
  alone (no RealityScan, no network, no registry). A pairing is OBSERVED,
  and a mismatch BLOCKS, only where the echo was seen to follow the key at
  two values on that format (coordinate type, scale, rotation, by-parts,
  vertex normals, number format, tile type, the layers on OBJ). Most of
  that evidence is the export-frame probe; scale is the NA167 2026-10-01
  exports (`Obj.xml` 100 against `Obj_Metric.xml` 1, same model, same
  day), and type 3 is NA165 (module docstring, OBSERVED). An ASSUMED
  pairing is a WARN (move/anchor, though a non-zero anchor on type 1 or 2
  is refused outright; the texturing master switch; a layer asked for and
  not written; normals off on an FBX or PLY; a layer written against its
  key on an FBX). Type 0 BLOCKS (`type-local`) unless `--allow-local`
  (then a WARN, `local-frame`), type 3 always (`type-same-as-xmp`), a
  type 1 PLY always (`ply-float32`); an echoed type other than the
  preset's is `type-not-applied`, one other than `--expect-type`
  `type-unexpected` (BLOCK, said once - not on top of a type already
  refused). A type 2
  offset is read by `read_shift()` only in the observed form
  (`1 0 0 E 0 1 0 N 0 0 1 Z 0 0 0 1`, translation in the last column;
  anything else BLOCKS "run the probe") and must land inside the CRS
  area of use and the padded nav envelope; type 1 coordinates are read
  from the file (LAS header, OBJ `v`, FBX vertices). A miss in the other
  hemisphere of the UTM zone is `wrong-hemisphere`
  (`cesium_placement.diagnose_hemisphere`). By parts = one sidecar per
  part, never a set-level one. `verify_dir()` adds model presence,
  sidecar agreement and `whole-and-parts`; zero sidecars is not a pass.
  An OBJ whose `f` lines differ from its own header count, or a LAS that
  is not a complete point cloud, is `model-truncated` (BLOCK).
  `unreal_readiness()` counts faces and texture pages per part (OBJ by
  streaming, binary FBX by `fbx_census`) against Nanite's 64 material
  slots and a 40 M-face guideline. What it cannot check is the Unreal
  import itself (FINDINGS 2026-10-02, Unreal 5.7.4 entry): the classic
  FBX importer leaves Convert Scene Unit OFF and the mesh lands 100x
  small, so it must be turned ON; the type 2 offset exists only in the
  `.rsInfo`, so the actor is placed from `<transformToModel>` x 100 cm
  (from a local site origin); a scripted commandlet import needs
  `Interchange.FeatureFlags.Import.FBX False`. `exportVertexColors` is
  never compared (the probe's coloured PLY and LAS both echo 0). CLI:
  `python -m
  modules.export_oracle DIR [--preset XML] [--crs epsg:N] [--flight-log
  TXT] [--expect-type 0|1|2] [--allow-local] [--json]`, exit 0 ok, 2
  blocked, 4 usage. Called by `export_deliverables`, `finish_model`,
  `run_decimate.Rs.export`, `publish_nira`, the tails of
  `ExportDeliverables.bat` / `ModelToFinal.bat` and `rs_preflight
  --verify-export`. A folder under a `hemisphere_relabel.json` is verified
  under the code it was relabelled to, plus `relabel_findings()`: one
  `relabelled-hemisphere` WARN per record (keyed on the record's path in
  `verify_dir` results), and a BLOCK for a sidecar or LAS edited or added
  after the relabel, a recorded file that is gone (`relabel-missing`),
  or an interrupted or unreadable record. Every georeferenced LAS is also
  held to its OWN coordinate system (`las_georeferencing`: GeoKeys or
  WKT), which a LAS reader places it by and must be the sidecar's
  (`las-crs-mismatch` / `las-crs-unverifiable`, review 2026-10-03).
  `parse_rsinfo` reads each label as an attribute OR a child element: a
  32753 export writes the PROJ string as an element, and `crs_proj` was
  silently None for every one of them until 2026-10-03.
- `modules/mesh_topology.py` (2026-10-03) - is an exported mesh
  manifold, answered from the file. RealityScan's Check Topology has no
  CLI command (rs-reference 02, 10 sec. 6.2), and the owner's NA167
  deliverable (2026-10-03: "smallest manifold mesh and reprojected") is
  defined by it, so this reads EVERY face of an OBJ (streamed, every `f`
  token form) or PLY (ascii, binary little/big endian) and counts by
  vertex index: boundary edges and loops, non-manifold edges (> 2
  faces) and vertices (more than one fan), inconsistent orientation,
  degenerate (excluded from every other count) and duplicate faces,
  components, Euler characteristic, up to 5 samples per defect.
  Manifold = 0 non-manifold edges and vertices (holes allowed);
  watertight = manifold and 0 boundary edges. A by-parts set
  (`<stem>_NNNNNNN`) is judged WELDED along matched boundary edges (exact
  end coordinates; face direction settles zero-length and doubled edges;
  anything ambiguous is left open, never merged): a seam vertex can look
  pinched inside one part. A coordinate two parts hold that no weld joins
  makes the set NOT JUDGED (review 2026-10-03: a face lying on another
  part shares no boundary edge with it and passed; coordinates cannot
  weld it, RealityScan writes distinct vertices at one printed position).
  RealityScan's own 048 by-parts OBJ is NOT JUDGED (2 such coordinates;
  its one-file twin is manifold), so judge a deliverable from ONE-file
  exports. Stdlib + numpy, no RealityScan. CLI: `python
  -m modules.mesh_topology <file|dir> [--json]`, exit 0 every mesh
  manifold, 2 one is not, 4 usage or a mesh not checked (unreadable,
  FBX/glTF/DAE, a set not judged, no mesh at all). Imported LAZILY by
  `export_oracle` only when asked: `verify_dir(..., topology=True)` /
  `--topology` adds INFO `topology` counts and BLOCKs `non-manifold`,
  `topology-unreadable`, `topology-unchecked` (a format it cannot read, or
  a set not judged). Off by default and no export driver asks for it, so
  every existing caller is unchanged.
  Measured 2026-10-03: ~5 s for the 3.5 M-face 048 OBJ, ~110 s and
  2.6 GB peak for 70 M triangles. [FINDINGS 2026-10-03, topology]
- `modules/hemisphere_relabel.py` (2026-10-03) - the ONLY sanctioned edit
  of RealityScan's georeferencing labels: remedy (A), the owner's decision
  for NA167 H2075 (FINDINGS 2026-10-03). `relabel_directory()` turns an
  export made under one hemisphere's twin of a WGS 84 UTM zone into the
  other's: in each `.rsInfo` the three label strings (name, PROJ string,
  WKT; RealityScan's own text from its `epsg.xml`, read-only, or from a
  native sidecar) and in a type 1 LAS the 8-byte GeoTIFF false northing -
  every other byte kept. It refuses anything that is not exactly that
  (non-twins, types 0 and 3, half-relabelled folders, unknown LAS
  layouts, `.laz`, other formats, a zone-tagged log naming the source,
  an export that is a plausible place under its current label without a
  tag naming the target), judges the result with `export_oracle` before
  writing and again after (rolling back byte-identically on a failure),
  and records who / why / when / every file's sha256 and the exact bytes
  replaced in `DIR/hemisphere_relabel.json`, so `--undo` restores the
  originals with no backup copies. `preflight()` answers, before an
  export, whether a relabel could run on this machine. Never automatic:
  `--reason` (or `--reason-env`, the `.bat` route) and the dive's flight
  log are required (only the nav envelope catches a wrong zone), and only
  `export_deliverables --relabel-to` or a hand run invoke it. A file that
  cannot be read while planning is a refusal; `--undo` also removes the
  tool's own leftover `*.relabel-tmp` files, record or not. CLI: `python
  -m modules.hemisphere_relabel DIR --from epsg:32753 --to epsg:32653
  (--reason TEXT | --reason-env NAME) --flight-log TXT [--dry-run]
  [--json]`, `DIR --undo`; exit 0 done (or already), 2 refused, 4 usage, 1
  a rollback or undo that did not finish.
- `modules/prior_groups.py` — calibration/lens prior GROUPING applied
  in-session instead of via calibration XMPs beside the images.
  `write_command_file(image_root, dest)` turns the `camera_registry`
  filename families present under `image_root` into one
  `-deselectAllImages` / `-selectImage "<regexp>"` /
  `-setPriorCalibrationGroup <n>` / `-setPriorLensGroup <n>` block per
  family, written as a command FILE (hard rule 8) that
  `realityscan_interface.py` hands to `AlignZone.bat` through
  `RS_PRIOR_GROUPS_FILE` (unset when no family is recognised, so a stale
  file is never replayed; generated from the pool root in pool layout).
  Grouping only — numeric intrinsics come from the flight log's
  `FocalLength` column (or, on main's default path, the calibration XMP).
  **OPEN DECISION D1** (FINDINGS `[RECON] 2026-09-03 - prior-groups
  claim: main and remove-xmp-sidecars disagree`): main measured
  `-setPriorCalibrationGroup` as silently non-functional from the
  delegated CLI (2026-08-08, solved-focal-equality oracle); the sidecars
  branch ran NA168 H2080 and NA165 H2063 with this delivery in the
  workflow but never measured the effect. Treat neither claim as settled.
- `modules/calibration_sidecars.py` — per-eye approximate calibration XMPs
  from manufacturer values, plus the sensor registry. The A/B/C ladder
  verdict (prior content collapses registration) is in `docs/log/FINDINGS-2026-Q3.md`
  (2026-08-09). Its
  one production importer, the ON2026 run3 driver, was archived 2026-10-04
  (`archive/campaign_drivers/`); `testing/test_calibration_sidecars.py`
  still covers it.
- `modules/preprocess_images/` — canonical CLAHE / white-balance transforms
  + the pre-alignment preprocessing module (default CLAHE 2.0/8×8,
  validated on zone_9 — baseline aligns to nothing on this imagery). The
  only implementation: the A/B variant grid that imported the transforms
  from here (`archive/campaign_drivers/preprocess_variants.py`, archived
  2026-10-04 with its harness) never kept a copy; keep it that way.
- `modules/image_batcher/batch_directory.py` — zone batching. Note the
  duplicate-path identity problem: copying overlap images into two zones
  gives one trajectory row two physical files.
- `modules/scale_oracle.py` — metric-scale measurement and the 0.90–1.10
  acceptance band. Fused components need the correspondence-free method
  (`archive/campaign_drivers/run_h2024_fused_models.py`), since merge-scene
  XMP exports are ordinal.
- `modules/component_analysis.py`, `modules/component_manifest.py` —
  component census, membership, and border logic.
- `modules/workspace_census.py` — workspace-level census: what components,
  models and exports exist on disk for a project, and the name mapping
  persisted at capture time.
- `modules/feature_merge.py` — 3D extents, feature-box assignment, and
  merge planning that reports what it can and cannot glue.
  `plan_features` is the stage-F policy of the ON2026 run2 driver (refuses
  an unconfirmed `features.json`, an empty set, and a set with NO
  component locatable by the nav, C-20260827-06), moved here when that
  driver was archived (2026-10-04). No production caller since; tested by
  `testing/test_feature_merge.py`.
- `modules/align_fingerprint.py` — align-input fingerprinting, so retries,
  resumes and merges are nav-aware.
- `modules/export_deliverables.py` - the Python side of the export stage,
  and the frame / CRS / verify helpers every export driver shares
  (`finish_model.py` and `run_decimate.py` import them). THE FRAME
  (2026-10-02): `resolve_frame()` takes the CRS from `--crs`, else the
  zone of a tagged `--flight-log` (`flight_log_<zone><band>_UTM.txt`),
  else `RS_PROJECT_CRS`; a georeferenced export with none is a
  `FrameError` naming both remedies, a `--crs` that disagrees with the
  log's zone is refused, a value not shaped `authority:id` is refused
  (it is expanded unquoted in cmd), and any flight log, tagged or not,
  gives the nav envelope. `--local-frame` is the one alternative:
  `apply_frame()` sets `RS_ALLOW_UNPINNED_CRS=1` for it ONLY and removes
  it otherwise, so a value left in a shell cannot turn a driver's export
  local - one variable, because a frame name beside the permission admits
  "georeferenced, CRS not pinned", the NA167 failure itself.
  `--frame-from-workspace ROOT` reads the frame at launch
  (`workspace_frame_args`: `--crs` and `--flight-log` from the
  workspace's zone-tagged log, else `--local-frame`; never combined with
  those flags). `existing_exports()` refuses, before the gate and the
  boot, format folders that already hold files: the census and the oracle
  would take them as this run's (the NA167 whole OBJ beside a by-parts
  re-export failed as "preset not applied"; a re-model with fewer parts
  left stale parts to pass), and deliverables are never overwritten -
  move them aside. After the `.bat`: `missing_exports()` (the census,
  `expected_kinds()` - `las` dropped in the local frame, `ply` and `las`
  under `RS_EXPORT_SKIP_PLY`), then `verify_deliverables()` -
  `export_oracle` per `<comp>/<kind>` against `GEOREFERENCED_PRESETS` /
  `LOCAL_PRESETS` and the coordinate type each must carry. Any BLOCK is
  exit 1 with the files left on disk; the `.bat`'s 6 and 7 are read as
  "exported, judge the files" (`EXPORTED_EXIT_CODES`). `run_export()`
  raises `PreflightError` when the launcher's gate refuses, never a
  failed result a caller could record and walk past. REMEDY (A)
  (2026-10-03): `--relabel-to <real CRS>` (`resolve_relabel`, which
  requires `--flight-log` and `--relabel-reason`) pins the
  export to its UTM twin, checks before the boot that
  `hemisphere_relabel` loads and `preflight()`s clean, hands the `.bat`
  `RS_EXPORT_RELABEL_TO`, `RS_EXPORT_RELABEL_REASON` (read by the tool by
  name) and `RS_EXPORT_FLIGHT_LOG` (`apply_relabel`; all removed without
  the flag), and after the run relabels every format folder
  (`relabel_deliverables`) BEFORE verifying it under the real CRS; any
  refusal is exit 1 with files and records kept. `--keep-project`
  (`RS_EXPORT_KEEP_PROJECT=1`) skips the residual sweep and the `-save`.
  `--mesh-suffix SUFFIX` (`check_mesh_suffix`, `apply_mesh_suffix`) sets
  `RS_EXPORT_MESH_SUFFIX` so the OBJ and FBX come from `<comp>_SUFFIX`
  (NA167's deliverable is `_Smoothed_Textured`); refused before the gate
  unless ASCII letters, digits and underscores, and removed without the
  flag, so a shell value never picks the mesh. Nothing before the boot
  checks that the project holds the model.
- `modules/cesium_placement.py` — where a mesh belongs on the WGS84 globe.
  Reads the export's `.rsInfo` for the CRS and `transformToModel`, DERIVES
  which reading of that matrix is correct (validated against the CRS area of
  use, the dive's nav envelope, and a determinant test that rules out
  mirrored readings), then converts the anchor's SEA-SURFACE depth to an
  ELLIPSOIDAL height through EGM2008 and localises the mesh into East-North-Up
  metres. **The vertical is the whole point:** `geoall.py` writes
  `-abs(kalman_depth)`, i.e. a depth below the sea surface, and Cesium reads
  every height as above the ellipsoid — the gap is the geoid undulation, up to
  +72.7 m on this repo's own data. PROJ silently applies a ZERO correction
  when the geoid grid is missing, so every transformer here passes
  `allow_ballpark=False`. A valid CRS label does not put the vertices in
  that CRS (2026-10-02): the coordinate type is read first and type 0
  (Grid plane, local - NA167 H2075 under `epsg:32653` with an identity
  matrix was planned on the equator) and type 3 (Earth-centred under a
  stale label - NA165 H2060) are refused outright
  (`assert_placeable_type`); an identity `transformToModel` ("already
  global") is VALIDATED like any candidate reading (`_validate_global`:
  CRS area of use and the nav envelope padded `NAV_ENVELOPE_PAD_M` = 25 m,
  because the seafloor lies below the cameras); the planned extent is
  bounded by `MAX_PLAUSIBLE_EXTENT_M`. A miss that moving the northing by
  the 10,000,000 m UTM false northing would cure is diagnosed by
  `diagnose_hemisphere()` and refused with its cause (`HemisphereMiss`):
  `import` - the alignment was georeferenced under the other hemisphere's
  zone, as every NA167 H2075 alignment was (53N numbers under 53 SOUTH);
  re-exporting reproduces it, and the two remedies (A relabel, B
  re-georeference) were the owner's decision, FINDINGS 2026-10-02 - (A)
  chosen 2026-10-03, `modules/hemisphere_relabel.py` above -
  `label` - a correct dive exported under the wrong twin of its zone;
  re-export pinned to the other EPSG - or `either`, when nothing given
  rules one out (cheap check first). `_hemisphere_cause` decides it from
  evidence that is not the export: the zone tag of the flight log's NAME
  (`crs_for_flight_log`) - equal to the export's label is `import`, the
  twin is `label` - or, with no tag, the geometry: a position as written
  that lies outside the twin zone's area of use as well is `import`
  (NA167: its `flight_log_53N.txt` is untagged, and 84.3 S, 124.4 E is
  past 80 S and west of zone 53; FINDINGS 2026-10-02 "Wrong
  hemisphere"). Tags are MGRS bands: `55S` is band S, NORTHERN. A
  diagnosis, never a correction: the mesh is still refused, and
  `export_oracle` uses the same function.
- `modules/file_metadata_parser.py` — image metadata extraction.
- `module_base/settings_store.py` — persists last-entered prompt answers to
  `rs_settings.json` (repo root, gitignored) and offers them as defaults.
  All user-facing path prompts must go through it.

**Standalone / retired**

- `tools/` — standalone utilities, not pipeline drivers. Each runs as
  `py -3.13 tools/<name>.py` from the repository root and puts the root on
  `sys.path` itself; the package marker lets the suite import them
  (`from tools import geoall`).
  - `geoall.py`, `poses2flightlog.py`, `decimator.py`, `timestamp_rename.py`,
    `organize_by_date.py` — data prep; they do not invoke RealityScan.
  - `scale_oracle.py` — command-line report of `modules/scale_oracle.py`:
    one row per component of a components folder, with the scale gate's
    verdict.
  - `probe_export_frames.py` — the export-frame probe driver; launches
    `ProbeExportFrames.bat` through `RealityScanCLI.run_batch_script`
    (hard rule 1), never its own process.
- `archive/colmap/` — retired COLMAP scripts; do not resurrect into the
  active pipeline.
- `archive/campaign_drivers/`, `archive/legacy_scripts/` — finished
  campaign drivers and superseded workflows, kept as citation targets for
  `docs/log/FINDINGS-2026-Q3.md` and `docs/log/FINDINGS.md`. Read for
  provenance; do not wire back in.
