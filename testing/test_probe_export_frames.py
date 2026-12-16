#!/usr/bin/env python3
"""The export-frame probe driver and its workflow script, without
RealityScan.

testing/probe_export_frames.py and RS_CLI/Scripts/ProbeExportFrames.bat
exist to produce EVIDENCE: what RealityScan writes for each coordinate
type, where a type 2 export keeps its offset, what a number format does.
Production presets change on what that evidence says (NA167 H2075 went out
in local coordinates, 2026-10-01), so a probe that exports the wrong
matrix, runs under a preset nobody wrote, loses a case to cmd's parsing or
classifies a file it did not read would be worse than no probe. Each of
those is pinned here.

No RealityScan is launched. The driver's launch is tested with
run_batch_script replaced. The workflow script is tested as a BYTE COPY in
tmp_path beside stub SetVariables.bat / startRealityScan.bat, driving a
fake executable (a Python script that records every call) - so the case
list really goes through cmd's `for /f`, and the real script's handling of
a failed case really runs.

Run:  py -3.13 -m pytest testing/test_probe_export_frames.py -q
"""
from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, REPO)

from modules import export_oracle as oracle  # noqa: E402
from modules import rs_preflight  # noqa: E402
from modules.flightlog_format import read_entries  # noqa: E402
from modules.realityscan_interface import (  # noqa: E402
    realityscan_cli as cli_mod)
from testing import probe_export_frames as probe  # noqa: E402

SCRIPTS = os.path.join(REPO, 'modules', 'realityscan_interface', 'RS_CLI',
                       'Scripts')
BAT = os.path.join(SCRIPTS, probe.SCRIPT)

windows_only = pytest.mark.skipif(os.name != 'nt',
                                  reason='runs a .bat under cmd')

# A site shaped like NA167 H2075: UTM 53N, about lon 133.95 / lat 5.68.
SITE = (383800.0, 627500.0, -1100.0)
CRS = 'epsg:32653'
CRS_NAME = 'epsg:32653 - WGS 84 / UTM zone 53N'
IDENTITY = '1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1'
SHIFT = '1 0 0 {} 0 1 0 {} 0 0 1 {} 0 0 0 1'.format(*SITE)
LOCAL_POINTS = [(-1.25, -0.5, 0.125), (2.5, 1.75, -0.75), (0.0, 0.25, 1.5)]
GLOBAL_POINTS = [tuple(v + s for v, s in zip(point, SITE))
                 for point in LOCAL_POINTS]
FBX_STUB = b'Kaydara FBX Binary  \x00' + b'\0' * 64


def cases(second='COMP2', **kwargs):
    kwargs.setdefault('mesh_suffix', 'Mesh')
    kwargs.setdefault('cloud_suffix', 'Cloud')
    return probe.build_cases('COMP', second, **kwargs)


def entries_of(case, bases=None):
    return probe.effective_entries(probe.read_base(case.fmt, bases),
                                   case.overrides)


def exports(found):
    return [case for case in found if case.kind != probe.COLOR]


# ------------------------------------------------------------- the matrix

def test_question_a_is_every_type_rotation_and_format_once():
    """Types 0, 1, 2 x two rotations x OBJ, FBX, PLY, LAS: the 24 exports
    question (a) is, each as ONE file so its box is one box."""
    seen = {}
    for case in exports(cases()):
        named = entries_of(case)
        if 'a' not in case.questions or case.case_id.endswith('verbatim'):
            continue
        rotation = tuple(float(named[key]) for key in probe.ROTATION_KEYS)
        key = (case.fmt, named[probe.TYPE_KEY], rotation)
        assert key not in seen, f'{case.case_id} repeats {seen[key]}'
        seen[key] = case.case_id
        assert named[probe.TRANSFORM_PRESET_KEY] == 'Custom'
        assert oracle.as_bool(named[probe.PARTS_KEY]) is False
        assert case.component == 'COMP'
    assert set(seen) == {(fmt, cs_type, rotation)
                         for fmt in ('obj', 'fbx', 'ply', 'las')
                         for cs_type in ('0', '1', '2')
                         for rotation in ((0.0, 0.0, 0.0),
                                          (-90.0, -90.0, 0.0))}


def test_meshes_and_clouds_come_from_the_models_named_for_them():
    for case in exports(cases(parts_suffix='Parts')):
        if 'd' in case.questions or case.case_id == 'b_obj_t2_parts_whole':
            assert case.model == 'COMP_Parts'
        elif case.fmt in probe.CLOUD_FORMATS:
            assert (case.kind, case.model) == (probe.CLOUD, 'COMP_Cloud')
        elif case.component == 'COMP':
            assert (case.kind, case.model) == (probe.MESH, 'COMP_Mesh')


def test_the_by_parts_model_is_also_exported_as_one_file():
    """The parts are compared with the same model written whole. With the
    default parts model that is the (a) export; with another model it is
    one more export, and never two."""
    by_id = {case.case_id: case for case in cases()}
    assert 'b_obj_t2_parts_whole' not in by_id
    by_id = {case.case_id: case for case in cases(parts_suffix='Parts')}
    whole, parts = by_id['b_obj_t2_parts_whole'], by_id['d_obj_parts_t2']
    assert whole.model == parts.model == 'COMP_Parts'
    differing = {key for key, value in entries_of(whole).items()
                 if value != entries_of(parts)[key]}
    assert differing == {probe.PARTS_KEY}


def test_question_c_is_four_number_formats_at_type_1_and_type_2():
    seen = set()
    for case in exports(cases()):
        if 'c' not in case.questions:
            continue
        named = entries_of(case)
        assert case.fmt == 'obj'
        assert [float(named[k]) for k in probe.ROTATION_KEYS] == [0.0] * 3
        assert oracle.as_bool(named[probe.PARTS_KEY]) is False
        seen.add((named[probe.TYPE_KEY], named[probe.NUMBER_KEY]))
    assert seen == {(cs_type, number) for cs_type in ('1', '2')
                    for number in ('2', '3', '5', '6')}


def test_question_d_is_an_obj_and_an_fbx_by_parts_at_type_2():
    found = [case for case in cases() if 'd' in case.questions]
    assert sorted(case.fmt for case in found) == ['fbx', 'obj']
    for case in found:
        named = entries_of(case)
        assert oracle.as_bool(named[probe.PARTS_KEY]) is True
        assert named[probe.TYPE_KEY] == '2'
        assert [float(named[k]) for k in probe.ROTATION_KEYS] == [0.0] * 3


def test_question_e_switches_each_layer_on_alone_and_off_alone():
    """One layer on at a time names its LayerN code outright; one off at
    a time shows the switch is honoured. Six combinations, type 2."""
    seen = set()
    for case in cases():
        if 'e' not in case.questions:
            continue
        named = entries_of(case)
        assert named[probe.TYPE_KEY] == '2'
        on = tuple(oracle.as_bool(named[probe.LAYER_KEYS[name]])
                   for name in ('colour', 'normal', 'unwrap'))
        assert on not in seen
        seen.add(on)
        if on[1]:
            # A layer switched on names its own image format: a params
            # file governs only the keys it names.
            for key, value in probe.NORMAL_FORMAT:
                assert named[key] == value
    assert seen == {(True, False, False), (False, True, False),
                    (False, False, True), (False, True, True),
                    (True, False, True), (True, True, False)}


def test_question_b_compares_mesh_cloud_parts_and_a_second_component():
    found = {case.case_id: case for case in cases() if 'b' in case.questions}
    assert {(c.fmt, c.component) for c in found.values()} == {
        ('obj', 'COMP'), ('fbx', 'COMP'), ('ply', 'COMP'), ('las', 'COMP'),
        ('obj', 'COMP2')}
    for case in found.values():
        assert entries_of(case)[probe.TYPE_KEY] == '2'
    assert found['b_obj_t2_second'].model == 'COMP2_Mesh'
    assert not [c for c in cases(second=None) if c.component != 'COMP']
    # The same component twice would merge into one export and compare an
    # offset with itself.
    with pytest.raises(probe.ProbeError, match='the component itself'):
        cases(second='COMP')


def test_no_export_is_made_twice():
    """Two cases that set the same values on the same model would have
    RealityScan write the same files twice and call it two answers."""
    found = exports(cases())
    assert len({case.case_id for case in found}) == len(found)
    named = [entries_of(case) for case in found]
    for index, case in enumerate(found):
        for other in range(index):
            if (found[other].fmt, found[other].model) != (case.fmt,
                                                          case.model):
                continue
            assert not probe._same_entries(named[other], named[index]), \
                f'{case.case_id} repeats {found[other].case_id}'


def test_a_repeat_gives_its_question_to_the_case_already_there(tmp_path):
    """The OBJ base carries number format 2 and (colour, unwrap) layers, so
    the (a) case at type 2 IS the number-format-2 case and the
    normal-off case. That is decided by reading the base, not by knowing
    it: with a base at 6, format 6 merges and 2 becomes its own case."""
    by_id = {case.case_id: case for case in cases()}
    assert by_id['a_obj_t2_r0'].questions == ('a', 'b', 'c', 'e')
    assert by_id['a_obj_t1_r0'].questions == ('a', 'c')
    assert 'c_obj_t2_nf2' not in by_id and 'e_obj_layers_cu' not in by_id

    other = tmp_path / 'export_OBJ.xml'
    text = Path(probe.BASES['obj']).read_text(encoding='utf-8')
    other.write_text(text.replace(
        f'key="{probe.NUMBER_KEY}" value="2"',
        f'key="{probe.NUMBER_KEY}" value="6"'), encoding='utf-8')
    by_id = {case.case_id: case
             for case in cases(bases=dict(probe.BASES, obj=str(other)))}
    assert 'c' in by_id['a_obj_t2_r0'].questions
    assert 'c_obj_t2_nf6' not in by_id
    assert by_id['c_obj_t2_nf2'].questions == ('c',)


def test_vertex_colours_run_once_and_before_the_dense_exports():
    found = cases()
    colour = [i for i, case in enumerate(found) if case.kind == probe.COLOR]
    clouds = [i for i, case in enumerate(found) if case.kind == probe.CLOUD]
    assert len(colour) == 1 and colour[0] < min(clouds)
    assert found[colour[0]].model == 'COMP_Cloud'
    assert not [case for case in cases(vertex_colors=False)
                if case.kind == probe.COLOR]


def test_the_probe_names_the_keys_the_oracle_compares():
    assert probe.TYPE_KEY == rs_preflight.EXPORT_TYPE_KEY == oracle.TYPE_KEY
    assert set(probe.LAYER_KEYS.values()) == set(oracle.LAYER_KEYS.values())
    assert os.path.isfile(os.path.join(REPO, oracle.PROBE)), \
        'export_oracle tells the operator to run a file that is not there'


# -------------------------------------------------------- scratch presets

@pytest.fixture
def prepared(tmp_path):
    """A probe directory prepared for the whole matrix, nothing run."""
    project = tmp_path / 'proj' / 'P.rsproj'
    project.parent.mkdir()
    project.write_text('project', encoding='ascii')
    out = tmp_path / 'probe'
    found = cases()
    plan = probe.prepare(str(out), str(project), found, crs=CRS,
                         flight_log=None, instance='RSTEST', dry_run=True)
    return out, found, plan


def test_scratch_presets_differ_from_their_base_only_in_the_overrides(
        prepared):
    out, found, _plan = prepared
    for case in exports(found):
        base_path = probe.BASES[case.fmt]
        base = read_entries(base_path)
        written = read_entries(probe.preset_path(str(out), case))
        changed = dict(case.overrides)
        assert set(base) <= set(written), \
            f'{case.case_id} drops a key of its base'
        assert set(written) - set(base) <= set(changed)
        for key, value in written.items():
            assert value == changed.get(key, base.get(key)), (case.case_id,
                                                              key)
        # And at the text level: every line of the base is still there
        # unless it is the line of an overridden key.
        with open(base_path, encoding='utf-8', newline='') as handle:
            base_lines = handle.read().split('\r\n')
        with open(probe.preset_path(str(out), case), encoding='utf-8',
                  newline='') as handle:
            text = handle.read()
        assert '\n' not in text.replace('\r\n', ''), 'line endings changed'
        kept = set(text.split('\r\n'))
        for line in base_lines:
            if line not in kept:
                key = re.search(r'key="([^"]*)"', line).group(1)
                assert key in changed, (case.case_id, line)


def test_the_verbatim_case_is_its_base_byte_for_byte(prepared):
    out, found, _plan = prepared
    case = next(c for c in found if c.case_id == 'a_obj_gui_verbatim')
    assert case.overrides == ()
    with open(probe.BASES['obj'], 'rb') as handle:
        base = handle.read()
    with open(probe.preset_path(str(out), case), 'rb') as handle:
        assert handle.read() == base


def test_scratch_presets_go_to_the_probe_directory_never_to_metadata(
        prepared):
    out, found, plan = prepared
    before = set(os.listdir(cli_mod.METADATA_DIR))
    for case in plan['cases']:
        if case['preset']:
            assert Path(case['preset']).parent == out / probe.PRESET_DIR
            assert os.path.isfile(case['preset'])
            assert os.path.isdir(os.path.dirname(case['output']))
    assert set(os.listdir(cli_mod.METADATA_DIR)) == before
    assert len(os.listdir(out / probe.PRESET_DIR)) == len(exports(found))


