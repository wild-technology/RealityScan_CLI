"""Cesium ion placement: CRS, frame resolution and the vertical datum.

Every case here traces to something found on real data (2026-08-31):

- the NA168 H2080 OBJ sits in a local frame ~350 km from its site, so the
  ``transformToModel`` reading is load-bearing and must be DERIVED, not
  assumed - the matrix has no single obvious reading;
- the pipeline's Z is a depth below the SEA SURFACE while ion reads every
  height as ellipsoidal, and PROJ silently applies a ZERO geoid correction
  when the grid is missing;
- the three assets already on the ion account sit at the sea surface, which
  is what happens when nobody checks placement after upload.

And one found on 2026-10-01: the NA167 H2075 exports went out in the LOCAL
frame (coordinate type 0, Grid plane) carrying a perfectly valid CRS label and
an identity ``transformToModel``. The resolver took the identity to mean
"already global", skipped every check, and planned the mesh on the equator.
So the coordinate type is a gate, and "already global" is a claim that has to
validate like any other reading.

Hermetic: no network, no RealityScan, no multi-GB fixtures. The geoid tests
exercise the guard rather than the grid, so they pass with or without
cdn.proj.org reachable.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

np = pytest.importorskip("numpy")

from modules.cesium_placement import (  # noqa: E402
    MAX_PLAUSIBLE_EXTENT_M, NAV_ENVELOPE_PAD_M, PLACEABLE_MESH_PRESET,
    PlacementError, apply_interpretation, find_rsinfo, geoid_separation,
    msl_to_ellipsoidal, nav_envelope_from_flight_log, parse_rsinfo,
    plan_placement, read_obj_vertices, resolve_to_global, rewrite_obj_local,
    to_local_enu)

# The real NA168 H2080 sidecar matrix, verbatim.
NA168_MATRIX = ("0 0 1 348355.8364815 1 0 0 396321.994618801 "
                "0 1 0 -587.41083970014 0 0 0 1")

RSINFO_ELEMENT = """<Model globalCoordinateSystem="+proj=utm +zone=53 +datum=WGS84 +units=m +no_defs"
   globalCoordinateSystemName="epsg:32653 - WGS 84 / UTM zone 53N" exportCoordinateSystemType="2">
  <globalCoordinateSystemWkt>PROJCS["WGS_1984_UTM_Zone_53N"]</globalCoordinateSystemWkt>
  <transformToModel>%s</transformToModel>
  <Header magic="5786959" version="1"/>
</Model>
<ModelExport exportBinary="1"/>
""" % NA168_MATRIX

RSINFO_ATTRIBUTE = """<Model globalCoordinateSystem="+proj=utm +zone=4 +datum=WGS84 +units=m +no_defs"
   globalCoordinateSystemName="epsg:32604 - WGS 84 / UTM zone 4N" exportCoordinateSystemType="1"
   transformToModel="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1">
  <Header magic="5786959" version="1"/>
