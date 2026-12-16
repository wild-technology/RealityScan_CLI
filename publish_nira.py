#!/usr/bin/env python3
"""Upload a RealityScan export to Nira as a photogrammetry asset.

RealityScan 2.2 has a built-in "Upload to Nira" (Share tab) but it is
GUI-only. The scripted path is Nira's official client
(github.com/NiraOfficial/niraclient) - NOTE it requires a Nira ENTERPRISE
plan; Individual/Professional accounts are browser-upload only. This wrapper
builds the recommended JSON file list (Nira's docs: image files auto-detect
unreliably, so every file is typed explicitly) and drives `nira.py`.

Nira format guidance for RealityScan (help.nira.app article 5591333681307):
OBJ, "Save mesh by parts: Yes", NO vertex colors, no vertex normals and no
normal maps, decimal-6 numbers, "Shifted project output" with matched
cartesian project/output CRS, the info file uploaded beside the mesh, at most
200 M triangles per asset and an OBJ under 2 GB. PLY point clouds are NOT
accepted (LAS/LAZ/E57 only) and point clouds must be part of the INITIAL
upload - they cannot be appended later.

An upload cannot be taken back cheaply, and nothing on Nira's side says a
mesh is in the wrong place, so this script REFUSES rather than warns. Each
refusal is something that reached, or would have reached, a published asset:

- The info file is `<model>.<ext>.rsInfo` in RealityScan 2.2. The old filter
  was `{'.rcinfo'}`, the RealityCapture spelling, so every upload silently
  left out the one file that carries the georeferencing.
- The sidecar's coordinate type decides whether the vertices mean anything.
  NA167 H2075 (2026-10-01) went out as type 0, RealityScan's local scene
  frame, under a valid UTM label; NA165 H2060 as type 3, Earth-centred, under
  a stale one. `modules.export_oracle` is run on every sidecar and any BLOCK
  stops the upload. A mesh must be type 2 with zero rotation and unit scale;
  a LAS/LAZ/E57 must be type 1, because a point-cloud reader takes its
  coordinates from the file and never opens the sidecar. A by-parts mesh
  has one sidecar per part (probe 2026-10-02), and each is checked.
- A right type under a right label can still be in the wrong place. Every
  NA167 alignment was georeferenced under zone 53 SOUTH, so every export of
  it sits at 84.3 S (FINDINGS 2026-10-02). The oracle names that case, and
  the refusal then carries the owner's two remedies instead of a re-export
  with this preset, which would only write the same offset again. A correct
  southern dive exported under the northern twin of its zone writes the
  same numbers; there the remedy IS a re-export, under the other twin, and
  the refusal leads with it unless the zone tag of --flight-log rules it
  out.
- The owner's remedy for NA167 (2026-10-03, option (A)) exports under zone
  53 SOUTH and RELABELS the result 53N with `modules.hemisphere_relabel`,
  which records the edit in `hemisphere_relabel.json`. Such a folder is
  verified under the code it was relabelled to and goes up with that
  provenance logged as a WARN; a file edited after the relabel is refused.
- Only textures the geometry references are uploaded. RealityScan writes an
  `_unwrap` page and a normal map per texture page whenever the preset does
  not switch them off (NA165, NA167), and nothing references the unwrap
  pages at all: 7 of the 21 texture files in an NA167 OBJ folder. The old
  list took every image in the folder.
- Nira's own limits (OBJ size, faces per asset, texture side) are checked
  here, where the remedy is a re-export, instead of after a multi-GB upload.
- One asset is ONE export of a model. ExportDeliverables.bat writes
  `<component>/obj`, `/fbx` and `/las` side by side, and pointing `--dir` at
  the component - the only way there was to get mesh and point cloud into
  one asset - listed the OBJ and the FBX of the same model together. So
  `--dir` is the one mesh folder and `--pointcloud-dir` adds the LAS.

There is no flag that bypasses a refusal. The remedy is always a re-export.

One-time setup:
    git clone https://github.com/NiraOfficial/niraclient
    py -3.13 niraclient/nira.py configure     (org admin API key)

Example:
    py -3.13 publish_nira.py --name "IN-401 hull" \
        --dir F:/na156_h2024_v2/exports/cluster_0_a2_c0/obj \
        --pointcloud-dir F:/na156_h2024_v2/exports/cluster_0_a2_c0/las \
        --crs epsg:32653 --flight-log F:/na156_h2024_v2/flight_log_53N.txt \
        --niraclient C:/tools/niraclient
"""
from __future__ import annotations

import argparse
import json
import logging
import mmap
import struct
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))

