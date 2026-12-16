"""Guarantee the flight-log FORMAT this pipeline writes is one RealityScan
can actually read.

THE BUG THIS EXISTS TO PREVENT (twice now, both silent):

`Metadata/FlightLogParams.xml` names the parser by GUID
(`gpsLogFileFormat`). RealityScan resolves that GUID against
`flightlogs.xml` **in its own installation directory** - NOT the copy in
this repo. When the GUID is missing there, the import does not fail: it
falls back, and the columns the missing format defined are silently
DROPPED. Exit code 0, images georeferenced, priors quietly gone.

The repo's 13-column format `{B438A617}` was found missing from the
install once (docs/history/PRIORS_DISTORTION_TEST_PLAN.md item 1), merged in by
hand, and the note said "verify it survives app updates". It did not: on
2026-08-16 the install was stock again and
`grep -c B438A617 <install>/flightlogs.xml` returned 0. Because our first
ten columns coincide with the stock `{97F08A22}` layout, position and raw
yaw/pitch/roll still landed - so nothing looked wrong - while columns
10-12 (YawAccuracy, PitchAccuracy, RollAccuracy) were discarded on EVERY
import, leaving `ifUseOriAcc=true` with nothing to consume.

A hand-merge is not a fix; it is a fix with a half-life. This module makes
the dependency explicit and CHECKED, so a reinstall degrades into a loud
stop instead of silently unweighted priors.

It is also the one reader of params/settings xml CONTENT (read_entries),
because the same doctrine applies there: a params file governs only the
keys it names, and a key named twice is a silent last-one-wins.
"""

from __future__ import annotations

import codecs
import ntpath
import os
import re
import secrets
import shutil
import sys
import xml.etree.ElementTree as ET

from .realityscan_interface.realityscan_cli import EXECUTABLE_CANDIDATES


def _install_dirs(executables) -> tuple[str, ...]:
    """The directory of each candidate exe, order kept, duplicates dropped.

    ntpath, not os.path: the candidates are Windows paths whatever platform
    parses them.
    """
    dirs: list[str] = []
    seen: set[str] = set()
    for exe in executables:
        d = ntpath.dirname(exe)
        if d and d.lower() not in seen:
            seen.add(d.lower())
            dirs.append(d)
    return tuple(dirs)


# Where RealityScan looks: beside the exe. Ordered; first existing wins.
# DERIVED from the launcher's own candidate list instead of kept as a second
# list, because the second list drifted (found 2026-10-02): it held one of
# the five directories RealityScanCLI boots from, so a 2.1 install or a
# 'Capturing Reality\RealityScan 2.2' one had no flightlogs.xml as far as
# this guard could see, and it listed 'Epic Games\RealityScan' and
# 'Capturing Reality\RealityCapture', where no candidate exe lives. Those
# two are deliberately NOT carried over: a flightlogs.xml in a directory
# RealityScanCLI cannot launch from is one the running RealityScan never
# resolves against, so verifying or repairing it reports a format as
# installed for a copy nobody reads. A caller that knows the exe passes
# install_dir=dirname(exe) and skips this list entirely.
INSTALL_DIRS = _install_dirs(EXECUTABLE_CANDIDATES)

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_FLIGHTLOGS = os.path.join(_REPO, 'flightlogs.xml')
REPO_CALIBRATION = os.path.join(_REPO, 'calibration.xml')

# Install-directory XMLs this repo extends. RealityScan resolves format
# GUIDs against ITS OWN copies, and reverts them on update, so every one of
# these needs the same self-healing treatment: flightlogs.xml carries the
# priors IN (position, orientation, accuracies, focal), calibration.xml
# carries the solved identity OUT (component membership + prior readback).
MANAGED_FILES: tuple[tuple[str, str], ...] = (
    ('flightlogs.xml', REPO_FLIGHTLOGS),
    ('calibration.xml', REPO_CALIBRATION),
)

_GUID_RE = re.compile(r'\{[0-9A-Fa-f-]{36}\}')

# RealityScan's flightlogs.xml uses `&tab;`, which is NOT a predefined XML
# entity, so a strict parser rejects the file outright. Substituting the
# numeric character reference lets ElementTree read it without changing
# what the separator means.
_CUSTOM_ENTITIES = (('&tab;', '&#9;'),)

# Attributes that only LABEL a format: `desc` is the text the import dialog
# shows and `descID` its localisation string id (rs-reference 06 sec. 2.3).
# They are left out when two layouts are compared, because the six stock
# GUIDs the repo copy mirrors carry the Help's prose `desc` here and the
# terse shipped one in a 2.2 install while parsing identical columns
# (compared against the pristine .bak, 2026-10-02) - counting the label
# would call every one of those stock formats mismatched.
_LABEL_ATTRS = frozenset(('id', 'desc', 'descID'))

# ERROR_SHARING_VIOLATION and ERROR_LOCK_VIOLATION. Both surface in Python
# as PermissionError, the same class an ACL refusal raises, and the remedy
# is the opposite one - so they are told apart by the Win32 code, never by
# the exception class.
_SHARING_WINERRORS = (32, 33)


class FlightLogFormatError(RuntimeError):
    """The configured flight-log format is not readable by RealityScan."""


class ParamsXmlError(FlightLogFormatError):
    """A params/settings xml cannot be trusted to say what it sets."""


def _read_text(path: str, error: type = FlightLogFormatError) -> tuple[str, bool]:
    """(text without the utf-8 BOM, whether there was one), newlines intact.

    Bytes in, no newline translation: text mode turned every CRLF of a
    stock install file into LF on the way through the splice, so "only the
    appended blocks differ" was false for the whole file (the installed
    flightlogs.xml here is LF beside its CRLF .bak, seen 2026-10-02).
    """
    try:
        with open(path, 'rb') as fh:
            raw = fh.read()
    except PermissionError as exc:
        code = _sharing_code(exc, path)
        why = (f'another program holds it open without sharing (WinError '
               f'{code}) - close that program (RealityScan, an editor) and '
               f'retry' if code else f'{exc} - check its permissions')
        raise error(f'{path} could not be read: {why}') from exc
    had_bom = raw.startswith(codecs.BOM_UTF8)
    if had_bom:
        raw = raw[len(codecs.BOM_UTF8):]
    try:
        return raw.decode('utf-8'), had_bom
    except UnicodeDecodeError as exc:
        raise error(f'{path} is not UTF-8 ({exc}) - re-save it as UTF-8; '
                    f'nothing was changed') from exc


