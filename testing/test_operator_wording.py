"""Operator-facing wording and strict parsing (UX audit 2026-10-06)."""
import logging
import os
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)


def _help(script):
    out = subprocess.run([sys.executable, os.path.join(REPO, script), '--help'],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0, out.stderr
    return out.stdout


@pytest.mark.parametrize('word,expected', [
    ('true', True), ('Yes', True), ('y', True), ('1', True),
    ('false', False), ('NO', False), ('n', False), ('0', False),
    (True, True), (False, False)])
def test_parse_bool_accepts_the_documented_spellings(word, expected):
    import merge_zones
    assert merge_zones.parse_bool_answer('resume', word) is expected


@pytest.mark.parametrize('word', ['tru', 'ye s', 'on', '', 'maybe'])
def test_parse_bool_refuses_typos_naming_the_spellings(word):
    import merge_zones
    with pytest.raises(ValueError) as exc:
        merge_zones.parse_bool_answer('resume', word)
    msg = str(exc.value)
    assert '--resume must be true or false' in msg
    assert 'yes/no' in msg and 'Nothing was started' in msg


def test_ladder_known_and_unknown():
    import merge_zones
    assert merge_zones.parse_ladder_name('merge_first') == 'merge_first'
    with pytest.raises(ValueError) as exc:
        merge_zones.parse_ladder_name('merge_frist')
    assert 'merge_first' in str(exc.value) and 'content_first' in str(exc.value)


def test_verify_nothing_started_text(tmp_path):
    from modules.verify import format_text, verify_workspace
    for ws in (tmp_path / 'nope', tmp_path):
        text = format_text(verify_workspace(str(ws)))
        assert 'NOTHING STARTED - no census or run found at' in text
        assert 'check the path' in text
    assert '* = this stage is required' in text


def test_verify_exit_code_for_empty_workspace_unchanged(tmp_path):
    from modules.verify import EXIT_CODES, main
    assert main(['--workspace', str(tmp_path / 'nope')]) == EXIT_CODES['absent']


def test_verify_help_has_exit_codes():
    out = subprocess.run([sys.executable, '-m', 'modules.verify', '--help'],
                         capture_output=True, text=True, cwd=REPO).stdout
    assert 'exit codes' in out and 'incomplete' in out and 'blocked' in out


def test_main_help_describes_no_interactive_truthfully():
    out = _help('main.py')
    assert 'never prompt' not in out
    assert 'STILL' in out and 'module checklist' in out


@pytest.mark.parametrize('script', ['publish_batch.py', 'publish_cesium.py',
                                    'run_decimate.py', 'run_models.py',
                                    'merge_zones.py'])
def test_help_runs(script):
    assert _help(script)


def test_publish_batch_nothing_to_publish_says_next(tmp_path, monkeypatch):
    import publish_batch
    (tmp_path / 'exports').mkdir()
    monkeypatch.delenv('CESIUM_ION_TOKEN', raising=False)
    monkeypatch.delenv('NIRACLIENT_DIR', raising=False)
    monkeypatch.setattr(sys, 'argv', ['publish_batch.py', '--workspace',
                                      str(tmp_path), '--prefix', 'X'])
    with pytest.raises(SystemExit) as exc:
        publish_batch.main()
    assert 'Next:' in str(exc.value) and 'CESIUM_ION_TOKEN' in str(exc.value)


def test_publish_batch_missing_exports_says_next(tmp_path, monkeypatch):
    import publish_batch
    monkeypatch.setattr(sys, 'argv', ['publish_batch.py', '--workspace',
                                      str(tmp_path), '--prefix', 'X'])
    with pytest.raises(SystemExit) as exc:
        publish_batch.main()
    assert 'Export stage' in str(exc.value)


def _batch(tmp_path, monkeypatch, rc):
    import publish_batch
    comp = tmp_path / 'exports' / 'c_1' / 'obj'
    comp.mkdir(parents=True)
    (comp / 'a.obj').write_text('v 0 0 0\n')
    monkeypatch.setenv('CESIUM_ION_TOKEN', 't')
    monkeypatch.delenv('NIRACLIENT_DIR', raising=False)
    monkeypatch.setattr(publish_batch, 'resolve_flight_log', lambda w: None)
    monkeypatch.setattr(publish_batch, 'resolve_input_crs', lambda w: None)
    monkeypatch.setattr(publish_batch, 'run', lambda argv, d: {
        'returncode': rc, 'success': rc == 0})
    monkeypatch.setattr(sys, 'argv', ['publish_batch.py', '--workspace',
                                      str(tmp_path), '--prefix', 'X'])
    return publish_batch


def test_publish_batch_failure_line_is_error_with_counts(
        tmp_path, monkeypatch, caplog):
    pb = _batch(tmp_path, monkeypatch, 1)
    with caplog.at_level(logging.INFO, logger=pb.logger.name):
        assert pb.main() == 1
    rec = [r for r in caplog.records if 'Published' in r.getMessage()][-1]
    assert rec.levelno == logging.ERROR
    assert 'Published 0 of 1' in rec.getMessage()
    assert 'c_1 (Cesium, exit 1)' in rec.getMessage()


def test_publish_batch_success_line(tmp_path, monkeypatch, caplog):
    pb = _batch(tmp_path, monkeypatch, 0)
    with caplog.at_level(logging.INFO, logger=pb.logger.name):
        assert pb.main() == 0
    rec = [r for r in caplog.records if 'Published' in r.getMessage()][-1]
    assert rec.levelno == logging.INFO and 'Published 1 of 1' in rec.getMessage()