from modules import export_oracle  # noqa: E402
from modules.flight_logs import crs_for_flight_log  # noqa: E402
from modules.cesium_placement import (  # noqa: E402
    COORDINATE_TYPES, PlacementError, nav_envelope_from_flight_log,
)

logger = logging.getLogger('publish_nira')

GEOMETRY = {'.obj', '.fbx', '.dae', '.gltf', '.glb'}
MATERIAL = {'.mtl'}
TEXTURE = {'.jpg', '.jpeg', '.png', '.tiff', '.tif', '.bmp'}
SIDECAR = {'.rcinfo', '.rsinfo'}
POINTCLOUD = {'.las', '.laz', '.e57'}

# Nira's published limits for one photogrammetry asset. Module constants so
# that a change on Nira's side is one edit, and so the tests can lower them
# instead of writing a 2 GiB fixture.
NIRA_OBJ_MAX_BYTES = 2 * 1024 ** 3
NIRA_MAX_FACES = 200_000_000
NIRA_MAX_TEXTURE_SIDE = 32768

# The coordinate type each kind of file must have been exported with.
MESH_TYPE = '2'
POINTCLOUD_TYPE = '1'

# Stands in for a sidecar's own name while the refusals of a by-parts set
# are grouped; a file name cannot hold a NUL, so it never matches one.
_SIDECAR = '\x00sidecar\x00'

# The Nira profile is coordinate type 2. It carried type 3 (Earth-centred
# vertices) until the probe of 2026-10-02 saw a type 2, zero-rotation,
# by-parts OBJ write one sidecar per part with the offset in transformToModel
# (FINDINGS), which is the layout Nira asks for.
NIRA_MESH_PRESET = 'Metadata/ModelExportParamsOBJ_NiraParts.xml'
_PINNED = ('with the project and output coordinate systems pinned to the CRS '
           'of the dive (RS_PROJECT_CRS; ExportDeliverables.bat refuses a '
           'georeferenced export without it).')
MESH_REEXPORT = (
    f'Re-export the mesh with the Nira preset ({NIRA_MESH_PRESET}): OBJ by '
    'parts, coordinate type 2 "Shifted project output" '
    '(MvsExportcoordinatesystemtype=2), zero rotation, unit scale and the '
    'info file (MvsMeshExportInfoFile=true), ' + _PINNED)
POINTCLOUD_REEXPORT = (
    'Re-export the point cloud with '
    f'{export_oracle.POINTCLOUD_PRESET} (coordinate type 1 "Project '
    'output"), ' + _PINNED)


# --------------------------------------------------------------------------
# Image dimensions, from the header
# --------------------------------------------------------------------------

def _jpeg_size(handle) -> tuple[int, int]:
    """Walk the JPEG segments to the first frame header (SOFn)."""
    handle.seek(2)
    while True:
        byte = handle.read(1)
        if not byte:
            raise ValueError('the JPEG ends before any frame header')
        if byte != b'\xff':
            continue
        marker = handle.read(1)
        while marker == b'\xff':
            marker = handle.read(1)
        if not marker:
            raise ValueError('the JPEG ends before any frame header')
        code = marker[0]
        if code in (0x01, 0xD8) or 0xD0 <= code <= 0xD7:
            continue
        if code in (0xD9, 0xDA):
            raise ValueError('the JPEG has no frame header before its '
                             'image data')
        raw = handle.read(2)
        if len(raw) != 2:
            raise ValueError('the JPEG ends inside a segment header')
        length = struct.unpack('>H', raw)[0]
        # C4, C8 and CC share the SOF range but are a Huffman table, a
        # reserved code and an arithmetic-coding table.
        if 0xC0 <= code <= 0xCF and code not in (0xC4, 0xC8, 0xCC):
            frame = handle.read(5)
            if len(frame) != 5:
                raise ValueError('the JPEG ends inside its frame header')
            height, width = struct.unpack('>HH', frame[1:5])
            return width, height
        handle.seek(length - 2, 1)


def _tiff_size(handle, head: bytes) -> tuple[int, int]:
    """ImageWidth (256) and ImageLength (257) from the first IFD."""
    order = '<' if head[:2] == b'II' else '>'
    handle.seek(struct.unpack(order + 'I', head[4:8])[0])
    raw = handle.read(2)
    if len(raw) != 2:
        raise ValueError('the TIFF has no image directory')
    size: dict[int, int] = {}
    for _ in range(struct.unpack(order + 'H', raw)[0]):
        entry = handle.read(12)
        if len(entry) != 12:
            raise ValueError('the TIFF image directory is truncated')
        tag, kind = struct.unpack(order + 'HH', entry[:4])
        if tag not in (256, 257):
            continue
        if kind == 3:
            size[tag] = struct.unpack(order + 'H', entry[8:10])[0]
        elif kind == 4:
            size[tag] = struct.unpack(order + 'I', entry[8:12])[0]
        else:
            raise ValueError(f'TIFF tag {tag} has unexpected type {kind}')
    if 256 not in size or 257 not in size:
        raise ValueError('the TIFF image directory names no width/height')
    return size[256], size[257]


