#!/usr/bin/env python3
"""Export-frame probe: what does RealityScan actually WRITE for each
coordinate type, rotation, number format and layer switch?

WHY THIS EXISTS (NA167 H2075, 2026-10-01). Every NA167 deliverable went out
in LOCAL coordinates and a Cesium dry-run planned a mesh on the equator: the
export presets carried MvsExportcoordinatesystemtype=0, RealityScan wrote
exactly that, exit code 0. Every export preset in this repo carries type 0
or 3. What Nira and Unreal need - type 2 "Shifted project output" with zero
rotation - has never been seen on disk, so nobody knows where such an export
keeps its offset, and modules/export_oracle.py had to ASSUME it. No
production preset changes until a probe has shown, with files on disk as
the evidence, what RealityScan does.

THE QUESTIONS (each becomes one table of probe_report.md)

 (a) coordinate type 0, 1, 2 x rotation {0/0/0, X=-90 Y=-90} x {OBJ, FBX,
     PLY, LAS} on ONE small component: what the vertices are (local,
     global, shifted) and what the .rsInfo records.
 (b) where a type 2 export keeps its offset, and whether that offset is
     per scene, per model or per part: a second component, a by-parts
     export and the point clouds are exported at type 2 too, and their
     offsets compared.
 (c) MvsMeshExportNumberFormat 2, 3, 5, 6 on an OBJ at type 2 and at type
     1: the decimals actually written.
 (d) by-parts sidecar layout: one .rsInfo per part or one per set, what
     each part's OBJ header declares, how the textures of a part are named.
 (e) which LayerN type codes appear when the colour, normal and unwrap
     layers are switched on and off one at a time.
 (f) whether booting, loading a project or exporting changes app-global
     settings: the registry Workspace values are fingerprinted before the
     boot, after it, after the load, after the exports and after the quit,
     and set beside the appConfigN.dat the PROJECT stores - which is what
     "does -load restore appConfigN.dat" comes down to. The project's
     files are also counted before and after: the session never saves, and
     that is checked rather than assumed.

HOW IT RUNS (hard rule 1: RealityScanCLI is the only launcher)

This driver builds the case matrix, writes one SCRATCH preset per case into
the probe output directory - never into Metadata - plus a case list FILE
(hard rule 8: lists cross the cmd boundary as files), and launches
RS_CLI/Scripts/ProbeExportFrames.bat through
RealityScanCLI.run_batch_script. That script loads the project, pins the
coordinate system, runs every case and quits. It never saves. A case that
fails is recorded and the session goes on.

Afterwards the driver reads what is on disk - the sidecars, a bounding box
taken from each file itself, the decimals written, the files produced - and
writes probe_results.json and probe_report.md. Every cell of the report
says what was OBSERVED. A file this driver cannot read is reported as "not
read" with the reason; nothing is inferred from a file name or a preset.

USAGE

    py -3.13 testing/probe_export_frames.py
        --project P.rsproj --out DIR --component NAME
        [--second-component NAME]
        [--mesh-suffix Simplified_Textured] [--cloud-suffix HighPoly_Raw]
        [--parts-suffix SUFFIX] [--skip-vertex-colors]
        --crs epsg:32653 [--flight-log TXT]
        [--instance NAME] [--log-dir DIR] [--dry-run]
    py -3.13 testing/probe_export_frames.py --analyse DIR
        [--crs epsg:NNNNN] [--flight-log TXT]
    py -3.13 testing/probe_export_frames.py --snapshot LABEL DIR

  --dry-run   write the presets, the case list and the plan; launch nothing.
  --analyse   redo only the analysis of a directory a session has run in.
  --snapshot  fingerprint the registry Workspace values into
              DIR/snapshots/registry_<LABEL>.json (the workflow script calls
              this; it stores hashes and named non-secret settings, never a
              raw value).

The suffix defaults are the model names ExportDeliverables.bat exports. The
NA167 session this was written for is

    --project <W>/proc/NA167_H2075_10sept_smoothed_2026-09-30.rsproj
    --component NA167_H2075_048 --second-component <another component>
    --mesh-suffix Smoothed_Textured --cloud-suffix HighPoly_Raw
    --crs epsg:32653 --flight-log <W>/raw/nav/flight_log_53N.txt

with <W> the dive's working folder; nothing of it is hardcoded here. (--crs
is needed there: that flight log's name carries no ..._53N_UTM.txt zone tag
for the coordinate system to be derived from.) --parts-suffix should name a
model that has more than one part, or the by-parts cases show one part and
question (d) stays open.

--out is refused inside this repo, inside the project's own directory, and
when it is not empty: what a session writes is evidence and is never
written over. --log-dir is refused in the same two trees, and --snapshot
writes only into a directory that holds a probe plan (an --out). Exit
code 0 means the session ran to its end, every case
exported and every export left a file; anything else is 1 (or the preflight
gate's own 2, 3 or 4).
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import itertools
import json
import logging
import math
import os
import re
import struct
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
from xml.sax.saxutils import escape as _xml_escape

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from module_base.scene_checkpoint import scene_bundle  # noqa: E402
from module_base.settings_store import (  # noqa: E402
    SettingsStore, realityscan_env)
from modules import cesium_placement as cp  # noqa: E402
from modules import export_oracle as oracle  # noqa: E402
from modules import rs_preflight  # noqa: E402
from modules.flight_logs import crs_for_flight_log  # noqa: E402
from modules.flightlog_format import (  # noqa: E402
    ParamsXmlError, read_entries)
from modules.realityscan_interface.realityscan_cli import (  # noqa: E402
    CMD_METACHARACTERS, METADATA_DIR, RealityScanCLI)

logger = logging.getLogger('probe_export_frames')

SCRIPT = 'ProbeExportFrames.bat'

# A name no production driver uses. run_batch_script -quits whatever
# answers the instance name before it boots, so the probe must never share
# one with a run the owner has going.
DEFAULT_INSTANCE = 'RSPROBE'

# The base every scratch preset is derived from. OBJ is the owner's GUI
# export of the whole dialog (49 keys, 2026-10-02) - the one complete key
# set on record. FBX and PLY are the presets ExportDeliverables.bat uses;
# no GUI export of those dialogs exists yet. LAS shares the PLY base: it
# reads the same Mvs* keys, and that is the file the NA167 LAS exports were
# made with (export_all.py, 2026-10-01).
BASES = {
    'obj': os.path.join(METADATA_DIR, '_gui_reference', 'export_OBJ.xml'),
    'fbx': os.path.join(METADATA_DIR, 'ModelExportParamsFBX_Parts.xml'),
    'ply': os.path.join(METADATA_DIR, 'ModelExportParamsPLY_DensePoints.xml'),
    'las': os.path.join(METADATA_DIR, 'ModelExportParamsPLY_DensePoints.xml'),
}
MESH_FORMATS = ('obj', 'fbx')
CLOUD_FORMATS = ('ply', 'las')

TYPE_KEY = oracle.TYPE_KEY
ROTATION_KEYS = ('MvsExportRotationX', 'MvsExportRotationY',
                 'MvsExportRotationZ')
TRANSFORM_PRESET_KEY = 'MvsExportTransformationPreset'
PARTS_KEY = 'MvsMeshExportByParts'
NUMBER_KEY = 'MvsMeshExportNumberFormat'
LAYER_KEYS = {'colour': oracle.LAYER_KEYS['Color8'],
              'normal': oracle.LAYER_KEYS['Normal'],
              'unwrap': oracle.LAYER_KEYS['Unwrap']}
# A params file governs only the keys it names. The GUI export was made
# with the normal layer off and so does not name the layer's image format;
# a case that switches the layer on names it, or the format would be
# whatever the instance last held.
NORMAL_FORMAT = (('MvsMeshExportTexImgFormat_Normal_0', 'jpg'),
                 ('MvsMeshExportTexPixFormat_Normal_0', '24bppBGR'))

COORDINATE_TYPES = ('0', '1', '2')
# -90/-90/0 is what the owner's GUI export carries and what NA168's rotated
# type 2 sidecar echoed ("-90 -90 0").
ROTATIONS = {'r0': ('0.0', '0.0', '0.0'), 'r90': ('-90.0', '-90.0', '0.0')}
NUMBER_FORMATS = ('2', '3', '5', '6')

MESH, CLOUD, COLOR = 'mesh', 'cloud', 'color'

# The case list: one case per line, fields joined by this. It cannot occur
# in a Windows path and `for /f "delims=|"` splits on it. `for /f` DROPS an
# empty field, shifting every later one left, so a field that does not
# apply is written as UNUSED.
SEPARATOR = '|'
UNUSED = '-'
_CASE_ID = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,59}$')

CASE_LIST = 'probe_cases.txt'
PLAN = 'probe_plan.json'
SESSION_RESULTS = 'probe_session_results.txt'
RESULTS_JSON = 'probe_results.json'
REPORT_MD = 'probe_report.md'
PRESET_DIR = 'presets'
CASES_DIR = 'cases'
EVIDENCE_DIR = 'evidence'
SNAPSHOT_DIR = 'snapshots'
PROJECT_CENSUS = 'project_census.json'
SCHEMA = 1

OK, FAILED, SKIPPED = 'OK', 'FAILED', 'SKIPPED'
NOT_RUN = 'NOT RUN'

GLOBAL, SHIFTED, LOCAL = 'global', 'shifted', 'local'
NOT_READ, NOT_CLASSIFIED = 'not read', 'not classified'
# Global coordinates in the wrong hemisphere of their UTM zone. The 2026-10-02
# run reported every NA167 type 1 and type 2 export as LOCAL - easting
# 383,676 at north -9,372,946 is not local, it is 53N read from an alignment
# georeferenced under 53 SOUTH (FINDINGS 2026-10-02).
OTHER_HEMISPHERE = 'other hemisphere'

# The stages ProbeExportFrames.bat snapshots the registry at, in order.
SNAPSHOT_STAGES = ('before_boot', 'after_boot', 'after_load',
                   'after_exports', 'after_quit')
_LABEL = re.compile(r'^[A-Za-z0-9_]{1,40}$')
# The four values rs_preflight reads from the Workspace key, and no others.
WORKSPACE_VALUES = ('appConfig', 'appSharedConfig', 'isCleanInstall',
                    'lastRunVersion')
_PRIVATE_PREFIXES = ('eos', 'lic')

_CRS = re.compile(r'^[A-Za-z][A-Za-z0-9]*:[0-9]+$')
_HEADER_LINES = 12
_CHUNK = 1 << 18


class ProbeError(RuntimeError):
    """The probe cannot go on; the message says what to do next."""


class NotRead(Exception):
    """A file's coordinates were not read; the message says why. Reported
    as "not read" - never replaced by a guess."""


# ---------------------------------------------------------------------------
# The case matrix
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Case:
    """One line of the case list."""

    case_id: str
    kind: str          # MESH | CLOUD | COLOR
    questions: tuple   # which of (a)..(e) this case answers
    fmt: str           # 'obj' | 'fbx' | 'ply' | 'las'; '' for COLOR
    component: str
    model: str
    overrides: tuple   # ((key, value), ...) applied to the format's base
    what: str          # plain words, for the plan and the report


def _frame(cs_type: str, rotation: str, by_parts: bool) -> tuple:
    """The overrides that fix a case's frame. The transformation preset is
    always 'Custom': a named DCC preset carries a rotation of its own
    (rs-reference 06 sec. 3.6), and which of the two wins is not what
    these cases ask."""
    return ((TYPE_KEY, cs_type),
            *zip(ROTATION_KEYS, ROTATIONS[rotation]),
            (TRANSFORM_PRESET_KEY, 'Custom'),
            (PARTS_KEY, 'true' if by_parts else 'false'))


def _layers(colour: bool, normal: bool, unwrap: bool) -> tuple:
    switches = tuple((LAYER_KEYS[name], 'true' if on else 'false')
                     for name, on in (('colour', colour), ('normal', normal),
                                      ('unwrap', unwrap)))
    return switches + (NORMAL_FORMAT if normal else ())


def read_base(fmt: str, bases: dict | None = None) -> dict:
    """The keys a base preset names, through the repo's one params reader."""
    path = (bases or BASES)[fmt]
    try:
        return read_entries(path)
    except FileNotFoundError as exc:
        raise ProbeError(
            f'the {fmt.upper()} base preset {path} does not exist. The probe '
            'derives every scratch preset from it; restore the file (git '
            'status) before running.') from exc
    except (ParamsXmlError, OSError) as exc:
        raise ProbeError(f'the {fmt.upper()} base preset {path} cannot be '
                         f'read: {exc}') from exc


def effective_entries(base: dict, overrides) -> dict:
    """What a scratch preset names: the base with the overrides applied."""
    entries = dict(base)
    entries.update(overrides)
    return entries


def _same_entries(left: dict, right: dict) -> bool:
    """Do two presets set the same values, however they spell them?
    (RealityScan's own exports write a ticked box as -1, true or 0x1.)"""
    return (left.keys() == right.keys()
            and all(rs_preflight.same_value(left[key], right[key])
                    for key in left))


