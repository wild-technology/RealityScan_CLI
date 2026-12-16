#!/usr/bin/env python3
"""The preflight gate on the HAND-RUN path: SetVariables.bat, every script
that calls it, and the app pins startRealityScan.bat and the attach scripts
apply.

WHY (NA167, 2026-10-01): every deliverable of that dive went out in local
coordinates because an export preset carried the wrong coordinate type, and
RealityScan exited 0. modules/rs_preflight.py now reads what RealityScan
will read, and the Python launchers call it - but a workflow .bat run by
hand reaches RealityScan without them. SetVariables.bat is the one file
every script calls first, so the gate sits at its end, and this file pins
the properties that make it a gate rather than a suggestion:

  - a non-zero gate STOPS the calling script, before startRealityScan.bat,
    with the gate's own exit code - never a negative one, which
    `if errorlevel 1` reads as success;
  - no interpreter fails closed; RS_PREFLIGHT=off is the only bypass and
    needs no interpreter;
  - nothing a stale shell could carry (a leftover variable, a real
    ERRORLEVEL) skips or disarms it;
  - a reused or attached instance gets the app pins, from
    `rs_preflight --pins`, never from an XML parsed in cmd.

Two kinds of test, both without RealityScan:

  STRUCTURAL  the scripts read as text (the test_cmd_boundary_guards.py
              philosophy).
  REAL cmd    the scripts copied byte for byte into a tmp_path tree shaped
              like the checkout and run under cmd, with RS_EXECUTABLE
              pointing at a stub that records every invocation and the
              interpreter a stub .bat that records its arguments and exits
              with a chosen code. The real modules.rs_preflight is never
              called and the real machine is never read.

One transformation, and only where a test has to get PAST the first
RealityScan call (`runnable()` below): a .bat that starts another .bat
without `call` never comes back, and the stub executable is a .bat, so
`%RealityScan% ...` becomes `call %RealityScan% ...` and the `ping` grace
delays are dropped. SetVariables.bat and every blocked-gate run use the
files exactly as shipped.

Run:  py -3.13 -m pytest testing/test_bat_preflight_gate.py
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, REPO_ROOT)

from modules import rs_preflight as pf  # noqa: E402

SCRIPTS = os.path.join(REPO_ROOT, 'modules', 'realityscan_interface',
                       'RS_CLI', 'Scripts')
SCRIPTS_REL = os.path.join('modules', 'realityscan_interface', 'RS_CLI',
                           'Scripts')

# Called BY the workflows; they must not claim a workflow name.
SHARED = ('SetVariables.bat', 'startRealityScan.bat')
# Attach-only: never boot, never call startRealityScan.bat. NightGrow.bat
# was the second until it was archived on 2026-10-03 (an orphaned one-night
# campaign script with a broken mode dispatch; FINDINGS 2026-10-03
# [HARNESS]); test_rs_preflight holds it out of Scripts and out of the
# WORKFLOWS table.
ATTACH = ('ModelToFinal.bat',)

ALL_BATS = sorted(name for name in os.listdir(SCRIPTS)
                  if name.lower().endswith('.bat'))
CALLERS = [name for name in ALL_BATS if name not in SHARED]
PRODUCTION = [name for name in CALLERS if not name.startswith('Probe')]
PROBES = [name for name in CALLERS if name.startswith('Probe')]

windows_only = pytest.mark.skipif(os.name != 'nt',
                                  reason='runs the .bat files under cmd')

PINS = ['appAutoSaveMode=false', 'appQuitOnError=false',
        'appProcessActionTime=0', 'appProcessAction=ExecuteProgram',
        'appIncSubdirs=true']


def _bat(name: str) -> str:
    with open(os.path.join(SCRIPTS, name), encoding='ascii', newline='') as f:
        return f.read()


def _code(text: str) -> list:
    """The lines cmd executes: comments (`::`, `rem`) left out."""
    return [line for line in text.splitlines()
            if not line.lstrip().lower().startswith(('::', 'rem '))]


def _index(lines: list, needle: str, start: int = 0) -> int:
    for number in range(start, len(lines)):
        if needle in lines[number]:
            return number
    raise AssertionError(f'no line contains {needle!r}')


# ---------------------------------------------------------------------------
# The stub world
# ---------------------------------------------------------------------------

# The fake RealityScan. Records every invocation; answers -getStatus with
# status_rc.txt (0 = an instance is running); a boot line turns that to 0.
# refuse.txt / errors_on.txt hold a fragment of a command line: a call that
# contains it is refused (exit 1: "instance dead") or reported through the
# errors file named in errors_file.txt, the way the ErrorWriter hook would.
# What both fake RealityScans answer `-delegateTo <inst> -exportReport <out>
# <template>` with: the two lines GenerateModel.bat's :measure_tris reads out
# of a Selected Model report (the label, then the count on the next line).
# tris_seq.txt holds one count per line and each report consumes the first;
# without the file, or once it is used up, the count is 9000000 - under the
# recipe's 10 M target, so a test that is not about simplification runs no
# simplification pass.
REPORT_STUB = [
    'if /i not "%~3" == "-exportReport" goto :noReport',
    'set "TRIS=9000000"',
    'if not exist "%HERE%tris_seq.txt" goto :writeReport',
    'set /p TRIS=<"%HERE%tris_seq.txt"',
    'more +1 "%HERE%tris_seq.txt" >"%HERE%tris_seq.tmp"',
    'move /y "%HERE%tris_seq.tmp" "%HERE%tris_seq.txt" >nul',
    ':writeReport',
    ">\"%~4\" echo           ^<th^>Triangles' count^</th^>",
    '>>"%~4" echo           ^<td^>%TRIS%^</td^>',
    'exit /b 0',
    ':noReport',
]

STUB_EXE = [
    '@echo off',
    'setlocal',
    'set "HERE=%~dp0"',
    '>>"%HERE%exe_calls.log" echo %*',
    'if /i "%~2" == "-silent" goto :booted',
    'if /i "%~1" == "-silent" goto :booted',
    'if /i "%~1" == "-getStatus" goto :status',
    'if not exist "%HERE%refuse.txt" goto :noRefuse',
    'set /p FRAGMENT=<"%HERE%refuse.txt"',
    r'echo %* | "%SystemRoot%\System32\findstr.exe" /c:"%FRAGMENT%" >nul',
    'if not errorlevel 1 exit /b 1',
    ':noRefuse',
    *REPORT_STUB,
    'if not exist "%HERE%errors_on.txt" exit /b 0',
    'set /p FRAGMENT=<"%HERE%errors_on.txt"',
    'set /p ERRORS=<"%HERE%errors_file.txt"',
    r'echo %* | "%SystemRoot%\System32\findstr.exe" /c:"%FRAGMENT%" >nul',
    'if not errorlevel 1 >>"%ERRORS%" echo 2147942487',
    'exit /b 0',
    ':status',
    'if exist "%HERE%status_line.txt" type "%HERE%status_line.txt"',
    'set /p RC=<"%HERE%status_rc.txt"',
    'exit /b %RC%',
    ':booted',
    '>"%HERE%status_rc.txt" echo 0',
    'exit /b 0',
]

STUB_INTERPRETER = [
    '@echo off',
    'setlocal',
    'set "HERE=%~dp0"',
    '>>"%HERE%calls.log" echo ARGS %*',
    '>>"%HERE%calls.log" echo CWD %CD%',
    '>>"%HERE%calls.log" echo ENV workflow=[%RS_WORKFLOW%] '
    'mode=[%RS_PREFLIGHT_MODE%] done=[%RS_PREFLIGHT_DONE%] '
    'bypass=[%RS_PREFLIGHT%]',
    # `py -3 ...` and `python -X utf8 ...`: look past the launcher's own
    # switches for what it was asked to run.
    ':strip',
    'if "%~1" == "-3" goto :strip1',
    'if "%~1" == "-X" goto :strip2',
    'goto :stripped',
    ':strip2',
    'shift',
    ':strip1',
    'shift',
    'goto :strip',
    ':stripped',
    'if "%~1" == "-c" goto :proof',
    'if "%~3" == "--pins" goto :pins',
    'set /p RC=<"%HERE%gate_rc.txt"',
    'exit /b %RC%',
    ':proof',
    'set /p RC=<"%HERE%proof_rc.txt"',
    'exit /b %RC%',
    ':pins',
    'if exist "%HERE%pins_out.txt" type "%HERE%pins_out.txt"',
    'set /p RC=<"%HERE%pins_rc.txt"',
    'exit /b %RC%',
]

# What the Microsoft Store "python" does when no Python is installed: says
# so and exits 9009, whatever it was asked.
STORE_STUB = [
    '@echo off',
    '>>"%~dp0store_calls.log" echo ARGS %*',
    'echo Python was not found; run without arguments to install from the '
    'Microsoft Store 1>&2',
    'exit /b 9009',
]

HARNESS = [
    '@echo off',
    'setlocal',
    'set "RS_WORKFLOW=%~nx0"',
    'call "%~dp0SetVariables.bat"',
    'if errorlevel 1 exit /b %errorlevel%',
    'echo PROCEEDED python=[%RS_PYTHON_CMD%] root=[%RS_REPO_ROOT%] '
    'mode=[%RS_PREFLIGHT_MODE%]',
    'exit /b 0',
]


def _write(path, lines) -> str:
    """CRLF always: an LF .bat intermittently loses cmd's label search."""
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    with open(path, 'w', encoding='ascii', newline='\r\n') as f:
        f.write('\n'.join(lines) + '\n')
    return str(path)


def runnable(text: str) -> str:
    """A copy of a workflow script that can get past its first RealityScan
    call when RealityScan is a stub .bat (see the module docstring)."""
    text, calls = re.subn(r'(?m)^(\s*)%RealityScan% ',
                          r'\1call %RealityScan% ', text)
    # `start ""` detaches the instance; the stub has to return instead.
    text = re.sub(r'(?m)^start "" %RealityScan% ', 'call %RealityScan% ',
                  text)
    text, pings = re.subn(r'(?m)^(\s*)ping -n \d+ 127\.0\.0\.1 >nul\r?$',
                          r'\1rem grace delay', text)
    assert calls and pings, 'the transformation no longer matches the scripts'
    return text