def _root_from_text(text: str, path: str, error: type = FlightLogFormatError,
                    advice: str = 'fix or restore that file; nothing was '
                                  'changed') -> ET.Element:
    for bad, good in _CUSTOM_ENTITIES:
        text = text.replace(bad, good)
    try:
        return ET.fromstring(text)
    except ET.ParseError as exc:
        raise error(f'{path} is not well-formed XML ({exc}) - '
                    f'{advice}') from exc


def _parse(path: str, error: type = FlightLogFormatError) -> ET.Element:
    """Parse a RealityScan xml, tolerating its non-standard entities.

    Errors PROPAGATE, now carrying the path. An earlier draft returned an
    empty set on ParseError, which made assert_format_installed() report a
    correctly installed format as missing - the same silent-wrong-answer
    failure mode this module exists to remove.
    """
    text, _ = _read_text(path, error)
    return _root_from_text(text, path, error)


def repo_flightlogs_hint() -> str:
    """Path to the repo's flightlogs.xml, for error messages."""
    return REPO_FLIGHTLOGS


def installed_path(filename: str, install_dir: str | None = None) -> str | None:
    """Path to an install-directory xml RealityScan actually reads.

    `install_dir=None` searches INSTALL_DIRS. An EMPTY install_dir is
    refused, not treated as None: os.path.dirname('RealityScan.exe') is ''
    and so is `--install-dir "%UNSET_VARIABLE%"` from a .bat, and falling
    back to the standard locations there verified - and with repair=True
    wrote to - a different install than the caller had named (found
    2026-10-02).
    """
    if install_dir is None:
        candidates = list(INSTALL_DIRS)
    elif not str(install_dir).strip():
        raise FlightLogFormatError(
            f'The install directory given for {filename} is an empty '
            f'string, which names no RealityScan install. Pass the '
            f'directory that holds RealityScan.exe (an absolute path), or '
            f'no directory at all to search the standard locations.')
    else:
        candidates = [install_dir]
    for d in candidates:
        p = os.path.join(d, filename)
        if os.path.isfile(p):
            return p
    return None


def installed_flightlogs(install_dir: str | None = None) -> str | None:
    """Path to the flightlogs.xml RealityScan actually reads, or None."""
    return installed_path('flightlogs.xml', install_dir)


def _not_found(filename: str, install_dir: str | None) -> str:
    if install_dir:
        return (f"Could not find RealityScan's {filename} in {install_dir} "
                f'- pass the directory that holds RealityScan.exe')
    return (f"Could not find RealityScan's {filename} in any of: "
            + ', '.join(INSTALL_DIRS)
            + '\n  If RealityScan is installed elsewhere, add its exe to '
              'EXECUTABLE_CANDIDATES in modules/realityscan_interface/'
              'realityscan_cli.py (this list is derived from it).')


def _require_installed(filename: str, install_dir: str | None) -> str:
    inst = installed_path(filename, install_dir)
    if not inst:
        raise FlightLogFormatError(_not_found(filename, install_dir))
    return inst


def _repo_copy(filename: str) -> str:
    """The repo copy a managed install xml is extended from."""
    for name, repo_copy in MANAGED_FILES:
        if name.lower() == filename.lower():
            return repo_copy
    raise FlightLogFormatError(
        f'{filename} is not an install xml this repo extends (managed: '
        + ', '.join(name for name, _ in MANAGED_FILES) + ')')


def repair_command(install_dir: str | None = None) -> str:
    """The exact one-line command that performs every install repair.

    For cmd.exe, which is the substrate here: the interpreter running now
    by full path, and the repo as the working directory `-m` needs. An
    error that says "run --install" without either sent the operator to a
    prompt in the wrong directory with a different python.
    """
    cmd = (f'cd /d "{_REPO}" && "{sys.executable}" '
           f'-m modules.flightlog_format --install')
    if install_dir:
        cmd += f' --install-dir "{install_dir}"'
    return cmd


# The key a params xml uses to name a format by GUID, one per direction:
# priors IN through the flight log, solved identity OUT through the
# registration export. calex* = CALibration EXport; that namespace was found
# by probing RealityScan.exe as UTF-16LE, which is how the exe stores its
# setting keys - an ASCII probe finds NONE of them, and a control test with
# four keys known to be valid confirms the probe, not the absence
# (FINDINGS 2026-09-02).
FLIGHTLOG_FORMAT_KEY = 'gpsLogFileFormat'
CALIBRATION_EXPORT_FORMAT_KEY = 'calexFileFormatId'


def read_entries(params_path: str) -> dict[str, str]:
    """Every `<entry>` a params/settings xml sets, as {key: value} in file
    order.

    The value is the `value` attribute, or the text of a `<value>` child:
    RealityScan's own settings export writes `appProcessExecCmd` that way
    (global_settings.xml, GUI export 2026-10-02) while every other key uses
    the attribute. The utf-8 BOM and `&tab;` are tolerated, as in _parse.

    FAILS CLOSED, with ParamsXmlError, on anything that makes the file say
    less than it appears to: malformed xml; an entry with no key; an entry
    whose value is given in both forms or in neither; and a key named
    TWICE. The last was a silent last-one-wins - configured_guid() used to
    return the first match and never looked for a second - so a stale line
    left above a corrected one decided which value a reader believed.

    The SHAPE is checked too: every child of the root must be an <entry>,
    and no <entry> may sit deeper. A GUI export saved inside a wrapper
    element, an `<Entry>`, or some other xml altogether (an html error
    page saved under the params name) all parsed fine and read as {} or
    as fewer keys than the file shows - and a caller that sees no key
    reports nothing wrong with it (review 2026-10-02). Every params file
    in Metadata and every GUI export in _gui_reference is a root holding
    <entry> children and nothing else (surveyed 2026-10-02; the format is
    rs-reference 03 sec. 1.9), so anything else is refused rather than
    skipped. A root with no children at all still returns {}: the file is
    well-formed and sets nothing, which is the CALLER's refusal to make.

    Keys are compared exactly. RealityScan.exe holds `mvsDecimationFactor`
    and `MvsDecimationFactor` as separate strings and whether its parser
    folds case is untested (rs-reference 03 sec. 1.1), so two spellings are
    reported as two keys rather than guessed to be one. A file that does
    not exist raises FileNotFoundError, as open() does.
    """
    root = _parse(params_path, ParamsXmlError)
    strangers = sorted({child.tag for child in root if child.tag != 'entry'})
    if strangers:
        raise ParamsXmlError(
            f'{params_path}: the root <{root.tag}> holds '
            f'<{">, <".join(strangers)}> where only <entry key=... '
            f'value=.../> rows belong. This reader would skip them and '
            f'report the file as setting less than it shows, and whether '
            f'RealityScan applies them is unknown. Re-export the dialog '
            f'from RealityScan, or make every row a direct <entry> of the '
            f'root.')
    if any(inner is not entry
           for entry in root for inner in entry.iter('entry')):
        raise ParamsXmlError(
            f'{params_path}: an <entry> is nested inside another <entry>. '
            f'Only the direct children of the root are read, so the nested '
            f'one sets nothing here although the file shows it. Move it up '
            f'to the root or remove it.')
    entries: dict[str, str] = {}
    for number, entry in enumerate(root.findall('entry'), 1):
        key = entry.get('key')
        if not key:
            raise ParamsXmlError(
                f'{params_path}: <entry> number {number} has no key - '
                f'RealityScan has nothing to apply it to. Fix or remove it.')
        attribute = entry.get('value')
        child = entry.find('value')
        if attribute is not None and child is not None:
            raise ParamsXmlError(
                f'{params_path}: key "{key}" carries BOTH a value attribute '
                f'and a <value> child; which one RealityScan applies is '
                f'unknown. Keep exactly one.')
        if attribute is None and child is None:
            raise ParamsXmlError(
                f'{params_path}: key "{key}" has neither a value attribute '
                f'nor a <value> child, so it sets nothing. Give it a value '
                f'or remove the entry.')
        if key in entries:
            raise ParamsXmlError(
                f'{params_path}: key "{key}" is named more than once '
                f'(entry {number} repeats an earlier one). Only one of the '
                f'values is applied and nothing says which - remove the '
                f'duplicate.')
        entries[key] = attribute if attribute is not None else (child.text or '')
    return entries


