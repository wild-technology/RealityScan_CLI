#!/usr/bin/env python3
"""The export wiring: the frame and the CRS before every export, the export
oracle after it (plan 2026-10-02, section 4; sequence step 6).

WHY. NA167 H2075 (2026-10-01) shipped 61 components in RealityScan's LOCAL
scene frame under a valid epsg:32653 label; NA165 H2060 went out labelled
UTM 55N for a 2S dive; NA167's alignments turned out to be georeferenced in
UTM 53 SOUTH (FINDINGS 2026-10-02). Every RealityScan run exited 0, and
nothing read a sidecar. What this file holds:

  - every export driver (export_deliverables.py, finish_model.py,
    run_decimate.py) refuses a georeferenced export with no CRS BEFORE
    anything is built, booted or gated, and the refusal names both
    remedies (--crs, --local-frame);
  - --local-frame selects the local profile and the oracle's allow_local,
    and RS_ALLOW_UNPINNED_CRS=1 - the ONE variable the .bat reads - is set
    by it and only by it;
  - an oracle BLOCK fails each driver and the tail of both export .bat
    files (stub interpreter + stub RealityScan, as
    testing/test_bat_preflight_gate.py does), and the files stay on disk;
  - the census expects the Nira point cloud (las/), and every format folder
    must be empty before the export starts (driver and .bat);
  - wildscan's export command always carries --crs or --local-frame, or -
    when a stage before it can still write the zone-tagged log -
    --frame-from-workspace, which the driver reads at launch;
  - the tables that live twice (a .bat and the driver that reads its
    output) agree, and the presets are the frame they are named for;
  - remedy (A), owner decision 2026-10-03: --relabel-to pins the export to
    the other hemisphere's twin of the dive's zone, tells the .bat the real
    CRS, relabels EVERY format folder through modules.hemisphere_relabel
    before ANY verification, verifies under the real CRS with the nav
    envelope, and refuses every combination that would relabel the wrong
    survey (not UTM, the local frame, a third --crs, a zone-tagged log
    naming another zone or the twin); a refusal fails the run, the .bat
    tail relabels before its oracle and exits 6 on a refusal and 7 with no
    interpreter, and a value left in a shell never relabels anything;
  - --keep-project / RS_EXPORT_KEEP_PROJECT=1 takes the residual sweep and
    the -save out of what the instance receives (NA167's 6 stray "Model
    N" are an owner question);
  - --mesh-suffix / RS_EXPORT_MESH_SUFFIX names the mesh the OBJ and the
    FBX are exported from (NA167's deliverable is <comp>_Smoothed_Textured,
    the default stays <comp>_Simplified_Textured): letters, digits and
    underscores only, refused before the boot by the driver and the .bat
    alike, and a value left in a shell never reaches the script.

No RealityScan, and no relabel tool: a stand-in that keeps the contract
(modules.hemisphere_relabel.relabel_directory) is put in sys.modules, and
the .bat tail calls a stub interpreter; the tool itself is held by its own
tests. The real oracle runs on synthetic sidecars shaped like the probe's
(NA167 a_obj_t2_r0) where the verdict itself is the subject; a spy stands
in for it where the WIRING is.

Run:  py -3.13 -m pytest testing/test_export_wiring.py
"""
from __future__ import annotations

import logging
import os
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, REPO_ROOT)

import finish_model  # noqa: E402
import run_decimate  # noqa: E402
import wildscan.session as session_mod  # noqa: E402
from modules import export_deliverables as ed  # noqa: E402
from modules import export_oracle  # noqa: E402
from modules import rs_preflight as pf  # noqa: E402
from modules.realityscan_interface.realityscan_cli import (  # noqa: E402
    METADATA_DIR, RealityScanCLI, WorkflowResult)
from testing.test_bat_preflight_gate import (  # noqa: E402
    STATUS, STUB_INTERPRETER, World, _write, windows_only)
from wildscan.session import (Session, build_commands,  # noqa: E402
                              export_frame_args, with_export_frame)
from wildscan.workspace import Workspace  # noqa: E402

SCRIPTS = os.path.join(REPO_ROOT, 'modules', 'realityscan_interface',
                       'RS_CLI', 'Scripts')
CRS = 'epsg:32653'


@pytest.fixture(autouse=True)
def frame_env(monkeypatch):
    """The drivers put the frame on os.environ for their child. Set-then-
    delete registers every name, so what a run leaves is undone, and a
    value in the developer's shell is not what a test reads."""
    for name in ('RS_PROJECT_CRS', 'RS_ALLOW_UNPINNED_CRS',
                 'RS_EXPORT_SKIP_PLY', 'RS_SAVE_PATH', ed.RELABEL_TO_ENV,
                 ed.RELABEL_REASON_ENV, ed.KEEP_PROJECT_ENV,
                 ed.FLIGHT_LOG_ENV, ed.MESH_SUFFIX_ENV):
        monkeypatch.setenv(name, 'x')
        monkeypatch.delenv(name)


class _Stop(Exception):
    """Ends a driver at the step under test."""


class GateSpy:
    def __init__(self, stop=False):
        self.calls = []
        self.stop = stop

    def __call__(self, workflow=None, params=None, **kwargs):
        self.calls.append(workflow)
        if self.stop:
            raise _Stop


class _Store:
    def get(self, *args, **kwargs):
        return None

    def set(self, *args, **kwargs):
        pass

    def ask(self, _section, _key, cli_value, fallback):
        return cli_value if cli_value is not None else fallback


@pytest.fixture
def nothing_built(monkeypatch):
    """Building the launcher or launching anything fails the test."""
    def boom(*args, **kwargs):
        raise AssertionError('RealityScanCLI was built, or a launch was '
                             'attempted, by a run that had to be refused')
    monkeypatch.setattr(RealityScanCLI, '__init__', boom)
    monkeypatch.setattr(RealityScanCLI, 'run_batch_script', boom)
    monkeypatch.setattr(RealityScanCLI, 'run_attach_script', boom)
    spy = GateSpy()
    monkeypatch.setattr(pf, 'gate', spy)
    return spy


class OracleSpy:
    """export_oracle.verify_dir, recorded; `blocked` names the folders
    (by their last path element) it refuses."""

    def __init__(self, blocked=()):
        self.calls = []
        self.blocked = set(blocked)

    def __call__(self, directory, preset=None, **kwargs):
        self.calls.append({'folder': Path(directory).name,
                           'component': Path(directory).parent.name,
                           'preset': os.path.basename(str(preset)),
                           **kwargs})
        refused = Path(directory).name in self.blocked
        findings = [{'severity': 'BLOCK', 'code': 'spy-block',
                     'subject': 'x', 'message': 'SPY-REASON re-export it'}]
        return {'ok': not refused, 'directory': str(directory),
                'files': [{'sidecar': str(Path(directory) / 'm.rsInfo'),
                           'findings': findings if refused else []}],
                'unreal': None,
                'message': f'1 sidecar(s) verified under {directory}'}


# ---------------------------------------------------------------------------
# Synthetic sidecars, shaped like the probe's (NA167 a_obj_t2_r0)
# ---------------------------------------------------------------------------

WKT_53N = ('PROJCS["WGS_1984_UTM_Zone_53N",GEOGCS["GCS_WGS_1984",DATUM['
           '"D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],'
           'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],'
           'PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",'
           '500000.0],PARAMETER["False_Northing",0.0],PARAMETER['
           '"Central_Meridian",135.0],PARAMETER["Scale_Factor",0.9996],'
           'PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]')

# The probe's offset. Its northing is the 53 SOUTH reading of the site:
# 627,054 (the nav) minus the 10,000,000 m southern false northing.
NA167_NORTH = -9372945.93447618
TRUE_NORTH = NA167_NORTH + 10_000_000


def sidecar_text(cs_type='2', north=TRUE_NORTH):
    """A <model>.obj.rsInfo: type 2 records the offset as a
    <transformToModel> ELEMENT (row-major, translation last column), types
    0 and 1 an identity attribute - what the probe saw on disk."""
    if cs_type == '2':
        transform = (f'  <transformToModel>1 0 0 383676.587746766 0 1 0 '
                     f'{north} 0 0 1 -1246.13599098753 0 0 0 1'
                     '</transformToModel>\n')
        attribute = ''
    else:
        transform = ''
        attribute = (' transformToModel="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"')
    return (
        '<Model globalCoordinateSystem="+proj=utm +zone=53 +datum=WGS84 '
        '+units=m +no_defs"\n'
        '   globalCoordinateSystemName="epsg:32653 - WGS 84 / UTM zone 53N" '
        f'exportCoordinateSystemType="{cs_type}"{attribute}\n'
        '   componentId="{0033F17D-B8D8-4552-8102-0A8E3C4C2E5A}">\n'
        f'  <globalCoordinateSystemWkt>{WKT_53N}</globalCoordinateSystemWkt>\n'
        + transform +
        '  <Header magic="5786959" version="2"/>\n'
        '</Model>\n'
        '<ModelExport exportBinary="1" exportInfoFile="1" exportVertices="1" '
        'exportVertexColors="0" exportVertexNormals="0" exportTriangles="1" '
        f'tileType="2" exportCoordinateSystemType="{cs_type}" '
        'settingsAnchor="0 0 0" settingsRotation="0 0 0" '
        'settingsScale="1 1 1" formatAndVersionUID="obj 000 " '
        'exportModelByParts="0" numberAsciiFormatting="2" '
        'exportedLayerCount="1">\n'
        '  <Header magic="5786949" version="6"/>\n'
        '  <Layer0 type="1" textureLayerIndex="0" textureExtension="jpg" '
        'mapQualityToColor="0"/>\n'
        '</ModelExport>\n')


def preset_text(cs_type='2'):
    keys = [('MvsExportcoordinatesystemtype', cs_type),
            ('MvsExportTransformationPreset', 'Custom'),
            ('MvsExportRotationX', '0.0'), ('MvsExportRotationY', '0.0'),
            ('MvsExportRotationZ', '0.0'), ('MvsExportScaleX', '1.0'),
            ('MvsExportScaleY', '1.0'), ('MvsExportScaleZ', '1.0'),
            ('MvsExportMoveX', '0.0'), ('MvsExportMoveY', '0.0'),
            ('MvsExportMoveZ', '0.0'), ('MvsMeshExportByParts', '0'),
            ('MvsMeshExportNormals', 'false'),
            ('MvsMeshExportNumberFormat', '2'),
            ('MvsMeshExportInfoFile', 'true'),
            ('MvsMeshExportTileType', '2'),
            ('MvsMeshExportTexturing', 'true'),
            ('MvsMeshExportTexturing_Color8_0', 'true'),
            ('MvsMeshExportTexturing_Normal_0', 'false'),
            ('MvsMeshExportTexturing_Unwrap_0', 'false')]
    return ('<Configuration id="{2D5793BC-A65D-4318-A1B9-A05044608385}">\n'
            + ''.join(f'  <entry key="{k}" value="{v}"/>\n' for k, v in keys)
            + '</Configuration>\n')


OBJ = '# 3 vertices, 1 faces\nv -1 -1 0\nv 1 -1 0\nv 0 1 0\nf 1 2 3\n'
FLIGHT_LOG = ('filename;X (East);Y (North);Z (Altitude)\n'
              'a.jpg;383600.0;627000.0;-1230.0\n'
              'b.jpg;383750.0;627100.0;-1225.0\n')


def write_export(folder: Path, name='c', cs_type='2', north=TRUE_NORTH,
                 sidecar=True) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f'{name}.obj').write_text(OBJ, encoding='ascii')
    if sidecar:
        (folder / f'{name}.obj.rsInfo').write_text(
            sidecar_text(cs_type, north), encoding='ascii')
    return folder / f'{name}.obj'


def write_preset(path: Path, cs_type='2') -> Path:
    path.write_text(preset_text(cs_type), encoding='ascii')
    return path


# ===========================================================================
# resolve_frame: what every driver starts from
# ===========================================================================

def test_a_georeferenced_export_with_no_crs_is_refused_naming_both_remedies():
    with pytest.raises(ed.FrameError) as refused:
        ed.resolve_frame(env={})
    message = str(refused.value)
    assert '--crs' in message and '--local-frame' in message
    assert 'RS_PROJECT_CRS' in message


def test_the_crs_comes_from_the_flag_the_tagged_log_or_the_environment(
        tmp_path):
    assert ed.resolve_frame(crs='EPSG:32653', env={}).crs == CRS
    assert ed.resolve_frame(env={'RS_PROJECT_CRS': ' epsg:32653 '}).crs == CRS
    log = tmp_path / 'flight_log_53N_UTM.txt'
    log.write_text(FLIGHT_LOG, encoding='ascii')
    frame = ed.resolve_frame(flight_log=str(log),
                             env={'RS_PROJECT_CRS': 'epsg:32757'})
    # A zone-tagged log overrides an inherited RS_PROJECT_CRS (it always
    # has) and gives the nav envelope.
    assert frame.crs == CRS and not frame.local
    assert frame.nav_envelope['north'] == (627000.0, 627100.0)


def test_an_untagged_flight_log_bounds_the_offset_and_names_no_crs(tmp_path):
    """NA167's raw/nav/flight_log_53N.txt has no _UTM tag."""
    log = tmp_path / 'flight_log_53N.txt'
    log.write_text(FLIGHT_LOG, encoding='ascii')
    with pytest.raises(ed.FrameError, match='names no UTM zone'):
        ed.resolve_frame(flight_log=str(log), env={})
    frame = ed.resolve_frame(crs=CRS, flight_log=str(log), env={})
    assert frame.crs == CRS and frame.nav_envelope is not None


def test_a_crs_that_disagrees_with_the_flight_log_is_refused(tmp_path):
    log = tmp_path / 'flight_log_53N_UTM.txt'
    log.write_text(FLIGHT_LOG, encoding='ascii')
    with pytest.raises(ed.FrameError, match='disagrees'):
        ed.resolve_frame(crs='epsg:32753', flight_log=str(log), env={})


@pytest.mark.parametrize('crs', ['epsg:32653 & del x', '32653', 'epsg 32653',
                                 'epsg:"32653"'])
def test_a_crs_that_would_be_run_as_cmd_syntax_is_refused(crs):
    """It reaches the .bat through the environment and is expanded
    unquoted on a command line."""
    with pytest.raises(ed.FrameError, match='authority:id'):
        ed.resolve_frame(crs=crs, env={})