def image_size(path: Path) -> tuple[int, int]:
    """(width, height) of a PNG, JPEG, BMP or TIFF, read from its header.

    Nothing is decoded: a 16K page is 268 M pixels, and Pillow's ``open``
    raises its decompression-bomb error on exactly the oversized page this
    exists to find. The format is taken from the magic bytes, not from the
    extension. Raises ``ValueError`` when the header cannot be read - the
    caller refuses the file rather than uploading an image of unknown size.

    A width or height of zero is unreadable too. It is what a half-written
    page can read as, and "no side over the limit" let a 0 x 0 PNG into the
    list (review 2026-10-02).
    """
    try:
        width, height = _header_size(path)
    except struct.error as exc:
        raise ValueError(f'its header is cut short ({exc})') from exc
    if width < 1 or height < 1:
        raise ValueError(f'its header gives {width} x {height} pixels, '
                         'which is not the size of an image')
    return width, height


def _header_size(path: Path) -> tuple[int, int]:
    """The two size fields of an image header, exactly as stored."""
    with path.open('rb') as handle:
        head = handle.read(26)
        if head.startswith(b'\x89PNG\r\n\x1a\n'):
            if len(head) < 24 or head[12:16] != b'IHDR':
                raise ValueError('the PNG does not start with an IHDR chunk')
            return struct.unpack('>II', head[16:24])
        if head.startswith(b'\xff\xd8'):
            return _jpeg_size(handle)
        if head.startswith(b'BM'):
            if len(head) < 26:
                raise ValueError('the BMP header is truncated')
            if struct.unpack('<I', head[14:18])[0] == 12:
                return struct.unpack('<HH', head[18:22])
            width, height = struct.unpack('<ii', head[18:26])
            return abs(width), abs(height)
        if head[:4] in (b'II*\x00', b'MM\x00*'):
            return _tiff_size(handle, head)
    raise ValueError('it does not start with a PNG, JPEG, BMP or TIFF '
                     'header')


# --------------------------------------------------------------------------
# What to upload
# --------------------------------------------------------------------------

def _refuse_whole_and_parts(geometry: list[Path]) -> None:
    """Refuse a folder holding a model AND its by-parts copy.

    NA168 H2080's export folder held `<stem>.obj` beside nine
    `<stem>_0000000.obj` parts - two exports of one model. Uploading both
    submits the geometry twice (178,269 vertices whole, 180,002 in parts)
    and counts its faces twice against Nira's limit.
    """
    wholes = {(path.parent, path.stem.lower(), path.suffix.lower()): path
              for path in geometry
              if not export_oracle.PART_RE.match(path.stem)}
    for path in geometry:
        match = export_oracle.PART_RE.match(path.stem)
        if not match:
            continue
        whole = wholes.get((path.parent, match.group('stem').lower(),
                            path.suffix.lower()))
        if whole is not None:
            raise SystemExit(
                f'{path.parent} holds both {whole.name} and its by-parts '
                f'copy ({path.name}, ...): two exports of the same model. '
                'Uploading both would submit the geometry twice. Re-export '
                'into an empty folder - by parts, which is what Nira asks '
                'for - and publish that folder.')


def _refuse_repeated_exports(models: list[Path], noun: str,
                             advice: str) -> None:
    """Refuse one model present as more than one export.

    A model is its file stem with any by-parts suffix dropped, whatever the
    folder or format. `<component>/obj/c_0000000.obj` beside
    `<component>/fbx/c_0000000.fbx` is the same mesh twice - both were
    listed, as one asset, and only the OBJ's faces were counted - and so is
    `obj/m.obj` beside `obj_metric/m.obj`, which also puts one file name in
    the list twice (review 2026-10-02).
    """
    exports: dict[str, dict[tuple[Path, str], Path]] = {}
    for path in models:
        match = export_oracle.PART_RE.match(path.stem)
        stem = match.group('stem') if match else path.stem
        exports.setdefault(stem.casefold(), {}).setdefault(
            (path.parent, path.suffix.lower()), path)
    for found in exports.values():
        if len(found) > 1:
            listing = '; '.join(f'{path.name} in {parent}'
                                for (parent, _), path in found.items())
            raise SystemExit(
                f'the same {noun} is here as {len(found)} exports '
                f'({listing}). Uploading them as one asset submits it '
                f'{len(found)} times over. {advice}')


