"""mesh_topology: is an exported mesh manifold, read from the file.

RealityScan's Check Topology has no CLI command (docs/rs-reference/02,
10 sec. 6.2), and the owner's deliverable is "smallest manifold mesh and
reprojected" (2026-10-03), so manifoldness is read from the exported OBJ or
PLY. Every case is a small mesh whose answer is known by construction - a
cube, a cube with a hole, two cubes on one edge, two tetrahedra on one
vertex, a flipped face, a Moebius strip - and a brute-force reference,
written for clarity rather than speed, that the vectorised counts must
equal on random face soups and damaged grids, at any block, sweep and
chunk size.

Hermetic: every file is written into ``tmp_path``. Nothing is read from the
NA167 folder (the real 048 measurement is quoted in the module docstring),
and nothing starts RealityScan.
"""
import io
import json
import os
import struct
import sys
from collections import Counter, defaultdict

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

np = pytest.importorskip("numpy")

from modules import mesh_topology as mt  # noqa: E402
from modules.mesh_topology import (  # noqa: E402
    MeshTopologyError, NotAMeshError, check_file, check_set)

# A unit cube, every triangle wound the same way (outward), 1-based.
CUBE_V = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
          (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
CUBE_F = [(1, 3, 2), (1, 4, 3), (5, 6, 7), (5, 7, 8), (1, 2, 6), (1, 6, 5),
          (2, 3, 7), (2, 7, 6), (3, 4, 8), (3, 8, 7), (4, 1, 5), (4, 5, 8)]
# The same cube as six quads.
QUAD_F = [(1, 4, 3, 2), (5, 6, 7, 8), (1, 2, 6, 5), (2, 3, 7, 6),
          (3, 4, 8, 7), (4, 1, 5, 8)]
# A tetrahedron, outward, 1-based.
TETRA_V = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
TETRA_F = [(1, 3, 2), (1, 2, 4), (2, 3, 4), (3, 1, 4)]


def obj_text(vertices, faces, form="plain", newline="\n", indent=""):
    """An OBJ of 1-based faces; ``form`` is how each face token is written."""
    lines = ["# test mesh", "mtllib m.mtl", "o part"]
    lines += ["%sv %r %r %r" % ((indent,) + tuple(map(float, v)))
              for v in vertices]
    lines += ["vt 0.5 0.5", "vn 0 0 1", "usemtl m_u1_v1", "s off"]
    for face in faces:
        if form == "plain":
            tokens = ["%d" % i for i in face]
        elif form == "vt":
            tokens = ["%d/1" % i for i in face]
        elif form == "vn":
            tokens = ["%d//1" % i for i in face]
        elif form == "vtvn":
            tokens = ["%d/1/1" % i for i in face]
        elif form == "negative":
            tokens = ["%d" % (i - len(vertices) - 1) for i in face]
        elif form == "tabs":
            tokens = ["%d" % i for i in face]
            lines.append(indent + "f\t" + "\t".join(tokens))
            continue
        else:
            raise AssertionError(form)
        lines.append(indent + "f " + " ".join(tokens))
    return newline.join(lines) + newline


def write_obj(folder, name, vertices, faces, **kwargs):
    path = folder / name
    path.write_bytes(obj_text(vertices, faces, **kwargs).encode("ascii"))
    return path


def ply_bytes(vertices, faces, fmt="binary_little_endian",
              vertex_props=("x", "y", "z"), face_extra=False):
    """A PLY of 0-based faces. ``vertex_props`` beyond x, y, z are written
    as 0.5 (RealityScan writes x y z nx ny nz red green blue, all float);
    ``face_extra`` adds a scalar before the index list and a texcoord list
    after it."""
    header = ["ply", "format %s 1.0" % fmt, "comment Created in RealityScan",
              "element vertex %d" % len(vertices)]
    header += ["property float %s" % name for name in vertex_props]
    header += ["element face %d" % len(faces)]
    if face_extra:
        header.append("property uchar flags")
    header.append("property list uchar int vertex_indices")
    if face_extra:
        header.append("property list uchar float texcoord")
    header.append("end_header")
    out = ("\n".join(header) + "\n").encode("ascii")

    def values(vertex):
        return list(map(float, vertex)) + [0.5] * (len(vertex_props) - 3)

    if fmt == "ascii":
        body = [" ".join("%r" % x for x in values(v)) for v in vertices]
        for face in faces:
            row = (["7"] if face_extra else []) + [str(len(face))]
            row += [str(i) for i in face]
            if face_extra:
                row += ["6"] + ["0.25"] * 6
            body.append(" ".join(row))
        return out + ("\n".join(body) + "\n").encode("ascii")
    endian = "<" if fmt == "binary_little_endian" else ">"
    for vertex in vertices:
        out += struct.pack(endian + "f" * len(vertex_props), *values(vertex))
    for face in faces:
        if face_extra:
            out += struct.pack(endian + "B", 7)
        out += struct.pack(endian + "B%di" % len(face), len(face), *face)
        if face_extra:
            out += struct.pack(endian + "B6f", 6, *([0.25] * 6))
    return out


def zero_based(faces):
    return [tuple(i - 1 for i in face) for face in faces]


# --------------------------------------------------------------------------
# The reference: the definitions of the module docstring, in plain Python
# --------------------------------------------------------------------------

def _find(parent, x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def reference(faces, vertices):
    """Every count of a TopologyReport, by brute force over 0-based faces."""
    good = [tuple(f) for f in faces if len(set(f)) == len(f)]
    sides = defaultdict(list)
    for face in good:
        for i, a in enumerate(face):
            b = face[(i + 1) % len(face)]
            sides[(min(a, b), max(a, b))].append((a, b))
    boundary = [edge for edge, runs in sides.items() if len(runs) == 1]

    corners_at = defaultdict(list)
    for face in good:
        for i, v in enumerate(face):
            corners_at[v].append((face[(i + 1) % len(face)], face[i - 1]))
    pinched = 0
    for corners in corners_at.values():
        parent = list(range(len(corners)))
        by_neighbour = defaultdict(list)
        for c, (after, before) in enumerate(corners):
            by_neighbour[after].append(c)
            by_neighbour[before].append(c)
        for joined in by_neighbour.values():
            for c in joined[1:]:
                parent[_find(parent, c)] = _find(parent, joined[0])
        if len({_find(parent, c) for c in range(len(corners))}) > 1:
            pinched += 1

    parent = list(range(vertices))
    for face in good:
        for a, b in zip(face, face[1:]):
            parent[_find(parent, a)] = _find(parent, b)
    used = {v for face in good for v in face}
    per_root = Counter(_find(parent, face[0]) for face in good)

    loop_parent = {v: v for edge in boundary for v in edge}
    degree = Counter(v for edge in boundary for v in edge)
    for a, b in boundary:
        loop_parent[_find(loop_parent, a)] = _find(loop_parent, b)
    loops = Counter(_find(loop_parent, a) for a, _ in boundary)

    nonmanifold_edges = sum(1 for runs in sides.values() if len(runs) > 2)
    return {
        "faces": len(faces),
        "degenerate_faces": len(faces) - len(good),
        "duplicate_faces": sum(n - 1 for n in Counter(
            frozenset(face) for face in good).values()),
        "edges": len(sides),
        "boundary_edges": len(boundary),
        "boundary_loops": len(loops),
        "largest_loops": tuple(sorted(loops.values(), reverse=True)[:5]),
        "loop_pinch_vertices": sum(1 for n in degree.values() if n > 2),
        "nonmanifold_edges": nonmanifold_edges,
        "nonmanifold_vertices": pinched,
        "inconsistent_edges": sum(1 for runs in sides.values()
                                  if len(runs) == 2 and runs[0] == runs[1]),
        "components": len(per_root),
        "largest_components": tuple(sorted(per_root.values(),
                                           reverse=True)[:5]),
        "isolated_vertices": vertices - len(used),
        "euler_characteristic": len(used) - len(sides) + len(good),
        "manifold": nonmanifold_edges == 0 and pinched == 0,
        "watertight": (nonmanifold_edges == 0 and pinched == 0
                       and not boundary),
    }


def as_reference(report):
    return {key: getattr(report, key) for key in reference([(0, 1, 2)], 3)}


def soup(seed):
    """Random faces over a handful of vertices: every defect at once."""
    rng = np.random.default_rng(seed)
    vertices = int(rng.integers(5, 14))
    faces = []
    for _ in range(int(rng.integers(4, 40))):
        size = int(rng.choice([3, 3, 3, 4, 5]))
        faces.append(tuple(int(i) for i in rng.integers(0, vertices, size)))
    return vertices, faces


def damaged_grid(seed, side=7):
    """A triangulated grid, then holes, flips, duplicates and a pinch."""
    rng = np.random.default_rng(seed)
    faces = []
    for r in range(side - 1):
        for c in range(side - 1):
            a = r * side + c
            faces += [(a, a + 1, a + side + 1), (a, a + side + 1, a + side)]
    rng.shuffle(faces)
    faces = [tuple(f) for f in faces[int(rng.integers(0, 6)):]]
    for i in rng.integers(0, len(faces), 3):
        faces[i] = faces[i][::-1]
    faces += [faces[int(i)] for i in rng.integers(0, len(faces), 2)]
    extra = side * side
    faces += [(0, extra, extra + 1), (extra + 2, extra + 3, extra + 4)]
    return extra + 6, faces


# --------------------------------------------------------------------------
# Known answers
# --------------------------------------------------------------------------

def test_a_cube_is_closed_and_manifold(tmp_path):
    report = check_file(write_obj(tmp_path, "cube.obj", CUBE_V, CUBE_F))
    assert (report.vertices, report.faces, report.edges) == (8, 12, 18)
    assert report.polygons == {3: 12}
    assert report.boundary_edges == report.boundary_loops == 0
    assert report.nonmanifold_edges == report.nonmanifold_vertices == 0
    assert report.inconsistent_edges == report.duplicate_faces == 0
    assert report.components == 1 and report.largest_components == (12,)
    assert report.euler_characteristic == 2
    assert report.manifold and report.watertight
    assert report.index_base == 1 and report.format == "obj"


@pytest.mark.parametrize("removed, edges", [(CUBE_F[:1], 3),
                                            (CUBE_F[:2], 4)])
def test_a_cube_minus_a_face_has_one_hole(tmp_path, removed, edges):
    faces = [face for face in CUBE_F if face not in removed]
    report = check_file(write_obj(tmp_path, "open.obj", CUBE_V, faces))
    assert report.boundary_edges == edges
    assert report.boundary_loops == 1 and report.largest_loops == (edges,)
    assert report.manifold and not report.watertight
    assert report.euler_characteristic == 1


def test_two_cubes_sharing_an_edge_have_a_non_manifold_edge(tmp_path):
    """The second cube sits at (1, 1, 0): its vertices 1 and 5 are the
    first cube's 3 and 7, so edge 3-7 is a side of four faces. The vertices
    on it are counted under the edge, never twice (module docstring)."""
    vertices = CUBE_V + [(x + 1, y + 1, z) for x, y, z in CUBE_V]
    shared = {9: 3, 13: 7}
    faces = CUBE_F + [tuple(shared.get(i + 8, i + 8) for i in face)
                      for face in CUBE_F]
    report = check_file(write_obj(tmp_path, "two.obj", vertices, faces))
    assert report.nonmanifold_edges == 1
    assert report.samples["nonmanifold_edges"] == [[3, 7, 4]]
    assert report.nonmanifold_vertices == 0
    assert report.isolated_vertices == 2
    assert report.components == 1
    assert not report.manifold and not report.watertight


def test_two_tetrahedra_touching_at_a_vertex_have_a_non_manifold_vertex(
        tmp_path):
    """A bow-tie of two closed surfaces: every edge has two faces, and the
    shared tip has two fans."""
    vertices = TETRA_V + [(0, 0, 2), (1, 0, 2), (0, 1, 2)]
    tip = {5: 4}
    second = [tuple(tip.get(i + 4, i + 3) for i in face) for face in TETRA_F]
    faces = TETRA_F + second
    report = check_file(write_obj(tmp_path, "tips.obj", vertices, faces))
    assert report.nonmanifold_edges == 0
    assert report.nonmanifold_vertices == 1
    assert report.samples["nonmanifold_vertices"] == [[4, 2]]
    assert report.boundary_edges == 0 and report.components == 1
    assert not report.manifold


def test_a_flipped_face_is_inconsistently_oriented_and_still_manifold(
        tmp_path):
    faces = [CUBE_F[0][::-1]] + CUBE_F[1:]
    report = check_file(write_obj(tmp_path, "flip.obj", CUBE_V, faces))
    assert report.inconsistent_edges == 3
    assert sorted(report.samples["inconsistent_edges"]) == [
        [1, 2], [1, 3], [2, 3]]
    assert report.manifold and report.watertight


def test_degenerate_faces_are_counted_and_left_out(tmp_path):
    """A sliver (a, a, b) has no area; counted in, it would make edge a-b a
    side of three faces."""
    faces = CUBE_F + [(1, 1, 2), (2, 3, 2)]
    report = check_file(write_obj(tmp_path, "deg.obj", CUBE_V, faces))
    assert report.faces == 14 and report.degenerate_faces == 2
    assert report.samples["degenerate_faces"] == [[1, 1, 2], [2, 3, 2]]
    assert report.edges == 18 and report.nonmanifold_edges == 0
    assert report.manifold and report.watertight


def test_every_face_degenerate_is_refused(tmp_path):
    path = write_obj(tmp_path, "slivers.obj", CUBE_V, [(1, 1, 2), (3, 3, 3)])
    with pytest.raises(MeshTopologyError, match="no surface to judge"):
        check_file(path)


def test_a_duplicate_face_is_counted_and_makes_its_edges_non_manifold(
        tmp_path):
    report = check_file(write_obj(tmp_path, "dup.obj", CUBE_V,
                                  CUBE_F + [CUBE_F[4]]))
    assert report.duplicate_faces == 1
    assert report.samples["duplicate_faces"] == [[1, 2, 6]]
    assert report.nonmanifold_edges == 3 and not report.manifold


def test_one_face_wound_both_ways_is_a_closed_duplicate(tmp_path):
    """The two-face OBJ of test_export_oracle: f 1 2 3 and f 1 3 2 - every
    edge has two faces running opposite ways, so it is closed and manifold,
    and the second face is a duplicate of the first."""
    report = check_file(write_obj(tmp_path, "pillow.obj", TETRA_V[:3],
                                  [(1, 2, 3), (1, 3, 2)]))
    assert report.duplicate_faces == 1
    assert report.manifold and report.watertight
    assert report.inconsistent_edges == 0


def test_quads_are_kept_as_polygons(tmp_path):
    """No diagonal is invented: a quad cube has 12 edges, not 18."""
    report = check_file(write_obj(tmp_path, "quads.obj", CUBE_V, QUAD_F))
    assert report.polygons == {4: 6}
    assert report.edges == 12 and report.euler_characteristic == 2
    assert report.manifold and report.watertight
    mixed = QUAD_F[1:] + [(1, 4, 3), (1, 3, 2)]
    report = check_file(write_obj(tmp_path, "mixed.obj", CUBE_V, mixed))
    assert report.polygons == {3: 2, 4: 5} and report.edges == 13
    assert report.watertight


def test_components_and_isolated_vertices(tmp_path):
    vertices = CUBE_V + [(x + 5, y, z) for x, y, z in CUBE_V] + [(9, 9, 9)]
    faces = CUBE_F + [tuple(i + 8 for i in face) for face in CUBE_F]
    report = check_file(write_obj(tmp_path, "pair.obj", vertices, faces))
    assert report.components == 2 and report.largest_components == (12, 12)
    assert report.isolated_vertices == 1
    assert report.euler_characteristic == 4
    assert report.watertight


def test_an_open_tube_has_two_loops(tmp_path):
    """A cube without top and bottom: a cylinder, two rims of four."""
    sides = [face for face in CUBE_F[4:]]
    report = check_file(write_obj(tmp_path, "tube.obj", CUBE_V, sides))
    assert report.boundary_edges == 8
    assert report.boundary_loops == 2 and report.largest_loops == (4, 4)
    assert report.euler_characteristic == 0 and report.manifold


def test_loops_touching_at_a_vertex_are_one_group(tmp_path):
    """Two triangles sharing one vertex: one pinch, one boundary group."""
    vertices = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0)]
    report = check_file(write_obj(tmp_path, "bow.obj", vertices,
                                  [(1, 2, 3), (1, 4, 5)]))
    assert report.boundary_edges == 6 and report.boundary_loops == 1
    assert report.loop_pinch_vertices == 1
    assert report.nonmanifold_vertices == 1 and not report.manifold


