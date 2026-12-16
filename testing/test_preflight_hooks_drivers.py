#!/usr/bin/env python3
"""Every entry point asks the preflight gate BEFORE it costs anything, and
a refusal ends it with the gate's own exit code.

WHY (NA167, 2026-10-01): every deliverable went out in LOCAL coordinates
because the export presets said so and nothing had ever read a params
file. RealityScan did what the file said and exited 0. The gate
(modules/rs_preflight.py) now reads what a run depends on; these tests pin
WHERE each entry point asks it, WHAT it asks about, and what a refusal
does:

  main.py       calls RSModule.preflight() on every enabled module before
                the first validate_parameters()/run(). A chain is
                extract -> georeference -> preprocess -> batch -> align,
                ten hours or more; a broken align-stage params file used
                to be discovered at stage five.
  the drivers   merge_zones, grow_zone, run_models, finish_model and
                export_deliverables gate right after their arguments are
                parsed - before prompts, before a multi-GB scene
                checkpoint, before RealityScanCLI exists.
  a refusal     is never a traceback, never exit 1 ("the workflow ran and
                failed") and never exit 0: the report is logged whole and
                the process returns the gate's code (2 blocked, 3
                RealityScan absent, 4 asked wrongly).

The launcher gates again at every launch and raises PreflightError out of
run_batch_script / run_attach_script, so each driver handles that too:
turned into a failed WorkflowResult it would be recorded and walked past.

No RealityScan and no real gate: rs_preflight.gate is replaced by a spy
(the suite-wide conftest bypass covers everything else), RealityScanCLI
construction and every launch method are assertion failures, and the
settings store is a double. The two tests that run the REAL gate inject a
scratch Metadata directory and an empty registry, with repair refused.

Run:  py -3.13 -m pytest testing/test_preflight_hooks_drivers.py
"""
from __future__ import annotations

import ast
import logging
import os
import re
import sys
import types

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, REPO_ROOT)

import finish_model  # noqa: E402
import grow_zone  # noqa: E402
import main as pipeline  # noqa: E402
import merge_zones  # noqa: E402
import run_models  # noqa: E402
from module_base.parameter import Parameter  # noqa: E402
from module_base.rs_module import RSModule  # noqa: E402
from modules import export_deliverables  # noqa: E402
from modules import flightlog_format  # noqa: E402
from modules import rs_preflight  # noqa: E402
from modules.realityscan_interface import realityscan_cli as cli_mod  # noqa: E402
from modules.realityscan_interface import realityscan_interface as rsi  # noqa: E402
from modules.realityscan_interface.realityscan_cli import (  # noqa: E402
    METADATA_DIR, RealityScanCLI, WorkflowResult)

QUIET = logging.getLogger('preflight-hooks-test')
QUIET.addHandler(logging.NullHandler())
QUIET.propagate = False

# Carried by the BLOCK finding of every synthetic report: seeing it in the
# log proves the report text reached the operator, not just a summary.
MARKER = 'MARKER-7f3a'
# Carried by the exception message only. apply_preflight_pins raises with
# the report of a gate that PASSED, so the reason lives in the message.
REASON = 'REASON-c41d'


# ---------------------------------------------------------------------------
# Doubles
# ---------------------------------------------------------------------------

def _report(workflows=('Some.bat',), mode='boot', blocked=True,
            absent=False):
    findings = []
    if blocked:
        findings.append(rs_preflight.Finding(
            rs_preflight.TIER_PARAMS, rs_preflight.BLOCK, 'Preset.xml',
            'params-drift', f'{MARKER}: the preset is wrong. Run: the fix.'))
    return rs_preflight.Report(
        operation='gate', scope='workflow', workflows=tuple(workflows),
        mode=mode, policy='refuse', exe=None, install_dir=None,
        metadata_dir='md', build=None, params=(), findings=findings,
        pins=[], stamp='2026-10-02_00-00-00', absent=absent)


def _refusal(exit_code=rs_preflight.EXIT_BLOCKED):
    return rs_preflight.PreflightError(
        f'{REASON}: RealityScan preflight BLOCKED Some.bat: 1 problem(s).',
        _report(absent=exit_code == rs_preflight.EXIT_ABSENT), exit_code)


class GateSpy:
    """rs_preflight.gate, recorded: how it was asked, then the answer the
    test chose (`refuse` raises it; `refuse_on` only for that workflow)."""

    def __init__(self, refuse=None, refuse_on=None):
        self.calls = []
        self.refuse = refuse
        self.refuse_on = refuse_on

    def __call__(self, workflow=None, params=None, **kwargs):
        self.calls.append({'workflow': workflow, 'params': params, **kwargs})
        if self.refuse is not None and self.refuse_on in (None, workflow):
            raise self.refuse
        names = [workflow] if isinstance(workflow, str) else list(workflow)
        return _report(names, kwargs.get('mode', 'boot'), blocked=False)


class _Stop(Exception):
    """Ends a driver right after the step under test."""


class _UntouchedStore:
    """A settings store nothing may read, write or prompt through: the gate
    answers before the first prompt, and a refused run stores nothing."""

    def _refuse(self, *args, **kwargs):
        raise AssertionError('the settings store was used although the '
                             'preflight gate had not passed')

    get = set = ask = prompt = prompt_bool = _refuse


class _Store:
    """SettingsStore stand-in so no test touches rs_settings.json."""

    def __init__(self, data=None):
        self.data = data or {}

    def get(self, section, key, fallback=None):
        return self.data.get(section, {}).get(key, fallback)

    def set(self, section, key, value):
        self.data.setdefault(section, {})[key] = value

    def ask(self, _section, _key, cli_value, fallback):
        return cli_value if cli_value is not None else fallback


@pytest.fixture
def no_realityscan(monkeypatch):
    """Building the launcher, launching through it, or spawning anything
    from its module is a test failure."""
    def boom(*args, **kwargs):
        raise AssertionError('RealityScanCLI was constructed, or a launch '
                             'was attempted, after the gate refused')
    monkeypatch.setattr(RealityScanCLI, '__init__', boom)
    monkeypatch.setattr(RealityScanCLI, 'run_batch_script', boom)
    monkeypatch.setattr(RealityScanCLI, 'run_attach_script', boom)
    monkeypatch.setattr(cli_mod.subprocess, 'Popen', boom)
    monkeypatch.setattr(cli_mod.subprocess, 'run', boom)


def _scratch_env(monkeypatch, *names):
    """Variables a driver sets in os.environ in-process: registered with
    monkeypatch so whatever the run leaves behind is undone."""
    for name in names:
        monkeypatch.setenv(name, 'x')
        monkeypatch.delenv(name)


# ---------------------------------------------------------------------------
# The drivers: one case each, (module, argv, the gate call it must make)
# ---------------------------------------------------------------------------

def _finish_model(tmp_path, monkeypatch):
    monkeypatch.setattr(finish_model, 'SettingsStore', _UntouchedStore)
    # The frame goes on os.environ before the gate (export_deliverables
    # .apply_frame): RS_ALLOW_UNPINNED_CRS=1 for ModelToFinal's local presets.
    _scratch_env(monkeypatch, 'RS_PROJECT_CRS', 'RS_ALLOW_UNPINNED_CRS')
    return (finish_model,
            ['finish_model.py', '--outdir', str(tmp_path / 'final')],
            {'workflow': 'ModelToFinal.bat', 'mode': 'attach'})


