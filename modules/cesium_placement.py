#!/usr/bin/env python3
"""Place a RealityScan mesh export on the WGS84 globe for Cesium ion.

Cesium ion renders every height as metres above the WGS84 ELLIPSOID
(CesiumJS ``Cartographic.height`` is defined that way). This pipeline's
vertical is nothing of the kind: ``geoall.py`` writes ``-abs(kalman_depth)``
into the flight log's ``Alt`` column, so the Z that reaches an exported model
is depth below the instantaneous SEA SURFACE - an orthometric height, referred
to the geoid. Handing that number to ion unchanged sinks or floats the whole
asset by the local geoid undulation N: +4.5 m at Papahanaumokuakea, +15.9 m at
Oahu, -27.1 m in the Gulf of Mexico, **+70.4 m in the Solomon Sea** - the very
UTM zone the shared ``FlightLogParams.xml`` template carries. The conversion
is ``h = H + N`` with ``H = -depth``.

Three further traps, each found the expensive way and each guarded here:

1. **PROJ applies a SILENT ZERO correction when the geoid grid is missing.**
   ``Transformer.from_crs('EPSG:9518', 'EPSG:4979')`` succeeds offline and
   returns Z unchanged, having quietly selected a "ballpark vertical
   transformation, without ellipsoid height to vertical height correction".
   No exception, no warning - a textbook silent success. Every transformer
   built here passes ``allow_ballpark=False``, which raises instead.

2. **Exported vertices are not necessarily in the global CRS.** The NA168
   H2080 OBJ sits in a scrambled local frame ~350 km from the site; its
   ``.rsInfo`` sidecar carries the ``transformToModel`` matrix that puts it
   back. The 16 stored numbers do not have one obvious reading, so this module
   does not guess: it applies every candidate interpretation and accepts only
   the one whose output lands inside the declared CRS's area of use (and
   inside the nav envelope, when a flight log is supplied). Zero or more than
   one survivor is an error, never a default.

3. **A valid CRS label does not mean the vertices are in that CRS.** The
   sidecar names the PROJECT coordinate system whatever frame the export
   used. NA167 H2075 went out as coordinate type 0 (Grid plane, the local
   scene frame) with ``epsg:32653`` and an identity ``transformToModel``
   beside it; the identity was read as "already global", the checks in (2)
   were skipped, and a mesh sitting within 3 m of the origin was planned at
   easting 0 / northing 0 - on the equator. So the coordinate type is read
   and types 0 and 3 are refused outright, and "already global" is a claim
   that gets VALIDATED like any candidate reading, never an early return.

4. **A valid UTM label can sit in the wrong hemisphere.** Every NA167 H2075
   alignment was georeferenced with 53N flight-log numbers imported under a
   zone 53 SOUTH coordinate system, so RealityScan put the survey at 84.3 S
   and every type 1/2 export under ``epsg:32653`` carries a northing exactly
   10,000,000 m low (FINDINGS 2026-10-02). It fails the area-of-use test like
   any other frame error; :func:`diagnose_hemisphere` then says WHICH error
   it is, so the refusal names the cause and the owner's two remedies
   instead of "re-export", which would reproduce it. It is a diagnosis and
   never a correction: the mesh is still refused. The same numbers come out
   of a CORRECT southern alignment exported under the northern twin of its
   zone (a stale RS_PROJECT_CRS, the NA165 class of mistake), where the
   remedy is that re-export and the owner's two remedies would move a
   correct survey 10,000 km (review 2026-10-02). The import is asserted only
   on evidence that rules the label out; otherwise the refusal names both
   and leads with the check that tells them apart.

Cesium ion wants photogrammetry uploaded in LOCAL coordinates centred on the
origin, with placement supplied as ``options.position = [lon, lat, height]``
(documented verbatim: "The origin of the tileset in [longitude, latitude,
height] format in EPSG:4326 coordinates and height in meters"). So the output
of this module is a local East-North-Up mesh plus that anchor - which also
disposes of the precision problem, since raw UTM eastings carry ~350 000 m of
magnitude that an ASCII OBJ spends its significant digits on.

Nothing here talks to the network except the geoid grid fetch, and nothing
here talks to RealityScan. See ``publish_cesium.py`` for the upload driver.
"""
from __future__ import annotations

import itertools
import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

# EPSG:9518 = WGS 84 + EGM2008 height. PROJ resolves it identically to the
# compound 'EPSG:4326+3855'. EGM2008 (grid us_nga_egm08_25.tif, ~80 MB from
# cdn.proj.org) is the only 2.5-arc-minute geoid PROJ can actually fetch;
# EPSG:5714 (MSL height) needs an NGA grid that is not redistributable, and
# EPSG:5715 (MSL depth) has no transformation to an ellipsoidal CRS at all.
GEOID_CRS = {'EGM2008': 'EPSG:9518', 'EGM96': 'EPSG:9707'}
WGS84_3D = 'EPSG:4979'
WGS84_2D = 'EPSG:4326'

# A UTM easting is always 100 km..900 km and a northing 0..10 000 km. Used
# only as a cheap pre-filter; the authoritative test is the CRS area of use.
_PROJECTED_SANITY = {'east': (-1.0e7, 1.0e7), 'north': (-1.0e7, 2.0e7)}

# exportCoordinateSystemType as RealityScan writes it into a sidecar's <Model>
# tag, and as MvsExportcoordinatesystemtype sets it in an export preset. The
# ordinals are the order of the export dialog's strings in RealityScan 2.2's
# ui.xml, and each has since been seen in a sidecar on disk: 0 on NA167 H2075,
# 1 on NA156 H2024, 2 on NA168 H2080, 3 on NA165 H2060.
COORDINATE_TYPES = {
    '0': 'Grid plane',
    '1': 'Project output',
    '2': 'Shifted project output',
    '3': 'Same as XMP',
}

# The two types that cannot be placed, and why. Both write a sidecar that
# LOOKS placeable - a real CRS label beside a transformToModel with no offset
# in it - and that is how each one got through:
#   0  NA167 H2075 (2026-10-01): local-frame vertices under epsg:32653 were
#      planned at easting 0 / northing 0, on the equator.
#   3  NA165 H2060 (2026-09-01): Earth-centred vertices under a leftover
#      UTM 55N label, which reads them ~16,000 km from the site.
_UNPLACEABLE_TYPES = {
    '0': "the vertices are in RealityScan's LOCAL scene frame (the grid of "
         'the 3D view), not in the coordinate system the sidecar names. That '
         'name is the project setting carried along as a label, and the '
         'transformToModel beside it holds no offset into it, so nothing in '
         'the export says where on Earth the mesh is',
    '3': 'the vertices are Earth-centred (ECEF), a legacy mode the 2.2 '
         'export dialog no longer offers, and the coordinate system the '
         'sidecar names is a stale project label that does not describe them',
}

# What a refused export has to be redone with. Type 2 rather than type 1 for
# a mesh: type 1 bakes the full UTM magnitude into every vertex, which an
# ASCII OBJ spends its significant digits on (module docstring), while type 2
# centres the mesh and records the offset in the .rsInfo this module reads.
# The by-parts deliverables are type 2 as well (Nira OBJ, Unreal FBX); the
# probe of 2026-10-02 saw every type 2 export, by parts or not, record its
# offset the same way, and needs zero rotation for it (FINDINGS).
PLACEABLE_MESH_PRESET = 'Metadata/ModelExportParamsObj_MetricShifted.xml'
NIRA_PARTS_PRESET = 'Metadata/ModelExportParamsOBJ_NiraParts.xml'
UNREAL_PARTS_PRESET = 'Metadata/ModelExportParamsFBX_Parts.xml'
_REEXPORT = (
    'Re-export the mesh with a coordinate type 2 "Shifted project output" '
    f'preset ({PLACEABLE_MESH_PRESET}; {NIRA_PARTS_PRESET} or '
    f'{UNREAL_PARTS_PRESET} for the by-parts deliverables), zero rotation '
    'and unit scale, with the project and output coordinate systems pinned '
    "to the dive's CRS (-setProjectCoordinateSystem and "
    '-setOutputCoordinateSystem). ExportDeliverables.bat issues both from '
    'RS_PROJECT_CRS and refuses a georeferenced export without it.')