def test_the_local_frame_needs_no_crs_and_is_the_one_variable():
    frame = ed.resolve_frame(local_frame=True, env={})
    assert frame.local and frame.crs is None
    env = {'RS_PROJECT_CRS': 'stale'}
    ed.apply_frame(frame, env)
    assert env == {'RS_ALLOW_UNPINNED_CRS': '1'}
    # ... and a georeferenced frame takes a stray one out of the child's
    # environment: "set ONLY by --local-frame".
    env = {'RS_ALLOW_UNPINNED_CRS': '1'}
    ed.apply_frame(ed.resolve_frame(crs=CRS, env={}), env)
    assert env == {'RS_PROJECT_CRS': CRS}


@pytest.mark.parametrize('value', ['1', '1 ', ' 1', '1\t', '1 1', 'yes',
                                   'true', '0', '', '01'])
def test_the_driver_and_the_gate_read_the_frame_variable_alike(value):
    """The gate checks the profile the script will export with; a reading
    of its own would check one frame's presets while the run used the
    other's."""
    env = {'RS_ALLOW_UNPINNED_CRS': value}
    assert ed.local_frame_declared(env) == (
        pf.export_frame(env) == pf.FRAME_LOCAL)
    assert pf.LOCAL_FRAME_ENV == ed.LOCAL_FRAME_ENV


@pytest.mark.parametrize('cs_type,frame', [('0', 'local'),
                                           ('1', 'georeferenced'),
                                           ('2', 'georeferenced')])
def test_a_preset_frame_is_read_from_its_coordinate_type(tmp_path, cs_type,
                                                         frame):
    assert ed.preset_frame(str(write_preset(tmp_path / 'P.xml', cs_type))) \
        == frame


@pytest.mark.parametrize('body', [
    '<entry key="MvsExportcoordinatesystemtype" value="3"/>',
    '<entry key="MvsExportScaleX" value="1.0"/>'])
def test_a_preset_whose_frame_cannot_be_told_is_refused(tmp_path, body):
    preset = tmp_path / 'P.xml'
    preset.write_text(f'<Configuration>\n  {body}\n</Configuration>\n',
                      encoding='ascii')
    with pytest.raises(ed.FrameError, match='MvsExportcoordinatesystemtype'):
        ed.preset_frame(str(preset))


# ===========================================================================
# export_deliverables.py
# ===========================================================================

def _ed_argv(tmp_path, *extra):
    project = tmp_path / 'Assembly.rsproj'
    project.write_bytes(b'p')
    names = tmp_path / 'components.names'
    names.write_text('c0\n', encoding='utf-8')
    return ['export_deliverables.py', '--project', str(project),
            '--exports', str(tmp_path / 'exports'), '--names', str(names),
            *extra]


def _make_kinds(exports: Path, kinds, comp='c0'):
    for kind in kinds:
        folder = exports / comp / kind
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f'{comp}.{kind}').write_bytes(b'x')


def test_export_deliverables_refuses_an_unpinned_export_before_anything(
        tmp_path, monkeypatch, caplog, nothing_built):
    monkeypatch.setattr(sys, 'argv', _ed_argv(tmp_path))
    with caplog.at_level(logging.ERROR):
        assert ed.main() == 1
    assert nothing_built.calls == [], 'the gate was asked'
    assert '--crs' in caplog.text and '--local-frame' in caplog.text
    assert 'NOT started' in caplog.text
    assert 'RS_PROJECT_CRS' not in os.environ


class ExportRun:
    """export_deliverables.main() with the workflow stubbed: it returns
    `code` and leaves `kinds` on disk (or whatever `write` writes); the
    environment the workflow would have inherited is kept."""

    def __init__(self, tmp_path, monkeypatch, code=0, kinds=ed.EXPORT_KINDS,
                 oracle=None, write=None):
        self.env = None
        self.exports = tmp_path / 'exports'
        self.oracle = oracle or OracleSpy()
        self.tmp_path = tmp_path

        def run_export(project, exports_dir, names_file, **kwargs):
            self.env = dict(os.environ)
            if write is None:
                _make_kinds(Path(exports_dir), kinds)
            else:
                write(Path(exports_dir))
            return WorkflowResult(code == 0, code, 'log.txt', '', [], 60.0)

        monkeypatch.setattr(ed, 'run_export', run_export)
        monkeypatch.setattr(ed, 'SettingsStore', lambda *a, **k: _Store())
        monkeypatch.setattr(ed.export_oracle, 'verify_dir', self.oracle)
        self.monkeypatch = monkeypatch

    def main(self, *extra):
        self.monkeypatch.setattr(sys, 'argv', _ed_argv(self.tmp_path, *extra))
        return ed.main()


def test_the_georeferenced_run_pins_its_crs_and_verifies_every_folder(
        tmp_path, monkeypatch, caplog):
    monkeypatch.setenv('RS_ALLOW_UNPINNED_CRS', '1')   # a stray shell value
    run = ExportRun(tmp_path, monkeypatch)
    with caplog.at_level(logging.INFO):
        assert run.main('--crs', 'EPSG:32653') == 0

    assert run.env['RS_PROJECT_CRS'] == CRS
    assert 'RS_ALLOW_UNPINNED_CRS' not in run.env, \
        'a stray RS_ALLOW_UNPINNED_CRS turned a georeferenced export local'
    seen = {(c['folder'], c['preset'], c['expect_type']) for c in run.oracle.calls}
    assert seen == {('obj', 'ModelExportParamsOBJ_NiraParts.xml', '2'),
                    ('fbx', 'ModelExportParamsFBX_Parts.xml', '2'),
                    ('ply', 'ModelExportParamsPLY_DensePoints.xml', '2'),
                    ('las', 'ModelExportParamsLAS_ProjectOutput.xml', '1')}
    assert all(c['crs'] == CRS and c['allow_local'] is False
               for c in run.oracle.calls)
    assert 'FRAME: georeferenced in epsg:32653' in caplog.text


def test_the_local_frame_selects_the_local_profile_and_allow_local(
        tmp_path, monkeypatch, caplog):
    run = ExportRun(tmp_path, monkeypatch, kinds=('obj', 'fbx', 'ply'))
    with caplog.at_level(logging.INFO):
        assert run.main('--local-frame') == 0

    assert run.env['RS_ALLOW_UNPINNED_CRS'] == '1'
    assert 'RS_PROJECT_CRS' not in run.env
    seen = {(c['folder'], c['preset'], c['expect_type']) for c in run.oracle.calls}
    assert seen == {('obj', 'ModelExportParamsLocal_OBJ_Parts.xml', '0'),
                    ('fbx', 'ModelExportParamsLocal_FBX_Parts.xml', '0'),
                    ('ply', 'ModelExportParamsLocal_PLY_DensePoints.xml', '0')}
    assert all(c['allow_local'] is True for c in run.oracle.calls)
    assert 'FRAME: LOCAL' in caplog.text and 'NOT publishable' in caplog.text


def test_an_oracle_block_fails_the_export_and_leaves_the_files(
        tmp_path, monkeypatch, caplog):
    run = ExportRun(tmp_path, monkeypatch, oracle=OracleSpy(blocked={'las'}))
    with caplog.at_level(logging.INFO):
        assert run.main('--crs', CRS) == 1
    assert 'NOT A DELIVERABLE' in caplog.text and 'c0/las' in caplog.text
    assert 'SPY-REASON re-export it' in caplog.text, \
        "the oracle's own reason is the operator's only account"
    assert (run.exports / 'c0' / 'las' / 'c0.las').is_file()


def test_the_las_is_part_of_the_census(tmp_path, monkeypatch, caplog):
    run = ExportRun(tmp_path, monkeypatch, kinds=('obj', 'fbx', 'ply'))
    with caplog.at_level(logging.ERROR):
        assert run.main('--crs', CRS) == 1
    assert 'c0/las' in caplog.text
    assert run.oracle.calls == [], 'the census refuses before the oracle'


@pytest.mark.parametrize('code,verified,expected', [
    (ed.EXIT_EXPORT_UNVERIFIED, True, 0),    # exported, no interpreter
    (ed.EXIT_EXPORT_UNVERIFIED, False, 1),
    (ed.EXIT_EXPORT_BLOCKED, True, 1),       # the tail blocked: fail closed
    (ed.EXIT_EXPORT_BLOCKED, False, 1),
    (1, True, 1),                            # the workflow failed
])
def test_the_driver_reads_the_tail_codes_of_the_bat(
        tmp_path, monkeypatch, code, verified, expected):
    oracle = OracleSpy(blocked=() if verified else {'obj'})
    run = ExportRun(tmp_path, monkeypatch, code=code, oracle=oracle)
    assert run.main('--crs', CRS) == expected
    assert bool(oracle.calls) == (code != 1), \
        'only an export that ran is verified'


# ===========================================================================
# Remedy (A): --relabel-to (owner decision 2026-10-03)
# ===========================================================================

TWIN = 'epsg:32753'
# Every relabel names why THIS dive is relabelled: there is no default
# (review 2026-10-03 - one naming NA167's decision went into any dive's
# record).
REASON = ('owner decision 2026-10-03, remedy (A), FINDINGS 2026-10-03 '
          '[NA167 H2075]')

# What a 32753 export wrote (<NA167>/_run/relabel_proof_2026-10-03,
# cases/048/obj): the PROJ string as a CHILD ELEMENT, the 53S name and WKT,
# and the nav's own northing in the offset, after RealityScan's "-0".
WKT_53S = WKT_53N.replace('Zone_53N', 'Zone_53S').replace(
    '"False_Northing",0.0', '"False_Northing",10000000.0')


def sidecar_text_53s():
    return (
        '<Model globalCoordinateSystemName="epsg:32753 - WGS 84 / UTM zone '
        '53S" exportCoordinateSystemType="2"\n'
        '   componentId="{0033F17D-B8D8-4552-8102-0A8E3C4C2E5A}">\n'
        '  <globalCoordinateSystem>+proj=utm +zone=53 +south +datum=WGS84 '
        '+units=m +no_defs</globalCoordinateSystem>\n'
        f'  <globalCoordinateSystemWkt>{WKT_53S}</globalCoordinateSystemWkt>\n'
        '  <transformToModel>1 0 0 383676.587746766 0 1 -0 627054.065523816 '
        '0 0 1 -1246.13599098753 0 0 0 1</transformToModel>\n'
        '  <Header magic="5786959" version="2"/>\n'
        '</Model>\n' + sidecar_text('2').split('</Model>\n', 1)[1])


class FakeRelabel:
    """modules.hemisphere_relabel as the contract states it, recorded into
    a shared event list. `refuse` names folders (last path element) it
    returns ok False for, `raises` those it raises RelabelError on;
    `rewrite(folder)` does the editing when a test needs real files."""

    class RelabelError(RuntimeError):
        pass

    def __init__(self, events=None, refuse=(), raises=(), verified=True,
                 changed=True, rewrite=None, partial=False, problems=()):
        self.events = [] if events is None else events
        self.calls = []
        self.refuse, self.raises = set(refuse), set(raises)
        self.verified, self.changed, self.rewrite = verified, changed, rewrite
        self.partial = partial
        self.problems = list(problems)
        self.preflights = []

    def preflight(self, from_crs, to_crs, *, labels_from=None, epsg_xml=None):
        self.preflights.append((from_crs, to_crs))
        self.events.append(('preflight', to_crs))
        return list(self.problems)

    def relabel_directory(self, directory, from_crs, to_crs, *, reason,
                          nav_envelope=None, dry_run=False, logger=None,
                          dive_crs=None, when=None):
        folder = Path(directory)
        self.calls.append({'folder': folder.name,
                           'component': folder.parent.name,
                           'from': from_crs, 'to': to_crs, 'reason': reason,
                           'nav_envelope': nav_envelope,
                           'dry_run': dry_run, 'dive_crs': dive_crs,
                           'when': when})
        self.events.append(('relabel', folder.name))
        if folder.name in self.raises:
            raise self.RelabelError(f'RELABEL-RAISED {folder.name}')
        refused = folder.name in self.refuse
        if self.rewrite is not None and not refused:
            self.rewrite(folder)
        return {'ok': not refused and not self.partial,
                'directory': str(folder),
                'from': from_crs.upper(), 'to': to_crs.upper(),
                'files': [{'path': str(folder / 'm.rsInfo'), 'kind': 'rsinfo',
                           'changed': self.changed and not refused,
                           'sha256_before': 'a', 'sha256_after': 'b'}],
                'record': str(folder / 'hemisphere_relabel.json'),
                'verified': self.verified and not refused,
                'already': not self.changed,
                'rollback_failed': self.partial,
                'message': f'RELABEL-SAYS {folder.name}'}


class OrderedOracle(OracleSpy):
    """OracleSpy that also records into the relabel's event list."""

    def __init__(self, events, blocked=()):
        super().__init__(blocked)
        self.events = events

    def __call__(self, directory, preset=None, **kwargs):
        self.events.append(('oracle', Path(directory).name))
        return super().__call__(directory, preset, **kwargs)


@pytest.fixture
def fake_relabel(monkeypatch):
    """Install a FakeRelabel behind the driver's own seam
    (export_deliverables.relabel_tool) - not in sys.modules, where the
    export oracle would find it too: the oracle reads the real tool's
    records (export_oracle.relabel_findings)."""
    def install(fake):
        monkeypatch.setattr(ed, 'relabel_tool', lambda: fake)
        return fake
    return install


def test_the_driver_calls_the_real_tool_by_its_own_signature():
    """The stand-in above keeps the contract; this holds the driver's call
    (relabel_folder) to the real modules.hemisphere_relabel."""
    import inspect
    real = inspect.signature(ed.relabel_tool().relabel_directory)
    real.bind(Path('d'), TWIN, CRS, reason='r', nav_envelope=None,
              logger=None, dive_crs=None, when='w')
    assert inspect.signature(FakeRelabel.relabel_directory).parameters.keys() \
        - {'self'} <= real.parameters.keys()
    preflight = inspect.signature(ed.relabel_tool().preflight)
    preflight.bind(TWIN, CRS)
    assert inspect.signature(FakeRelabel.preflight).parameters.keys() \
        - {'self'} <= preflight.parameters.keys()


def test_the_driver_and_the_tool_name_the_same_twin_for_every_zone():
    """export_deliverables.utm_twin pins the export; the tool's twin_crs is
    what it relabels from. Two tables of 120 codes must not drift."""
    tool = ed.relabel_tool()
    for zone in range(1, 61):
        for real in (f'epsg:326{zone:02d}', f'epsg:327{zone:02d}'):
            assert ed.utm_twin(real) == tool.twin_crs(real), real


