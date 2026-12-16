# FINDINGS — consolidated running log

One entry per established fact, WITH how it was discovered. Append new
findings at the bottom, dated. Refuted hypotheses stay, marked SUPERSEDED.

SPLIT NOTE (2026-12-16): this file holds the entries dated 2026-10-01 and
later. Every earlier entry, including the topical sections (CLI behavior,
alignment, merge, resource envelope, rig, Windows traps, process
conventions), is frozen verbatim in `docs/log/FINDINGS-2026-Q3.md`; a
citation "FINDINGS <date>" resolves by date to one file or the other.

CONSOLIDATION NOTE (2026-07-24, extended 2026-08-07): this file merges
THREE research lines:

- **[H2023]** — NA156 H2023 production line (this machine): settings
  evaluation, camera registry, zone aligns, within-zone growth,
  hardening cells U1–U20. Deep docs: `docs/history/settings-evaluation-2026-07.md`,
  `docs/history/merge-growth-strategy-2026-07.md`, `docs/history/ALIGN_MERGE_HARDENING_PLAN.md`.
- **[NA167 #n]** — NA167 H2075 merge-strategy matrix (Honeybadger box):
  strategies A/B/C, D-cell merge-mechanism isolation, findings #1–31.
  Deep docs: `docs/history/TESTING_FINDINGS.md` (frozen numbered log, do not append),
  `docs/history/MERGE_STRATEGY_REPORT.md`, `docs/history/MERGE_TEST_PLAN.md`,
  `docs/history/NA167_SESSION_NOTES.md`.
- **[ON2026]** — ON2026 RH0042/RH0043 Voyis stereo line (2026-08-04/07):
  attaching to a GUI-launched instance, the model-to-final half, and the
  nav/orientation groundwork for a re-run. Deep docs:
  `docs/history/NA167_SESSION_NOTES.md` §3 (operation ids, error codes, exit
  codes). Cross-line: this line's priors are COLMAP-derived and its
  accuracy matrix lives in the external `colmap_studio` fact base
  (cells C-20260730-05/09, C-20260803-01), which upstream code already
  cites — read it before proposing any orientation cell here.

Entries below carry their source tag. Cross-line reconciliations are
tagged **[RECON]** (dated 2026-07-24 for the three-line consolidation,
2026-09-03 for the main / remove-xmp-sidecars merge). `docs/history/TESTING_FINDINGS.md` is
frozen as the NA167 raw log; all new findings go HERE.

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

`tools/probe_export_frames.py` through `ProbeExportFrames.bat`, one session on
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
(stubs in a temporary directory outside the repo, run by `cmd /c` and by CreateProcess). The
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

## 2026-10-02 [HARNESS] Parallel jobs sharing one scratch directory and one Errors folder broke each other

Two collisions while the preflight hooks and the probe driver were built in
parallel (plan steps 3-4); neither touched the repo:

- The parallel jobs used generic names in one shared scratch directory (`mutate.py`,
  `mutant/`, `dry/`, `proj/`, `patch1.py`-`patch4.py`). One ran the other's
  `mutate.py`, whose `shutil.rmtree` failed with WinError 32 and left
  `mutant/` empty; another deleted and recreated directories that already
  existed. Give every concurrent job its own scratch subdirectory.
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
  change's report, wf2_result.json impl[4]). Every `v` line of 048's two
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
the scratch-directory collision only (marked). `testing/test_attach_mode.py` created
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
"preflight core", the `rs_preflight` change's open questions).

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
(`testing/test_generate_model_fallback.py`, 19 tests); the review pass diffed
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
again by the review pass with an independent harness of the same kind:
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
the review pass confirmed it against HEAD and `git log` (the duplicated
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
registry read-only, measurements on existing 048 exports); the review pass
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

How established: one review pass after the five changes had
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

## 2026-10-03 [HARNESS] NightGrow.bat archived: a one-night campaign script that nothing in production called, broken since 2026-08-12

How established: the owner's answer of 2026-10-03 to HANDOFF 2026-10-03
decision 3 (should NightGrow be fixed, or removed as orphaned one-off
code?): remove it if orphaned or a one-off, then evidence before any move: `git log
--follow` on both files, a grep of the whole checkout and of `<NA167>/_run`
for every name, every `run_attach_script` call site, and the night entries
of this file. RealityScan was not launched.

- What it was. `NightGrow.bat` and `testing/run_workbench_night.py` arrived
  together in 0c99eef (2026-08-11 21:36, "Overnight workbench seed-growth
  campaign (attach-only, GUI-safe)") and were
  last committed 2026-08-12 (3c26139 01:33, 1e5f3ce 02:21): eight commits
  in five hours, ONE night's campaign on `M:\ON2026_run2` (hardcoded)
  against the GUI instance RSGUI, then a headless twin. That night's own
  result (`[ON2026] 2026-08-12` in `docs/log/FINDINGS-2026-Q3.md`) retired the
  delete-reimport-save sequence the script existed for. Since then only
  uncommitted ports touched it: the pins and gate (2026-10-02) and
  `:applyAlignKeys` (2026-10-03). `testing/yellow_filter.py` (same commit)
  was run only by the driver; `archive/campaign_drivers/results/yellow_sample600*.csv` are
  its calibration samples, cited only by it.
- Callers. `run_workbench_night.py` was the only one; the only other
  `run_attach_script` call is `finish_model.py` (ModelToFinal.bat). No
  reference in `main.py`, the drivers, `wildscan/` or
  `<NA167>/_run` (earlier runs' result digests only). `M:` is not mounted on
  this machine and no night marker or log is here. HANDOFF never described
  the campaign; the 2026-09-03 roadmap (since retired) had already listed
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
  table and the two drivers out of testing/. `rs_preflight --check`
  after: OK, 0 BLOCK, 12 WARN, 35 OK (unchanged).
- Kept on purpose: `rs_preflight`'s check of a set-list file a CALLER passes, judged by the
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
  prints; since 2026-12-16 `tools/scale_oracle.py`).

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
  did not address the legacy rows, and the owner's answer was to the
  question's point 3, which named the alignment file's camera-prior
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
project or the registry was written. The review pass re-read the image lists of 050/058 and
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
  12,839 inputs. The review pass's own read, 2026-10-03: magic `TBSM`, version 0x13 in all four
  files read, `TBRE` at the 0x100 offset; 050 and 058 each 1,259 paths, equal as sets; 097 and
  101 each 760, equal; 050 and 097 share none; four distinct GUIDs. The tie-point count is also
  readable (a u64 in the raw-deflate payload from 0x146; matched the 058 report's "Points'
  count 5261668") - the research pass's decoding; the review pass re-read only the report's two
  numbers (1259 / 12839 and 5261668). This corrects "opaque, no readable camera
  list" in rs-reference 08 sec. 1.5 / 3.1, 02, 05, 07 sec. 9.4 and 11 sec. 8.4 (each now
  carries a CORRECTED note) and "Membership cannot be recovered from the .rsalign ... 0
  occurrences of '.jpg'" in `NA165 H2063 extraction start (2026-08-31)` in `docs/log/FINDINGS-2026-Q3.md` (an ASCII search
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
- **Checked:** both files py_compile; the review pass's dry run (`--out` in a temporary directory outside the repo,
  2026-10-03 20:42) ended NOT READY (exit 5) for exactly the two live-chain reasons, with the
  nine scratch presets built and read back, `rs_preflight.check` on them "OK (0 BLOCK, 0
  FIXABLE, 0 FIXED, 0 WARN, 15 OK)", the report parser reading 048's 3,480,635 triangles and the
  no-data analysis giving NO DECISION / NO DECISION / NOT SETTLED. The metrics script, never
  executed by its author, was run by the review pass on synthetic OBJs in that directory (no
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

How established: one review pass after the accuracy, NightGrow and simplify-A/B changes
and the duplicate check (entries above) had landed. RealityScan was not launched, no instance
was called, nothing under `<NA167>/proc` was written, and the live chain's scripts, state and
log files were not opened (its state was read from the process list only).

- **Cross-file needs applied.** The individual changes left these to the review pass, each now
  done: NightGrow named as a live `attach_pins` script in `realityscan_cli.py` (module
  docstring, `announce_script_pins`, the attach-mode pin comment), a runtime echo in
  `startRealityScan.bat` (`:verdictNotForAStart`), a comment in `SetVariables.bat` and one in
  `AppSettingsPins.xml` - each reduced to ModelToFinal.bat; the roadmap's (since retired)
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
  base-scope probes and the two helpers, as `docs/CONVENTIONS.md`, Workflow scripts, says. A grep of the
  checkout for nightgrow / run_workbench_night / yellow_filter outside `archive/` and this
  file finds only: tests that
  prove the absence, and mentions that say "archived" (ARCHITECTURE, rs-reference,
  `rs_preflight` comments, HANDOFF history). Every touched file is CRLF with no bare LF; all 32
  `.bat` files in the checkout are CRLF.
- **Commands.** `py -3.13 -m modules.rs_preflight --check`: "Result: OK (0 BLOCK, 0 FIXABLE, 0
  FIXED, 12 WARN, 35 OK)", exit 0, `AlignmentParams.xml` OK, no `params-partly-applied`.
  `<NA167>/_run/simplify_ab.py` and `simplify_ab_metrics.py` py_compile; `simplify_ab.py
  --dry-run --out <temp dir>`: NOT READY (exit 5) for the live chain only, presets "OK (0
  BLOCK, 0 FIXABLE, 0 FIXED, 0 WARN, 15 OK)" (the simplify A/B entry above). Full suite
  (`py -3.13 -m pytest testing -q`): "3000 passed, 1 skipped in 208.33s",
  20:53 - the same count the individual changes measured (this pass added no test); CONTRIBUTING.md
  carries it.
