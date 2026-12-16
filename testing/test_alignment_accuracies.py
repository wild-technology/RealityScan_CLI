#!/usr/bin/env python3
"""Pins the prior accuracies this pipeline hands RealityScan.

Owner decision 2026-10-03 (answer 1, "Should I loosen the prior
accuracies? Yes"), under the owner's policy "always err on the side of
conservative for accuracies with RealityScan": a stated accuracy is never
TIGHTER than the evidence supports or an owner decision. FINDINGS
2026-10-03, prior accuracies loosened; rs-reference 07 sec. 3.2.

What that means for each place an accuracy is stated:

- `Metadata/AlignmentParams.xml` (the GLOBAL camera-prior, control-point
  and defined-distance accuracies every align script replays): each value
  is the LARGER of RealityScan's documented default for its slot and the
  loosest per-image accuracy the flight-log writers state for that slot.
  The flight log's per-image accuracies are the ones in force for the
  images whose rows state them (Help, appbasics/camerasettings_priors,
  Accuracy settings source; rs-reference 07 sec. 2.6, 6.2), so a global
  only reaches a row that states none - and no such row may then be
  claimed tighter than the default or than any camera's own row.
- The per-image writers (`modules/georeference/georeference_images.py`
  PRIOR_ACCURACY_DEFAULTS / MOUNTS / ASSUMED_MOUNT_DEFAULTS, shared by
  geoall.py; `modules/cameras.json` mirrors them): no orientation accuracy
  below the 15 deg of the 2026-07-26 owner decision (rs-reference 07
  sec. 6.4), and no exemption: the legacy pitch accuracies (camupper/
  cammid 10, camlower 5 until then) were raised to the floor by the
  owner's decision of 2026-10-06 (HANDOFF 2026-10-03 decision 9; FINDINGS
  2026-10-06). They are pinned EXACTLY at 15 in both writers, so a later
  change to a legacy cruise's flight log is deliberate.

The file must also stay readable the way the align scripts read it: the
same 35 entries through `flightlog_format.read_entries` and through
`rs_preflight.cmd_set_list` (the emulation of the cmd loop;
`testing/test_align_all_keys.py` runs the real loop under cmd over the
shipped file, and `test_rs_preflight.py` holds the emulation to cmd).

Nothing here starts RealityScan. Run:
    py -3.13 -m pytest testing/test_alignment_accuracies.py -q
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, REPO)

from tools import geoall  # noqa: E402
from modules import flightlog_format, rs_preflight  # noqa: E402
from modules.georeference import georeference_images as geo  # noqa: E402

PARAMS = os.path.join(REPO, 'modules', 'realityscan_interface', 'RS_CLI',
                      'Metadata', 'AlignmentParams.xml')
CAMERAS_JSON = os.path.join(REPO, 'modules', 'cameras.json')

# The 35 keys of the owner's GUI export, as shipped before 2026-10-03: the
# loosening changed values only (rs-reference 07 sec. 4.2).
KEYS = frozenset({
    's237l', 'sfmFeatureDetectionQuality', 's251l', 'sfmMaxFeaturesPerImage',
    'sfmForceComponentRematch', 'sfmDistortionModel',
    'sfmCameraPriorAccuracyRoll', 'sfmMaxFeatureReprojectionError',
    'sfmMaxFeaturesPerMpx', 'sfmGPUAcceleration',
    'sfmBackgroundDetectThreadPriority', 'sfmCameraPriorWeightOrientation',
    's236l', 'sfmEnableCameraPrior', 'lisPreferImagesAsFeatureSource',
    'sfmCameraPriorWeight', 'sfmImagesOverlap', 'sfmCameraDepthmapWeight',
    'sfmControPointImageMeasAccuracy', 'sfmPreselectorFeatures',
    'sfmDetectorSensitivity', 'sfmImageDownscaleFactorDraftMode',
    'sfmMergeGeoreferencedComponents', 's252l', 'sfmCameraPriorAccuracyPitch',
    'sfmFinalModelOptimizationDraftMode', 'sfmCameraPriorAccuracyYaw',
    'sfmImagesOverlapDraftMode', 'sfmBackgroundDetectFeatures',
    'sfmImageDownscaleFactor', 's235l', 's253l',
    'sfmAutoReconRegionAfterAlignment', 'sfmEnableAutoSuggestions', 's254l',
})

# RealityScan 2.2's documented default for each accuracy slot [OFFICIAL:
# Help tutorials/setkeyvaluetable, read 2026-10-03]. The s2NNl ids are the
# GUI exporter's names for the documented keys; which id is which slot is
# INFERRED from slot order and magnitude (rs-reference 03 sec. 4.4).
HELP_DEFAULTS = {
    's235l': 10.0,                              # sfmCameraPriorAccuracyX, m
    's236l': 10.0,                              # sfmCameraPriorAccuracyY, m
    's237l': 20.0,                              # sfmCameraPriorAccuracyZ, m
    'sfmCameraPriorAccuracyYaw': 10.0,          # deg
    'sfmCameraPriorAccuracyPitch': 10.0,        # deg
    'sfmCameraPriorAccuracyRoll': 10.0,         # deg
    'sfmControPointImageMeasAccuracy': 2.0,     # px (Epic's spelling)
    's251l': 0.05,                              # sfmControlPointXAccuracy, m
    's252l': 0.05,                              # sfmControlPointYAccuracy, m
    's253l': 0.10,                              # sfmControlPointZAccuracy, m
    's254l': 0.10,                              # sfmDefinedDistanceAccuracy
}

# What the policy gives, written exactly as the file carries it. Each has
# its reason in an XML comment right above its row.
POLICY_VALUES = {
    's235l': '10.0',     # default 10 = the writers' 10 m
    's236l': '10.0',     # default 10 = the writers' 10 m
    's237l': '20.0',     # default 20 > the writers' 1.0 m
    'sfmCameraPriorAccuracyYaw': '15.0',    # writers 15 > default 10
    'sfmCameraPriorAccuracyPitch': '30.0',  # loosest writer pitch 30 > 10
    'sfmCameraPriorAccuracyRoll': '15.0',   # writers 15 > default 10
    's251l': '0.05',     # default; no control point ever imported
    's252l': '0.05',
    's253l': '0.1',
    's254l': '0.1',      # default; no distance constraint ever defined
    'sfmControPointImageMeasAccuracy': '4.0',   # unchanged, looser than 2.0
}

# The flight-log column each global camera-prior accuracy stands in for.
COLUMN_OF = {
    's235l': 'X Accuracy',
    's236l': 'Y Accuracy',
    's237l': 'Alt Accuracy',
    'sfmCameraPriorAccuracyYaw': 'Yaw Accuracy',
    'sfmCameraPriorAccuracyPitch': 'Pitch Accuracy',
    'sfmCameraPriorAccuracyRoll': 'Roll Accuracy',
}

# The owner decision of 2026-07-26: orientation priors at a conservative
# 15 deg (FINDINGS 2026-07-26 OWNER DECISION; rs-reference 07 sec. 6.4).
OWNER_ORIENTATION_FLOOR_DEG = 15.0

# The legacy pitch accuracies, decided by the owner on 2026-10-06
# (HANDOFF 2026-10-03 decision 9): exactly the floor, no longer exempt.
# family -> its pitch accuracy, held EXACTLY.
LEGACY_PITCH_DECIDED = {
    'legacy_camupper': 15.0,
    'legacy_cammid': 15.0,
    'legacy_camlower': 15.0,
}
# The FILENAMES rows of those families (geoall writes one row per name).
LEGACY_NAMES = {
    'camupper_20231104020854.jpg': 'legacy_camupper',
    'cammid_20231104020854.jpg': 'legacy_cammid',
    'camlower_20231104020854.jpg': 'legacy_camlower',
}

# One filename per family the writers resolve, plus the three fallbacks:
# an unmeasured mount (starboard), an unknown family, and a VOYIS eye
# (no pitch prior at all).
FILENAMES = (
    'zeuss_20231104020854.jpg',
    'camupper_20231104020854.jpg',
    'cammid_20231104020854.jpg',
    'camlower_20231104020854.jpg',
    'P231C0003_20231103235906.jpg',
    'C231C0003_20231103235906.jpg',
    'U001C6642_20241117052233.png',
    'S231C0003_20231103235906.jpg',
    '20240814120000_na168upper.jpg',
    '20240814120000_na168still.jpg',
    '20240814120000_sonystill.jpg',
    'mystery_cam_0001.jpg',
    'L_2024-08-14_12-00-00.jpg',
)


def _entries() -> dict:
    return flightlog_format.read_entries(PARAMS)


def _writer_claims() -> dict:
    """Flight-log column -> every value the per-image writers can state for
    it with their defaults (the knobs on geoall.py and the module default to
    these tables)."""
    pitch = {m['p_acc'] for m in geo.MOUNTS.values() if m is not None}
    pitch.add(geo.ASSUMED_MOUNT_DEFAULTS['p_acc'])
    return {
        'X Accuracy': {geo.PRIOR_ACCURACY_DEFAULTS['pos_xy']},
        'Y Accuracy': {geo.PRIOR_ACCURACY_DEFAULTS['pos_xy']},
        'Alt Accuracy': {geo.PRIOR_ACCURACY_DEFAULTS['alt']},
        'Yaw Accuracy': {geo.PRIOR_ACCURACY_DEFAULTS['yaw']},
        'Pitch Accuracy': pitch,
        'Roll Accuracy': {geo.PRIOR_ACCURACY_DEFAULTS['roll']},
    }


# ------------------------------------------------------------ the file


def test_the_file_round_trips_through_both_readers():
    """read_entries and the cmd-loop emulation see the same 35 pairs in the
    same order; the gate's own comparison finds nothing to say."""
    entries = _entries()
    assert len(entries) == 35
    assert rs_preflight.cmd_set_list(PARAMS) == list(entries.items())
    assert rs_preflight._cmd_loop_problem(PARAMS, entries) is None


