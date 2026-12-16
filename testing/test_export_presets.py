"""The export presets say what the export-frame probe showed they must.

NA167 H2075 (2026-10-01): every deliverable went out in RealityScan's local
frame because the presets carried MvsExportcoordinatesystemtype=0 - the
Nira and Unreal ones the legacy 3 - and no test had ever read a preset's
content. The probe of 2026-10-02 (FINDINGS, "Export-frame probe"; the full
tables in <NA167>/_run/probe_export_frames_2026-10-02/probe_report.md)
settled what each value WRITES, and the presets were rewritten to it:

  type 0  local scene frame, identity transformToModel: places nothing
  type 1  full CRS coordinates in the file
  type 2  vertices centred, the offset in the .rsInfo, one per component
  a rotation under type 2 permutes the offset and writes ~9.7 M vertices
  PLY stores float32 (type 1 at UTM magnitude keeps ~0.06 m to ~1 m)
  echo layer type 1 colour, 2 normal map, 5 unwrap page

These tests hold the files to those facts, file by file. The preflight gate
enforces the defining values again at run time (modules/rs_preflight.py,
Metadata/_gui_reference/manifest.xml); this is the check that runs before
anything is committed. They read the repository's own Metadata on purpose
and start nothing.
"""

import glob
import os
import re
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from modules import flightlog_format as ff       # noqa: E402
from modules import rs_preflight as pf           # noqa: E402

METADATA = pf.METADATA_DIR
RS_CLI = os.path.dirname(METADATA)
GUI_OBJ = os.path.join(pf.reference_dir(), 'export_OBJ.xml')
TYPE = pf.EXPORT_TYPE_KEY

NIRA = 'ModelExportParamsOBJ_NiraParts.xml'
CESIUM = 'ModelExportParamsObj_MetricShifted.xml'
UNREAL = 'ModelExportParamsFBX_Parts.xml'
PLY = 'ModelExportParamsPLY_DensePoints.xml'
LAS = 'ModelExportParamsLAS_ProjectOutput.xml'

# Georeferenced, type 2: the meshes and the dense PLY.
SHIFTED = (NIRA, CESIUM, UNREAL, PLY)
SHIFTED_MESHES = {NIRA: True, CESIUM: False, UNREAL: True}   # by parts?
# The deliberately local profiles: each Local_* twin and the profile it
# is a copy of, then the legacy local presets kept as they were run.
LOCAL_TWINS = {
    'ModelExportParamsLocal_OBJ_Parts.xml': NIRA,
    'ModelExportParamsLocal_FBX_Parts.xml': UNREAL,
    'ModelExportParamsLocal_PLY_DensePoints.xml': PLY,
}
LEGACY_LOCAL = ('ModelExportParamsObj.xml', 'ModelExportParamsObj_Metric.xml',
                'ModelExportParams.xml')

# What the shifted OBJ profiles change in the owner's GUI export of the OBJ
# dialog, each fixed by the probe (see the header comment of NIRA), and
# each accepted at the owner's sign-off of 2026-10-03 (FINDINGS 2026-10-03,
# owner decisions).
OBJ_DEVIATIONS = {
    'MvsExportRotationX': '0.0',                 # -90.0: rotated type 2
    'MvsExportRotationY': '0.0',                 # -90.0
    'MvsExportTransformationPreset': 'Custom',   # Unity, Unreal
    'MvsMeshExportTexturing_Unwrap_0': 'false',  # -1: unwrap pages
    'MvsMeshExportTileType': '0',                # 2: UDIM
}

# Where each deviation the owner signed off on 2026-10-03 shows in a file,
# by the phrase that states the value: rotation -90/-90 to 0, UDIM off,
# unwrap layer off and number format 2 accepted; the large-triangle
# thresholds kept at the owner's 238 (texture) and 400 (unwrap), Nira's 250
# declined. The files are where the next session reads it - on 2026-10-02
# only UDIM and the 16K unwrap's 400 were marked and the rest presented as
# settled (review 2026-10-02) - so each says, in that paragraph, that the
# owner signed it off and when.
SIGNED_OFF = b'owner sign-off 2026-10-03'
SIGN_OFFS = [
    *[(name, phrase) for name in (NIRA, CESIUM) for phrase in (
        # The rotation, stated with the transformation preset it comes in.
        b'MvsExportTransformationPreset Unity, Unreal to Custom',
        b'MvsMeshExportTexturing_Unwrap_0 on to false',
        b'MvsMeshExportTileType 2 to 0',
        b'MvsMeshExportNumberFormat 2')],
    (UNREAL, b'_Unwrap_0 off'),
    (UNREAL, b'MvsMeshExportTileType 0'),
    ('Unwrapping_Simplified_4x8k.xml', b'10 to 400'),
    ('Unwrapping_Simplified_AdaptiveTexel_16k.xml', b'250 against the 400'),
    ('Texturing_AdaptiveTexel_8k.xml', b'unwrapLargeTriangleRemovalThr 238'),
    ('Texturing_AdaptiveTexel_8k_downscale4.xml',
     b'unwrapLargeTriangleRemovalThr 238'),
]


