"""The export oracle: a sidecar's echo against the preset that made it.

RealityScan exits 0 while applying no setting, so the ``<ModelExport>`` tag of
the ``.rsInfo`` - its own echo of what it used - is the only proof of what an
export did. Every case here is something that went out, or nearly did:

- NA167 H2075 (2026-10-01): 61 components exported as coordinate type 0, the
  local scene frame, under a valid ``epsg:32653`` label. The sidecar text
  below is the real one;
- NA165 H2060 (2026-09-01): type 3, Earth-centred vertices under a stale UTM
  label;
- NA168 H2080 (2026-08-31): type 2 through a DCC transformation preset,
  rotated ``-90 -90 0``, vertices ~350 km from the site;
- the export-frame probe (FINDINGS 2026-10-02): what a type 2 export with
  zero rotation really writes, and that every NA167 alignment is
  georeferenced under zone 53 SOUTH. The matrix, sidecar and preset text
  below are the probe's own, verbatim; the one synthetic offset is that
  matrix moved into the right hemisphere, which no NA167 export can produce.

Hermetic: the sidecars, presets and model files are written into
``tmp_path``; no RealityScan, no network, no registry, and nothing read from
the NA167 folder.
"""
import io
import json
import os
import struct
import sys
import zlib

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("numpy")
pytest.importorskip("pyproj")

from modules import export_oracle as oracle  # noqa: E402
from modules.export_oracle import (  # noqa: E402
    ExportOracleError, Finding, as_bool, unreal_readiness, verify_dir,
    verify_export)

UTM53 = "epsg:32653 - WGS 84 / UTM zone 53N"
IDENTITY = "1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"

# The envelope of the NA167 H2075 dive, from its own flight log
# (raw/nav/flight_log_53N.txt, every row read 2026-10-02).
NA167_NAV = {"east": (383540.755388, 384311.665131),
             "north": (627037.037624, 628000.016275),
             "alt": (-1325.166482, -968.15514)}

# The REAL transformToModel of every type 2 export of component 048 in the
# export-frame probe - a_obj_t2_r0, a_fbx_t2_r0, a_ply_t2_r0, a_las_t2_r0 and
# each part of d_obj_parts_t2 and d_fbx_parts_t2 - verbatim. Its northing is
# 10,000,000 m low: the alignment was georeferenced under 53 SOUTH.
NA167_SHIFT = ("1 0 0 383676.587746766 0 1 0 -9372945.93447618 "
               "0 0 1 -1246.13599098753 0 0 0 1")
NA167_OFFSET = (383676.587746766, -9372945.93447618, -1246.13599098753)

# The one synthetic offset: the real one as option (A) of FINDINGS
# 2026-10-02 would write it, northing 10,000,000 m up - inside the nav, 17 m
# from its southern edge. The probe could not produce it, and an export
# that PASSES needs it.
SITE = (383676.587746766, 627054.06552382, -1246.13599098753)
SHIFT = NA167_SHIFT.replace("-9372945.93447618", "627054.06552382")
assert SHIFT != NA167_SHIFT

# The real NA168 H2080 sidecar matrix, verbatim: type 2, rotated -90 -90 0.
NA168_MATRIX = ("0 0 1 348355.8364815 1 0 0 396321.994618801 "
                "0 1 0 -587.41083970014 0 0 0 1")

# The probe's a_obj_t2_r90 matrix, verbatim: the same offset, permuted by a
# -90 -90 0 rotation.
NA167_ROTATED = ("0 0 1 383676.587746766 1 0 0 -9372945.93447618 "
                 "0 1 0 -1246.13599098753 0 0 0 1")

# The NA168 H2080 nav envelope: another dive, for the misses that are not a
# hemisphere.
NA168_NAV = {"east": (348265.0, 349295.2), "north": (396250.0, 396914.1),
             "alt": (-1030.9, -532.1)}

# The probe's cases/a_obj_t2_r0/NA167_H2075_048.obj.rsInfo, verbatim but for
# <CalibrationExportSettings> (undistortion, nothing about the export).
REAL_T2_SIDECAR = """\
<Model globalCoordinateSystem="+proj=utm +zone=53 +datum=WGS84 +units=m +no_defs"
   globalCoordinateSystemName="epsg:32653 - WGS 84 / UTM zone 53N" exportCoordinateSystemType="2"
   componentId="{0033F17D-B8D8-4552-8102-0A8E3C4C2E5A}">
  <globalCoordinateSystemWkt>PROJCS["WGS_1984_UTM_Zone_53N",GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",0.0],PARAMETER["Central_Meridian",135.0],PARAMETER["Scale_Factor",0.9996],PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]</globalCoordinateSystemWkt>
  <transformToModel>1 0 0 383676.587746766 0 1 0 -9372945.93447618 0 0 1 -1246.13599098753 0 0 0 1</transformToModel>
  <Header magic="5786959" version="2"/>
</Model>
<ModelExport exportBinary="1" exportInfoFile="1" exportVertices="1" exportVertexColors="2"
   exportVertexColorSpace="1" exportVertexNormals="0" exportTriangles="1"
   exportTriangleStrips="0" meshColor="1 1 1" tileType="2" exportTextureAlpha="0"
   exportToOneTexture="0" embedTextures="0" shrinkTextures="0" oneTextureMaxSide="8192"
   oneTextureUsePow2TexSide="1" exportCoordinateSystemType="2" settingsAnchor="0 0 0"
   settingsRotation="0 0 0" settingsScale="1 1 1" normalSpace="2" normalRange="0"
   normalFlip="0 1 0" formatAndVersionUID="obj 000 " exportModelByParts="0"
   exportRandomPartColor="0" exportCameras="0" exportCamerasAsModelPart="0"
   exportMaterials="0" numberAsciiFormatting="2" authorComment="" exportedLayerCount="2"
   classificationLayer="-1" moreDetails="">
  <Header magic="5786949" version="6"/>
  <Layer0 type="5" textureLayerIndex="0" textureWicContainerFormat="{19E4A5AA-5662-4FC5-A0C0-1758028E1057}"
     textureWicPixelFormat="{6FDDC324-4E03-4BFE-B185-3D77768DC90C}" textureExtension="jpg"
     mapQualityToColor="0"/>
  <Layer1 type="1" textureLayerIndex="0" textureWicContainerFormat="{19E4A5AA-5662-4FC5-A0C0-1758028E1057}"
     textureWicPixelFormat="{6FDDC324-4E03-4BFE-B185-3D77768DC90C}" textureExtension="jpg"
     mapQualityToColor="0"/>
</ModelExport>
"""
assert NA167_SHIFT in REAL_T2_SIDECAR

# The keys of the probe's presets/a_obj_t2_r0.xml that the oracle compares,
# with the values it gave them: the owner's GUI export of the dialog with
# rotation 0/0, transformation preset Custom and by-parts off.
REAL_T2_PRESET = {
    "MvsExportcoordinatesystemtype": "2",
    "MvsExportRotationX": "0.0", "MvsExportRotationY": "0.0",
    "MvsExportRotationZ": "0.0",
    "MvsExportScaleX": "1.0", "MvsExportScaleY": "1.0",
    "MvsExportScaleZ": "1.0",
    "MvsExportMoveX": "0.0", "MvsExportMoveY": "0.0", "MvsExportMoveZ": "0.0",
    "MvsMeshExportByParts": "false",
    "MvsMeshExportNormals": "false",
    "MvsMeshExportNumberFormat": "2",
    "MvsMeshExportNumberFormatAllowed": "-1",
    "MvsMeshExportTileType": "2",
    "MvsMeshExportTexturing": "-1",
    "MvsMeshExportTexturing_Color8_0": "-1",
    "MvsMeshExportTexturing_Normal_0": "false",
    "MvsMeshExportTexturing_Unwrap_0": "-1",
    "MvsMeshExportInfoFile": "true",
}

# The header bounds of the probe's a_las_t1_r0/NA167_H2075_048.las (type 1,
# read 2026-10-02): the cloud at 84.3 S.
NA167_LAS_T1_BOX = ((383674.02266206976, -9372948.118246602,
                     -1248.178895126097),
                    (383679.25420370337, -9372944.192467378,
                     -1244.4551085336134))

LAYER = ('  <Layer%d type="%s" textureLayerIndex="0" '
         'textureWicContainerFormat="{19E4A5AA-5662-4FC5-A0C0-1758028E1057}"\n'
         '     textureWicPixelFormat="{6FDDC324-4E03-4BFE-B185-3D77768DC90C}" '
         'textureExtension="%s"\n     mapQualityToColor="0"/>\n')


def sidecar_text(cs_type="2", echo_type="same", matrix=SHIFT,
                 rotation="0 0 0", scale="1 1 1", anchor="0 0 0",
                 by_parts="1", normals="0", number="2", tile="2",
                 layers=(("1", "jpg"),), layer_count="auto", crs_name=UTM53,
                 fmt="obj", echo=True, element="auto"):
    """A sidecar in the layout RealityScan 2.2.0.119430 wrote on NA167.

    Attribute names, order and the sibling-tag structure are the real
    file's (REAL_T2_SIDECAR); the arguments are the values a preset moves,
    and the defaults are what the Nira profile echoes - by parts, no
    normals, number format 2, UDIM tiles, the colour layer alone. ``None``
    drops an attribute. The matrix is a <transformToModel> element on a type
    2 sidecar and an attribute otherwise, as the probe found them.
    """
    def attr(name, value):
        return "" if value is None else ' %s="%s"' % (name, value)

    if echo_type == "same":
        echo_type = cs_type
    if layer_count == "auto":
        layer_count = str(len(layers))
    if element == "auto":
        element = cs_type == "2"
    text = ('<Model globalCoordinateSystem="+proj=utm +zone=53 +datum=WGS84 '
            '+units=m +no_defs"\n  ' + attr("globalCoordinateSystemName",
                                            crs_name)
            + attr("exportCoordinateSystemType", cs_type) + "\n  "
            + ("" if element else attr("transformToModel", matrix))
            + ' componentId="{0033F17D-B8D8-4552-8102-0A8E3C4C2E5A}">\n'
            '  <globalCoordinateSystemWkt>PROJCS["WGS_1984_UTM_Zone_53N"]'
            '</globalCoordinateSystemWkt>\n'
            + ("  <transformToModel>%s</transformToModel>\n" % matrix
               if element and matrix is not None else "")
            + '  <Header magic="5786959" version="2"/>\n</Model>\n')
    if echo:
        text += ('<ModelExport exportBinary="1" exportInfoFile="1" '
                 'exportVertices="1" exportVertexColors="2"\n  '
                 + attr("exportVertexNormals", normals)
                 + ' exportTriangles="1"' + attr("tileType", tile)
                 + ' exportToOneTexture="0"'
                 + attr("exportCoordinateSystemType", echo_type) + "\n  "
                 + attr("settingsAnchor", anchor)
                 + attr("settingsRotation", rotation)
                 + attr("settingsScale", scale)
                 + ' normalSpace="2" formatAndVersionUID="%s 000 "\n  ' % fmt
                 + attr("exportModelByParts", by_parts)
                 + ' exportMaterials="0"'
                 + attr("numberAsciiFormatting", number)
                 + attr("exportedLayerCount", layer_count)
                 + ' classificationLayer="-1" moreDetails="">\n'
                 '  <Header magic="5786949" version="6"/>\n'
                 + "".join(LAYER % (index, code, extension)
                           for index, (code, extension) in enumerate(layers))
                 + "</ModelExport>\n")
    text += '<CalibrationExportSettings undistortDownscaleFactor="0"/>\n'
    return text


# The keys the Nira profile (shifted, by parts) names, with its values: the
# probe preset above with by-parts on and only the colour layer, which is
# what the probe's d_obj_parts_t2 and e_obj_layers_c asked for.
SHIFTED_PRESET = dict(
    REAL_T2_PRESET,
    MvsMeshExportByParts="true",
    MvsMeshExportTexturing_Color8_0="true",
    MvsMeshExportTexturing_Unwrap_0="false")

# The values of the three presets that wrote the NA167 exports, for the keys
# the oracle compares (Metadata/ModelExportParamsObj.xml, ..Obj_Metric.xml,
# ..PLY_DensePoints.xml as they stood on 2026-10-01). None of them names the
# unwrap layer; the PLY preset names no layer and no number format.
NA167_OBJ_PRESET = {
    "MvsExportcoordinatesystemtype": "0",
    "MvsExportRotationX": "0.0", "MvsExportRotationY": "0.0",
    "MvsExportRotationZ": "0.0",
    "MvsExportScaleX": "100.0", "MvsExportScaleY": "100.0",
    "MvsExportScaleZ": "100.0",
    "MvsExportMoveX": "0.0", "MvsExportMoveY": "0.0", "MvsExportMoveZ": "0.0",
    "MvsMeshExportByParts": "0",
    "MvsMeshExportNormals": "true",
    "MvsMeshExportNumberFormat": "5",
    "MvsMeshExportNumberFormatAllowed": "-1",
    "MvsMeshExportTileType": "0",
    "MvsMeshExportTexturing": "true",
    "MvsMeshExportTexturing_Color8_0": "true",
    "MvsMeshExportTexturing_Normal_0": "true",
}
NA167_METRIC_PRESET = dict(NA167_OBJ_PRESET, MvsExportScaleX="1.0",
                           MvsExportScaleY="1.0", MvsExportScaleZ="1.0")
NA167_LAS_PRESET = {
    "MvsExportcoordinatesystemtype": "0",
    "MvsExportRotationX": "0.0", "MvsExportRotationY": "0.0",
    "MvsExportRotationZ": "0.0",
    "MvsExportScaleX": "1.0", "MvsExportScaleY": "1.0",
    "MvsExportScaleZ": "1.0",
    "MvsExportMoveX": "0.0", "MvsExportMoveY": "0.0", "MvsExportMoveZ": "0.0",
    "MvsMeshExportByParts": "0",
    "MvsMeshExportNormals": "true",
    "MvsMeshExportNumberFormatAllowed": "0",
    "MvsMeshExportTexturing": "0",
}
NA167_LAYERS = (("5", "png"), ("1", "jpg"), ("2", "jpg"))


def na167_sidecar(scale="100 100 100", matrix=None):
    """What the NA167 OBJ presets wrote: type 0, three layers, by-parts off."""
    if matrix is None:
        matrix = ("0.01 0 0 0 0 0.01 0 0 0 0 0.01 0 0 0 0 1"
                  if scale == "100 100 100" else IDENTITY)
    return sidecar_text(cs_type="0", matrix=matrix, scale=scale,
                        by_parts="0", normals="1", number="5", tile="0",
                        layers=NA167_LAYERS)


def write(tmp_path, name, content):
    path = tmp_path / name
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


# A box a few metres across at SITE: where a type 1 cloud of the site is.
SITE_BOX = (tuple(v - 2.5 for v in SITE), tuple(v + 2.5 for v in SITE))


# The LASF_Projection records RealityScan writes into every georeferenced
# LAS (relabel proof 2026-10-03 under 32753, probe a_las_t1_r0 under 32653,
# read with struct): a GeoKeyDirectory 1.1 of a user-defined transverse
# Mercator on WGS 84 in metres, and its GeoDoubleParams - latitude of
# origin, central meridian, scale, false easting, false northing (0.0 under
# 53N, 10000000.0 under 53S). A LAS reader places the points by these, never
# by the sidecar (export_oracle._check_las_crs).
LAS_GEOKEYS = (1, 1, 0, 11,
               1024, 0, 1, 1, 2048, 0, 1, 4326, 3072, 0, 1, 32767,
               3074, 0, 1, 32767, 3075, 0, 1, 1, 3076, 0, 1, 9001,
               3080, 34736, 1, 1, 3081, 34736, 1, 0, 3082, 34736, 1, 3,
               3083, 34736, 1, 4, 3092, 34736, 1, 2)


def las_vlr(record, description, data, user=b"LASF_Projection"):
    return struct.pack("<H16sHH32s", 0, user, record, len(data),
                       description.encode("ascii")) + data


def las_vlrs(false_northing=0.0, central_meridian=135.0, keys=LAS_GEOKEYS):
    """The two records, as RealityScan writes them for UTM zone 53 (or the
    zone whose central meridian is given)."""
    return [las_vlr(34735, "Georeferencing Information",
                    struct.pack("<%dH" % len(keys), *keys)),
            las_vlr(34736, "Double Param Array",
                    struct.pack("<5d", 0.0, central_meridian, 0.9996,
                                500000.0, false_northing))]


def las(points=2, minor=2, compressed=False, cut=0, box=SITE_BOX,
        vlrs=None, encoding=0):
    """A LAS file as far as anything here reads it: the public header block,
    its VLRs (`vlrs`, by default the 53N georeferencing RealityScan writes),
    then `points` records of point format 2 at 26 bytes each - the layout of
    NA167_H2075_048.las (version 1.2, 227-byte header). `box` is the
    (low, high) its header declares, at bytes 179-226 as max/min pairs.
    `cut` drops bytes from the end; LAS 1.4 keeps its count in the 64-bit
    field. `encoding` is the global encoding (bit 4: the coordinate system
    is WKT)."""
    vlrs = las_vlrs() if vlrs is None else list(vlrs)
    size = 375 if minor >= 4 else 227
    head = bytearray(size)
    head[:4] = b"LASF"
    struct.pack_into("<H", head, 6, encoding)
    head[24:26] = bytes((1, minor))
    struct.pack_into("<HII", head, 94, size,
                     size + sum(len(vlr) for vlr in vlrs), len(vlrs))
    head[104] = 2 | (0x80 if compressed else 0)
    struct.pack_into("<H", head, 105, 26)
    low, high = box
    struct.pack_into("<6d", head, 179, high[0], low[0], high[1], low[1],
                     high[2], low[2])
    if minor >= 4:
        struct.pack_into("<Q", head, 247, points)
    else:
        struct.pack_into("<I", head, 107, points)
    return bytes(head) + b"".join(vlrs) + bytes(points * 26 - cut)


