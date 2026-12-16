#!/usr/bin/env python3
"""WildScan portal tests: RC_Main's interaction, preserved.

The portal contract under test:
    - raw-data auto-detection (videos, nav, imagery) feeding prefills
    - stage checkbox with resume-aware pre-selection
    - RC_Main's question order and disable_when_module_active semantics
    - last-run answers becoming the next session's defaults
    - command assembly: one main.py invocation for the chain (in-process
      hand-off preserved - the portal never changes data handling), post
      stages as separate gated commands

Run:  py -3.13 -m pytest testing/test_wildscan.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, REPO_ROOT)

pytest.importorskip("textual")

import wildscan.session as session_mod  # noqa: E402
from wildscan.session import (Session, build_commands, build_questions,  # noqa: E402
                              default_enabled, scan_raw_data)
from wildscan.workspace import Workspace  # noqa: E402


class FakeStore:
    """SettingsStore stand-in so tests never touch the repo's rs_settings."""

    def __init__(self):
        self.data = {}

    def get(self, section, key, fallback=None):
        return self.data.get(section, {}).get(key, fallback)

    def set(self, section, key, value):
        self.data.setdefault(section, {})[key] = value


@pytest.fixture
def store(monkeypatch):
    fake = FakeStore()
    monkeypatch.setattr(session_mod, "_settings", lambda: fake)
    return fake


def make_workspace(tmp_path, *, stage: str) -> Workspace:
    """A results root advanced through the pipeline up to `stage`."""
    ws = tmp_path / "cruise"
    order = ["empty", "extract", "georeference", "batch", "align",
             "merge", "model", "export"]
    upto = order.index(stage)
    if upto >= 1:
        raw = ws / "raw_images"
        raw.mkdir(parents=True)
        for i in range(4):
            (raw / f"img_{i:03d}.jpg").write_bytes(b"j")
    if upto >= 2:
        # Cover ALL four images: the census's coverage rule (2026-08-07,
        # workspace_census._detect_georeference) reports 'partial' when the
        # log covers under half of raw_images - a 1-row log here made the
        # 'georeference is done' premise of the resume tests false. The
        # rule is deliberate (silence-is-not-success); the fixture was
        # stale, dormant while textual was uninstalled on this box.
        (ws / "raw_images" / "flight_log_4Q_UTM.txt").write_text(
            "filename;X (East);Y (North);Alt\n"
            + "".join(f"img_{i:03d}.jpg;1;2;3\n" for i in range(4)),
            encoding="utf-8")
    if upto >= 3:
        for zone in ("zone_1", "zone_2"):
            z = ws / "batched_images_by_zone" / zone
            z.mkdir(parents=True)
            (z / "a.jpg").write_bytes(b"j")
            (z / "flight_log_4Q_UTM.txt").write_text(
                "filename;X (East);Y (North);Alt\n", encoding="utf-8")
        (ws / "batched_images_by_zone" / "batch_inputs.json").write_text(
            "{}", encoding="utf-8")
    if upto >= 4:
        for zone, comps in (("zone_1", 2), ("zone_2", 1)):
            z = ws / "aligned_components" / zone
            z.mkdir(parents=True)
            for c in range(comps):
                name = f"{zone}_c{c}"
                (z / f"{name}.rsalign").write_bytes(b"r")
                (z / f"{name}.rsalign.manifest.json").write_text(json.dumps({
                    "schema": 1, "zone": zone, "component": name,
                    "rsalign": str(z / f"{name}.rsalign"),
                    "camera_count": 100 + c, "images": ["a.jpg"],
                    "bbox_utm": [0, 0, 10, 10]}), encoding="utf-8")
    if upto >= 5:
        m = ws / "final_assembly"
        (m / "assembly").mkdir(parents=True)
        (m / "assembly" / "Assembly.rsproj").write_bytes(b"p")
        (m / "EVALUATION_READY.txt").write_text("READY", encoding="utf-8")
        (m / "merge_report.json").write_text(json.dumps({
            "input_scales": {},
            "clusters": [{"cluster": "cluster_0", "final_components": [
                {"key": "zone_1/zone_1_c0", "camera_count": 100},
                {"key": "zone_2/zone_2_c0", "camera_count": 100}]}],
        }), encoding="utf-8")
    if upto >= 6:
        (ws / "fused_models_report.json").write_text(json.dumps({
            "components": [
                {"component": "zone_1_c0", "success": True},
                {"component": "zone_2_c0", "success": True}]}),
            encoding="utf-8")
    if upto >= 7:
        for comp in ("zone_1_c0", "zone_2_c0"):
            d = ws / "exports" / comp / "obj"
            d.mkdir(parents=True)
            (d / f"{comp}.obj").write_bytes(b"o")
    return Workspace(ws)


