"""The preflight gate must stop a run that RealityScan would complete
wrongly, repair what it can, and never report "fine" for something it
could not read.

Every test here traces to one incident: the NA167 deliverables were
exported in LOCAL coordinates (2026-10-01) because the presets said so,
and nothing in the pipeline had ever read a params file's content, the
install's format files beyond one GUID, or the app settings RealityScan
keeps in the registry. Each of those fails with exit code 0.

Nothing below touches the real registry, the real RealityScan install or
the repo's Metadata: every gate test builds a scratch install, a scratch
Metadata and a synthetic registry blob in tmp_path and injects them. The
exceptions are the tests named test_smoke_repo_*, which read the
repository's own data on purpose.
"""

import hashlib
import json
import logging
import os
import re
import shutil
import struct
import subprocess
import sys
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import flightlog_format as ff       # noqa: E402
from modules import rs_preflight as pf           # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(REPO, 'modules', 'realityscan_interface', 'RS_CLI',
                       'Scripts')

STOCK = '{11111111-1111-1111-1111-111111111111}'
OURS = '{22222222-2222-2222-2222-222222222222}'
STOCK_CAL = '{33333333-3333-3333-3333-333333333333}'
OURS_CAL = '{44444444-4444-4444-4444-444444444444}'
NOWHERE = '{99999999-9999-9999-9999-999999999999}'


# ---------------------------------------------------------------------------
# Synthetic registry
# ---------------------------------------------------------------------------

def blob(records):
    """RealityScan's appConfig serialisation, from (name, type, value)."""
    out = struct.pack('<I', len(records))
    for name, kind, value in records:
        out += struct.pack('<H', len(name)) + name.encode('utf-16-le')
        out += struct.pack('<I', kind)
        if kind == 1:
            out += struct.pack('<i', value)
        elif kind == 2:
            out += struct.pack('<I', value)
        elif kind == 3:
            out += bytes([1 if value else 0])
        elif kind == 4:
            out += struct.pack('<d', value)
        elif kind == 5:
            out += struct.pack('<H', len(value)) + value.encode('utf-16-le')
        elif kind == 7:
            out += struct.pack('<Q', value)
        else:
            out += value
    return out


# The names and types are the ones the live blob uses; the values are
# invented. eosUserDescription stands in for the account data the real
# blob carries, which no reader may hand out.
PINNED = [
    ('mvsRR_ScaleX', 4, 1.0),
    ('autoSave', 3, False),
    ('eosUserDescription', 5, 'SYNTHETIC-ACCOUNT-TEXT'),
    ('appProcessActionTime', 1, 0),
    ('appQuitOnError', 3, False),
    ('AppIncSubdirs', 3, True),
    ('appCacheLocation', 1, 3),
    ('selectedCudaGpuDevices', 7, 2 ** 64 - 1),
    ('appProcessAction', 2, 2),
]


def shared(build=(2, 2, 0, 119430)):
    return blob([('_appMinorVersion', 1, build[1]),
                 ('_appBuildVersion', 1, build[3]),
                 ('_appVersion', 1, build[0]),
                 ('_appSubVersion', 1, build[2])])


def registry(records=PINNED, **values):
    """A registry_reader over a dict. Pass name=None to drop a value."""
    store = {'appConfig': blob(records), 'appSharedConfig': shared(),
             'isCleanInstall': 0,
             'lastRunVersion': struct.pack('<6i', 2, 2, 0, 119430, 667, 4)}
    store.update(values)
    return lambda name: store.get(name)


# ---------------------------------------------------------------------------
# Scratch install + Metadata
# ---------------------------------------------------------------------------

def flightlogs(*guids, columns=3):
    body = ''.join(
        f'    <format id="{guid}" desc="t" '
        f'reader="RealityScan.Import.CSVFlightLog">\r\n'
        f'        <parser allowedSeparators=",; &tab;">\r\n'
        + ''.join(f'            <C{i} index="{i}" format="value"/>\r\n'
                  for i in range(columns))
        + '        </parser>\r\n    </format>\r\n' for guid in guids)
    return f'<FlightLogs>\r\n{body}</FlightLogs>\r\n'


def calibration(*guids):
    body = ''.join(f'    <format id="{guid}" mask="*.csv" desc="t">\r\n'
                   f'        <body>x</body>\r\n    </format>\r\n'
                   for guid in guids)
    return f'<CalibrationExport>\r\n{body}</CalibrationExport>\r\n'


def params(*entries, comment=''):
    lines = ''.join(f'  <entry key="{k}" value="{v}"/>\r\n'
                    for k, v in entries)
    return f'<Configuration>\r\n{comment}{lines}</Configuration>\r\n'


UNWRAP = ('<Configuration id="{54A4029C-DE57-43F6-8F81-75C62E159021}">\r\n'
          '  <!-- gutter 2: what <entry key="unwrapGutter" value="9"/>\r\n'
          '       would break is the atlas packing. -->\r\n'
          '  <entry key="unwrapMaxTexResolution" value="8192"/>\r\n'
          '  <entry key="unwrapGutter" value="2"/>\r\n'
          '  <entry key="unwrapStyle" value="Adaptive"/>\r\n'
          '</Configuration>\r\n')

MANIFEST = '''<PreflightManifest>
  <preset file="Unwrap.xml" panel="unwrap" style="Adaptive" rules="strict">
    <require key="unwrapStyle" value="Adaptive"/>
    <require key="unwrapGutter" value="2"/>
  </preset>
  <preset file="Old.xml" panel="unwrap" style="Adaptive" rules="legacy"/>
  <preset file="Fixed.xml" panel="unwrap" style="Fixed" rules="legacy"/>
  <preset file="Export.xml" panel="export" style="OBJ" rules="export" frame="2"/>
</PreflightManifest>
'''

PINS = params(('appAutoSaveMode', 'false'), ('appQuitOnError', 'false'),
              ('appProcessActionTime', '0'),
              ('appProcessAction', 'ExecuteProgram'),
              ('appIncSubdirs', 'true'))

TABLE = {
    'AlignZone.bat': pf.Workflow(
        params=('Align.xml', 'Registration.xml'),
        fallback=('FlightLog.xml',),
        overrides=(('RS_ALIGN_PARAMS', 'Align.xml'),
                   ('RS_REGISTRATION_PARAMS', 'Registration.xml'))),
    'Model.bat': pf.Workflow(params=('Unwrap.xml',), reconstructs=True),
    'Export.bat': pf.Workflow(params=('Export.xml',)),
    'Legacy.bat': pf.Workflow(params=('Old.xml', 'Fixed.xml')),
    'Grow.bat': pf.Workflow(overrides=(('RS_GROW_FLIGHT_LOG_PARAMS', ''),)),
}

# Which of those files exist to name a format GUID (pf.FORMAT_SLOTS).
SLOTS = {
    'FlightLog.xml': pf.SLOT_FLIGHTLOG,
    'Registration.xml': pf.SLOT_REGISTRATION,
    'RS_GROW_FLIGHT_LOG_PARAMS': pf.SLOT_FLIGHTLOG,
}

# Which of them a workflow's cmd loop replays as -set commands
# (pf.CMD_SET_LISTS).
SET_LISTS = ('Align.xml', 'RS_ALIGN_PARAMS')


class World:
    """One scratch RealityScan install, Metadata and registry."""

    def __init__(self, root):
        self.root = root
        self.install = root / 'install'
        self.metadata = root / 'Metadata'
        self.reference = self.metadata / '_gui_reference'
        self.repo = root / 'repo'
        for d in (self.install, self.reference, self.repo):
            d.mkdir(parents=True)
        (self.install / 'RealityScan.exe').write_bytes(b'')
        self.put(self.repo / 'flightlogs.xml', flightlogs(STOCK, OURS))
        self.put(self.repo / 'calibration.xml',
                 calibration(STOCK_CAL, OURS_CAL))
        self.put(self.install / 'flightlogs.xml', flightlogs(STOCK, OURS))
        self.put(self.install / 'flightlogs.xml.bak', flightlogs(STOCK))
        self.put(self.install / 'calibration.xml',
                 calibration(STOCK_CAL, OURS_CAL))
        self.put(self.install / 'calibration.xml.bak',
                 calibration(STOCK_CAL))
        self.put(self.metadata / 'AppSettingsPins.xml', PINS)
        self.put(self.reference / 'manifest.xml', MANIFEST)
        self.put(self.reference / 'unwrap_Adaptive.xml',
                 params(('unwrapStyle', 'Adaptive'), ('unwrapGutter', '2'),
                        ('unwrapMaxTexResolution', '4096')))
        self.put(self.reference / 'export_OBJ.xml',
                 params(('MvsExportcoordinatesystemtype', '2'),
                        ('MvsMeshExportNormals', 'false')))
        self.put(self.metadata / 'Unwrap.xml', UNWRAP)
        self.put(self.metadata / 'Old.xml',
                 params(('unwrapStyle', 'Adaptive'),
                        ('unwrapMaxTexelSize', '4')))
        self.put(self.metadata / 'Fixed.xml',
                 params(('unwrapStyle', 'Fixed')))
        self.put(self.metadata / 'Export.xml',
                 params(('MvsExportcoordinatesystemtype', '2'),
                        ('MvsMeshExportNormals', 'false')))
        self.put(self.metadata / 'Align.xml', params(('sfmX', '1')))
        self.put(self.metadata / 'FlightLog.xml',
                 params(('gpsLogFileFormat', OURS)))
        self.put(self.metadata / 'Registration.xml',
                 params(('calexFileFormatId', OURS_CAL)))
        self.reader = registry()

    @staticmethod
    def put(path, text, bom=False):
        path.write_bytes((b'\xef\xbb\xbf' if bom else b'')
                         + text.encode('utf-8'))

    def md(self, name):
        return str(self.metadata / name)

    def kw(self, **extra):
        out = dict(install_dir=str(self.install),
                   metadata_dir=str(self.metadata),
                   registry_reader=self.reader, env={})
        out.update(extra)
        return out

    def check(self, workflow='all', **extra):
        return pf.check(workflow, **self.kw(**extra))

    def gate(self, workflow='all', **extra):
        return pf.gate(workflow, **self.kw(**extra))

    def snapshot(self):
        state = {}
        for base, _dirs, files in os.walk(self.root):
            for name in files:
                path = os.path.join(base, name)
                with open(path, 'rb') as handle:
                    state[os.path.relpath(path, self.root)] = (
                        os.stat(path).st_mtime_ns,
                        hashlib.sha256(handle.read()).hexdigest())
        return state


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = World(tmp_path)
    monkeypatch.setattr(ff, 'MANAGED_FILES', (
        ('flightlogs.xml', str(w.repo / 'flightlogs.xml')),
        ('calibration.xml', str(w.repo / 'calibration.xml'))))
    monkeypatch.setattr(pf, 'WORKFLOWS', TABLE)
    monkeypatch.setattr(pf, 'FORMAT_SLOTS', SLOTS)
    monkeypatch.setattr(pf, 'CMD_SET_LISTS', SET_LISTS)
    monkeypatch.setattr(pf, '_handshake_dir',
                        lambda: str(tmp_path / 'handshake'))
    pf.clear_cache()
    yield w
    pf.clear_cache()


def found(report, code, severity=None):
    return [f for f in report.findings if f.code == code
            and (severity is None or f.severity == severity)]


def one(report, code, severity):
    hits = found(report, code)
    assert len(hits) == 1, [(f.code, f.severity, f.subject)
                            for f in report.findings]
    assert hits[0].severity == severity, hits[0]
    return hits[0]


# ---------------------------------------------------------------------------
# The registry blob
# ---------------------------------------------------------------------------

def test_app_config_is_read_through_the_alias_map():
    """The registry does not use the CLI's names: autoSave is
    appAutoSaveMode, AppIncSubdirs is appIncSubdirs, and the two enums are
    stored as numbers. Compared by raw name, every pin would read as
    'not stored' and be reported as drift on every run."""
    config = pf.read_app_config(registry())
    assert dict(config) == {
        'appAutoSaveMode': 'false', 'appQuitOnError': 'false',
        'appProcessActionTime': '0', 'appProcessAction': 'ExecuteProgram',
        'appIncSubdirs': 'true', 'appCacheLocation': 'Custom'}
    assert config.problem is None
    assert config.absent == () and config.unreadable == ()
    assert config.decoded == config.declared == len(PINNED)


def test_app_config_hands_out_only_the_settings_asked_for():
    """The blob also carries account text. Nothing but the named settings
    leaves the reader, and an account key cannot be asked for at all."""
    config = pf.read_app_config(registry(), keys=['appQuitOnError'])
    assert dict(config) == {'appQuitOnError': 'false'}
    assert 'SYNTHETIC-ACCOUNT-TEXT' not in repr(dict(config))
    with pytest.raises(ValueError, match='never read'):
        pf.read_app_config(registry(), keys=['eosUserDescription'])


def test_a_setting_that_is_not_stored_is_absent_not_unreadable():
    config = pf.read_app_config(registry(), keys=['appNoSuchSetting'])
    assert dict(config) == {}
    assert config.absent == ('appNoSuchSetting',)
    assert config.problem is None


def test_an_unknown_record_type_stops_the_read_without_guessing():
    """An unknown value type has an unknown LENGTH. Everything before it
    is trusted; what follows is reported unreadable, never guessed at by
    resynchronising on something that looks like a name."""
    records = PINNED[:4] + [('futureThing', 6, b'\x01\x02\x03\x04')] \
        + PINNED[4:]
    config = pf.read_app_config(registry(records))
    assert config['appAutoSaveMode'] == 'false'
    assert config['appProcessActionTime'] == '0'
    assert 'appQuitOnError' not in config
    assert set(config.unreadable) == {'appQuitOnError', 'appIncSubdirs',
                                      'appProcessAction', 'appCacheLocation'}
    assert 'futureThing' in config.problem and 'type 6' in config.problem
    assert config.decoded == 4 and config.declared == len(records)


@pytest.mark.parametrize('raw', [b'', b'\x01', b'\xff' * 40,
                                 blob(PINNED)[:57], 'not bytes'])
def test_a_damaged_blob_is_reported_never_raised(raw):
    config = pf.read_app_config(registry(appConfig=raw))
    assert config.problem
    assert set(config) | set(config.unreadable) | set(config.absent) \
        == set(pf.READABLE_APP_SETTINGS)


def test_a_blob_with_trailing_bytes_says_so():
    config = pf.read_app_config(registry(appConfig=blob(PINNED) + b'\x00'))
    assert '1 byte(s) follow' in config.problem
    assert config['appIncSubdirs'] == 'true'


def test_a_setting_stored_twice_says_so_and_keeps_the_first():
    """Two records under one name: which of them RealityScan applies is
    not known, so the read is reported as partial instead of quietly
    handing out whichever came last."""
    config = pf.read_app_config(registry(PINNED + [('autoSave', 3, True)]))
    assert '"autoSave" is stored twice' in config.problem
    assert config['appAutoSaveMode'] == 'false'


def test_an_absent_or_unreadable_registry_is_a_problem_not_a_crash():
    config = pf.read_app_config(registry(appConfig=None))
    assert 'not stored' in config.problem
    assert set(config.unreadable) == set(pf.READABLE_APP_SETTINGS)

    def denied(name):
        raise PermissionError('access denied')
    config = pf.read_app_config(denied)
    assert 'access denied' in config.problem and dict(config) == {}


def test_an_unmapped_enum_ordinal_is_returned_as_the_number_it_is():
    """appCacheLocation's ordinals are not the Help's row order (Custom is
    stored as 3), so a number nobody measured is not given a name."""
    records = [(n, k, 0 if n == 'appCacheLocation' else v)
               for n, k, v in PINNED]
    assert pf.read_app_config(registry(records))['appCacheLocation'] == '0'


def test_build_comes_from_the_shared_config_then_last_run():
    assert pf.read_build(registry()) == (2, 2, 0, 119430)
    assert pf.read_build(registry(appSharedConfig=None)) == (2, 2, 0, 119430)
    assert pf.read_build(registry(appSharedConfig=None,
                                  lastRunVersion=None)) is None
    assert pf.read_build(registry(appSharedConfig=b'junk',
                                  lastRunVersion=b'xx')) is None


@pytest.mark.parametrize('left,right,same', [
    ('true', '0x1', True), ('true', '-1', True), ('false', '0', True),
    ('true', 'false', False), ('1', '1.0', True), ('0x61a8', '25000', True),
    ('8192', '4096', False), ('Geometric', 'geometric', False),
    ('Custom', 'Custom', True), ('true', 'Custom', False),
    ('true', '1', True), ('true', '1.0', True), ('true', '2', False),
    ('true', '8192', False), ('false', '2', False), ('false', '0x0', True)])
def test_values_compare_as_realityscan_reads_them(left, right, same):
    """One key is spelled true, 0x1 and -1 across RealityScan's own
    exports; reading that as drift would rewrite a file on every run."""
    assert pf.same_value(left, right) is same
    assert pf.same_value(right, left) is same


# ---------------------------------------------------------------------------
# A healthy world, and that check() only reads
# ---------------------------------------------------------------------------

def test_a_healthy_setup_passes_every_tier(world):
    report = world.check()
    assert report.ok and not report.absent
    assert report.counts()['BLOCK'] == 0 and report.counts()['FIXABLE'] == 0
    assert report.build == '2.2.0.119430'
    assert report.install_dir == str(world.install)
    tiers = {f.tier for f in report.findings}
    assert {pf.TIER_INSTALL, pf.TIER_FIRST_LAUNCH, pf.TIER_INSTALL_XML,
            pf.TIER_PARAMS, pf.TIER_APP_SETTINGS,
            pf.TIER_RECONSTRUCTION} <= tiers
    for f in report.findings:
        assert f.severity in pf.SEVERITIES and f.message and f.subject


def test_check_never_writes_whatever_it_finds(world):
    """A check that repaired, backed up or logged to disk would make
    'look before you run' change the thing looked at."""
    world.put(world.metadata / 'Unwrap.xml',
              UNWRAP.replace('value="2"/>\r\n  <entry key="unwrapStyle"',
                             'value="10"/>\r\n  <entry key="unwrapStyle"'),
              bom=True)
    world.put(world.install / 'flightlogs.xml', flightlogs(STOCK))
    (world.metadata / 'Fixed.xml').unlink()
    before = world.snapshot()

    report = world.check()

    assert world.snapshot() == before
    assert report.counts()['FIXABLE'] >= 3 and report.blocked
    assert not list(world.root.rglob('*.tmp'))
    assert not (world.metadata / 'Unwrap.xml.bak').exists()


def test_findings_serialise(world):
    report = world.check()
    data = json.loads(json.dumps(report.as_dict()))
    assert data['schema'] == pf.REPORT_SCHEMA and data['ok'] is True
    assert data['export_profile_severity'] == pf.EXPORT_PROFILE_SEVERITY
    assert data['export_frame'] == pf.FRAME_GEOREFERENCED, (
        'the whole table depends on the frame, so it is recorded')
    assert json.loads(json.dumps(world.check('Model.bat').as_dict()))[
        'export_frame'] is None
    assert set(data['findings'][0]) == {'tier', 'severity', 'subject',
                                        'code', 'message'}
    assert data['counts']['BLOCK'] == 0
    assert [p['key'] for p in data['pins']] == [
        'appAutoSaveMode', 'appQuitOnError', 'appProcessActionTime',
        'appProcessAction', 'appIncSubdirs']
    assert 'SYNTHETIC-ACCOUNT-TEXT' not in json.dumps(data)
    assert report.text().isascii()


# ---------------------------------------------------------------------------
# Tier: install
# ---------------------------------------------------------------------------

def test_a_missing_executable_is_realityscan_absent(world):
    (world.install / 'RealityScan.exe').unlink()
    report = world.check()
    finding = one(report, 'realityscan-absent', pf.BLOCK)
    assert 'RS_EXECUTABLE' in finding.message
    assert report.absent and report.exit_code == pf.EXIT_ABSENT
    with pytest.raises(pf.PreflightError) as refused:
        world.gate()
    assert refused.value.exit_code == pf.EXIT_ABSENT


