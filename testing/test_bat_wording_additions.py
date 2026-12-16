"""Source-scan tests for the .bat operator wording (UX audit 2026-10-06).

Items 10, 22, 23, 24 (part) and 32. Wording only: these assert the new
text is present and that the structure around it (CRLF, ASCII, exit codes)
is intact. Nothing boots RealityScan.
"""
from __future__ import annotations

import os
import re

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SCRIPTS = os.path.join(REPO_ROOT, 'modules', 'realityscan_interface',
                       'RS_CLI', 'Scripts')


def _bat(name: str) -> str:
    with open(os.path.join(SCRIPTS, name), encoding='ascii', newline='') as f:
        return f.read()


def _lines(name: str) -> list:
    return _bat(name).split('\r\n')


def test_reuse_is_a_warning_about_unsaved_scene():
    text = _bat('startRealityScan.bat')
    assert 'reusing it with a fresh scene' not in text
    assert 'echo WARNING: RealityScan instance %RS_INSTANCE% was already running.' in text
    assert 'CLOSED WITHOUT SAVING' in text
    assert 'Ctrl+C' in text
    # The warning comes before the -newScene it describes.
    assert text.index('CLOSED WITHOUT SAVING') < text.index(
        '-delegateTo %RS_INSTANCE% -newScene -deleteAutosave')


def test_preflight_refusal_prints_the_full_fix_command():
    text = _bat('SetVariables.bat')
    assert 'the same command with --fix' not in text
    want = ('echo     %RS_PYTHON_CMD% -m modules.rs_preflight --fix %RS_PF_SCOPE% '
            '--mode %RS_PREFLIGHT_MODE% --exe %RealityScan%')
    assert want in text
    # The --check line is still there, and the --fix line follows a cd.
    lines = _lines('SetVariables.bat')
    i = lines.index(want)
    assert lines[i - 1] == 'echo     cd /d "%RS_REPO_ROOT%"'


USAGE = {
    'AlignZone.bat': ('SCENE_NAME', 3),
    'GenerateModel.bat': ('[COMPONENT]', 1),
    'ExportDeliverables.bat': ('NAME_LIST.txt', 3),
    'GrowZone.bat': ('MODE', 2),
    'SaveProjectCopy.bat': ('DESTINATION_COPY.rsproj', 2),
}


@pytest.mark.parametrize('name', sorted(USAGE))
def test_argument_errors_print_usage_and_example(name):
    token, count = USAGE[name]
    errs = [ln for ln in _lines(name)
            if re.match(r'if \[%\d\] == \[\] \( echo ERROR:', ln)]
    assert len(errs) == count
    for ln in errs:
        assert 'Nothing was started.' in ln
        assert 'echo   Usage:   %~nx0' in ln and token in ln
        assert 'echo   Example: %~nx0' in ln
        assert ln.endswith('& exit /b 1 )')
        # No unescaped redirection characters inside the echo text.
        body = ln[len('if [%1] == [] ( '):-len(' )')]
        assert '<' not in body and '|' not in body and '>' not in body
        assert ')' not in body.replace('exit /b 1', '')


def test_growzone_usage_lists_every_mode():
    text = _bat('GrowZone.bat')
    assert 'echo   Modes:   global component merge export cleanup addgrow' in text


@pytest.mark.parametrize('name', ['AlignZone.bat', 'GrowZone.bat'])
def test_long_align_names_the_progress_file(name):
    lines = _lines(name)
    want = 'echo   Live progress: %ErrorPath%\\progress_%RS_INSTANCE%.txt'
    assert want in lines
    i = lines.index(want)
    assert lines[i - 1].startswith('echo Aligning') and 'may take hours' in lines[i - 1]
    assert lines[i + 1] == 'call :run -align || goto :fail'


def test_export_block_advice_says_move_the_folder_aside():
    text = _bat('ExportDeliverables.bat')
    assert 'Re-export, then' not in text
    # the advice sits in the per-folder BLOCK report, not under :exportBlocked
    assert 'Move each blocked folder aside' in text
    assert 'obj_blocked_YYYYMMDD' in text
    assert 'Fix what the [BLOCK] lines name.' in text
    assert 'NOT a deliverable' in text
    assert 'modules.export_oracle' in text   # the verify command stays


@pytest.mark.parametrize('name', ['startRealityScan.bat', 'SetVariables.bat',
                                  'AlignZone.bat', 'GenerateModel.bat',
                                  'ExportDeliverables.bat', 'GrowZone.bat',
                                  'SaveProjectCopy.bat'])
def test_wording_edits_kept_the_file_crlf_and_ascii(name):
    raw = open(os.path.join(SCRIPTS, name), 'rb').read()
    raw.decode('ascii')
    assert raw.count(b'\n') == raw.count(b'\r\n') == raw.count(b'\r')