def test_a_moebius_strip_cannot_be_oriented(tmp_path):
    """Five quads round a loop with a half twist: one boundary of ten
    edges (a band without the twist has two), and no winding agrees with
    every neighbour."""
    top = list(range(1, 6))
    bottom = list(range(6, 11))
    vertices = [(i, 0, 1) for i in range(5)] + [(i, 0, 0) for i in range(5)]
    faces = [(top[i], top[i + 1], bottom[i + 1], bottom[i]) for i in range(4)]
    faces.append((top[4], bottom[0], top[0], bottom[4]))
    report = check_file(write_obj(tmp_path, "moebius.obj", vertices, faces))
    assert report.boundary_edges == 10 and report.boundary_loops == 1
    assert report.inconsistent_edges >= 1
    assert report.manifold and report.euler_characteristic == 0


# --------------------------------------------------------------------------
# The vectorised counts against the reference
# --------------------------------------------------------------------------

@pytest.mark.parametrize("seed", range(40))
def test_counts_equal_the_reference_on_random_soups(tmp_path, seed):
    vertices, faces = soup(seed)
    points = [(i, i * i % 7, i % 3) for i in range(vertices)]
    path = write_obj(tmp_path, "soup.obj", points,
                     [tuple(i + 1 for i in face) for face in faces])
    try:
        report = check_file(path)
    except MeshTopologyError:
        assert all(len(set(face)) < len(face) for face in faces)
        return
    assert as_reference(report) == reference(faces, vertices)