def _log(tmp_path, name='flight_log_53N.txt'):
    """NA167's raw/nav/flight_log_53N.txt is UNTAGGED: no _UTM suffix."""
    log = tmp_path / name
    log.write_text(FLIGHT_LOG, encoding='ascii')
    return str(log)


@pytest.mark.parametrize('real,twin', [
    ('epsg:32653', 'epsg:32753'), ('EPSG:32753', 'epsg:32653'),
    (' epsg:32601 ', 'epsg:32701'), ('epsg:32760', 'epsg:32660')])
def test_the_twin_is_the_same_zone_in_the_other_hemisphere(real, twin):
    assert ed.utm_twin(real) == twin
    assert ed.utm_twin(twin) == real.strip().lower()


@pytest.mark.parametrize('crs', ['epsg:32600', 'epsg:32661', 'epsg:32761',
                                 'epsg:4326', 'epsg:3857', 'epsg:326531',
                                 '32653', 'epsg:32653 & x', ''])
def test_only_a_wgs84_utm_zone_has_a_twin(crs):
    with pytest.raises(ed.FrameError, match='not a WGS 84 UTM zone'):
        ed.utm_twin(crs)


def test_the_relabel_frame_is_the_twin_and_the_untagged_log_bounds_it(
        tmp_path):
    frame, relabel = ed.resolve_relabel('EPSG:32653', flight_log=_log(
        tmp_path), reason=REASON)
    assert frame == ed.ExportFrame(local=False, crs=TWIN,
                                   flight_log=frame.flight_log,
                                   nav_envelope=frame.nav_envelope)
    assert frame.nav_envelope['north'] == (627000.0, 627100.0)
    assert frame.log_crs is None, 'an untagged log names no CRS'
    assert relabel == ed.Relabel(TWIN, CRS, REASON)
    verify = relabel.verify_frame(frame)
    assert verify.crs == CRS and verify.nav_envelope == frame.nav_envelope
    # --crs may name either half; a log tagged with the REAL zone agrees.
    for crs in (CRS, TWIN, 'EPSG:32753'):
        assert ed.resolve_relabel(CRS, crs=crs, flight_log=_log(tmp_path),
                                  reason=REASON)[0].crs == TWIN
    tagged = _log(tmp_path, 'flight_log_53N_UTM.txt')
    frame, _ = ed.resolve_relabel(CRS, flight_log=tagged, reason=REASON)
    assert frame.crs == TWIN and frame.log_crs == 'EPSG:32653'


@pytest.mark.parametrize('reason', [
    'has "quotes"', '100%', 'a ^ b', 'bang!', 'a & b', 'a | b', 'a < b',
    'a > b', 'caf' + chr(0xe9), 'line\nbreak', '   ', 'x' * 401])
def test_a_relabel_reason_cmd_would_act_on_is_refused(reason):
    """It reaches the .bat through RS_EXPORT_RELABEL_REASON, which hands it
    on by name; but repeating a relabel by hand quotes it on a cmd line
    (--reason "...", hard rule 8), and it goes into every record."""
    with pytest.raises(ed.FrameError, match='relabel-reason'):
        ed.check_relabel_reason(reason)


def test_a_relabel_needs_its_reason_and_its_flight_log(tmp_path):
    """Review 2026-10-03. A default reason named NA167's decision in the
    record of any dive relabelled without one. And without the flight log
    a wrong zone relabelled clean: --relabel-to epsg:32654 for the zone 53
    dive pins 32754, and relabelled 32654 the survey lies 600 km east,
    inside that code's area of use - only the nav envelope catches it."""
    assert not hasattr(ed, 'DEFAULT_RELABEL_REASON')
    for reason in (None, '', '   '):
        with pytest.raises(ed.FrameError, match='needs --relabel-reason'):
            ed.check_relabel_reason(reason)
        with pytest.raises(ed.FrameError, match='needs --relabel-reason'):
            ed.resolve_relabel(CRS, flight_log=_log(tmp_path), reason=reason)
    for missing in (None, ''):
        with pytest.raises(ed.FrameError,
                           match="needs the dive's --flight-log"):
            ed.resolve_relabel('epsg:32654', flight_log=missing,
                               reason=REASON)
    assert ed.check_relabel_reason(' why: (A), x;y=z ') == 'why: (A), x;y=z'