class World:
    """A tmp_path checkout: the real scripts, a stub RealityScan, a stub
    interpreter, and an environment that names nothing of this machine."""

    def __init__(self, tmp_path, root_name='repo'):
        self.tmp = tmp_path
        self.root = tmp_path / root_name
        self.scripts = self.root / SCRIPTS_REL
        self.metadata = self.scripts.parent / 'Metadata'
        self.errors = self.scripts.parent / 'Errors'
        os.makedirs(self.scripts)
        os.makedirs(self.metadata)
        # Only its presence is tested by SetVariables.bat; the stub
        # interpreter never imports it.
        (self.root / 'modules' / 'rs_preflight.py').write_text(
            'raise SystemExit("the real module must never run in a test")\n',
            encoding='ascii')
        for name in ALL_BATS:
            with open(os.path.join(SCRIPTS, name), 'rb') as f:
                (self.scripts / name).write_bytes(f.read())
        self.bin = tmp_path / 'bin'
        self.exe_dir = tmp_path / 'rs'
        self.py_dir = tmp_path / 'py'
        os.makedirs(self.bin)
        self.exe = _write(self.exe_dir / 'FakeRealityScan.bat', STUB_EXE)
        # RealityScan's own Selected Model report template ships beside the
        # executable; GenerateModel.bat refuses to start without it.
        os.makedirs(self.exe_dir / 'Reports')
        (self.exe_dir / 'Reports' / 'SelectedModel.html').write_text(
            'template\n', encoding='ascii')
        self.interpreter = _write(self.py_dir / 'python_stub.bat',
                                  STUB_INTERPRETER)
        self.status(running=False)
        self.gate(0)
        self.proof(0)
        self.pins(PINS)
        _write(self.scripts / 'Harness.bat', HARNESS)
        system32 = os.path.join(os.environ['SystemRoot'], 'System32')
        self.env = {
            'SystemRoot': os.environ['SystemRoot'],
            'COMSPEC': os.path.join(system32, 'cmd.exe'),
            'PATHEXT': '.COM;.EXE;.BAT;.CMD',
            # No py, no python: C:\Windows (py.exe) and the user's PATH are
            # deliberately absent, so only what a test puts in `bin` exists.
            'PATH': f'{self.bin};{system32}',
            'TEMP': str(tmp_path), 'TMP': str(tmp_path),
            'RS_EXECUTABLE': self.exe,
            'RS_PYTHON': self.interpreter,
        }

    # -- what the stubs answer ------------------------------------------
    def status(self, running: bool, line: str = '') -> None:
        (self.exe_dir / 'status_rc.txt').write_text(
            '0' if running else '1', encoding='ascii')
        if line:
            (self.exe_dir / 'status_line.txt').write_text(
                line + '\n', encoding='ascii')

    def gate(self, code: int) -> None:
        (self.py_dir / 'gate_rc.txt').write_text(str(code), encoding='ascii')

    def proof(self, code: int) -> None:
        (self.py_dir / 'proof_rc.txt').write_text(str(code), encoding='ascii')

    def pins(self, lines, code: int = 0) -> None:
        (self.py_dir / 'pins_out.txt').write_text(
            ''.join(line + '\n' for line in lines), encoding='ascii')
        (self.py_dir / 'pins_rc.txt').write_text(str(code), encoding='ascii')

    def refuse(self, fragment: str) -> None:
        (self.exe_dir / 'refuse.txt').write_text(fragment, encoding='ascii')

    def report_error_on(self, fragment: str, instance: str = 'RS1') -> None:
        (self.exe_dir / 'errors_on.txt').write_text(fragment,
                                                    encoding='ascii')
        (self.exe_dir / 'errors_file.txt').write_text(
            str(self.errors / f'errors_{instance}.txt'), encoding='ascii')

    def on_path(self, name: str, lines) -> str:
        return _write(self.bin / name, lines)

    def make_runnable(self, name: str) -> None:
        path = self.scripts / name
        text = path.read_bytes().decode('ascii')
        path.write_bytes(runnable(text).encode('ascii'))

    # -- running ----------------------------------------------------------
    def run(self, script: str, *args, **env):
        """Run a script of the tmp tree under cmd. Returns (exit code,
        output). `env` values replace the defaults; None removes one."""
        merged = dict(self.env)
        for key, value in env.items():
            if value is None:
                merged.pop(key, None)
            else:
                merged[key] = str(value)
        # The one thing that must never happen: without RS_EXECUTABLE,
        # SetVariables.bat resolves the REAL RealityScan.exe of this
        # machine and the scripts would start talking to it.
        assert merged.get('RS_EXECUTABLE', '').startswith(str(self.tmp)), \
            'a real-cmd test must point RS_EXECUTABLE at the stub'
        out = self.tmp / 'out.txt'
        with open(out, 'w', encoding='ascii', errors='replace') as sink:
            done = subprocess.run(
                [str(self.scripts / script), *args], cwd=str(self.scripts),
                env=merged, stdin=subprocess.DEVNULL, stdout=sink,
                stderr=subprocess.STDOUT, timeout=300,
                creationflags=subprocess.CREATE_NO_WINDOW)
        return done.returncode, out.read_text(encoding='ascii',
                                              errors='replace')

    # -- what the stubs saw -----------------------------------------------
    def _log(self, path) -> list:
        if not path.is_file():
            return []
        return [line.strip() for line in
                path.read_text(encoding='ascii').splitlines() if line.strip()]

    def exe_calls(self) -> list:
        return self._log(self.exe_dir / 'exe_calls.log')

    def interpreter_log(self) -> list:
        return self._log(self.py_dir / 'calls.log')

    def interpreter_calls(self) -> list:
        return [line[5:] for line in self.interpreter_log()
                if line.startswith('ARGS ')]

    def gate_calls(self) -> list:
        return [call for call in self.interpreter_calls() if '--gate' in call]


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


# ---------------------------------------------------------------------------
# SetVariables.bat under real cmd, exactly as shipped
# ---------------------------------------------------------------------------

@windows_only
def test_a_passing_gate_lets_the_caller_proceed(world):
    code, out = world.run('Harness.bat')
    assert code == 0, out
    assert 'PROCEEDED' in out
    assert f'python=["{world.interpreter}"]' in out, (
        'RS_PYTHON_CMD is what later scripts reuse: a path, in its own '
        'quotes')
    assert f'root=[{world.root}]' in out
    assert len(world.gate_calls()) == 1


@windows_only
@pytest.mark.parametrize('gate_code', [2, 3, 4])
def test_a_refusing_gate_stops_the_caller_with_its_own_code(world, gate_code):
    """2 blocked, 3 RealityScan absent, 4 usage: all three reach the
    process that started the script, and the script goes no further."""
    world.gate(gate_code)
    code, out = world.run('Harness.bat')
    assert code == gate_code, out
    assert 'PROCEEDED' not in out
    assert f'the gate exited {gate_code}' in out
    # ... and says which command shows why, runnable as printed.
    assert f'cd /d "{world.root}"' in out
    assert (f'"{world.interpreter}" -m modules.rs_preflight --check '
            f'--workflow Harness.bat --mode boot --exe "{world.exe}"') in out
    assert 'set RS_PREFLIGHT=off' in out


@windows_only
@pytest.mark.parametrize('gate_code', [1, 9009, -5, -1073741819])
def test_any_other_gate_exit_stops_the_caller_and_is_never_negative(
        world, gate_code):
    """A traceback (1), a command that was not Python after all (9009), a
    crash (negative). `if errorlevel 1` is FALSE for a negative code, so
    one that reached the caller would wave the workflow through."""
    world.gate(gate_code)
    code, out = world.run('Harness.bat')
    assert 'PROCEEDED' not in out
    assert code == (gate_code if gate_code > 0 else 5), out
    assert f'the gate exited {gate_code}' in out


@windows_only
def test_the_gate_gets_the_exe_and_runs_from_the_repo_root(world):
    world.run('Harness.bat')
    log = world.interpreter_log()
    gate = log.index(f'ARGS -m modules.rs_preflight --gate --exe '
                     f'"{world.exe}"')
    assert log[gate + 1] == f'CWD {world.root}', (
        '`-m modules.rs_preflight` only resolves from the checkout root')
    # The proof ran first, and it is the only other call.
    assert world.interpreter_calls() == [
        '-c "import sys"',
        f'-m modules.rs_preflight --gate --exe "{world.exe}"']


@windows_only
def test_the_workflow_name_reaches_the_gate(world):
    world.run('Harness.bat')
    assert 'ENV workflow=[Harness.bat] mode=[boot] done=[] bypass=[]' \
        in world.interpreter_log()


@windows_only
def test_a_script_that_names_no_workflow_gates_base_scope(world):
    """An unset RS_WORKFLOW is the gate's base scope; the hint names it."""
    _write(world.scripts / 'Bare.bat', [
        '@echo off', 'setlocal', 'call "%~dp0SetVariables.bat"',
        'if errorlevel 1 exit /b %errorlevel%', 'exit /b 0'])
    world.gate(2)
    code, out = world.run('Bare.bat')
    assert code == 2
    assert 'ENV workflow=[] mode=[boot] done=[] bypass=[]' \
        in world.interpreter_log()
    assert '--check --workflow base --mode boot' in out


@windows_only
def test_the_launcher_handshake_is_passed_through_not_judged(world):
    """RS_PREFLIGHT_DONE is the one cross-process excuse and PYTHON
    validates it: the .bat still runs the gate and only hands the value
    on. A stale value in a shell therefore skips nothing here."""
    world.gate(2)
    code, _ = world.run('Harness.bat',
                        RS_PREFLIGHT_DONE='Harness.bat:4242:' + 'ab' * 16)
    assert code == 2
    assert any('done=[Harness.bat:4242:' + 'ab' * 16 + ']' in line
               for line in world.interpreter_log())
    assert len(world.gate_calls()) == 1


@windows_only
@pytest.mark.parametrize('leftover', [
    'RS_PYTHON_CMD', 'RS_PF_RC', 'RS_PF_EXIT', 'RS_REPO_ROOT', 'RealityScan'])
def test_no_leftover_variable_skips_the_gate(world, leftover):
    """There is no "already gated" variable. Whatever an earlier run left
    in the shell, the gate runs again and its verdict stands."""
    world.gate(2)
    code, out = world.run('Harness.bat', **{leftover: '0'})
    assert code == 2, out
    assert len(world.gate_calls()) == 1