@pytest.mark.parametrize("seed", range(20))
def test_counts_equal_the_reference_on_damaged_grids(tmp_path, seed):
    vertices, faces = damaged_grid(seed)
    points = [(i, 0, 0) for i in range(vertices)]
    report = check_file(write_obj(tmp_path, "grid.obj", points,
                                  [tuple(i + 1 for i in f) for f in faces]))
    assert as_reference(report) == reference(faces, vertices)


@pytest.mark.parametrize("seed", range(6))
def test_block_sweep_and_chunk_sizes_do_not_change_the_answer(
        tmp_path, monkeypatch, seed):
    """Every face split across vertex blocks, union-find slices and OBJ
    chunks - including lines cut in two by a chunk boundary - must give
    what one block, one slice and one chunk give."""
    vertices, faces = damaged_grid(seed, side=12)
    faces += soup(seed)[1]
    points = [(i, 1, 2) for i in range(vertices)]
    path = write_obj(tmp_path, "grid.obj", points,
                     [tuple(i + 1 for i in f) for f in faces], form="vt")
    whole = check_file(path)
    monkeypatch.setattr(mt, "BLOCK_CORNERS", 7)
    monkeypatch.setattr(mt, "SWEEP_ROWS", 5)
    monkeypatch.setattr(mt, "OBJ_CHUNK_BYTES", 41)
    small = check_file(path)
    assert dataclass_counts(small) == dataclass_counts(whole)
    assert as_reference(small) == reference(faces, vertices)


def dataclass_counts(report):
    out = report.as_dict()
    out.pop("seconds")
    return out


# --------------------------------------------------------------------------
# Reading OBJ
# --------------------------------------------------------------------------

@pytest.mark.parametrize("kwargs", [
    {"form": "plain"}, {"form": "vt"}, {"form": "vn"}, {"form": "vtvn"},
    {"form": "negative"}, {"form": "tabs"}, {"newline": "\r\n"},
    {"form": "vtvn", "newline": "\r\n"}, {"indent": "  "},
    {"indent": "\t", "form": "tabs"},
], ids=lambda kw: "-".join("%s=%r" % item for item in kw.items()))
def test_every_obj_face_form_reads_the_position_index(tmp_path, kwargs):
    report = check_file(write_obj(tmp_path, "cube.obj", CUBE_V, CUBE_F,
                                  **kwargs))
    assert (report.vertices, report.faces, report.edges) == (8, 12, 18)
    assert report.watertight and report.inconsistent_edges == 0


def test_a_file_without_a_final_newline_reads_its_last_face(tmp_path):
    path = tmp_path / "cube.obj"
    path.write_bytes(obj_text(CUBE_V, CUBE_F).rstrip("\n").encode("ascii"))
    assert check_file(path).faces == 12


def test_negative_indices_count_back_from_the_vertices_before_the_line(
        tmp_path):
    """OBJ's relative form: -1 is the last vertex defined ABOVE the face,
    so the same tokens after more vertices name other vertices."""
    text = ("v 0 0 0\nv 1 0 0\nv 0 1 0\nf -3 -2 -1\n"
            "v 0 0 1\nf -4 -3 -1\nf -3 -2 -1\nf 1 4 3\n")
    path = tmp_path / "rel.obj"
    path.write_text(text, encoding="ascii")
    report = check_file(path)
    assert report.duplicate_faces == 0 and report.edges == 6
    assert report.watertight


