:: Shared variables for every RealityScan CLI workflow script - and, at the
:: end, the preflight gate every one of them has to pass (see there).
:: Based on the Epic Games Slovakia CLI samples, adapted for RealityScan 2.2.

:: Switch on/off console output.
@echo off

:: A REAL variable named ERRORLEVEL - someone's "set errorlevel=0" that
:: leaked into the shell - shadows cmd's own for every %errorlevel% in
:: every script. The exit code of the preflight gate at the end of this
:: file would read as that constant, and so would the
:: "exit /b %errorlevel%" of the script that called this one (measured
:: 2026-10-02: a gate exiting 4 came back to the launcher as 0). Not a
:: preflight finding and not bypassable: remove it, FIRST, before anything
:: here can fail. This file runs in the caller's scope, so the removal
:: holds for the rest of the workflow.
:: (No space before the pipe: "set ERRORLEVEL " asks for a name that ends
:: in a space and finds nothing.)
2>nul set ERRORLEVEL|%SystemRoot%\System32\findstr.exe /b /i /c:"ERRORLEVEL=" >nul
if errorlevel 1 goto :errorlevelClean
echo WARNING: a variable named ERRORLEVEL is set in this environment. It hides
echo   cmd's own errorlevel from every script; removed for this run. Remove it
echo   from the shell too:  set ERRORLEVEL=
set "ERRORLEVEL="
:errorlevelClean

:: Path to the RealityScan executable.
:: Resolution order: RS_EXECUTABLE environment variable (set by the Python
:: orchestrator or the user), then standard install locations, newest first.
if defined RS_EXECUTABLE (
    set RealityScan="%RS_EXECUTABLE%"
    goto :exeResolved
)
for %%P in (
    "C:\Program Files\Epic Games\RealityScan_2.2\RealityScan.exe"
    "C:\Program Files\Capturing Reality\RealityScan 2.2\RealityScan.exe"
    "C:\Program Files\Epic Games\RealityScan_2.1\RealityScan.exe"
    "C:\Program Files\Capturing Reality\RealityScan 2.1\RealityScan.exe"
    "C:\Program Files\Epic Games\RealityScan_2.0\RealityScan.exe"
) do (
    if not defined RealityScan if exist %%P set RealityScan=%%P
)
:exeResolved
:: Through a label, not an "exit /b 1" inside a parenthesised block: every
:: caller decides whether to go on from this script's exit code.
if not defined RealityScan goto :noExecutable

:: Name of the headless instance all commands are delegated to. Override
:: RS_INSTANCE to run several instances in parallel (e.g. one per GPU).
if not defined RS_INSTANCE set RS_INSTANCE=RS1

:: Headless toggle: set RS_HEADLESS=0 to boot the instance with its GUI
:: visible (delegation and monitoring work identically); any other value
:: (or unset) keeps the default headless boot.
:: NOTE (2026-08-07): the Python layer always passes RS_HEADLESS
:: explicitly, resolved from rs_settings.json ('realityscan.headless',
:: default = visible; see module_base/settings_store.py). The headless
:: fallback below is therefore only the .bat-side default for hand-run
:: scripts - do not change it here.
set RS_HEADLESS_FLAG=-headless
if /I "%RS_HEADLESS%"=="0" set RS_HEADLESS_FLAG=

:: Root path to work folders where all the datasets are stored
set RootFolder=%~dp0..\

:: Variable storing path to working directory
set workingDir=%~dp0

:: A path to the metadata folder.
set Metadata=%RootFolder%Metadata

:: A path to the models folder.
set Models=%RootFolder%Models
if not exist "%Models%" mkdir "%Models%"

:: A path to the Errors folder (progress/results/error marker files).
set ErrorPath=%RootFolder%Errors
if not exist "%ErrorPath%" mkdir "%ErrorPath%"

:: Variable storing name of file with Error write script.
set ErrorWriter=%ErrorPath%\ErrorWriter.bat

