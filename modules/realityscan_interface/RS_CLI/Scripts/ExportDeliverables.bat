@echo off
:: Plain setlocal - delayed expansion corrupts any path containing '!' and
:: nothing here uses !var! (final review).
setlocal
:: Export deliverables from a finished, modelled assembly project - one
:: RealityScan session for everything (the project load is the expensive
:: part). Per component (names come from a list file, one per line):
::
::   1. <name>_<mesh suffix> -> OBJ, mesh saved BY PARTS - Nira's
::      recommended photogrammetry format and settings (help.nira.app
::      article 5591333681307: parts yes, no vertex colors, decimal-6,
::      textures as separate files, "Shifted project output"). The suffix
::      is Simplified_Textured unless RS_EXPORT_MESH_SUFFIX says (MESH,
::      below).
::   2. <name>_<mesh suffix> -> FBX, mesh saved by parts - the Unreal
::      profile (the FBX importer converts axes and units; the OBJ
::      importer does neither).
::   3. <name>_HighPoly_Raw -> ultra-dense colored PLY: the raw high-poly
::      vertices are the densest geometry in the project;
::      -calculateVertexColors colors them (in MEMORY only), then PLY
::      exports with per-vertex color. For local use: Nira does NOT accept
::      PLY point clouds (LAS/LAZ/E57 only).
::   4. <name>_HighPoly_Raw -> las\<name>.las, the Nira point cloud, from
::      the same colored vertices. A point cloud can only join a Nira asset
::      in its INITIAL upload, so it is exported with the mesh, not later.
::
:: FRAME (2026-10-02). NA167 H2075 went out in RealityScan's LOCAL scene
:: frame under a valid UTM label - the presets said so and nothing read
:: them - and NA165 H2060 labelled with a leftover UTM 55N for a 2S dive.
:: Every RealityScan run exited 0. So the frame is chosen here, by ONE
:: variable, and a georeferenced export never starts unpinned:
::   RS_ALLOW_UNPINNED_CRS=1  the campaign is deliberately NOT
::                            georeferenced: the Local_* presets
::                            (coordinate type 0), no LAS, nothing
::                            publishable. export_deliverables.py sets it
::                            for --local-frame and clears it otherwise.
::   otherwise                georeferenced: the Nira/Unreal presets
::                            (meshes type 2 "Shifted project output", the
::                            LAS type 1 "Project output"), and
::                            RS_PROJECT_CRS (authority:id) is REQUIRED -
::                            it is pinned as project and output CRS.
::
:: VERIFICATION. After the last export, and before success is reported,
:: every format folder goes through modules\export_oracle.py against the
:: preset that wrote it (the sidecar echo, the frame, the CRS, the offset).
:: A BLOCK leaves the files where they are and exits 6: they are not a
:: deliverable. With no interpreter (RS_PREFLIGHT=off looks for none) the
:: run says EXPORT NOT VERIFIED and exits 7 - or 0 in the local frame,
:: which no publisher accepts anyway (publish_nira and cesium_placement
:: both refuse coordinate type 0), so nothing unverified can leave as a
:: deliverable. export_deliverables.py verifies again in every case, with
:: the dive's flight log; this script has it only when RS_EXPORT_FLIGHT_LOG
:: is set (below).
::
:: RELABEL - remedy (A), owner decision 2026-10-03. The NA167 H2075
:: alignments are georeferenced in UTM 53 SOUTH: the cameras' 53N numbers
:: were imported under a +south CRS (FINDINGS 2026-10-02 [NA167 H2075],
:: the hemisphere entries). Exported in the other hemisphere's twin of the
:: zone they come out as exactly the nav's numbers, under the wrong label.
:: Four variables, all REQUIRED together:
::   RS_EXPORT_RELABEL_TO      the dive's REAL CRS, epsg:326zz or epsg:327zz
::   RS_PROJECT_CRS            its twin (327zz for 326zz and back): what
::                             RealityScan exports in
::   RS_EXPORT_RELABEL_REASON  why, written into every record. The tool
::                             reads it by NAME (--reason-env): the text is
::                             never expanded on a command line here, where
::                             a double quote in it would end the quoting
::                             and expose the rest to cmd (hard rule 8)
::   RS_EXPORT_FLIGHT_LOG      the dive's flight log (no % or ^; a relative
::                             path is made absolute here, against the
::                             directory the script was started in, because
::                             the tail runs from the checkout root). Its nav
::                             envelope is the only check that catches a
::                             wrong ZONE: a typo of epsg:32654 for the zone
::                             53 dive relabels and verifies clean without
::                             it, 600 km east of the site (review
::                             2026-10-03); a zone-tagged log also settles
::                             an export that is a plausible place under
::                             BOTH labels.
:: Checked before the boot. After the export, and BEFORE its oracle, the
:: tail runs modules\hemisphere_relabel.py over every format folder - the
:: one audited tool allowed to edit the .rsInfo labels and the LAS
:: georeferencing; its record <folder>\hemisphere_relabel.json restores the
:: originals with --undo - and the oracle then verifies under
:: RS_EXPORT_RELABEL_TO. A refusal exits 6 with the files and the records
:: kept, unverified. No interpreter exits 7: a deliverable still labelled
:: with the twin is never reported as done. export_deliverables.py sets
:: these for --relabel-to only; never set them for any other dive.
::
:: Before any export, default-named "Model N" residuals are swept and the
:: project SAVED once - the vertex colors computed later are deliberately
:: NOT saved (quit without save, AlignZone pattern), so the project stays
:: lean.
::
:: KEEP THE PROJECT (2026-10-03). RS_EXPORT_KEEP_PROJECT=1 (one token,
:: exactly 1; export_deliverables.py --keep-project sets it) skips that
:: sweep AND that save: the export then never modifies the project. On a
:: finished project the residual models are an owner question - NA167
:: holds 6 stray "Model N", and deleting them needs the owner's approval -
:: which an export must not answer. The coordinate system pins still
:: happen, in memory, before the export. Any other value but 0 is refused
:: before the boot: one reading of it modifies the project.
::
:: MESH (2026-10-03). RS_EXPORT_MESH_SUFFIX names the model the OBJ and the
:: FBX are exported from, <name>_<suffix>; unset or empty it is
:: Simplified_Textured, the deliverable GenerateModel.bat leaves. A project
:: finished by other means names its mesh otherwise: NA167 H2075's is
:: <name>_Smoothed_Textured, the owner's smooth pass, which the 2026-10-01
:: export used. Which mesh is the deliverable belongs to the project, so it
:: is said by whoever runs the export rather than by editing this script.
:: The suffix is expanded inside the quoted model name of both mesh export
:: lines, so it may hold letters, digits and underscores only; anything
:: else is refused before the boot (hard rule 8: refused, never escaped).
:: That the project HOLDS the named model is not checked before the boot.
:: The point clouds keep <name>_HighPoly_Raw, the densest geometry whatever
:: mesh is delivered. export_deliverables.py sets it for --mesh-suffix and
:: removes it otherwise.
::
:: Arguments:
::   %1 .rsproj project path
::   %2 output directory (per-component subfolders are created)
::   %3 component-name list file (one name per line, e.g. cluster_0_a2_c0)
::
:: Exit codes: 0 exported and verified (and relabelled, when asked); 1
:: failed, or refused before the boot; 2-5 the preflight gate
:: (SetVariables.bat); 6 exported and NOT a deliverable - the export oracle
:: BLOCKED it, or the relabel refused; 7 exported, NOT VERIFIED
:: (georeferenced) - and under a relabel NOT RELABELLED either.

