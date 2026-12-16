#!/usr/bin/env python3
"""Export the per-component deliverables of a finished, modelled assembly.

Thin driver over ``ExportDeliverables.bat``, which does the real work in
ONE RealityScan session (per component named in the list file: the Nira
OBJ by parts, the Unreal FBX by parts, the dense coloured PLY and the
Nira point cloud as LAS). The deliverable pinning lives in the .bat and
its Metadata presets (GEOREFERENCED_PRESETS / LOCAL_PRESETS below name
them); this driver chooses the FRAME, and verifies what came out.

It exists so the export stage goes through
``RealityScanCLI.run_batch_script`` like every other RealityScan
invocation (hard rule 1): per-instance lock, marker-file hygiene, progress
tailing and stall warnings, resource trace, and verified instance
shutdown. The wildscan portal previously ran the .bat via a raw
``["cmd", "/c", ...]`` Popen, which provided none of that, broke on
space-containing checkout paths (cmd strips the outer quotes -
run_batch_script's own comment), and - because the portal runner captures
stdout in a PIPE - let the ``start ""``-launched RealityScan GUI child
inherit that pipe (WINDOWS TRAP recorded 2026-08-07). run_batch_script
hands the .bat a log FILE instead, so the boot path stays detached.

FRAME, CRS AND VERIFICATION (2026-10-02). NA167 H2075 shipped 61
components in RealityScan's local scene frame under a valid UTM label,
every run exit 0, and NA165 H2060 went out labelled with a leftover UTM
55N for a 2S dive. So, for every export driver (this one, finish_model.py
and run_decimate.py - they share the helpers below):

  - A georeferenced export does not START without a coordinate system:
    --crs, a zone-tagged --flight-log, or an inherited RS_PROJECT_CRS.
    --local-frame is the one other answer, for a campaign that is
    deliberately not georeferenced; it selects the Local_* presets and
    sets RS_ALLOW_UNPINNED_CRS=1 for the workflow script. ONE variable
    carries the frame to the .bat: two (a frame name beside the
    permission) admit the state "georeferenced, CRS not pinned", which
    is the NA167 failure itself.
  - After the export, EVERY format folder is verified by
    modules.export_oracle against the preset that wrote it, the pinned
    CRS and the flight log's nav envelope. A BLOCK fails the run: the
    files stay on disk for inspection, and the exit code says the
    deliverable is not one. The .bat verifies them too, at its own tail
    (a hand run has no driver); this verifies again regardless, with the
    flight log the .bat does not have.

RELABEL, REMEDY (A) (owner decision 2026-10-03). The NA167 H2075
alignments are georeferenced in UTM 53 SOUTH: the cameras' 53N flight-log
numbers were imported under a +south CRS (FINDINGS 2026-10-02 [NA167
H2075], the hemisphere entries). Exported under the dive's own CRS every
position is 10,000,000 m of northing off; exported under the OTHER
hemisphere's twin of the zone (epsg:32753) it is exactly the nav's
numbers, under the wrong label. --relabel-to <the dive's CRS> does both
halves:

  - before anything boots, the relabel tool must load and say it could
    run here (hemisphere_relabel.preflight: the codes, numpy and pyproj,
    RealityScan's epsg.xml labels for both codes);
  - the dive's flight log (--flight-log) and the owner's reason
    (--relabel-reason) are REQUIRED with it: only the nav envelope shows
    that the twin export holds the nav's numbers - a typo of --relabel-to
    epsg:32654 for the zone 53 dive relabelled and verified clean without
    one, 600 km east of the site - and a relabel record states why THIS
    dive was relabelled, which no default can (review 2026-10-03);
  - the export is pinned to the twin (RS_PROJECT_CRS), and the .bat is
    told the real CRS (RS_EXPORT_RELABEL_TO), why
    (RS_EXPORT_RELABEL_REASON, which it hands the tool by NAME) and the
    dive's flight log (RS_EXPORT_FLIGHT_LOG), so its own tail relabels
    before its oracle on the same evidence this driver uses;
  - after the run, every format folder of every component goes through
    modules.hemisphere_relabel - the ONE audited tool that may edit
    RealityScan's .rsInfo labels and the LAS georeferencing; its record
    <folder>/hemisphere_relabel.json restores the originals with --undo -
    and only then is the folder verified, under the REAL CRS and the
    flight log's nav envelope.

Easting and northing are exact, heights unchanged. It is never automatic:
only the flag on this command line turns it on (an RS_EXPORT_RELABEL_TO
left in a shell is removed), wildscan never passes it, and any refusal
fails the run with the files and the records kept for inspection.

--keep-project (RS_EXPORT_KEEP_PROJECT=1): the export does not modify the
project. By default ExportDeliverables.bat deletes the residual "Model N"
models and SAVES the project before exporting. On a finished project those
residuals are an owner question (NA167 holds 6 stray "Model N"; deleting
them needs the owner's approval), and an export must not answer it. The
sweep and the -save are skipped; the CRS pins still happen, in memory,
before the export.

--mesh-suffix SUFFIX (RS_EXPORT_MESH_SUFFIX): the OBJ and the FBX are
exported from <component>_SUFFIX instead of <component>_Simplified_Textured,
the model GenerateModel.bat leaves. NA167 H2075's deliverable mesh is
<component>_Smoothed_Textured (the owner's smooth pass; the 2026-10-01
export used it), so the mesh is named on the command line rather than by
editing the script. ASCII letters, digits and underscores only, checked
before the gate (the .bat expands it inside a quoted model name); without
the flag an inherited value is removed. The point clouds stay
<component>_HighPoly_Raw. Nothing before the boot checks that the project
holds the named model.

Layering note: this module is imported by wildscan (and importable by any
driver) but imports only module_base + modules code itself - never
wildscan. The stage passes the workspace-derived paths as arguments.

Usage:
    py -3.13 modules/export_deliverables.py
        --project D:/dive/final_assembly/assembly/Assembly.rsproj
        --exports D:/dive/exports
        --names   D:/dive/exports/components.names
        (--crs epsg:32653 [--flight-log D:/dive/flight_log_53N.txt]
         | --flight-log D:/dive/flight_log_53N_UTM.txt
         | --local-frame
         | --frame-from-workspace D:/dive
         | --relabel-to epsg:32653 --flight-log D:/dive/flight_log_53N.txt
           --relabel-reason TEXT)
        [--keep-project] [--mesh-suffix Smoothed_Textured]
        [--log_dir D:/dive/logs]

Each format folder must be empty before the run (existing_exports): the
census and the oracle take every file in it as this run's export.

OUT OF MEMORY (owner decision 2026-10-07, verbatim: "on crashes three
things must happen: clear cache before opening, brief touch to ensure
progress before crash, retry once with guard. If it OOM's again, fail
loudly."). NA167's 61-component export died at component 49 with result
code 2147942414 (0x8007000E, E_OUTOFMEMORY): the instance's commit charge
had grown to the 502 GB system limit; the 48 finished components were left
unrelabelled because the .bat relabels only in its tail (FINDINGS
2026-10-06/07 [NA167]). So a failed run is classified: OUT OF MEMORY when
its error or workflow log names 2147942414 / 0x8007000E / "out of memory",
or its resources trace has commit_used at 95 % of commit_total in one of
its last samples; anything else fails as before. On out of memory:

  1. census of <exports> against the names: complete (every expected kind
     folder holds a non-empty file and a sidecar), partial, untouched;
  2. every partial component is moved WHOLE to
     <exports>/_partial_<component>_<YYYYmmdd_HHMMSS>/ (never deleted;
     refused when the target exists);
  3. "brief touch": if the attempt finished no component, the run stops -
     "EXPORT FAILED - out of memory, no progress", exit 8, nothing retried;
  4. "clear cache before opening": before each retry instance boots, the
     run's instance is verified gone (RealityScanCLI -getStatus / -quit)
     and the CONTENTS of its cache folder (RS_CACHE_DIR or
     realityscan.cache_dir) are removed, bytes freed logged; no known
     folder is logged loudly and the retry goes on;
  5. "retry once with guard": the remaining names (untouched + moved
     aside) are exported ONCE, as whole ExportDeliverables.bat runs over
     name subsets of at most --oom-chunk (default 16; the first no larger
     than what the crashed attempt finished) - each its own instance, its
     own tail relabel and oracle, judged by judge_export;
  6. the components the crashed attempt finished are relabelled through
     modules.hemisphere_relabel (a folder holding hemisphere_relabel.json
     is skipped) and verified by the export oracle; refusals are collected
     and reported, never a stop;
  7. "fail loudly": a second out of memory in any chunk ends the run -
     "EXPORT FAILED - out of memory twice", exit 9, no third attempt - with
     the component, the chunk, the trace's commit figures, what is complete
     and relabelled (finished first, pure Python), what was moved aside and
     the exact command that exports the rest (resume.names).

Every step is logged and recorded in <exports>/export_recovery.json (one
entry per recovering run, appended). --no-oom-retry turns the policy off.
"""
from __future__ import annotations

import argparse
import dataclasses
import importlib
import logging
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from module_base.settings_store import SettingsStore, realityscan_env  # noqa: E402
from modules import cesium_placement, export_oracle, rs_preflight  # noqa: E402
from modules.flight_logs import crs_for_flight_log  # noqa: E402
from modules.realityscan_interface.realityscan_cli import (  # noqa: E402
    METADATA_DIR, RealityScanCLI)


# Per component, ExportDeliverables.bat writes one subfolder per format.
# 'las' is the Nira point cloud: Nira takes LAS/LAZ/E57 and never PLY, and
# a point cloud can only join an asset in its INITIAL upload.
EXPORT_KINDS = ('obj', 'fbx', 'ply', 'las')
POINT_CLOUD_KINDS = ('ply', 'las')

# The one variable that declares an export deliberately local, and the one
# that pins the project and output CRS. Both are read by
# ExportDeliverables.bat as well; nothing else selects the frame.
LOCAL_FRAME_ENV = 'RS_ALLOW_UNPINNED_CRS'
CRS_ENV = 'RS_PROJECT_CRS'

# What ExportDeliverables.bat exports each format folder with, per frame,
# and the coordinate type each folder must then carry. Its own `set` lines
# name the same files (testing/test_export_wiring.py holds the two
# together). A mesh goes out as type 2: centred vertices, the offset in the
# .rsInfo, which keeps an ASCII OBJ's digits for the geometry and is what
# Nira and Unreal place by. The LAS goes out as type 1: a point-cloud
# reader takes coordinates from the file and never opens the sidecar, and
# LAS stores integer records with a scale and offset, so full UTM costs
# nothing (a float32 PLY at UTM magnitude loses 0.06 m to 1 m - FINDINGS
# 2026-10-02, export-frame probe). The local frame has no LAS: its point
# cloud would carry no position, and Nira is the only reader of the LAS.
GEOREFERENCED_PRESETS = {
    'obj': ('ModelExportParamsOBJ_NiraParts.xml', '2'),
    'fbx': ('ModelExportParamsFBX_Parts.xml', '2'),
    'ply': ('ModelExportParamsPLY_DensePoints.xml', '2'),
    'las': ('ModelExportParamsLAS_ProjectOutput.xml', '1'),
}
LOCAL_PRESETS = {
    'obj': ('ModelExportParamsLocal_OBJ_Parts.xml', '0'),
    'fbx': ('ModelExportParamsLocal_FBX_Parts.xml', '0'),
    'ply': ('ModelExportParamsLocal_PLY_DensePoints.xml', '0'),
}

# Exit codes of the two export scripts beyond 0 / 1 and SetVariables.bat's
# 2-5, so a driver can tell "the export ran and its files are on disk" from
# "the workflow failed". 6: the script's own export oracle BLOCKED a folder.
# 7: the files were written and NOT verified - no interpreter at the tail
# (RS_PREFLIGHT=off, which never looks for one) - on a georeferenced run.
EXIT_EXPORT_BLOCKED = 6
EXIT_EXPORT_UNVERIFIED = 7
EXPORTED_EXIT_CODES = (0, EXIT_EXPORT_BLOCKED, EXIT_EXPORT_UNVERIFIED)

# authority:id. The value reaches ExportDeliverables.bat and ModelToFinal.bat
# through the environment and is expanded UNQUOTED on a command line
# (-setProjectCoordinateSystem %RS_PROJECT_CRS%), so anything but this
# shape - an `&`, a space - is refused before it can be run as cmd syntax.
_CRS_SHAPE = re.compile(r'[A-Za-z][A-Za-z0-9_.-]*:[A-Za-z0-9_.-]+')