def node(name, *children, props=b"", count=None):
    """One binary-FBX node record, as a function of where it is placed: its
    first field is the ABSOLUTE offset of its end."""
    def build(start, wide):
        head = 25 if wide else 13
        inner_start = start + head + len(name) + len(props)
        inner = b""
        for child in children:
            inner += child(inner_start + len(inner), wide)
        if children:
            inner += bytes(head)
        counted = (1 if props else 0) if count is None else count
        return (struct.pack("<QQQB" if wide else "<IIIB",
                            inner_start + len(inner), counted, len(props),
                            len(name)) + name + props + inner)
    return build


def fbx(*records, version=7400):
    """A binary FBX: header, top-level records, closing record, footer."""
    wide = version >= 7500
    body = b"Kaydara FBX Binary  \x00\x1a\x00" + struct.pack("<I", version)
    for record in records:
        body += record(len(body), wide)
    return body + bytes(25 if wide else 13) + b"\xfa\xbc\xab\x09footer"


def fbx_string(text):
    return b"S" + struct.pack("<I", len(text)) + text


def fbx_ints(values, compress=True):
    raw = struct.pack("<%di" % len(values), *values)
    stored = zlib.compress(raw) if compress else raw
    return (b"i" + struct.pack("<III", len(values), int(compress),
                               len(stored)) + stored)


def fbx_part(triangles, pages=(), version=7400, compress=True):
    """An FBX as the FBX SDK lays one out: a Geometry whose
    PolygonVertexIndex closes each triangle with a negative index, and one
    Material and one Texture per texture page."""
    indices = [value for face in range(triangles)
               for value in (3 * face, 3 * face + 1, -(3 * face + 2) - 1)]
    objects = [node(b"Geometry",
                    node(b"Vertices", props=b"d" + bytes(12)),
                    node(b"PolygonVertexIndex",
                         props=fbx_ints(indices, compress)))]
    for page in pages:
        name = page.encode("ascii")
        objects.append(node(b"Material",
                            props=fbx_string(b"Material::" + name)))
        objects.append(node(
            b"Texture",
            node(b"FileName", props=fbx_string(b"D:\\exports\\fbx\\" + name)),
            node(b"RelativeFilename", props=fbx_string(name))))
    return fbx(node(b"FBXHeaderExtension",
                    node(b"Creator", props=fbx_string(b"synthetic"))),
               node(b"Objects", *objects),
               node(b"Connections"), version=version)


def write_preset(tmp_path, values=None, name="preset.xml", **changes):
    """A params XML; a keyword set to None drops that key."""
    merged = dict(SHIFTED_PRESET if values is None else values)
    for key, value in changes.items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = value
    body = "".join('  <entry key="%s" value="%s"/>\n' % item
                   for item in merged.items())
    return write(tmp_path, name,
                 "<Configuration>\n%s</Configuration>\n" % body)


def check(tmp_path, text=None, preset="default", name="m.obj.rsInfo",
          model=None, **kwargs):
    """verify_export on one sidecar; `model` is the content of the file it
    describes, written beside it (a type 1 sidecar is judged by it)."""
    sidecar = write(tmp_path, name, sidecar_text() if text is None else text)
    if model is not None:
        write(tmp_path, name[:-len(".rsInfo")], model)
    if preset == "default":
        preset = write_preset(tmp_path)
    return verify_export(sidecar, preset, **kwargs)


def codes(findings, severity):
    return {finding.code for finding in findings
            if finding.severity == severity}


def message(findings, code):
    return next(finding.message for finding in findings
                if finding.code == code)


# --------------------------------------------------------------------------
# The positive path, and the real evidence
# --------------------------------------------------------------------------

def test_a_clean_shifted_export_passes_every_check(tmp_path):
    findings = check(tmp_path, crs="epsg:32653", nav_envelope=NA167_NAV)
    assert {finding.severity for finding in findings} == {"OK"}
    assert {"type", "crs", "rotation", "scale", "by-parts", "normals",
            "number-format", "tile-type", "layer", "transform"} <= codes(
        findings, "OK")
    assert all(isinstance(finding, Finding) for finding in findings)


def test_the_real_probe_export_is_refused_only_for_the_hemisphere(tmp_path):
    """The probe's a_obj_t2_r0 against the preset that wrote it: every
    setting the oracle compares agrees, now that each pairing is OBSERVED
    and would block - and the export is still refused, for the one thing
    that is wrong with it: NA167 is georeferenced under zone 53 SOUTH."""
    for envelope in (None, NA167_NAV):
        findings = check(tmp_path, REAL_T2_SIDECAR,
                         write_preset(tmp_path, REAL_T2_PRESET),
                         name="NA167_H2075_048.obj.rsInfo", crs="epsg:32653",
                         nav_envelope=envelope, expect_type="2")
        assert codes(findings, "BLOCK") == {oracle.HEMISPHERE_CODE}
        assert codes(findings, "WARN") == set()
        assert {"type", "crs", "rotation", "scale", "anchor", "by-parts",
                "normals", "number-format", "tile-type", "layer",
                "rotation-neutral", "scale-neutral"} <= codes(findings, "OK")
        said = message(findings, oracle.HEMISPHERE_CODE)
        assert said.startswith(
            "The offset NA167_H2075_048.obj.rsInfo records (east "
            "383676.588, north -9372945.934, Z -1246.136) lies in the wrong "
            "hemisphere.")
        assert "it sits at 84.306 S, 124.440 E" in said
        assert "+10,000,000 m of northing" in said
        assert "puts it at 5.672 N, 133.950 E" in said
        assert ("cameras' zone 53 NORTH coordinates were imported under a "
                "zone 53 SOUTH coordinate system (EPSG:32753)") in said
        assert "(A) export with the project and output coordinate systems " \
            "pinned to EPSG:32753 and relabel the result EPSG:32653" in said
        assert "(B) import the flight log into the alignment again" in said
        assert "FINDINGS.md 2026-10-02" in said
        # A diagnosis, never a correction - and no re-export, which would
        # write the same offset again.
        assert "not a correction" in said
        assert oracle.MESH_PRESET not in said and "Re-export" not in said
    assert ("nav envelope" in said) and "padded 25 m" in said


def test_the_na167_export_is_blocked_as_local(tmp_path):
    """The incident: a valid CRS label, an identity matrix, type 0."""
    findings = check(tmp_path, na167_sidecar("1 1 1"),
                     write_preset(tmp_path, NA167_METRIC_PRESET),
                     crs="epsg:32653", nav_envelope=NA167_NAV)
    assert codes(findings, "BLOCK") == {"type-local"}
    text = message(findings, "type-local")
    assert "Grid plane" in text and oracle.MESH_PRESET in text


def test_the_remedy_names_the_preset_of_the_format_refused(tmp_path):
    """ExportDeliverables verifies its fbx/ folder (the Unreal profile)
    with no remedy of its own, so the oracle's answers it. It named the
    one-file OBJ preset for an FBX (integration, step 6)."""
    for name, wanted, unwanted in (
            ("m.fbx.rsInfo", (oracle.cp.UNREAL_PARTS_PRESET,),
             (oracle.MESH_PRESET, oracle.cp.NIRA_PARTS_PRESET)),
            ("m.obj.rsInfo",
             (oracle.MESH_PRESET, oracle.cp.NIRA_PARTS_PRESET),
             (oracle.cp.UNREAL_PARTS_PRESET,))):
        findings = check(tmp_path, sidecar_text(cs_type="0", matrix=IDENTITY),
                         None, name=name)
        text = message(findings, "type-local")
        assert all(preset in text for preset in wanted), name
        assert not any(preset in text for preset in unwanted), name


def test_vertex_colours_are_never_compared_with_the_echo(tmp_path):
    """The probe's coloured PLY and LAS (red/green/blue properties; LAS
    point format 2) both echo exportVertexColors="0" (a_ply_t2_r0,
    a_las_t1_r0, 2026-10-02), so that attribute does not say whether a
    file carries colour. Paired with MvsMeshExportColors=true, the dense
    cloud and the Nira LAS would be refused for colour they have."""
    seen = []
    for echoed in ("0", "2"):
        text = sidecar_text().replace('exportVertexColors="2"',
                                      f'exportVertexColors="{echoed}"')
        for colours in ("true", "false"):
            findings = check(tmp_path, text, write_preset(
                tmp_path, MvsMeshExportColors=colours))
            seen.append(sorted((f.severity, f.code) for f in findings))
    assert all(codes == seen[0] for codes in seen)


def test_the_na167_exports_match_the_presets_that_wrote_them(tmp_path):
    """The OBSERVED pairings, held to the evidence they were read from: the
    same model exported at scale 100 and at scale 1 on the same day."""
    for scale, values in (("100 100 100", NA167_OBJ_PRESET),
                          ("1 1 1", NA167_METRIC_PRESET)):
        findings = check(tmp_path, na167_sidecar(scale),
                         write_preset(tmp_path, values), allow_local=True)
        assert codes(findings, "BLOCK") == set()
        assert {"rotation", "scale", "by-parts", "normals",
                "number-format", "tile-type"} <= codes(findings, "OK")
        # Neither preset names the unwrap key, and the page was written.
        assert [f.subject for f in findings
                if f.code == "preset-key-missing"] == [
            "MvsMeshExportTexturing_Unwrap_0"]


def test_the_na167_las_export_matches_its_preset(tmp_path):
    """LAS echoes exportVertexNormals=0 under a preset asking for normals,
    and number format 5 under a preset that does not name the key."""
    text = sidecar_text(cs_type="0", matrix=IDENTITY, by_parts="0",
                        normals="0", number="5", layers=(), fmt="las")
    findings = check(tmp_path, text,
                     write_preset(tmp_path, NA167_LAS_PRESET),
                     name="m.las.rsInfo", allow_local=True)
    assert codes(findings, "BLOCK") == set()
    assert codes(findings, "WARN") == {"local-frame"}


# --------------------------------------------------------------------------
# Coordinate type
# --------------------------------------------------------------------------

def test_a_local_export_is_accepted_only_when_asked_for(tmp_path):
    findings = check(tmp_path, na167_sidecar(),
                     write_preset(tmp_path, NA167_OBJ_PRESET),
                     allow_local=True)
    assert codes(findings, "BLOCK") == set()
    assert "local-frame" in codes(findings, "WARN")


def test_same_as_xmp_is_blocked_even_when_local_is_allowed(tmp_path):
    findings = check(tmp_path, sidecar_text(cs_type="3", matrix=IDENTITY),
                     write_preset(tmp_path, MvsExportcoordinatesystemtype="3"),
                     allow_local=True)
    assert "type-same-as-xmp" in codes(findings, "BLOCK")
    assert "ECEF" in message(findings, "type-same-as-xmp")


def test_model_and_echo_disagreeing_on_the_type_is_blocked(tmp_path):
    findings = check(tmp_path, sidecar_text(cs_type="2", echo_type="0"))
    assert "type-disagrees" in codes(findings, "BLOCK")


def test_an_echo_without_the_type_disagrees_too(tmp_path):
    findings = check(tmp_path, sidecar_text(cs_type="2", echo_type=None))
    assert "type-disagrees" in codes(findings, "BLOCK")


def test_a_type_the_preset_did_not_ask_for_is_blocked(tmp_path):
    """The silent failure this module exists for: exit 0, setting ignored."""
    findings = check(tmp_path, sidecar_text(cs_type="1", matrix=IDENTITY))
    assert "type-not-applied" in codes(findings, "BLOCK")
    assert "exits 0" in message(findings, "type-not-applied")


def test_expect_type_is_enforced(tmp_path):
    findings = check(tmp_path, preset=None, expect_type="1")
    assert "type-unexpected" in codes(findings, "BLOCK")
    assert "MvsExportcoordinatesystemtype=1" in message(findings,
                                                        "type-unexpected")
    assert "type-unexpected" not in codes(
        check(tmp_path, preset=None, expect_type="2"), "BLOCK")
    findings = check(tmp_path, sidecar_text(cs_type="1", matrix=IDENTITY),
                     None, expect_type="2")
    assert oracle.MESH_PRESET in message(findings, "type-unexpected")


def test_expect_type_holds_even_for_an_allowed_local_export(tmp_path):
    findings = check(tmp_path, na167_sidecar(), None, expect_type="2",
                     allow_local=True)
    assert codes(findings, "BLOCK") == {"type-unexpected"}


def test_a_refused_type_is_reported_once(tmp_path):
    findings = check(tmp_path, na167_sidecar(), None, expect_type="2")
    assert codes(findings, "BLOCK") == {"type-local"}


def test_a_sidecar_with_no_type_is_blocked(tmp_path):
    findings = check(tmp_path, sidecar_text(cs_type=None, echo_type=None))
    assert "type-missing" in codes(findings, "BLOCK")


def test_an_unknown_type_is_blocked(tmp_path):
    findings = check(tmp_path, sidecar_text(cs_type="7"))
    assert "type-unknown" in codes(findings, "BLOCK")


def test_a_preset_that_does_not_name_the_type_is_a_warning(tmp_path):
    findings = check(tmp_path, preset=write_preset(
        tmp_path, MvsExportcoordinatesystemtype=None))
    assert codes(findings, "BLOCK") == set()
    assert "MvsExportcoordinatesystemtype" in [
        f.subject for f in findings if f.code == "preset-key-missing"]


def test_a_point_cloud_is_told_to_use_the_project_output_preset(tmp_path):
    text = sidecar_text(cs_type="0", matrix=IDENTITY, layers=(), fmt="las")
    findings = check(tmp_path, text, None, name="m.las.rsInfo")
    assert oracle.POINTCLOUD_PRESET in message(findings, "type-local")


def test_a_preset_type_that_is_not_a_number_was_not_applied(tmp_path):
    """A value RealityScan cannot have read as a type is never a match."""
    findings = check(tmp_path, preset=write_preset(
        tmp_path, MvsExportcoordinatesystemtype="Custom"))
    assert codes(findings, "BLOCK") == {"type-not-applied"}
    assert "MvsExportcoordinatesystemtype=Custom" in message(
        findings, "type-not-applied")


BLOCKED_SIDECARS = [
    ("type-local", dict(cs_type="0", matrix=IDENTITY), {}),
    ("type-same-as-xmp", dict(cs_type="3", matrix=IDENTITY), {}),
    ("type-missing", dict(cs_type=None, echo_type=None), {}),
    ("type-disagrees", dict(echo_type="0"), {}),
    ("type-unknown", dict(cs_type="7"), {}),
    ("type-unexpected", dict(), {"expect_type": "1"}),
    ("type-unexpected", dict(cs_type="1", matrix=IDENTITY),
     {"expect_type": "2"}),
    ("rotated-export", dict(rotation="-90 -90 0"), {}),
    ("scaled-export", dict(scale="100 100 100"), {}),
    ("rotation-unreadable", dict(rotation=None), {}),
    ("transform-not-identity", dict(cs_type="1"), {}),
    ("transform-not-translation",
     dict(matrix=NA168_MATRIX, rotation="-90 -90 0"), {}),
    ("shift-outside-crs", dict(matrix="1 0 0 9 0 1 0 9 0 0 1 9 0 0 0 1"),
     {}),
]


@pytest.mark.parametrize("code, sidecar, kwargs", BLOCKED_SIDECARS,
                         ids=[row[0] for row in BLOCKED_SIDECARS])
def test_a_caller_with_its_own_preset_supplies_the_remedy(tmp_path, code,
                                                          sidecar, kwargs):
    """publish_nira's preset is not the oracle's. A refusal that named the
    oracle's preset and then the Nira one answered "what do I re-export
    with" twice; so does the --allow-local hint, a flag the publisher does
    not have. With a remedy given, every message carries that and nothing
    of the oracle's own; with '' it carries the cause alone."""
    own = "Re-export with THE CALLER'S PRESET."
    text = sidecar_text(**sidecar)
    theirs = message(check(tmp_path, text, None, remedy=own, **kwargs), code)
    assert theirs.endswith(own)
    bare = message(check(tmp_path, text, None, remedy="", **kwargs), code)
    assert bare == theirs[:-len(own)].rstrip() and bare.endswith(".")
    for said in (theirs, bare):
        assert oracle.MESH_PRESET not in said
        assert oracle.POINTCLOUD_PRESET not in said
        assert "--allow-local" not in said
    ours = message(check(tmp_path, text, None, **kwargs), code)
    assert ours.startswith(bare) and ours != bare


# --------------------------------------------------------------------------
# Settings: OBSERVED pairings block, ASSUMED pairings warn
# --------------------------------------------------------------------------

def test_a_rotation_the_preset_did_not_ask_for_is_blocked(tmp_path):
    findings = check(tmp_path, na167_sidecar(),
                     write_preset(tmp_path, NA167_OBJ_PRESET,
                                  MvsExportRotationX="-90.0"),
                     allow_local=True)
    assert codes(findings, "BLOCK") == {"rotation-not-applied"}


