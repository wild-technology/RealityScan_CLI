#!/usr/bin/env python3
"""Mesh topology - is an exported mesh manifold, answered from the file.

RealityScan's Check Topology (MESH & COLOR > Analyze) reports non-manifold
edges, non-manifold vertices and holes, and it has NO CLI command
(docs/rs-reference/02 "Check Integrity / Check Topology", 10 sec. 6.2;
FINDINGS 2026-07-23). The repair half has one - the recipe's manifold step,
-closeHoles then -cleanModel - but nothing records whether it worked, and
the owner's deliverable (2026-10-03: "smallest manifold mesh and
reprojected") is defined by it. So "is this deliverable manifold?" is
answered here, from the exported OBJ or PLY, by reading every face. No
RealityScan, no network, no registry; files are only ever opened for
reading.

    python -m modules.mesh_topology <file|dir> [--json]

Exit 0 every mesh read is manifold; 2 at least one mesh (or by-parts set)
is not; 4 usage - bad arguments, a mesh file that cannot be read or whose
format this reader does not parse (FBX, glTF, DAE), a by-parts set that
cannot be judged as one model (BY-PARTS SETS), or a folder holding no
mesh. Nothing checked is not a pass. A file with no face at all (a point
cloud PLY) has no topology and is listed as skipped.

WHAT IS COUNTED - by vertex INDEX: within one file two vertex records at the
same coordinates are two vertices (RealityScan writes one record per
position; the probe's 048 OBJ uses all 1,740,295 of its records).
  vertices          the file's vertex records (OBJ "v" lines, the PLY
                    vertex element).
  faces             every face record. Polygons are KEPT as polygons, not
                    triangulated: a quad has four edges, and the diagonal
                    a triangulation would invent - always interior, always
                    manifold - is no edge. ``polygons`` counts faces by
                    corner count. RealityScan writes triangles (the 048 OBJ
                    and PLY of the export-frame probe hold nothing else).
  degenerate faces  a face naming one vertex twice. It has no area and
                    every consumer that welds or renders drops it, so it is
                    counted here and left out of EVERY count below (edges,
                    fans, components, duplicates, orientation, the verdict):
                    otherwise one sliver (a, a, b) would turn edge a-b into
                    a non-manifold edge that no viewer shows.
  duplicate faces   a face naming the same vertex SET as another (either
                    winding); counted once per extra copy. Each copy also
                    makes its edges sides of three or more faces.
  edges             distinct undirected vertex pairs that are a side of a
                    face.
  boundary edges    sides of exactly one face. Boundary LOOPS are the
                    connected groups of boundary edges - the holes, plus
                    the outer rim of an open surface. Loops that touch at
                    a vertex are one group (``loop_pinch_vertices`` counts
                    where); ``largest_loops`` gives the biggest groups'
                    edge counts.
  non-manifold edges  sides of more than two faces.
  non-manifold vertices  a vertex whose faces form more than one FAN: the
                    faces around it, joined through the edges they share
                    at it, fall apart into separate groups (a bow-tie or
                    pinch: two cones touching at their tips). Joined
                    through ANY shared edge, so a vertex on a non-manifold
                    edge is counted under the edge, not here (libigl's
                    is_vertex_manifold convention): the two counts never
                    double-count one defect.
  inconsistent edges  an interior edge (two faces) that both faces traverse
                    in the same direction: one of them is wound the other
                    way. Not part of the verdict (a flipped face is still a
                    surface) but a renderer culls it.
  components        groups of faces connected through shared vertices
                    (``largest_components`` in faces).
  isolated vertices vertex records no non-degenerate face uses.
  euler characteristic  V - E + F over used vertices, edges and
                    non-degenerate faces (2 for a closed sphere-like
                    component, 1 for a disc).

VERDICT
  manifold   = 0 non-manifold edges AND 0 non-manifold vertices. Holes are
               allowed: an open surface is manifold with boundary.
  watertight = manifold AND 0 boundary edges.

BY-PARTS SETS
A by-parts export (``<stem>_NNNNNNN.<ext>``, export_oracle.PART_RE) is ONE
model split into files, and RealityScan writes every part with vertex
records of its own: the seam between two parts is a boundary of BOTH parts
by construction, so a part's boundary edges are not holes on their own -
and a seam vertex can even look PINCHED inside one part, when the part's
faces round it are joined only through faces of the next part (a cube cut
into a band and two lids, the band missing one triangle: test_mesh_topology
test_a_seam_vertex_pinched_within_its_part_is_not_a_defect). So a part's
own verdict is no verdict on the model. ``check_set`` reports each part on
its own, then WELDS the parts along their shared boundary EDGES - an edge
of one part and an edge of another with the same exact coordinates at both
ends are one edge, and their ends one vertex each (``_weld``; coordinates
alone merge coincident copies, see there) - and judges the welded model
with the same analysis: that ``assembled`` report is the set's verdict (its
samples name ``<part file>:<vertex number>``). The parts' boundary edges,
matched across parts, give
  seam edges        on the boundary of exactly two parts, once each:
                    boundaries by construction, not holes;
  open edges        on no other part's boundary: the holes of the model;
  crossing edges    on more than two part boundaries (a non-manifold edge
                    of the model, also counted in ``assembled``);
  coincident edges  twice on ONE part's boundary and on no other part's: a
                    crack whose two sides were written as separate vertices
                    (left open in the model: which side is which cannot be
                    told);
  ambiguous edges   held twice by a part and by another part too, in a way
                    the faces' direction does not settle: left open;
  inconsistent seam edges  a seam both parts run the same way;
  dissolved vertices  records whose matches disagreed (two records of one
                    part welded to one vertex): left apart, so the seam
                    opens there. Fail closed: never a merge.
Edges alone are not enough to PASS a set: a face of one part lying on the
surface of another - a fin on an edge, a second copy of a face, a whole
duplicate patch - shares no BOUNDARY edge with it (the surface's vertices
are inside their own part), so it floats as a separate piece in the welded
model, which then read MANIFOLD where the same faces in one file read NOT
MANIFOLD (review of 2026-10-03: a cube plus one face in a second part, exit
0). Nor can coordinates weld it: RealityScan writes two distinct vertices
at one printed position (the one-file OBJ of the 048 model below holds 81
such pairs), and welding the 048 set at every coordinate two parts each
hold once invented 2 non-manifold edges the one file does not have. So
every vertex record is matched by its exact coordinates across parts
(``_share``) only to SEE where parts meet:
  overlap vertices  records on none of their own part's boundary edges at
                    a coordinate another part holds (a coincident copy
                    inside one part beside a seam vertex is one; so is a
                    surface vertex under another part's face).
  unresolved coordinates  coordinates held by two or more parts that no
                    weld joins there (``_unresolved``). In a clean
                    partition every vertex two parts share is on a seam
                    edge of both, so this is 0; otherwise a face of one
                    part lies on the other, or two separate vertices print
                    alike, and these files cannot tell which.
A set with an unresolved coordinate is NOT JUDGED (``judged`` False; the
CLI lists it under NOT CHECKED, exit 4; export_oracle --topology BLOCKs
it): fail closed, never a pass - check the model exported as ONE file.
Otherwise it is manifold when the welded model is, watertight when that
is. A defect the edges did weld (a crossing edge, a pinch inside a part)
is NOT MANIFOLD as before.
RealityScan's own by-parts OBJ (probe d_obj_parts_t2, the 19,127,244-face
048 mesh in 11 parts, read 2026-10-03, 54 s for the set) welds along
21,384 seam edges into 264 components, 0 non-manifold, 8 open edges in two
loops of 4 (two seam vertices written about 1.2 mm and 0.5 mm apart in
their two parts), 0 ambiguous, 0 dissolved, 51 overlap vertices - and 2
unresolved coordinates, each held by one interior record of part 6 and one
of part 10, where the ONE-file OBJ of the same model (probe
b_obj_t2_parts_whole: MANIFOLD, watertight, 9,564,104 vertices, 264
components) holds two distinct vertices: NOT JUDGED. Before the review it
read MANIFOLD; the files could not have shown that.

MEMORY AND TIME
Vertex indices are held as int32 (a file of more than 2**31 - 1 vertices
is refused): 12 bytes a triangle. Parsing streams OBJ_CHUNK_BYTES at a
time and holds only the faces read so far; the analysis works in vertex
blocks of about BLOCK_CORNERS face corners plus a 4-byte-a-corner plan of
which faces each block holds, so its working arrays do not grow with the
mesh. Measured 2026-10-03 on this machine (numpy 2.5.1; peak = the
process's PeakWorkingSetSize / PeakPagefileUsage, GetProcessMemoryInfo):
  NA167 H2075 048 Smoothed_Textured, the export-frame probe's
    cases/a_obj_t0_r0/NA167_H2075_048.obj (258 MB, 3,480,635 triangles,
    "v/vt" tokens): read 2.2 s, analysis 2.9 s; peak working set 0.50 GB.
    MANIFOLD, not watertight: 33 boundary edges in one loop, 0
    non-manifold edges or vertices, 0 inconsistent, degenerate or duplicate,
    one component, Euler characteristic -39 (one boundary, so genus 20).
  RealityScan's binary PLY of another, denser model of component 048
    (cases/a_ply_t0_r0, 19,127,244 triangles): 17.7 s, 1.10 GB; closed and
    manifold, 264 components.
  A synthetic 70 M-triangle OBJ (69,998,112 triangles on a 5917 x 5917
    vertex grid, 3.36 GB): read 53 s, analysis 56 s; peak working set
    2.64 GB, peak commit 3.35 GB, of which the faces are 0.84 GB. Edges
    105,009,000 and boundary 23,664 - the grid's closed-form counts.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import re
import struct
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

EXIT_OK = 0
EXIT_NOT_MANIFOLD = 2
EXIT_USAGE = 4

# The formats this module reads, and the mesh formats it does not: a
# folder holding one of the latter has a mesh nobody checked, and that is
# reported (exit 4), never passed over.
READ_EXTENSIONS = frozenset({'.obj', '.ply'})
UNREAD_MESH_EXTENSIONS = frozenset({'.fbx', '.glb', '.gltf', '.dae'})

# export_oracle.STAGING_DIRS: publish_cesium.py stages a local-frame rewrite
# of the mesh in <export>/_cesium_local - a by-product of a publish, not an
# export. Kept equal to the oracle's by test_mesh_topology.py (this module
# is imported BY the oracle, so it does not import it back).
SKIPPED_DIRS = frozenset({'_cesium_local'})

# export_oracle.PART_RE: a by-parts export names its files
# <stem>_0000000.<ext>, _0000001, ... (probe 2026-10-02). Kept equal by test.
PART_RE = re.compile(r'^(?P<stem>.+)_(?P<index>\d{7})$')

# Bytes of OBJ text parsed at a time. Each chunk's temporaries are a few
# times its size (one byte mask per byte, ~50 bytes per face index token).
OBJ_CHUNK_BYTES = 32 << 20
# Face records of a binary PLY converted at a time.
PLY_CHUNK_RECORDS = 4_000_000
# Face corners analysed per vertex block: the block's temporaries are about
# 130 bytes a corner, so ~0.5 GB however large the mesh.
BLOCK_CORNERS = 4_000_000
# Faces per pass in the whole-mesh sweeps (valence, components).
SWEEP_ROWS = 4_000_000
# Vertex indices are stored as int32.
MAX_VERTICES = 2**31 - 1
# Examples kept per defect, and the largest loops / components reported.
SAMPLES = 5
LARGEST = 5


class MeshTopologyError(ValueError):
    """A file this module cannot give a verdict on; ``path`` names it."""

    def __init__(self, message: str, path: Path | None = None):
        super().__init__(message)
        self.path = path


class NotAMeshError(MeshTopologyError):
    """The file holds no face: a point cloud, which has no topology."""


@dataclass
class Mesh:
    """Faces by corner count, as 0-based int32 vertex indices."""

    path: Path
    format: str          # 'obj' | 'ply'
    vertex_count: int
    groups: dict         # corner count -> (n, corner count) int32 array
    base: int            # how the file numbers vertices: OBJ 1, PLY 0

    @property
    def face_count(self) -> int:
        return sum(len(rows) for rows in self.groups.values())


@dataclass(frozen=True)
class TopologyReport:
    """What one mesh file's faces form (module docstring, WHAT IS COUNTED).

    ``samples`` holds up to SAMPLES examples per defect, in the file's own
    vertex numbering (``index_base``: OBJ counts from 1, PLY from 0), so a
    reported vertex can be found in the file.
    """

    path: str
    format: str
    index_base: int
    vertices: int
    faces: int
    polygons: dict
    degenerate_faces: int
    duplicate_faces: int
    edges: int
    boundary_edges: int
    boundary_loops: int
    largest_loops: tuple
    loop_pinch_vertices: int
    nonmanifold_edges: int
    nonmanifold_vertices: int
    inconsistent_edges: int
    components: int
    largest_components: tuple
    isolated_vertices: int
    euler_characteristic: int
    samples: dict
    manifold: bool
    watertight: bool
    seconds: float

    def as_dict(self) -> dict:
        out = dataclasses.asdict(self)
        out['polygons'] = {str(k): v for k, v in self.polygons.items()}
        return out


@dataclass(frozen=True)
class SetReport:
    """What the parts of one by-parts set form together (module docstring,
    BY-PARTS SETS).

    ``assembled`` is the TopologyReport of the parts WELDED along their
    shared boundary edges and at the coordinates they share - the model the
    set is; its samples name vertices as ``<part file>:<vertex number>``.
    The seam counts are of the parts' boundary edges, matched across parts
    by the coordinates of their ends (:func:`_weld`). ``judged`` is False
    when ``unresolved_coordinates`` is not 0 - two parts hold a coordinate
    and nothing welds them there, so whether the model is manifold cannot
    be told from these files (module docstring, BY-PARTS SETS);
    ``unresolved_samples`` lists the records at a few of them. ``manifold``
    and ``watertight`` are the welded model's, and False when not judged.
    """

    name: str
    folder: str
    parts: tuple
    assembled: TopologyReport
    part_boundary_edges: int
    seam_edges: int
    open_edges: int
    crossing_edges: int
    coincident_edges: int
    ambiguous_edges: int
    inconsistent_seam_edges: int
    dissolved_vertices: int
    overlap_vertices: int
    unresolved_coordinates: int
    unresolved_samples: tuple
    seam_by_part: dict
    open_by_part: dict
    judged: bool
    manifold: bool
    watertight: bool
    seconds: float

    def as_dict(self) -> dict:
        out = dataclasses.asdict(self)
        out['assembled'] = self.assembled.as_dict()
        out['unresolved_samples'] = [list(at) for at in
                                     self.unresolved_samples]
        return out


@dataclass
class GroupResult:
    """One file or one by-parts set, checked (:func:`check_group`).
    ``set`` is None for a lone file, and for a set that could not be
    judged as one (a part in ``unread`` or ``skipped``)."""

    reports: list
    set: SetReport | None
    skipped: list      # (path, reason): no face, topology does not apply
    unread: list       # (path, reason): could not be read, no verdict


# --------------------------------------------------------------------------
# OBJ
# --------------------------------------------------------------------------

_NL, _CR, _SP, _TAB = 10, 13, 32, 9
_HASH, _BACKSLASH, _MINUS, _SLASH = 35, 92, 45, 47
_ZERO, _NINE = 48, 57
_V, _F = ord('v'), ord('f')
# Digits of the largest index MAX_VERTICES allows.
_MAX_DIGITS = len(str(MAX_VERTICES))


def _obj_lines(data: bytes, size: int, path: Path, line0: int):
    """The lines of one chunk that ends on a newline: ``(buf, starts, ends,
    is_v, is_f, data)``, ``data`` being the bytes ``buf`` views.

    A statement indented with blanks is read as if it were not (the OBJ
    grammar is whitespace-separated; RealityScan never indents, so the
    chunk is only rewritten when one is there). A statement continued onto
    the next line with a trailing backslash is refused: honouring it would
    need lines to be joined across chunks, and no exporter in this pipeline
    writes one - fail closed rather than misread a face.
    """
    buf = np.frombuffer(data, np.uint8, count=size)
    ends = np.flatnonzero(buf == _NL)
    starts = np.empty_like(ends)
    starts[0] = 0
    starts[1:] = ends[:-1] + 1
    first = buf[starts]
    if ((first == _SP) | (first == _TAB)).any():
        text = bytes(buf[:-1]).split(b'\n')
        data = b'\n'.join(line.lstrip(b' \t') for line in text) + b'\n'
        return _obj_lines(data, len(data), path, line0)
    second = buf[np.minimum(starts + 1, ends)]
    spaced = (second == _SP) | (second == _TAB)
    last = buf[np.maximum(ends - 1, 0)]
    last = np.where(last == _CR, buf[np.maximum(ends - 2, 0)], last)
    continued = (last == _BACKSLASH) & (first != _HASH) & (ends > starts)
    if continued.any():
        line = line0 + int(np.flatnonzero(continued)[0]) + 1
        raise MeshTopologyError(
            f'{path.name} line {line:,} ends with a backslash, continuing the '
            'statement onto the next line. This reader does not join lines '
            '(no exporter of this pipeline writes one), so the file is not '
            'judged rather than misread.', path)
    is_v = (first == _V) & spaced
    is_f = (first == _F) & spaced
    return buf, starts, ends, is_v, is_f, data


def _obj_where(starts: np.ndarray, at: int, line0: int) -> int:
    """The 1-based file line of byte ``at`` of a chunk."""
    return line0 + int(np.searchsorted(starts, at, side='right'))


def _obj_faces(buf, starts, ends, is_v, is_f, vertices: int, pieces: dict,
               path: Path, line0: int) -> None:
    """Parse every face line of one chunk into ``pieces`` (corner count ->
    list of int32 arrays), vectorised.

    A face token is ``v``, ``v/vt``, ``v//vn`` or ``v/vt/vn``; only ``v``,
    the position index, is read. A negative index counts back from the
    vertices defined BEFORE its line (OBJ's relative form), so it is
    resolved here, line by line; a positive one is checked against the
    file's vertex count once the whole file is read.
    """
    faces = np.flatnonzero(is_f)
    sep = (buf == _SP) | (buf == _TAB) | (buf == _CR) | (buf == _NL)
    inface = np.repeat(is_f, ends - starts + 1)
    # Token starts inside face lines; the 'f' keyword starts its line (the
    # byte before it is the previous newline) and is dropped.
    tok = np.flatnonzero(sep[:-1] & ~sep[1:] & inface[1:]) + 1
    del inface
    tok = tok[buf[tok - 1] != _NL]
    neg = buf[tok] == _MINUS
    pos = tok + neg
    value = np.zeros(tok.size, np.int64)
    digits = np.zeros(tok.size, np.int64)
    live = np.ones(tok.size, bool)
    for _ in range(_MAX_DIGITS + 1):
        char = buf[pos]
        digit = live & (char >= _ZERO) & (char <= _NINE)
        if not digit.any():
            break
        value = np.where(digit, value * 10 + (char.astype(np.int64) - _ZERO),
                         value)
        pos += digit
        digits += digit
        live = digit
    stop = buf[pos]
    bad = ((digits == 0) | (digits > _MAX_DIGITS) | (value == 0)
           | ~((stop == _SLASH) | sep[pos]))
    if bad.any():
        at = int(tok[np.flatnonzero(bad)[0]])
        line = _obj_where(starts, at, line0)
        token = bytes(buf[at:at + 24]).split()[0].decode('ascii', 'replace')
        raise MeshTopologyError(
            f'{path.name} line {line:,}: face token "{token}" does not start '
            'with a vertex index (a non-zero integer of at most '
            f'{_MAX_DIGITS} digits, optionally followed by /vt/vn).', path)
    rank = np.searchsorted(starts[faces], tok, side='right') - 1
    corners = np.bincount(rank, minlength=faces.size)
    if (corners < 3).any():
        line = line0 + int(faces[np.flatnonzero(corners < 3)[0]]) + 1
        raise MeshTopologyError(
            f'{path.name} line {line:,}: a face of fewer than three '
            'vertices. That is not a surface, and this reader does not '
            'guess what was meant.', path)
    before = vertices + np.cumsum(is_v)[faces]
    known = before[rank]
    index = np.where(neg, known - value, value - 1)
    under = neg & (value > known)
    if under.any():
        at = int(tok[np.flatnonzero(under)[0]])
        raise MeshTopologyError(
            f'{path.name} line {_obj_where(starts, at, line0):,}: a negative '
            'index reaches back past the first vertex.', path)
    if index.size and int(index.max()) >= MAX_VERTICES:
        raise MeshTopologyError(
            f'{path.name}: a face names vertex {int(index.max()) + 1:,}, '
            f'past the {MAX_VERTICES:,} this reader holds.', path)
    if (corners == 3).all():
        pieces.setdefault(3, []).append(
            index.astype(np.int32).reshape(-1, 3))
        return
    offsets = np.zeros(faces.size, np.int64)
    offsets[1:] = np.cumsum(corners)[:-1]
    for count in np.unique(corners):
        first = offsets[corners == count]
        rows = index[first[:, None] + np.arange(count)]
        pieces.setdefault(int(count), []).append(rows.astype(np.int32))


def _obj_chunks(path: Path):
    """``(data, size, line0)`` for each run of whole lines of an OBJ:
    OBJ_CHUNK_BYTES read at a time, cut after the last newline, the rest
    carried into the next run. A file that does not end on a newline gets
    one."""
    line0 = 0
    with path.open('rb') as handle:
        tail = b''
        while True:
            block = handle.read(OBJ_CHUNK_BYTES)
            if not block:
                break
            data = tail + block if tail else block
            cut = data.rfind(b'\n') + 1
            if cut == 0:
                if len(data) > 4 * OBJ_CHUNK_BYTES:
                    raise MeshTopologyError(
                        f'{path.name}: no line break in '
                        f'{len(data):,} bytes: not an OBJ text file.', path)
                tail = data
                continue
            tail = data[cut:]
            yield data, cut, line0
            line0 += data.count(b'\n', 0, cut)
        if tail.strip():
            data = tail + b'\n'
            yield data, len(data), line0


def read_obj(path) -> Mesh:
    """Every face of a Wavefront OBJ, streamed (module docstring, MEMORY)."""
    path = Path(path)
    pieces: dict[int, list] = {}
    vertices = 0
    for data, size, line0 in _obj_chunks(path):
        buf, starts, ends, is_v, is_f, data = _obj_lines(data, size, path,
                                                         line0)
        if is_f.any():
            _obj_faces(buf, starts, ends, is_v, is_f, vertices, pieces, path,
                       line0)
        vertices += int(np.count_nonzero(is_v))
    return Mesh(path, 'obj', vertices, _finish(pieces, vertices, path), 1)


def _finish(pieces: dict, vertices: int, path: Path) -> dict:
    """Join each corner count's pieces and hold every index to the file's
    vertex count."""
    if vertices > MAX_VERTICES:
        raise MeshTopologyError(
            f'{path.name} defines {vertices:,} vertices, more than the '
            f'{MAX_VERTICES:,} this reader holds.', path)
    groups = {}
    for count in sorted(pieces):
        parts = pieces[count]
        rows = parts[0] if len(parts) == 1 else np.concatenate(parts)
        parts.clear()
        if rows.size and int(rows.max()) >= vertices:
            raise MeshTopologyError(
                f'{path.name}: a face names vertex number '
                f'{int(rows.max()) + 1:,} (counting from 1) and the file '
                f'defines {vertices:,}: the file is cut short or not a '
                'mesh this reader can trust.', path)
        if rows.size and int(rows.min()) < 0:
            raise MeshTopologyError(
                f'{path.name}: a face names a negative vertex index.', path)
        groups[count] = rows
    return groups


# --------------------------------------------------------------------------
# PLY
# --------------------------------------------------------------------------

_PLY_TYPES = {
    b'char': 'i1', b'int8': 'i1', b'uchar': 'u1', b'uint8': 'u1',
    b'short': 'i2', b'int16': 'i2', b'ushort': 'u2', b'uint16': 'u2',
    b'int': 'i4', b'int32': 'i4', b'uint': 'u4', b'uint32': 'u4',
    b'float': 'f4', b'float32': 'f4', b'double': 'f8', b'float64': 'f8',
}
_STRUCT_CODES = {'i1': 'b', 'u1': 'B', 'i2': 'h', 'u2': 'H', 'i4': 'i',
                 'u4': 'I', 'f4': 'f', 'f8': 'd'}
_PLY_FACE_LISTS = ('vertex_indices', 'vertex_index')
_PLY_HEADER_LIMIT = 1 << 20


@dataclass
class _PlyElement:
    name: str
    count: int
    # (name, type) for a scalar, (name, count type, item type) for a list
    props: list


def _ply_type(word: bytes, path: Path) -> str:
    try:
        return _PLY_TYPES[word]
    except KeyError:
        raise MeshTopologyError(
            f'{path.name}: PLY property type "{word.decode("ascii", "replace")}'
            '" is not one of the PLY 1.0 types.', path) from None


def _ply_header(handle, path: Path):
    """``(format, elements, offset of the first data byte)``."""
    if handle.readline().strip() != b'ply':
        raise MeshTopologyError(f'{path.name} does not start with "ply".',
                                path)
    fmt = None
    elements: list[_PlyElement] = []
    while True:
        line = handle.readline()
        if not line or handle.tell() > _PLY_HEADER_LIMIT:
            raise MeshTopologyError(
                f'{path.name}: no end_header in the first '
                f'{_PLY_HEADER_LIMIT:,} bytes.', path)
        words = line.split()
        if not words or words[0] in (b'comment', b'obj_info'):
            continue
        try:
            if words[0] == b'end_header':
                break
            if words[0] == b'format':
                fmt = words[1].decode('ascii', 'replace')
            elif words[0] == b'element':
                elements.append(_PlyElement(
                    words[1].decode('ascii', 'replace'), int(words[2]), []))
            elif words[0] == b'property' and elements:
                if words[1] == b'list':
                    elements[-1].props.append((
                        words[4].decode('ascii', 'replace'),
                        _ply_type(words[2], path), _ply_type(words[3], path)))
                else:
                    elements[-1].props.append((
                        words[2].decode('ascii', 'replace'),
                        _ply_type(words[1], path)))
            else:
                raise IndexError
        except (IndexError, ValueError) as exc:
            if isinstance(exc, MeshTopologyError):
                raise
            raise MeshTopologyError(
                f'{path.name}: PLY header line "'
                f'{line.strip().decode("ascii", "replace")}" is not one this '
                'reader understands.', path) from None
    if fmt not in ('ascii', 'binary_little_endian', 'binary_big_endian'):
        raise MeshTopologyError(f'{path.name}: PLY format "{fmt}" is not '
                                'ascii or binary.', path)
    return fmt, elements, handle.tell()


def _scalar_dtype(element: _PlyElement, endian: str, path: Path):
    """The record dtype of an element of scalars only."""
    if any(len(prop) == 3 for prop in element.props):
        raise MeshTopologyError(
            f'{path.name}: PLY element "{element.name}" holds a list, so '
            'its records have no fixed size and it cannot be skipped or '
            'mapped; this reader takes lists in the face element only.',
            path)
    return np.dtype([(f'p{i}', endian + prop[1])
                     for i, prop in enumerate(element.props)])


class _Reader:
    """Buffered reads of a binary PLY, for records of varying size."""

    def __init__(self, handle, path: Path):
        self.handle, self.path = handle, path
        self.buf, self.at = b'', 0

    def take(self, size: int) -> bytes:
        if self.at + size > len(self.buf):
            more = self.handle.read(max(size, 1 << 20))
            self.buf, self.at = self.buf[self.at:] + more, 0
            if len(self.buf) < size:
                raise MeshTopologyError(
                    f'{self.path.name}: the file ends before the face '
                    'records it declares.', self.path)
        out = self.buf[self.at:self.at + size]
        self.at += size
        return out


def _ply_sequential(reader: _Reader, face: _PlyElement, endian: str,
                    which: int, count: int, rows: dict) -> None:
    """``count`` binary face records read one at a time - the fallback for
    faces of more than one size. Appends ``tuple`` rows per corner count."""
    for _ in range(count):
        for i, prop in enumerate(face.props):
            if len(prop) == 2:
                reader.take(np.dtype(prop[1]).itemsize)
                continue
            (size,) = struct.unpack(endian + _STRUCT_CODES[prop[1]],
                                    reader.take(np.dtype(prop[1]).itemsize))
            items = reader.take(size * np.dtype(prop[2]).itemsize)
            if i == which:
                rows.setdefault(size, []).append(struct.unpack(
                    f'{endian}{size}{_STRUCT_CODES[prop[2]]}', items))


def _ply_binary_faces(handle, path: Path, elements, face, endian: str,
                      which: int) -> dict:
    """Face records of a binary PLY: chunks of fixed-size records while
    every record has the first one's list sizes (a triangle mesh, always,
    for RealityScan), record by record from the first one that does not."""
    for element in elements:
        if element is face:
            break
        handle.seek(_scalar_dtype(element, endian, path).itemsize
                    * element.count, 1)
    start = handle.tell()
    reader = _Reader(handle, path)
    sizes = {}
    for i, prop in enumerate(face.props):
        if len(prop) == 2:
            reader.take(np.dtype(prop[1]).itemsize)
            continue
        (size,) = struct.unpack(endian + _STRUCT_CODES[prop[1]],
                                reader.take(np.dtype(prop[1]).itemsize))
        sizes[i] = size
        reader.take(size * np.dtype(prop[2]).itemsize)
    handle.seek(start)
    pieces: dict[int, list] = {}
    if min(sizes.values()) < 1:
        # An empty list in the first record has no fixed-size layout.
        rows: dict[int, list] = {}
        _ply_sequential(_Reader(handle, path), face, endian, which,
                        face.count, rows)
        return {size: [np.array(listed, np.int64).reshape(-1, size)]
                for size, listed in rows.items()}
    fields = []
    for i, prop in enumerate(face.props):
        if len(prop) == 2:
            fields.append((f'p{i}', endian + prop[1]))
        else:
            fields.append((f'n{i}', endian + prop[1]))
            fields.append((f'p{i}', endian + prop[2], (sizes[i],)))
    dtype = np.dtype(fields)
    done = 0
    while done < face.count:
        wanted = min(face.count - done, PLY_CHUNK_RECORDS)
        raw = handle.read(wanted * dtype.itemsize)
        records = np.frombuffer(raw, dtype, count=len(raw) // dtype.itemsize)
        same = np.ones(len(records), bool)
        for i, size in sizes.items():
            same &= records[f'n{i}'] == size
        upto = int(np.argmin(same)) if not same.all() else len(records)
        if upto:
            pieces.setdefault(sizes[which], []).append(
                records[f'p{which}'][:upto].astype(np.int64))
        done += upto
        if upto < wanted:
            handle.seek(start + done * dtype.itemsize)
            rows: dict[int, list] = {}
            _ply_sequential(_Reader(handle, path), face, endian, which,
                            face.count - done, rows)
            for size, listed in rows.items():
                pieces.setdefault(size, []).append(
                    np.array(listed, np.int64).reshape(-1, size))
            break
    return pieces


def _ply_ascii_faces(handle, path: Path, elements, face, which: int) -> dict:
    """Face records of an ASCII PLY, a line at a time (RealityScan writes
    binary PLY, so this path is for hand-made and third-party files)."""
    for element in elements:
        if element is face:
            break
        for _ in range(element.count):
            if not handle.readline():
                raise MeshTopologyError(
                    f'{path.name}: the file ends inside element '
                    f'"{element.name}".', path)
    rows: dict[int, list] = {}
    for number in range(face.count):
        tokens = handle.readline().split()
        at = 0
        try:
            for i, prop in enumerate(face.props):
                if len(prop) == 2:
                    at += 1
                    continue
                size = int(tokens[at])
                items = tokens[at + 1:at + 1 + size]
                if len(items) != size:
                    raise ValueError
                if i == which:
                    rows.setdefault(size, []).append([int(t) for t in items])
                at += 1 + size
        except (IndexError, ValueError):
            raise MeshTopologyError(
                f'{path.name}: face record {number:,} is not '
                f'{len(face.props)} propert(ies) as the header declares (or '
                'the file ends early).', path) from None
    return {size: [np.array(listed, np.int64).reshape(-1, size)]
            for size, listed in rows.items()}


def _ply_layout(path: Path):
    """``(format, elements, data offset, vertex element, face element, index
    of the face element's vertex list)``; the face parts are None for a
    file with no face element."""
    with path.open('rb') as handle:
        fmt, elements, offset = _ply_header(handle, path)
    vertex = next((e for e in elements if e.name == 'vertex'), None)
    if vertex is None:
        raise MeshTopologyError(f'{path.name}: no vertex element.', path)
    face = next((e for e in elements if e.name == 'face'), None)
    which = None
    if face is not None:
        which = next((i for i, prop in enumerate(face.props)
                      if len(prop) == 3 and prop[0] in _PLY_FACE_LISTS), None)
        if which is None:
            raise MeshTopologyError(
                f'{path.name}: the face element has no vertex_indices list.',
                path)
    return fmt, elements, offset, vertex, face, which


def read_ply(path) -> Mesh:
    """Every face of a PLY (ASCII, binary little- or big-endian)."""
    path = Path(path)
    fmt, elements, offset, vertex, face, which = _ply_layout(path)
    if face is None or face.count == 0:
        raise NotAMeshError(
            f'{path.name} holds no face ({vertex.count:,} vertices): a point '
            'cloud, which has no topology.', path)
    if face.props[which][2][0] == 'f':
        raise MeshTopologyError(
            f'{path.name}: the face list holds floating-point indices.', path)
    with path.open('rb') as handle:
        handle.seek(offset)
        if fmt == 'ascii':
            pieces = _ply_ascii_faces(handle, path, elements, face, which)
        else:
            endian = '<' if fmt == 'binary_little_endian' else '>'
            pieces = _ply_binary_faces(handle, path, elements, face, endian,
                                       which)
    for size in pieces:
        if size < 3:
            raise MeshTopologyError(
                f'{path.name}: a face of {size} vertices. That is not a '
                'surface, and this reader does not guess what was meant.',
                path)
    checked = {}
    for size, parts in pieces.items():
        rows = np.concatenate(parts) if len(parts) > 1 else parts[0]
        if rows.size and (int(rows.max()) >= vertex.count
                          or int(rows.min()) < 0):
            raise MeshTopologyError(
                f'{path.name}: a face names a vertex outside the '
                f'{vertex.count:,} the file declares (counting from 0).',
                path)
        checked[size] = [rows.astype(np.int32)]
    return Mesh(path, 'ply', vertex.count,
                _finish(checked, vertex.count, path), 0)


def read_mesh(path) -> Mesh:
    """An OBJ or PLY, by extension."""
    path = Path(path)
    extension = path.suffix.lower()
    if extension == '.obj':
        return read_obj(path)
    if extension == '.ply':
        return read_ply(path)
    raise MeshTopologyError(
        f'{path.name}: "{extension or "no extension"}" is not a format this '
        'reader parses (OBJ and PLY). Export the model as OBJ to check it.',
        path)


# --------------------------------------------------------------------------
# Positions (by-parts sets only)
# --------------------------------------------------------------------------

def read_positions(path, wanted: np.ndarray) -> np.ndarray:
    """``(len(wanted), 3)`` float64 coordinates of the 0-based vertices
    ``wanted`` (sorted, unique), read in one more pass over the file.

    Only the seam check needs coordinates, and only of boundary vertices,
    so they are not kept from the face pass. ``+ 0.0`` folds -0.0 into 0.0,
    which compare equal and would otherwise sort apart as rows.
    """
    path = Path(path)
    wanted = np.asarray(wanted, np.int64)
    if path.suffix.lower() == '.obj':
        out = _obj_positions(path, wanted)
    else:
        out = _ply_positions(path, wanted)
    return out + 0.0


def _obj_positions(path: Path, wanted: np.ndarray) -> np.ndarray:
    out = np.empty((wanted.size, 3), np.float64)
    ordinal = 0
    for data, size, line0 in _obj_chunks(path):
        buf, starts, ends, is_v, _, data = _obj_lines(data, size, path, line0)
        lines = np.flatnonzero(is_v)
        low = np.searchsorted(wanted, ordinal)
        high = np.searchsorted(wanted, ordinal + lines.size)
        for slot in range(low, high):
            line = lines[wanted[slot] - ordinal]
            words = bytes(buf[starts[line]:ends[line]]).split()
            try:
                out[slot] = [float(words[1]), float(words[2]),
                             float(words[3])]
            except (IndexError, ValueError):
                raise MeshTopologyError(
                    f'{path.name} line {line0 + int(line) + 1:,}: a vertex '
                    'without three coordinates.', path) from None
        ordinal += lines.size
    if wanted.size and int(wanted[-1]) >= ordinal:
        raise MeshTopologyError(f'{path.name}: vertex {int(wanted[-1]) + 1} '
                                'is not in the file.', path)
    return out


def _ply_positions(path: Path, wanted: np.ndarray) -> np.ndarray:
    fmt, elements, offset, vertex, _, _ = _ply_layout(path)
    names = [prop[0] for prop in vertex.props]
    if not {'x', 'y', 'z'} <= set(names):
        raise MeshTopologyError(f'{path.name}: the vertex element has no '
                                'x, y and z.', path)
    columns = [names.index(axis) for axis in 'xyz']
    if fmt != 'ascii':
        endian = '<' if fmt == 'binary_little_endian' else '>'
        for element in elements:
            if element is vertex:
                break
            offset += (_scalar_dtype(element, endian, path).itemsize
                       * element.count)
        dtype = _scalar_dtype(vertex, endian, path)
        mapped = np.memmap(path, dtype=dtype, mode='r', offset=offset,
                           shape=(vertex.count,))
        try:
            return np.column_stack([
                mapped[f'p{column}'][wanted].astype(np.float64)
                for column in columns])
        finally:
            del mapped
    out = np.empty((wanted.size, 3), np.float64)
    with path.open('rb') as handle:
        handle.seek(offset)
        for element in elements:
            if element is vertex:
                break
            for _ in range(element.count):
                handle.readline()
        slot = 0
        for number in range(vertex.count):
            line = handle.readline()
            if slot < wanted.size and number == wanted[slot]:
                words = line.split()
                out[slot] = [float(words[column]) for column in columns]
                slot += 1
    return out


def read_all_positions(path, count: int) -> np.ndarray:
    """``(count, 3)`` float64 coordinates of EVERY vertex record of a file
    whose face pass counted ``count`` vertices, for the cross-part
    coordinate match of a by-parts set (:func:`_share`). ``+ 0.0`` as in
    :func:`read_positions`."""
    path = Path(path)
    if path.suffix.lower() == '.obj':
        out = _obj_all_positions(path, count)
    else:
        out = _ply_positions(path, np.arange(count, dtype=np.int64))
    return out + 0.0


def _obj_all_positions(path: Path, count: int) -> np.ndarray:
    """Every "v" line's first three numbers, a chunk at a time. RealityScan
    writes every vertex line alike ("v x y z", or with a colour), so a
    chunk's vertex lines are split as one text and reshaped; a chunk whose
    lines differ in length is read line by line. :func:`read_positions`
    reads one line at a time throughout, which is what a few boundary
    vertices need and ten million records do not."""
    out = np.empty((count, 3), np.float64)
    at = 0
    for data, size, line0 in _obj_chunks(path):
        buf, starts, ends, is_v, _, data = _obj_lines(data, size, path, line0)
        lines = int(np.count_nonzero(is_v))
        if not lines:
            continue
        if at + lines > count:
            raise MeshTopologyError(
                f'{path.name}: more vertex lines than the face pass counted '
                f'({count:,}); the file changed while it was read.', path)
        text = buf[np.repeat(is_v, ends - starts + 1)].tobytes()
        words = text.split()
        width = len(words) // lines
        try:
            if (width >= 4 and width * lines == len(words)
                    and bool((np.array(words[::width]) == b'v').all())):
                rows = (np.array(words).reshape(lines, width)[:, 1:4]
                        .astype(np.float64))
            else:
                rows = [line.split()[1:4] for line in text.splitlines()]
                if any(len(row) != 3 for row in rows):
                    raise MeshTopologyError(
                        f'{path.name}: a vertex without three coordinates '
                        f'between lines {line0 + 1:,} and '
                        f'{line0 + int(starts.size):,}.', path)
                rows = np.array([[float(w) for w in row] for row in rows],
                                np.float64)
        except MeshTopologyError:   # a ValueError itself: not "not a number"
            raise
        except ValueError:
            raise MeshTopologyError(
                f'{path.name}: a vertex coordinate that is not a number '
                f'between lines {line0 + 1:,} and {line0 + int(starts.size):,}.',
                path) from None
        out[at:at + lines] = rows
        at += lines
    if at != count:
        raise MeshTopologyError(
            f'{path.name}: {at:,} vertex lines, and the face pass counted '
            f'{count:,}; the file changed while it was read.', path)
    return out


# --------------------------------------------------------------------------
# Analysis
# --------------------------------------------------------------------------

def _compress(parent: np.ndarray) -> None:
    """Point every node of a union-find forest straight at its root."""
    while True:
        grand = parent[parent]
        if np.array_equal(grand, parent):
            return
        np.copyto(parent, grand)


def _components(count: int, left: np.ndarray, right: np.ndarray
                ) -> np.ndarray:
    """The root (smallest node) of each of ``count`` nodes' connected
    component, joined by the edges ``left[i] - right[i]``.

    Vectorised union-find: hook the larger root of every edge whose ends
    differ onto the smaller, flatten, repeat. Every round removes at least
    one root, and an edge whose ends already share one never splits again,
    so it is dropped.
    """
    parent = np.arange(count, dtype=np.int64)
    while left.size:
        a, b = parent[left], parent[right]
        differ = a != b
        if not differ.any():
            break
        left, right, a, b = left[differ], right[differ], a[differ], b[differ]
        np.minimum.at(parent, np.maximum(a, b), np.minimum(a, b))
        _compress(parent)
    return parent


def _find(parent: np.ndarray, nodes: np.ndarray) -> np.ndarray:
    """The roots of ``nodes``, written back as their parents (path
    compression of the nodes asked about)."""
    roots = parent[nodes]
    while True:
        up = parent[roots]
        if np.array_equal(up, roots):
            parent[nodes] = roots
            return roots
        roots = up


def _flatten(parent: np.ndarray, hooked: np.ndarray) -> None:
    """Point the roots just hooked at their new roots by pointer jumping
    over them alone. One ``minimum.at`` along a row of a grid hooks k+1
    onto k for every k at once - a chain as long as the row, which chasing
    one level at a time made the whole check quadratic (21 s for a 2 M
    triangle grid, 2026-10-03); jumping halves it every pass."""
    while hooked.size:
        up = parent[parent[hooked]]
        moved = up != parent[hooked]
        if not moved.any():
            return
        parent[hooked] = up
        hooked = hooked[moved]


def _kept_rows(rows: np.ndarray, keep: np.ndarray, whole: bool):
    """Slices of SWEEP_ROWS faces, degenerate ones left out."""
    for start in range(0, len(rows), SWEEP_ROWS):
        part = rows[start:start + SWEEP_ROWS]
        yield part if whole else part[keep[start:start + SWEEP_ROWS]]


def _nondegenerate(rows: np.ndarray) -> np.ndarray:
    """True for each face whose vertices are all different."""
    if rows.shape[1] == 3:
        a, b, c = rows[:, 0], rows[:, 1], rows[:, 2]
        return (a != b) & (b != c) & (a != c)
    ordered = np.sort(rows, axis=1)
    return (ordered[:, 1:] != ordered[:, :-1]).all(axis=1)


class _Tally:
    """What the vertex blocks add up to."""

    def __init__(self, base: int):
        self.base = base
        self.edges = 0
        self.nonmanifold_edges = 0
        self.nonmanifold_vertices = 0
        self.inconsistent_edges = 0
        self.duplicate_faces = 0
        self.boundary_from: list = []
        self.boundary_to: list = []
        self.samples: dict[str, list] = {
            'nonmanifold_edges': [], 'nonmanifold_vertices': [],
            'inconsistent_edges': [], 'duplicate_faces': [],
            'degenerate_faces': []}

    def keep(self, kind: str, *columns) -> None:
        room = SAMPLES - len(self.samples[kind])
        if room <= 0 or not len(columns[0]):
            return
        for row in zip(*(column[:room] for column in columns)):
            self.samples[kind].append([int(value) for value in row])


def _block_plan(groups: dict, keep: dict, bounds: list) -> dict:
    """For every face column, its rows sorted by the block of the vertex
    they hold there: ``{(count, column): (rows int32, block offsets)}``.

    Made once, so that a block's corners are slices rather than a scan of
    every face per block - the scans were most of the time on a 70 M
    triangle grid (136 s, 2026-10-03). A radix sort (numpy's stable sort of
    a 16-bit key) keeps the rows of a block ascending, so the gathers that
    follow walk the faces in order. Degenerate faces get the block number
    past the last and are never read. Costs 4 bytes per corner.
    """
    blocks = len(bounds) - 1
    kind = np.uint16 if blocks < np.iinfo(np.uint16).max else np.uint32
    block_of = np.repeat(np.arange(blocks, dtype=kind), np.diff(bounds))
    plan = {}
    for count, rows in groups.items():
        for j in range(count):
            block = block_of[rows[:, j]]
            block[~keep[count]] = blocks
            order = np.argsort(block, kind='stable').astype(np.int32)
            offsets = np.zeros(blocks + 2, np.int64)
            np.cumsum(np.bincount(block, minlength=blocks + 1),
                      out=offsets[1:])
            plan[(count, j)] = (order, offsets)
            del block
    return plan


def _block(groups: dict, plan: dict, vertices: int, number: int, low: int,
           high: int, tally: _Tally) -> None:
    """Edges, fans and duplicate triangles at the vertices ``[low, high)``,
    block ``number`` of :func:`_block_plan`.

    Every corner of a face at vertex v gives two RECORDS, (v, next) and
    (v, previous): the two sides of the face that meet at v. A record key
    (v, w) is an undirected edge seen from v; the number of records with it
    is the number of faces on that edge, and their directions (the face
    runs v->w for a "next" record, w->v for a "previous" one) say whether
    the faces agree on the edge's orientation. Each edge is counted once,
    from its lower vertex. The same keys are the nodes of the LINK of v, a
    graph in which each corner joins its two records: its connected
    components are the fans of v.
    """
    base = tally.base
    at_v, nexts, prevs, firsts = [], [], [], []
    for count, rows in groups.items():
        for j in range(count):
            order, offsets = plan[(count, j)]
            selected = order[offsets[number]:offsets[number + 1]]
            if not selected.size:
                continue
            column = rows[:, j]
            v = column[selected]
            after = rows[selected, (j + 1) % count]
            before = rows[selected, (j - 1) % count]
            at_v.append(v)
            nexts.append(after)
            prevs.append(before)
            if count == 3:
                # A triangle is counted for duplicates once, at its lowest
                # vertex, by the pair it spans there.
                lowest = (v < after) & (v < before)
                firsts.append((v[lowest], np.minimum(after, before)[lowest],
                               np.maximum(after, before)[lowest]))
    if not at_v:
        return
    v = np.concatenate(at_v).astype(np.int64)
    corners = v.size
    keys = np.empty(2 * corners, np.int64)
    np.multiply(v, vertices, out=keys[:corners])
    keys[:corners] += np.concatenate(nexts)
    np.multiply(v, vertices, out=keys[corners:])
    keys[corners:] += np.concatenate(prevs)
    del v, at_v, nexts, prevs
    order = np.argsort(keys)
    ordered = keys[order]
    del keys
    new = np.empty(ordered.size, bool)
    new[0] = True
    np.not_equal(ordered[1:], ordered[:-1], out=new[1:])
    starts = np.flatnonzero(new)
    faces_on = np.diff(np.append(starts, ordered.size))
    node_v = ordered[starts] // vertices
    node_w = ordered[starts] - node_v * vertices
    del ordered
    sign = np.where(order < corners, 1, -1).astype(np.int32)
    flow = np.add.reduceat(sign, starts)
    del sign
    node_of = np.empty(order.size, np.int64)
    node_of[order] = np.cumsum(new) - 1
    del order, new

    lower = node_v < node_w
    tally.edges += int(np.count_nonzero(lower))
    boundary = np.flatnonzero(lower & (faces_on == 1))
    if boundary.size:
        forward = flow[boundary] > 0
        tally.boundary_from.append(np.where(forward, node_v[boundary],
                                            node_w[boundary]))
        tally.boundary_to.append(np.where(forward, node_w[boundary],
                                          node_v[boundary]))
    crowded = np.flatnonzero(lower & (faces_on > 2))
    tally.nonmanifold_edges += crowded.size
    tally.keep('nonmanifold_edges', node_v[crowded] + base,
               node_w[crowded] + base, faces_on[crowded])
    flipped = np.flatnonzero(lower & (faces_on == 2) & (flow != 0))
    tally.inconsistent_edges += flipped.size
    tally.keep('inconsistent_edges', node_v[flipped] + base,
               node_w[flipped] + base)

    root = _components(starts.size, node_of[:corners], node_of[corners:])
    roots = np.flatnonzero(root == np.arange(starts.size))
    fans = np.bincount(node_v[roots] - low, minlength=high - low)
    pinched = np.flatnonzero(fans > 1)
    tally.nonmanifold_vertices += pinched.size
    tally.keep('nonmanifold_vertices', pinched + low + base, fans[pinched])

    if firsts:
        a = np.concatenate([part[0] for part in firsts]).astype(np.int64)
        b = np.concatenate([part[1] for part in firsts]).astype(np.int64)
        c = np.concatenate([part[2] for part in firsts]).astype(np.int64)
        tally.duplicate_faces += _repeats(a * vertices + b, c, (a, b, c),
                                          tally, base)


def _repeats(major: np.ndarray, minor: np.ndarray, rows: tuple,
             tally: _Tally, base: int) -> int:
    """How many entries repeat an earlier (major, minor) pair; samples the
    repeated face's vertices."""
    if major.size < 2:
        return 0
    order = np.lexsort((minor, major))
    same = ((major[order][1:] == major[order][:-1])
            & (minor[order][1:] == minor[order][:-1]))
    picked = order[1:][same]
    tally.keep('duplicate_faces', *(column[picked] + base for column in rows))
    return int(np.count_nonzero(same))


def _polygon_duplicates(rows: np.ndarray, tally: _Tally) -> int:
    """Duplicate faces among the polygons of one corner count above three
    (rare: RealityScan writes triangles), by sorted vertex rows."""
    if len(rows) < 2:
        return 0
    ordered = np.sort(rows, axis=1)
    order = np.lexsort(ordered.T[::-1])
    ordered = ordered[order]
    same = (ordered[1:] == ordered[:-1]).all(axis=1)
    for row in ordered[1:][same][:max(0, SAMPLES
                                       - len(tally.samples['duplicate_faces']
                                             ))]:
        tally.samples['duplicate_faces'].append(
            [int(value) + tally.base for value in row])
    return int(np.count_nonzero(same))


def _loops(tally: _Tally):
    """``(loops, largest edge counts, pinch vertices, from, to)`` of the
    boundary edges (``from -> to`` in their face's direction)."""
    if not tally.boundary_from:
        empty = np.empty(0, np.int64)
        return 0, (), 0, empty, empty
    tail = np.concatenate(tally.boundary_from)
    head = np.concatenate(tally.boundary_to)
    nodes, index = np.unique(np.concatenate([tail, head]),
                             return_inverse=True)
    root = _components(nodes.size, index[:tail.size], index[tail.size:])
    sizes = np.bincount(root[index[:tail.size]], minlength=nodes.size)
    sizes = sizes[sizes > 0]
    largest = tuple(int(n) for n in np.sort(sizes)[::-1][:LARGEST])
    degree = np.bincount(index, minlength=nodes.size)
    return (int(sizes.size), largest, int(np.count_nonzero(degree > 2)),
            tail, head)


def _mesh_components(groups: dict, keep: dict, vertices: int):
    """``(components, largest face counts)``: faces joined through shared
    vertices, a union-find over every vertex swept SWEEP_ROWS faces at a
    time (one face's corners chain its vertices together).

    Each slice is settled before the next - hooked until every one of its
    edges has one root - and roots only ever merge, so one sweep is the
    answer."""
    parent = np.arange(vertices, dtype=np.int32)
    for count, rows in groups.items():
        whole = bool(keep[count].all())
        for part in _kept_rows(rows, keep[count], whole):
            for j in range(count - 1):
                left, right = part[:, j], part[:, j + 1]
                while left.size:
                    a, b = _find(parent, left), _find(parent, right)
                    differ = a != b
                    if not differ.any():
                        break
                    left, right = left[differ], right[differ]
                    high = np.maximum(a[differ], b[differ])
                    np.minimum.at(parent, high, np.minimum(a[differ],
                                                           b[differ]))
                    _flatten(parent, high)
    _compress(parent)
    faces_at = np.zeros(vertices, np.int64)
    for count, rows in groups.items():
        whole = bool(keep[count].all())
        for part in _kept_rows(rows, keep[count], whole):
            faces_at += np.bincount(parent[part[:, 0]], minlength=vertices)
    del parent
    sizes = faces_at[faces_at > 0]
    return (int(sizes.size),
            tuple(int(n) for n in np.sort(sizes)[::-1][:LARGEST]))


def _block_bounds(valence: np.ndarray) -> list[int]:
    """Vertex ranges of about BLOCK_CORNERS corners each."""
    total = int(valence.sum())
    blocks = max(1, -(-total // BLOCK_CORNERS))
    if blocks == 1:
        return [0, valence.size]
    cumulative = np.cumsum(valence)
    cuts = np.searchsorted(cumulative, np.arange(1, blocks) * (total / blocks),
                           side='right')
    return np.unique(np.concatenate(([0], cuts, [valence.size]))).tolist()


def _analyse(mesh: Mesh, started: float | None = None):
    """``(TopologyReport, boundary from, boundary to)`` of a mesh read."""
    started = time.perf_counter() if started is None else started
    groups, vertices, base = mesh.groups, mesh.vertex_count, mesh.base
    faces = mesh.face_count
    if not faces:
        raise NotAMeshError(f'{mesh.path.name} holds no face: a point '
                            'cloud, which has no topology.', mesh.path)
    tally = _Tally(base)
    keep = {}
    degenerate = 0
    for count, rows in groups.items():
        keep[count] = _nondegenerate(rows)
        bad = np.flatnonzero(~keep[count])
        degenerate += bad.size
        for row in rows[bad[:SAMPLES - len(tally.samples['degenerate_faces'])]]:
            tally.samples['degenerate_faces'].append(
                [int(value) + base for value in row])
    if degenerate == faces:
        raise MeshTopologyError(
            f'{mesh.path.name}: every one of its {faces:,} faces names a '
            'vertex twice, so there is no surface to judge.', mesh.path)

    valence = np.zeros(vertices, np.int64)
    for count, rows in groups.items():
        whole = bool(keep[count].all())
        for part in _kept_rows(rows, keep[count], whole):
            valence += np.bincount(part.ravel(), minlength=vertices)
    used = int(np.count_nonzero(valence))
    bounds = _block_bounds(valence)
    del valence

    plan = _block_plan(groups, keep, bounds)
    for number, (low, high) in enumerate(zip(bounds[:-1], bounds[1:])):
        _block(groups, plan, vertices, number, low, high, tally)
    del plan
    for count, rows in groups.items():
        if count > 3:
            tally.duplicate_faces += _polygon_duplicates(
                rows[keep[count]], tally)
    loops, largest_loops, pinches, tail, head = _loops(tally)
    components, largest = _mesh_components(groups, keep, vertices)

    nonmanifold = tally.nonmanifold_edges + tally.nonmanifold_vertices
    boundary_edges = int(tail.size)
    report = TopologyReport(
        path=str(mesh.path), format=mesh.format, index_base=base,
        vertices=vertices, faces=faces,
        polygons={count: len(rows) for count, rows in groups.items()},
        degenerate_faces=degenerate, duplicate_faces=tally.duplicate_faces,
        edges=tally.edges, boundary_edges=boundary_edges,
        boundary_loops=loops, largest_loops=largest_loops,
        loop_pinch_vertices=pinches,
        nonmanifold_edges=tally.nonmanifold_edges,
        nonmanifold_vertices=tally.nonmanifold_vertices,
        inconsistent_edges=tally.inconsistent_edges,
        components=components, largest_components=largest,
        isolated_vertices=vertices - used,
        euler_characteristic=used - tally.edges + faces - degenerate,
        samples=tally.samples, manifold=nonmanifold == 0,
        watertight=nonmanifold == 0 and boundary_edges == 0,
        seconds=round(time.perf_counter() - started, 3))
    return report, tail, head


def analyse(mesh: Mesh) -> TopologyReport:
    """The topology of a mesh already read (:func:`read_mesh`)."""
    return _analyse(mesh)[0]


def check_file(path) -> TopologyReport:
    """Read one OBJ or PLY and report its topology. Raises
    MeshTopologyError (NotAMeshError for a file with no face)."""
    started = time.perf_counter()
    return _analyse(read_mesh(path), started)[0]


# --------------------------------------------------------------------------
# By-parts sets
# --------------------------------------------------------------------------

@dataclass
class _Part:
    """One part of a set, read and judged on its own, kept for welding."""

    path: Path
    mesh: Mesh | None
    nodes: np.ndarray     # 0-based, sorted: its boundary vertices (and,
                          # after _share, every record whose coordinates
                          # another part holds)
    tail: np.ndarray      # its boundary edges (face direction), as indices
    head: np.ndarray      # into ``nodes``
    where: np.ndarray     # the coordinates of ``nodes``
    positions: np.ndarray | None   # every record's coordinates, until _share
    edge_node: np.ndarray | None = None   # per node: on a boundary edge


def _read_part(path: Path):
    begun = time.perf_counter()
    mesh = read_mesh(path)
    report, tail, head = _analyse(mesh, begun)
    nodes, index = np.unique(np.concatenate([tail, head]),
                             return_inverse=True)
    index = index.ravel()
    positions = read_all_positions(path, mesh.vertex_count)
    return report, _Part(path, mesh, nodes, index[:tail.size],
                         index[tail.size:], positions[nodes], positions)


def _share(parts: list) -> None:
    """Add to each part's ``nodes`` every vertex record whose exact
    coordinates another part also holds, so that :func:`_weld` sees where
    parts meet inside a part, not only on its boundary (module docstring,
    BY-PARTS SETS: a face lying on another part's surface shares no
    boundary edge with it). Nothing is welded for being here. Marks which
    nodes are on a boundary edge (``edge_node``) and drops
    ``positions``."""
    count = len(parts)
    sizes = [part.positions.shape[0] for part in parts]
    where = np.concatenate([part.positions for part in parts])
    if where.shape[0]:
        owner = np.repeat(np.arange(count, dtype=np.int64), sizes)
        order = np.lexsort((where[:, 2], where[:, 1], where[:, 0]))
        ranked = where[order]
        new = np.ones(order.size, bool)
        new[1:] = (ranked[1:] != ranked[:-1]).any(axis=1)
        del ranked
        group = np.cumsum(new) - 1
        del new
        held = np.unique(group * count + owner[order])
        parts_at = np.bincount(held // count, minlength=int(group[-1]) + 1)
        shared = np.sort(order[parts_at[group] >= 2])
        del order, group, held, parts_at, owner
    else:
        shared = np.empty(0, np.int64)
    del where
    first = 0
    for part, size in zip(parts, sizes):
        low, high = np.searchsorted(shared, [first, first + size])
        extra = np.setdiff1d(shared[low:high] - first, part.nodes,
                             assume_unique=True)
        first += size
        if extra.size:
            nodes = np.union1d(part.nodes, extra)
            part.tail = np.searchsorted(nodes, part.nodes[part.tail])
            part.head = np.searchsorted(nodes, part.nodes[part.head])
            part.edge_node = np.isin(nodes, part.nodes, assume_unique=True)
            part.nodes = nodes
            part.where = part.positions[nodes]
        else:
            part.edge_node = np.ones(part.nodes.size, bool)
        part.positions = None


# Which columns of each kind of sample are vertex numbers (None: all).
_VERTEX_COLUMNS = {'nonmanifold_edges': (0, 1), 'nonmanifold_vertices': (0,),
                   'inconsistent_edges': (0, 1)}


def _pair_by_direction(found: list) -> list | None:
    """Record pairs to weld for one coordinate edge that coordinates alone
    cannot settle, from the faces' direction; None when it stays ambiguous.

    ``found`` is ``[(part, tail, head, low, high)]``, the edge's occurrences
    in face direction (tail -> head), ``low`` / ``high`` being their ends in
    coordinate order. Across a consistently oriented seam one part runs an
    edge u -> v and the next v -> u. A ZERO-LENGTH edge (both ends print the
    same) is settled that way when two parts hold it once each: tail of one
    to head of the other. An edge held by two parts TWICE each - a sliver
    whose two coincident corners share a neighbour - is settled when each
    part runs it once each way: each run pairs with the other part's
    opposite run.
    """
    parts = {}
    for entry in found:
        parts.setdefault(entry[0], []).append(entry)
    if len(parts) != 2:
        return None
    first, second = parts.values()
    if found[0][3] is None:
        if len(first) != 1 or len(second) != 1:
            return None
        (_, t1, h1, _, _), (_, t2, h2, _, _) = first[0], second[0]
        return [(t1, h2), (h1, t2)]
    if len(first) != 2 or len(second) != 2:
        return None
    pairs = []
    for run in first:
        forward = run[1] == run[3]
        match = [other for other in second if (other[1] == other[3])
                 != forward]
        if len(match) != 1:
            return None
        pairs += [(run[3], match[0][3]), (run[4], match[0][4])]
    return pairs


def _weld(parts: list):
    """Which vertex records of the parts (their ``nodes``, :func:`_share`)
    are one vertex, and where the parts meet in a way no weld explains.

    Returns ``(class of each record, seam statistics, unresolved)``;
    records are the parts' ``nodes`` in part order. Two records are welded
    when a boundary EDGE of one part and one of another have the same exact
    coordinates at both ends. Coordinates alone are not enough: an OBJ
    prints six decimals
    (number format 2, FINDINGS 2026-10-02), and RealityScan's 11-part
    export of NA167 048 (probe d_obj_parts_t2) holds seam vertices as
    pairs of coincident COPIES - distinct records at one printed position,
    joined by a zero-length edge, on both sides of the seam. Welding every
    record at a coordinate merged 30 vertices too many (20 degenerate
    faces, 13 non-manifold edges, in a model whose binary PLY is closed and
    manifold; 2026-10-03). The edges say which copy is which, and where
    they cannot, the faces' direction does (:func:`_pair_by_direction`).
    A coordinate edge still ambiguous is not welded, and a class that ends
    up holding two records of one part is dissolved, every record its own
    vertex: fail closed - an open seam, never a merge.

    Nor do coordinates say which records are one vertex where no edge
    does: the ONE-file OBJ of that same 048 model (probe
    b_obj_t2_parts_whole: MANIFOLD, watertight, 9,564,104 vertices) holds
    81 pairs of distinct records at one printed position, and welding the
    by-parts set at every coordinate two parts each hold once (tried
    2026-10-03 for the review) made 2 non-manifold edges that file does not
    have. So a coordinate held by two parts that no weld joins at that
    coordinate is returned as UNRESOLVED (``unresolved``: one record index
    per such coordinate) - a face of one part lying on the other's surface
    (the review's duplicate face and fin) and two distinct coincident
    vertices look the same there, and the set is not judged.
    """
    count = len(parts)
    where = np.concatenate([part.where for part in parts])
    records = where.shape[0]
    owner = np.concatenate([np.full(part.nodes.size, i, np.int64)
                            for i, part in enumerate(parts)])
    edge_node = np.concatenate([
        part.edge_node if part.edge_node is not None
        else np.ones(part.nodes.size, bool) for part in parts])
    offsets = np.cumsum([0] + [part.nodes.size for part in parts])
    tail = np.concatenate([part.tail + offsets[i]
                           for i, part in enumerate(parts)]).astype(np.int64)
    head = np.concatenate([part.head + offsets[i]
                           for i, part in enumerate(parts)]).astype(np.int64)
    holder = np.concatenate([np.full(part.tail.size, i, np.int64)
                             for i, part in enumerate(parts)])
    stats = {'part_boundary_edges': int(tail.size), 'seam_edges': 0,
             'open_edges': 0, 'crossing_edges': 0, 'coincident_edges': 0,
             'ambiguous_edges': 0, 'inconsistent_seam_edges': 0,
             'dissolved_vertices': 0, 'overlap_vertices': 0,
             'unresolved_coordinates': 0,
             'seam_by_part': {part.path.name: 0 for part in parts},
             'open_by_part': {part.path.name: 0 for part in parts}}
    if not records:
        return np.empty(0, np.int64), stats, np.empty(0, np.int64)
    _, spot = np.unique(where, axis=0, return_inverse=True)
    spot = spot.ravel()
    spots = int(spot.max()) + 1
    # Which parts hold each coordinate (:func:`_share` made every record at
    # a coordinate two parts hold a node, so this is whole).
    held = np.unique(spot * count + owner)
    parts_at = np.bincount(held // count, minlength=spots)
    shared = parts_at[spot] >= 2
    stats['overlap_vertices'] = int(np.count_nonzero(shared & ~edge_node))
    a, b = spot[tail], spot[head]
    # Each edge with its ends in coordinate order, so that a seam one part
    # runs a->b and the next b->a is one key.
    low_end = np.where(a <= b, tail, head)
    high_end = np.where(a <= b, head, tail)
    flow = np.where(a < b, 1, np.where(a > b, -1, 0))
    key = np.minimum(a, b) * (int(spot.max()) + 1) + np.maximum(a, b)
    _, edge, times = np.unique(key, return_inverse=True, return_counts=True)
    edge = edge.ravel()
    holders = np.bincount(np.unique(edge * count + holder) // count,
                          minlength=times.size)
    repeated = times > holders
    flat = np.bincount(edge, weights=(a == b), minlength=times.size) > 0
    balance = np.bincount(edge, weights=flow, minlength=times.size)

    # The bulk: every part holds the edge once, and its ends are apart.
    plain = ~repeated & ~flat & (times > 1)
    used = np.flatnonzero(plain[edge])
    used = used[np.argsort(edge[used], kind='stable')]
    same = edge[used][1:] == edge[used][:-1]
    left = [low_end[used][:-1][same], high_end[used][:-1][same]]
    right = [low_end[used][1:][same], high_end[used][1:][same]]

    # The rest, settled one by one (a handful in 21,000 seams on NA167).
    special = np.flatnonzero(((repeated & (holders > 1)) | flat)
                             & (times > 1))
    settled = np.zeros(times.size, bool)
    if special.size:
        occurrences = np.flatnonzero(np.isin(edge, special))
        occurrences = occurrences[np.argsort(edge[occurrences],
                                             kind='stable')]
        groups = np.split(occurrences, np.flatnonzero(
            np.diff(edge[occurrences])) + 1)
        for group in groups:
            found = [(int(holder[o]), int(tail[o]), int(head[o]),
                      None if a[o] == b[o] else int(low_end[o]),
                      None if a[o] == b[o] else int(high_end[o]))
                     for o in group]
            pairs = _pair_by_direction(found)
            if pairs is None:
                continue
            settled[edge[group[0]]] = True
            left.append(np.array([p[0] for p in pairs], np.int64))
            right.append(np.array([p[1] for p in pairs], np.int64))

    seam = (times == 2) & (holders == 2)
    stats.update(
        seam_edges=int(np.count_nonzero(seam)
                       + 2 * np.count_nonzero(settled & repeated)),
        open_edges=int(np.count_nonzero(times == 1)),
        crossing_edges=int(np.count_nonzero(plain & (times > 2))),
        coincident_edges=int(np.count_nonzero(repeated & (holders == 1))),
        ambiguous_edges=int(np.count_nonzero(np.isin(
            np.arange(times.size), special) & ~settled)),
        inconsistent_seam_edges=int(np.count_nonzero(
            seam & ~flat & (balance != 0))))
    for i, part in enumerate(parts):
        mine = edge[holder == i]
        stats['seam_by_part'][part.path.name] = int(
            np.count_nonzero(seam[mine]) + np.count_nonzero(
                (settled & repeated)[mine]))
        stats['open_by_part'][part.path.name] = int(
            np.count_nonzero(times[mine] == 1))

    root = _components(records, np.concatenate(left), np.concatenate(right))
    members = np.bincount(root, minlength=records)
    owners = np.bincount(np.unique(root * count + owner) // count,
                         minlength=records)
    clash = (members > owners)[root]
    stats['dissolved_vertices'] = int(np.count_nonzero(clash))
    root = np.where(clash, np.arange(records), root)
    unresolved = _unresolved(spot, owner, root, shared, count)
    stats['unresolved_coordinates'] = int(unresolved.size)
    return root, stats, unresolved


def _unresolved(spot, owner, root, shared, count: int) -> np.ndarray:
    """One record index per coordinate held by two or more parts whose
    parts are not all joined, at that coordinate, by the welds made: the
    (coordinate, part) pairs, linked whenever one welded vertex holds
    records of both, fall apart into more than one group. In a clean
    partition every vertex two parts share is on a seam edge of both (the
    faces round it are split between them, and every change of part round
    it is an edge both hold), so it is welded and nothing is unresolved.
    Fail closed (:func:`_weld`)."""
    rows = np.flatnonzero(shared)
    if not rows.size:
        return rows
    pair_key, node = np.unique(spot[rows] * count + owner[rows],
                               return_inverse=True)
    node = node.ravel()
    order = np.argsort(root[rows], kind='stable')
    together = root[rows][order][1:] == root[rows][order][:-1]
    group = _components(pair_key.size, node[order][:-1][together],
                        node[order][1:][together])
    at = pair_key // count
    groups_at = np.bincount(np.unique(at * pair_key.size + group)
                            // pair_key.size, minlength=int(at.max()) + 1)
    torn = np.flatnonzero(groups_at > 1)
    first = np.full(int(at.max()) + 1, np.iinfo(np.int64).min, np.int64)
    np.maximum.at(first, spot[rows], -rows)   # smallest record per coordinate
    return np.sort(-first[torn])


def _assemble(parts: list, started: float) -> SetReport:
    """Weld the parts (:func:`_weld`) and judge the model they make.

    Only BOUNDARY vertex records are welded, along matched edges: a seam
    vertex is on the boundary of every part that holds it (the faces round
    it are split between them). EVERY record whose coordinates another
    part holds is looked at too (:func:`_share`), never welded by its
    coordinates alone: a face of one part lying on another's surface
    shares no boundary edge with it (review 2026-10-03), and where nothing
    joins two parts at a coordinate they share the set is not judged
    (:func:`_unresolved`).
    """
    names = [part.path.name for part in parts]
    base, fmt = parts[0].mesh.base, parts[0].mesh.format
    _share(parts)
    root, stats, unresolved = _weld(parts)
    local = np.concatenate([part.nodes for part in parts])
    owner = np.concatenate([np.full(part.nodes.size, i, np.int64)
                            for i, part in enumerate(parts)])
    where = np.concatenate([part.where for part in parts])
    unresolved_samples = tuple(
        tuple(f'{names[owner[r]]}:{local[r] + base}'
              for r in np.flatnonzero((where == where[at]).all(axis=1)))
        for at in unresolved[:SAMPLES])
    del where
    if root.size:
        _, first, welded = np.unique(root, return_index=True,
                                     return_inverse=True)
        welded = welded.ravel()
    else:
        first = welded = np.empty(0, np.int64)
    shared = first.size
    total = shared + sum(part.mesh.vertex_count - part.nodes.size
                         for part in parts)
    if total > MAX_VERTICES:
        raise MeshTopologyError(
            f'{set_name([p.path for p in parts])}: {total:,} vertices '
            f'together, more than the {MAX_VERTICES:,} this reader holds.',
            parts[0].path)
    origin_part = np.empty(total, np.int32)
    origin_local = np.empty(total, np.int64)
    origin_part[:shared] = owner[first]
    origin_local[:shared] = local[first]

    groups: dict[int, list] = {}
    next_id = shared
    at = 0
    for i, part in enumerate(parts):
        count = part.mesh.vertex_count
        inner = np.ones(count, bool)
        inner[part.nodes] = False
        inner = np.flatnonzero(inner)
        remap = np.empty(count, np.int64)
        remap[inner] = np.arange(next_id, next_id + inner.size)
        origin_part[next_id:next_id + inner.size] = i
        origin_local[next_id:next_id + inner.size] = inner
        next_id += inner.size
        remap[part.nodes] = welded[at:at + part.nodes.size]
        at += part.nodes.size
        for corners, rows in part.mesh.groups.items():
            groups.setdefault(corners, []).append(
                remap[rows].astype(np.int32))
        part.mesh = None

    name = set_name([part.path for part in parts])
    model = Mesh(parts[0].path.parent / name, fmt, total,
                 {corners: np.concatenate(pieces)
                  for corners, pieces in sorted(groups.items())}, base)
    groups.clear()
    assembled = _analyse(model)[0]
    del model

    def named(value: int) -> str:
        vertex = value - base
        return f'{names[origin_part[vertex]]}:{origin_local[vertex] + base}'

    samples = {}
    for kind, rows in assembled.samples.items():
        columns = _VERTEX_COLUMNS.get(kind)
        samples[kind] = [[named(value) if columns is None or c in columns
                          else value for c, value in enumerate(row)]
                         for row in rows]
    assembled = dataclasses.replace(assembled, samples=samples)
    # Fail closed: an unresolved coordinate is a place the welded model
    # cannot speak for (module docstring, BY-PARTS SETS), so the set is
    # not passed, whatever the welded model reads.
    judged = not unresolved.size
    return SetReport(
        name=name, folder=str(parts[0].path.parent), parts=tuple(names),
        assembled=assembled, unresolved_samples=unresolved_samples,
        judged=judged, manifold=judged and assembled.manifold,
        watertight=judged and assembled.watertight,
        seconds=round(time.perf_counter() - started, 3), **stats)


def check_set(paths) -> tuple[list, SetReport]:
    """The parts of one by-parts export: each part's own report, and the
    report of the model they form (:class:`SetReport`), which is the
    verdict - a part's own fan test can see a pinch where its faces round
    a seam vertex continue in the next part. Raises MeshTopologyError
    (``path`` naming the part) when a part cannot be read: there is no set
    verdict without every part. Holds every part's faces at once, as one
    file of the same size would be held."""
    started = time.perf_counter()
    reports, parts = [], []
    for path in (Path(p) for p in paths):
        report, part = _read_part(path)
        reports.append(report)
        parts.append(part)
    return reports, _assemble(parts, started)


def set_name(paths) -> str:
    """``<stem>_NNNNNNN.<ext>`` for the parts of a set; a lone file's name."""
    first = Path(paths[0])
    match = PART_RE.match(first.stem)
    if match is None or len(paths) < 2:
        return first.name
    return f'{match.group("stem")}_NNNNNNN{first.suffix}'


def group_sets(paths) -> list[list[Path]]:
    """Files grouped into by-parts sets (same folder, stem and extension,
    ``<stem>_NNNNNNN``); every other file is a group of its own."""
    groups: dict[tuple, list[Path]] = {}
    for path in sorted(Path(p) for p in paths):
        match = PART_RE.match(path.stem)
        key = ((path.parent, match.group('stem').lower(),
                path.suffix.lower()) if match else (path,))
        groups.setdefault(key, []).append(path)
    return list(groups.values())


def check_group(paths) -> GroupResult:
    """One file, or one by-parts set from :func:`group_sets`, never
    raising for a file: what could not be read is in ``unread``, what has
    no face in ``skipped``. A set with a part that cannot be read is judged
    part by part, with no set verdict."""
    paths = [Path(p) for p in paths]
    if len(paths) > 1:
        try:
            reports, assembled = check_set(paths)
            return GroupResult(reports, assembled, [], [])
        except (MeshTopologyError, OSError):
            pass
    result = GroupResult([], None, [], [])
    for path in paths:
        try:
            result.reports.append(check_file(path))
        except NotAMeshError as exc:
            result.skipped.append((path, str(exc)))
        except (MeshTopologyError, OSError) as exc:
            result.unread.append((path, str(exc)))
    return result


def mesh_files(directory: Path) -> list[Path]:
    """Every OBJ, PLY and other mesh file under a folder, sorted; staging
    folders are skipped (SKIPPED_DIRS)."""
    directory = Path(directory)
    wanted = READ_EXTENSIONS | UNREAD_MESH_EXTENSIONS
    return [path for path in sorted(directory.rglob('*'))
            if path.is_file() and path.suffix.lower() in wanted
            and not SKIPPED_DIRS & set(path.relative_to(directory).parts[:-1])]


def check_path(path) -> dict:
    """A file or every mesh under a folder: the CLI's verdict as data.

    ``{'ok', 'verdict', 'path', 'files', 'sets', 'skipped', 'unchecked',
    'message'}``. ``verdict`` is 'manifold' (exit 0), 'not-manifold' (2)
    or 'unchecked' (4: a mesh that could not be read, none read, or a
    by-parts set that could not be judged as one model). Raises
    MeshTopologyError for a path that is not there.
    """
    path = Path(path)
    if path.is_dir():
        files = mesh_files(path)
    elif path.is_file():
        files = [path]
    else:
        raise MeshTopologyError(f'{path} is not a file or a folder.', path)
    readable = [p for p in files if p.suffix.lower() in READ_EXTENSIONS]
    unchecked = [{'file': str(p), 'reason': (
        f'{p.suffix} is not read by this module (OBJ and PLY only); export '
        'the model as OBJ to check it.')}
        for p in files if p.suffix.lower() not in READ_EXTENSIONS]
    reports, sets, skipped = [], [], []
    for group in group_sets(readable):
        result = check_group(group)
        part_of = set_name(group) if len(group) > 1 else None
        reports += [{**report.as_dict(), 'part_of': part_of}
                    for report in result.reports]
        if result.set:
            sets.append(result.set.as_dict())
            if not result.set.judged and result.set.assembled.manifold:
                # Fail closed (review 2026-10-03): what the model is at a
                # coordinate two parts hold with no seam between them
                # cannot be told from these files, so it is not a pass.
                unchecked.append({'file': str(group[0].parent / part_of),
                                  'reason': (
                    'not judged as one model: '
                    f'{result.set.unresolved_coordinates:,} coordinate(s) '
                    'held by two parts that no seam joins there - a face of '
                    'one part lying on the other, or two separate vertices '
                    'printed alike; export the model as ONE file and check '
                    'that (records: '
                    f'{[list(at) for at in result.set.unresolved_samples]})')})
        elif part_of:
            # A part's own verdict is no verdict on the model (check_set),
            # so a set that could not be welded is not checked.
            unchecked.append({'file': str(group[0].parent / part_of),
                              'reason': 'not judged as one model: a part '
                              'could not be read or holds no face (below)'})
        skipped += [{'file': str(p), 'reason': why}
                    for p, why in result.skipped]
        unchecked += [{'file': str(p), 'reason': why}
                      for p, why in result.unread]
    # A set not judged is in ``unchecked`` (above) unless its welded model
    # is itself not manifold: what the edges joined is a model, and its
    # defects are real whatever else could not be joined.
    bad = ([r['path'] for r in reports
            if not r['part_of'] and not r['manifold']]
           + [s['name'] for s in sets if not s['assembled']['manifold']])
    if bad:
        verdict = 'not-manifold'
    elif unchecked or not reports:
        verdict = 'unchecked'
    else:
        verdict = 'manifold'
    if not reports and not unchecked:
        message = (f'no mesh with faces in {path}: nothing was checked, '
                   'and that is not a pass.')
    else:
        message = (f'{len(reports)} mesh file(s) read, {len(sets)} by-parts '
                   f'set(s); not manifold: {len(bad)}; not checked: '
                   f'{len(unchecked)}; skipped (no faces): {len(skipped)}')
    return {'ok': verdict == 'manifold', 'verdict': verdict,
            'path': str(path), 'files': reports, 'sets': sets,
            'skipped': skipped, 'unchecked': unchecked, 'message': message}


# --------------------------------------------------------------------------
# Words
# --------------------------------------------------------------------------

def _shape(polygons: dict) -> str:
    names = {3: 'triangles', 4: 'quads'}
    return ', '.join(f'{n:,} {names.get(int(k), f"{k}-gons")}'
                     for k, n in sorted(polygons.items(),
                                        key=lambda item: int(item[0])))


def summary(report) -> str:
    """One line of counts for a TopologyReport (or its ``as_dict()``)."""
    r = report if isinstance(report, dict) else report.as_dict()
    loops = (f' in {r["boundary_loops"]:,} loop(s) (largest '
             f'{", ".join(f"{n:,}" for n in r["largest_loops"])} edges)'
             if r['boundary_edges'] else '')
    return (f'{r["faces"]:,} faces ({_shape(r["polygons"])}), '
            f'{r["vertices"]:,} vertices, {r["edges"]:,} edges; boundary '
            f'{r["boundary_edges"]:,} edges{loops}; non-manifold '
            f'{r["nonmanifold_edges"]:,} edges, '
            f'{r["nonmanifold_vertices"]:,} vertices; inconsistently '
            f'oriented {r["inconsistent_edges"]:,} edges; degenerate '
            f'{r["degenerate_faces"]:,}, duplicate {r["duplicate_faces"]:,} '
            f'faces; {r["components"]:,} component(s); '
            f'{r["isolated_vertices"]:,} isolated vertices')


def verdict_words(report) -> str:
    r = report if isinstance(report, dict) else report.as_dict()
    if r.get('judged') is False and r['assembled']['manifold']:
        return (f'NOT JUDGED ({r["unresolved_coordinates"]:,} coordinate(s) '
                'held by two parts that no seam joins there)')
    if not r['manifold']:
        return 'NOT MANIFOLD'
    return 'MANIFOLD, watertight' if r['watertight'] else \
        'MANIFOLD, not watertight'


def seam_summary(report) -> str:
    """One line on the seams of a SetReport (or its ``as_dict()``)."""
    s = report if isinstance(report, dict) else report.as_dict()
    return (f'{len(s["parts"])} parts, {s["part_boundary_edges"]:,} '
            f'part-boundary edges: {s["seam_edges"]:,} seam edges shared by '
            'two parts (boundaries by construction, not holes), '
            f'{s["open_edges"]:,} open (holes of the assembled model), '
            f'{s["crossing_edges"]:,} on more than two part boundaries, '
            f'{s["coincident_edges"]:,} coincident within one part, '
            f'{s["ambiguous_edges"]:,} too ambiguous to weld, '
            f'{s["inconsistent_seam_edges"]:,} seams run the same way by '
            f'both parts; {s["dissolved_vertices"]:,} vertex records left '
            'unwelded because their matches disagreed; '
            f'{s["overlap_vertices"]:,} records inside one part (on none of '
            'its boundary edges) at a coordinate another part holds; '
            f'{s["unresolved_coordinates"]:,} coordinates held by two parts '
            'that no weld joins there (not judged)')


_SAMPLE_LABELS = {
    'nonmanifold_edges': 'non-manifold edges [v, w, faces on it]',
    'nonmanifold_vertices': 'non-manifold vertices [v, fans]',
    'inconsistent_edges': 'inconsistently oriented edges [v, w]',
    'duplicate_faces': 'duplicate faces [vertices, sorted]',
    'degenerate_faces': 'degenerate faces [vertices]',
}


def _ascii(text: str) -> str:
    """The cp1252 console raises on what it cannot encode
    (CONTRIBUTING.md, Environment)."""
    return text.encode('ascii', 'backslashreplace').decode('ascii')


def _print_samples(report: dict) -> None:
    for kind, rows in report['samples'].items():
        if rows:
            print(_ascii(f'    e.g. {_SAMPLE_LABELS[kind]}, vertices '
                         f'numbered from {report["index_base"]}: {rows}'))


def _print(result: dict) -> None:
    for r in result['files']:
        if r['part_of']:
            print(_ascii(
                f'{Path(r["path"]).name}: {verdict_words(r)} on its own '
                f'[part of {r["part_of"]}: its seams with the other parts '
                'are boundaries by construction, and a seam vertex can '
                'look pinched within one part; the set is judged as one '
                'model below]'))
        else:
            print(_ascii(f'{Path(r["path"]).name}: {verdict_words(r)}'))
        print(_ascii(f'    {summary(r)}; {r["seconds"]:.1f} s'))
        _print_samples(r)
    for s in result['sets']:
        print(_ascii(f'set {s["name"]}, its {len(s["parts"])} parts welded '
                     'along their shared boundary edges: '
                     f'{verdict_words(s)}'))
        print(_ascii(f'    {summary(s["assembled"])}; {s["seconds"]:.1f} s'))
        print(_ascii(f'    {seam_summary(s)}'))
        _print_samples(s['assembled'])
        if s['unresolved_samples']:
            print(_ascii('    e.g. records at a coordinate no seam joins '
                         '[part file:vertex, ...]: '
                         f'{s["unresolved_samples"]}'))
    for entry in result['skipped']:
        print(_ascii(f'skipped {entry["file"]}: {entry["reason"]}'))
    for entry in result['unchecked']:
        print(_ascii(f'NOT CHECKED {entry["file"]}: {entry["reason"]}'))
    shown = {'manifold': 'MANIFOLD', 'not-manifold': 'NOT MANIFOLD',
             'unchecked': 'NOT CHECKED'}[result['verdict']]
    print(_ascii(f'mesh topology: {shown} - {result["message"]}'))


class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    """argparse exits 2 on a bad command line, and 2 here means NOT
    MANIFOLD."""

    def error(self, message):
        raise _UsageError(f'{self.format_usage()}{self.prog}: {message}')


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(
        prog='python -m modules.mesh_topology',
        description='Is an exported mesh manifold? Reads every face of an '
                    'OBJ or PLY (or every one under a folder). Exit 0 '
                    'manifold, 2 not manifold, 4 usage or not checked.')
    parser.add_argument('path', metavar='FILE|DIR')
    parser.add_argument('--json', action='store_true',
                        help='print the full result as JSON')
    try:
        args = parser.parse_args(argv)
        result = check_path(Path(args.path))
    except (_UsageError, MeshTopologyError) as exc:
        print(_ascii(f'mesh topology: usage error: {exc}'), file=sys.stderr)
        return EXIT_USAGE
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        _print(result)
    return {'manifold': EXIT_OK, 'not-manifold': EXIT_NOT_MANIFOLD,
            'unchecked': EXIT_USAGE}[result['verdict']]


if __name__ == '__main__':
    sys.exit(main())
