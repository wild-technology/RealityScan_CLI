# FINDINGS — consolidated running log

One entry per established fact, WITH how it was discovered. Append new
findings at the bottom of the relevant section with a date. Refuted
hypotheses stay, marked SUPERSEDED.

CONSOLIDATION NOTE (2026-07-24, extended 2026-08-07): this file merges
THREE research lines:

- **[H2023]** — NA156 H2023 production line (this machine): settings
  evaluation, camera registry, zone aligns, within-zone growth,
  hardening cells U1–U20. Deep docs: `docs/settings-evaluation-2026-07.md`,
  `docs/merge-growth-strategy-2026-07.md`, `testing/ALIGN_MERGE_HARDENING_PLAN.md`.
- **[NA167 #n]** — NA167 H2075 merge-strategy matrix (Honeybadger box):
  strategies A/B/C, D-cell merge-mechanism isolation, findings #1–31.
  Deep docs: `testing/FINDINGS.md` (frozen numbered log, do not append),
  `testing/MERGE_STRATEGY_REPORT.md`, `testing/MERGE_TEST_PLAN.md`,
  `testing/NA167_SESSION_NOTES.md`.
- **[ON2026]** — ON2026 RH0042/RH0043 Voyis stereo line (2026-08-04/07):
  attaching to a GUI-launched instance, the model-to-final half, and the
  nav/orientation groundwork for a re-run. Deep docs:
  `testing/NA167_SESSION_NOTES.md` §3 (operation ids, error codes, exit
  codes). Cross-line: this line's priors are COLMAP-derived and its
  accuracy matrix lives in the external `colmap_studio` fact base
  (cells C-20260730-05/09, C-20260803-01), which upstream code already
  cites — read it before proposing any orientation cell here.

Entries below carry their source tag. Cross-line reconciliations are
tagged **[RECON]** (dated 2026-07-24 for the three-line consolidation,
2026-09-03 for the main / remove-xmp-sidecars merge). `testing/FINDINGS.md` is
frozen as the NA167 raw log; all new findings go HERE.

## [RECON] 2026-09-03 - prior-groups claim: main and remove-xmp-sidecars disagree

Two entries in this section make opposite claims about
`-setPriorCalibrationGroup` / `-setPriorLensGroup` issued from the delegated
CLI. The 2026-09-03 reconciliation of `origin/main` (063add6) with
`origin/remove-xmp-sidecars` (71d6030) keeps BOTH verbatim and settles
nothing:

- **main, [ON2026] 2026-08-08 "calibration-CLI probe results"**: both
  commands are silently NON-FUNCTIONAL from the delegated CLI. Every
  delegated invocation returned success, but after `-align` the exported
  cameras showed `CalibrationGroup="-1"` and six DISTINCT solved focals on
  the 6-image fixture, under both `-selectImage` forms (full-path + union,
  and regex). The solved-focal-equality oracle proved it; exit codes and the
  errors channel said nothing. Restated 2026-08-12 (member of the
  silently-broken delegated-command class) and 2026-08-28 ([MAGIC] run3
  fixture gate: delivered per-eye groups survive on NO channel).
  `docs/PRODUCT_READINESS.md` DONE 2026-08-09 repeats it.
- **remove-xmp-sidecars, [NA168] 2026-08-14 "XMP sidecars are NOT the only
  way to group cameras"**: the same two commands set exactly the groups the
  sidecar carried, against `-selectImage <regexp>`; implemented in
  `modules/prior_groups.py`, delivered to `AlignZone.bat` as a command file
  through `RS_PRIOR_GROUPS_FILE`, recorded as "NOT yet verified against a
  live instance". NA168 H2080 and NA165 H2063 (2026-08-31, bottom of this
  file) were then aligned with that step in the workflow, and no entry on
  that side measures whether the groups took effect (no group echo, no
  solved-focal census). The SUPERSEDED marker on the 2026-07-23 "ONLY way"
  bullet under "Alignment behavior & settings" rests on this claim.

Neither side refutes the other's measurement: main measured the EFFECT on
the fixture; the sidecars side measured only that the commands ran. Merged
state (owner rules 2026-09-03, R1/R3): both mechanisms stay in code.
`AlignZone.bat` runs the XMP identity harvest by DEFAULT (main) and the
non-destructive `-exportLatestComponents` + `-exportRegistration` capture
when `RS_LEGACY_XMP_IDENTITY=0` (`=1`, the sidecars branch's spelling, is
the same as unset); the every-exit-path `ensure_calibration_sidecars`
repair in `realityscan_interface.py` follows the same switch; the
prior-group command file is generated and applied on EVERY align regardless
(additive, and its effect cannot be read from an exit code).

DECISION D1, OPEN (owner): re-run the solved-focal-equality probe on the
smoke fixture with the `RS_PRIOR_GROUPS_FILE` delivery and no sidecars in
the tree. Identical solved focals within each family and a group echo other
than "-1" in the exported cameras settles it for the sidecars side (then the
CSV capture can become the default and hard rule 0 holds without exception);
six distinct focals confirms main (then `prior_groups.py` is a no-op to be
retired and the 2026-08-14 SUPERSEDED marker is itself superseded). Until
then main's align-identity default stands. [RECON] (2026-09-03)

## [ON2026] 2026-08-12 - delegated COMPONENT ops silently no-op against
## the live GUI instance (night campaign, 3x census-verified)

Against the GUI-visible RSGUI instance holding the loaded workbench,
BOTH -selectComponent "<name>" + -deleteSelectedComponent AND the
name-free -selectMaximalComponent -> -deleteSelectedComponent ->
(promote) -> delete -> -importComponent -> -save sequence exit 0,
report no errors, and change NOTHING - three post-delete censuses
byte-identical to baseline, including one attempt with the census
context reproduced exactly (deselect + exportXMP hydration first;
that preamble theory is REFUTED). The identical peel sequence WORKS
inside the census .bat on the same instance (successive rounds shrink,
harvests prove in-memory deletion) - the difference between the
working and non-working contexts is still UNDIAGNOSED; what is
established is that a save after the "deletions" persists the
unchanged scene. Every failure is silent (exit 0, empty errors file) -
the census verify + exclusion fallback (exclude the victim's members
from all enable lists and verdicts; leave the component for a GUI
delete) is the production-safe handling. Fourth member of the
silently-broken-delegated-command class (-setPriorCalibrationGroup,
-setPriorLensGroup, -setDownscaleForDepthMaps, component ops on a
GUI instance).

UPDATE (same night, headless RS2 twin): the delete is NOT GUI-specific.
A full -selectMaximalComponent/-deleteSelectedComponent x2 +
-importComponent(hull) + -save on a HEADLESS RS2 instance holding a
COPY of the scene - with REAL memory movement (commit 93->110 GB
during the 11.8 GB hull re-import, so the ops did execute in memory) -
still reloaded to a byte-identical 24-component census with the victim
present. So component deletion executes in memory (the census peel
proves it every round) but does NOT PERSIST through -save+reload from
the delegated CLI, on any instance. The census "works" only because it
peels in-memory and DISCARDS the result by reloading; a workflow that
SAVES the peeled state does not keep it. PRODUCTION RULE: never rely on
CLI component deletion as a persistent edit - exclude the component's
members at the driver level (solve-level deletion: drop from baseline +
enable lists) and leave the object for an interactive GUI delete. The
delete-reimport-save dance is retired.

Same night, two rollback-machinery findings while attaching to a LIVE
scene: scene_checkpoint's restore rmtree died on the GUI-held .lock
BEFORE touching data (dotfiles sort first) but AFTER deleting the
.rsproj file (bundle clear removes the project file first - the scene
"vanished" while its companion dir stayed intact; single-file copy
from the checkpoint completed the restore). checkpoint/restore are now
lock-tolerant end to end; integrity checks must cover the .rsproj
FILE, not just the companion folder.

## [ON2026] 2026-08-09 - pause/flush/resume recovery recipe (owner-
## directed cache flush before the hull merge)

- Sanctioned flush works headless: boot a throwaway instance bound to
  the target cache, -newScene, -save scratch, -clearCache, -quit
  (Scripts/FlushCache.bat). Freed 26 GB from M:\rs_cache post-align
  (plus 10 GB deleting the two finished TEST caches outright); cache
  is small after aligns - the depth-map growth that killed three hull
  models comes at MODEL time, so pre-model is the right flush point.
- schtasks /end does NOT kill the driver python or its .bat/RS
  children - enumerate and stop them explicitly (Win32_Process
  CommandLine identifies which cmd/python belong to the run; leave
  server.py and the watchdog alone).
- After hard-killing a mid-operation RS instance, the NEXT boot cycle
  produced an instance that answered as running but ignored -quit,
  blocking run_batch_script's own shutdown path for 15 min before it
  gave up; a stale RS1.lock (dead PID) additionally insta-failed the
  first relaunch. RECOVERY RECIPE (validated): stop ALL RealityScan
  PIDs + any lingering -waitCompleted clients, delete Errors/*.lock
  and errors_/results_ markers for the instance, then relaunch - the
  third attempt started clean on the first try.

## [ON2026] 2026-08-09 - calibration ladder VERDICT: the manufacturer
## prior CONTENT collapses registration; do not adopt

Clean A/B/C ladder on the zone_1 copy (RS2, own cache, explicit
-addImageWithCalibration delivery - both 2026-08-08 confounds removed;
one variable per rung; censuses in _agent\calib_ladder\ladder_verdict.json):

- A control (no calibration input): 3,528/3,626 = 97.3%, 1 comp,
  residual median 4.54 cm, p95 10.96 cm.
- B groups-only XMPs (CalibrationGroup/DistortionGroup 5/6, NO values):
  3,542 = 97.7%, 1 comp, median 1.80 cm, p95 6.10 cm. The explicit
  delivery mechanism is EXONERATED (it carried all 3,626 images to a
  best-in-ladder solve). Residual halving is suggestive but n=1, and
  the exported group census finished as ONE group in both A ("0") and
  B ("7") - flight-log import auto-grouping (ifKGrp) appears to stomp
  prior groups, so B's mechanism-of-action is unclear. Optional
  replication queued before believing the residual gain.
- C full manufacturer priors (focal35 24.2345, PPU/PPV, division,
  DistortionCoeficients "0 0 0 0 0 0", approximate): 1,645 = 45.4% -
  COLLAPSE, reproducing the original failed sidecar cell (1,623)
  almost exactly. Solved focal median steered to 24.213 with wild
  outliers (3.6-92.4).

CONCLUSION: the 2026-08-08 collapse was caused by the PRIOR VALUES
themselves, not sidecar hygiene and not cache concurrency. The
owner-specified manufacturer resized-corrected intrinsics, delivered
as approximate priors, are HARMFUL to ON2026 staged-imagery
registration (2x replicated, two delivery mechanisms). Mirrors
NA167 #4 (Zeuss prior content 96.3->89.6) at far greater severity.
DECISION: production stays calibration-prior-free; P5 (flight-log
calibration columns) downgraded - no reason to ship value-carrying
columns proven harmful. Suspect ranking for the harm, untested:
zero-pinned distortion coefficients under approximate prior >
PPU/PPV > focal (solved-free focals already sit near 24.17).

## [ON2026] 2026-08-08 - flight-log probes P1/P3/P4 (6-image fixture,
## RSPROBE + M:\rs_cache_probe; steps5/6.log + censuses under
## _agent\calib_ladder\probe\out)

- **P3 - row matching is EXACT-PATH when a path is given, basename when
  bare**: a full-path log pointing at same-basename COPIES in a
  different folder FAILED the import (loud, per-row); the same log with
  the scene's true paths imported OK; a bare-basename log imported OK.
  Full-path rows therefore bind deterministically to the ONE canonical
  file - the semantics the pool zone layout requires - and there is NO
  silent basename fallback for path rows.
- **P1/P1b - the params' gpsLogFileFormat GUID is DECORATIVE on 2.2**:
  imports under a params file naming a RANDOM GUID both succeeded AND
  demonstrably applied (align landed on the +200/+300 priors of the
  log imported under the random GUID). The custom {B438A617} registry
  entry is NOT load-bearing on RS 2.2 - our 13-col file parses
  registry-independently. Shipping consequence: no flightlogs.xml
  patching needed on customer installs; the REST of the params (CRS,
  YPR order, separator, ignore-first-line) still matters.
- **P4 - re-importing a flight log onto an ALREADY-ALIGNED scene works
  and -update re-places the components to the NEW priors without
  re-aligning**: export-before sat at the first log's positions
  (10/20), import of a +50-shifted log + -update moved every camera to
  the shifted priors (60/70). The owner's per-step-reload assumption
  is VERIFIED: importing the flight log at each workflow step
  genuinely re-pins georeferencing on live components (rigid update;
  intra-component geometry untouched).

## [ON2026] 2026-08-08 - flight-log deep research (4-agent doc/binary
## sweep; full detail in docs/FLIGHTLOG_ARCHITECTURE.md)

- **Flight-log rows CAN carry prior calibration** - FocalLength,
  PrincipalU/V, Skew, AspectRatio, RadialDistortion1-4,
  TangentialDistortion1-2 are documented trajectory variables
  (defineimportformat.htm); the 2.2 exe additionally understands
  F35MM/FPIX/FNORM unit variants and header aliases (K1-K4, T1/T2,
  IMG/NAME/IMAGE). No per-row calibration-GROUP column; grouping is
  the import dialog's none/one-group/by-focal-length option (ifKGrp).
- **The Image column is documented as full-path-legal** ("Image name
  including the whole path and the format extension"); basename
  matching semantics are UNDOCUMENTED (probe needed). Unmatched rows
  warn "image '$(name)' not found in the current scene" - rows match
  images already IN the scene; a flight log never adds images.
- **{B438A617-...}, our 13-col format, is NOT a factory format** - it
  lives only in the hand-patched RS 2.0 flightlogs.xml + repo copy;
  absent from stock 2.2/2.1 registries, this box's user registry,
  ProgramData, and AppData - yet production 2.2 imports our logs
  correctly (accuracy columns demonstrably consumed: the ori A/B
  changed solves). Most plausible: header-alias parsing. SHIPPING
  RISK until probed on a clean install; flightlogs.xml is documented
  user-editable as the sanctioned custom-format channel.
- **ifUsePosAcc/ifUseOriAcc exist in NO 2.x binary** (and ifKmode only
  in 2.0) - our params template carries dead keys; per-row accuracies
  work anyway. ifKGrp/csvFLSep/csvFLIgn etc. are undocumented
  everywhere; meanings recovered from the exe's ImportFlightLogCommand
  key cluster (csvFLSep=separator, csvFLIgn=ignore-first-line,
  ifKGrp=calibration auto-grouping).
- **The two flight-log help pages CONTRADICT each other on Euler
  axes** (defineimportformat.htm says yaw-around-Y; flightlogimport.htm
  says NED roll=X/pitch=Y/yaw=Z, ZYX right-to-left). Trust only the
  empirical roll validation (C-20260803-01), never these pages.
- **Cross-zone merge no-fuse ROOT CAUSE confirmed**: merge fusion
  requires the SAME image path in both components; Batch Directory's
  overlap COPIES make per-zone paths distinct, so overlapping
  components share zero cameras and -mergeComponents "succeeds"
  without fusing. Fix direction: canonical image pool + full-path
  flight-log rows (owner directive 2026-08-08).
- **appGroupCalibrationByExif documented (bool, default false)**; the
  exe also carries AppForceEqualCalibration and AppPreferExif
  (= the "Prefer Exif over XMP" GUI toggle, inferred) - import-time
  state that same-name sidecar auto-import silently depends on.
- **Cache keys documented**: appAutoClearCache (default 7 days,
  clears on exit), appCacheImageMetadata (crmeta.db beside images),
  appCopyImportedComponentsToCache; NOTHING documents cache
  invalidation on changed inputs. No stale-cache correctness incident
  on record (the 2026-08-08 confound was cross-instance cache
  CONCURRENCY; the hull-model killer was cache-disk exhaustion).

## [ON2026] 2026-08-08 - calibration-CLI probe results (6-image fixture,
## RSPROBE instance; steps + censuses in _agent\calib_ladder\probe)

- **`-setPriorCalibrationGroup` / `-setPriorLensGroup` are silently
  NON-FUNCTIONAL from the delegated CLI** - every delegated invocation
  returns success, but after -align the exported cameras show
  CalibrationGroup="-1" and six DISTINCT solved focals (per-image
  self-calibration), under BOTH selection forms: full-path
  -selectImage + union (the form GrowZone.bat uses live) and regex
  -selectImage. The solved-focal-equality oracle is what proved it -
  exit codes and the errors channel said nothing. Cell B of the
  calibration ladder failed on this (0x8000FFFF on the setPrior after
  a regex+union select; with union dropped every command "passed" and
  still nothing stuck).
- **`-selectImage <regexp> union` is additionally hazardous**: with a
  regex argument the union-mode call left the selection in a state
  where the NEXT command errored 0x8000FFFF (probe V1), while the
  mode-less regex form "succeeded". Path+union (GrowZone) remains fine.
- **`-addImageWithCalibration <img> <xmp>` WORKS end-to-end** (probe 4:
  registry XMPs, groups 5/6, approximate 24.2345): exported cameras
  echo CalibrationGroup 5/6, solved focals are IDENTICAL within each
  eye (24.1982 L / 24.1966 R) and deviate ~0.036 mm from the prior -
  i.e. per-eye grouping engaged AND the approximate prior was honored,
  not fixed. Batched via -execRSCMD (one command per line, plain
  paths); RealityScan.log shows per-add "Added 1 images." lines.
- **Exported XMPs write CalibrationPrior="exact" regardless of the
  input prior** - the export field reflects export mode (B7 semantics),
  NOT the prior that drove the solve. Never census prior MODE from
  exports; census GROUP ECHO and solved-focal equality instead.
- **`-exportXMP` is silently gated by the minimum component size** -
  a 6-image scene that fragmented 3+3 exported NOTHING (all commands
  "OK") until -setMinComponentSize 2; same silent-nothing class as the
  selection-export trap. Any XMP census loop must pin min component
  size first.
- **`-exportGlobalSettings` emits a binary .rsconfig** (TBES header),
  not readable XML - useless for key discovery. The documented -set
  key table (tutorials/setkeyvaluetable.htm) is the readable source;
  it lists `appGroupCalibrationByExif` (add-time auto-grouping) and
  the GUI shows "Prefer Exif over XMP" (import-time precedence) -
  both are add/import-time state that same-name sidecar auto-import
  silently depends on, consistent with the owner's field
  unreliability report.

## [ON2026] 2026-08-08 - sidecar AUTO-IMPORT retired as a delivery
## mechanism; explicit CLI commands exist for everything sidecars did

Owner field finding (2026-08-08, GUI + prior campaigns): same-name XMP
sidecar auto-pairing is UNRELIABLE in practice, while the flight-log
workflow - hard-coded file paths explicitly imported at each step -
has been consistently reliable. Our own log agrees: NA167 #3 (sidecars
silently never loaded, wrong extension), H2023 harvest-gap (17.5% of
images silently sidecar-less), and the 2026-08-08 hygiene collision
below are all failures of the IMPLICIT pairing pathway, not of the
calibration content.

Doc mining (RS 2.2 Help, appbasics/allcommands.htm + tools/xmpalign.htm)
found explicit commands covering everything sidecars delivered:
- `-addImageWithCalibration <imagePath> <xmpPath>` - import an image
  WITH its calibration XMP by whole paths; the files need not share a
  name or a folder (xmpalign.htm says so explicitly). This is the
  hard-coded-paths form of calibration priors.
- `-selectImage <regexp>` + `-setPriorCalibrationGroup <n>` /
  `-setPriorLensGroup <n>` - per-eye grouping with NO files at all
  (-1 = ungroup). Also `-setConstantCalibrationGroups`,
  `-setCalibrationGroupByExif`, `-removeCalibrationGroups`.
- `-loadColmap <file> [params.xml]` - RS imports a COLMAP project
  DIRECTLY (any of the three text files, optional transform config).
  Untested; candidate to replace the whole flight-log bridge one day -
  needs its own test-plan cell before any production use.
- `-importTrajectory` is the documented name of flight-log import in
  2.2 (`-importFlightLog` still works as the legacy alias we use).

DECISION: calibration priors, when adopted, ride explicit commands
(groups via selectImage+setPrior*, values via addImageWithCalibration
from a SEPARATE xmp directory + manifest), never same-name sidecar
auto-import. camera_registry XMP GENERATION is unchanged - the content
is reused; only the delivery changes. [ON2026] (2026-08-08)

## [NA168] 2026-08-14 - exports were stamped with the WRONG coordinate system

**H2077 exported with
`globalCoordinateSystemName="epsg:32757 - WGS 84 / UTM zone 57S"`.** H2077
is 53N. 32757 is the placeholder zone sitting in `FlightLogParams.xml`.

SCOPE - the GEOMETRY was never wrong. `ModelExportParamsOBJ_NiraParts`
sets `exportCoordinateSystemType=3`, i.e. geocentric ECEF, and the
exported vertices check out against H2077's own nav to within ~1 km
(computed ECEF -4294961/4638621/833425 vs exported
-4295946/4638342/832605, the residual being the survey patch's offset
from the dive's on-bottom fix). The vertices are absolute, so they do not
depend on a UTM zone at all. What was wrong is the METADATA LABEL - and
that is what a GIS import, a Cesium tiler or a Nira upload reads to place
the asset. Re-exporting changed the label and left the geometry
byte-identical, which is the expected result and the proof of both
claims.

Cause: nothing in the pipeline ever set an output coordinate system, so
the export inherits whatever the application last held.
`write_flight_log_params()` rewrites the CRS of the flight log being
**imported** - it has no bearing on what is **exported**. The two are
separate settings and only the first was managed.

RealityScan 2.2 has `-setProjectCoordinateSystem authority:id` and
`-setOutputCoordinateSystem authority:id`; neither was called anywhere.
`ExportDeliverables.bat` now issues both when `RS_OUTPUT_CRS` is set, and
`export_deliverables.py` derives it from the flight log's own zone tag
(`--flight-log`, via the existing `crs_for_flight_log`) or takes `--crs`
directly. With neither, it now WARNS instead of silently inheriting.
[RECON 2026-09-03: at the merge `RS_OUTPUT_CRS` was folded into main's repo-wide `RS_PROJECT_CRS`; `export_deliverables.py --crs/--flight-log` now set `RS_PROJECT_CRS`, which both `ExportDeliverables.bat` pin blocks and `AlignZone.bat` consume. Behaviour unchanged.]

Note this is separate from the publish path, which already resolved a CRS
per asset (`publish_batch.py`) - so the exports on disk were wrong while
the upload was right, and nothing compared them.

## [NA168] 2026-08-14 - the stillcam DNGs declare white_level 255 over 12-bit data

**This silently produced 340 blank white frames and a 0-camera align.**
`raw/still_cam/**.DNG` reports `white_level = 255` while the sensor data is
12-bit (`raw_image` max 4095, median ~331, p99.9 ~1030). rawpy honours the
declared level, so a plain `postprocess()` clips EVERY pixel to white:
converted frames measured mean 255.0 / std 0.1, RealityScan detected no
features, and the align exited **result code 0** with zero components.
Nothing in the pipeline flagged it - a successful-looking run end to end.

`raw.white_level` is read-only, but `raw.raw_image` is writable, so
`tools/convert_dng.py` rescales the plane into the declared range before
demosaic (fixed factor 0.2372, mapping p99.9 to ~245). The factor is
FIXED, never per-image: a per-frame stretch gives overlapping frames
different tone curves and works against the matcher.

Camera WB also renders this imagery heavily magenta (RGB means
229/122/223). The converter now applies a fixed `user_wb` of
[2.1331, 1.3822, 1.2840] - the daylight WB times an averaged gray-world
correction sampled over 8 frames, which agreed within a few percent. Note
this is NOT the gray-world that hurt registration in the zone_9 A/B: that
was correcting already-correct colour; this is fixing a real cast at
conversion time.

LESSON: verify converted imagery has actual content (a luminance std of
0.1 is not an image) before spending a RealityScan run on it. Both failing
aligns here reported success at every stage.

## [NA168] 2026-08-16 - The flight-log FORMAT must be installed, or columns vanish silently

`Metadata/FlightLogParams.xml` names its parser by GUID
(`gpsLogFileFormat`). RealityScan resolves that GUID against
`flightlogs.xml` **in its own installation directory**, never the repo
copy. When the GUID is absent there the import does NOT fail: it falls
back and DROPS the columns that format defined, exit code 0.

Measured 2026-08-16: `grep -c B438A617 "<install>/flightlogs.xml"` = **0**.
Our first ten columns coincide with stock `{97F08A22}`, so position and raw
yaw/pitch/roll still landed and nothing looked wrong, while **columns
10-12 (YawAccuracy, PitchAccuracy, RollAccuracy) were discarded on every
import**, leaving `ifUseOriAcc=true` with nothing to consume. Every H2077 /
H2082 / H2080 align to date ran on unweighted orientation priors.

This is the SECOND occurrence. testing/PRIORS_DISTORTION_TEST_PLAN.md item
1 records the same defect, hand-patched, with the note "verify it survives
app updates". It did not - a RealityScan update reverted the file. A
hand-run repair step is a fix with a half-life.

FIXED, permanently: `modules/flightlog_format.py` asserts the configured
GUID is registered in the INSTALL **before every import**, and SELF-HEALS
by merging the repo's formats when it is not. Verified by reverting the
install to stock and watching the guard detect, install and re-verify.
Checking after an import cannot detect this, so it is checked before.

RELATED FACT, and it retires the sidecars: the CSV flight-log reader's
variable vocabulary is far wider than its shipped example formats suggest.
Per `Help/en-US/tools/defineimportformat.htm` it also accepts
**FocalLength, PrincipalU, PrincipalV, Skew, AspectRatio,
RadialDistortion1-4, TangentialDistortion1-2** - i.e. a full per-image
PRIOR CALIBRATION. New 14-column format `{D1F2A3B4-...}` adds FocalLength
at index 13, sourced per camera from cameras.json. There is no CLI command
that sets focal length (only `-setPriorCalibrationGroup` and
`-setPriorLensGroup` exist), and the WCA units publish no EXIF focal tag,
so before this the focal prior reached RealityScan by NO route at all once
sidecars were removed.

Registration EXPORT is customisable the same way (`calibration.xml`,
`Help/.../defineexportformat.htm`). `-exportRegistration` runs against the
SELECTED component, so `$ExportCameras` enumerates that component's members
in one non-destructive pass, written to the OUTPUT tree - which is what
finally makes the XMP identity harvest unnecessary.

Two traps found while implementing:
- `&tab;` is not a predefined XML entity, so a strict parser rejects both
  files. The first draft SWALLOWED that ParseError and returned an empty
  set, which reports a correctly installed format as missing.
- An ElementTree round-trip reindents the whole stock file and rewrites
  `&tab;` as `&#9;`. The installer splices at TEXT level instead.

## [NA168] 2026-08-15 - Settings contract: the params XML is authoritative for what it names

RealityScan serializes part of its own Alignment Settings dialog under
OBFUSCATED numeric ids - `s235l`, `s236l`, `s237l`, `s251l`-`s254l` -
instead of readable `sfm*` names. AlignZone's applier filtered on
`findstr /b /c:"sfm" /c:"lis"`, so those 7 were silently skipped: **28 of
35 entries applied**, the other 7 inheriting whatever the instance held,
while the file header promised settings "never from instance defaults".

Owner contract (2026-08-15): **settings named in the XML take priority and
are ALL applied; settings it does not name are explicitly UNDEFINED** and
inherit the instance. The old promise was never achievable anyway - the
file names 35 settings, not RealityScan's whole namespace.

Two traps found while implementing it:

- **Never gate on token 1.** The obvious fix is to check that a line is an
  `entry` line, but token 1 is `  (entry key=` and cmd reads that angle
  bracket as a REDIRECTION operator: every `echo %%P| findstr` becomes a
  hunt for a file named `entry`. Measured result: "The system cannot find
  the file specified" x35 and TOTAL=0 - all 35 settings lost, worse than
  the bug being fixed. Gate on the KEY (token 2) instead, requiring it to
  start with a letter: that admits every real setting and rejects the
  `(Configuration id="{GUID}")` header, whose quoted token is brace-led.
- **Angle brackets in `echo` inside .bat** break the same way in error
  messages - an `echo` describing the XML entry format silently redirected.

`app*` keys now FAIL CLOSED (`:appGlobalKey`) rather than being skipped:
they are application-wide, persist into the user's own GUI session, and
need per-instance approval. `appIncSubdirs` is set deliberately in the
workflow, not through the params file. Verified by running the parse
standalone against the real XML: 35 of 35, GUID rejected. 484 tests pass.

## [NA168] 2026-08-14 - RETRACTED: "Division registers ZERO on rectilinear imagery"

**This entry previously reported a controlled A/B showing Division at 0
cameras against Brown3 at 1,925. THE TEST WAS CONFOUNDED. Do not cite it.**

The Division run was given a COPY of a batch tree taken AFTER a full
align + identity-harvest cycle, so it carried 7,694 inherited calibration
sidecars the Brown3 run had left behind, plus whatever else that cycle
wrote. The distortion model was not the only variable, so the comparison
establishes nothing about Division.

Two further reasons the same measurement was unsound: the image set at the
time was ~50% thumbnails (see the thumbnail entry below), and nothing
verified sidecar currency before either run.

Owner position, 2026-08-14: **Division is universal**; Brown3 is somewhat
better for rectilinear, but Division is what the shipped
`AlignmentParams.xml` uses and what the pipeline should run. Follow the
code's logic. A clean A/B - fresh batch, no inherited sidecars, no
thumbnails - has not been done; until it is, there is NO evidence here
either way.

What DOES survive from that work: H2082's registration ceiling is set by
its transect geometry, not by the distortion model (see the transect
entry), and the components that do form are metrically sound.

## [NA168] 2026-08-14 - Division is the wrong global distortion model for rectilinear rigs

`Metadata/AlignmentParams.xml` carries `sfmDistortionModel = Division`,
commented as a global fallback because "the real distortion model is
per-camera via XMP sidecars". But `batch_xmp_priors` DEFAULTS TO FALSE, so
on a normal run no sidecar states a model and every camera aligns as
FISHEYE. For NA168 both photogrammetry cameras are rectilinear (cinema and
the Sony are brown3), so the H2077/H2082 aligns ran fisheye-on-rectilinear.
Worked around per-run with `RS_ALIGN_PARAMS` pointing at a Brown3 variant
rather than editing the canonical file, which the WCA fisheye line still
depends on. The real fix is for the global to follow the rig actually
present - open.

## [NA168] 2026-08-14 - the survey imagery is H2077's, not H2082's

NA168's only photogrammetry-grade stills are
`raw/still_cam/survey_stills`: 340 cinemacam DNG at a **2 s median gap
(p90 also 2 s)**, spanning 2024-11-11 22:16 - 11-12 05:34. That interval
sits inside **H2077** (launch 11-11T19:17, recovery 11-12T10:54), not
H2082. The folder is flat and undived, which is why it reads as generic.

H2082's own stills are documentation, not survey: `still_cam/H2082` is
103 frames at a 35 s median and **616 s p90** gap, and `still_cam_sony/
H2082` is 306 frames across a 21 h dive. A first alignment attempt on
H2082 (93 dualHD highlights + 306 Sony, CLAHE 2.0/8x8, loose 10/1/15
priors) registered **0 cameras and produced 0 components** - consecutive
frames are ~29 m apart at p90 over a 1254 x 2511 m box, so they share no
visual field. That is a property of the imagery, not a pipeline fault.

`processed/capture_highlights` (94 frames for H2082) is a curated subset
of `processed/capture_pngs` (3,616 in-window frames, burst cadence);
neither is usable here anyway - the dualHD grab is Unreal-only material
by owner direction (2026-08-14), and its cam1/cam2 channels share one
1920x1080 footprint, so they could not be separated by sensor size.

Naming that matters: `still_cam` IS the cinemacam - its
`C007C6418_<UTC14>.DNG` names already match the `^c\d+c` family pattern
and resolve to calibration group 3 with no registry change. The Sony is a
separate body, ILCE-7M3 with an `E 20mm F2.8 F050`; focal 20.0 mm is read
from the EXIF sub-IFD rather than assumed.

## [NA168] 2026-08-14 - capture_pngs carries a thumbnails/ subdir under the SAME filenames

`processed/capture_pngs/<date>/` has a `thumbnails/` subdirectory holding a
**350x197 copy of every frame under an identical filename**. Any recursive
glob (`**/*.png`) therefore returns TWO files per timestamp, and half the
staged set is 30x too small to match features against full-size imagery.

Measured on H2082: 3,506 staged "frames" were **1,991 thumbnails + 1,753
real**, and the zeuss camera registered at **4.4%** as a direct result.
Nothing downstream notices - they are valid PNGs, with valid parseable
timestamps, that resolve to the correct camera family. The only tell is
image dimensions.

Same trap applies to `dive_reports/<DIVE>/images/thumbnails` and
`samples/<id>/vidcaps/thumbnails`. ALWAYS exclude a `thumbnails` path
component when staging, and assert a single image dimension per camera
afterwards - a dimension census is the cheap check that catches this.

CAUTION: this invalidates any registration-rate comparison made against
H2082 before 2026-08-14, including the "dropping the low-res camera hurt"
entry below, which was measured on the contaminated set.

## [NA168] 2026-08-14 - frames must be gated to ON BOTTOM, not launch-recovery

Video-derived frames outside `[On Bottom Time, Off Bottom Time]` are
descent and ascent - open water, no seafloor, nothing to match, and they
pull the zone clustering toward a track that has no imagery worth aligning.

Use the dive summary's On/Off Bottom columns, the SAME window and source
`ROVDataConcat/processors/process_dat.filter_vfr_data` uses to gate DVL
positions, so imagery and nav agree on what counts as the dive. For H2082
that is 20:00:32 -> 16:33:34 against a 19:04:56 -> 17:24:44
launch-recovery: ~56 min of descent and ~51 min of ascent trimmed.

Gate at the VIDEO level first, not just the frame level: 6 of H2082's 90
ProRes files fall entirely outside the window, and skipping them avoids
~220 GB of copying and ~40 min of extraction before a single frame is
written.

## [NA168] 2026-08-14 - the RealityScan cache reached 1.2 TB and nearly stopped the box

`%LOCALAPPDATA%\Temp\RealityScan` grew to **1,227 GB across 133,804 files,
flat in one directory** - no per-session subfolders, so age is the only way
to tell live cache from dead. Free space had fallen to 182 GB with a 39 GB
ProRes staging pipeline and an alignment both writing.

Deleting entries older than 24 h freed **562 GB with 0 files in use**, so
the running align was untouched. The project must be SAVED before clearing
cache younger than that. Bucket by `LastWriteTime` before deleting anything
- a wholesale clear during a live align destroys it.

## [NA168] 2026-08-14 - dropping the low-res camera HURT registration (negative result)

Intuition said the 1920x1080 dualHD H.264 grabs were polluting a solve
built on 5760x3240 stills. Measured, they were not - they were bridging.

H2082, same imagery, same settings, only the camera set differs:

| run | cinema registered | of | rate |
|---|---|---|---|
| cinema + zeuss + sony (6,656 imgs) | 1,759 | 2,844 | **61.8%** |
| cinema ONLY (2,844 imgs)           | 1,613 | 2,844 | **56.7%** |

The zeuss frames themselves registered at only 4.4% (154/3,506) and sony
at 3.9% (12/306) - so by their own numbers they look like dead weight -
yet REMOVING them cost the cinema camera 5 points. They supply
intermediate views between the high-res bursts. Do not prune a camera on
its own registration rate alone.

## [NA168] 2026-08-14 - H2082 is a TRANSECT; it cannot yield one model

H2082's survey is 3 s bursts strung along a line, not an area block. The
component structure says so directly: 15 components over roughly
100 x 350 m, each only 5-35 m wide, and merge_zones partitions those 15
into **13 spatial clusters** - i.e. almost nothing overlaps anything.
merge_zones' own words on the one cluster with neighbours: "shared-image
graph does not span the subset - align-only rungs; a merge rung could
only rigid-glue here".

The metric-scale oracle agrees: **10 of 13 components FAIL** the
0.90-1.10 gate (observed 0.79-1.17, and one component at 0.000). Weak
geometry, not a settings problem.

Consequence: H2082 yields a SET of disjoint patches, largest 409 cameras.
Reprocessing will not change that; only a different survey pattern would.
Compare H2077, an actual area survey: 92.4% into ONE 284-camera
component.

BUT the fragmentation is NOT the same as bad geometry, and the scale
oracle separates the two cleanly. The three largest components PASS:
zone_2_c0 409 cams at **scale 0.991, IQR width 0.040** (excellent),
c2 163 cams at 1.033, c3 144 cams at 0.965 - 716 cameras of metrically
sound reconstruction. The 10 failures are the small scattered fragments
(0.485-1.166, one degenerate at 0.000), which is exactly the expected
shape. So H2082's deliverable is three sound patches, not one site model
and not a write-off. Do not read "13 clusters" as "the dive is unusable".

## [NA168] 2026-08-14 - there is NO CLI command for a per-camera distortion model

Searched the complete `set*` command list in Epic's own CLI reference. The
only per-selection calibration commands are:

    setPriorCalibrationGroup    setPriorLensGroup
    setConstantCalibrationGroups    setCalibrationGroupByExif

All four set GROUPING. `sfmDistortionModel` (Division | Brown3 | Brown4 |
Brown3WithTangential2 | Brown4WithTangential2 | KplusBrown3WithTangential2
| KplusBrown4WithTangential2) is a GLOBAL `sfm*` alignment key - one value
for the whole scene.

Consequence, and it NARROWS the supersession entry below: the CLI replaces
sidecars for SEPARATING cameras, but **not** for stating a per-camera
distortion model. On a MIXED rig - NA168 H2080 has fisheye upper
(division) firing alongside rectilinear cinema and zeuss (brown3) - one
global model is wrong for one of them, and the XMP `Camera:DistortionModel`
entry remains the only mechanism that can say otherwise.

Options for a mixed rig, none free: keep sidecars for the model only;
align fisheye and rectilinear as separate zones and merge; or accept one
global model and let the mismatched cameras self-calibrate within their
own lens group. Unresolved - do not assume the sidecar-free path covers
this case.

## [NA168] 2026-08-14 - the 45 deg down-look was on the WRONG camera

Owner, 2026-08-14: "upper is 45 degrees down, cinema and mid are pointed
directly forward ... it's how they were loaded on this cruise and NA165."

The registry had `wca_cinema` at **pitch 45** and `wca_starboard` (the
upper) at **mount=None, never measured** - the tilt recorded against the
camera that does not have it, and absent from the one that does.
`camera_registry`'s own docstring repeated the error ("the same Cinema
unit sits ... 45 deg under WCA names").

Fixed: `wca_cinema` -> pitch 0, new `wca_upper` family (`^u\d+c`, the
`U###C` WCA still prefix) -> starboard camera at pitch 45. `wca_port`
(mid) already read 0 and was right. Lever arms untouched - those are the
VALIDATED figures and were not in question.

BLAST RADIUS: the NA156 H2023/H2024 WCA line was solved with cinema at 45.
The owner vouched for NA168 and NA165 only. If that line is reprocessed,
give it a cruise-scoped family rather than moving the row back.

## [NA168] 2026-08-14 - flight log must be imported AFTER the sfm settings

Owner sequence: load images -> select by camera pattern -> set
priors/params -> load flight log for geo data. AlignZone.bat had
`-importFlightLog` BEFORE the AlignmentParams `-set` loop, so the
georeferencing priors were taken in while `sfmEnableCameraPrior`,
`sfmCameraPriorWeight` and `sfmCameraPriorAccuracy*` still held whatever
the instance last had - the very keys governing how those priors are
weighted. Reordered.

## [NA168] 2026-08-14 - XMP sidecars are NOT the only way to group cameras

**SUPERSEDES** the line below reading "XMP calibration sidecars are the
ONLY way to separate EXIF-identical cameras". RealityScan 2.2 ships
`-setPriorCalibrationGroup <n>` and `-setPriorLensGroup <n>`, which set
exactly the two groups the sidecar carried, against whatever
`-selectImage <regexp>` has selected - and the registry already stores a
per-family filename regex. Also present: `-setConstantCalibrationGroups`,
`-removeCalibrationGroups`, `-setCalibrationGroupByExif`. Discovered by
reading Epic's own "List of All CLI Commands" page while scoping the
sidecar removal; the claim had never been re-checked against 2.2 docs.
Implemented in `modules/prior_groups.py`. NOT yet verified against a live
instance - the H2082 production run below still used the legacy path.

## [NA168] 2026-08-14 - component identity without the destructive harvest

`-exportLatestComponents <dir>` writes every component >= the
`setMinComponentSize` gate as its own `.rsalign`, so the component SET is
knowable without deleting anything; `-selectComponent` +
`-exportRegistration` then reads each component's membership directly
instead of inferring it by successive difference of XMP stem harvests.
This removes the mechanism that stripped 796 of 4,540 zone_1 images
(17.5%) of their calibration priors. Implemented in `AlignZone.bat`
behind the default path, old harvest kept at `RS_LEGACY_XMP_IDENTITY=1`.
CAVEAT: `build_component_manifests` still reads `identity_r<K>`, so the
legacy flag remains REQUIRED for a full run until that is ported. RETRACTED 2026-09-02, and this
is the useful part: the claim that `-exportRegistration`'s params XML "is
not hand-authorable and must be exported once from RealityScan's Export
Registration dialog" is WRONG, and it was wrong because of a bad probe.
The keys were searched for as ASCII in RealityScan.exe; the exe stores them
as **UTF-16LE**. Control test, four keys KNOWN to be valid
(`gpsLogFileFormat`, `xmpMerge`, `MvsExportScaleZ`,
`reprojectionTool_normal`): all four absent as ASCII, all four present as
UTF-16LE. So the original probe could not have succeeded whatever the
answer was, and "not documented well enough" was an artefact of the search,
not a fact about RealityScan. Re-probed as UTF-16LE, the namespace is
`calex*` (CALibration EXport), ~39 keys, including the two that matter -
`calexFileFormatId` and `calexFileFormat`, the exact structural analogue of
`gpsLogFileFormat`. The exe also carries "Unrecognized calibration export
format '$(fileFormat)'.", confirming GUID resolution against
`calibration.xml` exactly as flightlogs.xml works. Both RUMI GUIDs are
already installed ({E7C3B1A9-4D2F-4A6E-8B15-3C7D9E2F0A48} membership +
per-camera prior readback, and ...A49 membership only). The repo had
already hand-authored the HARDER half in `calibration.xml`; only the
one-line params file naming the format was missing:

    <Configuration><entry key="calexFileFormatId"
      value="{E7C3B1A9-4D2F-4A6E-8B15-3C7D9E2F0A48}"/></Configuration>

GENERAL LESSON, worth more than the specific key: a negative result from a
probe is worthless until the probe is shown to be capable of a positive.
Run the control. This one belief blocked the merge stage on a whole dive
and sent an operator to a GUI they never needed to open.
DO NOT simply ship the file and delete the fallback: RealityScan's params
files fall back SILENTLY rather than erroring - that is exactly how
orientation accuracies were lost on every flight-log import before
2026-08-16 - so exit code 0 does not prove the intended format was used.
Gate on CONTENT: assert the CSV exists and its first line matches
`#cameras <N>`. Turning today's loud, correctly-located failure into a
silent success would be a worse bug than the one being fixed.

## [NA168] 2026-08-14 - H2082 Sony stillcam clock runs on Palau local time

The Sony ILCE-7M3 stills in `raw/still_cam_sony/H2082` carry EXIF
`DateTime` on **UTC+9**, not UTC. Correcting by **-9 h** is what makes
them georeferenceable at all; geoall reads time from the FILENAME, so the
staging step bakes the corrected stamp in. Established three ways, because
the dive-window test alone could not discriminate (offsets -6 h through
-10 h all put 306/306 frames inside launch-recovery):
1. cross-correlation against the UTC-named dualHD frames peaks at -9 h
   (100 Sony frames within +/-120 s of a dualHD frame; next best 87);
2. -9 h aligns the two cameras' FIRST frames to 41 s - every other offset
   is out by an hour or more;
3. NA168 sits at ~130.8 E, and Palau is UTC+9.
Discovered when 260/306 frames fell inside the dive window and 46 did
not - a partial fit, which is the signature of a clock offset rather than
a data problem. A naive as-is import would have silently georeferenced
those 46 frames against the wrong nav.

## [NA168] 2026-08-14 - H2082 is UTM zone 52N, not 53N

H2082 works at 4.68 N, 130.77 E - **zone 52N, EPSG:32652** - and the whole
79,457-row track stays in one zone (no crossings). Worth recording because
the neighbouring H2077 site is at 7.56 N, 132.80 E, which IS zone 53N:
taking "the NA168 zone" from another dive's summary puts the whole model
~350 km east. geoall derives the zone from the nav itself and tags the
flight-log filename, which is the only thing downstream reads.

## [ON2026] 2026-08-08 - calibration-sidecar hygiene collision (test cell)

Per-eye APPROXIMATE calibration sidecars (manufacturer resized-corrected
values; groups L=0/R=1) on a zone_1 copy collapsed registration to 44.8%
(1,623/3,626) with meter-scale prior residuals - but NOT because
calibration priors are wrong: camera_registry's sidecar hygiene
(sanitize/harvest + ensure_calibration_sidecars) assumes it owns every
image-adjacent .xmp, swept the hand-placed calibration files into the
identity harvest, and could not regenerate them (VOYIS is not a registry
family): '1623 image(s) of unknown camera type left without a
calibration sidecar'. While engaged, the priors steered solved focals to
within 0.005-0.013 of the manufacturer 24.2345 (closer than
self-calibration). Discovered by the owner-directed parallel test cell;
verdict + numbers in M:\ON2026_run2\_agent\calib_verdict.json.
FOLLOW-UP: register the VOYIS family (calibration content from
modules/cameras.json on2026_voyis) so hygiene regenerates rather than
destroys, then re-test on a quiet instance. Production run2 stays
sidecar-free (95-99% registration, consistent).

## RealityScan 2.2 CLI behavior

- **addFolder does NOT recurse by default in this build** — zone_1/zone_2
  aligns added "0 layer images" and every flight-log row then failed
  err:18002. Discovered: live H2023 run failed in 25 s; RealityScan.log
  snapshot showed `Added 0 layer images`. Fix: `appIncSubdirs=true`
  before every addFolder. [H2023] (2026-07-23)
  - Nuance: an earlier NA167 zone_13 run DID import camera subfolders
    into one scene via -addFolder [NA167 #5] — that run had
    appIncSubdirs set by the fixed workflow; the flag, not the build,
    is the variable.
- **-align on instance defaults is a real hazard** — AlignImagesFromFolder
  never applied AlignmentParams.xml; only AlignZonesSequentially did.
  Discovered: code reading during settings evaluation. Fix: every
  workflow applies the sfm*/lis* keys; policy "never align on instance
  defaults". [H2023] (2026-07-23)
- **cmd splits unquoted `;` `,` `=` into separate .bat arguments**, and
  Python subprocess only quotes on whitespace — `key=value` settings
  arrived split, RealityScan.log showed `Parsing setting key=value ...
  failed [err:7155]`, meaning **no flag cell had applied its flags** and
  the parse errors aborted workflows via the errors marker. Lists now
  cross as files, settings as `key:value`. [NA167 #15] (2026-07-23)
- **-align takes no parameters in 2.x** — `-align "%AlignmentParams%"`
  is not supported (allcommands.htm + online docs); settings must be
  applied via delegated `-set` commands before a plain `-align`.
  [H2023, first-machine validation] (2026-07-21)
- **-selectAllComponents does not exist in RealityScan 2.2** — fails
  0x82000060; only selectComponent / selectMaximalComponent (+
  selectComponentWithLeastReprojectionError) exist. The dead command
  had lived unnoticed in AlignZonesSequentially.bat. [NA167 #13]
  (2026-07-23)
- **exportLatestComponents exports ALL components of the last alignment**
  (gated by setMinComponentSize) — the old maximal-only export was
  unnecessary loss. Discovered: allcommands.htm sweep. [H2023] (2026-07-23)
- **-setMinComponentSize is deprecated in 2.2** ("will be removed in the
  next release") but still required — without it components under the
  default threshold 5 are silently excluded from selection/export.
  Discovered: warning line in a per-cell RealityScan.log snapshot.
  [NA167 #22] (2026-07-24)
- **-setFeatureSource 0|1|2 and -selectImage ARE CLI** — the
  merge feature-source trio was wrongly believed GUI-only. Discovered:
  allcommands.htm "Commands for Selected Images" section. [H2023]
  (2026-07-23)
- **selectImage matches LITERAL FULL PATHS ONLY in this build** — bare
  regexp, dot-star-wrapped, glob, and regexp with explicit 'set'
  modifier ALL silently select nothing; a literal full path selects
  exactly its image. Selection composition = per-image literal
  selectImage union loop (~0.1–0.3 s per image — budget minutes for
  thousand-image sets). The Help's "imagePath|regexp" wording does not
  match observed 2.2 behavior — forum-mining follow-up open.
  Discovered: bisection probes U-SEL2 through U-SEL8. [H2023, U1/U19/U2]
  (2026-07-23)
- **-editInputSelection is the master per-image CLI control** (local
  Help tutorials/editselectioncommand.htm): on the current image
  selection it sets enable-alignment (inpEnabled), features source
  (aligFeaturesMode 0|1|2), enable meshing/texturing, texture weight,
  masking mode, per-image PRIOR POSE (inpPose 0–3, translation/rotation,
  accuracies, locked-pose groups) AND full calibration/lens priors
  (inpCalibrationGroup, inpCalibration Unknown/Approximate/Fixed,
  inpFocal, principal point, inpDistortionModel 0–5, coefficients).
  `"inpEnabled=false"` works as a single quoted key=value arg, and
  -align honors enable/disable exactly. [H2023] (2026-07-23)
- **XMP export naming: the COMMAND determines it, not the scene** —
  `-exportXMP` writes STEM-named sidecars; `-exportXMPForSelectedComponent`
  writes ORDINAL sidecars (00000.xmp, …) in every observed context.
  Four consistent datapoints; an earlier session-based hypothesis was
  WRONG and is SUPERSEDED. Consequence: per-component membership is
  derived by SUCCESSIVE DIFFERENCE of `-exportXMP` stem harvests as
  components are deleted (AlignZone.bat identity loop). [H2023, B10
  final form] (2026-07-23)
- **Flight-log import leaves the matched images ACTIVELY SELECTED**, and
  selection-driven exports under -silent then export nothing
  ("Export Selection" dialog auto-answered; XMP export completed in
  0.057 s vs 20.5 s). Fix: -deselectAllImages before exports. [H2023]
  (2026-07-23)
- **-importFlightLog reports a failed process (err:18002, 0x820000FF)
  when the log references images not in the scene** — the trajectory
  itself imports fine. Filter the flight log to images present when
  aligning subsets. [H2023, first-machine validation] (2026-07-21)
- **-importComponent of a relocated .rsalign hangs forever** (#timeout
  state, no error; observed 6 h). In-place imports: ~2 s per 0.7 GB.
  Import components from their original export paths — `.complist`
  workflow input exists for exactly this. [NA167 #11] (2026-07-23)
- **The errors marker carries only ErrorWriter's numeric result code**,
  never the err:NNNN text (that is only in %LOCALAPPDATA%\Temp\
  RealityScan.log, truncated each boot). Tolerant handlers must match
  codes (2181038335 = 0x820000FF warning-class; 0x80070057 E_INVALIDARG
  from emptied-scene select paths). [H2023] (2026-07-23)
- **0x8000FFFF is generic ("unexpected program state")** — broken -set
  args and the zone_14 align failure emitted the identical code; and
  RealityScan.log is truncated on every instance boot, so post-failure
  snapshots lose the race to the next boot. Log copies must happen
  inside the driver immediately after the failing call returns.
  [NA167 #16] (2026-07-23)
- **-getStatus says "gone" before the process releases marker-file
  handles** — the next workflow's marker clear raced the teardown;
  60 s per-file retry added. [NA167 #14] (2026-07-23)
- **Process result code 1 is benign in practice** — routine successful
  operations (e.g. -addFolder) report result 1 through the trigger;
  real failures report distinct codes. Whitelist of 0/1 kept. [H2023,
  first-machine validation] (2026-07-21)
- **RealityScan 2.2 emits periodic internal heartbeat processes through
  the same appProcessExecCmd trigger** — "the results log grew" does not
  mean "our command finished"; completion = delegate → grace → double
  -waitCompleted. [H2023, first-machine validation] (2026-07-21)
- **Check Integrity / Check Topology have no CLI commands** — their fix
  action maps to -cleanModel + -closeHoles. [H2023] (2026-07-23)
- **-removeSelectedTriangles removes the SELECTED set** (= Filter
  Selection tool); -selectLargeTrianglesRel threshold is multiples of
  average edge length, not pixels. [H2023] (2026-07-23)
- **-deleteSelectedComponent, -deleteComponent <idx>, and
  -deleteAllComponents all exist** in this build (allcommands.htm sweep).
  [H2023] (2026-07-23)
- **selectMaximalComponent / renameSelectedComponent /
  deleteSelectedComponent silently no-op on an empty scene** (no errors
  marker) — loop terminals must be file-existence checks, not error
  checks. [H2023] (2026-07-23)
- **quit-without-save leaves the .rsproj bundle byte-stable** across
  load/delete/export cycles (hash-verified twice); rename →
  exportSelectedComponentDir writes <newname>.rsalign. [H2023, U15/U16]
  (2026-07-23)
- **-exportRegistration without a params XML blocks forever headless** —
  avoid until a params file saved from the GUI dialog exists. [H2023]
  (2026-07-21)
- **#timeout progress lines defeat line-change stall detection** (every
  tick differs, so a hang counts as activity) — AND #timeout does NOT
  always mean hung: heavy align phases legitimately freeze the progress
  fraction 20+ min (40 #timeout lines in a successful 94.6% run). The
  pathological signature is #timeout from fraction 0.00 with ever-growing
  ETA. Policy: stall-warn on #timeout (2 h), never auto-kill an align on
  it. [NA167 #12, #28] (2026-07-23/24)

## Alignment behavior & settings

- **Settings for the WCA rig class** (full rationale:
  docs/settings-evaluation-2026-07.md §4): sfmEnableCameraPrior=true
  (IS the GUI "use camera priors for georeferencing"), prior weight
  10.0, sfmDistortionModel Brown3 global fallback with REAL models per
  camera via XMP (fisheye=division, rectilinear=brown3, post-merge
  upgrade path Brown4WithTangential2), sfmDetectorSensitivity Ultra,
  sfmImagesOverlap Low→Medium, sfmForceComponentRematch=false and
  sfmMergeGeoreferencedComponents=false for pass-1 zone aligns,
  appIncSubdirs=true always. [H2023] (2026-07-23)
- **SUPERSEDED (2026-08-14, see the [NA168] entry at the top): XMP
  calibration sidecars are the ONLY way to separate EXIF-identical
  cameras** — the PREMISE holds (WCA rendered JPGs are EXIF-identical
  across cameras: Z CAM E2-F6, no focal tag, one calibration/lens group
  per PHYSICAL camera), but "only way" does not: RealityScan 2.2's
  `-setPriorCalibrationGroup` / `-setPriorLensGroup` set the same groups
  in-session, with no file written beside the images.
  Old batcher values (camlower "12 mm fisheye"; actually rectilinear
  17 mm) were wrong and plausibly explain NA167's "priors hurt" A/B.
  [H2023] (2026-07-23)
- **XMP calibration priors were never loaded in any historical run** —
  written as `image.jpg.xmp`; RealityScan only reads `image.xmp`.
  Discovered by an arithmetic anomaly in sidecar counts after aligning
  zone_13. [NA167 #3] (2026-07-22)
- **The old prior CONTENT itself hurt registration (96.3% → 89.6% on
  Zeuss)** — A/B on zone_13 with priors absent vs promoted. Generation
  is opt-in until corrected per-camera values are re-validated per rig.
  [NA167 #4] (2026-07-22)
- **Extracted frames were timestamped one output interval early** (60 s
  at 1 fpm) — frame seek and timestamp source used different frame
  indices; confirmed with a synthetic per-frame-gray video. Any dataset
  extracted with the old __extract_video_cv2 carries the offset.
  [NA167 #1] (2026-07-22)
- **UTM zone must be derived per cruise, never hand-edited** —
  FlightLogParams.xml is auto-generated from the zone tag in the
  flight-log filename (NA173 was 57S while the template said 4N; NA167
  computed 53N and round-tripped). [NA167 #6 + H2023] (2026-07-22)
- **Alignment fragmentation is strongly nondeterministic; total
  registration is not** — zone_1 (4,540 images, identical settings,
  sidecars, inputs) aligned to 2 components/4,391 cameras in one run and
  9 components/4,392 in another. Component structure cannot be relied on
  across runs — only manifest-tracked image sets can — and within-zone
  growth/merge is MANDATORY machinery. [H2023] (2026-07-24)
- **Alignment runtime varies ~3× with scene character at equal image
  count** (zone_6 61.6/97.8 min vs zone_4 24.3/20.8 min, both ~1.5k
  frames, same GPU, both run twice) — budget by zone, not image count.
  [NA167 #20] (2026-07-23)
- **zone_14 fails standalone alignment deterministically (4/4) with
  fully clean data** — RealityScan internal error MSS_STR001 in the
  reconstruction phase (forensic log: testing/results/z14_forensic_rslog.txt);
  data exonerated by full-pixel decode, MD5, Laplacian, nav checks.
  Its images align FINE inside a larger scene (B grew through it at
  94.6%). Production rule: when a zone fails alignment solo, grow it
  from an aligned neighbor — don't retry solo. Reportable to Epic with
  the captured log. [NA167 #17, #18, #27] (2026-07-23/24)
- **Align output is never pose-stable** — a free re-align moved ALL 118
  cameras of a solved smoke scene and can drop 1–2 marginal ones.
  [H2023, U18 bonus] (2026-07-23)
- **Pose-locking is unusable as a growth anchor** — editInputSelection
  inpPose=3 takes effect but -align then refuses: "prior set to 'Exact'
  mode must be all aligned in a single run. Incremental adding is not
  supported." Checkpoint/rollback stays the primary never-shrink
  mechanism. [H2023, U18 FAIL] (2026-07-23)

## Merge & component growth

### Mechanism (reconciled 2026-07-24)

- **[RECON] Shared cameras are the ONLY merge mechanism verified to work
  headless.** NA167 D-cell isolation: zero-shared-camera pairs NEVER
  fuse — under -mergeComponents or -align-as-merge, georef flag on or
  off, rematch on or off, duplicate-path or shared-path form — and the
  non-merge is always SILENT (workflow exits success; the "merged"
  export is just the biggest input). With shared cameras,
  -mergeComponents FUSES: D6 split-zone fixture (two zone_6 halves
  sharing 390 images, aligned solo to 749 + 342 cams) merged in 56 min
  of real reconstruction ending "Finalizing 1 component". Verify EVERY
  merge by pose-XMP camera census, never exit status. [NA167 #23–26,
  #30, #31] (2026-07-24)
- **[RECON] Camera identity is (at minimum) path identity** — zones
  built as per-zone COPIES of overlap images (different paths) provide
  no shared-camera identity for merging; zones must reference a common
  image pool (imagelists or same on-disk paths). This makes the
  batcher's duplicate-copy output a production defect for the merge
  stage (change queued). [NA167, MERGE_STRATEGY_REPORT] (2026-07-24)
- **[RECON] OPEN CONTRADICTION (test cell D7, testing/MERGE_TEST_PLAN.md):
  the H2023/NA156 line observed apparent fusion WITHOUT path identity,
  twice** — smoke: mini_a (118) + mini_b (62), 40 overlap images
  duplicated at different paths, merge_zones.py produced one 180-camera
  component in 66 s; production H2023: 5 duplicate-path components
  fused to a 3,860-camera maximal in 31 min. NA167 D1/D2 say the georef
  flag never does this. Candidate discriminator: merge_zones.py imports
  the union flight log + CRS into the merge scene and runs `-update` —
  the D-cells never gave the merge scene its own constraints. Suspicion:
  180 = 118 + 62 exactly (no dedup of the 40 duplicated images), which
  is consistent with rigid side-by-side PLACEMENT rather than identity
  fusion — seam quality unverified. Until D7 runs, treat georef-based
  merging as UNPROVEN and duplicate-path "fusions" as suspect placements.
  (2026-07-24)
- **[RECON] "Merge Components is rigid best-fit" needs qualification.**
  The Epic staff claim (2021, pre-rename, outside the 4-year trust
  window) says no re-optimization / no repositioning / no new images.
  Empirically: with shared cameras -mergeComponents runs ~56 min of
  visible "merge reconstruction" and can finalize different component
  counts [NA167 #30–31]; and H2023 zone_1's final census read +37
  cameras vs the manifest baseline after a rigid-merge stage was the
  only accepted mutation (attribution unresolved — merge effect vs
  census-mapping nuance). What stands: merge cannot shrink and cannot
  register orphans. What is UNVERIFIED: "no re-optimization" in the
  current build. (2026-07-24)
- **featureSource is consumed by ALIGN, not Merge Components**: 0 =
  merge using overlaps (images COMMON to components — NOTE per the
  identity finding this means shared-PATH images, not duplicate
  copies), 1 = component features (existing tie points only), 2 = all
  image features (slow, small counts). Discovered: components.htm
  "Features source" prose. [H2023, caveat added at RECON] (2026-07-23)
- **Align is the actual merge/growth engine**: re-runs use "special
  algorithms designed for merging components", are cheap (cached
  features), "try a different strategy" on repetition; after
  georeferencing, align hunts additional cross-component tie points.
  Discovered: mergecomponents*.htm tutorials + staff answer. — BUT
  align-as-merge ALSO requires shared cameras across components
  [NA167 D3]. [H2023 + RECON caveat] (2026-07-23/24)
- **Align can SHRINK components** (re-optimization drops marginal
  cameras) — "grow, never shrink" must be enforced by checkpoint/
  rollback, not assumed. Observed: H2023 3,860 → 3,855; zone_1 c7 pass
  lost 51 previously-registered images. [H2023] (2026-07-23/24)
- **A merged component is NOT georeferenced unless the merge scene holds
  constraints** — imported components' own georeferencing does not carry
  into the new component. Fix: union flight log + CRS params into the
  merge scene, then `-update`. Discovered: owner GUI inspection
  ("showstopper") + allcommands.htm + live re-run. [H2023] (2026-07-23)
- **Component reimport does NOT carry non-member images** — orphans are
  absent from a components-only project and carry no trajectory until
  the flight log is imported. Checkpoint/rollback must use .rsproj file
  copies, not component reimport. [H2023] (2026-07-23)
- **Official fix-and-reimport round trip**: export faulty part →
  fix in spare scene → reimport → align "applies fixes". Components
  tolerate duplicate images by design. [H2023, components.htm] (2026-07-23)

### Strategy results (NA167 zones 6/14/4 matrix + H2023 production)

- **Sequential growth (B) and joint align (C) give identical quality;
  they differ 2.6× in time and 2.7× in memory, opposite winners** —
  B: one component, 3,906/4,131 (94.6%), 444 min, ≤60 GB. C: one
  component, 3,904 (94.5%), 169 min, ~165 GB peak. Joint alignment
  extrapolates to ~700 GB for a 19k-image dive — chunking is mandatory
  at production scale. [NA167 #19] (2026-07-24)
- **Incremental growth is state-sensitive and can DEGRADE existing
  structure** — z6→z14 two-zone grow fragmented to an 870-camera
  maximal (< z6's solo 1,533) while the three-zone B grow through the
  same stages held 3,906. Growth outcomes are not order/subset-
  invariant — verify camera counts after every grow step. [NA167 #29]
  (2026-07-24)
- **Empirical H2023 registration**: zone_1 96.7% (4,391/4,540) first
  run, 4,392 re-run; zone_2 94.3–95.1% (920–928/976); cross-zone merge
  produced a 3,860-camera maximal (83.9% of unique) in 31 min (see
  OPEN CONTRADICTION for mechanism). Registration ceiling is
  unregistrable imagery, not merge mechanics. [H2023] (2026-07-23)
- **Twin components across zones**: the 20% batcher overlap duplicates
  images into both zones; the same strip solved independently can
  fragment into near-identical twins whose residual quality differs
  with solve context. Post--update residuals expose the weak twin. A
  twin with no unique images is discardable by the "never discard
  unique images" rule. Detection/automation: modules/component_analysis.py
  (containment scan, keeper choice, border gating, orphan tracking,
  merge planning; 31-test pytest suite passing). Coverage is checked
  against the UNION of still-kept group members, worst-first. [H2023]
  (2026-07-23)
- **Georef-only rigid fusion** (sfmMergeGeoreferencedComponents +
  merge/-update) was DESIGNED as the last resort placing components
  purely by nav (~1–2 m real accuracy, bakes nav error into seams) —
  but see the OPEN CONTRADICTION: it has never been PROVEN to act
  headless at all. [H2023 design + NA167 negative results] (2026-07-23/24)
- **Growth passes are align-UPDATES that refresh EVERY component** — a
  census after an "isolated" component pass covers the whole zone;
  per-component before/after accounting produced phantom gains. The
  zone-level baseline census drives the invariant, gain, and orphan
  derivation. [H2023] (2026-07-24)
- **Zone_2 growth ground truth**: 928/976 (95.1%), ZERO real gains —
  the 48 orphans are genuinely unregistrable; honest convergence after
  one sweep. Three components remain by design (northern strip has no
  visual ties). [H2023] (2026-07-24)
- **Zone_1 growth ground truth: EVERY re-solve pass shrinks a
  weakly-connected fragment set** — global re-align + all 8 component
  passes rejected and rolled back (c7's pass lost 51 images); final
  4,429/4,540 (97.6%), 148 orphans. The +37 delta vs the 4,392 manifest
  baseline is an OPEN question (rigid merge was the only accepted
  mutation). Implication: for fragmentation like zone_1's, visual
  growth is exhausted immediately; the cross-zone stage is the
  productive path. [H2023] (2026-07-24)
- **Checkpoint/rollback validated in anger** — a growth run killed
  mid-pass was fully recovered by copying the "initial" .rsproj bundle
  checkpoint back over the scene. [H2023] (2026-07-24)
- **In-session successive-difference identity capture VALIDATED end to
  end** (smoke mini_a): align → saves → destructive harvest loop →
  quit-no-save produced .rsalign + manifest (118 members by real
  basename, UTM bbox), census from manifests == original registration,
  zero pose sidecars left beside images. [H2023] (2026-07-23)
- **H2023's feature geography is IN the manifests, and it makes the
  maximal-fraction merge target mathematically unreachable.** Running
  `component_analysis.merge_plan` over the 12 zone manifests
  (`aligned_components`, pure analysis, no RealityScan) resolves three
  spatially disjoint UTM clusters:
  - hull — zone_1 c0/c1/c3/c4/c5/c6/c7/c8 + zone_2 c1, bbox band
    E 594693–594719 / N 2345096–2345160, **3,720 unique images**;
  - bow — zone_2 c0 (686) and its twin zone_1 c2 (672), identical bbox
    E 594653–594668 / N 2345217–2345251, ~60 m NW, **686 images**;
  - west pocket — zone_2 c2, E 594599–594607 / N 2345248–2345256,
    another ~50 m west, **102 images**.
  Hull ∩ bow = **0 shared basenames**, so no merge mechanism (shared
  cameras or content rematch) can ever fuse them. Ceiling on the
  maximal component is therefore 3,720/4,600 = **80.9%**, below both
  `--target` values ever used (0.85 in the `merged` run, 0.83 in
  rs_settings). merge_zones.py must run the full three-attempt ladder
  (~1.7 h) and exit 1 on a CORRECT result. Discovered: manifest
  analysis during 2026-07-24 onboarding; confirms the owner's bow/hull
  statement from the data independently, and quantifies HANDOFF's
  size-based-hazard #2. [H2023] (2026-07-24)
- **The `merged/` run is superseded, not a baseline** — its
  `components_in` are five ordinal `Component N.rsalign` exports with
  an EMPTY twin_plan (it predates manifests). Its three attempts read
  3,860 / 3,855 / 3,855 cameras (83.9%, 83.8%, 83.8%) and it exited
  "no attempt reached the 85% target". Read with the clusters above,
  3,860 is a hull-cluster maximal component, not a shortfall. Do not
  cite it as evidence about merge mechanism. [H2023] (2026-07-24)
- **`-mergeComponents` as a rigid consolidation pass really does
  consolidate: zone_1 went 9 components → 4** (growth pass `merge`,
  38 min, accepted). Discovered: `growth/zone_1/final_components`
  holds four ordinal `Component N (1).rsalign` files against the nine
  manifested pre-growth exports, same 4,392-image union. Supports
  HANDOFF queue item 7 (a zero-camera-gain pass that reduces component
  count still serves the merge stage). [H2023] (2026-07-24)
- **The zone_1 growth +37 census delta most likely = cameras below the
  50-camera export floor, absorbed by the rigid merge** (HYPOTHESIS,
  not yet proven). Both the identity harvest and every census export
  run under `setMinComponentSize 50`, so members of sub-50 components
  are invisible to the census; the only accepted mutation before the
  +37 appeared was the 9→4 consolidation. Cannot be closed from the
  report alone — `try_build_manifests` produced ZERO manifests for the
  post-growth exports (B10 ordinal rule: identity is unharvestable
  outside the original aligning scene), so post-growth membership does
  not exist to diff. Test: re-census the zone_1 scene at
  `setMinComponentSize 1`. [H2023] (2026-07-24)
- **The GrowZone disabled-images bug did NOT reach the zone_1
  authoritative artifact — because every component pass was rolled
  back.** GrowZone.bat component mode disables all images, enables a
  subset, aligns, and falls through to `:save_quit` with no
  re-enable, so each of the eight passes saved a crippled scene; the
  driver then restored the checkpoint each time. Timestamp evidence:
  `zone_1.rsproj` mtime 03:31:57 == the `merge` pass's save; all
  component passes ran 03:31→03:54 and were rolled back; the surviving
  checkpoints are `initial` and `grow_s1_zone_1_c7` (taken before the
  last pass, i.e. the post-merge all-enabled state). The code bug
  stands (HANDOFF queue item 5) — a single ACCEPTED component pass
  would persist it. Confirm in the GUI before trusting the scene.
  [H2023] (2026-07-24)

- **D7 RESOLVED: RealityScan 2.2 fuses components via image CONTENT;
  path identity is NOT required; georef constraints are NOT what
  enabled the NA156 duplicate-path merges.** Probe (testing/probe_d7.py,
  smoke fixture, 2026-07-24): zone_c (78 cams, mini_a-only images) +
  zone_d_c0 (42 cams, mini_b-only images) share ZERO basenames and ZERO
  paths but view the same wreck strip. `-mergeComponents` fused them to
  one 120-camera component (78+42 exact) BOTH without any flight log in
  the merge scene (D7b) AND with union log + -update (D7a) — "Finalizing
  1 component" in both. `-align` + rematch on the 118+62 overlap pair
  fused to 180 without a log (Q9a); the original 66 s merge replicated
  at 180 (D7c). Reconciliation with NA167 D1–D3 (never fused): those
  pairs had zero CONTENT overlap (z6+z4 never see the same seafloor).
  Every fusion observation to date is explained by one rule: **content
  overlap => fusable (either mechanism); no content overlap => no fuse,
  silently, regardless of flags/log**. Consequences: (a) the union-log
  candidate discriminator is refuted — the log is still REQUIRED for
  georeferencing the merged result, but plays no role in fusion;
  (b) queue #9's ladder inversion is unnecessary — merge_first is
  mechanistically sound for duplicate-path zones (and ~25% faster than
  align mode in the probe); (c) bbox border gating is the correct
  candidate filter, since content overlap requires spatial adjacency;
  (d) the H2023 3,860 merge was real content fusion, not co-location —
  seam quality still owner-inspected at the gate. Hook-chain liveness
  self-test PASSED in the same probe (results_RS1.log grew after the
  CRLF normalization). [H2023] (2026-07-24)

- **A merge/align leaves the SOURCE components in the scene alongside
  the fused component.** Smoke E2E of the reworked merge driver
  (2026-07-24): after fusing 78+42, the peel loop read components
  [120, 78, 42] — the fusion PLUS both originals. The legacy
  maximal-only export naturally picked the fused one, which is why
  this went unnoticed. Consequences: (a) any all-components export of
  a merge scene contains residual source copies — consumers must
  attribute, not enumerate (merge_zones.attribute_result: largest-first
  subset matching, residual = count equal to an already-consumed
  input); (b) component COUNT in a merge scene is not "how many
  features" — never use it directly. Discovered: peel harvest counts +
  exact 120=78+42 arithmetic. [H2023] (2026-07-24)
- **Peel-loop terminal state: -selectMaximalComponent on an EMPTY scene
  silently no-ops and the following -renameSelectedComponent fails
  E_INVALIDARG 0x80070057 (2147942487) "in 0 seconds"** — there is no
  CLI query for "how many components remain", so the tolerated rename
  failure IS the loop's exhaustion signal (:run_peelrename, marker
  moved to expected_peelend_<inst>.txt as evidence). Same pattern as
  the tolerated 18002 flight-log import. [H2023] (2026-07-24)

- **Calibration XMP sidecars at align time cut zone_1 fragmentation
  from 9 components to 3** at equal-or-better registration (fresh run
  4,405/4,540 = 97.0% vs production 4,392 = 96.7%; same imagery, same
  box). Discovered: 2026-07-24 fresh end-to-end run — the production
  zones were batched BEFORE the calibration-sidecar work, the fresh
  zones with it. Confirms the camera-registry design decision; details
  docs/FRESH_RUN_2026-07-24.md. [H2023] (2026-07-24)
- **Component fusion can DROP a small number of cameras: hull c0+c1
  (3,026+714=3,740) fused to 3,738 (merge mode) and 3,739 (both
  align-mode rungs)** — a −2/−1/−1 pattern, so the loss is real but
  not a fixed set. Exact-additivity attribution therefore cannot
  assume fusions conserve cameras; the driver's acceptance
  (never-shrink + exact membership) auto-rejected and carried the
  intact inputs forward. Bounded-loss acceptance is an OWNER decision,
  not a driver default. CORRECTED 2026-07-25: an earlier entry said
  "3,738 on all three rungs" — the peel counts are [3738]/[3739]/[3739].
  Follow-up (2026-07-25 ICP over peel poses): merge-mode's confirmed
  drop is C231C1034 (no fused pose within 2 m); the second is masked by
  a ~0.55 m MEDIAN non-rigid deformation of the merged solution vs
  zone_1's own solve — itself a notable fact for seam/residual
  expectations. [H2023] (2026-07-25)
- **Fresh-run end-to-end result (2026-07-24): 4,507/4,598 unique
  images (98.0%) across four feature components** (hull 3,026 + hull
  strip 714 + bow 665 + west pocket 102), assembled georeferenced in
  one project; zone_2 (852 imgs, 11.9% reg) is transit imagery whose
  only aligned part twins the west pocket (twin-dropped, zero loss).
  The feature-aware pipeline (cluster partition → ladder → convergence
  → assembly → evaluation gate) ran end to end unattended. [H2023]
  (2026-07-24)

- **[RECON 2026-07-25] GOVERNING REFRAME (owner-driven): the week's
  pathologies share one upstream cause — the rig's metrology never
  reached the solver.** Until 2026-07-25, every alignment ran with
  position-only priors at 10x-inflated claimed accuracy (10/10/1 m vs
  the rig's real DVL 1 m XY / Paro 0.1 m Z), no orientation priors
  (custom 13-column flight-log format never installed), and the
  fisheye solved through brown3. Re-read under that lens:
  fragmentation (9->3 components from calibration groups alone — a
  partial priors fix — with the residual c0/c1 hull split likely the
  same disease), the merge's 0.55 m median solve-to-solve deformation
  (a DIRECT measurement of under-constraint), the -2/-1 fusion camera
  drops (loose seam cameras), zone_2's 11.9% and the 91 "genuinely
  unregistrable" orphans (concluded under broken priors — transit
  imagery is exactly where nav priors should carry registration), and
  the high residuals the owner observed. Consequence for priorities:
  priors v2 (testing/PRIORS_DISTORTION_TEST_PLAN.md) is the MAIN
  LINE; merge-repair machinery (ladder, attribution, bounded-loss)
  re-evaluates as insurance after re-alignment under real priors.
  Verification-culture lesson recorded: every automated oracle
  measured QUANTITY (census counts, component counts) and none
  measured QUALITY (residuals, prior-vs-solved deviation,
  solve-to-solve deformation) — solve quality was an unnamed
  blindness; the GUI was its only detector. Residual extraction and
  deformation-vs-zone-solve checks are to become standing oracles
  alongside the census. (2026-07-25)
- **[RECON 2026-07-25] SUPERSEDED-RISK flag on NA167 D1/D2** ("georef
  merging never manifested headless"): those cells fed the flag
  components georeferenced from position-only priors with 10 m claimed
  accuracy — the feature's documented premise ("each is georeferenced")
  was arguably never met. Do not treat D1/D2 as final until re-tested
  with priors-v2 components (queued as a PD follow-on cell). The
  content-fusion rule (D7 RESOLVED) stands regardless — it explains
  every observed fusion; what is in doubt is only whether the
  georef-flag path ALSO works when georeferencing is real. (2026-07-25)

- **SUPERSEDED (2026-07-25): "zone_2 is transit imagery whose images
  are genuinely unregistrable."** PD-2b re-aligned the same 852 images
  under Division + orientation priors @15° + real accuracies (1/1/0.1):
  **812/852 registered (95.3%) vs 101/852 (11.9%)** under the old
  config — an 8x improvement from configuration alone, no data change.
  Components [621, 102, 57, 32]; the 621-camera corridor spans the
  hull->bow->pocket connecting extent. Zone_2 is the physical BRIDGE
  between the features, not filler. Every "unregistrable" verdict
  rendered under the pre-2026-07-25 config (including the 91-orphan
  pool and production zone_2's "48 genuinely unregistrable") is
  untrusted until re-tested. Discovered: PD-2b cell, 10.5 min.
  [H2023] (2026-07-25)

- **CRITICAL — THE FRESH-RUN HULL COMPONENTS ARE AT ~1/5 TRUE SCALE;
  THE DELIVERED ASSEMBLY IS METRICALLY INCOHERENT** (2026-07-25).
  Per-component solved-vs-nav pairwise-distance ratio (rotation- and
  translation-invariant), fresh zone_1: **c0 (hull main, 3,026 cams)
  = 0.175** (IQR 0.168–0.186), **c1 (hull strip, 714) = 0.220**,
  c2 (bow, 665) = 1.011. Fresh zone_2 = 0.902, zone_3 = 0.965–0.991.
  So two components holding 82% of the delivered assembly's cameras
  are ~5.7x and ~4.5x SMALLER than reality, while the rest are sound.
  Three independent confirmations:
  1. **Constant across scale bands** — the ratio holds at 0.197 / 0.181
     / 0.185 / 0.179 / 0.174 / 0.174 across 1-2, 2-4, 4-8, 8-16, 16-32,
     32-64 m nav-distance bins. A pure SIMILARITY (uniform scale) error,
     NOT drift, fold, or accumulating error.
  2. **Implied ROV speed** — hull solve says 0.01 m/s (implausible for
     a vehicle surveying a 64 m hull); nav says 0.08 m/s (plausible
     slow inspection). On the bow, solve 0.22 m/s == nav 0.21 m/s.
     Nav is right; the hull solve is wrong.
  3. **The rig as an independent ruler** — the fixed C-P baseline
     measures 1.11-1.21 m in metrically sound components but 0.22 m in
     hull c0, i.e. 0.20x. Agrees with the nav-derived 0.175x without
     using nav at all.
  Consequences, all previously mis-attributed: (a) the owner's "high
  residuals" — position priors in metres cannot be satisfied by a
  5.7x-shrunken solve; (b) the c0+c1 fusion camera drops (-2/-1) — the
  merge was asked to rigidly fuse two bodies whose scales differ by
  26% (0.175 vs 0.220), which is geometrically impossible without a
  similarity transform; the never-shrink gate rejecting it was RIGHT
  for a deeper reason than we knew; (c) the 0.55 m merge deformation.
  A uniform scale error is INVISIBLE in the viewer, which is why
  "all components look good" was true and still is - locally.
  NOT chronic: the older production run's zone_1 components measure
  0.77-1.01. Something about the fresh run's zone_1 solve specifically
  lost scale. Root cause NOT yet established. [H2023] (2026-07-25)
- **RIG GEOMETRY VALIDATED — the georef module's mount angles AND lever
  arms are CORRECT.** Measured on two INDEPENDENT metrically-sound
  solves (bow c2 from the zone_1 align; zone_2 from PD-2b): C-vs-P
  optical-axis angle **47.2°/46.8°** vs the code's 45.0°, and **C above
  P by +1.12 m / +1.03 m** vs the code's implied +1.00 m (P at 1 m
  forward + 1 m down, C at 1 m forward). |P-C| separation 1.21/1.11 m.
  Both mounts at 1 m forward is confirmed (residual relative forward
  offset ~0.15 m, negligible). **RETRACTION:** an earlier entry in this
  session claimed the Port lever arm was wrong by ~1 m. That was
  measured inside hull c0 - the 0.175-scale component - so both its
  separation (0.22 m) and its "vertical" component were meaningless.
  Only the ANGLE from that measurement was valid (angles are invariant
  under scale and rotation). Owner's recollection of "~0.5 m" spacing
  is ~half the measured value; the code's 1.0 m stands, corroborated
  twice. [H2023] (2026-07-25)
- SUPERSEDED (2026-07-25, see the two entries above): **RIG GEOMETRY
  MEASURED FROM THE SOLVE (2,169 near-simultaneous C/P pairs, zone_1
  fresh run). Mount angles CONFIRMED; the PORT LEVER ARM IS WRONG BY
  ~1 m.**
  - C-vs-P optical-axis angle: **47.2°** (IQR 47.0–47.4) vs the code's
    45.0° — owner's "C = 45° down, P = straight-on" CONFIRMED (2.2°
    residual is mount tolerance / solve bias, not a structural error).
  - |P − C| separation: **0.22 m** (IQR 0.21–0.28) vs the 1.00 m the
    code implies. Vertical component: **0.00 m** (IQR −0.09..+0.04) vs
    the code's "P sits 1 m below C". P is ~0.17 m *ahead* of C.
  - Method (immune to the absolute-frame weakness that spoiled the
    earlier mount derivation): both quantities are RIG-INTERNAL —
    relative axis angle and relative position between two cameras on
    one rigid vehicle — so they are observable in any solve regardless
    of how weakly the scene's absolute attitude is constrained. The
    positions used are ECEF (metric) from a georeferenced solve, and
    the 10 m-loose position priors of that run mean the VISUAL solution
    dominated: 0.22 m is what the imagery says, against a 1 m prior.
  - **Why this now matters more than it used to:** with position
    accuracies tightened to 1 m XY / 0.1 m Z (2026-07-25), a 1 m
    lever-arm error in Z is a ~10-sigma conflict on EVERY Port frame,
    where the old 10/10/1 accuracies absorbed it silently. Prime
    suspect for elevated residuals, and a candidate cause of the PD-4
    zone_1 collapse (dense interleaved P/C frames accumulate the
    conflict; sparse zone_2/zone_3 showed no harm from tight positions
    alone — PD-0a neutral). Owner confirmation of true rig offsets
    requested before overwriting `_get_camera_offsets`. [H2023]
    (2026-07-25)
- **`LensDistortionPrior="Approximate"` with NO coefficients supplied
  does NOT pin distortion to zero** — cinema has carried exactly that
  since the camera registry was written and still solved k1 = −0.0524
  over 2,204 cameras. An earlier caution in this session ("Approximate
  would assert approximately-zero distortion, wrong for a fisheye")
  was WRONG; `Unknown` merely withheld a hint. Port/Starboard moved to
  `Approximate` per owner directive. Supplying measured coefficients
  remains a further refinement (must be measured under Division — the
  single-parameter division model is not the brown3 k1). [H2023]
  (2026-07-25)

- **DEFECT (fixed): AlignZone's identity harvest PERMANENTLY STRIPS
  calibration sidecars from the image tree.** The harvest PowerShell
  MOVES every pose-bearing .xmp into identity_r<K>; the last-peeled
  component's sidecars are never re-exported, so those images end up
  with no calibration prior at all. Measured on fresh zone_1: **796 of
  4,540 images (17.5%) had no sidecar** - the ENTIRE bow component
  (665/665), 123 of c0, and 8 unregistered. Consequence: any re-align
  of an already-harvested zone silently runs with a partially
  ungrouped camera set (the WCA JPGs are EXIF-identical, so the XMP
  group is the ONLY thing separating Port from Cinema). **PD-4 and
  PD-4a both re-aligned zone_1 in this state, so their "collapse"
  results (669 and 782 of 4,540) are CONFOUNDED and cannot be read as
  evidence against Division or tight priors.** Fixed:
  `camera_registry.ensure_calibration_sidecars()` regenerates any
  missing sidecar from the registry, and the alignment module now
  calls it after every zone align. Discovered while building the bow
  fixture - 665 images copied, 0 sidecars came with them. [H2023]
  (2026-07-25)
- **A metric-scale oracle now exists** (`testing/scale_oracle.py`):
  median solved-vs-nav pairwise-distance ratio per component,
  invariant to translation and rotation. Self-test reproduces the
  hand-derived figures exactly (fresh zone_1 c0 0.175 / c1 0.221 /
  c2 1.009), i.e. validated against a known-bad AND a known-good case
  before use. This closes the "quantity-only oracle" blindness named
  in the 2026-07-25 reframe: every future align cell reports SCALE,
  not just registration count. [H2023] (2026-07-25)

- **Over-tight position priors FRAGMENT solves and worsen scale** — bow
  2x2 (665-image known-good component, clean sidecars, scale oracle):
  loose 10/10/1 gave ONE component at scale 1.049 (Brown3) / 0.989
  (Division); tight 1/1/0.1 split it into 2 and 3 components and pushed
  the maximal component's scale to 0.886 / 0.826. Registration barely
  moved (656-665 in every cell) - which is precisely why a
  camera-counting oracle never caught it, and why the zone_1 "collapse"
  was misread as a Division or memory problem. LESSON: the flight-log
  accuracy columns want END-TO-END per-image position uncertainty
  (timestamp matching + nav interpolation + lever arm + dive drift),
  NOT the instantaneous sensor spec. The owner's DVL 1 m / Paro 0.1 m
  are sensor figures; using them as prior accuracy over-constrains the
  solve. Reverted to 10/10/1; intermediate ladder queued. [H2023]
  (2026-07-25)

- **RESOLVED: the hull scale error is fixed by the corrected alignment
  configuration.** PD-6 re-aligned fresh zone_1 with Division + explicit
  loose 10/10/1 position priors + calibration sidecars intact:
  **c0 = 3,738 cams at scale 0.981** (IQR 0.949-1.027) and c1 = 656 at
  1.076, total 4,394/4,540 in 67.7 min. Against the baseline's
  4,405/4,540 in THREE components at hull scale 0.175/0.221. So:
  registration unchanged within noise (-11, 0.24%), components 3 -> 2,
  and metric validity restored. Note the hull now solves as ONE
  3,738-camera component natively - exactly the object the merge stage
  was straining to build by fusing c0+c1 (3,026+714=3,740, dropping 2
  cameras in the attempt). The within-zone hull split was itself an
  artifact of the broken configuration, not real geography.
  ATTRIBUTION: two things changed vs baseline - (a) Brown3 -> Division,
  and (b) the accuracy columns are now actually imported (baseline ran
  before the 13-column format was installed, so RS fell back to global
  prior defaults). Division is the physically motivated candidate: the
  Port fisheye forced through a 3-parameter radial model biases the
  focal estimate, and in this geometry focal error maps directly to
  reconstruction scale. A Brown3 + explicit-loose isolation cell on
  zone_1 (~70 min) would settle it; not run, since the corrected config
  is adopted either way. **Owner's instinct that Division was right for
  the fisheye was correct, and its real payoff was metric validity, not
  registration count.** [H2023] (2026-07-25)

- **DEFECT (fixed): AlignZone.bat does not write component manifests —
  only the alignment MODULE does, so any driver invoking the .bat
  directly produces exports the feature-aware merge refuses.** PD-6's
  components carried an identity harvest (identity_r0/r1) and two
  .rsalign exports but ZERO `.rsalign.manifest.json`, because
  `relaunch_pd6.py` calls `RealityScanCLI.run_batch_script` and skips
  the module's post-align manifest step. `merge_zones.load_inputs`
  refuses unmanifested components by design (no membership → no
  border-gating, twin resolution, or attribution), so the corrected
  zone_1 could not have fed the assembly at all. Discovered by
  directory listing while planning the assembly re-run, not by any
  failure — the align reported success. Fixed by making
  `RealityScanAlignment.capture_component_identities` public (ONE
  implementation, per the no-second-way rule) and calling it from
  `relaunch_pd6.py`; manifests rebuilt for the existing PD-6 exports
  from the on-disk harvest (3,738 / 656 cameras, matching the census).
  LESSON: the .bat/module split means "success" from a direct .bat
  driver is a weaker claim than success from the module — research
  cells that must feed production stages have to replay the module's
  post-processing. [H2023] (2026-07-25)

- **The corrected zone_1 leaves NOTHING for the merge ladder to do.**
  Dry-run of `merge_zones.partition_clusters` over the PD-6 exports +
  zone_3: three spatially disjoint singleton clusters — hull 3,738
  (bbox Y 2345096–2345160), bow 656 (Y 2345217–2345251), west pocket
  102 (Y 2345248–2345256) — zero discards, zero fusable pairs. The
  fresh run spent ~75 min on a hull ladder whose entire purpose was to
  fuse c0+c1 into the object the corrected config now solves natively.
  Confirms the GOVERNING INTENT reading from the data: this dive's end
  state is three feature components, and merge work on it is
  self-inflicted. Scale oracle over all fresh zones for the record:
  zone_2 c0 0.998 (101 cams), zone_3 c0 0.990 (102), PD-6 zone_1 c0
  0.982 (3,738) / c1 1.075 (656) — only the old zone_1 hull was ever
  metrically broken. [H2023] (2026-07-25)

- **The corrected assembly is built: 3 components, 4,496/4,600 (97.7%).**
  `merged_pd6` ran in 1.5 min of solve time — three singleton clusters,
  zero merge attempts, straight to assembly; project
  `D:\na156_h2023_fresh\merged_pd6\assembly\H2023_PD6_Assembly.rsproj`
  (sfm0/1/2 = 2,489/295/44 MB, proportional to 3,738/656/102 cameras).
  The run's ONE error line — `result code 2181038335` = **0x820000FF**,
  the documented err:18002 warning class — was verified benign by
  matching all 102 "not found in the current scene" images against every
  component manifest: **zero overlap**, i.e. they are exactly the
  unregistered remainder (4,598 union-log rows − 4,496 cameras = 102).
  `Trajectory imported successfully` and `update` both followed.
  Confirms the standing rule: importing a union log that covers
  unregistered images always raises this warning, and the census, not
  the exit status, is what settles a merge. [H2023] (2026-07-25)

- **DEFECT (fixed): `merge_report.json`'s `census_after_update` was
  structurally incapable of measuring the assembly, and reported 0 for a
  sound 4,496-camera result.** Assemble mode exports no XMPs by design
  (it imports components and georeferences them), so the
  `sanitize_and_census(images_root)` call after it scans pose sidecars
  that assembly never wrote — it reads leftovers from whichever stage
  ran last, and reads zero once a prior stage has sanitized the tree.
  Discovered by disbelieving a 0 next to `workflow_success: true`.
  Replaced with `cameras_from_manifests` (the manifest sum, the same
  number EVALUATION READY reports), tagged as coming from the inputs.
  LESSON per provenance: a number keeps the tag it had when produced, and
  a census that cannot see its subject must not be published under a name
  that claims it did. [H2023] (2026-07-25)

- **BLINDNESS (open): the metric-scale oracle cannot see the
  DELIVERABLE.** `scale_oracle.py` needs pose XMPs, which only an
  identity harvest produces; assemble mode saves and quits without
  exporting any. So scale is measured on the assembly's INPUTS while
  `-update` — a similarity fit to the nav constraints, and therefore
  exactly the step that can set scale — runs afterwards unobserved.
  The 0.982/1.075/0.990 figures for `merged_pd6` are pre-assembly.
  EVALUATION_READY.txt now says so in the report itself rather than
  leaving the reader to assume. Closing it means porting the
  successive-difference harvest to a dated COPY of the assembly project
  (already queued as workflow-evaluation item 3), which yields
  per-component membership and a measurable deliverable in one step.
  [H2023] (2026-07-25)

## Resource envelope & monitoring

- **Near-OOM, RealityScan slows to a crawl WITHOUT crashing and WITHOUT
  spilling to NVMe** — indistinguishable in the progress feed from a
  hang, making memory pressure the THIRD cause of persistent #timeout.
  Mitigation: RealityScanCLI samples available RAM (GlobalMemoryStatusEx),
  warns below 4 GB free, includes the RAM figure in stall warnings.
  MEASUREMENT CAVEAT (owner-caught): workflows run MULTIPLE
  RealityScan.exe processes (persistent instance + transient helpers) —
  identify the instance by largest working set or tracked PID before
  quoting memory numbers (a "2.2 GB during a 4,540-image align" misread
  was a 30 MB transient; the instance was ~11 GB + 4 GB VRAM).
  Processing box: 93.6 GB RAM. [H2023] (2026-07-24)
- **Memory bounds observed**: per-zone aligns ≤ ~60 GB (NA167 ~1.5k
  images/zone); joint 4,131-image align ~165 GB peak on a 192 GB box.
  [NA167 #19] (2026-07-24)

## Rig & data

- **H2023 contains TWO discrete physical features — the bow and the
  main hull of the wreck, surveyed as separate chunks in one dive**
  (owner-stated 2026-07-24). Zones are batched on image DENSITY, not
  features, so zone boundaries are blind to feature boundaries; a
  discrete feature's component may simply be smaller than the main
  hull's and can NEVER fuse with it visually. Consequences (owner
  intent, governs all component handling): a multi-component terminal
  state is a CORRECT outcome; "as big as it can get" is judged
  PER FEATURE, not per scene; no deletion/export/success logic may be
  size-based — only containment-based (no unique images) deletion is
  ever legal; a maximal-fraction success target misreads disjoint
  features as merge failure. Expect this pattern in other dives.
  [H2023, owner] (2026-07-24)
- **Four physical cameras** (owner-confirmed): Zeuss rect 23 mm; Port
  (aka cammid) fisheye 14 mm; Cinema (aka camlower) rect 17 mm;
  Starboard (aka camupper) fisheye 14 mm. NA156 mounts: Port 0 deg,
  1 m fwd + 1 m down; Cinema 45 deg down, 1 m fwd. S231C*.mov videos on
  D:\H2023 ARE Starboard (excluded for photogrammetry). [H2023] (2026-07-23)
- **ROVDataConcat**: georeferencers require stage-2 kalman columns
  (final_datatable.csv); H2023 nav covers 2023-11-03T19:44 to
  2023-11-04T05:48; H2023 has no geotiff (kalman_offset fails, harmless
  for photogrammetry). Multiple nav CSVs per dive collide into one dict
  key — find_rov_datafiles prefers *final_datatable.csv [NA167 #9].
  [H2023 + NA167] (2026-07-23)
- **Full-file image verification is untenable at scale** — PIL
  .verify() ≈ 720 GB of reads over 18k stills; header-probe cut the
  stage to ~5 min. [NA167 #7] (2026-07-22)
- **CLAHE preprocessing: scope is EMPIRICALLY CONTESTED** — zone_9
  (NA173): baseline aligns to NOTHING, CLAHE 2.0/8×8 rescues it
  (validated default-on here). LilyJean stereo pairs (COLMAP pipeline,
  3,607 pairs): both adaptive enhancement and fixed backscatter
  subtraction REDUCED registration ~30% vs originals. Both results are
  real; scope unresolved; reconciliation matrix Q-05 queued (zone_9 ×
  COLMAP, LilyJean × RealityScan, judged on REGISTRATION). If CLAHE
  ends up texture-only, RealityScan Image Layers
  (.geometry/.texture/.mask) are the official reconciling mechanism.
  See docs/COLMAP_CROSSOVER.md. [H2023 + LilyJean fact base via
  HANDOFF] (2026-07-23)
  - UPDATE 2026-07-24: full COLMAP fact base received from owner
    (frozen copy docs/COLMAP_FINDINGS_UNIFIED.md). Its candidate
    explanations for the conflict (F-20260723-33): ENGINE (RealityScan
    applies internal tone mapping pre-detection), DETECTOR, or IMAGERY
    REGIME (zone_9 baseline catastrophically flat vs LilyJean baseline
    that aligns well). Also externally corroborated on the COLMAP side
    (Summers & Jones, arXiv:2507.21715: enhancement generally degrades
    feature matching; raw preferred). Their standing policy — geometry
    on originals, color-correct only at texturing — is the opposite of
    this pipeline's default; Q-05's four cells decide the
    documentation-guide policy for both.
- **Cross-engine Zeuss-camera anomaly** — COLMAP zone_9: 710 zeuss
  frames REGISTERED but with ZERO triangulated points (contribute
  nothing downstream; C-20260721-15/Q-07 in the COLMAP fact base) —
  independently echoing this line's NA167 zone_13 A/B where XMP priors
  cost 6.7 points of registration specifically on Zeuss [NA167 #4].
  Two engines, two failure shapes, one physical camera family: treat
  Zeuss calibration/imagery as suspect and prioritize per-camera
  validation when Zeuss zones underperform. [RECON, via COLMAP fact
  base] (2026-07-24)

## Windows & automation traps

- **`Set-Content -Encoding utf8` in Windows PowerShell 5.1 writes a BOM**, and a
  BOM on line 1 of a `.complist` silently invalidates the first entry: merge_zones
  read `\ufeffF:\...\zone_1_c6.rsalign`, found no manifest for it, and aborted with
  "complist entries without manifests". Python writes these files with
  `encoding='utf-8'` (no BOM), so only hand-authored/PowerShell-authored lists are
  affected. Use `[System.IO.File]::WriteAllLines($p,$lines,(New-Object
  System.Text.UTF8Encoding($false)))`. Verified by reading the first three bytes
  (239,187,191 = BOM). (2026-07-27)

- **cmd: exit /b N inside a MULTI-STATEMENT parenthesized block returns
  0 to the caller**; the single-line `( echo msg & exit /b 1 )` form
  propagates correctly. Never put exit /b inside multi-line parens; use
  single-line chains or goto. [H2023] (2026-07-23)
  - **REFINED 2026-07-24 by direct measurement** (four probe .bats,
    `cmd //c`, before/after on MergeZoneComponents.bat). The code is
    lost in exactly ONE configuration: `exit /b` sitting inside an
    outer multi-line parenthesized block (an `if (...)` body or a
    `for ... do (...)` body) in the body of the script that IS the
    process entry point. Measured:
    - top-level `( echo … & exit /b 1 )` → **1** (correct);
    - top-level multi-line `if … (` … `exit /b 1` `)` → **1** (correct
      — the original review finding over-reached here);
    - `exit /b 1` in an `if`-block nested inside `if defined … (` → **0**;
    - `exit /b 1` in an `if`-block nested inside a `for /f … do (` → **0**;
    - the same nested shapes inside a `call :label` SUBROUTINE → **1**;
    - the same nested shape in a `call`ed CHILD .bat → **1**.
    Consequences, both verified rather than assumed: (a) the shared
    `:run` abort contract is **LIVE** — a probe replicating `:run` with
    a non-empty errors marker aborts (exit 1) and with an empty one
    continues, so `call :run … || goto :fail` does detect RealityScan
    errors in every workflow; (b) `startRealityScan.bat`'s nested
    boot-timeout `exit /b 1` propagates correctly through `call`, so
    the "timeout exit-code shape" review item is a NON-ISSUE; (c) the
    only genuinely broken sites were MergeZoneComponents.bat's
    top-level complist validations (missing complist, missing
    component) — both returned 0, i.e. an unreadable component list
    would have been reported and then IGNORED by the driver. Fixed by
    routing every validation to a top-level `:argfail` label.
    [H2023] (2026-07-24)
- **cmd label-search fails on LF-only line endings** — "cannot find the
  batch label" strikes intermittently at LF-only byte offsets, even
  after earlier `call :label` calls in the same file succeeded. All
  .bat/.vbs must be CRLF; .gitattributes pins *.bat and *.vbs eol=crlf;
  normalize after any scripted edit. [H2023 + NA167 #21, independently
  hit on BOTH machines] (2026-07-23)
- **Git Bash mangles cmd switches** — `cmd /c foo.bat` under MSYS
  converts /c to C:\ and launches an interactive cmd that exits 0
  silently. Use `cmd //c` or PowerShell for .bat invocation tests.
  [H2023] (2026-07-23)
- **VBS quote-escaping in string literals is a trap — compose with
  Chr(34)** — CRITICAL SELF-INFLICTED: malformed ErrorWriterLaunch.vbs
  quoting meant ErrorWriter.bat NEVER RAN and the errors-marker system
  was inert for ~a day of runs (caught by review; completed results
  remained trustworthy because they were validated by census/manifest
  data). Diagnostic: the hook fires for every completed process incl.
  heartbeats, so an active progress file WITHOUT a results log is proof
  the hook is dead. After ANY hook-chain change, verify
  results_<inst>.log grows during the next run. [H2023] (2026-07-24)
- **Unattended prompts must catch EOFError, not trust isatty()** —
  hidden consoles report isatty()=True with an EOF stdin. [H2023]
  (2026-07-24)
- **cmd/stdin encoding breaks scripted prompts** — PowerShell native
  piping prepends a BOM and delivers CRLF (`input()` returned "a\r").
  .strip() everywhere; scripted input() in drivers. [NA167 #10]
  (2026-07-22)
- **ASCII-only console output everywhere** (cp1252 crashes; hit twice).
  PYTHONIOENCODING=utf-8 when parsing UTF-8 sources. [both lines]
- **One-off cmd anomaly, unexplained**: after D6's 56-min merge block,
  `%RealityScan%` expanded empty ("'-delegateTo' is not recognized") —
  single occurrence across ~10 identical workflows; the export step
  died. Watch for recurrence. [NA167 #31 note] (2026-07-24)

## Process conventions

- RC_projects daily save schema: {expedition_dive}_{zone|merged}_YYYYMMDD
  .rsproj in RC_projects one level up from the zone image directory;
  saves after components / merge / texture / final model. (owner
  requirement 2026-07-23)
- **Final per-zone alignment projects are the AUTHORITATIVE artifacts;
  the cross-zone merged project is derived and never trusted over
  them** (owner rationale 2026-07-24). The saved zone project = the
  post-growth accepted state ("as big as the components got
  within-zone"), all images re-enabled, paired with its identity
  manifests as one recovery unit. Three reasons: (a) hand-evaluation
  fallback when the merged result looks wrong — it shows exactly what
  the merge stage was handed, per feature; (b) per-component identity
  is only harvestable from the original aligning scene (B10 ordinal
  rule) and re-alignment is nondeterministic, so a lost zone project
  means unrebuildable identity; (c) the merge stage is the
  least-proven link (D7 open, silent non-merge modes on record) —
  recovery from a bad merge must never require re-running the stage
  upstream of these saves. (2026-07-24)
- Model recipe (owner 2026-07-23): high → remove marginal → remove
  large(30) → largest component → closeHoles+clean → simplify(noise)
  → texture → 4× simplify(smooth 80%)+clean → unwrap → reproject.
  Keep: raw high, textured pre-simplify, textured post-simplify.
  Texture AFTER closeHoles so fill areas get blended image color;
  reprojection then maps manifold→manifold (no nodata).
- Never run RealityScan headless for owner-attended runs: RS_HEADLESS=0.
- Verify merges/grows by camera census, never exit status (multiple
  silent-failure modes are on record: silent non-merge, silent no-op
  selects, inert error hook).
- Forum-mining rules (owner directive 2026-07-23): staff replies
  outrank user lore; only posts ≤4 years old trusted; pre-rename
  (RealityCapture-era) posts get most suspicion; every adopted gem goes
  here with URL, author status, date, verification status.

## H2024 run + ROVDataConcat (2026-07-25 evening)

- **Hook-chain liveness PASSED — the standing self-test owed since the
  2026-07-24 CRLF normalization is now CLOSED.** `results_RS1.log` grew
  with fresh entries (22:17:02 → 22:17:12, six completions) during the
  H2023 model run, so `appProcessAction=ExecuteProgram` →
  `ErrorWriterLaunch.vbs` → `ErrorWriter.bat` still fires end to end
  after the .vbs/.bat line-ending changes. Discovered by reading the
  marker directory during a live run. [H2023] (2026-07-25)

- **ROVDataConcat: `main_kalman.py` exits 0 even when a module FAILS.**
  The H2024 stage-2 run printed `ERROR in kalman_offset: No GeoTIFF
  matching 'H2024_k2mapping_geotiff*.tif'`, then `Aborting:
  kalman_offset failed; downstream modules depend on its output`, and
  the run summary listed `kalman_offset FAILED` — yet the process
  returned exit code 0. Any caller gating on exit status treats a
  failed pipeline as success. Discovered by reading the log of a run
  whose exit code said success. Harmless for photogrammetry (the
  needed `*_final_datatable.csv` comes from `kalman_filter`, which
  succeeded; `kalman_offset` only produces the Unreal upload file),
  but it is a silent-failure channel in a tool this pipeline depends
  on. [H2024] (2026-07-25)

- **ROVDataConcat stage-1 resume detection is EXPEDITION-WIDE, not
  per-dive** — `STEP_OUTPUT_GLOBS` matches `*/[!.]*_<output>.csv` under
  `RUMI_processed`, so a step counts as done if ANY dive has its
  output. Consequence: a single new dive cannot be extracted by simply
  running the orchestrator (every step is skipped because older dives
  satisfy the glob), and `--force` is all-or-nothing across the whole
  expedition. This is why the first H2024 attempt "finished way too
  fast": stage 1 was skipped entirely and stage 2 consumed pre-existing
  2026-07-23 extracts. Discovered by reading `step_outputs_exist` after
  the owner flagged the runtime as implausible. Mitigation used:
  backed up `RUMI_processed` and ran `main.py --force` for the whole
  expedition. [H2024] (2026-07-25)

- **H2024 imagery is clean and rig-identical to H2023.** All 8,197 JPGs
  under `F:\H2024\Images\edited` fully DECODE (not merely verify) with
  zero corruption, and `camera_registry.identify` classifies every one:
  cinema 4,100 + port 4,097, zero unknown — confirming the owner's
  "camera locations are the same as H2023". ANOMALY: exactly one image,
  `C231C2370_20231104202628_edt.jpg`, is 3846x2163 while the other
  8,196 are 4244x2827. A different sensor footprint means different
  intrinsics, so RealityScan will group it separately from the rest of
  the cinema set regardless of its XMP calibration group. Discovered by
  a full-decode validation pass with a dimension census. [H2024]
  (2026-07-25)

- **The hull model CRASHED RealityScan at `closeHoles`/`cleanModel`** —
  minidump `RealityScanCrash-20260726-054742.dmp` written at 01:47:42
  local, and the workflow's next command could not be delegated at all
  (`ERROR: Failed to delegate command: -renameSelectedModel
  "pd6_zone_1_c0_Manifold"`), which is the signature of a dead instance
  rather than a rejected operation. Step [5/8] on the 3,738-camera hull
  is the largest mesh in the deliverable. `merge_zones` recorded
  `success: false` for `pd6_zone_1_c0` and correctly carried on to the
  next component, so bow and torpedo were unaffected. The crash itself
  is ESTABLISHED; its attribution is not - see the SUPERSEDED clause
  next. [H2023] (2026-07-26)
  - **SUPERSEDED (same night, by timeline evidence): "the crash was
    caused by contention from the H2024 CLAHE + zone copy."** The claim
    was that CLAHE at 12 workers and a 9,835-file copy ran concurrently
    with the hull "for the whole window". File mtimes refute it: CLAHE
    output spans 22:30:42-22:33:51 (THREE minutes) and the zone copy
    02:43:57-02:45:15 (78 seconds), while the crash was at 01:47:43 -
    neither was running. The only concurrent load was the batcher's
    zone-computation phase, a single Python process. Lesson: "was
    something else running?" is answerable from mtimes and should be
    checked before it is asserted as a prime suspect; the near-OOM
    precedent made a memory story feel plausible without evidence.
    Corrected reading at the time: the crash is most likely INTRINSIC to
    `closeHoles`/`cleanModel` at this mesh size, so a clean-box retry is
    a cheap discriminator rather than an expected fix. (2026-07-26)
  - **SUPERSEDED IN TURN (2026-07-26, by the retry's exit code): the cause
    was neither contention NOR intrinsic memory - it was the DISK.** The
    clean-box retry reached step [6/8] and failed with
    `0x80070070 ERROR_DISK_FULL` on a `D:` drive at 0 bytes free. See the
    ROOT CAUSE entry below. Both memory stories are retired as causes; the
    memory readings were real but incidental.

- **H2024 prep completed clean end to end.** Georeference 8,197/8,197
  (100% acceptance, all exact matches, zone 4Q), CLAHE 2.0/8x8 on
  8,197 with 0 failures, density batch into 5 zones (2,983 / 1,537 /
  1,279 / 1,413 / 2,623 = 9,835 with overlap bands, 8,197 unique).
  Every zone carries per-camera subfolders, a per-zone flight log, and
  a 1:1 calibration sidecar for every image (`b_xmp_priors true`
  verified by count). Reaching this took four attempts, each blocked by
  a separate real defect - see the four fixes committed 2026-07-25
  evening. [H2024] (2026-07-26)

- **The image batcher spends HOURS in zone computation and seconds
  copying.** On 8,197 H2024 images the run georeferenced in ~1 min and
  CLAHE'd in 3 min, then sat in the batcher's zone-analysis phase from
  ~22:34 to 02:43 - roughly **4 h 10 min** - before writing all five
  zones in **78 seconds** (02:43:57-02:45:15). So >99% of the batch
  stage's wall clock is analysis, not I/O, on a dataset of only 8k
  points. Discovered while reconstructing the hull-crash timeline from
  file mtimes. [H2024] (2026-07-26)
  - **SUPERSEDED (same session): the 4 h 10 min was NOT analysis - it was
    `plt.show()` waiting for someone to close a window.** The batcher
    called `plt.show()` unconditionally after saving each figure; on an
    interactive backend that BLOCKS until the window is dismissed, and the
    second figure cannot even appear until the first is closed
    (owner-observed independently). An identical re-run with the call gated
    on `stdin.isatty()` completed the whole stage in **28.9 min**. So the
    "> 99% of wall clock is analysis" claim is withdrawn, and there is no
    evidence of an O(N^2) path to hunt. LESSON: I inferred an algorithmic
    cost from one wall-clock measurement without asking what the process
    was actually doing - the same error as attributing the hull crash to
    contention. A blocking UI call is indistinguishable from slow compute
    if you only look at elapsed time. The real defect was worse than the
    imagined one: an unattended pipeline stage that stalls forever on a
    window nobody is there to close. Fixed, and the plots are still written
    as PNGs. (2026-07-26)
  - **RE-OPENED (2026-07-26, later): the retraction above was itself WRONG.
    The zone computation really is slow.** A third run, with `plt.show()`
    gated off and NO window in existence, wrote `kernel_density.png` at
    12:38:31 and `batch_zones.png` at **15:31:17** - **2 h 53 min** of
    genuine compute between the two saves, since everything between them is
    KMeans + zone split/merge + overlap scoring. So the ORIGINAL finding
    stands: the batch stage is dominated by analysis, not I/O, and an
    O(N^2)-ish path is worth hunting after all. What does NOT stand is my
    explanation for it. The 28.9 min run I retracted on is now the
    UNEXPLAINED outlier - it processed the same 8,197 images with the same
    parameters and cannot have done this work in that time; whatever it
    skipped is unidentified. LESSON: I used a single faster run as a control
    without establishing that it did equivalent work, which is the same
    error as reading elapsed time as compute in the first place. The
    `plt.show()` gate remains correct on its own merits - a blocking window
    in an unattended stage is a real hazard, owner-observed - it just was
    not the cause of the 4 h. (2026-07-26)

- **Zone copies happen only AFTER the accept gate, as designed** - the
  batcher prints its per-zone table, asks `Accept these batches?
  (a)ccept, (r)eject and set new params:`, and copies only once
  accepted. Under `RS_NO_INTERACTIVE` it logs `Non-interactive run:
  batches auto-accepted` and proceeds. Confirmed in the H2024 log plus
  mtimes showing every zone file written after that line. Worth keeping
  in mind: unattended runs therefore accept whatever zoning the KDE
  produced, with no human look at the table. [H2024] (2026-07-26)

- **CLAHE 2.0/8x8 visually verified on H2024 output, with its cost
  visible too.** Eight random frames compared against the pipeline's
  actual `preprocessed_images` artifacts (read from disk, not
  re-applied): hull plating goes from flat grey to legible painted
  characters and rivet lines (`C231C4652`), and encrustation texture
  emerges from near-uniform murk (`C231C5220`, `C231C2970`) - i.e. real
  local structure for feature detection. Cost: particulate is amplified
  with the signal, invisible marine snow becomes distinct speckle, and
  water-column haze lifts with it; `C231C3153` is a near-featureless
  frame that ends up merely brighter and noisier. Consistent with the
  staff caution about detectors manufacturing noise points on turbid
  imagery, and it sharpens Q-05 rather than settling it. NOTE the
  current pipeline order (Georeference -> Preprocess -> Batch -> Align)
  means CLAHE'd imagery is what gets BOTH aligned and textured;
  RealityScan Image Layers (`.geometry`/`.texture`) is the mechanism if
  geometry should come from originals and appearance from enhanced
  images. [H2024] (2026-07-26)

- **H2024 imagery spans 2023-11-04 ~20:26 to 2023-11-05 ~01:28**, not
  the 20:26-22:24 first stated - that figure came from sorting
  filenames rather than timestamps, and the two camera prefixes
  interleave in time. Well inside the nav window (17:27 11-04 to
  02:03 11-05), which the 100%-exact georeference match confirms
  independently. Lesson: for two-camera filename families, name order
  is not time order. [H2024] (2026-07-26)

- **DEFECT (fixed): `GenerateModel.bat` used FIXED model names while
  being run once per component against ONE shared project.** Every
  `-renameSelectedModel` wrote a constant name, so from the second
  component onward the scene held duplicates - and step [8/8] resolves
  its operands by name (`-reprojectTexture "HighPoly_Textured"
  "Simplified"`), so the bow's reprojection could map the HULL's texture
  onto the bow's mesh with a clean exit status. The intermediate-cleanup
  loop also deletes by name and could remove another component's models.
  All 19 references now carry a `%model_tag%` prefix taken from the
  component. Discovered by reading the workflow before the second
  component started, not by a failure; the run was stopped mid-hull and
  restarted rather than risk a silently wrong deliverable. [H2023]
  (2026-07-25)

- **`-selectComponent` DOES resolve manifest component names in an
  assembled project.** The standing worry (manifest names vs in-scene
  names never matching, because zone scenes were saved pre-rename) does
  NOT apply to the assembly: components are imported from `.rsalign`
  files that were renamed BEFORE export, so `-selectComponent
  "pd6_zone_1_c0"` and `"pd6_zone_1_c1"` both selected and modelled
  correctly. Discovered by running the real `--auto_model` path and
  reading the per-component workflow logs. Scope note: this says nothing
  about zone scenes, where the pre-rename save still applies. [H2023]
  (2026-07-26)

- **Three unattended-run defects in the orchestrator, all fixed.**
  Found by driving the documented `RS_MODULES` / `RS_NO_INTERACTIVE`
  entry point on a new dataset; each cost one failed attempt:
  - `main.py --help` crashed with `ValueError: unsupported format
    character '>'`. argparse %-expands help text at `print_help()` time
    and `batch_xmp_priors`' description contains `96.3% -> 89.6%`. This
    killed `--help` AND every argparse error path. Escaped at the
    argparse layer, so descriptions stay readable for prompts and no
    future percent can reintroduce it.
  - The inter-module `input("Press enter to continue...")` was
    unguarded, so an unattended chain died with `EOFError` BETWEEN two
    successful modules - georeference finished 8,197/8,197 and the
    pipeline stopped there. EOF now means continue. The codebase already
    guarded its other `input()` sites; this one was missed.
  - `preprocess_images.validate_parameters` raised `TypeError:
    _path_isdir: path should be string... not NoneType` when `-p_i` was
    absent, instead of naming the missing flag. Now reports which flag
    to pass.
  LESSON: the non-TTY path had not been exercised end to end on a fresh
  dataset since the overhaul, and all three failures were in the
  scaffolding around working modules, not the modules themselves.
  [H2024] (2026-07-25)

- **`sfmDistortionModel` is GLOBAL and all-or-nothing; the per-camera XMP
  `Camera:DistortionModel` hint does NOT switch models per camera.** The
  cinema sidecars declare `brown3`, yet every one of 2,558 cinema pose
  XMPs from PD-6 came back `xcr:DistortionModel="division"` - the same
  model as the 2,492 port records. Discovered by aggregating solved
  intrinsics out of the PD-6 identity harvest. This SETTLES the open
  decision rule in `testing/PRIORS_DISTORTION_TEST_PLAN.md` ("adopt
  division-for-P only if ... if the global key is all-or-nothing"): it
  is all-or-nothing, so a mixed-optics rig gets ONE distortion model and
  only the coefficients differ per calibration group. Consequence for
  PD-6's attribution: Division was not applied to the fisheye
  selectively - it was applied to everything, and the rectilinear camera
  tolerated it (k1 -0.038, tight IQR, hull scale 0.982). Supplying
  measured coefficients remains per-group and therefore still useful.
  [H2023] (2026-07-26)

- **Solved intrinsics under the corrected (PD-6) config, and the
  calibration groups are demonstrably working.** Over 5,050 harvest
  records (4,394 unique cameras; bow members appear in two laps by the
  successive-difference design):
  - cinema, 2,558 records: focal 35mm-eq **16.374** (IQR 16.302-16.476),
    division k1 **-0.0378** (IQR -0.0415..-0.0336), principal point
    (-0.0071, -0.0031), skew 0, aspect 1.
  - port, 2,492 records: focal 35mm-eq **15.499** (IQR 15.435-15.574),
    division k1 **-0.3875** (IQR -0.3933..-0.3832), principal point
    (+0.0027, +0.0056), skew 0, aspect 1.
  Both cameras were given the SAME 16.0 mm prior, and the solve
  separated them by 5.6% with IQRs of only about +/-0.5%. Because the
  WCA JPGs are EXIF-identical, the XMP calibration groups (3 cinema /
  2 port) are the only mechanism that could have separated them - so
  this is independent confirmation that the sidecar grouping works, not
  just that it is written. The order-of-magnitude k1 gap is the fisheye
  declaring itself. Discovered by parsing `xcr:` attributes from the
  PD-6 harvest XMPs. NOTE the exports also carry
  `xcr:CalibrationGroup="-1"`/`DistortionGroup="-1"` alongside
  `Camera:CalibrationGroup="3"`; the -1 is an export artifact, not a
  lost grouping. [H2023] (2026-07-26)

- **OWNER REPORT + DIAGNOSIS: the bow model sits ~45 deg off the true
  ground plane (site is a flat mud floor). The ALIGN is not the culprit;
  orientation priors are absent where they would constrain geometry and
  present only where they can merely rotate a finished component.**
  Measured from the PD-6 harvest: the bow's solved camera cloud matches
  nav to **0.8 deg** in best-fit-plane attitude (solved 8.1 deg off
  vertical vs nav 7.3 deg), with shape ratios agreeing to three decimals
  (mid/max 0.371 vs 0.370), and its optical axes are statistically
  identical to the hull's (median 148.1 vs 147.7 deg from local up, same
  ~50 deg spread). So there is no 45 deg rotation in the zone solve.
  WHERE YPR ACTUALLY ENTERS: the PD-6 align log is 7-column
  position-only, while the assembly's union log is 13-column carrying
  Yaw/Pitch/Roll at 3/5/3 accuracies - so the ONLY consumer of
  orientation was `-update` in the assembly, a rigid/similarity fit
  applied AFTER reconstruction, which can rotate a component but cannot
  stiffen or repair its geometry.
  RANKED CANDIDATES:
  1. `-update` rotated the bow to satisfy MIS-CONVERTED orientation
     priors. The Euler order / camera-mount convention for imported YPR
     is explicitly UNVERIFIED (the planned one-minute GUI check was
     never done). NOTE: an earlier version of this candidate also cited
     "Port lever arm off by ~1 m" as independent support - that claim was
     RETRACTED on 2026-07-25 (measured inside the 0.175-scale hull) and
     must not be used as evidence here; the validated lever arms are the
     code's originals. A 656-camera component spanning 9.3 m on a
     near-1D track is cheap to rotate about that track - the fit trades
     a small position penalty for the orientation term - whereas the
     hull (3,738 cams over 17.9 m) is far stiffer. Predicts a clean
     near-rigid tilt, which matches a crisp "45 degrees".
  2. Internal deformation of the bow: scale IQR width **0.444** vs the
     hull's 0.081 (5.5x wider), which by the oracle's own semantics means
     drift/fold, not a similarity error. Explains floor NON-FLATNESS but
     not a clean 45 deg plane.
  BLINDNESS NOW LOAD-BEARING (escalation condition): assemble mode
  exports no poses, so the assembled project - the artifact the owner
  actually looked at - cannot be measured. Hypotheses can only be ranked
  until poses are harvested from a copy of the assembly.
  CHEAP DECISIVE TEST: re-run the assembly `-update` with a
  POSITION-ONLY union log and re-measure the bow's attitude; the
  assembly stage costs ~2 min. If the tilt disappears, candidate 1 is
  confirmed and the remedy is to verify the YPR convention before
  importing orientation anywhere.
  OWNER POSITION (agreed, with a caveat): pitch/roll/yaw belong in the
  ALIGNMENT priors, not merely in the post-hoc georeferencing fit - that
  is where they would anchor absolute attitude AND stiffen a solve
  against exactly the drift measured in candidate 2. Caveat: they must be
  imported at 15 deg accuracy - PROVISIONAL, not validated, see the
  contamination flag - rather than the 3/5/3 in the zone logs (tight orientation at dense scale is already suspect
  from PD-4), and the convention must be verified first - importing
  wrong-convention YPR is itself a mechanism for this defect. [H2023]
  (2026-07-26)

- **RESOLVED BY FORUM MINING: the RealityScan YPR convention, and our
  flight log is 90 deg wrong for the Port camera.** Epic staff
  **OndrejTrhan** (2023-10-23, Epic Developer Community knowledge base
  "Registration export and camera orientations"): *"Yaw = 0, image is
  oriented to Y (upper side of image is oriented that way), Pitch = 0,
  image is looking down, Roll = 0, image is parallel with X axis."*
  Composition is intrinsic Roll -> Pitch -> Yaw; Yaw about Z, Pitch about
  Y, Roll about X. The Help's Trajectory Import page adds that imported
  **YPR is interpreted in NED** (OPK is the ENU variant), that "Euler
  angles order (YPR)" is a SETTING evaluated right-to-left, and that a
  **"Camera mount"** option exists whenever YPR is included.
  OUR PITCH CONVERSION IS CORRECT - verified against the written logs.
  `_convert_to_rc_orientation` already computes
  `rc_pitch = 90 + (pitch_vehicle - camera_offset)`, i.e. it already
  references pitch to nadir. Measured in `zone_1`'s flight log: **Port
  median 88.11 deg** (n=2,267; range 86.6-89.4) = essentially horizontal
  on a 90-deg-is-horizontal scale, and **Cinema median 43.11 deg**
  (n=2,273; range 41.5-44.3) = ~45 deg down from horizontal. Both match
  the rig as the owner describes it. Discovered by forum mining at owner
  instruction (owner recalled a staff post confirming the convention -
  correct, and it is OndrejTrhan's above). [H2023] (2026-07-26)
  - **SUPERSEDED (same session, within minutes, by reading the written
    logs): "we write pitch from horizontal, so Port is 90 deg wrong and
    Cinema is coincidentally right."** FALSE. I read
    `_get_camera_pitch_offset`'s "degrees down from vehicle forward axis"
    docstring and the flight-log writer, and asserted the defect WITHOUT
    checking the function between them or the actual column values. The
    +90 conversion was already there, and one `grep` of P231C rows
    (88.1 deg, not ~0 deg) refutes the claim outright. Lesson, and it is
    the same one as the earlier contention hypothesis this session: an
    output claim must be checked against the OUTPUT, not inferred from
    two ends of a call chain. Cost: a wrong diagnosis reported to the
    owner and committed. (2026-07-26)
  STILL OPEN after the correction - the import-side settings, which our
  `FlightLogParams.xml` does NOT pin, so both fall to defaults:
  1. **Euler angles order (YPR)** - a documented import setting evaluated
     right-to-left. Our angles assume intrinsic Roll -> Pitch -> Yaw per
     OndrejTrhan; if the default order differs, the composition is wrong
     even though each individual angle is right.
  2. **Camera mount** - offered whenever YPR is included. We already bake
     the camera mount into the angles (adding `camera_offset`), so a
     non-identity default here would DOUBLE-APPLY the mount.
  3. **Near-singular Port geometry**: Port's pitch sits at ~88 deg, within
     2 deg of the 90 deg degeneracy where roll and yaw axes collapse in
     this parameterisation. Small pitch noise then produces large
     attitude swings - a plausible contributor to a component that holds
     mostly Port frames.
  SCOPE — **CORRECTED, see the scope-correction entry below.** I first
  wrote "harmless to every align so far (production aligns ran
  POSITION-ONLY)". That is FALSE: the production params point at the
  13-column format with `ifUseOriAcc=true`, so the 2026-07-24 fresh-run
  aligns DID import orientation at 3/5/3. Only PD-6's cell was
  position-only. Orientation is consumed by BOTH the fresh-run aligns and
  the assembly's `-update`.

- **REVERTED 2026-07-26 (owner: "change lever"). The entry below is
  SUPERSEDED; the code is back to Port (1.0 fwd, 0.0 lat, 1.0 down) and
  Cinema (1.0, 0.0, 0.0), the values two metrically-sound solves validated.
  H2024's nav, flight log and zones are being regenerated from raw under
  the restored geometry.** Original flag follows:
  **DISPUTED — THIS CHANGE RESTS ON RETRACTED EVIDENCE AND SHOULD PROBABLY
  BE REVERTED (flagged 2026-07-26 by a contradiction audit).** The entry
  below cites "|P-C| separation 0.22 m, vertical component 0.00 m, P ~0.17 m
  ahead" as corroboration. Those figures were **already retracted on
  2026-07-25**: they were measured inside hull c0, the **0.175-scale**
  component, so both the separation and its vertical part are meaningless
  (0.22 x 5.7 ~= 1.25 m, which is what the sound solves actually report).
  The RETRACTION entry above validated the ORIGINAL code on two
  INDEPENDENT metrically-sound solves - bow c2 and zone_2 from PD-2b -
  finding **C above P by +1.12 m and +1.03 m** against the code's implied
  +1.00 m, separation 1.21/1.11 m, and concluded "the code's 1.0 m stands,
  corroborated twice".
  So the owner's 2026-07-26 instruction ("roughly the same distance
  forward, the Z in my notes may be wrong") conflicts with the measured
  evidence, and I implemented it while quoting numbers the log had already
  thrown out. CONSEQUENCE: H2024's flight log and its re-batched zones are
  currently built with Port 1 m too HIGH and 0.17 m too far forward. H2023
  is unaffected (it was not re-georeferenced). AWAITING OWNER DECISION;
  if reverted, H2024 needs its flight log and zones regenerated again.
  [H2023] (2026-07-26)

- **Rig lever arms corrected: Port and Cinema are level, not 1 m apart in
  Z.** Owner (2026-07-26): both cameras are roughly the same distance
  forward of the USBL, and the Z figure in the notes was the doubtful
  one. This matches the solve-derived rig-internal geometry already
  recorded - |P-C| separation 0.22 m (IQR 0.21-0.28), vertical component
  **0.00 m** (IQR -0.09..+0.04), P about 0.17 m ahead of C. Applied in
  `_get_camera_offsets`: Port 1.0 m forward / 1.0 m DOWN -> **1.17 m
  forward / 0.0 m down**, Cinema unchanged at 1.0 / 0.0. Removes a
  ~10-sigma-per-Port-frame conflict at the 0.1 m Z accuracy that was in
  force when the error was found. Rig-internal quantities are observable
  regardless of how weakly absolute attitude is constrained, which is why
  this derivation is trusted where the mount-ANGLE derivation was not.
  [H2023] (2026-07-26)

- **CONTAMINATION FLAG: every prior conclusion about whether ORIENTATION
  PRIORS help or hurt was measured through an unverified import path, and
  none of them isolates what was actually being tested.** The orientation
  work above establishes that (a) imported YPR is read in NED with a
  CONFIGURABLE Euler order evaluated right-to-left, (b) a **Camera mount**
  option applies whenever YPR is included, and (c) our
  `FlightLogParams.xml` pins NEITHER - so every orientation cell ran on
  whatever the import defaults are, composing angles in a possibly
  different order than the intrinsic Roll -> Pitch -> Yaw our numbers
  assume, and possibly double-applying a camera mount we already baked in.
  Additionally Port's pitch sits at ~88 deg, within 2 deg of the
  parameterisation's 90 deg degeneracy.
  CELLS AFFECTED (registration counts stand as measurements; the
  ATTRIBUTION to "orientation priors" does not):
  - **PD-0** (13-col + tight YPR 3-5 deg) - already a bad cell for
    changing two variables; now doubly so.
  - **PD-0b** ("orientation at HONEST 15 deg", 109/124, +7 vs baseline,
    "dose-response proven: 5 deg fragments, 15 deg gains"). The ACCURACY
    dose-response may well survive, since weighting is independent of
    composition order, but "orientation helps" really means "these
    particular numbers, composed by an unknown default order, helped".
  - **PD-1b** (Division + orientation@15, 112/124, "gains not additive").
  - **PD-4** (Division + orientation@15 + 1/1/0.1, COLLAPSED to
    669/4540) - already confounded by the sidecar-stripping defect AND by
    memory contention; the unpinned import is a third confound. Its
    reading that "orientation-at-scale is the poison" is not supported.
  - **M-DIV-ORI** (smoke + orientation@15, 118/120).
  - **Interim v2-config policy** "orientation@15 deg is validated on
    SPARSE zones (zone_2 8x, zone_3 +7)" - downgrade from validated to
    PROVISIONAL.
  - **Mount-angle derivation from solved scenes** (zone_3 C~58 deg down vs
    a zone_1 strip C~-42 deg, both with tight IQRs) - already recorded as
    unreliable because position-only georeferencing leaves absolute
    attitude weakly constrained; any re-derivation must pin the import
    settings FIRST or it will inherit the same ambiguity.
  NOT affected: **PD-6 only** among the production aligns (its cell params
  point at a 7-column position-only format), plus all scale-oracle results
  and the rig-INTERNAL geometry (relative axis angle, relative camera
  separation) that the lever-arm correction rests on - those are observable
  regardless of absolute attitude.
  **AFFECTED, corrected 2026-07-26: the 2026-07-24 FRESH RUN.** An earlier
  version of this line claimed the fresh run was position-only. It was not -
  production `FlightLogParams.xml` selects the 13-column YPR format with
  `ifUseOriAcc=true`, so zone_1/2/3 imported orientation at 3/5/3 under the
  same unpinned Euler order. See the scope-correction entry below.
  REQUIRED BEFORE ANY FURTHER ORIENTATION CELL: pin Euler order and camera
  mount explicitly in `FlightLogParams.xml`, then re-run one cheap sparse
  cell (Z3) to see whether the PD-0b gain survives a pinned import.
  [H2023] (2026-07-26)

- **CORRECTION to the contamination-flag scope, and a THIRD candidate for
  the PD-6 scale fix.** I wrote that "production aligns ran POSITION-ONLY,
  so the unpinned orientation import was harmless". That is FALSE for the
  fresh run. The params files differ by format GUID:
  - production `FlightLogParams.xml` -> `{B438A617-...}` = the 13-column
    format whose parser maps **Yaw/Pitch/Roll at indices 7/8/9**, with
    `ifUseOriAcc=true`. So the 2026-07-24 fresh-run aligns (zone_1/2/3)
    DID import orientation, at the then-current **3/5/3** accuracies.
  - PD-6's cell `FlightLogParams_4Q.xml` -> `{0E9850E2-...}`, a 7-column
    position-only format. PD-6 genuinely had no orientation.
  CONSEQUENCE: PD-6 vs the fresh run differs in THREE ways, not two -
  (a) Brown3 -> Division, (b) accuracy columns actually imported, and
  (c) **orientation priors REMOVED**. Since the fresh run is exactly the
  run whose hull solved at scale **0.175** and PD-6 the one that solved at
  **0.982**, "removing tight, possibly mis-composed orientation priors" is
  a live candidate for the scale repair and was never listed. It is also
  mechanically plausible: orientation priors composed under the wrong
  Euler order fight the visual solution on every frame, and this geometry
  maps attitude error into focal/scale error.
  DOES NOT change the bow diagnosis: the bow the owner inspected comes
  from PD-6 (position-only), so its tilt cannot have been caused by
  align-time orientation priors - the assembly's `-update` remains the
  leading suspect. Discovered while pinning the import settings, by
  reading the two params files instead of assuming they matched. [H2023]
  (2026-07-26)

- **OWNER DECISION (2026-07-26): apply orientation priors at alignment
  regardless of the outstanding discriminator test, staying conservative
  on the claimed accuracy.** Rationale given: validated data should not be
  thrown away. Concern raised and overruled, recorded per the working
  agreement: the Euler order and Camera-mount import settings are still
  unpinned, and the correction above makes "tight orientation priors" a
  live candidate for the fresh run's scale collapse - so orientation ON
  with an unverified composition carries a real scale risk. MITIGATIONS in
  force: accuracies are already the conservative **15 deg** for yaw, pitch
  and roll (`_get_camera_pitch_accuracy` returns 15 for P/C, `yaw_acc` and
  `roll_acc` are 15) rather than the fresh run's 3/5/3, and every H2024
  component will be measured with `testing/scale_oracle.py` before it is
  used, so a repeat of the 0.175 failure is caught by evidence rather than
  by eye. [H2024] (2026-07-26)

- **Import settings `ifKGrp` and `ifKmode` cannot be pinned by
  inspection - they are the only plausible carriers of Euler order and
  Camera mount, and their value mapping is undocumented.** The Help
  documents the SETTINGS ("Euler angles order (YPR)", "Camera mount",
  both present whenever YPR is imported) but not their config keys;
  `flightlogs.xml` defines only column mapping; and neither key string
  appears in any file under the RealityScan install, so both are compiled
  into the binary. Current values, unchanged since the template was
  written: `ifKGrp=2`, `ifKmode=0x0`. Guessing a value here would silently
  change orientation handling - the exact failure class under
  investigation - so nothing was changed. TWO WAYS TO SETTLE IT: (1) set
  the two dropdowns in the GUI import dialog, save the params, and diff
  against this template (one minute, needs the GUI); (2) a CLI probe -
  align the smoke fixture with orientation at several `ifKmode` values and
  read the resulting camera attitudes out of the pose XMPs, which is
  fully headless and about 2 min per cell. [H2023] (2026-07-26)

- **NEAR MISS (fixed): five H2024 zones were silently a BLEND of two
  zonings, and were about to be aligned.** After the lever-arm correction
  changed every Port position, a re-batch reused the existing
  `batched_images_by_zone` folder: the batcher's unattended overwrite path
  reuses on the stated premise that "zone recomputation is deterministic
  for the same log+parameters", which was true and never verified. The
  flight log HAD changed, so zone membership changed, and `__copy_files`
  skips files already present but has no way to remove a member the new
  zoning dropped. Result: **12,679 jpgs on disk against 9,834 reported**
  (zone_2 1,537 -> 3,497, zone_5 2,623 -> 3,497), i.e. ~2,845 stale
  images, with the module reporting `Success: True`. Discovered by
  counting files per zone instead of trusting the summary. Fixed by
  making the premise mechanical: `batch_inputs.json` records the flight
  log's sha256 plus the six zoning parameters, and reuse is REFUSED with
  the remedy named when they differ. Contaminated folder removed and
  rebuilt clean - 9,834 jpgs, 1:1 sidecars, totals matching the report.
  LESSON: a reuse/resume path needs an input fingerprint, not a comment
  asserting the inputs are unchanged; and "Success: True" from a stage
  whose output is a directory means nothing without counting the
  directory. [H2024] (2026-07-26)

- **Hull model memory profile, now measurable.** The retry's resource
  trace (`logs/resources_GenerateModel_*.csv`) shows `-calculateHighModel`
  on 3,738 cameras driving the box to its limit: available RAM fell from
  79.4 GB to **3.1 GB within 3 minutes**, commit charge went 19.6 -> 105 GB
  and Windows grew the commit limit from 99.5 GB to ~120 GB to absorb it,
  after which the run oscillated at 87-105 GB committed with 7-32 GB free
  for the next half hour. RealityScan's working set peaked at 62.5 GB.
  Confirmed still doing real work rather than hanging: 9.1 cores busy and
  33% GPU measured over a 20 s window. The bow (656 cams) and torpedo (102)
  completed comfortably; the hull is 5.7x the bow.
  **These figures stand as a MEMORY PROFILE and NOT as the cause of any
  failure.** An earlier version of this entry read them as "memory
  exhaustion INTRINSIC to this component's mesh" and inferred that High
  detail plus `closeHoles` "does not fit in 93.6 GB without paging". The
  retry then failed on `ERROR_DISK_FULL`, not memory, so that inference is
  withdrawn - see the ROOT CAUSE entry below. What survives: the hull does
  page heavily at High detail, which makes it SLOW (step [1/8] alone ran
  far longer than the bow's entire recipe), and the pagefile is only
  6.9 GB. Whether the recipe needs a lever for the hull is therefore still
  open, but it is a THROUGHPUT question, not the explanation for the two
  crashes. [H2023] (2026-07-26)

- **ROOT CAUSE of the hull model failures: the DISK, not memory.** The
  retry ran 143.5 min, got past `closeHoles` (step [5/8], which the first
  attempt died at) and failed at **[6/8] texture generation** with
  `result code 2147942512` = **0x80070070 = ERROR_DISK_FULL**. `D:` had
  reached **0 bytes free**; the driver's own log-snapshot then failed with
  `[Errno 28] No space left on device`, which is what made it unmissable.
  The memory readings were real but incidental: RAM did fall to 3.1 GB, the
  pagefile is only 6.9 GB, and the process was verified doing genuine work
  (9.1 cores, 33% GPU) throughout. Both earlier explanations - concurrent
  load, then intrinsic memory exhaustion - are therefore SUPERSEDED as
  causes of these failures. `:fail` quits WITHOUT saving, so the assembly
  survived intact (parses, no zero-byte files, bow + torpedo models
  present).
  METHOD LESSON, and the sharpest one of the session: I built a resource
  trace hours earlier and instrumented CPU and memory *because memory was
  my hypothesis*. It faithfully recorded RAM falling to 3.1 GB and was
  silent about the disk that actually killed the run. A monitor built
  around one hypothesis will confirm or refute that hypothesis and tell you
  nothing else. Free disk on the project drive is now a trace column with a
  peak-minimum in the summary line. [H2023] (2026-07-26)

- **H2023 workspace physically relocated to `F:` behind a directory
  junction at the old `D:` path.** Owner-approved cleanup deleted
  `RC_projects` (57.1 GB), the superseded `merged` assembly (31.9 GB) and
  `orphan_pickup`/`orphan_pickup2` (17.6 GB), then the remaining 90.6 GB /
  39,235 files moved to `F:\na156_h2023_fresh` in 3.2 min, with
  `D:\na156_h2023_fresh` recreated as a JUNCTION to it. WHY the junction
  rather than a plain move: the saved `.rsproj` stores ABSOLUTE image paths
  that texturing needs, and hard rule 7 says a relocated `.rsalign` hangs
  the instance forever on import - a bare move would have broken both. With
  the junction every historical absolute path still resolves (verified for
  the .rsproj, a component .rsalign, a zone flight log and a real image)
  while the bytes live on F:. Result: **D: 0 -> 197.3 GB free, F: 773.9 GB
  free**. FOR FUTURE SESSIONS: `D:\na156_h2023_fresh` is NOT a real
  directory - if it is ever deleted or recreated, the junction must be
  restored (`New-Item -ItemType Junction -Path D:\na156_h2023_fresh -Target
  F:\na156_h2023_fresh`) or every recorded path in this log breaks.
  [H2023] (2026-07-26)

- **TRUE ROOT CAUSE of all three hull-model failures: RealityScan's CACHE
  DISK, not the project disk.** The instance log - snapshotted for the
  first time thanks to the per-model snapshot added earlier - says it
  outright: `Processing failed: Out of disk space..` during
  `simplify` (step [6/8], after `closeHoles` 125 s and `cleanModel` 230 s
  had both SUCCEEDED). The cache lives at **`D:\rccache`, 1,089 GB**, and
  it refilled the 197 GB freed by the owner-approved cleanup within one
  run. Moving the PROJECT to F: did nothing, because the cache does not
  move with it. Epic's own "Out of Disk Space" page confirms the
  mechanism - "processing cannot continue without freeing up some space on
  it", the process is aborted and "the progress will be lost" - and warns
  **"don't delete the files from your cache folder since this may lead to
  some failures in the project"**, so hand-clearing `rccache` is NOT a
  legitimate remedy. Their sanctioned levers are freeing space on the cache
  disk or changing the cache disk.
  SETTINGS (from `tutorials/setkeyvaluetable.htm`): `appCacheLocation` =
  `SystemTemp` | `Custom`; `appCacheCustomLocation` = path (used when
  Custom); `appAutoClearCache` = retention in days, where 999999 = never
  clear, 0 = clear all, and 3/7/14/30/90 select an age cutoff. `-clearCache`
  is also a CLI command, and requires the project be saved first.
  APPLIED: `startRealityScan.bat` now honours an opt-in `RS_CACHE_DIR` -
  when set it boots with `appCacheLocation=Custom` +
  `appCacheCustomLocation`, and unset keeps RealityScan's default, so
  nothing changes silently. `appAutoClearCache` deliberately untouched:
  retention is owner policy.
  INSTRUMENTATION LESSON, the third variation of the same mistake: after
  the disk-full diagnosis I added a `disk_free_gb` column - and pointed it
  at the drive holding the trace, i.e. the PROJECT drive. It faithfully
  reported 773.9 GB free for the whole run while the CACHE drive went to
  zero. Watching the right RESOURCE is not enough; it has to be the right
  INSTANCE of that resource. [H2023] (2026-07-26)

- **ROVDataConcat is DETERMINISTIC end to end — verified, not assumed.** A
  full forced re-run for H2024 (stage 1 raw extraction over the whole
  expedition, then stage 2 kalman) reproduced **all nine output CSVs
  byte-identically** (sha256 over USBL Atalanta/Hercules, dvl_lat_long,
  octans, sealog_sensors_merged, filtered_datatable, kalman_filtered_data,
  final_datatable, kalman_assessment). Confirmed the work actually re-ran:
  every stage-1 step reported `done` rather than `skipped (resume)`. Worth
  having as a fact rather than a belief, because several "deterministic for
  the same inputs" assumptions failed elsewhere this session (the batcher's
  zone-reuse premise most notably). Also re-confirms that the camera lever
  arm lives entirely in THIS repo's georeference module - it has no effect
  on nav, so a lever-arm change never requires re-running ROVDataConcat.
  [H2024] (2026-07-26)

- **DEFECT (fixed): `main.py` exited 0 when a module REFUSED to run.** On
  `validate_parameters()` returning False the orchestrator logged the error
  and did a bare `return`, which exits 0 - while the module-FAILURE branch a
  few lines below has always used `sys.exit(1)`. So a refused run was
  indistinguishable from a successful one to any caller gating on exit
  status. Discovered because the batcher's new fingerprint guard correctly
  refused to reuse zones built from a different flight log, and the process
  still reported success. Fixed to `sys.exit(1)` and verified by re-running
  the same refusal: now exit 1. NOTE this is the second silent-failure exit
  code found this session, after ROVDataConcat's `main_kalman.py` returning
  0 with a FAILED module - worth checking any other orchestrator here for
  the same shape. [H2024] (2026-07-26)

- **The batcher's input fingerprint WORKS IN ANGER.** After the lever-arm
  revert changed every Port position, the re-batch was refused with
  `Existing batched zones were built from DIFFERENT inputs (changed:
  flight_log_sha256). Reusing them would mix two zonings...`. This is the
  exact near-miss it was written for hours earlier (12,679 images on disk
  against 9,834 reported), now caught mechanically instead of by manually
  counting files. [H2024] (2026-07-26)

- **H2023 HULL MODEL COMPLETE.** Attempt 4 succeeded: `success=True` in
  384.1 min, all eight recipe steps, no errors, project saved plus dated
  copy. The only variable changed from the three failures was the cache
  drive (`RS_CACHE_DIR=E:\rscache`), which closes the loop on the
  disk-not-memory diagnosis. Resource peaks are worth recording because
  they are extreme: **CPU 100%, commit used 142.3 GB, minimum available
  RAM 0.3 GB**, minimum free project disk 672.6 GB, minimum free CACHE
  disk 6,900.5 GB. So the hull DOES run the box to the edge of memory - it
  simply never failed there. All three H2023 components (hull 3,738 / bow
  656 / torpedo 102) now carry models. [H2023] (2026-07-26)

- **CRITICAL: the metric-scale failure REPRODUCED on H2024 zone_3 - 1,192
  cameras at scale 0.236 - on the first production run with ORIENTATION
  PRIORS ENABLED.** Full sweep (`testing/scale_oracle.py`, all 16
  components): zone_1 eight components 0.937-1.119; zone_2 1.086;
  **zone_3 c0 = 0.236 (IQR 0.217-0.253)**; zone_4 five components
  0.983-1.196; zone_5 1.023. Registration looked entirely healthy
  throughout - 8,709 cameras, 82-93% per zone, `Success: True` on every
  zone - which is exactly the blindness the oracle was built for: a
  camera-counting gate passes this dataset.
  This is the SAME failure mode as the fresh-run H2023 hull (0.175) and it
  is the risk that was explicitly raised and overruled when orientation
  priors were switched on ("apply the orientations regardless of test...
  we should not throw away validated data"), with the scale oracle named
  as the mitigation. The mitigation worked on its first outing.
  ATTRIBUTION NOT YET ESTABLISHED - and must not be assumed. This run
  differs from the sound PD-6 run in more than one way: different dataset,
  orientation priors ON at 15 deg, and the unpinned Euler order / camera
  mount. The narrow IQR (0.217-0.253) says it is a clean SIMILARITY error,
  i.e. a whole-component scale collapse rather than drift or a fold -
  consistent with a focal/attitude conflict rather than a bad solve.
  DISCRIMINATOR (cheap, decisive, ~20 min for 1,279 images): re-align
  zone_3 alone with a POSITION-ONLY flight log and the 7-column format
  GUID, exactly as PD-6 was configured, and re-measure. If scale returns to
  ~1.0 then orientation priors under an unpinned Euler order are the cause
  and the priors must come back out until the convention is verified.
  NOTE zone_4 c2 (1.196) and c4 (1.100) also sit outside a +/-10% band, so
  zone_3 may be the extreme of a spectrum rather than an isolated fault.
  [H2024] (2026-07-26)

## Merge acceptance logic — adversarial review (2026-07-27)

Full report: `F:/_copylogs/merge_logic_review.md` (35 confirmed / 11 refuted,
9 agents). The owner asked whether the "hull fused on the first rung with fewer
cameras, then split on later attempts" behaviour is sound. Verdict: the OUTCOME
was right, the STATED MECHANISM is not what executed.

- **THE NEVER-SHRINK INVARIANT IS DEAD CODE AND NEVER FIRED.** In
  `merge_zones.py` every adopted entry's `camera_count` equals its matched
  subset's sum, each input pops exactly once, and `confidence == "exact"`
  requires the remaining set to be empty — therefore `adopted_cams ==
  input_cams` identically and `lost == 0` always. `lost > 0` can only arise when
  attribution is NON-exact, which is already rejected on its own term. The
  clause is vacuous in both directions: it can never reject, and it cannot see a
  camera GAIN either — precisely what `sfmForceComponentRematch` and
  `sfmImagesOverlap:High` exist to produce. On the H2023 hull `adopted` was
  EMPTY (peel 3,738 or 3,737 matches no subset sum of {3026, 714}), so the
  attempt died on the `adopted` term and never reached never-shrink. Every
  earlier statement in this log attributing the hull rejection to never-shrink
  is WRONG; the real gate was exact subset-sum attribution. [H2023] (2026-07-27)

- **The dominant rejection shape records NO reason.** `entry["rejected"]` is
  written only when `adopted` is truthy with `lost > 0`, or when `fused` is
  truthy. The H2023 shape (adopted empty, fused False) sets neither, and
  `camera_delta` is None — so `merge_report.json` shows `workflow_success: true,
  attribution: "ambiguous", adopted_count: 0, camera_delta: null` and no
  rejected key. The 3,740-vs-3,738 deficit appears nowhere in the report. The
  exports-incomplete downgrade records nothing either, and the "ambiguous" label
  OVERWRITES "shrink" when both fire. [H2023] (2026-07-27)

- **`fused` is inferred from the same arithmetic that fails on a lossy fusion**,
  so a fusion is only VISIBLE when its count is an exact input-subset sum. All
  three H2023 rungs therefore reported "nothing fused" about a merge that
  demonstrably did fuse. No code path in the driver can currently assert that
  two components fused. [H2023] (2026-07-27)

- **The 2 (or 3) missing cameras are probably a real solver drop, but are NOT
  yet distinguishable from a harvest artifact — and the ICP follow-up that
  seemed to confirm loss is not independent evidence.** For real loss: the
  deficit VARIES by mechanism (-2 merge, -1/-1 align), and a free re-align is
  already recorded as dropping 1-2 marginal cameras normally; deterministic
  bookkeeping would give a constant deficit. Against: the peel harvest is a
  single PowerShell line doing `Get-ChildItem -Recurse | Move-Item -Force` over
  the ENTIRE images_root, and Windows PowerShell 5.1 exits 0 on non-terminating
  pipeline errors — so `if errorlevel 1` cannot see a partial move, and two
  locked sidecars are a silent -2. Because merged-scene sidecars are ORDINAL
  (B10), a flat `-Force` move also collapses same-stem sidecars arriving from
  different folders. The ICP check matched identity by NEAREST POSITION over
  those same peel poses, so a sidecar lost in the move and a camera dropped by
  the solver are indistinguishable to it.
  SETTLES IT WITHOUT RE-RUNNING A MERGE, from artifacts already on disk: read
  RealityScan's own registered count for the fused component out of the
  attempt's saved `rslog.txt`, or re-import `cluster_*_m_c0.rsalign` FROM ITS
  ORIGINAL EXPORT LOCATION (hard rule 7) into a spare instance and census it.
  3,740 means accounting artifact; 3,738 means real loss. [H2023] (2026-07-27)

- **The peel count is the sole evidence for membership, camera_count AND the
  invariant, and its instrument is never asserted.** Nothing sanitizes the image
  tree before an attempt, and `census_leftover` is recorded but never checked
  (and reads ~0 by construction, since the harvest already moved the sidecars
  out). An inflation of +N can exactly cancel a real loss of -N, yielding
  `confidence == "exact"`, `lost == 0`, and a FALSE ACCEPT whose manifest names
  basenames the component does not contain. [H2023] (2026-07-27)

- **DEFECT IN TONIGHT'S OWN NEIGHBOUR-SCOPING: it re-runs identical subsets and
  is quadratic. FIXED 2026-07-27 before session end.** `exhausted.clear()` after a fusion is
  unconditional, so every previously exhausted target is retried even when its
  neighbour set did not change; and a symmetric pair costs SIX attempts rather
  than three, because target A yields subset {A,B} and then target B yields the
  identical subset. Fix: memoise attempted `frozenset(subset_keys)` and skip
  repeats; on a fusion drop from `exhausted` only the targets that border the new
  component. [H2024] (2026-07-27)

- **DEFECT IN TONIGHT'S OWN SCALE GATE: it blocks exactly the components the
  ladder produced. FIXED 2026-07-27 before session end.** `final_components` never carries an
  `inputs` key, so `apply_scale_gate` falls back to the synthetic fused
  component key, finds no scale record and returns `unmeasured` — which blocks.
  Any merged component is therefore refused a model regardless of its real
  scale. Fix: carry the attributed input keys onto `final_components`, or measure
  the fused component directly. [H2024] (2026-07-27)

- **Two smaller confirmed defects.** (a) A TRUNCATED peel is indistinguishable
  from a complete one: the reader breaks on the first missing or empty
  `identity_r<K>` while the workflow creates that directory before knowing a
  component remains, and both the lap cap and a missing export fall through to
  `exit /b 0`; `expected_peelend_<inst>.txt` is written and never read. (b) The
  bbox tie-break the module docstring promises DOES NOT EXIST — the code takes
  `subsets[0]` and poisons the whole attempt as ambiguous, which with 12
  components makes subset-sum collisions likely and discards genuine fusions.
  [H2023] (2026-07-27)

- **`sfmImagesOverlap:High` as its own ladder rung is not defensible** (owner's
  instinct, corroborated). It only widens candidate-pair search, so it can help
  only where components share content the matcher skipped. Both observed cases
  fall outside that: zero-overlap components never fuse under ANY flag
  [NA167 D1-D3], and the hull DID fuse on every rung, so matching was never the
  constraint. Replacing rung 3 with ORPHAN INCLUSION is mechanically sound —
  orphans are the only thing that can CREATE overlap where none exists, and they
  need FULL image features (component-features and overlaps give an orphan
  nothing, since it belongs to no component). NOTE `-mergeComponents` never adds
  images, so orphans require an `-align` rung, and `MergeZoneComponents.bat`
  currently has NO `-addFolder` at all — the merge scene structurally cannot
  contain an orphan today. [H2024] (2026-07-27)

- **The border margin is applied to BOTH bboxes**, so
  `DEFAULT_BORDER_MARGIN_M = 10.0` treats components up to **20 m** apart as
  bordering. Every description of this as a "10 m-expanded bbox", including
  several in this log, understates the reach by 2x. Pinned by
  `testing/test_merge_scope.py`. [H2024] (2026-07-27)

- **H2024 merge, killed at owner request after cluster_0 exhausted all three
  rungs with no acceptance.** cluster_0 was `zone_2_c0` + `zone_3_c0` +
  `zone_5_c0` (4,975 cams) — and it contained the 0.236-scale `zone_3_c0` in
  every attempt, so the run cannot tell us whether the two sound siblings would
  have fused alone. That is the concrete cost of all-at-once scoping and the
  reason neighbour scoping was implemented. cluster_1 (12 components, 3,483
  cams, 7 of them zone_1 fragments) had just begun attempt 1; worst case was
  3 x 11 = 33 attempts. Partial output preserved at
  `F:/na156_h2024/merged`; `aligned_components` untouched (16 components).
  [H2024] (2026-07-27)

- **H2024 zone component counts, for the record** (the merge did NOT create
  components — all 16 came from the aligns): zone_1 **8** comps / 2,574 cams;
  zone_2 1 / 1,415; zone_3 1 / 1,192; zone_4 **5** / 1,160; zone_5 1 / 2,368.
  Twin-drop removed `zone_1_c3` (251 cams, no unique images) leaving 15
  survivors. The fragmentation was zone_1 and zone_4, NOT zone_5. [H2024]
  (2026-07-27)

## Per-attempt `rslog.txt` snapshots are NOT reliably the attempt's own log (2026-07-27)

NOT A NEW MECHANISM. The overwrite hazard is already known and commented in
`merge_zones.py` at the auto_model loop ("RealityScan overwrites
`Temp\RealityScan.log` when the next instance starts"), learned from the
2026-07-26 hull crash. What is new is that it has demonstrably corrupted a
MERGE ATTEMPT's snapshot, and which artifact.

- **A saved `rslog.txt` can be a DIFFERENT run's log.** Discovered by reading
  `F:/na156_h2023_fresh/merge_verify/cluster_0/attempt_1_merge_georef/` at the
  start of the 2026-07-27 review session: its `cluster.complist` names the two
  H2023 components `zone_1_c0` + `zone_1_c1`, and its identity harvest is
  unambiguously H2023 (`identity_r0` 3,737 files, `r1` 3,026, `r2` 714) — but
  the `rslog.txt` filed beside them records `importComponent` of ELEVEN H2024
  components (`zone_1_c0/c1/c2/c4/c5/c6/c7` + `zone_4_c0..c3`). The reciprocal
  case is in the same run: `F:/na156_h2024/merged/cluster_0/attempt_3_align_
  rematch_high_overlap/rslog.txt` contains NO `importComponent` line at all.
  MECHANISM (strongly indicated by timestamps, not directly instrumented):
  `snapshot_rs_log` copies RealityScan's global per-launch log AFTER the
  workflow returns, and two merge drivers overlapped — H2024 `cluster_0`
  attempt_3 ran 05:58:54–06:17:46 while the H2023 `merge_verify` complist was
  written at 06:14:11. RealityScan truncates that log at each launch, so the
  saved file is a SPLICE: `merge_verify`'s process wrote boot+imports, the
  H2024 `cluster_1` process launched at 06:17:47 and truncated the file, then
  `merge_verify` kept appending its saves and peel exports into it. Head and
  tail of one `rslog.txt` therefore belong to different runs.
  CONSEQUENCE: the first half of the open
  "settle the 2 missing cameras from artifacts on disk" plan — read
  RealityScan's own registered count out of the attempt's `rslog.txt` — is
  NOT trustworthy on these artifacts. Re-importing `cluster_*_m_c0.rsalign`
  from its original export location and censusing it remains valid.
  A snapshot must be validated against a run-unique token (the attempt's own
  complist paths) before any number is read out of it. [H2023][H2024]
  (2026-07-27) ESTABLISHED

- **The H2023 hull merge scene KEPT its source components alongside the fused
  one.** Same artifact: the peel harvest of the 2-input merge (3,026 + 714 =
  3,740) yielded THREE components — 3,737 / 3,026 / 714 — so
  `-mergeComponents` added a fused component without consuming its inputs.
  That is why `attribute_result` found exact subset sums for the two originals
  and none for 3,737, reported `fused: false`, and rejected. It also means the
  "-2 vs -3 varies by mechanism" evidence for a real solver drop is weaker than
  recorded: 3,737 here is the fused component's own size, measured while both
  parents were still in the scene. Still does not settle real-loss vs
  harvest-artifact — the re-import census does. [H2023] (2026-07-27) ESTABLISHED

## The peel harvest cannot cross a directory junction (2026-07-27)

- **PowerShell 5.1 `Get-ChildItem -Recurse` does NOT descend into junction
  CHILDREN, and the peel harvest is built on it.** Measured directly on the
  H2024 v2 run: `F:/na156_h2024_v2/batched_images_by_zone` (a real directory
  holding five per-zone junctions to the shared tree) returned **0** `.xmp`
  files under `-Recurse`; the same tree through its real path returned
  **9,835**. Consequence: all five `identity_r<K>` directories of every merge
  attempt were created and left EMPTY, `peel_counts_from` returned `[]`,
  `attribute_result` got nothing to attribute, and all 15 attempts recorded
  `attribution: ambiguous, adopted_count: 0, camera_delta: null` — the exact
  no-reason rejection shape already logged for H2023. 155 minutes of correct
  GPU work was discarded by a blind instrument. [H2024] (2026-07-27) ESTABLISHED

- **The ALIGN harvest survived the same layout; only the MERGE harvest died.**
  AlignZone.bat is handed the zone folder itself — the junction IS the
  enumeration root, and PowerShell resolves a junction it is pointed at
  directly — so every v2 align manifest is complete (members == camera_count,
  bbox present, 14/14 components). MergeZoneComponents.bat is handed the
  PARENT of the zone folders, so the junctions are children and are skipped.
  Same tree, same tool, opposite outcome depending on where enumeration
  starts. Python's `os.walk` crosses junctions in both cases, which is why
  `ensure_calibration_sidecars` reported correct coverage throughout and gave
  no warning. [H2024] (2026-07-27) ESTABLISHED

- **SUPERSEDED AS A CAUSE (2026-07-27, same day).** The junction fact above is
  TRUE and reproducible, but it is NOT why the peel was empty. The merge was
  re-run with the REAL image tree (`assert_harvestable` verified no
  reparse-point children) and produced the IDENTICAL result: `peel=[]` on all
  18 attempts (cluster_0 x3, cluster_1 x15), all `identity_r<K>` empty.
  NOTE the re-run only cleared the READ side: the v2 components were still
  exported from junction paths, so the merged scene's images still resolved
  through the junction and the WRITE side was never tested. 157 more minutes
  spent on a
  mechanism I confirmed but never linked to the symptom. The junction entry
  stays as a real Windows trap; it is not the explanation. [H2024]
  (2026-07-27) SUPERSEDED

- **MEASURED, the actual failure: `exportXMPForSelectedComponent` completes in
  a merge scene and writes NOTHING.** In `merged2` attempt 1 the log shows
  `exportXMPForSelectedComponent` -> "Exporting Registration completed in
  8.758 seconds", yet a sweep of the whole of `F:` found **zero** `.xmp`
  written after the run began, and the image tree holds 9,835 sidecars of
  which 0 carry `xcr:Position` - the exact string the harvest filters on. So
  the harvest is not failing to FIND pose sidecars; none are ever created.
  Ruled out by measurement: the merge scene DOES contain images
  (`Added 1407 images` / `1217` / `2241`), so "an imported component carries no
  images" is not the reason. [H2024] (2026-07-27) ESTABLISHED

- **The ALIGN harvest, by contrast, is exactly correct** - which is what made
  the merge failure invisible for so long. zone_1's laps are
  2619/985/593/248/133/64/0, whose successive differences are
  1634/392/345/115/69/64 - reproducing all six component sizes to the camera.
  Pose sidecars exist during an align because the align itself wrote them;
  the peel then moves every one of them out, leaving the tree pose-free.
  A later merge therefore starts with nothing to harvest. [H2024]
  (2026-07-27) ESTABLISHED

- **RESOLVED BY PROBE: the cause is the JUNCTION, on the WRITE side.** Four
  BASELINE components (real image paths) were merged through the unchanged
  workflow with the same image tree, same harvest root, and the same 9,835
  restored calibration sidecars in place. Result: `identity_r0` 267 files
  (= 116+94+57, the exact camera count), ordinal-named `00000.xmp`..., all
  pose-bearing; `r1` 116, `r2` 94, `r3` 57, `r4` 0; attribution EXACT;
  `cluster_0: fused 3 -> 1` ACCEPTED; assembly built. So the entire
  export -> harvest -> attribute -> accept chain is sound. The ONLY difference
  from the failed v2 runs is that v2's components were exported by aligns
  rooted at a junction path, baking `F:\na156_h2024_v2\batched_images_by_zone\
  zone_N\...` into every `.rsalign`; RealityScan writes no XMP sidecars when
  the scene's images resolve through a reparse point, and reports success.
  ELIMINATED by the same probe: the calibration-sidecar restoration is NOT the
  cause. NOTE the junction was never necessary - `--r_input` and `--output_dir`
  are independent, so aligning FROM the real tree INTO a separate output
  protects a baseline just as well. [H2024] (2026-07-27) ESTABLISHED

- **FIX VERIFIED: de-junctioning the v2 image tree restores the whole chain.**
  The five per-zone junctions were replaced with real directories - `.jpg`
  HARDLINKED (9,835 files, 35.8 GB, same volume, 0.05 GB actual cost), `.xmp`
  and flight logs COPIED (deliberately not hardlinked: a shared inode would let
  a v2 write corrupt the baseline tree's sidecar). Recursive enumeration through
  the v2 path went 0 -> 9,835 sidecars, and `fsutil hardlink list` confirms one
  inode per image. A confirmation merge over three UNCHANGED v2 components
  (zone_1 c1+c4+c5, 525 cams) then produced peel [525, 392, 69, 64] - exact
  camera count, exact subset sums - and `fused 3 -> 1` ACCEPTED. No re-align
  was needed; the v2 components were never the problem, only the paths baked
  into them. [H2024] (2026-07-28) ESTABLISHED

- **THE HULL DOES FUSE. It is the ACCEPTANCE ARITHMETIC that rejects it.**
  With the instrument finally working, cluster_0 (zone_2 1,407 + zone_3 1,217 +
  zone_5 2,241 = 4,865) produced peel [4860, 2241, 1407, 1217] on rung 1 and
  [4851, 2241, 1407, 1217, 5] on rungs 2-3. So RealityScan fused **4,860 of
  4,865 cameras into one component** every time. It was rejected because 4,860
  is not an exact subset sum of {2241, 1407, 1217} (= 4,865): `attribute_result`
  returned `ambiguous`, no adopted entry had >= 2 inputs, so `fused` evaluated
  False and `accept` never fired. The three parents each attributed to
  themselves exactly, which is why the attempt still recorded `adopted=3,
  delta=0` - a rejection that looks like a clean no-op in the report.
  This is precisely the defect the 2026-07-27 merge review recorded and which
  was never fixed: "`fused` is inferred from the same arithmetic that fails on
  a lossy fusion, so a fusion is only VISIBLE when its count is an exact
  input-subset sum." A 5-camera loss out of 4,865 (0.10%) is enough to hide it.
  CONTRAST cluster_1, where both fusions were exact and both were accepted:
  attempt 1 peel [1767, 1634, 69, 64] (1634+69+64 = 1767) and attempt 5 peel
  [1456, 576, 358, 345, 177] (576+358+345+177 = 1456). Exact fuses, lossy does
  not. FIX REQUIRED: a signed bounded-loss tolerance inside `attribute_result`
  (HANDOFF loose end #3 - "a bounded-loss flag is INERT without that"). This is
  an ACCEPTANCE-SEMANTICS change on a deliverable and needs an owner decision,
  not a silent default. [H2024] (2026-07-28) ESTABLISHED

- **OBSERVATION, not yet explained: attempts that re-import a previously fused
  component harvest NOTHING.** cluster_1 attempts 2-4, whose scenes contained
  `cluster_1_m_c0.rsalign` from attempt 1, all recorded `identity_r0: 0`, while
  attempts 1 and 5 - neither of which contained a previously fused export -
  harvested normally. Consistent with B10's rule that identity is only
  harvestable from the original aligning scene, but not established. Do not
  build on this without a probe. [H2024] (2026-07-28) OPEN

- **`MergeZoneComponents.bat` refuses to ASSEMBLE a single component.** The
  `component_count LSS 2` guard at lines 80-83 is applied to every mode,
  including `assemble`, where one component is a perfectly valid deliverable
  (import, georeference, save). The confirmation merge fused 3 -> 1, so the
  assembly stage aborted with `ERROR: need at least 2 components, found 1` and
  merge_zones.py exited 1 AFTER a completely successful ladder. Latent for a
  multi-cluster run (N clusters yield >= N final components, so 2 clusters can
  never trip it) but it means a fully-converged single-feature dive cannot
  produce its assembly project. Fix: exempt assemble mode from the >= 2 check.
  APPLIED 2026-07-28: assemble mode now requires >= 1, every other mode still
  requires >= 2. Verified three ways via `cmd /c` with nothing else running -
  1 component + assemble proceeds past validation and boots; 1 + merge exits 1
  with "need at least 2 components to merge, found 1"; 0 + assemble exits 1.
  Both reject paths return 1, not 0, because they use the existing top-level
  `goto :argfail` rather than an `exit /b` inside a parenthesised block (the
  cmd trap in section 8). File re-verified pure CRLF (342 CRLF, 0 bare LF), and
  every .bat/.vbs under RS_CLI re-checked. [H2024] (2026-07-28) ESTABLISHED

## H2024 v2 deliverable + the model-naming collision (2026-07-28)

- **FINAL H2024 DELIVERABLE: `merged5`, 68.3 min, exit 0.**
  `F:/na156_h2024_v2/merged5/assembly/H2024_V2_Assembly.rsproj` - TWO
  components, 8,475 cameras, georeferenced, uniquely named and therefore
  model-ready. Dated copy:
  `F:/na156_h2024_v2/RC_projects/NA156_H2024_V2_merged_20260728.rsproj`.
  | component | cameras | origin |
  |---|---|---|
  | `cluster_0_a2_c0` | 4,860 | the HULL - all three of zone_2+zone_3+zone_5 |
  | `cluster_1_a3_c0` | 3,615 | all eight zone_1+zone_4 fragments, zero loss |
  The ladder behaved exactly as designed. cluster_0 rung 1 (merge_georef)
  peeled [4854, 2241, 1407, 1217, 5] - an 11-camera loss INSIDE the 12-camera
  budget, but the stray 5-camera fragment made attribution `ambiguous`, so it
  was rejected on the attribution term rather than the loss term; rung 2
  (align_rematch) peeled [4860, 2241, 1407, 1217], `exact`, 5-camera loss,
  ACCEPTED. cluster_1 consolidated progressively across three accepted
  fusions - 3->1 (1,767), 5->1 (3,039), 2->1 (3,615) - every one exact with
  ZERO loss. Half the wall-clock of merged4 (68 vs 122 min) because an
  accepted rung short-circuits the rest of the ladder. [H2024] (2026-07-28)
  ESTABLISHED

- **SUPERSEDED by merged5: `merged4`, 121.8 min, exit 0.** Kept only as the
  record of the naming collision below; do NOT model from it.
  `F:/na156_h2024_v2/merged4/assembly/H2024_V2_Assembly.rsproj` holds FOUR
  components totalling 8,474 cameras - cluster_0 fused all three of its inputs
  into **one 4,859-camera component (the hull)** with a 6-camera loss inside
  the 12-camera budget; cluster_1 yielded `cluster_1_a1_c0` (1,767, fused),
  `cluster_1_a5_c0` (1,456, fused) and `zone_1_c1` (392, unfused). All 14 input
  components PASS the 0.90-1.10 scale band. This is the shape the owner
  predicted: one very large component plus several smaller surveyed parts.
  [H2024] (2026-07-28) ESTABLISHED

- **MODEL-HANDLING BUG: two accepted fusions in one cluster export files with
  the SAME stem, so the assembly holds two identically-named components.**
  `-importComponent X.rsalign` names the in-scene component `X`, and
  `GenerateModel.bat` selects its target with `-selectComponent <name>`.
  merged4's assembly imported
  `cluster_1/attempt_1_merge_georef/cluster_1_m_c0.rsalign` AND
  `cluster_1/attempt_5_merge_georef/cluster_1_m_c0.rsalign` - different
  directories, identical stem - so the saved project contains two components
  called `cluster_1_m_c0`. Camera counts are correct (4859+392+1767+1456 =
  8474); the defect is purely identity, and it would send a per-component model
  run at whichever component RealityScan resolves first, silently. FIX APPLIED
  AND VERIFIED: the workflow is now handed `<tag>_a<attempt>` as its export
  name, so the file stem, the manifest `component`, and the in-scene name are
  one unique string. merged5's assembly imports
  `cluster_0_a2_c0.rsalign` and `cluster_1_a3_c0.rsalign` - distinct stems, and
  its rslog confirms both loaded with the expected counts (4,860 and 3,615).
  merged4 predates the fix and is NOT model-ready. [H2024]
  (2026-07-28) ESTABLISHED

- **`-selectModel` matches on EXACT name - the prefix hazard is not real.**
  Checked because `GenerateModel.bat`'s cleanup loop deletes `<tag>_HighPoly`
  while `<tag>_HighPoly_Textured` must survive. en-US `allcommands.htm`:
  "selectModel modelName - Select a model with the specified name", and the
  H2023 PD6 deliverable confirms it empirically: its cleanup ran and all three
  kept models (`_HighPoly_Raw`, `_HighPoly_Textured`, `_Simplified_Textured`)
  survived. No change needed. [H2023] (2026-07-28) ESTABLISHED

- **Deprecation sweep (2026-07-28).** `process_h2023.py` is already gone.
  DEAD, zero callers anywhere in the repo: `scan_pose_sidecars`,
  `members_from_sidecars`, `_resolve_image_basename` and `_POSE_TAG` in
  `modules/component_manifest.py` (~80 lines) - the old HANDOFF nit said
  "verify before deleting"; now verified, left in place for an owner call.
  Zero code references but documented and intentional: `SequentialAlignGrow.bat`,
  `AlignImageList.bat`. Deprecated but still used by `run_zone9_tests.py`:
  `AlignImagesFromFolder.bat`. NOT dead, a documented compatibility shim:
  `testing/scale_oracle.py`. The two `RealityCapture` hits in code are
  historical comments, allowed by the naming rule. (2026-07-28)

- **`-mergeComponents` retains its input components alongside the fused one -
  now confirmed on a controlled case.** The probe's peel was
  [267, 116, 94, 57]: the fused component PLUS all three unconsumed parents.
  Attribution handles this correctly when peel data exists (267 is the exact
  subset sum of the three, so confidence is `exact` and the fusion is
  adopted). This independently reproduces the H2023 hull observation recorded
  above. [H2024] (2026-07-27) ESTABLISHED

- **SUPERSEDED HYPOTHESIS (resolved same day by the probe above).**
  `-exportXMPForSelectedComponent` may only cover images from the LAST
  IN-SESSION ALIGNMENT (the documented `-exportXMP` limitation), so a
  `-mergeComponents` scene exports zero and reports success. If true, it also
  means the H2023 `merge_verify` peel (3,737 / 3,026 / 714) was moving STALE
  pose sidecars left in the tree by an earlier operation, not that attempt's
  output - which would make every merge-mode peel count in this log an
  artifact. DECISIVE CHEAP TEST: import two small v2 components (zone_1_c4 69
  cams + zone_1_c5 64 cams), `-mergeComponents`, then
  `-exportXMPForSelectedComponent`, and watch the image tree for any file
  containing `xcr:Position`. ~10 minutes, no full merge required. [H2024]
  (2026-07-27) OPEN

- **The merge DID fuse; only the accounting failed.** `cluster_0`
  attempt 1 imported exactly the three components named in its own
  `cluster.complist` (zone_2_c0 + zone_3_c0 + zone_5_c0) and its `rslog.txt`
  records `-mergeComponents` followed by **"Finalizing 1 component"**. The log
  was validated against the complist first, per the run-unique-token rule
  above; nothing ran concurrently this time. So a three-way fusion of 4,865
  cameras was performed and then reported as three "unfused input"
  components. MITIGATION: pass merge_zones.py the REAL images root, never a
  path whose children are reparse points. STRUCTURAL FIX WORTH DOING: the
  harvest should assert it moved a non-zero number of sidecars when the
  component it just exported is non-empty — an empty peel is currently
  indistinguishable from a legitimately empty scene. [H2024]
  (2026-07-27) ESTABLISHED

- **H2024 v2 re-align closed the metric-scale crisis.** `zone_3_c0` went from
  **0.236 FAIL** to **0.969 PASS** (IQR 0.147); the other two baseline
  failures also cleared (`zone_1_c2` 1.127 -> 1.081, `zone_4_c2` 1.196 ->
  0.919). All 14 v2 components now pass the 0.90-1.10 band. CAUSE NOT
  ESTABLISHED — the re-align changed several things at once (restored
  calibration sidecars, fresh solve, the 61723e4 code changes), and align
  fragmentation is already on record as nondeterministic. Do not attribute it
  to any single change without a controlled cell. [H2024] (2026-07-27)
  ESTABLISHED

## merged5 cluster_1 was a rigid glue, and the gate that allowed it (2026-07-28)

- **merged5's `cluster_1_a3_c0` (3,615 cams) is NOT a content fusion - it
  packed eight disjoint objects into one container.** Owner challenge,
  verified by forensics over the manifests: of cluster_1's 28 component
  pairs, exactly ONE (`zone_1_c2` <-> `zone_4_c1`, 343 shared basenames)
  shares any imagery; the other seven components relate only through
  TRANSITIVE bbox adjacency under the 10 m-margin border gate (effective
  reach 20 m, both boxes expanded). All three accepted cluster_1 attempts
  were `merge_georef` (`-mergeComponents` + `sfmMergeGeoreferencedComponents`)
  and RealityScan's own log reported 'Finalizing 3', then '7', then '8'
  components while the arithmetic scored each attempt as an exact-sum
  fusion with zero loss. CONTRAST the hull: its accepted rung was `align`,
  'Finalizing 1', and it LOST 5 cameras - real joint solving. Zero loss on a
  zero-shared-imagery "fusion" is the signature of co-location, not
  registration. GenerateModel's keep-largest-connected-component step would
  have deleted every smaller object from a model of that container.
  CAVEAT: the exact semantics of 'Finalizing N' are NOT established -
  recorded per attempt now (`rs_finalizing`), probe queued. [H2024]
  (2026-07-28) ESTABLISHED

- **The gate rework (owner uniqueness criterion): components belong in one
  merge scene ONLY when they share imagery or their bboxes TRULY overlap.**
  `pair_gate=overlap` is the default; `border` retains the old 10 m-margin
  adjacency for comparison. Additionally, `-mergeComponents` rungs are only
  admitted when the SHARED-IMAGE graph spans the whole subset (merge fuses
  through camera identity; align fuses through content) - any-pair sharing is
  not enough, since a merge rung glues every component in the scene
  indiscriminately. Empty-peel invariant added: an empty peel beside a
  non-empty export now ABORTS the run as an instrument failure instead of
  being scored as "nothing fused" (the shape that silently discarded 5h12m
  across two junction-blinded runs). (2026-07-28)

- **Non-hull re-run under the new gate: both fusions were content-driven and
  exact.** The 8 components partition into 5 clusters (vs ONE under the
  border gate). `{zone_1_c2, zone_4_c1, zone_4_c2}` does not span on shared
  imagery, so it ran align-only - and align fused ALL THREE: peel
  [880, 358, 345, 177], 880 = 345+358+177 exact, zero loss. So `zone_4_c2`
  genuinely belongs to that object (content proved what the bbox suggested).
  `{zone_1_c4, zone_1_c5}` (zero shared imagery, true bbox overlap) also
  fused by align: peel [133, 69, 64], exact. Projected finals: 5 non-hull +
  hull = 6 total against the owner's nominal 7 - the difference is exactly
  z4_c2 fusing INTO the c2/z4_c1 object rather than standing alone. [H2024]
  (2026-07-28) ESTABLISHED

## Cross-session incident + exploration-session integration (2026-07-28)

- **`RS_INSTANCE` was never an input.** `realityscan_cli.py` resolved the
  instance from constructor arg -> rs_settings.json -> default and only ever
  WROTE the env var for the .bat layer, so every driver exporting
  `RS_INSTANCE` was decorative - it worked because rs_settings said RS1. An
  exploration session running the overlap probe FROM this checkout believed
  it was on RS2 and ran on RS1 (its own audit #19: it could have -quit a live
  production instance; no harm only because the machine was verified clear).
  FIX APPLIED: env var now resolves between constructor arg and settings.
  The same session overwrote rs_settings.json's `merge` section with probe
  paths (`G:\zone_probe\...`); restored from this session's known values.
  (2026-07-28) ESTABLISHED

- **The overlap-donation defect is CONFIRMED against the artifact, and fixed.**
  Verified directly from the on-disk per-zone flight logs (not the audit's
  log inversion): H2023 zone_1 holds 4,540 of 4,598 unique images - 98.7% of
  the dive - spanning ALL THREE co-visibility blocks, with 756 images
  structurally unable to match its own main block; 918 duplicate copies
  (20.0%) across the tree. Cause: `np.argsort(score)[:overlap_size]` sized
  by the RECEIVER with no cap against the donor pool. FIX: symmetric cap
  (at most overlap% of receiver AND of donor pool) plus an optional absolute
  distance ceiling (`batch_overlap_max_distance_m`, default 0 = off - the
  band width is deliberately unsettled pending the overlap probe). 5 tests
  drive the real zoning code on synthetic strips. [H2023] (2026-07-28)
  ESTABLISHED

- **The batcher's "~3 h zone computation" was a blocked plt.show() the whole
  time.** Actual compute measured at 1.35 s for 8,197 points. The isatty()
  gate added earlier did not close it because isatty() LIES under hidden
  consoles (this repo's own Windows-traps list) - which is why a "gated" run
  still spent 2 h 53 min between its two figure saves, and why the 28.9-min
  run looked like an unexplained outlier. plt.show() is now opt-in only
  (`RS_SHOW_PLOTS=1`); the figures were always saved as PNGs regardless.
  SUPERSEDES HANDOFF loose end #10's "worth hunting" framing - hunted, found,
  fixed. (2026-07-28) ESTABLISHED

- **Audit fixes applied from the exploration session's 27-finding audit**
  (report: `F:/_copylogs/code_audit_2026-07-28.md`; claims re-verified here
  before changing anything): #5 `--scale_min/--scale_max` never reached the
  verdict - every band was baked at 0.90/1.10 while EVALUATION_READY printed
  the operator's values (fixed; test pins the wiring end to end). #6 geoall
  pitch ACCURACY was a stale prefix chain contradicting MOUNTS - WCA got 10
  vs 15, Zeuss 10 vs 30, and PD-0 shows over-tight orientation accuracy
  fragments the solve (fixed; parity test extended). #7 a zone that RAISED
  vanished from the align tally - neither Succeeded nor Failed, so nine
  raising zones out of ten still reported exit 0 (fixed: a raise records a
  failed zone). #4 GenerateModel `:try_delete_model` used a single short
  wait, so a no-op select on a missing intermediate left the FINAL TEXTURED
  MODEL selected for the delete that followed; both its error moves also
  launder ALL codes and 12 iterations overwrote the evidence file (fixed:
  double-wait shape, save BEFORE the cleanup loop, per-model evidence names;
  whitelist redesign queued). (2026-07-28)

- **The scale gate cannot measure FUSED components - by construction - and it
  correctly blocked them, including the hull.** In the final-assembly run all
  three fused components came back UNMEASURED while every unfused original
  passed: a merge-scene `-exportXMPForSelectedComponent` writes ORDINAL
  sidecars (B10) with no image identity, so the stem-pairing oracle has
  nothing to join on. The gate did its job - silence is not evidence - but it
  would have left the hull unmodelled. [H2024] (2026-07-28) ESTABLISHED

- **Correspondence-free scale measurement for fused components (quantile
  ratio), validated both directions.** Under a similarity transform, sorted
  distances-from-centroid of the same camera multiset correspond
  rank-for-rank, so ratios of matching quantiles (5th-95th, trimmed) between
  the solved cloud (ordinal pose sidecars in the fused component's
  identity_r0 - LOCAL frame, irrelevant since distance ratios are
  rigid-invariant) and the nav cloud give median + IQR without any pairing.
  TWO TRAPS hit on the way: (a) Position is an ELEMENT
  (`<xcr:Position>x y z</xcr:Position>`) in current exports, attribute form
  only in older ones; (b) a fused manifest's `images` is the unique-basename
  UNION, but the scene holds one camera per input OCCURRENCE (880 cameras
  over 537 unique basenames on cluster_1), so the nav multiset must be the
  CONCATENATION of the attributed input manifests' members. VALIDATION:
  known-good zone_1_c1 measures 1.045 vs the stem oracle's 1.023 (same
  verdict, 2.2%); the hull's real clouds shrunk by 0.236 FAIL at 0.235.
  ALIGN-scene identity_rK dirs are CUMULATIVE (rK = laps K..end), unlike
  merge scenes where rK is component K alone - component K's own sidecars
  are the stem difference rK minus rK+1. [H2024] (2026-07-28) ESTABLISHED

- **THE FUSED DELIVERABLES ARE METRICALLY SOUND - measured directly, not
  inherited.** `cluster_0_a2_c0` (the hull, 4,860 cams) scale **0.997**,
  IQR width 0.014; `cluster_1_a1_c0` (880) **1.000**, IQR 0.029;
  `cluster_4_a1_c0` (133) **0.980**, IQR 0.077. This closes the
  EVALUATION_READY caveat that the assembled deliverable's scale was
  unmeasured - for fused components it now is. [H2024] (2026-07-28)
  ESTABLISHED

## Final review + owner notes applied (2026-07-29)

- **SUPERSEDED detail in the audit-#4 entry below/above:** the
  "save BEFORE the cleanup loop" belt-and-braces WAS applied, then REMOVED
  the same day at the owner's direction - saving with ~15 models live is the
  inordinate-save case (measured: zone_1_c0's saves cost ~81 GB with it).
  The deletion-race protection is the double-wait in `:try_delete_model`
  alone, which is sufficient. Dated RC_projects copies are DEFERRED to one
  end-of-project `SaveProjectCopy.bat` call; model workflows run with
  RS_PROJECTS_DIR unset. (2026-07-29)

- **Final adversarial review (4 dimensions, 24 agents): 20 confirmed, 0
  refuted; all applied.** Highest-value: (a) the new
  `batch_overlap_max_distance_m` parameter was MISSING from the reuse-guard
  fingerprint - a re-run with a new ceiling would have silently reused zones
  built without one, the exact fail-open the guard closes; (b) two of this
  session's own regression tests re-implemented driver logic instead of
  driving it (the audit-#17 shape recurring) - the accept decision, loss
  budget, export naming and mechanism filter are now pure functions
  (`acceptance_verdict`, `loss_budget`, `fused_export_name`,
  `effective_ladder_for`) called by merge_cluster and exercised directly;
  (c) drivers left ask()-backed merge options unpinned - on a console the
  child's input() blocked forever on an invisible prompt, detached it
  silently inherited another session's rs_settings values; every option is
  now pinned and every driver subprocess gets stdin=DEVNULL; (d) the
  phase-skip in run_h2024_final treated a PARTIAL merge_report.json as
  terminal (merge_zones flushes per cluster) - now requires the assembly
  section; (e) assemble_only routed inputs through twin-drop, contradicting
  carried-as-is - it now bypasses partitioning entirely; (f) the harvest
  guard only checked TOP-LEVEL children for reparse points - now recursive;
  (g) ExportDeliverables dropped delayed expansion ('!'-path corruption),
  sweeps Model 1-9, and names evidence files per model. (2026-07-29)

## Export probe facts (2026-07-29)

- **`<comp>_HighPoly_Raw` does NOT survive the model recipe - the docstring's
  "models kept" list has been wrong since 2026-07-23.** Probed on the real
  assembly: `-selectModel cluster_4_a1_c0_HighPoly_Raw` -> err:5601 'not
  found'. Mechanism: step [2/8] RENAMES the selected model to `_Cleanup1`
  when the marginal filter fires, so the raw NAME leaves the project; the
  same rename chain is why `-selectModel <tag>_HighPoly` missed in every
  component's cleanup loop (it had become `_HighPoly_Textured` at [6/8]).
  The models that actually persist per component: `_HighPoly_Textured`,
  `_Simplified_Textured`, plus one default-named residual. QUEUED recipe fix
  if raw retention is wanted: duplicate the model after [1/8]
  (`-duplicateSelectedModel` exists) before the filter chain touches it.
  Export consequence: the dense PLY falls back to `_HighPoly_Textured`, the
  densest model guaranteed to exist. [H2024] (2026-07-29) ESTABLISHED

- **A load can fail on a stale `<name>.rsproj.new`** - an interrupted GUI
  save leaves the temp beside the project and the next headless `-load`
  reports warning-class 0x82000017 while still completing; the error channel
  then aborts the workflow. Setting the temp aside (rename, reversible)
  cleans the load. The owner's 12:44 GUI save was the source; the main
  .rsproj (08:01, post-models) was intact. [H2024] (2026-07-29) ESTABLISHED

- **By-parts exports verified on the real assembly**: OBJ 4 parts + per-part
  MTL + u1_v1 textures + .rsInfo (exactly Nira's expected layout), FBX 4
  parts + textures; ~35-38 s each on the 133-cam component. Exactly ONE
  default-named residual existed in the whole six-component project
  ('Model 1' - swept and saved), not one per component as hypothesised.
  [H2024] (2026-07-29) ESTABLISHED

## H2024 MODELS COMPLETE (2026-07-29)

- **All six components modelled from one assembly project.** Times and
  directly-measured scale:

  | component | cams | scale | model time |
  |---|---:|---:|---:|
  | `cluster_0_a2_c0` (HULL) | 4,860 | 0.997 | 338.3 min |
  | `zone_1_c0` | 1,634 | 1.084 | 249.3 min |
  | `cluster_1_a1_c0` | 880 | 1.000 | 122.8 min |
  | `zone_4_c0` | 576 | 0.947 | 106.1 min |
  | `zone_1_c1` | 392 | 1.023 | 97.4 min |
  | `cluster_4_a1_c0` | 133 | 0.980 | 40.1 min |

  Three kept models each (`_HighPoly_Raw`, `_HighPoly_Textured`,
  `_Simplified_Textured`). Project:
  `F:/na156_h2024_v2/final_assembly/assembly/H2024_Final_Assembly.rsproj`;
  dated copy `RC_projects/NA156_H2024_V2_merged_20260729` (95.2 GB).
  [H2024] (2026-07-29) ESTABLISHED

- **The ~5,000-camera model envelope, measured: it does NOT plateau.** Peak
  commit / minimum available RAM by component size: 133 -> 96.2 GB / 25.9 GB;
  392 -> 107.1 / 3.5; 576 -> 116.8 / 3.0; 880 -> 138.6 / 2.8; 1,634 -> 139.9 /
  2.0; **4,860 -> 148.7 / 0.9**. The apparent plateau at ~140 GB across 392-1,634
  cameras was an artifact of that range; the hull pushed ~9 GB past it and ran
  with under a gigabyte of headroom on a 93.6 GB box. It completed, but a
  materially larger component on this hardware should be treated as at risk,
  not as covered by the plateau. Cache on E: absorbed the working set
  (6.1 TB free throughout). [H2024] (2026-07-29) ESTABLISHED

- **Deferring the dated copy is worth ~10x on save cost.** `GenerateModel.bat`
  takes TWO `RC_projects` copies per component, one of them MID-RECIPE with
  every intermediate model still live. With them enabled, `zone_1_c0`'s saves
  consumed ~81 GB of F:. With `RS_PROJECTS_DIR` left unset (which skips both,
  no .bat change needed) `cluster_4_a1_c0` cost 6.8 GB end to end, and ONE
  dated copy of the finished six-component project took 13.1 min / 95.2 GB via
  the new `SaveProjectCopy.bat`. Owner-directed 2026-07-28; the per-component
  scene save must stay, since the workflow loads/models/quits per component.
  [H2024] (2026-07-29) ESTABLISHED

- **Benign, recurring: `-selectModel <tag>_HighPoly` reports result code
  2147942487 in every component's cleanup loop.** Whitelisted empty-selection
  code, evidence filed per model as
  `expected_select_RS1_<component>_HighPoly.txt`, the delete is skipped and the
  recipe continues. Seen on all six components. Consequence is a leftover
  `_HighPoly` intermediate, cosmetic. Cause not investigated - it is the one
  intermediate that is both renamed and immediately re-textured, so the name
  may be consumed by the texture step. [H2024] (2026-07-29) OPEN

- **Queued RealityScan probes - NOT run; no live probing until modeling
  completes (owner instruction), and each needs an instance name it controls
  (possible now that RS_INSTANCE is real):** (a) 'Finalizing N component'
  semantics - two tiny imports, one merge, count; (b) census of merged5's
  `cluster_1_a3_c0.rsalign` by re-import from its original location -
  container of 8 or single component; (c) rigid-glue reproduction - two
  zero-shared components + merge_georef, expect glue, pins the mechanism;
  (d) the overlap probe's unfinished arms
  (`F:/_copylogs/zoning_scripts/run_overlap_probe.py --arms arm_r2,arm_r6`) -
  the 6 m band is NOT settled, only its control arm ran; (e) GenerateModel
  error-whitelist redesign, needs the benign select-miss code from (a)-style
  probing. (2026-07-28)

## RealityScan documentation sources (2026-08-04)

- **The COMPLETE official RealityScan 2.2 documentation ships offline in the
  install tree** — `C:\Program Files\Epic Games\RealityScan_2.2\Help\en-US\`
  (408 files, 153 substantive topics, 2.3 MB HTML), including
  `appbasics/allcommands.htm` (the full command table) and
  `tutorials/setkeyvaluetable.htm` (the full `-set` key table). Discovered
  while building `docs/rs-reference/`: the public Epic docs site is
  JS-rendered and returns an EMPTY table of contents to any fetcher, so the
  local Help is not merely a convenience — it is the only reliably readable
  form of the official documentation. Converted to plain text (tables
  preserved as `ROW: | cell | cell`) with `help2txt.py`. Caveat: HTML
  `rowspan` cells flatten, so enum value lists in the key table lose their
  key association — reattach by reading the raw `.htm`. (2026-08-04)
  ESTABLISHED

- **`-undercut` is a real CLI command that Epic COMMENTED OUT of its own
  published command table.** Found by reading the raw
  `appbasics/allcommands.htm` rather than the rendered page: the `<tr>` sits
  inside an HTML comment, description "Undercut the selected model so that
  each part contains geometry just in its cluster box", and it carries
  process ID `27 UNDERCUT_MODEL_PARTS`. Zero occurrences outside the
  comment. Implication beyond the one command: **the rendered Help is a
  subset of the shipped Help — grep the HTML source, not the text.**
  (2026-08-04) ESTABLISHED

- **The install tree carries ~29 XML schema/format dictionaries** at
  `C:\Program Files\Epic Games\RealityScan_2.2\*.xml` (`flightlogs.xml`,
  `sensorsdb.xml`, `epsg.xml`, `calibration.xml`, `groundcontrol.xml`,
  `mesh.xml`, `ortho.xml`, `oneexport.xml`, `transformdb.xml`,
  `measurementsimport/export.xml`, ...) plus
  `Settings\SimplifiedExport\*.xml`. These are the authoritative field
  dictionaries for the `params.xml` profile system and are essentially
  undocumented in prose — reading one is the fastest way to discover a
  profile's legal values. (2026-08-04) ESTABLISHED

- **Consolidated reference manual now at `docs/rs-reference/`** — 14 files,
  ~27,700 lines, fusing the offline Help + install schemas + this repo's
  empirical record, every claim provenance-tagged
  ([OFFICIAL]/[VERIFIED]/[CONTRADICTED]/[UNDOCUMENTED]/[INFERRED]/[OPEN]).
  Coverage: 218 command names, 740 settings keys across four evidence
  tiers. Built by a 30-agent workflow (3 survey, 13 write, 13 independent
  verify, 1 integrate); the verify pass corrected fabricated citations and
  restored contradictions that drafts had smoothed over. Read
  `docs/rs-reference/README.md` first — it routes a question to one file in
  one hop. (2026-08-04) ESTABLISHED

- **HAZARD — `testing/NA167_SESSION_NOTES.md` states a merge rule that D7
  SUPERSEDED, and CONTRIBUTING.md directs every new-workflow session to consult
  those notes first.** The notes say `-mergeComponents` "fuses ONLY through
  cameras shared by identity"; FINDINGS "D7 RESOLVED" (2026-07-24, above)
  established that fusion is driven by image CONTENT overlap and path
  identity is sufficient but NOT necessary. Surfaced by the reference build,
  which carries the corrected rule with the old one retained as
  [SUPERSEDED]. The notes are a frozen historical log, but the CONTRIBUTING.md
  pointer makes the stale rule load-bearing for future sessions.
  (2026-08-04) OPEN — needs an owner decision: annotate the notes in place,
  or repoint CONTRIBUTING.md hard rule 9 at `docs/rs-reference/`.

## ON2026 model-to-final + nav prep (2026-08-04/07)

Model half of ON2026 (RH0042/RH0043 Voyis stereo, 38,948 images) driven to
final deliverables against a GUI-launched instance, plus the groundwork for
a re-run with updated nav. Source tag **[ON2026]**.

### CLI behavior

- **`*` is a valid instance argument meaning "first available instance",
  so a GUI/Epic-Launcher RealityScan with no `-setInstanceName` IS
  CLI-drivable.** Accepted by `-delegateTo`, `-waitCompleted`, `-getStatus`,
  `-pauseInstance`, `-unpauseInstance`, `-abortInstance` (local Help,
  `appbasics/allcommands.htm`). Verified against a live GUI session:
  `-getStatus RS1` -> exit 5, `-getStatus *` -> exit 0, same process.
  Ambiguous the moment two instances run, so use explicit names for
  multi-GPU and reserve `*` for attaching to one interactive session.
  [ON2026] (2026-08-04) ESTABLISHED

- **`-getStatus` prints an undocumented progress line on stdout, and it is
  the ONLY error channel for an instance the pipeline did not boot.**
  `id:0x5051 progress:11.1% runtime:575.04sec endEstimation:4579.16sec rev:93 lastError:0`
  Capture by redirecting (RealityScan is a GUI-subsystem binary and does not
  reliably attach to a parent console); both `for /f` pipe capture and file
  redirection work from cmd. An instance not booted by `startRealityScan.bat`
  never ran the ErrorWriter hook, so `errors_<instance>.txt` does not exist
  for it and the usual `:run` marker gate is blind. Operation ids observed:
  `0xffffffff` idle, `0x6` exportSelectedModel, `0x7` calculateTexture,
  `0x5035` save, `0x5051` Normal Detail reconstruction. Full table in
  `testing/NA167_SESSION_NOTES.md` Section 3. [ON2026] (2026-08-04) ESTABLISHED

- **`lastError` is a SIGNED 32-bit decimal, and it is STICKY while the
  instance is idle.** Add 2^32 to read as hex: `-2113863583` -> `0x82010061`.
  After a failed `-save`, four consecutive idle polls at `id:0xffffffff` all
  reported the dead code; it cleared the instant the retried save started.
  A gate on `lastError != 0` alone therefore blames the NEXT command for the
  PREVIOUS command's error. The stickiness itself is ESTABLISHED and
  unchanged; the GATE DESIGN described in the original version of this
  entry ("captures `rev:` before delegating and treats non-zero
  `lastError` as failure only if `rev` also advanced, rev incrementing
  once per completed operation") is **SUPERSEDED (2026-08-07 battery)**:
  rev tracks scene MUTATIONS, not operations, so a failed non-mutating
  command leaves rev unchanged and that gate continued past real
  failures. The shipped gate baselines `lastError` BEFORE delegating -
  see the battery entry below.
  [ON2026] (2026-08-04) ESTABLISHED (gate half superseded 2026-08-07)

- **`err:7185` "Provided arguments don't match any overload for command
  '<cmd>'" means a path got split on spaces, not that the command is
  wrong.** A `-save "M:\ON2026 COLMAP processing\...\x.rsproj"` issued via
  PowerShell `Start-Process -ArgumentList @(...)` (ARRAY form) failed
  instantly; the array form does not quote elements containing spaces for
  this binary, so RealityScan saw three arguments. Target directory was
  writable (write-test passed). Fix: pass `-ArgumentList` as a single STRING
  with the path explicitly quoted. Same class as the cmd/.bat splitting trap,
  arriving through PowerShell. [ON2026] (2026-08-04) ESTABLISHED

- **`startRealityScan.bat` destroys a live scene if called against one:
  line 20 issues `-newScene -deleteAutosave` whenever `-getStatus` finds an
  instance already running.** Still true on `origin/main`. Every other
  workflow script opens by calling it, including `GenerateModel.bat` and
  `ExportDeliverables.bat`, so there was no existing safe path to finish a
  mesh reconstructed interactively in the GUI. `ModelToFinal.bat` exists for
  exactly that case: it attaches via a bare `-getStatus` guard and never
  calls that script. Corollary: do NOT route it through
  `RealityScanCLI.run_batch_script`, which shuts down any running instance
  before launching. [ON2026] (2026-08-04) ESTABLISHED

- **With simplification on, the UNWRAP preset - not the texture preset -
  decides the exported model's UV layout.** The exported model is the
  simplified one and is unwrapped fresh, so a caller asking for 4 x 8192
  silently got one 16384 page from `Unwrapping_Simplified.xml`
  (`unwrapMaximalTexCount=1`, `unwrapMaxTexResolution=16384`). Equal texel
  budget, but 16k exceeds the maximum texture size many engines accept.
  Verified in the artifact after pairing the presets: four `*_diffuse.jpg`,
  each exactly 8192x8192. [ON2026] (2026-08-04) ESTABLISHED

- **The app log is not a durable record: `%LOCALAPPDATA%\Temp\RealityScan.log`
  is truncated when an instance boots.** Watched it happen mid-session - a
  log carrying every operation id and error code from a 14-hour run was
  reduced to two "Loading Project completed" lines by the next boot.
  Independently re-confirms [NA167 #16]. Copy the log immediately after any
  failure, and keep codes in `testing/NA167_SESSION_NOTES.md` Section 3.
  [ON2026] (2026-08-07) ESTABLISHED

### Nav / orientation priors

- **Every ON2026 flight-log variant carries yaw/pitch/roll accuracy of
  exactly 90.0 deg on all 38,948 rows.** Column statistics over five logs
  (`flight_log_zones.pre_rollfix.txt`, `rs_rollfix/`, `rs_zup/`,
  `roll0_backup`, current): min = median = max = 90.0 in all three
  orientation-accuracy columns, while the angle VALUES differ substantially
  (yaw medians 101/101/167/101/161; pitch 93/93/105/93/75; roll
  0/-50/2/-50/-176; the current log's altitude median is -0.505 against
  +0.54 for the four earlier ones). EXPLAINED, not accidental: the generator
  is `colmap_studio/pipeline/export_rs_flightlog.py`, `--ori-acc` default
  90.0. Do NOT extend this into "the roll-fix and Z-up experiments are
  therefore void" - that rider is refuted: the roll fix was settled by an
  independent oracle (colmap_studio C-20260803-01, fabricated roll=0.00 was
  wrong by ~93 deg), not by an alignment A/B. [ON2026] (2026-08-07) ESTABLISHED

- **OPEN / OWNER DECISION - the ON2026 pitch column has two incompatible
  readings and they disagree about where the degeneracy sits.** This entry
  records the conflict deliberately rather than picking a side.
  (a) RealityScan's own convention is staff-confirmed above (OndrejTrhan:
  "Pitch = 0, image is looking down"), i.e. 0 = nadir, 90 = horizontal,
  intrinsic Roll -> Pitch -> Yaw, YPR interpreted in NED.
  (b) The exporter that WROTE the column implements the same 0 = nadir
  scale (docstring lines 192-194) and was validated to 0.4 deg median
  against RealityScan's solved rotations on 2,260 images
  (colmap_studio C-20260803-01); it places the singularity at NEAR-VERTICAL
  and measures exposure as **1.3%** of ON2026 within 5 deg of vertical.
  (c) Measuring the same column for proximity to |pitch| = 90 instead gives
  **24.9%** (9,697/38,948 rows; median 75.34, p05 55.18, p95 107.59), and
  roll additionally wraps the branch cut, holding both -180.000 and
  +180.000.
  Same dataset, two bands. An earlier version of this entry asserted the
  24.9% reading as established on the assumption of aerospace YPR; that
  assumption is contradicted by (a). SUPERSEDED same day by the
  reconciliation below.
  RECONCILED (2026-08-07, owner question prompted the re-read): the two
  figures measure DIFFERENT degeneracies at opposite ends of the pitch
  range, and are not competing readings of one singularity.
  - **1.3% (near-vertical)** is the EXPORTER-side degeneracy: its yaw is
    "heading of the view direction" and its roll is referenced to
    horizontal, so both definitions collapse for a straight-down view.
    The exporter already mitigates it - `ypr_acc = min(180, max(ori_acc,
    MEASURED/sin_p))` widens the accuracy on exactly those rows.
  - **24.9% (near pitch 90 = horizontal)** is the candidate IMPORT-side
    degeneracy in RealityScan's OWN parameterisation: staff-confirmed
    composition is intrinsic Roll -> Pitch -> Yaw with pitch the middle
    rotation, and any such sequence is singular at middle = +/-90 - which
    in the 0-=-nadir scale is a HORIZONTAL view. This is the same
    degeneracy the [H2023] line already flags ("Port's pitch sits at
    ~88 deg, within 2 deg of the 90 deg degeneracy where roll and yaw
    axes collapse in this parameterisation"). A wall-inspecting ROV
    lives there: 24.9% of ON2026 rows within 5 deg of pitch 90.
  The import-side reading stays CONTINGENT on the unpinned Euler-order
  import settings (`ifKGrp`/`ifKmode`, established entry above) - the
  standing gate applies: pin Euler order and camera mount in
  `FlightLogParams.xml` before any further orientation cell. If the pin
  confirms the staff composition, the practical consequence is the
  mirror-image of the exporter's mitigation: orientation priors for
  near-HORIZONTAL frames deserve the 1/|cos(pitch-90)|-style widening on
  import, or simply the conservative 90-deg floor already in force.
  [ON2026] (2026-08-07) OPEN - narrowed to the Euler-order pin

- **The 0.020 position accuracy in the ON2026 logs is a constant CLI
  default, not measured per-sample sigma** (`--pos-acc` default 0.02 in
  `export_rs_flightlog.py`). Constant on all 38,948 rows across x/y/alt.
  Do NOT infer "real per-sample sigma would be an improvement": 0.02 m
  validated at 6.3 mm median prior residual and WON the accuracy matrix
  (colmap_studio C-20260730-05/09, 2,262 images: 0.02 m / 90 deg is the
  production winner; tight 10 deg orientation priors were actively worse).
  Scope matters - ON2026 priors are COLMAP-derived, the NA156 line's are
  nav-derived, and `PRIORS_DISTORTION_TEST_PLAN.md` records tight position
  priors FRAGMENTING components on that line. [ON2026] (2026-08-07) ESTABLISHED

- **`modules/flight_logs.py` cannot express a local-Euclidean frame - it
  only ever emits UTM - and the shared `FlightLogParams.xml` now carries a
  local-frame value, so one template serves two mutually exclusive campaign
  frames with no guard.** `write_flight_log_params` rewrites only
  `CoordinateSystemFlightLog` / `CoordinateSystemFlightLogType`, always as
  `+proj=utm +zone=N[ +south]` / `epsg:326xx|327xx` (byte-identical
  base -> origin/main). Provenance: `M:\ON2026 COLMAP processing\rs\FlightLogParamsLocal.xml`
  is byte-identical to `origin/main:.../Metadata/FlightLogParams.xml` - the
  hand-made local file was promoted into git in `902fcf7` (2026-08-03).
  Meanwhile `testing/ab_orientation_priors.py:115` calls
  `write_flight_log_params` on that same geocent template and converts it
  BACK to UTM. The function also leaves every accuracy-governing key
  untouched (`ifUsePosAcc`, `ifUseOriAcc`, `ifCSopt`, `ifuuInh`,
  `ifuuInhEn`); for `ifKGrp`/`ifKmode` see the established entry above.
  [ON2026] (2026-08-07) RESOLVED same day (commit 177a81a): frame
  parameter + second template + ensure_frame_match guard; the cited
  ab_orientation_priors.py now lives in archive/campaign_drivers/.
  The accuracy-governing keys remain unpinned (tracked with C1/C6).

### Defect in this session's own work

- **`ModelExportParamsObj_Metric.xml` shipped as dead config.** The metric
  (scale 1.0) OBJ export that fixed the 100x Unreal-preset scale was
  performed as a MANUAL one-off `-exportSelectedModel` invocation; the code
  path was never changed. `ModelToFinal.bat` hardcodes
  `ModelExportParamsObj.xml` (scale 100.0) for `export_format=obj` and its
  parser accepts only `obj|fbx|glb|none`, so no invocation could reach the
  metric file and the next automated obj run would reproduce the defect.
  Caught by adversarial review of the rebase, not by the run. Wired as
  `objmetric` in the follow-up commit. Lesson: a fix demonstrated by hand
  is not a fix until a code path reaches it. [ON2026] (2026-08-07) ESTABLISHED

### Live battery on the smoke scene (2026-08-07, clean slate)

- **`rev` tracks scene MUTATIONS, not operations - a failed command can
  complete without advancing it.** Probe on a freshly loaded 8-camera
  smoke scene: `-selectModel "NoSuchModel"` -> rev 11 -> 11, lastError
  -2147024809 (0x80070057 E_INVALIDARG, the known benign select-miss
  code), AND the ErrorWriter trigger logged a process completion for it.
  Refutes the earlier working assumption "rev increments once per
  completed operation" and with it the original ModelToFinal gate design:
  a genuinely failed non-mutating command was indistinguishable from a
  stale carried-over error and the workflow would have CONTINUED past it.
  Gate rebuilt same day: lastError baselined BEFORE delegating; a change
  to non-zero is a fresh failure regardless of rev; the stale-warn path
  needs the identical pre-existing code AND an unchanged rev.
  [ON2026] (2026-08-07) ESTABLISHED

- **ModelToFinal.bat verified live end-to-end in attach mode, including
  both stale-marker gate arms and the owner's new defaults.** Battery on
  the zone_9 smoke scene, own instance RS1: (4a) stale non-empty
  errors_RS1.txt + RS_TARGET==RS_INSTANCE -> first :run aborted exit 1
  (gate fires); (4b) same stale marker + attach via `*` -> gate skipped
  (foreign-marker fix), full chain ran in 143 s: texture at the 4x8k
  DEFAULT (empty preset argument), 80% simplify chain, unwrap, reproject,
  `objmetric` export - artifact .rsInfo reads `settingsScale="1 1 1"` -
  and save to RS_SAVE_PATH; verified shutdown. The sticky C5 error code
  did NOT false-abort 4b: lastError cleared when the next operation
  started, as established. [ON2026] (2026-08-07) ESTABLISHED

- **Windows trap (registry-worthy): a `start`-launched GUI child inherits
  captured stdout/stderr pipes - subprocess capture on the BOOT SCRIPT
  deadlocks even after timeout-kill.** startRealityScan.bat launches the
  instance via `start ""`; with subprocess.run(capture_output=True) the
  pipe never reaches EOF while the instance lives, and Python's
  communicate() blocks forever after the timeout kills only the .bat.
  Observed as a silent 10-minute hang with the instance idling at 0.3 GB.
  Boot invocations must run with stdout/stderr detached to files or
  DEVNULL, never pipes. [ON2026] (2026-08-07) ESTABLISHED

- **Three small CLI facts from the Euler-pin P0 probe (no-align scene,
  32 images, flight log imported).** (1) `-exportXMP` with no alignment
  in the scene is a SILENT NO-OP SUCCESS - rc 0, nothing written - the
  same do-nothing-quietly family as `-mergeComponents` with nothing to
  merge [NA167 #23]. (2) `-exportXMPForSelectedComponent` with no
  component sets lastError -2147467259 (0x80004005 E_FAIL) - new error-
  table entry: "no component to export". (3) `rev` increments on
  `-addFolder` (0 -> 1) and `-importFlightLog` (1 -> 2) - consistent with
  rev counting scene mutations. [ON2026] (2026-08-07) ESTABLISHED

- **Under fresh-boot settings, orientation priors do not influence
  alignment on the smoke fixture - a yaw/roll-scrambled log at 0.5 deg
  accuracy registered the same as the correct one (8/32 vs 6/32).**
  Scope limit, stated deliberately: the cells delegated a plain `-align`
  WITHOUT applying AlignmentParams' `-set` block, so which prior-weight
  settings were in force is UNKNOWN (the persisted-settings question).
  What this establishes is narrower but real: importing a 13-column log
  with tight orientation accuracies does not BY ITSELF make orientation
  priors act on the solve - the sfm* prior settings decide, and any
  orientation experiment that does not pin them explicitly is not
  measuring what it thinks it is. This retroactively weakens any
  historical cell that imported orientations without pinning the block.
  [ON2026] (2026-08-07) ESTABLISHED (narrow scope)

- **`-load` restores a scene with NO model selected - and the attach
  drivers' whole scenario is finishing a loaded scene.** Live gate B9,
  four attempts, one variable each: `-calculateTexture` against a
  freshly loaded scene fails 0x80004005 E_FAIL in 0 s (new error-table
  row: "texture with nothing selected"); passing the model name through
  ModelToFinal's %9 fixes it (finish_model.py --source-model). Second
  attempt proved the OWN-instance marker gate fires on a previous run's
  ErrorWriter entries - correct behaviour, but it means attach-to-own-
  instance needs pre-run marker clearing (queued as backlog B11); third
  attempt established that `progress_<inst>.txt` is HELD OPEN by the
  live instance (-writeProgress) and only the ErrorWriter-appended
  errors/results files are clearable while it runs. Final run: exit 0,
  147 s, full chain, artifacts verified. The attach monitor also
  surfaces STALE marker lines as if current - diagnose attach failures
  from the workflow log, not the relayed marker text.
  [ON2026] (2026-08-07) ESTABLISHED

- **The rerouted export path verified live: ExportDeliverables.bat via
  modules/export_deliverables.py -> run_batch_script produced all three
  deliverable legs (OBJ-by-parts, FBX, dense colored PLY - 13 files) in
  56 s on the smoke component, cleared a deliberately planted stale
  errors_RS1.txt pre-run, wrote the resource CSV, and shut down
  verified.** The wildscan portal now has zero paths around the
  execution layer. [ON2026] (2026-08-07) ESTABLISHED

## Cross-line import: [MAGIC] — ItsMagicISwear Apple-silicon engine line (2026-08-13)

A sibling project (`ItsMagicISwear`, local repo on the owner's Mac: a native Apple-silicon
photogrammetry engine) ran a research pass + same-day benchmarks on NA173 zone_4 that produce
facts directly relevant to THIS pipeline's future. Source fact base: that repo's `FINDINGS.md`
(M-20260812-15..22) and `docs/TECHNIQUE_SELECTION.md`. Entries below carry [MAGIC]; numbers
were measured on an M5 MacBook Pro (no CUDA) unless stated.

- **The COLMAP research line's fact base is a generation stale: COLMAP 4.1.1 absorbed
  GLOMAP as `colmap global_mapper` and ships a learned frontend built in** (ALIKED
  extraction + LightGlue matching via bundled ONNX, `--FeatureExtraction.type ALIKED_N16ROT`,
  `--FeatureMatching.type ALIKED_LIGHTGLUE`), plus `pose_prior_mapper` accepting per-image
  position priors with full 3x3 covariance. Standalone GLOMAP was archived 2026-03-09 with
  its prior path broken end-to-end (glomap issue #142) — "COLMAP vs GLOMAP" is no longer a
  meaningful comparison; the unified 4.1 binary is the thing to re-baseline against on
  HONEYBADGER before trusting any C-2026072x-derived comparison. Discovered: brew install
  colmap 4.1.1 + `-h` dumps + adversarially-verified research pass. [MAGIC] (2026-08-12)
  ESTABLISHED

- **First COLMAP-x-CLAHE datum, and it flips the expected sign for the COLMAP side of Q-05:
  CLAHE (2.0, 8x8, LAB-L — the exact Stage-0.5 recipe) HELPED COLMAP on NA173 ROV imagery.**
  200 contiguous zone_4 camlower frames, SIMPLE_RADIAL single camera, sequential-15 matching,
  registration by full reconstruction (per the F-20260723-03 metric lesson): SIFT raw 90/200
  (45%) -> SIFT+CLAHE 126/200 (63%) with global_mapper. Note the LilyJean cells that
  established "enhancement hurts COLMAP" tested adaptive enhancement and fixed backscatter
  subtraction, NOT plain CLAHE — so Q-05's reconciliation matrix gains a cell rather than a
  contradiction: preprocessing sign depends on the (imagery, exact enhancer, stack) triple,
  and CLAHE-on-ROV-video-frames helps COLMAP too, not only RealityScan. [MAGIC] (2026-08-12)
  ESTABLISHED

- **CLAHE's benefit extends to the learned stack on this imagery — and the learned stack
  raw beats classical+CLAHE.** Same 200-frame cell, global_mapper registration:
  ALIKED+LightGlue raw 127/200 (63.5%); ALIKED+LightGlue+CLAHE **149/200 (74.5%)** — best in
  matrix, with ALIKED at its default 2,048-feature budget vs SIFT's 8,192. Incremental mapper
  stayed flat at 88–94 in every variant: on 1 fps ROV imagery the global mapper is uniformly
  better, consistent with F-20260723-07. If the COLMAP line is revived on HONEYBADGER, the
  first cell to run is ALIKED+LightGlue+CLAHE+global_mapper. Caveat for that run: on the Mac
  build the bundled ONNX matcher ran ~7x slower than SIFT matching (1,111 s vs 161 s for the
  same pairs; likely CPU execution provider) — verify which ONNX EP the Windows CUDA build
  uses before timing conclusions. [MAGIC] (2026-08-12) ESTABLISHED

- **Nav-derived pair gating removes ~97–98% of matching work at 1 fps — the flight log alone
  is a sufficient retrieval stage.** zone_4 full log (1,912 images, median inter-frame
  spacing 0.285 m): exhaustive 1,826,916 pairs; sequential window 15 = 28,560 (1.56%);
  3 m XY radius = 60,947 (3.34%); their union ~3–4% while covering forward overlap and
  cross-track loop closures. Relevant wherever vocab-tree matching has been a cost or
  stability problem (cf. C-20260721-11/12): position-based gating from the 13-column log
  needs no vocab tree at all. Caveat: gating depends on RELATIVE nav error between nearby
  frames (smooth Kalman drift), not the 10 m absolute column — validate radius per cruise.
  [MAGIC] (2026-08-12) ESTABLISHED

- **Working recipe for injecting 13-column-log pose priors into a COLMAP 4.1.1 database**
  (the schema is the new rig/frame one): SQLite insert into `pose_priors` with
  corr_data_id=image_id, corr_sensor_type=0 (CAMERA), coordinate_system=1 (CARTESIAN),
  position as 3xfloat64 blob, position_covariance as 9xfloat64 blob (diag from the accuracy
  columns), gravity NULL. Positions MUST be local-frame (centroid-subtracted UTM) — the
  C-20260721-01 float32-UTM poisoning applies. `pose_prior_mapper` consumed them and ran;
  registration was unchanged vs plain incremental (88/200 both) — position priors anchor
  georeferencing but do not rescue correspondence-starved registration, matching this
  pipeline's own experience that the match layer, not the prior layer, is the binding
  constraint. COLMAP still has no attitude-prior input; the 13-column log's orientation
  columns remain unconsumed there. [MAGIC] (2026-08-12) ESTABLISHED

- **Context pointer: a learned-first engine is viable on Apple silicon.** VGGT-1B (feed-
  forward multi-view transformer) ran zero-shot on an M5/32 GB via torch-MPS: 128 frames per
  pass at 518 px in 20.6 GB, poses within 0.22 m mean of nav on raw turbid zone_4 imagery.
  The sibling project's v1 stack (ALIKED+LightGlue, MapAnything chunks, prior-native global
  solver, COLMAP 4.x interop) is recorded in its `docs/TECHNIQUE_SELECTION.md`; this
  pipeline's FINDINGS conventions and its RS pain points (component membership opacity, no
  incremental-against-locked-poses, census-not-exit-codes) are that engine's requirements
  spec via `docs/RS_CLI_DIGEST.md`. [MAGIC] (2026-08-12) ESTABLISHED

- **RS 2.2 ypr convention PINNED; roll passthrough VINDICATED; exportRegistration works
  headless with a minimal hand-written params XML** (rs_probe2 discriminating experiment,
  2026-08-27, RS 2.2.0.119430; full record: colmap_studio FINDINGS C-20260827-10, evidence
  M:\rs_probe2\). RS yaw/pitch/roll = ZYX (NED) Euler: R_wc = T_ned*Rz(y)*Ry(p)*Rx(r)*C0
  (C0 = nadir camera, image top North); CSV ypr equals the canonical extraction of RS's own
  XMP matrix to 2e-11 deg over 120 cams in two frames. Consequences here: (a)
  modules/georeference roll passthrough (0=level) is CORRECT - do not "fix" it toward the
  old colmap_studio exporter, which was the wrong side and has been rewritten; (b) RS's
  gimbal pole is pitch 90 (horizontal) - near-horizontal ROV imagery needs 1/|cos p|
  orientation-accuracy widening, and RS-exported yaw/roll near pitch 90 smear ~60 deg for
  ~2 deg pose deltas (yaw-roll stays tight) - do not QA solved yaw/roll columns raw there;
  (c) align-path orientation priors are INERT even at sfmCameraPriorWeightOrientation 50 /
  1-deg accuracies (canonical vs roll+180 cells: 60/60 both, 1.62 vs 1.84 deg median vs
  truth) - replicates the 2026-08-07 inertness finding with the sfm block pinned; (d) CLI
  mechanics: -exportRegistration needs ONLY <entry key="calexFileFormatId" value="{GUID}"/>
  in a hand-written params XML (Configuration id attribute unvalidated; no GUI-saved file
  needed - narrows the old "blocks forever" note); format {121D2018-...} (geoYaw, zyx) and
  {0CA18733-...} (yaw) emit byte-identical angles; export on a 2-camera non-georeferenced
  component fails 0x80004005; -update after a 2-row flight-log import fails 2181103712;
  registration-export format GUIDs live in the install dir calibration.xml. (2026-08-27)
  ESTABLISHED

- **[ON2026] Pool-layout aligns were DEAD at the main.py layer; root cause of the
  2026-08-09 union-wave abort** (run3 drive-start audit, 2026-08-28). The union wave's
  first pool align died in 0.5 min with "No images found under ...pool\zones\zone_1":
  RealityScanAlignment.queue_folder_to_process refuses any zone folder without image
  files, and a pool zone holds only .imagelist + flight log. AlignZone.bat's
  RS_ALIGN_POOL_DIR branch and the interface's hygiene_root both supported pool mode;
  the QUEUEING guard predating them did not (smoke test f9b639e drove the .bat
  directly and missed the main.py path). FIX (uncommitted, run3): accept the folder
  when RS_ALIGN_POOL_DIR is set and it carries a .imagelist. Lesson: smoke the FULL
  driver entry path, not the workflow layer alone. (2026-08-28) ESTABLISHED

- **[ON2026] GrowZone.bat ignored RS_ALIGN_PARAMS** — grow re-aligns applied the repo
  Metadata template (Division/Ultra/50k) regardless of campaign settings; AlignZone/
  CalibCellAlign honor the override, GrowZone.bat lacked the line (found by reading
  the settings-application block during run3 driver build; would have re-aligned
  Brown3/High/20k zones under Division/Ultra/50k with exit 0). FIX (uncommitted):
  same one-line override as AlignZone.bat. Also grow at pool layout needs a
  restricted image universe: new grow_zone.py --zone_imagelist confines census/
  orphans to zone members (otherwise every other pool image is an "orphan" and each
  component pass issues tens of thousands of -selectImage calls). (2026-08-28)
  ESTABLISHED

- **[ON2026] run3 campaign facts** (2026-08-28): dive codes verified from the raw
  expedition trees = RH0041 (06-21) + RH0042 (06-22) — run2's deliverable code
  "RH2042" was a misspelling (PRODUCT_READINESS 19 verification done). Deliverable
  code of record: ON2026_RH0041_RH0042. Calibration content note: the COLMAP-solved
  PINHOLE intrinsics in ON2026_colmap2 sparse\0 are numerically IDENTICAL to the
  manufacturer resized-corrected values (the solve fixed intrinsics), i.e. identical
  to ladder arm C's collapsed content — run3 delivers them per-eye-grouped via the
  validated -addImageWithCalibration channel under Brown3/0.5 m accuracies, gated by
  a 30-pair fixture probe before any zone align. (2026-08-28) ESTABLISHED

- **[ON2026] run3 fixture gate FIRED: calibration-value priors corrupt METRIC SCALE
  under Brown3 where they no longer collapse registration; groups-only remains the
  best arm; per-eye groups survive on NO channel** (run3 discriminating cells,
  2026-08-28, RS3, 30-pair fixture, Brown3/High/20k + Euler log 0.5 m/10 deg, all
  arms 60/60 + 1 component): control baseline +0.21% of the 0.16970 m rig oracle;
  groups-only (ladder-B shape) -0.09%; full COLMAP-solved values -2.55% with solved
  focal STEERED 24.23 -> 25.4-25.9 f35 (away from BOTH the prior and RS's own
  free-solve ~23.13). The "solved" values are numerically identical to the
  manufacturer resized-corrected values of collapsed ladder arm C (COLMAP had
  intrinsics fixed). Census signatures pinned: value XMPs harvest CalibrationGroup
  "-1" per image (ladder C identical); groups-only XMPs harvest ONE merged group id
  (ladder B "7", run3 "2") - delivered per-eye ids never survive. RS-vs-COLMAP
  free-solved focal disagree by -4.6% on this dome-port imagery. Campaign stopped at
  the gate per the owner rule; arm switch is one word in
  M:\ON2026_run3\config\calib_arm.json. Evidence:
  M:\ON2026_run3\_agent\fixture_cells\cells_verdict.json. (2026-08-28) ESTABLISHED

## [CESIUM] 2026-08-31 - vertical datum: exported Z is MSL depth, not ellipsoidal height

Source tag **[CESIUM]**. Established while building the ion publish path.

- **The pipeline's vertical is an ORTHOMETRIC (sea-surface / MSL) height, not
  an ellipsoidal one.** `geoall.py:320` reads the ROV Kalman depth and stores
  `DEPTH = -abs(kalman_depth)`, i.e. negative-down metres below the
  instantaneous sea surface; `apply_camera_position_offset` then subtracts the
  camera's `down_m` mount offset (`geoall.py:161`), and the result is written
  as the `ALTITUDE_EST` column of the flight log (`geoall.py:816`). A pressure
  depth is measured from the sea surface, which approximates MSL, which
  approximates the GEOID - it is NOT a height above the WGS84 ellipsoid.
  (2026-08-31) ESTABLISHED
- **That Z survives into the exported OBJ unchanged, as raw UTM metres.** Both
  OBJ profiles set `MvsExportIsGeoreferenced=0x1` with `MvsExportMove{X,Y,Z}=0.0`
  and `MvsExportScale{X,Y,Z}=1.0`, so no shift or scale is applied on export.
  `modules/flight_logs.py::crs_for_flight_log` supplies the HORIZONTAL CRS
  (`EPSG:326xx`/`327xx`) and `publish_batch.py::resolve_input_crs` passes it to
  the uploader - but `EPSG:326xx` is a 2D projected CRS, so nothing in the
  chain ever declares what the third coordinate means. Any consumer that reads
  it as 3D (Cesium ion does) treats an MSL depth as an ellipsoidal height.
  (2026-08-31) ESTABLISHED
- **Error magnitude = the geoid undulation N, and it is not small.** Measured
  with EGM2008 via pyproj (`EPSG:9518` -> `EPSG:4979`): Papahanaumokuakea
  (-161, 24) N = **+4.50 m**; Oahu (-158, 21.4) N = **+15.85 m**; Gulf of
  Mexico (-90, 27) N = **-27.05 m**; Solomon Sea / UTM 57S (156, -9) N =
  **+70.37 m** - and UTM 57S is the zone the shared `FlightLogParams.xml`
  template carries. Global range is about -106 m to +85 m. Omitting the
  correction sinks (or floats) the whole asset by N metres, uniformly.
  Correct arithmetic: `h = H + N`, where `H = -depth`. (2026-08-31) ESTABLISHED
- **PROJ applies a SILENT ZERO correction when the geoid grid is absent.**
  `Transformer.from_crs('EPSG:9518','EPSG:4979')` succeeds offline and returns
  the input Z UNCHANGED, selecting "ballpark vertical transformation, without
  ellipsoid height to vertical height correction". No exception, no error - a
  textbook silent-success mode. The required grid `us_nga_egm08_25.tif` is not
  in the pyproj wheel; PROJ only fetches it when network access is explicitly
  enabled (`PROJ_NETWORK=ON` / `pyproj.network.set_network_enabled(True)`), and
  a `TransformerGroup` then reports the good operations as
  `unavailable_operations`. **Any geoid code here must assert the chosen
  operation is not a ballpark fallback and fail loudly if it is** - verify by
  census, never by exit status. (2026-08-31) ESTABLISHED
- **`requests` and `boto3` - the two hard dependencies of `publish_cesium.py` -
  are NOT installed on this box and are absent from `requirements.txt`.** The
  script as committed could never have run here; it exits at `require_deps()`.
  `pyproj` 3.7.2 / PROJ 9.5.1 IS present (pulled in by geopandas).
  (2026-08-31) ESTABLISHED

- **The three assets already published to this ion account sit at the SEA
  SURFACE, not at survey depth.** Read back live from the account (token
  scopes `assets:read` + `assets:list`, 2026-08-31) by fetching
  `GET /v1/assets/<id>/endpoint`, then the signed `tileset.json`, and decoding
  `root.transform` (a column-major 4x4 whose translation is the ECEF origin of
  the tileset's local frame):

  | asset | id | lon | lat | h (ellipsoidal) | N (EGM2008) |
  |---|---:|---:|---:|---:|---:|
  | `NA149_H1953_CliffFace`   | 2017323 | -164.14844 |  8.29153 | **+2.1 m** | +16.71 |
  | `NA156_H2019_Rock_Coral`  | 2335997 | -157.08013 | 18.81447 | **+0.0 m** |  +6.58 |
  | `NA156_H2011_Goosefish`   | 2336618 | -156.74050 | 21.29892 | **+23.7 m** | +11.03 |

  The decode was validated before being believed: the rotation block is
  orthonormal (`R@R.T - I` max error 4.7e-16), has `det(R) = +1`, and matches
  the canonical ENU-to-ECEF rotation for the decoded lon/lat to 4.7e-16 - so
  it is a pure East-North-Up frame and `h` is genuinely the height the model
  hangs at. These are deep-water ROV sites; every one of them is placed within
  ~24 m of the ellipsoid. **Horizontal placement survived; the vertical did
  not.** `2335997`'s h of exactly 0.00 m is the signature of a height that was
  defaulted rather than carried. `tileset.json` also exposes
  `asset.extras.ion = {"georeferenced": true, "movable": true}`, so ion does
  record a georeferenced flag independent of whether the height is meaningful.
  Cause not determined from the API alone (candidates: local-frame/"shifted
  project output" export, or the GUI "Share to Cesium ion" path, which asset
  2336618's description - "Created in RealityCapture by Capturing Reality" -
  shows was used at least once). (2026-08-31) ESTABLISHED
- **`root.transform` + `tileset.json` is a working, human-free VERIFICATION
  ORACLE for placement.** After any upload, the asset's own tileset states
  where ion put it, to sub-millimetre precision, without a human looking at a
  globe. Any publish path here must use it: assert the decoded lon/lat is
  within tolerance of the survey centroid AND that `h` is within tolerance of
  `-depth + N`. This is the census that replaces trusting an upload's exit
  status. (2026-08-31) ESTABLISHED

- **The `.rsInfo` sidecar is the export's placement record, and it is
  authoritative.** `<model>.<ext>.rsInfo` (written whenever
  `MvsMeshExportInfoFile=true`, which every repo preset sets) carries a
  `<Model>` tag with `globalCoordinateSystem` (PROJ string),
  `globalCoordinateSystemName` (`"epsg:32653 - WGS 84 / UTM zone 53N"`),
  `globalCoordinateSystemWkt` (full WKT), `exportCoordinateSystemType`, and a
  16-value `<transformToModel>` matrix. The publish path should read the CRS
  from HERE rather than re-deriving it from the flight-log filename - the
  sidecar states what the exporter actually did. Evidence:
  `F:\NA168\Zeuss_NA168_H2080\NewModels\NA168_H2080_20Jan.obj.rsInfo`.
  (2026-08-31) ESTABLISHED
- **Exported OBJ vertices are NOT necessarily in the global CRS - the NA168
  H2080 export sits in a scrambled local frame ~350 km from its true
  position.** Vertex bbox X -47972..-47960, Y 396903..396915,
  Z -348956..-348926, while the site is really at East ~348355, North ~396318,
  depth ~-585 m. The sidecar's `exportCoordinateSystemType="2"` and
  `settingsRotation="-90 -90 0"` are the signature. **Uploading such an OBJ
  with only a horizontal CRS - exactly what `publish_cesium.py --input-crs`
  does today - places the asset hundreds of kilometres away.**
  (2026-08-31) ESTABLISHED
- **`transformToModel` decoded, settled empirically against independent nav.**
  For `NA168_H2080_20Jan.obj` the 16 values are
  `0 0 1 348355.8364815  1 0 0 396321.994618801  0 1 0 -587.41083970014  0 0 0 1`.
  Read as ROW-MAJOR with the translation in the last column and applied as
  `M @ v`, the output components come out ordered **(Z, E, N)**; permuting by
  `(1,2,0)` gives `(E, N, Z)`. Net effect for this file is a pure per-axis
  translation: `E = x + 396321.994618801`, `N = y - 587.41083970014`,
  `Z = z + 348355.8364815`.
  **How it was settled:** all 178,269 OBJ vertices were transformed under every
  combination of {row-major, column-major} x {`M@v`, `v@M`} x all six output
  permutations, and scored by the fraction landing inside the envelope of the
  dive's own flight log (`raw_images/flight_log_53N_UTM.txt`, 28,456 valid
  rows: East 348265.00-349295.21, North 396250.01-396914.12,
  Alt -1030.91..-532.16). **Exactly one interpretation scored 1.0000; every
  rival scored 0.3333.** Transformed model bbox: E 348349.5-348362.2,
  N 396315.4-396327.2, Alt -600.5..-569.9 - a ~13 x 12 x 31 m site wholly
  inside the dive envelope. (2026-08-31) ESTABLISHED
- **Therefore the uploader must AUTO-DETECT the frame, never assume one.**
  `exportCoordinateSystemType` has been observed as `1` (LAS: identity
  `transformToModel`, already global -
  `D:\NA156\H2024\mapping\H2024_sub.las.rcInfo`) and `2` (OBJ: local frame plus
  a non-trivial transform). The repo's own OBJ presets set
  `MvsExportcoordinatesystemtype` to `0` (`ModelExportParamsObj_Metric`) and
  `3` (`ModelExportParamsOBJ_NiraParts`), neither of which has yet been seen in
  a written sidecar, so further behaviours are possible. The safe design is to
  apply each candidate interpretation and accept only the one whose output
  falls inside the declared CRS's valid range - and to FAIL LOUDLY when zero,
  or more than one, candidate qualifies. (2026-08-31) ESTABLISHED

- **RESOLVED: Cesium ion honours below-ellipsoid heights EXACTLY. The depth
  was never being sent.** Live probe (asset `5171554`, 2026-08-31,
  `testing/probe_cesium_depth.py`): a 435-byte OBJ box uploaded with
  `sourceType=3D_CAPTURE` and `position=[133.634688, 3.584574, -512.46]`
  tiled to COMPLETE and read back from its own `tileset.json` at
  **h = -512.46 m, error -0.000 m**. This settles the owner's standing
  complaint that "Cesium appears to ignore depth". ion neither refuses nor
  clamps a negative height; the historical sea-surface placements come from
  the depth never reaching the API. RealityScan's own Help is explicit about
  why: "Model does not have to be georeferenced to be uploaded, since it is
  possible to upload a model and later define its approximate position"
  (`Help\en-US\tools\cesiumion.htm`) - the Share button uploads
  ungeoreferenced and the position is set by hand afterwards, at roughly sea
  level. Asset `2336618`, sitting at h = +23.7 m, is described "Created in
  RealityCapture by Capturing Reality". (2026-08-31) ESTABLISHED
- **The ion local frame for a positioned 3D_CAPTURE upload is Z-up
  East-North-Up, axis order preserved.** The probe box was deliberately
  asymmetric - 20 m East x 8 m North x 3 m Up - and came back as
  `tightBoundingBox` half-axes `(10,0,0) (0,4,0) (0,0,1.5)` centred on the
  origin: 20 x 8 x 3 m in the order sent, no permutation, no scaling. So a
  mesh localised into ENU metres needs NO axis swap and NO rotation before
  upload. (2026-08-31) ESTABLISHED
- **`root.boundingVolume.box` is NOT the geometry - it is the tiler's padded
  octree root cell.** For the 20 x 8 x 3 m probe it read 20 x 20 x 20 m
  (a cube, centre `(0, 6, 8.5)`), which would have been misread as an axis
  permutation. The true extents live in
  `root.metadata.properties.tightBoundingBox` (schema class `tile`, semantic
  `TILE_BOUNDING_BOX`). Any shape check must read the metadata, not the
  bounding volume - this bug was written and then caught by the probe.
  (2026-08-31) ESTABLISHED
- **ion API contract as of 2026-08-31, from the live OpenAPI spec at
  `https://ion.cesium.com/openapi.yaml`** (the `cesium.com/learn/ion/rest-api/`
  page is a JS shell and fetches empty, the same trap as the Epic docs):
  `3DCaptureOptions` has exactly FIVE fields - `sourceType`, `position`,
  `inputCrs`, `geometryCompression`, `textureFormat`. `position` is
  "The origin of the tileset in [longitude, latitude, height] format in
  EPSG:4326 coordinates and height in meters", **longitude first**, and is
  "ignored if the source data already contains georeferencing information" -
  so `position` and `inputCrs` are alternatives, never to be sent together.
  `textureFormat` for 3D_CAPTURE is [AUTO, WEBP, KTX2] (KTX2 is NOT legal for
  3D_MODEL); `geometryCompression` is [NONE, DRACO, MESHOPT, QUANTIZATION],
  default DRACO. **`targetVersion` no longer exists in any request schema** -
  the repo's previous `publish_cesium.py` sent `targetVersion: '1.1'`, now
  removed. `PATCH /v1/assets/{id}` accepts ONLY name/description/attribution,
  so **there is no supported way to reposition an asset after tiling** -
  placement must be right at creation. (2026-08-31) ESTABLISHED
- **A staff-acknowledged ion bug makes sourceType choice load-bearing:**
  `3D_MODEL` + `position` fails tiling, while `3D_CAPTURE` + `position`
  completes. 3D_CAPTURE is in any case the documented type for "An OBJ,
  COLLADA, or glTF model created through photogrammetry processes", and is
  what this repo sends. (2026-08-31) ESTABLISHED

- **END-TO-END VERIFIED: a depth-correct asset now exists on the account.**
  `NA168 H2080` published by the rewritten `publish_cesium.py` as ion asset
  **`5171556`** (2026-08-31, 18 files / 74.3 MB, tiled COMPLETE). Independent
  read-back of its own `tileset.json` - decoded outside the publishing code -
  gives lon 133.634688, lat 3.584574, **h = -512.46 m ellipsoidal**; with the
  local EGM2008 N of +72.69 m that is **-585.16 m below the sea surface**,
  which falls inside the dive's own nav depth range (-1030.91 .. -532.16 m).
  The uploader's own gate agreed: horizontal 0.00 m, vertical -0.00 m, and
  extents 12.7 x 11.7 x 30.6 m asked against 12.7 x 11.7 x 30.6 m reported.
  Contrast the three pre-existing assets on the same account at +2.1, +0.0 and
  +23.7 m. (2026-08-31) ESTABLISHED
- **The two failure modes behind "Cesium ignores depth", now separated.**
  Neither is ion's doing:
  1. **`Share to Cesium ion` never georeferences.** [OFFICIAL: tools/cesiumion]
     "Model does not have to be georeferenced to be uploaded, since it is
     possible to upload a model and later define its approximate position."
     The asset lands where it is hand-placed - about sea level.
  2. **The Cesium 3D Tiles LoD export DOES carry placement** - [OFFICIAL:
     tools/lodexport] "Provided that the model being exported is
     geo-referenced, the geospatial location of the model is preserved" - but
     the project CRS is 2D (`+proj=utm +zone=53 +datum=WGS84 +units=m
     +no_defs`) and declares NO vertical datum, while the Z it carries is a
     depth below the sea surface. Cesium reads it as height above the
     ellipsoid, so the model lands N metres out (+72.69 m at NA168). And
     because ion hosts a pre-tiled 3D Tiles export as-is without reprocessing,
     there is no later stage at which that could be corrected.
  The fix for both is the same and lives outside RealityScan: convert the
  vertical ourselves and pass `options.position`. (2026-08-31) ESTABLISHED

- **Export-stage readiness for the publish path: two of three requirements are
  pinned, the third is UNVERIFIED, and the stage has never run here.** Audited
  2026-08-31 against `ExportDeliverables.bat` and its three presets:
  - `MvsMeshExportInfoFile=true` in all three, so the `.rsInfo` placement
    record IS written. Now guarded by a test - dropping it would not fail the
    export, it would silently make every later upload unplaceable.
  - `MvsExportIsGeoreferenced=0x1` and `MvsExportMove{X,Y,Z}=0.0` /
    `MvsExportScale{X,Y,Z}=1.0` in all three, so no hidden shift or scale is
    applied. Also now test-guarded: a non-zero Move would displace the
    geometry WITHOUT touching the `.rsInfo` the placement is derived from,
    which is undetectable downstream.
  - **`MvsExportcoordinatesystemtype=3` (OBJ and FBX) and `0` (PLY) are the
    open risk.** The Help's dialog options in order are Grid plane / Project
    Output / Shifted project output / Same as XMP, and the `0..3` indexing of
    that list is `[INFERRED]`, never confirmed. Under that reading the repo
    exports as "Same as XMP" (3) and "Grid plane" (0) - **neither is "Project
    Output"** (1), the one that would guarantee the project CRS. And **no
    workflow `.bat` pins a project or output coordinate system at all**
    (grep for `coordinatesystem` across `RS_CLI/Scripts/` returns nothing),
    so the export CRS rests entirely on scene state left by the flight-log
    import.
  - **No `exports/` directory exists on any volume**, so `ExportDeliverables`
    has never produced output on this machine and the chain is untested end to
    end. The single `.rsInfo` verified (NA168 H2080) carries
    `exportCoordinateSystemType="2"`, which is NOT what either repo preset
    sets - it came from a manual/GUI export, not from this pipeline.
  **Consequence is bounded, not silent:** `modules/cesium_placement.py` reads
  whatever the sidecar declares and REFUSES when the CRS is absent or no
  reading of `transformToModel` validates, so the failure mode on a first real
  export is a loud stop at `publish_cesium.py --dry-run`, not a misplaced
  asset. Cheapest probe: run one export, then `--dry-run` and read the
  reported lat/lon/depth. (2026-08-31) OPEN
  **SUPERSEDED (2026-10-02): the consequence was NOT bounded.** An identity
  or absent `transformToModel` returned before any check, so a type 0 export
  under a valid label was planned on the equator (NA167). See "The
  2026-10-01 deliverables are coordinate type 0" (2026-10-02 [NA167 H2075]).
  **SUPERSEDED IN PART (2026-10-02, same day):** not "before any check" -
  `resolve_to_global` read the CRS first and refused a sidecar naming none;
  what it skipped was the area-of-use and nav tests. See "What HEAD's
  placement checked" (2026-10-02 [CESIUM]).

- **The NA168 local frame is explained: a DCC transformation preset, which the
  repo's own export preset does NOT apply.** Found while writing
  `06-…` §3.6. `transformdb.xml` gives every `obj`-group DCC preset
  (`Unreal`, `Unity`, `Blender`) `rotation = -90 -90 0`, and the NA168 H2080
  sidecar carries exactly `settingsRotation="-90 -90 0"` with
  `exportCoordinateSystemType="2"` - so that export was made through a DCC
  preset and landed in a rotated local frame. The repo's
  `ModelExportParamsOBJ_NiraParts.xml` instead sets
  `MvsExportTransformationPreset="Custom"` with `MvsExportRotation{X,Y,Z}=0.0`
  and `MvsExportcoordinatesystemtype=3`.
  **Consequence:** the one scrambled frame this repo has ever decoded is NOT
  representative of what its own production preset writes, so the resolver's
  auto-detection is not merely defensive - the two known exports disagree
  about the frame, and a third behaviour is expected. It also means a stray
  DCC preset is a live hazard on any hand-made export: `Unreal` on a
  `.ply`/`.xyz`-class output is additionally a 100x enlargement, while on
  `.obj`/`.fbx`/`.abc` it is rotation-only. (2026-08-31) ESTABLISHED
- **Documentation of record updated for the Cesium/vertical work**
  (2026-08-31): `06-…` gains §3.5 (the vertical datum, the per-site geoid
  table, the PROJ ballpark trap) and §3.6 (export frames are a property of the
  preset - read the `.rsInfo`); `09-…` gains §2.21.1 (the `<Model>` tag and
  the `transformToModel` decoding, with the derive-don't-assume and
  reject-reflections rules); `12-…` gains **F-85..F-88** (vertical offset
  passing every check, PROJ's silent zero, Share-to-ion landing at the
  surface, local-frame publish relocating by hundreds of km); `10-…` §17.2.1
  carries the live-verified ion API contract; README gains two fast-path rows
  and updated censuses (88 failure modes; tags re-counted). (2026-08-31)

## [ORIENTATION] 2026-08-31 - assumed mount pitch, and the frame convention pinned

- **VERIFIED: the RealityScan frame transformation was already correct.**
  `rc_pitch = 90 + (vehicle_pitch - mount_down_tilt)` on the scale where
  **0 = nadir and 90 = horizontal**, which is RealityScan's own convention -
  `-renderMeshFromCustomPositionYPR` documents a camera at `(0,0,150)` with
  `yaw=pitch=roll=0` looking DOWN [OFFICIAL: appbasics/allcommands]. Yaw is
  `wrap360(heading_mag + declination)`; roll passes through from the nav. So
  the priors ARE composed with the vehicle's attitude, as intended. A
  same-session claim that "we write pitch from horizontal, so Port is 90 deg
  wrong" was previously refuted and remains refuted. (2026-08-31) ESTABLISHED
- **VERIFIED: per-camera overrides already worked.** `MOUNTS` is keyed by
  filename FAMILY (not by physical camera - the same Cinema unit is 10 deg
  down under legacy `camlower` names and 45 deg down under WCA `C###C`), and
  both implementations resolve lever arm and pitch through ONE lookup so an
  image can never take a lever arm from one table and a pitch from another.
  (2026-08-31) ESTABLISHED
- **REFUTED: there was no 10 deg default.** An unmeasured mount got NO pitch
  prior at all - `None`, written as empty Pitch and Pitch Accuracy columns.
  The fallback had been REMOVED by an audit on 2026-08-07, where it was
  pitch 0 deg ("this camera looks straight ahead") asserted at 10 deg
  accuracy. (2026-08-31) SUPERSEDED by the change below.
- **CHANGED (owner-stated 2026-08-31): an unmeasured mount now assumes 10 deg
  down at 30 deg accuracy.** `ASSUMED_MOUNT_DEFAULTS` in
  `modules/georeference/georeference_images.py`, consumed by BOTH
  implementations through `assumed_pitch_prior()`. Note this is a DIFFERENT
  claim from the one the audit removed - 10 deg down, not 0 deg ahead - but
  the audit's other objection still applies, so the accuracy is deliberately
  30 deg, the loosest any MEASURED mount claims (zeuss), because PD-0/PD-0b
  measured that over-tight orientation accuracy FRAGMENTS solves. Knobs:
  `--assumed-pitch` / `--assumed-pitch-accuracy` (geoall) and
  `--g_assumed_pitch` / `--g_assumed_pitch_accuracy` (module); a NEGATIVE
  assumed pitch restores the 2026-08-07 no-prior behaviour exactly.
  (2026-08-31) ESTABLISHED
- **The LEVER ARM is still never invented.** An unmeasured mount continues to
  contribute `(0, 0, 0)` metres. The Port-1 m incident was a POSITION
  invention and nothing in this change touches position - only the pitch
  prior. (2026-08-31) ESTABLISHED
- **VOYIS families are excluded from the assumption by name**
  (`NO_ASSUMED_MOUNT_FAMILIES`). Their poses come from the COLMAP bridge, so a
  vehicle-nav prior there is not a missing measurement but the WRONG PIPELINE,
  and falling back would mask a pipeline-selection error that the null in
  `MOUNTS` exists to surface. Verified: `l_*`, `r_*` and `image_left_*` stems
  still resolve to no pitch prior. `wca_starboard` DOES take the assumption
  (10/30) since it is merely unmeasured - and its unknown-camera warning still
  fires, so the run still says so. (2026-08-31) ESTABLISHED
- **The frame conversion had ZERO test coverage until today.** The function
  that decides which way every camera in every solve points was pinned by
  nothing, and the two implementations were free to drift - which is how the
  3-vs-15 orientation accuracy drift happened in a neighbouring table.
  `testing/test_camera_orientation_frame.py` (20 tests) now pins the 0=nadir
  scale, the vehicle composition, yaw wrapping, roll passthrough, the
  None-guards, and equality between the two implementations across four
  attitude cases. Suite 539 -> 559. (2026-08-31) ESTABLISHED
- **Port sits at the yaw/roll degeneracy boundary and now has a test saying
  so.** Its 0 deg mount puts it at ~90 deg on the nadir scale, within a couple
  of degrees of the singularity flagged in `13-…` §6.4. Unchanged behaviour;
  the hazard is simply no longer invisible. (2026-08-31) ESTABLISHED

## 2026-08-23 — onr2 stereo rig (Sony ILX-LR1 pair, 483 images), RealityScan 2.2.0.119430

Source for all of these: a 17-arm session driving RealityScan from the CLI on an external
stereo survey, censused from saved `.rsproj` files and exported XMP rather than from exit
status. Details and tables landed in `docs/rs-reference/` (05 §2.3, 06 §2.3/§2.4/§9-6,
13 §3.2/§3.5/§4.4/§6.2, README fast path).

- **Unresolvable `gpsLogFileFormat` GUID → position-only import, silently, exit 0.**
  Settles the §06 [CONTRADICTED] Side A / Side B conflict in favour of **Side A**: if the
  GUID named in `FlightLogParams.xml` is absent from the installed `flightlogs.xml`, no
  orientation and no per-image accuracy reaches the solver. Control cell vs an identical
  cell with the GUID installed: position 60/60 both; orientation 60/60 vs **0/60**;
  accuracies 60/60 vs **0/60**; `absPrior` `pose` vs **`registered`**; exit code 0 both.
  Mechanical check: grep the saved `.rsproj` for `absPrior="registered"` + missing `absu*`.
- **This failure was live on the session machine.** Installed `flightlogs.xml` had been
  hand-edited to `{B438A617-2424-…-58920F…}` while `RS_CLI/Metadata/FlightLogParams.xml`
  still named `{B438A617-2434-…-58980F…}`. §9 item 5's post-update check should compare the
  two GUIDs, not just look for a `B438A617` block.
- **Flight-log `FocalLength` is accepted and ignored** — closes §06 §9 item 6 (negative).
  No `FocalLength35mm` / `FocalPrior` in the project, supplied values absent from the whole
  file, and the solve ignores them; the same numbers via XMP move the solve onto them.
- **`xcr:Rig` requires a companion `rig<GUID>.rcrx` beside the images**; without it `-add`
  logs "Missing rig file" and the run dies with 0 registered. Reproduced 2/2. No `.rcrx`
  ships; the extension is in no Help topic. XMP alone cannot declare an image rig.
- **Transporting an external solve as locked poses works**: 392/483 in ONE component vs 87
  for the best self-alignment, rig baseline 225.42 mm against a measured 225.425 mm, 100 %
  of pairs within 5 %. `PosePrior` `locked` and `exact` behave identically and **both echo
  back as `initial`**. `Position`/`Rotation`/`FocalLength35mm` survive bit-for-bit;
  `CalibrationGroup`/`DistortionGroup` reset to `-1` and `DistortionModel` to `perspective`.
  Note this is transport, not validation — RealityScan adopted the poses, it did not re-solve.
- **XMP calibration grouping in the documented `xcr:` attribute form is honoured**:
  supplying `CalibrationGroup` collapses within-eye solved-focal spread from 10.4/23.0
  (p10–p90) to 0.23/0.18, and RealityScan echoes a real group id. It **renumbers** groups
  (1,2 → 2,3). Independent of §13 4.4's `Camera:`-form proof; says nothing about that form.
- **RealityScan 2.2 writes `xcr:Rotation` as a child ELEMENT**, not an attribute — contra
  Epic's sample and §05 2.3's "everything except Position is an attribute". Parsers must
  alternate. The reader nonetheless *accepts* attribute-form `Rotation` (partially answers
  §05 Q4).
- **Alignment is not repeatable on marginal geometry.** Bit-identical reruns: 26 vs 55, and
  76 vs 61 registered. Within-configuration spread (15–29) covered a third to a half of the
  range across thirteen configurations (26–87). `-align` exposes no seed key. An earlier
  ranking of distortion model / CLAHE / overlap / prior settings from this session was
  withdrawn on this basis — **run a replicate before attributing anything**.
- **§13 6.2 cannot be settled on nadir imagery.** A near-nadir camera's rotation is close to
  a 180° rotation, which is its own inverse (R = Rᵀ), so world→camera and camera→world are
  near-indistinguishable; three arms gave inconclusive separation. A rig-baseline check does
  not test it either, since the baseline depends only on positions.

## [NA165] 2026-08-31 - a DIAGNOSTIC zone plot could destroy a completed
## batching run (matplotlib 3.11.1 / Python 3.14)

Batching H2060 (29,069 Zeuss frames, pool layout, use_z on) computed 13
zones and 34,144 images-with-overlap, printed the full per-zone summary,
then died with:

    File "modules/image_batcher/batch_directory.py", line 778, in __plot_results
      fig1.savefig(kernel_plot_path, bbox_inches='tight')
    AttributeError: 'Path' object has no attribute 'simplify_thresh'.
      Did you mean: 'simplify_threshold'?

raised from matplotlib's Agg `draw_path_collection`. HOW DISCOVERED: the
run reported exit 0 through a `| tail` pipe (bash returns the LAST command's
status); re-run capturing `PYTHONRC` directly showed rc=1, and
`batched_images_by_zone/` was EMPTY despite the successful zone summary.

Two separate facts:

1. **Structural.** `__plot_results` is called at batch_directory.py:1254,
   UPSTREAM of both the accept prompt and the file copy. The PNGs are
   diagnostic and nothing downstream reads them, but an exception there
   discarded the entire clustering result. Now wrapped: the failure is
   logged as a warning and the batches still land on disk.

2. **Environmental.** matplotlib 3.11.1 on CPython 3.14.3 / numpy 2.5.2
   raises the above from `savefig` on a large PathCollection. The repo's
   requirements.txt pins `matplotlib>=3.11`, so a clean install reproduces
   it. Not yet isolated to a minimal case; the structural fix makes it
   non-blocking either way.

LESSON, generalised: this repo's own rule is "verify by census, never by
exit status" - and the same trap exists in the HARNESS. `cmd | tail`
reports tail's status. Capture `${PIPESTATUS[0]}` or redirect to a file.

## [NA165] 2026-08-31 - pool-mode components ALWAYS got bbox_utm = null
## (bbox_from_flight_log compared a full path against basenames)

`component_manifest.bbox_from_flight_log` builds `wanted` from member
BASENAMES and STEMS, then read the flight log's filename column and compared
the whole column value:

    name = parts[0].strip()
    key  = name.lower()
    if key not in wanted and os.path.splitext(key)[0] not in wanted:
        continue

In POOL layout that column is a FULL PATH by design (FLIGHTLOG_ARCHITECTURE:
the zone flight log carries the same canonical paths as the .imagelist), so
the comparison could never match and every pool-mode component got
`bbox_utm: null`. The docstring already claimed basename matching; the code
never took the basename OF THE LOG ROW. It also contradicts CONTRIBUTING.md's
"Consumers match by NORMALIZED BASENAME".

WHY IT MATTERS, not cosmetic: `component_analysis` treats a null bbox as
UNKNOWN EXTENT and borders such a component against every other one
(component_analysis.py:294,307), and `merge_zones.py:277` compares bboxes when
planning. So the whole merge plan degrades to "everything might touch
everything" without a single error being raised.

HOW DISCOVERED: NA165/H2060 single-scene align produced 20 components,
2,813/3,870 cameras (72.7%), and the census showed bbox=NULL on all 20 while
the run reported success. Fixing the matcher and recomputing from the same
untouched flight log gave real extents on all 20 (c0 32.5 x 12.5 m,
c1 15.5 x 49.7 m), so the data was always there.

Fix tries the raw column first, then its basename, so copy-layout logs that
already carry bare names are byte-identical in behaviour. Cover:
testing/test_component_manifest_bbox.py (suite 559 -> 566).

## [NA165] 2026-08-31 - THREE flight-log consumers ignored the pool layout's
## full-path filename column (one of them silently)

CONTRIBUTING.md states "Consumers match by NORMALIZED BASENAME" and commit 4c081ed
is titled "Basename-normalized flight-log consumers". Three consumers were
still comparing the RAW column, which in pool layout is a full canonical path
by design (FLIGHTLOG_ARCHITECTURE: the zone log carries the same paths as the
.imagelist). All three broke on NA165/H2060's 20-component single-scene align:

| consumer | symptom | loud? |
|---|---|---|
| `component_manifest.bbox_from_flight_log` | every `bbox_utm` null | NO - warning only, and null bbox means "unknown extent" to component_analysis, which then borders it against everything and degrades merge planning |
| `merge_zones.build_union_flight_log` | ZERO-rows refusal, merge aborted | YES - and correctly so; the guard exists because importing an empty union log ships an UNGEOREFERENCED merge with workflow_success true |
| `scale_oracle.load_nav_positions` | every component "scale UNMEASURED - too few images shared with the nav table" | NO - one warning per component, run continues |

The scale one is the dangerous shape: with `--scale_gate true` an unmeasurable
component is REFUSED FOR MODELLING, so this silently turns into "nothing gets
modelled" with only warnings to show for it.

HOW DISCOVERED: the merge refused with "1 zone log(s) ... matched none of the
2285 requested image(s)". Fixing that surfaced the scale one in the same log.
After the fix, `load_nav_positions` keys 3,870 rows and component c0's 716
members match 716/716.

All three now try the raw column FIRST and fall back to its basename, so
copy-layout logs carrying bare names are byte-identical in behaviour. Cover:
testing/test_component_manifest_bbox.py, testing/test_pool_flightlog_consumers.py
(suite 559 -> 572).

LESSON: "pool mode" is not one flag, it is a data-shape change (full paths in
the filename column) that every downstream consumer must honour. Grep for
`split(';')[0]` before adding another one.

## [NA165] 2026-08-31 - merge attempt 1 fused, then aborted on a broken
## measurement channel (peel harvest EMPTY)

With the three pool-mode flight-log consumers fixed, cluster_0's union log
went from 0 to 2,285 rows and the merge ladder actually ran:

    --- cluster_0 attempt 1: align_rematch over 5 components
        (target zone_all/zone_all_c0) ---

It produced `cluster_0_a1_c0..c5.rsalign` plus `cluster_0_a1.rsproj` in ~8
minutes, then refused:

    RuntimeError: cluster_0 attempt 1: peel harvest returned EMPTY but
    ...cluster_0_a1_c0.rsalign exists - the measurement channel is broken
    (pose sidecars were never written or never moved). Aborting the run
    instead of mis-scoring it.

Immediately before it, RealityScan reported `result code 2147942487 in 0
seconds` = **0x80070057 E_INVALIDARG** - the exportXMP call rejected its
arguments outright. (An earlier `2181038335` = 0x820000FF appeared during
setup and was NOT fatal.) So the fusion happened; only the harvest that
measures membership failed.

OPEN. Not chased further because the owner capped this run at ONE merge
evolution. The next session should start here: the peel harvest in pool mode
exports XMP sidecars beside the POOL images (RS_ALIGN_POOL_DIR), and the
merge scene's images come from imported components rather than a zone
imagelist - so the harvest directory the merge peel uses may not be the one
the merge scene's cameras actually resolve to. Check what path
MergeZoneComponents passes to -exportXMP against RS_ALIGN_POOL_DIR.

Resource peaks for the attempt, for budgeting: CPU 99%, commit 34.0 GB,
minimum available RAM 105.7 GB, minimum free disk 234.9 GB.

## [NA165] 2026-08-31 - scale-gate failures may be CAMERA ZOOM, not geometry
## (owner hypothesis, NOT investigated - noted for the next session)

Owner (2026-08-31): "Could also be a problem with the cameras zooming in -
happens occasionally."

Plausible and untested. The registry gives `zeuss` ONE calibration group with
an Approximate 23 mm prior, so a mid-dive zoom change makes several focal
lengths share one calibration - exactly the shape that yields scale error and
the "drift or a fold" wide-IQR verdict.

Circumstantial support already in hand, recorded so the next session does not
re-derive it: the six failing components are scattered across the dive
(14:17, 18:13, 19:32, 19:46, 19:51, 20:02) rather than forming one contiguous
block, which fits an INTERMITTENT cause better than a single settings change.
All six are small (42-99 cameras). The two worst are near-integer ratios -
c11 = 4.184 and c12 = 0.482, i.e. roughly 4x and 1/2x.

Scale by component (14 PASS / 6 FAIL, band 0.90-1.10):
  0.482 c12 | 0.854 c18 | 0.870 c9 | 0.885 c8 | 1.111 c6 | 4.184 c11   FAIL
  0.903 c16 | 0.915 c17 | 0.951 c10 | 0.966 c15 | 0.976 c7 | 0.999 c19
  0.999 c3  | 1.005 c2  | 1.019 c13 | 1.025 c1  | 1.044 c5 | 1.045 c4
  1.082 c0  | 1.099 c14

If confirmed, the fix is per-zoom-segment calibration groups rather than one
group for the whole dive. NOT PURSUED - owner said note it and move on.

## [NA165] 2026-08-31 - zoom hypothesis TESTED against solved focal lengths:
## explains AT MOST 1 of 6 scale failures (supersedes the note above)

The identity harvest writes per-camera XMP sidecars carrying
`xcr:FocalLength35mm`, and RealityScan solves them with
`xcr:CalibrationGroup="-1"` (each camera solved independently) even though
the registry declares `Camera:CalibrationGroup="1"`. So the solved focal per
camera IS observable, on all 2,813 registered cameras.

Distribution across the dive: median **24.5 mm** (registry prior 23, owner
stated ~28), p25 22.6, p75 26.2. Per-30-min medians stay in 19.9-36.1 - there
is NO sustained 2x or 4x shift anywhere in the dive. What does exist is a
heavy TAIL: 35 cameras above 100 mm, max 11,203 mm, and p95 blowing out to
92 mm in the 18:00 bin. That is the signature of focal/depth ambiguity under
near-zero parallax, not of a lens changing.

Per component, median solved focal vs measured scale:

    all 20 components      r = -0.643
    excluding c11          r = +0.093
    passing components     r = +0.011

The correlation is ENTIRELY one outlier. Five of the six failures (c12 0.482,
c18 0.854, c9 0.870, c8 0.885, c6 1.111) have perfectly ordinary focals of
22.1-25.5 mm, so their scale error is not focal-driven.

c11 is the exception and deserves its own line: scale 4.184, median focal
**16.0 mm**, tightly clustered (p95 16.3, max 16.4) - a confident solve well
below the 24.6 cohort median. But 16 mm is WIDER, not zoomed IN, and its
imagery (19:34) is a wide OBLIQUE view down a talus slope with a large
in-frame depth range, versus c0's near-nadir view of flat crust. Weak
geometry explains it at least as well as a lens change.

VERDICT: the owner's zoom hypothesis is not supported as the general cause.
It cannot be fully excluded - these frames carry NO EXIF whatsoever, so
there is no lens telemetry to check against, and a zoom fighting a fixed
calibration group would also perturb the solve. But the measured focals say
the dominant driver is the 3.8 cm baseline geometry, which is what the scale
oracle's own "drift or a fold" wide-IQR verdict already said.

## [NA165] 2026-08-31 - run_models ignored the merge report's recorded
## --scale_gate answer and refused components anyway

merge_zones writes the operator's answer as
`{"scale_gate": {"enabled": false, "min": 0.9, "max": 1.1}}`. The workspace
modelling loop in run_models.py gated on `status != 'pass'` unconditionally
and never read that field, so a workspace deliberately assembled with
`--scale_gate false` still had its out-of-band components refused with
`SCALE GATE: <name> not modelled`.

HOW DISCOVERED: owner asked for every component modelled and exported
regardless of scale ("as long as the scale is preserved"). The assembly was
built with `--assemble_only true --scale_gate false`, the report correctly
recorded `enabled: false`, and the first modelling pass still skipped
zone_all_c18 (0.853) and zone_all_c16 (0.899). Caught on the FIRST component
boundary because run_models works smallest-first - the cost ladder paid for
itself immediately here, since the alternative was discovering it after the
716-camera component had spent 2.5 h.

Fixed via a testable `scale_gate_enabled(report)` helper. Absent or malformed
field = True (keep gating): silently MODELLING what a previous run refused is
the worse of the two failures. Disabling the gate stops it REFUSING, not
MEASURING - the measured scale is still recorded in the model entry, and the
bypass is logged per component as `scale_gate_bypassed`.

Suite 573 -> 578.

## [NA165] 2026-09-01 - run_models wrote a full dated project copy right
## after aborting for LOW DISK, and filled the volume doing it

`run_models.py` ends with "ONE dated RC_projects copy via SaveProjectCopy.bat".
That copy duplicates the ENTIRE project, and it ran unconditionally whenever
any component had succeeded - including immediately after the loop had just
stopped itself on the 50 GB disk floor.

Sequence on NA165/H2060, verbatim from the log:

    02:58:03 model zone_all_c5: success=True in 58.9 min
    02:58:03 ABORT: below the 50 GB floor
    02:58:03 project complete - single dated copy -> RC_projects\...20260901.rsproj
    02:59:43 process 20533 finished with result code 2147942512 in 77 seconds
    02:59:45 SaveProjectCopy.bat failed (exit code 1)

`2147942512` = **0x80070070 ERROR_DISK_FULL** - the same code FINDINGS already
records for the H2023 hull model. C: went to **0.01 GB free**, and the partial
31.8 GB copy had to be deleted by hand to recover the machine. The master
project itself was untouched (GenerateModel had already saved it in place),
so nothing modelled was lost - 14 of 20 components survived intact.

Fixed: the dated copy is skipped when the run hit the disk floor, and also
when free space is below 2x the floor, with the reason recorded in
models_report.json as `dated_copy: {skipped: ...}`. The in-place project is
already saved; the dated copy is a convenience and is not worth the volume.

RELATED, and the reason this mattered so much: `-clearCache` does NOT clear
everything. Two full flushes with nothing running left an 87.9 GB cache
subdirectory holding files back to 09:39. The documented flush recovered
138.8 -> 2.7 GB once and 148.2 -> 90.6 GB the next time, so its effectiveness
is not something to plan capacity around.

## [NA165] 2026-09-01 - `-clearCache` does NOT reclaim the cache, and the
## cache grows ~72 GB PER COMPONENT during modelling

Two measurements from the H2060 modelling run, both load-bearing for capacity
planning:

**Growth.** Modelling a single 166-camera component (zone_all_c4) grew the
cache from 90.6 GB to 163.2 GB - **+72.6 GB**, at a steady ~550 MB/min. The
components still outstanding were 482 and 716 cameras. Cache growth, not model
output, is what sizes the disk requirement: `master` was only 70.7 GB with 14
components modelled, while the cache alone was 163 GB.

**Recovery.** `FlushCache.bat` (-clearCache, retention 0) is NOT reliable:

    flush 1 (idle machine)      148.2 -> 2.7 GB    full
    flush 2 (idle machine)      148.2 -> 90.6 GB   left an 87.9 GB subdir
                                                   holding files back to 09:39

The residue is not age-based (retention was 0) and survived a second flush.
Capacity cannot be planned assuming the documented flush works.

What DOES work: with no RealityScan process alive the cache is COLD, and
resetting the directory recovers everything - measured 164.3 GB reclaimed in
one operation, C: 42.4 -> 206.7 GB. Epic's warning is about deleting from a
cache IN USE, and this repo's own note says "relocating is the safe lever";
a cold directory reset is that same operation. The driver
(`_agent/supervise.py`) now tries -clearCache first and falls back to a cold
reset only after proving no instance is alive.

PRACTICAL RULE for a long modelling run on a constrained volume: budget
~75 GB of cache per mid-size component, recover the cache fully between
components, and never assume -clearCache did it - measure free space after.

## [NA165] 2026-09-01 - RESOLVED: exportCoordinateSystemType="3" writes ECEF,
## and globalCoordinateSystem in that case is a STALE label, not the data

Closes the standing OPEN item ("`MvsExportcoordinatesystemtype` 3 (OBJ/FBX) is
unverified"; "0 and 3 have never been seen in a written `.rsInfo`") and
HANDOFF's export-readiness row "geometry in a declared CRS - UNVERIFIED".

FIRST SUCCESSFUL `ExportDeliverables` RUN ON THIS MACHINE. HANDOFF said it had
never produced output here; on 2026-09-01 it wrote OBJ-by-parts with diffuse /
normal / unwrap texture pages, 710 MB for the first component.

The written `.rsInfo` (zone_all_c17, OBJ) says:

    globalCoordinateSystem="+proj=utm +zone=55 +datum=WGS84 +units=m +no_defs"
    globalCoordinateSystemName="epsg:32655 - WGS 84 / UTM zone 55N"
    exportCoordinateSystemType="3"
    transformToModel="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"   (identity)

H2060 is UTM **2 SOUTH** (EPSG:32702, central meridian -171). Zone 55N has
central meridian 147E - the other side of the planet. But the DATA is fine;
only the label is wrong. Measured on 300,000 exported vertices:

    vertex X  -6070900 .. -6070897     <- ECEF magnitudes, and the same values
    vertex Y  -1175001 .. -1174995        the XMP <xcr:Position> carries
    vertex Z  -1555379 .. -1555375

    read as ECEF (EPSG:4978) -> lat -14.21027 lon -169.04608 h -681.8 m
    H2060 site                  lat -14.21089 lon -169.04633 seabed ~ -690 m
    read as the DECLARED 55N -> lat -6.680 lon 95.844  (Indian Ocean)

So **type 3 = "same as XMP" = GEOCENTRIC/ECEF**, `transformToModel` is
identity because no transform is needed, and `globalCoordinateSystem` is a
leftover project/app setting that does NOT describe the exported geometry.
Anything that trusts that attribute will place the mesh ~16,000 km away.

CONSEQUENCE FOR PUBLISHING: `cesium_placement` reads `.rsInfo` for the CRS and
derives the correct reading of `transformToModel`, validating against the CRS
area of use and the dive's nav envelope. A UTM-55N area of use against a Samoa
nav envelope will not validate, so it should REFUSE rather than mis-place -
the designed safety net, and worth confirming on a `--dry-run` before any
publish. The fix is to treat type 3 as EPSG:4978 (which the vertices prove) or
to pin a project/output CRS so the attribute stops lying; no workflow pins one
today, which is exactly the gap HANDOFF flagged.

**SUPERSEDED (2026-10-02):** the safety net described above did not exist for
this sidecar. Its identity `transformToModel` made `resolve_to_global` return
before the area-of-use and nav checks, so it would have been planned at the
55N reading computed above. Type 3 is now refused outright, not read as
EPSG:4978. See "The 2026-10-01 deliverables are coordinate type 0"
(2026-10-02 [NA167 H2075]).

## [NA165] 2026-09-01 - the dense-PLY source model does not survive
## GenerateModel, and one missing optional format killed a 20-component export

`ExportDeliverables.bat` exports three formats per component from named
models: OBJ and FBX from `<comp>_Simplified_Textured`, then the dense PLY from
`<comp>_HighPoly_Raw`. On the H2060 master project the third step failed:

    === Exporting zone_all_c17 ===
      OBJ (Nira, by parts)          OK
      FBX (by parts)                OK
      Dense colored PLY from zone_all_c17_HighPoly_Raw
    ERROR: RealityScan reported a failure during: -selectModel "zone_all_c17_HighPoly_Raw"

`_HighPoly_Textured` is absent too - only `_Simplified_Textured` exists.
GenerateModel's own header claims it keeps THREE models
(`_HighPoly_Raw`, `_HighPoly_Textured`, `_Simplified_Textured`), but its
rename chain (98 -> 124 -> 126) and intermediate-cleanup loop leave one, and
its "Verifying the deliverable still exists" check only ever confirms
`_Simplified_Textured` - so losing the other two is SILENT.

**The expensive part was the blast radius.** `:run` treats a non-empty errors
file as fatal, and that file is STICKY, so the failed `-selectModel` on the
FIRST component aborted the whole workflow: 19 components that had nothing
wrong with them were never touched, after component 1 had already written good
OBJ and FBX.

Note also that this is the SAME `0x80070057` that modelling shrugs off. It is
benign there because nothing reads the errors file; in export it is fatal.
"Benign" is a property of the CONSUMER, not of the code.

Fix, in two halves that must agree:
- `RS_EXPORT_SKIP_PLY=1` makes the .bat SKIP the PLY block. A skip, not a
  tolerated failure: a tolerated failure would poison every later component
  through the sticky errors file, and hard rule 4 forbids clearing it .bat-side.
- `export_deliverables.expected_kinds()` drops `ply` from the CENSUS under the
  same flag. Without this the census correctly failed a run whose OBJ and FBX
  were complete. The census keeps full teeth for every format still requested -
  `testing/test_export_kinds.py` pins that a missing OBJ is still caught while
  PLY is exempt.

Smoke fixture (one component) went rc=1 -> rc=1 -> rc=0 across the two halves;
it caught BOTH a wrong fallback name and the census mismatch before either
reached a 20-component run. Suite 578 -> 584.

## [NA165] 2026-09-01 - the dated-copy guard needed to be SIZE-aware, not
## threshold-aware (second incident, same code)

The first fix skipped the dated project copy when the run hit the disk floor,
or when free space was under 2x the floor. That was still wrong. Second
incident the same day:

    free before : 157.2 GB   (comfortably past 2 x 50 GB, so the guard allowed it)
    copy written : 119.5 GB
    free after  :  43.3 GB   <- the export stage then started here
    flush freed :  -0.0 GB   (cache was already clean; nothing to reclaim)

A fixed threshold only asks "is there room to START". It never asks "is there
room to FINISH", and a copy that fits while stranding the next stage is not
worth writing. `project_size_gb()` measures the .rsproj PLUS its sibling data
directory - the .rsproj alone is ~1 MB and tells you nothing - and the guard
now requires `project_size + MIN_FREE_GB <= free`. Measured against the real
project it returns 119.5 GB, exactly the size of the copy that was written, so
the guard would have refused (119.5 + 50 > 157).

Recovery both times was the same: delete the duplicate. The in-place master
project is saved by GenerateModel and was intact throughout - 20 modelled
components never at risk.

GENERAL LESSON, and the fourth instance of this shape today: a guard that
reads one number and compares it to a constant is a guard against the wrong
question. The stall detector watched a hardcoded log list, the flush probe
sampled an instance mid-teardown, the completion watcher grepped a whole log
including history, and this one measured headroom without measuring the thing
that would consume it.

## [NA165] 2026-09-02 - RESOLVED: the dense-PLY "missing model" was a missing
## -selectComponent, and 21856/0x80070057 is the SELECT-FAILED signature
## (supersedes the 2026-09-01 entry, which misdiagnosed this)

The earlier entry concluded the PLY source model "does not survive
GenerateModel". **That was wrong.** The master project's own XML lists all
three models for every one of the 20 components:

    <model name="zone_all_c0_HighPoly_Raw"      fileName="...model57.dat" .../>
    <model name="zone_all_c0_HighPoly_Textured" fileName="...model58.dat" .../>
    <model name="zone_all_c0_Simplified_Textured" fileName="...model59.dat" .../>

The real cause: **ExportDeliverables never calls -selectComponent.**
`-exportModel` resolves a model by name on its own, which is why OBJ and FBX
worked, but `-selectModel` needs component context and fails without it.
GenerateModel.bat:93 selects the component before its own -selectModel calls;
the export workflow never did.

WHY IT LOOKED LIKE A MISSING MODEL, and the thing worth remembering:
`process 21856 finished with result code 2147942487` (0x80070057) is
RealityScan's signature for **-selectModel failing to resolve a name**. Proof:
the `expected_select_<inst>_Model_9.txt` markers the sweep produces for
deliberately-absent names contain that byte-identical string. So the same code
means "no such model" AND "cannot select in this context", and the second
reading never occurred to me until I read the marker files.

I had also called this code "benign" after seeing it during MODELLING. It is
benign there only because GenerateModel selects a component first and the code
appears in tolerated try_delete_model paths. Benign is a property of the
CALLER, not the code.

Fix: `call :run -selectComponent "%comp%"` at the head of :export_component,
and the PLY source restored to `_HighPoly_Raw` (the original, correct name).
Verified on a one-component smoke fixture: rc=0 in 4.1 min, producing
`zone_all_c17_dense.ply` at 781.2 MB alongside OBJ, FBX and 18 texture pages.

RS_EXPORT_SKIP_PLY survives as an escape hatch but is no longer needed.

## [NA165] 2026-09-02 - RESOLVED: the merge peel harvest scanned the wrong
## directory in pool mode (closes the OPEN item from 2026-08-31)

The 2026-08-31 entry left this open with a hypothesis. The hypothesis was
right and the fix is one line.

`-exportXMPForSelectedComponent` writes sidecars BESIDE THE SOURCE IMAGES. In
pool layout those live in `RS_ALIGN_POOL_DIR`; a pool zone folder under
`RS_MERGE_IMAGES_ROOT` holds only an `.imagelist` and a flight log - no
images, and therefore no `.xmp` to find. MergeZoneComponents.bat:262 harvested
`%RS_MERGE_IMAGES_ROOT%` unconditionally, found zero files, and the driver
aborted:

    RuntimeError: cluster_0 attempt 1: peel harvest returned EMPTY but
    ...cluster_0_a1_c0.rsalign exists - the measurement channel is broken

The merge had FUSED - `cluster_0_a1_c0..c5.rsalign` were on disk after ~8
minutes - and was thrown away unscored because the thing that measures it
looked in an empty folder.

`AlignZone.bat:56-57` already carries the correct pattern (`harvest_dir`
defaults to the input dir, overridden by `RS_ALIGN_POOL_DIR`). Mirrored here.

This is the FIFTH consumer in this codebase to break the same way: pool layout
moves where data lives, and a consumer keeps looking in the pre-pool location.
The other four were `component_manifest.bbox_from_flight_log`,
`merge_zones.build_union_flight_log`, `scale_oracle.load_nav_positions`, and
the align stage's own `RS_ALIGN_POOL_DIR` gate. When adding a pool-mode
consumer, grep for `RS_MERGE_IMAGES_ROOT`, `images_root` and `split(';')[0]`
first.

## [NA165] 2026-09-02 - the STICKY errors file is what turned every small
## fault into a total run loss (design note, not yet fixed)

`:run` decides success by testing whether `errors_<instance>.txt` is
NON-EMPTY after each delegated command. That file is per-instance and
persists for the whole RealityScan session; only `RealityScanCLI` clears it,
pre-run. Two consequences, both hit this week:

1. **Misattribution.** The file records the last error from ANY source, so
   `:run` blames whatever command it just issued. The dense-PLY bug looked
   like "model missing" for hours because a failed `-selectModel` (0x80070057)
   was reported against the model NAME rather than the missing component
   context.
2. **No tolerated failures.** A workflow cannot let one optional step fail and
   continue, because the dirty file fails every following `:run`. Skipping the
   PLY had to be a SKIP (`RS_EXPORT_SKIP_PLY`), not a caught failure - and one
   optional format killed a 20-component export outright.

The codebase already has the right primitive: `try_delete_model` /
`try_filter` / `run_peelrename` MOVE the file to `expected_<reason>_<inst>.txt`
- tolerating the error while preserving the evidence, without violating hard
rule 4 (which forbids DELETING it .bat-side). That pattern is applied ad hoc
per call site. A shared `:try_run <expected-tag> <cmd...>` would let any
workflow mark one step as optional; today each one reinvents it or, more
often, cannot tolerate anything at all.

## [NA165] 2026-09-02 - the master project carries THREE CRS entries and no
## workflow pins an output CRS (extends the 2026-09-01 export-CRS finding)

`NA165_H2060_master.rsproj` contains:

    name="epsg:32655 - WGS 84 / UTM zone 55N"   <- what the export declared
    name="epsg:32702 - WGS 84 / UTM zone 2S"    <- the CORRECT frame for H2060
    name="epsg:32757 - WGS 84 / UTM zone 57S"   <- NA173's zone, from another cruise

So the right CRS was present in the project and the export still wrote the
wrong one into `.rsInfo`. Combined with the earlier finding that
`exportCoordinateSystemType="3"` puts the GEOMETRY in ECEF regardless, the
`globalCoordinateSystem` attribute is not merely stale here - it is chosen
from a list that accumulates across cruises, so it will keep being wrong in a
way that varies by machine history.

HANDOFF's export-readiness row already flagged "no workflow pins a project or
output CRS" as the open risk. This is that risk, observed. Until a workflow
pins it, treat `globalCoordinateSystem` in any `.rsInfo` this repo produces as
untrusted, and derive the frame from the geometry (ECEF for type 3) or from
the flight log's own zone tag.

## [NA165] 2026-09-02 - FIXED: pin the project/output CRS at flight-log import
## (answers the [OPEN] in rs-reference 06 3.2; the 55N label was ARBITRARY)

The 2026-09-01 entry called the exported `globalCoordinateSystem` "stale". It
is worse than stale - it is ARBITRARY, which looks authoritative. Mechanism,
read out of the master project XML:

    <coordinateSystem name="epsg:32655 - UTM zone 55N" index="1" .../>
    <coordinateSystem name="epsg:32757 - UTM zone 57S" index="2" .../>
    <coordinateSystem name="epsg:32702 - UTM zone 2S"  index="3" .../>
    <projectCoordinates index="2"/>
    ... every image prior: absCs="3"

Three separate things, none of them agreeing:
* the project ACCUMULATES a list of coordinate systems across cruises (57S is
  NA173's; 55N is older still - neither is in this cruise's params XML, so
  they arrive via RealityScan's own app state);
* the list ORDER is not stable - the align project held the same three as
  57S/2S/55N and the master as 55N/57S/2S;
* `projectCoordinates` selected a LEFTOVER (57S) in BOTH projects, never 2S.

The dive's real CRS reached only the PER-OBJECT scope: all 2,372 image priors
carry `absCs="3"` = 32702, correctly, from the flight-log params XML. The
export then wrote the list's FIRST entry.

rs-reference 06 3.2 already documented the three scopes, that Help says to set
the project CRS BEFORE importing, that "this repo never calls
-setProjectCoordinateSystem", and marked the consequence [OPEN]. This is the
consequence.

REFUTED along the way: the per-image XMP sidecars are NOT carrying coordinate
data. All 29,069 in the pool are calibration-only (CalibrationGroup,
FocalLength35mm, DistortionModel); ZERO contain `xcr:Position`, lat/lon or any
CRS. Nothing needs eradicating on the input side - the priors come from the
flight log, as intended. The ECEF geometry comes from
`MvsExportcoordinatesystemtype=3` ("same as XMP"), an EXPORT setting.

FIX: the align module derives `RS_PROJECT_CRS=epsg:<code>` from the flight
log's own zone tag and AlignZone pins BOTH scopes with
`-setProjectCoordinateSystem` / `-setOutputCoordinateSystem` BEFORE
`-importFlightLog`; ExportDeliverables re-asserts the output scope on the
project it loads. Both guarded on the var being defined and non-empty, so an
unset value can never pass an empty argument.

TRAP found while testing, worth its own line: `epsg_for_utm_zone` takes an
MGRS BAND, and bands N..X are NORTHERN. `epsg_for_utm_zone(2,'S')` returns
**32602 (north)**, not 32702 - because MGRS band S is northern, while the
hemisphere notation "2S" that ROVDataConcat writes means SOUTH. Both notations
are live in this pipeline. Pinned by test.

Suite 589 -> 597.

---

## 2026-09-03 [NA165 H2060] `-selectModel` on a missing name is a SILENT NO-OP — and it makes every blind `-deleteSelectedModel` a wrong-model deletion

**This is the most dangerous thing found in this codebase so far.** It destroys
data, reports success, and the existing repo scripts use the exact pattern that
triggers it.

Proven directly, against a loaded component of the H2060 master:

```
-selectModel zone_all_c15_Simplified_Textured   -> selected = ..._Simplified_Textured   lastError:0
-selectModel zone_all_c15_THIS_DOES_NOT_EXIST   -> selected = ..._Simplified_Textured   lastError:0
```

The second command changed nothing and reported **no error**. Not a non-zero
`lastError`, not a marker file, nothing. The previous selection stays live.

So this sequence does not do what it reads like:

```bat
call :run -selectModel "SomeIntermediate"   :: silently no-ops if absent
call :run -deleteSelectedModel              :: deletes WHATEVER WAS SELECTED
```

When the named model is absent, the delete lands on the *working* model.

**How it was found.** A first version of the decimation tool dropped
simplification intermediates with exactly that pair. On component c15 it ran
three passes correctly (`DecRaw3` = 1,418,418 = 2,770,844 x 0.8^3, exact) and
then deleted its own high-poly source mid-loop; later passes re-derived from
the wrong mesh, so `DecClean3`, `DecRaw4` and `DecClean4` all reported the
full-density 9,706,654 triangles. The component finished with **`_HighPoly_Raw`
gone entirely**. The `:run` gate did not fire once — there was no error to
catch.

**`ModelToFinal.bat` has this pattern.** Its intermediate cleanup is
`-selectModel "SimplifyPass%%IRaw"` followed by `-deleteSelectedModel`, ×7. It
has not misfired because those names are always present on the happy path — but
any partial run, rename change or early failure turns it into a deletion of the
final model. NOT YET FIXED — flagged here because changing a production script
mid-flight is the owner's call.

**RULE: never issue a destructive operation after an unverified select.**
`run_decimate.py` implements this: `select()` re-reads the model name back out
of `-exportReport` and returns False on mismatch, and `delete()` refuses to act
unless the select verified. An absent name becomes a safe skip.

This also SUPERSEDES the earlier reading (2026-08-07) that a failed
`-selectModel` sets `0x80070057` through the process trigger. That was a
different failure — selecting where no model could be resolved at all. Selecting
a **bogus name inside a component that has models** is silent.

## 2026-09-03 [NA165 H2060] `-exportReport` runs headless, does not block, and is the repo's model-measurement primitive

Closes hardening cells U7/U14, open since 2026-07-23.

Delegated to a headless instance holding the 119 GB H2060 master:
`-exportReport <out> "<install>\Reports\SelectedModel.html"` returned in
**3.87 s**, wrote 14,864 bytes, left `lastError:0` and the instance idle at
`progress:0.0%`. It does **not** block the way `-exportRegistration` does.

`SelectedModel.html` renders `$(modelTriangleCount)`, `$(modelVertexCount)`,
`$(modelTextureCount)` and `$(modelTexelSize)` for the current selection, so a
script can now **measure** a mesh instead of inferring size from `.dat` bytes.
Parse by anchoring on the label row — the value is in the `<td>` on the NEXT
line. It doubles as the only way to prove a select landed (finding above).

**A custom template is not a drop-in.** A minimal hand-written template holding
only `$(modelTriangleCount)` produced a **0-byte file** and
`lastError:-2147467259` (E_FAIL), while the shipped template succeeded against
the same selection seconds later; passing the third `true` parameter did not
help. Templates need scaffolding that is not documented. Use the shipped ones.
[OPEN: what a custom template actually requires]

## 2026-09-03 [NA165 H2060] Four fixed simplify passes is 41%, not a budget

`GenerateModel.bat` ends every component with four relative-80% passes.
0.8^4 = 0.4096, and H2060's twenty "Simplified" models measured **2,770,844 to
42,414,945 triangles** — the reduction is a fixed *ratio*, so the result is
only as small as the input was. Measured Simplified/HighPoly across all twenty
components: 0.4096 to four decimals every time, which also shows `-cleanModel`
removes essentially nothing and that the geometric model predicts pass counts
reliably.

A budget needs `ceil(log(budget/N0)/log(0.8))` passes measured per component —
9 to 20 for a 500k budget here, 279 passes across the cruise. `run_decimate.py`
computes it from the measurement primitive above.

Related trap: `_HighPoly_Raw` and `_HighPoly_Textured` are NOT the same mesh.
c15 measured 9,706,654 raw vs 6,767,368 textured — texturing applies the
unwrap's large-triangle removal. Seed from the one you mean.

## 2026-09-03 [NA165 H2060] "Adaptive" named the wrong unwrap style for a month, and a 16K page can still reach an export

Owner asked for adaptive texturing and meant `unwrapStyle=AdaptiveTexelSize`.
The repo's shorthand — "MaxTexturesCount IS the adaptive mode", in
`GenerateModel.bat` and echoed in the docs' recommendation table — names a
DIFFERENT style. `AdaptiveTexelSize` clamps an estimated texel between
`unwrapMinTexelSize`/`unwrapMaxTexelSize`; `MaxTexturesCount` auto-fits texel to
a page budget. Both comment and docs corrected; new presets
`Texturing_AdaptiveTexel_4k.xml` / `Unwrapping_AdaptiveTexel_4k.xml` are the
first repo files to use the style, at the Help defaults 0 (optimal) and 4
(100x optimal).

**Owner cap: nothing above 4096 may reach an exported deliverable** — "we
should never be exporting 16k files". Audited all six profiles carrying
`16384`:

- `Texturing_MaxTextureCount4_16k`, `Unwrapping_Simplified_4x16k` — unreferenced.
- `Texturing_MaxTextureCount1_16k`, `Texturing_HighPolyTexture`,
  `Texturing_SimplifiedTexture` — opt-in presets or the deprecated workflow.
- `Unwrapping_Simplified` (**1 x 16384**) — **live**: `ModelToFinal.bat` picks the
  exported model's unwrap by texture preset, and ONLY `4x8k` gets a matched
  unwrap. Every other preset (`8k`, `16k`, `highpoly`, `fixed100`, `fixed50`)
  falls through to it. Asking for *smaller* 8K textures therefore exports a
  **16K** page — the cap breached by the branch meant to respect it. The default
  preset is `4x8k`, so the default path is safe and the defect stays invisible
  until someone passes an explicit preset. NOT YET FIXED — owner's call.

Also corrected: the docs registry attributed `Texturing_MaxTextureCount4_16k.xml`
to `GenerateModel.bat` step [6/8]. That step actually sets
`Texturing_MaxTextureCount4_8k.xml` ("8K cap, owner 2026-07-31"); the row was
stale and made a compliant script look non-compliant.

## H2080 per-component model+export campaign (2026-08-31)

Driving 64 named components of a GUI-built `NA168_H2080.rsproj` through
GenerateModel → ExportDeliverables, on an agent-owned COPY with a named
headless instance while the operator's GUI stayed open. Findings below are all
from that run.

- **`-exportModel <name>` resolves a model name GLOBALLY, but `-selectModel
  <name>` resolves it only within the ACTIVE component.** Established by
  controlled comparison, not inference: `ExportDeliverables.bat` wrote
  `NA168_H2080_c44`'s OBJ (2.1 GB, 15 files) and FBX (763 MB, 13 files) via
  `-exportModel`, then failed on `-selectModel "NA168_H2080_c44_HighPoly_Raw"`
  with **2147942487** (0x80070057) for a model verified present in the saved
  scene. Failed twice under the stock workflow; succeeded on the first attempt
  with a single `call :run -selectComponent "%comp%"` added ahead of the model
  lookups. Operation id **21856 = selectModel** (same id/code appears in the
  tolerated `expected_select_*Model N*` files from the residual sweep).
  CONSEQUENCE: **`ExportDeliverables.bat` cannot export more than one
  component per run** despite taking a multi-component name list — it has only
  ever worked because observed runs exported the component the preceding
  `GenerateModel` left active. The dense-PLY step is where it bites, being the
  only step needing a model other than `<comp>_Simplified_Textured`.
  Fix is a one-line `-selectComponent` in `:export_component`. [NA168]
  (2026-08-31) ESTABLISHED

- **The same scoping makes any TOLERANT model-delete silently no-op, and it
  reports success.** `:try_delete_model` is deliberately forgiving of a failed
  `-selectModel` (correctly — that is what lets the "Model 1".."Model 9" sweep
  skip absent names). For a non-active component the select fails with the same
  not-found code, the helper moves the marker to `expected_select_*` and
  returns 0 WITHOUT deleting. Measured: a 4-component prune pass deleted only
  the last-modelled (active) component and left **9 of 12 models** in the
  scene, while the workflow exited 0. Any prune/sweep over multiple components
  needs `-selectComponent` first, or its success means nothing. FIX VERIFIED:
  with `call :run -selectComponent "%tag%"` added ahead of the deletes, the
  next 3-component prune removed all 9 models (verified by parsing the saved
  `.rsproj`, not by trusting the exit code), and the scene fell 56 -> 34.5 GB. [NA168]
  (2026-08-31) ESTABLISHED

- **`-deleteSelectedModel` + `-save` removes the model from the project graph
  but does NOT reclaim its data files.** After modelling, exporting and pruning
  ONE mid-size component the scene grew **23.7 → 30 GB** with **148 new files**
  left behind — `model<GUID>_tex0..3_2.dat` at 576–706 MB each plus
  `model<N>.dat_rnd.dat` at 343 MB — none referenced by the saved `.rsproj`.
  Pruning models therefore bounds SAVE TIME but not DISK. Same shape as
  "CLI component deletion does not persist through save". Practical reclaim on
  a scratch scene is to discard and re-copy it from a pristine template, not to
  prune harder. [NA168] (2026-08-31) ESTABLISHED

- **Cache is the dominant disk consumer on a multi-day campaign, not the
  deliverables.** Retention defaults to 7 days so nothing is reclaimed while a
  campaign runs. Measured on H2080: **~20–30 GB of cache per component
  modelled** (91 GB after 7, 159 GB after 9) against ~2.5 GB of deliverables
  each. Budget the cache first and flush between batches
  (`FlushCache.bat`, main). Corroborates main's own note "7-day default kept
  918 GB". [NA168] (2026-08-31) ESTABLISHED

- **The `identity_r<K>` migration left THREE readers unported, not one - and
  one of them is a deliverable gate that is now dark.** `AlignZone.bat`
  writes `identity\<scene>_c<K>.csv` (line 255) on the default path, with
  the legacy XMP harvest surviving only behind `RS_LEGACY_XMP_IDENTITY=1`
  (line 216). Three readers still expect the retired layout:

    realityscan_interface.py:548  capture_component_identities  -> no manifest
    scale_oracle.py:229           load_solved_positions(identity_r0)
    run_models.py:81              identity_r0 beside the rsalign

  The first is the known merge blocker (`merge_zones` exits 1 with "No
  manifested components"). The second is worse in kind: `scale_oracle` is
  called from `merge_zones.py:194` for EVERY input component, its own
  docstring calls it "a DELIVERABLE GATE" added after a 0.236-scale
  component reached a deliverable, and on the default align path it now
  reads an absent `identity_r0`, gets `{}`, and returns **'unmeasured'**
  instead of failing. A gate that reports 'unmeasured' for everything is
  not a gate. `run_models.py:81` degrades the same way. Fused components
  are unaffected - merge attempt dirs do get `identity_r0` from
  `MergeZoneComponents.bat:248` - which is precisely why this stayed
  invisible. When migrating a layout, grep for the OLD path name across the
  whole repo and port every hit; porting the one that throws and leaving
  the ones that degrade gracefully is how a safety net goes dark quietly.
  [NA165] (2026-09-02)
  ESTABLISHED

- **`-selectModel` needs `-selectComponent` in TWO places in
  ExportDeliverables.bat, and the second runs on every job.** The known
  site is line 123 in `:export_component`. The sweep found line 146 in
  `:try_delete_model`, driven by the "Model 1".."Model 9" residual loop at
  lines 77-79, which fires immediately after `-load` on EVERY run with no
  component ever selected. That helper is deliberately tolerant (it moves
  the error marker to `expected_select_*` and returns 0), so every residual
  owned by a non-active component is silently kept and line 82 still echoes
  "residuals removed". `GenerateModel.bat:179` has the same shape and its
  own comment states the premise - "by the sixth component the name can be
  'Model 6'" - so those residuals are BY DEFINITION owned by a different
  component than the one selected at line 93. `ModelToFinal.bat:146` is a
  third instance and is unfixable from the caller: it attaches to a running
  instance and takes no component argument at all.
  Correction to an earlier note in this file: the line-123 failure is NOT
  silent. `ErrorWriter.bat` appends the code and `:run` aborts on a
  non-empty errors file, so the run dies at :fail before the PLY is
  written - no wrong or uncoloured model can ship. The real cost is that
  the whole multi-GB session is thrown away and every component AFTER the
  failing one is never attempted. [NA168] (2026-09-02)
  ESTABLISHED

- **`install_all_managed()` - the only code that installs `calibration.xml`'s
  RUMI formats - has zero callers.** Defined at `flightlog_format.py:203`;
  a repo-wide grep finds the definition and nothing else. So the format the
  registration export depends on is installed only if someone ran it by
  hand. Any fix that ships `RegistrationExportParams.xml` must also call
  this before the export and gate on the calex GUID, the way
  `realityscan_interface.py:389` already gates flight logs. [NA165]
  (2026-09-02)
  ESTABLISHED

- **A merge that cannot resume will eventually cost you the whole run.**
  `merge_zones` wrote `merge_report.json` after every cluster but had no way
  to READ it back, so any interruption meant re-merging every input from
  scratch. Measured NA165/H2063 2026-09-03: a harness restart killed a 12 h
  run that had already converged three clusters (10 of 40 inputs, 7 final
  components) - all of it finished, self-contained work sitting on disk, and
  all of it would have been redone. The manual recovery was to read the
  report, diff its consumed inputs against the input list, and hand-build a
  `.complist` of the remaining 30.
  Now hardened in the tool: `--resume` (default TRUE) reuses CONVERGED
  clusters from a prior report in the same output dir. Three rules make it
  safe rather than merely fast:
  1. **Fingerprint the question, not just the inputs.** The report records
     ladder, merge_scope, pair_gate, loss_tolerance, min_size, assemble_only
     and the sorted input SET. A prior report that differs on any of them is
     refused with a message naming the difference. `loss_tolerance` is in
     there because it changes what counts as an acceptable fusion - an
     acceptance semantic on the deliverable, not a performance knob. Input
     ORDER is deliberately excluded, since it does not affect partitioning.
  2. **Only converged clusters.** A cluster that was mid-ladder when the run
     died describes unfinished work; it is re-merged from its inputs.
  3. **Verify the files still exist.** A carried record whose `.rsalign` has
     been moved or cleaned would otherwise pass silently into the assembly
     complist and fail there, hours later.
  Clusters are matched by their INPUT SET, never by index: `partition_clusters`
  numbers clusters in iteration order, so an index match would happily pair
  one cluster's record with another cluster's work the moment the input list
  changed. Covered by `testing/test_merge_resume.py` (10 cases).
  GENERAL FORM: any stage that both costs hours and already writes a
  structured progress record is one function away from being resumable, and
  the gap is usually that nothing ever reads the record back. [NA165]
  (2026-09-03)
  ESTABLISHED

- **`-clearCache` does NOT clear RealityScan's numbered cache slots, and they
  grow without bound.** Measured NA168/H2080 2026-09-02, cache root 949.0 GB:

      slot "1"             534.8 GB   31,437 files  stale 3.4 h
      slot "2"             168.4 GB   10,319 files  stale 38.1 h
      15,155 transients    246.1 GB                 active

  The flush at the 07:39 batch boundary went 833.9 -> 705.4 GB, and
  705.4 GB is the two slots (703.2 GB) plus noise. So `-clearCache` removes
  only the transient entries; the numbered slots are never touched. This is
  the whole explanation for the "flush is not flushing" symptom: across
  eleven flushes the post-flush floor rose 153 -> 224 -> 261 -> 320 -> 358
  -> 446 -> 523 -> 705 GB, and that floor is exactly the accumulating slots,
  not a failing flush. Every individual flush succeeded and reclaimed
  95-285 GB of genuinely transient data.
  TWO OPERATIONAL CONSEQUENCES:
  1. A cache ceiling below the stranded total is unsatisfiable. Once the
     slots exceed `CACHE_MAX_GB`, `cache_gb() > CACHE_MAX_GB` is
     permanently true, so a driver flushes at every boundary forever and
     never gets under its own ceiling - it looks like a broken flush and is
     actually a broken ASSUMPTION.
  2. Budget disk for slot growth as a monotonic cost per campaign, not as a
     steady state. On a 64-component job the slots reached 703 GB.
  A correct reclaim must remove the stale numbered slots directly on disk;
  no CLI verb was found that does it. Do that only with no RealityScan
  instance running - the slots are regenerable cache, but deleting them
  under a live instance was not tested here and was deliberately avoided
  while a 36 h campaign was in flight. [NA168] (2026-09-02)
  ESTABLISHED

- **Order a resource guard AFTER the reclaim it would trigger, not before.**
  The NA168 driver checked free space and aborted the run at the top of each
  batch, then flushed the RealityScan cache a few lines later:

        if free_gb(PRODUCTS) < MIN_FREE_GB:   # abort, return 2
            ...
        if cache_gb() > CACHE_MAX_GB:         # never reached on that path
            flush_cache()

  Measured 2026-09-02 00:44 on NA168/H2080: free space 295 GB and falling at
  66 GB/h, with **780 GB of flushable cache in hand** - i.e. the run could
  have aborted for want of disk while holding more than twice the needed
  space in a cache the very next statement would have released. Observed
  flushes reclaimed 111-225 GB each (516.6 -> 404.9, 671.0 -> 446.4).
  The guard is not wrong, it is just sequenced ahead of its own remedy.
  Check free space, attempt every reclaim available, and only THEN abort on a
  re-measured figure. Note also that the `batch done ... free X` log line is
  emitted BEFORE the flush, so every boundary figure understates true free
  space - do not read it as the post-batch state. [NA168] (2026-09-02)
  ESTABLISHED

- **QUALIFIES the "transient, retryable" reading above: below ~20 estimated
  cameras it is transient; at or above ~20 nothing has ever succeeded.**
  Full census of NA168/H2080 at 56/64 exported, banding every component by
  the `est_cameras` proxy from targets.json (the ladder runs SMALLEST FIRST,
  so the large band is reached last and was invisible for most of the run):

      band     done  failed  fail%
      0-5        17       1     6%
      5-10       26       2     7%
      10-20      13       0     0%
      20+         0       2   100%

  59 components below 20 -> 3 failures (5%), every one of which is genuinely
  transient (c44 failed then modelled cleanly on retry). Two components at
  20+ -> two failures, zero successes. The two used DIFFERENT modes - c21
  mode B (0x80004005, instant, step [5/8]), c30 mode A (0x82000019, 2896 s,
  step [1/8]) - so it is not one flaky operation; two independent operations
  fail in the same size band, which reads as a scale limit rather than a
  transient. Note also that mode A's elapsed range widened to 215-2896 s
  once a large component entered it, so "uncorrelated with duration" was an
  artefact of only small components having been sampled.
  RESOLVED SAME DAY, and the "hard wall" reading was WRONG. The two
  outstanding components landed on opposite sides:

      c07  est 42.4  SUCCEEDED after 3.6 h   <- refutes the wall outright
      c04  est 68.2  failed after 70 min

  Final tally for the 20+ band: 1 success in 4 (25%), against ~95% success
  across n=59 below 20. So large components DO fail markedly more often,
  but they are not impossible, and the effect is NOT monotonic in size -
  c07 at 42.4 succeeded while c21 at 22.4 failed. Treat size as a strong
  risk factor, never as a verdict: budget large components generously,
  expect roughly one in four to survive, and retry them.
  The methodological point is the reusable one. At n=2 this looked like a
  100% wall; the next datapoint halved it. A band that is reached LAST by a
  smallest-first ladder will always be under-sampled at the moment it first
  looks alarming, so read early rates in such a band as provisional by
  construction - the ordering, not the data, is what makes them extreme.
  [NA168] (2026-09-02)
  ESTABLISHED

- **A SECOND, distinct model-failure mode: instant 0x80004005 at the
  hole-closing step.** `NA168_H2080_c21`, 2026-09-02 06:31, proxy size
  ~22.4 (large): **op 25, code 2147500037 (0x80004005), in 0 SECONDS**,
  after the run had already passed [1/8] through [5/8]. Do not confuse it
  with the recurring `-calculateHighModel` failure - every attribute
  differs:

      mode A  op 20562  0x82000019  215-1023 s  step [1/8]  c44 c03 c28 c24
      mode B  op 25     0x80004005  0 s         step [5/8]  c21

  Mode A burns real compute before failing; mode B fails instantly, so the
  40 min c21 "took" was entirely the successful [1/8]-[5/8] work ahead of
  it. A driver that times components will misread mode B as a slow failure
  when it is an instant one at the end of a slow success. Both are recorded
  as retryable. 0x80004005 is E_FAIL/unspecified and has appeared once
  before in this campaign at op 6 (c47, export path), so the code alone
  does not identify the operation - always pair code WITH op id.
  [NA168] (2026-09-02)
  ESTABLISHED

- **A `-calculateHighModel` failure is NOT a verdict on the component — retry
  before recording it.** `NA168_H2080_c44` failed at step [1/8] after a clean,
  uninterrupted 6.0 min run, then **modelled successfully in 29.8 min** on
  retry with identical settings, scene and recipe. Two further components the
  size proxy had condemned (`c06`, `c00`) also modelled.
  A second instance, `NA168_H2080_c03`, then failed the same step at 4.4 min
  and gave the code: **2181038105 = `0x82000019`**, from operation 20562 at
  76% progress after 215 s. That code is NOT otherwise recorded in this repo;
  its documented sibling `2181038335` = `0x820000FF` is the warning-class
  result the workflows already whitelist, and `0x82000019` is a different
  member of the same RealityScan-internal family. **Not resource pressure** -
  the run's own resource trace at failure shows 82.9 GB RAM available of
  127 GB, commit 49.8 of 156 GB, and 910.6 GB free disk. So `-calculateHighModel`
  can fail mid-computation with ample headroom, and the failure is transient.
  REPRODUCED 2026-09-01 03:38 on `NA168_H2080_c28`: identical code
  **2181038105 (0x82000019)** from the same operation id 20562, this time
  450 s in, with resources again comfortable (CPU 79%, commit 51.7 GB,
  81.1 GB RAM available, 824 GB free disk). REPRODUCED AGAIN 2026-09-01 13:21
  on `NA168_H2080_c24`, same op 20562, same code, 1023 s in.
  A full census of the 36 h driver log puts the two codes in proportion and
  shows they mean OPPOSITE things - which is the trap for anyone grepping the
  log for "error":

    op 20562  0x82000019   4 distinct events   c44, c03, c28, c24   GENUINE
    op 21856  0x80070057  90 occurrences      ~40 components       BENIGN
    op 6      0x80004005   1 occurrence       c47 (export)

  Every one of the 90 `0x80070057` hits is the known benign select-miss (see
  the op-21856 entry above): 0 s each, and they fire on components that go on
  to model AND export cleanly - c45, c26, c01, c25, c02, c18, c58, c27, c17
  all carry 4-5 of them apiece and all delivered. So the ratio of benign to
  genuine error lines in this log is better than 20:1, and code identity, not
  the presence of the word "error", is the only sound failure signal.
  Four occurrences of 0x82000019 across two nights - c44 (succeeded on
  retry), c03, c28, c24 - make it a RECURRING mode of this pipeline, not an
  anomaly. Elapsed times at failure were 314, 215, 450 and 1023 s, i.e.
  spanning 5x with no clustering, and load was comfortable in every case, so
  it correlates with neither duration nor pressure.
  Drivers should retry such failures at least once rather than treating them
  as unmodellable. [NA168] (2026-08-31, extended 2026-09-01)
  ESTABLISHED

- **`assert_bat_safe` refuses RealityScan's own duplicate-component names.**
  RealityScan auto-names duplicates `Component N (K)`, and `(`/`)` are in
  `CMD_METACHARACTERS`, so `run_models.py` / `export_deliverables.py` refuse
  such a component outright. On H2080, 26 of 64 in-scope components carried a
  `(K)` suffix. A GUI-built project therefore cannot be driven by this pipeline
  until its components are renamed. Renaming by rewriting the
  `<component name="...">` attributes in the `.rsproj` XML **is honoured by
  RealityScan** (verified: `-selectComponent NA168_H2080_c37` succeeded after
  an offline rename, 64/64 renamed, 196 components preserved). [NA168]
  (2026-08-31) ESTABLISHED

- **`schtasks` alone does not make a run shell-proof — `/IT` leaves a console
  attached.** A task created with `/IT` runs in the operator's interactive
  session WITH a console; closing an unrelated terminal window delivered a
  console-close event to the process group and killed the Python driver
  mid-batch (`scheduler.log` ends in a literal `^C`). The `GenerateModel.bat`
  chain and its RealityScan instance SURVIVED - item 8 in reverse - and the
  ORPHANED CHAIN RAN THE COMPONENT TO COMPLETION UNSUPERVISED: all 8 steps,
  "Verifying the deliverable still exists", "Saving project", then a clean
  `-quit`, 37 min after the driver died (verified in the workflow log and by
  all three models present in the saved `.rsproj`). On this class of kill the
  correct recovery is therefore to WAIT for the orphan and record its result,
  not to kill it and re-model - but nothing external records that the run was
  interrupted, which is the real hazard. Launch the driver through a `wscript` shim
  (`WScript.Shell.Run "cmd /c <launcher>", 0, False`) so it gets a hidden
  console owned by no terminal, the same reason `ErrorWriterLaunch.vbs` uses
  wscript. [NA168] (2026-08-31) ESTABLISHED

- **Benign, do not chase: the cache-relocation popup is auto-answered "No"
  under `-silent`.** `Title: Resource Cache path is changing / Message: Would
  you like to move cache files to? <RS_CACHE_DIR> / Action: &No` appears in
  `RealityScan.log` on every boot that sets `appCacheCustomLocation`. It only
  declines to MIGRATE pre-existing cache files; the new cache still goes to
  `RS_CACHE_DIR`. Investigated because it is the same class as the recorded
  "export auto-answers its dialog and exports nothing" hazard — it is not that.
  Suppressible with `-set "PUS-6-323328742=1"` if migration is ever wanted.
  [NA168] (2026-08-31) ESTABLISHED

## NA165 H2063 extraction start (2026-08-31)

- **A killed `robocopy /MT` leaves FULL-SIZE, zero-tailed files — size equality
  is NOT a completeness check.** Aborting a 559 GB `robocopy /E /MT:8` mid-run
  left 8 destination `.mov` files whose sizes were byte-for-byte equal to the
  source (robocopy pre-allocates the destination), while everything past the
  written point was zeros. Proof: md5 of a 4 MB window at 60% of the file and
  another 16 MB from the end were IDENTICAL TO EACH OTHER in the local copy
  and different from the source at both offsets — the signature of a zero
  fill, not of a short write. All 4 files that were retained tested corrupt.
  Any resume logic that trusts `os.path.getsize()` (or `os.path.exists()`)
  will silently reuse these. Verify a late-offset hash against the source, or
  delete and re-copy. [NA168] (2026-08-31) ESTABLISHED

- **The Extract Images module reports `Success: True` after decoding 43 of
  26,974 frames.** Same incident: the corrupt ProRes decoded for 43 s and then
  emitted `[prores @ ...] invalid frame header` continuously, yet the module's
  own summary read `Success: True`, `Total Input Frame Count: 26974`,
  `Total Extracted Frame Count: 43`, and `main.py` exited 0. Exit code and the
  module's Success flag are therefore NOT evidence that a video was extracted
  — the extracted count must be compared against duration x rate. This is
  exactly the check `tools/extract_pipeline.py` already performs ("43 frames
  but expected ~900 from 900s - truncated read?"), and it is the only reason
  the corruption was caught; it also correctly KEPT the local copy rather than
  deleting it. Do not extract without that comparison. [NA168] (2026-08-31)
  ESTABLISHED

- **Latent hazard in `tools/extract_pipeline.py`: staging reuse is keyed on
  existence alone.** `if not os.path.exists(dst)` skips the copy, so a video
  whose staged copy is short or zero-tailed is never re-copied; its extraction
  then fails verification on every subsequent run, and because the failure
  path deliberately KEEPS the local copy, the file can never recover without
  manual intervention. A size-and-late-offset check before the skip would close
  it. [NA168] (2026-08-31) ESTABLISHED

- **A HIDDEN console is still a TTY, and the Extract Images module hangs
  forever on one.** Running the extraction under
  `wscript ... WScript.Shell.Run "cmd /c ...", 0, False` (the shim that makes a
  long run survive a terminal close) produced a `main.py` that consumed
  **0.00 CPU seconds over 15 s** with no ffmpeg child and no output, on a video
  that was demonstrably good. The same command with stdin from a pipe or from
  `/dev/null` extracted normally (259 CPU-seconds, 565 frames and climbing).
  Window style 0 hides the console but does not remove it, so `isatty()` stays
  TRUE and an interactive read blocks on input that can never arrive -
  `RS_NO_INTERACTIVE=1` did not prevent it. FIX: redirect stdin explicitly in
  the launcher (`python driver.py < NUL >> log 2>&1`); verified working.
  Applies to ANY scheduled/detached invocation of this pipeline, not just
  extraction - the hidden-console launcher is otherwise the correct pattern.
  [NA168] (2026-08-31) ESTABLISHED

- **`tools/extract_pipeline.py` never implemented the per-video output dir its
  own docstring documents — so it extracts exactly ONE video and then fails
  every remaining one, keeping each staged copy.** `extract_one`'s docstring
  reads *"Extract into a PER-VIDEO output dir ... Reusing one output dir
  therefore works for the FIRST video and fails for every one after it - which
  is exactly what happened on 2026-08-15 ... 25 of those filled the disk. Each
  video gets its own directory; frames are collected afterwards."* The code
  under it passes the SHARED `out_dir` straight to `-o`, is called as
  `extract_one(local, args.out, ...)`, and `grep` finds no move/collect step
  anywhere in the file. The documented fix was lost; the regression it
  describes is live. Reproduced on NA165/H2063 2026-08-31 08:56: video 0005 ok
  (701 frames, 199 pruned outside the on-bottom window), then 0006 and 0007
  back-to-back `ERROR: Extracted images folder already exists and this run is
  non-interactive - refusing to overwrite it` / `exit 1`, each keeping its
  ~17 GB copy, `progress 3/26 videos, 0 frames total`. FIX: extract into
  `<out>/_extract_<stem>`, then move `frames_dir(per_video)` into
  `frames_dir(out)` before `verify()` runs — verify and prune both read
  `frames_dir(out_root)` and need no change. [NA168] (2026-08-31) ESTABLISHED

- **geoall silently falls back to an ARBITRARY nav CSV when the merged
  `final_datatable.csv` is absent — and the alphabetically-first candidate is
  the SURFACE VESSEL's USBL.** `find_rov_datafiles` prefers
  `*final_datatable.csv` and otherwise takes `paths[0]`. On NA165/H2063, whose
  `RUMI_processed` dir had only ROVDataConcat STAGE 1 output, that fallback
  chose `NA165_H2063_USBL_Atalanta.csv` - Atalanta, not Hercules - and printed
  only a `Note:` while ignoring the DVL, octans and sealog files. A dive whose
  Kalman stage has not been run will therefore georeference against the wrong
  platform, with no orientation columns at all, and the only signal is an
  easily-missed Note line. It should refuse instead: no `final_datatable`
  means no authoritative nav. Discovered because the run also hit an unrelated
  path error first; had the paths been right it would have proceeded.
  [NA168] (2026-08-31) ESTABLISHED

- **ROVDataConcat is TWO stages and a dive can look "pre-processed" while
  missing the one geoall needs.** Stage 1 (`main.py`, expedition-wide) emits
  `*_pitch_roll_heading_octans.csv`, `*_dvl_lat_long.csv`, `*_USBL_Hercules.csv`,
  `*_USBL_Atalanta.csv`, `*_sealog_sensors_merged.csv`. Stage 2
  (`main_kalman.py --base <root> --expedition <EXP> --dive <DIVE>`, per dive)
  is what produces `*_filtered_datatable.csv`, `*_kalman_filtered_data.csv` and
  the `*_final_datatable.csv` that geoall treats as authoritative. NA165/H2060
  has all of stage 2; NA165/H2063 had none of it, while still looking like a
  populated `RUMI_processed/<DIVE>` folder. Check for `*final_datatable.csv`
  before georeferencing, not for a non-empty directory. [NA168] (2026-08-31)
  ESTABLISHED

- **The extractor's frame layout does not match what geoall expects.**
  `extract_pipeline.py --out X` writes frames to `X/raw_images`
  (`frames_dir()`), but geoall's `--image-base-dir` wants the frames directly
  inside an `edt` directory - the H2060 precedent is
  `raw/zeuss/edt/*.jpg`. Passing `--out .../raw/zeuss/edt` therefore yields
  `raw/zeuss/edt/raw_images/*.jpg` and geoall reports
  "Reading 0 images from 1 edt directories" and exits. Either pass
  `--out .../raw/zeuss` and rename `raw_images` to `edt`, or move the frames
  up one level after extraction. [NA168] (2026-08-31) ESTABLISHED

- **geoall.py and modules/georeference/ have diverged on the ONE column that
  carries focal length — and CONTRIBUTING.md points you at the wrong one.**
  `modules/georeference/georeference_images.py` writes a **14-column** flight
  log ending in `FocalLength`, which its own `_get_camera_focal_length`
  documents as "THE ONLY ROUTE this value has to RealityScan": sidecars are
  forbidden, and per `modules/prior_groups.py` neither
  `-setPriorCalibrationGroup` nor `-setPriorLensGroup` carries a focal length
  ("the two CLI commands set GROUPING only"). `geoall.py` still writes **13
  columns** and drops it silently. Verified: geoall's NA165/H2063 output, and
  the existing NA165/H2060 and NA168/H2080 logs, are all 13-column with no
  FocalLength. CONTRIBUTING.md rule 6 calls geoall canonical and says to port
  improvements FROM it INTO the module - here the improvement went the other
  way and was never back-ported, so following the documented guidance loses
  the focal prior. Use the module (`RS_MODULES='Georeference Images'`,
  `--g_type Zeuss`, `--g_flight_log <final_datatable.csv>`) when a numeric
  focal prior matters. Confirmed working: 22,770 rows, 14 columns,
  `FocalLength 28.000000` throughout. [NA168] (2026-08-31) ESTABLISHED

- **`RS_NO_INTERACTIVE` must be set BEFORE the repo is imported, not before
  the call.** Setting it inside a wrapper's `main()` and then importing
  `main.py` is too late - parameters are built at import time and the run
  stops on `Whether to continue automatically after each module [False]:`.
  Set it at module scope ahead of every repo import. Same family as the
  hidden-console TTY hang: both are "the non-interactive gate did not take".
  [NA168] (2026-08-31) ESTABLISHED

- **A CLI value that EQUALS the declared default is treated as "not supplied"
  and loses to rs_settings.json.** `batch_directory._explicit_cli_value` tests
  explicitness as `value != param.get_default_value()`, so
  `--b_max_zone 4000` (declared default 4000) returns None, is deemed
  unanswered, and `_stored_default` falls through to the `batch` section -
  which on this machine holds **max_zone_size 8000**. Measured NA165/H2063
  2026-08-31: batching was invoked with `--b_max_zone 4000` and
  `batch_inputs.json` recorded `"batch_max_zone_size": "8000"`, producing a
  zone of **7,842 images (6,535 base + 1,307 overlap)** against an operator
  cap of 6,000. The guard's own docstring says an explicit flag "must WIN
  over rs_settings.json" - and it does, EXCEPT when the operator's chosen
  value coincides with the default, which is exactly when they are most
  likely to type it. Worse, both keys feed `_input_fingerprint`, so the wrong
  zoning is recorded as legitimate provenance (the same failure mode the
  2026-08-07 audit closed for the stored-value-beats-CLI case). Workaround:
  pass a value that differs from the default. Real fix: track suppliedness
  from argparse rather than inferring it by comparison. [NA168] (2026-08-31)
  ESTABLISHED

- **`-load` of a large scene can fail with 2147500037 (`0x80004005`, E_FAIL)
  and it is transient, not a corrupt project.** NA168/H2080 2026-08-31 12:37:
  the export session for `c54` reached only "Loading project" in its workflow
  log and aborted after 12 s with `process 6 finished with result code
  2147500037`. Operation id 6 is the load. The scene was 69 GB with ~12 live
  models; resources were NOT tight (97.7 GB RAM free, commit 77 of 171 GB), and
  a second RealityScan instance was aligning another campaign concurrently.
  The next component's export loaded the SAME project seconds later without
  incident, so the project is intact. This code is not otherwise recorded in
  the repo; its documented neighbours are the RealityScan-internal `0x82...`
  family and `0x80070057`. Treat a load failure as retryable - keep the
  component's models and re-export on a later pass rather than re-modelling.
  [NA168] (2026-08-31) ESTABLISHED

- **AlignZone's "save BEFORE the destructive identity loop" earned its keep:
  the align survived while the identity capture failed.** (SUPERSEDED in
  part: first attributed to memory pressure - WRONG. zone_2 reproduced it
  with commit 70.2 GB and 79.9 GB RAM free. Real cause is the missing
  RegistrationExportParams.xml - see the entry below.) NA165/H2063 zone_1 (4,060 images) ran 6 h 17 m and completed
  scene build, prior groups, 35 alignment settings, flight-log import and the
  alignment itself, logged "Saving project BEFORE the destructive identity
  loop", then failed at
  `-exportRegistration ".../zone_1/identity/zone_1_c0.csv"` with **2147500037
  (0x80004005)**. `AlignZone.bat` exited 1 and the module logged the zone as
  failed - but **three components totalling 2.8 GB were already on disk** in
  `aligned_components/zone_1/latest_components/`, so no alignment work was
  lost. A zone reported as FAILED by the workflow is therefore not necessarily
  a zone without usable components; check `latest_components/` before
  re-running a 6-hour align.
  Resource peaks for that zone: **CPU 100%, commit 139.4 GB of 156 (89%),
  minimum available RAM 37.6 GB** - and Windows GREW the commit limit to
  185 GB during the run. A second campaign (NA168/H2080 modelling) was running
  concurrently. Immediately afterwards, with the much smaller zone_2 (1,983
  images) in flight, commit was 51.4 GB (28%). THE SIZE RULE I FIRST DREW
  FROM THIS IS REFUTED by zone_5, which is LARGER than zone_1 (4,124 vs 4,060
  images) yet peaked at 96.2 GB and finished in ~50 min:

  | zone | images | commit peak | min RAM | duration |
  |---|---:|---:|---:|---:|
  | 1 | 4,060 | **139.4 GB** | 37.6 | **6 h 17 m** |
  | 2 | 1,983 | 70.2 GB | 79.9 | ~15 m |
  | 3 | 2,718 | 66.1 GB | 71.4 | ~23 m |
  | 4 | 2,059 | 69.2 GB | 68.5 | ~26 m |
  | 5 | 4,124 | 96.2 GB | 54.0 | ~50 m |

  zone_1 is an OUTLIER in BOTH time and memory and zone SIZE explains neither.
  It was the campaign's first zone (cold cache) and ran against the concurrent
  H2080 campaign's heaviest phase. Do NOT budget alignment by image count on
  this evidence. What IS reliable: the identity/registration tail fails on
  every zone regardless, while the align and -exportLatestComponents succeed
  throughout.
  [NA168] (2026-08-31) ESTABLISHED

- **AlignZone's non-destructive identity capture CANNOT WORK as shipped:
  `RegistrationExportParams.xml` does not exist, and the documented fallback
  does not hold on a freshly booted instance.** `AlignZone.bat` sets
  `RegistrationParams=%Metadata%\RegistrationExportParams.xml`, blanks it when
  the file is absent, and relies on the comment *"-exportRegistration falls
  back to the instance's current settings when no params xml is given"*. That
  file is NOT shipped (its own comment says so - RealityScan must write it from
  the "Export Registration" dialog) and does not exist anywhere on this
  machine. A fresh headless instance has no "current settings" to fall back
  to, so `-exportRegistration` fails immediately with **2147500037
  (0x80004005)** and `AlignZone.bat` exits 1.
  Measured NA165/H2063 2026-08-31 on BOTH zones run so far - zone_1 (4,060
  images, commit peak 139.4 GB) and zone_2 (1,983 images, commit peak 70.2 GB,
  min RAM 79.9 GB). Identical failure at identical step, three hours apart, at
  opposite ends of the memory envelope: **it is not memory pressure**, it is
  the missing params file. My first diagnosis blamed memory on the zone_1
  evidence alone; zone_2 refuted it.
  IMPACT - CORRECTED. I first called this bounded ('only provenance'). It is
  worse than that: it BLOCKS THE MERGE. `merge_zones` refuses components
  without a manifest ('Components WITHOUT a manifest are refused: the
  feature-aware loop needs membership'), and the manifests are built from
  the identity CSVs this step produces - the chain is
  `-exportRegistration -> identity CSV -> member stems -> <rsalign>.manifest.json -> merge_zones`. No CSVs means no manifests means
  no merge. Membership cannot be recovered from the .rsalign either: it is
  binary TBSM and contains no image filenames at all (0 occurrences of
  '.jpg' in a 151 MB component).
  RECOVERY IS CHEAP THOUGH, because AlignZone saves before the destructive
  loop: every zone keeps `zone_N.rsproj` AND an `RC_projects` dated copy, so
  once a params file exists the identity capture can be re-run per zone in
  minutes - load, select component, export - with NO re-alignment. An
  8-hour campaign is not at risk.
  `-exportLatestComponents` runs BEFORE the identity loop
  and succeeds, so every zone still yields its components - zone_1 three
  (2.7 GB), zone_2 seven (1.7 GB) - which is what a merge `.complist` consumes.
  What is lost is per-component MEMBERSHIP: `<zone>/identity/` is empty on
  every zone, so census and provenance cannot be computed. The zone is also
  reported FAILED, which understates what actually happened.
  FIX: export a registration preset once from the RealityScan GUI's "Export
  Registration" dialog, drop it at
  `RS_CLI/Metadata/RegistrationExportParams.xml` (or point
  RS_REGISTRATION_PARAMS at it), and every later run gets identity data. Until
  then the identity capture is dead code on any machine that has never saved
  those settings. [NA168] (2026-08-31) ESTABLISHED

- **No component manifest is EVER produced on this branch - two independent
  breaks, and fixing either alone is not enough.** Root-caused NA165/H2063
  2026-08-31 after `merge_zones` was found to be blocked:

  **Break 1 - the CSV is never written.** `AlignZone.bat`'s `:identityOne`
  calls `-exportRegistration "<identity>\<zone>_c<K>.csv"` with NO params
  file, because `RS_CLI/Metadata/RegistrationExportParams.xml` is not shipped
  and nothing generates or prompts for it. The .bat's own comment relies on
  "-exportRegistration falls back to the instance's current settings", and
  RealityScan's Help agrees - but a FRESHLY BOOTED HEADLESS instance has no
  such settings, so the call fails with **2147500037 (0x80004005)** and the
  zone exits 1. Confirmed on every zone run, at both ends of the memory
  envelope. The settings can only be produced from the GUI's Export
  Registration dialog (Help: "You can export the settings file from the
  application in the Export Registration dialog"); `-exportGlobalSettings`
  does not help - it writes a BINARY `.rcconfig` (TBES magic), not readable
  keys.

  **Break 2 - nothing would read the CSV even if it existed.** The .bat was
  migrated to the non-destructive registration-CSV method; the Python side was
  not. `RealityScanAlignment.capture_component_identities()` still reads the
  RETIRED harvest layout - `identity_r<K>/*.xmp`, membership by successive
  difference - not `identity/*.csv`. It therefore finds nothing and logs "No
  usable identity harvests". (Its own comment says `identity_c<K>` while the
  code reads `identity_r{index}` - the two halves disagree in the source.)
  A grep confirms NOTHING in the repo parses `identity/*.csv`.

  CONSEQUENCE: `<rsalign>.manifest.json` is never written, and `merge_zones`
  refuses components without one, so the merge stage cannot run at all.
  Membership is not recoverable from the `.rsalign`: it is binary TBSM with
  ZERO occurrences of '.jpg' in a 151 MB component.

  FIX (both halves needed): (a) export the registration preset once from the
  GUI to `RS_CLI/Metadata/RegistrationExportParams.xml`; (b) parse the CSVs
  into schema-v1 manifests - the format is pinned in the repo's own
  `calibration.xml` as `#cameras N` / `#name,x,y,z,...` with the image name in
  field 0, so a parser is ~20 lines against `component_manifest.build_manifest`.
  Recovery for already-aligned zones is cheap because AlignZone saves BEFORE
  the destructive loop: reload `zone_N.rsproj`, select each component, export
  registration, build manifests - minutes per zone, no re-alignment.
  [NA168] (2026-08-31) ESTABLISHED

- **A zone can align to NOTHING and the workflow still reports success.**
  NA165/H2063 zone_9: 4,244 images, `AlignZone.bat` ran clean end to end - no
  ERROR lines, "Saving project BEFORE the destructive identity loop", then
  "Identity capture finished after 0 component(s)" and a normal shutdown. The
  saved `zone_9.rsproj` holds **4,244 inputs and ZERO components**.
  NOT a threshold artifact: `-setMinComponentSize` gates the EXPORT, not the
  project, which the other zones prove - zone_5 kept 11 components in its
  project and exported 9, zone_3 kept 5 and exported 3, zone_7 kept 8 and
  exported 7. Zone_9 kept none, so the aligner produced none.
  NOT explained by size or position either: zone_9 spans 23:27:57-00:39:40
  with a 36 x 72 m UTM extent, comparable to zone_8 (53 x 77 m, 2,385 images,
  4 components) and tighter than zone_5 (56 x 231 m, 4,124 images, 9
  components). It is mid-dive, not the ascent.
  So a clean exit and "0 component(s)" is the ONLY signal that 19% of a dive
  registered nothing.
  MEASURED FOLLOW-UP: the imagery is NOT the cause. Ten consecutive frames
  sampled at random from zone_9 and from zone_8 (a control that aligned to
  4 components), two seeds each, at matched scale:
    * ORB keypoints saturate a 20,000 cap in BOTH zones;
    * consecutive-pair RANSAC inliers - what a solve actually consumes -
      are 9,078 and 5,376 for zone_9 against 8,021 and 6,567 for the
      control, i.e. zone_9 matches as well or better;
    * the ROV is moving, 0.062-0.077 m/frame with zero stalled steps,
      while the CONTROL was nearly stationary in one sample (0.09 m over
      10 frames, 5 near-zero steps) and still aligned - so slow motion is
      not fatal either.
  AlignmentParams.xml carries no minimum-component-size, so the aligner did
  not discard by size, and the 35 settings were identical across all zones.
  Abundant matchable features + real baseline + identical settings + zero
  components = a RUN-level failure, not a data one. Re-running the zone is
  the indicated remedy and the batched images and flight log are still in
  place, so it costs one zone's runtime.
  Any driver that counts zones completed rather than
  components produced will report a fully successful campaign with a fifth of
  the imagery silently contributing nothing. Check component counts per zone,
  not exit status. [NA168] (2026-08-31) ESTABLISHED
---

## [HARNESS] Agent-native execution lane (2026-08-31)

Branch `agent-native-execution`. Owner is moving the product from "run
manually" to "always executed by a Agent-guided workflow"; these are the
facts established while building the lane. Suite 559 -> 639.

- **`wildscan.session.build_commands` silently DROPS any answer key not in
  `chain_arg_names(chain)`.** Discovered by feeding a charter whose
  answers used the portal's question names (`batch_input_image_dir`,
  `batch_flight_log_path`) instead of the real `cli_long` names
  (`b_input`, `b_flight_log_path`): the plan built, validated against
  `main.py`'s parser, and reported success with the answers ABSENT from
  the argv. The filter is correct for the portal (it forwards a persisted
  superset by design, and forwarding all of it made 29 of 31 selections
  exit 2 - audit 2026-08-07) and is silent data loss for a signed
  charter. `wildscan.plan.unreached_answers` now names every answer that
  reached no command; `--validate` exits non-zero on it. ESTABLISHED.
- **`_KIND_BY_NAME` in `wildscan/session.py` is keyed by names that are
  not pipeline flags** (`geo_input_image_dir`, `batch_input_image_dir`,
  `rs_flight_log_path`, ...). None of them appear in
  `chain_arg_names(['batch','align'])`, whose real members are `b_*` and
  `r_*`. Noticed while tracking the dropped-answer finding above. Not
  fixed here - it drives question KINDS in the TUI, so the fix needs the
  portal's question path checked end to end. ESTABLISHED (defect open).
- **Frame/nav/settings disagreement across zones is invisible to a
  camera-count census.** A fixture with two aligned zones whose
  `align_inputs.json` differ only in the flight-log sha censuses as
  `align: done, 2 components / 6 cameras`. `modules.verify` now reports it
  as `blocked`; `testing/test_verify_oracle.py` asserts both halves (the
  census still says done, the oracle refuses). ESTABLISHED.
- **A stored answer silently answering a prompt is one env var away from
  being refusable.** `SettingsStore._default_for` gates only the PROMPT
  path (`prompt`/`ask`/`prompt_bool`); plain `get` is untouched, so
  `realityscan_env`'s machine constants and the portal's last-run fields
  still work. Verified both directions in
  `testing/test_run_charter.py`. ESTABLISHED.
- **The three guard hooks were liveness-tested before being trusted**
  (CONTRIBUTING.md sec.1.1): 5 blocked invocations, 6 allowed reads, 4 blocked
  charter writes, 2 allowed, plus CRLF idempotence and a mixed-endings
  repair. First run of the launch-guard test appeared to FAIL two block
  cases - the cause was bash `echo` mangling `\` inside the JSON payload,
  not the hook. Feed hook payloads through Python, never `echo`.
  ESTABLISHED.
- **`root.boundingVolume.box` / geoid / ion facts unchanged** - no Cesium
  work in this session.
## 2026-09-03 [NA165 H2060] The cache location PERSISTS across instances, and `-clearCache` works for texturing even though it did not for modelling

Two cache facts, found when the decimation fleet aborted on the disk floor
after four components with C: down from 98 GB to 28.5 GB.

**1. `appCacheCustomLocation` survives the instance that set it.** The probe
instance was booted by hand with no `RS_CACHE_DIR` and no `-set
appCacheLocation`, so its cache should have been the default
`%LOCALAPPDATA%\Temp\RealityScan`. It was not. That directory had not been
touched since 2026-08-31 09:37, while `_agent\rs_cache2` — the custom location
set by YESTERDAY's `startRealityScan.bat` — was being written seconds earlier
and had grown 29 GB -> 62 GB during the run.

So the cache setting is sticky the same way alignment settings are (rs-reference
03: "never align on instance defaults; settings persist across restarts"). An
instance that does not set a cache location inherits whatever the last one
chose, possibly a directory belonging to a finished job on a drive you were not
watching. **Measure free space, not a directory you assume is the cache.**

**2. `-clearCache` reclaimed 62 GB -> 5.5 MB**, C: 44 GB -> 106 GB, in ~18 s
with the instance idle.

This does NOT overturn the 2026-09-01 finding that `-clearCache` is unreliable
(148 GB -> 2.7 GB once, 148 -> 90.6 GB the next time, which is why the cold
directory reset exists). It SCOPES it: that observation came from the
**modelling** workload, where depth maps are live and the instance had work in
flight. For the **texture + simplify** workload, with the instance idle between
components, the flush is complete. `run_decimate.py` flushes between components
and logs before/after free space rather than trusting it — if a flush ever
fails to clear the floor, the next component aborts with that stated.

Budget for planning: this workload costs **~8 GB of cache per component**
(4 components took 98 GB -> 28.5 GB, of which ~10.5 GB was real project growth
from the new 4K textures). Sixteen components without flushing would need
~128 GB that does not exist.

## 2026-09-03 [NA165 H2060] `AdaptiveTexelSize` can fail on a particular mesh, silently, and an untextured model still exports

c5 of the H2060 decimation finished "OK 417,326 tris, 42 MB OBJ" and passed a
geometry census. It had **no texture at all** — `.mtl` with no `map_Kd`, zero
diffuse JPGs, and the model reporting `Textured False` with no unwrapping style
recorded.

The chain of silence:

| step | c5 | a healthy component (c15) |
|---|---|---|
| `-unwrap` adaptive | **3 s**, `0x83000003`, `rev` unchanged | 10 s, `lastError:0` |
| `-reprojectTexture` | **5 s**, `0x8200001F` | 59 s |
| `-exportSelectedModel` | succeeded, wrote geometry | succeeded |

The export does not care that the model is untextured, so the run reported
success. Reproduced three times; the scene revision never advanced, so the
unwrap genuinely did nothing.

It is the STYLE, not the parameters: `unwrapLargeTriangleRemovalThr` 10 and
1000 both failed, while `MaxTexturesCount` at 4 x 4096 unwrapped the same mesh
in **8 s** and the subsequent bake took 25 s and produced 4 x 4096 textures.
Why adaptive rejects this particular mesh is unknown [OPEN] — c5 is the only
one of twenty affected, after 18 simplify passes from 23,159,923 triangles.

FIX: `run_decimate.py` proves the unwrap took (`Unwrapping style` present in
the model report), falls back to `Unwrapping_MaxCount4_4k.xml` when it did not,
and **a component is only "ok" if the exported model reports `Textured` true
with at least one texture**. The resume check applies the same standard, so a
previously untextured export is redone rather than skipped as done.

Generalisation worth carrying: "verify by census" has to census the thing you
actually promised. Triangle count was the requirement everyone was watching, so
that is what got checked — and a deliverable shipped with no texture.

## 2026-09-03 [NA165 H2060] `-calculateTexture` reuses an existing unwrap; it does not re-unwrap to the params you pass

The decimation run textured each `_HighPoly_Textured` with
`Texturing_AdaptiveTexel_4k.xml` (AdaptiveTexelSize, max 4096) and spent 1.5-5
minutes per component doing it. Afterwards the high-poly still reports:

```
Unwrapping style   Maximal texture count
Textures' count    4
Texture resolution 8192 x 8192
```

i.e. the ORIGINAL 4 x 8K layout. What the pass actually did was add a SECOND
colour layer (`Color8_1`) beside `Color8_0`, on the old UV layout. Nothing
consumes `Color8_1`: `ReprojectionParams.xml` bakes from
`reprojectionTool_sourceColorLayer=Color8_0`.

So on an already-unwrapped model the unwrap keys in a texturing profile are
inert — `-calculateTexture` textures INTO the existing UVs. To actually change
the layout, call `-unwrap <params>` first, then `-calculateTexture`.

Consequence for the H2060 deliverables, stated plainly: the **exported**
textures are genuinely AdaptiveTexelSize at 4096 (verified: 20/20 components,
max dimension 4096, 4-45 pages each), because the decimated model IS explicitly
unwrapped before the bake. The high-poly bake SOURCE stayed at 4 x 8K, which is
better for bake quality than the 4K it was asked to become — but it is not what
the instruction said, and the ~80 minutes spent across twenty components
produced a layer nothing reads.

## 2026-10-02 [NA167 H2075] The NA167 alignments are georeferenced in the SOUTHERN hemisphere: every global export lands near the South Pole

Found while probing export frames. A coordinate type 1 ("Project output") OBJ of
`NA167_H2075_048_Smoothed_Textured`, project and output CRS pinned to
`epsg:32653`, wrote `v 383675.571668 -9372946.234708 -1245.089686`. The dive's
nav (`raw/nav/flight_log_53N.txt`) puts that seafloor at north ~627,054. The
difference is exactly 10,000,000 m - the UTM southern false northing.

Proof, from a coordinate type 3 (Earth-centred) export of component 108 in the
same session (`_run/probe_type3_2026-10-02`): the ECEF centroid
(-359455.8, 523460.7, -6324120.1) is **84.304 S, 124.477 E**, height -1045 m.
The nav says 5.672 N, 133.951 E. The same ECEF point re-projected into
EPSG:32753 (UTM 53 SOUTH) is E 384045.81 / N 627301.21 - the nav's own numbers.
So the flight-log coordinates (53N values) were IMPORTED UNDER A `+south` zone 53
coordinate system, and RealityScan placed the whole survey in Antarctica.
Converting 53S to 53N keeps the easting and subtracts 10,000,000 from the
northing, which is exactly what every type 1/2 export shows.

How it happened is not recorded anywhere in the working folder [OPEN]. The
current `write_flight_log_params` maps bands correctly (`N` is a northern MGRS
band), and `flight_log_53N.txt` carries no `_UTM` tag, so `crs_for_flight_log`
returns None for it - the alignment was evidently run through a path that set
the CRS by hand or from the stale `+zone=57 +south` template with only the zone
number replaced.

Consequences:
- Relative geometry is sound (the projection is conformal over a 1 km site and
  the scale factor depends only on distance from the central meridian, the same
  -116 km in both readings). Absolute placement is wrong by 90 degrees of
  latitude. Every NA167 Cesium/Nira deliverable needs a decision BEFORE
  re-export: (A) export with project/output CRS pinned to `epsg:32753` and
  relabel the result `epsg:32653` (numerically exact for E/N; heights
  unchanged), or (B) re-import the flight log into the alignments as 53N and
  re-georeference. Owner decision.
- Orientation priors were imported with `ifUseOriAcc=true` and 5-degree yaw
  accuracy. Grid convergence at 84.3 S, 10.5 degrees from the central meridian,
  is about 10 degrees; at the real site it is about 0.1 degrees. If RealityScan
  reads yaw against true north, the yaw priors disagreed with the position
  priors by ~10 degrees during alignment [OPEN - affects alignment quality, not
  placement].
- The new guards catch it: `cesium_placement` and `export_oracle` refuse every
  NA167 type 1/2 export because its coordinates (or its type 2 offset) fall
  outside the area of use of EPSG:32653.

## 2026-10-02 [NA167 H2075] Export-frame probe: what each coordinate type, rotation, number format and layer switch WRITES

`testing/probe_export_frames.py` through `ProbeExportFrames.bat`, one session on
the NA167 smoothed project (components 048 and 108), 40 exports, nothing saved,
project files unchanged (15,071 before and after). Evidence and the full table:
`<NA167>/_run/probe_export_frames_2026-10-02/probe_report.md`.

- **Type 0** (Grid plane): local scene frame, identity `transformToModel`
  attribute. **Type 1** (Project output): full CRS coordinates in the file,
  identity attribute. **Type 2** (Shifted project output): vertices centred, the
  offset stored as a `<transformToModel>` ELEMENT `1 0 0 E 0 1 0 N 0 0 1 Z 0 0 0 1`
  (row-major, translation in the last column). Same for OBJ, FBX, PLY and LAS.
- **Type 2 offset scope**: per COMPONENT. Smoothed_Textured and HighPoly_Raw of
  048 share it to the micrometre, as do the mesh, the PLY and the LAS; component
  108's differs. 108's vertices are not centred on zero, so the offset is a
  component-level centre, not the model's own box.
- **Rotation with type 2 breaks the shift**: -90/-90 permutes the matrix and
  writes vertices of ~9.7 M magnitude. A shifted deliverable must carry zero
  rotation (Nira and Unreal both need that anyway).
- **By parts**: one `.rsInfo` per part (`<stem>_NNNNNNN.<ext>.rsInfo`), each
  with the same offset; each part's OBJ header declares exactly its own counts.
- **Number format**: 2 and 3 write 6 decimals; 5 writes full double precision;
  6 writes exponent notation. The echo `numberAsciiFormatting` reports it.
- **Layer codes** in the echo: `type 1` colour (diffuse), `type 2` normal map,
  `type 5` unwrap page. `MvsMeshExportTileType=2` writes UDIM names
  (`*_diffuse.1001.jpg`); 0 writes `*_u1_v1_*`.
- **PLY stores float32**: a type 1 PLY at UTM magnitude has ~0.06 m (easting)
  to ~1 m (a -9.37 M northing) resolution. Point clouds go out as type 2 PLY or
  as LAS (integer records with scale and offset), never as type 1 PLY.
- **FBX**: Y-up, `UnitScaleFactor` 100 (one unit = 1 m), and the model carries
  `PreRotation -90 0 0`; the type 2 offset is NOT inside the FBX, only in its
  `.rsInfo`, so an Unreal placement has to read the sidecar.
- **Registry**: boot and quit change `appConfig` (in settings the snapshot does
  not decode); `-load` changes nothing, and the project's `appConfig0.dat` is
  never copied into the registry.

## 2026-10-02 [NA167 H2075] Unreal 5.7.4 imports a coordinate type 2 RealityScan FBX as Nanite - with "Convert Scene Unit" ON

Plan step 8, on two probe exports (`_run/probe_export_frames_2026-10-02/cases`):
the whole textured `a_fbx_t2_r0/NA167_H2075_048.fbx` (3,480,635 triangles, 7
materials) and one by-parts part `d_fbx_parts_t2/NA167_H2075_048_0000010.fbx`
(4,546,975 triangles, untextured). Throwaway project and logs:
`<NA167>/_run/ue_import_2026-10-02/` (`UnrealEditor-Cmd -run=pythonscript`).

- **Nanite builds**: 3,480,635 triangles -> 56,737 clusters in 9.7 s, 7 unique
  materials (Nanite allows 64 per mesh), normal maps auto-detected, Nanite
  enabled on both meshes.
- **Units are the trap**: the classic FBX importer leaves
  `convert_scene_unit` OFF by default and reads RealityScan's metres as
  centimetres - the mesh came in 100x small (about 2 cm across). With
  `static_mesh_import_data.convert_scene_unit = True` it is true size: about
  1.9 m north x 4.0 m east x 2.5 m up.
- **Axes**: with `convert_scene` (default on) Unreal X = north, Y = east, Z = up
  - RealityScan's ENU mapped into Unreal's left-handed frame, not mirrored.
- **Placement**: the type 2 offset is only in the `.rsInfo` (FINDINGS probe
  entry), so the actor goes at (N, E, Z) x 100 cm from the site origin read
  from `<transformToModel>`. Use a local site origin, not raw UTM in cm.
- **Headless import**: 5.7 routes FBX through Interchange by default, and an
  Interchange import inside a commandlet asserts after the mesh is built
  (`CurrentApplication.IsValid()`, the Content Browser sync). Scripted imports
  set `Interchange.FeatureFlags.Import.FBX False`; the interactive editor is
  unaffected. Whether Interchange converts units by default is not established
  here [OPEN] - check the size of the first asset imported through the GUI.
- `get_num_triangles(0)` on a Nanite mesh reports the fallback mesh (about
  10,000 triangles), not the source count.

## 2026-10-02 [NA167 H2075] The 2026-10-01 deliverables are coordinate type 0, and an identity `transformToModel` let the Cesium dry-run place them on the equator

All 123 sidecars under `<NA167>/proc/exports_2026-10-01` (61 `obj/`, 61 `las/`
and the `048/obj_metric/` pilot) say `exportCoordinateSystemType="0"` - Grid
plane, RealityScan's local scene frame - under a perfectly valid
`globalCoordinateSystemName="epsg:32653 - WGS 84 / UTM zone 53N"` (counted
2026-10-02). The presets did it: `_run/export_all.py` exported with
`ModelExportParamsObj.xml` and `ModelExportParamsPLY_DensePoints.xml`,
`_run/export_metric.py` with `ModelExportParamsObj_Metric.xml`, all three
type 0 in HEAD (`eb3ac8a`). RealityScan did what the files said.

Why nothing refused it: a type 0 sidecar carries an identity
`transformToModel`, and `cesium_placement.resolve_to_global` (HEAD) returned
on an identity or absent matrix ("the mesh is already in <crs>") BEFORE the
area-of-use and nav tests every other reading has to pass; `plan_placement`
added no check of its own. A mesh spanning +/-2 m around the origin was
therefore planned on the equator, and the 2026-10-01 dry-run staged
`048/obj_metric/_cesium_local` (18:04, the export's own minute) instead of
refusing. A type 3 sidecar carries the identity too (NA165, 2026-09-01), so it
would have taken the same path. Separately, `publish_nira.py` filtered
sidecars as `{'.rcinfo'}` (HEAD), so no `.rsInfo` would have reached Nira.

FIXED (plan step 1): `cesium_placement` refuses types 0 and 3 from the sidecar
alone and names the remedy (a type 2 preset, zero rotation, CRS pinned:
`_REEXPORT`); both passthroughs go through `_validate_global`; the nav
envelope is padded 25 m on every side (`NAV_ENVELOPE_PAD_M`); `plan_placement`
records the type and refuses an extent over 20 km (`MAX_PLAUSIBLE_EXTENT_M`).
Measured on the real export: the dry-run on `048/obj_metric` with the flight
log now ends in the Grid-plane error, exit 2, nothing staged; with the type
gate bypassed the 1,740,295-vertex OBJ still fails `_validate_global`
(0.0000 of its vertices inside the EPSG:32653 area of use). `publish_nira.py`
takes `{'.rcinfo', '.rsinfo'}` and puts every sidecar through
`modules/export_oracle.py`, which every export driver now runs after writing
(step 6).

The lesson: a valid CRS label in a sidecar never proves the vertices are in
that CRS - a type 0 export carries one too. This supersedes the 2026-08-31
"consequence is bounded, not silent" bullet and the 2026-09-01 [NA165] "it
should REFUSE rather than mis-place" paragraph (both marked).

**SUPERSEDED IN PART (2026-10-02):** two details. There is no `048/` folder:
read every `048/...` here as `NA167_H2075_048/...` (see "The export entries
above, re-read against the files", 2026-10-02 [NA167 H2075]). And
`plan_placement` did refuse on its own - no sidecar, different CRSs,
different readings, a non-finite anchor - but added no FRAME check (see
"What HEAD's placement checked", 2026-10-02 [CESIUM]).

## 2026-10-02 [NA167 H2075] The `.rsInfo` echo: `transformToModel` is the INVERSE export transform, and the colour and number-format echoes do not follow the preset

The `<ModelExport>` echo is the only record of what an export did
(`modules/export_oracle.py`). These are the attributes that do not mean what
their names suggest. Evidence: the probe's 40 scratch presets beside their
sidecars (`<NA167>/_run/probe_export_frames_2026-10-02/{presets,cases}`) and
the 2026-10-01 NA167 exports, read 2026-10-02.

- `transformToModel` maps the FILE back to the model:
  `ModelExportParamsObj.xml` (`settingsScale="100 100 100"`) wrote
  `0.01 0 0 0 0 0.01 0 0 0 0 0.01 0 0 0 0 1` beside `048/obj/`, and
  `Obj_Metric` (scale 1) the identity beside `048/obj_metric/` - same model,
  same day.
- `exportVertexColors` follows nothing: OBJ and FBX exported with
  `MvsMeshExportColors=false` echo `2` (a_obj_t2_r0, a_fbx_t2_r0,
  d_obj_parts_t2); PLY and LAS exported with `true` echo `0` (a_ply_*,
  a_las_*), although the PLY carries float `red green blue` per vertex and the
  LAS is point format 2 with non-zero RGB in every record sampled. The oracle
  never compares the two
  (`test_vertex_colours_are_never_compared_with_the_echo`).
  **SUPERSEDED IN PART (2026-10-02):** "follows nothing" goes beyond the
  evidence (no format was exported at both values), 0.21% of the LAS
  records are RGB (0,0,0), and `048/...` is `NA167_H2075_048/...`. See "The
  export entries above, re-read against the files" (2026-10-02 [NA167 H2075]).
- `exportVertexNormals`: a LAS echoes `0` under `MvsMeshExportNormals=true`
  (the format has no normals); OBJ follows the key both ways; FBX and PLY were
  only ever exported with `true`.
- `numberAsciiFormatting` reads `5` on every FBX, PLY and LAS of the probe,
  whose presets say `MvsMeshExportNumberFormatAllowed=0` and name no format:
  on a binary format the echo is not the preset's. Only OBJ presets name
  `MvsMeshExportNumberFormat` (`FBX_Parts` deliberately does not).

## 2026-10-02 [NA167 H2075] What RealityScan writes in an OBJ header and a LAS header

- **OBJ**: the header comment `# N vertices, M faces` states what the file
  holds. The face count equals the `f` lines in all 61 OBJs under
  `exports_2026-10-01/<comp>/obj` (export-oracle review, plan step 1) and in
  every probe OBJ, whole or part; for the 11 by-parts files of
  `probe_report.md` table (d) the vertex count matches too. A mismatch is a
  truncated or edited file: `export_oracle` BLOCKs it as `model-truncated`.
- **LAS** (component 048's dense cloud: probe cases a_las_* and
  `exports_2026-10-01/048/las`, headers read 2026-10-02): version 1.2,
  227-byte header, point format 2 (XYZ + RGB, 26-byte records), generating
  software `CaptureReality`. Each axis's scale is its extent / 2^32, so the
  integer records span the whole int32 range (1.2e-9, 9.1e-10 and 8.7e-10 m
  per unit on 048's 5 x 4 x 4 m cloud), and the offset is the box centre:
  near 0 for types 0 and 2, the UTM centre for type 1. Full CRS coordinates
  cost a LAS no precision, unlike a float32 PLY.
- Only a type 1 LAS is georeferenced in the file: two `LASF_Projection` VLRs
  (GeoKeyDirectory 34735 and its doubles 34736) describe a user-defined
  transverse Mercator on GCS 4326 (ProjectedCSType 32767; lon0 135, lat0 0,
  k 0.9996, FE 500000, FN 0) - the parameters of `epsg:32653`, not its code.
  Types 0 and 2 write no VLR at all; only the sidecar says where they are.
- Under rotation -90/-90 the header bounds and the records disagree slightly
  (the header's x max lies 0.086 m beyond the records in a_las_t2_r90;
  `probe_report.md` table (a) flags both rotated cases). Every unrotated LAS
  agrees exactly.
  **SUPERSEDED (2026-10-02):** three LAS cases are rotated, and only
  a_las_t2_r90 disagrees materially (a_las_t1_r90 by 1.2e-7 m, a_las_t0_r90
  not at all); the `048/las` above is `NA167_H2075_048/las`. See "The export
  entries above, re-read against the files" (2026-10-02 [NA167 H2075]).

## 2026-10-02 [PREFLIGHT] RealityScan's stored app settings can be read without launching it: the `appConfig` record layout

Worked out read-only for `modules/rs_preflight.py` (plan steps 2 and 4)
against `HKCU\Software\EpicGames.RealityScan\RealityScan\Workspace` on build
2.2.0.119430, cross-checked with the owner's GUI export of the same settings.

- `appConfig` and `appSharedConfig` share one serialisation: a uint32 record
  count, then per record a uint16 name length (UTF-16 code units), the name in
  UTF-16LE, a uint32 value type and the value - type 1 int32, 2 uint32 (the
  hex-spelled keys), 3 one-byte bool, 4 float64, 5 uint16 length + UTF-16LE
  string, 7 uint64. Type 6 was never seen; an unknown type has an unknown
  length, so `_decode_records` stops there and says so. The live blob's 598
  records end exactly on its last byte.
- 598 records at rest, 601 while an instance runs (probe snapshots
  `registry_before_boot` .. `registry_after_quit`). `appSharedConfig` holds
  only the four version numbers (`_appVersion`, `_appMinorVersion`,
  `_appSubVersion`, `_appBuildVersion`); `lastRunVersion` is 24 bytes, six
  int32 of which the first four are the version; `isCleanInstall` is 0 on this
  used machine.
- Stored names are not the CLI's: `-set appAutoSaveMode` is stored as
  `autoSave`, `appIncSubdirs` as `AppIncSubdirs`, and enums as ordinals -
  `appProcessAction` 2 = ExecuteProgram (Epic's ordinals), `appCacheLocation`
  `Custom` = 3, which is NOT the Help's row order (`REGISTRY_ALIASES`).
- The same key holds the account's sign-in state, so the reader is narrow by
  construction: `read_workspace_value` opens KEY_READ and refuses any value
  but the four it knows, and `read_app_config` refuses any setting whose name
  starts with `eos` or `lic`. It shows STORAGE, not what a running instance
  holds.
- A project's `appConfigN.dat` is the same serialisation: NA167's
  `NA167_H2075_10sept_smoothed_2026-09-30/appConfig0.dat` (53,883 bytes)
  decodes whole, 601 records, and carries export-dialog state
  (`MvsExportcoordinatesystemtype=2`, `MvsExportIsGeoreferenced=0`,
  `MvsExportTransformationPreset=[[Default]]`). It is byte-identical to the
  registry value at no stage of the probe (table (f)).

## 2026-10-02 [PREFLIGHT] Python cannot see a Windows sharing violation, and the old install-xml splice turned the install files LF

Measured while rebuilding the repair in `modules/flightlog_format.py` (plan
step 2):

- `open()` on a file another process holds without `FILE_SHARE_WRITE` raises
  PermissionError with `winerror=None`: the C runtime folds
  ERROR_SHARING_VIOLATION and ERROR_ACCESS_DENIED into one EACCES. "Close
  RealityScan" and "run as Administrator" - opposite remedies - cannot be told
  apart from the exception, so `_win32_write_error` asks the OS with a
  non-modifying `CreateFileW` (OPEN_EXISTING, full sharing, closed at once).
- `os.replace` over a file another program holds open fails with WinError 5
  (access denied) whatever sharing that program allowed. The atomic swap
  therefore falls back to an in-place write, and a second refusal is reported
  by its cause (`_write_installed`, `_write_refused`).
- The splice the 2026-08-16 [NA168] flight-log entry describes read and wrote
  in TEXT mode, so every CRLF of the stock file came back LF (and a BOM would
  have been dropped): "only the appended blocks differ" was false for the
  whole file. Counted read-only in `C:\Program Files\Epic Games\RealityScan_2.2`
  on 2026-10-02: `flightlogs.xml` 0 CRLF / 239 LF beside `flightlogs.xml.bak`
  159 CRLF, and `calibration.xml` 0 CRLF / 238 LF beside its `.bak` 223 CRLF
  (installed files dated 2026-09-10, the stock `.bak` 2026-06-30). The splice
  now works in bytes (`_read_text`).
  **SUPERSEDED IN PART (2026-10-02):** the quoted sentence is HEAD's code
  comment, not the 2026-08-16 entry, and only the text-mode READ lost the
  CRLF (the write translated nothing). See "The old install-xml splice lost
  CRLF on its read" (2026-10-02 [PREFLIGHT]).

## 2026-10-02 [PREFLIGHT] cmd traps under the preflight gate: four ways an exit code is lost, and a bypass with a trailing space

Measured 2026-10-02 on Windows 11 26200 with stub scripts while building the
preflight gate at the end of `SetVariables.bat` (plan step 3). The first three
and the parenthesised block were re-measured the same day in the docs pass
(stubs in the session scratchpad, run by `cmd /c` and by CreateProcess). The
gate contract in the `SetVariables.bat` header rests on them.

- **`if errorlevel 1` is FALSE for a negative exit code.** A child that
  exited -5 ran straight past it (`%errorlevel%` read -5). So the gate never
  returns a negative code (`:preflightStopped` maps anything below 1 to 5),
  and `:preflightProve` also tests `if not errorlevel 0`.
- **A real variable named ERRORLEVEL shadows cmd's own.** After
  `set errorlevel=0`, a call that returned 3 read as 0 and
  `exit /b %errorlevel%` returned 0 - a gate exiting 4 came back to its
  launcher as 0. `SetVariables.bat` removes such a variable first; its probe
  has no space before the pipe, because `set ERRORLEVEL |` asks for a name
  ending in a space and finds nothing.
- **`if errorlevel 1 exit /b` with no code returned 0 to the launching
  process** after a child that returned 3. Always `exit /b %errorlevel%`.
- **`set RS_PREFLIGHT=off && Script.bat` stores `off ` with the space** cmd
  keeps before `&&`. The bypass test now strips blanks the way
  `rs_preflight.bypassed()` does (review 2026-10-02).
- **An interpreter that is itself a .bat shim (pyenv-win's) never returns
  when invoked without `call`**: the workflow ends there with exit 0. Every
  interpreter call is `call %RS_PYTHON_CMD% ...`.
- Not a new trap: `exit /b 7` inside a simple top-level parenthesised block
  returned 7, called and top-level - as the 2026-07-24 REFINED bullet under
  "Windows & automation traps" says (only the nested shapes lose the code).
- Tooling, not cmd: an escape written as `\r` / `\t` by an editing tool
  landed as a lone CR in a `startRealityScan.bat` comment and as a TAB in
  `ModelToFinal.bat` and `NightGrow.bat`; a lone CR hides the rest of its line
  from cmd. `test_every_bat_is_crlf_and_ascii` now rejects every control byte
  but CR and LF.

## 2026-10-02 [PREFLIGHT] A `--` inside an XML comment makes a params file unparseable; whether RealityScan tolerates comments in export presets is unproven

- XML forbids `--` inside a comment and ElementTree enforces it:
  `<!-- use --local-frame here -->` is a ParseError ("not well-formed (invalid
  token)"), and with it `flightlog_format.read_entries` and the preflight
  refuse the whole file. Found while writing the `Local_*` preset headers
  (plan step 6): never put a command-line flag in a preset comment. A double
  quote in a comment is the other forbidden thing (it splits the cmd `for /f`
  loop, next entry). `test_every_preset_keeps_the_shape_both_readers_need`
  holds both for every preset.
- [OPEN] No export, unwrap or texturing preset carrying a comment has been
  through RealityScan yet (the probe's 40 scratch presets carried none).
  Evidence that it reads past comments: `FlightLogParams.xml` has comments
  between entries and its `gpsLogFileFormat` entry has applied on every import
  since 2026-08-16, and `RegistrationExportParams.xml` carries one for
  `-exportRegistration`. Exports are covered by the oracle (a preset that was
  not applied shows as `type-not-applied` or a `*-not-applied` setting);
  GenerateModel.bat's commented `Texturing_AdaptiveTexel_8k.xml`,
  `Unwrapping_Simplified_AdaptiveTexel_16k.xml` and
  `Unwrapping_Simplified_4x8k.xml` have no oracle. The first GenerateModel run
  must confirm 16K pages and the AdaptiveTexelSize style in the model report;
  if they are wrong, remove the comments.

## 2026-10-02 [PREFLIGHT] `AlignmentParams.xml` has two readers, and four scripts still apply only 28 of its 35 settings [OPEN - owner decision]

RealityScan never reads `AlignmentParams.xml`: a cmd loop
(`for /f usebackq tokens=2,4 delims="`) replays it as `-set "key=value"`
before `-align`. The preflight validates it with `read_entries`
(ElementTree), so it now also asks what cmd would make of it:
`rs_preflight.cmd_set_list` emulates both forms of the loop, and
`test_the_emulation_agrees_with_cmd_itself` runs the loops cut verbatim from
AlignZone.bat, ComputeModel.bat, GrowZone.bat and CalibCellAlign.bat under
cmd over every shape below.

- What the loop makes of a line: a RUN of quotes is one delimiter, so
  `value=""` makes token 4 the `/>` behind it and issues `-set "sfmA=/>"`;
  quoted words in a comment become a setting
  (`<!-- was "sfmOld" before "Division" -->` issues `sfmOld=Division`); an
  entry split over two lines is dropped (the old loop issues it with an empty
  value); `value` before `key` swaps them; a second entry on the same line is
  dropped; a `<value>` child gives nothing (the old loop: an empty value). A
  file cmd would read differently from ElementTree BLOCKs
  (`params-cmd-unreadable`); an `app*` key BLOCKs (`params-app-key`).
- The `<value>` child is RealityScan's own form, not a hypothetical: its
  settings export writes a value that holds double quotes that way
  (`appProcessExecCmd` in the owner's GUI export `global_settings.xml`,
  2026-10-02), and `read_entries` accepts both forms. Python reads such a
  file correctly; a cmd loop cannot replay it.
- GrowZone.bat, CalibCellAlign.bat, NightGrow.bat (`:applyAlignKeys`) and the
  deprecated AlignImagesFromFolder.bat still carry the pre-2026-08-15 filter
  `findstr /b /c:"sfm" /c:"lis"`: the seven obfuscated keys `s235l`, `s236l`,
  `s237l`, `s251l`-`s254l` are dropped and keep whatever the instance holds -
  the defect the 2026-08-15 [NA168] settings-contract entry fixed in
  AlignZone.bat only. The gate reported the file OK for them until 2026-10-02;
  it now WARNs `params-partly-applied` on every such launch. [OPEN] Porting
  AlignZone's loop changes what grow and calibration-cell aligns run with, so
  it is the owner's decision; the scripts are unchanged.
- **RESOLVED 2026-10-03** (owner decision, "conservative accuracies"): the
  four scripts now carry AlignZone's loop - see the 2026-10-03 [PREFLIGHT]
  entry "Every align script now applies all of AlignmentParams.xml".

## 2026-10-02 [PREFLIGHT] GenerateModel.bat's unwrap fallback cannot succeed: the errors file is sticky [OPEN - owner recipe]

The owner's uncommitted recipe (2026-09-21, after NA167 077) retries a
rejected AdaptiveTexelSize unwrap with MaxTexturesCount:

    call :run -unwrap "%UnwrapSimplified%" || (
        echo   adaptive unwrap rejected this mesh - falling back to %UnwrapFallback%
        call :run -unwrap "%UnwrapFallback%" || goto :fail
    )

`:run` fails whenever `errors_<instance>.txt` is non-empty after its command;
`ErrorWriter.bat` only ever APPENDS to it (any result code but 0 and 1); and
nothing in GenerateModel.bat moves it before the fallback. The rejected
adaptive unwrap (`0x83000003`, as on NA165 c5, 2026-09-03) leaves it
non-empty, so the fallback's own `:run` fails whatever the fallback does and
the component goes to `:fail` - the 2026-09-02 sticky-errors design note
again. Found by reading during the step 3 hooks; never run, and the recipe
was left exactly as written.

FIX, not applied: tolerate the first failure the way `:try_filter`,
`:try_remove` and `:try_delete_model` in the same script already do - move the
file aside inside the `( ... )`, before the fallback's `:run`, e.g.

    move /y "%ErrorsFile%" "%ErrorPath%\expected_unwrap_%RS_INSTANCE%.txt" >nul

keeping the evidence without deleting the file `.bat`-side (hard rule 4).
[OPEN] owner.

**RESOLVED 2026-10-03** (owner decision, "implement generate-model fix"), in
a subroutine rather than inside the `( ... )` and only for the two
AdaptiveTexelSize rejection codes - see the 2026-10-03 [PREFLIGHT] entry
"GenerateModel.bat's unwrap fallback fixed".

## 2026-10-02 [NA167 H2075] Wrong hemisphere: two different mistakes write the same numbers, and the flight log's zone tag tells them apart

Extends the hemisphere entry above (found by the review of plan step 6, which
reproduced it in scratch tests).

- An alignment georeferenced in the other hemisphere (NA167: 53N numbers
  imported under 53 SOUTH) and a correct southern dive exported under the
  NORTHERN twin of its zone produce the same shape: coordinates outside the
  label's area of use that land inside it after +10,000,000 m of northing. A
  correct dive at 30 S exported under `epsg:32655` writes north -3,318,802,
  which the correction puts at 60.27 N. The first `diagnose_hemisphere`
  prescribed the NA167 remedies for both; following (A) on the second case
  gives a 60 N deliverable for a 30 S site that passes every check.
- Now each miss carries a cause (`cesium_placement._hemisphere_cause`):
  `import` when the zone tag of the dive's flight log equals the export's
  label, or when the position as written lies outside the twin's area of use
  as well (NA167: 84.3 S, 124.4 E, past 80 S and west of zone 53); `label`
  when the tag names the twin - the alignment is right, re-export with
  `--crs <twin>`; `either` otherwise, leading with that cheap CRS check.
  NA167's `flight_log_53N.txt` is untagged, so its geometry decides it.
- The hemisphere entry's last bullet holds for type 1 only since step 6, when
  the oracle began reading type 1 coordinates (LAS header, OBJ `v` lines, FBX
  vertices); before that the NA167 type 1 LAS passed it. Checked read-only
  2026-10-02: `python -m modules.export_oracle` on probe cases a_las_t1_r0
  (`--expect-type 1`) and a_obj_t2_r0 (`--expect-type 2`), each with
  `--crs epsg:32653` and the flight log, gives one BLOCK,
  `wrong-hemisphere`, cause import, exit 2.
- Two traps the cause test carries. Zone tags are MGRS bands (2026-09-02
  TRAP): `flight_log_55S_UTM.txt` means band S, NORTHERN, so a tag written in
  hemisphere notation asserts the wrong cause. And an area-of-use test cannot
  catch a wrong ZONE: a type 2 offset in UTM metres lies inside the area of
  use of every zone of its hemisphere, so only the nav envelope or the dive's
  own CRS can.
- Remedy (A) is not free [OPEN - owner]: an export pinned to EPSG:32753 that
  keeps its 32753 label still fails (north 627,054 under 32753 is 84.3 S,
  outside its area of use); the tools accept it only once the `.rsInfo` label
  says EPSG:32653 - an edit to the file the oracle treats as RealityScan's own
  record. With a zone-tagged 53N log, `--crs epsg:32753` is refused as a
  disagreement.
  **RESOLVED (2026-10-03):** the owner chose (A), and the edit is
  sanctioned through `modules/hemisphere_relabel.py` only. See "Remedy
  (A): what a 53S export writes, and the sanctioned relabel" (2026-10-03
  [NA167 H2075]).

## 2026-10-02 [PREFLIGHT] Does a running RealityScan re-read `flightlogs.xml`? Not established [OPEN]

The install-xml repair can now run under a live instance (a reused or
attached one). Nothing in `docs/rs-reference` or this file says RealityScan
re-reads `flightlogs.xml` or `calibration.xml` per import, and a format id it
cannot resolve fails SILENTLY (2026-08-16 [NA168] flight-log entry). So the
gate does not assume it: a format the run names, repaired under a running
instance or found newer than one, BLOCKs `instance-restart` (`rs_preflight`,
review 2026-10-02). To settle it: repair the install under a running scratch
instance, import a log through the repaired format, and census the columns
only that format defines (the orientation accuracies of 2026-08-16). A
re-read would let that BLOCK become a WARN.

## 2026-10-02 [HARNESS] Parallel workers sharing one scratchpad and one Errors folder broke each other

Two collisions while the preflight hooks and the probe driver were built in
parallel (plan steps 3-4); neither touched the repo:

- Engineers used generic names in the one session scratchpad (`mutate.py`,
  `mutant/`, `dry/`, `proj/`, `patch1.py`-`patch4.py`). One ran the other's
  `mutate.py`, whose `shutil.rmtree` failed with WinError 32 and left
  `mutant/` empty; another deleted and recreated directories that already
  existed. Give every parallel worker its own scratch subdirectory.
- `testing/test_attach_mode.py` wrote fixed-name marker files into the shared
  `RS_CLI/Errors`, so two concurrent suite runs in one tree failed each other
  (two failures in a review run, both passing alone). Fixed: the `errors_dir`
  fixture moves them to `tmp_path`.

**SUPERSEDED IN PART (2026-10-02):** "neither touched the repo" is wrong for
the second collision: that `RS_CLI/Errors` is the checkout's own. See "The
attach-mode test wrote into the checkout" (2026-10-02 [HARNESS]).

## 2026-10-02 [NA167 H2075] The export entries above, re-read against the files: the colour echo is unobserved, LAS colour and header bounds counted in full, the real folder names, number format 5

Docs verification of plan step 9, read-only, 2026-10-02: the 40 probe presets
beside their sidecars (`_run/probe_export_frames_2026-10-02/{presets,cases}`),
the 2026-10-01 presets at HEAD beside theirs, and every point record of the six
a_las_* cases and of the 2026-10-01 LAS of 048 (9,564,104 each, read with
numpy). The bullets it corrects are marked.

- **Folder names.** There is no `048/` folder. The 2026-10-01 exports sit in
  61 component folders, `<NA167>/proc/exports_2026-10-01/NA167_H2075_048` ..
  `NA167_H2075_108`, each with `obj/` and `las/`; the pilot is
  `NA167_H2075_048/obj_metric`, and the dry-run staged
  `NA167_H2075_048/obj_metric/_cesium_local` (created 2026-10-01 18:04:14).
  Read every `048/...` in the type 0, `.rsInfo` echo and LAS-header entries
  that way. The counts stand: 61 + 61 + 1 sidecars, all 123 type 0.
- **The colour echo is unobserved, not disproved.** Each format was exported
  at ONE `MvsMeshExportColors` value: false for all 28 OBJ and FBX presets of
  the probe and for `ModelExportParamsObj.xml` / `Obj_Metric.xml` on
  2026-10-01 (echo `2` every time), true for all 12 PLY and LAS presets and
  for `PLY_DensePoints.xml` (echo `0` every time). No format has been seen at
  two values, so none has shown the echo following the key - or ignoring it.
  Under the oracle's own rule (OBSERVED needs two preset values per format,
  `export_oracle` module docstring) the pairing is unobserved. The practice
  stands: never compare the two.
- **LAS colour is carried, but not by every record.** Each of the six
  a_las_* files holds 20,369 records with RGB (0,0,0) - 0.21% - and every
  channel spans 0..65535. The 2026-10-01 LAS (`NA167_H2075_048/las`) has no
  such record; its channels span 15420..61680.
- **LAS header bounds against the records.** Three LAS cases are rotated
  -90/-90, not two. a_las_t0_r90 matches exactly; a_las_t1_r90 differs on y
  max by 1.2e-7 m, negligible. Only a_las_t2_r90 is off materially: its
  header x max lies 0.0858 m beyond the records (y max 1.2e-7 m), and its x
  scale and offset were sized from that header box, so its x integers run
  -2,147,483,648 .. 2,053,563,404 (97.8% of the int32 range) where every
  other x axis of the seven files spans -2,147,483,647 .. 2,147,483,647. The
  unrotated LAS files, the 2026-10-01 one included, agree exactly. So the
  mismatch is material only for type 2 WITH rotation, a combination the
  probe entry already rules out. `probe_report.md` table (a) flags t1_r90 as
  well because `probe_export_frames.las_coordinates` allows only 1.5 integer
  steps + 1e-9 m.
- **What number format 5 wrote on 2026-10-01** (asked for in the probe
  engineer's report, wf2_result.json impl[4]). Every `v` line of 048's two
  OBJs (5,220,885 numbers each), counted with
  `probe_export_frames.obj_coordinates`: `obj_metric` (`Obj_Metric.xml`,
  scale 1) writes 11 to 24 decimals, most often 16; `obj` (`Obj.xml`, scale
  100) writes 9 to 21, most often 14. Both write up to 17 significant digits
  and no exponent notation, under the echo `numberAsciiFormatting="5"` - the
  full double precision of the probe's c_obj_*_nf5 cases.

## 2026-10-02 [CESIUM] What HEAD's placement checked before the type gate: the CRS first, and four refusals in `plan_placement` - none of them a frame check

Read from `git show HEAD:modules/cesium_placement.py` (`eb3ac8a`), 2026-10-02.
Corrects the wording of the 2026-08-31 marker and of the type 0 entry (both
marked).

- `resolve_to_global` evaluated `crs = info.crs` BEFORE its two early returns
  (no `transformToModel`; an identity one), and `RSInfo.crs` raises
  PlacementError when the sidecar names no CRS at all (no EPSG code, proj
  string or WKT). So the 2026-08-31 "REFUSES when the CRS is absent" held.
  What an absent or identity matrix skipped was the area-of-use and
  nav-envelope tests - as the NA165 marker and the type 0 entry put it - not
  "any check".
- `plan_placement` refused on its own when a mesh had no sidecar, when the
  meshes declared different CRSs, when they needed different readings of
  `transformToModel`, and when the anchor did not convert to a finite
  lon/lat. None of these asks what FRAME the vertices are in, so a single
  local-frame mesh passed all four: it added no frame check.

## 2026-10-02 [PREFLIGHT] The old install-xml splice lost CRLF on its read; "only the appended blocks" was a code comment

Read from `git show HEAD:modules/flightlog_format.py`
(`install_repo_formats`), 2026-10-02. Corrects the splice bullet of the
sharing-violation entry above (marked).

- The sentence quoted there is HEAD's comment above the splice ("Only the
  appended blocks should differ."). The 2026-08-16 [NA168] entry says only
  that the installer splices at TEXT level.
- HEAD read both files with `open(..., 'r', encoding='utf-8-sig')`:
  universal newlines turn every CRLF into LF, and `utf-8-sig` drops a BOM.
  It wrote with `open(inst, 'w', encoding='utf-8', newline='')`, which
  translates nothing. The read lost the CRLF; the write kept what it was
  given. Neither stock `.bak` here starts with a BOM (read 2026-10-02), so no
  BOM was lost on this machine. The counts stand: `flightlogs.xml` 0 CRLF /
  239 LF beside 159 CRLF in its `.bak`, `calibration.xml` 0 / 238 beside 223.

## 2026-10-02 [HARNESS] The attach-mode test wrote into the checkout: the second collision did touch the repo tree

Corrects the [HARNESS] entry above, whose "neither touched the repo" holds for
the scratchpad collision only (marked). `testing/test_attach_mode.py` created
and deleted fixed-name marker files (`progress_ATTACHTESTOWN.txt` and five
others; wf2_result.json impl[1]) in the checkout's own
`modules/realityscan_interface/RS_CLI/Errors` - untracked files, but in the
folder a live run keeps its markers in. The autouse `errors_dir` fixture now
points `realityscan_cli.ERRORS_DIR` at `tmp_path`, and its docstring records
why. No tracked file under `RS_CLI/Errors` shows a change (`git status`,
2026-10-02).

## 2026-10-02 [PREFLIGHT] The first-launch BLOCK is inferred from value names and has never met a fresh install [OPEN]

`rs_preflight._tier_first_launch` BLOCKs a boot as `never-launched` when
`HKCU\Software\EpicGames.RealityScan\RealityScan\Workspace` has no
`lastRunVersion` and either `isCleanInstall` is non-zero or `appConfig` is
absent. The same evidence on a reuse or attach is a WARN,
`first-launch-unclear` (the instance is running, so it has been started), as
are `appConfig` without `lastRunVersion` and a non-zero `isCleanInstall`
beside a `lastRunVersion`. The rule is read off the value NAMES. The only
registry ever read is this used machine's (`isCleanInstall` 0,
`lastRunVersion` present: the `appConfig` entry above), and the tests feed
the tier synthetic values (`testing/test_rs_preflight.py`, "Tier: first
launch"). A genuinely fresh RealityScan 2.2 install - the case the owner
asked the preflight to cover - has not been seen (wf1_result.json, track B
"preflight core", the `rs_preflight` engineer's open questions).

It can be wrong both ways. If a first start writes `lastRunVersion` before
its sign-in dialog is finished, the gate passes a boot that will wait behind
that dialog; if a finished first start writes no `lastRunVersion`, every boot
BLOCKs while `isCleanInstall` is non-zero or `appConfig` is absent (the
message then says to run once with `RS_PREFLIGHT=off` and report it). To
settle it on a fresh install: note which of the four values exist, and
`isCleanInstall`, before the first start, with the first-run dialog open, and
after sign-in and close (`read_workspace_value`, KEY_READ; never print
`appConfig` itself - it carries the sign-in state).

## 2026-10-02 [PREFLIGHT] The step 6 export flow has run only against the stub RealityScan [OPEN]

Nothing plan step 6 changed in the export path has met a live instance
(wf3_result.json `integrate.remaining_concerns[6]`). In ExportDeliverables.bat
that is the georeferenced profile - `ModelExportParamsOBJ_NiraParts.xml` and
`FBX_Parts.xml` moved from coordinate type 3 to 2, `PLY_DensePoints.xml` from
0 to 2, the new `LAS_ProjectOutput.xml` at type 1 - the LAS export of the
coloured `<comp>_HighPoly_Raw` after `-calculateVertexColors`, the `Local_*`
profile (type 0) behind `RS_ALLOW_UNPINNED_CRS=1`, the empty-folder refusal,
and the export-oracle tail (exit 6 blocked, 7 not verified). All of it has run
only against the stub interpreter and stub RealityScan of
`testing/test_bat_preflight_gate.py`, through `testing/test_export_wiring.py`,
which also covers the same checks in `finish_model.py` (ModelToFinal.bat's
oracle tail) and `run_decimate.py` without RealityScan. The nearest live
evidence is the probe's own path -
`-calculateVertexColors` on 048's `_HighPoly_Raw` (case p_vertex_colors),
then LAS exports of it at types 0, 1 and 2 (a_las_*) - under its scratch
presets, not these files. The comments entry above covers only whether
RealityScan reads past a preset comment. The first real ExportDeliverables
run settles it: every folder's oracle verdict, and a LAS in `las/` for every
component.

## 2026-10-03 [NA167 H2075] Remedy (A): what a 53S export writes, and the sanctioned relabel

OWNER DECISION 2026-10-03: remedy (A) of the hemisphere entry (2026-10-02) -
export with the project and output CRS pinned to EPSG:32753 and RELABEL the
result EPSG:32653. Exported under the twin, the survey's numbers are the
nav's own; relabelled 53N they sit at the site, easting and northing exact,
heights unchanged. The relabel is a sanctioned edit of RealityScan's
`.rsInfo` and of the LAS georeferencing ONLY through
`modules/hemisphere_relabel.py`, never by hand, and never without the
owner's explicit request on the command line (`--reason`, or
`export_deliverables.py --relabel-to`).

Evidence: a no-save session exporting with `RS_PROJECT_CRS=epsg:32753`
(`<NA167>/_run/relabel_proof_2026-10-03/`, `probe_cases.txt`): 048's Nira
OBJ by parts (`OBJ_NiraParts`, 5 parts), the one-file Cesium OBJ
(`Obj_MetricShifted`), the FBX by parts (`FBX_Parts`, 5 parts), the dense PLY
(type 2), the LAS (`LAS_ProjectOutput`, type 1) and 108's OBJ by parts (1
part); 57 files, every case "no error reported". Read against the
export-frame probe's native 32653 exports (`a_obj_t2_r0`, `a_las_t1_r0`),
2026-10-03:

- **The PROJ string changes FORM with the code.** Under 32753 it is a CHILD
  ELEMENT, `<globalCoordinateSystem>+proj=utm +zone=53 +south +datum=WGS84
  +units=m +no_defs</globalCoordinateSystem>`; under 32653 an ATTRIBUTE,
  `globalCoordinateSystem="+proj=utm +zone=53 +datum=WGS84 +units=m
  +no_defs"`, written before the name. The name is an attribute in both
  (`epsg:32753 - WGS 84 / UTM zone 53S` / `... 53N`), the WKT an element in
  both (`PROJCS["WGS_1984_UTM_Zone_53S",...PARAMETER["False_Northing",
  10000000.0]...]` / `Zone_53N`, `0.0`). `cesium_placement.parse_rsinfo`
  read the attribute only, so `crs_proj` was None for every 32753 sidecar -
  unnoticed because `RSInfo.crs` prefers the code in the name. FIXED: every
  label is read in either form; both forms with different values is refused.
- **The type 2 offset is the nav's own numbers, written with a `-0`**: 048
  `<transformToModel>1 0 0 383676.587746766 0 1 -0 627054.065523816 0 0 1
  -1246.13599098753 0 0 0 1</transformToModel>`; 108 east 384046.268705129,
  north 627298.020371601, Z -1050.30085929763. 048's native 32653 sidecar
  says `0 1 0 -9372945.93447618`: same easting and Z, northing 10,000,000 m
  apart (to print precision).
- **In a LAS only the false northing differs.** Both are LAS 1.2, a
  227-byte header and two LASF_Projection VLRs: GeoKeyDirectory 34735
  (ProjectedCSTypeGeoKey 3072 = 32767 user-defined, ProjCoordTrans 1 TM,
  linear unit 9001, GCS 4326) and GeoDoubleParams 34736 = (0.0, 135.0,
  0.9996, 500000.0, FN), key 3083 pointing at index 4 - file byte 463. FN is
  10000000.0 under 53S, 0.0 under 53N; nothing else in the georeferencing
  differs. The header's y offset and y bounds differ by 10,000,000 m
  (627,053.84 under 32753, -9,372,946.16 under 32653): those are the
  coordinates, which the twin export gets right. Point count (9,564,104)
  and scales are equal.
- **PLY, OBJ and FBX carry no CRS** of their own: no `epsg`, `PROJCS` or
  `+proj` text in the OBJ, MTL or PLY headers (the PLY header is its
  properties and `comment Created in RealityScan`); the FBX holds only
  incidental byte matches inside binary data. Only their `.rsInfo` says
  where they are.

The relabel (integration 2026-10-03) changes per sidecar the three labels
to the strings RealityScan writes for the target (its own `epsg.xml`,
read-only, or a native sidecar), keeping the form found, and in a LAS the 8
false-northing bytes; it judges the result with the export oracle under the
target and the nav envelope before writing and again after, and records
it in `<folder>/hemisphere_relabel.json`. On a COPY of every proof folder
(the source hashed identical before and after):

- each folder exits 0, "relabelled EPSG:32753 -> EPSG:32653 and verified by
  the export oracle under EPSG:32653 and the nav envelope"; a second run is
  a no-op that says so. 15 files change - 14 sidecars and the LAS, whose
  bytes 467-470 (inside the double at 463) are its only change. The 14
  sidecars then carry exactly the native 32653 labels (the PROJ string
  stays an element), and the LAS reads as the native 53N one does.
- `python -m modules.export_oracle <folder> --preset <its preset> --crs
  epsg:32653 --flight-log raw/nav/flight_log_53N.txt`: exit 0, "0 BLOCK, 1
  WARN" (the `relabelled-hemisphere` provenance) for all six; 048 "offset
  east 383676.588, north 627054.066, Z -1246.136 is inside the area of use
  of EPSG:32653 and the nav envelope (padded 25 m)", the LAS "spans east
  383674.023..383679.254, north 627051.882..627055.808". Unrelabelled, the
  same call on `048/obj_cesium` BLOCKs `crs-mismatch` and
  `shift-outside-crs`.
- `publish_cesium.py --dry-run --no-geoid` on the relabelled
  `048/obj_cesium`: anchor lon 133.949580, lat 5.672014 (E 383676.56 / N
  627053.90, inside the nav's east 383540-384312 / north 627037-628000),
  4.0 x 1.9 x 2.5 m over 1,740,295 vertices, the provenance logged.
  `--no-geoid` because the EGM2008 grid is a download; it moves the height
  only.
- `publish_nira.py --dry-run` on the relabelled `048/obj` with
  `--pointcloud-dir 048/las`: exit 0, 24 files (5 OBJ parts with their
  sidecars and MTLs, 7 textures, the LAS and its sidecar), nothing refused.
- `export_deliverables.judge_export`, the driver's own post-export path, on
  the copy as `<exports>/048/{obj,fbx,ply,las}`: all four relabelled, then
  verified under EPSG:32653, exit 0.
- `--undo` on every folder: 57 of 57 files byte-identical (sha256) to the
  source; the records stay, marked undone.

Guards the tool adds: only the two twins of one WGS 84 UTM zone; coordinate
types 1 and 2 only; half-relabelled folders, unknown LAS layouts, `.laz`
and other formats refused; a zone-tagged flight log naming the source is
refused (the alignment is right). An export that is a plausible place under
its current label - a northern dive above about 10 N with the same mistake
reads as a real southern position - is relabelled only with a zone-tagged
log naming the target; NA167 passes without one because, read as 53S, it
sits at 84.3 S. [OPEN - owner] whether the Cesium and Nira asset
descriptions should carry the provenance (they do not; it is logged and
kept in `publish_cesium --plan-json`). Still open from the hemisphere
entry: the yaw-prior question.

**EXTENDED (2026-10-03):** the review of this relabel found that a wrong
zone passes without the flight log and that a LAS is placed by its own
GeoKeys; both are now guarded. See "Review of the relabel" (2026-10-03
[NA167 H2075]).

## 2026-10-03 [NA167 H2075] Review of the relabel: without the nav a wrong zone relabels clean, and a LAS is placed by its own GeoKeys

Found by the review of the relabel step (reproduced by the reviewers on
copies of the relabel proof), fixed the same day; each fix has a test that
fails without it (mutation sweep over `testing/test_hemisphere_relabel.py`,
`test_export_oracle.py`, `test_export_wiring.py`, `test_publish_cesium.py`).

- **A wrong ZONE relabels and verifies clean without the flight log.**
  `--relabel-to epsg:32654` (a typo for the zone 53 dive) pins 32754, and
  RealityScan reprojects the 53S survey there: 048's offset becomes E
  319060.7 / N 611546.5 (pyproj, 32753 -> 32754). Read as 54S that is
  84.31 S, 124.44 E, no place a dive could be, so the position check lets
  it through; relabelled 32654 it is 5.530 N, 139.367 E - inside 32654's
  area of use, 600 km east of the site - and the oracle with no envelope
  passed it. With `flight_log_53N.txt` it is refused (`shift-outside-crs`).
  So the flight log is REQUIRED on every route: `relabel_directory`
  (nav_envelope None is a refusal), the CLI (`--flight-log`, exit 4
  without), `export_deliverables --relabel-to` (FrameError before the
  boot) and `ExportDeliverables.bat` (RS_EXPORT_FLIGHT_LOG, refused before
  the boot; a relative path is made absolute first - the tail runs from
  the checkout root, where a relative one passed the pre-boot check and
  failed after the export).
- **A LAS reader places the cloud by the LAS, not the sidecar.** A
  relabelled sidecar over a LAS whose false northing still says 53S
  verified 0 BLOCK, 0 WARN (no record). The oracle now reads every
  georeferenced LAS's own coordinate system (`las_georeferencing`: the
  GeoKeyDirectory - an EPSG code, or RealityScan's user-defined transverse
  Mercator - or a LAS 1.4 WKT) and compares it by value with the sidecar's
  (`las-crs-mismatch`, `las-crs-unverifiable`). The relabel judges its LAS
  before writing with the new false northing laid over it. Checked
  read-only on the probe: `a_las_t1_r0` (native 53N) still gives only
  `wrong-hemisphere`.
- **A by-parts set that lost a part verified clean** under its record;
  `relabel-missing` now BLOCKs a recorded file under what is verified that
  is gone (the tool's own "already" path refused it all along).
- **The tool's leftovers were a dead end.** A failed move left
  `<sidecar>.relabel-tmp` while the rollback said "Nothing was changed";
  the next relabel refused on it and `--undo` refused for want of a record.
  `_write_atomic` now removes its temporary on any failure, a leftover it
  cannot remove makes the result exit 1 naming it, and `--undo` removes the
  tool's own `*.rsInfo.relabel-tmp` / `hemisphere_relabel.json.relabel-tmp`
  with or without a record.
- **A file locked while planning** (a sidecar read, the LAS hash) escaped
  as a traceback, exit 1 - the CLI's "rollback failed, run --undo" - with
  no record; it is now a refusal, exit 2, naming the file.
- **No default reason.** The driver wrote NA167's decision into the record
  of any dive relabelled without `--relabel-reason`, and every record
  carried a sanction worded as that folder's own decision. The reason is
  now required, and the record's `sanction` says the decision sanctions
  the TOOL; why a folder was relabelled is its reason.

Proof re-run on a fresh copy of `<NA167>/_run/relabel_proof_2026-10-03/
cases` (57 files; the source's sha256 identical before and after): every
folder relabelled exit 0 with the flight log (15 files changed) and exit 4
without it; the oracle under epsg:32653 with the flight log 0 BLOCK, 1
WARN on all six, the LAS "carries a user-defined transverse Mercator
(central meridian 135.0, false northing 0.0) on EPSG:4326, the coordinate
system its sidecar names"; the relabelled sidecar over a header copy of
the unpatched LAS, no record: `las-crs-mismatch`, exit 2; 048/obj less
part 2: `relabel-missing`, exit 2; `publish_cesium.py --dry-run
--no-geoid` anchor lon 133.949580, lat 5.672014, the provenance in the
plan; `--undo` on all six: 57 of 57 files byte-identical to the source.

## 2026-10-03 [OWNER] Owner decisions of 2026-10-03: the relabel, the export sign-offs, the GUI exports, the GenerateModel fix, the align keys, and a conservative-accuracy policy

How established: the owner's answers to the ranked decision list of HANDOFF
2026-10-02, given in the session of 2026-10-03; the owner's words are quoted
where they were recorded. Each item below is now marked decided, with this
date, in the HANDOFF decision list.

1. **NA167 hemisphere: remedy (A)** ("Relabel"). Built and proven:
   `modules/hemisphere_relabel.py`, `export_deliverables.py --relabel-to`
   (the two 2026-10-03 [NA167 H2075] entries above).
2. **The export sign-offs: accepted as recommended.** Rotation 0/0/0, not
   the owner's -90/-90; UDIM off (TileType 0); the unwrap layer off; number
   format 2, accepted as Nira's Decimal 6 (trimmed) (the probe: 2 and 3 both
   write 6 decimals). The large-triangle thresholds stay the owner's 238
   (texture) / 400 (unwrap); Nira's 250 is declined. Wording only, no preset
   value changed: every preset header that said "awaiting owner sign-off"
   and `_gui_reference/manifest.xml` ("THE OWNER SIGN-OFFS, GIVEN
   2026-10-03") now say "owner sign-off 2026-10-03", as do rs-reference 03
   and 10 sec. 13.6, README and HANDOFF; `testing/test_export_presets.py`
   holds every file to that phrase and fails on "awaiting".
3. **The GUI exports still owed: yes, the owner will provide them.** Until
   each lands in `Metadata/_gui_reference/`, its preflight WARN stays.
4. **"implement generate-model fix"**: GenerateModel.bat's unwrap fallback,
   which could never succeed because the errors file is sticky (2026-10-02
   [PREFLIGHT] entry above; rs-reference 12 F-96 / O-32). Implemented this
   session as a separate change.
5. **The align keys: port AlignZone.bat's all-keys loop** to GrowZone.bat,
   CalibCellAlign.bat, NightGrow.bat (`:applyAlignKeys`) and
   AlignImagesFromFolder.bat, so `s235l` `s236l` `s237l` (camera prior
   X/Y/Z accuracy), `s251l`-`s253l` (control point) and `s254l` (defined
   distance) are applied, not left to whatever the instance holds (2026-10-02
   [PREFLIGHT] entry above, 28 of 35). Ported this session as a separate
   change.
6. **Policy, in the owner's words: "We always want to err on the side of
   conservative for accuracies with RealityScan."** Recorded in
   `docs/AGENT_OPERATIONS.md` (working practices) and rs-reference 07
   sec. 3.2 (03 sec. 4.4 points there). Conservative = a larger accuracy
   value, never a tighter one. What it implies, checked against the files on
   2026-10-03: `AlignmentParams.xml` sets camera-prior Z `s237l` = 0.5 m,
   tighter than the NA167 flight log's per-image 1.0 m (all 22,735 rows of
   `<NA167>/raw/nav/flight_log_53N.txt` carry 10 / 10 / 1.0 m) and 40x
   tighter than RealityScan's 20 m default (Help, tutorials/setkeyvaluetable);
   X/Y `s235l`/`s236l` = 5 m, tighter than RealityScan's 10 m and the log's
   10 m. They are candidates to loosen - the owner's call; the file is
   unchanged. `s254l` = 0.001 (default 0.10) is inert: no distance
   constraint has ever been defined here. Two [INFERRED] links limit what
   these values reach, neither isolated by a cell: the slot mapping (07
   sec. 4.3) and the precedence of the log's per-image accuracies over the
   global keys (07 sec. 2.6 caveat, sec. 6.2).
   **CORRECTED 2026-10-03 (review):** "Conservative = a larger accuracy
   value" above is an agent INTERPRETATION, not the owner's words; the
   owner named no direction. The policy in force is "apply the params
   file's accuracies, never an instance's leftovers" - see the entry
   "Review of the owner-decision changes" below; the direction is HANDOFF
   2026-10-03 decision 2.

Also decided the same day, for the NA167 deliverable (built this session as
separate work): "Overwrite. 16k now." - re-unwrap the deliverable meshes at
16K and save into `proc/NA167_H2075_10sept_smoothed_2026-09-30.rsproj` in
place; "Deliverable is smallest manifold mesh and reprojected" - per
component the smallest mesh, made manifold by the recipe's own manifold step
(`-closeHoles 10000` then `-cleanModel`), unwrapped at 16K, its texture
reprojected from `<comp>_HighPoly_Textured`. Open, the owner's question:
"check if we should be [using] density equalization and other settings when
simplifying - I never researched that."

Noted while checking item 6 [OPEN]: the same flight log carries per-image
orientation accuracies by camera - camlower 5 deg (4,776 rows), camupper
10 deg (4,672), zeuss 30 deg (13,287). 5 deg is tighter than the 15 deg of
the 2026-07-26 owner decision rs-reference 07 sec. 6.4 records ("5 deg
fragments, 15 deg gains"). Whether that decision still governs per-camera
values is not recorded; under this policy it is the owner's to look at.
Nothing was changed.

## 2026-10-03 [PREFLIGHT] GenerateModel.bat's unwrap fallback fixed: the rejection is moved aside first, and only 0x83000003 / 0x83000002 fall back

How established: the owner's decision of 2026-10-03 ("implement generate-model
fix", item 4 of the entry above), built and run under cmd with the REAL
`ErrorWriter.bat` and a stub RealityScan that records every call
(`testing/test_generate_model_fallback.py`, 19 tests); the integrator diffed
the script against its pre-fix copy.

- `[8/8]` is now `call :run -unwrap "%UnwrapSimplified%" || call
  :unwrapFallback || goto :fail`. `:unwrapFallback` is labels only, no
  `( )` block: a `)` in a params path would end a block early, and an
  `exit /b` inside one is rs-reference 12 F-63's trap. It falls back ONLY
  when `errors_<inst>.txt` exists, is not empty and EVERY line carries
  `result code 2197815299 ` (0x83000003) or `result code 2197815298 `
  (0x83000002) - two findstr passes, equal-length strings, errorlevel 2
  counted as a failure. It then MOVES the file to
  `expected_unwrap_<inst>.txt` (never deletes it - hard rule 4), refuses if
  the file is still there, prints the evidence into the run log and runs
  the 4 x 8K unwrap through `:run` with `|| exit /b 1`, so a fallback that
  fails too still ends in `:fail`. Any other code, a mixed file, or an empty
  or missing file (the unwrap was never delegated) stays where it is and
  fails the component.
- Nothing else in the recipe changed: the diff is the old 4-line block
  replaced by 4 comment lines plus the new call, and the inserted subroutine
  with its two refusal labels; every line CRLF.
- The same harness run over the ORIGINAL block reproduced the defect: on a
  0x83000003 rejection the fallback unwrap was delegated and the component
  still exited 1 without a save; it also fell back over an unrelated
  0x8200001F.
- `expected_unwrap_<inst>.txt` keeps only the latest rejection on that
  instance name; "Fallback unwrap done" in the run log names each component
  that used the fallback.
- [OPEN - owner] Never run on RealityScan. The live check is one rejected
  mesh (NA167 077) through `[8/8]`: does the same session run the
  MaxTexturesCount unwrap and the reprojection after a real 0x83000003
  (rs-reference 12 O-32)? [OPEN - owner] Whether 0x83000002 belongs on the
  list: its only standing as an unwrap rejection is
  `<NA167>/_run/model_sweep.py`'s ADAPTIVE_REJECT; the one 0x83000002 in the
  NA167 logs is `-calculateTexture` on 058 (model_sweep.log 2026-09-12), a
  step this fix does not tolerate. Narrowing to 0x83000003 is one string in
  the label and one in the test.

## 2026-10-03 [PREFLIGHT] Every align script now applies all of AlignmentParams.xml: the four filtered loops are AlignZone's

How established: the owner's decision of 2026-10-03 (item 5 of the entry
above), built by porting AlignZone.bat's loop; proven by
`testing/test_align_all_keys.py` (31 tests: byte identity with AlignZone's
loop, each loop cut from its shipped script and run by cmd.exe over a byte
copy of the shipped file against a recording stub, refusals, placement) and
again by the integrator with an independent harness of the same kind:
GrowZone.bat, CalibCellAlign.bat, NightGrow.bat (`:applyAlignKeys`, to
`%RS_TARGET%`) and AlignImagesFromFolder.bat each send the same 35 `-set`
pairs as AlignZone.bat, in file order, equal to
`flightlog_format.read_entries` - the seven `s235l` `s236l` `s237l` `s251l`
`s252l` `s253l` `s254l` included. Before: 28.

- Ported with the loop: AlignZone's `app*` refusal and its zero-settings
  stop (GrowZone and AlignImagesFromFolder had no zero check). Both stop
  before `-align` and before any save - GrowZone, CalibCellAlign and
  AlignImagesFromFolder through `:fail`, which quits the instance they
  booted; NightGrow returns 1 from the subroutine (both callers `|| goto
  :fail`) and never quits the attached GUI instance. AlignImagesFromFolder
  now checks the file exists before the boot and still ignores
  `RS_ALIGN_PARAMS`.
- `rs_preflight`: no WORKFLOWS row declares `set_list_keys`, so
  `params-partly-applied` is gone for these four, and `params-app-key` /
  `params-cmd-unreadable` now judge them with the full reader. `python -m
  modules.rs_preflight --check` on this machine, 2026-10-03: "Result: OK (0
  BLOCK, 0 FIXABLE, 0 FIXED, 12 WARN, 35 OK)", no partly-applied (the 12
  WARNs: GUI exports still owed, two legacy 4k presets, two `Obj` presets
  naming normal-layer keys, the missing ReconstructionParams.xml). The
  filtered reader stays modelled so a filter that comes back is a WARN; the
  loop census test refuses one in the tree.
- What it changes: grow, calibration-cell and night aligns now run with
  camera-prior X/Y/Z 5 / 5 / 0.5 m and `s254l` 0.001 instead of whatever the
  instance held. Swept `-set` values persist across instance restarts
  (rs-reference 07 sec. 2.6), so an instance that had run AlignZone may
  already have held them; never measured.
- [OPEN - owner] Under the owner's conservative-accuracy policy (item 6
  above) those camera-prior values are TIGHTER than RealityScan's defaults
  (and Z than the NA167 log's 1.0 m), and the port makes them reach more
  aligns; no value was changed. [OPEN] Whether `-set "s235l=5.0"` reaches
  sfmCameraPriorAccuracyX (rs-reference 03 sec. 4.4 has the probe).
  [OPEN - owner] Order: AlignZone imports the flight log AFTER the settings
  (owner sequence 2026-08-14); GrowZone, CalibCellAlign and
  AlignImagesFromFolder still import it before - unchanged.

## 2026-10-03 [HARNESS] NightGrow.bat's mode dispatch sends seedpass, mergefinal, addorphans and deletesecond into an inline copy of censuslight [OPEN - owner]

How found: reading NightGrow.bat during the align-keys port, 2026-10-03;
the integrator confirmed it against HEAD and `git log` (the duplicated
labels arrive in ef4a331, 2026-08-12). After `:applyPins` the dispatch
routes only saveonly, census, censuslight and delete2nd (to
`:censuslight`). Every other mode falls through into an inline duplicate of
the censuslight code: `-save` the scene, `-deselectAllImages`, `-exportXMP`,
a PowerShell harvest of `*.xmp` from %5/%6 into %4, then "NIGHTGROW OK
censuslight", exit 0. The routing for addorphans / seedpass / mergefinal
sits after the first `:delete2nd` label, which the fall-through never
reaches; `:deletesecond` and `:delete2nd` are each defined twice.
Consequence, read from the code and not run: seedpass and mergefinal never
reach `:applyAlignKeys`, `-align` or `-mergeComponents` and report success;
in seedpass %4 is the imagelist and %5 the params file, so the harvest
collects nothing and the poses `-exportXMP` writes beside the images stay
there (hard rule 0). `testing/run_workbench_night.py` would read those runs
as successes. Not fixed: a fix changes what night growth does to the
owner's GUI session, so it is the owner's call. The 2026-10-03 port lives in
`:applyAlignKeys` and is tested by calling it directly.

## 2026-10-03 [NA167 H2075] Topology of the deliverable meshes: every `_Smoothed_Textured` is manifold, 47 are not closed, and the recipe's manifold step can close 39 of them

How established: `modules/mesh_topology.py` (new 2026-10-03; reads every
face, definitions in its docstring) and, independently, a read-only census
script over all 61 `<comp>_Smoothed_Textured` OBJs in
`<NA167>/proc/exports_2026-10-01` (94.4 GB, 577,263,050 faces; scratch code,
not kept). The two agree where both were run: 048 (33 boundary edges in one
loop, Euler -39), 063 (closed, 1 component), 077 (13 edges, one loop), 106
(closed, 2 components).

- All 61: 0 non-manifold edges, 0 non-manifold vertices, 0 degenerate or
  duplicate faces, 0 inconsistently oriented edges - MANIFOLD everywhere.
- 39 components have exactly one hole of 10-112 edges (and 101 one more of
  3): the holes the smooth pass's `-selectLargeTrianglesRel 400` +
  `-removeSelectedTriangles` opened (`<NA167>/_run/smooth_pass.py` step 1;
  the triangle counts removed per component, estimated from the model
  sizes, track the hole sizes). 8 components (050 052 053 057 058 059 097
  101) have one open outer rim of 12,575-40,893 edges; 14 have no boundary.
- 12 components carry small separate closed pieces, 1,742 faces in all.
- So `-closeHoles 10000` then `-cleanModel` (the owner's manifold step for
  the 16K deliverable) should close the 39 holes; it cannot close the 8 rims
  (more than 10000 edges) and should not - a lid on a seafloor border is
  fabricated geometry. Expected: manifold everywhere, watertight in 53
  components. The small closed pieces are manifold; neither command is
  documented to remove them (the recipe's `-selectLargestModelComponent`
  filter would). [OPEN - owner] whether "manifold" means watertight for the
  8 rim components, and whether to drop the small pieces.
- 048 by parts (probe d_obj_parts_t2, RealityScan's 11-part OBJ of the
  19,127,244-face mesh): each seam vertex is written as its own record in
  both parts, sometimes as two coincident records joined by a zero-length
  edge, so welding by coordinates alone over-merges (30 vertices; 20
  degenerate faces, 13 non-manifold edges). Welded by matched boundary
  edges the set is the binary PLY's model (a_ply_t0_r0: closed, manifold,
  264 components) except at two seam vertices written about 1.2 mm and
  0.5 mm apart in their two parts (part 1 v198533 / part 10 v2271557, part
  6 v674717 / part 8 v1215739): 8 open edges in two loops of 4 in a
  by-parts deliverable. [OPEN] worth a probe, or writer behaviour to accept.
  **SUPERSEDED 2026-10-03 (review):** that MANIFOLD verdict was not a
  proof - a face lying on another part was invisible to it. The set now
  reads NOT JUDGED (2 coordinates parts 6 and 10 share with no seam), and
  the ONE-file OBJ of the same model is MANIFOLD and watertight: see
  "Review of the owner-decision changes" below.
- Cost: ~5 s for the 3.5 M-face 048 OBJ (0.5 GB peak); ~110 s and 2.6 GB
  for 70 M triangles. `export_oracle --topology` uses it; off by default.

## 2026-10-03 [NA167 H2075] The 16K deliverable driver (`_run/unwrap16k.py`) is built and dry-run, not run; what the sweep logs say about `-closeHoles` / `-cleanModel`

How established: the driver was written for the owner's "Overwrite. 16k
now." and "Deliverable is smallest manifold mesh and reprojected"; its
`--dry-run` (reads files and the process list only) said READY on
2026-10-03: the three presets exist and say AdaptiveTexelSize 16384 /
MaxTexturesCount 4 x 8192 / large-triangle threshold 400, the gate in
attach mode with them is 0 BLOCK, and the saved project holds
`_Smoothed_Textured` and `_HighPoly_Textured` in all 61 components.
RealityScan was not launched.

- Per component: verified selects; `-closeHoles 10000` (the copy renamed
  `<c>_D16_Holes`) then `-cleanModel` (`<c>_D16_Manifold`); `-unwrap` 16K
  with the 4 x 8K fallback on 0x83000003 / 0x83000002 (each step moves the
  errors file aside first, so the fallback can pass - F-96);
  `-reprojectTexture <c>_HighPoly_Textured`; renamed `<c>_Deliverable_16k`;
  verified deletes of its own `_D16_*` only; the source's triangle count
  re-proven. Saves IN PLACE to
  `proc/NA167_H2075_10sept_smoothed_2026-09-30.rsproj` every 3 components,
  each read back from disk against the pre-run model inventory; the project
  graph is copied to `_run/backup` before the first save.
- `-closeHoles` and `-cleanModel` each CREATE a model [INFERRED]: in
  `<NA167>/_run/model_sweep.log` every 4-pass component run left exactly 6
  unnamed models (27 runs, from 2026-09-11) and every 7-pass one 9 (37 runs,
  from 2026-09-21) - passes + 2, one per remove + clean pair and per close +
  clean pair; had either command of a pair edited in place, the pair would
  leave none. The driver still proves it per component (the selection after
  `-closeHoles` must not be the source; the source keeps its triangle
  count) and stops without saving otherwise.
  **AMENDED 2026-10-03 (review):** those counts come from meshes WITH holes;
  what `-closeHoles` does on the 14 closed sources is unsettled, and the
  driver now handles it (already closed -> `-duplicateSelectedModel`) - see
  "Review of the owner-decision changes" below.
- 058 is not parked: `retry_058_smooth.py` delivered its `_Smoothed_Textured`
  and saved the project on 2026-09-30 21:06 (`_run/retry_058_smooth.log`).
- State files are not run records: `retry_058_smooth.py` rewrote
  `smooth_pass_state.json` at 2026-09-30 21:06:15 (it reads "starting", done
  []) and `fix_098.py` rewrote `model_sweep_state.json` at 03:17:22 the same
  day, both through the drivers' own save helpers. Read the logs. The 16K
  driver writes only `unwrap16k_state.json` and points `model_sweep.STATE`
  at a shadow file.
- What it starts from is the topology entry above: expect 53 closed
  deliverables and 8 with one open rim.

## 2026-10-03 [OWNER] Density equalization and the other simplify settings: keep them (the owner's question, researched)

How established: read-only research on 2026-10-03,
`<NA167>/_run/simplify_research_2026-10-03.md` (Help, binary strings, the
registry read-only, measurements on existing 048 exports); the integrator
re-checked the presets. `simplEqualizeDensity` is `true` in all six repo
simplify presets and in the owner's GUI export
(`Metadata/_gui_reference/simplify_Relative.xml`). The Help names its
benefit (no density seams between the parts of a multi-part model) and time
as the only cost [OFFICIAL: tools/simplify]; every NA167 model is
multi-part (048: 11 raw parts, 5 in the deliverable; raw part densities
differ 35x, the deliverable's 2.4x). Recommendation: keep every simplify
value (`simplEqualizeDensity` true, `simplPreserveParts` 2, border style 1,
min edge 0.0, reprojection off, relative 80 % passes); never "Create a
singleton". On 048 the centimetre-scale error is in 3,810 hole-fill-size
triangles (0.11 % of faces, 17.8 % of area), not in anything a simplify
setting controls. [OPEN] the report's one-session, no-save A/B on 048
(equalization off, border 0, one absolute pass), decision rules fixed in
advance; the two ordinals (border style, part merging) by a GUI export.
Whether equalization itself evened 048's density is [INFERRED] until then.

## 2026-10-03 [HARNESS] Integration of the five owner-decision changes: the seams checked

How established: one integrator pass after the five parallel changes had
landed, read-only except for docs. Checked, each by its own command: the
GenerateModel.bat diff against its pre-fix copy (fallback only); the four
align loops against AlignZone's under cmd (35 of 35, above); `rs_preflight
--check` (0 BLOCK, no params-partly-applied); no preset, manifest, test or
owned doc still calls a signed-off deviation "awaiting" or "still owed"
(docs/ARCHITECTURE.md quoted the old manifest heading - fixed; rs-reference
09 ~1114 / ~2315 still do, outside the pass); `export_oracle.verify_dir`'s
`topology` is keyword-only and off by default, and with it off nothing
differs (no finding added, the message suffix empty), so every caller is
unchanged; `<NA167>/_run/unwrap16k.py` py_compiles and `--dry-run` says
READY without writing a file; every `.bat` CRLF with no bare LF; one full
suite run green (count in CONTRIBUTING.md). Nothing launched RealityScan.

## 2026-10-03 [HARNESS] Review of the owner-decision changes: a by-parts set can no longer pass a face lying on another part; unwrap16k handles closed meshes, repeated unwraps and its own record; the accuracy policy is quoted, not interpreted

How established: a review pass over the step above found five defects; each
was refuted first, then fixed with a check that fails without the fix. Read
only on NA167 data; RealityScan was never launched (the driver's proof is a
scratch harness over a simulated scene, below).

- **By-parts sets passed a face lying on another part [VERIFIED].** A part
  holding one more copy of a cube face, a fin on a cube edge, or a whole
  second cube shares no BOUNDARY edge with the part it lies on (that
  surface's vertices are inside their own part), so the edge weld left it
  floating: the set read MANIFOLD, CLI exit 0, export_oracle INFO only,
  while one file of the same faces reads NOT MANIFOLD. Reproduced with the
  module; over 80 random damaged tori dealt into 2-5 parts the old code
  passed 3 (seeds 12, 20, 25) against a failing one-file reading.
- **Welding by coordinates is wrong on real data [VERIFIED].** The ONE-file
  OBJ of the 048 model (probe `b_obj_t2_parts_whole`: MANIFOLD, watertight,
  9,564,104 vertices, 28,690,866 edges, 264 components) holds 81 pairs of
  DISTINCT vertex records at one printed position. Welding the 11-part set
  wherever two parts each hold a coordinate once (the review's first
  suggestion, tried) gave 2 non-manifold edges of 4 faces that file does not
  have. What ships instead (`modules/mesh_topology.py`, fail closed): every
  record's coordinates are read, and a coordinate held by two parts that no
  weld joins is UNRESOLVED; one such coordinate makes the set NOT JUDGED -
  CLI NOT CHECKED, exit 4; `export_oracle --topology` BLOCK
  `topology-unchecked`. Defects the edges do weld stay NOT MANIFOLD (exit 2).
  Tests: `test_mesh_topology.py` (the review's three cases, two separate
  vertices printed alike, a crowded coordinate, the 80-set property, the
  reader), `test_export_oracle.py` (the BLOCK).
- **The 048 by-parts set is NOT JUDGED [VERIFIED, 54 s].** 2 unresolved
  coordinates, each one interior record of part 6 and one of part 10
  (`0000006.obj:167330` / `0000010.obj:2271039`, `:632718` / `:2271050`);
  the one-file twin holds two distinct vertices at each (8 + 4 and 6 + 4
  faces). 51 records lie inside one part at a coordinate another part holds,
  all but those explained by seams. Also from the twin: the model is
  WATERTIGHT - the by-parts "8 open edges in two loops of 4" are the two
  seam vertices RealityScan writes millimetres apart in their two parts,
  not holes. Consequence: a by-parts export cannot prove a deliverable
  manifold; judge the ONE-file OBJ (e.g.
  `ModelExportParamsObj_MetricShifted.xml`, `MvsMeshExportByParts` false).
  ExportDeliverables writes only the Nira by-parts OBJ today.
- **unwrap16k.py on a mesh with no hole [OPEN - RealityScan behaviour].**
  14 of 61 sources are closed, and what `-closeHoles 10000` does then is in
  no Help page or log. The driver used to fail all 14 ("made no new model")
  or, on an empty selection, stop the whole run with exit 8 and no save.
  Now: an empty selection first re-proves the source (gone or changed is
  still exit 8); the SelectedComponent report's "Number of models" before
  and after says whether a model was made; none made = ALREADY CLOSED, the
  source is copied with `-duplicateSelectedModel` ("Duplicate the selected
  model, including textures", Help appbasics/allcommands; first use in this
  repo, so proven: a new selection with the source's triangle count); a
  model made but not selected fails the component and is left (a default
  name can match the owner's strays). `-cleanModel` still never runs on a
  pre-existing model. The pilot launch `--components 063 048` shows which
  case RealityScan takes.
- **unwrap16k.py on an unwrap that repeats the inherited one [OPEN - never
  observed].** The smooth pass unwrapped with the 8K adaptive preset, which
  differs from the 16K one only in `unwrapMaxTexResolution`; 20 of 61
  smoothed components have ONE page (`smooth_pass.log`), so a correct 16K
  unwrap of an unchanged closed mesh can print the very report the copy
  inherited, and the driver failed it every launch. Now an identical report
  passes only when it is EXPECTED (inherited pages below 8192 for the 16K
  preset, or the fallback re-running the inherited style) AND
  `results_<inst>.log` gained an UNWRAP_MODEL completion (process
  20737-20741 [OFFICIAL: tutorials/processids], result 0 or 1) during that
  `-unwrap`. That id has never been seen in this repo's logs; if it never
  appears, those components fail as before.
- **unwrap16k.py's state file listed unsaved components as delivered
  [VERIFIED].** `restart()` checked the restart limit before taking the
  unsaved components out of `"done"`, and no stop path took them out at all.
  Now `"unsaved"` lives in the state file; a confirmed save clears it; every
  stop (Stop, preflight refusal, FATAL) moves those records to
  `"lost_unsaved"` with the reason (a stop raised by a save says the file may
  or may not hold them). Scratch harness (run_decimate.Rs subclassed, a
  simulated scene; 12 scenarios, original vs fixed): in every fixed run
  `"done"` equals the deliverables the saved project holds; the original
  listed 048/049 as done on a restart-limit stop whose project held neither.
  Guards unchanged: an in-place edit of a source is still exit 8 with no
  save; an identical unwrap without the log line, or on 8192 pages, still
  fails.
- **The "conservative accuracies" policy is quoted, not interpreted.** The
  owner's sentence was the reply to "Port AlignZone's loop?" and names no
  direction. In force: every align applies the params file's accuracies,
  never an instance's leftovers (what the port does). "A larger value,
  never a tighter one" is an agent interpretation awaiting HANDOFF
  2026-10-03 decision 2. Corrected in `docs/AGENT_OPERATIONS.md`,
  rs-reference 07 sec. 3.2 and 03 (sec. 4.4 note, sec. 13 table and note),
  README; item 6 of the [OWNER] entry above carries a CORRECTED marker.

## 2026-10-03 [NA167 H2075] 16K deliverable pilot: -closeHoles always makes a new, untextured model; adaptive 16K packs 7 x 8K pages into 2

`<NA167>/_run/unwrap16k.py --components 063 048`, 16:34-16:46, saved in place and read back
(253 models, every pre-existing one present). From its log:

- `-closeHoles 10000` CREATED a new model on BOTH meshes - on 048 (one 33-edge hole, 3,480,635
  -> 3,480,666 triangles: 31 fill triangles) and on 063, which has no boundary at all (33,346 ->
  33,346). So the driver's `-duplicateSelectedModel` path for a closed mesh was not needed here.
- The copy carries NO texture and no unwrap (`textured=False, unwrap style None, 0 textures`):
  the manifold step yields clean geometry and the unwrap/reprojection that follow are the only
  source of the deliverable's texture.
- 048: AdaptiveTexelSize unwrap at max 16384 took ~18 s; `-reprojectTexture` from
  `_HighPoly_Textured` ~3.6 min; result **2 pages of 16384 x 16384** where the 8K smoothed model
  had 7 pages of 8K - fewer materials for Nira and Unreal Nanite (64-slot limit), same texel
  density (the adaptive texel size, not the page cap, sets it). 063: 1 page of 1024 x 1024 -
  small components get small pages (the 8K run did too).
- In-place save of the 1.1 TB smoothed project: 4.7 min.

## 2026-10-03 [HARNESS] NightGrow.bat archived: an AI-written one-night campaign script that nothing in production called, broken since 2026-08-12

How established: the owner's answer of 2026-10-03 to HANDOFF 2026-10-03
decision 3 ("Should I fix NightGrow? WTF is this. If orphaned code or AI
one-off run/patch, remove."), then evidence before any move: `git log
--follow` on both files, a grep of the whole checkout and of `<NA167>/_run`
for every name, every `run_attach_script` call site, and the night entries
of this file. RealityScan was not launched.

- What it was. `NightGrow.bat` and `testing/run_workbench_night.py` arrived
  together in 0c99eef (2026-08-11 21:36, "Overnight workbench seed-growth
  campaign (attach-only, GUI-safe)", co-authored by an AI agent) and were
  last committed 2026-08-12 (3c26139 01:33, 1e5f3ce 02:21): eight commits
  in five hours, ONE night's campaign on `M:\ON2026_run2` (hardcoded)
  against the GUI instance RSGUI, then a headless twin. That night's own
  result (`[ON2026] 2026-08-12` near the top of this file) retired the
  delete-reimport-save sequence the script existed for. Since then only
  uncommitted AI ports touched it: the pins and gate (2026-10-02) and
  `:applyAlignKeys` (2026-10-03). `testing/yellow_filter.py` (same commit)
  was run only by the driver; `testing/results/yellow_sample600*.csv` are
  its calibration samples, cited only by it.
- Callers. `run_workbench_night.py` was the only one; the only other
  `run_attach_script` call is `finish_model.py` (ModelToFinal.bat). No
  reference in `main.py`, the drivers, `wildscan/`, `.agent/skills/` or
  `<NA167>/_run` (past agents' result digests only). `M:` is not mounted on
  this machine and no night marker or log is here. HANDOFF never described
  the campaign; docs/AGENT_NATIVE_ROADMAP.md (2026-09-03) had already listed
  both files and yellow_filter.py for archive.
- The defect, re-read in the archived copy, is as the 2026-10-03 [HARNESS]
  entry above says: after `:applyPins` the dispatch routes saveonly, census,
  censuslight and delete2nd (that one to `:censuslight`) and then falls into
  an inline censuslight copy; the addorphans / seedpass / mergefinal routing
  sits under the first `:delete2nd`, which nothing reaches.
- **The defect confounds that night's own findings [INFERRED, high].**
  `git show <commit>:<script>` for all five commits: before ef4a331
  (2026-08-12 00:03) no delete could run - component names were refused by
  `assert_bat_safe` (ef4a331's message); from ef4a331 on, `delete2nd` went
  to `:censuslight` (and its body read the name from %4, which the driver
  never passed - it used `RS_NG_COMPNAME`), and NO version ever routed
  `deletesecond` (added 5d27002) or reached addorphans / seedpass /
  mergefinal. So every delete, add, align and merge the driver issued that
  night ran save + `-exportXMP` + harvest and printed `NIGHTGROW OK
  censuslight`. That is exactly what `[ON2026] 2026-08-12 - delegated
  COMPONENT ops silently no-op` measured ("three post-delete censuses
  byte-identical to baseline", the preamble theory "REFUTED"), what
  5d27002 / 3c26139 call "silent no-op", and what 473f0ff calls "Adds and
  aligns also silently no-op on the GUI instance" (a "2.7-min 'align'" of
  5,012 fresh images). The entry's RS2 UPDATE ran the same block if it went
  through the driver, which 473f0ff had just pointed at RS2; no version of
  NightGrow.bat ever read `RS_NG_COMPNAME`. Not proven: the night's logs
  are on `M:`, not mounted here, so which file version each call read is
  not on record.
  Until a direct test (one delegated `-selectMaximalComponent`,
  `-deleteSelectedComponent`, `-save`, reload, census - outside NightGrow),
  read that entry's "component deletion does not persist through -save"
  and its PRODUCTION RULE as UNPROVEN, not as RealityScan behaviour; the
  same goes for the analogy to it in `[NA168] (2026-08-31)` ("Same shape as
  CLI component deletion does not persist"). [OPEN - owner] whether to mark
  that entry.
- Done (plain file moves, no git command): `NightGrow.bat` ->
  `archive/legacy_scripts/` with a `:: ARCHIVED 2026-10-03` header (CRLF;
  the body byte-identical); `run_workbench_night.py` and `yellow_filter.py`
  -> `archive/campaign_drivers/` byte-identical, the two CSVs into its
  `results/`; a README row in each. Removed: the `rs_preflight.WORKFLOWS`
  row (`attach_pins` - ModelToFinal.bat is now the one attach script) and
  every test case that drove the script (`test_align_all_keys.py` 31 -> 24;
  the cmd-emulation case, loop-census entry and passed-file branch in
  `test_rs_preflight.py`; `ATTACH` in `test_bat_preflight_gate.py`).
  Added: `test_rs_preflight` holds the script out of Scripts and out of the
  table and the two drivers out of testing/; `test_agent_hooks` proves the
  launch guard still refuses the archived copy. `rs_preflight --check`
  after: OK, 0 BLOCK, 12 WARN, 35 OK (unchanged).
- Kept on purpose: the guard's `nightgrow` name
  (`.agent/hooks/guard_rs_launch.py`, not edited) - outside
  `RS_CLI/Scripts` its catch-all cannot see the archived copy; and
  `rs_preflight`'s check of a set-list file a CALLER passes, judged by the
  reader of the script it is passed to - no shipped script takes one now,
  but without it one that came back would pass unread (its test now uses a
  synthetic `Passed.bat` row).
- [OPEN - owner] Other one-offs, NOT moved (caller; last commit; advice):
  `GuiWorkbench.bat` (none, a WORKFLOWS row only; 0c99eef 2026-08-11, owner
  directive 2026-08-10; archive). `CalibCellAlign.bat` + `run_calib_ladder.py`
  (the ladder via RS_ALIGN_SCRIPT, the ladder none; 2026-08-08, `M:\` paths;
  archive together). The seven `ProbeCalibGroups*` / `ProbeExportSettings` /
  `ProbeFlightlog5-6.bat` (none; 2026-08-08; answers in `[ON2026] 2026-08-08
  calibration-CLI probe results`; archive like the 2026-08-07 probes).
  `AlignImagesFromFolder.bat` + `run_zone9_tests.py` + `run_tests.bat` +
  `preprocess_variants.py` (one chain, nothing else calls it; 2026-07-21..24,
  `M:\NA173_H2103a`; archive as a set). `run_on2026_run3/union/wreck.py`
  (none; 2026-08-28 / 08-10 / 08-08; archive). `run_on2026_run2.py`
  (`test_feature_merge.py` imports its `stage_features`; 2026-08-27; archive
  after that test moves). `probe_cesium_depth.py` (none; 2026-08-31; uploads
  to the owner's ion account; settled; archive). `ComputeModel.bat`
  (run_on2026_run2/union, and `test_bat_preflight_gate`'s real-cmd
  `:applyReconstruction` tests; 2026-08-10; keep until those tests use
  GenerateModel). `FlushCache.bat` (hand-run, FINDINGS `[ON2026]
  2026-08-09`; 2026-08-09; keep, knowing it once left 88 GB - see "Recovery"
  above). `Scripts/GenerateModel.bat.before-7pass-adaptive` (untracked
  backup of 2026-09-23, also in `<NA167>/_run/preflight_work/
  baseline_2026-10-02`; remove from Scripts once the 7-pass recipe is
  committed). Live, keep: SaveProjectCopy.bat, ProbeExportFrames.bat +
  probe_export_frames.py, testing/scale_oracle.py (the shim merge_zones
  prints).

## 2026-10-03 [OWNER] Prior accuracies loosened: no accuracy this pipeline hands RealityScan is tighter than the evidence or an owner decision

How established: the owner's answer of 2026-10-03 to HANDOFF 2026-10-03
decision 2 ("Should I loosen the prior accuracies? Yes"), read under the
owner's policy "We always want to err on the side of conservative for
accuracies with RealityScan" (2026-10-03 [OWNER] decisions entry, item 6):
conservative = a LARGER value, and a stated accuracy is never TIGHTER than
the evidence supports or an owner decision. An evidence table of every
accuracy the pipeline states was built first - from the code, the Help
(tutorials/setkeyvaluetable, appbasics/camerasettings_priors, read-only), a
read of all 22,735 rows of
`<NA167>/raw/nav/flight_log_53N.txt`, and a grep of FINDINGS / HANDOFF /
docs for owner decisions. RealityScan was not launched; NA167 is already
aligned and nothing of it was touched.

Evidence table (before -> after; "writers" = the per-image flight-log
writers, `georeference_images.PRIOR_ACCURACY_DEFAULTS` / `MOUNTS` /
`ASSUMED_MOUNT_DEFAULTS`, shared by geoall.py, mirrored by cameras.json):

| Accuracy | Set in | Default (Help) | Writers, per image | NA167 log | Was | Now |
|---|---|---|---|---|---|---|
| camera prior X / Y (`s235l`/`s236l`) | AlignmentParams.xml | 10 / 10 m | 10 m | 10 m | 5.0 | 10.0 |
| camera prior Z (`s237l`) | AlignmentParams.xml | 20 m | 1.0 m | 1.0 m | 0.5 | 20.0 |
| yaw / roll | AlignmentParams.xml | 10 deg | 15 deg | 5 / 10 / 30 | 10.0 | 15.0 |
| pitch | AlignmentParams.xml | 10 deg | 15, zeuss 30, unmeasured mount 30 | 5 / 10 / 30 | 10.0 | 30.0 |
| control point X/Y/Z (`s251l`-`s253l`) | AlignmentParams.xml | 0.05 / 0.05 / 0.10 | - | - | same | unchanged |
| defined distance (`s254l`) | AlignmentParams.xml | 0.10 | - | - | 0.001 | 0.1 |
| CP image measurement | AlignmentParams.xml | 2.0 px | - | - | 4.0 | unchanged |
| pitch, legacy camupper / cammid / camlower | MOUNTS, cameras.json | - | 10 / 10 / 5 | - | - | 15 / 15 / 15 |

Not accuracies, unchanged: `sfmCameraPriorWeight` / `...WeightOrientation`
10 (hardness, never A/B'd). No accuracy in `modules/flight_logs.py` (frame
and zone only), `modules/prior_groups.py` (groups only) or
`camera_registry.py` (loads cameras.json). The NA167 log's YPR columns (all
three at the camera's value, camlower/camupper resolved by FOLDER with the
legacy tilts) are an earlier writer's (file dated 2026-01-27): the current
writers resolve its C###C / U###C names to wca_cinema / wca_upper at 15 deg.

- **The globals: each is the LARGER of RealityScan's default for its slot
  and the loosest per-image value the writers state.** The per-image
  accuracies are the ones in force for every row that states them (the
  Help's accuracy source: global settings, or custom values per input; the
  import sets them per image [INFERRED, rs-reference 07 sec. 2.6]; the bow
  2x2 moved components and scale by changing only the log's accuracy columns
  while the globals were filtered out of every cell [INFERRED from that
  cell]), so a global reaches only a row that states none. Then no such row
  is claimed tighter than RealityScan claims with no params file, nor
  tighter than its own camera's row.
- **Z = 20 m, the default, not the writers' 1.0 m** (the brief allowed
  either): 1.0 would change nothing for the rows that carry 1.0; for a row
  that states nothing the 1.0 m evidence is about ROV-nav rows, not that
  row; 20 is never tighter than a run that raises the altitude knob. Cost:
  if the per-image precedence ever proved wrong, every image would get an
  untested Z 20x looser than the proven 1.0 m.
- **Pitch = 30 deg**: the loosest pitch any writer states (zeuss MOUNTS; the
  assumed mount); yaw and roll 15 on every row.
- **The writers: the 2026-07-26 owner decision governs** ("apply
  orientation priors at alignment ... staying conservative on the claimed
  accuracy", 15 deg yaw/pitch/roll in force; rs-reference 07 sec. 6.4; the
  test plan: "import orientation at 15 deg, do NOT tighten" until the mounts
  are ground-truthed). Verified it exists and what it says: its text names
  15 for P/C pitch and all yaw/roll, and commit 073482a (the same evening)
  kept the legacy chain's camupper/cammid 10, camlower 5 (from 2025) - the
  legacy rows were not addressed. No legacy mount was ever ground-truthed,
  and PD-0/PD-0b measured 3-5 deg fragmenting and 15 gaining on the Port and
  Cinema bodies cammid and camlower name. So all three legacy rows, not only
  camlower (the note closing the 2026-10-03 [OWNER] decisions entry), were
  below the decision: now 15 in `MOUNTS` and `cameras.json`; tilts
  unchanged. They reach only `camupper*` / `cammid*` / `camlower*`
  filenames (legacy cruises such as NA173), not NA167's C###C / U###C names.
  **CORRECTED 2026-10-03 (review, same evening): reverted to 10 / 10 / 5,
  pending the owner.** By this bullet's own reading the 2026-07-26 decision
  did not address the legacy rows, and the owner's answer was to the main
  session's point 3, which named the alignment file's camera-prior
  accuracies only - so under the policy's own point 3 (AGENT_OPERATIONS:
  no owner decision covers it -> list it, change nothing) the writer change
  was out of scope. HANDOFF 2026-10-03 decision 9 now asks it, with 15 as
  the recommendation; see the review-fix entry below.
- Every changed value carries its reason in an XML comment above its row
  (no double quote, no double hyphen: cmd reads the file); the file keeps
  its 35 keys in order, `flightlog_format.read_entries` and
  `rs_preflight.cmd_set_list` agree (35 pairs) and the gate's loop check
  finds nothing. Tests: `testing/test_alignment_accuracies.py` (new: the
  policy values; no global below its default or below the loosest writer
  value; every row `geoall.generate_flight_log` writes for 13 filename
  families bounded by the globals; no writer orientation below 15; the
  legacy 15 in both writers; the round trip; comments cmd-safe, CRLF) fails
  against the old file (checked: all six slot-vs-writer cases, four
  slot-vs-default, the geoall rows); `testing/test_rig_mounts.py`
  re-pinned.
- What it changes: FUTURE aligns only, and only where a global is reached;
  swept `-set` values persist in an instance until its next align replays
  the file (rs-reference 07 sec. 2.6).
- [OPEN - owner] Tighter than the evidence, no owner decision, NOT changed:
  `poses2flightlog.py --position-accuracy` defaults to 1.0 m for the refined
  rows' X/Y/Alt (X/Y 10x tighter than the writers' 10 m, and 1 m XY was the
  bow 2x2's fragmenting arm - but a refined row is a solve-derived position,
  another evidence class, never measured); the writers' knobs
  (`--pos-accuracy`, `--alt-accuracy`, `--orientation-accuracy`,
  `--assumed-pitch-accuracy` and the module's `--g_*`) accept any value, so
  a run can state accuracies tighter than any evidence without a refusal;
  the ON2026 VOYIS rig's 0.02 m / 10 deg (`cameras.json` rigs, data only, a
  later owner-authorized A/B) is below the 15 deg floor by design. [OPEN]
  the slot mapping of the `s2NNl` ids (rs-reference 03 sec. 4.4 probe) and
  the per-image precedence are still not isolated by a cell.

## 2026-10-03 [NA167 H2075] Duplicate components: 13 pairs are two solves of one image set, and a `.rsalign` holds its image list after all

How established: the owner's answer of 2026-10-03 ("Should I check the possible duplicate
components? Yes."; the topology census had flagged 050/058, 053/059 and 097/101 for
near-identical rim extents and triangle counts). A read-only check of all 1,830 pairs of the
61 components, `<NA167>/_run/duplicate_components_2026-10-03.md` (the report: tables, keep
list, file layouts, appendices). RealityScan was not launched; nothing under `proc/`, the
project or the registry was written. The integrator re-read the image lists of 050/058 and
097/101 independently (below).

- **13 exact duplicates [VERIFIED].** Both members hold the identical image list (Jaccard
  1.000 by path): 050/058 (1,259 images), 053/059 (823), 066/102 (171), 079/087 (551), 080/091
  (245), 081/093 (427), 083/108 (786), 094/107 (335), 095/100 (54), 096/106 (1,599), 097/101
  (760), 098/104 (119), 099/105 (50). All zone_3/zone_4 imagery. 26 of the 61 components cover
  13 image sets; the 61 hold 48 distinct sets.
- **They are two solves, not one file twice [VERIFIED].** Different header GUIDs (= each
  export's `componentId`), sizes, tie-point counts (0.4-12 % apart in 11 pairs; 4.5x for
  053/059 and 2.1x for 096/106, unexplained) and meshes; both members of a pair sit in one
  frame (origins 0.2-1.2 m apart, rotations within 4e-7), except 081/093 (23 m: 081's model
  spans 192 x 306 x 171 m, far-field outliers).
- **Near-duplicate cluster 055 / 090 / 103.** 055 (zone_1 zeuss) and 090 (zone_3 zeuss) share
  155 photos through byte-identical zone-folder copies of the same files; 103's 78 input paths
  are all in 090. One hover spot of about 1 x 1 m.
- 34 more pairs share an area but no photo (mostly camlower vs camupper): overlapping
  coverage, not duplicates.
- **How they arose [INFERRED; the source project is deleted].** One export (2026-02-06,
  `proc/alignments/Component__export_summary.txt`, 109 components, "Version Range (1) to (7)")
  wrote EVERY component of the source project (`batch_alignment.rcproj`, named by the
  2026-09-10 charter), not only the last alignment's; that project held the zone_3/zone_4
  imagery solved at least twice. The overlapping batching zones (3,791 photos in two folders,
  byte-identical) explain 055/090. Which member is the later solve cannot be read from the
  files.
- **A `.rsalign`'s image list IS readable [VERIFIED on these 61 files; layout
  UNDOCUMENTED].** The u64 at file offset 0x100 is the offset of a `TBRE` block: +0x24 u32 n,
  then from +0x30 n x (u32 character count, UTF-16LE path relative to the export folder) - which
  is why an ASCII search finds no image name. Component_58's list holds 1,259 paths, equal to
  RealityScan's own Selected Component Report ("registered images 1259 / 12839",
  `_run/agent_history/_comp_a_112157.html`); the union of the 61 lists equals the project's
  12,839 inputs. The integrator's own read, 2026-10-03: magic `TBSM`, version 0x13 in all four
  files read, `TBRE` at the 0x100 offset; 050 and 058 each 1,259 paths, equal as sets; 097 and
  101 each 760, equal; 050 and 097 share none; four distinct GUIDs. The tie-point count is also
  readable (a u64 in the raw-deflate payload from 0x146; matched the 058 report's "Points'
  count 5261668") - the investigator's decoding; the integrator re-read only the report's two
  numbers (1259 / 12839 and 5261668). This corrects "opaque, no readable camera
  list" in rs-reference 08 sec. 1.5 / 3.1, 02, 05, 07 sec. 9.4 and 11 sec. 8.4 (each now
  carries a CORRECTED note) and "Membership cannot be recovered from the .rsalign ... 0
  occurrences of '.jpg'" in `NA165 H2063 extraction start (2026-08-31)` above (an ASCII search
  cannot see UTF-16 text; that entry is left as written). Other `TBSM` versions are unchecked;
  it lists paths, not poses, so the pose census stays the registration oracle.
- **Recommendation, nothing changed on disk:** publish only the kept member of each pair -
  provisional keep list 058, 053*, 102, 079, 091, 093, 108, 094, 095, 106*, 097, 104, 099, plus
  055 for the cluster (look at 090's wider model first); the two starred picks rest on the
  unexplained tie-point ratios. `publish_nira.py` / `publish_cesium.py` work per component, so
  they can skip the rest; a clean set can come later from `export_deliverables.py --names <kept
  list>` into an EMPTY folder. Do NOT delete the others: the source project is gone, so each
  `.rsalign` is the only copy of its solve, and a pair of independent solves is a free
  repeatability measure. Removal would be destructive (per-instance owner approval).
- [OPEN - owner] (A) exclude the 13 non-kept members and 090/103 from publication only
  (recommended), (B) keep them as alternates, or (C) remove them. [OPEN] Before the picks are
  final, after the live run: RealityScan's Selected Component Report (registered images,
  mean/median reprojection) for both members of every pair, and both members' rows in
  `topology_16k.json`. Side observations, not investigated: 053/059 register 373 photos twice
  and 096/106 347 (once from each zone copy); 082's `_HighPoly_Raw` LAS spans about 2 cm
  (mis-scaled?); 084 is a 128-face model.

## 2026-10-03 [OWNER] Simplify A/B (owner answer 3): evaluated, built and dry-run; it launches only after the 16K export

How established: the owner's answer of 2026-10-03 ("Should I run the simplify A/B after the
export? Evaluate testing requirements and goals and proceed."). The evaluation and the
pre-registered rules are the docstring of `<NA167>/_run/simplify_ab.py` (with
`simplify_ab_metrics.py`); the design it cuts down is
`<NA167>/_run/simplify_research_2026-10-03.md` (the 2026-10-03 [OWNER] density-equalization
entry above). RealityScan was not launched: the live 16K chain holds instance `na167_agent`.

- **Goal:** for FUTURE runs only, whether density equalization, border decimation style, or
  one absolute pass instead of six 80 % passes changes fidelity, triangle quality, part seams
  or time at a fixed triangle budget. NA167's deliverables are not redone; nothing is saved.
- **Arms kept:** A (byte copy of `SimplifySmooth_80per_Params.xml`, 6 x 80 %), B
  (`simplEqualizeDensity=false`: the owner's question), A2 (A again, run THIRD: run-to-run
  variation was never measured and no attribution without a replicate), E (one absolute pass
  to A's final count), P (border-style probe on an opened copy of the seed). **Cut, with
  reasons in the docstring:** C and D (border style on the closed seed - neither outcome can
  meet C's adoption rule; P settles the ordinal instead), the `simplPreserveParts` probe (no
  decision depends on it), per-arm `-closeHoles` / 16K unwrap / reprojection / textured
  exports (the fill geometry holds all the centimetre error and would hide the simplify
  effect), the optional Nanite check.
- **Seed and reference:** `048_HighPoly_Textured` (13,286,785 triangles; six 80 % passes land
  at the deliverable's 3.48 M), not `_HighPoly_Raw` (its marginal box and 263 extra pieces would
  measure the cleanup, not the simplification).
- **Rules fixed before any run:** noise floor = |A - A2| (no valid A2 = NO DECISION); material
  above max(3 x noise, 5 %, a floor per metric); budgets equal within 2 %; an arm counts only
  if its OBJ face count matches RealityScan's report within 0.5 %; a missing metric counts
  against any change. Equalization goes off only if B is materially better on both two-sided
  RMS and p99 and no worse on seams, slivers, density spread or topology. E is worse /
  equivalent / recommended. Border: the style keeping >= 90 % of >= 1,000 seed boundary
  vertices (the other <= 60 %) is "Keep border intact". Any switch on 048 is a candidate to
  confirm on a second component before a preset changes - owner decision.
- **Safety in code:** refuses to start (exit 5) while `unwrap16k.py`, `after16k.py` or
  `export_deliverables.py` runs or a `na167_agent` instance is open; reads the live chain's
  state files only when none of it runs (a reader's handle can fail a Windows `os.replace`);
  `-save` is refused in `step()`; the session ends with `-quit`; the bundle is censused
  (size, mtime) plus the `.rsproj` sha256 before and after - any change is exit 9; it deletes
  only `048_AB_*` models through verified selects; a final restore simplify puts the stored
  simplify settings back. Stored values read (read-only) on 2026-10-03: type 1, relative 80,
  absolute 1,000,000, `mvsFltSimplify` 2. Budget: ~55 min instance time expected, 2 h planned,
  then ~15 min of metrics with RealityScan closed.
- **Checked:** both files py_compile; the integrator's dry run (`--out` in its scratchpad,
  2026-10-03 20:42) ended NOT READY (exit 5) for exactly the two live-chain reasons, with the
  nine scratch presets built and read back, `rs_preflight.check` on them "OK (0 BLOCK, 0
  FIXABLE, 0 FIXED, 0 WARN, 15 OK)", the report parser reading 048's 3,480,635 triangles and the
  no-data analysis giving NO DECISION / NO DECISION / NOT SETTLED. The metrics script, never
  executed by its author, was run by the integrator on synthetic OBJs in the scratchpad (no
  RealityScan): a 5,120-face sphere against a 20,480-face reference, a two-part split, an
  opened seed against itself (boundary kept 1.0) and against a coarser opening (0.131); every
  run exit 0, and simplify_ab's own `extract()` / `decide()` / `report()` read the outputs
  (identical arms: equalization KEEP, absolute pass EQUIVALENT, border NOT SETTLED below the
  1,000-vertex minimum). A type 0 vs type 1 pair is REFUSED (exit 1). Not proven: anything
  RealityScan does in the session itself.
- [OPEN - owner] Launch per the operator note once `after16k_state.json` says complete (close
  the `na167_agent` instance unwrap16k leaves open first, answering No to any save prompt).
  Whether "complete-with-topology-findings" counts as complete (accepted today without the
  owner flag); whether the export-dialog settings the scratch export presets write through
  should be restored like the simplify ones (reported only); which component confirms a
  switch (053, a rim component, is suggested). The owner's GUI exports of the Simplify dialog
  would settle both ordinals (border, part merging) regardless.
  **CORRECTED 2026-10-03 (review, same evening):** 053 cannot confirm anything - its seed
  (~200 M triangles) is above the metrics' 40 M cover budget, where `cover_points` looped
  forever; see the review-fix entry below.

## 2026-10-03 [HARNESS] Integration of the owner's four evening answers: the seams checked, the last live NightGrow mentions removed

How established: one integrator pass after the accuracy, NightGrow and simplify-A/B changes
and the duplicate check (entries above) had landed. RealityScan was not launched, no instance
was called, nothing under `<NA167>/proc` was written, and the live chain's scripts, state and
log files were not opened (its state was read from the process list only).

- **Cross-file needs applied.** The engineers' reports left these to the integrator, each now
  done: NightGrow named as a live `attach_pins` script in `realityscan_cli.py` (module
  docstring, `announce_script_pins`, the attach-mode pin comment), a runtime echo in
  `startRealityScan.bat` (`:verdictNotForAStart`), a comment in `SetVariables.bat` and one in
  `AppSettingsPins.xml` - each reduced to ModelToFinal.bat; `docs/AGENT_NATIVE_ROADMAP.md`
  1.8 rows marked done; the old accuracy values in README and rs-reference 06 (the `s2NNl`
  table, a SUPERSEDED note on the filter paragraph, the legacy pitch accuracies), 09 (the
  value table, the "only the filtering loops still skip them" sentence) and 13 (a SUPERSEDED
  note); `sfmMaxFeaturesPerImage` given as `0xc350` (50000) in rs-reference 03 sec. 4.1 / 10.3
  and 07 sec. 3.1 / 4.1 / 4.2 / 11.1, although the file carries `0x61a8` (25000)
  since commit 173a516 (2026-08-16, checked with `git log -S`); the `.rsalign`-is-opaque
  statements in rs-reference 02 / 05 / 07 / 08 / 11 (CORRECTED notes, the duplicates entry
  above). HANDOFF 2026-10-03 rewritten (answers, done, RUNNING NOW, ranked decisions, next
  commands) and its 2026-10-02 items 5-6 annotated.
- **The two .bat edits and the live chain.** `after16k.py` will run ExportDeliverables.bat,
  which calls `SetVariables.bat` and `startRealityScan.bat`, and cmd reads a running batch file
  by byte offset - an edit under a running cmd can send it to the wrong line. So the process
  list was read first (20:37): no cmd.exe ran any repo script and the export had not started;
  the edits (one echo, one comment) were made at 20:38, keep CRLF, and run under real cmd in
  `test_bat_preflight_gate.py`.
- **Seams [VERIFIED].** `AlignmentParams.xml`: 35 keys, 35 distinct, and
  `flightlog_format.read_entries` equals `rs_preflight.cmd_set_list` pair for pair (35);
  AlignZone / GrowZone / CalibCellAlign / AlignImagesFromFolder are the only scripts that read
  it, and `test_align_all_keys.py` runs each one's loop under cmd over the shipped file. The
  Help defaults the new values are measured against were re-read
  (tutorials/setkeyvaluetable: X/Y/Z 10 / 10 / 20, yaw/pitch/roll 10, CP 0.05 / 0.05 / 0.10,
  defined distance 0.10, CP image 2.0). `rs_preflight.WORKFLOWS` has no NightGrow row;
  ModelToFinal.bat is the only `attach_pins` row; the scripts without a row are the seven
  base-scope probes and the two helpers, as `.agent/rules/rs-scripts.md` says. A grep of the
  checkout for nightgrow / run_workbench_night / yellow_filter outside `archive/` and this
  file finds only: the launch guard's refusal pattern (kept on purpose, tested), tests that
  prove the absence, and mentions that say "archived" (rules, ARCHITECTURE, rs-reference,
  `rs_preflight` comments, HANDOFF history). Every touched file is CRLF with no bare LF; all 32
  `.bat` files in the checkout are CRLF.
- **Commands.** `py -3.13 -m modules.rs_preflight --check`: "Result: OK (0 BLOCK, 0 FIXABLE, 0
  FIXED, 12 WARN, 35 OK)", exit 0, `AlignmentParams.xml` OK, no `params-partly-applied`.
  `<NA167>/_run/simplify_ab.py` and `simplify_ab_metrics.py` py_compile; `simplify_ab.py
  --dry-run --out <scratchpad>`: NOT READY (exit 5) for the live chain only, presets "OK (0
  BLOCK, 0 FIXABLE, 0 FIXED, 0 WARN, 15 OK)" (the simplify A/B entry above). Full suite
  (`py -3.13 -m pytest testing -q`): "3000 passed, 1 skipped in 208.33s",
  20:53 - the same count the engineers measured (this pass added no test); CONTRIBUTING.md
  carries it.
- Not done here (other owners' files, unchanged since the earlier pass): rs-reference 12 F-96 /
  O-32, 09 (~2155, ~2319) and 11 (~315, ~1762) still describe the GenerateModel fallback as
  unable to succeed or the sign-offs as owed; CONTRIBUTING.md "Agent-facing entry points" does not
  name `modules.mesh_topology`.

## 2026-10-03 [HARNESS] Review of the evening answers, fixed: the legacy pitch accuracies wait for the owner, the A/B metrics no longer hang, unreadable processes refuse, the export keys are all snapshotted

How established: a review pass over the four evening-answer changes (five findings), each
refuted first, then fixed with a test or, for the workspace driver, py_compile + its dry run +
scratch harnesses in the session scratchpad (no RealityScan). RealityScan was not launched, no
instance was called, nothing under `<NA167>/proc` was written, and the live chain's scripts,
state and log files were not opened (the harnesses replace `open` to fail on its two state
files).

- **The legacy pitch accuracies: the review was right, reverted to 10 / 10 / 5 pending the
  owner.** The owner's "Yes" answered the main session's question 1, "Should I loosen the prior
  accuracies (point 3)?", and point 3 read: "If 'conservative' means 'never claim tighter than
  we know', the alignment file's camera-prior Z accuracy (0.5 m) is tighter than the flight
  log's 1 m and RealityScan's 20 m default" [VERIFIED: the session transcript's own message].
  The writers were not on the table; the 2026-07-26 decision the change cited does not address
  the legacy rows (the prior-accuracies entry above says so itself); and the policy's own point 3
  (AGENT_OPERATIONS: no owner decision covers it -> list it, change nothing) governs, as it did
  for `poses2flightlog.py`. `MOUNTS`, `cameras.json`, `test_rig_mounts.py` back at 10 / 10 / 5;
  `test_alignment_accuracies.py` pins them EXACTLY as the one named exemption from the 15 deg
  floor (pitch only: their yaw/roll rows stay under the floor) and a new test fails if the set
  of families below 15 is not exactly those three, in both writers. Liveness checked by mutation
  in memory: wca_port 10, camlower 15, camlower 3 and a yaw default of 10 each fail. Not
  accepted from the review: its failure scenario's fingerprint argument - `align_fingerprint`
  hashes `AlignmentParams.xml` too, so the accepted global change makes the same "CHANGED" diff
  for every cruise; the reason for the revert is authority, not reproducibility. HANDOFF
  2026-10-03 decision 9 asks it (15 recommended); AGENT_OPERATIONS point (2) now says an owner
  decision governs only what its text names; HANDOFF's "RESOLVED" note on decision 6 is
  withdrawn; rs-reference 06 / 07 sec. 3.2 and 6.4 / 13 sec. 10.3 and README say pending.
- **Two hand-written align recipes drifted** (rs-reference 07 sec. 12.1, 13 sec. 10.9): yaw /
  pitch / roll 10 and `0xc350` against the file's 15 / 30 / 15 and `0x61a8`, and no X/Y/Z
  accuracy. Both now carry the file's values, and both say to copy AlignZone.bat's all-keys loop
  instead; rs-reference 09's hex example no longer claims `0xc350` is the file's value.
- **`simplify_ab_metrics.cover_points` looped forever above its point budget [VERIFIED].** One
  centroid per triangle is the floor of any cover, and widening the spacing only sheds lattice
  points, so a mesh of more than 40 M triangles never left the loop (053's seed ~200 M,
  [INFERRED] from `model_sweep.log`: 82.9 M after four 80 % passes). It now refuses such a mesh,
  and a degenerate / non-finite one, at once (exit 1, the metric is missing - never a pass);
  the budget is the module name `COVER_BUDGET`. Scratch proof: identical output to the old body
  on three meshes it could handle; the reviewer's 3,200 faces / budget 3,000 refused in under a
  millisecond; refused through `main()` and the CLI (exit 1). `simplify_ab.py` reads the number
  from the script's text and ends a session whose seed exceeds it right after the load, before
  any arm or stored-setting change (exit 6, `stopped-seed-too-large`, no restore, quit sent).
  So 053 cannot confirm a switch, and very likely no rim component can (`model_sweep.log` ends
  the eight at 47-109 M triangles) - the confirming component is the owner's (decision 8).
- **A null CommandLine no longer passes [VERIFIED by harness].** `live_chain`, the
  `na167_agent` check and the twin check each refuse on a row whose command line WMI cannot read
  (null or empty; not this process or its parent), naming the pid and how to identify it; before,
  `live_chain` would then open the state files the live run `os.replace`s, and an unreadable
  `na167_agent` was filed as "other RealityScan.exe". When this pass read the process list, it held no such row.
- **Every export key the scratch presets change is now snapshotted, by construction**
  (`REG_KEYS` built from `EXPORT_CHANGES`; the three texture-layer keys were missing). The dry run
  then showed that NO `MvsMeshExport*` key is readable in the stored `appConfig` (only
  `MvsExportcoordinatesystemtype` is) [VERIFIED: `simplify_ab.py --dry-run`, this pass], so
  the export-dialog write-through can be neither shown nor ruled out from the registry: the
  report now names the unreadable keys, and the plan, the dry run and the report list the 10
  Metadata export presets that omit a texture-layer key the scratch presets set to false (they
  take the stored value) - `ModelExportParamsGLB.xml` and `ModelExportParamsFBX_U1V1_material.xml`
  (ModelToFinal.bat's glb / fbx) among them. Restoring stays owner decision 8.
- Commands: full suite (`py -3.13 -m pytest testing -q`) "3001 passed, 1 skipped in 237.80s",
  21:36 (one test more: the exemption check); CONTRIBUTING.md carries it. `py -3.13 -m
  modules.rs_preflight --check`: "Result: OK (0 BLOCK, 0 FIXABLE, 0 FIXED, 12 WARN, 35 OK)", no
  `params-partly-applied`. `simplify_ab.py --dry-run --out <scratchpad>`: NOT READY (exit 5) for
  the live chain only (unwrap16k / after16k running, `na167_agent` open), presets "OK (0 BLOCK, 0
  FIXABLE, 0 FIXED, 0 WARN, 15 OK)". All 32 `.bat` files CRLF; no `.bat` was touched.

## 2026-10-03 [NA167 H2075] 16K deliverables complete; the export's -load failed with 0x82000017 while the 16K instance still held the project

- `unwrap16k.py` (full run 16:47-21:48, 4.97 h): **61/61 `<c>_Deliverable_16k`**, 0 failed, 0
  blocked, 0 adaptive-unwrap fallbacks, 0 instance restarts; 20 in-place saves of the 1.1 TB
  smoothed project, each read back (final: 312 models, every pre-existing one present). 050 (69.7 M
  triangles) took 9.5 min and wrote 12 pages of 16384 (the 8K model had 49 pages): the 16K
  reprojection memory risk did not materialise.
- The driver leaves its instance `na167_agent` open and idle by design. The chained export
  (`after16k.py` -> `export_deliverables.py`) then booted a SECOND instance - `RS1`, because the
  chain passed no `RS_INSTANCE` and the driver fell back to its default - and its `-load` of the
  same project returned warning-class `0x82000017` (algId 20532 PROJECT_LOAD) in 0 s; the errors
  marker stopped the workflow at once (exit 1, nothing exported, the empty deliverables folder
  left). No stale `<name>.rsproj.new` existed, the documented cause (rs-reference 01 sec. 3.5).
  [INFERRED - the one other difference] a project still open in another instance also draws
  `0x82000017` on `-load`. Free RAM at that moment: 5.9 of 125.6 GB with the idle instance
  holding 109 GB - a second load of the 1.1 TB project would have been memory-starved anyway.
- Rule for chained runs: pass the charter's `RS_INSTANCE` to every driver explicitly, and do not
  start a run that loads a project while another instance holds it. `after16k.py` now does both
  (it waits for the owner to close the `na167_agent` window; it never closes an instance itself).

## 2026-10-04 [HARNESS] The remaining one-off scripts and campaign drivers archived (owner answer "yes"); FlushCache.bat kept, ComputeModel.bat archived on its own keep condition

**CORRECTED 2026-10-04 (review, same day):** the answer covered neither `ComputeModel.bat` (the
question kept it, "Keep for now") nor the move of `GenerateModel.bat.before-7pass-adaptive` (the
question tied it to a commit that has not happened). Both are back in Scripts, byte-identical,
with ComputeModel's `WORKFLOWS` row; read "ComputeModel.bat archived" and the backup "MOVED"
below as undone - the review entry at the end of this file says how.

How established: the owner's answer of 2026-10-04, "yes", to "Other one-off scripts: archive
them?" (HANDOFF 2026-10-03 decision 10, the list of the 2026-10-03 [HARNESS] NightGrow entry),
then evidence per file before any move: `git log --follow`, a grep of the whole checkout (tests,
docs, rs-reference, skills, agents, rules, hooks, settings, wildscan, main.py, the root drivers,
archive/), a read-only grep of `<NA167>/_run` (state files skipped) and the 2026-10-03 survey's
advice. RealityScan was not launched and no instance was called; nothing under `<NA167>` was
written; the live export chain (`after16k.py`, pid 39468, waiting for the `na167_agent` window)
was read from the process list only, and no file it loads was edited except `rs_preflight.py`,
in one atomic write.

- **Moved** (plain file moves through a `py` mover - the launch guard refuses `mv` naming a
  workflow `.bat` - then a header prepended through a temp file read back before it replaced the
  moved file; everything below the header byte-identical, sha256 of each body recorded; CRLF,
  ASCII, no git command, nothing deleted):
  `archive/legacy_scripts/` (`:: ARCHIVED 2026-10-04`): `GuiWorkbench.bat` (orphan of the ON2026
  workbench campaign, 0c99eef, no caller, an empty `WORKFLOWS` row); `CalibCellAlign.bat` (the
  ladder variant, `RS_ALIGN_SCRIPT` from `run_calib_ladder.py` only; ladder VERDICT 2026-08-09);
  `ProbeCalibGroups.bat` / `2` / `3` / `4`, `ProbeExportSettings.bat`, `ProbeFlightlog5.bat` /
  `6` (2026-08-08, no caller, no row); `AlignImagesFromFolder.bat` (deprecated, only
  `run_zone9_tests.py`); `ComputeModel.bat` (only `run_on2026_run2.py` / `union.py`); and the
  owner's untracked `Scripts/GenerateModel.bat.before-7pass-adaptive`, MOVED NOT REMOVED (sha256
  8ad43be6... equals the `<NA167>/_run/preflight_work/baseline_2026-10-02/untracked/` copy; the
  7-pass recipe that replaced it is still uncommitted, so these two are the only copies of the
  2026-09-10 recipe). `archive/campaign_drivers/` (`# ARCHIVED 2026-10-04`, `::` for the
  `.bat`): `run_on2026_run2.py`, `run_on2026_run3.py`, `run_on2026_union.py`,
  `run_on2026_wreck.py`, `run_calib_ladder.py`, `run_zone9_tests.py` + `run_tests.bat` +
  `preprocess_variants.py`, `probe_cesium_depth.py`. A README row (or section) for each.
- **Retargeted first.** `testing/test_feature_merge.py` imported `run_on2026_run2.stage_features`:
  its policy is now `modules/feature_merge.plan_features(components, nav, boxes, default,
  ceiling, *, confirmed)` - refuses an unconfirmed `features.json`, an empty set, and a set
  with NO component locatable by the nav (C-20260827-06); a partly unassigned set is planned and
  the unlocatable ones returned - and the three driver tests hold it (plus the two refusals the
  driver had before planning). `test_bat_preflight_gate.py`'s real-cmd `:applyReconstruction`
  tests ran ComputeModel.bat; they now run GenerateModel.bat (its six presets written as
  `<Configuration/>`; same subroutine text), the `RS_MESH_DETAIL=normal` case dropped (that branch
  existed only in ComputeModel.bat). That was the 2026-10-03 survey's condition for keeping
  ComputeModel; with it met and both callers archived, nothing reached it. **The question listed
  ComputeModel under "Keep for now"** - archiving it is this pass's reading, for the owner to
  confirm (reversal: move it back, restore `'ComputeModel.bat': Workflow(reconstructs=True)`,
  drop its `ARCHIVED_SCRIPTS` entry).
- **Removed with the moves.** `rs_preflight.WORKFLOWS` rows GuiWorkbench, CalibCellAlign,
  AlignImagesFromFolder, ComputeModel (one write: temp file beside the module, py_compile, loaded
  under another name and its row set checked, `os.replace`); the cases that ran the scripts (78 in
  `test_bat_preflight_gate.py`, 12 in `test_align_all_keys.py`). Re-pointed: the variant-scope
  test (a synthetic row instead of CalibCellAlign's), the decisive align-preflight test (a rowless
  `MyAlignCell.bat`), the loop census (7 loops -> 3: AlignZone, GrowZone, GenerateModel). Added:
  absence tests per script / driver (header date per entry, so NightGrow's 2026-10-03 one still
  holds), one for the moved backup, a synthetic rowless probe that clears `RS_WORKFLOW` and gates
  base scope under real cmd (no shipped probe takes that path now), and a launch-guard case per
  archived file from its archive path (`guard_rs_launch.py` not edited; it keeps every name).
- **Kept:** `FlushCache.bat` - its "keep for now" had no condition, it is the sanctioned hand-run
  flush and one of the ten production scripts, and decision 1 (flush `C:\rs_cache\na167_agent`)
  is still open.
- **Found on the way [VERIFIED by reading].** The calibration-group probes' headline is NOT settled
  across lines: decision D1 (`[RECON] 2026-09-03`, top of this file) is open, and its re-run is a
  new probe through AlignZone.bat and `RS_PRIOR_GROUPS_FILE`; the archived probes keep the oracle
  (group echo + solved-focal equality) to reuse - their header and README row say so. After the
  moves `SimplifyAutomationParams.xml` and `Texturing_SimplifiedTexture.xml` have no reader
  (manifest rows still pin them), and `modules/feature_merge.py` and
  `modules/calibration_sidecars.py` have no production caller (tests cover both) - nothing changed,
  [OPEN - owner]. Deferred, not edited (files the live chain loads): the comments naming
  AlignImagesFromFolder / ComputeModel in `SetVariables.bat` 145-146, `ModelToFinal.bat` 7,
  `MergeZoneComponents.bat` 359, `AlignZone.bat` 4 and `_gui_reference/manifest.xml` 332. Dated
  history (HANDOFF dated sections, this file, `docs/code-review-2026-07.md`,
  `docs/settings-evaluation-2026-07.md`, `docs/PRODUCT_READINESS.md`, `testing/*_PLAN.md`) left as
  written; `testing/TEST_PLAN.md` says its runner moved.
- Commands: full suite (`py -3.13 -m pytest testing -q`) "2944 passed, 1 skipped in 177.79s",
  09:25 (3002 -> 2945 collected); CONTRIBUTING.md carries it. `py -3.13 -m modules.rs_preflight
  --check`: "Result: OK (0 BLOCK, 0 FIXABLE, 0 FIXED, 12 WARN, 34 OK)", exit 0, no
  `params-partly-applied` (35 -> 34 OK: `SimplifyAutomationParams.xml` left the 'all' scope with
  AlignImagesFromFolder's row). All 34 `.bat` / `.vbs` / backup files in the checkout CRLF and
  ASCII; the Scripts folder holds the ten production scripts and `ProbeExportFrames.bat`.

## 2026-10-04 [HARNESS] Review of the archive pass: ComputeModel.bat and the owner's GenerateModel backup put back; an archive count corrected

How established: a three-lens review of the archive pass above, each finding refuted first, then
read against the question the owner answered (HANDOFF 2026-10-03 decision 10, verbatim: "...
Keep for now: `ComputeModel.bat`, `FlushCache.bat`. Remove
`Scripts/GenerateModel.bat.before-7pass-adaptive` once the 7-pass recipe is committed."). The
pre-move tar of that pass (`pre_archive_2026-10-04.tar`, scratchpad) and its sha256 manifest were
the reference. RealityScan was not launched, no instance was called, nothing under `<NA167>` was
read or written, and no git command but the read-only `status` / `log` / `diff` ran.

- **ComputeModel.bat [VERIFIED by reading]: archived outside the answer.** The pass met the
  2026-10-03 survey's keep condition itself (moved the real-cmd tests to GenerateModel.bat) and
  then archived the script; the owner's "yes" was to a list that kept it. Put back: a `py` mover
  moved `archive/legacy_scripts/ComputeModel.bat` into Scripts and stripped its 15-line header
  through a temp file read back - 6490 bytes, sha256 `e372051f...`, equal to the pre-move tar
  copy and the manifest; mtime restored. `'ComputeModel.bat': Workflow(reconstructs=True)` is
  back in `rs_preflight.WORKFLOWS` (ONE write: temp file beside the module, py_compile, loaded
  under another name, every old row compared by repr, then `os.replace`). Tests: its
  `ARCHIVED_SCRIPTS` entry dropped; `test_computemodel_stays_in_scripts_with_its_row` (in Scripts,
  no archive copy, row reconstructs, scope not workflow-unknown, no header on it); the
  `RS_MESH_DETAIL=normal` / `-calculateNormalModel` real-cmd case is back as
  `test_computemodel_applies_the_settings_before_either_mesh_detail` (the GenerateModel-based
  reconstruction tests stay); its loop is in the set-list census and the cmd emulation again; the
  launch-guard case runs it by its Scripts name. Without the row, a hand run would have gated
  workflow-unknown and never checked ReconstructionParams.xml.
- **The owner's backup [VERIFIED by reading]: moved and re-written before its condition.** The
  7-pass recipe is still uncommitted (`git status`: ` M GenerateModel.bat`), and the archived
  copy carried a 14-line header on top of the owner's bytes. Put back the same way: 17314 bytes,
  sha256 `8ad43be6...` (= the tar, the manifest and, per the pass above, the NA167 baseline copy),
  mtime 2026-09-23 21:52 restored. `test_the_owners_generatemodel_backup_stays_where_the_owner_left_it`
  replaces the moved-not-removed test: in Scripts with exactly those bytes, no archive copy.
- **rs-reference 11 sec. 2.1 [VERIFIED by counting]:** the new note said "Five of the twelve" and
  named six (`AlignImageList`, `SequentialAlignGrow`, three probes, `AlignImagesFromFolder`); now
  "Six". `test_the_run_copies_note_counts_the_archived_ones` ties the count word to the twelve
  names and the tree.
- Records: the archive README (ten scripts; the three that stayed, with reasons), the
  `rs-scripts.md` rule (archive only what the answer covers - a met condition is a question for
  the owner, not a go), ARCHITECTURE, roadmap sec. 1.8, rs-reference 02 / 03 / 09, the archived
  `run_on2026_union.py` header, HANDOFF (and a new owner question: archive ComputeModel now?).
  `SetVariables.bat` 145-146 names ComputeModel as a reconstructing script - true again; it was
  not edited (live-chain file).
- Commands: full suite (`py -3.13 -m pytest testing -q`) "2955 passed, 1 skipped in 178.66s",
  09:49 (2945 -> 2956 collected: +7 ComputeModel gate cases, +2 normal-detail cases, +1 loop
  emulation case, +2 checks, -1 absence test); CONTRIBUTING.md carries it.
  `py -3.13 -m modules.rs_preflight --check`: "Result: OK (0 BLOCK, 0 FIXABLE, 0 FIXED, 12 WARN,
  34 OK)", exit 0, no `params-partly-applied` (the row adds no file to the 'all' scope:
  GenerateModel already reconstructs). Every `.bat` in Scripts and the backup CRLF and ASCII.

## 2026-10-06 [ALIGN] Legacy mount pitch accuracy is 15 deg (owner decision)

Owner accepted 2026-10-06 (HANDOFF 2026-10-03 decision 9): `legacy_camupper`,
`legacy_cammid`, `legacy_camlower` p_acc 10/10/5 -> 15/15/15 deg (the 2026-07-26
floor). Tolerance only; tilts stay 70/20/10. Mirrored in
`georeference_images.MOUNTS`, `modules/cameras.json`, `test_rig_mounts.EXPECTED`,
and `test_alignment_accuracies.LEGACY_PITCH_DECIDED` (replaced the
`LEGACY_PITCH_PENDING_OWNER` placeholder). Verified: the edits were already in
the tree when this entry was written (grep); `py -3.13 -m pytest
testing/test_alignment_accuracies.py testing/test_rig_mounts.py -q` -> 100
passed, plus test_camera_orientation_frame.py and test_georeference_gates.py.

## 2026-10-06 [EXPORT] Ten export presets now name their texture-layer keys (owner-accepted, HANDOFF 2 item 2)

- The 10 `ModelExportParams*.xml` that omitted at least one of `MvsMeshExportTexturing_Color8_0` /
  `_Normal_0` / `_Unwrap_0`: `ModelExportParams`, `...FBX_U1V1`, `...FBX_UDIM`, `...FBX_UV`, `...GLB`
  (all three added: `-1` / `false` / `false`), `...FBX_U1V1_material`, `...FBX_UDIM_material` (`_Unwrap_0=false`
  added; colour and normal were named), `...LAS_ProjectOutput`, `...PLY_DensePoints`,
  `...Local_PLY_DensePoints` (all three `false`, master `MvsMeshExportTexturing=0`). Value spellings follow
  `_gui_reference/export_OBJ.xml` (`-1` ticked, `false` off). Line endings (CRLF) and encoding preserved byte for byte.
- Manifest: `<require>` rows for the five of them that have a row (U1V1_material and GLB, legacy rows
  opened up; LAS, PLY, Local PLY). The other five have no manifest row and none was invented. The stale
  `AlignImagesFromFolder.bat` comment now says it is archived (2026-10-04). All edits atomic (temp, parse, os.replace).
- UNCERTAIN: the exact list of 10 was rebuilt from disk (files naming fewer than the three keys, which gives exactly
  10); the `simplify_ab.py` dry-run listing under the NA167 folder was not read. GLB's own dialog layer is
  `_no_alpha`-suffixed; no GUI GLB/FBX export exists, so `Color8_0` etc. on GLB follow the survey, not a GUI sample.
- Verified: `py -3.13 -m modules.rs_preflight --check` before and after "Result: OK (0 BLOCK, 0 FIXABLE, 0 FIXED, 12 WARN,
  34 OK)"; `pytest testing/test_export_presets.py test_rs_preflight.py test_export_oracle.py test_verify_oracle.py
  test_export_kinds.py -q`: 762 passed.

## 2026-10-06 [HARNESS] ComputeModel.bat archived (owner "Accept all three open"); stale AlignImagesFromFolder comments dropped

- `Scripts/ComputeModel.bat` moved to `archive/legacy_scripts/` by a plain file move (a `py` mover: copy, verify, remove source) with a
  10-line `:: ARCHIVED 2026-10-06` header (726 bytes, CRLF). The body below it is byte-identical: sha256 of the body
  `e372051fc64c72863f3643a51fc67e446d4dd6258d373fbc9b8b271ca02479f0` (equals the pre-archive file recorded 2026-10-04).
  README row added; the stale "Keep for now" bullet there removed. Nothing deleted; `GenerateModel.bat.before-7pass-adaptive` untouched.
- `rs_preflight.WORKFLOWS` lost the `ComputeModel.bat` row and its comment in ONE atomic write (temp `.py` beside it, py_compile,
  import-load asserting the row is gone, `os.replace`; 170231 -> 169899 bytes, CRLF kept). The launch guard regex already
  names `computemodel`; `test_agent_hooks` now runs it from its archive path.
- Tests: `test_computemodel_stays_in_scripts_with_its_row` removed; `('ComputeModel.bat', '2026-10-06')` joined `ARCHIVED_SCRIPTS`
  (one "archived" case: gone from Scripts, no row, unknown scope, header dated 2026-10-06); `compute_world` and
  `test_computemodel_applies_the_settings_before_either_mesh_detail` (2 cases) removed from `test_bat_preflight_gate.py` -
  `GenerateModel.bat` carries the identical `:applyReconstruction` (`test_the_shared_subroutines_are_one_text` now has one reconstructing
  copy); ComputeModel dropped from the cmd-loop emulation case list and the set-list loop census (3 loops remain).
- Stale comments (comment-only, CRLF kept): `SetVariables.bat` (-49 bytes; also dropped ComputeModel.bat from the same list), `ModelToFinal.bat`
  (0, same length), `MergeZoneComponents.bat` (-12), `AlignZone.bat` (+9); each delta equals the replaced comment text exactly.
  `_gui_reference/manifest.xml` NOT edited (another agent owns it).
- Verified HOW: no cmd.exe process existed (WMI query of Win32_Process Name='cmd.exe' returned nothing) before the .bat edits; byte check
  of every touched .bat: LF count == CRLF count, no bare CR; `py -3.13 -m modules.rs_preflight --check`: "Result: OK (0 BLOCK,
  0 FIXABLE, 0 FIXED, 12 WARN, 34 OK)"; `pytest test_rs_preflight.py test_bat_preflight_gate.py test_agent_hooks.py -q`: 543 passed;
  full `pytest testing -q`: 2945 passed, 1 skipped (CONTRIBUTING.md baseline line still says 2955 - not edited here).

## 2026-10-06 [UX] Operator wording pass over the drivers, verify and README (audit docs/UX_AUDIT_2026-10-06.md)

- Done (wording/parsing only; no exit code and no safety gate changed): main.py RS_NO_INTERACTIVE help now says it only skips the module
  checklist, main.py has a description, timestamped log format and a "<module> finished. Press Enter to start <next>" gate (#6, #17, #43);
  publish_batch ends with "Published X of Y" (ERROR level and named component/destination on failure) and next-action text on its three
  refusals (#7, #34); merge_zones.parse_bool_answer / parse_ladder_name refuse unknown booleans and ladders instead of treating them as
  false / merge_first, stored settings still accepted (#8); modules.verify prints "NOTHING STARTED - no census or run found at <path>; check the
  path" for a missing or empty workspace (exit codes unchanged: empty -> 0, missing -> 3), has a description with exit codes, a 24-char title
  column and a "*" legend (#5 presentation, #35, #36); help strings for run_decimate, publish_batch, publish_cesium, hemisphere_relabel DIR (#17);
  Matplotlib version line is DEBUG (#18); run_models disk-floor message with free/needed/"run again resumes", "model N of M" line and
  "done/FAILED after N min" (#33, #24, #44); README "Guided workflow" with the six steps, verify verdicts, glossary, `py -3.13` and run_models
  in place of the GenerateModel example (#9, #30, #31-lite, #39).
- Still owner questions: unifying exit codes (#11/#12) and verify's exit 0 on an empty workspace. Not done here: #14 main.py prompt re-ask, #15/#16
  flag aliases, #19, #29, #40-#42 (wildscan, owned by another agent).
- Verified HOW: testing/test_operator_wording.py (new) plus the touched drivers' existing tests; `--help` run on every edited driver.

## 2026-10-06 [UX] WildScan guided flow, truthful failure gate, Stop confirmation (audit docs/UX_AUDIT_2026-10-06.md)

- Done in wildscan/app.py + branding.py only (session.build_commands still the single planner; preflight gate unchanged):
  failure gate offers R "Retry stage" (re-runs the SAME stage), S "Skip stage" (warns later stages run on missing output),
  X "Stop run" - the false "press Continue to retry" texts are gone (#1, #28). RunScreen keeps per-stage outcomes; the end title is
  "Finished with N failed / M skipped stages" (red if any failed, amber if only not-run) and green "All N stages finished" only when
  every stage exited 0, always followed by "Next: Step 4 - Verify" (#2). A launch that raises shows the reason, the repo folder and
  the saved log, and Enter / "Try again" retries it (#3). 'x' while a stage runs asks "Stop the run? ... y/N" (default N); the stop
  message says RealityScan keeps working and nothing is saved (#4). "Step N of 6" headers (Plan on the four set-up screens; Preflight /
  Run / Export / Publish on the run screen by stage; Verify on the status screen) and a "What happens next:" line on every screen
  (section c). Full-report command built from sys.executable + repo root (#27); app.py and branding.py ASCII-only (#37); "continue
  automatically" is a Switch (#13); "(required)" in words (#40); ETA "current step: N% - about M min left for this step" (#41);
  "scale check" column + legend (#42); RC_projects/ labelled "dated project copies" (#38); "fill ONE of the four raw-data boxes" (#26).
- New: every run-log line is also written to <results root>/logs/wildscan_run_<time>.txt so failure texts name a file to open.
- Not done: #25 (preflight at stage pick), #24 (stage elapsed time), a dedicated verify screen (Esc -> status stands in).
- Verified HOW: `py -3.13 -m pytest testing/test_wildscan.py -q` 42 passed (new: retry same stage, skip + end count, stop at gate,
  green only on all-OK, stop confirmation y/N/Enter, launch-failed Try again + saved log, Switch, step mapping, ASCII byte scan);
  test_wildscan_preflight/plan/commands_runnable 150 passed (one source-scan test extended to allow Retry/Skip, which act only at a
  failure gate); `py -3.13 -m wildscan.plan --help` exit 0.

## 2026-10-06 [NA167] 16K export stopped at component 49/61 on E_OUTOFMEMORY (commit limit); resume driver built; .bat wording patch applied

- **What happened [VERIFIED from logs]:** `after16k.py` (owner-launched 11:37 from a terminal
  after the owner saved and closed his own GUI instance; an agent's WMI detached launch was denied
  by the session classifier) exported 048..095 (48 components, ~2-25 min each, 224 min) and then
  `ExportDeliverables.bat` failed on NA167_H2075_096 at `-calculateVertexColors` (step 8, the dense
  PLY from `_HighPoly_Raw`): "process 8 finished with result code 2147942414" = 0x8007000E
  E_OUTOFMEMORY. `resources_ExportDeliverables_2026-10-06_11-37-46.csv` at 15:21:48: commit_used
  502.60 of commit_total 502.64 GB, RAM avail 27 GB of 125.6 - the instance's commit charge grew
  across the 48 components (470 GB already at 15:20) and hit the system commit limit; 096 itself
  is small (1.36 M-tri deliverable, 4.6 M dense points). The instance quit; commit fell back to 16 GB.
- **Consequence [VERIFIED]:** the 48 finished folders are still labelled `epsg:32753`
  (every `.rsInfo` of 048 and 095 checked) because the .bat relabels only in its tail
  (`:relabelExports` after the loop). 096 is partial (obj/fbx/ply begun, 7 files, 111 MB).
- **Resume:** `<NA167>/_run/after16k_resume.py` (imports after16k's log/state/topology): refuses
  while any RealityScan.exe runs; moves the partial 096 to `_run/export16k_partial_096_2026-10-06/`
  (never deleted); exports the 13 remaining (096..108, `na167_components_resume_096-108.names`)
  with after16k's exact arguments (the driver's empty-folder check covers only the names given);
  then relabels the 48 earlier components' obj/fbx/ply/las through
  `py -m modules.hemisphere_relabel <folder> --from epsg:32753 --to epsg:32653 --reason-env
  RS_EXPORT_RELABEL_REASON --flight-log <nav>` - the .bat's own `:relabel_folder` call - stopping
  at the first non-zero exit (log `relabel48.log`), skipping any folder that already holds a
  record; then after16k.topology() over all 61. `--dry-run` 15:25 printed the five steps, rc 0.
  A fresh instance for 13 components stays far below the commit ceiling that 48 reached.
- **Lesson for the driver (open):** a long export loop needs a commit-charge guard or an instance
  restart every N components; `export_deliverables.py` has neither (the resources trace only
  records). Owner question whether to add one before the next 60-component export.
- **.bat UX quick wins applied 15:24** (no cmd.exe ran; audit `docs/UX_AUDIT_2026-10-06.md` #10,
  #22, #23, #24-part, #32; echo text only, CRLF kept, byte deltas +238/+153/+744/+158/+820/+585/
  +356 for startRealityScan/SetVariables/AlignZone/GenerateModel/ExportDeliverables/GrowZone/
  SaveProjectCopy): pinned by `testing/test_bat_wording_additions.py` (18). Suite after:
  `py -3.13 -m pytest testing -q` 3001 passed, 1 skipped (the one failure was the new test's own
  slicing, fixed). The resume export therefore runs on the patched ExportDeliverables.bat (its
  changed lines are usage/BLOCK-advice echoes outside the export loop).

## 2026-10-07 [NA167] Resume finished: 61/61 exported, 59/61 LAS+mesh folders relabelled, two LAS refused on stray points; why the components start at 048

- **Resume export [VERIFIED]:** `after16k_resume.py` (owner-launched 04:48) exported 096..108 in
  77.6 min on a fresh instance; the .bat tail relabelled and verified all 52 format folders of
  the 13 ("export deliverables succeeded ... 13 component(s) exported ... and verified"). The
  partial 096 of 2026-10-06 sits in `_run/export16k_partial_096_2026-10-06/` (7 files).
- **Relabel of the earlier 48 [VERIFIED, `relabel48.log`]:** 190 of 192 format folders relabelled
  epsg:32753 -> epsg:32653 and verified by the export oracle under the nav envelope (the first
  run stopped at the first refusal, 06:08; the driver was changed to collect refusals and rerun
  `--skip-export` 10:07 by the agent - pure Python, no RealityScan). Records: 242 of 244
  `hemisphere_relabel.json`. **Refused (unchanged, still epsg:32753): `081/las` and `087/las`** -
  `coordinates-outside-crs`: the LAS header's north min (626989.9 / 627006.8) lies 47 m / 5 m
  south of the nav envelope padded 25 m (nav north min 627037). A raw LAS sample (every 4th /
  10th point, 229k / 208k points) found 0.00 % of points below the padded envelope and 0.01 %
  below the nav minimum: a handful of stray dense-cloud points, not seafloor (080 for
  comparison: north min 627042.6, nothing below). The OBJ/FBX/PLY of both components passed.
  Both components are on the duplicate-pair "left out" list (`na167_publish_keep.txt`), so the
  46-component publish set is unaffected. **Owner question:** leave the two LAS unlabelled
  (unusable, not published), or widen the oracle pad for dense clouds (a policy change), or
  re-export those two LAS after a stray-point clean.
- **Topology census:** ProbeExportFrames one-file session 61/61 OBJs in 12.4 min (rc 0);
  mesh_topology 10:33: **61 manifold, 0 not manifold or unread** (`topology_16k.json`, every
  verdict `manifold`); chain state `complete-with-findings` (the 2 relabel refusals).
- **Publish dry runs [VERIFIED 10:40, kept component 048]:** `publish_nira.py --dry-run` (obj +
  las, `--crs epsg:32653`, nav) rc 0, file list built; `publish_cesium.py --dry-run --staging
  <scratch>` rc 0, position **133.94958 E, 5.67201 N, -1176.7 m** - the proven anchor
  (FINDINGS 2026-10-03 relabel proof: 133.9496 E / 5.6720 N).
- **Why the components are 048..108 [VERIFIED from `proc\alignments\Component__export_summary.txt`]:**
  the 61 `.rsalign` files are export indexes 48..108 of a 109-component script export dated
  2026-02-06 16:48 ("Total Components Exported: 109", "Component Range: 0 to 115", versions (1)
  to (7)); the index is the position in that export list, and the original RealityCapture names
  behind them are sparse ("Component 32 (1)" at 48 ... "Component 115" at 108) because the source
  project `batched_images_by_zone\batch_alignment.rcproj` held several alignment runs. Files
  0..47 were never in this working folder (the charter of 2026-09-10 already counted 62 =
  61 + Component_999) and the source project is gone; who left them out is not recorded. **Not
  missing images:** 22,735 images on disk under `raw\batched_images_by_zone` (zone_1..4), the
  61 components use 12,839 distinct images (`image_integrity_2026-09-23.txt`, all OK; the union
  of the .rsalign image lists is exactly 12,839), 9,896 are unused - mostly zone_1/zone_2
  camlower/camupper, which no component uses. 22,736 flight-log rows = 22,735 + header. To settle
  who dropped 0..47: find a copy of `batch_alignment.rcproj` or `Component_0..47.rsalign`, or ask
  whoever ran the 2026-02-06 export.
- **Repo:** main fast-forwarded to origin/main f0306a9 (3 upstream doc commits) with the local
  HANDOFF.md / AGENT_NATIVE_ROADMAP.md edits three-way merged on LF-normalised copies (the
  first attempt conflicted on CRLF vs LF, whole file); working tree otherwise untouched. The
  four-slice diff review is `docs/DIFF_REVIEW_2026-10-07.md` (no High defects; commit plan of 14
  groups; fixes applied: tag census recount, archive README wording, UX audit banner,
  `.gitignore` prev_*, test_preprocess_module skip guard, blocked-screen key test). Suite
  **3002 passed, 1 skipped (232 s)**.

## 2026-10-07 [EXPORT] las_clean - audited stray-point removal for RealityScan LAS (NA167 081/087)

- **Why:** NA167_H2075_081.las (918,016 pts) and 087 (2,080,388 pts) carry a few points whose
  northing is 5-47 m outside the nav envelope padded 25 m, so their header bounds fail the
  oracle's `coordinates-outside-crs` and `modules.hemisphere_relabel` refuses the folder. Owner
  decision: clean, then relabel. Tool: `python -m modules.las_clean <folder> --flight-log <nav>
  --crs epsg:326NN|327NN --reason TEXT [--pad 25] [--max-drop-fraction 0.001] [--dry-run]
  [--json]` / `<folder> --undo`. Stray points only - more than 0.1 % of a file is a refusal,
  never a way to shrink a real extent.
- **Layout (header dump of the real 081/087, read by the parent session):** LAS 1.2, header 227,
  2 LASF_Projection VLRs (34735, 34736), offset to points 471, format 2, 26-byte records,
  legacy returns (n,0,0,0,0) - every record has return number 1. The `.rsInfo` sidecar holds
  CRS labels, type 1 and an identity matrix but NO bounds or point count, so it is left as is.
  The raw coordinates are the nav's 53N numbers (north ~627,000) under a 32753 label, so the
  clean is judged with `--crs epsg:32653` (under 32753 the oracle's area-of-use test fails
  every corner: the tool refuses).
- **How verified:** `testing/test_las_clean.py` (12 tests) on synthetic LAS 1.2/format 2 in the
  real layout and LAS 1.4/format 7 with an EVLR: every byte outside count/returns/bounds (and
  1.4 EVLR offset / 64-bit count) identical, kept records verbatim, trailing bytes kept, undo
  restores sha256, refusals (zero drops, no sidecar, existing record, > 0.1 %, oracle still
  blocking, changed-since-clean on undo), dry run writes nothing, the per-point test agrees
  with `cesium_placement._nav_score`, the post-clean check calls the oracle's own
  `_score_as_global`. `pytest testing/test_las_clean.py testing/test_export_oracle.py`: 273
  passed. Not yet run on the real files.

## 2026-10-07 [NA167] 081/las and 087/las cleaned of stray points and relabelled - 244/244 format folders now EPSG:32653

- Owner decision 2026-10-07 ("clean / re-export"). `py -3.13 -m modules.las_clean <folder>
  --flight-log <nav> --crs epsg:32653 --reason ...` (dry run first, then real; FINDINGS
  2026-10-07 [EXPORT] las_clean): 081 918,016 -> 917,996 points (20 dropped), 087 2,080,388 ->
  2,080,363 (25 dropped); oracle score 1.0000 after. Originals kept beside as
  `<name>.las.before_clean`, record `las_clean.json` per folder. Then
  `modules.hemisphere_relabel` on both folders: OK, verified under EPSG:32653 and the nav
  envelope [VERIFIED 10:43]. Census: 244 of 244 `hemisphere_relabel.json`; no `.rsInfo` under
  the export folder names epsg:32753 any more. `publish_nira.py --dry-run` on 081 lists only
  the `.las` (the `.before_clean` and the two JSON records are ignored), and
  `modules.export_oracle` on the folder: 0 BLOCK, 2 WARN (the relabel and clean records).

## 2026-10-07 [EXPORT] OOM crash recovery in export_deliverables.py (owner decision 2026-10-07)

- **What [VERIFIED by tests, no RealityScan]:** the owner's rule "on crashes three things must
  happen: clear cache before opening, brief touch to ensure progress before crash, retry once with
  guard. If it OOM's again, fail loudly." is now `export_with_oom_policy` in
  `modules/export_deliverables.py` (driver only; ExportDeliverables.bat unchanged - every retry is
  a whole .bat run over a names subset, so its own tail relabels and verifies that subset). A
  failed run is OUT OF MEMORY when its error marker or workflow log names 2147942414 /
  0x8007000E / E_OUTOFMEMORY / "out of memory", or one of the last 3 rows of its
  `resources_ExportDeliverables_<stamp>.csv` has commit_used >= 95 % of commit_total (NA167:
  502.60 of 502.64 GB). Then: census (complete = every expected kind folder holds a non-empty
  file AND an .rsInfo sidecar; partial; untouched); every partial component moved WHOLE to
  `<exports>/_partial_<comp>_<YYYYmmdd_HHMMSS>/<comp>/` (one level down so publish_batch's
  `<exports>/*/obj` scan never takes it; refused if the target exists); no component finished
  -> "EXPORT FAILED - out of memory, no progress", **exit 8**, nothing retried; otherwise ONE
  retry over untouched + moved-aside names in chunks (first chunk = min(finished, N), then N;
  `--oom-chunk N`, default 16), each preceded by RealityScanCLI's -getStatus / verified -quit of
  the run's own instance and a cold reset of the CONTENTS of RS_CACHE_DIR (or
  realityscan.cache_dir; bytes freed logged; none known -> logged loudly, retry goes on; refused
  for a drive root, the home folder, or a folder holding the project, exports, logs or checkout);
  then the crashed attempt's finished components are relabelled through hemisphere_relabel
  (folders with a record skipped, refusals collected) and oracle-verified. A second OOM in any
  chunk -> "EXPORT FAILED - out of memory twice", **exit 9**, no third attempt; before exiting,
  everything complete but untailed is relabelled and verified (pure Python), and the block names
  the component, the chunk, the trace's commit figures, COMPLETE / RELABELLED / moved aside /
  NOT EXPORTED, and the resume command (`--names <log_dir>/export_recovery_<stamp>/resume.names`).
  Every step goes to the driver log and `<exports>/export_recovery.json` (entries appended under
  `runs`, never overwritten). `--no-oom-retry` and any non-OOM failure keep the old verdict
  (judge_export, exit 1). Policy text: module docstring and `--help` epilog.
- **Cache:** a cold directory reset with the instance verified gone, the FINDINGS 2026-09-01
  [NA165] lever (`-clearCache` leaves the numbered slots, FINDINGS 2026-09-02); FlushCache.bat
  was not used - it boots an instance, which is what the retry is trying to start clean.
- **How verified:** `testing/test_export_oom_recovery.py` (22): main() driven with `run_export`
  stubbed (k=3 then OOM with a partial; no progress; second OOM via the trace alone;
  `--no-oom-retry`; non-OOM; unknown cache; record append), classifier, chunk plan, cache-clear
  refusals, move refusal, help text. `py -3.13 -m pytest testing -q`: 3036 passed, 1 skipped
  (177.7 s; includes another session's concurrent tests). Not yet run against RealityScan.

## 2026-12-09 [RECIPE] GenerateModel.bat step 7: measured 70% passes down to 10 M triangles (owner decision)

- **Decision (owner, 2026-12-09):** "iterative 70% simplification down to 10m tris". It replaces
  the seven fixed 80% passes of 2026-09-21, which left the Gordon survey (287,314,657-triangle
  high-poly) at 60,231,182 triangles.
- **What changed:** step [7/8] is a loop. Before every pass the selected model is MEASURED
  (`:measure_tris`: `-exportReport` of the install's `Reports\SelectedModel.html`, the count on the
  line after `<th>Triangles' count</th>`). Above the target: a 70% pass
  (`SimplifySmooth_70per_Params.xml`). When `tris/10*7` would land under the target: one absolute
  pass (`SimplifySmooth_10M_Params.xml`, type 0, 10000000). At or under: stop. A count that cannot
  be read stops the recipe; ten or more digits (beyond cmd's 32-bit) takes a relative pass; more
  than 40 passes is `:simplifyRunaway`. Each pass keeps the old tail (largest component, invert,
  tolerant remove, clean). The sweep deletes `SimplifyPass1..N` for the N that were made.
- **Files:** `GenerateModel.bat`, two new presets (manifest rows added), `rs_preflight.py`
  WORKFLOWS row. `SimplifySmooth_80per_Params.xml` stays for ModelToFinal / run_decimate.
- **Live evidence (Gordon project, GUI instance, same day):** the measurement read back
  287,314,657 and 60,231,182 for the two stored models; the first 70% pass from 60,231,182 gave
  42,161,768 in under 6 min. That run used a survey-side copy of the loop, not GenerateModel.bat
  itself: the edited script has NOT yet run end to end against RealityScan.
- **How verified:** `testing/test_generate_model_simplify.py` (new, structural + real cmd with the
  stub exe, which now answers `-exportReport`); `python -m pytest testing -q`: 3056 passed,
  1 skipped (231 s).