#!/usr/bin/env python3
"""Publish every exported component of a workspace to Cesium ion and/or Nira.

Loops exports/<component>/obj (the format BOTH platforms recommend for
photogrammetry) and drives publish_cesium.py / publish_nira.py per component.
The Nira asset also takes exports/<component>/las, the point cloud
ExportDeliverables.bat writes beside the mesh: a point cloud can only join
a Nira asset in its INITIAL upload. publish_nira verifies every sidecar
with the export oracle; it is handed what that needs - the preset each
folder was exported with, the dive's CRS and its flight log - so the CRS
label and the preset echo are checked rather than only warned about.
Each destination activates only when its credentials are present, and
--dry-run previews every command without uploading anything:

    Cesium ion   CESIUM_ION_TOKEN env var (assets:write + assets:read)
    Nira         NIRACLIENT_DIR env var -> a configured niraclient checkout
                 (Enterprise plan; run `nira.py configure` once)

Results land in <workspace>/publish_report.json so WildScan can show them.

Usage:
    py -3.13 publish_batch.py --workspace F:/na156_h2024_v2 \
        --prefix "IN-401" [--flight-log <log>] [--crs epsg:NNNNN] [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent

logger = logging.getLogger('publish_batch')


def resolve_flight_log(workspace: Path) -> Path | None:
    """The workspace's own zone-tagged flight log, or None.

    Searches the merge output (whose union log is what the exported
    components were built against) before raw_images/ and the root, and
    raises SystemExit when zone-tagged logs DISAGREE rather than picking
    one - the same rule flight_logs.find_flight_log applies.
    """
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    from modules.flight_logs import assert_one_zone, crs_for_flight_log
    logs = sorted(workspace.glob('*/flight_log*_UTM.txt')) + \
        sorted((workspace / 'raw_images').glob('flight_log*_UTM.txt')) + \
        sorted(workspace.glob('flight_log*_UTM.txt'))
    tagged = [p for p in logs if crs_for_flight_log(str(p))]
    if not tagged:
        return None
    try:
        assert_one_zone([str(p) for p in tagged], str(workspace))
    except ValueError as exc:
        raise SystemExit(f'cannot resolve a flight log: {exc}') from None
    return tagged[0]


def resolve_input_crs(workspace: Path) -> str | None:
    """``'EPSG:32654'`` from the workspace's own flight log, or None.

    Kept as a cross-check only. The CRS that actually places a mesh now
    comes from its ``.rsInfo`` sidecar, which records what the exporter did
    rather than what the flight-log filename implies.
    """
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    from modules.flight_logs import crs_for_flight_log
    log = resolve_flight_log(workspace)
    return crs_for_flight_log(str(log)) if log else None


def nira_export_args(comp: Path, crs: str | None,
                     flight_log: Path | None) -> list[str]:
    """What publish_nira needs to verify a component, beyond its name.

    ``--preset`` / ``--pointcloud-preset`` are the georeferenced presets
    ExportDeliverables.bat writes obj/ and las/ with
    (export_deliverables.GEOREFERENCED_PRESETS). A local-frame export is
    held to them too, and refused for its frame: nothing local is
    publishable. ``--pointcloud-dir`` only for a las/ that holds a file -
    publish_nira refuses a folder that is not there - and its absence is
    said loudly, because the asset can never get a point cloud afterwards.
    """
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    from modules.export_deliverables import deliverable_presets
    presets = deliverable_presets(local=False)
    args = ['--preset', presets['obj'][0]]
    las = comp / 'las'
    if las.is_dir() and any(path.is_file() for path in las.iterdir()):
        args += ['--pointcloud-dir', str(las),
                 '--pointcloud-preset', presets['las'][0]]
    else:
        logger.warning(
            '%s has no las/ point cloud: the Nira asset would go up without '
            'one, and a point cloud cannot be added to a Nira asset after '
            'its first upload. Export it with ExportDeliverables (the LAS is '
            'skipped under RS_EXPORT_SKIP_PLY and in the local frame) before '
            'the real upload.', comp.name)
    if crs:
        args += ['--crs', crs]
    if flight_log:
        args += ['--flight-log', str(flight_log)]
    return args


def run(argv: list[str], dry_run: bool) -> dict:
    printable = ' '.join(a if ' ' not in a else f'"{a}"' for a in argv)
    if dry_run:
        logger.info('DRY RUN: %s', printable)
        return {'command': printable, 'dry_run': True}
    logger.info('running: %s', printable)
    proc = subprocess.run(argv, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL)
    if proc.stdout:
        logger.info('%s', proc.stdout.strip()[-2000:])
    if proc.returncode != 0:
        logger.error('failed (%d): %s', proc.returncode,
                     (proc.stderr or '').strip()[-2000:])
    return {'command': printable, 'returncode': proc.returncode,
            'success': proc.returncode == 0}


def main() -> int:
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--workspace', required=True,
                        help='the dive results folder; components are read '
                             'from its exports folder (one obj subfolder per component)')
    parser.add_argument('--prefix', required=True,
                        help='asset-name prefix, e.g. the wreck name')
    parser.add_argument('--flight-log', default=None,
                        help='flight log for this cruise. Its nav envelope '
                             'is an independent check on how each mesh is '
                             'placed (default: resolved from the workspace)')
    parser.add_argument('--crs', default=None,
                        help='the CRS of the dive as authority:id (e.g. '
                             'epsg:32653); every Nira sidecar must name it '
                             '(default: from the zone-tagged flight log)')
    parser.add_argument('--components', nargs='*', default=None,
                        help='subset of component names (default: all exported)')
    parser.add_argument('--dry-run', action='store_true',
                        help='check every component and print what would be '
                             'uploaded, without uploading anything')
    args = parser.parse_args()

    exports = Path(args.workspace) / 'exports'
    if not exports.is_dir():
        raise SystemExit(
            f'No exports folder under {args.workspace}.\n'
            'Next: run the Export stage first (py -3.13 export_deliverables.py), '
            'or check the --workspace path.')

    # publish_cesium now takes the CRS from each mesh's own .rsInfo sidecar,
    # which records what the exporter actually did rather than what a
    # filename implies. The flight log is still worth passing: its nav
    # envelope is an INDEPENDENT check on the transformToModel reading, and
    # a disagreement between the two is exactly the signal we want.
    flight_log = Path(args.flight_log) if args.flight_log else \
        resolve_flight_log(Path(args.workspace))
    if flight_log:
        logger.info('flight log for nav cross-check: %s (%s)',
                    flight_log, resolve_input_crs(Path(args.workspace)))
    else:
        logger.warning(
            'no zone-tagged flight_log*_UTM.txt under %s - publishing without '
            'the independent nav check. Placement will rest on the .rsInfo '
            'sidecar alone. Pass --flight-log to be explicit.', args.workspace)
    # The CRS each Nira sidecar must name. A UTM offset passes the area-of-
    # use check of ANY zone's label, so the label compared with the dive's
    # CRS is the only thing that catches a wrong zone (NA165 H2060: 55N on
    # a 2S dive).
    crs = args.crs or resolve_input_crs(Path(args.workspace))
    if not crs:
        logger.warning(
            'no CRS for the Nira uploads (no --crs, and no zone-tagged '
            "flight log): publish_nira will not compare the coordinate "
            "system each sidecar names with the dive's. Pass --crs "
            'epsg:NNNNN.')

    cesium_token = os.environ.get('CESIUM_ION_TOKEN')
    nira_dir = os.environ.get('NIRACLIENT_DIR')
    if not cesium_token:
        logger.warning('CESIUM_ION_TOKEN not set - Cesium uploads inactive')
    if not nira_dir:
        logger.warning('NIRACLIENT_DIR not set - Nira uploads inactive '
                       '(Enterprise plan + configured niraclient required)')
    if not (cesium_token or nira_dir or args.dry_run):
        raise SystemExit(
            'Nothing to publish to: no destination is configured. '
            'Nothing was uploaded.\n'
            'Next: set CESIUM_ION_TOKEN and/or NIRACLIENT_DIR, or add '
            '--dry-run to check without uploading.')

    report: dict = {'started': time.strftime('%Y-%m-%d %H:%M:%S'),
                    'assets': []}
    comps = sorted(p for p in exports.iterdir()
                   if p.is_dir() and (p / 'obj').is_dir()
                   and any((p / 'obj').iterdir()))
    if args.components:
        wanted = set(args.components)
        comps = [c for c in comps if c.name in wanted]
    if not comps:
        raise SystemExit(
            f'No exported components found under {exports}. '
            'Nothing was uploaded.\n'
            'Next: run the Export stage first (export_deliverables.py), '
            'or check the --components names.')

    for comp in comps:
        name = f'{args.prefix} {comp.name}'
        entry: dict = {'component': comp.name, 'asset_name': name}
        if cesium_token or args.dry_run:
            argv = [sys.executable, str(REPO / 'publish_cesium.py'),
                    '--name', name, '--dir', str(comp / 'obj'),
                    '--poll', '--verify']
            if flight_log:
                argv += ['--flight-log', str(flight_log)]
            if args.dry_run:
                argv.append('--dry-run')
            entry['cesium'] = run(argv, args.dry_run)
        if nira_dir or args.dry_run:
            argv = [sys.executable, str(REPO / 'publish_nira.py'),
                    '--name', name, '--dir', str(comp / 'obj'),
                    '--niraclient', nira_dir or '<NIRACLIENT_DIR>',
                    *nira_export_args(comp, crs, flight_log)]
            if args.dry_run:
                argv.append('--dry-run')
            entry['nira'] = run(argv, args.dry_run)
        report['assets'].append(entry)
        with open(Path(args.workspace) / 'publish_report.json', 'w',
                  encoding='utf-8') as fh:
            json.dump(report, fh, indent=2)

    failed = []
    for a in report['assets']:
        for dest in ('cesium', 'nira'):
            r = a.get(dest)
            if r and not r.get('success', True):
                failed.append(f"{a['component']} ({dest.capitalize()}, "
                              f"exit {r.get('returncode', r.get('exit', '?'))})")
    ok = not failed
    total = len(report['assets'])
    bad = len({f.split(' ')[0] for f in failed})
    report_path = Path(args.workspace) / 'publish_report.json'
    if ok:
        logger.info('Published %d of %d component(s). Report: %s',
                    total, total, report_path)
    else:
        logger.error('Published %d of %d component(s). FAILED: %s - see the '
                     'lines above. Next: open %s, fix the cause and run the '
                     'same command again.', total - bad, total,
                     ', '.join(failed), report_path)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
