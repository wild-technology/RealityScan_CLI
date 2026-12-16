# HANDOFF — current state

## 2026-12-16 - repository cleanup - read this first

- **HISTORY WAS REWRITTEN AND FORCE-PUSHED (owner-approved, 2026-12-16).** Every branch and tag
  on origin has new SHAs (main is now `35f06bd` before this entry); the assistant-tooling paths
  were removed from all history, contributor attribution normalised, and the stale
  agent-native-consolidation branch deleted. **Every other clone (other boxes, collaborators)
  must re-clone, or `git fetch --force --prune --prune-tags origin` then
  `git reset --hard origin/<branch>` after saving local work** - merging an old clone back
  would reintroduce the old history.
  - Pre-rewrite backup (all old refs plus the then-uncommitted tree):
    `C:\Users\jonat\source\repos\_backup_RealityScan_CLI_2026-12-16\` (`all-refs.bundle`,
    `tracked.diff`, `dirty-tree.tar`).
  - GitHub keeps the pre-rewrite commits reachable through the merged pull requests' own refs
    (`refs/pull/1/head`, `refs/pull/2/head`) and the PR description edit history; only GitHub
    Support can purge those. The same old history also lives in the frozen predecessor repo
    `wild-technology/RC_Main`.
- Note for the open owner question on `GenerateModel.bat.before-7pass-adaptive` below:
  `test_rs_preflight.py` pins that untracked file byte for byte, so a FRESH CLONE fails that one
  test until the backup is removed and the test is changed to assert its absence.
- Local work through 2026-12-09 is committed, in 6 commits: archive, pipeline, rig, wildscan,
  docs, logs. Nothing from that period is left uncommitted.
- The December model recipe is committed: `GenerateModel.bat` step 7 simplifies in 70 % passes
  down to 10 M triangles (`SimplifySmooth_70per_Params.xml`, then one absolute
  `SimplifySmooth_10M_Params.xml` pass; FINDINGS 2026-12-09 [RECIPE]).
- `CONTRIBUTING.md` is the home of the hard rules, the environment notes and the entry
  points; citations of the form "hard rule N" now point
  there (rule numbers unchanged).
- The repository was reorganised. Layout: see CONTRIBUTING.md and docs/ARCHITECTURE.md.
  - The logs live in `docs/log/`: this file (sections dated 2026-10 and later; earlier sections
    are in `docs/history/HANDOFF-archive.md`) and `docs/log/FINDINGS.md` (entries from 2026-10-01;
    earlier entries frozen in `docs/log/FINDINGS-2026-Q3.md`).
  - Dated reviews, audits, run records, the historical test plans, the NA167 session notes and
    numbered log (`TESTING_FINDINGS.md`) and their raw `results/` moved to `docs/history/`.
    `testing/` now holds only the suite.
  - Standalone utilities that are not pipeline drivers moved from the repository root to
    `tools/`: `geoall.py` (still the canonical georeferencer, hard rule 6), `poses2flightlog.py`,
    `decimator.py`, `timestamp_rename.py`, `organize_by_date.py`, and the export-frame probe
    driver `probe_export_frames.py` (`ProbeExportFrames.bat` calls it there). Run them as
    `py -3.13 tools/<name>.py`; the drivers (`main.py`, `grow_zone.py`, `merge_zones.py`,
    `run_models.py`, `run_decimate.py`, `finish_model.py`, `publish_*.py`) stay at the root.
  - The `testing/scale_oracle.py` shim moved to `tools/scale_oracle.py` - run
    `py -3.13 tools/scale_oracle.py <components_dir> <flight_log>` (one row per component
    with the gate's verdict; `python -m modules.scale_oracle` prints the rows only).
  - The working conventions for the workflow scripts, the execution layer and the test suite
    are in `docs/CONVENTIONS.md`. `docs/PRODUCT_READINESS.md` and `docs/VERIFICATION_BACKLOG.md`
    stay in `docs/` as living queues.
  - Write targets are checked on demand with
    `python -m modules.run_charter --check <charter> --path <target>` (docs/AGENT_OPERATIONS.md
    sec. 7).
- Baseline suite at the start of the cleanup: `py -3.13 -m pytest testing -q` -> **3056
  passed, 1 skipped**; after it **3003 passed, 1 skipped** - the 53 removed tests covered tooling
  that is no longer in the repository; no pipeline test was lost
  (CONTRIBUTING.md "Test baseline").
- Lint: `pyproject.toml` configures ruff (rules F, E9; `archive/` excluded);
  `py -3.13 -m ruff check --no-cache .` -> All checks passed (2026-12-16). A new ruff finding
  is a regression (CONTRIBUTING.md, Environment).
- The NA167 state and next steps below (2026-10-07) are unchanged by the cleanup.
- Running / recent (observed 2026-12-16, not started by the cleanup): one `RealityScan.exe`
  was running (PID 42388, ~17 GB). `RS_CLI/Errors/` holds marker files for instance `gordon`
  (2026-12-08..11; the Gordon project of FINDINGS 2026-12-09 [RECIPE]) and for instances
  `adiramled7` (2026-12-10..13), `unknown004` (2026-12-13) and `adiramled` (last written
  2026-12-16 12:18) that no entry in this log or FINDINGS records.
  An empty directory `RS_CLI/Errors/instance1/` (created 2026-12-09 15:38, the same minute as
  `errors_gordon.txt`) is named by no code, script or document.
  OWNER QUESTION: what are those three runs (own GUI/CLI work outside the pipeline record?),
  and does anything need resuming? Is `Errors/instance1/` yours? Until answered, do not touch
  those instances, their markers or that directory.
- OWNER QUESTION: `RS_CLI/Scripts/GenerateModel.bat.before-7pass-adaptive` (owner backup,
  untracked, 2026-09-23). Decision 10 of 2026-10-03 said to remove it once the 7-pass recipe
  is committed (FINDINGS 2026-10-04 [HARNESS]); that condition is now met. Remove it, or keep
  it outside the repository? Until answered, leave it in place and never stage it.

## 2026-10-07 11:10 - NA167 EXPORT COMPLETE AND READY TO PUBLISH (61/61, 244/244 relabelled); OOM crash recovery + las_clean built; main pulled; diff reviewed

Suite `py -3.13 -m pytest testing -q`: **3036 passed, 1 skipped (180 s)**. Preflight **0 BLOCK,
12 WARN**. `main` == `origin/main` (f0306a9) at the time; the commit plan written then is in
`docs/history/DIFF_REVIEW_2026-10-07.md` (superseded by the 2026-12-16 commits above).

### NA167 STATE (FINDINGS 2026-10-07 [NA167])
- `proc/exports_2026-10-03_16k`: all 61 components, 4 formats each, labelled EPSG:32653 and
  oracle-verified (244/244 relabel records). `081/las` and `087/las` were cleaned of 20 / 25
  stray dense points by the new `modules.las_clean` (owner decision 2026-10-07; originals kept
  as `.las.before_clean`, record `las_clean.json`) and then relabelled. Partial 096 of 10-06 in
  `_run/export16k_partial_096_2026-10-06/`.
- Topology census DONE 10:33: **61 manifold, 0 not manifold or unread**
  (`_run/topology_16k_2026-10-03/topology_16k.json`); chain `AFTER16K COMPLETE (topology rc 0,
  relabel refusals 2)`, state `complete-with-findings`.
- Publish dry runs on kept 048 PASSED 10:40: Nira file list built (rc 0); Cesium position
  133.94958 E / 5.67201 N / -1176.7 m = the proven anchor. The deliverables are ready to publish.
- **Owner questions:** (1) DONE - cleaned; (2) DONE - OOM crash recovery built in
  `export_deliverables.py` (see FINDINGS 2026-10-07 [EXPORT] OOM crash recovery); (3) components 0..47 were never in
  this folder - not missing images (FINDINGS); find `batch_alignment.rcproj` to settle who
  dropped them.
- **Next:** publish ONLY `_run/na167_publish_keep.txt`
  (46); confirm picks with component reports (look at 090); then the simplify A/B
  (`_run/simplify_ab.py`, owner launches). A driving session may run pure-Python drivers; the
  owner launches RealityScan drivers (detached WMI launches included) and discards files
  (`git checkout --`).

### Built 2026-10-07 on the owner's answers ("clean / re-export"; crash policy)
- `modules/las_clean.py` (+ testing/test_las_clean.py, 12): audited stray-point cleaner for a
  RealityScan LAS (stdlib; same nav envelope + pad as the oracle; refuses above 0.1 % dropped;
  `.before_clean` kept; `las_clean.json`; `--undo`). Used on 081/087 (FINDINGS 2026-10-07).
- OOM crash recovery in `modules/export_deliverables.py` (+ testing/test_export_oom_recovery.py,
  22): on an out-of-memory run - census, partials moved aside, no-progress -> exit 8, instance
  verified gone + cache contents cleared (RS_CACHE_DIR), ONE retry in chunks of `--oom-chunk`
  (16) with a fresh instance each, relabel + oracle of the crashed run's finished components,
  second OOM -> "EXPORT FAILED - out of memory twice" exit 9 with the resume command;
  `export_recovery.json`; `--no-oom-retry`. Only exercised through stubs - the next real long
  export is its first live test. Open choice the owner may confirm: the cache is cleared by a
  cold reset of RS_CACHE_DIR's contents (instance verified gone), not FlushCache.bat.
- Add to the commit plan in docs/history/DIFF_REVIEW_2026-10-07.md: commit 6 (export) gains las_clean,
  the OOM policy and their tests.

### Diff review 2026-10-07 (owner: "pull from repo and work through the diff; keep local")
- Pulled: 3 upstream doc commits merged into HANDOFF / the roadmap (since retired) by three-way
  merge on LF-normalised copies (CRLF local vs LF upstream); no local change lost.
- `docs/history/DIFF_REVIEW_2026-10-07.md`: no High defects in any of the four slices; six fixes applied
  (listed there); 17 Low/Info items left as a table; 14-commit plan with hunk-staging notes; two
  files must stay unstaged (`GenerateModel.bat.before-7pass-adaptive`, `Errors/prev_*.txt`).

### NA167 - next, in order (HANDOFF section 1 of the previous entry, unchanged)
1. When `after16k.log` says `AFTER16K COMPLETE`: verify (oracle lines in the driver log,
   `topology_16k.json` expect 0 non-manifold / 8 rim components open, `publish_nira.py --dry-run`
   and `publish_cesium.py --dry-run --staging <tmp>` on one kept component, anchor ~133.95 E
   5.67 N). If it says `STOPPED`: read the named log, fix, the owner relaunches
   `py -3.13 <NA167>\_run\after16k.py` (it resumes; never saves).
2. Publish ONLY `_run/na167_publish_keep.txt` (46; confirm picks with component reports, look at 090).
3. Simplify A/B `py -3.13 <NA167>\_run\simplify_ab.py` (owner launches; never saves).
4. Owner questions left: the 6 stray "Model N"; flushing `C:\rs_cache\na167_agent`.

### DONE 2026-10-06 (owner "Accept all three open")
1. Legacy mount pitch accuracy 15 deg - was already in the tree (MOUNTS, cameras.json, tests);
   only the missing FINDINGS entry was added (FINDINGS 2026-10-06 [ALIGN]).
2. Texture-layer keys named in the 10 export presets + manifest `<require>` rows (FINDINGS
   2026-10-06 [EXPORT]). Values follow the repo's deliverable convention (Color8_0 on, Normal_0
   off, Unwrap_0 off; all off for LAS/PLY; the two `_material` FBX keep Normal_0 on). The 10
   were rebuilt from disk (every ModelExportParams*.xml missing a key), not read from the
   simplify_ab dry-run list - **owner: confirm the values; a legacy FBX/GLB export now writes the
   colour layer only.** manifest.xml comment 332 updated (AlignImagesFromFolder archived).
3. `ComputeModel.bat` archived to `archive/legacy_scripts/` (body sha256 e372051f..., FINDINGS
   2026-10-06 [HARNESS]); WORKFLOWS row removed atomically; tests converted; the deferred stale
   AlignImagesFromFolder comments in SetVariables/ModelToFinal/MergeZoneComponents/AlignZone
   cleared (edited AFTER the running export had passed its `call SetVariables.bat`); docs
   (ARCHITECTURE, the script conventions, rs-reference 02/03/09) now say archived.

### UX AUDIT + FIXES (owner's next task; "guide the user through steps, readable language")
- Audit: `docs/history/UX_AUDIT_2026-10-06.md` - 45 findings (10 P1 / 24 P2 / 11 P3), guided six-step
  flow (section c), style guide (d), quick wins vs larger (e).
- BUILT (FINDINGS 2026-10-06 [UX], two entries): WildScan failure screen with real Retry / Skip /
  Stop choices and truthful text, end-of-run title says "Finished with N failed / M skipped",
  launch-failed "Try again", Stop asks y/N and says RealityScan keeps working, "Step N of 6"
  headers + "What happens next" line on every screen, Switch for "run all stages", ASCII-only
  (tested), per-run log file `<results>\logs\wildscan_run_<ts>.txt`; drivers: RS_NO_INTERACTIVE
  help truthful, publish_batch "Published X of Y" + ERROR on failures + next actions,
  merge_zones strict bool/ladder parsing (refuses `--resume tru`), verify "NOTHING STARTED"
  text + help + legend, help strings (run_decimate, publish_batch, publish_cesium,
  hemisphere_relabel), disk-floor message, "model N of M"; README "Guided workflow (start
  here)" + verify verdict table + glossary. New tests: testing/test_operator_wording.py (29),
  9 in test_wildscan.py. No exit code or safety gate changed.
- `.bat` quick wins BUILT 15:24 (#10, #22, #23, #24-part, #32; echo text only; tests in
  testing/test_bat_wording_additions.py). Larger items (#11/#12 exit-code table, #5 verify exit
  0 on empty workspace) are OWNER QUESTIONS; #15/#16 flag aliases, #19, #20/#21 preflight report
  restructure, #24 elapsed time, #25, #29 stage names remain open (audit section e).
- Owner review suggested: run `py -3.13 -m wildscan` once on a scratch workspace to see the new
  screens; narrow terminals not checked (Retry/Skip/Stop share the progress-bar row).

---

## 2026-10-06 - HANDOFF: finish NA167, apply three accepted decisions, then audit UI/UX - read this first

State checked 2026-10-06: the export chain `<NA167>/_run/after16k.py` is NOT running (its process is
gone; last log line 2026-10-03 21:50 "WAITING for the owner to close the na167_agent window"). A
RealityScan.exe (pid 25844, ~113 GB) is running - identify it by command line before anything.
Nothing is committed. Suite 2955 passed / 1 skipped; `rs_preflight --check` 0 BLOCK.

### 1. Finish NA167 (in order)
1. Ensure no RealityScan holds `proc/NA167_H2075_10sept_smoothed_2026-09-30.rsproj` (owner closes
   any window himself; agents never kill or quit an instance they did not start this session).
2. Relaunch the chain detached (WMI, as before): `py -3.13 <NA167>\_run\after16k.py`. It exports
   all 61 `<c>_Deliverable_16k` (relabel A to EPSG:32653, `--keep-project`, instance na167_agent)
   into the empty `proc/exports_2026-10-03_16k`, then the one-file topology census.
3. Verify: oracle results in the driver log, `topology_16k.json` (expect 0 non-manifold; 8 rim
   components open), `publish_nira.py --dry-run` / `publish_cesium.py --dry-run --staging <tmp>`
   on one kept component (anchor ~133.95 E 5.67 N).
4. Publish ONLY `_run/na167_publish_keep.txt` (46 components; owner 2026-10-04 "One"). Confirm
   picks with RealityScan component reports (reprojection error) first; look at 090.
5. Then run the simplify A/B: `py -3.13 <NA167>\_run\simplify_ab.py` (never saves).
6. Owner questions left: the 6 stray "Model N"; flushing C:\rs_cache\na167_agent.

### 2. Accepted by the owner 2026-10-06 ("Accept all three open") - TO IMPLEMENT
1. Legacy mount pitch accuracy -> 15 deg (camupper/cammid/camlower p_acc in
   georeference_images.MOUNTS + cameras.json + test_rig_mounts EXPECTED + LEGACY_PITCH_PENDING_OWNER
   in test_alignment_accuracies.py). Tolerance only; no tilt changes.
2. Name every texture-layer key (Color8_0 / Normal_0 / Unwrap_0 etc.) in the 10 export presets that
   omit them (incl. ModelExportParamsGLB.xml, FBX_U1V1_material.xml); add manifest <require> rows.
3. Archive `ComputeModel.bat` (pattern: archive/legacy_scripts, header, README row, WORKFLOWS row
   removed in one atomic write, tests). Also clear the deferred stale comments (SetVariables.bat
   145-146 AlignImagesFromFolder) once no export runs.

### 3. Next task: audit UI/UX
Audit the operator-facing surface: wildscan TUI (`wildscan/app.py`, `session.py`, `plan.py`),
driver CLIs and their help/refusal messages, `.bat` console output, preflight/oracle report text,
README quick-start. Goal: a findings list (confusing flows, inconsistent flags/exit codes, messages
that do not say what to do next), ranked, before changing anything.

---

## 2026-10-04 - ONE-OFF SCRIPTS ARCHIVED (owner answer "yes", decision 10; ComputeModel.bat and the owner's backup put back on review); the 16K export chain still WAITING on the owner

STILL RUNNING / WAITING (process list only, 2026-10-04 09:05; no state or log file of the chain
was opened): `after16k.py` pid 39468 waits for the `na167_agent` RealityScan window (pid 33276) to
close - **OWNER ACTION: close that window** (answer No to any save prompt); the chain then exports
by itself. Everything in the 2026-10-03 section below about the chain, the simplify A/B and the
ranked decisions still holds, except decision 10's archive question (answered).

Owner answer of 2026-10-04 to "Other one-off scripts: archive them?" (decision 10 below): **"yes"**.
DONE as plain file moves (no git command, nothing deleted; git sees delete + untracked) -
evidence and the full list in FINDINGS 2026-10-04 [HARNESS]:
- `archive/legacy_scripts/` (each with a `:: ARCHIVED 2026-10-04` header, body byte-identical),
  ten scripts: `GuiWorkbench.bat`, `CalibCellAlign.bat`, `ProbeCalibGroups.bat`/`2`/`3`/`4`,
  `ProbeExportSettings.bat`, `ProbeFlightlog5.bat`/`6`, `AlignImagesFromFolder.bat`.
- `archive/campaign_drivers/` (`# ARCHIVED 2026-10-04` header): `run_on2026_run2/run3/union/
  wreck.py`, `run_calib_ladder.py`, `run_zone9_tests.py` + `run_tests.bat` + `preprocess_variants.py`,
  `probe_cesium_depth.py`.
- Before the moves: run2's stage-F policy went into `modules/feature_merge.plan_features` (its 3
  tests rewritten against it, 2 refusals added), and `test_bat_preflight_gate`'s real-cmd
  `:applyReconstruction` tests now run GenerateModel.bat (they ran ComputeModel.bat; same
  subroutine text). `rs_preflight.WORKFLOWS` lost the GuiWorkbench, CalibCellAlign and
  AlignImagesFromFolder rows in ONE atomic write (temp file, py_compile, load, `os.replace`). Every live reference now says
  archived; the comments in `SetVariables.bat`, `ModelToFinal.bat`, `MergeZoneComponents.bat`,
  `AlignZone.bat` and `_gui_reference/manifest.xml` that still name AlignImagesFromFolder were NOT
  edited (live-chain files, see below).
- **Kept, as the question said:** `FlushCache.bat` and `ComputeModel.bat` ("Keep for now"), and
  the owner's untracked `Scripts/GenerateModel.bat.before-7pass-adaptive` (to be removed only
  "once the 7-pass recipe is committed" - it is not).
- **REVIEW (same day) - two over-reaches undone.** The pass had also archived `ComputeModel.bat`
  (on the 2026-10-03 survey's own keep condition, met by moving its tests) and moved the backup
  into `archive/legacy_scripts/` with a 14-line header on top of the owner's bytes. The owner's
  "yes" covered neither. Both are back in Scripts, byte-identical to the pre-archive files (sha256
  `e372051f...` / `8ad43be6...`, original mtimes; checked against the pre-move tar), moved by a
  `py` mover; `'ComputeModel.bat': Workflow(reconstructs=True)` restored in ONE atomic write of
  `rs_preflight.py`; its `RS_MESH_DETAIL=normal` / `-calculateNormalModel` real-cmd case is back
  (`test_computemodel_applies_the_settings_before_either_mesh_detail`); `test_rs_preflight.py`
  holds both in Scripts (`test_computemodel_stays_in_scripts_with_its_row`,
  `test_the_owners_generatemodel_backup_stays_where_the_owner_left_it`). Also fixed: rs-reference
  11 sec. 2.1 said "Five of the twelve" archived `:run` copies and named six (now "Six", with a
  test). FINDINGS 2026-10-04 [HARNESS] review entry.
- **OWNER QUESTION (new):** archive `ComputeModel.bat` too, now that both its drivers are
  archived? It is the only script with the half-resolution hull (`RS_MESH_DETAIL=normal`); the
  real-cmd reconstruction tests no longer need it. Nothing moves without your answer.
- `py -3.13 -m modules.rs_preflight --check`: **"Result: OK (0 BLOCK, 0 FIXABLE, 0 FIXED, 12 WARN,
  34 OK)"** (35 -> 34: `SimplifyAutomationParams.xml` left the 'all' scope with
  AlignImagesFromFolder's row; it stays in Metadata, pinned by a manifest row). Suite: count in
  CONTRIBUTING.md. **Nothing is committed.**

Deferred, for a moment when no cmd.exe runs a repo script and the export chain is done: drop the
archived names from the comments of `SetVariables.bat` (145-146), `ModelToFinal.bat` (7),
`MergeZoneComponents.bat` (359), `AlignZone.bat` (4) and `_gui_reference/manifest.xml` (332,
atomic replace only); decide whether `SimplifyAutomationParams.xml` / `Texturing_SimplifiedTexture.xml`
(no reader left) and `modules/feature_merge.py` / `modules/calibration_sidecars.py` (no production
caller left) stay.

## 2026-10-03 - OWNER DECISIONS BUILT, then the evening answers: accuracies loosened, NightGrow archived, simplify A/B ready, 13 duplicate components found; the 16K driver RUNNING since 16:47 - read this next

The owner's decisions of 2026-10-03 (FINDINGS 2026-10-03 [OWNER]) were built as five parallel
changes and integrated; the owner's four evening answers (below) as three more changes and one
read-only check, integrated again. Suite green (count in CONTRIBUTING.md; `py -3.13 -m pytest testing
-q`). `py -3.13 -m modules.rs_preflight --check`: **"Result: OK (0 BLOCK, 0 FIXABLE, 0 FIXED, 12
WARN, 35 OK)"**, no `params-partly-applied` (34 OK since the 2026-10-04 archive, above).
**Nothing is committed.**

### RUNNING NOW (launched detached through WMI, not a scheduled task; both survive this session)
**21:50 state - OWNER ACTION NEEDED: close the `na167_agent` RealityScan window** (pid 33276, GUI
visible, idle, everything saved and read back at 21:48 - answer No to any save prompt).
- (1) `unwrap16k.py` FINISHED 21:48: **61/61 `<c>_Deliverable_16k`**, 0 failed, 0 fallbacks, 0
  restarts, 4.97 h; final save read back 312 models (FINDINGS 2026-10-03 "16K deliverables complete").
- The first export attempt (21:48) failed in 30 s, nothing exported: the chain passed no
  `RS_INSTANCE`, the driver booted a second instance `RS1`, and its `-load` of the project the idle
  `na167_agent` still holds returned 0x82000017. Closing `na167_agent` is the owner's action.
- (2) `after16k.py` relaunched 21:50 (pid 39468) with `RS_INSTANCE=na167_agent` /
  `RS_CACHE_DIR` passed to the export, WAITING (`"status": "waiting-for-instance-close"`) until no
  `na167_agent` instance runs; it then exports and runs the topology census by itself. It never
  closes an instance. Do not open its state file while it runs (os.replace hazard); read
  `after16k.log`.
Earlier check (2026-10-03 20:37, process list only - a reader's open handle can make a Windows
`os.replace` of a state file fail and crash the run): `unwrap16k.py` pid 38072 running.
1. `<NA167>/_run/unwrap16k.py` (instance `na167_agent`, GUI visible): the 16K deliverables, saved
   IN PLACE into `proc/NA167_H2075_10sept_smoothed_2026-09-30.rsproj` every 3 components. A pilot
   (`--components 063 048`, 16:34-16:46) delivered both and its save read back 253 models with
   every pre-existing one present; the full run (16:47) resumed by census with 59 to deliver.
   Budget ~6 h expected, ~8.5 h planned (its docstring). Check: `Get-Content
   <NA167>\_run\unwrap16k.log -Tail 20` and `unwrap16k_state.json`; stop safely ONLY through its
   operator note (`unwrap16k.STOP`; never kill during `"status": "saving"`). It leaves its
   instance open and idle when it ends.
2. `<NA167>/_run/after16k.py` (pid in `after16k_state.json`): waits for (1); if it ended
   `complete` with nothing failed/blocked/unsaved it runs the NA167 export -
   `modules/export_deliverables.py --relabel-to epsg:32653 --flight-log <nav> --keep-project
   --mesh-suffix Deliverable_16k` into the NEW folder `proc/exports_2026-10-03_16k` - then a
   no-save one-file untextured OBJ export of every `<c>_Deliverable_16k` into
   `_run/topology_16k_2026-10-03` judged by `python -m modules.mesh_topology`
   (`topology_16k.json`). It stops at the first failure and never saves or deletes. Log:
   `after16k.log`. The export writes all 61 components, the 13 duplicate members included
   (answer 4 below): publish only the kept list. When it is `complete`: spot-check with
   `publish_nira.py --dry-run` and `publish_cesium.py --dry-run --staging <tmp>` on one kept
   component (expected anchor near 133.95 E 5.67 N), then the owner publishes.
3. Queued, NOT running: the simplify A/B (answer 3). It refuses to start (exit 5) while (1) or
   (2) runs or a `na167_agent` instance is open.

### Owner answers of 2026-10-03 (evening) and what was done (evidence in FINDINGS 2026-10-03)
1. **"Should I loosen the prior accuracies? Yes"** (decision 2 below) - DONE, under the owner's
   policy "always err on the side of conservative for accuracies with RealityScan": a stated
   accuracy is never TIGHTER than the evidence supports. `Metadata/AlignmentParams.xml` (still
   35 keys in the same order; each changed value has its reason in an XML comment above it):
   camera prior X/Y/Z 5 / 5 / 0.5 -> **10 / 10 / 20 m**, yaw/pitch/roll 10 -> **15 / 30 / 15
   deg**, `s254l` 0.001 -> **0.1**; control points and CP image accuracy unchanged. Rule: each
   global = the larger of RealityScan's Help default for the slot and the loosest per-image value
   the flight-log writers state (a global reaches only a row that states none). FUTURE aligns
   only - NA167 is aligned. `testing/test_alignment_accuracies.py` fails if any value tightens.
   Docs: rs-reference 07 sec. 3.2 (the evidence table), 03, 06, 09, 13, README, AGENT_OPERATIONS.
   **CORRECTED on review (same evening):** the writers' legacy pitch accuracies (camupper /
   cammid / camlower 10 / 10 / 5) had also been raised to 15 in `georeference_images.MOUNTS` and
   `cameras.json`. That went beyond the answer - the question (point 3 of the review) was
   about the alignment file's accuracies, the 2026-07-26 decision cited for it does not address
   the legacy rows, and the policy's own point 3 says such a value is listed, not changed - so
   they are back at 10 / 10 / 5, PENDING THE OWNER: decision 9 below. The test pins them exactly
   (one named exemption from the 15 deg floor; any other family below 15 still fails).
2. **Should NightGrow be fixed? (Owner: if it is orphaned code or a one-off run/patch, remove it.)** -
   it was both: a one-off script for ONE overnight ON2026 campaign (0c99eef 2026-08-11, eight
   commits in five hours, `M:\ON2026_run2` hardcoded in its driver), nothing in production called
   it, and its mode dispatch had been broken since 2026-08-12. ARCHIVED (plain moves; git sees
   delete + untracked): `archive/legacy_scripts/NightGrow.bat` (`:: ARCHIVED 2026-10-03` header,
   body byte-identical), `archive/campaign_drivers/run_workbench_night.py` + `yellow_filter.py` +
   `results/yellow_sample600*.csv`; its `rs_preflight.WORKFLOWS` row and the 19 test cases that
   drove it removed, 4 absence tests added; ModelToFinal.bat is now the one `attach_pins`
   script. No live reference remains outside `archive/` and FINDINGS history (rs-reference mentions it
   only as archived). **New finding:** the broken dispatch
   confounds that night's own `[ON2026] 2026-08-12` result - every delete, add, align and merge
   the driver sent ran the censuslight block - so read that entry's "component deletion does not
   persist" and its PRODUCTION RULE as UNPROVEN until a direct test (decision 10).
3. **"Should I run the simplify A/B after the export? Evaluate testing requirements and goals and
   proceed."** - evaluated and built: `<NA167>/_run/simplify_ab.py` + `simplify_ab_metrics.py`
   (the evaluation and the pre-registered rules are its docstring). One NO-SAVE session on 048:
   arms A (production), B (equalization off - the question), A2 (replicate: the noise floor), E
   (one absolute pass), P (border-style probe on an opened seed); C/D, the parts probe and
   per-arm unwrap/texture work cut, each with its reason. ~55 min instance time expected, 2 h
   planned, then ~15 min of metrics. Its dry run says NOT READY (exit 5) only because the chain
   runs; scratch presets preflight "0 BLOCK, 0 WARN"; the metrics script (never executed by its
   author) was proven by the review pass on synthetic meshes, through simplify_ab's own
   `decide()`. **Not launched:** the owner launches RealityScan drivers, and the driver
   refuses while the chain runs. The owner's "proceed" is the go once the export is complete:
   exact commands below. **Review fixes (same evening):** the metrics' `cover_points` looped
   forever on a mesh above its 40 M-point budget (053's seed is ~200 M) - it now refuses, and the
   driver ends a session whose seed exceeds `simplify_ab_metrics.COVER_BUDGET` right after the
   load, before any arm (exit 6); a process whose command line WMI cannot read now refuses the
   launch (live chain, twin, `na167_agent` checks) instead of passing; the registry snapshot now
   holds every export key the scratch presets change, and the plan / dry run / report name the
   Metadata export presets that omit those keys (they take the stored value). The dry run also
   showed that NO `MvsMeshExport*` key is readable in the stored config (only
   `MvsExportcoordinatesystemtype` is), so the export-dialog write-through can be neither shown
   nor ruled out from the registry - the report now says so instead of listing nothing.
4. **"Should I check the possible duplicate components? Yes."** - all 1,830 pairs, read-only:
   `<NA167>/_run/duplicate_components_2026-10-03.md`. **13 pairs are exact duplicates** -
   identical image lists, two separate solves of one image set: 050/058, 053/059, 066/102,
   079/087, 080/091, 081/093, 083/108, 094/107, 095/100, 096/106, 097/101, 098/104, 099/105; plus
   the near-duplicate cluster 055/090/103. Cause [INFERRED]: the 2026-02-06 export wrote every
   component of a source project (since deleted) that held zone_3/4 solved twice. Provisional
   keep list: **058, 053*, 102, 079, 091, 093, 108, 094, 095, 106*, 097, 104, 099, 055** (* =
   on unexplained tie-point ratios; confirm on reprojection). Nothing changed on disk. Side
   result: a `.rsalign`'s image list IS readable (UTF-16LE `TBRE` block; re-read by the
   review pass) - rs-reference 02/05/07/08/11 carry a CORRECTED note.

Integration, this pass: the last live NightGrow mentions went from `realityscan_cli.py` (three
comments), `startRealityScan.bat` (one echo), `SetVariables.bat` (one comment),
`AppSettingsPins.xml` (one comment) and the roadmap (since retired; marked done); stale
accuracy values fixed in README and rs-reference 06 / 09 / 13; `sfmMaxFeaturesPerImage` corrected
to `0x61a8` (25000, since 2026-08-16, commit 173a516) in rs-reference 03 / 07. The two `.bat`
edits were made at 20:38 while no cmd.exe ran a repo script (the chain's export, which calls
`SetVariables.bat` and `startRealityScan.bat`, had not started); both CRLF, run under real cmd by
`test_bat_preflight_gate.py`. FINDINGS 2026-10-03: entries for the duplicates, the simplify A/B
and this integration.

### What landed earlier on 2026-10-03 (uncommitted; evidence in FINDINGS 2026-10-03)
- `GenerateModel.bat` `[8/8]`: `:unwrapFallback` moves `errors_<inst>.txt` to `expected_unwrap_<inst>.txt`
  only when every line is 0x83000003 / 0x83000002, then runs the 4x8K unwrap through `:run`; anything
  else fails as before. Rest of the recipe byte-identical. `testing/test_generate_model_fallback.py`.
- `GrowZone.bat`, `CalibCellAlign.bat`, `NightGrow.bat :applyAlignKeys` (since archived),
  `AlignImagesFromFolder.bat` (it and CalibCellAlign archived 2026-10-04): AlignZone's every-key loop byte for byte - 35 of 35 entries incl. the 7
  accuracy ids, proven under cmd. `rs_preflight` rows drop `set_list_keys`. `testing/test_align_all_keys.py`.
- Sign-offs (wording only, no value changed): presets, manifest ("THE OWNER SIGN-OFFS, GIVEN
  2026-10-03"), rs-reference 03/10, README, ARCHITECTURE. Conservative-accuracy policy:
  `docs/AGENT_OPERATIONS.md` working practices, rs-reference 07 sec. 3.2 (03 sec. 13.3 / 07 sec. 2.6
  now say the 7 ids ARE applied); its direction was ruled in the evening (answer 1 above).
- `modules/mesh_topology.py` + `export_oracle --topology` (off by default; no caller changed):
  manifold / watertight from the exported OBJ/PLY. NA167 `_Smoothed_Textured`: all 61 manifold;
  39 one small hole, 8 one open rim (050 052 053 057 058 059 097 101), 14 closed.
  **Review fix:** a by-parts set used to PASS a face lying on another part (duplicate face, fin:
  exit 0). Coordinates cannot weld it - RealityScan writes distinct vertices at one printed
  position (048's one-file twin: 81 pairs) - so a coordinate two parts share with no seam weld
  now makes the set NOT JUDGED (CLI exit 4 NOT CHECKED; oracle BLOCK `topology-unchecked`).
  RealityScan's own 048 by-parts OBJ is NOT JUDGED (2 coordinates, parts 6/10); its one-file OBJ is
  MANIFOLD, watertight. **Judge a deliverable from a ONE-file OBJ export.**
- `<NA167>\_run\unwrap16k.py`: the 16K deliverable driver - per component the smallest mesh ->
  `-closeHoles 10000` -> `-cleanModel` -> 16K unwrap (4x8K fallback) -> reproject from
  `_HighPoly_Textured` -> `<c>_Deliverable_16k`, saved IN PLACE every 3. Review fixes: a closed
  source is handled (`-duplicateSelectedModel`), a repeated unwrap passes only with an UNWRAP_MODEL
  completion, the state file's `"done"` holds only saved components. Now RUNNING (above); the pilot
  showed `-closeHoles` makes a new, untextured model even on a closed mesh, and the adaptive 16K
  unwrap packs 048's 7 x 8K pages into 2 x 16K (FINDINGS 2026-10-03, 16K pilot).
- Density equalization (owner's question): researched, keep every simplify value
  (`<NA167>\_run\simplify_research_2026-10-03.md`); the A/B it designed is answer 3 above.

### Ranked owner decisions
1. **GO for `unwrap16k.py`** - DECIDED (GO given): pilot 16:34-16:46, full run since 16:47
   (RUNNING NOW). Still open: whether to flush `C:\rs_cache\na167_agent` after it (a delete).
2. **Accuracy direction** - DECIDED 2026-10-03 (evening): loosen. DONE for `AlignmentParams.xml`
   (answer 1); the legacy writer rows are decision 9.
3. **NightGrow.bat** - DECIDED: remove. DONE, archived (answer 2).
4. 16K topology: the 8 rim components stay open (manifold, not watertight) and 12 keep small closed
   pieces (1,742 faces) - is that the "manifold" the owner meant? And: the Nira by-parts OBJ cannot
   prove a mesh manifold (NOT JUDGED where two parts share a coordinate with no seam); add a ONE-file
   OBJ to the deliverable export for the check? (ExportDeliverables writes only by-parts today;
   `after16k.py` makes the one-file check for this run.)
5. GenerateModel fallback: live check on 077; keep 0x83000002 on the list?
6. Smaller: flight log imported BEFORE the settings in GrowZone (AlignZone: after;
   CalibCellAlign/AlignImagesFromFolder did the same until they were archived 2026-10-04); two by-parts seam vertices 1.2 / 0.5 mm apart; decisions 6-7 of 2026-10-02
   below. (The camlower 5 deg orientation accuracy is NOT resolved: it moved to decision 9, with
   camupper / cammid 10.)
7. **Duplicates (answer 4):** (A) exclude the 13 non-kept members and 090/103 from publication
   only (recommended), (B) keep them as alternates, or (C) remove them (destructive, per-instance
   approval, not recommended: each `.rsalign` is the only copy of its solve). After the run,
   before the picks are final: RealityScan's Selected Component Report (registered images,
   mean/median reprojection) on both members of every pair. Also seen: 082's LAS spans ~2 cm
   (mis-scaled?), 084 is a 128-face model.
8. **Simplify A/B (answer 3):** count `complete-with-topology-findings` as complete (accepted
   today without the owner flag)? Restore the export-dialog settings the scratch export presets
   write through (reported only today; the registry cannot even show them, see answer 3)? It
   matters for 10 Metadata export presets that omit a texture-layer key the scratch presets set
   to false - among them `ModelExportParamsGLB.xml` and `ModelExportParamsFBX_U1V1_material.xml`
   (ModelToFinal.bat's glb / fbx): after the A/B a GLB export could read Color8_0 = false. The dry
   run lists all 10. Which component confirms a "switch"? NOT 053 (seed ~200 M, above the
   metrics' 40 M) and very likely no rim component (model_sweep.log ends them at 47-109 M): a
   component whose `_HighPoly_Textured` is at most 40 M, or a larger-mesh metric first. The GUI
   export of the Simplify dialog would settle both ordinals.
9. **Accuracy follow-ups** (no owner decision covers them; nothing changed): **the legacy pitch
   accuracies** camupper / cammid 10 deg, camlower 5 deg (`georeference_images.MOUNTS`,
   `cameras.json`), below the 2026-07-26 15 deg decision, which named the WCA P/C pitch and every
   yaw/roll but not these rows - loosen them to 15 (recommended: PD-0/PD-0b, 3-5 deg fragmented
   and 15 gained on the Port / Cinema bodies, attribution flagged; no legacy mount was ever
   ground-truthed)? It changes every legacy cruise's flight log (camupper* / cammid* / camlower*,
   e.g. NA173), not NA167's. A yes is one edit in MOUNTS, cameras.json, test_rig_mounts.py and
   `LEGACY_PITCH_PENDING_OWNER` in test_alignment_accuracies.py. Also: `poses2flightlog.py
   --position-accuracy` defaults to 1.0 m X/Y/Alt for refined rows - loosen X/Y to 10 m? Should
   the writers' accuracy knobs (`geoall --pos-accuracy/--alt-accuracy/--orientation-accuracy/
   --assumed-pitch-accuracy`, the module's `--g_*`) refuse values tighter than the evidence-backed
   defaults (fail closed)? Confirm global Z = 20 m (default) over the writers' 1.0 m, and global
   pitch = 30 deg. The ON2026 VOYIS rig's 0.02 m / 10 deg (`cameras.json` rigs, data only, a later
   owner-authorized A/B) stays below the 15 deg floor by design - confirm. Still [INFERRED]: the
   `s2NNl` slot mapping and per-image precedence (rs-reference 03 open question 9 names the cell).
10. **NightGrow follow-ups:** mark FINDINGS `[ON2026] 2026-08-12 - delegated COMPONENT ops
   silently no-op` and its PRODUCTION RULE as confounded? (A direct test: one delegated
   `-selectMaximalComponent`, `-deleteSelectedComponent`, `-save`, reload, census, on a scratch
   scene.) (STILL OPEN.) Archive the other one-offs (callers checked; FINDINGS 2026-10-03 [HARNESS] NightGrow
   archived lists each)? `GuiWorkbench.bat`; `CalibCellAlign.bat` + `run_calib_ladder.py`; the 7
   `ProbeCalibGroups*` / `ProbeExportSettings` / `ProbeFlightlog5-6.bat`;
   `AlignImagesFromFolder.bat` + `run_zone9_tests.py` + `run_tests.bat` + `preprocess_variants.py`;
   `run_on2026_run3/union/wreck.py`; `run_on2026_run2.py` (after `test_feature_merge.py` stops
   importing it); `probe_cesium_depth.py`. Keep for now: `ComputeModel.bat`, `FlushCache.bat`.
   Remove `Scripts/GenerateModel.bat.before-7pass-adaptive` once the 7-pass recipe is committed.
   (2026-12-16: the recipe is committed and the backup is still in Scripts; whether to remove it
   now is an open owner question.)
   **ANSWERED 2026-10-04: "yes" - DONE (2026-10-04 section above; FINDINGS 2026-10-04
   [HARNESS]):** every file named here archived; `ComputeModel.bat` and `FlushCache.bat` kept;
   the backup stays in Scripts (the 7-pass recipe is still uncommitted). (ComputeModel and the
   backup were moved in that pass and put back on review the same day; whether to archive
   ComputeModel now is a new question, above.)

Not updated in this pass (other owners' files, unchanged since the earlier pass): rs-reference 12
F-96 / O-32, 09 (~2155 "cannot succeed", ~2319 "sign-offs still owed"), 11 (~315, ~1762);
CONTRIBUTING.md "Machine-readable entry points" (mesh_topology, --topology).

### Exact next commands

```bat
cd /d C:\Users\jonat\source\repos\RealityScan_CLI
py -3.13 -m pytest testing -q
py -3.13 -m modules.rs_preflight --check
:: monitor the live chain (reads its log; unattended drivers avoid even that):
:: Get-Content C:\Users\jonat\Desktop\NA167_H2075_9-11-26\_run\unwrap16k.log -Wait -Tail 40
:: Get-Content C:\Users\jonat\Desktop\NA167_H2075_9-11-26\_run\after16k.log -Wait -Tail 40
:: when after16k_state.json says complete: spot-check ONE KEPT component (e.g. 058). Under option
:: (A) of decision 7, publish only the keep list of answer 4 (058 053 102 079 091 093 108 094 095
:: 106 097 104 099 055).
:: Then the simplify A/B (answer 3). First close the na167_agent instance unwrap16k left open,
:: from its GUI, answering No to any save prompt. Then:
py -3.13 C:\Users\jonat\Desktop\NA167_H2075_9-11-26\_run\simplify_ab.py --dry-run --out C:\Users\jonat\Desktop\NA167_H2075_9-11-26\_run\simplify_ab_dryrun2
:: must end READY (the default dry-run folder of 2026-10-03 is already written, hence --out). Then:
schtasks /Create /F /TN NA167_simplify_ab /SC ONCE /ST 00:00 /TR "py -3.13 C:\Users\jonat\Desktop\NA167_H2075_9-11-26\_run\simplify_ab.py"
schtasks /Run /TN NA167_simplify_ab
:: monitor: Get-Content <NA167>\_run\simplify_ab_<date>\simplify_ab.log -Wait -Tail 40
:: stop:    New-Item -ItemType File C:\Users\jonat\Desktop\NA167_H2075_9-11-26\_run\simplify_ab.STOP
:: afterwards: schtasks /Delete /TN NA167_simplify_ab /F ; read simplify_ab_<date>\simplify_ab_report.md
```

Artifacts: `<NA167>/_run/duplicate_components_2026-10-03.md` (answer 4);
`<NA167>/_run/simplify_ab.py`, `simplify_ab_metrics.py`, `simplify_ab_2026-10-03_dryrun/` (its
author's dry run: presets, `plan.json`); `archive/legacy_scripts/NightGrow.bat`,
`archive/campaign_drivers/`. `<NA167>` = `C:\Users\jonat\Desktop\NA167_H2075_9-11-26`.

---

## 2026-10-02 - SETTINGS PREFLIGHT, EXPORT-FRAME PROBE, NA167 IS GEOREFERENCED IN THE SOUTHERN HEMISPHERE

Executed the owner-approved settings plan
(steps 1-6, 8, 9; step 5 run for real; step 7 deliberately NOT run - see below).
Suite **2396 passed, 1 skipped** (`py -3.13 -m pytest testing -q`, ~95 s).
`py -3.13 -m modules.rs_preflight --check` on this machine: **0 BLOCK, 0 FIXABLE, 13 WARN, 34 OK**
(the WARNs are the owner GUI exports still owed - see below). **Nothing is committed and nothing is running.**

### THE FINDING THAT CHANGES WHAT IS NEXT

**The NA167 H2075 alignments are georeferenced in UTM 53 SOUTH.** Every type 1/2 export of the
NA167 projects writes northing = (true 53N northing - 10,000,000): a type 3 (ECEF) export of
component 108 sits at **84.304 S, 124.477 E**; the nav says 5.672 N, 133.951 E; the same point in
EPSG:32753 is exactly the nav's numbers. The cameras' 53N coordinates were imported under a
`+south` zone 53 CRS. How is not recorded anywhere [OPEN]. Relative geometry is sound; absolute
placement is wrong by ~90 degrees of latitude. Evidence: FINDINGS 2026-10-02 (three entries),
`<NA167>/_run/probe_type3_2026-10-02/`, `<NA167>/_run/probe_export_frames_2026-10-02/probe_report.md`.
Every tool now REFUSES these exports with a `wrong-hemisphere` diagnosis naming the cause; none of
them corrects data. **No NA167 Cesium/Nira deliverable can be made until the owner picks a remedy:**
(A) export with project/output CRS pinned to `epsg:32753` and relabel the result `epsg:32653`
(exact for E/N, heights unchanged; the relabel edits the `.rsInfo` the oracle treats as
RealityScan's record - say whether that edit is sanctioned and which tool does it), or
(B) re-import the flight log into the alignments as 53N and re-georeference. Open science
question either way: yaw priors (5 deg accuracy) met ~10 deg of grid convergence at 84 S.

### What landed (all uncommitted)

- **Preflight layer** `modules/rs_preflight.py` (+ `testing/conftest.py` sets `RS_PREFLIGHT=off`
  suite-wide): install, first launch, install-xml formats, params files vs the owner's GUI
  "universes" (`Metadata/_gui_reference/*.xml` + `manifest.xml`), app pins
  (`Metadata/AppSettingsPins.xml`, applied with `-set` on boot/reuse/attach - never a raw
  registry write), reconstruction params. Policy `auto` (owner decision), `RS_PREFLIGHT_REPAIR=
  hybrid|refuse`. `RS_PREFLIGHT=off` is the only bypass (owner switch; an agent never sets it).
  `flightlog_format` gained `read_entries`, `missing_formats`, `repair=`, stale-own-block repair,
  atomic write, `--replace` / `.vouched`.
- **Gates on every execution path**: `RealityScanCLI.run_batch_script` / `run_attach_script`
  (raise `PreflightError`; never converted to a failed result), `run_decimate.Rs`, `main.py`
  (`RSModule.preflight()` on every enabled module before any runs), every driver after
  `parse_args`, `SetVariables.bat` for every hand-run script (exit 1-5 contract in its header),
  `startRealityScan.bat :applyPins` (reuse branch now re-pins), wildscan plan + RunScreen.
- **Export correctness**: `cesium_placement` refuses coordinate types 0 and 3 and validates the
  old identity/no-matrix passthrough; `modules/export_oracle.py` proves each export against its
  preset (echo, frame, type 2 offset, parts, layers, Unreal readiness, FBX reader);
  `publish_nira` uploads `.rsInfo`, only referenced textures, refuses on any oracle BLOCK.
- **Probe-proven presets** (step 6): Nira OBJ by parts, Cesium `Obj_MetricShifted`, Unreal
  `FBX_Parts` all type 2 / zero rotation / unit scale / normals and normal+unwrap layers off /
  TileType 0; `PLY_DensePoints` type 2 (PLY is float32); new `LAS_ProjectOutput` type 1;
  `Local_*` trio for `--local-frame`; `EXPORT_PROFILE_SEVERITY = BLOCK`. Export drivers refuse
  an unpinned georeferenced export (`--crs` / `--flight-log` / `RS_PROJECT_CRS`, or
  `--local-frame` = `RS_ALLOW_UNPINNED_CRS=1`); every export is oracle-verified after it is
  written (`.bat` exit 6 blocked / 7 unverified); ExportDeliverables writes `las/`; export format
  folders must be EMPTY before a run (deliverables never overwritten). Deliverable unwrap is 16K
  (`Unwrapping_Simplified_AdaptiveTexel_16k.xml`) in `GenerateModel.bat` and `_run/model_sweep.py`.
- **Probe driver** `tools/probe_export_frames.py` + `Scripts/ProbeExportFrames.bat`; **Unreal**
  5.7.4 import proven (Nanite builds; import with Convert Scene Unit ON or the mesh is 100x small).
- Docs: rs-reference 01-06/09-12 + README, ARCHITECTURE, AGENT_OPERATIONS sec. 6 (pins and
  install repair are sanctioned under `auto`), FINDINGS (append-only, SUPERSEDED
  markers). `sensorsdb.xml` moved to `archive/`.

### Not done, on purpose

- **SUPERSEDED 2026-10-03** by the owner ("Overwrite. 16k now."): the in-place 16K re-unwrap is
  built as `<NA167>\_run\unwrap16k.py`, not yet run (2026-10-03 section above). As written then:
  **Step 7 (16K)**: the A/B is only meaningful on a component that stalled (079/083/087 - hours),
  and the re-unwrap of 61 models SAVES into `proc/NA167_H2075_10sept_smoothed_2026-09-30.rsproj`
  (a deliverable source: never overwritten without the owner) - and remedy (B) above may change
  that project first.
- The hand-run AlignZone.bat check against a scratch install with the stock `flightlogs.xml.bak`
  (the plan reserves it for the owner).
- Nothing was committed. The owner's own uncommitted work from before this session (GenerateModel
  7-pass recipe, the adaptive XMLs, the two deleted 16K files) is snapshotted in
  `<NA167>/_run/preflight_work/baseline_2026-10-02/` (`tracked_changes.patch`, `untracked/`,
  `HEAD.txt`) so it can be committed separately from this work.

### Ranked owner decisions

Decisions 1-5 were made by the owner on 2026-10-03 (FINDINGS 2026-10-03, owner decisions);
6 and 7 are still open.

1. NA167 hemisphere remedy (A) or (B) - blocks every NA167 deliverable.
   **RESOLVED 2026-10-03: remedy (A), relabel** (FINDINGS 2026-10-03 [NA167 H2075]).
   Built and proven on a copy of `<NA167>/_run/relabel_proof_2026-10-03` (oracle 0 BLOCK
   under epsg:32653, Cesium dry-run anchor 133.9496 E 5.6720 N, undo byte-identical), not
   yet run on the project. The export, when the owner says go (an EMPTY `--exports`):
   `py -3.13 modules/export_deliverables.py --project <NA167 smoothed .rsproj> --exports
   <EMPTY dir> --names <list> --relabel-to epsg:32653 --flight-log
   C:\Users\jonat\Desktop\NA167_H2075_9-11-26\raw\nav\flight_log_53N.txt --relabel-reason
   "owner decision 2026-10-03, remedy (A), FINDINGS 2026-10-03 [NA167 H2075]" --keep-project
   --mesh-suffix Smoothed_Textured`
   (`--keep-project` until the owner rules on the 6 stray "Model N".) **DECIDED 2026-10-03,
   superseding `--mesh-suffix Smoothed_Textured`:** "Overwrite. 16k now." and "Deliverable is
   smallest manifold mesh and reprojected" - per component the smallest mesh, made manifold by
   the recipe's own manifold step (`-closeHoles 10000` then `-cleanModel`), unwrapped at 16K,
   texture reprojected from `<comp>_HighPoly_Textured`, saved IN PLACE into
   `proc/NA167_H2075_10sept_smoothed_2026-09-30.rsproj`; built 2026-10-03 as
   `<NA167>\_run\unwrap16k.py` (dry run READY, NOT run - owner's GO), which names the mesh
   `<comp>_Deliverable_16k`, so the export then takes `--mesh-suffix Deliverable_16k`. Asked the
   same day (owner: "I never researched that"): whether simplification should use density
   equalization and other settings - answered 2026-10-03, keep them (FINDINGS 2026-10-03
   [OWNER] density equalization). By hand, per folder: `py -3.13 -m modules.hemisphere_relabel <folder> --from epsg:32753 --to
   epsg:32653 --reason "<why>" --flight-log <log>`; `<folder> --undo` restores.
   Review fixes (same day, FINDINGS "Review of the relabel"): the flight log and the
   reason are now REQUIRED (no log let a wrong zone relabel clean, 600 km off; no default
   reason may speak for a dive); the oracle holds a LAS's own GeoKeys to its sidecar and
   blocks a recorded file that is gone; `--undo` clears the tool's leftover temp files
   with or without a record. Proof re-run on a fresh copy: see that entry.
2. Sign-offs on the deviations from the owner's `export_params.xml`: rotation -90/-90 -> 0,
   UDIM (TileType 2) -> 0, unwrap layer off, number format 2 (probe: 2 and 3 both write 6
   decimals), large-triangle threshold 238/400 vs Nira's 250.
   **DECIDED 2026-10-03: signed off as recommended.** Rotation 0/0/0, UDIM off (TileType 0),
   unwrap layer off and number format 2 accepted; the thresholds stay the owner's 238 (texture)
   / 400 (unwrap), Nira's 250 declined. The preset headers, `_gui_reference/manifest.xml`,
   rs-reference 10 sec. 13.6 and `testing/test_export_presets.py::SIGN_OFFS` now say "owner
   sign-off 2026-10-03" where they said "awaiting owner sign-off". No value changed.
3. GUI exports owed, saved verbatim into `Metadata/_gui_reference/` under the names the preflight
   WARNs print: reconstruction panel (-> also `Metadata/ReconstructionParams.xml`), export dialog
   for FBX, PLY, LAS, GLB, and unwrap + texture in MaxTexturesCount and FixedTexelSize style.
   **DECIDED 2026-10-03: yes, the owner will provide them.** Until each one lands, its preflight
   WARN stays and that preset's completeness is not checked.
4. Owner-recipe defect: `GenerateModel.bat`'s fallback unwrap can never succeed -
   the errors file is sticky, so after the adaptive unwrap fails the fallback's `:run` fails too.
   Fix: move the errors file to `expected_unwrap_<inst>.txt` before the fallback (FINDINGS,
   rs-reference 12 F-96).
   **DECIDED 2026-10-03: "implement generate-model fix"** - DONE 2026-10-03: `:unwrapFallback`,
   moving the file only for 0x83000003 / 0x83000002 (`testing/test_generate_model_fallback.py`;
   FINDINGS 2026-10-03 [PREFLIGHT]). Owed: the live check on one rejected mesh (NA167 077).
5. `GrowZone.bat`, `CalibCellAlign.bat`, `NightGrow.bat`, `AlignImagesFromFolder.bat` apply only
   28 of AlignmentParams.xml's 35 keys (the 7 s2NNl keys dropped); the gate WARNs. Port
   AlignZone's loop? (changes what those aligns run with).
   **DECIDED 2026-10-03: port it** ("We always want to err on the side of conservative for
   accuracies with RealityScan; recommendation accepted") - DONE 2026-10-03 for all
   four (NightGrow.bat's in `:applyAlignKeys`; `testing/test_align_all_keys.py`), so the 7 accuracy keys (`s235l`-`s237l` camera prior
   X/Y/Z, `s251l`-`s253l` control point, `s254l` defined distance) are applied, not left to the
   instance. The policy is recorded in `docs/AGENT_OPERATIONS.md` (working practices) and
   rs-reference 07 sec. 3.2, quoted (corrected by the review the same day): in force, every align
   applies the params file's accuracies, never an instance's leftovers. Whether "conservative" also
   means LARGER values is not in the owner's words - if it does, the camera-prior accuracies in
   force (X/Y 5 m, Z 0.5 m, against RealityScan's 10/10/20 m and the NA167 log's per-image
   10/10/1.0 m) are candidates to loosen (2026-10-03 decision 2) - the owner's call; unchanged.
   **DECIDED 2026-10-03 (evening): "Should I loosen the prior accuracies? Yes"** - DONE: X/Y/Z
   now 10/10/20 m, YPR 15/30/15 deg, `s254l` 0.1 (HANDOFF 2026-10-03 above). NightGrow.bat has
   since been archived, so three scripts plus AlignZone carry the loop.
6. Smaller: `RS_EXPORT_SKIP_PLY` now also skips the LAS; an inherited `RS_PROJECT_CRS` is still
   pinned on local exports; attaching to an unresponsive instance is now refused under `auto`
   (the pins cannot be delivered) except ModelToFinal (NightGrow, the other, archived
   2026-10-03); flightlog_format will not
   auto-replace a stale own format when no `.bak` proves it is not stock.
7. Commit plan: suggest (i) the owner's pre-session recipe changes, (ii) this work, (iii) docs.

### Exact next commands

```bat
cd /d C:\Users\jonat\source\repos\RealityScan_CLI
py -3.13 -m pytest testing -q
py -3.13 -m modules.rs_preflight --check
py -3.13 -m modules.export_oracle "C:\Users\jonat\Desktop\NA167_H2075_9-11-26\_run\probe_export_frames_2026-10-02\cases\a_obj_t2_r0" --preset "C:\Users\jonat\Desktop\NA167_H2075_9-11-26\_run\probe_export_frames_2026-10-02\presets\a_obj_t2_r0.xml" --crs epsg:32653 --flight-log "C:\Users\jonat\Desktop\NA167_H2075_9-11-26\raw\nav\flight_log_53N.txt"
```

The last one must refuse with `wrong-hemisphere` and nothing else. Artifacts:
`<NA167>/_run/probe_export_frames_2026-10-02/` (40 exports, report, registry snapshots),
`<NA167>/_run/probe_type3_2026-10-02/`, `<NA167>/_run/ue_import_2026-10-02/` (throwaway UE
project + report), `<NA167>/_run/preflight_work/` (baseline snapshot, workflow reports
`wf1-4_result.json`). `<NA167>` = `C:\Users\jonat\Desktop\NA167_H2075_9-11-26`.