def test_a_base_the_edit_does_not_fit_stops_the_probe(tmp_path):
    """The override is a text edit. A key that also sits in a comment
    would be rewritten in the wrong place, and the export would run under
    a preset nobody wrote."""
    base = tmp_path / 'base.xml'
    base.write_text(
        '<Configuration>\r\n'
        f'  <!-- <entry key="{probe.TYPE_KEY}" value="3"/> -->\r\n'
        f'  <entry key="{probe.TYPE_KEY}" value="0"/>\r\n'
        '</Configuration>\r\n', encoding='utf-8', newline='')
    case = probe.Case('x', probe.MESH, ('a',), 'obj', 'C', 'C_M',
                      ((probe.TYPE_KEY, '2'),), 'test')
    (tmp_path / 'out').mkdir()
    with pytest.raises(probe.ProbeError, match='2 times'):
        probe.write_scratch_presets(str(tmp_path / 'out'), [case],
                                    {'obj': str(base)})


def test_a_scratch_preset_that_does_not_say_what_was_meant_is_refused(
        tmp_path):
    """The key is only in a comment: the edit lands there, the file still
    parses, and the preset RealityScan would read never names the key.
    Caught by reading the written file back, before anything is launched."""
    base = tmp_path / 'base.xml'
    base.write_text(
        '<Configuration>\r\n'
        f'  <!-- <entry key="{probe.TYPE_KEY}" value="3"/> -->\r\n'
        '  <entry key="MvsExportScaleX" value="1.0"/>\r\n'
        '</Configuration>\r\n', encoding='utf-8', newline='')
    case = probe.Case('x', probe.MESH, ('a',), 'obj', 'C', 'C_M',
                      ((probe.TYPE_KEY, '2'),), 'test')
    (tmp_path / 'out').mkdir()
    with pytest.raises(probe.ProbeError, match='does not say what case x '
                                               'means'):
        probe.write_scratch_presets(str(tmp_path / 'out'), [case],
                                    {'obj': str(base)})


def test_a_missing_base_says_which_file(tmp_path):
    with pytest.raises(probe.ProbeError, match='does not exist'):
        probe.read_base('obj', {'obj': str(tmp_path / 'gone.xml')})


def test_an_override_for_a_key_the_base_lacks_is_added_as_one_line():
    text = ('<Configuration>\r\n  <entry key="A" value="1"/>\r\n'
            '</Configuration>\r\n')
    out = probe.apply_overrides(text, (('A', '2'), ('B', 'x"y')), 'base')
    assert out == ('<Configuration>\r\n  <entry key="A" value="2"/>\r\n'
                   '  <entry key="B" value="x&quot;y"/>\r\n'
                   '</Configuration>\r\n')


# ---------------------------------------------------------- the case list

def test_the_case_list_is_one_crlf_ascii_line_per_case(prepared):
    out, found, plan = prepared
    with open(plan['case_list'], 'rb') as handle:
        data = handle.read()
    assert data.count(b'\r\n') == data.count(b'\n') == len(found)
    data.decode('ascii')
    lines = data.decode('ascii').split('\r\n')[:-1]
    assert [tuple(line.split(probe.SEPARATOR)) for line in lines] \
        == [probe.case_fields(str(out), case) for case in found]
    # `for /f` drops an empty field and shifts the rest left.
    assert all(field for line in lines
               for field in line.split(probe.SEPARATOR))


@pytest.mark.parametrize('component', [
    'A&B', 'A|B', 'A%B', 'A^B', 'A(B)', 'A,B', 'A;B', 'A=B', 'A!B', 'A"B',
    'A B ', ' AB', 'A\u00e9B'])
def test_a_name_cmd_would_mangle_is_refused(tmp_path, component):
    found = probe.build_cases(component, mesh_suffix='M', cloud_suffix='C')
    (tmp_path / 'out').mkdir()
    with pytest.raises(probe.ProbeError, match='case '):
        probe.write_case_list(str(tmp_path / 'out'), found)
    assert not os.listdir(tmp_path / 'out')


def test_a_component_name_with_a_space_is_allowed(tmp_path):
    found = probe.build_cases('Component 12', mesh_suffix='M',
                              cloud_suffix='C')
    (tmp_path / 'out').mkdir()
    probe.write_case_list(str(tmp_path / 'out'), found)


# ------------------------------------------------------ output directory

def test_an_output_directory_inside_the_repo_is_refused(tmp_path):
    project = tmp_path / 'P.rsproj'
    with pytest.raises(probe.ProbeError, match='inside the repository'):
        probe.check_out_dir(os.path.join(REPO, 'testing', 'results',
                                         'probe'), str(project))


def test_an_output_directory_beside_the_project_is_refused(tmp_path):
    project = tmp_path / 'proc' / 'P.rsproj'
    for inside in (tmp_path / 'proc', tmp_path / 'proc' / 'exports' / 'p'):
        with pytest.raises(probe.ProbeError, match='of the project'):
            probe.check_out_dir(str(inside), str(project))


def test_an_output_directory_that_holds_anything_is_refused(tmp_path):
    project = tmp_path / 'proc' / 'P.rsproj'
    out = tmp_path / 'out'
    out.mkdir()
    probe.check_out_dir(str(out), str(project))
    (out / 'deliverable.obj').write_text('v 0 0 0', encoding='ascii')
    with pytest.raises(probe.ProbeError, match='never written over'):
        probe.check_out_dir(str(out), str(project))
    (tmp_path / 'file').write_text('x', encoding='ascii')
    with pytest.raises(probe.ProbeError, match='not an empty directory'):
        probe.check_out_dir(str(tmp_path / 'file'), str(project))
    assert (out / 'deliverable.obj').read_text(encoding='ascii') == 'v 0 0 0'


# --------------------------------------------------------- dry run, launch

class FakeStore:
    def __init__(self, data=None):
        self.data = data or {}

    def get(self, section, key, fallback=None):
        return self.data.get(section, {}).get(key, fallback)

    def set(self, section, key, value):
        self.data.setdefault(section, {})[key] = value


def _argv(tmp_path, *extra):
    project = tmp_path / 'proj' / 'P.rsproj'
    project.parent.mkdir(exist_ok=True)
    project.write_text('project', encoding='ascii')
    return ['--project', str(project), '--out', str(tmp_path / 'probe'),
            '--component', 'COMP', '--mesh-suffix', 'Mesh',
            '--cloud-suffix', 'Cloud', '--crs', 'EPSG:32653', *extra]


def _forbid_launch(monkeypatch):
    def boom(*args, **kwargs):  # pragma: no cover - a launch is the failure
        raise AssertionError('RealityScan was reached')
    for name in ('run_batch_script', 'run_attach_script',
                 'is_instance_running', 'find_executable'):
        monkeypatch.setattr(probe.RealityScanCLI, name, boom)
    monkeypatch.setattr(cli_mod.subprocess, 'Popen', boom)
    monkeypatch.setattr(cli_mod.subprocess, 'run', boom)


def test_dry_run_writes_the_plan_and_launches_nothing(tmp_path, monkeypatch):
    _forbid_launch(monkeypatch)
    assert probe.main(_argv(tmp_path, '--dry-run')) == 0
    out = tmp_path / 'probe'
    assert sorted(os.listdir(out)) == sorted(
        [probe.CASES_DIR, probe.PRESET_DIR, probe.CASE_LIST, probe.PLAN])
    plan = probe.load_plan(str(out))
    assert plan['dry_run'] is True and plan['crs'] == 'epsg:32653'
    assert [case['id'] for case in plan['cases']] \
        == [case.case_id for case in cases(second=None)]
    assert plan['base_sha256'].keys() == {'obj', 'fbx', 'ply', 'las'}


@pytest.mark.parametrize('extra, said', [
    (('--out', os.path.join(REPO, 'probe_out')), 'inside the repository'),
    (('--crs', 'UTM 53N'), 'authority:id'),
    (('--flight-log', 'nowhere.txt'), 'is not a file'),
    # The launcher writes the run log, the resource trace and the
    # preflight report into --log-dir: held to --out's two trees.
    (('--log-dir', os.path.join(REPO, 'probe_logs')),
     '--log-dir ' + os.path.join(REPO, 'probe_logs') + ' is inside the '
     'repository'),
    (('--log-dir', '{project_dir}'), 'inside the directory of the project'),
])
def test_a_refused_run_writes_and_launches_nothing(tmp_path, monkeypatch,
                                                   caplog, extra, said):
    _forbid_launch(monkeypatch)
    argv = _argv(tmp_path, *extra)
    project_dir = tmp_path / 'proj'
    argv = [arg.replace('{project_dir}', str(project_dir / 'logs'))
            for arg in argv]
    assert probe.main(argv) == 1
    assert said in caplog.text
    assert not (tmp_path / 'probe').exists()
    assert not os.path.exists(os.path.join(REPO, 'probe_out'))
    assert not os.path.exists(os.path.join(REPO, 'probe_logs'))
    assert sorted(os.listdir(project_dir)) == ['P.rsproj']


def test_a_log_directory_elsewhere_is_the_one_the_launcher_gets(
        tmp_path, monkeypatch):
    seen = _fake_session(monkeypatch, tmp_path)
    logs = tmp_path / 'probe_logs'
    assert probe.main(_argv(tmp_path, '--log-dir', str(logs))) == 0
    assert seen['log_dir'] == str(logs)


def test_a_run_needs_a_coordinate_system(tmp_path, monkeypatch, caplog):
    _forbid_launch(monkeypatch)
    argv = _argv(tmp_path)
    del argv[argv.index('--crs'):argv.index('--crs') + 2]
    assert probe.main(argv) == 1
    assert 'no coordinate system' in caplog.text
    assert probe.resolve_crs(
        None, str(tmp_path / 'flight_log_53N_UTM.txt')) == 'epsg:32653'
    # NA167's own log is named flight_log_53N.txt: no tag the repo reads.
    with pytest.raises(probe.ProbeError, match='zone tag'):
        probe.resolve_crs(None, str(tmp_path / 'flight_log_53N.txt'))


def _fake_session(monkeypatch, tmp_path, success=True, fail=(),
                  running=False, saves=False):
    """Replace the launcher: record what it was handed and leave the files
    a session would."""
    seen = {}

    def run_batch_script(self, script, args, log_dir, **kwargs):
        if saves:
            bundle = Path(args[0]).with_suffix('')
            (bundle / 'sfm0.dat').write_bytes(b'rewritten by a save')
            (bundle / 'model9.dat').write_bytes(b'new')
        seen.update(script=script, args=list(args), log_dir=log_dir,
                    instance=self.instance_name,
                    env={name: os.environ.get(name) for name in (
                        'RS_INSTANCE', 'RS_PROJECT_CRS', 'RS_PROBE_PYTHON',
                        'RS_HEADLESS')})
        plan = probe.load_plan(args[1])
        lines = []
        for case in plan['cases']:
            if case['id'] in fail:
                lines.append(f'{case["id"]}|FAILED|exportModel')
                continue
            lines.append(f'{case["id"]}|OK|no error reported')
            if case['output']:
                _obj(Path(case['output']), LOCAL_POINTS)
                _sidecar(Path(case['output']), '0', IDENTITY)
        for stage in probe.SNAPSHOT_STAGES:
            probe.take_snapshot(stage, args[1], _registry())
            lines.append(f'snapshot_{stage}|OK|fingerprinted')
        lines.append('session|COMPLETE|failed_cases:0')
        Path(args[1], probe.SESSION_RESULTS).write_text(
            '\n'.join(lines) + '\n', encoding='ascii')
        return cli_mod.WorkflowResult(success, 0 if success else 1,
                                      'log.txt', '', [], 60.0)

    monkeypatch.setattr(probe.RealityScanCLI, 'run_batch_script',
                        run_batch_script)
    monkeypatch.setattr(probe.RealityScanCLI, 'is_instance_running',
                        lambda self: running)
    monkeypatch.setattr(probe, 'SettingsStore', FakeStore)
    return seen


def test_the_session_goes_through_run_batch_script(tmp_path, monkeypatch):
    seen = _fake_session(monkeypatch, tmp_path)
    monkeypatch.delenv('RS_PROJECT_CRS', raising=False)
    monkeypatch.setenv('RS_INSTANCE', 'RS1')
    assert probe.main(_argv(tmp_path)) == 0
    out = str(tmp_path / 'probe')
    assert seen['script'] == 'ProbeExportFrames.bat'
    # Paths only: the cases cross the boundary in the list FILE.
    assert seen['args'] == [str(tmp_path / 'proj' / 'P.rsproj'), out,
                            os.path.join(out, probe.CASE_LIST)]
    cli_mod.assert_bat_safe(seen['args'], probe.SCRIPT)
    assert seen['log_dir'] == os.path.join(out, 'logs')
    # The probe's own instance, whatever the shell or the settings say:
    # run_batch_script -quits whatever answers the name it is given.
    assert seen['instance'] == probe.DEFAULT_INSTANCE != 'RS1'
    assert seen['env']['RS_INSTANCE'] == probe.DEFAULT_INSTANCE
    assert seen['env']['RS_PROJECT_CRS'] == 'epsg:32653'
    assert seen['env']['RS_PROBE_PYTHON'] == sys.executable
    assert seen['env']['RS_HEADLESS'] in ('0', '1')
    # ... and none of it left behind in this process.
    assert os.environ['RS_INSTANCE'] == 'RS1'
    assert 'RS_PROJECT_CRS' not in os.environ
    assert 'RS_PROBE_PYTHON' not in os.environ
    assert os.path.isfile(os.path.join(out, probe.REPORT_MD))
    assert json.load(open(os.path.join(out, probe.RESULTS_JSON),
                          encoding='utf-8'))['verdict']['ok'] is True


