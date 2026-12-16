# Diff review - 2026-10-07 (local work vs origin/main, nothing committed)

Scope: the ~128 uncommitted files of 2026-09-30 .. 2026-10-07 on top of
origin/main (main was fast-forwarded to origin/main f0306a9 on 2026-10-07 with
the three upstream doc commits merged into the local HANDOFF.md and
docs/AGENT_NATIVE_ROADMAP.md; no local change was lost). Four read-only review
passes, one per slice; the per-file summaries are in the session scratchpad
(diff_review_modules.md, diff_review_scripts.md, diff_review_drivers.md,
diff_review_docs.md). Full suite at review time: 3001 passed, 1 skipped;
preflight 0 BLOCK, 12 WARN.

## Verdict

No High-severity defect in any slice. Every safety gate holds (a preflight
BLOCK cannot be bypassed from WildScan; refusals propagate; pins fail closed;
state files are written atomically where they decide a resume). The work is
ready to be committed in logical groups; the items below are the cleanup to do
first or to carry as known.

## Fixed during the review (2026-10-07)

- `docs/rs-reference/README.md`: tag census recounted (1217 / 1764 / 172 /
  254 / 271 / 351 / 58) and restamped.
- `archive/legacy_scripts/README.md`: "byte-identical" now says identical to
  the gate-wired (uncommitted) Scripts copy, not to origin/main.
- `docs/UX_AUDIT_2026-10-06.md`: status banner (fixes built; open items).
- `.gitignore`: `RS_CLI/Errors/prev_*.txt` (a runtime marker that a blanket
  `git add` would have committed).
- `testing/test_preprocess_module.py`: a hand-run script named `test_*`;
  it now skips at module level under pytest when OpenCV is missing instead of
  failing the whole collection.
- `testing/test_wildscan.py`: a test pinning that R / S / X / Enter start
  nothing on a blocked-preflight screen (see HANDOFF for its result).

## Must not be committed