def _wanted(component: str, second_component: str | None, mesh_suffix: str,
            cloud_suffix: str, parts_suffix: str,
            vertex_colors: bool) -> list:
    """Every export a question asks for, in the order the session runs it.
    Two questions may ask for the same export; build_cases merges them."""
    mesh = f'{component}_{mesh_suffix}'
    cloud = f'{component}_{cloud_suffix}'
    parts = f'{component}_{parts_suffix}'
    cases: list = []

    def add(case_id, kind, questions, fmt, model, overrides, what,
            owner=component):
        cases.append(Case(case_id, kind, tuple(questions), fmt, owner, model,
                          tuple(overrides), what))

    def frames(fmt, kind, model):
        for cs_type in COORDINATE_TYPES:
            for rotation in ROTATIONS:
                turned = '/'.join(ROTATIONS[rotation])
                # The unturned type 2 exports are also what question (b)
                # compares offsets between.
                asks = 'ab' if (cs_type, rotation) == ('2', 'r0') else 'a'
                add(f'a_{fmt}_t{cs_type}_{rotation}', kind, asks, fmt, model,
                    _frame(cs_type, rotation, False),
                    f'{fmt.upper()}, coordinate type {cs_type}, rotation '
                    f'{turned}, one file')

    for fmt in MESH_FORMATS:
        frames(fmt, MESH, mesh)
    # The owner's dialog exactly as exported: a named DCC preset beside its
    # rotation, by parts, type 2. The one case that changes nothing.
    add('a_obj_gui_verbatim', MESH, 'a', 'obj', mesh, (),
        "OBJ, the owner's GUI export of the dialog, not one key changed")
    for cs_type in ('1', '2'):
        for number in NUMBER_FORMATS:
            add(f'c_obj_t{cs_type}_nf{number}', MESH, 'c', 'obj', mesh,
                _frame(cs_type, 'r0', False) + ((NUMBER_KEY, number),),
                f'OBJ, coordinate type {cs_type}, number format {number}')
    for tag, (colour, normal, unwrap) in (
            ('c', (True, False, False)), ('n', (False, True, False)),
            ('u', (False, False, True)), ('nu', (False, True, True)),
            ('cu', (True, False, True)), ('cn', (True, True, False))):
        names = [name for name, on in (('colour', colour), ('normal', normal),
                                       ('unwrap', unwrap)) if on]
        add(f'e_obj_layers_{tag}', MESH, 'e', 'obj', mesh,
            _frame('2', 'r0', False) + _layers(colour, normal, unwrap),
            'OBJ, coordinate type 2, layers on: ' + ', '.join(names))
    for fmt in MESH_FORMATS:
        add(f'd_{fmt}_parts_t2', MESH, 'bd', fmt, parts,
            _frame('2', 'r0', True),
            f'{fmt.upper()}, coordinate type 2, saved BY PARTS')
    # "Is the offset per part" is answered from the files: the parts of a
    # by-parts export, taken together, must span the box of the same
    # model written as ONE file under the same settings. When the parts
    # model is the mesh model this is the (a) export and merges into it.
    add('b_obj_t2_parts_whole', MESH, 'b', 'obj', parts,
        _frame('2', 'r0', False),
        'OBJ, coordinate type 2, the by-parts model as ONE file')
    if second_component:
        add('b_obj_t2_second', MESH, 'b', 'obj',
            f'{second_component}_{mesh_suffix}', _frame('2', 'r0', False),
            'OBJ, coordinate type 2, the SECOND component',
            owner=second_component)
    if vertex_colors:
        # Once, before the dense exports: colours live on the model in
        # memory and are never saved (ExportDeliverables.bat, PLY branch).
        add('p_vertex_colors', COLOR, '', '', cloud, (),
            f'colour the vertices of {cloud} in memory')
    for fmt in CLOUD_FORMATS:
        frames(fmt, CLOUD, cloud)
    return cases


def build_cases(component: str, second_component: str | None = None, *,
                mesh_suffix: str = 'Simplified_Textured',
                cloud_suffix: str = 'HighPoly_Raw',
                parts_suffix: str | None = None,
                vertex_colors: bool = True,
                bases: dict | None = None) -> list:
    """The cases questions (a)-(e) need, each export exactly once.

    Two questions often want the SAME export - number format 2 at type 2
    is also the (a) case for OBJ type 2, when 2 is what the base carries -
    and RealityScan would only write the same files twice. Exports are
    therefore compared by what their scratch preset would SET, and a
    repeat gives its question to the case already there.
    """
    if second_component == component:
        raise ProbeError(
            f'--second-component is the component itself ({component}). '
            'It is there to show whether two components share one offset; '
            'name another component, or leave it out.')
    wanted = _wanted(component, second_component, mesh_suffix, cloud_suffix,
                     parts_suffix or mesh_suffix, vertex_colors)
    base = {fmt: read_base(fmt, bases)
            for fmt in sorted({case.fmt for case in wanted if case.fmt})}
    kept: list = []
    settings: list = []
    for case in wanted:
        entries = (effective_entries(base[case.fmt], case.overrides)
                   if case.kind != COLOR else None)
        twin = next(
            (index for index, other in enumerate(kept)
             if entries is not None and settings[index] is not None
             and (other.fmt, other.model) == (case.fmt, case.model)
             and _same_entries(settings[index], entries)), None)
        if twin is None:
            kept.append(case)
            settings.append(entries)
            continue
        merged = sorted(set(kept[twin].questions) | set(case.questions))
        kept[twin] = replace(kept[twin], questions=tuple(merged))
    return kept


# ---------------------------------------------------------------------------
# Scratch presets, the case list, the plan
# ---------------------------------------------------------------------------

_ENTRY = re.compile(r'(<entry\s+key=")([^"]*)("\s+value=")([^"]*)(")')


def apply_overrides(text: str, overrides, source: str) -> str:
    """The base preset's text with each override applied.

    Text-level on purpose: only the value of a named key changes (or one
    entry line is added for a key the base does not name), so a scratch
    preset differs from its base in the overridden keys and in nothing
    else - byte for byte, line endings included.
    """
    for key, value in overrides:
        spelled = _xml_escape(value, {'"': '&quot;'})
        hits = [m for m in _ENTRY.finditer(text) if m.group(2) == key]
        if len(hits) > 1:
            raise ProbeError(f'{source} names {key} {len(hits)} times, so '
                             'it is not clear which one RealityScan reads. '
                             'Remove the duplicate from that file.')
        if hits:
            start, end = hits[0].span(4)
            text = text[:start] + spelled + text[end:]
            continue
        close = text.rfind('</')
        if close < 0:
            raise ProbeError(f'{source} has no closing root tag to add '
                             f'{key} before; it is not a params file.')
        eol = '\r\n' if '\r\n' in text else '\n'
        line_start = text.rfind('\n', 0, close) + 1
        entry = f'  <entry key="{key}" value="{spelled}"/>{eol}'
        text = text[:line_start] + entry + text[line_start:]
    return text


def preset_path(out_dir: str, case: Case) -> str:
    return os.path.join(out_dir, PRESET_DIR, case.case_id + '.xml')


def output_file(out_dir: str, case: Case) -> str:
    """<out>/cases/<id>/<component>.<ext>: a directory per case, so two
    cases never share a sidecar or a texture name."""
    return os.path.join(out_dir, CASES_DIR, case.case_id,
                        f'{case.component}.{case.fmt}')


def case_fields(out_dir: str, case: Case) -> tuple:
    """The six fields of a case's line, in the order the workflow script
    reads them."""
    if case.kind == COLOR:
        return (case.case_id, case.kind, case.component, case.model,
                UNUSED, UNUSED)
    return (case.case_id, case.kind, case.component, case.model,
            output_file(out_dir, case), preset_path(out_dir, case))


def _assert_field(case_id: str, name: str, value: str) -> None:
    """Refuse a field cmd would split, eat or EXECUTE.

    The workflow script hands each field to `call :one_case "%%A" ...` and
    echoes several of them: an `&` runs the rest of the line, `%` expands,
    `^` vanishes, and all of it exits 0 (the launcher's own audit,
    2026-08-07). Same rule as assert_bat_safe, for values that travel in
    the list file instead of on the command line.
    """
    bad = sorted(set(value) & (CMD_METACHARACTERS | {SEPARATOR}))
    if bad:
        raise ProbeError(
            f'case {case_id}: the {name} {value!r} contains {bad}, which '
            'cmd splits, eats or executes inside the workflow script. '
            'Rename it, or choose an --out directory without those '
            'characters.')
    if not value or value != value.strip() or not value.isascii() \
            or not value.isprintable():
        raise ProbeError(
            f'case {case_id}: the {name} {value!r} is empty, padded with '
            'spaces or not plain ASCII; the case list is read by cmd in '
            'its own code page and `for /f` drops an empty field. Rename '
            'it, or choose an --out directory in plain ASCII.')


def case_lines(out_dir: str, cases: list) -> list:
    """The lines of the case list, each one checked. Writes nothing, so a
    name cmd would mangle is refused before the output directory holds a
    half-prepared probe."""
    lines = []
    for case in cases:
        if not _CASE_ID.match(case.case_id):
            raise ProbeError(f'case id {case.case_id!r} is not a plain '
                             'token; it names files and a results line.')
        fields = case_fields(out_dir, case)
        for name, value in zip(('id', 'kind', 'component name',
                                'model name', 'output file',
                                'scratch preset'), fields):
            _assert_field(case.case_id, name, value)
        lines.append(SEPARATOR.join(fields))
    return lines


def write_case_list(out_dir: str, cases: list) -> str:
    """Write the case list file and return its path. CRLF, ASCII."""
    lines = case_lines(out_dir, cases)
    path = os.path.join(out_dir, CASE_LIST)
    with open(path, 'x', encoding='ascii', newline='') as handle:
        handle.write(''.join(line + '\r\n' for line in lines))
    return path


def write_scratch_presets(out_dir: str, cases: list,
                          bases: dict | None = None) -> dict:
    """Write <out>/presets/<case>.xml for every export case; returns
    {case id: the entries that file names}.

    Each file is read back with the repo's params reader and compared with
    what was meant, so a base this text-level edit does not fit (an entry
    spread over two lines, a key inside a comment) stops the probe here
    rather than exporting under a preset nobody wrote.
    """
    bases = bases or BASES
    os.makedirs(os.path.join(out_dir, PRESET_DIR), exist_ok=True)
    written: dict = {}
    for case in cases:
        if case.kind == COLOR:
            continue
        source = bases[case.fmt]
        base = read_base(case.fmt, bases)
        with open(source, encoding='utf-8', newline='') as handle:
            text = handle.read()
        path = preset_path(out_dir, case)
        with open(path, 'x', encoding='utf-8', newline='') as handle:
            handle.write(apply_overrides(text, case.overrides, source))
        meant = effective_entries(base, case.overrides)
        try:
            got = read_entries(path)
        except (ParamsXmlError, OSError) as exc:
            raise ProbeError(f'scratch preset {path} does not read back: '
                             f'{exc}. Nothing was launched.') from exc
        if got != meant:
            wrong = sorted(key for key in set(got) | set(meant)
                           if got.get(key) != meant.get(key))
            raise ProbeError(
                f'scratch preset {path} does not say what case '
                f'{case.case_id} means: {wrong} differ after the edit of '
                f'{source}. Nothing was launched; the base is not in the '
                'one-entry-per-line form this probe rewrites.')
        written[case.case_id] = got
    return written


def _inside(path: str, directory: str) -> bool:
    path, directory = (os.path.normcase(os.path.realpath(p))
                       for p in (path, directory))
    try:
        return os.path.commonpath([path, directory]) == directory
    except ValueError:
        # Different drives.
        return False


def _refuse_location(flag: str, path: str, project: str | None) -> None:
    """The two trees no file of a probe may land in: this repository and
    the directory of the project. Every directory the probe is handed is
    held to it - --out, --log-dir and the directory of --snapshot - not
    only the one it is told to put its exports in: the launcher writes the
    run log, the resource trace and the preflight report into --log-dir,
    and a snapshot holds decoded registry settings (review 2026-10-02:
    only --out was checked)."""
    if _inside(path, REPO):
        raise ProbeError(
            f'{flag} {path} is inside the repository ({REPO}). What a probe '
            'writes is data - exports, scratch presets, run logs, the '
            'preflight report, registry snapshots - and a scratch preset '
            'beside Metadata is how a test preset ends up in production. '
            'Choose a directory outside the repo.')
    if project is None:
        return
    project_dir = os.path.dirname(os.path.abspath(project))
    if _inside(path, project_dir):
        raise ProbeError(
            f'{flag} {path} is inside the directory of the project '
            f'({project_dir}). That tree holds the project and its '
            'deliverables and is not written to by a probe. Choose a '
            'directory somewhere else.')


def check_log_dir(log_dir: str | None, project: str) -> None:
    """Refuse a --log-dir the probe must not write into. Unlike --out it
    need not be empty: the launcher pairs its files by a time stamp and
    never writes over one (default: <out>/logs)."""
    if log_dir is not None:
        _refuse_location('--log-dir', log_dir, project)


def check_out_dir(out_dir: str, project: str) -> None:
    """Refuse an output directory the probe must not write into."""
    _refuse_location('--out', out_dir, project)
    if os.path.exists(out_dir) and (not os.path.isdir(out_dir)
                                    or os.listdir(out_dir)):
        raise ProbeError(
            f'--out {out_dir} already exists and is not an empty '
            'directory. What a probe session writes is evidence and is '
            'never written over or mixed with another run (a --dry-run '
            'leaves its presets and plan there too). Choose a new '
            'directory.')


def resolve_crs(crs: str | None, flight_log: str | None) -> str:
    """The authority:id to pin, from --crs or the flight log's zone tag."""
    if not crs and flight_log:
        derived = crs_for_flight_log(flight_log)
        if not derived:
            raise ProbeError(
                f'--flight-log {flight_log} carries no UTM zone tag in its '
                'name (the form is ..._53N_UTM.txt), so no coordinate '
                'system can be derived from it. Pass --crs (for example '
                'epsg:32653).')
        crs = derived
    if not crs:
        raise ProbeError(
            'no coordinate system: pass --crs (for example epsg:32653) or '
            'a zone-tagged --flight-log. Coordinate types 1 and 2 are '
            'written in the project output system, and unpinned that is '
            'whatever the application last held (H2077 went out stamped '
            'UTM 57S for a 53N cruise, 2026-08-14).')
    crs = crs.strip().lower()
    if not _CRS.match(crs):
        raise ProbeError(f'--crs {crs!r} is not authority:id (for example '
                         'epsg:32653).')
    return crs


