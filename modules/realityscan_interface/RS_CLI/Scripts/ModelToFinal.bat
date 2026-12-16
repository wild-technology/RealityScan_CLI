@echo off
setlocal EnableDelayedExpansion
:: Take an ALREADY-COMPUTED model through to final deliverables:
::   [color correction] -> [cull] -> texture -> [simplify] -> unwrap ->
::   reproject -> export -> save
::
:: This is the back half of the align-and-model chain, split out so it can
:: run against a scene whose mesh already exists (e.g. a Normal Detail
:: reconstruction computed interactively in the GUI). It NEVER calculates a
:: mesh and NEVER creates a new scene.
::
:: Arguments (all optional; sensible defaults applied when omitted):
::   %1 target instance      instance name, or * for "first available"
::                           (default: %RS_INSTANCE%, else *)
::   %2 export directory     where final model files are written (required
::                           unless export=none)
::   %3 final model name     base name for the exported model (default Final)
::   %4 texture preset       highpoly|8k|4x8k|16k|fixed100|fixed50
::                           (default 4x8k - the owner's 8K cap)
::   %5 simplify             true/false (default false)
::   %6 export format        obj|objmetric|fbx|glb|none (default obj)
::                           obj = stock preset, scale 100 (Unreal);
::                           objmetric = same OBJ at true scale 1.0
::   %7 cull polygons        true/false (default false)
::   %8 correct colors       true/false (default false)
::   %9 source model name    model to start from; omit to use the model that
::                           is already selected in the scene
::   RS_PROJECT_CRS          (environment; finish_model.py --crs sets it)
::                           authority:id pinned as the project AND output
::                           coordinate system before the export, so the
::                           .rsInfo names the dive's CRS
::
:: FRAME: LOCAL. Every export preset this script picks is coordinate type 0,
:: RealityScan's local scene frame (testing\test_export_wiring.py holds them
:: to it): what it writes is for engines and inspection and is NEVER
:: publishable - NA167 H2075 shipped 61 such exports as deliverables
:: (2026-10-01). After the export and the save, modules\export_oracle.py
:: verifies the export folder against the preset as a local export, and
:: the result says FRAME: LOCAL. A BLOCK exits 6 (the scene is saved and
:: the files are left for inspection). With no interpreter (RS_PREFLIGHT=off
:: looks for none) the run says EXPORT NOT VERIFIED and still exits 0: a
:: local export is refused by every publisher on its own, and
:: finish_model.py verifies it again. The oracle reads the WHOLE export
:: folder against this one preset, so give each run a folder of its own.
::
:: SAFETY: this script attaches to a RUNNING instance. It deliberately does
:: NOT call startRealityScan.bat, because that script issues
:: "-newScene -deleteAutosave" when it finds an instance already running,
:: which would destroy the live scene this workflow exists to finish.

:: Record whether the CALLER set RS_INSTANCE, before SetVariables.bat does.
:: SetVariables.bat runs "if not defined RS_INSTANCE set RS_INSTANCE=RS1"
:: unconditionally, so after that call RS_INSTANCE is ALWAYS defined and any
:: later "if defined RS_INSTANCE" test is dead code.
set "RS_INSTANCE_FROM_CALLER="
if defined RS_INSTANCE set "RS_INSTANCE_FROM_CALLER=1"

echo Reading default variables
:: Names this script to the preflight gate SetVariables.bat ends with, and
:: carries the gate's verdict out (2 blocked, 3 RealityScan absent, 4 usage).
:: attach: this script never boots an instance, so the gate must not judge
:: a first launch, and must not measure the instance this checkout WOULD
:: boot (RS_INSTANCE) in place of the one being driven (RS_TARGET).
set "RS_WORKFLOW=%~nx0"
set "RS_PREFLIGHT_MODE=attach"
call "%~dp0SetVariables.bat"
if errorlevel 1 exit /b %errorlevel%
set "MetadataDir=%Metadata%"

