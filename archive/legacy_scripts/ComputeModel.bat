:: ARCHIVED 2026-10-06 - owner answer 2026-10-06 ("Accept all three
:: open": HANDOFF 2026-10-06 sec. 2 item 3; the question of 2026-10-04).
:: The mesh-only FRONT half of the ON2026 per-feature model chain
:: (2026-08-08), the one script with RS_MESH_DETAIL=normal
:: (-calculateNormalModel, the half-resolution hull of 2026-08-10). Its
:: only callers, run_on2026_run2.py and run_on2026_union.py, were
:: archived 2026-10-04 (../campaign_drivers/); nothing in production
:: reached it. Its rs_preflight.WORKFLOWS row (reconstructs=True) was
:: removed with the move; the launch guard still refuses it by name.
:: Everything below this header is the file as it left Scripts, byte for
:: byte. FINDINGS 2026-10-06.
@echo off
setlocal
:: Mesh-only FRONT half of the per-feature model chain (2026-08-08):
:: load a merged scene, select ONE component, calculate the high model,
:: give it a feature-bound name, save - and LEAVE THE INSTANCE RUNNING
:: with the scene loaded, so finish_model.py / ModelToFinal.bat (the
:: attach-only back half) can texture/simplify/export it. The caller owns
:: quitting the instance afterwards.
::
:: WHY IT EXISTS: GenerateModel.bat's owner recipe includes unconditional
:: keep-largest-mesh-component + large-triangle culls - correct for noisy
:: hull zones, destructive for thin features (masts, a stern flag-pole)
:: that mesh as several islands. ModelToFinal.bat deliberately NEVER
:: calculates a mesh. This is the missing headless mesh step, with NO
:: cleanup: cull decisions belong to the back half's optional gentle cull.
::
:: Arguments:
::   %1 .rsproj scene path (required)
::   %2 component name to model ("" = maximal component)
::   %3 model name to assign (required; feature-bound, e.g.
::      ON2026_RH0041_RH2042_mast_a_HighPoly)

echo Reading default variables
:: Names this script to the preflight gate SetVariables.bat ends with, and
:: carries the gate's verdict out (2 blocked, 3 RealityScan absent, 4 usage).
set "RS_WORKFLOW=%~nx0"
call "%~dp0SetVariables.bat"
if errorlevel 1 exit /b %errorlevel%

set "ResultsLog=%ErrorPath%\results_%RS_INSTANCE%.log"
set "ErrorsFile=%ErrorPath%\errors_%RS_INSTANCE%.txt"

if [%1] == [] ( echo ERROR: scene path required & exit /b 1 )
if [%3] == [] ( echo ERROR: model name required & exit /b 1 )
set "scene_path=%~1"
set "component_name=%~2"
set "model_name=%~3"

if not exist "%scene_path%" ( echo ERROR: scene not found: %scene_path% & exit /b 1 )

echo Starting RealityScan
call "%~dp0startRealityScan.bat" gated
if errorlevel 1 exit /b 1

echo Loading scene
call :run -load "%scene_path%" || goto :fail

if "%component_name%" == "" (
    call :run -selectMaximalComponent || goto :fail
) else (
    call :run -selectComponent "%component_name%" || goto :fail
)

:: The mvs* keys the calculate below runs on (see :applyReconstruction).
call :applyReconstruction || goto :fail

:: RS_MESH_DETAIL (env, optional): high (default) | normal. Normal IS
:: the half-resolution depth-map mesh (mvsNormalDownscaleFactor,
:: default 2) - quarter the cache footprint. The full-res hull mesh
:: needs ~1.4+ TB and exhausted M: on 2026-08-10 (the historical
:: 0x80070070 killer); texture resolution is unaffected either way.
:: NOTE -setDownscaleForDepthMaps errors 0x8000FFFF delegated (same
:: silently-broken CLI class as -setPriorCalibrationGroup, FINDINGS).
if /I "%RS_MESH_DETAIL%" == "normal" (
    echo Calculating NORMAL-detail model [half-res depth maps]
    call :run -calculateNormalModel || goto :fail
) else (
    echo Calculating high model
    call :run -calculateHighModel || goto :fail
)
call :run -renameSelectedModel "%model_name%" || goto :fail

echo Saving scene with the computed model
call :run -save "%scene_path%" || goto :fail

echo ComputeModel done - instance %RS_INSTANCE% left RUNNING with the
echo scene loaded for the attach-only finish step (caller quits it).
exit /b 0

:fail
echo ERROR: ComputeModel workflow failed - see %ErrorsFile%
%RealityScan% -delegateTo %RS_INSTANCE% -quit
exit /b 1

:: :run - delegate one operation, double-wait, abort if RealityScan
:: reported an error (shared pattern - see AlignZone.bat).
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