@windows_only
def test_a_real_errorlevel_variable_cannot_disarm_the_gate(world):
    """`set errorlevel=0` left in a shell shadows cmd's own errorlevel for
    every %errorlevel% in every script: the gate's exit code would read as
    0, and so would the caller's `exit /b %errorlevel%`."""
    world.gate(4)
    code, out = world.run('Harness.bat', ERRORLEVEL='0')
    assert code == 4, out
    assert 'PROCEEDED' not in out
    assert 'a variable named ERRORLEVEL is set' in out
    # A name that merely starts the same is not the shadow.
    world.gate(0)
    code, out = world.run('Harness.bat', ERRORLEVEL_COUNT='0')
    assert code == 0 and 'a variable named ERRORLEVEL' not in out


# ---- the bypass -----------------------------------------------------------

@windows_only
@pytest.mark.parametrize('value', ['off', 'OFF', 'Off'])
def test_off_bypasses_without_an_interpreter_and_says_so(world, value):
    """The bypass has to work on the machine whose Python is the broken
    thing, and the suite launches its stub workflows with it set."""
    world.gate(2)
    code, out = world.run('Harness.bat', RS_PREFLIGHT=value, RS_PYTHON=None,
                          RS_PYTHON_CMD='left-by-an-earlier-run')
    assert code == 0, out
    assert 'PROCEEDED python=[]' in out, (
        'RS_PYTHON_CMD is EMPTY after a bypass: no interpreter was resolved, '
        'and one left in the shell is not this run\'s')
    assert 'PREFLIGHT BYPASSED for Harness.bat' in out
    assert 'NOTHING was verified' in out
    assert world.interpreter_log() == [], 'the interpreter was called'
    assert world.exe_calls() == [], 'a bypassed gate measures nothing'


@windows_only
@pytest.mark.parametrize('value', ['0', 'false', 'no', 'of', 'offf',
                                   'off now', 'o ff'])
def test_only_off_is_a_bypass(world, value):
    world.gate(2)
    code, out = world.run('Harness.bat', RS_PREFLIGHT=value)
    assert code == 2, out
    assert 'BYPASSED' not in out
    assert any(f'bypass=[{value}]' in line for line in world.interpreter_log())
    assert not pf.bypassed({'RS_PREFLIGHT': value}), (
        'the .bat and rs_preflight.bypassed() disagree')


BYPASS_ECHO = [
    '@echo off',
    'setlocal',
    'call "%~dp0SetVariables.bat"',
    'if errorlevel 1 exit /b %errorlevel%',
    'echo PROCEEDED bypass=[%RS_PREFLIGHT%] python=[%RS_PYTHON_CMD%]',
    'exit /b 0',
]


@windows_only
@pytest.mark.parametrize('value', ['off ', ' off', 'OFF  ', 'off\t', ' Off '])
def test_the_bypass_is_one_definition_blanks_and_all(world, value):
    """`set RS_PREFLIGHT=off && Script.bat` stores "off " - cmd keeps the
    space before &&. rs_preflight.bypassed() strips it and this file used
    to compare the raw value: with no interpreter the run stopped under a
    message naming the very bypass it had been given, and with one the
    gate printed BYPASSED while the scripts' :applyPins pushed all five
    pins into a reused instance. One answer, and the scripts after
    SetVariables.bat see it as plain "off"."""
    assert pf.bypassed({'RS_PREFLIGHT': value})
    _write(world.scripts / 'Echo.bat', BYPASS_ECHO)
    world.gate(2)
    code, out = world.run('Echo.bat', RS_PREFLIGHT=value, RS_PYTHON=None)
    assert code == 0, out
    assert 'PREFLIGHT BYPASSED' in out
    assert 'PROCEEDED bypass=[off] python=[]' in out
    assert world.interpreter_log() == [] and world.exe_calls() == []


@windows_only
def test_a_padded_bypass_pushes_no_pins_into_a_reused_instance(boot_world):
    """The reviewer's case end to end: RS_PREFLIGHT="off " and an
    interpreter on hand. Nothing was verified, so nothing is pushed."""
    world = boot_world
    world.status(running=True)
    code, out = world.run('startRealityScan.bat', RS_PREFLIGHT='off ')
    assert code == 0, out
    assert 'App pins: SKIPPED - RS_PREFLIGHT=off' in out
    assert world.interpreter_log() == [], 'the gate or --pins was asked'
    assert _pin_calls(world.exe_calls()) == []


@pytest.mark.parametrize('value', ['off', 'OFF', 'off ', ' off\t'])
def test_pins_lists_nothing_for_a_bypassed_gate(monkeypatch, capsys, value):
    """The scripts skip `--pins` when THEY see the bypass. Should they
    ever read the variable differently from Python again, the answer is
    still the one Report.pin_set_args() gives a bypassed gate: no pin."""
    monkeypatch.setenv('RS_PREFLIGHT', value)
    assert pf.main(['--pins', '--mode', 'reuse']) == pf.EXIT_OK
    said = capsys.readouterr()
    assert said.out == ''
    assert 'no app pin is listed for a bypassed gate' in said.err

    monkeypatch.delenv('RS_PREFLIGHT')
    assert pf.main(['--pins', '--mode', 'reuse']) == pf.EXIT_OK
    assert capsys.readouterr().out.split() == PINS


# ---- the interpreter ------------------------------------------------------

@windows_only
def test_no_interpreter_fails_closed_and_names_the_way_out(world):
    code, out = world.run('Harness.bat', RS_PYTHON=None)
    assert code == 5, out
    assert 'PROCEEDED' not in out
    assert 'no Python interpreter' in out
    assert 'Set RS_PYTHON' in out and 'set RS_PREFLIGHT=off' in out


@windows_only
def test_a_store_stub_python_is_not_trusted(world):
    """On a machine with no Python, `python` IS on PATH: the Microsoft
    Store stub, which prints an advert and runs nothing. It answers the
    proof with 9009 and is never handed the gate."""
    world.on_path('python.bat', STORE_STUB)
    code, out = world.run('Harness.bat', RS_PYTHON=None)
    assert code == 5, out
    assert 'no Python interpreter' in out
    assert world._log(world.bin / 'store_calls.log') == [
        'ARGS -c "import sys"'], 'only the proof may reach an unproven python'


@windows_only
def test_the_py_launcher_is_tried_before_python(world):
    world.on_path('py.bat', STUB_INTERPRETER)
    world.on_path('python.bat', STORE_STUB)
    (world.bin / 'gate_rc.txt').write_text('3', encoding='ascii')
    (world.bin / 'proof_rc.txt').write_text('0', encoding='ascii')
    code, out = world.run('Harness.bat', RS_PYTHON=None)
    assert code == 3, out
    assert world._log(world.bin / 'calls.log')[0] == 'ARGS -3 -c "import sys"'
    assert f'ARGS -3 -m modules.rs_preflight --gate --exe "{world.exe}"' \
        in world._log(world.bin / 'calls.log')
    assert not (world.bin / 'store_calls.log').exists()
    assert 'py -3 -m modules.rs_preflight --check' in out


@windows_only
def test_python_is_used_when_the_launcher_is_absent(world):
    """The NA165/NA168 box: Microsoft Store Python, no py launcher."""
    world.on_path('python.bat', STUB_INTERPRETER)
    (world.bin / 'gate_rc.txt').write_text('0', encoding='ascii')
    (world.bin / 'proof_rc.txt').write_text('0', encoding='ascii')
    code, out = world.run('Harness.bat', RS_PYTHON=None)
    assert code == 0, out
    assert 'PROCEEDED python=[python]' in out


@windows_only
@pytest.mark.parametrize('proof_code', [1, 9009, -1])
def test_a_set_but_broken_rs_python_is_said_and_the_next_one_tried(
        world, proof_code):
    world.proof(proof_code)
    code, out = world.run('Harness.bat')
    assert code == 5, out
    assert 'RS_PYTHON is set but did not run' in out
    assert world.interpreter in out
    assert world.gate_calls() == [], 'an unproven interpreter ran the gate'

    world.on_path('py.bat', STUB_INTERPRETER)
    (world.bin / 'gate_rc.txt').write_text('0', encoding='ascii')
    (world.bin / 'proof_rc.txt').write_text('0', encoding='ascii')
    code, out = world.run('Harness.bat')
    assert code == 0, out
    assert 'RS_PYTHON is set but did not run' in out
    assert 'PROCEEDED python=[py -3]' in out


@windows_only
def test_rs_python_may_be_a_command_or_a_quoted_path(world):
    world.on_path('mypython.bat', STUB_INTERPRETER)
    (world.bin / 'gate_rc.txt').write_text('0', encoding='ascii')
    (world.bin / 'proof_rc.txt').write_text('0', encoding='ascii')
    code, out = world.run('Harness.bat', RS_PYTHON='mypython -X utf8')
    assert code == 0, out
    assert 'PROCEEDED python=[mypython -X utf8]' in out
    assert world._log(world.bin / 'calls.log')[0] \
        == 'ARGS -X utf8 -c "import sys"'

    code, out = world.run('Harness.bat', RS_PYTHON=f'"{world.interpreter}"')
    assert code == 0, out
    assert f'PROCEEDED python=["{world.interpreter}"]' in out


@windows_only
def test_spaces_and_parentheses_in_the_paths(tmp_path):
    """Checkouts and Pythons live under `Program Files (x86)`-shaped
    paths. Every use here is quoted and none sits inside a block."""
    world = World(tmp_path, root_name='check out (1)')
    fancy = _write(tmp_path / 'Program Files (x86)' / 'Py thon'
                   / 'python.bat', STUB_INTERPRETER)
    for name in ('gate_rc.txt', 'proof_rc.txt'):
        (tmp_path / 'Program Files (x86)' / 'Py thon' / name).write_text(
            '0', encoding='ascii')
    # cmd /c strips the quotes of a quoted script path that contains
    # parentheses, so the fancy path is reached through a plain one.
    relay = _write(tmp_path / 'relay.bat', [
        '@echo off', f'call "{world.scripts / "Harness.bat"}"',
        'exit /b %errorlevel%'])
    out_file = tmp_path / 'relay_out.txt'
    with open(out_file, 'w', encoding='ascii') as sink:
        done = subprocess.run(
            [relay], cwd=str(tmp_path), env={**world.env, 'RS_PYTHON': fancy},
            stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT,
            timeout=300, creationflags=subprocess.CREATE_NO_WINDOW)
    out = out_file.read_text(encoding='ascii')
    assert done.returncode == 0, out
    assert f'PROCEEDED python=["{fancy}"] root=[{world.root}]' in out
    log = (tmp_path / 'Program Files (x86)' / 'Py thon'
           / 'calls.log').read_text(encoding='ascii')
    assert f'CWD {world.root}' in log