@pytest.mark.parametrize("face, said", [
    ("f 1 2 0", "does not start with a vertex index"),
    ("f 1 2 x", "does not start with a vertex index"),
    ("f 1 2 /3", "does not start with a vertex index"),
    ("f 1 2 3 # note", "does not start with a vertex index"),
    ("f 1 2 12345678901", "does not start with a vertex index"),
    ("f 1 2", "fewer than three"),
    ("f 1 2 9", "defines 8"),
    ("f 1 2 -9", "reaches back past the first vertex"),
    ("f 1 2 \\", "ends with a backslash"),
])
def test_a_face_line_that_cannot_be_read_is_refused(tmp_path, face, said):
    path = tmp_path / "bad.obj"
    path.write_text(obj_text(CUBE_V, CUBE_F) + face + "\n", encoding="ascii")
    with pytest.raises(MeshTopologyError, match=said) as raised:
        check_file(path)
    assert raised.value.path == path


def test_an_obj_with_no_face_is_not_a_mesh(tmp_path):
    path = tmp_path / "points.obj"
    path.write_text("v 0 0 0\nv 1 0 0\n", encoding="ascii")
    with pytest.raises(NotAMeshError):
        check_file(path)


def test_a_format_it_does_not_read_is_refused(tmp_path):
    path = tmp_path / "m.fbx"
    path.write_bytes(b"Kaydara FBX Binary  \x00")
    with pytest.raises(MeshTopologyError, match="OBJ and PLY"):
        check_file(path)


# --------------------------------------------------------------------------
# Reading PLY
# --------------------------------------------------------------------------

RS_VERTEX = ("x", "y", "z", "nx", "ny", "nz", "red", "green", "blue")


@pytest.mark.parametrize("fmt", ["binary_little_endian", "binary_big_endian",
                                 "ascii"])
@pytest.mark.parametrize("props, extra", [(("x", "y", "z"), False),
                                          (RS_VERTEX, False),
                                          (RS_VERTEX, True)])
def test_ply_reads_as_the_obj_of_the_same_mesh(tmp_path, fmt, props, extra):
    """RealityScan's PLY header (probe a_ply_t0_r0): nine float vertex
    properties and ``list uchar int vertex_indices``; ``extra`` puts a
    scalar and a second list around the index list."""
    path = tmp_path / "cube.ply"
    path.write_bytes(ply_bytes(CUBE_V, zero_based(CUBE_F), fmt, props, extra))
    report = check_file(path)
    obj = check_file(write_obj(tmp_path, "cube.obj", CUBE_V, CUBE_F))
    assert report.format == "ply" and report.index_base == 0
    assert as_reference(report) == as_reference(obj)
    assert report.vertices == 8 and report.watertight


@pytest.mark.parametrize("fmt", ["binary_little_endian", "ascii"])
def test_ply_faces_of_more_than_one_size_are_read_one_at_a_time(
        tmp_path, monkeypatch, fmt):
    """The first record sets the fixed-size layout; a quad after it sends
    the reader record by record from there. Small chunks put the change
    inside a later chunk."""
    monkeypatch.setattr(mt, "PLY_CHUNK_RECORDS", 2)
    faces = zero_based([(1, 4, 3), (1, 3, 2)] + QUAD_F[1:])
    path = tmp_path / "mixed.ply"
    path.write_bytes(ply_bytes(CUBE_V, faces, fmt, RS_VERTEX, True))
    report = check_file(path)
    assert report.polygons == {3: 2, 4: 5}
    assert report.edges == 13 and report.watertight


def test_a_ply_without_faces_is_a_point_cloud(tmp_path):
    path = tmp_path / "dense.ply"
    path.write_bytes(ply_bytes(CUBE_V, []).replace(
        b"element face 0\nproperty list uchar int vertex_indices\n", b""))
    with pytest.raises(NotAMeshError, match="point cloud"):
        check_file(path)


@pytest.mark.parametrize("damage, said", [
    (lambda b: b[:-5], "ends before the face records"),
    (lambda b: b.replace(b"format binary_little_endian",
                         b"format binary_middle_endian"), "not ascii or binary"),
    (lambda b: b.replace(b"ply\n", b"plz\n", 1), "does not start"),
    (lambda b: b.replace(b"list uchar int", b"list uchar float"),
     "floating-point indices"),
    (lambda b: b.replace(b"vertex_indices", b"corners"), "no vertex_indices"),
    (lambda b: b.replace(b"end_header\n", b"end_of_it\n"),
     "not one this reader understands"),
    (lambda b: b.split(b"end_header")[0], "no end_header"),
    (lambda b: b.replace(b"property float x", b"property real x"),
     "not one of the PLY 1.0 types"),
])
def test_a_ply_that_cannot_be_read_is_refused(tmp_path, damage, said):
    path = tmp_path / "bad.ply"
    path.write_bytes(damage(ply_bytes(CUBE_V, zero_based(CUBE_F))))
    with pytest.raises(MeshTopologyError, match=said):
        check_file(path)


def test_a_ply_index_outside_its_vertices_is_refused(tmp_path):
    path = tmp_path / "bad.ply"
    path.write_bytes(ply_bytes(CUBE_V, zero_based(CUBE_F) + [(0, 1, 8)]))
    with pytest.raises(MeshTopologyError, match="outside the 8"):
        check_file(path)


# --------------------------------------------------------------------------
# By-parts sets
# --------------------------------------------------------------------------

def write_part(folder, name, faces, vertices=CUBE_V, fmt="obj"):
    """A part as RealityScan writes one: the vertices its own faces use,
    renumbered, so every seam vertex is a record in both parts."""
    used = sorted({v for face in faces for v in face})
    local = {v: i + 1 for i, v in enumerate(used)}
    points = [vertices[v - 1] for v in used]
    renumbered = [tuple(local[v] for v in face) for face in faces]
    if fmt == "ply":
        path = folder / name
        path.write_bytes(ply_bytes(points, zero_based(renumbered)))
        return path
    return write_obj(folder, name, points, renumbered)


def cube_parts(folder, fmt="obj", first=CUBE_F[:4], second=CUBE_F[4:]):
    return [write_part(folder, "m_0000000." + fmt, first, fmt=fmt),
            write_part(folder, "m_0000001." + fmt, second, fmt=fmt)]


@pytest.mark.parametrize("fmt", ["obj", "ply"])
def test_part_seams_are_boundaries_by_construction(tmp_path, fmt):
    """A closed cube cut into two parts (lids, band): each part alone has a
    boundary; welded at their coordinates they are the closed cube, and
    every part-boundary edge is a seam."""
    reports, made = check_set(cube_parts(tmp_path, fmt))
    assert [r.boundary_edges for r in reports] == [8, 8]
    assert all(r.manifold and not r.watertight for r in reports)
    assert made.part_boundary_edges == 16 and made.seam_edges == 8
    assert made.open_edges == made.crossing_edges == 0
    assert made.coincident_edges == made.inconsistent_seam_edges == 0
    assert made.seam_by_part == {"m_0000000." + fmt: 8,
                                 "m_0000001." + fmt: 8}
    assert made.overlap_vertices == made.unresolved_coordinates == 0
    assert made.unresolved_samples == () and made.judged
    model = made.assembled
    assert (model.vertices, model.faces, model.edges) == (8, 12, 18)
    assert model.euler_characteristic == 2 and model.watertight
    assert made.manifold and made.watertight
    assert made.name == "m_NNNNNNN." + fmt
    assert made.parts == ("m_0000000." + fmt, "m_0000001." + fmt)