# Remedy (A), owner decision 2026-10-03 (module docstring). The driver sets
# these for ExportDeliverables.bat ONLY when --relabel-to is on its command
# line, and removes them otherwise: a value left in an operator's shell
# must never turn an export into a relabel of RealityScan's own record.
RELABEL_TO_ENV = 'RS_EXPORT_RELABEL_TO'
RELABEL_REASON_ENV = 'RS_EXPORT_RELABEL_REASON'
RELABEL_MODULE = 'modules.hemisphere_relabel'
# There is no default reason. One that named NA167's decision went into the
# record of whatever dive was relabelled without --relabel-reason, as that
# dive's who and why - the provenance every publisher prints (review
# 2026-10-03); the tool's own rule is "never a default".
# The reason reaches the .bat through RS_EXPORT_RELABEL_REASON, and the .bat
# hands the relabel CLI the variable's NAME (--reason-env), so the text is
# never parsed by cmd (hard rule 8: data crosses into cmd by environment,
# never on a command line). It is still held to what a cmd line could
# carry inside double quotes, because the operator's way to repeat or undo
# a relabel by hand is `--reason "<the same text>"`: a `"` ends the quoting
# and exposes the rest to cmd, `%` is expanded twice by `call`, `call`
# doubles `^`, `!` is eaten under delayed expansion, and & | < > would run
# or redirect if the text were ever echoed unquoted.
_REASON_FORBIDDEN = frozenset('"%^!&|<>')
_REASON_MAX = 400
# The dive's flight log, for the .bat's tail under a relabel: its relabel
# and its oracle then judge with the nav envelope and the zone tag this
# driver judges with. Without it the tail refuses a relabel the driver
# accepts - an export that is a plausible place under both labels needs the
# zone tag (hemisphere_relabel._position_check) - and the run fails on the
# disagreement. The .bat puts it on a `call` line in double quotes after
# `pushd` to the checkout, so it goes absolute, and % and ^ (which `call`
# expands twice / doubles inside quotes) are refused.
FLIGHT_LOG_ENV = 'RS_EXPORT_FLIGHT_LOG'
_PATH_FORBIDDEN = frozenset('%^"')

# One token, exactly "1", as RS_ALLOW_UNPINNED_CRS is read (and as
# ExportDeliverables.bat reads both): `set X=1 && script` stores "1 ".
KEEP_PROJECT_ENV = 'RS_EXPORT_KEEP_PROJECT'

# The mesh model the OBJ and the FBX are exported from is
# <component>_<suffix>. GenerateModel.bat leaves _Simplified_Textured, the
# .bat's default; NA167 H2075's deliverable is _Smoothed_Textured, the
# owner's smooth pass (its 2026-10-01 export used it). The .bat expands the
# suffix inside the quoted model name of its -exportModel lines, so it is
# held to ASCII letters, digits and underscores - the class the .bat's
# :meshSuffix accepts - and refused otherwise (hard rule 8). The driver sets
# the variable only for --mesh-suffix and removes it otherwise, so a value
# left in a shell never changes which mesh is delivered.
MESH_SUFFIX_ENV = 'RS_EXPORT_MESH_SUFFIX'
DEFAULT_MESH_SUFFIX = 'Simplified_Textured'
_MESH_SUFFIX_SHAPE = re.compile(r'[A-Za-z0-9_]+')


class FrameError(ValueError):
    """An export that may not start: no CRS for a georeferenced frame, a
    CRS that cannot be used, a preset whose frame cannot be told, or a
    relabel, keep-project or mesh-suffix request that cannot be honoured
    as given."""


@dataclass(frozen=True)
class ExportFrame:
    """The frame one export run is made in, and what verifies it.

    ``local``: coordinate type 0, verified with allow_local and never
    publishable. ``crs``: authority:id, lower case, pinned as project and
    output CRS when set. ``nav_envelope``: the flight log's, which a type 2
    offset must fall inside.
    """

    local: bool
    crs: str | None = None
    flight_log: str | None = None
    nav_envelope: dict | None = None

    @property
    def log_crs(self) -> str | None:
        """The CRS the flight log's NAME declares (its zone tag), or None.
        Evidence about the dive that the pinned CRS is not: the oracle uses
        it to tell an alignment georeferenced in the other hemisphere from
        an export pinned to the other twin of the zone
        (cesium_placement.diagnose_hemisphere)."""
        return crs_for_flight_log(self.flight_log) if self.flight_log else None

    def describe(self) -> str:
        if self.local:
            return ("FRAME: LOCAL - coordinate type 0, RealityScan's local "
                    'scene frame. Verified as a local export; NOT '
                    'publishable to Cesium or Nira.')
        return (f'FRAME: georeferenced in {self.crs} (project and output '
                'coordinate system pinned)')


def _missing_crs(what: str, flight_log: str | None) -> str:
    untagged = ''
    if flight_log:
        untagged = (f' The flight log {flight_log} names no UTM zone '
                    '(flight_log_<zone><band>_UTM.txt), so it gives the nav '
                    'envelope and not the coordinate system.')
    return (
        f'{what} is a georeferenced export and no coordinate system was '
        'given: no --crs, no zone-tagged --flight-log, and RS_PROJECT_CRS is '
        'not set.' + untagged + ' Without one the export is labelled with '
        'whatever coordinate system the project last held - NA165 H2060 '
        'went out labelled UTM 55N for a 2S dive. Pass --crs epsg:NNNNN, '
        "the CRS of the dive (a zone-tagged --flight-log sets it too), or "
        '--local-frame if the campaign is deliberately not georeferenced '
        '(its exports are then local, coordinate type 0, and cannot be '
        'published to Cesium or Nira).')


def resolve_frame(*, crs: str | None = None, flight_log: str | None = None,
                  local_frame: bool = False, env=None,
                  what: str = 'This export') -> ExportFrame:
    """The frame an export driver runs in, or FrameError naming the remedy.

    The CRS is ``crs``, else the zone of a tagged ``flight_log`` (which
    overrides an inherited RS_PROJECT_CRS, as it always has), else
    RS_PROJECT_CRS from ``env``. An explicit ``crs`` that disagrees with
    the flight log's zone is refused rather than resolved: one of the two
    is wrong and nothing here can tell which. Any flight log, tagged or
    not, gives the nav envelope - NA167's flight_log_53N.txt has no tag
    and still bounds where its type 2 offsets may land.

    A georeferenced frame with no CRS is refused (FrameError); with
    ``local_frame`` the CRS is optional and pinned only when given.
    """
    env = os.environ if env is None else env
    given = (crs or '').strip() or None
    inherited = (env.get(CRS_ENV) or '').strip() or None
    chosen = given or inherited
    nav_envelope = None
    if flight_log:
        derived = crs_for_flight_log(flight_log)
        if derived:
            derived = derived.lower()
            if given and given.lower() != derived:
                raise FrameError(
                    f'--crs {given} disagrees with --flight-log {flight_log}, '
                    f'whose name says {derived}. One of them is not the CRS '
                    'of this dive (NA167 H2075 was georeferenced in zone 53 '
                    'SOUTH by exactly such a mix-up, FINDINGS 2026-10-02). '
                    'Pass the one that is right, or both agreeing.')
            chosen = derived
        try:
            nav_envelope = cesium_placement.nav_envelope_from_flight_log(
                Path(flight_log))
        except (OSError, cesium_placement.PlacementError) as exc:
            raise FrameError(
                f'--flight-log {flight_log} cannot be used: {exc}. Pass the '
                "dive's flight log (filename;X;Y;Z rows).") from exc
    if chosen is not None and not _CRS_SHAPE.fullmatch(chosen):
        raise FrameError(
            f'"{chosen}" is not a coordinate system RealityScan can be '
            'given: it takes authority:id, e.g. epsg:32653. Correct --crs '
            'or RS_PROJECT_CRS.')
    if chosen is None and not local_frame:
        raise FrameError(_missing_crs(what, flight_log))
    return ExportFrame(local=bool(local_frame),
                       crs=chosen.lower() if chosen else None,
                       flight_log=flight_log, nav_envelope=nav_envelope)


def workspace_flight_log(root) -> Path | None:
    """The zone-tagged flight log of the workspace at ``root``, or None for
    a local-frame campaign (no zone tag anywhere).

    The merge output is searched first: the exported components were built
    against the merge's union log. Moved here from wildscan.session
    (2026-10-02) so that the export driver can read the frame at launch
    itself (--frame-from-workspace) and every consumer of a plan - the TUI,
    wildscan.runner, a driver executing wildscan.plan's JSON - gets the
    same answer; wildscan.session delegates to it.
    """
    from modules.workspace_census import Workspace, _find_flight_logs
    ws = Workspace(root)
    candidates = list(_find_flight_logs(ws.raw_images)) or \
        list(_find_flight_logs(ws.root))
    merge = ws.latest_merge()
    if merge:
        candidates = sorted(merge.glob('flight_log*_UTM.txt')) + candidates
    for path in candidates:
        if crs_for_flight_log(str(path)):
            return path
    return None


def workspace_frame_args(root) -> list[str]:
    """The export frame of the workspace at ``root`` as this driver's own
    flags: ``--crs <epsg> --flight-log <log>`` from its zone-tagged flight
    log, or ``--local-frame`` when it has none - NEVER neither.

    No tagged log is how the portal has always told a local-frame campaign
    (workspace_flight_log), and the flag says so instead of leaving it to
    whatever RS_PROJECT_CRS a shell holds.
    """
    log = workspace_flight_log(root)
    crs = crs_for_flight_log(str(log)) if log is not None else None
    if crs:
        return ['--crs', crs.lower(), '--flight-log', str(log)]
    return ['--local-frame']


def apply_frame(frame: ExportFrame, env=None) -> None:
    """Put the frame on the environment a workflow script inherits.

    RS_ALLOW_UNPINNED_CRS is set ONLY for a local frame and removed
    otherwise, so a value left in an operator's shell cannot turn a
    driver's georeferenced export local. RS_PROJECT_CRS is the resolved
    CRS, or absent.
    """
    env = os.environ if env is None else env
    if frame.crs:
        env[CRS_ENV] = frame.crs
    else:
        env.pop(CRS_ENV, None)
    if frame.local:
        env[LOCAL_FRAME_ENV] = '1'
    else:
        env.pop(LOCAL_FRAME_ENV, None)


def local_frame_declared(env=None) -> bool:
    """RS_ALLOW_UNPINNED_CRS=1, read as ExportDeliverables.bat reads it -
    `for /f "tokens=1,2"`, blanks and tabs the delimiters: one token,
    exactly "1" (``set X=1 && script`` stores "1 ") - and as
    rs_preflight.export_frame() does, so the gate checks the profile the
    script exports with."""
    env = os.environ if env is None else env
    return _tokens(env.get(LOCAL_FRAME_ENV)) == ['1']


def _tokens(value: str | None) -> list[str]:
    """A variable as ExportDeliverables.bat's `for /f "tokens=1,2"` sees
    it: blanks and tabs are the delimiters."""
    return [token for token in re.split(r'[ \t]+', value or '') if token]


# ---------------------------------------------------------------------------
# Remedy (A): export in the twin, relabel to the real CRS (owner decision
# 2026-10-03; FINDINGS 2026-10-02 [NA167 H2075], the hemisphere entries)
# ---------------------------------------------------------------------------

_UTM_EPSG = re.compile(r'epsg:(326|327)(\d\d)', re.IGNORECASE)


@dataclass(frozen=True)
class Relabel:
    """Remedy (A) for one run. RealityScan exports in ``from_crs``, the
    other hemisphere's twin of the dive's zone, which is where the
    alignment's numbers are the nav's own; every format folder is then
    relabelled ``to_crs``, the dive's real CRS, by modules.hemisphere_relabel
    with ``reason`` in its record. Both lower-case authority:id."""

    from_crs: str
    to_crs: str
    reason: str

    def verify_frame(self, frame: ExportFrame) -> ExportFrame:
        """The frame a relabelled folder is verified in: the export's,
        under the REAL coordinate system."""
        return dataclasses.replace(frame, crs=self.to_crs)

    def describe(self) -> str:
        return (f'RELABEL (owner decision 2026-10-03, remedy (A)): exported '
                f'in {self.from_crs}, the other hemisphere\'s twin of '
                f'{self.to_crs}; every format folder is then relabelled '
                f'{self.to_crs} by {RELABEL_MODULE} (record: <folder>/'
                f'hemisphere_relabel.json, --undo restores the originals) '
                f'and verified under {self.to_crs}. Reason: {self.reason}')

    def summary(self) -> str:
        return (f'FRAME: georeferenced in {self.to_crs} - exported in '
                f'{self.from_crs} and RELABELLED by owner decision; each '
                'format folder holds its hemisphere_relabel.json record.')