</Model>
"""

IDENTITY = "1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"

# The real NA167 H2075_048 obj_metric sidecar (2026-10-01), verbatim except
# that <CalibrationExportSettings> - undistortion settings, nothing about the
# frame - is dropped. Everything about it looks placeable: a real EPSG code,
# the matching PROJ string and WKT, an identity matrix. Only the type says
# the vertices are local.
NA167_RSINFO = """<Model globalCoordinateSystem="+proj=utm +zone=53 +datum=WGS84 +units=m +no_defs"
   globalCoordinateSystemName="epsg:32653 - WGS 84 / UTM zone 53N" exportCoordinateSystemType="0"
   transformToModel="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1" componentId="{0033F17D-B8D8-4552-8102-0A8E3C4C2E5A}">
  <globalCoordinateSystemWkt>PROJCS["WGS_1984_UTM_Zone_53N",GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",0.0],PARAMETER["Central_Meridian",135.0],PARAMETER["Scale_Factor",0.9996],PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]</globalCoordinateSystemWkt>
  <Header magic="5786959" version="2"/>
</Model>
<ModelExport exportBinary="1" exportInfoFile="1" exportVertices="1" exportVertexColors="2"
   exportVertexColorSpace="1" exportVertexNormals="1" exportTriangles="1"
   exportTriangleStrips="0" meshColor="1 1 1" tileType="0" exportTextureAlpha="0"
   exportToOneTexture="0" embedTextures="0" shrinkTextures="0" oneTextureMaxSide="8192"
   oneTextureUsePow2TexSide="1" exportCoordinateSystemType="0" settingsAnchor="0 0 0"
   settingsRotation="0 0 0" settingsScale="1 1 1" normalSpace="2" normalRange="0"
   normalFlip="0 1 0" formatAndVersionUID="obj 000 " exportModelByParts="0"
   exportRandomPartColor="0" exportCameras="0" exportCamerasAsModelPart="0"
   exportMaterials="0" numberAsciiFormatting="5" authorComment="" exportedLayerCount="3"
   classificationLayer="-1" moreDetails="">
  <Header magic="5786949" version="6"/>
  <Layer0 type="5" textureLayerIndex="0" textureWicContainerFormat="{1B7CFAF4-713F-473C-BBCD-6137425FAEAF}"
     textureWicPixelFormat="{6FDDC324-4E03-4BFE-B185-3D77768DC90F}" textureExtension="png"
     mapQualityToColor="0"/>
  <Layer1 type="1" textureLayerIndex="0" textureWicContainerFormat="{19E4A5AA-5662-4FC5-A0C0-1758028E1057}"
     textureWicPixelFormat="{6FDDC324-4E03-4BFE-B185-3D77768DC90C}" textureExtension="jpg"
     mapQualityToColor="0"/>
  <Layer2 type="2" textureLayerIndex="0" textureWicContainerFormat="{19E4A5AA-5662-4FC5-A0C0-1758028E1057}"
     textureWicPixelFormat="{6FDDC324-4E03-4BFE-B185-3D77768DC90C}" textureExtension="jpg"
     mapQualityToColor="0"/>
</ModelExport>
"""

# The envelope of the NA167 H2075 dive, from its own flight log
# (flight_log_53N.txt).
NA167_NAV = {"east": (383540.755388, 384311.665131),
             "north": (627037.037624, 628000.016275),
             "alt": (-1325.166482, -968.15514)}

# The REAL transformToModel of every type 2, zero-rotation export of
# component 048 in the export-frame probe (FINDINGS 2026-10-02), verbatim:
# the offset in the last column, ADDED to a vertex. Its northing is
# 10,000,000 m low - the alignment was georeferenced under 53 SOUTH.
NA167_SHIFT = ("1 0 0 383676.587746766 0 1 0 -9372945.93447618 "
               "0 0 1 -1246.13599098753 0 0 0 1")

# The one synthetic offset: the real one in the right hemisphere (northing
# 10,000,000 m up), where component 048 really is - inside the nav envelope.
# The probe could not write it, and a mesh that PLACES needs it.
NA167_SITE = (383676.587746766, 627054.06552382, -1246.13599098753)
SHIFT_TO_SITE = NA167_SHIFT.replace("-9372945.93447618", "627054.06552382")
assert SHIFT_TO_SITE != NA167_SHIFT

# The bounding boxes the probe's a_obj_t2_r0 and a_obj_t1_r0 hold, from
# their "v" lines: the same mesh, centred and in 53N coordinates at 84.3 S.
NA167_T2_BOX = ((-2.0054, -1.1057, -0.9701), (1.9532, 0.7813, 1.5471))
NA167_T1_BOX = ((383674.5823, -9372947.0402, -1247.1061),
                (383678.5409, -9372945.1532, -1244.5889))

# The attributes FINDINGS quotes from the first type 3 sidecar this pipeline
# wrote (NA165 H2060 zone_all_c17, 2026-09-01). H2060 is in UTM 2 SOUTH; the
# 55N label is a leftover project setting and the vertices are ECEF.
NA165_RSINFO = """<Model globalCoordinateSystem="+proj=utm +zone=55 +datum=WGS84 +units=m +no_defs"
   globalCoordinateSystemName="epsg:32655 - WGS 84 / UTM zone 55N" exportCoordinateSystemType="3"
   transformToModel="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1">
  <Header magic="5786959" version="2"/>
</Model>
"""


def na167_sidecar(cs_type="0", matrix=IDENTITY):
    """The NA167 sidecar re-exported: another coordinate type (None drops the
    attribute), another matrix (None drops that too)."""
    declared = 'exportCoordinateSystemType="0"'
    stored = 'transformToModel="%s"' % IDENTITY
    assert NA167_RSINFO.count(declared) == 2 and stored in NA167_RSINFO
    return (NA167_RSINFO
            .replace(declared, "" if cs_type is None
                     else 'exportCoordinateSystemType="%s"' % cs_type)
            .replace(stored, "" if matrix is None
                     else 'transformToModel="%s"' % matrix))


def na167_local_vertices(n=64):
    """What the type 0 export holds: points in the bounding box measured on
    NA167_H2075_048.obj - 1,740,295 vertices, all within 3 m of the origin."""
    rng = np.random.default_rng(0)
    return np.c_[rng.uniform(-2.13, 1.92, n),
                 rng.uniform(-0.78, 0.91, n),
                 rng.uniform(-0.97, 1.55, n)]


def na167_site_vertices(n=64):
    """The same patch where it really is, inside the dive's nav envelope."""
    return na167_local_vertices(n) + np.array(NA167_SITE)


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


# --------------------------------------------------------------------------
# sidecar parsing
# --------------------------------------------------------------------------

def test_parses_matrix_from_child_element(tmp_path):
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo", RSINFO_ELEMENT))
    assert info.epsg == "EPSG:32653"
    assert info.crs == "EPSG:32653"
    assert info.export_cs_type == "2"
    assert len(info.transform) == 16
    assert info.transform[3] == pytest.approx(348355.8364815)


def test_parses_matrix_from_attribute(tmp_path):
    # The LAS sidecar carries the matrix as an attribute, not a child.
    info = parse_rsinfo(write(tmp_path, "m.las.rcInfo", RSINFO_ATTRIBUTE))
    assert info.epsg == "EPSG:32604"
    assert info.transform == tuple(np.eye(4).reshape(-1))


# The <Model> tag of the relabel proof's sidecars (2026-10-03, every format
# exported under epsg:32753), verbatim: the PROJ string is a CHILD ELEMENT
# under 32753, where the probe's 32653 sidecars carry it as an attribute.
RSINFO_53S = """<Model globalCoordinateSystemName="epsg:32753 - WGS 84 / UTM zone 53S" exportCoordinateSystemType="2"
   componentId="{0033F17D-B8D8-4552-8102-0A8E3C4C2E5A}">
  <globalCoordinateSystem>+proj=utm +zone=53 +south +datum=WGS84 +units=m +no_defs</globalCoordinateSystem>
  <globalCoordinateSystemWkt>PROJCS["WGS_1984_UTM_Zone_53S",GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",10000000.0],PARAMETER["Central_Meridian",135.0],PARAMETER["Scale_Factor",0.9996],PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]</globalCoordinateSystemWkt>
  <transformToModel>1 0 0 383676.587746766 0 1 -0 627054.065523816 0 0 1 -1246.13599098753 0 0 0 1</transformToModel>
  <Header magic="5786959" version="2"/>
</Model>
"""
PROJ_53S = "+proj=utm +zone=53 +south +datum=WGS84 +units=m +no_defs"


def test_the_proj_string_is_read_from_its_element_form(tmp_path):
    # It used to be read from the attribute alone, so crs_proj was silently
    # None for every 32753 sidecar; RSInfo.crs prefers the EPSG code of the
    # name, which is why nothing broke yet.
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo", RSINFO_53S))
    assert info.crs_proj == PROJ_53S
    assert info.epsg == info.crs == "EPSG:32753"
    assert info.crs_wkt.startswith('PROJCS["WGS_1984_UTM_Zone_53S"')
    assert info.transform[7] == pytest.approx(627054.065523816)


def test_the_proj_string_is_still_read_from_its_attribute_form(tmp_path):
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo", RSINFO_ELEMENT))
    assert info.crs_proj == "+proj=utm +zone=53 +datum=WGS84 +units=m +no_defs"


def test_a_label_written_twice_must_agree_with_itself(tmp_path):
    both = RSINFO_53S.replace(
        "<Model ", '<Model globalCoordinateSystem="%s" ' % PROJ_53S, 1)
    assert parse_rsinfo(write(tmp_path, "a.obj.rsInfo", both)).crs_proj \
        == PROJ_53S
    differing = RSINFO_53S.replace(
        "<Model ", '<Model globalCoordinateSystem="+proj=utm +zone=53 '
        '+datum=WGS84 +units=m +no_defs" ', 1)
    with pytest.raises(PlacementError, match="twice"):
        parse_rsinfo(write(tmp_path, "b.obj.rsInfo", differing))


def test_parse_rsinfo_can_judge_text_that_is_not_on_disk_yet(tmp_path):
    # modules.hemisphere_relabel has the oracle judge a relabel before it
    # writes one byte.
    path = write(tmp_path, "m.obj.rsInfo", RSINFO_ELEMENT)
    info = parse_rsinfo(path, RSINFO_53S)
    assert info.path == path and info.epsg == "EPSG:32753"
    assert parse_rsinfo(path).epsg == "EPSG:32653"


def test_sidecar_without_model_tag_is_an_error(tmp_path):
    path = write(tmp_path, "m.obj.rsInfo", "<ModelExport exportBinary='1'/>")
    with pytest.raises(PlacementError, match="no <Model> tag"):
        parse_rsinfo(path)


def test_malformed_matrix_is_refused_not_guessed(tmp_path):
    bad = RSINFO_ELEMENT.replace(NA168_MATRIX, "1 0 0 0 0 1 0 0")
    with pytest.raises(PlacementError, match="expected"):
        parse_rsinfo(write(tmp_path, "m.obj.rsInfo", bad))


def test_sidecar_without_crs_names_the_remedy(tmp_path):
    path = write(tmp_path, "m.obj.rsInfo", "<Model><Header version='1'/></Model>")
    info = parse_rsinfo(path)
    with pytest.raises(PlacementError, match="MvsExportIsGeoreferenced"):
        _ = info.crs


def test_find_rsinfo_matches_case_insensitively(tmp_path):
    obj = write(tmp_path, "m.obj", "v 0 0 0\n")
    write(tmp_path, "m.obj.rsinfo", RSINFO_ELEMENT)
    assert find_rsinfo(obj) is not None


def test_find_rsinfo_returns_none_when_absent(tmp_path):
    assert find_rsinfo(write(tmp_path, "m.obj", "v 0 0 0\n")) is None


# --------------------------------------------------------------------------
# frame resolution - the NA168 case
# --------------------------------------------------------------------------

def na168_vertices(n=64):
    """Model-frame points that map to the real site under the true reading."""
    rng = np.random.default_rng(0)
    # True global site: E ~348355, N ~396320, Z ~ -585.
    east = 348355.0 + rng.uniform(-6, 6, n)
    north = 396320.0 + rng.uniform(-6, 6, n)
    depth = -585.0 + rng.uniform(-15, 15, n)
    # Invert the established mapping E=x+396321.994618801,
    # N=y-587.41083970014, Z=z+348355.8364815.
    return np.c_[east - 396321.994618801,
                 north + 587.41083970014,
                 depth - 348355.8364815]


def test_resolves_the_real_na168_frame(tmp_path):
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo", RSINFO_ELEMENT))
    vertices = na168_vertices()
    out, interp = resolve_to_global(vertices, info)
    assert interp is not None
    assert out[:, 0].min() > 348_000 and out[:, 0].max() < 349_000
    assert out[:, 1].min() > 396_000 and out[:, 1].max() < 397_000
    assert -620 < out[:, 2].min() and out[:, 2].max() < -550


def test_identity_transform_passes_through_only_once_validated(tmp_path):
    """An identity matrix is a CLAIM that the vertices are global. These are
    (UTM 4N, off Oahu), so they come back untouched; the refusals below are
    the other half of the contract."""
    info = parse_rsinfo(write(tmp_path, "m.las.rcInfo", RSINFO_ATTRIBUTE))
    vertices = np.array([[600000.0, 2345000.0, -1200.0]])
    out, interp = resolve_to_global(vertices, info)
    assert interp is None
    assert np.allclose(out, vertices)


def test_geometry_outside_the_declared_crs_is_refused(tmp_path):
    """A mesh that no reading can place is an error, never a best guess."""
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo", RSINFO_ELEMENT))
    absurd = np.full((16, 3), 5.0e9)
    with pytest.raises(PlacementError, match="no reading of transformToModel"):
        resolve_to_global(absurd, info)


def test_nav_envelope_can_veto_a_crs_valid_reading(tmp_path):
    """The CRS area of use is coarse; the dive's own nav is the tighter
    oracle and must be able to reject."""
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo", RSINFO_ELEMENT))
    vertices = na168_vertices()
    wrong = {"east": (500000.0, 500100.0),
             "north": (100000.0, 100100.0),
             "alt": (-10.0, 0.0)}
    with pytest.raises(PlacementError):
        resolve_to_global(vertices, info, nav_envelope=wrong)


def test_reflections_are_rejected_before_scoring(tmp_path):
    """The E/N swap the CRS bounds cannot see.

    On this site easting (~348 355) and northing (~396 320) are each
    plausible as the other, so perm(1,2,0) and perm(2,1,0) both land every
    vertex inside UTM 53N. They differ by one axis swap, which is a
    reflection - determinant -1 - so only the proper one survives.
    """
    from modules.cesium_placement import Interpretation, preserves_orientation
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo", RSINFO_ELEMENT))
    proper = Interpretation("row-major", "Mv", (1, 2, 0))
    mirrored = Interpretation("row-major", "Mv", (2, 1, 0))
    assert preserves_orientation(info.transform, proper)
    assert not preserves_orientation(info.transform, mirrored)


def test_resolution_does_not_need_a_flight_log(tmp_path):
    """Nav is a second opinion, not a prerequisite - proven on the real
    NA168 matrix, which resolves identically with and without it."""
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo", RSINFO_ELEMENT))
    vertices = na168_vertices()
    without, interp_a = resolve_to_global(vertices, info)
    envelope = {"east": (348265.0, 349295.3),
                "north": (396250.0, 396914.2),
                "alt": (-1030.92, -532.16)}
    with_nav, interp_b = resolve_to_global(vertices, info,
                                           nav_envelope=envelope)
    assert str(interp_a) == str(interp_b)
    assert np.allclose(without, with_nav)


def test_apply_interpretation_is_pure(tmp_path):
    from modules.cesium_placement import Interpretation
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo", RSINFO_ELEMENT))
    vertices = na168_vertices(8)
    before = vertices.copy()
    apply_interpretation(vertices, info.transform,
                         Interpretation("row-major", "Mv", (1, 2, 0)))
    assert np.array_equal(vertices, before)


# --------------------------------------------------------------------------
# the export coordinate type - the NA167 case
# --------------------------------------------------------------------------

def assert_names_the_reexport(message):
    """Every refusal of an unplaceable export says what to redo it with."""
    assert 'coordinate type 2 "Shifted project output"' in message
    assert PLACEABLE_MESH_PRESET in message
    assert PLACEABLE_MESH_PRESET.endswith(
        "ModelExportParamsObj_MetricShifted.xml")
    assert "-setProjectCoordinateSystem" in message
    assert "-setOutputCoordinateSystem" in message


@pytest.mark.parametrize("vertices",
                         [na167_local_vertices, na167_site_vertices],
                         ids=["as-exported", "even-if-they-validated"])
def test_grid_plane_export_is_refused_despite_a_valid_crs_label(tmp_path,
                                                               vertices):
    """The real NA167 sidecar. Its CRS label is valid and its matrix is the
    identity, which is exactly why the mesh was planned on the equator.

    The refusal is on the TYPE, not on the geometry: it holds for the local
    vertices the export really wrote and for vertices that would pass every
    geometric check, which is the case that fails if the gate is removed."""
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo", NA167_RSINFO))
    assert info.crs == "EPSG:32653"
    assert info.export_cs_type == "0"
    with pytest.raises(PlacementError,
                       match='exported with coordinate type 0 "Grid plane"'
                       ) as refusal:
        resolve_to_global(vertices(), info, nav_envelope=NA167_NAV)
    assert "LOCAL scene frame" in str(refusal.value)
    assert_names_the_reexport(str(refusal.value))


def test_grid_plane_export_is_refused_whatever_its_matrix(tmp_path):
    """The sibling NA167 export (obj, MvsExportScale 100) wrote type 0 with a
    0.01 scale matrix instead of the identity. Still local, still refused on
    the type rather than left to the candidate readings."""
    scaled = "0.01 0 0 0 0 0.01 0 0 0 0 0.01 0 0 0 0 1"
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo",
                              na167_sidecar(matrix=scaled)))
    with pytest.raises(PlacementError,
                       match="exported with coordinate type 0"):
        resolve_to_global(na167_local_vertices() * 100.0, info)


