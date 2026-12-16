"""The flight-log FORMAT must be registered where RealityScan looks.

Every test here traces to one incident: the custom format GUID named by
FlightLogParams.xml was absent from the RealityScan INSTALL's
flightlogs.xml, so the import fell back to a stock parser and silently
dropped the trailing columns. It was found once, hand-patched, and lost
again on the next app update. A silent drop cannot be detected after the
fact, so it is asserted before the import.
"""

import contextlib
import logging
import ntpath
import os
import subprocess
import sys
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import flightlog_format as ff       # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
METADATA = os.path.join(REPO, 'modules', 'realityscan_interface',
                        'RS_CLI', 'Metadata')

# A flightlogs.xml uses `&tab;`, which is NOT a predefined XML entity.
_TAB_XML = '''<FlightLogs>
    <format id="{AAAAAAAA-0000-0000-0000-000000000001}" desc="t" reader="RealityScan.Import.CSVFlightLog">
        <parser allowedSeparators=",; &tab;" comment="#" showIgnoreFirstline="true" qualifiers="&quot;optional">
            <Image index="0" format="name.ext"/>
            <X index="1" format="value"/>
            <Y index="2" format="value"/>
            <FocalLength index="3" format="value"/>
        </parser>
    </format>
</FlightLogs>
'''


def _write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding='utf-8')
    return str(p)


def test_parses_files_containing_the_tab_entity(tmp_path):
    """`&tab;` made a strict parser raise. The first draft SWALLOWED that
    and returned an empty set, which reports a correctly installed format
    as missing - the same silent-wrong-answer this module exists to kill."""
    p = _write(tmp_path, 'flightlogs.xml', _TAB_XML)
    assert '{AAAAAAAA-0000-0000-0000-000000000001}' in ff.defined_guids(p)
    assert ff.column_count(p, '{AAAAAAAA-0000-0000-0000-000000000001}') == 4


def test_parse_errors_propagate_rather_than_reading_as_empty(tmp_path):
    p = _write(tmp_path, 'flightlogs.xml', '<FlightLogs><format id=')
    with pytest.raises(Exception):
        ff.defined_guids(p)


def test_missing_format_is_refused_not_warned(tmp_path):
    """The whole point: absent GUID must raise BEFORE any import."""
    logs = _write(tmp_path, 'flightlogs.xml', _TAB_XML)
    params = _write(tmp_path, 'p.xml',
                    '<Configuration><entry key="gpsLogFileFormat" '
                    'value="{BBBBBBBB-0000-0000-0000-000000000002}"/></Configuration>')
    os.makedirs(tmp_path / 'inst', exist_ok=True)
    import shutil
    shutil.copy(logs, tmp_path / 'inst' / 'flightlogs.xml')
    with pytest.raises(ff.FlightLogFormatError, match='NOT defined'):
        ff.assert_format_installed(params, install_dir=str(tmp_path / 'inst'))


def test_guard_self_heals_a_reverted_install(tmp_path):
    """A RealityScan update reverts flightlogs.xml to stock. The guard must
    REPAIR it, not just complain: the previous fix was a hand-run merge with
    a note saying 'verify it survives app updates', and it did not."""
    import shutil
    inst_dir = tmp_path / 'inst'
    os.makedirs(inst_dir, exist_ok=True)
    # Stock: valid file, but WITHOUT any of our formats.
    shutil.copy(_write(tmp_path, 'stock.xml', _TAB_XML),
                inst_dir / 'flightlogs.xml')
    params = os.path.join(METADATA, 'FlightLogParams.xml')
    guid = ff.configured_guid(params)
    assert guid.upper() not in ff.defined_guids(str(inst_dir / 'flightlogs.xml'))

    ff.assert_format_installed(params, install_dir=str(inst_dir))

    after = ff.defined_guids(str(inst_dir / 'flightlogs.xml'))
    assert guid.upper() in after, 'guard must install the missing format'
    assert ff.column_count(str(inst_dir / 'flightlogs.xml'), guid) == 14


def test_present_format_passes(tmp_path):
    logs = _write(tmp_path, 'flightlogs.xml', _TAB_XML)
    params = _write(tmp_path, 'p.xml',
                    '<Configuration><entry key="gpsLogFileFormat" '
                    'value="{AAAAAAAA-0000-0000-0000-000000000001}"/></Configuration>')
    os.makedirs(tmp_path / 'inst', exist_ok=True)
    import shutil
    shutil.copy(logs, tmp_path / 'inst' / 'flightlogs.xml')
    guid = ff.assert_format_installed(params, install_dir=str(tmp_path / 'inst'))
    assert guid == '{AAAAAAAA-0000-0000-0000-000000000001}'


def test_shipped_params_name_a_14_column_format():
    """FlightLogParams must name the format the writer actually emits.
    A 13-column log read by a 14-column parser (or the reverse) is exactly
    the mismatch that loses columns without erroring."""
    for name in ('FlightLogParams.xml', 'FlightLogParamsLocal.xml'):
        guid = ff.configured_guid(os.path.join(METADATA, name))
        assert guid, f'{name} names no gpsLogFileFormat'
        assert ff.column_count(ff.REPO_FLIGHTLOGS, guid) == 14, name


def test_repo_format_defines_focal_length():
    """FocalLength is the ONLY route this prior has to RealityScan: no CLI
    command sets focal, the WCA units carry no EXIF focal tag, and sidecars
    are forbidden."""
    with open(ff.REPO_FLIGHTLOGS, encoding='utf-8') as fh:
        text = fh.read()
    guid = ff.configured_guid(os.path.join(METADATA, 'FlightLogParams.xml'))
    block = text[text.index(guid):]
    block = block[:block.index('</format>')]
    assert '<FocalLength index="13"' in block


def test_installing_is_idempotent_and_additive(tmp_path):
    """Re-running --install must not duplicate or rewrite stock formats."""
    import shutil
    inst_dir = tmp_path / 'inst'
    os.makedirs(inst_dir, exist_ok=True)
    stock = _write(tmp_path, 'stock.xml', _TAB_XML)
    shutil.copy(stock, inst_dir / 'flightlogs.xml')
    before = ff.defined_guids(str(inst_dir / 'flightlogs.xml'))

    n1, _ = ff.install_repo_formats(install_dir=str(inst_dir))
    after1 = ff.defined_guids(str(inst_dir / 'flightlogs.xml'))
    n2, _ = ff.install_repo_formats(install_dir=str(inst_dir))
    after2 = ff.defined_guids(str(inst_dir / 'flightlogs.xml'))

    assert n1 > 0 and n2 == 0, 'second install should add nothing'
    assert after1 == after2
    assert before <= after1, 'stock formats must survive'


# ---------------------------------------------------------------------------
# Settings preflight (2026-10-02): the checks grew a read-only mode, a
# params reader that refuses ambiguity, and a repair for a STALE copy of one
# of our own formats. Everything below fakes the install in tmp_path; the
# real one under Program Files is never opened for writing by a test.
# ---------------------------------------------------------------------------

