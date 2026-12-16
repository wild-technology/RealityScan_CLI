"""Per-feature merge planning: 3D extents, box assignment, ceiling-aware
staged plans (PRODUCT_READINESS must-fix 1 groundwork)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.feature_merge import (
    FeatureBox, assign_components, component_extent, load_feature_boxes,
    load_nav_positions, plan_feature_merge, plan_features)

NAV = {
    "L_a.jpg": (0.0, 0.0, -5.0), "R_a.jpg": (0.17, 0.0, -5.0),
    "L_m.jpg": (10.0, 2.0, 12.0), "R_m.jpg": (10.17, 2.0, 12.0),
}


def _c(key, cams, members):
    return {"key": key, "rsalign": key + ".rsalign",
            "camera_count": cams, "members": members}


def test_component_extent_carries_z_and_refuses_to_invent():
    ext = component_extent(["L_a.jpg", "R_a.jpg", "missing.jpg"], NAV)
    assert ext["bbox"][2] == -5.0 and ext["bbox"][5] == -5.0
    assert ext["with_nav"] == 2 and ext["members"] == 3
    assert component_extent(["nope.jpg"], NAV) is None


def test_assignment_specific_box_wins_and_unlocatable_is_flagged():
    boxes = [FeatureBox("mast_a", zmin=5.0),          # anything high
             FeatureBox("hull")]                       # catch-all
    comps = [_c("hullish", 100, ["L_a.jpg", "R_a.jpg"]),
             _c("masty", 40, ["L_m.jpg", "R_m.jpg"]),
             _c("ghost", 10, ["unknown.jpg"])]
    out = assign_components(comps, NAV, boxes, default_feature="hull")
    assert [c["key"] for c in out["mast_a"]] == ["masty"]
    assert [c["key"] for c in out["hull"]] == ["hullish"]
    assert [c["key"] for c in out["_unassigned"]] == ["ghost"]


def test_plan_single_stage_when_it_fits():
    comps = [_c("z1", 3000, []), _c("z2", 2000, [])]
    plan = plan_feature_merge(comps, ceiling=34000)
    assert len(plan) == 1
    assert plan[0].est_scene_cameras == 5000


def test_plan_accepts_the_measured_on2026_fusion_shape():
    # the ACCEPTED attempt-1 fusion: 10 components, 34,105 cams, fit in
    # 262 GB - a ceiling of 34,200 admits it in one stage
    sizes = [4442, 4119, 3734, 3592, 3363, 3288, 3134, 2846, 2650, 2937]
    plan = plan_feature_merge([_c(f"z{i}", s, []) for i, s in enumerate(sizes)],
                              ceiling=34200)
    assert len(plan) == 1 and plan[0].est_scene_cameras == sum(sizes)


def test_plan_refuses_over_ceiling_totals_because_counts_are_additive():
    # staged fold-into-core cannot escape the ceiling: the final scene
    # holds ~the total. The planner must refuse, naming operator options.
    sizes = [4442, 4119, 3734, 3592, 3363, 3288, 3134, 2846, 2650, 2614, 2262]
    with pytest.raises(ValueError) as exc:
        plan_feature_merge([_c(f"z{i}", s, []) for i, s in enumerate(sizes)],
                           ceiling=34000)
    assert "additive" in str(exc.value)
    assert "redraw" in str(exc.value)


def test_plan_empty_feature_is_empty_plan():
    assert plan_feature_merge([], ceiling=34000) == []


def test_load_nav_positions_and_boxes(tmp_path):
    log = tmp_path / "flight_log_run2.txt"
    log.write_text(
        "filename;x;y;alt;acc\nL_a.jpg;1;2;3;0.02\nbad;row\n",
        encoding="utf-8")
    nav = load_nav_positions(str(log))
    assert nav == {"L_a.jpg": (1.0, 2.0, 3.0)}

    fj = tmp_path / "features.json"
    fj.write_text(
        '{"confirmed": false, "default_feature": "hull", "features": ['
        '{"name": "mast_a", "xmin": 8, "xmax": 12, "zmin": 4},'
        '{"name": "hull"}]}', encoding="utf-8")
    boxes, default, confirmed = load_feature_boxes(str(fj))
    assert [b.name for b in boxes] == ["mast_a", "hull"]
    assert default == "hull" and confirmed is False
    assert boxes[0].contains((10, 0, 6)) and not boxes[0].contains((10, 0, 0))


# --------------- absolute-path flight-log rows (C-20260827-06)
# export_rs_flightlog --path-mode=absolute keys nav by the canonical pool
# PATH while component manifests carry basenames; exact-string matching
# made every component "no nav extent" and the driver could reach DONE
# with an empty feature plan.

ABS_NAV = {
    r"M:\pool\cammid\L_a.jpg": (0.0, 0.0, -5.0),
    r"M:\pool\cammid\R_a.jpg": (0.17, 0.0, -5.0),
    r"M:\pool\camupper\L_m.jpg": (10.0, 2.0, 12.0),
}


def test_absolute_keyed_nav_matches_basename_members():
    ext = component_extent(["L_a.jpg", "R_a.jpg", "missing.jpg"], ABS_NAV)
    assert ext is not None and ext["with_nav"] == 2 and ext["members"] == 3


def test_matching_is_case_insensitive_like_the_batcher():
    # Windows filesystems are case-insensitive; a log spelling .JPG
    # against a manifest spelling .jpg must still match.
    ext = component_extent(["l_A.JPG"], ABS_NAV)
    assert ext is not None and ext["with_nav"] == 1


def test_nav_basename_collision_is_a_loud_error_listing_both():
    nav = {r"M:\a\x.jpg": (0.0, 0.0, 0.0), r"M:\b\x.jpg": (1.0, 1.0, 1.0)}
    with pytest.raises(ValueError) as exc:
        component_extent(["x.jpg"], nav)
    msg = str(exc.value)
    assert r"M:\a\x.jpg" in msg and r"M:\b\x.jpg" in msg


def test_assignment_works_end_to_end_with_absolute_keyed_nav():
    boxes = [FeatureBox("mast_a", zmin=5.0), FeatureBox("hull")]
    comps = [_c("hullish", 100, ["L_a.jpg", "R_a.jpg"]),
             _c("masty", 40, ["L_m.jpg"])]
    out = assign_components(comps, ABS_NAV, boxes, default_feature="hull")
    assert [c["key"] for c in out["mast_a"]] == ["masty"]
    assert [c["key"] for c in out["hull"]] == ["hullish"]
    assert out["_unassigned"] == []


def test_load_nav_positions_keys_absolute_rows_by_basename(tmp_path):
    log = tmp_path / "flight_log_pool.txt"
    log.write_text(
        "filename;x;y;alt;acc\n"
        "M:\\pool\\cammid\\L_a.jpg;1;2;3;0.02\n",
        encoding="utf-8")
    nav = load_nav_positions(str(log))
    assert nav == {"L_a.jpg": (1.0, 2.0, 3.0)}


def test_load_nav_positions_collision_raises_listing_both(tmp_path):
    log = tmp_path / "flight_log_pool.txt"
    log.write_text(
        "filename;x;y;alt;acc\n"
        "M:\\a\\L_a.jpg;1;2;3;0.02\n"
        "M:\\b\\L_a.jpg;4;5;6;0.02\n",
        encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        load_nav_positions(str(log))
    msg = str(exc.value)
    assert r"M:\a\L_a.jpg" in msg and r"M:\b\L_a.jpg" in msg


# --------------- stage F gate: the planner REFUSES an all-unassigned set
# The policy of testing/run_on2026_run2.stage_features, moved into
# feature_merge.plan_features on 2026-10-04 when that driver was archived
# (archive/campaign_drivers/); these three cases were the driver's and now
# hold the planner, with the feature file and the nav log read back
# through the module's own loaders.

CEILING = 37000     # run2's merge ceiling (owner decision, commit 83339f7)


def _plan_inputs(tmp_path, nav_row_name, confirmed=True):
    """(boxes, default, confirmed, nav) from a tmp features.json (one
    catch-all 'hull' box) and a one-row nav log, so an absolute-path row
    still goes through load_nav_positions end to end."""
    features = tmp_path / "features.json"
    features.write_text(
        '{"confirmed": %s, "default_feature": "hull", '
        '"features": [{"name": "hull"}]}'
        % ("true" if confirmed else "false"), encoding="utf-8")
    nav = tmp_path / "flight_log_run2.txt"
    nav.write_text(f"filename;x;y;alt;acc\n{nav_row_name};1;2;3;0.02\n",
                   encoding="utf-8")
    boxes, default, ok = load_feature_boxes(str(features))
    return boxes, default, ok, load_nav_positions(str(nav))


def test_plan_features_refuses_when_every_component_is_unassigned(tmp_path):
    """An all-unassigned assignment used to WARN per component and then
    write an EMPTY plan - the chain reached DONE having delivered
    nothing (C-20260827-06)."""
    boxes, default, confirmed, nav = _plan_inputs(tmp_path, "unrelated.jpg")
    with pytest.raises(ValueError, match="no nav extent") as refused:
        plan_features([_c("zone_1_c0", 10, ["img_9.jpg"])], nav, boxes,
                      default, CEILING, confirmed=confirmed)
    assert "C-20260827-06" in str(refused.value)


def test_plan_features_plans_from_an_absolute_path_nav_log(tmp_path):
    """The pool-layout campaign shape: nav rows carry the canonical
    absolute path, manifests carry basenames."""
    boxes, default, confirmed, nav = _plan_inputs(
        tmp_path, r"M:\pool\cammid\img_9.jpg")
    plans, unassigned = plan_features(
        [_c("zone_1_c0", 10, ["img_9.jpg"])], nav, boxes, default, CEILING,
        confirmed=confirmed)
    assert plans == {"hull": {
        "components": [{"key": "zone_1_c0", "rsalign": "zone_1_c0.rsalign",
                        "camera_count": 10}],
        "total_cameras": 10, "stages": 1}}
    assert unassigned == []


def test_plan_features_survives_a_partially_unassigned_set(tmp_path):
    """The gate fires only when EVERY component is unlocatable - a single
    ghost component is returned for the caller to report, not an abort,
    and is delivered under no feature."""
    boxes, default, confirmed, nav = _plan_inputs(
        tmp_path, r"M:\pool\cammid\img_9.jpg")
    plans, unassigned = plan_features(
        [_c("zone_1_c0", 10, ["img_9.jpg"]),
         _c("zone_2_c0", 5, ["ghost.jpg"])],
        nav, boxes, default, CEILING, confirmed=confirmed)
    assert plans["hull"]["total_cameras"] == 10
    assert [c["key"] for c in plans["hull"]["components"]] == ["zone_1_c0"]
    assert [c["key"] for c in unassigned] == ["zone_2_c0"]
    assert unassigned[0]["extent"] is None


def test_plan_features_refuses_an_unconfirmed_feature_file(tmp_path):
    """features.json "confirmed": false is an owner gate; the driver
    refused before planning, and so does the planner now."""
    boxes, default, confirmed, nav = _plan_inputs(
        tmp_path, "img_9.jpg", confirmed=False)
    assert confirmed is False
    with pytest.raises(ValueError, match="not confirmed"):
        plan_features([_c("zone_1_c0", 10, ["img_9.jpg"])], nav, boxes,
                      default, CEILING, confirmed=confirmed)


def test_plan_features_refuses_an_empty_component_list(tmp_path):
    boxes, default, confirmed, nav = _plan_inputs(tmp_path, "img_9.jpg")
    with pytest.raises(ValueError, match="no aligned components"):
        plan_features([], nav, boxes, default, CEILING, confirmed=confirmed)
