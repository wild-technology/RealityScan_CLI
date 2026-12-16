"""The launchers gate every execution, and a refused one launches NOTHING.

The preflight (modules/rs_preflight.py) exists because NA167's deliverables
went out in local coordinates: an export preset said so, RealityScan did
what the file said, exit code 0, and nothing had ever read the file. A
gate nobody calls changes none of that, so these tests are about the
CALLERS - RealityScanCLI.run_batch_script / run_attach_script and
run_decimate.Rs, the one delegation path that bypasses RealityScanCLI and
the one the NA167 campaign drivers were built on.

What is pinned, each with the way it would fail silently:

1. A blocked gate leaves no trace of a launch: no subprocess (so no
   -getStatus, no -quit of a leftover instance, no .bat), no lock file,
   no marker cleared. A gate placed after the lock or the marker clear
   would still "block" while having wiped the previous run's evidence.
2. PreflightError reaches the caller AS ITSELF, with .report. Turned into
   WorkflowResult(success=False) it would be logged and walked past:
   merge_zones' auto_model loop moves on to the next component on a failed
   result.
3. The child .bat runs with a handshake on ITS environment that
   rs_preflight.handshake_valid() accepts, os.environ never carries it,
   and the token is gone once the child has exited or the launch raised -
   a value left in a shell must not excuse a hand-run script.
4. Attach mode delegates exactly report.pin_commands(), one -delegateTo
   each, and logs every pin whose stored value differed; under
   RS_PREFLIGHT_REPAIR=hybrid it delegates none. A pin that cannot be
   delivered stops the launch.
5. RS_PREFLIGHT=off still launches (and says so in the report).
6. run_decimate.Rs gates on construction and main() in its own scope,
   both before the first delegated command; the pins precede that
   command; Rs.export proves what it wrote.
7. The seams, both sides at once: a workflow launched through the real
   launcher calls a byte copy of the real SetVariables.bat, whose
   interpreter runs the real gate command line - and the checks run ONCE
   (the child honours the handshake), while the same script run by hand
   is gated in full. The child is told which interpreter gated
   (RS_PYTHON), and a script that applies the attach pins itself is not
   sent them a second time.
8. An instance older than the install xml stays a reason to stop - for
   every later run that reuses or attaches to it, whoever wrote the file,
   until it is restarted. It used to stop the one gate call that made
   the repair, and the same command run again went through.

No RealityScan: the executable is a stub .bat that records its argument
line and answers -getStatus. No real registry, install or Metadata either:
the gate tests wrap rs_preflight.gate so that it runs for real against a
scratch install, a scratch Metadata and a synthetic registry blob.

Run:  py -3.13 -m pytest testing/test_preflight_hooks_launchers.py
"""

from __future__ import annotations

import ast
import json
import logging
import os
import shutil
import struct
import subprocess
import sys
import time

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, REPO_ROOT)

import run_decimate  # noqa: E402
from modules import flightlog_format as ff  # noqa: E402
from modules import rs_preflight as pf  # noqa: E402
from modules.realityscan_interface import realityscan_cli as cli_mod  # noqa: E402
from modules.realityscan_interface.realityscan_cli import (  # noqa: E402
    RealityScanCLI, WorkflowResult)

# The stubs are .bat files: cmd is the substrate these launchers exist for
# (CONTRIBUTING.md "Environment": Windows, no WSL).
pytestmark = pytest.mark.skipif(os.name != 'nt',
                                reason='the launchers drive cmd .bat files')

OWN = 'HOOKTESTOWN'          # the instance this "checkout" boots and owns
TARGET = 'HOOKTESTTGT'       # an instance somebody else started
WORKFLOW = 'StubWorkflow.bat'
STATUS = 'id:idle progress:100.0% runtime:5 endEstimation:0 rev:7 lastError:0'

# AppSettingsPins.xml as shipped (2026-10-02), in file order.
PINS = (('appAutoSaveMode', 'false'), ('appQuitOnError', 'false'),
        ('appProcessActionTime', '0'), ('appProcessAction', 'ExecuteProgram'),
        ('appIncSubdirs', 'true'))
PIN_PAIRS = [f'{key}={value}' for key, value in PINS]
# What the synthetic registry below disagrees on: autosave is stored ON,
# and AppIncSubdirs is not stored at all.
DIFFERING = ('appAutoSaveMode=false', 'appIncSubdirs=true')


# ---------------------------------------------------------------------------
# Stubs
# ---------------------------------------------------------------------------

class FakeStore:
    """SettingsStore-shaped double (get/set only), as in test_attach_mode."""

    def __init__(self, data=None):
        self.data = data or {}

    def get(self, section, key, fallback=None):
        return self.data.get(section, {}).get(key, fallback)

    def set(self, section, key, value):
        self.data.setdefault(section, {})[key] = value


def _write_bat(path, lines):
    """CRLF: an LF .bat intermittently breaks cmd's label search."""
    with open(path, 'w', encoding='ascii', newline='\r\n') as f:
        f.write('\n'.join(lines) + '\n')
    return str(path)


def _stub_exe(folder, status_rc=0, delegate_rc=0):
    """Fake RealityScan.exe: records every argument line to calls.log,
    answers -getStatus with `status_rc`, -delegateTo with `delegate_rc`."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'status_line.txt').write_text(STATUS + '\n', encoding='ascii')
    exe = _write_bat(folder / 'FakeRealityScan.bat', [
        '@echo off',
        'set "HERE=%~dp0"',
        '>>"%HERE%calls.log" echo %*',
        f'if /i "%~1" == "-delegateTo" exit /b {delegate_rc}',
        'if /i not "%~1" == "-getStatus" exit /b 0',
        'type "%HERE%status_line.txt"',
        f'exit /b {status_rc}',
    ])
    return exe, folder / 'calls.log'


def _stub_workflow(folder, exit_code=0):
    """Fake workflow .bat: records its arguments and the three variables
    the launcher sets for the child's own gate."""
    folder.mkdir(parents=True, exist_ok=True)
    record = folder / 'workflow_calls.log'
    seen = folder / 'workflow_env.txt'
    script = _write_bat(folder / WORKFLOW, [
        '@echo off',
        f'>>"{record}" echo %*',
        f'>"{seen}" echo DONE=%RS_PREFLIGHT_DONE%;WORKFLOW=%RS_WORKFLOW%;'
        'MODE=%RS_PREFLIGHT_MODE%;BYPASS=%RS_PREFLIGHT%;',
        f'exit /b {exit_code}',
    ])
    return script, record, seen


def _lines(path):
    if not path.is_file():
        return []
    return [line.strip() for line in
            path.read_text(encoding='ascii').splitlines() if line.strip()]


def _child_env(seen):
    """{'DONE': ..., 'WORKFLOW': ..., 'MODE': ..., 'BYPASS': ...} as the
    stub workflow saw them (an unset variable expands to nothing)."""
    (line,) = _lines(seen)
    return dict(item.split('=', 1) for item in line.split(';') if item)


def _cli(exe, instance=OWN):
    store = FakeStore({'realityscan': {'executable': exe}})
    return RealityScanCLI(logging.getLogger('test_preflight_hooks'),
                          settings=store, instance_name=instance)


def _markers(errors_dir, instance):
    """Pre-existing marker files of `instance`, as a previous run leaves
    them; returns {path: content}."""
    errors_dir.mkdir(parents=True, exist_ok=True)
    payloads = {
        errors_dir / f'errors_{instance}.txt': 'previous run: 0x8000FFFF',
        errors_dir / f'progress_{instance}.txt': 'id:texture 41%',
        errors_dir / f'results_{instance}.log': 'earlier op OK',
    }
    for path, text in payloads.items():
        path.write_text(text, encoding='utf-8')
    return payloads


# ---------------------------------------------------------------------------
# A scratch RealityScan for the real gate
# ---------------------------------------------------------------------------

def _blob(records):
    """RealityScan's appConfig serialisation, from (name, type, value) -
    the layout rs_preflight decodes (uint32 count; per record a uint16
    name length, UTF-16LE name, uint32 type, value)."""
    out = struct.pack('<I', len(records))
    for name, kind, value in records:
        out += struct.pack('<H', len(name)) + name.encode('utf-16-le')
        out += struct.pack('<I', kind)
        if kind == 1:
            out += struct.pack('<i', value)
        elif kind == 2:
            out += struct.pack('<I', value)
        else:
            out += bytes([1 if value else 0])
    return out


def _registry():
    store = {
        'appConfig': _blob([('autoSave', 3, True),
                            ('appQuitOnError', 3, False),
                            ('appProcessActionTime', 1, 0),
                            ('appProcessAction', 2, 2)]),
        'appSharedConfig': _blob([('_appMinorVersion', 1, 2),
                                  ('_appBuildVersion', 1, 119430),
                                  ('_appVersion', 1, 2),
                                  ('_appSubVersion', 1, 0)]),
        'isCleanInstall': 0,
        'lastRunVersion': struct.pack('<6i', 2, 2, 0, 119430, 667, 4),
    }
    return lambda name: store.get(name)


def _params(*entries):
    lines = ''.join(f'  <entry key="{k}" value="{v}"/>\r\n'
                    for k, v in entries)
    return f'<Configuration>\r\n{lines}</Configuration>\r\n'


class Scratch:
    """A scratch install directory (it holds the stub exe), a scratch
    Metadata whose one preset both scratch workflows read, and the gate
    calls the launchers made."""

    def __init__(self, root):
        self.install = root / 'install'
        self.metadata = root / 'Metadata'
        reference = self.metadata / '_gui_reference'
        reference.mkdir(parents=True)
        self.install.mkdir()
        self.preset = self.metadata / 'Preset.xml'
        keys = (('unwrapStyle', 'Adaptive'), ('unwrapGutter', '2'))
        self._put(self.preset, _params(*keys))
        self._put(reference / 'unwrap_Adaptive.xml', _params(*keys))
        self._put(reference / 'manifest.xml',
                  '<PreflightManifest>\r\n'
                  '  <preset file="Preset.xml" panel="unwrap" '
                  'style="Adaptive" rules="legacy"/>\r\n'
                  '</PreflightManifest>\r\n')
        self._put(self.metadata / 'AppSettingsPins.xml', _params(*PINS))
        self.calls = []
        self.reports = []

    @staticmethod
    def _put(path, text):
        path.write_bytes(text.encode('utf-8'))

    def break_preset(self):
        """What blocks under every repair policy: a params file the
        workflow reads is gone."""
        self.preset.unlink()