:: ---------------------------------------------------------------- args
if not "%~1" == "" ( set "RS_TARGET=%~1" ) else ( if defined RS_INSTANCE_FROM_CALLER ( set "RS_TARGET=%RS_INSTANCE%" ) else ( set "RS_TARGET=*" ) )
set "export_dir=%~2"
if "%~3" == "" ( set "final_name=Final" ) else ( set "final_name=%~3" )
:: Default preset 4x8k per the owner's 8K cap (2026-07-31, reaffirmed for
:: this script 2026-08-07): both texture passes limited to 4 x 8192, matching
:: GenerateModel.bat. "highpoly" (2 x 16K) remains available explicitly for
:: the rare consumer that wants single big pages.
if "%~4" == "" ( set "tex_preset=4x8k" ) else ( set "tex_preset=%~4" )
if "%~5" == "" ( set "simplify_model=false" ) else ( set "simplify_model=%~5" )
if "%~6" == "" ( set "export_format=obj" ) else ( set "export_format=%~6" )
if "%~7" == "" ( set "cull_polygons=false" ) else ( set "cull_polygons=%~7" )
if "%~8" == "" ( set "correct_colors=false" ) else ( set "correct_colors=%~8" )
set "source_model=%~9"
:: One token or nothing: a CRS of blanks would be pinned as one.
set "RS_EXPORT_CRS="
if defined RS_PROJECT_CRS for /f "tokens=1" %%C in ("%RS_PROJECT_CRS%") do set "RS_EXPORT_CRS=%%C"
set "RS_PROJECT_CRS=%RS_EXPORT_CRS%"

:: Resolve the texture preset to one of the repo's parameter XMLs.
set "TexParams="
if /i "%tex_preset%" == "highpoly"  set "TexParams=%MetadataDir%\Texturing_HighPolyTexture.xml"
if /i "%tex_preset%" == "8k"        set "TexParams=%MetadataDir%\Texturing_MaxTextureCount1_8k.xml"
if /i "%tex_preset%" == "4x8k"      set "TexParams=%MetadataDir%\Texturing_MaxTextureCount4_8k.xml"
if /i "%tex_preset%" == "16k"       set "TexParams=%MetadataDir%\Texturing_MaxTextureCount1_16k.xml"
if /i "%tex_preset%" == "fixed100"  set "TexParams=%MetadataDir%\Texturing_FixedTexelSize100perQuality.xml"
if /i "%tex_preset%" == "fixed50"   set "TexParams=%MetadataDir%\Texturing_FixedTexelSize50perQuality.xml"
:: NOTE: every failure below jumps to a label that ends in a single-line
:: "exit /b 1". A multi-statement parenthesized block containing exit /b
:: returns 0 to the process caller, which would make these guards silent.
if not defined TexParams goto :badPreset
if not exist "%TexParams%" goto :noTexParams

:: 80% per pass (owner 2026-08-07), matching GenerateModel.bat's
:: SimplifySmooth: 0.80^4 ~ 41% of input triangles over the four passes.
:: The previous SimplifyAutomationParams.xml (70%, ~24%) produced the
:: 2026-08-04 ON2026 deliverable; the presets differ ONLY in
:: mvsFltTargetTrisCountRel.
set "SimplifyParams=%MetadataDir%\SimplifySmooth_80per_Params.xml"
set "ReprojParams=%MetadataDir%\ReprojectionParams.xml"

:: The UV layout of the FINAL model comes from the unwrap preset, not from
:: the texture preset - with simplify on, the exported model is the
:: simplified one and it is unwrapped fresh. The stock
:: Unwrapping_Simplified.xml is 1 x 16384, which would silently override a
:: caller who asked for multiple smaller pages (and 16k exceeds the maximum
:: texture size a lot of engines accept). Match the unwrap to the texture
:: preset so "4x8k" means 4x8k all the way to the exported file.
set "UnwrapSimplified=%MetadataDir%\Unwrapping_Simplified.xml"
if /i "%tex_preset%" == "4x8k" set "UnwrapSimplified=%MetadataDir%\Unwrapping_Simplified_4x8k.xml"
if not exist "%UnwrapSimplified%" goto :noUnwrapParams