def test_install_dir_follows_the_executable(world):
    report = pf.check('base', exe=str(world.install / 'RealityScan.exe'),
                      metadata_dir=str(world.metadata),
                      registry_reader=world.reader, env={})
    assert report.install_dir == str(world.install)
    assert report.exe == str(world.install / 'RealityScan.exe')


def test_an_unknown_build_warns_and_does_not_block(world):
    world.reader = registry(appSharedConfig=shared((2, 3, 0, 200001)),
                            lastRunVersion=struct.pack(
                                '<6i', 2, 3, 0, 200001, 1, 1))
    report = world.check()
    finding = one(report, 'build-unverified', pf.WARN)
    assert '2.3.0.200001' in finding.message
    assert 'KNOWN_BUILDS' in finding.message
    assert report.ok


def test_an_unknown_registry_layout_warns_and_does_not_block(world):
    """A layout this reader does not know must never be a dead end: the
    operator cannot fix RealityScan's registry format."""
    world.reader = registry(appSharedConfig=b'\x07\x00', lastRunVersion=b'x')
    report = world.check()
    one(report, 'build-unknown', pf.WARN)
    assert report.ok and report.build is None


def test_two_build_numbers_that_disagree_are_said_out_loud(world):
    world.reader = registry(appSharedConfig=shared((2, 2, 0, 120000)))
    report = world.check()
    finding = one(report, 'build-ambiguous', pf.WARN)
    assert '2.2.0.120000' in finding.message
    assert '2.2.0.119430' in finding.message


# ---------------------------------------------------------------------------
# Tier: first launch
# ---------------------------------------------------------------------------

def test_a_never_started_realityscan_blocks_with_the_remedy(world):
    world.reader = lambda name: None
    finding = one(world.check(), 'never-launched', pf.BLOCK)
    assert 'Start RealityScan once, sign in, close it' in finding.message


def test_a_registry_that_shows_no_start_does_not_block_an_attach(world):
    """Attach and reuse talk to an instance that is running, so
    RealityScan HAS been started; an empty registry there is an unknown
    layout, which must never be a dead end."""
    world.reader = lambda name: None
    for mode in ('attach', 'reuse'):
        report = world.check(mode=mode)
        one(report, 'first-launch-unclear', pf.WARN)
        assert report.ok, mode


def test_a_clean_install_flag_without_a_last_run_blocks(world):
    world.reader = registry(isCleanInstall=1, lastRunVersion=None)
    finding = one(world.check(), 'never-launched', pf.BLOCK)
    assert 'isCleanInstall=1' in finding.message


@pytest.mark.parametrize('values', [dict(isCleanInstall=1),
                                    dict(lastRunVersion=None)])
def test_an_unclear_first_launch_state_warns(world, values):
    world.reader = registry(**values)
    report = world.check()
    one(report, 'first-launch-unclear', pf.WARN)
    assert not found(report, 'never-launched')


def test_an_unreadable_registry_warns_in_every_tier_that_needs_it(world):
    def denied(name):
        raise PermissionError('access denied')
    world.reader = denied
    report = world.check()
    assert not report.blocked
    assert {f.tier for f in found(report, 'registry-unreadable')} == {
        pf.TIER_INSTALL, pf.TIER_FIRST_LAUNCH}
    one(report, 'registry-partial', pf.WARN)


# ---------------------------------------------------------------------------
# Tier: install xml
# ---------------------------------------------------------------------------

def test_a_named_format_missing_from_the_install_is_repaired(world, caplog):
    """The original incident: an update reverted flightlogs.xml and every
    import silently dropped the columns our format defined."""
    world.put(world.install / 'flightlogs.xml', flightlogs(STOCK))
    finding = one(world.check('AlignZone.bat'), 'format-missing',
                  pf.FIXABLE)
    assert OURS in finding.subject and 'FlightLog.xml' in finding.message

    with caplog.at_level(logging.INFO):
        report = world.gate('AlignZone.bat',
                            logger=logging.getLogger('preflight-test'))

    assert OURS in ff.defined_guids(str(world.install / 'flightlogs.xml'))
    fixed = one(report, 'format-missing', pf.FIXED)
    assert 'format(s) written' in fixed.message
    assert any('[FIXED]' in r.getMessage() for r in caplog.records)
    assert report.ok


def test_a_missing_format_under_refuse_blocks_with_the_command(world):
    world.put(world.install / 'flightlogs.xml', flightlogs(STOCK))
    env = {'RS_PREFLIGHT_REPAIR': 'refuse'}
    finding = one(world.check('AlignZone.bat', env=env), 'format-missing',
                  pf.BLOCK)
    assert 'modules.flightlog_format --install' in finding.message
    assert str(world.install) in finding.message
    with pytest.raises(pf.PreflightError):
        world.gate('AlignZone.bat', env=env)
    assert OURS not in ff.defined_guids(str(world.install / 'flightlogs.xml'))


def test_a_guid_no_copy_defines_blocks(world):
    world.put(world.metadata / 'FlightLog.xml',
              params(('gpsLogFileFormat', NOWHERE)))
    finding = one(world.check('AlignZone.bat'), 'format-undefined', pf.BLOCK)
    assert NOWHERE in finding.subject
    assert 'Correct the GUID' in finding.message


@pytest.mark.parametrize('value', [
    'foo', '', OURS.strip('{}'), OURS.strip('{}').lower(), '{not-a-guid}',
    f'x {OURS}'])
@pytest.mark.parametrize('name,key', [
    ('FlightLog.xml', 'gpsLogFileFormat'),
    ('Registration.xml', 'calexFileFormatId')])
def test_a_format_value_that_is_not_a_guid_blocks(world, name, key, value):
    """These fell through every branch and were counted in the OK line:
    the tier kept the raw value, flightlog_format answers in upper-cased
    GUIDs, so 'foo' was never "missing" - while 'FOO' blocked. GrowZone
    and MergeZoneComponents import flight logs with no other guard (so did
    GuiWorkbench until it was archived, 2026-10-04); RealityScan cannot
    resolve the id, falls back and drops columns, exit code 0."""
    world.put(world.metadata / name, params((key, value)))
    report = world.check('AlignZone.bat')
    finding = one(report, 'format-undefined', pf.BLOCK)
    assert 'is not a format id' in finding.message and key in finding.message
    assert name in finding.message
    assert not [f for f in found(report, 'formats', pf.OK)
                if f.subject == finding.subject.split()[0]]
    with pytest.raises(pf.PreflightError):
        world.gate('AlignZone.bat')


def test_a_guid_is_matched_whatever_its_case(world):
    world.put(world.metadata / 'FlightLog.xml',
              params(('gpsLogFileFormat', f' {OURS.lower()} ')))
    report = world.check('AlignZone.bat')
    assert report.ok and not found(report, 'format-undefined')
    assert '1 format(s)' in [f for f in found(report, 'formats', pf.OK)
                            if f.subject == 'flightlogs.xml'][0].message


def stock_differs(world):
    """The install's layout of STOCK has five columns, the repo mirror
    three; the pristine .bak holds it, so it is a stock format."""
    world.put(world.install / 'flightlogs.xml',
              flightlogs(STOCK, columns=5).replace(
                  '</FlightLogs>', '') + flightlogs(OURS).replace(
                  '<FlightLogs>\r\n', ''))
    world.put(world.install / 'flightlogs.xml.bak',
              flightlogs(STOCK, columns=5))
    return (world.install / 'flightlogs.xml').read_bytes()


def test_a_named_format_whose_layout_differs_blocks_stock_or_not(world):
    """The gate said WARN ("never stops a run") for a stock format the run
    NAMES, while flightlog_format.assert_format_installed refuses that
    exact state - and that assert guards the align only. Grow, merge and
    night-grow imports went on to parse by the installed columns. One
    verdict, in both guards; the stock format is still never rewritten."""
    before = stock_differs(world)
    world.put(world.metadata / 'FlightLog.xml',
              params(('gpsLogFileFormat', STOCK)))

    with pytest.raises(pf.PreflightError) as stopped:
        world.gate('AlignZone.bat')

    finding = one(stopped.value.report, 'format-stock-differs', pf.BLOCK)
    assert 'INSTALLED layout' in finding.message
    assert f'--replace {STOCK}' in finding.message
    assert 'correct that block' in finding.message
    assert (world.install / 'flightlogs.xml').read_bytes() == before
    with pytest.raises(ff.FlightLogFormatError, match='DIFFERENT layout'):
        ff.assert_format_installed(world.md('FlightLog.xml'),
                                   install_dir=str(world.install))


def test_a_stock_format_nothing_names_is_never_a_reason_to_stop(world):
    """The repo's mirror of a stock format may differ from what Epic
    ships. While no params file names it, that is the mirror's problem:
    it is not looked at, not rewritten, and stops nothing."""
    before = stock_differs(world)

    report = world.gate('AlignZone.bat')

    assert report.ok
    assert not [f for f in report.findings if STOCK in f.subject]
    assert (world.install / 'flightlogs.xml').read_bytes() == before


def test_a_named_format_the_repo_does_not_mirror_is_presence_only(world):
    """Installed, named, and absent from the repo copy: there is no
    layout to compare, so it must not be counted among the formats
    verified 'with the repository layout'."""
    world.put(world.repo / 'flightlogs.xml', flightlogs(OURS))
    world.put(world.metadata / 'FlightLog.xml',
              params(('gpsLogFileFormat', STOCK)))
    report = world.check('AlignZone.bat')
    finding = one(report, 'format-unmirrored', pf.WARN)
    assert 'only its PRESENCE' in finding.message and report.ok
    assert not [f for f in found(report, 'formats', pf.OK)
                if f.subject == 'flightlogs.xml']


def stale_ours(world, bak=True):
    """Our format is installed with an EARLIER layout (seven columns)."""
    if not bak:
        (world.install / 'flightlogs.xml.bak').unlink()
    world.put(world.install / 'flightlogs.xml',
              flightlogs(STOCK).replace('</FlightLogs>\r\n', '')
              + flightlogs(OURS, columns=7).replace('<FlightLogs>\r\n', ''))


def test_a_stale_format_nothing_proves_is_ours_blocks_when_needed(world):
    stale_ours(world, bak=False)
    finding = one(world.check('AlignZone.bat'), 'format-unproven', pf.BLOCK)
    assert f'--replace {OURS}' in finding.message


def test_a_stale_copy_of_our_own_format_is_replaced(world):
    """The plan's column-mismatch repair, through the gate: the GUID
    resolves, so nothing is 'missing', and RealityScan would parse by the
    old columns. The .bak proves the format is ours, so it is replaced."""
    stale_ours(world)
    finding = one(world.check('AlignZone.bat'), 'format-stale', pf.FIXABLE)
    assert 'has a stale layout' in finding.message

    report = world.gate('AlignZone.bat')

    one(report, 'format-stale', pf.FIXED)
    assert report.ok
    installed = str(world.install / 'flightlogs.xml')
    assert ff.column_count(installed, OURS) == 3
    assert ff.mismatched_formats('flightlogs.xml',
                                 install_dir=str(world.install)) == []


def test_a_vouched_format_stays_ours_for_the_gate(world):
    """--replace on an install with no .bak used to turn our format into
    'stock' for good: the .bak was then made from the hand-merged file.
    The next layout change was a stale format nothing repaired."""
    stale_ours(world, bak=False)
    assert ff.main(['--install', '--install-dir', str(world.install),
                    '--replace', OURS]) == 0
    assert world.check('AlignZone.bat').ok

    world.put(world.repo / 'flightlogs.xml', flightlogs(STOCK)
              .replace('</FlightLogs>\r\n', '')
              + flightlogs(OURS, columns=4).replace('<FlightLogs>\r\n', ''))
    one(world.check('AlignZone.bat'), 'format-stale', pf.FIXABLE)
    report = world.gate('AlignZone.bat')
    one(report, 'format-stale', pf.FIXED)
    assert ff.column_count(str(world.install / 'flightlogs.xml'), OURS) == 4


@pytest.mark.parametrize('mode', ['attach', 'reuse'])
def test_a_repair_under_a_running_instance_stops_the_run_that_needs_it(
        world, mode):
    """The file is repaired - but the instance this run talks to started
    before the repair, and nothing establishes that RealityScan re-reads
    flightlogs.xml per import. Reporting [FIXED] and letting the import
    run would be the original silent column drop again."""
    world.put(world.install / 'flightlogs.xml', flightlogs(STOCK))
    finding = one(world.check('AlignZone.bat', mode=mode), 'format-missing',
                  pf.FIXABLE)
    assert 'STOPPED until the instance has been restarted' in finding.message

    with pytest.raises(pf.PreflightError) as stopped:
        world.gate('AlignZone.bat', mode=mode)

    report = stopped.value.report
    one(report, 'format-missing', pf.FIXED)
    restart = one(report, 'instance-restart', pf.BLOCK)
    assert OURS in restart.subject and mode in restart.message
    assert 'Restart that instance' in restart.message
    assert OURS in ff.defined_guids(str(world.install / 'flightlogs.xml'))


def test_a_repair_under_a_running_instance_only_warns_a_run_that_does_not(
        world):
    world.put(world.install / 'flightlogs.xml', flightlogs(STOCK))
    report = world.gate('Export.bat', mode='attach')
    one(report, 'format-missing', pf.FIXED)
    warned = one(report, 'instance-restart', pf.WARN)
    assert 'before a run that does' in warned.message and report.ok


def test_a_half_finished_repair_still_changed_the_file_it_reached(
        world, monkeypatch):
    """The repair wrote flightlogs.xml and then failed on calibration.xml.
    The format is in the file now - written under the running instance -
    whatever the repair call reported."""
    world.put(world.install / 'flightlogs.xml', flightlogs(STOCK))

    def half(install_dir=None, logger=None, **_kwargs):
        ff.install_repo_formats(
            install_dir=install_dir, logger=logger,
            repo_flightlogs=str(world.repo / 'flightlogs.xml'))
        raise ff.FlightLogFormatError('calibration.xml refused the write')
    monkeypatch.setattr(ff, 'install_all_managed', half)

    with pytest.raises(pf.PreflightError) as stopped:
        world.gate('AlignZone.bat', mode='attach')

    restart = one(stopped.value.report, 'instance-restart', pf.BLOCK)
    assert OURS in restart.subject
    assert all(f.subject != 'flightlogs.xml'
               for f in found(stopped.value.report, 'formats', pf.OK))


def test_a_corrupt_install_xml_blocks_the_run_that_names_a_format(world):
    """Unreadable is not 'nothing missing'."""
    world.put(world.install / 'flightlogs.xml', '<FlightLogs><format id=')
    finding = one(world.check('AlignZone.bat'), 'install-xml-unreadable',
                  pf.BLOCK)
    assert 'not well-formed' in finding.message
    pf.clear_cache()
    report = world.check('Export.bat')
    one(report, 'install-xml-unreadable', pf.WARN)
    assert not [f for f in found(report, 'formats', pf.OK)
                if f.subject == 'flightlogs.xml']


def test_a_failed_install_repair_blocks_only_what_needs_the_format(
        world, monkeypatch):
    """No Administrator rights on a fresh machine: the align, which names
    the format, must stop with the command; an export, which names no
    flight-log format at all, must not be stopped by it."""
    world.put(world.install / 'flightlogs.xml', flightlogs(STOCK))

    def refused(**_kwargs):
        raise ff.FlightLogFormatError('No permission to write; run as '
                                      'Administrator: THE-COMMAND')
    monkeypatch.setattr(ff, 'install_all_managed', refused)

    with pytest.raises(pf.PreflightError) as stopped:
        world.gate('AlignZone.bat')
    blocked = one(stopped.value.report, 'format-missing', pf.BLOCK)
    assert 'THE-COMMAND' in blocked.message

    pf.clear_cache()
    report = world.gate('Export.bat')
    warned = one(report, 'format-missing', pf.WARN)
    assert 'THE-COMMAND' in warned.message and report.ok


def test_an_install_without_the_format_file(world):
    (world.install / 'calibration.xml').unlink()
    one(world.check('Export.bat'), 'install-xml-absent', pf.WARN)
    pf.clear_cache()
    finding = one(world.check('AlignZone.bat'), 'install-xml-absent',
                  pf.BLOCK)
    assert 'Registration.xml' in finding.message


# ---------------------------------------------------------------------------
# Tier: params xml
# ---------------------------------------------------------------------------

def test_a_missing_params_file_blocks(world):
    (world.metadata / 'Unwrap.xml').unlink()
    finding = one(world.check('Model.bat'), 'params-missing', pf.BLOCK)
    assert 'Model.bat reads it' in finding.message


def test_a_duplicate_key_is_caught(world):
    """A stale line left above a corrected one: one of the two values is
    applied and nothing says which."""
    world.put(world.metadata / 'Unwrap.xml', UNWRAP.replace(
        '</Configuration>',
        '  <entry key="unwrapGutter" value="9"/>\r\n</Configuration>'))
    finding = one(world.check('Model.bat'), 'params-unreadable', pf.BLOCK)
    assert 'more than once' in finding.message
    with pytest.raises(pf.PreflightError):
        world.gate('Model.bat')


def test_malformed_xml_is_caught(world):
    world.put(world.metadata / 'Unwrap.xml', '<Configuration><entry key=')
    finding = one(world.check('Model.bat'), 'params-unreadable', pf.BLOCK)
    assert 'not well-formed' in finding.message


@pytest.mark.parametrize('text,code,says', [
    ('<Configuration/>', 'params-empty', 'names no <entry>'),
    ('<Configuration>\r\n</Configuration>\r\n', 'params-empty',
     'names no <entry>'),
    ('<html><body>404</body></html>', 'params-unreadable', '<body>'),
    ('<Root>' + params(('sfmX', '1')) + '</Root>', 'params-unreadable',
     '<Configuration>'),
    ('<Configuration><Entry key="sfmX" value="1"/></Configuration>',
     'params-unreadable', '<Entry>'),
    ('<Configuration><entry key="a" value="1"><entry key="b" value="2"/>'
     '</entry></Configuration>', 'params-unreadable', 'nested'),
])
def test_a_params_file_that_sets_nothing_blocks(world, text, code, says):
    """Well-formed xml with no root-level <entry> read as {} and, for a
    file with no manifest row, was reported 'OK: existence, parse, BOM
    and duplicate keys checked'. RealityScan then applies nothing and
    runs on whatever the instance holds, exit code 0."""
    world.put(world.metadata / 'Align.xml', text)
    finding = one(world.check('AlignZone.bat'), code, pf.BLOCK)
    assert finding.subject == 'Align.xml' and says in finding.message
    with pytest.raises(pf.PreflightError):
        world.gate('AlignZone.bat')


@pytest.mark.parametrize('name,key,command', [
    ('FlightLog.xml', 'gpsLogFileFormat', '-importFlightLog'),
    ('Registration.xml', 'calexFileFormatId', '-exportRegistration')])
def test_a_format_slot_that_does_not_name_its_format_blocks(
        world, name, key, command):
    """A misspelled key is a file that sets one unknown key and no format:
    the import runs on whatever format the instance last used, and the
    install-xml tier - which checks the ids that ARE named - had nothing
    to check and said OK."""
    world.put(world.metadata / name, params((key + 't', OURS)))
    report = world.check('AlignZone.bat')
    finding = one(report, 'format-unnamed', pf.BLOCK)
    assert finding.subject == name and finding.tier == pf.TIER_PARAMS
    assert f'does not name {key}' in finding.message
    assert command in finding.message and 'AlignZone.bat' in finding.message


def test_an_override_that_fills_a_format_slot_must_name_it_too(world,
                                                               tmp_path):
    """GrowZone.bat's flight-log params arrive through an environment
    variable, and nothing but this gate looks at them."""
    variant = tmp_path / 'grow_flightlog.xml'
    world.put(variant, params(('ifUsePosAcc', 'true')))
    env = {'RS_GROW_FLIGHT_LOG_PARAMS': str(variant)}
    finding = one(world.check('Grow.bat', env=env), 'format-unnamed',
                  pf.BLOCK)
    assert 'RS_GROW_FLIGHT_LOG_PARAMS reads it' in finding.message

    world.put(variant, params(('ifUsePosAcc', 'true'),
                              ('gpsLogFileFormat', OURS)))
    assert world.check('Grow.bat', env=env).ok