def test_a_failed_case_or_a_failed_workflow_is_a_failed_probe(
        tmp_path, monkeypatch, caplog):
    _fake_session(monkeypatch, tmp_path, fail=('a_fbx_t1_r0',))
    assert probe.main(_argv(tmp_path)) == 1
    assert 'a_fbx_t1_r0: FAILED at exportModel' in caplog.text

    other = tmp_path / 'again'
    other.mkdir()
    _fake_session(monkeypatch, other, success=False)
    assert probe.main(_argv(other)) == 1
    assert 'launcher reported the workflow as failed' in caplog.text


def test_a_running_instance_of_that_name_is_never_quit(tmp_path, monkeypatch,
                                                       caplog):
    seen = _fake_session(monkeypatch, tmp_path, running=True)
    assert probe.main(_argv(tmp_path, '--instance', 'RS1')) == 1
    assert not seen, 'run_batch_script was reached'
    assert 'never ends an instance it did not start' in caplog.text
    # Refused BEFORE the output directory was written: a refusal must not
    # use up the directory the operator chose.
    assert not (tmp_path / 'probe').exists()


def test_a_name_cmd_would_mangle_stops_the_run_before_it_writes(
        tmp_path, monkeypatch, caplog):
    _forbid_launch(monkeypatch)
    argv = _argv(tmp_path, '--dry-run')
    argv[argv.index('COMP')] = 'Wreck & Debris'
    assert probe.main(argv) == 1
    assert "['&']" in caplog.text
    assert not (tmp_path / 'probe').exists()


def test_a_launcher_refusal_is_reported_with_what_to_do(tmp_path, monkeypatch,
                                                        caplog):
    _fake_session(monkeypatch, tmp_path)

    def locked(self, *args, **kwargs):
        raise RuntimeError('RealityScan instance "RSPROBE" is already being '
                           'driven by PID 4242.')
    monkeypatch.setattr(probe.RealityScanCLI, 'run_batch_script', locked)
    assert probe.main(_argv(tmp_path)) == 1
    assert 'the session was not launched' in caplog.text
    assert 'driven by PID 4242' in caplog.text
    assert 'use a new --out' in caplog.text

    def absent(self):
        raise FileNotFoundError('RealityScan.exe not found. Set '
                                '"realityscan.executable".')
    monkeypatch.setattr(probe.RealityScanCLI, 'is_instance_running', absent)
    other = tmp_path / 'again'
    other.mkdir()
    assert probe.main(_argv(other)) == 1
    assert 'RealityScan.exe not found' in caplog.text
    assert not (other / 'probe').exists()


def _bundle(tmp_path, blob=None):
    """The data folder a saved project has beside its .rsproj."""
    bundle = tmp_path / 'proj' / 'P'
    bundle.mkdir(parents=True)
    (bundle / 'sfm0.dat').write_bytes(b'alignment')
    (bundle / 'appConfig0.dat').write_bytes(
        blob if blob is not None else _registry(2)('appConfig'))
    return bundle


def test_a_session_that_changes_the_project_fails_the_probe(
        tmp_path, monkeypatch, caplog):
    """The script never saves. That is checked here by COUNTING the
    project's files before and after, not by trusting the script."""
    _bundle(tmp_path)
    _fake_session(monkeypatch, tmp_path)
    assert probe.main(_argv(tmp_path)) == 0
    census = json.loads((tmp_path / 'probe' / probe.PROJECT_CENSUS)
                        .read_text(encoding='utf-8'))
    assert census == {'files_before': 3, 'files_after': 3, 'changed': [],
                      'added': [], 'removed': []}
    assert '3 before the session, 3 after; none changed' in (
        tmp_path / 'probe' / probe.REPORT_MD).read_text(encoding='ascii')

    other = tmp_path / 'again'
    other.mkdir()
    _bundle(other)
    _fake_session(monkeypatch, other, saves=True)
    assert probe.main(_argv(other)) == 1
    assert ('the project on disk is not as it was before the session: 2 '
            'file(s) differ (changed P\\sfm0.dat, added P\\model9.dat)'
            ) in caplog.text.replace('/', '\\')


def test_the_projects_own_settings_are_set_beside_the_registry(
        tmp_path, monkeypatch):
    """-load restoring the project's appConfigN.dat would show as the
    registry moving to the PROJECT's values after the load. The project
    file is fingerprinted like the registry: hashes and named settings,
    never its content."""
    bundle = _bundle(tmp_path, _registry(2, autosave=True)('appConfig'))
    _fake_session(monkeypatch, tmp_path)
    assert probe.main(_argv(tmp_path)) == 0
    out = tmp_path / 'probe'
    stored = (out / probe.SNAPSHOT_DIR / 'project_appConfig0.json').read_text(
        encoding='utf-8')
    for secret in SECRETS:
        assert secret not in stored and json.dumps(secret)[1:-1] not in stored
    snapshot = json.loads(stored)
    assert snapshot['project_file'] == str(bundle / 'appConfig0.dat')
    assert snapshot['settings'][probe.TYPE_KEY] == '2'
    assert snapshot['values']['appConfig']['size'] \
        == (bundle / 'appConfig0.dat').stat().st_size
    results = json.loads((out / probe.RESULTS_JSON).read_text(
        encoding='utf-8'))['registry']
    # The fake session's registry holds type 0 and autosave off at every
    # stage; the project holds 2 and on.
    assert results['columns'] == ['appConfig0.dat', *probe.SNAPSHOT_STAGES]
    assert results['settings_that_differ'] == {
        'appAutoSaveMode': {'appConfig0.dat': 'true', **dict.fromkeys(
            probe.SNAPSHOT_STAGES, 'false')},
        probe.TYPE_KEY: {'appConfig0.dat': '2', **dict.fromkeys(
            probe.SNAPSHOT_STAGES, '0')}}
    assert results['project_files'] == [{
        'file': 'appConfig0.dat',
        'size': (bundle / 'appConfig0.dat').stat().st_size,
        'registry_identical_at': []}]
    report = (out / probe.REPORT_MD).read_text(encoding='ascii')
    assert 'byte-identical to it at no stage' in report
    assert f'| {probe.TYPE_KEY} | 2 | 0 | 0 | 0 | 0 | 0 |' in report
    for secret in SECRETS:
        assert secret not in report


def test_a_registry_equal_to_the_project_file_is_said_to_be(tmp_path):
    out, _plan = _probe_dir(tmp_path, [_case('one')])
    (tmp_path / 'proj' / 'P').mkdir()
    (tmp_path / 'proj' / 'P' / 'appConfig1.dat').write_bytes(
        _registry(2)('appConfig'))
    assert len(probe.snapshot_project(str(tmp_path / 'proj' / 'P.rsproj'),
                                      str(out))) == 1
    probe.take_snapshot('before_boot', str(out), _registry(0))
    probe.take_snapshot('after_load', str(out), _registry(2))
    registry = probe.analyse_snapshots(str(out))
    assert registry['project_files'][0]['registry_identical_at'] \
        == ['after_load']
    assert registry['settings_that_differ'] == {probe.TYPE_KEY: {
        'appConfig1.dat': '2', 'before_boot': '0', 'after_load': '2'}}


def test_a_preflight_refusal_is_passed_on_not_swallowed(tmp_path, monkeypatch,
                                                        caplog):
    _fake_session(monkeypatch, tmp_path)

    def blocked(self, *args, **kwargs):
        raise rs_preflight.PreflightError('BLOCKED: no RealityScan',
                                          exit_code=3)
    monkeypatch.setattr(probe.RealityScanCLI, 'run_batch_script', blocked)
    assert probe.main(_argv(tmp_path)) == 3
    assert 'BLOCKED: no RealityScan' in caplog.text
    assert 'use a new --out' in caplog.text
    assert not os.path.exists(tmp_path / 'probe' / probe.REPORT_MD)


# ------------------------------------------------- the workflow script text

def _bat_text() -> str:
    with open(BAT, encoding='ascii', newline='') as handle:
        return handle.read()


def _code_lines() -> list:
    return [line.strip() for line in _bat_text().split('\r\n')
            if line.strip() and not line.strip().startswith('::')]


def test_the_script_is_crlf_ascii_and_has_no_delayed_expansion():
    with open(BAT, 'rb') as handle:
        data = handle.read()
    assert data.count(b'\r\n') == data.count(b'\n'), 'not CRLF'
    data.decode('ascii')
    code = '\n'.join(_code_lines()).lower()
    assert 'enabledelayedexpansion' not in code
    assert not re.search(r'![a-z_]+!', code)


def test_the_script_never_saves_and_ends_by_quitting():
    code = _code_lines()
    assert not [line for line in code if '-save' in line.lower()]
    quits = [i for i, line in enumerate(code) if line.endswith('-quit')]
    # Once on the way out and once on :fail - and nowhere else.
    assert len(quits) == 2
    assert all(code[i] == '%RealityScan% -delegateTo %RS_INSTANCE% -quit'
               for i in quits)


def test_every_operation_goes_through_the_shared_run_shape():
    code = _code_lines()
    start = code.index(':run')
    assert code[start + 1:start + 10] == [
        '%RealityScan% -delegateTo %RS_INSTANCE% %*',
        # Exactly 0: `if errorlevel 1` is false for a negative code.
        'set "delegate_rc=%errorlevel%"',
        'if not "%delegate_rc%" == "0" goto :runNotDelegated',
        'ping -n 3 127.0.0.1 >nul',
        '%RealityScan% -waitCompleted %RS_INSTANCE%',
        'ping -n 2 127.0.0.1 >nul',
        '%RealityScan% -waitCompleted %RS_INSTANCE%',
        'if not exist "%ErrorsFile%" exit /b 0',
        'for %%A in ("%ErrorsFile%") do if %%~zA GTR 0 goto :runReported',
    ]
    # Apart from :run and the two -quit lines, nothing delegates.
    delegating = [line for line in code if '-delegateTo' in line]
    assert len(delegating) == 3
    # One operation per delegation: every `call :run` names one command.
    for line in code:
        if line.startswith('call :run '):
            assert len(re.findall(r'(?<![\w"])-[a-zA-Z]+', line)) == 1, line


def test_no_exit_sits_inside_a_parenthesised_block():
    """`exit /b N` inside a block returns 0 to the caller."""
    depth = 0
    for line in _code_lines():
        if depth > 0:
            assert 'exit /b' not in line, line
        depth = max(depth + line.count('(') - line.count(')'), 0)
    assert depth == 0


def test_the_script_keeps_the_gate_contract_of_the_shared_scripts():
    """SetVariables.bat ends with the preflight gate. A caller names
    itself first, leaves with the gate's own code, and tells
    startRealityScan.bat the gate has run."""
    code = _code_lines()
    assert code.index('set "RS_WORKFLOW=%~nx0"') \
        < code.index('call "%~dp0SetVariables.bat"')
    gate = code.index('call "%~dp0SetVariables.bat"')
    assert code[gate + 1] == 'if errorlevel 1 exit /b %errorlevel%'
    boot = code.index('call "%~dp0startRealityScan.bat" gated')
    assert boot > gate and code[boot + 1] == 'if errorlevel 1 goto :bootFailed'
    assert not [line for line in code[:boot] if '%RealityScan%' in line]


def test_the_script_pins_both_coordinate_systems_after_the_load():
    code = _code_lines()
    load = code.index('call :run -load "%scene_path%" || goto :fail')
    project = code.index('call :run -setProjectCoordinateSystem '
                         '%RS_PROJECT_CRS% || goto :fail')
    output = code.index('call :run -setOutputCoordinateSystem '
                        '%RS_PROJECT_CRS% || goto :fail')
    loop = next(i for i, line in enumerate(code)
                if line.startswith('for /f') and 'do (' in line)
    assert load < project < output < loop


def test_the_script_snapshots_the_stages_the_driver_expects():
    code = _code_lines()
    called = [line.split()[2] for line in code
              if line.startswith('call :snapshot ')]
    assert tuple(called) == probe.SNAPSHOT_STAGES
    # Through `call`: an interpreter that is a .bat shim would otherwise
    # take the script over and end the session with exit code 0.
    assert ('call "%RS_PROBE_PYTHON%" "%ProbeDriver%" --snapshot %~1 '
            '"%out_dir%"' in code)
    assert 'set "ProbeDriver=%RepoRoot%\\testing\\probe_export_frames.py"' \
        in code


def test_the_quit_wait_is_the_launchers_shutdown_bound():
    """The only bounded wait in the script, held to the constant it
    mirrors (hard rule 3: no timeout of its own)."""
    bound = re.search(r'if %quitTries% GEQ (\d+) goto :quitTimeout',
                      _bat_text())
    assert int(bound.group(1)) == cli_mod.SHUTDOWN_VERIFY_TIMEOUT_SECONDS