def configured_guid(params_path: str,
                    key: str = FLIGHTLOG_FORMAT_KEY) -> str | None:
    """The format GUID a params xml names under `key`."""
    value = read_entries(params_path).get(key)
    if value is None:
        return None
    value = value.strip()
    m = _GUID_RE.search(value)
    return m.group(0).upper() if m else (value or None)


def defined_guids(flightlogs_path: str) -> set[str]:
    """Every format id defined in a flightlogs.xml."""
    root = _parse(flightlogs_path)
    out = set()
    for fmt in root.findall('format'):
        fid = (fmt.get('id') or '').strip()
        if fid:
            out.add(fid.upper())
    return out


def column_count(flightlogs_path: str, guid: str) -> int | None:
    """How many columns the named format parses (max index + 1)."""
    root = _parse(flightlogs_path)
    for fmt in root.findall('format'):
        if (fmt.get('id') or '').strip().upper() != guid.upper():
            continue
        parser = fmt.find('parser')
        if parser is None:
            return None
        idx = [int(c.get('index')) for c in parser
               if c.get('index') is not None and c.get('index').isdigit()]
        return max(idx) + 1 if idx else None
    return None


def _shape(el: ET.Element, skip: frozenset = frozenset()) -> tuple:
    """An element as a comparable value: tag, attributes, text, children.

    Indentation is not content, so whitespace-only text compares as empty;
    any other text is kept exactly, because a calibration.xml <body> is an
    export TEMPLATE whose line breaks are the CSV's line breaks.
    """
    def content(text):
        return text if text and text.strip() else ''
    return (el.tag,
            tuple(sorted((k, v) for k, v in el.attrib.items()
                         if k not in skip)),
            content(el.text),
            tuple((_shape(child), content(child.tail)) for child in el))


def _layout(fmt: ET.Element) -> tuple:
    """What a <format> PARSES or WRITES, its dialog label left out."""
    return _shape(fmt, _LABEL_ATTRS)


def _format_table(root: ET.Element) -> dict[str, list[ET.Element]]:
    """{GUID: [its <format> elements]} in file order. A list, because an
    install copy that defines one id twice is a state to refuse, not to
    collapse into whichever block a set happens to keep."""
    table: dict[str, list[ET.Element]] = {}
    for fmt in root.findall('format'):
        fid = (fmt.get('id') or '').strip().upper()
        if fid:
            table.setdefault(fid, []).append(fmt)
    return table


def _repo_layouts(repo_copy: str) -> dict[str, tuple]:
    """{GUID: layout} for every format the repo copy defines, in file order."""
    table = _format_table(_parse(repo_copy))
    twice = [guid for guid, blocks in table.items() if len(blocks) > 1]
    if twice:
        raise FlightLogFormatError(
            f'{repo_copy} defines {", ".join(twice)} more than once, so '
            f'there is no single layout to install. Remove the duplicate '
            f'block from the repo copy.')
    return {guid: _layout(blocks[0]) for guid, blocks in table.items()}


def _guid_list(guids) -> list[str]:
    if isinstance(guids, str):
        guids = [guids]
    out: list[str] = []
    for guid in guids:
        guid = guid.strip().upper()
        if guid and guid not in out:
            out.append(guid)
    return out


def _stale(inst: str, repo_copy: str, guids=None) -> list[str]:
    """Repo-defined GUIDs the installed copy defines with another layout."""
    repo = _repo_layouts(repo_copy)
    have = _format_table(_parse(inst))
    wanted = list(repo) if guids is None else _guid_list(guids)
    return [guid for guid in wanted
            if guid in repo and guid in have
            and any(_layout(block) != repo[guid] for block in have[guid])]


# `<installed xml>.vouched`: the ids an operator has declared to be this
# repo's own with `--replace GUID`. See _vouched_guids.
_VOUCHED_SUFFIX = '.vouched'
_VOUCHED_HEADER = (
    '# Format ids an operator vouched are this repository\'s OWN formats,',
    '# not RealityScan\'s (python -m modules.flightlog_format --install',
    '# --replace GUID). One id per line. modules/flightlog_format.py reads',
    '# this file: an id listed here is replaced automatically whenever the',
    '# repository layout of that format changes. Delete a line to withdraw',
    '# the vouch.',
)


def _vouched_guids(inst: str) -> set[str]:
    """Ids an operator vouched are the repo's own in this install file.

    WHY A FILE. The vouch used to live only in the `--replace` call that
    made it. That call also created the one-time .bak - from the
    hand-merged file, our format included - so from then on the .bak
    itself said the format was RealityScan's: custom_guids() dropped it,
    and the next time the repo layout changed nothing replaced the stale
    block (review 2026-10-02). The .bak has to stay the file as found (it
    is the only way back), so what the operator said is recorded beside
    it instead and subtracted from "stock".

    A line that is not a format id raises: reading a damaged list as "no
    id vouched" would silently put a format back among the ones that are
    never repaired.
    """
    path = inst + _VOUCHED_SUFFIX
    if not os.path.isfile(path):
        return set()
    text, _ = _read_text(path)
    vouched: set[str] = set()
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if not _GUID_RE.fullmatch(line):
            raise FlightLogFormatError(
                f'{path}: line {number} ({line!r}) is not a format id. '
                f'That file lists the ids vouched to be this repo\'s own '
                f'(--replace GUID), one {{GUID}} per line; correct or '
                f'delete the line. Nothing was changed.')
        vouched.add(line.upper())
    return vouched