def test_the_35_keys_are_intact():
    assert set(_entries()) == KEYS


def test_the_file_is_ascii_crlf_and_its_comments_are_cmd_safe():
    """CRLF like every file here; no double quote in a comment (the cmd loop
    splits lines on it and would read a comment line as a setting) and no
    double hyphen (not allowed inside an XML comment). docs/CONVENTIONS.md,
    Workflow scripts: comments carry no double quotes and no double
    hyphens."""
    with open(PARAMS, 'rb') as handle:
        data = handle.read()
    assert data.isascii()
    assert b'\n' not in data.replace(b'\r\n', b'')
    text = data.decode('ascii')
    comments = re.findall(r'<!--(.*?)-->', text, re.S)
    assert comments, 'the accuracies lost their justification'
    for body in comments:
        assert '--' not in body
        assert '"' not in body


@pytest.mark.parametrize('key,expected', sorted(POLICY_VALUES.items()))
def test_the_values_are_the_policy_values(key, expected):
    assert _entries()[key] == expected


@pytest.mark.parametrize('key,default', sorted(HELP_DEFAULTS.items()))
def test_no_accuracy_is_tighter_than_realityscans_default(key, default):
    assert float(_entries()[key]) >= default


@pytest.mark.parametrize('key,column', sorted(COLUMN_OF.items()))
def test_no_camera_prior_accuracy_is_tighter_than_the_per_image_writers(
        key, column):
    """The global stands in for any row that states no accuracy, so it may
    claim no more than the LOOSEST value a writer states for that column -
    otherwise an image of that camera would be claimed tighter than its own
    row would claim it."""
    assert float(_entries()[key]) >= max(_writer_claims()[column])