def make_raw_data(tmp_path):
    raw = tmp_path / "cruise_data"
    (raw / "video").mkdir(parents=True)
    (raw / "nav").mkdir()
    (raw / "video" / "dive_A.mov").write_bytes(b"v")
    (raw / "video" / "dive_B.mov").write_bytes(b"v")
    (raw / "nav" / "H2024_final_datatable.csv").write_text("t,x,y\n",
                                                           encoding="utf-8")
    (raw / "nav" / "raw_nav.csv").write_text("t,x,y\n", encoding="utf-8")
    return raw


# -------------------------------------------------------------- detection

def test_raw_data_scan_finds_video_nav_imagery(tmp_path):
    raw = make_raw_data(tmp_path)
    (raw / "stills").mkdir()
    (raw / "stills" / "a.jpg").write_bytes(b"j")
    scan = scan_raw_data(raw)
    assert len(scan.videos) == 2
    assert scan.nav_files[0].name == "H2024_final_datatable.csv", (
        "final_datatable must be preferred, mirroring geoall")
    assert scan.image_count == 1


def test_resume_aware_stage_preselection(tmp_path):
    ws = make_workspace(tmp_path, stage="align")
    enabled = default_enabled(ws)
    for done in ("extract", "georeference", "batch", "align"):
        assert done not in enabled, f"{done} is done - must start unticked"
    for todo in ("merge", "model", "export", "publish"):
        assert todo in enabled


# -------------------------------------------------------------- questions

def _session(tmp_path, enabled, data=None) -> Session:
    s = Session(expedition="NA156", dive="H2024",
                cruise_folder=str(data) if data else "",
                results_root=str(tmp_path / "results"))
    s.enabled = enabled
    return s


def test_questions_follow_module_order_and_use_descriptions(tmp_path):
    s = _session(tmp_path, ["extract", "georeference"],
                 make_raw_data(tmp_path))
    qs = [q for q in build_questions(s, scan_raw_data(s.cruise_folder))
          if q.stage != "cameras"]
    stages = [q.stage for q in qs]
    assert stages == sorted(stages, key=["extract", "georeference"].index), (
        "questions must arrive in module order (RC_Main)")
    video = next(q for q in qs if q.arg == "i_input")
    assert video.required and video.kind == "file"
    assert "video" in video.prompt.lower(), (
        "the prompt is the parameter's own description")


def test_detection_prefills_the_answers(tmp_path):
    raw = make_raw_data(tmp_path)
    s = _session(tmp_path, ["extract", "georeference"], raw)
    qs = build_questions(s, scan_raw_data(raw))
    video = next(q for q in qs if q.arg == "i_input")
    assert video.default == str(raw / "video" / "dive_A.mov")
    nav = next(q for q in qs if q.arg == "g_flight_log")
    assert nav.default == str(raw / "nav" / "H2024_final_datatable.csv")


def test_explicit_lines_beat_the_cruise_scan(tmp_path):
    """The separate Raw Images / Video / Processed Data lines take priority
    over anything found by scanning the cruise folder."""
    raw = make_raw_data(tmp_path)
    stills = tmp_path / "stills"
    stills.mkdir()
    (stills / "Z231_0001.jpg").write_bytes(b"j")
    other_video = tmp_path / "special.mov"
    other_video.write_bytes(b"v")
    processed = tmp_path / "processed"
    processed.mkdir()
    (processed / "H2024_final_datatable.csv").write_text("t,x,y\n",
                                                         encoding="utf-8")
    s = _session(tmp_path, ["extract"], raw)
    s.video_path = str(other_video)
    qs = build_questions(s, scan_raw_data(raw))
    assert next(q for q in qs if q.arg == "i_input").default == str(other_video)

    # georeference WITHOUT extract enabled: its input question is asked (an
    # enabled extract would answer it in-process - RC_Main semantics) and the
    # explicit lines win the prefills.
    s2 = _session(tmp_path, ["georeference"], raw)
    s2.raw_images_dir = str(stills)
    s2.processed_data = str(processed)
    qs2 = build_questions(s2, scan_raw_data(raw))
    assert next(q for q in qs2 if q.arg == "g_input").default == str(stills)
    assert next(q for q in qs2 if q.arg == "g_flight_log").default == \
        str(processed / "H2024_final_datatable.csv"), (
        "Processed Data's ROVDataConcat output must win the nav prefill")


def test_camera_parsing_recognises_registry_families(tmp_path):
    from wildscan.session import scan_cameras
    stills = tmp_path / "stills"
    stills.mkdir()
    (stills / "P231C0001_x.jpg").write_bytes(b"j")   # WCA Port - known
    (stills / "C231C0002_x.jpg").write_bytes(b"j")   # WCA Cinema - known
    (stills / "U9990001_x.jpg").write_bytes(b"j")    # Upper - NOT in registry
    scan = scan_cameras(stills)
    assert "wca_port" in scan.known and "wca_cinema" in scan.known
    assert "u" in scan.unknown, "unrecognised prefixes must surface"


