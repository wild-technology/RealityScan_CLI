:: ARCHIVED 2026-10-04 - owner answer 2026-10-04 ("yes": archive the other
:: one-off scripts, HANDOFF 2026-10-03 decision 10).
:: The pre-consolidation align-and-model workflow, DEPRECATED since
:: 2026-07-23 (its own header below) and kept only for
:: testing/run_zone9_tests.py, the 2026-07-21 zone_9 CLAHE A/B harness,
:: archived with it in archive/campaign_drivers/. It also runs
:: -exportXMPForSelectedComponent, which writes poses beside the images
:: (hard rule 0). Its rs_preflight.WORKFLOWS row and the tests that ran
:: it were removed with the move; the launch guard still refuses it by
:: name. The body carries the 2026-10-02/03 ports (the gate,
:: :applyReconstruction, AlignZone all-keys loop).
:: Everything below this header is the file as it left Scripts, byte for
:: byte. FINDINGS 2026-10-04 [HARNESS].
@echo off
setlocal
:: DEPRECATED (2026-07-23): production zone alignment now uses
:: AlignZone.bat (exports ALL components, applies AlignmentParams.xml)
:: and model generation moved to GenerateModel.bat. This script remains
:: only for testing/run_zone9_tests.py; do not build new workflows on it.
::
:: Align a folder of images in RealityScan and optionally generate, cull,
:: texture, and simplify the model.
::
:: Arguments (all optional; prompted for when omitted):
::   %1 input image directory        %2 component output directory
::   %3 flight log path (or "")      %4 flight log params xml (or "")
::   %5 generate model (true/false)  %6 cull polygons (true/false)
::   %7 scene/component name         %8 texture model (true/false)
::   %9 simplify model (true/false)
::
:: Every RealityScan operation goes through the :run subroutine, which
:: delegates to the %RS_INSTANCE% headless instance, waits for completion,
:: and aborts the workflow if RealityScan's process trigger reported an
:: error (see startRealityScan.bat and ErrorWriter.bat).

echo Reading default variables
:: Names this script to the preflight gate SetVariables.bat ends with, and
:: carries the gate's verdict out (2 blocked, 3 RealityScan absent, 4 usage).
set "RS_WORKFLOW=%~nx0"
call "%~dp0SetVariables.bat"
if errorlevel 1 exit /b %errorlevel%
set "MetadataDir=%Metadata%"
:: The canonical file only: this deprecated script never honoured
:: RS_ALIGN_PARAMS, and its rs_preflight.WORKFLOWS row scopes it that way.
set "AlignmentParams=%MetadataDir%\AlignmentParams.xml"
set "HighModelTexture=%MetadataDir%\Texturing_HighPolyTexture.xml"
set "SimplifiedModelTexture=%MetadataDir%\Texturing_SimplifiedTexture.xml"
set "SimplifyParams=%MetadataDir%\SimplifyAutomationParams.xml"
set "UnwrapSimplified=%MetadataDir%\Unwrapping_Simplified.xml"

:: Per-instance marker files written by RealityScan / ErrorWriter.bat
set "ResultsLog=%ErrorPath%\results_%RS_INSTANCE%.log"
set "ErrorsFile=%ErrorPath%\errors_%RS_INSTANCE%.txt"

echo Setting workflow variables

if [%1] == [] (
    set /P input_dir="Image Input Directory: "
) else (
    set "input_dir=%~1"
)

if [%2] == [] (
    set /P output_dir="Component Output Directory: "
) else (
    set "output_dir=%~2"
)

if [%3] == [] (
    set /P flight_log_dir="Path to Flight Log (or empty if no flight log): "
) else (
    set "flight_log_dir=%~3"
)

if not "%flight_log_dir%" == "" if [%4] == [] (
    set /P flight_log_params_dir="Path to Flight Log Params: "
) else (
    set "flight_log_params_dir=%~4"
)

:: CHOICE results are read with "if errorlevel 2" (N) immediately after the
:: prompt instead of %ERRORLEVEL% inside a parenthesized block, which would
:: expand at parse time and always see a stale value.
if not [%5] == [] ( set "generate_model=%~5" & goto :haveGenerate )
CHOICE /C YN /M "Generate Model"
if errorlevel 2 ( set "generate_model=false" ) else ( set "generate_model=true" )
:haveGenerate