def _grouped(message: str, names: list[str]) -> str:
    """One finding as the first sidecar's, naming the others it holds for."""
    also = (f' (the same for {len(names) - 1} more: {", ".join(names[1:])})'
            if len(names) > 1 else '')
    return message.replace(_SIDECAR, names[0]) + also


def _verified_sidecars(models: list[Path], preset: Path | None,
                       pointcloud_preset: Path | None, crs: str | None,
                       nav_envelope: dict | None,
                       dive_crs: str | None = None) -> list[Path]:
    """The sidecar of every model, each one passed by the export oracle.

    The oracle is given no remedy of its own to print (`remedy=''`). Its
    mesh preset is the plain shifted one, not the by-parts Nira profile, and
    a refusal that named that file and then the Nira one - and offered the
    oracle's --allow-local, which this script does not have - answered
    "what do I do next" twice, differently (review 2026-10-02).

    A wrong-hemisphere BLOCK adds no re-export remedy either: its message
    says what to do for each cause it cannot rule out - export again under
    the other twin of the zone, or the owner's two remedies - and exporting
    again with this preset under the same CRS writes the same offset.
    ``dive_crs`` (the zone tag of --flight-log) is what tells those causes
    apart. One finding that every part of a by-parts set
    repeats (the NA167 hemisphere, eleven times over) is printed once, with
    the sidecars it holds for.
    """
    sidecars: dict[Path, None] = {}
    # (code, message with its sidecar's name taken out) -> the sidecars.
    blocks: dict[tuple[str, str], list[str]] = {}
    warnings: dict[tuple[str, str], list[str]] = {}
    remedies: dict[str, None] = {}
    for model in models:
        is_cloud = model.suffix.lower() in POINTCLOUD
        remedy = POINTCLOUD_REEXPORT if is_cloud else MESH_REEXPORT
        sidecar = export_oracle.find_sidecar(model)
        if sidecar is None:
            raise SystemExit(
                f'{model} has no .rsInfo sidecar. The sidecar is the only '
                'record of the coordinate system and frame of an export; '
                'without it Nira cannot place the model and this script '
                'cannot tell whether the vertices are georeferenced at all. '
                + remedy)
        if sidecar in sidecars:
            continue
        sidecars[sidecar] = None
        required = POINTCLOUD_TYPE if is_cloud else MESH_TYPE
        try:
            findings = export_oracle.verify_export(
                sidecar, pointcloud_preset if is_cloud else preset,
                expect_type=required, crs=crs, nav_envelope=nav_envelope,
                remedy='', dive_crs=dive_crs)
        except export_oracle.ExportOracleError as exc:
            raise SystemExit(str(exc)) from exc
        for finding in findings:
            if finding.severity == 'OK':
                continue
            key = (finding.code,
                   finding.message.replace(sidecar.name, _SIDECAR))
            if finding.severity == 'BLOCK':
                blocks.setdefault(key, []).append(sidecar.name)
                if finding.code != export_oracle.HEMISPHERE_CODE:
                    remedies[remedy] = None
            else:
                warnings.setdefault(key, []).append(sidecar.name)
    for (code, message), names in warnings.items():
        logger.warning('%s [%s] %s', names[0], code,
                       _grouped(message, names))
    # Each sidecar passed on its own label; the files of one asset also have
    # to name ONE coordinate system and sit at one site.
    for sidecar, finding in export_oracle.agreement_findings(list(sidecars)):
        blocks.setdefault((finding.code, finding.message), []).append(
            sidecar.name)
    # A relabelled export (modules.hemisphere_relabel - NA167's remedy (A),
    # owner decision 2026-10-03) goes up with its provenance said out loud:
    # its labels were edited after RealityScan wrote them, and nothing in
    # the asset itself would say so. One edited after its relabel, or added
    # to a relabelled folder, does not go up at all
    # (export_oracle.relabel_findings).
    for path, finding in export_oracle.relabel_findings(list(sidecars)):
        if finding.severity == 'BLOCK':
            blocks.setdefault((finding.code, finding.message), []).append(
                path.name)
        elif finding.severity == 'WARN':
            logger.warning('%s [%s] %s', path.name, finding.code,
                           finding.message)
    if blocks:
        lines = [f'  [{code}] {_grouped(message, names)}'
                 for (code, message), names in blocks.items()]
        checks = sum(len(names) for names in blocks.values())
        raise SystemExit(
            'refusing to upload: the export oracle blocked '
            f'{checks} check(s). A mesh must be coordinate type '
            f'{MESH_TYPE} "{COORDINATE_TYPES[MESH_TYPE]}" with zero rotation '
            'and unit scale; a point cloud must be coordinate type '
            f'{POINTCLOUD_TYPE} "{COORDINATE_TYPES[POINTCLOUD_TYPE]}".\n'
            + '\n'.join([*lines, *remedies]))
    return list(sidecars)