def prepare(out_dir: str, project: str, cases: list, *, crs: str,
            flight_log: str | None, instance: str, dry_run: bool,
            bases: dict | None = None) -> dict:
    """Create the output directory with everything the session reads, and
    return the plan (also written as probe_plan.json)."""
    bases = bases or BASES
    check_out_dir(out_dir, project)
    case_lines(out_dir, cases)
    os.makedirs(out_dir, exist_ok=True)
    named = write_scratch_presets(out_dir, cases, bases)
    for case in cases:
        if case.kind != COLOR:
            os.makedirs(os.path.dirname(output_file(out_dir, case)))
    case_list = write_case_list(out_dir, cases)

    used = sorted({case.fmt for case in cases if case.fmt})
    digests = {}
    for fmt in used:
        with open(bases[fmt], 'rb') as handle:
            digests[fmt] = hashlib.sha256(handle.read()).hexdigest()
    plan = {
        'schema': SCHEMA,
        'created': time.strftime('%Y-%m-%d %H:%M:%S'),
        'dry_run': dry_run,
        'project': project,
        'out': out_dir,
        'crs': crs,
        'flight_log': flight_log,
        'instance': instance,
        'case_list': case_list,
        'bases': {fmt: bases[fmt] for fmt in used},
        'base_sha256': digests,
        'cases': [{
            'id': case.case_id,
            'kind': case.kind,
            'questions': list(case.questions),
            'format': case.fmt,
            'component': case.component,
            'model': case.model,
            'what': case.what,
            'overrides': [list(pair) for pair in case.overrides],
            'entries': named.get(case.case_id),
            'preset': (preset_path(out_dir, case)
                       if case.kind != COLOR else None),
            'output': (output_file(out_dir, case)
                       if case.kind != COLOR else None),
        } for case in cases],
    }
    with open(os.path.join(out_dir, PLAN), 'x', encoding='utf-8') as handle:
        json.dump(plan, handle, indent=1)
    return plan


def load_plan(out_dir: str) -> dict:
    path = os.path.join(out_dir, PLAN)
    try:
        with open(path, encoding='utf-8') as handle:
            plan = json.load(handle)
    except FileNotFoundError as exc:
        raise ProbeError(
            f'{path} does not exist: {out_dir} is not a directory this '
            'probe prepared. Pass the --out directory of a probe run.'
        ) from exc
    except (OSError, ValueError) as exc:
        raise ProbeError(f'{path} cannot be read: {exc}') from exc
    if not isinstance(plan, dict) or plan.get('schema') != SCHEMA:
        raise ProbeError(f'{path} is not a schema {SCHEMA} probe plan.')
    return plan


# ---------------------------------------------------------------------------
# Launch
# ---------------------------------------------------------------------------

@contextlib.contextmanager
def _environment(values: dict):
    """os.environ with `values` laid over it, put back afterwards.
    run_batch_script copies os.environ for the child, so this is how the
    workflow script gets its variables."""
    saved = {name: os.environ.get(name) for name in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def launcher(instance: str, settings=None) -> RealityScanCLI:
    """The RealityScanCLI a session will run through - after the checks
    that cost nothing, so a refusal comes before the output directory is
    written (a refused run would otherwise use it up)."""
    interpreter = sys.executable or ''
    if not interpreter or set(interpreter) & set('%"'):
        raise ProbeError(
            f'this interpreter ({interpreter!r}) cannot be handed to the '
            'workflow script: its path is empty or holds % or ", which '
            'cmd expands or unbalances. Run the probe with an interpreter '
            'installed on a plain path.')
    settings = settings if settings is not None else SettingsStore()
    cli = RealityScanCLI(logger, settings, instance_name=instance)
    if cli.is_instance_running():
        raise ProbeError(
            f'a RealityScan instance named {instance} is already running. '
            'run_batch_script would -quit it before booting, and this '
            'probe never ends an instance it did not start. Close it '
            'yourself if it is a leftover of an earlier probe (check for a '
            'running operation first), or pass --instance with a name that '
            'is free.')
    return cli


def launch(cli: RealityScanCLI, plan: dict, log_dir: str | None = None):
    """Run the session through RealityScanCLI.run_batch_script, which
    owns the preflight gate, the instance lock, marker hygiene and the
    verified shutdown. Returns its WorkflowResult."""
    # RS_HEADLESS and RS_CACHE_DIR as every other driver resolves them; the
    # instance is the probe's own whatever the machine's settings say.
    overlay = dict(realityscan_env(cli.settings),
                   RS_INSTANCE=plan['instance'],
                   RS_PROJECT_CRS=plan['crs'],
                   RS_PROBE_PYTHON=sys.executable)
    with _environment(overlay):
        return cli.run_batch_script(
            SCRIPT, [plan['project'], plan['out'], plan['case_list']],
            log_dir or os.path.join(plan['out'], 'logs'))


# ---------------------------------------------------------------------------
# Registry snapshots (question f)
# ---------------------------------------------------------------------------

def snapshot_keys(bases: dict | None = None) -> list:
    """The settings a snapshot decodes BY NAME: the app pins the preflight
    reads, plus every key the base presets name.

    The export keys are here because the export dialog's state is what an
    unnamed key falls back to. If RealityScan keeps that state in the
    registry under these names, the snapshots show whether an export under
    a preset writes it through; if it does not, they are listed as not
    stored. Nothing else is decoded, and an account or licence setting
    never is.
    """
    keys = list(rs_preflight.READABLE_APP_SETTINGS)
    for fmt in sorted(bases or BASES):
        keys += sorted(read_base(fmt, bases))
    return [key for key in dict.fromkeys(keys)
            if not key.lower().startswith(_PRIVATE_PREFIXES)]


def _fingerprint(raw) -> dict:
    """What a snapshot keeps of one raw registry value: that it is there,
    its size and a SHA-256. Never the value."""
    if raw is None:
        return {'present': False}
    if isinstance(raw, (bytes, bytearray)):
        return {'present': True, 'kind': 'binary', 'size': len(raw),
                'sha256': hashlib.sha256(bytes(raw)).hexdigest()}
    return {'present': True, 'kind': type(raw).__name__,
            'sha256': hashlib.sha256(repr(raw).encode('utf-8')).hexdigest()}


def _snapshot(label: str, reader, bases: dict | None) -> dict:
    """What a snapshot keeps of the four Workspace values `reader` gives:
    a fingerprint of each, and the named settings decoded from appConfig
    through rs_preflight.read_app_config - which hands out only the
    settings asked for and refuses eos* and lic* outright."""
    held: dict = {}

    def read(name):
        # One read per value, so the hash and the decoded settings are of
        # the same bytes even while RealityScan is writing.
        if name not in held:
            held[name] = reader(name)
        return held[name]

    values = {}
    for name in WORKSPACE_VALUES:
        try:
            values[name] = _fingerprint(read(name))
        except OSError as exc:
            values[name] = {'present': None, 'error': str(exc)}
    config = rs_preflight.read_app_config(read, keys=snapshot_keys(bases))
    build = rs_preflight.read_build(read)
    return {
        'schema': SCHEMA,
        'label': label,
        'taken': time.strftime('%Y-%m-%d %H:%M:%S'),
        'build': '.'.join(str(part) for part in build) if build else None,
        'values': values,
        'settings': dict(config),
        'settings_not_stored': list(config.absent),
        'settings_unreadable': list(config.unreadable),
        'records_declared': config.declared,
        'records_decoded': config.decoded,
        'decode_problem': config.problem,
    }


def _write_snapshot(out_dir: str, name: str, snapshot: dict) -> str:
    directory = os.path.join(out_dir, SNAPSHOT_DIR)
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, name)
    try:
        with open(path, 'x', encoding='utf-8') as handle:
            json.dump(snapshot, handle, indent=1)
    except FileExistsError as exc:
        raise ProbeError(
            f'{path} already exists. A snapshot is evidence of one moment '
            'and is never written over; use another label or a new --out '
            'directory.') from exc
    return path


def take_snapshot(label: str, out_dir: str, registry_reader=None,
                  bases: dict | None = None) -> str:
    """Write <out>/snapshots/registry_<label>.json and return its path.

    `registry_reader(name)` returns one raw value of RealityScan's
    Workspace key or None; the default is rs_preflight's own read-only
    reader. The appConfig blob also holds the account's sign-in state, so a
    snapshot stores a hash of each raw value and the decoded value only of
    the settings snapshot_keys() names.

    Only into the --out directory of a probe run - one that holds its
    probe_plan.json, which run() writes only where --out was allowed. Any
    other existing directory used to be accepted, so
    `--snapshot x <repo>/.../Metadata` put decoded registry settings into
    the repository.
    """
    if not _LABEL.match(label):
        raise ProbeError(f'snapshot label {label!r} is not a plain token '
                         '(letters, digits, underscore).')
    _refuse_location('--snapshot', out_dir, None)
    if not os.path.isdir(out_dir):
        raise ProbeError(f'{out_dir} is not a directory; a snapshot goes '
                         'into the --out directory of a probe run.')
    load_plan(out_dir)
    snapshot = _snapshot(label, registry_reader
                         or rs_preflight.read_workspace_value, bases)
    snapshot['registry_key'] = rs_preflight.REGISTRY_SHOWN
    return _write_snapshot(out_dir, f'registry_{label}.json', snapshot)


def project_app_configs(project: str) -> list:
    """The appConfigN.dat files a saved project keeps in its data folder
    (rs-reference 11 sec. 8.1): the app settings as they stood at a save."""
    found = []
    for item in scene_bundle(project):
        if os.path.isdir(item):
            found += [os.path.join(item, name)
                      for name in sorted(os.listdir(item))
                      if re.fullmatch(r'appConfig\d*\.dat', name,
                                      re.IGNORECASE)]
    return found


def snapshot_project(project: str, out_dir: str,
                     bases: dict | None = None) -> list:
    """Fingerprint each appConfigN.dat of the project into
    <out>/snapshots/project_<name>.json, exactly as a registry snapshot
    fingerprints the registry's appConfig.

    "Does -load restore the project's settings" needs to know what the
    project stores. The file is read, never copied: on NA167 it is within
    a few bytes of the size of the registry blob, so it is treated as the
    same serialisation with the same sign-in state inside it.
    """
    written = []
    for path in project_app_configs(project):
        try:
            with open(path, 'rb') as handle:
                blob = handle.read()
        except OSError as exc:
            logger.warning('%s could not be read (%s): the registry '
                           'snapshots will not be compared with it', path,
                           exc)
            continue
        name = os.path.basename(path)
        snapshot = _snapshot(
            name, lambda value, blob=blob:
            blob if value == 'appConfig' else None, bases)
        snapshot['project_file'] = path
        written.append(_write_snapshot(
            out_dir, f'project_{os.path.splitext(name)[0]}.json', snapshot))
    return written


def project_census(project: str) -> dict:
    """{path relative to the project's directory: [size, mtime_ns]} for
    the .rsproj and every file of its data folder. Stat only."""
    root = os.path.dirname(os.path.abspath(project))
    files: dict = {}

    def note(path: str) -> None:
        try:
            stat = os.stat(path)
        except OSError:
            return
        files[os.path.relpath(path, root)] = [stat.st_size, stat.st_mtime_ns]

    for item in scene_bundle(project):
        if os.path.isfile(item):
            note(item)
            continue
        for directory, _dirs, names in os.walk(item):
            for name in names:
                note(os.path.join(directory, name))
    return files


def compare_census(before: dict, after: dict) -> dict:
    """What a session did to the project on disk. It never saves, so the
    answer should be nothing - and that is counted, not assumed."""
    return {
        'files_before': len(before),
        'files_after': len(after),
        'changed': sorted(name for name in set(before) & set(after)
                          if before[name] != after[name]),
        'added': sorted(set(after) - set(before)),
        'removed': sorted(set(before) - set(after)),
    }


def diff_snapshots(before: dict, after: dict) -> dict:
    """What changed between two snapshots, by name."""
    raw = [name for name in WORKSPACE_VALUES
           if before['values'].get(name) != after['values'].get(name)]
    old, new = before['settings'], after['settings']
    return {
        'from': before['label'],
        'to': after['label'],
        'raw_values_changed': raw,
        'settings_changed': {key: [old[key], new[key]]
                             for key in sorted(set(old) & set(new))
                             if old[key] != new[key]},
        'settings_appeared': {key: new[key]
                              for key in sorted(set(new) - set(old))},
        'settings_gone': {key: old[key]
                          for key in sorted(set(old) - set(new))},
    }


def _load_snapshots(out_dir: str, prefix: str) -> tuple:
    """({label: snapshot}, [what could not be read]) for the snapshot
    files named <prefix>_<label>.json."""
    directory = os.path.join(out_dir, SNAPSHOT_DIR)
    names = sorted(os.listdir(directory)) if os.path.isdir(directory) else []
    found: dict = {}
    unreadable: list = []
    for name in names:
        match = re.fullmatch(prefix + r'_(\w+)\.json', name)
        if not match:
            continue
        try:
            with open(os.path.join(directory, name),
                      encoding='utf-8') as handle:
                found[match.group(1)] = json.load(handle)
        except (OSError, ValueError) as exc:
            unreadable.append(f'{name}: {exc}')
    return found, unreadable


def _held(snapshot: dict, key: str) -> str:
    """How one snapshot holds a named setting."""
    if key in snapshot['settings']:
        return snapshot['settings'][key]
    if key in snapshot['settings_unreadable']:
        return 'not readable'
    return 'not stored'