def test_a_scale_the_preset_did_not_ask_for_is_blocked(tmp_path):
    """Obj.xml asks for 100; an echo of 1 1 1 means it was not applied."""
    findings = check(tmp_path, na167_sidecar("1 1 1"),
                     write_preset(tmp_path, NA167_OBJ_PRESET),
                     allow_local=True)
    assert codes(findings, "BLOCK") == {"scale-not-applied"}


def test_a_reordered_rotation_is_a_warning_not_a_block(tmp_path):
    """No export on record tells X from Y, so a reordering cannot be called
    a failure of the export."""
    text = sidecar_text(cs_type="0", matrix=IDENTITY, rotation="0 -90 0")
    findings = check(tmp_path, text,
                     write_preset(tmp_path, MvsExportcoordinatesystemtype="0",
                                  MvsExportRotationX="-90.0"),
                     allow_local=True)
    assert "rotation-order" in codes(findings, "WARN")
    assert codes(findings, "BLOCK") == set()


def test_a_rotated_shifted_export_is_blocked_even_when_the_preset_agrees(
        tmp_path):
    """NA168 H2080: the preset asked for the rotation and got it. Nira and
    Unreal still cannot use the result."""
    text = sidecar_text(rotation="-90 -90 0", matrix=NA168_MATRIX)
    findings = check(tmp_path, text,
                     write_preset(tmp_path, MvsExportRotationX="-90.0",
                                  MvsExportRotationY="-90.0"))
    assert {"rotated-export", "transform-not-translation"} <= codes(
        findings, "BLOCK")
    assert "rotation" in codes(findings, "OK")
    assert "zero rotation" in message(findings, "rotated-export")


def test_a_scaled_shifted_export_is_blocked(tmp_path):
    text = sidecar_text(scale="100 100 100")
    findings = check(tmp_path, text, None)
    assert "scaled-export" in codes(findings, "BLOCK")


@pytest.mark.parametrize("argument, value, code", [
    ("rotation", "-90 -90 0", "rotated-export"),
    ("scale", "100 100 100", "scaled-export"),
])
def test_a_rotated_or_scaled_project_output_export_is_blocked(
        tmp_path, argument, value, code):
    """Type 1 is georeferenced too, and it is the type a point cloud must
    have: publish_nira relies on this to refuse a rotated LAS."""
    text = sidecar_text(cs_type="1", matrix=IDENTITY, layers=(), fmt="las",
                        **{argument: value})
    findings = check(tmp_path, text, None, name="m.las.rsInfo", model=las())
    assert codes(findings, "BLOCK") == {code}
    assert oracle.POINTCLOUD_PRESET in message(findings, code)


@pytest.mark.parametrize("argument, code", [
    ("rotation", "rotation-not-echoed"), ("scale", "scale-not-echoed")])
def test_an_observed_setting_missing_from_the_echo_is_blocked(
        tmp_path, argument, code):
    """Rotation and scale are OBSERVED pairings: with the attribute gone
    nothing shows the preset was applied, and that is not a warning. A local
    export, so the frame check does not get there first."""
    text = sidecar_text(cs_type="0", matrix=IDENTITY, **{argument: None})
    findings = check(tmp_path, text,
                     write_preset(tmp_path, MvsExportcoordinatesystemtype="0"),
                     allow_local=True)
    assert codes(findings, "BLOCK") == {code}
    assert "exits 0" in message(findings, code)


def test_an_observed_setting_that_cannot_be_read_is_blocked(tmp_path):
    text = sidecar_text(cs_type="0", matrix=IDENTITY, scale="1 1")
    findings = check(tmp_path, text,
                     write_preset(tmp_path, MvsExportcoordinatesystemtype="0"),
                     allow_local=True)
    assert codes(findings, "BLOCK") == {"scale-unreadable"}


def test_rotation_is_free_on_an_allowed_local_export(tmp_path):
    text = sidecar_text(cs_type="0", matrix=IDENTITY, rotation="-90 -90 0",
                        scale="100 100 100")
    findings = check(tmp_path, text, None, allow_local=True)
    assert codes(findings, "BLOCK") == set()


def test_an_unreadable_rotation_on_a_georeferenced_export_is_blocked(tmp_path):
    findings = check(tmp_path, sidecar_text(rotation=None), None)
    assert "rotation-unreadable" in codes(findings, "BLOCK")


@pytest.mark.parametrize("argument, value, code", [
    ("by_parts", "0", "by-parts-not-applied"),
    ("normals", "1", "normals-not-applied"),
    ("number", "6", "number-format-not-applied"),
    ("number", "5", "number-format-not-applied"),
    ("tile", "0", "tile-type-not-applied"),
])
def test_an_observed_setting_that_disagrees_is_blocked(tmp_path, argument,
                                                       value, code):
    """By parts, vertex normals, number format and tile type were each seen
    at two or more values in the probe, the echo following the key every
    time (FINDINGS 2026-10-02). A disagreement is a preset that was not
    applied, and RealityScan exits 0 either way."""
    findings = check(tmp_path, sidecar_text(**{argument: value}),
                     crs="epsg:32653")
    assert codes(findings, "BLOCK") == {code}
    assert codes(findings, "WARN") == set()
    assert "exits 0" in message(findings, code)


def test_tile_type_is_compared_only_where_pages_were_written(tmp_path):
    """It names texture pages. A LAS or PLY writes none, and what one echoes
    under a tile type of 2 has not been seen; with no page written there is
    nothing on disk for it to be wrong about."""
    preset = write_preset(tmp_path, MvsMeshExportTexturing_Color8_0="false")
    findings = check(tmp_path, sidecar_text(tile="0", layers=()), preset,
                     crs="epsg:32653")
    assert codes(findings, "BLOCK") == set()
    assert "not compared" in message(findings, "tile-type")


def test_an_assumed_move_that_disagrees_warns(tmp_path):
    findings = check(tmp_path, sidecar_text(anchor="1 2 3"), crs="epsg:32653")
    assert codes(findings, "WARN") == {"anchor-not-applied"}


@pytest.mark.parametrize("cs_type", ["1", "2"])
def test_a_moved_georeferenced_export_is_blocked_even_when_the_preset_agrees(
        tmp_path, cs_type):
    """MvsExportMoveX=50 in a re-dropped preset, echoed as settingsAnchor
    "50 0 0": the pairing compared OK and nothing held the move to zero, so
    the export passed (review 2026-10-02). What a move does to a type 1 or
    2 export is unobserved, and 50 m stays inside the padded nav envelope:
    refused like a rotation or a scale, preset or not."""
    preset = write_preset(tmp_path, MvsExportMoveX="50.0",
                          MvsExportcoordinatesystemtype=cs_type)
    text = sidecar_text(cs_type=cs_type, anchor="50 0 0",
                        matrix=SHIFT if cs_type == "2" else IDENTITY)
    model = ("v 383676.0 627054.0 -1246.0\nv 383677.0 627055.0 -1245.0\n"
             "f 1 2 1\n") if cs_type == "1" else None
    findings = check(tmp_path, text, preset, model=model, crs="epsg:32653",
                     nav_envelope=NA167_NAV)
    assert "anchor" in codes(findings, "OK"), "the echo follows the preset"
    assert codes(findings, "BLOCK") == {"moved-export"}
    said = message(findings, "moved-export")
    assert 'settingsAnchor="50 0 0"' in said and "MvsExportMoveX/Y/Z=0" in said
    # A local export may be moved: it places nothing anyway.
    local = check(tmp_path, sidecar_text(cs_type="0", matrix=IDENTITY,
                                         anchor="50 0 0"),
                  write_preset(tmp_path, MvsExportMoveX="50.0",
                               MvsExportcoordinatesystemtype="0"),
                  allow_local=True)
    assert "moved-export" not in codes(local, "BLOCK")


def test_an_unreadable_move_on_a_georeferenced_export_is_blocked(tmp_path):
    findings = check(tmp_path, sidecar_text(anchor=None), crs="epsg:32653",
                     nav_envelope=NA167_NAV)
    assert "move-unreadable" in codes(findings, "BLOCK")


# The Unreal profile, as ModelExportParamsFBX_Parts.xml sets it: normals off,
# the normal and unwrap layers off - values no FBX was ever exported with.
FBX_PARTS_PRESET = dict(SHIFTED_PRESET,
                        MvsMeshExportTileType="0",
                        MvsMeshExportNumberFormat=None,
                        MvsMeshExportNumberFormatAllowed="0",
                        MvsMeshExportTexturing_Normal_0="false",
                        MvsMeshExportTexturing_Unwrap_0="false")
# What every probe FBX echoed: normals 1, three layers by the dialog's
# default (a_fbx_t2_r0: unwrap, colour, normal), tile type 0, format 5.
FBX_AS_PROBED = dict(fmt="fbx", normals="1", tile="0", number="5",
                     layers=(("5", "png"), ("1", "png"), ("2", "png")))


def test_fbx_normals_and_layers_off_are_assumed_not_observed(tmp_path):
    """Normals off and the layer keys off were seen on OBJ only; every probe
    FBX had normals on and named no layer key. If RealityScan's FBX writer
    ignores them, a BLOCK would refuse every fbx/ folder of every run, with
    a remedy that cannot help (review 2026-10-02). A WARN that says so."""
    preset = write_preset(tmp_path, {k: v for k, v in
                                     FBX_PARTS_PRESET.items()
                                     if v is not None})
    findings = check(tmp_path, sidecar_text(**FBX_AS_PROBED), preset,
                     name="m.fbx.rsInfo", crs="epsg:32653",
                     nav_envelope=NA167_NAV, expect_type="2")
    assert codes(findings, "BLOCK") == set()
    assert {"normals-not-applied", "layer-not-applied"} <= codes(findings,
                                                                  "WARN")
    assert sorted(f.subject for f in findings
                  if f.code == "layer-not-applied") == [
        "MvsMeshExportTexturing_Normal_0", "MvsMeshExportTexturing_Unwrap_0"]
    said = message(findings, "normals-not-applied")
    assert "No FBX export has been seen with MvsMeshExportNormals=false" \
        in said and "FINDINGS.md" in said
    assert "No FBX export" in message(findings, "layer-not-applied")


def test_the_same_disagreement_on_an_obj_still_blocks(tmp_path):
    """On OBJ each was seen both ways (e_obj_layers_*, a_obj_* against the
    NA167 2026-10-01 exports): the per-format rule weakens nothing there."""
    preset = write_preset(tmp_path, {k: v for k, v in
                                     FBX_PARTS_PRESET.items()
                                     if v is not None})
    obj = dict(FBX_AS_PROBED, fmt="obj")
    findings = check(tmp_path, sidecar_text(**obj), preset,
                     crs="epsg:32653", nav_envelope=NA167_NAV)
    assert {"normals-not-applied", "layer-not-applied"} <= codes(findings,
                                                                  "BLOCK")


def test_fbx_normals_on_were_observed_and_still_block(tmp_path):
    """True -> 1 was seen on FBX (a_fbx_*, d_fbx_parts_t2): asking for
    normals and getting none is a preset that was not applied."""
    preset = write_preset(tmp_path, {**{k: v for k, v in
                                        FBX_PARTS_PRESET.items()
                                        if v is not None},
                                     "MvsMeshExportNormals": "true"})
    findings = check(tmp_path, sidecar_text(**dict(FBX_AS_PROBED,
                                                   normals="0")),
                     preset, name="m.fbx.rsInfo", crs="epsg:32653",
                     nav_envelope=NA167_NAV)
    assert "normals-not-applied" in codes(findings, "BLOCK")


def test_gui_boolean_spellings_compare_equal(tmp_path):
    """The GUI writes MvsMeshExportByParts="true" and ticked boxes as -1;
    the echo writes 1."""
    preset = write_preset(tmp_path, MvsMeshExportByParts="true",
                          MvsMeshExportTexturing="-1",
                          MvsMeshExportTexturing_Color8_0="-1",
                          MvsMeshExportNormals="0")
    findings = check(tmp_path, preset=preset, crs="epsg:32653")
    assert {finding.severity for finding in findings} == {"OK"}


def test_an_echo_that_is_not_a_boolean_is_blocked(tmp_path):
    """By parts is an OBSERVED pairing: an echo nobody can read shows
    nothing about whether the preset was applied."""
    findings = check(tmp_path, sidecar_text(by_parts="2"), crs="epsg:32653")
    assert codes(findings, "BLOCK") == {"by-parts-unreadable"}


@pytest.mark.parametrize("argument, code", [
    ("by_parts", "by-parts-not-echoed"), ("normals", "normals-not-echoed"),
    ("number", "number-format-not-echoed"), ("tile", "tile-type-not-echoed"),
])
def test_an_observed_attribute_missing_from_the_echo_is_blocked(
        tmp_path, argument, code):
    findings = check(tmp_path, sidecar_text(**{argument: None}),
                     crs="epsg:32653")
    assert codes(findings, "BLOCK") == {code}


def test_a_preset_key_that_is_not_named_is_a_warning(tmp_path):
    preset = write_preset(tmp_path, MvsMeshExportByParts=None,
                          MvsExportScaleZ=None)
    findings = check(tmp_path, preset=preset, crs="epsg:32653")
    assert codes(findings, "WARN") == {"preset-key-missing"}
    assert sorted(f.subject for f in findings
                  if f.code == "preset-key-missing") == [
        "MvsExportScaleZ", "MvsMeshExportByParts"]
    assert "governs only the keys it names" in message(
        findings, "preset-key-missing")


def test_a_partly_named_triple_is_still_held_to_the_keys_it_names(tmp_path):
    """A preset naming X and Y but not Z used to skip the whole triple: a
    scale-100, rotated export under ScaleX=ScaleY=1 and RotationX=RotationY=0
    came back as WARNs only. The local profile is where it bites - on types
    1 and 2 the frame check blocks rotation and scale on its own."""
    text = sidecar_text(cs_type="0", matrix=IDENTITY, rotation="-90 -90 0",
                        scale="100 100 100")
    preset = write_preset(tmp_path, MvsExportcoordinatesystemtype="0",
                          MvsExportRotationZ=None, MvsExportScaleZ=None)
    findings = check(tmp_path, text, preset, allow_local=True)
    assert codes(findings, "BLOCK") == {"rotation-not-applied",
                                        "scale-not-applied"}
    said = message(findings, "scale-not-applied")
    assert "MvsExportScaleX=1.0, MvsExportScaleY=1.0 but" in said
    assert sorted(f.subject for f in findings
                  if f.code == "preset-key-missing") == [
        "MvsExportRotationZ", "MvsExportScaleZ"]


def test_a_partly_named_triple_that_matches_is_ok_for_what_it_names(tmp_path):
    text = sidecar_text(cs_type="0", matrix=IDENTITY, scale="1 1 100")
    preset = write_preset(tmp_path, MvsExportcoordinatesystemtype="0",
                          MvsExportScaleZ=None)
    findings = check(tmp_path, text, preset, allow_local=True)
    assert codes(findings, "BLOCK") == set()
    assert "scale" in codes(findings, "OK")
    # Named on other axes than the echo shows them: still only a reordering.
    text = sidecar_text(cs_type="0", matrix=IDENTITY, scale="100 1 1")
    preset = write_preset(tmp_path, MvsExportcoordinatesystemtype="0",
                          MvsExportScaleX="1.0", MvsExportScaleY="100.0",
                          MvsExportScaleZ=None)
    findings = check(tmp_path, text, preset, allow_local=True)
    assert codes(findings, "BLOCK") == set()
    assert "scale-order" in codes(findings, "WARN")


def test_no_preset_is_said_out_loud(tmp_path):
    findings = check(tmp_path, preset=None, crs="epsg:32653")
    assert codes(findings, "WARN") == {"preset-not-compared"}
    assert codes(findings, "BLOCK") == set()


def test_text_given_for_a_sidecar_is_judged_instead_of_the_file(tmp_path):
    # modules.hemisphere_relabel has a relabel judged BEFORE it writes it,
    # so one the oracle would refuse changes nothing on disk.
    sidecar = write(tmp_path, "m.obj.rsInfo", sidecar_text())
    on_disk = sidecar.read_bytes()
    assert codes(verify_export(sidecar, None, crs="epsg:32653",
                               nav_envelope=NA167_NAV), "BLOCK") == set()
    judged = verify_export(sidecar, None, crs="epsg:32653",
                           nav_envelope=NA167_NAV,
                           rsinfo_text=sidecar_text(matrix=NA167_SHIFT))
    assert oracle.HEMISPHERE_CODE in codes(judged, "BLOCK")
    assert sidecar.read_bytes() == on_disk


def test_a_folder_no_relabel_touched_carries_no_relabel_finding(tmp_path):
    # The relabel findings themselves are tested with the tool that writes
    # their record (testing/test_hemisphere_relabel.py).
    sidecar = write(tmp_path, "m.obj.rsInfo", sidecar_text())
    write(tmp_path, "m.obj", "# 3 vertices, 1 faces\nv 0 0 0\nv 1 0 0\n"
          "v 0 1 0\nf 1 2 3\n")
    assert oracle.relabel_findings([sidecar]) == []
    result = verify_dir(tmp_path, crs="epsg:32653", nav_envelope=NA167_NAV)
    assert result["ok"]
    assert not [finding for entry in result["files"]
                for finding in entry["findings"]
                if finding["code"].startswith("relabel")]


