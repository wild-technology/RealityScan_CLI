"""Every align script applies EVERY key of its alignment params file:
AlignZone.bat's settings loop, and nothing less.

-align takes no params file in RealityScan 2.x, so each align workflow
replays its params file itself, one `-set "key=value"` per entry of a cmd
`for /f` loop. AlignZone.bat's loop has applied every entry since the
2026-08-15 settings contract (FINDINGS [NA168] 2026-08-15). GrowZone.bat,
CalibCellAlign.bat and the deprecated AlignImagesFromFolder.bat kept the
older `findstr /b /c:"sfm" /c:"lis"`
filter, which drops the seven keys RealityScan's settings exporter writes
under obfuscated ids - s235l s236l s237l (camera prior X/Y/Z accuracy),
s251l s252l s253l (control point X/Y/Z), s254l (defined distance),
rs-reference 03 sec. 4.4 - so they applied 28 of the 35 settings and took
those accuracies from whatever the instance held (FINDINGS 2026-10-02
[PREFLIGHT]). Owner decision 2026-10-03, "conservative accuracies": the
three carry AlignZone's loop, line for line. (NightGrow.bat's
:applyAlignKeys was ported too, then archived the same day with the
script - an orphaned one-night campaign script whose broken mode dispatch
never reached that subroutine; FINDINGS 2026-10-03 [HARNESS].)
CalibCellAlign.bat and AlignImagesFromFolder.bat were archived on
2026-10-04 with their only callers (testing/run_calib_ladder.py, the
closed ON2026 ladder, and testing/run_zone9_tests.py, the 2026-07-21
zone_9 harness; owner answer 2026-10-04, FINDINGS 2026-10-04 [HARNESS]),
so GrowZone.bat is the one port held here.

Held here four ways, none of which starts RealityScan:

1. the text - each script's loop is AlignZone's, byte for byte, and its
   refusals leave the way its script leaves;
2. the keys - each loop is cut from its script AS SHIPPED, the -set line
   included, and run by cmd.exe over a byte copy of the shipped
   Metadata/AlignmentParams.xml, with %RealityScan% set to a Python stub
   that records every call (a real executable, so each line returns - a
   .bat stub would take the loop over). The keys each loop sets equal
   AlignZone's for the same file, value for value and in order, are every
   entry the file names (35 on 2026-10-03) and include the seven accuracy
   keys;
3. the refusals - an app* key and a file that names nothing stop each
   loop non-zero, as AlignZone's stops;
4. the placement - each loop runs before the -align it feeds, and reads
   the file it always read (RS_ALIGN_PARAMS where it was honoured).

The preflight side (no params-partly-applied for GrowZone's row) is in
test_rs_preflight.py, next to the gate fixtures it needs.

Run:  py -3.13 -m pytest testing/test_align_all_keys.py -q
"""

import json
import os
import shutil
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from modules import flightlog_format as ff       # noqa: E402

RS_CLI = os.path.join(REPO, 'modules', 'realityscan_interface', 'RS_CLI')
SCRIPTS = os.path.join(RS_CLI, 'Scripts')
SHIPPED_PARAMS = os.path.join(RS_CLI, 'Metadata', 'AlignmentParams.xml')

REFERENCE = 'AlignZone.bat'
PORTED = ('GrowZone.bat',)

# rs-reference 03 sec. 4.4: camera prior X/Y/Z accuracy, control point
# X/Y/Z accuracy, defined-distance accuracy.
ACCURACY_KEYS = ('s235l', 's236l', 's237l', 's251l', 's252l', 's253l',
                 's254l')

FIRST = 'set /a applied_settings=0'
HEAD = ('for /f usebackq^ tokens^=2^,4^ delims^=^" %%A in '
        '("%AlignmentParams%") do (')
LAST = ('echo Applied %applied_settings% alignment setting(s) from '
        '%AlignmentParams%')
SET_LINE = '%RealityScan% -delegateTo {target} -set "%%A=%%B"'

INSTANCE = 'ALLKEYSTEST'

