#!/usr/bin/env python3
"""Export oracle - did RealityScan export what the preset asked for.

RealityScan exits 0 while applying no setting. An export preset whose key is
misspelt, whose file did not parse, or which simply does not name a key
leaves the export dialog's last state in force, and the model is written
anyway. NA167 H2075 (2026-10-01) is the incident: 61 components went out with
``MvsExportcoordinatesystemtype=0`` - RealityScan's local scene frame - under
a perfectly valid ``epsg:32653`` label, every run exited 0, and the first
anyone knew was a Cesium dry-run planning a mesh on the equator.

The only record of what an export actually did is the ``<ModelExport>`` tag of
the ``<model>.<ext>.rsInfo`` sidecar: RealityScan's own ECHO of the settings
it used. This module compares that echo against the preset that was supposed
to produce it, and checks the frame the export landed in. It reads files on
disk and nothing else: no RealityScan, no network, no registry.

    python -m modules.export_oracle DIR [--preset XML] [--crs epsg:NNNNN]
        [--flight-log TXT] [--expect-type N] [--allow-local] [--topology]
        [--json]

Exit codes: 0 ok, 2 blocked, 4 usage error.

``--topology`` (``verify_dir(..., topology=True)``) also reads every face of
every OBJ and PLY and BLOCKs a model that is not manifold (``non-manifold``,
:func:`topology_findings`, through ``modules.mesh_topology``): RealityScan's
Check Topology has no CLI command, and the owner's deliverable (2026-10-03)
is the smallest MANIFOLD mesh. Off by default, because it reads every face
- 5 s for the 3.5 M-triangle NA167 048 OBJ, about 110 s for a 70 M one.

WHAT IS OBSERVED AND WHAT IS ASSUMED

A pairing of preset key and echo attribute is OBSERVED only when the echo was
seen to FOLLOW the key: at least two different preset values on disk, each
with its own echo. A pairing seen at one value proves nothing, because an
attribute that reads the same in every sidecar could be driven by anything.
An OBSERVED pairing that disagrees is a BLOCK; an ASSUMED one is a WARN,
never a BLOCK, because the thing that is wrong may be the pairing.

The evidence is also per FORMAT where it is narrower than every format: each
format has its own writer, and a LAS echoes normals 0 under true. A value a
format was never exported with is ASSUMED on that format, whatever another
format showed (_OBSERVED_FORMATS, LAYER_OFF_OBSERVED). The Unreal FBX
profile is the case: normals off and the normal and unwrap layers off were
seen on OBJ only, and a BLOCK on them would refuse every fbx/ folder if
RealityScan's FBX writer turned out not to read those keys (review
2026-10-02).

The evidence is the export-frame probe (FINDINGS 2026-10-02, "Export-frame
probe"): 40 exports of NA167 H2075 components 048 and 108 by RealityScan
2.2.0.119430, each case's scratch preset beside what it wrote, under
``<NA167>/_run/probe_export_frames_2026-10-02/{presets,cases}`` with the full
table in its ``probe_report.md``. Before it: the 123 sidecars under NA167
``proc/exports_2026-10-01`` and the sidecars FINDINGS quotes from NA168 H2080
(2026-08-31) and NA165 H2060 (2026-09-01).

OBSERVED
  MvsExportcoordinatesystemtype <-> exportCoordinateSystemType, on both the
      <Model> and <ModelExport> tags: 0, 1 and 2 in the probe (OBJ, FBX, PLY,
      LAS), 3 on NA165.
  MvsExportScaleX/Y/Z <-> settingsScale: "100 100 100" from Obj.xml and
      "1 1 1" from Obj_Metric.xml, same model, same day.
  MvsExportRotationX/Y/Z <-> settingsRotation: "0 0 0" and "-90 -90 0" in
      the probe, every format. Neither value tells X from Y, so a mismatch
      that is only a reordering is a WARN.
  MvsMeshExportByParts <-> exportModelByParts: true -> 1 (d_obj_parts_t2,
      d_fbx_parts_t2, a_obj_gui_verbatim), false -> 0 (every other case).
  MvsMeshExportNormals <-> exportVertexNormals: false -> 0 on OBJ, true -> 1
      on OBJ (NA167), FBX and PLY. A LAS echoes 0 under true (the format
      carries no normals), so a point cloud is not compared. False on an FBX
      or PLY has never been exported: ASSUMED there (a WARN).
  MvsMeshExportNumberFormat <-> numberAsciiFormatting: 2, 3, 5 and 6 each
      echoed as asked (cases c_obj_*): 2 and 3 write 6 decimals, 5 full
      double precision, 6 exponent notation.
  MvsMeshExportTileType <-> tileType: 2 echoes 2 and names the pages UDIM
      style (``*_diffuse.1001.jpg``), 0 echoes 0 and writes ``*_u1_v1_*``.
  MvsMeshExportTexturing_Color8_0 / _Normal_0 / _Unwrap_0 <-> the layers
      written, each seen on and off on OBJ (cases e_obj_layers_*): a layer
      switched off is not written. Layer type 1 is colour, 2 the normal
      map, 5 the unwrap page. No FBX preset in the probe named a layer key
      (a_fbx_t2_r0 wrote all three layers by the dialog's default), so a
      layer written against its key on an FBX is ASSUMED (a WARN).
  A coordinate type 2 export records its offset as a <transformToModel>
      ELEMENT ``1 0 0 E 0 1 0 N 0 0 1 Z 0 0 0 1`` - row-major, translation in
      the last column - for OBJ, FBX, PLY and LAS alike (:func:`read_shift`).
      The offset is per COMPONENT: every model, part and point cloud of one
      component carries the same one. With a rotation the matrix comes out
      permuted and the vertices far from any site (~9.7 M m on NA167 048,
      whose offset carries a -9.37 M northing; NA168's rotated export sat
      ~350 km off), so type 2 needs zero rotation.
  A by-parts export writes one sidecar PER PART,
      ``<stem>_NNNNNNN.<ext>.rsInfo``, each with the same offset, and each
      part's OBJ header comment states that part's own counts (11 of 11).
      No set-level sidecar was written in any by-parts case.
  A PLY stores its vertices as float32: a type 1 PLY at UTM magnitude keeps
      only ~0.06 m (easting) to ~1 m (northing) of resolution.
  The header comment of an OBJ, ``# N vertices, M faces``, states the ``f``
      lines the file holds: equal in all 61 OBJs under NA167 ``<comp>/obj``
      and in every probe OBJ, whole or part.
  What a RealityScan FBX holds (:func:`fbx_census`, case a_fbx_t2_r0):
      3,480,635 polygons, the face count of the OBJ of the same model, and
      one Material object per texture page (7), each Texture naming its
      file. Y-up, UnitScaleFactor 100, the model under PreRotation -90 0 0;
      the type 2 offset is in the .rsInfo only, not in the FBX.

ASSUMED
  MvsExportMoveX/Y/Z <-> settingsAnchor: seen at zero only, and the two names
      do not even match. What a non-zero move does to a type 1 or 2 export
      is unobserved, so on those a non-zero settingsAnchor is refused
      outright, preset or not, like a rotation or a scale
      (_check_frame_settings).
  MvsMeshExportTexturing (the master switch) decides on a mesh: it was off
      only for LAS and PLY, which write no texture anyway. A layer the
      preset asks for and the export did not write is a WARN too - the
      probe's untextured HighPoly_Raw wrote no layer under a preset asking
      for colour and unwrap, so the model, not the preset, may lack it.

The coordinates themselves are checked as well, because a valid label does
not put them in the CRS it names: a type 1 file's bounding box and a type 2
offset must lie inside the CRS area of use (and the padded nav envelope when
a flight log is given). When they lie in the other hemisphere of their UTM
zone - NA167 H2075, georeferenced under zone 53 SOUTH (FINDINGS 2026-10-02) -
the refusal says so (``cesium_placement.diagnose_hemisphere``).

The owner's remedy for NA167 (2026-10-03, option (A)) exports under the
other twin of the zone and RELABELS the result with
``modules.hemisphere_relabel``, which records what it changed in
``hemisphere_relabel.json``. Such a folder verifies under the code it was
relabelled to, with a ``relabelled-hemisphere`` WARN naming the record, and
a file that no longer matches the record, or that it lists and is gone, is a
BLOCK (:func:`relabel_findings`). A LAS is also held to its OWN coordinate
system, the one a LAS reader places it by: it must be the sidecar's
(:func:`las_georeferencing`, review 2026-10-03).
"""
from __future__ import annotations

import argparse
import dataclasses
import itertools
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass
from pathlib import Path

from . import cesium_placement as cp
from .flight_logs import crs_for_flight_log
from .flightlog_format import ParamsXmlError, read_entries

EXIT_OK = 0
EXIT_BLOCKED = 2
EXIT_USAGE = 4

TYPE_KEY = 'MvsExportcoordinatesystemtype'

# The two coordinate types whose vertices are tied to the declared CRS: 1
# bakes the CRS coordinates into the file, 2 centres the model and records
# the offset. Rotation and scale are only meaningful to refuse on these.
GEOREFERENCED_TYPES = ('1', '2')

# What a refused export has to be redone with. A mesh goes out as type 2
# (cesium_placement explains why: type 1 spends an ASCII OBJ's significant
# digits on the UTM magnitude). A point cloud goes out as type 1, because a
# LAS reader takes coordinates from the file and never opens the sidecar that
# would carry a type 2 offset - and a LAS keeps them exactly, as integer
# records with a scale and offset. A PLY does not: it stores float32, so the
# dense PLY goes out as type 2 (probe 2026-10-02, FINDINGS).
MESH_PRESET = cp.PLACEABLE_MESH_PRESET
POINTCLOUD_PRESET = 'Metadata/ModelExportParamsLAS_ProjectOutput.xml'
DENSE_PLY_PRESET = 'Metadata/ModelExportParamsPLY_DensePoints.xml'

# The finding code of coordinates in the wrong hemisphere of their UTM zone.
# A caller with a re-export remedy of its own leaves it off this one: the
# finding says what to do itself - export again under the other twin of the
# zone when the label may be what is wrong, the owner's decision when the
# alignment is (cesium_placement.HEMISPHERE_CAUSES) - and a re-export with
# the right preset and the same CRS reproduces the error (publish_nira).
HEMISPHERE_CODE = 'wrong-hemisphere'

# The WARN every export relabelled by modules.hemisphere_relabel carries:
# its labels were edited after RealityScan wrote them, on the owner's
# decision of 2026-10-03, and a published asset must say so
# (relabel_findings).
RELABEL_CODE = 'relabelled-hemisphere'

# The BLOCK of a model whose faces are not manifold, read from the file when
# verify_dir is asked for topology (topology_findings).
TOPOLOGY_CODE = 'non-manifold'

# The driver that settled what a type 2 sidecar looks like (2026-10-02), and
# the one to run again if a sidecar turns up in a form it did not see.
PROBE = 'tools/probe_export_frames.py'

# formatAndVersionUID tokens of the formats that carry points and no surface.
POINTCLOUD_FORMATS = frozenset({'las', 'laz', 'e57'})

SIDECAR_EXTENSIONS = frozenset({'.rsinfo', '.rcinfo'})
MODEL_EXTENSIONS = frozenset({'.obj', '.fbx', '.ply', '.glb', '.gltf', '.dae',
                              '.las', '.laz', '.e57'})
UNREAL_PART_EXTENSIONS = frozenset({'.obj', '.fbx'})
TEXTURE_EXTENSIONS = frozenset({'.jpg', '.jpeg', '.png', '.tif', '.tiff',
                                '.bmp'})

# publish_cesium.py stages a LOCAL-frame rewrite of the mesh, with no
# sidecar, in <export>/_cesium_local by default. It is a by-product of a
# publish, not an export, so nothing under it is verified or counted - on
# NA167 H2075_048/obj_metric it would otherwise read as a second mesh that
# RealityScan wrote without an info file.
STAGING_DIRS = frozenset({'_cesium_local'})

# A by-parts export names its files <stem>_0000000.<ext>, _0000001, ... and
# writes one sidecar per part, <stem>_NNNNNNN.<ext>.rsInfo (probe 2026-10-02:
# OBJ and FBX by parts, 11 parts each, and the owner's GUI preset, 5 parts).
# A set-level <stem>.<ext>.rsInfo was never written, so a part is verified by
# its own sidecar or not at all (find_sidecar).
PART_RE = re.compile(r'^(?P<stem>.+)_(?P<index>\d{7})$')

# Unreal 5.7 Nanite: a mesh may carry at most 64 material slots, and one
# RealityScan texture page becomes one material on import. The face guideline
# is the top of the 20-40 M range that keeps a part importable.
NANITE_MATERIAL_SLOTS = 64
UNREAL_PART_FACE_GUIDELINE = 40_000_000

# <LayerN type="..."> codes, each observed on its own (probe cases
# e_obj_layers_c / _n / _u: one layer asked, that layer's pages written).
LAYER_TYPES = {'1': 'Color8', '2': 'Normal', '5': 'Unwrap'}
LAYER_KEYS = {
    'Color8': 'MvsMeshExportTexturing_Color8_0',
    'Normal': 'MvsMeshExportTexturing_Normal_0',
    'Unwrap': 'MvsMeshExportTexturing_Unwrap_0',
}
TEXTURING_KEY = 'MvsMeshExportTexturing'

_TOLERANCE = 1e-9
_IDENTITY = (1.0, 0.0, 0.0, 0.0,
             0.0, 1.0, 0.0, 0.0,
             0.0, 0.0, 1.0, 0.0,
             0.0, 0.0, 0.0, 1.0)


class ExportOracleError(RuntimeError):
    """The oracle was given something it cannot produce a verdict from."""


@dataclass(frozen=True)
class Finding:
    """One check, and what it found."""

    # 'OK' | 'INFO' | 'WARN' | 'BLOCK'. INFO is only ever produced by
    # topology_findings (verify_dir topology=True): counts, printed, never
    # a reason to fail.
    severity: str
    code: str       # short kebab id
    subject: str    # the file or the key the finding is about
    message: str


@dataclass(frozen=True)
class _Setting:
    """A preset key (or X/Y/Z triple) and the echo attribute reporting it."""

    code: str
    echo: str
    keys: tuple[str, ...]
    kind: str        # 'vector' | 'flag' | 'number'
    observed: bool   # module docstring: OBSERVED blocks, ASSUMED warns
    what: str


_SETTINGS = (
    _Setting('rotation', 'settingsRotation',
             ('MvsExportRotationX', 'MvsExportRotationY',
              'MvsExportRotationZ'),
             'vector', True, 'export rotation'),
    _Setting('scale', 'settingsScale',
             ('MvsExportScaleX', 'MvsExportScaleY', 'MvsExportScaleZ'),
             'vector', True, 'export scale'),
    _Setting('anchor', 'settingsAnchor',
             ('MvsExportMoveX', 'MvsExportMoveY', 'MvsExportMoveZ'),
             'vector', False, 'export move'),
    _Setting('by-parts', 'exportModelByParts', ('MvsMeshExportByParts',),
             'flag', True, 'save mesh by parts'),
    _Setting('normals', 'exportVertexNormals', ('MvsMeshExportNormals',),
             'flag', True, 'vertex normals'),
    _Setting('number-format', 'numberAsciiFormatting',
             ('MvsMeshExportNumberFormat',), 'number', True, 'number format'),
    _Setting('tile-type', 'tileType', ('MvsMeshExportTileType',), 'number',
             True, 'texture tile naming'),
)

_ASSUMED_NOTE = (
    'This pairing of key and echo has been seen on disk at one value only, '
    'so the pairing may be what is wrong rather than the export: check the '
    'files that were written, and record what you find in docs/log/FINDINGS.md.')

# The pairings whose evidence is narrower than every format: setting code
# -> ({preset value as compared: formats an export at that value was seen
# on, echoing it}, where). A value asked of a format not in its set is
# ASSUMED on that format (module docstring). From the probe's presets and
# sidecars side by side (FINDINGS 2026-10-02) and the NA167 exports of
# 2026-10-01 (Obj_Metric, normals true, echo 1).
_OBSERVED_FORMATS = {
    'normals': (
        {0.0: frozenset({'obj'}), 1.0: frozenset({'obj', 'fbx', 'ply'})},
        'false -> 0 on OBJ only (probe a_obj_*, c_obj_*, e_obj_*); true -> '
        '1 on OBJ (NA167 2026-10-01), FBX (a_fbx_*, d_fbx_parts_t2) and PLY '
        '(a_ply_*)'),
}
# The formats a layer key switched OFF was seen to keep that layer out of
# (probe e_obj_layers_c / _n / _u / _nu / _cn). Every probe FBX named no
# layer key and wrote all three layers.
LAYER_OFF_OBSERVED = frozenset({'obj'})


def _format_note(fmt: str, asked: str, seen: str) -> str:
    """The ASSUMED note for a value never exported in this format."""
    shown = (fmt or 'this format').upper()
    return (f'No {shown} export has been seen with {asked} - the evidence is '
            f'{seen} - so whether RealityScan\'s {shown} writer honours it is '
            'not established, and the pairing may be what is wrong rather '
            'than the export. Check the files that were written (an FBX '
            'part imported into Unreal shows its normals and materials), '
            'record what you find in docs/log/FINDINGS.md, and make the pairing '
            f'OBSERVED for {shown} in export_oracle once it is seen.')
_NOT_APPLIED_NOTE = (
    'RealityScan exits 0 whether or not it applies a preset. Check that the '
    'export command was handed this preset and that the file names the key '
    'exactly, then re-export.')


# --------------------------------------------------------------------------
# Reading presets and the echo
# --------------------------------------------------------------------------

