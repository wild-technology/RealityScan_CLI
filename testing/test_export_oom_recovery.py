#!/usr/bin/env python3
"""The export driver's out-of-memory recovery (owner decision 2026-10-07).

WHY. NA167 H2075's 61-component export died at component 49 with result
code 2147942414 (0x8007000E, E_OUTOFMEMORY) after the instance's commit
charge grew to the 502 GB system limit; the 48 finished components were
left unrelabelled (the .bat relabels in its tail only), the partial one had
to be moved aside by hand, and the rest was exported on a fresh instance
(FINDINGS 2026-10-06 / 2026-10-07 [NA167]). The owner: "on crashes three
things must happen: clear cache before opening, brief touch to ensure
progress before crash, retry once with guard. If it OOM's again, fail
loudly."

What this file holds, with export_deliverables.main() driven end to end
and ExportDeliverables.bat stubbed at the driver's own seam (run_export,
as test_export_wiring.ExportRun does): no RealityScan, no relabel tool
(FakeRelabel), no oracle (OracleSpy), a tmp cache folder.

Run:  py -3.13 -m pytest testing/test_export_oom_recovery.py
"""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, REPO_ROOT)

from modules import export_deliverables as ed  # noqa: E402
from modules.realityscan_interface.realityscan_cli import (  # noqa: E402
    RealityScanCLI, WorkflowResult)
from testing.test_export_wiring import (  # noqa: E402
    CRS, REASON, TWIN, FakeRelabel, OracleSpy, _log, _Store)

OOM_ERROR = 'process 8 finished with result code 2147942414'


def _complete(exports: Path, name: str, kinds=ed.EXPORT_KINDS):
    for kind in kinds:
        folder = exports / name / kind
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f'{name}.{kind}').write_bytes(b'x')
        (folder / f'{name}.{kind}.rsInfo').write_bytes(b'<x/>')


def _partial(exports: Path, name: str):
    folder = exports / name / 'obj'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f'{name}.obj').write_bytes(b'half')


def _trace(log_dir: Path, stamp: str, used: float, total: float = 502.64):
    log_dir.mkdir(parents=True, exist_ok=True)
    log = log_dir / f'output_{stamp}.txt'
    log.write_text('workflow log\n', encoding='utf-8')
    rows = ['iso_time,elapsed_s,cpu_pct,ram_avail_gb,ram_total_gb,'
            'mem_load_pct,commit_used_gb,commit_total_gb,disk_free_gb,'
            'cache_free_gb,progress']
    for value in (used - 40, used - 10, used):
        rows.append(f'2026-10-06T15:21:00,1,50,27,125.6,80,{value:.2f},'
                    f'{total:.2f},700,700,"x"')
    (log_dir / f'resources_ExportDeliverables_{stamp}.csv').write_text(
        '\n'.join(rows) + '\n', encoding='utf-8')
    return str(log)


class Script:
    """run_export, scripted: each call pops the next step, a function
    (exports, names, call_index) -> WorkflowResult. The names file of
    every call and the cache folder's state at boot are recorded."""

    def __init__(self, tmp_path, monkeypatch, steps, names=7, cache=True,
                 alive=()):
        self.tmp_path = tmp_path
        self.exports = tmp_path / 'exports'
        self.logs = tmp_path / 'logs'
        self.names = [f'c{i}' for i in range(names)]
        self.steps = list(steps)
        self.calls = []
        self.cache = tmp_path / 'rs_cache'
        self.cache_at_boot = []
        self.alive = list(alive)
        self.shutdowns = 0
        if cache:
            self.cache.mkdir()
            monkeypatch.setenv('RS_CACHE_DIR', str(self.cache))
        else:
            monkeypatch.setenv('RS_CACHE_DIR', 'x')
            monkeypatch.delenv('RS_CACHE_DIR')
        monkeypatch.setenv('RS_INSTANCE', 'oomtest')

        def run_export(project, exports_dir, names_file, **kwargs):
            listed = Path(names_file).read_text(encoding='utf-8').split()
            self.calls.append({'names_file': names_file, 'names': listed,
                               'log_dir': kwargs.get('log_dir')})
            if self.cache.is_dir():
                self.cache_at_boot.append(sorted(
                    p.name for p in self.cache.iterdir()))
                # RealityScan fills its cache as it works.
                slot = self.cache / f'slot{len(self.calls)}'
                slot.mkdir()
                (slot / 'depth.bin').write_bytes(b'0' * 1000)
            step = self.steps.pop(0)
            return step(Path(exports_dir), listed, len(self.calls))

        def running(cli):
            return self.alive.pop(0) if self.alive else False

        def shutdown(cli):
            self.shutdowns += 1
            return True

        monkeypatch.setattr(ed, 'run_export', run_export)
        monkeypatch.setattr(ed, 'SettingsStore', lambda *a, **k: _Store())
        monkeypatch.setattr(RealityScanCLI, 'is_instance_running', running)
        monkeypatch.setattr(RealityScanCLI, 'shutdown_instance', shutdown)
        self.oracle = OracleSpy()
        monkeypatch.setattr(ed.export_oracle, 'verify_dir', self.oracle)
        self.monkeypatch = monkeypatch

    def main(self, *extra):
        project = self.tmp_path / 'Assembly.rsproj'
        project.write_bytes(b'p')
        names = self.tmp_path / 'components.names'
        names.write_text('\n'.join(self.names) + '\n', encoding='utf-8')
        self.monkeypatch.setattr(sys, 'argv', [
            'export_deliverables.py', '--project', str(project),
            '--exports', str(self.exports), '--names', str(names),
            '--log_dir', str(self.logs), *extra])
        return ed.main()

    def record(self):
        path = self.exports / ed.RECOVERY_RECORD
        return json.loads(path.read_text(encoding='utf-8'))['runs'][-1]