# The false northing UTM gives the southern hemisphere. A zone's north and
# south projections are the same transverse Mercator, identical in easting
# and exactly this far apart in northing, so coordinates of one hemisphere
# imported under the other's zone come out of every export displaced by it:
# NA167 H2075's 53N flight log imported under 53 SOUTH (FINDINGS 2026-10-02).
UTM_SOUTH_FALSE_NORTHING_M = 10_000_000.0
_HEMISPHERE_FINDING = 'docs/log/FINDINGS.md 2026-10-02 [NA167 H2075]'

# What a HemisphereMiss says caused it. The two mistakes write the SAME
# numbers, so the export alone separates them only when the position as
# written could not be a dive at all (review 2026-10-02):
#   import  the alignment was georeferenced in the other hemisphere -
#           NA167 H2075, 53N numbers imported under 53 SOUTH. Asserted when
#           a zone-tagged flight log says the dive is in the zone the export
#           is labelled with, or when the position as written lies outside
#           the area of use of the other hemisphere's twin as well (NA167:
#           84.3 S, 124.4 E, beyond both 80 S and zone 53).
#   label   the alignment is right and the export was pinned to the wrong
#           twin of the dive's zone - a correct dive at 30 S exported under
#           epsg:32655 writes north -3,318,802, which +10,000,000 m puts at
#           60.27 N. Asserted when a zone-tagged flight log names the twin.
#   either  neither is ruled out: an untagged log carries no hemisphere,
#           and its numbers match the moved position in both cases.
HEMISPHERE_CAUSES = ('import', 'label', 'either')

# The fraction of sampled vertices that must land where the CRS (and the nav)
# say the mesh is. One number for the candidate readings and for the
# "already global" passthrough, so both are accepted on the same evidence.
_ACCEPT_FRACTION = 0.999

# Slack added to every side of a nav envelope before a mesh is tested against
# it. The envelope is the min/max of CAMERA positions; the mesh is what those
# cameras saw, and it stands off from them by the imaging range in whichever
# direction they looked. On a down-looking survey that is straight down: the
# seafloor lies below every camera, so the unpadded altitude range rejects
# part of any mesh and ALL of the one under the deepest stretch of the dive.
# The same stand-off applies sideways at the edge of the track and upward on
# a wall, so the pad goes on all three axes and both sides rather than on the
# lower altitude bound alone. 25 m is far more than an ROV camera's working
# distance, and it costs the test nothing: the frames it exists to catch are
# out by the whole easting/northing magnitude - hundreds of km for a local
# frame under a UTM label, thousands for ECEF.
NAV_ENVELOPE_PAD_M = 25.0

# Largest extent, on any axis, that one placed asset may have. The yardstick
# is the nav envelope of a whole dive - 1030 x 664 x 499 m on NA168 H2080,
# 771 x 963 x 357 m on NA167 H2075 - so 20 km is over ten times anything this
# pipeline has surveyed, and still far below what a frame error produces.
MAX_PLAUSIBLE_EXTENT_M = 20_000.0


class PlacementError(RuntimeError):
    """Raised when placement cannot be established with evidence."""


@dataclass(frozen=True)
class RSInfo:
    """The ``<Model>`` half of a ``<model>.<ext>.rsInfo`` export sidecar."""

    path: Path
    crs_proj: str | None
    crs_name: str | None
    crs_wkt: str | None
    export_cs_type: str | None
    transform: tuple[float, ...] | None

    @property
    def epsg(self) -> str | None:
        """``'EPSG:32653'`` parsed from ``globalCoordinateSystemName``."""
        if not self.crs_name:
            return None
        match = re.search(r'epsg:(\d+)', self.crs_name, re.IGNORECASE)
        return f'EPSG:{match.group(1)}' if match else None

    @property
    def crs(self) -> str:
        """The best CRS string available, preferring an EPSG code.

        WKT is the last resort: it round-trips through pyproj but is far
        harder to eyeball in a log than ``EPSG:32653``.
        """
        for candidate in (self.epsg, self.crs_proj, self.crs_wkt):
            if candidate:
                return candidate
        raise PlacementError(
            f'{self.path} declares no coordinate system: the export was not '
            'georeferenced, so there is nothing to place it by. Re-export '
            'with a georeferenced model-export preset '
            '(MvsExportIsGeoreferenced=0x1).')


@dataclass(frozen=True)
class Interpretation:
    """One candidate reading of the 16 ``transformToModel`` numbers."""

    layout: str   # 'row-major' | 'col-major'
    mode: str     # 'Mv' (column-vector) | 'vM' (row-vector)
    perm: tuple[int, int, int]

    def __str__(self) -> str:
        return f'{self.layout}/{self.mode}/perm{self.perm}'


def _latlon(lon: float, lat: float) -> str:
    """``(124.44, -84.306)`` -> ``'84.306 S, 124.440 E'``."""
    return (f'{abs(lat):.3f} {"N" if lat >= 0 else "S"}, '
            f'{abs(lon):.3f} {"E" if lon >= 0 else "W"}')