def test_a_seam_vertex_pinched_within_its_part_is_not_a_defect(tmp_path):
    """The band without triangle 1-2-6: inside the band, cube vertex 6 has
    two faces that share no edge - two fans, a pinch - because the faces
    that join them are the lid's. The model is manifold with one hole of
    three edges, so the set passes and the part's own verdict does not
    stand for it."""
    reports, made = check_set(cube_parts(tmp_path, second=CUBE_F[5:]))
    assert reports[1].nonmanifold_vertices == 1 and not reports[1].manifold
    assert made.manifold and not made.watertight
    assert made.assembled.nonmanifold_vertices == 0
    assert made.assembled.boundary_edges == 3
    assert made.assembled.largest_loops == (3,)
    assert made.open_edges == 3 and made.seam_edges == 7
    assert made.open_by_part == {"m_0000000.obj": 1, "m_0000001.obj": 2}


def test_a_pinch_inside_a_part_is_still_a_defect_of_the_set(tmp_path):
    """Two tetrahedra touching tip to tip inside part 0: NOT MANIFOLD. The
    lid in part 1 has a corner at that same tip, (0, 0, 1), and no seam
    joins them there, so the set is also not judged - but the pinch the
    edges did weld is a defect whatever else could not be joined."""
    vertices = TETRA_V + [(0, 0, 2), (1, 0, 2), (0, 1, 2)]
    second = [tuple({5: 4}.get(i + 4, i + 3) for i in face)
              for face in TETRA_F]
    paths = [write_part(tmp_path, "m_0000000.obj", TETRA_F + second,
                        vertices),
             write_part(tmp_path, "m_0000001.obj", CUBE_F[2:4])]
    reports, made = check_set(paths)
    assert not made.manifold
    assert made.assembled.samples["nonmanifold_vertices"] == [
        ["m_0000000.obj:4", 2]]
    assert made.overlap_vertices == 1 and made.unresolved_coordinates == 1
    assert not made.judged
    assert mt.verdict_words(made) == "NOT MANIFOLD"


def test_a_part_wound_the_other_way_disagrees_on_every_seam(tmp_path):
    reports, made = check_set(cube_parts(
        tmp_path, second=[face[::-1] for face in CUBE_F[4:]]))
    assert made.seam_edges == 8 and made.inconsistent_seam_edges == 8
    assert all(r.inconsistent_edges == 0 for r in reports)
    assert made.assembled.inconsistent_edges == 8
    assert made.manifold and made.watertight


def test_an_edge_on_three_part_boundaries_crosses(tmp_path):
    vertices = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1)]
    paths = [write_part(tmp_path, "m_%07d.obj" % i, [(1, 2, apex)],
                        vertices) for i, apex in enumerate((3, 4, 5))]
    reports, made = check_set(paths)
    assert all(r.manifold for r in reports)
    assert made.crossing_edges == 1 and made.open_edges == 6
    assert made.assembled.nonmanifold_edges == 1
    assert made.assembled.samples["nonmanifold_edges"] == [
        ["m_0000000.obj:1", "m_0000000.obj:2", 3]]
    assert not made.manifold and not made.watertight


def test_a_crack_inside_one_part_is_coincident_and_stays_open(tmp_path):
    """Two triangles that share an edge by coordinates but not by vertex
    record: an edge held twice by ONE part is not welded (which copy is
    which cannot be told), so the crack stays open in the model."""
    cracked = tmp_path / "m_0000000.obj"
    cracked.write_text(obj_text(
        [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)],
        [(1, 2, 3), (4, 6, 5)]), encoding="ascii")
    lid = write_part(tmp_path, "m_0000001.obj", CUBE_F[2:4])
    reports, made = check_set([cracked, lid])
    assert reports[0].boundary_edges == 6 and reports[0].manifold
    assert made.coincident_edges == 1 and made.open_edges == 8
    assert made.assembled.boundary_edges == 10
    assert made.manifold and not made.watertight


def test_two_copies_of_a_seam_vertex_in_one_part_fail_closed(tmp_path):
    """The cube as lids and a band whose triangle (2, 7, 6) has its own
    copies of vertices 2 and 6, cut from the band along 2-6 and 2-7. Both
    band copies of vertex 6 meet the lid along a seam, so which of them the
    lid's vertex 6 is cannot be told: the three records stay apart, the
    seam opens there, and the set is not passed."""
    band = CUBE_F[4:]
    used = sorted({v for face in band for v in face})
    points = [CUBE_V[v - 1] for v in used] + [CUBE_V[1], CUBE_V[5]]
    local = {v: i + 1 for i, v in enumerate(used)}
    faces = [tuple(local[v] for v in face) for face in band]
    # The second triangle on edge 2-6, (2, 7, 6), takes the copies.
    faces[3] = (len(points) - 1, local[7], len(points))
    write_obj(tmp_path, "m_0000001.obj", points, faces)
    lids = write_part(tmp_path, "m_0000000.obj", CUBE_F[:4])
    reports, made = check_set([lids, tmp_path / "m_0000001.obj"])
    assert reports[1].boundary_edges == 8 + 4
    assert made.coincident_edges == 2 and made.seam_edges == 8
    assert made.dissolved_vertices == 3
    assert not made.manifold and not made.watertight
    assert "3 vertex records left unwelded" in mt.seam_summary(made)


# The cube with vertex 2 split into two COINCIDENT copies, 2 and 9, joined
# by a zero-length edge between two zero-area slivers: still a closed
# manifold of 9 vertices and 14 faces. It is what RealityScan's 11-part
# export of NA167 048 holds at seams (probe d_obj_parts_t2, 2026-10-03):
# two records at one printed position, in both parts. Welding by
# coordinates merges the copies; the edges, and the faces' direction, keep
# them apart.
SPLIT_V = CUBE_V + [CUBE_V[1]]
SPLIT_LIDS = [(1, 4, 3), (1, 3, 9), (5, 6, 7), (5, 7, 8)]
SPLIT_BAND = [(1, 2, 6), (1, 6, 5), (2, 7, 6), (9, 3, 7), (3, 4, 8),
              (3, 8, 7), (4, 1, 5), (4, 5, 8)]
SPLIT_SLIVERS = [(2, 9, 7), (9, 2, 1)]