def test_unknown_camera_asks_name_lever_and_tilt(tmp_path):
    """Owner directive: unknown camera string -> ask official name; lever
    and tilt MUST be asked; the letter table suggests the official name."""
    stills = tmp_path / "stills"
    stills.mkdir()
    (stills / "U9990001_x.jpg").write_bytes(b"j")
    s = _session(tmp_path, ["georeference"])
    s.raw_images_dir = str(stills)
    qs = build_questions(s, scan_raw_data(""))
    cam_qs = {q.arg: q for q in qs if q.stage == "cameras"}
    assert "cam_u_name" in cam_qs and cam_qs["cam_u_name"].required
    assert cam_qs["cam_u_name"].default == "Upper (fisheye; 16mm)", (
        "the owner's letter table must suggest the official name")
    assert "cam_u_lever" in cam_qs and cam_qs["cam_u_lever"].required
    assert "cam_u_tilt" in cam_qs and cam_qs["cam_u_tilt"].required


def test_known_cameras_ask_nothing(tmp_path):
    stills = tmp_path / "stills"
    stills.mkdir()
    (stills / "P231C0001_x.jpg").write_bytes(b"j")
    s = _session(tmp_path, ["georeference"])
    s.raw_images_dir = str(stills)
    qs = build_questions(s, scan_raw_data(""))
    assert not [q for q in qs if q.stage == "cameras"], (
        "recognised families have priors on file - no questions")


def test_camera_answers_never_reach_main_py(tmp_path):
    s = _session(tmp_path, ["georeference"])
    s.answers = {"g_input": "D:/x", "cam_u_name": "Upper (fisheye; 16mm)",
                 "cam_u_lever": "1.0/0.0/1.0", "cam_u_tilt": "45"}
    chain = build_commands(s)[0]
    argv = " ".join(chain.argv)
    assert "--g_input" in argv
    assert "cam_u" not in argv, (
        "camera records are portal data, not pipeline arguments")


def test_disable_when_module_active_suppresses_redundant_questions(tmp_path):
    """RC_Main semantics: an enabled upstream module answers for you."""
    with_batch = _session(tmp_path, ["batch", "align"])
    qs = {q.arg for q in build_questions(with_batch, scan_raw_data(""))}
    assert "r_input" not in qs, "Batch Directory hands alignment its input"
    assert "r_flight_log" not in qs

    align_alone = _session(tmp_path, ["align"])
    qs = {q.arg for q in build_questions(align_alone, scan_raw_data(""))}
    assert "r_input" in qs, "without batch, alignment must ask"


def test_last_run_answers_are_the_new_defaults(tmp_path, store):
    s = _session(tmp_path, ["extract"])
    s.answers["i_output_fpm"] = "2.5"
    session_mod.save_last_run(s)
    reloaded = session_mod.default_session()
    assert reloaded.expedition == "NA156"
    assert reloaded.dive == "H2024"
    assert reloaded.answers.get("i_output_fpm") == "2.5"
    qs = build_questions(_session_with_answers(tmp_path, reloaded.answers),
                         scan_raw_data(""))
    fpm = next(q for q in qs if q.arg == "i_output_fpm")
    assert fpm.default == "2.5", "the last run must prefill the next"


def _session_with_answers(tmp_path, answers) -> Session:
    s = _session(tmp_path, ["extract"])
    s.answers = dict(answers)
    return s


# --------------------------------------------------------------- commands

def test_chain_runs_as_one_invocation_preserving_handoff(tmp_path):
    s = _session(tmp_path, ["georeference", "batch", "align"])
    s.answers = {"g_input": "D:/x", "g_flight_log": "D:/nav.csv"}
    commands = build_commands(s)
    chain = commands[0]
    assert chain.env["RS_MODULES"] == (
        "Georeference Images,Batch Directory,RealityScan Alignment"), (
        "chained modules MUST share one main.py process - the in-process "
        "hand-off is the pipeline's current data handling")
    argv = " ".join(chain.argv)
    assert "--g_input D:/x" in argv
    assert "--r_model_generate false" in argv, "model flags forced off"
    assert chain.needs_realityscan


def test_post_stages_are_separate_gated_commands(tmp_path):
    s = _session(tmp_path, ["merge", "model", "export", "publish"])
    commands = build_commands(s)
    assert [c.stage for c in commands] == [
        "Merge Components", "Generate Models", "Export Deliverables",
        "Publish (Cesium / Nira)"]
    merge = " ".join(commands[0].argv)
    assert "--pair_gate overlap" in merge
    assert "--loss_tolerance 0.0025" in merge
    assert "--scale_gate true" in merge