def analyse_snapshots(out_dir: str) -> dict:
    """Question (f): what changed in the registry from stage to stage, and
    how each stage compares with the settings the PROJECT stores - which
    is what "does -load restore appConfigN.dat" comes down to."""
    found, unreadable = _load_snapshots(out_dir, 'registry')
    stored, more = _load_snapshots(out_dir, 'project')
    order = ([stage for stage in SNAPSHOT_STAGES if stage in found]
             + sorted(set(found) - set(SNAPSHOT_STAGES)))
    columns = {snapshot['label']: snapshot for snapshot in stored.values()}
    columns.update((label, found[label]) for label in order)
    keys: dict = {}
    for snapshot in columns.values():
        keys.update(dict.fromkeys(list(snapshot['settings'])
                                  + snapshot['settings_not_stored']
                                  + snapshot['settings_unreadable']))
    differing = {}
    for key in keys:
        row = {label: _held(snapshot, key)
               for label, snapshot in columns.items()}
        if len(set(row.values())) > 1:
            differing[key] = row
    census = None
    path = os.path.join(out_dir, PROJECT_CENSUS)
    if os.path.isfile(path):
        try:
            with open(path, encoding='utf-8') as handle:
                census = json.load(handle)
        except (OSError, ValueError) as exc:
            unreadable.append(f'{PROJECT_CENSUS}: {exc}')
    return {
        'taken': order,
        'missing': [s for s in SNAPSHOT_STAGES if s not in found],
        'unreadable': unreadable + more,
        'named_settings': len(keys),
        'decode_problems': {label: snapshot['decode_problem']
                            for label, snapshot in columns.items()
                            if snapshot['decode_problem']},
        'build': found[order[0]]['build'] if order else None,
        'steps': [diff_snapshots(found[a], found[b])
                  for a, b in zip(order, order[1:])],
        'columns': list(columns),
        'settings_that_differ': differing,
        'project_files': [{
            'file': snapshot['label'],
            'size': snapshot['values']['appConfig'].get('size'),
            'registry_identical_at': [
                stage for stage in order
                if found[stage]['values']['appConfig'].get('sha256')
                == snapshot['values']['appConfig'].get('sha256')],
        } for snapshot in stored.values()],
        'project_census': census,
    }


# ---------------------------------------------------------------------------
# Reading coordinates out of the exported files
# ---------------------------------------------------------------------------

class _NumberStats:
    """How the numbers of an ASCII file are written: decimals, significant
    digits, exponent notation."""

    def __init__(self) -> None:
        self.decimals: Counter = Counter()
        self.scientific = 0
        self.significant = 0
        self.tokens = 0

    def add(self, token: bytes) -> None:
        self.tokens += 1
        text = token.lower()
        mantissa, exponent, _ = text.partition(b'e')
        whole, _, fraction = mantissa.partition(b'.')
        if exponent:
            self.scientific += 1
        else:
            self.decimals[len(fraction)] += 1
        digits = len((whole.lstrip(b'+-') + fraction).lstrip(b'0'))
        if digits > self.significant:
            self.significant = digits

    def as_dict(self) -> dict:
        written = sorted(self.decimals)
        return {
            'numbers': self.tokens,
            'decimals_min': written[0] if written else None,
            'decimals_max': written[-1] if written else None,
            'decimals_most_common': (self.decimals.most_common(1)[0][0]
                                     if written else None),
            'decimals_histogram': {str(count): self.decimals[count]
                                   for count in written},
            'significant_digits_max': self.significant,
            'scientific_notation': self.scientific,
        }


class _Box:
    def __init__(self) -> None:
        self.low = [math.inf] * 3
        self.high = [-math.inf] * 3
        self.count = 0

    def add(self, point) -> None:
        for axis, value in enumerate(point):
            if value < self.low[axis]:
                self.low[axis] = value
            if value > self.high[axis]:
                self.high[axis] = value
        self.count += 1

    def span(self, low, high, count: int) -> None:
        for axis in range(3):
            self.low[axis] = min(self.low[axis], float(low[axis]))
            self.high[axis] = max(self.high[axis], float(high[axis]))
        self.count += count

    def check(self) -> None:
        if not all(math.isfinite(v) for v in self.low + self.high):
            raise NotRead('its coordinates are not all finite numbers')


_OBJ_DECLARED = re.compile(rb'#\s*(\d+)\s+vertices,\s*(\d+)\s+faces')


def obj_coordinates(path: Path) -> dict:
    """Bounding box, counts and number format of an OBJ, from its `v`
    lines. Streamed in binary: a deliverable OBJ runs to hundreds of MB."""
    box, stats = _Box(), _NumberStats()
    faces = 0
    header: list = []
    samples: list = []
    declared = None
    in_header = True
    with path.open('rb') as handle:
        for line in handle:
            head = line[:2]
            if head == b'v ':
                in_header = False
                parts = line.split()
                try:
                    point = (float(parts[1]), float(parts[2]),
                             float(parts[3]))
                except (IndexError, ValueError) as exc:
                    raise NotRead(f'vertex line {box.count + 1} is not '
                                  'three numbers') from exc
                box.add(point)
                for token in parts[1:4]:
                    stats.add(token)
                if len(samples) < 3:
                    samples.append(line.strip().decode('ascii', 'replace'))
            elif head == b'f ':
                faces += 1
            elif head[:1] == b'#':
                if in_header and len(header) < _HEADER_LINES \
                        and line.strip(b'# \r\n'):
                    header.append(line.strip().decode('ascii', 'replace'))
                match = _OBJ_DECLARED.match(line)
                if match and declared is None:
                    declared = (int(match.group(1)), int(match.group(2)))
            elif line.strip():
                in_header = False
    if not box.count:
        raise NotRead('it holds no "v" line')
    box.check()
    return {
        'read': True, 'source': 'its "v" lines', 'count': box.count,
        'low': box.low, 'high': box.high, 'numbers': stats.as_dict(),
        'samples': samples, 'header': header, 'faces': faces,
        'declared_vertices': declared[0] if declared else None,
        'declared_faces': declared[1] if declared else None,
    }


_PLY_TYPES = {
    'char': 'i1', 'int8': 'i1', 'uchar': 'u1', 'uint8': 'u1',
    'short': 'i2', 'int16': 'i2', 'ushort': 'u2', 'uint16': 'u2',
    'int': 'i4', 'int32': 'i4', 'uint': 'u4', 'uint32': 'u4',
    'float': 'f4', 'float32': 'f4', 'double': 'f8', 'float64': 'f8',
}
_PLY_ENCODINGS = {'ascii': '', 'binary_little_endian': '<',
                  'binary_big_endian': '>'}


def _ply_header(handle) -> tuple:
    """(encoding, [(element, count, [(type or None for a list, name)])])."""
    if handle.readline().strip() != b'ply':
        raise NotRead('it does not start with the line "ply"')
    encoding = None
    elements: list = []
    for _ in range(10000):
        line = handle.readline()
        if not line:
            raise NotRead('the file ends inside its header')
        words = line.decode('ascii', 'replace').split()
        if not words or words[0] in ('comment', 'obj_info'):
            continue
        if words[0] == 'end_header':
            return encoding, elements
        if words[0] == 'format' and len(words) >= 2:
            encoding = words[1]
        elif words[0] == 'element' and len(words) == 3 \
                and words[2].isdigit():
            elements.append((words[1], int(words[2]), []))
        elif words[0] == 'property' and elements and len(words) >= 3:
            listed = words[1] == 'list'
            elements[-1][2].append((None if listed else words[1], words[-1]))
        else:
            raise NotRead('its header holds a line this reader does not '
                          f'know: {" ".join(words)!r}')
    raise NotRead('its header does not end within 10000 lines')


def _fixed_size(properties: list, what: str) -> int:
    size = 0
    for kind, name in properties:
        if kind is None:
            raise NotRead(f'{what} holds a list property ({name}), so its '
                          'records have no fixed size to step over')
        if kind not in _PLY_TYPES:
            raise NotRead(f'{what} stores {name} as "{kind}", a type this '
                          'reader does not know')
        size += int(_PLY_TYPES[kind][1])
    return size


def ply_coordinates(path: Path) -> dict:
    """Bounding box of a PLY's vertex element, ASCII or binary."""
    with path.open('rb') as handle:
        encoding, elements = _ply_header(handle)
        if encoding not in _PLY_ENCODINGS:
            raise NotRead(f'its format line says {encoding!r}, which is '
                          'not ascii or binary')
        names = [name for name, _count, _props in elements]
        if 'vertex' not in names:
            raise NotRead('its header declares no vertex element')
        index = names.index('vertex')
        _, count, properties = elements[index]
        columns = [name for _kind, name in properties]
        if any(axis not in columns for axis in 'xyz'):
            raise NotRead('its vertex element has no x, y and z properties')
        if not count:
            raise NotRead('its header declares zero vertices')
        stored = {axis: properties[columns.index(axis)][0] for axis in 'xyz'}
        box = _Box()
        stats = None
        if encoding == 'ascii':
            last = max(columns.index(axis) for axis in 'xyz')
            if any(kind is None for kind, _ in properties[:last]):
                raise NotRead('a list property comes before x, y, z in its '
                              'vertex element, so their columns are not '
                              'fixed')
            for _ in range(sum(c for _n, c, _p in elements[:index])):
                handle.readline()
            stats = _NumberStats()
            picks = [columns.index(axis) for axis in 'xyz']
            for row in range(count):
                parts = handle.readline().split()
                try:
                    tokens = [parts[pick] for pick in picks]
                    box.add([float(token) for token in tokens])
                except (IndexError, ValueError) as exc:
                    raise NotRead(f'vertex {row + 1} of {count} is missing '
                                  'or is not numbers') from exc
                for token in tokens:
                    stats.add(token)
        else:
            try:
                import numpy as np
            except ImportError as exc:
                raise NotRead('numpy is not installed, and a binary PLY is '
                              'not read without it') from exc
            for name, rows, props in elements[:index]:
                handle.seek(rows * _fixed_size(props, f'element {name}'), 1)
            _fixed_size(properties, 'its vertex element')
            order = _PLY_ENCODINGS[encoding]
            record = np.dtype([(f'p{position}', order + _PLY_TYPES[kind])
                               for position, (kind, _name)
                               in enumerate(properties)])
            fields = [f'p{columns.index(axis)}' for axis in 'xyz']
            left = count
            while left:
                rows = np.fromfile(handle, dtype=record,
                                   count=min(left, _CHUNK))
                if not len(rows):
                    raise NotRead(f'it ends {left} vertices short of the '
                                  f'{count} its header declares')
                box.span([rows[f].min() for f in fields],
                         [rows[f].max() for f in fields], len(rows))
                left -= len(rows)
    box.check()
    return {
        'read': True, 'count': box.count, 'low': box.low, 'high': box.high,
        'source': f'its vertex element ({encoding})',
        'stored_as': stored,
        'numbers': stats.as_dict() if stats else None,
    }


def las_coordinates(path: Path) -> dict:
    """Bounding box of a LAS: the header's min/max with its scale and
    offset, and - where the records can be read - the box of the records
    themselves, which is what a reader actually gets."""
    try:
        declared = oracle.las_point_count(path)
    except (ValueError, OSError) as exc:
        raise NotRead(str(exc)) from exc
    with path.open('rb') as handle:
        head = handle.read(227)
        data_offset = struct.unpack_from('<I', head, 96)[0]
        point_format = head[104]
        record = struct.unpack_from('<H', head, 105)[0]
        scale = struct.unpack_from('<3d', head, 131)
        offset = struct.unpack_from('<3d', head, 155)
        max_x, min_x, max_y, min_y, max_z, min_z = struct.unpack_from(
            '<6d', head, 179)
        result = {
            'read': True, 'count': declared,
            'version': f'{head[24]}.{head[25]}',
            'point_format': point_format & 0x7F, 'record_bytes': record,
            'scale': list(scale), 'offset': list(offset),
            'header_low': [min_x, min_y, min_z],
            'header_high': [max_x, max_y, max_z],
            'low': [min_x, min_y, min_z], 'high': [max_x, max_y, max_z],
            'source': 'its header (min/max)', 'numbers': None,
            'header_matches_records': None,
        }
        if not declared:
            raise NotRead('its header declares zero points')
        if point_format & 0x80:
            result['records_not_read'] = 'the records are LAZ-compressed'
            return result
        try:
            import numpy as np
        except ImportError:
            result['records_not_read'] = 'numpy is not installed'
            return result
        if record < 12:
            raise NotRead(f'its point records are {record} bytes, too '
                          'short to hold X, Y and Z')
        layout = np.dtype({'names': ['X', 'Y', 'Z'], 'formats': ['<i4'] * 3,
                           'offsets': [0, 4, 8], 'itemsize': record})
        handle.seek(data_offset)
        box = _Box()
        left = declared
        while left:
            rows = np.fromfile(handle, dtype=layout, count=min(left, _CHUNK))
            if not len(rows):
                raise NotRead(f'it ends {left} points short of the '
                              f'{declared} its header declares')
            box.span(
                [rows[a].min() * scale[i] + offset[i]
                 for i, a in enumerate('XYZ')],
                [rows[a].max() * scale[i] + offset[i]
                 for i, a in enumerate('XYZ')], len(rows))
            left -= len(rows)
    box.check()
    slack = [abs(step) * 1.5 + 1e-9 for step in scale]
    result.update({
        'low': box.low, 'high': box.high,
        'source': 'its point records (X, Y, Z times scale plus offset)',
        'header_matches_records': all(
            abs(box.low[i] - result['header_low'][i]) <= slack[i]
            and abs(box.high[i] - result['header_high'][i]) <= slack[i]
            for i in range(3)),
    })
    return result


