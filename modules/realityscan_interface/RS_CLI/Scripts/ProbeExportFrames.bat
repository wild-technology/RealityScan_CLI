@echo off
:: Plain setlocal - delayed expansion corrupts any path containing '!' and
:: nothing here uses !var!.
setlocal
:: Export-frame PROBE: what does RealityScan actually WRITE for each
:: coordinate type? One session, one project load, many small exports.
::
:: WHY (NA167 H2075, 2026-10-01): every deliverable went out in LOCAL
:: coordinates because the presets carried MvsExportcoordinatesystemtype=0,
:: and a Cesium dry-run planned a mesh on the equator. The remedy is type 2
:: "Shifted project output" with zero rotation - which has never been seen
:: on disk. No production preset changes until this probe has shown what
:: types 0, 1 and 2 write, where a type 2 export keeps its offset, what
:: MvsMeshExportNumberFormat does to an OBJ, how a by-parts export lays out
:: its sidecars, and which LayerN codes the texture layers get.
::
:: The CASES are data, not script. testing\probe_export_frames.py builds
:: the matrix, writes one SCRATCH preset per case into the probe output
:: directory (never into Metadata) and a case list, launches this file
:: through RealityScanCLI.run_batch_script (hard rule 1), and afterwards
:: reads what landed on disk. Nothing in here decides anything.
::
:: NO SAVE, ANYWHERE. The project is loaded, read and quit; the coordinate
:: system pin and the vertex colours stay in memory (the ExportDeliverables
:: quit-without-save pattern).
::
:: A FAILING CASE IS DATA ("a type 1 FBX is refused" is an answer), so it
:: must not end the session. But errors_<inst>.txt is STICKY: it holds the
:: last error of the whole session, so one tolerated failure fails every
:: later :run (FINDINGS [NA165] 2026-09-02 - the first component's dense
:: PLY killed a 20-component export). A failed case therefore MOVES the
:: errors file to <out>\evidence\expected_<case>_<step>.txt, is recorded
:: as FAILED in <out>\probe_session_results.txt, and the next case starts
:: with no errors file at all.
::
:: Arguments:
::   %1 .rsproj project path (loaded, never saved)
::   %2 probe output directory (the driver creates it)
::   %3 case list file, one case per line, six fields separated by "|":
::        id|kind|component|model|output file|scratch preset
::      kind  mesh  = -selectComponent, -exportModel
::            cloud = -selectComponent, -selectModel, -exportModel
::            color = -selectComponent, -selectModel,
::                    -calculateVertexColors (no export; fields 5 and 6
::                    are "-")
::      The list is a FILE because delimited data never crosses the cmd
::      boundary as arguments (hard rule 8). "|" cannot occur in a Windows
::      path, and `for /f` SKIPS empty fields - every later field would
::      shift left - so a field that does not apply is written "-".
::
:: Environment:
::   RS_PROJECT_CRS   authority:id (epsg:32653). Set, the project AND the
::                    output coordinate system are pinned after the load,
::                    as ExportDeliverables.bat does. Unset, that is said
::                    and the exports use whatever the project holds.
::   RS_PROBE_PYTHON  the driver's own interpreter. Set, the registry
::                    Workspace values are snapshotted (hashes and
::                    non-secret settings, never a raw value) before the
::                    boot, after it, after the load, after the exports
::                    and after the quit. Unset, each snapshot is skipped
::                    and recorded as SKIPPED.
::                    Deliberately NOT %RS_PYTHON_CMD%, the interpreter
::                    SetVariables.bat leaves behind: that one is only
::                    proven to run the stdlib-only preflight gate, and a
::                    snapshot imports the driver, which needs the
::                    driver's packages. An interpreter without them
::                    would fail the before_boot snapshot and stop a
::                    session that could have run without snapshots.

:: Set BEFORE SetVariables.bat: the preflight gate that file ends with reads
:: RS_WORKFLOW to learn which workflow is about to run. The gate's verdict
:: is carried out as it is (2 blocked, 3 RealityScan absent, 4 asked
:: wrongly, 5 the gate could not run).
set "RS_WORKFLOW=%~nx0"

echo Reading default variables
call "%~dp0SetVariables.bat"
if errorlevel 1 exit /b %errorlevel%

set "ErrorsFile=%ErrorPath%\errors_%RS_INSTANCE%.txt"

if "%~1" == "" goto :usage
if "%~2" == "" goto :usage
if "%~3" == "" goto :usage
set "scene_path=%~1"
set "out_dir=%~2"
set "case_list=%~3"
:: A trailing backslash would swallow the closing quote of "%out_dir%" on
:: the snapshot command line: the C runtime reads \" as a literal quote.
if "%out_dir:~-1%" == "\" set "out_dir=%out_dir:~0,-1%"