:: Resolve the export format to an extension + parameter XML.
set "ExportExt="
set "ExportParams="
if /i "%export_format%" == "obj" ( set "ExportExt=obj" & set "ExportParams=%MetadataDir%\ModelExportParamsObj.xml" )
:: objmetric = the same OBJ at TRUE SCALE. Every stock export preset scales
:: up (100 for the Unreal presets, 10 for GLB), which is right for engines
:: and wrong for survey/GIS work: an ON2026 export at scale 100 put vertex 0
:: at -179.90 1101.54 43.67 where the local frame is metres. Without this
:: branch ModelExportParamsObj_Metric.xml is unreachable dead config.
if /i "%export_format%" == "objmetric" ( set "ExportExt=obj" & set "ExportParams=%MetadataDir%\ModelExportParamsObj_Metric.xml" )
if /i "%export_format%" == "fbx" ( set "ExportExt=fbx" & set "ExportParams=%MetadataDir%\ModelExportParamsFBX_U1V1_material.xml" )
if /i "%export_format%" == "glb" ( set "ExportExt=glb" & set "ExportParams=%MetadataDir%\ModelExportParamsGLB.xml" )
if /i "%export_format%" == "none" ( set "ExportExt=" & set "ExportParams=" & goto :formatOk )
if not defined ExportExt goto :badFormat
if "%export_dir%" == "" goto :noExportDir
if not exist "%export_dir%" mkdir "%export_dir%"
:formatOk

set "CULL_BOOL="
if /i "%cull_polygons%" == "true" set CULL_BOOL=1
set "SIMPLIFY_BOOL="
if /i "%simplify_model%" == "true" set SIMPLIFY_BOOL=1
set "COLOR_BOOL="
if /i "%correct_colors%" == "true" set COLOR_BOOL=1

echo.
echo === ModelToFinal ===
echo Target instance : %RS_TARGET%
echo Source model    : %source_model%
echo Correct colors  : %correct_colors%
echo Cull polygons   : %cull_polygons%
echo Texture preset  : %tex_preset% (%TexParams%)
echo Simplify        : %simplify_model%
echo Unwrap (final)  : %UnwrapSimplified%
echo Export          : %export_format%  -^> %export_dir%
echo Final name      : %final_name%
echo Frame           : LOCAL, coordinate type 0 - not publishable
if defined RS_PROJECT_CRS echo Coordinate sys. : %RS_PROJECT_CRS% - pinned before the export
if not defined RS_PROJECT_CRS echo Coordinate sys. : not pinned - the .rsInfo names whatever the project holds
echo.

:: ------------------------------------------------------- attach safely
:: Only ever attach to an instance that already exists. Never boot one and
:: never reset a scene from here.
%RealityScan% -getStatus %RS_TARGET% >nul 2>&1
if errorlevel 1 goto :noInstance

echo Waiting for any in-flight operation on %RS_TARGET% to finish...
%RealityScan% -waitCompleted %RS_TARGET%
ping -n 2 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_TARGET%

:: App-global pins, now that the instance is known to answer and is idle,
:: and before the first operation that depends on them.
echo Applying app pins to %RS_TARGET%
call :applyPins || goto :pinsFailed

:: ------------------------------------------------------------ workflow
if not "%source_model%" == "" (
    echo Selecting source model "%source_model%"
    call :run -selectModel "%source_model%" || goto :fail
)

if defined COLOR_BOOL (
    echo Correcting image colors
    call :run -correctColors || goto :fail
)

