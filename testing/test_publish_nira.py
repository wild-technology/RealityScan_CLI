"""publish_nira.py: what goes into a Nira upload, and what stops one.

An upload is not something to take back, and Nira does not say that a mesh
is in the wrong place. So the publisher refuses, and every refusal here is a
guard with a test that fails when the guard is removed:

- the ``.rsInfo`` was silently left out of every upload (the filter matched
  ``.rcinfo`` only), although it is the file that carries the georeferencing;
- NA167 H2075 went out as coordinate type 0 (local frame) and NA165 H2060 as
  type 3 (Earth-centred), both under plausible CRS labels;
- NA168 H2080 went out as type 2 through a DCC preset, rotated -90 -90 0;
- RealityScan writes an ``_unwrap`` page per texture page that nothing
  references, and the old file list took every image in the folder;
- every NA167 alignment is georeferenced under zone 53 SOUTH, so its type 2
  offset - the real one below, from the export-frame probe of 2026-10-02 -
  sits at 84.3 S (FINDINGS 2026-10-02).

Hermetic: no network, no RealityScan, no nira.py. Sidecars, OBJ, MTL and
image HEADERS are written into ``tmp_path``; ``subprocess.run`` is replaced
wherever the upload command could be reached.
"""
import io
import json
import os
import struct
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("numpy")
pytest.importorskip("pyproj")

import publish_nira  # noqa: E402
from modules import export_oracle  # noqa: E402

UTM53 = "epsg:32653 - WGS 84 / UTM zone 53N"
IDENTITY = "1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"

# The REAL transformToModel of every type 2 export of NA167 component 048 in
# the export-frame probe (2026-10-02), verbatim: by-parts OBJ and FBX parts,
# whole OBJ, FBX, PLY and LAS alike. Its northing is 10,000,000 m low.
NA167_SHIFT = ("1 0 0 383676.587746766 0 1 0 -9372945.93447618 "
               "0 0 1 -1246.13599098753 0 0 0 1")
# The one synthetic offset: the real one in the right hemisphere, which no
# NA167 export can write and an upload that PASSES needs.
SITE = (383676.587746766, 627054.06552382, -1246.13599098753)
SHIFT = NA167_SHIFT.replace("-9372945.93447618", "627054.06552382")
NA168_MATRIX = ("0 0 1 348355.8364815 1 0 0 396321.994618801 "
                "0 1 0 -587.41083970014 0 0 0 1")
# The extremes of the real NA167 flight log (raw/nav/flight_log_53N.txt).
NA167_NAV_LOG = ("name;x;y;alt\n"
                 "a.jpg;383540.7;627037.0;-1325.1\n"
                 "b.jpg;384311.6;628000.0;-968.1\n")
# The header box of the probe's type 1 LAS (a_las_t1_r0): the cloud at
# 84.3 S.
NA167_LAS_T1_BOX = ((383674.02266206976, -9372948.118246602,
                     -1248.178895126097),
                    (383679.25420370337, -9372944.192467378,
                     -1244.4551085336134))


def sidecar_text(cs_type="2", matrix=SHIFT, rotation="0 0 0",
                 scale="1 1 1", fmt="obj", crs_name=UTM53):
    """The two tags of a RealityScan 2.2 sidecar that the publisher reads,
    the matrix where the probe found it: an element on type 2, an
    attribute otherwise."""
    if cs_type == "2":
        attribute, element = "", (
            "  <transformToModel>%s</transformToModel>\n" % matrix)
    else:
        attribute, element = '\n   transformToModel="%s"' % matrix, ""
    return (
        '<Model globalCoordinateSystem="+proj=utm +zone=53 +datum=WGS84 '
        '+units=m +no_defs"\n   globalCoordinateSystemName="%s" '
        'exportCoordinateSystemType="%s"%s>\n%s'
        '  <Header magic="5786959" version="2"/>\n</Model>\n'
        '<ModelExport exportInfoFile="1" exportVertexNormals="0" '
        'exportTriangles="1"\n   exportCoordinateSystemType="%s" '
        'settingsAnchor="0 0 0" settingsRotation="%s"\n   settingsScale="%s" '
        'formatAndVersionUID="%s 000 " exportModelByParts="1" tileType="2"\n'
        '   numberAsciiFormatting="2" exportedLayerCount="1">\n'
        '  <Header magic="5786949" version="6"/>\n'
        '  <Layer0 type="1" textureExtension="jpg"/>\n</ModelExport>\n'
        % (crs_name, cs_type, attribute, element, cs_type, rotation, scale,
           fmt))


def jpeg(width, height):
    """A JPEG as far as its frame header, which is all the publisher reads."""
    return (b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00"
            + bytes(9) + b"\xff\xc0"
            + struct.pack(">HBHHB", 17, 8, height, width, 3) + bytes(9))


def png(width, height):
    return (b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR"
            + struct.pack(">II", width, height) + bytes(9))


SITE_BOX = (tuple(v - 2.5 for v in SITE), tuple(v + 2.5 for v in SITE))


def las(points=2, cut=0, box=SITE_BOX):
    """A LAS file as far as the publisher reads it: the 227-byte public
    header of version 1.2, its bounds at bytes 179-226 (`box`, low and
    high), the two LASF_Projection records RealityScan writes for UTM 53N
    (the oracle holds a LAS's own coordinate system to its sidecar's,
    review 2026-10-03), and `points` records of point format 2 (26 bytes),
    the layout of NA167_H2075_048.las. `cut` drops bytes from the end."""
    from testing.test_export_oracle import las_vlrs
    vlrs = las_vlrs()
    head = bytearray(227)
    head[:4] = b"LASF"
    head[24:26] = bytes((1, 2))
    struct.pack_into("<HII", head, 94, 227,
                     227 + sum(len(vlr) for vlr in vlrs), len(vlrs))
    head[104] = 2
    struct.pack_into("<H", head, 105, 26)
    struct.pack_into("<I", head, 107, points)
    low, high = box
    struct.pack_into("<6d", head, 179, high[0], low[0], high[1], low[1],
                     high[2], low[2])
    return bytes(head) + b"".join(vlrs) + bytes(points * 26 - cut)


def fbx(polygons, *names):
    """A binary FBX 7.4 with one Geometry of `polygons` triangles and one
    Texture per name. A node record starts with the absolute offset of its
    end; a list of records is closed by an all-zero record."""
    def node(name, props=b"", children=()):
        def build(start):
            inner_start = start + 13 + len(name) + len(props)
            inner = b""
            for child in children:
                inner += child(inner_start + len(inner))
            if children:
                inner += bytes(13)
            return (struct.pack("<IIIB", inner_start + len(inner),
                                1 if props else 0, len(props), len(name))
                    + name + props + inner)
        return build

    indices = [value for face in range(polygons)
               for value in (3 * face, 3 * face + 1, -(3 * face + 2) - 1)]
    raw = struct.pack("<%di" % len(indices), *indices)
    objects = [node(b"Geometry", children=[node(
        b"PolygonVertexIndex",
        b"i" + struct.pack("<III", len(indices), 0, len(raw)) + raw)])]
    for name in names:
        text = name.encode("utf-8")
        objects.append(node(b"Texture", children=[node(
            b"RelativeFilename", b"S" + struct.pack("<I", len(text)) + text)]))
    body = b"Kaydara FBX Binary  \x00\x1a\x00" + struct.pack("<I", 7400)
    body += node(b"Objects", children=objects)(len(body))
    return body + bytes(13) + b"footer"


OBJ = ("mtllib m.mtl\nv 0 0 0\nv 1 0 0\nv 0 1 0\nvt 0 0\n"
       "usemtl m_u1_v1\nf 1/1 2/1 3/1\nf 1/1 3/1 2/1\n")
MTL = "newmtl m_u1_v1\nKd 1 1 1\nmap_Kd m_u1_v1_diffuse.jpg\n"