@pytest.mark.parametrize("vertices", [
    # Measured on the NA165 export: ECEF magnitudes under a UTM 55N label.
    np.array([[-6070900.0, -1175001.0, -1555379.0],
              [-6070897.0, -1174995.0, -1555375.0]]),
    # Vertices the 55N label WOULD describe - the gate must not need the
    # geometry to disagree.
    np.array([[500000.0, 1000000.0, -690.0], [500004.0, 1000004.0, -688.0]]),
], ids=["as-exported", "even-if-they-validated"])
def test_same_as_xmp_export_is_refused(tmp_path, vertices):
    """Type 3 writes ECEF geometry beside a stale project CRS label: NA165
    H2060 is in UTM 2 SOUTH and its sidecar says 55N, 16,000 km away."""
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo", NA165_RSINFO))
    assert info.crs == "EPSG:32655"
    with pytest.raises(PlacementError,
                       match='exported with coordinate type 3 "Same as XMP"'
                       ) as refusal:
        resolve_to_global(vertices, info)
    assert "ECEF" in str(refusal.value)
    assert "stale project label" in str(refusal.value)
    assert_names_the_reexport(str(refusal.value))


def test_an_unknown_coordinate_type_is_refused_not_assumed_placeable(tmp_path):
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo",
                              na167_sidecar(cs_type="7")))
    with pytest.raises(PlacementError, match="not one of the four"):
        resolve_to_global(na167_site_vertices(), info)


@pytest.mark.parametrize("cs_type", ["1", None])
def test_placeable_types_resolve_when_the_vertices_are_global(tmp_path,
                                                              cs_type):
    """Type 1 bakes the global coordinates in; a sidecar with no type at all
    is not presumed bad. Both still have to validate."""
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo",
                              na167_sidecar(cs_type=cs_type)))
    assert info.export_cs_type == cs_type
    vertices = na167_site_vertices()
    out, interp = resolve_to_global(vertices, info, nav_envelope=NA167_NAV)
    assert interp is None
    assert np.array_equal(out, vertices)


def test_translation_only_type2_resolves(tmp_path):
    """The export this pipeline moved to: type 2, zero rotation, so the
    matrix is the offset to the site and the vertices are centred (the form
    every probe export took). It must resolve through the candidate
    readings to the plain one - no axis permutation - with and without the
    flight log."""
    info = parse_rsinfo(write(
        tmp_path, "m.obj.rsInfo",
        na167_sidecar(cs_type="2", matrix=SHIFT_TO_SITE)))
    local = na167_local_vertices()
    for envelope in (None, NA167_NAV):
        out, interp = resolve_to_global(local, info, nav_envelope=envelope)
        assert interp is not None and interp.perm == (0, 1, 2)
        assert np.allclose(out, local + np.array(NA167_SITE))


# --------------------------------------------------------------------------
# "already global" is validated, not believed
# --------------------------------------------------------------------------