# The stub RealityScan: one JSON line per call, the arguments as the
# executable receives them (Python parses its command line by the same
# rules RealityScan.exe's runtime does).
FAKE_REALITYSCAN = (
    'import json, os, sys\n'
    "with open(os.environ['FAKE_RS_LOG'], 'a', encoding='utf-8') as log:\n"
    "    log.write(json.dumps(sys.argv[1:]) + '\\n')\n")


def _lines(script):
    """The script's lines, split on CRLF - and a bare LF is a failure in
    itself: cmd resolves labels by byte offset and an LF .bat loses them
    (rs-reference 12 F-62)."""
    with open(os.path.join(SCRIPTS, script), encoding='ascii',
              newline='') as handle:
        text = handle.read()
    assert '\n' not in text.replace('\r\n', ''), f'{script} has a bare LF'
    return text.split('\r\n')


def _code(script):
    return [line for line in _lines(script)
            if not line.lstrip().startswith('::')]


def _loop(script):
    """(index, lines) of the ONE settings loop of a shipped script, from
    `set /a applied_settings=0` through the `echo Applied ...` after it."""
    lines = _lines(script)
    heads = [number for number, line in enumerate(lines) if line == HEAD]
    assert len(heads) == 1, (script, heads)
    head = heads[0]
    assert lines[head - 1] == FIRST, (script, lines[head - 1])
    end = lines.index(LAST, head)
    return head - 1, lines[head - 1:end + 1]


def _label_block(lines, label):
    """A label and its lines up to and including the first goto / exit.
    The label must be defined exactly once: cmd would take the first one
    after the jump and wrap, so a second copy is a different program."""
    starts = [number for number, line in enumerate(lines)
              if line.strip().lower() == label.lower()]
    assert len(starts) == 1, (label, starts)
    for end in range(starts[0] + 1, len(lines)):
        if lines[end].lstrip().lower().startswith(('goto ', 'exit /b')):
            return lines[starts[0]:end + 1]
    raise AssertionError(f'{label} never leaves')


def _harness(script):
    """A .bat that runs the script's settings loop, cut from the script as
    shipped, over the file named by %1 - with %RealityScan% set to the
    stub and nothing else of the script around it."""
    lines = _lines(script)
    out = ['@echo off', 'setlocal',
           'set RealityScan="%FAKE_PY%" -S "%FAKE_SCRIPT%"',
           f'set "RS_INSTANCE={INSTANCE}"']
    out += ['set "AlignmentParams=%~1"'] + _loop(script)[1]
    out += ['exit /b 0']
    for label in (':appGlobalKey', ':noSettings'):
        out += _label_block(lines, label)
    out += [':fail', 'exit /b 1']
    return out


def _run(work, script, params_path):
    """(CompletedProcess, [argv of every stub call]) for the script's loop
    over `params_path`, under cmd.exe."""
    work.mkdir(parents=True, exist_ok=True)
    harness = work / 'harness.bat'
    with open(harness, 'w', encoding='ascii', newline='\r\n') as handle:
        handle.write('\n'.join(_harness(script)) + '\n')
    fake = work / 'fake_rs.py'
    fake.write_text(FAKE_REALITYSCAN, encoding='ascii')
    log = work / 'calls.jsonl'
    # PATH holds nothing runnable: the loop needs only findstr, which it
    # names through %SystemRoot%, and the stub, named by full path. Every
    # variable the cut lines read is set by the harness itself.
    env = {name: value for name, value in os.environ.items()
           if name.upper() not in ('PATH', 'REALITYSCAN', 'RS_INSTANCE',
                                   'RS_TARGET', 'ALIGNMENTPARAMS',
                                   'RS_EXECUTABLE', 'RS_ALIGN_PARAMS')}
    env.update(PATH=str(work), FAKE_PY=sys.executable,
               FAKE_SCRIPT=str(fake), FAKE_RS_LOG=str(log))
    done = subprocess.run(
        [str(harness), str(params_path)], cwd=str(work), env=env,
        stdin=subprocess.DEVNULL, capture_output=True, text=True,
        timeout=600, creationflags=subprocess.CREATE_NO_WINDOW)
    calls = ([json.loads(line) for line in
              log.read_text(encoding='utf-8').splitlines()]
             if log.is_file() else [])
    return done, calls


