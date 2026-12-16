#!/usr/bin/env python3
"""GenerateModel.bat step [8/8]: the unwrap fallback, under real cmd.

WHY (owner decision 2026-10-03, "implement generate-model fix"; FINDINGS
2026-10-02 [PREFLIGHT] "GenerateModel.bat's unwrap fallback cannot succeed:
the errors file is sticky"; rs-reference 12 F-96). The owner's recipe
(2026-09-21, after NA167 077) retried a rejected AdaptiveTexelSize unwrap
with MaxTexturesCount as `call :run ... || ( call :run ... )`. :run fails
whenever errors_<inst>.txt is non-empty and ErrorWriter.bat only APPENDS to
it, so the fallback's own :run failed on the adaptive unwrap's line,
whatever the fallback did: every rejected mesh ended in :fail as if there
were no fallback. The fix (:unwrapFallback) moves an EXPECTED rejection to
expected_unwrap_<inst>.txt - the evidence, never deleted - before the
fallback runs, the way :try_filter and :try_delete_model already tolerate
an expected failure.

What this file holds, the real script under real cmd:

  - an adaptive unwrap that succeeds runs no fallback;
  - a rejection (0x83000003 / 0x83000002, as ErrorWriter.bat writes them)
    is moved to expected_unwrap_<inst>.txt, the fallback runs, and the
    recipe goes on through the reprojection, the deliverable proof and
    the save;
  - a fallback that fails as well ends in :fail, non-zero, nothing saved;
  - an adaptive failure that is NOT that rejection - another code, a
    rejection with a second line beside it, an unwrap that was never
    delegated - is not retried, and its errors file stays where it is;
  - an error from an EARLIER step still stops the script at that step,
    even one that carries a rejection code (0x83000002 is also what
    -calculateTexture failed with on NA167 058, 2026-09-12), and so does
    an errors file left over from before the run: the fix hides nothing.

The stub world is testing/test_bat_preflight_gate.py's World: the real
scripts copied byte for byte into a tmp_path checkout, the gate's
interpreter a stub, `%RealityScan%` lines made `call`able and the ping
grace delays dropped (its runnable()). RealityScan is a stub .bat that
records every call and, for a delegated call containing a chosen
fragment, runs the REAL ErrorWriter.bat with a chosen result code - what
RealityScan's completion hook does - so the errors file holds exactly what
a real rejection leaves in it. No RealityScan is ever started.

Run:  py -3.13 -m pytest testing/test_generate_model_fallback.py
"""
from __future__ import annotations

import os
import re
import shutil
import stat
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, REPO_ROOT)

from testing.test_bat_preflight_gate import (  # noqa: E402
    REPORT_STUB, SCRIPTS, World, _bat, _code, _write, windows_only)

ERRORS_DIR = os.path.join(os.path.dirname(SCRIPTS), 'Errors')

# The AdaptiveTexelSize rejection codes, as RealityScan reports them in hex
# (FINDINGS 2026-09-03 [NA165 H2060] c5; NA167 077 2026-09-21) and as
# ErrorWriter.bat writes them: $(processResult), in decimal.
REJECTIONS = {'0x83000003': '2197815299', '0x83000002': '2197815298'}
# Real failures that are not that rejection. 0x8200001F is the bake that
# failed after c5's rejected unwrap; 0x80070057 the missing-model code;
# 0x83000001 the neighbour of the rejection, which must not pass for it.
OTHER_CODES = ('2181038111', '2147942487', '2197815297')