@dataclass(frozen=True)
class HemisphereMiss:
    """Coordinates in the wrong hemisphere of their UTM zone.

    ``declared`` is the CRS the sidecar names (``zone``, e.g. ``'53N'``) and
    ``opposite`` the same zone in the other hemisphere. ``northing_shift``
    is what takes the coordinates from where they are to where the evidence
    puts them (+10,000,000 m under a northern label). ``written`` and
    ``corrected`` are the (lon, lat) of their centre before and after;
    ``evidence`` is what the corrected position was tested against.

    ``cause`` is one of :data:`HEMISPHERE_CAUSES` and ``basis`` the sentence
    that says how it was decided (empty for ``'either'``, where nothing
    decided it). The default is the NA167 reading, for a caller that builds
    one by hand.
    """

    declared: str
    zone: str
    opposite: str
    northing_shift: float
    written: tuple[float, float]
    corrected: tuple[float, float]
    evidence: str
    cause: str = 'import'
    basis: str = ''

    def _crs_flag(self) -> str:
        """How to pin the other twin, as the export drivers take it."""
        if self.opposite.startswith('EPSG:'):
            pinned = self.opposite.lower()
            return f'--crs {pinned}, or RS_PROJECT_CRS={pinned} for a hand run'
        return 'its authority:id in --crs, or in RS_PROJECT_CRS for a hand run'

    def _owner_remedies(self) -> str:
        """(A) and (B) of FINDINGS, which move the survey."""
        return (
            f'(A) export with the project and output coordinate systems '
            f'pinned to {self.opposite} and relabel the result '
            f'{self.declared} (exact for easting and northing, heights '
            'unchanged); or (B) import the flight log into the alignment '
            f'again under {self.declared} and re-georeference it.')

    def refusal(self, subject: str) -> str:
        """The refusal, for ``subject`` (``'The mesh of m.obj.rsInfo'``).

        It names the cause and what to do, and nothing here moves the data.
        For ``'import'`` that is the two remedies recorded in FINDINGS - an
        owner decision, since "re-export" reproduces the error. For
        ``'label'`` it is the re-export under the other twin, the one thing
        that is wrong. For ``'either'`` it is both, the cheap check first:
        relabelling or re-georeferencing a correct survey that was merely
        exported under the wrong twin puts it 10,000 km off, at a position
        every later check accepts.
        """
        number = self.zone[:-1]
        labelled = 'NORTH' if self.northing_shift > 0 else 'SOUTH'
        imported = 'SOUTH' if self.northing_shift > 0 else 'NORTH'
        written, corrected = _latlon(*self.written), _latlon(*self.corrected)
        basis = f' {self.basis}' if self.basis else ''
        head = (
            f'{subject} lies in the wrong hemisphere. Read in '
            f'{self.declared} (UTM zone {self.zone}) it sits at {written}; '
            f'{self.northing_shift:+,.0f} m of northing - the false northing '
            f'between zone {number} north and zone {number} south - puts it '
            f'at {corrected}, inside {self.evidence}.')
        relabel = (
            'NA165 H2060 went out labelled 55N for a 2S dive by the same '
            'kind of mistake')
        if self.cause == 'label':
            return (
                f'{head}{basis} The export was pinned to '
                f'{self.declared}, the other hemisphere\'s twin of that zone '
                f'(a stale RS_PROJECT_CRS or a hand-typed --crs; {relabel}). '
                'The alignment is right and RealityScan converted it '
                f'correctly: the position as written, {written}, is the '
                'site. Export again with the project and output coordinate '
                f'systems pinned to {self.opposite} ({self._crs_flag()}). Do '
                'not relabel this export or re-georeference the alignment: '
                f'either would put a correct survey at {corrected}.')
        if self.cause == 'either':
            return (
                f'{head} Two different mistakes write exactly these numbers, '
                'and nothing given here tells them apart (no zone-tagged '
                'flight log; an untagged one carries no hemisphere), so '
                'check the cheap one first. (1) The export was pinned to the '
                f"wrong twin of the dive's zone: {self.declared} where the "
                f'dive is in {self.opposite} (a stale RS_PROJECT_CRS or a '
                f'hand-typed --crs; {relabel}). Then the alignment is right, '
                f'the position as written - {written} - is the site, and the '
                'fix is to export again with the project and output '
                f'coordinate systems pinned to {self.opposite} '
                f'({self._crs_flag()}). (2) Only if the dive really is in '
                f'{self.declared}, at {corrected}: the alignment was '
                "georeferenced in the other hemisphere - the cameras' zone "
                f'{number} {labelled} coordinates imported under a zone '
                f'{number} {imported} coordinate system, as on NA167 H2075 - '
                'every georeferenced export carries that position whatever '
                'its preset, and the fix is an owner decision '
                f'({_HEMISPHERE_FINDING}): {self._owner_remedies()} Do '
                'neither (A) nor (B) until (1) is ruled out: if (1) is the '
                f'cause, both put a correct survey at {corrected}, and every '
                'check accepts it there. A zone-tagged flight log '
                '(flight_log_<zone><band>_UTM.txt, --flight-log) says which '
                'hemisphere the dive is in.')
        return (
            f'{head} The alignment was georeferenced in the other '
            f"hemisphere: the cameras' zone {number} {labelled} coordinates "
            f'were imported under a zone {number} {imported} coordinate '
            f'system ({self.opposite}), so RealityScan placed the survey at '
            f'{written} and every georeferenced export carries that '
            f'position, whatever its preset.{basis} This is a '
            'diagnosis, not a correction: nothing here moves the data, and '
            'exporting again reproduces it. The fix is an owner decision '
            f'({_HEMISPHERE_FINDING}): {self._owner_remedies()}')


# --------------------------------------------------------------------------
# .rsInfo sidecar
# --------------------------------------------------------------------------

def find_rsinfo(model_path: Path) -> Path | None:
    """``<model>.<ext>.rsInfo`` beside a model, or the legacy ``.rcInfo``.

    RealityScan 2.2 writes ``.rsInfo``; projects carried over from
    RealityCapture still hold ``.rcInfo``. Both spellings appear on disk with
    inconsistent case, so match case-insensitively.
    """
    for suffix in ('.rsInfo', '.rcInfo'):
        for candidate in (model_path.parent).glob('*'):
            if (candidate.name.lower() == (model_path.name + suffix).lower()
                    and candidate.is_file()):
                return candidate
    return None


def _model_label(path: Path, model, name: str) -> str | None:
    """One coordinate-system label of the ``<Model>`` tag, in either form.

    RealityScan writes the PROJ string as an ATTRIBUTE under some codes and
    as a CHILD ELEMENT under others, from the same project in the same
    session: ``globalCoordinateSystem="+proj=utm +zone=53 ..."`` under
    epsg:32653 (probe 2026-10-02), ``<globalCoordinateSystem>+proj=utm
    +zone=53 +south ...</globalCoordinateSystem>`` under epsg:32753
    (relabel proof 2026-10-03, every format). Reading the attribute alone
    left ``crs_proj`` silently None for every 32753 sidecar; nothing broke
    only because ``RSInfo.crs`` prefers the EPSG code of the name. The name
    and the WKT are read the same way, although only one form of each has
    been seen (the name an attribute, the WKT an element). A tag
    carrying both forms with different values records two coordinate
    systems and is refused rather than read as either.
    """
    attribute = model.attrib.get(name)
    element = model.find(name)
    text = element.text.strip() if element is not None and element.text \
        else None
    if attribute is not None and text is not None and attribute != text:
        raise PlacementError(
            f'{path} gives {name} twice, as an attribute ("{attribute}") and '
            f'as an element ("{text}"), and they differ, so the sidecar does '
            'not say which coordinate system the export is in. Re-export to '
            'get a sidecar RealityScan wrote.')
    return attribute if attribute is not None else text


def parse_rsinfo(path: Path, text: str | None = None) -> RSInfo:
    """Parse the ``<Model>`` tag of an export sidecar.

    The file is a sequence of sibling top-level tags (``<Model>``,
    ``<ModelExport>``, ``<CalibrationExportSettings>``) with no single root,
    so it is not well-formed XML on its own - wrap it before parsing.

    ``text`` is the sidecar's content when it is not (yet) on disk at
    ``path``: ``modules.hemisphere_relabel`` has the oracle judge a relabel
    BEFORE it writes one byte, on the text it would write (dry run, and the
    refusal that leaves nothing changed).
    """
    raw = (path.read_text(encoding='utf-8-sig', errors='replace')
           if text is None else text.lstrip('\ufeff'))
    try:
        root = ET.fromstring(f'<rsInfo>{raw}</rsInfo>')
    except ET.ParseError as exc:
        raise PlacementError(f'{path} is not parseable as XML: {exc}') from exc

    model = root.find('Model')
    if model is None:
        raise PlacementError(
            f'{path} has no <Model> tag, so it records no coordinate system. '
            'A sidecar without one cannot place the mesh.')

    transform = None
    # RealityScan writes the matrix either as a child element or as an
    # attribute - the OBJ sidecar uses the element, the LAS one the attribute.
    raw_matrix = model.attrib.get('transformToModel')
    matrix_el = model.find('transformToModel')
    if matrix_el is not None and matrix_el.text:
        raw_matrix = matrix_el.text
    if raw_matrix:
        values = raw_matrix.split()
        if len(values) != 16:
            raise PlacementError(
                f'{path}: transformToModel has {len(values)} values, expected '
                '16 (a 4x4 matrix). Refusing to guess at a malformed matrix.')
        try:
            transform = tuple(float(v) for v in values)
        except ValueError as exc:
            raise PlacementError(
                f'{path}: transformToModel is not all numeric: {exc}') from exc

    return RSInfo(
        path=path,
        crs_proj=_model_label(path, model, 'globalCoordinateSystem'),
        crs_name=_model_label(path, model, 'globalCoordinateSystemName'),
        crs_wkt=_model_label(path, model, 'globalCoordinateSystemWkt'),
        export_cs_type=model.attrib.get('exportCoordinateSystemType'),
        transform=transform,
    )


