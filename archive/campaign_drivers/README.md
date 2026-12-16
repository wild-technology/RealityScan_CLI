# Archived campaign drivers

One-shot drivers and probes written for specific NA156/H2023, H2024 and
NA167 campaign questions, archived 2026-08-07 (owner-approved
quarantine). Each answered its question; the answers live in
`docs/log/FINDINGS-2026-Q3.md`, `docs/history/HANDOFF-archive.md` and the test
plans in `docs/history/` cited below. None
of these are imported by live code (`modules/`, `wildscan/`, root
scripts, or `testing/test_*.py`) — the live importers of
`run_h2024_final.py` were retargeted to the promoted guard before the
move. They are kept for the patterns they encode (phase-skip resume,
census comparison, A/B fixture builds), not for re-running: hardcoded
campaign paths and superseded workflow assumptions mean they will not
run unmodified.

| Script | What it was for | Provenance (sections that cite it) |
|---|---|---|
| `run_h2024_v2.py` | Unattended H2024 v2 driver: fresh per-zone aligns for the five H2024 zones, regression check against the 2026-07-26 baseline, then `merge_zones.py` into one assembly project. | docs/history/HANDOFF-archive.md "Uncommitted" (2026-07-27 session) and "Exact next commands" (the `--skip_merge` invocation). |
| `run_h2024_final.py` | H2024 final chain (owner staging 2026-07-28): non-hull merge under the overlap pair-gate → hull assembly → confirmation → per-component models. | docs/log/FINDINGS-2026-Q3.md "Final review + owner notes applied (2026-07-29)" (the PARTIAL `merge_report.json` phase-skip trap). |
| `run_h2024_fused_models.py` | Follow-up to `run_h2024_final.py` phase 4: measure the FUSED components' metric scale (the gate had blocked them as UNMEASURED because ordinal B10 sidecars carry no image identity) and model the ones that pass. | docs/history/HANDOFF-archive.md "What changed to get here, and why the previous answer was wrong". |
| `probe_d7.py` | D7 + Q9 merge-mechanism probe: zero-overlap duplicate-path pair from the smoke minis, four merge cells isolating WHAT fused the NA156 duplicate-path components. Settled D7: fusion is content-driven. | docs/history/MERGE_TEST_PLAN.md "D7 probe wave (2026-07-24)"; docs/log/FINDINGS-2026-Q3.md "Merge & component growth" D7 entry. |
| `relaunch_pd6.py` | Relaunch PD-6: zone_1 clean re-align with calibration sidecars restored and the Division distortion model — the decisive test of the 0.175 hull scale error. | docs/log/FINDINGS-2026-Q3.md "Merge & component growth"; docs/history/HANDOFF-archive.md "Fixed this session" (AlignZone.bat manifest handoff). |
| `ab_orientation_priors.py` | Overnight A/B: do orientation priors (ON at 15°) cause the H2024 scale collapse (zone_3 c0 at scale 0.236)? | docs/log/FINDINGS-2026-Q3.md "ON2026 model-to-final + nav prep (2026-08-04/07)" → "Nav / orientation priors" (the yaw-convention/UTM conversion at its line 115); docs/history/HANDOFF-archive.md "LOOSE ENDS, RANKED"; docs/history/PRIORS_DISTORTION_TEST_PLAN.md. |

Line references are as of the 2026-08-07 archive commit; section titles
are the stable pointers if lines drift.

Arrived 2026-10-03 (owner answer 2026-10-03: remove orphaned code and
one-off run/patch scripts), moved byte-identical from `testing/`:

| Script | What it was for | Provenance (sections that cite it) |
|---|---|---|
| `run_workbench_night.py` | ON2026 overnight workbench seed-growth campaign (owner directive 2026-08-11; commits 0c99eef..1e5f3ce, last 2026-08-12): census, second-largest deletion, yellow-tether orphan screen, orphan add, seed-growth passes, final merge, all through `NightGrow.bat` on the live GUI instance, then a headless twin. Hardcoded `M:\ON2026_run2` paths; it also delegated `-load` through its own `subprocess` calls (a second launch path, hard rule 1). The only caller of `NightGrow.bat` (in `../legacy_scripts/`), whose dispatch made seedpass / mergefinal report OK without aligning since ef4a331. | docs/log/FINDINGS-2026-Q3.md "[ON2026] 2026-08-12 - delegated COMPONENT ops silently no-op" (the campaign's own result: CLI component deletion does not persist); docs/log/FINDINGS.md 2026-10-03 [HARNESS] (the dispatch defect and this archive). |
| `yellow_filter.py` | Yellow-tether contamination score per image, written for the same campaign's orphan screen (its `--files` mode); run only by `run_workbench_night.py`. Analysis only, never touches an image. `results/yellow_sample600*.csv` (moved from `testing/results/` on 2026-10-03) are its 2026-08-11 calibration samples: the default band fires on quagga mussels, the tether-strict profile does not, and the positive side was never calibrated (its docstring). | Commit 0c99eef message; its own docstring. |

Not archived with these (deliberate, as of 2026-10-03):
`testing/run_on2026_wreck.py` (owner decision pending),
`testing/run_zone9_tests.py` (live harness), `testing/preprocess_variants.py`
and `testing/scale_oracle.py` (live tooling), and all `testing/test_*.py`.
The first three arrived on 2026-10-04 (below). `testing/scale_oracle.py`, the
command-line front end of `modules/scale_oracle.py`, moved to
`tools/scale_oracle.py` in the 2026-12-16 reorganisation.
The `testing/test_*.py` suite stays.

Arrived 2026-10-04 (owner answer 2026-10-04: "yes" to archiving the other
one-off scripts, HANDOFF 2026-10-03 decision 10, the list of FINDINGS
2026-10-03 [HARNESS] NightGrow archived). Moved from `testing/` by a plain
file move, then given a `# ARCHIVED 2026-10-04` header (`::` for the
`.bat`); everything below the header is byte-identical to the file that
left `testing/`. The one live importer, `testing/test_feature_merge.py`
(of `run_on2026_run2.stage_features`), was retargeted first: the stage-F
policy now lives in `modules/feature_merge.plan_features`, and its three
tests (plus the unconfirmed-file and empty-list refusals) hold the planner.
None of these runs unmodified from here: each resolves its repo root one
level up (`archive/`), `run_zone9_tests.py` imports
`testing.preprocess_variants`, and the data paths are campaign drives.
`testing/test_rs_preflight.py` holds each out of `testing/`. FINDINGS
2026-10-04 [HARNESS].

| Script | What it was for | Provenance (sections that cite it) |
|---|---|---|
| `run_on2026_run2.py` | ON2026 run2 unattended per-feature delivery from `M:\ON2026_run2` (zoning, colmap_studio pair repair, orientation A/B, per-zone aligns, `features.json` assignment under the 37,000-camera ceiling, merges, `ComputeModel.bat` -> `finish_model.py`, `DELIVERABLE_MANIFEST.json`); commits e91e72b..4c081ed (2026-08-08..27). Its own `-quit` subprocess and `os.remove` of markers (hard rules 1 and 4). | Commit 83339f7 (owner ceiling decision 34k -> 37k); FINDINGS `[ON2026] 2026-08-09` pause/flush/resume recovery; `docs/PRODUCT_READINESS.md` must-fix 1; C-20260827-06 (the all-unassigned gate, now `feature_merge.plan_features`). |
| `run_on2026_run3.py` | ON2026 run3 pool-layout campaign from `M:\ON2026_run3` (c062d12, 2026-08-28): per-eye calibration via `-addImageWithCalibration` (`modules/calibration_sidecars`), Euler flight log, Brown3, per-zone aligns -> grow -> ceiling-honouring merges, no model stage; its align script lived outside the repo (`M:\ON2026_run3\_agent\tools\Run3PoolCalibAlign.bat`, via `RS_ALIGN_SCRIPT`). Stopped at its fixture gate. | FINDINGS `[ON2026] run3 campaign facts` and `[ON2026] run3 fixture gate FIRED` (2026-08-28). |
| `run_on2026_union.py` | ON2026 union wave (owner directive 2026-08-09): hull + masts into one wreck scene, direct or pool path by measured commit limit, `ComputeModel.bat` -> `finish_model.py`, `UNION_MANIFEST.json`; hardcoded `M:\ON2026_run2`; own `-quit` subprocess. Its pool path aborted at `main.py`'s queueing guard. | FINDINGS `[ON2026] Pool-layout aligns were DEAD at the main.py layer; root cause of the 2026-08-09 union-wave abort` (2026-08-28); commits 30b53a2..eb7d6bd. |
| `run_on2026_wreck.py` | The first ON2026 wreck driver (2026-08-03..08): per-zone aligns -> cross-zone merge -> monolith align -> `GenerateModel.bat`. Retired at import 2026-08-08 (its own `RETIRED` exit), superseded by `run_on2026_run2.py`. | `docs/PRODUCT_READINESS.md` must-fix 1; HANDOFF 2026-08-07. |
| `run_calib_ladder.py` | ON2026 calibration ladder (owner directives 2026-08-08): cells A/B/C on `M:\ON2026_run2`, instance RS2, `M:\rs_cache_rs2`, each through `main.py` with `RS_ALIGN_SCRIPT=CalibCellAlign.bat` (in `../legacy_scripts/`). | FINDINGS `[ON2026] 2026-08-09 - calibration ladder VERDICT` (do not adopt); commits 0056fc4, 62617e3. |
| `run_zone9_tests.py`, `run_tests.bat`, `preprocess_variants.py` | The 2026-07-21 zone_9 CLAHE A/B harness (seed paths on `M:\NA173_H2103a`), its one-click launcher, and its variant grid; every run through `AlignImagesFromFolder.bat` (in `../legacy_scripts/`), scored by counting XMP sidecars. Its result is the CLAHE 2.0/8x8 default in `modules/preprocess_images` (which owns the transforms the grid re-imported). The plan stays at `docs/history/TEST_PLAN.md`. | `docs/history/TEST_PLAN.md`; `docs/history/code-review-2026-07.md` "Preprocessing, measured then baked in"; rs-reference 04 (the grid and the table). |
| `probe_cesium_depth.py` | Live Cesium ion probe (2026-08-31): does ion honour a negative (below-ellipsoid) `options.position`, and which axis is up. Settled: h -512.46 read back exactly, ENU Z-up order preserved, asset 5171554 kept. A re-run creates an asset on the owner's ion account and needs the owner's token; from here its default staging is `archive/_probe_cesium/` (still gitignored), so pass `--staging`. | FINDINGS `[CESIUM] 2026-08-31`; rs-reference 10 sec. 17.2.1; HANDOFF 2026-08-31. |

After these moves `modules/feature_merge.py` and
`modules/calibration_sidecars.py` have no production caller (run2 and run3
were their only ones). Both are kept with their tests; whether to keep
them is the owner's call.