_STOCK = '{AAAAAAAA-0000-0000-0000-000000000001}'      # also in the "repo" copy
_STOCK_ONLY = '{DDDDDDDD-0000-0000-0000-000000000004}'  # RealityScan's alone
_OURS = '{CCCCCCCC-0000-0000-0000-000000000003}'
_OLD_COLUMNS = ('Image', 'X', 'Y')
_NEW_COLUMNS = ('Image', 'X', 'Y', 'YawAccuracy')


def _fmt(guid, columns, desc='t', eol='\n'):
    lines = ['    <format id="%s" desc="%s" reader="RealityScan.Import.CSVFlightLog">'
             % (guid, desc),
             '        <parser allowedSeparators=",; &tab;" comment="#" '
             'qualifiers="&quot;optional">']
    lines += ['            <%s index="%d" format="value"/>' % (name, i)
              for i, name in enumerate(columns)]
    lines += ['        </parser>', '    </format>']
    return eol.join(lines)


def _doc(blocks, eol='\n'):
    return ('<FlightLogs>' + eol + eol + (eol + eol).join(blocks)
            + eol + eol + '</FlightLogs>' + eol)


def _columns(path, guid):
    for fmt in ff._parse(str(path)).findall('format'):
        if fmt.get('id').upper() == guid.upper():
            return tuple(c.tag for c in fmt.find('parser'))
    return None


def _rig(tmp_path, monkeypatch, installed_ours=_OLD_COLUMNS, bak=True,
         eol='\r\n', bom=b''):
    """A synthetic repo copy and an install directory, wired into the module.

    The install is CRLF like a stock RealityScan file and holds two stock
    formats; `installed_ours` adds a copy of OUR format with those columns
    (None leaves it out). `bak` writes the pristine .bak an earlier run of
    this module would have left: the stock file, without our format.
    """
    repo = tmp_path / 'repo_flightlogs.xml'
    # The repo mirrors one stock format under a DIFFERENT label, exactly as
    # the real copy does for the six stock GUIDs it shares with 2.2.
    repo.write_bytes(_doc([_fmt(_STOCK, _OLD_COLUMNS, desc='Name, X, Y (prose)'),
                           _fmt(_OURS, _NEW_COLUMNS, desc='ours')]).encode())
    monkeypatch.setattr(ff, 'MANAGED_FILES', (('flightlogs.xml', str(repo)),))

    inst_dir = tmp_path / 'inst'
    inst_dir.mkdir()
    stock = [_fmt(_STOCK, _OLD_COLUMNS, desc='Image X Y', eol=eol),
             _fmt(_STOCK_ONLY, ('Image', 'Altitude'), desc='Image Alt', eol=eol)]
    stale = (_fmt(_OURS, installed_ours, desc='ours (old)', eol=eol)
             if installed_ours else None)
    blocks = [stock[0]] + ([stale] if stale else []) + [stock[1]]
    inst = inst_dir / 'flightlogs.xml'
    inst.write_bytes(bom + _doc(blocks, eol).encode())
    if bak:
        (inst_dir / 'flightlogs.xml.bak').write_bytes(
            bom + _doc(stock, eol).encode())

    params = tmp_path / 'params.xml'
    params.write_text('<Configuration><entry key="gpsLogFileFormat" value="%s"/>'
                      '</Configuration>' % _OURS, encoding='utf-8')
    return types.SimpleNamespace(
        repo=str(repo), inst_dir=str(inst_dir), inst=inst,
        bak=inst_dir / 'flightlogs.xml.bak', params=str(params),
        # The element itself, without its leading indent: the indent in
        # front of a replaced block is the install file's and stays.
        stale=stale.lstrip(' ').encode() if stale else None,
        fresh=_fmt(_OURS, _NEW_COLUMNS, desc='ours', eol=eol).lstrip(' ').encode())


def _listing(inst_dir):
    return sorted(os.listdir(inst_dir))


# -- INSTALL_DIRS ----------------------------------------------------------

def test_install_dirs_are_derived_from_the_launcher_candidates():
    """Two hardcoded lists drifted: this one knew a single directory out of
    the five RealityScanCLI boots from, and two that hold no candidate exe.
    A directory the launcher cannot boot from is one whose flightlogs.xml
    the running RealityScan never reads."""
    from modules.realityscan_interface import realityscan_cli
    candidates = realityscan_cli.EXECUTABLE_CANDIDATES
    assert ff.INSTALL_DIRS == tuple(dict.fromkeys(
        ntpath.dirname(exe) for exe in candidates))
    assert ff.INSTALL_DIRS[0] == ntpath.dirname(candidates[0]), 'newest first'
    for d in ff.INSTALL_DIRS:
        assert ntpath.join(d, 'RealityScan.exe') in candidates
    assert not any('RealityCapture' in d for d in ff.INSTALL_DIRS)


def test_install_dirs_keep_order_and_drop_duplicates():
    dirs = ff._install_dirs([r'C:\b\RealityScan.exe', r'C:\a\RealityScan.exe',
                             r'C:\B\other.exe', r'C:\a\RealityScan.exe'])
    assert dirs == (r'C:\b', r'C:\a')


def test_an_empty_install_dir_is_refused_not_read_as_the_default(
        tmp_path, monkeypatch):
    """os.path.dirname('RealityScan.exe') is '', and so is
    `--install-dir "%UNSET%"` from a .bat. Treated as "not given", it made
    the guard verify - and repair - the default install instead of the one
    the caller had named."""
    rig = _rig(tmp_path, monkeypatch)
    monkeypatch.setattr(ff, 'INSTALL_DIRS', (rig.inst_dir,))
    before = rig.inst.read_bytes()
    assert ff.installed_path('flightlogs.xml') == str(rig.inst)

    for nowhere in ('', '  ', os.path.dirname('RealityScan.exe')):
        with pytest.raises(ff.FlightLogFormatError, match='empty string'):
            ff.installed_path('flightlogs.xml', nowhere)
        with pytest.raises(ff.FlightLogFormatError, match='empty string'):
            ff.assert_format_installed(rig.params, install_dir=nowhere)
        with pytest.raises(ff.FlightLogFormatError, match='empty string'):
            ff.missing_formats('flightlogs.xml', install_dir=nowhere)
    assert ff.main(['--install', '--install-dir', '']) == 1
    assert rig.inst.read_bytes() == before, 'the default install was repaired'


# -- read_entries ----------------------------------------------------------

def test_read_entries_keeps_file_order_and_reads_both_value_forms(tmp_path):
    """RealityScan's own settings export writes appProcessExecCmd as a
    <value> CHILD and everything else as an attribute; a reader that only
    knows the attribute reports the hook as unset."""
    p = _write(tmp_path, 's.xml',
               '<Configuration id="{96BADAB2-151E-4398-86C1-4218BA7F9726}">\n'
               '  <entry key="appAutoSaveMode" value="false"/>\n'
               '  <entry key="appProcessExecCmd">\n'
               '    <value>wscript.exe //B "C:\\x\\Hook.vbs" $(processResult)</value>\n'
               '  </entry>\n'
               '  <entry key="ssACLRw" value=""/>\n'
               '</Configuration>\n')
    assert list(ff.read_entries(p).items()) == [
        ('appAutoSaveMode', 'false'),
        ('appProcessExecCmd', 'wscript.exe //B "C:\\x\\Hook.vbs" $(processResult)'),
        ('ssACLRw', ''),
    ]


