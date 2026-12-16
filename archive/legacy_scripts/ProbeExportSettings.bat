:: ARCHIVED 2026-10-04 - owner answer 2026-10-04 ("yes": archive the other
:: one-off scripts, HANDOFF 2026-10-03 decision 10).
:: A probe (62617e3, 2026-08-08) that dumped -exportGlobalSettings to
:: learn the setting key names. Answered no: FINDINGS [ON2026] 2026-08-08
:: calibration-CLI probe results - it writes a binary .rsconfig (TBES
:: header), useless for key discovery; the documented -set key table is
:: the readable source.
:: Nothing called it and it had no rs_preflight.WORKFLOWS row (it cleared
:: RS_WORKFLOW and gated base scope); the launch guard still refuses it
:: by name.
:: Everything below this header is the file as it left Scripts, byte for
:: byte. FINDINGS 2026-10-04 [HARNESS].
@echo off
setlocal
:: Dump the FULL global settings registry from a live instance so key
:: names (not GUI labels) are known. %1 output xml path.
:: A probe has no row in rs_preflight.WORKFLOWS: the preflight gate runs in
:: base scope (install, install xmls, app settings), whatever name a shell
:: or a launcher left in RS_WORKFLOW.
set "RS_WORKFLOW="
call "%~dp0SetVariables.bat"
if errorlevel 1 exit /b %errorlevel%
call "%~dp0startRealityScan.bat" gated
if errorlevel 1 exit /b 1
%RealityScan% -delegateTo %RS_INSTANCE% -exportGlobalSettings "%~1"
ping -n 3 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
ping -n 2 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
%RealityScan% -delegateTo %RS_INSTANCE% -quit
exit /b 0
