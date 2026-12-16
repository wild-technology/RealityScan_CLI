"""WildScan runs the RealityScan preflight for the stages it is about to
launch - and only for those.

The launchers gate every execution themselves (modules.rs_preflight.gate),
so the portal's check changes nothing a run does. What it changes is WHEN
a refusal arrives: without it, a preset the export stage will be refused
on is discovered after the align, the merge and the models have run.

Three things are pinned here:

    the mapping   wildscan.session.STAGE_WORKFLOWS says which workflow
                  scripts each stage launches. A stage with no row is a
                  stage nothing is checked for, so every key of ALL_STAGES
                  must carry a decision, and each row is compared with
                  what the stage's driver really launches.
    the scope     the check covers the UNION of the ENABLED stages. A
                  disabled stage contributes nothing: a broken export
                  preset must not stop a run that only aligns.
    the verdict   BLOCK fails `wildscan.plan --validate`, one line per
                  finding. FIXABLE (the gate repairs it) and WARN are
                  listed and do not. A check that cannot be made is a
                  BLOCK, never a clean result.

Nothing here reads this machine: rs_preflight.check is replaced by a
stand-in with the real signature, or run for real against a scratch
install, a scratch Metadata copy and a synthetic registry. No textual -
wildscan.session and wildscan.plan import without it, so this file runs on
every interpreter; the TUI half lives in test_wildscan.py.

Run:  py -3.13 -m pytest testing/test_wildscan_preflight.py
"""
from __future__ import annotations

import ast
import inspect
import json
import os
import re
import shutil
import struct
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, REPO_ROOT)

import wildscan.session as session_mod  # noqa: E402
from modules import flightlog_format, rs_preflight  # noqa: E402
from wildscan.plan import build_plan, format_text, main  # noqa: E402
from wildscan.session import (ALL_STAGES, CHAIN_STAGES, POST_STAGES,  # noqa: E402
                              STAGE_WORKFLOWS, PreflightResult, Session,
                              build_commands, run_preflight, stage_params,
                              stage_workflows)

# What the merge stage's driver gates beside its script's row.
MERGE_TEMPLATES = [os.path.join(rs_preflight.METADATA_DIR, name)
                   for name in ("FlightLogParams.xml",
                                "FlightLogParamsLocal.xml")]

SCRIPTS = os.path.join(REPO_ROOT, "modules", "realityscan_interface",
                       "RS_CLI", "Scripts")
BLOCK, FIXABLE, WARN, OK = (rs_preflight.BLOCK, rs_preflight.FIXABLE,
                            rs_preflight.WARN, rs_preflight.OK)


class FakeStore:
    """SettingsStore stand-in so build_commands never reads rs_settings."""

    def get(self, section, key, fallback=None):
        return fallback

    def set(self, section, key, value):
        pass


@pytest.fixture(autouse=True)
def store(monkeypatch):
    monkeypatch.setattr(session_mod, "_settings", FakeStore)


def finding(severity, code, subject="Preset.xml",
            tier=rs_preflight.TIER_PARAMS, message=None):
    return rs_preflight.Finding(
        tier, severity, subject, code,
        message or f"{code} on {subject}. Do the named thing next.")


def report(findings=(), workflows=(), absent=False):
    """A real rs_preflight.Report, so what the portal reads off it is what
    check() really returns."""
    return rs_preflight.Report(
        operation="check", scope="workflow", workflows=tuple(workflows),
        mode="boot", policy="auto",
        exe=None if absent else "C:/RS/RealityScan.exe",
        install_dir=None if absent else "C:/RS", metadata_dir="C:/MD",
        build="2.2.0.119430", params=(), findings=list(findings), pins=[],
        stamp="2026-10-02_00-00-00", absent=absent)


class FakeCheck:
    """rs_preflight.check, without the machine.

    `always` findings are returned whatever is asked; `per_workflow` adds
    findings only when that script is in scope - the way a broken export
    preset is only found when ExportDeliverables.bat is checked.
    """

    def __init__(self, *always, per_workflow=None, absent=False):
        self.always = list(always)
        self.per_workflow = dict(per_workflow or {})
        self.absent = absent
        self.calls = []

    def __call__(self, workflow=None, params=None, *, mode="boot", exe=None,
                 install_dir=None, metadata_dir=None, registry_reader=None,
                 env=None):
        self.calls.append({"workflow": workflow, "params": params,
                           "mode": mode, "exe": exe, "env": env})
        found = list(self.always)
        for name, extra in self.per_workflow.items():
            if name in workflow:
                found += extra
        return report(found, workflow, self.absent)


def test_the_stand_in_has_the_real_signature():
    """Every other test drives the portal through FakeCheck. If check()
    renames or drops a keyword, that must fail HERE and not at the first
    real run - a stand-in that accepts anything proves nothing."""
    real = inspect.signature(rs_preflight.check).parameters
    fake = inspect.signature(FakeCheck.__call__).parameters
    assert list(real) == [name for name in fake if name != "self"]
    for name, parameter in real.items():
        assert fake[name].kind == parameter.kind, name
        assert fake[name].default == parameter.default, name


# ------------------------------------------------------------- the mapping

