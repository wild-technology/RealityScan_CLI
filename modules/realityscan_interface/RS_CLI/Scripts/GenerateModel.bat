@echo off
setlocal
:: Model generation for an already-aligned scene - owner-specified recipe
:: (2026-07-23):
::   Generate High -> remove marginal (edge) triangles -> remove large
::   triangles (30 threshold) -> keep largest connected component ->
::   close holes -> clean model (the CLI equivalent of the GUI Check
::   Integrity / Check Topology FIX actions; the checks themselves have
::   no CLI commands) -> simplify (noise) -> generate texture ->
::   simplify (smooth) in 70 percent passes down to 10 M triangles, with
::   clean between (owner 2026-12-09; was seven 80 percent passes) ->
::   unwrap -> reproject high-poly texture.
::
:: Selection semantics: RealityScan's Filter Selection
:: (-removeSelectedTriangles) removes the SELECTED triangles, so the
:: edge/large steps filter directly and only the largest-component step
:: needs -invertTrianglesSelection first.
::
:: Texture-with-holes rationale: texture is generated AFTER
:: closeHoles+cleanModel, so hole-fill triangles receive real image
:: texture with multi-band blending (underwater holes are usually
:: weakly-reconstructed but CAMERA-VISIBLE areas). The final
:: reprojection then maps between two already-manifold models - no
:: nodata patches. Never texture the holey model and reproject onto the
:: closed one. (docs/history/settings-evaluation-2026-07.md)
::
:: Models kept, each prefixed with the component name (see model_tag
:: below): <comp>_HighPoly_Raw (generate high), <comp>_HighPoly_Textured
:: (textured, pre-simplification), <comp>_Simplified_Textured (final).
:: The prefix is what makes running this once per component against one
:: shared project safe.
::
:: Arguments:
::   %1 .rsproj scene path (from AlignZone.bat or MergeZoneComponents.bat)
::   %2 component name to model ("" = maximal component)
::   %3 large-triangle threshold (default 30; -selectLargeTrianglesRel
::      units: multiples of the average edge length)
::
:: Daily saves (RS_PROJECTS_DIR/RS_PROJECT_LABEL/RS_PROJECT_DATE set by
:: the Python orchestrator): after texture and after the final model,
:: to RC_projects\{label}_merged_YYYYMMDD.rsproj.