@windows_only
def test_a_checkout_without_the_module_fails_closed(world):
    """A copied Scripts folder, or a half checkout: the gate cannot run,
    and that must not look like a gate that passed."""
    (world.root / 'modules' / 'rs_preflight.py').unlink()
    code, out = world.run('Harness.bat')
    assert code == 5, out
    assert 'PROCEEDED' not in out
    assert 'rs_preflight.py was not found' in out
    assert str(world.root) in out
    assert world.gate_calls() == []


# ---- the mode -------------------------------------------------------------

@windows_only
def test_boot_or_reuse_is_measured_not_assumed(world):
    """startRealityScan.bat reuses an instance that already answers. The
    gate judges a running instance differently (an install xml repaired
    under it is not re-read; hybrid/refuse keep the pins off it), so the
    mode it is told has to be the true one - whatever a shell says."""
    world.run('Harness.bat')
    assert world.exe_calls() == ['-getStatus RS1']
    assert any('mode=[boot]' in line for line in world.interpreter_log())

    world.status(running=True)
    for claimed in (None, 'boot', 'reuse', 'BOOT'):
        (world.py_dir / 'calls.log').unlink()
        code, out = world.run('Harness.bat', RS_PREFLIGHT_MODE=claimed,
                              RS_INSTANCE='GPU0')
        assert code == 0 and 'mode=[reuse]' in out, (claimed, out)
        assert any('mode=[reuse]' in line
                   for line in world.interpreter_log()), claimed
    assert world.exe_calls()[-1] == '-getStatus GPU0'

    world.status(running=False)
    code, out = world.run('Harness.bat', RS_PREFLIGHT_MODE='reuse')
    assert 'mode=[boot]' in out


@windows_only
@pytest.mark.parametrize('declared', ['attach', 'restart'])
def test_a_declared_mode_is_left_to_the_gate(world, declared):
    """attach is the one thing only the calling script knows; anything
    else that is not boot/reuse is for the gate to refuse by name."""
    world.status(running=True)
    world.run('Harness.bat', RS_PREFLIGHT_MODE=declared)
    assert world.exe_calls() == [], 'an attach script measured RS_INSTANCE'
    assert any(f'mode=[{declared}]' in line
               for line in world.interpreter_log())


# ---------------------------------------------------------------------------
# startRealityScan.bat under real cmd: the gate and the app pins
# ---------------------------------------------------------------------------

def _pin_calls(calls: list, instance: str = 'RS1') -> list:
    return [call for call in calls
            if call.startswith(f'-delegateTo {instance} -set ')]


def _expected_pin_calls(instance: str = 'RS1') -> list:
    return [f'-delegateTo {instance} -set "{pin}"' for pin in PINS]


@pytest.fixture
def boot_world(world):
    world.make_runnable('startRealityScan.bat')
    return world


@windows_only
def test_a_reused_instance_gets_the_pins(boot_world):
    """The reuse branch issued -newScene -deleteAutosave and applied NO
    pins: a reused instance kept whatever a GUI session had left."""
    world = boot_world
    world.status(running=True)
    code, out = world.run('startRealityScan.bat')
    assert code == 0, out
    calls = world.exe_calls()
    scene = calls.index('-delegateTo RS1 -newScene -deleteAutosave')
    assert _pin_calls(calls) == _expected_pin_calls()
    # The reset is waited out first, so an error it reports is not blamed
    # on a pin; then one pin per -delegateTo, each with the double wait
    # of :run.
    assert calls[scene + 1:scene + 6] == [
        '-waitCompleted RS1', '-waitCompleted RS1',
        '-delegateTo RS1 -set "appAutoSaveMode=false"',
        '-waitCompleted RS1', '-waitCompleted RS1']
    assert len(calls[scene + 3:]) == 3 * len(PINS)
    assert not any('-setInstanceName' in call for call in calls), \
        'a running instance was booted again'
    # The list comes from rs_preflight, in the mode that was measured.
    log = world.interpreter_log()
    asked = log.index('ARGS -m modules.rs_preflight --pins --mode reuse')
    assert log[asked + 1] == f'CWD {world.root}'
    assert 'Applied 5 app pin(s) to RS1 [reuse]' in out
    assert not list(world.tmp.glob('rs_preflight_pins_*')), \
        'the pins list was left behind in TEMP'


@windows_only
def test_a_booted_instance_gets_the_floor_and_then_the_pins(boot_world):
    world = boot_world
    code, out = world.run('startRealityScan.bat')
    assert code == 0, out
    calls = world.exe_calls()
    (boot,) = [call for call in calls if '-setInstanceName RS1' in call]
    # The floor: on the boot line itself, so it holds with no gate at all.
    for pin in ('appAutoSaveMode=false', 'appQuitOnError=false',
                'appProcessActionTime=0', 'appProcessAction=ExecuteProgram'):
        assert f'-set "{pin}"' in boot, pin
    assert boot.startswith('-headless -silent ')
    assert _pin_calls(calls) == _expected_pin_calls()
    assert calls.index(_expected_pin_calls()[0]) > calls.index(boot)
    assert 'ARGS -m modules.rs_preflight --pins --mode boot' \
        in world.interpreter_log()
    assert 'Applied 5 app pin(s) to RS1 [boot]' in out
    assert not any('-newScene' in call or '-quit' in call for call in calls)


@windows_only
@pytest.mark.parametrize('lines,code,said', [
    ([], 0, 'listed NO pins'),
    ([], 2, '--pins exited'),
    (PINS, 2, '--pins exited'),
])
def test_a_boot_without_its_pins_is_an_error(boot_world, lines, code, said):
    """Five pins are always expected on a boot. A broken pins file prints
    nothing and exits 2; an empty answer with exit 0 is a lost answer. The
    instance this script just started is not left running unseen."""
    world = boot_world
    world.pins(lines, code)
    result, out = world.run('startRealityScan.bat')
    assert result == 1, out
    assert said in out
    calls = world.exe_calls()
    assert calls[-1] == '-delegateTo RS1 -quit'
    assert _pin_calls(calls) == [], 'pins from a failed listing were applied'
    assert not list(world.tmp.glob('rs_preflight_pins_*'))


@windows_only
def test_a_reused_instance_may_be_left_unpinned_by_policy(boot_world):
    """RS_PREFLIGHT_REPAIR=hybrid/refuse: --pins prints nothing for a
    running instance and exits 0. That is the policy, not a failure."""
    world = boot_world
    world.status(running=True)
    world.pins([])
    code, out = world.run('startRealityScan.bat')
    assert code == 0, out
    assert 'App pins: none for a reused instance' in out
    assert _pin_calls(world.exe_calls()) == []


@windows_only
def test_a_reused_instance_whose_pins_cannot_be_listed_is_left_running(
        boot_world):
    world = boot_world
    world.status(running=True)
    world.pins([], 2)
    code, out = world.run('startRealityScan.bat')
    assert code == 1, out
    assert 'left RUNNING' in out
    assert not any('-quit' in call for call in world.exe_calls())


@windows_only
@pytest.mark.parametrize('running', [False, True])
def test_a_bypassed_run_keeps_the_floor_and_skips_the_rest(boot_world,
                                                          running):
    world = boot_world
    world.status(running=running)
    code, out = world.run('startRealityScan.bat', RS_PREFLIGHT='off',
                          RS_PYTHON=None)
    assert code == 0, out
    assert 'PREFLIGHT BYPASSED' in out
    assert 'App pins: SKIPPED - RS_PREFLIGHT=off' in out
    assert world.interpreter_log() == []
    calls = world.exe_calls()
    assert _pin_calls(calls) == []
    if running:
        assert calls == ['-getStatus RS1',
                         '-delegateTo RS1 -newScene -deleteAutosave',
                         '-waitCompleted RS1', '-waitCompleted RS1']
    else:
        (boot,) = [call for call in calls if '-setInstanceName RS1' in call]
        assert '-set "appAutoSaveMode=false"' in boot


@windows_only
def test_a_refused_pin_stops_the_boot_by_name(boot_world):
    world = boot_world
    world.refuse('appProcessActionTime')
    code, out = world.run('startRealityScan.bat')
    assert code == 1, out
    assert 'Failed to delegate command: -set "appProcessActionTime=0"' in out
    calls = world.exe_calls()
    assert _pin_calls(calls) == _expected_pin_calls()[:3]
    assert calls[-1] == '-delegateTo RS1 -quit'


@windows_only
def test_a_pin_realityscan_reports_as_failed_stops_the_boot_by_name(
        boot_world):
    """The errors file is how RealityScan reports a failed operation; the
    delegating call returns 0 either way."""
    world = boot_world
    world.report_error_on('appQuitOnError')
    code, out = world.run('startRealityScan.bat')
    assert code == 1, out
    assert ('RealityScan reported a failure during: -set '
            '"appQuitOnError=false"') in out
    assert _pin_calls(world.exe_calls()) == _expected_pin_calls()[:2]


@windows_only
def test_an_error_already_in_the_sticky_file_is_not_blamed_on_a_pin(
        boot_world):
    world = boot_world
    world.status(running=True)
    os.makedirs(world.errors, exist_ok=True)
    (world.errors / 'errors_RS1.txt').write_text('2147942487\n',
                                                 encoding='ascii')
    code, out = world.run('startRealityScan.bat')
    assert code == 1, out
    assert 'already holds an error' in out
    assert _pin_calls(world.exe_calls()) == []
    assert (world.errors / 'errors_RS1.txt').read_text(encoding='ascii') \
        == '2147942487\n', 'a script cleared the errors marker'


@windows_only
def test_an_error_from_the_scene_reset_is_not_blamed_on_a_pin(boot_world):
    """Delegated commands queue. Without a wait, an error the reuse reset
    reports would land during the first pin and carry that pin's name."""
    world = boot_world
    world.status(running=True)
    world.report_error_on('-newScene')
    code, out = world.run('startRealityScan.bat')
    assert code == 1, out
    assert 'already holds an error' in out
    assert 'reported a failure during: -set' not in out
    assert _pin_calls(world.exe_calls()) == []


@windows_only
def test_no_place_for_the_pins_list_stops_the_boot(boot_world):
    """TEMP that cannot hold the list: the answer of --pins would be lost,
    and on an attached instance "no lines" reads as "no pins by policy"."""
    world = boot_world
    blocker = world.tmp / 'not_a_directory'
    blocker.write_text('a file where TEMP should be', encoding='ascii')
    code, out = world.run('startRealityScan.bat', TEMP=blocker, TMP=blocker)
    assert code == 1, out
    assert 'no directory for the app pins list could be created' in out
    assert _pin_calls(world.exe_calls()) == []
    assert not any('--pins' in call for call in world.interpreter_calls())