def utm_twin(crs: str) -> str:
    """The other hemisphere's twin of a WGS 84 UTM zone: ``'epsg:32753'``
    for ``'epsg:32653'`` and back. FrameError for anything else: only these
    120 codes have a twin that differs from them by the 10,000,000 m false
    northing alone, which is what makes the relabel exact."""
    match = _UTM_EPSG.fullmatch((crs or '').strip())
    if not match or not 1 <= int(match.group(2)) <= 60:
        raise FrameError(
            f'{crs!r} is not a WGS 84 UTM zone (epsg:326zz north, '
            'epsg:327zz south, zz 01-60). The relabel swaps a zone for its '
            "other hemisphere's twin, which differs only by the 10,000,000 m "
            'false northing; no other coordinate system has one. Name the '
            "dive's real CRS, e.g. epsg:32653 for NA167 H2075.")
    other = '327' if match.group(1) == '326' else '326'
    return f'epsg:{other}{match.group(2)}'


def check_relabel_reason(reason: str | None) -> str:
    """The reason recorded with a relabel, or FrameError. Required: the
    record says who decided to relabel THIS dive and why, and no default
    can say that. It crosses into ExportDeliverables.bat by environment and
    the .bat passes it on by name, but the hand-run way to repeat a relabel
    quotes it on a cmd line, so the characters cmd would act on there are
    refused (_REASON_FORBIDDEN)."""
    text = (reason or '').strip()
    if not text:
        raise FrameError(
            '--relabel-to needs --relabel-reason: the relabel edits the file '
            "the export oracle treats as RealityScan's own record, and its "
            'record says who decided it for THIS dive and why - for NA167 '
            'H2075, e.g. "owner decision 2026-10-03, remedy (A), FINDINGS '
            '2026-10-03 [NA167 H2075]". No default can say that.')
    bad = sorted({char for char in text
                  if char in _REASON_FORBIDDEN or not ' ' <= char <= '~'})
    if bad:
        raise FrameError(
            f'--relabel-reason carries {", ".join(ascii(c) for c in bad)}: '
            'it goes into every relabel record, and repeating or checking a '
            'relabel by hand quotes it on a cmd line (--reason "..."), where '
            'cmd ends the quoting at a ", expands % twice, doubles ^ and acts '
            'on & | < > (CONTRIBUTING.md hard rule 8). Use printable ASCII '
            'without those characters.')
    if len(text) > _REASON_MAX:
        raise FrameError(
            f'--relabel-reason is {len(text)} characters; at most '
            f'{_REASON_MAX} fit the record and a cmd line. Shorten it and '
            'point to where the decision is written down.')
    return text


def resolve_relabel(relabel_to: str, *, crs: str | None = None,
                    flight_log: str | None = None, local_frame: bool = False,
                    reason: str | None = None
                    ) -> tuple[ExportFrame, Relabel]:
    """The frame of a remedy (A) run and its relabel, or FrameError naming
    what to do instead.

    ``relabel_to`` is the dive's REAL coordinate system, a WGS 84 UTM zone;
    the export frame is pinned to its twin (utm_twin). Refused:

      - with ``local_frame``: a local export has no hemisphere to correct;
      - a ``crs`` that is neither the real CRS nor its twin: a third
        coordinate system means one of the two flags is not this dive's;
      - a zone-tagged ``flight_log`` naming anything but the real CRS. When
        it names the TWIN, the dive IS in the twin: the alignment is right,
        only an export label was wrong, and a relabel would put a correct
        survey 10,000 km away where every later check accepts it (cause
        'label', FINDINGS 2026-10-02 "two different mistakes").

    The flight log itself is REQUIRED (FrameError without one): its nav
    envelope is the only check that catches a wrong zone - a typo of
    ``epsg:32654`` for the zone 53 dive pins 32754, RealityScan reprojects
    the survey there, and relabelled 32654 it lies 600 km east of the site,
    inside that code's area of use and past every other check (review
    2026-10-03). An untagged log - NA167's raw/nav/flight_log_53N.txt - is
    accepted, and its nav envelope bounds where the relabelled offsets may
    land. So is the reason (check_relabel_reason). An inherited
    RS_PROJECT_CRS is replaced by the twin, as a zone-tagged log replaces
    it in resolve_frame.
    """
    if local_frame:
        raise FrameError(
            '--relabel-to relabels a GEOREFERENCED export that sits in the '
            'other hemisphere; --local-frame exports in RealityScan\'s local '
            'scene frame, which has no hemisphere to correct. Pass one of '
            'them, not both.')
    real = (relabel_to or '').strip().lower()
    try:
        twin = utm_twin(real)
    except FrameError as exc:
        raise FrameError(f'--relabel-to: {exc}') from exc
    given = (crs or '').strip().lower() or None
    if given and given not in (real, twin):
        raise FrameError(
            f'--crs {given} is neither {real}, the dive\'s CRS that '
            f'--relabel-to names, nor {twin}, its twin that the export is '
            'pinned to. A relabel run exports in the twin and labels the '
            'result with the real CRS, so a third coordinate system means one '
            'of the two flags is not this dive\'s. Drop --crs (--relabel-to '
            'sets both), or correct the one that is wrong.')
    if not flight_log:
        raise FrameError(
            f"--relabel-to {real} needs the dive's --flight-log. Exported "
            f'under {twin}, the files hold the nav\'s own numbers - that is '
            'what makes the relabel exact - and only the nav envelope can '
            'show it: an area-of-use test cannot catch a wrong zone (a typo '
            'of --relabel-to epsg:32654 for a zone 53 dive relabels clean '
            'without one, 600 km east of the site). Pass the flight log '
            '(for NA167 H2075: raw/nav/flight_log_53N.txt).')
    nav_envelope = None
    if flight_log:
        bad = sorted({char for char in os.path.abspath(flight_log)
                      if char in _PATH_FORBIDDEN})
        if bad:
            raise FrameError(
                f'--flight-log {flight_log} carries {", ".join(bad)}: under '
                f'--relabel-to it reaches ExportDeliverables.bat as '
                f'{FLIGHT_LOG_ENV} and its tail quotes it on a `call` line, '
                'where cmd expands % twice and doubles ^ (CONTRIBUTING.md '
                'hard rule 8). Copy the flight log to a path without them.')
        derived = (crs_for_flight_log(flight_log) or '').lower() or None
        if derived == twin:
            raise FrameError(
                f'--flight-log {flight_log} names {twin}: the dive is in '
                f'{twin}, so the alignment is right and an export labelled '
                f'{real} was merely pinned to the wrong twin. Export with '
                f'--crs {twin} and do NOT relabel: relabelling a correct '
                'survey moves it 10,000 km, to a position every later check '
                'accepts (FINDINGS 2026-10-02, wrong hemisphere: two '
                'different mistakes).')
        if derived and derived != real:
            raise FrameError(
                f'--flight-log {flight_log} names {derived}, and --relabel-to '
                f'says the dive is in {real}. One of them is not the CRS of '
                'this dive; pass the one that is right.')
        try:
            nav_envelope = cesium_placement.nav_envelope_from_flight_log(
                Path(flight_log))
        except (OSError, cesium_placement.PlacementError) as exc:
            raise FrameError(
                f'--flight-log {flight_log} cannot be used: {exc}. Pass the '
                "dive's flight log (filename;X;Y;Z rows).") from exc
    frame = ExportFrame(local=False, crs=twin, flight_log=flight_log,
                        nav_envelope=nav_envelope)
    return frame, Relabel(from_crs=twin, to_crs=real,
                          reason=check_relabel_reason(reason))


def apply_relabel(relabel: Relabel | None, env=None, *,
                  flight_log: str | None = None) -> None:
    """Put the relabel on the environment ExportDeliverables.bat inherits -
    or take it OFF: an RS_EXPORT_RELABEL_TO left in an operator's shell must
    not make the script edit RealityScan's record unasked.

    ``flight_log`` (the frame's) goes with it, absolute, as
    RS_EXPORT_FLIGHT_LOG: the evidence the .bat's tail relabels and
    verifies with (FLIGHT_LOG_ENV). Removed otherwise - this driver
    verifies with the flight log itself - so a stray value never reaches
    the script either."""
    env = os.environ if env is None else env
    if relabel is None:
        env.pop(RELABEL_TO_ENV, None)
        env.pop(RELABEL_REASON_ENV, None)
        env.pop(FLIGHT_LOG_ENV, None)
        return
    env[RELABEL_TO_ENV] = relabel.to_crs
    env[RELABEL_REASON_ENV] = relabel.reason
    if flight_log:
        env[FLIGHT_LOG_ENV] = os.path.abspath(flight_log)
    else:
        env.pop(FLIGHT_LOG_ENV, None)


def relabel_tool():
    """modules.hemisphere_relabel, imported when a relabel is asked for and
    never at the top of this module: finish_model, run_decimate and wildscan
    import this one, and none of them may stop because the relabel tool
    cannot load. Through importlib, so sys.modules is the one place it is
    found."""
    return importlib.import_module(RELABEL_MODULE)


def relabel_folder(folder: str, relabel: Relabel, *,
                   nav_envelope: dict | None = None,
                   dive_crs: str | None = None, when: str | None = None,
                   logger: logging.Logger | None = None) -> dict:
    """modules.hemisphere_relabel over ONE format folder.

    ``nav_envelope`` and ``dive_crs`` (the zone tag of the dive's flight
    log, ExportFrame.log_crs) are the tool's own evidence checks; ``when``
    goes into its record as given - the caller reads the clock, the
    library never does.

    Returns ``{'folder', 'ok', 'changed', 'record', 'message'}``; ``changed``
    counts the files the tool edited (0 when the folder was already
    relabelled - ExportDeliverables.bat's tail does it first - which the
    tool reports as an idempotent no-op). Anything but a result that is ok,
    verified and labelled ``relabel.to_crs`` is a refusal and is logged
    whole: an edit of a deliverable that cannot be shown to be right is not
    one, and the tool's message is the operator's only account of why.
    """
    logger = logger or logging.getLogger('export_deliverables')
    out = {'folder': folder, 'ok': False, 'changed': 0, 'record': '',
           'message': ''}
    try:
        result = relabel_tool().relabel_directory(
            Path(folder), relabel.from_crs, relabel.to_crs,
            reason=relabel.reason, nav_envelope=nav_envelope, logger=logger,
            dive_crs=dive_crs, when=when)
    except Exception as exc:  # noqa: BLE001 - a crash is a refusal, never a pass
        message = (f'{folder} was NOT relabelled: {type(exc).__name__}: '
                   f'{exc}')
        logger.error('[REFUSED] %s', _ascii(message))
        out['message'] = message
        return out
    message = str(result.get('message') or '')
    files = result.get('files') or ()
    out.update(changed=sum(1 for entry in files if entry.get('changed')),
               record=str(result.get('record') or ''), message=message)
    labelled = str(result.get('to') or relabel.to_crs)
    if result.get('rollback_failed') or result.get('partial'):
        # The tool's exit 1: it died part-way and could not put the files
        # back. Its record says what is where; nothing here may guess.
        why = ('stopped part-way and NOT rolled back - read its record '
               'before touching the folder')
    elif not result.get('ok'):
        why = 'refused'
    elif not result.get('verified'):
        why = 'edited and NOT verified by the tool'
    elif labelled.lower() != relabel.to_crs.lower():
        why = f'labelled {labelled}, not {relabel.to_crs}'
    else:
        out['ok'] = True
        logger.info('relabel %s -> %s: %s - %d file(s) changed. %s',
                    relabel.from_crs, relabel.to_crs, _ascii(folder),
                    out['changed'], _ascii(message))
        return out
    logger.error('[REFUSED] relabel %s -> %s of %s: %s. %s',
                 relabel.from_crs, relabel.to_crs, _ascii(folder), why,
                 _ascii(message or '(the tool gave no message)'))
    out['message'] = f'{why}: {message}' if message else why
    return out


def relabel_deliverables(exports_dir: str, names: list[str],
                         relabel: Relabel, *,
                         nav_envelope: dict | None = None,
                         dive_crs: str | None = None, when: str | None = None,
                         logger: logging.Logger | None = None) -> list[dict]:
    """relabel_folder over EVERY format folder this run produced (per
    component, each kind expected_kinds() names: obj, fbx, ply, las), so a
    refusal is reported for every folder it applies to at once."""
    out = []
    for name in names:
        for kind in expected_kinds():
            verdict = relabel_folder(os.path.join(exports_dir, name, kind),
                                     relabel, nav_envelope=nav_envelope,
                                     dive_crs=dive_crs, when=when,
                                     logger=logger)
            out.append(dict(verdict, component=name, kind=kind))
    return out


# ---------------------------------------------------------------------------
# Keep the project (2026-10-03): exporting never modifies it
# ---------------------------------------------------------------------------