echo Reading default variables
:: Names this script to the preflight gate SetVariables.bat ends with, and
:: carries the gate's verdict out (2 blocked, 3 RealityScan absent, 4 usage).
set "RS_WORKFLOW=%~nx0"
call "%~dp0SetVariables.bat"
if errorlevel 1 exit /b %errorlevel%
set "MetadataDir=%Metadata%"
:: Texture budget (owner 2026-07-29): no more than FOUR large textures.
:: unwrapStyle=MaxTexturesCount auto-adapts the TEXEL SIZE to fit the count,
:: so the budget caps cost while small components use fewer/smaller pages.
:: Previously 2 x 16K (high poly) and 1 x 16K (simplified unwrap).
::
:: NAMING (corrected 2026-09-03): this comment used to call MaxTexturesCount
:: "the adaptive mode". It is not. AdaptiveTexelSize is a DIFFERENT value of
:: the same key - it clamps an estimated texel between unwrapMinTexelSize and
:: unwrapMaxTexelSize and emits however many pages that needs. The nickname
:: cost real time: asked for "adaptive", this repo would have reached for the
:: wrong style. See Texturing_AdaptiveTexel_4k.xml for the real one.
:: 8K cap (owner 2026-07-31): both texture passes limited to 4 x 8K.
:: Owner 2026-09-14: AdaptiveTexelSize, 8K cap, exported from the owner's GUI. These are the
:: first profiles here to carry the txt* keys; the old MaxTexturesCount files set unwrap keys
:: only, so every texturing setting fell through to whatever the project had stored.
set "HighModelTexture=%MetadataDir%\Texturing_AdaptiveTexel_8k.xml"
set "SimplifyNoise=%MetadataDir%\SimplifyNoise_Params.xml"
set "SimplifySmooth=%MetadataDir%\SimplifySmooth_70per_Params.xml"
:: Owner 2026-12-09: "iterative 70% simplification down to 10m tris". The
:: target lives in TWO places that must agree: simplify_target here, which
:: the loop in step [7/8] compares a MEASURED triangle count against, and
:: mvsFltTargetTrisCountAbs in SimplifyTarget, the absolute preset of the
:: last pass. A 70 percent pass that would land under the target is replaced
:: by that one absolute pass, so the model ends at the target and not at
:: anything down to 70 percent of it.
set "SimplifyTarget=%MetadataDir%\SimplifySmooth_10M_Params.xml"
set "simplify_target=10000000"
set "simplify_max_passes=40"
:: Owner decision 2026-10-02, "16K per Nira": the deliverable unwrap is the same
:: AdaptiveTexelSize profile with unwrapMaxTexResolution=16384 (Nira's maximum).
set "UnwrapSimplified=%MetadataDir%\Unwrapping_Simplified_AdaptiveTexel_16k.xml"
:: AdaptiveTexelSize rejects some meshes outright (0x83000003 in seconds, scene unchanged):
:: NA167 077, and NA165 c5 before it. Fall back to MaxTexturesCount there - owner 2026-09-21.
set "UnwrapFallback=%MetadataDir%\Unwrapping_Simplified_4x8k.xml"
set "ReprojectionParams=%MetadataDir%\ReprojectionParams.xml"

set "ResultsLog=%ErrorPath%\results_%RS_INSTANCE%.log"
set "ErrorsFile=%ErrorPath%\errors_%RS_INSTANCE%.txt"
:: The triangle count of the selected model is read from RealityScan's own
:: Selected Model report (the measurement primitive of run_decimate.py,
:: probed 2026-09-03). The template ships in the install, beside the exe.
set "MeasureReport=%ErrorPath%\measure_%RS_INSTANCE%.html"
for %%E in (%RealityScan%) do set "ReportTemplate=%%~dpEReports\SelectedModel.html"

if [%1] == [] ( echo ERROR: scene path required. Nothing was started. & echo   Usage:   %~nx0 "SCENE.rsproj" [COMPONENT] [LARGE_TRIANGLE_THRESHOLD] & echo   Example: %~nx0 "D:\dive\merged.rsproj" c_0001 30 & exit /b 1 )
set "scene_path=%~1"
set "component_name=%~2"
set "large_tri_threshold=%~3"
if "%large_tri_threshold%" == "" set "large_tri_threshold=30"

:: Every model name is namespaced by the component being modelled.
:: WHY: this workflow is run ONCE PER COMPONENT against the SAME saved
:: project (merge_zones --auto_model), so fixed names collide across runs.
:: The killer is step [8/8], which resolves its operands BY NAME - with a
:: second component's "HighPoly_Textured" in the scene, -reprojectTexture
:: can map one component's texture onto another's mesh, silently. Names
:: are also how the intermediate-cleanup loop finds what to delete.
set "model_tag=%component_name%"
if "%model_tag%" == "" set "model_tag=maximal"

if not exist "%scene_path%" ( echo ERROR: scene not found: %scene_path% & exit /b 1 )

:: Every params file this recipe hands RealityScan, checked BEFORE an
:: instance boots. What RealityScan does with a params path that does not
:: exist is not characterised (rs-reference 09 sec. 1.10) - nothing here
:: may depend on it erroring, and its checklist (sec. 5.5) is this check.
:: The fallback unwrap is on the list: it is first read hours in, after the
:: adaptive unwrap has already been rejected. The file name is echoed from
:: the for variable, never from %var% inside the block: a checkout path
:: with a closing parenthesis in it would end the block early.
set "missing_params="
for %%F in ("%HighModelTexture%" "%SimplifyNoise%" "%SimplifySmooth%" "%SimplifyTarget%" "%UnwrapSimplified%" "%UnwrapFallback%" "%ReprojectionParams%" "%ReportTemplate%") do if not exist %%F ( echo ERROR: params file not found: %%~F& set "missing_params=1" )
if defined missing_params goto :paramsMissing

echo Scene: %scene_path%
echo Component: %component_name%
echo Large-triangle threshold: %large_tri_threshold%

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

echo [1/8] Generating high model
call :applyReconstruction || goto :fail
call :run -calculateHighModel || goto :fail
call :run -renameSelectedModel "%model_tag%_HighPoly_Raw" || goto :fail

echo [2/8] Removing marginal (edge) triangles
set "step_skipped="
call :try_filter -selectMarginalTriangles
if not defined step_skipped call :run -renameSelectedModel "%model_tag%_Cleanup1" || goto :fail

echo [3/8] Removing large triangles (threshold %large_tri_threshold%)
set "step_skipped="
call :try_filter -selectLargeTrianglesRel %large_tri_threshold%
if not defined step_skipped call :run -renameSelectedModel "%model_tag%_Cleanup2" || goto :fail

echo [4/8] Keeping only the largest connected component
call :run -selectLargestModelComponent || goto :fail
call :run -invertTrianglesSelection || goto :fail
set "step_skipped="
call :try_remove
if not defined step_skipped call :run -renameSelectedModel "%model_tag%_Cleanup3" || goto :fail

echo [5/8] Closing holes and cleaning to a manifold model
call :run -closeHoles || goto :fail
call :run -cleanModel || goto :fail
call :run -renameSelectedModel "%model_tag%_Manifold" || goto :fail

echo [6/8] Noise-reduction simplify + texture
call :run -simplify "%SimplifyNoise%" || goto :fail
call :run -renameSelectedModel "%model_tag%_HighPoly" || goto :fail
call :run -calculateTexture "%HighModelTexture%" || goto :fail
call :run -renameSelectedModel "%model_tag%_HighPoly_Textured" || goto :fail

if defined RS_PROJECTS_DIR if defined RS_PROJECT_LABEL (
    if not exist "%RS_PROJECTS_DIR%" mkdir "%RS_PROJECTS_DIR%"
    echo Saving daily project copy - texture milestone
    call :run -save "%RS_PROJECTS_DIR%\%RS_PROJECT_LABEL%_merged_%RS_PROJECT_DATE%.rsproj" || goto :fail
)

echo [7/8] Simplification - 70%% passes down to %simplify_target% triangles, each with largest-component filter + clean
:: Owner 2026-12-09: 70 percent passes until the model is at or under
:: simplify_target (was SEVEN 80 percent passes, owner 2026-09-21, which left
:: Gordon at 60.2 M triangles and NA167 050 at 108.9 M). The pass count
:: depends on where the mesh starts, so it is MEASURED before every pass and
:: never assumed. Labels and goto, no ( ) block: see :unwrapFallback.
:: A count of ten digits or more does not fit cmd's 32-bit arithmetic; such
:: a model is far above any target and simply takes a 70 percent pass.
set /a pass_no=0
:simplifyLoop
call :measure_tris || goto :fail
echo   %model_tris% triangles after %pass_no% simplification pass(es)
if defined tris_over_int32 goto :simplifyRelative
if %model_tris% LEQ %simplify_target% goto :simplifyDone
set /a next_tris=model_tris/10*7
if %next_tris% LSS %simplify_target% goto :simplifyToTarget
:simplifyRelative
set "pass_preset=%SimplifySmooth%"
goto :simplifyPass
:simplifyToTarget
set "pass_preset=%SimplifyTarget%"
:simplifyPass
set /a pass_no+=1
if %pass_no% GTR %simplify_max_passes% goto :simplifyRunaway
call :simplify_pass %pass_no% || goto :fail
goto :simplifyLoop
:simplifyDone

:: Owner directive 2026-09-10: close holes with an explicit maxEdgesCount
:: AFTER the final simplification and BEFORE the unwrap/reproject, so the
:: mesh that receives the reprojected texture is already closed.
:: The rename to _Simplified comes AFTER this pair, not before it:
:: -cleanModel yields a NEW model (which is why every other use of it in
:: this file is followed by a rename). Naming _Simplified first left that
:: name on the pre-close mesh, -unwrap ran on the unnamed post-close mesh,
:: and -reprojectTexture then failed against a target with no UVs
:: (observed 2026-09-10, result code 2181038111).
call :run -closeHoles 10000 || goto :fail
call :run -cleanModel || goto :fail
call :run -renameSelectedModel "%model_tag%_Simplified" || goto :fail

echo [8/8] Unwrapping and reprojecting high-poly texture
:: adaptive first; on rejection retry with MaxTexturesCount rather than failing the component
:: The retry is :unwrapFallback, not a || ( call :run ... ) block: that block could never
:: succeed, because the rejected adaptive unwrap left its line in the STICKY errors file and
:: the fallback's own :run failed on it (FINDINGS 2026-10-02 [PREFLIGHT] "GenerateModel.bat's
:: unwrap fallback cannot succeed"; rs-reference 12 F-96). Owner decision 2026-10-03.
call :run -unwrap "%UnwrapSimplified%" || call :unwrapFallback || goto :fail
call :run -reprojectTexture "%model_tag%_HighPoly_Textured" "%model_tag%_Simplified" "%ReprojectionParams%" || goto :fail
call :run -selectModel "%model_tag%_Simplified" || goto :fail
call :run -renameSelectedModel "%model_tag%_Simplified_Textured" || goto :fail

:: NO save before the cleanup loop. Saving with all ~15 models still present
:: costs an inordinate amount of time and disk - owner-observed, and measured
:: here: zone_1_c0's saves consumed ~81 GB with the extra write in place. The
:: deliverable is protected instead by the double-wait in :try_delete_model,
:: which reliably detects a no-op select on a missing intermediate before any
:: delete runs (audit #4). Only the three kept models are ever saved.
echo Deleting intermediate models
for %%M in (Cleanup1 Cleanup2 Cleanup3 Manifold HighPoly) do (
    call :try_delete_model "%model_tag%_%%M"
)
:: The simplification intermediates: as many as step [7/8] made.
for /L %%P in (1,1,%pass_no%) do (
    call :try_delete_model "%model_tag%_SimplifyPass%%PRaw"
    call :try_delete_model "%model_tag%_SimplifyPass%%P"
)
:: A filter/simplify step can leave a DEFAULT-NAMED residual behind - the
:: H2024 run produced one "Model N" per component (owner-observed in the
:: GUI, 2026-07-29), most likely from the large-triangle cleanup path.
:: Default names carry no component prefix, so they are swept separately.
:: Residuals from EARLIER components persist in the shared project, so by
:: the sixth component the name can be "Model 6" - sweep to 9.
:: try_delete_model is tolerant: absent names are skipped silently.
for %%M in ("Model 1" "Model 2" "Model 3" "Model 4" "Model 5" "Model 6" "Model 7" "Model 8" "Model 9") do (
    call :try_delete_model %%M
)

:: POSITIVE PROOF the deliverable survived the sweep, before the save
:: persists whatever is left. The deletes above rest entirely on
:: RealityScan writing an error for a missing model name - the one
:: assumption the fact base says not to make (silence is not success)
:: - and :try_delete_model own header records the hazard: a no-op
:: -selectModel leaves the PREVIOUS selection live and the following
:: -deleteSelectedModel then targeted the deliverable (audit #4).
:: One delegated op, and a silently eaten model can no longer be
:: written to disk as if it were the product (audit 2026-08-07).
echo Verifying the deliverable still exists
call :run -selectModel "%model_tag%_Simplified_Textured" || goto :deliverableGone

echo Saving project
call :run -save "%scene_path%" || goto :fail

if defined RS_PROJECTS_DIR if defined RS_PROJECT_LABEL (
    echo Saving daily project copy - final model milestone
    call :run -save "%RS_PROJECTS_DIR%\%RS_PROJECT_LABEL%_merged_%RS_PROJECT_DATE%.rsproj" || goto :fail
)

echo Shutting down RealityScan instance %RS_INSTANCE%
%RealityScan% -delegateTo %RS_INSTANCE% -quit
exit /b 0

:deliverableGone
echo ERROR: %model_tag%_Simplified_Textured is GONE after the intermediate
echo   sweep - the project was NOT saved, so the pre-sweep scene on disk is
echo   still intact. Re-run and check the delete loop.
goto :fail

:paramsMissing
echo ERROR: GenerateModel reads every params file named above. Nothing was
echo   started. Restore the missing ones from the repository (git checkout).
echo   SelectedModel.html is RealityScan's own report template: it ships in
echo   the Reports folder of the install, beside the executable.
exit /b 1

:simplifyRunaway
echo ERROR: %simplify_max_passes% simplification passes and the model is still
echo   above %simplify_target% triangles - a pass is not reducing it. Stopped.
goto :fail

:fail
echo ERROR: model workflow failed - see %ErrorsFile% and the RealityScan log
%RealityScan% -delegateTo %RS_INSTANCE% -quit
exit /b 1

:: :try_filter <selectCmd...> - tolerant select + remove pair: when the
:: selection finds nothing (or the remove balks at an empty selection),
:: the step is SKIPPED, evidence preserved, workflow continues - a clean
:: mesh with no marginal/large triangles must not abort the recipe.
:try_filter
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
        %SystemRoot%\System32\findstr.exe /c:"2147942487" /c:"2181038335" "%ErrorsFile%" >nul || (
            echo ERROR: selection %* reported a NON-whitelisted failure
            exit /b 1
        )
        echo NOTE: selection %* reported a whitelisted empty-selection code - skipping filter
        move /y "%ErrorsFile%" "%ErrorPath%\expected_select_%RS_INSTANCE%.txt" >nul
        set "step_skipped=1"
        exit /b 0
    )
)
call :try_remove
exit /b 0

:: :try_remove - tolerant -removeSelectedTriangles (empty selections may
:: error; skipping is the correct outcome).
:try_remove
%RealityScan% -delegateTo %RS_INSTANCE% -removeSelectedTriangles
if errorlevel 1 (
    echo ERROR: Failed to delegate -removeSelectedTriangles
    exit /b 1
)
ping -n 3 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
ping -n 2 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
if exist "%ErrorsFile%" (
    for %%A in ("%ErrorsFile%") do if %%~zA GTR 0 (
        %SystemRoot%\System32\findstr.exe /c:"2147942487" /c:"2181038335" "%ErrorsFile%" >nul || (
            echo ERROR: removeSelectedTriangles reported a NON-whitelisted failure
            exit /b 1
        )
        echo NOTE: removeSelectedTriangles reported a whitelisted empty-selection code
        move /y "%ErrorsFile%" "%ErrorPath%\expected_select_%RS_INSTANCE%.txt" >nul
        set "step_skipped=1"
    )
)
exit /b 0

:: :try_delete_model <name> - delete an intermediate model if it exists;
:: missing intermediates (skipped filter steps) are not an error.
:: Uses the SAME double-wait shape as every other subroutine: the old single
:: short wait could return before the instance picked the select up, so a
:: no-op select on a missing name left the PREVIOUS selection live - which at
:: loop entry is the final textured model - and the delete that followed
:: targeted the deliverable (audit #4). Evidence moves get per-model names so
:: twelve iterations stop overwriting each other.
:try_delete_model
%RealityScan% -delegateTo %RS_INSTANCE% -selectModel "%~1"
if errorlevel 1 (
    echo NOTE: could not delegate -selectModel %~1 - leaving intermediate in place
    exit /b 0
)
ping -n 3 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
ping -n 2 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
if exist "%ErrorsFile%" (
    for %%A in ("%ErrorsFile%") do if %%~zA GTR 0 (
        move /y "%ErrorsFile%" "%ErrorPath%\expected_select_%RS_INSTANCE%_%~1.txt" >nul
        exit /b 0
    )
)
%RealityScan% -delegateTo %RS_INSTANCE% -deleteSelectedModel
ping -n 3 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
ping -n 2 127.0.0.1 >nul
%RealityScan% -waitCompleted %RS_INSTANCE%
if exist "%ErrorsFile%" (
    for %%A in ("%ErrorsFile%") do if %%~zA GTR 0 (
        move /y "%ErrorsFile%" "%ErrorPath%\expected_delete_%RS_INSTANCE%_%~1.txt" >nul
    )
)
exit /b 0

:: :unwrapFallback - step [8/8]'s adaptive unwrap failed: unwrap the same mesh
:: with MaxTexturesCount (%UnwrapFallback%) instead, but ONLY when the failure
:: is the rejection that fallback exists for. Owner decision 2026-10-03
:: ("implement generate-model fix"); FINDINGS 2026-10-02 [PREFLIGHT]
:: "GenerateModel.bat's unwrap fallback cannot succeed: the errors file is
:: sticky"; rs-reference 12 F-96.
::
:: WHY the move: :run fails whenever errors_<inst>.txt is non-empty, and the
:: ErrorWriter hook only ever APPENDS to it, so the adaptive unwrap's line
:: failed the fallback's own :run whatever the fallback did. An EXPECTED
:: failure is MOVED to expected_unwrap_<inst>.txt - never deleted, it is the
:: evidence (CONTRIBUTING.md hard rule 4; the shape of :try_filter and
:: :try_delete_model above) - and only then does the fallback run, through
:: :run as usual, so a fallback that fails as well still ends in :fail.
::
:: WHICH failures: AdaptiveTexelSize rejects some meshes outright with
:: 0x83000003, in seconds, scene unchanged (NA167 077 2026-09-21, NA165 c5
:: 2026-09-03); the NA167 sweep driver (<NA167>\_run\model_sweep.py,
:: ADAPTIVE_REJECT) treats 0x83000002 as the same rejection, so this does
:: too. ErrorWriter.bat writes one line per failure,
:: "... finished with result code <decimal> in <n> seconds.", so they are
:: matched as 2197815299 / 2197815298 - two strings of EQUAL length, as
:: findstr can miss a match among literal strings of different lengths.
:: EVERY line must carry one of them. A line with any other code, an empty
:: or missing file (the unwrap was never delegated) or a file findstr cannot
:: read is a real failure: it stays where it is for :fail and the operator,
:: because falling back over it would hide it. Labels only, no ( ) block: a
:: params path with a closing parenthesis in it would end a block early.
:unwrapFallback
set "unwrap_errors_size=0"
if exist "%ErrorsFile%" for %%A in ("%ErrorsFile%") do set "unwrap_errors_size=%%~zA"
if "%unwrap_errors_size%" == "0" goto :unwrapNotRejected
%SystemRoot%\System32\findstr.exe /l /c:"result code 2197815299 " /c:"result code 2197815298 " "%ErrorsFile%" >nul || goto :unwrapNotRejected
%SystemRoot%\System32\findstr.exe /l /v /c:"result code 2197815299 " /c:"result code 2197815298 " "%ErrorsFile%" >nul
if errorlevel 2 goto :unwrapNotRejected
if not errorlevel 1 goto :unwrapNotRejected
move /y "%ErrorsFile%" "%ErrorPath%\expected_unwrap_%RS_INSTANCE%.txt" >nul
if exist "%ErrorsFile%" goto :unwrapNotMoved
echo   adaptive unwrap rejected this mesh - falling back to %UnwrapFallback%
echo   The rejection, kept in %ErrorPath%\expected_unwrap_%RS_INSTANCE%.txt:
type "%ErrorPath%\expected_unwrap_%RS_INSTANCE%.txt"
call :run -unwrap "%UnwrapFallback%" || exit /b 1
echo   Fallback unwrap done: %model_tag%_Simplified is unwrapped with %UnwrapFallback%
exit /b 0

:unwrapNotRejected
echo ERROR: the adaptive unwrap failed, and not with the AdaptiveTexelSize
echo   rejection the fallback is for: %ErrorsFile%
echo   is missing or empty (the unwrap was not delegated), or holds a line
echo   without result code 2197815299 / 2197815298. No fallback - the failure
echo   stays in that file.
exit /b 1

:unwrapNotMoved
echo ERROR: %ErrorsFile%
echo   could not be moved aside to expected_unwrap_%RS_INSTANCE%.txt, so the
echo   fallback unwrap would be blamed for the adaptive rejection. No fallback.
exit /b 1

:: :run - delegate one operation, double-wait, abort on reported error
:: (see AlignZone.bat for the rationale).
:simplify_pass
:: one pass with %pass_preset% (70 percent, or the absolute target for the last one):
:: simplify, keep only the largest connected component (simplification can
:: shed satellite fragments), clean, then rename - -cleanModel yields a NEW model.
set "pass_no=%~1"
call :run -simplify "%pass_preset%" || exit /b 1
call :run -renameSelectedModel "%model_tag%_SimplifyPass%pass_no%Raw" || exit /b 1
call :run -selectLargestModelComponent || exit /b 1
call :run -invertTrianglesSelection || exit /b 1
set "step_skipped="
call :try_remove
call :run -cleanModel || exit /b 1
call :run -renameSelectedModel "%model_tag%_SimplifyPass%pass_no%" || exit /b 1
exit /b 0

:: :measure_tris - model_tris = the triangle count of the SELECTED model.
:: -exportReport renders the Selected Model report; in it the count sits on
:: the line after its label, as "<td>N</td>". Anything short of a plain
:: number is a failure: the loop that reads this decides how many passes a
:: model gets, and a guess there is a wrong deliverable. The report is this
:: script's own scratch file, removed before each export so that a report
:: that was NOT written can never be read as the previous one.
:measure_tris
set "model_tris="
set "tris_line="
set "tris_cell="
set "tris_over_int32="
if exist "%MeasureReport%" del "%MeasureReport%"
call :run -exportReport "%MeasureReport%" "%ReportTemplate%" || exit /b 1
if not exist "%MeasureReport%" goto :measureFailed
for /f "usebackq delims=:" %%N in (`%SystemRoot%\System32\findstr.exe /n /c:"Triangles' count</th>" "%MeasureReport%"`) do if not defined tris_line set /a tris_line=%%N+1
if not defined tris_line goto :measureFailed
for /f "usebackq tokens=1,* delims=:" %%N in (`%SystemRoot%\System32\findstr.exe /n /c:"<td>" "%MeasureReport%"`) do if "%%N" == "%tris_line%" set "tris_cell=%%O"
if not defined tris_cell goto :measureFailed
for /f "tokens=1 delims=<>/td " %%T in ("%tris_cell%") do set "model_tris=%%T"
if not defined model_tris goto :measureFailed
echo %model_tris%| %SystemRoot%\System32\findstr.exe /r "^[0-9][0-9]*$" >nul
if errorlevel 1 goto :measureFailed
if not "%model_tris:~9,1%" == "" set "tris_over_int32=1"
exit /b 0

:measureFailed
echo ERROR: could not read the selected model's triangle count from
echo   %MeasureReport%
echo   (report template %ReportTemplate%). No simplification pass is run on
echo   a count that was not measured.
exit /b 1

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