def _record_vouched(inst: str, guids, install_dir: str | None,
                    logger=None) -> None:
    """Add `guids` to `<inst>.vouched`. Written BEFORE the install xml, so
    a refused write leaves either nothing changed or a vouch on record -
    never a replaced block whose provenance the next run cannot see."""
    known = _vouched_guids(inst)
    if set(guids) <= known:
        return
    path = inst + _VOUCHED_SUFFIX
    lines = list(_VOUCHED_HEADER) + sorted(known | set(guids))
    try:
        _replace_atomically(path, ('\r\n'.join(lines) + '\r\n').encode('ascii'))
    except PermissionError as exc:
        raise _write_refused(exc, path, inst, install_dir) from exc
    if logger:
        logger.info('Recorded as this repo\'s own in %s: %s', path,
                    ', '.join(sorted(set(guids) - known)))


def _reference_guids(inst: str) -> set[str]:
    """Every format id in the pristine reference for this install file: the
    one-time `<file>.bak`, or the file itself while no .bak exists."""
    backup = inst + '.bak'
    return defined_guids(backup if os.path.isfile(backup) else inst)


def _pristine_guids(inst: str) -> set[str]:
    """Format ids RealityScan itself shipped in this install file.

    Read from the one-time `<file>.bak`, which is the file as it was before
    this module first wrote to it. With no .bak this module has never
    written the file, so the file as it stands is the only pristine
    reference there is - and it is exactly what the .bak would be created
    from. The cost is deliberate: a format someone merged in BY HAND before
    any .bak existed cannot be told from a stock one, so it is not
    rewritten until the operator vouches for it (`--replace GUID`). A
    vouched id is recorded (_vouched_guids) and is not stock from then on.
    """
    return _reference_guids(inst) - _vouched_guids(inst)


def _not_ours_reason(inst: str) -> str:
    backup = inst + '.bak'
    if os.path.isfile(backup):
        return (f'the pristine backup {backup} defines it too, which makes '
                f'it a stock RealityScan format')
    return (f'there is no pristine backup {backup}, so nothing proves it '
            f'is not a stock RealityScan format')


def stock_guids(filename: str, install_dir: str | None = None) -> set[str]:
    """Format ids that are RealityScan's own in the installed `filename`,
    and therefore never rewritten or removed here (see _pristine_guids for
    what counts when no .bak exists, and for the ids an operator vouched
    out of it). Pure read."""
    return _pristine_guids(_require_installed(filename, install_dir))


def custom_guids(filename: str, install_dir: str | None = None) -> list[str]:
    """Repo-defined format ids that are NOT stock in the installed copy:
    the ones this repo owns and is allowed to add or replace. Repo file
    order. Pure read."""
    stock = stock_guids(filename, install_dir)
    return [guid for guid in _repo_layouts(_repo_copy(filename))
            if guid not in stock]


def missing_formats(filename: str, guids=None,
                    install_dir: str | None = None) -> list[str]:
    """Which format ids are ABSENT from the installed copy of `filename`.

    `guids=None` asks about every format the repo copy defines; otherwise
    about exactly the ids given, repo-defined or not - a params file can
    name an id no copy defines, and leaving that one out of the answer
    would report "nothing missing" for a format RealityScan cannot resolve.

    PURE READ: never repairs, never creates the .bak. No installed copy at
    all raises rather than answering "everything is missing", because an
    install step cannot fix an absent RealityScan.
    """
    wanted = (list(_repo_layouts(_repo_copy(filename))) if guids is None
              else _guid_list(guids))
    have = defined_guids(_require_installed(filename, install_dir))
    return [guid for guid in wanted if guid not in have]


def mismatched_formats(filename: str, guids=None,
                       install_dir: str | None = None) -> list[str]:
    """Which repo-defined format ids the installed copy defines with a
    DIFFERENT layout than the repo copy (labels ignored). Pure read.

    An id the repo copy does not define has no reference layout and is
    never reported. Whether a reported id may be replaced automatically is
    a separate question: only when it is not in stock_guids().
    """
    inst = _require_installed(filename, install_dir)
    return _stale(inst, _repo_copy(filename), guids)


def _repair_failed(what: str, exc: Exception, install_dir: str | None) -> str:
    message = f'{what}: {exc}'
    if not isinstance(exc, FlightLogFormatError):
        # A FlightLogFormatError already ends with its own remedy (elevate,
        # close RealityScan, vouch for an id); anything else gets the
        # generic one.
        message += f'\n  Run: {repair_command(install_dir)}'
    return message


def _assert_layout(label: str, guid: str, inst: str, repo_copy: str,
                   repair: bool, heal, logger, install_dir: str | None) -> None:
    """Raise unless the installed block for `guid` has the repo's layout.

    Presence is not enough. An install that still carries an EARLIER
    version of one of our formats under the same id resolves the GUID, so
    the absent-format guard passes, and RealityScan then reads or writes
    by the old columns with exit code 0 - the failure this module exists
    for, one step further in.
    """
    guid = guid.upper()
    if guid not in _stale(inst, repo_copy, [guid]):
        return
    command = repair_command(install_dir)
    drift = (f'{label} {guid} is defined in {inst} with a DIFFERENT layout '
             f'than {repo_copy}, which is the layout this pipeline writes '
             f'and reads.\n'
             f'  RealityScan resolves the id against its INSTALL copy and '
             f'uses the layout it finds there - exit code 0, no warning.')
    if guid in _pristine_guids(inst):
        raise FlightLogFormatError(
            f'{drift}\n'
            f'  It was NOT replaced: {_not_ours_reason(inst)}, and a stock '
            f'format is never rewritten.\n'
            f'  If it is this repo\'s own format (an old hand-merge), vouch '
            f'for it by id:\n'
            f'    {command} --replace {guid}\n'
            f'  If it really is RealityScan\'s own, the mirror of it in '
            f'{repo_copy} is what is wrong: correct that block instead.')
    if not repair:
        raise FlightLogFormatError(
            f'{drift}\n'
            f'  Checked only (repair=False); the install was not touched.\n'
            f'  Run: {command}')
    if logger:
        logger.warning(
            '%s %s in %s has a stale layout - replacing that one block '
            'from %s', label, guid, inst, repo_copy)
    try:
        heal()
    except Exception as exc:                            # noqa: BLE001
        raise FlightLogFormatError(_repair_failed(
            f'{label} {guid} has a stale layout in {inst} and could not be '
            f'replaced automatically', exc, install_dir)) from exc
    if guid in _stale(inst, repo_copy, [guid]):
        raise FlightLogFormatError(
            f'{drift}\n'
            f'  Auto-repair ran and the layout STILL differs.\n'
            f'  Check the <format id="{guid}"> block in {repo_copy}.')
    if logger:
        logger.info('Replaced %s %s in %s with the repo layout',
                    label, guid, inst)