def _export_deliverables(tmp_path, monkeypatch):
    project = tmp_path / 'Assembly.rsproj'
    project.write_bytes(b'p')
    names = tmp_path / 'components.names'
    names.write_text('c0\n', encoding='utf-8')
    monkeypatch.setattr(export_deliverables, 'SettingsStore', _UntouchedStore)
    _scratch_env(monkeypatch, 'RS_PROJECT_CRS', 'RS_ALLOW_UNPINNED_CRS')
    # A georeferenced export needs its CRS before the gate is asked
    # (2026-10-02); testing/test_export_wiring.py holds the refusal.
    return (export_deliverables,
            ['export_deliverables.py', '--project', str(project),
             '--exports', str(tmp_path / 'exports'), '--names', str(names),
             '--crs', 'epsg:32653'],
            {'workflow': 'ExportDeliverables.bat', 'mode': 'boot'})


def _models(monkeypatch):
    # run_models opens <dir>/models_driver.log through a FileHandler it
    # hands to basicConfig; under pytest the root logger is already
    # configured, so the handler would be left open on a tmp_path file.
    monkeypatch.setattr(run_models.logging, 'FileHandler',
                        lambda *args, **kwargs: logging.NullHandler())
    monkeypatch.setattr(run_models, 'SettingsStore', _UntouchedStore)


def _run_models_direct(tmp_path, monkeypatch):
    project = tmp_path / 'scene' / 'Assembly.rsproj'
    project.parent.mkdir()
    project.write_bytes(b'p')
    _models(monkeypatch)
    return (run_models, ['run_models.py', '--project', str(project)],
            {'workflow': ['GenerateModel.bat'], 'mode': 'boot'})


def _run_models_workspace(tmp_path, monkeypatch):
    workspace = tmp_path / 'cruise'
    workspace.mkdir()
    _models(monkeypatch)
    return (run_models, ['run_models.py', '--workspace', str(workspace)],
            {'workflow': ['GenerateModel.bat', 'SaveProjectCopy.bat'],
             'mode': 'boot'})


def _grow_zone(tmp_path, monkeypatch):
    monkeypatch.setattr(grow_zone, 'SettingsStore', _UntouchedStore)
    return (grow_zone, ['grow_zone.py'],
            {'workflow': 'GrowZone.bat', 'mode': 'boot'})


def _merge_zones(tmp_path, monkeypatch):
    monkeypatch.setattr(merge_zones, 'SettingsStore', _UntouchedStore)
    return (merge_zones, ['merge_zones.py'],
            {'workflow': 'MergeZoneComponents.bat', 'mode': 'boot'})


DRIVERS = [_finish_model, _export_deliverables, _run_models_direct,
           _run_models_workspace, _grow_zone, _merge_zones]
DRIVER_IDS = [case.__name__.lstrip('_') for case in DRIVERS]
DRIVER_MODULES = [finish_model, export_deliverables, run_models, grow_zone,
                  merge_zones]


@pytest.mark.parametrize('exit_code', [rs_preflight.EXIT_BLOCKED,
                                       rs_preflight.EXIT_ABSENT,
                                       rs_preflight.EXIT_USAGE])
@pytest.mark.parametrize('case', DRIVERS, ids=DRIVER_IDS)
def test_a_refused_gate_stops_the_driver_before_realityscan(
        case, exit_code, tmp_path, monkeypatch, caplog, no_realityscan):
    """The whole contract in one place: asked once, about the right
    workflow in the right mode; nothing prompted, stored, constructed or
    launched; the report in the log; the gate's exit code returned."""
    module, argv, expected = case(tmp_path, monkeypatch)
    spy = GateSpy(refuse=_refusal(exit_code))
    monkeypatch.setattr(rs_preflight, 'gate', spy)
    monkeypatch.setattr(sys, 'argv', argv)

    with caplog.at_level(logging.ERROR):
        assert module.main() == exit_code

    assert len(spy.calls) == 1, spy.calls
    assert spy.calls[0]['workflow'] == expected['workflow']
    assert spy.calls[0]['mode'] == expected['mode']
    assert spy.calls[0]['logger'] is not None, \
        'a [FIXED] line must reach the driver log, not only stderr'
    assert MARKER in caplog.text, 'the report text was not logged'
    assert REASON in caplog.text, 'the reason was not logged'
    assert 'NOT started' in caplog.text
    assert 'Traceback' not in caplog.text


@pytest.mark.parametrize('case', DRIVERS, ids=DRIVER_IDS)
def test_the_gate_call_is_one_the_real_gate_accepts(case, tmp_path,
                                                    monkeypatch):
    """The spy above accepts anything. Here the REAL gate takes the call -
    through its documented bypass, which the suite-wide fixture sets - so
    a keyword it does not have is a TypeError, not a green test."""
    module, argv, _expected = case(tmp_path, monkeypatch)
    real = rs_preflight.gate
    answers = []

    def through(*args, **kwargs):
        answers.append(real(*args, **kwargs))
        raise _Stop

    monkeypatch.setattr(rs_preflight, 'gate', through)
    monkeypatch.setattr(sys, 'argv', argv)
    with pytest.raises(_Stop):
        module.main()
    assert len(answers) == 1 and answers[0].bypassed


@pytest.mark.parametrize('case', DRIVERS, ids=DRIVER_IDS)
def test_every_gated_workflow_is_one_the_scope_table_knows(case, tmp_path,
                                                           monkeypatch):
    """A name with no WORKFLOWS row is not an error to the gate: it warns
    'workflow-unknown' and checks the base tiers only, so the driver's
    params files would go unread and the gate would still pass."""
    module, argv, _expected = case(tmp_path, monkeypatch)
    spy = GateSpy(refuse=_refusal())
    monkeypatch.setattr(rs_preflight, 'gate', spy)
    monkeypatch.setattr(sys, 'argv', argv)
    module.main()

    call = spy.calls[0]
    scope = rs_preflight.resolve_scope(call['workflow'], call['params'],
                                       METADATA_DIR, call.get('env') or {})
    assert scope.unknown == (), scope.unknown
    assert scope.label == 'workflow'
    names = [call['workflow']] if isinstance(call['workflow'], str) \
        else call['workflow']
    assert list(scope.workflows) == names


def _bat_constants(path):
    """The workflow scripts a driver names in CODE: string constants that
    are exactly `<name>.bat` (a comment or docstring that mentions one is
    not a constant of that shape)."""
    with open(path, encoding='utf-8') as handle:
        tree = ast.parse(handle.read())
    return {node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
            and re.fullmatch(r'\w+\.bat', node.value)}


@pytest.mark.parametrize('module, gated', [
    (finish_model, {'ModelToFinal.bat'}),
    (export_deliverables, {'ExportDeliverables.bat'}),
    (run_models, {'GenerateModel.bat', 'SaveProjectCopy.bat'}),
    (grow_zone, {'GrowZone.bat'}),
    (merge_zones, {'MergeZoneComponents.bat', 'GenerateModel.bat'}),
    (rsi, {'AlignZone.bat'}),
], ids=lambda value: getattr(value, '__name__', None))
def test_a_driver_names_no_script_it_does_not_gate(module, gated):
    """A driver that starts launching another script must gate it too.
    Every .bat constant in the source is one the tests above (and the
    alignment tests below) see handed to the gate."""
    assert _bat_constants(module.__file__) == gated