:: Variable storing path to xmp metadata.
set XMPMetadata=%Metadata%\xmp

:: Variable storing name of file with parameters for Alignment settings
set AlignParams=%Metadata%\AlignmentParams.xml

:: Variable storing name of file with parameters for exporting model to .* file format.
set ModelExportParams=%Metadata%\ModelExportParams.xml

:: Variable storing name of file with parameters for exporting model to .glb file format.
set ModelExportParamsGLB=%Metadata%\ModelExportParamsGLB.xml

:: Variable storing name of file with parameters for exporting model to .obj file format.
set ModelExportParamsOBJ=%Metadata%\ModelExportParamsOBJ.xml

:: Variable storing name of file with parameters for exporting model to .fbx file format with U1_V1 tile type.
set ModelExportParamsFBXU1V1=%Metadata%\ModelExportParamsFBX_U1V1.xml

:: Variable storing name of file with parameters for exporting model to .fbx file format with U1_V1 tile type.
set ModelExportParamsFBXU1V1Material=%Metadata%\ModelExportParamsFBX_U1V1_material.xml

:: Variable storing name of file with parameters for exporting model to .fbx file format with U_V tile type.
set ModelExportParamsFBXUV=%Metadata%\ModelExportParamsFBX_UV.xml

:: Variable storing name of file with parameters for exporting model to .fbx file format with UDIM tile type and material creation OFF.
set ModelExportParamsFBXUDIM=%Metadata%\ModelExportParamsFBX_UDIM.xml

:: Variable storing name of file with parameters for exporting model to .fbx file format with UDIM tile type and material creation ON.
set ModelExportParamsFBXUDIMMaterial=%Metadata%\ModelExportParamsFBX_UDIM_material.xml

:: Variable storing name of file with parameters for texturing (MaxTextureCount1 8K UV unwrap)
set Texturing1x8k=%Metadata%\Texturing_MaxTextureCount1_8k.xml

:: Variable storing name of file with parameters for texturing (MaxTextureCount4 8K UV unwrap)
set Texturing4x8k=%Metadata%\Texturing_MaxTextureCount4_8k.xml

:: Variable storing name of file with parameters for texturing (MaxTextureCount1 16K UV unwrap)
set Texturing1x16k=%Metadata%\Texturing_MaxTextureCount1_16k.xml

:: Variable storing name of file with parameters for texturing (Fixed texel size 50% quality UV unwrap)
set TexturingFixedTexSize50=%Metadata%\Texturing_FixedTexelSize50perQuality.xml

:: Variable storing name of file with parameters for texturing (Fixed texel size 100% quality UV unwrap)
set TexturingFixedTexSize100=%Metadata%\Texturing_FixedTexelSize100perQuality.xml

:: Variable storing name of file with parameters for texture reprojection
set ReprojectionParams=%Metadata%\ReprojectionParams.xml

:: Variable storing name of file with parameters for simplification to 500k
set Simplify500k=%Metadata%\Simplify500k_Params.xml

:: Variable storing name of file with parameters for simplification by 50%
set Simplify50per=%Metadata%\Simplify50Per_Params.xml

:: Variable storing name of file with parameters for smoothing to 0.2 and 2 iterations
set SmoothingParams=%Metadata%\Smoothing_02_2_Params.xml

::set variable "reconRegion" for counting files in
set ReconRegion=%RootFolder%ReconRegion

:: Reconstruction settings: the mvs* keys -calculateHighModel and
:: -calculateNormalModel run on. Those commands take NO params file, so the
:: workflows that reconstruct (GenerateModel.bat) apply every entry of this file with -set
:: first, the way AlignZone.bat applies AlignmentParams.xml. The file is the
:: owner's export of the Reconstruction settings panel and DOES NOT EXIST
:: until that export is made (plan 2026-10-02); until then those workflows
:: say so and reconstruct on whatever the instance holds, as they always
:: have. Named here because it is one file for all three workflows.
set ReconstructionParams=%Metadata%\ReconstructionParams.xml