set "SessionResults=%out_dir%\probe_session_results.txt"
set "EvidenceDir=%out_dir%\evidence"
for %%I in ("%~dp0..\..\..\..") do set "RepoRoot=%%~fI"
set "ProbeDriver=%RepoRoot%\testing\probe_export_frames.py"

if not exist "%scene_path%" goto :noProject
if not exist "%out_dir%\" goto :noOutDir
if not exist "%case_list%" goto :noCaseList
:: The results file and the evidence files are the record of ONE session.
:: A second session appending to them would make a failed case of the
:: first read as a failure of the second.
if exist "%SessionResults%" goto :alreadyRun

:: An EMPTY list makes the case loop run ZERO iterations: the session
:: would boot, load, quit and exit 0 having exported nothing (the
:: ExportDeliverables audit of 2026-08-07). Count FIRST, before an
:: instance boots.
set /a case_count=0
for /f "usebackq tokens=1-6 delims=|" %%A in ("%case_list%") do set /a case_count+=1
if %case_count% EQU 0 goto :emptyList
echo Cases to run: %case_count%
if not exist "%EvidenceDir%" mkdir "%EvidenceDir%"
set /a failed_cases=0
set /a failed_snapshots=0

echo Project: %scene_path%
echo Output:  %out_dir%

:: The one snapshot that is cheap to insist on: nothing has booted yet, so
:: a snapshot that cannot be taken stops the session here rather than
:: leaving the registry question without its "before".
call :snapshot before_boot
if errorlevel 1 goto :noBaseline

echo Starting RealityScan
:: "gated": SetVariables.bat and its gate ran above, in this process, and a
:: non-zero return stopped the script there.
call "%~dp0startRealityScan.bat" gated
if errorlevel 1 goto :bootFailed
call :snapshot after_boot

echo Loading project
call :run -load "%scene_path%" || goto :fail
call :snapshot after_load

:: Pin BOTH coordinate systems on the project just loaded. The export
:: writes the OUTPUT system into every .rsInfo, and without a pin it
:: inherits whatever the application last held: H2077 (a 53N cruise) went
:: out stamped UTM 57S (2026-08-14), and NA165/H2060's master declared 55N
:: for a 2S dive. In memory only - this script never saves.
if not defined RS_PROJECT_CRS goto :crsNotPinned
echo Pinning project and output coordinate system to %RS_PROJECT_CRS%
call :run -setProjectCoordinateSystem %RS_PROJECT_CRS% || goto :fail
call :run -setOutputCoordinateSystem %RS_PROJECT_CRS% || goto :fail
goto :crsDone
:crsNotPinned
echo NOTE: RS_PROJECT_CRS is not set - the coordinate systems are NOT pinned.
echo   Types 1 and 2 are written in whatever system the project holds.
:crsDone

for /f "usebackq tokens=1-6 delims=|" %%A in ("%case_list%") do (
    call :one_case "%%A" "%%B" "%%C" "%%D" "%%E" "%%F" || goto :fail
)

call :snapshot after_exports

echo Shutting down RealityScan instance %RS_INSTANCE% - NOT saving
%RealityScan% -delegateTo %RS_INSTANCE% -quit

:: Wait for the instance to stop answering before the last snapshot:
:: RealityScan may write its settings back as it closes, and that write is
:: the thing the snapshot is there to see. Shutdown is one of the only two
:: bounded waits in this repo; 900 one-second polls is
:: SHUTDOWN_VERIFY_TIMEOUT_SECONDS in realityscan_cli.py, and a test holds
:: the two together. Running out of polls kills nothing - it costs the
:: snapshot, and RealityScanCLI still verifies the shutdown itself.
set /a quitTries=0
:waitQuit
%RealityScan% -getStatus %RS_INSTANCE% >nul 2>&1
if errorlevel 1 goto :instanceGone
set /a quitTries+=1
if %quitTries% GEQ 900 goto :quitTimeout
ping -n 2 127.0.0.1 >nul
goto :waitQuit

:instanceGone
:: -getStatus reports an instance gone a few seconds before its process
:: has finished closing (observed 2026-07-23 on the progress-file handle).
ping -n 6 127.0.0.1 >nul
call :snapshot after_quit
goto :sessionEnd