def crash(done: int, partial=True, errors=OOM_ERROR, trace_used=None):
    """A run that finishes the first `done` names, leaves the next one
    partial, and fails - with an OOM error, or as `errors` says."""
    def step(exports, names, call):
        for name in names[:done]:
            _complete(exports, name)
        if partial and len(names) > done:
            _partial(exports, names[done])
        log = 'log.txt'
        if trace_used is not None:
            log = _trace(exports.parent / 'logs', f'call{call}', trace_used)
        return WorkflowResult(False, 1, log, errors, [], 60.0)
    return step


def ok():
    def step(exports, names, call):
        for name in names:
            _complete(exports, name)
        return WorkflowResult(True, 0, 'log.txt', '', [], 60.0)
    return step


RELABEL_FLAGS = ('--relabel-to', CRS, '--relabel-reason', REASON)


def test_an_oom_crash_is_recovered_by_one_chunked_retry(
        tmp_path, monkeypatch, caplog):
    fake = FakeRelabel()
    monkeypatch.setattr(ed, 'relabel_tool', lambda: fake)
    run = Script(tmp_path, monkeypatch,
                 [crash(3), ok(), ok()], names=7, alive=[False, True])
    # One folder of the crashed run was relabelled already (a hand run):
    # it is skipped, as the NA167 resume skipped any folder with a record.
    with caplog.at_level(logging.INFO):
        first = run.steps[0]

        def crash_then_record(exports, names, call):
            result = first(exports, names, call)
            (exports / 'c1' / 'las' / 'hemisphere_relabel.json').write_text(
                '{}', encoding='utf-8')
            return result
        run.steps[0] = crash_then_record
        code = run.main('--flight-log', _log(tmp_path), *RELABEL_FLAGS)
    assert code == 0, caplog.text

    # Census and the brief touch: 3 finished before the crash on c3.
    rec = run.record()
    attempt = rec['attempts'][0]
    assert attempt['census'] == {'complete': ['c0', 'c1', 'c2'],
                                 'partial': ['c3'],
                                 'untouched': ['c4', 'c5', 'c6']}
    assert attempt['progress'] == ['c0', 'c1', 'c2']
    assert attempt['died_on'] == 'c3'
    assert attempt['classification']['oom'] is True
    assert '2147942414' in attempt['classification']['why']

    # The partial c3 was moved WHOLE, one level down, never deleted.
    (move,) = rec['moves']
    assert move['ok'] and move['component'] == 'c3' and move['files'] == 1
    aside = Path(move['to'])
    assert aside.parent == run.exports
    assert aside.name.startswith('_partial_c3_')
    assert (aside / 'c3' / 'obj' / 'c3.obj').read_bytes() == b'half'
    assert not (aside / 'obj').exists(), 'publish_batch would take it'

    # The retry: once, the first chunk no bigger than the 3 that finished,
    # then the default 16; each a whole run over its own names file.
    assert [c['names'] for c in run.calls] == [
        run.names, ['c3', 'c4', 'c5'], ['c6']]
    for chunk in run.calls[1:]:
        assert chunk['names_file'] != str(tmp_path / 'components.names')
        assert Path(chunk['names_file']).parent.parent == run.logs
    assert [c['names'] for c in rec['chunks']] == [['c3', 'c4', 'c5'],
                                                   ['c6']]
    assert [c['verdict'] for c in rec['chunks']] == [0, 0]

    # Cache cleared before EACH retry boot: contents gone, folder kept,
    # bytes counted; the live instance was asked to quit first.
    assert run.cache.is_dir()
    assert run.cache_at_boot == [[], [], []]
    clears = rec['cache_clears']
    assert [c['cleared'] for c in clears] == [True, True]
    assert all(c['bytes_freed'] == 1000 for c in clears)
    assert run.shutdowns == 1
    assert 'cleared: 1000 bytes' in caplog.text

    # The crashed run's 3 components: relabelled (the recorded folder
    # skipped) and verified; the chunks relabelled by their own judge.
    earlier = [(c['component'], c['folder']) for c in fake.calls
               if c['component'] in ('c0', 'c1', 'c2')]
    expected = [(n, k) for n in ('c0', 'c1', 'c2') for k in ed.EXPORT_KINDS
                if (n, k) != ('c1', 'las')]
    assert earlier == expected
    assert all((c['from'], c['to']) == (TWIN, CRS) for c in fake.calls)
    untailed = rec['untailed']
    assert untailed['skipped'] == ['c1/las']
    assert len(untailed['verified']) == 12 and not untailed['refused']
    verified = {(c['component'], c['folder']) for c in run.oracle.calls}
    assert {(n, k) for n in run.names for k in ed.EXPORT_KINDS} <= verified
    assert rec['exit_code'] == 0 and 'RECOVERED' in rec['outcome']