def presets():
    return sorted(os.path.basename(p)
                  for p in glob.glob(os.path.join(METADATA, '*.xml')))


def entries(name):
    return ff.read_entries(os.path.join(METADATA, name))


def raw(name):
    with open(os.path.join(METADATA, name), 'rb') as handle:
        return handle.read()


def comments(name):
    return re.findall(rb'<!--(.*?)-->', raw(name), re.S)


def holds(values, key, wanted):
    """`key` is named and set to `wanted` as RealityScan reads it
    (true = -1 = 0x1, 1 = 1.0)."""
    return key in values and pf.same_value(values[key], wanted)


def export_presets():
    return [name for name in presets()
            if name.startswith('ModelExportParams')]


# ---------------------------------------------------------------------------
# Every preset
# ---------------------------------------------------------------------------

def test_the_preset_lists_here_name_files_that_exist():
    names = set(presets())
    for name in SHIFTED + (LAS,) + tuple(LOCAL_TWINS) + LEGACY_LOCAL:
        assert name in names, name


@pytest.mark.parametrize('name', presets())
def test_every_preset_keeps_the_shape_both_readers_need(name):
    """One <Configuration> of <entry> rows, ASCII, CRLF, no BOM. And no
    comment carries -- (it makes the whole file unparseable XML, so the
    preflight refuses it; what RealityScan itself does with such a file is
    OPEN, rs-reference 09 - the local-frame option cannot be written with
    its two dashes inside a comment) or a double quote
    (rs-reference 09: a cmd for /f loop splits these files on quotes)."""
    data = raw(name)
    assert data.isascii() and not data.startswith(b'\xef\xbb\xbf'), name
    assert data.count(b'\n') == data.count(b'\r\n'), f'{name}: bare LF'
    assert data.lstrip().startswith(b'<Configuration'), name
    assert entries(name), f'{name} sets nothing'
    for comment in comments(name):
        assert b'--' not in comment and b'"' not in comment, name


@pytest.mark.parametrize('name', presets())
def test_no_preset_carries_type_3(name):
    """Type 3, the legacy Same as XMP, is Earth-centred coordinates under a
    stale CRS label (NA165 H2060; FINDINGS 2026-10-02 type 3 export of
    NA167 108). Read as RealityScan reads a number: 0x3 is 3 too."""
    values = entries(name)
    if TYPE in values:
        assert pf._export_type(values[TYPE]) in ('0', '1', '2'), (
            f'{name}: {TYPE}={values[TYPE]}')


@pytest.mark.parametrize('name', export_presets())
def test_a_georeferenced_export_profile_always_has_a_manifest_row(name):
    """A type 1 or 2 profile the gate has no row for would be exported
    with nothing holding its rotation to zero or its frame to what the
    publishers accept."""
    if pf._export_type(entries(name).get(TYPE, '0')) in ('1', '2'):
        rule = pf.load_manifest().get(name.lower())
        assert rule is not None and rule.rules == 'export', name


# ---------------------------------------------------------------------------
# The georeferenced profiles
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('name', SHIFTED)
def test_a_shifted_profile_is_type_2_unrotated_and_unscaled(name):
    """Type 2 centres the vertices and records the offset in the .rsInfo.
    A rotation permutes that offset (probe: ~9.7 M vertices at -90/-90), a
    scale or a move changes the geometry without changing the record, and
    without the info file the offset is written nowhere at all - not even
    inside an FBX."""
    values = entries(name)
    assert holds(values, TYPE, '2'), name
    for axis in 'XYZ':
        assert holds(values, f'MvsExportRotation{axis}', '0'), (name, axis)
        assert holds(values, f'MvsExportScale{axis}', '1'), (name, axis)
        assert holds(values, f'MvsExportMove{axis}', '0'), (name, axis)
    assert values.get('MvsExportTransformationPreset') == 'Custom', name
    assert holds(values, 'MvsMeshExportInfoFile', 'true'), name
    assert holds(values, 'MvsExportIsGeoreferenced', 'true'), name