def coordinate_type_label(cs_type: str | None) -> str:
    """``'2'`` -> ``'Shifted project output'``; for logs and the plan."""
    if cs_type is None:
        return 'not recorded'
    return COORDINATE_TYPES.get(cs_type, 'unknown')


def assert_placeable_type(info: RSInfo) -> None:
    """Refuse a sidecar whose coordinate type cannot be placed at all.

    This is decided from the sidecar ALONE, before a vertex is read, because
    for these types the geometry is not evidence: a type 0 mesh is small and
    near the origin, a type 3 one is Earth-centred, and neither is in the CRS
    the sidecar names however valid that name is. NA167 H2075 carried
    ``epsg:32653`` and an identity matrix and was still a local-frame mesh.

    Types 1 and 2 pass, as does a sidecar that records no type - nothing is
    concluded from the absence, and :func:`resolve_to_global` still has to
    prove where the vertices are.
    """
    cs_type = info.export_cs_type
    if cs_type is None:
        return
    if cs_type not in COORDINATE_TYPES:
        raise PlacementError(
            f'{info.path.name} records exportCoordinateSystemType='
            f'"{cs_type}", which is not one of the four coordinate types '
            f'RealityScan 2.2 writes ({sorted(COORDINATE_TYPES)}). What frame '
            'that leaves the vertices in is not established, so placing the '
            'mesh would be a guess. ' + _REEXPORT)
    reason = _UNPLACEABLE_TYPES.get(cs_type)
    if reason:
        raise PlacementError(
            f'{info.path.name} was exported with coordinate type {cs_type} '
            f'"{COORDINATE_TYPES[cs_type]}": {reason}. It cannot be placed. '
            + _REEXPORT)


# --------------------------------------------------------------------------
# Geometry
# --------------------------------------------------------------------------

def read_obj_vertices(obj_path: Path):
    """The ``v`` lines of an OBJ as an (N, 3) float64 array.

    Streamed rather than slurped: a textured deliverable OBJ runs to hundreds
    of MB and this is called on every part.
    """
    import numpy as np

    coords: list[float] = []
    count = 0
    with obj_path.open('r', encoding='utf-8', errors='replace') as handle:
        for line in handle:
            if line.startswith('v '):
                parts = line.split()
                if len(parts) < 4:
                    raise PlacementError(
                        f'{obj_path}: malformed vertex line {line!r}')
                coords.extend((float(parts[1]), float(parts[2]),
                               float(parts[3])))
                count += 1
    if not count:
        raise PlacementError(f'{obj_path} contains no vertices')
    return np.asarray(coords, dtype='float64').reshape(count, 3)


def _candidates() -> list[Interpretation]:
    return [Interpretation(layout, mode, perm)
            for layout in ('row-major', 'col-major')
            for mode in ('Mv', 'vM')
            for perm in itertools.permutations(range(3))]


def _linear_part(transform: tuple[float, ...], interp: Interpretation):
    """The composed 3x3 that a reading applies to a vector."""
    import numpy as np

    matrix = np.asarray(transform, dtype='float64').reshape(4, 4)
    if interp.layout == 'col-major':
        matrix = matrix.T
    if interp.mode == 'vM':
        matrix = matrix.T
    return matrix[:3, :3][list(interp.perm), :]


def preserves_orientation(transform: tuple[float, ...],
                          interp: Interpretation) -> bool:
    """True when a reading is a proper (non-mirroring) transform.

    This is what separates the two readings that the CRS area of use cannot
    tell apart. On NA168 H2080 both ``perm(1,2,0)`` and ``perm(2,1,0)`` put
    every vertex inside UTM zone 53N - the site's easting (~348 355) and
    northing (~396 320) are each plausible as the other - but ``perm(2,1,0)``
    swaps East and North, and a single axis swap is a REFLECTION with
    determinant -1. A reflected mesh is mirror-imaged, which no coordinate
    transform between two right-handed frames can produce, so the negative
    determinant rules it out on geometry rather than on plausibility.
    """
    import numpy as np

    determinant = float(np.linalg.det(_linear_part(transform, interp)))
    return determinant > 0.0


def apply_interpretation(vertices, transform: tuple[float, ...],
                         interp: Interpretation):
    """Map model-frame vertices to the global CRS under one reading."""
    import numpy as np

    matrix = np.asarray(transform, dtype='float64').reshape(4, 4)
    if interp.layout == 'col-major':
        matrix = matrix.T
    if interp.mode == 'vM':
        matrix = matrix.T
    homogeneous = np.c_[vertices, np.ones(len(vertices))]
    out = (homogeneous @ matrix.T)[:, :3]
    return out[:, list(interp.perm)]


def _crs_bounds(crs: str) -> tuple[float, float, float, float] | None:
    """(west, south, east, north) area of use in degrees, or None."""
    from pyproj import CRS

    area = CRS.from_user_input(crs).area_of_use
    if area is None:
        return None
    return (area.west, area.south, area.east, area.north)


def _fraction_inside(points_en, crs: str,
                     bounds: tuple[float, float, float, float]) -> float:
    """Fraction of (easting, northing) rows landing inside the CRS's own
    area of use, after conversion to lon/lat."""
    import numpy as np
    from pyproj import Transformer

    east, north = points_en[:, 0], points_en[:, 1]
    lo, hi = _PROJECTED_SANITY['east']
    finite = np.isfinite(east) & np.isfinite(north)
    if not finite.any():
        return 0.0
    plausible = finite & (east > lo) & (east < hi)
    if not plausible.any():
        return 0.0

    to_geo = Transformer.from_crs(crs, WGS84_2D, always_xy=True)
    lon, lat = to_geo.transform(east[plausible], north[plausible])
    west, south, e_bound, north_bound = bounds
    ok = (np.isfinite(lon) & np.isfinite(lat)
          & (lon >= west) & (lon <= e_bound)
          & (lat >= south) & (lat <= north_bound))
    # Rows filtered out earlier count as misses, so a partially-valid
    # interpretation cannot beat a wholly-valid one.
    return float(ok.sum()) / float(len(points_en))