@pytest.fixture
def hygiene(tmp_path, monkeypatch):
    """Keep the launcher's side effects in tmp_path: marker and lock files
    (normally RS_CLI/Errors in the checkout) and the handshake tokens
    (normally %TEMP%). The monitor's poll interval is shortened so a stub
    workflow that exits at once does not cost two seconds a test."""
    errors = tmp_path / 'Errors'
    tokens = tmp_path / 'handshake'
    # run_decimate.main() puts its export frame on os.environ (2026-10-02);
    # set-then-delete registers both names, so a run leaves neither behind.
    for name in ('RS_PROJECT_CRS', 'RS_ALLOW_UNPINNED_CRS'):
        monkeypatch.setenv(name, 'x')
        monkeypatch.delenv(name)
    monkeypatch.setattr(cli_mod, 'ERRORS_DIR', str(errors))
    monkeypatch.setattr(cli_mod, 'PROGRESS_POLL_SECONDS', 0.05)
    monkeypatch.setattr(pf, '_handshake_dir', lambda: str(tokens))
    pf.clear_cache()
    yield {'errors': errors, 'tokens': tokens}
    pf.clear_cache()


@pytest.fixture
def scratch(tmp_path, monkeypatch, preflight_on, hygiene):
    """The REAL gate, run against scratch data.

    The launchers pass no install_dir, metadata_dir or registry_reader -
    in production those are the machine's own - so the wrapper supplies
    them and records what the launcher did pass.
    """
    world = Scratch(tmp_path / 'world')
    real_gate = pf.gate

    def gate(workflow=None, params=None, **kwargs):
        world.calls.append(dict(kwargs, workflow=workflow,
                                params=list(params or ())))
        report = real_gate(workflow, params, **dict(
            kwargs, install_dir=str(world.install),
            metadata_dir=str(world.metadata), registry_reader=_registry()))
        world.reports.append(report)
        return report

    monkeypatch.setattr(pf, 'gate', gate)
    monkeypatch.setattr(pf, 'WORKFLOWS', {
        WORKFLOW: pf.Workflow(params=('Preset.xml',)),
        'run_decimate.py': pf.Workflow(params=('Preset.xml',)),
    })
    return world


def _no_subprocess(monkeypatch):
    """Any subprocess is a test failure: the gate must refuse first."""
    def boom(*args, **kwargs):  # pragma: no cover - runs only on a defect
        raise AssertionError(f'a subprocess was spawned although the '
                             f'preflight gate blocked: {args}')
    monkeypatch.setattr(subprocess, 'Popen', boom)
    monkeypatch.setattr(subprocess, 'run', boom)


def _spy_popen(monkeypatch, on_launch):
    """Call `on_launch(env)` at the moment the workflow is started, then
    start it for real. subprocess.run goes through Popen too, so the
    launch is told from a -getStatus probe by the environment only it is
    given."""
    real_popen = subprocess.Popen

    def popen(command, *args, **kwargs):
        if 'env' in kwargs:
            on_launch(kwargs['env'])
        return real_popen(command, *args, **kwargs)
    monkeypatch.setattr(cli_mod.subprocess, 'Popen', popen)


def _tokens(hygiene):
    folder = hygiene['tokens']
    return sorted(os.listdir(folder)) if folder.is_dir() else []


# ---------------------------------------------------------------------------
# 1 + 2: a blocked gate launches nothing and reaches the caller as itself
# ---------------------------------------------------------------------------

def test_blocked_boot_launches_nothing(tmp_path, monkeypatch, scratch,
                                       hygiene):
    exe, calls = _stub_exe(scratch.install, status_rc=1)
    script, record, _seen = _stub_workflow(tmp_path / 'wf')
    markers = _markers(hygiene['errors'], OWN)
    logs = tmp_path / 'logs'
    scratch.break_preset()
    _no_subprocess(monkeypatch)

    with pytest.raises(pf.PreflightError) as caught:
        _cli(exe).run_batch_script(script, ['D:/proj.rsproj'], str(logs))

    # As itself, with the report that says why - not a WorkflowResult.
    report = caught.value.report
    assert report is not None and report.blocked
    assert not isinstance(caught.value, WorkflowResult)
    assert [f.code for f in report.findings if f.severity == pf.BLOCK] \
        == ['params-missing']
    assert 'Preset.xml' in str(caught.value)
    # No trace of a launch.
    assert not calls.exists(), 'the executable was invoked'
    assert not record.exists(), 'the workflow ran'
    assert not (hygiene['errors'] / f'{OWN}.lock').exists()
    for path, text in markers.items():
        assert path.read_text(encoding='utf-8') == text, \
            f'a blocked gate cleared {path.name}'
    assert _tokens(hygiene) == []
    # The one thing it does leave is its own verdict, where the run log
    # would have been.
    names = os.listdir(logs)
    assert [n for n in names if n.startswith('output_')] == []
    (written,) = [n for n in names if n.startswith('rs_preflight_')]
    assert report.path == str(logs / written)
    assert json.loads((logs / written).read_text(encoding='utf-8'))[
        'blocked'] is True


def test_blocked_attach_launches_nothing(tmp_path, monkeypatch, scratch,
                                         hygiene):
    """Own-instance attach is the case that CLEARS markers, so it is the
    one that shows the gate comes first - and before the -getStatus probe,
    which is why no subprocess at all is allowed here."""
    exe, calls = _stub_exe(scratch.install)
    script, record, _seen = _stub_workflow(tmp_path / 'wf')
    markers = _markers(hygiene['errors'], OWN)
    scratch.break_preset()
    _no_subprocess(monkeypatch)

    with pytest.raises(pf.PreflightError) as caught:
        _cli(exe).run_attach_script(script, ['D:/out', 'Final'],
                                    str(tmp_path / 'logs'), instance=OWN)

    assert caught.value.report.blocked
    assert not calls.exists() and not record.exists()
    assert not (hygiene['errors'] / f'{OWN}.lock').exists()
    for path, text in markers.items():
        assert path.read_text(encoding='utf-8') == text
    assert _tokens(hygiene) == []


def test_a_block_is_never_retried_by_the_attach_hook(tmp_path, monkeypatch,
                                                     hygiene, preflight_on):
    """In attach mode the gate repairs an install format file and then
    raises for 'instance-restart': the instance loaded the old file at
    start. Asking again cannot clear that - only restarting the instance
    does (section 8 below) - so the hook asks once and lets the refusal
    out."""
    exe, calls = _stub_exe(tmp_path / 'install')
    script, record, _seen = _stub_workflow(tmp_path / 'wf')
    asked = []

    def gate(workflow=None, params=None, **kwargs):
        asked.append(workflow)
        if len(asked) == 1:
            raise pf.PreflightError('instance-restart: restart the instance')
        raise AssertionError('the gate was asked again after it blocked')
    monkeypatch.setattr(pf, 'gate', gate)
    _no_subprocess(monkeypatch)

    with pytest.raises(pf.PreflightError, match='instance-restart'):
        _cli(exe).run_attach_script(script, ['D:/out'],
                                    str(tmp_path / 'logs'), instance=TARGET)

    assert asked == [WORKFLOW]
    assert not calls.exists() and not record.exists()


def test_the_argument_refusals_come_before_the_gate(tmp_path, monkeypatch,
                                                    hygiene, preflight_on):
    """The gate can WRITE - a repaired params file, an install xml, a
    report. A launch that a pure argument check refuses anyway must not
    have changed anything first."""
    exe, _calls = _stub_exe(tmp_path / 'install')
    script, _record, _seen = _stub_workflow(tmp_path / 'wf')
    asked = []

    def gate(*args, **kwargs):
        asked.append(args)
        raise AssertionError('the gate ran before an argument refusal')
    monkeypatch.setattr(pf, 'gate', gate)
    logs = str(tmp_path / 'logs')

    with pytest.raises(ValueError, match='metacharacter'):
        _cli(exe).run_batch_script(script, [r'D:\a&b'], logs)
    with pytest.raises(ValueError, match='metacharacter'):
        _cli(exe).run_attach_script(script, [r'D:\out,here'], logs)
    with pytest.raises(RuntimeError, match='BOOT'):
        _cli(exe, instance='*').run_batch_script(script, ['D:/p'], logs)
    with pytest.raises(FileNotFoundError):
        _cli(exe).run_batch_script(str(tmp_path / 'Missing.bat'), [], logs)

    assert asked == []
    assert not os.path.exists(logs)


# ---------------------------------------------------------------------------
# 3: the handshake - child environment only, for the life of the child
# ---------------------------------------------------------------------------