:quitTimeout
echo ERROR: instance %RS_INSTANCE% still answers -getStatus after 900 polls;
echo   registry snapshot "after_quit" was NOT taken.
>>"%SessionResults%" echo snapshot_after_quit^|FAILED^|the instance still answered after 900 polls
set /a failed_snapshots+=1

:sessionEnd
>>"%SessionResults%" echo session^|COMPLETE^|failed_cases:%failed_cases% failed_snapshots:%failed_snapshots%
echo Probe session complete: %case_count% case(s), %failed_cases% failed, %failed_snapshots% snapshot(s) failed
if %failed_cases% GTR 0 exit /b 1
if %failed_snapshots% GTR 0 exit /b 1
exit /b 0

:: ----------------------------------------------------------------- per case
:: Returns 0 when the case was run and RECORDED (exported or failed), 1
:: when the session cannot go on. Every exit sits at the top level of the
:: subroutine: `exit /b N` inside a parenthesised block returns 0.
:one_case
set "case_id=%~1"
set "case_kind=%~2"
set "case_comp=%~3"
set "case_model=%~4"
set "case_out=%~5"
set "case_preset=%~6"
if "%case_preset%" == "" goto :caseMalformed
echo === case %case_id% [%case_kind%] %case_model% ===
if /i "%case_kind%" == "color" goto :caseSelect
if /i "%case_kind%" == "mesh" goto :caseChecked
if /i "%case_kind%" == "cloud" goto :caseChecked
goto :caseMalformed

:caseChecked
:: A preset that is not there is not an error to RealityScan: the export
:: runs on whatever the dialog last held and exits 0, which is the very
:: thing this probe exists to rule out.
if not exist "%case_preset%" goto :casePresetMissing
for %%D in ("%case_out%") do if not exist "%%~dpD" mkdir "%%~dpD"

:caseSelect
:: SELECT THE COMPONENT FIRST. -exportModel resolves a model name
:: globally, but -selectModel only inside the ACTIVE component, and fails
:: with the signature of a missing model (0x80070057) when another one is
:: active (NA165/H2060 2026-09-01, NA168/H2080 2026-08-31).
set "case_step=selectComponent"
call :run -selectComponent "%case_comp%"
set "run_rc=%errorlevel%"
if "%run_rc%" == "2" exit /b 1
if not "%run_rc%" == "0" goto :caseFailed
if /i "%case_kind%" == "mesh" goto :caseExport

set "case_step=selectModel"
call :run -selectModel "%case_model%"
set "run_rc=%errorlevel%"
if "%run_rc%" == "2" exit /b 1
if not "%run_rc%" == "0" goto :caseFailed
if /i "%case_kind%" == "cloud" goto :caseExport

:: Colours the selected model's vertices IN MEMORY, for the dense exports
:: that follow it in the list (the ExportDeliverables PLY branch).
set "case_step=calculateVertexColors"
call :run -calculateVertexColors
set "run_rc=%errorlevel%"
if "%run_rc%" == "2" exit /b 1
if not "%run_rc%" == "0" goto :caseFailed
goto :caseOk

:caseExport
set "case_step=exportModel"
call :run -exportModel "%case_model%" "%case_out%" "%case_preset%"
set "run_rc=%errorlevel%"
if "%run_rc%" == "2" exit /b 1
if not "%run_rc%" == "0" goto :caseFailed

:caseOk
:: "OK" is RealityScan reporting no error. Whether a file was written is
:: for the driver's census: RealityScan exits clean on an export that
:: wrote nothing.
>>"%SessionResults%" echo %case_id%^|OK^|no error reported
exit /b 0

:caseFailed
echo   case %case_id% FAILED at %case_step% - recorded, continuing
if exist "%ErrorsFile%" move /y "%ErrorsFile%" "%EvidenceDir%\expected_%case_id%_%case_step%.txt" >nul
if exist "%ErrorsFile%" goto :evidenceStuck
>>"%SessionResults%" echo %case_id%^|FAILED^|%case_step%
set /a failed_cases+=1
exit /b 0

:casePresetMissing
echo   case %case_id% NOT RUN - scratch preset not found: %case_preset%
>>"%SessionResults%" echo %case_id%^|FAILED^|scratch preset not found
set /a failed_cases+=1
exit /b 0

:caseMalformed
echo   case line NOT RUN - it needs six fields and kind mesh, cloud or color: %*
>>"%SessionResults%" echo %case_id%^|FAILED^|malformed case line
set /a failed_cases+=1
exit /b 0

:evidenceStuck
echo ERROR: could not move %ErrorsFile% into %EvidenceDir%.
echo   It is sticky: left in place, every later case would be blamed for
echo   the failure of %case_id%. Stopping.
exit /b 1