# The fake RealityScan. Records every call; answers -getStatus with
# status_rc.txt and turns it to 0 on a boot line (as the gate file's stub).
# refuse.txt: a delegated call containing that fragment is refused (exit 1,
# "instance dead") and reports nothing. fail_rules.txt: one `code|fragment`
# per line; a delegated call containing the fragment runs ErrorWriter.bat
# with that result code before it returns - the completion hook, in order.
STUB_EXE = [
    '@echo off',
    'setlocal',
    'set "HERE=%~dp0"',
    '>>"%HERE%exe_calls.log" echo %*',
    'if /i "%~2" == "-silent" goto :booted',
    'if /i "%~1" == "-silent" goto :booted',
    'if /i "%~1" == "-getStatus" goto :status',
    'if /i not "%~1" == "-delegateTo" exit /b 0',
    'set "INSTANCE=%~2"',
    '>"%HERE%last_call.txt" echo %*',
    'if not exist "%HERE%refuse.txt" goto :noRefuse',
    'set /p FRAGMENT=<"%HERE%refuse.txt"',
    r'"%SystemRoot%\System32\findstr.exe" /l /c:"%FRAGMENT%" '
    r'"%HERE%last_call.txt" >nul',
    'if not errorlevel 1 exit /b 1',
    ':noRefuse',
    *REPORT_STUB,
    'if not exist "%HERE%fail_rules.txt" exit /b 0',
    'for /f "usebackq tokens=1,* delims=|" %%A in ("%HERE%fail_rules.txt") '
    'do call :rule %%A "%%B"',
    'exit /b 0',
    ':rule',
    r'"%SystemRoot%\System32\findstr.exe" /l /c:%2 "%HERE%last_call.txt" >nul',
    'if errorlevel 1 exit /b 0',
    'call "{errorwriter}" %1 4242 7 %INSTANCE%',
    'exit /b 0',
    ':status',
    'set /p RC=<"%HERE%status_rc.txt"',
    'exit /b %RC%',
    ':booted',
    '>"%HERE%status_rc.txt" echo 0',
    'exit /b 0',
]


def _preset(variable: str) -> str:
    """The file name a `set "<variable>=%MetadataDir%\\<name>"` line names,
    so the tests follow whatever preset the recipe uses."""
    (name,) = re.findall(
        r'(?m)^set "%s=%%MetadataDir%%\\([\w.]+\.xml)"\r?$' % variable,
        _bat('GenerateModel.bat'))
    return name


ADAPTIVE = _preset('UnwrapSimplified')
FALLBACK = _preset('UnwrapFallback')


def _hook_line(code: str) -> str:
    """What ErrorWriter.bat appends for a failed process (stub pid 4242, 7 s)."""
    return (f'An error occurred: process 4242 finished with result code '
            f'{code} in 7 seconds.')


class ModelWorld:
    """World, with GenerateModel.bat runnable, its presets present, a scene,
    the real ErrorWriter.bat in the Errors folder and the fake RealityScan
    above in place of the gate file's."""

    def __init__(self, tmp_path):
        self.world = World(tmp_path)
        for name in ('startRealityScan.bat', 'GenerateModel.bat'):
            self.world.make_runnable(name)
        for name in re.findall(r'%MetadataDir%\\([\w.]+\.xml)',
                               _bat('GenerateModel.bat')):
            (self.world.metadata / name).write_text('<Configuration/>\n',
                                                    encoding='ascii')
        os.makedirs(self.world.errors, exist_ok=True)
        hook = self.world.errors / 'ErrorWriter.bat'
        shutil.copyfile(os.path.join(ERRORS_DIR, 'ErrorWriter.bat'), hook)
        _write(self.world.exe, [line.replace('{errorwriter}', str(hook))
                                for line in STUB_EXE])
        self.scene = self.world.tmp / 'scene.rsproj'
        self.scene.write_text('scene', encoding='ascii')
        self.errors_file = self.world.errors / 'errors_RS1.txt'
        self.evidence = self.world.errors / 'expected_unwrap_RS1.txt'

    def fail(self, *rules) -> None:
        """(code, fragment): a delegated call containing the fragment
        completes with that result code."""
        _write(self.world.exe_dir / 'fail_rules.txt',
               [f'{code}|{fragment}' for code, fragment in rules])

    def refuse(self, fragment: str) -> None:
        self.world.refuse(fragment)

    def run(self):
        return self.world.run('GenerateModel.bat', str(self.scene), 'comp')

    def delegated(self) -> list:
        """Every operation handed to the instance, in order."""
        prefix = '-delegateTo RS1 '
        return [call[len(prefix):] for call in self.world.exe_calls()
                if call.startswith(prefix)]

    def unwraps(self) -> list:
        return [call for call in self.delegated()
                if call.startswith('-unwrap ')]

    @staticmethod
    def lines(path) -> list:
        if not path.is_file():
            return []
        return [line.strip() for line in
                path.read_text(encoding='ascii').splitlines() if line.strip()]