@windows_only
@pytest.mark.parametrize('running', [False, True])
def test_a_blocked_gate_never_reaches_the_instance(boot_world, running):
    """Run by hand in a shell that still holds the variables of an earlier
    run: "RealityScan is defined" used to mean "SetVariables.bat already
    ran", and once the gate lived there it would have meant "already
    gated"."""
    world = boot_world
    world.status(running=running)
    world.gate(2)
    code, out = world.run('startRealityScan.bat',
                          RealityScan=f'"{world.exe}"',
                          ErrorPath=str(world.errors), RS_PYTHON_CMD='python',
                          RS_REPO_ROOT=str(world.root))
    assert code == 2, out
    assert world.exe_calls() == ['-getStatus RS1'], (
        'only the mode measurement may reach RealityScan on a blocked gate')


GATED_CALLER = [
    '@echo off',
    'setlocal',
    'set "RS_WORKFLOW=%~nx0"',
    'call "%~dp0SetVariables.bat"',
    'if errorlevel 1 exit /b %errorlevel%',
    'call "%~dp0startRealityScan.bat" gated',
    'if errorlevel 1 exit /b 1',
    'echo WORKFLOW RUNS',
    'exit /b 0',
]


@windows_only
def test_a_gated_caller_is_not_gated_twice(boot_world):
    world = boot_world
    _write(world.scripts / 'Flow.bat', GATED_CALLER)
    code, out = world.run('Flow.bat')
    assert code == 0 and 'WORKFLOW RUNS' in out, out
    assert len(world.gate_calls()) == 1
    assert any('workflow=[Flow.bat]' in line
               for line in world.interpreter_log())

    # A caller that does not say so is gated again, here: redundant, never
    # skipped - and still under the caller's workflow name.
    (world.py_dir / 'calls.log').unlink()
    _write(world.scripts / 'OldFlow.bat',
           [line.replace(' gated', '') for line in GATED_CALLER])
    world.status(running=False)
    code, out = world.run('OldFlow.bat')
    assert code == 0, out
    assert len(world.gate_calls()) == 2
    assert not any('workflow=[startRealityScan.bat]' in line
                   or 'workflow=[SetVariables.bat]' in line
                   for line in world.interpreter_log())


@windows_only
def test_gated_without_the_variables_is_refused(boot_world):
    world = boot_world
    code, out = world.run('startRealityScan.bat', 'gated')
    assert code == 1, out
    assert 'was called "gated", but SetVariables.bat has' in out
    assert world.exe_calls() == [] and world.interpreter_log() == []


@windows_only
@pytest.mark.parametrize('running', [False, True])
def test_gated_without_a_gate_that_passed_is_refused(boot_world, running):
    """A shell that still holds the variables of an earlier BYPASSED run:
    RealityScan and ErrorPath are defined, RS_PYTHON_CMD is empty (a bypass
    resolves no interpreter) and the bypass is no longer set. "gated" is
    then a claim nothing backs. The script used to boot the instance and
    report the pins as skipped - an ungated run that said so nowhere."""
    world = boot_world
    world.status(running=running)
    stale = dict(RealityScan=f'"{world.exe}"', ErrorPath=str(world.errors),
                 RS_REPO_ROOT=str(world.root), RS_INSTANCE='RS1')
    code, out = world.run('startRealityScan.bat', 'gated', **stale)
    assert code == 1, out
    assert 'the preflight gate has' in out and 'RS_PYTHON_CMD' in out
    assert 'Nothing was started' in out
    assert world.exe_calls() == [] and world.interpreter_log() == []

    # With the bypass still set, "gated" is true as far as it goes:
    # nothing was verified, the banner said so, and the pins are skipped
    # out loud.
    code, out = world.run('startRealityScan.bat', 'gated',
                          RS_PREFLIGHT='off', **stale)
    assert code == 0, out
    assert 'App pins: SKIPPED - RS_PREFLIGHT=off' in out
    assert world.interpreter_log() == []


@pytest.mark.parametrize('name', ('startRealityScan.bat',) + ATTACH)
def test_no_interpreter_is_never_a_reason_to_skip_the_pins(name):
    """An empty RS_PYTHON_CMD without the bypass means the gate did not
    pass in this script. Skipping the pins with a message left the
    instance unpinned AND ungated, exit code 0."""
    code = _code(_bat(name))
    guard = _index(code, 'if not defined RS_PYTHON_CMD goto '
                         ':pinsNoInterpreter')
    assert code[guard - 1].strip() \
        == 'if /I "%RS_PREFLIGHT%" == "off" goto :pinsBypassed'
    label = code.index(':pinsNoInterpreter')
    assert code[label + 1].startswith('echo ERROR: ')
    exits = [line.strip() for line in code[label + 1:label + 8]
             if line.strip().startswith('exit /b')]
    assert exits[0] == 'exit /b 1'


SLOPPY_CALLER = [
    '@echo off',
    'setlocal',
    'set "RS_WORKFLOW=%~nx0"',
    'call "%~dp0SetVariables.bat"',
    'call "%~dp0startRealityScan.bat" gated',
    'exit /b %errorlevel%',
]


@windows_only
@pytest.mark.parametrize('gate_code', [2, 3, 4])
@pytest.mark.parametrize('running', [False, True])
def test_gated_after_a_gate_that_refused_is_refused(boot_world, gate_code,
                                                    running):
    """A caller that forgot the errorlevel line after SetVariables.bat. The
    evidence used to be the interpreter in RS_PYTHON_CMD - resolved before
    the gate runs, so it was there after a refusal too - and the instance
    was booted (or reused), pinned, and the script went on with exit 0.
    The evidence is the verdict: RS_PF_RC, the gate's own exit code."""
    world = boot_world
    world.status(running=running)
    world.gate(gate_code)
    _write(world.scripts / 'Sloppy.bat', SLOPPY_CALLER)
    code, out = world.run('Sloppy.bat')
    assert code == 1, out
    assert f'the gate exited {gate_code}' in out
    assert 'the preflight gate has' in out and 'not passed' in out
    assert f'it is "{gate_code}" and must be 0' in out
    assert world.exe_calls() == ['-getStatus RS1'], (
        'past the mode measurement, a refused gate reached RealityScan')
    assert not any('--pins' in call for call in world.interpreter_calls())


LEFT_BEHIND = [
    '@echo off',
    'setlocal',
    'set "RS_WORKFLOW=%~nx0"',
    'call "%~dp0SetVariables.bat"',
    'echo LEFT rc=[%RS_PF_RC%] python=[%RS_PYTHON_CMD%]',
    'exit /b 0',
]


@windows_only
@pytest.mark.parametrize('gate_code', [0, 2, 3, 4])
def test_only_a_gate_that_passed_leaves_its_evidence_behind(world,
                                                           gate_code):
    """What SetVariables.bat leaves for the scripts after it, stopped on or
    not: RS_PF_RC is the verdict, and the interpreter - evidence of a gate
    that PASSED to :applyPins - is taken back after a refusal."""
    _write(world.scripts / 'Left.bat', LEFT_BEHIND)
    world.gate(gate_code)
    _code_, out = world.run('Left.bat')
    if gate_code:
        assert f'LEFT rc=[{gate_code}] python=[]' in out, out
    else:
        assert f'LEFT rc=[0] python=["{world.interpreter}"]' in out, out

    (world.root / 'modules' / 'rs_preflight.py').unlink()
    _code_, out = world.run('Left.bat')
    assert 'LEFT rc=[] python=[]' in out, out


@windows_only
@pytest.mark.parametrize('verdict', ['2', '3', '4', ''])
def test_gated_needs_the_verdict_not_just_an_interpreter(boot_world,
                                                         verdict):
    """A shell that holds every variable of an earlier run whose gate
    refused - the interpreter included, as SetVariables.bat left it until
    2026-10-02. "gated" is then a claim the verdict contradicts."""
    world = boot_world
    stale = dict(RealityScan=f'"{world.exe}"', ErrorPath=str(world.errors),
                 RS_REPO_ROOT=str(world.root), RS_INSTANCE='RS1',
                 RS_PYTHON_CMD=f'"{world.interpreter}"',
                 RS_PREFLIGHT_MODE='boot')
    if verdict:
        stale['RS_PF_RC'] = verdict
    code, out = world.run('startRealityScan.bat', 'gated', **stale)
    assert code == 1, out
    assert f'it is "{verdict}" and must be 0' in out
    assert world.exe_calls() == [] and world.interpreter_log() == []


@windows_only
@pytest.mark.parametrize('running', [False, True])
def test_an_inherited_attach_mode_never_boots_or_reuses(boot_world, running):
    """RS_PREFLIGHT_MODE=attach left in a shell or a scheduler: the boot
    script is gated as an attach - no boot-or-reuse measurement, and a
    RealityScan that never completed its first start is only a warning
    there - and startRealityScan.bat used to boot (or reuse) on that
    verdict. It refuses, the mirror of a reuse on a boot verdict."""
    world = boot_world
    world.status(running=running)
    _write(world.scripts / 'Flow.bat', GATED_CALLER)
    code, out = world.run('Flow.bat', RS_PREFLIGHT_MODE='attach')
    assert code == 1, out
    assert 'WORKFLOW RUNS' not in out
    assert 'judged this run in mode "attach"' in out
    assert 'set RS_PREFLIGHT_MODE=' in out
    assert any('mode=[attach]' in line for line in world.interpreter_log())
    assert world.exe_calls() == [], 'an attach verdict reached the instance'
    assert not any('--pins' in call for call in world.interpreter_calls())


@windows_only
def test_a_running_instance_is_not_reused_on_a_boot_verdict(boot_world):
    """The gate judged the run as a boot (nothing answered when it was
    measured) and an instance answers now. Its scene is not reset and
    nothing is delegated to it."""
    world = boot_world
    world.status(running=True)
    _write(world.scripts / 'Raced.bat', [
        '@echo off', 'setlocal', 'call "%~dp0SetVariables.bat"',
        'if errorlevel 1 exit /b %errorlevel%',
        'set "RS_PREFLIGHT_MODE=boot"',
        'call "%~dp0startRealityScan.bat" gated',
        'exit /b %errorlevel%'])
    code, out = world.run('Raced.bat')
    assert code == 1, out
    assert 'not reused on a boot verdict' in out
    assert not any('-delegateTo' in call for call in world.exe_calls())