@pytest.mark.parametrize('key', [
    's235l', 's236l', 's237l', 's251l', 's254l',
    'sfmCameraPriorAccuracyYaw', 'sfmCameraPriorAccuracyPitch',
    'sfmCameraPriorAccuracyRoll'])
def test_every_set_accuracy_is_justified_right_above_its_row(key):
    """Comment WHY next to the value: the comment block immediately above
    the row names the slot it justifies (s252l and s253l share the s251l
    block)."""
    lines = open(PARAMS, encoding='ascii').read().splitlines()
    row = next(i for i, line in enumerate(lines)
               if f'<entry key="{key}" ' in line)
    assert lines[row - 1].rstrip().endswith('-->'), key
    start = max(i for i in range(row) if '<!--' in lines[i])
    block = ' '.join(lines[start:row])
    slot = {'sfmCameraPriorAccuracyYaw': 'yaw',
            'sfmCameraPriorAccuracyPitch': 'pitch',
            'sfmCameraPriorAccuracyRoll': 'roll'}.get(key, key)
    assert slot in block, (key, block)
    assert 'Was ' in block or key == 's251l', (key, block)


# ------------------------------------------------- the per-image writers


def _geoall_rows(tmp_path):
    images = [{
        'FILENAME': name, 'CAMERA_TYPE': 'cam', 'UTM_X': 383832.75,
        'UTM_Y': 627047.15, 'ALTITUDE_EST': -1152.55, 'HEADING_MAG': 128.7,
        'PITCH_VEHICLE': 0.9, 'ROLL_VEHICLE': 0.95,
    } for name in FILENAMES]
    path = geoall.generate_flight_log(images, 'H9999', '53N', str(tmp_path))
    with open(path, encoding='utf-8') as handle:
        header = handle.readline().rstrip('\n').split(';')
        rows = [dict(zip(header, line.rstrip('\n').split(';')))
                for line in handle if line.strip()]
    assert len(rows) == len(FILENAMES)
    return rows