echo Reading default variables
:: Names this script to the preflight gate SetVariables.bat ends with, and
:: carries the gate's verdict out (2 blocked, 3 RealityScan absent, 4 usage).
set "RS_WORKFLOW=%~nx0"
call "%~dp0SetVariables.bat"
if errorlevel 1 exit /b %errorlevel%

set "MetadataDir=%Metadata%"
:: Georeferenced profile: the deliverables Nira and Unreal take.
set "NiraObjParams=%MetadataDir%\ModelExportParamsOBJ_NiraParts.xml"
set "FbxPartsParams=%MetadataDir%\ModelExportParamsFBX_Parts.xml"
set "DensePlyParams=%MetadataDir%\ModelExportParamsPLY_DensePoints.xml"
set "LasParams=%MetadataDir%\ModelExportParamsLAS_ProjectOutput.xml"
:: Local profile (RS_ALLOW_UNPINNED_CRS=1): the same three exports in the
:: local scene frame, for a campaign with no coordinate system.
set "LocalObjParams=%MetadataDir%\ModelExportParamsLocal_OBJ_Parts.xml"
set "LocalFbxParams=%MetadataDir%\ModelExportParamsLocal_FBX_Parts.xml"
set "LocalPlyParams=%MetadataDir%\ModelExportParamsLocal_PLY_DensePoints.xml"

set "ResultsLog=%ErrorPath%\results_%RS_INSTANCE%.log"
set "ErrorsFile=%ErrorPath%\errors_%RS_INSTANCE%.txt"

if [%1] == [] ( echo ERROR: project path required. Nothing was started. & echo   Usage:   %~nx0 "PROJECT.rsproj" "OUTPUT_DIR" "NAME_LIST.txt" & echo   Example: %~nx0 "D:\dive\final.rsproj" "D:\dive\exports" "D:\dive\names.txt" & exit /b 1 )
if [%2] == [] ( echo ERROR: output directory required. Nothing was started. & echo   Usage:   %~nx0 "PROJECT.rsproj" "OUTPUT_DIR" "NAME_LIST.txt" & echo   Example: %~nx0 "D:\dive\final.rsproj" "D:\dive\exports" "D:\dive\names.txt" & exit /b 1 )
if [%3] == [] ( echo ERROR: component name list required. Nothing was started. & echo   Usage:   %~nx0 "PROJECT.rsproj" "OUTPUT_DIR" "NAME_LIST.txt" & echo   Example: %~nx0 "D:\dive\final.rsproj" "D:\dive\exports" "D:\dive\names.txt" & exit /b 1 )
set "scene_path=%~1"
set "out_dir=%~2"
set "name_list=%~3"

if not exist "%scene_path%" ( echo ERROR: project not found: %scene_path% & exit /b 1 )
if not exist "%name_list%" ( echo ERROR: name list not found: %name_list% & exit /b 1 )
:: The export presets of BOTH frames, checked BEFORE an instance boots and
:: before the project load, which is the expensive part. What RealityScan
:: does with a params path that does not exist is not characterised
:: (rs-reference 09 sec. 1.10), and an export on settings nobody chose is
:: the NA167 class of failure: the wrong frame, exit code 0. All seven,
:: whichever frame runs: a checkout missing one is broken either way. The
:: name is echoed from the for variable, never from %var% inside the block:
:: a checkout path with a closing parenthesis in it would end the block
:: early.
set "missing_params="
for %%F in ("%NiraObjParams%" "%FbxPartsParams%" "%DensePlyParams%" "%LasParams%" "%LocalObjParams%" "%LocalFbxParams%" "%LocalPlyParams%") do if not exist %%F ( echo ERROR: export params file not found: %%~F& set "missing_params=1" )
if defined missing_params goto :paramsMissing

:: THE FRAME. One token or nothing: `set X=1 && script` stores "1 " with
:: the space, and a CRS of blanks would be pinned as one. RS_PROJECT_CRS
:: is left holding its first token, or is removed.
set "RS_EXPORT_CRS="
if defined RS_PROJECT_CRS for /f "tokens=1" %%C in ("%RS_PROJECT_CRS%") do set "RS_EXPORT_CRS=%%C"
set "RS_PROJECT_CRS=%RS_EXPORT_CRS%"
set "RS_EXPORT_LOCAL="
if defined RS_ALLOW_UNPINNED_CRS for /f "tokens=1,2" %%A in ("%RS_ALLOW_UNPINNED_CRS%") do if "%%A" == "1" if "%%B" == "" set "RS_EXPORT_LOCAL=1"