def test_boot_gates_then_runs_the_child_with_a_valid_handshake(
        tmp_path, monkeypatch, scratch, hygiene):
    exe, calls = _stub_exe(scratch.install, status_rc=1)   # nothing running
    script, record, seen = _stub_workflow(tmp_path / 'wf')
    markers = _markers(hygiene['errors'], OWN)
    logs = tmp_path / 'logs'
    extra = str(tmp_path / 'Extra.xml')
    (tmp_path / 'Extra.xml').write_bytes(
        _params(('sfmX', '1')).encode('utf-8'))
    at_launch = {}

    def on_launch(env):
        value = env.get('RS_PREFLIGHT_DONE')
        at_launch.update(
            value=value,
            valid=pf.handshake_valid(value or '', WORKFLOW),
            other=pf.handshake_valid(value or '', 'GenerateModel.bat'),
            in_os_environ=os.environ.get('RS_PREFLIGHT_DONE'),
            lock=(hygiene['errors'] / f'{OWN}.lock').exists(),
            markers=[p.name for p in markers if p.exists()])
    _spy_popen(monkeypatch, on_launch)

    cli = _cli(exe)
    result = cli.run_batch_script(script, ['D:/proj.rsproj', extra],
                                  str(logs))

    assert result.success and result.return_code == 0
    assert _lines(record) == [f'D:/proj.rsproj {extra}']

    # The gate was asked about THIS execution: the script's base name
    # (the launcher was given a full path), the params xml among its
    # arguments, boot mode, the resolved executable, the run's log folder.
    (call,) = scratch.calls
    assert call['workflow'] == WORKFLOW
    assert call['params'] == [extra]
    assert call['mode'] == 'boot'
    assert call['exe'] == exe
    assert call['log_dir'] == str(logs)
    assert call['logger'] is cli.logger
    # One stamp pairs the run log, the resource trace and the report.
    names = sorted(os.listdir(logs))
    assert names == [f'output_{call["stamp"]}.txt',
                     f'resources_StubWorkflow_{call["stamp"]}.csv',
                     f'rs_preflight_{call["stamp"]}.json']

    # The handshake was on the CHILD's environment, valid for this
    # workflow and no other, while the child ran ...
    assert at_launch['value'], 'the child environment carried no handshake'
    assert at_launch['valid'][0], at_launch['valid'][1]
    assert not at_launch['other'][0], 'a handshake excuses ONE workflow'
    child = _child_env(seen)
    assert child['DONE'] == at_launch['value'], 'cmd never saw the value'
    assert child['WORKFLOW'] == WORKFLOW and child['MODE'] == 'boot'
    # ... never on this process's own ...
    assert at_launch['in_os_environ'] is None
    for name in ('RS_PREFLIGHT_DONE', 'RS_WORKFLOW', 'RS_PREFLIGHT_MODE'):
        assert name not in os.environ, f'{name} leaked into os.environ'
    # ... and is worthless once the child has exited.
    assert _tokens(hygiene) == []
    assert not pf.handshake_valid(at_launch['value'], WORKFLOW)[0]

    # The gate came first: when the child started, the lock was held and
    # the previous run's markers had been cleared - neither had happened
    # before the gate passed (test_blocked_boot_launches_nothing).
    assert at_launch['lock'] and at_launch['markers'] == []
    assert not (hygiene['errors'] / f'{OWN}.lock').exists()
    # Boot mode delegates no pins itself: startRealityScan.bat applies
    # them to the instance it boots.
    assert not any('-set' in line for line in _lines(calls))


def test_the_handshake_token_is_removed_when_the_launch_raises(
        tmp_path, monkeypatch, scratch, hygiene):
    exe, _calls = _stub_exe(scratch.install, status_rc=1)
    script, record, _seen = _stub_workflow(tmp_path / 'wf')
    at_launch = {}
    real_popen = subprocess.Popen

    def popen(command, *args, **kwargs):
        if 'env' not in kwargs:                     # a -getStatus probe
            return real_popen(command, *args, **kwargs)
        value = kwargs['env']['RS_PREFLIGHT_DONE']
        at_launch.update(value=value,
                         valid=pf.handshake_valid(value, WORKFLOW)[0])
        raise OSError('simulated: the .bat could not be started')
    monkeypatch.setattr(cli_mod.subprocess, 'Popen', popen)

    with pytest.raises(OSError, match='simulated'):
        _cli(exe).run_batch_script(script, ['D:/proj.rsproj'],
                                   str(tmp_path / 'logs'))

    assert at_launch['valid'], 'the token must exist while the child would'
    assert _tokens(hygiene) == []
    assert not pf.handshake_valid(at_launch['value'], WORKFLOW)[0]
    assert 'RS_PREFLIGHT_DONE' not in os.environ
    assert not (hygiene['errors'] / f'{OWN}.lock').exists()
    assert not record.exists()


# ---------------------------------------------------------------------------
# 4: attach mode applies the pins itself
# ---------------------------------------------------------------------------

def test_attach_applies_exactly_the_report_pins_and_logs_the_changes(
        tmp_path, monkeypatch, scratch, hygiene, caplog):
    exe, calls = _stub_exe(scratch.install)
    script, record, seen = _stub_workflow(tmp_path / 'wf')
    extra = str(tmp_path / 'Extra.xml')
    (tmp_path / 'Extra.xml').write_bytes(
        _params(('sfmX', '1')).encode('utf-8'))
    at_launch = {}

    def on_launch(env):
        value = env.get('RS_PREFLIGHT_DONE') or ''
        at_launch.update(sent=_lines(calls),
                         valid=pf.handshake_valid(value, WORKFLOW)[0])
    _spy_popen(monkeypatch, on_launch)

    cli = _cli(exe)
    logs = tmp_path / 'logs'
    with caplog.at_level(logging.INFO, logger='test_preflight_hooks'):
        result = cli.run_attach_script(
            script, ['D:/out', 'Final', extra], str(logs), instance=TARGET)

    assert result.success
    # Asked about THIS execution, as the boot path is: an attach script
    # that takes params files as arguments (NightGrow.bat did, until it was
    # archived 2026-10-03) would otherwise have an operator's params file
    # left unread on every attach, by a gate that is not handed it.
    (call,) = scratch.calls
    assert call['mode'] == 'attach' and call['workflow'] == WORKFLOW
    assert call['params'] == [extra]
    assert call['exe'] == exe
    assert call['log_dir'] == str(logs) and call['logger'] is cli.logger
    (report,) = scratch.reports
    assert extra in report.params
    assert sorted(os.listdir(logs)) == [
        f'output_{call["stamp"]}.txt',
        f'resources_StubWorkflow_{call["stamp"]}.csv',
        f'rs_preflight_{call["stamp"]}.json']
    # One -delegateTo per pin, each pair its own command, in file order -
    # exactly what the report holds, nothing added and nothing dropped.
    delegated = [line for line in _lines(calls) if '-delegateTo' in line]
    assert delegated == [f'-delegateTo {TARGET} {" ".join(command)}'
                         for command in report.pin_commands()]
    assert delegated == [f'-delegateTo {TARGET} -set {pair}'
                         for pair in PIN_PAIRS]
    # All of them were handed over before the workflow started.
    assert [line for line in at_launch['sent'] if '-set' in line] \
        == delegated
    assert at_launch['valid']
    assert _child_env(seen)['MODE'] == 'attach'
    assert _lines(record) == [f'{TARGET} D:/out Final {extra}']
    # Every change is logged, and only the changes are: these settings
    # outlive the run in somebody else's RealityScan.
    warned = [r.getMessage() for r in caplog.records
              if r.levelno == logging.WARNING and 'Preflight pin' in
              r.getMessage()]
    assert len(warned) == len(DIFFERING)
    for pair in DIFFERING:
        (line,) = [m for m in warned if pair in m]
        assert TARGET in line and 'CHANGED' in line
    assert 'the registry stored true' in \
        [m for m in warned if 'appAutoSaveMode' in m][0]
    assert 'nothing' in [m for m in warned if 'appIncSubdirs' in m][0]
    # Attach still never boots, resets or quits.
    for forbidden in ('-newScene', '-quit', '-setInstanceName'):
        assert forbidden not in '\n'.join(_lines(calls))


def test_attach_pushes_no_pins_under_hybrid(tmp_path, monkeypatch, scratch,
                                            hygiene):
    """hybrid: 'do not change the session I am working in'. The pins are
    app-global and persist into the owner's GUI."""
    monkeypatch.setenv('RS_PREFLIGHT_REPAIR', 'hybrid')
    exe, calls = _stub_exe(scratch.install)
    script, record, _seen = _stub_workflow(tmp_path / 'wf')

    result = _cli(exe).run_attach_script(
        script, ['D:/out'], str(tmp_path / 'logs'), instance=TARGET)

    assert result.success and _lines(record)
    (report,) = scratch.reports
    assert report.pin_commands() == []
    assert not any('-delegateTo' in line for line in _lines(calls))


def test_attach_under_refuse_blocks_on_a_differing_pin_and_pushes_nothing(
        tmp_path, monkeypatch, scratch, hygiene):
    monkeypatch.setenv('RS_PREFLIGHT_REPAIR', 'refuse')
    exe, calls = _stub_exe(scratch.install)
    script, record, _seen = _stub_workflow(tmp_path / 'wf')

    with pytest.raises(pf.PreflightError) as caught:
        _cli(exe).run_attach_script(
            script, ['D:/out'], str(tmp_path / 'logs'), instance=TARGET)

    assert {f.code for f in caught.value.report.findings
            if f.severity == pf.BLOCK} == {'pin-differs'}
    assert not calls.exists() and not record.exists()


def test_attach_stops_when_the_instance_does_not_take_a_pin(
        tmp_path, scratch, hygiene):
    """A non-zero -delegateTo means the instance is not there to hand
    over to. Carrying on would run the workflow on whatever the instance
    holds while the report says the pin was set."""
    exe, calls = _stub_exe(scratch.install, delegate_rc=1)
    script, record, _seen = _stub_workflow(tmp_path / 'wf')

    with pytest.raises(pf.PreflightError) as caught:
        _cli(exe).run_attach_script(
            script, ['D:/out'], str(tmp_path / 'logs'), instance=TARGET)

    message = str(caught.value)
    assert PIN_PAIRS[0] in message and TARGET in message
    assert 'not reachable' in message and 're-run' in message
    assert caught.value.report is scratch.reports[0]
    # It stopped at the first pin, started nothing and let go of the lock.
    assert [line for line in _lines(calls) if '-delegateTo' in line] \
        == [f'-delegateTo {TARGET} -set {PIN_PAIRS[0]}']
    assert not record.exists()
    assert not (hygiene['errors'] / f'{TARGET}.lock').exists()
    assert _tokens(hygiene) == []


def test_attach_stops_when_a_pin_delegation_hangs(tmp_path, monkeypatch,
                                                  scratch, hygiene):
    exe, _calls = _stub_exe(scratch.install)
    script, record, _seen = _stub_workflow(tmp_path / 'wf')
    real_run = subprocess.run
    bounded = []

    def run(command, **kwargs):
        if '-delegateTo' in command:
            bounded.append(kwargs.get('timeout'))
            raise subprocess.TimeoutExpired(command, kwargs.get('timeout'))
        return real_run(command, **kwargs)
    monkeypatch.setattr(cli_mod.subprocess, 'run', run)

    with pytest.raises(pf.PreflightError, match='did not return') as caught:
        _cli(exe).run_attach_script(
            script, ['D:/out'], str(tmp_path / 'logs'), instance=TARGET)

    # The launcher's own bound, not a new number (hard rule 3).
    assert bounded == [cli_mod.STATUS_CALL_TIMEOUT_SECONDS]
    assert 'RS_PREFLIGHT_REPAIR=hybrid' in str(caught.value)
    assert not record.exists()
    assert not (hygiene['errors'] / f'{TARGET}.lock').exists()