def test_a_caller_passed_format_file_is_recognised_by_its_keys(world,
                                                               tmp_path):
    """The align's flight-log params is a generated copy in the output
    tree (and GuiWorkbench.bat, archived 2026-10-04, took its own as a
    plain argument): no row says what the file is, so its keys do."""
    generated = tmp_path / 'out' / 'flight_log_params.xml'
    generated.parent.mkdir()
    world.put(generated, params(('csvFLSep', '1'),
                                ('gpsLogFileFormatt', OURS)))
    finding = one(world.check('base', params=[str(generated)]),
                  'format-unnamed', pf.BLOCK)
    assert 'gpsLog* / csvFL*' in finding.message

    export = tmp_path / 'out' / 'registration.xml'
    world.put(export, params(('calexExportImages', 'false')))
    pf.clear_cache()
    finding = one(world.check('base', params=[str(export)]),
                  'format-unnamed', pf.BLOCK)
    assert 'does not name calexFileFormatId' in finding.message

    world.put(generated, params(('csvFLSep', '1'),
                                ('gpsLogFileFormat', OURS)))
    pf.clear_cache()
    report = world.check('base', params=[str(generated)])
    assert report.ok and not found(report, 'format-unnamed')


def test_a_metadata_template_keeps_its_role_when_the_caller_names_it(
        world, tmp_path):
    """The align hook and merge_zones pass Metadata/FlightLogParams*.xml
    EXPLICITLY, which takes the row's fallback out of scope. Filed as
    "passed by the caller" with no role, a template that had lost every
    gpsLog* / csvFL* key was recognised by its keys as nothing in
    particular and skipped the format-unnamed check."""
    world.put(world.metadata / 'FlightLog.xml',
              params(('ifUsePosAcc', 'true')))
    scope = pf.resolve_scope('AlignZone.bat', [world.md('FlightLog.xml')],
                             str(world.metadata), {})
    (passed,) = [f for f in scope.files if f.origin == 'passed by the caller']
    assert passed.slot == pf.SLOT_FLIGHTLOG
    finding = one(world.check('AlignZone.bat',
                              params=[world.md('FlightLog.xml')]),
                  'format-unnamed', pf.BLOCK)
    assert finding.subject == 'FlightLog.xml'

    # The NAME decides only inside Metadata. A same-named file elsewhere is
    # an operator's own: its keys decide, as for any path a caller passes.
    elsewhere = tmp_path / 'elsewhere' / 'FlightLog.xml'
    elsewhere.parent.mkdir()
    world.put(elsewhere, params(('ifUsePosAcc', 'true')))
    scope = pf.resolve_scope('base', [str(elsewhere)], str(world.metadata),
                             {})
    assert [f.slot for f in scope.files] == ['']
    pf.clear_cache()
    assert not found(world.check('base', params=[str(elsewhere)]),
                     'format-unnamed')


# ---- set-lists: the files a cmd loop replays --------------------------------

# (name, what the file holds, what the full reader issues, what the older
# sfm/lis reader issues). Every one is well-formed xml that
# flightlog_format.read_entries accepts.
_CMD_CASES = [
    ('plain',
     '<Configuration id="{54A4029C-DE57-43F6-8F81-75C62E159021}">\r\n'
     '  <!-- a comment without quotes -->\r\n'
     '  <entry key="sfmA" value="1"/>\r\n'
     '  <entry key="s237l" value="0.5"/>\r\n'
     '  <entry key="lisB" value="false"/>\r\n'
     '</Configuration>\r\n',
     [('sfmA', '1'), ('s237l', '0.5'), ('lisB', 'false')],
     [('sfmA', '1'), ('lisB', 'false')]),
    ('declaration',
     '<?xml version="1.0" encoding="UTF-8"?>\r\n'
     '<Configuration>\r\n'
     '  <entry key="sfmA" value="1"/>\r\n'
     '</Configuration>\r\n',
     [('sfmA', '1')], [('sfmA', '1')]),
    ('quoted-comment',
     '<Configuration>\r\n'
     '  <!-- was "sfmOld" before "Division" shipped -->\r\n'
     '  <entry key="sfmA" value="1"/>\r\n'
     '</Configuration>\r\n',
     [('sfmOld', 'Division'), ('sfmA', '1')],
     [('sfmOld', 'Division'), ('sfmA', '1')]),
    ('one-quoted-word',
     '<Configuration>\r\n'
     '  <!-- see "sfmOld" in the notes -->\r\n'
     '  <entry key="sfmA" value="1"/>\r\n'
     '</Configuration>\r\n',
     [('sfmA', '1')], [('sfmOld', ''), ('sfmA', '1')]),
    ('two-lines',
     '<Configuration>\r\n'
     '  <entry key="sfmA"\r\n'
     '         value="1"/>\r\n'
     '  <entry key="sfmB" value="2"/>\r\n'
     '</Configuration>\r\n',
     [('sfmB', '2')], [('sfmA', ''), ('sfmB', '2')]),
    ('value-first',
     '<Configuration>\r\n'
     '  <entry value="true" key="sfmA"/>\r\n'
     '</Configuration>\r\n',
     [('true', 'sfmA')], []),
    ('empty-value',
     '<Configuration>\r\n'
     '  <entry key="sfmA" value=""/>\r\n'
     '</Configuration>\r\n',
     [('sfmA', '/>')], [('sfmA', '/>')]),
    ('two-on-a-line',
     '<Configuration>\r\n'
     '  <entry key="sfmA" value="1"/><entry key="sfmB" value="2"/>\r\n'
     '</Configuration>\r\n',
     [('sfmA', '1')], [('sfmA', '1')]),
    ('value-child',
     '<Configuration>\r\n'
     '  <entry key="sfmA"><value>1</value></entry>\r\n'
     '</Configuration>\r\n',
     [], [('sfmA', '')]),
    ('lf-only',
     '<Configuration>\n  <entry key="sfmA" value="1"/>\n</Configuration>\n',
     [('sfmA', '1')], [('sfmA', '1')]),
]
_CMD_TEXT = {case[0]: case[1] for case in _CMD_CASES}
OLD_KEYS = ('sfm', 'lis')


@pytest.mark.parametrize('name,text,pairs,old_pairs', _CMD_CASES,
                         ids=[case[0] for case in _CMD_CASES])
def test_cmd_set_list_is_what_the_emulation_says(tmp_path, name, text,
                                                 pairs, old_pairs):
    path = tmp_path / 'list.xml'
    path.write_bytes(text.encode('utf-8'))
    assert pf.cmd_set_list(str(path)) == pairs
    assert pf.cmd_set_list(str(path), OLD_KEYS) == old_pairs
    assert pf._OLD_SET_LIST_KEYS == OLD_KEYS


# The filtered loop GrowZone.bat and CalibCellAlign.bat carried until the
# owner's decision of 2026-10-03 (conservative accuracies: every align
# script now carries AlignZone.bat's loop), frozen here as they shipped it
# (git HEAD before that change). No script carries it any more, but
# cmd_set_list(path, prefixes) still models it for a row that declares
# set_list_keys - so the model stays held to cmd through these copies.
# (CalibCellAlign.bat itself was archived 2026-10-04; its frozen loop is
# a case of the model, not a read of the script.)
_RETIRED_LOOPS = {
    'GrowZone.bat until 2026-10-03': [
        'for /f usebackq^ tokens^=2^,4^ delims^=^" %%A in '
        '("%AlignmentParams%") do (',
        '    echo %%A| %SystemRoot%\\System32\\findstr.exe /b /c:"sfm" '
        '/c:"lis" >nul',
        '    if not errorlevel 1 %RealityScan% -delegateTo %RS_INSTANCE% '
        '-set "%%A=%%B"',
        ')'],
    'CalibCellAlign.bat until 2026-10-03': [
        'for /f usebackq^ tokens^=2^,4^ delims^=^" %%A in '
        '("%AlignmentParams%") do (',
        '    echo %%A| %SystemRoot%\\System32\\findstr.exe /b /c:"sfm" '
        '/c:"lis" >nul',
        '    if not errorlevel 1 (',
        '        %RealityScan% -delegateTo %RS_INSTANCE% -set "%%A=%%B"',
        '        set /a applied_settings+=1',
        '    )',
        ')'],
}


def _settings_loop(script, variable):
    """The settings loop of a shipped workflow script over %<variable>%,
    cut out line for line (or a retired loop, frozen above), with the one
    RealityScan call replaced by a line that records what would have been
    set."""
    if script in _RETIRED_LOOPS:
        body = list(_RETIRED_LOOPS[script])
    else:
        with open(os.path.join(SCRIPTS, script), encoding='ascii',
                  newline='') as handle:
            lines = handle.read().split('\r\n')
        (start,) = [number for number, line in enumerate(lines)
                    if line.startswith(
                        'for /f usebackq^ tokens^=2^,4^ delims^=^"')
                    and f'("%{variable}%")' in line]
        end = lines.index(')', start)
        body = lines[start:end + 1]
    call = '%RealityScan% -delegateTo %RS_INSTANCE% -set "%%A=%%B"'
    assert sum(call in line for line in body) == 1, body
    return [line.replace(call, '>>"%APPLIED%" echo %%A=%%B')
            for line in body]


@pytest.mark.skipif(os.name != 'nt', reason='runs the loops under cmd')
@pytest.mark.parametrize('script,variable,prefixes', [
    ('GenerateModel.bat', 'ReconstructionParams', ()),
    ('AlignZone.bat', 'AlignmentParams', ()),
    ('GrowZone.bat until 2026-10-03', 'AlignmentParams', OLD_KEYS),
    ('CalibCellAlign.bat until 2026-10-03', 'AlignmentParams', OLD_KEYS)])
def test_the_emulation_agrees_with_cmd_itself(tmp_path, script, variable,
                                              prefixes):
    """cmd_set_list() is only worth anything if it reads a file the way
    the loops do. Each shipped loop is taken from its script as written
    (the retired filtered form from its frozen copy) and run under cmd
    over every case above; RealityScan is not involved - the -set line is
    replaced by an echo into a file. GrowZone.bat is AlignZone's loop byte
    for byte (test_align_all_keys.py holds that), so AlignZone's case is
    its own. The reconstruction loop is GenerateModel.bat's (the one live
    script that carries it; ComputeModel.bat's identical copy was archived
    2026-10-06)."""
    harness = tmp_path / 'loop.bat'
    with open(harness, 'w', encoding='ascii', newline='\r\n') as handle:
        handle.write('\n'.join(
            ['@echo off', f'set "{variable}=%~1"', 'set "APPLIED=%~2"',
             'set /a applied_reconstruction=0', 'set /a applied_settings=0']
            + _settings_loop(script, variable)
            + ['exit /b 0', ':reconstructionAppKey', 'exit /b 7',
               ':appGlobalKey', 'exit /b 7']) + '\n')
    for case in _CMD_CASES:
        name, text = case[0], case[1]
        source = tmp_path / f'{name}.xml'
        source.write_bytes(text.encode('utf-8'))
        applied = tmp_path / f'{name}.applied'
        done = subprocess.run(
            [str(harness), str(source), str(applied)], cwd=str(tmp_path),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=120,
            creationflags=subprocess.CREATE_NO_WINDOW)
        assert done.returncode == 0, name
        said = (applied.read_text(encoding='ascii').splitlines()
                if applied.is_file() else [])
        assert said == [f'{key}={value}' for key, value
                        in pf.cmd_set_list(str(source), prefixes)], name


def test_every_set_list_loop_is_one_the_emulation_models():
    """Three loops in three scripts replay a params file as -set commands
    (NightGrow.bat's was the eighth until it was archived, 2026-10-03;
    AlignImagesFromFolder.bat's two and CalibCellAlign.bat's went to
    archive/legacy_scripts/ on 2026-10-04; ComputeModel.bat's, 2026-10-06),
    and since the owner's decision of 2026-10-03 (conservative accuracies)
    all of them are ONE form - AlignZone.bat's, which applies every key -
    and cmd_set_list() models it. Each loop must be that form word for
    word, and no WORKFLOWS row may declare the filtered sfm/lis reader any
    more: a filter brought back, or a third form, is a reader the gate
    does not describe, and it would quietly drop the accuracy keys again
    (s235l-s237l, s251l-s254l; FINDINGS 2026-10-02 [PREFLIGHT])."""
    header = 'for /f usebackq^ tokens^=2^,4^ delims^=^" %%A in ("'
    full = []
    for script in sorted(os.listdir(SCRIPTS)):
        if not script.endswith('.bat'):
            continue
        with open(os.path.join(SCRIPTS, script), encoding='ascii',
                  newline='') as handle:
            lines = handle.read().split('\r\n')
        code = [line for line in lines if not line.lstrip().startswith('::')]
        assert not any('/c:"sfm" /c:"lis"' in line for line in code), (
            f'{script} filters a params file to sfm*/lis* keys again')
        for number, line in enumerate(lines):
            if 'tokens^=2^,4' not in line or line.lstrip().startswith('::'):
                continue
            assert line.startswith(header), (script, line)
            target = line[len(header):].split('"')[0]
            assert target in ('%AlignmentParams%', '%ReconstructionParams%'), (
                f'{script} replays {target}: name it in pf.CMD_SET_LISTS '
                f'(or check it in its own tier) so cmd_set_list() is run '
                f'over it')
            if target == '%AlignmentParams%':
                assert 'AlignmentParams.xml' in pf.WORKFLOWS[script].params
            body = [text.strip() for text in lines[number + 1:number + 3]]
            assert body == [
                'if not "%%B" == "" (',
                'echo %%A| %SystemRoot%\\System32\\findstr.exe /b /r '
                '"[a-zA-Z]" >nul'], (script, body)
            full.append((script, target))
    assert sorted(full) == [
        ('AlignZone.bat', '%AlignmentParams%'),
        ('GenerateModel.bat', '%ReconstructionParams%'),
        ('GrowZone.bat', '%AlignmentParams%')]
    assert not [name for name, row in pf.WORKFLOWS.items()
                if row.set_list_keys]
    assert 'AlignmentParams.xml' in pf.CMD_SET_LISTS
    for script, row in pf.WORKFLOWS.items():
        for variable, default in row.overrides:
            if default in pf.CMD_SET_LISTS:
                assert variable in pf.CMD_SET_LISTS, (script, variable)


@pytest.mark.parametrize('case,says', [
    ('quoted-comment', 'applied although no entry says so: sfmOld=Division'),
    ('two-lines', 'NOT applied as written: sfmA'),
    ('value-first', 'NOT applied as written: sfmA'),
    ('empty-value', 'applied although no entry says so: sfmA=/>'),
    ('two-on-a-line', 'NOT applied as written: sfmB'),
    ('value-child', 'NOT applied as written: sfmA'),
])
def test_a_set_list_cmd_reads_differently_blocks(world, case, says):
    """Python validated N entries, cmd applied another list, exit code 0.
    -align takes no params file: what the loop applies IS the settings."""
    text = _CMD_TEXT[case]
    world.put(world.metadata / 'Align.xml', text)
    finding = one(world.check('AlignZone.bat'), 'params-cmd-unreadable',
                  pf.BLOCK)
    assert finding.subject == 'Align.xml' and says in finding.message
    assert 'ONE line' in finding.message
    with pytest.raises(pf.PreflightError, match='cmd loop'):
        world.gate('AlignZone.bat')
    # Not repaired: the file is as it was, and there is no .bak.
    assert (world.metadata / 'Align.xml').read_bytes() \
        == text.encode('utf-8')
    assert not (world.metadata / 'Align.xml.bak').exists()


@pytest.mark.parametrize('case', ['plain', 'declaration', 'lf-only'])
def test_a_set_list_cmd_reads_as_written_passes(world, case):
    world.put(world.metadata / 'Align.xml', _CMD_TEXT[case])
    report = world.check('AlignZone.bat')
    assert report.ok and not found(report, 'params-cmd-unreadable')
    assert not found(report, 'params-partly-applied')


def test_a_script_that_applies_part_of_a_set_list_is_said_out_loud(
        world, monkeypatch):
    """GrowZone.bat, CalibCellAlign.bat and AlignImagesFromFolder.bat (the
    last two archived 2026-10-04) applied the sfm* / lis* keys only until
    2026-10-03: 28 of the 35 settings AlignmentParams.xml names, and the
    gate used to call that file OK for them. None does now (the next test
    holds the real rows), but a row that declares the filter is still a
    WARN - said, with the keys - and each reader is judged as the reader
    it is."""
    monkeypatch.setitem(pf.WORKFLOWS, 'Grow.bat', pf.Workflow(
        params=('Align.xml',), set_list_keys=OLD_KEYS))
    world.put(world.metadata / 'Align.xml', _CMD_TEXT['plain'])
    report = world.check('Grow.bat')
    finding = one(report, 'params-partly-applied', pf.WARN)
    assert finding.subject == 'Align.xml' and 'Grow.bat' in finding.message
    assert '1 of the 3 setting(s)' in finding.message
    assert '(s237l)' in finding.message and 'sfm or lis' in finding.message
    assert report.ok and not found(report, 'params-cmd-unreadable')
    assert world.gate('Grow.bat').ok

    # The same file through the full reader: nothing to say.
    pf.clear_cache()
    assert not found(world.check('AlignZone.bat'), 'params-partly-applied')

    # Both scripts in scope: one file, two readers, one warning that
    # names only the script that drops keys.
    pf.clear_cache()
    both = world.check(['AlignZone.bat', 'Grow.bat'])
    (align,) = [f for f in both.params if f.endswith('Align.xml')]
    scope = pf.resolve_scope(['AlignZone.bat', 'Grow.bat'], None,
                             str(world.metadata), {})
    (shared,) = [f for f in scope.files if f.path == align]
    assert shared.set_list == (((), 'AlignZone.bat'), (OLD_KEYS, 'Grow.bat'))
    finding = one(both, 'params-partly-applied', pf.WARN)
    assert 'Grow.bat' in finding.message
    assert 'AlignZone.bat:' not in finding.message

    # What only the OLDER loop gets wrong blocks that script alone: a
    # single quoted sfm* word in a comment is `-set "sfmOld="` there and
    # nothing at all in the full reader.
    world.put(world.metadata / 'Align.xml', _CMD_TEXT['one-quoted-word'])
    pf.clear_cache()
    assert world.check('AlignZone.bat').ok
    pf.clear_cache()
    finding = one(world.check('Grow.bat'), 'params-cmd-unreadable', pf.BLOCK)
    assert 'applied although no entry says so: sfmOld=' in finding.message
    assert 'Grow.bat' in finding.message

    # An app* key never reaches the older loop's -set (it does not start
    # with sfm or lis): dropped, and said so; refused by the full reader.
    world.put(world.metadata / 'Align.xml',
              params(('sfmX', '1'), ('appIncSubdirs', 'true')))
    pf.clear_cache()
    report = world.check('Grow.bat')
    assert not found(report, 'params-app-key')
    assert '(appIncSubdirs)' in one(report, 'params-partly-applied',
                                    pf.WARN).message


# The shipped table and set-list names, taken at import: the `world`
# fixture swaps both for its synthetic TABLE / SET_LISTS.
SHIPPED_WORKFLOWS = pf.WORKFLOWS
SHIPPED_SET_LISTS = pf.CMD_SET_LISTS
SHIPPED_ALIGN_PARAMS = os.path.join(SCRIPTS, os.pardir, 'Metadata',
                                    'AlignmentParams.xml')
PORTED_ALIGN = ('GrowZone.bat',)
ACCURACY_KEYS = ('s235l', 's236l', 's237l', 's251l', 's252l', 's253l',
                 's254l')