def test_read_entries_tolerates_the_bom_and_the_tab_entity(tmp_path):
    p = tmp_path / 'bom.xml'
    p.write_bytes(b'\xef\xbb\xbf<Configuration>'
                  b'<entry key="sep" value="a&tab;b"/></Configuration>')
    assert ff.read_entries(str(p)) == {'sep': 'a\tb'}


def test_a_key_named_twice_raises_instead_of_last_one_wins(tmp_path):
    """configured_guid() returned the FIRST match and never looked for a
    second, so a stale line above a corrected one decided the answer."""
    p = _write(tmp_path, 'dup.xml',
               '<Configuration>'
               '<entry key="gpsLogFileFormat" value="%s"/>'
               '<entry key="other" value="1"/>'
               '<entry key="gpsLogFileFormat" value="%s"/>'
               '</Configuration>' % (_STOCK, _OURS))
    with pytest.raises(ff.ParamsXmlError, match='gpsLogFileFormat.*more than once'):
        ff.read_entries(p)
    with pytest.raises(ff.FlightLogFormatError, match='more than once'):
        ff.configured_guid(p)
    os.makedirs(tmp_path / 'inst')
    with pytest.raises(ff.FlightLogFormatError, match='more than once'):
        ff.assert_format_installed(p, install_dir=str(tmp_path / 'inst'))


def test_key_spellings_are_not_folded(tmp_path):
    """RealityScan.exe holds mvsDecimationFactor AND MvsDecimationFactor as
    separate strings; whether its parser folds case is untested, so two
    spellings are two keys here - not a duplicate, and not one value."""
    p = _write(tmp_path, 'case.xml',
               '<Configuration><entry key="mvsDecimationFactor" value="1"/>'
               '<entry key="MvsDecimationFactor" value="2"/></Configuration>')
    assert ff.read_entries(p) == {'mvsDecimationFactor': '1',
                                  'MvsDecimationFactor': '2'}


def test_read_entries_parse_error_names_the_file(tmp_path):
    p = _write(tmp_path, 'broken.xml', '<Configuration><entry key="a" value=')
    with pytest.raises(ff.ParamsXmlError, match='broken.xml is not well-formed'):
        ff.read_entries(p)


@pytest.mark.parametrize('entry, complaint', [
    ('<entry value="1"/>', 'has no key'),
    ('<entry key="k"/>', 'neither a value attribute'),
    ('<entry key="k" value="1"><value>2</value></entry>', 'BOTH a value attribute'),
])
def test_read_entries_refuses_an_entry_that_says_less_than_it_seems(
        tmp_path, entry, complaint):
    p = _write(tmp_path, 'odd.xml', '<Configuration>%s</Configuration>' % entry)
    with pytest.raises(ff.ParamsXmlError, match=complaint):
        ff.read_entries(p)


@pytest.mark.parametrize('text, complaint', [
    ('<html><body>404</body></html>', '<body>'),
    ('<Root><Configuration><entry key="a" value="1"/></Configuration></Root>',
     '<Configuration>'),
    ('<Configuration><Entry key="a" value="1"/></Configuration>', '<Entry>'),
    ('<Configuration><entry key="a" value="1"/><note/></Configuration>',
     '<note>'),
    ('<Configuration><entry key="a" value="1"><entry key="b" value="2"/>'
     '</entry></Configuration>', 'nested inside another'),
])
def test_read_entries_refuses_rows_it_would_otherwise_skip(
        tmp_path, text, complaint):
    """Well-formed xml that is not a root of <entry> rows read as {} - or
    as fewer keys than the file shows - and every caller that found no key
    reported nothing wrong: an html error page saved under the params
    name, a GUI export inside a wrapper element, an <Entry>."""
    p = _write(tmp_path, 'odd.xml', text)
    with pytest.raises(ff.ParamsXmlError, match=complaint):
        ff.read_entries(p)
    with pytest.raises(ff.FlightLogFormatError, match=complaint):
        ff.configured_guid(p)


def test_read_entries_of_a_file_that_sets_nothing_is_empty(tmp_path):
    """Well-formed and empty is an answer, not an error: the caller
    decides what an empty params file means for it (the preflight
    blocks; the align guard reports 'names no gpsLogFileFormat')."""
    for text in ('<Configuration/>', '<Configuration>\n  <!-- none -->\n'
                                     '</Configuration>\n'):
        assert ff.read_entries(_write(tmp_path, 'none.xml', text)) == {}


def test_configured_guid_reads_the_value_child_form(tmp_path):
    p = _write(tmp_path, 'child.xml',
               '<Configuration><entry key="calexFileFormatId"><value> %s '
               '</value></entry></Configuration>' % _OURS.lower())
    assert ff.configured_guid(p, ff.CALIBRATION_EXPORT_FORMAT_KEY) == _OURS
    assert ff.configured_guid(p) is None


# -- missing_formats / mismatched_formats: pure reads -----------------------

def test_missing_formats_is_a_pure_read(tmp_path, monkeypatch):
    rig = _rig(tmp_path, monkeypatch, installed_ours=None, bak=False)
    before = rig.inst.read_bytes()
    assert ff.missing_formats('flightlogs.xml', install_dir=rig.inst_dir) == [_OURS]
    assert ff.missing_formats('flightlogs.xml', [_STOCK.lower()],
                              install_dir=rig.inst_dir) == []
    assert rig.inst.read_bytes() == before
    assert _listing(rig.inst_dir) == ['flightlogs.xml'], 'no .bak, no temp file'


def test_missing_formats_reports_an_id_no_copy_defines(tmp_path, monkeypatch):
    """A params file can name a GUID neither copy defines. Dropping it from
    the answer because "the repo does not define it" would report nothing
    missing for a format RealityScan cannot resolve."""
    rig = _rig(tmp_path, monkeypatch)
    nowhere = '{EEEEEEEE-0000-0000-0000-000000000005}'
    assert ff.missing_formats('flightlogs.xml', [_OURS, nowhere],
                              install_dir=rig.inst_dir) == [nowhere]


def test_missing_formats_refuses_to_answer_without_an_install(tmp_path, monkeypatch):
    rig = _rig(tmp_path, monkeypatch)
    empty = tmp_path / 'empty'
    empty.mkdir()
    with pytest.raises(ff.FlightLogFormatError, match='Could not find'):
        ff.missing_formats('flightlogs.xml', install_dir=str(empty))
    with pytest.raises(ff.FlightLogFormatError, match='not an install xml'):
        ff.missing_formats('sensorsdb.xml', install_dir=rig.inst_dir)