# ---------------------------------------------------------------------------
# 5: the bypass
# ---------------------------------------------------------------------------

def test_bypass_still_launches_and_is_recorded(tmp_path, monkeypatch,
                                               hygiene):
    """conftest sets RS_PREFLIGHT=off for the whole suite. Reading the
    real registry or install under it would be a defect: the bypass
    checks NOTHING, so the real gate is safe to call here."""
    assert os.environ.get('RS_PREFLIGHT') == 'off'
    exe, calls = _stub_exe(tmp_path / 'install', status_rc=1)
    script, record, seen = _stub_workflow(tmp_path / 'wf')
    logs = tmp_path / 'logs'

    result = _cli(exe).run_batch_script(script, ['D:/proj.rsproj'],
                                        str(logs))

    assert result.success
    assert _lines(record) == ['D:/proj.rsproj']
    child = _child_env(seen)
    # No handshake is minted for an execution nobody verified; the child
    # sees the bypass itself.
    assert child['DONE'] == '' and child['BYPASS'] == 'off'
    assert _tokens(hygiene) == []
    (written,) = [n for n in os.listdir(logs)
                  if n.startswith('rs_preflight_')]
    assert json.loads((logs / written).read_text(encoding='utf-8'))[
        'bypassed'] is True


def test_bypassed_attach_delegates_no_pins(tmp_path, hygiene):
    exe, calls = _stub_exe(tmp_path / 'install')
    script, record, _seen = _stub_workflow(tmp_path / 'wf')

    result = _cli(exe).run_attach_script(
        script, ['D:/out'], str(tmp_path / 'logs'), instance=TARGET)

    assert result.success and _lines(record)
    assert not any('-delegateTo' in line for line in _lines(calls))


# ---------------------------------------------------------------------------
# The import cycle
# ---------------------------------------------------------------------------

def test_the_launcher_does_not_import_the_preflight_at_module_top():
    """flightlog_format imports EXECUTABLE_CANDIDATES from realityscan_cli
    while it loads, and the preflight reaches flightlog_format: a
    top-level import in the launcher is a cycle that raises ImportError
    on whichever entry point imports them in the unlucky order."""
    with open(cli_mod.__file__, encoding='utf-8') as handle:
        tree = ast.parse(handle.read())
    for node in tree.body:
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ''] + [alias.name
                                           for alias in node.names]
        for name in names:
            assert 'rs_preflight' not in name, ast.dump(node)
            assert 'flightlog_format' not in name, ast.dump(node)


# ---------------------------------------------------------------------------
# 6: run_decimate
# ---------------------------------------------------------------------------

@pytest.fixture
def no_sleep(monkeypatch):
    """Rs.cmd sleeps a second between its two -waitCompleted calls."""
    monkeypatch.setattr(run_decimate.time, 'sleep', lambda seconds: None)


def test_rs_gates_in_base_scope_before_anything_is_delegated(
        tmp_path, monkeypatch, hygiene, preflight_on):
    exe, calls = _stub_exe(tmp_path / 'install')
    work = tmp_path / 'work'
    asked = []

    def gate(workflow=None, params=None, **kwargs):
        asked.append(dict(kwargs, workflow=workflow, params=params))
        raise pf.PreflightError('blocked for the test')
    monkeypatch.setattr(pf, 'gate', gate)
    _no_subprocess(monkeypatch)

    # The campaign drivers' exact call: three positionals.
    with pytest.raises(pf.PreflightError, match='blocked for the test'):
        run_decimate.Rs(exe, TARGET, str(work))

    (call,) = asked
    assert call['workflow'] is None and call['params'] is None, \
        'Rs() with no scope must gate the base tiers'
    assert call['mode'] == 'attach', 'Rs never boots an instance'
    assert call['exe'] == exe
    assert not calls.exists()
    # The stand-in gate writes no report, so anything here is Rs's doing.
    assert not work.exists(), 'Rs touched the work folder before the gate'


def test_rs_passes_a_driver_scope_and_presets_to_the_gate(
        tmp_path, monkeypatch, hygiene):
    exe, _calls = _stub_exe(tmp_path / 'install')
    real_gate = pf.gate
    asked = []

    def gate(workflow=None, params=None, **kwargs):
        asked.append((workflow, params))
        return real_gate(workflow, params, **kwargs)    # bypassed: checks nothing
    monkeypatch.setattr(pf, 'gate', gate)

    rs = run_decimate.Rs(exe, TARGET, str(tmp_path / 'work'),
                         workflow='GenerateModel.bat',
                         params=['D:/presets/Mine.xml'])

    assert asked == [('GenerateModel.bat', ['D:/presets/Mine.xml'])]
    assert rs.preflight.bypassed


def test_rs_sends_the_pins_ahead_of_the_first_delegated_command(
        tmp_path, scratch, hygiene, no_sleep, capsys):
    exe, calls = _stub_exe(scratch.install)
    work = tmp_path / 'work'
    rs = run_decimate.Rs(exe, TARGET, str(work))

    # The verdict is on record in the work folder: Rs has no logger, so
    # without the file the NA167 drivers would run with the gate's answer
    # on stderr and nowhere else.
    (written,) = sorted(work.glob('rs_preflight_*.json'))
    assert rs.preflight.path == str(written)
    on_record = json.loads(written.read_text(encoding='utf-8'))
    assert on_record['mode'] == 'attach' and on_record['blocked'] is False
    assert [pin['key'] for pin in on_record['pins']] == [k for k, _ in PINS]

    # Construction and a status probe delegate nothing: the drivers build
    # Rs BEFORE they boot the instance.
    assert not calls.exists()
    assert rs.alive()
    assert _lines(calls) == [f'-getStatus {TARGET}']

    rs.cmd('-selectComponent', 'c1')
    pins = [f'-delegateTo {TARGET} -set {pair}' for pair in PIN_PAIRS]
    first = _lines(calls)[1:]
    assert first == pins + [f'-delegateTo {TARGET} -selectComponent c1',
                            f'-waitCompleted {TARGET}',
                            f'-waitCompleted {TARGET}']
    assert pins == [f'-delegateTo {TARGET} {" ".join(command)}'
                    for command in rs.preflight.pin_commands()]

    # Once: a later command, through cmd() or straight through _raw as the
    # campaign drivers do, is not preceded by the pins again.
    rs._raw(['-delegateTo', TARGET, '-selectModel', 'm'], 60)
    assert _lines(calls)[1 + len(first):] \
        == [f'-delegateTo {TARGET} -selectModel m']

    # Rs has no logger; the changes are said on stderr.
    err = capsys.readouterr().err
    for pair in DIFFERING:
        assert f'CHANGED on instance "{TARGET}": {pair}' in err
    assert 'appQuitOnError=false' not in err


def test_a_bypassed_rs_still_delegates_and_sends_no_pins(tmp_path, hygiene):
    """RS_PREFLIGHT=off: nothing was verified, so nothing is pushed into
    the instance either - and the driver still runs."""
    exe, calls = _stub_exe(tmp_path / 'install')
    rs = run_decimate.Rs(exe, TARGET, str(tmp_path / 'work'))

    assert rs.preflight.bypassed
    rs._raw(['-delegateTo', TARGET, '-selectModel', 'm'], 60)
    assert _lines(calls) == [f'-delegateTo {TARGET} -selectModel m']


def test_rs_delegates_nothing_until_every_pin_is_delivered(
        tmp_path, scratch, hygiene, no_sleep):
    exe, calls = _stub_exe(scratch.install, delegate_rc=1)
    rs = run_decimate.Rs(exe, TARGET, str(tmp_path / 'work'))

    for _attempt in range(2):
        with pytest.raises(pf.PreflightError, match='not reachable'):
            rs.cmd('-load', 'D:/proj.rsproj')

    # Each attempt stopped at the first pin; -load was never handed over.
    assert _lines(calls) == [f'-delegateTo {TARGET} -set {PIN_PAIRS[0]}'] * 2


def test_main_gates_its_own_scope_before_touching_the_instance(
        tmp_path, monkeypatch, scratch, hygiene, capsys):
    exe, calls = _stub_exe(scratch.install)
    monkeypatch.setenv('RS_EXECUTABLE', exe)
    exports = tmp_path / 'dive' / 'exports'
    scratch.break_preset()
    _no_subprocess(monkeypatch)

    code = run_decimate.main(['--export-dir', str(exports),
                              '--instance', TARGET, '--components', 'c1',
                              '--crs', 'epsg:32653'])

    assert code == pf.EXIT_BLOCKED
    (call,) = scratch.calls
    assert call['workflow'] == 'run_decimate.py'
    assert call['mode'] == 'attach' and call['exe'] == exe
    assert not calls.exists(), 'the instance was touched'
    assert not exports.exists(), 'a blocked run created the export folder'
    err = capsys.readouterr().err
    assert 'BLOCKED' in err and 'Preset.xml' in err


def test_main_says_why_when_the_gate_was_asked_wrongly(
        tmp_path, monkeypatch, scratch, hygiene, capsys):
    """A mistyped repair policy is refused before any check runs, so the
    gate has logged nothing: main()'s own line is the only explanation the
    operator gets. Falling back to `auto` instead would push pins into
    the session they had just asked to protect."""
    exe, calls = _stub_exe(scratch.install)
    monkeypatch.setenv('RS_EXECUTABLE', exe)
    monkeypatch.setenv('RS_PREFLIGHT_REPAIR', 'hybird')
    _no_subprocess(monkeypatch)

    code = run_decimate.main(['--export-dir', str(tmp_path / 'exports'),
                              '--instance', TARGET, '--crs', 'epsg:32653'])

    assert code == pf.EXIT_USAGE
    err = capsys.readouterr().err
    assert 'ERROR: ' in err and 'hybird' in err and 'hybrid' in err
    assert not calls.exists()