def test_every_stage_carries_a_mapping_decision():
    """A stage added to ALL_STAGES without a row here would be planned and
    run with nothing checked for it."""
    for stage in ALL_STAGES:
        assert stage in STAGE_WORKFLOWS, (
            f"stage {stage!r} has no STAGE_WORKFLOWS row: decide which "
            "workflow scripts it launches (() if none)")
        assert isinstance(STAGE_WORKFLOWS[stage], tuple), stage
    assert set(STAGE_WORKFLOWS) == set(ALL_STAGES), (
        "a row for a stage that no longer exists is a decision nobody "
        "reads")


def test_a_stage_without_a_row_is_refused_not_skipped(monkeypatch):
    """The runtime half of the test above: skipping the stage would be the
    silent pass this table exists to prevent."""
    monkeypatch.setattr(session_mod, "ALL_STAGES", ALL_STAGES + ["rerun"])
    with pytest.raises(ValueError, match="'rerun'.*STAGE_WORKFLOWS"):
        stage_workflows(["align", "rerun"])
    check = FakeCheck()
    with pytest.raises(ValueError, match="rerun"):
        run_preflight(["rerun"], check=check, environ={})
    assert check.calls == []


def test_every_mapped_script_is_one_rs_preflight_knows():
    """A name with no WORKFLOWS row gets a 'workflow-unknown' warning and
    base checks only - its params files would go unread."""
    for stage, names in STAGE_WORKFLOWS.items():
        for name in names:
            assert name in rs_preflight.WORKFLOWS, (stage, name)
            assert os.path.isfile(os.path.join(SCRIPTS, name)), (stage, name)


def test_a_stage_maps_to_scripts_exactly_when_its_command_needs_realityscan(
        tmp_path):
    for stage in ALL_STAGES:
        session = Session(results_root=str(tmp_path / "ws"), enabled=[stage])
        commands = build_commands(session)
        assert len(commands) == 1, stage
        assert commands[0].needs_realityscan == bool(STAGE_WORKFLOWS[stage]), (
            f"{stage}: needs_realityscan and STAGE_WORKFLOWS disagree")