def test_relabel_pins_the_twin_for_the_child_and_verifies_under_the_real_crs(
        tmp_path, monkeypatch, caplog, fake_relabel):
    events = []
    fake = fake_relabel(FakeRelabel(events))
    run = ExportRun(tmp_path, monkeypatch, oracle=OrderedOracle(events))
    with caplog.at_level(logging.INFO):
        assert run.main('--relabel-to', 'EPSG:32653',
                        '--flight-log', _log(tmp_path),
                        '--relabel-reason', REASON) == 0

    # The child exports in the twin and is told the real CRS, why, and the
    # flight log - absolute: the .bat calls the tool from the checkout root.
    assert run.env['RS_PROJECT_CRS'] == TWIN
    assert run.env[ed.RELABEL_TO_ENV] == CRS
    assert run.env[ed.RELABEL_REASON_ENV] == REASON
    assert run.env[ed.FLIGHT_LOG_ENV] == os.path.abspath(_log(tmp_path))
    assert 'RS_ALLOW_UNPINNED_CRS' not in run.env
    # The tool said it could run here before anything was built; every
    # format folder is relabelled, BEFORE any of them is verified.
    kinds = list(ed.EXPORT_KINDS)
    assert events == [('preflight', CRS)] + \
        [('relabel', k) for k in kinds] + [('oracle', k) for k in kinds]
    assert fake.preflights == [(TWIN, CRS)]
    for call in fake.calls:
        assert (call['from'], call['to']) == (TWIN, CRS)
        assert call['reason'] == REASON
        assert call['nav_envelope']['north'] == (627000.0, 627100.0)
        assert call['dry_run'] is False and call['component'] == 'c0'
        # An untagged log carries no zone; the clock is read by the CLI.
        assert call['dive_crs'] is None
        assert re.fullmatch(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d.*', call['when'])
    # ... and verified under the REAL CRS, with the nav envelope.
    for call in run.oracle.calls:
        assert call['crs'] == CRS and call['allow_local'] is False
        assert call['nav_envelope']['north'] == (627000.0, 627100.0)
    assert 'RELABEL (owner decision 2026-10-03' in caplog.text
    assert 'RELABELLED by owner decision' in caplog.text


def test_the_relabel_reason_is_the_one_given(tmp_path, monkeypatch,
                                            fake_relabel):
    fake = fake_relabel(FakeRelabel())
    run = ExportRun(tmp_path, monkeypatch)
    assert run.main('--relabel-to', CRS, '--flight-log', _log(tmp_path),
                    '--relabel-reason', 'owner, 2026-10-04: dive 2 too') == 0
    assert run.env[ed.RELABEL_REASON_ENV] == 'owner, 2026-10-04: dive 2 too'
    assert {c['reason'] for c in fake.calls} == \
        {'owner, 2026-10-04: dive 2 too'}


@pytest.mark.parametrize('missing,said', [
    ('--flight-log', "needs the dive's --flight-log"),
    ('--relabel-reason', 'needs --relabel-reason')])
def test_a_relabel_without_its_flight_log_or_reason_is_refused_first(
        tmp_path, monkeypatch, caplog, nothing_built, fake_relabel, missing,
        said):
    """The run that relabelled a wrong zone clean, and the run whose
    record would have carried another dive's reason, never start."""
    fake = fake_relabel(FakeRelabel())
    given = {'--flight-log': _log(tmp_path), '--relabel-reason': REASON}
    given.pop(missing)
    flags = ['--relabel-to', 'epsg:32654'] + [
        part for pair in given.items() for part in pair]
    monkeypatch.setattr(sys, 'argv', _ed_argv(tmp_path, *flags))
    with caplog.at_level(logging.ERROR):
        assert ed.main() == 1
    text = ' '.join(caplog.text.split())
    assert said in text and 'NOT started' in text
    assert nothing_built.calls == [] and fake.calls == []
    assert fake.preflights == []
    for name in ('RS_PROJECT_CRS', ed.RELABEL_TO_ENV, ed.FLIGHT_LOG_ENV):
        assert name not in os.environ


def test_the_relabel_hands_the_tool_the_zone_tag_of_the_flight_log(
        tmp_path, monkeypatch, fake_relabel):
    """A zone-tagged log naming the target is what settles an export that
    is a plausible place under both labels (hemisphere_relabel.
    _position_check); dropped, such a dive is refused after the whole
    export."""
    fake = fake_relabel(FakeRelabel())
    run = ExportRun(tmp_path, monkeypatch)
    assert run.main('--relabel-to', CRS, '--flight-log',
                    _log(tmp_path, 'flight_log_53N_UTM.txt'),
                    '--relabel-reason', REASON) == 0
    assert fake.calls
    assert {call['dive_crs'] for call in fake.calls} == {'EPSG:32653'}


@pytest.mark.parametrize('flags,said', [
    (['--relabel-to', 'epsg:4326'], 'not a WGS 84 UTM zone'),
    (['--relabel-to', 'epsg:32653', '--local-frame'], 'no hemisphere'),
    (['--relabel-to', 'epsg:32653', '--crs', 'epsg:32654'],
     'neither epsg:32653'),
    (['--relabel-to', 'epsg:32653', '--flight-log',
      'LOG:flight_log_54N_UTM.txt'], 'names epsg:32654'),
    # The log names the TWIN (band M is southern): the dive is there, the
    # alignment is right, and a relabel would move a correct survey
    # (FINDINGS 2026-10-02, two different mistakes).
    (['--relabel-to', 'epsg:32653', '--flight-log',
      'LOG:flight_log_53M_UTM.txt'], 'do NOT relabel'),
    (['--relabel-to', 'epsg:32653', '--flight-log',
      'LOG:flight_log_53N.txt', '--relabel-reason', 'say "no"'],
     'hard rule 8'),
])
def test_a_relabel_that_would_label_the_wrong_survey_is_refused_first(
        tmp_path, monkeypatch, caplog, nothing_built, fake_relabel, flags,
        said):
    fake = fake_relabel(FakeRelabel())
    flags = [_log(tmp_path, flag[4:]) if flag.startswith('LOG:') else flag
             for flag in flags]
    monkeypatch.setattr(sys, 'argv', _ed_argv(tmp_path, *flags))
    with caplog.at_level(logging.ERROR):
        assert ed.main() == 1
    assert said in ' '.join(caplog.text.split())
    assert 'NOT started' in caplog.text
    assert nothing_built.calls == [] and fake.calls == []
    for name in ('RS_PROJECT_CRS', ed.RELABEL_TO_ENV, ed.RELABEL_REASON_ENV):
        assert name not in os.environ


@pytest.mark.parametrize('flags', [
    ['--relabel-to', CRS, '--frame-from-workspace', 'WS'],
    ['--crs', CRS, '--relabel-reason', 'why'],
])
def test_relabel_flags_out_of_their_place_are_a_usage_error(
        tmp_path, monkeypatch, nothing_built, fake_relabel, flags):
    fake_relabel(FakeRelabel())
    flags = [str(tmp_path) if flag == 'WS' else flag for flag in flags]
    monkeypatch.setattr(sys, 'argv', _ed_argv(tmp_path, *flags))
    with pytest.raises(SystemExit) as refused:
        ed.main()
    assert refused.value.code == 2 and nothing_built.calls == []


def test_the_relabel_tool_must_load_before_anything_starts(
        tmp_path, monkeypatch, caplog, nothing_built):
    """Found missing after the export, it would leave hours of files
    labelled with the twin."""
    monkeypatch.setitem(sys.modules, ed.RELABEL_MODULE, None)
    monkeypatch.setattr(sys, 'argv', _ed_argv(
        tmp_path, '--relabel-to', CRS, '--flight-log', _log(tmp_path),
        '--relabel-reason', REASON))
    with caplog.at_level(logging.ERROR):
        assert ed.main() == 1
    assert ed.RELABEL_MODULE in caplog.text and 'NOT started' in caplog.text
    assert nothing_built.calls == []


@pytest.mark.parametrize('how', ['refused', 'raised', 'unverified',
                                 'partial'])
def test_a_relabel_refusal_fails_the_run_before_the_oracle(
        tmp_path, monkeypatch, caplog, fake_relabel, how):
    fake = fake_relabel(FakeRelabel(
        refuse={'las'} if how == 'refused' else (),
        raises={'fbx'} if how == 'raised' else (),
        verified=how != 'unverified', partial=how == 'partial'))
    run = ExportRun(tmp_path, monkeypatch)
    with caplog.at_level(logging.INFO):
        assert run.main('--relabel-to', CRS, '--flight-log', _log(tmp_path),
                        '--relabel-reason', REASON) == 1
    text = ' '.join(caplog.text.split())
    assert 'NOT A DELIVERABLE: the relabel REFUSED' in text
    assert run.oracle.calls == [], 'an unrelabelled folder was verified'
    # Every folder was tried, so the log holds every reason at once.
    assert [c['folder'] for c in fake.calls] == list(ed.EXPORT_KINDS)
    if how == 'refused':
        assert 'c0/las' in text and 'RELABEL-SAYS las' in text
    elif how == 'raised':
        assert 'c0/fbx' in text and 'RELABEL-RAISED fbx' in text
    elif how == 'partial':
        assert 'NOT rolled back' in text
    else:
        assert 'NOT verified by the tool' in text
    assert '--undo' in text and TWIN in text
    for kind in ed.EXPORT_KINDS:
        assert (run.exports / 'c0' / kind / f'c0.{kind}').is_file()


@pytest.mark.parametrize('code,changed,expected,said', [
    (0, False, 0, None),                       # the tail relabelled: no-op
    (0, True, 0, 'its tail did not relabel'),  # it did not: done here
    (ed.EXIT_EXPORT_UNVERIFIED, True, 0, 'relabelling and verifying here'),
    (ed.EXIT_EXPORT_BLOCKED, False, 1, 'relabel or export oracle refused'),
    (1, False, 1, None),                       # the workflow failed
])
def test_the_driver_reads_the_tail_codes_of_a_relabel_run(
        tmp_path, monkeypatch, caplog, fake_relabel, code, changed,
        expected, said):
    fake = fake_relabel(FakeRelabel(changed=changed))
    run = ExportRun(tmp_path, monkeypatch, code=code)
    with caplog.at_level(logging.INFO):
        assert run.main('--relabel-to', CRS, '--flight-log', _log(tmp_path),
                        '--relabel-reason', REASON) == expected
    assert bool(fake.calls) == (code != 1), \
        'only an export that ran is relabelled'
    if said:
        assert said in ' '.join(caplog.text.split())


def test_a_relabel_variable_left_in_a_shell_never_relabels(
        tmp_path, monkeypatch, fake_relabel):
    """Only --relabel-to on the command line turns it on."""
    monkeypatch.setenv(ed.RELABEL_TO_ENV, CRS)
    monkeypatch.setenv(ed.RELABEL_REASON_ENV, 'stale')
    monkeypatch.setenv(ed.FLIGHT_LOG_ENV, str(tmp_path / 'stale.txt'))
    fake = fake_relabel(FakeRelabel())
    run = ExportRun(tmp_path, monkeypatch)
    assert run.main('--crs', CRS) == 0
    assert ed.RELABEL_TO_ENV not in run.env
    assert ed.RELABEL_REASON_ENV not in run.env
    assert ed.FLIGHT_LOG_ENV not in run.env
    assert run.env['RS_PROJECT_CRS'] == CRS and fake.calls == []
    assert fake.preflights == []


def test_a_relabel_that_could_not_run_here_is_refused_before_the_boot(
        tmp_path, monkeypatch, caplog, nothing_built, fake_relabel):
    """hemisphere_relabel.preflight: found after the export, a missing
    epsg.xml or pyproj would leave every deliverable labelled with the
    twin, hours later."""
    fake = fake_relabel(FakeRelabel(problems=['EPSG-XML-MISSING']))
    monkeypatch.setattr(sys, 'argv', _ed_argv(
        tmp_path, '--relabel-to', CRS, '--flight-log', _log(tmp_path),
        '--relabel-reason', REASON))
    with caplog.at_level(logging.ERROR):
        assert ed.main() == 1
    text = ' '.join(caplog.text.split())
    assert 'could not run on this machine: EPSG-XML-MISSING' in text
    assert 'NOT started' in text
    assert nothing_built.calls == [] and fake.calls == []
    assert fake.preflights == [(TWIN, CRS)]


@pytest.mark.parametrize('name', ['flight_log_100%.txt', 'flight^log.txt'])
def test_a_flight_log_path_cmd_would_rewrite_is_refused_under_a_relabel(
        tmp_path, monkeypatch, caplog, nothing_built, fake_relabel, name):
    """The .bat tail quotes RS_EXPORT_FLIGHT_LOG on a `call` line, where
    % is expanded twice and ^ doubled."""
    fake = fake_relabel(FakeRelabel())
    monkeypatch.setattr(sys, 'argv', _ed_argv(
        tmp_path, '--relabel-to', CRS, '--flight-log', _log(tmp_path, name),
        '--relabel-reason', REASON))
    with caplog.at_level(logging.ERROR):
        assert ed.main() == 1
    assert 'hard rule 8' in caplog.text and 'NOT started' in caplog.text
    assert nothing_built.calls == [] and fake.calls == []
    assert ed.FLIGHT_LOG_ENV not in os.environ


@pytest.mark.parametrize('rewrites,expected', [(True, 0), (False, 1)])
def test_the_real_oracle_judges_the_relabelled_files_under_the_real_crs(
        tmp_path, monkeypatch, caplog, fake_relabel, rewrites, expected):
    """The stub export writes what a 32753 export wrote on 2026-10-03; a
    stand-in relabel rewrites it to the native 53N sidecar of the
    2026-10-02 probe (the tool's own tests hold the real edit). The real
    oracle then passes it under epsg:32653 inside the nav envelope - which
    it could not do judging in the twin - and a relabel that reports
    success and changed nothing is still caught by it."""
    preset = write_preset(tmp_path / 'P.xml')
    monkeypatch.setattr(ed, 'deliverable_presets', lambda local, md=None: {
        kind: (str(preset), '2') for kind in ed.EXPORT_KINDS})
    monkeypatch.setenv('RS_EXPORT_SKIP_PLY', '1')    # obj and fbx

    def write(exports):
        for kind in ('obj', 'fbx'):
            folder = exports / 'c0' / kind
            write_export(folder, name='c0', sidecar=False)
            (folder / 'c0.obj.rsInfo').write_text(sidecar_text_53s(),
                                                  encoding='ascii')

    def rewrite(folder):
        (folder / 'c0.obj.rsInfo').write_text(sidecar_text('2'),
                                              encoding='ascii')

    fake_relabel(FakeRelabel(rewrite=rewrite if rewrites else None,
                             changed=rewrites))
    run = ExportRun(tmp_path, monkeypatch,
                    oracle=export_oracle.verify_dir, write=write)
    with caplog.at_level(logging.INFO):
        assert run.main('--relabel-to', CRS, '--flight-log',
                        _log(tmp_path), '--relabel-reason', REASON) == expected
    if not rewrites:
        assert 'NOT A DELIVERABLE: the export oracle BLOCKED' in caplog.text


# ---- --keep-project ---------------------------------------------------------

@pytest.mark.parametrize('flag,inherited,kept', [
    (False, None, False), (True, None, True), (False, '1', True),
    (False, '1 ', True), (False, '0', False), (False, '   ', False),
    (True, '0', True)])
def test_keep_project_is_the_flag_or_exactly_1(tmp_path, monkeypatch, flag,
                                                inherited, kept):
    if inherited is not None:
        monkeypatch.setenv(ed.KEEP_PROJECT_ENV, inherited)
    run = ExportRun(tmp_path, monkeypatch)
    assert run.main('--crs', CRS, *(['--keep-project'] if flag else [])) == 0
    assert run.env.get(ed.KEEP_PROJECT_ENV) == ('1' if kept else None)


@pytest.mark.parametrize('value', ['yes', '1 1', 'true', '2'])
def test_an_unclear_keep_project_value_is_refused_first(
        tmp_path, monkeypatch, caplog, nothing_built, value):
    """One reading of it modifies the project and the other does not."""
    monkeypatch.setenv(ed.KEEP_PROJECT_ENV, value)
    monkeypatch.setattr(sys, 'argv', _ed_argv(tmp_path, '--crs', CRS))
    with caplog.at_level(logging.ERROR):
        assert ed.main() == 1
    assert 'neither 1' in caplog.text and 'NOT started' in caplog.text
    assert nothing_built.calls == []


# ---- --mesh-suffix -----------------------------------------------------------

# Each holds something besides letters, digits and underscores - cmd syntax,
# a blank, punctuation, a letter outside ASCII - and the suffix is expanded
# inside the quoted model name of an -exportModel line (hard rule 8).
BAD_SUFFIXES = ['Smoothed Textured', 'Smoothed_Textured ', ' Smoothed',
                'a"b', 'x" & echo INJECTED & "', '50%', 'a^b', 'a!b',
                'a&b', 'x)y', 'a;b', 'a,b', 'a=b', 'Smoothed-Textured',
                'Smoothed.Textured', 'a\\b', 'Smoothed_Textur' + chr(0xe9)]


@pytest.mark.parametrize('inherited', [None, 'Stray_Model',
                                       'x" & echo INJECTED & "'])
@pytest.mark.parametrize('flag,expected', [
    ((), None), (('--mesh-suffix', 'Smoothed_Textured'), 'Smoothed_Textured'),
    (('--mesh-suffix', 'Simplified_Textured'), 'Simplified_Textured')])
def test_the_mesh_suffix_reaches_the_child_only_from_the_flag(
        tmp_path, monkeypatch, caplog, inherited, flag, expected):
    """Without the flag the variable is removed, whatever the shell held -
    a stray value is never validated, only dropped - and the .bat falls
    back to _Simplified_Textured."""
    if inherited is not None:
        monkeypatch.setenv(ed.MESH_SUFFIX_ENV, inherited)
    run = ExportRun(tmp_path, monkeypatch)
    with caplog.at_level(logging.INFO):
        assert run.main('--crs', CRS, *flag) == 0
    assert run.env.get(ed.MESH_SUFFIX_ENV) == expected
    assert ('mesh exported as OBJ and FBX: <component>_'
            f'{expected or ed.DEFAULT_MESH_SUFFIX}') in caplog.text


@pytest.mark.parametrize('suffix', BAD_SUFFIXES + [''])
def test_a_mesh_suffix_cmd_would_act_on_is_refused_before_anything(
        tmp_path, monkeypatch, caplog, nothing_built, suffix):
    """Before the gate, the relabel tool, the boot: and an empty value given
    on the command line is a mistake, not a request for the default."""
    monkeypatch.setattr(sys, 'argv', _ed_argv(
        tmp_path, '--crs', CRS, '--mesh-suffix', suffix))
    with caplog.at_level(logging.ERROR):
        assert ed.main() == 1
    text = ' '.join(caplog.text.split())
    assert 'is not a model suffix' in text and 'hard rule 8' in text
    assert 'NOT started' in text
    assert nothing_built.calls == [], 'the gate was asked'
    assert ed.MESH_SUFFIX_ENV not in os.environ


def test_the_driver_and_the_bat_accept_the_same_suffix_characters():
    """The driver's class is the one :meshSuffix deletes character by
    character: 26 capitals (cmd's substitution ignores case), the digits,
    the underscore."""
    code = _code(_bat('ExportDeliverables.bat'))
    (line,) = [line for line in code if '!rest:%%C=!' in line]
    listed = re.search(r'for %%C in \(([^)]*)\)', line).group(1).split()
    letters = ''.join(c for c in listed if c.isalpha())
    assert letters == 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    accepted = set(letters + letters.lower()) | (set(listed) - set(letters))
    assert accepted == {chr(c) for c in range(128)
                        if ed._MESH_SUFFIX_SHAPE.fullmatch(chr(c))}


# ---- the real oracle, on what the driver hands it --------------------------

def test_verify_folder_passes_a_shifted_export_inside_its_crs(tmp_path):
    write_export(tmp_path / 'obj')
    log = tmp_path / 'log.txt'
    log.write_text(FLIGHT_LOG, encoding='ascii')
    frame = ed.resolve_frame(crs=CRS, flight_log=str(log), env={})
    verdict = ed.verify_folder(str(tmp_path / 'obj'),
                               str(write_preset(tmp_path / 'P.xml')),
                               frame=frame, expect_type='2')
    assert verdict['ok'], verdict


def test_verify_folder_diagnoses_the_na167_southern_hemisphere_export(
        tmp_path, caplog):
    """The probe's own offset under the label it carried: northing
    -9,372,945, the 53 SOUTH reading of a 53N site. This step does not
    fix the data; it must not pass it, and must say why."""
    write_export(tmp_path / 'obj', north=NA167_NORTH)
    frame = ed.resolve_frame(crs=CRS, env={})
    with caplog.at_level(logging.INFO):
        verdict = ed.verify_folder(str(tmp_path / 'obj'),
                                   str(write_preset(tmp_path / 'P.xml')),
                                   frame=frame, expect_type='2')
    assert not verdict['ok'] and verdict['blocks']
    assert 'hemisphere' in caplog.text.lower()
    assert '[BLOCK]' in caplog.text


def test_verify_folder_takes_a_local_export_only_in_the_local_frame(tmp_path):
    write_export(tmp_path / 'obj', cs_type='0')
    preset = str(write_preset(tmp_path / 'P.xml', '0'))
    assert not ed.verify_folder(str(tmp_path / 'obj'), preset,
                                frame=ed.resolve_frame(crs=CRS, env={}))['ok']
    assert ed.verify_folder(str(tmp_path / 'obj'), preset,
                            frame=ed.resolve_frame(local_frame=True, env={}),
                            expect_type='0')['ok']


def test_a_folder_nothing_could_verify_is_a_block(tmp_path):
    frame = ed.resolve_frame(crs=CRS, env={})
    missing = ed.verify_folder(str(tmp_path / 'absent'),
                               str(write_preset(tmp_path / 'P.xml')),
                               frame=frame)
    assert not missing['ok'] and missing['blocks']
    (tmp_path / 'empty').mkdir()
    empty = ed.verify_folder(str(tmp_path / 'empty'),
                             str(tmp_path / 'P.xml'), frame=frame)
    assert not empty['ok'] and 'not a pass' in empty['blocks'][0]


# ===========================================================================
# finish_model.py
# ===========================================================================

def _fm_argv(tmp_path, *extra):
    return ['finish_model.py', '--outdir', str(tmp_path / 'final'),
            '--instance', 'RS1', *extra]


def test_finish_model_refuses_a_georeferenced_preset_with_no_crs(
        tmp_path, monkeypatch, caplog, nothing_built):
    """ModelToFinal's presets are all local; one that ever is not needs a
    CRS like every other export."""
    shifted = write_preset(tmp_path / 'Shifted.xml', '2')
    monkeypatch.setitem(finish_model.EXPORT_PRESETS, 'objmetric',
                        str(shifted))
    monkeypatch.setattr(sys, 'argv', _fm_argv(tmp_path))
    with caplog.at_level(logging.ERROR):
        assert finish_model.main() == 1
    assert nothing_built.calls == []
    assert '--crs' in caplog.text and '--local-frame' in caplog.text

    caplog.clear()
    monkeypatch.setattr(sys, 'argv', _fm_argv(tmp_path, '--local-frame'))
    with caplog.at_level(logging.ERROR):
        assert finish_model.main() == 1
    assert 'georeferenced preset' in caplog.text
    assert nothing_built.calls == []


def test_finish_model_refuses_an_outdir_holding_another_export(
        tmp_path, monkeypatch, caplog, nothing_built):
    """The oracle reads the whole folder against this run's preset; an fbx
    left there would be judged as this run's obj, after the texture pass."""
    final = tmp_path / 'final'
    final.mkdir()
    (final / 'Final.fbx').write_bytes(b'f')
    (final / 'Final.fbx.rsInfo').write_bytes(b'<Model/>')
    (final / 'Final.obj').write_bytes(b'o')            # this run's own
    (final / 'Final.obj.rsInfo').write_bytes(b'<Model/>')
    monkeypatch.setattr(sys, 'argv', _fm_argv(tmp_path))
    with caplog.at_level(logging.ERROR):
        assert finish_model.main() == 1
    assert 'Final.fbx' in caplog.text and 'Final.obj' not in \
        caplog.text.split('another export:')[1].split('.')[0]
    assert nothing_built.calls == []
    assert finish_model.foreign_exports(str(final), 'Final', 'objmetric') \
        == ['Final.fbx', 'Final.fbx.rsInfo']
    assert finish_model.foreign_exports(str(final), 'Final', 'fbx') \
        == ['Final.obj', 'Final.obj.rsInfo']


class FinishRun:
    def __init__(self, tmp_path, monkeypatch, code=0, oracle=None):
        self.env = None
        self.args = None
        self.oracle = oracle or OracleSpy()
        final = tmp_path / 'final'

        def attach(cli, script, args, log_dir, instance='*'):
            self.env = dict(os.environ)
            self.args = list(args)
            final.mkdir(exist_ok=True)
            (final / 'Final.obj').write_bytes(b'o')
            (final / 'Final.mtl').write_bytes(b'm')
            return WorkflowResult(code == 0, code, 'log.txt',
                                  '' if code == 0 else 'x', [], 60.0)

        monkeypatch.setattr(RealityScanCLI, 'run_attach_script', attach)
        monkeypatch.setattr(finish_model, 'SettingsStore',
                            lambda *a, **k: _Store())
        monkeypatch.setattr(finish_model, 'realityscan_env', lambda s: {})
        monkeypatch.setattr(ed.export_oracle, 'verify_dir', self.oracle)
        self.monkeypatch = monkeypatch
        self.tmp_path = tmp_path

    def main(self, *extra):
        self.monkeypatch.setattr(sys, 'argv', _fm_argv(self.tmp_path, *extra))
        return finish_model.main()


def test_finish_model_verifies_its_export_as_local_and_says_so(
        tmp_path, monkeypatch, caplog):
    run = FinishRun(tmp_path, monkeypatch)
    with caplog.at_level(logging.INFO):
        assert run.main('--crs', CRS) == 0
    (call,) = run.oracle.calls
    assert call['folder'] == 'final'
    assert call['preset'] == 'ModelExportParamsObj_Metric.xml'
    assert call['allow_local'] is True
    # --crs passes through to ModelToFinal.bat, which pins it.
    assert run.env['RS_PROJECT_CRS'] == CRS
    assert run.env['RS_ALLOW_UNPINNED_CRS'] == '1'
    assert 'FRAME: LOCAL' in caplog.text and 'NOT publishable' in caplog.text


def test_an_oracle_block_fails_finish_model(tmp_path, monkeypatch, caplog):
    run = FinishRun(tmp_path, monkeypatch, oracle=OracleSpy({'final'}))
    with caplog.at_level(logging.ERROR):
        assert run.main() == 1
    assert 'NOT VERIFIED' in caplog.text and 'SPY-REASON' in caplog.text
    assert (tmp_path / 'final' / 'Final.obj').is_file()


@pytest.mark.parametrize('code,expected', [(6, 1), (7, 0), (1, 1)])
def test_finish_model_reads_the_tail_codes_of_modeltofinal(
        tmp_path, monkeypatch, code, expected):
    run = FinishRun(tmp_path, monkeypatch, code=code)
    assert run.main() == expected
    assert bool(run.oracle.calls) == (code != 1)


# ===========================================================================
# run_decimate.py
# ===========================================================================

def test_run_decimate_refuses_an_unpinned_export_before_rs_is_built(
        tmp_path, monkeypatch, capsys, nothing_built):
    def no_rs(*args, **kwargs):
        raise AssertionError('Rs was built for a run that had to be refused')
    monkeypatch.setattr(run_decimate, 'Rs', no_rs)
    monkeypatch.setattr(run_decimate, 'rs_exe', no_rs)
    exports = tmp_path / 'exports'
    assert run_decimate.main(['--export-dir', str(exports),
                              '--instance', 'RS9']) == 1
    err = capsys.readouterr().err
    assert '--crs' in err and '--local-frame' in err
    assert nothing_built.calls == [] and not exports.exists()


class FakeRs:
    """Enough of an instance for drive(): records the frame it was given,
    the commands, and the preset decimate() was handed."""

    built = []

    def __init__(self, exe, name, work, **kwargs):
        self.commands = []
        self.frame = None
        FakeRs.built.append(self)

    def alive(self):
        return True

    def cmd(self, *args, **kwargs):
        self.commands.append(args)

    def delete(self, model):
        return True


@pytest.mark.parametrize('flags,preset,pinned', [
    (['--crs', CRS], run_decimate.EXPORT_PRESET, True),
    (['--local-frame'], run_decimate.LOCAL_EXPORT_PRESET, False),
])
def test_run_decimate_pins_project_and_output_and_picks_the_frame_preset(
        tmp_path, monkeypatch, flags, preset, pinned):
    FakeRs.built = []
    handed = []

    def decimate(rs, comp, seed, budget, export_dir, log, export_preset=None):
        handed.append(export_preset)
        return {'component': comp, 'status': 'ok', 'triangles': 1,
                'obj_bytes': 1, 'minutes': 0.0}

    monkeypatch.setattr(run_decimate, 'Rs', FakeRs)
    monkeypatch.setattr(run_decimate, 'rs_exe', lambda: 'RealityScan.exe')
    monkeypatch.setattr(run_decimate, 'decimate', decimate)
    monkeypatch.setattr(run_decimate, 'free_gb', lambda path: 1000.0)
    code = run_decimate.main(['--export-dir', str(tmp_path / 'exports'),
                              '--components', 'c1', '--no-flush-cache',
                              *flags])
    assert code == 0
    (rs,) = FakeRs.built
    assert rs.frame.local is (not pinned)
    # ... on the environment before Rs gates, which picks the preset it
    # checks by RS_ALLOW_UNPINNED_CRS.
    assert (os.environ.get('RS_ALLOW_UNPINNED_CRS') == '1') is (not pinned)
    assert [os.path.basename(p) for p in handed] == [preset]
    pins = [c for c in rs.commands if c[0].startswith('-set')]
    assert pins == ([('-setProjectCoordinateSystem', CRS),
                     ('-setOutputCoordinateSystem', CRS)] if pinned else [])


class ExportingRs:
    """A real Rs (gate bypassed by the suite) whose instance is scripted:
    -exportSelectedModel writes what the test says."""

    def __init__(self, tmp_path, writes, frame=None, preset_type='2'):
        self.rs = run_decimate.Rs(str(tmp_path / 'RealityScan.exe'), 'RS9',
                                  str(tmp_path / 'work'))
        self.rs.frame = frame
        self.rs.select = lambda model: True
        self.folder = tmp_path / 'exports'
        self.folder.mkdir()
        self.writes = writes
        self.rs.cmd = self.cmd
        self.preset = write_preset(tmp_path / 'P.xml', preset_type)
        self.obj = self.folder / 'c.obj'

    def cmd(self, *args, **kwargs):
        for name, text in self.writes.items():
            (self.folder / name).write_text(text, encoding='ascii')

    def export(self):
        return self.rs.export('c_Dec500k', str(self.obj), str(self.preset))


def test_rs_export_passes_a_verified_shifted_export(tmp_path):
    case = ExportingRs(tmp_path, {'c.obj': OBJ, 'c.obj.rsInfo':
                                  sidecar_text('2')},
                       frame=ed.resolve_frame(crs=CRS, env={}))
    out = case.export()
    assert out['written'] and out['verified'], out['findings']


def test_rs_export_blocks_a_local_export_in_a_georeferenced_run(tmp_path):
    """No frame set (a campaign driver that builds Rs itself) is no
    allowance for a local export either."""
    for frame in (ed.resolve_frame(crs=CRS, env={}), None):
        sub = tmp_path / ('set' if frame else 'unset')
        sub.mkdir()
        case = ExportingRs(sub, {'c.obj': OBJ, 'c.obj.rsInfo':
                                 sidecar_text('0')}, frame=frame,
                           preset_type='0')
        out = case.export()
        assert out['written'] and not out['verified']
        assert any(f['severity'] == 'BLOCK' for f in out['findings'])
    local = tmp_path / 'local'
    local.mkdir()
    case = ExportingRs(local, {'c.obj': OBJ, 'c.obj.rsInfo':
                               sidecar_text('0')},
                       frame=ed.resolve_frame(local_frame=True, env={}),
                       preset_type='0')
    assert case.export()['verified']


def test_rs_export_blocks_a_model_written_without_its_sidecar(tmp_path):
    """A sidecar an earlier run left beside it describes that run."""
    case = ExportingRs(tmp_path, {'c.obj': OBJ},
                       frame=ed.resolve_frame(crs=CRS, env={}))
    (case.folder / 'c.obj.rsInfo').write_text(sidecar_text('2'),
                                              encoding='ascii')
    out = case.export()
    assert out['written'] and not out['verified']
    assert [f['code'] for f in out['findings']
            if f['severity'] == 'BLOCK'] == ['sidecar-not-written']


def test_a_component_whose_export_the_oracle_blocks_fails(tmp_path):
    class Scripted:
        def cmd(self, *args, **kwargs):
            pass

        def select(self, model):
            return True

        def measure(self, model, component=None):
            return 400_000

        def rename(self, new):
            return True

        def info(self):
            return {'name': 'c1_Dec500k', 'triangles': 400_000,
                    'textured': True, 'textures': 2,
                    'unwrap_style': 'AdaptiveTexelSize'}

        def export(self, model, path, preset):
            return {'selected': True, 'written': True, 'bytes': 10,
                    'files': [path], 'sidecars': [path + '.rsInfo'],
                    'why': '', 'verified': False,
                    'findings': [{'severity': 'BLOCK', 'code': 'type-local',
                                  'subject': 'c1.obj.rsInfo',
                                  'message': 'LOCAL frame; re-export'}]}

    rec = run_decimate.decimate(Scripted(), 'c1', 'Simplified_Textured',
                                500_000, str(tmp_path), lambda message: None)
    assert rec['status'] == 'fail' and rec['verified'] is False
    assert 'export oracle BLOCKED' in rec['why']
    assert 'LOCAL frame; re-export' in rec['why']


def test_an_existing_export_counts_as_done_only_if_it_verifies(tmp_path):
    """The resume check: an OBJ from before 2026-10-02 went out with
    Obj_Metric, the local frame, and must not be skipped as done."""
    rs = run_decimate.Rs(str(tmp_path / 'RealityScan.exe'), 'RS9',
                         str(tmp_path / 'work'))
    rs.frame = ed.resolve_frame(crs=CRS, env={})
    preset = str(write_preset(tmp_path / 'P.xml'))
    old = write_export(tmp_path / 'old', cs_type='0')
    good = write_export(tmp_path / 'good')
    assert rs.verify_on_disk(str(old), preset)[0] is False
    assert rs.verify_on_disk(str(good), preset)[0] is True
    assert rs.verify_on_disk(str(tmp_path / 'none.obj'), preset) == (False, [])


# ===========================================================================
# wildscan: the export command never goes without a frame
# ===========================================================================

@pytest.fixture
def no_settings(monkeypatch):
    monkeypatch.setattr(session_mod, '_settings', lambda: _Store())


def _workspace(tmp_path, log_name=None):
    ws = tmp_path / 'ws'
    (ws / 'raw_images').mkdir(parents=True)
    if log_name:
        (ws / 'raw_images' / log_name).write_text(FLIGHT_LOG,
                                                  encoding='utf-8')
    return ws


def _export_argv(ws):
    session = Session(results_root=str(ws), enabled=['export'])
    (cmd,) = build_commands(session)
    # The plan's preflight reads the child overlay: it must check the
    # profile the stage will export with.
    assert cmd.env['RS_ALLOW_UNPINNED_CRS'] == (
        '1' if '--local-frame' in cmd.argv else '0')
    return cmd.argv


@pytest.mark.parametrize('log_name,frame', [
    ('flight_log_53N_UTM.txt', ['--crs', CRS]),
    ('flight_log_UTM.txt', ['--local-frame']),     # no zone tag: local
    (None, ['--local-frame']),
])
def test_the_export_stage_carries_crs_or_local_frame_never_neither(
        tmp_path, no_settings, log_name, frame):
    argv = _export_argv(_workspace(tmp_path, log_name))
    has_crs, has_local = '--crs' in argv, '--local-frame' in argv
    assert has_crs != has_local, argv
    assert argv[argv.index(frame[0]):][:len(frame)] == frame
    if has_crs:
        log = argv[argv.index('--flight-log') + 1]
        assert log.endswith(log_name)


@pytest.mark.parametrize('log_name', ['flight_log_53N_UTM.txt', None])
def test_the_driver_accepts_the_export_stage_argv_up_to_its_gate(
        tmp_path, monkeypatch, no_settings, log_name):
    """Parsed by export_deliverables' own parser, frame resolved, and the
    gate reached: the stage would start."""
    ws = _workspace(tmp_path, log_name)
    (ws / 'final_assembly' / 'assembly').mkdir(parents=True)
    (ws / 'final_assembly' / 'merge_report.json').write_text(
        '{}', encoding='utf-8')
    (ws / 'final_assembly' / 'assembly' / 'Assembly.rsproj').write_bytes(b'p')
    (ws / 'exports').mkdir()
    (ws / 'exports' / 'components.names').write_text('c0\n',
                                                     encoding='utf-8')
    argv = _export_argv(ws)
    assert Workspace(ws).assembly_project() is not None
    spy = GateSpy(stop=True)
    monkeypatch.setattr(pf, 'gate', spy)
    monkeypatch.setattr(ed, 'SettingsStore', lambda *a, **k: _Store())
    monkeypatch.setattr(sys, 'argv', argv[1:])
    with pytest.raises(_Stop):
        ed.main()
    assert spy.calls == ['ExportDeliverables.bat']


def test_the_frame_is_re_resolved_from_the_workspace_at_launch(
        tmp_path, no_settings):
    """The plan is built before georeference/merge write the tagged log."""
    ws = _workspace(tmp_path)
    argv = _export_argv(ws)
    assert '--local-frame' in argv
    (ws / 'raw_images' / 'flight_log_53N_UTM.txt').write_text(
        FLIGHT_LOG, encoding='utf-8')
    fresh = with_export_frame(argv, Workspace(ws))
    assert '--local-frame' not in fresh and '--crs' in fresh
    assert fresh[:len(argv) - 1] == argv[:-1], 'only the frame changed'
    assert with_export_frame(fresh, Workspace(ws)) == fresh
    assert export_frame_args(Workspace(ws))[:2] == ['--crs', CRS]


def _planned_export(ws, stages):
    session = Session(results_root=str(ws), enabled=list(stages))
    (cmd,) = [c for c in build_commands(session)
              if 'export_deliverables.py' in ' '.join(c.argv)]
    return cmd


@pytest.mark.parametrize('stages,overlay', [
    (['georeference', 'export'], '0'),
    (['merge', 'model', 'export'], '1'),
    (['align', 'merge', 'model', 'export', 'publish'], '1'),
])
def test_a_plan_that_runs_stages_before_the_export_freezes_no_frame(
        tmp_path, no_settings, stages, overlay):
    """The headless plan is the agent lane's executable JSON, and nothing
    re-reads it at launch the way the TUI does. A fresh workspace has no
    tagged log until georeference (or merge) writes one, so the frame read
    at plan time was --local-frame with RS_ALLOW_UNPINNED_CRS=1 - and a
    georeferenced dive exported local, verified as local, exit 0 (review
    2026-10-02). The plan hands the driver the workspace instead, and its
    preflight scopes the profiles the run will most likely export with."""
    ws = _workspace(tmp_path)
    cmd = _planned_export(ws, stages)
    at = cmd.argv.index('--frame-from-workspace')
    assert cmd.argv[at + 1] == str(ws)
    assert '--local-frame' not in cmd.argv and '--crs' not in cmd.argv
    assert cmd.env['RS_ALLOW_UNPINNED_CRS'] == overlay
    # The same through wildscan.plan, the JSON the agent executes.
    from wildscan import plan as plan_mod
    payload = plan_mod.build_plan(Session(results_root=str(ws),
                                          enabled=list(stages)),
                                  validate=False)
    (planned,) = [c for c in payload['commands']
                  if 'export_deliverables.py' in ' '.join(c['argv'])]
    assert '--local-frame' not in planned['argv']
    assert '--frame-from-workspace' in planned['argv']
    # ... and the TUI's launch-time re-read still turns it into flags.
    fresh = with_export_frame(cmd.argv, Workspace(ws))
    assert fresh[-1] == '--local-frame' and '--frame-from-workspace' \
        not in fresh


def test_an_export_alone_is_planned_with_the_frame_the_workspace_has(
        tmp_path, no_settings):
    """Nothing before it can change the frame, so it is shown as flags."""
    ws = _workspace(tmp_path, 'flight_log_53N_UTM.txt')
    for stages in (['export'], ['export', 'publish']):
        argv = _planned_export(ws, stages).argv
        assert '--frame-from-workspace' not in argv
        assert argv[argv.index('--crs') + 1] == CRS


@pytest.mark.parametrize('tagged', [True, False])
def test_the_driver_reads_the_planned_frame_at_launch(
        tmp_path, monkeypatch, no_settings, tagged):
    """Planned on a fresh workspace, run after georeference wrote the log:
    the export goes out georeferenced. With no log by then it is local, as
    the TUI would have made it."""
    ws = _workspace(tmp_path)
    argv = _planned_export(ws, ['georeference', 'export']).argv
    (ws / 'final_assembly' / 'assembly').mkdir(parents=True)
    (ws / 'final_assembly' / 'merge_report.json').write_text(
        '{}', encoding='utf-8')
    (ws / 'final_assembly' / 'assembly' / 'Assembly.rsproj').write_bytes(b'p')
    (ws / 'exports').mkdir()
    (ws / 'exports' / 'components.names').write_text('c0\n',
                                                     encoding='utf-8')
    if tagged:
        (ws / 'raw_images' / 'flight_log_53N_UTM.txt').write_text(
            FLIGHT_LOG, encoding='utf-8')
    argv[argv.index('--project') + 1] = str(
        ws / 'final_assembly' / 'assembly' / 'Assembly.rsproj')
    seen = {}

    def gate(workflow=None, params=None, **kwargs):
        seen.update(crs=os.environ.get('RS_PROJECT_CRS'),
                    local=os.environ.get('RS_ALLOW_UNPINNED_CRS'))
        raise _Stop

    monkeypatch.setattr(pf, 'gate', gate)
    monkeypatch.setattr(ed, 'SettingsStore', lambda *a, **k: _Store())
    monkeypatch.setattr(sys, 'argv', argv[1:])
    with pytest.raises(_Stop):
        ed.main()
    assert seen == ({'crs': CRS, 'local': None} if tagged
                    else {'crs': None, 'local': '1'})


def test_the_workspace_frame_is_not_combined_with_frame_flags(
        tmp_path, monkeypatch, nothing_built):
    monkeypatch.setattr(sys, 'argv', _ed_argv(
        tmp_path, '--frame-from-workspace', str(tmp_path), '--crs', CRS))
    with pytest.raises(SystemExit) as refused:
        ed.main()
    assert refused.value.code == 2
    assert nothing_built.calls == []


# ===========================================================================
# Into empty format folders only
# ===========================================================================

@pytest.mark.parametrize('leftover', [
    'obj/c0.obj',                       # a whole OBJ from an earlier run
    'obj/c0_0000009.obj.rsInfo',        # a part a smaller re-model drops
    'las/c0.las',                       # a kind this run may not write
    'obj/_cesium_local/c0.obj',         # publish_cesium's staging
])
def test_export_deliverables_refuses_format_folders_that_hold_files(
        tmp_path, monkeypatch, caplog, nothing_built, leftover):
    """The census and the oracle take every file there as this run's
    (review 2026-10-02): a stale whole OBJ fails a correct by-parts export
    as "preset not applied", stale parts pass and are uploaded with it, and
    a do-nothing export is satisfied by the last run's files."""
    path = tmp_path / 'exports' / 'c0' / leftover
    path.parent.mkdir(parents=True)
    path.write_bytes(b'x')
    monkeypatch.setattr(sys, 'argv', _ed_argv(tmp_path, '--crs', CRS))
    with caplog.at_level(logging.ERROR):
        assert ed.main() == 1
    assert nothing_built.calls == [], 'the gate was asked'
    assert f'c0/{leftover}' in caplog.text
    assert 'NOT started' in caplog.text and 'never overwritten' in caplog.text
    assert 'RS_PROJECT_CRS' not in os.environ


def test_empty_format_folders_and_other_components_do_not_count(tmp_path):
    exports = tmp_path / 'exports'
    for kind in ed.EXPORT_KINDS:
        (exports / 'c0' / kind).mkdir(parents=True)
    (exports / 'components.names').write_text('c0\n', encoding='utf-8')
    (exports / 'c9' / 'obj').mkdir(parents=True)
    (exports / 'c9' / 'obj' / 'c9.obj').write_bytes(b'x')
    assert ed.existing_exports(str(exports), ['c0']) == []
    assert ed.existing_exports(str(exports), ['c0', 'c9']) == ['c9/obj/c9.obj']


# ===========================================================================
# publish_batch.py -> publish_nira.py
# ===========================================================================

def test_publish_batch_hands_publish_nira_what_its_oracle_needs(
        tmp_path, caplog):
    """Without --crs and --preset the CRS label and the preset echo were
    only WARNs, and the LAS never went up (step-1 review, wf1)."""
    import publish_batch
    import publish_nira
    comp = tmp_path / 'exports' / 'c0'
    (comp / 'obj').mkdir(parents=True)
    (comp / 'las').mkdir()
    (comp / 'las' / 'c0.las').write_bytes(b'x')
    log = tmp_path / 'flight_log_53N_UTM.txt'
    log.write_text(FLIGHT_LOG, encoding='ascii')

    args = publish_batch.nira_export_args(comp, 'EPSG:32653', log)
    parsed = publish_nira._parser().parse_args(
        ['--name', 'n', '--dir', str(comp / 'obj'), *args])
    assert os.path.basename(parsed.preset) == \
        ed.GEOREFERENCED_PRESETS['obj'][0]
    assert parsed.pointcloud_dir == str(comp / 'las')
    assert os.path.basename(parsed.pointcloud_preset) == \
        ed.GEOREFERENCED_PRESETS['las'][0]
    assert parsed.crs == 'EPSG:32653' and parsed.flight_log == str(log)

    (comp / 'las' / 'c0.las').unlink()
    with caplog.at_level(logging.WARNING):
        args = publish_batch.nira_export_args(comp, None, None)
    assert '--pointcloud-dir' not in args and '--crs' not in args
    assert 'cannot be added to a Nira asset' in caplog.text


# ===========================================================================
# The tables that live twice, and the presets they name
# ===========================================================================

def _bat(name):
    with open(os.path.join(SCRIPTS, name), encoding='ascii', newline='') as f:
        return f.read()


def _code(text):
    return [line for line in text.splitlines()
            if not line.lstrip().lower().startswith(('::', 'rem '))]


def test_exportdeliverables_names_the_presets_the_driver_verifies_with():
    sets = dict(re.findall(r'set "(\w+)=%MetadataDir%\\([\w.]+\.xml)"',
                           '\n'.join(_code(_bat('ExportDeliverables.bat')))))
    georef = {name for name, _ in ed.GEOREFERENCED_PRESETS.values()}
    local = {name for name, _ in ed.LOCAL_PRESETS.values()}
    assert set(sets.values()) == georef | local
    assert sets['NiraObjParams'] == ed.GEOREFERENCED_PRESETS['obj'][0]
    assert sets['FbxPartsParams'] == ed.GEOREFERENCED_PRESETS['fbx'][0]
    assert sets['DensePlyParams'] == ed.GEOREFERENCED_PRESETS['ply'][0]
    assert sets['LasParams'] == ed.GEOREFERENCED_PRESETS['las'][0]
    assert sets['LocalObjParams'] == ed.LOCAL_PRESETS['obj'][0]
    assert sets['LocalFbxParams'] == ed.LOCAL_PRESETS['fbx'][0]
    assert sets['LocalPlyParams'] == ed.LOCAL_PRESETS['ply'][0]


@pytest.mark.parametrize('kind,name,cs_type', [
    (kind, name, cs_type)
    for table in (ed.GEOREFERENCED_PRESETS, ed.LOCAL_PRESETS)
    for kind, (name, cs_type) in table.items()])
def test_each_deliverable_preset_is_the_coordinate_type_it_is_verified_as(
        kind, name, cs_type):
    entries = export_oracle.read_preset(Path(METADATA_DIR) / name)
    assert entries[export_oracle.TYPE_KEY].strip() == cs_type, name
    assert export_oracle.as_bool(entries['MvsMeshExportInfoFile']), \
        f'{name} writes no .rsInfo, so nothing could verify it'


def test_modeltofinal_and_finish_model_agree_and_every_preset_is_local():
    """ModelToFinal.bat says FRAME: LOCAL without reading its preset, and
    exits 0 unverified on that ground; finish_model mirrors its table."""
    text = '\n'.join(_code(_bat('ModelToFinal.bat')))
    pairs = re.findall(r'if /i "%export_format%" == "(\w+)" \( set '
                       r'"ExportExt=\w+" & set "ExportParams=%MetadataDir%'
                       r'\\([\w.]+\.xml)" \)', text)
    assert dict(pairs) == finish_model.EXPORT_PRESETS
    for name in finish_model.EXPORT_PRESETS.values():
        assert ed.preset_frame(os.path.join(METADATA_DIR, name)) == 'local'


def test_the_drivers_and_their_presets_exist():
    for name in (run_decimate.EXPORT_PRESET,
                 run_decimate.LOCAL_EXPORT_PRESET):
        assert os.path.isfile(os.path.join(METADATA_DIR, name)), name
    assert ed.preset_frame(os.path.join(
        METADATA_DIR, run_decimate.EXPORT_PRESET)) == 'georeferenced'
    assert ed.preset_frame(os.path.join(
        METADATA_DIR, run_decimate.LOCAL_EXPORT_PRESET)) == 'local'


def test_the_gate_checks_in_each_frame_what_the_drivers_export_with():
    """Three tables pair a deliverable profile with its local twin:
    rs_preflight.WORKFLOWS (what the gate checks), the driver's
    (export_deliverables' two tables, run_decimate's two presets) and the
    .bat's `set` lines (held to the driver above). Each names the same
    files, and the gate's own test only proves every name is mentioned
    somewhere in the script - not that the right twin replaces the right
    profile. Swapped, the gate would repair and pass the local OBJ while
    the run exported the local FBX unchecked (integration, step 6)."""
    row = pf.WORKFLOWS['ExportDeliverables.bat']
    georef = {kind: name for kind, (name, _t) in
              ed.GEOREFERENCED_PRESETS.items()}
    local = {kind: name for kind, (name, _t) in ed.LOCAL_PRESETS.items()}
    assert set(row.params) == set(georef.values())
    assert dict(row.local_frame) == {
        name: local.get(kind, '') for kind, name in georef.items()}
    for kind, name in georef.items():
        for frame, want in ((pf.FRAME_GEOREFERENCED, name),
                            (pf.FRAME_LOCAL, local.get(kind))):
            env = {pf.LOCAL_FRAME_ENV: '1'} if frame == pf.FRAME_LOCAL else {}
            scoped = {os.path.basename(f.path) for f in pf.resolve_scope(
                'ExportDeliverables.bat', env=env).files}
            if want:
                assert want in scoped, (kind, frame)
            assert (local.get(kind) in scoped) is (
                frame == pf.FRAME_LOCAL and kind in local), (kind, frame)
    row = pf.WORKFLOWS['run_decimate.py']
    assert run_decimate.EXPORT_PRESET in row.params
    assert dict(row.local_frame) == {
        run_decimate.EXPORT_PRESET: run_decimate.LOCAL_EXPORT_PRESET}


def test_the_dead_highpoly_textured_branch_is_gone():
    """A stray ")" after :export_component's own exit, and a
    _HighPoly_Textured PLY branch nothing could reach (NEXT_SESSION_PROMPT
    known bug)."""
    code = _code(_bat('ExportDeliverables.bat'))
    assert not any('_HighPoly_Textured' in line for line in code)
    depth = 0
    for line in code:
        depth += line.count('(') - line.count(')')
        assert depth >= 0, f'unbalanced ")" at: {line}'


def test_the_export_tails_use_the_setvariables_contract():
    for name in ('ExportDeliverables.bat', 'ModelToFinal.bat'):
        code = [line.strip() for line in _code(_bat(name))]
        calls = [i for i, line in enumerate(code)
                 if '-m modules.export_oracle' in line
                 and 'echo ' not in line]
        assert calls, name
        for i in calls:
            assert code[i].startswith('call %RS_PYTHON_CMD% -m '
                                      'modules.export_oracle '), code[i]
            assert code[i - 2] == 'pushd "%RS_REPO_ROOT%"'
            assert code[i + 1] == 'set "RS_ORACLE_RC=%errorlevel%"'
            assert code[i + 2] == 'popd'


def test_the_relabel_tail_uses_the_setvariables_contract():
    """The interpreter contract of SetVariables.bat, and the reason handed
    on by its variable's NAME - never expanded on a command line, where a
    double quote in it would end the quoting (hard rule 8)."""
    code = [line.strip() for line in _code(_bat('ExportDeliverables.bat'))]
    calls = [i for i, line in enumerate(code)
             if '-m modules.hemisphere_relabel' in line
             and 'echo ' not in line]
    assert len(calls) == 1
    at = calls[0]
    assert code[at] == ('call %RS_PYTHON_CMD% -m modules.hemisphere_relabel '
                        '"%~1" --from %RS_PROJECT_CRS% --to '
                        '%RS_EXPORT_RELABEL_TO% --reason-env '
                        'RS_EXPORT_RELABEL_REASON%RS_FLIGHT_LOG_ARG%')
    assert code[at - 2] == 'pushd "%RS_REPO_ROOT%"'
    assert code[at + 1] == 'set "RS_RELABEL_RC=%errorlevel%"'
    assert code[at + 2] == 'popd'
    # The reason is read with delayed expansion only, in :reasonBlank.
    expanded = [line for line in code
                if '%RS_EXPORT_RELABEL_REASON' in line]
    assert expanded == [], expanded


def test_generatemodel_unwraps_the_deliverable_at_16k():
    """Owner decision 2026-10-02, "16K per Nira"."""
    code = _code(_bat('GenerateModel.bat'))
    (line,) = [line for line in code if 'set "UnwrapSimplified=' in line]
    assert line.strip() == ('set "UnwrapSimplified=%MetadataDir%\\'
                            'Unwrapping_Simplified_AdaptiveTexel_16k.xml"')
    entries = dict(re.findall(
        r'key="(\w+)" value="([^"]*)"',
        open(os.path.join(METADATA_DIR,
                          'Unwrapping_Simplified_AdaptiveTexel_16k.xml'),
             encoding='utf-8').read()))
    assert entries['unwrapMaxTexResolution'] == '16384'
    assert entries['unwrapStyle'] == 'AdaptiveTexelSize'


# ===========================================================================
# The .bat tails under real cmd: stub RealityScan, stub interpreter
# ===========================================================================

def _oracle_interpreter(world, code=0):
    """The suite's stub interpreter, taught two more calls: the export
    oracle answers with oracle_rc.txt, the hemisphere relabel with
    relabel_rc.txt."""
    lines = list(STUB_INTERPRETER)
    at = lines.index(':stripped') + 1
    lines[at:at] = ['if "%~2" == "modules.export_oracle" goto :oracle',
                    'if "%~2" == "modules.hemisphere_relabel" goto :relabel']
    # `set NAME` prints the variable without cmd parsing its value: the
    # reason the relabel would read (--reason-env), byte for byte.
    lines += [':oracle', 'set /p RC=<"%HERE%oracle_rc.txt"', 'exit /b %RC%',
              ':relabel',
              'set RS_EXPORT_RELABEL_REASON>>"%HERE%reason.log" 2>nul',
              'set /p RC=<"%HERE%relabel_rc.txt"', 'exit /b %RC%']
    _write(world.py_dir / 'python_stub.bat', lines)
    world.oracle = lambda rc: (world.py_dir / 'oracle_rc.txt').write_text(
        str(rc), encoding='ascii')
    world.relabel = lambda rc: (world.py_dir / 'relabel_rc.txt').write_text(
        str(rc), encoding='ascii')
    world.oracle(code)
    world.relabel(0)


def _oracle_calls(world):
    return [call for call in world.interpreter_calls()
            if call.startswith('-m modules.export_oracle')]


def _relabel_calls(world):
    return [call for call in world.interpreter_calls()
            if call.startswith('-m modules.hemisphere_relabel')]


@pytest.fixture
def export_world(tmp_path):
    """test_bat_preflight_gate's World: the real scripts copied into a
    tmp_path checkout, RealityScan a stub that records every call."""
    world = World(tmp_path)
    for name in ('startRealityScan.bat', 'ExportDeliverables.bat',
                 'ModelToFinal.bat'):
        world.make_runnable(name)
    _oracle_interpreter(world)
    for table in (ed.GEOREFERENCED_PRESETS, ed.LOCAL_PRESETS):
        for name, _ in table.values():
            (world.metadata / name).write_text('<Configuration/>\n',
                                               encoding='ascii')
    # Only its presence is tested by ExportDeliverables.bat before a
    # relabel boots; the stub interpreter never imports it.
    (world.root / 'modules' / 'hemisphere_relabel.py').write_text(
        'raise SystemExit("the real module must never run in a test")\n',
        encoding='ascii')
    scene = world.tmp / 'scene.rsproj'
    scene.write_text('scene', encoding='ascii')
    names = world.tmp / 'names.txt'
    names.write_text('comp\n', encoding='ascii')
    world.args = [str(scene), str(world.tmp / 'out'), str(names)]
    return world


def _exports(world):
    return [call for call in world.exe_calls() if '-exportModel' in call]


@windows_only
def test_exportdeliverables_verifies_every_folder_before_success(
        export_world):
    world = export_world
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          RS_PROJECT_CRS=CRS)
    assert code == 0, out
    out_dir = world.args[1]
    calls = _oracle_calls(world)
    expected = [('obj', 'ModelExportParamsOBJ_NiraParts.xml', '2'),
                ('fbx', 'ModelExportParamsFBX_Parts.xml', '2'),
                ('ply', 'ModelExportParamsPLY_DensePoints.xml', '2'),
                ('las', 'ModelExportParamsLAS_ProjectOutput.xml', '1')]
    assert len(calls) == len(expected)
    for call, (kind, preset, cs_type) in zip(calls, expected):
        assert call.startswith(
            f'-m modules.export_oracle "{out_dir}\\comp\\{kind}" --preset "')
        assert call.endswith(f'{preset}" --expect-type {cs_type} --crs {CRS}')
    exports = _exports(world)
    assert len(exports) == 4
    assert '"comp_HighPoly_Raw"' in exports[3] and \
        f'{out_dir}\\comp\\las\\comp.las' in exports[3] and \
        'ModelExportParamsLAS_ProjectOutput.xml' in exports[3]
    calls = world.exe_calls()
    assert calls.index('-delegateTo RS1 -quit') < len(calls)
    assert f'-delegateTo RS1 -setProjectCoordinateSystem {CRS}' in calls
    assert 'Export oracle: every format folder of 1 component(s) verified' \
        in out
    assert _relabel_calls(world) == [], 'nothing asked for a relabel'