def test_a_label_only_difference_is_not_a_mismatch(tmp_path, monkeypatch):
    """Stock 2.2 and the repo's mirror of the same stock GUIDs differ in
    `desc` on every shared format while parsing identical columns. Counting
    the label would flag all of them on a perfectly good install."""
    rig = _rig(tmp_path, monkeypatch, installed_ours=_NEW_COLUMNS)
    assert ff.mismatched_formats('flightlogs.xml', install_dir=rig.inst_dir) == []


def test_mismatched_formats_is_a_pure_read(tmp_path, monkeypatch):
    rig = _rig(tmp_path, monkeypatch)
    before = rig.inst.read_bytes()
    assert ff.mismatched_formats('flightlogs.xml', install_dir=rig.inst_dir) == [_OURS]
    assert ff.custom_guids('flightlogs.xml', install_dir=rig.inst_dir) == [_OURS]
    assert ff.stock_guids('flightlogs.xml', install_dir=rig.inst_dir) == {
        _STOCK, _STOCK_ONLY}
    assert rig.inst.read_bytes() == before


# -- repair=False -----------------------------------------------------------

def test_repair_false_refuses_a_missing_format_without_writing(tmp_path, monkeypatch):
    rig = _rig(tmp_path, monkeypatch, installed_ours=None, bak=False)
    before = rig.inst.read_bytes()
    with pytest.raises(ff.FlightLogFormatError) as err:
        ff.assert_format_installed(rig.params, install_dir=rig.inst_dir,
                                   repair=False)
    message = str(err.value)
    assert 'NOT defined' in message
    assert ff.repair_command(rig.inst_dir) in message, 'the exact command, not a hint'
    assert rig.inst.read_bytes() == before
    assert _listing(rig.inst_dir) == ['flightlogs.xml']


def test_repair_false_refuses_a_stale_layout_without_writing(tmp_path, monkeypatch):
    rig = _rig(tmp_path, monkeypatch)
    before = rig.inst.read_bytes()
    with pytest.raises(ff.FlightLogFormatError, match='DIFFERENT layout') as err:
        ff.assert_format_installed(rig.params, install_dir=rig.inst_dir,
                                   repair=False)
    assert ff.repair_command(rig.inst_dir) in str(err.value)
    assert rig.inst.read_bytes() == before


def test_repair_false_on_the_calibration_guard(tmp_path):
    inst_dir = tmp_path / 'inst'
    inst_dir.mkdir()
    stock = b'<CalibrationExport>\r\n</CalibrationExport>\r\n'
    (inst_dir / 'calibration.xml').write_bytes(stock)
    params = os.path.join(METADATA, 'RegistrationExportParams.xml')
    with pytest.raises(ff.FlightLogFormatError) as err:
        ff.assert_calibration_format_installed(
            params, install_dir=str(inst_dir), repair=False)
    assert ff.repair_command(str(inst_dir)) in str(err.value)
    assert (inst_dir / 'calibration.xml').read_bytes() == stock
    assert _listing(inst_dir) == ['calibration.xml']

    # ...and the default still repairs.
    ff.assert_calibration_format_installed(params, install_dir=str(inst_dir))
    assert ff.missing_formats('calibration.xml', install_dir=str(inst_dir)) == []


# -- the column-mismatch repair ---------------------------------------------

def test_a_stale_copy_of_our_format_is_replaced_and_nothing_else_changes(
        tmp_path, monkeypatch, caplog):
    """The install still carries an EARLIER layout of our format under the
    same GUID. The GUID resolves, so the absent-format guard passes, and
    RealityScan parses by the old columns with exit code 0. Only that one
    block may change: the rest is a stock file under Program Files."""
    rig = _rig(tmp_path, monkeypatch, bom=b'\xef\xbb\xbf')
    before = rig.inst.read_bytes()
    pristine = rig.bak.read_bytes()
    assert before.count(rig.stale) == 1
    caplog.set_level(logging.INFO)

    guid = ff.assert_format_installed(rig.params, logging.getLogger('t'),
                                      install_dir=rig.inst_dir)

    assert guid == _OURS
    assert rig.inst.read_bytes() == before.replace(rig.stale, rig.fresh), (
        'everything outside the one block must be byte-identical')
    assert _columns(rig.inst, _OURS) == _NEW_COLUMNS
    assert ff.mismatched_formats('flightlogs.xml', install_dir=rig.inst_dir) == []
    assert rig.bak.read_bytes() == pristine
    assert '1 replaced' in caplog.text


def test_a_stock_format_is_never_rewritten(tmp_path, monkeypatch, caplog):
    """The repo copy mirrors stock GUIDs. If a mirror ever disagrees with
    what RealityScan ships, the pristine .bak says whose format it is - and
    it is not ours."""
    rig = _rig(tmp_path, monkeypatch, installed_ours=_NEW_COLUMNS)
    # Make the repo's mirror of the STOCK format disagree on columns.
    with open(rig.repo, 'w', encoding='utf-8', newline='') as fh:
        fh.write(_doc([_fmt(_STOCK, _NEW_COLUMNS), _fmt(_OURS, _NEW_COLUMNS)]))
    before = rig.inst.read_bytes()
    caplog.set_level(logging.INFO)

    assert ff.mismatched_formats('flightlogs.xml', install_dir=rig.inst_dir) == [_STOCK]
    written, _ = ff.install_repo_formats(install_dir=rig.inst_dir,
                                         repo_flightlogs=rig.repo,
                                         logger=logging.getLogger('t'))
    assert written == 0
    assert rig.inst.read_bytes() == before
    assert 'left untouched' in caplog.text

    # A params file naming it is still refused: the pipeline writes the
    # repo's layout and RealityScan would parse by the installed one.
    params = _write(tmp_path, 'stock.xml',
                    '<Configuration><entry key="gpsLogFileFormat" value="%s"/>'
                    '</Configuration>' % _STOCK)
    with pytest.raises(ff.FlightLogFormatError,
                       match='stock format is never rewritten'):
        ff.assert_format_installed(params, install_dir=rig.inst_dir)
    assert rig.inst.read_bytes() == before


def test_without_a_bak_a_stale_block_is_not_proven_ours(tmp_path, monkeypatch):
    """No .bak means this module has never written the file, so the file as
    it stands is the pristine reference. A block hand-merged before any
    backup cannot be told from a stock one: refuse, name the vouching
    command, and replace only when the operator uses it."""
    rig = _rig(tmp_path, monkeypatch, bak=False)
    before = rig.inst.read_bytes()

    with pytest.raises(ff.FlightLogFormatError) as err:
        ff.assert_format_installed(rig.params, install_dir=rig.inst_dir)
    assert ff.repair_command(rig.inst_dir) + ' --replace ' + _OURS in str(err.value)
    assert rig.inst.read_bytes() == before
    assert _listing(rig.inst_dir) == ['flightlogs.xml']

    assert ff.main(['--install', '--install-dir', rig.inst_dir,
                    '--replace', _OURS.lower()]) == 0
    assert _columns(rig.inst, _OURS) == _NEW_COLUMNS
    assert rig.bak.read_bytes() == before, 'the backup is the file as found'
    assert ff.assert_format_installed(rig.params, install_dir=rig.inst_dir) == _OURS


