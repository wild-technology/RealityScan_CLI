#!/usr/bin/env python3
"""
Decimate every component's mesh to a triangle budget, re-bake its texture at
adaptive 4K, and export an OBJ.

WHY THIS EXISTS
---------------
`GenerateModel.bat` finishes a component with FOUR relative 80% simplify
passes. 0.8^4 = 41%, which on NA165/H2060 left the "Simplified" models at
2.8-42 M triangles - deliverable-sized for nothing. Reaching a real budget
needs a pass count that depends on where the mesh STARTED, so it has to be
measured, not hard-coded.

MEASUREMENT PRIMITIVE
---------------------
`-exportReport <out> "<install>\\Reports\\SelectedModel.html"` renders
`$(modelTriangleCount)` for whatever `-selectModel` last selected. Probed
2026-09-03 on the 119 GB H2060 master: ~4 s, headless, non-blocking. Before
this, model size could only be guessed from `.dat` byte counts.

WHY EVERY SELECT IS VERIFIED  <-- the reason this is Python and not a .bat
--------------------------------------------------------------------------
`-selectModel <name-that-does-not-exist>` is a **silent no-op**: the previous
selection stays active and `lastError` stays `0`. Proven 2026-09-03 against a
loaded component - selecting "zone_all_c15_THIS_DOES_NOT_EXIST" left
`zone_all_c15_Simplified_Textured` selected and reported no error.

There is a SECOND failure mode with the same remedy: `-selectModel` resolves a
name only within the ACTIVE component, so a model that exists in a different
component is simply not found. The resume check here measured
`<comp>_Dec500k` without selecting `<comp>` first, so every already-finished
component looked unmeasurable and was re-textured from scratch.

So `-selectModel X` followed by `-deleteSelectedModel` does not delete X when X
is absent - it deletes whatever was selected before. The first version of this
tool used that pattern to drop simplification intermediates and destroyed its
own working model three passes in. Here, `select()` re-reads the model name out
of a report and returns False on mismatch, and `delete()` refuses to act unless
the select verified. Never call a destructive operation after an unverified
select.

VERIFY BY CENSUS, NEVER BY EXIT STATUS
--------------------------------------
A component counts as done only when its OBJ exists on disk AND a fresh
measurement of the exported model is at or under budget.

PREFLIGHT, AND WHY IT SITS IN `Rs`
----------------------------------
`Rs` is the one delegation path that does not go through `RealityScanCLI`,
and the campaign drivers (NA167 `_run`) build it directly, so the
RealityScanCLI hooks never see them. NA167's deliverables left in local
coordinates through exactly this path: an export preset said so, and
nothing had read it. `Rs.__init__` therefore runs `modules.rs_preflight`'s
gate itself - attach mode, because `Rs` never boots an instance - and
`main()` asks for this script's own scope, which adds its six presets.
A blocked gate raises `PreflightError` before anything is delegated.

FRAME, CRS AND THE EXPORT ORACLE (2026-10-02)
---------------------------------------------
The OBJ goes out with `ModelExportParamsObj_MetricShifted.xml`: coordinate
type 2, "Shifted project output" - centred vertices, the offset in the
`.rsInfo`, zero rotation, unit scale. A georeferenced export does not start
without the dive's CRS (`--crs`, a zone-tagged `--flight-log`, or
RS_PROJECT_CRS), which is pinned as project AND output coordinate system
before the first component. `--local-frame` is the one alternative: the
local-frame `ModelExportParamsObj_Metric.xml` (type 0), nothing
publishable. Every export is then verified by `modules.export_oracle`
inside `Rs.export`, where the preset and the sidecars it wrote are both in
hand; a BLOCK fails the component (the OBJ stays on disk for inspection).
NA167 shipped 61 components in the local frame under a valid UTM label,
every run exit 0, and nothing had read a sidecar.
"""

import argparse
import dataclasses
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_BUDGET = 500_000
# Relative target of SimplifySmooth_80per_Params.xml: each pass KEEPS this
# fraction. Measured on H2060, -cleanModel removes essentially nothing on top
# (every component's Simplified/HighPoly ratio came out at 0.4096 = 0.8^4 to
# four decimals), so the geometric model predicts the pass count reliably.
PASS_RATIO = 0.80
MIN_FREE_GB = 40

HERE = os.path.dirname(os.path.abspath(__file__))
META = os.path.join(HERE, 'modules', 'realityscan_interface', 'RS_CLI', 'Metadata')

# The campaign drivers put the repo on sys.path themselves and `python
# run_decimate.py` gets it from the script directory; this covers an import
# from anywhere else.
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from modules import export_oracle, rs_preflight  # noqa: E402
from modules.export_deliverables import (  # noqa: E402
    ExportFrame, FrameError, apply_frame, resolve_frame)
from modules.realityscan_interface.realityscan_cli import (  # noqa: E402
    EXECUTABLE_CANDIDATES, apply_preflight_pins)