def assert_format_installed(params_path: str, logger=None,
                            install_dir: str | None = None,
                            repair: bool = True) -> str:
    """Raise unless the format named by params_path is installed.

    FAILS CLOSED. A missing format does not fail the import - it silently
    drops columns - so this must be checked BEFORE any -importFlightLog,
    not inferred from the import's exit code afterwards.

    `repair=False` checks and raises WITHOUT touching the install; the
    error names the exact command that performs the repair.
    """
    guid = configured_guid(params_path)
    if not guid:
        raise FlightLogFormatError(
            f'{params_path} names no gpsLogFileFormat GUID')

    inst = _require_installed('flightlogs.xml', install_dir)
    repo_copy = _repo_copy('flightlogs.xml')

    def heal():
        return install_repo_formats(install_dir=install_dir,
                                    repo_flightlogs=repo_copy, logger=logger)

    if guid.upper() not in defined_guids(inst):
        if not repair:
            raise FlightLogFormatError(
                f'Flight-log format {guid} is NOT defined in {inst}.\n'
                f'  RealityScan resolves gpsLogFileFormat against its INSTALL\n'
                f'  directory, not this repo. A missing format does not error -\n'
                f'  it falls back and SILENTLY DROPS the columns that format\n'
                f'  defined.\n'
                f'  Checked only (repair=False); the install was not touched.\n'
                f'  Run: {repair_command(install_dir)}')
        # SELF-HEAL, then re-verify. A hand-run install step is what decayed
        # last time: the format was merged in by hand once, the note said
        # "verify it survives app updates", and the next RealityScan update
        # reverted flightlogs.xml to stock without anyone noticing. Repair
        # has to be part of the code path that needs it, not a chore.
        if logger:
            logger.warning(
                'Flight-log format %s missing from %s - installing it now '
                '(RealityScan reverts this file on update; a missing format '
                'silently DROPS columns rather than failing)', guid, inst)
        try:
            added, _ = heal()
        except Exception as exc:                        # noqa: BLE001
            raise FlightLogFormatError(_repair_failed(
                f'Flight-log format {guid} is missing from {inst} and could '
                f'not be installed automatically', exc, install_dir)) from exc

        if guid.upper() not in defined_guids(inst):
            raise FlightLogFormatError(
                f'Flight-log format {guid} is NOT defined in {inst}, and '
                f'auto-install added {added} format(s) without providing it.\n'
                f'  RealityScan resolves gpsLogFileFormat against its INSTALL\n'
                f'  directory, not this repo. A missing format does not error -\n'
                f'  it falls back and SILENTLY DROPS the columns that format\n'
                f'  defined (orientation accuracies were lost this way on\n'
                f'  every import before 2026-08-16).\n'
                f'  Check that {repo_flightlogs_hint()} defines {guid}.')
        if logger:
            logger.info('Installed flight-log format %s into %s', guid, inst)

    _assert_layout('Flight-log format', guid, inst, repo_copy, repair, heal,
                   logger, install_dir)

    n = column_count(inst, guid)
    if logger:
        logger.info('Flight-log format %s installed in %s (%s columns)',
                    guid, inst, n if n is not None else '?')
    return guid


def assert_calibration_format_installed(params_path: str, logger=None,
                                        install_dir: str | None = None,
                                        repair: bool = True) -> str:
    """Raise unless the registration-export format named by params_path is
    installed.

    The OUT direction of the mechanism assert_format_installed() guards on
    the way in, and it fails the same way: RealityScan resolves
    `calexFileFormatId` against calibration.xml in its INSTALL directory,
    and an id it cannot resolve does NOT error - it falls back to the
    instance's current export settings and writes a CSV in some other
    layout, exit code 0. So the GUID is checked BEFORE the export, and
    AlignZone.bat checks the exported CSV's first line after it. Neither
    half is sufficient alone: this one cannot see which format actually
    ran, and the content check cannot run before there is a CSV.

    Self-heals through install_all_managed() rather than
    install_repo_formats(), because calibration.xml is a managed file in
    its own right - and until this guard existed, NOTHING in the pipeline
    installed it (install_all_managed had zero callers, so the RUMI export
    formats were present only where someone had run --install by hand).

    `repair=False` checks and raises WITHOUT touching the install; the
    error names the exact command that performs the repair.
    """
    guid = configured_guid(params_path, CALIBRATION_EXPORT_FORMAT_KEY)
    if not guid:
        raise FlightLogFormatError(
            f'{params_path} names no {CALIBRATION_EXPORT_FORMAT_KEY} GUID')

    inst = _require_installed('calibration.xml', install_dir)
    repo_copy = _repo_copy('calibration.xml')

    def heal():
        return install_all_managed(install_dir=install_dir, logger=logger)

    if guid.upper() not in defined_guids(inst):
        if not repair:
            raise FlightLogFormatError(
                f'Registration-export format {guid} is NOT defined in '
                f'{inst}.\n'
                f'  -exportRegistration resolves calexFileFormatId against\n'
                f'  the INSTALL directory, not this repo. An unresolved id\n'
                f'  does not error - it falls back to the instance\'s own\n'
                f'  export settings and writes a different layout, exit 0.\n'
                f'  Checked only (repair=False); the install was not touched.\n'
                f'  Run: {repair_command(install_dir)}')
        if logger:
            logger.warning(
                'Registration-export format %s missing from %s - installing '
                'it now (RealityScan reverts this file on update; an id it '
                'cannot resolve does not error, it SILENTLY exports a '
                'different layout)', guid, inst)
        try:
            heal()
        except Exception as exc:                        # noqa: BLE001
            raise FlightLogFormatError(_repair_failed(
                f'Registration-export format {guid} is missing from {inst} '
                f'and could not be installed automatically', exc,
                install_dir)) from exc

        if guid.upper() not in defined_guids(inst):
            raise FlightLogFormatError(
                f'Registration-export format {guid} is NOT defined in '
                f'{inst}, and auto-install did not provide it.\n'
                f'  -exportRegistration resolves calexFileFormatId against\n'
                f'  the INSTALL directory, not this repo. An unresolved id\n'
                f'  does not error - it falls back to the instance\'s own\n'
                f'  export settings, so component membership comes back in a\n'
                f'  layout the parser cannot read, with exit code 0.\n'
                f'  Check that {repo_copy} defines {guid}.')

    _assert_layout('Registration-export format', guid, inst, repo_copy,
                   repair, heal, logger, install_dir)

    if logger:
        logger.info('Registration-export format %s installed in %s',
                    guid, inst)
    return guid