def fbx_coordinates(path: Path) -> dict:
    """Bounding box of an FBX's Objects/Geometry/Vertices - through
    modules.export_oracle's FBX reader and nothing else. That reader counts
    polygons, materials and texture names today and exposes no vertices;
    until it has `fbx_vertex_bounds(path) -> (low, high, count)` an FBX is
    reported as not read. Its frame is never inferred from the OBJ made by
    the same case settings: whether the FBX writer converts axes or units
    is one of the things this probe is here to see.
    """
    reader = getattr(oracle, 'fbx_vertex_bounds', None)
    if reader is None:
        raise NotRead('modules.export_oracle exposes no FBX vertex reader '
                      '(fbx_vertex_bounds), and the probe does not guess '
                      "at an FBX's coordinates")
    try:
        low, high, count = reader(path)
    except (ValueError, OSError) as exc:
        raise NotRead(f'export_oracle.fbx_vertex_bounds could not read it: '
                      f'{exc}') from exc
    if not count:
        raise NotRead('its Geometry objects hold no vertices')
    # The vertices are in each Geometry's own space. Where the writer put a
    # Model transform or a unit/axis setting, it is recorded beside the box
    # as written, so a shift or a unit conversion that lives there is seen
    # rather than read as the frame of the raw vertices.
    try:
        placement = oracle.fbx_placement(path)
    except (AttributeError, ValueError, OSError) as exc:
        placement = {'not_read': str(exc)}
    return {'read': True, 'count': int(count),
            'low': [float(v) for v in low], 'high': [float(v) for v in high],
            'source': 'its Objects/Geometry/Vertices arrays (Geometry space; '
                      'see placement for Model transforms and units)',
            'placement': placement,
            'numbers': None}


_READERS = {'.obj': obj_coordinates, '.ply': ply_coordinates,
            '.las': las_coordinates, '.laz': las_coordinates,
            '.fbx': fbx_coordinates}


def read_coordinates(path: Path) -> dict:
    """{'read': True, 'low', 'high', 'count', 'source', ...} from the file
    itself, or {'read': False, 'why_not': ...}."""
    reader = _READERS.get(path.suffix.lower())
    try:
        if reader is None:
            raise NotRead(f'the probe has no reader for {path.suffix} files')
        return reader(path)
    except NotRead as exc:
        return {'read': False, 'why_not': str(exc)}
    except OSError as exc:
        return {'read': False, 'why_not': f'the file could not be read '
                                          f'({exc})'}


# ---------------------------------------------------------------------------
# Sidecars
# ---------------------------------------------------------------------------

def _wrapped(sidecar: Path):
    """A sidecar holds sibling top-level tags and no root (rs-reference 09
    sec. 2.21.1): wrap it before parsing."""
    raw = sidecar.read_text(encoding='utf-8-sig', errors='replace')
    return ET.fromstring(f'<rsInfo>{raw}</rsInfo>')


def read_sidecar(sidecar: Path) -> dict:
    """Everything a sidecar records about the export: the <Model> tag as
    cesium_placement.parse_rsinfo reads it, plus every attribute of
    <Model> and <ModelExport> and of each <LayerN>, verbatim."""
    record: dict = {'file': sidecar.name}
    try:
        root = _wrapped(sidecar)
    except (OSError, ET.ParseError) as exc:
        record['error'] = f'it is not readable as XML ({exc})'
        return record
    record['tags'] = [child.tag for child in root]
    model = root.find('Model')
    if model is not None:
        record['model'] = dict(model.attrib)
        record['matrix_stored_as'] = [
            where for where, there in (
                ('attribute', 'transformToModel' in model.attrib),
                ('element', model.find('transformToModel') is not None))
            if there]
    export = root.find('ModelExport')
    if export is not None:
        record['export'] = dict(export.attrib)
        record['layers'] = [dict(child.attrib, tag=child.tag)
                            for child in export
                            if re.fullmatch(r'Layer\d+', child.tag)]
    try:
        info = cp.parse_rsinfo(sidecar)
    except cp.PlacementError as exc:
        record['error'] = str(exc)
        return record
    record['transform'] = list(info.transform) if info.transform else None
    record['crs'] = info.epsg or info.crs_name or info.crs_proj
    return record


def sidecar_numbers(sidecar: Path) -> list:
    """[(where, value)] for every number a sidecar holds, attribute or
    element text - so an offset can be LOOKED FOR rather than assumed to
    sit in transformToModel."""
    found: list = []
    try:
        root = _wrapped(sidecar)
    except (OSError, ET.ParseError):
        return found

    def collect(where: str, text: str | None) -> None:
        tokens = (text or '').split()
        try:
            values = [float(token) for token in tokens]
        except ValueError:
            return
        for index, value in enumerate(values):
            place = f'{where}[{index}]' if len(values) > 1 else where
            found.append((place, value))

    for element in root.iter():
        if element is root:
            continue
        for name, value in element.attrib.items():
            collect(f'<{element.tag}> attribute {name}', value)
        collect(f'<{element.tag}> text', element.text)
    return found


def locate_sidecar(model: Path) -> tuple:
    """(sidecar path or None, 'per file' | 'per set' | 'none').

    'per set' is a part with no sidecar of its own beside a
    ``<stem>.<ext>.rsInfo`` and no ``<stem>.<ext>``: a set-level sidecar.
    Looked for here, not through export_oracle.find_sidecar, which since
    the 2026-10-02 run (one sidecar per part, FINDINGS) accepts only a
    part's own - the probe reports what is on disk, whatever the oracle
    accepts.
    """
    own = cp.find_rsinfo(model)
    if own is not None:
        return own, 'per file'
    match = oracle.PART_RE.match(model.stem)
    whole = (model.with_name(match.group('stem') + model.suffix)
             if match else None)
    if whole is not None and not whole.is_file():
        shared = cp.find_rsinfo(whole)
        if shared is not None:
            return shared, 'per set'
    return None, 'none'


# ---------------------------------------------------------------------------
# Local, global or shifted
# ---------------------------------------------------------------------------

def _verdict(frame: str, basis: str, **more) -> dict:
    return {'frame': frame, 'basis': basis, 'rotated': None, 'offset': None,
            'reading': None, 'matrix_offset': None, **more}


def matrix_translation(transform) -> list | None:
    """What transformToModel adds to the origin AS WRITTEN: its last column
    (positions 3, 7, 11), the layout every type 2 sidecar of the 2026-10-02
    run used. None for no matrix, one with nothing there, or one whose last
    row is not 0 0 0 1 (not an affine matrix in that layout).

    Reported whether or not any reading places the file. The 2026-10-02
    report said "offset the sidecar matrix adds: none found" for every type
    2 export, because the column showed only an offset that PLACED the box -
    and NA167's lands at 84.3 S - while the next column located the shift at
    text[3], [7] and [11] of that same matrix.
    """
    if transform is None or len(transform) != 16:
        return None
    if any(abs(value) > 1e-12 for value in transform[12:15]) \
            or abs(transform[15] - 1.0) > 1e-12:
        return None
    column = [float(transform[3]), float(transform[7]), float(transform[11])]
    return column if any(abs(value) > 1e-12 for value in column) else None


def classify_frame(low, high, info, crs: str | None,
                   nav_envelope: dict | None) -> dict:
    """Where a bounding box is, on the evidence cesium_placement accepts.

      global   every corner, read as (east, north, Z), is inside the
               coordinate system's area of use and the nav envelope
      shifted  it is not, and exactly one reading of the sidecar's
               transformToModel puts every corner there; `offset` is what
               that reading adds
      local    it is not, and nothing in the sidecar puts it there
      other hemisphere
               it is not, but as written - or under exactly one reading of
               transformToModel - it lands there once its northing moves by
               the UTM southern false northing: global coordinates of an
               alignment georeferenced in the other hemisphere
               (cesium_placement.diagnose_hemisphere; NA167, FINDINGS
               2026-10-02). `offset` is then what the matrix adds as read.

    `rotated` is True when the reading that places the box also turns it.
    `matrix_offset` is what transformToModel adds as written
    (:func:`matrix_translation`), placed or not. The declared coordinate
    TYPE is deliberately not consulted: this says what the file holds, and
    the report sets it beside what the sidecar claims. The acceptance test
    and the candidate readings are cesium_placement's own, so the probe and
    the publisher cannot disagree about what "inside" means.
    """
    declared = crs
    if not declared and info is not None:
        try:
            declared = info.crs
        except cp.PlacementError:
            declared = None
    if not declared:
        return _verdict(NOT_CLASSIFIED, 'there is no coordinate system to '
                        'test against: none was given (--crs) and the '
                        'sidecar names none')
    try:
        import numpy as np
        from pyproj.exceptions import ProjError
    except ImportError as exc:
        return _verdict(NOT_CLASSIFIED, f'{exc.name} is not installed, so '
                        'the box was not tested against the coordinate '
                        'system')
    corners = np.array(list(itertools.product(*zip(low, high))),
                       dtype='float64')
    transform = info.transform if info is not None else None
    as_written = matrix_translation(transform)

    def verdict(frame: str, basis: str, **more) -> dict:
        return _verdict(frame, basis, matrix_offset=as_written, **more)

    def hemisphere(miss) -> str:
        # The cause comes from cesium_placement (HemisphereMiss.cause), never
        # from here: "the alignment was georeferenced in the other
        # hemisphere" is only one of its readings, and stating it for a
        # 'label' miss (a correct survey exported under the wrong twin) is
        # the misdiagnosis that relabels a good survey 10,000 km off.
        cause = {
            'import': (f'from an alignment georeferenced under '
                       f'{miss.opposite} (the other hemisphere of UTM zone '
                       f'{miss.zone})'),
            'label': (f'from an export pinned to {miss.declared}, the other '
                      f'hemisphere\'s twin of the zone the survey is in'),
        }.get(miss.cause, (f'either an alignment georeferenced under '
                           f'{miss.opposite} or an export pinned to the '
                           f'wrong twin {miss.declared}; nothing here '
                           'decides which'))
        basis = f' ({miss.basis})' if miss.basis else ''
        return (f'the coordinates as written are outside {miss.evidence}; '
                f'moved {miss.northing_shift:+,.0f} m in northing they are '
                f'inside it: global coordinates at '
                f'{cp._latlon(*miss.written)}, {cause}{basis}')

    try:
        bounds = cp._evidence_bounds(declared, nav_envelope)
        evidence = cp._evidence_name(declared, bounds, nav_envelope)

        def inside(points) -> bool:
            return cp._score_as_global(points, declared, bounds,
                                       nav_envelope) >= cp._ACCEPT_FRACTION

        if inside(corners):
            return verdict(GLOBAL, 'every corner of the bounding box, '
                           'read as (east, north, Z), is inside '
                           f'{evidence}', rotated=False)
        if info is None:
            lacking = 'there is no sidecar beside the file'
        elif transform is None:
            lacking = 'the sidecar records no transformToModel'
        elif np.allclose(transform, np.eye(4).reshape(-1), atol=1e-12):
            lacking = 'the sidecar records an identity transformToModel'
        else:
            lacking = None
        if lacking:
            miss = cp.diagnose_hemisphere(corners, declared, nav_envelope)
            if miss is not None:
                return verdict(OTHER_HEMISPHERE, f'{hemisphere(miss)}; '
                               f'{lacking}', rotated=False)
            return verdict(LOCAL, 'the coordinates as written are outside '
                           f'{evidence}, and {lacking}: nothing in the '
                           'export says where it is')
        placed: dict = {}
        readings = []
        for reading in cp._candidates():
            if not cp.preserves_orientation(transform, reading):
                continue
            readings.append(reading)
            moved = cp.apply_interpretation(corners, transform, reading)
            if inside(moved):
                placed.setdefault(tuple(np.round(moved, 6).ravel()),
                                  (reading, moved))
        if not placed:
            other = cp._hemisphere_of_readings(corners, info, readings,
                                               declared, nav_envelope)
            if other is not None:
                reading, miss = other
                origin = cp.apply_interpretation(np.zeros((1, 3)),
                                                 transform, reading)[0]
                turned = bool(not np.allclose(
                    cp._linear_part(transform, reading), np.eye(3),
                    rtol=0.0, atol=1e-9))
                moves = bool(np.any(np.abs(origin) > 1e-6))
                return verdict(
                    OTHER_HEMISPHERE, f'{hemisphere(miss)}, transformToModel '
                    f'read as {reading}', rotated=turned,
                    reading=str(reading),
                    offset=[float(v) for v in origin] if moves else None)
            return verdict(LOCAL, 'the coordinates as written are outside '
                           f'{evidence}, and no reading of the sidecar '
                           'transformToModel puts them inside it')
        if len(placed) > 1:
            listed = ', '.join(sorted(str(r) for r, _ in placed.values()))
            return verdict(NOT_CLASSIFIED, f'{len(placed)} readings of '
                           f'transformToModel ({listed}) each put the '
                           f'box inside {evidence}, in different places')
        reading, moved = next(iter(placed.values()))
        added = moved - corners
        if np.allclose(added, added[0], rtol=0.0, atol=1e-6):
            return verdict(
                SHIFTED, 'the coordinates as written are outside '
                f'{evidence}; transformToModel read as {reading} adds one '
                'offset to every corner and puts them inside it',
                rotated=False, reading=str(reading),
                offset=[float(v) for v in added[0]])
        origin = cp.apply_interpretation(np.zeros((1, 3)), transform,
                                         reading)[0]
        moves = bool(np.any(np.abs(origin) > 1e-6))
        return verdict(
            SHIFTED if moves else GLOBAL,
            f'the coordinates as written are outside {evidence}; '
            f'transformToModel read as {reading} TURNS the box'
            + (' and moves it' if moves else '') + ' to put it inside',
            rotated=True, reading=str(reading),
            offset=[float(v) for v in origin] if moves else None)
    except (cp.PlacementError, ProjError) as exc:
        return verdict(NOT_CLASSIFIED, str(exc))