def write(folder, name, content):
    path = folder / name
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def nira_dir(tmp_path, sidecar=None, name="obj"):
    """An OBJ folder as RealityScan leaves it: the mesh, its material file,
    the colour page it references - and the normal and unwrap pages that the
    export wrote beside them and nothing references."""
    folder = tmp_path / name
    folder.mkdir(parents=True)
    write(folder, "m.obj", OBJ)
    write(folder, "m.mtl", MTL)
    write(folder, "m_u1_v1_diffuse.jpg", jpeg(16384, 16384))
    write(folder, "m_u1_v1_normal.jpg", jpeg(16384, 16384))
    write(folder, "m_u1_v1_unwrap.png", png(16384, 16384))
    write(folder, "m.obj.rsInfo", sidecar_text() if sidecar is None
          else sidecar)
    return folder


def names(entries):
    return sorted(os.path.basename(entry["path"]) for entry in entries)


def refusal(folder, **kwargs):
    with pytest.raises(SystemExit) as caught:
        publish_nira.build_file_list(folder, **kwargs)
    return str(caught.value)


# --------------------------------------------------------------------------
# The positive path
# --------------------------------------------------------------------------

def test_a_clean_shifted_export_lists_the_rsinfo_and_no_unwrap_page(tmp_path):
    entries = publish_nira.build_file_list(nira_dir(tmp_path))
    assert names(entries) == ["m.mtl", "m.obj", "m.obj.rsInfo",
                              "m_u1_v1_diffuse.jpg"]
    typed = {os.path.basename(e["path"]): e.get("type") for e in entries}
    assert typed == {"m.mtl": None, "m.obj": None, "m.obj.rsInfo": None,
                     "m_u1_v1_diffuse.jpg": "image"}


def test_a_normal_map_is_uploaded_only_when_the_mtl_references_it(tmp_path):
    folder = nira_dir(tmp_path)
    write(folder, "m.mtl", MTL + "map_Bump m_u1_v1_normal.jpg\n")
    assert names(publish_nira.build_file_list(folder)) == [
        "m.mtl", "m.obj", "m.obj.rsInfo", "m_u1_v1_diffuse.jpg",
        "m_u1_v1_normal.jpg"]


def test_a_texture_of_a_material_the_obj_never_uses_is_left_out(tmp_path):
    folder = nira_dir(tmp_path)
    write(folder, "m.mtl", MTL + "newmtl spare\nmap_Kd m_u1_v1_normal.jpg\n")
    assert "m_u1_v1_normal.jpg" not in names(
        publish_nira.build_file_list(folder))


def test_a_referenced_texture_in_another_folder_is_still_uploaded(tmp_path):
    folder = nira_dir(tmp_path)
    shared = tmp_path / "textures"
    shared.mkdir()
    (folder / "m_u1_v1_diffuse.jpg").rename(shared / "page.jpg")
    write(folder, "m.mtl", "newmtl m_u1_v1\nmap_Kd ../textures/page.jpg\n")
    entries = publish_nira.build_file_list(folder)
    assert [e for e in entries if e["path"].endswith("page.jpg")] == [
        {"path": str(folder / ".." / "textures" / "page.jpg"),
         "type": "image"}]


def test_the_legacy_rcinfo_spelling_is_still_a_sidecar(tmp_path):
    folder = nira_dir(tmp_path)
    (folder / "m.obj.rsInfo").rename(folder / "m.obj.rcInfo")
    assert "m.obj.rcInfo" in names(publish_nira.build_file_list(folder))


def test_warnings_do_not_stop_an_upload(tmp_path, caplog):
    """No preset and no CRS given: the oracle says so, and the list is still
    built."""
    with caplog.at_level("WARNING", logger="publish_nira"):
        publish_nira.build_file_list(nira_dir(tmp_path))
    assert "preset-not-compared" in caplog.text
    assert "crs-not-compared" in caplog.text


def test_a_point_cloud_goes_up_with_its_sidecar(tmp_path):
    folder = nira_dir(tmp_path)
    write(folder, "cloud.las", las())
    write(folder, "cloud.las.rsInfo",
          sidecar_text(cs_type="1", matrix=IDENTITY, fmt="las"))
    write(folder, "dense.ply", b"ply")
    entries = publish_nira.build_file_list(folder)
    assert {"cloud.las", "cloud.las.rsInfo"} <= set(names(entries))
    assert "dense.ply" not in names(entries)


def cloud_dir(tmp_path, name="las", cloud="m.las", content=None):
    """The las/ folder ExportDeliverables writes beside obj/."""
    folder = tmp_path / name
    folder.mkdir(parents=True)
    write(folder, cloud, las() if content is None else content)
    write(folder, cloud + ".rsInfo",
          sidecar_text(cs_type="1", matrix=IDENTITY, fmt="las"))
    return folder


def test_the_mesh_folder_and_the_point_cloud_folder_make_one_asset(tmp_path):
    """A point cloud has to be in the INITIAL upload, and it is written to
    a folder of its own: --dir takes the mesh, --pointcloud-dir the LAS."""
    folder = nira_dir(tmp_path)
    clouds = cloud_dir(tmp_path)
    write(clouds, "stray.obj", OBJ)
    entries = publish_nira.build_file_list(folder, pointcloud_dir=clouds)
    assert names(entries) == ["m.las", "m.las.rsInfo", "m.mtl", "m.obj",
                              "m.obj.rsInfo", "m_u1_v1_diffuse.jpg"]
    # Only point clouds were taken from it. And a cloud reached through
    # both folders goes up once, however the two paths are spelt.
    (clouds / "stray.obj").unlink()
    again = publish_nira.build_file_list(
        clouds, pointcloud_dir=clouds / ".." / clouds.name)
    assert names(again) == ["m.las", "m.las.rsInfo"]
    assert len(again) == 2


def test_a_point_cloud_folder_with_no_point_cloud_is_refused(tmp_path):
    folder = nira_dir(tmp_path)
    empty = tmp_path / "las"
    empty.mkdir()
    write(empty, "dense.ply", b"ply")
    text = refusal(folder, pointcloud_dir=empty)
    assert "no LAS, LAZ or E57 point cloud under" in text
    assert "--pointcloud-dir" in text
    assert export_oracle.POINTCLOUD_PRESET in text


def by_parts(folder, count=2, sidecar=None):
    """The mesh of `folder` as a by-parts set, laid out as the probe's
    d_obj_parts_t2: every part with its own sidecar (FINDINGS 2026-10-02)."""
    (folder / "m.obj").unlink()
    (folder / "m.obj.rsInfo").unlink()
    for index in range(count):
        write(folder, "m_%07d.obj" % index, OBJ)
        write(folder, "m_%07d.obj.rsInfo" % index,
              sidecar_text() if sidecar is None else sidecar)
    return folder


def test_a_by_parts_set_goes_up_with_every_part_sidecar(tmp_path):
    listed = names(publish_nira.build_file_list(by_parts(nira_dir(tmp_path))))
    assert {"m_0000000.obj", "m_0000000.obj.rsInfo", "m_0000001.obj",
            "m_0000001.obj.rsInfo"} <= set(listed)


def test_a_set_level_sidecar_is_no_part_sidecar(tmp_path):
    """No by-parts export wrote one; it used to cover every part."""
    folder = nira_dir(tmp_path)
    (folder / "m.obj").rename(folder / "m_0000000.obj")
    write(folder, "m_0000001.obj", OBJ)
    text = refusal(folder)
    assert "m_0000000.obj has no .rsInfo sidecar" in text


def test_the_cesium_staging_folder_is_not_uploaded(tmp_path):
    """publish_cesium.py leaves a local-frame copy of the mesh, with no
    sidecar, in <export>/_cesium_local."""
    folder = nira_dir(tmp_path)
    staging = folder / "_cesium_local"
    staging.mkdir()
    write(staging, "m.obj", OBJ)
    write(staging, "m.mtl", MTL)
    entries = publish_nira.build_file_list(folder)
    assert not [e for e in entries if "_cesium_local" in e["path"]]