@windows_only
def test_an_oracle_block_fails_exportdeliverables_with_6(export_world):
    world = export_world
    world.oracle(2)
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          RS_PROJECT_CRS=CRS)
    assert code == ed.EXIT_EXPORT_BLOCKED, out
    assert 'EXPORT BLOCKED' in out
    # Every folder is still verified, so the log holds every reason.
    assert len(_oracle_calls(world)) == 4


@windows_only
@pytest.mark.parametrize('local,expected', [(False, 7), (True, 0)])
def test_no_interpreter_is_export_not_verified(export_world, local,
                                               expected):
    world = export_world
    env = {'RS_PREFLIGHT': 'off', 'RS_PYTHON': None}
    env.update({'RS_ALLOW_UNPINNED_CRS': '1'} if local
               else {'RS_PROJECT_CRS': CRS})
    code, out = world.run('ExportDeliverables.bat', *world.args, **env)
    assert code == expected, out
    assert 'EXPORT NOT VERIFIED' in out
    assert 'RS_PREFLIGHT=off looks for none' in out
    assert _oracle_calls(world) == []
    assert _exports(world), 'the export itself ran'


@windows_only
def test_the_local_frame_exports_the_local_trio_and_no_las(export_world):
    world = export_world
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          RS_ALLOW_UNPINNED_CRS='1')
    assert code == 0, out
    exports = _exports(world)
    assert len(exports) == 3
    assert all('ModelExportParamsLocal_' in call for call in exports)
    assert not any('.las' in call for call in exports)
    calls = _oracle_calls(world)
    assert len(calls) == 3
    assert all(call.endswith('--expect-type 0 --allow-local')
               for call in calls)
    assert not any('CoordinateSystem' in call for call in world.exe_calls())
    assert 'FRAME: LOCAL' in out


