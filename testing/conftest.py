"""Suite-wide fixtures.

RS_PREFLIGHT=off FOR EVERY TEST. The launchers (RealityScanCLI
.run_batch_script / run_attach_script, run_decimate.Rs, the drivers and
SetVariables.bat) gate every execution through modules.rs_preflight, and
this suite launches STUB workflows through those real launchers - a stub
executable, a three-line .bat in tmp_path. Gated, each of them would read
this machine's registry and RealityScan install and pass or fail on what
it found there, which is not what any of those tests is about.

`off` is the gate's one documented bypass, so the suite uses the same
switch an operator would, and the stub launches exercise the bypass path
for real (banner, recorded in the report).

A test that is ABOUT the gate takes the `preflight_on` fixture - or
passes its own `env=` - and injects install_dir, metadata_dir and
registry_reader, so it still never reads the real registry, install or
Metadata.
"""

import pytest

# Every environment variable modules.rs_preflight reads besides the bypass.
# Whatever the developer's shell holds must not leak into a test: a repair
# policy or a mode would change what the gate tests assert, a handshake
# value left behind is exactly the stale state the gate is built to
# reject, and a params override or RS_EXECUTABLE puts a file of THAT
# machine in scope - with RS_ALIGN_PARAMS set to a path that does not
# exist, four gate tests failed on an unchanged tree (review 2026-10-02).
# grow_zone.py and merge_zones.py also set two of the overrides in
# os.environ in-process, so a driver test could leave one behind for
# whichever test ran next. testing/test_rs_preflight.py checks this list
# against the module, so a new override cannot be added there and
# forgotten here. RS_ALLOW_UNPINNED_CRS is the export frame (plan step 6):
# under it the gate checks the Local_* twins instead of the deliverable
# presets (rs_preflight.export_frame).
PREFLIGHT_ENV = (
    'RS_PREFLIGHT_DONE', 'RS_PREFLIGHT_REPAIR', 'RS_PREFLIGHT_MODE',
    'RS_WORKFLOW', 'RS_EXECUTABLE', 'RS_ALIGN_SCRIPT', 'RS_ALIGN_PARAMS',
    'RS_REGISTRATION_PARAMS', 'RS_GROW_FLIGHT_LOG_PARAMS',
    'RS_MERGE_FLIGHT_LOG_PARAMS', 'RS_ALLOW_UNPINNED_CRS',
)

# What the export drivers read besides the gate, and what they WRITE into
# os.environ in-process: export_deliverables.apply_frame (called by
# export_deliverables.py, finish_model.py and run_decimate.py) sets
# RS_PROJECT_CRS and RS_ALLOW_UNPINNED_CRS for the workflow script it is
# about to launch. A value one driver test left behind decides the next
# test's frame - RS_ALLOW_UNPINNED_CRS=1 drops 'las' from the census - and
# RS_EXPORT_SKIP_PLY in a developer's shell drops both point clouds
# (export_deliverables.expected_kinds). A step 6 full run had two census
# tests fail in suite order and pass alone - the shape of exactly this.
# Remedy (A) and --keep-project (2026-10-03) add four more that
# export_deliverables.apply_relabel / apply_keep_project write the same way:
# a relabel target, reason or flight log left behind would turn the next
# export test into a relabel, and a keep-project flag would take its save.
# --mesh-suffix (2026-10-03) writes RS_EXPORT_MESH_SUFFIX the same way
# (apply_mesh_suffix): left behind, it would change which model the next
# export test hands the stub instance.
EXPORT_ENV = ('RS_PROJECT_CRS', 'RS_EXPORT_SKIP_PLY', 'RS_EXPORT_RELABEL_TO',
              'RS_EXPORT_RELABEL_REASON', 'RS_EXPORT_FLIGHT_LOG',
              'RS_EXPORT_KEEP_PROJECT', 'RS_EXPORT_MESH_SUFFIX')


@pytest.fixture(autouse=True)
def rs_preflight_bypassed(monkeypatch):
    monkeypatch.setenv('RS_PREFLIGHT', 'off')
    for name in PREFLIGHT_ENV + EXPORT_ENV:
        # setenv first, THEN delenv: monkeypatch records what it removes,
        # and delenv of a variable that is absent records nothing - so a
        # value the code under test wrote into os.environ itself would
        # outlive the test. Recorded by setenv, it is undone at teardown
        # (restored to the shell's value, or removed).
        monkeypatch.setenv(name, 'conftest')
        monkeypatch.delenv(name)


@pytest.fixture
def preflight_on(monkeypatch):
    """Put the gate back for a test that exercises it through os.environ
    (the command line, a launcher hook)."""
    monkeypatch.delenv('RS_PREFLIGHT', raising=False)