@pytest.mark.parametrize("cs_type", ["1", None])
def test_identity_with_local_vertices_is_refused(tmp_path, cs_type):
    """The NA167 geometry behind a type that passes the gate. Before the
    hardening an identity matrix returned early and skipped the area-of-use
    test; now the vertices themselves give the export away, with no flight
    log needed: easting ~0 is 500 km west of the zone's central meridian."""
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo",
                              na167_sidecar(cs_type=cs_type)))
    with pytest.raises(PlacementError,
                       match="vertices are not in the declared CRS EPSG:32653"
                       ) as refusal:
        resolve_to_global(na167_local_vertices(), info)
    message = str(refusal.value)
    assert "an identity transformToModel" in message
    assert "only 0.0000 of the sampled vertices" in message
    assert "local-frame export" in message
    assert_names_the_reexport(message)


def test_a_missing_matrix_with_local_vertices_is_refused(tmp_path):
    """The other early return: no transformToModel at all."""
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo",
                              na167_sidecar(cs_type="1", matrix=None)))
    assert info.transform is None
    with pytest.raises(PlacementError,
                       match="vertices are not in the declared CRS"
                       ) as refusal:
        resolve_to_global(na167_local_vertices(), info)
    assert "no transformToModel" in str(refusal.value)


def test_a_missing_matrix_with_global_vertices_passes_through(tmp_path):
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo",
                              na167_sidecar(cs_type="1", matrix=None)))
    vertices = na167_site_vertices()
    out, interp = resolve_to_global(vertices, info, nav_envelope=NA167_NAV)
    assert interp is None and np.array_equal(out, vertices)


def test_the_nav_envelope_can_veto_an_already_global_mesh(tmp_path):
    """A UTM zone is 6 degrees wide, so the area of use accepts a mesh 5 km
    from the dive. The flight log does not."""
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo",
                              na167_sidecar(cs_type="1")))
    elsewhere = na167_site_vertices() + np.array([5000.0, 0.0, 0.0])
    out, _ = resolve_to_global(elsewhere, info)
    assert np.array_equal(out, elsewhere)
    with pytest.raises(PlacementError,
                       match="vertices are not in the declared CRS"
                       ) as refusal:
        resolve_to_global(elsewhere, info, nav_envelope=NA167_NAV)
    assert "nav envelope" in str(refusal.value)
    assert "different dive" in str(refusal.value)


@pytest.mark.parametrize("cs_type, matrix", [("1", IDENTITY),
                                             ("2", SHIFT_TO_SITE)],
                         ids=["already-global", "candidate-reading"])
def test_seafloor_below_the_deepest_camera_is_inside_the_padded_envelope(
        tmp_path, cs_type, matrix):
    """The envelope is where the CAMERAS were; the seafloor is below them.
    A component under the deepest stretch of the dive lies wholly outside
    the raw altitude range, so both paths test against the envelope padded
    by NAV_ENVELOPE_PAD_M - and still refuse what is beyond the pad."""
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo",
                              na167_sidecar(cs_type=cs_type, matrix=matrix)))
    exported = (na167_local_vertices() if matrix == SHIFT_TO_SITE
                else na167_site_vertices())
    deepest_camera = NA167_NAV["alt"][0]

    def sunk(below_camera):
        offset = deepest_camera - below_camera - NA167_SITE[2]
        return exported + np.array([0.0, 0.0, offset])

    out, _ = resolve_to_global(sunk(NAV_ENVELOPE_PAD_M - 5.0), info,
                               nav_envelope=NA167_NAV)
    assert out[:, 2].max() < deepest_camera
    with pytest.raises(PlacementError):
        resolve_to_global(sunk(NAV_ENVELOPE_PAD_M + 5.0), info,
                          nav_envelope=NA167_NAV)


def test_a_crs_with_no_area_of_use_needs_the_flight_log(tmp_path):
    """A sidecar with no EPSG code falls back to its PROJ string, which has
    no area of use. The nav envelope can carry the validation alone; with
    neither there is no evidence, and that is a refusal, never a pass."""
    unnamed = na167_sidecar(cs_type="1").replace(
        'globalCoordinateSystemName="epsg:32653 - WGS 84 / UTM zone 53N"', "")
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo", unnamed))
    assert info.crs.startswith("+proj=utm")
    with pytest.raises(PlacementError, match="no area of use") as refusal:
        resolve_to_global(na167_site_vertices(), info)
    assert "--flight-log" in str(refusal.value)
    out, _ = resolve_to_global(na167_site_vertices(), info,
                               nav_envelope=NA167_NAV)
    assert np.array_equal(out, na167_site_vertices())
    with pytest.raises(PlacementError, match="not in the declared CRS"):
        resolve_to_global(na167_local_vertices(), info,
                          nav_envelope=NA167_NAV)


@pytest.mark.parametrize("cs_type, matrix", [("1", IDENTITY),
                                             ("2", SHIFT_TO_SITE)],
                         ids=["already-global", "candidate-reading"])
@pytest.mark.parametrize("axis, side", [(0, 1), (0, -1), (1, 1), (1, -1),
                                        (2, 1)],
                         ids=["east", "west", "north", "south", "above"])
def test_the_pad_is_on_every_side_of_the_nav_envelope(tmp_path, cs_type,
                                                      matrix, axis, side):
    """The mesh stands off from the cameras in whichever direction they
    looked: sideways at the edge of the track, upward on a wall. So the pad
    is not only under the deepest camera - and it is still a bound."""
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo",
                              na167_sidecar(cs_type=cs_type, matrix=matrix)))
    exported = (na167_local_vertices() if matrix == SHIFT_TO_SITE
                else na167_site_vertices())
    key = ("east", "north", "alt")[axis]
    edge = NA167_NAV[key][1 if side > 0 else 0]

    def beyond(distance):
        offset = np.zeros(3)
        offset[axis] = edge + side * distance - NA167_SITE[axis]
        return exported + offset

    out, _ = resolve_to_global(beyond(NAV_ENVELOPE_PAD_M - 5.0), info,
                               nav_envelope=NA167_NAV)
    assert ((out[:, axis] - edge) * side > 0).all()
    with pytest.raises(PlacementError):
        resolve_to_global(beyond(NAV_ENVELOPE_PAD_M + 5.0), info,
                          nav_envelope=NA167_NAV)


@pytest.mark.parametrize("cs_type, matrix, said", [
    ("1", IDENTITY, "only 0.9950 of the sampled vertices"),
    ("2", SHIFT_TO_SITE, "best was row-major/Mv/perm(0, 1, 2) at 0.9950"),
], ids=["already-global", "candidate-reading"])
def test_five_vertices_in_a_thousand_outside_the_crs_are_too_many(
        tmp_path, cs_type, matrix, said):
    """The acceptance fraction is 0.999, on both paths. At 0.99 a mesh with
    one vertex in a hundred left in another frame would validate as global,
    and the anchor is the midpoint of the bounding box."""
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo",
                              na167_sidecar(cs_type=cs_type, matrix=matrix)))
    exported = (na167_local_vertices(1000) if matrix == SHIFT_TO_SITE
                else na167_site_vertices(1000))
    # Five rows that resolve to easting 0 / northing 0, outside UTM 53N.
    exported[:5] = (np.zeros(3) if matrix == IDENTITY
                    else -np.array(NA167_SITE))
    with pytest.raises(PlacementError) as refusal:
        resolve_to_global(exported, info)
    assert said in str(refusal.value)


def test_the_passthrough_is_judged_on_a_stride_through_the_whole_mesh(
        tmp_path):
    """Not on the first vertex, and not on the first `sample` of them: a
    file that starts on site and continues in the local frame is refused."""
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo",
                              na167_sidecar(cs_type="1")))
    starts_well = np.r_[na167_site_vertices(1), na167_local_vertices(63)]
    with pytest.raises(PlacementError, match="not in the declared CRS"):
        resolve_to_global(starts_well, info)
    first_half = np.r_[na167_site_vertices(4), na167_local_vertices(4)]
    with pytest.raises(PlacementError,
                       match="only 0.5000 of the sampled vertices"):
        resolve_to_global(first_half, info, sample=4)