:: ======================================================================
:: PREFLIGHT GATE - every workflow script passes through here.
::
:: WHY (NA167, 2026-10-01): every deliverable of that dive went out in
:: LOCAL coordinates because an export preset carried the wrong coordinate
:: type. RealityScan did what the file said and exited 0; nothing had ever
:: read a params file's CONTENT, the install's format xmls, or the app
:: settings a GUI session had changed. modules/rs_preflight.py now does,
:: and the Python launchers call it before every execution - but a .bat run
:: by hand reaches RealityScan without them. So the same gate runs here, in
:: the one file every workflow script calls first.
::
:: CONTRACT for the calling script:
::     set "RS_WORKFLOW=%~nx0"          production scripts: scopes the gate
::                                      to that script's row of
::                                      rs_preflight.WORKFLOWS. Unset = base
::                                      scope (install, first launch, install
::                                      xmls, app settings; no params files)
::     set "RS_PREFLIGHT_MODE=attach"   attach-only scripts, and nothing else
::     call "%~dp0SetVariables.bat"
::     if errorlevel 1 exit /b %errorlevel%
:: Non-zero means STOP, before startRealityScan.bat:
::     1  RealityScan.exe not found
::     2  preflight blocked           3  RealityScan absent
::     4  the gate was asked wrongly  5  the gate could not run at all
:: NEVER negative: "if errorlevel 1" is FALSE for a negative code, so a
:: crashed interpreter's exit code would wave the workflow through
:: (measured 2026-10-02: a child exiting -5 ran straight past the check).
::
:: BYPASS: RS_PREFLIGHT=off, and only that. It is decided HERE, before an
:: interpreter is looked for, because the bypass has to work on the machine
:: whose Python is the thing that is broken. There is deliberately NO
:: "already gated" variable: one left behind in an operator's shell would
:: skip the gate for every script run from that shell afterwards. The one
:: cross-process excuse is RS_PREFLIGHT_DONE, which a Python launcher sets
:: on its child and PYTHON validates against a live token - this file only
:: passes the environment through.
::
:: LEFT BEHIND for the scripts that run after this one:
::     RS_REPO_ROOT    the checkout root (the directory that holds "modules")
::     RS_PF_RC        the gate's own exit code: 0 when it ran and PASSED in
::                     this call, EMPTY when it was bypassed or could not be
::                     run. startRealityScan.bat takes "0" here as the
::                     evidence behind its "gated" argument.
::     RS_PYTHON_CMD   the interpreter that ran the gate; EMPTY when the
::                     gate was bypassed and when it did not pass. Invoke it
::                     exactly like this:
::                         pushd "%RS_REPO_ROOT%"
::                         call %RS_PYTHON_CMD% -m modules.rs_preflight ...
::                         set "rc=%errorlevel%"
::                         popd
::                     - NO quotes around the variable: a path value carries
::                       its own, and "py -3" is two words;
::                     - ALWAYS through call: an interpreter that is itself
::                       a .bat shim (pyenv-win's is) otherwise never
::                       returns, and the workflow ends there with exit 0;
::                     - errorlevel into a variable BEFORE popd.
:: ======================================================================
set "RS_PYTHON_CMD="
set "RS_PF_RC="
for %%R in ("%~dp0..\..\..\..") do set "RS_REPO_ROOT=%%~fR"
set "RS_PF_WHAT=%RS_WORKFLOW%"
set "RS_PF_SCOPE=--workflow %RS_WORKFLOW%"
if not defined RS_WORKFLOW set "RS_PF_WHAT=this script"
if not defined RS_WORKFLOW set "RS_PF_SCOPE=--workflow base"

:: ONE definition of the bypass: rs_preflight.bypassed() strips the blanks
:: around the value, so this file does too, and stores what it found for
:: every later  if /I "%RS_PREFLIGHT%" == "off"  (the :applyPins of
:: startRealityScan.bat and ModelToFinal.bat). It used to
:: compare the raw value.   set RS_PREFLIGHT=off && Script.bat   stores
:: "off " - cmd keeps the space in front of the && - and that was a bypass
:: to Python and none here: with no interpreter the run stopped under a
:: message naming the very bypass it had been given, and with one the gate
:: printed its BYPASSED banner while :applyPins pushed all five pins into a
:: reused or attached instance of a run where nothing had been verified
:: (review 2026-10-02). One word, "off" in any case, nothing after it.
for /f "tokens=1,2" %%A in ("%RS_PREFLIGHT%") do if /I "%%A" == "off" if "%%B" == "" set "RS_PREFLIGHT=off"
if /I "%RS_PREFLIGHT%" == "off" goto :preflightBypassed

:: Mode. attach is the one thing only the calling script knows. boot or
:: reuse is MEASURED here, never taken on trust: startRealityScan.bat reuses
:: an instance that already answers to %RS_INSTANCE%, and the gate judges a
:: running instance differently - an install xml repaired under it is not
:: re-read until it restarts, and RS_PREFLIGHT_REPAIR=hybrid/refuse keeps
:: the app pins off it. Gated as "boot", both would pass unseen.
:: Any other value is left for the gate to refuse by name (exit 4). attach
:: is passed on whoever set it - this file cannot tell the script that
:: declared it from a shell that still holds it - so startRealityScan.bat
:: refuses to boot or reuse on anything but a boot or reuse verdict.
if not defined RS_PREFLIGHT_MODE set "RS_PREFLIGHT_MODE=boot"
if /I "%RS_PREFLIGHT_MODE%" == "boot" goto :preflightMeasureMode
if /I "%RS_PREFLIGHT_MODE%" == "reuse" goto :preflightMeasureMode
goto :preflightModeKnown
:preflightMeasureMode
set "RS_PREFLIGHT_MODE=boot"
call %RealityScan% -getStatus %RS_INSTANCE% >nul 2>&1
if not errorlevel 1 set "RS_PREFLIGHT_MODE=reuse"
:preflightModeKnown

:: Interpreter: RS_PYTHON (a path or a command the operator set - or, when
:: a Python launcher started this script, that launcher's own interpreter,
:: which RealityScanCLI names on its child's environment so the gate and
:: the --pins query below do not depend on this PATH), then the py
:: launcher, then python. Each is PROVEN with -c "import sys" before it
:: is trusted: the Microsoft Store "python" stub is on PATH on a machine
:: with no Python at all, prints an advert and runs nothing, and the
:: NA165/NA168 box has no py launcher (CONTRIBUTING.md, Environment).
if not defined RS_PYTHON goto :preflightTryLauncher
set "RS_PF_TRY=%RS_PYTHON:"=%"
set "RS_PYTHON_CMD=%RS_PYTHON%"
if exist "%RS_PF_TRY%" set RS_PYTHON_CMD="%RS_PF_TRY%"
call :preflightProve
if not errorlevel 1 goto :preflightHaveInterpreter
echo WARNING: RS_PYTHON is set but did not run  -c "import sys" :
echo   %RS_PYTHON%
echo   Trying  py -3  and  python  instead. Correct or unset RS_PYTHON.
:preflightTryLauncher
set "RS_PYTHON_CMD=py -3"
call :preflightProve
if not errorlevel 1 goto :preflightHaveInterpreter
set "RS_PYTHON_CMD=python"
call :preflightProve
if not errorlevel 1 goto :preflightHaveInterpreter
set "RS_PYTHON_CMD="
goto :preflightNoInterpreter

:preflightHaveInterpreter
if not exist "%RS_REPO_ROOT%\modules\rs_preflight.py" goto :preflightNoModule
pushd "%RS_REPO_ROOT%"
if errorlevel 1 goto :preflightNoModule
call %RS_PYTHON_CMD% -m modules.rs_preflight --gate --exe %RealityScan%
set "RS_PF_RC=%errorlevel%"
popd
if "%RS_PF_RC%" == "0" exit /b 0
goto :preflightStopped

:: :preflightProve - does %RS_PYTHON_CMD% run Python? 0 only for an exit
:: code of exactly 0 (a negative one passes "if not errorlevel 1").
:preflightProve
call %RS_PYTHON_CMD% -c "import sys" >nul 2>&1
if errorlevel 1 exit /b 1
if not errorlevel 0 exit /b 1
exit /b 0

:preflightBypassed
echo ======================================================================
echo RS_PREFLIGHT=off - PREFLIGHT BYPASSED for %RS_PF_WHAT%.
echo NOTHING was verified: not the RealityScan install, not the params files,
echo not the install xml formats, not the app settings. No interpreter was
echo looked for, so no app pin beyond the boot line is applied either.
echo Unset RS_PREFLIGHT to restore the gate.
echo ======================================================================
exit /b 0

:preflightStopped
set "RS_PF_EXIT=%RS_PF_RC%"
if %RS_PF_RC% LSS 1 set "RS_PF_EXIT=5"
echo.
echo ERROR: the RealityScan preflight STOPPED %RS_PF_WHAT% - the gate exited %RS_PF_RC%.
echo   2 = blocked, 3 = RealityScan absent, 4 = the gate was asked wrongly; any
echo   other code means the gate itself failed. Its reasons are printed above.
echo   To read them again without changing anything:
echo     cd /d "%RS_REPO_ROOT%"
echo     %RS_PYTHON_CMD% -m modules.rs_preflight --check %RS_PF_SCOPE% --mode %RS_PREFLIGHT_MODE% --exe %RealityScan%
echo   To repair what can be repaired, run this instead of the --check line above:
echo     cd /d "%RS_REPO_ROOT%"
echo     %RS_PYTHON_CMD% -m modules.rs_preflight --fix %RS_PF_SCOPE% --mode %RS_PREFLIGHT_MODE% --exe %RealityScan%
echo   The one bypass is  set RS_PREFLIGHT=off  - nothing is verified then.
:: The interpreter is evidence of a gate that PASSED (:applyPins reads it
:: that way). It was resolved before the gate ran, so it is taken back
:: here, after the hint above has printed it: a caller that does not stop
:: on this return must not find it.
set "RS_PYTHON_CMD="
exit /b %RS_PF_EXIT%

:preflightNoInterpreter
echo.
echo ERROR: no Python interpreter, so the RealityScan preflight cannot run and
echo   %RS_PF_WHAT% is STOPPED. Tried, each with  -c "import sys" :
echo     RS_PYTHON, then  py -3 , then  python
echo   The Microsoft Store "python" on PATH is a stub that runs nothing.
echo   Set RS_PYTHON to a Python 3 interpreter - a full path or a command:
echo     set RS_PYTHON=C:\path\to\python.exe
echo   The one bypass is  set RS_PREFLIGHT=off  - nothing is verified then.
exit /b 5

:preflightNoModule
echo.
echo ERROR: the RealityScan preflight cannot run, so %RS_PF_WHAT% is STOPPED:
echo   modules\rs_preflight.py was not found under the checkout root
echo     %RS_REPO_ROOT%
echo   This script expects to sit in modules\realityscan_interface\RS_CLI\Scripts
echo   of a complete checkout. Restore the file (git checkout) or run the
echo   script from the repository, not from a copy of the Scripts folder.
echo   The one bypass is  set RS_PREFLIGHT=off  - nothing is verified then.
set "RS_PYTHON_CMD="
exit /b 5

:noExecutable
echo ERROR: RealityScan.exe not found in any standard install location.
echo Set the RS_EXECUTABLE environment variable to the full path of RealityScan.exe.
exit /b 1