# The export preset per frame (module docstring). Type 2 for a georeferenced
# run: what Nira and Unreal place by, and what keeps an ASCII OBJ's digits
# for the geometry instead of the UTM magnitude. Type 0 only when the run
# declares itself local.
EXPORT_PRESET = 'ModelExportParamsObj_MetricShifted.xml'
LOCAL_EXPORT_PRESET = 'ModelExportParamsObj_Metric.xml'


def rs_exe():
    """RealityScan.exe: RS_EXECUTABLE when it names a file that exists, else
    the first standard install location that does."""
    env = os.environ.get('RS_EXECUTABLE')
    if env and os.path.exists(env):
        return env
    # The launcher's own list, newest first. This used to be a third copy
    # of it (after SetVariables.bat's) and had already drifted: neither
    # "Capturing Reality" install directory was in it, so an install the
    # launcher found was "not found" here.
    for p in EXECUTABLE_CANDIDATES:
        if os.path.exists(p):
            return p
    raise SystemExit("RealityScan.exe not found - set RS_EXECUTABLE")


class _Stderr:
    """`info` / `warning` over stderr, for the pin log lines: `Rs` has no
    logger, and a setting changed in a running instance and reported
    nowhere would be a silent change."""

    @staticmethod
    def _say(message, *args):
        text = str(message) % args if args else str(message)
        print(text.encode('ascii', 'backslashreplace').decode('ascii'),
              file=sys.stderr, flush=True)

    info = warning = _say


def free_gb(path):
    drive = os.path.splitdrive(os.path.abspath(path))[0] + os.sep
    return shutil.disk_usage(drive).free / 2**30