@pytest.mark.parametrize("text, expected", [
    ("true", True), ("TRUE", True), ("false", False), ("-1", True),
    ("0", False), ("1", True), ("0x1", True), ("0x0", False), ("1.0", True),
    ("0.0", False), (" -1 ", True),
])
def test_boolean_spellings(text, expected):
    assert as_bool(text) is expected


@pytest.mark.parametrize("text", ["2", "yes", "", "Custom", "0x2"])
def test_a_value_that_is_not_a_boolean_raises(text):
    with pytest.raises(ValueError, match="boolean"):
        as_bool(text)


# --------------------------------------------------------------------------
# Layers
# --------------------------------------------------------------------------

@pytest.mark.parametrize("layers, key", [
    ((("5", "jpg"), ("1", "jpg")), "MvsMeshExportTexturing_Unwrap_0"),
    ((("1", "jpg"), ("2", "jpg")), "MvsMeshExportTexturing_Normal_0"),
], ids=["unwrap", "normal"])
def test_a_layer_written_against_its_switch_is_blocked(tmp_path, layers,
                                                       key):
    """Each layer key was seen on and off in the probe (e_obj_layers_c, _n,
    _u, _nu, _cn), and a layer switched off was never written. One that was
    is a preset that was not applied - and its pages are dead weight in a
    Nira upload."""
    findings = check(tmp_path, sidecar_text(layers=layers), crs="epsg:32653")
    assert codes(findings, "BLOCK") == {"layer-not-applied"}
    assert [f.subject for f in findings
            if f.code == "layer-not-applied"] == [key]
    assert "exits 0" in message(findings, "layer-not-applied")


def test_a_layer_asked_for_and_not_written_is_a_warning(tmp_path):
    """Not proof the preset failed: the probe's untextured HighPoly_Raw
    (d_obj_parts_t2) wrote no layer under a preset asking for colour and
    unwrap. The model, not the preset, can lack a layer."""
    findings = check(tmp_path, sidecar_text(layers=()), crs="epsg:32653")
    assert codes(findings, "BLOCK") == set()
    assert [f.subject for f in findings if f.code == "layer-not-written"] == [
        "MvsMeshExportTexturing_Color8_0"]
    assert "HighPoly_Raw" in message(findings, "layer-not-written")


def test_texturing_switched_off_expects_no_layer(tmp_path):
    """The master switch alone was off only for LAS and PLY, which write no
    texture anyway: what it does to a mesh is assumed, so it warns."""
    preset = write_preset(tmp_path, MvsMeshExportTexturing="0",
                          MvsMeshExportTexturing_Color8_0=None,
                          MvsMeshExportTexturing_Normal_0=None,
                          MvsMeshExportTexturing_Unwrap_0=None)
    assert codes(check(tmp_path, sidecar_text(layers=()), preset,
                       crs="epsg:32653"), "WARN") == set()
    findings = check(tmp_path, sidecar_text(), preset, crs="epsg:32653")
    assert codes(findings, "WARN") == {"layer-not-applied"}
    assert codes(findings, "BLOCK") == set()
    # A layer key that asks, under a master switch that is off: the same.
    preset = write_preset(tmp_path, MvsMeshExportTexturing="0")
    findings = check(tmp_path, sidecar_text(), preset, crs="epsg:32653")
    assert codes(findings, "BLOCK") == set()
    assert "under MvsMeshExportTexturing=0" in message(findings,
                                                       "layer-not-applied")


def test_a_layer_key_that_is_not_a_boolean_is_reported(tmp_path):
    preset = write_preset(tmp_path, MvsMeshExportTexturing_Normal_0="maybe")
    findings = check(tmp_path, preset=preset, crs="epsg:32653")
    assert codes(findings, "WARN") == {"layer-unreadable"}


def test_a_layer_count_that_disagrees_with_the_tags_is_blocked(tmp_path):
    findings = check(tmp_path, sidecar_text(layer_count="3"), None)
    assert "layers-inconsistent" in codes(findings, "BLOCK")


def test_a_missing_layer_count_is_a_warning(tmp_path):
    findings = check(tmp_path, sidecar_text(layer_count=None),
                     crs="epsg:32653")
    assert codes(findings, "WARN") == {"layers-uncounted"}


def test_an_unknown_layer_code_is_a_warning(tmp_path):
    text = sidecar_text(layers=(("1", "jpg"), ("9", "exr")))
    findings = check(tmp_path, text, crs="epsg:32653")
    assert codes(findings, "WARN") == {"layer-unknown"}


# --------------------------------------------------------------------------
# CRS label
# --------------------------------------------------------------------------

def test_a_missing_crs_label_is_blocked(tmp_path):
    findings = check(tmp_path, sidecar_text(crs_name=None), None)
    assert "crs-missing" in codes(findings, "BLOCK")


def test_a_crs_other_than_the_dive_crs_is_blocked(tmp_path):
    """NA165: the project held three CRS entries and exported the wrong one."""
    findings = check(tmp_path, crs="epsg:32702")
    assert codes(findings, "BLOCK") == {"crs-mismatch"}
    assert "-setOutputCoordinateSystem" in message(findings, "crs-mismatch")


def test_the_crs_can_be_given_as_a_proj_string(tmp_path):
    proj = "+proj=utm +zone=53 +datum=WGS84 +units=m  +no_defs"
    assert codes(check(tmp_path, crs=proj), "BLOCK") == set()
    assert codes(check(tmp_path, crs=proj.replace("53", "54")),
                 "BLOCK") == {"crs-mismatch"}


def test_a_proj_string_is_never_matched_by_a_sidecar_without_one(tmp_path):
    """Nothing to compare is a mismatch, not a pass."""
    proj = "+proj=utm +zone=53 +datum=WGS84 +units=m +no_defs"
    text = sidecar_text()
    assert text.count('globalCoordinateSystem="%s"' % proj) == 1
    text = text.replace('globalCoordinateSystem="%s"' % proj, "")
    assert codes(check(tmp_path, text, None, crs=proj), "BLOCK") == {
        "crs-mismatch"}
    assert codes(check(tmp_path, text, None, crs="epsg:32653"),
                 "BLOCK") == set()


def test_an_uncompared_crs_label_is_a_warning(tmp_path):
    assert codes(check(tmp_path), "WARN") == {"crs-not-compared"}


def test_a_local_export_needs_no_crs(tmp_path):
    text = sidecar_text(cs_type="0", matrix=IDENTITY, crs_name=None)
    findings = check(tmp_path, text, None, allow_local=True, crs="epsg:32653")
    assert codes(findings, "BLOCK") == set()


# --------------------------------------------------------------------------
# transformToModel
# --------------------------------------------------------------------------

def test_the_offset_is_read_from_the_last_column_as_the_probe_found_it(
        tmp_path):
    """Every type 2 sidecar of the probe: "1 0 0 E 0 1 0 N 0 0 1 Z 0 0 0 1",
    a <transformToModel> element, the offset ADDED to a vertex."""
    info = oracle.cp.parse_rsinfo(write(tmp_path, "m.obj.rsInfo",
                                        REAL_T2_SIDECAR))
    assert oracle.read_shift(info) == NA167_OFFSET
    findings = check(tmp_path, preset=None, nav_envelope=NA167_NAV)
    assert codes(findings, "BLOCK") == set()
    assert "east 383676.588, north 627054.066, Z -1246.136" in message(
        findings, "transform")


def test_an_offset_in_the_last_row_is_refused_not_guessed(tmp_path):
    """The other layout a 4x4 can have. No export wrote it, so reading it
    would be a guess at what the matrix means; it used to be accepted."""
    matrix = "1 0 0 0 0 1 0 0 0 0 1 0 %r %r %r 1" % SITE
    findings = check(tmp_path, sidecar_text(matrix=matrix), None,
                     nav_envelope=NA167_NAV)
    assert codes(findings, "BLOCK") == {"shift-unrecognised"}
    said = message(findings, "shift-unrecognised")
    assert "last ROW" in said and oracle.PROBE in said
    assert "1 0 0 E 0 1 0 N 0 0 1 Z 0 0 0 1" in said


@pytest.mark.parametrize("envelope", [None, NA167_NAV],
                         ids=["area-of-use", "nav-envelope"])
def test_the_real_na167_offset_is_refused_as_the_wrong_hemisphere(
        tmp_path, envelope):
    """east 383676.588, north -9372945.934 under epsg:32653 is 84.306 S;
    10,000,000 m up it is 5.672 N, 133.950 E - where the nav is. The
    alignment was georeferenced under 53 SOUTH (FINDINGS 2026-10-02)."""
    findings = check(tmp_path, sidecar_text(matrix=NA167_SHIFT), None,
                     crs="epsg:32653", nav_envelope=envelope)
    assert codes(findings, "BLOCK") == {oracle.HEMISPHERE_CODE}
    said = message(findings, oracle.HEMISPHERE_CODE)
    assert "84.306 S" in said and "5.672 N, 133.950 E" in said
    assert "EPSG:32753" in said
    assert ("nav envelope" in said) is (envelope is not None)


def test_the_hemisphere_refusal_carries_no_caller_remedy(tmp_path):
    """A caller's re-export sentence would be wrong here: exporting again
    with the right preset writes the same offset."""
    own = "Re-export with THE CALLER'S PRESET."
    text = sidecar_text(matrix=NA167_SHIFT)
    for remedy in (own, "", None):
        said = message(check(tmp_path, text, None, remedy=remedy),
                       oracle.HEMISPHERE_CODE)
        assert own not in said and oracle.MESH_PRESET not in said
        assert said.endswith("re-georeference it.")


# A correct dive at 30 S, 147.2 E exported under epsg:32655, the northern
# twin of its zone: the offset RealityScan writes, and the dive's untagged
# log in 55 SOUTH numbers (cesium_placement.HEMISPHERE_CAUSES).
TWIN_SHIFT = "1 0 0 519289.6 0 1 0 -3318802.2 0 0 1 -850.0 0 0 0 1"
TWIN_NAV = {"east": (519200.0, 519400.0), "north": (6681100.0, 6681300.0),
            "alt": (-900.0, -800.0)}
UTM55 = "epsg:32655 - WGS 84 / UTM zone 55N"


@pytest.mark.parametrize("envelope", [None, TWIN_NAV],
                         ids=["tail-of-the-bat", "untagged-log"])
def test_an_export_under_the_wrong_twin_is_not_diagnosed_as_an_import(
        tmp_path, envelope):
    """--crs epsg:32655 for a 55 SOUTH dive: the label check passes (the
    label IS what --crs said), and the offset is the import mistake's to
    the metre. The refusal used to say the alignment was imported under
    55 SOUTH and offer only relabel or re-georeference - both of which move
    a correct survey to 60.27 N, where every check then passes it. It names
    both causes now, and the cheap check - the CRS pinned - comes first."""
    findings = check(tmp_path, sidecar_text(matrix=TWIN_SHIFT,
                                            crs_name=UTM55),
                     None, crs="epsg:32655", nav_envelope=envelope)
    assert codes(findings, "BLOCK") == {oracle.HEMISPHERE_CODE}
    said = message(findings, oracle.HEMISPHERE_CODE)
    assert said.index("(1) The export was pinned to the wrong twin") < \
        said.index("(2) Only if the dive really is in EPSG:32655")
    assert "pinned to EPSG:32755 (--crs epsg:32755" in said
    assert "were imported under a zone 55 SOUTH coordinate system (" \
        not in said
    # The flight log's zone tag settles it, either way.
    label = message(check(tmp_path, sidecar_text(matrix=TWIN_SHIFT,
                                                 crs_name=UTM55),
                          None, crs="epsg:32655", nav_envelope=envelope,
                          dive_crs="EPSG:32755"), oracle.HEMISPHERE_CODE)
    assert "is the site" in label and "(A)" not in label
    imported = message(check(tmp_path, sidecar_text(matrix=TWIN_SHIFT,
                                                    crs_name=UTM55),
                             None, crs="epsg:32655", nav_envelope=envelope,
                             dive_crs="EPSG:32655"), oracle.HEMISPHERE_CODE)
    assert imported.endswith("re-georeference it.")
    assert "(1)" not in imported


def test_main_reads_the_dive_crs_from_the_flight_log_name(tmp_path, capsys):
    """--flight-log flight_log_55L_UTM.txt (band L: south) is evidence the
    sidecar's label is not; the CLI hands its zone to the oracle."""
    folder = tmp_path / "obj"
    folder.mkdir()
    write(folder, "m.obj", OBJ)
    write(folder, "m.obj.rsInfo", sidecar_text(matrix=TWIN_SHIFT,
                                               crs_name=UTM55))
    log = write(tmp_path, "flight_log_55L_UTM.txt",
                "filename;X;Y;Z\na.jpg;519250.0;6681150.0;-850.0\n"
                "b.jpg;519350.0;6681250.0;-820.0\n")
    assert oracle.main([str(folder), "--crs", "epsg:32655",
                        "--flight-log", str(log)]) == oracle.EXIT_BLOCKED
    out = capsys.readouterr().out
    assert "flight log's name says the dive is in EPSG:32755" in out


@pytest.mark.parametrize("matrix, envelope, code", [
    # The real offset, but held to the nav of another dive: corrected, it
    # is still not where that flight log was.
    (NA167_SHIFT, NA168_NAV, "shift-outside-crs"),
    # The right hemisphere and the wrong dive.
    (SHIFT, NA168_NAV, "shift-outside-crs"),
    # A few metres from the origin: a local frame, no hemisphere at all.
    ("1 0 0 12.5 0 1 0 -3.25 0 0 1 1.5 0 0 0 1", None, "shift-outside-crs"),
    # The real offset, rotated -90 -90 0 (a_obj_t2_r90): refused for the
    # rotation, which is the thing to fix first.
    (NA167_ROTATED, NA167_NAV, "transform-not-translation"),
], ids=["na167-offset-other-dive", "other-dive", "local", "rotated"])
def test_a_miss_that_is_not_the_hemisphere_is_not_called_one(
        tmp_path, matrix, envelope, code):
    findings = check(tmp_path, sidecar_text(matrix=matrix), None,
                     crs="epsg:32653", nav_envelope=envelope)
    assert code in codes(findings, "BLOCK")
    assert oracle.HEMISPHERE_CODE not in codes(findings, "BLOCK")
    assert "hemisphere" not in message(findings, code)


def test_the_na168_matrix_is_not_a_translation(tmp_path):
    """Its accepted reading IS a pure per-axis translation - after a cyclic
    permutation of the axes, which is the rotation. The oracle must not let
    the permutation hide it."""
    findings = check(tmp_path, sidecar_text(matrix=NA168_MATRIX,
                                            rotation="-90 -90 0"), None)
    assert "transform-not-translation" in codes(findings, "BLOCK")
    text = message(findings, "transform-not-translation")
    assert 'settingsRotation="-90 -90 0"' in text
    assert oracle.MESH_PRESET in text


def test_a_rotated_matrix_under_a_neutral_echo_says_to_run_the_probe(tmp_path):
    findings = check(tmp_path, sidecar_text(matrix=NA168_MATRIX), None)
    assert codes(findings, "BLOCK") == {"transform-not-translation"}
    assert oracle.PROBE in message(findings, "transform-not-translation")


def test_a_scaled_matrix_is_not_a_translation(tmp_path):
    matrix = "0.01 0 0 %r 0 0.01 0 %r 0 0 0.01 %r 0 0 0 1" % SITE
    findings = check(tmp_path, sidecar_text(matrix=matrix), None)
    assert "transform-not-translation" in codes(findings, "BLOCK")


def test_a_nearly_unit_scale_is_still_not_a_translation(tmp_path):
    matrix = "1.000001 0 0 %r 0 1 0 %r 0 0 1 %r 0 0 0 1" % SITE
    findings = check(tmp_path, sidecar_text(matrix=matrix), None)
    assert "transform-not-translation" in codes(findings, "BLOCK")


@pytest.mark.parametrize("matrix", [IDENTITY, None])
def test_a_shifted_export_recording_no_offset_says_to_run_the_probe(
        tmp_path, matrix):
    """Type 2 with nothing in transformToModel: either it was not shifted or
    the offset lives somewhere else. Never a pass. (The move it echoes is
    refused on its own as well: moved-export.)"""
    findings = check(tmp_path, sidecar_text(matrix=matrix, anchor="4 5 6"),
                     None)
    assert codes(findings, "BLOCK") == {"shift-not-recorded", "moved-export"}
    text = message(findings, "shift-not-recorded")
    assert oracle.PROBE in text and 'settingsAnchor="4 5 6"' in text


@pytest.mark.parametrize("last_row", [
    (7.0, 8.0, 9.0),
    # The SAME three numbers in both places: the two readings then agree on
    # the offset, and a set of offsets held one member and let it through.
    SITE,
    (400000.0, 400000.0, 400000.0),
], ids=["different", "the-same-offset", "one-number-throughout"])
def test_values_in_both_the_last_row_and_column_are_unrecognised(tmp_path,
                                                                 last_row):
    column = SITE if last_row != (400000.0,) * 3 else last_row
    matrix = "1 0 0 %r 0 1 0 %r 0 0 1 %r %r %r %r 1" % (column + last_row)
    findings = check(tmp_path, sidecar_text(matrix=matrix), None,
                     crs="epsg:32653")
    assert codes(findings, "BLOCK") == {"shift-unrecognised"}
    said = message(findings, "shift-unrecognised")
    assert oracle.PROBE in said and "both its last column and its last row" \
        in said