:: THE RELABEL (header), checked before the boot: an export found to be
:: unrelabellable after it would leave hours of files labelled with the
:: twin. RS_EXPORT_RELABEL_TO is matched against the 120 WGS 84 UTM codes
:: and rewritten from the match, so the value expanded on the command
:: lines below is one of those literal strings and nothing else.
set "RS_RELABEL_ASKED="
if defined RS_EXPORT_RELABEL_TO for /f "tokens=1" %%C in ("%RS_EXPORT_RELABEL_TO%") do set "RS_RELABEL_ASKED=%%C"
set "RS_EXPORT_RELABEL_TO="
set "RS_RELABEL_TWIN="
if not defined RS_RELABEL_ASKED goto :relabelNotAsked
if defined RS_EXPORT_LOCAL goto :relabelLocal
for /L %%Z in (1,1,60) do call :utm_zone %%Z
if not defined RS_EXPORT_RELABEL_TO goto :relabelNotUtm
if /i not "%RS_PROJECT_CRS%" == "%RS_RELABEL_TWIN%" goto :relabelTwinNotPinned
set "RS_PROJECT_CRS=%RS_RELABEL_TWIN%"
if not defined RS_EXPORT_RELABEL_REASON goto :relabelNoReason
call :reasonBlank
if defined RS_REASON_BLANK goto :relabelNoReason
if not exist "%RS_REPO_ROOT%\modules\hemisphere_relabel.py" goto :relabelNoTool
if not defined RS_EXPORT_FLIGHT_LOG goto :relabelNoFlightLog
echo Relabel: exported in %RS_PROJECT_CRS%, then relabelled %RS_EXPORT_RELABEL_TO% before verification (owner decision)
:relabelNotAsked

:: THE FLIGHT LOG (header), required under a relabel, optional otherwise,
:: georeferenced only: one argument, quoted, appended to the tail's relabel
:: and oracle calls. Made absolute FIRST: the tail calls them after pushd
:: to the checkout root, so a relative path checked here against the
:: caller's directory passed, and failed there after the whole export
:: (review 2026-10-03). The for modifier ~f resolves it against the
:: current directory, which nothing above has changed.
set "RS_FLIGHT_LOG_ARG="
if not defined RS_EXPORT_FLIGHT_LOG goto :flightLogDone
if defined RS_EXPORT_LOCAL goto :flightLogDone
for %%F in ("%RS_EXPORT_FLIGHT_LOG%") do set "RS_EXPORT_FLIGHT_LOG=%%~fF"
if not exist "%RS_EXPORT_FLIGHT_LOG%" goto :flightLogMissing
set RS_FLIGHT_LOG_ARG= --flight-log "%RS_EXPORT_FLIGHT_LOG%"
echo Flight log for the relabel and the verification: "%RS_EXPORT_FLIGHT_LOG%"
:flightLogDone

:: KEEP THE PROJECT (header). One token, exactly 1; any other value but 0
:: is refused here, because one reading of it modifies the project.
set "RS_EXPORT_KEEPING="
if defined RS_EXPORT_KEEP_PROJECT for /f "tokens=1,2" %%A in ("%RS_EXPORT_KEEP_PROJECT%") do if "%%A" == "1" if "%%B" == "" set "RS_EXPORT_KEEPING=1"
if defined RS_EXPORT_KEEP_PROJECT if not defined RS_EXPORT_KEEPING for /f "tokens=1" %%A in ("%RS_EXPORT_KEEP_PROJECT%") do if not "%%A" == "0" goto :keepUnclear

:: THE MESH (header). Read only inside :meshSuffix, which hands back
:: RS_MESH_SUFFIX holding letters, digits and underscores, or nothing:
:: only then is it expanded with percent signs, on the mesh export lines.
call :meshSuffix
if not defined RS_MESH_SUFFIX goto :meshSuffixBad
echo Mesh exported as OBJ and FBX: ^<component^>_%RS_MESH_SUFFIX%

if defined RS_EXPORT_LOCAL goto :frameLocal
:: A hand-run export must not go out unpinned: the label of every .rsInfo
:: would be whatever the project last held.
if not defined RS_PROJECT_CRS goto :crsMissing
set "ObjParams=%NiraObjParams%"
set "FbxParams=%FbxPartsParams%"
set "PlyParams=%DensePlyParams%"
set "MeshType=2"
echo Frame: georeferenced in %RS_PROJECT_CRS% - pinned as the project and output coordinate system
goto :frameChosen
:frameLocal
set "ObjParams=%LocalObjParams%"
set "FbxParams=%LocalFbxParams%"
set "PlyParams=%LocalPlyParams%"
set "MeshType=0"
echo FRAME: LOCAL - RS_ALLOW_UNPINNED_CRS=1: coordinate type 0, the local scene
echo   frame, no LAS. These exports cannot be published to Cesium or Nira.
:frameChosen

:: An EMPTY (or whitespace-only) list makes the per-component `for /f`
:: below run ZERO iterations: it falls through to -quit and exits 0 -
:: a no-op that reports success and produces no deliverables at all
:: (audit 2026-08-07). Count the names FIRST, before an instance boots.
set /a name_count=0
for /f "usebackq delims=" %%N in ("%name_list%") do set /a name_count+=1
if %name_count% EQU 0 goto :emptyList
echo Components to export: %name_count%

