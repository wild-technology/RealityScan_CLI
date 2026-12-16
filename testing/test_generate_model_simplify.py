#!/usr/bin/env python3
"""GenerateModel.bat step [7/8]: 70 percent passes down to 10 M triangles,
under real cmd.

WHY (owner decision 2026-12-09, "iterative 70% simplification down to 10m
tris"; it replaces the seven fixed 80 percent passes of 2026-09-21, which
left Gordon at 60.2 M triangles). The number of passes depends on where the
mesh starts, so the script MEASURES the selected model before every pass
(-exportReport of RealityScan's Selected Model report, the primitive of
run_decimate.py) and never assumes a count:

  - above the target, a 70 percent pass (SimplifySmooth);
  - when a 70 percent pass would land under the target, one absolute pass to
    the target instead (SimplifyTarget), so the model ends at the target;
  - at or under the target, no further pass;
  - a count that cannot be read stops the recipe: no pass is run on a guess;
  - a count too large for cmd's 32-bit arithmetic takes a 70 percent pass;
  - the intermediates deleted afterwards are the ones that were made.

The stub world is test_generate_model_fallback.py's ModelWorld; the fake
RealityScan answers -exportReport with the two lines :measure_tris reads,
one count per report from tris_seq.txt (test_bat_preflight_gate.REPORT_STUB).
No RealityScan is ever started. The measurement was proven against the real
application on the Gordon project the same day (287,314,657 and 60,231,182
triangles read back for the high-poly and the simplified model).

Run:  py -3.13 -m pytest testing/test_generate_model_simplify.py
"""
from __future__ import annotations

import os
import re
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, REPO_ROOT)

from testing.test_bat_preflight_gate import (  # noqa: E402
    SCRIPTS, _bat, _code, _write, windows_only)
from testing.test_generate_model_fallback import (  # noqa: E402
    ModelWorld, _preset)

METADATA = os.path.join(os.path.dirname(SCRIPTS), 'Metadata')
RELATIVE = _preset('SimplifySmooth')
TARGET = _preset('SimplifyTarget')
NOISE = _preset('SimplifyNoise')


@pytest.fixture
def model(tmp_path):
    return ModelWorld(tmp_path)


def _counts(model, *counts) -> None:
    """The triangle count each successive report answers with."""
    _write(model.world.exe_dir / 'tris_seq.txt', [str(c) for c in counts])


def _passes(model) -> list:
    """The preset of every step-7 simplification pass, in order (the noise
    simplify of step 6 is not one of them)."""
    return [call.rsplit('\\', 1)[-1].rstrip('"')
            for call in model.delegated()
            if call.startswith('-simplify ') and NOISE not in call]


# ---------------------------------------------------------------------------
# Under real cmd
# ---------------------------------------------------------------------------

@windows_only
def test_seventy_percent_passes_then_one_pass_to_the_target(model):
    """Gordon's 60.2 M model: five 70 percent passes bring it to 10.12 M, a
    sixth would land at 7.1 M, so the sixth pass is the absolute one."""
    _counts(model, 60231182, 42161827, 29513278, 20659294, 14461505,
            10123053, 10000000)
    code, out = model.run()
    assert code == 0, out
    assert _passes(model) == [RELATIVE] * 5 + [TARGET]
    calls = model.delegated()
    for number in range(1, 7):
        assert f'-renameSelectedModel "comp_SimplifyPass{number}Raw"' in calls
        assert f'-renameSelectedModel "comp_SimplifyPass{number}"' in calls
        # ... and every intermediate that was made is swept afterwards.
        assert f'-selectModel "comp_SimplifyPass{number}Raw"' in calls
        assert f'-selectModel "comp_SimplifyPass{number}"' in calls
    assert not any('SimplifyPass7' in call for call in calls)
    said = ' '.join(out.split())
    assert '60231182 triangles after 0 simplification pass(es)' in said
    assert '10000000 triangles after 6 simplification pass(es)' in said
    # The recipe went on: close, clean, name, unwrap, save.
    last_pass = calls.index('-renameSelectedModel "comp_SimplifyPass6"')
    assert calls[last_pass + 2:last_pass + 5] == [
        '-closeHoles 10000', '-cleanModel',
        '-renameSelectedModel "comp_Simplified"']
    assert calls[-1] == '-quit'


@windows_only
def test_a_model_already_at_the_target_takes_no_pass(model):
    _counts(model, 10000000)
    code, out = model.run()
    assert code == 0, out
    assert _passes(model) == []
    calls = model.delegated()
    assert not any('SimplifyPass' in call for call in calls)
    assert '-renameSelectedModel "comp_Simplified"' in calls


@windows_only
def test_one_triangle_over_the_target_goes_straight_to_it(model):
    _counts(model, 10000001, 10000000)
    code, out = model.run()
    assert code == 0, out
    assert _passes(model) == [TARGET]


@windows_only
def test_the_pass_that_would_land_exactly_on_the_target_is_relative(model):
    """14285720 / 10 * 7 = 10000004 in cmd's integer arithmetic: not under
    the target, so it is a 70 percent pass; the next one finishes."""
    _counts(model, 14285720, 10000004, 10000000)
    code, out = model.run()
    assert code == 0, out
    assert _passes(model) == [RELATIVE, TARGET]


@windows_only
def test_a_count_beyond_32_bits_takes_a_relative_pass(model):
    """3 000 000 000 does not fit cmd's signed 32-bit `if` / `set /a`: read
    as a number it would compare as garbage. Ten digits = far above any
    target = a 70 percent pass."""
    _counts(model, 3000000000, 2100000000, 9999999)
    code, out = model.run()
    assert code == 0, out
    assert _passes(model) == [RELATIVE, RELATIVE]