def test_main_reaches_the_instance_only_after_the_gate_passed(
        tmp_path, monkeypatch, scratch, hygiene):
    exe, calls = _stub_exe(scratch.install, status_rc=1)   # unreachable
    monkeypatch.setenv('RS_EXECUTABLE', exe)
    order = []
    real_run = subprocess.run

    def run(command, **kwargs):
        order.append(('exe', command[1]))
        return real_run(command, **kwargs)
    monkeypatch.setattr(run_decimate.subprocess, 'run', run)
    wrapped = pf.gate

    def gate(*args, **kwargs):
        order.append(('gate', args[0]))
        return wrapped(*args, **kwargs)
    monkeypatch.setattr(pf, 'gate', gate)

    with pytest.raises(SystemExit, match='unreachable'):
        run_decimate.main(['--export-dir', str(tmp_path / 'exports'),
                           '--instance', TARGET, '--crs', 'epsg:32653'])

    assert order == [('gate', 'run_decimate.py'), ('exe', '-getStatus')]
    assert _lines(calls) == [f'-getStatus {TARGET}']


def test_rs_exe_keeps_its_precedence_and_uses_the_launcher_candidates(
        tmp_path, monkeypatch):
    # One list, the launcher's: no third copy to drift.
    assert run_decimate.EXECUTABLE_CANDIDATES is cli_mod.EXECUTABLE_CANDIDATES
    named = tmp_path / 'named' / 'RealityScan.exe'
    standard = tmp_path / 'standard' / 'RealityScan.exe'
    for path in (named, standard):
        path.parent.mkdir()
        path.write_bytes(b'')
    monkeypatch.setattr(run_decimate, 'EXECUTABLE_CANDIDATES',
                        [str(tmp_path / 'absent.exe'), str(standard)])

    monkeypatch.setenv('RS_EXECUTABLE', str(named))
    assert run_decimate.rs_exe() == str(named), 'RS_EXECUTABLE comes first'
    monkeypatch.setenv('RS_EXECUTABLE', str(tmp_path / 'gone.exe'))
    assert run_decimate.rs_exe() == str(standard)
    monkeypatch.delenv('RS_EXECUTABLE')
    assert run_decimate.rs_exe() == str(standard)
    monkeypatch.setattr(run_decimate, 'EXECUTABLE_CANDIDATES', [])
    with pytest.raises(SystemExit, match='RS_EXECUTABLE'):
        run_decimate.rs_exe()


# ------------------------------------------------------------- Rs.export

class Exporting:
    """An Rs whose instance is a script: what -exportSelectedModel writes
    is what the test says it writes."""

    def __init__(self, tmp_path, present=True, writes=()):
        tmp_path.mkdir(exist_ok=True)
        self.rs = run_decimate.Rs(str(tmp_path / 'RealityScan.exe'), TARGET,
                                  str(tmp_path / 'work'))   # gate bypassed
        self.commands = []
        self.present = present
        self.writes = dict(writes)
        self.rs.select = self.select
        self.rs.cmd = self.cmd
        self.preset = tmp_path / 'Export.xml'
        self.preset.write_bytes(_params(
            ('MvsExportcoordinatesystemtype', '2')).encode('utf-8'))
        self.folder = tmp_path / 'exports'
        self.folder.mkdir()
        self.obj = self.folder / 'comp.obj'

    def select(self, model):
        self.commands.append(('select', model))
        return self.present

    def cmd(self, *args, **kwargs):
        self.commands.append(args)
        for name, data in self.writes.items():
            (self.folder / name).write_bytes(data)

    def export(self):
        return self.rs.export('comp_Final', str(self.obj), str(self.preset))


def test_export_proves_the_select_then_reports_what_it_wrote(tmp_path):
    case = Exporting(tmp_path, writes={'comp.obj': b'v 0 0 0\n',
                                       'comp.obj.rsInfo': b'<Model/>'})
    out = case.export()

    assert case.commands == [
        ('select', 'comp_Final'),
        ('-exportSelectedModel', str(case.obj), str(case.preset))]
    assert out['selected'] and out['written'] and out['why'] == ''
    assert out['files'] == [str(case.obj)] and out['bytes'] == 8
    assert out['sidecars'] == [str(case.obj) + '.rsInfo']
    assert (out['model'], out['path'], out['preset']) == (
        'comp_Final', str(case.obj), str(case.preset))


def test_export_never_runs_after_an_unverified_select(tmp_path):
    """-exportSelectedModel exports whatever IS selected: after a select
    that did not take, that is the previous model under this one's name."""
    case = Exporting(tmp_path, present=False,
                     writes={'comp.obj': b'the wrong model'})
    out = case.export()

    assert case.commands == [('select', 'comp_Final')]
    assert not out['selected'] and not out['written']
    assert 'comp_Final' in out['why']
    assert not case.obj.exists()


def test_export_refuses_a_missing_preset_before_selecting(tmp_path):
    case = Exporting(tmp_path, writes={'comp.obj': b'x'})
    case.preset.unlink()
    out = case.export()

    assert case.commands == []
    assert not out['selected'] and not out['written']
    assert 'missing export preset' in out['why']


def test_a_file_an_earlier_run_left_is_not_this_export(tmp_path):
    """RealityScan reports success for an export that wrote nothing. With
    an OBJ and a sidecar already there from the last attempt, 'the file
    exists' would pass a failed re-export - and hand the oracle the OLD
    sidecar."""
    case = Exporting(tmp_path)                 # the export writes nothing
    case.obj.write_bytes(b'stale')
    (case.folder / 'comp.obj.rsInfo').write_bytes(b'<stale/>')
    out = case.export()

    assert out['selected'] and not out['written']
    assert out['files'] == [] and out['sidecars'] == [] and out['bytes'] == 0
    assert 'unchanged' in out['why']


def test_an_export_that_writes_nothing_or_an_empty_file_is_not_written(
        tmp_path):
    nothing = Exporting(tmp_path / 'a')
    out = nothing.export()
    assert not out['written'] and 'wrote no comp.obj' in out['why']

    empty = Exporting(tmp_path / 'b', writes={'comp.obj': b''})
    out = empty.export()
    assert not out['written'] and 'empty' in out['why']


def test_a_by_parts_export_counts_its_parts(tmp_path):
    """MvsMeshExportByParts writes <stem>_0000000<ext>, ... and no
    <stem><ext> (NA168 H2080). Looking only for `path` would call every
    by-parts deliverable a failed export."""
    case = Exporting(tmp_path, writes={
        'comp_0000000.obj': b'part0', 'comp_0000001.obj': b'part-1',
        'comp.obj.rsInfo': b'<Model/>',
        # Not parts of THIS export: another name, another model's part
        # that landed in the same folder meanwhile, a material file.
        'comp_other.obj': b'not a part', 'neighbour_0000000.obj': b'theirs',
        'comp_0000000.mtl': b'mtl'})
    out = case.export()

    assert out['written'] and out['bytes'] == 11
    assert out['files'] == [str(case.folder / 'comp_0000000.obj'),
                            str(case.folder / 'comp_0000001.obj')]
    assert out['sidecars'] == [str(case.obj) + '.rsInfo']


# ----------------------------------------------------- decimate -> export

class ScriptedRs:
    """Just enough instance for decimate() to reach its export step with a
    model already inside the budget."""

    def __init__(self, outcome):
        self.outcome = outcome
        self.exports = []
        self.commands = []

    def cmd(self, *args, **kwargs):
        self.commands.append(args[0])

    def select(self, model):
        return True

    def measure(self, model, component=None):
        return 400_000

    def rename(self, new):
        return True

    def info(self):
        return {'name': 'c1_Dec500k', 'triangles': 400_000, 'textured': True,
                'textures': 2, 'unwrap_style': 'AdaptiveTexelSize'}

    def export(self, model, path, preset):
        self.exports.append((model, path, os.path.basename(preset)))
        # verified: the export oracle passed it (Rs.export's verdict; a
        # BLOCK failing the component is held in test_export_wiring.py).
        return dict({'selected': True, 'written': True, 'bytes': 10,
                     'files': [path], 'sidecars': [path + '.rsInfo'],
                     'why': '', 'verified': True, 'findings': []},
                    **self.outcome)


def _decimate(tmp_path, **outcome):
    rs = ScriptedRs(outcome)
    rec = run_decimate.decimate(rs, 'c1', 'Simplified_Textured', 500_000,
                                str(tmp_path), lambda message: None)
    return rs, rec


def test_decimate_exports_through_rs_export_and_nowhere_else(tmp_path):
    rs, rec = _decimate(tmp_path)

    # The shifted (coordinate type 2) preset by default since 2026-10-02.
    assert rs.exports == [('c1_Dec500k', os.path.join(str(tmp_path),
                                                      'c1.obj'),
                           'ModelExportParamsObj_MetricShifted.xml')]
    assert '-exportSelectedModel' not in rs.commands
    assert rec['status'] == 'ok' and rec['obj'] and rec['obj_bytes'] == 10
    assert rec['sidecar'] is True
    # One export call site in the whole module: Rs.export.
    with open(run_decimate.__file__, encoding='utf-8') as handle:
        assert handle.read().count("'-exportSelectedModel'") == 1


def test_decimate_fails_on_what_rs_export_reports(tmp_path):
    _rs, rec = _decimate(tmp_path, written=False, bytes=0, files=[],
                         sidecars=[], why='c1.obj is unchanged')
    assert rec['status'] == 'fail'
    assert rec['why'] == 'no OBJ written: c1.obj is unchanged'
    assert rec['obj'] is False and rec['sidecar'] is False

    _rs, rec = _decimate(tmp_path, selected=False, written=False)
    assert rec['status'] == 'fail'
    assert rec['why'] == 'lost c1_Dec500k after reprojection'


# ---------------------------------------------------------------------------
# 7: the seams - launcher, SetVariables.bat and the gate's command line
# ---------------------------------------------------------------------------
# Every test above holds ONE side of a hand-over: a launcher with a stub
# child here, SetVariables.bat with a stub interpreter in
# testing/test_bat_preflight_gate.py. These run both sides at once. The real
# launcher starts a workflow .bat that calls a byte copy of the real
# SetVariables.bat, and the interpreter that file resolves runs the real
# modules.rs_preflight command line - against the same scratch install,
# Metadata and registry as the launcher's gate, never this machine's.