def test_export_runs_through_the_python_driver(tmp_path):
    """Hard rule 1: every RealityScan launch goes through RealityScanCLI.
    The export stage used to Popen the .bat via raw ["cmd","/c",...] - no
    lock, no marker hygiene, no verified shutdown, and the booted GUI
    inherited the runner's stdout pipe (WINDOWS TRAP 2026-08-07)."""
    ws = make_workspace(tmp_path, stage="model")
    s = _session(tmp_path, ["export"])
    s.results_root = str(ws.root)
    export = build_commands(s)[0]
    assert export.stage == "Export Deliverables"
    assert export.needs_realityscan
    assert "cmd" not in export.argv, "raw cmd /c launches are banned"
    assert export.argv[0] == sys.executable
    assert export.argv[1].endswith("export_deliverables.py")
    joined = " ".join(export.argv)
    assert "--project" in joined
    assert str(ws.assembly_project()) in export.argv
    assert str(ws.exports) in export.argv
    assert str(ws.exports / "components.names") in export.argv
    assert str(ws.root / "logs") in export.argv, (
        "driver logs belong in the workspace logs/ dir like every stage")
    assert export.env.get("PYTHONIOENCODING") == "utf-8"


def test_export_driver_goes_through_the_execution_layer(tmp_path, monkeypatch):
    """run_export must delegate to RealityScanCLI.run_batch_script with the
    .bat's own three-argument contract - never spawn cmd itself."""
    from modules import export_deliverables as ed

    calls = {}

    class FakeCLI:
        def __init__(self, logger, settings=None, instance_name=None):
            pass

        def run_batch_script(self, script_name, args, log_dir, **kwargs):
            calls["script"] = script_name
            calls["args"] = list(args)
            calls["log_dir"] = log_dir

            class R:
                success = True
            return R()

    monkeypatch.setattr(ed, "RealityScanCLI", FakeCLI)
    # Keep the test hermetic: run_export overlays realityscan_env onto
    # os.environ (env wins in production); a real overlay would leak
    # RS_* into every later test in this process.
    monkeypatch.setattr(ed, "realityscan_env", lambda store: {})

    project = tmp_path / "Assembly.rsproj"
    project.write_bytes(b"p")
    exports = tmp_path / "exports"
    exports.mkdir()
    names = exports / "components.names"
    names.write_text("zone_1_c0\n", encoding="utf-8")

    res = ed.run_export(str(project), str(exports), str(names),
                        settings=FakeStore())
    assert res.success
    assert calls["script"] == "ExportDeliverables.bat"
    assert calls["args"] == [str(project), str(exports), str(names)], (
        "argument order is the .bat contract: project, out dir, name list")
    assert calls["log_dir"] == str(tmp_path / "logs"), (
        "default log dir is <exports parent>/logs - the workspace logs/")


def test_publish_defaults_to_dry_run_without_credentials(tmp_path, monkeypatch):
    monkeypatch.delenv("CESIUM_ION_TOKEN", raising=False)
    monkeypatch.delenv("NIRACLIENT_DIR", raising=False)
    s = _session(tmp_path, ["publish"])
    publish = build_commands(s)[0]
    assert "--dry-run" in publish.argv


# ---------------------------------------------------------------- census

def test_empty_workspace_is_all_pending(tmp_path):
    ws = Workspace(tmp_path / "nowhere")
    assert all(s.status == "pending" for s in ws.detect().values())


def test_batch_without_fingerprint_is_partial(tmp_path):
    ws = make_workspace(tmp_path, stage="batch")
    (ws.batched / "batch_inputs.json").unlink()
    assert ws.detect()["batch"].status == "partial", (
        "unknown provenance must never read as done - the "
        "12,679-vs-9,834 blend incident is what this glyph exists for")


def test_merge_without_gate_is_partial(tmp_path):
    ws = make_workspace(tmp_path, stage="merge")
    (ws.latest_merge() / "EVALUATION_READY.txt").unlink()
    assert ws.detect()["merge"].status == "partial"


def test_components_join_scale_models_exports(tmp_path):
    ws = make_workspace(tmp_path, stage="export")
    comps = {c.key: c for c in ws.components()}
    assert comps["zone_1_c0"].modelled
    assert comps["zone_1_c0"].exported == ["obj"]


# ------------------------------------------------------------- app smoke

def test_portal_walks_session_to_stage_pick(tmp_path, store):
    from wildscan.app import StagePickScreen, WildScanApp

    results = tmp_path / "results"

    async def drive():
        app = WildScanApp()
        async with app.run_test(size=(120, 50)) as pilot:
            await pilot.pause()
            screen = app.screen
            screen.query_one("#s-expedition").value = "NA156"
            screen.query_one("#s-dive").value = "H2024"
            screen.query_one("#s-results").value = str(results)
            await pilot.pause()
            await pilot.click("#s-continue")
            await pilot.pause()
            assert isinstance(app.screen, StagePickScreen)
            picker = app.screen.query_one("#stage-pick")
            assert picker.option_count == 9
            assert results.is_dir(), "the results root must be auto-created"
    asyncio.run(drive())


# ---------------------------------------------------- run screen: preflight
# The mapping, the scope and the plan are tested without textual in
# test_wildscan_preflight.py. Here the RunScreen is driven for real: what
# it shows, and whether the first stage starts.