def _file_state(path):
    """(mtime_ns, size) of a file, or None when it is not there."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


class Rs:
    """One loaded RealityScan instance, driven by delegation."""

    def __init__(self, exe, name, work, *, workflow=None, params=None):
        """`workflow` / `params` widen the preflight scope beyond the base
        tiers: a script name with a row in rs_preflight.WORKFLOWS, and the
        params xml paths this driver hands to RealityScan. A driver that
        uses presets of its own passes them as `params`, or they are not
        looked at."""
        self.exe, self.name = exe, name
        self.work = work
        self.template = os.path.join(os.path.dirname(exe), 'Reports', 'SelectedModel.html')
        # PREFLIGHT GATE, before anything is delegated. Raises
        # PreflightError (with .report) when the execution may not
        # proceed; it is not caught here, so a driver that builds Rs
        # cannot log it and carry on. mode='attach': Rs drives an instance
        # somebody else booted, so the first-launch check is a warning and
        # the repair policy decides whether pins are pushed. In attach
        # mode the gate can also raise for 'instance-restart': an install
        # format file was written underneath an instance that loaded the
        # old one. Do not wrap this in a retry - the gate keeps refusing
        # until that instance has been restarted.
        #
        # logger=None sends the gate's lines to stderr, INFO included: a
        # [FIXED] line is INFO, and an unconfigured logging.Logger drops
        # it. The report lands in `work`, beside measure.html - it is the
        # only record of the verdict a campaign driver keeps, since
        # nothing here has a logger to write it to.
        self.preflight = rs_preflight.gate(workflow, params, mode='attach',
                                           exe=exe, log_dir=work)
        self._pins_sent = False
        # What export() verifies every sidecar in: the CRS, the flight
        # log's nav envelope and whether a local export is allowed. The
        # driver sets it (run_decimate.drive does); left None, no CRS is
        # compared and a local (type 0) export is a BLOCK - a campaign
        # driver that builds Rs and exports has said nothing about a frame.
        self.frame: ExportFrame | None = None
        os.makedirs(work, exist_ok=True)

    def _raw(self, args, timeout):
        # The gate's app-global pins go to the instance immediately ahead
        # of the FIRST command delegated through this object, not in
        # __init__: the drivers build Rs and only then boot or reach the
        # instance (model_sweep: Rs(...), boot(), run('-load')), and they
        # delegate through _raw directly as often as through cmd(). An
        # instance that startRealityScan.bat booted a moment ago already
        # has them; sending the same instant -set commands again costs
        # nothing, and an instance that was simply found running gets
        # them from nowhere else. A pin that cannot be delivered raises
        # PreflightError and the flag stays down, so nothing is delegated
        # until every pin has been.
        delegated = len(args) > 1 and args[0] == '-delegateTo'
        if delegated and not self._pins_sent:
            apply_preflight_pins(self.exe, args[1], self.preflight, _Stderr)
            self._pins_sent = True
        return subprocess.run([self.exe, *args], capture_output=True, text=True,
                              timeout=timeout)

    def status(self):
        r = self._raw(['-getStatus', self.name], 120)
        return r.stdout.strip() if r.returncode == 0 else None

    def alive(self):
        return self.status() is not None

    def cmd(self, *args, timeout=24 * 3600):
        """Delegate one command and wait for it. Double wait: -waitCompleted can
        return before the instance has picked the command up."""
        self._raw(['-delegateTo', self.name, *args], timeout)
        self._raw(['-waitCompleted', self.name], timeout)
        time.sleep(1)
        self._raw(['-waitCompleted', self.name], timeout)

    # ---------------------------------------------------------------- report
    def info(self):
        """Full state of the current selection: name, triangles, textured, textures.

        `textured` matters as much as the triangle count. c5 exported 417,326
        triangles with NO texture at all - the unwrap had failed silently and
        the bake had nothing to write into. A census that checks only geometry
        calls that a success.
        """
        d = {'name': None, 'triangles': None, 'textured': False, 'textures': 0}
        html = self._report_html()
        if html is None:
            return d
        def field(label):
            m = re.search(r"<th>" + label + r"</th>\s*<td>([^<]*)</td>", html)
            return m.group(1).strip() if m else None
        d['name'] = field('Model name')
        t = field(r"Triangles' count")
        d['triangles'] = int(t) if t and t.isdigit() else None
        d['textured'] = (field('Textured') or '').lower() == 'true'
        c = field(r"Textures' count")
        d['textures'] = int(c) if c and c.isdigit() else 0
        d['unwrap_style'] = field('Unwrapping style')
        return d

    def report(self):
        """(model_name, triangle_count) of the current selection, or (None, None)."""
        html = self._report_html()
        if html is None:
            return None, None
        # Label and value sit on consecutive lines; anchor on the label.
        nm = re.search(r"<th>Model name</th>\s*<td>([^<]*)</td>", html)
        tr = re.search(r"Triangles' count</th>\s*<td>(\d+)</td>", html)
        return (nm.group(1).strip() if nm else None,
                int(tr.group(1)) if tr else None)

    def _report_html(self):
        out = os.path.join(self.work, 'measure.html')
        try:
            if os.path.exists(out):
                os.remove(out)
        except OSError:
            pass
        self.cmd('-exportReport', out, self.template, timeout=1800)
        if not os.path.exists(out) or os.path.getsize(out) == 0:
            return None
        with open(out, encoding='utf-8', errors='replace') as fh:
            return fh.read()

    # ---------------------------------------------------------------- select
    def select(self, model):
        """Select `model` and PROVE it. False if the model is absent."""
        self.cmd('-selectModel', model, timeout=1800)
        nm, _ = self.report()
        return nm == model

    def measure(self, model, component=None):
        """Triangle count of `model`, or None if absent/unmeasurable.

        `component` MUST be passed unless the caller has already made that
        component active: `-selectModel` resolves a name only within the ACTIVE
        component, so measuring across components without it always fails.
        """
        if component:
            self.cmd('-selectComponent', component, timeout=1800)
        self.cmd('-selectModel', model, timeout=1800)
        nm, tr = self.report()
        return tr if nm == model else None

    def rename(self, new):
        """Rename the current selection and prove the new name took."""
        self.cmd('-renameSelectedModel', new, timeout=1800)
        nm, _ = self.report()
        return nm == new

    def delete(self, model):
        """Delete `model` only if a verified select found it. Never blind."""
        if not self.select(model):
            return False
        self.cmd('-deleteSelectedModel', timeout=1800)
        return True

    # ---------------------------------------------------------------- export
    def export(self, model, path, preset, timeout=24 * 3600):
        """Export `model` to `path` with the params file `preset`, and say
        what is on disk afterwards. THE one place this module exports.

        Returns a record; an export that did not happen is a record that
        says so, never an exception:

            model, path, preset   as passed
            selected   the verified select found `model`
            written    this call wrote at least one non-empty model file
            files      the model files it wrote: [path], or the by-parts
                       files <stem>_NNNNNNN<ext> beside it
            bytes      their total size
            sidecars   the `.rsInfo` files it wrote for them
            why        '' or the reason `written` is False
            verified   the export oracle passed what was written (verify)
            findings   its WARN and BLOCK findings, as dicts

        `written` with `verified` False is a FAILED export whose files are
        left on disk for inspection: the caller fails the component.

        Three silent failures are closed here rather than in each caller.
        `-exportSelectedModel` exports whatever is selected, so the select
        is verified first (a missing name leaves the PREVIOUS model
        selected - see the module docstring). RealityScan reports success
        for an export that wrote nothing, so the files are looked for. And
        a file that was already there proves nothing: a re-run exports over
        the last attempt, so only a file that CHANGED counts, or an OBJ
        left by a failed earlier run passes as this one.

        A preset with MvsMeshExportByParts on writes no `path` at all but
        <stem>_0000000<ext>, _0000001, ... (NA168 H2080: nine parts), so
        those names count as this export too, each with its own sidecar
        <stem>_NNNNNNN<ext>.rsInfo (export-frame probe, FINDINGS
        2026-10-02); a set-wide <stem><ext>.rsInfo is collected as well.

        The sidecar is RealityScan's only record of the settings an export
        actually used - coordinate type, scale, rotation - and `preset` is
        what it was asked to use. Both are in hand here and nowhere else,
        which makes this the place modules.export_oracle verifies them
        (verify), against the frame the driver set on this Rs.
        """
        rec = {'model': model, 'path': path, 'preset': preset,
               'selected': False, 'written': False, 'files': [], 'bytes': 0,
               'sidecars': [], 'why': '', 'verified': False, 'findings': []}
        if not os.path.isfile(preset):
            # RealityScan given a missing params file exports with the
            # dialog's last state, exit code 0.
            return dict(rec, why=f'missing export preset {preset}')
        if not self.select(model):
            return dict(rec, why=f'{model} not found by a verified select')
        rec['selected'] = True

        stem, ext = os.path.splitext(os.path.basename(path))
        before_models, before_sidecars = _export_set(path)
        self.cmd('-exportSelectedModel', path, preset, timeout=timeout)
        models, sidecars = _export_set(path)

        def fresh(now, then):
            return [f for f, state in now.items()
                    if state is not None and state[1] > 0
                    and state != then.get(f)]

        files = fresh(models, before_models)
        rec.update(files=files, sidecars=fresh(sidecars, before_sidecars),
                   bytes=sum(models[f][1] for f in files))
        if files:
            verified, findings = self.verify(files, rec['sidecars'], preset)
            return dict(rec, written=True, verified=verified,
                        findings=findings)
        present = [f for f, state in models.items() if state is not None]
        if not present:
            why = (f'RealityScan wrote no {stem}{ext} and no '
                   f'{stem}_NNNNNNN{ext} part in {os.path.dirname(path) or "."}')
        elif all(models[f][1] == 0 for f in present):
            why = f'RealityScan wrote {len(present)} empty file(s) for {path}'
        else:
            why = (f'{path} is unchanged: what is there is what an earlier '
                   f'run left, not this export')
        return dict(rec, why=why)

    def verify(self, files, sidecars, preset):
        """The export oracle's verdict on ONE export: (verified, findings).

        `files` are the model files the export wrote, `sidecars` the
        `.rsInfo` files written with them. Each sidecar is held to `preset`
        (modules.export_oracle.verify_export) in this Rs's `frame`, and the
        sidecars to each other (agreement_findings): one export is one
        frame and one offset. A model file whose sidecar is not among
        `sidecars` is a BLOCK - the sidecar is the only record of what the
        export did, and one an earlier run left describes that run.

        Only these files, never the folder: run_decimate exports every
        component into one folder, so the oracle's whole-folder verify_dir
        would judge the other components' exports, from other runs and
        presets, as this one. `findings` are the WARN and BLOCK findings as
        dicts; `verified` is True only with at least one sidecar and no
        BLOCK.
        """
        frame = self.frame or ExportFrame(local=False)
        written = {os.path.normcase(os.path.abspath(s)) for s in sidecars}
        found = []
        for model in files:
            own = export_oracle.find_sidecar(Path(model))
            if own is None or os.path.normcase(
                    os.path.abspath(str(own))) not in written:
                found.append(export_oracle.Finding(
                    'BLOCK', 'sidecar-not-written', os.path.basename(model),
                    f'{os.path.basename(model)} was written without a .rsInfo '
                    'of its own export, so nothing records the frame or the '
                    'settings it went out with. Export it with a preset that '
                    'sets MvsMeshExportInfoFile=true.'))
        for sidecar in sidecars:
            try:
                found += export_oracle.verify_export(
                    Path(sidecar), Path(preset), crs=frame.crs,
                    nav_envelope=frame.nav_envelope, allow_local=frame.local,
                    dive_crs=frame.log_crs)
            except (export_oracle.ExportOracleError, OSError) as exc:
                found.append(export_oracle.Finding(
                    'BLOCK', 'unverifiable', os.path.basename(sidecar),
                    str(exc)))
        found += [finding for _, finding in export_oracle.agreement_findings(
            [Path(sidecar) for sidecar in sidecars])]
        findings = [dataclasses.asdict(finding) for finding in found
                    if finding.severity != 'OK']
        blocked = any(finding['severity'] == 'BLOCK' for finding in findings)
        return bool(sidecars) and not blocked, findings

    def verify_on_disk(self, path, preset):
        """verify() over the export of `path` as it is on disk now: the
        model (or its by-parts files) and whatever sidecars sit beside
        them. For an export a previous run left, before it is counted as
        done."""
        models, sidecars = _export_set(path)
        files = [f for f, state in models.items() if state and state[1] > 0]
        present = [f for f, state in sidecars.items() if state is not None]
        if not files:
            return False, []
        return self.verify(files, present, preset)


def _export_set(path):
    """({model file: state}, {sidecar: state}) for an export to `path`:
    `path` itself and its by-parts files <stem>_NNNNNNN<ext>, each with
    the <file>.rsInfo beside it, state (mtime_ns, size) or None."""
    folder = os.path.dirname(path) or '.'
    stem, ext = os.path.splitext(os.path.basename(path))
    models = [path]
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        names = []
    for name in names:
        part, part_ext = os.path.splitext(name)
        match = export_oracle.PART_RE.match(part)
        if match and match.group('stem') == stem \
                and part_ext.lower() == ext.lower():
            models.append(os.path.join(folder, name))
    return ({f: _file_state(f) for f in models},
            {f + '.rsInfo': _file_state(f + '.rsInfo') for f in models})


def _oracle_why(out):
    """The failure reason for an export the oracle did not pass: every
    BLOCK, whole - each says what to do next."""
    blocks = [f"{f['subject']}: {f['message']}"
              for f in out.get('findings', []) if f['severity'] == 'BLOCK']
    if not blocks:
        return ('export oracle: no sidecar was written to verify, so the '
                'frame of the OBJ is unknown (MvsMeshExportInfoFile=true)')
    return 'export oracle BLOCKED the OBJ - ' + ' | '.join(blocks)


def passes_for(tris, budget):
    if tris is None or tris <= budget:
        return 0
    return max(1, math.ceil(math.log(budget / tris) / math.log(PASS_RATIO)))


def decimate(rs, comp, seed_suffix, budget, export_dir, log, export_preset=None):
    """Run one component. Returns a result dict.

    `export_preset` is the params file the OBJ goes out with; drive()
    passes the one its frame chose, and it defaults to EXPORT_PRESET.
    """
    rec = {'component': comp}
    t0 = time.time()
    obj = os.path.join(export_dir, f'{comp}.obj')

    tex = os.path.join(META, 'Texturing_AdaptiveTexel_4k.xml')
    unwrap = os.path.join(META, 'Unwrapping_AdaptiveTexel_4k.xml')
    unwrap_fb = os.path.join(META, 'Unwrapping_MaxCount4_4k.xml')
    simplify = os.path.join(META, 'SimplifySmooth_80per_Params.xml')
    reproj = os.path.join(META, 'ReprojectionParams.xml')
    # METRIC, not the stock OBJ preset. ModelExportParamsObj.xml carries
    # MvsExportScale{X,Y,Z}=100 and the Unreal transformation preset, which is
    # right for a game engine and wrong for survey: it would put these OBJs at
    # 100x the scale of every deliverable already shipped for this dive (the
    # H2060 exports used ModelExportParamsOBJ_NiraParts.xml, scale 1.0). The
    # metric variants are scale 1.0; the shifted one (the default) is also
    # coordinate type 2, the frame Nira and Unreal place by (module
    # docstring), where Obj_Metric is the local frame.
    export = export_preset or os.path.join(META, EXPORT_PRESET)
    for f in (tex, unwrap, unwrap_fb, simplify, reproj, export):
        if not os.path.exists(f):
            return dict(rec, status='fail', why=f'missing parameter file {f}')

    rs.cmd('-selectComponent', comp, timeout=1800)

    # 1. Re-texture the high-poly IN PLACE - "the original high-poly textured
    #    model, run it again" (owner, 2026-09-03). It is deliberately NOT
    #    renamed: -calculateTexture edits the model rather than producing a new
    #    one, so renaming would consume the stable identifier and leave a re-run
    #    unable to find its own source.
    #
    #    `_HighPoly_Textured` is the source of record; `_HighPoly_Raw` is only a
    #    fallback. They are not interchangeable - on H2060 the raw mesh carried
    #    MORE triangles than the textured one (c15: 9,706,654 vs 6,767,368),
    #    because texturing applies the unwrap's large-triangle removal.
    hp = f'{comp}_HighPoly_Textured'
    if not rs.select(hp):
        hp = f'{comp}_HighPoly_Raw'
        if not rs.select(hp):
            return dict(rec, status='fail',
                        why=f'neither {comp}_HighPoly_Textured nor _HighPoly_Raw found')
    rec['texture_source'] = hp
    log(f'    [1/5] texturing {hp} at adaptive 4K')
    rs.cmd('-calculateTexture', tex)

    # 2. Decimate.
    seed = f'{comp}_{seed_suffix}'
    start = rs.measure(seed)
    if start is None:
        return dict(rec, status='fail', why=f'could not measure seed {seed}')
    n = passes_for(start, budget)
    rec.update(start_triangles=start, passes=n)
    log(f'    [2/5] decimating {seed}: {start:,} tris -> {n} pass(es), '
        f'predicted {int(start * PASS_RATIO ** n):,}')
    if not rs.select(seed):
        return dict(rec, status='fail', why=f'{seed} vanished before decimation')

    prev = None
    for i in range(1, n + 1):
        rs.cmd('-simplify', simplify)
        if not rs.rename(f'{comp}_Dec{i}'):
            return dict(rec, status='fail', why=f'rename after simplify pass {i} failed')
        rs.cmd('-cleanModel')
        if not rs.rename(f'{comp}_DecC{i}'):
            return dict(rec, status='fail', why=f'rename after clean pass {i} failed')
        # Drop this pass's pre-clean model and the previous pass's survivor, so
        # at most two intermediates are resident. Both deletes are verified, so
        # an already-absent name (if -cleanModel edits in place) is a safe skip.
        rs.delete(f'{comp}_Dec{i}')
        if prev:
            rs.delete(prev)
        prev = f'{comp}_DecC{i}'
        if not rs.select(prev):
            return dict(rec, status='fail', why=f'lost {prev} after pass {i}')
        if i == n or i % 5 == 0:
            _, got = rs.report()
            log(f'      pass {i}/{n}: {got:,} tris')

    final = f'{comp}_Dec500k'
    if prev is None:
        # Already inside budget: clean once so the exported model is still
        # cleaned, and carry it forward under the deliverable name.
        if not rs.select(seed):
            return dict(rec, status='fail', why=f'{seed} vanished')
        rs.cmd('-cleanModel')
    if not rs.rename(final):
        return dict(rec, status='fail', why='could not rename final model')

    # 3/4. Unwrap then bake the high-poly texture onto the decimated mesh.
    #
    # AdaptiveTexelSize can fail outright on a particular mesh. On c5 it
    # returned 0x83000003 in 3 s without advancing the scene revision, three
    # times, at both large-triangle thresholds - and NOTHING downstream
    # complained: the bake then failed with 0x8200001F, and the component
    # exported 417,326 triangles with no texture at all and a .mtl carrying no
    # map_Kd. MaxTexturesCount unwrapped the same mesh in 8 s. So: try the
    # requested style, prove it took, and fall back rather than shipping an
    # untextured deliverable.
    log('    [3/5] unwrapping at adaptive 4K')
    rs.cmd('-unwrap', unwrap)
    if not rs.info().get('unwrap_style'):
        log('      adaptive unwrap did not take - falling back to MaxTexturesCount 4x4096')
        rs.cmd('-unwrap', unwrap_fb)
        style = rs.info().get('unwrap_style')
        if not style:
            return dict(rec, status='fail', why='both unwrap styles failed')
        rec['unwrap_fallback'] = True
    rec['unwrap_style'] = rs.info().get('unwrap_style')
    log(f'    [4/5] reprojecting {hp} -> {final}')
    rs.cmd('-reprojectTexture', hp, final, reproj)

    # 5. Export. -reprojectTexture does not document which of source/result
    #    it leaves selected; Rs.export re-selects the target and proves the
    #    selection before it exports.
    log(f'    [5/5] exporting {comp}.obj')
    out = rs.export(final, obj, export)
    if not out['selected']:
        return dict(rec, status='fail', why=f'lost {final} after reprojection')

    rs.select(final)
    st = rs.info()
    got = st['triangles'] if st['name'] == final else None
    has_obj = out['written']
    rec.update(triangles=got, textured=st['textured'], textures=st['textures'],
               obj=has_obj, obj_bytes=out['bytes'],
               sidecar=bool(out['sidecars']),
               verified=bool(out.get('verified')),
               oracle=out.get('findings', []),
               minutes=round((time.time() - t0) / 60, 1))
    if not has_obj:
        return dict(rec, status='fail', why=f"no OBJ written: {out['why']}")
    # The export oracle's verdict (Rs.export): an OBJ in the wrong frame,
    # or one nothing records the frame of, is not a deliverable however
    # well it measures. NOT .get(..., True): an export record that never
    # met the oracle fails too.
    if not out.get('verified'):
        return dict(rec, status='fail', why=_oracle_why(out))
    if got is None:
        return dict(rec, status='fail', why='could not measure exported model')
    if got > budget:
        return dict(rec, status='fail', why=f'{got:,} tris still over budget')
    # Geometry alone is not a deliverable.
    if not st['textured'] or st['textures'] < 1:
        return dict(rec, status='fail', why='exported model carries no texture')
    return dict(rec, status='ok')


def main(argv=None):
    """drive(), with a refused preflight turned into an exit code.

    The gate refuses in two places: when Rs is built, and at the first
    delegated command, when an app-global pin cannot be handed to the
    instance (it stopped answering between -getStatus and the pin). The
    gate has already logged its findings; this is the process boundary, so
    a refusal becomes the exit code rs_preflight's own command line uses
    (2 blocked, 3 RealityScan absent, 4 asked wrongly) with one ERROR line
    - not a traceback and exit 1, which a scheduler reads as "ran and
    failed", and never 0 whatever the exception carries.
    """
    try:
        return drive(argv)
    except rs_preflight.PreflightError as exc:
        _Stderr.warning('ERROR: %s', exc)
        return exc.exit_code or rs_preflight.EXIT_BLOCKED


def drive(argv=None):
    ap = argparse.ArgumentParser(description=(
        'Decimate every component of the project open in a running '
        'RealityScan instance to a triangle budget and export one OBJ each.'))
    ap.add_argument('--export-dir', required=True,
                    help='folder the decimated OBJ files are written to')
    ap.add_argument('--instance', default=os.environ.get('RS_INSTANCE', 'RS1'),
                    help='name of the running RealityScan instance (default RS1 or RS_INSTANCE)')
    ap.add_argument('--budget', type=int, default=DEFAULT_BUDGET,
                    help='triangles kept per component (default 500000)')
    ap.add_argument('--components', default='',
                    help='comma-separated component names to process (default: all)')
    ap.add_argument('--seed-suffix', default='Simplified_Textured',
                    help='suffix added to the name of each decimated model')
    ap.add_argument('--report', default='',
                    help='where to write the JSON report (default: beside the export)')
    ap.add_argument('--save-every', type=int, default=1,
                    help='save the project after every N components (default 1)')
    ap.add_argument('--crs', default='',
                    help='the CRS of the dive as authority:id, e.g. epsg:32702, '
                         'pinned as project AND output coordinate system. A project '
                         'accumulates a LIST of coordinate systems across cruises and the '
                         'export writes whichever is selected - H2060 exports were labelled '
                         'epsg:32655 (UTM 55N), a leftover, because nothing pinned it. '
                         'Required (here, by a zone-tagged --flight-log, or RS_PROJECT_CRS) '
                         'unless --local-frame.')
    ap.add_argument('--flight-log', default=None,
                    help="the dive's flight log: its nav envelope bounds every type 2 "
                         'offset, and a zone-tagged one also sets the CRS')
    ap.add_argument('--local-frame', action='store_true',
                    help='a campaign that is deliberately NOT georeferenced: export with '
                         'the local-frame ModelExportParamsObj_Metric.xml (coordinate '
                         'type 0), not publishable')
    ap.add_argument('--no-flush-cache', action='store_true',
                    help='do not -clearCache between components. Leave this OFF: the '
                         'cache grew ~8 GB per component on H2060 and took C: from 98 GB '
                         'to 28.5 GB in four components, tripping the disk floor.')
    ap.add_argument('--keep-stale', action='store_true',
                    help='do not delete the superseded *_Simplified_Textured / '
                         '*_HighPoly_Textured models after a verified export')
    args = ap.parse_args(argv)

    # The frame before anything else - before the gate, the instance and
    # the export folder. It used to be a warning ("no --crs given; the
    # export will label itself with whichever coordinate system the project
    # happens to have selected"), and every NA167 export went out in the
    # local frame under a label nothing had chosen. A refusal is exit 1.
    try:
        frame = resolve_frame(crs=args.crs, flight_log=args.flight_log,
                              local_frame=args.local_frame,
                              what='run_decimate')
    except FrameError as exc:
        _Stderr.warning('ERROR: %s Nothing was started.', exc)
        return 1
    # On os.environ before Rs gates: the gate picks this script's export
    # preset by RS_ALLOW_UNPINNED_CRS (rs_preflight.export_frame), and a
    # value left in the shell must not have it check the other frame's.
    apply_frame(frame)
    preset = os.path.join(META, LOCAL_EXPORT_PRESET if frame.local
                          else EXPORT_PRESET)

    exe = rs_exe()
    root = os.path.dirname(os.path.abspath(args.export_dir))
    # Rs gates on construction; this script names its own scope, which puts
    # its presets (the WORKFLOWS row 'run_decimate.py') under the same
    # checks. Before the export folder is created and before -getStatus:
    # a blocked run touches no instance and leaves only the gate's report.
    # A refusal is PreflightError; main() turns it into the exit code.
    rs = Rs(exe, args.instance, os.path.join(root, '_decimate_work'),
            workflow='run_decimate.py')
    rs.frame = frame
    os.makedirs(args.export_dir, exist_ok=True)
    if not rs.alive():
        raise SystemExit(f"instance {args.instance} unreachable - boot it and -load "
                         f"the project first (this script never resets a scene)")

    # Pin the PROJECT and OUTPUT scope before any export, as
    # ExportDeliverables.bat does: the .rsInfo otherwise inherits an
    # arbitrary entry from the project's coordinate-system list, and a type 2
    # offset is computed in the PROJECT system (Nira: project CRS = output
    # CRS).
    if frame.crs:
        rs.cmd('-setProjectCoordinateSystem', frame.crs)
        rs.cmd('-setOutputCoordinateSystem', frame.crs)
        print(f'project and output coordinate system pinned to {frame.crs}',
              flush=True)
    print(f'{frame.describe()} Export preset: {os.path.basename(preset)}',
          flush=True)

    report_path = args.report or os.path.join(root, 'decimate_report.json')
    comps = ([c.strip() for c in args.components.split(',') if c.strip()]
             if args.components.strip() else [f'zone_all_c{i}' for i in range(20)])

    def log(msg):
        print(f'{time.strftime("%H:%M:%S")} {msg}', flush=True)

    results = []
    log(f'=== decimate {len(comps)} component(s) to <= {args.budget:,} triangles ===')

    for idx, comp in enumerate(comps, 1):
        if not rs.alive():
            log(f'[{idx}/{len(comps)}] {comp}: INSTANCE VANISHED - stopping')
            results.append({'component': comp, 'status': 'abort', 'why': 'instance vanished'})
            break
        gb = free_gb(args.export_dir)
        if gb < MIN_FREE_GB:
            log(f'[{idx}/{len(comps)}] {comp}: DISK FLOOR {gb:.1f} GB - stopping')
            results.append({'component': comp, 'status': 'abort',
                            'why': f'only {gb:.1f} GB free'})
            break

        obj = os.path.join(args.export_dir, f'{comp}.obj')
        if os.path.exists(obj) and os.path.getsize(obj) > 0:
            rs.cmd('-selectComponent', comp)
            rs.cmd('-selectModel', f'{comp}_Dec500k')
            st = rs.info()
            if (st['name'] == f'{comp}_Dec500k' and st['triangles'] is not None
                    and st['triangles'] <= args.budget and st['textured']
                    and st['textures'] >= 1):
                # The model is done; the OBJ on disk counts only if the
                # export oracle passes it in THIS run's frame. One written
                # before 2026-10-02 went out with Obj_Metric, the local
                # frame, and would otherwise be skipped as a deliverable.
                verified, findings = rs.verify_on_disk(obj, preset)
                if verified:
                    log(f"[{idx}/{len(comps)}] {comp}: already done "
                        f"({st['triangles']:,} tris, {st['textures']} textures)")
                    results.append({'component': comp, 'status': 'skip',
                                    'triangles': st['triangles'],
                                    'textures': st['textures'],
                                    'verified': True, 'oracle': findings})
                    continue
                # Re-export only: the geometry and texture are verified
                # above, and the seed a full decimation starts from may
                # already be deleted (--keep-stale off).
                log(f'[{idx}/{len(comps)}] {comp}: done, but its OBJ does not '
                    f'verify in this frame - exporting it again with '
                    f'{os.path.basename(preset)}')
                out = rs.export(f'{comp}_Dec500k', obj, preset)
                rec = {'component': comp, 'reexported': True,
                       'triangles': st['triangles'], 'textures': st['textures'],
                       'obj': out['written'], 'obj_bytes': out['bytes'],
                       'verified': bool(out['verified']),
                       'oracle': out['findings']}
                if out['written'] and out['verified']:
                    rec['status'] = 'ok'
                    log('    OK re-exported and verified')
                elif out['written']:
                    rec.update(status='fail', why=_oracle_why(out))
                else:
                    rec.update(status='fail', why=f"no OBJ written: {out['why']}")
                if rec['status'] != 'ok':
                    log(f"    FAIL: {rec['why']}")
                results.append(rec)
                continue

        log(f'[{idx}/{len(comps)}] {comp} ({gb:.0f} GB free)')
        try:
            rec = decimate(rs, comp, args.seed_suffix, args.budget,
                           args.export_dir, log, export_preset=preset)
        except subprocess.TimeoutExpired as exc:
            rec = {'component': comp, 'status': 'fail', 'why': f'timeout: {exc}'}
        results.append(rec)
        if rec['status'] == 'ok':
            log(f"    OK {rec['triangles']:,} tris, "
                f"{rec['obj_bytes'] / 2**20:.0f} MB OBJ, {rec['minutes']} min")
            if not args.keep_stale:
                # Only the superseded low-poly is stale. The high-poly was
                # re-textured in place at 4K and is the reprojection source of
                # record - deleting it would throw away the very thing the new
                # bake came from.
                rec['stale_deleted'] = rs.delete(f'{comp}_Simplified_Textured')
        else:
            log(f"    FAIL: {rec.get('why')}")

        if args.save_every and idx % args.save_every == 0:
            rs.cmd('-save')
            log('    project saved')

        # Flush the cache between components. RealityScan PERSISTS
        # appCacheCustomLocation across instances, so the cache may not be where
        # this boot put it - measure free space rather than a directory.
        # -clearCache was unreliable during MODELLING (148 GB -> 90.6 GB once);
        # for this texture/simplify workload it took 62 GB -> 5.5 MB, so it is
        # used here but still verified rather than trusted.
        if not args.no_flush_cache:
            before = free_gb(args.export_dir)
            rs.cmd('-clearCache', timeout=3600)
            after = free_gb(args.export_dir)
            log(f'    cache flush: {before:.0f} -> {after:.0f} GB free '
                f'({after - before:+.0f} GB)')
            if after < MIN_FREE_GB:
                log(f'    WARNING: still under the {MIN_FREE_GB} GB floor after a '
                    f'flush - the next component will abort')
        with open(report_path, 'w', encoding='utf-8') as fh:
            json.dump({'budget': args.budget, 'models': results}, fh, indent=2)

    rs.cmd('-save')
    with open(report_path, 'w', encoding='utf-8') as fh:
        json.dump({'budget': args.budget, 'crs': frame.crs,
                   'frame': 'local' if frame.local else 'georeferenced',
                   'export_preset': os.path.basename(preset),
                   'models': results}, fh, indent=2)

    ok = [r for r in results if r.get('status') in ('ok', 'skip')]
    log(f'=== {len(ok)}/{len(comps)} at or under {args.budget:,} triangles ===')
    for r in results:
        if r.get('status') not in ('ok', 'skip'):
            log(f"  {r['component']}: {r.get('status')} - {r.get('why', '')}")
    log(f'report: {report_path}')
    return 0 if len(ok) == len(comps) else 1


if __name__ == '__main__':
    sys.exit(main())