# ---------------------------------------------------------------------------
# Every script, exactly as shipped, against a gate that refuses
# ---------------------------------------------------------------------------

@windows_only
@pytest.mark.parametrize('script', CALLERS)
def test_no_script_gets_past_a_blocked_gate(world, script):
    """The whole point: a blocked gate stops the script BEFORE it boots,
    resets or delegates to anything, and the launcher sees the gate's own
    exit code. Run with no arguments at all - the gate comes before a
    script even looks at them."""
    world.gate(2)
    code, out = world.run(script)
    assert 'the gate exited 2' in out
    assert len(world.gate_calls()) == 1
    # A boot script's only contact with RealityScan is SetVariables.bat
    # asking whether an instance is running; an attach script has none.
    expected = [] if script in ATTACH else ['-getStatus RS1']
    assert world.exe_calls() == expected
    log = world.interpreter_log()
    if script in PRODUCTION:
        assert code == 2, out
        mode = 'attach' if script in ATTACH else 'boot'
        assert f'ENV workflow=[{script}] mode=[{mode}] done=[] bypass=[]' \
            in log
    elif script in pf.WORKFLOWS:
        # A probe with a row (ProbeExportFrames.bat, launched through
        # RealityScanCLI): held to the production contract.
        assert code == 2, out
        assert f'ENV workflow=[{script}] mode=[boot] done=[] bypass=[]' \
            in log
    else:
        # A probe with no rs_preflight.WORKFLOWS row gates base scope
        # under no name. It must stop; carrying the gate code out is the
        # house form, a flat 1 is tolerated. No shipped probe takes this
        # branch since the seven that did were archived (2026-10-04); a
        # new one is held to it, and the synthetic probe below keeps the
        # form tested under real cmd.
        assert code in (1, 2), out
        assert 'ENV workflow=[] mode=[boot] done=[] bypass=[]' in log


@windows_only
@pytest.mark.parametrize('script', PROBES)
def test_a_probe_never_gates_under_an_inherited_workflow_name(world, script):
    """A name left in a shell, or set by whatever launched the probe, must
    not scope its gate to another script's params files."""
    world.gate(2)
    world.run(script, RS_WORKFLOW='GenerateModel.bat')
    assert world.gate_calls()
    assert not any('workflow=[GenerateModel.bat]' in line
                   for line in world.interpreter_log())


# The form the rowless probes took (ProbeCalibGroups*, ProbeFlightlog5/6,
# ProbeExportSettings - archived 2026-10-04, FINDINGS 2026-10-04
# [HARNESS]): clear the name, then gate. Their gate lines are copied here
# as they shipped them (the echo stands in for the probe body), so the
# base-scope contract stays tested under real cmd with no such probe left
# in Scripts.
ROWLESS_PROBE = [
    '@echo off',
    'setlocal',
    'set "RS_WORKFLOW="',
    'call "%~dp0SetVariables.bat"',
    'if errorlevel 1 exit /b %errorlevel%',
    'call "%~dp0startRealityScan.bat" gated',
    'if errorlevel 1 exit /b 1',
    'echo PROBE RAN',
    'exit /b 0',
]


@windows_only
def test_a_rowless_probe_clears_an_inherited_name_and_gates_base_scope(
        world):
    """A name left in the shell (here GenerateModel.bat's) must not scope
    the probe's gate to another script's params files: the probe clears
    it, the gate runs in base scope, and a refusal stops the probe before
    anything but SetVariables.bat's own status call reaches RealityScan."""
    _write(world.scripts / 'ProbeRowless.bat', ROWLESS_PROBE)
    assert 'ProbeRowless.bat' not in pf.WORKFLOWS
    world.gate(2)
    code, out = world.run('ProbeRowless.bat', RS_WORKFLOW='GenerateModel.bat')
    assert code == 2, out
    assert 'PROBE RAN' not in out
    assert len(world.gate_calls()) == 1
    assert 'ENV workflow=[] mode=[boot] done=[] bypass=[]' \
        in world.interpreter_log()
    assert world.exe_calls() == ['-getStatus RS1']


# ---------------------------------------------------------------------------
# Structure: what every script must say
# ---------------------------------------------------------------------------

def test_the_script_lists_cover_the_folder():
    assert set(SHARED) | set(ATTACH) <= set(ALL_BATS)
    rows = {name for name in pf.WORKFLOWS if name.endswith('.bat')}
    assert set(PRODUCTION) <= rows <= set(CALLERS), (
        'a production script and its rs_preflight.WORKFLOWS row go together')


def test_a_script_that_names_itself_to_the_gate_has_a_row():
    """RS_WORKFLOW is the name the gate looks up in rs_preflight.WORKFLOWS.
    A script that sets it and has no row is gated as 'workflow-unknown' -
    base checks, a warning on every run - and the launcher's handshake is
    matched against that same name. ProbeExportFrames.bat names itself (it
    is launched through RealityScanCLI) and is the one probe left in
    Scripts; a probe with no row must clear the variable and gate base
    scope, as the seven archived 2026-10-04 did
    (test_a_rowless_probe_clears_an_inherited_name_and_gates_base_scope)."""
    named = [name for name in CALLERS
             if any(line.strip() == 'set "RS_WORKFLOW=%~nx0"'
                    for line in _code(_bat(name)))]
    assert set(PRODUCTION) | {'ProbeExportFrames.bat'} == set(named)
    for name in named:
        assert name in pf.WORKFLOWS, f'{name} names itself and has no row'
        # ... and the gate resolves the name the script will hand it to
        # that row, whatever the case of the file name on disk.
        assert pf.resolve_scope(name, None, pf.METADATA_DIR, {}).unknown \
            == (), name
    for name in set(CALLERS) - set(named):
        assert 'set "RS_WORKFLOW="' in [line.strip()
                                        for line in _code(_bat(name))], (
            f'{name} neither names itself nor clears an inherited name')
        assert name not in pf.WORKFLOWS


def test_setvariables_looks_for_realityscan_where_the_launcher_does():
    """SetVariables.bat cannot import the launcher's candidate list, so it
    carries a copy - and hands whatever it resolved to the gate (--exe).
    A copy that drifted would have a hand run find, check and start a
    different install than the Python launcher on the same machine
    (run_decimate.py's third copy had already lost both "Capturing
    Reality" directories when it was removed, 2026-10-02)."""
    from modules.realityscan_interface.realityscan_cli import (
        EXECUTABLE_CANDIDATES)
    code = _code(_bat('SetVariables.bat'))
    start = _index(code, 'for %%P in (')
    end = _index(code, ') do (', start)
    listed = [line.strip().strip('"') for line in code[start + 1:end]]
    assert listed == EXECUTABLE_CANDIDATES
    # RS_EXECUTABLE first, as in RealityScanCLI.find_executable.
    assert _index(code, 'if defined RS_EXECUTABLE (') < start


def test_the_scripts_that_apply_the_attach_pins_are_the_ones_the_table_says():
    """rs_preflight.WORKFLOWS[...].attach_pins tells the launcher NOT to
    delegate the pins to an attached instance, because the script does it
    itself. A row that says so for a script without :applyPins would leave
    an attached instance with no pins at all; a script that applies them
    without the flag gets them twice, and the launcher's unverified copy
    can mask the script's verified one (see applies_attach_pins)."""
    flagged = {name for name, row in pf.WORKFLOWS.items() if row.attach_pins}
    assert flagged == set(ATTACH)
    for name in CALLERS:
        code = _code(_bat(name))
        asks = any('--pins --mode attach' in line for line in code)
        declares = any(line.strip() == 'set "RS_PREFLIGHT_MODE=attach"'
                       for line in code)
        assert asks == declares == (name in flagged), name
        if name in flagged:
            assert pf.applies_attach_pins(name)
            # After the reachability check, before the first operation.
            applied = _index(code, 'call :applyPins || goto :pinsFailed')
            assert applied > _index(code, '-getStatus %RS_TARGET%')
            first_run = min(number for number, line in enumerate(code)
                            if line.strip().startswith('call :run ')
                            and number > applied)
            assert first_run > applied


# The hook shim the boot line arms lives beside the marker files, and is
# held to the same bytes.
HOOK_SHIMS = [os.path.join('..', 'Errors', name)
              for name in ('ErrorWriter.bat', 'ErrorWriterLaunch.vbs')]


@pytest.mark.parametrize('name', ALL_BATS + HOOK_SHIMS)
def test_every_bat_is_crlf_and_ascii(name):
    """cmd resolves labels by byte offset; a lone CR hides the rest of its
    line (startRealityScan.bat carried one inside a comment until
    2026-10-02, where a backslash-r had been written as an escape). The
    same accident with a backslash-t left a TAB in ModelToFinal.bat (and
    in NightGrow.bat, since archived), where
    testing\\test_bat_preflight_gate.py was meant,
    and passed this test: byte 9 is ASCII. No control byte but CR and LF
    belongs in these files."""
    with open(os.path.join(SCRIPTS, name), 'rb') as f:
        data = f.read()
    assert data.count(b'\r\n') == data.count(b'\n') == data.count(b'\r'), \
        f'{name} has a bare LF or a lone CR'
    assert all(byte < 128 for byte in data), f'{name} is not ASCII'
    control = sorted({(byte, data[:data.index(bytes([byte]))].count(b'\n')
                       + 1) for byte in set(data)
                      if byte < 32 and byte not in (10, 13)})
    assert control == [], (
        f'{name} holds control byte(s) (byte, first line): {control}')


@pytest.mark.parametrize('name', CALLERS)
def test_every_caller_stops_on_a_failed_setvariables(name):
    """The line after the call decides everything: it must leave the
    script, with an explicit code (a bare `exit /b` returns 0 to the
    process that started the script - measured 2026-10-02)."""
    code = _code(_bat(name))
    calls = [number for number, line in enumerate(code)
             if 'SetVariables.bat"' in line]
    assert len(calls) == 1, f'{name} calls SetVariables.bat {len(calls)}x'
    call = calls[0]
    assert code[call].strip() == 'call "%~dp0SetVariables.bat"'
    stop = code[call + 1].strip()
    assert re.fullmatch(r'if errorlevel 1 exit /b (%errorlevel%|\d+)', stop), \
        f'{name}: {stop!r} does not stop on a failed SetVariables.bat'
    if name in PRODUCTION:
        assert stop == 'if errorlevel 1 exit /b %errorlevel%', (
            f'{name} does not carry the gate exit code out')
    # ... and nothing reaches RealityScan before it.
    first_use = min(number for number, line in enumerate(code)
                    if '%RealityScan%' in line
                    or '"%~dp0startRealityScan.bat' in line)
    assert first_use > call + 1, f'{name} uses RealityScan before the gate'


