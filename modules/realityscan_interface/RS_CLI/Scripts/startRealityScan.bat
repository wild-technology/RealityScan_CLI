:: Boots (or attaches to) the headless RealityScan instance %RS_INSTANCE%.
:: Based on the Epic Games Slovakia CLI samples, adapted for RealityScan 2.2.
::
:: The instance is started with RealityScan's built-in monitoring hooks:
::   -writeProgress          progress stream tailed by the Python orchestrator
::   appProcessAction /      RealityScan itself runs ErrorWriter.bat when a
::   appProcessExecCmd       process finishes, logging every completion to
::                           results_<instance>.log and failures to
::                           errors_<instance>.txt (files are namespaced per
::                           instance so parallel instances stay isolated)
::
:: Usage:  call "%~dp0startRealityScan.bat" gated
::   "gated" says the calling workflow has ALREADY run SetVariables.bat - and
::   with it the preflight gate - in this same cmd process, and stopped on a
::   non-zero return. It is an ARGUMENT, not a variable, on purpose. This
::   file used to test "if not defined RealityScan", and once the gate moved
::   into SetVariables.bat that made RealityScan an already-gated flag: a
::   variable outlives the script that set it, so a shell that ran this file
::   yesterday would boot today without any gate. An argument cannot be
::   carried. Without it (a hand run of this file, an older caller) the
::   variables and the gate are run here, every time.
::
:: Returns non-zero when the instance is not ready AND pinned: the gate's
:: own code when it was run here, otherwise 1.
@echo off

if /I "%~1" == "gated" goto :callerGated
call "%~dp0SetVariables.bat"
if errorlevel 1 exit /b %errorlevel%
:callerGated
if not defined RealityScan goto :noVariables
if not defined ErrorPath goto :noVariables
:: Evidence that the gate PASSED in this script, whatever the argument
:: says. SetVariables.bat empties RS_PF_RC on every call and sets it from
:: nothing but the gate's own exit code, so "0" there IS the verdict. The
:: interpreter in RS_PYTHON_CMD alone is not: it is resolved before the
:: gate runs, and a caller that did not stop on a non-zero return arrived
:: here with a gate that had exited 2, 3 or 4 and was booted, pinned and
:: sent on with exit 0 (review 2026-10-02). A bypass leaves both empty and
:: is the one case with nothing to show; without it an empty RS_PF_RC is a
:: shell that still holds the variables of an earlier bypassed run. Stop
:: here, before the instance is asked anything: the old behaviour was to
:: boot and then report the pins as "skipped".
if /I "%RS_PREFLIGHT%" == "off" goto :gateEvidence
if not "%RS_PF_RC%" == "0" goto :notGated
if not defined RS_PYTHON_CMD goto :notGated
:: ... and a verdict for THIS kind of start. This file boots an instance or
:: reuses one; SetVariables.bat measures which and gates it as "boot" or
:: "reuse". RS_PREFLIGHT_MODE=attach left in a shell or a scheduler skips
:: that measurement and is gated as an attach - where a RealityScan that
:: has never completed its first start is a warning, because an attached
:: instance is by definition running. This file then booted on that
:: verdict, straight into the first-run dialog the boot tier exists to
:: refuse (review 2026-10-02). The mirror of :reuseOnBootVerdict below.
if /I "%RS_PREFLIGHT_MODE%" == "boot" goto :gateEvidence
if /I "%RS_PREFLIGHT_MODE%" == "reuse" goto :gateEvidence
goto :verdictNotForAStart
:gateEvidence

:: Test whether our instance is already running
%RealityScan% -getStatus %RS_INSTANCE% >nul 2>&1
if errorlevel 1 goto :bootInstance

