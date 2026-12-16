"""Verify, BEFORE RealityScan is asked to do anything, that it will read the
settings this pipeline believes it is giving it.

THE BUG THIS EXISTS TO PREVENT (NA167, 2026-10-01, silent like the rest):

Every NA167 deliverable went out in LOCAL coordinates and the Cesium
dry-run put a mesh on the equator. The export presets carried
`MvsExportcoordinatesystemtype=0`. RealityScan exported exactly what the
file said, exit code 0, and nothing in this repo had ever read a params
file's CONTENT or the defaults RealityScan keeps in the registry - so a
wrong value, a key a preset forgot to name, an install xml reverted by an
update, or an app setting a GUI session had changed all looked like
success.

`modules/flightlog_format.py` already solved one case of this (a format
GUID missing from the install's flightlogs.xml). This module generalises
that check-and-repair to everything a run depends on, in six tiers:

    install         RealityScan.exe resolves; which build the registry names
    first-launch    RealityScan has been started once under this account
    install-xml     the format GUIDs the params files name are installed
    params-xml      each params file exists, parses, and names every key
                    of its dialog (Metadata/_gui_reference)
    app-settings    the app-global pins (Metadata/AppSettingsPins.xml)
    reconstruction  the mvs* keys -calculateHighModel runs on

check() only reads. gate() repairs what the policy allows and raises
PreflightError when anything still blocks; the launchers call it before
every execution. Everything here FAILS CLOSED and says what to do next: a
check that returns "nothing to report" because it could not read its
input is the failure mode this module exists to remove.

Stdlib-only at import. The hand-run .bat files call
`python -m modules.rs_preflight` with whatever interpreter is on PATH, so
nothing here may need a package, and flightlog_format (which imports the
launcher module) is imported lazily, inside the functions that use it.

EXIT CODES. This module's command line returns 0 ok, 2 blocked, 3
RealityScan absent, 4 asked wrongly. A workflow .bat can stop with two more
that never come from here: SetVariables.bat returns 1 when it finds no
RealityScan.exe at all and 5 when the gate could not be RUN (no Python
interpreter, a checkout without this file, an interpreter that died with a
negative code). A launcher that sees 5 has not been given a verdict.
"""

from __future__ import annotations

import argparse
import codecs
import contextlib
import dataclasses
import hashlib
import json
import ntpath
import os
import re
import secrets
import shutil
import struct
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from xml.sax.saxutils import escape as _xml_escape

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
METADATA_DIR = os.path.join(_REPO, 'modules', 'realityscan_interface',
                            'RS_CLI', 'Metadata')
REFERENCE_DIRNAME = '_gui_reference'
MANIFEST_NAME = 'manifest.xml'
PINS_NAME = 'AppSettingsPins.xml'
RECONSTRUCTION_NAME = 'ReconstructionParams.xml'

# ---------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------

OK, FIXED, WARN, FIXABLE, BLOCK = 'OK', 'FIXED', 'WARN', 'FIXABLE', 'BLOCK'
SEVERITIES = (OK, FIXED, WARN, FIXABLE, BLOCK)

TIER_GATE = 'gate'
TIER_INSTALL = 'install'
TIER_FIRST_LAUNCH = 'first-launch'
TIER_INSTALL_XML = 'install-xml'
TIER_PARAMS = 'params-xml'
TIER_APP_SETTINGS = 'app-settings'
TIER_RECONSTRUCTION = 'reconstruction'
TIERS = (TIER_GATE, TIER_INSTALL, TIER_FIRST_LAUNCH, TIER_INSTALL_XML,
         TIER_PARAMS, TIER_APP_SETTINGS, TIER_RECONSTRUCTION)

EXIT_OK = 0
EXIT_BLOCKED = 2
EXIT_ABSENT = 3
EXIT_USAGE = 4

MODES = ('boot', 'reuse', 'attach')
POLICIES = ('auto', 'hybrid', 'refuse')

# Owner decision 2026-10-02: repair everything that can be repaired, on
# every execution, unattended (no manual step in the loop). `hybrid` is the cautious
# variant - repo and install files are still repaired, but app-global pins
# are NOT pushed into an instance that was already running (they persist
# into the owner's GUI session). `refuse` writes no file: a repairable
# problem in a file this execution reads becomes a BLOCK that names the
# command (an install format nothing in scope reads stays a WARN), and a pin
# that differs on a reused or attached instance blocks. A BOOT still sets
# the pins, as the boot line always has.
REPAIR_POLICY = 'auto'
REPAIR_ENV = 'RS_PREFLIGHT_REPAIR'

# What an export-profile finding is: a coordinate type 3, a type that is
# not the profile's, an incomplete key set, a drifted <require>.
#
# BLOCK since plan step 6. The export-frame probe (FINDINGS 2026-10-02,
# NA167 H2075) showed what each coordinate type, rotation and layer switch
# writes - type 2 with zero rotation centres the vertices and records the
# offset in the .rsInfo, per component - and the profiles were rewritten
# to match. So these findings stop the run, and the ones the manifest
# decides (frame, <require>) are repaired like any other drift.
#
# WARN is the STAGING setting, for the next time a profile has to stay
# wrong until a probe says what is right (it held the type 3 / type 0
# presets of 2026-10-01 until that probe): reported, never repaired,
# never blocking. Nothing else may be set here.
EXPORT_PROFILE_SEVERITY = BLOCK

BYPASS_ENV = 'RS_PREFLIGHT'
HANDSHAKE_ENV = 'RS_PREFLIGHT_DONE'
MODE_ENV = 'RS_PREFLIGHT_MODE'
WORKFLOW_ENV = 'RS_WORKFLOW'

# THE EXPORT FRAME (plan step 6), carried in ONE variable by
# ExportDeliverables.bat and the export drivers (export_deliverables.py,
# finish_model.py, run_decimate.py: their local-frame option sets it,
# export_deliverables.apply_frame). RS_ALLOW_UNPINNED_CRS=1: the campaign
# is deliberately NOT georeferenced - the type 0 profiles, no LAS, nothing
# publishable. Anything else: georeferenced - the type 1 / type 2
# profiles, with RS_PROJECT_CRS required. One variable, because a frame
# name beside the permission admits the state "georeferenced, CRS not
# pinned", which is the NA167 failure itself. The gate scopes those rows
# (Workflow.local_frame) by the same variable, read as the script reads
# it, so it checks the files the run will hand RealityScan and not their
# twins.
LOCAL_FRAME_ENV = 'RS_ALLOW_UNPINNED_CRS'
FRAME_GEOREFERENCED = 'georeferenced'
FRAME_LOCAL = 'local'
EXPORT_FRAMES = (FRAME_GEOREFERENCED, FRAME_LOCAL)

ALL_WORKFLOWS = 'all'
BASE_SCOPE = 'base'

REPORT_SCHEMA = 1

EXPORT_TYPE_KEY = 'MvsExportcoordinatesystemtype'
# RealityScan 2.2 ui.xml string order plus on-disk evidence (2026-10-02).
EXPORT_TYPES = {
    '0': 'Grid plane (local)',
    '1': 'Project output',
    '2': 'Shifted project output',
    '3': 'legacy Same as XMP',
}

# The build every [VERIFIED] fact in docs/rs-reference was measured on.
# Another build is not refused - it may be fine - but it is said out loud,
# because the registry layout and the key names below were read from this
# one.
KNOWN_BUILDS = ((2, 2, 0, 119430),)


class PreflightError(RuntimeError):
    """The preflight gate refuses this execution.

    `report` is the Report that says why (None when the refusal came
    before any check ran); `exit_code` is what the CLI returns for it.
    """

    def __init__(self, message: str, report: 'Report | None' = None,
                 exit_code: int = EXIT_BLOCKED) -> None:
        super().__init__(message)
        self.report = report
        self.exit_code = exit_code