@pytest.mark.parametrize("first, second", [
    (SPLIT_LIDS + SPLIT_SLIVERS[1:], SPLIT_BAND + SPLIT_SLIVERS[:1]),
    (SPLIT_LIDS + SPLIT_SLIVERS, SPLIT_BAND),
], ids=["zero-length-seam-edge", "sliver-edge-twice-in-each-part"])
def test_coincident_copies_on_a_seam_are_welded_apart(tmp_path, first,
                                                      second):
    """Each part holds BOTH copies, so their coordinate is held twice per
    part. With the zero-length edge 2-9 on the seam, its ends are told
    apart by direction (one part runs 9 -> 2, the next 2 -> 9); with both
    slivers in one part, the edge from the copies to vertex 7 is held twice
    by each part and paired run against opposite run."""
    whole = check_file(write_obj(tmp_path, "whole.obj", SPLIT_V,
                                 SPLIT_LIDS + SPLIT_BAND + SPLIT_SLIVERS))
    assert whole.watertight and whole.vertices == 9
    paths = [write_part(tmp_path, "m_0000000.obj", first, SPLIT_V),
             write_part(tmp_path, "m_0000001.obj", second, SPLIT_V)]
    reports, made = check_set(paths)
    model = made.assembled
    assert (model.vertices, model.faces, model.edges) == (9, 14, 21)
    assert model.degenerate_faces == 0 and model.watertight
    assert made.ambiguous_edges == made.dissolved_vertices == 0
    assert made.open_edges == made.inconsistent_seam_edges == 0
    # Every coordinate the two parts share is joined by a seam weld, the
    # copies' included, so the set is judged.
    assert made.unresolved_coordinates == 0 and made.judged
    assert made.manifold and made.watertight


# --------------------------------------------------------------------------
# Faces lying on another part (review 2026-10-03): never a pass
# --------------------------------------------------------------------------

FIN_V = CUBE_V + [(0.5, -1.0, 0.5)]


@pytest.mark.parametrize("vertices, first, second, edges, unresolved", [
    # m_0000001 holds one more copy of cube face (2, 3, 7): its vertices are
    # inside part 0, so no boundary edge of part 0 meets it.
    (CUBE_V, CUBE_F, [CUBE_F[6]], 3, 3),
    # a fin on cube edge 1-2, in a part of its own
    (FIN_V, CUBE_F, [(1, 2, 9)], 1, 2),
    # the whole cube twice, each copy closed in its own part
    (CUBE_V, CUBE_F, CUBE_F, 18, 8),
], ids=["duplicate-face", "fin", "duplicate-part"])
def test_a_face_lying_on_another_part_is_not_passed(
        tmp_path, capsys, vertices, first, second, edges, unresolved):
    """The review's cases. Welded along boundary edges only, the extra
    faces floated as a second piece and the set passed (exit 0, MANIFOLD)
    where one file of the same faces is NOT MANIFOLD. The coordinates the
    two parts share are joined by no seam, so the set is NOT JUDGED: the
    CLI does not pass it (exit 4, NOT CHECKED, "export the model as ONE
    file")."""
    one = check_file(write_obj(tmp_path, "whole.obj", vertices,
                               first + second))
    assert not one.manifold and one.nonmanifold_edges == edges
    folder = tmp_path / "parts"
    folder.mkdir()
    paths = [write_part(folder, "m_0000000.obj", first, vertices),
             write_part(folder, "m_0000001.obj", second, vertices)]
    reports, made = check_set(paths)
    assert all(r.manifold for r in reports) and made.assembled.manifold
    assert made.unresolved_coordinates == unresolved
    assert made.overlap_vertices >= unresolved
    assert not made.judged
    assert not made.manifold and not made.watertight
    assert mt.verdict_words(made).startswith(
        "NOT JUDGED (%d coordinate(s)" % unresolved)
    assert len(made.unresolved_samples) == min(unresolved, mt.SAMPLES)
    assert mt.main([str(folder)]) == 4
    out = capsys.readouterr().out
    assert "NOT CHECKED" in out and "not judged as one model" in out
    assert "export the model as ONE file" in out
    assert "mesh topology: NOT CHECKED" in out


def test_two_separate_vertices_printed_alike_are_not_welded(tmp_path):
    """What RealityScan writes (the 048 set, 2026-10-03: one interior
    record in part 6 and one in part 10 at a coordinate where the ONE-file
    OBJ of the same model holds two distinct vertices): two tetrahedra
    whose tips are SEPARATE records at one position. One file reads them
    manifold, two components. Welding the parts by coordinate would invent
    a pinch; the set is NOT JUDGED instead - never NOT MANIFOLD, never a
    pass."""
    vertices = TETRA_V + [(0, 0, 1), (0, 0, 2), (1, 0, 2), (0, 1, 2)]
    upper = [(5, 7, 6), (5, 6, 8), (6, 7, 8), (7, 5, 8)]
    one = check_file(write_obj(tmp_path, "whole.obj", vertices,
                               TETRA_F + upper))
    assert one.manifold and one.watertight and one.components == 2
    folder = tmp_path / "parts"
    folder.mkdir()
    paths = [write_part(folder, "m_0000000.obj", TETRA_F, vertices),
             write_part(folder, "m_0000001.obj", upper, vertices)]
    _, made = check_set(paths)
    assert made.assembled.manifold
    assert made.assembled.nonmanifold_vertices == 0
    assert made.unresolved_coordinates == 1 and made.overlap_vertices == 2
    assert made.unresolved_samples == (("m_0000000.obj:4",
                                        "m_0000001.obj:1"),)
    assert not made.judged and not made.manifold
    assert mt.main([str(folder)]) == 4


def torus(rows, columns):
    """A closed torus grid, distinct coordinates per vertex, 0-based."""
    faces = []
    for r in range(rows):
        for c in range(columns):
            a, b = r * columns + c, r * columns + (c + 1) % columns
            d = ((r + 1) % rows) * columns + c
            e = ((r + 1) % rows) * columns + (c + 1) % columns
            faces += [(a, b, e), (a, e, d)]
    return [(float(r), float(c), 0.0) for r in range(rows)
            for c in range(columns)], faces


def damaged_torus(seed):
    """A torus with holes, flips, duplicates, fins and a triangle touching
    it at one vertex: what a by-parts reading must not pass when the faces
    are spread over parts."""
    rng = np.random.default_rng(seed)
    vertices, faces = torus(int(rng.integers(3, 6)), int(rng.integers(3, 6)))
    faces = faces[int(rng.integers(0, 3)):]
    for i in rng.integers(0, len(faces), int(rng.integers(0, 3))):
        faces[i] = faces[i][::-1]
    faces += [faces[int(i)] for i in rng.integers(0, len(faces),
                                                  int(rng.integers(0, 3)))]
    for _ in range(int(rng.integers(0, 3))):   # fins on existing edges
        a, b, _c = faces[int(rng.integers(0, len(faces)))]
        vertices.append((-1.0 - len(vertices), 0.5, 1.0))
        faces.append((a, b, len(vertices) - 1))
    if rng.integers(0, 2):   # a triangle touching the torus at one vertex
        tip = int(rng.integers(0, len(vertices)))
        vertices += [(-50.0 - len(vertices), 2.0, 2.0),
                     (-60.0 - len(vertices), 3.0, 3.0)]
        faces.append((tip, len(vertices) - 2, len(vertices) - 1))
    return vertices, faces


RANDOM_SETS = 80


def random_set(folder, seed):
    """``(one-file report, set report)`` for damaged_torus(seed), its faces
    dealt at random over 2-5 parts written as RealityScan writes parts
    (their own records)."""
    rng = np.random.default_rng(1000 + seed)
    vertices, faces = damaged_torus(seed)
    one = check_file(write_obj(folder, "whole.obj", vertices,
                               [tuple(i + 1 for i in f) for f in faces]))
    count = int(rng.integers(2, 6))
    deal = np.concatenate([np.arange(count), rng.integers(
        0, count, len(faces) - count)])
    rng.shuffle(deal)
    parts = folder / "parts"
    parts.mkdir()
    paths = [write_part(parts, "m_%07d.obj" % k,
                        [tuple(i + 1 for i in f)
                         for f, d in zip(faces, deal) if d == k], vertices)
             for k in range(count)]
    return one, check_set(paths)[1]