def keep_project_declared(env=None) -> bool:
    """RS_EXPORT_KEEP_PROJECT=1, read as ExportDeliverables.bat reads it:
    one token, exactly "1"."""
    env = os.environ if env is None else env
    return _tokens(env.get(KEEP_PROJECT_ENV)) == ['1']


def resolve_keep_project(flag: bool = False, env=None) -> bool:
    """Whether this run leaves the project as it is: ``--keep-project``,
    or RS_EXPORT_KEEP_PROJECT=1 inherited. A value that is neither 1 nor
    plainly off (unset, blank, first token 0) is refused, as
    ExportDeliverables.bat refuses it: one reading of it modifies the
    project and the other does not."""
    env = os.environ if env is None else env
    if flag:
        return True
    raw = env.get(KEEP_PROJECT_ENV)
    tokens = _tokens(raw)
    if not tokens or tokens[0] == '0':
        return False
    if tokens == ['1']:
        return True
    raise FrameError(
        f'{KEEP_PROJECT_ENV}={raw!r} is neither 1 (keep the project: no '
        'residual sweep, no save) nor 0. Pass --keep-project to keep it, or '
        'unset the variable to let the export sweep the residual "Model N" '
        'models and save the project.')


def apply_keep_project(keep: bool, env=None) -> None:
    """RS_EXPORT_KEEP_PROJECT=1 for the workflow script, or removed."""
    env = os.environ if env is None else env
    if keep:
        env[KEEP_PROJECT_ENV] = '1'
    else:
        env.pop(KEEP_PROJECT_ENV, None)


# ---------------------------------------------------------------------------
# The mesh model (2026-10-03): which <component>_<suffix> is the deliverable
# ---------------------------------------------------------------------------

def check_mesh_suffix(suffix: str) -> str:
    """``--mesh-suffix`` as given, or FrameError. ASCII letters, digits and
    underscores only (_MESH_SUFFIX_SHAPE), as ExportDeliverables.bat's
    :meshSuffix accepts: the suffix is expanded inside a quoted model name
    on a cmd line, where a double quote ends the quoting. Empty is refused
    as well - given on the command line it is a mistake (an unset shell
    variable in a script), not a request for the default."""
    if not _MESH_SUFFIX_SHAPE.fullmatch(suffix or ''):
        raise FrameError(
            f'--mesh-suffix {suffix!r} is not a model suffix: '
            'ExportDeliverables.bat exports <component>_<suffix> as the OBJ '
            'and the FBX and expands it inside a quoted model name on a cmd '
            'line (CONTRIBUTING.md hard rule 8), so it takes ASCII letters, '
            'digits and underscores only, e.g. --mesh-suffix '
            'Smoothed_Textured. '
            f'Leave the flag out for <component>_{DEFAULT_MESH_SUFFIX}.')
    return suffix


def apply_mesh_suffix(suffix: str | None, env=None) -> None:
    """RS_EXPORT_MESH_SUFFIX for the workflow script, or removed: without
    --mesh-suffix the .bat exports <component>_Simplified_Textured, never
    whatever an operator's shell left in the variable."""
    env = os.environ if env is None else env
    if suffix:
        env[MESH_SUFFIX_ENV] = suffix
    else:
        env.pop(MESH_SUFFIX_ENV, None)


def preset_frame(preset: str) -> str:
    """'local' or 'georeferenced': what a model-export preset exports in,
    from its MvsExportcoordinatesystemtype.

    Type 0 is local; 1 and 2 are georeferenced. Anything else - type 3
    (Earth-centred, refused by every reader), a value no export writes, or
    no key at all, which leaves the export dialog's last state in force
    (the NA167 class of failure) - is a FrameError: a frame that cannot be
    told before the export cannot be checked after it.
    """
    try:
        entries = export_oracle.read_preset(Path(preset))
    except export_oracle.ExportOracleError as exc:
        raise FrameError(str(exc)) from exc
    value = (entries.get(export_oracle.TYPE_KEY) or '').strip()
    if value == '0':
        return 'local'
    if value in export_oracle.GEOREFERENCED_TYPES:
        return 'georeferenced'
    shown = f'={value}' if value else ' not at all'
    raise FrameError(
        f'{preset} sets {export_oracle.TYPE_KEY}{shown}, so what frame its '
        'export lands in is not known: only 0 (local), 1 and 2 '
        '(georeferenced) are exported with. Name the key with one of them.')


def deliverable_presets(local: bool,
                        metadata_dir: str | None = None) -> dict:
    """``{kind: (preset path, coordinate type)}`` for one frame."""
    table = LOCAL_PRESETS if local else GEOREFERENCED_PRESETS
    folder = metadata_dir or METADATA_DIR
    return {kind: (os.path.join(folder, name), cs_type)
            for kind, (name, cs_type) in table.items()}


def expected_kinds(env=None) -> tuple[str, ...]:
    """The formats this run is actually supposed to produce.

    RS_EXPORT_SKIP_PLY makes ExportDeliverables.bat skip the dense PLY, whose
    source model (`<comp>_HighPoly_Raw` / `_HighPoly_Textured`) does not
    survive GenerateModel in this build. The census must agree with the
    workflow: without this it reported "1 of 3 expected deliverable folder(s)
    hold no file: <comp>/ply" and failed a run whose OBJ and FBX were both
    complete (NA165/H2060, 2026-09-01).

    The skip drops the LAS as well: both point clouds are exported from the
    same coloured `<comp>_HighPoly_Raw`, after the one -calculateVertexColors,
    so where the PLY cannot be made neither can the LAS. The price is a Nira
    asset with no point cloud, which cannot be added later. A local frame
    drops the LAS (LOCAL_PRESETS has none).

    Deliberately env-driven and narrow - the census keeps its teeth for every
    format the run DID ask for.
    """
    env = os.environ if env is None else env
    kinds = EXPORT_KINDS
    if local_frame_declared(env):
        kinds = tuple(k for k in kinds if k != 'las')
    if env.get('RS_EXPORT_SKIP_PLY'):
        kinds = tuple(k for k in kinds if k not in POINT_CLOUD_KINDS)
    return kinds


def read_component_names(names_file: str) -> list[str]:
    """Non-blank component names from the list file, BOM-tolerant."""
    with open(names_file, encoding='utf-8-sig') as fh:
        return [line.strip() for line in fh if line.strip()]


def existing_exports(exports_dir: str, names: list[str]) -> list[str]:
    """Files already under the format folders this run exports into, as
    '<component>/<kind>/<file>' - every kind, whichever this run expects.

    ExportDeliverables.bat writes <exports>/<component>/<kind>/ and never
    clears it, and the census and the export oracle take every file there
    as this run's. So an earlier export left in place is judged as this
    one (review 2026-10-02): the NA167 whole OBJ of 2026-10-01 beside a
    by-parts re-export failed as "preset not applied", whose remedy - export
    again into the same folder - reproduced it; and a re-model that cut a
    model into fewer parts left the old extra parts, each with its own
    valid sidecar, to pass as this export's and be uploaded with it. A
    do-nothing export would be satisfied by the last run's files outright.
    A kind this run does not write (las under the local frame) is counted
    too: publish_batch takes every folder it finds. Deliverables are never
    overwritten (docs/AGENT_OPERATIONS.md mandate 3), so a non-empty
    folder is a refusal before the boot, not a cleanup.
    """
    found = []
    for name in names:
        for kind in EXPORT_KINDS:
            folder = Path(exports_dir) / name / kind
            if not folder.is_dir():
                continue
            found += [f'{name}/{kind}/{path.relative_to(folder).as_posix()}'
                      for path in sorted(folder.rglob('*')) if path.is_file()]
    return found


def missing_exports(exports_dir: str, names: list[str]) -> list[str]:
    """'<component>/<kind>' entries that hold no non-empty file.

    The .bat's per-component loop runs zero iterations on an empty name
    list, falls through to -quit and exits 0; and a selection-driven
    export under -silent can auto-answer the "Export Selection" dialog and
    export NOTHING while still succeeding (MergeZoneComponents.bat records
    the census reading 0). Exit code plus an empty errors marker is
    therefore not evidence a deliverable exists (audit 2026-08-07).
    """
    missing = []
    kinds = expected_kinds()
    for name in names:
        for kind in kinds:
            kind_dir = os.path.join(exports_dir, name, kind)
            try:
                produced = any(
                    os.path.getsize(os.path.join(kind_dir, f)) > 0
                    for f in os.listdir(kind_dir)
                    if os.path.isfile(os.path.join(kind_dir, f)))
            except OSError:
                produced = False
            if not produced:
                missing.append(f'{name}/{kind}')
    return missing


def _ascii(text: str) -> str:
    """The cp1252 console raises on a character it cannot encode, and a
    finding quotes paths and sidecar values verbatim (CONTRIBUTING.md,
    Environment)."""
    return str(text).encode('ascii', 'backslashreplace').decode('ascii')


def verify_folder(folder: str, preset: str, *, frame: ExportFrame,
                  expect_type: str | None = None,
                  logger: logging.Logger | None = None) -> dict:
    """modules.export_oracle over ONE folder that ONE preset wrote.

    Every BLOCK is logged as an error and every WARN as a warning, whole:
    the oracle's message says what to do next and is the operator's only
    account of why the deliverable is not one. Returns ``{'folder',
    'preset', 'ok', 'blocks': [message, ...], 'warns': int, 'message'}``.
    Input the oracle cannot give a verdict on (a missing or unreadable
    preset, a folder that is not there) is a BLOCK too: an export nothing
    could verify is not a verified export.
    """
    logger = logger or logging.getLogger('export_deliverables')
    out = {'folder': folder, 'preset': preset, 'ok': False, 'blocks': [],
           'warns': 0, 'message': ''}
    try:
        result = export_oracle.verify_dir(
            Path(folder), Path(preset), expect_type=expect_type,
            crs=frame.crs, nav_envelope=frame.nav_envelope,
            allow_local=frame.local, dive_crs=frame.log_crs)
    except (export_oracle.ExportOracleError, OSError) as exc:
        message = (f'{folder} could not be verified against '
                   f'{os.path.basename(preset)}: {exc}')
        logger.error('[BLOCK] %s', _ascii(message))
        out.update(blocks=[message], message=message)
        return out
    for entry in result['files']:
        sidecar = os.path.basename(entry['sidecar'])
        for finding in entry['findings']:
            line = (f'[{finding["severity"]}] {finding["code"]}  {sidecar}  '
                    f'({finding["subject"]})\n    {finding["message"]}')
            if finding['severity'] == 'BLOCK':
                out['blocks'].append(f'{sidecar}: {finding["message"]}')
                logger.error('%s', _ascii(line))
            elif finding['severity'] == 'WARN':
                out['warns'] += 1
                logger.warning('%s', _ascii(line))
    if not result['ok'] and not out['blocks']:
        # verify_dir is not ok with no BLOCK when it found no sidecar at
        # all: zero files verified is not a pass.
        out['blocks'].append(result['message'])
        logger.error('[BLOCK] %s', _ascii(result['message']))
    out.update(ok=bool(result['ok']), message=result['message'])
    logger.info('export oracle: %s - %s', 'OK' if result['ok'] else
                'BLOCKED', _ascii(result['message']))
    return out


def verify_deliverables(exports_dir: str, names: list[str],
                        frame: ExportFrame, *,
                        logger: logging.Logger | None = None,
                        metadata_dir: str | None = None) -> list[dict]:
    """verify_folder over every format folder this run produced: per
    component, each kind expected_kinds() names, against the preset of the
    frame that wrote it and the coordinate type that folder must carry."""
    presets = deliverable_presets(frame.local, metadata_dir)
    verdicts = []
    for name in names:
        for kind in expected_kinds():
            preset, cs_type = presets[kind]
            verdict = verify_folder(os.path.join(exports_dir, name, kind),
                                    preset, frame=frame, expect_type=cs_type,
                                    logger=logger)
            verdicts.append(dict(verdict, component=name, kind=kind))
    return verdicts


