#!/usr/bin/env python3
"""Command-line front end for the metric-scale oracle in modules/.

The oracle itself lives in modules/scale_oracle.py because merge_zones calls
it as a DELIVERABLE GATE before generating any model, and a gate must not live
beside the unit tests or the tools. This script prints one row per component
WITH the gate's verdict, which `python -m modules.scale_oracle` does not:

    py -3.13 tools/scale_oracle.py <components_dir> <flight_log>

(It was testing/scale_oracle.py until 2026-12-16; older log entries cite that
path.) There is exactly ONE implementation (modules/scale_oracle.py); nothing
is duplicated here. Prefer importing `modules.scale_oracle` in new code.
"""
from __future__ import annotations

import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from modules.scale_oracle import report, verdict  # noqa: E402

if __name__ == '__main__':
    if len(sys.argv) != 3:
        print('usage: scale_oracle.py <components_dir> <flight_log>')
        raise SystemExit(2)
    for row in report(sys.argv[1], sys.argv[2]):
        status, why = verdict(row)
        print('c{component}: {cameras:5d} cams  scale {median:.3f}  '
              'IQR {iqr_low:.3f}-{iqr_high:.3f}'.format(**row)
              + f'  [{status.upper()}] {why}')