def test_a_vouched_format_stays_ours_after_the_backup_is_made(
        tmp_path, monkeypatch):
    """--replace on an install with no .bak LAUNDERED our format into
    stock: the one-time .bak was then created from the hand-merged file,
    our GUID in it, so stock_guids() listed it for good and custom_guids()
    dropped it. The next time the repo layout changed, nothing replaced
    the stale block. The vouch is now on record beside the .bak."""
    rig = _rig(tmp_path, monkeypatch, bak=False)
    before = rig.inst.read_bytes()
    assert ff.custom_guids('flightlogs.xml', install_dir=rig.inst_dir) == []

    assert ff.main(['--install', '--install-dir', rig.inst_dir,
                    '--replace', _OURS.lower()]) == 0

    assert rig.bak.read_bytes() == before, 'still the file as found'
    assert _OURS in ff.defined_guids(str(rig.bak))
    vouched = rig.inst.with_name('flightlogs.xml.vouched')
    assert [line for line in vouched.read_text(encoding='ascii').splitlines()
            if not line.startswith('#')] == [_OURS]
    assert _listing(rig.inst_dir) == ['flightlogs.xml', 'flightlogs.xml.bak',
                                      'flightlogs.xml.vouched']
    assert ff.stock_guids('flightlogs.xml', install_dir=rig.inst_dir) == {
        _STOCK, _STOCK_ONLY}
    assert ff.custom_guids('flightlogs.xml', install_dir=rig.inst_dir) == [_OURS]

    # The repo layout moves on. No second --replace: it self-heals.
    wider = _NEW_COLUMNS + ('FocalLength',)
    with open(rig.repo, 'w', encoding='utf-8', newline='') as fh:
        fh.write(_doc([_fmt(_STOCK, _OLD_COLUMNS), _fmt(_OURS, wider)]))
    assert ff.mismatched_formats('flightlogs.xml',
                                 install_dir=rig.inst_dir) == [_OURS]
    assert ff.assert_format_installed(rig.params, install_dir=rig.inst_dir) == _OURS
    assert _columns(rig.inst, _OURS) == wider
    assert rig.bak.read_bytes() == before


def test_a_vouch_is_recorded_even_when_the_layout_is_current(
        tmp_path, monkeypatch):
    """The vouch says whose format it is; the layout change that needs it
    comes later."""
    rig = _rig(tmp_path, monkeypatch, installed_ours=_NEW_COLUMNS, bak=False)
    before = rig.inst.read_bytes()
    written, _ = ff.install_repo_formats(install_dir=rig.inst_dir,
                                         repo_flightlogs=rig.repo,
                                         replace=[_OURS, _STOCK_ONLY])
    assert written == 0 and rig.inst.read_bytes() == before
    assert ff.custom_guids('flightlogs.xml', install_dir=rig.inst_dir) == [_OURS]
    assert _STOCK_ONLY in ff.stock_guids('flightlogs.xml',
                                         install_dir=rig.inst_dir), (
        'an id the repo copy does not define cannot be vouched for')


def test_a_damaged_vouch_list_is_refused_not_read_as_empty(tmp_path, monkeypatch):
    rig = _rig(tmp_path, monkeypatch)
    before = rig.inst.read_bytes()
    rig.inst.with_name('flightlogs.xml.vouched').write_text(
        '# vouched\n%s\nnot-an-id\n' % _OURS, encoding='ascii')
    with pytest.raises(ff.FlightLogFormatError, match="line 3 .'not-an-id'."):
        ff.stock_guids('flightlogs.xml', install_dir=rig.inst_dir)
    with pytest.raises(ff.FlightLogFormatError, match='is not a format id'):
        ff.assert_format_installed(rig.params, install_dir=rig.inst_dir)
    assert rig.inst.read_bytes() == before


def test_a_vouch_that_cannot_be_recorded_stops_the_replace(tmp_path, monkeypatch):
    """Recorded BEFORE the install xml is written: a replaced block whose
    provenance the next run cannot see is the laundering again."""
    rig = _rig(tmp_path, monkeypatch, bak=False)
    before = rig.inst.read_bytes()
    monkeypatch.setattr(ff, '_replace_atomically', _refuse(
        PermissionError(13, 'Permission denied', rig.inst_dir)))
    monkeypatch.setattr(ff, '_is_elevated', lambda: False)
    with pytest.raises(ff.FlightLogFormatError,
                       match='Administrator Command Prompt'):
        ff.install_repo_formats(install_dir=rig.inst_dir,
                                repo_flightlogs=rig.repo, replace=[_OURS])
    assert rig.inst.read_bytes() == before
    assert _listing(rig.inst_dir) == ['flightlogs.xml']


def test_bak_is_created_once_and_never_overwritten(tmp_path, monkeypatch):
    """The .bak is what says which formats are RealityScan's own. A second
    backup taken after a splice would launder ours into 'stock'."""
    rig = _rig(tmp_path, monkeypatch, installed_ours=None, bak=False)
    stock = rig.inst.read_bytes()

    ff.assert_format_installed(rig.params, install_dir=rig.inst_dir)
    assert rig.bak.read_bytes() == stock
    assert _columns(rig.inst, _OURS) == _NEW_COLUMNS

    # The repo layout moves on; the install is now stale and gets repaired.
    wider = _NEW_COLUMNS + ('FocalLength',)
    with open(rig.repo, 'w', encoding='utf-8', newline='') as fh:
        fh.write(_doc([_fmt(_OURS, wider)]))
    ff.assert_format_installed(rig.params, install_dir=rig.inst_dir)
    assert _columns(rig.inst, _OURS) == wider
    assert rig.bak.read_bytes() == stock, 'second write must not touch the .bak'
    assert _listing(rig.inst_dir) == ['flightlogs.xml', 'flightlogs.xml.bak']


@pytest.mark.skipif(os.name != 'nt', reason='os.rename refuses an existing '
                    'destination only on Windows')
def test_a_backup_made_by_another_instance_is_not_replaced(tmp_path, monkeypatch):
    """Two instances start together and both see no .bak. The slower one
    has, by then, a spliced install file in front of it: its copy must not
    land on top of the pristine one the faster instance already made."""
    rig = _rig(tmp_path, monkeypatch)
    pristine = rig.bak.read_bytes()
    assert rig.inst.read_bytes() != pristine
    monkeypatch.setattr(ff.os.path, 'exists', lambda path: False)

    assert ff._backup_once(str(rig.inst), rig.inst_dir) == str(rig.bak)

    assert rig.bak.read_bytes() == pristine
    assert _listing(rig.inst_dir) == ['flightlogs.xml', 'flightlogs.xml.bak']