def test_an_fbx_takes_only_the_textures_it_names(tmp_path):
    folder = tmp_path / "fbx"
    folder.mkdir()
    write(folder, "m.fbx", b"Kaydara FBX Binary  \x00"
          b"RelativeFilename\x00m_u1_v1_diffuse.png\x00")
    write(folder, "m.fbx.rsInfo", sidecar_text(fmt="fbx"))
    write(folder, "m_u1_v1_diffuse.png", png(8192, 8192))
    write(folder, "m_u1_v1_unwrap.png", png(8192, 8192))
    assert names(publish_nira.build_file_list(folder)) == [
        "m.fbx", "m.fbx.rsInfo", "m_u1_v1_diffuse.png"]


# --------------------------------------------------------------------------
# Refusals decided by the sidecar
# --------------------------------------------------------------------------

def test_a_local_frame_mesh_is_refused(tmp_path):
    """NA167 H2075: type 0 under a valid CRS label and an identity matrix."""
    text = refusal(nira_dir(tmp_path,
                            sidecar_text(cs_type="0", matrix=IDENTITY)))
    assert "[type-local]" in text
    assert publish_nira.NIRA_MESH_PRESET in text


@pytest.mark.parametrize("sidecar", [
    dict(cs_type="0", matrix=IDENTITY), dict(cs_type="3", matrix=IDENTITY),
    dict(cs_type="1", matrix=IDENTITY), dict(scale="100 100 100"),
    dict(matrix=NA168_MATRIX, rotation="-90 -90 0"),
    dict(matrix="1 0 0 9 0 1 0 9 0 0 1 9 0 0 0 1"),
], ids=["local", "ecef", "project-output", "scaled", "rotated", "off-site"])
def test_a_refusal_gives_one_answer_to_what_to_do_next(tmp_path, sidecar):
    """It used to give two: the oracle's finding named its own preset
    (Obj_MetricShifted, not by parts) and this script then named the Nira
    one. And the type 0 text offered --allow-local, a flag of the oracle's
    CLI that this script does not have."""
    text = refusal(nira_dir(tmp_path, sidecar_text(**sidecar)))
    assert text.count(publish_nira.MESH_REEXPORT) == 1
    assert text.count("Re-export") == 1
    assert export_oracle.MESH_PRESET not in text
    assert export_oracle.MESH_PRESET != publish_nira.NIRA_MESH_PRESET
    assert "--allow-local" not in text


def test_a_refused_point_cloud_is_told_the_point_cloud_preset_once(tmp_path):
    folder = nira_dir(tmp_path)
    write(folder, "cloud.las", las())
    write(folder, "cloud.las.rsInfo",
          sidecar_text(cs_type="0", matrix=IDENTITY, fmt="las"))
    text = refusal(folder)
    assert text.count(publish_nira.POINTCLOUD_REEXPORT) == 1
    assert text.count(export_oracle.POINTCLOUD_PRESET) == 1
    assert publish_nira.MESH_REEXPORT not in text


def test_the_preset_a_refusal_names_exists():
    """A remedy that names a file has to name one that is there. (The
    oracle's own presets and probe are created by later plan steps and are
    not checked here.)"""
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert os.path.isfile(os.path.join(
        repo, "modules", "realityscan_interface", "RS_CLI",
        *publish_nira.NIRA_MESH_PRESET.split("/")))


def test_an_earth_centred_mesh_is_refused(tmp_path):
    text = refusal(nira_dir(tmp_path,
                            sidecar_text(cs_type="3", matrix=IDENTITY)))
    assert "[type-same-as-xmp]" in text


def test_a_project_output_mesh_is_refused(tmp_path):
    """A mesh must be type 2: type 1 would otherwise pass every frame check."""
    text = refusal(nira_dir(tmp_path,
                            sidecar_text(cs_type="1", matrix=IDENTITY)))
    assert "[type-unexpected]" in text
    assert "MvsExportcoordinatesystemtype=2" in text


def test_a_rotated_shifted_mesh_is_refused(tmp_path):
    """NA168 H2080: type 2, rotated by a DCC transformation preset."""
    text = refusal(nira_dir(tmp_path, sidecar_text(
        matrix=NA168_MATRIX, rotation="-90 -90 0")))
    assert "[rotated-export]" in text
    assert "[transform-not-translation]" in text


def test_a_scaled_shifted_mesh_is_refused(tmp_path):
    text = refusal(nira_dir(tmp_path, sidecar_text(scale="100 100 100")))
    assert "[scaled-export]" in text


def test_a_shifted_point_cloud_is_refused(tmp_path):
    """A LAS reader takes coordinates from the file and never opens the
    sidecar that holds a type 2 offset."""
    folder = nira_dir(tmp_path)
    write(folder, "cloud.las", las())
    write(folder, "cloud.las.rsInfo", sidecar_text(fmt="las"))
    text = refusal(folder)
    assert "[type-unexpected]" in text
    assert export_oracle.POINTCLOUD_PRESET in text


def test_a_mesh_without_a_sidecar_is_refused(tmp_path):
    folder = nira_dir(tmp_path)
    (folder / "m.obj.rsInfo").unlink()
    text = refusal(folder)
    assert "has no .rsInfo sidecar" in text
    assert "MvsMeshExportInfoFile=true" in text


def test_a_point_cloud_without_a_sidecar_is_refused(tmp_path):
    folder = nira_dir(tmp_path)
    write(folder, "cloud.las", las())
    text = refusal(folder)
    assert "cloud.las has no .rsInfo sidecar" in text
    assert export_oracle.POINTCLOUD_PRESET in text


def test_a_sidecar_naming_another_crs_is_refused(tmp_path):
    folder = nira_dir(tmp_path)
    assert "[crs-mismatch]" in refusal(folder, crs="epsg:32702")
    assert publish_nira.build_file_list(folder, crs="epsg:32653")


def test_an_offset_outside_the_dive_is_refused(tmp_path):
    folder = nira_dir(tmp_path)
    far = {"east": (348265.0, 349295.2), "north": (396250.0, 396914.1),
           "alt": (-1030.9, -532.1)}
    assert "[shift-outside-crs]" in refusal(folder, nav_envelope=far)


def na167_nav(tmp_path):
    from modules.cesium_placement import nav_envelope_from_flight_log
    return nav_envelope_from_flight_log(
        write(tmp_path, "flight_log_53N.txt", NA167_NAV_LOG))


def test_the_na167_parts_are_refused_for_the_hemisphere_alone(tmp_path):
    """The probe's d_obj_parts_t2 as publish_nira --dry-run met it: every
    part carries the real offset, at 84.3 S. One refusal for the set, the
    owner's two remedies, and no re-export - the Nira preset would write
    the same offset again."""
    folder = by_parts(nira_dir(tmp_path), 3, sidecar_text(matrix=NA167_SHIFT))
    for envelope in (None, na167_nav(tmp_path)):
        text = refusal(folder, crs="epsg:32653", nav_envelope=envelope)
        assert "the export oracle blocked 3 check(s)" in text
        assert text.count("[%s]" % export_oracle.HEMISPHERE_CODE) == 1
        assert text.count("\n  [") == 1    # no other finding at all
        assert ("The offset m_0000000.obj.rsInfo records (east 383676.588, "
                "north -9372945.934, Z -1246.136) lies in the wrong "
                "hemisphere.") in text
        assert ("(the same for 2 more: m_0000001.obj.rsInfo, "
                "m_0000002.obj.rsInfo)") in text
        assert "84.306 S" in text and "EPSG:32753" in text
        assert "(A) export with the project and output coordinate" in text
        assert publish_nira.MESH_REEXPORT not in text
        assert "Re-export" not in text