class RunHarness:
    """A RunScreen with no child process and no look at this machine:
    rs_preflight.check answers from `findings`, CommandRunner.start only
    records the stage it was asked to launch."""

    def __init__(self, monkeypatch, tmp_path):
        from modules import rs_preflight
        from wildscan import app as app_mod
        self.rs_preflight = rs_preflight
        self.app_mod = app_mod
        self.results = tmp_path / "results"
        self.findings = []
        self.asked = []
        self.started = []
        self.real_check = rs_preflight.check
        monkeypatch.setattr(rs_preflight, "check", self.check)
        monkeypatch.setattr(
            app_mod.CommandRunner, "start",
            lambda runner, plan: self.started.append(plan.stage))

    def finding(self, severity, code, subject="Preset.xml"):
        return self.rs_preflight.Finding(
            self.rs_preflight.TIER_PARAMS, severity, subject, code,
            f"{code} on {subject}: a sentence long enough that the log "
            "has to fold it before it reaches the part that matters, "
            "which is the last one. Do the named thing next.")

    def check(self, workflow=None, params=None, **kwargs):
        self.asked.append(list(workflow))
        return self.rs_preflight.Report(
            operation="check", scope="workflow", workflows=tuple(workflow),
            mode=kwargs["mode"], policy="auto", exe="C:/RS/RealityScan.exe",
            install_dir="C:/RS", metadata_dir="C:/MD", build="2.2.0.119430",
            params=(), findings=list(self.findings), pins=[],
            stamp="2026-10-02_00-00-00")

    def run(self, enabled, script=None):
        """Open the portal, push a RunScreen for `enabled`, hand the
        mounted screen to `script(pilot, screen)`; returns what the screen
        showed when the script was done."""
        shown = {}

        async def drive():
            app = self.app_mod.WildScanApp(str(self.results))
            async with app.run_test(size=(140, 50)) as pilot:
                await pilot.pause()
                app.session.enabled = list(enabled)
                screen = self.app_mod.RunScreen()
                await app.push_screen(screen)
                await pilot.pause()
                if script is not None:
                    await script(pilot, screen)
                    await pilot.pause()
                log = screen.query_one("#r-log")
                # The log folds a finding over several lines; unfolded
                # again here so a test can look for the whole sentence.
                shown["log"] = " ".join(
                    " ".join(strip.text for strip in log.lines).split())
                shown["title"] = str(screen.query_one("#r-title").content)
                shown["gate"] = str(screen.query_one("#r-gate").content)
                button = screen.query_one("#r-continue")
                shown["button"] = (str(button.label), button.disabled)
                shown["current"] = screen.current
                shown["step"] = str(screen.query_one("#r-step").content)
                shown["hint"] = str(screen.query_one("#next-hint").content)
                shown["buttons"] = {
                    b: (str(screen.query_one(f"#{b}").label),
                        screen.query_one(f"#{b}").disabled)
                    for b in ("r-continue", "r-retry", "r-skip", "r-stop")}
                shown["log_path"] = screen.log_path
                shown["blocked"] = screen.preflight_blocked
        asyncio.run(drive())
        return shown


@pytest.fixture
def harness(monkeypatch, tmp_path, store):
    return RunHarness(monkeypatch, tmp_path)


def test_a_preflight_block_stops_the_run_on_the_run_screen(harness,
                                                           preflight_on):
    """The launchers would refuse the stage anyway - after whatever ran
    before it. The screen says so before anything starts, with the whole
    message (it ends with what to do) readable."""
    block = harness.finding("BLOCK", "params-missing",
                            "ModelExportParamsFBX_Parts.xml")
    harness.findings = [block, harness.finding("WARN", "universe-missing")]

    async def press_enter(pilot, screen):
        await pilot.press("enter")

    shown = harness.run(["align", "export"], press_enter)
    assert harness.started == [], "a blocked run must start nothing"
    assert shown["current"] == -1 and shown["blocked"]
    assert "BLOCKED" in shown["title"]
    assert "1 problem(s)" in shown["gate"]
    assert "check again" in shown["gate"]
    assert f"[BLOCK] params-xml {block.subject}: {block.message}" \
        in shown["log"]
    assert "[WARN] params-xml Preset.xml: universe-missing" in shown["log"]
    # Runnable as printed: from the repo, with this interpreter (#27).
    assert "Full report (run in a terminal):" in shown["log"]
    assert f'cd /d "{harness.app_mod.REPO}" && "{sys.executable}" ' \
        "-m modules.rs_preflight --check --workflow " \
        "AlignZone.bat --workflow ExportDeliverables.bat" in shown["log"]
    assert shown["button"] == ("Check again", False)
    assert shown["step"].startswith("Step 1 of 6")
    assert shown["hint"].startswith("What happens next:")
    scope = ["AlignZone.bat", "ExportDeliverables.bat"]
    assert harness.asked == [scope, scope], (
        "enter on a blocked screen is a new check, never a way past it")