class PreflightUsageError(PreflightError):
    """The gate was ASKED wrongly (unknown mode, unknown repair policy).

    Never a silent default: RS_PREFLIGHT_REPAIR=hybird falling back to
    `auto` would push pins into a GUI session the operator had just asked
    to protect.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message, None, EXIT_USAGE)


@dataclass(frozen=True)
class Finding:
    """One thing a tier established. `message` ends with what to do."""
    tier: str
    severity: str
    subject: str
    code: str
    message: str
    # The repair gate() runs for a FIXABLE finding; '' when the repair is
    # not the gate's to run (app pins are applied by the launcher).
    action: str = field(default='', compare=False, repr=False)

    def as_dict(self) -> dict:
        return {'tier': self.tier, 'severity': self.severity,
                'subject': self.subject, 'code': self.code,
                'message': self.message}


@dataclass
class Report:
    """What one check() or gate() established. Serialisable (as_dict)."""
    operation: str
    scope: str
    workflows: tuple
    mode: str
    policy: str
    exe: str | None
    install_dir: str | None
    metadata_dir: str
    build: str | None
    params: tuple
    findings: list
    pins: list
    stamp: str
    absent: bool = False
    bypassed: bool = False
    handshake: str | None = None
    cached: bool = False
    path: str | None = None
    # The export frame the scope was resolved for (Scope.frame).
    frame: str | None = None

    @property
    def blocked(self) -> bool:
        return any(f.severity == BLOCK for f in self.findings)

    @property
    def ok(self) -> bool:
        return not self.blocked

    @property
    def exit_code(self) -> int:
        if self.absent:
            return EXIT_ABSENT
        return EXIT_BLOCKED if self.blocked else EXIT_OK

    def counts(self) -> dict:
        return {severity: sum(1 for f in self.findings
                              if f.severity == severity)
                for severity in SEVERITIES}

    def pin_set_args(self) -> list:
        """The `-set` arguments the launcher applies for this execution:
        ['-set', 'key=value', ...]. Empty when the policy keeps pins off a
        reused or attached instance, and when the gate was bypassed."""
        args: list = []
        for pin in self.pins:
            if pin['apply']:
                args += ['-set', f"{pin['key']}={pin['value']}"]
        return args

    def pin_commands(self) -> list:
        """The same pins as one command each - [['-set', 'key=value'], ...]
        - for a running instance, where every command is its own
        -delegateTo (docs/CONVENTIONS.md, Workflow scripts: one command
        per delegation)."""
        flat = self.pin_set_args()
        return [flat[i:i + 2] for i in range(0, len(flat), 2)]

    def as_dict(self) -> dict:
        return {
            'schema': REPORT_SCHEMA,
            'tool': 'rs_preflight',
            'stamp': self.stamp,
            'operation': self.operation,
            'ok': self.ok,
            'blocked': self.blocked,
            'absent': self.absent,
            'bypassed': self.bypassed,
            'handshake': self.handshake,
            'cached': self.cached,
            'exit_code': self.exit_code,
            'scope': self.scope,
            'workflows': list(self.workflows),
            'mode': self.mode,
            'policy': self.policy,
            'export_profile_severity': EXPORT_PROFILE_SEVERITY,
            'export_frame': self.frame,
            'exe': self.exe,
            'install_dir': self.install_dir,
            'metadata_dir': self.metadata_dir,
            'build': self.build,
            'params': list(self.params),
            'counts': self.counts(),
            'findings': [f.as_dict() for f in self.findings],
            'pins': [dict(pin) for pin in self.pins],
        }

    def text(self) -> str:
        """The report for a console: one line per finding, ASCII only."""
        what = ', '.join(self.workflows) or self.scope
        lines = [f'RealityScan preflight ({self.operation}) - {what} - '
                 f'mode {self.mode}, repair policy {self.policy}',
                 f'  executable : {self.exe or "NOT FOUND"}',
                 f'  build      : {self.build or "unknown"}',
                 f'  metadata   : {self.metadata_dir}']
        if self.scope == ALL_WORKFLOWS:
            lines.append('  frame      : both - every export profile, '
                         'local twins included')
        elif self.frame:
            lines.append(f'  frame      : {self.frame} ({LOCAL_FRAME_ENV}'
                         f'{"=1" if self.frame == FRAME_LOCAL else " not 1"})')
        for f in self.findings:
            lines.append(f'  [{f.severity:<7}] {f.tier:<14} {f.subject}: '
                         f'{f.message}')
        lines.append('Result: ' + self.summary())
        return _ascii('\n'.join(lines))

    def summary(self) -> str:
        counts = self.counts()
        if self.bypassed:
            verdict = 'BYPASSED'
        elif self.absent:
            verdict = 'REALITYSCAN ABSENT'
        else:
            verdict = 'BLOCKED' if self.blocked else 'OK'
        tally = ', '.join(f'{counts[s]} {s}' for s in
                          (BLOCK, FIXABLE, FIXED, WARN, OK))
        return f'{verdict} ({tally})' + (' [cached]' if self.cached else '')


def _ascii(text: str) -> str:
    """The cp1252 console crashes on anything else (CONTRIBUTING.md,
    Environment)."""
    return text.encode('ascii', 'backslashreplace').decode('ascii')


class _Log:
    """A logging.Logger, or stderr when the caller has none: a gate that
    repaired a file and said so nowhere would be a silent change."""

    def __init__(self, logger=None, stream=None) -> None:
        self.logger = logger
        self.stream = stream

    def _say(self, level: str, message: str, args: tuple) -> None:
        # printf-style arguments, as logging.Logger takes them:
        # flightlog_format logs its repairs through whatever it is handed.
        text = _ascii(str(message) % args if args else str(message))
        if self.logger is not None:
            getattr(self.logger, level)('%s', text)
        else:
            print(text, file=self.stream or sys.stderr)

    def info(self, message, *args) -> None:
        self._say('info', message, args)

    def warning(self, message, *args) -> None:
        self._say('warning', message, args)

    def error(self, message, *args) -> None:
        self._say('error', message, args)


def _flightlog_format():
    """modules.flightlog_format, imported when first needed (it imports the
    launcher module, and this one must stay importable on its own)."""
    try:
        from . import flightlog_format
    except ImportError:
        if _REPO not in sys.path:
            sys.path.insert(0, _REPO)
        from modules import flightlog_format
    return flightlog_format


def repair_policy(env=None) -> str:
    """REPAIR_POLICY, or the RS_PREFLIGHT_REPAIR override."""
    env = os.environ if env is None else env
    raw = (env.get(REPAIR_ENV) or '').strip().lower()
    if not raw:
        return REPAIR_POLICY
    if raw not in POLICIES:
        raise PreflightUsageError(
            f'{REPAIR_ENV}={env.get(REPAIR_ENV)!r} is not a repair policy. '
            f'Set it to one of: {", ".join(POLICIES)} - or unset it for '
            f'the default ({REPAIR_POLICY}).')
    return raw


def bypassed(env=None) -> bool:
    """Is the gate switched off - RS_PREFLIGHT=off, in any case - in this
    environment? THE definition: gate() asks here, and so does anything
    that has to say in advance what the launchers will do (wildscan's
    plan), so the two cannot come to mean different things. No other value
    is a bypass. (SetVariables.bat has to decide the same thing before any
    interpreter exists and compares the value itself.)"""
    env = os.environ if env is None else env
    return (env.get(BYPASS_ENV) or '').strip().lower() == 'off'


def export_frame(env=None) -> str:
    """The export frame this environment selects: FRAME_LOCAL when
    RS_ALLOW_UNPINNED_CRS is exactly 1, FRAME_GEOREFERENCED otherwise.

    Read as ExportDeliverables.bat reads it - `for /f "tokens=1,2"`, the
    first token "1" and no second, so `set X=1 && script` (which stores
    "1 ") is local and "1 1", "yes" or "true" are not - and as
    export_deliverables.local_frame_declared() does. The gate must pick
    the profiles the script picks; a reading of its own would check one
    frame's files while the run exported the other's.
    """
    env = os.environ if env is None else env
    tokens = [t for t in re.split(r'[ \t]+', env.get(LOCAL_FRAME_ENV) or '')
              if t]
    return FRAME_LOCAL if tokens == ['1'] else FRAME_GEOREFERENCED


def _unclear_frame(env) -> str | None:
    """RS_ALLOW_UNPINNED_CRS when it is set to something that is neither
    the local frame nor plainly off (0): the script then exports
    georeferenced, which an operator who typed `yes` did not mean."""
    raw = (env.get(LOCAL_FRAME_ENV) or '').strip(' \t')
    if raw in ('', '0') or export_frame(env) == FRAME_LOCAL:
        return None
    return raw


def fix_command(metadata_dir: str | None = None,
                install_dir: str | None = None) -> str:
    """The exact one-line cmd.exe command that performs every repair."""
    cmd = (f'cd /d "{_REPO}" && "{sys.executable}" '
           f'-m modules.rs_preflight --fix')
    if metadata_dir and not _same_path(metadata_dir, METADATA_DIR):
        cmd += f' --metadata-dir "{metadata_dir}"'
    if install_dir:
        cmd += f' --install-dir "{install_dir}"'
    return cmd


def _valid_policy(policy: str) -> str:
    if policy not in POLICIES:
        raise PreflightUsageError(
            f'repair policy {policy!r} is not one of: '
            f'{", ".join(POLICIES)}.')
    return policy


def _same_path(left: str, right: str) -> bool:
    return (os.path.normcase(os.path.abspath(left))
            == os.path.normcase(os.path.abspath(right)))


def _inside(path: str, directory: str) -> bool:
    return _same_path(os.path.dirname(os.path.abspath(path)), directory)


# ---------------------------------------------------------------------------
# The registry: RealityScan's stored settings, read without launching it
# ---------------------------------------------------------------------------
# HKCU\Software\EpicGames.RealityScan also holds the account's sign-in
# state (eos*), so this module reads four named values of ONE subkey and
# hands out only the settings a caller asks for by name. It never
# enumerates, never writes (KEY_READ), and never logs a value it was not
# asked about.
REGISTRY_KEY = r'Software\EpicGames.RealityScan\RealityScan\Workspace'
REGISTRY_SHOWN = 'HKCU\\' + REGISTRY_KEY
_REGISTRY_VALUES = ('appConfig', 'appSharedConfig', 'isCleanInstall',
                    'lastRunVersion')
_PRIVATE_PREFIXES = ('eos', 'lic')

# appConfig / appSharedConfig layout, worked out read-only against the
# live key of build 2.2.0.119430 and cross-checked with the owner's GUI
# export of the same settings (2026-10-02): all 598 records decode and
# end exactly at the last byte.
#   uint32 record count, then per record:
#   uint16 name length (UTF-16 code units), the name in UTF-16LE,
#   uint32 value type, the value:
#     1 int32   2 uint32 (the hex-spelled keys)   3 one-byte bool
#     4 float64   5 uint16 length + UTF-16LE string   7 uint64 (a mask)
# Type 6 has never been seen. An unknown type has an unknown LENGTH, so
# decoding stops there: everything before it is trusted, nothing after it
# is guessed at.
_FIXED_RECORDS = {1: '<i', 2: '<I', 4: '<d', 7: '<Q'}

# CLI key -> (the name the registry stores it under, {stored ordinal: CLI
# spelling} or None). The registry is not the CLI namespace: autoSave is
# `-set appAutoSaveMode`, AppIncSubdirs is `appIncSubdirs`, and the two
# enums are stored as numbers. appProcessAction's ordinals are Epic's own
# (tutorials/commandline_5: 2 = ExecuteProgram). appCacheLocation's are
# NOT the Help's row order - `Custom` is stored as 3 on this build - so
# only the one measured value is named and any other ordinal is returned
# as the number it is.
REGISTRY_ALIASES = {
    'appAutoSaveMode': ('autoSave', None),
    'appIncSubdirs': ('AppIncSubdirs', None),
    'appProcessAction': ('appProcessAction',
                         {0: 'None', 1: 'PlaySound', 2: 'ExecuteProgram'}),
    'appCacheLocation': ('appCacheLocation', {3: 'Custom'}),
}

READABLE_APP_SETTINGS = ('appAutoSaveMode', 'appQuitOnError',
                         'appProcessActionTime', 'appProcessAction',
                         'appIncSubdirs', 'appCacheLocation')


def read_workspace_value(name: str):
    """One RAW value of RealityScan's Workspace key, or None when it (or
    the key) does not exist. Read-only by construction (KEY_READ), and only
    for the four values this module knows: anything else is refused, so
    this cannot be turned into a way to walk the key.

    The default `registry_reader` everywhere in this module, and public
    because tools/probe_export_frames.py fingerprints the same four
    values around a session - a second reader of that key would be a
    second place to get the access mask wrong. What it returns is RAW:
    appConfig carries the account's sign-in state, so a caller hashes it or
    decodes named settings through read_app_config(); it never stores,
    logs or prints the value itself.
    """
    if name not in _REGISTRY_VALUES:
        raise ValueError(
            f'{name!r} is not one of the Workspace values this module '
            f'reads ({", ".join(_REGISTRY_VALUES)})')
    try:
        import winreg
    except ImportError as exc:
        raise OSError('this platform has no Windows registry') from exc
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRY_KEY, 0,
                            winreg.KEY_READ) as key:
            value, _kind = winreg.QueryValueEx(key, name)
    except FileNotFoundError:
        return None
    return value


class _Registry:
    """The four values, each read at most once per evaluation."""

    def __init__(self, reader=None) -> None:
        self._reader = reader or read_workspace_value
        self._values: dict = {}
        self.error: str | None = None

    def get(self, name: str):
        if name not in self._values:
            try:
                self._values[name] = self._reader(name)
            except OSError as exc:
                self.error = str(exc)
                self._values[name] = None
        return self._values[name]

    def digest(self) -> str:
        """A fingerprint of what the registry holds, for the memo: a GUI
        session can change a setting without touching any file."""
        sha = hashlib.sha256()
        for name in _REGISTRY_VALUES:
            sha.update(repr(self.get(name)).encode('utf-8', 'replace'))
        return sha.hexdigest()


def _decode_records(blob) -> tuple:
    """({name: (type, value)}, declared count, problem or None, complete).

    Never raises and never guesses. `problem` says what is wrong and where
    decoding stopped; the records before that point are returned and are
    exactly what the blob says. `complete` is True when every declared
    record was walked, so a name that is not there is truly not stored.
    """
    records: dict = {}
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < 4:
        return (records, 0,
                'it is not a binary value of at least 4 bytes', False)
    (declared,) = struct.unpack_from('<I', blob, 0)
    pos = 4
    problem = None
    for index in range(declared):
        try:
            (length,) = struct.unpack_from('<H', blob, pos)
            end = pos + 2 + 2 * length
            if end + 4 > len(blob):
                raise struct.error('record runs past the end')
            name = bytes(blob[pos + 2:end]).decode('utf-16-le')
            (kind,) = struct.unpack_from('<I', blob, end)
            cursor = end + 4
            if kind in _FIXED_RECORDS:
                (value,) = struct.unpack_from(_FIXED_RECORDS[kind], blob,
                                              cursor)
                cursor += struct.calcsize(_FIXED_RECORDS[kind])
            elif kind == 3:
                if cursor >= len(blob):
                    raise struct.error('record runs past the end')
                value = bool(blob[cursor])
                cursor += 1
            elif kind == 5:
                (chars,) = struct.unpack_from('<H', blob, cursor)
                stop = cursor + 2 + 2 * chars
                if stop > len(blob):
                    raise struct.error('record runs past the end')
                value = bytes(blob[cursor + 2:stop]).decode('utf-16-le')
                cursor = stop
            else:
                problem = (f'record {index + 1} of {declared} ("{name}") '
                           f'has value type {kind}, which this reader does '
                           f'not know, so its length is unknown and the '
                           f'{declared - index} record(s) from there on '
                           f'were not read')
                break
        except (struct.error, UnicodeDecodeError) as exc:
            problem = (f'record {index + 1} of {declared} at byte {pos} '
                       f'could not be decoded ({exc}); the '
                       f'{declared - index} record(s) from there on were '
                       f'not read')
            break
        if name in records and problem is None:
            problem = (f'"{name}" is stored twice; the first value was '
                       f'kept')
        records.setdefault(name, (kind, value))
        pos = cursor
    else:
        if pos != len(blob) and problem is None:
            problem = (f'{len(blob) - pos} byte(s) follow the {declared} '
                       f'declared records')
        return records, declared, problem, True
    return records, declared, problem, False


def _spell(record: tuple, ordinals: dict | None) -> str:
    """A stored value the way `-set` and the params files spell it."""
    _kind, value = record
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, int):
        return (ordinals or {}).get(value, str(value))
    if isinstance(value, float):
        return repr(value)
    return value


class AppConfig(dict):
    """{setting: value} read from the registry's appConfig, CLI spelling.

    A dict, plus how far the read can be trusted:
      problem     why the read is partial or empty; None when the whole
                  blob decoded
      absent      asked for, blob fully decoded, not stored (RealityScan's
                  own default is in force)
      unreadable  asked for, but the blob could not be read that far
      declared / decoded   record counts
    """

    def __init__(self) -> None:
        super().__init__()
        self.problem: str | None = None
        self.absent: tuple = ()
        self.unreadable: tuple = ()
        self.declared = 0
        self.decoded = 0


def read_app_config(registry_reader=None, keys=None) -> AppConfig:
    """The app settings RealityScan has STORED, without launching it.

    `registry_reader(name)` returns one raw value of the Workspace key
    (`appConfig` is the one read here) or None when it is absent; the
    default reads HKCU read-only. Tests inject a reader, so nothing in the
    suite touches the real registry.

    `keys` names the settings wanted, by their CLI (`-set`) names; the
    default is READABLE_APP_SETTINGS. ONLY those are returned: the blob
    also holds account and path settings that no caller here needs, and a
    name starting with `eos` or `lic` is refused outright.

    Shows STORAGE, not consumption (rs-reference 03 sec. 1.8): a running
    instance holds its own copy, which is why the launchers apply the pins
    whatever this returns. Never raises on a blob it cannot decode - see
    AppConfig.problem / .unreadable.
    """
    wanted = list(READABLE_APP_SETTINGS if keys is None else keys)
    for key in wanted:
        if key.lower().startswith(_PRIVATE_PREFIXES):
            raise ValueError(
                f'{key}: account and licence settings are never read from '
                f'the registry by this module')
    registry = (registry_reader if isinstance(registry_reader, _Registry)
                else _Registry(registry_reader))
    config = AppConfig()
    blob = registry.get('appConfig')
    if registry.error:
        config.problem = f'the registry could not be read ({registry.error})'
        config.unreadable = tuple(wanted)
        return config
    if blob is None:
        config.problem = f'appConfig is not stored under {REGISTRY_SHOWN}'
        config.unreadable = tuple(wanted)
        return config
    records, config.declared, config.problem, complete = \
        _decode_records(blob)
    config.decoded = len(records)
    absent, unreadable = [], []
    for key in wanted:
        stored_as, ordinals = REGISTRY_ALIASES.get(key, (key, None))
        if stored_as in records:
            config[key] = _spell(records[stored_as], ordinals)
        elif complete:
            absent.append(key)
        else:
            unreadable.append(key)
    config.absent, config.unreadable = tuple(absent), tuple(unreadable)
    return config


def read_build(registry_reader=None) -> tuple | None:
    """(major, minor, sub, build) of the RealityScan the registry names -
    e.g. (2, 2, 0, 119430) - or None when it cannot be told."""
    registry = (registry_reader if isinstance(registry_reader, _Registry)
                else _Registry(registry_reader))
    return _registry_build(registry)[0]


def _registry_build(registry: _Registry) -> tuple:
    """(build tuple or None, note or None). appSharedConfig is the same
    record serialisation as appConfig and holds only the four version
    numbers; lastRunVersion is six int32, the first four the version."""
    shared = registry.get('appSharedConfig')
    last = registry.get('lastRunVersion')
    from_shared = None
    if shared is not None:
        records = _decode_records(shared)[0]
        parts = [records.get(name, (None, None))[1] for name in
                 ('_appVersion', '_appMinorVersion', '_appSubVersion',
                  '_appBuildVersion')]
        if all(isinstance(p, int) and not isinstance(p, bool)
               for p in parts):
            from_shared = tuple(parts)
    from_last = None
    if isinstance(last, (bytes, bytearray)) and len(last) >= 16:
        from_last = tuple(struct.unpack_from('<4i', last, 0))
    if from_shared and from_last and from_shared != from_last:
        return from_shared, (
            f'appSharedConfig names build {_dotted(from_shared)} and '
            f'lastRunVersion {_dotted(from_last)}')
    return from_shared or from_last, None


def _dotted(build: tuple | None) -> str | None:
    return '.'.join(str(part) for part in build) if build else None


# ---------------------------------------------------------------------------
# Running instances: when was each RealityScan process started?
# ---------------------------------------------------------------------------
# An instance resolves format GUIDs against the flightlogs.xml /
# calibration.xml it loaded when it STARTED - nothing in docs/rs-reference
# or FINDINGS says it re-reads them per import, and an id it cannot
# resolve does not fail, it drops columns. So a run that reuses or
# attaches to an instance has to know whether that instance is older than
# the install file. The gate used to remember this only inside the one
# call that repaired the file: that call blocked, and the same command run
# again found a correct file and waved the same instance through (review
# 2026-10-02). Remembering it in a stamp would cover the gate's own repair
# and nothing else - not `flightlog_format --install` run elevated, not a
# hand edit. Comparing the file's modification time with the creation time
# of the processes covers every writer, needs no file and no
# acknowledgement, and clears itself when the instance is restarted.
#
# NOT hard rule 2's trap (completion inferred from a process NAME, which
# broke silently at the RealityCapture.exe rename): a process counts only
# when its image IS the executable this run resolved, and "none found" is
# never read as "finished" - only as "nothing here predates the file".

@dataclass(frozen=True)
class RunningInstances:
    """What is running from one RealityScan executable.

    starts      creation time (epoch seconds) of each such process: the
                instances, and any command-line client that is still
                waiting on one (-waitCompleted)
    unreadable  processes NAMED like the executable that could not be
                opened to compare their image or read their start (another
                account's), so their age is unknown
    """
    starts: tuple = ()
    unreadable: int = 0


def _same_file(left: str, right: str) -> bool:
    """One file under two spellings (a junction, a subst drive, an 8.3
    name) is still that file."""
    try:
        return os.path.samefile(left, right)
    except OSError:
        return _same_path(left, right)


def running_instances(exe: str) -> RunningInstances | None:
    """The processes running from `exe`, or None when this platform cannot
    say (no Windows process API, or the snapshot was refused).

    Read-only: a process snapshot, and for each process named like the
    executable its image path and creation time (the limited-information
    access right, which needs no elevation). This is the seam a test
    replaces to stand an instance up; left alone, a test's tmp_path
    executable is no running process's image, so nothing on the machine
    the suite runs on can change a verdict.
    """
    if os.name != 'nt':
        return None
    import ctypes
    from ctypes import wintypes

    class _Entry(ctypes.Structure):
        _fields_ = [('dwSize', wintypes.DWORD),
                    ('cntUsage', wintypes.DWORD),
                    ('th32ProcessID', wintypes.DWORD),
                    ('th32DefaultHeapID', ctypes.c_size_t),
                    ('th32ModuleID', wintypes.DWORD),
                    ('cntThreads', wintypes.DWORD),
                    ('th32ParentProcessID', wintypes.DWORD),
                    ('pcPriClassBase', wintypes.LONG),
                    ('dwFlags', wintypes.DWORD),
                    ('szExeFile', wintypes.WCHAR * 260)]

    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD,
                                                  wintypes.DWORD]
    for walk in (kernel32.Process32FirstW, kernel32.Process32NextW):
        walk.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Entry)]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL,
                                     wintypes.DWORD]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [
        ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel32.GetExitCodeProcess.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot_processes, limited_query, still_active = 0x2, 0x1000, 259
    gone = 87                       # ERROR_INVALID_PARAMETER: it has exited
    filetime_epoch = 11644473600    # seconds from 1601 to 1970

    snapshot = kernel32.CreateToolhelp32Snapshot(snapshot_processes, 0)
    if snapshot in (None, ctypes.c_void_p(-1).value):
        return None
    name = os.path.basename(exe).lower()
    candidates: list = []
    try:
        entry = _Entry()
        entry.dwSize = ctypes.sizeof(_Entry)
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            if entry.szExeFile.lower() == name:
                candidates.append(entry.th32ProcessID)
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)

    starts: list = []
    unreadable = 0
    for pid in candidates:
        handle = kernel32.OpenProcess(limited_query, False, pid)
        if not handle:
            if ctypes.get_last_error() != gone:
                unreadable += 1
            continue
        try:
            code = wintypes.DWORD()
            if kernel32.GetExitCodeProcess(handle, ctypes.byref(code)) \
                    and code.value != still_active:
                continue
            image = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(image))
            created, exited, kernel, user = (wintypes.FILETIME()
                                             for _ in range(4))
            if not kernel32.QueryFullProcessImageNameW(
                    handle, 0, image, ctypes.byref(size)) \
                    or not kernel32.GetProcessTimes(
                        handle, ctypes.byref(created), ctypes.byref(exited),
                        ctypes.byref(kernel), ctypes.byref(user)):
                unreadable += 1
                continue
            if _same_file(image.value, exe):
                ticks = (created.dwHighDateTime << 32) | created.dwLowDateTime
                starts.append(ticks / 1e7 - filetime_epoch)
        finally:
            kernel32.CloseHandle(handle)
    return RunningInstances(tuple(sorted(starts)), unreadable)


def _as_number(text: str):
    text = text.strip()
    try:
        if text.lower().lstrip('+-').startswith('0x'):
            return int(text, 16)
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return None


def _truth(text: str):
    lowered = text.strip().lower()
    if lowered in ('true', 'false'):
        return lowered == 'true'
    # 0, 1 and -1 only - the numbers RealityScan's exports spell a boolean
    # with (rs-reference 03 sec. 1.4). "Any non-zero number is true" made
    # `true` equal to a required 2 or 8192: not drift, so never reported
    # and never rewritten (found 2026-10-02 with a coordinate type of
    # `true` that the repair then skipped).
    return {0: False, 1: True, -1: True}.get(_as_number(lowered))


def same_value(left: str, right: str) -> bool:
    """Do two spellings set the same value?

    RealityScan's own exports spell one value several ways - `true`,
    `0x1` and `-1` for the same key across files, `1` and `1.0`
    (rs-reference 03 sec. 1.4) - so a re-export must not read as drift.
    Anything that is neither boolean nor numeric compares exactly, case
    included: enum names are not known to be case-folded.
    """
    left, right = left.strip(), right.strip()
    if left == right:
        return True
    if 'true' in (left.lower(), right.lower()) \
            or 'false' in (left.lower(), right.lower()):
        a, b = _truth(left), _truth(right)
        return a is not None and a == b
    a, b = _as_number(left), _as_number(right)
    return a is not None and b is not None and a == b


# ---------------------------------------------------------------------------
# Scope: which params files does this execution actually read?
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Workflow:
    """What one workflow script reads, derived by reading the script.

    params     Metadata files it reads on every run
    fallback   Metadata files it reads depending on its ARGUMENTS (a preset
               choice, a flight-log params path). In scope only when the
               caller passes no params paths of its own - the caller that
               knows the choice passes it.
    overrides  (environment variable, the Metadata file it replaces or ''):
               a set variable puts that path in scope and takes the
               replaced default out
    reconstructs  it runs -calculate*Model, so the mvs* keys matter
    attach_pins   it ATTACHES to a running instance and applies the
               app-global pins itself, one verified :run per pin
               (:applyPins over `rs_preflight --pins --mode attach`). The
               Python launcher then does not delegate them a second time -
               see applies_attach_pins()
    set_list_keys  key prefixes: the script's own settings loop applies
               ONLY the entries of a set-list file (CMD_SET_LISTS) whose
               key starts with one of them. () = every key, the reader
               AlignZone.bat has had since 2026-08-15 and every shipped
               script since 2026-10-03 (see _OLD_SET_LIST_KEYS)
    local_frame  ((profile in `params`, its local-frame twin or ''), ...):
               under RS_ALLOW_UNPINNED_CRS=1 (export_frame()) the script
               exports with the twin INSTEAD of the profile; '' = that
               export is not made in the local frame. `params` names what
               a georeferenced run reads; a whole-table check ('all')
               looks at both
    """
    params: tuple = ()
    fallback: tuple = ()
    overrides: tuple = ()
    reconstructs: bool = False
    attach_pins: bool = False
    set_list_keys: tuple = ()
    local_frame: tuple = ()


_FLIGHTLOG_TEMPLATES = ('FlightLogParams.xml', 'FlightLogParamsLocal.xml')
_ALIGN = 'AlignZone.bat'
ALIGN_SCRIPT_ENV = 'RS_ALIGN_SCRIPT'

# The two params files whose whole job is to NAME A FORMAT GUID:
# -importFlightLog resolves gpsLogFileFormat against the install's
# flightlogs.xml, -exportRegistration resolves calexFileFormatId against
# its calibration.xml. One that does not name its key is not an error to
# RealityScan - the import or export runs on whatever format the instance
# last used, exit code 0 - and the install-xml tier, which only looks at
# the ids that ARE named, then has nothing to check and says so with an OK
# (review 2026-10-02: a misspelled gpsLogFileFormatt passed every tier).
SLOT_FLIGHTLOG = 'flight-log'
SLOT_REGISTRATION = 'registration-export'

# Which Metadata files and which environment overrides fill such a slot.
# An override that replaces a default (RS_REGISTRATION_PARAMS) inherits
# the default's slot.
FORMAT_SLOTS = {
    'FlightLogParams.xml': SLOT_FLIGHTLOG,
    'FlightLogParamsLocal.xml': SLOT_FLIGHTLOG,
    'RegistrationExportParams.xml': SLOT_REGISTRATION,
    'RS_GROW_FLIGHT_LOG_PARAMS': SLOT_FLIGHTLOG,
    'RS_MERGE_FLIGHT_LOG_PARAMS': SLOT_FLIGHTLOG,
}

# A file the CALLER passes arrives without a role: the align's flight-log
# params is a generated copy in the output tree (GuiWorkbench.bat took
# its own as a plain argument until it was archived 2026-10-04). Such a
# file is recognised by what it sets - any key of the family below makes it that
# kind of params file (rs-reference 03 sec. 8.5: the flight-log import
# keys are gpsLog* / csvFL* / CoordinateSystemFlightLog*; rs-reference 05:
# the registration export keys are calex*; no other file in Metadata names
# one, surveyed 2026-10-02).
_SLOT_KEY_FAMILIES = {
    SLOT_FLIGHTLOG: ('gpsLog', 'csvFL', 'CoordinateSystemFlightLog'),
    SLOT_REGISTRATION: ('calex',),
}

# Params files NO RealityScan command reads. -align takes no params file
# (one passed to it is silently ignored), so the align workflows replay the
# file THEMSELVES, one `-set "key=value"` per line of a cmd loop
#     for /f usebackq tokens=2,4 delims=" %%A in ("<file>") do ...
# - and that loop is a second reader of the file, far cruder than
# flightlog_format.read_entries, which is the one every check here uses. An
# <entry> broken over two lines, `value` written before `key`, the <value>
# child form, an empty value: read_entries accepts each and cmd applies
# nothing for it; a comment that carries two quoted words has them applied
# as a setting. Python would verify N entries while cmd applied a
# different list, exit code 0 (seam found 2026-10-02 when the
# reconstruction loop was added on the same pattern). The names below are
# the Metadata files and the overrides read that way; each is also checked
# with cmd_set_list(). Metadata/ReconstructionParams.xml is read the same
# way and is checked in its own tier.
CMD_SET_LISTS = ('AlignmentParams.xml', 'RS_ALIGN_PARAMS')

# There have been TWO such loops in the tree, and they did not apply the
# same keys. AlignZone.bat (and :applyReconstruction) applies every entry
# whose key starts with a letter - the owner's contract of 2026-08-15: the
# file is authoritative for every setting it names. GrowZone.bat,
# CalibCellAlign.bat and the deprecated AlignImagesFromFolder.bat (both
# archived 2026-10-04) and NightGrow.bat (archived 2026-10-03) carried the
# filter that fix removed from AlignZone.bat: only keys that start with
# sfm or lis. RealityScan serialises part of its Alignment Settings dialog
# under obfuscated ids (s235l s236l s237l = camera prior X/Y/Z accuracy,
# s251l-s253l control point, s254l defined distance; rs-reference 03 sec.
# 4.4), so those scripts applied 28 of the 35 settings AlignmentParams.xml
# names and took the accuracies from whatever the instance held. Found
# 2026-10-02 by the test that holds cmd_set_list() to the loops as
# shipped; the gate said so (params-partly-applied, a WARN) from then.
# Owner decision 2026-10-03 ("conservative accuracies"): the three took
# AlignZone's loop line for line - GrowZone.bat is the one still shipped
# and its row below names no set_list_keys - and every shipped reader of
# an alignment params file is the full one (testing/test_align_all_keys.py
# runs each under cmd over the shipped file and compares the keys with
# AlignZone's).
# The filtered form stays modelled - cmd_set_list(path, prefixes) and a
# row's set_list_keys - so that a variant or a new script that brings the
# filter back is described as the partial reader it is (the WARN) and not
# reported "OK"; test_rs_preflight's loop census refuses one in the
# shipped tree.
_OLD_SET_LIST_KEYS = ('sfm', 'lis')

# A params file a CALLER passes arrives without a role (see
# _SLOT_KEY_FAMILIES). One that sets sfm* keys is a list of alignment
# settings, and no RealityScan command takes those from a file - so the
# script it is passed to replays it with its own loop, and is held to that
# loop's reader.
_SET_LIST_KEY_FAMILY = ('sfm',)
_PASSED = 'passed by the caller'

WORKFLOWS = {
    _ALIGN: Workflow(
        params=('AlignmentParams.xml', 'RegistrationExportParams.xml'),
        fallback=_FLIGHTLOG_TEMPLATES,
        overrides=(('RS_ALIGN_PARAMS', 'AlignmentParams.xml'),
                   ('RS_REGISTRATION_PARAMS',
                    'RegistrationExportParams.xml'))),
    # GrowZone applies every key (AlignZone's loop since 2026-10-03), so
    # no set_list_keys. CalibCellAlign.bat, the ON2026 calibration-ladder
    # variant of AlignZone.bat (RS_ALIGN_SCRIPT, run only by
    # testing/run_calib_ladder.py), had a row here until both were
    # archived 2026-10-04 (archive/legacy_scripts/,
    # archive/campaign_drivers/; FINDINGS 2026-10-04 [HARNESS]). A variant
    # with no row of its own is scoped as AlignZone.bat (resolve_scope).
    'GrowZone.bat': Workflow(
        params=('AlignmentParams.xml',),
        overrides=(('RS_ALIGN_PARAMS', 'AlignmentParams.xml'),
                   ('RS_GROW_FLIGHT_LOG_PARAMS', ''))),
    'MergeZoneComponents.bat': Workflow(
        overrides=(('RS_MERGE_FLIGHT_LOG_PARAMS', ''),)),
    'GenerateModel.bat': Workflow(
        params=('Texturing_AdaptiveTexel_8k.xml',
                'SimplifyNoise_Params.xml',
                'SimplifySmooth_70per_Params.xml',
                'SimplifySmooth_10M_Params.xml',
                'Unwrapping_Simplified_AdaptiveTexel_16k.xml',
                'Unwrapping_Simplified_4x8k.xml',
                'ReprojectionParams.xml'),
        reconstructs=True),
    # Georeferenced: the Nira OBJ and the Unreal FBX (type 2, by parts),
    # the dense PLY (type 2) and the Nira LAS (type 1). Under the local
    # frame the three type 0 twins, and no LAS: a LAS reader takes the
    # coordinates in the file at face value, and local ones place nothing.
    'ExportDeliverables.bat': Workflow(
        params=('ModelExportParamsOBJ_NiraParts.xml',
                'ModelExportParamsFBX_Parts.xml',
                'ModelExportParamsPLY_DensePoints.xml',
                'ModelExportParamsLAS_ProjectOutput.xml'),
        local_frame=(('ModelExportParamsOBJ_NiraParts.xml',
                      'ModelExportParamsLocal_OBJ_Parts.xml'),
                     ('ModelExportParamsFBX_Parts.xml',
                      'ModelExportParamsLocal_FBX_Parts.xml'),
                     ('ModelExportParamsPLY_DensePoints.xml',
                      'ModelExportParamsLocal_PLY_DensePoints.xml'),
                     ('ModelExportParamsLAS_ProjectOutput.xml', ''))),
    'ModelToFinal.bat': Workflow(
        attach_pins=True,
        fallback=('Texturing_HighPolyTexture.xml',
                  'Texturing_MaxTextureCount1_8k.xml',
                  'Texturing_MaxTextureCount4_8k.xml',
                  'Texturing_MaxTextureCount1_16k.xml',
                  'Texturing_FixedTexelSize100perQuality.xml',
                  'Texturing_FixedTexelSize50perQuality.xml',
                  'SimplifySmooth_80per_Params.xml',
                  'ReprojectionParams.xml',
                  'Unwrapping_Simplified.xml',
                  'Unwrapping_Simplified_4x8k.xml',
                  'ModelExportParamsObj.xml',
                  'ModelExportParamsObj_Metric.xml',
                  'ModelExportParamsFBX_U1V1_material.xml',
                  'ModelExportParamsGLB.xml')),
    # AlignImagesFromFolder.bat (deprecated since 2026-07-23, kept only
    # for testing/run_zone9_tests.py) had a row here until both were
    # archived 2026-10-04 (archive/legacy_scripts/,
    # archive/campaign_drivers/; FINDINGS 2026-10-04 [HARNESS]).
    # Exports the Cesium mesh: one OBJ, type 2; the legacy local OBJ at
    # true scale when the campaign is deliberately local.
    'run_decimate.py': Workflow(
        params=('Texturing_AdaptiveTexel_4k.xml',
                'Unwrapping_AdaptiveTexel_4k.xml',
                'Unwrapping_MaxCount4_4k.xml',
                'SimplifySmooth_80per_Params.xml',
                'ReprojectionParams.xml',
                'ModelExportParamsObj_MetricShifted.xml'),
        local_frame=(('ModelExportParamsObj_MetricShifted.xml',
                      'ModelExportParamsObj_Metric.xml'),)),
    # These take every params path as an argument, or none at all.
    # NightGrow.bat had a row here (attach_pins) until 2026-10-03, when it
    # was archived as an orphaned one-night campaign script with a broken
    # mode dispatch (archive/legacy_scripts/NightGrow.bat; FINDINGS
    # 2026-10-03 [HARNESS]). ModelToFinal.bat is the one attach script.
    # GuiWorkbench.bat (an orphan of the same ON2026 workbench campaign,
    # 0c99eef) had an empty row here until it was archived 2026-10-04.
    'SaveProjectCopy.bat': Workflow(),
    'FlushCache.bat': Workflow(),
    # The one probe left in Scripts (the seven that cleared RS_WORKFLOW
    # and gated base scope were archived 2026-10-04). It has a row
    # because it names itself to the gate (RS_WORKFLOW) and is launched
    # through RealityScanCLI: without a row every probe session logged
    # workflow-unknown twice. It reads no Metadata file - its presets are
    # scratch copies named in a case-list FILE, which
    # tools/probe_export_frames.py writes and reads back itself.
    'ProbeExportFrames.bat': Workflow(),
}


def applies_attach_pins(workflow) -> bool:
    """Does this workflow script deliver the app-global pins to the
    instance it attaches to ITSELF (`attach_pins` in its WORKFLOWS row)?

    The launcher asks before it delegates them (RealityScanCLI
    .run_attach_script). ONE delivery, and the script's is the one to keep:
    it is the only one a hand run has, and each pin goes through the
    script's own :run, which checks the instance after it (ModelToFinal.bat,
    the one attach script since NightGrow.bat was archived 2026-10-03,
    baselines -getStatus `lastError` / `rev` around the command). Sent from
    the launcher as well, unverified, a pin a GUI instance refused would
    already be
    standing in the sticky lastError when ModelToFinal.bat baselines it -
    and that script would then file its own identical failure as "stale
    carry-over" and carry on. A script with no row, or with the flag off,
    gets its pins from the launcher."""
    names = _workflow_names(workflow)
    if len(names) != 1:
        return False
    row = _workflow_row(names[0])[1]
    return bool(row and row.attach_pins)


@dataclass(frozen=True)
class ScopeFile:
    path: str
    origin: str
    # SLOT_FLIGHTLOG / SLOT_REGISTRATION when the workflow reads this file
    # to learn a format GUID (FORMAT_SLOTS); '' when it does not, or when
    # the caller passed a path outside Metadata and its role is told from
    # its keys.
    slot: str = ''
    # Not empty when a cmd loop replays the file as -set commands
    # (CMD_SET_LISTS) instead of handing it to RealityScan: one
    # (key prefixes, who) pair per reader - the Workflow.set_list_keys of
    # each in-scope script that replays it, () meaning every key.
    set_list: tuple = ()


@dataclass(frozen=True)
class Scope:
    label: str
    workflows: tuple
    files: tuple
    reconstructs: bool
    unknown: tuple
    # ((key prefixes, who), ...): the settings-loop reader of each
    # in-scope script - what a set-list file a CALLER passes is held to,
    # since no row says who replays it. The full reader when no script is
    # in scope.
    readers: tuple = (((), _PASSED),)
    # The export frame the profiles were picked for (export_frame()); None
    # when no row in scope picks its profiles by frame.
    frame: str | None = None


def _raw_names(workflow) -> list:
    if workflow is None:
        return []
    names = [workflow] if isinstance(workflow, str) else list(workflow)
    # ntpath: a launcher passes the script as a Windows path.
    return [ntpath.basename(str(name).strip().strip('"')) for name in names]


def _is_all(workflow) -> bool:
    return any(name.lower() == ALL_WORKFLOWS
               for name in _raw_names(workflow))


def _workflow_names(workflow) -> tuple:
    """None / 'base' -> (); 'all' -> every row; a name or names -> them."""
    if _is_all(workflow):
        return tuple(WORKFLOWS)
    out: list = []
    for name in _raw_names(workflow):
        if name and name.lower() != BASE_SCOPE and name not in out:
            out.append(name)
    return tuple(out)


def _workflow_row(name: str):
    """(canonical name, row) for a script name, with or without its
    extension, in any case; (name, None) when the table has no such row."""
    lowered = name.lower()
    for known, row in WORKFLOWS.items():
        if lowered in (known.lower(), os.path.splitext(known)[0].lower()):
            return known, row
    return name, None


def _framed(workflow) -> bool:
    """Does this scope pick export profiles by the export frame - a row
    with local_frame, or the whole table?"""
    if _is_all(workflow):
        return True
    return any(row is not None and row.local_frame
               for row in (_workflow_row(name)[1]
                           for name in _workflow_names(workflow)))


def params_in_args(args) -> list:
    """The arguments of a workflow call that are params xml paths, for the
    launcher hooks: `gate(script, params_in_args(args))`."""
    return [str(arg) for arg in args or ()
            if str(arg).strip().lower().endswith('.xml')]


def resolve_scope(workflow=None, params=None, metadata_dir: str | None = None,
                  env=None) -> Scope:
    """The params files one execution reads.

    The union of: the paths the caller passes; the files the WORKFLOWS row
    always reads; the row's argument-dependent files when the caller passed
    none; and every params override set in the environment
    (RS_ALIGN_PARAMS, RS_REGISTRATION_PARAMS, RS_GROW_FLIGHT_LOG_PARAMS,
    RS_MERGE_FLIGHT_LOG_PARAMS). RS_ALIGN_SCRIPT swaps the align script for
    a variant with the same contract, so the variant is scoped as
    AlignZone.bat unless it has a row of its own.

    An export profile with a local-frame twin (Workflow.local_frame) is
    picked by RS_ALLOW_UNPINNED_CRS, as the script picks it
    (export_frame()); 'all' takes both. Scope.frame records the frame, or
    None when no row in scope picks its profiles by it.
    """
    env = os.environ if env is None else env
    metadata_dir = os.path.abspath(metadata_dir or METADATA_DIR)
    names = _workflow_names(workflow)
    whole = _is_all(workflow)
    frame = export_frame(env) if _framed(workflow) else None
    explicit = [os.path.abspath(str(p).strip().strip('"'))
                for p in params or () if p and str(p).strip().strip('"')]
    variant = ntpath.basename(
        (env.get(ALIGN_SCRIPT_ENV) or '').strip().strip('"'))

    # {normalised path: [path, origin, slot, readers]} in first-seen order.
    # The first workflow to name a file gives it its origin and slot; every
    # workflow that REPLAYS it adds its own reader, because two scripts can
    # apply different parts of one file (_OLD_SET_LIST_KEYS).
    records: dict = {}

    def add(path: str, origin: str, slot: str = '', reader=None,
            who: str = '') -> list:
        record = records.setdefault(
            os.path.normcase(os.path.abspath(path)),
            [os.path.abspath(path), origin, slot, []])
        if reader is not None and (reader, who) not in record[3]:
            record[3].append((reader, who))
        return record

    resolved: list = []
    unknown: list = []
    loops: list = []
    reconstructs = False
    for name in names:
        label, row = _workflow_row(name)
        if variant and not whole and label == _ALIGN:
            label, row = _workflow_row(variant)
            row = row or WORKFLOWS.get(_ALIGN)
        elif row is None and variant and name.lower() == variant.lower():
            row = WORKFLOWS.get(_ALIGN)
        resolved.append(label)
        if row is None:
            unknown.append(name)
            continue
        reconstructs = reconstructs or row.reconstructs
        loops.append((row.set_list_keys, label))
        replaced: set = set()
        for variable, default in row.overrides:
            value = (env.get(variable) or '').strip().strip('"')
            if value:
                add(value, variable, FORMAT_SLOTS.get(variable)
                    or FORMAT_SLOTS.get(default, ''),
                    row.set_list_keys if variable in CMD_SET_LISTS
                    or default in CMD_SET_LISTS else None, label)
                if default:
                    replaced.add(default)
        twins = dict(row.local_frame)
        for filename in row.params + (() if explicit else row.fallback):
            if filename in replaced:
                continue
            picked = (filename,)
            if filename in twins:
                picked = ((filename, twins[filename]) if whole
                          else (twins[filename],) if frame == FRAME_LOCAL
                          else (filename,))
            for chosen in picked:
                if chosen:
                    add(os.path.join(metadata_dir, chosen), label,
                        FORMAT_SLOTS.get(chosen, ''),
                        row.set_list_keys if chosen in CMD_SET_LISTS
                        else None, label)
    readers = tuple(loops) or (((), _PASSED),)
    for path in explicit:
        # A Metadata file keeps its role when a CALLER names it. The align
        # hook and merge_zones pass Metadata/FlightLogParams*.xml
        # explicitly, which takes the row's fallback out of scope; filed
        # here with no role, a template that had lost every gpsLog* /
        # csvFL* key was told from its keys to be nothing in particular
        # and skipped the format-unnamed check (integration 2026-10-02). A
        # path OUTSIDE Metadata is an operator's or a generated file: its
        # name promises nothing, so its keys decide.
        name = os.path.basename(path) if _inside(path, metadata_dir) else ''
        record = add(path, _PASSED, FORMAT_SLOTS.get(name, ''))
        if name in CMD_SET_LISTS and not record[3]:
            # No row lists it, so whichever script it was passed to
            # replays it. No shipped script takes its alignment settings as
            # an argument since NightGrow.bat was archived (2026-10-03);
            # the check stays so that one which comes back is judged by
            # the reader it carries instead of passing unread.
            record[3].extend(readers)

    label = ALL_WORKFLOWS if whole else ('workflow' if names else BASE_SCOPE)
    files = tuple(ScopeFile(path, origin, slot, tuple(claimed))
                  for path, origin, slot, claimed in records.values())
    return Scope(label, tuple(resolved), files, reconstructs, tuple(unknown),
                 readers, frame)


# ---------------------------------------------------------------------------
# The manifest and the universes (Metadata/_gui_reference)
# ---------------------------------------------------------------------------

RULES = ('strict', 'legacy', 'export')
_MANIFEST_ROOT = 'PreflightManifest'
_PRESET_ATTRIBUTES = frozenset(('file', 'panel', 'style', 'rules', 'frame'))

# What to ask the owner for when a universe file is not there yet.
_PANEL_EXPORTS = {
    'export': 'the model export dialog with the format set to {style}',
    'unwrap': 'the Unwrap settings panel with unwrapStyle={style}',
    'texture': 'the Texture settings panel with unwrapStyle={style}',
    'simplify': 'the Simplify tool panel ({style} target)',
}


@dataclass(frozen=True)
class PresetRule:
    """One manifest row: what a preset is checked against."""
    file: str
    panel: str
    style: str
    rules: str
    frame: str | None
    require: tuple

    @property
    def universe(self) -> str:
        return f'{self.panel}_{self.style}.xml'


def reference_dir(metadata_dir: str | None = None) -> str:
    return os.path.join(os.path.abspath(metadata_dir or METADATA_DIR),
                        REFERENCE_DIRNAME)


def load_manifest(metadata_dir: str | None = None) -> dict:
    """{preset file name, lower-cased: PresetRule} from
    Metadata/_gui_reference/manifest.xml.

    Raises PreflightError on anything that makes a row say less than it
    appears to: a missing manifest, an unknown `rules`, a row named twice,
    a <require> without a value. A manifest that quietly lost a row would
    stop checking that preset and report nothing.

    That includes its SHAPE. A root that is not <PreflightManifest>, rows
    spelled <Preset> or nested one level down, and a file with no rows at
    all each used to load as {} - and with no rule to apply every preset
    was reported OK, drift, completeness and coordinate type unchecked. A
    misspelled attribute (frmae="2") dropped that one check the same way
    (review 2026-10-02). So the root tag, every element and every
    attribute must be one this reader knows, there must be a row, and an
    export row must say which frame it carries.
    """
    path = os.path.join(reference_dir(metadata_dir), MANIFEST_NAME)
    if not os.path.isfile(path):
        raise PreflightError(
            f'{path} does not exist, so no preset can be checked against '
            f'its rules. Restore {REFERENCE_DIRNAME} from the repository '
            f'(git checkout), or point --metadata-dir at a complete copy '
            f'of Metadata.')
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise PreflightError(
            f'{path} could not be read ({exc}). Fix it or restore it from '
            f'the repository; no preset is checked until it parses.') \
            from exc
    restore = (f'Correct it, or restore {MANIFEST_NAME} from the repository '
               f'(git checkout); no preset is checked until it loads.')
    if root.tag != _MANIFEST_ROOT:
        raise PreflightError(
            f'{path}: the root element is <{root.tag}>, not '
            f'<{_MANIFEST_ROOT}>, so this is not the preset manifest. '
            f'{restore}')
    strangers = sorted({child.tag for child in root if child.tag != 'preset'})
    if strangers:
        raise PreflightError(
            f'{path}: <{_MANIFEST_ROOT}> holds <{">, <".join(strangers)}> '
            f'where only <preset> rows belong; a row under any other name '
            f'is a row that is not applied. {restore}')
    rows: dict = {}
    for number, element in enumerate(root.findall('preset'), 1):
        where = f'{path}: <preset> number {number}'
        name = (element.get('file') or '').strip()
        panel = (element.get('panel') or '').strip()
        style = (element.get('style') or '').strip()
        rules = (element.get('rules') or '').strip()
        frame = element.get('frame')
        if not name or not panel or not style:
            raise PreflightError(
                f'{where} needs file, panel and style. Complete the row.')
        unknown = sorted(set(element.attrib) - _PRESET_ATTRIBUTES)
        if unknown:
            raise PreflightError(
                f'{where} ({name}) has the attribute(s) '
                f'{", ".join(unknown)}, which this reader does not know '
                f'(known: {", ".join(sorted(_PRESET_ATTRIBUTES))}). A '
                f'misspelled attribute is a check that is not made. '
                f'Correct the row.')
        if rules not in RULES:
            raise PreflightError(
                f'{where} ({name}) has rules="{rules}"; it must be one of '
                f'{", ".join(RULES)}.')
        if frame is not None:
            frame = frame.strip()
            if rules != 'export' or frame not in ('0', '1', '2'):
                raise PreflightError(
                    f'{where} ({name}) has frame="{frame}"; frame applies '
                    f'to rules="export" rows only and must be 0, 1 or 2 '
                    f'(3 is the legacy type no preset may carry).')
        elif rules == 'export':
            raise PreflightError(
                f'{where} ({name}) is an export profile with no frame, so '
                f'its coordinate type would not be checked - the NA167 '
                f'failure. Add frame="0", "1" or "2" to the row.')
        if name.lower() in rows:
            raise PreflightError(
                f'{where}: {name} has a second row. One row per preset - '
                f'remove one.')
        strangers = sorted({child.tag for child in element
                            if child.tag != 'require'})
        if strangers:
            raise PreflightError(
                f'{where} ({name}) holds <{">, <".join(strangers)}> where '
                f'only <require key= value=/> belongs; a requirement under '
                f'any other name is not enforced. Correct the row.')
        require: list = []
        for item in element.findall('require'):
            key, value = item.get('key'), item.get('value')
            if set(item.attrib) - {'key', 'value'} or len(item):
                raise PreflightError(
                    f'{where} ({name}) has a <require> with more than a '
                    f'key and a value (attributes '
                    f'{", ".join(sorted(item.attrib))}; {len(item)} child '
                    f'element(s)). Keep exactly key= and value=.')
            if not key or value is None:
                raise PreflightError(
                    f'{where} ({name}) has a <require> without both key '
                    f'and value. Complete or remove it.')
            if key in dict(require):
                raise PreflightError(
                    f'{where} ({name}) requires "{key}" twice. Keep one.')
            require.append((key, value))
        rows[name.lower()] = PresetRule(name, panel, style, rules, frame,
                                        tuple(require))
    if not rows:
        raise PreflightError(
            f'{path} has no <preset> row, so no preset would be checked '
            f'against anything and every one would be reported fine. '
            f'{restore}')
    return rows


# ---------------------------------------------------------------------------
# Text-level repair of a params xml
# ---------------------------------------------------------------------------
# NOT an ElementTree round-trip: writing the tree back drops every comment,
# and the comments in these files are where the reason for each value
# lives. Only the one attribute value changes; every other byte, the line
# endings included, stays.

_ENTRY_RE = re.compile(
    r'''<!--.*?-->|<entry(?=[\s/>])((?:[^>"']|"[^"]*"|'[^']*')*)>''',
    re.DOTALL)
_ATTR_RE = re.compile(r'''([^\s=<>"'/]+)\s*=\s*(?:"([^"]*)"|'([^']*)')''')
_ENTITIES = (('&lt;', '<'), ('&gt;', '>'), ('&quot;', '"'),
             ('&apos;', "'"), ('&amp;', '&'))


def _unescape(text: str) -> str:
    for entity, char in _ENTITIES:
        text = text.replace(entity, char)
    return text


def _entry_tags(text: str) -> list:
    """(start of the attribute text, the attribute text) of every <entry>
    start tag outside a comment."""
    return [(m.start(1), m.group(1)) for m in _ENTRY_RE.finditer(text)
            if m.group(1) is not None]


def _set_entry_value(text: str, key: str, value: str, path: str) -> str:
    spans: list = []
    for offset, attributes in _entry_tags(text):
        found = {}
        for attr in _ATTR_RE.finditer(attributes):
            index = 2 if attr.group(2) is not None else 3
            found[attr.group(1)] = (offset + attr.start(index),
                                    offset + attr.end(index),
                                    attr.group(index))
        if 'key' in found and _unescape(found['key'][2]) == key:
            spans.append(found.get('value'))
    if len(spans) != 1 or spans[0] is None:
        raise PreflightError(
            f'{path}: could not locate one <entry key="{key}" value=...> '
            f'to rewrite (found {len(spans)}; an entry that carries its '
            f'value as a <value> child is not rewritten). Nothing was '
            f'changed; set {key}={value} in that file by hand.')
    start, end, _old = spans[0]
    return text[:start] + _xml_escape(value, {'"': '&quot;'}) + text[end:]


def _add_entry(text: str, key: str, value: str, path: str) -> str:
    close = text.rfind('</')
    if close < 0:
        raise PreflightError(
            f'{path} has no closing root tag to add "{key}" before. '
            f'Nothing was changed; add {key}={value} by hand.')
    eol = '\r\n' if '\r\n' in text else '\n'
    entry = (f'<entry key="{_xml_escape(key, {chr(34): "&quot;"})}" '
             f'value="{_xml_escape(value, {chr(34): "&quot;"})}"/>')
    line_start = text.rfind('\n', 0, close) + 1
    if text[line_start:close].strip():
        return text[:close] + eol + '  ' + entry + eol + text[close:]
    indent = text[line_start:close] + '  '
    tags = _entry_tags(text)
    if tags:
        tag_start = text.rfind('<', 0, tags[-1][0])
        prefix = text[text.rfind('\n', 0, tag_start) + 1:tag_start]
        if not prefix.strip():
            indent = prefix
    return text[:line_start] + indent + entry + eol + text[line_start:]


def _discard(path: str) -> None:
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


def _backup_once(path: str) -> str:
    """`<path>.bak`, created only when there is none: it is the file as it
    was BEFORE this module first rewrote it, and a second repair must not
    replace that with an already-repaired copy."""
    backup = path + '.bak'
    if os.path.exists(backup):
        return backup
    partial = f'{backup}.{os.getpid()}.tmp'
    try:
        shutil.copy2(path, partial)
        os.rename(partial, backup)
    except FileExistsError:
        _discard(partial)
    except OSError:
        _discard(partial)
        raise
    return backup


def repair_params(path: str, require=(), strip_bom: bool = True) -> list:
    """Rewrite the drifted `require` values of one params xml; returns what
    changed, one line per change ([] when nothing needed changing).

    Text-level, verified before it lands: the new text is written beside
    the file, parsed back, and must set exactly the old entries plus the
    required ones - otherwise nothing is replaced. The pristine file is
    kept once as `<path>.bak`.
    """
    ff = _flightlog_format()
    try:
        with open(path, 'rb') as handle:
            raw = handle.read()
    except OSError as exc:
        raise PreflightError(f'{path} could not be read ({exc}).') from exc
    had_bom = raw.startswith(codecs.BOM_UTF8)
    try:
        text = raw[len(codecs.BOM_UTF8) if had_bom else 0:].decode('utf-8')
    except UnicodeDecodeError as exc:
        raise PreflightError(
            f'{path} is not UTF-8 ({exc}). Re-save it as UTF-8; nothing '
            f'was changed.') from exc
    before = ff.read_entries(path)
    expected = dict(before)
    changes: list = []
    for key, value in require:
        if key in before:
            if same_value(before[key], value):
                continue
            text = _set_entry_value(text, key, value, path)
            changes.append(f'{key}: {before[key]} -> {value}')
        else:
            text = _add_entry(text, key, value, path)
            changes.append(f'{key}: (not named) -> {value}')
        expected[key] = value
    drop_bom = had_bom and strip_bom
    if drop_bom:
        changes.append('UTF-8 byte order mark removed')
    if not changes:
        return []
    data = (b'' if drop_bom or not had_bom else codecs.BOM_UTF8) \
        + text.encode('utf-8')

    temp = f'{path}.{os.getpid()}.{secrets.token_hex(4)}.tmp'
    try:
        with open(temp, 'xb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        written = ff.read_entries(temp)
        if written != expected:
            raise PreflightError(
                f'Refusing to rewrite {path}: the edited text does not '
                f'parse back to the intended entries. Nothing was changed; '
                f'make these changes by hand: {"; ".join(changes)}')
        backup = _backup_once(path)
        os.replace(temp, path)
    except PreflightError:
        _discard(temp)
        raise
    except ff.ParamsXmlError as exc:
        _discard(temp)
        raise PreflightError(
            f'Refusing to rewrite {path}: the edited text is not a valid '
            f'params xml ({exc}). Nothing was changed.') from exc
    except OSError as exc:
        _discard(temp)
        raise PreflightError(
            f'{path} could not be rewritten ({exc}). Close any editor '
            f'holding it, clear a read-only attribute, then re-run. '
            f'Nothing was changed.') from exc
    changes.append(f'pristine copy kept as {os.path.basename(backup)}')
    return changes


# ---------------------------------------------------------------------------
# Pins and reconstruction settings: the -set lists the launchers apply
# ---------------------------------------------------------------------------

# cmd splits or expands these inside the `-set "key=value"` the .bat side
# replays (CONTRIBUTING.md hard rule 8); a pin carrying one would be applied as
# something else, exit code 0.
_BAT_UNSAFE = frozenset('&^|<>()=,;%!"`')
_KEY_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')

# Instance-specific: it names the ErrorWriter hook with the instance name
# baked in, and startRealityScan.bat builds it for the instance it boots.
FORBIDDEN_PINS = ('appProcessExecCmd',)


def _set_entries(path: str, what: str) -> dict:
    ff = _flightlog_format()
    if not os.path.isfile(path):
        raise PreflightError(
            f'{path} does not exist. It is the {what}; restore it from the '
            f'repository (git checkout).')
    try:
        with open(path, 'rb') as handle:
            has_bom = handle.read(3) == codecs.BOM_UTF8
        entries = ff.read_entries(path)
    except ff.ParamsXmlError as exc:
        raise PreflightError(str(exc)) from exc
    except OSError as exc:
        raise PreflightError(
            f'{path} could not be read ({exc}). It is the {what}; close '
            f'whatever holds it and re-run.') from exc
    if has_bom:
        raise PreflightError(
            f'{path} starts with a UTF-8 byte order mark, which the .bat '
            f'side reads as part of the first line. Re-save it without a '
            f'BOM.')
    if not entries:
        raise PreflightError(
            f'{path} names no <entry>, so it sets nothing. It is the '
            f'{what}; restore it from the repository.')
    for key, value in entries.items():
        if not _KEY_RE.match(key) \
                or key.lower().startswith(_PRIVATE_PREFIXES):
            raise PreflightError(
                f'{path}: "{key}" is not a settings key this module '
                f'applies. Fix or remove the entry.')
        bad = sorted(set(value) & _BAT_UNSAFE)
        if bad or value != value.strip() or not value:
            raise PreflightError(
                f'{path}: the value of {key} ({value!r}) is empty, padded '
                f'or contains {bad or "whitespace"}, which cmd would split '
                f'or expand inside -set "{key}=...". Use a plain value.')
    return entries


def read_pins(metadata_dir: str | None = None) -> dict:
    """{key: value} from Metadata/AppSettingsPins.xml, file order. Raises
    PreflightError when the file is missing, unparseable, empty, or names a
    key that must not be pinned."""
    path = os.path.join(os.path.abspath(metadata_dir or METADATA_DIR),
                        PINS_NAME)
    pins = _set_entries(path, 'list of app-global settings every launcher '
                              'applies')
    for key in pins:
        if key in FORBIDDEN_PINS:
            raise PreflightError(
                f'{path} pins {key}, which is instance-specific: '
                f'startRealityScan.bat builds it with the instance name, '
                f'and one pinned value would point every instance at the '
                f'same marker files. Remove that entry.')
    return pins


def pins_applied(mode: str, policy: str) -> bool:
    """Does the launcher push the pins in this mode under this policy?

    Boot always did (they were startRealityScan.bat's boot line). A reused
    or attached instance gets them only under `auto`: they are app-global
    and persist, so pushing them changes the session someone else may be
    working in.
    """
    return mode == 'boot' or policy == 'auto'


def pin_set_args(metadata_dir: str | None = None, mode: str = 'boot',
                 policy: str | None = None) -> list:
    """['-set', 'key=value', ...] for the launcher to apply; [] when the
    policy keeps pins off an instance that was already running."""
    _require_mode(mode)
    policy = repair_policy() if policy is None else policy
    if not pins_applied(mode, policy):
        return []
    args: list = []
    for key, value in read_pins(metadata_dir).items():
        args += ['-set', f'{key}={value}']
    return args


def read_reconstruction(metadata_dir: str | None = None) -> dict | None:
    """{key: value} from Metadata/ReconstructionParams.xml, or None while
    the owner's export of the Reconstruction panel is still outstanding."""
    path = os.path.join(os.path.abspath(metadata_dir or METADATA_DIR),
                        RECONSTRUCTION_NAME)
    if not os.path.isfile(path):
        return None
    entries = _set_entries(path, 'reconstruction settings applied before '
                                 '-calculateHighModel')
    for key in entries:
        if key.lower().startswith('app'):
            raise PreflightError(
                f'{path} names {key}, an app-global setting. '
                f'Reconstruction settings only; app-global pins belong in '
                f'{PINS_NAME}.')
    return entries


def reconstruction_set_args(metadata_dir: str | None = None) -> list:
    """['-set', 'key=value', ...] to apply before -calculate*Model; []
    until Metadata/ReconstructionParams.xml exists."""
    entries = read_reconstruction(metadata_dir)
    args: list = []
    for key, value in (entries or {}).items():
        args += ['-set', f'{key}={value}']
    return args


def cmd_set_list(path: str, prefixes: tuple = ()) -> list:
    """[(key, value), ...]: the `-set "key=value"` commands a workflow's
    cmd loop issues for a set-list file, in order. An emulation of

        for /f usebackq tokens=2,4 delims=" %%A in ("<file>") do ( ... )

    in the two forms the scripts carry (see CMD_SET_LISTS and
    _OLD_SET_LIST_KEYS for why either has to be emulated at all):

    prefixes ()   every shipped loop: AlignZone.bat, and since 2026-10-03
                  GrowZone.bat, which carries its loop line for line
                  (CalibCellAlign.bat and AlignImagesFromFolder.bat did
                  too until they were archived 2026-10-04);
                  :applyReconstruction too.
                  Token 4, the value, must not be empty, and token 2, the
                  key, must start with a letter - that is what keeps the
                  `<Configuration id="{...}">` header and the xml
                  declaration out. An app* key makes the real loop stop
                  the workflow; here it is returned like any other pair,
                  for the caller to name.
    prefixes set  the filtered loop those scripts carried until
                  2026-10-03 (_OLD_SET_LIST_KEYS), still modelled for a
                  row that declares it. The key must start with one of
                  them, case-sensitively (findstr /b /c:); the value is
                  NOT tested, so a line with one quoted sfm* word and
                  nothing after it issues `-set "sfmX="`.

    `for /f` works on LINES: an empty one is skipped, and so is one whose
    first character is `;`, its default end-of-line marker. It splits on
    the double quote with a RUN of quotes counting as one delimiter - so
    for value="" token 4 is the `/>` behind it, not an empty string.
    """
    with open(path, 'rb') as handle:
        data = handle.read()
    pairs: list = []
    for raw in data.split(b'\n'):
        line = raw.decode('utf-8', 'replace').rstrip('\r').lstrip('"')
        if not line or line.startswith(';'):
            continue
        tokens = [token for token in line.split('"') if token]
        if len(tokens) < 2:
            continue
        key = tokens[1]
        value = tokens[3] if len(tokens) > 3 else ''
        if prefixes:
            if key.startswith(tuple(prefixes)):
                pairs.append((key, value))
        elif value and 'a' <= key[0].lower() <= 'z':
            pairs.append((key, value))
    return pairs


def _cmd_loop_problem(path: str, entries: dict,
                      prefixes: tuple = ()) -> str | None:
    """Why the cmd loop that applies the `prefixes` keys (() = every key)
    would NOT issue exactly the matching part of `entries` (what
    read_entries returned for `path`); None when it issues just that."""
    try:
        applied = cmd_set_list(path, prefixes)
    except OSError as exc:
        return f'it could not be read the way the workflow reads it ({exc})'
    wanted = [(key, value) for key, value in entries.items()
              if not prefixes or key.startswith(tuple(prefixes))]
    said: list = []
    if applied != wanted:
        lost = [key for key, value in wanted if (key, value) not in applied]
        extra = [f'{key}={value}' for key, value in applied
                 if (key, value) not in wanted]
        said.append(
            f'the loop would issue {len(applied)} -set command(s) where the '
            f'file names {len(wanted)} setting(s) for it'
            + (f'; NOT applied as written: {", ".join(lost)}' if lost else '')
            + (f'; applied although no entry says so: {", ".join(extra)}'
               if extra else '')
            + ('' if lost or extra else '; in a different order'))
    foreign = [key for key, value in wanted if not (key + value).isascii()]
    if foreign:
        said.append(
            f'{", ".join(foreign)} carry characters outside ASCII, which '
            f'cmd reads in the console code page, not as UTF-8')
    return '; '.join(said) or None


_CMD_LOOP_REMEDY = ('Write every setting as ONE line of the form '
                    '<entry key="..." value="..."/> - key first, a '
                    'non-empty value, nothing else quoted on that line - '
                    'and keep double quotes out of the comments.')


def _require_mode(mode: str) -> None:
    if mode not in MODES:
        raise PreflightUsageError(
            f'mode {mode!r} is not one of: {", ".join(MODES)}.')


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

@dataclass
class _Context:
    scope: Scope
    mode: str
    policy: str
    exe: str | None
    install_dir: str | None
    metadata_dir: str
    registry: _Registry
    logger: object = None
    entries: dict = field(default_factory=dict)
    actions: dict = field(default_factory=dict)
    attempted: dict = field(default_factory=dict)
    # {(install xml, GUID): does this execution name it?} for every format
    # the first pass found repairable. Kept across the repair, because the
    # second pass sees a file that is fine and would otherwise not know it
    # was written underneath a running instance a moment ago.
    pending: dict = field(default_factory=dict)
    exe_note: str | None = None
    # running_instances(exe), measured at most once per gate call: the two
    # passes of a repairing gate and its memo key must judge one snapshot.
    measured: list = field(default_factory=list)
    # RS_ALLOW_UNPINNED_CRS when it is set to neither 1 nor 0
    # (_unclear_frame)
    unclear_frame: str | None = None

    def subject(self, path: str) -> str:
        return (os.path.basename(path)
                if _inside(path, self.metadata_dir) else path)

    def running(self) -> RunningInstances | None:
        """What is running from this execution's RealityScan.exe; None
        when that cannot be told."""
        if not self.measured:
            try:
                self.measured.append(running_instances(self.exe))
            except OSError:
                self.measured.append(None)
        return self.measured[0]

    def fix_command(self) -> str:
        # The install is named even when it was resolved by default: the
        # operator pastes this into another shell, where RS_EXECUTABLE may
        # not be set and the default could resolve to a different install.
        return fix_command(self.metadata_dir, self.install_dir)


def _fixable(ctx: _Context, action: str, soft: bool = False) -> tuple:
    """(severity, what happens next) for a problem the gate can repair.

    `soft` marks a problem this execution does not depend on: when its
    repair is refused or fails it stays a warning instead of stopping a
    run that never needed it.
    """
    stuck = WARN if soft else BLOCK
    if action in ctx.attempted:
        error = ctx.attempted[action]
        if error:
            return stuck, f'Automatic repair FAILED: {error}'
        return stuck, ('Automatic repair ran and the problem is still '
                       'there. Repair it by hand, then re-run.')
    if ctx.policy == 'refuse':
        return stuck, (f'Checked only ({REPAIR_ENV}=refuse); nothing was '
                       f'changed. Run: {ctx.fix_command()}')
    return FIXABLE, 'The gate repairs this before the run.'


def _configured_executable() -> str | None:
    """`realityscan.executable` from rs_settings.json, read WITHOUT
    SettingsStore: its loader renames a corrupt file aside, and a check
    must not write."""
    try:
        with open(os.path.join(_REPO, 'rs_settings.json'),
                  encoding='utf-8') as handle:
            section = json.load(handle).get('realityscan')
    except (OSError, ValueError, AttributeError):
        return None
    value = section.get('executable') if isinstance(section, dict) else None
    return value if isinstance(value, str) and value.strip() else None


def resolve_executable(env=None) -> tuple:
    """(RealityScan.exe or None, the paths tried), in the order
    RealityScanCLI.find_executable uses: rs_settings.json, RS_EXECUTABLE,
    then the standard install locations, newest first."""
    env = os.environ if env is None else env
    try:
        from .realityscan_interface.realityscan_cli import (
            EXECUTABLE_CANDIDATES)
    except ImportError:
        if _REPO not in sys.path:
            sys.path.insert(0, _REPO)
        from modules.realityscan_interface.realityscan_cli import (
            EXECUTABLE_CANDIDATES)
    tried = [c for c in (_configured_executable(), env.get('RS_EXECUTABLE'))
             if c] + list(EXECUTABLE_CANDIDATES)
    for candidate in tried:
        if os.path.isfile(candidate):
            return candidate, tried
    return None, tried


def _tier_install(ctx: _Context) -> tuple:
    """(findings, build string or None, RealityScan absent?)."""
    out: list = []
    if ctx.exe is None:
        out.append(Finding(
            TIER_INSTALL, BLOCK, 'RealityScan.exe', 'realityscan-absent',
            f'{ctx.exe_note} Install RealityScan 2.2, or name the '
            f'executable: set RS_EXECUTABLE, or "realityscan.executable" '
            f'in rs_settings.json.'))
        return out, None, True
    out.append(Finding(
        TIER_INSTALL, OK, 'RealityScan.exe', 'executable',
        f'{ctx.exe} (install directory {ctx.install_dir})'))

    build, note = _registry_build(ctx.registry)
    if ctx.registry.error:
        out.append(Finding(
            TIER_INSTALL, WARN, 'build', 'registry-unreadable',
            f'The registry could not be read ({ctx.registry.error}), so the '
            f'RealityScan build is unknown. Nothing was verified against '
            f'the build; check {REGISTRY_SHOWN} is readable.'))
    elif build is None:
        out.append(Finding(
            TIER_INSTALL, WARN, 'build', 'build-unknown',
            f'Neither appSharedConfig nor lastRunVersion under '
            f'{REGISTRY_SHOWN} names a build in the layout this reader '
            f'knows. The run is not stopped for it; if RealityScan was '
            f'just installed, start it once so it writes them.'))
    else:
        if note:
            out.append(Finding(
                TIER_INSTALL, WARN, 'build', 'build-ambiguous',
                f'{note}, so which build runs is not certain (an upgrade '
                f'that has not been started yet looks like this). Start '
                f'RealityScan once and close it.'))
        if build in KNOWN_BUILDS:
            out.append(Finding(TIER_INSTALL, OK, 'build', 'build',
                               f'{_dotted(build)} (registry)'))
        else:
            known = ', '.join(_dotted(b) for b in KNOWN_BUILDS)
            out.append(Finding(
                TIER_INSTALL, WARN, 'build', 'build-unverified',
                f'{_dotted(build)} is not a build this repository was '
                f'verified on ({known}). The settings keys, the registry '
                f'layout and the install xml formats were all read from '
                f'that one: re-run the probes before trusting a long run, '
                f'then add the build to KNOWN_BUILDS in '
                f'modules/rs_preflight.py.'))
    return out, _dotted(build), False


def _tier_first_launch(ctx: _Context) -> list:
    """A fresh install opens a sign-in / licence dialog on first start,
    and a headless instance waits behind it forever."""
    clean = ctx.registry.get('isCleanInstall')
    last = ctx.registry.get('lastRunVersion')
    stored = ctx.registry.get('appConfig') is not None
    if ctx.registry.error:
        return [Finding(
            TIER_FIRST_LAUNCH, WARN, 'registry', 'registry-unreadable',
            f'The registry could not be read ({ctx.registry.error}), so '
            f'whether RealityScan has ever been started is unknown. If it '
            f'is a fresh install: start RealityScan once, sign in, close '
            f'it.')]
    fresh = clean not in (None, 0)
    if last is None and (fresh or not stored):
        evidence = (f'no lastRunVersion under {REGISTRY_SHOWN}'
                    + (f', isCleanInstall={clean}' if fresh
                       else ', no appConfig'))
        if ctx.mode != 'boot':
            # The instance being reused or attached to is running, so
            # RealityScan HAS been started: what is unknown is the
            # registry layout, and that never stops a run.
            return [Finding(
                TIER_FIRST_LAUNCH, WARN, 'registry', 'first-launch-unclear',
                f'The registry shows no first start ({evidence}), yet this '
                f'is a {ctx.mode} of a running instance - a registry '
                f'layout this check does not know. Not stopped for it.')]
        return [Finding(
            TIER_FIRST_LAUNCH, BLOCK, 'registry', 'never-launched',
            f'RealityScan has not completed a first start under this '
            f'Windows account ({evidence}). A headless instance would wait '
            f'behind its first-run dialog forever. Start RealityScan once, '
            f'sign in, close it, then re-run. If it HAS been started and '
            f'this still appears, its registry layout has changed: run '
            f'once with {BYPASS_ENV}=off and report it.')]
    if last is None:
        return [Finding(
            TIER_FIRST_LAUNCH, WARN, 'registry', 'first-launch-unclear',
            f'appConfig is stored under {REGISTRY_SHOWN} but '
            f'lastRunVersion is not - a registry layout this check does '
            f'not know. The run is not stopped for it; if RealityScan '
            f'shows a dialog at start, complete it once by hand.')]
    if fresh:
        return [Finding(
            TIER_FIRST_LAUNCH, WARN, 'registry', 'first-launch-unclear',
            f'isCleanInstall={clean} although lastRunVersion is present - '
            f'a registry layout this check does not know. The run is not '
            f'stopped for it; if RealityScan shows a dialog at start, '
            f'complete it once by hand.')]
    return [Finding(TIER_FIRST_LAUNCH, OK, 'registry', 'launched',
                    'RealityScan has been started under this account '
                    '(lastRunVersion present, isCleanInstall clear)')]


def _export_staged() -> bool:
    if EXPORT_PROFILE_SEVERITY not in (WARN, BLOCK):
        raise PreflightUsageError(
            f'EXPORT_PROFILE_SEVERITY is {EXPORT_PROFILE_SEVERITY!r}; it '
            f'must be WARN (staging) or BLOCK.')
    return EXPORT_PROFILE_SEVERITY == WARN


_STAGED_NOTE = ('Reported, not enforced: export profiles are staged at '
                'WARN (EXPORT_PROFILE_SEVERITY in modules/rs_preflight.py).')


def _export_type(kind: str) -> str | None:
    """The coordinate type a spelling sets ('0' .. '3'), or None when it
    is none of them.

    Read as a NUMBER. RealityScan's own exports spell integer keys in hex
    as well as decimal (MvsExportIsGeoreferenced="0x1" in the owner's GUI
    export), so 0x3, 03 and 3.0 are the legacy type as much as 3 is; an
    exact string compare let every one of them through, along with 7 and
    an empty value (review 2026-10-02).
    """
    number = _as_number(kind)
    for canonical in EXPORT_TYPES:
        if number is not None and number == int(canonical):
            return canonical
    return None


def _format_keys() -> dict:
    """{slot: (the key that names the format, the install xml RealityScan
    resolves it against, the command that reads the params file)}."""
    ff = _flightlog_format()
    return {
        SLOT_FLIGHTLOG: (ff.FLIGHTLOG_FORMAT_KEY, 'flightlogs.xml',
                         '-importFlightLog'),
        SLOT_REGISTRATION: (ff.CALIBRATION_EXPORT_FORMAT_KEY,
                            'calibration.xml', '-exportRegistration'),
    }


def _tier_params(ctx: _Context) -> list:
    out: list = []
    ff = _flightlog_format()
    format_keys = _format_keys()
    try:
        manifest = load_manifest(ctx.metadata_dir) if ctx.scope.files else {}
    except PreflightError as exc:
        out.append(Finding(TIER_PARAMS, BLOCK, MANIFEST_NAME,
                           'manifest-invalid', str(exc)))
        manifest = None
    staged = _export_staged()
    universes: dict = {}
    waiting: dict = {}

    def universe_keys(rule: PresetRule):
        """The key set of a rule's universe; None when the owner's export
        is not there yet; a PreflightError when it is there and broken."""
        name = rule.universe
        if name not in universes:
            path = os.path.join(reference_dir(ctx.metadata_dir), name)
            if not os.path.isfile(path):
                universes[name] = None
            else:
                try:
                    keys = set(ff.read_entries(path))
                except (ff.ParamsXmlError, OSError) as exc:
                    universes[name] = PreflightError(str(exc))
                else:
                    # An empty key set makes every preset "complete":
                    # nothing is missing from nothing.
                    universes[name] = keys or PreflightError(
                        f'{path} names no <entry>, so it is not a GUI '
                        f'export of that dialog and nothing can be '
                        f'checked against it.')
        return universes[name]

    for scope_file in ctx.scope.files:
        path = scope_file.path
        subject = ctx.subject(path)
        if not os.path.isfile(path):
            out.append(Finding(
                TIER_PARAMS, BLOCK, subject, 'params-missing',
                f'{path} does not exist ({scope_file.origin} reads it). '
                f'RealityScan given a missing params file falls back to '
                f'whatever the instance holds. Restore the file, or '
                f'correct the path.'))
            continue
        try:
            with open(path, 'rb') as handle:
                has_bom = handle.read(3) == codecs.BOM_UTF8
            entries = ff.read_entries(path)
        except (ff.ParamsXmlError, OSError) as exc:
            out.append(Finding(TIER_PARAMS, BLOCK, subject,
                               'params-unreadable', str(exc)))
            continue
        ctx.entries[path] = entries
        if not entries:
            # Well-formed, and sets nothing: an emptied or truncated file
            # used to read as "no rules, nothing wrong" (review
            # 2026-10-02).
            out.append(Finding(
                TIER_PARAMS, BLOCK, subject, 'params-empty',
                f'{path} names no <entry> ({scope_file.origin} reads it). '
                f'RealityScan given a params file that sets nothing '
                f'applies nothing and runs on whatever the instance '
                f'holds, exit code 0. Restore the file, or correct the '
                f'path.'))
            continue
        ours = _inside(path, ctx.metadata_dir)
        rule = manifest.get(os.path.basename(path).lower()) \
            if manifest and ours else None
        action = 'params:' + os.path.normcase(path)
        enforce: list = []
        found: list = []

        told = {slot: f'it sets {"* / ".join(families)}* keys'
                for slot, families in _SLOT_KEY_FAMILIES.items()
                if any(key.startswith(families) for key in entries)}
        if scope_file.slot:
            told[scope_file.slot] = f'{scope_file.origin} reads it as one'
        for slot in sorted(told):
            key, install_xml, command = format_keys[slot]
            if key not in entries:
                found.append(Finding(
                    TIER_PARAMS, BLOCK, subject, 'format-unnamed',
                    f'{path} is a {slot} params file ({told[slot]}) and '
                    f'does not name {key}. {command} then runs on '
                    f'whatever format the instance last used - nothing '
                    f'fails, columns are dropped or rearranged, exit code '
                    f'0 - and no format of {install_xml} can be verified '
                    f'for it. Add <entry key="{key}" value="{{GUID}}"/> '
                    f'naming the format this pipeline writes (the shipped '
                    f'Metadata template shows it), or correct a '
                    f'misspelled key.'))

        # A set-list is applied by a cmd loop, not read by RealityScan:
        # what counts is what THAT reader makes of it (CMD_SET_LISTS), and
        # the scripts in scope may not all carry the same reader.
        claimed = scope_file.set_list
        if not claimed and scope_file.origin == _PASSED and any(
                key.startswith(_SET_LIST_KEY_FAMILY) for key in entries):
            claimed = ctx.scope.readers
        readers: dict = {}
        for prefixes, who in claimed:
            readers.setdefault(tuple(prefixes), []).append(who)
        for prefixes, users in readers.items():
            who = ', '.join(users)
            via = (who if scope_file.origin in users
                   else f'{scope_file.origin}, for {who}')
            problem = _cmd_loop_problem(path, entries, prefixes)
            if problem:
                found.append(Finding(
                    TIER_PARAMS, BLOCK, subject, 'params-cmd-unreadable',
                    f'{path} is applied by the workflow itself, one -set '
                    f'per line of a cmd loop ({via}), and that loop does '
                    f'not read it the way this check does: {problem}. The '
                    f'run would proceed on settings nobody chose, exit '
                    f'code 0. {_CMD_LOOP_REMEDY}'))
            skipped = [key for key in entries
                       if prefixes and not key.startswith(prefixes)]
            if skipped:
                found.append(Finding(
                    TIER_PARAMS, WARN, subject, 'params-partly-applied',
                    f'{who}: the settings loop there applies only the keys '
                    f'of {path} that start with {" or ".join(prefixes)}, '
                    f'so {len(skipped)} of the {len(entries)} setting(s) '
                    f'it names are NOT applied ({", ".join(skipped)}) and '
                    f'keep whatever the instance holds, exit code 0. '
                    f'{_ALIGN} applies every key, and so has every shipped '
                    f'align script since 2026-10-03 (owner decision: '
                    f'conservative accuracies); port its settings loop to '
                    f'make the file authoritative there too. Reported, '
                    f'not enforced.'))
            pushed = [key for key in entries
                      if not prefixes and key.startswith('app')]
            if pushed:
                found.append(Finding(
                    TIER_PARAMS, BLOCK, subject, 'params-app-key',
                    f'{path} names the app-global setting(s) '
                    f'{", ".join(pushed)}. The settings loop of {who} '
                    f'refuses an app* key - they persist into the next '
                    f'GUI session - and stops there, AFTER the instance '
                    f'has booted and the images are loaded. Remove them '
                    f'from this file; an app-global pin belongs in '
                    f'{PINS_NAME}.'))

        if has_bom:
            lead = (f'{path} starts with a UTF-8 byte order mark. The .bat '
                    f'side reads these files line by line and a BOM has '
                    f'silently invalidated first lines before '
                    f'(rs-reference 04 sec. 3).')
            if ours:
                severity, then = _fixable(ctx, action)
                found.append(Finding(TIER_PARAMS, severity, subject,
                                     'params-bom', f'{lead} {then}',
                                     action if severity == FIXABLE else ''))
            else:
                found.append(Finding(
                    TIER_PARAMS, BLOCK, subject, 'params-bom',
                    f'{lead} It is outside Metadata, so it is not '
                    f'rewritten here: re-save it as UTF-8 without a BOM.'))

        kind = entries.get(EXPORT_TYPE_KEY)
        export_rule = rule is not None and rule.rules == 'export'
        wanted_frame = rule.frame if export_rule else None
        frame = None if kind is None else _export_type(kind)
        if (kind is None and wanted_frame) or (kind is not None and (
                frame in (None, '3') or (
                    wanted_frame and frame != wanted_frame))):
            if kind is None:
                # The NA167 failure with the key left out instead of set
                # wrong: the export then takes whatever type the instance
                # last used.
                detail = (f'{EXPORT_TYPE_KEY} is not named, so the export '
                          f'takes whatever coordinate type the instance '
                          f'holds; this profile must carry {wanted_frame} '
                          f'({EXPORT_TYPES[wanted_frame]}).')
            elif frame is None:
                detail = (f'{EXPORT_TYPE_KEY}={kind!r} is not a coordinate '
                          f'type this build has ('
                          + ', '.join(f'{number} {name}' for number, name
                                      in EXPORT_TYPES.items())
                          + '), so which frame RealityScan exports for it '
                            'is unknown. '
                          + (f'This profile must carry {wanted_frame} '
                             f'({EXPORT_TYPES[wanted_frame]}).'
                             if wanted_frame else
                             'Use 2 for a georeferenced deliverable or 0 '
                             'for a local one.'))
            elif wanted_frame:
                detail = (f'{EXPORT_TYPE_KEY}={kind} '
                          f'({EXPORT_TYPES[frame]}); this profile must '
                          f'carry {wanted_frame} '
                          f'({EXPORT_TYPES[wanted_frame]}).')
            else:
                detail = (f'{EXPORT_TYPE_KEY}={kind} ({EXPORT_TYPES[frame]}'
                          f'): Earth-centred coordinates under a stale CRS '
                          f'label. No preset may carry 3; use 2 for a '
                          f'georeferenced deliverable or 0 for a local '
                          f'one.')
            if staged:
                found.append(Finding(TIER_PARAMS, WARN, subject,
                                     'export-frame',
                                     f'{detail} {_STAGED_NOTE}'))
            elif wanted_frame and ours:
                severity, then = _fixable(ctx, action)
                found.append(Finding(TIER_PARAMS, severity, subject,
                                     'export-frame', f'{detail} {then}',
                                     action if severity == FIXABLE else ''))
            else:
                found.append(Finding(TIER_PARAMS, BLOCK, subject,
                                     'export-frame',
                                     f'{detail} Edit {path}.'))
        if wanted_frame and not staged:
            enforce.append((EXPORT_TYPE_KEY, wanted_frame))

        note = 'no rules in the manifest: existence, parse, BOM and ' \
               'duplicate keys checked'
        if rule is not None:
            drift = [(key, value) for key, value in rule.require
                     if key not in entries
                     or not same_value(entries[key], value)]
            if drift:
                listing = '; '.join(
                    f'{key} is {entries.get(key, "not named")}, must be '
                    f'{value}' for key, value in drift)
                lead = (f'{len(drift)} value(s) differ from the manifest: '
                        f'{listing}.')
                if export_rule and staged:
                    found.append(Finding(TIER_PARAMS, WARN, subject,
                                         'params-drift',
                                         f'{lead} {_STAGED_NOTE}'))
                else:
                    severity, then = _fixable(ctx, action)
                    found.append(Finding(
                        TIER_PARAMS, severity, subject, 'params-drift',
                        f'{lead} {then}',
                        action if severity == FIXABLE else ''))
            if not (export_rule and staged):
                enforce += list(rule.require)

            universe = universe_keys(rule)
            if universe is None:
                waiting.setdefault(rule.universe, (rule, []))[1].append(
                    subject)
                note = (f'{len(entries)} keys; completeness NOT checked '
                        f'({rule.universe} outstanding)')
            elif isinstance(universe, PreflightError):
                found.append(Finding(
                    TIER_PARAMS, BLOCK, subject, 'universe-unreadable',
                    f'{universe} It is the reference {subject} is checked '
                    f'against; restore it from the repository.'))
            else:
                pinned = {key for key, _value in enforce}
                lacks = sorted(universe - set(entries) - pinned)
                extra = sorted(set(entries) - universe)
                aside = (f' It also names {len(extra)} key(s) that dialog '
                         f'does not export ({", ".join(extra)}) - another '
                         f'style\'s, or dead.') if extra else ''
                if lacks:
                    lead = (f'It does not name {len(lacks)} key(s) of '
                            f'{rule.universe}: {", ".join(lacks)}. A '
                            f'params file governs only the keys it names; '
                            f'these keep whatever the instance holds.'
                            f'{aside}')
                    todo = (f' Add them to {path} with the values this '
                            f'preset is meant to have (the reference '
                            f'export shows the owner\'s GUI values).')
                    if rule.rules == 'legacy':
                        found.append(Finding(
                            TIER_PARAMS, WARN, subject,
                            'params-incomplete',
                            f'{lead} Legacy preset: reported, not '
                            f'enforced.{todo}'))
                    elif export_rule and staged:
                        found.append(Finding(
                            TIER_PARAMS, WARN, subject,
                            'params-incomplete',
                            f'{lead} {_STAGED_NOTE}'))
                    else:
                        found.append(Finding(
                            TIER_PARAMS, BLOCK, subject,
                            'params-incomplete', f'{lead}{todo}'))
                elif extra:
                    found.append(Finding(
                        TIER_PARAMS, WARN, subject, 'params-extra-keys',
                        f'Names every key of {rule.universe}.{aside} '
                        f'Remove them if they are not meant for this '
                        f'style.'))
                note = (f'{len(entries)} keys; names every key of '
                        f'{rule.universe}')

        if any(f.action for f in found):
            ctx.actions[action] = (
                lambda path=path, enforce=tuple(enforce), ours=ours:
                repair_params(path, enforce, strip_bom=ours))
        out += found or [Finding(TIER_PARAMS, OK, subject, 'params', note)]

    for name, (rule, subjects) in waiting.items():
        owed = _PANEL_EXPORTS.get(
            rule.panel, 'the {panel} dialog in {style} style').format(
                panel=rule.panel, style=rule.style)
        out.append(Finding(
            TIER_PARAMS, WARN, name, 'universe-missing',
            f'The owner\'s GUI export of {owed} is still outstanding, so '
            f'completeness against that dialog is NOT checked for: '
            f'{", ".join(subjects)} (it is never inferred from another '
            f'style). Export it from RealityScan and save it as '
            f'{os.path.join(reference_dir(ctx.metadata_dir), name)}.'))
    return out


_GUID_RE = re.compile(r'\{[0-9A-Fa-f-]{36}\}')


def _when(epoch: float) -> str:
    return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(epoch))