def test_no_shipped_align_script_applies_part_of_its_params_file(
        world, monkeypatch):
    """Owner decision 2026-10-03 (conservative accuracies): the shipped
    scripts that filtered AlignmentParams.xml to sfm*/lis* keys carry
    AlignZone.bat's loop, so the gate stops saying params-partly-applied
    for them. Their REAL rows, over a byte copy of the shipped file in a
    scratch Metadata (no registry, install or repo Metadata is read): each
    is held to the full reader, with nothing dropped, nothing the cmd loop
    reads differently and no app* key. (NightGrow.bat, the fourth, was
    archived 2026-10-03; CalibCellAlign.bat and AlignImagesFromFolder.bat
    on 2026-10-04, so GrowZone.bat is the one row left to hold.)
    testing/test_align_all_keys.py runs the loops themselves under cmd."""
    monkeypatch.setattr(pf, 'WORKFLOWS', SHIPPED_WORKFLOWS)
    monkeypatch.setattr(pf, 'CMD_SET_LISTS', SHIPPED_SET_LISTS)
    shutil.copyfile(SHIPPED_ALIGN_PARAMS,
                    world.metadata / 'AlignmentParams.xml')
    copy = world.md('AlignmentParams.xml')
    assert set(ACCURACY_KEYS) <= set(ff.read_entries(copy))
    for script in PORTED_ALIGN:
        pf.clear_cache()
        report = world.check(script)
        for code in ('params-partly-applied', 'params-cmd-unreadable',
                     'params-app-key'):
            assert not [f for f in found(report, code)
                        if f.subject == 'AlignmentParams.xml'], (script, code)
        scope = pf.resolve_scope(script, None, str(world.metadata), {})
        (align,) = [f for f in scope.files
                    if os.path.basename(f.path) == 'AlignmentParams.xml']
        assert align.set_list == (((), script),), script

    # The same file through a row that still filtered would say so - the
    # check above is not passing because it cannot see the keys.
    monkeypatch.setitem(SHIPPED_WORKFLOWS, 'Filtered.bat', pf.Workflow(
        params=('AlignmentParams.xml',), set_list_keys=OLD_KEYS))
    pf.clear_cache()
    message = one(world.check('Filtered.bat'), 'params-partly-applied',
                  pf.WARN).message
    entries = ff.read_entries(copy)
    dropped = [key for key in entries if not key.startswith(OLD_KEYS)]
    assert sorted(dropped) == sorted(ACCURACY_KEYS)
    assert f'({", ".join(dropped)})' in message
    assert f'{len(dropped)} of the {len(entries)} setting(s)' in message


def test_only_a_set_list_is_held_to_the_cmd_reader(world):
    """Unwrap.xml carries a comment with quoted words (the fixture's own)
    and RealityScan reads it itself: no cmd loop, no finding. The override
    of a set-list IS one, wherever it lives."""
    assert pf.cmd_set_list(world.md('Unwrap.xml'))[0] \
        == ('unwrapGutter', '9'), 'the fixture no longer has the trap in it'
    assert not found(world.check('Model.bat'), 'params-cmd-unreadable')

    variant = world.root / 'cell' / 'MyAlign.xml'
    variant.parent.mkdir()
    world.put(variant, '<Configuration>\r\n'
                       '  <entry key="sfmA"\r\n value="1"/>\r\n'
                       '</Configuration>\r\n')
    pf.clear_cache()
    finding = one(world.check('AlignZone.bat',
                              env={'RS_ALIGN_PARAMS': str(variant)}),
                  'params-cmd-unreadable', pf.BLOCK)
    assert 'RS_ALIGN_PARAMS' in finding.message
    # ... and so is the Metadata file itself when a caller names it.
    world.put(world.metadata / 'Align.xml',
              '<Configuration>\r\n  <entry value="x" key="sfmA"/>\r\n'
              '</Configuration>\r\n')
    scope = pf.resolve_scope('base', [world.md('Align.xml')],
                             str(world.metadata), {})
    assert [f.set_list for f in scope.files] \
        == [(((), 'passed by the caller'),)]


def test_a_set_list_the_caller_passes_is_held_to_that_scripts_reader(
        world, monkeypatch, tmp_path):
    """A script that takes its alignment settings as an ARGUMENT and
    replays them with the sfm/lis loop (NightGrow.bat did until it was
    archived, 2026-10-03; none ships now, and the check stays so that one
    which comes back is judged, not passed unread). No row names the file;
    its sfm* keys say what it is, and the script it is passed to says how
    it is read."""
    monkeypatch.setitem(pf.WORKFLOWS, 'Passed.bat', pf.Workflow(
        set_list_keys=OLD_KEYS))
    passed = tmp_path / 'passed' / 'align_keys.xml'
    passed.parent.mkdir()
    world.put(passed, _CMD_TEXT['one-quoted-word'])
    finding = one(world.check('Passed.bat', params=[str(passed)]),
                  'params-cmd-unreadable', pf.BLOCK)
    assert 'passed by the caller, for Passed.bat' in finding.message
    assert 'sfmOld=' in finding.message

    world.put(passed, _CMD_TEXT['plain'])
    pf.clear_cache()
    report = world.check('Passed.bat', params=[str(passed)])
    assert report.ok and '(s237l)' in one(
        report, 'params-partly-applied', pf.WARN).message

    # The same file handed to a script with the full reader, or to no
    # script at all, is read in full: nothing dropped, nothing to say.
    for workflow in ('Model.bat', 'base'):
        pf.clear_cache()
        report = world.check(workflow, params=[str(passed)])
        assert not found(report, 'params-partly-applied'), workflow
        assert not found(report, 'params-cmd-unreadable'), workflow
    world.put(passed, _CMD_TEXT['two-lines'])
    pf.clear_cache()
    one(world.check('base', params=[str(passed)]), 'params-cmd-unreadable',
        pf.BLOCK)

    # A caller-passed file that sets no sfm* key is not a set-list: a
    # texturing preset with a quoted comment is RealityScan's to read.
    preset = tmp_path / 'passed' / 'tex.xml'
    world.put(preset, UNWRAP)
    pf.clear_cache()
    assert not found(world.check('Passed.bat', params=[str(preset)]),
                     'params-cmd-unreadable')

    # Metadata's own set-list, passed by name to a script whose row does
    # not list it, takes that script's reader too.
    scope = pf.resolve_scope('Passed.bat', [world.md('Align.xml')],
                             str(world.metadata), {})
    assert [f.set_list for f in scope.files] == [((OLD_KEYS, 'Passed.bat'),)]
    assert scope.readers == ((OLD_KEYS, 'Passed.bat'),)
    assert pf.resolve_scope('base', None, str(world.metadata), {}).readers \
        == (((), 'passed by the caller'),)


def test_an_app_key_in_a_set_list_blocks_before_the_boot(world):
    """The loop refuses an app* key - after the instance has booted and
    the images are in. The gate says it before anything starts."""
    world.put(world.metadata / 'Align.xml',
              params(('sfmX', '1'), ('appIncSubdirs', 'true')))
    finding = one(world.check('AlignZone.bat'), 'params-app-key', pf.BLOCK)
    assert 'appIncSubdirs' in finding.message
    assert 'AppSettingsPins.xml' in finding.message


def test_non_ascii_in_a_set_list_blocks(world):
    world.put(world.metadata / 'Align.xml',
              params(('sfmX', 'caf' + chr(233))))
    finding = one(world.check('AlignZone.bat'), 'params-cmd-unreadable',
                  pf.BLOCK)
    assert 'outside ASCII' in finding.message and 'sfmX' in finding.message


def test_a_bom_in_metadata_is_stripped_and_elsewhere_blocks(world, tmp_path):
    world.put(world.metadata / 'Unwrap.xml', UNWRAP, bom=True)
    one(world.check('Model.bat'), 'params-bom', pf.FIXABLE)

    report = world.gate('Model.bat')

    assert (world.metadata / 'Unwrap.xml').read_bytes() == UNWRAP.encode()
    assert 'byte order mark removed' in one(report, 'params-bom',
                                            pf.FIXED).message
    assert (world.metadata / 'Unwrap.xml.bak').read_bytes().startswith(
        b'\xef\xbb\xbf')

    outside = tmp_path / 'variant.xml'
    world.put(outside, params(('sfmX', '1')), bom=True)
    pf.clear_cache()
    report = world.check('base', params=[str(outside)])
    finding = one(report, 'params-bom', pf.BLOCK)
    assert 'outside Metadata' in finding.message


def drifted(world, value='10'):
    world.put(world.metadata / 'Unwrap.xml', UNWRAP.replace(
        '<entry key="unwrapGutter" value="2"/>',
        f'<entry key="unwrapGutter" value="{value}"/>'))
    return (world.metadata / 'Unwrap.xml').read_bytes()


def test_a_drifted_required_value_is_rewritten_in_place(world, caplog):
    """Text-level: the comment (which quotes an <entry> of its own), the
    ordering and the CRLF line endings all survive; only the one value
    changes."""
    original = drifted(world)
    finding = one(world.check('Model.bat'), 'params-drift', pf.FIXABLE)
    assert 'unwrapGutter is 10, must be 2' in finding.message

    with caplog.at_level(logging.INFO):
        report = world.gate('Model.bat',
                            logger=logging.getLogger('preflight-test'))

    assert (world.metadata / 'Unwrap.xml').read_bytes() == UNWRAP.encode()
    assert (world.metadata / 'Unwrap.xml.bak').read_bytes() == original
    fixed = one(report, 'params-drift', pf.FIXED)
    assert 'unwrapGutter: 10 -> 2' in fixed.message
    assert 'Unwrap.xml.bak' in fixed.message
    logged = [r.getMessage() for r in caplog.records]
    assert any(m.startswith('[FIXED] params-xml Unwrap.xml') for m in logged)
    assert report.ok and not list(world.metadata.glob('*.tmp'))


def test_the_backup_is_made_once(world):
    """The .bak is the file as it was before the gate first touched it. A
    second repair must not replace it with an already-repaired copy."""
    first = drifted(world, '10')
    world.gate('Model.bat')
    drifted(world, '7')
    pf.clear_cache()
    world.gate('Model.bat')
    assert (world.metadata / 'Unwrap.xml').read_bytes() == UNWRAP.encode()
    assert (world.metadata / 'Unwrap.xml.bak').read_bytes() == first


def test_a_required_key_the_file_does_not_name_is_added(world):
    world.put(world.metadata / 'Unwrap.xml', UNWRAP.replace(
        '  <entry key="unwrapStyle" value="Adaptive"/>\r\n', ''))
    finding = one(world.check('Model.bat'), 'params-drift', pf.FIXABLE)
    assert 'unwrapStyle is not named, must be Adaptive' in finding.message

    world.gate('Model.bat')

    text = (world.metadata / 'Unwrap.xml').read_bytes().decode()
    assert text.endswith('  <entry key="unwrapStyle" value="Adaptive"/>\r\n'
                         '</Configuration>\r\n')
    assert ff.read_entries(world.md('Unwrap.xml'))['unwrapStyle'] \
        == 'Adaptive'


def test_drift_under_refuse_blocks_and_names_the_command(world):
    original = drifted(world)
    env = {'RS_PREFLIGHT_REPAIR': 'refuse'}
    finding = one(world.check('Model.bat', env=env), 'params-drift',
                  pf.BLOCK)
    assert '-m modules.rs_preflight --fix' in finding.message
    assert f'--metadata-dir "{world.metadata}"' in finding.message
    with pytest.raises(pf.PreflightError) as refused:
        world.gate('Model.bat', env=env)
    assert refused.value.exit_code == pf.EXIT_BLOCKED
    assert (world.metadata / 'Unwrap.xml').read_bytes() == original
    assert not (world.metadata / 'Unwrap.xml.bak').exists()


def test_a_rewrite_that_does_not_parse_back_is_not_written(world,
                                                           monkeypatch):
    """The edit is made in the TEXT. Before it replaces the file it is
    parsed back and must set exactly the old entries plus the required
    one; an edit that landed on another entry is refused, not installed."""
    original = drifted(world)

    def wrong_entry(text, key, value, path):
        return text.replace('value="8192"', 'value="1"')
    monkeypatch.setattr(pf, '_set_entry_value', wrong_entry)

    with pytest.raises(pf.PreflightError, match='does not parse back'):
        pf.repair_params(world.md('Unwrap.xml'), [('unwrapGutter', '2')])
    assert (world.metadata / 'Unwrap.xml').read_bytes() == original
    assert sorted(p.name for p in world.metadata.glob('Unwrap.xml*')) \
        == ['Unwrap.xml'], 'no temp file, no backup of a refused rewrite'

    with pytest.raises(pf.PreflightError) as stopped:
        world.gate('Model.bat')
    finding = one(stopped.value.report, 'params-drift', pf.BLOCK)
    assert 'Automatic repair FAILED' in finding.message
    assert 'make these changes by hand' in finding.message


def test_an_entry_the_text_edit_cannot_locate_is_left_alone(world):
    """A required key whose value is a <value> CHILD is read correctly
    and cannot be rewritten by an attribute edit. That is a refusal with
    the manual step, never a crash or an edit of the wrong span."""
    text = UNWRAP.replace(
        '<entry key="unwrapGutter" value="2"/>',
        '<entry key="unwrapGutter"><value>10</value></entry>')
    world.put(world.metadata / 'Unwrap.xml', text)
    one(world.check('Model.bat'), 'params-drift', pf.FIXABLE)

    with pytest.raises(pf.PreflightError) as stopped:
        world.gate('Model.bat')

    finding = one(stopped.value.report, 'params-drift', pf.BLOCK)
    assert 'could not locate one <entry key="unwrapGutter"' in finding.message
    assert 'set unwrapGutter=2 in that file by hand' in finding.message
    assert (world.metadata / 'Unwrap.xml').read_bytes() == text.encode()


def test_a_repair_that_changes_nothing_is_not_reported_as_fixed(
        world, monkeypatch):
    """The repair returned without error and the value is still wrong:
    the second look decides, not the repair's own word."""
    original = drifted(world)
    monkeypatch.setattr(pf, 'repair_params', lambda *args, **kwargs: [])

    with pytest.raises(pf.PreflightError) as stopped:
        world.gate('Model.bat')

    finding = one(stopped.value.report, 'params-drift', pf.BLOCK)
    assert 'the problem is still there' in finding.message
    assert not found(stopped.value.report, 'params-drift', pf.FIXED)
    assert (world.metadata / 'Unwrap.xml').read_bytes() == original


def test_a_respelled_value_is_not_drift(world):
    world.put(world.metadata / 'Unwrap.xml', UNWRAP.replace(
        '<entry key="unwrapGutter" value="2"/>',
        '<entry key="unwrapGutter" value="0x2"/>'))
    assert not found(world.check('Model.bat'), 'params-drift')


def test_a_strict_preset_that_omits_a_universe_key_blocks(world):
    """THE check: a params file governs only the keys it names, and the
    rest keep whatever the instance holds."""
    world.put(world.metadata / 'Unwrap.xml', UNWRAP.replace(
        '  <entry key="unwrapMaxTexResolution" value="8192"/>\r\n', ''))
    finding = one(world.check('Model.bat'), 'params-incomplete', pf.BLOCK)
    assert 'unwrapMaxTexResolution' in finding.message
    assert 'unwrap_Adaptive.xml' in finding.message
    with pytest.raises(pf.PreflightError):
        world.gate('Model.bat')
    assert not (world.metadata / 'Unwrap.xml.bak').exists()


def test_a_legacy_preset_gets_completeness_as_a_warning(world):
    report = world.check('Legacy.bat')
    finding = one(report, 'params-incomplete', pf.WARN)
    assert finding.subject == 'Old.xml'
    assert 'unwrapGutter, unwrapMaxTexResolution' in finding.message
    assert 'unwrapMaxTexelSize' in finding.message
    assert report.ok


def test_a_missing_universe_is_one_warning_naming_the_owner_export(world):
    """Fixed.xml's style has no GUI export yet. One WARN that says which
    export is owed - not a crash, and NOT a completeness check against the
    other style's keys (it names one key; the Adaptive universe has
    three)."""
    report = world.check('Legacy.bat')
    finding = one(report, 'universe-missing', pf.WARN)
    assert finding.subject == 'unwrap_Fixed.xml'
    assert 'Fixed.xml' in finding.message
    assert 'Unwrap settings panel with unwrapStyle=Fixed' in finding.message
    assert str(world.reference / 'unwrap_Fixed.xml') in finding.message
    assert [f.subject for f in found(report, 'params-incomplete')] \
        == ['Old.xml']
    assert report.ok


@pytest.mark.parametrize('text', [
    '<Configuration>',
    '<Configuration/>',
    '<Root>' + params(('unwrapStyle', 'Adaptive'), ('unwrapGutter', '2'),
                      ('unwrapMaxTexResolution', '4096')) + '</Root>',
])
def test_a_broken_universe_blocks_the_presets_that_need_it(world, text):
    """A universe that yields no key makes every preset complete: nothing
    is missing from nothing. An empty file, or a GUI export saved inside
    a wrapper element, turned the completeness BLOCK into a warning about
    'extra' keys."""
    world.put(world.metadata / 'Unwrap.xml', UNWRAP.replace(
        '  <entry key="unwrapMaxTexResolution" value="8192"/>\r\n', ''))
    world.put(world.reference / 'unwrap_Adaptive.xml', text)
    report = world.check('Model.bat')
    finding = one(report, 'universe-unreadable', pf.BLOCK)
    assert 'unwrap_Adaptive.xml' in finding.message
    assert not found(report, 'params-extra-keys')


def test_a_file_outside_the_manifest_gets_the_basic_checks(world):
    report = world.check('AlignZone.bat')
    names = {f.subject: f for f in found(report, 'params', pf.OK)}
    assert 'no rules in the manifest' in names['Align.xml'].message


def test_a_same_named_file_outside_metadata_is_not_governed(world, tmp_path):
    """An operator's variant elsewhere is theirs: the manifest's required
    values belong to the Metadata preset, and rewriting a copy somewhere
    else would destroy what made it a variant."""
    variant = tmp_path / 'elsewhere'
    variant.mkdir()
    world.put(variant / 'Unwrap.xml', UNWRAP.replace('value="2"',
                                                     'value="64"'))
    report = world.gate('base', params=[str(variant / 'Unwrap.xml')])
    assert not found(report, 'params-drift')
    assert b'value="64"' in (variant / 'Unwrap.xml').read_bytes()


def test_a_manifest_that_cannot_be_trusted_blocks(world):
    world.put(world.reference / 'manifest.xml',
              MANIFEST.replace('rules="strict"', 'rules="strickt"'))
    finding = one(world.check('Model.bat'), 'manifest-invalid', pf.BLOCK)
    assert 'strickt' in finding.message
    (world.reference / 'manifest.xml').unlink()
    pf.clear_cache()
    finding = one(world.check('Model.bat'), 'manifest-invalid', pf.BLOCK)
    assert 'does not exist' in finding.message


@pytest.mark.parametrize('bad', [
    MANIFEST.replace('<preset file="Old.xml"', '<preset file="Unwrap.xml"'),
    MANIFEST.replace('frame="2"', 'frame="3"'),
    MANIFEST.replace('rules="legacy"/>', 'rules="legacy" frame="2"/>', 1),
    MANIFEST.replace('value="Adaptive"/>', '/>'),
    MANIFEST.replace('<require key="unwrapGutter"',
                     '<require key="unwrapStyle"'),
    MANIFEST.replace('file="Old.xml" ', ''),
    MANIFEST.replace('panel="unwrap" style="Fixed"', 'style="Fixed"'),
    MANIFEST.replace('style="OBJ" ', ''),
    # The shape: each of these loaded as "no rule for that preset".
    '<PreflightManifest/>',
    MANIFEST.replace('PreflightManifest', 'Manifest'),
    MANIFEST.replace('<preset file="Old.xml"', '<Preset file="Old.xml"'),
    MANIFEST.replace('<preset file="Old.xml" panel="unwrap" '
                     'style="Adaptive" rules="legacy"/>',
                     '<group><preset file="Old.xml" panel="unwrap" '
                     'style="Adaptive" rules="legacy"/></group>'),
    MANIFEST.replace('frame="2"', 'frmae="2"'),
    MANIFEST.replace('frame="2"', 'frame="2" farme="0"'),
    MANIFEST.replace('rules="strict"', 'rules="strict" pannel="unwrap"'),
    MANIFEST.replace(' frame="2"', ''),
    MANIFEST.replace('<require key="unwrapGutter" value="2"/>',
                     '<requires key="unwrapGutter" value="2"/>'),
    MANIFEST.replace('<require key="unwrapGutter" value="2"/>',
                     '<require key="unwrapGutter" value="2" vlaue="3"/>'),
])
def test_manifest_rows_fail_closed(world, bad):
    assert bad != MANIFEST
    world.put(world.reference / 'manifest.xml', bad)
    with pytest.raises(pf.PreflightError):
        pf.load_manifest(str(world.metadata))