def relabelled(name, cs_type="1", matrix=IDENTITY):
    """The NA167 sidecar under another coordinate system label."""
    label = "epsg:32653 - WGS 84 / UTM zone 53N"
    assert NA167_RSINFO.count(label) == 1
    return na167_sidecar(cs_type=cs_type, matrix=matrix).replace(label, name)


@pytest.mark.parametrize("vertices", [
    # A mesh that really is in degrees, at the site: lon 133.95, lat 5.68.
    np.c_[133.95 + na167_local_vertices()[:, 0] * 1e-5,
          5.68 + na167_local_vertices()[:, 1] * 1e-5,
          -1150.0 + na167_local_vertices()[:, 2]],
    # The NA167 local-frame mesh: lon 0, lat 0 is inside "the world".
    na167_local_vertices(),
], ids=["in-degrees", "local-frame"])
def test_a_geographic_crs_is_refused_whatever_the_vertices(tmp_path,
                                                          vertices):
    """epsg:4326 is the output CRS of the RealityScan docs' own example. Its
    area of use is the whole world, so the validation passed everything: a
    mesh in degrees was planned 0.0002 "m" wide, and the local-frame mesh
    was planned on the equator again, with type 1 instead of type 0."""
    obj = write_export(tmp_path, "m.obj",
                       relabelled("epsg:4326 - GPS (WGS 84)"), vertices)
    for envelope in (None, NA167_NAV):
        with pytest.raises(PlacementError,
                           match="EPSG:4326 is not a projected coordinate "
                                 "system") as refusal:
            plan_placement([obj], envelope, apply_geoid=False)
        assert "Geographic 2D CRS" in str(refusal.value)
        assert "projected UTM zone" in str(refusal.value)
        assert_names_the_reexport(str(refusal.value))


def test_a_geographic_crs_is_refused_on_the_candidate_path_too(tmp_path):
    info = parse_rsinfo(write(
        tmp_path, "m.obj.rsInfo",
        relabelled("epsg:4326 - GPS (WGS 84)", "2", SHIFT_TO_SITE)))
    with pytest.raises(PlacementError, match="not a projected"):
        resolve_to_global(na167_local_vertices(), info)


@pytest.mark.parametrize("cs_type, matrix", [("1", IDENTITY),
                                             ("2", SHIFT_TO_SITE)],
                         ids=["already-global", "candidate-reading"])
def test_a_crs_whose_area_holds_its_own_origin_needs_the_flight_log(
        tmp_path, cs_type, matrix):
    """Web Mercator is projected, and its area of use contains easting 0 /
    northing 0 - where a local-frame mesh sits. The area of use cannot
    refuse that mesh, so it is not accepted as the only evidence."""
    info = parse_rsinfo(write(
        tmp_path, "m.obj.rsInfo",
        relabelled("epsg:3857 - WGS 84 / Pseudo-Mercator", cs_type, matrix)))
    assert info.crs == "EPSG:3857"
    local = na167_local_vertices()
    with pytest.raises(PlacementError,
                       match="contains its own origin") as refusal:
        resolve_to_global(local, info)
    assert "--flight-log" in str(refusal.value)
    # With the dive's nav the envelope decides, and it still refuses a mesh
    # that is not there.
    exported = local if matrix == SHIFT_TO_SITE else local + NA167_SITE
    out, _ = resolve_to_global(exported, info, nav_envelope=NA167_NAV)
    assert np.allclose(out, local + NA167_SITE)
    with pytest.raises(PlacementError):
        resolve_to_global(exported + 5000.0, info, nav_envelope=NA167_NAV)


# --------------------------------------------------------------------------
# the wrong hemisphere - the NA167 georeference (FINDINGS 2026-10-02)
# --------------------------------------------------------------------------

def box_vertices(box, n=64):
    """Points filling a bounding box measured on a probe export."""
    rng = np.random.default_rng(1)
    low, high = np.array(box[0]), np.array(box[1])
    points = low + rng.uniform(0.0, 1.0, (n, 3)) * (high - low)
    points[0], points[1] = low, high
    return points


def assert_the_hemisphere_diagnosis(message):
    """Says what happened and what the owner can do; never "re-export",
    which writes the same offset again."""
    assert "lies in the wrong hemisphere" in message
    assert "it sits at 84.306 S, 124.440 E" in message
    assert "puts it at 5.672 N, 133.950 E" in message
    assert ("cameras' zone 53 NORTH coordinates were imported under a zone "
            "53 SOUTH coordinate system (EPSG:32753)") in message
    assert "(A) export with the project and output coordinate systems " \
        "pinned to EPSG:32753 and relabel the result EPSG:32653" in message
    assert "(B) import the flight log into the alignment again under " \
        "EPSG:32653" in message
    assert "FINDINGS.md 2026-10-02" in message
    assert "not a correction" in message and "cannot be placed" in message
    assert PLACEABLE_MESH_PRESET not in message


@pytest.mark.parametrize("envelope", [None, NA167_NAV],
                         ids=["area-of-use", "nav-envelope"])
def test_the_real_na167_shifted_export_is_refused_as_the_wrong_hemisphere(
        tmp_path, envelope):
    """The probe's a_obj_t2_r0: its real matrix, vertices in its real box.
    No reading places it, and the refusal says why."""
    info = parse_rsinfo(write(tmp_path, "NA167_H2075_048.obj.rsInfo",
                              na167_sidecar(cs_type="2", matrix=NA167_SHIFT)))
    with pytest.raises(PlacementError) as refusal:
        resolve_to_global(box_vertices(NA167_T2_BOX), info,
                          nav_envelope=envelope)
    message = str(refusal.value)
    assert message.startswith(
        "The mesh of NA167_H2075_048.obj.rsInfo (transformToModel read as "
        "row-major/Mv/perm(0, 1, 2)) lies in the wrong hemisphere.")
    assert_the_hemisphere_diagnosis(message)


def test_the_real_na167_project_output_is_refused_as_the_wrong_hemisphere(
        tmp_path):
    """The probe's a_obj_t1_r0: 53N coordinates as written, an identity
    matrix - "already global", and at 84.3 S."""
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo",
                              na167_sidecar(cs_type="1")))
    with pytest.raises(PlacementError) as refusal:
        resolve_to_global(box_vertices(NA167_T1_BOX), info,
                          nav_envelope=NA167_NAV)
    message = str(refusal.value)
    assert "an identity transformToModel in the sidecar" in message
    assert_the_hemisphere_diagnosis(message)


def test_plan_placement_refuses_the_na167_shifted_export(tmp_path):
    """End to end, as `publish_cesium.py --dry-run --flight-log` meets the
    probe's a_obj_t2_r0."""
    obj = write_export(tmp_path, "NA167_H2075_048.obj",
                       na167_sidecar(cs_type="2", matrix=NA167_SHIFT),
                       box_vertices(NA167_T2_BOX))
    with pytest.raises(PlacementError) as refusal:
        plan_placement([obj], NA167_NAV, apply_geoid=False)
    assert_the_hemisphere_diagnosis(str(refusal.value))


@pytest.mark.parametrize("cs_type, matrix, vertices, envelope", [
    # The real offset under another dive's flight log: corrected, still not
    # where that log was.
    ("2", NA167_SHIFT, box_vertices(NA167_T2_BOX), {
        "east": (348265.0, 349295.2), "north": (396250.0, 396914.1),
        "alt": (-1030.9, -532.1)}),
    # The local frame: nothing moves it anywhere.
    ("1", IDENTITY, box_vertices(NA167_T2_BOX), None),
    # In the right hemisphere, 5 km off the dive.
    ("1", IDENTITY, box_vertices(NA167_T2_BOX)
     + np.array(NA167_SITE) + np.array([5000.0, 0.0, 0.0]), NA167_NAV),
], ids=["other-dive", "local", "off-site"])
def test_a_miss_that_is_not_the_hemisphere_is_not_called_one(
        tmp_path, cs_type, matrix, vertices, envelope):
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo",
                              na167_sidecar(cs_type=cs_type, matrix=matrix)))
    with pytest.raises(PlacementError) as refusal:
        resolve_to_global(vertices, info, nav_envelope=envelope)
    assert "hemisphere" not in str(refusal.value)