:: ------------------------------------------------------- registry snapshot
:: :snapshot <label> - returns 0 when taken or skipped, 1 when it failed
:: (already recorded and counted).
:snapshot
if not defined RS_PROBE_PYTHON goto :snapshotSkipped
if not exist "%ProbeDriver%" goto :snapshotFailed
:: Through call: an interpreter that is itself a .bat shim (pyenv-win's is)
:: otherwise takes the script over and never returns, and the session ends
:: right here with exit code 0.
call "%RS_PROBE_PYTHON%" "%ProbeDriver%" --snapshot %~1 "%out_dir%"
:: Exactly 0, not "if errorlevel 1": that test is FALSE for a negative
:: code, and an interpreter that crashes exits with one (measured
:: 2026-10-02 on the preflight gate: a child exiting -5 ran straight past).
set "snapshot_rc=%errorlevel%"
if not "%snapshot_rc%" == "0" goto :snapshotFailed
>>"%SessionResults%" echo snapshot_%~1^|OK^|registry Workspace values fingerprinted
exit /b 0
:snapshotSkipped
echo NOTE: RS_PROBE_PYTHON is not set - registry snapshot "%~1" SKIPPED.
echo   Launch through testing\probe_export_frames.py to get the snapshots.
>>"%SessionResults%" echo snapshot_%~1^|SKIPPED^|RS_PROBE_PYTHON is not set
exit /b 0
:snapshotFailed
echo ERROR: registry snapshot "%~1" was not taken by %ProbeDriver%
echo   Check the message above, and that RS_PROBE_PYTHON is an interpreter.
>>"%SessionResults%" echo snapshot_%~1^|FAILED^|the snapshot command failed
set /a failed_snapshots+=1
exit /b 1

:: ------------------------------------------------------------ session ends
:usage
echo ERROR: three arguments are required: the .rsproj project, the probe
echo   output directory and the case list file. Do not run this by hand:
echo   py -3.13 testing\probe_export_frames.py --help
exit /b 1

:noProject
echo ERROR: project not found: %scene_path%
exit /b 1

:noOutDir
echo ERROR: probe output directory not found: %out_dir%
echo   testing\probe_export_frames.py creates it, with the scratch presets.
exit /b 1

:noCaseList
echo ERROR: case list not found: %case_list%
exit /b 1

:alreadyRun
echo ERROR: %SessionResults% already exists - a probe session has run in
echo   this directory. Its files are evidence and are never appended to
echo   or overwritten. Give the driver a new --out directory.
exit /b 1

:emptyList
echo ERROR: case list "%case_list%" names NOTHING.
echo   Rebuild it with testing\probe_export_frames.py.
exit /b 1

:noBaseline
echo ERROR: the "before_boot" registry snapshot could not be taken, so the
echo   session was stopped before RealityScan was started.
>>"%SessionResults%" echo session^|ABORTED^|no before_boot snapshot
exit /b 1

:bootFailed
echo ERROR: RealityScan instance %RS_INSTANCE% did not start - nothing was exported
>>"%SessionResults%" echo session^|ABORTED^|RealityScan did not start
exit /b 1

:fail
echo ERROR: probe session aborted - see %ErrorsFile% and the RealityScan log
>>"%SessionResults%" echo session^|ABORTED^|see the run log and errors_%RS_INSTANCE%.txt
%RealityScan% -delegateTo %RS_INSTANCE% -quit
exit /b 1

:: :run - the shared shape: delegate ONE operation, double-wait, then the
:: size test on the errors file (see AlignZone.bat for the rationale).
:: Returns 0 done, 1 RealityScan reported a failure, 2 the command could
:: not be delegated at all - the instance is gone and no later case can
:: run. Exits are at the top level, never inside a parenthesised block.
:: The delegation is held to EXACTLY 0: "if errorlevel 1" is false for a
:: negative code, so a RealityScan.exe that crashed while handing the
:: command over would read as a command that was queued.
:run
%RealityScan% -delegateTo %RS_INSTANCE% %*
set "delegate_rc=%errorlevel%"
if not "%delegate_rc%" == "0" goto :runNotDelegated
ping -n 3 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
ping -n 2 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
if not exist "%ErrorsFile%" exit /b 0
for %%A in ("%ErrorsFile%") do if %%~zA GTR 0 goto :runReported
exit /b 0
:runNotDelegated
echo ERROR: Failed to delegate command: %*
exit /b 2
:runReported
echo ERROR: RealityScan reported a failure during: %*
exit /b 1