@pytest.mark.parametrize('name', PRODUCTION)
def test_every_production_script_names_itself_to_the_gate(name):
    code = _code(_bat(name))
    named = _index(code, 'set "RS_WORKFLOW=%~nx0"')
    assert named < _index(code, 'SetVariables.bat"')
    assert sum('RS_WORKFLOW=' in line for line in code) == 1


@pytest.mark.parametrize('name', SHARED)
def test_a_called_script_never_claims_the_workflow_name(name):
    """startRealityScan.bat and SetVariables.bat run INSIDE a workflow;
    setting RS_WORKFLOW there would rescope the caller's gate."""
    assert not any(re.search(r'set\s+"?RS_WORKFLOW=', line, re.I)
                   for line in _code(_bat(name)))


@pytest.mark.parametrize('name', CALLERS)
def test_the_mode_is_declared_only_by_attach_scripts(name):
    code = _code(_bat(name))
    declared = [line.strip() for line in code if 'RS_PREFLIGHT_MODE=' in line]
    if name in ATTACH:
        assert declared == ['set "RS_PREFLIGHT_MODE=attach"']
        assert _index(code, 'RS_PREFLIGHT_MODE=attach') \
            < _index(code, 'SetVariables.bat"')
        assert not any('"%~dp0startRealityScan.bat' in line
                       for line in code), (
            f'{name} must never boot or reset an instance')
    else:
        assert declared == [], f'{name}: boot or reuse is measured, not set'


@pytest.mark.parametrize('name', [n for n in CALLERS if n not in ATTACH])
def test_every_boot_script_starts_the_instance_after_the_gate(name):
    code = _code(_bat(name))
    gate = _index(code, 'SetVariables.bat"')
    starts = [number for number, line in enumerate(code)
              if '"%~dp0startRealityScan.bat' in line]
    assert len(starts) == 1 and starts[0] > gate + 1
    line = code[starts[0]].strip()
    if name in PRODUCTION:
        # The gate ran a few lines up, in this process: say so, and the
        # instance script does not run it a second time.
        assert line == 'call "%~dp0startRealityScan.bat" gated', line
    else:
        assert line in ('call "%~dp0startRealityScan.bat" gated',
                        'call "%~dp0startRealityScan.bat"'), line
    assert code[starts[0] + 1].strip().startswith('if errorlevel 1 ')


@pytest.mark.parametrize('name', SHARED)
def test_shared_scripts_never_exit_from_inside_a_block(name):
    """`exit /b N` inside a parenthesised block returns 0 to the caller in
    some shapes; on the gate path that is a pass. Labels only."""
    depth = 0
    for line in _code(_bat(name)):
        if 'exit /b' in line:
            assert depth == 0 and '(' not in line, (
                f'{name}: exit /b inside a block: {line.strip()}')
        depth = max(depth + line.count('(') - line.count(')'), 0)


@pytest.mark.parametrize('name', SHARED)
def test_shared_scripts_survive_a_caller_with_delayed_expansion(name):
    """ModelToFinal.bat and MergeZoneComponents.bat enable delayed
    expansion and these two files run inside them: a `!` in an echo would
    be eaten together with everything up to the next one."""
    assert not any('!' in line for line in _code(_bat(name)))


def test_setvariables_gate_order():
    code = _code(_bat('SetVariables.bat'))
    # The ERRORLEVEL shadow goes before anything in the file can fail: the
    # caller's `exit /b %errorlevel%` reads it on every exit path.
    assert _index(code, 'set "ERRORLEVEL="') < min(
        number for number, line in enumerate(code)
        if 'exit /b' in line or 'goto :noExecutable' in line)
    bypass = _index(code, 'if /I "%RS_PREFLIGHT%" == "off" goto '
                          ':preflightBypassed')
    assert bypass < _index(code, 'call :preflightProve'), (
        'the bypass must not need an interpreter')
    assert bypass < _index(code, '-getStatus'), (
        'a bypassed gate measures nothing')
    gate = _index(code, '-m modules.rs_preflight --gate')
    assert code[gate].strip() == ('call %RS_PYTHON_CMD% -m modules.'
                                  'rs_preflight --gate --exe %RealityScan%')
    assert code[gate - 1].startswith('if errorlevel 1 goto :preflightNoModule')
    assert code[gate - 2].strip() == 'pushd "%RS_REPO_ROOT%"'
    # errorlevel into a variable BEFORE popd.
    assert code[gate + 1].strip() == 'set "RS_PF_RC=%errorlevel%"'
    assert code[gate + 2].strip() == 'popd'
    assert code[gate + 3].strip() == 'if "%RS_PF_RC%" == "0" exit /b 0'
    # Every interpreter call goes through `call`: one that is itself a
    # .bat shim would otherwise never return.
    for line in code:
        if '%RS_PYTHON_CMD%' in line and not line.lstrip().startswith(
                ('echo', 'set ', 'if ')):
            assert line.lstrip().startswith('call %RS_PYTHON_CMD% '), line


def test_pins_are_asked_for_never_parsed():
    """Which pins reach an instance that was already running is a policy
    (hybrid / refuse keep them off it). A for /f over the xml would apply
    them all whatever the policy said."""
    for name in ALL_BATS:
        for line in _code(_bat(name)):
            if 'AppSettingsPins' in line:
                assert line.lstrip().startswith('echo'), (name, line)
    start = _code(_bat('startRealityScan.bat'))
    asked = _index(start, '--pins')
    assert start[asked].strip() == (
        'call %RS_PYTHON_CMD% -m modules.rs_preflight --pins --mode '
        '%RS_PINS_MODE% >"%RS_PINS_FILE%"')
    assert start[asked + 1].strip() == 'set "RS_PINS_RC=%errorlevel%"'
    assert start[asked + 2].strip() == 'popd'
    for name in ATTACH:
        code = _code(_bat(name))
        asked = _index(code, '--pins')
        assert code[asked].strip() == (
            'call %RS_PYTHON_CMD% -m modules.rs_preflight --pins --mode '
            'attach >"%RS_PINS_FILE%"')
        assert 'call :run -set "%%P" || goto :pinsSetFailed' in '\n'.join(code)


def test_startrealityscan_pins_both_branches():
    code = _code(_bat('startRealityScan.bat'))
    reuse = _index(code, '-newScene -deleteAutosave')
    assert [line.strip() for line in code[reuse + 1:reuse + 7]] == [
        'ping -n 3 127.0.0.1 >nul', '%RealityScan% -waitCompleted %RS_INSTANCE%',
        'ping -n 2 127.0.0.1 >nul', '%RealityScan% -waitCompleted %RS_INSTANCE%',
        'call :applyPins reuse', 'if errorlevel 1 goto :pinsFailedReuse']
    ready = code.index(':ready')
    assert code[ready + 1].strip() == 'call :applyPins boot'
    assert code[ready + 2].strip() == 'if errorlevel 1 goto :pinsFailedBoot'


def test_the_boot_line_floor_agrees_with_the_pins_file():
    """The four pins on the boot line hold with no gate and no interpreter.
    They must be pins of AppSettingsPins.xml, at its values: two lists that
    disagree would have the boot set one value and :applyPins another."""
    pins = pf.read_pins(pf.METADATA_DIR)
    (boot,) = [line for line in _code(_bat('startRealityScan.bat'))
               if line.startswith('start "" %RealityScan% ')]
    floor = dict(re.findall(r'-set "(app\w+)=([^"\\]*)"', boot))
    assert floor == {key: pins[key] for key in (
        'appAutoSaveMode', 'appQuitOnError', 'appProcessActionTime',
        'appProcessAction')}
    assert [f'{key}={value}' for key, value in pins.items()] == PINS, (
        'the stub pins in this file are the real list')


# ---- params existence -------------------------------------------------------

@pytest.mark.parametrize('name', ['GenerateModel.bat',
                                  'ExportDeliverables.bat'])
def test_every_preset_a_script_names_is_checked_before_the_boot(name):
    code = _code(_bat(name))
    presets = re.findall(r'set "(\w+)=%MetadataDir%\\[\w.]+\.xml"',
                         '\n'.join(code))
    assert len(presets) >= 3
    guard = _index(code, 'if not exist %%F')
    for variable in presets:
        assert f'"%{variable}%"' in code[guard], (
            f'{name} never checks that %{variable}% exists')
    assert code[guard + 1].strip() == 'if defined missing_params goto ' \
                                      ':paramsMissing'
    assert guard < _index(code, 'startRealityScan.bat')
    assert ':paramsMissing' in code


def _preset_world(world, script):
    names = re.findall(r'%MetadataDir%\\([\w.]+\.xml)', _bat(script))
    for name in names:
        (world.metadata / name).write_text('<Configuration/>\n',
                                           encoding='ascii')
    return names


@windows_only
@pytest.mark.parametrize('script,args', [
    ('GenerateModel.bat', ['{scene}', 'comp']),
    ('ExportDeliverables.bat', ['{scene}', '{out}', '{names}']),
])
def test_a_missing_preset_is_named_before_anything_starts(world, script,
                                                           args):
    presets = _preset_world(world, script)
    scene = world.tmp / 'scene.rsproj'
    scene.write_text('scene', encoding='ascii')
    names = world.tmp / 'names.txt'
    names.write_text('comp\n', encoding='ascii')
    args = [arg.format(scene=scene, out=world.tmp / 'out', names=names)
            for arg in args]
    for missing in presets:
        path = world.metadata / missing
        path.unlink()
        code, out = world.run(script, *args)
        assert code == 1, out
        (named,) = [line for line in out.splitlines()
                    if 'params file not found:' in line]
        assert named.endswith(f'\\Metadata\\{missing}'), named
        assert 'Nothing was started.' in ' '.join(out.split())
        assert world.exe_calls() == ['-getStatus RS1'], (
            f'{script} reached RealityScan without {missing}')
        (world.exe_dir / 'exe_calls.log').unlink()
        path.write_text('<Configuration/>\n', encoding='ascii')