:: INTO EMPTY FOLDERS ONLY, checked before an instance boots (review
:: 2026-10-02). Nothing here clears <out>\<comp>\obj, fbx, ply or las, and
:: the export oracle below takes every file in them as THIS run's export:
:: an earlier export left in place is verified as this one. The NA167 whole
:: OBJ of 2026-10-01 beside a by-parts re-export failed as "preset not
:: applied", whose remedy - export again into the same folder - reproduced
:: it; a model re-made with fewer parts left the old extra parts, each with
:: a valid sidecar of its own, to pass and be uploaded with it. Deliverables
:: are never overwritten, so this is a refusal, not a cleanup.
:: export_deliverables.py refuses the same before it starts this script.
set "stale_exports="
for /f "usebackq delims=" %%N in ("%name_list%") do call :check_empty "%%N"
if defined stale_exports goto :exportsNotEmpty
if not exist "%out_dir%" mkdir "%out_dir%"

echo Project: %scene_path%
echo Output:  %out_dir%

echo Starting RealityScan
call "%~dp0startRealityScan.bat" gated
if errorlevel 1 exit /b 1

echo Loading project
call :run -load "%scene_path%" || goto :fail

:: KEEP THE PROJECT (header): no pin to persist, no sweep, no save. The
:: in-memory pins after :projectDone still run before the export.
if defined RS_EXPORT_KEEPING goto :projectKept

:: One residual per component was observed and names are unique per project,
:: so a six-component assembly can hold "Model 1".."Model 6"; sweep to 9 for
:: headroom (absent names are skipped silently).
:: Re-assert the OUTPUT coordinate system on the project we just loaded.
:: The export writes globalCoordinateSystem into every .rsInfo, and a project
:: assembled from imported components inherits a LIST of coordinate systems
:: without a correct selection - NA165/H2060's master declared 55N for a 2S
:: dive. Setting it here makes the sidecar say what the deliverable is in,
:: rather than whichever leftover sorted first.
:: Not under a relabel: the -save below would persist the TWIN as the
:: project's output coordinate system. The twin is how this run exports
:: (pinned in memory after the save), not a property of the project.
if not defined RS_EXPORT_RELABEL_TO if defined RS_PROJECT_CRS if not "%RS_PROJECT_CRS%" == "" (
    echo Pinning output coordinate system to %RS_PROJECT_CRS%
    call :run -setOutputCoordinateSystem %RS_PROJECT_CRS% || goto :fail
)

echo Sweeping default-named residual models
for %%M in ("Model 1" "Model 2" "Model 3" "Model 4" "Model 5" "Model 6" "Model 7" "Model 8" "Model 9") do (
    call :try_delete_model %%M
)

echo Saving project - residuals removed, before any in-memory coloring
call :run -save "%scene_path%" || goto :fail
goto :projectDone

:projectKept
echo Project KEPT - RS_EXPORT_KEEP_PROJECT=1: no residual sweep and no save; the
echo   coordinate system pins below are in memory only.
:projectDone

:: Output CRS. WITHOUT this the export inherits whatever coordinate system
:: the application last held, and nothing in the pipeline ever set one:
:: H2077's first export (a 53N cruise) was stamped
:: globalCoordinateSystemName="epsg:32757 - WGS 84 / UTM zone 57S" - the
:: stale FlightLogParams placeholder zone - so a correctly aligned model
:: carried georeferencing from the wrong hemisphere (2026-08-14).
:: write_flight_log_params only rewrites the CRS of the flight log being
:: IMPORTED; it has no bearing on what is EXPORTED.
:: Merge 2026-09-03: this block came from remove-xmp-sidecars keyed on
:: RS_OUTPUT_CRS (set by export_deliverables.py --crs / --flight-log). It is
:: folded onto main's repo-wide RS_PROJECT_CRS - the same variable the block
:: after -load pins BEFORE the save (persisted output scope). This one adds
:: the PROJECT scope, in memory only, for the export that follows. One
:: variable, so a run can never pin two different systems.
if defined RS_PROJECT_CRS if not "%RS_PROJECT_CRS%" == "" (
    echo Setting project/output coordinate system to %RS_PROJECT_CRS%
    call :run -setProjectCoordinateSystem %RS_PROJECT_CRS% || goto :fail
    call :run -setOutputCoordinateSystem %RS_PROJECT_CRS% || goto :fail
)

for /f "usebackq delims=" %%N in ("%name_list%") do (
    call :export_component "%%N" || goto :fail
)

echo Shutting down RealityScan instance %RS_INSTANCE% - NOT saving
%RealityScan% -delegateTo %RS_INSTANCE% -quit
goto :verifyExports

:: ---------------------------------------------------------- per component
:export_component
set "comp=%~1"
echo === Exporting %comp% ===
if not exist "%out_dir%\%comp%\obj" mkdir "%out_dir%\%comp%\obj"
if not exist "%out_dir%\%comp%\fbx" mkdir "%out_dir%\%comp%\fbx"
if not exist "%out_dir%\%comp%\ply" mkdir "%out_dir%\%comp%\ply"