# ------------------------------------------------- what each gate is asked

def test_finish_model_gates_in_attach_mode_before_touching_settings(
        tmp_path, monkeypatch, no_realityscan):
    """Attach mode decides whether app-global pins are pushed into a GUI
    session someone else owns, and whether a first-launch finding blocks;
    'boot' would judge this attach by the boot rules. And a refused run
    must not have persisted finish_model.outdir on the way."""
    module, argv, _expected = _finish_model(tmp_path, monkeypatch)
    spy = GateSpy(refuse=_refusal())
    monkeypatch.setattr(rs_preflight, 'gate', spy)
    monkeypatch.setattr(sys, 'argv', argv)
    assert module.main() == rs_preflight.EXIT_BLOCKED
    assert spy.calls[0]['mode'] == 'attach'
    assert not spy.calls[0]['params'], \
        'ModelToFinal picks its presets inside the script: the WORKFLOWS ' \
        'row (every preset it can pick) is the scope, as at the launcher'
    assert not (tmp_path / 'final').exists()


def test_export_deliverables_validates_its_arguments_before_the_gate(
        tmp_path, monkeypatch, no_realityscan):
    """The gate can repair files. A run its own argument check refuses
    anyway must not have changed anything first."""
    spy = GateSpy()
    monkeypatch.setattr(rs_preflight, 'gate', spy)
    monkeypatch.setattr(export_deliverables, 'SettingsStore', _UntouchedStore)
    monkeypatch.setattr(sys, 'argv', [
        'export_deliverables.py', '--project', str(tmp_path / 'absent.rsproj'),
        '--exports', str(tmp_path / 'exports'),
        '--names', str(tmp_path / 'absent.names')])
    assert export_deliverables.main() == 1
    assert spy.calls == []


@pytest.mark.parametrize('flag, value', [('--project', 'absent.rsproj'),
                                         ('--workspace', 'absent')])
def test_run_models_validates_its_target_before_the_gate(
        flag, value, tmp_path, monkeypatch, no_realityscan):
    spy = GateSpy()
    monkeypatch.setattr(rs_preflight, 'gate', spy)
    _models(monkeypatch)
    monkeypatch.setattr(sys, 'argv',
                        ['run_models.py', flag, str(tmp_path / value)])
    assert run_models.main() == 1
    assert spy.calls == []


def test_grow_zone_gates_the_flight_log_params_it_is_about_to_set(
        tmp_path, monkeypatch, no_realityscan):
    """GrowZone.bat re-imports the flight log through
    RS_GROW_FLIGHT_LOG_PARAMS, which this driver sets AFTER its prompts.
    The gate must see the value the workflow will see - and os.environ
    must not carry it yet, because a refused run sets nothing."""
    log = tmp_path / 'flight_log.txt'
    log.write_text('filename;X;Y;Alt\n', encoding='utf-8')
    params = tmp_path / 'MyFlightLogParams.xml'
    params.write_text('<Configuration/>', encoding='utf-8')
    monkeypatch.delenv('RS_GROW_FLIGHT_LOG', raising=False)
    spy = GateSpy(refuse=_refusal())
    monkeypatch.setattr(rs_preflight, 'gate', spy)
    monkeypatch.setattr(grow_zone, 'SettingsStore', _UntouchedStore)
    monkeypatch.setattr(sys, 'argv', [
        'grow_zone.py', '--flight_log', str(log),
        '--flight_log_params', str(params)])
    assert grow_zone.main() == rs_preflight.EXIT_BLOCKED

    env = spy.calls[0]['env']
    assert env['RS_GROW_FLIGHT_LOG_PARAMS'] == os.path.abspath(str(params))
    assert 'RS_GROW_FLIGHT_LOG_PARAMS' not in os.environ
    assert 'RS_GROW_FLIGHT_LOG' not in os.environ
    scope = rs_preflight.resolve_scope('GrowZone.bat', None, METADATA_DIR,
                                       env)
    by_name = {os.path.basename(f.path): f for f in scope.files}
    assert sorted(by_name) == ['AlignmentParams.xml',
                               'MyFlightLogParams.xml']
    assert by_name['MyFlightLogParams.xml'].slot == \
        rs_preflight.SLOT_FLIGHTLOG


def test_grow_zone_resolves_the_reload_params_in_one_place():
    """The default template (no --flight_log_params) and 'no reload at
    all' come from the same function the environment is set from."""
    args = types.SimpleNamespace(flight_log=None, flight_log_params=None)
    assert grow_zone.flight_log_reload_params(args) is None
    args.flight_log_params = 'ignored-without-a-flight-log.xml'
    assert grow_zone.flight_log_reload_params(args) is None
    args = types.SimpleNamespace(flight_log='log.txt', flight_log_params=None)
    assert grow_zone.flight_log_reload_params(args) == os.path.abspath(
        os.path.join(METADATA_DIR, 'FlightLogParamsLocal.xml'))
    source = open(grow_zone.__file__, encoding='utf-8').read()
    assert "os.environ['RS_GROW_FLIGHT_LOG_PARAMS'] = reload_params" \
        in source


def test_grow_zone_without_a_reload_adds_nothing_to_the_scope(
        tmp_path, monkeypatch, no_realityscan):
    spy = GateSpy(refuse=_refusal())
    monkeypatch.setattr(rs_preflight, 'gate', spy)
    monkeypatch.setattr(grow_zone, 'SettingsStore', _UntouchedStore)
    monkeypatch.setattr(sys, 'argv', ['grow_zone.py'])
    grow_zone.main()
    assert 'RS_GROW_FLIGHT_LOG_PARAMS' not in spy.calls[0]['env']


def test_merge_zones_gates_both_union_templates_not_a_stale_override(
        tmp_path, monkeypatch, no_realityscan):
    """The union flight-log params are generated per attempt from one of
    two templates, by the frame of the zone logs - unknown until
    images_root has been asked for. And run_merge_workflow sets or clears
    RS_MERGE_FLIGHT_LOG_PARAMS for every attempt, so a value inherited
    from the shell is never what the workflow reads: gating it would
    check a file the run does not use, or block on one that is gone."""
    stale = str(tmp_path / 'left_in_the_shell.xml')
    monkeypatch.setenv('RS_MERGE_FLIGHT_LOG_PARAMS', stale)
    spy = GateSpy(refuse=_refusal())
    monkeypatch.setattr(rs_preflight, 'gate', spy)
    monkeypatch.setattr(merge_zones, 'SettingsStore', _UntouchedStore)
    monkeypatch.setattr(sys, 'argv', ['merge_zones.py'])
    assert merge_zones.main() == rs_preflight.EXIT_BLOCKED

    call = spy.calls[0]
    assert call['params'] == [
        os.path.join(METADATA_DIR, 'FlightLogParams.xml'),
        os.path.join(METADATA_DIR, 'FlightLogParamsLocal.xml')]
    assert 'RS_MERGE_FLIGHT_LOG_PARAMS' not in call['env']
    assert os.environ['RS_MERGE_FLIGHT_LOG_PARAMS'] == stale, \
        'the gate reads a COPY of the environment'
    scope = rs_preflight.resolve_scope(call['workflow'], call['params'],
                                       METADATA_DIR, call['env'])
    assert [os.path.basename(f.path) for f in scope.files] == [
        'FlightLogParams.xml', 'FlightLogParamsLocal.xml']