def test_a_relabelled_export_goes_up_with_its_provenance_said(tmp_path,
                                                             caplog):
    """NA167's remedy (A), owner decision 2026-10-03: the relabel proof's
    sidecars exported under 32753 and relabelled 32653 by
    modules.hemisphere_relabel. They pass, and the upload says - once, for
    the one record that governs the mesh and the cloud - that their labels
    were edited after RealityScan wrote them."""
    from testing.test_hemisphere_relabel import (
        NA167_NAV, REASON, build_tree, relabel)
    tree = build_tree(tmp_path / "cases")
    assert relabel(tree, tmp_path)["ok"]
    with caplog.at_level("WARNING", logger="publish_nira"):
        entries = publish_nira.build_file_list(
            tree / "048" / "obj", crs="epsg:32653", nav_envelope=NA167_NAV,
            pointcloud_dir=tree / "048" / "las")
    assert {"NA167_H2075_048_0000000.obj.rsInfo",
            "NA167_H2075_048.las", "NA167_H2075_048.las.rsInfo"} <= set(
                names(entries))
    assert caplog.text.count("[%s]" % export_oracle.RELABEL_CODE) == 1
    assert REASON in caplog.text and "EPSG:32753 -> EPSG:32653" in caplog.text


def test_a_relabelled_export_edited_afterwards_is_refused(tmp_path):
    from testing.test_hemisphere_relabel import (
        NA167_NAV, NAME_53N, NAME_53S, build_tree, relabel)
    tree = build_tree(tmp_path / "cases")
    assert relabel(tree, tmp_path)["ok"]
    sidecar = tree / "048" / "obj" / "NA167_H2075_048_0000001.obj.rsInfo"
    sidecar.write_bytes(sidecar.read_bytes().replace(NAME_53N.encode(),
                                                     NAME_53S.encode()))
    text = refusal(tree / "048" / "obj", crs="epsg:32653",
                   nav_envelope=NA167_NAV)
    assert "[relabel-disagrees]" in text
    assert "NA167_H2075_048_0000001.obj.rsInfo" in text


def test_the_na167_type1_cloud_is_refused_for_the_hemisphere(tmp_path):
    """The Nira point-cloud form - type 1 LAS - with the probe's header box:
    the oracle reads the coordinates from the file, and they are at 84.3 S."""
    folder = nira_dir(tmp_path)
    clouds = cloud_dir(tmp_path, content=las(box=NA167_LAS_T1_BOX))
    text = refusal(folder, pointcloud_dir=clouds, crs="epsg:32653")
    assert "[%s] The coordinates of m.las" % export_oracle.HEMISPHERE_CODE \
        in text
    assert publish_nira.POINTCLOUD_REEXPORT not in text
    # At the site it goes up.
    good = cloud_dir(tmp_path, name="las_good")
    assert "m.las" in names(publish_nira.build_file_list(
        folder, pointcloud_dir=good, crs="epsg:32653"))


# A correct dive at 30 S, 147.2 E exported under epsg:32655, the northern
# twin of its zone: what RealityScan writes, and the 55 SOUTH numbers of its
# flight log (cesium_placement.HEMISPHERE_CAUSES).
TWIN_SHIFT = "1 0 0 519289.6 0 1 0 -3318802.2 0 0 1 -850.0 0 0 0 1"
TWIN_LOG = ("name;x;y;alt\n"
            "a.jpg;519250.0;6681150.0;-850.0\n"
            "b.jpg;519350.0;6681250.0;-820.0\n")
UTM55 = "epsg:32655 - WGS 84 / UTM zone 55N"


def test_an_export_under_the_wrong_twin_is_told_to_re_export_under_the_other(
        tmp_path, monkeypatch):
    """This script prints no re-export for a hemisphere finding, so the
    finding's own words are all the operator gets - and they used to be
    relabel or re-georeference, which put a correct survey at 60.27 N
    where every check passes it (review 2026-10-02). With an untagged log
    both causes are named, the CRS re-export first; a log named
    flight_log_55L_UTM.txt (band L: south) settles it."""
    folder = by_parts(nira_dir(tmp_path), 2, sidecar_text(
        matrix=TWIN_SHIFT, crs_name=UTM55))
    from modules.cesium_placement import nav_envelope_from_flight_log
    envelope = nav_envelope_from_flight_log(
        write(tmp_path, "flight_log_55.txt", TWIN_LOG))
    text = refusal(folder, crs="epsg:32655", nav_envelope=envelope)
    assert text.index("(1) The export was pinned to the wrong twin") < \
        text.index("(2) Only if the dive really is in EPSG:32655")
    assert "pinned to EPSG:32755 (--crs epsg:32755" in text
    assert publish_nira.MESH_REEXPORT not in text
    forbid_subprocess(monkeypatch)
    log = write(tmp_path, "flight_log_55L_UTM.txt", TWIN_LOG)
    with pytest.raises(SystemExit) as caught:
        publish_nira.main(["--name", "hull", "--dir", str(folder),
                           "--crs", "epsg:32655", "--flight-log", str(log),
                           "--dry-run"])
    said = str(caught.value)
    assert "flight log's name says the dive is in EPSG:32755" in said
    assert "is the site" in said and "(A)" not in said


def test_a_refusal_beside_the_hemisphere_still_names_the_reexport(tmp_path):
    """The hemisphere carries no re-export; anything else in the same
    refusal still does, once."""
    folder = by_parts(nira_dir(tmp_path), 2, sidecar_text(matrix=NA167_SHIFT))
    write(folder, "m_0000001.obj.rsInfo",
          sidecar_text(matrix=NA167_SHIFT, scale="100 100 100"))
    text = refusal(folder, crs="epsg:32653")
    assert "[%s]" % export_oracle.HEMISPHERE_CODE in text
    assert "[scaled-export]" in text
    assert text.count(publish_nira.MESH_REEXPORT) == 1


def test_meshes_naming_different_coordinate_systems_are_refused(tmp_path):
    """Each offset is inside its own zone, so each sidecar passes alone.
    Without --crs - which is how publish_batch.py calls this - nothing else
    compared them, and publish_cesium refuses the same folder."""
    folder = nira_dir(tmp_path)
    write(folder, "other.obj", OBJ)
    write(folder, "other.obj.rsInfo", sidecar_text(
        crs_name="epsg:32655 - WGS 84 / UTM zone 55N"))
    text = refusal(folder)
    assert "[crs-disagrees]" in text
    assert "UTM zone 53N" in text and "UTM zone 55N" in text


def test_parts_whose_offsets_are_not_one_site_are_refused(tmp_path):
    """Hundreds of km apart and both inside UTM 53N: with no flight log the
    area of use accepts each offset."""
    folder = nira_dir(tmp_path)
    (folder / "m.obj").rename(folder / "m_0000000.obj")
    (folder / "m.obj.rsInfo").rename(folder / "m_0000000.obj.rsInfo")
    write(folder, "m_0000001.obj", OBJ)
    write(folder, "m_0000001.obj.rsInfo", sidecar_text(
        matrix="1 0 0 500000.0 0 1 0 900000.0 0 0 1 -10.0 0 0 0 1"))
    assert "[shift-disagrees]" in refusal(folder, crs="epsg:32653")
    # Per-part offsets a few metres apart are one site.
    write(folder, "m_0000001.obj.rsInfo", sidecar_text(
        matrix="1 0 0 %r 0 1 0 %r 0 0 1 %r 0 0 0 1"
        % (SITE[0] + 40.0, SITE[1] - 25.0, SITE[2] + 3.0)))
    assert publish_nira.build_file_list(folder, crs="epsg:32653")


def test_an_export_that_ignored_its_preset_is_refused(tmp_path):
    folder = nira_dir(tmp_path)
    preset = write(tmp_path, "preset.xml", (
        '<Configuration>\n'
        '  <entry key="MvsExportcoordinatesystemtype" value="2"/>\n'
        '  <entry key="MvsExportScaleX" value="100.0"/>\n'
        '  <entry key="MvsExportScaleY" value="100.0"/>\n'
        '  <entry key="MvsExportScaleZ" value="100.0"/>\n'
        '</Configuration>\n'))
    assert "[scale-not-applied]" in refusal(folder, preset=preset)