@pytest.mark.parametrize('bad', [
    '<PreflightManifest/>',
    MANIFEST.replace('<preset ', '<Preset ').replace('</preset>',
                                                     '</Preset>'),
    MANIFEST.replace('<preset ', '<group><preset ', 1).replace(
        '</PreflightManifest>', '</group></PreflightManifest>'),
])
def test_a_manifest_that_lost_its_rows_does_not_pass_every_preset(world,
                                                                  bad):
    """With no row loaded there is no rule to apply, and every preset
    came back 'OK: no rules in the manifest' - a drifted value and a
    wrong coordinate type included. One bad edit, or a truncated copy
    under --metadata-dir, switched the whole params tier off."""
    drifted(world, '9')
    world.put(world.metadata / 'Export.xml',
              params(('MvsExportcoordinatesystemtype', '0'),
                     ('MvsMeshExportNormals', 'false')))
    world.put(world.reference / 'manifest.xml', bad)
    report = world.check('all')
    one(report, 'manifest-invalid', pf.BLOCK)
    with pytest.raises(pf.PreflightError):
        world.gate('all')


def test_the_shipped_manifest_shape_is_what_the_reader_accepts(world):
    rows = pf.load_manifest(str(world.metadata))
    assert sorted(rows) == ['export.xml', 'fixed.xml', 'old.xml',
                            'unwrap.xml']
    assert rows['export.xml'].frame == '2'
    assert rows['unwrap.xml'].require == (('unwrapStyle', 'Adaptive'),
                                          ('unwrapGutter', '2'))


# --- export profiles: BLOCK since the frame probe; WARN is staging --------

def test_export_profile_findings_block_since_the_frame_probe():
    """Plan step 6: the export-frame probe (FINDINGS 2026-10-02) settled
    what each coordinate type writes, the profiles were rewritten to it,
    and from then on a wrong profile stops the run."""
    assert pf.EXPORT_PROFILE_SEVERITY == pf.BLOCK


def test_export_profile_findings_are_reported_only_while_staged(
        world, monkeypatch):
    """WARN is the staging setting: a profile that has to stay wrong until
    a probe says what is right is reported, never repaired, never
    blocking."""
    monkeypatch.setattr(pf, 'EXPORT_PROFILE_SEVERITY', pf.WARN)
    world.put(world.metadata / 'Export.xml',
              params(('MvsExportcoordinatesystemtype', '3')))
    before = (world.metadata / 'Export.xml').read_bytes()

    report = world.gate('Export.bat')

    frame = one(report, 'export-frame', pf.WARN)
    assert 'must carry 2' in frame.message
    assert 'staged at WARN' in frame.message
    incomplete = one(report, 'params-incomplete', pf.WARN)
    assert 'MvsMeshExportNormals' in incomplete.message
    assert report.ok
    assert (world.metadata / 'Export.xml').read_bytes() == before


def test_a_severity_that_is_neither_warn_nor_block_is_refused(
        world, monkeypatch):
    monkeypatch.setattr(pf, 'EXPORT_PROFILE_SEVERITY', pf.FIXABLE)
    with pytest.raises(pf.PreflightUsageError, match='WARN .staging. or'):
        world.check('Export.bat')


def test_an_export_profile_that_omits_the_type_is_caught(world,
                                                         monkeypatch):
    """The NA167 failure with the key left out instead of set wrong: the
    export takes whatever type the instance last used. It must not hide
    behind a universe that is not there yet."""
    world.put(world.metadata / 'Export.xml',
              params(('MvsMeshExportNormals', 'false')))
    (world.reference / 'export_OBJ.xml').unlink()
    finding = one(world.check('Export.bat'), 'export-frame', pf.FIXABLE)
    assert 'is not named' in finding.message
    world.gate('Export.bat')
    assert ff.read_entries(world.md('Export.xml')) == {
        'MvsMeshExportNormals': 'false',
        'MvsExportcoordinatesystemtype': '2'}

    world.put(world.metadata / 'Export.xml',
              params(('MvsMeshExportNormals', 'false')))
    monkeypatch.setattr(pf, 'EXPORT_PROFILE_SEVERITY', pf.WARN)
    pf.clear_cache()
    one(world.check('Export.bat'), 'export-frame', pf.WARN)


def test_export_profile_findings_block_once_the_switch_is_flipped(world):
    world.put(world.metadata / 'Export.xml',
              params(('MvsExportcoordinatesystemtype', '0'),
                     ('MvsMeshExportNormals', 'false')))
    one(world.check('Export.bat'), 'export-frame', pf.FIXABLE)

    report = world.gate('Export.bat')

    assert ff.read_entries(world.md('Export.xml'))[
        'MvsExportcoordinatesystemtype'] == '2'
    one(report, 'export-frame', pf.FIXED)

    world.put(world.metadata / 'Export.xml',
              params(('MvsExportcoordinatesystemtype', '2')))
    pf.clear_cache()
    one(world.check('Export.bat'), 'params-incomplete', pf.BLOCK)


def test_type_3_is_refused_in_any_preset(world, monkeypatch):
    """Type 3 is Earth-centred coordinates under a stale CRS label; no
    preset may carry it, manifest row or not."""
    world.put(world.metadata / 'Align.xml',
              params(('MvsExportcoordinatesystemtype', '3')))
    finding = one(world.check('AlignZone.bat'), 'export-frame', pf.BLOCK)
    assert 'No preset may carry 3' in finding.message
    monkeypatch.setattr(pf, 'EXPORT_PROFILE_SEVERITY', pf.WARN)
    pf.clear_cache()
    one(world.check('AlignZone.bat'), 'export-frame', pf.WARN)


@pytest.mark.parametrize('spelling', ['3', ' 3 ', '3.0', '0x3', '03', '+3'])
def test_type_3_is_refused_however_it_is_spelled(world, monkeypatch,
                                                 spelling):
    """RealityScan's own exports spell integer keys in hex as well as
    decimal, so a re-exported preset can carry 0x3. The check compared
    the string with '3' and let every other spelling through - and the
    legacy and unruled export presets depend on this check alone."""
    monkeypatch.setattr(pf, 'EXPORT_PROFILE_SEVERITY', pf.BLOCK)
    world.put(world.metadata / 'Align.xml',
              params(('MvsExportcoordinatesystemtype', spelling)))
    finding = one(world.check('AlignZone.bat'), 'export-frame', pf.BLOCK)
    assert 'No preset may carry 3' in finding.message


@pytest.mark.parametrize('value', ['7', '-1', 'abc', '', 'true', '2.5'])
def test_a_coordinate_type_that_is_none_of_the_four_is_refused(
        world, monkeypatch, value):
    """Which frame RealityScan exports for a value it does not have is
    unknown, so it is not waved through as 'not 3'."""
    world.put(world.metadata / 'Align.xml',
              params(('MvsExportcoordinatesystemtype', value)))
    finding = one(world.check('AlignZone.bat'), 'export-frame', pf.BLOCK)
    assert 'is not a coordinate type' in finding.message
    monkeypatch.setattr(pf, 'EXPORT_PROFILE_SEVERITY', pf.WARN)
    pf.clear_cache()
    one(world.check('AlignZone.bat'), 'export-frame', pf.WARN)
    monkeypatch.setattr(pf, 'EXPORT_PROFILE_SEVERITY', pf.BLOCK)
    pf.clear_cache()

    world.put(world.metadata / 'Export.xml',
              params(('MvsExportcoordinatesystemtype', value),
                     ('MvsMeshExportNormals', 'false')))
    finding = one(world.check('Export.bat'), 'export-frame', pf.FIXABLE)
    assert 'must carry 2' in finding.message
    world.gate('Export.bat')
    assert ff.read_entries(world.md('Export.xml'))[
        'MvsExportcoordinatesystemtype'] == '2'


@pytest.mark.parametrize('spelling', ['2', '0x2', '2.0', ' 2 '])
def test_a_respelled_coordinate_type_is_the_same_type(world, monkeypatch,
                                                      spelling):
    monkeypatch.setattr(pf, 'EXPORT_PROFILE_SEVERITY', pf.BLOCK)
    world.put(world.metadata / 'Export.xml',
              params(('MvsExportcoordinatesystemtype', spelling),
                     ('MvsMeshExportNormals', 'false')))
    report = world.check('Export.bat')
    assert report.ok and not found(report, 'export-frame')


# ---------------------------------------------------------------------------
# Scope
# ---------------------------------------------------------------------------

def names(scope):
    return [os.path.basename(f.path) for f in scope.files]


def test_scope_follows_the_params_overrides():
    """Every RS_* params override the scripts honour puts THAT file in
    scope and takes the default it replaces out; checking the canonical
    AlignmentParams.xml while the run reads a variant checks nothing."""
    md = os.path.join('X:' + os.sep, 'md')
    plain = pf.resolve_scope('AlignZone.bat', None, md, {})
    assert names(plain) == ['AlignmentParams.xml',
                            'RegistrationExportParams.xml',
                            'FlightLogParams.xml',
                            'FlightLogParamsLocal.xml']

    env = {'RS_ALIGN_PARAMS': os.path.join('X:' + os.sep, 'v', 'a.xml'),
           'RS_REGISTRATION_PARAMS': os.path.join('X:' + os.sep, 'v',
                                                  'r.xml')}
    scoped = pf.resolve_scope('AlignZone.bat',
                              [os.path.join(md, 'generated.xml'), ''], md,
                              env)
    assert names(scoped) == ['a.xml', 'r.xml', 'generated.xml']
    assert [f.origin for f in scoped.files][:2] == [
        'RS_ALIGN_PARAMS', 'RS_REGISTRATION_PARAMS']

    grow = pf.resolve_scope(
        'GrowZone.bat', None, md,
        {'RS_GROW_FLIGHT_LOG_PARAMS': os.path.join(md, 'g.xml')})
    assert names(grow) == ['g.xml', 'AlignmentParams.xml']
    merge = pf.resolve_scope(
        'MergeZoneComponents.bat', None, md,
        {'RS_MERGE_FLIGHT_LOG_PARAMS': os.path.join(md, 'm.xml')})
    assert names(merge) == ['m.xml']
    assert names(pf.resolve_scope('MergeZoneComponents.bat', None, md,
                                  {})) == []


def test_scope_follows_the_align_script_variant(monkeypatch):
    """RS_ALIGN_SCRIPT swaps AlignZone.bat for a variant with the same
    contract. A variant with a row of its own is scoped by that row (it
    reads no RegistrationExportParams.xml here); one with no row is scoped
    as AlignZone.bat. The row-holding case used CalibCellAlign.bat's real
    row until that script was archived (2026-10-04); a synthetic row of
    the same shape stands in for it."""
    md = os.path.join('X:' + os.sep, 'md')
    monkeypatch.setitem(pf.WORKFLOWS, 'CellAlign.bat', pf.Workflow(
        params=('AlignmentParams.xml',),
        fallback=pf._FLIGHTLOG_TEMPLATES,
        overrides=(('RS_ALIGN_PARAMS', 'AlignmentParams.xml'),)))
    env = {'RS_ALIGN_SCRIPT': 'CellAlign.bat'}
    variant = pf.resolve_scope('AlignZone.bat', None, md, env)
    assert variant.workflows == ('CellAlign.bat',)
    assert 'AlignmentParams.xml' in names(variant)
    assert 'RegistrationExportParams.xml' not in names(variant)

    env = {'RS_ALIGN_SCRIPT': r'C:\cells\MyAlignCell.bat'}
    for asked in ('AlignZone.bat', r'C:\cells\MyAlignCell.bat'):
        cell = pf.resolve_scope(asked, None, md, env)
        assert cell.workflows == ('MyAlignCell.bat',) and not cell.unknown
        assert 'RegistrationExportParams.xml' in names(cell)


# --- the export frame (plan step 6) ----------------------------------------

GEOREFERENCED_EXPORTS = ['ModelExportParamsOBJ_NiraParts.xml',
                         'ModelExportParamsFBX_Parts.xml',
                         'ModelExportParamsPLY_DensePoints.xml',
                         'ModelExportParamsLAS_ProjectOutput.xml']
LOCAL_EXPORTS = ['ModelExportParamsLocal_OBJ_Parts.xml',
                 'ModelExportParamsLocal_FBX_Parts.xml',
                 'ModelExportParamsLocal_PLY_DensePoints.xml']
LOCAL = {'RS_ALLOW_UNPINNED_CRS': '1'}


@pytest.mark.parametrize('value,frame', [
    (None, 'georeferenced'), ('', 'georeferenced'), ('0', 'georeferenced'),
    ('1', 'local'), ('1 ', 'local'), (' 1\t', 'local'),
    ('1 1', 'georeferenced'), ('11', 'georeferenced'),
    ('yes', 'georeferenced'), ('true', 'georeferenced'),
    ('-1', 'georeferenced')])
def test_the_frame_is_read_as_exportdeliverables_bat_reads_it(value, frame):
    """ONE variable carries the frame (export_deliverables.py, the .bat):
    `for /f "tokens=1,2"`, first token 1 and no second. `set X=1 && run`
    stores "1 " - still local; anything else exports georeferenced."""
    env = {} if value is None else {'RS_ALLOW_UNPINNED_CRS': value}
    assert pf.export_frame(env) == frame


def test_the_export_scope_follows_the_frame_the_scripts_read():
    """ExportDeliverables.bat and run_decimate.py pick their profiles by
    the frame, so the gate does too - a check of the deliverable profiles
    while the run exports the local ones checks nothing it uses. The local
    frame exports no LAS: local coordinates in a LAS place nothing."""
    md = os.path.join('X:' + os.sep, 'md')
    export = 'ExportDeliverables.bat'
    plain = pf.resolve_scope(export, None, md, {})
    assert names(plain) == GEOREFERENCED_EXPORTS
    assert plain.frame == pf.FRAME_GEOREFERENCED
    local = pf.resolve_scope(export, None, md, LOCAL)
    assert names(local) == LOCAL_EXPORTS and local.frame == pf.FRAME_LOCAL

    decimate = 'run_decimate.py'
    assert names(pf.resolve_scope(decimate, None, md, {}))[-1] \
        == 'ModelExportParamsObj_MetricShifted.xml'
    local = names(pf.resolve_scope(decimate, None, md, LOCAL))
    assert local[-1] == 'ModelExportParamsObj_Metric.xml'
    assert 'ModelExportParamsObj_MetricShifted.xml' not in local

    # The whole table looks at both frames' profiles.
    everything = names(pf.resolve_scope('all', None, md, {}))
    for name in GEOREFERENCED_EXPORTS + LOCAL_EXPORTS + [
            'ModelExportParamsObj_MetricShifted.xml']:
        assert name in everything, name

    # A scope that picks nothing by frame records none.
    assert pf.resolve_scope('AlignZone.bat', None, md, LOCAL).frame is None
    assert pf.resolve_scope('base', None, md, LOCAL).frame is None


def test_every_local_twin_replaces_a_profile_its_row_reads():
    """A twin keyed by a file the row does not read would never be picked,
    and the local run would export with a profile nobody checks."""
    rows = [(name, row) for name, row in pf.WORKFLOWS.items()
            if row.local_frame]
    assert {name for name, _row in rows} == {'ExportDeliverables.bat',
                                             'run_decimate.py'}
    for name, row in rows:
        for profile, twin in row.local_frame:
            assert profile in row.params, (name, profile)
            assert twin not in row.params, (name, twin)
        assert len(dict(row.local_frame)) == len(row.local_frame), name


@pytest.fixture
def framed(world, monkeypatch):
    """The scratch world plus a workflow that picks Export.xml or its local
    twin by the frame, as ExportDeliverables.bat does."""
    world.put(world.metadata / 'LocalExport.xml',
              params(('MvsExportcoordinatesystemtype', '0'),
                     ('MvsMeshExportNormals', 'false')))
    manifest = MANIFEST.replace(
        '</PreflightManifest>',
        '  <preset file="LocalExport.xml" panel="export" style="OBJ" '
        'rules="export" frame="0"/>\n</PreflightManifest>')
    world.put(world.reference / 'manifest.xml', manifest)
    monkeypatch.setitem(pf.WORKFLOWS, 'Frame.bat', pf.Workflow(
        params=('Export.xml',),
        local_frame=(('Export.xml', 'LocalExport.xml'),)))
    return world


def test_the_gate_checks_the_twin_the_local_frame_exports(framed):
    framed.put(framed.metadata / 'LocalExport.xml',
               params(('MvsExportcoordinatesystemtype', '2'),
                      ('MvsMeshExportNormals', 'false')))
    assert framed.check('Frame.bat').ok, 'the georeferenced run is fine'
    finding = one(framed.check('Frame.bat', env=LOCAL), 'export-frame',
                  pf.FIXABLE)
    assert finding.subject == 'LocalExport.xml'
    assert 'must carry 0' in finding.message

    report = framed.gate('Frame.bat', env=LOCAL)
    assert report.frame == pf.FRAME_LOCAL
    assert report.as_dict()['export_frame'] == pf.FRAME_LOCAL
    assert ff.read_entries(framed.md('LocalExport.xml'))[
        'MvsExportcoordinatesystemtype'] == '0'
    assert 'frame      : local (RS_ALLOW_UNPINNED_CRS=1)' in report.text()


@pytest.mark.parametrize('value,said', [
    ('yes', True), ('true', True), ('1 1', True), ('2', True),
    ('1', False), ('1 ', False), ('0', False), ('', False), (None, False)])
def test_a_frame_value_that_is_not_1_is_said_out_loud(framed, value, said):
    """An operator who typed `yes` meant the local frame; the script reads
    only 1 and exports georeferenced (and then needs RS_PROJECT_CRS). Not
    stopped - that run is the safe one - but said, where it is read."""
    env = {} if value is None else {'RS_ALLOW_UNPINNED_CRS': value}
    report = framed.check('Frame.bat', env=env)
    hits = found(report, 'export-frame-unclear', pf.WARN)
    assert bool(hits) is said, report.findings
    if said:
        assert report.frame == pf.FRAME_GEOREFERENCED and report.ok
        assert 'exactly 1' in hits[0].message
    assert not found(framed.check('Model.bat', env=env),
                     'export-frame-unclear'), 'Model.bat never reads it'


def test_the_handshake_does_not_cover_another_export_frame(framed):
    """The launcher gates against its own environment. A child that
    exports in the other frame would use profiles the launcher never
    looked at, so it gates them itself."""
    # Incomplete (no MvsMeshExportNormals): nothing the gate can repair.
    framed.put(framed.metadata / 'LocalExport.xml',
               params(('MvsExportcoordinatesystemtype', '0')))
    report = framed.gate('Frame.bat')
    child_env = {}
    with pf.child_env_marked(child_env, report) as value:
        same = framed.gate('Frame.bat', env=child_env)
        assert same.handshake == value
        honoured, why = pf.handshake_valid(value, 'Frame.bat',
                                           pf.FRAME_LOCAL)
        assert not honoured and 'local frame' in why
        assert pf.handshake_valid(value, 'Frame.bat')[0], (
            'frame=None does not compare')
        with pytest.raises(pf.PreflightError) as refused:
            framed.gate('Frame.bat', env={**child_env, **LOCAL})
        assert refused.value.report.handshake is None
        assert one(refused.value.report, 'params-incomplete',
                   pf.BLOCK).subject == 'LocalExport.xml'


