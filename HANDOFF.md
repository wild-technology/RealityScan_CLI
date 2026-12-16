# HANDOFF — state of the July 2026 overhaul

## 2026-10-07 11:10 - NA167 EXPORT COMPLETE AND READY TO PUBLISH (61/61, 244/244 relabelled); OOM crash recovery + las_clean built; main pulled; diff reviewed - read this first

Suite `py -3.13 -m pytest testing -q`: **3036 passed, 1 skipped (180 s)**. Preflight **0 BLOCK,
12 WARN**. `main` == `origin/main` (f0306a9); **nothing is committed** - the owner said "keep
changes local"; the commit plan is in `docs/DIFF_REVIEW_2026-10-07.md`.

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
  (`_run/simplify_ab.py`, owner launches). Agents may run pure-Python drivers here; a detached
  (WMI) launch and `git checkout --` were denied by the classifier - the owner launches
  RealityScan drivers and discards files.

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
- Add to the commit plan in docs/DIFF_REVIEW_2026-10-07.md: commit 6 (export) gains las_clean,
  the OOM policy and their tests.

### Diff review 2026-10-07 (owner: "pull from repo and work through the diff; keep local")
- Pulled: 3 upstream doc commits merged into HANDOFF.md / AGENT_NATIVE_ROADMAP.md by three-way
  merge on LF-normalised copies (CRLF local vs LF upstream); no local change lost.
- `docs/DIFF_REVIEW_2026-10-07.md`: no High defects in any of the four slices; six fixes applied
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
4. Owner questions left: the 6 stray "Model N"; flushing `C:s_cache
a167_agent`.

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
   (ARCHITECTURE, rs-scripts rule, roadmap, rs-reference 02/03/09) now say archived.

### UX AUDIT + FIXES (owner's next task; "guide the user through steps, readable language")
- Audit: `docs/UX_AUDIT_2026-10-06.md` - 45 findings (10 P1 / 24 P2 / 11 P3), guided six-step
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
  AlignImagesFromFolder rows in ONE atomic write (temp file, py_compile, load, `os.replace`). The
  launch guard keeps every name (a test per archived file). Every live reference now says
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
  `na167_agent` still holds returned 0x82000017. An agent's request to quit `na167_agent` was
  denied by the session's safety classifier - closing it is the owner's action.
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
   `cameras.json`. That went beyond the answer - the question (the main session's point 3) was
   about the alignment file's accuracies, the 2026-07-26 decision cited for it does not address
   the legacy rows, and the policy's own point 3 says such a value is listed, not changed - so
   they are back at 10 / 10 / 5, PENDING THE OWNER: decision 9 below. The test pins them exactly
   (one named exemption from the 15 deg floor; any other family below 15 still fails).
2. **"Should I fix NightGrow? WTF is this. If orphaned code or AI one-off run/patch, remove."** -
   it was both: an AI-written script for ONE overnight ON2026 campaign (0c99eef 2026-08-11, eight
   commits in five hours, `M:\ON2026_run2` hardcoded in its driver), nothing in production called
   it, and its mode dispatch had been broken since 2026-08-12. ARCHIVED (plain moves; git sees
   delete + untracked): `archive/legacy_scripts/NightGrow.bat` (`:: ARCHIVED 2026-10-03` header,
   body byte-identical), `archive/campaign_drivers/run_workbench_night.py` + `yellow_filter.py` +
   `results/yellow_sample600*.csv`; its `rs_preflight.WORKFLOWS` row and the 19 test cases that
   drove it removed, 4 absence tests added; ModelToFinal.bat is now the one `attach_pins`
   script. No live reference remains outside `archive/` and FINDINGS history (the launch guard
   keeps its `nightgrow` name on purpose - a test proves it refuses the archived copy - and the
   rules/rs-reference mention it only as archived). **New finding:** the broken dispatch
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
   author) was proven by the integrator on synthetic meshes, through simplify_ab's own
   `decide()`. **Not launched:** this session could not launch RealityScan, and the driver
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
   integrator) - rs-reference 02/05/07/08/11 carry a CORRECTED note.

Integration, this pass: the last live NightGrow mentions went from `realityscan_cli.py` (three
comments), `startRealityScan.bat` (one echo), `SetVariables.bat` (one comment),
`AppSettingsPins.xml` (one comment) and `docs/AGENT_NATIVE_ROADMAP.md` (marked done); stale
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
   **ANSWERED 2026-10-04: "yes" - DONE (2026-10-04 section above; FINDINGS 2026-10-04
   [HARNESS]):** every file named here archived; `ComputeModel.bat` and `FlushCache.bat` kept;
   the backup stays in Scripts (the 7-pass recipe is still uncommitted). (ComputeModel and the
   backup were moved in that pass and put back on review the same day; whether to archive
   ComputeModel now is a new question, above.)

