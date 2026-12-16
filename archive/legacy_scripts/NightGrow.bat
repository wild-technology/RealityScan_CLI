:: ARCHIVED 2026-10-03 - owner answer 2026-10-03 ("If orphaned code or
:: AI one-off run/patch, remove."). Written by an AI agent for ONE
:: overnight campaign (ON2026 workbench seed growth, 2026-08-11/12,
:: commits 0c99eef..3c26139); its only caller was
:: testing/run_workbench_night.py, archived beside it in
:: archive/campaign_drivers/. Nothing in main.py, the drivers, wildscan
:: or the skills ever reached it. BROKEN since ef4a331 (2026-08-12):
:: after :applyPins the dispatch routes only saveonly, census,
:: censuslight and delete2nd (to :censuslight); seedpass, mergefinal,
:: addorphans and deletesecond fall into an inline censuslight copy -
:: no align, NIGHTGROW OK censuslight, exit 0, and the -exportXMP poses
:: left beside the images (hard rule 0). The campaign itself retired
:: CLI component deletion (FINDINGS [ON2026] 2026-08-12). The pins and
:: :applyAlignKeys blocks are the 2026-10-02/03 ports, kept as they
:: were. FINDINGS 2026-10-03 [HARNESS] (both NightGrow entries).
:: Kept for reference only - do not run it, do not wire it back in.
@echo off
setlocal
:: ATTACH-ONLY night-growth primitive set (owner directive 2026-08-11).
:: Drives the ALREADY-RUNNING GUI instance %RS_TARGET% (RSGUI). Never
:: boots, never -newScene, never -quit: the GrowZone/startRealityScan
:: reuse path would WIPE the loaded workbench (-newScene) and this
:: build rejects -deleteAutosave (err:7180, async - FINDINGS
:: 2026-08-11); run_batch_script would SHUT the instance DOWN. Modeled
:: on ModelToFinal.bat's attach contract instead.
::
:: Modes (%1):
::   saveonly   %2 scene
::   census     %2 scene  %3 outdir  %4 harvest_root_a  %5 harvest_root_b
::              save -> destructive in-memory peel (successive
::              difference; min comp 2) -> reload scene = NON-DESTRUCTIVE
::              census (probe-validated 2026-08-11: byte-identical
::              re-export after reload)
::   delete2nd  %2 scene  %3 component_name   (checkpoint FIRST - caller)
::   addorphans %2 scene  %3 imagelist  %4 flightlog  %5 flparams
::              add -> priors -> select added -> ALL-FEATURES (2) +
::              enable -> save   (owner: added images are 'All Features',
::              registered images keep their existing source)
::   seedpass   %2 scene  %3 enable_imagelist  %4 alignparams_xml
::              disable ALL -> enable ONLY the list (small comps +
::              orphans; largest stays disabled per owner) -> every
::              key of alignparams_xml (:applyAlignKeys) -> align -> save
::   mergefinal %2 scene  %3 alignparams_xml  %4 engine(merge|align)
::              enable ALL -> every key of alignparams_xml -> rigid -mergeComponents
::              (free consolidation, cannot shrink) or -align rung ->
::              save
::
:: Every mutating mode SAVES the scene at the end; the caller owns
:: checkpoints (module_base/scene_checkpoint) and the never-shrink
:: verdict from the census.

:: Names this script to the preflight gate SetVariables.bat ends with, and
:: carries the gate's verdict out (2 blocked, 3 RealityScan absent, 4 usage).
:: attach: this script never boots an instance, so the gate must not judge
:: a first launch, and must not measure the instance this checkout WOULD
:: boot (RS_INSTANCE) in place of the one being driven (RS_TARGET).
set "RS_WORKFLOW=%~nx0"
set "RS_PREFLIGHT_MODE=attach"
call "%~dp0SetVariables.bat"
if errorlevel 1 exit /b %errorlevel%

:: Attach contract (run_attach_script): %1 = TARGET instance name -
:: RS_INSTANCE keeps meaning "the instance this checkout boots", which
:: NightGrow never does.
if [%1] == [] ( echo ERROR: target instance required & exit /b 1 )
set "RS_TARGET=%~1"
set "ErrorsFile=%ErrorPath%\errors_%RS_TARGET%.txt"

if [%2] == [] ( echo ERROR: mode required & exit /b 1 )
set "mode=%~2"
set "scene=%~3"
if not exist "%scene%" ( echo ERROR: scene not found: %scene% & exit /b 1 )

:: Attach guard - the instance must already be up; we never boot it.
%RealityScan% -getStatus %RS_TARGET%
if errorlevel 1 ( echo ERROR: instance %RS_TARGET% is not running & exit /b 1 )

:: App-global pins, now that the instance is known to answer and before
:: the first operation that depends on them.
echo Applying app pins to %RS_TARGET%
call :applyPins || goto :pinsFailed

if /I "%mode%" == "saveonly"   goto :saveonly
if /I "%mode%" == "census"     goto :census
if /I "%mode%" == "censuslight" goto :censuslight
if /I "%mode%" == "delete2nd"  goto :censuslight
set "outdir=%~4"
set "harvest_a=%~5"
set "harvest_b=%~6"
if not exist "%outdir%" mkdir "%outdir%"
call :run -save "%scene%" || goto :fail
call :run -deselectAllImages || goto :fail
call :run -exportXMP || goto :fail
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; try { foreach ($r in @('%harvest_a%','%harvest_b%')) { if ($r -and (Test-Path -LiteralPath $r)) { Get-ChildItem -LiteralPath $r -Recurse -Filter *.xmp | Where-Object { Select-String -LiteralPath $_.FullName -Pattern 'xcr:Position' -Quiet } | Move-Item -Destination '%outdir%' -Force } } } catch { Write-Output $_.Exception.Message; exit 1 }"
if errorlevel 1 ( echo ERROR: light census harvest failed & goto :fail )
echo NIGHTGROW OK censuslight
exit /b 0

:deletesecond
:: Name-free second-largest deletion. -selectComponent silently no-ops
:: on RS-generated names like 'Component 23 (1)', and BARE
:: selectMaximal/delete after a -load ALSO silently no-op (2026-08-12:
:: identical census after "ok" exit) - the census peel's deselect +
:: exportXMP preamble is what makes component ops take effect, so this
:: mode reproduces the census context EXACTLY, then: delete maximal
:: (promotes victim), delete new maximal (victim), re-import the
:: largest from its census export (%4), save. Exported hydration XMPs
:: are swept to %5 (trash dir). Verified by the caller's census.
set "largest_rsalign=%~4"
set "xmp_trash=%~5"
set "harvest_a=%~6"
set "harvest_b=%~7"
if not exist "%largest_rsalign%" ( echo ERROR: largest export not found: %largest_rsalign% & exit /b 1 )
if not exist "%xmp_trash%" mkdir "%xmp_trash%"
call :run -deselectAllImages || goto :fail
call :run -exportXMP || goto :fail
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; try { foreach ($r in @('%harvest_a%','%harvest_b%')) { if ($r -and (Test-Path -LiteralPath $r)) { Get-ChildItem -LiteralPath $r -Recurse -Filter *.xmp | Move-Item -Destination '%xmp_trash%' -Force } } } catch { Write-Output $_.Exception.Message; exit 1 }"
if errorlevel 1 ( echo ERROR: hydration sweep failed & goto :fail )
call :run -selectMaximalComponent || goto :fail
call :run -deleteSelectedComponent || goto :fail
call :run -selectMaximalComponent || goto :fail
call :run -deleteSelectedComponent || goto :fail
call :run -importComponent "%largest_rsalign%" || goto :fail
call :run -save "%scene%" || goto :fail
echo NIGHTGROW OK deletesecond
exit /b 0

:delete2nd
if /I "%mode%" == "addorphans" goto :addorphans
if /I "%mode%" == "seedpass"   goto :seedpass
if /I "%mode%" == "mergefinal" goto :mergefinal
echo ERROR: unknown mode %mode%
exit /b 1

:saveonly
call :run -save "%scene%" || goto :fail
echo NIGHTGROW OK saveonly
exit /b 0

:census
set "outdir=%~4"
set "harvest_a=%~5"
set "harvest_b=%~6"
if not exist "%outdir%" mkdir "%outdir%"
call :run -save "%scene%" || goto :fail
call :run -setMinComponentSize 2 || goto :fail
set /a comp_index=0
:censusLoop
if %comp_index% GEQ 24 goto :censusDone
if not exist "%outdir%\census_r%comp_index%" mkdir "%outdir%\census_r%comp_index%"
call :run -deselectAllImages || goto :fail
call :run -exportXMP || goto :fail
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; try { foreach ($r in @('%harvest_a%','%harvest_b%')) { if ($r -and (Test-Path -LiteralPath $r)) { Get-ChildItem -LiteralPath $r -Recurse -Filter *.xmp | Where-Object { Select-String -LiteralPath $_.FullName -Pattern 'xcr:Position' -Quiet } | Move-Item -Destination '%outdir%\census_r%comp_index%' -Force } } } catch { Write-Output $_.Exception.Message; exit 1 }"
if errorlevel 1 ( echo ERROR: census harvest move failed & goto :fail )
set "have_poses="
for %%F in ("%outdir%\census_r%comp_index%\*.xmp") do set have_poses=1
if not defined have_poses goto :censusDone
call :run -selectMaximalComponent || goto :fail
call :run -exportSelectedComponentDir "%outdir%" || goto :fail
call :run -deleteSelectedComponent || goto :fail
set /a comp_index+=1
goto :censusLoop
:censusDone
echo Census captured %comp_index% component peel(s) - reloading saved scene
call :run -load "%scene%" || goto :fail
echo NIGHTGROW OK census %comp_index%
exit /b 0

:censuslight
set "outdir=%~4"
set "harvest_a=%~5"
set "harvest_b=%~6"
if not exist "%outdir%" mkdir "%outdir%"
call :run -save "%scene%" || goto :fail
call :run -deselectAllImages || goto :fail
call :run -exportXMP || goto :fail
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; try { foreach ($r in @('%harvest_a%','%harvest_b%')) { if ($r -and (Test-Path -LiteralPath $r)) { Get-ChildItem -LiteralPath $r -Recurse -Filter *.xmp | Where-Object { Select-String -LiteralPath $_.FullName -Pattern 'xcr:Position' -Quiet } | Move-Item -Destination '%outdir%' -Force } } } catch { Write-Output $_.Exception.Message; exit 1 }"
if errorlevel 1 ( echo ERROR: light census harvest failed & goto :fail )
echo NIGHTGROW OK censuslight
exit /b 0

:deletesecond
:: Name-free second-largest deletion. -selectComponent silently no-ops
:: on RS-generated names like 'Component 23 (1)', and BARE
:: selectMaximal/delete after a -load ALSO silently no-op (2026-08-12:
:: identical census after "ok" exit) - the census peel's deselect +
:: exportXMP preamble is what makes component ops take effect, so this
:: mode reproduces the census context EXACTLY, then: delete maximal
:: (promotes victim), delete new maximal (victim), re-import the
:: largest from its census export (%4), save. Exported hydration XMPs
:: are swept to %5 (trash dir). Verified by the caller's census.
set "largest_rsalign=%~4"
set "xmp_trash=%~5"
set "harvest_a=%~6"
set "harvest_b=%~7"
if not exist "%largest_rsalign%" ( echo ERROR: largest export not found: %largest_rsalign% & exit /b 1 )
if not exist "%xmp_trash%" mkdir "%xmp_trash%"
call :run -deselectAllImages || goto :fail
call :run -exportXMP || goto :fail
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; try { foreach ($r in @('%harvest_a%','%harvest_b%')) { if ($r -and (Test-Path -LiteralPath $r)) { Get-ChildItem -LiteralPath $r -Recurse -Filter *.xmp | Move-Item -Destination '%xmp_trash%' -Force } } } catch { Write-Output $_.Exception.Message; exit 1 }"
if errorlevel 1 ( echo ERROR: hydration sweep failed & goto :fail )
call :run -selectMaximalComponent || goto :fail
call :run -deleteSelectedComponent || goto :fail
call :run -selectMaximalComponent || goto :fail
call :run -deleteSelectedComponent || goto :fail
call :run -importComponent "%largest_rsalign%" || goto :fail
call :run -save "%scene%" || goto :fail
echo NIGHTGROW OK deletesecond
exit /b 0

:delete2nd
set "compname=%~4"
if [%4] == [] ( echo ERROR: component name required & exit /b 1 )
call :run -selectComponent "%compname%" || goto :fail
call :run -deleteSelectedComponent || goto :fail
call :run -save "%scene%" || goto :fail
echo NIGHTGROW OK delete2nd %compname%
exit /b 0

:addorphans
set "addlist=%~4"
set "flog=%~5"
set "flparams=%~6"
if not exist "%addlist%" ( echo ERROR: imagelist not found: %addlist% & exit /b 1 )
call :run -add "%addlist%" || goto :fail
if not "%flog%" == "" (
    echo Importing flight log for added images
    call :run -importFlightLog "%flog%" "%flparams%" || goto :fail
)
call :run -deselectAllImages || goto :fail
call :selectFromList "%addlist%" || goto :fail
call :run -editInputSelection "aligFeaturesMode=2" || goto :fail
call :run -editInputSelection "inpEnabled=true" || goto :fail
call :run -deselectAllImages || goto :fail
call :run -save "%scene%" || goto :fail
echo NIGHTGROW OK addorphans
exit /b 0

:seedpass
set "enablelist=%~4"
set "alignparams=%~5"
if not exist "%enablelist%" ( echo ERROR: enable list not found: %enablelist% & exit /b 1 )
if not exist "%alignparams%" ( echo ERROR: align params not found: %alignparams% & exit /b 1 )
call :run -selectAllImages || goto :fail
call :run -editInputSelection "inpEnabled=false" || goto :fail
call :run -deselectAllImages || goto :fail
call :selectFromList "%enablelist%" || goto :fail
call :run -editInputSelection "inpEnabled=true" || goto :fail
call :run -deselectAllImages || goto :fail
call :applyAlignKeys "%alignparams%" || goto :fail
echo Seed-growth align starting
call :run -align || goto :fail
call :run -deselectAllImages || goto :fail
call :run -save "%scene%" || goto :fail
echo NIGHTGROW OK seedpass
exit /b 0

:mergefinal
set "alignparams=%~4"
set "engine=%~5"
if "%engine%" == "" set "engine=merge"
call :run -selectAllImages || goto :fail
call :run -editInputSelection "inpEnabled=true" || goto :fail
call :run -deselectAllImages || goto :fail
call :applyAlignKeys "%alignparams%" || goto :fail
if /I "%engine%" == "align" (
    echo Final merge attempt via ALIGN engine
    call :run -align || goto :fail
) else (
    echo Final merge attempt via rigid -mergeComponents
    call :run -mergeComponents || goto :fail
)
call :run -deselectAllImages || goto :fail
call :run -save "%scene%" || goto :fail
echo NIGHTGROW OK mergefinal %engine%
exit /b 0

:: ---------------- helpers ----------------

:: selectFromList <imagelist> - union-select literal FULL paths, one
:: delegated -selectImage per line (instant, FIFO; no per-line wait).
:selectFromList
for /f "usebackq delims=" %%L in ("%~1") do (
    %RealityScan% -delegateTo %RS_TARGET% -selectImage "%%~L" union
)
exit /b 0

:: applyAlignKeys <xml> - apply EVERY entry of the alignment params file
:: the caller passes, with -set, before the -align / -mergeComponents
:: that follows (-align takes NO parameters in RealityScan 2.x; the sets
:: are instant and FIFO-ordered ahead of the queued command).
::
:: This is AlignZone.bat's settings loop, ported line for line (owner
:: decision 2026-10-03, conservative accuracies: the accuracies an align
:: runs with come from the params file, never from whatever the instance
:: holds - and here the instance is the owner's GUI session, which holds
:: whatever was last clicked). The sfm*/lis* filter this subroutine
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
:: is REFUSED - it would persist into the very GUI session this script
:: attaches to - never skipped; ZERO applied settings is a hard failure.
:: The only differences from AlignZone's loop: the instance is
:: %RS_TARGET% (attach contract), and the refusals RETURN 1 from this
:: subroutine instead of quitting the instance (this script never
:: quits it); the caller's || goto :fail stops the mode before its
:: -align. The file is the CALLER's (%1 of this subroutine), named
:: AlignmentParams here so the loop reads exactly as AlignZone's does. A
:: missing file is refused by name before the loop - the mergefinal mode
:: has no check of its own, and for /f over a missing file only says
:: so on stderr. testing\test_align_all_keys.py holds this loop to
:: AlignZone's and runs it under cmd.
:applyAlignKeys
set "AlignmentParams=%~1"
if not exist "%AlignmentParams%" goto :noAlignParams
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
            %RealityScan% -delegateTo %RS_TARGET% -set "%%A=%%B"
            set /a applied_settings+=1
        )
    )
)
if %applied_settings% EQU 0 goto :noSettings
echo Applied %applied_settings% alignment setting(s) from %AlignmentParams%
exit /b 0