def _sets(calls):
    """[(key, value)] of the -set calls; every call must be one."""
    for call in calls:
        assert call[:3] == ['-delegateTo', INSTANCE, '-set'] \
            and len(call) == 4, call
    return [tuple(call[3].split('=', 1)) for call in calls]


@pytest.fixture(scope='module')
def shipped_copy(tmp_path_factory):
    """A byte copy of the shipped file: the loops read it, nothing edits
    it, and no VALUE of the original is changed by any of this."""
    copy = tmp_path_factory.mktemp('params') / 'AlignmentParams.xml'
    shutil.copyfile(SHIPPED_PARAMS, copy)
    return copy


@pytest.fixture(scope='module')
def reference(tmp_path_factory, shipped_copy):
    """What AlignZone.bat's loop sets for the shipped file, under cmd."""
    if os.name != 'nt':
        pytest.skip('runs the loops under cmd')
    done, calls = _run(tmp_path_factory.mktemp('reference'), REFERENCE,
                       shipped_copy)
    assert done.returncode == 0, done.stdout + done.stderr
    return _sets(calls)


# ---- 1. the text ------------------------------------------------------------

@pytest.mark.parametrize('script', PORTED)
def test_the_loop_is_alignzones_byte_for_byte(script):
    """AlignZone's loop and its reasons (the KEY gates the line, never
    token 1; a key starts with a letter; a value is not empty; an app* key
    is refused; zero applied fails) were measured once, 2026-08-15. A
    port that differs in one character is a reader nobody measured."""
    reference = _loop(REFERENCE)[1]
    assert sum(line.strip() == SET_LINE.format(target='%RS_INSTANCE%')
               for line in reference) == 1
    assert _loop(script)[1] == reference
    code = '\r\n'.join(_code(script))
    assert '/c:"sfm"' not in code and '/c:"lis"' not in code, (
        f'{script}: the sfm/lis filter is back - it drops the seven '
        f'accuracy keys')


@pytest.mark.parametrize('script', (REFERENCE,) + PORTED)
def test_the_refusals_leave_the_way_the_script_leaves(script):
    """Every align script boots its own instance and stops through its
    :fail, which quits that instance."""
    lines = _lines(script)
    for label in (':appGlobalKey', ':noSettings'):
        assert _label_block(lines, label)[-1].strip() == 'goto :fail', label


# ---- 2. the keys ------------------------------------------------------------

def test_alignzone_applies_every_entry_of_the_shipped_file(reference,
                                                           shipped_copy):
    """The reference itself: every entry, in file order, value as
    written - 35 on 2026-10-03, the seven accuracy keys among them."""
    entries = ff.read_entries(str(shipped_copy))
    assert entries == ff.read_entries(SHIPPED_PARAMS)
    assert reference == list(entries.items())
    assert set(ACCURACY_KEYS) <= {key for key, _value in reference}


@pytest.mark.skipif(os.name != 'nt', reason='runs the loops under cmd')
@pytest.mark.parametrize('script', PORTED)
def test_every_key_alignzone_applies_is_applied(tmp_path, script,
                                                shipped_copy, reference):
    done, calls = _run(tmp_path / 'run', script, shipped_copy)
    assert done.returncode == 0, done.stdout + done.stderr
    applied = _sets(calls)
    assert applied == reference
    missing = [key for key in ACCURACY_KEYS
               if key not in {k for k, _v in applied}]
    assert not missing, f'{script} does not apply {missing}'
    assert (f'Applied {len(reference)} alignment setting(s) from '
            f'{shipped_copy}') in done.stdout


# ---- 3. the refusals ----------------------------------------------------------