def as_bool(value: str) -> bool:
    """One reading of every spelling RealityScan gives a boolean.

    The same key is written ``true``/``false`` in one preset, ``0``/``1`` in
    another, ``0x1`` or ``1.0`` in a third, and the GUI's own export writes
    ``-1`` for a ticked box (``MvsMeshExportTexturing_Color8_0="-1"``, owner's
    dialog export 2026-10-02). Reading ``-1`` as false - which ``value == '1'``
    does - turns every GUI-exported preset inside out.

    Anything else raises ``ValueError``: a number such as ``2`` is not a
    boolean, and guessing it true would hide a key that means something else.
    """
    text = value.strip().lower()
    if text == 'true':
        return True
    if text == 'false':
        return False
    try:
        number = float(int(text, 0))
    except ValueError:
        try:
            number = float(text)
        except ValueError:
            number = None
    if number in (1.0, -1.0):
        return True
    if number == 0.0:
        return False
    raise ValueError(f'"{value}" is not one of the boolean spellings '
                     'RealityScan writes (true, false, -1, 0, 1, 0x1)')


def _number(value: str) -> float:
    return float(value.strip())


def _vector(value: str | None) -> tuple[float, float, float]:
    """``"0 0 0"`` -> ``(0.0, 0.0, 0.0)``; anything else raises ValueError."""
    if value is None:
        raise ValueError('the attribute is absent')
    parts = value.split()
    if len(parts) != 3:
        raise ValueError(f'"{value}" is not three numbers')
    return (float(parts[0]), float(parts[1]), float(parts[2]))


def _close(left, right) -> bool:
    return (len(left) == len(right)
            and all(abs(a - b) <= _TOLERANCE for a, b in zip(left, right)))


def _matches(got: tuple[float, ...], asked: dict[int, float],
             order=None) -> bool:
    """True when every component the preset names equals the echo's.

    ``asked`` maps a component's index to the preset's value, so a preset
    naming two of X, Y, Z is held to those two. ``order`` reads the echo's
    components in another order.
    """
    order = range(len(got)) if order is None else order
    return all(abs(got[order[index]] - value) <= _TOLERANCE
               for index, value in asked.items())


def _reordered(got: tuple[float, ...], asked: dict[int, float]) -> bool:
    """True when the named values are all in the echo, on other axes."""
    return any(_matches(got, asked, order)
               for order in itertools.permutations(range(len(got))))


def read_preset(preset: Path) -> dict[str, str]:
    """The keys a model-export preset names, through the repo's one params
    reader (``flightlog_format.read_entries``, which refuses a duplicate key).

    A preset that names no ``Mvs*`` key is refused rather than compared: it
    is some other params file, and every check against it would report "the
    preset does not name this key" and nothing worse.
    """
    try:
        entries = read_entries(str(preset))
    except FileNotFoundError as exc:
        raise ExportOracleError(
            f'export preset {preset} does not exist. Pass the params XML the '
            'export was run with (Metadata/ModelExportParams*.xml).') from exc
    except (ParamsXmlError, OSError) as exc:
        raise ExportOracleError(
            f'export preset {preset} cannot be read: {exc}') from exc
    if not any(key.startswith('Mvs') for key in entries):
        raise ExportOracleError(
            f'{preset} names no Mvs* key, so it is not a model-export preset '
            'and nothing in a sidecar can be compared with it. Pass the '
            'params XML the export was run with '
            '(Metadata/ModelExportParams*.xml).')
    return entries


@dataclass(frozen=True)
class _Echo:
    """The ``<ModelExport>`` tag: its attributes, and (type, extension) of
    each ``<LayerN>``."""

    attrs: dict[str, str]
    layers: tuple[tuple[str, str], ...]


def _read_echo(sidecar: Path, text: str | None = None) -> _Echo | None:
    """The ``<ModelExport>`` half of a sidecar, or None when it has none.

    The ``<Model>`` half - CRS, coordinate type, transformToModel - is read by
    ``cesium_placement.parse_rsinfo`` and nowhere else. ``text`` stands in
    for the file, as it does there.
    """
    raw = (sidecar.read_text(encoding='utf-8-sig', errors='replace')
           if text is None else text.lstrip('\ufeff'))
    try:
        root = ET.fromstring(f'<rsInfo>{raw}</rsInfo>')
    except ET.ParseError as exc:
        raise ExportOracleError(
            f'{sidecar} is not parseable as XML: {exc}') from exc
    tag = root.find('ModelExport')
    if tag is None:
        return None
    layers = tuple(
        (child.attrib.get('type', ''),
         child.attrib.get('textureExtension', ''))
        for child in tag if re.fullmatch(r'Layer\d+', child.tag))
    return _Echo(dict(tag.attrib), layers)


def _model_format(sidecar: Path, echo: _Echo | None) -> str:
    """``'obj'``, ``'las'``, ... from ``<model>.<ext>.rsInfo``.

    The file name is the load-bearing part - RealityScan finds a sidecar by
    it - so it is preferred over the echo's own ``formatAndVersionUID``.
    """
    inner = Path(sidecar.stem).suffix.lower().lstrip('.')
    if inner:
        return inner
    if echo is not None:
        tokens = echo.attrs.get('formatAndVersionUID', '').split()
        if tokens:
            return tokens[0].lower()
    return ''


def _remedy(fmt: str) -> str:
    """What to re-export with, for a mesh or for a point cloud.

    This is the ORACLE's answer. A publisher with a preset of its own passes
    ``remedy=`` to :func:`verify_export` instead: publish_nira refusals used
    to name this preset and then the Nira one, two different answers to
    "what do I re-export with" in one message (review 2026-10-02).
    """
    pin = ('Pin the project and output coordinate systems to the CRS of the '
           'dive before the export (-setProjectCoordinateSystem and '
           '-setOutputCoordinateSystem; ExportDeliverables.bat takes it from '
           'RS_PROJECT_CRS).')
    if fmt in POINTCLOUD_FORMATS:
        return ('Re-export the point cloud with the coordinate type 1 '
                f'"Project output" preset ({POINTCLOUD_PRESET}): a LAS reader '
                'takes coordinates from the file, not from the sidecar. '
                + pin)
    if fmt == 'ply':
        return ('Re-export the PLY with the coordinate type 2 "Shifted '
                f'project output" preset ({DENSE_PLY_PRESET}) - a PLY stores '
                'float32, which cannot hold UTM coordinates to the '
                'centimetre - or the point cloud as LAS with the type 1 '
                f'preset ({POINTCLOUD_PRESET}). ' + pin)
    # Named per format, as cesium_placement's own remedy names them: the
    # Unreal FBX folder of ExportDeliverables was told to re-export with
    # the one-file OBJ preset (integration, step 6).
    if fmt == 'fbx':
        preset = f'{cp.UNREAL_PARTS_PRESET}, the Unreal profile'
    else:
        preset = (f'{MESH_PRESET} for one OBJ, {cp.NIRA_PARTS_PRESET} for '
                  'the Nira OBJ by parts')
    return ('Re-export the mesh with a coordinate type 2 "Shifted project '
            f'output" preset ({preset}): zero rotation, unit scale, the '
            'offset recorded in the .rsInfo. ' + pin)


# --------------------------------------------------------------------------
# The checks
# --------------------------------------------------------------------------

def _then(cause: str, redo: str) -> str:
    """A finding's cause followed by what to redo, when there is anything to
    say: a caller that states the remedy once itself passes none."""
    return f'{cause} {redo}' if redo else cause


def _check_type(out: list[Finding], info: cp.RSInfo, echo: _Echo | None,
                wanted: dict[str, str] | None, expect_type: str | None,
                allow_local: bool, fmt: str,
                remedy: str | None) -> str | None:
    """The coordinate type: recorded, consistent, asked for, and usable.

    Returns the type when it is one of the four RealityScan writes, so the
    later checks know which frame rules apply; None otherwise.
    """
    redo = _remedy(fmt) if remedy is None else remedy
    name = info.path.name
    cs_type = info.export_cs_type
    if cs_type is None:
        out.append(Finding(
            'BLOCK', 'type-missing', name,
            _then(f'{name} records no exportCoordinateSystemType on its '
                  '<Model> tag, so nothing says what frame the vertices are '
                  'in. RealityScan 2.2 always writes it; this sidecar was '
                  'edited, truncated, or written by something else.', redo)))
        return None

    if echo is not None:
        echoed = echo.attrs.get('exportCoordinateSystemType')
        if echoed != cs_type:
            shown = 'no type' if echoed is None else f'type {echoed}'
            out.append(Finding(
                'BLOCK', 'type-disagrees', name,
                _then(f'{name} contradicts itself: <Model> says coordinate '
                      f'type {cs_type} and <ModelExport> says {shown}. Both '
                      'are written by the same export and have agreed in '
                      'every sidecar on record, so this file is not a '
                      'faithful record of one export.', redo)))

    if cs_type not in cp.COORDINATE_TYPES:
        out.append(Finding(
            'BLOCK', 'type-unknown', name,
            _then(f'{name} records exportCoordinateSystemType="{cs_type}", '
                  'which is not one of the four coordinate types RealityScan '
                  f'2.2 writes ({sorted(cp.COORDINATE_TYPES)}). What frame '
                  'that leaves the vertices in is not established.', redo)))
        return None
    label = cp.COORDINATE_TYPES[cs_type]

    if wanted is not None:
        if TYPE_KEY not in wanted:
            out.append(_key_missing(TYPE_KEY, f'coordinate type {cs_type} '
                                    f'"{label}"'))
        else:
            try:
                asked = _number(wanted[TYPE_KEY])
            except ValueError:
                asked = None
            if asked != float(cs_type):
                out.append(Finding(
                    'BLOCK', 'type-not-applied', TYPE_KEY,
                    f'the preset sets {TYPE_KEY}={wanted[TYPE_KEY]} but '
                    f'{name} echoes coordinate type {cs_type} "{label}": the '
                    'export did not use the frame the preset asked for. '
                    + _NOT_APPLIED_NOTE))

    if cs_type == '3':
        gate = Finding(
            'BLOCK', 'type-same-as-xmp', name,
            _then(f'{name} was exported with coordinate type 3 "Same as '
                  'XMP": the vertices are Earth-centred (ECEF) and the '
                  'coordinate system the sidecar names is a stale project '
                  'label that does not describe them (NA165 H2060 carried a '
                  'UTM 55N label on a site in UTM 2 South). No preset may '
                  'use it.', redo))
    elif cs_type == '0':
        if allow_local:
            gate = Finding(
                'WARN', 'local-frame', name,
                f'{name} is a coordinate type 0 "Grid plane" export, '
                "accepted because a local frame was asked for: the vertices "
                "are in RealityScan's scene frame and the file cannot be "
                'published to Cesium or Nira.')
        else:
            # --allow-local is this module's own flag. A publisher has no
            # such thing - a local export cannot be published at all - so
            # the hint goes only where the oracle's own remedy does.
            cause = (
                f'{name} was exported with coordinate type 0 "Grid plane": '
                "the vertices are in RealityScan's LOCAL scene frame, not in "
                'the coordinate system the sidecar names (NA167 H2075 went '
                'out this way and was planned on the equator).')
            hint = ('' if remedy is not None else
                    'A campaign that is deliberately not georeferenced is '
                    'verified with --allow-local, and still cannot be '
                    'published.')
            gate = Finding('BLOCK', 'type-local', name,
                           _then(_then(cause, redo), hint))
    else:
        gate = Finding('OK', 'type', name,
                       f'coordinate type {cs_type} "{label}"')
    out.append(gate)

    if cs_type == '1' and fmt == 'ply':
        # The probe's a_ply_t1_r0 against its LAS twin a_las_t1_r0: the same
        # points, the PLY's rounded to 0.0625 m in easting and 1 m in
        # northing (FINDINGS 2026-10-02).
        out.append(Finding(
            'BLOCK', 'ply-float32', name,
            _then(f'{name} is a coordinate type 1 "Project output" PLY. A '
                  'PLY stores its vertices as float32, which keeps no more '
                  'than ~0.06 m of resolution at a UTM easting and ~1 m at '
                  'a northing near 10,000,000 (probe 2026-10-02), so the '
                  'coordinates in the file are not the ones RealityScan '
                  'computed.', redo)))

    # Said once: a type the gate has already refused is not reported a second
    # time as "not the type that was required".
    if (expect_type is not None and cs_type != expect_type
            and gate.severity != 'BLOCK'):
        usual = '1' if fmt in POINTCLOUD_FORMATS else '2'
        out.append(Finding(
            'BLOCK', 'type-unexpected', name,
            _then(f'{name} was exported with coordinate type {cs_type} '
                  f'"{label}" where type {expect_type} '
                  f'"{cp.COORDINATE_TYPES[expect_type]}" is required.',
                  redo if remedy is not None or expect_type == usual else
                  'Re-export with a preset that sets '
                  f'{TYPE_KEY}={expect_type}.')))
    return cs_type


def _key_missing(key: str, echoed: str) -> Finding:
    return Finding(
        'WARN', 'preset-key-missing', key,
        f'the preset does not name {key}, so the export used whatever the '
        f'export dialog was last left at (the sidecar echoes {echoed}). A '
        'params file governs only the keys it names: add the key to the '
        'preset so the next export does not depend on that state.')


def _epsg(text: str) -> str | None:
    match = re.fullmatch(r'\s*epsg:(\d+)\s*', text, re.IGNORECASE)
    return f'EPSG:{match.group(1)}' if match else None


def _check_crs(out: list[Finding], info: cp.RSInfo, crs: str | None,
               cs_type: str | None, allow_local: bool) -> None:
    """The CRS label: present, and the one the caller expects.

    The label is the PROJECT setting carried along, chosen from a list that
    accumulates across cruises (NA165: three entries in one project, and the
    export named the wrong one). Presence alone therefore proves little,
    which is why an uncompared label is a WARN rather than an OK.
    """
    name = info.path.name
    label = info.crs_name
    if cs_type == '0' and allow_local:
        out.append(Finding(
            'OK', 'crs', name,
            'local frame: the coordinate system label '
            + (f'"{label}" ' if label else '(absent) ')
            + 'does not describe the vertices and is not checked'))
        return
    if not label:
        out.append(Finding(
            'BLOCK', 'crs-missing', name,
            f'{name} names no coordinate system '
            '(globalCoordinateSystemName is absent or empty): the project '
            'was not georeferenced when it was exported, so nothing places '
            'the model. Set the project and output coordinate systems '
            '(-setProjectCoordinateSystem, -setOutputCoordinateSystem) and '
            're-export.'))
        return
    if crs is None:
        out.append(Finding(
            'WARN', 'crs-not-compared', name,
            f'{name} names "{label}", which was not compared with anything: '
            'the label is the project setting, and it has been wrong before '
            '(NA165 H2060). Pass the CRS of the dive (--crs epsg:NNNNN) to '
            'have it checked.'))
        return

    wanted_epsg = _epsg(crs)
    if wanted_epsg is not None:
        same = info.epsg == wanted_epsg
    else:
        same = (info.crs_proj is not None
                and ' '.join(info.crs_proj.split()) == ' '.join(crs.split()))
    if same:
        out.append(Finding('OK', 'crs', name, f'coordinate system "{label}"'))
        return
    out.append(Finding(
        'BLOCK', 'crs-mismatch', name,
        f'{name} names "{label}" where the dive is in {crs}. The export took '
        'its coordinate system from project state instead of from the dive: '
        'pin both the project and the output coordinate system to '
        f'{crs} before the export (-setProjectCoordinateSystem, '
        '-setOutputCoordinateSystem) and re-export.'))


def _check_settings(out: list[Finding], echo: _Echo,
                    wanted: dict[str, str], fmt: str) -> None:
    """Each preset key against the echo attribute that reports it."""
    for setting in _SETTINGS:
        if setting.code == 'normals' and fmt in POINTCLOUD_FORMATS:
            out.append(Finding(
                'OK', 'normals', setting.keys[0],
                f'not compared: a {fmt} file carries no vertex normals, and '
                'its sidecar echoes 0 whatever the preset asks for (NA167 '
                'H2075 LAS exports, probe cases a_las_*)'))
            continue
        if setting.code == 'tile-type' and not echo.layers:
            # Tile type names texture pages. It was observed on meshes that
            # wrote some (UDIM .1001 names under 2, _u1_v1_ under 0); what a
            # LAS or PLY echoes under 2 has not been seen, and with no page
            # written there is nothing on disk it could be wrong about.
            out.append(Finding(
                'OK', setting.code, setting.keys[0],
                'not compared: no texture layer was written, so there is no '
                'page for the tile type to name'))
            continue
        severity = 'BLOCK' if setting.observed else 'WARN'
        note = _NOT_APPLIED_NOTE if setting.observed else _ASSUMED_NOTE
        raw = echo.attrs.get(setting.echo)
        echoed = f'{setting.echo}="{raw}"'

        present = [key for key in setting.keys if key in wanted]
        if len(present) < len(setting.keys):
            if (setting.code == 'number-format'
                    and _is_false(wanted.get(
                        'MvsMeshExportNumberFormatAllowed'))):
                out.append(Finding(
                    'OK', setting.code, setting.keys[0],
                    'not compared: the preset marks the number format as not '
                    'applicable to its file format '
                    '(MvsMeshExportNumberFormatAllowed is off)'))
                continue
            for key in setting.keys:
                if key not in wanted:
                    out.append(_key_missing(key, echoed))
            # The components the preset DOES name are still compared. A
            # preset naming ScaleX and ScaleY but not ScaleZ used to skip
            # the whole triple, so a scale-100 echo under ScaleX=ScaleY=1
            # came back as a WARN for the absent key and no BLOCK (review
            # 2026-10-02).
            if not present:
                continue
        named = ', '.join(f'{key}={wanted[key]}' for key in present)

        if raw is None:
            out.append(Finding(
                severity, f'{setting.code}-not-echoed', setting.echo,
                f'the sidecar has no {setting.echo} attribute, so nothing '
                f'shows whether the preset ({named}) was applied. ' + note))
            continue
        try:
            if setting.kind == 'vector':
                got = _vector(raw)
                asked = {index: _number(wanted[key])
                         for index, key in enumerate(setting.keys)
                         if key in wanted}
            elif setting.kind == 'flag':
                got = (float(as_bool(raw)),)
                asked = {0: float(as_bool(wanted[setting.keys[0]]))}
            else:
                got = (_number(raw),)
                asked = {0: _number(wanted[setting.keys[0]])}
        except ValueError as exc:
            out.append(Finding(
                severity, f'{setting.code}-unreadable', setting.echo,
                f'cannot compare the {setting.what}: preset {named}, sidecar '
                f'{echoed}: {exc}. ' + note))
            continue

        narrower = _OBSERVED_FORMATS.get(setting.code)
        if (setting.observed and narrower is not None
                and fmt not in narrower[0].get(asked[0], ())):
            severity, note = 'WARN', _format_note(fmt, named, narrower[1])

        if _matches(got, asked):
            out.append(Finding('OK', setting.code, setting.echo,
                               f'{setting.what}: {echoed}'))
        elif _reordered(got, asked):
            out.append(Finding(
                'WARN', f'{setting.code}-order', setting.echo,
                f'the preset sets {named} and the sidecar echoes {echoed}: '
                'the values the preset names, on other axes. That the echo '
                'lists X, Y, Z in that order is assumed - no export on '
                'record tells X from Y - so compare the model against the '
                'preset by eye before publishing it, and record the result '
                'in docs/log/FINDINGS.md.'))
        else:
            out.append(Finding(
                severity, f'{setting.code}-not-applied', setting.echo,
                f'the preset sets {named} but the sidecar echoes {echoed}: '
                f'the export used a different {setting.what} than the preset '
                'asked for. ' + note))