def test_the_script_reads_the_file_names_the_driver_writes():
    text = _bat_text()
    assert f'%out_dir%\\{probe.SESSION_RESULTS}' in text
    assert f'%out_dir%\\{probe.EVIDENCE_DIR}' in text
    assert f'delims={probe.SEPARATOR}"' in text


# ------------------------------------- the workflow script, run under cmd

FAKE_REALITYSCAN = r'''
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
with open(os.path.join(here, 'calls.jsonl'), 'a') as log:
    log.write(json.dumps(args) + '\n')
running = os.path.join(here, 'running')
if args[0] == '-fakeBoot':
    open(running, 'w').close()
    sys.exit(0)
if args[0] == '-getStatus':
    sys.exit(0 if os.path.exists(running) else 1)
if args[0] == '-waitCompleted':
    sys.exit(0)
if not os.path.exists(running):
    sys.exit(1)
operation = args[2:]
if any('CRASH' in a for a in operation):
    sys.exit(-5)
gone = operation[0] == os.environ.get('FAKE_DIES_ON') \
    or any('GONE' in a for a in operation)
if operation[0] == '-quit' or gone:
    os.remove(running)
    sys.exit(0 if operation[0] == '-quit' else 1)
if any('BAD' in a for a in operation):
    errors = os.path.join(os.environ['FAKE_ERRORS'],
                          'errors_%s.txt' % os.environ['RS_INSTANCE'])
    with open(errors, 'a') as log:
        log.write('process failed: ' + ' '.join(operation) + '\n')
    sys.exit(0)
if operation[0] == '-exportModel':
    with open(operation[2], 'w') as out:
        out.write('exported under ' + operation[3])
sys.exit(0)
'''

FAKE_SNAPSHOT = r'''
import os, sys
label, out = sys.argv[2], sys.argv[3]
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..',
                       'calls.jsonl'), 'a') as log:
    log.write('["-snapshot", "%s"]\n' % label)
if label == os.environ.get('FAKE_SNAPSHOT_FAILS'):
    sys.exit(int(os.environ.get('FAKE_SNAPSHOT_CODE', '1')))
os.makedirs(os.path.join(out, 'snapshots'), exist_ok=True)
open(os.path.join(out, 'snapshots', 'registry_%s.json' % label), 'w').close()
'''


def _crlf(path: Path, lines: list) -> None:
    with open(path, 'w', encoding='ascii', newline='\r\n') as handle:
        handle.write('\n'.join(lines) + '\n')


class Session:
    """A byte copy of ProbeExportFrames.bat in a tmp tree laid out like
    the repo, beside stub SetVariables.bat and startRealityScan.bat, with
    a fake RealityScan that records every call.

    The stub SetVariables.bat makes %RealityScan% the Python interpreter
    running the fake - a real executable, so each `%RealityScan% ...` line
    of the copied script RETURNS (a .bat stub would take over the script).
    PATH holds nothing, so `ping` fails at once: the grace delays are
    RealityScan queue timing, not behaviour under test, and they would
    cost three seconds an operation.
    """

    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path / 'repo'
        self.scripts = (self.root / 'modules' / 'realityscan_interface'
                        / 'RS_CLI' / 'Scripts')
        self.errors = self.scripts.parent / 'Errors'
        self.scripts.mkdir(parents=True)
        self.errors.mkdir()
        (self.root / 'testing').mkdir()
        shutil.copyfile(BAT, self.scripts / probe.SCRIPT)
        _crlf(self.scripts / 'SetVariables.bat', [
            '@echo off',
            'if defined FAKE_GATE exit /b %FAKE_GATE%',
            'set RealityScan="%RS_FAKE_PYTHON%" -S "%RS_FAKE_SCRIPT%"',
            r'set "ErrorPath=%~dp0..\Errors"'])
        _crlf(self.scripts / 'startRealityScan.bat', [
            '@echo off', '%RealityScan% -fakeBoot %RS_INSTANCE% %1'])
        (self.root / 'fake_rs.py').write_text(FAKE_REALITYSCAN,
                                              encoding='ascii')
        (self.root / 'testing' / 'probe_export_frames.py').write_text(
            FAKE_SNAPSHOT, encoding='ascii')
        self.out = tmp_path / 'probe out'
        self.out.mkdir()
        (self.out / probe.PRESET_DIR).mkdir()
        self.project = tmp_path / 'proj' / 'P.rsproj'
        self.project.parent.mkdir()
        self.project.write_text('project', encoding='ascii')
        self.case_list = self.out / probe.CASE_LIST
        self.calls_log = self.root / 'calls.jsonl'

    def case(self, case_id, kind, model, ext='obj', preset=True) -> tuple:
        if kind == probe.COLOR:
            return (case_id, kind, 'Comp A', model, probe.UNUSED,
                    probe.UNUSED)
        path = self.out / probe.PRESET_DIR / f'{case_id}.xml'
        if preset:
            path.write_text('<Configuration/>', encoding='ascii')
        return (case_id, kind, 'Comp A', model,
                str(self.out / probe.CASES_DIR / case_id / f'Comp A.{ext}'),
                str(path))

    def run(self, lines: list, python=True, crs='epsg:32653',
            project=None, **env) -> subprocess.CompletedProcess:
        with open(self.case_list, 'w', encoding='ascii', newline='') as f:
            f.write(''.join(probe.SEPARATOR.join(line) + '\r\n'
                            for line in lines))
        child = {name: value for name, value in os.environ.items()
                 if name.upper() not in ('PATH', 'RS_PROBE_PYTHON',
                                         'RS_PROJECT_CRS', 'RS_WORKFLOW')}
        child.update(PATH=str(self.root), RS_INSTANCE='RSPROBETEST',
                     RS_FAKE_PYTHON=sys.executable,
                     RS_FAKE_SCRIPT=str(self.root / 'fake_rs.py'),
                     FAKE_ERRORS=str(self.errors), **env)
        if python:
            child['RS_PROBE_PYTHON'] = sys.executable
        if crs:
            child['RS_PROJECT_CRS'] = crs
        return subprocess.run(
            [str(self.scripts / probe.SCRIPT),
             str(project or self.project), str(self.out),
             str(self.case_list)],
            env=child, cwd=str(self.scripts), stdin=subprocess.DEVNULL,
            capture_output=True, text=True)

    def calls(self) -> list:
        if not self.calls_log.is_file():
            return []
        return [json.loads(line) for line in
                self.calls_log.read_text(encoding='ascii').splitlines()]

    def operations(self) -> list:
        """What reached the instance, in order: delegated commands, the
        boot, and the snapshots between them."""
        steps = []
        for call in self.calls():
            if call[0] == '-delegateTo':
                assert call[1] == 'RSPROBETEST'
                steps.append(call[2:])
            elif call[0] in ('-fakeBoot', '-snapshot'):
                steps.append(call)
        return steps

    def results(self) -> list:
        path = self.out / probe.SESSION_RESULTS
        return path.read_text(encoding='ascii').splitlines()


@pytest.fixture
def session(tmp_path):
    return Session(tmp_path)


@windows_only
def test_the_session_runs_every_case_and_survives_a_failed_one(session):
    """The whole script, once: the list goes through `for /f`, a failed
    export is moved aside and recorded, and the cases after it still run
    with no errors file left to blame them."""
    lines = [
        session.case('one', probe.MESH, 'Comp A_Mesh'),
        session.case('two', probe.MESH, 'BAD_Mesh'),
        session.case('nopreset', probe.MESH, 'Comp A_Mesh', preset=False),
        session.case('colors', probe.COLOR, 'Comp A_Cloud'),
        session.case('three', probe.CLOUD, 'Comp A_Cloud', ext='las'),
        session.case('four', probe.MESH, 'Comp A_Mesh'),
        ('short', probe.MESH, 'Comp A', 'Comp A_Mesh', 'only five fields'),
        session.case('odd', 'voxel', 'Comp A_Mesh'),
    ]
    done = session.run(lines)
    assert done.returncode == 1, done.stdout
    assert session.results() == [
        'snapshot_before_boot|OK|registry Workspace values fingerprinted',
        'snapshot_after_boot|OK|registry Workspace values fingerprinted',
        'snapshot_after_load|OK|registry Workspace values fingerprinted',
        'one|OK|no error reported',
        'two|FAILED|exportModel',
        'nopreset|FAILED|scratch preset not found',
        'colors|OK|no error reported',
        'three|OK|no error reported',
        'four|OK|no error reported',
        'short|FAILED|malformed case line',
        'odd|FAILED|malformed case line',
        'snapshot_after_exports|OK|registry Workspace values fingerprinted',
        'snapshot_after_quit|OK|registry Workspace values fingerprinted',
        'session|COMPLETE|failed_cases:4 failed_snapshots:0',
    ]

    def export(line):
        return ['-exportModel', line[3], line[4], line[5]]

    select = ['-selectComponent', 'Comp A']
    assert session.operations() == [
        ['-snapshot', 'before_boot'],
        ['-fakeBoot', 'RSPROBETEST', 'gated'],
        ['-snapshot', 'after_boot'],
        ['-load', str(session.project)],
        ['-snapshot', 'after_load'],
        ['-setProjectCoordinateSystem', 'epsg:32653'],
        ['-setOutputCoordinateSystem', 'epsg:32653'],
        select, export(lines[0]),
        select, export(lines[1]),
        select, ['-selectModel', 'Comp A_Cloud'], ['-calculateVertexColors'],
        select, ['-selectModel', 'Comp A_Cloud'], export(lines[4]),
        select, export(lines[5]),
        ['-snapshot', 'after_exports'],
        ['-quit'],
        ['-snapshot', 'after_quit'],
    ]
    # Every delegation is followed by the double wait.
    calls = session.calls()
    for index, call in enumerate(calls):
        if call[0] == '-delegateTo' and call[2] != '-quit':
            assert [c[0] for c in calls[index + 1:index + 3]] \
                == ['-waitCompleted', '-waitCompleted']
    # The sticky errors file was MOVED, and names the case and the step.
    assert os.listdir(session.errors) == []
    evidence = session.out / probe.EVIDENCE_DIR
    assert os.listdir(evidence) == ['expected_two_exportModel.txt']
    assert 'BAD_Mesh' in (evidence
                          / 'expected_two_exportModel.txt').read_text()
    for line in (lines[0], lines[4], lines[5]):
        assert Path(line[4]).read_text() == 'exported under ' + line[5]
    assert not os.path.exists(lines[1][4])
    assert not os.path.exists(lines[2][4])