def _obj_companions(obj: Path) -> tuple[int, list[Path], list[Path]]:
    """(faces, material files, textures) an OBJ actually references.

    The textures are those of the materials the OBJ USES (`usemtl`), read
    from the `.mtl` files it names (`mtllib`). A reference that does not
    resolve is refused: Nira would take the upload and show grey geometry.
    """
    census = export_oracle.obj_census(obj)
    if census.faces == 0:
        raise SystemExit(
            f'{obj} holds no faces. RealityScan exits 0 on an export that '
            'wrote nothing useful; this is not a mesh to publish. '
            + MESH_REEXPORT)
    defined: dict[str, dict[str, Path]] = {}
    for library in census.mtllibs:
        if not library.is_file():
            raise SystemExit(
                f'{obj.name} names the material file {library.name} '
                f'(mtllib), which is not in {obj.parent}. The export is '
                'incomplete or was copied without its companions. '
                + MESH_REEXPORT)
        defined.update(export_oracle.mtl_textures(library))
    textures: dict[Path, None] = {}
    for material in census.materials:
        if material not in defined:
            raise SystemExit(
                f'{obj.name} uses material "{material}" (usemtl), which no '
                'material file it names defines. The export is incomplete. '
                + MESH_REEXPORT)
        for texture in defined[material].values():
            if not texture.is_file():
                raise SystemExit(
                    f'material "{material}" of {obj.name} names the texture '
                    f'{texture.name}, which is not in {texture.parent}. The '
                    'export is incomplete or was copied without its '
                    'textures. ' + MESH_REEXPORT)
            textures[texture] = None
    if not textures:
        logger.warning('%s references no texture; it uploads as untextured '
                       'geometry', obj.name)
    return census.faces, list(census.mtllibs), list(textures)


def _textures_named_in(geometry: Path, candidates: list[Path]) -> list[Path]:
    """The candidate textures whose file name occurs inside a geometry file.

    FBX and DAE name their external images by file name inside the file
    itself, so a byte search is the stdlib way to ask what they reference
    without parsing either format. A DAE stores the name as a URI, so the
    percent-encoded spelling is searched for as well.

    The search can only say yes. When textures sit beside the mesh and it
    finds NONE of them, the answer is not "untextured" but "cannot tell",
    and that is refused: the mesh used to be listed alone, with the pages
    dropped at INFO level (review 2026-10-02).
    """
    if not candidates:
        logger.warning('%s references no texture; it uploads as untextured '
                       'geometry', geometry.name)
        return []
    with geometry.open('rb') as handle, \
            mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as view:
        named = [texture for texture in candidates
                 if view.find(texture.name.encode('utf-8')) != -1
                 or view.find(quote(texture.name).encode('ascii')) != -1]
    if not named:
        shown = ', '.join(texture.name for texture in candidates[:3])
        raise SystemExit(
            f'{geometry.name} names none of the {len(candidates)} texture '
            f'file(s) beside it ({shown}, ...). Its references are found by '
            'searching the file for those names, so either the textures '
            'belong to another model or the file spells them in a way the '
            'search does not see; uploading the mesh alone would show grey '
            'geometry and say nothing. Publish the OBJ export of this '
            'model, whose references are read from its .mtl. '
            + MESH_REEXPORT)
    return named


def _gltf_document(model: Path) -> dict:
    """The JSON of a `.gltf`, or of the first chunk of a `.glb`."""
    with model.open('rb') as handle:
        if model.suffix.lower() == '.glb':
            head = handle.read(20)
            if (len(head) != 20 or head[:4] != b'glTF'
                    or head[16:] != b'JSON'):
                raise ValueError('it does not start with a GLB header and '
                                 'a JSON chunk')
            raw = handle.read(struct.unpack('<I', head[12:16])[0])
        else:
            raw = handle.read()
    document = json.loads(raw.decode('utf-8'))
    if not isinstance(document, dict):
        raise ValueError('its JSON is not an object')
    return document


