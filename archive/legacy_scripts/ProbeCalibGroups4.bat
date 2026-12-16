:: ARCHIVED 2026-10-04 - owner answer 2026-10-04 ("yes": archive the other
:: one-off scripts, HANDOFF 2026-10-03 decision 10).
:: Probe round 4 (62617e3, 2026-08-08): -addImageWithCalibration through
:: -execRSCMD, align, export. Results: FINDINGS [ON2026] 2026-08-08
:: calibration-CLI probe results (-addImageWithCalibration works end to
:: end: group echo 5/6, one solved focal per eye).
:: Measured there: -setPriorCalibrationGroup / -setPriorLensGroup took no
:: effect from the delegated CLI (contested since: decision D1, FINDINGS
:: [RECON] 2026-09-03, still open - its re-run is a new probe through
:: AlignZone.bat and RS_PRIOR_GROUPS_FILE; the group-echo and solved-focal
:: oracle here is the pattern to reuse). It writes -exportXMP sidecars into
:: its fixture tree, forbidden by hard rule 0 since 2026-08-16.
:: Nothing called it and it had no rs_preflight.WORKFLOWS row (it cleared
:: RS_WORKFLOW and gated base scope); the launch guard still refuses it
:: by name.
:: Everything below this header is the file as it left Scripts, byte for
:: byte. FINDINGS 2026-10-04 [HARNESS].
@echo off
setlocal
:: Probe round 4 (2026-08-08): cell C's exact mechanism on the fixture -
:: -addImageWithCalibration via -execRSCMD (registry XMPs, groups 5/6,
:: approximate manufacturer focal), align, export. Oracle: L eyes share
:: one solved focal, R eyes share another; groups echo in the export.
::   %1 rscmd file   %2 fixture image dir   %3 probe output dir

:: A probe has no row in rs_preflight.WORKFLOWS: the preflight gate runs in
:: base scope (install, install xmls, app settings), whatever name a shell
:: or a launcher left in RS_WORKFLOW.
set "RS_WORKFLOW="
call "%~dp0SetVariables.bat"
if errorlevel 1 exit /b %errorlevel%
set "ErrorsFile=%ErrorPath%\errors_%RS_INSTANCE%.txt"
set "rscmd_file=%~1"
set "probe_images=%~2"
set "probe_out=%~3"
if not exist "%probe_out%\v_addwithcalib" mkdir "%probe_out%\v_addwithcalib"
set "StepLog=%probe_out%\steps4.log"
echo probe4 start> "%StepLog%"

call "%~dp0startRealityScan.bat" gated
if errorlevel 1 exit /b 1

call :step newScene -newScene
call :step execAdds -execRSCMD "%rscmd_file%"
call :step align -align
call :step deselect -deselectAllImages
call :step minComp2 -setMinComponentSize 2
call :step exportXMP -exportXMP
powershell -NoProfile -Command "Get-ChildItem -LiteralPath '%probe_images%' -Filter *.xmp | Move-Item -Destination '%probe_out%\v_addwithcalib' -Force"

%RealityScan% -delegateTo %RS_INSTANCE% -quit
type "%StepLog%"
exit /b 0

:: step - see ProbeCalibGroups.bat
:step
set "label=%~1"
shift
set "cmdline="
:collect
if [%1] == [] goto :send
set cmdline=%cmdline% %1
shift
goto :collect
:send
if exist "%ErrorsFile%" del "%ErrorsFile%"
%RealityScan% -delegateTo %RS_INSTANCE% %cmdline%
if errorlevel 1 ( echo %label% DELEGATE-FAIL>> "%StepLog%" & exit /b 0 )
ping -n 3 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
ping -n 2 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
set "failed="
if exist "%ErrorsFile%" (
    for %%A in ("%ErrorsFile%") do if %%~zA GTR 0 set failed=1
)
if defined failed ( echo %label% FAIL>> "%StepLog%" ) else ( echo %label% OK>> "%StepLog%" )
exit /b 0