if defined CULL_BOOL (
    echo Culling polygons
    call :run -cleanModel || goto :fail
    call :run -renameSelectedModel "CullTemp1" || goto :fail

    call :run -selectLargeTrianglesRel 20 || goto :fail
    call :run -removeSelectedTriangles || goto :fail
    call :run -renameSelectedModel "CullTemp2" || goto :fail

    call :run -cleanModel || goto :fail
    call :run -renameSelectedModel "Culled" || goto :fail

    call :run -selectModel "CullTemp1" || goto :fail
    call :run -deleteSelectedModel || goto :fail
    call :run -selectModel "CullTemp2" || goto :fail
    call :run -deleteSelectedModel || goto :fail
    call :run -selectModel "Culled" || goto :fail
)

echo Texturing model
call :run -calculateTexture "%TexParams%" || goto :fail
call :run -renameSelectedModel "HighPolyTextured" || goto :fail
set "final_source=HighPolyTextured"

if not defined SIMPLIFY_BOOL goto :exportStage

echo Simplifying model - four simplify/clean passes
for /L %%I in (1,1,3) do (
    call :run -simplify "%SimplifyParams%" || goto :fail
    call :run -renameSelectedModel "SimplifyPass%%IRaw" || goto :fail
    call :run -cleanModel || goto :fail
    call :run -renameSelectedModel "SimplifyPass%%IClean" || goto :fail
)
call :run -simplify "%SimplifyParams%" || goto :fail
call :run -renameSelectedModel "SimplifyPass4Raw" || goto :fail
call :run -cleanModel || goto :fail
call :run -renameSelectedModel "Simplified" || goto :fail

echo Deleting intermediate simplification models
for /L %%I in (1,1,3) do (
    call :run -selectModel "SimplifyPass%%IRaw" || goto :fail
    call :run -deleteSelectedModel || goto :fail
    call :run -selectModel "SimplifyPass%%IClean" || goto :fail
    call :run -deleteSelectedModel || goto :fail
)
call :run -selectModel "SimplifyPass4Raw" || goto :fail
call :run -deleteSelectedModel || goto :fail

echo Unwrapping simplified model
call :run -selectModel "Simplified" || goto :fail
call :run -unwrap "%UnwrapSimplified%" || goto :fail

echo Reprojecting texture onto simplified model
call :run -reprojectTexture "HighPolyTextured" "Simplified" "%ReprojParams%" || goto :fail
:: Re-select the reprojection TARGET explicitly before renaming. -reproject-
:: Texture takes source and result as arguments and does not document which
:: of the two it leaves selected, so renaming "whatever is selected" could
:: rename the source. GenerateModel.bat does the same re-select for the same
:: reason.
call :run -selectModel "Simplified" || goto :fail
call :run -renameSelectedModel "SimplifiedTextured" || goto :fail
set "final_source=SimplifiedTextured"

:exportStage
:: The CRS, when given, before the final select: the .rsInfo names the
:: project's coordinate system, and a project carries a LIST of them across
:: cruises (NA165 H2060 exported under a leftover 55N for a 2S dive).
if /i "%export_format%" == "none" goto :exportSelect
if not defined RS_PROJECT_CRS goto :exportSelect
echo Pinning project and output coordinate system to %RS_PROJECT_CRS%
call :run -setProjectCoordinateSystem %RS_PROJECT_CRS% || goto :fail
call :run -setOutputCoordinateSystem %RS_PROJECT_CRS% || goto :fail
:exportSelect
echo Selecting final model "%final_source%"
call :run -selectModel "%final_source%" || goto :fail
call :run -renameSelectedModel "%final_name%" || goto :fail

if "%export_format%" == "none" goto :saveProject
if /i "%export_format%" == "none" goto :saveProject

echo Exporting %final_name%.%ExportExt% to %export_dir%
call :run -exportSelectedModel "%export_dir%\%final_name%.%ExportExt%" "%ExportParams%" || goto :fail

