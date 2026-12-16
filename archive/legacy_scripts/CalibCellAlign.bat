:: ARCHIVED 2026-10-04 - owner answer 2026-10-04 ("yes": archive the other
:: one-off scripts, HANDOFF 2026-10-03 decision 10).
:: The ON2026 calibration-ladder variant of AlignZone.bat (0056fc4,
:: 2026-08-08), run only by testing/run_calib_ladder.py through
:: RS_ALIGN_SCRIPT; that driver is archived in archive/campaign_drivers/.
:: The ladder is closed: FINDINGS [ON2026] 2026-08-09 calibration ladder
:: VERDICT (do not adopt); its groups mode was already a hard error. Its
:: rs_preflight.WORKFLOWS row and the tests that ran it were removed with
:: the move. The body carries the
:: 2026-10-02/03 ports (the gate, AlignZone all-keys loop).
:: Everything below this header is the file as it left Scripts, byte for
:: byte. FINDINGS 2026-10-04 [HARNESS].
@echo off
setlocal
:: CALIBRATION-LADDER variant of AlignZone.bat (2026-08-08). Same
:: argument contract, settings application, and identity-loop machinery
:: as AlignZone.bat, plus env-driven calibration hooks. It exists as a
:: SEPARATE file because production run2 holds AlignZone.bat open (cmd
:: reads .bat by byte offset - a mid-run edit corrupts execution); the
:: Python module selects it via RS_ALIGN_SCRIPT.
::
:: Owner finding 2026-08-08: same-name XMP sidecar auto-import is
:: UNRELIABLE; calibration priors travel via EXPLICIT commands
:: (docs/log/FINDINGS-2026-Q3.md "sidecar AUTO-IMPORT retired"). Hooks:
::
::   RS_CALIB_MODE  ""/unset : control cell - behaves as AlignZone.bat
::                  groups   : RETIRED 2026-08-08 - hard error. The
::                             -setPriorCalibrationGroup/-setPriorLensGroup
::                             commands return success but do NOT stick
::                             (proven by solved-focal-equality census;
::                             docs/log/FINDINGS-2026-Q3.md "calibration-CLI probe").
::                             Group-only cells use xmp mode with
::                             groups-only XMPs instead.
::                  xmp      : add every image WITH its calibration XMP
::                             (-addImageWithCalibration, whole paths,
::                             xmps in a SEPARATE directory) by executing
::                             the .rscmd file RS_CALIB_XMP_RSCMD built
::                             by testing/run_calib_ladder.py
::
::
:: Arguments (same as AlignZone.bat):
::   %1 zone input dir  %2 component output dir  %3 flight log ("" ok)
::   %4 flight log params xml ("" ok)  %5 scene name  %6 min comp size

echo Reading default variables
:: Names this script to the preflight gate SetVariables.bat ends with, and
:: carries the gate's verdict out (2 blocked, 3 RealityScan absent, 4 usage).
set "RS_WORKFLOW=%~nx0"
call "%~dp0SetVariables.bat"
if errorlevel 1 exit /b %errorlevel%
set "AlignmentParams=%Metadata%\AlignmentParams.xml"
if defined RS_ALIGN_PARAMS if not "%RS_ALIGN_PARAMS%" == "" set "AlignmentParams=%RS_ALIGN_PARAMS%"

if not defined RS_CALIB_MODE set "RS_CALIB_MODE="

set "ResultsLog=%ErrorPath%\results_%RS_INSTANCE%.log"
set "ErrorsFile=%ErrorPath%\errors_%RS_INSTANCE%.txt"

if [%1] == [] ( echo ERROR: zone input directory required & exit /b 1 )
if [%2] == [] ( echo ERROR: component output directory required & exit /b 1 )
if [%5] == [] ( echo ERROR: scene name required & exit /b 1 )
set "input_dir=%~1"
set "output_dir=%~2"
set "flight_log_dir=%~3"
set "flight_log_params_dir=%~4"
set "scene_name=%~5"
set "min_component_size=%~6"
if "%min_component_size%" == "" set "min_component_size=50"

if not exist "%input_dir%" ( echo ERROR: input directory not found: %input_dir% & exit /b 1 )
if not exist "%AlignmentParams%" ( echo ERROR: AlignmentParams.xml not found: %AlignmentParams% & exit /b 1 )
if not exist "%output_dir%" mkdir "%output_dir%"

echo Zone Input: %input_dir%
echo Component Output: %output_dir%
echo Flight Log: %flight_log_dir%
echo Flight Log Params: %flight_log_params_dir%
echo Scene Name: %scene_name%
echo Min Component Size: %min_component_size%
echo Calibration Mode: [%RS_CALIB_MODE%]

echo Starting RealityScan
call "%~dp0startRealityScan.bat" gated
if errorlevel 1 exit /b 1

echo Creating new scene
call :run -newScene || goto :fail

if /I "%RS_CALIB_MODE%" == "xmp" goto :addViaXmp
echo Adding images to project
%RealityScan% -delegateTo %RS_INSTANCE% -set "appIncSubdirs=true"
call :run -addFolder "%input_dir%" || goto :fail
goto :imagesAdded

:addViaXmp
echo Adding images WITH explicit calibration XMPs (command file)
if not defined RS_CALIB_XMP_RSCMD ( echo ERROR: xmp mode needs RS_CALIB_XMP_RSCMD & goto :fail )
if not exist "%RS_CALIB_XMP_RSCMD%" ( echo ERROR: rscmd file not found: %RS_CALIB_XMP_RSCMD% & goto :fail )
call :run -execRSCMD "%RS_CALIB_XMP_RSCMD%" || goto :fail