def run_export(project: str, exports_dir: str, names_file: str,
               log_dir: str = None, logger: logging.Logger = None,
               settings: SettingsStore = None):
    """Run ExportDeliverables.bat through the unified execution layer.

    Same argument contract as the .bat itself (%1 .rsproj project path,
    %2 output directory, %3 component-name list file - one name per
    line). ``log_dir`` defaults to ``<exports parent>/logs``, which for a
    workspace's ``exports/`` folder is the workspace ``logs/`` directory
    every other stage driver writes to. Returns the ``WorkflowResult``.

    Raises ``modules.rs_preflight.PreflightError`` when the launcher's
    preflight gate refuses the boot (nothing was started); it is not
    folded into a failed result, so a caller cannot record it and move on.
    """
    logger = logger or logging.getLogger('export_deliverables')
    settings = settings or SettingsStore()
    # Machine constants from the single source of truth (RS_INSTANCE /
    # RS_HEADLESS / RS_CACHE_DIR). Environment wins over stored values, so
    # a portal/driver that already exported RS_* is passed through
    # unchanged and this update is a no-op for it.
    os.environ.update(realityscan_env(settings))
    if log_dir is None:
        log_dir = os.path.join(
            os.path.dirname(os.path.abspath(exports_dir)) or '.', 'logs')
    cli = RealityScanCLI(logger, settings)
    return cli.run_batch_script(
        'ExportDeliverables.bat',
        [str(project), str(exports_dir), str(names_file)], str(log_dir))


