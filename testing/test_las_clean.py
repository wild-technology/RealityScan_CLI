"""modules.las_clean on synthetic LAS 1.2 (format 2, the layout RealityScan
2.2 wrote for NA167 081/087: 227-byte header, 2 LASF_Projection VLRs, offset
471, 26-byte records) and LAS 1.4 (format 7, with an EVLR)."""
import hashlib
import json
import struct

import pytest

from modules import cesium_placement as cp
from modules import las_clean as lc

ENV = {'east': (383800.0, 384100.0), 'north': (627000.0, 627300.0),
       'alt': (-1200.0, -1050.0)}
CRS = 'epsg:32653'
SCALE = (0.001, 0.001, 0.001)
OFFS = (383900.0, 627100.0, -1100.0)
TRAILER = b'TRAILING-BYTES'


def _vlr(record_id, payload):
    return (struct.pack('<H16sHH32s', 0, b'LASF_Projection', record_id,
                        len(payload), b'desc') + payload)


def _point(fmt, rl, x, y, z, i):
    xi, yi, zi = (round((v - o) / s) for v, o, s in zip((x, y, z), OFFS,
                                                        SCALE))
    base = struct.pack('<3iH', xi, yi, zi, i & 0xFFFF)
    if fmt < 6:
        rest = bytes([0x09, 2, 0, 0]) + struct.pack('<H', 7)
    else:
        rest = bytes([0x11, 0, 2, 0]) + struct.pack('<hH', 0, 7)
    body = base + rest
    return body + bytes((i * 7 + k) % 251 for k in range(rl - len(body)))


def _bounds(points):
    xs, ys, zs = zip(*points)
    return (max(xs), min(xs), max(ys), min(ys), max(zs), min(zs))


def make_las(path, points, version=2, with_sidecar=True):
    if version == 2:
        fmt, rl, hs = 2, 26, 227
    else:
        fmt, rl, hs = 7, 36, 375
    vlrs = _vlr(34735, b'\x01\x00' * 30) + _vlr(34736, b'\x00' * 40)
    offset = hs + len(vlrs)
    h = bytearray(hs)
    h[0:4] = b'LASF'
    h[8:24] = bytes(range(16))
    h[24], h[25] = 1, version
    h[26:58] = b'Microsoft Windows'.ljust(32, b'\0')
    h[58:90] = b'CaptureReality'.ljust(32, b'\0')
    struct.pack_into('<HHHIIBH', h, 90, 279, 2026, hs, offset, 2, fmt, rl)
    n = len(points)
    struct.pack_into('<I', h, 107, n if version == 2 else 0)
    struct.pack_into('<5I', h, 111, *((n, 0, 0, 0, 0) if version == 2
                                      else (0,) * 5))
    struct.pack_into('<3d3d', h, 131, *SCALE, *OFFS)
    struct.pack_into('<6d', h, 179, *_bounds(points))
    recs = b''.join(_point(fmt, rl, *p, i) for i, p in enumerate(points))
    evlr = b''
    if version == 4:
        evlr = struct.pack('<H16sHQ32s', 0, b'TEST', 1, 6, b'e') + b'EVLR!!'
        struct.pack_into('<QQIQ', h, 227, 0, offset + len(recs), 1, n)
        rets = [0] * 15
        rets[0] = n
        struct.pack_into('<15Q', h, 255, *rets)
    data = bytes(h) + vlrs + recs + (evlr if version == 4 else TRAILER)
    path.write_bytes(data)
    if with_sidecar:
        path.with_name(path.name + '.rsInfo').write_text(
            '<Model globalCoordinateSystemName="epsg:32753" '
            'exportCoordinateSystemType="1"/>')
    return data