def test_diagnose_hemisphere_reads_the_real_offset():
    from modules.cesium_placement import (UTM_SOUTH_FALSE_NORTHING_M,
                                          diagnose_hemisphere)
    offset = [(383676.587746766, -9372945.93447618, -1246.13599098753)]
    miss = diagnose_hemisphere(offset, "EPSG:32653", NA167_NAV)
    assert miss is not None
    assert (miss.declared, miss.zone, miss.opposite) == (
        "EPSG:32653", "53N", "EPSG:32753")
    assert miss.northing_shift == UTM_SOUTH_FALSE_NORTHING_M == 10_000_000.0
    assert miss.written == pytest.approx((124.4402, -84.3059), abs=1e-4)
    assert miss.corrected == pytest.approx((133.9496, 5.6720), abs=1e-4)
    # 84.3 S, 124.4 E is outside 53 SOUTH too: no dive exported under the
    # wrong twin can be there, so the import is asserted without a tag.
    assert miss.cause == "import"
    assert "outside the area of use of EPSG:32753 as well" in miss.basis
    # The same numbers labelled with a PROJ string: no area of use, so the
    # nav envelope alone decides - and does.
    proj = "+proj=utm +zone=53 +datum=WGS84 +units=m +no_defs"
    assert diagnose_hemisphere(offset, proj) is None
    assert diagnose_hemisphere(offset, proj, NA167_NAV).zone == "53N"
    # The zone tag of the dive's flight log agreeing with the label says it
    # too, in its own words.
    tagged = diagnose_hemisphere(offset, "EPSG:32653", NA167_NAV,
                                 dive_crs="EPSG:32653")
    assert tagged.cause == "import"
    assert "flight log's name says the dive is in EPSG:32653" in tagged.basis


# A correct southern dive at 30 S, 147.2 E exported under epsg:32655, the
# NORTHERN twin of its zone (a stale RS_PROJECT_CRS - the NA165 class of
# mistake): RealityScan converts correctly and writes north -3,318,802.
# +10,000,000 m of northing puts it at 60.27 N, inside 32655's area of use -
# and on the dive's own untagged log, whose numbers are 55 SOUTH numbers.
# The import mistake writes exactly the same numbers (review 2026-10-02).
TWIN_LABEL_OFFSET = (519289.6, -3318802.2, -850.0)
TWIN_LABEL_NAV = {"east": (519200.0, 519400.0),
                  "north": (6681100.0, 6681300.0), "alt": (-900.0, -800.0)}


@pytest.mark.parametrize("envelope", [None, TWIN_LABEL_NAV],
                         ids=["area-of-use", "untagged-log"])
def test_a_southern_dive_under_the_northern_twin_is_not_called_an_import(
        envelope):
    """It used to be: the refusal said the cameras' 55 NORTH coordinates
    were imported under 55 SOUTH and offered (A) relabel and (B)
    re-georeference - and (A) on a correct survey is an asset at 60.27 N
    that every check passes. From the export alone the two causes are the
    same numbers, so both are named, the cheap check first."""
    from modules.cesium_placement import diagnose_hemisphere
    miss = diagnose_hemisphere([TWIN_LABEL_OFFSET], "EPSG:32655", envelope)
    assert miss is not None and miss.cause == "either"
    assert miss.written == pytest.approx((147.2, -30.0), abs=1e-3)
    said = miss.refusal("The offset m.obj.rsInfo records")
    first = said.index("(1) The export was pinned to the wrong twin")
    second = said.index("(2) Only if the dive really is in EPSG:32655")
    assert first < second
    assert ("export again with the project and output coordinate systems "
            "pinned to EPSG:32755 (--crs epsg:32755") in said
    assert "Do neither (A) nor (B) until (1) is ruled out" in said
    assert "were imported under a zone 55 SOUTH coordinate system" not in said
    assert "zone-tagged flight log" in said


@pytest.mark.parametrize("dive_crs, cause", [
    ("EPSG:32755", "label"),     # the log says south: the export is wrong
    ("epsg:32755", "label"),
    ("EPSG:32655", "import"),    # the log says north: the alignment is
])
def test_a_zone_tagged_flight_log_settles_which_mistake_it_is(dive_crs,
                                                               cause):
    from modules.cesium_placement import diagnose_hemisphere
    miss = diagnose_hemisphere([TWIN_LABEL_OFFSET], "EPSG:32655",
                               TWIN_LABEL_NAV, dive_crs=dive_crs)
    assert miss.cause == cause
    said = miss.refusal("The offset")
    if cause == "label":
        assert "the position as written, 30.000 S, 147.200 E, is the site" \
            in said
        assert "pinned to EPSG:32755 (--crs epsg:32755" in said
        assert "Do not relabel this export or re-georeference" in said
        assert "(A)" not in said and "(B)" not in said
    else:
        assert ("cameras' zone 55 NORTH coordinates were imported under a "
                "zone 55 SOUTH coordinate system (EPSG:32755)") in said
        assert said.endswith("re-georeference it.")


@pytest.mark.parametrize("north, expected", [
    (-884309.9, "either"),       # 8.0 S, 159.3 E
    (-718486.0, "either"),       # 6.5 S
    (-221064.0, None),           # 2.0 S: +10,000,000 m is past 84 N
], ids=["8S", "6.5S", "2S"])
def test_solomon_sea_latitudes_under_the_northern_twin(north, expected):
    """The finding's other cases, under epsg:32657: near the equator the
    moved position is far north but still inside the zone's area of use."""
    from modules.cesium_placement import diagnose_hemisphere
    miss = diagnose_hemisphere([(533100.0, north, -500.0)], "EPSG:32657")
    assert (miss.cause if miss is not None else None) == expected


def test_placement_of_the_twin_label_export_names_both_causes(tmp_path):
    """End to end through resolve_to_global, as publish_cesium meets it: a
    type 2 sidecar labelled 32655 with the 30 S offset, the dive's untagged
    log as the nav envelope."""
    sidecar = (na167_sidecar(cs_type="2", matrix=SHIFT_TO_SITE.replace(
        "383676.587746766", "519289.6").replace(
        "627054.06552382", "-3318802.2").replace(
        "-1246.13599098753", "-850.0"))
        .replace("epsg:32653 - WGS 84 / UTM zone 53N",
                 "epsg:32655 - WGS 84 / UTM zone 55N")
        .replace("+zone=53", "+zone=55"))
    info = parse_rsinfo(write(tmp_path, "m.obj.rsInfo", sidecar))
    assert info.epsg == "EPSG:32655"
    with pytest.raises(PlacementError) as refusal:
        resolve_to_global(box_vertices(NA167_T2_BOX), info,
                          nav_envelope=TWIN_LABEL_NAV)
    said = str(refusal.value)
    assert "(1) The export was pinned to the wrong twin" in said
    assert "cannot be placed" in said
    with pytest.raises(PlacementError) as refusal:
        resolve_to_global(box_vertices(NA167_T2_BOX), info,
                          nav_envelope=TWIN_LABEL_NAV,
                          dive_crs="EPSG:32755")
    assert "flight log's name says the dive is in EPSG:32755" in str(
        refusal.value)
    # ... and plan_placement, which publish_cesium calls with the zone tag
    # of --flight-log, hands it on.
    obj = write_export(tmp_path, "p.obj", sidecar,
                       box_vertices(NA167_T2_BOX))
    with pytest.raises(PlacementError) as refusal:
        plan_placement([obj], TWIN_LABEL_NAV, apply_geoid=False,
                       dive_crs="EPSG:32755")
    assert "the position as written, 30.000 S, 147.200 E, is the site" in \
        str(refusal.value)


@pytest.mark.parametrize("points, crs", [
    # Where it belongs: not a miss at all.
    ([NA167_SITE], "EPSG:32653"),
    # Not UTM: the false northing means nothing there.
    ([(383676.6, -9372945.9, -1246.1)], "EPSG:3857"),
    # A local frame under a UTM label.
    ([(12.5, -3.25, 1.5)], "EPSG:32653"),
], ids=["placed", "not-utm", "local"])
def test_diagnose_hemisphere_says_nothing_of_anything_else(points, crs):
    from modules.cesium_placement import diagnose_hemisphere
    assert diagnose_hemisphere(points, crs) is None