def test_a_matrix_that_is_not_affine_is_unrecognised(tmp_path):
    matrix = "1 0 0 %r 0 1 0 %r 0 0 1 %r 0 0 0 2" % SITE
    findings = check(tmp_path, sidecar_text(matrix=matrix), None)
    assert codes(findings, "BLOCK") == {"shift-unrecognised"}


def test_an_offset_outside_the_crs_area_of_use_is_blocked(tmp_path):
    """A few metres from the origin is 500 km west of a UTM zone's central
    meridian: not an offset into the CRS."""
    matrix = "1 0 0 12.5 0 1 0 -3.25 0 0 1 1.5 0 0 0 1"
    findings = check(tmp_path, sidecar_text(matrix=matrix), None)
    assert codes(findings, "BLOCK") == {"shift-outside-crs"}
    assert "area of use" in message(findings, "shift-outside-crs")


def test_a_swapped_offset_passes_the_crs_and_is_caught_by_the_nav(tmp_path):
    """East and north exchanged still land inside UTM 53N - the reason a
    flight log is worth passing."""
    matrix = "1 0 0 %r 0 1 0 %r 0 0 1 %r 0 0 0 1" % (SITE[1], SITE[0],
                                                    SITE[2])
    text = sidecar_text(matrix=matrix)
    assert codes(check(tmp_path, text, None), "BLOCK") == set()
    findings = check(tmp_path, text, None, nav_envelope=NA167_NAV)
    assert codes(findings, "BLOCK") == {"shift-outside-crs"}
    assert "nav envelope" in message(findings, "shift-outside-crs")


def test_an_offset_is_held_to_the_padded_nav_envelope(tmp_path):
    low = NA167_NAV["alt"][0]
    for depth, blocked in ((low - 20.0, False), (low - 30.0, True)):
        matrix = "1 0 0 %r 0 1 0 %r 0 0 1 %r 0 0 0 1" % (SITE[0], SITE[1],
                                                        depth)
        findings = check(tmp_path, sidecar_text(matrix=matrix), None,
                         nav_envelope=NA167_NAV)
        assert ("shift-outside-crs" in codes(findings, "BLOCK")) is blocked


def test_an_offset_with_nothing_to_check_it_against_is_blocked(tmp_path):
    """No EPSG code means no area of use; with no flight log either there is
    no evidence, and no evidence is not a pass."""
    text = sidecar_text(crs_name="WGS 84 / UTM zone 53N")
    findings = check(tmp_path, text, None)
    assert "shift-unverifiable" in codes(findings, "BLOCK")
    assert "shift-unverifiable" not in codes(
        check(tmp_path, text, None, nav_envelope=NA167_NAV), "BLOCK")


def test_project_output_needs_an_identity_transform(tmp_path):
    for matrix in (IDENTITY, None):
        text = sidecar_text(cs_type="1", matrix=matrix, layers=(), fmt="las")
        findings = check(tmp_path, text, None, name="m.las.rsInfo",
                         model=las())
        assert codes(findings, "BLOCK") == set()
        assert {"transform", "coordinates"} <= codes(findings, "OK")
    text = sidecar_text(cs_type="1", matrix=SHIFT, layers=(), fmt="las")
    findings = check(tmp_path, text, None, name="m.las.rsInfo", model=las())
    assert codes(findings, "BLOCK") == {"transform-not-identity"}
    assert oracle.POINTCLOUD_PRESET in message(findings,
                                               "transform-not-identity")


# --------------------------------------------------------------------------
# Type 1: the coordinates in the file
# --------------------------------------------------------------------------

def las_t1(tmp_path, box=SITE_BOX, name="m.las", **kwargs):
    """A type 1 LAS and its sidecar; verify_export's findings."""
    return check(tmp_path, sidecar_text(cs_type="1", matrix=IDENTITY,
                                        layers=(), fmt="las"),
                 None, name=name + ".rsInfo", model=las(box=box), **kwargs)


@pytest.mark.parametrize("envelope", [None, NA167_NAV],
                         ids=["area-of-use", "nav-envelope"])
def test_the_real_na167_type1_cloud_is_refused_as_the_wrong_hemisphere(
        tmp_path, envelope):
    """The header of the probe's a_las_t1_r0: a valid label, an identity
    matrix, type 1 - the Nira point-cloud form - and a cloud at 84.3 S. The
    oracle passed it before it read the file: nothing in the sidecar alone
    says where a type 1 export is."""
    findings = las_t1(tmp_path, NA167_LAS_T1_BOX, crs="epsg:32653",
                      nav_envelope=envelope, expect_type="1")
    assert codes(findings, "BLOCK") == {oracle.HEMISPHERE_CODE}
    said = message(findings, oracle.HEMISPHERE_CODE)
    assert said.startswith("The coordinates of m.las (east 383674.023.."
                           "383679.254, north -9372948.118..-9372944.192")
    assert "84.306 S" in said and "EPSG:32753" in said


def test_a_type1_cloud_at_the_site_passes_and_elsewhere_is_refused(
        tmp_path):
    assert codes(las_t1(tmp_path, nav_envelope=NA167_NAV), "BLOCK") == set()
    # 5 km east: inside UTM 53N, outside the dive - and not a hemisphere.
    away = tuple(tuple(v + (5000.0 if i == 0 else 0.0)
                       for i, v in enumerate(corner)) for corner in SITE_BOX)
    findings = las_t1(tmp_path, away, nav_envelope=NA167_NAV)
    assert codes(findings, "BLOCK") == {"coordinates-outside-crs"}
    said = message(findings, "coordinates-outside-crs")
    assert "hemisphere" not in said and oracle.POINTCLOUD_PRESET in said
    # The local frame: a few metres about the origin.
    local = ((-2.5, -2.5, -2.5), (2.5, 2.5, 2.5))
    findings = las_t1(tmp_path, local)
    assert codes(findings, "BLOCK") == {"coordinates-outside-crs"}


def test_a_type1_obj_and_fbx_are_judged_by_their_vertices(tmp_path):
    """The probe's a_obj_t1_r0 box, from its v lines; the FBX holds the
    same easting, northing and Z in its Geometry vertices (a_fbx_t1_r0)."""
    low, high = ((383674.5823, -9372947.0402, -1247.1061),
                 (383678.5409, -9372945.1532, -1244.5889))
    obj = ("# 2 vertices, 0 faces\nv %r %r %r\nv %r %r %r\n"
           % (low + high))
    text = sidecar_text(cs_type="1", matrix=IDENTITY)
    findings = check(tmp_path, text, None, model=obj)
    assert codes(findings, "BLOCK") == {oracle.HEMISPHERE_CODE}
    good = "v %r %r %r 0.5 0.5 0.5\n" % SITE   # a vertex colour follows
    assert codes(check(tmp_path, text, None, model=good), "BLOCK") == set()
    fbx_text = sidecar_text(cs_type="1", matrix=IDENTITY, fmt="fbx")
    findings = check(tmp_path, fbx_text, None, name="m.fbx.rsInfo",
                     model=fbx_placed([low, high], up_axis=1, unit=100.0))
    assert codes(findings, "BLOCK") == {oracle.HEMISPHERE_CODE}


@pytest.mark.parametrize("name, model, said", [
    ("m.las", None, "m.las is not beside it"),
    ("m.las", b"LASF" + bytes(40), "LAS public header block"),
    ("m.obj", "# no vertex\nf 1 2 3\n", 'holds no "v" line'),
    ("m.obj", "v 1.0 2.0\n", "is not three numbers"),
    ("m.glb", b"glTF", "does not read the coordinates of a .glb file"),
], ids=["absent", "not-las", "no-vertex", "short-vertex", "glb"])
def test_type1_coordinates_that_cannot_be_read_are_blocked(tmp_path, name,
                                                           model, said):
    """Never a pass: a type 1 file is placed by its coordinates."""
    text = sidecar_text(cs_type="1", matrix=IDENTITY, layers=(),
                        fmt=name.rsplit(".", 1)[1])
    findings = check(tmp_path, text, None, name=name + ".rsInfo",
                     model=model)
    # A LAS that is there and cannot be read says no coordinate system of
    # its own either (_check_las_crs): never a pass on that count.
    assert codes(findings, "BLOCK") == {"coordinates-unverifiable"} | (
        {"las-crs-unverifiable"} if model is not None and name == "m.las"
        else set())
    assert said in message(findings, "coordinates-unverifiable")


def test_a_type1_ply_is_blocked_for_its_float32_storage(tmp_path):
    """The probe's a_ply_t1_r0 beside its LAS twin: the same points, the
    PLY's rounded to 0.0625 m in easting and 1 m in northing."""
    text = sidecar_text(cs_type="1", matrix=IDENTITY, layers=(), fmt="ply")
    findings = check(tmp_path, text, None, name="m.ply.rsInfo")
    assert codes(findings, "BLOCK") == {"ply-float32"}
    said = message(findings, "ply-float32")
    assert "float32" in said and oracle.DENSE_PLY_PRESET in said
    assert oracle.POINTCLOUD_PRESET in said
    assert message(check(tmp_path, text, None, name="m.ply.rsInfo",
                         remedy=""), "ply-float32").endswith("computed.")
    # Type 2 is the PLY form that keeps its precision: centred vertices.
    findings = check(tmp_path, sidecar_text(layers=(), fmt="ply"), None,
                     name="m.ply.rsInfo", crs="epsg:32653")
    assert codes(findings, "BLOCK") == set()


# --------------------------------------------------------------------------
# Sidecars and presets that cannot be read
# --------------------------------------------------------------------------

def test_an_unparseable_sidecar_is_one_block(tmp_path):
    findings = check(tmp_path, "<Model exportCoordinateSystemType=", None)
    assert [f.code for f in findings] == ["sidecar-unreadable"]
    assert findings[0].severity == "BLOCK"


def test_a_malformed_matrix_is_a_block(tmp_path):
    findings = check(tmp_path, sidecar_text(matrix="1 0 0 1"), None)
    assert [f.code for f in findings] == ["sidecar-unreadable"]


def test_a_sidecar_without_the_echo_is_blocked(tmp_path):
    findings = check(tmp_path, sidecar_text(echo=False))
    assert "echo-missing" in codes(findings, "BLOCK")
    assert "MvsMeshExportInfoFile" in message(findings, "echo-missing")


def test_a_sidecar_that_does_not_exist_raises(tmp_path):
    with pytest.raises(ExportOracleError, match="not a file"):
        verify_export(tmp_path / "absent.obj.rsInfo")


def test_a_preset_that_does_not_exist_raises(tmp_path):
    with pytest.raises(ExportOracleError, match="does not exist"):
        check(tmp_path, preset=tmp_path / "absent.xml")


def test_a_preset_naming_a_key_twice_raises(tmp_path):
    preset = write(tmp_path, "twice.xml", (
        '<Configuration>\n'
        '  <entry key="MvsExportcoordinatesystemtype" value="2"/>\n'
        '  <entry key="MvsExportcoordinatesystemtype" value="0"/>\n'
        '</Configuration>\n'))
    with pytest.raises(ExportOracleError, match="more than once"):
        check(tmp_path, preset=preset)


def test_a_params_file_of_another_kind_raises(tmp_path):
    preset = write(tmp_path, "align.xml", (
        '<Configuration>\n  <entry key="sfmMaxFeaturesPerMpx" value="1"/>\n'
        '</Configuration>\n'))
    with pytest.raises(ExportOracleError, match="not a model-export preset"):
        check(tmp_path, preset=preset)


def test_an_expect_type_that_is_not_a_type_raises(tmp_path):
    with pytest.raises(ExportOracleError, match="not a coordinate type"):
        check(tmp_path, preset=None, expect_type="shifted")


# --------------------------------------------------------------------------
# verify_dir
# --------------------------------------------------------------------------

OBJ = ("#\n# Wavefront OBJ file\n# Created in RealityScan\n"
       "# Engine version v2.2.0.119430\n# 3 vertices, 2 faces\n#\n"
       "mtllib m.mtl\nv 0 0 0\nv 1 0 0\nv 0 1 0\nvt 0 0\n"
       "usemtl m_u1_v1\nf 1 2 3\nf 1 3 2\n")
MTL = ("newmtl m_u1_v1\nKd 1 1 1\nmap_Kd m_u1_v1_diffuse.jpg\n")


def export_dir(tmp_path, sidecar=None):
    """A folder as one mesh preset writes it."""
    folder = tmp_path / "obj"
    folder.mkdir(parents=True, exist_ok=True)
    write(folder, "m.obj", OBJ)
    write(folder, "m.mtl", MTL)
    write(folder, "m_u1_v1_diffuse.jpg", "jpg")
    write(folder, "m.obj.rsInfo", sidecar_text() if sidecar is None
          else sidecar)
    return folder


def test_a_clean_directory_is_ok_and_has_the_contract_shape(tmp_path):
    folder = export_dir(tmp_path)
    result = verify_dir(folder, write_preset(tmp_path), crs="epsg:32653")
    assert result["ok"] is True
    assert set(result) >= {"ok", "directory", "files", "unreal"}
    assert result["directory"] == str(folder)
    assert [entry["sidecar"] for entry in result["files"]] == [
        str(folder / "m.obj.rsInfo")]
    assert set(result["files"][0]["findings"][0]) == {
        "severity", "code", "subject", "message"}
    assert result["unreal"]["parts"][0]["faces"] == 2
    json.dumps(result)


def test_a_directory_with_no_sidecar_is_not_ok(tmp_path):
    """Zero files verified is not a pass: RealityScan exits 0 having
    exported nothing."""
    result = verify_dir(tmp_path)
    assert result["ok"] is False and result["files"] == []
    assert "not a pass" in result["message"]


def test_one_block_makes_the_directory_not_ok(tmp_path):
    folder = export_dir(tmp_path, na167_sidecar())
    result = verify_dir(folder)
    assert result["ok"] is False
    assert verify_dir(folder, allow_local=True)["ok"] is True


def test_a_model_without_a_sidecar_is_blocked(tmp_path):
    folder = export_dir(tmp_path)
    write(folder, "other.obj", OBJ)
    result = verify_dir(folder)
    assert result["ok"] is False
    entry = next(e for e in result["files"]
                 if e["sidecar"] == str(folder / "other.obj.rsInfo"))
    assert [f["code"] for f in entry["findings"]] == ["sidecar-missing"]


def test_a_sidecar_without_its_model_is_blocked(tmp_path):
    folder = export_dir(tmp_path)
    (folder / "m.obj").unlink()
    result = verify_dir(folder)
    assert result["ok"] is False
    assert "model-missing" in [f["code"]
                               for f in result["files"][0]["findings"]]


def parts_dir(tmp_path, count=2, sidecar=None):
    """A by-parts export as the probe's d_obj_parts_t2 lays it out: each
    part with its own <stem>_NNNNNNN.obj.rsInfo, the same offset in each."""
    folder = export_dir(tmp_path)
    (folder / "m.obj").unlink()
    (folder / "m.obj.rsInfo").unlink()
    for index in range(count):
        write(folder, "m_%07d.obj" % index, OBJ)
        write(folder, "m_%07d.obj.rsInfo" % index,
              sidecar_text() if sidecar is None else sidecar)
    return folder


def test_a_by_parts_set_has_one_sidecar_per_part(tmp_path):
    folder = parts_dir(tmp_path)
    assert oracle.find_sidecar(folder / "m_0000001.obj") \
        == folder / "m_0000001.obj.rsInfo"
    result = verify_dir(folder, crs="epsg:32653")
    assert result["ok"] is True
    assert len(result["files"]) == 2


def test_a_set_level_sidecar_verifies_no_part(tmp_path):
    """No by-parts export of the probe wrote one (11 of 11 OBJ parts, 11 of
    11 FBX parts, 5 of 5 under the GUI preset had their own). A
    <stem>.<ext>.rsInfo beside parts is another export's; it used to
    verify every part."""
    folder = export_dir(tmp_path)
    (folder / "m.obj").unlink()
    write(folder, "m_0000000.obj", OBJ)
    write(folder, "m_0000001.obj", OBJ)
    assert oracle.find_sidecar(folder / "m_0000000.obj") is None
    result = verify_dir(folder, crs="epsg:32653")
    assert result["ok"] is False
    assert findings_for(result, "m.obj.rsInfo") == [("BLOCK",
                                                     "model-missing")]
    said = result["files"][0]["findings"][-1]["message"]
    assert "one sidecar per part" in said and "m_0000000.obj" in said
    for part in ("m_0000000.obj", "m_0000001.obj"):
        assert findings_for(result, part + ".rsInfo") == [
            ("BLOCK", "sidecar-missing")]


def test_the_real_by_parts_sidecar_is_refused_once_per_part(tmp_path):
    """d_obj_parts_t2: every part carries the component's offset, so every
    part lies in the wrong hemisphere - and the parts agree with one
    another, so nothing else is said."""
    sidecar = REAL_T2_SIDECAR.replace('exportModelByParts="0"',
                                      'exportModelByParts="1"')
    folder = parts_dir(tmp_path, 3, sidecar)
    result = verify_dir(folder, crs="epsg:32653", nav_envelope=NA167_NAV)
    assert result["ok"] is False
    for index in range(3):
        assert findings_for(result, "m_%07d.obj.rsInfo" % index) == [
            ("BLOCK", oracle.HEMISPHERE_CODE)]