@pytest.mark.skipif(os.name != 'nt', reason='runs the loops under cmd')
@pytest.mark.parametrize('script', (REFERENCE,) + PORTED)
def test_an_app_key_stops_the_loop_where_it_stands(tmp_path, script):
    """app* keys are application-wide and persist into the owner's GUI
    session (docs/AGENT_OPERATIONS.md rule 9): refused, never skipped -
    silently dropping keys is the defect being fixed. What came before it
    in the file was already sent; nothing after it is."""
    params = tmp_path / 'with_app_key.xml'
    params.write_bytes(
        b'<Configuration id="{E377B69D-FB4B-4833-9CBE-FF747B7AF6D9}">\r\n'
        b'  <entry key="s235l" value="5.0"/>\r\n'
        b'  <entry key="appIncSubdirs" value="true"/>\r\n'
        b'  <entry key="sfmImagesOverlap" value="Medium"/>\r\n'
        b'</Configuration>\r\n')
    done, calls = _run(tmp_path / 'run', script, params)
    assert done.returncode == 1, done.stdout
    assert _sets(calls) == [('s235l', '5.0')]
    assert 'names an app-global (app*) setting' in done.stdout


@pytest.mark.skipif(os.name != 'nt', reason='runs the loops under cmd')
@pytest.mark.parametrize('script', (REFERENCE,) + PORTED)
def test_a_file_that_names_nothing_stops_the_loop(tmp_path, script):
    """Zero applied settings and the -align would run on whatever the
    instance last held, exit code 0 (audit 2026-08-07). The GUID of the
    Configuration header is a quoted token too, and it is not a setting:
    a key must start with a letter. (An entry with value="" is NOT
    nothing to cmd - a run of quotes is one delimiter, so it issues
    `-set "key=/>"`; the preflight BLOCKs such a file before any loop
    reads it, params-cmd-unreadable.)"""
    params = tmp_path / 'empty.xml'
    params.write_bytes(
        b'<Configuration id="{E377B69D-FB4B-4833-9CBE-FF747B7AF6D9}">\r\n'
        b'  <!-- no settings yet -->\r\n'
        b'</Configuration>\r\n')
    done, calls = _run(tmp_path / 'run', script, params)
    assert done.returncode == 1, done.stdout
    assert calls == []
    assert 'ZERO alignment settings were applied' in done.stdout


# ---- 4. the placement -------------------------------------------------------

@pytest.mark.parametrize('script', (REFERENCE,) + PORTED)
def test_the_loop_runs_before_the_align_it_feeds(script):
    """Delegated commands run FIFO, so the -set calls must be issued
    before the -align is queued - and the file must exist before the
    boot, or the loop finds it missing with the images already loaded."""
    lines = _lines(script)
    start, loop = _loop(script)
    aligns = [number for number, line in enumerate(lines)
              if line.strip().startswith('call :run -align ')]
    assert len(aligns) == 1 and aligns[0] > start + len(loop), script
    boot = [number for number, line in enumerate(lines)
            if line.startswith('call "%~dp0startRealityScan.bat"')]
    checked = [number for number, line in enumerate(lines)
               if 'if not exist "%AlignmentParams%"' in line
               and not line.lstrip().startswith('::')]
    assert len(boot) == 1 and checked and checked[0] < boot[0], script


def test_each_script_reads_the_file_it_always_read():
    """The port changes WHICH keys are applied, not which file: AlignZone
    and GrowZone honour RS_ALIGN_PARAMS over the canonical Metadata file
    (test cells and campaigns point it at a variant). (CalibCellAlign did
    too, and AlignImagesFromFolder read the canonical file only, until
    both were archived 2026-10-04.)"""
    default = 'set "AlignmentParams=%Metadata%\\AlignmentParams.xml"'
    override = ('if defined RS_ALIGN_PARAMS if not "%RS_ALIGN_PARAMS%" == '
                '"" set "AlignmentParams=%RS_ALIGN_PARAMS%"')
    for script in (REFERENCE,) + PORTED:
        lines = _lines(script)
        start = _loop(script)[0]
        assert lines.index(default) < lines.index(override) < start, script
        assert sum('set "AlignmentParams=' in line
                   for line in _code(script)) == 2, script