@windows_only
@pytest.mark.parametrize('crs', [None, '   '])
def test_a_hand_run_export_never_goes_out_unpinned(export_world, crs):
    world = export_world
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          RS_PROJECT_CRS=crs)
    assert code == 1, out
    assert 'set RS_PROJECT_CRS=epsg:NNNNN' in out
    assert 'set RS_ALLOW_UNPINNED_CRS=1' in out
    assert world.exe_calls() == ['-getStatus RS1'], \
        'an instance was started for an export that had to be refused'


@windows_only
@pytest.mark.parametrize('leftover', ['obj\\comp.obj',
                                      'fbx\\comp_0000009.fbx.rsInfo',
                                      'las\\comp.las',
                                      'obj\\_cesium_local\\comp.obj'])
def test_a_hand_run_export_refuses_folders_that_hold_an_earlier_export(
        export_world, leftover):
    """Nothing in the .bat clears <out>\\<comp>\\<kind>, and its own oracle
    takes every file there as this run's: refused before the boot, the
    folder named."""
    world = export_world
    path = Path(world.args[1]) / 'comp' / leftover
    path.parent.mkdir(parents=True)
    path.write_bytes(b'x')
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          RS_PROJECT_CRS=CRS)
    assert code == 1, out
    folder = str(Path(world.args[1]) / 'comp' / leftover.split('\\')[0])
    assert f'ERROR: {folder} already holds files from an earlier export' \
        in out
    assert 'move those folders aside' in out
    assert not _exports(world) and not any(
        '-load' in call for call in world.exe_calls()), \
        'an instance was started for an export that had to be refused'