:: SELECT THE COMPONENT FIRST. -exportModel resolves a model by name on its
:: own, which is why OBJ and FBX worked without this, but -selectModel needs
:: component context and fails without it - with the SAME signature RealityScan
:: emits for a genuinely missing model ("process 21856 ... result code
:: 2147942487" = 0x80070057), which is what made this look like a missing
:: model for so long. GenerateModel.bat:93 selects the component before its own
:: -selectModel calls; this workflow never did.
:: Cost of the omission on NA165/H2060 (2026-09-01): every dense PLY refused,
:: and because :run treats a non-empty errors file as fatal, the FIRST
:: component's failure killed a 20-component export outright.
:: Same defect, found independently on NA168/H2080 (remove-xmp-sidecars, 2026-08-31):
:: Make this component ACTIVE before any model operation. -exportModel
:: resolves a model name GLOBALLY, but -selectModel resolves it only within
:: the ACTIVE component: a multi-component list wrote c44's OBJ and FBX
:: happily and then failed -selectModel "<comp>_HighPoly_Raw" with
:: 2147942487 for a model verified present, and the same run succeeded on
:: the first attempt with this line added (NA168/H2080 2026-08-31). The
:: stock workflow only ever worked because the component GenerateModel left
:: active happened to be the one exported. Selected here rather than at the
:: PLY step (where it bites) so all the exports are scoped alike.
call :run -selectComponent "%comp%" || exit /b 1

echo   OBJ (Nira, by parts) from %comp%_%RS_MESH_SUFFIX%
call :run -exportModel "%comp%_%RS_MESH_SUFFIX%" "%out_dir%\%comp%\obj\%comp%.obj" "%ObjParams%" || exit /b 1

echo   FBX (Unreal, by parts) from %comp%_%RS_MESH_SUFFIX%
call :run -exportModel "%comp%_%RS_MESH_SUFFIX%" "%out_dir%\%comp%\fbx\%comp%.fbx" "%FbxParams%" || exit /b 1

:: POINT CLOUDS. Still skippable via RS_EXPORT_SKIP_PLY=1 as an escape
:: hatch, but NOT expected to fail: <comp>_HighPoly_Raw is present for
:: every component in the master project, and the earlier "missing model"
:: was the absent -selectComponent above. The skip takes the LAS with the
:: PLY - both come from the one colored _HighPoly_Raw - and the Nira asset
:: of such a run has no point cloud, which cannot be added to it later.
:: (The unreachable _HighPoly_Textured branch that followed the PLY here,
:: behind a stray ")" after the subroutine's own exit, is gone: dead code
:: that read as a fallback, NEXT_SESSION_PROMPT known bug.)
if defined RS_EXPORT_SKIP_PLY goto :pointCloudsSkipped
echo   Dense colored PLY from %comp%_HighPoly_Raw
call :run -selectModel "%comp%_HighPoly_Raw" || exit /b 1
call :run -calculateVertexColors || exit /b 1
call :run -exportModel "%comp%_HighPoly_Raw" "%out_dir%\%comp%\ply\%comp%_dense.ply" "%PlyParams%" || exit /b 1
if defined RS_EXPORT_LOCAL exit /b 0
:: The Nira point cloud: LAS, coordinate type 1. A LAS reader takes its
:: coordinates from the file and never opens the sidecar, and LAS stores
:: integer records with a scale and offset, so full CRS coordinates cost
:: it no precision (a float32 PLY at UTM magnitude loses 0.06 m to 1 m:
:: export-frame probe, FINDINGS 2026-10-02).
echo   LAS point cloud for Nira from %comp%_HighPoly_Raw
if not exist "%out_dir%\%comp%\las" mkdir "%out_dir%\%comp%\las"
call :run -exportModel "%comp%_HighPoly_Raw" "%out_dir%\%comp%\las\%comp%.las" "%LasParams%" || exit /b 1
exit /b 0

:pointCloudsSkipped
echo   Dense PLY and LAS SKIPPED - RS_EXPORT_SKIP_PLY is set. %comp% has no
echo   point cloud for Nira, and one cannot be added to an asset after its
echo   first upload.
exit /b 0

:: ---------------------------------------------------------- verification
:: Every format folder of every component, through the export oracle,
:: BEFORE success is reported. The interpreter is the one the preflight
:: gate ran on (SetVariables.bat leaves it in RS_PYTHON_CMD only when the
:: gate passed), invoked by its contract: pushd the checkout root, call,
:: errorlevel into a variable before popd.
:verifyExports
if defined RS_EXPORT_RELABEL_TO goto :relabelExports
:verifyAll
if not defined RS_PYTHON_CMD goto :exportNotVerified
set "RS_EXPORT_BLOCKED="
set "RS_ORACLE_FRAME=--crs %RS_PROJECT_CRS%"
:: Relabelled: the files now say the real CRS, and are judged in it.
if defined RS_EXPORT_RELABEL_TO set "RS_ORACLE_FRAME=--crs %RS_EXPORT_RELABEL_TO%"
if defined RS_EXPORT_LOCAL set "RS_ORACLE_FRAME=--allow-local"
for /f "usebackq delims=" %%N in ("%name_list%") do call :verify_component "%%N"
if defined RS_EXPORT_BLOCKED goto :exportBlocked
echo.
echo Export oracle: every format folder of %name_count% component(s) verified.
if defined RS_EXPORT_LOCAL echo FRAME: LOCAL - verified as local exports; NOT publishable to Cesium or Nira.
if defined RS_EXPORT_RELABEL_TO echo Frame: georeferenced in %RS_EXPORT_RELABEL_TO% - exported in %RS_PROJECT_CRS% and relabelled (owner decision).
if not defined RS_EXPORT_LOCAL if not defined RS_EXPORT_RELABEL_TO echo Frame: georeferenced in %RS_PROJECT_CRS%.
exit /b 0

:: ---------------------------------------------------------- relabel
:: Remedy (A) (header): every format folder through modules\hemisphere_relabel
:: BEFORE the oracle - under the real CRS an unrelabelled folder reads
:: 10,000,000 m of northing off. Every folder is tried, so the log holds
:: every refusal; then a refusal stops the run unverified. Same interpreter
:: contract as the oracle. The reason travels by environment and is quoted
:: (hard rule 8); the two CRS values were rewritten from the UTM table.
:relabelExports
if not defined RS_PYTHON_CMD goto :relabelNotRun
set "RS_RELABEL_REFUSED="
for /f "usebackq delims=" %%N in ("%name_list%") do call :relabel_component "%%N"
if defined RS_RELABEL_REFUSED goto :relabelRefused
echo.
echo Relabel: every format folder of %name_count% component(s) relabelled %RS_PROJECT_CRS% to %RS_EXPORT_RELABEL_TO%.
goto :verifyAll

:relabel_component
set "comp=%~1"
call :relabel_folder "%out_dir%\%comp%\obj"
call :relabel_folder "%out_dir%\%comp%\fbx"
if defined RS_EXPORT_SKIP_PLY exit /b 0
call :relabel_folder "%out_dir%\%comp%\ply"
call :relabel_folder "%out_dir%\%comp%\las"
exit /b 0

:: :relabel_folder <folder> - one relabel run. Any non-zero exit is a
:: refusal: 2 refused (the tool leaves nothing changed), 4 usage.
:relabel_folder
echo.
echo Relabelling %~1
pushd "%RS_REPO_ROOT%"
if errorlevel 1 goto :relabelNoRoot
call %RS_PYTHON_CMD% -m modules.hemisphere_relabel "%~1" --from %RS_PROJECT_CRS% --to %RS_EXPORT_RELABEL_TO% --reason-env RS_EXPORT_RELABEL_REASON%RS_FLIGHT_LOG_ARG%
set "RS_RELABEL_RC=%errorlevel%"
popd
if "%RS_RELABEL_RC%" == "0" exit /b 0
echo   REFUSED: the relabel exited %RS_RELABEL_RC% for %~1
set "RS_RELABEL_REFUSED=1"
exit /b 0

:relabelNoRoot
echo   REFUSED: the checkout root is not reachable, so the relabel cannot
echo   run: "%RS_REPO_ROOT%"
set "RS_RELABEL_REFUSED=1"
exit /b 0

:: :utm_zone <1..60> - sets RS_EXPORT_RELABEL_TO and RS_RELABEL_TWIN when
:: the asked value is that zone, north or south, in any letter case.
:utm_zone
set "zz=0%~1"
set "zz=%zz:~-2%"
if /i "%RS_RELABEL_ASKED%" == "epsg:326%zz%" set "RS_EXPORT_RELABEL_TO=epsg:326%zz%" & set "RS_RELABEL_TWIN=epsg:327%zz%"
if /i "%RS_RELABEL_ASKED%" == "epsg:327%zz%" set "RS_EXPORT_RELABEL_TO=epsg:327%zz%" & set "RS_RELABEL_TWIN=epsg:326%zz%"
exit /b 0

:relabelRefused
echo.
echo ======================================================================
echo EXPORT NOT RELABELLED: modules\hemisphere_relabel.py refused at least one
echo   folder above, each with its reason. Those files are labelled
echo   %RS_PROJECT_CRS% - the twin they were exported in, where the survey
echo   reads as the wrong hemisphere - not %RS_EXPORT_RELABEL_TO%. They are NOT
echo   a deliverable and nothing in %out_dir% may be published. The export
echo   oracle was not run. A folder that was relabelled holds its record,
echo   hemisphere_relabel.json, and is restored from the checkout root with
echo     cd /d "%RS_REPO_ROOT%"
echo     %RS_PYTHON_CMD% -m modules.hemisphere_relabel "<folder>" --undo
echo ======================================================================
exit /b 6

:relabelNotRun
echo.
echo ======================================================================
echo EXPORT NOT RELABELLED AND NOT VERIFIED: no Python interpreter was
echo   resolved, so modules\hemisphere_relabel.py and the export oracle did
echo   not run.
if /I "%RS_PREFLIGHT%" == "off" echo   RS_PREFLIGHT=off looks for none: the preflight gate was bypassed.
echo   Every file in %out_dir% is labelled %RS_PROJECT_CRS%, the twin it was
echo   exported in, NOT %RS_EXPORT_RELABEL_TO%: it is not a deliverable. Before
echo   ANY of them is used, relabel and then verify each format folder from
echo   the checkout root, e.g.
echo     cd /d "%RS_REPO_ROOT%"
echo     python -m modules.hemisphere_relabel "%out_dir%\<component>\obj" --from %RS_PROJECT_CRS% --to %RS_EXPORT_RELABEL_TO% --reason-env RS_EXPORT_RELABEL_REASON%RS_FLIGHT_LOG_ARG%
echo     python -m modules.export_oracle "%out_dir%\<component>\obj" --preset "%ObjParams%" --crs %RS_EXPORT_RELABEL_TO% --expect-type 2%RS_FLIGHT_LOG_ARG%
echo   export_deliverables.py --relabel-to does both itself after this exit.
echo ======================================================================
exit /b 7

:verify_component
set "comp=%~1"
call :verify_folder "%out_dir%\%comp%\obj" "%ObjParams%" %MeshType%
call :verify_folder "%out_dir%\%comp%\fbx" "%FbxParams%" %MeshType%
if defined RS_EXPORT_SKIP_PLY exit /b 0
call :verify_folder "%out_dir%\%comp%\ply" "%PlyParams%" %MeshType%
if defined RS_EXPORT_LOCAL exit /b 0
call :verify_folder "%out_dir%\%comp%\las" "%LasParams%" 1
exit /b 0

:: :verify_folder <folder> <preset> <coordinate type> - one oracle run.
:: Any non-zero exit is a refusal: 2 blocked, 4 the oracle could not read
:: what it was given (a folder that is not there is not a pass either).
:verify_folder
echo.
echo Verifying %~1
pushd "%RS_REPO_ROOT%"
if errorlevel 1 goto :verifyNoRoot
call %RS_PYTHON_CMD% -m modules.export_oracle "%~1" --preset "%~2" --expect-type %~3 %RS_ORACLE_FRAME%%RS_FLIGHT_LOG_ARG%
set "RS_ORACLE_RC=%errorlevel%"
popd
if "%RS_ORACLE_RC%" == "0" exit /b 0
echo   BLOCKED: the export oracle exited %RS_ORACLE_RC% for %~1
set "RS_EXPORT_BLOCKED=1"
exit /b 0

:verifyNoRoot
echo   BLOCKED: the checkout root is not reachable, so the export oracle
echo   cannot run: "%RS_REPO_ROOT%"
set "RS_EXPORT_BLOCKED=1"
exit /b 0

:exportBlocked
echo.
echo ======================================================================
echo EXPORT BLOCKED: the export oracle refused at least one folder above.
echo   Its reasons are the [BLOCK] lines above, each with what to do next.
echo   The files are left in %out_dir% for inspection;
echo   they are NOT a deliverable and nothing there may be published.
echo   Next, to export again (a non-empty format folder is refused):
echo     1. Move each blocked folder aside: rename %out_dir%\NAME\FORMAT
echo        to something like obj_blocked_YYYYMMDD.
echo     2. Fix what the [BLOCK] lines name.
echo     3. Run this script again.
echo   To check one folder again without exporting, from the checkout root:
echo     cd /d "%RS_REPO_ROOT%"
echo     %RS_PYTHON_CMD% -m modules.export_oracle "<folder>" --preset "<preset>" --expect-type N %RS_ORACLE_FRAME%%RS_FLIGHT_LOG_ARG%
echo ======================================================================
exit /b 6

:exportNotVerified
echo.
echo ======================================================================
echo EXPORT NOT VERIFIED: the export oracle (modules\export_oracle.py) did
echo   not run, because no Python interpreter was resolved.
if /I "%RS_PREFLIGHT%" == "off" echo   RS_PREFLIGHT=off looks for none: the preflight gate was bypassed.
echo   Nothing says the files in %out_dir% are in the frame and coordinate
echo   system their presets ask for. Before ANY of them is used, verify each
echo   format folder from the checkout root, e.g.
echo     cd /d "%RS_REPO_ROOT%"
if not defined RS_EXPORT_LOCAL echo     python -m modules.export_oracle "%out_dir%\<component>\obj" --preset "%ObjParams%" --crs %RS_PROJECT_CRS% --expect-type 2
if defined RS_EXPORT_LOCAL echo     python -m modules.export_oracle "%out_dir%\<component>\obj" --preset "%ObjParams%" --allow-local --expect-type 0
echo ======================================================================
if not defined RS_EXPORT_LOCAL exit /b 7
echo FRAME: LOCAL - exit 0: a local export is not publishable, and every
echo   publisher refuses coordinate type 0 on its own.
exit /b 0

:paramsMissing
echo ERROR: ExportDeliverables reads every export preset named above. Nothing
echo   was started. Restore the missing ones from the repository (git checkout).
exit /b 1

:crsMissing
echo ERROR: a georeferenced export needs its coordinate system, and RS_PROJECT_CRS
echo   is empty. Nothing was started. Without it every .rsInfo is labelled with
echo   whatever the project last held - NA165 H2060 went out labelled UTM 55N
echo   for a 2S dive. Either pin the CRS of the dive:
echo     set RS_PROJECT_CRS=epsg:NNNNN
echo   or, for a campaign that is deliberately NOT georeferenced, export it in
echo   the local frame (the Local_* presets, nothing publishable):
echo     set RS_ALLOW_UNPINNED_CRS=1
echo   export_deliverables.py takes --crs or a zone-tagged --flight-log, or
echo   --local-frame, and sets these itself.
exit /b 1

:relabelLocal
echo ERROR: RS_EXPORT_RELABEL_TO asks for a relabel and RS_ALLOW_UNPINNED_CRS=1
echo   for the local frame. Nothing was started. A local export has no
echo   hemisphere to correct: unset one of them.
exit /b 1

:relabelNotUtm
:: Quoted: the value is the operator's, not yet matched against the table.
echo ERROR: RS_EXPORT_RELABEL_TO "%RS_RELABEL_ASKED%" is not a WGS 84 UTM zone (epsg:326zz
echo   north, epsg:327zz south, zz 01-60). Nothing was started. The relabel swaps a
echo   zone for its other hemisphere's twin, which differs only by the
echo   10,000,000 m false northing; no other coordinate system has one. Set the
echo   dive's real CRS, e.g. set RS_EXPORT_RELABEL_TO=epsg:32653 for NA167.
exit /b 1

:relabelTwinNotPinned
echo ERROR: a relabel to %RS_EXPORT_RELABEL_TO% exports in its twin, and RS_PROJECT_CRS is
echo   "%RS_PROJECT_CRS%". Nothing was started. Pin the twin - the alignment's
echo   numbers are the nav's own only there (FINDINGS 2026-10-02):
echo     set RS_PROJECT_CRS=%RS_RELABEL_TWIN%
echo   export_deliverables.py --relabel-to %RS_EXPORT_RELABEL_TO% sets both itself.
exit /b 1

:relabelNoReason
echo ERROR: RS_EXPORT_RELABEL_TO is set and RS_EXPORT_RELABEL_REASON is empty.
echo   Nothing was started. The relabel edits the file the export oracle treats
echo   as RealityScan's own record, and its record says who decided it and why.
echo   Set the reason, or run export_deliverables.py --relabel-to, which sets it.
exit /b 1

:flightLogMissing
echo ERROR: RS_EXPORT_FLIGHT_LOG names a file that is not there. Nothing was
echo   started. The tail would relabel and verify against a flight log it
echo   cannot read. Set it to the dive's flight log, or unset it when nothing
echo   is relabelled (export_deliverables.py sets it for --relabel-to itself).
exit /b 1

:relabelNoFlightLog
echo ERROR: RS_EXPORT_RELABEL_TO is set and RS_EXPORT_FLIGHT_LOG is not. Nothing
echo   was started. Exported in the twin, the files hold the nav's own numbers -
echo   that is what makes the relabel exact - and only the nav envelope shows
echo   it: a wrong zone passes every other check. Set the dive's flight log:
echo     set RS_EXPORT_FLIGHT_LOG=D:\dive\raw\nav\flight_log_53N.txt
echo   export_deliverables.py --relabel-to requires --flight-log and sets it.
exit /b 1

:: :reasonBlank - RS_REASON_BLANK=1 when RS_EXPORT_RELABEL_REASON holds only
:: blanks. The reason is read here with DELAYED expansion, which substitutes
:: after cmd has parsed the line, so a double quote, ampersand or percent
:: sign in it cannot act; %RS_EXPORT_RELABEL_REASON% is expanded nowhere in
:: this script (the relabel reads it by name, --reason-env). Delayed
:: expansion stays local to this subroutine: elsewhere it would corrupt a
:: path holding an exclamation mark.
:reasonBlank
setlocal EnableDelayedExpansion
set "blank=1"
if not "!RS_EXPORT_RELABEL_REASON: =!" == "" set "blank="
endlocal & set "RS_REASON_BLANK=%blank%"
exit /b 0

:relabelNoTool
echo ERROR: RS_EXPORT_RELABEL_TO is set and modules\hemisphere_relabel.py is not in
echo   the checkout: "%RS_REPO_ROOT%". Nothing was started - an export nothing
echo   can relabel would stay labelled with the twin. Restore the file (git
echo   checkout), or run the script from a complete checkout.
exit /b 1

:keepUnclear
echo ERROR: RS_EXPORT_KEEP_PROJECT is set to something that is neither 1 nor 0.
echo   Nothing was started. Exactly 1 keeps the project - no residual sweep, no
echo   save; unset or 0 sweeps the residual "Model N" models and saves it.
echo   One of the two modifies the project, so say which.
exit /b 1

:meshSuffixBad
echo ERROR: RS_EXPORT_MESH_SUFFIX holds a character that is not a letter, a digit
echo   or an underscore. Nothing was started. It is expanded inside the quoted
echo   model name of every -exportModel line, where a double quote would end the
echo   quoting and hand the rest to cmd (hard rule 8); a blank counts too, such
echo   as the trailing one set X=v ^&^& script stores. Name the suffix of the
echo   deliverable mesh, e.g. set RS_EXPORT_MESH_SUFFIX=Smoothed_Textured, or
echo   unset it for ^<component^>_Simplified_Textured.
exit /b 1

:: :meshSuffix - RS_MESH_SUFFIX is RS_EXPORT_MESH_SUFFIX (Simplified_Textured
:: when unset or empty) when it holds only letters, digits and underscores,
:: and is removed otherwise. The value is read with DELAYED expansion, which
:: substitutes after cmd has parsed the line, so nothing in it can act here
:: (as in :reasonBlank). Every allowed character is deleted from a copy and
:: whatever is left is refused; a substitution ignores letter case, so the
:: 26 capitals delete the small letters as well. Only a clean value
:: crosses endlocal, where it is expanded with percent signs.
:meshSuffix
setlocal EnableDelayedExpansion
set "suffix=!RS_EXPORT_MESH_SUFFIX!"
if not defined suffix set "suffix=Simplified_Textured"
set "rest=!suffix!"
for %%C in (A B C D E F G H I J K L M N O P Q R S T U V W X Y Z 0 1 2 3 4 5 6 7 8 9 _) do if defined rest set "rest=!rest:%%C=!"
if defined rest set "suffix="
endlocal & set "RS_MESH_SUFFIX=%suffix%"
exit /b 0

:emptyList
echo ERROR: component name list "%name_list%" names NOTHING.
echo   Populate it from the merge report final_components before exporting.
exit /b 1

:exportsNotEmpty
echo ERROR: the format folders named above already hold files from an earlier
echo   export. Nothing was started. The census and the export oracle take every
echo   file there as this run's export, so one left in place is verified as
echo   this one - and fails the run with a remedy that cannot help, or goes out
echo   with it. Deliverables are never overwritten: move those folders aside,
echo   or export into an empty output directory.
exit /b 1

:: :check_empty <component> - every format folder this script exports into,
:: whichever frame runs (publish_batch takes any folder it finds). The path
:: travels quoted into a subroutine: expanded inside a parenthesised block,
:: a ")" in it would end the block early.
:check_empty
for %%K in (obj fbx ply las) do call :check_folder "%out_dir%\%~1\%%K"
exit /b 0

:: :check_folder <folder> - flags it when it holds any file, at any depth
:: (publish_cesium stages into a _cesium_local folder inside it). dir sets
:: errorlevel 1 when it finds no file.
:check_folder
if not exist "%~1\" exit /b 0
dir /a-d /b /s "%~1" >nul 2>&1
if errorlevel 1 exit /b 0
echo ERROR: %~1 already holds files from an earlier export.
set "stale_exports=1"
exit /b 0

:fail
echo ERROR: export workflow failed - see %ErrorsFile% and the RealityScan log
%RealityScan% -delegateTo %RS_INSTANCE% -quit
exit /b 1

:: :try_delete_model <name> - tolerant delete with the full double-wait
:: shape (a single short wait can race the instance and leave the previous
:: selection live for the delete - GenerateModel audit #4). Evidence files
:: are named per MODEL (spaces flattened) so nine sweep iterations cannot
:: overwrite each other's records (final review).
:try_delete_model
set "evname=%~1"
set "evname=%evname: =_%"
%RealityScan% -delegateTo %RS_INSTANCE% -selectModel "%~1"
if errorlevel 1 (
    echo NOTE: could not delegate -selectModel %~1 - skipping
    exit /b 0
)
ping -n 3 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
ping -n 2 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
if exist "%ErrorsFile%" (
    for %%A in ("%ErrorsFile%") do if %%~zA GTR 0 (
        move /y "%ErrorsFile%" "%ErrorPath%\expected_select_%RS_INSTANCE%_%evname%.txt" >nul
        exit /b 0
    )
)
%RealityScan% -delegateTo %RS_INSTANCE% -deleteSelectedModel
ping -n 3 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
ping -n 2 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
if exist "%ErrorsFile%" (
    for %%A in ("%ErrorsFile%") do if %%~zA GTR 0 (
        move /y "%ErrorsFile%" "%ErrorPath%\expected_delete_%RS_INSTANCE%_%evname%.txt" >nul
    )
)
echo   removed residual %~1
exit /b 0

:: :run - delegate one operation, double-wait, abort on reported error
:: (see AlignZone.bat for the rationale).
:run
%RealityScan% -delegateTo %RS_INSTANCE% %*
if errorlevel 1 (
    echo ERROR: Failed to delegate command: %*
    exit /b 1
)
ping -n 3 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
ping -n 2 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
if exist "%ErrorsFile%" (
    for %%A in ("%ErrorsFile%") do if %%~zA GTR 0 (
        echo ERROR: RealityScan reported a failure during: %*
        exit /b 1
    )
)
exit /b 0