SCRIPTS_REL = os.path.join('modules', 'realityscan_interface', 'RS_CLI',
                           'Scripts')

_DRIVER = r'''"""Stand-in for `python` as SetVariables.bat calls it.

Answers the -c proof, and runs the REAL modules.rs_preflight command line
with a scratch install, Metadata, registry and token directory in place of
the machine's. Records every gate() that command line makes."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, 'driver.json'), encoding='utf-8') as handle:
    CONFIG = json.load(handle)
ARGS = sys.argv[1:]
with open(os.path.join(HERE, 'interpreter_calls.log'), 'a',
          encoding='ascii') as log:
    log.write(' '.join(ARGS) + '\n')
if ARGS[:1] == ['-c']:
    sys.exit(0)
if ARGS[:2] != ['-m', 'modules.rs_preflight']:
    sys.exit(97)

sys.path.insert(0, CONFIG['repo'])
from modules import rs_preflight as pf  # noqa: E402

STORE = {name: bytes.fromhex(value['hex']) if isinstance(value, dict)
         else value for name, value in CONFIG['registry'].items()}
REAL_GATE = pf.gate


def record(workflow, kwargs, report, raised):
    with open(os.path.join(HERE, 'gate_calls.jsonl'), 'a',
              encoding='ascii') as out:
        out.write(json.dumps({
            'workflow': workflow, 'mode': kwargs.get('mode'),
            'exe': kwargs.get('exe'), 'raised': raised,
            'cwd': os.getcwd(),
            'handshake': report.handshake, 'bypassed': report.bypassed,
            'tiers': sorted({f.tier for f in report.findings}),
            'codes': sorted({f.code for f in report.findings}),
        }) + '\n')


def gate(workflow=None, params=None, **kwargs):
    kwargs.update(install_dir=CONFIG['install'],
                  metadata_dir=CONFIG['metadata'],
                  registry_reader=STORE.get)
    try:
        report = REAL_GATE(workflow, params, **kwargs)
    except pf.PreflightError as exc:
        if exc.report is not None:
            record(workflow, kwargs, exc.report, True)
        raise
    record(workflow, kwargs, report, False)
    return report


pf.gate = gate
pf.METADATA_DIR = CONFIG['metadata']
pf._handshake_dir = lambda: CONFIG['tokens']
pf.WORKFLOWS = {CONFIG['workflow']: pf.Workflow(
    params=tuple(CONFIG.get('params', ['Preset.xml'])))}
if CONFIG.get('instance_started') is not None:
    # The instance the scratch workflow reuses: a stub executable is no
    # process, so when it "started" is configured, never measured.
    pf.running_instances = lambda exe: pf.RunningInstances(
        (CONFIG['instance_started'],), 0)
sys.exit(pf.main(ARGS[2:]))
'''


class Checkout:
    """A tmp_path tree shaped like the repository around ONE real file - a
    byte copy of SetVariables.bat - with a workflow script that follows
    the contract that file documents, and an interpreter that runs the
    real gate command line against the scratch world."""

    def __init__(self, root, scratch, hygiene):
        self.root = root
        self.top = root / 'checkout'
        self.scripts = self.top / SCRIPTS_REL
        self.scripts.mkdir(parents=True)
        with open(os.path.join(cli_mod.SCRIPTS_DIR, 'SetVariables.bat'),
                  'rb') as shipped:
            (self.scripts / 'SetVariables.bat').write_bytes(shipped.read())
        # SetVariables.bat only tests that the module is THERE; the
        # interpreter below runs the repository's own.
        (self.top / 'modules' / 'rs_preflight.py').write_text(
            'raise SystemExit("placeholder - never run")\n', encoding='ascii')
        self.record = root / 'ran.log'
        self.seen = root / 'seen.txt'
        self.script = _write_bat(self.scripts / WORKFLOW, [
            '@echo off',
            'setlocal',
            'set "RS_WORKFLOW=%~nx0"',
            'call "%~dp0SetVariables.bat"',
            'if errorlevel 1 exit /b %errorlevel%',
            f'>>"{self.record}" echo RAN %*',
            f'>"{self.seen}" echo MODE=%RS_PREFLIGHT_MODE%;'
            'ROOT=%RS_REPO_ROOT%;PYTHON=%RS_PYTHON_CMD%;',
            'exit /b 0',
        ])
        self.py = root / 'py'
        self.py.mkdir()
        (self.py / 'driver.py').write_text(_DRIVER, encoding='ascii')
        reader = _registry()
        stored = {name: reader(name) for name in (
            'appConfig', 'appSharedConfig', 'isCleanInstall',
            'lastRunVersion')}
        (self.py / 'driver.json').write_text(json.dumps({
            'repo': REPO_ROOT, 'workflow': WORKFLOW,
            'install': str(scratch.install),
            'metadata': str(scratch.metadata),
            'tokens': str(hygiene['tokens']),
            'registry': {name: {'hex': value.hex()}
                         if isinstance(value, bytes) else value
                         for name, value in stored.items()},
        }), encoding='utf-8')
        self.interpreter = _write_bat(self.py / 'python_stub.bat', [
            '@echo off',
            f'"{sys.executable}" "{self.py / "driver.py"}" %*',
            'exit /b %errorlevel%',
        ])

    def configure(self, **changes):
        """Change what the interpreter's next run is told (driver.json)."""
        path = self.py / 'driver.json'
        config = json.loads(path.read_text(encoding='utf-8'))
        config.update(changes)
        path.write_text(json.dumps(config), encoding='utf-8')

    def gate_calls(self):
        path = self.py / 'gate_calls.jsonl'
        if not path.is_file():
            return []
        return [json.loads(line) for line in
                path.read_text(encoding='ascii').splitlines() if line]

    def interpreter_calls(self):
        return _lines(self.py / 'interpreter_calls.log')

    def child_saw(self):
        (line,) = _lines(self.seen)
        return dict(item.split('=', 1) for item in line.split(';') if item)

    def hand_run(self, exe, *args, **extra):
        """The workflow started the way an operator starts it: straight
        from cmd, no launcher. Returns (exit code, everything it said)."""
        env = dict(os.environ, RS_EXECUTABLE=exe, RS_PYTHON=self.interpreter)
        env.update(extra)
        # Without this SetVariables.bat resolves the machine's own
        # RealityScan.exe and the script would start talking to it.
        assert env['RS_EXECUTABLE'].startswith(str(self.root))
        assert 'RS_PREFLIGHT' not in env, 'the gate must be ON here'
        sink_path = self.root / 'hand_run.txt'
        with open(sink_path, 'w', encoding='ascii', errors='replace') as sink:
            done = subprocess.run(
                [self.script, *args], cwd=str(self.scripts), env=env,
                stdin=subprocess.DEVNULL, stdout=sink,
                stderr=subprocess.STDOUT, timeout=300,
                creationflags=subprocess.CREATE_NO_WINDOW)
        return done.returncode, sink_path.read_text(encoding='ascii',
                                                    errors='replace')


FULL_TIERS = {pf.TIER_INSTALL, pf.TIER_FIRST_LAUNCH, pf.TIER_PARAMS,
              pf.TIER_APP_SETTINGS}


def test_a_launched_workflow_is_checked_once_and_a_hand_run_is_gated(
        tmp_path, monkeypatch, scratch, hygiene):
    """The whole hand-over, with nothing doubled on either side.

    Launched through RealityScanCLI: the launcher runs every tier, the
    script's own gate (SetVariables.bat -> the real command line) finds
    the launcher's handshake and checks NOTHING again. Run by hand: the
    same script, the same gate - every tier. And a handshake value left in
    a shell after its launcher has gone excuses nothing."""
    exe, calls = _stub_exe(scratch.install, status_rc=1)   # nothing running
    checkout = Checkout(tmp_path, scratch, hygiene)
    monkeypatch.setenv('RS_PYTHON', checkout.interpreter)
    logs = tmp_path / 'logs'
    at_launch = {}

    def on_launch(env):
        # The spy sits on subprocess itself, so the hand runs below pass
        # through it too: keep what the LAUNCHER handed its child.
        if not at_launch:
            at_launch.update(done=env.get('RS_PREFLIGHT_DONE'),
                             python=env.get('RS_PYTHON'))
    _spy_popen(monkeypatch, on_launch)

    result = _cli(exe).run_batch_script(checkout.script, ['D:/proj.rsproj'],
                                        str(logs))

    said = open(result.log_path, encoding='utf-8').read()
    assert result.success and result.return_code == 0, said
    assert _lines(checkout.record) == ['RAN D:/proj.rsproj']
    # The launcher's gate ran every tier ...
    (launched,) = scratch.reports
    assert launched.handshake is None and not launched.bypassed
    assert FULL_TIERS <= {f.tier for f in launched.findings}
    # ... and the child's was asked - the real command line, from the
    # checkout root, on the interpreter SetVariables.bat resolved - and
    # honoured the handshake: one gate-tier finding, no check.
    assert at_launch['python'] == checkout.interpreter, (
        "an operator's RS_PYTHON is left alone")
    assert checkout.interpreter_calls() == [
        '-c import sys', f'-m modules.rs_preflight --gate --exe {exe}']
    (child,) = checkout.gate_calls()
    assert child['workflow'] == WORKFLOW and child['mode'] == 'boot'
    assert child['handshake'] == at_launch['done'] and at_launch['done']
    assert child['tiers'] == [pf.TIER_GATE]
    assert child['codes'] == ['handshake'] and not child['raised']
    assert os.path.normcase(child['cwd']) \
        == os.path.normcase(str(checkout.top))
    assert 'honouring RS_PREFLIGHT_DONE' in said
    saw = checkout.child_saw()
    assert saw['MODE'] == 'boot'
    assert saw['PYTHON'] == f'"{checkout.interpreter}"'
    assert os.path.normcase(saw['ROOT']) \
        == os.path.normcase(str(checkout.top))
    # SetVariables.bat measured the mode; nothing else reached the exe
    # from the child, and the token is gone with it.
    assert f'-getStatus {OWN}' in _lines(calls)
    assert not any('-delegateTo' in line for line in _lines(calls))
    assert _tokens(hygiene) == []

    # BY HAND: no launcher, no handshake - the gate runs for real.
    code, out = checkout.hand_run(exe, 'D:/by_hand.rsproj')
    assert code == 0, out
    assert _lines(checkout.record)[-1] == 'RAN D:/by_hand.rsproj'
    hand = checkout.gate_calls()[-1]
    assert len(checkout.gate_calls()) == 2
    assert hand['handshake'] is None and not hand['bypassed']
    assert FULL_TIERS <= set(hand['tiers']), hand
    assert hand['workflow'] == WORKFLOW and hand['mode'] == 'boot'
    assert hand['exe'] == exe
    assert f'Preflight for {WORKFLOW}: OK' in out
    assert 'honouring' not in out

    # A value left in the shell by a launcher that has since exited is
    # refused by the token check, and the gate runs in full.
    code, out = checkout.hand_run(exe, 'D:/stale.rsproj',
                                  RS_PREFLIGHT_DONE=at_launch['done'])
    assert code == 0, out
    assert 'Ignoring RS_PREFLIGHT_DONE' in out
    stale = checkout.gate_calls()[-1]
    assert stale['handshake'] is None and FULL_TIERS <= set(stale['tiers'])

    # What the gate refuses, the hand-run refuses - with the gate's code,
    # before the line that follows SetVariables.bat ...
    ran = _lines(checkout.record)
    scratch.break_preset()
    code, out = checkout.hand_run(exe, 'D:/blocked.rsproj')
    assert code == pf.EXIT_BLOCKED, out
    assert 'the gate exited 2' in out and 'Preset.xml' in out
    assert _lines(checkout.record) == ran
    refused = checkout.gate_calls()[-1]
    assert refused['raised'] and 'params-missing' in refused['codes']

    # ... and the launcher refuses before a child exists to ask.
    asked = len(checkout.interpreter_calls())
    with pytest.raises(pf.PreflightError):
        _cli(exe).run_batch_script(checkout.script, ['D:/proj.rsproj'],
                                   str(logs))
    assert len(checkout.interpreter_calls()) == asked
    assert _lines(checkout.record) == ran