@pytest.mark.parametrize('name,by_parts', sorted(SHIFTED_MESHES.items()))
def test_a_shifted_mesh_writes_the_colour_layer_and_nothing_else(name,
                                                                  by_parts):
    """Nira's guidance, and nothing Unreal or Cesium needs: no vertex
    normals, no normal map (echo layer 2), no unwrap page (echo layer 5),
    the colour layer (echo layer 1), u1_v1 names rather than UDIM (tile
    type 0, accepted at the owner sign-off 2026-10-03)."""
    values = entries(name)
    assert holds(values, 'MvsMeshExportNormals', 'false'), name
    assert holds(values, 'MvsMeshExportTexturing_Normal_0', 'false'), name
    assert holds(values, 'MvsMeshExportTexturing_Unwrap_0', 'false'), name
    assert holds(values, 'MvsMeshExportTexturing_Color8_0', 'true'), name
    assert holds(values, 'MvsMeshExportTileType', '0'), name
    assert holds(values, 'MvsMeshExportByParts',
                 'true' if by_parts else 'false'), name


@pytest.mark.parametrize('name', (NIRA, CESIUM))
def test_a_shifted_obj_writes_six_decimals_as_jpg(name):
    """Number format 2 writes 6 decimals around the centred origin (probe:
    2 and 3 write 6 decimals, 5 a full double, 6 exponent notation - the
    Nira preset carried 6). JPG, no vertex colours: Nira."""
    values = entries(name)
    assert holds(values, 'MvsMeshExportNumberFormat', '2'), name
    assert values.get('MvsMeshExportTexImgFormat_Color8_0') == 'jpg', name
    assert holds(values, 'MvsMeshExportColors', 'false'), name


def test_the_unreal_fbx_names_no_number_format():
    """FBX is binary: its dialog marks the number format not applicable,
    the key appears in OBJ presets only, and one format's keys are never
    lent to another (manifest)."""
    values = entries(UNREAL)
    assert 'MvsMeshExportNumberFormat' not in values
    assert holds(values, 'MvsMeshExportNumberFormatAllowed', 'false')


def test_the_las_profile_is_project_output():
    """A LAS reader takes the coordinates from the file and never opens
    the .rsInfo a type 2 offset would sit in; LAS integer records keep the
    precision a float32 PLY loses. Otherwise the dense PLY profile."""
    values = entries(LAS)
    assert holds(values, TYPE, '1')
    assert holds(values, 'MvsMeshExportColors', 'true')
    assert values == {**entries(PLY), TYPE: values[TYPE]}
    assert list(values) == list(entries(PLY))


def test_the_dense_ply_is_no_longer_local():
    """It was type 0 until 2026-10-02; type 1 is no answer either, PLY
    being float32."""
    assert holds(entries(PLY), TYPE, '2')


# ---------------------------------------------------------------------------
# The local profiles
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('name', sorted(LOCAL_TWINS) + list(LEGACY_LOCAL))
def test_a_local_profile_is_type_0_and_says_so(name):
    """Type 0 places nothing, and every publisher refuses it. The file says
    so where an operator opening it looks first."""
    assert holds(entries(name), TYPE, '0'), name
    assert b'FRAME: LOCAL' in comments(name)[0], name
    assert b'not publishable' in comments(name)[0], name


@pytest.mark.parametrize('twin,profile', sorted(LOCAL_TWINS.items()))
def test_a_local_twin_is_its_profile_in_the_local_frame(twin, profile):
    """The local-frame option changes the frame and nothing else: same
    keys, same order, same values, type 0."""
    assert entries(twin) == {**entries(profile), TYPE: '0'}
    assert list(entries(twin)) == list(entries(profile))
    assert b'selected only by the local-frame option' in comments(twin)[0]


# ---------------------------------------------------------------------------
# Completeness against the owner's GUI export
# ---------------------------------------------------------------------------

def obj_profiles():
    return sorted(rule.file for rule in pf.load_manifest().values()
                  if rule.panel == 'export' and rule.style == 'OBJ')


def test_the_obj_export_presets_are_the_ones_expected():
    assert obj_profiles() == sorted([
        NIRA, CESIUM, 'ModelExportParamsLocal_OBJ_Parts.xml',
        'ModelExportParamsObj.xml', 'ModelExportParamsObj_Metric.xml'])