- Not done here (other owners' files, unchanged since the earlier pass): rs-reference 12 F-96 /
  O-32, 09 (~2155, ~2319) and 11 (~315, ~1762) still describe the GenerateModel fallback as
  unable to succeed or the sign-offs as owed; CONTRIBUTING.md "Machine-readable entry points" does not
  name `modules.mesh_topology`.

## 2026-10-03 [HARNESS] Review of the evening answers, fixed: the legacy pitch accuracies wait for the owner, the A/B metrics no longer hang, unreadable processes refuse, the export keys are all snapshotted

How established: a review pass over the four evening-answer changes (five findings), each
refuted first, then fixed with a test or, for the workspace driver, py_compile + its dry run +
scratch harnesses in a temporary directory outside the repo (no RealityScan). RealityScan was not launched, no
instance was called, nothing under `<NA167>/proc` was written, and the live chain's scripts,
state and log files were not opened (the harnesses replace `open` to fail on its two state
files).

- **The legacy pitch accuracies: the review was right, reverted to 10 / 10 / 5 pending the
  owner.** The owner's "Yes" answered the review's question 1, "Should I loosen the prior
  accuracies (point 3)?", and point 3 read: "If 'conservative' means 'never claim tighter than
  we know', the alignment file's camera-prior Z accuracy (0.5 m) is tighter than the flight
  log's 1 m and RealityScan's 20 m default" [VERIFIED: the question as sent to the owner].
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
  `params-partly-applied`. `simplify_ab.py --dry-run --out <temp dir>`: NOT READY (exit 5) for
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
docs, rs-reference, wildscan, main.py, the root drivers,
archive/), a read-only grep of `<NA167>/_run` (state files skipped) and the 2026-10-03 survey's
advice. RealityScan was not launched and no instance was called; nothing under `<NA167>` was
written; the live export chain (`after16k.py`, pid 39468, waiting for the `na167_agent` window)
was read from the process list only, and no file it loads was edited except `rs_preflight.py`,
in one atomic write.