@windows_only
def test_empty_format_folders_do_not_stop_a_hand_run(export_world):
    world = export_world
    for kind in ('obj', 'fbx', 'ply', 'las'):
        (Path(world.args[1]) / 'comp' / kind / 'sub').mkdir(parents=True)
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          RS_PROJECT_CRS=CRS)
    assert code == 0, out
    assert len(_exports(world)) == 4


@windows_only
def test_skipping_the_ply_skips_the_las_too(export_world):
    world = export_world
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          RS_PROJECT_CRS=CRS, RS_EXPORT_SKIP_PLY='1')
    assert code == 0, out
    assert len(_exports(world)) == 2
    assert [call.split('"')[1].rsplit('\\', 1)[-1]
            for call in _oracle_calls(world)] == ['obj', 'fbx']
    assert 'no' in out and 'point cloud for Nira' in out


# ---- remedy (A) and --keep-project in the .bat ------------------------------

RELABEL_ENV = {'RS_PROJECT_CRS': TWIN, 'RS_EXPORT_RELABEL_TO': CRS,
               'RS_EXPORT_RELABEL_REASON': REASON}


def _relabel_env(world, **changes):
    """RELABEL_ENV with the dive's flight log, which a relabel requires
    (review 2026-10-03), written beside the world."""
    log = world.tmp / 'flight_log_53N.txt'
    log.write_text(FLIGHT_LOG, encoding='ascii')
    return {**RELABEL_ENV, 'RS_EXPORT_FLIGHT_LOG': str(log), **changes}


@windows_only
def test_exportdeliverables_relabels_every_folder_before_its_oracle(
        export_world):
    """Any letter case in, the UTM table's lower-case values out; the twin
    is all RealityScan ever sees, and the -save never persists it."""
    world = export_world
    env = _relabel_env(world, RS_PROJECT_CRS='EPSG:32753',
                       RS_EXPORT_RELABEL_TO='EPSG:32653')
    code, out = world.run('ExportDeliverables.bat', *world.args, **env)
    assert code == 0, out
    out_dir = world.args[1]
    calls = [call for call in world.interpreter_calls()
             if call.startswith(('-m modules.hemisphere_relabel',
                                 '-m modules.export_oracle'))]
    assert calls[:4] == [
        f'-m modules.hemisphere_relabel "{out_dir}\\comp\\{kind}" '
        f'--from {TWIN} --to {CRS} --reason-env RS_EXPORT_RELABEL_REASON '
        f'--flight-log "{env["RS_EXPORT_FLIGHT_LOG"]}"'
        for kind in ('obj', 'fbx', 'ply', 'las')]
    oracle = calls[4:]
    assert len(oracle) == 4 and all(
        call.startswith('-m modules.export_oracle')
        and call.endswith(f'--crs {CRS} --flight-log '
                          f'"{env["RS_EXPORT_FLIGHT_LOG"]}"')
        for call in oracle)
    exe = world.exe_calls()
    save = exe.index(f'-delegateTo RS1 -save "{world.args[0]}"')
    pins = [i for i, call in enumerate(exe) if 'CoordinateSystem' in call]
    assert [exe[i] for i in pins] == [
        f'-delegateTo RS1 -setProjectCoordinateSystem {TWIN}',
        f'-delegateTo RS1 -setOutputCoordinateSystem {TWIN}']
    assert min(pins) > save, 'the save persisted the twin'
    assert not any(CRS in call for call in exe), \
        'RealityScan was handed the real CRS'
    assert 'relabelled (owner decision)' in out


@windows_only
def test_a_relabel_refusal_fails_exportdeliverables_with_6_unverified(
        export_world):
    world = export_world
    world.relabel(2)
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          **_relabel_env(world))
    assert code == ed.EXIT_EXPORT_BLOCKED, out
    assert 'EXPORT NOT RELABELLED' in out
    assert 'REFUSED: the relabel exited 2' in out
    assert len(_relabel_calls(world)) == 4, 'every folder is tried'
    assert _oracle_calls(world) == [], 'an unrelabelled folder was verified'
    assert '--undo' in out


@windows_only
def test_no_interpreter_with_a_relabel_is_7_and_says_not_relabelled(
        export_world):
    """A deliverable still labelled with the twin is never reported done."""
    world = export_world
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          RS_PREFLIGHT='off', RS_PYTHON=None,
                          **_relabel_env(world))
    assert code == ed.EXIT_EXPORT_UNVERIFIED, out
    assert 'EXPORT NOT RELABELLED AND NOT VERIFIED' in out
    assert _relabel_calls(world) == [] and _oracle_calls(world) == []
    assert len(_exports(world)) == 4, 'the export itself ran'