def drive() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0], epilog=OOM_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--project', required=True,
                        help='.rsproj assembly project path')
    parser.add_argument('--exports', required=True,
                        help='output directory (per-component subfolders '
                             'are created by the workflow)')
    parser.add_argument('--names', required=True,
                        help='component-name list file, one name per line')
    parser.add_argument('--log_dir', default=None,
                        help='driver log directory '
                             '(default: <exports parent>/logs)')
    parser.add_argument('--flight-log', default=None,
                        help="the dive's flight log: its nav envelope bounds "
                             'every type 2 offset, and a zone-tagged one '
                             '(flight_log_<zone><band>_UTM.txt) also sets '
                             'the export CRS')
    parser.add_argument('--crs', default=None,
                        help='the CRS of the dive as authority:id (e.g. '
                             'epsg:32653), pinned as project and output '
                             'coordinate system. Required - from here, a '
                             'zone-tagged --flight-log or RS_PROJECT_CRS - '
                             'unless --local-frame')
    parser.add_argument('--local-frame', action='store_true',
                        help='export a campaign that is deliberately NOT '
                             'georeferenced: the Local_* presets (coordinate '
                             'type 0), no point cloud for Nira, nothing '
                             'publishable')
    parser.add_argument('--frame-from-workspace', default=None,
                        metavar='ROOT',
                        help='read the frame from this workspace NOW, at '
                             'launch: --crs and --flight-log from its '
                             'zone-tagged flight log, or --local-frame when '
                             'it has none. What a plan made before '
                             'georeference or merge wrote the log passes; '
                             'not with --crs, --flight-log or --local-frame')
    parser.add_argument('--relabel-to', default=None, metavar='EPSG',
                        help='remedy (A), an explicit owner decision per '
                             "dive (2026-10-03): the dive's REAL coordinate "
                             'system, a WGS 84 UTM zone (e.g. epsg:32653), '
                             'for an alignment georeferenced in the other '
                             'hemisphere (NA167 H2075, FINDINGS 2026-10-02). '
                             'The export is pinned to its twin (epsg:32753), '
                             'every format folder is then relabelled to this '
                             'CRS by modules.hemisphere_relabel (record: '
                             '<folder>/hemisphere_relabel.json; --undo '
                             'restores) and verified under it. REQUIRES '
                             '--flight-log (the nav is the only check that '
                             'catches a wrong zone) and --relabel-reason. Not '
                             'with --local-frame or --frame-from-workspace; '
                             '--crs, if given, must be this CRS or its twin; '
                             'a zone-tagged --flight-log must name this CRS')
    parser.add_argument('--relabel-reason', default=None, metavar='TEXT',
                        help='why THIS dive is relabelled, written into every '
                             'relabel record; required with --relabel-to (no '
                             'default). Printable ASCII without '
                             '" %% ^ ! & | < >')
    parser.add_argument('--keep-project', action='store_true',
                        help='do not modify the project: skip the residual '
                             '"Model N" sweep and the -save that '
                             'ExportDeliverables.bat otherwise runs before '
                             'exporting (RS_EXPORT_KEEP_PROJECT=1 for a hand '
                             "run). A finished project's residual models "
                             'are an owner question (NA167 holds 6 stray '
                             '"Model N") that an export must not answer; '
                             'the CRS pins still happen, in memory')
    parser.add_argument('--mesh-suffix', default=None, metavar='SUFFIX',
                        help='export the OBJ and the FBX from '
                             '<component>_SUFFIX instead of '
                             f'<component>_{DEFAULT_MESH_SUFFIX} (e.g. '
                             'Smoothed_Textured, NA167 H2075\'s deliverable '
                             'mesh); ASCII letters, digits and underscores '
                             f'only. Sets {MESH_SUFFIX_ENV}; without the '
                             'flag an inherited value is removed. The point '
                             'clouds stay <component>_HighPoly_Raw')
    parser.add_argument('--no-oom-retry', action='store_true',
                        help='on an out-of-memory crash, fail as before: no '
                             'census, no move, no cache clear, no retry '
                             '(see below)')
    parser.add_argument('--oom-chunk', type=int, default=DEFAULT_OOM_CHUNK,
                        metavar='N',
                        help='after an out-of-memory crash, retry in whole '
                             'exports of at most N components, the instance '
                             'restarted and its cache emptied before each '
                             f'(default {DEFAULT_OOM_CHUNK})')
    args = parser.parse_args()
    if args.oom_chunk < 1:
        parser.error('--oom-chunk must be at least 1')

    logging.basicConfig(
        level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    logger = logging.getLogger('export_deliverables')

    # A frame frozen when a plan was BUILT is wrong for a run whose
    # georeference or merge stage writes the zone-tagged flight log after
    # that: the headless plan baked --local-frame into the export of a dive
    # that was georeferenced by the time it exported, and the export went
    # out local, verified as local, exit 0 (review 2026-10-02). So the
    # planner hands this driver the workspace and the frame is read here,
    # immediately before the export, by the rule the TUI re-resolves with.
    if args.relabel_reason is not None and not args.relabel_to:
        parser.error('--relabel-reason is the reason for --relabel-to; '
                     'without --relabel-to nothing is relabelled')
    if args.frame_from_workspace:
        if args.crs or args.flight_log or args.local_frame:
            parser.error('--frame-from-workspace reads --crs, --flight-log '
                         'and --local-frame from the workspace; pass it '
                         'alone, or those flags instead of it')
        # A relabel is an owner decision for ONE dive, made on evidence
        # (FINDINGS 2026-10-02): the frame it runs in is named on the
        # command line, never read from whatever a workspace holds.
        if args.relabel_to:
            parser.error('--relabel-to is an explicit owner decision for one '
                         'dive; name its --flight-log (and --crs, to have it '
                         'checked) instead of --frame-from-workspace')
        flags = workspace_frame_args(args.frame_from_workspace)
        logger.info('frame read from the workspace %s at launch: %s',
                    _ascii(args.frame_from_workspace), _ascii(' '.join(flags)))
        args.local_frame = flags == ['--local-frame']
        if not args.local_frame:
            args.crs, args.flight_log = flags[1], flags[3]

    # Fail fast, before an instance boots: the .bat checks these too, but
    # by then a RealityScan session is already the cost of the message.
    if not os.path.isfile(args.project):
        logger.error('assembly project not found: %r - has the '
                     'merge/model stage produced one?', args.project)
        return 1
    if not os.path.isfile(args.names):
        logger.error('component name list not found: %r', args.names)
        return 1
    # An EMPTY (or whitespace-only) list makes the .bat's `for /f` loop run
    # ZERO iterations, -quit, and exit 0: a no-op that reports success and
    # produces no deliverables at all (audit 2026-08-07).
    try:
        names = read_component_names(args.names)
    except OSError as exc:
        logger.error('cannot read component name list %r: %s', args.names, exc)
        return 1
    if not names:
        logger.error('component name list %r names NOTHING - the export '
                     'workflow would boot RealityScan, export zero '
                     'components and exit 0. Populate it from the merge '
                     "report's final_components first.", args.names)
        return 1

    # The frame, BEFORE the gate and the boot. H2077 (a 53N cruise)
    # exported as "epsg:32757 - UTM zone 57S", the stale FlightLogParams
    # placeholder (2026-08-14), because nothing here ever set the CRS and
    # the export only warned; NA165 H2060 went out labelled 55N for a 2S
    # dive. A georeferenced export with no CRS is now refused, naming both
    # remedies. Merge 2026-09-03: one variable, RS_PROJECT_CRS, which
    # ExportDeliverables.bat pins as project AND output CRS.
    # Remedy (A) (owner decision 2026-10-03): with --relabel-to the frame is
    # the twin of the dive's zone, and the relabel is checked here, before
    # anything boots, like the frame itself.
    relabel = None
    try:
        if args.relabel_to:
            frame, relabel = resolve_relabel(
                args.relabel_to, crs=args.crs, flight_log=args.flight_log,
                local_frame=args.local_frame, reason=args.relabel_reason)
        else:
            frame = resolve_frame(crs=args.crs, flight_log=args.flight_log,
                                  local_frame=args.local_frame,
                                  what='ExportDeliverables')
        keep_project = resolve_keep_project(args.keep_project)
        mesh_suffix = (None if args.mesh_suffix is None
                       else check_mesh_suffix(args.mesh_suffix))
    except FrameError as exc:
        logger.error('%s\nExportDeliverables.bat was NOT started.',
                     _ascii(exc))
        return 1
    # The relabel tool must load NOW, and say it could run here: found
    # missing - or without numpy, pyproj or RealityScan's epsg.xml labels -
    # after the export, it would leave hours of deliverables labelled with
    # the twin.
    if relabel is not None:
        try:
            tool = relabel_tool()
            for needed in ('relabel_directory', 'preflight'):
                if not callable(getattr(tool, needed, None)):
                    raise ImportError(f'{RELABEL_MODULE} has no {needed}()')
            problems = list(tool.preflight(relabel.from_crs,
                                           relabel.to_crs))
        except Exception as exc:  # noqa: BLE001 - any failure: not started
            logger.error(
                '--relabel-to needs %s, and it cannot be loaded (%s: %s): '
                'nothing could relabel this export, and an export left '
                'labelled %s is not a deliverable. Restore '
                'modules/hemisphere_relabel.py from the repository, then '
                're-run.\nExportDeliverables.bat was NOT started.',
                RELABEL_MODULE, type(exc).__name__, _ascii(exc),
                relabel.from_crs)
            return 1
        if problems:
            logger.error(
                'the relabel %s -> %s could not run on this machine: %s. An '
                'export it cannot relabel would stay labelled %s and is not '
                'a deliverable; fix that first, then re-run.\n'
                'ExportDeliverables.bat was NOT started.',
                relabel.from_crs, relabel.to_crs,
                _ascii(' | '.join(str(p) for p in problems)),
                relabel.from_crs)
            return 1
    # Into empty folders only, said before the gate and the boot: what is
    # already there would be verified as this run's export (and the .bat
    # refuses it too, for a hand run).
    earlier = existing_exports(args.exports, names)
    if earlier:
        logger.error(
            '%s already holds %d file(s) in the format folders of this run: '
            '%s. The census and the export oracle take every file there as '
            "this run's, so an earlier export left in place is judged as "
            'this one - and either fails the run with a remedy that cannot '
            'help or goes out with it. Deliverables are never overwritten: '
            'move those folders aside (or pass an empty --exports), then '
            're-run.\nExportDeliverables.bat was NOT started.',
            _ascii(args.exports), len(earlier),
            _ascii(', '.join(earlier[:8])
                   + (' ...' if len(earlier) > 8 else '')))
        return 1
    # Before the gate as well as the boot: the launcher gates again with
    # the environment the workflow script will see, and this one must see
    # the same.
    apply_frame(frame)
    apply_relabel(relabel, flight_log=frame.flight_log)
    apply_keep_project(keep_project)
    apply_mesh_suffix(mesh_suffix)
    logger.info('%s', frame.describe())
    if frame.local and frame.crs:
        logger.info('local frame with %s pinned as the project and output '
                    'coordinate system (a label only: type 0 vertices are '
                    'not in it)', frame.crs)
    if relabel is not None:
        logger.info('%s', _ascii(relabel.describe()))
    if keep_project:
        logger.info('PROJECT KEPT: no residual "Model N" sweep and no -save; '
                    'the export does not modify %s (the CRS pins happen in '
                    'memory only).', _ascii(args.project))
    else:
        logger.info('the residual "Model N" models are swept and the project '
                    'SAVED before the export (--keep-project leaves it '
                    'untouched).')
    logger.info('mesh exported as OBJ and FBX: <component>_%s%s',
                mesh_suffix or DEFAULT_MESH_SUFFIX,
                '' if mesh_suffix else ' (the default; --mesh-suffix names '
                'another)')
    logger.info('exporting %d component(s): %s', len(names), ', '.join(names))

    # Preflight HERE: the arguments are known good, and nothing has been
    # prompted for or booted yet. This is the stage the gate was built
    # for - every NA167 deliverable went out in LOCAL coordinates
    # (2026-10-01) because the export presets said so and nothing had
    # ever read them; RealityScan exported exactly that and exited 0. The
    # scope is the presets ExportDeliverables.bat reads;
    # run_batch_script gates the same scope again, from the memo. A
    # refusal is PreflightError; main() turns it into the report and the
    # gate's exit code.
    rs_preflight.gate('ExportDeliverables.bat', mode='boot', logger=logger)

    # Prompt-with-default on a TTY, silent stored/fallback when unattended
    # (SettingsStore.ask); values already in the environment are never
    # prompted for or demoted (same pattern as run_models.py).
    settings = SettingsStore()
    if not os.environ.get('RS_INSTANCE'):
        settings.ask('realityscan', 'instance_name', None, 'RS1')
    if not os.environ.get('RS_CACHE_DIR'):
        settings.ask('realityscan', 'cache_dir', None, '')

    log_dir = args.log_dir
    if log_dir is None:
        log_dir = os.path.join(
            os.path.dirname(os.path.abspath(args.exports)) or '.', 'logs')
    # The relabel record's "when" is read in this CLI as each export
    # returns - modules.hemisphere_relabel never reads the clock itself.
    # An out-of-memory crash goes through the owner's recovery policy of
    # 2026-10-07 (export_with_oom_policy); anything else is judged as ever.
    return export_with_oom_policy(
        project=args.project, exports_dir=args.exports,
        names_file=args.names, names=names, frame=frame, relabel=relabel,
        log_dir=log_dir, logger=logger, settings=settings,
        oom_retry=not args.no_oom_retry, oom_chunk=args.oom_chunk,
        argv=sys.argv[1:])


def judge_export(result, exports_dir: str, names: list[str],
                 frame: ExportFrame, logger: logging.Logger,
                 relabel: Relabel | None = None,
                 when: str | None = None) -> int:
    """The verdict on a finished ExportDeliverables.bat run: 0 only when
    the workflow exported, every expected folder holds a file, and the
    export oracle passed every one of them.

    With ``relabel`` (remedy (A)), ``frame`` is the twin the export was
    pinned to. Every folder is first relabelled through
    modules.hemisphere_relabel (a no-op where the script's tail already did
    it), and then verified under the REAL CRS with the nav envelope. A
    refusal fails the run before the oracle; the files and the records stay.
    """
    # 6 and 7 are exit codes of a workflow that EXPORTED: its tail oracle
    # blocked, or could not run. Either way the files are on disk and are
    # judged here like a clean exit's.
    exported = result.success or (
        result.return_code in EXPORTED_EXIT_CODES and not result.errors)
    if not exported:
        logger.error('export deliverables FAILED (exit %s, %s). Log: %s',
                     result.return_code, result.errors or '<no error detail>',
                     result.log_path)
        return 1
    missing = missing_exports(exports_dir, names)
    if missing:
        logger.error(
            'export workflow returned success but %d of %d expected '
            'deliverable folder(s) hold no file: %s. RealityScan reports '
            'success for do-nothing exports (a selection-driven export '
            'under -silent can export NOTHING), so the exit code alone '
            'proves nothing. Log: %s',
            len(missing), len(names) * len(expected_kinds()),
            ', '.join(missing[:12]) + (' ...' if len(missing) > 12 else ''),
            result.log_path)
        return 1
    if result.return_code == EXIT_EXPORT_UNVERIFIED:
        logger.warning('ExportDeliverables.bat exported and could not %s '
                       '(no interpreter at its tail - RS_PREFLIGHT=off '
                       'looks for none); %s here instead.',
                       'relabel or verify' if relabel else 'verify',
                       'relabelling and verifying' if relabel
                       else 'verifying')

    verify_frame = frame
    if relabel is not None:
        # BEFORE the oracle (owner decision 2026-10-03): under the real CRS
        # an unrelabelled folder reads 10,000,000 m off (FINDINGS 2026-10-02).
        relabelled = relabel_deliverables(
            exports_dir, names, relabel, nav_envelope=frame.nav_envelope,
            dive_crs=frame.log_crs, when=when, logger=logger)
        refused = [f"{v['component']}/{v['kind']}" for v in relabelled
                   if not v['ok']]
        if refused:
            logger.error(
                'NOT A DELIVERABLE: the relabel REFUSED %d of %d format '
                'folder(s): %s. Each reason is logged above. Those files are '
                'labelled %s - the twin they were exported in, where the '
                'survey reads as the wrong hemisphere - not %s, and nothing '
                'there may be published. The files and every '
                'hemisphere_relabel.json record are left in %s for '
                'inspection; a folder that was relabelled is restored with  '
                'python -m %s <folder> --undo. The export oracle was not '
                'run. Log: %s',
                len(refused), len(relabelled),
                ', '.join(refused[:12]) + (' ...' if len(refused) > 12
                                           else ''),
                relabel.from_crs, relabel.to_crs, _ascii(exports_dir),
                RELABEL_MODULE, result.log_path)
            return 1
        moved = [f"{v['component']}/{v['kind']}" for v in relabelled
                 if v['changed']]
        if result.return_code == 0 and moved:
            # Exit 0 says the script's tail relabelled every folder; this
            # one then has nothing left to change. Not fatal - the files
            # are relabelled now and verified below - but worth knowing.
            logger.warning(
                'ExportDeliverables.bat exited 0 with %s set, yet the relabel '
                'changed files here in %s: its tail did not relabel them (an '
                'older copy of the script, or the variable did not reach '
                'it). Relabelled here; verifying.', RELABEL_TO_ENV,
                ', '.join(moved[:12]) + (' ...' if len(moved) > 12 else ''))
        verify_frame = relabel.verify_frame(frame)

    verdicts = verify_deliverables(exports_dir, names, verify_frame,
                                   logger=logger)
    blocked = [f"{v['component']}/{v['kind']}" for v in verdicts
               if not v['ok']]
    if blocked:
        logger.error(
            'NOT A DELIVERABLE: the export oracle BLOCKED %d of %d format '
            'folder(s): %s. Each reason is logged above with what to do '
            'next. The files are left in %s for inspection; nothing there '
            'may be published until it is re-exported and verified. Log: %s',
            len(blocked), len(verdicts),
            ', '.join(blocked[:12]) + (' ...' if len(blocked) > 12 else ''),
            exports_dir, result.log_path)
        return 1
    if result.return_code == EXIT_EXPORT_BLOCKED:
        # The tail oracle ran with the same preset and CRS, and either
        # without the flight log this one has or - under a relabel - with
        # the same one (RS_EXPORT_FLIGHT_LOG): it cannot be stricter.
        # Disagreement means the two did not see the same inputs - fail
        # closed and say so. Under a relabel the 6 may be the tail's
        # relabel refusing.
        logger.error(
            'ExportDeliverables.bat exited %d - its own %s refused a folder '
            '- yet every folder %s here. The two did not judge the same '
            'files or the same CRS (%s): read the workflow log\'s [BLOCK] '
            '/ REFUSED lines before using anything. Log: %s',
            EXIT_EXPORT_BLOCKED,
            'relabel or export oracle' if relabel else 'export oracle',
            'relabels and verifies' if relabel else 'verifies',
            verify_frame.crs, result.log_path)
        return 1
    logger.info('export deliverables succeeded in %.1f min. %d component(s) '
                'exported to %s and verified (%d format folder(s)). %s Log: '
                '%s', result.duration_seconds / 60, len(names), exports_dir,
                len(verdicts),
                relabel.summary() if relabel else frame.describe(),
                result.log_path)
    return 0


# ---------------------------------------------------------------------------
# Out-of-memory crash recovery (owner decision 2026-10-07): "on crashes three
# things must happen: clear cache before opening, brief touch to ensure
# progress before crash, retry once with guard. If it OOM's again, fail
# loudly." The module docstring and OOM_EPILOG say what the operator sees.
# ---------------------------------------------------------------------------

# Dedicated exit codes, beyond 1 (failed) and the gate's 2/3/4.
EXIT_OOM_NO_PROGRESS = 8
EXIT_OOM_TWICE = 9
DEFAULT_OOM_CHUNK = 16
RECOVERY_RECORD = 'export_recovery.json'
# What RealityScan reports for E_OUTOFMEMORY: "process 8 finished with
# result code 2147942414" (NA167, FINDINGS 2026-10-06 [NA167]).
_OOM_TEXT = re.compile(r'2147942414|0x8007000e|e_outofmemory|out of memory',
                       re.IGNORECASE)
# The trace says the commit charge reached the system commit limit: on
# NA167 commit_used read 502.60 of commit_total 502.64 GB in the last row.
OOM_COMMIT_FRACTION = 0.95
OOM_TRACE_SAMPLES = 3

OOM_EPILOG = f"""\
WHEN REALITYSCAN RUNS OUT OF MEMORY (owner decision 2026-10-07)
  A long export grows RealityScan's memory until Windows refuses it
  (result code 2147942414 / 0x8007000E, "out of memory"; NA167 died at
  component 49 of 61). The driver recognises that from the error, or from
  the resources trace showing the commit charge at 95 % of the limit, and:
   1. counts what is on disk: complete components (every format folder
      written, with its sidecars), partial ones, untouched ones;
   2. if NOT ONE component was finished before the crash, it stops at once
      ("EXPORT FAILED - out of memory, no progress", exit {EXIT_OOM_NO_PROGRESS}):
      a retry would crash the same way;
   3. moves each partial component aside to
      <exports>/_partial_<component>_<date_time>/ (never deleted);
   4. makes sure the instance is gone and empties its cache folder
      (RS_CACHE_DIR; if no cache folder is known it says so loudly and goes
      on);
   5. retries ONCE, over what is left, as several short exports: the
      instance is restarted, and the cache emptied, every --oom-chunk
      components (default {DEFAULT_OOM_CHUNK}; the first chunk is no bigger than what
      the crashed run managed);
   6. relabels (under --relabel-to) and verifies the components the crashed
      run finished - its own tail never ran on them.
  Every step is in the log and in <exports>/{RECOVERY_RECORD}.
  If the retry runs out of memory AGAIN: "EXPORT FAILED - out of memory
  twice", exit {EXIT_OOM_TWICE}. Nothing more is tried. The message lists what is
  complete and relabelled, what was moved aside, and the exact command that
  exports the rest; free memory (close other programs, or lower
  --oom-chunk) and run that command.
  --no-oom-retry turns all of this off: a crash fails the run as before.
"""


def exported_ok(result) -> bool:
    """Whether a workflow EXPORTED (judge_export's own test): success, or
    one of the tail codes 6/7 with no error marker."""
    return bool(result.success or (
        result.return_code in EXPORTED_EXIT_CODES and not result.errors))


def resource_trace_for(result) -> str | None:
    """The resources trace run_batch_script wrote beside the workflow log:
    output_<stamp>.txt -> resources_ExportDeliverables_<stamp>.csv."""
    log = getattr(result, 'log_path', None)
    if not log:
        return None
    match = re.fullmatch(r'output_(.+)\.txt', os.path.basename(str(log)))
    if not match:
        return None
    path = os.path.join(os.path.dirname(str(log)),
                        f'resources_ExportDeliverables_{match.group(1)}.csv')
    return path if os.path.isfile(path) else None


def commit_tail(trace: str | None, samples: int = OOM_TRACE_SAMPLES
                ) -> list[tuple[float, float]]:
    """(commit_used_gb, commit_total_gb) of the trace's last rows."""
    if not trace:
        return []
    import csv
    rows = []
    try:
        with open(trace, encoding='utf-8', errors='replace', newline='') as fh:
            for row in csv.DictReader(fh):
                try:
                    rows.append((float(row['commit_used_gb']),
                                 float(row['commit_total_gb'])))
                except (KeyError, TypeError, ValueError):
                    continue
    except OSError:
        return []
    return rows[-samples:]


def _log_tail(path: str | None, lines: int = 200) -> str:
    if not path or not os.path.isfile(str(path)):
        return ''
    try:
        with open(path, encoding='utf-8', errors='replace') as fh:
            return ''.join(fh.readlines()[-lines:])
    except OSError:
        return ''


def classify_failure(result) -> dict:
    """{'oom': bool, 'why': str, 'trace': path|None, 'commit': [[used,
    total], ...]} for a FAILED ExportDeliverables.bat run. Out of memory
    when the error marker or the workflow log's tail names it, or when one
    of the trace's last samples has the commit charge at
    OOM_COMMIT_FRACTION of the limit."""
    trace = resource_trace_for(result)
    commit = commit_tail(trace)
    out = {'oom': False, 'why': '', 'trace': trace,
           'commit': [[round(u, 2), round(t, 2)] for u, t in commit]}
    for source, text in (('error', result.errors or ''),
                         ('workflow log', _log_tail(result.log_path))):
        match = _OOM_TEXT.search(text)
        if match:
            out.update(oom=True, why=f'the {source} names "{match.group(0)}"')
            return out
    for used, total in reversed(commit):
        if total > 0 and used >= OOM_COMMIT_FRACTION * total:
            out.update(oom=True, why=(
                f'the resources trace shows commit {used:.2f} of '
                f'{total:.2f} GB ({100 * used / total:.0f} %)'))
            return out
    return out


def _commit_text(cls: dict) -> str:
    if not cls.get('commit'):
        return 'no resources trace samples'
    used, total = cls['commit'][-1]
    return (f'last trace sample: commit {used:.2f} of {total:.2f} GB '
            f'(trace {cls.get("trace")})')


def _component_complete(exports_dir: str, name: str) -> bool:
    for kind in expected_kinds():
        folder = os.path.join(exports_dir, name, kind)
        try:
            files = [f for f in os.listdir(folder)
                     if os.path.isfile(os.path.join(folder, f))]
        except OSError:
            return False
        if not any(os.path.getsize(os.path.join(folder, f)) > 0
                   for f in files):
            return False
        if not any(os.path.splitext(f)[1].lower()
                   in export_oracle.SIDECAR_EXTENSIONS for f in files):
            return False
    return True


def component_census(exports_dir: str, names: list[str]) -> dict:
    """{'complete', 'partial', 'untouched'}, each in list order. Complete:
    every expected kind folder holds a non-empty file and a sidecar
    (missing_exports' test plus the .rsInfo RealityScan writes after the
    model). Partial: anything of the component on disk short of that."""
    out = {'complete': [], 'partial': [], 'untouched': []}
    for name in names:
        if _component_complete(exports_dir, name):
            out['complete'].append(name)
        elif any(os.path.isdir(os.path.join(exports_dir, name, kind))
                 for kind in EXPORT_KINDS):
            out['partial'].append(name)
        else:
            out['untouched'].append(name)
    return out


def move_partial(exports_dir: str, name: str, stamp: str,
                 logger: logging.Logger) -> dict:
    """<exports>/<name> -> <exports>/_partial_<name>_<stamp>/<name>. Never
    deleted; refused when the target exists. The component folder moves
    WHOLE, one level down, so nothing that enumerates <exports>/*/obj
    (publish_batch) mistakes the aside folder for a component."""
    source = os.path.join(exports_dir, name)
    target_dir = os.path.join(exports_dir, f'_partial_{name}_{stamp}')
    out = {'component': name, 'from': source, 'to': target_dir, 'ok': False,
           'files': 0, 'message': ''}
    if os.path.exists(target_dir):
        out['message'] = (f'REFUSED: {target_dir} already exists; the '
                          f'partial {name} was left in place')
        logger.error('%s', _ascii(out['message']))
        return out
    out['files'] = sum(len(files) for _, _, files in os.walk(source))
    try:
        os.makedirs(target_dir)
        import shutil
        shutil.move(source, os.path.join(target_dir, name))
    except OSError as exc:
        out['message'] = f'REFUSED: could not move {source}: {exc}'
        logger.error('%s', _ascii(out['message']))
        return out
    out.update(ok=True, message=f'moved aside ({out["files"]} file(s))')
    logger.warning('partial component %s (%d file(s)) moved aside to %s - '
                   'never deleted', name, out['files'], _ascii(target_dir))
    return out


def _dir_bytes(path: str) -> tuple[int, int]:
    total = count = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
                count += 1
            except OSError:
                pass
    return total, count


def _inside(child: str, parent: str) -> bool:
    child, parent = os.path.normcase(child), os.path.normcase(parent)
    try:
        return os.path.commonpath([child, parent]) == parent
    except ValueError:
        return False


def clear_instance_cache(cache_dir: str | None, *, protected=(),
                         logger: logging.Logger) -> dict:
    """Remove the CONTENTS of the instance's cache folder (never the folder,
    never anything outside it), with no RealityScan of the instance alive
    (the caller proves that first). Cold reset of a cache nothing holds:
    FINDINGS 2026-09-01 [NA165] - Epic's "do not delete cache files" is
    about a cache IN USE, and -clearCache leaves the numbered slots.

    Refused, loudly and without touching anything, when no folder is known
    (RealityScan then caches wherever the last instance set, FINDINGS
    2026-09-03), when it is not a folder, a drive root or the home folder,
    or when it holds the project, the exports, the logs or this checkout
    (``protected``). Returns {'dir', 'cleared', 'bytes_freed', 'files',
    'errors', 'message'}."""
    out = {'dir': cache_dir, 'cleared': False, 'bytes_freed': 0, 'files': 0,
           'errors': [], 'message': ''}
    if not cache_dir:
        out['message'] = ('THE CACHE COULD NOT BE CLEARED: no cache folder '
                          'is known (RS_CACHE_DIR unset, realityscan.'
                          'cache_dir empty) - RealityScan caches wherever '
                          'the last instance set. Retrying anyway.')
        logger.error('%s', out['message'])
        return out
    path = os.path.abspath(cache_dir)
    reason = ''
    if not os.path.isdir(path):
        reason = 'it is not a folder'
    elif os.path.dirname(path) == path:
        reason = 'it is a drive root'
    elif os.path.normcase(path) == os.path.normcase(
            os.path.abspath(os.path.expanduser('~'))):
        reason = 'it is the home folder'
    else:
        for keep in protected:
            if keep and _inside(os.path.abspath(keep), path):
                reason = f'it holds {keep}'
                break
    if reason:
        out['message'] = (f'THE CACHE COULD NOT BE CLEARED: {path} - '
                          f'{reason}. Nothing was removed. Retrying anyway.')
        logger.error('%s', _ascii(out['message']))
        return out
    import shutil
    before, count = _dir_bytes(path)
    for entry in os.listdir(path):
        full = os.path.join(path, entry)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full)
            else:
                os.remove(full)
        except OSError as exc:
            out['errors'].append(f'{entry}: {exc}')
    after, left = _dir_bytes(path)
    out.update(cleared=not out['errors'], bytes_freed=before - after,
               files=count - left)
    out['message'] = (f'cache {path} cleared: {before - after} bytes '
                      f'({(before - after) / 1024 ** 3:.2f} GB) in '
                      f'{count - left} file(s) freed')
    if out['errors']:
        out['message'] += (f'; {len(out["errors"])} entr(y/ies) could not be '
                           f'removed: {"; ".join(out["errors"][:5])}')
        logger.error('%s', _ascii(out['message']))
    else:
        logger.info('%s', _ascii(out['message']))
    return out