def findings_for(result, name):
    """What verify_dir found against one sidecar, beyond the standing note
    that these calls pass no preset."""
    entry, = [e for e in result["files"]
              if os.path.basename(e["sidecar"]) == name]
    return [(f["severity"], f["code"]) for f in entry["findings"]
            if f["severity"] != "OK" and f["code"] != "preset-not-compared"]


def test_a_part_does_not_ride_on_the_sidecar_of_a_whole_model(tmp_path):
    """NA168 H2080's layout: <stem>.obj with its sidecar, and by-parts files
    of another export beside it. The sidecar describes the whole model, so
    the parts are unverified - they used to pass on it."""
    folder = export_dir(tmp_path)
    write(folder, "m_0000000.obj", OBJ)
    assert oracle.find_sidecar(folder / "m_0000000.obj") is None
    assert oracle.find_sidecar(folder / "m.obj") == folder / "m.obj.rsInfo"
    result = verify_dir(folder, crs="epsg:32653")
    assert result["ok"] is False
    assert findings_for(result, "m_0000000.obj.rsInfo") == [
        ("BLOCK", "whole-and-parts")]
    said = result["files"][-1]["findings"][0]["message"]
    assert "m.obj" in said and "empty folder" in said
    # A part that has its own sidecar is verified by it - and the folder
    # still holds two exports of one model, which is said once, on the
    # whole one (review 2026-10-02: it used to pass).
    write(folder, "m_0000000.obj.rsInfo", sidecar_text())
    result = verify_dir(folder, crs="epsg:32653")
    assert result["ok"] is False
    assert findings_for(result, "m_0000000.obj.rsInfo") == []
    assert findings_for(result, "m.obj.rsInfo") == [
        ("BLOCK", "whole-and-parts")]


def test_a_whole_export_left_beside_a_by_parts_one_is_named_as_two_exports(
        tmp_path):
    """The NA167 layout of 2026-10-01 re-exported in place: the whole type 0
    OBJ and its sidecar (probe a_obj_t0_r0's shape), and by-parts type 2
    files with sidecars of their own (d_obj_parts_t2's), checked against the
    Nira preset. The old sidecar fails as "preset not applied", whose remedy
    - export again into the same folder - reproduces it; the folder has to
    be named as two exports."""
    folder = tmp_path / "obj"
    folder.mkdir()
    write(folder, "c.obj", OBJ)
    write(folder, "c.obj.rsInfo", sidecar_text(
        cs_type="0", matrix=IDENTITY, by_parts="0", normals="1", number="5",
        tile="0", layers=NA167_LAYERS))
    for index in range(2):
        write(folder, "c_%07d.obj" % index, OBJ)
        write(folder, "c_%07d.obj.rsInfo" % index, sidecar_text())
    preset = write_preset(tmp_path)
    result = verify_dir(folder, preset, crs="epsg:32653",
                        nav_envelope=NA167_NAV, expect_type="2")
    assert result["ok"] is False
    for index in range(2):
        assert findings_for(result, "c_%07d.obj.rsInfo" % index) == []
    whole = findings_for(result, "c.obj.rsInfo")
    assert ("BLOCK", "whole-and-parts") in whole
    entry, = [e for e in result["files"]
              if os.path.basename(e["sidecar"]) == "c.obj.rsInfo"]
    said, = [f["message"] for f in entry["findings"]
             if f["code"] == "whole-and-parts"]
    assert "two exports of one model" in said
    assert "c_0000000.obj" in said and "empty one" in said
    # One model, said once: no second copy on a part's entry.
    assert sum(f["code"] == "whole-and-parts"
               for e in result["files"] for f in e["findings"]) == 1


@pytest.mark.parametrize("content, code, said", [
    ("", "model-empty", "zero-byte file"),
    ("# 3 vertices, 2 faces\nv 0 0 0\nv 1 0 0\nv 0 1 0\n", "model-empty",
     "holds no faces"),
    (OBJ.replace("f 1 3 2\n", ""), "model-truncated",
     "holds 1 faces and its own header comment says 2"),
], ids=["zero-bytes", "no-faces", "fewer-faces-than-the-header-says"])
def test_a_model_that_holds_less_than_it_should_is_blocked(tmp_path, content,
                                                           code, said):
    """Existing is not enough: RealityScan exits 0 on an export that wrote
    nothing, and a zero-byte OBJ beside a clean sidecar came back as
    "1 sidecar(s) verified, 0 BLOCK"."""
    folder = export_dir(tmp_path)
    assert verify_dir(folder, crs="epsg:32653")["ok"] is True
    write(folder, "m.obj", content)
    result = verify_dir(folder, crs="epsg:32653")
    assert result["ok"] is False
    assert findings_for(result, "m.obj.rsInfo") == [("BLOCK", code)]
    assert said in result["files"][0]["findings"][-1]["message"]
    assert oracle.main([str(folder), "--crs", "epsg:32653"]) == 2


def test_an_obj_without_a_header_count_is_judged_on_its_faces(tmp_path):
    folder = export_dir(tmp_path)
    write(folder, "m.obj", "mtllib m.mtl\nusemtl m_u1_v1\nf 1 2 3\n")
    assert oracle.obj_census(folder / "m.obj").declared_faces is None
    assert verify_dir(folder, crs="epsg:32653")["ok"] is True


def test_every_file_of_a_by_parts_set_is_checked(tmp_path):
    folder = parts_dir(tmp_path)
    write(folder, "m_0000001.obj", "")
    result = verify_dir(folder, crs="epsg:32653")
    assert findings_for(result, "m_0000000.obj.rsInfo") == []
    assert findings_for(result, "m_0000001.obj.rsInfo") == [
        ("BLOCK", "model-empty")]


def test_a_part_that_disagrees_with_its_header_is_blocked(tmp_path):
    """Each part's header states that part's own counts - 11 of 11 in the
    probe's d_obj_parts_t2, 90,263 to 4,546,975 faces - so a part is held
    to it exactly as a whole OBJ is. It was a warning while no by-parts
    export had been read."""
    folder = parts_dir(tmp_path)
    write(folder, "m_0000000.obj", OBJ.replace("2 faces", "9 faces"))
    result = verify_dir(folder, crs="epsg:32653")
    assert result["ok"] is False
    assert findings_for(result, "m_0000000.obj.rsInfo") == [
        ("BLOCK", "model-truncated")]


def test_each_obj_is_read_once_for_both_reports(tmp_path, monkeypatch):
    """A deliverable OBJ is hundreds of MB; the content check and the Unreal
    report share one pass."""
    folder = export_dir(tmp_path)
    calls = []
    real = oracle.obj_census
    monkeypatch.setattr(oracle, "obj_census",
                        lambda obj: calls.append(obj) or real(obj))
    result = verify_dir(folder, crs="epsg:32653")
    assert result["unreal"]["parts"][0]["faces"] == 2
    assert calls == [folder / "m.obj"]


def las_dir(tmp_path, content):
    write(tmp_path, "m.las", content)
    write(tmp_path, "m.las.rsInfo",
          sidecar_text(cs_type="1", matrix=IDENTITY, layers=(), fmt="las"))
    return tmp_path


@pytest.mark.parametrize("content, code, said, header", [
    (b"", "model-empty", "zero-byte file", False),
    (las(points=0), "model-empty", "declares zero points", True),
    (las(points=3, cut=1), "model-truncated",
     "promises 3 points of 26 bytes from byte 471, which takes 549 bytes, "
     "and the file is 548 bytes long", True),
    (b"LASF" + bytes(100), "model-truncated", "LAS public header block",
     False),
    (b"not a point cloud" + bytes(400), "model-truncated",
     "LAS public header block", False),
], ids=["zero-bytes", "no-points", "cut-short", "header-only", "not-las"])
def test_a_point_cloud_that_holds_less_than_it_should_is_blocked(
        tmp_path, content, code, said, header):
    """A type 1 cloud whose header cannot be read is ALSO unplaced: its
    coordinates are the claim, and they are in that header."""
    result = verify_dir(las_dir(tmp_path, content), crs="epsg:32653")
    assert result["ok"] is False
    assert findings_for(result, "m.las.rsInfo") == (
        [] if header else [("BLOCK", "coordinates-unverifiable"),
                           ("BLOCK", "las-crs-unverifiable")]) + [
        ("BLOCK", code)]
    assert said in result["files"][0]["findings"][-1]["message"]


@pytest.mark.parametrize("content, points", [
    (las(points=3), 3),
    (las(points=5, minor=4), 5),
    # LAZ: the records are compressed, so the size proves nothing.
    (las(points=1000, compressed=True, cut=20000), 1000),
])
def test_the_point_count_is_read_from_the_las_header(tmp_path, content,
                                                     points):
    path = write(tmp_path, "m.las", content)
    assert oracle.las_point_count(path) == points
    result = verify_dir(las_dir(tmp_path, content), crs="epsg:32653")
    assert result["ok"] is True


def two_exports(tmp_path, second, **kwargs):
    """m.obj as export_dir writes it, and z.obj beside it under another
    sidecar. Returns the result and the last message against z."""
    folder = export_dir(tmp_path)
    write(folder, "z.obj", OBJ)
    write(folder, "z.obj.rsInfo", second)
    result = verify_dir(folder, **kwargs)
    return result, result["files"][-1]["findings"][-1]["message"]


def test_sidecars_naming_different_coordinate_systems_are_blocked(tmp_path):
    """Each offset is inside its OWN zone, so each sidecar passes alone -
    and cesium_placement refuses the pair. Without --crs, which is how
    publish_batch.py runs, nothing else compares them."""
    other = sidecar_text(crs_name="epsg:32655 - WGS 84 / UTM zone 55N")
    assert codes(check(tmp_path, other, None), "BLOCK") == set()
    result, said = two_exports(tmp_path, other)
    assert result["ok"] is False
    assert findings_for(result, "m.obj.rsInfo") == [
        ("WARN", "crs-not-compared")]
    assert findings_for(result, "z.obj.rsInfo") == [
        ("WARN", "crs-not-compared"), ("BLOCK", "crs-disagrees")]
    assert "UTM zone 55N" in said and "UTM zone 53N" in said
    assert "m.obj.rsInfo" in said


def test_offsets_too_far_apart_for_one_site_are_blocked(tmp_path):
    """Both inside UTM 53N, 20 km apart. With no flight log the area of use
    accepts each; the bound is the one the Cesium plan puts on a site."""
    limit = oracle.cp.MAX_PLAUSIBLE_EXTENT_M

    def at(north):
        return sidecar_text(matrix="1 0 0 %r 0 1 0 %r 0 0 1 %r 0 0 0 1"
                            % (SITE[0], north, SITE[2]))

    result, said = two_exports(tmp_path, at(SITE[1] + limit + 1.0),
                               crs="epsg:32653")
    assert result["ok"] is False
    assert findings_for(result, "m.obj.rsInfo") == []
    assert findings_for(result, "z.obj.rsInfo") == [
        ("BLOCK", "shift-disagrees")]
    assert "20,001 m apart" in said and "m.obj.rsInfo" in said
    # Offsets need not be equal: per-part shifts are within one site.
    result, _ = two_exports(tmp_path, at(SITE[1] + limit - 1.0),
                            crs="epsg:32653")
    assert result["ok"] is True


def test_a_mesh_and_its_point_cloud_must_name_one_crs(tmp_path):
    folder = export_dir(tmp_path)
    write(folder, "m.las", las())
    write(folder, "m.las.rsInfo", sidecar_text(
        cs_type="1", matrix=IDENTITY, layers=(), fmt="las",
        crs_name="epsg:32655 - WGS 84 / UTM zone 55N"))
    result = verify_dir(folder)
    assert ("BLOCK", "crs-disagrees") in (
        findings_for(result, "m.las.rsInfo")
        + findings_for(result, "m.obj.rsInfo"))


def test_local_exports_are_not_compared_with_each_other(tmp_path):
    """The label of a local export describes nothing."""
    folder = export_dir(tmp_path, na167_sidecar())
    write(folder, "b.obj", OBJ)
    write(folder, "b.obj.rsInfo", sidecar_text(
        cs_type="0", matrix=IDENTITY,
        crs_name="epsg:32655 - WGS 84 / UTM zone 55N"))
    assert verify_dir(folder, allow_local=True)["ok"] is True


def test_a_point_cloud_without_a_sidecar_is_blocked(tmp_path):
    """Not only a mesh: every model format has to have its sidecar."""
    folder = export_dir(tmp_path)
    for name in ("cloud.las", "dense.ply", "scene.glb"):
        write(folder, name, las())
    result = verify_dir(folder, crs="epsg:32653")
    assert result["ok"] is False
    for name in ("cloud.las", "dense.ply", "scene.glb"):
        assert findings_for(result, name + ".rsInfo") == [
            ("BLOCK", "sidecar-missing")]


def test_the_cesium_staging_folder_is_not_an_export(tmp_path):
    """publish_cesium.py leaves a local-frame rewrite, with no sidecar, in
    <export>/_cesium_local."""
    folder = export_dir(tmp_path)
    staging = folder / "_cesium_local"
    staging.mkdir()
    write(staging, "m.obj", OBJ)
    result = verify_dir(folder)
    assert result["ok"] is True
    assert [part["file"] for part in result["unreal"]["parts"]] == ["m.obj"]


def test_a_point_cloud_directory_has_no_unreal_report(tmp_path):
    result = verify_dir(las_dir(tmp_path, las()))
    assert result["ok"] is True and result["unreal"] is None


def test_a_directory_that_does_not_exist_raises(tmp_path):
    with pytest.raises(ExportOracleError, match="not a directory"):
        verify_dir(tmp_path / "absent")


# --------------------------------------------------------------------------
# unreal_readiness
# --------------------------------------------------------------------------

def test_nanite_limits_are_the_documented_ones():
    assert oracle.NANITE_MATERIAL_SLOTS == 64
    assert oracle.UNREAL_PART_FACE_GUIDELINE == 40_000_000


def test_faces_materials_and_pages_are_counted_per_obj(tmp_path):
    write(tmp_path, "m.mtl", (
        "newmtl a\nmap_Kd m_u1_v1_diffuse.jpg\nmap_Bump m_u1_v1_normal.jpg\n"
        "newmtl b\nmap_Kd m_u2_v1_diffuse.jpg\n"
        "newmtl unused\nmap_Kd m_u3_v1_diffuse.jpg\n"))
    write(tmp_path, "m.obj", (
        "mtllib m.mtl\nv 0 0 0\nvn 0 0 1\nusemtl a\nf 1 1 1\nf 1 1 1\n"
        "usemtl b\nf 1 1 1\nusemtl a\nf 1 1 1\n"))
    report = unreal_readiness(tmp_path)
    assert report["parts"] == [{
        "file": "m.obj", "format": "obj", "faces": 4, "materials": 2,
        "texture_pages": 2, "notes": []}]
    assert report["max_pages_per_part"] == 2
    assert report["over_material_slots"] == []
    assert report["over_face_guideline"] == []


def test_a_part_over_64_materials_is_listed(tmp_path):
    """64 slots fit; the 65th does not."""
    names = ["m%d" % index for index in range(65)]
    write(tmp_path, "m.mtl", "".join(
        "newmtl %s\nmap_Kd %s_diffuse.jpg\n" % (name, name) for name in names))
    write(tmp_path, "over.obj", "mtllib m.mtl\n" + "".join(
        "usemtl %s\nf 1 1 1\n" % name for name in names))
    write(tmp_path, "full.obj", "mtllib m.mtl\n" + "".join(
        "usemtl %s\nf 1 1 1\n" % name for name in names[:64]))
    report = unreal_readiness(tmp_path)
    assert report["over_material_slots"] == ["over.obj"]
    assert report["max_pages_per_part"] == 65


def test_a_part_over_the_face_guideline_is_listed(tmp_path, monkeypatch):
    monkeypatch.setattr(oracle, "UNREAL_PART_FACE_GUIDELINE", 3)
    write(tmp_path, "big.obj", "f 1 1 1\n" * 4)
    write(tmp_path, "small.obj", "f 1 1 1\n" * 3)
    assert unreal_readiness(tmp_path)["over_face_guideline"] == ["big.obj"]


def test_a_missing_mtl_leaves_the_pages_unknown_not_zero(tmp_path):
    write(tmp_path, "m.obj", "mtllib gone.mtl\nusemtl a\nf 1 1 1\n")
    part = unreal_readiness(tmp_path)["parts"][0]
    assert part["texture_pages"] is None and part["materials"] == 1
    assert "gone.mtl" in part["notes"][0]


def test_a_material_no_mtl_defines_leaves_the_pages_unknown(tmp_path):
    write(tmp_path, "m.mtl", "newmtl a\nmap_Kd a_diffuse.jpg\n")
    write(tmp_path, "m.obj",
          "mtllib m.mtl\nusemtl a\nf 1 1 1\nusemtl ghost\nf 1 1 1\n")
    part = unreal_readiness(tmp_path)["parts"][0]
    assert part["texture_pages"] is None and part["materials"] == 2
    assert "ghost" in part["notes"][0]


def test_readiness_of_a_directory_that_does_not_exist_raises(tmp_path):
    """An absent folder must not read as zero parts and no overruns."""
    with pytest.raises(ExportOracleError, match="not a directory"):
        unreal_readiness(tmp_path / "absent")