@pytest.fixture
def model(tmp_path):
    return ModelWorld(tmp_path)


def _after_the_unwrap(model, scene) -> None:
    """The rest of [8/8] and the end of the recipe ran, in order."""
    calls = model.delegated()
    unwrap = max(number for number, call in enumerate(calls)
                 if call.startswith('-unwrap '))
    reproject = calls[unwrap + 1]
    assert reproject.startswith('-reprojectTexture "comp_HighPoly_Textured" '
                                '"comp_Simplified" "'), reproject
    assert calls[unwrap + 2:unwrap + 4] == [
        '-selectModel "comp_Simplified"',
        '-renameSelectedModel "comp_Simplified_Textured"']
    proof = calls.index('-selectModel "comp_Simplified_Textured"')
    assert calls.index(f'-save "{scene}"') > proof
    assert calls[-1] == '-quit'


# ---------------------------------------------------------------------------
# Under real cmd
# ---------------------------------------------------------------------------

@windows_only
def test_an_adaptive_unwrap_that_succeeds_runs_no_fallback(model):
    code, out = model.run()
    assert code == 0, out
    (unwrap,) = model.unwraps()
    assert unwrap.endswith(f'\\{ADAPTIVE}"'), unwrap
    assert not any(FALLBACK in call for call in model.delegated())
    _after_the_unwrap(model, model.scene)
    assert 'falling back' not in out
    assert not model.evidence.exists()
    assert not model.errors_file.exists()


@windows_only
@pytest.mark.parametrize('hex_code', sorted(REJECTIONS))
def test_a_rejection_is_moved_aside_and_the_fallback_runs(model, hex_code):
    code_dec = REJECTIONS[hex_code]
    model.fail((code_dec, ADAPTIVE))
    code, out = model.run()
    assert code == 0, out
    adaptive, fallback = model.unwraps()
    assert adaptive.endswith(f'\\{ADAPTIVE}"'), adaptive
    assert fallback.endswith(f'\\{FALLBACK}"'), fallback
    _after_the_unwrap(model, model.scene)
    # The rejection is EVIDENCE: moved, byte for byte what the hook wrote,
    # and nothing failed after it.
    assert model.lines(model.evidence) == [_hook_line(code_dec)]
    assert not model.errors_file.exists()
    said = ' '.join(out.split())
    assert 'adaptive unwrap rejected this mesh - falling back to ' in said
    assert _hook_line(code_dec) in said, 'the console names the code'
    assert 'Fallback unwrap done: comp_Simplified is unwrapped with' in said


@windows_only
@pytest.mark.parametrize('fallback_code', ['2197815299', '2181038111'])
def test_a_fallback_that_fails_too_ends_in_fail(model, fallback_code):
    model.fail(('2197815299', ADAPTIVE), (fallback_code, FALLBACK))
    code, out = model.run()
    assert code != 0, out
    assert code == 1, out
    said = ' '.join(out.split())
    assert 'RealityScan reported a failure during: -unwrap' in said
    assert 'ERROR: model workflow failed' in said
    assert len(model.unwraps()) == 2
    calls = model.delegated()
    assert not any(call.startswith(('-reprojectTexture', '-save'))
                   for call in calls)
    assert calls[-1] == '-quit'
    # Both failures are on disk, each where it belongs.
    assert model.lines(model.evidence) == [_hook_line('2197815299')]
    assert model.lines(model.errors_file) == [_hook_line(fallback_code)]
    assert 'Fallback unwrap done' not in said


@windows_only
@pytest.mark.parametrize('other', OTHER_CODES)
def test_another_adaptive_failure_is_not_retried(model, other):
    model.fail((other, ADAPTIVE))
    code, out = model.run()
    assert code == 1, out
    (unwrap,) = model.unwraps()
    assert unwrap.endswith(f'\\{ADAPTIVE}"')
    assert 'No fallback - the failure stays in that file.' in ' '.join(
        out.split())
    assert 'falling back' not in out
    assert model.lines(model.errors_file) == [_hook_line(other)]
    assert not model.evidence.exists()
    calls = model.delegated()
    assert not any(call.startswith(('-reprojectTexture', '-save'))
                   for call in calls)
    assert calls[-1] == '-quit'