def ensure_instance_down(settings, logger: logging.Logger) -> bool:
    """No RealityScan of THIS run's instance is alive: RealityScanCLI's
    -getStatus, then its verified -quit (the run's own instance name -
    never another's, mandate 5)."""
    cli = RealityScanCLI(logger, settings)
    try:
        if not cli.is_instance_running():
            logger.info('instance %s is not running', cli.instance_name)
            return True
    except FileNotFoundError as exc:
        logger.warning('RealityScan.exe not found (%s): nothing of this run '
                       'can be alive', exc)
        return True
    logger.warning('instance %s is still alive after the crash; asking it '
                   'to quit and verifying', cli.instance_name)
    return bool(cli.shutdown_instance())


def plan_chunks(remaining: list[str], first: int, size: int
                ) -> list[list[str]]:
    """``remaining`` in order: a first chunk of ``first`` (at least 1, at
    most ``size``), then chunks of ``size``."""
    size = max(1, int(size))
    first = max(1, min(int(first), size))
    chunks = [remaining[:first]] if remaining else []
    rest = remaining[first:]
    chunks += [rest[i:i + size] for i in range(0, len(rest), size)]
    return chunks


def _quote(arg: str) -> str:
    return f'"{arg}"' if (not arg or set(arg) & set(' \t&()^|<>;,=')) else arg


def resume_command(argv: list[str], names_file: str) -> str:
    """The operator's command: this driver, the same arguments, --names
    replaced by ``names_file``."""
    args, skip = [], False
    for arg in argv:
        if skip:
            skip = False
            continue
        if arg == '--names':
            skip = True
            continue
        if arg.startswith('--names='):
            continue
        args.append(arg)
    args += ['--names', names_file]
    return ' '.join(['py -3.13', _quote(os.path.abspath(__file__))]
                    + [_quote(a) for a in args])


class RecoveryRecord:
    """<exports>/export_recovery.json: one entry per recovering run under
    'runs', appended (an earlier run's entry is never overwritten), written
    after every step so a crash of the driver itself leaves the state."""

    def __init__(self, exports_dir: str, entry: dict,
                 logger: logging.Logger):
        self.path = os.path.join(exports_dir, RECOVERY_RECORD)
        self.entry = entry
        self.logger = logger
        self.runs = []
        if os.path.isfile(self.path):
            import json
            try:
                with open(self.path, encoding='utf-8') as fh:
                    self.runs = list(json.load(fh).get('runs') or [])
            except (OSError, ValueError, AttributeError) as exc:
                stamp = time.strftime('%Y%m%d_%H%M%S')
                self.path = os.path.join(
                    exports_dir, f'export_recovery_{stamp}.json')
                logger.warning('%s is unreadable (%s); this run is recorded '
                               'in %s', RECOVERY_RECORD, exc, self.path)
        self.runs.append(entry)

    def save(self) -> None:
        import json
        tmp = self.path + '.tmp'
        try:
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump({'runs': self.runs}, fh, indent=2)
            os.replace(tmp, self.path)
        except OSError as exc:
            self.logger.error('the recovery record %s could not be written: '
                              '%s', _ascii(self.path), exc)


def finish_untailed(exports_dir: str, names: list[str], frame: ExportFrame,
                    relabel: Relabel | None, logger: logging.Logger,
                    when: str | None = None) -> dict:
    """The components a crashed run FINISHED: its tail - relabel and
    oracle - never ran on them. Under a relabel, every format folder goes
    through modules.hemisphere_relabel exactly as the .bat's :relabel_folder
    and the NA167 resume did (a folder that already holds
    hemisphere_relabel.json is skipped); then the export oracle verifies
    every folder that was not refused. Refusals and blocks are collected,
    never a stop."""
    out = {'components': list(names), 'relabelled': [], 'skipped': [],
           'refused': [], 'verified': [], 'blocked': []}
    if not names:
        return out
    refused = set()
    if relabel is not None:
        for name in names:
            for kind in expected_kinds():
                folder = os.path.join(exports_dir, name, kind)
                tag = f'{name}/{kind}'
                if os.path.isfile(os.path.join(folder,
                                               'hemisphere_relabel.json')):
                    logger.info('%s: already relabelled (record present), '
                                'skipped', tag)
                    out['skipped'].append(tag)
                    continue
                verdict = relabel_folder(
                    folder, relabel, nav_envelope=frame.nav_envelope,
                    dive_crs=frame.log_crs, when=when, logger=logger)
                if verdict['ok']:
                    out['relabelled'].append(tag)
                else:
                    out['refused'].append({'folder': tag,
                                           'message': verdict['message']})
                    refused.add(tag)
    verify_frame = relabel.verify_frame(frame) if relabel else frame
    presets = deliverable_presets(verify_frame.local)
    for name in names:
        for kind in expected_kinds():
            tag = f'{name}/{kind}'
            if tag in refused:
                continue
            preset, cs_type = presets[kind]
            verdict = verify_folder(os.path.join(exports_dir, name, kind),
                                    preset, frame=verify_frame,
                                    expect_type=cs_type, logger=logger)
            if verdict['ok']:
                out['verified'].append(tag)
            else:
                out['blocked'].append({'folder': tag,
                                       'blocks': verdict['blocks']})
    return out


def _relabelled(exports_dir: str, name: str) -> bool:
    return all(os.path.isfile(os.path.join(exports_dir, name, kind,
                                           'hemisphere_relabel.json'))
               for kind in expected_kinds())