Not updated in this pass (other owners' files, unchanged since the earlier pass): rs-reference 12
F-96 / O-32, 09 (~2155 "cannot succeed", ~2319 "sign-offs still owed"), 11 (~315, ~1762);
CONTRIBUTING.md "Agent-facing entry points" (mesh_topology, --topology).

### Exact next commands

```bat
cd /d C:\Users\jonat\source\repos\RealityScan_CLI
py -3.13 -m pytest testing -q
py -3.13 -m modules.rs_preflight --check
:: monitor the live chain (reads its log; the agent sessions avoid even that):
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

Executed the approved plan `C:\Users\jonat\.agent\plans\c-users-jonat-desktop-rs-settings-direct-recursive-crane.md`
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
- **Probe driver** `testing/probe_export_frames.py` + `Scripts/ProbeExportFrames.bat`; **Unreal**
  5.7.4 import proven (Nanite builds; import with Convert Scene Unit ON or the mesh is 100x small).
- Docs: rs-reference 01-06/09-12 + README, ARCHITECTURE, AGENT_OPERATIONS sec. 6 (pins and
  install repair are sanctioned under `auto`), rules, skills, FINDINGS (append-only, SUPERSEDED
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

---

## 2026-09-03 — RECONCILED: one `main` again, agent-native lane adopted, read this first

Three lines became one. `main` now = the NA165/H2060 line + the
`remove-xmp-sidecars` line (merge `b640c81`) + the agent-native tooling
(`d38d5f3`, cherry-pick of `37d6d41`). Suite **725 passed, 1 skipped,
~22 s** with `python -m pytest testing -q`. Nothing running. Tag
`manual-era-final` marks `b640c81`, the last tree before the restructure
(the WildScan TUI and campaign drivers are recoverable from it).

Owner rule for the merge: main is the base and carries the latest actual
processes; every additive sidecars feature kept; nothing dropped except
literal duplicates. The plan is `docs/AGENT_NATIVE_ROADMAP.md`; this
session executed its Phase 0.

### What landed

- **Align identity: both mechanisms, main's default.** `AlignZone.bat` and
  `realityscan_interface.py` keep main's in-session `-exportXMP` harvest as
  the DEFAULT; `RS_LEGACY_XMP_IDENTITY=0` selects the sidecars line's
  non-destructive `-exportRegistration` CSV capture. The calibration-sidecar
  repair follows the same switch. `prior_groups.py` + `RS_PRIOR_GROUPS_FILE`
  replay run on EVERY align, walking the pool root.
- **Export CRS unified on `RS_PROJECT_CRS`**; `export_deliverables.py` keeps
  `--flight-log` / `--crs` and feeds it. `RS_OUTPUT_CRS` is gone.
- **cameras.json / MOUNTS**: full union; `wca_cinema` pitch 0.0 per the
  2026-08-14 owner correction, 45 on `wca_upper` / `na168_upper`.
- **Agent-native lane**: `modules/run_charter.py`, `modules/verify.py`,
  `wildscan/plan.py`, `RS_NO_SETTINGS_INHERITANCE`, `.agent/hooks/` +
  `settings.json`, five skills, `docs/ARCHITECTURE.md` (now carrying the
  merged architecture detail that left CONTRIBUTING.md).
- **Hooks call `python`, not `py -3.13`** — this box has Microsoft Store
  Python 3.13 and NO `py` launcher, so the guards would never have fired.
  Proof they fire now: this session's own Bash call was BLOCKED by
  `guard_rs_launch.py` because its text quoted `ProbeCalibGroups3.bat`.
  Consequence to know: a non-read-only shell command that merely MENTIONS a
  workflow script name is refused; put such text in a file, or start the
  command with a read-only tool (`grep`, `cat`, `git`, `python`, ...).
- `guard_rs_launch` now covers every script under `RS_CLI/Scripts`
  (Probe*, AlignImagesFromFolder, and any future one).

### OPEN — owner decisions (numbered as in the roadmap)

1. **D1 — do CLI prior groups take effect?** main's FINDINGS 2026-08-08 says
   `-setPriorCalibrationGroup` is silently non-functional from the
   delegated CLI; the sidecars line ran H2080/H2063 with `prior_groups.py`
   and never measured it. FINDINGS `[RECON] 2026-09-03 - prior-groups
   claim: main and remove-xmp-sidecars disagree`. The solved-focal-equality
   oracle on the smoke fixture settles it; flipping the default is one line
   in each of the two files.
2. **D3 — `85c556a` (Zeuss 25/45, orientation hardness 2.0) NOT adopted.**
   Science, un-A/B'd by its own message. Preserved as tag
   `agent-native-execution-final`; review on its own.
3. **D6 — the old checkout** `C:\Users\produ\coyotethings\tools\RealityScan_CLI`
   sits on `remove-xmp-sidecars`; the five
   `coyotethings\tools\*.py` staging scripts hardcode that path. Roadmap
   Phase 2 moves them into `modules/staging/`.

### Branches

`remove-xmp-sidecars` and `agent-native-execution` were deleted on origin
after the 2026-09-03 push, but both are back (as of 2026-09-30) and each holds
commits found on no other branch or tag. They are live — do not delete them as
part of any cleanup. Left alone too: `archive/on2026-model-to-final-pre-rebase`.

`cesium2unreal` no longer lives here. On 2026-09-30 its four commits moved,
with their history, to
[`wild-technology/UnrealToolset`](https://github.com/wild-technology/UnrealToolset),
which is now the live copy. The head of
`agent/cesium-ion-georeferenced-ue5-vvpoau` is tagged `cesium2unreal-final`,
and that branch is superseded: it, and `unrealtoolset-split` once merged,
are the only branches safe to delete in this cleanup. Upstream of it,
`publish_cesium.py` and `modules/cesium_placement.py` stay here: they put the
meshes on ion, and UnrealToolset picks them up from there.

### Next

Roadmap Phase 1 (`.agent/` substrate: permissions allow/ask, a
`SessionStart` status hook, CONTRIBUTING.md to ≤150 lines, `charter` / `status` /
`handoff` skills, `run-monitor` + `rs-reference` agents, path-scoped rules),
then Phase 2 (prompts fail fast, TUI removal with the planner extracted to
`modules/run_plan.py`, stage reports, `modules/launch.py`, staging scripts
in).

### Exact next commands

```bash
python -m pytest testing -q
python -m modules.run_charter --init <results_root>/_agent/RUN_CHARTER.json
python -m modules.run_charter --validate <charter>
python -m wildscan.plan --charter <charter> --validate
python -m modules.verify --workspace <results_root> --json
```

---

## 2026-09-02 — NA165 / H2060 delivered end to end, read this first

**First full run of this pipeline from raw nav to exported deliverables.**
ExportDeliverables had never produced output on this machine before today.

### Done

| stage | result |
|---|---|
| ROVDataConcat stage 1+2 | 17 dives; H2049/H2050 excluded (degenerate `dives.tsv` rows) |
| georeference | 29,069 / 29,069 images matched, all exact |
| align | 20 components, 2,813 / 3,870 cameras (72.7%) |
| merge | one evolution (owner-capped); the abort was a real bug, now fixed |
| model | **20 / 20**, 14.3 h, census-verified |
| export | **20 / 20 with OBJ + FBX + dense PLY**, 91 GB |

Artifacts on the NAS, verified 2026-09-03 by a LIST-ONLY robocopy pass
(61,642 files / 253.9 GB across the three trees; 0 to copy, 0 mismatch,
0 failed, 0 extras). Robocopy's default compare is name+size+timestamp,
so this is size/mtime parity plus matching aggregate byte totals - NOT a
content hash. Use /BYTES-level hashing if a checksum is ever required:
`Y:\RUMI Projects and Output\NA165_H2060\{master,exports,preprocessed_images}`
Master project: `master\assembly\NA165_H2060_master.rsproj` (119.5 GB).

### What made this run hard (all fixed, all in FINDINGS.md)

Ten defects. The expensive ones shared two shapes:

1. **Pool layout moved where data lives and consumers kept looking in the old
   place.** FIVE of them: `bbox_from_flight_log`, `build_union_flight_log`,
   `scale_oracle.load_nav_positions`, the align stage's pool gate, and the
   merge's identity harvest. Grep `RS_MERGE_IMAGES_ROOT`, `images_root` and
   `split(';')[0]` before adding a sixth.
2. **A guard that answers the wrong question.** `run_models` wrote a full
   119.5 GB dated project copy immediately after aborting for low disk, and
   again when 157 GB free "passed" a fixed threshold - taking C: to 0.01 GB
   once. Now sized against the actual project.

Also: the dense-PLY "missing model" was a missing `-selectComponent`;
`0x80070057` from process 21856 is RealityScan's **-selectModel-cannot-resolve**
signature, and it is fatal in export because `:run` reads a STICKY errors file.

### Running

Nothing. All background tasks stopped, all scheduled tasks removed.

### Ranked loose ends

1. **`:run`'s sticky errors file** — one tolerated failure poisons every later
   command in the session, and errors get misattributed to whatever ran last.
   The primitive already exists (`try_delete_model` MOVEs to
   `expected_<reason>_<inst>.txt`); a shared `:try_run <tag> <cmd...>` would
   generalise it. This is the single highest-value cleanup left.
2. **Verify the CRS pin on the next dive.** `5c545e3` sets project + output CRS
   from the flight log's zone before `-importFlightLog`. Confirm a fresh
   `.rsInfo` declares the dive's own EPSG rather than a leftover. H2060's
   exports still carry the old arbitrary `55N` label — the GEOMETRY is correct
   ECEF (verified: 300k vertices resolve to the H2060 site), only the label is
   wrong, so re-export if a downstream tool trusts that attribute.
3. **`exportCoordinateSystemType=3` writes ECEF**, not the project CRS. Closes
   rs-reference OPEN question 16. Type 0 (PLY) still unobserved.
4. **Cache capacity.** ~72 GB per mid-size component, and `-clearCache` does
   NOT reliably reclaim it (148 GB -> 2.7 GB once, 148 -> 90.6 GB the next
   time). A COLD directory reset does. Budget accordingly.
5. **C: is at 43 GB free.** Local copies under `NA165_H2060_RS` are redundant
   now the NAS copy is verified; `master` + `exports` alone is ~210 GB.
   Owner decision — nothing deleted.

### Exact next commands

```bat
:: push from this machine (GCM CANNOT auth headless; gh device flow works)
gh auth status
git push origin main

:: re-verify the NAS copy (rc=0 means already in sync)
"C:\Users\produ\Desktop\CoyoteThings\NA165_H2060_RS\_agent\sync_to_nas.bat"
```

`gh` 2.99.0 is installed at `C:\Users\produ\bin\gh.exe` and registered as git's
credential helper for github.com. Git Credential Manager 2.5 hangs on a GUI
dialog from a non-interactive shell (rc=124); forcing
`credential.gitHubAuthModes=device` produced no output either. Never accept a
PAT pasted into chat — use the gh device flow.

## 2026-08-31 — AGENT-NATIVE EXECUTION LANE, read this first

*(Cherry-picked onto the reconciled `main` on 2026-09-03 and the branch
deleted; the section is kept as written. See the 2026-09-03 section at the
top for what changed in the adoption.)*

Branch **`agent-native-execution`** (off `main` @ `2900c1f`). Nothing
running. Suite **639 passed, 1 skipped, ~25 s** (was 559). Owner's goal:
move from a product run by hand to one always executed by a Agent-guided
workflow. The design principle applied throughout: **every rule that lived
only in prose is a rule that could be forgotten** — so each was pushed
down to the cheapest layer that can enforce it.

### What landed

1. **`modules/verify.py` — the census/verify ORACLE.** One call answers
   "did it actually work", as JSON, read entirely from artifacts on disk.
   `py -3.13 -m modules.verify --workspace <ws> --json`; exit 0 ok /
   1 incomplete / 2 blocked / 3 absent. On top of the existing census it
   checks what a camera count cannot see: zones aligned from different
   nav or settings, zones with no `align_inputs.json`, mixed coordinate
   frames, and measured scale outside 0.90–1.10. 15 tests.
2. **`modules/run_charter.py` — the run charter as DATA.**
   `--init` / `--validate` / `--check --path/--instance`. Enforces the
   AGENT_OPERATIONS touch rules mechanically: source and nav read-only
   forever, protected paths refused (protection wins over containment, so
   a protected tree inside the results root stays protected), writes
   confined to results-root + repo, and the agent's instance separated
   from the owner's. Case-insensitive, because NTFS is. 23 tests.
3. **`RS_NO_SETTINGS_INHERITANCE`** in `module_base/settings_store.py`.
   Gates the PROMPT path only (`prompt`/`ask`/`prompt_bool`); plain `get`
   is untouched so machine constants still resolve. A refused inheritance
   prints what it refused — it must not look like an absent value.
4. **`wildscan/plan.py` — the run plan, headless.** Third consumer of the
   `build_commands` planner, alongside the TUI and `runner.py`.
   `--charter <c> --validate` proves every argv against `main.py`'s OWN
   parser before anyone runs it, and names any charter answer that
   reached no command. 17 tests.
5. **`.agent/hooks/` + `.agent/settings.json`** — three guards:
   direct RealityScan/`.bat` invocation (hard rule 1), charter write
   violations, CRLF on `.bat`/`.vbs`. **Liveness-tested** per sec.1.1 — 25
   tests in `testing/test_agent_hooks.py`.
6. **`.agent/skills/`** — `rs-lookup` (routes any RealityScan question
   into `docs/rs-reference/` in one hop), `drive-run`, `merge-zones`,
   `publish-cesium`, `finish-model`.
7. **CONTRIBUTING.md trimmed 21.0 KB → 15.9 KB** while gaining the new tooling.
   The module-by-module tour moved verbatim to **`docs/ARCHITECTURE.md`**
   — it is reference material, and CONTRIBUTING.md is paid on every turn of
   every session including every subagent.

### Read this before the next session

- **The hooks are not live in the session that wrote them.** the automation session
  loads `.agent/settings.json` at session start, so the guards arm on the
  NEXT session. Re-run `py -3.13 -m pytest testing/test_agent_hooks.py -q`
  if you want proof they still fire.
- **The charter guard is opt-in by design.** It does nothing unless
  `RS_RUN_CHARTER` is set, so the owner's interactive sessions are
  unaffected. A set-but-BROKEN charter blocks — believing you are
  constrained while nothing checks is the dangerous state.
- Nothing here has touched production data or run RealityScan. Every test
  is fixture-based; no instance was booted.

### Ranked loose ends

1. **`_KIND_BY_NAME` in `wildscan/session.py` is keyed by non-flags**
   (`batch_input_image_dir`, `geo_input_image_dir`, `rs_flight_log_path`,
   ...). The real names are `b_*` / `r_*`. It drives question KINDS in the
   TUI (path vs file vs text validation), so the fix needs the portal's
   question path checked end to end — not done here. FINDINGS
   2026-08-31 [HARNESS].
2. **No driver calls `guard_write` yet.** Enforcement is currently at the
   hook layer (agent writes) and the CLI layer (`--check`). Wiring
   `modules.run_charter.guard_write` into `merge_zones` / `run_models` /
   `export_deliverables` would extend it to writes the drivers make
   themselves.
3. **The oracle does not yet read `publish_report.json` provenance** — it
   censuses publish state through the existing stage detector only. Cesium
   placement verification stays in `publish_cesium.py --verify`.
4. **`docs/AGENT_OPERATIONS.md` and `docs/RUN_CHARTER.template.md` still
   describe the prose charter.** They are accurate but no longer the only
   form; a pass to cross-reference the JSON schema would help.

### Exact next commands

```bash
py -3.13 -m pytest testing -q
py -3.13 -m modules.run_charter --init <results_root>/_agent/RUN_CHARTER.json
py -3.13 -m modules.run_charter --validate <charter>
py -3.13 -m wildscan.plan --charter <charter> --validate
py -3.13 -m modules.verify --workspace <results_root> --json
```

---

## 2026-08-31 — CESIUM DEPTH SOLVED, read this first

**The owner's standing complaint — "Cesium appears to ignore depth" — is
answered, and it was never Cesium.** ion honours below-ellipsoid heights
*exactly*: a probe asked for h = -512.46 m and read back h = -512.46 m,
error -0.000 m (ion asset `5171554`, `testing/probe_cesium_depth.py`, KEPT).
Two other faults produced every sea-surface asset:

1. RealityScan's **Share to Cesium ion never georeferences** — its own Help
   says the model "does not have to be georeferenced ... define its
   approximate position" later, i.e. hand-placed at ~sea level.
2. Even where placement *is* carried (the Cesium 3D Tiles LoD export), the
   project CRS is **2D** and declares no vertical datum, while the Z it
   carries is a depth below the **sea surface**. Cesium reads every height as
   above the **ellipsoid**. The gap is the geoid undulation N — **+72.69 m**
   at the NA168 H2080 site, +70.4 m Solomon Sea, -27.1 m Gulf of Mexico.

**Proof it is fixed:** `NA168 H2080` republished as ion asset **`5171556`**
(https://ion.cesium.com/assets/5171556). Independent read-back of its own
`tileset.json`, decoded outside the publishing code: lon 133.634688,
lat 3.584574, h = **-512.46 m** ellipsoidal = **-585.16 m below the sea
surface**, inside the dive's nav range (-1030.91 .. -532.16 m). Extents asked
12.7 x 11.7 x 30.6 m, ion reported 12.7 x 11.7 x 30.6 m.
The three older assets still sit at **+2.1 / +0.0 / +23.7 m**.

### What changed

- **NEW `modules/cesium_placement.py`** — reads the export's `.rsInfo` for CRS
  and `transformToModel`, DERIVES the correct reading of that matrix rather
  than assuming one, converts sea-surface depth to ellipsoidal height through
  EGM2008, and localises the mesh into East-North-Up metres.
- **`publish_cesium.py` rewritten** — now uploads a LOCAL-frame mesh with
  `options.position=[lon, lat, h]` instead of raw UTM + `inputCrs`, and
  **verifies placement by decoding the finished tileset**. Dropped the stale
  `targetVersion`; added `geometryCompression`.
- **`publish_batch.py`** — forwards `--flight-log` (nav cross-check) instead
  of `--input-crs`, and runs every Cesium publish with `--verify`.
- **`requirements.txt`** — `requests`, `boto3`, `pyproj` were all MISSING;
  `publish_cesium.py` could not run at all before today.
- **`wildscan/session.py`** — the portal's publish stage passed the now
  deleted `--input-crs`; it forwards `--flight-log` instead. That break
  passed the whole suite, so there is now a test feeding the portal's
  publish argv to `publish_batch`'s OWN parser, the way this repo already
  does for `main.py`.
- **40 new tests**; suite 498 -> 537.

### Traps worth remembering

- **PROJ silently applies a ZERO geoid correction** when the grid is absent —
  `Transformer.from_crs('EPSG:9518','EPSG:4979')` succeeds offline and returns
  Z unchanged. Everything here passes `allow_ballpark=False`, which raises.
  The EGM2008 grid (~80 MB) needs `PROJ_NETWORK=ON` or a local `projsync`.
- **`root.boundingVolume.box` is NOT the geometry** — it is the padded octree
  root cell and read 20x20x20 m for a 20x8x3 m probe. Use
  `root.metadata.properties.tightBoundingBox`.
- **ion cannot reposition after tiling** — `PATCH /v1/assets/{id}` accepts only
  name/description/attribution. Placement must be right at creation.
- **`3D_MODEL` + `position` is a staff-acknowledged ion bug** (tiling fails).
  Use `3D_CAPTURE`.
- The exported OBJ may sit in a **scrambled local frame** — NA168's is ~350 km
  from its site. Never publish on the flight-log CRS alone.

### Export-stage readiness (audited 2026-08-31)

The publish path needs three things from `ExportDeliverables.bat`. Two are
pinned and now test-guarded; the third is the open risk:

| need | state |
|---|---|
| `.rsInfo` written beside the mesh | **OK** — `MvsMeshExportInfoFile=true` in all three presets, test-guarded |
| no hidden shift/scale | **OK** — `MvsExportMove*=0.0`, `MvsExportScale*=1.0`, `MvsExportIsGeoreferenced=0x1`, test-guarded |
| geometry in a declared CRS | **UNVERIFIED** — `MvsExportcoordinatesystemtype=3` (OBJ/FBX), `0` (PLY); the `0..3` → Grid plane / Project Output / Shifted / Same-as-XMP mapping is `[INFERRED]`, and **no workflow pins a project or output CRS** |

**`ExportDeliverables` has never produced output on this machine** — no
`exports/` directory exists on any volume — so the chain is untested end to
end. The one `.rsInfo` verified (NA168 H2080) came from a manual export
(`exportCoordinateSystemType="2"`), not from these presets.

This is bounded, not silent: `cesium_placement` refuses when the sidecar
declares no CRS or no reading of `transformToModel` validates, so a first real
export fails loudly at `--dry-run` rather than publishing something wrong.

**Cheapest probe, and the next thing to do:** run one export, then
`py -3.13 publish_cesium.py --name x --dir <export>\obj --dry-run` and read
the reported lat/lon/depth. Seconds, no upload.

### Ranked loose ends

1. **The three legacy assets are still at the surface.** ion has no reposition
   endpoint, so fixing them means re-publishing from source. Owner decision:
   `2017323` NA149_H1953_CliffFace, `2335997` NA156_H2019_Rock_Coral,
   `2336618` NA156_H2011_Goosefish. The exports would need locating first.
2. **Only the `whole` form of a by-parts export has been published.**
   `--parts split` is implemented but never exercised against ion; parts share
   one anchor by design, but that is untested live.
3. **`--no-geoid` is untested live.** It exists as a deliberate escape hatch
   and warns loudly; nobody has run it.
4. **`MvsExportcoordinatesystemtype` 0 and 3 have never been seen in a written
   `.rsInfo`.** Only `1` (LAS, identity) and `2` (OBJ, local+transform) are
   observed. The repo's own OBJ presets set 0 and 3, so a third frame
   behaviour may exist. The resolver fails loudly rather than guessing.
5. **Probe asset `5171554` was kept** — delete it when you have looked.
6. **`MvsExportcoordinatesystemtype` 3 (OBJ/FBX) is unverified**, and no
   workflow pins a project or output CRS. Settle it by exporting the same
   model at each of the four GUI *Coordinate system* choices and diffing
   the written `.rsInfo` — that also closes rs-reference OPEN question 16.

### Exact next commands

```bat
:: publish one component, verified
set CESIUM_ION_TOKEN=<token>
py -3.13 publish_cesium.py --name "<name>" --dir <export>\obj ^
    --flight-log <cruise>\raw_images\flight_log_<zone>_UTM.txt --poll --verify

:: plan only, no upload
py -3.13 publish_cesium.py --name x --dir <export>\obj --dry-run

:: whole workspace
py -3.13 publish_batch.py --workspace <ws> --prefix "<wreck>"

:: re-run the depth probe (creates and deletes a ~2 KB asset). ARCHIVED 2026-10-04 (settled,
:: FINDINGS [CESIUM] 2026-08-31): it now lives in archive\campaign_drivers\ - pass --staging,
:: and run it only with the owner (it uses the owner's ion account and token).
py -3.13 archive\campaign_drivers\probe_cesium_depth.py --staging <tmp>
```

Reference: `docs/rs-reference/10-reconstruction-texturing-export.md` §17.2,
rewritten with the live-verified API contract. Raw log: `FINDINGS.md`,
`[CESIUM]` entries dated 2026-08-31.

---

## 2026-08-07 — ON2026 MODEL DELIVERED + NAV PREP BLOCKED, read this first

Different dataset and different lineage from the H2024 line below: ON2026
RH0042/RH0043 Voyis stereo, 38,948 images, `M:\ON2026 COLMAP processing\rs\`.
Nothing running. Rebased onto `9fcd876` and **PUSHED** 2026-08-07
(origin/main = d68f070); clean-sweep complete, 175 tests green.

**⚠ STRANDED COMMITS ON THE OTHER MACHINE (blocking doc work here).** A
Honeybadger-side session committed `085b89c` (a `docs/rs-reference/`
manual: 14 files, 27,703 lines, +5 FINDINGS entries) and `e4a4d10`
(full CONTRIBUTING.md rewrite + FROZEN header on the NA167 session notes) —
**never pushed**. Verified absent from origin and from both local
checkouts (2026-08-07). Until that push lands: make NO further edits to
`CONTRIBUTING.md` or the NA167 notes header; route any "canonical CLI
reference" content toward the incoming `docs/rs-reference/`; expect a
conflict-bearing rebase of this branch's 7 commits when it arrives.
That session also holds an un-integrated **D7 refutation** of the
merge-mechanism identity-fusing claim — local merge docs are
pre-D7 and the claim must be treated as CONTESTED until the evidence
arrives. Claim-by-claim status: `testing/VERIFICATION_BACKLOG.md` §A.
**First action for any session reading this: ask the owner to push from
the Honeybadger box.**

### THE DELIVERABLE

`M:\ON2026 COLMAP processing\rs\final\` — 96.5 GB, two exports of one model:

| artifact | detail |
|---|---|
| `ON2026_final.obj` | 9.37 GB, **30,160,616 verts / 60,322,228 faces**, scale 100 (Unreal preset) |
| `metric\ON2026_final_metric.obj` | same mesh at **true scale** — `.rsInfo` `settingsScale="1 1 1"`, vertex 0 `-1.7990 11.0154 0.4367` vs the Unreal build's `-179.8996 1101.5427 43.6697` |
| textures | 4 × diffuse + 4 × normal, each **8192 × 8192** (per set) |
| `ON2026_final.rsproj` | 17.2 MB + 48.5 GB data |
| `ON2026_premodel_checkpoint.rsproj` | +38.7 GB — rollback point taken **before** any model step |

Recipe: texture 4×8k → 4× simplify/clean → unwrap → reproject → export →
save, 4 h, `lastError:0` throughout, final `rev:147`. Driven by
`ModelToFinal.bat`, which **attaches** to a running instance — necessary
because the scene was reconstructed interactively in a GUI session and
every other workflow opens by calling `startRealityScan.bat`, whose
`-newScene -deleteAutosave` would have destroyed 9 h of reconstruction.

**The texture was built on UNCORRECTED imagery** — colour correction
aborted all four attempts and never completed (no completion line in the
app log). That is a quality ceiling, not a defect in the run. Re-texturing
from the checkpoint is the fix if it matters.

### DECISION IN FORCE (owner, pending)

Three questions block the nav re-run; nothing on that track can start
until they are answered:

1. **Where does the updated nav come from?** Nothing newer than the 08-04
   logs exists on `M:`. Candidates: generate from raw Subsonus/DVL/INS
   under `M:\ON2026\RH00xx`; an existing file elsewhere; or Voyis vSLAM.
2. **Is the ON2026 local Euclidean frame ENU or NED?** Decides whether YPR
   needs converting. Settle it against the bundle-adjusted poses already
   in `ON2026_final.rsproj`.
3. **Validation scope** — smoke fixture A/B, full-zone A/B, or straight to
   the full 38,948 run.

**DECIDED (owner, 2026-08-07):** `ModelToFinal.bat` now matches
`GenerateModel.bat` on both formerly-open recipe calls — default texture
preset is `4x8k` (the 2026-07-31 8K cap; `highpoly` = 2×16K remains
available explicitly) and simplify is `SimplifySmooth_80per_Params.xml`
(80%/pass, 0.80⁴ ≈ 41% of input triangles). Note the 2026-08-04 ON2026
deliverable predates this and was simplified at 70%/pass (≈ 24%).

### READ BEFORE PROPOSING ANY ORIENTATION CELL

The `[ON2026]` entries in the repo-root `FINDINGS.md` supersede an earlier,
wrong analysis produced in this session. Specifically:

- ON2026's orientation accuracies are 90° on all 38,948 rows because
  `--ori-acc` defaults to 90 in `colmap_studio/pipeline/export_rs_flightlog.py`
  — **not** because anything is broken.
- The accuracy A/B has **already been run and lost**: colmap_studio
  C-20260730-09 (2,262 images) makes 0.02 m / 90° the production winner;
  tight 10° orientation priors were actively worse. Do not propose it
  fresh — the open question is whether TRUE roll changes that.
- The pitch-convention "conflict" is now RECONCILED as two DIFFERENT
  degeneracies (see the updated `[ON2026]` entry): 1.3% = exporter-side,
  near-vertical views, already mitigated in the exporter; 24.9% = frames
  near pitch 90 (horizontal), which is RealityScan's own candidate YPR
  singularity (middle rotation of intrinsic Roll→Pitch→Yaw), the same
  degeneracy the H2023 line flags for Port at ~88°. The 24.9% reading is
  contingent on the unpinned Euler-order import settings — still OPEN, not
  established.
- The standing gate elsewhere in this log still applies: pin Euler order
  and camera mount in `FlightLogParams.xml` before any further cell.

### LOOSE ENDS, RANKED

1. Answer the three questions above.
2. ~~One template, two frames, no guard~~ **FIXED later the same day
   (177a81a)**: `write_flight_log_params` takes `frame=`, the shared
   template is UTM again, `FlightLogParamsLocal.xml` carries ON2026's
   local frame, and `ensure_frame_match` hard-fails a mismatched pair.
   (`ab_orientation_priors.py` now lives in `archive/campaign_drivers/`.)
3. Re-texture ON2026 from the checkpoint if colour correction matters.
4. Two ON2026 model paths now coexist: `ModelToFinal.bat` (attach to a live
   scene) and `testing/run_on2026_wreck.py:172` → `GenerateModel.bat`
   (headless from an on-disk scene, no `RS_HEADLESS` in its ENV block).
   Different lineages; keep them labelled.
5. `testing/NA167_SESSION_NOTES.md` has duplicate B10/B11 entries
   (pre-existing upstream, left alone) while `CONTRIBUTING.md` says "B1–B11".

### Exact next commands

Re-inspect the flight-log variants behind the `[ON2026]` nav entries:

```
cd "M:\ON2026 COLMAP processing"
py -3 -c "import csv,statistics as st; rows=[r for r in csv.reader(open('rs/flight_log_zones.txt',newline=''),delimiter=';') if len(r)>=13][1:]; print('n',len(rows)); [print(n, st.median(float(x[i]) for x in rows)) for n,i in [('pitch',8),('roll',9),('yaw_acc',10)]]"
```

Finish a model on an instance you did NOT boot (attaches; never resets a
scene; `*` = first available instance):

```
set "RS_SAVE_PATH=<out>\<name>.rsproj"
modules\realityscan_interface\RS_CLI\Scripts\ModelToFinal.bat "*" "<outdir>" <name> 4x8k true objmetric false false
```

## 2026-07-29 — H2024 COMPLETE + DELIVERABLE TOOLING, read this first

**Committed and pushed**: `656915b` (pipeline fixes, tests 115→143) and the
follow-up commit carrying WildScan, the export/publish tooling and the final
adversarial review's 20 applied findings (tests →157). Pull `origin/main` to
test in another instance.

**New since the models finished**: WildScan TUI (`py -3.13 -m wildscan`),
`ExportDeliverables.bat` (OBJ-by-parts per Nira guidance + FBX-by-parts +
ultra-dense colored PLY; sweeps the "Model N" residuals), `publish_cesium.py`
(ion REST, raw-OBJ + 3D_CAPTURE per Cesium staff guidance) and
`publish_nira.py` (official niraclient wrapper; Enterprise-gated). Texture
budget is now max 4 adaptive 16K textures in both texture passes. Facts:
Nira recommends OBJ not FBX and REFUSES PLY point clouds (LAS/LAZ/E57);
neither platform's in-app share is scriptable.

**Export state**: blocked mid-probe by an owner GUI session holding
H2024_Final_Assembly open (title carries an unsaved `*`); a watcher re-runs
the probe (smallest component first) when it closes, then the full set.

### THE DELIVERABLE

`F:/na156_h2024_v2/final_assembly/assembly/H2024_Final_Assembly.rsproj`
Dated copy: `F:/na156_h2024_v2/RC_projects/NA156_H2024_V2_merged_20260729`
(95.2 GB). **Six components, all modelled, all metrically measured:**

| component | cams | scale | model |
|---|---:|---:|---:|
| `cluster_0_a2_c0` — the HULL | 4,860 | 0.997 | 338.3 min |
| `zone_1_c0` | 1,634 | 1.084 | 249.3 min |
| `cluster_1_a1_c0` | 880 | 1.000 | 122.8 min |
| `zone_4_c0` | 576 | 0.947 | 106.1 min |
| `zone_1_c1` | 392 | 1.023 | 97.4 min |
| `cluster_4_a1_c0` | 133 | 0.980 | 40.1 min |

Three kept models each: `_HighPoly_Raw`, `_HighPoly_Textured`,
`_Simplified_Textured`.

**SIX, not the nominal seven** — align content-fused `zone_4_c2` into the
`zone_1_c2 + zone_4_c1` object (they share 343 images). If your eye says
otherwise, inspect `cluster_1_a1_c0` (880 cams); its pre-fusion inputs are
untouched under `aligned_components/` to rebuild from.

### What changed to get here, and why the previous answer was wrong

merged5's `cluster_1_a3_c0` (3,615 cams) was challenged by the owner and is
CONFIRMED WRONG: a rigid glue of eight disjoint objects. One of its 28 pairs
shared imagery; all three accepted attempts were `merge_georef`; RealityScan
logged "Finalizing 3/7/8" while the arithmetic scored exact fusions with zero
loss. Zero loss on a zero-shared-imagery "fusion" is the co-location
signature. The hull, by contrast, was an ALIGN fusion that lost 5 cameras —
real joint solving.

The rework, now default: `pair_gate=overlap` (components relate only when
they share imagery OR their bboxes truly overlap — transitive 20 m adjacency
is gone), merge rungs admitted only when the shared-image graph SPANS the
subset, and an empty-peel invariant that ABORTS rather than scoring a broken
instrument. Under it the 8 non-hull components partition into 5 clusters and
both fusions were align-driven and exact.

**Fused components cannot be scale-measured by the stem oracle** (merge-scene
XMP exports are ordinal, B10) — it correctly returned UNMEASURED and blocked
all three, including the hull. `testing/run_h2024_fused_models.py` measures
them correspondence-free by quantile ratio, validated against known-good
(1.045 vs stem 1.023) and known-bad (0.236-shrunk hull → FAIL). That is where
0.997 / 1.000 / 0.980 come from — the first time delivered geometry's scale
has been measured rather than inherited.

### LOOSE ENDS, RANKED

1. **Your GUI evaluation of the six modelled components.** Everything else is
   done; this is the only gate left.
2. **The ~5,000-camera model envelope does not plateau.** Peaks: 880 cams ->
   commit 138.6 GB / min RAM 2.8; 1,634 -> 139.9 / 2.0; **hull 4,860 -> 148.7 /
   0.9**. It completed with under a gigabyte of headroom on a 93.6 GB box.
   Treat anything materially larger as at risk, not covered by precedent.
3. **Benign but unexplained**: `-selectModel <tag>_HighPoly` returns the
   whitelisted empty-selection code in EVERY component's cleanup loop, leaving
   one cosmetic intermediate behind. Six for six.
4. **Five RealityScan probes queued, none run** (owner instruction: none until
   modelling completed — that condition is now MET). See FINDINGS "Queued
   RealityScan probes": Finalizing-N semantics, census of merged5's glued
   component, rigid-glue reproduction, the overlap probe's unfinished
   `arm_r2/arm_r6`, and the GenerateModel error-whitelist redesign.
5. **~285 GB reclaimed** from `merged`/`merged2`/`merged3`/`merged4` (bulk
   deleted, 290 record files kept for the FINDINGS evidence trail). `merged5`
   and `nonhull` are KEPT — they hold the original export locations of the
   hull and the two fused components (hard rule 7). F: at 123 GB.
6. **The 6 m overlap band is NOT settled** — only the probe's control arm ran.
   The donor-pool cap is applied and tested; the distance ceiling
   (`batch_overlap_max_distance_m`) defaults to 0 = off pending that answer.
7. **~80 lines of verified-dead code** in `modules/component_manifest.py`
   (`scan_pose_sidecars`, `members_from_sidecars`, `_resolve_image_basename`,
   `_POSE_TAG`) — zero callers, left for your call.
8. **`ruff` is not installed here**, so the Python style check never ran.

### Cross-session incident (2026-07-28)

An exploration session ran its overlap probe FROM this checkout on RS1 while
believing it was isolated on RS2: `RS_INSTANCE` was never read as an input
(fixed — env var now resolves after constructor arg, before settings), and it
overwrote rs_settings.json's `merge` section (restored). Its handoff, findings
and 27-finding audit live at `F:/_copylogs/*2026-07-28*` — reviewed; the
verified items are integrated (see FINDINGS 2026-07-28), the unsettled ones
(6 m overlap band, block-invariant calibration) are explicitly NOT adopted.

### THE H2024 DELIVERABLE (superseded merged5 form)

8,475 cameras total, georeferenced, component names UNIQUE so per-component
model generation can target them. **No models generated** — that gate is still
yours. Every input component passes the 0.90–1.10 metric-scale band.

**The metric-scale crisis is closed.** `zone_3_c0` went 0.236 → 0.965 on the
fresh re-align; the other two baseline failures cleared too. Cause NOT
established — the re-align changed several things at once, so do not attribute
it to any single change without a controlled cell.

**Regression vs the 2026-07-26 baseline** (this was the owner's check): total
8,709 → 8,781 cameras, zone_1 8→6 components, zone_4 5→4, zone_3 +25. Two
small losses, zone_2 −8 (0.57%) and zone_5 −3 (0.13%), both inside the ±1–2
marginal-camera variation a free re-align is already recorded as producing.
The one structural change worth a look: **zone_5 split 1 → 2 components.**

### DECISION IN FORCE (owner, 2026-07-28)

**Bounded loss at 0.25% of input cameras.** A fusion may drop up to that many
cameras and still be accepted. Default remains 0 (exact only) — the 0.25% is
passed explicitly by the driver, warned at startup, and recorded per attempt
plus in EVALUATION_READY. Without it the hull was invisible: it fused 4,860 of
4,865 cameras on every rung and was rejected three times because 4,860 is not
an exact subset sum.

### What was broken, and what fixed it

1. **The peel harvest was blind** — I laid the v2 workspace out with per-zone
   junctions. RealityScan writes no XMP sidecars when a scene's images resolve
   through a reparse point, AND `Get-ChildItem -Recurse` skips reparse-point
   children. Two full merge runs (5h12m) measured nothing. Fixed by replacing
   the junctions with real directories of HARDLINKS (sidecars/flight logs are
   COPIES so a v2 write cannot corrupt the baseline's). `assert_harvestable()`
   now refuses to start if anyone re-junctions that tree — 4 tests, real
   junctions.
2. **Bounded loss** — see above. 5 tests, including the real hull numbers as a
   known-bad/known-good pair.
3. **Duplicate component identity** — `peel_index` restarts each attempt, so two
   accepted fusions in one cluster both claimed `<tag>_m_c0`; `find_borders`
   raised and killed a run after two good fusions. Exports are now
   `<tag>_a<attempt>_c<K>`. 2 tests.
4. **Model targeting** — same collision one layer down: two attempt directories
   exporting the same stem put two identically-named components in the
   assembly, and `GenerateModel.bat` selects by name, so a model would build on
   the wrong component silently. Same fix; verified in merged5.
5. **`MergeZoneComponents.bat` refused to assemble a single component** — the
   `LSS 2` guard applied to every mode. Assemble now needs ≥1, everything else
   ≥2. Verified three ways via `cmd /c`; file re-checked pure CRLF.

### Uncommitted

`FINDINGS.md`, `merge_zones.py`, `MergeZoneComponents.bat`,
`testing/test_merge_scope.py`, plus new `testing/run_h2024_v2.py` and
`testing/test_harvest_guard.py`. 131 tests pass. Nothing committed or pushed.

### LOOSE ENDS, RANKED

1. **Your GUI evaluation of the two components**, then models per component if
   they look right. `--auto_model true` is wired and scale-gated.
2. **~300 GB of superseded merge trees** (`merged/`, `merged2/`, `merged3/`,
   `merged4/`) on F:, which is down to 162 GB. Bulk deletes need your
   approval, so they are untouched. merged5 is the only one to keep.
3. **Dead code, verified zero callers**: `scan_pose_sidecars`,
   `members_from_sidecars`, `_resolve_image_basename`, `_POSE_TAG` in
   `modules/component_manifest.py` (~80 lines). Left in place for your call.
4. **`ruff` is not installed here** — the Python style check in CONTRIBUTING.md could
   not be run this session.
5. **OPEN, not explained**: attempts that re-import a previously fused
   component sometimes harvest nothing (merged3 cluster_1 attempts 2–4). Did
   not recur in merged5. Do not build on it without a probe.
6. **The 638-row flight-log gap**: cluster_0's scene had 4,865 cameras but its
   union flight log only 4,227 rows, because the batcher COPIES overlap images
   into two zones — same basename, two physical files, one trajectory row.
   This is the duplicate-path identity problem already on record; the queued
   batcher change (common image pool via imagelists or hardlinks) is the fix
   and was never applied to H2024.
7. **`ifKGrp=2` / `ifKmode=0x0` still unpinned** — see the 2026-07-27 section.
   Constant across baseline and v2, so it cannot have confounded the
   comparison, but nobody knows what those values select. The GUI
   save-and-diff is still the only way to settle it.
8. **M7 (DVL fused as an absolute fix)** — owner decision, unchanged.

### Exact next commands

```bash
py -3.13 -m pytest testing -q
```

```bash
py -3.13 archive/campaign_drivers/run_h2024_v2.py --skip_merge
```
*(path updated 2026-08-07: campaign drivers moved to
`archive/campaign_drivers/` in the consolidation; historical narrative
above left as written)*

To re-run the merge only (aligns are skipped when components exist), edit the
`merged5` output name in `run_merge` first so nothing is overwritten.

## 2026-07-27 SESSION END — nothing running, read this first

**Nothing is running.** No RealityScan, no Python drivers, no workflows. All
RealityScan instances stopped, stale lock files cleared, `rs_settings.json`
restored to `instance_name: RS1`. Repo clean, 115 tests pass, pushed to origin.

### Deliverables as they stand

| Dataset | State |
|---|---|
| **H2023** | **COMPLETE.** 3 components, all modelled and saved |
| **H2024** | Aligned, held at your inspection gate. Merge attempted and killed |

**H2023 project:** `F:/na156_h2023_fresh/merged_pd6/assembly/H2023_PD6_Assembly.rsproj`
(62.6 GB of project data; also reachable at the `D:` path through the junction).
Dated copy: `F:/na156_h2023_fresh/RC_projects/NA156_H2023_PD6_merged_20260726.rsproj`.

| Component | Cameras | Input scale | Models |
|---|---|---|---|
| hull `pd6_zone_1_c0` | 3,738 | 0.982 | `<comp>_HighPoly_Raw`, `_HighPoly_Textured`, `_Simplified_Textured` |
| bow `pd6_zone_1_c1` | 656 | 1.075 (wide IQR) | same three |
| torpedo `zone_3_c0` | 102 | 0.990 | same three |

**H2024:** `F:/na156_h2024/aligned_components/<zone>/` — 16 components from 5
zones (zone_1 **8**, zone_2 1, zone_3 1, zone_4 **5**, zone_5 1), 8,709 cameras.
Per-zone projects openable individually. No models, per instruction.

### CRITICAL PATH NOTE — `D:/na156_h2023_fresh` IS A JUNCTION

The workspace physically lives at `F:/na156_h2023_fresh`. The junction exists
because the saved `.rsproj` stores ABSOLUTE image paths and hard rule 7 says a
relocated `.rsalign` hangs the instance forever. If it is ever deleted, restore
it or every path in this repo breaks:

```bash
powershell -NoProfile -Command "New-Item -ItemType Junction -Path 'D:\na156_h2023_fresh' -Target 'F:\na156_h2023_fresh'"
```

Free space: D: ~197 GB, E: ~6.9 TB (RealityScan cache), F: ~774 GB.

### THE ONE UNRESOLVED DELIVERABLE PROBLEM

**H2024 `zone_3_c0`: 1,192 cameras at metric scale 0.236** — a quarter of true
size, same failure mode as the old H2023 hull (0.175). Measured facts:

- It is a PURE similarity error. Principal axes scale by 0.229 / 0.248 / 0.238
  and the cloud shape is preserved to a few percent — a faithful 1:4.24 model.
- Intrinsics are NOT the cause. zone_3 solved cinema 16.408 / port 15.481, within
  0.2% of the sound zone_5 (16.448 / 15.506).
- Registration looked healthy (93%), `Success: True`. Only the oracle caught it.

**The orientation-prior A/B did NOT explain it.** Position-only re-alignment of
all five zones: zone_1 0.989 (5 comps vs 8), zone_2 1.014, zone_4 0.904 (3 vs 5),
but **zone_3 and zone_5 registered NOTHING AT ALL** — zero components, empty
harvest, "Identity capture finished after 0 component(s)" after 12.7 and 32.4
minutes. So orientation priors are LOAD-BEARING for registration here, not
harmful; removing them destroyed two zones including a perfectly sound one. That
vindicates the owner's "don't throw away validated data" call and leaves zone_3
unexplained. Results: `F:/na156_h2024/ab_position_only/ab_results.json`.

**Next suspect by elimination: the nav.** Review finding M7 — DVL dead-reckoning
is fused as an ABSOLUTE fix at sigma=3 m, 23x tighter than USBL, giving it 96%
posterior weight, in a regime never validated because the depth gate previously
admitted zero DVL fixes. Those positions become the camera priors. **This needs
an owner decision before anything is changed: fixing it alters filter output, so
every existing datatable becomes a different regime.**

### THREE CODE REVIEWS LANDED — reports saved outside the repo

- `F:/_copylogs/review_synthesis.md` — 58 confirmed findings across bugs, QA,
  security and ergonomics, plus a **9-mechanism configuration inventory** (31 CLI
  flags, 15 env vars, 3 key conventions in rs_settings.json) and a concrete
  consolidation design.
- `F:/_copylogs/review_critique.md` — completeness critique of the above.
- `F:/_copylogs/defensive_design.md` — 23 defensive-coding defects ranked by how
  SILENTLY they corrupt a result, plus a validation-layer design.
- `F:/_copylogs/merge_logic_review.md` — 35 confirmed findings on the merge
  acceptance path (see FINDINGS 2026-07-27).

### APPLIED AND COMMITTED THIS SESSION

Tests went 44 -> 115. In dependency order:

1. **`main.py --help` crashed** on a literal `%` in a parameter description
   (argparse %-expansion). Escaped at the argparse layer.
2. **Unattended runs died between modules** on `input("Press enter...")`.
   EOF now means continue.
3. **`main.py` exited 0 when a module REFUSED to run** — bare `return` where the
   module-failure branch used `sys.exit(1)`. Verified exit 1 on the real case.
4. **Unset required params raised `TypeError` from `os.path.isdir`** — guarded
   once in `RSModule.validate_parameters`, covering all six gated params.
5. **`GenerateModel.bat` used FIXED model names** across per-component runs, so
   step [8/8] could reproject one component's texture onto another's mesh
   silently. All 19 references namespaced by component.
6. **Batcher reused zone folders built from different inputs** — 12,679 images on
   disk against 9,834 reported, a blend of two zonings, about to be aligned. Now
   fingerprinted (`batch_inputs.json`) including the IMAGE SOURCE, and failing
   closed on a missing/corrupt/in-progress marker.
7. **`plt.show()` blocked unattended runs** — gated on `stdin.isatty()`.
8. **Resource trace added** to every RealityScan workflow: CPU, RAM, commit
   charge, project disk AND cache disk, every 30 s, flushed per sample.
9. **Scale oracle promoted to a real gate** — moved to `modules/scale_oracle.py`
   (shim left at the old path), measured per component BEFORE any GPU work,
   recorded in the report and EVALUATION_READY, and blocking `--auto_model` for
   anything failing or unmeasurable.
10. **Rig geometry unified** — one `MOUNTS` table keyed by FILENAME FAMILY via
    `camera_registry.family()`, imported by both the module and `geoall.py`.
    Fixed: cruise-digit hardcoding (next cruise got a zero lever arm at 10 deg
    claimed confidence), `geoall` having no WCA table at all while docs call it
    canonical, and its 3 deg orientation accuracy vs the module's 15.
11. **ROVDataConcat failure propagation** — a FAILED module can no longer exit 0.
    Verified against the real `kalman_offset` failure.
12. **Neighbour-scoped merge attempts** — `--merge_scope neighbour` (default),
    with `cluster` retained for comparison.

### LOOSE ENDS, RANKED

1. ~~Two defects in this session's own work~~ **FIXED before session end**
   (commit below). The neighbour-scoping now memoises attempted subsets, so a
   symmetric pair costs three attempts rather than six, and a fusion reopens only
   the targets that border the NEW component instead of clearing everything. The
   scale gate now receives transitive `inputs` on `final_components` - transitive
   because a second-round fusion's attribution names first-round SYNTHETIC keys,
   and the gate is keyed by original inputs. 5 regression tests; 120 total.
2. **The staged `.bat` work** — could not be applied while a merge was executing
   (cmd reads batch files by byte offset). Two changes, one edit:
   - **orphan rung**: replace `sfmImagesOverlap:High` with orphan inclusion.
     `MergeZoneComponents.bat` has NO `-addFolder`, so the merge scene
     structurally cannot contain an orphan today. Orphans need FULL image
     features and an `-align` rung (`-mergeComponents` never adds images).
   - **pin the feature-source mode** (`setFeatureSource 0|1|2`) for components —
     currently never set, so it inherits an unknown default.
   Re-verify CRLF and re-run the marker-hygiene check after any `.bat` edit.
3. **Never-shrink is dead code** — delete it, or move a signed tolerance into
   `attribute_result`. Note a bounded-loss flag is INERT without that, because a
   lossy fusion cannot be attributed at all.
4. **Settle the 2 missing cameras from artifacts already on disk** — read
   RealityScan's own count from the attempt's `rslog.txt`, or re-import
   `cluster_*_m_c0.rsalign` from its ORIGINAL location and census it. 3,740 means
   accounting artifact, 3,738 means real loss.
5. **Pin the flight-log Euler order and Camera mount.** `ifKGrp=2` and
   `ifKmode=0x0` are the only plausible carriers and neither string exists in any
   installed file. **Needs the owner's GUI save-and-diff**: open the
   trajectory-import dialog on the 13-column format, save params at defaults, then
   once more after changing ONLY *Euler angles order (YPR)*, then once more after
   changing ONLY *Camera mount*. Three XMLs plus the chosen option names.
6. **Orphans are never captured in the merge path.** `orphan_images()` exists and
   only `grow_zone.py` calls it. For H2023, 104 images are unaccounted and
   unnamed. Cheap first step: report them in EVALUATION_READY.
7. **M7 (DVL as absolute fix)** — owner decision, see above.
8. **Configuration consolidation** — the largest remaining piece and the one the
   "keep variables in one spot" ask actually points at. Design is in
   `review_synthesis.md` section 2.
9. **Finish the Kalman heading review.** Established: no declination is applied
   anywhere, `kalman_yaw_deg` comes from an Octans gyrocompass, so it is TRUE
   north and `decl = 0` is correct — the repo's `HEADING_MAG` name is a misnomer.
   Still to do: confirm the Octans true-vs-magnetic claim from a primary source,
   and review `filter_heading`'s circular wrap handling.
10. **The batcher's ~3 h zone computation is real.** I wrongly retracted this
    mid-session; a third run with plots gated off still spent 2 h 53 min between
    the two figure saves. The 28.9 min run is an unexplained outlier. Worth
    hunting before the 19k-image datasets.
11. **zone_1's Port intrinsics solved wrong** — 11.929 mm with k1 +0.0055,
    versus 15.48-15.52 and k1 ~ -0.385 everywhere else. Classic focal-vs-radial
    degeneracy on a long straight run (owner's own observation). Testable: pin
    Port's focal or supply measured coefficients under Division on that one zone
    and see whether the 8-way fragmentation collapses.

### DECISIONS IN FORCE

- **CLAHE stays upstream** of batch/align until Q-05 settles. Consequence:
  imagery is both aligned AND textured from CLAHE'd files. Image Layers
  (`.geometry`/`.texture`) agreed as the eventual mechanism, not adopted.
- **Orientation priors ON at alignment**, conservative 15 deg accuracy. The A/B
  now supports this decision on registration grounds.
- **Lever arms**: Port 1.0 m forward / 1.0 m DOWN, Cinema 1.0 / 0.0. Validated on
  two metrically-sound solves (C above P by +1.12 and +1.03 m). **Do not flatten
  them** on the strength of the 0.22 m / 0.00 m figures in FINDINGS — those came
  from the 0.175-scale hull and are scale-corrupted; they were retracted once and
  re-applied by mistake before an audit caught it.
- **No models for H2024** pending visual inspection.

### METHOD NOTES WORTH CARRYING FORWARD

Several of this session's wrong turns share one shape, and the log records each
with what refuted it:

- The hull model failed three times. I blamed concurrent load, then intrinsic
  memory exhaustion. It was **ERROR_DISK_FULL** — and specifically RealityScan's
  CACHE disk, which is placed by drive of the path given and which my own
  junction kept on D: after the project moved to F:. Fixed by `RS_CACHE_DIR`.
- I built the resource trace around the memory hypothesis, so it faithfully
  recorded RAM falling to 3.1 GB and stayed silent about the disk that killed the
  run. Then I added a disk column pointed at the PROJECT drive, which read
  773.9 GB free while the CACHE drive hit zero. **Instrument the resource you
  suspect AND the ones you do not — and the right instance of it.**
- Three rounds of escape corruption in HANDOFF.md, from writing Windows paths
  through Python string literals in shell heredocs (`E:\rscache` -> CR,
  `F:\na156...` -> a real newline). Use forward slashes in docs; never author
  Windows paths inside a heredoc string literal.
- Claims must be checked against the artifact, not inferred from two ends of a
  call chain (the 90-deg Port pitch claim), and a faster run is not a control
  unless it did equivalent work (the batcher retraction).

## 2026-07-25 (evening) RESTART POINT — read this first

**PD-6 COMPLETED and answered the metric-scale question: NO, the hull
scale error does not survive a correct configuration.** Nothing is
running; no RealityScan or Python processes are live.

The delivered assembly at `D:\na156_h2023_fresh\merged\assembly\` is
still **METRICALLY INVALID** (hull at 0.175/0.221) and must not be
modelled or shipped. Its replacement inputs now exist.

### The corrected assembly — BUILT, awaiting owner evaluation

`D:\na156_h2023_fresh\merged_pd6\assembly\H2023_PD6_Assembly.rsproj`
— 3 components, **4,496 / 4,600 unique images (97.7%)**, built
2026-07-25 22:00 in ~1.5 min of solve time (zero merge attempts).
Gate: `D:\na156_h2023_fresh\merged_pd6\EVALUATION_READY.txt`.
Daily save copy: `RC_projects\NA156_H2023_PD6_merged_20260725.rsproj`.

**The instance quit at the end of the workflow — the project is saved,
NOT left open on the desktop.** Reopen it to evaluate.

Please glance at, in the GUI: (a) each of the three components is a
coherent feature (hull / bow / west pocket); (b) georeferencing took
(U7 is still GUI-only); (c) the hull, now ONE native 3,738-camera
component, has no seam where the old c0/c1 split used to be.

The single ERROR line in `driver.log` (`result code 2181038335` =
0x820000FF) is the documented benign err:18002 — verified by matching
all 102 "not in scene" images against every manifest: zero overlap,
they are the unregistered remainder. Not a defect.

Superseded by this: `D:\na156_h2023_fresh\merged\assembly\` (the
metrically invalid one). Do not model or ship it.

### Metrically sound inputs (the assembly's sources)

Scale oracle over every fresh-workspace component (all measured
2026-07-25 evening):

| Component | Cameras | Scale | Source |
|---|---|---|---|
| `pd6_zone_1_c0` (hull) | 3,738 | **0.982** | `D:\na156_h2023_fresh\pd_runs\pd6_zone_1_clean\components` |
| `pd6_zone_1_c1` (bow) | 656 | 1.075 | same |
| `zone_3_c0` (west pocket) | 102 | 0.990 | `D:\na156_h2023_fresh\aligned_components\zone_3` |
| *old* `zone_1_c0/c1` | 3,026 / 714 | *0.175 / 0.221* | superseded — do not use |

Total 4,496 cameras (97.8% of 4,598 unique). zone_2's only component
(101 cams, scale 0.998) is a proven subset of `zone_3_c0` and was
twin-dropped in the fresh run — exclude it.

**The merge ladder has nothing to do.** A dry run of
`merge_zones.partition_clusters` over these three puts them in three
disjoint singleton clusters, zero fusable pairs — the hull that the
fresh run spent ~75 min trying to fuse now solves natively. The
remaining work is the ASSEMBLY stage only: import all three, union
flight log + CRS + `-update`, save, census, evaluation gate.

The command that built the assembly, kept for re-runs (`--components_root`
is the workspace root so the complist's three paths all resolve, and
components stay at their original export locations per hard rule 7):

```bash
py -3.13 merge_zones.py --components_root D:/na156_h2023_fresh --complist D:/na156_h2023_fresh/merged_pd6/inputs.complist --images_root D:/na156_h2023_fresh/batched_images_by_zone --output D:/na156_h2023_fresh/merged_pd6 --name H2023_PD6_Assembly --min_size 50 --target 0.95 --project_label NA156_H2023_PD6 --visible true --auto_model false --ladder merge_first
```

### Fixed this session

- `RealityScanAlignment.capture_component_identities` made public and
  called from `testing/relaunch_pd6.py`: AlignZone.bat writes the
  identity harvest but NOT the manifests, so PD-6's exports had none
  and the feature-aware merge would have refused them. Manifests
  rebuilt for the existing exports (3,738 / 656, census matches).
  See FINDINGS 2026-07-25.

### Reading order for a fresh session

1. `FINDINGS.md`, newest entries — the metric-scale crisis (hull at
   0.175/0.220), the sidecar-stripping defect, over-tight priors, and
   the rig-geometry validation.
2. `testing/PRIORS_DISTORTION_TEST_PLAN.md` — PD cell matrix + bow 2×2.
3. `testing/scale_oracle.py` — the quality oracle; run it on any
   component: `py -3.13 testing/scale_oracle.py <components_dir> <log>`.

### Validated config state

- Division canonical in `AlignmentParams.xml`.
- Position accuracies **10/10/1** (tight fragments — bow 2×2).
- Orientation priors at 15° YPR accuracy; the 13-column flight-log
  format is installed in Program Files (re-check after any RS update).
- `camera_registry`: C and P both 16 mm 35-eq, Approximate throughout.

### Decision in force (owner, 2026-07-26)

**CLAHE stays where it is — upstream of batch/align — until Q-05 is
settled.** No preprocessing changes land while the evidence is split
(LilyJean/COLMAP: CLAHE cut registration ~30%; H2023 zone_9: baseline
aligned to nothing). Consequence to keep in mind: aligned AND textured
imagery is currently the CLAHE'd imagery. Owner agrees RealityScan
**Image Layers** (`.geometry`/`.texture`) is the right eventual
mechanism — align on originals, texture from enhanced. REVISIT TRIGGER:
Q-05 resolves, or an H2024 align shows CLAHE hurting registration on
this rig.

### Open, in priority order

1. **Owner evaluation gate on the new assembly** (built 2026-07-25
   evening, see below), then models per surviving feature component
   (hull / bow / west pocket each get their own).
2. **Close the deliverable-scale blindness**: assemble mode exports no
   XMPs, so `scale_oracle` sees the assembly's INPUTS and not the
   assembled project, while `-update` (a similarity fit) runs after.
   Fix = port the successive-difference harvest to a dated COPY of the
   assembly project — workflow-evaluation item 3, which also yields
   per-component membership. Until then the deliverable's scale is
   inferred from its inputs, not measured.
3. Intermediate accuracy ladder (3/3/0.5, 5/5/1) — loose is proven, not
   proven optimal. Optional now that scale is sound; each cell is a
   ~70 min zone_1 re-align.
4. Optional PD-6 attribution isolation cell (Brown3 + explicit-loose on
   zone_1, ~70 min) — separates Division from the newly-imported
   accuracy columns. Not needed to ship; the corrected config is
   adopted either way.
5. `D:/na156_h2023_v2` is staged through batching; aligns deliberately
   never run.
6. Owner decisions open: whether to supply measured distortion
   coefficients (must be measured under Division). The bounded-loss
   fusion flag is now MOOT for this dive — the hull no longer needs
   fusing — but remains a real design question for future dives.

## 2026-07-25 MORNING STATE — deliverable ready (read this first)

**The fresh end-to-end run COMPLETED overnight.** Full record:
`docs/FRESH_RUN_2026-07-24.md`. Headlines:

- **`D:\na156_h2023_fresh\merged\assembly\H2023_Fresh_Merged.rsproj`
  is OPEN in a RealityScan GUI window on the desktop** (plain app
  session — RS1 stays free). 4 georeferenced components: hull 3,026 +
  hull strip 714 + bow 665 + west pocket 102 = **4,507/4,598 unique
  images (98.0%)** — the best H2023 result to date.
- Evaluation gate: `D:\na156_h2023_fresh\merged\EVALUATION_READY.txt`.
  ONE DECISION WAITING: the hull pair fuses at a reproducible cost of
  2 cameras (3,740 → 3,738 on all three rungs); the never-shrink gate
  auto-rejected it, so hull is currently two overlapping components.
  Options: keep as-is / fuse interactively in the GUI / add a
  bounded-loss acceptance flag to merge_zones.py.
- Please ALSO glance at: georeferencing of the open project (U7 is
  still GUI-only) and the hull seam between c0/c1.
- Optional next automation: cross-zone orphan pickup (91 orphans) on a
  COPY of the merged project; per-component models via
  `--auto_model` / GenerateModel from the gate.
- Everything is committed locally; NOT pushed (say the word).

## 2026-07-24 (evening) FULL FRESH RUN IN FLIGHT — owner deliverable

**Owner directives (2026-07-24 afternoon):** iterate until the workflow
is fully tested/reworked/QA'd AND a full fresh run (raw images + nav →
final project) completes; run the last zone-merge steps GUI-VISIBLE;
deliverable = an OPEN, completely aligned project on the desktop by
morning. Screenshots may verify GUI-only questions.

**State when this section was written:**
- D7 probe DONE → content-fusion rule established (FINDINGS "D7
  RESOLVED"); hook liveness PASSED; merge driver reworked feature-aware
  and unit-tested (44 tests); MergeZoneComponents.bat gained
  assemble mode + count-based peel harvest with tolerant terminal.
- Fresh workspace D:/na156_h2023_fresh: georef 4,598/4,598 → CLAHE →
  3 zones batched (zone_1 4,540 / zone_2 852 / zone_3 124, calibration
  sidecars + filtered logs).
- Production zone aligns RUNNING (sequential, RS1, headless,
  'Batch Directory,RealityScan Alignment' chain, project label
  NA156_H2023_FRESH). Budget declaration: 2.5–5.5 h total for the three
  zones; peak RAM well under the box; abort = stall >45 min / exit
  code 3 / rollback storm.
- NEXT after aligns: (1) re-verify the fixed peel E2E on the smoke pair
  (RS1 free between stages); (2) cross-zone merge via the NEW
  merge_zones.py with --visible true (owner wants to watch); (3) leave
  the assembly .rsproj OPEN in a visible RealityScan instance on the
  desktop; screenshot-verify georeferencing/seams (U7 proxy).
- Growth stage (grow_zone.py) is DELIBERATELY SKIPPED for the fresh
  run deliverable: zone_1/zone_2 production growth showed re-solve
  passes reject or shrink (growth ≈ cheap insurance); the morning
  deliverable is the aligned+merged project. Run growth later if the
  evaluation gate shows recoverable orphans.

## 2026-07-24 (later) ONBOARDING SESSION — recommendations produced

The "onboard, then produce implementation recommendations" task below is
DONE: **`docs/MERGE_REWORK_RECOMMENDATIONS.md`** is the answer to the
workflow-evaluation queue (Q1–Q10), with a recommended order of work.
Read it after this section. What this session settled:

- **The feature geography is in the manifests, and it makes the merge
  target unreachable**: three spatially disjoint clusters — hull 3,720
  images, bow 686, west pocket 102, hull ∩ bow = 0 shared basenames.
  Maximal-component ceiling 80.9% vs `--target` 0.83/0.85. Confirms the
  owner's bow/hull statement from data and quantifies hazard #2.
  Recommended fix is cluster-partitioned merge scenes (one per
  border-connected cluster) — bow and west pocket then get ZERO merge
  attempts instead of ~1.7 h of guaranteed-useless ladder.
- **`D:\na156_h2023\merged` is superseded, not a baseline** (5 ordinal
  exports, empty twin_plan, predates manifests). Stop citing its 83.9%.
- **Zone_1's saved scene escaped the GrowZone disabled-images bug** —
  every component pass was rolled back; `zone_1.rsproj` mtime is the
  `merge` pass's save (all-enabled state). The code bug still stands.
  Confirm in the GUI; the argument is timestamp inference.
- **`-mergeComponents` consolidated zone_1 from 9 components to 4** —
  direct support for queue item 7.
- **MUST-FIX applied**: MergeZoneComponents.bat complist validations now
  route to a top-level `:argfail`. Before/after measured with `cmd //c`:
  a missing complist or missing component returned **0** and would have
  been reported then IGNORED by the driver; now returns 1.
- **Two review items CLOSED as non-issues by measurement**: the shared
  `:run` error-detection channel is LIVE (probe with a non-empty errors
  marker aborts, empty continues), and `startRealityScan.bat`'s nested
  boot-timeout `exit /b 1` propagates correctly through `call`. The
  cmd trap is narrower than recorded — see the refined FINDINGS entry.

Self-tests run: 31 tests pass; all .bat/.vbs confirmed CRLF;
rs_settings.json paths all resolve after the repo move. **Still owed at
the next live run: hook-chain liveness (results_<inst>.log must grow).**

Next concrete step: the smoke-fixture D7 + content-fusion probe (Q1+Q9),
before any production merge_v2.

## NEW-SESSION ONBOARDING (prepared 2026-07-24, session end)

The repo now lives at `C:\Users\jonat\OneDrive\Desktop\CoyoteThings\
RealityScan_CLI` (relocated out of DataProcessing\, owner-approved;
an empty locked leftover folder may linger at the old path — ignore).
Origin is synced through this session's final commit.

Read order: CONTRIBUTING.md -> FINDINGS.md -> this section + the merge
section below -> testing/MERGE_STRATEGY_REPORT.md -> docs/
merge-growth-strategy-2026-07.md -> testing/ALIGN_MERGE_HARDENING_
PLAN.md + testing/MERGE_TEST_PLAN.md. COLMAP material: docs/
COLMAP_CROSSOVER.md only (different workflow — do not mix).

Session-start self-tests (standing): (1) hook-chain liveness —
results_<inst>.log must grow during the first run (CRLF normalization
touched ErrorWriterLaunch.vbs/ErrorWriter.bat on 07-24); (2) confirm
rs_settings.json paths still resolve after the repo move.

**GOVERNING INTENT (owner, 2026-07-24 — reshapes the component
workflow):** H2023 has two discrete physical features (bow + main
hull) surveyed in one dive; zones are density-batched and blind to
feature boundaries. Therefore: a multi-component final state is a
CORRECT outcome; "as big as it can get" is per FEATURE; deletion is
only ever containment-based (no unique images), never size-based; a
maximal-fraction success target misreads disjoint features as merge
failure. End state = ONE project holding every feature component at
its own maximum, georeferenced, owner-evaluated before models (with
an opt-in auto-proceed). The workflow-evaluation queue below is
updated to this intent — the next session should onboard, then
produce implementation recommendations against that queue.

## 2026-07-24 TWO-MACHINE MERGE — read this first in a fresh session

Read order: CONTRIBUTING.md -> FINDINGS.md (consolidated fact base, both
research lines) -> this section -> testing/MERGE_STRATEGY_REPORT.md
(NA167 empirical strategy comparison) -> docs/merge-growth-strategy-
2026-07.md (workflow spec) -> testing/ALIGN_MERGE_HARDENING_PLAN.md +
testing/MERGE_TEST_PLAN.md (open unknowns).

**What happened:** the two parallel research lines — this machine's
NA156/H2023 production + hardening work and the Honeybadger box's
NA167 merge-strategy matrix — were merged (git merge 400e5b1 from the
divergence at 6069d95). Findings logs consolidated into root
FINDINGS.md (testing/FINDINGS.md frozen as NA167 raw provenance).
COLMAP material isolated into docs/COLMAP_CROSSOVER.md. QA: 31 tests
pass, active code compiles, hook-chain scripts re-normalized to CRLF
(*.vbs now pinned in .gitattributes) — **re-verify hook liveness
(results_<inst>.log grows) at the next run on the processing box.**

**CURRENT PROPOSED PRODUCTION WORKFLOW (align → components → merge),
with the data behind each step:**

1. **Per-zone align via AlignZone.bat** — pinned AlignmentParams
   (never instance defaults), appIncSubdirs=true, per-camera XMP
   calibration groups, auto-CRS flight log, exportLatestComponents +
   identity-manifest harvest, no per-zone models. Data: zone regs
   90.1–96.7% across NA167/H2023; settings rationale in
   docs/settings-evaluation-2026-07.md §4; identity capture validated
   end-to-end (FINDINGS, in-session successive-difference).
   Zones run embarrassingly parallel across GPUs (NA167: 21–98
   min/zone, ≤~60 GB each). Joint whole-dive align is OFF the table:
   identical quality to chunked (94.5% vs 94.6%) but ~165 GB at 4k
   images, extrapolating ~700 GB at 19k [NA167 #19].
2. **Within-zone growth via GrowZone.bat under the never-shrink
   invariant** (checkpoint/rollback; accept iff no unique image lost
   and net cameras >= before). Data: align both grows and SHRINKS
   nondeterministically (zone_1: every re-solve pass rejected; zone_2:
   honest zero-gain convergence at 95.1%); rollback validated in anger.
   Expect fast convergence — growth is cheap insurance, not the
   registration engine.
3. **Cross-zone merge via -mergeComponents over SHARED CAMERAS** —
   the only mechanism proven headless [NA167 D6: "Finalizing 1
   component" from halves sharing 390 images; D1–D3: zero-overlap
   never fuses, silently, under any flag]. Budget ~1 h per merge;
   verify EVERY merge by pose-XMP camera census, never exit status.
   PREREQUISITE (batcher change queued): zones must reference a common
   image pool (imagelists/same paths) — per-zone COPIES have no camera
   identity. For existing duplicate-path datasets (H2023), the
   merge_zones.py union-flight-log + -update path apparently fused
   anyway — mechanism UNPROVEN, open cell D7; census + GUI seam
   inspection mandatory until D7 settles.
4. **Rescue failed zones by growing from an aligned neighbor**
   (B-style add→log→align) — the verified workaround for solver-bug
   zones [NA167 #17/#18/#27, MSS_STR001]; verify counts after every
   grow step (a grow can fragment [NA167 #29]).
5. **Georeference the merged scene explicitly** (union flight log +
   CRS + -update — a merged component is NOT georeferenced otherwise
   [H2023]), then models per SURVIVING FEATURE COMPONENT the owner
   approves at the evaluation gate — not "the merged component only";
   discrete features (e.g. H2023 bow vs hull) legitimately end as
   separate components and each gets its own model (owner recipe;
   texture after closeHoles).

**Consolidated priority queue (both machines):**

P0 — production continuity (H2023, processing box):
1. Zone_1 growth is DONE (see previous section) — proceed to cross-zone
   merge_v2 with census + owner GUI seam verification (D7 caveat above).
2. Hook-chain liveness self-test at next session start (CRLF
   normalization touched ErrorWriter.bat/ErrorWriterLaunch.vbs).
3. MUST-FIX review items before the merge/model run (next section):
   MergeZoneComponents.bat exit /b in parens; grow_zone→merge
   .complist handoff; GrowZone component-mode inpEnabled=false
   persistence (CHECK the zone_1 scene for disabled images).

P1 — research follow-ups queued by the reconciliation:
4. **D7** (testing/MERGE_TEST_PLAN.md): does union-flight-log +
   -update in the merge scene enable duplicate-path merging, and is it
   fusion or rigid co-location? Decides merge_zones.py's escalation
   ladder and the H2023 3,860-camera merge's trustworthiness.
5. **Batcher common-image-pool change** (imagelists or hardlinks
   instead of per-zone copies) so future dives merge by identity.
6. Copy the LilyJean/COLMAP fact base off Honeybadger
   (C:\Users\jonat\Desktop\CoyoteThings\itsmagicIswear\FINDINGS.md — PRESENT on this machine as of 2026-08-07); then the
   Q-05 CLAHE reconciliation matrix (docs/COLMAP_CROSSOVER.md).
7. Zone_1 +37 census delta attribution (merge effect vs
   census-mapping nuance) — open from the growth run.
8. Report MSS_STR001 to Epic with testing/results/z14_forensic_rslog.txt.
9. Hardening cells still open: U4–U14, U17 (U7 CLI-observable georef
   check matters most); selectImage regexp-vs-Help forum-mine; D6
   export re-run if the fused .rsalign artifact is ever needed.

P2 — hygiene: retire process_h2023.py; simplify presets are
placeholders; SHOULD-FIX/NITS backlog below; Agent Skill +
documentation guide task (FINDINGS.md is the fact base, docs/ the
rationale base).

**Workflow-evaluation queue (owner-requested audit 2026-07-24,
REVISED same day for the feature-aware intent — see GOVERNING INTENT
in the onboarding section; end goal: every FEATURE component at its
own maximum, all in ONE final georeferenced project, owner evaluation
gate before models, optional auto-proceed):**

Size-based hazards the bow/hull case exposes in current code (audit
result; none deletes data on disk, but three misshape the deliverable):
- MergeZoneComponents.bat merge mode exports the MAXIMAL component
  only -> a bow-sized feature component is absent from the output set.
- merge_zones.py judges success as maximal-fraction >= --target -> a
  correct bow+hull outcome (two components, both saturated) reads as
  FAILURE and drives pointless ladder escalation; the "no attempt
  reached target" exit is wrong for disjoint features.
- GenerateModel runs on one selected/maximal component -> the bow
  never gets a model.
Confirmed SAFE (containment-only, feature-preserving): grow_zone
cleanup_stale; component_analysis twin drop (kept-union coverage — a
feature component always has unique images); AlignZone
exportLatestComponents (exports ALL comps >= min_size; keep min_size
well below the smallest plausible feature).

1. D7 on smoke BEFORE production merge_v2 (which merge attempt is
   trustworthy).
2. Merge-driver rework (merge_zones.py + MergeZoneComponents.bat),
   feature-aware: deliverable = saved .rsproj containing ALL surviving
   components, every one exported + censused (not maximal-only);
   success/termination = convergence ("no fusable candidate pairs
   remain" via manifest border-gating from component_analysis, and no
   pass gained), NOT a maximal-fraction target — retire --target as
   the success gate, keep it only as an informational stat; add
   input-union shrink accounting (align-mode attempts can shrink and
   still "pass" today); terminal state "EVALUATION READY" with report
   (per-component members/counts/bboxes/twin decisions/orphans/georef
   check) then owner gate or --auto_model (EOF-safe). Ladder attempts
   that cannot help disjoint features must not run against them
   (border-gate the escalation, don't brute-force it).
3. Port AlignZone's successive-difference identity harvest to a dated
   COPY of the final merge project (merged-stage exports are ordinal =
   count-only today; the evaluation gate and feature accounting need
   per-component membership).
4. Final orphan-pickup growth pass in the merged project (add all
   images + union log + align under checkpoint/invariant) — merge
   never adds images; cross-zone context is what rescued zone_14's;
   for feature components this is exactly per-feature "as big as it
   gets".
5. Fix GrowZone re-enable-all-before-save; CHECK zone_1 scene for
   the disabled-images state (gates "keep final zone projects").
6. Manifest<->scene name correlation by image set (selectComponent
   no-ops on renamed-manifest names — becomes must-fix once
   merge-scene deletion is in the loop).
7. grow_zone: consider accepting zero-gain passes that REDUCE
   component count (consolidation serves merging; invariant otherwise
   unchanged — never-shrink stays the automated default).
8. GenerateModel: per-component model generation driven from the
   evaluation gate (owner selects which surviving components get
   models, or all >= min size on auto-proceed).
9. HYPOTHESIS to verify (then promote to FINDINGS): -align fuses via
   image CONTENT (duplicated overlap frames match visually without
   path identity), unlike -mergeComponents which needs path identity —
   would make attempt-2 align_rematch the mechanistically sound rung
   for duplicate-path zones and argue for inverting the attempt
   ladder. NA167 D3 is not a counterexample (zero content overlap).
10. FUTURE: optional feature tagging at the evaluation gate (owner
   labels components "bow"/"hull"/etc. in the report; manifests carry
   the label forward into model naming) — cheap, makes per-feature
   accounting explicit across sessions.

## 2026-07-24 (earlier) H2023 SESSION END STATE

**Zone_1 growth completed after this was written — final: 4,429/4,540
(97.6%), all re-solve passes rolled back (see FINDINGS). Details below
kept for workspace paths and commands.**

**Where H2023 processing stands (workspace D:\na156_h2023):**
- Zone aligns DONE with manifests + RC_projects daily saves:
  zone_1 = 4,392 registered / 9 components (nondeterministic
  fragmentation - see FINDINGS; first run gave 2 components, same
  registration); zone_2 = 928/976 (95.1%) / 3 components.
- Within-zone growth: zone_2 DONE (clean run, zero real gains - the 48
  orphans are genuinely unregistrable; 3 components remain by design,
  northern strip is visually disjoint). zone_1 growth was IN FLIGHT at
  session end (grow_zone.py, output D:\na156_h2023\growth\zone_1,
  report grow_report.json when done; scene checkpoints under
  growth\zone_1\checkpoints - "initial" restores the pre-growth scene
  if anything went wrong).
- NEXT STEPS in order: (1) check zone_1 grow_report.json; (2) cross-zone
  merge: py -3.13 merge_zones.py --components_root
  D:/na156_h2023/aligned_components --images_root
  D:/na156_h2023/batched_images_by_zone --output D:/na156_h2023/merged_v2
  --name H2023_Merged --min_size 50 --target 0.83 --project_label
  NA156_H2023  (twin resolution via manifests is automatic; union
  flight log + -update georeference the merged component - VERIFY
  georeferencing in the GUI, U7 automation still open); (3) model:
  GenerateModel.bat on the merged .rsproj (owner recipe baked in;
  simplify presets are placeholders - see plan self-audit).
- The old non-georeferenced merge outputs live at D:\na156_h2023\merged
  (reference only). Smoke fixtures at D:\na156_h2023\smoke_test.

**Known open items:**
- GrowZone export mode cannot rebuild identity manifests (in-session
  harvest only exists in AlignZone.bat) - post-growth manifests are
  approximate; rebuild identity by re-running AlignZone.bat OR accept
  approximate until the merge (merge twin-resolution treats
  approximate manifests conservatively).
- grow_zone report's components dict lists stale export paths
  (cosmetic).
- Determinism test queued: third zone_1 align to confirm fragmentation
  nondeterminism (FINDINGS) - run when GPU is free.
- Hardening cells open: U4-U14, U17 (see plan STATUS UPDATE);
  U7 (CLI-observable georeferencing check) matters most for merge
  automation.
- selectImage regexp/glob discrepancy vs Help - forum-mine follow-up.
- Clean-sweep code review findings (three review agents, 2026-07-24):
  triaged into the sections below / applied where safe - check git log.
- Agent Skill + documentation guide (task queued): FINDINGS.md is the
  fact base, docs/ the rationale base.

**Review backlog (2026-07-24 clean-sweep; applied items in FINDINGS):**
MUST-FIX BEFORE NEXT MERGE/MODEL RUN:
- MergeZoneComponents.bat complist-validation `exit /b 1` inside a
  multi-statement block returns 0 (hoist to a subroutine/goto flow).
- grow_zone <-> merge handoff: merge_zones cannot consume
  grow_report.json's scattered final exports - build a .complist from
  the report (or merge the PRE-growth aligned_components when growth
  gained nothing, which is the H2023 zone_2 case).
- GrowZone.bat component-mode saves the scene with most images
  DISABLED (inpEnabled=false persists) - re-enable all before save, and
  CHECK the zone_1 scene after its growth run for this state.
SHOULD-FIX:
- Manifest component names vs in-scene names never match (scene saved
  pre-rename): cleanup_stale selectComponent silently no-ops; key
  correlation by image set instead. AlignImageList/SequentialAlignGrow:
  no AlignmentParams application, no deselect before exports.
  startRealityScan timeout exit-code shape; PowerShell harvest line in
  AlignZone.bat unchecked; :try_delete_model wait shape;
  identity-loop 20-cap absorbs remainder into the last manifest.
NITS: stale AlignImagesFromFolder rationale pointers; pre-B10 comments
in camera_registry/component_manifest; ProbeSubsetAlign headers need a
SUPERSEDED note; MergeZoneComponents delayedexpansion flag; kv colon
replace-all; dead component_manifest helpers (scan_pose_sidecars +
members_from_sidecars now only used by realityscan_interface - verify
before deleting); merge_zones ascii complist crash path.

## 2026-07-23 NA156 H2023 session: settings evaluation + workflow consolidation

Full rationale: `docs/settings-evaluation-2026-07.md`. Summary:

- **Camera registry** (`modules/camera_registry.py`): four physical
  cameras (Zeuss rect 23mm / Port fisheye 14mm / Cinema rect 17mm /
  Starboard fisheye 14mm; owner-confirmed), per-camera calibration/lens
  groups, calibration-only XMP content, pose-sidecar sanitize+census.
  The WCA rendered JPGs are EXIF-identical — XMP groups are the ONLY way
  RealityScan can separate the cameras. Old batcher values (camlower as
  "12mm fisheye") were wrong and plausibly explain the earlier
  "priors hurt" A/B.
- **Workflow consolidation**: `AlignZone.bat` (per-zone canonical:
  always applies AlignmentParams.xml, appIncSubdirs=true, exports ALL
  components >= min size via -exportLatestComponents, XMP census, no
  models) + `merge_zones.py`/`MergeZoneComponents.bat` (iterative merge,
  escalating georef-merge → align+rematch → +High overlap) +
  `GenerateModel.bat` (models once, on the merged component).
  `AlignZonesSequentially.bat` retired to archive/legacy_scripts;
  `AlignImagesFromFolder.bat` deprecated (kept for run_zone9_tests.py).
- **Settings changes**: sfmDistortionModel Division→Brown3 (global
  fallback; real models per-camera via XMP), sfmImagesOverlap
  Low→Medium. sfmEnableCameraPrior=true IS the GUI "use camera priors
  for georeferencing"; sfmMergeGeoreferencedComponents is the
  component-level no-overlap merge flag — they compose.
- **New CLI facts**: B10 (ordinal XMP exports from imported-component
  scenes), B11 (-setFeatureSource/-selectImage regexp ARE CLI;
  -exportLatestComponents; -selectComponentWithLeastReprojectionError).
  This 2.2 build does NOT recurse -addFolder without appIncSubdirs=true
  ("Added 0 layer images" → err:18002 cascade).
- **Smoke-verified end to end** (NA156 H2023 subsets): mini_a 118/120
  registered, mini_b 62/120, georef -mergeComponents fused both into one
  180-camera component in 66 s (supports matrix cell D1). Orchestrator
  now stops on module failure; alignment module aggregates per-zone
  success; overwrite prompts removed from the unattended path.
- **NA156 H2023 state**: 4,598 Port+Cinema images at
  D:\na156_h2023\raw_images (Starboard excluded by owner instruction),
  georeferenced 100%, CLAHE'd, batched into zone_1 (4,540) + zone_2
  (976) — NOTE batched BEFORE the calibration-XMP work: re-run Batch
  Directory with --b_xmp_priors true (or write sidecars into the zone
  folders) before the production zone aligns.

## 2026-07-22 fix pass + NA167 end-to-end verification

A full-code review found and fixed (all verified by a 47-check synthetic
suite plus a live NA167_H2075 run — see `git log` for the commit):

- **Chaining was broken**: alignment read `batched_images` while the
  batcher wrote `batched_images_by_zone`, and every stage expected
  `flight_log.txt` while producers write `flight_log_<zone>_UTM.txt`.
  All discovery now goes through `modules/flight_logs.find_flight_log`.
- **Extractor timestamps were one interval early** (60 s at 1 fpm): the
  frame read and the frame timestamped were different frames. Any
  dataset extracted with the old `__extract_video_cv2` carries that
  offset — re-extract before trusting its georeferencing.
- **`FlightLogParams.xml` is now auto-generated per run** from the zone
  tag in the flight-log filename (`flight_log_53N_UTM.txt` →
  EPSG:32653). Never hand-edit the template's zone again.
- **XMP calibration priors never loaded**: they were written as
  `image.jpg.xmp`; RealityScan only reads `image.xmp`. Naming fixed,
  but generation is now **opt-in** (`batch_xmp_priors`, default off) —
  an NA167 zone_13 A/B measured the current prior content *reducing*
  registration (96.3% → 89.6% on Zeuss). Validate per-rig first.
- **Per-camera zone subfolders were aligned as separate scenes**,
  defeating mixed-camera co-registration. `-addFolder` recurses
  (verified live), so a zone tree is now one alignment scene.
- Plus: georeference image check is header-only (full `.verify()` was
  ~720 GB of reads on NA167), binary-search nav matching, batcher file
  indexing (O(N·M) → one walk), geoall prefers `*final_datatable.csv`,
  PNG support in both georeferencers, warn-once unknown-camera handling,
  PID-exact lock liveness, contiguous match-delta buckets, CRLF-safe
  prompts, tabs→4-space everywhere.

**NA167_H2075 verification** (D:\na167_h2075, WCA U*/C* stills + Zeuss):
29,620 images georeferenced in ~5 min (18,944 matched ≤2 s; the 10.4k
out-of-dive-window WCA files correctly rejected — the legacy
`flight_log.txt` had clamped those to garbage). 18 zones @ target 1000
built in 6.6 min. zone_13 (34 wca + 904 zeuss, one scene) aligned
93.4% registered in 11.5 min on GPU 0, flight log + auto-generated 53N
CRS imported clean, verified shutdown. Basename flight logs match
images in camera subfolders.

This repo was created on 2026-07-21 from `wild-technology/RC_Main`
(branch `agent/realityscan-repo-cleanup-2gjmu5`, full history preserved).
That branch also still exists on RC_Main; no pull request was opened
there. Treat this repo as the single source of truth going forward.

## What the overhaul did

Four commits on top of the old `main_v2`-era code:

1. **Archive COLMAP** — `colmap_processor.py` and the three
   `vocabtrainer_*` variants moved to `archive/colmap/` (see its README).
   No splatting scripts existed.
2. **Unify RealityScan CLI execution + rename** — everything renamed
   RealityCapture → RealityScan (module dir, `RS_CLI`, `RSModule`,
   `RealityScanAlignment`, instance `RS1`, `.rsproj` saves). New unified
   execution layer `modules/realityscan_interface/realityscan_cli.py`;
   batch workflows share one `:run` delegate/wait/error-check subroutine;
   legacy `RealityCapture*` `-set` keys replaced with the `app*` keys
   RealityScan 2.x actually uses. `rs_settings.json` prompt-default
   persistence added to `main.py` and all standalone scripts
   (`module_base/settings_store.py`).
3. **README + CONTRIBUTING.md** for the 2.2 pipeline.
4. **Adversarial-review fixes** — an independent review pass found and
   fixed, among others: component detection that reported every
   successful run as a failure; unquoted `appProcessExecCmd` paths that
   silently disabled all error detection when the checkout path contains
   spaces; markers read before instance shutdown (missed late errors);
   `%ERRORLEVEL%` parse-time expansion breaking every interactive CHOICE
   prompt; per-instance namespacing of marker files for multi-GPU.

Design rules live in `CONTRIBUTING.md` (hard rules) and `README.md`
(architecture + lessons learned). Read both before touching execution
code.

## Verification status

Full write-up of what changed and why:
[`docs/code-review-2026-07.md`](docs/code-review-2026-07.md).

**2026-07-21: first real-machine run completed on the Windows dual-5090
box** via `testing/run_zone9_tests.py` (phases 0–1, from both a normal
checkout path and one containing spaces). Checklist outcomes:

1. **Smoke test small** — DONE. 32-image smoke passes end to end
   (boot → addFolder → importFlightLog → align → select/rename →
   exportXMPForSelectedComponent → exportSelectedComponentDir → save →
   verified shutdown), 17/32 registered on a contiguous subset.
2. **Process trigger fires** — VERIFIED, including from a checkout path
   with spaces. Several real bugs were found and fixed on the way:
   - `RealityScanCLI` now invokes the .bat by absolute path *without*
     `cmd /c` (bare names break under `NoDefaultCurrentDirectoryInExePath`
     environments like Git Bash; a self-built `cmd /c "path with
     spaces.bat"` line gets its quotes stripped by cmd).
   - The `:run` line-count used bare `find`, which resolves to GNU find
     when launched from Git Bash (scans the whole disk); now fully
     qualified as `%SystemRoot%\System32\find.exe`.
   - **The results-log-growth completion check was removed entirely**:
     RealityScan 2.2 emits periodic internal heartbeat processes through
     the same `appProcessExecCmd` trigger, so "the log grew" does not
     mean "our command finished" — it raced ahead of a running `-align`.
     `:run` now does delegate → grace → double `-waitCompleted`.
   - `-mergeComponents` is a no-op with a single component and its async
     re-reconstruction can clear the selection; replaced with
     `-selectMaximalComponent`.
   - `-exportXMP` only covers "the last alignment" and silently skips
     components below `setMinComponentSize` (default 5); replaced with
     `-setMinComponentSize 1` + `-exportXMPForSelectedComponent`.
3. **`-align "%AlignmentParams%"`** — CONFIRMED NOT SUPPORTED. `-align`
   takes no parameters in 2.x (local Help `allcommands.htm` + online
   docs). `AlignZonesSequentially.bat` now parses the sfm*/lis* keys out
   of `AlignmentParams.xml` and applies them via delegated `-set`
   commands before a plain `-align`.
4. **Process result code 1** — benign in practice: routine successful
   operations (e.g. `-addFolder`) report result 1 through the trigger
   while real failures report distinct codes (0x820000FF warning-class,
   0x80070057 E_INVALIDARG). Whitelist of 0/1 kept.
5. **Shutdown timing** — verified on small scenes only; the 15-min bound
   on very large scenes is still untested.
6. **Multi-GPU parallel instances** — still untested. Single-instance GPU
   pinning via `rs_settings.json` `"gpu_devices"` exercised during the
   phase-2 test runs.
7. **Autosave keys** — no stale autosaves observed in any test run.

Other findings from the first runs:

- `FlightLogParams.xml` declared UTM zone 4N (EPSG:32604) from an earlier
  project; the NA173_H2103a flight logs are zone **57S** (EPSG:32757,
  southern hemisphere). Fixed. Check this per-cruise before importing.
- `-importFlightLog` reports a failed process (err:18002, 0x820000FF)
  when the log references images that are not in the scene — even though
  the trajectory itself imports fine. When aligning subsets, filter the
  flight log to the images actually present (the zone_9 runner does).
- `-exportRegistration` without a params XML blocks forever headless —
  avoid it until a params file saved from the GUI dialog exists.

## PENDING RECONCILIATION with LilyJean/COLMAP findings (filed 2026-07-23)

The LilyJean fact base (`C:\Users\jonat\Desktop\CoyoteThings\itsmagicIswear\FINDINGS.md`, 34 dated/
sourced entries) reached the OPPOSITE preprocessing verdict from this pipeline:
on 3,607 LilyJean stereo pairs, both adaptive enhancement and fixed backscatter
subtraction reduced COLMAP registration ~30% vs originals (F-20260721-02,
F-20260723-01) — while this repo's CLAHE 2.0/8×8 pre-alignment default is
validated on zone_9 where the baseline aligns to NOTHING (recorded there as
counter-evidence F-20260723-33). Both results are real; scope is unresolved.

When the colmap-studio research completes, run the reconciliation matrix (Q-05):
zone_9 {baseline, CLAHE} × COLMAP, and LilyJean {originals, CLAHE} × this
pipeline's RealityScan alignment, judged on REGISTRATION (not keypoints —
F-20260723-03). Outcome decides whether preprocess_images stays default-on,
becomes per-dataset, or moves to texture-only.