def _gltf_companions(model: Path) -> tuple[list[Path], list[Path]]:
    """(buffer files, image files) a glTF names outside itself.

    Read from the JSON, which is the format's own list of what it needs:
    `buffers[].uri` and `images[].uri`, percent-decoded, relative to the
    model. The `.bin` buffer holds the geometry, and it used to be left out
    of the list with nothing said, which is an asset that cannot load
    (review 2026-10-02). Entries with no `uri`, or a `data:` one, are inside
    the file already. A reference that does not resolve is refused.
    """
    try:
        document = _gltf_document(model)
    except (ValueError, struct.error, OSError) as exc:
        raise SystemExit(
            f'cannot read {model} as glTF: {exc}. What it references is '
            'unknown, so it would be uploaded blind. ' + MESH_REEXPORT
        ) from exc
    found: dict[str, dict[Path, None]] = {'buffers': {}, 'images': {}}
    for kind, files in found.items():
        entries = document.get(kind)
        for entry in entries if isinstance(entries, list) else []:
            uri = entry.get('uri') if isinstance(entry, dict) else None
            if not isinstance(uri, str) or uri.startswith('data:'):
                continue
            target = model.parent / unquote(uri)
            if not target.is_file():
                raise SystemExit(
                    f'{model.name} names "{uri}" under {kind}, which is not '
                    f'in {model.parent}. The export is incomplete or was '
                    'copied without its companions. ' + MESH_REEXPORT)
            files[target] = None
    return list(found['buffers']), list(found['images'])


def _fbx_faces(fbx: Path) -> int | None:
    """The polygons of a binary FBX, or None when they cannot be counted."""
    try:
        return export_oracle.fbx_census(fbx).faces
    except ValueError as exc:
        logger.warning('%s: %s', fbx.name, exc)
        return None


def _refuse_empty_cloud(cloud: Path) -> None:
    """Refuse a point cloud that holds nothing, or less than it declares.

    The empty-file refusal used to cover meshes only, and a zero-byte LAS
    beside a valid type 1 sidecar was listed for upload (review 2026-10-02).
    It costs more than an empty mesh does: a point cloud cannot be added to
    a Nira asset afterwards, so the whole asset has to be made again.
    """
    again = ('A point cloud cannot be added to a Nira asset later, so an '
             'empty one costs the whole asset. ' + POINTCLOUD_REEXPORT)
    if cloud.stat().st_size == 0:
        raise SystemExit(
            f'{cloud} is empty. RealityScan exits 0 on an export that wrote '
            f'nothing; this is not a point cloud to publish. {again}')
    if cloud.suffix.lower() not in ('.las', '.laz'):
        return
    try:
        points = export_oracle.las_point_count(cloud)
    except ValueError as exc:
        raise SystemExit(
            f'{cloud} is not a complete point cloud: {exc}. {again}') from exc
    if points == 0:
        raise SystemExit(
            f'the header of {cloud} declares zero points. RealityScan exits '
            f'0 on an export that wrote nothing useful. {again}')