def test_an_attached_workflow_is_checked_once_in_attach_mode(
        tmp_path, monkeypatch, scratch, hygiene):
    """The attach path of the same hand-over. The script declares no mode
    of its own, so the mode it is gated in is the launcher's: SetVariables
    .bat must not measure "boot or reuse" for an attach."""
    exe, calls = _stub_exe(scratch.install)                 # instance is up
    checkout = Checkout(tmp_path, scratch, hygiene)
    monkeypatch.setenv('RS_PYTHON', checkout.interpreter)

    result = _cli(exe).run_attach_script(
        checkout.script, ['D:/out', 'Final'], str(tmp_path / 'logs'),
        instance=TARGET)

    assert result.success, open(result.log_path, encoding='utf-8').read()
    assert _lines(checkout.record) == [f'RAN {TARGET} D:/out Final']
    (launched,) = scratch.reports
    assert launched.mode == 'attach' and launched.handshake is None
    (child,) = checkout.gate_calls()
    assert child['mode'] == 'attach' and child['tiers'] == [pf.TIER_GATE]
    assert checkout.child_saw()['MODE'] == 'attach'
    # Attach mode is declared, never measured: the only -getStatus is the
    # launcher's own probe of the target.
    assert [line for line in _lines(calls) if '-getStatus' in line] \
        == [f'-getStatus {TARGET}']

    # By hand, declared the same way: every tier, in attach mode.
    code, out = checkout.hand_run(exe, TARGET, 'D:/out',
                                  RS_PREFLIGHT_MODE='attach')
    assert code == 0, out
    hand = checkout.gate_calls()[-1]
    assert hand['mode'] == 'attach' and hand['handshake'] is None
    assert FULL_TIERS <= set(hand['tiers'])


@pytest.mark.parametrize('attach', [False, True])
def test_the_child_is_told_which_interpreter_gated(tmp_path, monkeypatch,
                                                   hygiene, attach):
    """SetVariables.bat tries RS_PYTHON, then `py -3`, then `python`, and
    stops the workflow with exit 5 when none answers - after the launcher
    has gated and taken the lock. The NA165/NA168 machine has no py
    launcher and a scheduled task's PATH is not the operator's; the
    launcher is an interpreter that can run the gate, so it names itself.
    A value the operator set is not replaced."""
    exe, _calls = _stub_exe(tmp_path / 'install', status_rc=0 if attach else 1)
    script, _record, _seen = _stub_workflow(tmp_path / 'wf')
    seen = []
    _spy_popen(monkeypatch, lambda env: seen.append(env.get('RS_PYTHON')))

    def launch():
        cli = _cli(exe)
        if attach:
            return cli.run_attach_script(script, ['D:/out'],
                                         str(tmp_path / 'logs'),
                                         instance=TARGET)
        return cli.run_batch_script(script, ['D:/p.rsproj'],
                                    str(tmp_path / 'logs'))

    monkeypatch.delenv('RS_PYTHON', raising=False)
    assert launch().success
    assert 'RS_PYTHON' not in os.environ, 'child environment only'
    monkeypatch.setenv('RS_PYTHON', '   ')
    assert launch().success
    monkeypatch.setenv('RS_PYTHON', r'D:\tools\py313\python.exe')
    assert launch().success

    assert seen == [sys.executable, sys.executable,
                    r'D:\tools\py313\python.exe']


def test_a_script_that_pins_itself_is_not_pinned_twice(
        tmp_path, monkeypatch, scratch, hygiene, caplog):
    """ModelToFinal.bat applies the attach pins through its own :run,
    which checks the instance after each one. Delegated
    from the launcher as well - instant, unverified - a pin a GUI instance
    refused would already be standing in the sticky lastError when
    ModelToFinal.bat's :run baselines it, and that script would file its
    own identical failure as "stale carry-over" and carry on. One
    delivery, the verified one; the launcher still says what changes."""
    monkeypatch.setitem(pf.WORKFLOWS, WORKFLOW, pf.Workflow(
        params=('Preset.xml',), attach_pins=True))
    # An instance that refuses every delegation: were a pin sent from
    # here, the launch would stop on it.
    exe, calls = _stub_exe(scratch.install, delegate_rc=1)
    script, record, _seen = _stub_workflow(tmp_path / 'wf')

    with caplog.at_level(logging.INFO, logger='test_preflight_hooks'):
        result = _cli(exe).run_attach_script(
            script, ['D:/out', 'Final'], str(tmp_path / 'logs'),
            instance=TARGET)

    assert result.success and _lines(record) == [f'{TARGET} D:/out Final']
    assert not any('-delegateTo' in line for line in _lines(calls))
    (report,) = scratch.reports
    assert len(report.pin_commands()) == len(PINS), (
        'the pins are still the gate\'s verdict; only the sender differs')
    said = [r.getMessage() for r in caplog.records]
    warned = [m for m in said if 'Preflight pin' in m]
    assert len(warned) == len(DIFFERING)
    for pair in DIFFERING:
        (line,) = [m for m in warned if pair in m]
        assert 'to be CHANGED' in line and WORKFLOW in line and TARGET in line
    assert 'the registry stored true' in \
        [m for m in warned if 'appAutoSaveMode' in m][0]
    assert any(f'{WORKFLOW} applies the {len(PINS)} app-global pin(s)' in m
               and 'not delegated from here' in m for m in said)

    # Under hybrid the script's own --pins query comes back empty too:
    # nothing is announced as "to be changed".
    monkeypatch.setenv('RS_PREFLIGHT_REPAIR', 'hybrid')
    caplog.clear()
    pf.clear_cache()
    with caplog.at_level(logging.INFO, logger='test_preflight_hooks'):
        assert _cli(exe).run_attach_script(
            script, ['D:/out'], str(tmp_path / 'logs'),
            instance=TARGET).success
    said = [r.getMessage() for r in caplog.records]
    assert not [m for m in said if 'Preflight pin' in m]
    assert any('no app-global pin is set' in m for m in said)


def test_main_exits_with_the_gate_code_when_a_pin_cannot_be_delivered(
        tmp_path, monkeypatch, scratch, hygiene, no_sleep, capsys):
    """The gate passed and the instance answered -getStatus; the first
    delegated command then finds it will not take a pin. That refusal
    used to leave main() as a traceback - exit 1, "ran and failed"."""
    exe, calls = _stub_exe(scratch.install, delegate_rc=1)
    monkeypatch.setenv('RS_EXECUTABLE', exe)

    code = run_decimate.main(['--export-dir', str(tmp_path / 'exports'),
                              '--instance', TARGET, '--components', 'c1',
                              '--crs', 'epsg:32653'])

    assert code == pf.EXIT_BLOCKED
    err = capsys.readouterr().err
    assert 'ERROR: ' in err and 'not reachable' in err
    assert PIN_PAIRS[0] in err
    assert _lines(calls) == [f'-getStatus {TARGET}',
                             f'-delegateTo {TARGET} -set {PIN_PAIRS[0]}']


# ---------------------------------------------------------------------------
# 8: an instance older than the install xml
# ---------------------------------------------------------------------------
# An instance resolves format GUIDs against the flightlogs.xml it loaded
# when it started; nothing says it re-reads the file, and an id it cannot
# resolve drops columns with exit code 0. The gate kept that fact only in
# the call that repaired the file: that call blocked, the identical
# command run again found a correct file and reused the same instance
# (review 2026-10-02, reproduced through SetVariables.bat). The stub
# executable is no process, so when "the instance" started is set here
# through pf.running_instances, the one seam for it.

# The flight-log format the shipped template names - the one the reviewer
# removed from a scratch install.
NAMED = ff.configured_guid(
    os.path.join(pf.METADATA_DIR, 'FlightLogParams.xml')).upper()
# An install file an update has reverted to nothing of ours.
REVERTED = b'<FlightLogs>\r\n</FlightLogs>\r\n'
AN_HOUR_AGO = -3600