def test_no_row_geoall_writes_claims_more_slack_than_the_globals(tmp_path):
    """The rows the canonical writer actually writes, family by family: no
    global camera-prior accuracy is tighter than any of them."""
    entries = _entries()
    for row in _geoall_rows(tmp_path):
        for key, column in COLUMN_OF.items():
            if row[column] == '':
                continue  # no prior in this column, nothing claimed
            assert float(entries[key]) >= float(row[column]), (
                row['Name'], column, row[column], entries[key])


def test_the_module_writer_states_nothing_looser_than_the_globals():
    """The georeference module's per-image values (the same tables, its
    own accessors) are bounded by the globals too."""
    logging.disable(logging.CRITICAL)
    try:
        module = geo.GeoreferenceImages(logging.getLogger('test'))
    finally:
        logging.disable(logging.NOTSET)
    entries = _entries()
    assert float(entries['s235l']) >= module._accuracy(
        'geo_pos_accuracy_m', 'pos_xy')
    assert float(entries['s237l']) >= module._accuracy(
        'geo_alt_accuracy_m', 'alt')
    assert float(entries['sfmCameraPriorAccuracyYaw']) >= module._accuracy(
        'geo_orientation_accuracy_deg', 'yaw')
    assert float(entries['sfmCameraPriorAccuracyRoll']) >= module._accuracy(
        'geo_orientation_accuracy_deg', 'roll')
    for name in FILENAMES:
        pitch_acc = module._get_camera_pitch_accuracy(name)
        if pitch_acc is not None:
            assert float(entries['sfmCameraPriorAccuracyPitch']) >= pitch_acc