def test_a_preset_that_cannot_be_read_is_refused(tmp_path):
    text = refusal(nira_dir(tmp_path), preset=tmp_path / "absent.xml")
    assert "does not exist" in text


def test_each_kind_of_file_is_held_to_its_own_preset(tmp_path):
    """One asset, two exports, two presets: the mesh preset asks for type 2
    and the point-cloud preset for type 1, and neither may judge the other."""
    folder = nira_dir(tmp_path)
    write(folder, "cloud.las", las())
    write(folder, "cloud.las.rsInfo",
          sidecar_text(cs_type="1", matrix=IDENTITY, fmt="las"))
    template = ('<Configuration>\n'
                '  <entry key="MvsExportcoordinatesystemtype" value="%s"/>\n'
                '</Configuration>\n')
    mesh_preset = write(tmp_path, "obj.xml", template % "2")
    cloud_preset = write(tmp_path, "las.xml", template % "1")
    assert publish_nira.build_file_list(
        folder, preset=mesh_preset, pointcloud_preset=cloud_preset)
    assert "[type-not-applied]" in refusal(
        folder, preset=cloud_preset, pointcloud_preset=cloud_preset)
    assert "[type-not-applied]" in refusal(
        folder, preset=mesh_preset, pointcloud_preset=mesh_preset)


# --------------------------------------------------------------------------
# Refusals decided by the files
# --------------------------------------------------------------------------

def test_an_obj_at_the_size_limit_is_refused(tmp_path, monkeypatch):
    folder = nira_dir(tmp_path)
    size = (folder / "m.obj").stat().st_size
    monkeypatch.setattr(publish_nira, "NIRA_OBJ_MAX_BYTES", size + 1)
    assert publish_nira.build_file_list(folder)
    monkeypatch.setattr(publish_nira, "NIRA_OBJ_MAX_BYTES", size)
    text = refusal(folder)
    assert "m.obj is" in text and "MvsMeshExportByParts=1" in text


def test_the_size_limit_is_two_gibibytes():
    assert publish_nira.NIRA_OBJ_MAX_BYTES == 2 * 1024 ** 3
    assert publish_nira.NIRA_MAX_FACES == 200_000_000
    assert publish_nira.NIRA_MAX_TEXTURE_SIDE == 32768


def test_more_faces_than_the_asset_limit_is_refused(tmp_path, monkeypatch):
    folder = by_parts(nira_dir(tmp_path))
    monkeypatch.setattr(publish_nira, "NIRA_MAX_FACES", 4)
    assert publish_nira.build_file_list(folder)
    monkeypatch.setattr(publish_nira, "NIRA_MAX_FACES", 3)
    assert "hold 4 faces" in refusal(folder)


def test_an_obj_with_no_faces_is_refused(tmp_path):
    folder = nira_dir(tmp_path)
    write(folder, "m.obj", "mtllib m.mtl\nv 0 0 0\n")
    assert "holds no faces" in refusal(folder)


def test_a_binary_fbx_is_counted_against_the_face_limit(tmp_path,
                                                        monkeypatch, caplog):
    folder = tmp_path / "fbx"
    folder.mkdir()
    write(folder, "m.fbx", fbx(5, "m_u1_v1_diffuse.png"))
    write(folder, "m.fbx.rsInfo", sidecar_text(fmt="fbx"))
    write(folder, "m_u1_v1_diffuse.png", png(8192, 8192))
    monkeypatch.setattr(publish_nira, "NIRA_MAX_FACES", 5)
    with caplog.at_level("WARNING", logger="publish_nira"):
        assert names(publish_nira.build_file_list(folder)) == [
            "m.fbx", "m.fbx.rsInfo", "m_u1_v1_diffuse.png"]
    assert "NOT counted" not in caplog.text
    monkeypatch.setattr(publish_nira, "NIRA_MAX_FACES", 4)
    assert "hold 5 faces" in refusal(folder)


@pytest.mark.parametrize("name, content", [
    ("m.fbx", b"Kaydara FBX Binary  \x00 but nothing after it"),
    ("m.glb", b"glTF" + struct.pack("<III", 2, 22, 2) + b"JSON{}"),
    ("m.dae", b"<COLLADA/>"),
])
def test_a_mesh_whose_faces_cannot_be_counted_says_so(tmp_path, caplog, name,
                                                      content):
    """The 200 M-face limit is then NOT applied, and the warning is the only
    thing that says it."""
    write(tmp_path, name, content)
    write(tmp_path, name + ".rsInfo",
          sidecar_text(fmt=name.rsplit(".", 1)[1]))
    with caplog.at_level("WARNING", logger="publish_nira"):
        assert publish_nira.build_file_list(tmp_path)
    assert name + ": faces NOT counted against the 200000000-face limit" \
        in caplog.text


def component(tmp_path):
    """<component>/{obj,fbx,las} as ExportDeliverables.bat writes them: the
    OBJ and the FBX are the same model, by parts."""
    comp = tmp_path / "c"
    obj = by_parts(nira_dir(comp), count=1)
    fbx_folder = comp / "fbx"
    fbx_folder.mkdir()
    write(fbx_folder, "m_0000000.fbx", fbx(2))
    write(fbx_folder, "m_0000000.fbx.rsInfo", sidecar_text(fmt="fbx"))
    return comp, obj, fbx_folder, cloud_dir(comp)


def test_one_model_in_two_format_folders_is_refused(tmp_path):
    """Pointing --dir at the component was the only way to get the mesh and
    the LAS into one asset, and it listed the OBJ and the FBX of the same
    model together - with only the OBJ's faces counted."""
    comp, obj, fbx_folder, clouds = component(tmp_path)
    text = refusal(comp)
    assert "the same model is here as 2 exports" in text
    assert "m_0000000.obj in %s" % obj in text
    assert "m_0000000.fbx in %s" % fbx_folder in text
    assert "--pointcloud-dir" in text
    listed = names(publish_nira.build_file_list(obj, pointcloud_dir=clouds))
    assert "m_0000000.obj" in listed and "m.las" in listed
    assert "m_0000000.fbx" not in listed


def test_one_model_in_two_folders_of_one_format_is_refused(tmp_path):
    """obj/m.obj beside obj_metric/m.obj: one file name twice in one list."""
    nira_dir(tmp_path)
    nira_dir(tmp_path, name="obj_metric")
    text = refusal(tmp_path)
    assert "the same model is here as 2 exports" in text
    assert "obj_metric" in text


def test_a_whole_model_and_its_parts_in_two_folders_are_refused(tmp_path):
    """The by-parts suffix is not part of the model's name: m.obj in one
    folder and m_0000000.obj in another are the same mesh twice."""
    nira_dir(tmp_path)
    parts = nira_dir(tmp_path, name="parts")
    (parts / "m.obj").rename(parts / "m_0000000.obj")
    text = refusal(tmp_path)
    assert "the same model is here as 2 exports" in text
    assert "m_0000000.obj in %s" % parts in text


def test_one_model_in_two_formats_in_one_folder_is_refused(tmp_path):
    folder = nira_dir(tmp_path)
    write(folder, "M.glb", b"glTF" + struct.pack("<III", 2, 22, 2) + b"JSON{}")
    write(folder, "M.glb.rsInfo", sidecar_text(fmt="glb"))
    assert "the same model is here as 2 exports" in refusal(folder)


def test_one_point_cloud_exported_twice_is_refused(tmp_path):
    folder = nira_dir(tmp_path)
    cloud_dir(folder, "las")
    cloud_dir(folder, "laz", "m.laz")
    text = refusal(folder)
    assert "the same point cloud is here as 2 exports" in text