def test_adding_formats_leaves_the_stock_bytes_alone(tmp_path, monkeypatch):
    """The splice used to read and write in text mode, which turned every
    CRLF of the stock file into LF and dropped a BOM: "only the appended
    blocks differ" was false for the whole file."""
    rig = _rig(tmp_path, monkeypatch, installed_ours=None, bak=False,
               bom=b'\xef\xbb\xbf')
    stock = rig.inst.read_bytes()
    close = stock.rindex(b'</FlightLogs>')

    ff.install_repo_formats(install_dir=rig.inst_dir, repo_flightlogs=rig.repo)

    after = rig.inst.read_bytes()
    assert after.startswith(stock[:close])
    assert after.endswith(stock[close:])
    added = after[close:len(after) - len(stock[close:])]
    assert _OURS.encode() in added
    assert b'\n' not in added.replace(b'\r\n', b''), 'added block follows the file'
    assert _STOCK.encode() not in added, 'a format already present is not re-added'


def test_a_duplicated_stale_block_is_refused(tmp_path, monkeypatch):
    rig = _rig(tmp_path, monkeypatch)
    twice = _doc([rig.stale.decode(), rig.stale.decode()], '\r\n').encode()
    rig.inst.write_bytes(twice)
    with pytest.raises(ff.FlightLogFormatError, match='more than once'):
        ff.assert_format_installed(rig.params, install_dir=rig.inst_dir)
    assert rig.inst.read_bytes() == twice


def test_a_splice_that_would_damage_the_file_is_refused(tmp_path, monkeypatch):
    """The block is located by text, and text is not xml: a `</format>`
    inside a comment ends the match early. The result is checked against
    the intended file BEFORE anything is written."""
    rig = _rig(tmp_path, monkeypatch)
    tricky = rig.inst.read_bytes().replace(
        b'<Y index="2" format="value"/>',
        b'<!-- was </format> here --><Y index="2" format="value"/>')
    assert tricky != rig.inst.read_bytes()
    rig.inst.write_bytes(tricky)
    with pytest.raises(ff.FlightLogFormatError, match='NOT written'):
        ff.install_repo_formats(install_dir=rig.inst_dir, repo_flightlogs=rig.repo)
    assert rig.inst.read_bytes() == tricky
    assert _listing(rig.inst_dir) == ['flightlogs.xml', 'flightlogs.xml.bak']


def test_a_well_formed_but_wrong_splice_is_refused(tmp_path, monkeypatch):
    """The other half of the pre-write check. A splice can produce xml
    that parses and is still the wrong file: here the block cutter is
    made to cut RealityScan's own format where ours should be. Nothing
    but the comparison with the intended result stands between that and
    a stock format overwritten under Program Files."""
    rig = _rig(tmp_path, monkeypatch)
    before = rig.inst.read_bytes()
    real_spans = ff._format_spans
    swap = {_OURS: _STOCK_ONLY, _STOCK_ONLY: _OURS}

    def mislabelled(text, path):
        spans = real_spans(text, path)
        if path != str(rig.inst):
            return spans
        return [(swap.get(guid, guid), start, end)
                for guid, start, end in spans]
    monkeypatch.setattr(ff, '_format_spans', mislabelled)

    with pytest.raises(ff.FlightLogFormatError, match='Refusing to write') as err:
        ff.install_repo_formats(install_dir=rig.inst_dir, repo_flightlogs=rig.repo)

    message = str(err.value)
    assert _STOCK_ONLY + ' would change although it is not ours' in message
    assert _OURS + ' does not carry the repo layout' in message
    assert 'the set of format ids' in message
    assert rig.inst.read_bytes() == before
    assert _listing(rig.inst_dir) == ['flightlogs.xml', 'flightlogs.xml.bak']


def test_a_repair_that_leaves_the_layout_stale_is_not_believed(
        tmp_path, monkeypatch):
    """The heal ran without an error. Whether it WORKED is read back from
    the install file, not taken from the fact that nothing was raised."""
    rig = _rig(tmp_path, monkeypatch)
    monkeypatch.setattr(ff, 'install_repo_formats',
                        lambda **kwargs: (0, str(rig.inst)))
    with pytest.raises(ff.FlightLogFormatError,
                       match='Auto-repair ran and the layout STILL differs'):
        ff.assert_format_installed(rig.params, install_dir=rig.inst_dir)


def test_a_repair_that_does_not_provide_the_format_is_not_believed(
        tmp_path, monkeypatch):
    rig = _rig(tmp_path, monkeypatch, installed_ours=None)
    monkeypatch.setattr(ff, 'install_repo_formats',
                        lambda **kwargs: (0, str(rig.inst)))
    with pytest.raises(ff.FlightLogFormatError,
                       match='added 0 format.s. without providing it'):
        ff.assert_format_installed(rig.params, install_dir=rig.inst_dir)

    inst_dir = tmp_path / 'cal'
    inst_dir.mkdir()
    (inst_dir / 'calibration.xml').write_bytes(
        b'<CalibrationExport>\r\n</CalibrationExport>\r\n')
    monkeypatch.setattr(ff, 'MANAGED_FILES',
                        (('calibration.xml', ff.REPO_CALIBRATION),))
    monkeypatch.setattr(ff, 'install_all_managed', lambda **kwargs: {})
    params = os.path.join(METADATA, 'RegistrationExportParams.xml')
    with pytest.raises(ff.FlightLogFormatError,
                       match='auto-install did not provide it'):
        ff.assert_calibration_format_installed(params,
                                               install_dir=str(inst_dir))


def test_an_install_xml_that_is_not_utf8_is_refused_not_guessed_at(
        tmp_path, monkeypatch):
    """Decoded with replacement characters the file would parse, be
    spliced, and be written back with every non-ASCII byte of the stock
    file destroyed."""
    rig = _rig(tmp_path, monkeypatch)
    latin = rig.inst.read_bytes().replace(b'desc="Image X Y"',
                                          b'desc="Image X Y caf\xe9"')
    assert latin != rig.inst.read_bytes()
    rig.inst.write_bytes(latin)
    with pytest.raises(ff.FlightLogFormatError, match='is not UTF-8'):
        ff.defined_guids(str(rig.inst))
    with pytest.raises(ff.FlightLogFormatError, match='is not UTF-8'):
        ff.assert_format_installed(rig.params, install_dir=rig.inst_dir)
    assert rig.inst.read_bytes() == latin


def test_a_repo_copy_that_defines_an_id_twice_is_refused(tmp_path, monkeypatch):
    """Two layouts under one id: there is no single layout to install or
    to compare with, and picking one silently decides which is checked."""
    rig = _rig(tmp_path, monkeypatch)
    before = rig.inst.read_bytes()
    with open(rig.repo, 'w', encoding='utf-8', newline='') as fh:
        fh.write(_doc([_fmt(_OURS, _NEW_COLUMNS), _fmt(_OURS, _OLD_COLUMNS)]))
    for call in (
            lambda: ff.missing_formats('flightlogs.xml', install_dir=rig.inst_dir),
            lambda: ff.mismatched_formats('flightlogs.xml', install_dir=rig.inst_dir),
            lambda: ff.assert_format_installed(rig.params, install_dir=rig.inst_dir),
            lambda: ff.install_repo_formats(install_dir=rig.inst_dir,
                                            repo_flightlogs=rig.repo)):
        with pytest.raises(ff.FlightLogFormatError, match='more than once'):
            call()
    assert rig.inst.read_bytes() == before