def test_a_crash_with_no_progress_fails_loudly_without_a_retry(
        tmp_path, monkeypatch, caplog):
    run = Script(tmp_path, monkeypatch, [crash(0)], names=4)
    with caplog.at_level(logging.INFO):
        code = run.main('--crs', CRS)
    assert code == ed.EXIT_OOM_NO_PROGRESS == 8
    assert len(run.calls) == 1, 'a retry would loop'
    assert 'EXPORT FAILED - out of memory, no progress' in caplog.text
    assert 'on c0' in caplog.text
    rec = run.record()
    assert rec['exit_code'] == 8 and rec['chunks'] == []
    assert rec['cache_clears'] == []
    assert [m['component'] for m in rec['moves']] == ['c0']
    assert not (run.exports / 'c0').exists()


def test_a_second_oom_fails_loudly_with_no_third_attempt(
        tmp_path, monkeypatch, caplog):
    fake = FakeRelabel()
    monkeypatch.setattr(ed, 'relabel_tool', lambda: fake)
    run = Script(tmp_path, monkeypatch,
                 [crash(2), crash(1, trace_used=502.60, errors='')],
                 names=6)
    with caplog.at_level(logging.INFO):
        code = run.main('--flight-log', _log(tmp_path), *RELABEL_FLAGS,
                        '--oom-chunk', '3')
    assert code == ed.EXIT_OOM_TWICE == 9
    assert len(run.calls) == 2, 'no third attempt'
    assert run.calls[1]['names'] == ['c2', 'c3']   # min(3, 2 finished)
    text = caplog.text
    assert 'EXPORT FAILED - out of memory twice' in text
    assert 'again on c3, in chunk 1 of 2' in text
    assert 'commit 502.60 of 502.64 GB' in text
    assert 'COMPLETE (3): c0, c1, c2' in text
    # Everything complete is relabelled before the failure: the crashed
    # run's c0, c1 and the crashed chunk's c2 (no tail ran on any).
    assert f'RELABELLED {CRS} (3): c0, c1, c2' in text
    # c2 was moved aside after the first crash and then finished by the
    # chunk; c3 is the chunk's own partial.
    assert [m['component'] for m in run.record()['moves']] == ['c2', 'c3']
    assert '_partial_c3_' in text
    rec = run.record()
    resume = rec['resume']
    assert resume['names'] == ['c3', 'c4', 'c5']
    assert Path(resume['names_file']).read_text().split() == resume['names']
    assert resume['command'] in text
    assert '--names' in resume['command']
    assert str(tmp_path / 'components.names') not in resume['command']
    assert '--relabel-to' in resume['command']
    assert rec['chunks'][0]['classification']['oom'] is True
    assert 'commit' in rec['chunks'][0]['classification']['why']
    assert rec['exit_code'] == 9


def test_no_oom_retry_keeps_the_old_failure(tmp_path, monkeypatch, caplog):
    run = Script(tmp_path, monkeypatch, [crash(3)], names=5)
    with caplog.at_level(logging.INFO):
        assert run.main('--crs', CRS, '--no-oom-retry') == 1
    assert len(run.calls) == 1
    assert 'export deliverables FAILED' in caplog.text
    assert not (run.exports / ed.RECOVERY_RECORD).exists()
    assert (run.exports / 'c3' / 'obj').is_dir(), 'nothing moved'
    assert run.cache_at_boot == [[]] and (run.cache / 'slot1').is_dir()


def test_a_failure_that_is_not_oom_keeps_the_old_failure(
        tmp_path, monkeypatch, caplog):
    run = Script(tmp_path, monkeypatch,
                 [crash(3, errors='process 8 finished with result code 1')],
                 names=5)
    with caplog.at_level(logging.INFO):
        assert run.main('--crs', CRS) == 1
    assert len(run.calls) == 1
    assert 'export deliverables FAILED' in caplog.text
    assert 'OUT OF MEMORY' not in caplog.text
    assert not (run.exports / ed.RECOVERY_RECORD).exists()
    assert (run.exports / 'c3' / 'obj').is_dir()