def install_all_managed(install_dir: str | None = None,
                        logger=None, replace=()) -> dict[str, int]:
    """Install every repo format into every managed install-directory xml.

    Returns {filename: formats_written}. A managed file that RealityScan
    does not ship is skipped rather than fatal - only the ones actually
    resolved against matter, and the per-import guard catches a genuinely
    missing format at the point of use.
    """
    out: dict[str, int] = {}
    for filename, repo_copy in MANAGED_FILES:
        if not os.path.isfile(repo_copy):
            continue
        if not installed_path(filename, install_dir):
            if logger:
                logger.warning('No installed %s to extend - skipping', filename)
            continue
        written, _ = install_repo_formats(install_dir=install_dir,
                                          repo_flightlogs=repo_copy,
                                          logger=logger, filename=filename,
                                          replace=replace)
        out[filename] = written
    return out


# A <format> element or a comment, whichever starts first. Comments are
# matched only to be SKIPPED: the repo copies explain their formats in
# comments, and a `<format id=...>` quoted inside one must never be taken
# for a real block. Attribute values are matched as units so a `>` or `/`
# inside a desc cannot end the tag early.
_BLOCK_RE = re.compile(
    r'''<!--.*?-->|<format(?=[\s/>])((?:[^>"']|"[^"]*"|'[^']*')*?)'''
    r'''(?:/>|>.*?</format\s*>)''', re.DOTALL)
_ATTR_RE = re.compile(r'''([^\s=<>"'/]+)\s*=\s*(?:"([^"]*)"|'([^']*)')''')


def _format_spans(text: str, path: str) -> list[tuple[str, int, int]]:
    """(GUID, start, end) of every <format> block in a file's TEXT.

    Cross-checked against the xml parse of the same text: a regular
    expression is not an xml parser, and the moment the two disagree about
    which formats the file holds (a CDATA section, a nesting this module
    has never seen) a splice by offsets would cut the wrong bytes. That
    is a refusal, not a best effort.
    """
    spans: list[tuple[str, int, int]] = []
    for m in _BLOCK_RE.finditer(text):
        if m.group(1) is None:
            continue
        fid = ''
        for attr in _ATTR_RE.finditer(m.group(1)):
            if attr.group(1) == 'id':
                value = attr.group(2) if attr.group(2) is not None else attr.group(3)
                fid = value.strip().upper()
        spans.append((fid, m.start(), m.end()))
    parsed = [(fmt.get('id') or '').strip().upper()
              for fmt in _root_from_text(text, path).findall('format')]
    if [fid for fid, _, _ in spans] != parsed:
        raise FlightLogFormatError(
            f'{path}: the <format> blocks found in the text do not match '
            f'the ones its xml parse reports ({len(spans)} vs '
            f'{len(parsed)}), so no block can be located safely. Nothing '
            f'was changed; edit that file by hand.')
    return spans


def _verify_splice(inst: str, old_root: ET.Element, new_text: str,
                   repo: dict[str, tuple], added: list[str],
                   replaced: list[str]) -> None:
    """Prove the spliced text is the intended file BEFORE it is written:
    the touched ids carry the repo layout, and every other format is
    exactly what it was - label, columns and all."""
    old = _format_table(old_root)
    new = _format_table(_root_from_text(
        new_text, f'The text spliced for {inst}',
        advice='it was NOT written and nothing was changed. The <format> '
               'blocks of that file are not laid out the way this module '
               'can cut; edit it by hand'))
    touched = set(added) | set(replaced)
    wrong = []
    if set(new) != set(old) | set(added):
        wrong.append('the set of format ids is not the old one plus the '
                     'added ones')
    for guid in sorted(touched):
        if [_layout(block) for block in new.get(guid, [])] != [repo[guid]]:
            wrong.append(f'{guid} does not carry the repo layout')
    for guid, blocks in old.items():
        if guid not in touched and ([_shape(b) for b in new.get(guid, [])]
                                    != [_shape(b) for b in blocks]):
            wrong.append(f'{guid} would change although it is not ours')
    if wrong:
        raise FlightLogFormatError(
            f'Refusing to write {inst}: the text splice did not produce '
            f'the intended file (' + '; '.join(wrong) + '). Nothing was '
            'changed; edit that file by hand.')


def _is_elevated() -> bool:
    if os.name == 'nt':
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    return os.geteuid() == 0


def _win32_write_error(path: str) -> int | None:
    """The Win32 error that opening `path` for writing fails with, or None
    when it opens. Changes nothing: OPEN_EXISTING, closed at once.

    Asked of the OS directly because the exception cannot be: Python's
    open() goes through the C runtime, which folds ERROR_SHARING_VIOLATION
    and ERROR_ACCESS_DENIED into one EACCES and drops the code
    (winerror=None, measured 2026-10-02 against a handle held without
    FILE_SHARE_WRITE). Full sharing is requested here, so the only sharing
    conflict left is another program's refusal to share writes.
    """
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    generic_write, share_all, open_existing, normal = 0x40000000, 7, 3, 0x80
    handle = kernel32.CreateFileW(path, generic_write, share_all, None,
                                  open_existing, normal, None)
    if handle == wintypes.HANDLE(-1).value:
        return ctypes.get_last_error()
    kernel32.CloseHandle(handle)
    return None


def _sharing_code(exc: OSError, held: str) -> int | None:
    """The sharing-violation code behind a refused write, or None."""
    code = getattr(exc, 'winerror', None)
    if code not in _SHARING_WINERRORS and os.name == 'nt':
        code = _win32_write_error(held)
    return code if code in _SHARING_WINERRORS else None