def test_scope_names_and_shapes():
    md = os.path.join('X:' + os.sep, 'md')
    assert pf.resolve_scope(None, None, md, {}).label == 'base'
    assert pf.resolve_scope('base', None, md, {}).files == ()
    everything = pf.resolve_scope('all', None, md, {})
    assert everything.label == 'all' and everything.reconstructs
    assert everything.workflows == tuple(pf.WORKFLOWS)
    assert pf.resolve_scope(['all'], None, md, {}).label == 'all'
    for asked in ('generatemodel', r'C:\x\GenerateModel.bat',
                  '"GenerateModel.bat"'):
        scope = pf.resolve_scope(asked, None, md, {})
        assert scope.workflows == ('GenerateModel.bat',), asked
        assert scope.reconstructs and scope.label == 'workflow'
    chosen = pf.resolve_scope('ModelToFinal.bat',
                              [os.path.join(md, 'Texturing_X.xml')], md, {})
    assert names(chosen) == ['Texturing_X.xml']
    assert len(pf.resolve_scope('ModelToFinal.bat', None, md, {}).files) > 10
    assert pf.params_in_args(['D:\\in', 'D:\\p.XML', '', 'scene', 5]) \
        == ['D:\\p.XML']


def test_an_unknown_workflow_is_said_out_loud(world):
    report = world.check('BrandNew.bat')
    finding = one(report, 'workflow-unknown', pf.WARN)
    assert 'Add a row' in finding.message
    assert report.workflows == ('BrandNew.bat',)


_BAT_ASSIGNS = re.compile(
    r'set\s+"?(\w+)=%Metadata(?:Dir)?%\\([\w.]+\.xml)', re.I)
_BAT_READS = re.compile(r'%Metadata(?:Dir)?%\\([\w.]+\.xml)', re.I)
_PY_READS = re.compile(r"os\.path\.join\(\s*META\s*,\s*'([\w.]+\.xml)'")
_OVERRIDE = re.compile(r'\b(RS_\w*PARAMS)\b')


def script_reads(path):
    """(Metadata files, params override variables) a workflow script
    actually USES, comment lines left out.

    A .bat names a preset by assigning `%MetadataDir%\\X.xml` to a
    variable; it reads the file only where that variable is expanded, so
    an assignment nothing expands (AlignImagesFromFolder.bat kept one
    until it was archived, 2026-10-04) is not a read."""
    with open(path, encoding='utf-8', errors='replace') as handle:
        lines = handle.read().splitlines()
    if path.endswith('.py'):
        code = [line for line in lines if not line.lstrip().startswith('#')]
        text = '\n'.join(code)
        return set(_PY_READS.findall(text)), set(_OVERRIDE.findall(text))
    code = [line for line in lines
            if not line.lstrip().lower().startswith(('::', 'rem '))]
    files, assigned = set(), []
    for number, line in enumerate(code):
        hits = _BAT_ASSIGNS.findall(line)
        assigned += [(number, variable, name) for variable, name in hits]
        if not hits:
            files |= set(_BAT_READS.findall(line))
    for number, variable, name in assigned:
        marker = f'%{variable}%'.lower()
        if any(marker in line.lower() for other, line in enumerate(code)
               if other != number):
            files.add(name)
    return files, set(_OVERRIDE.findall('\n'.join(code)))


def test_the_workflows_table_matches_the_scripts():
    """The table is derived by reading each script, and it has to stay
    that way in BOTH directions. A row naming a file the script no longer
    mentions checks a file the run does not use; a preset a script starts
    reading, or an override it starts honouring, that no row names is a
    file the run uses and the gate never looks at. The second direction
    was not checked: every row could be emptied and this test still
    passed (review 2026-10-02). A row's local-frame twins are files the
    script reads too, and a script that picks profiles by frame has to
    read the variable the gate scopes them by."""
    templates = set(pf._FLIGHTLOG_TEMPLATES)
    for name, row in pf.WORKFLOWS.items():
        path = os.path.join(REPO if name.endswith('.py') else SCRIPTS, name)
        assert os.path.isfile(path), f'{name} is not a script'
        with open(path, encoding='utf-8', errors='replace') as handle:
            text = handle.read().lower()
        twins = tuple(twin for _profile, twin in row.local_frame if twin)
        for filename in set(row.params + row.fallback + twins) - templates:
            assert filename.lower() in text, f'{name} does not read {filename}'
        for variable, _default in row.overrides:
            assert variable.lower() in text, f'{name} ignores {variable}'
        if row.local_frame:
            # RS_ALLOW_UNPINNED_CRS itself (the .bat), or the drivers'
            # local-frame option, which sets it (export_deliverables
            # .apply_frame).
            assert pf.LOCAL_FRAME_ENV.lower() in text \
                or 'local_frame' in text, (
                    f'{name} picks its profiles by frame but knows nothing '
                    f'of {pf.LOCAL_FRAME_ENV}, the variable the gate scopes '
                    f'them by')

        files, variables = script_reads(path)
        in_row = {f.lower() for f in row.params + row.fallback + twins}
        unlisted = {f for f in files if f.lower() not in in_row}
        assert not unlisted, f'{name} reads {sorted(unlisted)}: no row entry'
        unheeded = variables - {variable for variable, _ in row.overrides}
        assert not unheeded, f'{name} honours {sorted(unheeded)}: no override'
    production = {n for n in os.listdir(SCRIPTS) if n.endswith('.bat')
                  and not n.startswith('Probe')
                  and n not in ('SetVariables.bat', 'startRealityScan.bat')}
    assert production <= set(pf.WORKFLOWS), production - set(pf.WORKFLOWS)


def test_script_reads_sees_what_a_script_uses(tmp_path):
    """The extraction the table test rests on, against a script whose
    answer is known: a used preset, a direct read, an assignment nothing
    expands, a comment, and an override."""
    bat = tmp_path / 'Flow.bat'
    bat.write_bytes(
        b':: set "Old=%MetadataDir%\\Commented.xml"\r\n'
        b'set "Tex=%MetadataDir%\\Used.xml"\r\n'
        b'set "Dead=%MetadataDir%\\NeverExpanded.xml"\r\n'
        b'if /i "%1" == "x" ( set "A=1" & set "Tex=%Metadata%\\Other.xml" )\r\n'
        b'if defined RS_FLOW_PARAMS set "Tex=%RS_FLOW_PARAMS%"\r\n'
        b'rem RS_COMMENTED_PARAMS\r\n'
        b'call :run -calculateTexture "%Tex%"\r\n'
        b'for /f %%A in ("%MetadataDir%\\Direct.xml") do echo %%A\r\n')
    assert script_reads(str(bat)) == (
        {'Used.xml', 'Other.xml', 'Direct.xml'}, {'RS_FLOW_PARAMS'})

    py = tmp_path / 'flow.py'
    py.write_text("tex = os.path.join(META, 'A.xml')\n"
                  "# old = os.path.join(META, 'B.xml')\n"
                  "p = os.environ.get('RS_PY_PARAMS')\n", encoding='utf-8')
    assert script_reads(str(py)) == ({'A.xml'}, {'RS_PY_PARAMS'})


def test_the_format_slots_name_files_and_overrides_the_table_knows():
    """A slot keyed by a name no row uses would never apply, and a format
    key resolved against an install xml flightlog_format does not manage
    would be named, read and then never checked."""
    assert {install_xml for _key, install_xml, _command
            in pf._format_keys().values()} \
        == {name for name, _repo_copy in ff.MANAGED_FILES}
    in_table = {f for row in pf.WORKFLOWS.values()
                for f in row.params + row.fallback}
    variables = {variable for row in pf.WORKFLOWS.values()
                 for variable, _ in row.overrides}
    assert set(pf.FORMAT_SLOTS) <= in_table | variables
    assert set(pf._FLIGHTLOG_TEMPLATES) <= set(pf.FORMAT_SLOTS)
    assert {v for v in variables if 'FLIGHT_LOG' in v} <= set(pf.FORMAT_SLOTS)
    slots = {os.path.basename(f.path): f.slot for f in pf.resolve_scope(
        'AlignZone.bat', None, os.path.join('X:' + os.sep, 'md'),
        {'RS_REGISTRATION_PARAMS': os.path.join('X:' + os.sep, 'r.xml')}
    ).files}
    assert slots['r.xml'] == pf.SLOT_REGISTRATION, (
        'an override inherits the slot of the default it replaces')
    assert sorted(set(slots.values())) == ['', pf.SLOT_FLIGHTLOG,
                                           pf.SLOT_REGISTRATION]


# ---------------------------------------------------------------------------
# Tier: app settings
# ---------------------------------------------------------------------------

def test_matching_pins_are_ok_and_handed_to_the_launcher(world):
    report = world.check('base')
    one(report, 'pins', pf.OK)
    assert report.pin_set_args() == [
        '-set', 'appAutoSaveMode=false', '-set', 'appQuitOnError=false',
        '-set', 'appProcessActionTime=0', '-set',
        'appProcessAction=ExecuteProgram', '-set', 'appIncSubdirs=true']
    assert pf.pin_set_args(str(world.metadata)) == report.pin_set_args()
    assert report.pin_commands()[0] == ['-set', 'appAutoSaveMode=false']
    assert len(report.pin_commands()) == 5


AUTOSAVE_ON = [(n, k, True if n == 'autoSave' else v) for n, k, v in PINNED]


@pytest.mark.parametrize('mode,policy,severity,applied', [
    ('boot', 'auto', pf.FIXABLE, True),
    ('reuse', 'auto', pf.FIXABLE, True),
    ('attach', 'auto', pf.FIXABLE, True),
    ('boot', 'hybrid', pf.FIXABLE, True),
    ('reuse', 'hybrid', pf.WARN, False),
    ('attach', 'hybrid', pf.WARN, False),
    ('boot', 'refuse', pf.FIXABLE, True),
    ('attach', 'refuse', pf.BLOCK, False),
])
def test_a_differing_pin_by_mode_and_policy(world, mode, policy, severity,
                                            applied):
    """A GUI session turned autosave back on. Boot always pinned it; a
    reused or attached instance gets the pin only under auto, because it
    persists into the session someone else may be working in."""
    world.reader = registry(AUTOSAVE_ON)
    env = {'RS_PREFLIGHT_REPAIR': policy}
    report = world.check('base', mode=mode, env=env)
    finding = one(report, 'pin-differs', severity)
    assert finding.subject == 'appAutoSaveMode'
    assert 'autoSave=true' in finding.message
    assert bool(report.pin_set_args()) is applied
    assert bool(pf.pin_set_args(str(world.metadata), mode, policy)) \
        is applied
    pin = [p for p in report.pins if p['key'] == 'appAutoSaveMode'][0]
    assert pin == {'key': 'appAutoSaveMode', 'value': 'false',
                   'registry': 'true', 'differs': True, 'apply': applied}
    if severity == pf.FIXABLE:
        assert world.gate('base', mode=mode, env=env).ok


def test_a_pin_the_registry_does_not_store_is_applied(world):
    world.reader = registry([r for r in PINNED if r[0] != 'AppIncSubdirs'])
    finding = one(world.check('base'), 'pin-differs', pf.FIXABLE)
    assert 'does not store AppIncSubdirs' in finding.message


def test_an_undecodable_blob_warns_and_the_pins_are_still_applied(world):
    world.reader = registry(PINNED[:2] + [('odd', 9, b'')] + PINNED[2:])
    report = world.check('base')
    finding = one(report, 'registry-partial', pf.WARN)
    assert 'appAutoSaveMode' in finding.message
    assert 'not readable: appQuitOnError' in finding.message
    assert not found(report, 'pin-differs')
    assert len(report.pin_set_args()) == 10 and report.ok


@pytest.mark.parametrize('text,bom,says', [
    (PINS, True, 'byte order mark'),
    ('<Configuration/>', False, 'names no <entry>'),
    (params(('app-AutoSave', 'false')), False, 'not a settings key'),
    (params(('eosUserToken', 'x')), False, 'not a settings key'),
    (params(('licKey', 'x')), False, 'not a settings key'),
    (params(('appAutoSaveMode', '')), False, 'empty'),
])
def test_a_set_list_that_cannot_be_replayed_safely_is_refused(
        world, text, bom, says):
    """Both -set lists (the pins, the reconstruction settings) are replayed
    by a .bat for /f loop. A BOM joins the first line, an empty file pins
    nothing while looking like a pins file, a key with a cmd metacharacter
    is applied as something else, and an account key must never be read
    back from the registry to compare."""
    world.put(world.metadata / 'AppSettingsPins.xml', text, bom=bom)
    finding = one(world.check('base'), 'pins-invalid', pf.BLOCK)
    assert says in finding.message
    with pytest.raises(pf.PreflightError, match=says):
        pf.read_pins(str(world.metadata))

    world.put(world.metadata / 'ReconstructionParams.xml', text, bom=bom)
    pf.clear_cache()
    finding = one(world.check('Model.bat'), 'reconstruction-invalid',
                  pf.BLOCK)
    assert says in finding.message
    with pytest.raises(pf.PreflightError, match=says):
        pf.reconstruction_set_args(str(world.metadata))


def test_a_broken_pins_file_blocks(world):
    world.put(world.metadata / 'AppSettingsPins.xml',
              PINS.replace('</Configuration>',
                           '  <entry key="appProcessExecCmd" value="x"/>\r\n'
                           '</Configuration>'))
    finding = one(world.check('base'), 'pins-invalid', pf.BLOCK)
    assert 'instance-specific' in finding.message

    world.put(world.metadata / 'AppSettingsPins.xml',
              params(('appAutoSaveMode', 'fal&amp;se')))
    pf.clear_cache()
    assert 'cmd would split' in one(world.check('base'), 'pins-invalid',
                                    pf.BLOCK).message

    (world.metadata / 'AppSettingsPins.xml').unlink()
    pf.clear_cache()
    assert 'does not exist' in one(world.check('base'), 'pins-invalid',
                                   pf.BLOCK).message
    with pytest.raises(pf.PreflightError):
        pf.pin_set_args(str(world.metadata))


# ---------------------------------------------------------------------------
# Tier: reconstruction
# ---------------------------------------------------------------------------

def test_absent_reconstruction_params_is_one_warning(world):
    """The owner has not exported that panel yet. One WARN that names the
    missing input - and only for a workflow that reconstructs."""
    report = world.check('Model.bat')
    finding = one(report, 'reconstruction-params-missing', pf.WARN)
    assert 'Reconstruction settings panel' in finding.message
    assert str(world.metadata / 'ReconstructionParams.xml') \
        in finding.message
    assert report.ok
    assert pf.reconstruction_set_args(str(world.metadata)) == []
    pf.clear_cache()
    assert not [f for f in world.check('Export.bat').findings
                if f.tier == pf.TIER_RECONSTRUCTION]


def test_reconstruction_params_take_effect_the_day_the_file_appears(world):
    world.put(world.metadata / 'ReconstructionParams.xml',
              params(('mvsMaxVertexCountInPart', '5000000'),
                     ('mvsRR_ScaleX', '1.0')))
    report = world.check('Model.bat')
    one(report, 'reconstruction', pf.OK)
    assert pf.reconstruction_set_args(str(world.metadata)) == [
        '-set', 'mvsMaxVertexCountInPart=5000000', '-set',
        'mvsRR_ScaleX=1.0']

    world.put(world.metadata / 'ReconstructionParams.xml',
              params(('mvsRR_ScaleX', '2.0')))
    finding = one(world.check('Model.bat'), 'reconstruction-differs',
                  pf.FIXABLE)
    assert 'stored 1.0, file 2.0' in finding.message

    world.put(world.metadata / 'ReconstructionParams.xml',
              params(('appAutoSaveMode', 'true')))
    finding = one(world.check('Model.bat'), 'reconstruction-invalid',
                  pf.BLOCK)
    assert 'app-global' in finding.message


def test_reconstruction_params_cmd_cannot_replay_block(world):
    """:applyReconstruction is the same cmd loop as the alignment
    settings. A file Python reads as two settings and cmd as one would
    build the mesh on a setting nobody chose, under a log that says
    "Applied 1 reconstruction setting(s)"."""
    world.put(world.metadata / 'ReconstructionParams.xml',
              '<Configuration>\r\n'
              '  <entry key="mvsMaxVertexCountInPart"\r\n'
              '         value="5000000"/>\r\n'
              '  <entry key="mvsRR_ScaleX" value="1.0"/>\r\n'
              '</Configuration>\r\n')
    assert len(pf.read_reconstruction(str(world.metadata))) == 2
    finding = one(world.check('Model.bat'), 'reconstruction-invalid',
                  pf.BLOCK)
    assert 'NOT applied as written: mvsMaxVertexCountInPart' \
        in finding.message
    assert ':applyReconstruction' in finding.message
    with pytest.raises(pf.PreflightError):
        world.gate('Model.bat')


# ---------------------------------------------------------------------------
# Policy, bypass, handshake
# ---------------------------------------------------------------------------

def test_an_unknown_repair_policy_is_a_usage_error(world):
    """RS_PREFLIGHT_REPAIR=hybird silently meaning auto would push pins
    into the very session the operator had asked to protect."""
    with pytest.raises(pf.PreflightUsageError) as bad:
        world.check(env={'RS_PREFLIGHT_REPAIR': 'hybird'})
    assert bad.value.exit_code == pf.EXIT_USAGE
    assert 'auto, hybrid, refuse' in str(bad.value)
    with pytest.raises(pf.PreflightUsageError):
        world.gate(mode='restart')
    assert pf.repair_policy({}) == 'auto' == pf.REPAIR_POLICY
    assert pf.repair_policy({'RS_PREFLIGHT_REPAIR': ' Hybrid '}) == 'hybrid'


def test_off_bypasses_with_a_banner_and_a_recorded_report(world, caplog):
    drifted(world)
    (world.install / 'RealityScan.exe').unlink()
    logs = world.root / 'logs'

    with caplog.at_level(logging.INFO):
        report = world.gate('Model.bat', env={'RS_PREFLIGHT': 'OFF'},
                            log_dir=str(logs),
                            logger=logging.getLogger('preflight-test'))

    assert report.bypassed and report.ok
    one(report, 'bypassed', pf.WARN)
    text = '\n'.join(r.getMessage() for r in caplog.records)
    assert 'PREFLIGHT BYPASSED for Model.bat' in text
    assert 'NOTHING was verified' in text
    written = json.loads(open(report.path, encoding='utf-8').read())
    assert written['bypassed'] is True
    assert os.path.dirname(report.path) == str(logs)
    assert not (world.metadata / 'Unwrap.xml.bak').exists()
    assert report.pin_set_args() == []


@pytest.mark.parametrize('value', ['0', 'false', 'no', 'of'])
def test_only_off_is_a_bypass(world, value):
    (world.metadata / 'Unwrap.xml').unlink()
    with pytest.raises(pf.PreflightError):
        world.gate('Model.bat', env={'RS_PREFLIGHT': value})


def test_the_suite_itself_runs_bypassed(world):
    """testing/conftest.py: launching a stub workflow through a real
    launcher must not start reading this machine's registry."""
    assert os.environ['RS_PREFLIGHT'] == 'off'
    assert pf.gate('Model.bat').bypassed


def test_bypassed_is_the_one_definition_of_the_switch(world, monkeypatch):
    """wildscan's plan says in advance what the launchers will do. It
    asks the gate's own function, so the two cannot drift apart."""
    for value, expected in (('off', True), ('OFF', True), (' Off ', True),
                            ('', False), ('0', False), ('of', False),
                            ('false', False)):
        assert pf.bypassed({'RS_PREFLIGHT': value}) is expected, value
    assert pf.bypassed({}) is False
    assert pf.bypassed() is True, 'the suite runs bypassed (os.environ)'

    # gate() decides by it, not by a second reading of the variable.
    (world.metadata / 'Unwrap.xml').unlink()
    monkeypatch.setattr(pf, 'bypassed', lambda env=None: True)
    assert world.gate('Model.bat').bypassed
    monkeypatch.setattr(pf, 'bypassed', lambda env=None: False)
    with pytest.raises(pf.PreflightError):
        world.gate('Model.bat', env={'RS_PREFLIGHT': 'off'})