def _launched_scripts(path):
    """The workflow scripts a driver names in CODE (string constants that
    are exactly `<name>.bat`; comments and docstrings that merely mention
    one are not constants of that shape)."""
    with open(path, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    return {node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
            and re.fullmatch(r"\w+\.bat", node.value)}


def _stage_driver(stage, tmp_path):
    """The file that decides what a stage launches: the pipeline module's
    own source for a chain stage, the script its command runs otherwise."""
    if stage in CHAIN_STAGES:
        module = session_mod._module_registry()[stage]
        return inspect.getsourcefile(type(module))
    session = Session(results_root=str(tmp_path / "ws"), enabled=[stage])
    return build_commands(session)[0].argv[1]


# Launched by a stage's driver, deliberately NOT in its row - each with the
# argument that keeps the portal's command from reaching it.
NOT_REACHED = {"merge": ({"GenerateModel.bat"}, ("--auto_model", "false"))}


def test_the_mapping_is_what_each_stage_driver_launches(tmp_path):
    """Row by row against the driver source. A driver that starts
    launching another script - or a row that names one the driver no
    longer runs - changes what must be checked, and nothing else would
    say so."""
    assert sorted(CHAIN_STAGES + POST_STAGES) == sorted(ALL_STAGES)
    for stage in ALL_STAGES:
        launched = _launched_scripts(_stage_driver(stage, tmp_path))
        skipped, _pin = NOT_REACHED.get(stage, (set(), None))
        assert launched - skipped == set(STAGE_WORKFLOWS[stage]), (
            f"{stage}: its driver launches {sorted(launched)}, the row "
            f"says {list(STAGE_WORKFLOWS[stage])}")
        assert skipped <= launched, (
            f"{stage}: NOT_REACHED names a script its driver no longer "
            "launches")


def test_the_scripts_left_out_of_a_row_are_pinned_off_by_the_command(
        tmp_path):
    for stage, (_skipped, (flag, value)) in NOT_REACHED.items():
        session = Session(results_root=str(tmp_path / "ws"), enabled=[stage])
        argv = build_commands(session)[0].argv
        assert argv[argv.index(flag) + 1] == value, (
            f"{stage}: without {flag} {value} the command reaches a script "
            "the preflight does not check for this stage")


# --------------------------------------------------------------- the scope

def test_only_the_enabled_realityscan_stages_are_named():
    """What the plan reports as checked is the stages that launch
    RealityScan - a stage listed with no script would read as verified."""
    assert stage_workflows(ALL_STAGES) == {
        "align": ("AlignZone.bat",),
        "merge": ("MergeZoneComponents.bat",),
        "model": ("GenerateModel.bat", "SaveProjectCopy.bat"),
        "export": ("ExportDeliverables.bat",)}
    assert stage_workflows(["batch", "align"]) == {
        "align": ("AlignZone.bat",)}
    assert stage_workflows(["extract", "publish"]) == {}
    assert stage_workflows([]) == {}


def test_the_check_covers_the_union_of_the_enabled_stages():
    check = FakeCheck()
    result = run_preflight(["align", "export"], check=check, environ={})
    assert [call["workflow"] for call in check.calls] == [
        ["AlignZone.bat", "ExportDeliverables.bat"]]
    assert check.calls[0]["params"] is None, (
        "no enabled driver adds params of its own: every row's scope stands")
    assert result.stages == {"align": ("AlignZone.bat",),
                             "export": ("ExportDeliverables.bat",)}
    assert result.workflows == ("AlignZone.bat", "ExportDeliverables.bat")
    assert result.checked and not result.blocked


def test_the_union_is_in_pipeline_order_whatever_order_was_ticked():
    check = FakeCheck()
    run_preflight(list(reversed(ALL_STAGES)), check=check, environ={})
    assert check.calls[0]["workflow"] == [
        "AlignZone.bat", "MergeZoneComponents.bat", "GenerateModel.bat",
        "SaveProjectCopy.bat", "ExportDeliverables.bat"]
    assert check.calls[0]["mode"] == "boot"
    assert check.calls[0]["params"] == MERGE_TEMPLATES
    assert check.calls[0]["exe"] is None


def test_a_script_two_stages_share_is_checked_once(monkeypatch):
    monkeypatch.setitem(STAGE_WORKFLOWS, "merge",
                        ("MergeZoneComponents.bat", "GenerateModel.bat"))
    check = FakeCheck()
    result = run_preflight(["merge", "model"], check=check, environ={})
    assert check.calls[0]["workflow"] == [
        "MergeZoneComponents.bat", "GenerateModel.bat", "SaveProjectCopy.bat"]
    assert result.stages["model"] == ("GenerateModel.bat",
                                      "SaveProjectCopy.bat")


def test_a_run_that_never_starts_realityscan_is_not_checked():
    """No RealityScan on the machine must not stop an extract-and-publish
    run - and it cannot, because nothing is asked."""
    check = FakeCheck(absent=True)
    result = run_preflight(["extract", "georeference", "preprocess",
                            "batch", "publish"], check=check, environ={})
    assert check.calls == []
    assert not result.checked and not result.blocked
    assert result.findings == [] and result.command is None
    assert result.summary().startswith("not needed")


def test_a_disabled_stage_contributes_nothing():
    """A broken export preset must not stop a run that only aligns."""
    broken = finding(BLOCK, "params-unreadable",
                     "ModelExportParamsOBJ_NiraParts.xml")
    check = FakeCheck(per_workflow={"ExportDeliverables.bat": [broken]})
    assert not run_preflight(["batch", "align"], check=check,
                             environ={}).blocked
    assert not run_preflight(["align", "merge", "model"], check=check,
                             environ={}).blocked
    blocked = run_preflight(["align", "export"], check=check, environ={})
    assert blocked.blocked
    assert [f["subject"] for f in blocked.blocks] == [
        "ModelExportParamsOBJ_NiraParts.xml"]


# --------------------------------------------------------- the environment

def test_the_check_sees_the_environment_the_stages_will_run_in():
    """Params overrides, RS_EXECUTABLE and the repair policy are read from
    what the CHILD sees: this process plus each command's overlay."""
    check = FakeCheck()
    base = {"RS_ALIGN_PARAMS": "D:/custom/Align.xml", "PATH": "x"}
    run_preflight(["align"], [{"RS_INSTANCE": "RSAGENT"},
                              {"RS_EXECUTABLE": "D:/RS/RealityScan.exe"}],
                  check=check, environ=base)
    env = check.calls[0]["env"]
    assert env["RS_ALIGN_PARAMS"] == "D:/custom/Align.xml"
    assert env["RS_INSTANCE"] == "RSAGENT"
    assert env["RS_EXECUTABLE"] == "D:/RS/RealityScan.exe"
    assert base == {"RS_ALIGN_PARAMS": "D:/custom/Align.xml", "PATH": "x"}, (
        "the overlay must not leak into the caller's environment")


def test_the_process_environment_is_the_default(monkeypatch, preflight_on):
    monkeypatch.setenv("RS_REGISTRATION_PARAMS", "D:/custom/Reg.xml")
    check = FakeCheck()
    run_preflight(["align"], check=check)
    assert check.calls[0]["env"]["RS_REGISTRATION_PARAMS"] \
        == "D:/custom/Reg.xml"
    assert "RS_INSTANCE" not in os.environ or \
        check.calls[0]["env"]["RS_INSTANCE"] == os.environ["RS_INSTANCE"]


def test_a_variable_the_merge_driver_sets_itself_is_not_read_from_the_shell():
    """merge_zones.py sets or clears RS_MERGE_FLIGHT_LOG_PARAMS before
    every launch, so a value left in the shell by a hand-run is never what
    the workflow reads - and must not block a plan over a file the run
    never opens. The overrides nothing rewrites are still passed on."""
    check = FakeCheck()
    stale = {"RS_MERGE_FLIGHT_LOG_PARAMS": "D:/gone/FlightLogParams.xml",
             "RS_ALIGN_PARAMS": "D:/custom/Align.xml"}
    run_preflight(["align", "merge"], [dict(stale)], check=check,
                  environ=dict(stale))
    env = check.calls[0]["env"]
    assert "RS_MERGE_FLIGHT_LOG_PARAMS" not in env
    assert env["RS_ALIGN_PARAMS"] == "D:/custom/Align.xml"
    assert session_mod.DRIVER_SET_ENV == ("RS_MERGE_FLIGHT_LOG_PARAMS",)
    overrides = {variable for name in STAGE_WORKFLOWS["merge"]
                 for variable, _ in rs_preflight.WORKFLOWS[name].overrides}
    assert set(session_mod.DRIVER_SET_ENV) <= overrides, (
        "a variable rs_preflight no longer reads has no business here")


def test_the_plan_and_the_merge_driver_drop_the_same_variables(monkeypatch):
    """Two places take the driver-set overrides out of the environment
    the gate reads: wildscan's plan (DRIVER_SET_ENV) and merge_zones'
    own gate. They are one decision. If they part, the plan promises a
    verdict the driver's gate does not reach - a plan blocked over a
    stale path the run never opens, or passed over one the driver's gate
    then refuses."""
    import merge_zones

    seen = {}
    monkeypatch.setattr(
        merge_zones.rs_preflight, "gate",
        lambda workflow, params=None, **kwargs: seen.update(kwargs))
    for name in session_mod.DRIVER_SET_ENV:
        monkeypatch.setenv(name, "D:/left/in/the/shell.xml")
    monkeypatch.setenv("RS_ALIGN_PARAMS", "D:/custom/Align.xml")

    merge_zones.preflight("MergeZoneComponents.bat", None, None)

    assert set(os.environ) - set(seen["env"]) \
        == set(session_mod.DRIVER_SET_ENV)
    assert seen["env"]["RS_ALIGN_PARAMS"] == "D:/custom/Align.xml"
    assert seen["mode"] == session_mod.PREFLIGHT_MODE


@pytest.mark.parametrize("value", ["off", "OFF", " Off "])
def test_the_gates_bypass_is_said_not_checked(value):
    """RS_PREFLIGHT=off is the gate's one bypass and the children inherit
    it: nothing would be enforced, so nothing is verified - and the result
    must say so instead of looking like a clean check."""
    check = FakeCheck(finding(BLOCK, "params-missing"))
    result = run_preflight(["align"], check=check,
                           environ={"RS_PREFLIGHT": value})
    assert check.calls == []
    assert result.bypassed and not result.checked and not result.blocked
    assert [(f["severity"], f["code"]) for f in result.findings] == [
        (WARN, "bypassed")]
    assert "NOTHING was verified" in result.findings[0]["message"]
    assert result.summary().startswith("BYPASSED")


def test_a_bypass_set_only_on_the_child_counts():
    check = FakeCheck()
    result = run_preflight(["align"], [{"RS_PREFLIGHT": "off"}],
                           check=check, environ={})
    assert result.bypassed and check.calls == []


@pytest.mark.parametrize("value", ["1", "on", "no", ""])
def test_only_off_is_a_bypass(value):
    check = FakeCheck()
    result = run_preflight(["align"], check=check,
                           environ={"RS_PREFLIGHT": value})
    assert len(check.calls) == 1 and not result.bypassed


# ------------------------------------------------------------- fail closed

def test_a_check_that_refuses_to_run_is_a_block_not_a_pass():
    """The REAL check, asked with a repair policy that is not one. It
    raises before it looks at the machine; the launchers would refuse
    every stage for the same reason, so the plan must not read as clean."""
    result = run_preflight(["align"],
                           environ={"RS_PREFLIGHT_REPAIR": "hybird"})
    assert result.blocked and not result.checked
    assert [f["code"] for f in result.blocks] == ["check-refused"]
    message = result.blocks[0]["message"]
    assert "hybird" in message and "auto, hybrid, refuse" in message
    assert "nothing was verified" in message


def test_a_check_that_crashes_is_not_swallowed():
    def crash(workflow=None, params=None, **kwargs):
        raise RuntimeError("registry reader exploded")
    with pytest.raises(RuntimeError, match="exploded"):
        run_preflight(["align"], check=crash, environ={})


def test_a_machine_without_realityscan_is_a_finding_not_a_crash(tmp_path):
    """The REAL check against an executable that is not there (a synthetic
    registry, an empty Metadata folder): the portal must still open."""
    def real(workflow=None, params=None, **kwargs):
        return rs_preflight.check(
            workflow, params, exe=str(tmp_path / "RealityScan.exe"),
            metadata_dir=str(tmp_path), registry_reader=lambda name: None,
            **kwargs)
    rs_preflight.clear_cache()
    result = run_preflight(["align"], check=real, environ={})
    rs_preflight.clear_cache()
    assert result.checked and result.absent and result.blocked
    assert result.exe is None
    absent = [f for f in result.blocks if f["code"] == "realityscan-absent"]
    assert len(absent) == 1
    assert "Install RealityScan 2.2" in absent[0]["message"]
    assert result.summary().startswith("REALITYSCAN ABSENT")


def _scratch_machine(tmp_path):
    """A RealityScan this suite may look at: a stub executable beside the
    repo's own install-xml copies, a COPY of the repo's Metadata, and a
    registry that says RealityScan has been started once."""
    install = tmp_path / "install"
    install.mkdir()
    (install / "RealityScan.exe").write_bytes(b"")
    for name, repo_copy in flightlog_format.MANAGED_FILES:
        shutil.copyfile(repo_copy, install / name)
    metadata = tmp_path / "Metadata"
    shutil.copytree(rs_preflight.METADATA_DIR, metadata)
    stored = {"appConfig": struct.pack("<I", 0), "isCleanInstall": 0,
              "lastRunVersion": struct.pack("<6i", 2, 2, 0, 119430, 0, 0)}

    def real(workflow=None, params=None, **kwargs):
        return rs_preflight.check(
            workflow, params, install_dir=str(install),
            metadata_dir=str(metadata), registry_reader=stored.get, **kwargs)
    return real, metadata


def test_the_merge_stage_checks_the_templates_its_driver_gates(
        tmp_path, monkeypatch):
    """Reproduced in review with the REAL check: FlightLogParams.xml gone,
    and the plan for the merge stage checked no params file at all - the
    row of MergeZoneComponents.bat names none, its flight-log params
    arrive generated, through a variable. merge_zones.preflight gates both
    templates and refused in the run's first second; `wildscan.plan
    --validate` had passed it."""
    real, metadata = _scratch_machine(tmp_path)
    monkeypatch.setattr(rs_preflight, "METADATA_DIR", str(metadata))
    (metadata / "FlightLogParams.xml").unlink()
    rs_preflight.clear_cache()
    try:
        result = run_preflight(["merge"], check=real, environ={})
    finally:
        rs_preflight.clear_cache()

    assert result.checked and result.blocked
    assert ("FlightLogParams.xml", "params-missing") in [
        (f["subject"], f["code"]) for f in result.blocks]
    assert result.params == (str(metadata / "FlightLogParams.xml"),
                             str(metadata / "FlightLogParamsLocal.xml"))
    # The command that shows the full report asks the same question.
    assert result.command.endswith(
        "".join(f' --params "{path}"' for path in result.params))
    assert result.as_dict()["params"] == list(result.params)


def test_the_plan_and_the_merge_driver_gate_the_same_templates():
    """One decision in two places, like DRIVER_SET_ENV: what merge_zones
    generates from and gates (held in test_preflight_hooks_drivers.py) is
    what the plan checks for the merge stage."""
    import merge_zones

    assert list(stage_params(["merge"])) == [
        merge_zones.UTM_FLIGHT_LOG_TEMPLATE,
        merge_zones.LOCAL_FLIGHT_LOG_TEMPLATE] == MERGE_TEMPLATES
    assert stage_params(["align", "model", "export"]) == ()
    assert set(session_mod.STAGE_PARAMS) <= set(STAGE_WORKFLOWS)


@pytest.mark.parametrize("stages", [["merge"], ["align", "merge"],
                                    ["merge", "model", "export"], ALL_STAGES])
def test_the_drivers_params_take_nothing_out_of_the_plans_scope(stages):
    """Passed params take every row's argument-dependent files out of
    scope - a launcher that passes its own params knows its choice. The
    plan knows no stage's choice, so the files the merge driver adds must
    never cost another stage a file its row would have had checked."""
    workflows = list(PreflightResult(stages=stage_workflows(stages))
                     .workflows)
    md = rs_preflight.METADATA_DIR

    def files(params):
        return {os.path.normcase(f.path) for f in rs_preflight.resolve_scope(
            workflows, params, md, {}).files}

    assert files(None) <= files(list(stage_params(stages)))


def test_a_broken_export_preset_stops_the_export_and_not_the_align(tmp_path):
    """End to end with the REAL check: the scope rs_preflight resolves for
    the portal's union really leaves a disabled stage's presets alone.

    Only the align's own files have to be sound for this to hold, so the
    test does not depend on the state of the repo's export presets (which
    are staged, and due to change with the export-frame probe)."""
    real, metadata = _scratch_machine(tmp_path)
    preset = "ModelExportParamsOBJ_NiraParts.xml"
    assert preset in rs_preflight.WORKFLOWS["ExportDeliverables.bat"].params
    (metadata / preset).write_text("<Configuration", encoding="utf-8")
    rs_preflight.clear_cache()
    try:
        align_only = run_preflight(["batch", "align"], check=real, environ={})
        with_export = run_preflight(["align", "export"], check=real,
                                    environ={})
    finally:
        rs_preflight.clear_cache()

    assert align_only.checked and not align_only.blocked, "\n".join(
        PreflightResult.line(f) for f in align_only.blocks)
    assert not [f for f in align_only.findings if f["subject"] == preset]
    assert (preset, "params-unreadable") in [
        (f["subject"], f["code"]) for f in with_export.blocks]
    assert with_export.policy == "auto" and with_export.build == "2.2.0.119430"
    assert with_export.exe.endswith("RealityScan.exe")


# -------------------------------------------------------------- the result

def test_fixable_is_not_a_block_and_says_who_repairs_it():
    drift = finding(FIXABLE, "params-drift", message=(
        "1 value(s) differ from the manifest: a is 1, must be 2. The gate "
        "repairs this before the run."))
    result = run_preflight(["model"], check=FakeCheck(
        drift, finding(WARN, "universe-missing"), finding(OK, "params")),
        environ={})
    assert not result.blocked and result.blocks == []
    assert result.counts() == {OK: 1, rs_preflight.FIXED: 0, WARN: 1,
                               FIXABLE: 1, BLOCK: 0}
    assert result.summary().startswith("OK (0 BLOCK, 1 FIXABLE, 1 WARN, 1 OK)")
    lines = result.lines()
    assert [severity for severity, _ in lines] == [FIXABLE, WARN], (
        "OK findings are counted, not listed")
    assert lines[0][1].startswith("[FIXABLE] params-xml Preset.xml: ")
    assert lines[0][1].endswith("The gate repairs this before the run.")


def test_blocks_are_listed_first():
    result = run_preflight(["export"], check=FakeCheck(
        finding(WARN, "w"), finding(FIXABLE, "f"), finding(BLOCK, "b")),
        environ={})
    assert [severity for severity, _ in result.lines()] == [
        BLOCK, FIXABLE, WARN]
    assert result.summary().startswith("BLOCKED (1 BLOCK, 1 FIXABLE, 1 WARN")


def test_lines_are_ascii_whatever_a_path_holds():
    """Finding messages quote paths; the cp1252 console crashes on
    anything that is not ASCII."""
    result = run_preflight(["export"], check=FakeCheck(finding(
        BLOCK, "params-missing",
        message="D:/d\u00e9p\u00f4t/\u6d77/Preset.xml does not exist.")),
        environ={})
    for _severity, line in result.lines():
        line.encode("ascii")
    assert "Preset.xml does not exist." in result.lines()[0][1]


def test_the_result_names_the_command_for_the_full_report():
    result = run_preflight(["align", "export"], check=FakeCheck(), environ={})
    assert result.command == (
        "python -m modules.rs_preflight --check --workflow AlignZone.bat "
        "--workflow ExportDeliverables.bat")
    assert rs_preflight.main.__module__ == "modules.rs_preflight"


def test_the_result_serialises():
    block = finding(BLOCK, "never-launched", "registry",
                    rs_preflight.TIER_FIRST_LAUNCH)
    result = run_preflight(["merge"], check=FakeCheck(block), environ={})
    data = json.loads(json.dumps(result.as_dict()))
    assert data["checked"] is True and data["blocked"] is True
    assert data["bypassed"] is False and data["absent"] is False
    assert data["stages"] == {"merge": ["MergeZoneComponents.bat"]}
    assert data["workflows"] == ["MergeZoneComponents.bat"]
    assert data["mode"] == "boot" and data["policy"] == "auto"
    assert data["findings"] == [block.as_dict()]
    assert set(data["findings"][0]) == {"tier", "severity", "subject",
                                        "code", "message"}


# ---------------------------------------------------------------- the plan

@pytest.fixture
def checked(monkeypatch, preflight_on):
    """The plan's own path: rs_preflight.check replaced where the portal
    looks it up, and the suite-wide bypass lifted."""
    def install(*always, **options):
        check = FakeCheck(*always, **options)
        monkeypatch.setattr(rs_preflight, "check", check)
        return check
    return install


def _charter_file(tmp_path, stages, rs_instance="RSAGENT"):
    path = tmp_path / "RUN_CHARTER.json"
    path.write_text(json.dumps({
        "schema": 1, "campaign": "NA167", "dive": "H2075",
        "locations": {
            "originals": [str(tmp_path / "src")], "nav": [],
            "results_root": str(tmp_path / "results"),
            "agent_workspace": str(tmp_path / "results" / "_agent"),
            "protected": [],
        },
        "ownership": {"rs_instance": rs_instance,
                      "rs_cache_dir": str(tmp_path / "cache"),
                      "user_instances": ["RS1"]},
        "pipeline": {"stages": list(stages), "answers": {}},
        "signed_off": {"by": "owner", "date": "2026-10-02"},
    }), encoding="utf-8")
    return path


def test_the_plan_carries_the_findings(tmp_path, checked):
    block = finding(BLOCK, "params-missing", "ModelExportParamsFBX_Parts.xml")
    drift = finding(FIXABLE, "params-drift", "Unwrapping_Simplified_4x8k.xml")
    check = checked(block, drift, finding(WARN, "universe-missing"),
                    finding(OK, "params"))
    session = Session(results_root=str(tmp_path / "ws"),
                      enabled=["merge", "model", "export"])
    plan = json.loads(json.dumps(build_plan(session)))

    assert check.calls[0]["workflow"] == [
        "MergeZoneComponents.bat", "GenerateModel.bat",
        "SaveProjectCopy.bat", "ExportDeliverables.bat"]
    preflight = plan["preflight"]
    assert preflight["checked"] and preflight["blocked"]
    assert preflight["stages"] == {
        "merge": ["MergeZoneComponents.bat"],
        "model": ["GenerateModel.bat", "SaveProjectCopy.bat"],
        "export": ["ExportDeliverables.bat"]}
    assert preflight["counts"] == {"OK": 1, "FIXED": 0, "WARN": 1,
                                   "FIXABLE": 1, "BLOCK": 1}
    assert [f["severity"] for f in preflight["findings"]] == [
        BLOCK, FIXABLE, WARN, OK]
    assert preflight["findings"][0] == block.as_dict()
    assert plan["schema"] == 1


def test_only_a_block_becomes_a_plan_warning(tmp_path, checked):
    """plan["warnings"] is the list --validate fails on. A BLOCK belongs
    there, one line per finding; a FIXABLE or a WARN does not."""
    checked(finding(BLOCK, "params-missing", "A.xml"),
            finding(BLOCK, "never-launched", "registry",
                    rs_preflight.TIER_FIRST_LAUNCH),
            finding(FIXABLE, "params-drift", "B.xml"),
            finding(WARN, "universe-missing", "C.xml"))
    session = Session(results_root=str(tmp_path / "ws"), enabled=["export"])
    warnings = build_plan(session)["warnings"]
    assert warnings == [
        "preflight [BLOCK] params-xml A.xml: params-missing on A.xml. Do "
        "the named thing next.",
        "preflight [BLOCK] first-launch registry: never-launched on "
        "registry. Do the named thing next."]


def test_the_check_runs_in_the_charters_environment(tmp_path, checked):
    from modules.run_charter import load_charter
    check = checked()
    charter = load_charter(str(_charter_file(tmp_path, ["batch", "align"])))
    from wildscan.plan import session_from_charter
    build_plan(session_from_charter(charter), charter)
    env = check.calls[0]["env"]
    assert env["RS_INSTANCE"] == "RSAGENT"
    assert env["RS_RUN_CHARTER"] == str(charter.path)
    assert env["RS_NO_SETTINGS_INHERITANCE"] == "1"


def test_a_plan_with_no_realityscan_stage_asks_nothing(tmp_path, checked):
    check = checked(finding(BLOCK, "params-missing"), absent=True)
    session = Session(results_root=str(tmp_path / "ws"),
                      enabled=["batch", "publish"])
    plan = build_plan(session)
    assert check.calls == []
    assert plan["preflight"]["checked"] is False
    assert plan["preflight"]["blocked"] is False
    assert plan["warnings"] == []
    assert "PREFLIGHT: not needed" in format_text(plan)


def test_text_lists_each_finding_exactly_once(tmp_path, checked):
    checked(finding(BLOCK, "params-missing", "A.xml"),
            finding(WARN, "universe-missing", "C.xml"),
            finding(FIXABLE, "params-drift", "B.xml", message=(
                "drifted. The gate repairs this before the run.")),
            finding(OK, "params", "D.xml"))
    session = Session(results_root=str(tmp_path / "ws"), enabled=["export"])
    text = format_text(build_plan(session))
    text.encode("ascii")

    assert "PREFLIGHT: BLOCKED (1 BLOCK, 1 FIXABLE, 1 WARN, 1 OK) for " \
        "ExportDeliverables.bat" in text
    section = text[text.index("PREFLIGHT:"):text.index("WARNINGS:")]
    assert "[FIXABLE] params-xml B.xml: drifted. The gate repairs this " \
        "before the run." in section
    assert section.index("[FIXABLE]") < section.index("[WARN]")
    assert "FIXABLE is not a block" in section
    assert "1 BLOCK finding(s) are listed under WARNINGS below" in section
    assert "python -m modules.rs_preflight --check --workflow " \
        "ExportDeliverables.bat" in section
    assert "A.xml" not in section, "a BLOCK is listed once, under WARNINGS"
    assert "D.xml" not in text, "OK findings are counted, not listed"
    warnings = text[text.index("WARNINGS:"):]
    assert warnings.count("A.xml") == 2      # subject + message, one line
    assert "  ! preflight [BLOCK] params-xml A.xml: " in warnings
    for name in ("A.xml: ", "B.xml: ", "C.xml: "):
        assert text.count(name) == 1, name


# ------------------------------------------------------------- --validate

def test_a_block_fails_validate_with_a_line_per_finding(tmp_path, capsys,
                                                         checked):
    checked(finding(BLOCK, "params-missing", "A.xml"),
            finding(BLOCK, "pins-invalid", "AppSettingsPins.xml",
                    rs_preflight.TIER_APP_SETTINGS))
    charter = _charter_file(tmp_path, ["align", "export"])
    assert main(["--charter", str(charter), "--validate"]) == 1
    out = capsys.readouterr().out
    assert "  ! preflight [BLOCK] params-xml A.xml: params-missing on " \
        "A.xml. Do the named thing next." in out
    assert "  ! preflight [BLOCK] app-settings AppSettingsPins.xml: " in out


def test_a_block_is_in_the_json_a_driver_reads(tmp_path, capsys, checked):
    checked(finding(BLOCK, "params-missing", "A.xml"))
    charter = _charter_file(tmp_path, ["export"])
    assert main(["--charter", str(charter), "--validate", "--json"]) == 1
    plan = json.loads(capsys.readouterr().out)
    assert plan["preflight"]["blocked"] is True
    assert plan["preflight"]["summary"].startswith("BLOCKED")
    assert len(plan["warnings"]) == 1 and "A.xml" in plan["warnings"][0]


def test_without_validate_a_block_is_reported_and_the_plan_still_emitted(
        tmp_path, capsys, checked):
    """Same footing as an unsigned charter: the plan is printed with the
    reason on it, and --validate is what turns the reason into a refusal."""
    checked(finding(BLOCK, "params-missing", "A.xml"))
    charter = _charter_file(tmp_path, ["export"])
    assert main(["--charter", str(charter)]) == 0
    assert "preflight [BLOCK] params-xml A.xml" in capsys.readouterr().out


def test_fixable_does_not_fail_validate(tmp_path, capsys, checked):
    checked(finding(FIXABLE, "params-drift", "B.xml", message=(
        "drifted. The gate repairs this before the run.")),
        finding(FIXABLE, "pin-differs", "appAutoSaveMode",
                rs_preflight.TIER_APP_SETTINGS))
    charter = _charter_file(tmp_path, ["model"])
    assert main(["--charter", str(charter), "--validate"]) == 0
    out = capsys.readouterr().out
    assert "PREFLIGHT: OK (0 BLOCK, 2 FIXABLE, 0 WARN, 0 OK)" in out
    assert "[FIXABLE] params-xml B.xml: drifted. The gate repairs this " \
        "before the run." in out
    assert "[FIXABLE] app-settings appAutoSaveMode: " in out
    assert "WARNINGS:" not in out


def test_a_preflight_warn_does_not_fail_validate(tmp_path, capsys, checked):
    """An owner GUI export that is still outstanding is a WARN on every
    machine; failing on it would make --validate red until the last dialog
    is exported, and a gate that is always red gets ignored."""
    checked(finding(WARN, "universe-missing", "export_FBX.xml"),
            finding(WARN, "export-frame", "ModelExportParamsFBX_Parts.xml"))
    charter = _charter_file(tmp_path, ["export"])
    assert main(["--charter", str(charter), "--validate"]) == 0
    out = capsys.readouterr().out
    assert "[WARN] params-xml export_FBX.xml: " in out
    assert "WARNINGS:" not in out


def test_validate_follows_the_enabled_stages(tmp_path, checked):
    broken = finding(BLOCK, "params-unreadable",
                     "ModelExportParamsOBJ_NiraParts.xml")
    checked(per_workflow={"ExportDeliverables.bat": [broken]})
    aligning = _charter_file(tmp_path, ["batch", "align"])
    assert main(["--charter", str(aligning), "--validate"]) == 0
    exporting = _charter_file(tmp_path, ["batch", "align", "export"])
    assert main(["--charter", str(exporting), "--validate"]) == 1


def test_a_machine_without_realityscan_fails_validate_cleanly(
        tmp_path, capsys, monkeypatch, preflight_on):
    """The real check, an executable that is not there: exit 1 with the
    remedy on the page - not a traceback."""
    real = rs_preflight.check

    def absent(workflow=None, params=None, **kwargs):
        return real(workflow, params,
                    exe=str(tmp_path / "RealityScan.exe"),
                    metadata_dir=str(tmp_path / "no_metadata"),
                    registry_reader=lambda name: None, **kwargs)
    monkeypatch.setattr(rs_preflight, "check", absent)
    rs_preflight.clear_cache()
    charter = _charter_file(tmp_path, ["align"])
    assert main(["--charter", str(charter), "--validate"]) == 1
    rs_preflight.clear_cache()
    out = capsys.readouterr().out
    assert "PREFLIGHT: REALITYSCAN ABSENT" in out
    assert "preflight [BLOCK] install RealityScan.exe: " in out
    assert "Install RealityScan 2.2" in out


def test_a_bypassed_gate_is_recorded_in_the_plan(tmp_path, capsys,
                                                 monkeypatch):
    """The suite-wide RS_PREFLIGHT=off (testing/conftest.py), used here on
    purpose: the plan says nothing was verified, asks nothing, and - like
    the gate it mirrors - does not refuse."""
    check = FakeCheck(finding(BLOCK, "params-missing"))
    monkeypatch.setattr(rs_preflight, "check", check)
    assert os.environ.get("RS_PREFLIGHT") == "off"
    charter = _charter_file(tmp_path, ["align", "export"])
    assert main(["--charter", str(charter), "--validate"]) == 0
    out = capsys.readouterr().out
    assert check.calls == []
    assert "PREFLIGHT: BYPASSED (0 BLOCK, 0 FIXABLE, 1 WARN, 0 OK)" in out
    assert "[WARN] gate RS_PREFLIGHT: RS_PREFLIGHT=off" in out
    assert "NOTHING was verified" in out


# ------------------------------------------------------------------ the TUI
# wildscan/app.py needs textual, which is not a dependency of this file -
# so the structure of the hook is pinned by AST here (the behaviour is
# driven for real in test_wildscan.py, where textual is installed).

def _run_screen():
    with open(os.path.join(REPO_ROOT, "wildscan", "app.py"),
              encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    screen = next(node for node in ast.walk(tree)
                  if isinstance(node, ast.ClassDef)
                  and node.name == "RunScreen")
    return {node.name: node for node in screen.body
            if isinstance(node, ast.FunctionDef)}


def _calls(function):
    """The `self.<method>()` calls of a function, in source order."""
    found = [(node.lineno, node.col_offset, node.func.attr)
             for node in ast.walk(function)
             if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute)
             and isinstance(node.func.value, ast.Name)
             and node.func.value.id == "self"]
    return [name for _line, _column, name in sorted(found)]


def test_the_run_screen_checks_before_the_first_command_starts():
    methods = _run_screen()
    assert "_advance" not in _calls(methods["on_mount"]), (
        "on_mount must go through the preflight, not straight to the "
        "first stage")
    assert _calls(methods["on_mount"])[-1] == "_begin"
    begin = _calls(methods["_begin"])
    assert begin == ["_preflight_blocks", "_advance"]
    source = ast.unparse(methods["_begin"])
    assert "if self._preflight_blocks():\n        return" in source, (
        "a blocked preflight must return before _advance")


def test_the_run_screen_uses_the_planners_check():
    """One mapping, one check: the TUI asks session.run_preflight about the
    session's enabled stages and its own commands' environment."""
    source = ast.unparse(_run_screen()["_preflight_blocks"])
    assert "run_preflight(app.session.enabled" in source
    assert "cmd.env for cmd in self.commands if cmd.needs_realityscan" \
        in source
    assert "rs_preflight.check" not in source and "gate(" not in source, (
        "the screen never checks on its own and never repairs")


def test_a_blocked_run_screen_can_only_be_left_through_a_new_check():
    methods = _run_screen()
    gate = ast.unparse(methods["action_gate"])
    assert gate.index("self.preflight_blocked") < gate.index("self._advance")
    assert "if self.preflight_blocked:\n        self._begin()" in gate
    starters = [name for name, method in methods.items()
                if "_advance" in _calls(method)]
    assert sorted(starters) == ["_begin", "action_gate", "action_retry",
                                "action_skip", "on_run_finished"]
    # Retry / Skip (UX audit 2026-10-06 #1) act only at a failure gate,
    # which exists only after a stage ran - i.e. after a passing check.
    for name in ("action_retry", "action_skip"):
        source = ast.unparse(methods[name])
        assert "if not self.failure_gate" in source
        assert source.index("self.failure_gate") < source.index(
            "self._advance")