@windows_only
def test_the_real_case_list_survives_the_scripts_for_f(prepared, tmp_path):
    """The driver's list for the WHOLE matrix through the exact `for /f`
    lines of the workflow script, lifted into a stub that only records:
    every field of every case arrives as written, in order, and the count
    the script takes before booting is the number of cases."""
    out, found, plan = prepared
    code = _bat_text().split('\r\n')
    counter = next(line for line in code if line.startswith('for /f')
                   and 'case_count+=1' in line)
    loop = next(i for i, line in enumerate(code)
                if line.startswith('for /f') and line.endswith('do ('))
    assert code[loop + 2] == ')'
    assert counter.split(' do ')[0] == code[loop].split(' do ')[0]
    record = tmp_path / 'fields.txt'
    stub = tmp_path / 'ParseOnly.bat'
    _crlf(stub, [
        '@echo off', 'setlocal', 'set "case_list=%~1"', 'set "record=%~2"',
        'set /a case_count=0', counter,
        '>>"%record%" echo %case_count%',
        *code[loop:loop + 3],
        'exit /b 0',
        ':fail', 'exit /b 1',
        ':one_case',
        *[f'>>"%record%" echo %~{n}' for n in range(1, 7)],
        'exit /b 0'])
    fake_exe = tmp_path / 'RealityScan.exe'
    fake_exe.write_text('stub', encoding='ascii')
    done = subprocess.run(
        [str(stub), plan['case_list'], str(record)],
        env=dict(os.environ, RS_EXECUTABLE=str(fake_exe)),
        stdin=subprocess.DEVNULL, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    got = record.read_text(encoding='ascii').splitlines()
    assert got[0] == str(len(found))
    assert [tuple(got[i:i + 6]) for i in range(1, len(got), 6)] \
        == [probe.case_fields(str(out), case) for case in found]


@windows_only
def test_without_the_driver_the_snapshots_are_skipped_and_said(session):
    done = session.run([session.case('one', probe.MESH, 'Comp A_Mesh')],
                       python=False, crs=None)
    assert done.returncode == 0, done.stdout
    assert 'RS_PROBE_PYTHON is not set' in done.stdout
    assert 'coordinate systems are NOT pinned' in done.stdout
    assert [line for line in session.results() if 'snapshot_' in line] == [
        f'snapshot_{stage}|SKIPPED|RS_PROBE_PYTHON is not set'
        for stage in probe.SNAPSHOT_STAGES]
    assert session.results()[-1] \
        == 'session|COMPLETE|failed_cases:0 failed_snapshots:0'
    assert not [op for op in session.operations()
                if op[0].endswith('CoordinateSystem')]


@windows_only
def test_a_delegation_that_crashes_ends_the_session_and_says_so(session):
    """The delegating RealityScan.exe exits -5. `if errorlevel 1` takes a
    negative code for success, and every later case would be queued
    against nothing and recorded OK."""
    done = session.run([session.case('one', probe.MESH, 'Comp A_Mesh'),
                        session.case('dies', probe.MESH, 'CRASH_Mesh'),
                        session.case('never', probe.MESH, 'Comp A_Mesh')])
    assert done.returncode == 1
    assert 'Failed to delegate command' in done.stdout
    results = session.results()
    assert 'one|OK|no error reported' in results
    assert results[-1].startswith('session|ABORTED|')
    assert not [line for line in results if line.startswith('never|')]
    assert not os.path.exists(session.case('never', probe.MESH, 'x')[4])


@windows_only
@pytest.mark.parametrize('step', ['-selectComponent', '-selectModel',
                                  '-calculateVertexColors', '-exportModel'])
def test_a_lost_instance_is_never_recorded_as_a_failed_case(session, step):
    """Whichever step finds the instance gone, the session stops there. A
    FAILED line would say RealityScan refused the case - and every case
    after it would be "refused" the same way, 40 times over."""
    done = session.run([session.case('colors', probe.COLOR, 'Comp A_Cloud'),
                        session.case('cloud', probe.CLOUD, 'Comp A_Cloud',
                                     ext='las'),
                        session.case('never', probe.MESH, 'Comp A_Mesh')],
                       FAKE_DIES_ON=step)
    assert done.returncode == 1
    results = session.results()
    assert results[-1].startswith('session|ABORTED|')
    assert not [line for line in results if '|FAILED|' in line]
    assert not [line for line in results if line.startswith('never|')]
    assert [op[0] for op in session.operations()].count(step) == 1


@windows_only
def test_a_failed_later_snapshot_is_recorded_and_fails_the_session(session):
    """With the exit code a crashed interpreter leaves: negative, which
    `if errorlevel 1` would record as a snapshot taken."""
    done = session.run([session.case('one', probe.MESH, 'Comp A_Mesh')],
                       FAKE_SNAPSHOT_FAILS='after_load',
                       FAKE_SNAPSHOT_CODE='-5')
    assert done.returncode == 1
    results = session.results()
    assert 'snapshot_after_load|FAILED|the snapshot command failed' in results
    assert 'one|OK|no error reported' in results
    assert results[-1] == 'session|COMPLETE|failed_cases:0 failed_snapshots:1'


@windows_only
@pytest.mark.parametrize('code', [2, 3, 5])
def test_a_gate_that_stops_the_script_is_carried_out_as_its_own_code(
        session, code):
    done = session.run([session.case('one', probe.MESH, 'Comp A_Mesh')],
                       FAKE_GATE=str(code))
    assert done.returncode == code
    assert session.calls() == []
    assert not (session.out / probe.SESSION_RESULTS).exists()


@windows_only
@pytest.mark.parametrize('breakage, said', [
    ('empty list', 'names NOTHING'),
    ('no project', 'project not found'),
    ('second session', 'already exists'),
    ('no baseline', '"before_boot" registry snapshot could not be taken'),
])
def test_the_script_refuses_before_it_boots(session, breakage, said):
    lines = [session.case('one', probe.MESH, 'Comp A_Mesh')]
    kwargs = {}
    if breakage == 'empty list':
        lines = []
    elif breakage == 'no project':
        kwargs['project'] = session.out / 'gone.rsproj'
    elif breakage == 'second session':
        (session.out / probe.SESSION_RESULTS).write_text('one|OK|x\n',
                                                         encoding='ascii')
    else:
        kwargs['FAKE_SNAPSHOT_FAILS'] = 'before_boot'
    done = session.run(lines, **kwargs)
    assert done.returncode == 1
    assert said in done.stdout
    assert not [call for call in session.calls() if call[0] != '-snapshot']
    if breakage == 'second session':
        assert session.results() == ['one|OK|x']


# ------------------------------------------------------ synthetic exports

def _sidecar(model: Path, cs_type, matrix, *, as_element=False,
             echo_type=None, layers=((5, 'png'), (1, 'jpg')), number='5',
             rotation='0 0 0', name=None):
    """A sidecar shaped like the ones RealityScan 2.2 wrote for NA167."""
    attribute = '' if as_element or matrix is None \
        else f' transformToModel="{matrix}"'
    element = f'  <transformToModel>{matrix}</transformToModel>\n' \
        if as_element and matrix is not None else ''
    layer_tags = ''.join(
        f'  <Layer{i} type="{kind}" textureLayerIndex="0" '
        f'textureExtension="{ext}"/>\n'
        for i, (kind, ext) in enumerate(layers))
    text = (
        '<Model globalCoordinateSystem="+proj=utm +zone=53 +datum=WGS84 '
        f'+units=m +no_defs" globalCoordinateSystemName="{CRS_NAME}" '
        f'exportCoordinateSystemType="{cs_type}"{attribute}>\n'
        '  <globalCoordinateSystemWkt>PROJCS["WGS_1984_UTM_Zone_53N"]'
        f'</globalCoordinateSystemWkt>\n{element}'
        '  <Header magic="5786959" version="2"/>\n</Model>\n'
        '<ModelExport exportCoordinateSystemType='
        f'"{cs_type if echo_type is None else echo_type}" '
        f'settingsAnchor="0 0 0" settingsRotation="{rotation}" '
        'settingsScale="1 1 1" exportModelByParts="0" '
        f'numberAsciiFormatting="{number}" '
        f'exportedLayerCount="{len(layers)}">\n'
        f'  <Header magic="5786949" version="6"/>\n{layer_tags}'
        '</ModelExport>\n')
    path = model.with_name((name or model.name) + '.rsInfo')
    path.write_text(text, encoding='utf-8')
    return path


def _obj(path: Path, points, decimals=6, header=True, faces=1):
    lines = []
    if header:
        lines += ['#', '# Wavefront OBJ file', '# Created in RealityScan',
                  f'# {len(points)} vertices, {faces} faces', '#',
                  f'mtllib {path.stem}.mtl', '']
    lines += ['v ' + ' '.join(f'{v:.{decimals}f}' for v in point)
              for point in points]
    lines += ['usemtl m0'] + ['f 1/1 2/2 3/3'] * faces
    path.write_text('\n'.join(lines) + '\n', encoding='ascii')
    path.with_suffix('.mtl').write_text(
        f'newmtl m0\nmap_Kd {path.stem}_u1_v1_diffuse.jpg\n',
        encoding='ascii')
    return path


def _ply(path: Path, points, encoding='binary_little_endian', kind='float',
         extra_header=(), count=None, body=None):
    order = {'binary_little_endian': '<', 'binary_big_endian': '>'}.get(
        encoding)
    code = {'float': 'f', 'double': 'd'}[kind]
    header = ['ply', f'format {encoding} 1.0', 'comment RealityScan',
              f'element vertex {len(points) if count is None else count}',
              f'property {kind} x', f'property {kind} y',
              f'property {kind} z', 'property uchar red',
              *extra_header, 'end_header']
    data = ('\n'.join(header) + '\n').encode('ascii')
    if body is not None:
        data += body
    elif order is None:
        data += ''.join(' '.join(f'{v:.4f}' for v in point) + ' 255\n'
                        for point in points).encode('ascii')
    else:
        data += b''.join(struct.pack(f'{order}3{code}B', *point, 255)
                         for point in points)
    path.write_bytes(data)
    return path


def _las(path: Path, points, scale=0.001, offset=None, header_box=None,
         point_format=2):
    """LAS 1.2, 227-byte header, 26-byte records - what RealityScan wrote
    for NA167_H2075_048.las."""
    offset = offset or [float(int(min(p[i] for p in points)))
                        for i in range(3)]
    head = bytearray(227)
    head[0:4] = b'LASF'
    head[24:26] = bytes((1, 2))
    struct.pack_into('<H', head, 94, 227)
    struct.pack_into('<I', head, 96, 227)
    head[104] = point_format
    struct.pack_into('<H', head, 105, 26)
    struct.pack_into('<I', head, 107, len(points))
    struct.pack_into('<3d', head, 131, scale, scale, scale)
    struct.pack_into('<3d', head, 155, *offset)
    low = [min(p[i] for p in points) for i in range(3)]
    high = [max(p[i] for p in points) for i in range(3)]
    if header_box:
        low, high = header_box
    struct.pack_into('<6d', head, 179, high[0], low[0], high[1], low[1],
                     high[2], low[2])
    body = b''.join(
        struct.pack('<3i', *(round((p[i] - offset[i]) / scale)
                             for i in range(3))) + bytes(14)
        for p in points)
    path.write_bytes(bytes(head) + body)
    return path


def _flight_log(path: Path):
    """A nav envelope 200 m wide around SITE."""
    rows = ['filename;X (East);Y (North);Alt;rest']
    for step in (-100.0, 0.0, 100.0):
        rows.append(f'img.png;{SITE[0] + step:.3f};{SITE[1] + step:.3f};'
                    f'{SITE[2] + step / 2:.3f};10')
    path.write_text('\n'.join(rows) + '\n', encoding='ascii')
    return path


WRITERS = {
    'obj': _obj,
    'ply': _ply,
    'ply-ascii': lambda path, points: _ply(path, points, encoding='ascii'),
    'ply-double-be': lambda path, points: _ply(
        path, points, encoding='binary_big_endian', kind='double'),
    'las': _las,
}

pyproj = pytest.importorskip('pyproj', reason='frames are tested against '
                             'a CRS area of use')


@pytest.fixture
def nav(tmp_path):
    from modules import cesium_placement as cp
    return cp.nav_envelope_from_flight_log(
        _flight_log(tmp_path / 'flight_log_53N.txt'))


@pytest.mark.parametrize('fmt', sorted(WRITERS))
@pytest.mark.parametrize('frame, points, cs_type, matrix', [
    (probe.LOCAL, LOCAL_POINTS, '0', IDENTITY),
    (probe.GLOBAL, GLOBAL_POINTS, '1', IDENTITY),
    (probe.SHIFTED, LOCAL_POINTS, '2', SHIFT),
])
def test_a_file_is_classified_from_its_own_coordinates(
        tmp_path, nav, fmt, frame, points, cs_type, matrix):
    """Local, global and shifted, told apart by where the numbers in the
    FILE are - for every format the probe reads, with and without the
    flight log."""
    model = WRITERS[fmt](tmp_path / f'm.{fmt.split("-")[0]}', points)
    _sidecar(model, cs_type, matrix, as_element=fmt == 'obj')
    for envelope in (nav, None):
        record = probe.analyse_model(model, CRS, envelope)
        assert record['coordinates']['read'] is True
        assert record['coordinates']['count'] == 3
        for axis in range(3):
            assert record['coordinates']['low'][axis] == pytest.approx(
                min(p[axis] for p in points), abs=0.05)
            assert record['coordinates']['high'][axis] == pytest.approx(
                max(p[axis] for p in points), abs=0.05)
        assert record['frame']['frame'] == frame, record['frame']['basis']
        if frame == probe.SHIFTED:
            assert record['frame']['offset'] == pytest.approx(SITE)
            assert record['frame']['rotated'] is False
        else:
            assert record['frame']['offset'] is None


def test_the_declared_type_does_not_decide_the_frame(tmp_path, nav):
    """NA167: a sidecar that names a CRS and a type proves nothing about
    the vertices. A local mesh under a type 1 sidecar is still local, and
    a shift recorded in the matrix's last ROW is still found."""
    model = _obj(tmp_path / 'm.obj', LOCAL_POINTS)
    _sidecar(model, '1', IDENTITY)
    assert probe.analyse_model(model, CRS, nav)['frame']['frame'] \
        == probe.LOCAL
    last_row = '1 0 0 0 0 1 0 0 0 0 1 0 {} {} {} 1'.format(*SITE)
    _sidecar(model, '0', last_row)
    frame = probe.analyse_model(model, CRS, nav)['frame']
    assert frame['frame'] == probe.SHIFTED
    assert frame['offset'] == pytest.approx(SITE)


def test_a_turned_export_is_said_to_be_turned(tmp_path, nav):
    """Vertices written as (Z, east, north) with the matrix that turns
    them back - what NA168's rotated type 2 export looked like, minus its
    offset."""
    points = [(p[2], p[0], p[1]) for p in GLOBAL_POINTS]
    model = _obj(tmp_path / 'm.obj', points)
    _sidecar(model, '1', '0 1 0 0 0 0 1 0 1 0 0 0 0 0 0 1')
    frame = probe.analyse_model(model, CRS, nav)['frame']
    assert (frame['frame'], frame['rotated']) == (probe.GLOBAL, True)
    assert frame['offset'] is None
    moved = '0 1 0 {} 0 0 1 {} 1 0 0 {} 0 0 0 1'.format(*SITE)
    model = _obj(tmp_path / 'n.obj',
                 [(p[2], p[0], p[1]) for p in LOCAL_POINTS])
    _sidecar(model, '2', moved)
    frame = probe.analyse_model(model, CRS, nav)['frame']
    assert (frame['frame'], frame['rotated']) == (probe.SHIFTED, True)
    assert frame['offset'] == pytest.approx(SITE)


# The real type 2 matrix of NA167 component 048 from the 2026-10-02 run, and
# the boxes its a_obj_t1_r0 and a_obj_t2_r0 files hold (probe_report.md).
NA167_SHIFT = ('1 0 0 383676.587746766 0 1 0 -9372945.93447618 '
               '0 0 1 -1246.13599098753 0 0 0 1')
NA167_OFFSET = (383676.587746766, -9372945.93447618, -1246.13599098753)
NA167_T1_POINTS = [(383674.5823, -9372947.0402, -1247.1061),
                   (383678.5409, -9372945.1532, -1244.5889),
                   (383676.0, -9372946.0, -1246.0)]
NA167_T2_POINTS = [(-2.0054, -1.1057, -0.9701), (1.9532, 0.7813, 1.5471),
                   (0.0, 0.0, 0.0)]


def test_global_coordinates_in_the_other_hemisphere_are_not_local(tmp_path):
    """The 2026-10-02 run called every NA167 type 1 and type 2 export
    LOCAL. Easting 383,676 at north -9,372,946 is not local: it is 53N read
    from an alignment georeferenced under 53 SOUTH (FINDINGS 2026-10-02)."""
    model = _obj(tmp_path / 't1.obj', NA167_T1_POINTS)
    _sidecar(model, '1', IDENTITY)
    frame = probe.analyse_model(model, CRS, None)['frame']
    assert frame['frame'] == probe.OTHER_HEMISPHERE, frame['basis']
    assert '84.306 S' in frame['basis'] and 'EPSG:32753' in frame['basis']
    assert '+10,000,000 m in northing' in frame['basis']
    assert frame['offset'] is None and frame['matrix_offset'] is None
    model = _obj(tmp_path / 't2.obj', NA167_T2_POINTS)
    _sidecar(model, '2', NA167_SHIFT, as_element=True)
    frame = probe.analyse_model(model, CRS, None)['frame']
    assert frame['frame'] == probe.OTHER_HEMISPHERE, frame['basis']
    assert frame['rotated'] is False
    assert 'row-major/Mv/perm(0, 1, 2)' in frame['basis']
    assert frame['offset'] == pytest.approx(NA167_OFFSET)
    assert frame['matrix_offset'] == pytest.approx(NA167_OFFSET)
    report = probe._frame_cell(frame)
    assert report.startswith('OTHER HEMISPHERE, offset (383676.5877, '
                             '-9372945.9345, -1246.136)')


def test_the_matrix_offset_is_reported_as_written_whatever_it_places(
        tmp_path):
    """Table (b) said "offset the sidecar matrix adds: none found" for
    every type 2 export of the run, while its next column located the shift
    at text[3], [7] and [11] of that very matrix: the column showed only an
    offset that PLACED the box. What the matrix adds is a fact of the
    sidecar either way."""
    assert probe.matrix_translation(None) is None
    assert probe.matrix_translation([1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0,
                                     0, 0, 0, 0, 1.0]) is None
    values = [float(v) for v in NA167_SHIFT.split()]
    assert probe.matrix_translation(values) == pytest.approx(NA167_OFFSET)
    # A last-row layout is not this one.
    row = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 5.0, 6.0, 7.0, 1.0]
    assert probe.matrix_translation(row) is None