# ---- reconstruction settings ------------------------------------------------

@pytest.mark.parametrize('name', CALLERS)
def test_reconstructing_scripts_apply_the_reconstruction_settings(name):
    """-calculateHighModel takes no params file, so its settings arrive by
    -set or not at all. The script that reconstructs, the rs_preflight row
    that says so, and the loop that applies the file go together."""
    code = _code(_bat(name))
    calculates = [number for number, line in enumerate(code)
                  if re.search(r'-calculate(High|Normal|Preview)Model', line)]
    applies = [number for number, line in enumerate(code)
               if 'call :applyReconstruction' in line]
    row = pf.WORKFLOWS.get(name)
    assert bool(calculates) == bool(applies) \
        == bool(row and row.reconstructs), name
    if calculates:
        assert applies[0] < calculates[0]
        assert code[applies[0]].strip() \
            == 'call :applyReconstruction || goto :fail'
        text = '\n'.join(code)
        assert 'if not exist "%ReconstructionParams%" goto ' \
               ':noReconstructionParams' in text
        assert 'if %applied_reconstruction% EQU 0 goto ' \
               ':noReconstructionSettings' in text
        assert 'goto :reconstructionAppKey' in text
    # The file is named ONCE, in SetVariables.bat: rs_preflight scopes it
    # through the row's `reconstructs`, not as a preset of the script.
    assert pf.RECONSTRUCTION_NAME not in '\n'.join(
        line for line in code if not line.lstrip().startswith('echo'))


def _tail_from(name: str, label: str) -> str:
    text = _bat(name)
    return text[text.index(f'\r\n{label}\r\n'):]


def test_the_shared_subroutines_are_one_text():
    """cmd has no include, so each script carries its own copy - like :run.
    The real-cmd tests below exercise ONE copy of each (GenerateModel.bat,
    the attach script); identical text is what makes that a test of the
    others, and of a reconstructing or attach script added later.
    ComputeModel.bat carried the other reconstruction copy and
    AlignImagesFromFolder.bat a third; they were archived 2026-10-06 and
    2026-10-04."""
    reconstruction = {_tail_from(name, ':applyReconstruction')
                      for name in CALLERS
                      if pf.WORKFLOWS.get(name) and
                      pf.WORKFLOWS[name].reconstructs}
    assert len(reconstruction) == 1
    assert len({_tail_from(name, ':applyPins') for name in ATTACH}) == 1


def test_setvariables_names_the_reconstruction_file():
    assert (f'set ReconstructionParams=%Metadata%\\{pf.RECONSTRUCTION_NAME}'
            in _code(_bat('SetVariables.bat')))


@pytest.fixture
def model_world(world):
    """GenerateModel.bat, runnable, with its six presets present (as
    <Configuration/>: without them :paramsMissing ends the script before
    the boot). Its %2 is the component, %3 the large-triangle threshold
    (default 30). Until 2026-10-04 these tests ran ComputeModel.bat, the
    mesh-only script of the ON2026 per-feature chain (archived
    2026-10-06); its :applyReconstruction was the same text."""
    for name in ('startRealityScan.bat', 'GenerateModel.bat'):
        world.make_runnable(name)
    _preset_world(world, 'GenerateModel.bat')
    scene = world.tmp / 'scene.rsproj'
    scene.write_text('scene', encoding='ascii')
    world.scene = str(scene)
    return world


RECONSTRUCTION_XML = (
    '<Configuration id="{0D1E1B71-0000-4000-8000-000000000001}">\n'
    '  <!-- the owner export of the Reconstruction panel -->\n'
    '  <entry key="mvsMaxVertexCountInPart" value="5000000"/>\n'
    '  <entry key="mvsNormalDownscaleFactor" value="0x2"/>\n'
    '</Configuration>\n')


@windows_only
def test_without_the_file_reconstruction_is_a_no_op_that_says_so(
        model_world):
    """Today: the owner still owes the GUI export."""
    world = model_world
    code, out = world.run('GenerateModel.bat', world.scene, 'comp')
    assert code == 0, out
    assert 'No ReconstructionParams.xml in Metadata' in out
    calls = world.exe_calls()
    assert '-delegateTo RS1 -calculateHighModel' in calls
    assert not any('mvs' in call for call in calls)


@windows_only
def test_the_reconstruction_settings_are_applied_before_the_mesh(
        model_world):
    world = model_world
    (world.metadata / 'ReconstructionParams.xml').write_text(
        RECONSTRUCTION_XML, encoding='ascii')
    code, out = world.run('GenerateModel.bat', world.scene, 'comp')
    assert code == 0, out
    assert 'Applied 2 reconstruction setting(s)' in out
    calls = world.exe_calls()
    first = calls.index('-delegateTo RS1 -set "mvsMaxVertexCountInPart='
                        '5000000"')
    assert calls[first + 1] \
        == '-delegateTo RS1 -set "mvsNormalDownscaleFactor=0x2"'
    assert calls[first + 2] == '-delegateTo RS1 -calculateHighModel'
    assert calls.index('-delegateTo RS1 -selectComponent "comp"') < first
    # The Configuration header's quoted GUID is not a setting.
    assert not any('0D1E1B71' in call for call in calls)


@windows_only
@pytest.mark.parametrize('body,said', [
    ('  <entry key="appAutoSaveMode" value="true"/>\n',
     'names an app-global (app*) setting'),
    ('  <!-- nothing exported yet -->\n',
     'ZERO reconstruction settings were applied'),
])
def test_a_reconstruction_file_that_cannot_be_applied_stops_the_mesh(
        model_world, body, said):
    world = model_world
    (world.metadata / 'ReconstructionParams.xml').write_text(
        f'<Configuration>\n{body}</Configuration>\n', encoding='ascii')
    code, out = world.run('GenerateModel.bat', world.scene, 'comp')
    assert code == 1, out
    assert said in out
    calls = world.exe_calls()
    assert not any('-calculate' in call for call in calls)
    assert not any('appAutoSaveMode=true' in call for call in calls)
    assert calls[-1] == '-delegateTo RS1 -quit'


# ---------------------------------------------------------------------------
# The attach scripts under real cmd
# ---------------------------------------------------------------------------

STATUS = ('id:idle progress:100.0% runtime:5 endEstimation:0 rev:147 '
          'lastError:0')


@pytest.fixture
def attach_world(world):
    for name in ATTACH:
        world.make_runnable(name)
    world.status(running=True, line=STATUS)
    for name in ('Texturing_MaxTextureCount4_8k.xml',
                 'Unwrapping_Simplified_4x8k.xml'):
        (world.metadata / name).write_text('<Configuration/>\n',
                                           encoding='ascii')
    scene = world.tmp / 'scene.rsproj'
    scene.write_text('scene', encoding='ascii')
    world.scene = str(scene)
    return world


def _attach_args(world, script):
    # ModelToFinal.bat's contract; an attach script added to ATTACH needs
    # its own arguments here, and fails loudly until it has them.
    assert script == 'ModelToFinal.bat', script
    return ['RSGUI', '', 'Final', '4x8k', 'false', 'none']


def _first_operation(script):
    assert script == 'ModelToFinal.bat', script
    return '-delegateTo RSGUI -calculateTexture'


@windows_only
@pytest.mark.parametrize('script', ATTACH)
def test_an_attached_instance_gets_the_pins_before_any_operation(
        attach_world, script):
    world = attach_world
    code, out = world.run(script, *_attach_args(world, script))
    assert code == 0, out
    calls = world.exe_calls()
    assert calls[0] == '-getStatus RSGUI', (
        'the first contact is the reachability check on the TARGET - an '
        'attach script does not measure the instance this checkout boots')
    assert _pin_calls(calls, 'RSGUI') == _expected_pin_calls('RSGUI')
    operation = next(number for number, call in enumerate(calls)
                     if call.startswith(_first_operation(script)))
    assert calls.index(_expected_pin_calls('RSGUI')[-1]) < operation
    log = world.interpreter_log()
    assert f'ENV workflow=[{script}] mode=[attach] done=[] bypass=[]' in log
    assert 'ARGS -m modules.rs_preflight --pins --mode attach' in log
    assert 'Applied 5 app pin(s) to RSGUI [attach]' in out
    # Attach means attach: never a boot, a scene reset or a quit.
    for forbidden in ('-setInstanceName', '-newScene', '-deleteAutosave',
                      '-quit'):
        assert not any(forbidden in call for call in calls), forbidden
    assert not list(world.tmp.glob('rs_preflight_pins_*'))


@windows_only
@pytest.mark.parametrize('script', ATTACH)
def test_an_attach_script_stops_when_the_pins_cannot_be_listed(
        attach_world, script):
    world = attach_world
    world.pins([], 2)
    code, out = world.run(script, *_attach_args(world, script))
    assert code == 1, out
    assert 'the app pins were not applied to RSGUI' in out
    calls = world.exe_calls()
    assert not any(call.startswith('-delegateTo') for call in calls), (
        'something was delegated to an instance whose pins are unknown')


@windows_only
@pytest.mark.parametrize('script', ATTACH)
@pytest.mark.parametrize('env,said', [
    ({}, 'App pins: none for an attached instance'),
    ({'RS_PREFLIGHT': 'off', 'RS_PYTHON': None},
     'App pins: SKIPPED - RS_PREFLIGHT=off'),
])
def test_an_attach_script_runs_unpinned_by_policy_or_bypass(
        attach_world, script, env, said):
    """hybrid / refuse: --pins prints nothing for an attached instance and
    exits 0. off: nothing is asked at all. Both proceed, and both say so."""
    world = attach_world
    world.pins([])
    code, out = world.run(script, *_attach_args(world, script), **env)
    assert code == 0, out
    assert said in out
    calls = world.exe_calls()
    assert _pin_calls(calls, 'RSGUI') == []
    assert any(call.startswith(_first_operation(script)) for call in calls)


@windows_only
def test_a_pin_the_attached_instance_refuses_stops_modeltofinal(attach_world):
    """ModelToFinal gates on -getStatus lastError, not on an errors file:
    a GUI-started instance writes none."""
    world = attach_world
    world.refuse('appIncSubdirs')
    code, out = world.run('ModelToFinal.bat',
                          *_attach_args(world, 'ModelToFinal.bat'))
    assert code == 1, out
    assert 'Failed to delegate command: -set "appIncSubdirs=true"' in out
    assert 'the app pins were not applied to RSGUI' in out
    assert not any('-calculateTexture' in call for call in world.exe_calls())
