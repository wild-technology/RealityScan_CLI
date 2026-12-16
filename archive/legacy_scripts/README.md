# Archived RealityScan CLI scripts

`.bat` workflows and probes retired from
`modules/realityscan_interface/RS_CLI/Scripts/`. Each carries a
`::`-comment header at the top of the file stating why it was retired.
All are CRLF (a hard requirement for cmd label search — see the Windows
trap registry); keep them that way if they are ever touched.

## Arrived 2026-08-07 (owner-approved archive quarantine)

| Script | Why archived |
|---|---|
| `ProbeLockAlign.bat` | Hardening probe for cell U18 — RESOLVED as FAIL: `inpPose=3` is an Exact *prior*, not a lock; incremental align rejects it, so rollback stays the primary never-shrink mechanism (testing/ALIGN_MERGE_HARDENING_PLAN.md status update lines 15–21, 2026-07-23 9-boot probe session). |
| `ProbeSubsetAlign.bat` | Hardening probe for cells U1/U19/U2 — RESOLVED: selectImage matches literal paths only (the regexp form this probe relied on does not match), editInputSelection works, align honors enable/disable (same status update). |
| `ProbeSubsetAlign2.bat` | Inverse-ordering variant of the above (disable the complement instead of enabling the subset); same cells U1/U19/U2, same resolution. |
| `AlignImageList.bat` | Retired by owner decision 2026-08-07 with zero callers — superseded by `AlignZone.bat` + `GrowZone.bat`. Carries an unfixed HANDOFF SHOULD-FIX by design (no AlignmentParams application, no deselect before exports; HANDOFF.md 2026-07-24 clean-sweep review backlog). |
| `SequentialAlignGrow.bat` | Retired by owner decision 2026-08-07 with zero callers — superseded by `AlignZone.bat` + `GrowZone.bat`. Same unfixed-by-design HANDOFF SHOULD-FIX as `AlignImageList.bat`. |

## Arrived 2026-10-03 (owner answer: "If orphaned code or AI one-off run/patch, remove.")

| Script | Why archived |
|---|---|
| `NightGrow.bat` | AI-written attach-only primitives for ONE overnight campaign (ON2026 workbench seed growth, 2026-08-11/12, commits 0c99eef..3c26139); its only caller, `testing/run_workbench_night.py`, is in `archive/campaign_drivers/`, and nothing in `main.py`, the drivers, wildscan or the skills reached it. Its mode dispatch had been broken since ef4a331 (2026-08-12): seedpass, mergefinal, addorphans and deletesecond ran an inline censuslight copy - no align, `NIGHTGROW OK censuslight`, `-exportXMP` poses left beside the images (hard rule 0). Its `rs_preflight.WORKFLOWS` row and the tests that drove it were removed with the move; the launch guard still refuses it by name. FINDINGS 2026-10-03 [HARNESS]. |

## Arrived 2026-10-04 (owner answer 2026-10-04: "yes")