@windows_only
def test_a_rejection_beside_another_failure_is_not_retried(model):
    """EVERY line must be the rejection: a second failure in the same file
    is something the fallback was never meant to cover."""
    model.fail(('2197815299', ADAPTIVE), ('2181038111', ADAPTIVE))
    code, out = model.run()
    assert code == 1, out
    assert len(model.unwraps()) == 1
    assert model.lines(model.errors_file) == [_hook_line('2197815299'),
                                              _hook_line('2181038111')]
    assert not model.evidence.exists()


@windows_only
def test_a_rejection_that_cannot_be_moved_aside_is_not_retried(model):
    """A move that fails leaves the line in the sticky file, so the
    fallback's :run would fail on it and be blamed for it - the original
    defect. Fail closed instead, and say why. A read-only evidence file
    from an earlier component makes `move /y` fail."""
    model.fail(('2197815299', ADAPTIVE))
    model.evidence.write_text('earlier component\n', encoding='ascii')
    os.chmod(model.evidence, stat.S_IREAD)
    try:
        code, out = model.run()
    finally:
        os.chmod(model.evidence, stat.S_IREAD | stat.S_IWRITE)
    assert code == 1, out
    assert 'could not be moved aside to expected_unwrap_RS1.txt' in ' '.join(
        out.split())
    assert len(model.unwraps()) == 1
    assert model.lines(model.errors_file) == [_hook_line('2197815299')]
    assert model.lines(model.evidence) == ['earlier component']


@windows_only
def test_an_unwrap_that_was_never_delegated_is_not_a_rejection(model):
    """No errors file at all: the instance refused the hand-over. Falling
    back would hand the next command to the same dead instance and blame
    the fallback."""
    model.refuse(ADAPTIVE)
    code, out = model.run()
    assert code == 1, out
    said = ' '.join(out.split())
    assert 'Failed to delegate command: -unwrap' in said
    assert 'is missing or empty (the unwrap was not delegated)' in said
    assert not any(FALLBACK in call for call in model.delegated())
    assert not model.evidence.exists()
    assert not model.errors_file.exists()


@windows_only
@pytest.mark.parametrize('fragment,code_dec', [
    # NA167 058, 2026-09-12: -calculateTexture failed with 0x83000002.
    ('-calculateTexture', '2197815298'),
    # The last mesh operation before the unwrap.
    ('-closeHoles 10000', '2197815299'),
])
def test_an_earlier_error_still_stops_the_script_there(model, fragment,
                                                        code_dec):
    """The fallback tolerates a rejection OF THE ADAPTIVE UNWRAP and nothing
    else: the same code from an earlier step fails that step, as before."""
    model.fail((code_dec, fragment))
    code, out = model.run()
    assert code == 1, out
    assert f'RealityScan reported a failure during: {fragment}' in out
    assert model.unwraps() == [], 'the script went past the failed step'
    assert model.lines(model.errors_file) == [_hook_line(code_dec)]
    assert not model.evidence.exists()
    assert model.delegated()[-1] == '-quit'


@windows_only
def test_an_errors_file_left_from_before_the_run_still_stops_it(model):
    """A rejection already in the sticky file when the run starts is not
    this run's adaptive unwrap: nothing is unwrapped, nothing is moved."""
    model.errors_file.write_text(_hook_line('2197815299') + '\n',
                                 encoding='ascii')
    code, out = model.run()
    assert code == 1, out
    assert model.unwraps() == []
    assert model.lines(model.errors_file) == [_hook_line('2197815299')]
    assert not model.evidence.exists()


# ---------------------------------------------------------------------------
# Structure (read as text)
# ---------------------------------------------------------------------------

def _subroutine(code: list, label: str) -> list:
    start = code.index(label)
    end = next(number for number in range(start + 1, len(code))
               if code[number].strip() == 'exit /b 0')
    return code[start:end + 1]