def test_diagnose_hemisphere_works_from_a_southern_label():
    """The mirror case: 53S numbers imported under 53N, exported under a
    53S label, come out 10,000,000 m HIGH."""
    from modules.cesium_placement import diagnose_hemisphere
    miss = diagnose_hemisphere([(383676.6, 18_500_000.0, -50.0)],
                               "EPSG:32753")
    assert (miss.zone, miss.opposite, miss.northing_shift) == (
        "53S", "EPSG:32653", -10_000_000.0)
    assert miss.corrected[1] < 0.0 < miss.written[1]
    assert "zone 53 SOUTH coordinates were imported under a zone 53 NORTH" \
        in miss.refusal("The mesh")


def test_the_reexport_names_the_presets_and_the_pinned_crs():
    """Every refusal of an unplaceable export ends in it: the shifted mesh
    preset, the two by-parts deliverables, zero rotation, and the CRS that
    ExportDeliverables.bat now refuses to export without."""
    from modules.cesium_placement import (
        NIRA_PARTS_PRESET, UNREAL_PARTS_PRESET, _REEXPORT)
    for name in (PLACEABLE_MESH_PRESET, NIRA_PARTS_PRESET,
                 UNREAL_PARTS_PRESET):
        assert name in _REEXPORT
    assert NIRA_PARTS_PRESET.endswith("ModelExportParamsOBJ_NiraParts.xml")
    assert UNREAL_PARTS_PRESET.endswith("ModelExportParamsFBX_Parts.xml")
    assert "zero rotation" in _REEXPORT and "RS_PROJECT_CRS" in _REEXPORT
    assert "refuses a georeferenced export without it" in _REEXPORT


# --------------------------------------------------------------------------
# the plan
# --------------------------------------------------------------------------

def write_export(tmp_path, name, sidecar, vertices):
    """An export as plan_placement finds it: an OBJ and its sidecar."""
    write(tmp_path, name + ".rsInfo", sidecar)
    return write(tmp_path, name, "".join(
        "v %.6f %.6f %.6f\n" % tuple(vertex) for vertex in vertices))


def test_plan_placement_refuses_the_na167_export(tmp_path):
    """End to end, as `publish_cesium.py --dry-run --flight-log` runs it."""
    obj = write_export(tmp_path, "NA167_H2075_048.obj", NA167_RSINFO,
                 na167_local_vertices())
    with pytest.raises(PlacementError,
                       match='exported with coordinate type 0 "Grid plane"'
                       ) as refusal:
        plan_placement([obj], NA167_NAV, apply_geoid=False)
    assert "NA167_H2075_048.obj.rsInfo" in str(refusal.value)
    assert_names_the_reexport(str(refusal.value))


def test_plan_placement_refuses_on_the_type_before_reading_the_mesh(
        tmp_path, monkeypatch):
    """The verdict needs no geometry, and the real OBJ is 540 MB."""
    import modules.cesium_placement as placement

    def unread(path):
        raise AssertionError("the mesh was opened before the type was gated")

    monkeypatch.setattr(placement, "read_obj_vertices", unread)
    obj = write_export(tmp_path, "m.obj", NA167_RSINFO, na167_local_vertices())
    with pytest.raises(PlacementError, match="coordinate type 0"):
        plan_placement([obj], NA167_NAV, apply_geoid=False)


def test_plan_placement_records_the_coordinate_type(tmp_path):
    """The shifted re-export plans onto the dive: anchor inside the nav
    envelope, at the site's real lon/lat rather than on the equator."""
    obj = write_export(tmp_path, "m.obj",
                 na167_sidecar(cs_type="2", matrix=SHIFT_TO_SITE),
                 na167_local_vertices())
    plan, localised = plan_placement([obj], NA167_NAV, apply_geoid=False)
    assert plan["export_cs_type"] == "2"
    assert plan["export_cs_label"] == "Shifted project output"
    for axis, key in enumerate(("east", "north", "alt")):
        low, high = NA167_NAV[key]
        assert low < plan["anchor_projected"][axis] < high
    assert plan["lon"] == pytest.approx(133.9496, abs=1e-3)
    assert plan["lat"] == pytest.approx(5.6720, abs=1e-3)
    assert max(plan["extent_m"]) < 5.0
    assert len(localised) == 1


def test_plan_placement_refuses_mixed_coordinate_types(tmp_path):
    """Both files resolve, to the same CRS and by the same reading - but one
    export is one preset, so two types in a folder are two exports."""
    typed = write_export(tmp_path, "a.obj", na167_sidecar(cs_type="1"),
                   na167_site_vertices())
    untyped = write_export(tmp_path, "b.obj", na167_sidecar(cs_type=None),
                     na167_site_vertices())
    with pytest.raises(PlacementError,
                       match="different coordinate types") as refusal:
        plan_placement([typed, untyped], NA167_NAV, apply_geoid=False)
    assert "a.obj is type 1 (Project output)" in str(refusal.value)
    assert "b.obj records no type" in str(refusal.value)


@pytest.mark.parametrize("stray", [
    # A second export, 100 km up the same UTM zone: valid on its own.
    na167_site_vertices() + np.array([0.0, 100000.0, 0.0]),
    # One vertex left at another frame's origin among 2,000 good ones - under
    # the 0.1 % the per-file validation tolerates.
    np.r_[na167_site_vertices(1999), np.zeros((1, 3))],
    # The same, but the vertex is not a number: the extent is NaN, and NaN
    # compares false against any bound.
    np.r_[na167_site_vertices(1999), np.full((1, 3), np.nan)],
], ids=["two-sites", "stray-vertex", "non-finite"])
def test_plan_placement_refuses_an_implausible_extent(tmp_path, stray):
    """Each file validates alone, so only the extent shows that the set is
    not one mesh. The anchor is the midpoint of the bounding box: without
    this the plan would centre the asset where there is no geometry."""
    here = write_export(tmp_path, "a.obj", na167_sidecar(cs_type="1"),
                  na167_site_vertices())
    there = write_export(tmp_path, "b.obj", na167_sidecar(cs_type="1"), stray)
    with pytest.raises(PlacementError, match="mixed frames") as refusal:
        plan_placement([here, there], apply_geoid=False)
    message = str(refusal.value)
    assert "%g m" % MAX_PLAUSIBLE_EXTENT_M in message
    assert "transformToModel was read wrongly" in message
    assert "a.obj centred east 383" in message


# --------------------------------------------------------------------------
# vertical datum
# --------------------------------------------------------------------------

def test_unknown_geoid_model_is_refused():
    with pytest.raises(PlacementError, match="unknown geoid model"):
        geoid_separation(0.0, 0.0, model="EGM2525")


def test_geoid_is_either_applied_or_raises_never_silently_zero():
    """The failure this guards: PROJ picks a 'ballpark' vertical operation
    when the grid is missing and returns Z UNCHANGED, reporting success."""
    try:
        separation = geoid_separation(-157.08, 18.81)
    except PlacementError as exc:
        assert "geoid" in str(exc).lower()
        assert "us_nga_egm08_25.tif" in str(exc)
        return
    # Grid present: a real undulation, and near Hawaii it is strongly
    # positive - a 0.0 here would be the silent no-op leaking through.
    assert separation != 0.0
    assert 0.0 < separation < 30.0


def test_depth_to_ellipsoidal_applies_h_equals_H_plus_N():
    try:
        height, separation = msl_to_ellipsoidal(-1200.0, -157.08, 18.81)
    except PlacementError:
        pytest.skip("geoid grid unavailable offline")
    assert height == pytest.approx(-1200.0 + separation)
    # A depth must stay below the ellipsoid at these magnitudes.
    assert height < 0


# --------------------------------------------------------------------------
# local frame
# --------------------------------------------------------------------------