def _is_false(value: str | None) -> bool:
    if value is None:
        return False
    try:
        return not as_bool(value)
    except ValueError:
        return False


def _check_layers(out: list[Finding], echo: _Echo,
                  wanted: dict[str, str] | None, fmt: str = 'obj') -> None:
    """The texture layers written, against the preset's layer keys.

    The count is checked against the tags first, preset or no preset: it is
    the sidecar's own statement of how many ``<LayerN>`` follow, and a file
    that disagrees with itself was truncated or edited.
    """
    counted = echo.attrs.get('exportedLayerCount')
    if counted is None:
        out.append(Finding(
            'WARN', 'layers-uncounted', 'exportedLayerCount',
            f'the sidecar has no exportedLayerCount; {len(echo.layers)} '
            '<LayerN> tag(s) are taken as the whole list. Every RealityScan '
            '2.2 sidecar on record carries the count, so check that this '
            'file was not edited.'))
    elif counted.strip() != str(len(echo.layers)):
        out.append(Finding(
            'BLOCK', 'layers-inconsistent', 'exportedLayerCount',
            f'the sidecar says exportedLayerCount="{counted}" and holds '
            f'{len(echo.layers)} <LayerN> tag(s). It is truncated or was '
            'edited by hand, so it is not a record of what was exported. '
            'Re-export to get a sidecar RealityScan wrote.'))

    written: set[str] = set()
    for code, extension in echo.layers:
        layer = LAYER_TYPES.get(code)
        if layer is None:
            out.append(Finding(
                'WARN', 'layer-unknown', 'ModelExport',
                f'the sidecar lists a texture layer of type "{code}" '
                f'({extension or "no extension"}), a code this oracle has '
                'not met. Find which texture pages it produced beside the '
                'model and add the code to export_oracle.LAYER_TYPES.'))
        else:
            written.add(layer)
    if wanted is None:
        return

    # Each layer key was seen on AND off, and a layer switched off was never
    # written (probe cases e_obj_layers_*), so a layer written against its
    # key is a preset that was not applied: BLOCK. On OBJ: no other format
    # was ever exported with a layer key off, and on one that was not the
    # same written layer is a WARN (LAYER_OFF_OBSERVED). The reverse is not
    # proof. The probe's untextured HighPoly_Raw wrote no layer at all under
    # a preset asking for colour and unwrap - the model had none to give -
    # so a layer asked for and missing is a WARN. So is anything decided by
    # the master switch alone, which was off only on formats that carry no
    # texture (LAS, PLY).
    texturing_off = _is_false(wanted.get(TEXTURING_KEY))
    listed = [code for code, _ in echo.layers]
    for layer, key in LAYER_KEYS.items():
        was_written = layer in written
        state = 'was written' if was_written else 'was not written'
        if key in wanted:
            named = f'{key}={wanted[key]}'
            try:
                asked = as_bool(wanted[key])
            except ValueError as exc:
                out.append(Finding(
                    'WARN', 'layer-unreadable', key,
                    f'cannot tell whether the preset asks for the {layer} '
                    f'layer: {exc}.'))
                continue
            observed = not asked and fmt in LAYER_OFF_OBSERVED
            note = (_format_note(fmt, named, 'a layer key off on OBJ only '
                                 '(probe e_obj_layers_*)')
                    if not asked and not observed else _ASSUMED_NOTE)
            if asked and texturing_off:
                asked = False
                named += f' under {TEXTURING_KEY}={wanted[TEXTURING_KEY]}'
        elif texturing_off:
            asked, observed = False, False
            named = f'{TEXTURING_KEY}={wanted[TEXTURING_KEY]}'
            note = _ASSUMED_NOTE
        else:
            out.append(_key_missing(key, f'the {layer} layer {state}'))
            continue
        if asked == was_written:
            out.append(Finding('OK', 'layer', key, f'{layer} layer {state}'))
        elif was_written:
            out.append(Finding(
                'BLOCK' if observed else 'WARN', 'layer-not-applied', key,
                f'the preset sets {named} but the {layer} layer was written '
                f'(the sidecar lists layer types {listed}). '
                + ('The export did not apply the preset, and the pages are '
                   'dead weight in an upload: nothing references an unwrap '
                   'page, and the Nira profile takes no normal map. '
                   + _NOT_APPLIED_NOTE if observed else note)))
        else:
            out.append(Finding(
                'WARN', 'layer-not-written', key,
                f'the preset sets {named} but the {layer} layer was not '
                f'written (the sidecar lists layer types {listed}). The '
                'model may carry no such layer - an untextured model writes '
                'none under any preset (probe 2026-10-02, HighPoly_Raw) - so '
                'check that the model exported is the textured one before '
                'publishing it untextured.'))


def _check_frame_settings(out: list[Finding], echo: _Echo,
                          cs_type: str | None, redo: str) -> None:
    """Zero rotation, unit scale and no move on a georeferenced export.

    Independent of any preset: whatever asked for it, a rotated or scaled
    export is not in the CRS its sidecar names. NA168 H2080 went out through
    a DCC transformation preset at ``-90 -90 0`` and its vertices sit ~350 km
    from the site; the probe's -90 -90 0 type 2 exports permuted the matrix
    and wrote vertices ~9.7 M m out (FINDINGS 2026-10-02). Nira and Unreal
    both take the mesh as written.

    The move (``settingsAnchor``, from MvsExportMoveX/Y/Z) is held to zero
    the same way. Every export on record echoes ``0 0 0``, so what a move
    does to a type 1 or 2 export is unobserved; if it shifts the vertices,
    a mesh moved by tens of metres keeps an offset inside the area of use
    and the 25 m-padded nav envelope, and a preset whose move drifted was
    reported OK because its echo followed it (review 2026-10-02).
    """
    if cs_type not in GEOREFERENCED_TYPES:
        return
    dcc = ('The DCC transformation presets of the export dialog (Unreal, '
           'Maya, Blender, ...) carry -90 -90 0 for an OBJ and a scale of '
           '100 - NA168 H2080 went out that way.')
    for attribute, neutral, code, word, why in (
            ('settingsRotation', (0.0, 0.0, 0.0), 'rotated-export',
             'rotation', dcc),
            ('settingsScale', (1.0, 1.0, 1.0), 'scaled-export', 'scale',
             dcc),
            ('settingsAnchor', (0.0, 0.0, 0.0), 'moved-export', 'move',
             'Every export on record echoes settingsAnchor="0 0 0" and no '
             'deliverable preset moves the model, so what a move does here '
             'has never been seen; a mesh moved by tens of metres would '
             'still pass the area of use and the nav envelope.')):
        raw = echo.attrs.get(attribute)
        try:
            vector = _vector(raw)
        except ValueError as exc:
            out.append(Finding(
                'BLOCK', f'{word}-unreadable', attribute,
                _then(f'cannot read the export {word} from the sidecar '
                      f'({attribute}: {exc}), so nothing shows the model is '
                      'axis-aligned, at true scale and not moved.', redo)))
            continue
        if _close(vector, neutral):
            out.append(Finding('OK', f'{word}-neutral', attribute,
                               f'{attribute}="{raw}"'))
            continue
        out.append(Finding(
            'BLOCK', code, attribute,
            _then(f'the export was made with {attribute}="{raw}" under '
                  f'coordinate type {cs_type}: the vertices are not in the '
                  'coordinate system the sidecar names, and Nira and Unreal '
                  'both need zero rotation, unit scale and no move. '
                  f'{why} Set MvsExportTransformationPreset=Custom, '
                  'MvsExportRotationX/Y/Z=0, MvsExportScaleX/Y/Z=1 and '
                  'MvsExportMoveX/Y/Z=0.', redo)))