@pytest.mark.parametrize('name', obj_profiles())
def test_every_obj_export_preset_names_every_key_of_the_gui_export(name):
    """A params file governs only the keys it names; the 49 keys of the
    owner's export of the OBJ dialog are the whole dialog."""
    universe = ff.read_entries(GUI_OBJ)
    assert len(universe) == 49
    missing = sorted(set(universe) - set(entries(name)))
    assert not missing, f'{name} does not name {missing}'


def test_the_shifted_objs_are_the_gui_export_with_the_listed_changes():
    """Every other value is the owner's own, in the GUI's key order, so the
    deviations the owner signed off (2026-10-03) are exactly these and
    nothing slipped in."""
    gui = ff.read_entries(GUI_OBJ)
    nira = entries(NIRA)
    assert nira == {**gui, **OBJ_DEVIATIONS}
    assert list(nira) == list(gui)
    assert entries(CESIUM) == {**nira, 'MvsMeshExportByParts': 'false'}
    assert list(entries(CESIUM)) == list(gui)


@pytest.mark.parametrize('name', ('ModelExportParamsObj.xml',
                                  'ModelExportParamsObj_Metric.xml'))
def test_the_legacy_local_objs_were_completed_not_changed(name):
    """Kept as they have been run: the owner's GUI values were added for
    the keys they lacked, and what they named keeps its value - scale 100
    for ModelToFinal's engine OBJ, 1 for the metric one."""
    values = entries(name)
    gui = ff.read_entries(GUI_OBJ)
    scale = '100.0' if name == 'ModelExportParamsObj.xml' else '1.0'
    assert values['MvsExportScaleX'] == scale
    assert values['MvsMeshExportNumberFormat'] == '5'
    assert values['MvsMeshExportTexturing_Normal_0'] == 'true'
    for key in ('MvsExportRandomPartColor', 'MvsMeshExportShowTileType',
                'MvsMeshExportTexturing_Unwrap_0'):
        assert values[key] == gui[key], key


# ---------------------------------------------------------------------------
# Unwrap and texture
# ---------------------------------------------------------------------------

def test_the_16k_unwrap_differs_from_the_8k_one_only_in_its_resolution():
    """Owner decision 2026-10-02: deliverable textures are 16K, per Nira.
    Everything else stays the owner's GUI values of the 8K unwrap."""
    eight = entries('Unwrapping_Simplified_AdaptiveTexel_8k.xml')
    sixteen = entries('Unwrapping_Simplified_AdaptiveTexel_16k.xml')
    assert eight['unwrapMaxTexResolution'] == '8192'
    assert sixteen == {**eight, 'unwrapMaxTexResolution': '16384'}
    assert list(sixteen) == list(eight)


@pytest.mark.parametrize('name', ('Texturing_AdaptiveTexel_8k.xml',
                                  'Texturing_AdaptiveTexel_8k_downscale4.xml'))
def test_the_high_poly_texture_does_not_fill_uncoloured_parts(name):
    """The owner's GUI value (texture_AdaptiveTexelSize.xml); the presets
    carried true."""
    assert holds(entries(name), 'txtFillInUncoloredParts', 'false')


def test_the_fallback_unwrap_keeps_what_the_adaptive_unwrap_keeps():
    """Threshold 10 stripped triangles the adaptive profile keeps (400),
    and the adaptive unwrap defragments its charts."""
    values = entries('Unwrapping_Simplified_4x8k.xml')
    assert values['unwrapLargeTriangleRemovalThr'] == '400'
    assert holds(values, 'chartDefragment', 'true')


@pytest.mark.parametrize('name,phrase', SIGN_OFFS,
                         ids=[f'{n}:{p.decode()}' for n, p in SIGN_OFFS])
def test_every_deviation_says_the_owner_signed_it_off(name, phrase):
    """In the paragraph that states it, where an operator opening the file
    reads first - the owner's sign-off of 2026-10-03, and not only in a
    conversation or e-mail. No file may still call one of them awaiting a sign-off."""
    header = b''.join(comments(name))
    at = header.find(phrase)
    assert at != -1, f'{name} no longer states {phrase!r}'
    paragraph = header[at:].split(b'\r\n         M')[0].split(
        b'\r\n\r\n')[0]
    assert SIGNED_OFF in paragraph, (name, phrase)
    assert b'awaiting' not in paragraph, (name, phrase)
    assert b'awaiting owner sign-off' not in header, name


