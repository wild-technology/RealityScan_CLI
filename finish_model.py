#!/usr/bin/env python3
"""Finish an already-computed model into final deliverables (attach-only).

Drives ModelToFinal.bat against a RealityScan instance that is ALREADY
running with the scene loaded: texture -> [simplify] -> unwrap ->
reproject -> export -> save. It never calculates a mesh and never creates
a scene.

SAFETY PROPERTY - attach-only, scene never reset:
    This driver goes through RealityScanCLI.run_attach_script, which
    refuses to run unless ``-getStatus`` answers for the target instance,
    performs no shutdown before or after, and clears no marker files. It
    NEVER calls startRealityScan.bat: that boot script's already-running
    branch issues ``-newScene -deleteAutosave``, which destroys the live
    scene. That is exactly the incident the ON2026 delivery had to dodge
    (docs/history/HANDOFF-archive.md, 2026-08-07): the ON2026 mesh was reconstructed
    interactively over ~9 h in a GUI session, and every boot-path workflow
    would have reset it - ModelToFinal.bat attaches instead, and this
    driver preserves that property end to end.

The per-operation error gate lives in ModelToFinal.bat's :run subroutine
(rev/lastError baselining via -getStatus), because a GUI-launched instance
never writes errors_<instance>.txt.

FRAME: LOCAL (2026-10-02). Every export preset ModelToFinal.bat picks is
coordinate type 0, RealityScan's local scene frame: an engine or
inspection model, never a publishable deliverable (NA167 H2075 shipped 61
of those as deliverables). The frame is read from the preset before the
attach; after it, the export is verified by modules.export_oracle as a
local export and reported as FRAME: LOCAL. ``--crs`` pins the project and
output coordinate system before the export (ModelToFinal.bat reads it as
RS_PROJECT_CRS), so the .rsInfo names the dive's CRS. A preset that ever
exports a georeferenced frame needs a CRS here like every other export
driver (modules/export_deliverables.py), or ``--local-frame`` - which a
georeferenced preset contradicts and is refused with. The georeferenced
deliverables are ExportDeliverables' (modules/export_deliverables.py).

Usage:
    py -3.13 finish_model.py --outdir "M:/.../final" [--instance RS1]
        [--name Final] [--preset 4x8k] [--simplify true]
        [--format objmetric] [--save-path "M:/.../final/scene.rsproj"]
        [--crs epsg:32653] [--flight-log M:/.../flight_log_53N.txt]

``--instance`` defaults to ``*`` ("first available") - fine for a single
interactive session, ambiguous with two instances running: name one
explicitly in that case. Give each run an ``--outdir`` of its own: the
export oracle reads the whole folder against the one preset of the run.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

REPO = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, REPO)

from module_base.settings_store import SettingsStore, realityscan_env  # noqa: E402
from modules import export_oracle, rs_preflight  # noqa: E402
from modules.export_deliverables import (  # noqa: E402
    EXIT_EXPORT_BLOCKED, EXIT_EXPORT_UNVERIFIED, EXPORTED_EXIT_CODES,
    FrameError, apply_frame, preset_frame, resolve_frame, verify_folder)
from modules.realityscan_interface.realityscan_cli import (  # noqa: E402
    METADATA_DIR, RealityScanCLI)

TEXTURE_PRESETS = ('highpoly', '8k', '4x8k', '16k', 'fixed100', 'fixed50')
EXPORT_FORMATS = ('obj', 'objmetric', 'fbx', 'glb', 'none')

# What ModelToFinal.bat is expected to leave on disk per --format. Both OBJ
# variants also write the material file; a textured OBJ without its .mtl is
# an untextured OBJ to every consumer.
EXPECTED_ARTIFACTS = {
    'obj': ('.obj', '.mtl'),
    'objmetric': ('.obj', '.mtl'),
    'fbx': ('.fbx',),
    'glb': ('.glb',),
    'none': (),
}

# The preset ModelToFinal.bat exports each --format with (its ExportParams
# lines). Mirrored here so the frame is known BEFORE the attach - not after
# a nine-hour texture pass - and the export can be verified against the
# preset that wrote it; testing/test_export_wiring.py holds the two tables
# together.
EXPORT_PRESETS = {
    'obj': 'ModelExportParamsObj.xml',
    'objmetric': 'ModelExportParamsObj_Metric.xml',
    'fbx': 'ModelExportParamsFBX_U1V1_material.xml',
    'glb': 'ModelExportParamsGLB.xml',
}


def missing_exports(outdir: str, name: str, fmt: str) -> list[str]:
    """Expected deliverable files that are absent or zero-length.

    ``format=none`` exports nothing by design, so it has nothing to check.
    """
    missing = []
    for ext in EXPECTED_ARTIFACTS.get(fmt, ()):
        path = os.path.join(outdir, name + ext)
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            missing.append(path)
    return missing


def foreign_exports(outdir: str, name: str, fmt: str) -> list[str]:
    """Model files and sidecars under ``outdir`` that this run will not
    write, relative to it.

    The export oracle verifies a FOLDER as the output of one preset
    (export_oracle.verify_dir), and ModelToFinal.bat exports
    ``<name>.<ext>`` into ``outdir`` itself. An earlier export of another
    name or format left there - an obj, then an fbx of the same model -
    would be judged against this run's preset and refuse it, after the
    texture pass. Said here, before the attach. What this run overwrites
    (``<name>.<ext>``, its parts and their sidecars) is its own.
    """
    folder = Path(outdir)
    artifacts = EXPECTED_ARTIFACTS.get(fmt, ())
    if not artifacts or not folder.is_dir():
        return []
    ext = artifacts[0].lower()
    own = (name + ext).lower()
    found = []
    for path in export_oracle.export_files(folder):
        suffix = path.suffix.lower()
        if suffix in export_oracle.SIDECAR_EXTENSIONS:
            model = path.with_name(path.stem)
        elif suffix in export_oracle.MODEL_EXTENSIONS:
            model = path
        else:
            continue
        if model.parent == folder:
            part = export_oracle.PART_RE.match(model.stem)
            if model.name.lower() == own or (
                    part and part.group('stem').lower() == name.lower()
                    and model.suffix.lower() == ext):
                continue
        found.append(str(path.relative_to(folder)))
    return found


def drive() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument('--instance', default='*',
                        help='target instance name, or * for "first '
                             'available" (single running instance only)')
    parser.add_argument('--outdir', required=True,
                        help='directory the final model files are exported '
                             'to - one run per folder')
    parser.add_argument('--name', default='Final',
                        help='base name for the exported model')
    parser.add_argument('--preset', default='4x8k', choices=TEXTURE_PRESETS,
                        help='texture preset (4x8k = the owner 8K cap)')
    parser.add_argument('--simplify', default='true',
                        choices=('true', 'false'),
                        help='run the four simplify/clean passes')
    parser.add_argument('--format', default='objmetric',
                        choices=EXPORT_FORMATS,
                        help='export format (objmetric = OBJ at true scale '
                             '1.0 for survey/GIS; obj = scale 100 Unreal). '
                             'All are FRAME: LOCAL (coordinate type 0)')
    parser.add_argument('--source-model', default=None,
                        help='Model name to finish (ModelToFinal %%9). '
                             'REQUIRED in practice after attaching to a '
                             'freshly -load-ed scene: load restores the '
                             'scene with NO model selected, and '
                             '-calculateTexture then fails 0x80004005 '
                             'immediately (live gate B9, 2026-08-07). Only '
                             'omit when the target instance has a model '
                             'actively selected (e.g. just computed in the '
                             'GUI session).')
    parser.add_argument('--save-path', default=None,
                        help='explicit .rsproj path for the final -save; '
                             'omit to save to the project\'s original '
                             'location (a never-saved GUI scene has none - '
                             'prefer an explicit path there)')
    parser.add_argument('--crs', default=None,
                        help='the CRS of the dive as authority:id (e.g. '
                             'epsg:32653): ModelToFinal.bat pins it as the '
                             'project and output coordinate system before '
                             'the export, so the .rsInfo names it')
    parser.add_argument('--flight-log', default=None,
                        help="the dive's flight log; a zone-tagged one also "
                             'sets the CRS')
    parser.add_argument('--local-frame', action='store_true',
                        help='declare the export deliberately local. The '
                             'presets this script uses are local already; a '
                             'georeferenced one is refused with this flag')
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    logger = logging.getLogger('finish_model')

    # The frame, from the preset ModelToFinal.bat will export with - read
    # here, before the attach, because the export comes after a texture
    # pass that can take hours. Pure checks: nothing is written, stored or
    # started if they refuse.
    preset = None
    local = True
    if args.format != 'none':
        preset = os.path.join(METADATA_DIR, EXPORT_PRESETS[args.format])
        try:
            local = preset_frame(preset) == 'local'
        except FrameError as exc:
            logger.error('--format %s cannot be exported: %s\nModelToFinal.bat '
                         'was NOT started.', args.format, exc)
            return 1
        if not local and args.local_frame:
            logger.error(
                '--local-frame asks for a local export, but --format %s '
                'exports with %s, a georeferenced preset. Drop --local-frame '
                'and pass the CRS of the dive (--crs), or pick a local '
                'format. ModelToFinal.bat was NOT started.', args.format,
                os.path.basename(preset))
            return 1
    try:
        frame = resolve_frame(crs=args.crs, flight_log=args.flight_log,
                              local_frame=local or args.local_frame,
                              what=f'ModelToFinal --format {args.format}')
    except FrameError as exc:
        logger.error('%s\nModelToFinal.bat was NOT started.', exc)
        return 1
    others = foreign_exports(args.outdir, args.name, args.format)
    if others:
        logger.error(
            '%s already holds another export: %s. The export oracle verifies '
            'the whole folder against the one preset of this run, so that '
            'export would be judged as this one - after the texture pass. '
            'Pass a fresh --outdir, or move those files out. ModelToFinal.bat '
            'was NOT started.', args.outdir,
            ', '.join(others[:8]) + (' ...' if len(others) > 8 else ''))
        return 1
    # On the environment ModelToFinal.bat inherits (RS_PROJECT_CRS, and
    # RS_ALLOW_UNPINNED_CRS for a local frame), before the gate, so the
    # launcher's second gate sees what this one saw.
    apply_frame(frame)

    # Preflight next, in attach mode: before a setting is stored, before
    # -getStatus, before the texture pass starts on someone's nine-hour
    # GUI reconstruction. The NA167 deliverables went out in local
    # coordinates (2026-10-01) because the export preset said so and
    # nothing had read it; RealityScan exited 0. The presets
    # ModelToFinal.bat reads are chosen INSIDE the script from
    # --preset/--simplify/--format, so every preset it can pick is in
    # scope (the WORKFLOWS row) - the same scope run_attach_script gates
    # again, from the memo. A refusal is PreflightError; main() turns it
    # into the report and the gate's exit code.
    rs_preflight.gate('ModelToFinal.bat', mode='attach', logger=logger)

    # Machine constants from the single source of truth (RS_INSTANCE /
    # RS_HEADLESS / RS_CACHE_DIR; environment wins over stored values).
    # Attach mode never boots, so these matter only for the script's
    # own-vs-foreign marker gate (RS_INSTANCE) - but resolving them the
    # one blessed way keeps every driver identical.
    settings = SettingsStore()
    os.environ.update(realityscan_env(settings))

    outdir = os.path.abspath(args.outdir)
    settings.set('finish_model', 'outdir', outdir)

    if args.save_path:
        # RS_SAVE_PATH is an env var, not a positional arg: cmd only
        # exposes %1-%9 and a path must never ride argument splitting.
        os.environ['RS_SAVE_PATH'] = os.path.abspath(args.save_path)

    cli = RealityScanCLI(logger, settings)
    logs_dir = os.path.join(outdir, 'logs')

    # ModelToFinal.bat positional contract (run_attach_script injects the
    # instance as %1): %2 export dir, %3 name, %4 texture preset,
    # %5 simplify, %6 format, %7 cull, %8 correct colors, %9 source model.
    # %7/%8 keep their in-script false defaults; %9 is passed only when
    # --source-model is given (cmd cannot skip positionals, so the two
    # defaults are spelled out whenever %9 is needed).
    script_args = [outdir, args.name, args.preset, args.simplify, args.format]
    if args.source_model:
        script_args += ['false', 'false', args.source_model]
    result = cli.run_attach_script(
        'ModelToFinal.bat',
        script_args,
        logs_dir, instance=args.instance)

    # 6 and 7 are exit codes of a workflow that EXPORTED and saved: its own
    # export oracle blocked, or could not run. The files are on disk and
    # are judged below like a clean exit's.
    if result.return_code not in EXPORTED_EXIT_CODES:
        logger.error('ModelToFinal FAILED (exit %s, %s). The instance was '
                     'left running and the scene untouched. Log: %s',
                     result.return_code, result.errors or '<no error detail>',
                     result.log_path)
        return 1
    # POST-CONDITION, not exit code alone. RealityScan reports success
    # for do-nothing operations - a selection-driven export under
    # -silent auto-answers the "Export Selection" dialog and exports
    # NOTHING (MergeZoneComponents.bat records the census reading 0) -
    # so "the workflow returned 0" is not evidence a deliverable
    # exists (audit 2026-08-07).
    missing = missing_exports(outdir, args.name, args.format)
    if missing:
        logger.error(
            'ModelToFinal returned success but the deliverable is NOT on '
            'disk: %s. RealityScan reports success for do-nothing '
            'exports, so the exit code alone proves nothing - check the '
            'instance still had a model selected (--source-model) and '
            'see %s.', ', '.join(missing), result.log_path)
        return 1
    if preset is None:
        logger.info('ModelToFinal succeeded in %.1f min (no export, '
                    '--format none). Log: %s',
                    result.duration_seconds / 60, result.log_path)
        return 0

    if result.return_code == EXIT_EXPORT_UNVERIFIED:
        logger.warning('ModelToFinal.bat could not verify its export (no '
                       'interpreter at its tail); verifying here instead.')
    verdict = verify_folder(outdir, preset, frame=frame, logger=logger)
    if not verdict['ok']:
        logger.error(
            'NOT VERIFIED: the export oracle BLOCKED %s (%d reason(s), each '
            'logged above with what to do next). The scene was saved and the '
            'files are left in %s for inspection; the export is not a usable '
            'model. Log: %s', os.path.basename(preset), len(verdict['blocks']),
            outdir, result.log_path)
        return 1
    if result.return_code == EXIT_EXPORT_BLOCKED:
        logger.error(
            'ModelToFinal.bat exited %d - its own export oracle BLOCKED the '
            'export - yet it verifies here. The two did not judge the same '
            "files or CRS: read the workflow log's [BLOCK] lines before "
            'using it. Log: %s', EXIT_EXPORT_BLOCKED, result.log_path)
        return 1
    logger.info('ModelToFinal succeeded in %.1f min. Exports in %s, '
                'verified. Log: %s', result.duration_seconds / 60, outdir,
                result.log_path)
    if frame.local:
        logger.warning('%s %s.%s is an engine/inspection model; the '
                       'deliverables for Cesium and Nira come from '
                       'ExportDeliverables (modules/export_deliverables.py).',
                       frame.describe(), args.name,
                       EXPECTED_ARTIFACTS[args.format][0].lstrip('.'))
    else:
        logger.info('%s', frame.describe())
    return 0


def main() -> int:
    """drive(), with a refused preflight turned into an exit code.

    The gate refuses in two places: at the top of drive(), and inside
    run_attach_script - again before the attach, and when an app-global
    pin cannot be delegated to the instance. Either way ModelToFinal.bat
    was not started. A refusal is an answer, not a crash: the reason and
    the report are logged whole and the GATE's exit code is returned
    (2 blocked, 3 RealityScan absent, 4 asked wrongly) - never a
    traceback, never the 1 that means "the workflow ran and failed", and
    never 0 whatever the exception carries.
    """
    try:
        return drive()
    except rs_preflight.PreflightError as exc:
        logging.getLogger('finish_model').error(
            '%s%s\nModelToFinal.bat was NOT started: the preflight gate '
            'refused. Fix what is named above, then re-run.', exc,
            '' if exc.report is None else '\n' + exc.report.text())
        return exc.exit_code or rs_preflight.EXIT_BLOCKED


if __name__ == '__main__':
    sys.exit(main())