def test_different_models_in_different_folders_are_one_asset(tmp_path):
    """Only a REPEATED model is refused."""
    nira_dir(tmp_path)
    other = nira_dir(tmp_path, name="other")
    for old in sorted(other.iterdir()):
        old.rename(other / old.name.replace("m", "n", 1))
    write(other, "n.obj", OBJ.replace("m.mtl", "n.mtl").replace("m_u", "n_u"))
    write(other, "n.mtl", MTL.replace("m_u", "n_u"))
    listed = names(publish_nira.build_file_list(tmp_path))
    assert "m.obj" in listed and "n.obj" in listed


@pytest.mark.parametrize("cloud, content, said", [
    ("m.las", b"", "m.las is empty"),
    ("m.e57", b"", "m.e57 is empty"),
    ("m.las", las(points=0), "declares zero points"),
    ("m.las", las(points=3, cut=10), "is not a complete point cloud"),
    ("m.laz", b"LASF", "is not a complete point cloud"),
], ids=["zero-byte-las", "zero-byte-e57", "no-points", "cut-short",
        "header-only"])
def test_a_point_cloud_that_holds_nothing_is_refused(tmp_path, cloud, content,
                                                     said):
    """The empty-file refusal covered meshes only, so a zero-byte LAS with a
    valid type 1 sidecar was listed. A point cloud cannot be appended to a
    Nira asset later: an empty one costs the whole asset."""
    folder = nira_dir(tmp_path)
    clouds = cloud_dir(tmp_path, cloud=cloud, content=content)
    text = refusal(folder, pointcloud_dir=clouds)
    assert said in text
    assert "cannot be added to a Nira asset later" in text
    assert export_oracle.POINTCLOUD_PRESET in text


def test_an_empty_geometry_file_is_refused(tmp_path):
    folder = tmp_path / "fbx"
    folder.mkdir()
    write(folder, "m.fbx", b"")
    write(folder, "m.fbx.rsInfo", sidecar_text(fmt="fbx"))
    assert "is empty" in refusal(folder)


@pytest.mark.parametrize("image, refused", [
    (jpeg(32768, 32768), False),
    (jpeg(32769, 16384), True),
    (jpeg(16384, 40000), True),
    (png(32768, 32768), False),
    (png(8192, 32769), True),
])
def test_a_texture_side_over_the_limit_is_refused(tmp_path, image, refused):
    folder = nira_dir(tmp_path)
    write(folder, "m_u1_v1_diffuse.jpg", image)
    if refused:
        text = refusal(folder)
        assert "m_u1_v1_diffuse.jpg is" in text
        assert "unwrapMaxTexResolution" in text
    else:
        assert publish_nira.build_file_list(folder)


@pytest.mark.parametrize("image", [
    png(0, 0), png(16384, 0), jpeg(4464, 0), jpeg(0, 4464)])
def test_a_texture_with_a_zero_dimension_is_refused(tmp_path, image):
    """A half-written page can read as 0 x 0, and "no side OVER the limit"
    accepted it."""
    folder = nira_dir(tmp_path)
    write(folder, "m_u1_v1_diffuse.jpg", image)
    text = refusal(folder)
    assert "cannot read the pixel size" in text
    assert "not the size of an image" in text


def test_an_oversized_page_nothing_references_does_not_matter(tmp_path):
    folder = nira_dir(tmp_path)
    write(folder, "m_u1_v1_unwrap.png", png(65536, 65536))
    assert publish_nira.build_file_list(folder)


def test_a_texture_whose_size_cannot_be_read_is_refused(tmp_path):
    folder = nira_dir(tmp_path)
    write(folder, "m_u1_v1_diffuse.jpg", b"not an image at all")
    assert "cannot read the pixel size" in refusal(folder)
    write(folder, "m_u1_v1_diffuse.jpg", b"\xff\xd8\xff\xe0\x00")
    assert "cannot read the pixel size" in refusal(folder)
    # A TIFF cut off inside its 8-byte header: a refusal, not a traceback.
    write(folder, "m_u1_v1_diffuse.jpg", b"II*\x00\x08\x00")
    assert "cannot read the pixel size" in refusal(folder)


def test_a_texture_the_mtl_names_but_is_absent_is_refused(tmp_path):
    folder = nira_dir(tmp_path)
    (folder / "m_u1_v1_diffuse.jpg").unlink()
    assert "names the texture m_u1_v1_diffuse.jpg" in refusal(folder)


def test_a_material_file_the_obj_names_but_is_absent_is_refused(tmp_path):
    folder = nira_dir(tmp_path)
    (folder / "m.mtl").unlink()
    assert "names the material file m.mtl" in refusal(folder)


def test_a_material_no_mtl_defines_is_refused(tmp_path):
    folder = nira_dir(tmp_path)
    write(folder, "m.mtl", "newmtl other\nmap_Kd m_u1_v1_diffuse.jpg\n")
    assert 'uses material "m_u1_v1"' in refusal(folder)


def test_a_model_and_its_by_parts_copy_together_are_refused(tmp_path):
    """NA168 H2080 held both: the same geometry, twice."""
    folder = nira_dir(tmp_path)
    write(folder, "m_0000000.obj", OBJ)
    text = refusal(folder)
    assert "both m.obj and its by-parts copy" in text


def test_a_folder_with_nothing_to_upload_is_refused(tmp_path):
    write(tmp_path, "m.mtl", MTL)
    write(tmp_path, "dense.ply", b"ply")
    assert "no geometry or point cloud" in refusal(tmp_path)


def fbx_dir(tmp_path, content, model="m.fbx"):
    folder = tmp_path / "mesh"
    folder.mkdir()
    write(folder, model, content)
    write(folder, model + ".rsInfo",
          sidecar_text(fmt=model.rsplit(".", 1)[1]))
    return folder


def test_a_mesh_naming_none_of_the_textures_beside_it_is_refused(tmp_path):
    """The byte search can only say yes. An FBX with pages beside it and
    none found used to be listed alone, the pages dropped at INFO level: an
    untextured upload with nothing said."""
    folder = fbx_dir(tmp_path, fbx(2, "another_name.png"))
    write(folder, "m_u1_v1_diffuse.png", png(8192, 8192))
    text = refusal(folder)
    assert "m.fbx names none of the 1 texture file(s) beside it" in text
    assert "m_u1_v1_diffuse.png" in text and "OBJ export" in text


def test_a_mesh_with_no_texture_beside_it_uploads_with_a_warning(tmp_path,
                                                                caplog):
    folder = fbx_dir(tmp_path, fbx(2))
    with caplog.at_level("WARNING", logger="publish_nira"):
        assert names(publish_nira.build_file_list(folder)) == [
            "m.fbx", "m.fbx.rsInfo"]
    assert "m.fbx references no texture" in caplog.text


def test_a_dae_names_its_textures_percent_encoded(tmp_path):
    """COLLADA stores a file name as a URI: a space is %20 there."""
    folder = fbx_dir(tmp_path, (
        b"<COLLADA><library_images><image><init_from>"
        b"./m%20u1%20diffuse.png</init_from></image></library_images>"
        b"</COLLADA>"), "m.dae")
    write(folder, "m u1 diffuse.png", png(4096, 4096))
    write(folder, "m u1 unwrap.png", png(4096, 4096))
    assert names(publish_nira.build_file_list(folder)) == [
        "m u1 diffuse.png", "m.dae", "m.dae.rsInfo"]


def gltf(**document):
    return json.dumps(document).encode("utf-8")