@pytest.mark.parametrize("seed", range(RANDOM_SETS))
def test_a_set_never_passes_what_one_file_of_its_faces_fails(tmp_path,
                                                             seed):
    """Every coordinate distinct. A set that is passed must be a mesh one
    file passes, and a set that is judged must count exactly what one file
    counts. The boundary-edge weld alone passed fins and duplicates whose
    surface sat in another part (the review's randomized check: 3 in
    ~400)."""
    one, made = random_set(tmp_path, seed)
    assert not (made.manifold and not one.manifold)
    if made.judged:
        keys = ("faces", "duplicate_faces", "edges", "boundary_edges",
                "boundary_loops", "largest_loops", "nonmanifold_edges",
                "nonmanifold_vertices", "inconsistent_edges", "components",
                "largest_components", "euler_characteristic", "manifold",
                "watertight")
        assert ({k: getattr(made.assembled, k) for k in keys}
                == {k: getattr(one, k) for k in keys})


def test_the_randomized_sets_hold_every_kind_of_verdict(tmp_path):
    """The check above is not vacuous: over its seeds there are sets judged
    and not judged, one-file meshes manifold and not, and sets the
    boundary-edge weld alone would have passed against a one-file NOT
    MANIFOLD."""
    seen = Counter()
    for seed in range(RANDOM_SETS):
        folder = tmp_path / str(seed)
        folder.mkdir()
        one, made = random_set(folder, seed)
        seen["one manifold", one.manifold] += 1
        seen["judged", made.judged] += 1
        seen["edges alone pass a failing mesh",
             made.assembled.manifold and not one.manifold] += 1
    assert all(seen[kind, value] for kind in ("one manifold", "judged")
               for value in (True, False))
    assert seen["edges alone pass a failing mesh", True] > 0


def test_a_coordinate_a_part_holds_twice_with_nothing_to_pair_is_not_judged(
        tmp_path, capsys):
    """Part 0 is the closed cube with vertex 2 written as two coincident
    copies (2 and 9, joined by slivers: SPLIT_V); part 1 is a triangle with
    one corner at that coordinate. No seam joins the parts there and which
    copy it touches cannot be told: the welded model reads manifold (two
    pieces), the set is not judged. One file of these faces is not
    manifold (a pinch at copy 2)."""
    vertices = SPLIT_V + [(2.0, -1.0, 0.0), (2.0, 0.0, -1.0)]
    whole = SPLIT_LIDS + SPLIT_BAND + SPLIT_SLIVERS
    one = check_file(write_obj(tmp_path, "whole.obj", vertices,
                               whole + [(2, 10, 11)]))
    assert not one.manifold
    folder = tmp_path / "parts"
    folder.mkdir()
    paths = [write_part(folder, "m_0000000.obj", whole, vertices),
             write_part(folder, "m_0000001.obj", [(2, 10, 11)], vertices)]
    _, made = check_set(paths)
    assert made.assembled.manifold
    assert made.unresolved_coordinates == 1
    assert made.unresolved_samples == (
        ("m_0000000.obj:2", "m_0000000.obj:9", "m_0000001.obj:1"),)
    assert not made.judged and not made.manifold and not made.watertight
    assert mt.main([str(folder)]) == 4
    out = capsys.readouterr().out
    assert "records at a coordinate no seam joins" in out
    assert "mesh topology: NOT CHECKED" in out


@pytest.mark.parametrize("lines", [
    ["v 0 0 0 0.5 0.5 0.5", "v 1 0 0 0.5 0.5 0.5", "v 0 1 0 0.5 0.5 0.5"],
    ["v 0 0 0", "v 1 0 0 0.5 0.5 0.5", "v  0\t1 0"],
], ids=["colour-on-every-line", "lines-differ"])
def test_every_vertex_record_is_read_with_its_three_coordinates(tmp_path,
                                                                lines):
    path = tmp_path / "m.obj"
    path.write_text("\n".join(lines + ["f 1 2 3"]) + "\n", encoding="ascii")
    got = mt.read_all_positions(path, 3)
    assert got.tolist() == [[0, 0, 0], [1, 0, 0], [0, 1, 0]]
    assert got.tolist() == mt.read_positions(path, np.arange(3)).tolist()


@pytest.mark.parametrize("lines, said", [
    (["v 0 0 0", "v 1 0", "v 0 1 0"], "without three coordinates"),
    (["v 0 0 0", "v 1 x 0", "v 0 1 0"], "not a number"),
], ids=["two-numbers", "not-a-number"])
def test_a_vertex_record_that_cannot_be_read_is_refused(tmp_path, lines,
                                                        said):
    path = tmp_path / "m.obj"
    path.write_text("\n".join(lines + ["f 1 2 3"]) + "\n", encoding="ascii")
    with pytest.raises(MeshTopologyError, match=said):
        mt.read_all_positions(path, 3)


@pytest.mark.parametrize("found", [
    # three parts
    [(0, 1, 2, 1, 2), (1, 3, 4, 3, 4), (2, 5, 6, 5, 6)],
    # a zero-length edge held twice by one part
    [(0, 1, 2, None, None), (0, 3, 4, None, None), (1, 5, 6, None, None)],
    # each part runs the doubled edge the same way twice
    [(0, 1, 2, 1, 2), (0, 3, 4, 3, 4), (1, 5, 6, 5, 6), (1, 7, 8, 7, 8)],
    # one part holds it three times
    [(0, 1, 2, 1, 2), (0, 2, 3, 3, 2), (0, 4, 5, 4, 5), (1, 6, 7, 6, 7)],
], ids=["three-parts", "flat-twice", "same-way", "three-runs"])
def test_what_direction_cannot_settle_is_not_welded(found):
    assert mt._pair_by_direction(found) is None


def test_direction_pairs_the_tail_of_one_part_with_the_head_of_the_next():
    assert mt._pair_by_direction([(0, 1, 2, None, None),
                                  (1, 7, 8, None, None)]) == [(1, 8), (2, 7)]
    pairs = mt._pair_by_direction([(0, 1, 2, 1, 2), (0, 4, 3, 3, 4),
                                   (1, 5, 6, 6, 5), (1, 7, 8, 7, 8)])
    assert pairs == [(1, 6), (2, 5), (3, 7), (4, 8)]


def test_group_sets_keeps_parts_together_and_a_whole_model_apart(tmp_path):
    names = ["m_0000001.obj", "m_0000000.obj", "m.obj", "m_0000000.ply",
             "n_0000000.obj", "sub/m_0000002.obj"]
    paths = [tmp_path / name for name in names]
    groups = mt.group_sets(paths)
    assert [[p.relative_to(tmp_path).as_posix() for p in group]
            for group in groups] == [
        ["m.obj"], ["m_0000000.obj", "m_0000001.obj"], ["m_0000000.ply"],
        ["n_0000000.obj"], ["sub/m_0000002.obj"]]