def test_a_frame_is_not_classified_without_evidence(tmp_path, nav):
    model = _obj(tmp_path / 'm.obj', LOCAL_POINTS)
    # No sidecar: local, and the reason is the missing sidecar.
    frame = probe.analyse_model(model, CRS, nav)['frame']
    assert frame['frame'] == probe.LOCAL
    assert 'no sidecar' in frame['basis']
    # No coordinate system at all: nothing to test against.
    frame = probe.analyse_model(model, None, nav)['frame']
    assert frame['frame'] == probe.NOT_CLASSIFIED
    # A geographic system cannot tell a local mesh from a placed one.
    frame = probe.analyse_model(model, 'epsg:4326', None)['frame']
    assert frame['frame'] == probe.NOT_CLASSIFIED
    assert 'not a projected' in frame['basis']
    # A flight log of another dive: the mesh is in the zone, not at the
    # site, and that is not "global".
    far = _obj(tmp_path / 'far.obj',
               [(p[0] + 5000.0, p[1], p[2]) for p in GLOBAL_POINTS])
    _sidecar(far, '1', IDENTITY)
    assert probe.analyse_model(far, CRS, None)['frame']['frame'] \
        == probe.GLOBAL
    assert probe.analyse_model(far, CRS, nav)['frame']['frame'] \
        == probe.LOCAL


@pytest.mark.parametrize('name, write, why', [
    ('m.fbx', lambda p: p.write_bytes(FBX_STUB),
     'exposes no FBX vertex reader'),
    ('m.obj', lambda p: p.write_text('# no vertices\nf 1 2 3\n'),
     'holds no "v" line'),
    ('bad.obj', lambda p: p.write_text('v 1.0 two 3.0\n'),
     'is not three numbers'),
    ('m.ply', lambda p: _ply(p, LOCAL_POINTS, count=9),
     'ends 6 vertices short'),
    ('list.ply', lambda p: _ply(
        p, LOCAL_POINTS, extra_header=('property list uchar int idx',)),
     'holds a list property'),
    ('text.ply', lambda p: _ply(p, LOCAL_POINTS, encoding='ascii',
                                body=b'1.0 2.0\n'),
     'is missing or is not numbers'),
    ('odd.ply', lambda p: p.write_bytes(b'ply\nformat ascii 1.0\n'),
     'ends inside its header'),
    ('m.las', lambda p: p.write_bytes(b'LASF' + b'\0' * 20),
     'does not start with a LAS public header block'),
    ('m.glb', lambda p: p.write_bytes(b'glTF'), 'no reader for .glb files'),
])
def test_a_file_that_cannot_be_read_is_not_read_not_guessed(
        tmp_path, nav, monkeypatch, name, write, why):
    """The sidecar beside each of these says type 2 with a perfect
    offset. The frame is still 'not read': it is a statement about the
    file, and the file was not read."""
    # The FBX case is the oracle WITHOUT a vertex reader, whether or not
    # it has gained one since.
    monkeypatch.delattr(oracle, 'fbx_vertex_bounds', raising=False)
    model = tmp_path / name
    write(model)
    _sidecar(model, '2', SHIFT)
    record = probe.analyse_model(model, CRS, nav)
    assert record['coordinates'] == {'read': False,
                                     'why_not': record['frame']['basis']}
    assert why in record['coordinates']['why_not']
    assert record['frame']['frame'] == probe.NOT_READ
    assert record['frame']['offset'] is None
    assert record['sidecar']['model']['exportCoordinateSystemType'] == '2'


def test_an_fbx_is_read_only_through_the_oracles_own_reader(tmp_path, nav,
                                                            monkeypatch):
    model = tmp_path / 'm.fbx'
    model.write_bytes(FBX_STUB)
    _sidecar(model, '2', SHIFT)
    seen = []

    def bounds(path):
        seen.append(path)
        return LOCAL_POINTS[0], LOCAL_POINTS[1], 2

    monkeypatch.setattr(oracle, 'fbx_vertex_bounds', bounds, raising=False)
    record = probe.analyse_model(model, CRS, nav)
    assert seen == [model]
    assert record['coordinates']['count'] == 2
    assert record['frame']['frame'] == probe.SHIFTED

    def refuses(path):
        raise ValueError('no Vertices array')

    monkeypatch.setattr(oracle, 'fbx_vertex_bounds', refuses)
    record = probe.analyse_model(model, CRS, nav)
    assert record['frame']['frame'] == probe.NOT_READ
    assert 'no Vertices array' in record['frame']['basis']


def test_the_decimals_written_are_counted_from_the_file(tmp_path):
    path = tmp_path / 'm.obj'
    path.write_text(
        '# 4 vertices, 0 faces\n'
        'v 383800.123456 627500.5 -1100\n'
        'v 0.000012 -12.25 1e-05\n'
        'v 1.5 2.5 3.5\nv 1.5 2.5 3.5\n', encoding='ascii')
    numbers = probe.obj_coordinates(path)['numbers']
    assert numbers['numbers'] == 12
    assert numbers['decimals_min'] == 0 and numbers['decimals_max'] == 6
    assert numbers['decimals_most_common'] == 1
    assert numbers['decimals_histogram'] == {'0': 1, '1': 7, '2': 1, '6': 2}
    assert numbers['significant_digits_max'] == 12
    assert numbers['scientific_notation'] == 1
    read = probe.obj_coordinates(path)
    assert (read['declared_vertices'], read['count']) == (4, 4)
    assert read['samples'][0] == 'v 383800.123456 627500.5 -1100'


def test_a_ply_reports_how_its_coordinates_are_stored(tmp_path):
    """float against double is the precision question for a type 1 cloud:
    a UTM northing in a 32-bit float is good to centimetres at best."""
    single = probe.ply_coordinates(_ply(tmp_path / 'a.ply', GLOBAL_POINTS))
    assert set(single['stored_as'].values()) == {'float'}
    double = probe.ply_coordinates(_ply(tmp_path / 'b.ply', GLOBAL_POINTS,
                                        kind='double'))
    assert set(double['stored_as'].values()) == {'double'}
    assert double['low'] == [min(p[i] for p in GLOBAL_POINTS)
                             for i in range(3)]
    text = probe.ply_coordinates(_ply(tmp_path / 'c.ply', LOCAL_POINTS,
                                      encoding='ascii'))
    assert text['numbers']['decimals_max'] == 4


def test_a_las_header_that_disagrees_with_its_points_is_said(tmp_path):
    """The header box is a claim; the records are what a reader gets."""
    honest = probe.las_coordinates(_las(tmp_path / 'a.las', GLOBAL_POINTS))
    assert honest['header_matches_records'] is True
    assert honest['offset'] == [float(int(min(p[i] for p in GLOBAL_POINTS)))
                                for i in range(3)]
    lying = probe.las_coordinates(_las(
        tmp_path / 'b.las', LOCAL_POINTS,
        header_box=([v - 5 for v in SITE], [v + 5 for v in SITE])))
    assert lying['header_matches_records'] is False
    assert lying['low'] == pytest.approx([-1.25, -0.5, -0.75])
    assert lying['header_low'] == [v - 5 for v in SITE]
    # One axis is enough.
    low = [min(p[i] for p in LOCAL_POINTS) for i in range(3)]
    high = [max(p[i] for p in LOCAL_POINTS) for i in range(3)]
    one_axis = probe.las_coordinates(_las(
        tmp_path / 'd.las', LOCAL_POINTS,
        header_box=(low, high[:2] + [high[2] + 3.0])))
    assert one_axis['header_matches_records'] is False
    compressed = probe.las_coordinates(_las(tmp_path / 'c.las',
                                            GLOBAL_POINTS,
                                            point_format=0x82))
    assert compressed['records_not_read'] == 'the records are LAZ-compressed'
    assert compressed['source'] == 'its header (min/max)'


def test_every_tag_of_a_sidecar_is_recorded(tmp_path):
    model = _obj(tmp_path / 'm.obj', LOCAL_POINTS)
    record = probe.read_sidecar(_sidecar(model, '2', SHIFT, as_element=True,
                                         echo_type='0'))
    assert record['model']['exportCoordinateSystemType'] == '2'
    assert record['export']['exportCoordinateSystemType'] == '0'
    assert record['matrix_stored_as'] == ['element']
    assert record['transform'][3] == SITE[0]
    assert [(layer['tag'], layer['type'], layer['textureExtension'])
            for layer in record['layers']] == [('Layer0', '5', 'png'),
                                               ('Layer1', '1', 'jpg')]
    assert record['crs'] == 'EPSG:32653'
    broken = tmp_path / 'x.obj.rsInfo'
    broken.write_text('<Model', encoding='utf-8')
    assert 'not readable as XML' in probe.read_sidecar(broken)['error']


# ------------------------------------------------- analysis of a directory

def _probe_dir(tmp_path, found, flight_log=True):
    project = tmp_path / 'proj' / 'P.rsproj'
    project.parent.mkdir()
    project.write_text('project', encoding='ascii')
    out = tmp_path / 'probe'
    log = str(_flight_log(tmp_path / 'flight_log_53N.txt')) \
        if flight_log else None
    plan = probe.prepare(str(out), str(project), found, crs=CRS,
                         flight_log=log, instance='RSTEST', dry_run=False)
    return out, plan


def _session_file(out, lines, complete=True):
    text = lines + (['session|COMPLETE|failed_cases:0 failed_snapshots:0']
                    if complete else [])
    (out / probe.SESSION_RESULTS).write_text('\r\n'.join(text) + '\r\n',
                                             encoding='ascii')


def _case(case_id, questions='a', fmt='obj', overrides=(), model='C_Mesh'):
    kind = probe.CLOUD if fmt in probe.CLOUD_FORMATS else probe.MESH
    return probe.Case(case_id, kind, tuple(questions), fmt, 'C', model,
                      tuple(overrides), case_id)


def _by_id(results):
    return {record['id']: record for record in results['cases']}