def test_fixable_and_warnings_are_shown_and_the_run_proceeds(harness,
                                                             preflight_on):
    """FIXABLE is what the launchers' gate repairs before the stage
    starts: shown, not a block."""
    drift = harness.finding("FIXABLE", "params-drift",
                            "Unwrapping_Simplified_4x8k.xml")
    harness.findings = [drift, harness.finding("WARN", "universe-missing"),
                        harness.finding("OK", "params", "Fine.xml")]
    shown = harness.run(["merge", "model"])
    assert harness.asked == [["MergeZoneComponents.bat", "GenerateModel.bat",
                              "SaveProjectCopy.bat"]]
    assert harness.started == ["Merge Components"]
    assert shown["current"] == 0 and not shown["blocked"]
    assert shown["title"].startswith("Stage 1 of 2")
    assert shown["step"].startswith("Step 3 of 6 - Run")
    assert shown["buttons"]["r-stop"] == ("Stop", False)
    assert "preflight: OK (0 BLOCK, 1 FIXABLE, 1 WARN, 1 OK)" in shown["log"]
    assert f"[FIXABLE] params-xml {drift.subject}: {drift.message}" \
        in shown["log"]
    assert "[WARN] params-xml Preset.xml: universe-missing" in shown["log"]
    assert "Fine.xml" not in shown["log"], "OK findings are counted only"
    assert shown["button"] == ("Continue", True)


def test_a_blocked_run_starts_once_a_new_check_passes(harness, preflight_on):
    harness.findings = [harness.finding("BLOCK", "never-launched")]

    async def fix_then_continue(pilot, screen):
        assert harness.started == []
        harness.findings = []
        await pilot.click("#r-continue")

    shown = harness.run(["align"], fix_then_continue)
    assert len(harness.asked) == 2
    assert harness.started == ["RealityScan Alignment"]
    assert not shown["blocked"] and shown["current"] == 0
    assert shown["title"].startswith("Stage 1 of 1")
    assert shown["gate"] == ""
    assert shown["button"] == ("Continue", True)


def test_a_disabled_stage_is_not_checked_on_the_run_screen(harness,
                                                          preflight_on):
    harness.run(["batch", "align"])
    assert harness.asked == [["AlignZone.bat"]]
    assert harness.started == ["Batch Directory + RealityScan Alignment"]


def test_a_run_that_never_starts_realityscan_is_started_unasked(
        harness, preflight_on):
    harness.findings = [harness.finding("BLOCK", "realityscan-absent")]
    shown = harness.run(["publish"])
    assert harness.asked == []
    assert harness.started == ["Publish (Cesium / Nira)"]
    assert "preflight: not needed" in shown["log"]


def test_the_run_screen_opens_on_a_machine_without_realityscan(
        harness, monkeypatch, tmp_path, preflight_on):
    """The REAL check against an executable that is not there (synthetic
    registry, empty Metadata): a finding on the screen, not a traceback -
    the portal has to stay usable where RealityScan cannot run."""
    def absent(workflow=None, params=None, **kwargs):
        return harness.real_check(
            workflow, params, exe=str(tmp_path / "RealityScan.exe"),
            metadata_dir=str(tmp_path / "no_metadata"),
            registry_reader=lambda name: None, **kwargs)
    monkeypatch.setattr(harness.rs_preflight, "check", absent)
    harness.rs_preflight.clear_cache()
    shown = harness.run(["align"])
    harness.rs_preflight.clear_cache()
    assert harness.started == []
    assert shown["blocked"] and "BLOCKED" in shown["title"]
    assert "preflight: REALITYSCAN ABSENT" in shown["log"]
    assert "[BLOCK] install RealityScan.exe: " in shown["log"]
    assert "Install RealityScan 2.2" in shown["log"]


def test_a_bypassed_gate_is_said_on_the_run_screen(harness):
    """RS_PREFLIGHT=off - the suite-wide setting, used here on purpose.
    The launchers will not gate, so nothing is checked; the screen says
    that instead of looking like a clean preflight, and the run starts."""
    assert os.environ.get("RS_PREFLIGHT") == "off"
    harness.findings = [harness.finding("BLOCK", "params-missing")]
    shown = harness.run(["align"])
    assert harness.asked == []
    assert harness.started == ["RealityScan Alignment"]
    assert "preflight: BYPASSED" in shown["log"]
    assert "[WARN] gate RS_PREFLIGHT: RS_PREFLIGHT=off" in shown["log"]
    assert "NOTHING was verified" in shown["log"]


@pytest.mark.parametrize("code,says", [
    (2, "the RealityScan preflight blocked it"),
    (3, "RealityScan was not found"),
    (4, "the RealityScan preflight was asked wrongly"),
    (1, None), (5, None)])