set "GENERATE_MODEL_BOOL="
if /i "%generate_model%" == "true" set GENERATE_MODEL_BOOL=1
if /i "%generate_model%" == "y" set GENERATE_MODEL_BOOL=1
if "%generate_model%" == "1" set GENERATE_MODEL_BOOL=1

:: scene_name is needed for the final -save even when no model is generated
if not [%7] == [] ( set "scene_name=%~7" & goto :haveSceneName )
set /P scene_name="Scene name: "
:haveSceneName

if not [%6] == [] ( set "cull_polygons=%~6" & goto :haveCull )
if not defined GENERATE_MODEL_BOOL ( set "cull_polygons=false" & goto :haveCull )
CHOICE /C YN /M "Cull Polygons"
if errorlevel 2 ( set "cull_polygons=false" ) else ( set "cull_polygons=true" )
:haveCull

if not [%8] == [] ( set "texture_model=%~8" & goto :haveTexture )
if not defined GENERATE_MODEL_BOOL ( set "texture_model=false" & goto :haveTexture )
CHOICE /C YN /M "Texture"
if errorlevel 2 ( set "texture_model=false" ) else ( set "texture_model=true" )
:haveTexture

if not [%9] == [] ( set "simplify_model=%~9" & goto :haveSimplify )
if not defined GENERATE_MODEL_BOOL ( set "simplify_model=false" & goto :haveSimplify )
CHOICE /C YN /M "Simplify"
if errorlevel 2 ( set "simplify_model=false" ) else ( set "simplify_model=true" )
:haveSimplify

echo Input Directory: %input_dir%
echo Output Directory: %output_dir%
echo Flight Log Directory: %flight_log_dir%
echo Flight Log Params Directory: %flight_log_params_dir%
echo Generate Model: %generate_model%
echo Cull Polygons: %cull_polygons%
echo Scene Name: %scene_name%
echo Texture Model: %texture_model%
echo Simplify Model: %simplify_model%

set "CULL_POLYGONS_BOOL="
if /i "%cull_polygons%" == "true" set CULL_POLYGONS_BOOL=1
if /i "%cull_polygons%" == "y" set CULL_POLYGONS_BOOL=1
if "%cull_polygons%" == "1" set CULL_POLYGONS_BOOL=1

set "TEXTURE_MODEL_BOOL="
if /i "%texture_model%" == "true" set TEXTURE_MODEL_BOOL=1
if /i "%texture_model%" == "y" set TEXTURE_MODEL_BOOL=1
if "%texture_model%" == "1" set TEXTURE_MODEL_BOOL=1

set "SIMPLIFY_MODEL_BOOL="
if /i "%simplify_model%" == "true" set SIMPLIFY_MODEL_BOOL=1
if /i "%simplify_model%" == "y" set SIMPLIFY_MODEL_BOOL=1
if "%simplify_model%" == "1" set SIMPLIFY_MODEL_BOOL=1

:: Before the boot, as AlignZone.bat does: for /f over a missing file only
:: says so on stderr, and the count below would then stop the run with
:: the instance already up and the images loaded.
if not exist "%AlignmentParams%" ( echo ERROR: AlignmentParams.xml not found: %AlignmentParams% & exit /b 1 )

echo Starting RealityScan
call "%~dp0startRealityScan.bat" gated
if errorlevel 1 exit /b 1

echo Adding images to project
:: Subfolder recursion is NOT the default in this 2.2 build: without
:: appIncSubdirs a zone tree whose images live in per-camera or
:: preprocessed_images subfolders adds 0 layer images and the flight-log
:: import then fails err:18002 (observed live on NA156 H2023). Instant
:: -set, FIFO-ordered before the queued addFolder, no wait needed.
%RealityScan% -delegateTo %RS_INSTANCE% -set "appIncSubdirs=true"
call :run -addFolder "%input_dir%" || goto :fail

if not "%flight_log_dir%" == "" (
    call :run -importFlightLog "%flight_log_dir%" "%flight_log_params_dir%" || goto :fail
)