@pytest.fixture
def formats(scratch, monkeypatch):
    """The scratch world with an install flightlogs.xml that lacks the
    repository's formats, a workflow whose params name one of them, and a
    stand-in for what is running: `formats.started` holds the start time
    of each instance (empty = none)."""
    (scratch.install / 'flightlogs.xml').write_bytes(REVERTED)
    scratch._put(scratch.metadata / 'FlightLog.xml',
                 _params(('gpsLogFileFormat', NAMED)))
    monkeypatch.setitem(pf.WORKFLOWS, WORKFLOW, pf.Workflow(
        params=('Preset.xml', 'FlightLog.xml')))
    scratch.started = []
    scratch.asked_about = []

    def running(exe):
        scratch.asked_about.append(exe)
        return pf.RunningInstances(tuple(scratch.started), 0)
    monkeypatch.setattr(pf, 'running_instances', running)
    scratch.installed = scratch.install / 'flightlogs.xml'
    return scratch


def _restart_findings(report):
    return [f for f in report.findings
            if f.code in ('instance-restart', 'instance-age-unknown')]


@pytest.mark.parametrize('mode', ['attach', 'reuse'])
def test_a_repair_stops_every_later_run_until_the_instance_restarts(
        tmp_path, formats, hygiene, mode):
    exe, calls = _stub_exe(formats.install)
    formats.started.append(time.time() + AN_HOUR_AGO)

    with pytest.raises(pf.PreflightError) as first:
        pf.gate(WORKFLOW, [], mode=mode, exe=exe)
    assert ('format-missing', pf.FIXED) in {
        (f.code, f.severity) for f in first.value.report.findings}
    assert NAMED in ff.defined_guids(str(formats.installed))

    # The SAME command again, the instance not restarted. The file is
    # right now; what is running is not.
    for _attempt in range(2):
        with pytest.raises(pf.PreflightError) as again:
            pf.gate(WORKFLOW, [], mode=mode, exe=exe)
        (restart,) = _restart_findings(again.value.report)
        assert (restart.code, restart.severity) == ('instance-restart',
                                                    pf.BLOCK)
        assert NAMED in restart.subject
        assert 'was last written' in restart.message
        assert 'restart every RealityScan started before' in restart.message
        assert not [f for f in again.value.report.findings
                    if f.severity == pf.FIXED], 'nothing was repaired again'
    assert set(formats.asked_about) == {exe}

    # Through the launcher the same: refused before anything is started.
    script, record, _seen = _stub_workflow(tmp_path / 'wf')
    with pytest.raises(pf.PreflightError, match='restart every RealityScan'):
        _cli(exe).run_attach_script(script, ['D:/out'],
                                    str(tmp_path / 'logs'), instance=TARGET)
    assert not record.exists() and not calls.exists()

    # A boot is not judged by what is running: it starts an instance that
    # reads the file as it stands.
    assert pf.gate(WORKFLOW, [], mode='boot', exe=exe).ok

    # Restarted - started after the file was written: through.
    formats.started[:] = [formats.installed.stat().st_mtime + 1]
    report = pf.gate(WORKFLOW, [], mode=mode, exe=exe)
    assert report.ok and _restart_findings(report) == []


@pytest.mark.parametrize('writer', ['a boot-mode gate',
                                    'flightlog_format --install'])
def test_whoever_wrote_the_install_xml_an_older_instance_is_stopped(
        formats, hygiene, writer):
    """The owner's GUI instance is running; a boot run - or the elevated
    repair command a refusal names - writes the format. The next attach
    to the GUI instance is the first gate call in reuse or attach mode,
    so there is no repair of its own to remember."""
    exe, _calls = _stub_exe(formats.install)
    formats.started.append(time.time() + AN_HOUR_AGO)
    if writer == 'a boot-mode gate':
        written = pf.gate(WORKFLOW, [], mode='boot', exe=exe)
        assert written.ok and ('format-missing', pf.FIXED) in {
            (f.code, f.severity) for f in written.findings}
    else:
        assert ff.main(['--install', '--install-dir',
                        str(formats.install)]) == 0
    assert NAMED in ff.defined_guids(str(formats.installed))

    with pytest.raises(pf.PreflightError) as stopped:
        pf.gate(WORKFLOW, [], mode='attach', exe=exe)

    (restart,) = _restart_findings(stopped.value.report)
    assert (restart.code, restart.severity) == ('instance-restart', pf.BLOCK)


def test_a_run_that_names_no_written_format_is_not_stopped(
        formats, hygiene, monkeypatch):
    exe, _calls = _stub_exe(formats.install)
    formats.started.append(time.time() + AN_HOUR_AGO)
    assert ff.main(['--install', '--install-dir', str(formats.install)]) == 0
    monkeypatch.setitem(pf.WORKFLOWS, WORKFLOW,
                        pf.Workflow(params=('Preset.xml',)))

    report = pf.gate(WORKFLOW, [], mode='attach', exe=exe)

    assert report.ok and _restart_findings(report) == []


def test_a_named_format_the_pristine_copy_holds_is_not_judged(
        formats, hygiene):
    """A format the one-time .bak holds was in the file before any repair,
    so before the instance started: a later write of SOME format does not
    make an instance stale for that one."""
    exe, _calls = _stub_exe(formats.install)
    repo_copy = dict(ff.MANAGED_FILES)['flightlogs.xml']
    shutil.copyfile(repo_copy, formats.installed)
    shutil.copyfile(repo_copy, str(formats.installed) + '.bak')
    os.utime(formats.installed, None)                  # written just now
    formats.started.append(time.time() + AN_HOUR_AGO)

    report = pf.gate(WORKFLOW, [], mode='attach', exe=exe)

    assert report.ok and _restart_findings(report) == []
    assert any(f.code == 'formats' and f.subject == 'flightlogs.xml'
               for f in report.findings)


@pytest.mark.parametrize('running, said', [
    (None, 'could not be measured here'),
    (pf.RunningInstances((), 1), 'could not be opened')])
def test_an_instance_whose_age_cannot_be_told_is_said_not_stopped_for(
        formats, hygiene, monkeypatch, running, said):
    """No process list, or a RealityScan of another account: nothing the
    operator does would clear it, so it must not be a dead end - and it
    must not be silence either."""
    exe, _calls = _stub_exe(formats.install)
    assert pf.gate(WORKFLOW, [], mode='boot', exe=exe).ok    # repairs
    monkeypatch.setattr(pf, 'running_instances', lambda exe: running)

    report = pf.gate(WORKFLOW, [], mode='attach', exe=exe)

    (unknown,) = _restart_findings(report)
    assert (unknown.code, unknown.severity) == ('instance-age-unknown',
                                                pf.WARN)
    assert said in unknown.message and report.ok


def test_a_memoised_pass_is_not_replayed_once_an_old_instance_runs(
        formats, hygiene):
    """The memo spares a driver that launches twenty workflows the checks
    - keyed on every file it read. What is running changes with no file
    changing."""
    exe, _calls = _stub_exe(formats.install)
    assert pf.gate(WORKFLOW, [], mode='boot', exe=exe).ok    # repairs
    assert pf.gate(WORKFLOW, [], mode='attach', exe=exe).ok  # nothing runs
    assert pf.gate(WORKFLOW, [], mode='attach', exe=exe).cached

    formats.started.append(time.time() + AN_HOUR_AGO)
    with pytest.raises(pf.PreflightError):
        pf.gate(WORKFLOW, [], mode='attach', exe=exe)


@pytest.mark.skipif(os.name != 'nt', reason='the Windows process list')
def test_running_instances_reads_the_processes_of_that_file_only(tmp_path):
    """The real reader, on a process this test starts (cmd.exe, never
    RealityScan): it is found by its image and its start is the time it
    was started. A file of the same NAME elsewhere - which is what every
    test's tmp_path RealityScan.exe is - matches no process at all."""
    comspec = os.environ['COMSPEC']
    before = time.time()
    child = subprocess.Popen([comspec, '/d', '/k'], stdin=subprocess.PIPE,
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL,
                             creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        time.sleep(0.5)
        after = time.time()
        found = pf.running_instances(comspec)
        decoy = tmp_path / os.path.basename(comspec)
        shutil.copyfile(comspec, decoy)
        elsewhere = pf.running_instances(str(decoy))
    finally:
        child.kill()
        child.wait()
    assert found is not None and elsewhere is not None
    assert any(before - 2 <= start <= after + 2 for start in found.starts), (
        found, before, after)
    assert elsewhere.starts == ()


def test_a_hand_run_reuse_stays_stopped_until_the_instance_restarts(
        tmp_path, scratch, hygiene):
    """The reviewer's reproduction, end to end: a byte copy of the real
    SetVariables.bat measures "reuse" against the stub instance, and its
    interpreter runs the real gate command line. Blocked, re-run
    unchanged, still blocked; restarted, through."""
    exe, calls = _stub_exe(scratch.install)                 # it answers
    (scratch.install / 'flightlogs.xml').write_bytes(REVERTED)
    scratch._put(scratch.metadata / 'FlightLog.xml',
                 _params(('gpsLogFileFormat', NAMED)))
    checkout = Checkout(tmp_path, scratch, hygiene)
    checkout.configure(params=['Preset.xml', 'FlightLog.xml'],
                       instance_started=time.time() + AN_HOUR_AGO)

    code, out = checkout.hand_run(exe, 'D:/first.rsproj')
    assert code == pf.EXIT_BLOCKED, out
    first = checkout.gate_calls()[-1]
    assert first['mode'] == 'reuse' and first['raised']
    assert {'format-missing', 'instance-restart'} <= set(first['codes'])
    assert NAMED in ff.defined_guids(str(scratch.install / 'flightlogs.xml'))

    code, out = checkout.hand_run(exe, 'D:/again.rsproj')
    assert code == pf.EXIT_BLOCKED, out
    assert 'the gate exited 2' in out
    again = checkout.gate_calls()[-1]
    assert again['mode'] == 'reuse' and again['raised']
    assert 'instance-restart' in again['codes']
    assert 'format-missing' not in again['codes']
    assert not checkout.record.exists(), 'the workflow ran on a stale table'
    assert all(line.startswith('-getStatus ') for line in _lines(calls)), (
        'something beyond the mode measurement reached the instance')

    checkout.configure(instance_started=time.time() + 60)
    code, out = checkout.hand_run(exe, 'D:/restarted.rsproj')
    assert code == 0, out
    assert _lines(checkout.record) == ['RAN D:/restarted.rsproj']