class _TransformRefused(ExportOracleError):
    """A type 2 transformToModel that :func:`read_shift` will not read."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def read_shift(info: cp.RSInfo) -> tuple[float, float, float]:
    """The (east, north, Z) offset a coordinate type 2 sidecar records.

    OBSERVED (export-frame probe, FINDINGS 2026-10-02): every type 2,
    zero-rotation export - OBJ, FBX, PLY and LAS, whole and by parts -
    carries a <transformToModel> element of the form

        1 0 0 E  0 1 0 N  0 0 1 Z  0 0 0 1

    row-major, the offset in the LAST COLUMN, east, north and Z in CRS
    units. The offset is ADDED to a vertex: each type 2 file's bounding box
    plus it equals the box of its type 1 twin to the micrometre (OBJ, FBX,
    LAS; a_obj_t2_r0 is ``1 0 0 383676.587746766 0 1 0 -9372945.93447618
    0 0 1 -1246.13599098753 0 0 0 1``). One component has one offset,
    shared by every model, part and point cloud of it.

    Nothing else is accepted. A matrix whose 3x3 part is not the identity
    is a rotated or scaled export - with -90 -90 0 the probe's came out
    permuted (``0 0 1 E 1 0 0 N 0 1 0 Z``) beside vertices ~9.7 M m out - and
    an offset in the last ROW is a layout no export has written. Both are
    refused, the second with the probe to run, never read as a guess.

    The readings are ``cesium_placement``'s own (``_candidates``,
    ``_linear_part``, ``apply_interpretation``), restricted to the ones that
    do not permute the axes - a permutation is how a rotation shows up, and
    it must not be mistaken for a translation.

    Raises ``_TransformRefused``. What the caller still has to do is prove
    the offset lands inside the CRS, which this function does not.
    """
    import numpy as np

    name = info.path.name
    probe = ('Every type 2 sidecar the export-frame probe saw (FINDINGS '
             '2026-10-02) holds "1 0 0 E 0 1 0 N 0 0 1 Z 0 0 0 1". Run the '
             f'probe ({PROBE}) on one small component of this export, record '
             'what its type 2 sidecar holds in docs/log/FINDINGS.md, and teach '
             'export_oracle.read_shift that form only if it is new.')
    if info.transform is None:
        raise _TransformRefused(
            'shift-not-recorded',
            f'{name} is a coordinate type 2 export with no transformToModel, '
            'so the offset back to the project output CRS is not where this '
            'oracle looks for it. ' + probe)
    if abs(info.transform[15] - 1.0) > _TOLERANCE:
        raise _TransformRefused(
            'shift-unrecognised',
            f'{name}: the last value of transformToModel is '
            f'{info.transform[15]:g}, not 1, so the matrix is not an affine '
            'transform in either layout. ' + probe)

    # Keyed by WHERE in the matrix the reading finds its offset, never by
    # the offset's value: the four unpermuted readings are two layouts, the
    # last column (row-major/Mv, col-major/vM) and the last row. Collecting
    # the values in a set let a matrix holding the SAME three numbers in
    # both places collapse to one offset and pass as a translation, the one
    # form this function says it refuses (review 2026-10-02).
    offsets: dict[str, tuple[float, float, float]] = {}
    for reading in cp._candidates():
        if reading.perm != (0, 1, 2):
            continue
        linear = cp._linear_part(info.transform, reading)
        if not np.allclose(linear, np.eye(3), rtol=0.0, atol=_TOLERANCE):
            rows = '; '.join(' '.join(f'{value:g}' for value in row)
                             for row in linear)
            raise _TransformRefused(
                'transform-not-translation',
                f'{name} is a coordinate type 2 export whose transformToModel '
                f'rotates or scales (its 3x3 part is [{rows}]). A shifted '
                'export has to be a pure translation: Nira and Unreal place '
                'the mesh by the offset alone and take the vertices as '
                'written.')
        moved = cp.apply_interpretation(np.zeros((1, 3)), info.transform,
                                        reading)[0]
        column = (reading.layout == 'row-major') == (reading.mode == 'Mv')
        offsets['last column' if column else 'last row'] = (
            float(moved[0]), float(moved[1]), float(moved[2]))

    moving = {where: offset for where, offset in sorted(offsets.items())
              if any(abs(value) > _TOLERANCE for value in offset)}
    if not moving:
        raise _TransformRefused(
            'shift-not-recorded',
            f'{name} is a coordinate type 2 export whose transformToModel is '
            'the identity: it records no offset, so either the export was '
            'not shifted or the offset is somewhere this oracle does not '
            'look. ' + probe)
    if len(moving) > 1:
        raise _TransformRefused(
            'shift-unrecognised',
            f'{name}: transformToModel holds values in both its last column '
            f'and its last row ({list(moving.values())}), which is a '
            'translation in neither layout. ' + probe)
    if 'last column' not in moving:
        raise _TransformRefused(
            'shift-unrecognised',
            f'{name}: transformToModel holds its offset in the last ROW '
            f'({moving["last row"]}), a layout no RealityScan export has '
            'been seen to write: the probe saw the offset in the last '
            'column every time. Reading it anyway would be a guess at what '
            'the matrix means. ' + probe)
    return moving['last column']


def _check_transform(out: list[Finding], info: cp.RSInfo, echo: _Echo | None,
                     cs_type: str | None, nav_envelope: dict | None,
                     redo: str, dive_crs: str | None = None) -> None:
    """transformToModel: identity for type 1, a validated offset for type 2."""
    name = info.path.name
    if cs_type == '1':
        if info.transform is None or _close(info.transform, _IDENTITY):
            out.append(Finding(
                'OK', 'transform', name,
                'coordinate type 1: no transform between the file and the '
                'declared coordinate system'))
        else:
            out.append(Finding(
                'BLOCK', 'transform-not-identity', name,
                _then(f'{name} is a coordinate type 1 "Project output" '
                      'export, whose vertices should already be in the '
                      'declared coordinate system, yet it carries a '
                      'transformToModel that is not the identity. Something '
                      'was applied on top of the CRS - a rotation, scale or '
                      'move in the preset - and a reader that takes '
                      'coordinates from the file will misplace it.', redo)))
        return
    if cs_type != '2':
        return

    try:
        import numpy as np
        from pyproj.exceptions import ProjError
    except ImportError as exc:
        out.append(Finding(
            'BLOCK', 'shift-unverifiable', name,
            f'cannot check where the type 2 offset of {name} lands: {exc}. '
            'Install the dependencies (pip install numpy pyproj) and run the '
            'oracle again.'))
        return

    try:
        shift = read_shift(info)
    except _TransformRefused as exc:
        message = str(exc)
        if exc.code == 'transform-not-translation':
            rotation = None if echo is None else echo.attrs.get(
                'settingsRotation')
            scale = None if echo is None else echo.attrs.get('settingsScale')
            message += (f' The sidecar echoes settingsRotation="{rotation}" '
                        f'and settingsScale="{scale}". ')
            if rotation == '0 0 0' and scale == '1 1 1':
                message += (
                    'Neither explains the matrix, so this is a form of type '
                    f'2 sidecar not seen before: run the export-frame probe '
                    f'({PROBE}) and record what it writes in docs/log/FINDINGS.md.')
            else:
                message = _then(message.rstrip(), redo)
        elif echo is not None and 'settingsAnchor' in echo.attrs:
            message += (' For the probe: this sidecar echoes '
                        f'settingsAnchor="{echo.attrs["settingsAnchor"]}".')
        out.append(Finding('BLOCK', exc.code, name, message))
        return

    where = f'east {shift[0]:.3f}, north {shift[1]:.3f}, Z {shift[2]:.3f}'
    try:
        crs = info.crs
        bounds = cp._evidence_bounds(crs, nav_envelope)
        score = cp._score_as_global(np.asarray([shift], dtype='float64'),
                                    crs, bounds, nav_envelope)
        evidence = cp._evidence_name(crs, bounds, nav_envelope)
    except (cp.PlacementError, ProjError) as exc:
        out.append(Finding(
            'BLOCK', 'shift-unverifiable', name,
            f'{name} records an offset ({where}) that cannot be checked '
            f'against anything: {exc}'))
        return
    if score < cp._ACCEPT_FRACTION:
        miss = cp.diagnose_hemisphere([shift], crs, nav_envelope, dive_crs)
        if miss is not None:
            # No preset remedy: exporting again with the right preset under
            # the same CRS writes the same offset (FINDINGS 2026-10-02). The
            # finding says what to do for each cause it cannot rule out.
            out.append(Finding('BLOCK', HEMISPHERE_CODE, name, miss.refusal(
                f'The offset {name} records ({where})')))
            return
        out.append(Finding(
            'BLOCK', 'shift-outside-crs', name,
            _then(f'{name} records an offset of {where}, which is not '
                  f'inside {evidence}. The offset is read in the form the '
                  'export-frame probe observed (FINDINGS 2026-10-02), so '
                  'either the project coordinate system was not the CRS of '
                  'the dive when the model was exported, or the flight log '
                  'belongs to another dive.', redo)))
        return
    out.append(Finding(
        'OK', 'transform', name,
        f'translation-only transformToModel; offset {where} is inside '
        f'{evidence}'))


def _check_coordinates(out: list[Finding], info: cp.RSInfo, sidecar: Path,
                       fmt: str, cs_type: str | None,
                       nav_envelope: dict | None, redo: str,
                       dive_crs: str | None = None) -> None:
    """Where the coordinates of a type 1 file are, read from the file.

    Type 1 claims the file holds CRS coordinates, and the sidecar alone
    cannot show it: NA167 H2075's type 1 exports carry ``epsg:32653``, an
    identity matrix and a northing of -9,372,946 - the alignment is in zone
    53 SOUTH (FINDINGS 2026-10-02) - and the oracle passed them, LAS
    included, which is the format a point cloud goes to Nira in. So the
    bounding box of the model the sidecar describes is held to the CRS area
    of use and the padded nav envelope, by its eight corners, on
    ``cesium_placement``'s own acceptance test. A type 1 PLY is refused on
    its storage already (``ply-float32``) and is not read again here.
    """
    if cs_type != '1' or fmt == 'ply':
        return
    name = info.path.name
    model = sidecar.with_name(sidecar.stem)
    if not model.is_file():
        out.append(Finding(
            'BLOCK', 'coordinates-unverifiable', name,
            f'{name} is a coordinate type 1 export, whose coordinates are in '
            f'the file it describes - and {model.name} is not beside it, so '
            'nothing shows they are in the coordinate system it names. Keep '
            'the model and its sidecar together and verify the folder.'))
        return
    try:
        import numpy as np
        from pyproj.exceptions import ProjError
    except ImportError as exc:
        out.append(Finding(
            'BLOCK', 'coordinates-unverifiable', name,
            f'cannot check where the coordinates of {model.name} are: {exc}. '
            'Install the dependencies (pip install numpy pyproj) and run the '
            'oracle again.'))
        return
    try:
        low, high = model_bounds(model)
    except (OSError, ValueError) as exc:
        out.append(Finding(
            'BLOCK', 'coordinates-unverifiable', name,
            _then(f'cannot read the coordinates of {model.name}: {exc}. A '
                  'type 1 export is placed by the coordinates in its file, '
                  'so one that cannot be read cannot be shown to be in the '
                  'coordinate system its sidecar names.', redo)))
        return
    span = (f'east {low[0]:.3f}..{high[0]:.3f}, north {low[1]:.3f}..'
            f'{high[1]:.3f}, Z {low[2]:.3f}..{high[2]:.3f}')
    corners = np.array(list(itertools.product(*zip(low, high))),
                       dtype='float64')
    try:
        crs = info.crs
        bounds = cp._evidence_bounds(crs, nav_envelope)
        score = cp._score_as_global(corners, crs, bounds, nav_envelope)
        evidence = cp._evidence_name(crs, bounds, nav_envelope)
    except (cp.PlacementError, ProjError) as exc:
        out.append(Finding(
            'BLOCK', 'coordinates-unverifiable', name,
            f'the coordinates of {model.name} ({span}) cannot be checked '
            f'against anything: {exc}'))
        return
    if score >= cp._ACCEPT_FRACTION:
        out.append(Finding('OK', 'coordinates', name,
                           f'{model.name} spans {span}, inside {evidence}'))
        return
    miss = cp.diagnose_hemisphere(corners, crs, nav_envelope, dive_crs)
    if miss is not None:
        out.append(Finding('BLOCK', HEMISPHERE_CODE, name, miss.refusal(
            f'The coordinates of {model.name} ({span})')))
        return
    out.append(Finding(
        'BLOCK', 'coordinates-outside-crs', name,
        _then(f'{model.name} spans {span}, which is not inside {evidence}. '
              'A coordinate type 1 file holds the CRS coordinates as they '
              'will be read, so this one would be placed there: the project '
              'coordinate system was not the CRS of the dive when it was '
              'exported, or the flight log belongs to another dive.',
              redo)))


def _check_las_crs(out: list[Finding], info: cp.RSInfo, sidecar: Path,
                   cs_type: str | None,
                   model_patch: tuple[int, bytes] | None = None) -> None:
    """The coordinate system a LAS carries itself, against its sidecar's.

    A LAS reader takes the coordinate system from the file and never opens
    the sidecar, so a sidecar that says one thing over a LAS that says
    another passes every sidecar check and is placed by the LAS. The case
    that made this a check (review 2026-10-03): a relabelled sidecar over a
    LAS whose false northing still says 53 SOUTH verified with 0 BLOCK, 0
    WARN, and Nira would have put the cloud at 84.3 S. Any georeferenced
    type (1 or 2) is held to it; a LAS whose own coordinate system cannot
    be read is blocked too, since nothing then says where a reader puts it.
    """
    model = sidecar.with_name(sidecar.stem)
    if (model.suffix.lower() not in ('.las', '.laz')
            or cs_type not in GEOREFERENCED_TYPES or not model.is_file()
            or not (info.crs_name or info.crs_proj or info.crs_wkt)):
        return      # a missing model or label is blocked where it is read
    name = info.path.name
    redo = ('Re-export the point cloud into an empty folder with '
            f'{POINTCLOUD_PRESET}: RealityScan writes the coordinate system '
            'it exports in into the LAS itself.')
    try:
        from pyproj import CRS
        from pyproj.exceptions import CRSError
    except ImportError as exc:
        out.append(Finding(
            'BLOCK', 'las-crs-unverifiable', name,
            f'cannot read the coordinate system {model.name} carries: {exc}. '
            'Install the dependencies (pip install numpy pyproj) and run the '
            'oracle again.'))
        return
    try:
        own, described = las_georeferencing(model, model_patch)
    except (OSError, ValueError) as exc:
        out.append(Finding(
            'BLOCK', 'las-crs-unverifiable', name,
            f'{model.name} does not say, in a form this oracle reads, which '
            f'coordinate system its points are in: {exc}. A LAS reader takes '
            'the coordinate system from the file and never opens the '
            f'sidecar, so nothing shows it will place the cloud in the one '
            f'{name} names. ' + redo))
        return
    try:
        labelled = CRS.from_user_input(info.crs)
    except (cp.PlacementError, CRSError) as exc:
        out.append(Finding(
            'BLOCK', 'las-crs-unverifiable', name,
            f'the coordinate system {name} names cannot be built to compare '
            f'with {model.name}\'s: {exc}'))
        return
    label = info.crs_name or info.crs
    differences = projection_differences(own, labelled)
    if not differences:
        out.append(Finding(
            'OK', 'las-crs', name,
            f'{model.name} carries {described}, the coordinate system its '
            f'sidecar names ("{label}")'))
        return
    hemisphere = (len(differences) == 1
                  and differences[0].startswith('False northing')
                  and _one_hemisphere_apart(own, labelled))
    why = (' - the other hemisphere of the same UTM zone. If the folder was '
           'relabelled (remedy (A), FINDINGS 2026-10-03), the LAS was not '
           'relabelled with its sidecar: relabel the whole folder with '
           'modules.hemisphere_relabel (never by hand) or re-export it.'
           if hemisphere else '. ' + redo)
    out.append(Finding(
        'BLOCK', 'las-crs-mismatch', name,
        f'{model.name} carries {described}, and {name} names "{label}": '
        f'{"; ".join(differences)}. A LAS reader takes the coordinate system '
        'from the file and never opens the sidecar, so it would place this '
        f'cloud by the LAS{why}'))


def _one_hemisphere_apart(left, right) -> bool:
    """Whether two transverse Mercator systems are one zone's two
    hemispheres: false northings exactly 10,000,000 m apart."""
    def northing(crs):
        for param in crs.coordinate_operation.params:
            if param.code == '8807':
                return param.value * (param.unit_conversion_factor or 1.0)
        return None
    one, two = northing(left), northing(right)
    return (one is not None and two is not None
            and abs(abs(one - two) - cp.UTM_SOUTH_FALSE_NORTHING_M) < 1e-6)


def verify_export(sidecar: Path, preset: Path | None = None, *,
                  expect_type: str | None = None, crs: str | None = None,
                  nav_envelope: dict | None = None,
                  allow_local: bool = False,
                  remedy: str | None = None,
                  dive_crs: str | None = None,
                  rsinfo_text: str | None = None,
                  model_patch: tuple[int, bytes] | None = None
                  ) -> list[Finding]:
    """Compare one sidecar's echo with the preset that should have made it.

    Every check is a :class:`Finding`; a passing one is ``OK``, so the list
    says what WAS verified as well as what failed. The module docstring says
    which key-to-echo pairings are OBSERVED (a mismatch is ``BLOCK``) and
    which are ASSUMED (``WARN``, never ``BLOCK``).

    - the sidecar parses, and has a ``<ModelExport>`` echo at all;
    - the coordinate type on ``<Model>`` and on ``<ModelExport>`` agree, with
      the preset's ``MvsExportcoordinatesystemtype``, and with
      ``expect_type``. Type 3 is always ``BLOCK``; type 0 is ``BLOCK`` unless
      ``allow_local``; a type 1 PLY is ``BLOCK`` (float32 storage);
    - rotation, scale, move, by-parts, vertex normals, number format, tile
      type and the texture layers against the preset keys;
    - zero rotation and unit scale on a type 1 or 2 export, preset or not;
    - the CRS label is present, and is ``crs`` when that is given;
    - ``transformToModel`` is the identity for type 1 and, for type 2, the
      observed pure translation whose offset lies inside the CRS area of use
      and inside ``nav_envelope`` (as ``cesium_placement`` pads it) when
      given;
    - for type 1, the bounding box of the model file beside the sidecar
      (LAS header, OBJ ``v`` lines, FBX vertices) lies inside the same;
    - for a LAS (types 1 and 2), the coordinate system the file carries
      itself - the one a LAS reader places it by - is the sidecar's
      (``las-crs-mismatch``, ``las-crs-unverifiable``).

    Coordinates or an offset that miss the CRS but sit in the other
    hemisphere of its UTM zone are ``BLOCK`` with code
    :data:`HEMISPHERE_CODE`, never a re-export with the same CRS. Which
    mistake it is - the alignment georeferenced in the other hemisphere
    (the owner's two remedies) or the export pinned to the other twin of
    the zone (export again under the twin) - is said only on evidence:
    ``dive_crs``, the zone tag of the dive's flight log, or a position no
    dive could have; otherwise the message names both, the cheap check
    first (``cesium_placement.diagnose_hemisphere``). ``crs`` is no such
    evidence, being what the export was pinned to.

    Without ``preset`` only the checks that need no preset run, and the list
    says so with a ``WARN``.

    ``remedy`` replaces the oracle's own "re-export with this preset"
    sentence in every message that carries one, for a caller whose preset is
    not the oracle's. ``''`` leaves the cause alone, for a caller that states
    its remedy once, after all the findings.

    ``rsinfo_text`` is judged as the content of ``sidecar`` instead of what
    is on disk, everything else (the model beside it) still read from disk:
    ``modules.hemisphere_relabel`` has the relabelled text judged BEFORE it
    writes it, so a relabel the oracle would refuse changes nothing.
    ``model_patch`` = (offset, bytes) is laid over the model file when its
    own coordinate system is read: the relabel's LAS false northing, judged
    with the relabelled sidecar text before either is written.

    Raises :class:`ExportOracleError` for input the oracle cannot give a
    verdict on: a sidecar path that is not a file, a preset that is missing
    or unparseable, an ``expect_type`` that is not a coordinate type.
    """
    sidecar = Path(sidecar)
    if not sidecar.is_file():
        raise ExportOracleError(
            f'{sidecar} is not a file, so there is no sidecar to verify. '
            'RealityScan writes <model>.<ext>.rsInfo beside the model when '
            'the preset sets MvsMeshExportInfoFile=true.')
    if expect_type is not None and expect_type not in cp.COORDINATE_TYPES:
        raise ExportOracleError(
            f'expect_type "{expect_type}" is not a coordinate type; choose '
            f'one of {sorted(cp.COORDINATE_TYPES)}.')
    wanted = read_preset(Path(preset)) if preset is not None else None

    try:
        info = cp.parse_rsinfo(sidecar, rsinfo_text)
        echo = _read_echo(sidecar, rsinfo_text)
    except (cp.PlacementError, ExportOracleError) as exc:
        return [Finding(
            'BLOCK', 'sidecar-unreadable', sidecar.name,
            f'{str(exc).rstrip(".")}. Nothing in it can be trusted as a '
            'record of the export. '
            'Re-export to get a sidecar RealityScan wrote '
            '(MvsMeshExportInfoFile=true).')]

    out: list[Finding] = []
    fmt = _model_format(sidecar, echo)
    redo = _remedy(fmt) if remedy is None else remedy
    cs_type = _check_type(out, info, echo, wanted, expect_type, allow_local,
                          fmt, remedy)
    _check_crs(out, info, crs, cs_type, allow_local)
    if echo is None:
        out.append(Finding(
            'BLOCK', 'echo-missing', sidecar.name,
            f'{sidecar.name} has no <ModelExport> tag. That tag is '
            "RealityScan's own record of the settings an export used, and "
            'the only proof that a preset was applied; without it nothing '
            'about the export can be verified. Re-export with '
            'MvsMeshExportInfoFile=true and do not edit the sidecar.'))
    else:
        if wanted is not None:
            _check_settings(out, echo, wanted, fmt)
        _check_layers(out, echo, wanted, fmt)
        _check_frame_settings(out, echo, cs_type, redo)
    if wanted is None:
        out.append(Finding(
            'WARN', 'preset-not-compared', sidecar.name,
            'no preset was given, so the echo was checked for its frame and '
            'not against what the export was asked to do. Pass the params '
            'XML the export was run with (--preset).'))
    _check_transform(out, info, echo, cs_type, nav_envelope, redo, dive_crs)
    _check_coordinates(out, info, sidecar, fmt, cs_type, nav_envelope, redo,
                       dive_crs)
    _check_las_crs(out, info, sidecar, cs_type, model_patch)
    return out


# --------------------------------------------------------------------------
# What is on disk: models, sidecars, materials
# --------------------------------------------------------------------------

def export_files(directory: Path) -> list[Path]:
    """Every file under an export directory, sorted; staging folders are
    skipped."""
    files = []
    for path in sorted(directory.rglob('*')):
        if not path.is_file():
            continue
        if STAGING_DIRS & set(path.relative_to(directory).parts[:-1]):
            continue
        files.append(path)
    return files


def _whole_model(part: Path) -> Path | None:
    """``<stem>.<ext>`` for a by-parts file ``<stem>_NNNNNNN.<ext>``."""
    match = PART_RE.match(part.stem)
    if match is None:
        return None
    return part.with_name(match.group('stem') + part.suffix)


def find_sidecar(model: Path) -> Path | None:
    """The sidecar of a model file: ``<model>.<ext>.rsInfo`` (or the legacy
    ``.rcInfo``) beside it, and nothing else.

    A by-parts file is no exception. RealityScan 2.2 writes one sidecar PER
    PART (probe 2026-10-02: 11 of 11 OBJ parts, 11 of 11 FBX parts, 5 of 5
    under the owner's GUI preset, each ``<stem>_NNNNNNN.<ext>.rsInfo``), and
    no set-level ``<stem>.<ext>.rsInfo`` in any case. The fallback to one
    was kept while nothing had been inspected; the only record that reads
    like one, the H2024 layout sketch in docs/rs-reference/10 sec. 13.4
    (2026-07-29), names no part file at all, and that export is not on this
    machine. A ``<stem>.<ext>.rsInfo`` beside parts is therefore some other
    export's - NA168 H2080's folder held ``<stem>.obj`` beside nine parts,
    and the parts passed as verified on the whole model's sidecar (review
    2026-10-02) - and a part without its own sidecar is unverified.
    """
    return cp.find_rsinfo(model)


@dataclass(frozen=True)
class ObjCensus:
    """What one OBJ holds and names, from a single pass over the file."""

    faces: int
    mtllibs: tuple[Path, ...]
    materials: tuple[str, ...]
    # "M" of the "# N vertices, M faces" header comment; None without one.
    declared_faces: int | None = None


def _named_file(parent: Path, rest: str) -> Path:
    """The file a ``mtllib`` / ``map_*`` statement names.

    The whole remainder of the line when that is a file (a name may hold
    spaces); otherwise its last token, which skips options such as
    ``-bm 1.0`` in front of the name.
    """
    whole = parent / rest
    if whole.is_file() or ' ' not in rest:
        return whole
    return parent / rest.split()[-1]


_OBJ_DECLARED = re.compile(rb'#\s*\d+\s+vertices,\s*(\d+)\s+faces')


def obj_census(obj: Path) -> ObjCensus:
    """Count the ``f`` lines of an OBJ and collect what it references.

    Streamed in binary: a deliverable OBJ is hundreds of MB (540 MB for
    NA167 H2075_048) and the cap it is counted for, 200 M faces, is far past
    what fits in memory as text.

    ``declared_faces`` is what RealityScan's own header comment says the
    file holds, so that a write cut short can be told from a complete one.
    """
    faces = 0
    declared = None
    libraries: dict[Path, None] = {}
    materials: dict[str, None] = {}
    with obj.open('rb') as handle:
        for line in handle:
            head = line[:2]
            if head == b'f ':
                faces += 1
            elif head[:1] == b'#':
                if declared is None:
                    match = _OBJ_DECLARED.match(line)
                    if match:
                        declared = int(match.group(1))
            elif head == b'us' and line.startswith(b'usemtl'):
                materials.setdefault(
                    line[6:].strip().decode('utf-8', errors='replace'))
            elif head == b'mt' and line.startswith(b'mtllib'):
                rest = line[6:].strip().decode('utf-8', errors='replace')
                if rest:
                    libraries.setdefault(_named_file(obj.parent, rest))
    return ObjCensus(faces, tuple(libraries), tuple(materials), declared)


_MTL_TEXTURE_STATEMENTS = frozenset({'bump', 'disp', 'decal', 'norm', 'refl'})


def mtl_textures(mtl: Path) -> dict[str, dict[str, Path]]:
    """``{material: {statement: texture path}}`` for one ``.mtl``.

    Statements are lower-cased (``map_kd``, ``map_bump``). A path is returned
    whether or not the file exists; the caller decides what a missing texture
    means.
    """
    materials: dict[str, dict[str, Path]] = {}
    current = materials.setdefault('', {})
    with mtl.open('r', encoding='utf-8', errors='replace') as handle:
        for line in handle:
            tokens = line.strip().split(None, 1)
            if len(tokens) < 2:
                continue
            statement = tokens[0].lower()
            if statement == 'newmtl':
                current = materials.setdefault(tokens[1].strip(), {})
            elif (statement.startswith('map_')
                  or statement in _MTL_TEXTURE_STATEMENTS):
                current[statement] = _named_file(mtl.parent,
                                                 tokens[1].strip())
    if not materials['']:
        del materials['']
    return materials


def las_point_count(las: Path) -> int:
    """The number of points a LAS or LAZ file's header says it holds.

    Read from the public header block (ASPRS LAS 1.0 to 1.4), and checked
    against a LAS RealityScan wrote: NA167_H2075_048.las is version 1.2 with
    a 227-byte header and point format 2 at 26 bytes a record, declares
    9,564,104 points, and is 227 + 9,564,104 x 26 = 248,666,931 bytes long.

    Raises ``ValueError`` when the file does not start with a LAS header, or
    is shorter than the points its header promises (uncompressed only: a LAZ
    stores its records compressed, so its size proves nothing).
    """
    size = las.stat().st_size
    with las.open('rb') as handle:
        head = handle.read(375)
    if len(head) < 227 or head[:4] != b'LASF':
        raise ValueError('it does not start with a LAS public header block '
                         '("LASF" and at least 227 bytes)')
    offset = struct.unpack('<I', head[96:100])[0]
    point_format = head[104]
    record = struct.unpack('<H', head[105:107])[0]
    count = struct.unpack('<I', head[107:111])[0]
    # LAS 1.4 leaves the 32-bit count at zero for the point formats it added
    # and past 4 G points; the count is then the 64-bit field at byte 247.
    if count == 0 and head[25] >= 4 and len(head) >= 255:
        count = struct.unpack('<Q', head[247:255])[0]
    # Bit 7 of the point format is how LASzip marks compressed records.
    if not point_format & 0x80 and size < offset + count * record:
        raise ValueError(
            f'its header promises {count:,} points of {record} bytes from '
            f'byte {offset}, which takes {offset + count * record:,} bytes, '
            f'and the file is {size:,} bytes long')
    return count


def las_bounds(las: Path) -> tuple[tuple, tuple]:
    """``(low, high)`` (x, y, z) of a LAS or LAZ file, from its header.

    Bytes 179-226 of every LAS 1.x public header hold max X, min X, max Y,
    min Y, max Z, min Z as doubles. Checked against the probe's
    a_las_t1_r0/NA167_H2075_048.las: X 383674.0227..383679.2542, the extent
    of its records. The probe also found a header that disagrees with its
    records, by up to 0.09 m (a rotated export) - nothing, for the question
    of where on Earth the cloud is. Raises ``ValueError`` for a file that is
    not a LAS or whose header holds no finite bounds.
    """
    import math

    with las.open('rb') as handle:
        head = handle.read(227)
    if len(head) < 227 or head[:4] != b'LASF':
        raise ValueError('it does not start with a LAS public header block '
                         '("LASF" and at least 227 bytes)')
    high_x, low_x, high_y, low_y, high_z, low_z = struct.unpack(
        '<6d', head[179:227])
    low, high = (low_x, low_y, low_z), (high_x, high_y, high_z)
    if not all(math.isfinite(value) for value in low + high):
        raise ValueError(f'its header bounds are not finite ({low}..{high})')
    return low, high


# A LAS carries a coordinate system of its OWN, in its LASF_Projection
# records, and a LAS reader places the points by it and never opens the
# sidecar (POINTCLOUD_PRESET above). The relabel of remedy (A) (FINDINGS
# 2026-10-03 [NA167 H2075]) edits the sidecar's labels AND the LAS false
# northing; a sidecar relabelled without its LAS read 0 BLOCK here while
# Nira would have put the cloud at 84.3 S (review 2026-10-03). So the LAS's
# own coordinate system is held to the sidecar's (_check_las_crs).
_LAS_PROJECTION_USER = b'LASF_Projection'
_LAS_GEO_DIRECTORY = 34735
_LAS_GEO_DOUBLES = 34736
_LAS_OGC_WKT = 2112
# The header and VLRs of a RealityScan LAS end at byte 463 + 8; anything past
# this before the first point is not a header this oracle should load whole.
_LAS_MAX_HEADER_BYTES = 16 * 1024 * 1024
# GeoTIFF key ids (GeoTIFF 1.0 sec. 6.2) of what a LAS RealityScan 2.2 wrote
# holds (relabel proof 2026-10-03, probe a_las_t1_r0): a user-defined
# transverse Mercator on WGS 84 in metres, or - the general case - an EPSG
# projected code.
_GT_MODEL_TYPE = 1024
_GEOGRAPHIC_TYPE = 2048
_GEOG_ANGULAR_UNITS = 2054
_PROJECTED_CS_TYPE = 3072
_PROJ_COORD_TRANS = 3075
_PROJ_LINEAR_UNITS = 3076
_TM_PARAMETER_KEYS = {
    'latitude_natural_origin': 3081, 'longitude_natural_origin': 3080,
    'false_easting': 3082, 'false_northing': 3083,
    'scale_factor_natural_origin': 3092}
_USER_DEFINED_KEY = 32767


def _las_header_and_vlrs(las: Path, patch: tuple[int, bytes] | None
                         ) -> tuple[bytes, dict[int, bytes]]:
    """(public header, {record id: data}) of the LASF_Projection VLRs.

    ``patch`` = (offset, bytes) is laid over the file first: the relabel
    judges the LAS as it WILL be, before it writes the 8 bytes."""
    with las.open('rb') as handle:
        head = handle.read(375)
        if len(head) < 227 or head[:4] != b'LASF':
            raise ValueError('it does not start with a LAS public header '
                             'block ("LASF" and at least 227 bytes)')
        header_size = struct.unpack('<H', head[94:96])[0]
        first_point = struct.unpack('<I', head[96:100])[0]
        if not 227 <= header_size <= first_point <= _LAS_MAX_HEADER_BYTES:
            raise ValueError(
                f'its header says {header_size} header bytes and points from '
                f'byte {first_point}, which is not a LAS header this oracle '
                'reads')
        handle.seek(0)
        data = bytearray(handle.read(first_point))
    if patch is not None:
        offset, replacement = patch
        if not 0 <= offset <= len(data) - len(replacement):
            raise ValueError(f'the bytes to judge it with (at {offset}) lie '
                             'outside its header and VLRs')
        data[offset:offset + len(replacement)] = replacement
    count = struct.unpack('<I', data[100:104])[0]
    records: dict[int, bytes] = {}
    at = header_size
    for _ in range(count):
        if at + 54 > len(data):
            raise ValueError(f'its {count} VLRs run past the first point')
        _, user, record, length, _ = struct.unpack('<H16sHH32s',
                                                   data[at:at + 54])
        body = bytes(data[at + 54:at + 54 + length])
        if len(body) != length:
            raise ValueError('a VLR runs past the first point')
        if user.rstrip(b'\x00') == _LAS_PROJECTION_USER:
            if record in records:
                raise ValueError(f'it repeats LASF_Projection record {record}')
            records[record] = body
        at += 54 + length
    return bytes(data[:header_size]), records


def las_georeferencing(las: Path, patch: tuple[int, bytes] | None = None):
    """``(pyproj CRS, description)``: the coordinate system a LAS reader
    places this file's points in, from the file's own records.

    Read as a reader reads it: a LAS 1.4 whose global encoding sets the WKT
    bit, from its OGC coordinate system WKT (record 2112); any other, from
    its GeoTIFF GeoKeyDirectory (34735) and GeoDoubleParams (34736) - an
    EPSG ProjectedCSTypeGeoKey, or a user-defined transverse Mercator
    (ProjCoordTrans 1) on an EPSG geographic CRS in metres and degrees,
    which is what RealityScan 2.2 writes (relabel proof 2026-10-03: CM
    135.0, latitude of origin 0, false easting 500000, scale 0.9996, false
    northing 10000000 under 53S and 0 under 53N, on 4326). Citations
    (34737) are not read: no reader places points by them.

    ``patch`` = (offset, bytes) is laid over the file before it is read.
    Raises ``ValueError`` naming what is missing or not understood: a LAS
    whose coordinate system this oracle cannot read is never passed as
    being in the one its sidecar names.
    """
    from pyproj import CRS
    from pyproj.crs import ProjectedCRS
    from pyproj.crs.coordinate_operation import TransverseMercatorConversion
    from pyproj.exceptions import CRSError

    head, records = _las_header_and_vlrs(Path(las), patch)
    minor = head[25]
    encoding = struct.unpack('<H', head[6:8])[0]
    try:
        if minor >= 4 and encoding & 0x10:
            if _LAS_OGC_WKT not in records:
                raise ValueError(
                    'its global encoding says its coordinate system is WKT, '
                    'and no OGC WKT record (2112) is among its VLRs (an '
                    'extended VLR is not read here)')
            text = records[_LAS_OGC_WKT].split(b'\x00')[0].decode('utf-8')
            crs = CRS.from_wkt(text)
            return crs, f'the WKT coordinate system "{crs.name}"'
        if _LAS_GEO_DIRECTORY not in records:
            raise ValueError(
                'it carries no GeoKeyDirectory (LASF_Projection 34735), so it '
                'names no coordinate system and a reader cannot place it')
        raw = records[_LAS_GEO_DIRECTORY]
        shorts = struct.unpack(f'<{len(raw) // 2}H', raw[:len(raw) // 2 * 2])
        if (len(shorts) < 4 or shorts[0] != 1
                or len(shorts) < 4 + 4 * shorts[3]):
            raise ValueError('its GeoKeyDirectory is not GeoTIFF key '
                             'directory version 1')
        doubles_raw = records.get(_LAS_GEO_DOUBLES, b'')
        doubles = struct.unpack(f'<{len(doubles_raw) // 8}d',
                                doubles_raw[:len(doubles_raw) // 8 * 8])
        keys = {}
        for index in range(shorts[3]):
            key, where, count, value = shorts[4 + 4 * index:8 + 4 * index]
            if key in keys:
                raise ValueError(f'GeoKey {key} is given twice')
            keys[key] = (where, count, value)

        def short(key: int) -> int | None:
            if key not in keys:
                return None
            where, count, value = keys[key]
            if where != 0 or count != 1:
                raise ValueError(f'GeoKey {key} is not a plain short value')
            return value

        def double(key: int) -> float:
            if key not in keys:
                raise ValueError(f'GeoKey {key} (a transverse Mercator '
                                 'parameter) is missing')
            where, count, index = keys[key]
            if where != _LAS_GEO_DOUBLES or count != 1 \
                    or index >= len(doubles):
                raise ValueError(f'GeoKey {key} does not point at one '
                                 'GeoDoubleParams value')
            return doubles[index]

        model = short(_GT_MODEL_TYPE)
        if model == 2:
            code = short(_GEOGRAPHIC_TYPE)
            if not code or code == _USER_DEFINED_KEY:
                raise ValueError('it is geographic with no EPSG '
                                 'GeographicTypeGeoKey (2048)')
            return CRS.from_epsg(code), f'EPSG:{code} (geographic)'
        if model not in (None, 1):
            raise ValueError(f'its GTModelTypeGeoKey is {model}, neither '
                             'projected (1) nor geographic (2)')
        projected = short(_PROJECTED_CS_TYPE)
        if projected is None:
            raise ValueError('it has no ProjectedCSTypeGeoKey (3072)')
        if projected != _USER_DEFINED_KEY:
            return CRS.from_epsg(projected), f'EPSG:{projected}'
        if short(_PROJ_COORD_TRANS) != 1:
            raise ValueError(
                'its user-defined projection is not a transverse Mercator '
                f'(ProjCoordTransGeoKey {short(_PROJ_COORD_TRANS)}), the only '
                'one RealityScan was seen to write')
        geographic = short(_GEOGRAPHIC_TYPE)
        if not geographic or geographic == _USER_DEFINED_KEY:
            raise ValueError('its transverse Mercator names no EPSG '
                             'GeographicTypeGeoKey (2048)')
        if short(_PROJ_LINEAR_UNITS) != 9001:
            raise ValueError(
                f'its ProjLinearUnitsGeoKey is {short(_PROJ_LINEAR_UNITS)}, '
                'not 9001 (metre)')
        if short(_GEOG_ANGULAR_UNITS) not in (None, 9102):
            raise ValueError(
                f'its GeogAngularUnitsGeoKey is {short(_GEOG_ANGULAR_UNITS)}, '
                'not 9102 (degree)')
        values = {name: double(key)
                  for name, key in _TM_PARAMETER_KEYS.items()}
        crs = ProjectedCRS(
            conversion=TransverseMercatorConversion(**values),
            geodetic_crs=CRS.from_epsg(geographic))
        return crs, (
            'a user-defined transverse Mercator (central meridian '
            f'{values["longitude_natural_origin"]!r}, false northing '
            f'{values["false_northing"]!r}) on EPSG:{geographic}')
    except (CRSError, UnicodeDecodeError) as exc:
        raise ValueError(f'its coordinate system cannot be built: {exc}') \
            from exc


def projection_differences(left, right) -> list[str]:
    """What tells two pyproj coordinate systems apart, for placing points:
    ``[]`` when a point has the same coordinates under both.

    Compared by value, never by name ("unknown" for a LAS's user-defined
    transverse Mercator, "WGS 84 / UTM zone 53N" for EPSG:32653): the
    projection method, each of its parameters in SI units, the ellipsoid
    and the linear unit. Two coordinate systems that are not both projected
    fall back to pyproj's own equivalence test."""
    if not (left.is_projected and right.is_projected):
        return [] if left.equals(right, ignore_axis_order=True) else [
            f'"{left.name}" is not "{right.name}"']
    found = []
    one, two = left.coordinate_operation, right.coordinate_operation
    if one is None or two is None:
        return ['a projection without a conversion cannot be compared']
    if (one.method_code or one.method_name) != (two.method_code
                                                 or two.method_name):
        return [f'projection {one.method_name} is not {two.method_name}']

    def si(operation):
        return {param.code or param.name:
                (param.name, param.value * (param.unit_conversion_factor
                                            or 1.0))
                for param in operation.params}

    first, second = si(one), si(two)
    for code in sorted(set(first) | set(second)):
        if code not in first or code not in second:
            name = (first.get(code) or second.get(code))[0]
            found.append(f'{name} is given in one and not the other')
            continue
        name, value = first[code]
        other = second[code][1]
        if abs(value - other) > 1e-9 * max(1.0, abs(value), abs(other)):
            found.append(f'{name} {first[code][1]!r} vs {other!r}')
    ellipsoids = (left.ellipsoid, right.ellipsoid)
    if None in ellipsoids or abs(ellipsoids[0].semi_major_metre
                                 - ellipsoids[1].semi_major_metre) > 1e-3 \
            or abs(ellipsoids[0].inverse_flattening
                   - ellipsoids[1].inverse_flattening) > 1e-6:
        found.append('the ellipsoids differ')
    units = [axis.unit_conversion_factor for axis in left.axis_info[:2]] + \
        [axis.unit_conversion_factor for axis in right.axis_info[:2]]
    if len(set(units)) != 1:
        found.append('the linear units differ')
    return found


def obj_vertex_bounds(obj: Path) -> tuple[tuple, tuple]:
    """``(low, high)`` (x, y, z) over the ``v`` lines of an OBJ, streamed.

    Called only where the vertices ARE the claim - a coordinate type 1 OBJ -
    since a deliverable OBJ runs to hundreds of MB (1.7 s for the probe's
    258 MB a_obj_t1_r0). Only the first three numbers of a line count; a
    vertex colour may follow them. Raises ``ValueError`` for an OBJ with no
    ``v`` line or one that is not three numbers.
    """
    import numpy as np

    low = high = None
    rows: list = []

    def fold() -> None:
        nonlocal low, high
        block = np.array(rows, dtype='float64')
        rows.clear()
        piece_low, piece_high = block.min(axis=0), block.max(axis=0)
        low = piece_low if low is None else np.minimum(low, piece_low)
        high = piece_high if high is None else np.maximum(high, piece_high)

    with obj.open('rb') as handle:
        for line in handle:
            if line[:2] == b'v ':
                values = line.split()[1:4]
                if len(values) != 3:
                    raise ValueError(f'a vertex line is not three numbers: '
                                     f'{line[:80]!r}')
                rows.append(values)
                if len(rows) >= 1 << 18:
                    fold()
    if rows:
        fold()
    if low is None:
        raise ValueError('it holds no "v" line')
    if not (np.isfinite(low).all() and np.isfinite(high).all()):
        raise ValueError('a vertex is not a finite number')
    return tuple(float(v) for v in low), tuple(float(v) for v in high)


def model_bounds(model: Path) -> tuple[tuple, tuple]:
    """``(low, high)`` of the coordinates a model file holds, as written:
    LAS/LAZ from the header, OBJ from its ``v`` lines, FBX from its
    Geometry vertices (:func:`fbx_vertex_bounds` - for a RealityScan FBX the
    CRS easting, northing and Z, the axes before its Y-up PreRotation).
    Raises ``ValueError`` for any other format, and for a file it cannot
    read: a coordinate that is not read is never reported as zero."""
    extension = model.suffix.lower()
    if extension in ('.las', '.laz'):
        return las_bounds(model)
    if extension == '.obj':
        return obj_vertex_bounds(model)
    if extension == '.fbx':
        low, high, count = fbx_vertex_bounds(model)
        if not count:
            raise ValueError('it holds no Geometry vertices')
        return low, high
    raise ValueError(f'this oracle does not read the coordinates of a '
                     f'{extension or "suffix-less"} file; export the point '
                     'cloud as LAS or the mesh as OBJ or FBX')


_FBX_MAGIC = b'Kaydara FBX Binary  \x00'
_FBX_CHUNK = 1 << 20
_HIGH_BYTES = bytes(range(128, 256))

# The node records fbx_census reads, by their path from the top level, and
# the ones it has to open to reach them. Every other record is skipped by
# its end offset without being read.
_FBX_OPENED = frozenset({(b'Objects',), (b'Objects', b'Geometry'),
                         (b'Objects', b'Texture')})
_FBX_POLYGONS = (b'Objects', b'Geometry', b'PolygonVertexIndex')
_FBX_MATERIAL = (b'Objects', b'Material')
_FBX_TEXTURE_FILES = frozenset({
    (b'Objects', b'Texture', b'RelativeFilename'),
    (b'Objects', b'Texture', b'FileName')})


@dataclass(frozen=True)
class FbxCensus:
    """What one binary FBX holds, from one pass over its node records."""

    faces: int | None     # None: the file holds no polygon index array
    materials: int
    textures: tuple[str, ...]


def _fbx_bytes(handle, stored: int, compressed: bool):
    """The contents of an FBX array property, inflated in bounded pieces."""
    inflate = zlib.decompressobj() if compressed else None
    while stored:
        piece = handle.read(min(stored, _FBX_CHUNK))
        if not piece:
            raise ValueError('the file ends inside an array')
        stored -= len(piece)
        if inflate is None:
            yield piece
            continue
        while piece:
            yield inflate.decompress(piece, _FBX_CHUNK)
            piece = inflate.unconsumed_tail
    if inflate is not None:
        yield inflate.flush()


def _fbx_polygons(handle, properties: int, count: int, limit: int) -> int:
    """The polygons of one ``PolygonVertexIndex`` array.

    The array lists the vertex indices of every polygon in turn and marks
    the LAST index of each by storing it negative (as ``-index - 1``), so
    the polygons are the negative entries. The array runs to 120 M values on
    a 40 M-triangle part, so only the sign byte of each value is looked at,
    piece by piece.
    """
    handle.seek(properties)
    head = handle.read(13)
    if count < 1 or len(head) != 13 or head[:1] != b'i':
        raise ValueError('PolygonVertexIndex is not an int32 array')
    length, encoding, stored = struct.unpack('<III', head[1:])
    if encoding not in (0, 1) or properties + 13 + stored > limit:
        raise ValueError('PolygonVertexIndex has an array header this '
                         'reader does not know')
    polygons = seen = 0
    for data in _fbx_bytes(handle, stored, bool(encoding)):
        signs = data[(3 - seen) % 4::4]
        polygons += len(signs) - len(signs.translate(None, _HIGH_BYTES))
        seen += len(data)
    if seen != 4 * length:
        raise ValueError(f'PolygonVertexIndex holds {seen} bytes where its '
                         f'header says {length} int32 values')
    return polygons


def _fbx_string(handle, properties: int, count: int, limit: int) -> str:
    """The first property of a record, which must be a string."""
    handle.seek(properties)
    head = handle.read(5)
    if count < 1 or len(head) != 5 or head[:1] != b'S':
        raise ValueError('a texture file name is not a string property')
    length = struct.unpack('<I', head[1:])[0]
    if properties + 5 + length > limit:
        raise ValueError('a texture file name runs past its record')
    return handle.read(length).decode('utf-8', errors='replace')


def _fbx_walk(handle, at: int, limit: int, wide: bool, path: tuple,
              tally: dict) -> None:
    """Read the sibling records from ``at`` up to ``limit``.

    A record is ``end offset, property count, property bytes, name length,
    name``, then its properties, then its children; the three numbers are 32
    bits wide before FBX 7500 and 64 after. A list of records ends with one
    whose end offset is zero. Every offset is checked against the record
    that contains it, so a truncated file raises instead of being counted
    short.
    """
    layout, width = ('<QQQB', 25) if wide else ('<IIIB', 13)
    while at < limit:
        handle.seek(at)
        head = handle.read(width)
        if len(head) != width:
            raise ValueError('the file ends inside a node record')
        end, count, property_bytes, name_length = struct.unpack(layout, head)
        if end == 0:
            return
        name = handle.read(name_length)
        properties = at + width + name_length
        children = properties + property_bytes
        if len(name) != name_length or not children <= end <= limit:
            raise ValueError(f'the node record at byte {at} runs past the '
                             'record that contains it')
        here = path + (name,)
        if here == _FBX_MATERIAL:
            tally['materials'] += 1
        elif here == _FBX_POLYGONS:
            tally['faces'] = (tally['faces'] or 0) + _fbx_polygons(
                handle, properties, count, children)
        elif here in _FBX_TEXTURE_FILES:
            named = _fbx_string(handle, properties, count, children)
            leaf = re.split(r'[\\/]', named)[-1]
            if leaf:
                tally['textures'].setdefault(leaf.lower(), leaf)
        if here in _FBX_OPENED:
            _fbx_walk(handle, children, end, wide, here, tally)
        at = end
    if not path:
        raise ValueError('the file ends without the record that closes its '
                         'top-level list')


def fbx_census(fbx: Path) -> FbxCensus:
    """Count the polygons, materials and texture files of a binary FBX.

    This reads what the FBX container itself defines and nothing
    RealityScan specific - the ``PolygonVertexIndex`` array of every
    ``Geometry`` object (:func:`_fbx_polygons`), the ``Material`` objects,
    and the ``RelativeFilename`` / ``FileName`` of every ``Texture`` object,
    by file name. RealityScan writes triangles, so polygons are faces.
    Checked against the probe's a_fbx_t2_r0 (2026-10-02): 3,480,635
    polygons, the face count of the OBJ of the same model, 7 materials for
    its 7 colour pages, 14 texture files (colour and normal).

    ``faces`` is None, not zero, when no polygon array was found: a layout
    this reader does not know must not be reported as an empty mesh. Raises
    ``ValueError`` for a file that is not a binary FBX (an ASCII one is not
    read) or whose records do not add up - truncated, or damaged.
    """
    size = fbx.stat().st_size
    tally: dict = {'faces': None, 'materials': 0, 'textures': {}}
    with fbx.open('rb') as handle:
        head = handle.read(27)
        if len(head) != 27 or not head.startswith(_FBX_MAGIC):
            raise ValueError('it does not start with the binary FBX header '
                             '(an ASCII FBX is not read)')
        wide = struct.unpack('<I', head[23:])[0] >= 7500
        try:
            _fbx_walk(handle, 27, size, wide, (), tally)
        except zlib.error as exc:
            raise ValueError('its polygon index array does not decompress: '
                             f'{exc}') from exc
    return FbxCensus(tally['faces'], tally['materials'],
                     tuple(sorted(tally['textures'].values())))


# Where an FBX keeps the things that decide where its geometry ends up. The
# Vertices arrays are in each Geometry's OWN space: a Model that instances
# the geometry may carry a translation, rotation and scale of its own, and
# GlobalSettings say which axis is up and what one unit is. An exporter that
# moves a mesh (a Shifted project output, a "Unreal" preset) can put the move
# in any of the three, so the probe needs all three, as written.
_FBX_VERTICES = (b'Objects', b'Geometry', b'Vertices')
_FBX_PLACEMENT_OPENED = frozenset({
    (b'Objects',), (b'Objects', b'Geometry'), (b'Objects', b'Model'),
    (b'Objects', b'Model', b'Properties70'), (b'GlobalSettings',),
    (b'GlobalSettings', b'Properties70')})
_FBX_MODEL = (b'Objects', b'Model')
_FBX_MODEL_PROPERTY = (b'Objects', b'Model', b'Properties70', b'P')
_FBX_GLOBAL_PROPERTY = (b'GlobalSettings', b'Properties70', b'P')
_FBX_SCALARS = {b'Y': '<h', b'C': '<?', b'I': '<i', b'F': '<f', b'D': '<d',
                b'L': '<q'}
_FBX_ARRAYS = frozenset(b'fdlib')
_FBX_PLACEMENT_KEYS = frozenset({
    'Lcl Translation', 'Lcl Rotation', 'Lcl Scaling', 'GeometricTranslation',
    'GeometricRotation', 'GeometricScaling', 'PreRotation', 'PostRotation',
    'RotationOffset', 'ScalingOffset', 'RotationPivot', 'ScalingPivot'})


def _fbx_properties(handle, properties: int, count: int, limit: int) -> list:
    """Every property of one record, in order: scalars as numbers, strings
    as text, arrays as None (skipped by their stored length, not read)."""
    handle.seek(properties)
    out: list = []
    for _ in range(count):
        code = handle.read(1)
        if code in _FBX_SCALARS:
            layout = _FBX_SCALARS[code]
            raw = handle.read(struct.calcsize(layout))
            if len(raw) != struct.calcsize(layout):
                raise ValueError('the file ends inside a property')
            out.append(struct.unpack(layout, raw)[0])
        elif code in (b'S', b'R'):
            raw = handle.read(4)
            if len(raw) != 4:
                raise ValueError('the file ends inside a property')
            length = struct.unpack('<I', raw)[0]
            if handle.tell() + length > limit:
                raise ValueError('a string property runs past its record')
            text = handle.read(length)
            out.append(text.decode('utf-8', errors='replace')
                       if code == b'S' else None)
        elif code and code[0] in _FBX_ARRAYS:
            raw = handle.read(12)
            if len(raw) != 12:
                raise ValueError('the file ends inside an array header')
            stored = struct.unpack('<III', raw)[2]
            if handle.tell() + stored > limit:
                raise ValueError('an array property runs past its record')
            handle.seek(stored, 1)
            out.append(None)
        else:
            raise ValueError(f'unknown FBX property type {code!r}')
    if handle.tell() > limit:
        raise ValueError('the properties run past their record')
    return out


def _fbx_doubles(handle, properties: int, count: int, limit: int):
    """(low, high, vertices) of one ``Vertices`` array of float64 triples,
    streamed in bounded pieces."""
    import numpy as np

    handle.seek(properties)
    head = handle.read(13)
    if count < 1 or len(head) != 13 or head[:1] != b'd':
        raise ValueError('Vertices is not a float64 array')
    length, encoding, stored = struct.unpack('<III', head[1:])
    if encoding not in (0, 1) or properties + 13 + stored > limit:
        raise ValueError('Vertices has an array header this reader does not '
                         'know')
    if length % 3:
        raise ValueError(f'Vertices holds {length} values, not whole (x, y, '
                         'z) triples')
    low = high = None
    seen = 0
    carry = b''
    for data in _fbx_bytes(handle, stored, bool(encoding)):
        seen += len(data)
        data = carry + data
        whole = len(data) - len(data) % 24
        carry = data[whole:]
        if not whole:
            continue
        points = np.frombuffer(data[:whole], dtype='<f8').reshape(-1, 3)
        piece_low, piece_high = points.min(axis=0), points.max(axis=0)
        low = piece_low if low is None else np.minimum(low, piece_low)
        high = piece_high if high is None else np.maximum(high, piece_high)
    if seen != 8 * length or carry:
        raise ValueError(f'Vertices holds {seen} bytes where its header says '
                         f'{length} float64 values')
    return low, high, length // 3


def _fbx_visit(handle, at: int, limit: int, wide: bool, path: tuple,
               opened: frozenset, visit) -> None:
    """:func:`_fbx_walk` for any reader: ``visit(path, handle, properties,
    count, children)`` on every record, descending only into ``opened``."""
    layout, width = ('<QQQB', 25) if wide else ('<IIIB', 13)
    while at < limit:
        handle.seek(at)
        head = handle.read(width)
        if len(head) != width:
            raise ValueError('the file ends inside a node record')
        end, count, property_bytes, name_length = struct.unpack(layout, head)
        if end == 0:
            return
        name = handle.read(name_length)
        properties = at + width + name_length
        children = properties + property_bytes
        if len(name) != name_length or not children <= end <= limit:
            raise ValueError(f'the node record at byte {at} runs past the '
                             'record that contains it')
        here = path + (name,)
        visit(here, handle, properties, count, children)
        if here in opened:
            _fbx_visit(handle, children, end, wide, here, opened, visit)
        at = end
    if not path:
        raise ValueError('the file ends without the record that closes its '
                         'top-level list')


def _fbx_open(fbx: Path, opened: frozenset, visit) -> None:
    size = fbx.stat().st_size
    with fbx.open('rb') as handle:
        head = handle.read(27)
        if len(head) != 27 or not head.startswith(_FBX_MAGIC):
            raise ValueError('it does not start with the binary FBX header '
                             '(an ASCII FBX is not read)')
        wide = struct.unpack('<I', head[23:])[0] >= 7500
        try:
            _fbx_visit(handle, 27, size, wide, (), opened, visit)
        except zlib.error as exc:
            raise ValueError(f'an array does not decompress: {exc}') from exc


def fbx_vertex_bounds(fbx: Path) -> tuple:
    """``(low, high, count)`` over every ``Objects/Geometry/Vertices`` array
    of a binary FBX, as written - in each Geometry's own space, before any
    Model transform or GlobalSettings unit (see :func:`fbx_placement` for
    those). ``low``/``high`` are (x, y, z); count is the number of vertices.
    ``count`` 0 with ``low``/``high`` None when no geometry holds any.

    Like :func:`fbx_census` it reads what the FBX container defines, nothing
    RealityScan specific. On the probe's FBXs (2026-10-02) these are the
    exported easting, northing and Z, equal to the OBJ's ``v`` lines of the
    same export; the Y-up turn is a Model PreRotation, not in the vertices.
    Raises ValueError for a file it cannot read whole.
    """
    tally: dict = {'low': None, 'high': None, 'count': 0}

    def visit(here, handle, properties, count, children):
        if here != _FBX_VERTICES:
            return
        low, high, vertices = _fbx_doubles(handle, properties, count,
                                           children)
        if not vertices:
            return
        tally['count'] += vertices
        if tally['low'] is None:
            tally['low'], tally['high'] = low, high
        else:
            tally['low'] = [min(a, b) for a, b in zip(tally['low'], low)]
            tally['high'] = [max(a, b) for a, b in zip(tally['high'], high)]

    _fbx_open(fbx, _FBX_PLACEMENT_OPENED, visit)
    if not tally['count']:
        return None, None, 0
    return (tuple(float(v) for v in tally['low']),
            tuple(float(v) for v in tally['high']), tally['count'])


def fbx_placement(fbx: Path) -> dict:
    """What, besides the vertices, decides where an FBX's geometry lands:
    ``{'global': {setting: value}, 'models': [{'name', 'type', <transform
    property>: [x, y, z], ...}]}`` - the GlobalSettings axis and unit
    properties, and every Model's local transform properties, exactly as
    written. A property the file does not write is absent (the FBX default
    applies), never filled in here."""
    found: dict = {'global': {}, 'models': []}

    def visit(here, handle, properties, count, children):
        if here == _FBX_MODEL:
            values = _fbx_properties(handle, properties, count, children)
            names = [v for v in values if isinstance(v, str)]
            found['models'].append({
                'name': (names[0].split('\x00')[0] if names else ''),
                'type': names[1] if len(names) > 1 else ''})
        elif here in (_FBX_MODEL_PROPERTY, _FBX_GLOBAL_PROPERTY):
            values = _fbx_properties(handle, properties, count, children)
            if not values or not isinstance(values[0], str):
                return
            key, numbers = values[0], [v for v in values[4:]
                                       if isinstance(v, (int, float))]
            if here == _FBX_GLOBAL_PROPERTY:
                if numbers:
                    found['global'][key] = (numbers[0] if len(numbers) == 1
                                            else numbers)
            elif key in _FBX_PLACEMENT_KEYS and found['models']:
                found['models'][-1][key] = [float(v) for v in numbers]

    _fbx_open(fbx, _FBX_PLACEMENT_OPENED, visit)
    return found


# --------------------------------------------------------------------------
# Unreal / Nanite readiness
# --------------------------------------------------------------------------

def _obj_part(obj: Path, read) -> dict:
    census = read(obj)
    notes: list[str] = []
    defined: dict[str, dict[str, Path]] = {}
    complete = True
    for library in census.mtllibs:
        if library.is_file():
            defined.update(mtl_textures(library))
        else:
            complete = False
            notes.append(f'{library.name}, named by mtllib, is not beside '
                         'the OBJ: texture pages not counted')
    undefined = [name for name in census.materials if name not in defined]
    if complete and undefined:
        complete = False
        notes.append(f'usemtl names {len(undefined)} material(s) no .mtl '
                     f'defines ({undefined[:3]}): texture pages not counted')
    pages = {defined[name]['map_kd'].name for name in census.materials
             if name in defined and 'map_kd' in defined[name]}
    return {'format': 'obj', 'faces': census.faces,
            'materials': len(census.materials),
            'texture_pages': len(pages) if complete else None,
            'notes': notes}


def _fbx_part(fbx: Path) -> dict:
    """An FBX part, counted from what the file itself holds.

    The part used to be credited with every ``*_diffuse`` page written
    beside its SET, faces unread: three parts of 22 pages each were all
    reported over Nanite's 64 slots, and an 80 M-triangle part never met the
    face guideline (review 2026-10-02). FBX by parts is the Unreal profile,
    so the file is read (:func:`fbx_census`). Whatever the reader does not
    find is unknown, never zero, and a file it cannot read is unknown
    throughout: a guess here would be reported as a fact.
    """
    try:
        census = fbx_census(fbx)
    except ValueError as exc:
        return {'format': 'fbx', 'faces': None, 'materials': None,
                'texture_pages': None,
                'notes': [f'not read, so nothing is counted: {exc}. Import '
                          'the part into Unreal to count it']}
    notes = []
    if census.faces is None:
        notes.append('no Geometry/PolygonVertexIndex array found: faces not '
                     'counted')
    if not census.materials:
        notes.append('no Material object found: material slots not counted')
    if not census.textures:
        notes.append('no Texture object names a file: texture pages not '
                     'counted')
    return {'format': 'fbx', 'faces': census.faces,
            'materials': census.materials or None,
            'texture_pages': len(census.textures) or None, 'notes': notes}


def unreal_readiness(directory: Path) -> dict:
    """Faces and texture pages per geometry part, against Nanite's limits.

    Returns ``{'parts': [...], 'max_pages_per_part': int,
    'over_material_slots': [...], 'over_face_guideline': [...]}``, plus
    ``faces_unknown`` and ``slots_unknown``: the parts the two verdicts could
    NOT be reached for, which is not the same as passing them.

    Each part is ``{'file', 'format', 'faces', 'materials', 'texture_pages',
    'notes'}``. For an OBJ the faces are its ``f`` lines, the materials the
    distinct ``usemtl`` names, the pages the distinct ``map_Kd`` textures of
    those materials. For an FBX the faces are its polygons, the materials
    its ``Material`` objects, the pages the distinct files its ``Texture``
    objects name - colour and normal alike, so switch the normal layer off
    in the preset to have pages mean colour pages. One RealityScan texture
    page becomes one material slot in Unreal, so the slot count is the
    materials where known and the pages otherwise.
    """
    directory = Path(directory)
    if not directory.is_dir():
        raise ExportOracleError(f'{directory} is not a directory.')
    return _unreal_report(directory, export_files(directory), obj_census)


def _unreal_report(directory: Path, files: list[Path], census) -> dict:
    """:func:`unreal_readiness` over a listing already made; ``census`` is
    ``obj_census`` or a cache of it, so verify_dir reads each OBJ once."""
    parts: list[dict] = []
    for path in files:
        extension = path.suffix.lower()
        if extension not in UNREAL_PART_EXTENSIONS:
            continue
        part = (_obj_part(path, census) if extension == '.obj'
                else _fbx_part(path))
        parts.append({'file': str(path.relative_to(directory)), **part})

    over_slots, slots_unknown, over_faces, faces_unknown = [], [], [], []
    for part in parts:
        slots = (part['materials'] if part['materials'] is not None
                 else part['texture_pages'])
        if slots is None:
            slots_unknown.append(part['file'])
        elif slots > NANITE_MATERIAL_SLOTS:
            over_slots.append(part['file'])
        if part['faces'] is None:
            faces_unknown.append(part['file'])
        elif part['faces'] > UNREAL_PART_FACE_GUIDELINE:
            over_faces.append(part['file'])
    return {
        'parts': parts,
        'max_pages_per_part': max(
            (part['texture_pages'] for part in parts
             if part['texture_pages'] is not None), default=0),
        'over_material_slots': over_slots,
        'over_face_guideline': over_faces,
        'faces_unknown': faces_unknown,
        'slots_unknown': slots_unknown,
    }


# --------------------------------------------------------------------------
# A whole export directory
# --------------------------------------------------------------------------

def _content_findings(model: Path, census) -> list[Finding]:
    """A model file that holds nothing, or less than it says it holds.

    Existing is not enough. RealityScan exits 0 on an export that wrote
    nothing, and a zero-byte OBJ beside a clean sidecar came back as "1
    sidecar(s) verified, 0 BLOCK" from the gate that runs at the tail of
    every export (review 2026-10-02).
    """
    name = model.name
    redo = ('Export again, into a folder with room for it, and verify the '
            'result before anything is published.')
    if model.stat().st_size == 0:
        return [Finding(
            'BLOCK', 'model-empty', name,
            f'{name} is a zero-byte file. RealityScan exits 0 on an export '
            f'that wrote nothing; this is not a model. {redo}')]
    extension = model.suffix.lower()
    if extension == '.obj':
        counted = census(model)
        declared = counted.declared_faces
        if counted.faces == 0:
            return [Finding(
                'BLOCK', 'model-empty', name,
                f'{name} holds no faces (no "f" line). RealityScan exits 0 '
                f'on an export that wrote nothing useful. {redo}')]
        if declared is not None and declared != counted.faces:
            # A part states its OWN counts, as a whole OBJ does: 11 of 11
            # parts of the probe's d_obj_parts_t2, 90,263 to 4,546,975
            # faces (FINDINGS 2026-10-02). So a part is held to it too.
            return [Finding(
                'BLOCK', 'model-truncated', name,
                f'{name} holds {counted.faces:,} faces and its own header '
                f'comment says {declared:,}: the file was cut short while it '
                f'was written, or edited afterwards. {redo}')]
    elif extension in ('.las', '.laz'):
        try:
            points = las_point_count(model)
        except ValueError as exc:
            return [Finding(
                'BLOCK', 'model-truncated', name,
                f'{name} is not a complete point cloud: {exc}. {redo}')]
        if points == 0:
            return [Finding(
                'BLOCK', 'model-empty', name,
                f'the header of {name} declares zero points. RealityScan '
                f'exits 0 on an export that wrote nothing useful. {redo}')]
    return []


def _sidecar_model_findings(sidecar: Path, census) -> list[Finding]:
    """A sidecar must sit beside the model file it describes, and that file
    must hold something.

    RealityScan exits 0 having exported zero files; a sidecar on its own is
    what that leaves behind when an earlier export's info file is still in
    the folder. A sidecar describes ONE file, by parts or not (find_sidecar
    says why), so ``<stem>.<ext>.rsInfo`` beside parts and no ``<stem>.<ext>``
    describes nothing that is there.
    """
    model = sidecar.with_name(sidecar.stem)
    if model.is_file():
        return _content_findings(model, census)
    stem, extension = model.stem, model.suffix.lower()
    parts = sorted(
        sibling.name for sibling in sidecar.parent.iterdir()
        if sibling.is_file() and sibling.suffix.lower() == extension
        and (match := PART_RE.match(sibling.stem))
        and match.group('stem') == stem)
    beside = (f' The by-parts files beside it ({", ".join(parts[:3])}'
              f'{", ..." if len(parts) > 3 else ""}) are not described by '
              'it: RealityScan 2.2 writes one sidecar per part '
              f'({stem}_NNNNNNN{extension}.rsInfo, probe 2026-10-02) and '
              'none for the set.' if parts else '')
    return [Finding(
        'BLOCK', 'model-missing', sidecar.name,
        f'{sidecar.name} describes {model.name}, which is not in '
        f'{sidecar.parent}. The export wrote no model, or the model was '
        f'moved away from its sidecar.{beside} Re-export into an empty '
        'folder, and keep each model with its sidecar.')]


def _unverified_model(model: Path) -> Finding:
    """The BLOCK for a model file that no sidecar describes."""
    whole = _whole_model(model)
    if whole is not None and whole.is_file():
        return Finding(
            'BLOCK', 'whole-and-parts', model.name,
            f'{model.name} is a by-parts file with no sidecar of its own, '
            f'in a folder that also holds the whole model {whole.name}: two '
            'exports of one model, and the only sidecar there describes the '
            'whole one, so nothing says what frame or settings this part '
            'was written with. Export again into an empty folder, one '
            'export to a folder, with MvsMeshExportInfoFile=true.')
    own = (' RealityScan 2.2 writes one per part, '
           f'{model.name}.rsInfo (probe 2026-10-02).' if whole is not None
           else '')
    return Finding(
        'BLOCK', 'sidecar-missing', model.name,
        f'{model.name} has no .rsInfo sidecar.{own} The sidecar is the only '
        'record of the frame an export landed in and of the settings it '
        'used, so this model cannot be verified. Re-export with '
        'MvsMeshExportInfoFile=true.')


def _two_exports(files: list[Path]) -> list[tuple[Path, list[Path]]]:
    """(whole model, its by-parts files) for every model present both ways
    in one folder.

    A by-parts export writes no ``<stem>.<ext>`` and a one-file export no
    ``<stem>_NNNNNNN.<ext>`` (probe 2026-10-02), so a folder holding both
    holds two exports, one of them older. Each file can carry a sidecar of
    its own and pass on it; the older one is then judged against this
    run's preset and refused as "preset not applied", whose remedy -
    export again into the same folder - reproduces it (review 2026-10-02:
    the NA167 2026-10-01 whole OBJ beside a by-parts re-export).
    """
    wholes: dict[tuple, Path] = {}
    parts: dict[tuple, list[Path]] = {}
    for path in files:
        if path.suffix.lower() not in MODEL_EXTENSIONS:
            continue
        match = PART_RE.match(path.stem)
        stem = match.group('stem') if match else path.stem
        key = (path.parent, stem.lower(), path.suffix.lower())
        if match:
            parts.setdefault(key, []).append(path)
        else:
            wholes[key] = path
    return [(wholes[key], sorted(parts[key]))
            for key in wholes if key in parts]


def _two_exports_finding(whole: Path, parts: list[Path]) -> Finding:
    shown = ', '.join(part.name for part in parts[:3])
    more = f' and {len(parts) - 3} more' if len(parts) > 3 else ''
    return Finding(
        'BLOCK', 'whole-and-parts', whole.name,
        f'{whole.parent} holds {whole.name} AND its by-parts files ({shown}'
        f'{more}): two exports of one model. RealityScan writes either one '
        'file or the parts, never both, so one of them was left by an '
        'earlier export - and any other finding on these files may describe '
        'that export, not a preset this one ignored. Exporting again into '
        'this folder reproduces it. Move the folder aside, export into an '
        'empty one (export_deliverables.py and ExportDeliverables.bat refuse '
        'a format folder that already holds files), and verify that.')


def _crs_identity(info: cp.RSInfo) -> str | None:
    """What a sidecar's coordinate system is compared by, or None."""
    if info.epsg:
        return info.epsg
    if info.crs_proj:
        return ' '.join(info.crs_proj.split())
    return info.crs_name or info.crs_wkt


def agreement_findings(sidecars: list[Path]) -> list[tuple[Path, Finding]]:
    """What the sidecars of ONE export, or one published asset, must share.

    :func:`verify_export` judges a sidecar on its own label, so files that
    each pass can still not belong together: a mesh labelled ``epsg:32653``
    beside one labelled ``epsg:32655``, each offset inside its own zone, or
    two by-parts sidecars whose offsets are hundreds of km apart.
    ``cesium_placement.plan_placement`` refuses both; publish_nira took
    them as one asset (review 2026-10-02).

    Only georeferenced exports (types 1 and 2) are compared: the label of a
    local one describes nothing. Each sidecar is held to the FIRST one that
    carries the thing compared, and ``(sidecar, finding)`` is returned for
    every one that differs. Type 2 offsets need not be EQUAL, only within
    ``cesium_placement.MAX_PLAUSIBLE_EXTENT_M`` of each other, the bound the
    Cesium plan puts on one site: the offset is per COMPONENT (probe
    2026-10-02 - every model, part and point cloud of 048 shares one to the
    micrometre, 108's is 443 m from it), and an asset may hold more than one
    component of a site.
    """
    found: list[tuple[Path, Finding]] = []
    first_crs = first_shift = None
    for sidecar in sidecars:
        try:
            info = cp.parse_rsinfo(sidecar)
        except cp.PlacementError:
            continue    # verify_export has already blocked it as unreadable
        if info.export_cs_type not in GEOREFERENCED_TYPES:
            continue
        name = sidecar.name
        identity = _crs_identity(info)
        if identity is not None:
            label = info.crs_name or identity
            if first_crs is None:
                first_crs = (sidecar.name, identity, label)
            elif identity != first_crs[1]:
                found.append((sidecar, Finding(
                    'BLOCK', 'crs-disagrees', name,
                    f'{name} names "{label}" and {first_crs[0]}, in the '
                    f'same set, names "{first_crs[2]}". One export is made '
                    'under one project coordinate system, so these are two '
                    'exports and not one asset; each is checked against its '
                    'own label, and both can pass. Verify and publish each '
                    'from a folder of its own, and re-export the one whose '
                    'label is not the CRS of the dive with the project and '
                    'output coordinate systems pinned '
                    '(-setProjectCoordinateSystem, '
                    '-setOutputCoordinateSystem).')))
        if info.export_cs_type != '2':
            continue
        try:
            shift = read_shift(info)
        except (_TransformRefused, ImportError):
            continue    # blocked on its own, by _check_transform
        if first_shift is None:
            first_shift = (sidecar.name, shift)
            continue
        apart = max(abs(a - b) for a, b in zip(shift, first_shift[1]))
        if apart > cp.MAX_PLAUSIBLE_EXTENT_M:
            def spot(offset):
                return (f'east {offset[0]:.1f}, north {offset[1]:.1f}, '
                        f'Z {offset[2]:.1f}')
            found.append((sidecar, Finding(
                'BLOCK', 'shift-disagrees', name,
                f'{name} records an offset of {spot(shift)} and '
                f'{first_shift[0]}, in the same set, {spot(first_shift[1])}: '
                f'{apart:,.0f} m apart on one axis, where one dive site '
                f'covers at most {cp.MAX_PLAUSIBLE_EXTENT_M:g} m. They are '
                "not one model in one frame. Compare both with the dive's "
                'nav, keep the files that belong together in a folder of '
                'their own and re-export the odd one out; the flight log '
                '(--flight-log) holds every offset to the nav envelope.')))
    return found


def relabel_findings(sidecars: list[Path], directory: Path | None = None
                     ) -> list[tuple[Path, Finding]]:
    """What a hemisphere relabel record says about these sidecars.

    NA167 H2075 is exported under the UTM twin of its zone and then
    RELABELLED to its real one (owner remedy (A), 2026-10-03, of FINDINGS
    2026-10-02 [NA167 H2075]): the labels of its sidecars and LAS files are
    edited after RealityScan wrote them. That edit is sanctioned only
    through ``modules.hemisphere_relabel``, which leaves
    ``hemisphere_relabel.json`` beside what it changed, and this is where
    the oracle reads it - so a relabelled export still verifies, and never
    passes silently as one RealityScan labelled itself:

    - ``relabelled-hemisphere`` WARN, once per record and keyed on the
      record: which folder, from -> to, when, who and why. It is the
      provenance every consumer prints;
    - ``relabel-incomplete`` BLOCK on a record that says a relabel started
      and did not finish (``--undo`` restores it);
    - ``relabel-disagrees`` BLOCK on a sidecar, or the LAS beside it, that
      is no longer what the relabel wrote, and ``relabel-unlisted`` on a
      sidecar the record does not list: edited or added afterwards;
    - ``relabel-missing`` BLOCK on a file the record lists that is gone:
      a by-parts set that lost a part after its relabel verified clean
      and went up incomplete (review 2026-10-03), where the tool itself
      refuses the same folder on the same record. Only files under
      ``directory`` count (verify_dir passes the folder it verifies), or,
      without one, in the folders of the given sidecars - a publisher's
      asset is those files, not the whole relabelled tree;
    - ``relabel-record-unreadable`` BLOCK on a record that cannot be read.

    A sidecar is governed by the nearest record in its folder or above it
    (``hemisphere_relabel.find_record``, past any marked undone), so the
    oracle pointed at one format folder of a relabelled tree finds the
    tree's record. A folder with no record yields nothing.
    """
    # Imported here: hemisphere_relabel imports this module for its own
    # verification, at the top.
    from . import hemisphere_relabel as hr

    scope = Path(directory).resolve() if directory is not None else None
    folders = {Path(sidecar).resolve().parent for sidecar in sidecars}

    def in_scope(path: Path) -> bool:
        return (path.is_relative_to(scope) if scope is not None
                else path.parent in folders)

    found: list[tuple[Path, Finding]] = []
    records: dict[Path, dict | None] = {}
    for sidecar in sidecars:
        sidecar = Path(sidecar)
        record_path = hr.find_record(sidecar.parent, skip_undone=True)
        if record_path is None:
            continue
        if record_path not in records:
            record = None
            try:
                loaded = hr.load_record(record_path)
            except hr.RelabelError as exc:
                found.append((record_path, Finding(
                    'BLOCK', 'relabel-record-unreadable', record_path.name,
                    f'{exc} The exports under {record_path.parent} cannot be '
                    'shown to be in the coordinate system their labels '
                    'name.')))
            else:
                if loaded['status'] == hr.STATUS_IN_PROGRESS:
                    found.append((record_path, Finding(
                        'BLOCK', 'relabel-incomplete', record_path.name,
                        f'{record_path} says a relabel {loaded["from"]} -> '
                        f'{loaded["to"]} of {record_path.parent} started and '
                        'did not finish, so some of its files may be '
                        'relabelled and some not. Run python -m '
                        f'{hr.TOOL} "{record_path.parent}" --undo, then '
                        'relabel again.')))
                else:
                    record = loaded
                    found.append((record_path, Finding(
                        'WARN', RELABEL_CODE, record_path.name,
                        hr.provenance(record_path, loaded))))
                    found += _relabel_missing(record_path, loaded, in_scope)
            records[record_path] = record
        record = records[record_path]
        if record is None:
            continue
        for code, message in hr.check_relabelled(record_path, record,
                                                 sidecar):
            found.append((sidecar, Finding('BLOCK', code, sidecar.name,
                                           message)))
    return found


def _relabel_missing(record_path: Path, record: dict, in_scope
                     ) -> list[tuple[Path, Finding]]:
    """``relabel-missing`` for every file a complete record lists, inside
    what is being verified, that is no longer there."""
    from . import hemisphere_relabel as hr

    root = record_path.parent.resolve()
    found = []
    for entry in record['files']:
        path = (root / entry['path']).resolve()
        if not in_scope(path) or path.exists():
            continue
        found.append((path, Finding(
            'BLOCK', 'relabel-missing', path.name,
            f'{entry["path"]} is listed in the relabel record {record_path} '
            f'({record["from"]} -> {record["to"]}) and is no longer there: '
            'the folder lost a file after its relabel, so what is left is '
            'not the export that was relabelled and verified (a by-parts '
            'set missing a part would go up incomplete, and nothing else '
            'says so). Put the file back from where the folder was copied, '
            'or re-export into an empty folder and relabel that '
            f'(python -m {hr.TOOL}).')))
    return found


_MANIFOLD_STEP = (
    "RealityScan's Check Topology has no CLI command; the recipe's manifold "
    'step is -closeHoles then -cleanModel (docs/rs-reference/10 sec. 6.2, '
    'the <tag>_Manifold step of GenerateModel.bat). Run it on the model '
    'that was exported, export again into an empty folder, and verify with '
    '--topology again; python -m modules.mesh_topology <file> lists the '
    'defects.')


def _topology_samples(report) -> str:
    """``, e.g. [...]`` for the non-manifold samples of a report."""
    shown = [f'{kind.replace("_", " ")} {rows}'
             for kind, rows in report.samples.items()
             if rows and kind in ('nonmanifold_edges', 'nonmanifold_vertices')]
    return f' (e.g. {"; ".join(shown)})' if shown else ''


def _not_manifold(subject: str, report, where: str) -> Finding:
    return Finding(
        'BLOCK', TOPOLOGY_CODE, subject,
        f'{where} is not manifold: {report.nonmanifold_edges:,} non-manifold '
        'edge(s) - sides of more than two faces - and '
        f'{report.nonmanifold_vertices:,} non-manifold vertex(es) - faces '
        'meeting at one vertex in more than one fan - read from the file'
        f'{_topology_samples(report)}. The deliverable is the smallest '
        f'MANIFOLD mesh (owner, 2026-10-03). {_MANIFOLD_STEP}')


def topology_findings(files: list[Path]) -> list[tuple[Path, Finding]]:
    """What the faces of every model file form, for ``verify_dir(...,
    topology=True)`` / ``--topology``: ``(key, finding)`` pairs, keyed like
    every other finding on the model's sidecar (or the sidecar it should
    have).

    RealityScan's Check Topology has no CLI command (docs/rs-reference/02,
    10 sec. 6.2), and the owner's deliverable is the smallest MANIFOLD mesh
    (2026-10-03), so whether an export is manifold is read from the file by
    ``modules.mesh_topology``. Per model:

    - INFO ``topology``: the counts (faces, boundary edges and loops,
      non-manifold edges and vertices, orientation, duplicates,
      components). A by-parts file says that its seams with the other parts
      are boundaries by construction, and that the set is judged as one
      model;
    - BLOCK ``non-manifold`` on a lone file that is not manifold;
    - for a by-parts set, the parts WELDED along their shared boundary
      edges (``mesh_topology.check_set``): INFO ``topology-set`` with the
      model's counts and its seams, BLOCK ``non-manifold`` when the model
      is not, and BLOCK ``topology-unchecked`` when the set cannot be
      judged (two parts share a coordinate no seam joins - review
      2026-10-03) - keyed on the first part. A part's own verdict is never
      a BLOCK: a seam vertex can look pinched within one part when its
      faces continue in the next;
    - BLOCK ``topology-unreadable``: an OBJ or PLY that cannot be read, and
      a set that cannot be judged because a part could not be;
    - BLOCK ``topology-unchecked``: a mesh format the reader does not parse
      (FBX, glTF, DAE), or a by-parts set that cannot be judged (above).
      Asked for and not answered is not a pass.

    Point clouds (LAS, LAZ, E57) have no faces and get nothing; a PLY with
    no face gets an INFO saying so.
    """
    # Imported here: verify_dir without topology never needs it, and it
    # reads every face.
    from . import mesh_topology as mt

    def key(model: Path) -> Path:
        return find_sidecar(model) or model.with_name(model.name + '.rsInfo')

    found: list[tuple[Path, Finding]] = []
    readable = []
    for model in files:
        extension = model.suffix.lower()
        if extension in mt.READ_EXTENSIONS:
            readable.append(model)
        elif extension in mt.UNREAD_MESH_EXTENSIONS:
            found.append((key(model), Finding(
                'BLOCK', 'topology-unchecked', model.name,
                f'Topology was asked for and {model.name} is '
                f'{extension.upper()[1:]}, which modules.mesh_topology does '
                'not read (OBJ and PLY only), so whether it is manifold is '
                'not known. Export the same model as OBJ and check that, or '
                'verify this folder without --topology.')))
    for group in mt.group_sets(readable):
        result = mt.check_group(group)
        whole = result.set
        name = mt.set_name(group) if len(group) > 1 else None
        for report in result.reports:
            model = Path(report.path)
            note = ''
            if name is not None:
                note = (f' A part of {name}: its seams with the other parts '
                        'are boundaries by construction, and a seam vertex '
                        'can look pinched within one part, so the set is '
                        'judged as one model'
                        + (f' (seam edges {whole.seam_by_part[model.name]:,}'
                           f', open {whole.open_by_part[model.name]:,}).'
                           if whole is not None else '.'))
            found.append((key(model), Finding(
                'INFO', 'topology', model.name,
                f'{model.name}: {mt.verdict_words(report)} - '
                f'{mt.summary(report)}.{note}')))
            if name is None and not report.manifold:
                found.append((key(model),
                              _not_manifold(model.name, report, model.name)))
        for model, why in result.skipped:
            found.append((key(model), Finding(
                'INFO', 'topology', model.name,
                f'{why} Nothing to check.')))
        for model, why in result.unread:
            found.append((key(model), Finding(
                'BLOCK', 'topology-unreadable', model.name,
                f'Topology was asked for and {model.name} could not be read: '
                f'{why} Re-export into an empty folder; a model whose faces '
                'cannot be read is not a deliverable.')))
        if name is None:
            continue
        first = key(group[0])
        if whole is None:
            found.append((first, Finding(
                'BLOCK', 'topology-unreadable', name,
                f'{name} could not be judged as one model: every part must '
                'be read to weld it, and the findings above name the part '
                'that was not.')))
            continue
        model = whole.assembled
        found.append((first, Finding(
            'INFO', 'topology-set', name,
            f'{name}, its {len(whole.parts)} parts welded along their shared '
            f'boundary edges: {mt.verdict_words(whole)} - '
            f'{mt.summary(model)}. Seams: {mt.seam_summary(whole)}.')))
        if not model.manifold:
            found.append((first, _not_manifold(
                name, model, f'{name}, welded from its '
                f'{len(whole.parts)} parts,')))
        elif not whole.judged:
            # The welded model reads manifold, but two parts share a
            # coordinate that no seam joins: a face of one lying on the
            # other (review of 2026-10-03: a by-parts set read MANIFOLD
            # where one file of its faces did not) and two separate
            # vertices printed alike cannot be told apart from these
            # files. Asked for and not answered is not a pass.
            found.append((first, Finding(
                'BLOCK', 'topology-unchecked', name,
                f'{name} could not be judged as one model: '
                f'{whole.unresolved_coordinates:,} coordinate(s) are held by '
                'two parts that no seam joins there - a face of one part '
                'lying on the other, or two separate vertices printed alike '
                '(RealityScan writes both) - e.g. records '
                f'{[list(at) for at in whole.unresolved_samples]}. Export the '
                'same model as ONE OBJ into an empty folder and verify that '
                'with --topology.')))
    return found


def verify_dir(directory: Path, preset: Path | None = None, *,
               topology: bool = False, **kwargs) -> dict:
    """Verify every sidecar under an export directory.

    ``kwargs`` go to :func:`verify_export` unchanged, and the ONE ``preset``
    is applied to every sidecar - so point this at the folder one preset
    wrote (``<exports>/<component>/obj``), not at a tree holding several
    formats.

    Returns ``{'ok', 'directory', 'files', 'unreal', 'message'}`` where
    ``files`` is ``[{'sidecar': str, 'findings': [{severity, code, subject,
    message}, ...]}, ...]``. ``ok`` is False when any finding is ``BLOCK``,
    and ALSO when the directory holds no sidecar at all: zero files verified
    is not a pass. A model with no sidecar gets an entry of its own, naming
    the sidecar that should have been there.

    Beyond :func:`verify_export`, each sidecar's model must be there and hold
    something (``model-missing``, ``model-empty``, ``model-truncated``), the
    sidecars must agree with one another (:func:`agreement_findings`), and
    no model may be there both whole and by parts (``whole-and-parts``: two
    exports in one folder, :func:`_two_exports`). Parts left over from an
    earlier export of MORE parts look like this export's and are not told
    apart here; the export drivers refuse a format folder that is not empty
    before they start (export_deliverables.existing_exports).

    A folder relabelled by ``modules.hemisphere_relabel`` is verified like
    any other, under the code it was relabelled to, plus
    :func:`relabel_findings`: one ``relabelled-hemisphere`` WARN, keyed on
    the record (its entry's ``sidecar`` is the record's path), and a BLOCK
    for any file that no longer matches it - or that it lists under this
    directory and is gone (``relabel-missing``, keyed on the missing path).

    ``topology=True`` also reads every face of every OBJ and PLY
    (:func:`topology_findings`): INFO counts per model, and a BLOCK for a
    model - or a by-parts set, welded - that is not manifold, or that it
    was asked to check and could not. Off by default: it reads every face,
    and no export driver asks for it.
    """
    directory = Path(directory)
    if not directory.is_dir():
        raise ExportOracleError(
            f'{directory} is not a directory: there is no export to verify.')
    files = export_files(directory)

    # One pass over each OBJ serves both the content check and the Unreal
    # report: a deliverable OBJ is hundreds of MB.
    censuses: dict[Path, ObjCensus] = {}

    def census(obj: Path) -> ObjCensus:
        if obj not in censuses:
            censuses[obj] = obj_census(obj)
        return censuses[obj]

    found: dict[Path, list[Finding]] = {}
    sidecars: list[Path] = []
    for path in files:
        if path.suffix.lower() in SIDECAR_EXTENSIONS:
            found[path] = (verify_export(path, preset, **kwargs)
                           + _sidecar_model_findings(path, census))
            sidecars.append(path)
        elif (path.suffix.lower() in MODEL_EXTENSIONS
              and find_sidecar(path) is None):
            found[path.with_name(path.name + '.rsInfo')] = [
                _unverified_model(path)]
    for sidecar, finding in agreement_findings(sidecars):
        found[sidecar].append(finding)
    # A relabelled export verifies like any other - under the code it was
    # relabelled to - and says so once, keyed on the record that did it.
    for key, finding in relabel_findings(sidecars, directory):
        found.setdefault(key, []).append(finding)
    for whole, parts in _two_exports(files):
        # Said once per model, on the whole one's entry - unless a part with
        # no sidecar already said it (_unverified_model).
        members = [whole, *parts]
        if any(finding.code == 'whole-and-parts'
               for model in members
               for key in (find_sidecar(model),
                           model.with_name(model.name + '.rsInfo'))
               for finding in found.get(key, ())):
            continue
        key = find_sidecar(whole) or whole.with_name(whole.name + '.rsInfo')
        found.setdefault(key, []).append(_two_exports_finding(whole, parts))
    if topology:
        for key, finding in topology_findings(files):
            found.setdefault(key, []).append(finding)
    verified = len(sidecars)
    results = [{'sidecar': str(sidecar),
                'findings': [dataclasses.asdict(finding)
                             for finding in findings]}
               for sidecar, findings in found.items()]

    blocks = sum(1 for entry in results for finding in entry['findings']
                 if finding['severity'] == 'BLOCK')
    warns = sum(1 for entry in results for finding in entry['findings']
                if finding['severity'] == 'WARN')
    if not verified:
        message = (f'no .rsInfo sidecar under {directory}: nothing was '
                   'verified, and that is not a pass. Either the export '
                   'wrote nothing (RealityScan exits 0 either way) or the '
                   'preset does not set MvsMeshExportInfoFile=true.')
    else:
        message = (f'{verified} sidecar(s) verified under {directory}: '
                   f'{blocks} BLOCK, {warns} WARN'
                   + ('; topology read from every face' if topology else ''))
    has_parts = any(path.suffix.lower() in UNREAL_PART_EXTENSIONS
                    for path in files)
    return {
        'ok': bool(verified) and not blocks,
        'directory': str(directory),
        'files': results,
        'unreal': (_unreal_report(directory, files, census) if has_parts
                   else None),
        'message': message,
    }


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    """argparse exits 2 on a bad command line, and 2 here means BLOCKED."""

    def error(self, message):
        raise _UsageError(f'{self.format_usage()}{self.prog}: {message}')


def _ascii(text: str) -> str:
    """The cp1252 console raises on a character it cannot encode
    (CONTRIBUTING.md, Environment).

    Paths and sidecar values go into the report verbatim, and the report is
    printed AFTER the verdict is reached: a folder name outside cp1252 turned
    a clean export into a traceback and exit 1, which the tail of an export
    .bat reads as a failed export (review 2026-10-02).
    """
    return text.encode('ascii', 'backslashreplace').decode('ascii')


def _print_report(result: dict) -> None:
    for entry in result['files']:
        for finding in entry['findings']:
            if finding['severity'] == 'OK':
                continue
            print(_ascii(f'[{finding["severity"]}] {finding["code"]}  '
                         f'{Path(entry["sidecar"]).name}  '
                         f'({finding["subject"]})'))
            print(_ascii(f'    {finding["message"]}'))
    unreal = result['unreal']
    if unreal is not None:
        unknown = sorted(set(unreal['faces_unknown']
                             + unreal['slots_unknown']))
        print(_ascii(
            f'unreal: {len(unreal["parts"])} part(s), at most '
            f'{unreal["max_pages_per_part"]} texture page(s) per part; '
            f'over {NANITE_MATERIAL_SLOTS} material slots: '
            f'{unreal["over_material_slots"] or "none"}; over '
            f'{UNREAL_PART_FACE_GUIDELINE} faces: '
            f'{unreal["over_face_guideline"] or "none"}; not countable: '
            f'{unknown or "none"}'))
    print(_ascii(f'export oracle: {"OK" if result["ok"] else "BLOCKED"} - '
                 f'{result["message"]}'))


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(
        prog='python -m modules.export_oracle',
        description='Verify the .rsInfo sidecars of a RealityScan export '
                    'against the preset that should have produced them. '
                    'Exit 0 ok, 2 blocked, 4 usage error.')
    parser.add_argument('directory', metavar='DIR',
                        help='the folder one export preset wrote')
    parser.add_argument('--preset', default=None,
                        help='the params XML the export was run with')
    parser.add_argument('--crs', default=None,
                        help='the CRS of the dive, e.g. epsg:32653')
    parser.add_argument('--flight-log', default=None,
                        help="the dive's flight log; a type 2 offset must "
                             'fall inside its envelope, and the zone tag of '
                             'its name (flight_log_<zone><band>_UTM.txt) '
                             'says which hemisphere the dive is in')
    parser.add_argument('--expect-type', default=None,
                        choices=('0', '1', '2'),
                        help='the coordinate type every sidecar must carry')
    parser.add_argument('--allow-local', action='store_true',
                        help='accept coordinate type 0 (a campaign that is '
                             'deliberately not georeferenced)')
    parser.add_argument('--topology', action='store_true',
                        help='also read every face of every OBJ and PLY and '
                             'block a model (or welded by-parts set) that is '
                             'not manifold (modules.mesh_topology); off by '
                             'default because it reads every face')
    parser.add_argument('--json', action='store_true',
                        help='print the full result as JSON')
    try:
        args = parser.parse_args(argv)
        nav_envelope = None
        if args.flight_log:
            try:
                nav_envelope = cp.nav_envelope_from_flight_log(
                    Path(args.flight_log))
            except (OSError, cp.PlacementError) as exc:
                raise _UsageError(f'--flight-log {args.flight_log} cannot '
                                  f'be used: {exc}') from exc
        try:
            result = verify_dir(
                Path(args.directory),
                Path(args.preset) if args.preset else None,
                expect_type=args.expect_type, crs=args.crs,
                nav_envelope=nav_envelope, allow_local=args.allow_local,
                dive_crs=crs_for_flight_log(args.flight_log),
                topology=args.topology)
        except ExportOracleError as exc:
            raise _UsageError(str(exc)) from exc
    except _UsageError as exc:
        print(_ascii(f'export oracle: usage error: {exc}'),
              file=sys.stderr)
        return EXIT_USAGE

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        _print_report(result)
    return EXIT_OK if result['ok'] else EXIT_BLOCKED


if __name__ == '__main__':
    sys.exit(main())