def test_to_local_enu_is_a_pure_translation():
    points = np.array([[348360.0, 396325.0, -580.0],
                       [348350.0, 396315.0, -600.0]])
    local = to_local_enu(points, (348355.0, 396320.0), -590.0)
    assert np.allclose(local, [[5.0, 5.0, 10.0], [-5.0, -5.0, -10.0]])
    # Shape-preserving: pairwise distances survive unchanged.
    assert np.linalg.norm(local[0] - local[1]) == pytest.approx(
        np.linalg.norm(points[0] - points[1]))


# --------------------------------------------------------------------------
# OBJ IO
# --------------------------------------------------------------------------

OBJ = """# comment
mtllib m.mtl
v 1.0 2.0 3.0
vt 0.5 0.5
vn 0.0 0.0 1.0
usemtl mat
v 4.0 5.0 6.0
f 1/1/1 2/1/1 1/1/1
"""


def test_read_obj_vertices(tmp_path):
    vertices = read_obj_vertices(write(tmp_path, "m.obj", OBJ))
    assert vertices.shape == (2, 3)
    assert np.allclose(vertices[1], [4.0, 5.0, 6.0])


def test_empty_obj_is_an_error(tmp_path):
    with pytest.raises(PlacementError, match="no vertices"):
        read_obj_vertices(write(tmp_path, "m.obj", "# nothing\n"))


def test_rewrite_preserves_everything_but_vertices(tmp_path):
    src = write(tmp_path, "m.obj", OBJ)
    dst = tmp_path / "out" / "m.obj"
    written = rewrite_obj_local(src, dst, np.array([[0.0, 0.0, 0.0],
                                                    [3.0, 3.0, 3.0]]))
    assert written == 2
    lines = dst.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# comment"
    assert lines[1] == "mtllib m.mtl"
    assert lines[2] == "v 0.000000 0.000000 0.000000"
    assert "vt 0.5 0.5" in lines
    assert "vn 0.0 0.0 1.0" in lines
    assert "usemtl mat" in lines
    assert lines[-1] == "f 1/1/1 2/1/1 1/1/1"


def test_rewrite_refuses_a_vertex_count_mismatch(tmp_path):
    src = write(tmp_path, "m.obj", OBJ)
    with pytest.raises(PlacementError, match="rewrote"):
        rewrite_obj_local(src, tmp_path / "o.obj", np.zeros((5, 3)))


# --------------------------------------------------------------------------
# flight-log envelope
# --------------------------------------------------------------------------

LOG = ("Name;X (East);Y (North);Alt;XA;YA;AA;Yaw;Pitch;Roll;YA;PA;RA\n"
       "a.png;349269.824087;396839.016718;-1021.554931;10;10;1;0;0;0;3;30;3\n"
       "b.png;348265.001521;396250.014859;-532.163472;10;10;1;0;0;0;3;30;3\n"
       "c.png;0.000000;0.000000;0.000000;10;10;1;0;0;0;3;30;3\n")


def test_nav_envelope_excludes_missing_nav_rows(tmp_path):
    envelope = nav_envelope_from_flight_log(write(tmp_path, "fl.txt", LOG))
    # The 0;0;0 row is the pipeline's missing-nav marker. Including it would
    # stretch the envelope to the origin and validate any reading at all.
    assert envelope["east"] == (348265.001521, 349269.824087)
    assert envelope["north"] == (396250.014859, 396839.016718)
    assert envelope["alt"] == (-1021.554931, -532.163472)


def test_nav_envelope_with_no_usable_rows_is_an_error(tmp_path):
    header = LOG.splitlines()[0] + "\n"
    with pytest.raises(PlacementError, match="no usable nav rows"):
        nav_envelope_from_flight_log(write(tmp_path, "fl.txt", header))


# --------------------------------------------------------------------------
# whole-vs-parts selection
# --------------------------------------------------------------------------

def make_objs(tmp_path, names):
    for name in names:
        write(tmp_path, name, "v 0 0 0\n")
    return tmp_path


def test_whole_wins_over_its_by_parts_twin(tmp_path):
    """Publishing both would submit the same geometry twice: NA168 H2080 has
    178,269 vertices whole against 180,002 across nine parts."""
    from publish_cesium import select_objs
    make_objs(tmp_path, ["m.obj", "m_0000000.obj", "m_0000001.obj"])
    assert [p.name for p in select_objs(tmp_path, "whole")] == ["m.obj"]


def test_split_mode_picks_the_parts(tmp_path):
    from publish_cesium import select_objs
    make_objs(tmp_path, ["m.obj", "m_0000000.obj", "m_0000001.obj"])
    assert [p.name for p in select_objs(tmp_path, "split")] == [
        "m_0000000.obj", "m_0000001.obj"]


def test_an_unrelated_component_is_not_dropped(tmp_path):
    """Only the losing side of an AMBIGUOUS group is dropped. An earlier
    filter excluded every unsuffixed OBJ and silently lost this one."""
    from publish_cesium import select_objs
    make_objs(tmp_path, ["a.obj", "b.obj", "b_0000000.obj"])
    assert [p.name for p in select_objs(tmp_path, "whole")] == [
        "a.obj", "b.obj"]
    assert [p.name for p in select_objs(tmp_path, "split")] == [
        "a.obj", "b_0000000.obj"]


def test_parts_only_export_needs_no_choice(tmp_path):
    from publish_cesium import select_objs
    make_objs(tmp_path, ["m_0000000.obj", "m_0000001.obj"])
    assert len(select_objs(tmp_path, "whole")) == 2


def test_a_directory_with_no_obj_is_an_error(tmp_path):
    from publish_cesium import select_objs
    with pytest.raises(SystemExit, match="no .obj files"):
        select_objs(tmp_path, "whole")


# --------------------------------------------------------------------------
# the contract with the EXPORT stage
# --------------------------------------------------------------------------

EXPORT_PRESETS = ["ModelExportParamsOBJ_NiraParts",
                  "ModelExportParamsFBX_Parts",
                  "ModelExportParamsPLY_DensePoints"]


def preset(name):
    import xml.etree.ElementTree as ET
    path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "modules", "realityscan_interface", "RS_CLI", "Metadata", name + ".xml")
    root = ET.parse(path).getroot()
    return {e.attrib["key"]: e.attrib["value"] for e in root.findall("entry")}


@pytest.mark.parametrize("name", EXPORT_PRESETS)
def test_export_preset_writes_the_placement_record(name):
    """`.rsInfo` is the ONLY record of the export coordinate system, and the
    publish step cannot place a mesh without it. Turning
    MvsMeshExportInfoFile off would not fail the export - it would silently
    make every downstream upload unplaceable."""
    assert preset(name)["MvsMeshExportInfoFile"] == "true"


@pytest.mark.parametrize("name", EXPORT_PRESETS)
def test_export_preset_stays_georeferenced(name):
    assert preset(name)["MvsExportIsGeoreferenced"] == "0x1"


@pytest.mark.parametrize("name", EXPORT_PRESETS)
def test_export_preset_applies_no_hidden_shift_or_scale(name):
    """A non-zero MvsExportMove* or non-unit MvsExportScale* would move the
    geometry without touching the .rsInfo the placement is derived from, so
    the asset would land off by exactly that amount with nothing to show it."""
    values = preset(name)
    for axis in "XYZ":
        assert values[f"MvsExportMove{axis}"] == "0.0"
        assert values[f"MvsExportScale{axis}"] == "1.0"


def test_companions_follow_mtl_references_not_the_whole_folder(tmp_path):
    """Copying every texture in the folder would ship the unused by-parts set
    too - 326 MB against 74 MB on NA168 H2080."""
    from publish_cesium import referenced_companions
    obj = write(tmp_path, "m.obj", "mtllib m.mtl\nv 0 0 0\n")
    write(tmp_path, "m.mtl", "newmtl a\nmap_Kd m_diffuse.jpg\n")
    write(tmp_path, "m_diffuse.jpg", "x")
    write(tmp_path, "unrelated.jpg", "x")
    names = {p.name for p in referenced_companions([obj])}
    assert names == {"m.mtl", "m_diffuse.jpg"}
