"""Standalone utilities that are not pipeline drivers.

Data preparation (geoall, poses2flightlog, decimator, timestamp_rename,
organize_by_date), the export-frame probe driver (probe_export_frames) and
the metric-scale report (scale_oracle). Each one runs as a
script from the repository root, e.g. ``py -3.13 tools/geoall.py --help``,
and puts the repository root on ``sys.path`` itself so ``modules`` and
``module_base`` resolve. The package marker lets the test suite import
them as ``from tools import geoall``.
"""