- `modules/realityscan_interface/RS_CLI/Scripts/GenerateModel.bat.before-7pass-adaptive`
  (the owner's backup; remove it only once the 7-pass recipe is committed).
- `modules/realityscan_interface/RS_CLI/Errors/prev_na167_agent.txt` (now
  ignored).

## Open findings, ranked (not changed; owner's call or a later commit)

| Sev | Where | What | Proposed |
|---|---|---|---|
| Low | modules/flightlog_format.py:763-767 | the heal path of `assert_calibration_format_installed` calls `install_all_managed()`, which rewrites every managed install xml, although realityscan_interface.py:600-610 says that behaviour was removed | heal with `install_repo_formats(filename='calibration.xml')` only; fix the stale "zero callers" docstring at 749-753 |
| Low | modules/verify.py:313-319 | an empty or never-started workspace exits 0 (documented, "NOTHING STARTED" printed) | owner question: own exit code or keep |
| Low | wildscan/app.py:858-864 | "Skip stage" is offered after a driver's own gate refused (exit 2/3/4); later stages then run on missing input (each gates itself again, so not a bypass) | offer only Retry / Stop after a refusal |
| Low | wildscan/session.py STAGE_PARAMS vs merge_zones.py:85-89 | two spellings of the flight-log template names | derive one from the other, or a test asserting equality |
| Low | run_models.py:291-293, run_decimate.py ~864 | report JSON written with plain `open('w')`; an interrupted write corrupts the file a resumed run reads | write `.tmp` then `os.replace` |
| Low | run_models.py:357-360 | "model N of M" counts components the scale gate later refuses; dead `else 0` | compute the to-do list before the loop |
| Low | export_oracle.py:149, hemisphere_relabel.py:121, mesh_topology.py | package-relative imports only: `python modules/x.py` fails, `python -m modules.x` works (documented) | accept, or add the sys.path fallback rs_preflight uses |
| Low | five copies of `_ascii` (export_deliverables, export_oracle, hemisphere_relabel, mesh_topology, rs_preflight) | two lack `str()` | one helper in rs_preflight, imported elsewhere |
| Low | merge_zones.py:1757-1763 | the yes/no refusal always says `--<flag>` even for a prompt answer | wording |
| Low | publish_nira.py | niraclient output logged unfiltered (non-ASCII would log an error on cp1252) | pass through `_ascii()` |
| Low | testing: FakeStore / stub writers copied across three test files | drift risk | move to conftest.py |
| Low | _gui_reference/manifest.xml:3-4 | says one row per Metadata file; 18 of 49 have none | reword to "one row per preset a workflow reads" |
| Low | archive/campaign_drivers/run_workbench_night.py, yellow_filter.py | 2026-10-03 arrivals lack the `# ARCHIVED` header | add for consistency |
| Info | ModelToFinal.bat header | no "Exit codes:" summary (codes 6/7 and gate 2-5 are new and documented elsewhere) | one-line summary |
| Info | CONTRIBUTING.md:32-44 | the baseline paragraph is a 13-line history | keep number + date, move history to FINDINGS |
| Info | realityscan_cli.py docstrings, README prose | non-ASCII dashes/arrows (not console output) | optional |
| Note | archive/legacy_scripts/*.bat | bodies equal the gate-wired Scripts copies, not origin/main's text (README now says so) | say so in the commit message |

## Proposed commit plan (local; hunk-level staging where a file spans two)

Order matters only where noted. Leave the two "must not be committed" files
unstaged throughout.

1. **archive: move ON2026 campaign drivers and results from testing/ to
   archive/campaign_drivers** - archive/campaign_drivers/**, the `testing/run_*`
   / `preprocess_variants.py` / `probe_cesium_depth.py` / `yellow_filter.py`
   deletions, `modules/feature_merge.py` (`plan_features` moved in from run2)
   and its tests, `testing/TEST_PLAN.md`.
2. **archive: retire 12 one-off RS_CLI scripts to archive/legacy_scripts
   (owner answers 2026-10-03 / 10-04 / 10-06)** - the 12 Scripts deletions +
   archive copies + README, `ARCHIVED_SCRIPTS` / guard tests, the dropped
   `WORKFLOWS` rows (hunks of rs_preflight.py), the comment cleanups in
   SetVariables / ModelToFinal / MergeZoneComponents / AlignZone / manifest.
3. **archive: move sensorsdb.xml out of the repo root.**
4. **preflight: stdlib-only launch gate (modules/rs_preflight), gated
   launchers, RSModule.preflight hook, GUI-reference manifest and app pins** -
   rs_preflight.py, module_base/rs_module.py, realityscan_cli.py,
   realityscan_interface.py, flightlog_format.py, Metadata/AppSettingsPins.xml,
   `_gui_reference/`, SetVariables.bat, startRealityScan.bat, the gate lines
   of every workflow .bat, conftest.py, test_rs_preflight,
   test_bat_preflight_gate, test_preflight_hooks_*, test_flightlog_format,
   .agent/hooks/guard_rs_launch.py (ProbeExportFrames name).
5. **drivers: gate every RealityScan driver up front and return the gate exit
   code** - main.py, grow_zone.py, merge_zones.py, run_models.py and their
   tests.
6. **export: pin the frame before boot; verify every export with
   export_oracle and mesh_topology; ProbeExportFrames** - export_oracle.py,
   mesh_topology.py, export_deliverables.py, cesium_placement.py,
   run_decimate.py, finish_model.py, publish_*.py, ModelExportParams*.xml,
   RegistrationExportParams.xml, ExportDeliverables.bat, ModelToFinal.bat,
   ProbeExportFrames.bat, their tests; plus (built after the review, 2026-10-07)
   `modules/las_clean.py`, the OOM crash-recovery policy in export_deliverables.py,
   testing/test_las_clean.py and testing/test_export_oom_recovery.py.
7. **hemisphere_relabel: sanctioned UTM-twin relabel (remedy A) with undo
   record** - hemisphere_relabel.py + test (after 6).
8. **model presets: adaptive texel texturing/unwrapping, 7-pass adaptive
   GenerateModel, drop the 16k presets** - Texturing_* / Unwrapping_* xml,
   AlignmentParams.xml, GenerateModel.bat, GrowZone / AlignZone /
   MergeZoneComponents / SaveProjectCopy / FlushCache.bat bodies,
   test_generate_model_fallback.
9. **rig: legacy camera pitch accuracy 15 deg (owner decision 2026-10-06)** -
   cameras.json, georeference_images.py, test_rig_mounts,
   test_alignment_accuracies.
10. **wildscan: plan-time preflight, export frame at launch, Retry/Skip/Stop
    failure gate, stop confirmation, Step N of 6 guidance** - wildscan/*,
    test_wildscan*, test_wildscan_preflight.
11. **ux: operator wording pass over drivers, verify and the .bat console
    (audit 2026-10-06)** - help/description strings, verify.py,
    batch_directory.py, the .bat echo changes, test_operator_wording,
    test_bat_wording_additions, docs/UX_AUDIT_2026-10-06.md.
12. **docs(rs-reference): export frames, hemisphere trap, preflight gate, app
    pins; tag census recount** - docs/rs-reference/*.
13. **docs: operator README guided workflow, ARCHITECTURE, AGENT_OPERATIONS,
    archive READMEs, .agent rules/skills/agents, CONTRIBUTING.md** .
14. **docs: HANDOFF, FINDINGS, roadmap - session record 2026-09-30..10-07.**

Commits 2, 4, 6, 8 and 11 touch the same .bat files; stage them hunk by hunk
(`git add -p`) or fold 4+6+8 into one "RS_CLI: preflight gate, export verify,
adaptive model presets" commit if hunk staging is not worth it.