echo Applying alignment settings from AlignmentParams.xml
:: -align takes NO parameters in RealityScan 2.x (a params xml passed to
:: it is silently ignored), so every key goes in via -set first.
:: Delegated commands queue FIFO, so the sets execute before the align;
:: they are instant and need no completion wait.
::
:: EVERY entry is applied: this is AlignZone.bat's settings loop, ported
:: line for line (owner decision 2026-10-03, conservative accuracies:
:: the accuracies an align runs with come from the params file, never
:: from whatever the instance holds). The sfm*/lis* filter this script
:: carried until then dropped the 7 keys RealityScan's settings exporter
:: writes under obfuscated ids - s235l s236l s237l (camera prior X/Y/Z
:: accuracy), s251l s252l s253l (control point X/Y/Z), s254l (defined
:: distance), rs-reference 03 sec. 4.4 - 28 of the 35 settings applied
:: (FINDINGS 2026-10-02 [PREFLIGHT], the defect FINDINGS [NA168]
:: 2026-08-15 fixed in AlignZone.bat only).
::
:: AlignZone's exclusions, for AlignZone's reasons (its comment has the
:: measurements): the KEY gates the line, never token 1 - the angle
:: bracket in token 1 is a cmd redirection and echoing it lost all 35
:: settings; a key starts with a letter, which rejects the brace-led
:: GUID of the Configuration header; the value is not empty; an app* key
:: is REFUSED (application-wide, persists into the owner's GUI session),
:: never skipped; and ZERO applied settings stops the run rather than
:: aligning on whatever the instance last held, exit code 0 (audit
:: 2026-08-07). testing\test_align_all_keys.py holds this loop to
:: AlignZone's, byte for byte, and runs it under cmd over the shipped file.
set /a applied_settings=0
for /f usebackq^ tokens^=2^,4^ delims^=^" %%A in ("%AlignmentParams%") do (
    if not "%%B" == "" (
        echo %%A| %SystemRoot%\System32\findstr.exe /b /r "[a-zA-Z]" >nul
        if not errorlevel 1 (
            echo %%A| %SystemRoot%\System32\findstr.exe /b /c:"app" >nul
            if not errorlevel 1 (
                echo ERROR: app-global key "%%A" found in the params file
                goto :appGlobalKey
            )
            %RealityScan% -delegateTo %RS_INSTANCE% -set "%%A=%%B"
            set /a applied_settings+=1
        )
    )
)
if %applied_settings% EQU 0 goto :noSettings
echo Applied %applied_settings% alignment setting(s) from %AlignmentParams%

echo Aligning images
call :run -align || goto :fail

echo Selecting maximal component and exporting
:: No -mergeComponents here: it is a no-op with a single component, and its
:: async re-reconstruction races the next command and clears the component
:: selection (err:5605 on the rename). Select the maximal component instead.
call :run -selectMaximalComponent || goto :fail
call :run -renameSelectedComponent "Merged" || goto :fail
:: exportXMPForSelectedComponent writes sidecars for the selected
:: component's cameras (plain -exportXMP only covers the last alignment
:: and silently skips components smaller than setMinComponentSize=5)
call :run -setMinComponentSize 1 || goto :fail
call :run -exportXMPForSelectedComponent || goto :fail
call :run -exportSelectedComponentDir "%output_dir%" || goto :fail

if not defined GENERATE_MODEL_BOOL goto :saveProject

echo Generating model
call :applyReconstruction || goto :fail
call :run -calculateHighModel || goto :fail
call :run -renameSelectedModel "HighPoly" || goto :fail