def test_a_gltf_goes_up_with_the_buffer_and_images_it_names(tmp_path):
    """The .bin holds the geometry. It used to be left out, with nothing
    said: an asset that cannot load."""
    folder = fbx_dir(tmp_path, gltf(
        asset={"version": "2.0"},
        buffers=[{"uri": "m.bin", "byteLength": 4},
                 {"uri": "data:application/octet-stream;base64,AAAA"}],
        images=[{"uri": "m%20colour.png"}, {"bufferView": 0}]), "m.gltf")
    write(folder, "m.bin", b"\x00\x00\x00\x00")
    write(folder, "m colour.png", png(4096, 4096))
    write(folder, "m unwrap.png", png(4096, 4096))
    entries = publish_nira.build_file_list(folder)
    assert names(entries) == ["m colour.png", "m.bin", "m.gltf",
                              "m.gltf.rsInfo"]
    typed = {os.path.basename(e["path"]): e.get("type") for e in entries}
    assert typed["m colour.png"] == "image" and typed["m.bin"] is None


@pytest.mark.parametrize("document, said", [
    (gltf(buffers=[{"uri": "gone.bin"}]), 'names "gone.bin" under buffers'),
    (gltf(images=[{"uri": "gone.png"}]), 'names "gone.png" under images'),
    (b"{not json", "cannot read"),
    (b"[1, 2]", "its JSON is not an object"),
])
def test_a_gltf_reference_that_does_not_resolve_is_refused(tmp_path, document,
                                                           said):
    assert said in refusal(fbx_dir(tmp_path, document, "m.gltf"))


def test_a_glb_is_read_from_its_json_chunk(tmp_path):
    """Self-contained: pages beside it are not its own, and not a refusal."""
    document = gltf(buffers=[{"byteLength": 4}])
    content = (b"glTF" + struct.pack("<III", 2, 20 + len(document),
                                     len(document)) + b"JSON" + document)
    folder = fbx_dir(tmp_path, content, "m.glb")
    write(folder, "m_u1_v1_diffuse.png", png(4096, 4096))
    assert names(publish_nira.build_file_list(folder)) == [
        "m.glb", "m.glb.rsInfo"]
    write(folder, "m.glb", b"glTF" + bytes(40))
    assert "does not start with a GLB header" in refusal(folder)


def test_what_is_left_out_and_what_nira_does_not_take_is_said(tmp_path,
                                                             caplog):
    """The log is the only trace of a file that did not go up."""
    folder = nira_dir(tmp_path)
    write(folder, "dense.ply", b"ply")
    with caplog.at_level("INFO", logger="publish_nira"):
        publish_nira.build_file_list(folder)
    assert ("not uploading 2 file(s) that no uploaded geometry references"
            in caplog.text)
    assert "m_u1_v1_normal.jpg, m_u1_v1_unwrap.png" in caplog.text
    ply = [r for r in caplog.records if "PLY files under" in r.getMessage()]
    assert [r.levelname for r in ply] == ["WARNING"]


def test_an_obj_that_references_no_texture_says_so(tmp_path, caplog):
    folder = nira_dir(tmp_path)
    write(folder, "m.mtl", "newmtl m_u1_v1\nKd 1 1 1\n")
    with caplog.at_level("WARNING", logger="publish_nira"):
        assert names(publish_nira.build_file_list(folder)) == [
            "m.mtl", "m.obj", "m.obj.rsInfo"]
    assert "m.obj references no texture" in caplog.text


# --------------------------------------------------------------------------
# Image headers
# --------------------------------------------------------------------------

def tiff(order, width, height):
    return ((b"II*\x00" if order == "<" else b"MM\x00*")
            + struct.pack(order + "I", 8) + struct.pack(order + "H", 2)
            + struct.pack(order + "HHII", 256, 4, 1, width)
            + struct.pack(order + "HHIHH", 257, 3, 1, height, 0)
            + struct.pack(order + "I", 0))


@pytest.mark.parametrize("content, expected", [
    (jpeg(16384, 8192), (16384, 8192)),
    (png(4096, 2048), (4096, 2048)),
    (tiff("<", 40000, 300), (40000, 300)),
    (tiff(">", 40000, 300), (40000, 300)),
    (b"BM" + bytes(12) + struct.pack("<Iii", 40, 640, -480), (640, 480)),
    # A progressive JPEG after a segment that holds a stray FF C0 in its
    # payload: the walk has to skip segments by length, not scan for bytes.
    (b"\xff\xd8\xff\xe1" + struct.pack(">H", 6) + b"\xff\xc0\x00\x00"
     + b"\xff\xc2" + struct.pack(">HBHHB", 17, 8, 1200, 1600, 3) + bytes(9),
     (1600, 1200)),
    # A Huffman table (FF C4) ahead of the frame header: its code sits in the
    # SOF range and its payload must not be read as a size.
    (b"\xff\xd8\xff\xc4" + struct.pack(">H", 9) + bytes([0, 9, 9, 9, 9, 9, 9])
     + b"\xff\xc0" + struct.pack(">HBHHB", 17, 8, 300, 400, 3) + bytes(9),
     (400, 300)),
    # Fill bytes (FF FF ..) before a marker, and the markers that carry no
    # length at all - a restart marker and TEM - ahead of the frame header.
    (b"\xff\xd8\xff\xff\xff\xd0\xff\x01\xff\xd7\xff\xc0"
     + struct.pack(">HBHHB", 17, 8, 700, 900, 3) + bytes(9), (900, 700)),
    # The 12-byte BITMAPCOREHEADER keeps its size in two 16-bit fields.
    (b"BM" + bytes(12) + struct.pack("<IHH", 12, 640, 480) + bytes(4),
     (640, 480)),
])
def test_image_size_reads_the_header(tmp_path, content, expected):
    path = write(tmp_path, "image.bin", content)
    assert tuple(publish_nira.image_size(path)) == expected


@pytest.mark.parametrize("content", [
    b"", b"GIF89a" + bytes(20), b"\x89PNG\r\n\x1a\n" + bytes(4),
    b"\xff\xd8\xff\xda\x00\x08" + bytes(6), b"II+\x00" + bytes(20),
    # A PNG whose first chunk is not IHDR: bytes 16..24 are not a size.
    b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"tEXt"
    + struct.pack(">II", 512, 512) + bytes(9),
    # A TIFF cut off inside its header, and inside its image directory.
    b"II*\x00\x08\x00",
    b"II*\x00" + struct.pack("<IH", 8, 2) + bytes(5),
    # A TIFF whose width is a RATIONAL: the value field is then an offset.
    b"II*\x00" + struct.pack("<IH", 8, 2)
    + struct.pack("<HHII", 256, 5, 1, 400)
    + struct.pack("<HHII", 257, 4, 1, 300) + bytes(4),
    # A size of zero is not a size.
    png(0, 512), jpeg(512, 0), tiff("<", 0, 300),
    b"BM" + bytes(12) + struct.pack("<Iii", 40, 0, 480),
])
def test_image_size_raises_on_a_header_it_cannot_read(tmp_path, content):
    path = write(tmp_path, "image.bin", content)
    with pytest.raises(ValueError):
        publish_nira.image_size(path)


# --------------------------------------------------------------------------
# The command line
# --------------------------------------------------------------------------

def forbid_subprocess(monkeypatch):
    def run(*args, **kwargs):
        raise AssertionError("subprocess.run must not be reached")
    monkeypatch.setattr(publish_nira.subprocess, "run", run)


def test_dry_run_needs_no_niraclient(tmp_path, monkeypatch, capsys):
    forbid_subprocess(monkeypatch)
    folder = nira_dir(tmp_path)
    assert publish_nira.main(["--name", "hull", "--dir", str(folder),
                              "--dry-run"]) == 0
    out = capsys.readouterr().out
    listed = json.loads(out[:out.index("command:")])
    assert names(listed) == ["m.mtl", "m.obj", "m.obj.rsInfo",
                             "m_u1_v1_diffuse.jpg"]
    assert "asset create hull photogrammetry" in out
    assert "nira.py is not installed" in out