def test_a_stage_the_gate_refused_is_not_called_a_failed_stage(harness, code,
                                                               says):
    """main.py and the stage drivers exit 2, 3 or 4 when the preflight
    refuses - at their start, or at a launch hours in - and 1 when a stage
    ran and failed. One "Stage failed" for both sends the operator through
    the output looking for a failure when nothing was started."""
    from wildscan.runner import RunFinished

    async def stage_exits(pilot, screen):
        screen.on_run_finished(RunFinished(code))

    shown = harness.run(["align"], stage_exits)
    assert f"stage finished with exit code {code}" in shown["log"]
    # Continue no longer exists on a failure: the three choices do.
    assert shown["button"] == ("Continue", True)
    assert shown["buttons"]["r-retry"] == ("Retry stage", False)
    assert shown["buttons"]["r-skip"] == ("Skip stage", False)
    assert shown["buttons"]["r-stop"] == ("Stop run", False)
    assert "R - Retry stage: run this same stage again." in shown["gate"]
    assert "later stages then run on this stage's missing output" \
        in shown["gate"]
    assert "X - Stop run: end the run here." in shown["gate"]
    assert "Continue" not in shown["gate"]
    assert "retry the NEXT" not in shown["gate"]
    assert str(shown["log_path"]) in shown["gate"]
    if says is None:
        assert shown["gate"].startswith("FAILED - RealityScan Alignment "
                                        f"ended with exit code {code}")
    else:
        assert shown["gate"].startswith("REFUSED - nothing ran")
        assert f"exit code {code} means {says}" in shown["gate"]
        assert "log above" in shown["gate"]
    assert {code: reason for code, reason
            in harness.app_mod.PREFLIGHT_REFUSALS.items()} == {
        harness.rs_preflight.EXIT_BLOCKED:
            "the RealityScan preflight blocked it",
        harness.rs_preflight.EXIT_ABSENT: "RealityScan was not found",
        harness.rs_preflight.EXIT_USAGE:
            "the RealityScan preflight was asked wrongly"}


# ------------------------------------------- run screen: failure and stop
# UX audit 2026-10-06 #1-#4: a failure offers Retry (same stage) / Skip /
# Stop, the end of the run counts failures, Stop asks first, and a launch
# that fails says why and offers Try again.

def _finish(code):
    from wildscan.runner import RunFinished
    return RunFinished(code)


def test_retry_reruns_the_same_stage(harness):
    async def fail_then_retry(pilot, screen):
        screen.on_run_finished(_finish(1))
        await pilot.press("r")

    shown = harness.run(["merge", "model"], fail_then_retry)
    assert harness.started == ["Merge Components", "Merge Components"]
    assert shown["current"] == 0
    assert shown["title"].startswith("Stage 1 of 2: Merge Components")


def test_skip_advances_and_the_end_counts_the_failure(harness):
    async def fail_skip_then_succeed(pilot, screen):
        screen.on_run_finished(_finish(1))
        await pilot.press("s")
        screen.on_run_finished(_finish(0))

    shown = harness.run(["merge", "model"], fail_skip_then_succeed)
    assert harness.started == ["Merge Components", "Generate Models"]
    assert "later stages run without its output" in shown["log"]
    assert shown["title"] == "Finished with 1 failed / 0 skipped stages"
    assert "FAILED (did not finish): Merge Components" in shown["gate"]
    assert "Step 4 - Verify" in shown["gate"]


def test_stop_at_the_failure_gate_ends_the_run(harness):
    async def fail_then_stop(pilot, screen):
        screen.on_run_finished(_finish(2))
        await pilot.press("x")

    shown = harness.run(["merge", "model"], fail_then_stop)
    assert harness.started == ["Merge Components"]
    assert shown["title"] == "Finished with 1 failed / 1 skipped stages"
    assert "NOT RUN (skipped): Generate Models" in shown["gate"]
    assert all(disabled for _, disabled in shown["buttons"].values())


def test_green_only_when_every_stage_succeeded(harness):
    seen = {}

    async def both_succeed(pilot, screen):
        screen.on_run_finished(_finish(0))
        seen["gate"] = str(screen.query_one("#r-gate").content)
        await pilot.press("enter")
        screen.on_run_finished(_finish(0))
        title = screen.query_one("#r-title").content
        seen["styles"] = [str(span.style) for span in title.spans] + [
            str(title.style)]

    shown = harness.run(["merge", "model"], both_succeed)
    assert "Press Enter to start the next stage: Generate Models" \
        in seen["gate"]
    assert shown["title"] == "All 2 stages finished"
    assert harness.app_mod.OK in seen["styles"]
    assert "Exit codes are not proof" in shown["gate"]