if defined CULL_POLYGONS_BOOL (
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

if defined TEXTURE_MODEL_BOOL (
    echo Texturing model
    call :run -calculateTexture "%HighModelTexture%" || goto :fail
    call :run -renameSelectedModel "HighPolyTextured" || goto :fail
)

if not defined SIMPLIFY_MODEL_BOOL goto :saveProject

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

if defined TEXTURE_MODEL_BOOL (
    echo Unwrapping simplified model
    call :run -selectModel "Simplified" || goto :fail
    call :run -unwrap "%UnwrapSimplified%" || goto :fail

    echo Reprojecting onto simplified model
    call :run -reprojectTexture "HighPolyTextured" "Simplified" || goto :fail
    call :run -renameSelectedModel "SimplifiedTextured" || goto :fail
)

:saveProject
echo Saving project
call :run -save "%output_dir%\%scene_name%.rsproj" || goto :fail

echo Shutting down RealityScan instance %RS_INSTANCE%
%RealityScan% -delegateTo %RS_INSTANCE% -quit
exit /b 0

:appGlobalKey
echo ERROR: %AlignmentParams% names an app-global (app*) setting.
echo   app* keys are application-wide: they persist into the user's own
echo   RealityScan GUI session, so they need per-instance approval
echo   (docs/AGENT_OPERATIONS.md rule 9). Set them deliberately in this
echo   workflow - appIncSubdirs already is - not through the params file.
goto :fail

:noSettings
echo ERROR: ZERO alignment settings were applied from %AlignmentParams%.
echo   The file exists but no "entry key=... value=..." pair could be
echo   parsed from it. The params file is authoritative for what it
echo   names - applying none of it is not reproducible; see AlignZone.bat.
goto :fail

:fail
echo ERROR: Workflow failed - see %ErrorsFile% and the RealityScan log
%RealityScan% -delegateTo %RS_INSTANCE% -quit
exit /b 1

:: ------------------------------------------------------------------
:: :run <command...> - delegate one operation to %RS_INSTANCE%, wait for it
:: to finish, and fail if RealityScan reported an error.
::
:: Delegated commands are queued, and -waitCompleted can return prematurely
:: when it runs before the instance has picked the queued command up, so:
:: grace delay for pickup, then two -waitCompleted calls with a second
:: grace between them. Do NOT gate on results_<instance>.log growth as a
:: completion signal: RealityScan 2.2 emits periodic internal heartbeat
:: processes through the same trigger, so "the log grew" does not mean
:: "our command finished" (observed racing ahead of a running -align).
:: errors_<instance>.txt is checked afterwards because it is written by
:: RealityScan itself and is authoritative even when the delegating call
:: returned 0.
:: ------------------------------------------------------------------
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

:: :applyReconstruction - apply every entry of Metadata\ReconstructionParams.xml
:: with -set, before the mesh is calculated.
:: -calculateHighModel / -calculateNormalModel take NO params file, so the
:: mvs* keys they run on were whatever the instance or the loaded project
:: happened to hold - and one of them, mvsMaxVertexCountInPart, decides how
:: many parts a by-parts export has (rs-reference 10). The file is the
:: owner's export of the Reconstruction settings panel. UNTIL IT EXISTS
:: this is a no-op that says so; it takes effect the day the file appears.
:: Same loop and same rules as the alignment settings in AlignZone.bat: the
:: KEY gates the line (token 1 holds an angle bracket cmd would redirect),
:: the -set calls are instant and FIFO-ordered ahead of the queued
:: calculate, an app* key is refused, and ZERO settings applied from a file
:: that exists is a failure - the mesh would be built on instance defaults
:: under a log that says otherwise.
:applyReconstruction
if not exist "%ReconstructionParams%" goto :noReconstructionParams
echo Applying reconstruction settings from %ReconstructionParams%
set /a applied_reconstruction=0
for /f usebackq^ tokens^=2^,4^ delims^=^" %%A in ("%ReconstructionParams%") do (
    if not "%%B" == "" (
        echo %%A| %SystemRoot%\System32\findstr.exe /b /r "[a-zA-Z]" >nul
        if not errorlevel 1 (
            echo %%A| %SystemRoot%\System32\findstr.exe /b /c:"app" >nul
            if not errorlevel 1 goto :reconstructionAppKey
            %RealityScan% -delegateTo %RS_INSTANCE% -set "%%A=%%B"
            set /a applied_reconstruction+=1
        )
    )
)
if %applied_reconstruction% EQU 0 goto :noReconstructionSettings
echo Applied %applied_reconstruction% reconstruction setting(s)
exit /b 0

:noReconstructionParams
echo No ReconstructionParams.xml in Metadata - reconstructing on the settings the instance holds
exit /b 0

:reconstructionAppKey
echo ERROR: %ReconstructionParams% names an app-global (app*) setting.
echo   Reconstruction settings only: app-global pins belong in
echo   AppSettingsPins.xml, which startRealityScan.bat applies.
exit /b 1

:noReconstructionSettings
echo ERROR: ZERO reconstruction settings were applied from %ReconstructionParams%.
echo   The file exists but no "entry key=... value=..." pair could be parsed
echo   from it. Re-export the Reconstruction settings panel, or remove the
echo   file to reconstruct on the settings the instance holds.
exit /b 1