def build_file_list(directory: Path, *, preset: Path | None = None,
                    pointcloud_preset: Path | None = None,
                    crs: str | None = None,
                    nav_envelope: dict | None = None,
                    pointcloud_dir: Path | None = None,
                    dive_crs: str | None = None) -> list[dict]:
    """The typed file list for one Nira asset, or SystemExit.

    `directory` is the folder of ONE mesh export. `pointcloud_dir`, when
    given, is a second folder whose LAS/LAZ/E57 files and sidecars join the
    asset; nothing else is taken from it.

    Order of the checks is cheapest first: the sidecars decide most refusals
    without opening a mesh, and a deliverable OBJ is hundreds of MB.
    """
    files = export_oracle.export_files(directory)
    geometry = [p for p in files if p.suffix.lower() in GEOMETRY]
    clouds = [p for p in files if p.suffix.lower() in POINTCLOUD]
    if pointcloud_dir is not None:
        added = [p for p in export_oracle.export_files(pointcloud_dir)
                 if p.suffix.lower() in POINTCLOUD]
        if not added:
            raise SystemExit(
                f'no LAS, LAZ or E57 point cloud under {pointcloud_dir} '
                '(--pointcloud-dir). Nira takes no other point-cloud '
                'format, and a point cloud cannot be added to the asset '
                'later. ' + POINTCLOUD_REEXPORT)
        # A cloud reached through both folders is listed once.
        listed = {p.resolve() for p in clouds}
        clouds += [p for p in added if p.resolve() not in listed]
    if not geometry and not clouds:
        raise SystemExit(f'no geometry or point cloud found under {directory}')

    _refuse_whole_and_parts(geometry)
    _refuse_repeated_exports(
        geometry, 'model',
        'Pass --dir the ONE mesh folder to publish (OBJ by parts is what '
        'Nira asks for) and name the folder that holds the point cloud with '
        '--pointcloud-dir.')
    _refuse_repeated_exports(
        clouds, 'point cloud',
        'Keep one export of the point cloud and pass the folder that holds '
        'it (--pointcloud-dir).')
    # Before the oracle: it now reads a type 1 cloud's coordinates from the
    # LAS header, and "cannot read the coordinates" is a worse answer for an
    # empty file than "this is empty, and it costs the whole asset".
    for cloud in clouds:
        _refuse_empty_cloud(cloud)
    sidecars = _verified_sidecars(geometry + clouds, preset,
                                  pointcloud_preset, crs, nav_envelope,
                                  dive_crs)

    for model in geometry:
        size = model.stat().st_size
        if size == 0:
            raise SystemExit(
                f'{model} is empty. RealityScan exits 0 on an export that '
                'wrote nothing; this is not a mesh to publish. '
                + MESH_REEXPORT)
        if model.suffix.lower() == '.obj' and size >= NIRA_OBJ_MAX_BYTES:
            raise SystemExit(
                f'{model.name} is {size / 1024 ** 3:.2f} GiB; Nira takes an '
                f'OBJ under {NIRA_OBJ_MAX_BYTES / 1024 ** 3:g} GiB. Export '
                'the mesh by parts (MvsMeshExportByParts=1) so that no one '
                'file reaches the limit, or simplify the model first. '
                + MESH_REEXPORT)

    faces = 0
    materials: dict[Path, None] = {}
    textures: dict[Path, None] = {}
    for model in geometry:
        suffix = model.suffix.lower()
        count = None
        if suffix == '.obj':
            count, libraries, used = _obj_companions(model)
            materials.update(dict.fromkeys(libraries))
        elif suffix in ('.gltf', '.glb'):
            buffers, used = _gltf_companions(model)
            materials.update(dict.fromkeys(buffers))
        else:
            used = _textures_named_in(
                model, [p for p in files if p.parent == model.parent
                        and p.suffix.lower() in TEXTURE])
            if suffix == '.fbx':
                count = _fbx_faces(model)
        if count is None:
            logger.warning(
                '%s: faces NOT counted against the %d-face limit - only an '
                'OBJ and a binary FBX are counted', model.name,
                NIRA_MAX_FACES)
        else:
            faces += count
        textures.update(dict.fromkeys(used))
    if faces > NIRA_MAX_FACES:
        raise SystemExit(
            f'the meshes under {directory} hold {faces:,} faces; Nira '
            f'takes at most {NIRA_MAX_FACES:,} per asset. Simplify the '
            'model to fit, or publish it as more than one asset. '
            + MESH_REEXPORT)

    for texture in textures:
        try:
            width, height = image_size(texture)
        except (ValueError, OSError) as exc:
            raise SystemExit(
                f'cannot read the pixel size of {texture}: {exc}. The file '
                'is truncated or is not an image Nira takes (JPG is '
                'preferred), so it would be uploaded blind. '
                + MESH_REEXPORT) from exc
        if max(width, height) > NIRA_MAX_TEXTURE_SIDE:
            raise SystemExit(
                f'{texture.name} is {width} x {height} pixels; Nira takes '
                f'textures up to {NIRA_MAX_TEXTURE_SIDE} on a side. Lower '
                'the maximal texture resolution of the unwrap '
                '(unwrapMaxTexResolution, 16384 is the deliverable setting) '
                'and re-texture before exporting again. ' + MESH_REEXPORT)

    # `materials` are the untyped companions: .mtl files, and the buffers a
    # glTF keeps its geometry in.
    typed = {**dict.fromkeys(geometry, None), **dict.fromkeys(clouds, None),
             **dict.fromkeys(materials, None),
             **dict.fromkeys(sidecars, None),
             **dict.fromkeys(textures, 'image')}
    # From `typed`, not from the directory listing: a material file may name
    # a texture in another folder, and what the geometry references is what
    # goes up.
    entries: list[dict] = []
    for path in sorted(typed):
        entry = {'path': str(path)}
        if typed[path]:
            entry['type'] = typed[path]
        entries.append(entry)

    left_out = [p for p in files if p not in typed
                and p.suffix.lower() in TEXTURE | MATERIAL | SIDECAR]
    if left_out:
        logger.info(
            'not uploading %d file(s) that no uploaded geometry references '
            '(unwrap pages, unreferenced normal maps, stray sidecars): %s',
            len(left_out), ', '.join(p.name for p in left_out))
    if any(p.suffix.lower() == '.ply' for p in files):
        logger.warning('PLY files under %s are not uploaded: Nira takes '
                       'point clouds as LAS, LAZ or E57 only', directory)
    return entries