:: Reached only from inside :applyAlignKeys, so exit /b returns from
:: that call with 1 and the caller stops the mode before its -align.
:noAlignParams
echo ERROR: align params not found: %AlignmentParams%
exit /b 1

:appGlobalKey
echo ERROR: %AlignmentParams% names an app-global (app*) setting.
echo   app* keys are application-wide: they persist into the user's own
echo   RealityScan GUI session - the one %RS_TARGET% is - so they need
echo   per-instance approval (docs/AGENT_OPERATIONS.md rule 9). Remove it
echo   from the params file. No -set of this file was delegated after it.
exit /b 1

:noSettings
echo ERROR: ZERO alignment settings were applied from %AlignmentParams%.
echo   The file exists but no "entry key=... value=..." pair could be
echo   parsed from it. The params file is authoritative for what it
echo   names - applying none of it is not reproducible; see AlignZone.bat.
exit /b 1

:fail
echo ERROR: NightGrow %mode% failed - see %ErrorsFile% and RealityScan.log
exit /b 1

:pinsFailed
echo.
echo ERROR: the app pins were not applied to %RS_TARGET% - no operation of
echo        this workflow was delegated to it. The instance was left running
echo        and its scene untouched.
exit /b 1

:: :run - delegate + double waitCompleted + errors-file check (AlignZone
:: pattern; the errors file is cleared by the PYTHON caller per phase so
:: async attribution slips are diagnosed there, not silently absorbed).
:run
%RealityScan% -delegateTo %RS_TARGET% %*
if errorlevel 1 (
    echo ERROR: Failed to delegate command: %*
    exit /b 1
)
ping -n 3 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_TARGET%
ping -n 2 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_TARGET%
if exist "%ErrorsFile%" (
    for %%A in ("%ErrorsFile%") do if %%~zA GTR 0 (
        echo ERROR: RealityScan reported a failure during: %*
        exit /b 1
    )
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