def test_text_and_parse_disagreeing_is_refused(tmp_path, monkeypatch):
    rig = _rig(tmp_path, monkeypatch)
    odd = rig.inst.read_bytes().replace(
        b'</FlightLogs>',
        b'<note><![CDATA[<format id="{X}"></format>]]></note></FlightLogs>')
    rig.inst.write_bytes(odd)
    with pytest.raises(ff.FlightLogFormatError, match='do not match'):
        ff.install_repo_formats(install_dir=rig.inst_dir, repo_flightlogs=rig.repo)
    assert rig.inst.read_bytes() == odd


def test_a_stale_registration_export_template_is_replaced(tmp_path):
    """Same repair for calibration.xml, against the REAL repo copy: a
    <body> is an export template, so its text is the layout."""
    params = os.path.join(METADATA, 'RegistrationExportParams.xml')
    guid = ff.configured_guid(params, ff.CALIBRATION_EXPORT_FORMAT_KEY)
    inst_dir = tmp_path / 'inst'
    inst_dir.mkdir()
    stock = ('<CalibrationExport>\r\n    <format id="{11111111-0000-0000-0000-'
             '000000000001}" writer="cvs"><body>$(x)</body></format>\r\n')
    (inst_dir / 'calibration.xml.bak').write_bytes(
        (stock + '</CalibrationExport>\r\n').encode())
    (inst_dir / 'calibration.xml').write_bytes(
        (stock + '    <format id="%s" mask="*.csv" writer="cvs" '
         'requiresGeoref="0" requires="component"><body>#name\r\n'
         '$ExportCameras($(imageName)\r\n)</body></format>\r\n'
         '</CalibrationExport>\r\n' % guid).encode())
    assert ff.mismatched_formats('calibration.xml',
                                 install_dir=str(inst_dir)) == [guid]

    ff.assert_calibration_format_installed(params, install_dir=str(inst_dir))

    assert ff.mismatched_formats('calibration.xml', install_dir=str(inst_dir)) == []
    assert ff.missing_formats('calibration.xml', install_dir=str(inst_dir)) == []
    assert (inst_dir / 'calibration.xml').read_bytes().startswith(stock.encode())


# -- the write: atomic, in-place fallback, and WHY it was refused -----------

def _refuse(exc):
    def write(inst, data):
        raise exc
    return write


def test_the_write_is_atomic_and_leaves_no_temp_file(tmp_path, monkeypatch, caplog):
    rig = _rig(tmp_path, monkeypatch)
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(ff, '_overwrite_in_place',
                        _refuse(AssertionError('in-place write used')))
    ff.assert_format_installed(rig.params, logging.getLogger('t'),
                               install_dir=rig.inst_dir)
    assert 'atomically' in caplog.text
    assert _listing(rig.inst_dir) == ['flightlogs.xml', 'flightlogs.xml.bak']


def test_a_directory_refusing_new_files_falls_back_to_in_place(
        tmp_path, monkeypatch, caplog):
    """Program Files commonly lets a user modify one file an Administrator
    unlocked for them, but not create a file beside it."""
    rig = _rig(tmp_path, monkeypatch)
    caplog.set_level(logging.INFO)

    monkeypatch.setattr(ff, '_replace_atomically', _refuse(
        PermissionError(13, 'Permission denied', rig.inst_dir)))

    ff.assert_format_installed(rig.params, logging.getLogger('t'),
                               install_dir=rig.inst_dir)

    assert _columns(rig.inst, _OURS) == _NEW_COLUMNS
    assert 'IN PLACE' in caplog.text and 'atomically' not in caplog.text
    assert _listing(rig.inst_dir) == ['flightlogs.xml', 'flightlogs.xml.bak']


def test_no_permission_names_the_administrator_command(tmp_path, monkeypatch):
    rig = _rig(tmp_path, monkeypatch)
    before = rig.inst.read_bytes()
    denied = PermissionError(13, 'Permission denied', str(rig.inst))
    monkeypatch.setattr(ff, '_replace_atomically', _refuse(denied))
    monkeypatch.setattr(ff, '_overwrite_in_place', _refuse(denied))
    monkeypatch.setattr(ff, '_is_elevated', lambda: False)

    with pytest.raises(ff.FlightLogFormatError) as err:
        ff.assert_format_installed(rig.params, install_dir=rig.inst_dir)

    message = str(err.value)
    assert 'Administrator Command Prompt' in message
    assert message.count(ff.repair_command(rig.inst_dir)) == 1, 'one command, once'
    assert 'SHARING VIOLATION' not in message
    assert rig.inst.read_bytes() == before


def test_an_elevated_refusal_is_not_blamed_on_elevation(tmp_path, monkeypatch):
    rig = _rig(tmp_path, monkeypatch)
    denied = PermissionError(13, 'Permission denied', str(rig.inst))
    monkeypatch.setattr(ff, '_replace_atomically', _refuse(denied))
    monkeypatch.setattr(ff, '_overwrite_in_place', _refuse(denied))
    monkeypatch.setattr(ff, '_is_elevated', lambda: True)
    with pytest.raises(ff.FlightLogFormatError, match='IS elevated'):
        ff.assert_format_installed(rig.params, install_dir=rig.inst_dir)


def test_a_sharing_violation_is_not_reported_as_a_permissions_problem(
        tmp_path, monkeypatch):
    """Both arrive as PermissionError. Sending the operator to an
    Administrator prompt for a file RealityScan holds open fails again."""
    rig = _rig(tmp_path, monkeypatch)
    before = rig.inst.read_bytes()
    in_use = PermissionError(13, 'The process cannot access the file because '
                             'it is being used by another process', str(rig.inst))
    in_use.winerror = 32
    monkeypatch.setattr(ff, '_replace_atomically', _refuse(in_use))
    monkeypatch.setattr(ff, '_overwrite_in_place', _refuse(in_use))
    monkeypatch.setattr(ff, '_is_elevated', lambda: False)

    with pytest.raises(ff.FlightLogFormatError) as err:
        ff.assert_format_installed(rig.params, install_dir=rig.inst_dir)

    message = str(err.value)
    assert 'SHARING VIOLATION' in message and 'WinError 32' in message
    assert 'Close RealityScan' in message
    assert 'not a permissions problem' in message
    assert 'Administrator Command Prompt' not in message
    assert rig.inst.read_bytes() == before