def test_a_launcher_handshake_excuses_the_child_gate(world, caplog):
    """The Python launcher gated; the .bat it starts gates again through
    SetVariables.bat. The second gate is skipped - but only while the
    launcher's token says so."""
    report = world.gate('Model.bat')
    child_env = {}
    with pf.child_env_marked(child_env, report) as value:
        assert child_env['RS_PREFLIGHT_DONE'] == value
        workflow, pid, nonce = value.rsplit(':', 2)
        assert (workflow, int(pid)) == ('Model.bat', os.getpid())
        (world.metadata / 'Unwrap.xml').unlink()

        with caplog.at_level(logging.INFO):
            again = world.gate('Model.bat', env=child_env,
                               logger=logging.getLogger('preflight-test'))

        assert again.handshake == value and again.ok
        one(again, 'handshake', pf.OK)
        assert any('honouring RS_PREFLIGHT_DONE' in r.getMessage()
                   for r in caplog.records)
        assert world.gate('base', env=child_env).handshake == value
        with pytest.raises(pf.PreflightError):
            world.gate('Export.bat', env={**child_env,
                                          'RS_PREFLIGHT_REPAIR': 'refuse',
                                          'X': '1'}, mode='attach',
                       registry_reader=registry(AUTOSAVE_ON))

    assert not list((world.root / 'handshake').glob('*.json'))
    with pytest.raises(pf.PreflightError):
        world.gate('Model.bat', env=child_env)


def test_a_stale_or_forged_handshake_is_rejected(world, caplog):
    """A value left in an operator's shell must not skip the gate for
    every script run from that shell afterwards."""
    (world.metadata / 'Unwrap.xml').unlink()
    forged = f'Model.bat:{os.getpid()}:{"ab" * 16}'
    assert pf.handshake_valid(forged, 'Model.bat') == (
        False, 'no launcher token backs it (stale or hand-set value)')
    with caplog.at_level(logging.WARNING):
        with pytest.raises(pf.PreflightError):
            world.gate('Model.bat', env={'RS_PREFLIGHT_DONE': forged},
                       logger=logging.getLogger('preflight-test'))
    assert any('Ignoring RS_PREFLIGHT_DONE' in r.getMessage()
               for r in caplog.records)

    for junk in ('1', 'Model.bat:abc:' + 'ab' * 16, 'Model.bat:12:..\\x',
                 'a:b'):
        assert pf.handshake_valid(junk, 'Model.bat')[0] is False

    finished = subprocess.Popen([sys.executable, '-c', 'pass'])
    finished.wait()
    token_dir = world.root / 'handshake'
    token_dir.mkdir(exist_ok=True)
    nonce = 'cd' * 16
    (token_dir / f'{nonce}.json').write_text(json.dumps(
        {'workflow': 'Model.bat', 'pid': finished.pid, 'nonce': nonce}))
    honoured, why = pf.handshake_valid(
        f'Model.bat:{finished.pid}:{nonce}', 'Model.bat')
    assert not honoured and 'no longer running' in why

    (token_dir / f'{nonce}.json').write_text(json.dumps(
        {'workflow': 'Export.bat', 'pid': os.getpid(), 'nonce': nonce}))
    honoured, why = pf.handshake_valid(
        f'Model.bat:{os.getpid()}:{nonce}', 'Model.bat')
    assert not honoured and 'says something else' in why


def test_a_handshake_cannot_be_minted_without_a_passing_gate(world):
    with pytest.raises(ValueError):
        pf.mark_child_env({}, world.check('Model.bat'))
    bypassed = world.gate('Model.bat', env={'RS_PREFLIGHT': 'off'})
    env = {}
    assert pf.mark_child_env(env, bypassed) is None and env == {}
    pf.clear_child_mark(None)
    pf.clear_child_mark('not-a-token')


def test_a_handshake_that_cannot_be_written_is_a_refusal_with_a_remedy(
        world, monkeypatch):
    """The launchers mark the child AFTER taking the instance lock. A
    %TEMP% that cannot be written used to surface there as a bare OSError
    - a crash with nothing to do next - where it is a refusal."""
    report = world.gate('Model.bat')
    blocker = world.root / 'not_a_directory'
    blocker.write_bytes(b'')
    monkeypatch.setattr(pf, '_handshake_dir',
                        lambda: str(blocker / 'rs_preflight_handshake'))
    env = {}
    with pytest.raises(pf.PreflightError) as refused:
        pf.mark_child_env(env, report)
    assert not isinstance(refused.value, pf.PreflightUsageError)
    assert refused.value.report is report
    assert refused.value.exit_code == pf.EXIT_BLOCKED
    message = str(refused.value)
    assert str(blocker) in message and 'TEMP' in message
    assert 're-run' in message
    assert env == {}, 'no handshake value without a token behind it'
    with pytest.raises(pf.PreflightError):
        with pf.child_env_marked(env, report):
            raise AssertionError('the child must not be started')


def test_the_registry_reader_reads_four_named_values_and_nothing_else():
    """It is public (the export probe fingerprints the same values), so it
    must not double as a way to read anything else under that key. The
    refusal comes before the registry is opened."""
    for name in ('eosRefreshToken', 'appConfigX', '', 'licenseKey'):
        with pytest.raises(ValueError, match='not one of the Workspace'):
            pf.read_workspace_value(name)
    assert pf._Registry()._reader is pf.read_workspace_value


def test_only_the_scripts_that_pin_themselves_say_so():
    """ModelToFinal.bat applies the attach pins through its own verified
    :run; the launcher must not send them a second time
    (applies_attach_pins). Anything else - a script with no row included,
    such as the archived NightGrow.bat - gets them from the launcher."""
    assert {name for name, row in pf.WORKFLOWS.items() if row.attach_pins} \
        == {'ModelToFinal.bat'}
    for asked in ('ModelToFinal.bat', 'modeltofinal',
                  r'C:\repo\Scripts\ModelToFinal.bat', ['ModelToFinal.bat']):
        assert pf.applies_attach_pins(asked) is True, asked
    for asked in ('GenerateModel.bat', 'StubWorkflow.bat', None, 'base',
                  'all', ['ModelToFinal.bat', 'GenerateModel.bat'], '',
                  'NightGrow.bat', r'C:\repo\Scripts\NightGrow.bat'):
        assert pf.applies_attach_pins(asked) is False, asked


# Retired 2026-10-03 (owner answer 2026-10-03: "If orphaned code or AI
# one-off run/patch, remove."): an AI-written one-night campaign script
# (ON2026 workbench seed growth, 2026-08-11/12) whose mode dispatch had
# been broken since ef4a331 - seedpass / mergefinal / addorphans /
# deletesecond ran an inline censuslight copy, reported OK and left
# -exportXMP poses in the image tree (hard rule 0). FINDINGS 2026-10-03
# [HARNESS].
# Retired 2026-10-04 (owner answer 2026-10-04, "yes" to archiving the
# other one-off scripts, HANDOFF 2026-10-03 decision 10): GuiWorkbench
# (an orphan of the same campaign), CalibCellAlign (the closed ON2026
# calibration ladder), the seven settled probes that cleared RS_WORKFLOW
# and AlignImagesFromFolder (deprecated, kept only for the zone_9
# harness) - each nothing in production called, each archived with its
# caller. FINDINGS 2026-10-04 [HARNESS]. NOT ComputeModel.bat then: the
# question the owner said "yes" to listed it under "Keep for now", so it
# was put back on review (same day). Retired 2026-10-06 on the owner's own
# answer ("Accept all three open", HANDOFF 2026-10-06 sec. 2 item 3): the
# one script with RS_MESH_DETAIL=normal, its only callers (run2, union)
# long archived. FINDINGS 2026-10-06.
_LEGACY = os.path.join('archive', 'legacy_scripts')
_DRIVERS = os.path.join('archive', 'campaign_drivers')
ARCHIVED_SCRIPTS = (
    ('NightGrow.bat', '2026-10-03'),
    ('GuiWorkbench.bat', '2026-10-04'),
    ('CalibCellAlign.bat', '2026-10-04'),
    ('ProbeCalibGroups.bat', '2026-10-04'),
    ('ProbeCalibGroups2.bat', '2026-10-04'),
    ('ProbeCalibGroups3.bat', '2026-10-04'),
    ('ProbeCalibGroups4.bat', '2026-10-04'),
    ('ProbeExportSettings.bat', '2026-10-04'),
    ('ProbeFlightlog5.bat', '2026-10-04'),
    ('ProbeFlightlog6.bat', '2026-10-04'),
    ('AlignImagesFromFolder.bat', '2026-10-04'),
    ('ComputeModel.bat', '2026-10-06'),
)
# (name, date of the retirement header; None = moved byte-identical with
# no header, the 2026-10-03 form for a .py).
ARCHIVED_DRIVERS = (
    ('run_workbench_night.py', None),
    ('yellow_filter.py', None),
    ('run_calib_ladder.py', '2026-10-04'),
    ('run_zone9_tests.py', '2026-10-04'),
    ('run_tests.bat', '2026-10-04'),
    ('preprocess_variants.py', '2026-10-04'),
    ('run_on2026_run2.py', '2026-10-04'),
    ('run_on2026_run3.py', '2026-10-04'),
    ('run_on2026_union.py', '2026-10-04'),
    ('run_on2026_wreck.py', '2026-10-04'),
    ('probe_cesium_depth.py', '2026-10-04'),
)


def _archived_head(path: str) -> bytes:
    with open(os.path.join(REPO, path), 'rb') as handle:
        return handle.read(200)


@pytest.mark.parametrize('name,date', ARCHIVED_SCRIPTS)
def test_an_archived_workflow_is_gone_from_the_live_tree(name, date):
    """Out of Scripts (so no launcher, test or folder census can reach
    it), no WORKFLOWS row (so the gate cannot scope it and the launcher
    never treats it as an attach script), and kept in archive/ with the
    retirement header the archive's README asks for, dated the day it
    left. A copy that came back into Scripts would be a script nothing in
    production calls running again - for NightGrow.bat, the broken
    dispatch."""
    assert not os.path.exists(os.path.join(SCRIPTS, name))
    assert name.lower() not in {known.lower()
                                for known in SHIPPED_WORKFLOWS}
    assert pf._workflow_row(name)[1] is None
    assert pf.resolve_scope(name, None, pf.METADATA_DIR, {}).unknown \
        == (name,)
    head = _archived_head(os.path.join(_LEGACY, name))
    assert head.startswith(f':: ARCHIVED {date} - '.encode('ascii')), head


@pytest.mark.parametrize('name,date', ARCHIVED_DRIVERS)
def test_an_archived_campaign_driver_is_gone_from_the_live_tree(name, date):
    """Campaign drivers with hardcoded data paths, kept as citation
    targets, never as tests: run_workbench_night.py was NightGrow.bat's
    only caller and yellow_filter.py its screen (2026-10-03); the
    2026-10-04 set ran the scripts archived with them (CalibCellAlign,
    AlignImagesFromFolder), ComputeModel.bat (run2, union; archived
    2026-10-06) or nothing at all. None is in testing/; each 2026-10-04 one
    carries its retirement header."""
    assert not os.path.exists(os.path.join(REPO, 'testing', name))
    archived = os.path.join(_DRIVERS, name)
    assert os.path.isfile(os.path.join(REPO, archived))
    if date:
        prefix = '::' if name.endswith('.bat') else '#'
        assert _archived_head(archived).startswith(
            f'{prefix} ARCHIVED {date} - '.encode('ascii'))


_OWNER_BACKUP = 'GenerateModel.bat.before-7pass-adaptive'
# sha256 of the owner's file as it stood in Scripts on 2026-10-04 (equal to
# the <NA167>/_run/preflight_work/baseline_2026-10-02/untracked/ copy).
_OWNER_BACKUP_SHA256 = ('8ad43be69aaccd9ffa98b83eda8a9fd9'
                        '6779a9b748975ea985c3c2ba60da712d')


def test_the_owners_generatemodel_backup_stays_where_the_owner_left_it():
    """Scripts/GenerateModel.bat.before-7pass-adaptive is the owner's
    untracked backup (2026-09-23) of the 2026-09-10 recipe: git cannot
    restore it. The question the owner said "yes" to (HANDOFF 2026-10-03
    decision 10) said to remove it from Scripts ONCE the 7-pass recipe is
    committed. The recipe is not committed, so the file stays where the
    owner put it, byte for byte, and no copy with a header stands in for
    it (one was moved into archive/legacy_scripts/ in the 2026-10-04 pass
    and put back on review the same day). Carrying out the owner's wording
    once the recipe is committed is a change to this test."""
    assert not os.path.exists(os.path.join(REPO, _LEGACY, _OWNER_BACKUP))
    assert _OWNER_BACKUP not in SHIPPED_WORKFLOWS
    with open(os.path.join(SCRIPTS, _OWNER_BACKUP), 'rb') as handle:
        data = handle.read()
    assert hashlib.sha256(data).hexdigest() == _OWNER_BACKUP_SHA256, (
        'the owner backup is not the file the owner left')


_COUNT_WORDS = ('No', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven',
                'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve')


def test_the_run_copies_note_counts_the_archived_ones():
    """rs-reference 11 sec. 2.1 names the twelve scripts that carried the
    byte-identical :run on 2026-08-04 and says how many of them are
    archived since. A reader subtracts that number to find the live
    copies, so it must be the count of the named ones that are in
    archive/legacy_scripts/ (the 2026-10-04 note said five of six)."""
    path = os.path.join(REPO, 'docs', 'rs-reference',
                        '11-automation-patterns.md')
    with open(path, encoding='utf-8') as handle:
        text = ' '.join(handle.read().split())
    listed = re.search(r'in all twelve workflow scripts: (.*?) \[VERIFIED',
                       text).group(1)
    named = re.findall(r'`(\w+\.bat)`', listed)
    assert len(named) == 12, named
    archived = [name for name in named
                if os.path.isfile(os.path.join(REPO, _LEGACY, name))]
    live = [name for name in named
            if os.path.isfile(os.path.join(SCRIPTS, name))]
    assert sorted(archived + live) == sorted(named), (archived, live)
    said = re.search(r'\((\w+) of the twelve are archived', text).group(1)
    assert said == _COUNT_WORDS[len(archived)], (said, archived)


# ---------------------------------------------------------------------------
# Memo, report file, error
# ---------------------------------------------------------------------------

def test_the_memo_pays_once_and_rechecks_after_an_edit(world):
    first = world.check('Model.bat')
    again = world.check('Model.bat')
    assert not first.cached and again.cached
    assert [f.as_dict() for f in again.findings] \
        == [f.as_dict() for f in first.findings]

    drifted(world)
    edited = world.check('Model.bat')
    assert not edited.cached
    one(edited, 'params-drift', pf.FIXABLE)

    world.reader = registry(AUTOSAVE_ON)
    changed = world.check('Model.bat')
    assert not changed.cached
    one(changed, 'pin-differs', pf.FIXABLE)

    assert not world.check('Model.bat', mode='attach').cached
    assert not world.check('Export.bat').cached


def test_a_repair_is_reported_once_then_the_gate_is_memoised(world):
    drifted(world)
    assert found(world.gate('Model.bat'), 'params-drift', pf.FIXED)
    second = world.gate('Model.bat')
    assert not second.cached and not found(second, 'params-drift')
    assert world.gate('Model.bat').cached


def test_a_blocked_result_is_never_memoised(world):
    """Asked twice with NOTHING changed in between, so only the rule - not
    a changed file, which alters the memo key anyway - explains a fresh
    evaluation. (The earlier version restored the file first and passed
    whether or not blocked results were memoised.)"""
    (world.metadata / 'Unwrap.xml').unlink()
    first = world.check('Model.bat')
    again = world.check('Model.bat')
    assert first.blocked and again.blocked
    assert not first.cached and not again.cached
    with pytest.raises(pf.PreflightError) as refused:
        world.gate('Model.bat')
    assert not refused.value.report.cached

    world.put(world.metadata / 'Unwrap.xml', UNWRAP)
    assert world.check('Model.bat').ok


def test_the_memo_sees_every_file_and_setting_a_verdict_rests_on(world):
    """A verdict remembered across a change to the install xml, a
    universe, the manifest or the repair policy is a stale verdict."""
    assert world.check('AlignZone.bat').ok
    assert world.check('AlignZone.bat').cached
    world.put(world.install / 'flightlogs.xml', flightlogs(STOCK))
    changed = world.check('AlignZone.bat')
    assert not changed.cached
    one(changed, 'format-missing', pf.FIXABLE)
    assert world.check('AlignZone.bat').cached
    refused = world.check('AlignZone.bat',
                          env={'RS_PREFLIGHT_REPAIR': 'refuse'})
    assert not refused.cached
    one(refused, 'format-missing', pf.BLOCK)

    assert world.check('Model.bat').ok and world.check('Model.bat').cached
    world.put(world.reference / 'unwrap_Adaptive.xml',
              params(('unwrapStyle', 'Adaptive'), ('unwrapGutter', '2'),
                     ('unwrapMaxTexResolution', '4096'),
                     ('unwrapNewKey', '1')))
    one(world.check('Model.bat'), 'params-incomplete', pf.BLOCK)
    world.put(world.reference / 'unwrap_Adaptive.xml',
              params(('unwrapStyle', 'Adaptive'), ('unwrapGutter', '2'),
                     ('unwrapMaxTexResolution', '4096')))
    assert world.check('Model.bat').ok and world.check('Model.bat').cached
    world.put(world.reference / 'manifest.xml', MANIFEST.replace(
        'key="unwrapGutter" value="2"', 'key="unwrapGutter" value="16"'))
    ruled = world.check('Model.bat')
    assert not ruled.cached
    one(ruled, 'params-drift', pf.FIXABLE)


def test_the_memo_sees_a_vouch(world):
    """Vouching changes which formats are ours without touching the
    install xml or its .bak."""
    stale_ours(world)
    shutil.copyfile(world.install / 'flightlogs.xml',
                    world.install / 'flightlogs.xml.bak')
    before = world.check('Export.bat')
    assert before.ok and not found(before, 'format-stale')
    assert world.check('Export.bat').cached

    world.put(world.install / 'flightlogs.xml.vouched', OURS + '\r\n')
    after = world.check('Export.bat')
    assert not after.cached
    one(after, 'format-stale', pf.FIXABLE)


def test_the_report_is_written_beside_the_run_log(world):
    logs = world.root / 'logs'
    report = world.gate('Model.bat', log_dir=str(logs),
                        stamp='2026-10-02_10-00-00')
    assert report.path == str(logs / 'rs_preflight_2026-10-02_10-00-00.json')
    data = json.loads(open(report.path, encoding='utf-8').read())
    assert data['operation'] == 'gate' and data['workflows'] == ['Model.bat']
    assert data['params'] == [world.md('Unwrap.xml')]

    again = world.gate('Model.bat', log_dir=str(logs),
                       stamp='2026-10-02_10-00-00')
    assert again.cached
    assert again.path == str(
        logs / 'rs_preflight_2026-10-02_10-00-00_2.json')
    assert json.loads(open(again.path, encoding='utf-8').read())['cached']


def test_a_blocked_gate_says_what_to_do_and_still_writes_the_report(world):
    (world.metadata / 'Unwrap.xml').unlink()
    logs = world.root / 'logs'
    with pytest.raises(pf.PreflightError) as refused:
        world.gate('Model.bat', log_dir=str(logs))
    error = refused.value
    assert 'BLOCKED Model.bat: 1 problem(s)' in str(error)
    assert 'Restore the file' in str(error)
    assert error.report.blocked and error.exit_code == pf.EXIT_BLOCKED
    assert json.loads(open(error.report.path,
                           encoding='utf-8').read())['blocked'] is True