def resolve_to_global(vertices, info: RSInfo,
                      nav_envelope: dict | None = None,
                      sample: int = 20000, dive_crs: str | None = None):
    """Model-frame vertices -> global CRS, with the reading it took.

    Every candidate reading of ``transformToModel`` is applied and scored by
    the fraction of vertices landing inside the declared CRS's area of use
    (and inside ``nav_envelope``, when given). Exactly one candidate must
    qualify; zero or several is a hard error, because a wrong reading here
    silently relocates the asset by hundreds of kilometres.

    ``nav_envelope`` is ``{'east': (lo, hi), 'north': (lo, hi),
    'alt': (lo, hi)}`` - typically the min/max of a dive's flight log. It is
    padded by ``NAV_ENVELOPE_PAD_M`` before use.

    A sidecar with no matrix, or an identity one, claims the vertices are
    global already. That claim is held to the same test as a candidate
    reading (:func:`_validate_global`); returning early on it is what let the
    NA167 local-frame mesh through.

    ``dive_crs`` only names the cause of a wrong-hemisphere refusal
    (:func:`diagnose_hemisphere`): the zone tag of the dive's flight log.
    """
    import numpy as np

    assert_placeable_type(info)
    crs = info.crs
    if info.transform is None:
        _validate_global(vertices, info, nav_envelope, sample,
                         'no transformToModel', dive_crs)
        logger.info('%s carries no transformToModel and its vertices validate '
                    'as %s; using them unchanged', info.path.name, crs)
        return vertices, None

    identity = np.eye(4).reshape(-1)
    if np.allclose(np.asarray(info.transform), identity, atol=1e-12):
        _validate_global(vertices, info, nav_envelope, sample,
                         'an identity transformToModel', dive_crs)
        logger.info('%s carries an identity transformToModel and its vertices '
                    'validate as %s; using them unchanged',
                    info.path.name, crs)
        return vertices, None

    bounds = _evidence_bounds(crs, nav_envelope)

    # Score on a sample: the winner separates from the losers by ~0.67, so a
    # few thousand vertices decide it, and a 20 M-vertex mesh stays cheap.
    step = max(1, len(vertices) // sample)
    probe = vertices[::step]

    scored: list[tuple[float, Interpretation]] = []
    for interp in _candidates():
        if not preserves_orientation(info.transform, interp):
            continue
        transformed = apply_interpretation(probe, info.transform, interp)
        scored.append(
            (_score_as_global(transformed, crs, bounds, nav_envelope), interp))

    if not scored:
        raise PlacementError(
            f'every reading of transformToModel in {info.path.name} mirrors '
            'the geometry (negative determinant). The matrix is not a valid '
            'rigid transform between right-handed frames.')

    scored.sort(key=lambda item: -item[0])
    winners = [interp for score, interp in scored
               if score >= _ACCEPT_FRACTION]
    best_score, best = scored[0]

    if not winners:
        # Named before the generic refusal: "the CRS and the geometry
        # disagree" sends the reader to the preset, and for NA167 the preset
        # was right and the alignment was in 53 SOUTH (FINDINGS 2026-10-02).
        other = _hemisphere_of_readings(
            probe, info, [interp for _, interp in scored], crs,
            nav_envelope, dive_crs)
        if other is not None:
            interp, miss = other
            raise PlacementError(miss.refusal(
                f'The mesh of {info.path.name} (transformToModel read as '
                f'{interp})') + ' It cannot be placed.')
        raise PlacementError(
            f'no reading of transformToModel in {info.path.name} puts the '
            f'mesh inside {_evidence_name(crs, bounds, nav_envelope)} '
            f'(best was {best} at {best_score:.4f}). The sidecar CRS and the '
            'geometry disagree; placing this mesh would be a guess.')
    if len(winners) > 1:
        distinct = {
            tuple(np.round(
                apply_interpretation(probe[:1], info.transform, w)[0], 6))
            for w in winners}
        if len(distinct) > 1:
            raise PlacementError(
                f'{len(winners)} readings of transformToModel in '
                f'{info.path.name} are all valid for {crs} and disagree about '
                f'where the mesh goes ({sorted(map(str, winners))}). '
                'Refusing to pick one.')
        logger.debug('%d equivalent readings agreed; using %s',
                     len(winners), winners[0])

    chosen = winners[0]
    logger.info('transformToModel read as %s (%.4f of vertices inside %s)',
                chosen, best_score, crs)
    return apply_interpretation(vertices, info.transform, chosen), chosen


def _nav_score(points, envelope: dict) -> float:
    """Fraction of rows inside a nav (flight-log) envelope, padded.

    The pad (``NAV_ENVELOPE_PAD_M``, which explains the axes) is applied HERE
    so that candidate readings and the passthrough are tested against the
    same box. Padding only the passthrough would make the verdict depend on
    the export preset: the seafloor under the deepest camera would be
    accepted from a type 1 export and refused from a type 2 export of the
    same model, where the true reading scores under ``_ACCEPT_FRACTION`` on
    altitude and the user is told that no reading fits.
    """
    total = 0.0
    for index, key in enumerate(('east', 'north', 'alt')):
        if key not in envelope:
            continue
        low, high = envelope[key]
        column = points[:, index]
        total += float(((column >= low - NAV_ENVELOPE_PAD_M)
                        & (column <= high + NAV_ENVELOPE_PAD_M)).mean())
    keys = sum(1 for key in ('east', 'north', 'alt') if key in envelope)
    return total / keys if keys else 1.0


def _evidence_bounds(crs: str, nav_envelope: dict | None):
    """The CRS's area of use, or None when the nav envelope must stand in.

    A CRS given only as a PROJ string or WKT has no area of use. The nav
    envelope is the tighter oracle anyway, so it can carry the validation
    alone - but with neither there is no evidence at all, and that is an
    error rather than a pass.

    An area of use is evidence only if a mesh in the WRONG frame falls
    outside it, and for two kinds of CRS it cannot (review 2026-10-02, on a
    sidecar labelled ``epsg:4326``, the output CRS of the RealityScan docs'
    own example):

    - one that is not projected. Its area of use is the whole world, so
      local-frame vertices validated as lon 0 / lat 0 - the equator again -
      and a mesh that really was in degrees came out 0.0002 "m" wide, since
      the anchor and the local frame are computed in metres. Refused
      outright; a flight log does not make degrees metric.
    - a projected one whose area of use contains its own origin (Web
      Mercator, a national grid, a polar projection). A local-frame mesh
      sits at easting 0 / northing 0 and passes. A UTM zone does not have
      this problem - its origin is 500 km west of the central meridian,
      outside the 6-degree zone - so only here is the flight log required.
    """
    import numpy as np
    from pyproj import CRS

    described = CRS.from_user_input(crs)
    if not described.is_projected:
        raise PlacementError(
            f'{crs} is not a projected coordinate system (it is a '
            f'{described.type_name}), so the coordinates of the export are '
            'not metric eastings and northings. A mesh is anchored and '
            'localised here by subtraction in metres, and the area of use of '
            'such a system is too wide to show that the vertices are in it '
            'at all. Set the project and output coordinate systems to the '
            "dive's projected UTM zone and export again. " + _REEXPORT)
    bounds = _crs_bounds(crs)
    if bounds is None and not nav_envelope:
        raise PlacementError(
            f'{crs} declares no area of use and no flight log was supplied, '
            'so there is nothing to validate the position of the mesh '
            "against. Supply the dive's flight log (--flight-log) so its nav "
            'envelope can be used instead.')
    if (bounds is not None and not nav_envelope
            and _fraction_inside(np.zeros((1, 2)), crs, bounds) > 0.0):
        raise PlacementError(
            f'the area of use of {crs} contains its own origin (easting 0, '
            'northing 0), so it cannot tell a mesh in that system from one '
            "left in RealityScan's local frame, which sits at the origin "
            'too, and no flight log was supplied. There is nothing else to '
            "validate the position of the mesh against. Supply the dive's "
            'flight log (--flight-log) so its nav envelope decides.')
    return bounds


def _evidence_name(crs: str, bounds, nav_envelope: dict | None) -> str:
    """What a mesh was tested against, for an error message."""
    parts = []
    if bounds is not None:
        parts.append(f'the area of use of {crs}')
    if nav_envelope:
        parts.append(f'the nav envelope (padded {NAV_ENVELOPE_PAD_M:g} m)')
    return ' and '.join(parts)


def _score_as_global(points, crs: str, bounds,
                     nav_envelope: dict | None) -> float:
    """Fraction of rows that are where the CRS, and the nav, say they are.

    The single acceptance test of this module: every candidate reading and
    the "already global" passthrough are scored by it.
    """
    score = (_fraction_inside(points, crs, bounds)
             if bounds is not None else 1.0)
    if nav_envelope and score > 0.0:
        score = min(score, _nav_score(points, nav_envelope))
    return score


def _opposite_zone(code: int | None, zone: str) -> str:
    """The same UTM zone in the other hemisphere, as an EPSG code when the
    declared one is WGS 84 UTM (326zz <-> 327zz), otherwise in words."""
    number, north = int(zone[:-1]), zone[-1].upper() == 'N'
    if code in (32600 + number, 32700 + number):
        return f'EPSG:{(32700 if north else 32600) + number}'
    return f'UTM zone {number}{"S" if north else "N"} on the same datum'


def _utm_zone_bounds(number: int, north: bool
                     ) -> tuple[float, float, float, float]:
    """(west, south, east, north) of UTM zone ``number`` in one hemisphere,
    as EPSG gives the WGS 84 zones: 6 degrees of longitude, 0..84 N or
    80 S..0. For a twin that has no EPSG code to ask pyproj about."""
    west = -180.0 + 6.0 * (number - 1)
    return (west, 0.0, west + 6.0, 84.0) if north else \
        (west, -80.0, west + 6.0, 0.0)


def _epsg_code(crs: str | None) -> str | None:
    """``'EPSG:32653'`` for any spelling of an EPSG code, else None."""
    match = re.fullmatch(r'\s*epsg:(\d+)\s*', crs or '', re.IGNORECASE)
    return f'EPSG:{match.group(1)}' if match else None


def _hemisphere_cause(rows, crs: str, declared: str, zone: str,
                      opposite: str, dive_crs: str | None
                      ) -> tuple[str, str]:
    """(cause, basis) of a miss :func:`diagnose_hemisphere` has found.

    From the numbers alone the two mistakes are the same (see
    HEMISPHERE_CAUSES), so only evidence that is NOT the export decides:
    the zone tag of the dive's own flight log, or a position as written
    where no dive in the other twin could be - outside its area of use too.
    That is NA167's position (84.3 S, 124.4 E: past 80 S and about 7.6
    degrees west of zone 53's western edge). A dive exported under the
    wrong twin is at the
    position as written, inside the twin it belongs to, so the geometry
    rules the label out only when that position is impossible.
    """
    number, north = int(zone[:-1]), zone[-1].upper() == 'N'
    known = _epsg_code(dive_crs)
    if known is not None and known == declared:
        return 'import', (
            "The flight log's name says the dive is in "
            f'{declared}, the coordinate system the export is labelled '
            'with, so the export was not merely pinned to the wrong twin.')
    if known is not None and known == opposite:
        return 'label', (
            f"The flight log's name says the dive is in {opposite}.")
    twin = _crs_bounds(opposite) if opposite.startswith('EPSG:') else None
    if twin is None:
        twin = _utm_zone_bounds(number, not north)
    if _fraction_inside(rows, crs, twin) < _ACCEPT_FRACTION:
        return 'import', (
            'Nor was the export merely pinned to the wrong twin of the '
            f"dive's zone: read as written, the position is outside the "
            f'area of use of {opposite} as well, where no dive in zone '
            f'{number} can be.')
    return 'either', ''


def diagnose_hemisphere(points, crs: str, nav_envelope: dict | None = None,
                        dive_crs: str | None = None
                        ) -> HemisphereMiss | None:
    """Whether coordinates that do NOT validate are in the wrong hemisphere.

    ``points`` are (east, north, Z) rows in ``crs`` as the export holds them:
    the vertices of a type 1 file, the corners of its bounding box, or the
    offset a type 2 sidecar records. Returns a :class:`HemisphereMiss` when
    the CRS is a UTM zone, the points fail this module's acceptance test
    (:func:`_score_as_global`: the area of use, and the padded nav envelope
    when one is given) and the SAME points with the northing moved by the
    southern false northing - up for a northern label, down for a southern
    one, easting unchanged - pass it. None in every other case, including a
    CRS that is not UTM and points that validate as they are.

    The shape it recognises is NA167 H2075's (FINDINGS 2026-10-02): 53N
    flight-log numbers imported under zone 53 SOUTH, every type 2 offset at
    north -9,372,945.93 under ``epsg:32653`` and 10,000,000 m higher in the
    nav. A correct southern dive exported under the northern twin of its
    zone has the same shape, so the miss carries a ``cause``
    (:func:`_hemisphere_cause`). ``dive_crs`` is the dive's CRS as
    INDEPENDENT evidence gives it - the zone tag of its flight log
    (``flight_logs.crs_for_flight_log``) - and never the CRS the export
    was pinned to, which is the value under suspicion. Nothing here
    corrects the coordinates; the caller still refuses them, and says why
    with :meth:`HemisphereMiss.refusal`.
    """
    import numpy as np
    from pyproj import CRS, Transformer
    from pyproj.exceptions import CRSError

    try:
        described = CRS.from_user_input(crs)
    except CRSError:
        return None
    zone = described.utm_zone
    bounds = _crs_bounds(crs)
    # A label given only as a PROJ string has no area of use; the nav
    # envelope can carry the test alone, as it does in _evidence_bounds.
    if not zone or (bounds is None and not nav_envelope):
        return None
    rows = np.asarray(points, dtype='float64').reshape(-1, 3)
    if not len(rows) or (_score_as_global(rows, crs, bounds, nav_envelope)
                         >= _ACCEPT_FRACTION):
        return None
    shift = (UTM_SOUTH_FALSE_NORTHING_M if zone[-1].upper() == 'N'
             else -UTM_SOUTH_FALSE_NORTHING_M)
    moved = rows.copy()
    moved[:, 1] += shift
    if _score_as_global(moved, crs, bounds, nav_envelope) < _ACCEPT_FRACTION:
        return None

    to_geo = Transformer.from_crs(crs, WGS84_2D, always_xy=True)

    def centre(block) -> tuple[float, float]:
        middle = (block.min(axis=0) + block.max(axis=0)) / 2.0
        lon, lat = to_geo.transform(float(middle[0]), float(middle[1]))
        return float(lon), float(lat)

    code = described.to_epsg()
    declared = crs if code is None else f'EPSG:{code}'
    opposite = _opposite_zone(code, zone)
    cause, basis = _hemisphere_cause(rows, crs, declared, zone, opposite,
                                     dive_crs)
    return HemisphereMiss(
        declared=declared, zone=zone, opposite=opposite,
        northing_shift=shift, written=centre(rows), corrected=centre(moved),
        evidence=_evidence_name(crs, bounds, nav_envelope),
        cause=cause, basis=basis)


def _hemisphere_of_readings(probe, info: RSInfo, readings, crs: str,
                            nav_envelope: dict | None,
                            dive_crs: str | None = None):
    """(reading, miss) when exactly one place is what the readings of
    transformToModel put in the wrong hemisphere; None otherwise.

    Several readings can agree on one place (they did on NA168); two
    different places is not a diagnosis, and the plain refusal stands.
    """
    import numpy as np

    found: dict = {}
    for interp in readings:
        miss = diagnose_hemisphere(
            apply_interpretation(probe, info.transform, interp), crs,
            nav_envelope, dive_crs)
        if miss is not None:
            found.setdefault(tuple(np.round(miss.corrected, 6)),
                             (interp, miss))
    return next(iter(found.values())) if len(found) == 1 else None


def _validate_global(vertices, info: RSInfo, nav_envelope: dict | None,
                     sample: int, basis: str,
                     dive_crs: str | None = None) -> None:
    """Prove that vertices CLAIMED to be global already really are.

    ``basis`` names what made the claim (no matrix, or an identity one). The
    claim used to be believed outright, which skipped the area-of-use and nav
    tests for exactly the exports that need them: NA167 H2075's type 0 mesh
    spans about +/-2 m around the origin, carries ``epsg:32653`` and an
    identity matrix, and was planned on the equator. Under a UTM label,
    local-frame vertices cannot pass this - easting ~0 is 500 km west of the
    zone's central meridian, outside its 6-degree area of use - so the label
    alone no longer places anything. A CRS whose area of use is too wide to
    tell is refused, or held to the nav envelope, by
    :func:`_evidence_bounds`.

    Vertices that are global but in the wrong hemisphere of their UTM zone
    (NA167's type 1 export: north -9,372,946 under ``epsg:32653``) are
    refused with that diagnosis instead of the local-frame guess.
    """
    crs = info.crs
    bounds = _evidence_bounds(crs, nav_envelope)
    step = max(1, len(vertices) // sample)
    probe = vertices[::step]
    if _score_as_global(probe, crs, bounds, nav_envelope) >= _ACCEPT_FRACTION:
        return
    miss = diagnose_hemisphere(probe, crs, nav_envelope, dive_crs)
    if miss is not None:
        raise PlacementError(miss.refusal(
            f'The mesh of {info.path.name} ({basis} in the sidecar, so the '
            f'vertices claim to be in {crs} as written)')
            + ' It cannot be placed.')

    low, high = probe.min(axis=0), probe.max(axis=0)
    span = (f'east {low[0]:.1f}..{high[0]:.1f}, '
            f'north {low[1]:.1f}..{high[1]:.1f}, '
            f'Z {low[2]:.1f}..{high[2]:.1f}')
    in_area = (_fraction_inside(probe, crs, bounds)
               if bounds is not None else 1.0)
    if in_area < _ACCEPT_FRACTION:
        failed = (f'only {in_area:.4f} of the sampled vertices fall inside '
                  f'the area of use of {crs}')
        other_cause = ''
    else:
        ranges = ', '.join(f'{key} {nav_envelope[key][0]:.1f}..'
                           f'{nav_envelope[key][1]:.1f}'
                           for key in ('east', 'north', 'alt')
                           if key in nav_envelope)
        failed = (f'only {_nav_score(probe, nav_envelope):.4f} of the '
                  f'sampled vertices fall inside the nav envelope ({ranges}, '
                  f'each padded {NAV_ENVELOPE_PAD_M:g} m)')
        other_cause = (' If the flight log belongs to a different dive, '
                       'supply the right one instead.')
    raise PlacementError(
        f'{info.path.name}: the vertices are not in the declared CRS {crs}. '
        f'The sidecar carries {basis}, which claims the mesh is already in '
        f'that system, but {failed}. The mesh spans {span}. This is most '
        'likely a local-frame export (coordinate type 0 Grid plane) that '
        f'kept the project CRS as a label.{other_cause} ' + _REEXPORT)


# --------------------------------------------------------------------------
# Vertical datum
# --------------------------------------------------------------------------

def geoid_separation(lon: float, lat: float,
                     model: str = 'EGM2008') -> float:
    """Geoid undulation N in metres at a point: ``h = H + N``.

    Built with ``allow_ballpark=False`` so that a missing grid RAISES rather
    than silently returning a zero correction. PROJ only ships usable
    transformations for EGM96 and EGM2008; the grid is fetched from
    cdn.proj.org on first use, so enable PROJ network access (see
    :func:`enable_geoid_network`) or install the grid locally.
    """
    from pyproj import Transformer
    from pyproj.exceptions import ProjError

    if model not in GEOID_CRS:
        raise PlacementError(
            f'unknown geoid model {model!r}; choose one of '
            f'{sorted(GEOID_CRS)}')
    try:
        transformer = Transformer.from_crs(
            GEOID_CRS[model], WGS84_3D, always_xy=True, allow_ballpark=False)
    except ProjError as exc:
        raise PlacementError(
            f'no {model} geoid transformation is available: {exc}. PROJ needs '
            f'the geoid grid (EGM2008 -> us_nga_egm08_25.tif, ~80 MB from '
            'cdn.proj.org). Enable network access with PROJ_NETWORK=ON, or '
            'install the grid with "projsync --file us_nga_egm08_25.tif". '
            'Refusing to continue: without the grid PROJ silently applies a '
            'ZERO correction and the asset would be placed off by the local '
            'undulation (up to ~70 m in the Solomon Sea).') from exc

    separation = transformer.transform(lon, lat, 0.0)[2]
    if separation is None or separation != separation:  # NaN guard
        raise PlacementError(
            f'{model} geoid separation came back undefined at '
            f'lon={lon}, lat={lat}')
    return float(separation)


def enable_geoid_network() -> None:
    """Let PROJ fetch geoid grids from cdn.proj.org.

    Off by default in pyproj, and its absence is exactly what turns the
    vertical correction into a silent no-op.
    """
    import pyproj.network

    pyproj.network.set_network_enabled(True)


def msl_to_ellipsoidal(depth_msl: float, lon: float, lat: float,
                       model: str = 'EGM2008') -> tuple[float, float]:
    """(ellipsoidal height, N) for a sea-surface-referenced height.

    ``depth_msl`` is the pipeline's own convention: negative metres DOWN from
    the sea surface, exactly as ``geoall.py`` writes ``ALTITUDE_EST``.
    """
    separation = geoid_separation(lon, lat, model)
    return depth_msl + separation, separation


# --------------------------------------------------------------------------
# Local ENU frame
# --------------------------------------------------------------------------

def to_local_enu(points_global, anchor_en: tuple[float, float],
                 anchor_z: float):
    """Global (E, N, Z) -> local East-North-Up metres about an anchor.

    A projected CRS is already metric and axis-aligned with ENU to well
    within a metre over a site a few hundred metres across, so this is a
    translation. Keeping it a pure translation matters: it leaves normals,
    winding and texture coordinates untouched, so only the ``v`` lines of the
    OBJ change.
    """
    import numpy as np

    offset = np.array([anchor_en[0], anchor_en[1], anchor_z], dtype='float64')
    return points_global - offset


def rewrite_obj_local(src: Path, dst: Path, local_points) -> int:
    """Copy an OBJ, replacing only its ``v`` lines with local coordinates.

    Everything else - ``vt``, ``vn``, ``f``, ``mtllib``, ``usemtl``, groups,
    comments - is passed through byte-for-byte in order, so the material and
    texture bindings that ion needs survive untouched. Six decimals is
    millimetre precision once coordinates are local and small, which is finer
    than the survey itself.
    """
    written = 0
    dst.parent.mkdir(parents=True, exist_ok=True)
    with src.open('r', encoding='utf-8', errors='replace') as fin, \
            dst.open('w', encoding='utf-8', newline='\n') as fout:
        for line in fin:
            if line.startswith('v '):
                x, y, z = local_points[written]
                fout.write(f'v {x:.6f} {y:.6f} {z:.6f}\n')
                written += 1
            else:
                fout.write(line)
    if written != len(local_points):
        raise PlacementError(
            f'{src}: rewrote {written} vertices but was given '
            f'{len(local_points)} - the file changed under us')
    return written


def nav_envelope_from_flight_log(path: Path) -> dict:
    """``{'east': (lo, hi), 'north': (lo, hi), 'alt': (lo, hi)}`` from a log.

    Rows whose easting and northing are both zero are the pipeline's
    missing-nav marker and are excluded; including them would stretch the
    envelope to the origin and validate any interpretation at all.
    """
    east: list[float] = []
    north: list[float] = []
    alt: list[float] = []
    with path.open('r', encoding='utf-8', errors='replace') as handle:
        for index, line in enumerate(handle):
            if index == 0:
                continue
            parts = line.rstrip('\n').split(';')
            if len(parts) < 4:
                continue
            try:
                x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
            except ValueError:
                continue
            if x == 0.0 and y == 0.0:
                continue
            east.append(x)
            north.append(y)
            alt.append(z)
    if not east:
        raise PlacementError(f'{path} yielded no usable nav rows')
    return {'east': (min(east), max(east)),
            'north': (min(north), max(north)),
            'alt': (min(alt), max(alt))}


def _assert_plausible_extent(resolved, low, high) -> None:
    """Refuse a set of resolved meshes too large to be one site.

    Each file has already validated on its own, but only against a UTM zone
    (6 degrees wide) when no flight log is given, on a sample, and with
    ``_ACCEPT_FRACTION`` of slack. What still gets through is two exports of
    different sites in one folder, or stray vertices left in another frame -
    and the anchor is the MIDPOINT of the bounding box, so either one drags
    it to a place where there is no mesh at all.
    """
    import numpy as np

    extent = high - low
    if (np.isfinite(extent).all()
            and float(extent.max()) <= MAX_PLAUSIBLE_EXTENT_M):
        return
    centres = []
    for obj, points in resolved:
        centre = (points.min(axis=0) + points.max(axis=0)) / 2.0
        centres.append(f'{obj.name} centred east {centre[0]:.1f} '
                       f'north {centre[1]:.1f} Z {centre[2]:.1f}')
    raise PlacementError(
        f'the selected meshes span {extent[0]:.1f} x {extent[1]:.1f} x '
        f'{extent[2]:.1f} m once resolved, which is not a finite extent '
        f'within the {MAX_PLAUSIBLE_EXTENT_M:g} m that one dive site can '
        'plausibly cover. That is not one mesh: the files are in mixed '
        'frames, or transformToModel was read wrongly, or a file holds '
        'stray vertices far from the rest. Compare the centres - '
        f'{"; ".join(centres)} - then publish the files that belong '
        'together from a folder of their own and re-export the odd one out. '
        "Supplying the dive's flight log (--flight-log) holds every file to "
        'the nav envelope.')


def plan_placement(objs: list[Path], nav_envelope: dict | None = None,
                   geoid_model: str = 'EGM2008',
                   apply_geoid: bool = True, dive_crs: str | None = None):
    """One shared anchor for every OBJ, and each OBJ's local vertices.

    The anchor MUST be common: parts localised about different origins would
    be scattered across the site once ion places each at the same position.

    The plan records the export coordinate type (``export_cs_type``, with its
    dialog label) so that what was published can be traced to the preset
    that made it; a set mixing types is refused, as is one whose resolved
    extent exceeds ``MAX_PLAUSIBLE_EXTENT_M``. ``dive_crs`` (the zone tag of
    the flight log) only names the cause of a wrong-hemisphere refusal.
    """
    import numpy as np

    resolved: list[tuple[Path, object]] = []
    crs_seen: set[str] = set()
    cs_types: dict[str | None, str] = {}
    interpretations: set[str] = set()

    for obj in objs:
        sidecar = find_rsinfo(obj)
        if sidecar is None:
            raise PlacementError(
                f'no .rsInfo/.rcInfo sidecar beside {obj}. It is the only '
                'record of the export coordinate system; without it the mesh '
                'cannot be placed. Re-export with MvsMeshExportInfoFile=true.')
        info = parse_rsinfo(sidecar)
        # Gate on the coordinate type BEFORE opening the mesh: the verdict
        # needs no geometry, and a deliverable OBJ is hundreds of MB (540 MB
        # for NA167 H2075_048) that would otherwise be parsed only to be
        # refused.
        assert_placeable_type(info)
        cs_types.setdefault(info.export_cs_type, obj.name)
        crs_seen.add(info.crs)
        vertices = read_obj_vertices(obj)
        global_points, interpretation = resolve_to_global(
            vertices, info, nav_envelope=nav_envelope, dive_crs=dive_crs)
        interpretations.add(str(interpretation))
        resolved.append((obj, global_points))

    if len(crs_seen) > 1:
        raise PlacementError(
            f'the selected meshes declare different coordinate systems '
            f'({sorted(crs_seen)}); they cannot share one anchor. Publish '
            'them as separate assets.')
    crs = crs_seen.pop()
    if len(cs_types) > 1:
        listing = ', '.join(
            f'{name} is type {cs_type} ({coordinate_type_label(cs_type)})'
            if cs_type is not None else f'{name} records no type'
            for cs_type, name in cs_types.items())
        raise PlacementError(
            'the selected meshes were exported with different coordinate '
            f'types ({listing}). The parts of one export share one preset, '
            'so this folder holds more than one export and they are not one '
            'asset. Publish each export from its own folder.')
    cs_type = next(iter(cs_types))
    logger.info('export coordinate type: %s (%s)',
                cs_type, coordinate_type_label(cs_type))
    if len(interpretations) > 1:
        raise PlacementError(
            'the selected meshes needed different readings of '
            f'transformToModel ({sorted(interpretations)}), which means they '
            'are not in a common frame. Refusing to place them together.')

    low = np.min([g.min(axis=0) for _, g in resolved], axis=0)
    high = np.max([g.max(axis=0) for _, g in resolved], axis=0)
    _assert_plausible_extent(resolved, low, high)
    anchor = (low + high) / 2.0

    from pyproj import Transformer
    to_geo = Transformer.from_crs(crs, 'EPSG:4326', always_xy=True)
    lon, lat = to_geo.transform(float(anchor[0]), float(anchor[1]))
    if not (np.isfinite(lon) and np.isfinite(lat)):
        raise PlacementError(
            f'anchor easting/northing {anchor[:2]} does not convert to '
            f'lon/lat under {crs}')

    depth_msl = float(anchor[2])
    if apply_geoid:
        height, separation = msl_to_ellipsoidal(
            depth_msl, float(lon), float(lat), geoid_model)
        model_used = geoid_model
    else:
        height, separation, model_used = depth_msl, 0.0, 'NONE'
        logger.warning(
            'GEOID CORRECTION DISABLED (--no-geoid). The mesh Z is a depth '
            'below the SEA SURFACE but ion will read it as a height above the '
            'WGS84 ELLIPSOID. The asset will be wrong by the local geoid '
            'undulation - measured at +4.5 m at Papahanaumokuakea, +15.9 m at '
            'Oahu, -27.1 m in the Gulf of Mexico and +72.7 m at this repo''s '
            'NA168 site. Use this only for a deliberately local-frame asset.')

    localised = [(obj, to_local_enu(g, (float(anchor[0]), float(anchor[1])),
                                    depth_msl))
                 for obj, g in resolved]
    extent = tuple(float(v) for v in (high - low))

    plan = {
        'crs': crs,
        'export_cs_type': cs_type,
        'export_cs_label': coordinate_type_label(cs_type),
        'interpretation': interpretations.pop(),
        'anchor_projected': [float(anchor[0]), float(anchor[1]), depth_msl],
        'lon': float(lon), 'lat': float(lat),
        'height_ellipsoidal_m': float(height),
        'depth_msl_m': depth_msl,
        'geoid_n_m': float(separation),
        'geoid_model': model_used,
        'extent_m': list(extent),
        'vertex_count': int(sum(len(g) for _, g in resolved)),
        'files': [str(o) for o, _ in resolved],
    }
    return plan, localised