- **Moved** (plain file moves through a Python mover, then a header prepended through a temp file read back before it replaced the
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
  base scope under real cmd (no shipped probe takes that path now).
- **Kept:** `FlushCache.bat` - its "keep for now" had no condition, it is the sanctioned hand-run
  flush and one of the ten production scripts, and decision 1 (flush `C:\rs_cache\na167_agent`)
  is still open.
- **Found on the way [VERIFIED by reading].** The calibration-group probes' headline is NOT settled
  across lines: decision D1 (`[RECON] 2026-09-03`, in `docs/log/FINDINGS-2026-Q3.md`) is open, and its re-run is a
  new probe through AlignZone.bat and `RS_PRIOR_GROUPS_FILE`; the archived probes keep the oracle
  (group echo + solved-focal equality) to reuse - their header and README row say so. After the
  moves `SimplifyAutomationParams.xml` and `Texturing_SimplifiedTexture.xml` have no reader
  (manifest rows still pin them), and `modules/feature_merge.py` and
  `modules/calibration_sidecars.py` have no production caller (tests cover both) - nothing changed,
  [OPEN - owner]. Deferred, not edited (files the live chain loads): the comments naming
  AlignImagesFromFolder / ComputeModel in `SetVariables.bat` 145-146, `ModelToFinal.bat` 7,
  `MergeZoneComponents.bat` 359, `AlignZone.bat` 4 and `_gui_reference/manifest.xml` 332. Dated
  history (HANDOFF dated sections, this file, `docs/history/code-review-2026-07.md`,
  `docs/history/settings-evaluation-2026-07.md`, `docs/PRODUCT_READINESS.md`, `docs/history/*_PLAN.md`) left as
  written; `docs/history/TEST_PLAN.md` says its runner moved.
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
pre-move tar of that pass (`pre_archive_2026-10-04.tar`, in a temporary directory) and its sha256 manifest were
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
  script-retirement convention (archive only what the answer covers - a met condition is a
  question for the owner, not a go; now `docs/CONVENTIONS.md`, Workflow scripts), ARCHITECTURE,
  rs-reference 02 / 03 / 09, the archived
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
  import-load asserting the row is gone, `os.replace`; 170231 -> 169899 bytes, CRLF kept).