def _ascii(text: str) -> str:
    """The cp1252 console raises on a character it cannot encode."""
    return text.encode('ascii', 'backslashreplace').decode('ascii')


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--name', required=True, help='Nira asset name')
    parser.add_argument('--dir', required=True,
                        help='the folder of ONE mesh export (obj/ from '
                             'ExportDeliverables)')
    parser.add_argument('--pointcloud-dir', default=None,
                        help='a second folder whose LAS/LAZ/E57 joins the '
                             'asset (las/ from ExportDeliverables); a point '
                             'cloud cannot be added to an asset later')
    parser.add_argument('--niraclient', default=None,
                        help='path to a checkout of NiraOfficial/niraclient '
                             '(required unless --dry-run)')
    parser.add_argument('--wait', type=int, default=0,
                        help='seconds to wait for server-side processing '
                             '(0 = do not wait)')
    parser.add_argument('--preset', default=None,
                        help='the params XML the mesh was exported with; the '
                             'sidecar echo is compared against it')
    parser.add_argument('--pointcloud-preset', default=None,
                        help='the params XML the LAS/LAZ/E57 was exported '
                             'with')
    parser.add_argument('--crs', default=None,
                        help='the CRS of the dive (epsg:NNNNN); the sidecar '
                             'must name it')
    parser.add_argument('--flight-log', default=None,
                        help="the dive's flight log; the mesh offset must "
                             'fall inside its envelope')
    parser.add_argument('--dry-run', action='store_true',
                        help='run every check, print the file list and the '
                             'command, upload nothing (needs no niraclient)')
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    args = _parser().parse_args(argv)

    nira_py = Path(args.niraclient) / 'nira.py' if args.niraclient else None
    if not args.dry_run and (nira_py is None or not nira_py.is_file()):
        raise SystemExit(
            f'nira.py not found at {nira_py or "--niraclient (not given)"}. '
            'Clone github.com/NiraOfficial/niraclient and run "nira.py '
            'configure" first (requires a Nira Enterprise plan API key), '
            'or pass --dry-run to see what would be uploaded.')

    directory = Path(args.dir)
    if not directory.is_dir():
        raise SystemExit(f'not a directory: {directory}')
    pointcloud_dir = Path(args.pointcloud_dir) if args.pointcloud_dir else None
    if pointcloud_dir is not None and not pointcloud_dir.is_dir():
        raise SystemExit(f'not a directory: {pointcloud_dir} '
                         '(--pointcloud-dir)')

    nav_envelope = None
    if args.flight_log:
        try:
            nav_envelope = nav_envelope_from_flight_log(Path(args.flight_log))
        except (OSError, PlacementError) as exc:
            raise SystemExit(
                f'--flight-log {args.flight_log} cannot be used: {exc}. '
                "Pass the dive's zone-tagged flight log.") from exc

    entries = build_file_list(
        directory,
        preset=Path(args.preset) if args.preset else None,
        pointcloud_preset=(Path(args.pointcloud_preset)
                           if args.pointcloud_preset else None),
        crs=args.crs, nav_envelope=nav_envelope,
        pointcloud_dir=pointcloud_dir,
        dive_crs=crs_for_flight_log(args.flight_log))
    payload = json.dumps(entries, indent=2)
    logger.info('%d file(s) for asset %r', len(entries), args.name)

    cmd = [sys.executable, str(nira_py or Path('<niraclient>') / 'nira.py'),
           'asset', 'create', args.name, 'photogrammetry']
    if args.wait:
        cmd += ['--wait-for-asset-processing', str(args.wait)]

    if args.dry_run:
        print(payload)
        print(_ascii('command: ' + ' '.join(cmd) + ' < filelist.json'))
        if nira_py is None or not nira_py.is_file():
            print('note: nira.py is not installed at that path; a real run '
                  'needs --niraclient pointing at a niraclient checkout')
        return 0

    proc = subprocess.run(cmd, input=payload, text=True,
                          capture_output=True)
    if proc.stdout:
        logger.info('%s', proc.stdout.strip())
    if proc.returncode != 0:
        logger.error('niraclient failed (%d):\n%s', proc.returncode,
                     proc.stderr.strip())
        return proc.returncode
    return 0


if __name__ == '__main__':
    sys.exit(main())