def test_merge_zones_generates_from_the_templates_it_gates():
    source = open(merge_zones.__file__, encoding='utf-8').read()
    body = source[source.index('def build_union_flight_log'):
                  source.index('def snapshot_rs_log')]
    assert 'UTM_FLIGHT_LOG_TEMPLATE' in body
    assert 'LOCAL_FLIGHT_LOG_TEMPLATE' in body
    assert 'FlightLogParams.xml' not in body, \
        'a template named inline is one the gate does not know about'


def test_merge_zones_gates_the_model_stage_once_auto_model_is_known(
        tmp_path, monkeypatch, no_realityscan):
    """--auto_model can come from the stored settings, so the model stage
    is only known after its prompt. It is gated THERE - hours before
    GenerateModel.bat reads its presets - not when the merge is done."""
    spy = GateSpy(refuse=_refusal(), refuse_on='GenerateModel.bat')
    monkeypatch.setattr(rs_preflight, 'gate', spy)
    store = _Store({'merge': {}})
    asked = []

    def ask(section, key, cli_value, fallback):
        asked.append(key)
        return 'true' if key == 'auto_model' else (
            cli_value if cli_value is not None else fallback)

    store.ask = ask
    monkeypatch.setattr(merge_zones, 'SettingsStore', lambda: store)
    monkeypatch.setattr(sys, 'argv', ['merge_zones.py'])
    assert merge_zones.main() == rs_preflight.EXIT_BLOCKED
    assert [c['workflow'] for c in spy.calls] == [
        'MergeZoneComponents.bat', 'GenerateModel.bat']
    assert asked[-1] == 'auto_model', \
        f'the model gate must follow the auto_model answer at once: {asked}'


def test_merge_zones_does_not_gate_the_model_stage_it_will_not_run(
        tmp_path, monkeypatch, no_realityscan):
    spy = GateSpy()
    monkeypatch.setattr(rs_preflight, 'gate', spy)
    store = _Store()

    def ask(section, key, cli_value, fallback):
        if key == 'ladder':             # the first prompt after auto_model
            raise _Stop
        return cli_value if cli_value is not None else fallback

    store.ask = ask
    monkeypatch.setattr(merge_zones, 'SettingsStore', lambda: store)
    monkeypatch.setattr(sys, 'argv', ['merge_zones.py'])
    with pytest.raises(_Stop):
        merge_zones.main()
    assert [c['workflow'] for c in spy.calls] == ['MergeZoneComponents.bat']


# ------------------------------------------- a refusal at launch, mid-run

@pytest.mark.parametrize('module', DRIVER_MODULES,
                         ids=lambda module: module.__name__)
@pytest.mark.parametrize('carried, returned', [
    (rs_preflight.EXIT_BLOCKED, rs_preflight.EXIT_BLOCKED),
    (rs_preflight.EXIT_ABSENT, rs_preflight.EXIT_ABSENT),
    (rs_preflight.EXIT_USAGE, rs_preflight.EXIT_USAGE),
    (0, rs_preflight.EXIT_BLOCKED),
])
def test_a_refusal_from_anywhere_in_the_run_is_an_exit_code(
        module, carried, returned, monkeypatch, caplog):
    """run_batch_script / run_attach_script raise PreflightError instead
    of returning a failed WorkflowResult, because a failed result is
    something these drivers record and walk past. So main() must turn one
    raised ANYWHERE below it into the gate's code - and a refusal that
    carries 0 must still not exit 0."""
    def refused():
        raise _refusal(carried)

    monkeypatch.setattr(module, 'drive', refused)
    with caplog.at_level(logging.ERROR):
        assert module.main() == returned
    assert MARKER in caplog.text and REASON in caplog.text


def test_a_refusal_without_a_report_still_says_why(monkeypatch, caplog):
    """PreflightUsageError (RS_PREFLIGHT_REPAIR=hybird) has no report."""
    def refused():
        raise rs_preflight.PreflightUsageError(f'{REASON}: not a policy')

    monkeypatch.setattr(finish_model, 'drive', refused)
    with caplog.at_level(logging.ERROR):
        assert finish_model.main() == rs_preflight.EXIT_USAGE
    assert REASON in caplog.text


def test_finish_model_reports_a_pin_the_launcher_could_not_apply(
        tmp_path, monkeypatch, caplog):
    """In attach mode the launcher delegates the app-global pins itself
    and raises PreflightError when the instance does not take one - with
    the report of the gate that PASSED. The reason is in the exception's
    message only; logging the report alone would print 'Result: OK' above
    exit code 2."""
    def refuse_at_launch(self, *args, **kwargs):
        raise rs_preflight.PreflightError(
            f'{REASON}: could not apply the app-global pin', _report(
                ['ModelToFinal.bat'], 'attach', blocked=False))

    monkeypatch.setattr(RealityScanCLI, 'run_attach_script', refuse_at_launch)
    monkeypatch.setattr(finish_model, 'SettingsStore', _Store)
    monkeypatch.setattr(finish_model, 'realityscan_env', lambda store: {})
    _scratch_env(monkeypatch, 'RS_PROJECT_CRS', 'RS_ALLOW_UNPINNED_CRS')
    monkeypatch.setattr(sys, 'argv', [
        'finish_model.py', '--outdir', str(tmp_path / 'final')])
    with caplog.at_level(logging.ERROR):
        assert finish_model.main() == rs_preflight.EXIT_BLOCKED
    assert REASON in caplog.text
    assert 'Traceback' not in caplog.text


def test_run_models_stops_on_a_refused_launch_instead_of_recording_it(
        tmp_path, monkeypatch, caplog):
    """Direct mode records every outcome in models_report.json. A refused
    launch is not an outcome of the model: nothing ran."""
    project = tmp_path / 'scene' / 'Assembly.rsproj'
    project.parent.mkdir()
    project.write_bytes(b'p')
    _models(monkeypatch)
    monkeypatch.setattr(run_models, 'SettingsStore', _Store)
    monkeypatch.setattr(run_models, 'realityscan_env', lambda store: {})
    monkeypatch.setattr(run_models.shutil, 'disk_usage',
                        lambda path: types.SimpleNamespace(free=10 ** 13))
    _scratch_env(monkeypatch, 'RS_INSTANCE', 'RS_CACHE_DIR')
    monkeypatch.setenv('RS_INSTANCE', 'PREFLIGHTTEST')
    monkeypatch.setenv('RS_CACHE_DIR', str(tmp_path / 'cache'))

    def refuse_at_launch(self, *args, **kwargs):
        raise _refusal()

    monkeypatch.setattr(RealityScanCLI, 'run_batch_script', refuse_at_launch)
    monkeypatch.setattr(sys, 'argv',
                        ['run_models.py', '--project', str(project)])
    with caplog.at_level(logging.ERROR):
        assert run_models.main() == rs_preflight.EXIT_BLOCKED
    assert MARKER in caplog.text
    assert not (project.parent / 'models_report.json').exists()