def test_stop_asks_first_and_says_realityscan_keeps_working(harness,
                                                            monkeypatch):
    state = {"running": True, "terminated": 0}
    monkeypatch.setattr(harness.app_mod.CommandRunner, "running",
                        property(lambda runner: state["running"]))

    def terminate(runner):
        state["terminated"] += 1
    monkeypatch.setattr(harness.app_mod.CommandRunner, "terminate",
                        terminate)
    seen = {}

    async def stop_after_two_refusals(pilot, screen):
        await pilot.press("x")
        seen["question"] = str(screen.query_one("#r-gate").content)
        await pilot.press("n")
        seen["after_n"] = (state["terminated"],
                           str(screen.query_one("#r-gate").content))
        await pilot.press("x")
        await pilot.press("enter")         # the default answer is N
        seen["after_enter"] = state["terminated"]
        await pilot.press("x")
        await pilot.press("y")
        seen["after_y"] = state["terminated"]
        state["running"] = False
        screen.on_run_finished(_finish(1))

    shown = harness.run(["merge", "model"], stop_after_two_refusals)
    assert seen["question"] == (
        "Stop the run? RealityScan keeps working on its current command "
        "until it finishes; nothing is saved by stopping. y/N")
    assert seen["after_n"][0] == 0 and "Not stopped" in seen["after_n"][1]
    assert seen["after_enter"] == 0
    assert seen["after_y"] == 1
    assert harness.started == ["Merge Components"]
    assert shown["title"] == "Finished with 1 failed / 1 skipped stages"
    assert "You stopped the run." in shown["gate"]
    assert "nothing is saved by stopping" in shown["gate"]


def test_a_launch_that_fails_says_why_and_offers_try_again(harness,
                                                           monkeypatch):
    calls = []

    def start(runner, plan):
        calls.append(plan.stage)
        if len(calls) == 1:
            raise OSError("[WinError 2] The system cannot find the file")
        harness.started.append(plan.stage)
    monkeypatch.setattr(harness.app_mod.CommandRunner, "start", start)
    seen = {}

    async def look_then_try_again(pilot, screen):
        seen["gate"] = str(screen.query_one("#r-gate").content)
        button = screen.query_one("#r-continue")
        seen["button"] = (str(button.label), button.disabled)
        await pilot.press("enter")

    shown = harness.run(["merge"], look_then_try_again)
    assert seen["gate"].startswith("FAILED TO START - Merge Components")
    assert "Reason: [WinError 2]" in seen["gate"]
    assert str(harness.app_mod.REPO) in seen["gate"]
    assert "wildscan_run_" in seen["gate"]
    assert seen["button"] == ("Try again", False)
    assert harness.started == ["Merge Components"]
    assert shown["gate"] == ""
    saved = shown["log_path"].read_text(encoding="utf-8")
    assert "Could not start Merge Components" in saved


def test_steps_and_stage_mapping():
    from wildscan import app as app_mod
    assert app_mod.step_header(1).startswith("Step 1 of 6 - Preflight")
    assert app_mod.step_header(6).startswith("Step 6 of 6 - Publish")
    assert app_mod.stage_step("Export Deliverables") == 5
    assert app_mod.stage_step("Publish (Cesium / Nira)") == 6
    assert app_mod.stage_step("Merge Components") == 3


def test_continue_automatically_is_a_switch(tmp_path, store):
    from textual.widgets import Switch
    from wildscan import app as app_mod
    seen = {}

    async def drive():
        app = app_mod.WildScanApp(str(tmp_path / "results"))
        async with app.run_test(size=(140, 50)) as pilot:
            await pilot.pause()
            app.session.enabled = ["merge"]
            app.session.continue_automatically = True
            app.questions = []
            screen = app_mod.SummaryScreen()
            await app.push_screen(screen)
            await pilot.pause()
            seen["value"] = screen.query_one("#sum-auto", Switch).value
            seen["hint"] = str(screen.query_one("#next-hint").content)
    asyncio.run(drive())
    assert seen["value"] is True
    assert seen["hint"].startswith("What happens next:")


def test_tui_source_is_ascii_only():
    """Repo rule: ASCII console strings (cp1252), the TUI included."""
    root = os.path.join(os.path.dirname(__file__), "..", "wildscan")
    for name in sorted(os.listdir(root)):
        if name.endswith(".py"):
            with open(os.path.join(root, name), "rb") as fh:
                data = fh.read()
            bad = [i for i, byte in enumerate(data) if byte > 127]
            assert not bad, f"{name}: non-ASCII byte at offset {bad[0]}"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))


def test_blocked_preflight_ignores_retry_skip_stop_and_enter(harness,
                                                             preflight_on):
    """On a blocked run screen the only ways out are a new check or Esc
    to Status: r, s and x start nothing, and Enter is a new check (which,
    still blocked, starts nothing either)."""
    harness.findings = [harness.finding("BLOCK", "params-missing")]

    async def press_keys(pilot, screen):
        assert screen.preflight_blocked
        for key in ("r", "s", "x", "enter"):
            await pilot.press(key)
            await pilot.pause()
            assert screen.preflight_blocked, f"{key} must not unblock"

    shown = harness.run(["align"], press_keys)
    assert harness.started == [], "no key may start a blocked run"
    assert shown["blocked"] and shown["current"] == -1
    assert "BLOCKED" in shown["title"]
    assert "preflight: PARAMS MISSING" in shown["log"] or \
        "[BLOCK] params-xml" in shown["log"]
    assert shown["button"] == ("Check again", False)