:saveProject
:: RS_SAVE_PATH is an environment variable rather than a 10th positional
:: argument because cmd only exposes %1-%9, and because a path is exactly the
:: kind of value that must not be squeezed through argument splitting.
:: Bare -save writes back to the project's original location; with no original
:: location (a scene built interactively and never saved) that has nothing to
:: write to, so prefer an explicit path.
if defined RS_SAVE_PATH (
    echo Saving project as "%RS_SAVE_PATH%"
    call :run -save "%RS_SAVE_PATH%" || goto :fail
) else (
    echo Saving project to its original location
    call :run -save || goto :fail
)
if /i "%export_format%" == "none" goto :completed

:: VERIFICATION, after the save (hours of texturing are kept whatever the
:: verdict) and before success is reported. The interpreter is the one the
:: preflight gate ran on, by SetVariables.bat's contract: pushd the
:: checkout root, call, errorlevel into a variable before popd.
if not defined RS_PYTHON_CMD goto :exportNotVerified
set "RS_ORACLE_CRS="
if defined RS_PROJECT_CRS set "RS_ORACLE_CRS=--crs %RS_PROJECT_CRS%"
echo Verifying the export in %export_dir%
pushd "%RS_REPO_ROOT%"
if errorlevel 1 goto :verifyNoRoot
call %RS_PYTHON_CMD% -m modules.export_oracle "%export_dir%" --preset "%ExportParams%" --allow-local %RS_ORACLE_CRS%
set "RS_ORACLE_RC=%errorlevel%"
popd
if not "%RS_ORACLE_RC%" == "0" goto :exportBlocked
echo FRAME: LOCAL - %final_name%.%ExportExt% verified as a local export (coordinate
echo   type 0, RealityScan's local scene frame). It is NOT publishable to
echo   Cesium or Nira; ExportDeliverables.bat makes the deliverables.

:completed
echo.
echo ModelToFinal completed successfully.
exit /b 0

:fail
echo.
echo ERROR: ModelToFinal failed - see the RealityScan log at
echo        %%LOCALAPPDATA%%\Temp\RealityScan.log
echo        The instance was left running and the scene untouched by teardown.
exit /b 1

:pinsFailed
echo.
echo ERROR: the app pins were not applied to %RS_TARGET% - no operation of
echo        this workflow was delegated to it. The instance was left running
echo        and its scene untouched.
exit /b 1

:badPreset
echo ERROR: unknown texture preset "%tex_preset%" - use highpoly^|8k^|4x8k^|16k^|fixed100^|fixed50
exit /b 1

:noTexParams
echo ERROR: texture parameter file not found: %TexParams%
exit /b 1

:noUnwrapParams
echo ERROR: unwrap parameter file not found: %UnwrapSimplified%
exit /b 1

:badFormat
echo ERROR: unknown export format "%export_format%" - use obj^|objmetric^|fbx^|glb^|none
exit /b 1

:noExportDir
echo ERROR: an export directory is required unless the export format is "none"
exit /b 1

:noInstance
echo ERROR: no reachable RealityScan instance "%RS_TARGET%".
echo        This workflow attaches to a running instance whose mesh is already
echo        computed; it does not start one and never resets a scene. Boot an
echo        instance and load the project first, or pass the right instance name.
exit /b 1

:exportBlocked
echo.
echo ======================================================================
echo EXPORT BLOCKED: the export oracle exited %RS_ORACLE_RC% for %export_dir%.
echo   Its reasons are the [BLOCK] lines above, each with what to do next.
echo   The project was saved and the files are left for inspection; the
echo   export is NOT a usable model. The oracle reads the whole folder against
echo   this run's preset: an earlier export of another name or format in the
echo   same folder is judged too, so give each run a folder of its own. To
echo   verify again from the checkout root:
echo     cd /d "%RS_REPO_ROOT%"
echo     %RS_PYTHON_CMD% -m modules.export_oracle "%export_dir%" --preset "%ExportParams%" --allow-local %RS_ORACLE_CRS%
echo ======================================================================
exit /b 6

:verifyNoRoot
echo ERROR: the checkout root is not reachable, so the export oracle cannot
echo   run: "%RS_REPO_ROOT%". The project was saved; the export is NOT
echo   verified.
exit /b 6

:exportNotVerified
echo.
echo ======================================================================
echo EXPORT NOT VERIFIED: the export oracle (modules\export_oracle.py) did
echo   not run, because no Python interpreter was resolved.
if /I "%RS_PREFLIGHT%" == "off" echo   RS_PREFLIGHT=off looks for none: the preflight gate was bypassed.
echo   Verify the export before it is used, from the checkout root:
echo     cd /d "%RS_REPO_ROOT%"
echo     python -m modules.export_oracle "%export_dir%" --preset "%ExportParams%" --allow-local
echo FRAME: LOCAL - exit 0: this script's presets are all coordinate type 0,
echo   which every publisher refuses on its own; nothing unverified here can
echo   leave as a deliverable.
echo ======================================================================
goto :completed

:: ------------------------------------------------------------------
:: :run <command...> - delegate one operation to %RS_TARGET%, wait for it
:: to finish, and fail if RealityScan reported an error.
::
:: Same delegate/grace/double-waitCompleted contract as the other workflow
:: scripts (delegated commands are queued, and -waitCompleted can return
:: prematurely when it runs before the instance picks the command up).
::
:: Error gate: an instance that was started from the GUI has no
:: ErrorWriter.bat process hook, so errors_<instance>.txt does not exist for
:: it. Instead this reads the "lastError:" field that -getStatus prints, and
:: still honours the marker file when one IS present (CLI-booted instances).
:: ------------------------------------------------------------------
:run
:: Baseline BOTH fields first. lastError is STICKY between operations
:: (a failed -save left lastError:-2113863583 across four idle polls), so
:: gating on lastError alone blames this command for someone else's error.
:: And "rev" tracks scene MUTATIONS, not operations - live-probed
:: 2026-08-07: a failed -selectModel left rev unchanged (11 -> 11) while
:: setting lastError 0x80070057 through the process trigger. So "rev
:: advanced" cannot be the only failure signal either. The gate below:
::   lastError changed to non-zero  -> OUR failure (rev irrelevant)
::   same non-zero code, rev moved  -> failure (conservative)
::   same non-zero code, same rev   -> stale carry-over, warn + continue
call :readstat
set "RS_REV0=%RS_REV%"
set "RS_LASTERR0=%RS_LASTERR%"

%RealityScan% -delegateTo %RS_TARGET% %*
if errorlevel 1 goto :runDelegateFailed
ping -n 3 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_TARGET%
ping -n 2 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_TARGET%

:: Marker-file gate. Only meaningful when we are actually talking to the
:: instance that owns that marker file. Attached to a foreign instance via
:: "*", errors_RS1.txt belongs to somebody else and is never cleared by us
:: (RealityScanCLI._clear_markers only runs inside run_batch_script, which
:: this script deliberately does not use), so a stale non-empty file would
:: abort our FIRST operation on an unrelated error.
if not "%RS_TARGET%" == "%RS_INSTANCE%" goto :statusGate
if not exist "%ErrorPath%\errors_%RS_INSTANCE%.txt" goto :statusGate
for %%A in ("%ErrorPath%\errors_%RS_INSTANCE%.txt") do if %%~zA GTR 0 goto :runMarkerErr

:statusGate
call :readstat
:: Silence is not success: an empty status from a VANISHED instance means
:: it died or was closed mid-operation - especially poisonous on the final
:: -save, which would otherwise report "completed successfully" over a
:: crash (clean-sweep 2026-08-07). Distinguish "no status text" (benign,
:: instance idle-and-quiet) from "instance gone" via the getStatus
:: errorlevel that :readstat just recorded.
if not defined RS_STATUS (
    if not "%RS_STAT_RC%" == "0" goto :runInstanceGone
    goto :runOk
)
if "%RS_LASTERR%" == "" goto :runOk
if "%RS_LASTERR%" == "0" goto :runOk
if not "%RS_LASTERR%" == "%RS_LASTERR0%" goto :runNewErr
if not "%RS_REV%" == "%RS_REV0%" goto :runNewErr
goto :runStaleErr

:runNewErr
echo ERROR: RealityScan reported lastError:%RS_LASTERR% (was %RS_LASTERR0%, rev %RS_REV0%-^>%RS_REV%) during: %*
exit /b 1

:runInstanceGone
echo ERROR: instance %RS_TARGET% VANISHED during: %*
echo        getStatus no longer answers - the instance crashed or was
echo        closed mid-operation. The operation result is UNKNOWN.
exit /b 1

:runStaleErr
echo WARNING: stale lastError:%RS_LASTERR% carried over from an earlier
echo          operation (rev unchanged at %RS_REV%) - not attributing it to: %*
goto :runOk

:runOk
exit /b 0

:runDelegateFailed
echo ERROR: Failed to delegate command: %*
exit /b 1

:runMarkerErr
echo ERROR: RealityScan reported a failure during: %*
exit /b 1

:: ------------------------------------------------------------------
:: :readstat - set RS_STATUS / RS_REV / RS_LASTERR from -getStatus.
:: Delayed expansion throughout: the status line contains a literal '%'
:: (progress:50.0%) which must not be reinterpreted at parse time.
:: ------------------------------------------------------------------
:readstat
set "RS_STATUS="
set "RS_REV="
set "RS_LASTERR="
set "RS_STAT_RC=1"
for /f "usebackq tokens=*" %%S in (`%RealityScan% -getStatus %RS_TARGET% 2^>nul`) do set "RS_STATUS=%%S"
:: Existence probe, separate from the capture: for /f eats the errorlevel.
%RealityScan% -getStatus %RS_TARGET% >nul 2>&1
if not errorlevel 1 set "RS_STAT_RC=0"
if not defined RS_STATUS exit /b 0
echo !RS_STATUS! | %SystemRoot%\System32\find.exe "rev:" >nul
if not errorlevel 1 (
    set "RS_TMP=!RS_STATUS:*rev:=!"
    for /f "tokens=1 delims= " %%R in ("!RS_TMP!") do set "RS_REV=%%R"
)
echo !RS_STATUS! | %SystemRoot%\System32\find.exe "lastError:" >nul
if not errorlevel 1 (
    set "RS_TMP=!RS_STATUS:*lastError:=!"
    for /f "tokens=1 delims= " %%E in ("!RS_TMP!") do set "RS_LASTERR=%%E"
)
exit /b 0

:: :applyPins - push the app-global pins into %RS_TARGET%, attach mode.
::
:: WHY: the settings every workflow depends on (autosave off, the process
:: hook armed, ...) were pinned only on the boot line of
:: startRealityScan.bat, which an attach script never runs: the instance
:: kept whatever it was started with or a GUI session had changed since
:: (rs-reference 03 sec. 1.6). The list is Metadata\AppSettingsPins.xml and
:: is asked for through   rs_preflight --pins --mode attach   - one
:: key=value per line, NEVER by parsing the xml here: whether pins reach an
:: instance someone else started is a POLICY (RS_PREFLIGHT_REPAIR
:: hybrid/refuse keep them off it), and a for /f over the file would apply
:: them all whatever the policy said. So no pins with exit 0 is the policy
:: speaking; a non-zero exit is an error. Each pin goes through this
:: script's own :run, one per -delegateTo.
:: Bypassed (RS_PREFLIGHT=off), it says so and skips: the instance keeps
:: what it holds. No interpreter WITHOUT the bypass means the gate did not
:: pass in this script (it leaves RS_PYTHON_CMD behind when it does): an
:: error, not a skip.
::
:: THE ONE DELIVERY for this script. A Python launcher that starts it
:: (RealityScanCLI.run_attach_script) does not send the pins as well: the
:: attach_pins flag on this script's row of rs_preflight.WORKFLOWS tells
:: it not to, because a pin sent twice hides a refusal - the launcher's
:: copy is unverified, and an error it left standing is one this script's
:: own :run can no longer tell from its own. Take this subroutine out and
:: nothing pins the instance; testing\test_bat_preflight_gate.py holds
:: the flag and the subroutine together.
:applyPins
if /I "%RS_PREFLIGHT%" == "off" goto :pinsBypassed
if not defined RS_PYTHON_CMD goto :pinsNoInterpreter
:: Through a file, not a for /f over the command: for /f loses the exit
:: code, and its cmd /c strips the quotes of an interpreter path that
:: contains parentheses ("Program Files (x86)"). The file sits in a
:: directory THIS run created - mkdir fails on a name that is taken. Two
:: scripts started in the same second draw the same %RANDOM%, and with a
:: shared file one would read the other's list, or find it already deleted
:: and take "no lines" for "no pins".
set /a RS_PINS_TRIES=0
:pinsTempDir
set /a RS_PINS_TRIES+=1
if %RS_PINS_TRIES% GTR 5 goto :pinsNoTemp
set "RS_PINS_DIR=%TEMP%\rs_preflight_pins_%RANDOM%%RANDOM%"
mkdir "%RS_PINS_DIR%" 2>nul
if errorlevel 1 goto :pinsTempDir
set "RS_PINS_FILE=%RS_PINS_DIR%\pins.txt"
pushd "%RS_REPO_ROOT%"
if errorlevel 1 goto :pinsNoRoot
call %RS_PYTHON_CMD% -m modules.rs_preflight --pins --mode attach >"%RS_PINS_FILE%"
set "RS_PINS_RC=%errorlevel%"
popd
if not "%RS_PINS_RC%" == "0" goto :pinsListFailed
set /a RS_PINS_APPLIED=0
for /f "usebackq delims=" %%P in ("%RS_PINS_FILE%") do (
    echo   -set %%P
    call :run -set "%%P" || goto :pinsSetFailed
    set /a RS_PINS_APPLIED+=1
)
del "%RS_PINS_FILE%" >nul 2>&1
rmdir "%RS_PINS_DIR%" >nul 2>&1
if %RS_PINS_APPLIED% GTR 0 goto :pinsApplied
echo App pins: none for an attached instance - RS_PREFLIGHT_REPAIR keeps them
echo   off an instance that was already running. %RS_TARGET% keeps the app
echo   settings it holds.
exit /b 0

:pinsApplied
echo Applied %RS_PINS_APPLIED% app pin(s) to %RS_TARGET% [attach]
exit /b 0

:pinsBypassed
echo App pins: SKIPPED - RS_PREFLIGHT=off. %RS_TARGET% keeps the app settings it holds.
exit /b 0

:pinsNoInterpreter
echo ERROR: the app pins cannot be listed: no interpreter was resolved, so the
echo   preflight gate did not pass in this script either (it leaves
echo   RS_PYTHON_CMD behind when it does). %RS_TARGET% was not touched.
exit /b 1

:pinsNoRoot
rmdir "%RS_PINS_DIR%" >nul 2>&1
echo ERROR: the checkout root is not reachable, so rs_preflight --pins cannot
echo   run: "%RS_REPO_ROOT%"
exit /b 1

:pinsNoTemp
echo ERROR: no directory for the app pins list could be created under
echo   "%TEMP%"
echo   Check that TEMP names a directory this account can write to.
exit /b 1

:pinsListFailed
del "%RS_PINS_FILE%" >nul 2>&1
rmdir "%RS_PINS_DIR%" >nul 2>&1
echo ERROR: the app pins could not be listed - rs_preflight --pins exited
echo   %RS_PINS_RC%, and its message is above. 2 means
echo   Metadata\AppSettingsPins.xml is missing or broken. To see it again:
echo     cd /d "%RS_REPO_ROOT%"
echo     %RS_PYTHON_CMD% -m modules.rs_preflight --pins --mode attach
exit /b 1

:pinsSetFailed
del "%RS_PINS_FILE%" >nul 2>&1
rmdir "%RS_PINS_DIR%" >nul 2>&1
exit /b 1