# ---------------------------------------------------------------------------
# The real gate, end to end (scratch Metadata, empty registry, no repair)
# ---------------------------------------------------------------------------

@pytest.fixture
def real_gate_without_realityscan(tmp_path, monkeypatch, preflight_on):
    """The un-bypassed gate on a machine that has no RealityScan: nothing
    of this box is read (no registry, no install, not the repo Metadata)
    and nothing can be repaired."""
    metadata = tmp_path / 'Metadata'
    metadata.mkdir()
    monkeypatch.setenv('RS_PREFLIGHT_REPAIR', 'refuse')
    monkeypatch.setattr(rs_preflight, 'METADATA_DIR', str(metadata))
    monkeypatch.setattr(rs_preflight, 'read_workspace_value',
                        lambda name: None)
    monkeypatch.setattr(rs_preflight, '_configured_executable', lambda: None)
    monkeypatch.setattr(cli_mod, 'EXECUTABLE_CANDIDATES', [])
    rs_preflight.clear_cache()
    yield
    rs_preflight.clear_cache()


def test_finish_model_exits_3_when_realityscan_is_absent(
        tmp_path, monkeypatch, caplog, no_realityscan,
        real_gate_without_realityscan):
    """No double between the driver and the gate: the real PreflightError,
    the real report text, the real exit code."""
    monkeypatch.setattr(finish_model, 'SettingsStore', _UntouchedStore)
    _scratch_env(monkeypatch, 'RS_PROJECT_CRS', 'RS_ALLOW_UNPINNED_CRS')
    monkeypatch.setattr(sys, 'argv', [
        'finish_model.py', '--outdir', str(tmp_path / 'final')])
    with caplog.at_level(logging.ERROR):
        assert finish_model.main() == rs_preflight.EXIT_ABSENT
    assert 'realityscan' in caplog.text.lower()
    assert 'REALITYSCAN ABSENT' in caplog.text, \
        'the report text (its Result line) must be in the log'
    assert 'RS_EXECUTABLE' in caplog.text, 'the remedy must be in the log'
    assert 'Traceback' not in caplog.text


def test_the_alignment_module_refuses_for_real_when_realityscan_is_absent(
        tmp_path, monkeypatch, real_gate_without_realityscan):
    module = _alignment(tmp_path, monkeypatch, executable=None)
    with pytest.raises(rs_preflight.PreflightError) as refused:
        module.preflight()
    assert refused.value.exit_code == rs_preflight.EXIT_ABSENT
    assert refused.value.report.absent


# ---------------------------------------------------------------------------
# RSModule.preflight and main.py
# ---------------------------------------------------------------------------

class _Plain(RSModule):
    """A module that never heard of the hook."""

    def run(self):
        return {'Success': True}