def _instances_predating(ctx: _Context, inst: str) -> tuple | None:
    """(severity, evidence, what to do) when something running from this
    execution's RealityScan.exe may be OLDER than the install file `inst`;
    None when nothing running is. Asked in reuse and attach mode only: a
    boot starts an instance that reads the file as it stands.

    BLOCK  a process was started before the file was last written, so it
           loaded the file as it was before that write
    WARN   its age cannot be told (no process API here, or a process of
           another account). Said, not stopped for: an unknown that
           nothing the operator does can clear must not become a dead end
    """
    try:
        written = os.stat(inst).st_mtime
    except OSError as exc:
        return (WARN, f'when {inst} was last written could not be read '
                      f'({exc}), so it cannot be compared with the start '
                      f'of the instance this {ctx.mode} talks to.',
                'Not stopped for it; if the file was repaired while that '
                'instance was running, restart the instance first.')
    running = ctx.running()
    lead = f'{inst} was last written {_when(written)}'
    if running is None:
        return (WARN, f'{lead}, and when the RealityScan instance this '
                      f'{ctx.mode} talks to was started could not be '
                      f'measured here (no process list).',
                'Not stopped for it; if the file was repaired while that '
                'instance was running, restart the instance first.')
    older = [start for start in running.starts if start <= written]
    if older:
        return (BLOCK, f'{lead}, and {len(older)} RealityScan process(es) '
                       f'running from {ctx.exe} were started before that '
                       f'(the oldest {_when(min(older))}).',
                f'This is a {ctx.mode} of an instance that was already '
                f'running, so the run is STOPPED until nothing running '
                f'predates the file: restart every RealityScan started '
                f'before {_when(written)} (save first), then re-run.'
                + (' Or close the instance this script would reuse, and '
                   'it boots a fresh one.' if ctx.mode == 'reuse' else ''))
    if running.unreadable:
        return (WARN, f'{lead}, and {running.unreadable} process(es) named '
                      f'{os.path.basename(ctx.exe)} could not be opened to '
                      f'read when they were started (another account\'s).',
                'Not stopped for it; if one of them is the instance this '
                'run talks to and the file was repaired while it was '
                'running, restart it first.')
    return None