:: ---------------------------------------------------------------- reuse
:: The gate judged this run in the mode SetVariables.bat MEASURED. A boot
:: verdict does not cover a running instance: an install xml repaired
:: under it is not re-read until it restarts, and RS_PREFLIGHT_REPAIR
:: hybrid/refuse keep the app pins off it. "boot" here means nothing
:: answered at the measurement and something answers now - stop, and let
:: the next run measure it.
if /I "%RS_PREFLIGHT%" == "off" goto :reuseInstance
if /I "%RS_PREFLIGHT_MODE%" == "boot" goto :reuseOnBootVerdict
:reuseInstance
echo.
echo WARNING: RealityScan instance %RS_INSTANCE% was already running.
echo   Its open scene is being CLOSED WITHOUT SAVING and replaced by a new one.
echo   If that scene is your work, press Ctrl+C now - it cannot be recovered after this.
echo   Next: to keep it, stop here and save it in the RealityScan window first.
%RealityScan% -delegateTo %RS_INSTANCE% -newScene -deleteAutosave
:: Let the reset finish before the pins. Delegated commands queue, and an
:: error the reset reported during the first pin's wait would be blamed on
:: that pin; this way :applyPins finds it in the errors file before it
:: delegates anything.
ping -n 3 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
ping -n 2 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
call :applyPins reuse
if errorlevel 1 goto :pinsFailedReuse
exit /b 0

:bootInstance
echo Starting new RealityScan instance %RS_INSTANCE%

:: Optional GPU pinning: RS_GPU_DEVICES (e.g. "0" or "0,1") restricts the
:: CUDA devices visible to this instance. Unset = use all GPUs.
if defined RS_GPU_DEVICES set CUDA_VISIBLE_DEVICES=%RS_GPU_DEVICES%