def test_an_unknown_cache_is_said_loudly_and_the_retry_still_runs(
        tmp_path, monkeypatch, caplog):
    run = Script(tmp_path, monkeypatch, [crash(2), ok()], names=3,
                 cache=False)
    with caplog.at_level(logging.INFO):
        assert run.main('--crs', CRS) == 0
    assert 'THE CACHE COULD NOT BE CLEARED' in caplog.text
    assert [c['names'] for c in run.calls][1] == ['c2']
    assert run.record()['cache_clears'][0]['cleared'] is False


def test_the_record_appends_and_never_overwrites(tmp_path, monkeypatch):
    run = Script(tmp_path, monkeypatch, [crash(0)], names=2)
    run.exports.mkdir()
    (run.exports / ed.RECOVERY_RECORD).write_text(
        json.dumps({'runs': [{'earlier': True}]}), encoding='utf-8')
    assert run.main('--crs', CRS) == ed.EXIT_OOM_NO_PROGRESS
    runs = json.loads((run.exports / ed.RECOVERY_RECORD).read_text())['runs']
    assert runs[0] == {'earlier': True} and len(runs) == 2


# ---------------------------------------------------------------------------
# The pieces
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('errors,used,oom', [
    (OOM_ERROR, None, True),
    ('HRESULT 0x8007000E', None, True),
    ('Processing failed: Out of memory.', None, True),
    ('', 502.60, True),          # NA167: 502.60 of 502.64 GB
    ('', 300.0, False),
    ('result code 2147942512', 300.0, False),   # disk full, not memory
])
def test_the_classifier(tmp_path, errors, used, oom):
    log = _trace(tmp_path, 's', used) if used is not None else None
    result = WorkflowResult(False, 1, log, errors, [], 1.0)
    assert ed.classify_failure(result)['oom'] is oom


def test_the_classifier_reads_the_workflow_log(tmp_path):
    log = tmp_path / 'output_s.txt'
    log.write_text('ERROR: process 8 finished with result code 2147942414\n')
    result = WorkflowResult(False, 1, str(log), '', [], 1.0)
    assert ed.classify_failure(result)['oom'] is True


@pytest.mark.parametrize('remaining,first,size,expected', [
    (10, 3, 16, [3, 7]),
    (40, 48, 16, [16, 16, 8]),
    (5, 0, 16, [1, 4]),
    (5, 2, 2, [2, 2, 1]),
    (0, 3, 16, []),
])
def test_the_chunk_plan(remaining, first, size, expected):
    names = [f'n{i}' for i in range(remaining)]
    chunks = ed.plan_chunks(names, first, size)
    assert [len(c) for c in chunks] == expected
    assert sum(chunks, []) == names


def test_the_cache_clear_never_touches_what_it_must_not(tmp_path, caplog):
    log = logging.getLogger('t')
    holder = tmp_path / 'cache'
    (holder / 'exports').mkdir(parents=True)
    (holder / 'exports' / 'keep.obj').write_bytes(b'x')
    with caplog.at_level(logging.ERROR):
        out = ed.clear_instance_cache(str(holder), logger=log,
                                      protected=(str(holder / 'exports'),))
    assert out['cleared'] is False and 'holds' in out['message']
    assert (holder / 'exports' / 'keep.obj').is_file()
    out = ed.clear_instance_cache(os.path.abspath(os.sep), logger=log)
    assert out['cleared'] is False and 'drive root' in out['message']
    out = ed.clear_instance_cache(str(tmp_path / 'absent'), logger=log)
    assert out['cleared'] is False
    assert 'COULD NOT BE CLEARED' in caplog.text


def test_a_partial_move_is_refused_when_its_target_exists(tmp_path):
    _partial(tmp_path, 'c0')
    (tmp_path / '_partial_c0_S').mkdir()
    out = ed.move_partial(str(tmp_path), 'c0', 'S', logging.getLogger('t'))
    assert out['ok'] is False and 'REFUSED' in out['message']
    assert (tmp_path / 'c0' / 'obj' / 'c0.obj').is_file()


def test_the_help_tells_the_operator_the_policy(capsys, monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['export_deliverables.py', '--help'])
    with pytest.raises(SystemExit):
        ed.main()
    out = ' '.join(capsys.readouterr().out.split())
    for phrase in ('out of memory twice', 'no progress', '--no-oom-retry',
                   '--oom-chunk', ed.RECOVERY_RECORD, '_partial_'):
        assert phrase in out
    out.encode('ascii')