def test_a_backup_that_cannot_be_made_stops_the_write(tmp_path, monkeypatch):
    """No pristine copy, no write: the .bak is the only way back."""
    rig = _rig(tmp_path, monkeypatch, installed_ours=None, bak=False)
    before = rig.inst.read_bytes()

    def no_copy(src, dst, **kwargs):
        raise PermissionError(13, 'Permission denied', dst)
    monkeypatch.setattr(ff.shutil, 'copy2', no_copy)
    monkeypatch.setattr(ff, '_is_elevated', lambda: False)
    monkeypatch.setattr(ff, '_replace_atomically',
                        _refuse(AssertionError('wrote without a backup')))

    with pytest.raises(ff.FlightLogFormatError,
                       match='Administrator Command Prompt'):
        ff.assert_format_installed(rig.params, install_dir=rig.inst_dir)
    assert rig.inst.read_bytes() == before
    assert _listing(rig.inst_dir) == ['flightlogs.xml']


@contextlib.contextmanager
def _held_open(path, share):
    """Hold `path` open the way another PROGRAM would, with the given
    FILE_SHARE_* mask (0 = exclusive, 1 = readers only)."""
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.CreateFileW(str(path), 0x80000000, share, None, 3, 0x80, None)
    assert handle != wintypes.HANDLE(-1).value, ctypes.get_last_error()
    try:
        yield
    finally:
        kernel32.CloseHandle(handle)


@pytest.mark.skipif(os.name != 'nt', reason='Windows file-sharing semantics')
def test_a_file_another_program_holds_open_is_reported_as_held(tmp_path, monkeypatch):
    """The real thing, not a patched exception: Python's open() reports a
    sharing violation as a bare EACCES with winerror=None, and os.replace
    over an open file as access-denied. Without asking the OS directly both
    look like a missing-Administrator problem."""
    rig = _rig(tmp_path, monkeypatch)
    before = rig.inst.read_bytes()
    monkeypatch.setattr(ff, '_is_elevated', lambda: False)

    with _held_open(rig.inst, share=1):
        with pytest.raises(ff.FlightLogFormatError) as err:
            ff.assert_format_installed(rig.params, install_dir=rig.inst_dir)
    message = str(err.value)
    assert 'SHARING VIOLATION' in message and 'Close RealityScan' in message
    assert 'Administrator Command Prompt' not in message
    assert rig.inst.read_bytes() == before
    assert _listing(rig.inst_dir) == ['flightlogs.xml', 'flightlogs.xml.bak'], (
        'the temp file of the refused swap must not be left behind')

    with _held_open(rig.inst, share=0):
        with pytest.raises(ff.FlightLogFormatError, match='holds it open'):
            ff.missing_formats('flightlogs.xml', install_dir=rig.inst_dir)

    # Released: the same call now repairs.
    ff.assert_format_installed(rig.params, install_dir=rig.inst_dir)
    assert _columns(rig.inst, _OURS) == _NEW_COLUMNS


# -- the command the error messages tell an operator to run -----------------

def test_cli_install_then_check(tmp_path, monkeypatch):
    rig = _rig(tmp_path, monkeypatch, installed_ours=None, bak=False)
    assert ff.main(['--install', '--install-dir', rig.inst_dir]) == 0
    assert _columns(rig.inst, _OURS) == _NEW_COLUMNS
    assert ff.main(['--check', rig.params, '--install-dir', rig.inst_dir]) == 0


def test_cli_failure_is_an_exit_code_and_a_message(tmp_path, monkeypatch, caplog):
    rig = _rig(tmp_path, monkeypatch)
    caplog.set_level(logging.INFO)
    empty = tmp_path / 'empty'
    empty.mkdir()
    assert ff.main(['--check', rig.params, '--install-dir', str(empty)]) == 1
    assert 'Could not find' in caplog.text

    nowhere = '{EEEEEEEE-0000-0000-0000-000000000005}'
    assert ff.main(['--install', '--install-dir', rig.inst_dir,
                    '--replace', nowhere]) == 1
    assert 'no repo copy defines' in caplog.text


def test_cli_install_that_installs_nothing_is_a_failure(
        tmp_path, monkeypatch, caplog):
    """This is the command every error message tells an operator to paste
    into an Administrator prompt. With a mistyped or stale --install-dir
    it skipped every managed file with a warning and exited 0: a repair
    that repaired nothing and looked like success."""
    rig = _rig(tmp_path, monkeypatch, installed_ours=None, bak=False)
    caplog.set_level(logging.INFO)
    empty = tmp_path / 'empty'
    empty.mkdir()
    assert ff.main(['--install', '--install-dir', str(empty)]) == 1
    assert 'Nothing was installed' in caplog.text
    assert 'Could not find' in caplog.text and str(empty) in caplog.text
    assert _listing(empty) == []

    # The library call keeps skipping a file RealityScan does not ship...
    assert ff.install_all_managed(install_dir=str(empty)) == {}
    # ...and one managed file out of two is still a repair.
    monkeypatch.setattr(ff, 'MANAGED_FILES', ff.MANAGED_FILES + (
        ('calibration.xml', ff.REPO_CALIBRATION),))
    assert ff.main(['--install', '--install-dir', rig.inst_dir]) == 0
    assert _columns(rig.inst, _OURS) == _NEW_COLUMNS


def test_cli_replace_without_install_is_a_usage_error(tmp_path, monkeypatch):
    """--replace alone would otherwise fall through to the listing and
    exit 0, having vouched for and replaced nothing."""
    rig = _rig(tmp_path, monkeypatch, bak=False)
    before = rig.inst.read_bytes()
    with pytest.raises(SystemExit) as usage:
        ff.main(['--replace', _OURS, '--install-dir', rig.inst_dir])
    assert usage.value.code == 2
    assert rig.inst.read_bytes() == before
    assert _listing(rig.inst_dir) == ['flightlogs.xml']


def test_the_module_runs_as_the_documented_command(tmp_path):
    """AlignZone.bat and every error here say `python -m
    modules.flightlog_format`. The module now imports the launcher's
    candidate list, so prove that entry point still starts - and that a
    failure is one readable line and exit 1, not a traceback."""
    inst_dir = tmp_path / 'inst'
    inst_dir.mkdir()
    (inst_dir / 'flightlogs.xml').write_text(_TAB_XML, encoding='utf-8')
    command = [sys.executable, '-m', 'modules.flightlog_format']

    listing = subprocess.run(command + ['--install-dir', str(inst_dir)],
                             cwd=REPO, capture_output=True, text=True)
    assert listing.returncode == 0, listing.stderr
    assert ('{AAAAAAAA-0000-0000-0000-000000000001}  (4 columns)'
            in listing.stdout + listing.stderr)

    params = _write(tmp_path, 'p.xml', '<Configuration/>')
    failed = subprocess.run(command + ['--check', params,
                                       '--install-dir', str(inst_dir)],
                            cwd=REPO, capture_output=True, text=True)
    assert failed.returncode == 1
    assert 'names no gpsLogFileFormat GUID' in failed.stdout + failed.stderr
    assert 'Traceback' not in failed.stdout + failed.stderr