def test_mtl_statements_with_options_name_their_last_token(tmp_path):
    """`map_Bump -bm 1.0 x.jpg` names x.jpg; `bump`, `disp` and `norm` are
    texture statements without the map_ prefix; a name may hold spaces."""
    write(tmp_path, "two words.jpg", "x")
    mtl = write(tmp_path, "m.mtl", (
        "newmtl a\nKd 1 1 1\nmap_Kd two words.jpg\n"
        "map_Bump -bm 1.0 a_normal.jpg\n"
        "newmtl b\nbump b_normal.jpg\ndisp -mm 0 1 b_height.png\n"
        "norm b_tangent.png\nNs 10\n"))
    assert oracle.mtl_textures(mtl) == {
        "a": {"map_kd": tmp_path / "two words.jpg",
              "map_bump": tmp_path / "a_normal.jpg"},
        "b": {"bump": tmp_path / "b_normal.jpg",
              "disp": tmp_path / "b_height.png",
              "norm": tmp_path / "b_tangent.png"}}


PAGES = ["m_u%d_v1_diffuse.jpg" % index for index in range(1, 67)]


def test_fbx_parts_are_counted_from_the_files_themselves(tmp_path):
    """Three parts of 22 pages each. Crediting every part with the 66 pages
    of the SET reported all three over Nanite's 64 slots; and faces were
    not read at all, so the guideline never met the Unreal deliverable."""
    for index in range(3):
        write(tmp_path, "m_%07d.fbx" % index,
              fbx_part(10 + index, PAGES[22 * index:22 * index + 22]))
    for page in PAGES:
        write(tmp_path, page, "jpg")
    report = unreal_readiness(tmp_path)
    assert [(part["file"], part["faces"], part["materials"],
             part["texture_pages"], part["notes"])
            for part in report["parts"]] == [
        ("m_0000000.fbx", 10, 22, 22, []),
        ("m_0000001.fbx", 11, 22, 22, []),
        ("m_0000002.fbx", 12, 22, 22, [])]
    assert report["max_pages_per_part"] == 22
    assert report["over_material_slots"] == []
    assert report["faces_unknown"] == [] and report["slots_unknown"] == []


def test_an_fbx_part_over_the_limits_is_listed(tmp_path, monkeypatch):
    write(tmp_path, "full.fbx", fbx_part(3, PAGES[:64]))
    write(tmp_path, "over.fbx", fbx_part(4, PAGES[:65]))
    monkeypatch.setattr(oracle, "UNREAL_PART_FACE_GUIDELINE", 3)
    report = unreal_readiness(tmp_path)
    assert report["over_material_slots"] == ["over.fbx"]
    assert report["over_face_guideline"] == ["over.fbx"]


@pytest.mark.parametrize("version, compress", [
    (7400, True), (7400, False), (7500, True), (7700, False)])
@pytest.mark.parametrize("chunk", [1 << 20, 7])
def test_fbx_census_reads_both_record_widths_and_both_encodings(
        tmp_path, monkeypatch, version, compress, chunk):
    """Records are 32-bit before FBX 7500 and 64-bit from it; the index
    array is stored raw or deflated. A small read size puts the piece
    boundaries inside the int32 values the polygons are counted from."""
    monkeypatch.setattr(oracle, "_FBX_CHUNK", chunk)
    path = write(tmp_path, "m.fbx",
                 fbx_part(41, PAGES[:2], version, compress))
    assert oracle.fbx_census(path) == oracle.FbxCensus(
        41, 2, ("m_u1_v1_diffuse.jpg", "m_u2_v1_diffuse.jpg"))


def test_polygons_are_the_negative_indices_whatever_their_size(tmp_path):
    """One triangle, one quad and one pentagon are three polygons."""
    path = write(tmp_path, "m.fbx", fbx(node(b"Objects", node(
        b"Geometry", node(b"PolygonVertexIndex", props=fbx_ints(
            [0, 1, -3, 0, 2, 3, -5, 4, 5, 6, 7, -9]))))))
    assert oracle.fbx_census(path).faces == 3


def test_what_an_fbx_does_not_hold_is_unknown_not_zero(tmp_path):
    """No FBX RealityScan wrote has been read by this, so a layout it does
    not find is not reported as an empty mesh with no materials."""
    write(tmp_path, "bare.fbx", fbx(node(b"Objects", node(b"Model"))))
    report = unreal_readiness(tmp_path)
    part, = report["parts"]
    assert (part["faces"], part["materials"], part["texture_pages"]) == (
        None, None, None)
    assert len(part["notes"]) == 3
    assert report["faces_unknown"] == ["bare.fbx"]
    assert report["slots_unknown"] == ["bare.fbx"]
    assert report["over_face_guideline"] == []


GOOD_FBX = fbx_part(5, PAGES[:1], compress=False)
DEFLATED_FBX = fbx_part(5, PAGES[:1], compress=True)
# Twenty bytes into the index array: every record header and name before
# it is whole, so only the end offsets say the file is short.
INSIDE_THE_ARRAY = GOOD_FBX.index(b"PolygonVertexIndex") + 18 + 20


def damaged(content, old, new):
    assert content.count(old) == 1
    return content.replace(old, new)


@pytest.mark.parametrize("content, said", [
    (b"; FBX 7.4.0 project file\nObjects:  {\n}\n" + bytes(40),
     "binary FBX header"),
    (b"binary", "binary FBX header"),
    (GOOD_FBX[:INSIDE_THE_ARRAY], "runs past the record that contains it"),
    (GOOD_FBX[:GOOD_FBX.index(b"PolygonVertexIndex") + 9],
     "runs past the record that contains it"),
    (GOOD_FBX[:30], "ends inside a node record"),
    # Cut exactly where the top-level list should be closed.
    (GOOD_FBX[:-len(b"\xfa\xbc\xab\x09footer") - 13],
     "without the record that closes"),
    (damaged(GOOD_FBX, b"i" + struct.pack("<III", 15, 0, 60),
             b"i" + struct.pack("<III", 15, 2, 60)), "array header"),
    (damaged(GOOD_FBX, b"i" + struct.pack("<III", 15, 0, 60),
             b"i" + struct.pack("<III", 16, 0, 60)),
     "holds 60 bytes where its header says 16 int32 values"),
    (damaged(GOOD_FBX, b"i" + struct.pack("<III", 15, 0, 60),
             b"d" + struct.pack("<III", 15, 0, 60)), "not an int32 array"),
    (damaged(DEFLATED_FBX, b"\x78\x9c", b"\x00\x00"),
     "does not decompress"),
], ids=["ascii", "not-fbx", "cut-in-an-array", "cut-in-a-name",
        "cut-in-a-header",
        "no-closing-record", "unknown-encoding", "short-array", "wrong-type",
        "bad-deflate"])
def test_an_fbx_that_cannot_be_read_is_unknown_and_says_why(tmp_path, content,
                                                            said):
    """Never a guess, and never the pages of the whole set: a part that is
    not read has no count at all."""
    path = write(tmp_path, "m_0000000.fbx", content)
    for page in PAGES[:3]:
        write(tmp_path, page, "jpg")
    with pytest.raises(ValueError, match=said):
        oracle.fbx_census(path)
    report = unreal_readiness(tmp_path)
    part, = report["parts"]
    assert (part["faces"], part["materials"], part["texture_pages"]) == (
        None, None, None)
    assert said in part["notes"][0] and "Unreal" in part["notes"][0]
    assert report["faces_unknown"] == ["m_0000000.fbx"]
    assert report["slots_unknown"] == ["m_0000000.fbx"]
    assert report["over_material_slots"] == []


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def test_main_exits_0_on_a_clean_export(tmp_path, capsys):
    folder = export_dir(tmp_path)
    preset = write_preset(tmp_path)
    assert oracle.main([str(folder), "--preset", str(preset),
                        "--crs", "epsg:32653", "--expect-type", "2"]) == 0
    assert "export oracle: OK" in capsys.readouterr().out


def test_main_exits_2_when_blocked_and_prints_the_remedy(tmp_path, capsys):
    folder = export_dir(tmp_path, na167_sidecar())
    assert oracle.main([str(folder)]) == 2
    out = capsys.readouterr().out
    assert "[BLOCK] type-local" in out and oracle.MESH_PRESET in out
    assert "export oracle: BLOCKED" in out
    out.encode("ascii")


@pytest.mark.parametrize("sidecar, code", [(None, 0),
                                           (na167_sidecar(), 2)])
def test_the_report_prints_on_a_cp1252_console_whatever_the_path_holds(
        tmp_path, monkeypatch, sidecar, code):
    """A folder name outside cp1252 raised UnicodeEncodeError in the report,
    AFTER the verdict: a clean export exited 1 with a traceback, which the
    tail of an export .bat takes for a failed export."""
    folder = export_dir(tmp_path / "\u6f5c\u6c34_dive", sidecar)
    console = io.TextIOWrapper(io.BytesIO(), encoding="cp1252",
                               errors="strict")
    monkeypatch.setattr(sys, "stdout", console)
    monkeypatch.setattr(sys, "stderr", console)
    assert oracle.main([str(folder), "--crs", "epsg:32653"]) == code
    assert oracle.main([str(folder / "absent")]) == 4
    console.flush()
    printed = console.buffer.getvalue().decode("ascii")
    assert "export oracle: " + ("BLOCKED" if code else "OK") in printed
    assert "\\u6f5c\\u6c34_dive" in printed
    assert "usage error" in printed


def test_main_allow_local_and_expect_type(tmp_path, capsys):
    folder = export_dir(tmp_path, na167_sidecar())
    assert oracle.main([str(folder), "--allow-local"]) == 0
    assert oracle.main([str(folder), "--allow-local",
                        "--expect-type", "2"]) == 2


def test_main_holds_the_sidecar_to_the_crs_it_is_given(tmp_path, capsys):
    folder = export_dir(tmp_path)
    assert oracle.main([str(folder), "--crs", "epsg:32653"]) == 0
    assert oracle.main([str(folder), "--crs", "epsg:32702"]) == 2
    assert "[BLOCK] crs-mismatch" in capsys.readouterr().out


def test_main_exits_2_on_a_directory_with_no_sidecar(tmp_path, capsys):
    assert oracle.main([str(tmp_path)]) == 2
    assert "not a pass" in capsys.readouterr().out