# ---------------------------------------------------------------------------
# Analysis of what a session left on disk
# ---------------------------------------------------------------------------

def read_session_results(out_dir: str) -> dict:
    """The workflow script's own record: one `id|STATUS|detail` per case
    and snapshot, and `session|COMPLETE|...` when it ran to its end."""
    path = os.path.join(out_dir, SESSION_RESULTS)
    session = {'ran': os.path.isfile(path), 'complete': False,
               'ended': None, 'results': {}}
    if not session['ran']:
        return session
    with open(path, encoding='ascii', errors='replace') as handle:
        for line in handle:
            parts = line.rstrip('\r\n').split(SEPARATOR, 2)
            if len(parts) < 2:
                continue
            name, status = parts[0].strip(), parts[1].strip()
            detail = parts[2].strip() if len(parts) > 2 else ''
            if name == 'session':
                session['ended'] = f'{status}: {detail}'
                session['complete'] = status == 'COMPLETE'
            else:
                session['results'][name] = {'status': status,
                                            'detail': detail}
    return session


def case_dir(out_dir: str, case_id: str) -> Path:
    """Where a case's files are, from the directory being analysed - not
    from the paths in the plan, so a copied probe directory still
    analyses."""
    return Path(out_dir) / CASES_DIR / case_id


def _evidence(out_dir: str, case_id: str) -> str | None:
    """The first lines of the errors file a failed case left behind."""
    directory = os.path.join(out_dir, EVIDENCE_DIR)
    if not os.path.isdir(directory):
        return None
    for name in sorted(os.listdir(directory)):
        if name.startswith(f'expected_{case_id}_'):
            with open(os.path.join(directory, name), encoding='utf-8',
                      errors='replace') as handle:
                return ' / '.join(line.strip() for line in
                                  handle.read(600).splitlines()
                                  if line.strip())
    return None


def asked_of(entries: dict) -> dict:
    """What a scratch preset asks for, in the terms the report compares."""
    def flag(key):
        value = entries.get(key)
        if value is None:
            return None
        try:
            return oracle.as_bool(value)
        except ValueError:
            return value

    return {
        'type': entries.get(TYPE_KEY),
        'rotation': [entries.get(key) for key in ROTATION_KEYS],
        'transformation_preset': entries.get(TRANSFORM_PRESET_KEY),
        'by_parts': flag(PARTS_KEY),
        'number_format': entries.get(NUMBER_KEY),
        'layers': {name: flag(key) for name, key in LAYER_KEYS.items()},
    }


def _obj_references(path: Path) -> dict:
    """The material library and the textures an OBJ names."""
    census = oracle.obj_census(path)
    textures: dict = {}
    for library in census.mtllibs:
        if not library.is_file():
            textures[library.name] = 'named by mtllib, not on disk'
            continue
        named = sorted({texture.name
                        for statements in
                        oracle.mtl_textures(library).values()
                        for texture in statements.values()})
        textures[library.name] = named
    return {'mtllibs': [library.name for library in census.mtllibs],
            'materials': list(census.materials), 'textures': textures}


def _fbx_contents(path: Path) -> dict:
    try:
        census = oracle.fbx_census(path)
    except (ValueError, OSError) as exc:
        return {'not_read': str(exc)}
    return {'faces': census.faces, 'materials': census.materials,
            'textures': list(census.textures)}


def analyse_model(path: Path, crs: str | None,
                  nav_envelope: dict | None) -> dict:
    """One exported model file: its sidecar, its coordinates, its frame."""
    part = oracle.PART_RE.match(path.stem)
    record: dict = {'file': path.name, 'size': path.stat().st_size,
                    'part': int(part.group('index')) if part else None}
    sidecar, form = locate_sidecar(path)
    record['sidecar_form'] = form
    record['sidecar'] = read_sidecar(sidecar) if sidecar else None
    info = None
    if sidecar is not None and 'error' not in record['sidecar']:
        info = cp.parse_rsinfo(sidecar)
    record['coordinates'] = read_coordinates(path)
    if record['coordinates']['read']:
        record['frame'] = classify_frame(
            record['coordinates']['low'], record['coordinates']['high'],
            info, crs, nav_envelope)
    else:
        record['frame'] = _verdict(NOT_READ,
                                   record['coordinates']['why_not'])
    suffix = path.suffix.lower()
    if suffix == '.obj':
        record['references'] = _obj_references(path)
    elif suffix == '.fbx':
        record['contents'] = _fbx_contents(path)
    return record


def _analysed(path: Path, crs: str | None, nav_envelope: dict | None,
              problems: list) -> dict:
    """analyse_model, with a file that breaks the analysis turned into a
    PROBLEM of its case instead of a traceback.

    No by-parts export, FBX or PLY that RealityScan wrote has been through
    this code - the probe session is the first - so a shape nobody
    expected is likely, and it must not cost the report of the other
    cases. The file is reported as not read, the case fails the verdict,
    and --analyse reruns once the reader is fixed.
    """
    try:
        return analyse_model(path, crs, nav_envelope)
    except Exception as exc:  # noqa: BLE001 - recorded, and fails the probe
        said = f'the analysis broke on it ({type(exc).__name__}: {exc})'
        problems.append(f'{path.name}: {said}')
        return {'file': path.name, 'size': path.stat().st_size,
                'part': None, 'sidecar_form': 'not examined',
                'sidecar': None,
                'coordinates': {'read': False, 'why_not': said},
                'frame': _verdict(NOT_READ, said)}


def analyse_case(case: dict, session: dict, crs: str | None,
                 nav_envelope: dict | None, out_dir: str) -> dict:
    result = session['results'].get(case['id'])
    record = {
        'id': case['id'], 'kind': case['kind'],
        'questions': case['questions'], 'format': case['format'],
        'component': case['component'], 'model': case['model'],
        'what': case['what'],
        'status': result['status'] if result else NOT_RUN,
        'detail': result['detail'] if result else '',
        'evidence': _evidence(out_dir, case['id']),
        'asked': asked_of(case['entries']) if case['entries'] else None,
        'files': [], 'models': [], 'problems': [],
    }
    if result is None and session['ran']:
        record['problems'].append('the session never reached this case')
    if case['kind'] == COLOR:
        return record
    directory = case_dir(out_dir, case['id'])
    if directory.is_dir():
        for path in sorted(directory.iterdir()):
            if not path.is_file():
                continue
            record['files'].append({'name': path.name,
                                    'size': path.stat().st_size})
            if path.suffix.lower() == '.' + case['format']:
                record['models'].append(
                    _analysed(path, crs, nav_envelope, record['problems']))
    ext = case['format']
    if record['status'] == OK and not record['models']:
        # The silent-zero export: RealityScan reports success for an
        # export that wrote nothing (rs-reference README, fast path).
        record['problems'].append(
            f'RealityScan reported no error and wrote no .{ext} file')
    if record['status'] == FAILED and record['models']:
        record['problems'].append(
            f'recorded as FAILED at {record["detail"]}, yet '
            f'{len(record["models"])} .{ext} file(s) are on disk')
    for model in record['models']:
        if not model['size']:
            record['problems'].append(f'{model["file"]} is empty')
        if model['sidecar_form'] == 'none':
            # MvsMeshExportInfoFile is true in every base: no sidecar is
            # itself an observation the question needs.
            record['problems'].append(f'{model["file"]} has no sidecar')
    return record


def _twin(case: dict, cases: list, key: str, wanted: str) -> dict | None:
    """The export that differs from `case` in ONE key only: the same
    model and format, `key` reading `wanted`, every other key the same."""
    if not case.get('entries'):
        return None
    rest = {k: v for k, v in case['entries'].items() if k != key}
    for other in cases:
        entries = other.get('entries')
        if not entries or other['id'] == case['id'] \
                or (other['format'], other['model']) != (case['format'],
                                                         case['model']):
            continue
        others = {k: v for k, v in entries.items() if k != key}
        if rs_preflight.same_value(entries.get(key, ''), wanted) \
                and _same_entries(rest, others):
            return other
    return None


def _one_read_model(record: dict | None) -> dict | None:
    if record and len(record['models']) == 1 \
            and record['models'][0]['coordinates']['read']:
        return record['models'][0]
    return None


def compare_offsets(plan_cases: list, records: dict, out_dir: str) -> list:
    """Question (b), from two independent directions.

    What the SIDECAR says: the offset classify_frame found in
    transformToModel. What the FILES say: a type 2 export and its type 1
    twin are the same model written in two frames, so the difference of
    their bounding boxes is the shift RealityScan applied, whatever the
    sidecar records. That observed shift is then LOOKED FOR among every
    number in the sidecar, which is how "where does a type 2 export keep
    its offset" gets an answer that does not start from an assumption.
    """
    rows: list = []
    for case in plan_cases:
        record = records[case['id']]
        asked = record['asked']
        if not asked or not rs_preflight.same_value(asked['type'] or '',
                                                    '2'):
            continue
        twin = _twin(case, plan_cases, TYPE_KEY, '1')
        twin_model = _one_read_model(records.get(twin['id'])) if twin \
            else None
        for model in record['models']:
            row = {
                'case': case['id'], 'file': model['file'],
                'part': model['part'],
                'frame': model['frame']['frame'],
                'rotated': model['frame']['rotated'],
                'sidecar_offset': model['frame']['offset'],
                'matrix_offset': model['frame'].get('matrix_offset'),
                'reading': model['frame']['reading'],
                'twin': twin['id'] if twin else None,
                'observed_offset': None, 'observed_spread': None,
                'found_in_sidecar': [], 'why_not_observed': None,
            }
            if twin is None:
                row['why_not_observed'] = ('no type 1 export of the same '
                                           'model and settings in the '
                                           'matrix')
            elif twin_model is None or len(record['models']) != 1 \
                    or not model['coordinates']['read']:
                row['why_not_observed'] = (
                    f'this export or its type 1 twin ({twin["id"]}) is not '
                    'one file whose coordinates were read')
            else:
                mine, other = model['coordinates'], twin_model['coordinates']
                by_low = [a - b for a, b in zip(other['low'], mine['low'])]
                by_high = [a - b for a, b in zip(other['high'],
                                                 mine['high'])]
                row['observed_offset'] = [(a + b) / 2.0
                                          for a, b in zip(by_low, by_high)]
                row['observed_spread'] = max(
                    abs(a - b) for a, b in zip(by_low, by_high))
                sidecar = locate_sidecar(case_dir(out_dir, case['id'])
                                         / model['file'])[0]
                if sidecar is not None:
                    row['found_in_sidecar'] = _find_offset(
                        sidecar_numbers(sidecar), row['observed_offset'],
                        row['observed_spread'])
            rows.append(row)
    reference = next((row for row in rows if row['sidecar_offset']), None)
    for row in rows:
        row['reference'] = reference['case'] if reference else None
        row['differs_from_reference'] = (
            [a - b for a, b in zip(row['sidecar_offset'],
                                   reference['sidecar_offset'])]
            if reference and row['sidecar_offset'] else None)
    return rows


def compare_parts(plan_cases: list, records: dict) -> list:
    """Is the shift of a by-parts export per PART? From the files alone:
    if every part was moved by the same offset as the whole model, the
    parts together span exactly the box of the one-file export made under
    the same settings. A part shifted on its own breaks that, whatever
    the sidecars say."""
    rows: list = []
    for case in plan_cases:
        record = records[case['id']]
        if not record['asked'] or record['asked']['by_parts'] is not True \
                or not record['models']:
            continue
        row = {'case': case['id'], 'whole': None, 'difference': None,
               'why_not': None}
        whole = _twin(case, plan_cases, PARTS_KEY, 'false')
        model = _one_read_model(records.get(whole['id'])) if whole else None
        unread = [m['file'] for m in record['models']
                  if not m['coordinates']['read']]
        if whole is None:
            row['why_not'] = ('no one-file export of the same model and '
                              'settings in the matrix')
        elif model is None or unread:
            row['whole'] = whole['id']
            row['why_not'] = (f'the one-file export ({whole["id"]}) or a '
                              'part is not a file whose coordinates were '
                              'read')
        else:
            row['whole'] = whole['id']
            low = [min(m['coordinates']['low'][axis]
                       for m in record['models']) for axis in range(3)]
            high = [max(m['coordinates']['high'][axis]
                        for m in record['models']) for axis in range(3)]
            row['difference'] = max(
                abs(a - b) for a, b in zip(
                    low + high, model['coordinates']['low']
                    + model['coordinates']['high']))
        rows.append(row)
    return rows


def _find_offset(numbers: list, offset: list, spread: float) -> list:
    """Where the components of an observed shift occur in a sidecar. A
    component near zero is not looked for: zeros are everywhere."""
    hits: list = []
    for axis, value in zip('xyz', offset):
        if abs(value) < 1.0:
            continue
        slack = max(1e-3, spread) + 1e-9 * abs(value)
        for where, number in numbers:
            if abs(number - value) <= slack:
                hits.append(f'{axis} shift {value:.3f} at {where}')
            elif abs(number + value) <= slack:
                hits.append(f'{axis} shift {value:.3f} NEGATED at {where}')
    return hits