def test_the_manifest_lists_every_sign_off_given():
    with open(os.path.join(pf.reference_dir(), pf.MANIFEST_NAME),
              encoding='ascii') as handle:
        text = ' '.join(handle.read().split())
    assert 'awaiting owner sign-off' not in text
    listed = text[text.index('THE OWNER SIGN-OFFS, GIVEN 2026-10-03'):]
    for given in ('rotation -90 -90 to 0', 'UDIM to off', 'unwrap layer off',
                  'the number format 2', '238 in the texture presets',
                  '400 in the unwrap ones', "Nira's 250 is declined"):
        assert given in listed, given


# ---------------------------------------------------------------------------
# The manifest and the remedies that name a preset
# ---------------------------------------------------------------------------

EXPECTED_FRAMES = {NIRA: '2', CESIUM: '2', UNREAL: '2', PLY: '2', LAS: '1',
                   **{twin: '0' for twin in LOCAL_TWINS},
                   'ModelExportParamsObj.xml': '0',
                   'ModelExportParamsObj_Metric.xml': '0'}


def test_every_profile_carries_the_frame_and_values_its_row_pins():
    """The gate would rewrite a difference on the next run; a committed
    file that already differs is a bug in the commit."""
    rows = pf.load_manifest()
    framed = {rule.file: rule.frame for rule in rows.values() if rule.frame}
    assert framed == EXPECTED_FRAMES
    for rule in rows.values():
        values = entries(rule.file)
        if rule.frame:
            assert holds(values, TYPE, rule.frame), rule.file
        for key, wanted in rule.require:
            assert holds(values, key, wanted), (rule.file, key, wanted)


def test_every_georeferenced_and_local_twin_row_pins_no_move():
    """Rotation and scale were pinned and MvsExportMove* was not, so a
    preset edited or re-dropped with a move was never rewritten by the
    gate - and the oracle compared the move only against the preset, which
    the echo followed (review 2026-10-02). Every profile that is exported
    georeferenced, or as one's local twin, pins all three to zero."""
    rows = pf.load_manifest()
    pinned = [rule for rule in rows.values()
              if rule.frame in ('1', '2') or rule.file in LOCAL_TWINS]
    assert {rule.file for rule in pinned} == set(SHIFTED) | {LAS} | set(
        LOCAL_TWINS)
    for rule in pinned:
        required = dict(rule.require)
        for key in ('MvsExportMoveX', 'MvsExportMoveY', 'MvsExportMoveZ'):
            assert key in required and pf.same_value(required[key], '0'), (
                rule.file, key)


def _remedies():
    from modules import cesium_placement, export_oracle
    import publish_nira
    return {
        'cesium_placement.PLACEABLE_MESH_PRESET':
            (cesium_placement.PLACEABLE_MESH_PRESET, '2'),
        'cesium_placement.NIRA_PARTS_PRESET':
            (cesium_placement.NIRA_PARTS_PRESET, '2'),
        'cesium_placement.UNREAL_PARTS_PRESET':
            (cesium_placement.UNREAL_PARTS_PRESET, '2'),
        'export_oracle.MESH_PRESET': (export_oracle.MESH_PRESET, '2'),
        'export_oracle.POINTCLOUD_PRESET':
            (export_oracle.POINTCLOUD_PRESET, '1'),
        # The ply-float32 refusal's remedy: a dense cloud goes out as type
        # 2 PLY (or as the LAS above), never as type 1 PLY.
        'export_oracle.DENSE_PLY_PRESET':
            (export_oracle.DENSE_PLY_PRESET, '2'),
        'publish_nira.NIRA_MESH_PRESET':
            (publish_nira.NIRA_MESH_PRESET, '2'),
    }


@pytest.mark.parametrize('constant', sorted(_remedies()))
def test_the_preset_a_refusal_names_exists_and_carries_its_frame(constant):
    """A remedy that names a file has to name one that is there - and one
    that writes what the refusal asks for: a mesh as type 2, a point cloud
    as type 1. (The twin of test_publish_nira's
    test_the_preset_a_refusal_names_exists, for every module that names
    one.)"""
    relative, frame = _remedies()[constant]
    assert relative.startswith('Metadata/'), relative
    path = os.path.join(RS_CLI, *relative.split('/'))
    assert os.path.isfile(path), f'{constant} names {relative}: no file'
    name = os.path.basename(path)
    assert holds(entries(name), TYPE, frame), (constant, name)
    assert pf.load_manifest()[name.lower()].frame == frame, constant