def test_no_writer_orientation_accuracy_is_below_the_owner_decision(tmp_path):
    """2026-07-26: orientation priors at a conservative 15 deg. Every mount,
    the yaw/roll defaults and the assumed mount; and the rows geoall writes
    for every family. Since the owner's decision of 2026-10-06 there is no
    exemption: the legacy pitch rows are under the floor like every row."""
    floor = OWNER_ORIENTATION_FLOOR_DEG
    for family, mount in geo.MOUNTS.items():
        if mount is None:
            continue
        assert mount['p_acc'] >= floor, family
    assert geo.PRIOR_ACCURACY_DEFAULTS['yaw'] >= floor
    assert geo.PRIOR_ACCURACY_DEFAULTS['roll'] >= floor
    assert geo.ASSUMED_MOUNT_DEFAULTS['p_acc'] >= floor
    for row in _geoall_rows(tmp_path):
        for column in ('Yaw Accuracy', 'Pitch Accuracy', 'Roll Accuracy'):
            if row[column] == '':
                continue
            assert float(row[column]) >= floor, (row['Name'], column)


def test_cameras_json_states_no_orientation_below_the_owner_decision():
    """cameras.json mirrors the runtime tables (test_rig_mounts.py holds
    the mirror byte for byte); here it is held to the floor itself, with no
    exemption since the owner's decision of 2026-10-06. The rigs section is
    DATA-ONLY (no consumer) and its ON2026 10 deg is a later, rig-specific
    owner-authorized A/B result (2026-08-08), so it is outside this floor
    and listed for the owner instead."""
    with open(CAMERAS_JSON, encoding='utf-8') as handle:
        data = json.load(handle)
    floor = OWNER_ORIENTATION_FLOOR_DEG
    defaults = data['defaults']
    assert defaults['orientation_accuracy_deg']['yaw'] >= floor
    assert defaults['orientation_accuracy_deg']['roll'] >= floor
    assert defaults['assumed_mount']['pitch_accuracy_deg'] >= floor
    for family in data['families']:
        if family['mount'] is None:
            continue
        assert family['mount']['p_acc'] >= floor, family['family']


def test_no_family_is_below_the_floor_and_the_legacy_rows_sit_on_it():
    """The exemption is gone (owner, 2026-10-06): no family's pitch
    accuracy is below the floor, in the runtime table or in cameras.json,
    and the three legacy families state exactly the decided value."""
    floor = OWNER_ORIENTATION_FLOOR_DEG
    below = {family for family, mount in geo.MOUNTS.items()
             if mount is not None and mount['p_acc'] < floor}
    assert below == set()
    with open(CAMERAS_JSON, encoding='utf-8') as handle:
        data = json.load(handle)
    below_json = {family['family'] for family in data['families']
                  if family['mount'] is not None
                  and family['mount']['p_acc'] < floor}
    assert below_json == set()
    for family, value in LEGACY_PITCH_DECIDED.items():
        assert value == floor, family
        assert geo.MOUNTS[family]['p_acc'] == value, family
    json_acc = {family['family']: family['mount']['p_acc']
                for family in data['families'] if family['mount'] is not None}
    for family, value in LEGACY_PITCH_DECIDED.items():
        assert json_acc[family] == value, family
    assert set(LEGACY_NAMES.values()) == set(LEGACY_PITCH_DECIDED)
    assert set(LEGACY_NAMES) <= set(FILENAMES)


@pytest.mark.parametrize('name,family', sorted(LEGACY_NAMES.items()))
def test_the_legacy_pitch_accuracies_are_the_owners_15_in_both_writers(
        name, family):
    """Pinned where they land (owner decision 2026-10-06, HANDOFF
    2026-10-03 decision 9): both writers state exactly 15 deg for the
    family's filenames."""
    expected = LEGACY_PITCH_DECIDED[family]
    assert geoall.get_camera_pitch_accuracy(name) == expected
    logging.disable(logging.CRITICAL)
    try:
        module = geo.GeoreferenceImages(logging.getLogger('test'))
        assert module._get_camera_pitch_accuracy(name) == expected
    finally:
        logging.disable(logging.NOTSET)


if __name__ == '__main__':
    sys.exit(pytest.main([__file__, '-v']))