def _verdict_of(session: dict, records: list, registry: dict) -> dict:
    problems: list = []
    if not session['ran']:
        problems.append('no session has run in this directory (no '
                        f'{SESSION_RESULTS})')
    elif not session['complete']:
        problems.append('the session did not run to its end: '
                        + (session['ended'] or 'no closing line was '
                           'written'))
    for record in records:
        if record['status'] == FAILED:
            problems.append(f'{record["id"]}: FAILED at {record["detail"]}')
        problems += [f'{record["id"]}: {text}'
                     for text in record['problems']]
    for name, result in sorted(session['results'].items()):
        if name.startswith('snapshot_') and result['status'] != OK:
            problems.append(f'{name}: {result["status"]} {result["detail"]}')
    unexplained = [stage for stage in registry['missing']
                   if f'snapshot_{stage}' not in session['results']]
    if session['ran'] and unexplained:
        problems.append('registry snapshot(s) not taken: '
                        + ', '.join(unexplained))
    problems += [f'snapshot file {text}' for text in registry['unreadable']]
    census = registry['project_census'] or {}
    touched = [f'{what} {name}' for what in ('changed', 'added', 'removed')
               for name in census.get(what, [])]
    if touched:
        # The session never saves. Whatever wrote these, the owner has to
        # know: the project is somebody's finished work.
        problems.append(
            f'the project on disk is not as it was before the session: '
            f'{len(touched)} file(s) differ ('
            + ', '.join(touched[:8]) + (', ...' if len(touched) > 8 else '')
            + ')')
    return {'ok': not problems, 'problems': problems}


def analyse(out_dir: str, crs: str | None = None,
            flight_log: str | None = None) -> dict:
    """Read everything a session left in `out_dir` and write
    probe_results.json and probe_report.md there. Returns the results."""
    plan = load_plan(out_dir)
    crs = crs or plan.get('crs')
    flight_log = flight_log or plan.get('flight_log')
    nav_envelope = None
    if flight_log:
        try:
            nav_envelope = cp.nav_envelope_from_flight_log(Path(flight_log))
        except (OSError, cp.PlacementError) as exc:
            raise ProbeError(
                f'flight log {flight_log} gave no nav envelope ({exc}). '
                'Pass the dive\'s flight log with --flight-log, or run '
                '--analyse without one to test against the coordinate '
                'system\'s area of use alone.') from exc
    session = read_session_results(out_dir)
    records = [analyse_case(case, session, crs, nav_envelope, out_dir)
               for case in plan['cases']]
    by_id = {record['id']: record for record in records}
    registry = analyse_snapshots(out_dir)
    results = {
        'schema': SCHEMA,
        'analysed': time.strftime('%Y-%m-%d %H:%M:%S'),
        'out': out_dir,
        'project': plan['project'],
        'crs': crs,
        'flight_log': flight_log,
        'nav_envelope': nav_envelope,
        'session': session,
        'cases': records,
        'offsets': compare_offsets(plan['cases'], by_id, out_dir),
        'parts': compare_parts(plan['cases'], by_id),
        'registry': registry,
    }
    results['verdict'] = _verdict_of(session, records, registry)
    with open(os.path.join(out_dir, RESULTS_JSON), 'w',
              encoding='utf-8') as handle:
        json.dump(results, handle, indent=1)
    with open(os.path.join(out_dir, REPORT_MD), 'w', encoding='ascii',
              errors='backslashreplace', newline='\n') as handle:
        handle.write(render_report(results))
    return results


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------

def _number(value) -> str:
    text = f'{value:.4f}'.rstrip('0').rstrip('.')
    return '0' if text in ('-0', '') else text


def _vector(values) -> str:
    return '(' + ', '.join(_number(v) for v in values) + ')'


def _cell(text) -> str:
    return str(text).replace('|', '/').replace('\r', ' ').replace('\n', ' ')


def _table(headers: list, rows: list) -> list:
    lines = ['| ' + ' | '.join(headers) + ' |',
             '|' + '|'.join(' --- ' for _ in headers) + '|']
    lines += ['| ' + ' | '.join(_cell(c) for c in row) + ' |'
              for row in rows]
    return lines + ['']


def _status_cell(record: dict) -> str:
    """Why a case has nothing to show, in the words of what happened."""
    if record['status'] == FAILED:
        said = f': {record["evidence"]}' if record['evidence'] else ''
        return f'FAILED at {record["detail"]}{said}'
    if record['status'] == NOT_RUN:
        return 'not run'
    return 'RealityScan reported no error and no file was written'


def _name_cell(record: dict, model: dict | None = None) -> str:
    """The case, its file, and - when RealityScan reported the case as
    failed yet left a file - that, so the row is not read as a clean
    export."""
    text = record['id'] + (f' {model["file"]}' if model else '')
    if record['status'] != OK:
        text += f' [recorded {record["status"]} at {record["detail"]}]' \
            if record['status'] == FAILED else ' [not run in this session]'
    return text


def _asked_cell(asked: dict) -> str:
    text = (f'type {asked["type"]}, rotation '
            + '/'.join(str(v) for v in asked['rotation']))
    if asked['transformation_preset'] not in (None, 'Custom'):
        text += f', preset "{asked["transformation_preset"]}"'
    if asked['by_parts'] is True:
        text += ', by parts'
    return text


def _coordinates_cell(coordinates: dict) -> str:
    if not coordinates['read']:
        return 'not read: ' + coordinates['why_not']
    spans = ', '.join(
        f'{axis} {_number(lo)}..{_number(hi)}' for axis, lo, hi in
        zip('xyz', coordinates['low'], coordinates['high']))
    text = (f'{coordinates["count"]} points; {spans} '
            f'(from {coordinates["source"]})')
    if coordinates.get('stored_as'):
        kinds = sorted(set(coordinates['stored_as'].values()))
        text += '; stored as ' + '/'.join(kinds)
    if coordinates.get('header_matches_records') is False:
        text += ('; the header min/max DISAGREE with the records: header '
                 f'{_vector(coordinates["header_low"])}..'
                 f'{_vector(coordinates["header_high"])}')
    if coordinates.get('records_not_read'):
        text += f'; records not read ({coordinates["records_not_read"]})'
    return text


def _frame_cell(frame: dict) -> str:
    text = frame['frame'].upper()
    if frame['rotated']:
        text += ' (turned)'
    if frame['offset']:
        text += f', offset {_vector(frame["offset"])}'
    return f'{text}: {frame["basis"]}'


def _sidecar_cells(model: dict) -> list:
    """<Model> type, <ModelExport> type, echo of rotation/scale/anchor,
    transformToModel."""
    sidecar = model['sidecar']
    if sidecar is None:
        return ['no sidecar'] * 4
    if 'error' in sidecar and 'model' not in sidecar:
        return ['sidecar ' + sidecar['error']] * 4
    tag = sidecar.get('model', {})
    echo = sidecar.get('export')
    matrix = sidecar.get('transform')
    stored = ' and '.join(sidecar.get('matrix_stored_as') or [])
    return [
        tag.get('exportCoordinateSystemType', 'attribute absent'),
        (echo.get('exportCoordinateSystemType', 'attribute absent')
         if echo is not None else 'no <ModelExport> tag'),
        ('rotation {settingsRotation}; scale {settingsScale}; anchor '
         '{settingsAnchor}'.format_map(_Missing(echo))
         if echo is not None else 'no <ModelExport> tag'),
        (' '.join(_number(v) for v in matrix) + f' (stored as {stored})'
         if matrix else sidecar.get('error', 'not recorded')),
    ]


class _Missing(dict):
    def __missing__(self, key):
        return 'absent'


def _rows(records: list, question: str):
    """(record, model or None) for every case of a question, one row per
    model file, and one row for a case with no file."""
    for record in records:
        if question not in record['questions']:
            continue
        if not record['models']:
            yield record, None
        for model in record['models']:
            yield record, model


def _table_a(records: list) -> list:
    rows = []
    for record, model in _rows(records, 'a'):
        asked = _asked_cell(record['asked'])
        if model is None:
            rows.append([record['id'], asked, _status_cell(record)]
                        + ['-'] * 5)
            continue
        rows.append([_name_cell(record, model), asked,
                     *_sidecar_cells(model),
                     _coordinates_cell(model['coordinates']),
                     _frame_cell(model['frame'])])
    return _table(['case and file', 'asked', '<Model> type',
                   '<ModelExport> type', 'echo', 'transformToModel',
                   'coordinates in the file', 'frame'], rows)


def _table_b(offsets: list, records: list) -> list:
    """One row per export question (b) asks for, and per any other type 2
    export whose offset is NOT the reference one. The rest say the same
    thing and are counted in one line."""
    asking = {record['id'] for record in records
              if 'b' in record['questions']}
    rows, agreeing = [], 0
    for row in offsets:
        agrees = (row['differs_from_reference'] is not None
                  and all(abs(v) <= 1e-6
                          for v in row['differs_from_reference']))
        if row['case'] not in asking \
                and (agrees or row['frame'] in (NOT_READ, NOT_CLASSIFIED)):
            # Table (a) already says what was not read.
            agreeing += agrees
            continue
        observed = ('not observed: ' + row['why_not_observed']
                    if row['observed_offset'] is None else
                    f'{_vector(row["observed_offset"])} against '
                    f'{row["twin"]} (the two corners agree within '
                    f'{_number(row["observed_spread"])})')
        where = ('; '.join(row['found_in_sidecar'])
                 if row['found_in_sidecar'] else
                 ('none of those numbers occurs in the sidecar'
                  if row['observed_offset'] is not None else '-'))
        if row['differs_from_reference'] is None:
            against = '-'
        elif row['case'] == row['reference'] and not row['part']:
            against = 'the reference'
        elif all(abs(v) <= 1e-6 for v in row['differs_from_reference']):
            against = f'the same offset as {row["reference"]}'
        else:
            against = (f'differs from {row["reference"]} by '
                       f'{_vector(row["differs_from_reference"])}')
        if row['sidecar_offset']:
            adds = f'{_vector(row["sidecar_offset"])} read as {row["reading"]}'
        elif row.get('matrix_offset'):
            adds = (f'{_vector(row["matrix_offset"])} as written (last '
                    'column); no reading of it places the file')
        else:
            adds = 'none found'
        rows.append([
            f'{row["case"]} {row["file"]}',
            row['frame'] + (' (turned)' if row['rotated'] else ''),
            adds, observed, where, against])
    asked_b = [record for record in records if 'b' in record['questions']
               and not record['models']]
    rows += [[record['id'], _status_cell(record), '-', '-', '-', '-']
             for record in asked_b]
    table = _table(['type 2 export', 'frame',
                    'offset the sidecar matrix adds',
                    'shift observed in the files',
                    'where the observed shift sits in the sidecar',
                    'compared'], rows)
    if agreeing:
        table += [f'{agreeing} other type 2 file(s) of this session carry '
                  'the reference offset in their sidecar and are not '
                  'listed.', '']
    return table


def _table_c(records: list) -> list:
    rows = []
    for record, model in _rows(records, 'c'):
        asked = (f'number format {record["asked"]["number_format"]}, '
                 f'type {record["asked"]["type"]}')
        if model is None:
            rows.append([record['id'], asked, _status_cell(record)]
                        + ['-'] * 4)
            continue
        echo = (model['sidecar'] or {}).get('export') or {}
        coordinates = model['coordinates']
        numbers = coordinates.get('numbers') if coordinates['read'] else None
        if not numbers:
            rows.append([_name_cell(record), asked,
                         echo.get('numberAsciiFormatting', 'absent'),
                         _coordinates_cell(coordinates), '-', '-', '-'])
            continue
        largest = max(abs(v) for v in
                      coordinates['low'] + coordinates['high'])
        rows.append([
            _name_cell(record), asked,
            echo.get('numberAsciiFormatting', 'absent'),
            (f'{numbers["decimals_min"]} to {numbers["decimals_max"]} '
             f'decimals, most often {numbers["decimals_most_common"]}'
             if numbers['decimals_max'] is not None else
             'no number in decimal notation'),
            (f'up to {numbers["significant_digits_max"]} significant '
             f'digits; {numbers["scientific_notation"]} of '
             f'{numbers["numbers"]} in exponent notation'),
            _number(largest),
            coordinates['samples'][0] if coordinates.get('samples') else '-',
        ])
    return _table(['case', 'asked', 'echo numberAsciiFormatting',
                   'decimals written', 'digits', 'largest coordinate',
                   'first vertex line'], rows)


def _table_d(records: list, parts: list) -> list:
    together = {row['case']: row for row in parts}
    rows = []
    for record in records:
        if 'd' not in record['questions']:
            continue
        if not record['models']:
            rows.append([record['id'], _status_cell(record)] + ['-'] * 5)
            continue
        whole = together.get(record['id'])
        if whole is None:
            against = 'not exported by parts'
        elif whole['difference'] is None:
            against = 'not compared: ' + whole['why_not']
        else:
            against = (f'the parts together span the box of {whole["whole"]} '
                       f'to within {_number(whole["difference"])}')
        sidecars = [f['name'] for f in record['files']
                    if Path(f['name']).suffix.lower()
                    in oracle.SIDECAR_EXTENSIONS]
        forms = sorted({m['sidecar_form'] for m in record['models']})
        parts = [m for m in record['models'] if m['part'] is not None]
        headers, textures = [], []
        for model in record['models']:
            coordinates = model['coordinates']
            if coordinates['read'] and 'faces' in coordinates:
                headers.append(
                    f'{model["file"]}: header declares '
                    f'{coordinates["declared_vertices"]} vertices and '
                    f'{coordinates["declared_faces"]} faces, the file '
                    f'holds {coordinates["count"]} and '
                    f'{coordinates["faces"]}')
            elif 'contents' in model:
                contents = model['contents']
                headers.append(
                    f'{model["file"]}: ' + (
                        'not read: ' + contents['not_read']
                        if 'not_read' in contents else
                        ('no polygon array found, '
                         if contents['faces'] is None
                         else f'{contents["faces"]} polygons, ')
                        + f'{contents["materials"]} materials'))
            named = (model.get('references', {}).get('textures')
                     or model.get('contents', {}).get('textures'))
            if isinstance(named, dict):
                named = sorted({name for value in named.values()
                                for name in (value if isinstance(value, list)
                                             else [value])})
            textures.append(f'{model["file"]} names '
                            + (', '.join(named) if named else 'no texture'))
        rows.append([
            _name_cell(record),
            f'{len(record["models"])} .{record["format"]} file(s), '
            f'{len(parts)} with a part number: '
            + ', '.join(m['file'] for m in record['models']),
            f'{len(sidecars)}: ' + (', '.join(sidecars) or 'none'),
            ' and '.join(forms),
            against,
            '; '.join(headers) or '-',
            '; '.join(textures) or '-',
        ])
    return _table(['case', 'model files', 'sidecar files',
                   'a part finds its sidecar',
                   'parts against the one-file export',
                   'what each file declares', 'textures each file names'],
                  rows)


