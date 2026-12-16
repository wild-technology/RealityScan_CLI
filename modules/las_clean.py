#!/usr/bin/env python3
"""Drop stray points from a RealityScan LAS export, audited and undoable.

WHEN THIS TOOL MAY BE USED. Only to remove a HANDFUL of stray points - dense
cloud outliers RealityScan wrote metres to tens of metres outside the dive -
whose presence stretches the LAS header bounds outside the nav envelope so
the export oracle (``coordinates-outside-crs``) and therefore
``modules.hemisphere_relabel`` refuse the folder. The incident: NA167 H2075
components 081 (918,016 points) and 087 (2,080,388 points), whose northing
ran 5-47 m outside the flight-log envelope padded 25 m (FINDINGS 2026-10-07
[NA167]); the owner decided "clean, then re-export/relabel". It is NEVER a
way to shrink a deliverable's real extent: a cloud whose real seafloor lies
outside the envelope means the envelope (wrong flight log, wrong frame) is
wrong, not the cloud. That is why more than ``--max-drop-fraction`` (0.1 %
by default) of a file's points dropped is a refusal, not a clean.

WHAT IS KEPT. A point is kept iff its scaled X, Y and Z lie inside the
flight log's envelope (``cesium_placement.nav_envelope_from_flight_log``)
padded by ``--pad`` on every side, the same three axes the oracle tests
(``cesium_placement._nav_score``: east, north and alt, each padded
``NAV_ENVELOPE_PAD_M``). Before anything is written the NEW header bounds
are judged by the oracle's own acceptance test (``_evidence_bounds`` +
``_score_as_global`` over the eight corners, as
``export_oracle._check_coordinates`` does); a clean the oracle would still
block is refused.

WHAT IS WRITTEN. Pure stdlib, LAS 1.2-1.4, point formats 0-10, records
copied verbatim by the record length AS WRITTEN. Changed: the header
min/max (recomputed from the kept points), the point counts (legacy where
the writer filled it, the 1.4 64-bit one), the returns-by-number arrays
(recounted from the kept records when the original arrays summed to the
count, else left as written), and the 1.3 waveform / 1.4 EVLR start offsets
when they point past the point data. Every other byte - header, VLRs,
EVLRs, trailing bytes - is identical. The new file goes to
``<name>.las.tmp`` (fsync), the original is kept as
``<name>.las.before_clean`` (never deleted by this tool) and the tmp is
moved into place. ``las_clean.json`` in the folder records everything;
``--undo`` restores the originals (only if the cleaned files are still
byte-for-byte what was written) and removes the record.

The ``.rsInfo`` sidecar of a RealityScan LAS carries the coordinate system,
coordinate type and matrix but no bounds or point count (checked on the
NA167 081/087 sidecars, 2026-10-07), so it is left unchanged.

Exit 0 done, 2 refused (nothing written), 4 usage, 1 undo/rollback
incomplete.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import itertools
import json
import os
import re
import struct
import sys
import time
from pathlib import Path

EXIT_OK = 0
EXIT_INCOMPLETE = 1
EXIT_REFUSED = 2
EXIT_USAGE = 4

TOOL = 'modules.las_clean'
RECORD_NAME = 'las_clean.json'
RECORD_VERSION = 1
TMP_SUFFIX = '.tmp'
BEFORE_SUFFIX = '.before_clean'
DEFAULT_MAX_DROP_FRACTION = 0.001
DROPPED_LISTED = 50

_CRS_RE = re.compile(r'\s*epsg:(32[67]\d\d)\s*', re.IGNORECASE)

# Point record format -> (minimum record length, byte of return number,
# return-number mask, number of return slots).
_FORMATS = {0: 20, 1: 28, 2: 26, 3: 34, 4: 57, 5: 63,
            6: 30, 7: 36, 8: 38, 9: 59, 10: 67}


class CleanError(RuntimeError):
    """A refusal: nothing was written."""


class _UsageError(Exception):
    pass


# --------------------------------------------------------------- header

def parse_header(data: bytes) -> dict:
    """The fields of a LAS 1.0-1.4 public header this tool reads or writes."""
    if len(data) < 227 or data[:4] != b'LASF':
        raise CleanError('not a LAS file (no "LASF" public header block)')
    major, minor = data[24], data[25]
    if major != 1 or minor > 4:
        raise CleanError(f'LAS version {major}.{minor} is not supported '
                         '(1.0-1.4 only)')
    h = {
        'version': (major, minor),
        'global_encoding': struct.unpack_from('<H', data, 6)[0],
        'header_size': struct.unpack_from('<H', data, 94)[0],
        'offset': struct.unpack_from('<I', data, 96)[0],
        'n_vlr': struct.unpack_from('<I', data, 100)[0],
        'format': data[104],
        'record_length': struct.unpack_from('<H', data, 105)[0],
        'legacy_count': struct.unpack_from('<I', data, 107)[0],
        'legacy_returns': list(struct.unpack_from('<5I', data, 111)),
        'scale': struct.unpack_from('<3d', data, 131),
        'offsets': struct.unpack_from('<3d', data, 155),
        'bounds': struct.unpack_from('<6d', data, 179),
        'waveform_start': None, 'evlr_start': None, 'n_evlr': None,
        'count64': None, 'returns64': None,
    }
    if h['format'] & 0x80 or h['format'] & 0x40:
        raise CleanError('the point records are compressed (LAZ); clean '
                         'only an uncompressed LAS')
    if h['format'] not in _FORMATS:
        raise CleanError(f'point data record format {h["format"]} is not '
                         'one of 0-10')
    if h['record_length'] < _FORMATS[h['format']]:
        raise CleanError(f'record length {h["record_length"]} is shorter '
                         f'than format {h["format"]} needs')
    if h['header_size'] < 227 or h['offset'] < h['header_size']:
        raise CleanError('header size / offset to point data inconsistent')
    if minor >= 3 and h['header_size'] >= 235:
        h['waveform_start'] = struct.unpack_from('<Q', data, 227)[0]
    if minor >= 4:
        if h['header_size'] < 375:
            raise CleanError('LAS 1.4 header shorter than 375 bytes')
        h['evlr_start'] = struct.unpack_from('<Q', data, 235)[0]
        h['n_evlr'] = struct.unpack_from('<I', data, 243)[0]
        h['count64'] = struct.unpack_from('<Q', data, 247)[0]
        h['returns64'] = list(struct.unpack_from('<15Q', data, 255))
    count = h['legacy_count']
    if minor >= 4 and (count == 0 or h['format'] >= 6):
        count = h['count64']
    h['count'] = count
    end = h['offset'] + count * h['record_length']
    if end > len(data):
        raise CleanError(f'header promises {count:,} points ending at byte '
                         f'{end:,}; the file is {len(data):,} bytes')
    h['point_end'] = end
    return h


def _return_slot(fmt: int, flags: int) -> int:
    return (flags & 0x0F) if fmt >= 6 else (flags & 0x07)


# ------------------------------------------------------------- envelope

def inside(x: float, y: float, z: float, envelope: dict, pad: float) -> bool:
    """The per-point form of ``cesium_placement._nav_score``: inside the
    envelope padded ``pad`` on east, north and alt (each key present)."""
    for value, key in ((x, 'east'), (y, 'north'), (z, 'alt')):
        if key not in envelope:
            continue
        low, high = envelope[key]
        if not (low - pad <= value <= high + pad):
            return False
    return True


def outside_by(x: float, y: float, z: float, envelope: dict,
               pad: float) -> float:
    """Metres the point lies beyond the padded envelope (largest axis)."""
    worst = 0.0
    for value, key in ((x, 'east'), (y, 'north'), (z, 'alt')):
        if key not in envelope:
            continue
        low, high = envelope[key]
        worst = max(worst, (low - pad) - value, value - (high + pad))
    return worst


def oracle_verdict(low, high, crs: str, envelope: dict) -> tuple[bool, str]:
    """The export oracle's acceptance test on header bounds, exactly as
    ``export_oracle._check_coordinates`` applies it (eight corners)."""
    import numpy as np
    from modules import cesium_placement as cp

    corners = np.array(list(itertools.product(*zip(low, high))),
                       dtype='float64')
    try:
        bounds = cp._evidence_bounds(crs, envelope)
        score = cp._score_as_global(corners, crs, bounds, envelope)
        evidence = cp._evidence_name(crs, bounds, envelope)
    except Exception as exc:     # PlacementError, ProjError
        return False, f'cannot be checked: {exc}'
    return score >= cp._ACCEPT_FRACTION, f'score {score:.4f} against {evidence}'


# ----------------------------------------------------------------- plan

def _sha256(data) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(8 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def clean_bytes(data: bytes, envelope: dict, pad: float) -> dict:
    """Plan the clean of one LAS held in memory; returns the new bytes and
    what changed. Nothing is written."""
    h = parse_header(data)
    fmt, rl, off, n = h['format'], h['record_length'], h['offset'], h['count']
    sx, sy, sz = h['scale']
    ox, oy, oz = h['offsets']
    unpack = struct.Struct('<3i').unpack_from
    keep_runs: list[list[int]] = []
    dropped: list[dict] = []
    n_dropped = 0
    lo = [float('inf')] * 3
    hi = [float('-inf')] * 3
    slots = [0] * 15
    run_start = None
    pos = off
    for index in range(n):
        xi, yi, zi = unpack(data, pos)
        x, y, z = xi * sx + ox, yi * sy + oy, zi * sz + oz
        if inside(x, y, z, envelope, pad):
            if run_start is None:
                run_start = pos
            if x < lo[0]: lo[0] = x
            if x > hi[0]: hi[0] = x
            if y < lo[1]: lo[1] = y
            if y > hi[1]: hi[1] = y
            if z < lo[2]: lo[2] = z
            if z > hi[2]: hi[2] = z
            slot = _return_slot(fmt, data[pos + 14])
            if 1 <= slot <= 15:
                slots[slot - 1] += 1
        else:
            if run_start is not None:
                keep_runs.append([run_start, pos])
                run_start = None
            n_dropped += 1
            if len(dropped) < DROPPED_LISTED:
                dropped.append({'index': index, 'x': x, 'y': y, 'z': z,
                                'outside_m': round(outside_by(
                                    x, y, z, envelope, pad), 3)})
        pos += rl
    if run_start is not None:
        keep_runs.append([run_start, pos])
    kept = n - n_dropped
    result = {'header': h, 'points_before': n, 'points_after': kept,
              'dropped': n_dropped, 'dropped_points': dropped,
              'bounds_before': {'low': [h['bounds'][1], h['bounds'][3],
                                        h['bounds'][5]],
                                'high': [h['bounds'][0], h['bounds'][2],
                                         h['bounds'][4]]},
              'notes': []}
    if n_dropped == 0 or kept == 0:
        result['data'] = None
        result['bounds_after'] = None if kept == 0 else result['bounds_before']
        return result
    result['bounds_after'] = {'low': lo, 'high': hi}
    shrink = n_dropped * rl
    header = bytearray(data[:off])
    if h['legacy_count'] != 0:
        struct.pack_into('<I', header, 107, kept)
    legacy_ok = sum(h['legacy_returns']) == n
    if h['legacy_count'] != 0 and legacy_ok:
        struct.pack_into('<5I', header, 111, *slots[:5])
    elif any(h['legacy_returns']):
        result['notes'].append('legacy returns-by-number did not sum to the '
                               'point count; left as written')
    struct.pack_into('<6d', header, 179, hi[0], lo[0], hi[1], lo[1],
                     hi[2], lo[2])
    if h['waveform_start'] and h['waveform_start'] >= h['point_end']:
        struct.pack_into('<Q', header, 227, h['waveform_start'] - shrink)
    if h['version'][1] >= 4:
        if h['evlr_start'] and h['evlr_start'] >= h['point_end']:
            struct.pack_into('<Q', header, 235, h['evlr_start'] - shrink)
        struct.pack_into('<Q', header, 247, kept)
        if sum(h['returns64']) == n:
            struct.pack_into('<15Q', header, 255, *slots)
        elif any(h['returns64']):
            result['notes'].append('extended returns-by-number did not sum '
                                   'to the point count; left as written')
    parts = [bytes(header)]
    parts.extend(data[a:b] for a, b in keep_runs)
    parts.append(data[h['point_end']:])
    result['data'] = b''.join(parts)
    return result


# --------------------------------------------------------------- record

def _record_path(directory: Path) -> Path:
    return directory / RECORD_NAME


def _las_files(directory: Path) -> list[Path]:
    return sorted(p for p in directory.iterdir()
                  if p.is_file() and p.suffix.lower() == '.las')


def _envelope_json(envelope: dict) -> dict:
    return {k: list(v) for k, v in envelope.items()}


def clean_directory(directory: Path, *, envelope: dict, crs: str,
                    reason: str, pad: float | None = None,
                    max_drop_fraction: float = DEFAULT_MAX_DROP_FRACTION,
                    dry_run: bool = False, flight_log: str | None = None,
                    when: str | None = None, log=print) -> dict:
    """Clean every LAS in ``directory`` that holds stray points. Raises
    :class:`CleanError` (nothing written) on any refusal."""
    from modules import cesium_placement as cp

    directory = Path(directory)
    if pad is None:
        pad = cp.NAV_ENVELOPE_PAD_M
    if not _CRS_RE.fullmatch(crs or ''):
        raise CleanError(f'--crs {crs!r} is not a WGS 84 UTM code '
                         '(epsg:326NN or epsg:327NN)')
    if not directory.is_dir():
        raise CleanError(f'{directory} is not a folder')
    if _record_path(directory).exists():
        raise CleanError(f'{directory} already holds {RECORD_NAME}: it was '
                         f'cleaned already. Run python -m {TOOL} '
                         f'"{directory}" --undo first to clean again.')
    leftovers = [p for p in directory.iterdir()
                 if p.name.lower().endswith('.las' + TMP_SUFFIX)
                 or p.name.lower().endswith('.las' + BEFORE_SUFFIX)]
    if leftovers:
        raise CleanError(f'{", ".join(p.name for p in leftovers)} already in '
                         f'{directory} with no {RECORD_NAME}: a previous '
                         'clean did not finish. Inspect by hand.')
    files = _las_files(directory)
    if not files:
        raise CleanError(f'no .las file in {directory}')
    plans = []
    for las in files:
        if cp.find_rsinfo(las) is None:
            raise CleanError(f'{las.name} has no .rsInfo sidecar beside it, '
                             'so it is not a RealityScan export this tool '
                             'may edit')
        data = las.read_bytes()
        plan = clean_bytes(data, envelope, pad)
        plan['path'] = las
        plan['sha256_before'] = _sha256(data)
        plans.append(plan)
        log(f'{las.name}: {plan["points_before"]:,} points, '
            f'{plan["dropped"]:,} outside the envelope padded {pad:g} m')
    for plan in plans:
        n, d = plan['points_before'], plan['dropped']
        if d and d > max_drop_fraction * n:
            raise CleanError(
                f'{plan["path"].name}: {d:,} of {n:,} points '
                f'({100.0 * d / n:.4f} %) lie outside the envelope, more than '
                f'{100.0 * max_drop_fraction:g} %. That is not a few stray '
                'points but a real extent (or the wrong flight log / CRS); '
                'this tool never shrinks a deliverable.')
    if not any(p['dropped'] for p in plans):
        raise CleanError('no point lies outside the padded envelope: there '
                         'is nothing to clean')
    for plan in plans:
        after = plan['bounds_after']
        ok, why = oracle_verdict(after['low'], after['high'], crs, envelope)
        plan['oracle_after'] = why
        if not ok:
            raise CleanError(f'{plan["path"].name}: after the clean the header '
                             f'bounds would still fail the export oracle '
                             f'under {crs} ({why}); nothing written')
    files_out = []
    for plan in plans:
        entry = {'file': plan['path'].name,
                 'points_before': plan['points_before'],
                 'points_after': plan['points_after'],
                 'dropped': plan['dropped'],
                 'dropped_points': plan['dropped_points'],
                 'bounds_before': plan['bounds_before'],
                 'bounds_after': plan['bounds_after'],
                 'oracle_after': plan['oracle_after'],
                 'sha256_before': plan['sha256_before'],
                 'sha256_after': (_sha256(plan['data']) if plan['data']
                                  else plan['sha256_before']),
                 'changed': plan['data'] is not None,
                 'notes': plan['notes']}
        files_out.append(entry)
    record = {'tool': TOOL, 'version': RECORD_VERSION, 'status': 'complete',
              'date': when or time.strftime('%Y-%m-%d %H:%M:%S %z'),
              'user': _user(), 'reason': reason, 'crs': crs, 'pad_m': pad,
              'max_drop_fraction': max_drop_fraction,
              'flight_log': flight_log, 'envelope': _envelope_json(envelope),
              'rsinfo': 'carries no bounds or point count; left unchanged',
              'files': files_out}
    if dry_run:
        return {'ok': True, 'dry_run': True, 'record': record}
    _apply(directory, plans, record)
    return {'ok': True, 'dry_run': False, 'record': record}


def _apply(directory: Path, plans: list[dict], record: dict) -> None:
    changing = [p for p in plans if p['data'] is not None]
    temps = []
    try:
        for plan in changing:
            tmp = plan['path'].with_name(plan['path'].name + TMP_SUFFIX)
            temps.append(tmp)
            with tmp.open('wb') as handle:
                handle.write(plan['data'])
                handle.flush()
                os.fsync(handle.fileno())
    except BaseException:
        for tmp in temps:
            tmp.unlink(missing_ok=True)
        raise
    record_path = _record_path(directory)
    record['status'] = 'in-progress'
    _write_json(record_path, record)
    done = []
    try:
        for plan, tmp in zip(changing, temps):
            path = plan['path']
            before = path.with_name(path.name + BEFORE_SUFFIX)
            os.replace(path, before)
            done.append((path, before, tmp))
            os.replace(tmp, path)
    except BaseException as exc:
        failed = []
        for path, before, tmp in reversed(done):
            try:
                if before.exists():
                    os.replace(before, path)
                tmp.unlink(missing_ok=True)
            except OSError:
                failed.append(str(path))
        for tmp in temps:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                failed.append(str(tmp))
        if not failed:
            record_path.unlink(missing_ok=True)
            raise CleanError(f'the clean failed and was rolled back: {exc}')
        raise RuntimeError(f'rollback incomplete for {failed}: {exc}; run '
                           f'--undo') from exc
    record['status'] = 'complete'
    _write_json(record_path, record)


def _write_json(path: Path, record: dict) -> None:
    tmp = path.with_name(path.name + TMP_SUFFIX)
    with tmp.open('w', encoding='utf-8') as handle:
        json.dump(record, handle, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def _user() -> str | None:
    try:
        return getpass.getuser()
    except Exception:
        return None


def undo_directory(directory: Path, log=print) -> dict:
    """Restore every cleaned LAS from ``.before_clean`` and remove the
    record. A cleaned file that changed since (e.g. relabelled afterwards)
    is refused: undo that change first."""
    directory = Path(directory)
    record_path = _record_path(directory)
    if not record_path.is_file():
        raise CleanError(f'no {RECORD_NAME} in {directory}: nothing to undo')
    record = json.loads(record_path.read_text(encoding='utf-8'))
    if record.get('tool') != TOOL:
        raise CleanError(f'{record_path} was not written by {TOOL}')
    steps = []
    for entry in record['files']:
        if not entry.get('changed'):
            continue
        path = directory / entry['file']
        before = path.with_name(path.name + BEFORE_SUFFIX)
        tmp = path.with_name(path.name + TMP_SUFFIX)
        if not before.is_file():
            if path.is_file() and _sha256_file(path) == entry['sha256_before']:
                tmp.unlink(missing_ok=True)
                continue    # never moved (interrupted clean)
            raise CleanError(f'{before.name} is missing; cannot restore '
                             f'{path.name}')
        if _sha256_file(before) != entry['sha256_before']:
            raise CleanError(f'{before.name} is not the recorded original '
                             '(sha256 differs); restore by hand')
        if path.is_file() and _sha256_file(path) != entry['sha256_after']:
            raise CleanError(f'{path.name} changed after the clean (sha256 '
                             'differs from the record - relabelled?); undo '
                             'that change first')
        steps.append((path, before, tmp))
    failed = []
    restored = []
    for path, before, tmp in steps:
        try:
            os.replace(before, path)
            tmp.unlink(missing_ok=True)
            restored.append(path.name)
            log(f'{path.name}: restored')
        except OSError as exc:
            failed.append(f'{path.name}: {exc}')
    for entry in record['files']:
        (directory / (entry['file'] + TMP_SUFFIX)).unlink(missing_ok=True)
    if failed:
        return {'ok': False, 'partial': True, 'restored': restored,
                'failed': failed}
    record_path.unlink()
    return {'ok': True, 'restored': restored}


# ------------------------------------------------------------------ CLI

class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _UsageError(message)


def _ascii(text: str) -> str:
    return text.encode('ascii', 'replace').decode('ascii')


def _reason(text, env_name):
    if env_name is None:
        return text
    if text is not None:
        raise _UsageError('give the reason once: --reason or --reason-env')
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', env_name):
        raise _UsageError(f'--reason-env "{env_name}" is not a variable name')
    value = os.environ.get(env_name)
    if not (value or '').strip():
        raise _UsageError(f'--reason-env {env_name} is unset or blank')
    return value


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(prog=f'python -m {TOOL}', description=__doc__.split(
        '\n')[0] + ' Exit 0 done, 2 refused, 4 usage, 1 incomplete.')
    parser.add_argument('directory')
    parser.add_argument('--flight-log')
    parser.add_argument('--crs', help='epsg:326NN or epsg:327NN, the CRS '
                        'the coordinates are judged in (as the oracle does)')
    parser.add_argument('--pad', type=float, default=None,
                        help='metres (default: the oracle\'s, 25)')
    parser.add_argument('--max-drop-fraction', type=float,
                        default=DEFAULT_MAX_DROP_FRACTION)
    parser.add_argument('--reason')
    parser.add_argument('--reason-env', metavar='NAME')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--undo', action='store_true')
    parser.add_argument('--json', action='store_true')
    log = (lambda *_: None)
    try:
        args = parser.parse_args(argv)
        log = (lambda *_: None) if args.json else (
            lambda text: print(_ascii(text)))
        if args.undo:
            extra = [f for f, v in (('--flight-log', args.flight_log),
                                    ('--crs', args.crs), ('--pad', args.pad),
                                    ('--reason', args.reason),
                                    ('--reason-env', args.reason_env),
                                    ('--dry-run', args.dry_run)) if v]
            if extra:
                raise _UsageError(f'--undo takes the folder only; drop '
                                  f'{", ".join(extra)}')
        else:
            reason = _reason(args.reason, args.reason_env)
            missing = [f for f, v in (('--flight-log', args.flight_log),
                                      ('--crs', args.crs),
                                      ('--reason', reason)) if not v]
            if missing:
                raise _UsageError(f'{", ".join(missing)} required')
            if not _CRS_RE.fullmatch(args.crs):
                raise _UsageError('--crs must be epsg:326NN or epsg:327NN')
            if not 0.0 < args.max_drop_fraction < 1.0:
                raise _UsageError('--max-drop-fraction must be in (0, 1)')
            if args.pad is not None and args.pad < 0:
                raise _UsageError('--pad must be >= 0')
            from modules import cesium_placement as cp
            try:
                envelope = cp.nav_envelope_from_flight_log(
                    Path(args.flight_log))
            except (OSError, cp.PlacementError) as exc:
                raise _UsageError(f'--flight-log unusable: {exc}') from exc
    except _UsageError as exc:
        print(_ascii(f'las clean: usage error: {exc}'), file=sys.stderr)
        return EXIT_USAGE
    try:
        if args.undo:
            result = undo_directory(Path(args.directory), log=log)
        else:
            result = clean_directory(
                Path(args.directory), envelope=envelope, crs=args.crs,
                reason=reason, pad=args.pad,
                max_drop_fraction=args.max_drop_fraction,
                dry_run=args.dry_run, flight_log=args.flight_log, log=log)
    except CleanError as exc:
        result = {'ok': False, 'refused': str(exc)}
    except RuntimeError as exc:
        result = {'ok': False, 'partial': True, 'error': str(exc)}
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    elif not result['ok']:
        print(_ascii(f'las clean: {result.get("refused") or result}'))
    else:
        rec = result.get('record')
        if rec:
            for f in rec['files']:
                print(_ascii(f'{f["file"]}: {f["points_before"]:,} -> '
                             f'{f["points_after"]:,} ({f["dropped"]} '
                             f'dropped); oracle after: {f["oracle_after"]}'))
            print('dry run: nothing written' if result['dry_run']
                  else f'cleaned; record {RECORD_NAME}')
        else:
            print('undone')
    if result.get('partial'):
        return EXIT_INCOMPLETE
    return EXIT_OK if result['ok'] else EXIT_REFUSED


if __name__ == '__main__':
    sys.exit(main())