def test_a_set_with_a_part_that_cannot_be_read_is_judged_part_by_part(
        tmp_path):
    paths = cube_parts(tmp_path)
    paths[1].write_text("v 0 0 0\nf 1 2 3\n", encoding="ascii")
    result = mt.check_group(paths)
    assert result.set is None
    assert [r.path for r in result.reports] == [str(paths[0])]
    assert [p for p, _ in result.unread] == [paths[1]]


def test_the_constants_mirror_the_export_oracle():
    """This module is imported BY the oracle and does not import it back,
    so the two copies are held equal here."""
    pytest.importorskip("pyproj")
    from modules import export_oracle
    assert mt.SKIPPED_DIRS == export_oracle.STAGING_DIRS
    assert mt.PART_RE.pattern == export_oracle.PART_RE.pattern


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def test_main_exits_0_on_a_manifold_mesh(tmp_path, capsys):
    path = write_obj(tmp_path, "cube.obj", CUBE_V, CUBE_F)
    assert mt.main([str(path)]) == 0
    out = capsys.readouterr().out
    assert "cube.obj: MANIFOLD, watertight" in out
    assert "mesh topology: MANIFOLD" in out


def test_main_exits_2_on_a_mesh_that_is_not_and_shows_where(tmp_path,
                                                            capsys):
    vertices = TETRA_V + [(0, 0, 2), (1, 0, 2), (0, 1, 2)]
    faces = TETRA_F + [tuple({5: 4}.get(i + 4, i + 3) for i in face)
                       for face in TETRA_F]
    write_obj(tmp_path, "tips.obj", vertices, faces)
    write_obj(tmp_path, "cube.obj", CUBE_V, CUBE_F)
    assert mt.main([str(tmp_path)]) == 2
    out = capsys.readouterr().out
    assert "tips.obj: NOT MANIFOLD" in out
    assert ("non-manifold vertices [v, fans], vertices numbered from 1: "
            "[[4, 2]]") in out
    assert "mesh topology: NOT MANIFOLD" in out


def test_main_reports_a_set_and_says_seams_are_not_holes(tmp_path, capsys):
    cube_parts(tmp_path)
    assert mt.main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert ("m_0000000.obj: MANIFOLD, not watertight on its own [part of "
            "m_NNNNNNN.obj: its seams with the other parts are boundaries "
            "by construction") in out
    assert ("set m_NNNNNNN.obj, its 2 parts welded along their shared "
            "boundary edges: MANIFOLD, watertight") in out
    assert "8 seam edges shared by two parts" in out


def test_main_judges_a_set_by_its_model_not_by_its_parts(tmp_path,
                                                         capsys):
    cube_parts(tmp_path, second=CUBE_F[5:])
    assert mt.main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "m_0000001.obj: NOT MANIFOLD on its own" in out
    assert "MANIFOLD, not watertight" in out.split("set m_NNNNNNN.obj")[1]


def test_main_a_set_with_an_unreadable_part_is_not_checked(tmp_path,
                                                           capsys):
    paths = cube_parts(tmp_path, second=CUBE_F[5:])
    paths[1].write_text("v 0 0 0\nf 1 2 3\n", encoding="ascii")
    assert mt.main([str(tmp_path)]) == 4
    out = capsys.readouterr().out
    assert "NOT CHECKED" in out and "not judged as one model" in out


def test_main_json_is_the_check_path_result(tmp_path, capsys):
    cube_parts(tmp_path)
    assert mt.main([str(tmp_path), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["ok"] is True and result["verdict"] == "manifold"
    assert [Path_name(f["path"]) for f in result["files"]] == [
        "m_0000000.obj", "m_0000001.obj"]
    assert result["files"][0]["part_of"] == "m_NNNNNNN.obj"
    assert result["files"][0]["polygons"] == {"3": 4}
    assert result["sets"][0]["seam_edges"] == 8
    assert result["sets"][0]["assembled"]["faces"] == 12
    assert result["sets"][0]["assembled"]["polygons"] == {"3": 12}


def Path_name(text):
    return os.path.basename(text)


def test_a_mesh_format_it_does_not_read_is_not_checked_exit_4(tmp_path,
                                                              capsys):
    """Asked for and not answered is not a pass, even beside a clean OBJ."""
    write_obj(tmp_path, "cube.obj", CUBE_V, CUBE_F)
    (tmp_path / "cube.fbx").write_bytes(b"Kaydara FBX Binary  \x00")
    assert mt.main([str(tmp_path)]) == 4
    out = capsys.readouterr().out
    assert "NOT CHECKED" in out and "cube.fbx" in out


def test_a_folder_of_point_clouds_has_nothing_to_check_exit_4(tmp_path,
                                                              capsys):
    (tmp_path / "dense.ply").write_bytes(ply_bytes(CUBE_V, []).replace(
        b"element face 0\nproperty list uchar int vertex_indices\n", b""))
    assert mt.main([str(tmp_path)]) == 4
    out = capsys.readouterr().out
    assert "skipped" in out and "not a pass" in out


def test_an_unreadable_mesh_is_not_checked_exit_4(tmp_path, capsys):
    path = tmp_path / "bad.obj"
    path.write_text("v 0 0 0\nf 1 2 3\n", encoding="ascii")
    assert mt.main([str(path)]) == 4
    assert "NOT CHECKED" in capsys.readouterr().out


def test_the_cesium_staging_folder_is_skipped(tmp_path, capsys):
    write_obj(tmp_path, "cube.obj", CUBE_V, CUBE_F)
    staged = tmp_path / "_cesium_local"
    staged.mkdir()
    (staged / "bad.obj").write_text("f 1 2\n", encoding="ascii")
    assert mt.main([str(tmp_path)]) == 0
    assert "bad.obj" not in capsys.readouterr().out


@pytest.mark.parametrize("argv", [[], ["{dir}/absent.obj"],
                                  ["{dir}", "--no-such-flag"]])
def test_main_exits_4_on_a_usage_error(tmp_path, capsys, argv):
    """argparse's own exit code is 2, which here means NOT MANIFOLD."""
    argv = [item.replace("{dir}", str(tmp_path)) for item in argv]
    assert mt.main(argv) == 4
    assert "usage error" in capsys.readouterr().err


def test_the_report_prints_on_a_cp1252_console_whatever_the_path_holds(
        tmp_path, monkeypatch):
    folder = tmp_path / "\u6f5c\u6c34_dive"
    folder.mkdir()
    write_obj(folder, "cube.obj", CUBE_V, CUBE_F)
    console = io.TextIOWrapper(io.BytesIO(), encoding="cp1252",
                               errors="strict")
    monkeypatch.setattr(sys, "stdout", console)
    monkeypatch.setattr(sys, "stderr", console)
    assert mt.main([str(folder)]) == 0
    assert mt.main([str(folder / "absent")]) == 4
    console.flush()
    printed = console.buffer.getvalue().decode("ascii")
    assert "mesh topology: MANIFOLD" in printed and "usage error" in printed


def test_the_report_is_json_and_says_how_vertices_are_numbered(tmp_path):
    report = check_file(write_obj(tmp_path, "cube.obj", CUBE_V,
                                  CUBE_F + [CUBE_F[0]]))
    out = json.loads(json.dumps(report.as_dict()))
    assert out["index_base"] == 1
    assert out["samples"]["duplicate_faces"] == [[1, 2, 3]]
    assert out["polygons"] == {"3": 13}