def _tier_install_xml(ctx: _Context) -> list:
    """The format GUIDs this execution resolves against the INSTALL copy
    of flightlogs.xml / calibration.xml: the ones in-scope params files
    name, plus the repo's own formats that the stock file does not have.

    Every id is CLASSIFIED - verified, repairable, or a reason to stop -
    and the OK line counts the verified ones only. An id that matched no
    branch used to be counted as fine: a lower-case, brace-less or empty
    value never equalled anything in the upper-cased lists
    flightlog_format answers with, so gpsLogFileFormat="foo" passed where
    "{9999...}" blocked (review 2026-10-02).
    """
    out: list = []
    if ctx.install_dir is None:
        return out
    ff = _flightlog_format()
    repo_copies = dict(ff.MANAGED_FILES)
    named: dict = {}
    unusable: dict = {}
    for scope_file in ctx.scope.files:
        entries = ctx.entries.get(scope_file.path)
        for key, filename, _command in _format_keys().values():
            if entries is None or key not in entries:
                continue
            reader = ctx.subject(scope_file.path)
            value = entries[key].strip()
            if not _GUID_RE.fullmatch(value):
                unusable.setdefault(filename, []).append(Finding(
                    TIER_INSTALL_XML, BLOCK,
                    f'{filename} {value or "(empty)"}', 'format-undefined',
                    f'{reader} sets {key}="{entries[key]}", which is not '
                    f'a format id (a GUID in braces, {{8-4-4-4-12}} hex '
                    f'digits). RealityScan does not fail on an id it '
                    f'cannot resolve against {filename} - it falls back '
                    f'and silently drops or rearranges columns. Set {key} '
                    f'to the id of a format '
                    f'{repo_copies.get(filename, filename)} defines.'))
                continue
            named.setdefault(filename, {}).setdefault(
                value.upper(), []).append(reader)

    command = ff.repair_command(ctx.install_dir)
    running = ctx.mode != 'boot'
    for filename, repo_copy in ff.MANAGED_FILES:
        users = named.get(filename, {})
        found: list = list(unusable.get(filename, ()))
        try:
            inst = ff.installed_path(filename, ctx.install_dir)
            if not inst:
                readers = sorted({s for v in users.values() for s in v})
                out += found + [Finding(
                    TIER_INSTALL_XML, BLOCK if users else WARN, filename,
                    'install-xml-absent',
                    f'{ctx.install_dir} holds no {filename}, the file '
                    f'RealityScan resolves format GUIDs against'
                    + (f' ({", ".join(users)}, named by '
                       f'{", ".join(readers)})' if users else '')
                    + '. Check that this is the directory of the '
                      'RealityScan.exe that will run; repair the '
                      'installation if the file is really gone.')]
                continue
            repo_defined = ff.defined_guids(repo_copy)
            have = ff.defined_guids(inst)
            stock = ff.stock_guids(filename, ctx.install_dir)
            wanted = list(users) + [g for g in ff.custom_guids(
                filename, ctx.install_dir) if g not in users]
            stale = ff.mismatched_formats(filename, wanted, ctx.install_dir)
        except (ff.FlightLogFormatError, OSError) as exc:
            out += found + [Finding(
                TIER_INSTALL_XML, BLOCK if users else WARN, filename,
                'install-xml-unreadable', str(exc))]
            continue

        backup = os.path.basename(inst) + '.bak'
        proven = os.path.isfile(inst + '.bak')
        predates = _instances_predating(ctx, inst) if running else None
        verified = 0
        for guid in wanted:
            needed = guid in users
            who = (f'named by {", ".join(users[guid])}' if needed
                   else 'one of this repository\'s own formats')
            subject = f'{filename} {guid}'
            missing = guid not in have
            if missing and guid not in repo_defined:
                found.append(Finding(
                    TIER_INSTALL_XML, BLOCK, subject, 'format-undefined',
                    f'{who}, but neither {inst} nor {repo_copy} defines '
                    f'it. RealityScan does not fail on an id it cannot '
                    f'resolve - it falls back and silently drops or '
                    f'rearranges columns. Correct the GUID in the params '
                    f'file, or add the format to {repo_copy}.'))
            elif missing or (guid in stale and guid not in stock):
                state = ('is NOT defined in' if missing
                         else 'has a stale layout in')
                severity, then = _fixable(ctx, 'install-xml',
                                          soft=not needed)
                if ctx.policy == 'refuse' \
                        and 'install-xml' not in ctx.attempted:
                    then = (f'Checked only ({REPAIR_ENV}=refuse); the '
                            f'install was not touched. Run: {command}')
                if severity == FIXABLE:
                    ctx.pending[(filename, guid)] = needed
                    if running:
                        then += (f' In {ctx.mode} mode the instance was '
                                 f'started before that repair, so '
                                 + ('the run is then STOPPED until the '
                                    'instance has been restarted.'
                                    if needed else
                                    'restart it before a run that names '
                                    'this format.'))
                found.append(Finding(
                    TIER_INSTALL_XML, severity, subject,
                    'format-missing' if missing else 'format-stale',
                    f'{who}; it {state} {inst}. RealityScan resolves the '
                    f'id against that copy and does not fail on a '
                    f'mismatch. {then}',
                    'install-xml' if severity == FIXABLE else ''))
            elif guid in stale:
                # Whatever its provenance, a NAMED format whose installed
                # layout differs stops the run. flightlog_format's
                # assert_format_installed refuses this exact state, but
                # it guards the align only: GrowZone and
                # MergeZoneComponents import flight logs with no such
                # assert (GuiWorkbench did too until it was archived
                # 2026-10-04), so a warning here let them parse by the
                # old columns,
                # exit code 0 (review 2026-10-02). "Never block on a
                # stock format" still holds for one nothing names - it
                # is not looked at.
                why = (f'the pristine {backup} defines it too, which '
                       f'makes it a stock RealityScan format' if proven
                       else f'with no pristine {backup} nothing proves it '
                            f'is not a stock RealityScan format')
                found.append(Finding(
                    TIER_INSTALL_XML, BLOCK if needed else WARN, subject,
                    'format-stock-differs' if proven else 'format-unproven',
                    f'{who}; {inst} defines it with a different layout '
                    f'than {repo_copy}, which is the layout this pipeline '
                    f'writes and reads. RealityScan parses by the '
                    f'INSTALLED layout, exit code 0. It is not rewritten '
                    f'here: {why}. If it is this repository\'s own (an '
                    f'old hand-merge), vouch for it: {command} --replace '
                    f'{guid} - if it really is RealityScan\'s own, the '
                    f'mirror of it in {repo_copy} is what is wrong: '
                    f'correct that block.'))
            elif guid not in repo_defined:
                found.append(Finding(
                    TIER_INSTALL_XML, WARN, subject, 'format-unmirrored',
                    f'{who}; {inst} defines it but {repo_copy} does not, '
                    f'so there is no reference layout: only its PRESENCE '
                    f'was verified, not its columns. Mirror the format in '
                    f'{repo_copy} to have its layout checked.'))
            elif running and (filename, guid) in ctx.pending:
                # Wrong on the first pass and right now: repaired a
                # moment ago, underneath an instance that was already
                # running. Judged by the file, not by what the repair
                # reported - one that wrote flightlogs.xml and then
                # failed on calibration.xml has still changed this one.
                # Nothing in docs/rs-reference or FINDINGS says
                # RealityScan re-reads the file per import, and the
                # unresolved-id failure is silent, so it is not assumed:
                # downgrade this only once a probe has shown the file is
                # re-read.
                stop = ctx.pending[(filename, guid)] or needed
                found.append(Finding(
                    TIER_INSTALL_XML, BLOCK if stop else WARN, subject,
                    'instance-restart',
                    f'{who}; it was written into {inst} just now, but in '
                    f'{ctx.mode} mode the RealityScan instance was already '
                    f'running and may still hold the format table it '
                    f'loaded at start - an id it cannot resolve does not '
                    f'fail, it silently drops or rearranges columns. '
                    + ('Restart that instance (save first), then re-run.'
                       if stop else
                       'This execution names no such format, so it is not '
                       'stopped; restart the instance before a run that '
                       'does.')))
            elif predates and needed and not (proven and guid in stock):
                # Right in the file, and the file is NEWER than something
                # that is running: written since - by an earlier gate, by
                # the elevated repair command, by hand - underneath an
                # instance that may be the one this run talks to. This is
                # the branch above for every call AFTER the one that made
                # the repair, which used to pass: the file was correct and
                # nothing remembered who had not read it (review
                # 2026-10-02). A format the pristine .bak holds was in the
                # file before any of them started and is not judged.
                severity, evidence, remedy = predates
                found.append(Finding(
                    TIER_INSTALL_XML, severity, subject,
                    'instance-restart' if severity == BLOCK
                    else 'instance-age-unknown',
                    f'{who}; {evidence} An instance resolves the id '
                    f'against the format table it loaded when it started '
                    f'- nothing establishes that it re-reads the file per '
                    f'import - and an id it cannot resolve does not fail, '
                    f'it silently drops or rearranges columns. {remedy}'))
            else:
                verified += 1
        if any(f.action for f in found):
            ctx.actions['install-xml'] = lambda: _repair_install(ctx)
        out += found or [Finding(
            TIER_INSTALL_XML, OK, filename, 'formats',
            f'{verified} format(s) this execution depends on are '
            f'defined in {inst} with the repository layout')]
    return out