def _write_refused(exc: OSError, target: str, held: str,
                   install_dir: str | None) -> FlightLogFormatError:
    """The error for a write the OS refused, by WHY it was refused.

    `target` is what could not be written, `held` the installed file
    another program may have open. A file RealityScan holds open and a
    file an ACL protects both arrive as PermissionError, and their
    remedies are opposite: elevation does nothing against an open handle,
    and closing RealityScan does nothing against an ACL. Reporting the
    first as the second sends the operator to an Administrator prompt that
    fails the same way.
    """
    command = repair_command(install_dir)
    sharing = _sharing_code(exc, held)
    if sharing:
        return FlightLogFormatError(
            f'{held} is open in another program (SHARING VIOLATION, '
            f'WinError {sharing}), so {target} could not be written.\n'
            f'  This is not a permissions problem and an Administrator '
            f'prompt will not get past it.\n'
            f'  Close RealityScan - every instance, headless ones '
            f'included - then run:\n'
            f'    {command}')
    if _is_elevated():
        return FlightLogFormatError(
            f'{target} refused the write although this process IS elevated '
            f'({exc}).\n'
            f'  Not a missing-Administrator problem: clear the file\'s '
            f'read-only attribute and check that security software is not '
            f'guarding the folder, then run:\n'
            f'    {command}')
    return FlightLogFormatError(
        f'No permission to write {target} ({exc}).\n'
        f'  RealityScan\'s install directory is writable only by an '
        f'Administrator and this process is not elevated.\n'
        f'  Open an Administrator Command Prompt (cmd.exe, "Run as '
        f'administrator") and run this one line:\n'
        f'    {command}')


def _discard(path: str) -> None:
    """Remove a temp file of ours; one already gone is the goal reached.

    One that cannot be removed is said out loud: it sits in RealityScan's
    install directory, and nobody looks there for leftovers.
    """
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise FlightLogFormatError(
            f'A temporary file was left behind and could not be removed: '
            f'{path} ({exc}). Delete it by hand, then retry.') from exc


def _backup_once(inst: str, install_dir: str | None) -> str:
    """Create `<inst>.bak` if, and only if, there is none yet.

    ONE-TIME on purpose: the .bak is the pristine stock file, and it is
    what decides which formats are RealityScan's own. Overwriting it after
    a splice would launder our formats into "stock". Copied to a temp name
    and renamed into place, because a .bak cut short by a full disk would
    be kept forever as the pristine copy; os.rename refuses an existing
    destination on Windows, so two instances starting together cannot
    replace each other's backup.
    """
    backup = inst + '.bak'
    if os.path.exists(backup):
        return backup
    partial = f'{backup}.{os.getpid()}.tmp'
    try:
        shutil.copy2(inst, partial)
        os.rename(partial, backup)
    except FileExistsError:
        _discard(partial)
    except PermissionError as exc:
        _discard(partial)
        raise _write_refused(exc, backup, inst, install_dir) from exc
    except OSError:
        _discard(partial)
        raise
    return backup


def _replace_atomically(inst: str, data: bytes) -> None:
    """Write a sibling temp file and swap it over `inst`.

    A reader - RealityScan booting, a second pipeline instance - sees the
    old file or the new one, never a truncated one.
    """
    # One exclusive create under a name of our own, NOT tempfile.mkstemp:
    # on Windows mkstemp answers PermissionError by trying another name -
    # 20 times on the 3.13 here, os.TMP_MAX (2**31-1) times on older
    # interpreters - and a directory that refuses new files, the very case
    # the in-place fallback exists for, refuses every one of them.
    tmp = f'{inst}.{os.getpid()}.{secrets.token_hex(4)}.tmp'
    fh = open(tmp, 'xb')
    try:
        with fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, inst)
    except BaseException:
        _discard(tmp)
        raise


def _overwrite_in_place(inst: str, data: bytes) -> None:
    with open(inst, 'wb') as fh:
        fh.write(data)


def _write_installed(inst: str, data: bytes, install_dir: str | None = None,
                     logger=None) -> str:
    """Put `data` into the installed xml; returns 'atomic' or 'in-place'.

    Atomic first. The in-place write is the FALLBACK for a directory that
    refuses the swap: Program Files commonly lets a user modify one
    existing file an Administrator unlocked for them, but not create or
    rename a file beside it. That path can leave a truncated file if the
    process dies mid-write, which is what the one-time .bak is for.

    The swap alone cannot say WHY it was refused: os.replace over a file
    another program holds open fails with plain access-denied (WinError 5,
    measured 2026-10-02) whatever sharing that program allowed. A file
    opened with write sharing is then simply written in place; one opened
    without it is refused again, and _write_refused reports it as the
    sharing violation it is.
    """
    try:
        _replace_atomically(inst, data)
    except PermissionError as refusal:
        try:
            _overwrite_in_place(inst, data)
        except PermissionError as exc:
            raise _write_refused(exc, inst, inst, install_dir) from exc
        if logger:
            logger.warning(
                '%s refused a temp-file swap (%s) - wrote %s IN PLACE '
                'instead (not atomic; the pristine copy is %s.bak)',
                os.path.dirname(inst), refusal, inst, inst)
        return 'in-place'
    if logger:
        logger.info('Wrote %s atomically (temp file swapped into place)', inst)
    return 'atomic'