def test_the_default_preflight_is_a_no_op(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError('the default hook asked the gate')

    monkeypatch.setattr(rs_preflight, 'gate', boom)
    module = _Plain('Plain', QUIET)
    assert module.preflight() is None
    assert module.params == {} and module.loading_bars == []


def test_only_the_alignment_module_overrides_the_hook():
    """A module that never runs RealityScan keeps the no-op: gating it
    would refuse an extract-only chain on a box with no RealityScan."""
    from modules.extract_images.extract_images import ExtractImages
    from modules.georeference.georeference_images import GeoreferenceImages
    from modules.image_batcher.batch_directory import BatchDirectory
    from modules.preprocess_images.preprocess_images import PreprocessImages

    for cls in (ExtractImages, GeoreferenceImages, PreprocessImages,
                BatchDirectory):
        assert cls.preflight is RSModule.preflight, cls.__name__
    assert rsi.RealityScanAlignment.preflight is not RSModule.preflight


class _Stage(RSModule):
    """A pipeline module that writes down everything main.py does to it."""

    def __init__(self, name, journal, refuse=None, refuse_at_run=None):
        super().__init__(name, QUIET)
        self.journal = journal
        self.refuse = refuse
        self.refuse_at_run = refuse_at_run

    def preflight(self):
        self.journal.append(('preflight', self.name))
        if self.refuse is not None:
            raise self.refuse

    def validate_parameters(self):
        self.journal.append(('validate', self.name))
        return True, None

    def run(self):
        self.journal.append(('run', self.name))
        if self.refuse_at_run is not None:
            raise self.refuse_at_run
        return {'Success': True}

    def finish(self):
        self.journal.append(('finish', self.name))


def _chain(monkeypatch, tmp_path, stages):
    """main.main() over the given stages, with no prompt and no console."""
    def answered(argv, params, logger):
        params['output_dir'].set_value(str(tmp_path))
        params['continue_automatically'].set_value(True)

    monkeypatch.setattr(pipeline, 'initialize_modules',
                        lambda logger: {s.name: s for s in stages})
    monkeypatch.setattr(pipeline, 'parse_arguments', answered)
    return lambda: pipeline.main(['main.py'])


def test_main_asks_every_module_before_the_first_one_runs(tmp_path,
                                                          monkeypatch):
    journal = []
    stages = [_Stage(name, journal) for name in ('extract', 'batch', 'align')]
    _chain(monkeypatch, tmp_path, stages)()
    assert journal[:3] == [('preflight', 'extract'), ('preflight', 'batch'),
                           ('preflight', 'align')]
    assert journal[3:] == [
        (step, name) for name in ('extract', 'batch', 'align')
        for step in ('validate', 'run', 'finish')]


def test_main_runs_a_module_that_keeps_the_default_hook(tmp_path,
                                                        monkeypatch):
    journal = []
    plain = _Plain('plain', QUIET)
    monkeypatch.setattr(plain, 'finish', lambda: journal.append('finished'))
    _chain(monkeypatch, tmp_path, [plain, _Stage('align', journal)])()
    assert journal == [('preflight', 'align'), 'finished',
                       ('validate', 'align'), ('run', 'align'),
                       ('finish', 'align')]


@pytest.mark.parametrize('exit_code', [rs_preflight.EXIT_BLOCKED,
                                       rs_preflight.EXIT_ABSENT,
                                       rs_preflight.EXIT_USAGE])
def test_main_runs_nothing_when_one_module_refuses(exit_code, tmp_path,
                                                   monkeypatch, caplog):
    """The align stage is LAST and refuses: the four stages before it must
    not have run - that is the whole point of asking first."""
    journal = []
    stages = [_Stage('extract', journal), _Stage('batch', journal),
              _Stage('align', journal, refuse=_refusal(exit_code))]
    with caplog.at_level(logging.ERROR):
        with pytest.raises(SystemExit) as stopped:
            _chain(monkeypatch, tmp_path, stages)()
    assert stopped.value.code == exit_code
    assert journal == [('preflight', 'extract'), ('preflight', 'batch'),
                       ('preflight', 'align')]
    assert MARKER in caplog.text and REASON in caplog.text
    assert 'No module was started' in caplog.text
    assert 'align' in caplog.text


def test_main_still_asks_the_modules_after_a_refusal(tmp_path, monkeypatch,
                                                     caplog):
    """One pass shows everything that has to be fixed; the exit code is
    the first refusal's."""
    journal = []
    stages = [_Stage('a', journal, refuse=_refusal(rs_preflight.EXIT_ABSENT)),
              _Stage('b', journal, refuse=_refusal(rs_preflight.EXIT_BLOCKED)),
              _Stage('c', journal)]
    with caplog.at_level(logging.ERROR):
        with pytest.raises(SystemExit) as stopped:
            _chain(monkeypatch, tmp_path, stages)()
    assert stopped.value.code == rs_preflight.EXIT_ABSENT
    assert journal == [('preflight', 'a'), ('preflight', 'b'),
                       ('preflight', 'c')]
    assert '2 of 3 enabled module(s) refused' in caplog.text


def test_main_never_exits_0_on_a_refusal(tmp_path, monkeypatch):
    journal = []
    stages = [_Stage('align', journal, refuse=_refusal(0))]
    with pytest.raises(SystemExit) as stopped:
        _chain(monkeypatch, tmp_path, stages)()
    assert stopped.value.code == rs_preflight.EXIT_BLOCKED
    assert ('run', 'align') not in journal


def test_main_does_not_swallow_another_error_from_the_hook(tmp_path,
                                                           monkeypatch):
    """Only a PreflightError is a refusal. Anything else out of a hook is
    a bug in it, and must not be reported as 'blocked' or walked past."""
    journal = []
    stages = [_Stage('align', journal, refuse=KeyError('rs_flight_log'))]
    with pytest.raises(KeyError):
        _chain(monkeypatch, tmp_path, stages)()
    assert ('run', 'align') not in journal


def test_main_reports_a_refusal_at_launch_with_the_gates_exit_code(
        tmp_path, monkeypatch, caplog):
    """The launcher gates again at every launch, hours after the hooks. A
    refusal there used to be a traceback out of main.py."""
    journal = []
    stages = [_Stage('extract', journal),
              _Stage('align', journal, refuse_at_run=_refusal()),
              _Stage('later', journal)]
    with caplog.at_level(logging.ERROR):
        with pytest.raises(SystemExit) as stopped:
            _chain(monkeypatch, tmp_path, stages)()
    assert stopped.value.code == rs_preflight.EXIT_BLOCKED
    assert ('finish', 'extract') in journal
    assert journal[-1] == ('run', 'align')
    assert MARKER in caplog.text and REASON in caplog.text
    assert 'stopping the pipeline' in caplog.text


# ---------------------------------------------------------------------------
# The alignment module: its gate asks about what its run path will pass
# ---------------------------------------------------------------------------

def _param(name, value):
    param = Parameter(name, None, name,
                      type(value) if value is not None else str, None,
                      prompt_user=False)
    param.set_value(value)
    return param


def _alignment(tmp_path, monkeypatch, params=None, executable='stub'):
    """RealityScanAlignment over a launcher that resolves a stub exe in
    tmp_path (or none), and never rs_settings.json."""
    data = {}
    if executable is not None:
        exe = tmp_path / 'install' / 'RealityScan.exe'
        exe.parent.mkdir(exist_ok=True)
        exe.write_text('stub', encoding='ascii')
        data = {'realityscan': {'executable': str(exe)}}
    else:
        monkeypatch.setattr(cli_mod, 'EXECUTABLE_CANDIDATES', [])
    monkeypatch.setattr(
        rsi, 'RealityScanCLI',
        lambda logger: RealityScanCLI(logger, _Store(data), 'PREFLIGHTTEST'))
    module = rsi.RealityScanAlignment(QUIET)
    module.params = params or {}
    monkeypatch.setattr(module, '_initialize_loading_bar',
                        lambda *args, **kwargs: None)
    monkeypatch.setattr(module, '_update_loading_bar',
                        lambda *args, **kwargs: None)
    return module


def test_alignment_preflight_gates_the_default_align_scope(tmp_path,
                                                           monkeypatch):
    """No override, no explicit flight-log params: the canonical alignment
    and registration-export files, and BOTH flight-log templates - which
    one a zone gets is decided by its log's name, and at preflight time a
    chained run has no zone folders yet."""
    spy = GateSpy()
    monkeypatch.setattr(rs_preflight, 'gate', spy)
    module = _alignment(tmp_path, monkeypatch)
    module.preflight()

    assert len(spy.calls) == 1
    call = spy.calls[0]
    assert call['workflow'] == 'AlignZone.bat'
    assert call['mode'] == 'boot'
    assert call['params'] == [
        os.path.join(METADATA_DIR, 'AlignmentParams.xml'),
        os.path.join(METADATA_DIR, 'RegistrationExportParams.xml'),
        os.path.join(METADATA_DIR, 'FlightLogParams.xml'),
        os.path.join(METADATA_DIR, 'FlightLogParamsLocal.xml')]
    assert call['exe'] == str(tmp_path / 'install' / 'RealityScan.exe'), \
        'the gate must check the install RealityScanCLI resolved'
    assert call['logger'] is QUIET


def test_alignment_preflight_makes_a_call_the_real_gate_accepts(
        tmp_path, monkeypatch):
    """Through the gate's documented bypass (the suite-wide fixture): a
    keyword the real gate does not have is a TypeError here."""
    real = rs_preflight.gate
    answers = []
    monkeypatch.setattr(rs_preflight, 'gate',
                        lambda *a, **k: answers.append(real(*a, **k)))
    _alignment(tmp_path, monkeypatch).preflight()
    assert len(answers) == 1 and answers[0].bypassed


def test_the_flight_log_candidates_are_every_template_the_rule_can_pick():
    md = os.path.join('some', 'metadata')
    picked = {rsi.flight_log_params_template(md, log) for log in (
        None, 'flight_log_53N_UTM.txt', 'flight_log_run2.txt')}
    assert set(rsi.flight_log_params_candidates(md)) == picked
    explicit = os.path.join('campaign', 'Mine.xml')
    assert rsi.flight_log_params_candidates(md, explicit) == [explicit]
    assert rsi.flight_log_params_template(md, 'x_53N_UTM.txt', explicit) \
        == explicit


def test_alignment_preflight_leaves_an_absent_executable_to_the_gate(
        tmp_path, monkeypatch):
    """find_executable raising here would be a traceback out of main.py.
    The gate has the answer for that case: exit code 3 and the remedy."""
    spy = GateSpy()
    monkeypatch.setattr(rs_preflight, 'gate', spy)
    module = _alignment(tmp_path, monkeypatch, executable=None)
    module.preflight()
    assert spy.calls[0]['exe'] is None


def test_alignment_preflight_does_not_swallow_the_refusal(tmp_path,
                                                          monkeypatch):
    refusal = _refusal()
    monkeypatch.setattr(rs_preflight, 'gate', GateSpy(refuse=refusal))
    module = _alignment(tmp_path, monkeypatch)
    with pytest.raises(rs_preflight.PreflightError) as raised:
        module.preflight()
    assert raised.value is refusal


def _format_guards(monkeypatch):
    """The two install-xml guards of the align path, recorded as
    (params file, install directory, repair) - and, under 'install', the
    blanket install_all_managed() the path must no longer make."""
    seen = {}

    def assert_format(params_path, logger=None, install_dir=None,
                      repair=True):
        seen['flight-log'] = (params_path, install_dir, repair)
        return '{GUID}'

    def install_all(install_dir=None, logger=None, replace=()):
        seen['install'] = (None, install_dir, None)
        return {}

    def assert_calibration(params_path, logger=None, install_dir=None,
                           repair=True):
        seen['registration'] = (params_path, install_dir, repair)
        return '{GUID}'

    monkeypatch.setattr(flightlog_format, 'assert_format_installed',
                        assert_format)
    monkeypatch.setattr(flightlog_format, 'install_all_managed', install_all)
    monkeypatch.setattr(flightlog_format,
                        'assert_calibration_format_installed',
                        assert_calibration)
    return seen


def test_alignment_preflight_scopes_what_the_run_path_passes(tmp_path,
                                                             monkeypatch):
    """The decisive test. With every override in force - RS_ALIGN_SCRIPT,
    RS_ALIGN_PARAMS, RS_REGISTRATION_PARAMS and an explicit
    rs_flight_log_params - what preflight() hands the gate is compared
    with what run() hands the launcher, the fingerprint and the format
    guards. A preflight that resolved an override its own way would
    verify the canonical AlignmentParams.xml while the run applied the
    variant."""
    align = tmp_path / 'campaign' / 'MyAlignmentParams.xml'
    registration = tmp_path / 'campaign' / 'MyRegistrationExport.xml'
    flight = tmp_path / 'campaign' / 'MyFlightLogParams.xml'
    align.parent.mkdir()
    align.write_text('<Configuration/>', encoding='utf-8')
    registration.write_text('<Configuration/>', encoding='utf-8')
    with open(os.path.join(METADATA_DIR, 'FlightLogParamsLocal.xml'),
              encoding='utf-8') as template:
        flight.write_text(template.read(), encoding='utf-8')
    # A variant align script with no rs_preflight.WORKFLOWS row of its own
    # (scoped as AlignZone.bat). CalibCellAlign.bat played this part until
    # it was archived, 2026-10-04; it had a row then.
    monkeypatch.setenv('RS_ALIGN_SCRIPT', 'MyAlignCell.bat')
    monkeypatch.setenv('RS_ALIGN_PARAMS', str(align))
    monkeypatch.setenv('RS_REGISTRATION_PARAMS', str(registration))
    _scratch_env(monkeypatch, 'RS_PRIOR_GROUPS_FILE', 'RS_PROJECTS_DIR',
                 'RS_PROJECT_CRS')

    images = tmp_path / 'my_images'
    (images / 'port').mkdir(parents=True)
    (images / 'port' / 'a.jpg').write_bytes(b'j')
    log = tmp_path / 'flight_log.txt'       # untagged: the local frame
    log.write_text('filename;X;Y;Alt\n', encoding='utf-8')
    params = {
        'output_dir': _param('output_dir', str(tmp_path / 'ws')),
        'rs_input_image_dir': _param('rs_input_image_dir', str(images)),
        'rs_flight_log_path': _param('rs_flight_log_path', str(log)),
        'rs_flight_log_params': _param('rs_flight_log_params', str(flight)),
        'rs_display_output': _param('rs_display_output', False),
        'rs_model_generate': _param('rs_model_generate', False),
        'rs_model_cull_poly': _param('rs_model_cull_poly', False),
        'rs_model_texture': _param('rs_model_texture', False),
        'rs_model_simplify': _param('rs_model_simplify', False),
        'rs_project_label': _param('rs_project_label', ''),
    }
    spy = GateSpy()
    monkeypatch.setattr(rs_preflight, 'gate', spy)
    module = _alignment(tmp_path, monkeypatch, params)
    module.preflight()
    gated = spy.calls[0]

    guards = _format_guards(monkeypatch)
    fingerprinted = []
    real_fingerprint = rsi.align_fingerprint.build_fingerprint

    def fingerprint(flight_log, flight_log_params, align_settings_xml,
                    *args, **kwargs):
        fingerprinted.append(align_settings_xml)
        return real_fingerprint(flight_log, flight_log_params,
                                align_settings_xml, *args, **kwargs)

    monkeypatch.setattr(rsi.align_fingerprint, 'build_fingerprint',
                        fingerprint)
    launched = []

    def launch(script, args, log_dir, display_output=False, **kwargs):
        launched.append((script, list(args)))
        return WorkflowResult(False, 1, None, 'stop here', [], 0.0)

    monkeypatch.setattr(module.cli, 'run_batch_script', launch)
    module.run()

    assert len(launched) == 1, 'the zone never reached the launcher'
    script, args = launched[0]
    assert gated['workflow'] == script == 'MyAlignCell.bat'
    assert gated['params'] == [str(align), str(registration), str(flight)]
    assert fingerprinted == [gated['params'][0]]
    assert guards['registration'][0] == gated['params'][1]
    assert guards['flight-log'][0] == gated['params'][2] == args[3]

    scope = rs_preflight.resolve_scope(gated['workflow'], gated['params'],
                                       METADATA_DIR, os.environ)
    in_scope = [os.path.basename(f.path) for f in scope.files]
    assert sorted(in_scope) == ['MyAlignmentParams.xml',
                                'MyFlightLogParams.xml',
                                'MyRegistrationExport.xml']
    assert scope.unknown == ()


def test_a_missing_explicit_flight_log_params_falls_back_in_both_places(
        tmp_path, monkeypatch):
    """run() falls back to the per-zone template when rs_flight_log_params
    names nothing; the preflight must gate that fallback, not the absent
    file (which would block a run that does not use it)."""
    spy = GateSpy()
    monkeypatch.setattr(rs_preflight, 'gate', spy)
    module = _alignment(tmp_path, monkeypatch, {
        'rs_flight_log_params': _param('rs_flight_log_params',
                                       str(tmp_path / 'absent.xml'))})
    assert module.explicit_flight_log_params() is None
    module.preflight()
    assert spy.calls[0]['params'][2:] == rsi.flight_log_params_candidates(
        METADATA_DIR)
    source = open(rsi.__file__, encoding='utf-8').read()
    run_body = source[source.index('    def run(self):'):]
    assert 'explicit_flp = self.explicit_flight_log_params()' in run_body


def _align_one_zone(tmp_path, module, monkeypatch):
    """One UTM zone through __align_zone, up to a launcher that refuses;
    returns how many times the launcher was reached."""
    launched = []

    def launch(*args, **kwargs):
        launched.append(args)
        return WorkflowResult(False, 1, None, 'x', [], 0.0)

    monkeypatch.setattr(module.cli, 'run_batch_script', launch)
    _scratch_env(monkeypatch, 'RS_PRIOR_GROUPS_FILE', 'RS_PROJECT_CRS')
    images = tmp_path / 'images'
    images.mkdir()
    (images / 'a.jpg').write_bytes(b'j')
    log = tmp_path / 'flight_log_53N_UTM.txt'
    log.write_text('filename;X;Y;Alt\n', encoding='utf-8')
    module._RealityScanAlignment__align_zone(
        str(images), str(tmp_path / 'ws' / 'aligned_components' / 'zone_1'),
        'zone_1', str(log), os.path.join(METADATA_DIR, 'FlightLogParams.xml'))
    return len(launched)


def test_the_format_guards_check_the_install_of_the_resolved_executable(
        tmp_path, monkeypatch):
    """RealityScan resolves format GUIDs against the xml files BESIDE THE
    EXE IT RUNS. The guards used to pass no directory, so with the
    executable set in rs_settings.json or RS_EXECUTABLE they verified - and
    repaired - the first standard install location instead: another
    install's copy, or 'could not find' for one that is there."""
    guards = _format_guards(monkeypatch)
    module = _alignment(tmp_path, monkeypatch)

    assert _align_one_zone(tmp_path, module, monkeypatch) == 1

    install = str(tmp_path / 'install')
    assert sorted(guards) == ['flight-log', 'registration'], (
        'the align path made the blanket install_all_managed() call again')
    assert {directory for _path, directory, _repair in guards.values()} \
        == {install}


@pytest.mark.parametrize('policy, repairs', [
    (None, True), ('auto', True), ('hybrid', True), ('refuse', False)])
def test_the_format_guards_repair_only_what_the_policy_allows(
        tmp_path, monkeypatch, policy, repairs):
    """Under RS_PREFLIGHT_REPAIR=refuse the gate changes nothing and names
    the command instead. The align path's own guards run after it and
    self-heal by default: they spliced the install xml, with a .bak,
    behind a policy that had just refused to."""
    if policy:
        monkeypatch.setenv('RS_PREFLIGHT_REPAIR', policy)
    guards = _format_guards(monkeypatch)
    module = _alignment(tmp_path, monkeypatch)

    assert _align_one_zone(tmp_path, module, monkeypatch) == 1

    assert {name: repair for name, (_path, _directory, repair)
            in guards.items()} == {'flight-log': repairs,
                                   'registration': repairs}


def test_a_repair_policy_that_is_not_one_stops_the_zone_before_it_moves(
        tmp_path, monkeypatch):
    """Never a silent default (RS_PREFLIGHT_REPAIR=hybird read as auto
    would repair behind a policy the operator had just asked for) - and
    refused BEFORE the previous output is renamed aside."""
    monkeypatch.setenv('RS_PREFLIGHT_REPAIR', 'hybird')
    _format_guards(monkeypatch)
    module = _alignment(tmp_path, monkeypatch)
    previous = tmp_path / 'ws' / 'aligned_components' / 'zone_1'
    previous.mkdir(parents=True)
    (previous / 'zone_1.rsproj').write_bytes(b'project')

    with pytest.raises(rs_preflight.PreflightUsageError, match='hybird'):
        _align_one_zone(tmp_path, module, monkeypatch)

    assert (previous / 'zone_1.rsproj').read_bytes() == b'project'
    assert not (tmp_path / 'ws' / 'superseded').exists()


def test_the_align_path_writes_no_format_the_run_does_not_name(
        tmp_path, monkeypatch):
    """The gate passes an align whose install lacks a repo format the run
    never names - a warning, because that install (Program Files) cannot
    be written by this account and the run does not need the format. The
    align path then called install_all_managed() for EVERY repo format,
    which raised 'No permission to write' for each zone in turn, after the
    zone's previous output had been moved aside. The REAL guards here,
    against a scratch install that refuses every write."""
    install = tmp_path / 'install'
    install.mkdir()
    for name, repo_copy in flightlog_format.MANAGED_FILES:
        with open(repo_copy, 'rb') as shipped:
            (install / name).write_bytes(shipped.read())
    named = flightlog_format.configured_guid(
        rsi.registration_export_params(),
        flightlog_format.CALIBRATION_EXPORT_FORMAT_KEY).upper()
    calibration = install / 'calibration.xml'
    (unnamed,) = sorted(flightlog_format.defined_guids(str(calibration))
                        - {named})
    text = calibration.read_text(encoding='utf-8')
    start = text.index('<format id="' + unnamed)
    end = text.index('</format>', start) + len('</format>')
    calibration.write_text(text[:start] + text[end:], encoding='utf-8')
    before = {path.name: path.read_bytes() for path in install.iterdir()}
    assert flightlog_format.missing_formats(
        'calibration.xml', install_dir=str(install)) == [unnamed]

    def refused(*args, **kwargs):
        raise flightlog_format.FlightLogFormatError(
            'No permission to write (the test install refuses every write)')

    monkeypatch.setattr(flightlog_format, '_write_installed', refused)
    monkeypatch.setattr(flightlog_format, '_backup_once', refused)
    module = _alignment(tmp_path, monkeypatch)

    assert _align_one_zone(tmp_path, module, monkeypatch) == 1, (
        'the zone never reached the launcher')

    assert {path.name: path.read_bytes() for path in install.iterdir()} \
        == dict(before, **{'RealityScan.exe': b'stub'})


def _two_zones(tmp_path, monkeypatch):
    """A batched root of two zones (no flight logs) and the params of an
    align-only run over it; zones align in name order."""
    _format_guards(monkeypatch)
    _scratch_env(monkeypatch, 'RS_PRIOR_GROUPS_FILE', 'RS_PROJECTS_DIR')
    batched = tmp_path / 'batched_images_by_zone'
    for zone in ('zone_1', 'zone_2'):
        (batched / zone / 'port').mkdir(parents=True)
        (batched / zone / 'port' / f'{zone}.jpg').write_bytes(b'j')
    return {
        'output_dir': _param('output_dir', str(tmp_path)),
        'rs_input_image_dir': _param('rs_input_image_dir', str(batched)),
        'rs_display_output': _param('rs_display_output', False),
        'rs_model_generate': _param('rs_model_generate', False),
        'rs_model_cull_poly': _param('rs_model_cull_poly', False),
        'rs_model_texture': _param('rs_model_texture', False),
        'rs_model_simplify': _param('rs_model_simplify', False),
        'rs_project_label': _param('rs_project_label', ''),
    }


def test_a_refusal_at_launch_stops_the_zone_loop(tmp_path, monkeypatch):
    """Tallied as a failed zone, the refusal would be walked past: the
    next zone is refused the same way, but only after __align_zone has
    moved THAT zone's previous exports aside for a run that never
    starts."""
    params = _two_zones(tmp_path, monkeypatch)
    previous = tmp_path / 'aligned_components' / 'zone_2'
    previous.mkdir(parents=True)
    (previous / 'zone_2.rsproj').write_bytes(b'project')
    (previous / 'zone_2_c0.rsalign').write_bytes(b'component')
    module = _alignment(tmp_path, monkeypatch, params)
    launched = []

    def refuse_at_launch(script, args, *rest, **kwargs):
        launched.append(args[4])
        raise _refusal()

    monkeypatch.setattr(module.cli, 'run_batch_script', refuse_at_launch)
    with pytest.raises(rs_preflight.PreflightError):
        module.run()

    assert launched == ['zone_1'], 'zone_2 must not have been attempted'
    assert (previous / 'zone_2.rsproj').read_bytes() == b'project'
    assert (previous / 'zone_2_c0.rsalign').read_bytes() == b'component'
    assert not (tmp_path / 'superseded').exists()


def test_any_other_zone_error_is_still_tallied(tmp_path, monkeypatch):
    """The re-raise is for PreflightError alone: a zone that raises
    anything else must still land in 'Zones Failed' (audit #7)."""
    module = _alignment(tmp_path, monkeypatch,
                        _two_zones(tmp_path, monkeypatch))

    def wedged(*args, **kwargs):
        raise RuntimeError('instance is still running')

    monkeypatch.setattr(module.cli, 'run_batch_script', wedged)
    out = module.run()
    assert out['Zones Failed'] == 2 and out['Success'] is False


if __name__ == '__main__':
    sys.exit(pytest.main([__file__, '-v']))