def test_no_script_retries_a_failed_run_inside_a_block():
    """The dead shape (F-96): `call :run ... || (` and another :run in the
    block, with nothing moving the sticky errors file in between. Fixed in
    GenerateModel.bat; no other workflow script had it (2026-10-03)."""
    for name in sorted(os.listdir(SCRIPTS)):
        if not name.lower().endswith('.bat'):
            continue
        for line in _code(_bat(name)):
            assert not re.search(r'call :run\S*\s.*\|\|\s*\(', line), (
                f'{name}: {line.strip()}')


def test_step_8_hands_a_failed_adaptive_unwrap_to_the_fallback():
    code = [line.strip() for line in _code(_bat('GenerateModel.bat'))]
    assert code.count('call :run -unwrap "%UnwrapSimplified%" '
                      '|| call :unwrapFallback || goto :fail') == 1
    # The fallback unwrap is delegated in one place: after the move.
    fallback = [number for number, line in enumerate(code)
                if '"%UnwrapFallback%"' in line and ':run' in line]
    body = _subroutine(code, ':unwrapFallback')
    start = code.index(':unwrapFallback')
    assert [number - start for number in fallback] == [
        body.index('call :run -unwrap "%UnwrapFallback%" || exit /b 1')]
    move = body.index('move /y "%ErrorsFile%" '
                      '"%ErrorPath%\\expected_unwrap_%RS_INSTANCE%.txt" >nul')
    assert body[move + 1] == 'if exist "%ErrorsFile%" goto :unwrapNotMoved'
    assert move < body.index('call :run -unwrap "%UnwrapFallback%" '
                             '|| exit /b 1')


def test_the_fallback_matches_the_two_rejections_on_every_line():
    body = _subroutine([line.strip() for line in
                        _code(_bat('GenerateModel.bat'))], ':unwrapFallback')
    finds = [line for line in body if 'findstr.exe' in line]
    assert len(finds) == 2
    for line in finds:
        codes = re.findall(r'/c:"result code (\d+) "', line)
        assert sorted(codes) == sorted(REJECTIONS.values()), line
        assert line.endswith('"%ErrorsFile%" >nul') or \
            line.endswith('"%ErrorsFile%" >nul || goto :unwrapNotRejected')
    assert ' /v ' in finds[1] and ' /v ' not in finds[0]
    # The decimal codes ARE the hex codes RealityScan reports.
    for hex_code, decimal in REJECTIONS.items():
        assert int(hex_code, 16) == int(decimal)
    # Equal lengths: findstr can miss a match among literal strings of
    # different lengths.
    assert len({len(code) for code in REJECTIONS.values()}) == 1
    at = body.index(finds[1])
    assert body[at + 1:at + 3] == [
        'if errorlevel 2 goto :unwrapNotRejected',
        'if not errorlevel 1 goto :unwrapNotRejected']


def test_the_hook_writes_what_the_fallback_matches():
    """The whitelist matches ErrorWriter.bat's own wording."""
    with open(os.path.join(ERRORS_DIR, 'ErrorWriter.bat'),
              encoding='ascii') as f:
        hook = f.read()
    assert 'finished with result code %~1 in %~3 seconds.' in hook


def test_the_fallback_never_deletes_and_never_exits_inside_a_block():
    """Hard rule 4: the errors file is moved, never deleted, in a script.
    No ( ) block at all in the new labels: a path with a closing
    parenthesis ends a block early, and exit /b in some nested blocks
    returns 0 (rs-reference 12 F-63)."""
    code = [line.strip() for line in _code(_bat('GenerateModel.bat'))]
    start = code.index(':unwrapFallback')
    end = code.index(':simplify_pass')
    new = code[start:end]
    assert ':unwrapNotRejected' in new and ':unwrapNotMoved' in new
    for line in new:
        assert not line.lower().startswith(('del ', 'erase ')), line
        if line.startswith('echo '):
            continue
        # A for's set, `in ("...")`, is not a block.
        bare = re.sub(r' in \("[^"]*"\) do ', ' in SET do ', line)
        assert '(' not in bare and ')' not in bare, line