def export_with_oom_policy(*, project: str, exports_dir: str,
                           names_file: str, names: list[str],
                           frame: ExportFrame, relabel: Relabel | None,
                           log_dir: str, logger: logging.Logger, settings,
                           oom_retry: bool = True,
                           oom_chunk: int = DEFAULT_OOM_CHUNK,
                           argv: list[str] | None = None) -> int:
    """One ExportDeliverables.bat run over every name; on an out-of-memory
    crash, the owner's policy of 2026-10-07 (OOM_EPILOG). Anything else -
    success, a non-OOM failure, or --no-oom-retry - is judge_export's
    verdict, as before."""
    def now():
        return time.strftime('%Y-%m-%d %H:%M:%S %z')

    before = component_census(exports_dir, names)
    result = run_export(project, exports_dir, names_file, log_dir=log_dir,
                        logger=logger, settings=settings)
    if exported_ok(result):
        return judge_export(result, exports_dir, names, frame, logger,
                            relabel=relabel, when=now())
    cls = classify_failure(result)
    if not cls['oom']:
        return judge_export(result, exports_dir, names, frame, logger,
                            relabel=relabel, when=now())
    if not oom_retry:
        logger.error('the export ran OUT OF MEMORY (%s); --no-oom-retry: no '
                     'recovery attempted.', cls['why'])
        return judge_export(result, exports_dir, names, frame, logger,
                            relabel=relabel, when=now())
    return _recover(result, cls, before, project=project,
                    exports_dir=exports_dir, names_file=names_file,
                    names=names, frame=frame, relabel=relabel,
                    log_dir=log_dir, logger=logger, settings=settings,
                    oom_chunk=oom_chunk, argv=argv or sys.argv[1:], now=now)


def _recover(result, cls, before, *, project, exports_dir, names_file,
             names, frame, relabel, log_dir, logger, settings, oom_chunk,
             argv, now) -> int:
    stamp = time.strftime('%Y%m%d_%H%M%S')
    work = os.path.join(log_dir, f'export_recovery_{stamp}')
    os.makedirs(work, exist_ok=True)
    entry = {'started': now(), 'policy': 'owner decision 2026-10-07',
             'names_file': os.path.abspath(names_file), 'names': list(names),
             'oom_chunk': oom_chunk, 'attempts': [], 'moves': [],
             'cache_clears': [], 'chunks': [], 'untailed': None,
             'outcome': None, 'exit_code': None}
    record = RecoveryRecord(exports_dir, entry, logger)
    census = component_census(exports_dir, names)
    progress = [n for n in census['complete'] if n not in before['complete']]
    died_on = next((n for n in names if n not in census['complete']), None)
    entry['attempts'].append({
        'attempt': 1, 'names': list(names), 'return_code': result.return_code,
        'errors': result.errors, 'log': result.log_path,
        'classification': cls, 'census_before': before, 'census': census,
        'progress': progress, 'died_on': died_on})
    logger.error(
        'OUT OF MEMORY: ExportDeliverables.bat failed on %s (%s; %s). '
        'Census: %d complete, %d partial, %d untouched; %d component(s) '
        'finished in this attempt. Recovery policy (owner decision '
        '2026-10-07) - record %s', died_on, cls['why'], _commit_text(cls),
        len(census['complete']), len(census['partial']),
        len(census['untouched']), len(progress), _ascii(record.path))
    record.save()

    moved = []
    for name in census['partial']:
        move = move_partial(exports_dir, name, stamp, logger)
        entry['moves'].append(move)
        record.save()
        if not move['ok']:
            return _finish(record, entry, 1, logger, (
                f'EXPORT FAILED - out of memory, and the partial component '
                f'{name} could not be moved aside: {move["message"]}. '
                'Nothing was retried. Move it aside by hand, then re-run '
                'over the remaining names.'))
        moved.append(name)

    if not progress:
        return _finish(record, entry, EXIT_OOM_NO_PROGRESS, logger, (
            f'EXPORT FAILED - out of memory, no progress. RealityScan ran '
            f'out of memory on {died_on} ({cls["why"]}; {_commit_text(cls)}) '
            'before a single component was finished, so a retry would crash '
            'the same way - nothing was retried. '
            + (f'Partial component(s) moved aside: {", ".join(moved)}. '
               if moved else '')
            + 'Free memory (close other programs; check the commit limit, '
            'i.e. RAM plus page file) and re-run.'))

    remaining = [n for n in names if n not in census['complete']]
    chunks = plan_chunks(remaining, len(progress), oom_chunk)
    untailed = list(progress)
    logger.warning('RETRY (once): %d component(s) remain, in %d chunk(s) of '
                   'at most %d (first %d) - the instance is restarted and '
                   'its cache emptied before each', len(remaining),
                   len(chunks), oom_chunk, len(chunks[0]) if chunks else 0)
    failed_chunks = []
    cache_dir = realityscan_env(settings).get('RS_CACHE_DIR')
    protected = (exports_dir, os.path.dirname(os.path.abspath(project)),
                 log_dir, REPO)
    for index, chunk in enumerate(chunks, 1):
        chunk_entry = {'chunk': index, 'names': chunk, 'names_file': None,
                       'return_code': None, 'verdict': None}
        entry['chunks'].append(chunk_entry)
        if not ensure_instance_down(settings, logger):
            record.save()
            return _finish(record, entry, 1, logger, (
                f'EXPORT FAILED - out of memory, and the instance did not '
                f'shut down before retry chunk {index}: refusing to clear '
                'its cache or boot another. Close it (check it is this '
                'run\'s instance), then re-run over the remaining names.'),
                remaining=remaining, work=work, argv=argv, untailed=untailed,
                exports_dir=exports_dir, frame=frame, relabel=relabel,
                now=now)
        clear = clear_instance_cache(cache_dir, protected=protected,
                                     logger=logger)
        clear['chunk'] = index
        entry['cache_clears'].append(clear)
        chunk_file = os.path.join(work, f'chunk_{index:02d}.names')
        with open(chunk_file, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('\n'.join(chunk) + '\n')
        chunk_entry['names_file'] = chunk_file
        record.save()
        logger.warning('RETRY chunk %d/%d: %d component(s): %s', index,
                       len(chunks), len(chunk), ', '.join(chunk))
        chunk_before = component_census(exports_dir, chunk)
        res = run_export(project, exports_dir, chunk_file, log_dir=log_dir,
                         logger=logger, settings=settings)
        chunk_entry.update(return_code=res.return_code, errors=res.errors,
                           log=res.log_path)
        if exported_ok(res):
            verdict = judge_export(res, exports_dir, chunk, frame, logger,
                                   relabel=relabel, when=now())
            chunk_entry['verdict'] = verdict
            if verdict != 0:
                failed_chunks.append(index)
            done = set(chunk)
            remaining = [n for n in remaining if n not in done]
            record.save()
            continue
        # The retry failed.
        ccls = classify_failure(res)
        ccensus = component_census(exports_dir, chunk)
        chunk_entry.update(classification=ccls, census=ccensus)
        cprogress = [n for n in ccensus['complete']
                     if n not in chunk_before['complete']]
        untailed += cprogress
        remaining = [n for n in remaining if n not in cprogress]
        cdied = next((n for n in chunk if n not in ccensus['complete']),
                     None)
        moved_now = []
        for name in ccensus['partial']:
            move = move_partial(exports_dir, name, stamp + f'_c{index:02d}',
                                logger)
            entry['moves'].append(move)
            if move['ok']:
                moved_now.append(name)
        record.save()
        if not ccls['oom']:
            judge_export(res, exports_dir, chunk, frame, logger,
                         relabel=relabel, when=now())
            return _finish(record, entry, 1, logger, (
                f'EXPORT FAILED - retry chunk {index} failed (exit '
                f'{res.return_code}, not out of memory): '
                f'{res.errors or "<no error detail>"}.'),
                remaining=remaining, work=work, argv=argv, untailed=untailed,
                exports_dir=exports_dir, frame=frame, relabel=relabel,
                now=now)
        return _finish(record, entry, EXIT_OOM_TWICE, logger, (
            f'EXPORT FAILED - out of memory twice. The retry ran out of '
            f'memory again on {cdied}, in chunk {index} of {len(chunks)} '
            f'({", ".join(chunk)}): {ccls["why"]}; {_commit_text(ccls)}. '
            'First crash: '
            f'{died_on} ({cls["why"]}; {_commit_text(cls)}). No third '
            'attempt is made.'
            + (f' Partial component(s) moved aside: '
               f'{", ".join(moved + moved_now)}.'
               if (moved + moved_now) else '')),
            remaining=remaining, work=work, argv=argv, untailed=untailed,
            exports_dir=exports_dir, frame=frame, relabel=relabel, now=now)

    fin = finish_untailed(exports_dir, untailed, frame, relabel, logger,
                          when=now())
    entry['untailed'] = fin
    record.save()
    problems = []
    if failed_chunks:
        problems.append(f'retry chunk(s) {failed_chunks} not verified (see '
                        'NOT A DELIVERABLE above)')
    if fin['refused']:
        problems.append(f'relabel REFUSED {len(fin["refused"])} folder(s) of '
                        'the components the crashed run finished: '
                        + ', '.join(r['folder'] for r in fin['refused']))
    if fin['blocked']:
        problems.append(f'export oracle BLOCKED {len(fin["blocked"])} '
                        'folder(s) of the components the crashed run '
                        'finished: '
                        + ', '.join(b['folder'] for b in fin['blocked']))
    if problems:
        return _finish(record, entry, 1, logger, (
            'EXPORT RECOVERED from out of memory, but NOT A DELIVERABLE: '
            + '; '.join(problems) + '. The files and records are kept for '
            'inspection.'))
    return _finish(record, entry, 0, logger, (
        f'export RECOVERED from out of memory: {len(names)} component(s) '
        f'exported ({len(progress)} before the crash on {died_on}, '
        f'{len(names) - len(progress)} in {len(chunks)} retry chunk(s)) and '
        'verified' + (', the crashed run\'s relabelled' if relabel else '')
        + '.'))


def _finish(record, entry, code, logger, message, *, remaining=None,
            work=None, argv=None, untailed=None, exports_dir=None,
            frame=None, relabel=None, now=None) -> int:
    """Close the record; on a failure after progress, finish what IS
    complete (relabel + oracle, pure Python) and print the resume
    command."""
    lines = [message]
    if untailed is not None and exports_dir is not None:
        fin = finish_untailed(exports_dir, untailed, frame, relabel, logger,
                              when=now() if now else None)
        entry['untailed'] = fin
        complete = component_census(exports_dir, entry['names'])['complete']
        done = set(fin['relabelled']) | set(fin['skipped'])
        relabelled = ([n for n in complete
                       if _relabelled(exports_dir, n)
                       or all(f'{n}/{k}' in done for k in expected_kinds())]
                      if relabel else [])
        lines.append(f'COMPLETE ({len(complete)}): {", ".join(complete)}')
        if relabel:
            lines.append(f'RELABELLED {relabel.to_crs} ({len(relabelled)}): '
                         f'{", ".join(relabelled)}')
        if fin['refused'] or fin['blocked']:
            lines.append('REFUSED/BLOCKED: ' + ', '.join(
                [r['folder'] for r in fin['refused']]
                + [b['folder'] for b in fin['blocked']]))
    moved = [m for m in entry['moves'] if m.get('ok')]
    if moved:
        lines.append('PARTIAL, moved aside: ' + ', '.join(
            f'{m["component"]} -> {m["to"]}' for m in moved))
    if remaining:
        resume = os.path.join(work, 'resume.names')
        with open(resume, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('\n'.join(remaining) + '\n')
        command = resume_command(argv or [], resume)
        entry['resume'] = {'names_file': resume, 'names': remaining,
                           'command': command}
        lines.append(f'NOT EXPORTED ({len(remaining)}): '
                     f'{", ".join(remaining)}')
        lines.append(f'TO RESUME BY HAND (after freeing memory):\n    '
                     f'{command}')
    entry.update(outcome=message, exit_code=code, finished=time.strftime(
        '%Y-%m-%d %H:%M:%S %z'))
    record.save()
    lines.append(f'Record: {record.path}')
    bar = '=' * 72
    text = _ascii('\n'.join(lines))
    if code == 0:
        logger.info('%s', text)
    else:
        logger.error('\n%s\n%s\n%s', bar, text, bar)
    return code


def main() -> int:
    """drive(), with a refused preflight turned into an exit code.

    The gate refuses in two places: in drive(), once the arguments are
    known good, and inside run_batch_script before the boot. Either way
    RealityScan was not started and nothing was exported. A refusal is an
    answer, not a crash: the reason and the report are logged whole and
    the GATE's exit code is returned (2 blocked, 3 RealityScan absent,
    4 asked wrongly) - never a traceback, never the 1 that means "the
    export ran and failed", and never 0 whatever the exception carries.
    """
    try:
        return drive()
    except rs_preflight.PreflightError as exc:
        logging.getLogger('export_deliverables').error(
            '%s%s\nExportDeliverables.bat was NOT started: the preflight '
            'gate refused. Fix what is named above, then re-run.', exc,
            '' if exc.report is None else '\n' + exc.report.text())
        return exc.exit_code or rs_preflight.EXIT_BLOCKED


if __name__ == '__main__':
    sys.exit(main())