Also relevant from that fact base for this repo:
- RealityScan Image Layers (`.geometry`/`.texture`/`.mask`, F-20260723-23) are
  the official mechanism for "originals align, corrected images texture" — the
  reconciling architecture if CLAHE ends up texture-only.
- Staff caution against over-masking (F-20260723-31) and Ultra detector
  sensitivity manufacturing noise points (F-20260723-26) — relevant to
  AlignmentParams choices and any future masking step on turbid imagery
  (the repo has no masking step: `masking.py` was a misnamed timestamp
  renamer, since renamed `timestamp_rename.py` 2026-08-07).
- No stereo-rig support in RealityScan (staff-confirmed through Aug 2025,
  F-20260723-27): Voyis-rig scale must come from GCPs/distance constraints/
  locked XMP — consistent with this repo's per-rig XMP-priors caution (the
  NA167 zone_13 A/B where priors cost 6.7 points of registration is recorded
  as F-20260723-34).

## Known loose ends

- `geoall.py` (canonical) and `modules/georeference/georeference_images.py`
  still duplicate the georeferencing workflow — port improvements into
  the module when it next changes (CONTRIBUTING.md hard rule 6).
- The overwrite prompts in `realityscan_interface.py` use `input()` and
  can stall an unattended pipeline mid-run; consider a `--force`
  parameter if runs go fully unattended.
- `rs_settings.json` is per-machine and gitignored; nothing migrates old
  hardcoded paths — first run on a new machine prompts from the baked-in
  fallbacks.

## Session provenance

Overhaul performed by the automation session (session linked in the commit
trailers), including web-verified RealityScan 2.2 CLI semantics
(`-delegateTo` queueing, `-waitCompleted` pickup race, `-getStatus`
errorlevel contract, `appProcessAction` triggers, exit codes 0/1/3).