def _repair_install(ctx: _Context) -> list:
    ff = _flightlog_format()
    written = ff.install_all_managed(install_dir=ctx.install_dir,
                                     logger=ctx.logger)
    return [f'{count} format(s) written to the installed {name}'
            for name, count in written.items()]


def _pin_state(config: AppConfig, key: str, value: str) -> tuple:
    """(what the registry stores or None, differs?, could be compared?)."""
    stored = config.get(key)
    if stored is not None:
        return stored, not same_value(stored, value), True
    return None, True, key not in config.unreadable


def _stored_name(key: str) -> str:
    return REGISTRY_ALIASES.get(key, (key, None))[0]


def _tier_app_settings(ctx: _Context) -> tuple:
    """(findings, the pin list for the report and the launcher)."""
    try:
        pins = read_pins(ctx.metadata_dir)
    except PreflightError as exc:
        return [Finding(TIER_APP_SETTINGS, BLOCK, PINS_NAME, 'pins-invalid',
                        str(exc))], []
    config = read_app_config(ctx.registry, list(pins))
    apply = pins_applied(ctx.mode, ctx.policy)
    out: list = []
    report: list = []
    matching = 0
    if config.problem:
        out.append(Finding(
            TIER_APP_SETTINGS, WARN, 'appConfig', 'registry-partial',
            f'The stored app settings could not be read in full: '
            f'{config.problem}. Read: {", ".join(config) or "none"}; not '
            f'readable: {", ".join(config.unreadable) or "none"}. '
            + ('The launcher applies every pin regardless.' if apply else
               'Nothing is assumed about the unreadable ones; check them '
               'in RealityScan (WORKFLOW > Application > Settings).')))
    for key, value in pins.items():
        stored, differs, comparable = _pin_state(config, key, value)
        report.append({'key': key, 'value': value, 'registry': stored,
                       'differs': differs if comparable else None,
                       'apply': apply})
        if not comparable:
            continue
        if not differs:
            matching += 1
            continue
        holds = (f'the registry stores {_stored_name(key)}={stored}'
                 if stored is not None else
                 f'the registry does not store {_stored_name(key)} '
                 f'(RealityScan\'s own default is in force)')
        if apply:
            out.append(Finding(
                TIER_APP_SETTINGS, FIXABLE, key, 'pin-differs',
                f'{holds}; the launcher sets {key}={value} with -set on '
                f'this {ctx.mode}. It is app-global and persists into the '
                f'next GUI session.'))
        elif ctx.policy == 'hybrid':
            out.append(Finding(
                TIER_APP_SETTINGS, WARN, key, 'pin-differs',
                f'{holds}; this workflow needs {key}={value}. Not pushed '
                f'into a {ctx.mode} instance under {REPAIR_ENV}=hybrid: '
                f'set it in RealityScan (WORKFLOW > Application > '
                f'Settings), or run with {REPAIR_ENV}=auto.'))
        else:
            out.append(Finding(
                TIER_APP_SETTINGS, BLOCK, key, 'pin-differs',
                f'{holds}; this workflow needs {key}={value}. Checked '
                f'only ({REPAIR_ENV}=refuse) and never pushed into a '
                f'{ctx.mode} instance: set it in RealityScan (WORKFLOW > '
                f'Application > Settings) and close RealityScan so it is '
                f'stored, or run with {REPAIR_ENV}=auto.'))
    if matching:
        out.append(Finding(
            TIER_APP_SETTINGS, OK, PINS_NAME, 'pins',
            f'{matching} of {len(pins)} pin(s) already match the registry'
            + ('; all are applied with -set on this ' + ctx.mode
               if apply else '')))
    return out, report