@windows_only
@pytest.mark.parametrize('unreadable', ['abc', '12x', '-5'])
def test_a_count_that_cannot_be_read_stops_the_recipe(model, unreadable):
    _counts(model, unreadable)
    code, out = model.run()
    assert code == 1, out
    said = ' '.join(out.split())
    assert "could not read the selected model's triangle count" in said
    assert _passes(model) == [], 'a pass was run on a count nobody measured'
    calls = model.delegated()
    assert not any(call.startswith(('-unwrap', '-save')) for call in calls)
    assert calls[-1] == '-quit'


@windows_only
def test_a_report_that_was_not_written_stops_the_recipe(model):
    """The instance refuses the report: nothing is measured, nothing is
    simplified, and an earlier report can never be read in its place."""
    stale = model.world.errors / 'measure_RS1.html'
    stale.write_text("          <th>Triangles' count</th>\n"
                     '          <td>5</td>\n', encoding='ascii')
    model.refuse('-exportReport')
    code, out = model.run()
    assert code == 1, out
    assert _passes(model) == []
    assert not stale.exists(), 'the stale report was left to be read'
    assert model.delegated()[-1] == '-quit'


# ---------------------------------------------------------------------------
# Structure (read as text)
# ---------------------------------------------------------------------------

def _entries(name: str) -> dict:
    with open(os.path.join(METADATA, name), encoding='ascii') as f:
        return dict(re.findall(r'<entry key="([^"]+)" value="([^"]*)"/>',
                               f.read()))


def test_the_script_target_is_the_absolute_preset_target():
    """Two places hold the target and they must agree: the loop compares
    against simplify_target, the last pass simplifies to the preset."""
    (target,) = re.findall(r'(?m)^set "simplify_target=(\d+)"\r?$',
                           _bat('GenerateModel.bat'))
    preset = _entries(TARGET)
    assert preset['mvsFltSimplificationType'] == '0'
    assert preset['mvsFltTargetTrisCountAbs'] == target == '10000000'
    assert 'mvsFltTargetTrisCountRel' not in preset


def test_the_pass_preset_is_seventy_percent_relative():
    preset = _entries(RELATIVE)
    assert preset['mvsFltSimplificationType'] == '1'
    assert preset['mvsFltTargetTrisCountRel'] == '70'
    assert 'mvsFltTargetTrisCountAbs' not in preset


def test_the_two_presets_differ_only_in_their_target():
    relative, absolute = _entries(RELATIVE), _entries(TARGET)
    for key in ('mvsFltSimplificationType', 'mvsFltTargetTrisCountRel',
                'mvsFltTargetTrisCountAbs'):
        relative.pop(key, None)
        absolute.pop(key, None)
    assert relative == absolute


def test_the_loop_predicts_a_pass_with_the_ratio_of_the_preset():
    """`set /a next_tris=model_tris/10*7` is the 70 of the relative preset,
    divided first so that a nine-digit count cannot overflow."""
    code = [line.strip() for line in _code(_bat('GenerateModel.bat'))]
    assert code.count('set /a next_tris=model_tris/10*7') == 1
    assert int(_entries(RELATIVE)['mvsFltTargetTrisCountRel']) == 70
    assert 999999999 // 10 * 7 < 2**31


def test_every_pass_is_measured_first_and_the_loop_is_bounded():
    code = [line.strip() for line in _code(_bat('GenerateModel.bat'))]
    loop = code.index(':simplifyLoop')
    assert code[loop + 1] == 'call :measure_tris || goto :fail'
    done = code.index(':simplifyDone')
    body = code[loop:done]
    assert body.count('call :simplify_pass %pass_no% || goto :fail') == 1
    assert 'if %pass_no% GTR %simplify_max_passes% goto :simplifyRunaway' \
        in body
    assert body[-1] == 'goto :simplifyLoop'
    # No fixed pass count is left anywhere in the script.
    assert not any(re.search(r'for /L .* do call :simplify_pass', line)
                   for line in code)


def test_the_sweep_deletes_as_many_passes_as_were_made():
    code = [line.strip() for line in _code(_bat('GenerateModel.bat'))]
    sweep = code.index('for /L %%P in (1,1,%pass_no%) do (')
    assert code[sweep + 1:sweep + 4] == [
        'call :try_delete_model "%model_tag%_SimplifyPass%%PRaw"',
        'call :try_delete_model "%model_tag%_SimplifyPass%%P"',
        ')']
    assert sweep > code.index(':simplifyDone')


def test_the_report_is_removed_before_it_is_exported():
    code = [line.strip() for line in _code(_bat('GenerateModel.bat'))]
    start = code.index(':measure_tris')
    remove = code.index('if exist "%MeasureReport%" del "%MeasureReport%"')
    export = code.index('call :run -exportReport "%MeasureReport%" '
                        '"%ReportTemplate%" || exit /b 1')
    assert start < remove < export
    # It is this script's scratch file, never one of the three marker files
    # RealityScanCLI owns (CONTRIBUTING.md hard rule 4).
    (name,) = re.findall(r'(?m)^set "MeasureReport=%ErrorPath%\\(\S+)"\r?$',
                         _bat('GenerateModel.bat'))
    assert name == 'measure_%RS_INSTANCE%.html'
    assert not name.startswith(('progress_', 'errors_', 'results_'))