def install_repo_formats(install_dir: str | None = None,
                         repo_flightlogs: str = REPO_FLIGHTLOGS,
                         logger=None,
                         filename: str = 'flightlogs.xml',
                         replace=()) -> tuple[int, str]:
    """Merge formats defined in the repo copy into the installed copy.

    ADDS every format whose GUID is absent, and REPLACES the block of one
    of the repo's OWN formats when the install carries it with another
    layout - an earlier version of our format, left by a hand-merge or by
    this function before the repo copy changed. Returns (formats written,
    installed path).

    Never rewrites or removes a STOCK format: an id the pristine .bak
    defines, or one the repo copy does not, is not ours to touch. `replace`
    lists ids the caller vouches are the repo's own despite that (the
    `--replace GUID` switch) - the one way to repair a hand-merge that
    predates any .bak. The vouch is recorded in `<file>.vouched`, so the
    id stays ours for every later repair. Backs the install file up
    first, once.
    """
    inst = _require_installed(filename, install_dir)

    inst_text, had_bom = _read_text(inst)
    inst_root = _root_from_text(inst_text, inst)
    have = _format_table(inst_root)
    repo = _repo_layouts(repo_flightlogs)

    missing = [guid for guid in repo if guid not in have]
    stale = [guid for guid in repo if guid in have
             and any(_layout(block) != repo[guid] for block in have[guid])]
    vouched = set(_guid_list(replace))
    # Only an id the pristine reference holds needs the vouch on record;
    # any other is ours already. Recorded even when its layout is current
    # today: the vouch is about whose format it is, and it is the next
    # layout change that needs it.
    on_record = (sorted(vouched & set(repo) & _reference_guids(inst))
                 if vouched else [])
    if on_record:
        _record_vouched(inst, on_record, install_dir, logger)
    stock = _pristine_guids(inst) if stale else set()
    ours = [guid for guid in stale if guid not in stock]
    if logger:
        for guid in stale:
            if guid not in ours:
                logger.warning(
                    '%s defines %s with a different layout than %s; left '
                    'untouched because %s. If it is this repo\'s own '
                    'format, run: %s --replace %s', inst, guid,
                    repo_flightlogs, _not_ours_reason(inst),
                    repair_command(install_dir), guid)
    if not missing and not ours:
        return 0, inst

    twice = [guid for guid in ours if len(have[guid]) > 1]
    if twice:
        raise FlightLogFormatError(
            f'{inst} defines {", ".join(twice)} more than once with a '
            f'stale layout. RealityScan resolves only one of the blocks and '
            f'nothing says which, so neither is replaced. Delete the stale '
            f'block by hand in an Administrator editor, then run: '
            f'{repair_command(install_dir)}')

    # TEXT-level splice, deliberately not an ElementTree round-trip: writing
    # the tree back would reindent the whole stock file and turn its `&tab;`
    # into `&#9;`. Only the spliced blocks may differ - every other byte,
    # the BOM and the line endings included, is the stock file's.
    repo_text, _ = _read_text(repo_flightlogs)
    repo_spans = {guid: (start, end)
                  for guid, start, end in _format_spans(repo_text,
                                                        repo_flightlogs)}
    eol = '\r\n' if '\r\n' in inst_text else '\n'

    def block(guid: str, indented: bool) -> str:
        start, end = repo_spans[guid]
        while indented and start and repo_text[start - 1] in ' \t':
            start -= 1
        return repo_text[start:end].replace('\r\n', '\n').replace('\n', eol)

    new_text = inst_text
    # Last block first, so the offsets of the earlier ones stay valid.
    for guid, start, end in sorted(_format_spans(inst_text, inst),
                                   key=lambda span: span[1], reverse=True):
        if guid in ours:
            new_text = new_text[:start] + block(guid, False) + new_text[end:]

    if missing:
        # Root tag differs per managed file (<FlightLogs>,
        # <CalibrationExport>, ...), so derive it from the install copy
        # rather than hardcoding one.
        close = new_text.rfind(f'</{inst_root.tag}>')
        if close < 0:
            raise FlightLogFormatError(
                f'{inst} has no </{inst_root.tag}> close tag to splice before')
        addition = (eol + (eol + eol).join(block(guid, True)
                                           for guid in missing) + eol + eol)
        new_text = new_text[:close] + addition + new_text[close:]

    _verify_splice(inst, inst_root, new_text, repo, missing, ours)

    backup = _backup_once(inst, install_dir)
    data = (codecs.BOM_UTF8 if had_bom else b'') + new_text.encode('utf-8')
    _write_installed(inst, data, install_dir, logger)

    if logger:
        logger.info('Installed %d format(s) into %s: %d added, %d replaced '
                    '(backup: %s)', len(missing) + len(ours), inst,
                    len(missing), len(ours), backup)
        if ours:
            logger.info('Replaced stale layout of: %s', ', '.join(ours))
    return len(missing) + len(ours), inst


def main(argv=None) -> int:
    import argparse
    import logging

    logging.basicConfig(level=logging.INFO, format='%(message)s')
    log = logging.getLogger('flightlog_format')

    ap = argparse.ArgumentParser(prog='python -m modules.flightlog_format',
                                 description=__doc__.splitlines()[0])
    ap.add_argument('--install', action='store_true',
                    help='merge repo formats into the RealityScan install')
    ap.add_argument('--check', metavar='PARAMS_XML',
                    help='assert the format named by this params xml is installed')
    ap.add_argument('--install-dir', metavar='DIR',
                    help='the directory holding RealityScan.exe, when it is '
                         'not one of the standard install locations')
    ap.add_argument('--replace', metavar='GUID', action='append', default=[],
                    help='with --install: replace this format even though '
                         'it cannot be proven to be the repo\'s own (an old '
                         'hand-merge with no pristine .bak). Repeatable.')
    args = ap.parse_args(argv)
    if args.replace and not args.install:
        ap.error('--replace only applies to --install')

    try:
        if args.install:
            known = {guid for _, repo_copy in MANAGED_FILES
                     if os.path.isfile(repo_copy)
                     for guid in _repo_layouts(repo_copy)}
            unknown = [g for g in _guid_list(args.replace) if g not in known]
            if unknown:
                raise FlightLogFormatError(
                    f'--replace {", ".join(unknown)}: no repo copy defines '
                    f'that id, so there is nothing to replace it with. '
                    f'Repo-defined ids: {", ".join(sorted(known))}')
            # EVERY managed file, not just flightlogs.xml. calibration.xml
            # carries the registration-export formats, and this command is
            # what the pipeline's error messages tell an operator to run -
            # it has to install what they were told it installs.
            done = install_all_managed(install_dir=args.install_dir,
                                       logger=log, replace=args.replace)
            if not done:
                # The library call skips a managed file RealityScan does
                # not ship; this command is the repair an error message
                # sent an operator to run, and with a mistyped or stale
                # --install-dir it skipped BOTH files and exited 0 - a
                # repair that installed nothing and looked like success.
                lacking = [repo_copy for _, repo_copy in MANAGED_FILES
                           if not os.path.isfile(repo_copy)]
                raise FlightLogFormatError(
                    'Nothing was installed. '
                    + (f'The repo copies to install from are missing '
                       f'({", ".join(lacking)}) - restore them (git '
                       f'checkout).' if len(lacking) == len(MANAGED_FILES)
                       else _not_found(
                           ' or '.join(name for name, _ in MANAGED_FILES),
                           args.install_dir)))
            for name, written in done.items():
                log.info('%d format(s) written to installed %s', written, name)
        if args.check:
            guid = assert_format_installed(args.check, logger=log,
                                           install_dir=args.install_dir)
            log.info('OK: %s is installed', guid)
        if not args.install and not args.check:
            inst = installed_flightlogs(args.install_dir)
            log.info('installed flightlogs.xml: %s', inst)
            if inst:
                for g in sorted(defined_guids(inst)):
                    log.info('  %s  (%s columns)', g, column_count(inst, g))
    except FlightLogFormatError as exc:
        log.error('ERROR: %s', exc)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