:imagesAdded
if "%flight_log_dir%" == "" goto :flightLogDone
echo Importing flight log
call :run -importFlightLog "%flight_log_dir%" "%flight_log_params_dir%" || goto :fail
:flightLogDone

if /I not "%RS_CALIB_MODE%" == "groups" goto :groupsDone
echo ERROR: RS_CALIB_MODE=groups is RETIRED - -setPriorCalibrationGroup
echo   silently does not stick from the delegated CLI (docs/log/FINDINGS-2026-Q3.md
echo   2026-08-08, calibration-CLI probe). Use xmp mode with groups-only
echo   XMPs for a grouping-only cell.
goto :fail
:groupsDone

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
:: distance), rs-reference 03 sec. 4.4 - so every calibration cell
:: applied 28 of the 35 settings and took those accuracies from the
:: instance, while the header promised AlignZone's settings application
:: (FINDINGS 2026-10-02 [PREFLIGHT], the defect FINDINGS [NA168]
:: 2026-08-15 fixed in AlignZone.bat only).
::
:: AlignZone's exclusions, for AlignZone's reasons (its comment has the
:: measurements): the KEY gates the line, never token 1 - the angle
:: bracket in token 1 is a cmd redirection and echoing it lost all 35
:: settings; a key starts with a letter, which rejects the brace-led
:: GUID of the Configuration header; the value is not empty; an app* key
:: is REFUSED (application-wide, persists into the owner's GUI session),
:: never skipped; and ZERO applied settings is a hard failure (audit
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

echo Aligning images - this may take a long time
call :run -align || goto :fail

:: Flight-log import leaves its matched images ACTIVELY SELECTED, and
:: selection-driven exports under -silent then silently export NOTHING.
call :run -deselectAllImages || goto :fail

call :run -setMinComponentSize %min_component_size% || goto :fail

echo Saving project BEFORE the destructive identity loop
call :run -save "%output_dir%\%scene_name%.rsproj" || goto :fail

if defined RS_PROJECTS_DIR if defined RS_PROJECT_LABEL (
    if not exist "%RS_PROJECTS_DIR%" mkdir "%RS_PROJECTS_DIR%"
    echo Saving daily project copy
    call :run -save "%RS_PROJECTS_DIR%\%RS_PROJECT_LABEL%_%scene_name%_%RS_PROJECT_DATE%.rsproj" || goto :fail
)

:: In-session identity capture - identical to AlignZone.bat (successive
:: difference over -exportXMP stem harvests; empty harvest terminates).
echo Capturing per-component identity (destructive in-memory loop)
set /a comp_index=0
:identityLoop
if %comp_index% GEQ 20 goto :identityDone
if not exist "%output_dir%\identity_r%comp_index%" mkdir "%output_dir%\identity_r%comp_index%"
call :run -deselectAllImages || goto :fail
call :run -exportXMP || goto :fail
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; try { Get-ChildItem -LiteralPath '%input_dir%' -Recurse -Filter *.xmp | Where-Object { Select-String -LiteralPath $_.FullName -Pattern 'xcr:Position' -Quiet } | Move-Item -Destination '%output_dir%\identity_r%comp_index%' -Force } catch { Write-Output $_.Exception.Message; exit 1 }"
if errorlevel 1 ( echo ERROR: identity harvest move failed & goto :fail )
set "have_poses="
for %%F in ("%output_dir%\identity_r%comp_index%\*.xmp") do set have_poses=1
if not defined have_poses goto :identityDone
call :run -selectMaximalComponent || goto :fail
call :run -renameSelectedComponent "%scene_name%_c%comp_index%" || goto :fail
call :run -exportSelectedComponentDir "%output_dir%" || goto :fail
if not exist "%output_dir%\%scene_name%_c%comp_index%.rsalign" goto :identityDone
call :run -deleteSelectedComponent || goto :fail
set /a comp_index+=1
goto :identityLoop
:identityDone
echo Identity capture finished after %comp_index% component(s)

echo Shutting down RealityScan instance %RS_INSTANCE% - NO save after identity loop
%RealityScan% -delegateTo %RS_INSTANCE% -quit
exit /b 0

:appGlobalKey
echo ERROR: %AlignmentParams% names an app-global (app*) setting.
echo   app* keys are application-wide: they persist into the user's own
echo   RealityScan GUI session, so they need per-instance approval
echo   (docs/AGENT_OPERATIONS.md rule 9). Set them deliberately in this
echo   workflow - appIncSubdirs is, for -addFolder - not through the
echo   params file.
goto :fail

:noSettings
echo ERROR: ZERO alignment settings were applied from %AlignmentParams%.
echo   The file exists but no "entry key=... value=..." pair could be
echo   parsed from it. The params file is authoritative for what it
echo   names - applying none of it is not reproducible; see AlignZone.bat.
goto :fail

:fail
echo ERROR: calibration-cell workflow failed - see %ErrorsFile% and the RealityScan log
%RealityScan% -delegateTo %RS_INSTANCE% -quit
exit /b 1

:: :run - delegate one operation to %RS_INSTANCE%, wait, fail on reported
:: error. Same grace-delay double-wait as AlignZone.bat.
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