:: The hook runs through the wscript VBS shim, NOT cmd /c directly: the
:: process trigger fires for EVERY completed process (heartbeats
:: included) and a direct cmd /c pops a visible console window each time
:: - hundreds of flashing terminal windows over a long run (owner
:: report, 2026-07-23). wscript is GUI-subsystem (no console); the shim
:: runs ErrorWriter.bat hidden and synchronously. Paths are wrapped in
:: escaped quotes (\") because checkout paths routinely contain spaces;
:: without them the trigger would silently launch nothing and all error
:: detection would vanish.
:: Cache location (RS_CACHE_DIR, opt-in - unset keeps RealityScan's own
:: default). WHY THIS EXISTS: processing writes cache files to the cache
:: disk, and when that disk fills RealityScan aborts the operation and the
:: progress is lost (Epic's own "Out of Disk Space" page). The H2023 hull
:: model was killed three times this way - twice reported only as
:: "result code 2147942512" (0x80070070) until the instance log was
:: snapshotted and read "Processing failed: Out of disk space.". The cache
:: was pinned to D:\rccache (1,089 GB) and filled the drive even after the
:: PROJECT was moved to another disk, because the cache never moves with it.
:: Epic warns NOT to delete cache files by hand, so relocating is the safe
:: lever. appAutoClearCache is deliberately left alone here - retention is
:: an owner policy, not a per-run decision.
set "RS_CACHE_ARGS="
if defined RS_CACHE_DIR (
    if not exist "%RS_CACHE_DIR%" mkdir "%RS_CACHE_DIR%"
    set "RS_CACHE_ARGS=-set "appCacheLocation=Custom" -set "appCacheCustomLocation=%RS_CACHE_DIR%""
    echo Cache location: %RS_CACHE_DIR%
)

:: (-stdConsole removed 2026-07-23: it allocates a console window per
:: instance boot; nothing reads instance stdout - progress comes from
:: -writeProgress and results from the ErrorWriter hook.)
start "" %RealityScan% %RS_HEADLESS_FLAG% -silent "%ErrorPath%" -setInstanceName %RS_INSTANCE% %RS_CACHE_ARGS% -set "appAutoSaveMode=false" -set "appQuitOnError=false" -set "appProcessActionTime=0" -set "appProcessAction=ExecuteProgram" -set "appProcessExecCmd=wscript.exe //B \"%ErrorPath%\ErrorWriterLaunch.vbs\" $(processResult) $(processId) $(processDuration:d) %RS_INSTANCE%" -writeProgress "%ErrorPath%\progress_%RS_INSTANCE%.txt" 600

echo Waiting until the RealityScan instance %RS_INSTANCE% is ready

set /a startTries=0
:waitStart
%RealityScan% -getStatus %RS_INSTANCE% >nul 2>&1
IF /I "%ERRORLEVEL%" == "0" goto :ready
set /a startTries+=1
:: Two Windows traps at once, both in the repo's own registry, both on the
:: BOOT GATE - where a mis-propagated failure means every later :run fires
:: at a nonexistent instance (audit 2026-08-07):
::  1. `exit /b N` inside a multi-statement parenthesized block returns 0 to
::     the process caller. MergeZoneComponents.bat and ModelToFinal.bat both
::     route around it via a label, and say so; this was the one holdout.
::  2. %startTries% inside the enclosing IF block expands at PARSE time,
::     i.e. before the `set /a` on that pass takes effect, so the cap fired
::     one iteration late. Flattening the block removes both.
if %startTries% GEQ 120 goto :startTimeout
ping -n 2 127.0.0.1 >nul
goto :waitStart

:startTimeout
echo ERROR: RealityScan instance %RS_INSTANCE% did not become ready within 120 seconds
exit /b 1

:ready
call :applyPins boot
if errorlevel 1 goto :pinsFailedBoot
exit /b 0

:pinsFailedBoot
echo ERROR: the app pins were not applied to the instance this script just
echo   booted - shutting %RS_INSTANCE% down rather than leave it running unseen.
%RealityScan% -delegateTo %RS_INSTANCE% -quit
exit /b 1

:pinsFailedReuse
echo ERROR: the app pins were not applied to the reused instance %RS_INSTANCE%.
echo   It is left RUNNING, as it was found, with the fresh scene and whatever
echo   app settings it held.
exit /b 1

:reuseOnBootVerdict
echo ERROR: instance %RS_INSTANCE% is running, but the preflight judged this run
echo   as a BOOT: nothing answered when SetVariables.bat measured it. A running
echo   instance is judged differently, so it is not reused on a boot verdict
echo   and was not touched. Run the script again - the gate will then measure
echo   "reuse".
exit /b 1

:notGated
echo ERROR: startRealityScan.bat was called "gated", but the preflight gate has
echo   not passed in this script. SetVariables.bat leaves the gate's exit code
echo   in RS_PF_RC - it is "%RS_PF_RC%" and must be 0 - and the interpreter
echo   in RS_PYTHON_CMD, and RS_PREFLIGHT is not "off". Nothing was started.
echo   Call SetVariables.bat first and stop on a non-zero return, or call this
echo   script without the argument and it will do both.
exit /b 1

:verdictNotForAStart
echo ERROR: the preflight judged this run in mode "%RS_PREFLIGHT_MODE%", and
echo   this script boots an instance or reuses one. Only a boot or a reuse
echo   verdict covers that, and SetVariables.bat measures which of the two it
echo   is - unless RS_PREFLIGHT_MODE already names something else. The one
echo   script that sets it, ModelToFinal.bat, never comes here, so it was
echo   set in the environment this script was started from.
echo   Nothing was started. Clear it and run the script again:
echo     set RS_PREFLIGHT_MODE=
exit /b 1

:noVariables
echo ERROR: startRealityScan.bat was called "gated", but SetVariables.bat has
echo   not run in this script: RealityScan / ErrorPath are not defined. Call
echo   SetVariables.bat first and stop on a non-zero return, or call this
echo   script without the argument and it will do both.
exit /b 1

:: ----------------------------------------------------------------------
:: :applyPins <boot|reuse> - push the app-global pins into %RS_INSTANCE%.
::
:: WHY: the four -set on the boot line above were the ONLY place the app
:: settings every workflow depends on were pinned, and the reuse branch
:: never ran them. A reused instance kept whatever it was started with, or
:: whatever a GUI session had changed since - autosave back on, the process
:: hook off (rs-reference 03 sec. 1.6, the reuse trap). The list now lives
:: in Metadata\AppSettingsPins.xml and is asked for through
::     rs_preflight --pins --mode boot|reuse
:: one key=value per line. NEVER by parsing the xml here: which pins reach
:: an instance that was already running is a POLICY (RS_PREFLIGHT_REPAIR
:: hybrid/refuse keep them off it), and a for /f over the file would apply
:: all of them whatever the policy said.
::
:: The boot line keeps its four as the FLOOR: they hold with the gate
:: bypassed, which is when this subroutine says so and skips. Each pin is
:: ONE -delegateTo with the double wait every :run
:: uses, so a pin RealityScan refuses is found here, by name, not three
:: operations later under some other command's name.
::
::   boot   no pins, or a failing --pins, is an ERROR: five are always
::          expected, and a broken pins file prints nothing and exits 2.
::   reuse  no pins with exit 0 is the policy speaking: said, and accepted.
:applyPins
set "RS_PINS_MODE=%~1"
if /I "%RS_PREFLIGHT%" == "off" goto :pinsBypassed
if not defined RS_PYTHON_CMD goto :pinsNoInterpreter
:: The errors file is STICKY: it holds the last error from ANY source and
:: no script may clear it. One that is already non-empty - earlier work, or
:: the scene reset of the reuse branch - would be blamed on the first pin,
:: and would stop the workflow's first :run anyway.
set "RS_PINS_ERRORS=%ErrorPath%\errors_%RS_INSTANCE%.txt"
set "RS_PINS_STALE="
if exist "%RS_PINS_ERRORS%" for %%A in ("%RS_PINS_ERRORS%") do if %%~zA GTR 0 set "RS_PINS_STALE=1"
if defined RS_PINS_STALE goto :pinsStaleErrors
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
call %RS_PYTHON_CMD% -m modules.rs_preflight --pins --mode %RS_PINS_MODE% >"%RS_PINS_FILE%"
set "RS_PINS_RC=%errorlevel%"
popd
if not "%RS_PINS_RC%" == "0" goto :pinsListFailed
set /a RS_PINS_APPLIED=0
for /f "usebackq delims=" %%P in ("%RS_PINS_FILE%") do (
    call :setPin "%%P" || goto :pinsSetFailed
    set /a RS_PINS_APPLIED+=1
)
del "%RS_PINS_FILE%" >nul 2>&1
rmdir "%RS_PINS_DIR%" >nul 2>&1
if %RS_PINS_APPLIED% GTR 0 goto :pinsApplied
if /I "%RS_PINS_MODE%" == "boot" goto :pinsEmptyOnBoot
echo App pins: none for a reused instance - RS_PREFLIGHT_REPAIR keeps them off
echo   an instance that was already running. %RS_INSTANCE% keeps the app
echo   settings it holds.
exit /b 0

:pinsApplied
echo Applied %RS_PINS_APPLIED% app pin(s) to %RS_INSTANCE% [%RS_PINS_MODE%]
exit /b 0

:pinsBypassed
echo App pins: SKIPPED - RS_PREFLIGHT=off. A booted instance has the four on
echo   its boot line and nothing else; a reused one keeps what it held.
exit /b 0

:pinsNoInterpreter
echo ERROR: the app pins cannot be listed: no interpreter was resolved, so the
echo   preflight gate did not pass in this script either (it leaves
echo   RS_PYTHON_CMD behind when it does). Call SetVariables.bat first and
echo   stop on a non-zero return.
exit /b 1

:pinsStaleErrors
echo ERROR: %RS_PINS_ERRORS%
echo   already holds an error, from earlier work or from the scene reset of
echo   a reused instance. That file is sticky - no script clears it - so a
echo   pin failure could not be told from it, and the first operation of the
echo   workflow would stop on it too. Read it, then remove it or run the
echo   workflow through the Python launcher, which clears the markers
echo   before every run.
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
echo     %RS_PYTHON_CMD% -m modules.rs_preflight --pins --mode %RS_PINS_MODE%
exit /b 1

:pinsEmptyOnBoot
echo ERROR: rs_preflight --pins --mode boot listed NO pins and exited 0. Five
echo   are always expected on a boot, so an empty list is a lost answer, not
echo   "nothing to pin". Check what this prints:
echo     cd /d "%RS_REPO_ROOT%"
echo     %RS_PYTHON_CMD% -m modules.rs_preflight --pins --mode boot
exit /b 1

:pinsSetFailed
del "%RS_PINS_FILE%" >nul 2>&1
rmdir "%RS_PINS_DIR%" >nul 2>&1
exit /b 1

:: :setPin "key=value" - one pin: delegate, grace, double -waitCompleted,
:: size test on the errors file (the :run pattern; see AlignZone.bat).
:setPin
echo   -set %~1
%RealityScan% -delegateTo %RS_INSTANCE% -set "%~1"
if errorlevel 1 goto :setPinNotDelegated
ping -n 3 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
ping -n 2 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
if not exist "%RS_PINS_ERRORS%" exit /b 0
for %%A in ("%RS_PINS_ERRORS%") do if %%~zA GTR 0 goto :setPinReported
exit /b 0

:setPinNotDelegated
echo ERROR: Failed to delegate command: -set "%~1"
exit /b 1

:setPinReported
echo ERROR: RealityScan reported a failure during: -set "%~1"
exit /b 1