def test_the_offset_is_observed_in_the_files_and_looked_for_in_the_sidecar(
        tmp_path):
    """Question (b) from both directions: what transformToModel adds, and
    what the type 1 and type 2 boxes differ by - with the place of that
    number in the sidecar FOUND, not assumed."""
    found = [
        _case('t1', 'a', overrides=probe._frame('1', 'r0', False)),
        _case('t2', 'ab', overrides=probe._frame('2', 'r0', False)),
        _case('t2_silent', 'b', overrides=probe._frame('2', 'r0', False),
              model='C_Other'),
        _case('t2_las', 'ab', fmt='las',
              overrides=probe._frame('2', 'r0', False), model='C_Cloud'),
    ]
    out, plan = _probe_dir(tmp_path, found)
    paths = {case['id']: Path(case['output']) for case in plan['cases']}
    _sidecar(_obj(paths['t1'], GLOBAL_POINTS), '1', IDENTITY)
    _sidecar(_obj(paths['t2'], LOCAL_POINTS), '2', SHIFT, as_element=True)
    # A type 2 export whose sidecar records NO offset.
    _sidecar(_obj(paths['t2_silent'], LOCAL_POINTS), '2', IDENTITY)
    other = tuple(v + 10.0 for v in SITE)
    _sidecar(_las(paths['t2_las'], LOCAL_POINTS), '2',
             '1 0 0 {} 0 1 0 {} 0 0 1 {} 0 0 0 1'.format(*other))
    _session_file(out, [f'{case.case_id}|OK|no error reported'
                        for case in found])
    results = probe.analyse(str(out))
    rows = {row['case']: row for row in results['offsets']}
    assert set(rows) == {'t2', 't2_silent', 't2_las'}
    assert rows['t2']['sidecar_offset'] == pytest.approx(SITE)
    assert rows['t2']['twin'] == 't1'
    assert rows['t2']['observed_offset'] == pytest.approx(SITE)
    assert rows['t2']['observed_spread'] == pytest.approx(0.0, abs=1e-6)
    assert rows['t2']['found_in_sidecar'] == [
        f'{axis} shift {value:.3f} at <transformToModel> text[{index}]'
        for axis, value, index in zip('xyz', SITE, (3, 7, 11))]
    assert rows['t2']['differs_from_reference'] == [0.0, 0.0, 0.0]
    assert rows['t2_silent']['frame'] == probe.LOCAL
    assert rows['t2_silent']['sidecar_offset'] is None
    assert 'no type 1 export' in rows['t2_silent']['why_not_observed']
    assert rows['t2_las']['differs_from_reference'] \
        == pytest.approx([10.0, 10.0, 10.0])
    report = (out / probe.REPORT_MD).read_text(encoding='ascii')
    assert 'differs from t2 by (10, 10, 10)' in report
    assert 'x shift 383800.000 at <transformToModel> text[3]' in report


def test_an_offset_the_sidecar_does_not_hold_is_reported_as_absent(tmp_path):
    found = [_case('t1', 'a', overrides=probe._frame('1', 'r0', False)),
             _case('t2', 'ab', overrides=probe._frame('2', 'r0', False))]
    out, plan = _probe_dir(tmp_path, found)
    paths = {case['id']: Path(case['output']) for case in plan['cases']}
    _sidecar(_obj(paths['t1'], GLOBAL_POINTS), '1', IDENTITY)
    _sidecar(_obj(paths['t2'], LOCAL_POINTS), '2', IDENTITY)
    _session_file(out, ['t1|OK|x', 't2|OK|x'])
    row = probe.analyse(str(out))['offsets'][0]
    assert row['observed_offset'] == pytest.approx(SITE)
    assert row['found_in_sidecar'] == [] and row['sidecar_offset'] is None
    assert 'none of those numbers occurs in the sidecar' \
        in (out / probe.REPORT_MD).read_text(encoding='ascii')


def test_an_offset_stored_negated_or_partly_zero_is_found_as_such(
        tmp_path):
    """transformToModel may hold the INVERSE of the shift (NA167's
    scale-100 export carried 0.01 on its diagonal: export to model). Then
    no reading of it places the mesh, and the numbers are still there -
    negated. And a zero component is not looked for: a sidecar is full of
    zeros."""
    flat = (SITE[0], SITE[1], 0.0)
    points = [tuple(v + s for v, s in zip(point, flat))
              for point in LOCAL_POINTS]
    found = [_case('t1', 'a', overrides=probe._frame('1', 'r0', False)),
             _case('t2', 'ab', overrides=probe._frame('2', 'r0', False))]
    out, plan = _probe_dir(tmp_path, found, flight_log=False)
    paths = {case['id']: Path(case['output']) for case in plan['cases']}
    _sidecar(_obj(paths['t1'], points), '1', IDENTITY)
    _sidecar(_obj(paths['t2'], LOCAL_POINTS), '2',
             '1 0 0 {} 0 1 0 {} 0 0 1 0 0 0 0 1'.format(-flat[0], -flat[1]))
    _session_file(out, ['t1|OK|x', 't2|OK|x'])
    row = probe.analyse(str(out))['offsets'][0]
    assert row['frame'] == probe.LOCAL and row['sidecar_offset'] is None
    assert row['observed_offset'] == pytest.approx(flat)
    assert row['found_in_sidecar'] == [
        'x shift 383800.000 NEGATED at <Model> attribute '
        'transformToModel[3]',
        'y shift 627500.000 NEGATED at <Model> attribute '
        'transformToModel[7]']
    # No reading places the file, and the matrix still adds something: the
    # column says what, instead of "none found".
    assert row['matrix_offset'] == pytest.approx([-flat[0], -flat[1], 0.0])
    report = (out / probe.REPORT_MD).read_text(encoding='ascii')
    assert ('(-383800, -627500, 0) as written (last column); no reading of '
            'it places the file') in report
    assert 'none found' not in report


def test_a_by_parts_export_shows_how_its_parts_find_a_sidecar(tmp_path):
    found = [_case('per_set', 'bd', overrides=probe._frame('2', 'r0', True)),
             _case('per_part', 'bd', overrides=probe._frame('2', 'r0', True),
                   model='C_Other')]
    out, plan = _probe_dir(tmp_path, found)
    for case in plan['cases']:
        whole = Path(case['output'])
        for index in range(2):
            part = _obj(whole.with_name(f'C_{index:07d}.obj'), LOCAL_POINTS,
                        faces=index + 2)
            if case['id'] == 'per_part':
                _sidecar(part, '2', SHIFT)
        if case['id'] == 'per_set':
            _sidecar(whole, '2', SHIFT)
    _session_file(out, ['per_set|OK|x', 'per_part|OK|x'])
    results = _by_id(probe.analyse(str(out)))
    assert [(m['part'], m['sidecar_form'], m['sidecar']['file'])
            for m in results['per_set']['models']] == [
        (0, 'per set', 'C.obj.rsInfo'), (1, 'per set', 'C.obj.rsInfo')]
    assert [(m['part'], m['sidecar_form'], m['sidecar']['file'])
            for m in results['per_part']['models']] == [
        (0, 'per file', 'C_0000000.obj.rsInfo'),
        (1, 'per file', 'C_0000001.obj.rsInfo')]
    part = results['per_part']['models'][1]
    assert (part['coordinates']['declared_faces'],
            part['coordinates']['faces']) == (3, 3)
    assert part['references']['textures'] == {
        'C_0000001.mtl': ['C_0000001_u1_v1_diffuse.jpg']}
    report = (out / probe.REPORT_MD).read_text(encoding='ascii')
    assert '2 .obj file(s), 2 with a part number' in report
    assert 'C_0000001.obj: header declares 3 vertices and 3 faces, the ' \
        'file holds 3 and 3' in report


def test_a_part_shifted_on_its_own_shows_against_the_one_file_export(
        tmp_path):
    """Per-part offsets, from the files: the parts together must span the
    box of the same model exported whole. One sidecar for the set cannot
    hide a part that was moved separately."""
    frame = probe._frame('2', 'r0', False)
    found = [_case('whole', 'ab', overrides=frame),
             _case('parts', 'bd', overrides=probe._frame('2', 'r0', True)),
             _case('moved', 'bd', overrides=probe._frame('2', 'r0', True),
                   model='C_Other'),
             _case('moved_whole', 'b', overrides=frame, model='C_Other'),
             _case('alone', 'bd', overrides=probe._frame('2', 'r0', True),
                   model='C_Third')]
    out, plan = _probe_dir(tmp_path, found)
    paths = {case['id']: Path(case['output']) for case in plan['cases']}
    halves = (LOCAL_POINTS[:2], LOCAL_POINTS[1:])
    for name in ('whole', 'moved_whole'):
        _sidecar(_obj(paths[name], LOCAL_POINTS), '2', SHIFT)
    for name, shift in (('parts', 0.0), ('moved', 40.0), ('alone', 0.0)):
        for index, half in enumerate(halves):
            _obj(paths[name].with_name(f'C_{index:07d}.obj'),
                 [(x + shift * index, y, z) for x, y, z in half])
        _sidecar(paths[name], '2', SHIFT)
    _session_file(out, [f'{case.case_id}|OK|x' for case in found])
    results = probe.analyse(str(out))
    rows = {row['case']: row for row in results['parts']}
    assert set(rows) == {'parts', 'moved', 'alone'}
    assert (rows['parts']['whole'], rows['parts']['difference']) \
        == ('whole', 0.0)
    assert (rows['moved']['whole'], rows['moved']['difference']) \
        == ('moved_whole', 40.0)
    assert rows['alone']['difference'] is None
    assert 'no one-file export' in rows['alone']['why_not']
    report = (out / probe.REPORT_MD).read_text(encoding='ascii')
    assert 'the parts together span the box of whole to within 0 |' in report
    assert 'the parts together span the box of moved_whole to within 40 |' \
        in report


def test_layers_and_number_formats_are_reported_as_written(tmp_path):
    found = [
        _case('colour_only', 'e', overrides=probe._frame('2', 'r0', False)
              + probe._layers(True, False, False)),
        _case('nf6', 'c', overrides=probe._frame('2', 'r0', False)
              + ((probe.NUMBER_KEY, '6'),), model='C_Other'),
    ]
    out, plan = _probe_dir(tmp_path, found)
    paths = {case['id']: Path(case['output']) for case in plan['cases']}
    _sidecar(_obj(paths['colour_only'], LOCAL_POINTS), '2', SHIFT,
             layers=((1, 'jpg'),))
    for name in ('C_u1_v1_diffuse.jpg', 'C_u1_v2_diffuse.jpg'):
        (paths['colour_only'].parent / name).write_bytes(b'jpg')
    _sidecar(_obj(paths['nf6'], LOCAL_POINTS, decimals=3), '2', SHIFT,
             number='6')
    _session_file(out, ['colour_only|OK|x', 'nf6|OK|x'])
    probe.analyse(str(out))
    report = (out / probe.REPORT_MD).read_text(encoding='ascii')
    assert ('| colour_only | colour on, normal off, unwrap off | 1 | '
            'Layer0 type 1 as jpg | 2 x *_diffuse.jpg |') in report
    row = next(line for line in report.split('## (c)')[1].splitlines()
               if line.startswith('| nf6 |'))
    assert '| number format 6, type 2 | 6 | 3 to 3 decimals, most often 3 |' \
        in row
    assert row.endswith('| 2.5 | v -1.250 -0.500 0.125 |')


def test_an_export_that_wrote_nothing_fails_the_probe(tmp_path, caplog):
    """RealityScan reports success for an export that wrote no file. The
    session's "OK" is its word; the verdict is the census."""
    found = [_case('wrote', overrides=probe._frame('2', 'r0', False)),
             _case('silent', overrides=probe._frame('1', 'r0', False)),
             _case('failed', overrides=probe._frame('0', 'r0', False)),
             _case('never', overrides=probe._frame('0', 'r90', False))]
    out, plan = _probe_dir(tmp_path, found)
    _sidecar(_obj(Path(plan['cases'][0]['output']), LOCAL_POINTS), '2', SHIFT)
    # A case RealityScan reported as failed that left a file all the same.
    _sidecar(_obj(Path(plan['cases'][2]['output']), LOCAL_POINTS), '0',
             IDENTITY)
    _session_file(out, ['wrote|OK|no error reported',
                        'silent|OK|no error reported',
                        'failed|FAILED|exportModel',
                        'snapshot_before_boot|SKIPPED|RS_PROBE_PYTHON is '
                        'not set'], complete=False)
    (out / probe.EVIDENCE_DIR).mkdir()
    (out / probe.EVIDENCE_DIR / 'expected_failed_exportModel.txt').write_text(
        'process 12 failed with result code 2147942487\n', encoding='ascii')
    assert probe.main(['--analyse', str(out)]) == 1
    results = json.load(open(out / probe.RESULTS_JSON, encoding='utf-8'))
    assert results['verdict']['ok'] is False
    problems = results['verdict']['problems']
    assert 'the session did not run to its end: no closing line was ' \
        'written' in problems
    assert 'silent: RealityScan reported no error and wrote no .obj file' \
        in problems
    assert 'failed: FAILED at exportModel' in problems
    assert 'failed: recorded as FAILED at exportModel, yet 1 .obj file(s) ' \
        'are on disk' in problems
    assert 'never: the session never reached this case' in problems
    assert 'snapshot_before_boot: SKIPPED RS_PROBE_PYTHON is not set' \
        in problems
    assert not [text for text in problems if text.startswith('wrote')]
    report = (out / probe.REPORT_MD).read_text(encoding='ascii')
    assert '| failed | a | failed | FAILED exportModel (process 12 failed ' \
        'with result code 2147942487) | 3 |' in report
    # ... and the row that shows its file says the case was not clean.
    assert '| failed C.obj [recorded FAILED at exportModel] |' in report
    assert 'RealityScan reported no error and no file was written' in report
    for heading in ('(a)', '(b)', '(c)', '(d)', '(e)', '(f)'):
        assert f'## {heading} ' in report