- Tests: `test_computemodel_stays_in_scripts_with_its_row` removed; `('ComputeModel.bat', '2026-10-06')` joined `ARCHIVED_SCRIPTS`
  (one "archived" case: gone from Scripts, no row, unknown scope, header dated 2026-10-06); `compute_world` and
  `test_computemodel_applies_the_settings_before_either_mesh_detail` (2 cases) removed from `test_bat_preflight_gate.py` -
  `GenerateModel.bat` carries the identical `:applyReconstruction` (`test_the_shared_subroutines_are_one_text` now has one reconstructing
  copy); ComputeModel dropped from the cmd-loop emulation case list and the set-list loop census (3 loops remain).
- Stale comments (comment-only, CRLF kept): `SetVariables.bat` (-49 bytes; also dropped ComputeModel.bat from the same list), `ModelToFinal.bat`
  (0, same length), `MergeZoneComponents.bat` (-12), `AlignZone.bat` (+9); each delta equals the replaced comment text exactly.
  `_gui_reference/manifest.xml` NOT edited (another change owns it).
- Verified HOW: no cmd.exe process existed (WMI query of Win32_Process Name='cmd.exe' returned nothing) before the .bat edits; byte check
  of every touched .bat: LF count == CRLF count, no bare CR; `py -3.13 -m modules.rs_preflight --check`: "Result: OK (0 BLOCK,
  0 FIXABLE, 0 FIXED, 12 WARN, 34 OK)"; `pytest test_rs_preflight.py test_bat_preflight_gate.py` (and a third file since removed): 543 passed;
  full `pytest testing -q`: 2945 passed, 1 skipped (the CONTRIBUTING.md baseline line still says 2955 - not edited here).

## 2026-10-06 [UX] Operator wording pass over the drivers, verify and README (audit docs/history/UX_AUDIT_2026-10-06.md)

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
  flag aliases, #19, #29, #40-#42 (wildscan, owned by another change).
- Verified HOW: testing/test_operator_wording.py (new) plus the touched drivers' existing tests; `--help` run on every edited driver.

## 2026-10-06 [UX] WildScan guided flow, truthful failure gate, Stop confirmation (audit docs/history/UX_AUDIT_2026-10-06.md)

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
  after the owner saved and closed his own GUI instance; a WMI detached launch was left to the
  owner) exported 048..095 (48 components, ~2-25 min each, 224 min) and then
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
- **.bat UX quick wins applied 15:24** (no cmd.exe ran; audit `docs/history/UX_AUDIT_2026-10-06.md` #10,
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
  HANDOFF / roadmap (since retired) edits three-way merged on LF-normalised copies (the
  first attempt conflicted on CRLF vs LF, whole file); working tree otherwise untouched. The
  four-slice diff review is `docs/history/DIFF_REVIEW_2026-10-07.md` (no High defects; commit plan of 14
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

## 2026-12-16 [REPO] AlignmentParams.xml is content-identity: comment edits are setting changes to the oracle
- **Fact:** `modules/align_fingerprint.build_fingerprint()` records the sha256 of the alignment
  settings XML (`Metadata/AlignmentParams.xml` unless `RS_ALIGN_PARAMS` overrides it) as
  `align_settings` in every zone's `align_inputs.json`. That hash is MATERIAL in
  `diff_fingerprints()` (a re-run logs "alignment settings XML CHANGED") and in
  `modules/verify`'s unanimity check (zones aligned before and after the edit are reported as
  "alignment settings XML DIFFERS ... must not be merged", exit 2). Any byte change counts,
  comments included.
- **Consequence:** the 2026-12-16 reorganisation left the file byte-identical to 832226e. Its
  comment still cites `docs/settings-evaluation-2026-07.md`; that document is now
  `docs/history/settings-evaluation-2026-07.md`. Update the comment only together with a real
  settings change, so the identity changes once.
- **How found:** review of the reorganisation diff (an 8-byte comment path update was reverted
  after tracing the hash through `align_fingerprint` and `verify._UNANIMITY_FIELDS`).
