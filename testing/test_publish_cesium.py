"""publish_cesium.relabel_provenance: a Cesium mesh made from a relabelled
export is not silent about it.

NA167 H2075 is exported under the UTM twin of its zone and relabelled to its
real one by modules.hemisphere_relabel (owner remedy (A), 2026-10-03, of
FINDINGS 2026-10-02 [NA167 H2075]). plan_placement places such a mesh
correctly from its relabelled labels; before this check it said nothing
about the edit, where publish_nira logs it (integration 2026-10-03, at the
relabel change's request). The provenance is logged and goes into the
plan; a sidecar edited after its relabel refuses the publish.

Hermetic: the relabel tool's own synthetic tree (testing/
test_hemisphere_relabel.py, built from the relabel proof's sidecar text) in
tmp_path; no network, no RealityScan.
"""
import json
import logging
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("numpy")
pytest.importorskip("pyproj")

import publish_cesium  # noqa: E402
from modules.cesium_placement import PlacementError  # noqa: E402
from testing.test_hemisphere_relabel import (  # noqa: E402
    NA167_NAV_LOG, build_tree, relabel)


@pytest.fixture
def cesium_obj(tmp_path):
    """The one-file Cesium OBJ of component 048, exported under 32753."""
    folder = build_tree(tmp_path / "cases") / "048" / "obj_cesium"
    return folder, [folder / "NA167_H2075_048.obj"]


def test_an_export_nobody_relabelled_has_nothing_to_say(cesium_obj):
    _, objs = cesium_obj
    assert publish_cesium.relabel_provenance(objs) == []


def test_a_relabelled_mesh_publishes_with_its_provenance(cesium_obj,
                                                        tmp_path, caplog):
    folder, objs = cesium_obj
    assert relabel(folder, tmp_path)["ok"]
    with caplog.at_level(logging.WARNING):
        (note,) = publish_cesium.relabel_provenance(objs)
    assert "RELABELLED EPSG:32753 -> EPSG:32653" in note
    assert "relabelled-hemisphere" in caplog.text


def test_a_mesh_edited_after_its_relabel_is_refused(cesium_obj, tmp_path):
    folder, objs = cesium_obj
    assert relabel(folder, tmp_path)["ok"]
    sidecar = folder / "NA167_H2075_048.obj.rsInfo"
    sidecar.write_bytes(sidecar.read_bytes().replace(b"53N", b"53S", 1))
    with pytest.raises(PlacementError) as refused:
        publish_cesium.relabel_provenance(objs)
    assert "relabel-disagrees" in str(refused.value)


def test_main_plans_with_the_provenance_and_refuses_an_edited_relabel(
        cesium_obj, tmp_path, monkeypatch):
    """The function alone is not the guard: main() must call it (review
    2026-10-03 - dropping the call failed no test). A dry run puts the
    provenance in the plan; a sidecar edited after its relabel - labels
    intact, so placement alone would pass it - refuses the publish."""
    folder, _ = cesium_obj
    assert relabel(folder, tmp_path)["ok"]
    log = tmp_path / "flight_log_53N.txt"
    log.write_text(NA167_NAV_LOG, encoding="ascii")
    plan_json = tmp_path / "plan.json"
    monkeypatch.setattr(sys, "argv", [
        "publish_cesium.py", "--name", "relabel-test", "--dir", str(folder),
        "--flight-log", str(log), "--no-geoid", "--dry-run",
        "--plan-json", str(plan_json),
        "--staging", str(tmp_path / "staging")])
    assert publish_cesium.main() == 0
    plan = json.loads(plan_json.read_text(encoding="utf-8"))
    (note,) = plan["relabel"]
    assert "RELABELLED EPSG:32753 -> EPSG:32653" in note
    assert abs(plan["lon"] - 133.9496) < 1e-3
    assert abs(plan["lat"] - 5.6720) < 1e-3
    sidecar = folder / "NA167_H2075_048.obj.rsInfo"
    sidecar.write_bytes(sidecar.read_bytes().replace(
        b'authorComment=""', b'authorComment="edited"'))
    plan_json.unlink()
    with pytest.raises(PlacementError) as refused:
        publish_cesium.main()
    assert "relabel-disagrees" in str(refused.value)
    assert not plan_json.exists(), "a refused publish wrote its plan"