def _tier_reconstruction(ctx: _Context) -> list:
    if not ctx.scope.reconstructs:
        return []
    path = os.path.join(ctx.metadata_dir, RECONSTRUCTION_NAME)
    try:
        entries = read_reconstruction(ctx.metadata_dir)
    except PreflightError as exc:
        return [Finding(TIER_RECONSTRUCTION, BLOCK, RECONSTRUCTION_NAME,
                        'reconstruction-invalid', str(exc))]
    if entries is None:
        return [Finding(
            TIER_RECONSTRUCTION, WARN, RECONSTRUCTION_NAME,
            'reconstruction-params-missing',
            f'{path} does not exist: the owner\'s GUI export of the '
            f'Reconstruction settings panel is still outstanding. Until '
            f'it is there, -calculateHighModel runs on whatever mvs* '
            f'values this machine\'s registry holds (for example '
            f'mvsMaxVertexCountInPart), unchecked. Export the panel from '
            f'RealityScan and save it as that file; it takes effect on '
            f'the next run.')]
    # The workflows apply this file with the same cmd loop as the
    # alignment settings, so the same second reader has to agree.
    problem = _cmd_loop_problem(path, entries)
    if problem:
        return [Finding(
            TIER_RECONSTRUCTION, BLOCK, RECONSTRUCTION_NAME,
            'reconstruction-invalid',
            f'{path} is applied by :applyReconstruction, one -set per line '
            f'of a cmd loop, and that loop does not read it the way this '
            f'check does: {problem}. The mesh would be calculated on '
            f'settings nobody chose, exit code 0. {_CMD_LOOP_REMEDY}')]
    config = read_app_config(ctx.registry, list(entries))
    differing = [f'{key} (stored {config[key]}, file {value})'
                 for key, value in entries.items()
                 if key in config and not same_value(config[key], value)]
    if differing:
        return [Finding(
            TIER_RECONSTRUCTION, FIXABLE, RECONSTRUCTION_NAME,
            'reconstruction-differs',
            f'{len(differing)} of {len(entries)} setting(s) are stored '
            f'differently in the registry: {"; ".join(differing)}. The '
            f'workflow applies the file with -set before '
            f'-calculateHighModel.')]
    return [Finding(
        TIER_RECONSTRUCTION, OK, RECONSTRUCTION_NAME, 'reconstruction',
        f'{len(entries)} setting(s) applied with -set before '
        f'-calculateHighModel; none is stored differently in the '
        f'registry')]