def _table_e(records: list) -> list:
    rows = []
    for record, model in _rows(records, 'e'):
        layers = record['asked']['layers']
        asked = ', '.join(f'{name} {"on" if on else "off"}'
                          for name, on in layers.items())
        if model is None:
            rows.append([record['id'], asked, _status_cell(record)]
                        + ['-'] * 2)
            continue
        echo = (model['sidecar'] or {}).get('export')
        written = Counter(
            Path(f['name']).stem.rsplit('_', 1)[-1] + Path(f['name']).suffix
            for f in record['files']
            if Path(f['name']).suffix.lower() in oracle.TEXTURE_EXTENSIONS)
        rows.append([
            _name_cell(record), asked,
            (echo.get('exportedLayerCount', 'absent') if echo is not None
             else 'no <ModelExport> tag'),
            ('; '.join(f'{layer["tag"]} type {layer.get("type", "absent")} '
                       f'as {layer.get("textureExtension", "absent")}'
                       for layer in model['sidecar'].get('layers', []))
             or 'no LayerN tag') if echo is not None else '-',
            ', '.join(f'{count} x *_{name}'
                      for name, count in sorted(written.items()))
            or 'no texture file',
        ])
    return _table(['case', 'layers asked', 'echo exportedLayerCount',
                   'LayerN tags in the sidecar', 'texture files written'],
                  rows)


def _table_f(registry: dict) -> list:
    rows = []
    for step in registry['steps']:
        changed = [f'{key}: {old} -> {new}'
                   for key, (old, new) in step['settings_changed'].items()]
        changed += [f'{key}: not stored -> {new}'
                    for key, new in step['settings_appeared'].items()]
        changed += [f'{key}: {old} -> no longer stored'
                    for key, old in step['settings_gone'].items()]
        if step['raw_values_changed'] and not changed:
            named = ('none of the named settings changed, so the change is '
                     'in a setting the snapshot does not decode')
        else:
            named = '; '.join(changed) or 'none'
        rows.append([f'{step["from"]} -> {step["to"]}',
                     ', '.join(step['raw_values_changed'])
                     or 'none (every hash is the same)', named])
    return _table(['between', 'raw registry values whose hash changed',
                   'named settings that changed'], rows)


def _project_settings(registry: dict) -> list:
    """The registry at each stage beside what the project itself stores."""
    lines = []
    for stored in registry['project_files']:
        same = stored['registry_identical_at']
        lines.append(
            f'The project stores {stored["file"]} ({stored["size"]} bytes). '
            'The registry appConfig value is byte-identical to it '
            + ('at: ' + ', '.join(same) if same else 'at no stage') + '.')
    if not registry['project_files']:
        lines.append('No appConfigN.dat of the project was fingerprinted, '
                     'so the stages are compared with each other only.')
    lines.append('')
    differing = registry['settings_that_differ']
    if not differing:
        lines += [f'All {registry["named_settings"]} named settings read '
                  'the same in every snapshot'
                  + (' and in the project file' if registry['project_files']
                     else '') + ', so these snapshots cannot show a '
                  'setting being restored or changed.', '']
    else:
        lines += ['Named settings that do not read the same everywhere:', '']
        lines += _table(['setting'] + registry['columns'],
                        [[key] + [row[label]
                                  for label in registry['columns']]
                         for key, row in differing.items()])
    census = registry['project_census']
    if census is None:
        lines.append('The project files were not counted before and after '
                     '(no session was launched through the driver).')
    else:
        touched = [f'{what} {name}'
                   for what in ('changed', 'added', 'removed')
                   for name in census[what]]
        lines.append(
            f'Project files on disk: {census["files_before"]} before the '
            f'session, {census["files_after"]} after; '
            + ('none changed, appeared or disappeared.' if not touched
               else f'{len(touched)} differ: ' + ', '.join(touched[:40])
               + (', ...' if len(touched) > 40 else '')))
    return lines + ['']


def render_report(results: dict) -> str:
    """probe_report.md: one table per question, every cell an
    observation."""
    session, registry = results['session'], results['registry']
    records = results['cases']
    lines = [
        '# Export-frame probe', '',
        f'- project: {results["project"]}',
        f'- output: {results["out"]}',
        f'- coordinate system tested against: {results["crs"]}',
        '- flight log: ' + (results['flight_log']
                            or 'none - positions were tested against the '
                               'area of use of the coordinate system only'),
        f'- RealityScan build (registry): {registry["build"] or "not read"}',
        f'- analysed: {results["analysed"]}',
        '- session: ' + (session['ended'] or 'no session has run here'),
        '',
        'Every cell states what was observed on disk. "not read" means the '
        'file was not read and nothing was inferred in its place.', '',
        '## Verdict', '',
    ]
    if results['verdict']['ok']:
        lines += ['The session ran to its end, every case exported and '
                  'every export left a file.', '']
    else:
        lines += [f'- {text}' for text in results['verdict']['problems']]
        lines += ['']
    lines += ['## Cases', '']
    lines += _table(['case', 'questions', 'what', 'result', 'files'], [
        [r['id'], ' '.join(r['questions']) or '-', r['what'],
         (f'{r["status"]} {r["detail"]}'.strip()
          + (f' ({r["evidence"]})' if r['evidence'] else '')),
         len(r['files'])] for r in records])
    lines += ['## (a) What each coordinate type writes', '',
              'Frame is decided from the file: GLOBAL when the coordinates '
              'as written are in the coordinate system, SHIFTED when one '
              'reading of the sidecar transformToModel puts them there, '
              'OTHER HEMISPHERE when they get there only with the northing '
              'moved by the UTM southern false northing (10,000,000 m), '
              'LOCAL when nothing does.', '']
    lines += _table_a(records)
    lines += ['## (b) Where a type 2 export keeps its offset', '',
              'The shift observed in the files is the difference between '
              'the bounding box of a type 2 export and that of the type 1 '
              'export of the same model under the same settings.', '']
    lines += _table_b(results['offsets'], records)
    lines += ['## (c) Number format', '']
    lines += _table_c(records)
    lines += ['## (d) By-parts layout', '']
    lines += _table_d(records, results['parts'])
    lines += ['## (e) Texture layers', '']
    lines += _table_e(records)
    lines += ['## (f) Registry', '',
              f'Snapshots taken: {", ".join(registry["taken"]) or "none"}. '
              + ('Not taken: ' + ', '.join(registry['missing']) + '. '
                 if registry['missing'] else '')
              + f'{registry["named_settings"]} settings are read by name; '
              'every other setting is covered only by the hash of the '
              'whole value.', '']
    lines += [f'- {label}: the settings blob did not decode completely '
              f'({problem})'
              for label, problem in registry['decode_problems'].items()]
    lines += _table_f(registry)
    lines += _project_settings(registry)
    return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__.split('\n\n')[0],
        epilog='See the module docstring for the questions the probe '
               'answers and for what it writes.')
    parser.add_argument('--project', help='.rsproj to load (never saved)')
    parser.add_argument('--out', help='new, empty directory for the '
                        'scratch presets, the exports and the report')
    parser.add_argument('--component', help='the one small component every '
                        'case exports')
    parser.add_argument('--second-component', help='a second component, '
                        'exported at type 2 to compare offsets')
    parser.add_argument('--mesh-suffix', default='Simplified_Textured',
                        help='the mesh model is <component>_<suffix> '
                        '(default: %(default)s)')
    parser.add_argument('--cloud-suffix', default='HighPoly_Raw',
                        help='the model exported as PLY and LAS is '
                        '<component>_<suffix> (default: %(default)s)')
    parser.add_argument('--parts-suffix', help='the model exported by '
                        'parts; one with more than one part (default: the '
                        'mesh suffix)')
    parser.add_argument('--skip-vertex-colors', action='store_true',
                        help='do not run -calculateVertexColors before the '
                        'PLY and LAS exports')
    parser.add_argument('--crs', help='authority:id pinned as project and '
                        'output coordinate system, e.g. epsg:32653')
    parser.add_argument('--flight-log', help="the dive's flight log: its "
                        'nav envelope is what positions are tested against')
    parser.add_argument('--instance', default=DEFAULT_INSTANCE,
                        help='RealityScan instance name (default: '
                        '%(default)s, used by nothing else)')
    parser.add_argument('--log-dir', help='run log directory (default: '
                        '<out>/logs)')
    parser.add_argument('--dry-run', action='store_true',
                        help='write presets, case list and plan; launch '
                        'nothing')
    parser.add_argument('--analyse', metavar='DIR', help='redo only the '
                        'analysis of a probe output directory')
    parser.add_argument('--snapshot', nargs=2, metavar=('LABEL', 'DIR'),
                        help='fingerprint the registry Workspace values '
                        'into DIR/snapshots')
    return parser


def run(args) -> int:
    project = os.path.abspath(args.project)
    out_dir = os.path.abspath(args.out)
    if not os.path.isfile(project):
        raise ProbeError(f'--project {project} is not a file. Pass the '
                         '.rsproj of the finished, modelled project.')
    flight_log = os.path.abspath(args.flight_log) if args.flight_log \
        else None
    if flight_log and not os.path.isfile(flight_log):
        raise ProbeError(f'--flight-log {flight_log} is not a file.')
    crs = resolve_crs(args.crs, flight_log)
    cases = build_cases(
        args.component, args.second_component,
        mesh_suffix=args.mesh_suffix, cloud_suffix=args.cloud_suffix,
        parts_suffix=args.parts_suffix,
        vertex_colors=not args.skip_vertex_colors)
    check_out_dir(out_dir, project)
    log_dir = os.path.abspath(args.log_dir) if args.log_dir else None
    check_log_dir(log_dir, project)
    case_lines(out_dir, cases)
    try:
        cli = None if args.dry_run else launcher(args.instance)
    except FileNotFoundError as exc:
        raise ProbeError(str(exc)) from exc
    before = project_census(project)
    plan = prepare(out_dir, project, cases, crs=crs, flight_log=flight_log,
                   instance=args.instance, dry_run=args.dry_run)
    stored = snapshot_project(project, out_dir)
    logger.info('the project stores %d appConfig file(s); fingerprinted '
                'beside the registry snapshots', len(stored))
    exports = sum(1 for case in cases if case.kind != COLOR)
    logger.info('%d case(s), %d of them exports, prepared in %s',
                len(cases), exports, out_dir)
    if not flight_log:
        logger.warning('no --flight-log: positions will be tested against '
                       'the area of use of %s only, which is six degrees '
                       'wide', crs)
    if args.dry_run:
        logger.info('DRY RUN: nothing was launched. Case list: %s  Plan: %s',
                    plan['case_list'], os.path.join(out_dir, PLAN))
        return 0
    unused = (f'The directory {out_dir} now holds a plan that never ran; '
              'use a new --out for the next attempt.')
    try:
        result = launch(cli, plan, log_dir)
    except rs_preflight.PreflightError:
        # Raised by the launcher's gate before anything was started. It is
        # the gate's verdict and goes up as it is; main() reports it and
        # returns the gate's own exit code.
        logger.error('%s', unused)
        raise
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        raise ProbeError(
            f'the session was not launched: {exc} {unused}') from exc
    logger.info('session returned %s in %.1f min (log: %s)',
                result.return_code, result.duration_seconds / 60,
                result.log_path)
    with open(os.path.join(out_dir, PROJECT_CENSUS), 'x',
              encoding='utf-8') as handle:
        json.dump(compare_census(before, project_census(project)), handle,
                  indent=1)
    return _report(analyse(out_dir), session_ok=result.success)


def _report(results: dict, session_ok: bool = True) -> int:
    out_dir = results['out']
    logger.info('report: %s', os.path.join(out_dir, REPORT_MD))
    for text in results['verdict']['problems']:
        logger.error('%s', text)
    if results['verdict']['ok'] and session_ok:
        logger.info('probe complete: every case exported')
        return 0
    if results['verdict']['ok']:
        logger.error('every case exported, but the launcher reported the '
                     'workflow as failed; see its log')
    return 1


def main(argv=None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    if args.snapshot and args.analyse:
        parser.error('--snapshot and --analyse are separate operations')
    if not args.snapshot and not args.analyse:
        lacking = [flag for flag, value in (('--project', args.project),
                                            ('--out', args.out),
                                            ('--component', args.component))
                   if not value]
        if lacking:
            parser.error('a probe run needs ' + ', '.join(lacking))
    try:
        if args.snapshot:
            label, directory = args.snapshot
            path = take_snapshot(label, os.path.abspath(directory))
            # Into the workflow's run log, on a cp1252 console.
            print(f'registry snapshot "{label}" written: {path}'
                  .encode('ascii', 'backslashreplace').decode('ascii'))
            return 0
        if args.analyse:
            flight_log = os.path.abspath(args.flight_log) \
                if args.flight_log else None
            return _report(analyse(
                os.path.abspath(args.analyse),
                crs=resolve_crs(args.crs, None) if args.crs else None,
                flight_log=flight_log))
        return run(args)
    except ProbeError as exc:
        logger.error('%s', exc)
        return 1
    except rs_preflight.PreflightError as exc:
        # The gate's refusal, raised by run_batch_script before anything
        # was launched. Reported and passed on as its own exit code.
        logger.error('%s', exc)
        return exc.exit_code


if __name__ == '__main__':
    sys.exit(main())