def test_a_file_that_breaks_the_analysis_fails_its_case_only(
        tmp_path, monkeypatch):
    """The session is the first time real by-parts, FBX and PLY exports
    reach this code. One file in an unexpected shape is reported and
    fails the probe; it does not take the other cases' report with it."""
    frame = probe._frame('2', 'r0', False)
    found = [_case('fine', overrides=frame),
             _case('odd', overrides=frame, model='C_Other')]
    out, plan = _probe_dir(tmp_path, found)
    for case in plan['cases']:
        _sidecar(_obj(Path(case['output']), LOCAL_POINTS), '2', SHIFT)
    _session_file(out, ['fine|OK|x', 'odd|OK|x'])
    real = probe.read_coordinates

    def breaks(path):
        if 'odd' in str(path):
            raise KeyError('a shape nobody expected')
        return real(path)

    monkeypatch.setattr(probe, 'read_coordinates', breaks)
    results = probe.analyse(str(out))
    by_id = _by_id(results)
    assert by_id['fine']['models'][0]['frame']['frame'] == probe.SHIFTED
    assert by_id['odd']['models'][0]['frame']['frame'] == probe.NOT_READ
    assert [text for text in results['verdict']['problems']
            if 'snapshot' not in text] == [
        "odd: C.obj: the analysis broke on it (KeyError: 'a shape nobody "
        "expected')"]
    assert 'the analysis broke on it' in (out / probe.REPORT_MD).read_text(
        encoding='ascii')


def test_analysis_needs_a_directory_the_probe_prepared(tmp_path, caplog):
    assert probe.main(['--analyse', str(tmp_path)]) == 1
    assert 'is not a directory this probe prepared' in caplog.text
    out, _plan = _probe_dir(tmp_path, [_case('one')], flight_log=False)
    (tmp_path / 'empty_53N.txt').write_text('header\n', encoding='ascii')
    assert probe.main(['--analyse', str(out), '--flight-log',
                       str(tmp_path / 'empty_53N.txt')]) == 1
    assert 'gave no nav envelope' in caplog.text


def test_a_copied_probe_directory_still_analyses(tmp_path):
    out, plan = _probe_dir(tmp_path, [_case(
        'one', overrides=probe._frame('2', 'r0', False))])
    _sidecar(_obj(Path(plan['cases'][0]['output']), LOCAL_POINTS), '2', SHIFT)
    _session_file(out, ['one|OK|x'])
    moved = tmp_path / 'elsewhere'
    shutil.move(str(out), str(moved))
    record = _by_id(probe.analyse(str(moved)))['one']
    assert record['models'][0]['frame']['frame'] == probe.SHIFTED


# ------------------------------------------------------ registry snapshots

SECRETS = ('eos-refresh-token-9f2c', 'LICENCE-KEY-77aa', 'C:\\Users\\owner')


def _blob(records) -> bytes:
    """appConfig as rs_preflight decodes it: uint32 count, then per record
    a uint16 name length, the UTF-16LE name, a uint32 type and the value
    (1 int32, 3 one-byte bool, 5 uint16 length + UTF-16LE string)."""
    out = struct.pack('<I', len(records))
    for name, kind, value in records:
        out += struct.pack('<H', len(name)) + name.encode('utf-16-le')
        out += struct.pack('<I', kind)
        if kind == 1:
            out += struct.pack('<i', value)
        elif kind == 3:
            out += bytes([1 if value else 0])
        else:
            out += struct.pack('<H', len(value)) + value.encode('utf-16-le')
    return out


def _registry(cs_type=0, autosave=False, token=SECRETS[0]):
    values = {
        'appConfig': _blob([
            ('eosRefreshToken', 5, token),
            ('autoSave', 3, autosave),
            ('licKey', 5, SECRETS[1]),
            ('appCacheCustomLocation', 5, SECRETS[2]),
            (probe.TYPE_KEY, 1, cs_type),
            ('appQuitOnError', 3, False),
        ]),
        'appSharedConfig': _blob([('_appVersion', 1, 2),
                                  ('_appMinorVersion', 1, 2),
                                  ('_appSubVersion', 1, 0),
                                  ('_appBuildVersion', 1, 119430)]),
        'isCleanInstall': 0,
    }
    return values.get


def test_a_snapshot_holds_hashes_and_named_settings_never_a_secret(tmp_path):
    out, _plan = _probe_dir(tmp_path, [_case('one')])
    path = probe.take_snapshot('after_load', str(out), _registry(2))
    assert path == str(out / 'snapshots' / 'registry_after_load.json')
    text = Path(path).read_text(encoding='utf-8')
    for secret in SECRETS:
        assert secret not in text and json.dumps(secret)[1:-1] not in text
    assert 'eos' not in text.lower().replace('eosrefresh', 'eos') \
        or 'eosRefreshToken' not in text
    snapshot = json.loads(text)
    assert not [key for key in list(snapshot['settings'])
                + snapshot['settings_not_stored']
                + snapshot['settings_unreadable']
                if key.lower().startswith(('eos', 'lic'))]
    assert snapshot['settings'] == {'appAutoSaveMode': 'false',
                                    'appQuitOnError': 'false',
                                    probe.TYPE_KEY: '2'}
    assert 'appIncSubdirs' in snapshot['settings_not_stored']
    assert snapshot['build'] == '2.2.0.119430'
    assert snapshot['records_declared'] == snapshot['records_decoded'] == 6
    values = snapshot['values']
    assert values['lastRunVersion'] == {'present': False}
    assert set(values['appConfig']) == {'present', 'kind', 'size', 'sha256'}
    assert re.fullmatch(r'[0-9a-f]{64}', values['appConfig']['sha256'])
    assert set(values['isCleanInstall']) == {'present', 'kind', 'sha256'}


def test_the_named_settings_never_include_an_account_or_licence_key(
        tmp_path):
    keys = probe.snapshot_keys()
    assert probe.TYPE_KEY in keys and 'appAutoSaveMode' in keys
    assert len(keys) == len(set(keys))
    assert not [k for k in keys if k.lower().startswith(('eos', 'lic'))]
    # A base preset that named one would not smuggle it in ...
    base = tmp_path / 'base.xml'
    base.write_text('<Configuration>\n  <entry key="eosToken" value="1"/>\n'
                    '  <entry key="LicServer" value="1"/>\n'
                    '  <entry key="MvsSafe" value="1"/>\n</Configuration>\n',
                    encoding='utf-8')
    keys = probe.snapshot_keys({'obj': str(base)})
    assert 'MvsSafe' in keys
    assert not [k for k in keys if k.lower().startswith(('eos', 'lic'))]
    # ... and the decoder underneath refuses it outright.
    with pytest.raises(ValueError):
        rs_preflight.read_app_config(_registry(), keys=['eosRefreshToken'])


def test_a_snapshot_is_never_written_over(tmp_path):
    out, _plan = _probe_dir(tmp_path, [_case('one')])
    probe.take_snapshot('one', str(out), _registry())
    with pytest.raises(probe.ProbeError, match='never written over'):
        probe.take_snapshot('one', str(out), _registry(2))
    with pytest.raises(probe.ProbeError, match='not a plain token'):
        probe.take_snapshot('../x', str(out), _registry())
    with pytest.raises(probe.ProbeError, match='is not a directory'):
        probe.take_snapshot('two', str(tmp_path / 'gone'), _registry())
    assert os.listdir(out / 'snapshots') == ['registry_one.json']


def test_a_snapshot_goes_into_a_probe_directory_and_nowhere_else(
        tmp_path, monkeypatch, caplog):
    """A snapshot holds decoded registry settings. Any existing directory
    used to take one - the repository's Metadata included - while the
    module's rule is that the probe writes into its --out only."""
    metadata = os.path.join(REPO, 'modules', 'realityscan_interface',
                            'RS_CLI', 'Metadata')
    assert os.path.isdir(metadata)
    before = sorted(os.listdir(metadata))
    with pytest.raises(probe.ProbeError, match='inside the repository'):
        probe.take_snapshot('x', metadata, _registry())
    monkeypatch.setattr(rs_preflight, 'read_workspace_value', _registry())
    assert probe.main(['--snapshot', 'x', metadata]) == 1
    assert 'inside the repository' in caplog.text
    assert sorted(os.listdir(metadata)) == before

    elsewhere = tmp_path / 'deliverables'
    elsewhere.mkdir()
    with pytest.raises(probe.ProbeError, match='not a directory this probe '
                                               'prepared'):
        probe.take_snapshot('x', str(elsewhere), _registry())
    assert os.listdir(elsewhere) == []


def test_the_snapshot_reads_the_registry_through_the_preflights_reader(
        tmp_path, monkeypatch, capsys):
    """One registry reader in the repo, read-only by construction - and a
    test that never reaches the real one."""
    out, _plan = _probe_dir(tmp_path, [_case('one')])
    asked = []

    def reader(name):
        asked.append(name)
        return _registry()(name)

    monkeypatch.setattr(rs_preflight, 'read_workspace_value', reader)
    assert probe.main(['--snapshot', 'before_boot', str(out)]) == 0
    assert sorted(asked) == sorted(probe.WORKSPACE_VALUES), \
        'each value is read once, so hash and settings are of one read'
    assert 'registry snapshot "before_boot" written' in capsys.readouterr().out
    assert probe.main(['--snapshot', 'before_boot', str(out)]) == 1


def test_an_unreadable_registry_is_recorded_not_raised(tmp_path):
    def reader(name):
        raise OSError('access denied')
    out, _plan = _probe_dir(tmp_path, [_case('one')])
    path = probe.take_snapshot('x', str(out), reader)
    snapshot = json.loads(Path(path).read_text(encoding='utf-8'))
    assert snapshot['values']['appConfig'] == {'present': None,
                                               'error': 'access denied'}
    assert snapshot['settings'] == {}
    assert 'access denied' in snapshot['decode_problem']


def test_the_registry_table_says_what_changed_between_stages(tmp_path):
    """A setting the snapshot names is reported by name; a change in one
    it does not name shows as a changed hash and is said to be that."""
    out, _plan = _probe_dir(tmp_path, [_case('one')])
    probe.take_snapshot('before_boot', str(out), _registry(0))
    probe.take_snapshot('after_boot', str(out), _registry(0))
    probe.take_snapshot('after_load', str(out),
                        _registry(0, token='another-token'))
    probe.take_snapshot('after_exports', str(out),
                        _registry(2, autosave=True, token='another-token'))
    registry = probe.analyse_snapshots(str(out))
    assert registry['taken'] == list(probe.SNAPSHOT_STAGES[:4])
    assert registry['missing'] == ['after_quit']
    assert registry['named_settings'] == len(probe.snapshot_keys())
    steps = {(s['from'], s['to']): s for s in registry['steps']}
    assert steps[('before_boot', 'after_boot')]['raw_values_changed'] == []
    loaded = steps[('after_boot', 'after_load')]
    assert loaded['raw_values_changed'] == ['appConfig']
    assert loaded['settings_changed'] == {}
    exported = steps[('after_load', 'after_exports')]
    assert exported['settings_changed'] == {
        'appAutoSaveMode': ['false', 'true'], probe.TYPE_KEY: ['0', '2']}
    _session_file(out, ['one|OK|x'])
    results = probe.analyse(str(out))
    assert 'registry snapshot(s) not taken: after_quit' \
        in results['verdict']['problems']
    report = (out / probe.REPORT_MD).read_text(encoding='ascii')
    assert ('| before_boot -> after_boot | none (every hash is the same) '
            '| none |') in report
    assert ('| after_boot -> after_load | appConfig | none of the named '
            'settings changed, so the change is in a setting the snapshot '
            'does not decode |') in report
    assert f'{probe.TYPE_KEY}: 0 -> 2' in report
    for secret in SECRETS + ('another-token',):
        assert secret not in report
        assert secret not in (out / probe.RESULTS_JSON).read_text(
            encoding='utf-8')


@pytest.mark.parametrize('cause, says, never', [
    ('import', 'from an alignment georeferenced under EPSG:32753',
     'an export pinned to'),
    ('label', 'from an export pinned to EPSG:32653',
     'alignment georeferenced'),
    ('either', 'nothing here decides which', None),
])
def test_the_hemisphere_sentence_follows_the_diagnosed_cause(
        tmp_path, monkeypatch, cause, says, never):
    """The probe once said "from an alignment georeferenced under" for every
    hemisphere miss. For a 'label' miss - a correct survey exported under
    the wrong twin - that sentence is the misdiagnosis that gets a good
    survey relabelled 10,000 km off, so the cause is read from
    cesium_placement, never decided here."""
    monkeypatch.setattr(probe.cp, '_hemisphere_cause',
                        lambda *args, **kw: (cause, ''))
    model = _obj(tmp_path / 't1.obj', NA167_T1_POINTS)
    _sidecar(model, '1', IDENTITY)
    frame = probe.analyse_model(model, CRS, None)['frame']
    assert frame['frame'] == probe.OTHER_HEMISPHERE, frame['basis']
    assert says in frame['basis']
    if never:
        assert never not in frame['basis']