def test_a_report_that_cannot_be_written_never_changes_the_verdict(
        world, caplog):
    """The report file is a record. An unwritable log directory used to
    raise OSError out of gate(): a traceback after a run that had passed,
    and - worse - in place of the PreflightError of a blocked one, whose
    reasons were lost with it."""
    not_a_dir = world.root / 'logs'
    not_a_dir.write_text('a file where the log directory should be')

    with caplog.at_level(logging.WARNING):
        report = world.gate('Model.bat', log_dir=str(not_a_dir),
                            logger=logging.getLogger('preflight-test'))
    assert report.ok and report.path is None
    said = [r.getMessage() for r in caplog.records]
    assert any('report could not be written' in m and str(not_a_dir) in m
               for m in said)

    assert world.gate('Model.bat', env={'RS_PREFLIGHT': 'off'},
                      log_dir=str(not_a_dir)).bypassed

    (world.metadata / 'Unwrap.xml').unlink()
    with pytest.raises(pf.PreflightError) as refused:
        world.gate('Model.bat', log_dir=str(not_a_dir))
    assert 'BLOCKED Model.bat' in str(refused.value)
    assert 'Restore the file' in str(refused.value)
    assert refused.value.report.path is None


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

@pytest.fixture
def cli(world, monkeypatch, preflight_on):
    """main() over the scratch world. The registry default is replaced, so
    even the command line never reads the real one."""
    monkeypatch.setattr(pf, 'read_workspace_value',
                        lambda name: world.reader(name))

    def run(*args, world_dirs=True):
        argv = list(args)
        if world_dirs:
            argv += ['--metadata-dir', str(world.metadata),
                     '--install-dir', str(world.install)]
        return pf.main(argv)
    return run


def test_cli_exit_0_on_a_healthy_setup(cli, capsys):
    assert cli('--check') == pf.EXIT_OK
    out = capsys.readouterr().out
    assert 'Result: OK (0 BLOCK' in out and out.isascii()
    assert cli('--gate', '--workflow', 'Model.bat') == pf.EXIT_OK
    assert cli('--fix') == pf.EXIT_OK


def test_cli_json_is_the_report_and_nothing_else(cli, capsys):
    assert cli('--check', '--json', '--workflow', 'Model.bat') == pf.EXIT_OK
    data = json.loads(capsys.readouterr().out)
    assert data['tool'] == 'rs_preflight' and data['operation'] == 'check'
    assert data['workflows'] == ['Model.bat'] and data['exit_code'] == 0
    assert cli('--gate', '--json', '--workflow', 'Model.bat') == pf.EXIT_OK
    assert json.loads(capsys.readouterr().out)['operation'] == 'gate'


def test_cli_auto_fixes_a_scratch_metadata_and_refuse_exits_2(
        cli, world, monkeypatch, capsys):
    """The plan's own acceptance check: one altered key in a scratch
    --metadata-dir is fixed and logged; under refuse it is exit 2."""
    original = drifted(world)
    monkeypatch.setenv('RS_PREFLIGHT_REPAIR', 'refuse')
    assert cli('--gate', '--workflow', 'Model.bat') == pf.EXIT_BLOCKED
    assert cli('--check', '--workflow', 'Model.bat') == pf.EXIT_BLOCKED
    assert (world.metadata / 'Unwrap.xml').read_bytes() == original
    capsys.readouterr()

    monkeypatch.delenv('RS_PREFLIGHT_REPAIR')
    assert cli('--gate', '--workflow', 'Model.bat') == pf.EXIT_OK
    assert '[FIXED] params-xml Unwrap.xml' in capsys.readouterr().out
    assert (world.metadata / 'Unwrap.xml').read_bytes() == UNWRAP.encode()
    assert (world.metadata / 'Unwrap.xml.bak').read_bytes() == original


def test_cli_fix_repairs_whatever_the_policy_says(cli, world, monkeypatch):
    """--fix is the command a refuse-mode BLOCK tells the operator to run;
    it has to do what the message promised - also from a shell that still
    has the bypass set."""
    drifted(world)
    monkeypatch.setenv('RS_PREFLIGHT_REPAIR', 'refuse')
    monkeypatch.setenv('RS_PREFLIGHT', 'off')
    assert cli('--fix') == pf.EXIT_OK
    assert (world.metadata / 'Unwrap.xml').read_bytes() == UNWRAP.encode()


def test_cli_exit_2_when_blocked(cli, world, capsys):
    (world.metadata / 'Unwrap.xml').unlink()
    assert cli('--check') == pf.EXIT_BLOCKED
    assert '[BLOCK  ] params-xml' in capsys.readouterr().out
    assert cli('--gate', '--workflow', 'Model.bat') == pf.EXIT_BLOCKED
    out = capsys.readouterr().out
    assert '[BLOCK] params-xml Unwrap.xml' in out
    assert 'BLOCKED (1 BLOCK' in out


def test_cli_gate_json_when_blocked_still_emits_the_report(cli, world,
                                                           capsys):
    (world.metadata / 'Unwrap.xml').unlink()
    assert cli('--gate', '--json', '--workflow', 'Model.bat') \
        == pf.EXIT_BLOCKED
    data = json.loads(capsys.readouterr().out)
    assert data['blocked'] is True and data['exit_code'] == 2


def test_cli_exit_3_when_realityscan_is_absent(cli, world, capsys):
    (world.install / 'RealityScan.exe').unlink()
    assert cli('--check') == pf.EXIT_ABSENT
    assert 'REALITYSCAN ABSENT' in capsys.readouterr().out
    assert cli('--gate', '--workflow', 'Model.bat') == pf.EXIT_ABSENT


@pytest.mark.parametrize('argv', [
    [], ['--check', '--gate'], ['--check', '--frobnicate'],
    ['--check', '--mode', 'restart'], ['--json'],
    ['--pins', '--mode', 'warm']])
def test_cli_exit_4_on_a_usage_error(cli, argv, capsys):
    """argparse's own exit code for a bad command line is 2, which here
    means BLOCKED; a typo must not read as a verdict."""
    assert cli(*argv, world_dirs=False) == pf.EXIT_USAGE
    assert 'ERROR:' in capsys.readouterr().err


def test_cli_exit_4_on_an_unknown_repair_policy(cli, monkeypatch, capsys):
    monkeypatch.setenv('RS_PREFLIGHT_REPAIR', 'sometimes')
    assert cli('--check') == pf.EXIT_USAGE
    assert cli('--gate', '--workflow', 'Model.bat') == pf.EXIT_USAGE
    assert 'is not a repair policy' in capsys.readouterr().err


def test_cli_gate_takes_its_workflow_and_mode_from_the_bat_environment(
        cli, world, monkeypatch, capsys):
    """SetVariables.bat calls `--gate` and nothing else; the script that
    sourced it has set RS_WORKFLOW and RS_PREFLIGHT_MODE."""
    monkeypatch.setenv('RS_WORKFLOW', 'Model.bat')
    monkeypatch.setenv('RS_PREFLIGHT_MODE', 'attach')
    assert cli('--gate', '--json') == pf.EXIT_OK
    data = json.loads(capsys.readouterr().out)
    assert data['workflows'] == ['Model.bat'] and data['mode'] == 'attach'
    monkeypatch.delenv('RS_WORKFLOW')
    assert cli('--gate', '--json') == pf.EXIT_OK
    assert json.loads(capsys.readouterr().out)['scope'] == 'base'


def test_cli_off_is_honoured_by_gate_only(cli, world, monkeypatch, capsys):
    (world.metadata / 'Unwrap.xml').unlink()
    monkeypatch.setenv('RS_PREFLIGHT', 'off')
    assert cli('--gate', '--workflow', 'Model.bat') == pf.EXIT_OK
    assert 'PREFLIGHT BYPASSED' in capsys.readouterr().out
    assert cli('--check', '--workflow', 'Model.bat') == pf.EXIT_BLOCKED


def test_cli_pins_prints_what_the_launcher_applies(cli, monkeypatch,
                                                   capsys):
    assert cli('--pins', '--mode', 'reuse') == pf.EXIT_OK
    assert capsys.readouterr().out.split() == [
        'appAutoSaveMode=false', 'appQuitOnError=false',
        'appProcessActionTime=0', 'appProcessAction=ExecuteProgram',
        'appIncSubdirs=true']
    monkeypatch.setenv('RS_PREFLIGHT_REPAIR', 'hybrid')
    assert cli('--pins', '--mode', 'reuse') == pf.EXIT_OK
    assert capsys.readouterr().out == ''
    assert cli('--pins') == pf.EXIT_OK
    assert len(capsys.readouterr().out.split()) == 5


def test_cli_check_writes_a_report_only_when_given_a_log_dir(cli, world):
    logs = world.root / 'logs'
    assert cli('--check', '--log-dir', str(logs)) == pf.EXIT_OK
    assert len(list(logs.glob('rs_preflight_*.json'))) == 1


def test_cli_an_unwritable_log_dir_keeps_the_exit_code_contract(
        cli, world, capsys):
    """0 / 2 / 3 / 4, never a traceback and exit 1. The gate's verdict
    stands; --check, whose only other job was that file, says it could
    not do it."""
    not_a_dir = world.root / 'logs'
    not_a_dir.write_text('a file where the log directory should be')

    assert cli('--gate', '--workflow', 'Model.bat', '--log-dir',
               str(not_a_dir)) == pf.EXIT_OK
    assert 'report could not be written' in capsys.readouterr().out

    assert cli('--check', '--log-dir', str(not_a_dir)) == pf.EXIT_USAGE
    captured = capsys.readouterr()
    assert 'Result: OK' in captured.out
    assert 'ERROR: --log-dir' in captured.err

    (world.metadata / 'Unwrap.xml').unlink()
    assert cli('--check', '--log-dir', str(not_a_dir)) == pf.EXIT_BLOCKED
    assert cli('--gate', '--workflow', 'Model.bat', '--log-dir',
               str(not_a_dir)) == pf.EXIT_BLOCKED


def test_cli_fix_is_not_excused_by_a_handshake_left_in_the_shell(
        cli, world, monkeypatch):
    """--fix is what a BLOCK tells the operator to run. With a launcher's
    RS_PREFLIGHT_DONE still valid in that shell, a gate is excused - and
    --fix would have printed 'already done' and repaired nothing."""
    original = drifted(world)
    nonce = 'ef' * 16
    tokens = world.root / 'handshake'
    tokens.mkdir(exist_ok=True)
    (tokens / f'{nonce}.json').write_text(json.dumps(
        {'workflow': 'Model.bat', 'pid': os.getpid(), 'nonce': nonce}))
    monkeypatch.setenv('RS_PREFLIGHT_DONE',
                       f'Model.bat:{os.getpid()}:{nonce}')

    assert cli('--gate', '--workflow', 'Model.bat') == pf.EXIT_OK
    assert (world.metadata / 'Unwrap.xml').read_bytes() == original, (
        'the handshake is valid: the gate was excused')

    assert cli('--fix', '--workflow', 'Model.bat') == pf.EXIT_OK
    assert (world.metadata / 'Unwrap.xml').read_bytes() == UNWRAP.encode()


def test_cli_verify_export_delegates_to_the_oracle(cli, tmp_path,
                                                   monkeypatch, capsys):
    seen = []

    def oracle_main(argv):
        seen.append(list(argv))
        return 2
    fake = types.ModuleType('modules.export_oracle')
    fake.main = oracle_main
    monkeypatch.setitem(sys.modules, 'modules.export_oracle', fake)
    monkeypatch.setattr(sys.modules['modules'], 'export_oracle', fake,
                        raising=False)
    exports = tmp_path / 'exports'
    exports.mkdir()

    assert cli('--verify-export', str(exports), '--json', '--crs',
               'epsg:32653', world_dirs=False) == 2
    assert seen == [[str(exports), '--json', '--crs', 'epsg:32653']]

    assert cli('--verify-export', str(tmp_path / 'nope'),
               world_dirs=False) == pf.EXIT_USAGE
    assert 'is not a directory' in capsys.readouterr().err

    del fake.main
    assert cli('--verify-export', str(exports), world_dirs=False) \
        == pf.EXIT_USAGE
    assert 'could not be loaded' in capsys.readouterr().err


def test_the_module_runs_with_dash_m_and_imports_only_the_stdlib():
    """Hand-run .bat files call it with whatever python is on PATH. An
    import that needs a package - or that drags the launcher in - would
    turn every hand-run script into an ImportError."""
    env = {k: v for k, v in os.environ.items() if k != 'RS_PREFLIGHT'}
    usage = subprocess.run([sys.executable, '-m', 'modules.rs_preflight'],
                           cwd=REPO, env=env, capture_output=True, text=True)
    assert usage.returncode == pf.EXIT_USAGE, usage.stderr
    assert 'ERROR:' in usage.stderr

    probe = ('import sys, modules.rs_preflight; print(sorted(m for m in '
             'sys.modules if m.split(".")[0] in ("modules", "module_base", '
             '"wildscan") or m.split(".")[0] not in '
             'sys.stdlib_module_names and not m.startswith("_")))')
    loaded = subprocess.run([sys.executable, '-c', probe], cwd=REPO, env=env,
                            capture_output=True, text=True)
    assert loaded.returncode == 0, loaded.stderr
    assert loaded.stdout.strip() == "['modules', 'modules.rs_preflight']"


# ---------------------------------------------------------------------------
# The repository's own data (read on purpose)
# ---------------------------------------------------------------------------

def test_smoke_repo_metadata_reports_no_block(tmp_path):
    """The repo's real Metadata, manifest and install-xml copies against a
    SYNTHETIC install, registry and environment: nothing may block, now
    that export profiles block, and nothing is even repairable - every
    file holds the values its manifest row pins, in both export frames.

    It used to run check('all') against this machine's registry, its
    Program Files install and os.environ, so the suite's verdict depended
    on the box and the shell: RS_ALIGN_PARAMS pointing at a missing file,
    or a hand-merged install with no .bak, failed an unchanged tree - and
    CONTRIBUTING.md reads any non-baseline result as a broken tree. The
    real-machine look is `python -m modules.rs_preflight --check`."""
    install = tmp_path / 'install'
    install.mkdir()
    (install / 'RealityScan.exe').write_bytes(b'')
    for name, repo_copy in ff.MANAGED_FILES:
        shutil.copyfile(repo_copy, install / name)
    pf.clear_cache()
    report = pf.check('all', install_dir=str(install),
                      registry_reader=registry(), env={})
    frames = {frame: pf.check(['ExportDeliverables.bat', 'run_decimate.py'],
                              install_dir=str(install),
                              registry_reader=registry(),
                              env={'RS_ALLOW_UNPINNED_CRS': flag})
              for frame, flag in ((pf.FRAME_GEOREFERENCED, ''),
                                  (pf.FRAME_LOCAL, '1'))}
    pf.clear_cache()

    assert report.metadata_dir == os.path.abspath(pf.METADATA_DIR)
    assert report.install_dir == str(install) and report.params
    assert pf.EXPORT_PROFILE_SEVERITY == pf.BLOCK
    for checked in [report] + list(frames.values()):
        stuck = [f for f in checked.findings
                 if f.severity in (pf.BLOCK, pf.FIXABLE)]
        assert not stuck, '\n'.join(f'[{f.severity}] {f.subject}: '
                                    f'{f.message}' for f in stuck)
        assert not found(checked, 'export-frame')
        assert not found(checked, 'params-drift')
    assert {os.path.basename(p) for p in frames['local'].params} >= {
        'ModelExportParamsLocal_OBJ_Parts.xml',
        'ModelExportParamsObj_Metric.xml'}
    verified = {f.subject: f.message for f in found(report, 'formats', pf.OK)}
    assert set(verified) == {name for name, _ in ff.MANAGED_FILES}, (
        'the shipped flight-log and registration params must each name a '
        'format the repo copies define')
    assert not any(m.startswith('0 format(s)') for m in verified.values())


def test_the_suite_clears_every_variable_the_gate_reads():
    """testing/conftest.py removes the gate's environment variables for
    every test. The list is checked against the module, so an override
    added to WORKFLOWS cannot be forgotten there - and it is checked on
    the environment itself, because a name in a list proves nothing
    about what the fixture does."""
    read = {pf.HANDSHAKE_ENV, pf.REPAIR_ENV, pf.MODE_ENV, pf.WORKFLOW_ENV,
            pf.ALIGN_SCRIPT_ENV, 'RS_EXECUTABLE', pf.LOCAL_FRAME_ENV}
    read |= {variable for row in pf.WORKFLOWS.values()
             for variable, _default in row.overrides}
    with open(os.path.join(REPO, 'testing', 'conftest.py'),
              encoding='utf-8') as handle:
        source = handle.read()
    missing = sorted(name for name in read if f"'{name}'" not in source)
    assert not missing, f'conftest.py does not clear {missing}'
    assert not sorted(name for name in read if name in os.environ)
    assert os.environ['RS_PREFLIGHT'] == 'off'


def test_smoke_repo_pins_file_holds_exactly_the_five_pins():
    assert pf.read_pins() == {
        'appAutoSaveMode': 'false', 'appQuitOnError': 'false',
        'appProcessActionTime': '0', 'appProcessAction': 'ExecuteProgram',
        'appIncSubdirs': 'true'}
    with open(os.path.join(pf.METADATA_DIR, pf.PINS_NAME), 'rb') as handle:
        raw = handle.read()
    comment = raw[raw.index(b'<!--'):raw.index(b'-->')]
    assert b'"' not in comment, 'the .bat side splits this file on quotes'
    assert b'appProcessExecCmd is DELIBERATELY ABSENT' in comment


def test_smoke_repo_manifest_and_universes_are_consistent():
    """Every manifest row names a preset that exists; every universe that
    is present parses; and no row pins a key its own universe lacks."""
    rows = pf.load_manifest()
    assert rows, 'the manifest has no rows'
    reference = pf.reference_dir()
    present = {n for n in os.listdir(reference) if n != pf.MANIFEST_NAME}
    assert {'export_OBJ.xml', 'unwrap_AdaptiveTexelSize.xml',
            'texture_AdaptiveTexelSize.xml', 'simplify_Relative.xml'} \
        <= present
    for name in present:
        assert ff.read_entries(os.path.join(reference, name)), name
    for rule in rows.values():
        assert os.path.isfile(os.path.join(pf.METADATA_DIR, rule.file)), \
            f'{rule.file} has a manifest row but no file'
        if rule.universe in present:
            universe = ff.read_entries(os.path.join(reference,
                                                    rule.universe))
            for key, _value in rule.require:
                assert key in universe, (rule.file, key)
    in_table = {f.lower() for row in pf.WORKFLOWS.values()
                for f in row.params + row.fallback
                + tuple(twin for _profile, twin in row.local_frame)}
    strict = {r.file.lower() for r in rows.values() if r.rules != 'legacy'}
    # Rows no workflow script reads, each for a reason: the downscale-4
    # texture is passed by hand for the meshes that need it; the 8K
    # simplified unwrap is REFERENCE ONLY - GenerateModel.bat's and the
    # NA167 campaign driver's (_run/model_sweep.py) deliverable unwrap until
    # the 16K one replaced it in both (owner decision 2026-10-02), now only
    # the file the 16K one is derived from (test_export_presets holds the
    # two together). No script or driver passes it; the strict row checks
    # a caller that ever does. (This comment said model_sweep still passed
    # it after that changed - review 2026-10-02.)
    assert strict - in_table <= {
        'texturing_adaptivetexel_8k_downscale4.xml',
        'unwrapping_simplified_adaptivetexel_8k.xml'}
    # ... and the reason given for the reference-only row is the one the
    # manifest gives, not a driver that would make it more than that.
    with open(os.path.join(reference, pf.MANIFEST_NAME),
              encoding='ascii') as handle:
        manifest = ' '.join(handle.read().split())
    eight = manifest.index('file="Unwrapping_Simplified_AdaptiveTexel_8k.xml"')
    said = manifest[manifest.rindex('<!--', 0, eight):eight]
    assert 'REFERENCE ONLY' in said and 'passes it' in said
    assert 'model_sweep.py) passes it' not in said
    # Every export profile a row reads - deliverable or local twin - has a
    # manifest row with its frame: one without would never have its
    # coordinate type checked (the NA167 failure).
    exports = {f.lower() for f in in_table
               if f.lower().startswith('modelexportparams')}
    ruled = {r.file.lower() for r in rows.values()
             if r.rules == 'export' or r.panel == 'export'}
    assert exports <= ruled, exports - ruled