@windows_only
def test_the_tail_relabels_and_verifies_with_the_flight_log(export_world):
    """RS_EXPORT_FLIGHT_LOG: the tail's relabel and oracle judge with the
    nav envelope and zone tag the driver judges with, so the two cannot
    disagree on a relabel only a zone-tagged log can settle. The path is
    quoted wherever it goes - an ampersand in it runs nothing."""
    world = export_world
    log = world.tmp / 'nav & co' / 'flight_log_53N.txt'
    log.parent.mkdir()
    log.write_text(FLIGHT_LOG, encoding='ascii')
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          **_relabel_env(world,
                                         RS_EXPORT_FLIGHT_LOG=str(log)))
    assert code == 0, out
    relabels, oracles = _relabel_calls(world), _oracle_calls(world)
    assert len(relabels) == 4 and len(oracles) == 4
    assert all(call.endswith('--reason-env RS_EXPORT_RELABEL_REASON '
                             f'--flight-log "{log}"') for call in relabels)
    assert all(call.endswith(f'--crs {CRS} --flight-log "{log}"')
               for call in oracles)
    assert f'Flight log for the relabel and the verification: "{log}"' in out


@windows_only
def test_a_flight_log_that_is_not_there_stops_a_hand_run_before_the_boot(
        export_world):
    world = export_world
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          **_relabel_env(world, RS_EXPORT_FLIGHT_LOG=str(
                              world.tmp / 'absent.txt')))
    assert code == 1, out
    text = ' '.join(out.split())
    assert 'RS_EXPORT_FLIGHT_LOG names a file that is not there' in text
    assert 'Nothing was started' in text
    assert world.exe_calls() == ['-getStatus RS1']


@windows_only
def test_a_reason_cmd_would_act_on_reaches_the_relabel_untouched(
        export_world):
    """A hand run may set any reason. It is read with delayed expansion in
    :reasonBlank and handed to the tool by name (--reason-env), so a quote,
    an ampersand, a percent sign or a caret in it runs nothing and arrives
    as written."""
    world = export_world
    reason = 'owner: 100% "sure" & echo INJECTED & ^ !x! <a> | b'
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          **_relabel_env(world,
                                         RS_EXPORT_RELABEL_REASON=reason))
    assert code == 0, out
    assert 'INJECTED' not in out
    seen = (world.py_dir / 'reason.log').read_text(
        encoding='ascii').splitlines()
    assert seen == [f'RS_EXPORT_RELABEL_REASON={reason}'] * 4


@windows_only
@pytest.mark.parametrize('change,said', [
    ({'RS_EXPORT_RELABEL_TO': 'epsg:4326'}, 'is not a WGS 84 UTM zone'),
    ({'RS_PROJECT_CRS': CRS}, f'set RS_PROJECT_CRS={TWIN}'),
    ({'RS_PROJECT_CRS': None}, f'set RS_PROJECT_CRS={TWIN}'),
    ({'RS_EXPORT_RELABEL_REASON': None}, 'RS_EXPORT_RELABEL_REASON is empty'),
    ({'RS_EXPORT_RELABEL_REASON': '   '}, 'RS_EXPORT_RELABEL_REASON is empty'),
    ({'RS_ALLOW_UNPINNED_CRS': '1'}, 'for the local frame'),
    ({}, 'hemisphere_relabel.py is not in'),        # the tool is missing
    # Review 2026-10-03: the nav is the only check that catches a wrong
    # zone, so a relabel never starts without it.
    ({'RS_EXPORT_FLIGHT_LOG': None},
     'RS_EXPORT_RELABEL_TO is set and RS_EXPORT_FLIGHT_LOG is not'),
])
def test_a_hand_run_relabel_is_refused_before_the_boot(export_world, change,
                                                        said):
    world = export_world
    if not change:
        (world.root / 'modules' / 'hemisphere_relabel.py').unlink()
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          **_relabel_env(world, **change))
    assert code == 1, out
    text = ' '.join(out.split())
    assert said in text and 'Nothing was started' in text
    assert world.exe_calls() == ['-getStatus RS1'], \
        'an instance was started for an export that had to be refused'


@windows_only
def test_a_relative_flight_log_reaches_the_tail_absolute(export_world):
    """The tail runs the relabel and the oracle after pushd to the
    checkout root. A relative RS_EXPORT_FLIGHT_LOG passed the check before
    the boot - against the directory the script started in - and was
    unreadable there, after the whole export (review 2026-10-03). It is
    made absolute before it is checked."""
    world = export_world
    nav = world.scripts / 'nav'
    nav.mkdir()
    (nav / 'flight_log_53N.txt').write_text(FLIGHT_LOG, encoding='ascii')
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          **_relabel_env(world, RS_EXPORT_FLIGHT_LOG=(
                              'nav\\flight_log_53N.txt')))
    assert code == 0, out
    absolute = str(nav / 'flight_log_53N.txt')
    relabels, oracles = _relabel_calls(world), _oracle_calls(world)
    assert len(relabels) == 4 and len(oracles) == 4
    assert all(call.endswith(f'--flight-log "{absolute}"')
               for call in relabels + oracles), relabels + oracles


@windows_only
@pytest.mark.parametrize('keep', [None, '1'])
def test_keep_project_takes_the_sweep_and_the_save_out(export_world, keep):
    """NA167's 6 stray "Model N" are an owner question; an export run with
    the project kept must not answer it. The pins still precede the
    export."""
    world = export_world
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          RS_PROJECT_CRS=CRS, RS_EXPORT_KEEP_PROJECT=keep)
    assert code == 0, out
    exe = world.exe_calls()
    changed = [call for call in exe if ' -save ' in call
               or '"Model ' in call or '-deleteSelectedModel' in call]
    pins = [i for i, call in enumerate(exe) if 'CoordinateSystem' in call]
    first_export = next(i for i, call in enumerate(exe)
                        if '-exportModel' in call)
    assert pins and max(pins) < first_export
    if keep:
        assert changed == [], 'the project was modified'
        assert [exe[i] for i in pins] == [
            f'-delegateTo RS1 -setProjectCoordinateSystem {CRS}',
            f'-delegateTo RS1 -setOutputCoordinateSystem {CRS}']
        assert 'Project KEPT' in out
    else:
        assert any(' -save ' in call for call in changed)
        assert any('"Model 1"' in call for call in changed)
        assert len(pins) == 3, 'output pinned for the save, then in memory'
        assert 'Project KEPT' not in out
    assert len(_exports(world)) == 4


@windows_only
def test_an_unclear_keep_project_value_stops_a_hand_run_before_the_boot(
        export_world):
    world = export_world
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          RS_PROJECT_CRS=CRS, RS_EXPORT_KEEP_PROJECT='yes')
    assert code == 1, out
    text = ' '.join(out.split())
    assert 'neither 1 nor 0' in text and 'Nothing was started' in text
    assert world.exe_calls() == ['-getStatus RS1']


# ---- --mesh-suffix in the .bat -----------------------------------------------

def _mesh_exports(world):
    """The OBJ and FBX -exportModel calls: (model, target) per call."""
    found = []
    for call in _exports(world):
        quoted = call.split('"')[1::2]
        if quoted[1].endswith(('.obj', '.fbx')):
            found.append((quoted[0], quoted[1]))
    return found


@windows_only
@pytest.mark.parametrize('suffix,expected', [
    (None, 'Simplified_Textured'), ('', 'Simplified_Textured'),
    ('Smoothed_Textured', 'Smoothed_Textured'), ('mesh_V2', 'mesh_V2')])
@pytest.mark.parametrize('local', [False, True])
def test_exportdeliverables_exports_the_named_mesh(export_world, suffix,
                                                   expected, local):
    """Unset or empty: the GenerateModel deliverable; otherwise the named
    model, as written, for the OBJ and the FBX of both frames. The point
    clouds stay _HighPoly_Raw."""
    world = export_world
    frame = ({'RS_ALLOW_UNPINNED_CRS': '1'} if local
             else {'RS_PROJECT_CRS': CRS})
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          RS_EXPORT_MESH_SUFFIX=suffix, **frame)
    assert code == 0, out
    out_dir, model = world.args[1], f'comp_{expected}'
    assert _mesh_exports(world) == [
        (model, f'{out_dir}\\comp\\obj\\comp.obj'),
        (model, f'{out_dir}\\comp\\fbx\\comp.fbx')]
    clouds = [call for call in _exports(world)
              if '.ply"' in call or '.las"' in call]
    assert len(clouds) == (1 if local else 2)
    assert all(call.split('"')[1] == 'comp_HighPoly_Raw' for call in clouds)
    assert f'Mesh exported as OBJ and FBX: <component>_{expected}' in out


@windows_only
@pytest.mark.parametrize('suffix', BAD_SUFFIXES)
def test_an_invalid_mesh_suffix_stops_a_hand_run_before_the_boot(
        export_world, suffix):
    """Read with delayed expansion only, never echoed: a quote, an
    ampersand or a percent sign in it runs nothing."""
    world = export_world
    code, out = world.run('ExportDeliverables.bat', *world.args,
                          RS_PROJECT_CRS=CRS, RS_EXPORT_MESH_SUFFIX=suffix)
    assert code == 1, out
    text = ' '.join(out.split())
    assert 'RS_EXPORT_MESH_SUFFIX holds a character' in text
    assert 'Nothing was started' in text and 'INJECTED' not in text
    assert world.exe_calls() == ['-getStatus RS1'], \
        'an instance was started for an export that had to be refused'


def test_the_mesh_suffix_is_read_only_through_delayed_expansion():
    """%RS_EXPORT_MESH_SUFFIX% is expanded nowhere: the one read is
    !RS_EXPORT_MESH_SUFFIX! in :meshSuffix, and only the checked copy,
    RS_MESH_SUFFIX, reaches a command line - on the OBJ and FBX exports
    alone."""
    code = [line.strip() for line in _code(_bat('ExportDeliverables.bat'))]
    assert not [line for line in code if '%RS_EXPORT_MESH_SUFFIX' in line]
    assert [line for line in code if 'RS_EXPORT_MESH_SUFFIX!' in line] == [
        'set "suffix=!RS_EXPORT_MESH_SUFFIX!"']
    exports = [line for line in code if line.startswith('call :run '
                                                        '-exportModel ')]
    models = [line.split('"')[1] for line in exports]
    assert models == ['%comp%_%RS_MESH_SUFFIX%', '%comp%_%RS_MESH_SUFFIX%',
                      '%comp%_HighPoly_Raw', '%comp%_HighPoly_Raw']
    assert '\\obj\\' in exports[0] and '\\fbx\\' in exports[1]


@windows_only
@pytest.mark.parametrize('inherited', [None, 'Stray_Model'])
@pytest.mark.parametrize('flag,model', [
    ((), 'c0_Simplified_Textured'),
    (('--mesh-suffix', 'Smoothed_Textured'), 'c0_Smoothed_Textured')])
def test_the_driver_names_the_mesh_the_stub_instance_exports(
        export_world, tmp_path, monkeypatch, inherited, flag, model):
    """Driver to .bat to instance: the variable the driver leaves on the
    environment is the one the script reads (the stand-in launcher hands
    the real script copy exactly that), and a value inherited from a shell
    never reaches it."""
    world = export_world
    if inherited is not None:
        monkeypatch.setenv(ed.MESH_SUFFIX_ENV, inherited)
    runs = []

    def write(exports):
        code, out = world.run(
            'ExportDeliverables.bat', str(tmp_path / 'Assembly.rsproj'),
            str(exports), str(tmp_path / 'components.names'),
            RS_PROJECT_CRS=os.environ.get(ed.CRS_ENV),
            RS_EXPORT_MESH_SUFFIX=os.environ.get(ed.MESH_SUFFIX_ENV))
        runs.append((code, out))
        _make_kinds(exports, ed.EXPORT_KINDS)

    run = ExportRun(tmp_path, monkeypatch, write=write)
    assert run.main('--crs', CRS, *flag) == 0
    [(code, out)] = runs
    assert code == 0, out
    exports = str(tmp_path / 'exports')
    assert _mesh_exports(world) == [
        (model, f'{exports}\\c0\\obj\\c0.obj'),
        (model, f'{exports}\\c0\\fbx\\c0.fbx')]


@pytest.fixture
def final_world(export_world):
    world = export_world
    world.status(running=True, line=STATUS)
    for name in ('Texturing_MaxTextureCount4_8k.xml',
                 'Unwrapping_Simplified_4x8k.xml',
                 'ModelExportParamsObj_Metric.xml'):
        (world.metadata / name).write_text('<Configuration/>\n',
                                           encoding='ascii')
    world.final = world.tmp / 'final'
    world.final_args = ['RSGUI', str(world.final), 'Final', '4x8k', 'false',
                        'objmetric']
    return world


@windows_only
def test_modeltofinal_verifies_its_export_as_local_after_the_save(
        final_world):
    world = final_world
    code, out = world.run('ModelToFinal.bat', *world.final_args,
                          RS_PROJECT_CRS=CRS)
    assert code == 0, out
    (call,) = _oracle_calls(world)
    assert call.startswith(f'-m modules.export_oracle "{world.final}" '
                           '--preset "')
    assert call.endswith('ModelExportParamsObj_Metric.xml" --allow-local '
                         f'--crs {CRS}')
    calls = world.exe_calls()
    export = next(i for i, c in enumerate(calls)
                  if '-exportSelectedModel' in c)
    project = calls.index(f'-delegateTo RSGUI -setProjectCoordinateSystem '
                          f'{CRS}')
    output = calls.index(f'-delegateTo RSGUI -setOutputCoordinateSystem '
                         f'{CRS}')
    assert project < output < export
    assert any(c == '-delegateTo RSGUI -save' for c in calls[export:])
    assert 'FRAME: LOCAL' in out and 'NOT publishable' in out


@windows_only
def test_an_oracle_block_fails_modeltofinal_with_6_and_keeps_the_save(
        final_world):
    world = final_world
    world.oracle(2)
    code, out = world.run('ModelToFinal.bat', *world.final_args)
    assert code == ed.EXIT_EXPORT_BLOCKED, out
    assert 'EXPORT BLOCKED' in out
    assert '-delegateTo RSGUI -save' in world.exe_calls()
    assert not any('CoordinateSystem' in c for c in world.exe_calls()), \
        'no CRS was given, and none may be pinned'


@windows_only
def test_modeltofinal_without_an_interpreter_says_not_verified(final_world):
    world = final_world
    world.pins([])
    code, out = world.run('ModelToFinal.bat', *world.final_args,
                          RS_PREFLIGHT='off', RS_PYTHON=None)
    assert code == 0, out
    assert 'EXPORT NOT VERIFIED' in out and 'FRAME: LOCAL' in out
    assert _oracle_calls(world) == []