def _evaluate(ctx: _Context) -> tuple:
    """One pass over the six tiers: (findings, pins, build, absent)."""
    ctx.entries.clear()
    ctx.actions.clear()
    findings, build, absent = _tier_install(ctx)
    findings += _tier_first_launch(ctx)
    for name in ctx.scope.unknown:
        findings.append(Finding(
            TIER_PARAMS, WARN, name, 'workflow-unknown',
            f'{name} has no row in WORKFLOWS (modules/rs_preflight.py), so '
            f'which params files it reads is unknown and only the paths '
            f'passed explicitly were checked. Add a row for it, or pass '
            f'its params files.'))
    if ctx.scope.frame is not None and ctx.unclear_frame:
        findings.append(Finding(
            TIER_PARAMS, WARN, LOCAL_FRAME_ENV, 'export-frame-unclear',
            f'{LOCAL_FRAME_ENV}={ctx.unclear_frame!r} is not 1, so the '
            f'export runs GEOREFERENCED (the type 1 / type 2 profiles, '
            f'checked here) and needs RS_PROJECT_CRS. For a campaign with '
            f'no georeference set it to exactly 1 (the local-frame option '
            f'of the export drivers does); otherwise unset it.'))
    params = _tier_params(ctx)
    findings += _tier_install_xml(ctx)
    findings += params
    app, pins = _tier_app_settings(ctx)
    findings += app
    findings += _tier_reconstruction(ctx)
    return findings, pins, build, absent


def _file_state(path: str):
    try:
        stat = os.stat(path)
    except OSError:
        return (os.path.normcase(path), None, None)
    return (os.path.normcase(path), stat.st_mtime_ns, stat.st_size)


def _memo_key(operation: str, ctx: _Context) -> tuple:
    """Everything a result depends on. A driver that launches twenty
    workflows pays for the checks once; an edited file, a re-saved install
    xml or a setting changed in the GUI is seen at the next call."""
    ff = _flightlog_format()
    paths = [f.path for f in ctx.scope.files]
    reference = reference_dir(ctx.metadata_dir)
    if os.path.isdir(reference):
        paths += [os.path.join(reference, name)
                  for name in sorted(os.listdir(reference))]
    paths += [os.path.join(ctx.metadata_dir, PINS_NAME),
              os.path.join(ctx.metadata_dir, RECONSTRUCTION_NAME)]
    for filename, repo_copy in ff.MANAGED_FILES:
        paths.append(repo_copy)
        if ctx.install_dir:
            installed = os.path.join(ctx.install_dir, filename)
            paths += [installed, installed + '.bak', installed + '.vouched']
    if ctx.exe:
        paths.append(ctx.exe)
    # A reuse or an attach is judged against what is RUNNING (an instance
    # older than the install xml), and that changes with no file changing:
    # a pass memoised while nothing ran must not be replayed once an old
    # instance is there, nor a block's cause outlive the restart.
    running = ctx.running() if ctx.exe and ctx.mode != 'boot' else None
    return (operation, ctx.exe, ctx.install_dir, ctx.metadata_dir, ctx.mode,
            ctx.policy, ctx.scope.label, ctx.scope.workflows,
            ctx.scope.reconstructs, ctx.scope.frame, ctx.unclear_frame,
            EXPORT_PROFILE_SEVERITY,
            tuple(_file_state(p) for p in paths), ctx.registry.digest(),
            running)


_MEMO: dict = {}


def clear_cache() -> None:
    """Forget every memoised result (tests; a long-lived driver that wants
    a fresh look)."""
    _MEMO.clear()


def _context(workflow, params, mode, exe, install_dir, metadata_dir,
             registry_reader, env, logger=None, policy=None) -> _Context:
    env = os.environ if env is None else env
    _require_mode(mode)
    policy = repair_policy(env) if policy is None else _valid_policy(policy)
    metadata_dir = os.path.abspath(metadata_dir or METADATA_DIR)
    scope = resolve_scope(workflow, params, metadata_dir, env)
    note = None
    if exe is None and install_dir:
        candidate = os.path.join(install_dir, 'RealityScan.exe')
        exe = candidate if os.path.isfile(candidate) else None
        note = f'{install_dir} holds no RealityScan.exe.'
    elif exe is None:
        exe, tried = resolve_executable(env)
        note = 'RealityScan.exe was not found (tried: ' + ', '.join(
            tried) + ').'
    elif not os.path.isfile(exe):
        note = f'{exe} does not exist.'
        exe = None
    if exe is not None:
        exe = os.path.abspath(exe)
        install_dir = os.path.abspath(install_dir or os.path.dirname(exe))
    else:
        install_dir = None
    return _Context(scope=scope, mode=mode, policy=policy, exe=exe,
                    install_dir=install_dir, metadata_dir=metadata_dir,
                    registry=_Registry(registry_reader), logger=logger,
                    exe_note=note, unclear_frame=_unclear_frame(env))


def _stamp() -> str:
    return time.strftime('%Y-%m-%d_%H-%M-%S')


def _report(operation: str, ctx: _Context, findings: list, pins: list,
            build, absent: bool) -> Report:
    order = {tier: index for index, tier in enumerate(TIERS)}
    findings = sorted(findings, key=lambda f: order.get(f.tier, len(order)))
    return Report(
        operation=operation, scope=ctx.scope.label,
        workflows=ctx.scope.workflows, mode=ctx.mode, policy=ctx.policy,
        exe=ctx.exe, install_dir=ctx.install_dir,
        metadata_dir=ctx.metadata_dir, build=build,
        params=tuple(f.path for f in ctx.scope.files), findings=findings,
        pins=pins, stamp=_stamp(), absent=absent, frame=ctx.scope.frame)


def _run(operation: str, ctx: _Context) -> Report:
    key = _memo_key(operation, ctx)
    if key in _MEMO:
        return dataclasses.replace(_MEMO[key], cached=True, path=None,
                                   findings=list(_MEMO[key].findings))
    findings, pins, build, absent = _evaluate(ctx)
    if operation != 'check' and ctx.actions:
        first = findings
        done: dict = {}
        for action, repair in list(ctx.actions.items()):
            try:
                done[action] = repair()
                ctx.attempted[action] = None
            except Exception as exc:                    # noqa: BLE001
                ctx.attempted[action] = str(exc)
        findings, pins, build, absent = _evaluate(ctx)
        open_now = {(f.tier, f.subject, f.code) for f in findings
                    if f.severity != OK}
        for f in first:
            if (f.action and ctx.attempted.get(f.action, '') is None
                    and (f.tier, f.subject, f.code) not in open_now):
                was = f.message.rsplit(' The gate repairs this', 1)[0]
                findings.append(Finding(
                    f.tier, FIXED, f.subject, f.code,
                    f'{"; ".join(done[f.action]) or "repaired"}. Was: '
                    f'{was}'))
        key = _memo_key(operation, ctx)
    report = _report(operation, ctx, findings, pins, build, absent)
    # Not memoised: a blocked result (the operator is about to change
    # something), and one that reports a repair - [FIXED] describes this
    # call, and replaying it would claim the repair happened again.
    if not report.blocked and not any(f.severity == FIXED
                                      for f in findings):
        _MEMO[key] = report
    return report


def check(workflow=None, params=None, *, mode: str = 'boot',
          exe: str | None = None, install_dir: str | None = None,
          metadata_dir: str | None = None, registry_reader=None,
          env=None) -> Report:
    """Evaluate every tier and report. NEVER writes: no repair, no .bak,
    no report file, no registry access beyond KEY_READ. For a reuse or an
    attach it also reads when the processes running from `exe` were
    started (running_instances).

    workflow   None or 'base': the tiers every execution needs, no params
               files. 'all': every row of WORKFLOWS. A script name
               ('GenerateModel.bat', 'run_decimate.py') or a list of them:
               those rows.
    params     params xml paths the execution passes (empty strings are
               ignored), checked in addition to the workflow's own.
    mode       'boot' | 'reuse' | 'attach': how the instance is reached;
               decides whether app pins are pushed (see pins_applied).
    exe / install_dir   the RealityScan this execution runs; install_dir
               defaults to the directory of exe, exe to
               resolve_executable().
    registry_reader     see read_app_config.
    env        the environment to read overrides from (default os.environ).

    A repairable problem is FIXABLE under `auto` and `hybrid` and BLOCK
    under `refuse`. Raises PreflightUsageError for an unknown mode or
    repair policy - nothing else.
    """
    return _run('check', _context(workflow, params, mode, exe, install_dir,
                                  metadata_dir, registry_reader, env))


def write_report(report: Report, log_dir: str,
                 stamp: str | None = None) -> str:
    """Write the report as rs_preflight_<stamp>.json in log_dir (beside the
    run log, whose own stamp a launcher passes to pair them); returns the
    path. An existing name gets a numeric suffix rather than being
    replaced."""
    os.makedirs(log_dir, exist_ok=True)
    stem = f'rs_preflight_{stamp or report.stamp}'
    data = json.dumps(report.as_dict(), indent=2)
    for attempt in range(1, 1000):
        path = os.path.join(
            log_dir, stem + ('' if attempt == 1 else f'_{attempt}') + '.json')
        try:
            with open(path, 'x', encoding='utf-8') as handle:
                handle.write(data)
        except FileExistsError:
            continue
        report.path = path
        return path
    raise PreflightError(
        f'{log_dir} already holds a thousand reports named {stem}*.json. '
        f'Clear old ones.')


_BANNER = '=' * 70


def _record_gate(report: Report, log_dir: str | None, stamp: str | None,
                 log: _Log) -> None:
    """Write the gate's report file when a log_dir was given.

    The file is a RECORD of the verdict, not part of it. A log directory
    that cannot be written (a path that is a file, a full disk, a share
    that dropped) used to raise OSError straight out of gate(): in place
    of the PreflightError of a blocked run, whose reasons went with it,
    and as a bare traceback after a run that had passed (review
    2026-10-02). The verdict stands either way; the missing record is
    said out loud and report.path stays None.
    """
    if not log_dir:
        return
    try:
        write_report(report, log_dir, stamp)
    except (OSError, PreflightError) as exc:
        log.warning(f'[{WARN}] {TIER_GATE} report: the preflight report '
                    f'could not be written to {log_dir} ({exc}). The '
                    f'verdict stands; only its record is missing. Check '
                    f'that directory.')