The question (HANDOFF 2026-10-03 decision 10): archive the other one-off
scripts the 2026-10-03 survey listed (FINDINGS 2026-10-03 [HARNESS],
NightGrow.bat archived)? Each was moved out of
`modules/realityscan_interface/RS_CLI/Scripts/` by a plain file move, then
given a `:: ARCHIVED 2026-10-04` header; the body below the header is
byte-identical to the file that left Scripts (the uncommitted, gate-wired
copy of 2026-09/10: origin/main's text plus the `RS_WORKFLOW` / `gated`
preflight lines every workflow gained before the move - so NOT identical
to origin/main's last committed version). With each move went its
`rs_preflight.WORKFLOWS` row (where it had one) and the test cases that ran
it; `testing/test_rs_preflight.py` now holds each one out of Scripts and out
of the table, and `.agent/hooks/guard_rs_launch.py` keeps every name so
the archived copies cannot be run from a shell either
(`testing/test_agent_hooks.py` proves it per file). FINDINGS 2026-10-04
[HARNESS]. Ten scripts arrived; the three files of the survey that stayed
in Scripts are listed below the table.

| Script | Why archived |
|---|---|
| `GuiWorkbench.bat` | An orphan of the ON2026 workbench campaign: added in 0c99eef (2026-08-11) with `NightGrow.bat` and `run_workbench_night.py` for the owner directive of 2026-08-10 (load every `.rsalign` of a complist into a new visible-GUI project, leave it running). No caller anywhere; its `WORKFLOWS` row was empty. |
| `CalibCellAlign.bat` | The ON2026 calibration-ladder variant of `AlignZone.bat` (0056fc4, 2026-08-08), reached only through `RS_ALIGN_SCRIPT` from `testing/run_calib_ladder.py` (now in `../campaign_drivers/`). The ladder is closed: FINDINGS `[ON2026] 2026-08-09 - calibration ladder VERDICT` (do not adopt). Carries the 2026-10-02/03 gate and all-keys ports. |
| `ProbeCalibGroups.bat`, `ProbeCalibGroups2.bat`, `ProbeCalibGroups3.bat`, `ProbeCalibGroups4.bat` | Calibration-group probes on a 6-image fixture (62617e3, 2026-08-08), rounds 1-4. Results: FINDINGS `[ON2026] 2026-08-08 - calibration-CLI probe results`. Their headline (`-setPriorCalibrationGroup` / `-setPriorLensGroup` take no effect from the delegated CLI) is contested by the sidecars line - decision D1, FINDINGS `[RECON] 2026-09-03`, still OPEN; its re-run is a new probe through `AlignZone.bat` and `RS_PRIOR_GROUPS_FILE`, and the group-echo / solved-focal oracle here is the pattern to reuse. Each writes `-exportXMP` sidecars into its fixture tree (hard rule 0 since 2026-08-16). |
| `ProbeExportSettings.bat` | Dumped `-exportGlobalSettings` to learn key names (62617e3); answered no in the same FINDINGS entry: the output is a binary `.rsconfig` (TBES header). |
| `ProbeFlightlog5.bat`, `ProbeFlightlog6.bat` | The flight-log probes P1/P3/P4 and P1b (f57855c, 2026-08-08): row matching by full path vs basename, random-GUID params import, re-import + `-update`. Settled in `docs/FLIGHTLOG_ARCHITECTURE.md` sec. 5b and FINDINGS 2026-08-08. Both run `-exportXMP` into their fixture copies. |
| `AlignImagesFromFolder.bat` | The pre-consolidation align-and-model workflow, DEPRECATED since 2026-07-23 and kept only for `testing/run_zone9_tests.py` (now in `../campaign_drivers/` with `run_tests.bat` and `preprocess_variants.py`). Runs `-exportXMPForSelectedComponent` (poses beside the images, hard rule 0). With its row gone, `SimplifyAutomationParams.xml` has no reader; it stays in Metadata (manifest rows pin it). |
Two files of the same survey stay in Scripts, as the question the owner
answered says (a third, `ComputeModel.bat`, was archived 2026-10-06, below):

- `FlushCache.bat` - listed under "Keep for now". It is a generic hand-run
  tool (the sanctioned headless flush, FINDINGS `[ON2026] 2026-08-09`), one
  of the ten production scripts in `docs/AGENT_NATIVE_ROADMAP.md` sec. 1.8,
  and HANDOFF decision 1 (whether to flush `C:\rs_cache\na167_agent`) is
  still open.
- `GenerateModel.bat.before-7pass-adaptive` - the owner's untracked backup
  (2026-09-23) of the 2026-09-10 recipe. The question said to remove it
  from Scripts once the 7-pass recipe is committed; that recipe is still
  uncommitted, so the file stays where the owner put it, byte for byte.
  (It was moved here with a header in the same pass and put back on review
  the same day; `testing/test_rs_preflight.py` now holds it in Scripts with
  the owner's bytes.)

FINDINGS 2026-10-04 [HARNESS], review entry.

## Arrived 2026-10-06 (owner answer 2026-10-06: "Accept all three open")

| Script | Why archived |
|---|---|
| `ComputeModel.bat` | The mesh-only front half of the ON2026 per-feature model chain (2026-08-08) and the one script with `RS_MESH_DETAIL=normal` (`-calculateNormalModel`, the half-resolution hull). Kept in Scripts on 2026-10-04 (the question listed it under "Keep for now"; an over-reaching archive that day was put back on review); archived now on the owner's answer of 2026-10-06 (HANDOFF 2026-10-06 sec. 2 item 3). Its only callers, `../campaign_drivers/run_on2026_run2.py` and `run_on2026_union.py`, were archived 2026-10-04. Header `:: ARCHIVED 2026-10-06`, body byte-identical (sha256 of the body `e372051fc64c72863f3643a51fc67e446d4dd6258d373fbc9b8b271ca02479f0`); its `rs_preflight.WORKFLOWS` row (`reconstructs=True`) was removed in one atomic write, its real-cmd gate cases and the cmd-loop emulation case went with it (GenerateModel.bat carries the identical `:applyReconstruction`), and the launch guard still refuses it by name. FINDINGS 2026-10-06. |

## Earlier arrivals

| Script | Why archived |
|---|---|
| `AlignZonesSequentially.bat` | Pre-`AlignZone`/`GrowZone` sequential zone-alignment workflow. |
| `ExportComponentIdentity.bat` | Standalone identity-export primitive; superseded by the in-session identity capture inside the live workflows (ordinal-sidecar rule U20: stems require the live aligning session). |

Do not wire any of these back into `RealityScanCLI` or `main.py` — the
live workflow set is what `modules/realityscan_interface/RS_CLI/Scripts/`
contains.