def test_main_json_is_the_verify_dir_result(tmp_path, capsys):
    folder = export_dir(tmp_path)
    assert oracle.main([str(folder), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["ok"] is True and result["files"][0]["findings"]


@pytest.mark.parametrize("argv", [
    [],
    ["{dir}/absent"],
    ["{dir}", "--preset", "{dir}/absent.xml"],
    ["{dir}", "--flight-log", "{dir}/absent.txt"],
    ["{dir}", "--expect-type", "9"],
    ["{dir}", "--no-such-flag"],
])
def test_main_exits_4_on_a_usage_error(tmp_path, capsys, argv):
    """argparse's own exit code is 2, which here means BLOCKED."""
    folder = export_dir(tmp_path)
    argv = [item.replace("{dir}", str(folder)) for item in argv]
    assert oracle.main(argv) == 4
    assert "usage error" in capsys.readouterr().err


def test_main_takes_the_nav_envelope_from_a_flight_log(tmp_path, capsys):
    folder = export_dir(tmp_path)
    log = write(tmp_path, "flight_log_53N.txt", (
        "name;x;y;alt\n"
        "a.jpg;383540.7;627037.0;-1325.1\n"
        "b.jpg;384311.6;628000.0;-968.1\n"))
    assert oracle.main([str(folder), "--flight-log", str(log)]) == 0
    far = write(tmp_path, "other_dive.txt", (
        "name;x;y;alt\na.jpg;348265.0;396250.0;-1030.9\n"
        "b.jpg;349295.2;396914.1;-532.1\n"))
    assert oracle.main([str(folder), "--flight-log", str(far)]) == 2


def fbx_doubles(values, compress=True):
    raw = struct.pack("<%dd" % len(values), *values)
    stored = zlib.compress(raw) if compress else raw
    return (b"d" + struct.pack("<III", len(values), int(compress),
                               len(stored)) + stored)


def fbx_p(name, kind, *numbers):
    """One Properties70 P record: name, type, label, flags, then values."""
    props = (fbx_string(name) + fbx_string(kind) + fbx_string(b"")
             + fbx_string(b"A"))
    for value in numbers:
        props += (b"I" + struct.pack("<i", value) if isinstance(value, int)
                  else b"D" + struct.pack("<d", value))
    return node(b"P", props=props, count=4 + len(numbers))


def fbx_placed(vertices, translation=None, up_axis=None, unit=None,
               version=7400, compress=True, split=False):
    """An FBX with one Model over one (or two) Geometry objects."""
    flat = [v for point in vertices for v in point]
    halves = ([flat[:3 * (len(vertices) // 2)],
               flat[3 * (len(vertices) // 2):]] if split else [flat])
    geometries = [node(b"Geometry",
                       node(b"Vertices", props=fbx_doubles(half, compress)))
                  for half in halves]
    model_props = []
    if translation is not None:
        model_props.append(fbx_p(b"Lcl Translation", b"Lcl Translation",
                                 *translation))
    model = node(b"Model", node(b"Properties70", *model_props),
                 props=(b"L" + struct.pack("<q", 7)
                        + fbx_string(b"part_0\x00\x01Model")
                        + fbx_string(b"Mesh")), count=3)
    settings = []
    if up_axis is not None:
        settings.append(fbx_p(b"UpAxis", b"int", up_axis))
    if unit is not None:
        settings.append(fbx_p(b"UnitScaleFactor", b"double", unit))
    return fbx(node(b"GlobalSettings", node(b"Properties70", *settings)),
               node(b"Objects", *geometries, model), version=version)


@pytest.mark.parametrize("version", [7400, 7500])
@pytest.mark.parametrize("compress", [True, False])
@pytest.mark.parametrize("split", [False, True])
def test_fbx_vertex_bounds_spans_every_geometry(tmp_path, version, compress,
                                                split):
    points = [(383540.25, 627037.5, -1350.0), (384312.0, 628000.125, -968.5),
              (383900.0, 627500.0, -1100.0), (383600.0, 627900.0, -1000.0)]
    path = tmp_path / "m.fbx"
    path.write_bytes(fbx_placed(points, version=version, compress=compress,
                                split=split))
    low, high, count = oracle.fbx_vertex_bounds(path)
    assert count == 4
    assert low == (383540.25, 627037.5, -1350.0)
    assert high == (384312.0, 628000.125, -968.5)


def test_fbx_vertex_bounds_streams_across_piece_boundaries(tmp_path,
                                                           monkeypatch):
    """A triple split across two inflated pieces must still be read whole:
    a 24-byte group cut at a piece boundary was the case a naive
    per-piece frombuffer gets wrong."""
    monkeypatch.setattr(oracle, "_FBX_CHUNK", 7)
    points = [(float(i), float(-i), float(2 * i)) for i in range(50)]
    path = tmp_path / "m.fbx"
    path.write_bytes(fbx_placed(points, compress=False))
    assert oracle.fbx_vertex_bounds(path) == ((0.0, -49.0, 0.0),
                                              (49.0, 0.0, 98.0), 50)


def test_fbx_vertex_bounds_reports_no_vertices_as_none(tmp_path):
    path = tmp_path / "m.fbx"
    path.write_bytes(fbx_part(2))
    assert oracle.fbx_vertex_bounds(path) == (None, None, 0)


def test_fbx_vertex_bounds_refuses_damaged_arrays(tmp_path):
    path = tmp_path / "m.fbx"
    raw = fbx_placed([(1.0, 2.0, 3.0), (4.0, 5.0, 6.0)])
    # Claim seven values: not whole triples.
    at = raw.index(b"d" + struct.pack("<I", 6))
    path.write_bytes(raw[:at + 1] + struct.pack("<I", 7) + raw[at + 5:])
    with pytest.raises(ValueError, match="triples|float64"):
        oracle.fbx_vertex_bounds(path)
    path.write_bytes(b"; FBX 7.4.0 project file\n")
    with pytest.raises(ValueError, match="binary FBX"):
        oracle.fbx_vertex_bounds(path)


def test_fbx_placement_reports_model_transforms_and_units_as_written(
        tmp_path):
    path = tmp_path / "m.fbx"
    path.write_bytes(fbx_placed([(0.0, 0.0, 0.0), (1.0, 1.0, 1.0)],
                                translation=(383926.0, 627518.5, -1159.0),
                                up_axis=2, unit=100.0))
    placed = oracle.fbx_placement(path)
    assert placed["global"] == {"UpAxis": 2, "UnitScaleFactor": 100.0}
    assert placed["models"] == [{"name": "part_0", "type": "Mesh",
                                 "Lcl Translation": [383926.0, 627518.5,
                                                     -1159.0]}]


def test_fbx_placement_leaves_unwritten_properties_absent(tmp_path):
    path = tmp_path / "m.fbx"
    path.write_bytes(fbx_placed([(0.0, 0.0, 0.0)]))
    placed = oracle.fbx_placement(path)
    assert placed == {"global": {}, "models": [{"name": "part_0",
                                                "type": "Mesh"}]}


# --------------------------------------------------------------------------
# A LAS's own coordinate system (review 2026-10-03). A LAS reader places the
# points by the LAS's GeoKeys and never opens the sidecar, so a sidecar that
# names one coordinate system over a LAS that carries another is a cloud
# placed somewhere the oracle never checked: a relabelled sidecar over a LAS
# still at 53S verified 0 BLOCK, 0 WARN.
# --------------------------------------------------------------------------

UTM53S = "epsg:32753 - WGS 84 / UTM zone 53S"
CENTRED_BOX = ((-2.5, -2.5, -2.5), (2.5, 2.5, 2.5))


def las_with(tmp_path, vlrs=None, cs_type="1", crs_name=UTM53, minor=2,
             encoding=0, **kwargs):
    """A LAS of the site and its sidecar: type 1 (the Nira point cloud,
    coordinates in the file) or type 2 (centred, the offset in the
    sidecar)."""
    box, matrix = ((SITE_BOX, IDENTITY) if cs_type == "1"
                   else (CENTRED_BOX, SHIFT))
    return check(tmp_path, sidecar_text(cs_type=cs_type, matrix=matrix,
                                        layers=(), fmt="las",
                                        crs_name=crs_name),
                 None, name="m.las.rsInfo",
                 model=las(box=box, vlrs=vlrs, minor=minor,
                           encoding=encoding), **kwargs)


@pytest.mark.parametrize("cs_type", ["1", "2"])
def test_a_las_carrying_its_sidecars_coordinate_system_passes(tmp_path,
                                                              cs_type):
    findings = las_with(tmp_path, cs_type=cs_type, nav_envelope=NA167_NAV)
    assert codes(findings, "BLOCK") == set()
    said = message(findings, "las-crs")
    assert "user-defined transverse Mercator (central meridian 135.0, " \
           "false northing 0.0) on EPSG:4326" in said


@pytest.mark.parametrize("cs_type", ["1", "2"])
def test_a_las_still_in_the_other_hemisphere_is_blocked(tmp_path, cs_type):
    """The sidecar says 53N; the LAS's false northing still says 53S - what
    a relabel of the sidecar alone leaves."""
    findings = las_with(tmp_path, las_vlrs(false_northing=10000000.0),
                        cs_type=cs_type, nav_envelope=NA167_NAV)
    assert codes(findings, "BLOCK") == {"las-crs-mismatch"}
    said = message(findings, "las-crs-mismatch")
    assert "False northing 10000000.0 vs 0.0" in said
    assert "other hemisphere of the same UTM zone" in said
    assert "hemisphere_relabel" in said and "never opens the sidecar" in said


def test_a_las_in_another_zone_is_blocked_as_a_re_export(tmp_path):
    findings = las_with(tmp_path, las_vlrs(central_meridian=141.0),
                        nav_envelope=NA167_NAV)
    assert codes(findings, "BLOCK") == {"las-crs-mismatch"}
    said = message(findings, "las-crs-mismatch")
    assert "Longitude of natural origin" in said
    assert "hemisphere" not in said and oracle.POINTCLOUD_PRESET in said


def test_a_las_naming_no_coordinate_system_is_blocked(tmp_path):
    findings = las_with(tmp_path, vlrs=(), nav_envelope=NA167_NAV)
    assert codes(findings, "BLOCK") == {"las-crs-unverifiable"}
    assert "names no coordinate system" in message(findings,
                                                   "las-crs-unverifiable")


@pytest.mark.parametrize("code,sidecar,blocked", [
    (32653, UTM53, set()), (32753, UTM53, {"las-crs-mismatch"}),
    (32753, UTM53S, set())])
def test_a_las_with_an_epsg_code_is_held_to_it(tmp_path, code, sidecar,
                                               blocked):
    keys = (1, 1, 0, 3, 1024, 0, 1, 1, 3072, 0, 1, code, 3076, 0, 1, 9001)
    vlrs = [las_vlr(34735, "Georeferencing Information",
                    struct.pack("<%dH" % len(keys), *keys))]
    findings = las_with(tmp_path, vlrs, cs_type="2", crs_name=sidecar)
    # (Under 53S the site's offset is outside the area of use as well.)
    assert codes(findings, "BLOCK") & {"las-crs-mismatch",
                                       "las-crs-unverifiable"} == blocked


@pytest.mark.parametrize("wkt,blocked", [("EPSG:32653", set()),
                                         ("EPSG:32753",
                                          {"las-crs-mismatch"}),
                                         (None, {"las-crs-unverifiable"})])
def test_a_las_14_is_read_by_its_wkt_when_it_says_so(tmp_path, wkt, blocked):
    from pyproj import CRS
    vlrs = [] if wkt is None else [las_vlr(
        2112, "OGC COORDINATE SYSTEM WKT",
        CRS.from_user_input(wkt).to_wkt().encode("utf-8") + b"\x00")]
    findings = las_with(tmp_path, vlrs + las_vlrs(false_northing=1e7),
                        cs_type="2", minor=4, encoding=0x10)
    assert codes(findings, "BLOCK") == blocked


def test_the_las_is_judged_with_the_bytes_a_relabel_will_write(tmp_path):
    """modules.hemisphere_relabel judges the LAS before it patches it: the
    false northing it will write, laid over the file."""
    data = las(vlrs=las_vlrs(false_northing=1e7))
    at = data.index(struct.pack("<d", 1e7))
    findings = check(tmp_path, sidecar_text(cs_type="1", matrix=IDENTITY,
                                            layers=(), fmt="las"),
                     None, name="m.las.rsInfo", model=data,
                     model_patch=(at, struct.pack("<d", 0.0)))
    assert codes(findings, "BLOCK") == set()
    assert (tmp_path / "m.las").read_bytes() == data, "the file was written"


def test_projection_differences_compare_values_not_names(tmp_path):
    from pyproj import CRS
    las_crs, _ = oracle.las_georeferencing(write(tmp_path, "m.las", las()))
    assert oracle.projection_differences(
        las_crs, CRS.from_user_input("EPSG:32653")) == []
    assert oracle.projection_differences(
        las_crs, CRS.from_user_input(
            "+proj=utm +zone=53 +datum=WGS84 +units=m +no_defs")) == []
    (said,) = oracle.projection_differences(
        las_crs, CRS.from_user_input("EPSG:32753"))
    assert said.startswith("False northing")



# --------------------------------------------------------------------------
# Topology, opt-in (verify_dir topology=True, --topology; mesh_topology)
# --------------------------------------------------------------------------

# A unit cube wound outward, 1-based; test_mesh_topology.py holds the same
# meshes to their known answers, this section only how the oracle reports
# them.
CUBE_V = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
          (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
CUBE_F = [(1, 3, 2), (1, 4, 3), (5, 6, 7), (5, 7, 8), (1, 2, 6), (1, 6, 5),
          (2, 3, 7), (2, 7, 6), (3, 4, 8), (3, 8, 7), (4, 1, 5), (4, 5, 8)]
# Two tetrahedra whose tips touch at vertex 4: closed, and not manifold.
TIPS_V = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1),
          (0, 0, 2), (1, 0, 2), (0, 1, 2)]
TIPS_F = [(1, 3, 2), (1, 2, 4), (2, 3, 4), (3, 1, 4),
          (4, 6, 5), (4, 5, 7), (5, 6, 7), (6, 4, 7)]


def obj_with(vertices, faces):
    """An OBJ in RealityScan's layout ("v/vt" tokens), its header comment
    counting what it holds, so that only its topology is in question."""
    return ("#\n# Wavefront OBJ file\n# Created in RealityScan\n"
            "# Engine version v2.2.0.119430\n# %d vertices, %d faces\n#\n"
            "mtllib m.mtl\n" % (len(vertices), len(faces))
            + "".join("v %g %g %g\n" % v for v in vertices)
            + "vt 0 0\nusemtl m_u1_v1\n"
            + "".join("f %s\n" % " ".join("%d/1" % i for i in face)
                      for face in faces))


def topology_part(folder, name, faces, vertices=CUBE_V):
    """A part as RealityScan writes one - the vertices its faces use,
    renumbered - with its own sidecar."""
    used = sorted({v for face in faces for v in face})
    local = {v: i + 1 for i, v in enumerate(used)}
    write(folder, name, obj_with([vertices[v - 1] for v in used],
                                 [tuple(local[v] for v in face)
                                  for face in faces]))
    write(folder, name + ".rsInfo", sidecar_text())


def topology_codes(result, severity=None):
    return sorted((os.path.basename(entry["sidecar"]), f["severity"],
                   f["code"])
                  for entry in result["files"] for f in entry["findings"]
                  if (f["code"].startswith("topology")
                      or f["code"] == oracle.TOPOLOGY_CODE)
                  and severity in (None, f["severity"]))


def topology_message(result, code):
    return next(f["message"] for entry in result["files"]
                for f in entry["findings"] if f["code"] == code)


def test_topology_is_not_read_unless_asked(tmp_path, monkeypatch):
    """Off by default: it reads every face, and no export driver asks for
    it. A model that is not manifold passes the default verify untouched."""
    from modules import mesh_topology

    def unasked(*args, **kwargs):
        raise AssertionError("faces read without topology=True")

    monkeypatch.setattr(mesh_topology, "check_group", unasked)
    folder = export_dir(tmp_path)
    write(folder, "m.obj", obj_with(TIPS_V, TIPS_F))
    result = verify_dir(folder, crs="epsg:32653")
    assert result["ok"] is True and topology_codes(result) == []
    assert "from every face" not in result["message"]


def test_topology_counts_are_info_on_a_manifold_model(tmp_path):
    """The two-face OBJ every verify_dir test uses: one triangle wound both
    ways, closed and manifold, the second face a duplicate."""
    folder = export_dir(tmp_path)
    result = verify_dir(folder, crs="epsg:32653", topology=True)
    assert result["ok"] is True
    assert topology_codes(result) == [("m.obj.rsInfo", "INFO", "topology")]
    said = topology_message(result, "topology")
    assert said.startswith("m.obj: MANIFOLD, watertight - 2 faces")
    assert "duplicate 1 faces" in said
    assert result["message"].endswith("topology read from every face")
    json.dumps(result)


def test_a_model_that_is_not_manifold_is_blocked_when_asked(tmp_path):
    folder = export_dir(tmp_path)
    write(folder, "m.obj", obj_with(TIPS_V, TIPS_F))
    assert verify_dir(folder, crs="epsg:32653")["ok"] is True
    result = verify_dir(folder, crs="epsg:32653", topology=True)
    assert result["ok"] is False
    assert topology_codes(result) == [
        ("m.obj.rsInfo", "BLOCK", "non-manifold"),
        ("m.obj.rsInfo", "INFO", "topology")]
    said = topology_message(result, "non-manifold")
    assert "0 non-manifold edge(s)" in said
    assert "1 non-manifold vertex(es)" in said
    assert "nonmanifold vertices [[4, 2]]" in said
    assert "-closeHoles then -cleanModel" in said


def test_a_by_parts_set_is_judged_welded_not_part_by_part(tmp_path):
    """The cube as lids and a band missing triangle 1-2-6: inside the band,
    cube vertex 6 looks pinched (its faces are joined only through the
    lid's); welded, the model is manifold with one hole. No BLOCK."""
    folder = tmp_path / "obj"
    folder.mkdir()
    topology_part(folder, "m_0000000.obj", CUBE_F[:4])
    topology_part(folder, "m_0000001.obj", CUBE_F[5:])
    result = verify_dir(folder, crs="epsg:32653", topology=True)
    assert result["ok"] is True
    assert topology_codes(result) == [
        ("m_0000000.obj.rsInfo", "INFO", "topology"),
        ("m_0000000.obj.rsInfo", "INFO", "topology-set"),
        ("m_0000001.obj.rsInfo", "INFO", "topology")]
    part = next(f["message"] for entry in result["files"]
                for f in entry["findings"]
                if entry["sidecar"].endswith("m_0000001.obj.rsInfo")
                and f["code"] == "topology")
    assert part.startswith("m_0000001.obj: NOT MANIFOLD")
    assert "seams with the other parts are boundaries by construction" in part
    assert "(seam edges 7, open 2)" in part
    whole = topology_message(result, "topology-set")
    assert whole.startswith("m_NNNNNNN.obj, its 2 parts welded along their "
                            "shared boundary edges: MANIFOLD, not "
                            "watertight")
    assert "boundary 3 edges in 1 loop(s)" in whole


def test_an_edge_on_three_part_boundaries_blocks_the_set(tmp_path):
    folder = tmp_path / "obj"
    folder.mkdir()
    vertices = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1)]
    for index, apex in enumerate((3, 4, 5)):
        topology_part(folder, "m_%07d.obj" % index, [(1, 2, apex)],
                      vertices)
    result = verify_dir(folder, crs="epsg:32653", topology=True)
    assert result["ok"] is False
    blocks = topology_codes(result, "BLOCK")
    assert blocks == [("m_0000000.obj.rsInfo", "BLOCK", "non-manifold")]
    said = topology_message(result, "non-manifold")
    assert said.startswith("m_NNNNNNN.obj, welded from its 3 parts, is not "
                           "manifold: 1 non-manifold edge(s)")
    assert "m_0000000.obj:1" in said


def test_a_face_lying_on_another_part_blocks_the_set(tmp_path):
    """Review 2026-10-03: the cube in one part and one more copy of a cube
    face in another share no boundary edge, so welded along seams the set
    read MANIFOLD (INFO only) where one file of the same faces is not. The
    coordinates the parts share with no seam between them make the set
    not judged: a BLOCK, and nothing passes."""
    folder = tmp_path / "obj"
    folder.mkdir()
    topology_part(folder, "m_0000000.obj", CUBE_F)
    topology_part(folder, "m_0000001.obj", [CUBE_F[6]])
    result = verify_dir(folder, crs="epsg:32653", topology=True)
    assert result["ok"] is False
    assert topology_codes(result, "BLOCK") == [
        ("m_0000000.obj.rsInfo", "BLOCK", "topology-unchecked")]
    said = topology_message(result, "topology-unchecked")
    assert said.startswith("m_NNNNNNN.obj could not be judged as one model: "
                           "3 coordinate(s) are held by two parts")
    assert "m_0000001.obj:1" in said and "as ONE OBJ" in said
    assert "NOT JUDGED (3 coordinate(s)" in topology_message(
        result, "topology-set")


def test_a_model_that_cannot_be_read_is_blocked_under_topology(tmp_path):
    folder = export_dir(tmp_path)
    write(folder, "m.obj", obj_with(CUBE_V[:3], [(1, 2, 9), (1, 3, 2)]))
    assert verify_dir(folder, crs="epsg:32653")["ok"] is True
    result = verify_dir(folder, crs="epsg:32653", topology=True)
    assert result["ok"] is False
    assert topology_codes(result) == [
        ("m.obj.rsInfo", "BLOCK", "topology-unreadable")]
    assert "names vertex number 9" in topology_message(
        result, "topology-unreadable")


def test_a_set_with_a_part_that_cannot_be_read_is_not_judged(tmp_path):
    folder = tmp_path / "obj"
    folder.mkdir()
    topology_part(folder, "m_0000000.obj", CUBE_F[:4])
    topology_part(folder, "m_0000001.obj", CUBE_F[4:])
    write(folder, "m_0000001.obj", obj_with(CUBE_V[:3], [(1, 2, 9)]))
    result = verify_dir(folder, crs="epsg:32653", topology=True)
    assert result["ok"] is False
    assert topology_codes(result, "BLOCK") == [
        ("m_0000000.obj.rsInfo", "BLOCK", "topology-unreadable"),
        ("m_0000001.obj.rsInfo", "BLOCK", "topology-unreadable")]


def test_a_mesh_format_the_reader_does_not_parse_is_blocked_when_asked(
        tmp_path):
    """Asked for and not answered is not a pass: an FBX's faces are not
    read by mesh_topology."""
    folder = tmp_path / "fbx"
    folder.mkdir()
    write(folder, "m.fbx", fbx_part(2))
    write(folder, "m.fbx.rsInfo", sidecar_text(fmt="fbx"))
    plain = verify_dir(folder, crs="epsg:32653")
    assert topology_codes(plain) == []
    result = verify_dir(folder, crs="epsg:32653", topology=True)
    assert result["ok"] is False
    assert topology_codes(result) == [
        ("m.fbx.rsInfo", "BLOCK", "topology-unchecked")]
    assert "Export the same model as OBJ" in topology_message(
        result, "topology-unchecked")


def test_a_point_cloud_has_no_topology(tmp_path):
    result = verify_dir(las_dir(tmp_path, las()), topology=True)
    assert topology_codes(result) == []


def test_main_topology_blocks_a_model_that_is_not_manifold(tmp_path,
                                                          capsys):
    folder = export_dir(tmp_path)
    assert oracle.main([str(folder), "--topology"]) == 0
    assert "[INFO] topology  m.obj.rsInfo" in capsys.readouterr().out
    write(folder, "m.obj", obj_with(TIPS_V, TIPS_F))
    assert oracle.main([str(folder)]) == 0
    capsys.readouterr()
    assert oracle.main([str(folder), "--topology", "--json"]) == 2
    result = json.loads(capsys.readouterr().out)
    assert ("m.obj.rsInfo", "BLOCK", "non-manifold") in topology_codes(
        result)
    assert oracle.main([str(folder), "--topology"]) == 2
    out = capsys.readouterr().out
    assert "[BLOCK] non-manifold  m.obj.rsInfo" in out
    out.encode("ascii")