def _special_report(operation, names, mode, metadata_dir, finding,
                    **flags) -> Report:
    return Report(
        operation=operation, scope='workflow' if names else BASE_SCOPE,
        workflows=tuple(names), mode=mode, policy=REPAIR_POLICY, exe=None,
        install_dir=None,
        metadata_dir=os.path.abspath(metadata_dir or METADATA_DIR),
        build=None, params=(), findings=[finding], pins=[], stamp=_stamp(),
        **flags)


def gate(workflow=None, params=None, *, mode: str = 'boot',
         exe: str | None = None, install_dir: str | None = None,
         metadata_dir: str | None = None, registry_reader=None, env=None,
         log_dir: str | None = None, logger=None,
         stamp: str | None = None, policy: str | None = None) -> Report:
    """check(), then repair what the policy allows, then REFUSE if anything
    still blocks. The launchers call this before every execution.

    Returns the Report when the execution may proceed; the launcher then
    applies `report.pin_set_args()`. Raises PreflightError (with `.report`
    and `.exit_code`: 2 blocked, 3 RealityScan absent) when it may not, and
    PreflightUsageError (exit code 4) when asked wrongly.

    Repairs: a drifted required value or a BOM in a Metadata params file
    (one-time .bak); a missing or stale format in the install xml (through
    flightlog_format). Each is logged as [FIXED]. App-global pins are NOT
    written here - they are `-set` arguments, and FIXABLE findings in the
    app-settings tier are the launcher's to apply.

    `log_dir` set: the report is written there as
    rs_preflight_<stamp>.json; a directory that cannot be written is a
    logged warning (report.path stays None), never a change of verdict.
    `policy` overrides RS_PREFLIGHT_REPAIR (the `--fix` command forces
    'auto').

    In reuse or attach mode an install-xml repair is still made, but a
    format this execution names then BLOCKS (`instance-restart`): the
    instance was running before the file was written. Not once - on every
    later call too, while a process running from this RealityScan.exe is
    older than the install xml (running_instances), whoever wrote the
    file. Restarting the instance is what clears it.

    RS_PREFLIGHT=off is the only bypass: a banner, a report that says so,
    and no check at all. RS_PREFLIGHT_DONE is honoured only when
    handshake_valid() proves a live launcher created it (mark_child_env).
    """
    env = os.environ if env is None else env
    log = logger if isinstance(logger, _Log) else _Log(logger)
    names = _workflow_names(workflow)
    what = ', '.join(names) or 'this execution'

    bypass = (env.get(BYPASS_ENV) or '').strip()
    if bypassed(env):
        for line in (_BANNER,
                     f'{BYPASS_ENV}=off - PREFLIGHT BYPASSED for {what}.',
                     'NOTHING was verified: not the RealityScan install, '
                     'not the params files,',
                     'not the install xml formats, not the app settings. '
                     f'Unset {BYPASS_ENV} to restore the gate.',
                     _BANNER):
            log.warning(line)
        report = _special_report('gate', names, mode, metadata_dir, Finding(
            TIER_GATE, WARN, BYPASS_ENV, 'bypassed',
            f'{BYPASS_ENV}=off: the preflight gate was bypassed and '
            f'nothing was verified. Unset {BYPASS_ENV} to restore it.'),
            bypassed=True)
        _record_gate(report, log_dir, stamp, log)
        return report
    if bypass:
        log.info(f'{BYPASS_ENV}={bypass} is not a bypass (only "off" is); '
                 f'running the preflight.')

    done = (env.get(HANDSHAKE_ENV) or '').strip()
    if done:
        honoured, why = handshake_valid(
            done, names, export_frame(env) if _framed(workflow) else None)
        if honoured:
            log.info(f'Preflight for {what}: honouring {HANDSHAKE_ENV} - '
                     f'{why}.')
            report = _special_report('gate', names, mode, metadata_dir,
                                     Finding(TIER_GATE, OK, HANDSHAKE_ENV,
                                             'handshake', why),
                                     handshake=done)
            _record_gate(report, log_dir, stamp, log)
            return report
        log.warning(f'Ignoring {HANDSHAKE_ENV}={done}: {why}. Running the '
                    f'full preflight.')

    ctx = _context(workflow, params, mode, exe, install_dir, metadata_dir,
                   registry_reader, env, logger=log, policy=policy)
    report = _run('gate', ctx)
    for f in report.findings:
        line = f'[{f.severity}] {f.tier} {f.subject}: {f.message}'
        if f.severity == BLOCK:
            log.error(line)
        elif f.severity == WARN:
            log.warning(line)
        elif f.severity != OK and not report.cached:
            log.info(line)
    log.info(f'Preflight for {what}: {report.summary()}')
    _record_gate(report, log_dir, stamp, log)
    if report.blocked:
        blocks = [f for f in report.findings if f.severity == BLOCK]
        raise PreflightError(
            f'RealityScan preflight BLOCKED {what}: {len(blocks)} '
            f'problem(s).\n' + '\n'.join(
                f'  - [{f.tier}] {f.subject}: {f.message}' for f in blocks),
            report, report.exit_code)
    return report


# ---------------------------------------------------------------------------
# The launcher -> child handshake
# ---------------------------------------------------------------------------
# A Python launcher gates, then starts a .bat that calls SetVariables.bat,
# which gates again. RS_PREFLIGHT_DONE=<workflow>:<pid>:<nonce> on the
# CHILD's environment says "already done". An environment variable alone
# proves nothing - one left in an operator's shell would skip the gate for
# every hand-run script from then on - so the value is only honoured while
# a token file the launcher created still exists, names the same workflow
# and launcher pid, and that pid is alive. The launcher removes the token
# when the child exits.

_NONCE_RE = re.compile(r'^[0-9a-f]{32}$')


def _handshake_dir() -> str:
    return os.path.join(tempfile.gettempdir(), 'rs_preflight_handshake')


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL,
                                         wintypes.DWORD]
        kernel32.GetExitCodeProcess.argtypes = [
            wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        limited_query, access_denied, still_active = 0x1000, 5, 259
        handle = kernel32.OpenProcess(limited_query, False, pid)
        if not handle:
            return ctypes.get_last_error() == access_denied
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == still_active
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def mark_child_env(env: dict, report: Report) -> str | None:
    """Tell the child of a launcher that just gated not to gate again.

    Creates the token and sets env['RS_PREFLIGHT_DONE'] on the CHILD
    environment passed in (never os.environ). Returns the value, to hand to
    clear_child_mark() when the child has exited; None when there is
    nothing to mark (the gate was bypassed - the child sees RS_PREFLIGHT=off
    itself - or was itself excused by a handshake that is still in the
    environment).

    Only the Report of a gate() that did not block is accepted: a
    handshake must not be mintable for an execution nobody verified.
    """
    if report.operation != 'gate' or report.blocked:
        raise ValueError('mark_child_env needs the Report of a gate() that '
                         'did not block')
    if report.bypassed or report.handshake:
        return None
    workflow = report.workflows[0] if report.workflows else BASE_SCOPE
    nonce = secrets.token_hex(16)
    pid = os.getpid()
    directory = _handshake_dir()
    try:
        os.makedirs(directory, exist_ok=True)
        with open(os.path.join(directory, nonce + '.json'), 'x',
                  encoding='utf-8') as handle:
            json.dump({'workflow': workflow, 'pid': pid, 'nonce': nonce,
                       'frame': report.frame, 'created': _stamp()}, handle)
    except OSError as exc:
        # Raised by the launchers AFTER the instance lock is taken; as a
        # bare OSError it read as a crash of the launcher with nothing to
        # do next. It is a refusal with a remedy. Not downgraded to "no
        # handshake, let the child gate again": the same %TEMP% is where
        # the workflow lists its app pins and where the launcher captures
        # -getStatus, so a run started over it stops a little later, less
        # legibly.
        with contextlib.suppress(OSError):
            # A token cut short by a full disk backs nothing; do not leave
            # it for the next reader to puzzle over.
            os.unlink(os.path.join(directory, nonce + '.json'))
        raise PreflightError(
            f'The preflight passed, but its handshake token could not be '
            f'written under {directory} ({exc}), so the workflow was not '
            f'started. That directory is in this account\'s temporary '
            f'folder ({tempfile.gettempdir()}): check that TEMP / TMP name '
            f'a directory that exists, can be written to and is not full, '
            f'then re-run.', report) from exc
    value = f'{workflow}:{pid}:{nonce}'
    env[HANDSHAKE_ENV] = value
    return value


def clear_child_mark(value: str | None) -> None:
    """Remove the token behind a mark_child_env() value. Safe on None and
    on a token already gone."""
    if not value:
        return
    nonce = value.rsplit(':', 1)[-1]
    if _NONCE_RE.match(nonce):
        _discard(os.path.join(_handshake_dir(), nonce + '.json'))


@contextlib.contextmanager
def child_env_marked(env: dict, report: Report):
    """`with child_env_marked(env, report): <run the child>` - marks the
    child environment and removes the token however the block exits."""
    value = mark_child_env(env, report)
    try:
        yield value
    finally:
        clear_child_mark(value)


def handshake_valid(value: str, workflow=None, frame=None) -> tuple:
    """(honour it?, why). `workflow` is what the CHILD is about to gate,
    `frame` the export frame it exports in (None: not compared).

    Honoured only when the value has the three fields, its token file
    exists and says the same thing, the launcher pid is alive, the
    launcher gated this workflow (a child gating base scope is covered by
    any launcher gate; a different workflow is not), and it gated the
    export profiles of the same frame. The launcher gates against its own
    environment; a child given an RS_ALLOW_UNPINNED_CRS its launcher did
    not have would export with profiles nobody checked.
    """
    parts = value.rsplit(':', 2)
    if len(parts) != 3 or not parts[1].isdigit() \
            or not _NONCE_RE.match(parts[2]):
        return False, 'it is not <workflow>:<pid>:<nonce>'
    marked, pid, nonce = parts[0], int(parts[1]), parts[2]
    token = os.path.join(_handshake_dir(), nonce + '.json')
    try:
        with open(token, encoding='utf-8') as handle:
            held = json.load(handle)
    except (OSError, ValueError):
        return False, ('no launcher token backs it (stale or hand-set '
                       'value)')
    if not isinstance(held, dict) or held.get('pid') != pid \
            or held.get('workflow') != marked or held.get('nonce') != nonce:
        return False, 'its launcher token says something else'
    if not _pid_alive(pid):
        return False, f'the launcher (pid {pid}) is no longer running'
    names = [_workflow_row(name)[0].lower()
             for name in _workflow_names(workflow)]
    if names and names != [_workflow_row(marked)[0].lower()]:
        return False, (f'the launcher gated {marked}, not '
                       f'{", ".join(_workflow_names(workflow))}')
    gated = held.get('frame')
    if frame is not None and gated is not None and gated != frame:
        return False, (f'the launcher gated the {gated} export profiles '
                       f'of {marked}, and this child exports in the '
                       f'{frame} frame ({LOCAL_FRAME_ENV})')
    return True, (f'launcher pid {pid} already ran the preflight for '
                  f'{marked} (token {nonce[:8]})')


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

class _Usage(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    """argparse exits 2 on a bad command line, and 2 here means BLOCKED."""

    def error(self, message):
        raise _Usage(message)


def _verify_export(directory: str, as_json: bool, extra: list) -> int:
    if not os.path.isdir(directory):
        print(_ascii(f'ERROR: --verify-export: {directory} is not a '
                     f'directory. Pass the export directory that holds '
                     f'the .rsInfo sidecars.'), file=sys.stderr)
        return EXIT_USAGE
    try:
        import importlib
        if _REPO not in sys.path:
            sys.path.insert(0, _REPO)
        oracle_main = importlib.import_module('modules.export_oracle').main
    except Exception as exc:                            # noqa: BLE001
        # Whatever stops it loading - absent, half-written, a missing
        # dependency - the answer is the same: nothing was verified, and
        # that must not look like a verdict on the export.
        print(_ascii(f'ERROR: --verify-export needs modules.export_oracle, '
                     f'which could not be loaded '
                     f'({type(exc).__name__}: {exc}). Nothing was verified; '
                     f'restore modules/export_oracle.py.'),
              file=sys.stderr)
        return EXIT_USAGE
    return oracle_main([directory] + (['--json'] if as_json else [])
                       + list(extra))


def main(argv=None) -> int:
    parser = _Parser(
        prog='python -m modules.rs_preflight',
        description='Verify what RealityScan will actually read before it '
                    'runs. Exit codes: 0 ok, 2 blocked, 3 RealityScan '
                    'absent, 4 usage error. (A workflow .bat adds two of '
                    'its own: 1 no RealityScan.exe found, 5 this gate '
                    'could not be run at all - no interpreter.)')
    ops = parser.add_mutually_exclusive_group(required=True)
    ops.add_argument('--check', action='store_true',
                     help='report only; never writes (default scope: every '
                          'workflow)')
    ops.add_argument('--gate', action='store_true',
                     help='repair per the policy, then refuse if anything '
                          'still blocks (default scope: RS_WORKFLOW, else '
                          'base)')
    ops.add_argument('--fix', action='store_true',
                     help='repair everything repairable, whatever '
                          'RS_PREFLIGHT_REPAIR says (default scope: every '
                          'workflow)')
    ops.add_argument('--verify-export', metavar='DIR',
                     help='verify exported sidecars with '
                          'modules.export_oracle; its own options '
                          '(--preset, --crs, ...) are passed through')
    ops.add_argument('--pins', action='store_true',
                     help='print the app pins to apply for --mode, one '
                          'key=value per line (nothing when the policy '
                          'keeps them off this mode)')
    parser.add_argument('--json', action='store_true',
                        help='emit the report as JSON on stdout')
    parser.add_argument('--workflow', action='append', default=[],
                        metavar='NAME',
                        help='workflow script (GenerateModel.bat, '
                             'run_decimate.py), "all" or "base"; '
                             'repeatable')
    parser.add_argument('--params', action='append', default=[],
                        metavar='XML',
                        help='a params xml this execution passes; '
                             'repeatable')
    parser.add_argument('--mode', default=None,
                        help=f'{" | ".join(MODES)} (default: {MODE_ENV}, '
                             f'else boot)')
    parser.add_argument('--metadata-dir', metavar='DIR')
    parser.add_argument('--install-dir', metavar='DIR',
                        help='the directory holding RealityScan.exe')
    parser.add_argument('--exe', metavar='PATH',
                        help='the RealityScan.exe this execution runs')
    parser.add_argument('--log-dir', metavar='DIR',
                        help='write rs_preflight_<stamp>.json here')
    try:
        args, extra = parser.parse_known_args(argv)
        if extra and not args.verify_export:
            raise _Usage('unrecognized arguments: ' + ' '.join(extra))
    except _Usage as exc:
        print(_ascii(f'ERROR: {exc}\n{parser.format_usage().strip()}'),
              file=sys.stderr)
        return EXIT_USAGE

    if args.verify_export:
        return _verify_export(args.verify_export, args.json, extra)

    mode = (args.mode or os.environ.get(MODE_ENV) or 'boot').strip().lower()
    common = dict(mode=mode, exe=args.exe, install_dir=args.install_dir,
                  metadata_dir=args.metadata_dir)
    workflow = args.workflow or None
    stream = sys.stderr if args.json else sys.stdout
    unwritten = None
    try:
        if args.pins:
            if bypassed():
                # Report.pin_set_args() is empty for a bypassed gate, and
                # this is the same answer for the scripts that ask here.
                # They skip the question when THEY see the bypass; this is
                # for the day the two read the variable differently again
                # (RS_PREFLIGHT="off " listed all five pins for a reused
                # or attached instance of a run where nothing had been
                # verified - review 2026-10-02).
                print(_ascii(f'{BYPASS_ENV}=off: no app pin is listed for '
                             f'a bypassed gate.'), file=sys.stderr)
                return EXIT_OK
            for index, item in enumerate(pin_set_args(args.metadata_dir,
                                                      mode)):
                if index % 2:
                    print(_ascii(item))
            return EXIT_OK
        if args.check:
            report = check(workflow or ALL_WORKFLOWS, args.params, **common)
            if args.log_dir:
                try:
                    write_report(report, args.log_dir)
                except (OSError, PreflightError) as exc:
                    # The check ran; its result is still printed. But the
                    # one thing --log-dir asks for did not happen, and a
                    # traceback (exit 1) or a silent exit 0 would both
                    # misreport that.
                    unwritten = (f'--log-dir: the report could not be '
                                 f'written to {args.log_dir} ({exc}). The '
                                 f'check ran and its result was printed; '
                                 f'pass a directory that can be written.')
        else:
            env = dict(os.environ)
            if args.gate and workflow is None:
                workflow = env.get(WORKFLOW_ENV) or None
            elif args.fix:
                # --fix is the command a BLOCK tells the operator to run.
                # A bypass or a handshake left in their shell must not turn
                # it into a banner and no repair.
                workflow = workflow or ALL_WORKFLOWS
                env.pop(BYPASS_ENV, None)
                env.pop(HANDSHAKE_ENV, None)
            try:
                report = gate(workflow, args.params, log_dir=args.log_dir,
                              logger=_Log(stream=stream), env=env,
                              policy='auto' if args.fix else None,
                              **common)
            except PreflightUsageError:
                raise
            except PreflightError as exc:
                if exc.report is None:
                    raise
                report = exc.report
    except PreflightUsageError as exc:
        print(_ascii(f'ERROR: {exc}'), file=sys.stderr)
        return EXIT_USAGE
    except PreflightError as exc:
        print(_ascii(f'ERROR: {exc}'), file=sys.stderr)
        return exc.exit_code

    if args.json:
        print(json.dumps(report.as_dict(), indent=2))
    elif args.check:
        print(report.text())
    if unwritten:
        print(_ascii(f'ERROR: {unwritten}'), file=sys.stderr)
        return report.exit_code or EXIT_USAGE
    return report.exit_code


if __name__ == '__main__':
    sys.exit(main())