def _cloud(n_good=3000, strays=((383950.0, 627340.0, -1100.0),
                                (383950.0, 626940.0, -1100.0))):
    pts = [(383850.0 + (i % 50) * 4.0, 627020.0 + (i // 50) * 4.0,
            -1150.0 + (i % 7)) for i in range(n_good)]
    for k, s in enumerate(strays):
        pts.insert(100 + k * 997, s)
    return pts


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _run(folder, **kw):
    kw.setdefault('envelope', ENV)
    kw.setdefault('crs', CRS)
    kw.setdefault('reason', 'test')
    return lc.clean_directory(folder, log=lambda *_: None, **kw)


@pytest.mark.parametrize('version', [2, 4])
def test_clean_and_undo(tmp_path, version):
    las = tmp_path / 'm.las'
    pts = _cloud()
    original = make_las(las, pts, version)
    sha0 = _sha(las)
    result = _run(tmp_path)
    assert result['ok']
    new = las.read_bytes()
    h = lc.parse_header(new)
    kept = [p for p in pts if lc.inside(*p, ENV, 25.0)]
    assert h['count'] == len(kept) == len(pts) - 2
    if version == 2:
        assert h['legacy_count'] == len(kept)
        assert h['legacy_returns'] == [len(kept), 0, 0, 0, 0]
    else:
        assert h['legacy_count'] == 0
        assert h['returns64'][0] == len(kept)
        assert h['evlr_start'] == h['point_end']
        assert new[h['evlr_start']:] == original[-(len(new) - h['point_end']):]
        assert new.endswith(b'EVLR!!')
    hx, lx, hy, ly, hz, lz = h['bounds']
    assert ly == pytest.approx(min(p[1] for p in kept), abs=1e-6)
    assert hy == pytest.approx(max(p[1] for p in kept), abs=1e-6)
    # Bytes outside the intended fields are identical.
    o = lc.parse_header(original)
    off = o['offset']
    changed = set(range(107, 131)) | set(range(179, 227))
    if version == 4:
        changed |= set(range(235, 243)) | set(range(247, 375))
    assert all(new[i] == original[i] for i in range(off) if i not in changed)
    rl = o['record_length']
    recs = [original[off + i * rl: off + (i + 1) * rl]
            for i, p in enumerate(pts) if lc.inside(*p, ENV, 25.0)]
    assert new[off:h['point_end']] == b''.join(recs)
    if version == 2:
        assert new.endswith(TRAILER)
    before = tmp_path / 'm.las.before_clean'
    assert _sha(before) == sha0
    record = json.loads((tmp_path / lc.RECORD_NAME).read_text())
    f = record['files'][0]
    assert f['points_before'] == len(pts) and f['dropped'] == 2
    assert f['sha256_before'] == sha0 and f['sha256_after'] == _sha(las)
    assert all(d['outside_m'] > 0 for d in f['dropped_points'])
    assert record['pad_m'] == cp.NAV_ENVELOPE_PAD_M
    assert not (tmp_path / 'm.las.tmp').exists()
    assert lc.undo_directory(tmp_path, log=lambda *_: None)['ok']
    assert _sha(las) == sha0
    assert not (tmp_path / lc.RECORD_NAME).exists()
    assert not before.exists()


def test_dry_run_writes_nothing(tmp_path):
    make_las(tmp_path / 'm.las', _cloud())
    snap = {p.name: _sha(p) for p in tmp_path.iterdir()}
    result = _run(tmp_path, dry_run=True)
    assert result['ok'] and result['record']['files'][0]['dropped'] == 2
    assert {p.name: _sha(p) for p in tmp_path.iterdir()} == snap


def _refused(tmp_path, **kw):
    snap = {p.name: _sha(p) for p in tmp_path.iterdir()}
    with pytest.raises(lc.CleanError) as exc:
        _run(tmp_path, **kw)
    assert {p.name: _sha(p) for p in tmp_path.iterdir()} == snap
    return str(exc.value)


def test_refuses_zero_drops(tmp_path):
    make_las(tmp_path / 'm.las', _cloud(strays=()))
    assert 'nothing to clean' in _refused(tmp_path)


def test_refuses_no_sidecar(tmp_path):
    make_las(tmp_path / 'm.las', _cloud(), with_sidecar=False)
    assert 'rsInfo' in _refused(tmp_path)


def test_refuses_existing_record(tmp_path):
    make_las(tmp_path / 'm.las', _cloud())
    _run(tmp_path)
    assert 'already' in _refused(tmp_path)


def test_drop_fraction_threshold(tmp_path):
    # 3 strays in 3003 points is 0.0999 % - allowed; 4 in 3004 is not.
    s = (383950.0, 627340.0, -1100.0)
    make_las(tmp_path / 'm.las', _cloud(n_good=3000, strays=(s,) * 3))
    assert _run(tmp_path, dry_run=True)['ok']
    other = tmp_path / 'b'
    other.mkdir()
    make_las(other / 'm.las', _cloud(n_good=3000, strays=(s,) * 4))
    assert 'more than' in _refused(other)


def test_refuses_when_oracle_still_blocks(tmp_path):
    make_las(tmp_path / 'm.las', _cloud())
    # Wrong hemisphere: northing 627 km is not inside UTM 53 SOUTH.
    assert 'oracle' in _refused(tmp_path, crs='epsg:32753')
    # A pad wider than the oracle's keeps a point the oracle refuses.
    other = tmp_path / 'b'
    other.mkdir()
    make_las(other / 'm.las', _cloud(strays=((383950.0, 627330.0, -1100.0),
                                            (383950.0, 627400.0, -1100.0))))
    assert 'oracle' in _refused(other, pad=60.0)


def test_undo_refuses_changed_file(tmp_path):
    make_las(tmp_path / 'm.las', _cloud())
    _run(tmp_path)
    with (tmp_path / 'm.las').open('r+b') as h:
        h.seek(300)
        h.write(b'X')
    with pytest.raises(lc.CleanError):
        lc.undo_directory(tmp_path, log=lambda *_: None)


def test_inside_matches_oracle_nav_score():
    import numpy as np
    for p in [(383800.0 - 25.0, 627100.0, -1100.0), (383774.9, 627100, -1100),
              (383900, 627325.0, -1100), (383900, 627325.1, -1100),
              (383900, 627100, -1226.0), (383900, 627100, -1000.0)]:
        score = cp._nav_score(np.array([p], dtype='float64'), ENV)
        assert lc.inside(*p, ENV, cp.NAV_ENVELOPE_PAD_M) == (score == 1.0)


def test_uses_oracle_functions(monkeypatch, tmp_path):
    calls = []
    real = cp._score_as_global
    monkeypatch.setattr(cp, '_score_as_global',
                        lambda *a: calls.append(a) or real(*a))
    make_las(tmp_path / 'm.las', _cloud())
    _run(tmp_path, dry_run=True)
    assert calls
    from modules import export_oracle as eo
    assert eo.cp is cp


def test_cli(tmp_path):
    make_las(tmp_path / 'm.las', _cloud())
    log = tmp_path / 'nav.txt'
    log.write_text('name;x;y;z\na;383800;627000;-1200\nb;384100;627300;-1050\n')
    d = str(tmp_path)
    assert lc.main([d, '--flight-log', str(log), '--crs', CRS]) == 4
    assert lc.main([d, '--undo', '--crs', CRS]) == 4
    assert lc.main([d, '--flight-log', str(log), '--crs', CRS,
                    '--reason', 'r', '--dry-run', '--json']) == 0
    assert not (tmp_path / lc.RECORD_NAME).exists()
    assert lc.main([d, '--flight-log', str(log), '--crs', CRS,
                    '--reason', 'r']) == 0
    assert lc.main([d, '--flight-log', str(log), '--crs', CRS,
                    '--reason', 'r']) == 2
    assert lc.main([d, '--undo']) == 0
