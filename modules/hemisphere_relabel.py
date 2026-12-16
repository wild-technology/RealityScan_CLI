#!/usr/bin/env python3
"""Relabel an export from one hemisphere of its UTM zone to the other.

THE INCIDENT. Every NA167 H2075 alignment was georeferenced in UTM zone 53
SOUTH: the cameras' 53N flight-log numbers were imported under a ``+south``
coordinate system, so RealityScan placed the survey at 84.3 S and every
export pinned to the dive's real CRS (epsg:32653) carries a northing exactly
10,000,000 m low (FINDINGS 2026-10-02 [NA167 H2075]). On 2026-10-03 the
owner chose remedy (A): export with the project and output coordinate
systems pinned to EPSG:32753 - the other hemisphere's twin of the dive's
zone, the one the survey was imported under - and RELABEL the result
EPSG:32653. Exported under 32753 the files hold exactly the nav's numbers
(relabel proof 2026-10-03: component 048's type 2 offset is east
383676.588, north 627054.066, Z -1246.136, inside the flight log); labelled
32653 they sit at the site, 5.67 N 133.95 E. Easting and northing are exact
- the two hemispheres of a zone are one transverse Mercator projection with
false northings 10,000,000 m apart - and heights are unchanged.

WHAT IS EDITED. The labels, and nothing else:

- each ``.rsInfo`` / ``.rcInfo`` sidecar: the three label forms of its
  ``<Model>`` tag - the name (``globalCoordinateSystemName``), the PROJ
  string (``globalCoordinateSystem``: an attribute under 32653, a child
  element under 32753) and the WKT (``globalCoordinateSystemWkt``) - at
  text level, every other byte identical: the ``transformToModel`` with its
  ``-0``, the ``<ModelExport>`` echo, the attribute order, element or
  attribute form as found. The new strings are what RealityScan writes for
  the target code: from its own ``epsg.xml`` (read-only), or from a sidecar
  RealityScan exported natively under that code (``--labels-from``).
- each ``.las``: the GeoTIFF false northing of its LASF_Projection records,
  8 bytes in place, located through the GeoKeyDirectory (key 3083 -> its
  GeoDoubleParams index), and only in the layout RealityScan was seen to
  write (:func:`las_label`). OBJ, FBX and PLY files carry no coordinate
  system at all; their sidecars do.

THE RULES. The sidecar is what the export oracle treats as RealityScan's own
record, so editing it is sanctioned only through this tool, only on the
owner's explicit request (``--reason`` on the command line, or
``--reason-env`` naming the variable that holds it - never a default), and
every doubt is a refusal that leaves nothing changed:

- ``from`` and ``to`` are the two hemisphere twins of ONE WGS 84 UTM zone
  (326zz <-> 327zz);
- every sidecar under DIR declares ``from`` in all three label forms and is
  coordinate type 1 or 2 (type 0 is RealityScan's local scene frame and 3
  is Earth-centred: relabelling either places nothing);
- a directory where some files say ``from`` and some ``to`` is refused, and
  the refusal says how to recover;
- an export that, read as labelled, is a real place - inside the area of
  use of ``from`` - may be a correct survey; relabelling it would move it
  10,000 km to a position every later check accepts
  (``cesium_placement.HEMISPHERE_CAUSES``). It is refused unless a
  zone-tagged flight log says the dive is in ``to``, and a flight log that
  names ``from`` is always a refusal;
- the dive's flight log is REQUIRED (``--flight-log``; ``nav_envelope`` in
  the library): the remedy's premise is that the twin export holds the
  nav's own numbers, and only the nav envelope can show it. An
  area-of-use test cannot catch a wrong ZONE (FINDINGS 2026-10-02): a
  typo of ``--relabel-to epsg:32654`` for the zone 53 dive relabelled and
  verified clean with no log, the deliverable 600 km east of the site
  (review 2026-10-03);
- the result is judged by ``modules.export_oracle`` under ``to`` and the
  padded nav envelope BEFORE a byte is written and again after - a LAS
  with its patched false northing, which the oracle holds to the
  sidecar's labels; a failure after writing rolls every file back
  byte-identically.

THE RECORD. ``DIR/hemisphere_relabel.json``: who asked and why
(``--reason``), when (passed in by the caller - the CLI reads the clock,
the library never does), from and to, where the labels came from, and every
file with its sha256 before and after and the exact strings (or LAS bytes)
replaced, so ``--undo`` restores byte-identical originals with no backup
copy of any file. The export oracle reads it (``relabel_findings``): a
relabelled directory still verifies, with one ``relabelled-hemisphere``
WARN naming the record, and a file that no longer matches it is a BLOCK.

    python -m modules.hemisphere_relabel DIR --from epsg:32753 --to epsg:32653
        (--reason TEXT | --reason-env NAME) --flight-log TXT
        [--labels-from RSINFO] [--epsg-xml XML] [--dry-run] [--json]
    python -m modules.hemisphere_relabel DIR --undo [--json]

``--undo`` also removes this tool's own leftover temporary files
(``*.rsInfo.relabel-tmp``, ``hemisphere_relabel.json.relabel-tmp``) where a
run died between writing one and moving it into place - with or without a
record, so a relabel refused for such a leftover is never a dead end.

``--reason-env NAME`` reads the reason from that environment variable:
ExportDeliverables.bat passes ``RS_EXPORT_RELABEL_REASON`` by NAME, so the
owner's text never crosses a cmd command line, where a double quote in it
would end the quoting and expose the rest to cmd (CONTRIBUTING.md hard rule 8).

Exit codes: 0 relabelled and verified (or already relabelled: an idempotent
no-op that says so; or undone), 2 refused with nothing left changed - a
file that cannot be read while the relabel is planned included - 4 usage.
1 only when a rollback itself failed, or left a temporary file of this
tool behind: the record then still says ``in-progress`` (or is gone, if
nothing else was changed), the message names every file's state, and
``--undo`` finishes the job.

:func:`preflight` asks, before an export, whether a relabel between two
codes could run on this machine at all (codes, packages, labels), so an
export driver refuses before the boot rather than after hours of export.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import importlib
import json
import logging
import os
import re
import struct
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from . import cesium_placement as cp
from . import export_oracle as eo
from .flight_logs import crs_for_flight_log

EXIT_OK = 0
EXIT_ROLLBACK_FAILED = 1
EXIT_REFUSED = 2
EXIT_USAGE = 4

TOOL = 'modules.hemisphere_relabel'
RECORD_NAME = 'hemisphere_relabel.json'
RECORD_VERSION = 1
STATUS_IN_PROGRESS = 'in-progress'
STATUS_COMPLETE = 'complete'
STATUS_UNDONE = 'undone'
_STATUSES = (STATUS_IN_PROGRESS, STATUS_COMPLETE, STATUS_UNDONE)

# The incident, and the decision that sanctions this TOOL - not any one
# folder. A record states it so a published asset's provenance points at the
# evidence; why THIS folder was relabelled is the record's reason, given by
# whoever asked. It used to read as the NA167 decision itself, which every
# record of any later dive would then have carried as its own (review
# 2026-10-03).
FINDING = 'docs/log/FINDINGS.md 2026-10-02 [NA167 H2075]'
SANCTION = ('relabelling is sanctioned only through ' + TOOL + ', by owner '
            'decision 2026-10-03 made for NA167 H2075 (remedy (A) of '
            + FINDING + ': export under the UTM twin, relabel to the real '
            'CRS); why this folder was relabelled is the reason recorded '
            'with it')

# A sidecar (and the record) is written beside itself under this name and
# moved over the original (os.replace), so it is never half-written. One
# left behind means a run died between the two steps; the original is
# untouched then, so a leftover is never the only copy of anything and
# --undo removes it (_strays).
_TMP_SUFFIX = '.relabel-tmp'

# The three labels of a sidecar's <Model> tag: key -> XML name.
LABEL_NAMES = {
    'name': 'globalCoordinateSystemName',
    'proj': 'globalCoordinateSystem',
    'wkt': 'globalCoordinateSystemWkt',
}

# Model formats whose coordinate system lives in the sidecar ALONE: an OBJ,
# FBX or PLY holds vertices and no CRS (export-frame probe 2026-10-02,
# relabel proof 2026-10-03). A LAS carries one of its own, which
# :func:`las_label` patches. Every other format may carry a CRS this tool
# has never seen RealityScan write, so it is refused rather than half done.
_SIDECAR_ONLY = frozenset({'.obj', '.fbx', '.ply'})
_LAS = '.las'

# The LAS layout RealityScan 2.2 writes (relabel proof 2026-10-03 under
# epsg:32753, export-frame probe a_las_t1_r0 under epsg:32653, read with
# struct): version 1.2, two LASF_Projection VLRs - a GeoKeyDirectory (34735)
# and a GeoDoubleParams array (34736) - and NO ascii params, holding a
# USER-DEFINED transverse Mercator, never an EPSG projected code:
#   1024 GTModelType 1 (projected)      2048 GeographicType 4326 (WGS 84)
#   3072 ProjectedCSType 32767 (user)   3074 Projection 32767 (user)
#   3075 ProjCoordTrans 1 (TM)          3076 ProjLinearUnits 9001 (metre)
#   3080 NatOriginLong -> doubles[1] 135.0    3081 NatOriginLat -> [0] 0.0
#   3082 FalseEasting -> [3] 500000.0         3092 ScaleAtNatOrigin -> [2]
#   3083 FalseNorthing -> [4] 10000000.0 under 53S, 0.0 under 53N
# Nothing else in the georeferencing differs between the two. The point
# records are not touched: exported under 32753 they already hold the
# nav's numbers (header offset north 627053.84), which is what exporting
# under the twin is for.
_GEO_DIRECTORY = 34735
_GEO_DOUBLES = 34736
_USER_DEFINED = 32767
_TM_SHORTS = {1024: 1, 2048: 4326, 3074: _USER_DEFINED, 3075: 1, 3076: 9001}
_TM_DOUBLES = (3080, 3081, 3082, 3083, 3092)
_TM_KEYS = frozenset(_TM_SHORTS) | {3072} | frozenset(_TM_DOUBLES)
_FALSE_NORTHING_KEY = 3083
# "If RealityScan ever writes one": an EPSG ProjectedCSTypeGeoKey is patched
# from one twin to the other, and only beside keys that say nothing else
# about the projection (raster type, geographic type, linear units).
_EPSG_KEYS = frozenset({1024, 1025, 2048, 3072, 3076})

_CHUNK = 8 * 1024 * 1024


class RelabelError(RuntimeError):
    """A relabel (or an undo) that is refused, or cannot be asked for.

    ``usage`` marks arguments that do not describe a relabel at all - the
    CLI's exit 4; everything else is a refusal of the directory as it
    stands (exit 2). Either way nothing has been changed when it is raised.
    """

    def __init__(self, message: str, *, usage: bool = False) -> None:
        super().__init__(message)
        self.usage = usage


# --------------------------------------------------------------------------
# The two codes
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Twin:
    """One WGS 84 UTM zone in one hemisphere: EPSG 326zz (north) or 327zz."""

    code: int
    zone: int
    north: bool

    @property
    def epsg(self) -> str:
        return f'EPSG:{self.code}'

    @property
    def hemisphere(self) -> str:
        return 'N' if self.north else 'S'

    @property
    def false_northing(self) -> float:
        return 0.0 if self.north else cp.UTM_SOUTH_FALSE_NORTHING_M

    @property
    def central_meridian(self) -> float:
        return -183.0 + 6.0 * self.zone


def parse_code(text: str, flag: str = 'the code') -> int:
    """``'epsg:32753'`` (any case) -> 32753; anything else is a usage
    error: this tool takes the codes as the export drivers do."""
    match = re.fullmatch(r'\s*epsg:(\d+)\s*', text or '', re.IGNORECASE)
    if not match:
        raise RelabelError(
            f'{flag} "{text}" is not an EPSG code as authority:id (for '
            'example epsg:32753).', usage=True)
    return int(match.group(1))


def utm_twin(code: int) -> Twin | None:
    """The WGS 84 UTM zone an EPSG code is, or None."""
    if 32601 <= code <= 32660:
        return Twin(code, code - 32600, True)
    if 32701 <= code <= 32760:
        return Twin(code, code - 32700, False)
    return None


def twins(from_code: int, to_code: int) -> tuple[Twin, Twin]:
    """(source, target) when they are the two hemispheres of one WGS 84 UTM
    zone; RelabelError otherwise. Nothing else is a relabel: between two
    zones, or two datums, the numbers themselves would have to change."""
    src, dst = utm_twin(from_code), utm_twin(to_code)
    if src is None or dst is None or src.zone != dst.zone \
            or src.north == dst.north:
        raise RelabelError(
            f'EPSG:{from_code} -> EPSG:{to_code} is not a hemisphere relabel. '
            'Only the two hemisphere twins of ONE WGS 84 UTM zone (EPSG '
            '32601-32660 north, 32701-32760 south, same zone number) share '
            'every number but the false northing, so only between them does '
            'a change of label leave the coordinates exact. For NA167 H2075 '
            'that is --from epsg:32753 --to epsg:32653 '
            f'({FINDING}). Anything else needs a re-export under the right '
            'coordinate system.')
    return src, dst


def twin_crs(crs: str) -> str:
    """The other hemisphere's twin of a WGS 84 UTM code, spelt as the
    export drivers pin it: ``'epsg:32653'`` -> ``'epsg:32753'``.

    For the export driver's ``--relabel-to``: the dive's real code is given,
    the export is pinned to its twin (the code the survey was imported
    under, NA167's 53S), and this tool relabels the result back. RelabelError
    (usage) for anything that is not a WGS 84 UTM code."""
    twin = utm_twin(parse_code(crs))
    if twin is None:
        raise RelabelError(
            f'{crs} is not a WGS 84 UTM code (EPSG 32601-32660 or '
            '32701-32760), so it has no hemisphere twin to export under.',
            usage=True)
    return f'epsg:{twin.code + (100 if twin.north else -100)}'


# --------------------------------------------------------------------------
# Labels in a sidecar
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Label:
    """One label of a sidecar's ``<Model>`` tag, where and how it is
    written: ``raw`` is the text between the quotes or the tags, as it
    stands in the file (escaped), at bytes ``start``..``end``."""

    key: str
    form: str      # 'attribute' | 'element'
    raw: bytes
    value: str
    start: int
    end: int


_MODEL_OPEN = re.compile(rb'<Model(?=[\s/>])')
_MODEL_CLOSE = b'</Model>'
_ATTRIBUTE = re.compile(
    rb'(\s+)([A-Za-z_][\w.:-]*)(\s*=\s*)(?:"([^"]*)"|\'([^\']*)\')')
_TAG_END = re.compile(rb'\s*(/?)>')
_ENTITY = re.compile(r'&(#x[0-9A-Fa-f]+|#[0-9]+|amp|lt|gt|quot|apos);')
_NAMED = {'amp': '&', 'lt': '<', 'gt': '>', 'quot': '"', 'apos': "'"}


def _unescape(raw: str) -> str:
    def entity(match):
        name = match.group(1)
        if name.startswith('#x'):
            return chr(int(name[2:], 16))
        if name.startswith('#'):
            return chr(int(name[1:]))
        return _NAMED[name]
    if '&' in _ENTITY.sub('', raw):
        raise ValueError('a bare "&" that is no XML entity')
    return _ENTITY.sub(entity, raw)


def _escape(value: str, form: str) -> str:
    """How RealityScan escapes a label: quotes raw in element text (the WKT
    is written ``PROJCS["WGS_1984_UTM_Zone_53S",...`` inside its element),
    and - by XML - as ``&quot;`` inside an attribute."""
    text = value.replace('&', '&amp;').replace('<', '&lt;').replace('>',
                                                                    '&gt;')
    return text.replace('"', '&quot;') if form == 'attribute' else text


def read_labels(data: bytes, where: str = 'the sidecar') -> dict[str, Label]:
    """The three labels of a sidecar's ``<Model>`` tag, each with its exact
    byte span, in attribute or element form.

    The span is what a relabel replaces, so the file is read exactly, not
    leniently: one ``<Model>`` start tag and one ``</Model>``, attributes in
    double quotes, a label element with no attributes, each label written
    once in one form, escaped the way RealityScan escapes it. Anything else
    raises RelabelError - a sidecar this reader does not know byte for byte
    is not one to edit. A label that is absent is absent from the result.
    """
    try:
        data.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise RelabelError(f'{where} is not UTF-8 text ({exc}).') from exc
    opens = list(_MODEL_OPEN.finditer(data))
    if len(opens) != 1:
        raise RelabelError(
            f'{where} holds {len(opens)} <Model> tags where RealityScan '
            'writes exactly one.')
    position = opens[0].end()
    attributes: dict[bytes, tuple[bytes, int, int]] = {}
    while True:
        match = _ATTRIBUTE.match(data, position)
        if match is None:
            break
        name = match.group(2)
        if match.group(4) is None:
            raise RelabelError(
                f'{where}: the <Model> attribute {name.decode()} is in '
                'single quotes, which no RealityScan sidecar on record uses.')
        if name in attributes:
            raise RelabelError(
                f'{where}: the <Model> attribute {name.decode()} is given '
                'twice.')
        attributes[name] = (match.group(4), match.start(4), match.end(4))
        position = match.end()
    end = _TAG_END.match(data, position)
    if end is None:
        raise RelabelError(f'{where}: the <Model> start tag does not parse.')
    if end.group(1):
        children, child_start = b'', end.end()
    else:
        closes = data.count(_MODEL_CLOSE)
        close = data.find(_MODEL_CLOSE, end.end())
        if closes != 1 or close < 0:
            raise RelabelError(
                f'{where} holds {closes} </Model> where RealityScan writes '
                'exactly one, after its <Model> tag.')
        children, child_start = data[end.end():close], end.end()
    if b'<!' in children:
        raise RelabelError(
            f'{where}: the <Model> tag holds a comment or CDATA section, '
            'which no RealityScan sidecar on record does.')

    found: dict[str, Label] = {}
    for key, xml_name in LABEL_NAMES.items():
        name = xml_name.encode('ascii')
        spans = []
        if name in attributes:
            raw, start, stop = attributes[name]
            spans.append(('attribute', raw, start, stop))
        opened = re.findall(rb'<' + name + rb'(?=[\s/>])', children)
        elements = list(re.finditer(
            rb'<' + name + rb'>(.*?)</' + name + rb'>', children, re.DOTALL))
        if len(opened) != len(elements):
            raise RelabelError(
                f'{where}: a <{xml_name}> element carries attributes or is '
                'not closed, a form no RealityScan sidecar on record has.')
        for element in elements:
            spans.append(('element', element.group(1),
                          child_start + element.start(1),
                          child_start + element.end(1)))
        if len(spans) > 1:
            raise RelabelError(
                f'{where} writes {xml_name} {len(spans)} times; RealityScan '
                'writes each label once, as an attribute or as an element.')
        if not spans:
            continue
        form, raw, start, stop = spans[0]
        text = raw.decode('utf-8')
        if form == 'attribute' and any(c in text for c in '\r\n\t'):
            raise RelabelError(
                f'{where}: the {xml_name} attribute spans lines, which XML '
                'would read with spaces in their place.')
        try:
            value = _unescape(text)
        except ValueError as exc:
            raise RelabelError(f'{where}: {xml_name} holds {exc}.') from exc
        if _escape(value, form) != text:
            raise RelabelError(
                f'{where}: {xml_name} is escaped in a way no RealityScan '
                'sidecar on record is, so writing a replacement the same way '
                'would be a guess.')
        found[key] = Label(key, form, raw, value, start, stop)
    return found


def label_code(name: str | None) -> int | None:
    """32753 from ``'epsg:32753 - WGS 84 / UTM zone 53S'``."""
    match = re.match(r'\s*epsg:(\d+)\b', name or '', re.IGNORECASE)
    return int(match.group(1)) if match else None


def _neutral(labels: dict[str, str], twin: Twin) -> dict | str:
    """The labels with every hemisphere-specific token taken out, or what
    makes them not the labels of ``twin``.

    Two label sets are a relabel pair only when these agree: the code and
    the N/S letter of the name, ``+south`` in the PROJ string, the zone
    letter and the false northing in the WKT - and NOTHING else - differ
    between EPSG:32653 and EPSG:32753 in RealityScan's epsg.xml, and between
    the probe's 32653 sidecars and the relabel proof's 32753 ones.
    """
    letter = twin.hemisphere
    name = labels.get('name') or ''
    match = re.fullmatch(rf'epsg:{twin.code} - (.*\bzone {twin.zone}){letter}',
                         name)
    if match is None:
        return (f'the name "{name}" is not "epsg:{twin.code} - ... zone '
                f'{twin.zone}{letter}"')
    tokens = (labels.get('proj') or '').split(' ')
    south = tokens.count('+south')
    if ('+proj=utm' not in tokens or f'+zone={twin.zone}' not in tokens
            or south != (0 if twin.north else 1)):
        return (f'the PROJ string "{labels.get("proj")}" is not UTM zone '
                f'{twin.zone} {"north" if twin.north else "south (+south)"}')
    wkt = labels.get('wkt') or ''
    zone_name = f'_Zone_{twin.zone}{letter}"'
    northings = re.findall(r'PARAMETER\["False_Northing",([^\]]*)\]', wkt)
    try:
        northing = float(northings[0]) if len(northings) == 1 else None
    except ValueError:
        northing = None
    if wkt.count(zone_name) != 1 or northing != twin.false_northing:
        return (f'the WKT is not UTM zone {twin.zone}{letter} with a false '
                f'northing of {twin.false_northing:.1f}')
    wkt = wkt.replace(zone_name, f'_Zone_{twin.zone}#"').replace(
        f'PARAMETER["False_Northing",{northings[0]}]',
        'PARAMETER["False_Northing",#]')
    return {'name': match.group(1),
            'proj': [token for token in tokens if token != '+south'],
            'wkt': wkt}


def assert_twin_labels(src: Twin, source: dict[str, str], dst: Twin,
                       target: dict[str, str], origin: str) -> None:
    """Refuse a label pair that differs in anything but the hemisphere."""
    left, right = _neutral(source, src), _neutral(target, dst)
    for twin, side in ((src, left), (dst, right)):
        if isinstance(side, str):
            raise RelabelError(
                f'the labels for {twin.epsg} ({origin}) are not the ones '
                f'RealityScan writes for that code: {side}. Pass '
                '--labels-from a sidecar RealityScan exported natively under '
                f'{dst.epsg}, or --epsg-xml the epsg.xml of the RealityScan '
                'install that made the export.')
    differing = [key for key in LABEL_NAMES if left[key] != right[key]]
    if differing:
        raise RelabelError(
            f'the {" and ".join(differing)} label(s) of {src.epsg} and '
            f'{dst.epsg} ({origin}) differ in more than the hemisphere, so '
            'replacing one with the other would change something besides '
            'the false northing. Relabel only between labels RealityScan '
            'itself wrote for the two twins.')


def labels_from_epsg_xml(xml_path: Path, codes) -> dict[int, dict[str, str]]:
    """{code: {'name', 'proj', 'wkt'}} as RealityScan writes them, from its
    own ``epsg.xml``.

    Read-only. The name is ``epsg:<id> - <desc>``, the PROJ string the
    ``params`` attribute and the WKT ``paramsWKT``: those three are what
    every sidecar on record carries for 32653 and 32753, and the relabel
    checks the source labels in every sidecar against this derivation before
    it trusts it for the target.
    """
    wanted = {str(code) for code in codes}
    found: dict[int, dict[str, str]] = {}
    try:
        for _, element in ET.iterparse(str(xml_path)):
            if element.tag == 'cs' and element.get('id') in wanted:
                code = int(element.get('id'))
                found[code] = {'name': f'epsg:{code} - {element.get("desc")}',
                               'proj': element.get('params') or '',
                               'wkt': element.get('paramsWKT') or ''}
            element.clear()
    except (OSError, ET.ParseError) as exc:
        raise RelabelError(f'{xml_path} cannot be read: {exc}.') from exc
    missing = sorted(int(code) for code in wanted if int(code) not in found)
    if missing:
        raise RelabelError(
            f'{xml_path} has no entry for EPSG code(s) {missing}, so what '
            'RealityScan writes for them is not known here. Pass --epsg-xml '
            'the epsg.xml of the RealityScan install, or --labels-from a '
            'sidecar exported natively under the target code.')
    return found


def default_epsg_xml() -> Path | None:
    """``epsg.xml`` beside the RealityScan executable the pipeline uses
    (``rs_preflight.resolve_executable``: rs_settings.json, RS_EXECUTABLE,
    the standard install locations). Read, never written."""
    from . import rs_preflight

    exe, _ = rs_preflight.resolve_executable()
    if exe is None:
        return None
    candidate = Path(exe).parent / 'epsg.xml'
    return candidate if candidate.is_file() else None


def labels_from_sidecar(path: Path) -> tuple[int | None, dict[str, str]]:
    """(code, labels) of a sidecar RealityScan exported natively."""
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise RelabelError(f'--labels-from {path} cannot be read: {exc}.',
                           usage=True) from exc
    labels = {key: label.value
              for key, label in read_labels(data, str(path)).items()}
    missing = [LABEL_NAMES[key] for key in LABEL_NAMES if key not in labels]
    if missing:
        raise RelabelError(
            f'--labels-from {path} carries no {", ".join(missing)}: it is not '
            'a sidecar to take labels from.', usage=True)
    return label_code(labels['name']), labels


# --------------------------------------------------------------------------
# Labels in a LAS
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class LasLabel:
    """Where a LAS says which hemisphere it is in, and what it says.

    ``state`` is ``'from'`` or ``'to'``; ``offset`` the byte the label
    starts at; ``source`` / ``target`` the bytes the two twins write there.
    """

    state: str
    what: str
    offset: int
    source: bytes
    target: bytes
    source_value: float
    target_value: float


def _las_records(path: Path) -> dict[int, list[tuple[int, bytes]]]:
    """{record id: [(absolute offset of its data, data)]} of the
    LASF_Projection VLRs, refusing what this tool has not seen."""
    try:
        size = path.stat().st_size
        with path.open('rb') as handle:
            head = handle.read(375)
            if len(head) < 227 or head[:4] != b'LASF':
                raise RelabelError(
                    f'{path.name} does not start with a LAS public header '
                    'block.')
            major, minor = head[24], head[25]
            header_size = struct.unpack('<H', head[94:96])[0]
            first_point = struct.unpack('<I', head[96:100])[0]
            count = struct.unpack('<I', head[100:104])[0]
            encoding = struct.unpack('<H', head[6:8])[0]
            if major != 1 or minor > 4:
                raise RelabelError(
                    f'{path.name} is LAS {major}.{minor}; this tool reads LAS '
                    '1.0 to 1.4 (RealityScan writes 1.2).')
            if not 227 <= header_size <= first_point <= size:
                raise RelabelError(
                    f'{path.name}: its header says {header_size} header bytes '
                    f'and points from byte {first_point} in a {size}-byte '
                    'file, which does not add up.')
            if minor >= 4:
                if encoding & 0x10:
                    raise RelabelError(
                        f'{path.name} keeps its coordinate system as WKT '
                        '(global encoding bit 4), a form RealityScan was '
                        'never seen to write.')
                if len(head) >= 247 and struct.unpack('<I', head[243:247])[0]:
                    raise RelabelError(
                        f'{path.name} carries extended VLRs after its points, '
                        'where a coordinate system can hide; RealityScan was '
                        'never seen to write them.')
            handle.seek(header_size)
            block = handle.read(first_point - header_size)
    except OSError as exc:
        raise RelabelError(f'{path} cannot be read: {exc}.') from exc
    records: dict[int, list[tuple[int, bytes]]] = {}
    at = 0
    for _ in range(count):
        if at + 54 > len(block):
            raise RelabelError(
                f'{path.name}: its {count} VLRs run past the start of the '
                'points.')
        _, user, record, length, _ = struct.unpack('<H16sHH32s',
                                                   block[at:at + 54])
        data = block[at + 54:at + 54 + length]
        if len(data) != length:
            raise RelabelError(f'{path.name}: a VLR runs past the points.')
        if user.rstrip(b'\x00') == b'LASF_Projection':
            records.setdefault(record, []).append(
                (header_size + at + 54, data))
        at += 54 + length
    return records


def _laz_refusal(path: Path) -> RelabelError:
    return RelabelError(
        f'{path.name} is a LAZ: LASzip-compressed, never written by this '
        'pipeline, and not edited by this tool. Export the point cloud as '
        'LAS (Metadata/ModelExportParamsLAS_ProjectOutput.xml) and relabel '
        'that.')


def las_label(path: Path, src: Twin, dst: Twin) -> LasLabel:
    """The hemisphere label of a LAS, located through its GeoKeyDirectory.

    Accepted in exactly two layouts, every key checked: the user-defined
    transverse Mercator RealityScan writes (module constants above: the
    zone's central meridian, latitude of origin 0, false easting 500000,
    scale 0.9996, a false northing of one twin or the other), whose label
    is the 8-byte false northing; and an EPSG ProjectedCSTypeGeoKey of one
    twin beside nothing that restates the projection, whose label is that
    2-byte code. Anything else - a compressed LAZ, ascii or WKT params, a
    key that is not there or one that is extra, a parameter of another zone
    - raises RelabelError: a LAS whose coordinate system this tool does not
    fully read is not one it may edit.
    """
    name = path.name
    if path.suffix.lower() == '.laz':
        raise _laz_refusal(path)
    records = _las_records(path)
    other = sorted(set(records) - {_GEO_DIRECTORY, _GEO_DOUBLES})
    if other:
        raise RelabelError(
            f'{name} carries LASF_Projection record(s) {other} besides the '
            'GeoKeyDirectory (34735) and GeoDoubleParams (34736) RealityScan '
            'writes: ascii params (34737) or a WKT (2111/2112) would hold a '
            'label this tool does not rewrite. Re-export the point cloud.')
    if any(len(found) != 1 for found in records.values()):
        raise RelabelError(f'{name} repeats a LASF_Projection record.')
    if _GEO_DIRECTORY not in records:
        raise RelabelError(
            f'{name} carries no GeoKeyDirectory (LASF_Projection 34735), so '
            'it names no coordinate system to relabel; RealityScan writes one '
            'in every georeferenced LAS on record. Re-export the point cloud '
            'with Metadata/ModelExportParamsLAS_ProjectOutput.xml.')
    at, raw = records[_GEO_DIRECTORY][0]
    shorts = (struct.unpack(f'<{len(raw) // 2}H', raw[:len(raw) // 2 * 2])
              if len(raw) >= 8 else ())
    if (len(shorts) < 4 or shorts[0] != 1 or shorts[1] != 1
            or len(shorts) < 4 + 4 * shorts[3]):
        raise RelabelError(
            f'{name}: its GeoKeyDirectory is not GeoTIFF key directory 1.1.')
    keys: dict[int, tuple[int, int, int, int]] = {}
    for index in range(shorts[3]):
        key, where, count, value = shorts[4 + 4 * index:8 + 4 * index]
        if key in keys:
            raise RelabelError(f'{name}: GeoKey {key} is given twice.')
        keys[key] = (where, count, value, at + 2 * (4 + 4 * index + 3))
    layout = ', '.join(f'{key}={keys[key][2]}' for key in sorted(keys))

    def refuse(why: str):
        return RelabelError(
            f'{name}: {why}. Its GeoKeys are {{{layout}}}, not the layout '
            'RealityScan was seen to write (a user-defined transverse '
            "Mercator with the zone's parameters, false northing 10000000 "
            'under a south zone and 0 under a north one), so editing it '
            'would be a guess. Re-export the point cloud.')

    def short(key: int) -> int:
        where, count, value, _ = keys[key]
        if where != 0 or count != 1:
            raise refuse(f'GeoKey {key} is not a plain short value')
        return value

    if 3072 not in keys:
        raise refuse('it has no ProjectedCSTypeGeoKey (3072)')
    projected = short(3072)
    if projected in (src.code, dst.code):
        extra = sorted(set(keys) - _EPSG_KEYS)
        if extra:
            raise refuse(f'an EPSG code sits beside GeoKeys {extra}')
        for key, expected in ((1024, 1), (2048, 4326), (3076, 9001)):
            if key in keys and short(key) != expected:
                raise refuse(f'GeoKey {key} is {short(key)}, not {expected}')
        state = 'from' if projected == src.code else 'to'
        return LasLabel(state, 'ProjectedCSTypeGeoKey (3072)', keys[3072][3],
                        struct.pack('<H', src.code),
                        struct.pack('<H', dst.code),
                        float(src.code), float(dst.code))
    if projected != _USER_DEFINED:
        raise refuse(f'its ProjectedCSTypeGeoKey is {projected}, neither '
                     f'{src.code}, {dst.code} nor user-defined (32767)')
    if set(keys) != _TM_KEYS:
        missing = sorted(_TM_KEYS - set(keys))
        extra = sorted(set(keys) - _TM_KEYS)
        raise refuse(f'GeoKeys missing {missing}, extra {extra}')
    for key, expected in _TM_SHORTS.items():
        if short(key) != expected:
            raise refuse(f'GeoKey {key} is {short(key)}, not {expected}')
    if _GEO_DOUBLES not in records:
        raise refuse('it has no GeoDoubleParams record (34736)')
    doubles_at, doubles_raw = records[_GEO_DOUBLES][0]
    doubles = struct.unpack(f'<{len(doubles_raw) // 8}d',
                            doubles_raw[:len(doubles_raw) // 8 * 8])
    indices = {}
    for key in _TM_DOUBLES:
        where, count, index, _ = keys[key]
        if where != _GEO_DOUBLES or count != 1 or index >= len(doubles):
            raise refuse(f'GeoKey {key} does not point at one GeoDoubleParams '
                         'value')
        indices[key] = index
    if len(set(indices.values())) != len(indices):
        raise refuse('two GeoKeys share one GeoDoubleParams value, so '
                     'patching the false northing would change another')
    for key, expected in ((3080, src.central_meridian), (3081, 0.0),
                          (3082, 500000.0), (3092, 0.9996)):
        if abs(doubles[indices[key]] - expected) > 1e-12:
            raise refuse(f'GeoKey {key} is {doubles[indices[key]]!r}, not '
                         f'{expected!r} (UTM zone {src.zone})')
    offset = doubles_at + 8 * indices[_FALSE_NORTHING_KEY]
    current = doubles_raw[8 * indices[_FALSE_NORTHING_KEY]:
                          8 * indices[_FALSE_NORTHING_KEY] + 8]
    source = struct.pack('<d', src.false_northing)
    target = struct.pack('<d', dst.false_northing)
    if current == source:
        state = 'from'
    elif current == target:
        state = 'to'
    else:
        raise refuse(
            f'its false northing is {doubles[indices[3083]]!r}, the value '
            f'of neither {src.epsg} ({src.false_northing:.1f}) nor '
            f'{dst.epsg} ({dst.false_northing:.1f})')
    return LasLabel(state, 'ProjFalseNorthingGeoKey (3083)', offset, source,
                    target, src.false_northing, dst.false_northing)


# --------------------------------------------------------------------------
# Hashes and writes
# --------------------------------------------------------------------------

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path, patch: tuple[int, bytes] | None = None
                ) -> tuple[str, str | None]:
    """(sha256 of the file, sha256 it would have with ``patch`` = (offset,
    bytes) written over it), in ONE pass - a LAS runs to hundreds of MB."""
    plain = hashlib.sha256()
    patched = hashlib.sha256() if patch is not None else None
    position = 0
    with Path(path).open('rb') as handle:
        while True:
            chunk = handle.read(_CHUNK)
            if not chunk:
                break
            plain.update(chunk)
            if patched is not None:
                offset, data = patch
                low, high = max(offset, position), min(
                    offset + len(data), position + len(chunk))
                if low < high:
                    piece = bytearray(chunk)
                    piece[low - position:high - position] = \
                        data[low - offset:high - offset]
                    chunk = bytes(piece)
                patched.update(chunk)
            position += len(chunk)
    return plain.hexdigest(), (patched.hexdigest() if patched else None)


def _write_atomic(path: Path, data: bytes) -> None:
    """Write beside, then move over: a sidecar is never half-written.

    The temporary goes again on ANY failure: a move refused by a read-only
    sidecar left ``<sidecar>.relabel-tmp`` - relabelled text - in a
    deliverable folder while the rollback said nothing was changed, and the
    next relabel refused on it with no record for --undo to use (review
    2026-10-03). One that cannot be removed either is what _strays finds."""
    temporary = path.with_name(path.name + _TMP_SUFFIX)
    try:
        with temporary.open('wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass        # reported by the caller's _strays check
        raise


def _is_own_temp(path: Path) -> bool:
    """A temporary only this tool writes: ``<sidecar>.relabel-tmp`` or
    ``hemisphere_relabel.json.relabel-tmp``. A LAS is patched in place and
    never has one."""
    name = path.name
    if not name.endswith(_TMP_SUFFIX):
        return False
    base = name[:-len(_TMP_SUFFIX)]
    return (base == RECORD_NAME
            or Path(base).suffix.lower() in eo.SIDECAR_EXTENSIONS)


def _strays(directory: Path) -> list[Path]:
    """This tool's leftover temporaries anywhere under ``directory``."""
    return sorted(path for path in Path(directory).rglob('*' + _TMP_SUFFIX)
                  if path.is_file() and _is_own_temp(path))


def _remove_strays(directory: Path, log) -> list[str]:
    """Remove this tool's leftovers under ``directory``; their names. Each
    is a copy written beside a sidecar or the record and never moved into
    place, so the file it shadows is untouched (_TMP_SUFFIX). OSError
    propagates: the caller says what is left."""
    removed = []
    for stray in _strays(directory):
        stray.unlink()
        log.info('removed the leftover %s', stray)
        removed.append(_relative(stray, directory))
    return removed


def _patch_in_place(path: Path, offset: int, expected: bytes,
                    data: bytes) -> None:
    """Overwrite ``expected`` at ``offset`` with ``data``, in place: no copy
    of a multi-GB LAS is made, and the bytes are checked before they go."""
    with path.open('r+b') as handle:
        handle.seek(offset)
        found = handle.read(len(expected))
        if found != expected:
            raise RelabelError(
                f'{path.name}: bytes {offset}..{offset + len(expected)} are '
                f'{found.hex()}, not the {expected.hex()} this run read '
                'there; the file changed underneath the relabel.')
        handle.seek(offset)
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _apply_edits(data: bytes, edits: list[dict], reverse: bool = False
                 ) -> bytes:
    """``data`` with each recorded edit applied (or undone: ``reverse``).

    Offsets are those of the ORIGINAL file; a reverse pass shifts them by
    what the earlier edits added. Each replaced span is checked first, so
    a file that is not the one recorded raises instead of being patched."""
    out, cursor, shift = bytearray(), 0, 0
    for edit in sorted(edits, key=lambda item: item['offset']):
        before = edit['before'].encode('utf-8')
        after = edit['after'].encode('utf-8')
        old, new = (after, before) if reverse else (before, after)
        start = edit['offset'] + (shift if reverse else 0)
        if data[start:start + len(old)] != old or start < cursor:
            raise RelabelError(
                f'the {edit["label"]} label is not where the record says '
                f'(byte {start}): the file is not the one recorded.')
        out += data[cursor:start] + new
        cursor = start + len(old)
        shift += len(after) - len(before)
    return bytes(out + data[cursor:])


# --------------------------------------------------------------------------
# The record
# --------------------------------------------------------------------------

def find_record(directory: Path, *, skip_undone: bool = False
                ) -> Path | None:
    """The nearest ``hemisphere_relabel.json`` in ``directory`` or above it.

    The export drivers relabel each format folder on its own, and a tree can
    be relabelled as a whole (``cases/`` of the relabel proof): either way
    the oracle, pointed at any folder, finds the record that governs it.
    ``skip_undone`` walks past a record marked undone - history, which
    governs nothing - but never past one that cannot be read: what that one
    says is not known, so the caller has to refuse it."""
    directory = Path(directory).resolve()
    for folder in (directory, *directory.parents):
        candidate = folder / RECORD_NAME
        if not candidate.is_file():
            continue
        if skip_undone:
            try:
                if load_record(candidate)['status'] == STATUS_UNDONE:
                    continue
            except RelabelError:
                pass
        return candidate
    return None


def load_record(path: Path) -> dict:
    """A record, checked for everything an undo or the oracle relies on."""
    try:
        record = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise RelabelError(f'{path} cannot be read as JSON: {exc}.') from exc
    problems = []
    if not isinstance(record, dict):
        problems.append('it is not a JSON object')
        record = {}
    if record.get('tool') != TOOL or record.get('version') != RECORD_VERSION:
        problems.append(f'it is not a version {RECORD_VERSION} record of '
                        f'{TOOL}')
    if record.get('status') not in _STATUSES:
        problems.append(f'status "{record.get("status")}" is not one of '
                        f'{list(_STATUSES)}')
    labels = record.get('labels')
    if not (isinstance(labels, dict)
            and all(isinstance(labels.get(side), dict)
                    and all(isinstance(labels[side].get(key), str)
                            for key in LABEL_NAMES)
                    for side in ('from', 'to'))):
        problems.append('it does not carry the from and to labels')
    files = record.get('files')
    if not isinstance(files, list) or not all(
            isinstance(entry, dict) and entry.get('kind') in ('rsinfo', 'las')
            and all(isinstance(entry.get(key), str)
                    for key in ('path', 'sha256_before', 'sha256_after'))
            and isinstance(entry.get('edits'), list)
            for entry in files):
        problems.append('its file list is not path / kind / sha256 / edits')
    for key in ('from', 'to'):
        if not isinstance(record.get(key), str):
            problems.append(f'it names no "{key}" code')
    if problems:
        raise RelabelError(
            f'{path} is not a usable relabel record: {"; ".join(problems)}. '
            'It is the only account of what was changed; if it was edited, '
            'restore it from where it was copied, or re-export the folder.')
    return record


def _write_record(path: Path, record: dict) -> None:
    text = json.dumps(record, indent=2, ensure_ascii=True) + '\n'
    _write_atomic(path, text.encode('ascii'))


def check_relabelled(record_path: Path, record: dict, sidecar: Path
                     ) -> list[tuple[str, str]]:
    """``(code, message)`` for what is wrong with one sidecar (and its LAS)
    under a COMPLETE record: empty when it is still what the relabel wrote.

    For the export oracle, which makes each one a BLOCK. A sidecar the
    record does not list (``relabel-unlisted``) was written after the
    relabel; one whose labels or bytes differ (``relabel-disagrees``) was
    edited after it. Either way the record no longer describes the folder,
    and nothing else says which hemisphere the file is in.
    """
    root = record_path.parent.resolve()
    try:
        relative = sidecar.resolve().relative_to(root).as_posix()
    except ValueError:
        return []
    entries = {entry['path']: entry for entry in record['files']}
    redo = ('Re-export the folder into an empty one and relabel that '
            f'({TOOL}).')
    entry = entries.get(relative)
    if entry is None or entry['kind'] != 'rsinfo':
        return [('relabel-unlisted',
                 f'{relative} is not in the relabel record {record_path}, '
                 f'although its folder was relabelled {record["from"]} -> '
                 f'{record["to"]}: it was written after the relabel (an '
                 'export into a relabelled folder), so nothing says which '
                 'hemisphere its labels are in. Move it out and verify it on '
                 'its own, or ' + redo[0].lower() + redo[1:])]
    try:
        data = sidecar.read_bytes()
        labels = read_labels(data, sidecar.name)
    except (OSError, RelabelError) as exc:
        return [('relabel-disagrees',
                 f'{relative} cannot be checked against the relabel record '
                 f'{record_path}: {exc} ' + redo)]
    problems = []
    said = {key: label.value for key, label in labels.items()}
    wrong = [f'{LABEL_NAMES[key]} is "{said.get(key)}"' for key in LABEL_NAMES
             if said.get(key) != record['labels']['to'][key]]
    if wrong:
        problems.append((
            'relabel-disagrees',
            f'{relative} disagrees with the relabel record {record_path}, '
            f'which made it {record["to"]}: {"; ".join(wrong)}. It was edited '
            'after the relabel, so neither the record nor the sidecar says '
            'which frame it is in. ' + redo))
    elif _sha256(data) != entry['sha256_after']:
        problems.append((
            'relabel-disagrees',
            f'{relative} carries the {record["to"]} labels but is not the '
            f'file the relabel wrote (sha256 {_sha256(data)[:12]} where the '
            f'record {record_path} says {entry["sha256_after"][:12]}): it was '
            'edited afterwards, and --undo cannot restore an edited file. '
            + redo))
    model = sidecar.with_name(sidecar.stem)
    try:
        model_relative = model.resolve().relative_to(root).as_posix()
    except ValueError:
        model_relative = None
    model_entry = entries.get(model_relative)
    if model_entry is None or model_entry['kind'] != 'las':
        return problems
    src = utm_twin(label_code(record['from']) or 0)
    dst = utm_twin(label_code(record['to']) or 0)
    try:
        if src is None or dst is None:
            raise RelabelError(f'the record names {record["from"]} -> '
                               f'{record["to"]}, not two UTM codes.')
        label = las_label(model, src, dst)
        current, _ = sha256_file(model)
    except (OSError, RelabelError) as exc:
        problems.append(('relabel-disagrees',
                         f'{model_relative} cannot be checked against the '
                         f'relabel record {record_path}: {exc} ' + redo))
        return problems
    if label.state != 'to':
        problems.append((
            'relabel-disagrees',
            f'{model_relative} has its false northing back at '
            f'{label.source_value:.1f} ({record["from"]}) although the record '
            f'{record_path} relabelled it {record["to"]}: it was edited or '
            'replaced after the relabel. ' + redo))
    elif current != model_entry['sha256_after']:
        problems.append((
            'relabel-disagrees',
            f'{model_relative} is not the file the relabel wrote (sha256 '
            f'{current[:12]} where the record says '
            f'{model_entry["sha256_after"][:12]}): it was edited afterwards. '
            + redo))
    return problems


def provenance(record_path: Path, record: dict) -> str:
    """The sentence a published asset carries about a relabel (the oracle's
    ``relabelled-hemisphere`` WARN)."""
    when = record.get('when') or 'an unrecorded time'
    who = record.get('requested_by') or 'an unrecorded user'
    return (
        f'{record_path.parent} was RELABELLED {record["from"]} -> '
        f'{record["to"]} by {TOOL} at {when}, asked for by {who}: '
        f'"{record.get("reason", "")}". RealityScan computed these '
        f'coordinates under {record["from"]}; only the coordinate-system '
        f'labels of {len(record["files"])} file(s) were changed, so easting '
        'and northing are exact and heights unchanged '
        f'({record.get("sanction") or SANCTION}). Keep the record '
        f'{record_path} with the files; python -m {TOOL} '
        f'"{record_path.parent}" --undo restores the originals.')


# --------------------------------------------------------------------------
# Planning a relabel
# --------------------------------------------------------------------------

@dataclass
class _File:
    """One file a relabel changes."""

    path: Path
    relative: str
    kind: str                       # 'rsinfo' | 'las'
    state: str                      # 'from' | 'to'
    sha256_before: str = ''
    sha256_after: str = ''
    before: bytes | None = None     # rsinfo: the whole (small) file
    after: bytes | None = None
    edits: list = field(default_factory=list)
    las: LasLabel | None = None

    def entry(self, changed: bool) -> dict:
        return {'path': str(self.path), 'kind': self.kind, 'changed': changed,
                'sha256_before': self.sha256_before,
                'sha256_after': self.sha256_after}

    def record_entry(self) -> dict:
        return {'path': self.relative, 'kind': self.kind,
                'sha256_before': self.sha256_before,
                'sha256_after': self.sha256_after, 'edits': self.edits}


def _relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _scan(directory: Path) -> tuple[list[Path], list[Path]]:
    """(sidecars, model files) under ``directory``, refusing what this tool
    must not or cannot relabel. Staging folders are skipped as the oracle
    skips them (export_oracle.export_files)."""
    sidecars, models, stray = [], [], []
    nested = []
    for path in eo.export_files(directory):
        suffix = path.suffix.lower()
        if path.name == RECORD_NAME:
            if path.parent != directory and find_record(
                    path.parent, skip_undone=True) == path:
                nested.append(path)
        elif _is_own_temp(path):
            stray.append(path)
        elif suffix in eo.SIDECAR_EXTENSIONS:
            sidecars.append(path)
        elif suffix in eo.MODEL_EXTENSIONS:
            models.append(path)
    if nested:
        raise RelabelError(
            f'{directory} already holds relabel record(s) further down '
            f'({", ".join(str(path) for path in nested)}). One record governs '
            'one tree: relabel the other folders one by one, or undo those '
            f'first (python -m {TOOL} <folder> --undo).')
    if stray:
        raise RelabelError(
            f'{", ".join(str(path) for path in stray)}: a relabel stopped '
            'between writing a file and moving it into place. Run '
            f'python -m {TOOL} "{directory}" --undo (it removes these, with '
            'or without a record, and restores every recorded file), then '
            'relabel again.')
    for model in models:
        if eo.find_sidecar(model) is None:
            raise RelabelError(
                f'{model} has no .rsInfo sidecar, so nothing records which '
                'frame it was exported in and there is nothing to relabel '
                'it by. Re-export into an empty folder with '
                'MvsMeshExportInfoFile=true.')
    for sidecar in sidecars:
        model = sidecar.with_name(sidecar.stem)
        suffix = model.suffix.lower()
        if not model.is_file():
            raise RelabelError(
                f'{sidecar} describes {model.name}, which is not beside it. '
                'Keep each model with its sidecar and relabel the folder '
                'they share.')
        if suffix == '.laz':
            raise _laz_refusal(model)
        if suffix not in _SIDECAR_ONLY and suffix != _LAS:
            raise RelabelError(
                f'{model.name}: a {suffix or "suffix-less"} file may carry a '
                'coordinate system of its own, which this tool has never '
                'seen RealityScan write and does not edit. Relabel only the '
                'deliverable formats (OBJ, FBX, PLY and LAS).')
    if not sidecars:
        raise RelabelError(
            f'no .rsInfo sidecar under {directory}: there is nothing to '
            'relabel. Point it at the folder the export wrote.')
    return sidecars, models


def _undo_hint(directory: Path) -> str:
    return f'python -m {TOOL} "{directory}" --undo'


@dataclass
class _Plan:
    directory: Path
    src: Twin
    dst: Twin
    source_labels: dict
    target_labels: dict
    origin: str
    files: list[_File]
    sidecars: list[Path]
    previous: list = field(default_factory=list)
    already: dict | None = None


def _classify(sidecar: Path, root: Path, source: dict | None, target: dict,
              src: Twin) -> tuple[_File, dict]:
    """A sidecar's labels, and whether they say ``from`` or ``to``."""
    data = sidecar.read_bytes()
    labels = read_labels(data, str(sidecar))
    missing = [LABEL_NAMES[key] for key in LABEL_NAMES if key not in labels]
    if missing:
        raise RelabelError(
            f'{sidecar} carries no {", ".join(missing)}: it does not declare '
            f'{src.epsg} in all three label forms (name, PROJ string, WKT), '
            'so what it is in is not established. Re-export it.')
    values = {key: label.value for key, label in labels.items()}
    if values == target:
        state = 'to'
    elif source is None or values == source:
        state = 'from'
    else:
        said = '; '.join(
            f'{LABEL_NAMES[key]} "{values[key]}"' for key in LABEL_NAMES
            if values[key] != source[key])
        raise RelabelError(
            f'{sidecar} does not declare {src.epsg} consistently in all '
            f'three label forms: {said}, where RealityScan writes '
            + '; '.join(f'"{source[key]}"' for key in LABEL_NAMES
                        if values[key] != source[key])
            + f'. A sidecar whose labels disagree is not a {src.epsg} '
            'export this tool can vouch for. Re-export it.')
    return (_File(sidecar, _relative(sidecar, root), 'rsinfo', state,
                  before=data), values)


def _coordinate_type(sidecar: Path) -> str | None:
    try:
        return cp.parse_rsinfo(sidecar).export_cs_type
    except cp.PlacementError as exc:
        raise RelabelError(str(exc)) from exc


def _own_record(directory: Path, src: Twin, dst: Twin) -> dict | None:
    """The record in ``directory``, refusing one that blocks a relabel. A
    record in a folder ABOVE that still governs it is a refusal too: one
    record governs one tree, so relabel or undo it there."""
    governing = find_record(directory, skip_undone=True)
    if governing is not None and governing.parent != directory:
        raise RelabelError(
            f'{directory} lies under {governing.parent}, whose relabel '
            f'record {governing} governs it. Run this tool (or --undo) on '
            'that folder, not on a part of it.')
    own = directory / RECORD_NAME
    if not own.is_file():
        return None
    record = load_record(own)
    if record['status'] == STATUS_IN_PROGRESS:
        raise RelabelError(
            f'the record {own} says a relabel of this folder started and did '
            'not finish, so some files may be relabelled and some not. Run '
            f'{_undo_hint(directory)} - it restores every recorded file that '
            'still matches - then relabel again.')
    if record['status'] == STATUS_COMPLETE and (
            record['from'] != src.epsg or record['to'] != dst.epsg):
        raise RelabelError(
            f'{directory} was already relabelled {record["from"]} -> '
            f'{record["to"]} (record {own}). Run {_undo_hint(directory)} '
            'before relabelling it any other way.')
    return record


def _label_source(src: Twin, dst: Twin, *, labels_from=None, epsg_xml=None
                  ) -> tuple[dict | None, dict, str]:
    """(source labels or None, target labels, where they came from).

    ``labels_from`` - a sidecar RealityScan exported natively under ``dst``
    - gives the target only (the source is then the export's own labels);
    otherwise RealityScan's ``epsg.xml`` gives both. Read-only."""
    if labels_from is not None:
        code, target = labels_from_sidecar(Path(labels_from))
        if code != dst.code:
            raise RelabelError(
                f'--labels-from {labels_from} is labelled '
                + (f'EPSG:{code}' if code else 'with no EPSG code')
                + '; the labels have to come from a sidecar RealityScan '
                f'exported natively under {dst.epsg}.', usage=True)
        return None, target, f'native sidecar {Path(labels_from)}'
    xml = Path(epsg_xml) if epsg_xml is not None else default_epsg_xml()
    if xml is None or not xml.is_file():
        raise RelabelError(
            "RealityScan's epsg.xml was not found"
            + (f' at {xml}' if xml is not None else
               ' beside the RealityScan executable')
            + ', and it is where the labels RealityScan writes for '
            f'{dst.epsg} come from. Pass --epsg-xml <install>/epsg.xml, '
            '(C:/Program Files/Epic Games/RealityScan_2.2/epsg.xml on the '
            'owner machine) or --labels-from a sidecar exported natively '
            f'under {dst.epsg}.')
    table = labels_from_epsg_xml(xml, (src.code, dst.code))
    return table[src.code], table[dst.code], f'epsg.xml {xml}'


def preflight(from_crs: str, to_crs: str, *, labels_from: Path | None = None,
              epsg_xml: Path | None = None) -> list[str]:
    """What would stop a relabel ``from_crs`` -> ``to_crs`` on this machine,
    found BEFORE anything is exported: ``[]`` when nothing would.

    For the export drivers. ExportDeliverables.bat relabels at its tail, so
    a relabel that cannot run - a code that is no twin, no numpy or pyproj
    for the oracle that judges it, RealityScan's epsg.xml missing or
    carrying labels for the two codes that differ in more than the
    hemisphere - would otherwise surface after hours of export, leaving
    every deliverable labelled with the twin. Checks exactly what
    :func:`relabel_directory` checks first, with no directory; reads,
    never writes. The export's own labels are checked per sidecar by the
    relabel itself.
    """
    try:
        src, dst = twins(parse_code(from_crs, '--from'),
                         parse_code(to_crs, '--to'))
    except RelabelError as exc:
        return [str(exc)]
    problems = []
    for package in ('numpy', 'pyproj'):
        try:
            importlib.import_module(package)
        except ImportError as exc:
            problems.append(
                f'{package} cannot be imported ({exc}); the export oracle '
                'judges every relabel with it. Install it (pip install numpy '
                'pyproj) into the interpreter the export runs with.')
    try:
        source, target, origin = _label_source(
            src, dst, labels_from=labels_from, epsg_xml=epsg_xml)
        if source is not None:
            assert_twin_labels(src, source, dst, target, origin)
        else:
            shown = _neutral(target, dst)
            if isinstance(shown, str):
                raise RelabelError(
                    f'the labels for {dst.epsg} ({origin}) are not the ones '
                    f'RealityScan writes for that code: {shown}.')
    except RelabelError as exc:
        problems.append(str(exc))
    return problems


def _plan(directory: Path, src: Twin, dst: Twin, *, labels_from=None,
          epsg_xml=None) -> _Plan:
    """Read and check everything; change nothing."""
    record = _own_record(directory, src, dst)
    sidecars, models = _scan(directory)
    source, target, origin = _label_source(
        src, dst, labels_from=labels_from, epsg_xml=epsg_xml)

    files: list[_File] = []
    for sidecar in sidecars:
        planned, values = _classify(sidecar, directory, source, target,
                                    src)
        if planned.state == 'from' and source is None:
            # --labels-from: the source labels are the ones the first
            # sidecar not in the target already carries; every other one is
            # held to them, and the pair to assert_twin_labels below.
            if label_code(values['name']) != src.code:
                raise RelabelError(
                    f'{sidecar} is labelled "{values["name"]}", not '
                    f'{src.epsg}: it is not an export to relabel from '
                    f'{src.epsg}.')
            source = values
        files.append(planned)
        cs_type = _coordinate_type(sidecar)
        if cs_type not in eo.GEOREFERENCED_TYPES:
            shown = cp.coordinate_type_label(cs_type)
            raise RelabelError(
                f'{sidecar.name} is coordinate type {cs_type} "{shown}". Only '
                'types 1 (Project output) and 2 (Shifted project output) '
                'hold coordinates in the coordinate system the sidecar names: '
                'type 0 is RealityScan\'s local scene frame and type 3 is '
                'Earth-centred, so relabelling either would place nothing. '
                + cp._REEXPORT)
    if source is None and record is not None:
        source = record['labels']['from']
    if source is not None:
        assert_twin_labels(src, source, dst, target, origin)

    for model in models:
        if model.suffix.lower() != _LAS:
            continue
        label = las_label(model, src, dst)
        files.append(_File(model, _relative(model, directory), 'las',
                           label.state, las=label))

    states = {item.state for item in files}
    if states == {'from', 'to'}:
        said = {state: [item.relative for item in files
                        if item.state == state] for state in ('from', 'to')}
        recover = (f'Run {_undo_hint(directory)} to restore the originals '
                   f'from the record {directory / RECORD_NAME}'
                   if record is not None and record['status'] != STATUS_UNDONE
                   else 'No relabel record covers them, so nothing here can '
                   'say which files were edited and how: re-export the '
                   'folder into an empty one, and relabel that')
        raise RelabelError(
            f'{directory} is HALF relabelled: {len(said["from"])} file(s) say '
            f'{src.epsg} ({", ".join(said["from"][:3])}...) and '
            f'{len(said["to"])} say {dst.epsg} '
            f'({", ".join(said["to"][:3])}...). {recover}.')
    plan = _Plan(directory, src, dst, source or {}, target, origin, files,
                 sidecars)
    if states == {'to'}:
        if record is None or record['status'] != STATUS_COMPLETE:
            raise RelabelError(
                f'every file under {directory} already says {dst.epsg} and no '
                'relabel record says this tool put it there: these are '
                f'{dst.epsg} exports (verify them with python -m '
                f'modules.export_oracle "{directory}" --crs {dst.epsg.lower()}'
                '), or they were relabelled by hand and their provenance is '
                'lost - then re-export and relabel with this tool. Nothing '
                'was changed.')
        plan.already = record
        return plan
    if record is not None and record['status'] == STATUS_COMPLETE:
        raise RelabelError(
            f'the record {directory / RECORD_NAME} says this folder was '
            f'relabelled {src.epsg} -> {dst.epsg}, yet every file says '
            f'{src.epsg}: they were put back without this tool. Run '
            f'{_undo_hint(directory)} - it accepts files that are the '
            'originals and marks the record undone - then relabel again.')
    if record is not None:
        plan.previous = list(record.get('previous', [])) + [
            {key: value for key, value in record.items()
             if key != 'previous'}]
    for item in files:
        _edit(item, src, source, target)
    return plan


def _edit(item: _File, src: Twin, source: dict, target: dict) -> None:
    """Fill in what ``item`` becomes, its edits and both hashes."""
    if item.kind == 'las':
        label = item.las
        item.edits = [{
            'label': label.what, 'offset': label.offset,
            'before': label.source.hex(), 'after': label.target.hex(),
            'before_value': label.source_value,
            'after_value': label.target_value}]
        item.sha256_before, item.sha256_after = sha256_file(
            item.path, (label.offset, label.target))
        return
    labels = read_labels(item.before, str(item.path))
    edits = []
    for key in LABEL_NAMES:
        label = labels[key]
        new = _escape(target[key], label.form)
        if label.raw.decode('utf-8') != _escape(source[key], label.form):
            raise RelabelError(f'{item.path}: the {key} label moved.')
        edits.append({'label': key, 'form': label.form,
                      'offset': label.start,
                      'before': label.raw.decode('utf-8'), 'after': new})
    item.edits = edits
    item.after = _apply_edits(item.before, edits)
    # The source code's own tokens, anywhere else in the file, would be a
    # second label this tool does not know about - left stale by a relabel.
    # (Not the bare digits: they can turn up in a matrix or a GUID.)
    lowered = item.after.lower()
    leftover = [needle for needle in (f'epsg:{src.code}',
                                      f'zone {src.zone}{src.hemisphere}',
                                      f'_Zone_{src.zone}{src.hemisphere}',
                                      '+south' if not src.north else None)
                if needle and needle.lower().encode('ascii') in lowered]
    if leftover:
        raise RelabelError(
            f'{item.path} still says {leftover} outside the three labels, so '
            'relabelling them would leave a second, stale label in the file. '
            'Re-export it.')
    check = {key: label.value
             for key, label in read_labels(item.after, str(item.path)).items()}
    if check != target:
        raise RelabelError(f'{item.path}: the relabelled text does not read '
                           'back as the target labels.')
    item.sha256_before, item.sha256_after = _sha256(item.before), _sha256(
        item.after)


# --------------------------------------------------------------------------
# Judging it: the export oracle, before and after
# --------------------------------------------------------------------------

def _position_check(plan: _Plan, dive_crs: str | None) -> None:
    """Refuse a relabel that could move a CORRECT survey.

    Two mistakes write a pair of numbers that differ only in the hemisphere
    (cesium_placement.HEMISPHERE_CAUSES). Here they look like this: the
    export, read as labelled (``from``), is either an impossible place -
    NA167 read in 53S is 84.3 S, 124.5 E, beyond 80 S and outside zone 53
    altogether - and then the import into the wrong hemisphere is the only
    explanation; or a real place, and then the survey may simply BE in
    ``from``, and relabelling it moves it 10,000 km to a position every
    later check accepts. Only independent evidence settles the second case:
    the zone tag of the dive's flight log.
    """
    if dive_crs is not None and cp._epsg_code(dive_crs) == plan.dst.epsg:
        return
    import numpy as np
    from pyproj import Transformer

    bounds = cp._crs_bounds(plan.src.epsg)
    for item in plan.files:
        if item.kind != 'rsinfo':
            continue
        info = cp.parse_rsinfo(item.path)
        try:
            if info.export_cs_type == '2':
                points = np.asarray([eo.read_shift(info)], dtype='float64')
            else:
                model = item.path.with_name(item.path.stem)
                if model.suffix.lower() == '.ply':
                    continue        # the oracle refuses a type 1 PLY anyway
                low, high = eo.model_bounds(model)
                points = np.asarray([low, high], dtype='float64')
        except (eo.ExportOracleError, OSError, ValueError):
            continue                # the oracle blocks it, with its reason
        if cp._fraction_inside(points, plan.src.epsg, bounds) \
                < cp._ACCEPT_FRACTION:
            continue
        to_geo = Transformer.from_crs(plan.src.epsg, cp.WGS84_2D,
                                      always_xy=True)
        lon, lat = to_geo.transform(float(points[0][0]), float(points[0][1]))
        raise RelabelError(
            f'{item.relative}, read as labelled ({plan.src.epsg}), is at '
            f'{cp._latlon(lon, lat)} - inside the area of use of '
            f'{plan.src.epsg}, a place a dive could be. Two mistakes write '
            'such numbers: the survey imported into the wrong hemisphere '
            f'(relabelling to {plan.dst.epsg} is the remedy) or a survey '
            f'that really is in {plan.src.epsg}, which a relabel would move '
            '10,000 km to a position every later check accepts. Nothing '
            'given here tells them apart. Pass the dive\'s ZONE-TAGGED '
            'flight log (flight_log_<zone><band>_UTM.txt, --flight-log): if '
            f'its tag says {plan.dst.epsg}, the relabel goes ahead. Nothing '
            'was changed.')


def _oracle_blocks(plan: _Plan, nav_envelope: dict | None,
                   dive_crs: str | None, texts: dict | None) -> list[str]:
    """Every BLOCK the export oracle finds under the TARGET code.

    ``texts`` judges the relabelled sidecar text before it is written (the
    oracle reads the sidecar from it, the model files from disk); None reads
    the files as they are. The checks are the oracle's own - frame,
    wrong hemisphere, the type 2 offset or the type 1 coordinates inside the
    area of use of ``to`` and the padded nav envelope, a LAS's own
    coordinate system against its sidecar's - so a relabel is accepted on
    exactly the evidence an export is. Judged before writing, a LAS is read
    with its new false northing laid over it (``model_patch``), as it will
    be once written beside its relabelled sidecar."""
    patches = {item.path: (item.las.offset, item.las.target)
               for item in plan.files if item.kind == 'las'}
    blocks = []
    for item in plan.files:
        if item.kind != 'rsinfo':
            continue
        model = item.path.with_name(item.path.stem)
        try:
            findings = eo.verify_export(
                item.path, None, crs=plan.dst.epsg, nav_envelope=nav_envelope,
                dive_crs=dive_crs,
                rsinfo_text=None if texts is None else texts[item.path],
                model_patch=None if texts is None else patches.get(model))
        except eo.ExportOracleError as exc:
            blocks.append(f'{item.relative}: {exc}')
            continue
        blocks += [f'{item.relative} [{finding.code}] {finding.message}'
                   for finding in findings if finding.severity == 'BLOCK']
    return blocks + _blocks_of(plan, eo.agreement_findings(plan.sidecars))


def _blocks_of(plan: _Plan, found) -> list[str]:
    return [f'{_relative(Path(path), plan.directory)} [{finding.code}] '
            f'{finding.message}'
            for path, finding in found if finding.severity == 'BLOCK']


# --------------------------------------------------------------------------
# Doing it, and undoing it
# --------------------------------------------------------------------------

def _apply(item: _File) -> None:
    if item.kind == 'las':
        _patch_in_place(item.path, item.las.offset, item.las.source,
                        item.las.target)
    else:
        if item.path.read_bytes() != item.before:
            raise RelabelError(f'{item.path} changed underneath the relabel.')
        _write_atomic(item.path, item.after)


def _current(item: _File) -> str:
    if item.kind == 'las':
        return sha256_file(item.path)[0]
    return _sha256(item.path.read_bytes())


def _rollback(plan: _Plan, record_path: Path, previous_record: bytes | None,
              log) -> list[str]:
    """Put every file back as it was before this run; what could not be."""
    failed = []
    for item in reversed(plan.files):
        try:
            now = _current(item)
            if now == item.sha256_before:
                continue
            if now != item.sha256_after:
                failed.append(f'{item.relative}: sha256 {now[:12]} is '
                              'neither the original nor the relabel')
                continue
            if item.kind == 'las':
                _patch_in_place(item.path, item.las.offset, item.las.target,
                                item.las.source)
            else:
                _write_atomic(item.path, item.before)
            if _current(item) != item.sha256_before:
                failed.append(f'{item.relative}: not byte-identical after '
                              'the rollback')
        except (OSError, RelabelError) as exc:
            failed.append(f'{item.relative}: {exc}')
    if failed:
        log.error('rollback incomplete: %s', '; '.join(failed))
        return failed
    try:
        if previous_record is None:
            record_path.unlink(missing_ok=True)
        else:
            _write_atomic(record_path, previous_record)
    except OSError as exc:
        failed.append(f'{record_path}: {exc}')
    return failed


def _result(plan_or_dir, src: Twin | None, dst: Twin | None, *, ok: bool,
            files=(), verified=False, message='', dry_run=False,
            already=False, blocks=()) -> dict:
    directory = plan_or_dir.directory if isinstance(plan_or_dir, _Plan) \
        else plan_or_dir
    return {'ok': ok, 'directory': str(directory),
            'from': src.epsg if src else None, 'to': dst.epsg if dst else None,
            'files': list(files), 'record': str(Path(directory) / RECORD_NAME),
            'verified': verified, 'message': message, 'dry_run': dry_run,
            'already': already, 'blocks': list(blocks)}


_NO_NAV = (
    "no flight log was given (--flight-log), and a relabel is judged against "
    "the dive's nav. Exported under the twin, the files hold the nav's own "
    'numbers - that is what makes the relabel exact - and only the nav '
    'envelope can show it: an area-of-use test cannot catch a wrong zone. '
    'A typo of --relabel-to epsg:32654 for a zone 53 dive relabelled and '
    'verified clean without one, the deliverable 600 km east of the site '
    "(review 2026-10-03). Pass the dive's flight log (for NA167 H2075: "
    'raw/nav/flight_log_53N.txt). Nothing was changed.')


def _read_errors() -> tuple:
    """What reading the files can raise besides RelabelError: OSError (a
    sidecar or LAS locked or unreadable) and pyproj's own errors."""
    try:
        from pyproj.exceptions import ProjError
    except ImportError:
        return (OSError,)
    return (OSError, ProjError)


def _unreadable(plan_or_dir, src, dst, exc, log) -> dict:
    """The refusal for a file that could not be read before anything was
    written: exit 2, nothing changed, the file named (OSError carries it)."""
    message = (f'the relabel could not read what it has to check: '
               f'{type(exc).__name__}: {exc}. A file that cannot be read '
               'cannot be shown to be what it says; close whatever holds it '
               '(or fix its permissions) and run again. Nothing was changed.')
    log.error('refused: %s', message)
    files = ([item.entry(False) for item in plan_or_dir.files]
             if isinstance(plan_or_dir, _Plan) else [])
    return _result(plan_or_dir, src, dst, ok=False, message=message,
                   files=files)


def _already(plan: _Plan, record_path: Path, log) -> dict:
    """A folder every file of which says ``to``, under a complete record:
    the idempotent no-op - or a refusal when a file was added, edited or
    lost since that record was written."""
    src, dst, directory = plan.src, plan.dst, plan.directory
    problems = []
    listed = {entry['path']: entry for entry in plan.already['files']}
    for item in plan.files:
        entry = listed.pop(item.relative, None)
        now = _current(item)
        if entry is None or entry['sha256_after'] != now:
            problems.append(item.relative)
        item.sha256_before = entry['sha256_before'] if entry else ''
        item.sha256_after = now
    problems += sorted(listed)      # recorded, and no longer there
    if problems:
        message = (
            f'{directory} says {dst.epsg} throughout, but '
            f'{len(problems)} file(s) are not what the relabel recorded '
            f'in {record_path} wrote ({", ".join(problems[:3])}): they '
            'were added, edited or removed after it. Re-export the folder '
            'into an empty one and relabel that. Nothing was changed.')
        log.error('refused: %s', message)
        return _result(plan, src, dst, ok=False, message=message,
                       files=[item.entry(False) for item in plan.files])
    message = (f'{directory} is already relabelled {src.epsg} -> '
               f'{dst.epsg} (record {record_path}, '
               f'{plan.already.get("when") or "time not recorded"}: '
               f'"{plan.already.get("reason")}"); nothing was changed.')
    log.info('%s', message)
    return _result(plan, src, dst, ok=True, verified=True, already=True,
                   message=message,
                   files=[item.entry(False) for item in plan.files])


def relabel_directory(directory: Path, from_crs: str, to_crs: str, *,
                      reason: str, nav_envelope: dict | None = None,
                      dry_run: bool = False, logger=None,
                      dive_crs: str | None = None, when: str | None = None,
                      labels_from: Path | None = None,
                      epsg_xml: Path | None = None) -> dict:
    """Relabel every export under ``directory`` from ``from_crs`` to its
    hemisphere twin ``to_crs``, verified by the export oracle, recorded in
    ``directory/hemisphere_relabel.json``.

    Returns ``{'ok', 'directory', 'from', 'to', 'files': [{'path', 'kind',
    'changed', 'sha256_before', 'sha256_after'}], 'record', 'verified',
    'message', 'dry_run', 'already', 'blocks'}``. ``ok`` False is a refusal
    with nothing left changed, ``message`` saying why and what to do;
    ``blocks`` are the oracle's BLOCK findings when verification refused it.
    A directory this tool already relabelled the same way is ``ok`` with
    ``already`` True and nothing touched. ``dry_run`` changes nothing and
    reports what would change and whether it would verify (``verified``).

    ``nav_envelope`` (cesium_placement.nav_envelope_from_flight_log) holds
    the result to the dive's nav, and is REQUIRED: without it nothing shows
    that the twin export holds the nav's numbers, and a wrong zone passes
    every other check (module docstring) - None is a refusal. ``dive_crs``
    is the zone tag of that flight log (flight_logs.crs_for_flight_log),
    the one thing that settles an export that is a plausible place under
    both labels. ``when`` is recorded as given: this function never reads
    the clock. ``labels_from`` takes the target labels from a sidecar
    exported natively under ``to_crs``; otherwise ``epsg_xml`` (default:
    beside the RealityScan executable) supplies them.

    A file that cannot be read while the relabel is planned and judged (a
    sidecar or LAS locked by another process) is a refusal with nothing
    changed, naming it - never a traceback, which the CLI's exit 1 would
    misreport as a rollback to --undo (review 2026-10-03).

    Raises RelabelError (with ``usage`` True) only for arguments that do not
    describe a relabel: a directory that is not one, an empty reason, a code
    that is not authority:id.
    """
    log = logger or logging.getLogger('hemisphere_relabel')
    directory = Path(directory)
    if not directory.is_dir():
        raise RelabelError(f'{directory} is not a directory.', usage=True)
    if not (reason or '').strip():
        raise RelabelError(
            'a relabel edits files RealityScan wrote and needs the owner\'s '
            'reason on record (--reason), for example "owner remedy (A) '
            '2026-10-03, FINDINGS 2026-10-02 [NA167 H2075]".', usage=True)
    from_code = parse_code(from_crs, '--from')
    to_code = parse_code(to_crs, '--to')
    directory = directory.resolve()
    src = dst = None
    try:
        src, dst = twins(from_code, to_code)
        known = cp._epsg_code(dive_crs) if dive_crs else None
        if known is not None and known != dst.epsg:
            raise RelabelError(
                f"the flight log's zone tag says the dive is in {known}"
                + (', the coordinate system the export is labelled with: '
                   'the labels are right and a relabel would move a correct '
                   'survey 10,000 km' if known == src.epsg else
                   f', neither {src.epsg} nor {dst.epsg}')
                + '. Nothing was changed.')
        if not nav_envelope:
            raise RelabelError(_NO_NAV)
        try:
            import numpy  # noqa: F401
            import pyproj  # noqa: F401
        except ImportError as exc:
            raise RelabelError(
                f'the export oracle cannot judge the relabel: {exc}. Install '
                'the dependencies (pip install numpy pyproj) and run again.'
            ) from exc
        plan = _plan(directory, src, dst, labels_from=labels_from,
                     epsg_xml=epsg_xml)
    except RelabelError as exc:
        if exc.usage:
            raise
        log.error('refused: %s', exc)
        return _result(directory, src, dst, ok=False, message=str(exc))
    except _read_errors() as exc:
        return _unreadable(directory, src, dst, exc, log)

    record_path = directory / RECORD_NAME
    try:
        if plan.already is not None:
            return _already(plan, record_path, log)
        _position_check(plan, dive_crs)
        texts = {item.path: item.after.decode('utf-8')
                 for item in plan.files if item.kind == 'rsinfo'}
        blocks = _oracle_blocks(plan, nav_envelope, dive_crs, texts)
    except RelabelError as exc:
        log.error('refused: %s', exc)
        return _result(plan, src, dst, ok=False, message=str(exc),
                       files=[item.entry(False) for item in plan.files])
    except _read_errors() as exc:
        return _unreadable(plan, src, dst, exc, log)
    evidence = f'the export oracle under {dst.epsg} and the nav envelope'
    if blocks:
        message = (f'relabelled to {dst.epsg}, the exports under {directory} '
                   f'would not verify: {evidence} blocks {len(blocks)} '
                   'check(s) (below). Nothing was changed. A relabel is the '
                   'remedy only for the wrong hemisphere; fix what the '
                   'oracle names first (usually a re-export).')
        log.error('refused: %s', message)
        for block in blocks:
            log.error('  %s', block)
        return _result(plan, src, dst, ok=False, message=message,
                       blocks=blocks,
                       files=[item.entry(False) for item in plan.files])
    if dry_run:
        message = (f'dry run: {len(plan.files)} file(s) under {directory} '
                   f'would be relabelled {src.epsg} -> {dst.epsg} and would '
                   f'pass {evidence}. Nothing was changed.')
        log.info('%s', message)
        entries = []
        for item in plan.files:
            entry = item.entry(False)
            entry['would_change'] = True
            entries.append(entry)
        return _result(plan, src, dst, ok=True, verified=True, dry_run=True,
                       message=message, files=entries)

    record = {
        'tool': TOOL, 'version': RECORD_VERSION,
        'status': STATUS_IN_PROGRESS,
        'directory': str(directory),
        'from': src.epsg, 'to': dst.epsg,
        'reason': reason.strip(), 'when': when,
        'requested_by': _user(),
        'sanction': SANCTION,
        'labels': {'from': plan.source_labels, 'to': plan.target_labels,
                   'source': plan.origin},
        'verification': None,
        'files': [item.record_entry() for item in plan.files],
    }
    if plan.previous:
        record['previous'] = plan.previous
    try:
        previous_record = record_path.read_bytes() if record_path.is_file() \
            else None
    except OSError as exc:
        return _unreadable(plan, src, dst, exc, log)
    try:
        # The record goes first: if the run dies between two files, it is
        # what --undo restores from.
        _write_record(record_path, record)
        for item in plan.files:
            _apply(item)
            log.info('relabelled %s (%s)', item.relative, item.kind)
        drifted = [item.relative for item in plan.files
                   if _current(item) != item.sha256_after]
        if drifted:
            raise RelabelError(f'{", ".join(drifted)} did not read back as '
                               'written.')
        # Judged again from disk, as any export is; then the record is
        # closed and read back the way every consumer will read it.
        blocks = _oracle_blocks(plan, nav_envelope, dive_crs, None)
        if not blocks:
            record['status'] = STATUS_COMPLETE
            record['verification'] = {
                'oracle_crs': dst.epsg, 'nav_envelope': nav_envelope,
                'dive_crs': dive_crs, 'sidecars': len(plan.sidecars),
                'blocks': 0}
            _write_record(record_path, record)
            blocks = _blocks_of(plan, eo.relabel_findings(plan.sidecars,
                                                          directory))
        if blocks:
            raise RelabelError(
                f'written, the relabel does not pass {evidence}: '
                + ' | '.join(blocks))
    except (RelabelError, *_read_errors()) as exc:
        failed = _rollback(plan, record_path, previous_record, log)
        if failed:
            # The record must not say "complete" over files that are half
            # one way: in-progress is what the oracle blocks and --undo
            # finishes.
            try:
                record['status'] = STATUS_IN_PROGRESS
                _write_record(record_path, record)
            except OSError as record_exc:
                failed.append(f'{record_path}: {record_exc}')
            message = (
                f'the relabel of {directory} failed ({exc}) and the rollback '
                f'did not finish: {"; ".join(failed)}. The record '
                f'{record_path} names every file and its original hash: run '
                f'{_undo_hint(directory)}.')
            log.error('%s', message)
            states = []
            for item in plan.files:
                try:
                    changed = _current(item) != item.sha256_before
                except OSError:
                    changed = True
                states.append(item.entry(changed))
            result = _result(plan, src, dst, ok=False, message=message,
                             files=states)
            result['rollback_failed'] = True
            return result
        # "Nothing was changed" only when nothing of this run is left: a
        # temporary _write_atomic could not remove is still a file in a
        # deliverable folder, and the next relabel refuses on it.
        try:
            left = [_relative(path, directory) for path in _strays(directory)]
        except OSError as list_exc:
            left = [f'(the folder could not be listed: {list_exc})']
        if left:
            message = (
                f'the relabel of {directory} failed ({exc}) and was rolled '
                'back, every recorded file byte-identical to before, but '
                f'{len(left)} temporary file(s) it wrote are still there: '
                f'{", ".join(left[:3])}. Run {_undo_hint(directory)} - it '
                'removes them - before relabelling again.')
            log.error('%s', message)
            result = _result(plan, src, dst, ok=False, message=message,
                             files=[item.entry(False) for item in plan.files])
            result['rollback_failed'] = True
            return result
        message = (f'the relabel of {directory} was rolled back, every file '
                   f'byte-identical to before: {exc}. Nothing was changed.')
        log.error('%s', message)
        return _result(plan, src, dst, ok=False, message=message,
                       blocks=blocks if isinstance(blocks, list) else [],
                       files=[item.entry(False) for item in plan.files])
    message = (f'{len(plan.files)} file(s) under {directory} relabelled '
               f'{src.epsg} -> {dst.epsg} and verified by {evidence}; '
               f'record {record_path}.')
    log.info('%s', message)
    return _result(plan, src, dst, ok=True, verified=True, message=message,
                   files=[item.entry(True) for item in plan.files])


def _user() -> str | None:
    try:
        return getpass.getuser()
    except (OSError, KeyError, ImportError):
        return None


def _restore(entry: dict, path: Path) -> None:
    """Put one recorded file back to its original bytes, and prove it."""
    if entry['kind'] == 'las':
        edit = entry['edits'][0]
        _patch_in_place(path, edit['offset'], bytes.fromhex(edit['after']),
                        bytes.fromhex(edit['before']))
        now = sha256_file(path)[0]
    else:
        original = _apply_edits(path.read_bytes(), entry['edits'],
                                reverse=True)
        if _sha256(original) != entry['sha256_before']:
            raise RelabelError(f'{entry["path"]}: the reversed edits do not '
                               'give the original back.')
        _write_atomic(path, original)
        now = _sha256(path.read_bytes())
    if now != entry['sha256_before']:
        raise RelabelError(f'{entry["path"]} is not byte-identical to the '
                           'original after the undo.')


def _clear_strays(directory: Path, out: dict, log, why: str) -> dict:
    """An undo with nothing to restore and this tool's leftovers to remove
    (undo_directory): removes them and says so - or, when one cannot be
    removed, says what is left and returns ``partial`` (the CLI's exit 1:
    run --undo again)."""
    try:
        out['removed'] = _remove_strays(directory, log)
    except OSError as exc:
        out.update(partial=True, message=(
            f'{why}; its leftover temporary files could not all be removed: '
            f'{exc}. Run {_undo_hint(directory)} again once the cause is '
            'fixed.'))
        log.error('%s', out['message'])
        return out
    out.update(ok=True, message=(
        f'{why}. Removed {len(out["removed"])} leftover temporary file(s) of '
        'a relabel that stopped between writing a file and moving it into '
        f'place ({", ".join(out["removed"][:3])}); the files they shadowed '
        'were never replaced. The folder can be relabelled again.'))
    log.info('%s', out['message'])
    return out


def undo_directory(directory: Path, logger=None, *,
                   when: str | None = None) -> dict:
    """Restore every file a relabel of ``directory`` changed, byte for byte,
    from its record, and mark the record ``undone``.

    Every file is checked before any is touched: one that is neither what
    the relabel wrote nor the original was edited since, and the undo is
    refused with nothing changed. A file already back at its original hash
    (a run that died part-way) is left alone. Returns ``{'ok', 'directory',
    'record', 'files': [{'path', 'kind', 'restored', 'sha256_before',
    'sha256_after'}], 'removed', 'message'}``.

    This tool's own leftover temporaries (``removed``) go too - also where
    there is no record, or only an undone one: a run that died inside its
    first record write, or a rollback whose temporary could not be moved,
    left them with nothing for an undo to restore, and the relabel refused
    on them while this refused for want of a record (review 2026-10-03).
    A folder governed by a record ABOVE it is left to that record's undo.
    """
    log = logger or logging.getLogger('hemisphere_relabel')
    directory = Path(directory)
    if not directory.is_dir():
        raise RelabelError(f'{directory} is not a directory.', usage=True)
    directory = directory.resolve()
    record_path = directory / RECORD_NAME
    out = {'ok': False, 'directory': str(directory),
           'record': str(record_path), 'files': [], 'removed': [],
           'message': ''}
    try:
        if not record_path.is_file():
            governing = find_record(directory)
            if governing is None and _strays(directory):
                return _clear_strays(directory, out, log, (
                    f'{directory} holds no {RECORD_NAME}, so no file there '
                    'was changed by this tool'))
            raise RelabelError(
                f'{directory} holds no {RECORD_NAME}, so this tool changed '
                'nothing here'
                + (f'; the record governing it is {governing}: undo '
                   f'{governing.parent}' if governing is not None else '')
                + '.')
        record = load_record(record_path)
        if record['status'] == STATUS_UNDONE:
            when_undone = record.get('undone_when') or 'time not recorded'
            if _strays(directory):
                return _clear_strays(directory, out, log, (
                    f'{directory} was already undone ({record_path}, '
                    f'{when_undone}), so no file needed restoring'))
            out.update(ok=True, message=(
                f'{directory} was already undone ({record_path}, '
                f'{when_undone}); nothing was changed.'))
            log.info('%s', out['message'])
            return out
        plan = []
        for entry in record['files']:
            path = (directory / entry['path']).resolve()
            if directory not in path.parents:
                raise RelabelError(f'the record names {entry["path"]}, '
                                   f'outside {directory}.')
            if not path.is_file():
                raise RelabelError(f'{entry["path"]} is missing.')
            now = (sha256_file(path)[0] if entry['kind'] == 'las'
                   else _sha256(path.read_bytes()))
            if now not in (entry['sha256_before'], entry['sha256_after']):
                raise RelabelError(
                    f'{entry["path"]} is neither what the relabel wrote nor '
                    f'the original (sha256 {now[:12]}): it was edited after '
                    'the relabel, and the record cannot restore it. '
                    'Re-export the folder into an empty one.')
            plan.append((entry, path, now == entry['sha256_after']))
    except RelabelError as exc:
        out['message'] = f'{exc} Nothing was changed.'
        log.error('refused: %s', out['message'])
        return out
    except OSError as exc:
        out['message'] = (f'{directory} could not be read for the undo: '
                          f'{exc}. Close whatever holds the file and run '
                          'again. Nothing was changed.')
        log.error('refused: %s', out['message'])
        return out

    restored = []
    try:
        # Only this tool's own leftovers (a sidecar or the record written
        # beside itself and never moved into place): the originals are
        # restored below.
        out['removed'] = _remove_strays(directory, log)
        for entry, path, needed in plan:
            if needed:
                _restore(entry, path)
                log.info('restored %s', entry['path'])
            restored.append({'path': str(path), 'kind': entry['kind'],
                             'restored': needed,
                             'sha256_before': entry['sha256_before'],
                             'sha256_after': entry['sha256_after']})
        record['status'] = STATUS_UNDONE
        record['undone_when'] = when
        record['undone_by'] = _user()
        _write_record(record_path, record)
    except (OSError, RelabelError) as exc:
        # Each restored file is at its original hash and is skipped by the
        # next --undo; the record keeps its status until all are back.
        out.update(files=restored, partial=True, message=(
            f'the undo of {directory} stopped: {exc}. '
            f'{len(restored)} of {len(plan)} file(s) are back to the '
            f'original; run {_undo_hint(directory)} again once the cause is '
            'fixed - it skips the files already restored.'))
        log.error('%s', out['message'])
        return out
    out.update(ok=True, files=restored, message=(
        f'{sum(1 for item in restored if item["restored"])} file(s) under '
        f'{directory} restored byte-identical to the {record["from"]} '
        f'export; the record {record_path} is kept, marked undone.'))
    log.info('%s', out['message'])
    return out


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    """argparse exits 2 on a bad command line, and 2 here means REFUSED."""

    def error(self, message):
        raise _UsageError(f'{self.format_usage()}{self.prog}: {message}')


def _ascii(text: str) -> str:
    """The cp1252 console raises on a character it cannot encode."""
    return str(text).encode('ascii', 'backslashreplace').decode('ascii')


def _print(result: dict, undo: bool) -> None:
    root = Path(result['directory'])
    for item in result['files']:
        if undo:
            state = 'restored' if item['restored'] else 'original'
        elif result.get('dry_run'):
            state = 'would relabel'
        elif result.get('already'):
            state = 'relabelled before'
        else:
            state = 'relabelled' if item['changed'] else 'unchanged'
        try:
            shown = Path(item['path']).relative_to(root).as_posix()
        except ValueError:
            shown = item['path']
        print(_ascii(f'  {state:17s} {item["kind"]:6s} {shown}'))
    for name in result.get('removed') or ():
        print(_ascii(f'  {"removed":17s} {"temp":6s} {name}'))
    for block in result.get('blocks') or ():
        print(_ascii(f'  [BLOCK] {block}'))
    verdict = 'OK' if result['ok'] else 'REFUSED'
    print(_ascii(f'hemisphere relabel: {verdict} - {result["message"]}'))


_ENV_NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')


def _reason(text: str | None, env_name: str | None) -> str | None:
    """The reason from ``--reason`` or, by name, from ``--reason-env``.

    The .bat route: the text sits in an environment variable and only the
    variable's NAME is on the command line, so nothing in it is ever parsed
    by cmd. Both at once, a name that is no variable name, or a variable
    that is unset or blank is a usage error - a relabel is only done on a
    reason that was actually given."""
    if env_name is None:
        return text
    if text is not None:
        raise _UsageError('give the reason once: --reason TEXT or '
                          '--reason-env NAME, not both.')
    if not _ENV_NAME.fullmatch(env_name):
        raise _UsageError(f'--reason-env "{env_name}" is not an environment '
                          'variable name.')
    value = os.environ.get(env_name)
    if not (value or '').strip():
        raise _UsageError(f'--reason-env {env_name}: that variable is '
                          f'{"blank" if value is not None else "not set"}, '
                          'and a relabel needs the owner\'s reason on record.')
    return value


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO,
                        format='%(levelname)s %(message)s')
    parser = _Parser(
        prog=f'python -m {TOOL}',
        description='Relabel a RealityScan export from one hemisphere twin '
                    'of its UTM zone to the other (labels only, verified by '
                    'the export oracle, recorded for --undo). Exit 0 done, '
                    '2 refused, 4 usage, 1 a rollback or undo that did not '
                    'finish (run --undo).')
    parser.add_argument('directory', metavar='DIR',
                        help='the export folder whose georeferencing labels '
                             'are to be relabelled (or restored with --undo)')
    parser.add_argument('--from', dest='from_crs', default=None,
                        help='the code the export is labelled with, e.g. '
                             'epsg:32753')
    parser.add_argument('--to', dest='to_crs', default=None,
                        help="the dive's real code, e.g. epsg:32653")
    parser.add_argument('--reason', default=None,
                        help="the owner's reason, recorded verbatim")
    parser.add_argument('--reason-env', default=None, metavar='NAME',
                        help='read the reason from this environment variable '
                             'instead (ExportDeliverables.bat passes '
                             'RS_EXPORT_RELABEL_REASON by name, so the text '
                             'never crosses a cmd command line)')
    parser.add_argument('--flight-log', default=None,
                        help="the dive's flight log, REQUIRED for a relabel: "
                             'its envelope holds the result to the nav (the '
                             'only check that catches a wrong zone), and a '
                             'zone tag in its name says which hemisphere the '
                             'dive is in')
    parser.add_argument('--labels-from', default=None,
                        help='a sidecar RealityScan exported natively under '
                             'the --to code, to take the labels from')
    parser.add_argument('--epsg-xml', default=None,
                        help="RealityScan's epsg.xml (default: beside the "
                             'RealityScan executable)')
    parser.add_argument('--dry-run', action='store_true',
                        help='change nothing; say what would change and '
                             'whether it would verify')
    parser.add_argument('--undo', action='store_true',
                        help='restore the originals from the record')
    parser.add_argument('--json', action='store_true',
                        help='print the result as JSON')
    try:
        args = parser.parse_args(argv)
        # The clock is read here, at the call, and nowhere in the library.
        now = time.strftime('%Y-%m-%d %H:%M:%S %z')
        if args.undo:
            extra = [flag for flag, value in (
                ('--from', args.from_crs), ('--to', args.to_crs),
                ('--reason', args.reason), ('--reason-env', args.reason_env),
                ('--flight-log', args.flight_log),
                ('--labels-from', args.labels_from),
                ('--epsg-xml', args.epsg_xml), ('--dry-run', args.dry_run))
                if value]
            if extra:
                raise _UsageError(
                    '--undo takes DIR (and --json) only - the record says '
                    f'what to restore; drop {", ".join(extra)}.')
            result = undo_directory(Path(args.directory), when=now)
        else:
            reason = _reason(args.reason, args.reason_env)
            missing = [flag for flag, value in (
                ('--from', args.from_crs), ('--to', args.to_crs),
                ('--reason', reason)) if not value]
            if missing:
                raise _UsageError(f'{", ".join(missing)} required: a relabel '
                                  'is only ever done on an explicit request.')
            if not args.flight_log:
                raise _UsageError('--flight-log required: ' + _NO_NAV)
            try:
                nav_envelope = cp.nav_envelope_from_flight_log(
                    Path(args.flight_log))
            except (OSError, cp.PlacementError) as exc:
                raise _UsageError(f'--flight-log {args.flight_log} cannot '
                                  f'be used: {exc}') from exc
            result = relabel_directory(
                Path(args.directory), args.from_crs, args.to_crs,
                reason=reason, nav_envelope=nav_envelope,
                dry_run=args.dry_run,
                dive_crs=crs_for_flight_log(args.flight_log), when=now,
                labels_from=Path(args.labels_from) if args.labels_from
                else None,
                epsg_xml=Path(args.epsg_xml) if args.epsg_xml else None)
    except (_UsageError, RelabelError) as exc:
        if isinstance(exc, RelabelError) and not exc.usage:
            raise
        print(_ascii(f'hemisphere relabel: usage error: {exc}'),
              file=sys.stderr)
        return EXIT_USAGE

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        _print(result, args.undo)
    if result.get('rollback_failed') or result.get('partial'):
        return EXIT_ROLLBACK_FAILED
    return EXIT_OK if result['ok'] else EXIT_REFUSED


if __name__ == '__main__':
    sys.exit(main())