def test_dry_run_accepts_a_niraclient_path_with_no_nira_py(
        tmp_path, monkeypatch, capsys):
    """publish_batch.py passes a placeholder path on its own dry run."""
    forbid_subprocess(monkeypatch)
    folder = nira_dir(tmp_path)
    assert publish_nira.main(["--name", "hull", "--dir", str(folder),
                              "--niraclient", "<NIRACLIENT_DIR>",
                              "--dry-run", "--wait", "60"]) == 0
    assert "--wait-for-asset-processing 60" in capsys.readouterr().out


def test_dry_run_still_refuses_a_bad_export(tmp_path, monkeypatch):
    forbid_subprocess(monkeypatch)
    folder = nira_dir(tmp_path, sidecar_text(cs_type="0", matrix=IDENTITY))
    with pytest.raises(SystemExit, match="type-local"):
        publish_nira.main(["--name", "hull", "--dir", str(folder),
                           "--dry-run"])


def test_a_real_run_without_nira_py_is_refused(tmp_path, monkeypatch):
    forbid_subprocess(monkeypatch)
    folder = nira_dir(tmp_path)
    with pytest.raises(SystemExit, match="nira.py not found"):
        publish_nira.main(["--name", "hull", "--dir", str(folder)])
    with pytest.raises(SystemExit, match="nira.py not found"):
        publish_nira.main(["--name", "hull", "--dir", str(folder),
                           "--niraclient", str(tmp_path / "nowhere")])


def stub_niraclient(tmp_path, monkeypatch, returncode=0):
    """A nira.py that exists and a subprocess.run that records the call."""
    client = tmp_path / "niraclient"
    client.mkdir()
    write(client, "nira.py", "raise SystemExit('never executed')\n")
    calls = []

    class Done:
        stdout = "asset created"
        stderr = "quota exceeded"

    def run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        done = Done()
        done.returncode = returncode
        return done

    monkeypatch.setattr(publish_nira.subprocess, "run", run)
    return client, calls


def test_a_real_run_pipes_the_verified_list_to_niraclient(
        tmp_path, monkeypatch):
    client, calls = stub_niraclient(tmp_path, monkeypatch)
    folder = nira_dir(tmp_path)
    log = write(tmp_path, "flight_log_53N.txt", NA167_NAV_LOG)
    assert publish_nira.main([
        "--name", "hull", "--dir", str(folder), "--niraclient", str(client),
        "--crs", "epsg:32653", "--flight-log", str(log)]) == 0
    (cmd, kwargs), = calls
    assert cmd[1:] == [str(client / "nira.py"), "asset", "create", "hull",
                       "photogrammetry"]
    assert names(json.loads(kwargs["input"])) == [
        "m.mtl", "m.obj", "m.obj.rsInfo", "m_u1_v1_diffuse.jpg"]


def test_a_refused_export_never_reaches_niraclient(tmp_path, monkeypatch):
    client, calls = stub_niraclient(tmp_path, monkeypatch)
    folder = nira_dir(tmp_path, sidecar_text(cs_type="3", matrix=IDENTITY))
    with pytest.raises(SystemExit, match="type-same-as-xmp"):
        publish_nira.main(["--name", "hull", "--dir", str(folder),
                           "--niraclient", str(client)])
    assert calls == []


def test_a_niraclient_failure_is_the_exit_code(tmp_path, monkeypatch):
    client, _ = stub_niraclient(tmp_path, monkeypatch, returncode=3)
    folder = nira_dir(tmp_path)
    assert publish_nira.main(["--name", "hull", "--dir", str(folder),
                              "--niraclient", str(client)]) == 3


def test_a_flight_log_that_cannot_be_read_is_refused(tmp_path, monkeypatch):
    forbid_subprocess(monkeypatch)
    folder = nira_dir(tmp_path)
    with pytest.raises(SystemExit, match="--flight-log"):
        publish_nira.main(["--name", "hull", "--dir", str(folder),
                           "--dry-run", "--flight-log",
                           str(tmp_path / "absent.txt")])


def test_the_flight_log_of_another_dive_refuses_the_export(
        tmp_path, monkeypatch):
    forbid_subprocess(monkeypatch)
    folder = nira_dir(tmp_path)
    log = write(tmp_path, "other.txt", (
        "name;x;y;alt\na.jpg;348265.0;396250.0;-1030.9\n"
        "b.jpg;349295.2;396914.1;-532.1\n"))
    with pytest.raises(SystemExit, match="shift-outside-crs"):
        publish_nira.main(["--name", "hull", "--dir", str(folder),
                           "--dry-run", "--flight-log", str(log)])


def test_the_command_line_hands_the_crs_and_presets_to_the_checks(
        tmp_path, monkeypatch):
    forbid_subprocess(monkeypatch)
    folder = nira_dir(tmp_path)
    write(folder, "cloud.las", las())
    write(folder, "cloud.las.rsInfo",
          sidecar_text(cs_type="1", matrix=IDENTITY, fmt="las"))
    template = ('<Configuration>\n'
                '  <entry key="MvsExportcoordinatesystemtype" value="%s"/>\n'
                '</Configuration>\n')
    wrong_mesh = write(tmp_path, "mesh.xml", template % "1")
    wrong_cloud = write(tmp_path, "cloud.xml", template % "2")
    base = ["--name", "hull", "--dir", str(folder), "--dry-run"]
    assert publish_nira.main(base + ["--crs", "epsg:32653"]) == 0
    with pytest.raises(SystemExit, match="crs-mismatch"):
        publish_nira.main(base + ["--crs", "epsg:32702"])
    with pytest.raises(SystemExit, match="m.obj.rsInfo echoes"):
        publish_nira.main(base + ["--preset", str(wrong_mesh)])
    with pytest.raises(SystemExit, match="cloud.las.rsInfo echoes"):
        publish_nira.main(base + ["--pointcloud-preset", str(wrong_cloud)])


def test_a_directory_that_does_not_exist_is_refused(tmp_path, monkeypatch):
    forbid_subprocess(monkeypatch)
    with pytest.raises(SystemExit, match="not a directory"):
        publish_nira.main(["--name", "hull", "--dir",
                           str(tmp_path / "absent"), "--dry-run"])


def test_the_point_cloud_folder_is_a_command_line_option(tmp_path,
                                                         monkeypatch, capsys):
    forbid_subprocess(monkeypatch)
    folder = nira_dir(tmp_path)
    clouds = cloud_dir(tmp_path)
    base = ["--name", "hull", "--dir", str(folder), "--dry-run",
            "--pointcloud-dir"]
    assert publish_nira.main(base + [str(clouds)]) == 0
    out = capsys.readouterr().out
    assert "m.las.rsInfo" in names(json.loads(out[:out.index("command:")]))
    with pytest.raises(SystemExit, match="not a directory.*pointcloud-dir"):
        publish_nira.main(base + [str(tmp_path / "absent")])


def test_the_dry_run_prints_on_a_cp1252_console(tmp_path, monkeypatch):
    """The asset name and the niraclient path are printed verbatim."""
    forbid_subprocess(monkeypatch)
    folder = nira_dir(tmp_path)
    console = io.TextIOWrapper(io.BytesIO(), encoding="cp1252",
                               errors="strict")
    monkeypatch.setattr(sys, "stdout", console)
    assert publish_nira.main(["--name", "\u6f5c\u6c34 hull", "--dir",
                              str(folder), "--dry-run"]) == 0
    console.flush()
    printed = console.buffer.getvalue().decode("ascii")
    assert "asset create \\u6f5c\\u6c34 hull photogrammetry" in printed


def test_there_is_no_flag_that_bypasses_a_refusal():
    """Every option the command line takes, by name: one more is a decision
    to make here, not something a help-text search can miss."""
    options = {flag for action in publish_nira._parser()._actions
               for flag in action.option_strings}
    assert options == {
        "-h", "--help", "--name", "--dir", "--pointcloud-dir",
        "--niraclient", "--wait", "--preset", "--pointcloud-preset", "--crs",
        "--flight-log", "--dry-run"}
