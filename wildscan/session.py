"""Session model for the WildScan portal - RC_Main's interaction, preserved.

The portal mirrors the flow the pipeline has had since RC_Main:

    1. expedition / dive / data location / results root   (this module)
    2. checkbox stage selection, everything sensible pre-selected
    3. ONE question at a time, in module order, each parameter's own
       DESCRIPTION as the prompt, honouring disable_when_module_active
    4. parameter summary, then run - with gates between stages

This file owns the non-UI halves: raw-data auto-detection, results-root
structure, last-run persistence, the question list, command assembly, and
the pre-run RealityScan preflight (which workflow scripts each enabled
stage launches, and what modules.rs_preflight says about them).
It is a PORTAL ONLY - the pipeline scripts are untouched, and chained
modules run in a single main.py invocation exactly as they always have
(the in-process hand-off between Batch Directory and Alignment IS the
current data handling; splitting them would change behaviour).

Last-run answers persist via the pipeline's own SettingsStore under the
'wildscan' section of rs_settings.json, so the next session opens with the
previous expedition, dive, data location and results root as defaults.
"""
from __future__ import annotations

import logging
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Stdlib-only at import (its own contract: the hand-run .bat files call it
# with whatever interpreter is on PATH), so the portal stays importable
# and testable on a machine with no RealityScan and no extra packages.
from modules import rs_preflight

from .workspace import Workspace, _find_flight_logs

REPO = Path(__file__).resolve().parent.parent

_quiet = logging.getLogger("wildscan.session")
_quiet.addHandler(logging.NullHandler())
_quiet.propagate = False

VIDEO_EXTS = {".mov", ".mp4", ".avi", ".mkv", ".mts"}
NAV_HINTS = ("datatable", "nav", "flight", "rumi")
NAV_EXTS = {".csv", ".txt", ".tsv"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}

# Pipeline module chain, in RC_Main's order, plus the post-align stages the
# portal drives as separate commands.
CHAIN_STAGES = ["extract", "georeference", "preprocess", "batch", "align"]
POST_STAGES = ["merge", "model", "export", "publish"]
ALL_STAGES = CHAIN_STAGES + POST_STAGES

MODULE_DISPLAY = {
    "extract": "Extract Images",
    "georeference": "Georeference Images",
    "preprocess": "Preprocess Images",
    "batch": "Batch Directory",
    "align": "RealityScan Alignment",
}

# The results layout the pipeline itself creates under the results root -
# shown to the operator so "auto-created structure" is explicit, created by
# the MODULES, never by the portal.
RESULTS_LAYOUT = [
    ("raw_images/", "extracted or copied survey imagery"),
    ("preprocessed_images/", "CLAHE output (align + texture source)"),
    ("batched_images_by_zone/", "per-zone trees + batch_inputs.json"),
    ("aligned_components/", "per-zone .rsalign + identity manifests"),
    ("merged/", "merge attempts, assembly project, EVALUATION_READY"),
    ("exports/", "OBJ/FBX/PLY/LAS deliverables per component"),
    ("logs/", "driver + resource logs"),
    ("RC_projects/", "dated project copies"),
]


# ----------------------------------------------------------------- cameras

# The owner's official camera table (2026-07-29) - suggestions offered when
# an unrecognised filename prefix matches a letter. The PIPELINE's camera
# truth stays in modules/camera_registry.py; the portal only identifies,
# asks, and records.
# superseded-by modules/cameras.json cameras/families - pending migration step (c+)
OFFICIAL_CAMERAS = {
    "Z": "Zeuss 24mm rectilinear zoom (Standard Science Camera)",
    "C": "Cinema (fisheye; 16mm) - Widefield Camera Array",
    "P": "Port (fisheye; 16mm) - Widefield Camera Array",
    "S": "Starboard (fisheye; 16mm) - Widefield Camera Array",
    "U": "Upper (fisheye; 16mm)",
    "M": "Mid (fisheye; 16mm)",
    "L": "Lower (24mm zoom rectilinear lens)",
}


@dataclass
class CameraScan:
    """Camera identities parsed from the imagery filenames."""
    known: dict = field(default_factory=dict)     # family -> (count, example)
    unknown: dict = field(default_factory=dict)   # prefix -> (count, example)

    def summary_lines(self) -> list[str]:
        from modules import camera_registry
        lines = []
        for fam, (count, example) in sorted(self.known.items()):
            cam = camera_registry.CAMERAS.get(
                camera_registry.FAMILY_CAMERA.get(fam, ""), None)
            desc = cam.key if cam else fam
            lines.append(f"camera {desc}: {count:,} images "
                         f"({fam}, e.g. {example}) - priors on file")
        for prefix, (count, example) in sorted(self.unknown.items()):
            suggestion = OFFICIAL_CAMERAS.get(prefix.upper()[:1])
            hint = f" - looks like {suggestion}" if suggestion else ""
            lines.append(f"UNRECOGNISED camera '{prefix}': {count:,} images "
                         f"(e.g. {example}) - will ask{hint}")
        return lines


_PREFIX_RE = None


def scan_cameras(image_dir: str | Path, sample_per_dir: int = 200) -> CameraScan:
    """Parse camera identities from filenames: the registry decides KNOWN
    (priors on file); anything else groups by its leading alpha prefix and
    becomes a question."""
    import re as _re

    from modules import camera_registry
    scan = CameraScan()
    root = Path(image_dir)
    if not root.is_dir():
        return scan
    prefix_re = _re.compile(r"^([A-Za-z]+)")
    for dirpath, _dirs, files in os.walk(root):
        taken = 0
        for name in files:
            if Path(name).suffix.lower() not in IMAGE_EXTS:
                continue
            taken += 1
            if taken > sample_per_dir:
                break
            fam = camera_registry.family(name)
            if fam:
                count, example = scan.known.get(fam, (0, name))
                scan.known[fam] = (count + 1, example)
            else:
                m = prefix_re.match(name)
                prefix = (m.group(1) if m else "?").lower()
                count, example = scan.unknown.get(prefix, (0, name))
                scan.unknown[prefix] = (count + 1, example)
    return scan


def camera_questions(scan: CameraScan, saved: dict[str, str]) -> list["Question"]:
    """One block of questions per UNRECOGNISED camera prefix: the official
    name (suggested from the owner's letter table), lens, and - always -
    lever arm and tilt. Answers are recorded for the pipeline maintainers
    (camera_registry/MOUNTS stay the runtime truth) and become the next
    session's defaults."""
    questions: list[Question] = []
    for prefix in sorted(scan.unknown):
        count, example = scan.unknown[prefix]
        letter = prefix.upper()[:1]
        suggested = OFFICIAL_CAMERAS.get(letter, "")
        base = f"cam_{prefix}"
        questions += [
            Question("cameras", f"{base}_name",
                     f"Unrecognised camera '{prefix}' ({count} images, e.g. "
                     f"{example}). Official camera name",
                     "text", saved.get(f"{base}_name", suggested),
                     required=True),
            Question("cameras", f"{base}_lens",
                     f"'{prefix}' lens (e.g. fisheye 16mm / rectilinear 24mm)",
                     "text", saved.get(f"{base}_lens", "")),
            Question("cameras", f"{base}_lever",
                     f"'{prefix}' lever arm from vehicle centre, metres "
                     "forward/lateral/down (e.g. 1.0/0.0/1.0)",
                     "text", saved.get(f"{base}_lever", ""), required=True),
            Question("cameras", f"{base}_tilt",
                     f"'{prefix}' tilt (camera pitch down from horizontal, "
                     "degrees)",
                     "number", saved.get(f"{base}_tilt", ""), required=True),
        ]
    return questions


# ---------------------------------------------------------------- detection

@dataclass
class RawDataScan:
    """What the data location actually holds - drives prefills."""
    videos: list[Path] = field(default_factory=list)
    nav_files: list[Path] = field(default_factory=list)
    image_count: int = 0
    image_dirs: list[Path] = field(default_factory=list)
    utm_logs: list[Path] = field(default_factory=list)

    def summary_lines(self) -> list[str]:
        lines = []
        if self.videos:
            lines.append(f"{len(self.videos)} video(s): "
                         + ", ".join(v.name for v in self.videos[:3])
                         + (" ..." if len(self.videos) > 3 else ""))
        if self.nav_files:
            lines.append(f"{len(self.nav_files)} nav candidate(s): "
                         + ", ".join(n.name for n in self.nav_files[:3]))
        if self.image_count:
            lines.append(f"{self.image_count:,} images in "
                         f"{len(self.image_dirs)} folder(s)")
        if self.utm_logs:
            lines.append(f"georeferenced flight log present: "
                         f"{self.utm_logs[0].name}")
        if not lines:
            lines.append("nothing recognised yet - point me at the cruise "
                         "data folder")
        return lines


def scan_raw_data(location: str | Path) -> RawDataScan:
    """Read-only census of a cruise data folder (bounded depth, cheap)."""
    scan = RawDataScan()
    root = Path(location)
    if not root.is_dir():
        return scan
    image_dirs: dict[Path, int] = {}
    for dirpath, dirnames, files in os.walk(root):
        depth = len(Path(dirpath).relative_to(root).parts)
        if depth >= 3:
            dirnames[:] = []
        images_here = 0
        for name in files:
            ext = Path(name).suffix.lower()
            low = name.lower()
            path = Path(dirpath) / name
            if ext in VIDEO_EXTS:
                scan.videos.append(path)
            elif ext in NAV_EXTS and any(h in low for h in NAV_HINTS):
                if low.startswith("flight_log") and low.endswith("_utm.txt"):
                    scan.utm_logs.append(path)
                else:
                    scan.nav_files.append(path)
            elif ext in IMAGE_EXTS:
                images_here += 1
        if images_here:
            image_dirs[Path(dirpath)] = images_here
    scan.image_count = sum(image_dirs.values())
    scan.image_dirs = sorted(image_dirs, key=lambda p: -image_dirs[p])
    # Prefer *final_datatable* nav files, mirroring geoall's own preference.
    scan.nav_files.sort(key=lambda p: ("final_datatable" not in p.name.lower(),
                                       p.name.lower()))
    return scan


# -------------------------------------------------------------- persistence

def _settings():
    from module_base.settings_store import SettingsStore
    return SettingsStore()


_PERSISTED_FIELDS = ("expedition", "dive", "cruise_folder", "raw_images_dir",
                     "video_path", "processed_data", "results_base",
                     "continue_automatically")


def load_last_run() -> dict:
    """The previous session's answers - the new defaults (owner directive)."""
    store = _settings()
    out = {}
    for key in _PERSISTED_FIELDS:
        value = store.get("wildscan", key, None)
        if value not in (None, ""):
            out[key] = str(value)
    answers = store.get("wildscan", "answers", None)
    if isinstance(answers, dict):
        out["answers"] = {str(k): str(v) for k, v in answers.items()}
    return out


def save_last_run(session: "Session") -> None:
    store = _settings()
    store.set("wildscan", "expedition", session.expedition)
    store.set("wildscan", "dive", session.dive)
    store.set("wildscan", "cruise_folder", session.cruise_folder)
    store.set("wildscan", "raw_images_dir", session.raw_images_dir)
    store.set("wildscan", "video_path", session.video_path)
    store.set("wildscan", "processed_data", session.processed_data)
    store.set("wildscan", "results_base", str(Path(session.results_root).parent))
    store.set("wildscan", "continue_automatically",
              session.continue_automatically)
    store.set("wildscan", "answers", dict(session.answers))


# ------------------------------------------------------------------ session

@dataclass
class Session:
    expedition: str = ""
    dive: str = ""
    # Raw data - three separate lines (owner 2026-07-29): the cruise dive
    # folder (video + nav as delivered), a folder of raw stills, and/or a
    # specific video. Any subset may be filled.
    cruise_folder: str = ""
    raw_images_dir: str = ""
    video_path: str = ""
    # Processed data - a results-SHAPED location where ROVDataConcat has
    # already run (datatables exist) but the pipeline stages have not.
    processed_data: str = ""
    results_root: str = ""
    continue_automatically: bool = False
    enabled: list[str] = field(default_factory=list)
    answers: dict[str, str] = field(default_factory=dict)   # cli_long -> value

    @property
    def label(self) -> str:
        """The expedition_dive label the pipeline's daily saves use."""
        bits = [b for b in (self.expedition.strip(), self.dive.strip()) if b]
        return "_".join(bits).upper()

    def workspace(self) -> Workspace:
        return Workspace(self.results_root)

    def suggested_results_root(self, base: str | None) -> str:
        if not (self.expedition or self.dive):
            return base or ""
        return str(Path(base or str(REPO.parent)) / self.label.lower())


def default_session() -> Session:
    last = load_last_run()
    s = Session(
        expedition=last.get("expedition", ""),
        dive=last.get("dive", ""),
        cruise_folder=last.get("cruise_folder", ""),
        raw_images_dir=last.get("raw_images_dir", ""),
        video_path=last.get("video_path", ""),
        processed_data=last.get("processed_data", ""),
        continue_automatically=(last.get("continue_automatically", "false")
                                .lower() == "true"),
        answers=dict(last.get("answers", {})),
    )
    base = last.get("results_base", "")
    if base and s.label:
        s.results_root = str(Path(base) / s.label.lower())
    return s


def default_enabled(ws: Workspace) -> list[str]:
    """Resume-aware pre-selection: stages already DONE are unticked, the
    rest ticked - RC_Main pre-selected everything; a resumable portal
    pre-selects what remains."""
    statuses = ws.detect()
    return [k for k in ALL_STAGES
            if statuses.get(k) is None or statuses[k].status != "done"]


# ---------------------------------------------------------------- questions

@dataclass
class Question:
    stage: str                   # stage key it belongs to
    arg: str                     # cli_long
    prompt: str                  # the parameter's own description (RC_Main)
    kind: str                    # text | path | file | number | bool
    default: str = ""
    required: bool = False
    choices: tuple[str, ...] = ()

    def validate(self, value: str) -> str | None:
        value = value.strip()
        if not value:
            return "this one is required" if self.required else None
        if self.choices and value.lower() not in {c.lower()
                                                  for c in self.choices}:
            return "must be one of: " + ", ".join(self.choices)
        if self.kind == "path" and not Path(value).is_dir():
            return f"{value} is not a directory"
        if self.kind == "file" and not Path(value).is_file():
            return f"{value} is not a file"
        if self.kind == "number":
            try:
                float(value)
            except ValueError:
                return "must be a number"
        if self.kind == "bool" and value.lower() not in ("true", "false"):
            return "true or false"
        return None


_KIND_BY_NAME = {
    "image_input_video": "file",
    "geo_input_image_dir": "path",
    "geo_input_flight_log": "file",
    "pre_input_image_dir": "path",
    "batch_input_image_dir": "path",
    "batch_flight_log_path": "file",
    "rs_input_image_dir": "path",
    "rs_flight_log_path": "file",
}
# geo_input_type is REQUIRED (audit 2026-08-07): it has default_value None,
# so a blank answer used to be accepted, dropped from argv, and only
# rejected by GeoreferenceImages.validate_parameters ("No data type
# specified") after the operator had already pressed Run.
_REQUIRED = {"image_input_video", "geo_input_image_dir",
             "geo_input_flight_log", "geo_input_type"}
# Answers constrained to a fixed set - validated at the question, not four
# screens later.
_CHOICES_BY_NAME = {
    "geo_input_type": ("Zeuss", "WCA", "WCA2025", "All"),
}
# Alignment's per-zone model flags are a separate, gated stage here.
_FORCED_ANSWERS = {"r_model_generate": "false", "r_model_cull_poly": "false",
                   "r_model_texture": "false", "r_model_simplify": "false",
                   "r_display_output": "false"}

_MODULES = None


def _module_registry() -> dict:
    global _MODULES
    if _MODULES is None:
        from modules.extract_images.extract_images import ExtractImages
        from modules.georeference.georeference_images import GeoreferenceImages
        from modules.image_batcher.batch_directory import BatchDirectory
        from modules.preprocess_images.preprocess_images import PreprocessImages
        from modules.realityscan_interface.realityscan_interface import (
            RealityScanAlignment)
        _MODULES = {
            "extract": ExtractImages(_quiet),
            "georeference": GeoreferenceImages(_quiet),
            "preprocess": PreprocessImages(_quiet),
            "batch": BatchDirectory(_quiet),
            "align": RealityScanAlignment(_quiet),
        }
    return _MODULES


def chain_arg_names(chain: list[str]) -> set[str]:
    """Every ``--<cli_long>`` main.py's parser ACCEPTS for this chain.

    Mirrors main.py's initialize_parameters exactly: the two global
    parameters, plus each enabled module's parameters minus any whose
    disable_when_module_active names another enabled module. main.py builds
    its argparse from the ENABLED modules only and rejects anything else
    with exit 2, so forwarding the full persisted answer set made the
    portal's own command unrunnable on 29 of 31 stage selections - and
    default_enabled() unticks completed stages, so the SECOND session
    always landed in the broken region (audit 2026-08-07).
    """
    names = {"output_dir", "continue_automatically"}
    enabled_displays = {MODULE_DISPLAY[k] for k in chain if k in MODULE_DISPLAY}
    for key in chain:
        module = _module_registry().get(key)
        if module is None:
            continue
        for p in module.get_parameters().values():
            disabled_by = getattr(p, "disable_when_module_active", None)
            if disabled_by:
                if isinstance(disabled_by, str):
                    disabled_by = [disabled_by]
                if any(d in enabled_displays for d in disabled_by):
                    continue
            names.add(p.cli_long)
    return names


def scan_processed_data(location: str | Path) -> dict[str, list[Path]]:
    """A results-shaped location where ROVDataConcat already ran: find its
    datatables and any georeferenced flight logs (read-only)."""
    out: dict[str, list[Path]] = {"datatables": [], "utm_logs": []}
    root = Path(location)
    if not root.is_dir():
        return out
    for dirpath, dirnames, files in os.walk(root):
        depth = len(Path(dirpath).relative_to(root).parts)
        if depth >= 3:
            dirnames[:] = []
        for name in files:
            low = name.lower()
            if low.endswith(".csv") and "datatable" in low:
                out["datatables"].append(Path(dirpath) / name)
            elif low.startswith("flight_log") and low.endswith("_utm.txt"):
                out["utm_logs"].append(Path(dirpath) / name)
    # geoall's own preference: *final_datatable* first.
    out["datatables"].sort(key=lambda p: ("final_datatable" not in p.name.lower(),
                                          p.name.lower()))
    return out


def _detection_prefills(session: Session, scan: RawDataScan) -> dict[str, str]:
    """Auto-detected answers, keyed by cli_long. Only offered as defaults -
    every one still passes through its question. Source priority: the
    operator's explicit lines (video / raw images / processed data) beat the
    cruise-folder scan."""
    ws = session.workspace()
    out: dict[str, str] = {}
    if session.video_path and Path(session.video_path).is_file():
        out["i_input"] = session.video_path
    elif scan.videos:
        out["i_input"] = str(scan.videos[0])
    raw = (Path(session.raw_images_dir)
           if session.raw_images_dir and Path(session.raw_images_dir).is_dir()
           else None)
    if raw is None and ws.raw_images.is_dir():
        raw = ws.raw_images
    if raw is None and scan.image_dirs:
        raw = scan.image_dirs[0]
    if raw:
        out["g_input"] = str(raw)
        out["p_input"] = str(raw)
    processed = scan_processed_data(session.processed_data) \
        if session.processed_data else {"datatables": [], "utm_logs": []}
    if processed["datatables"]:
        out["g_flight_log"] = str(processed["datatables"][0])
    elif scan.nav_files:
        out["g_flight_log"] = str(scan.nav_files[0])
    batch_src = ws.preprocessed if ws.preprocessed.is_dir() else raw
    if batch_src:
        out["b_input"] = str(batch_src)
    logs = _find_flight_logs(ws.raw_images) or _find_flight_logs(ws.root)
    logs = [p for p in logs if ws.batched not in p.parents]
    if not logs and processed["utm_logs"]:
        logs = processed["utm_logs"]
    if not logs and scan.utm_logs:
        logs = scan.utm_logs
    if logs:
        out["b_flight_log_path"] = str(logs[0])
    out["r_project_label"] = session.label
    return out


def build_questions(session: Session, scan: RawDataScan) -> list[Question]:
    """RC_Main's question list: per enabled chain module, in order, each
    prompt_user parameter - SKIPPING any whose disable_when_module_active
    names another enabled module (the upstream module will hand the value
    over in-process, exactly as the pipeline already does)."""
    enabled_displays = {MODULE_DISPLAY[k] for k in session.enabled
                        if k in MODULE_DISPLAY}
    detected = _detection_prefills(session, scan)
    questions: list[Question] = []

    # Camera identification comes FIRST: parse the imagery's camera names;
    # recognised families carry priors on file; every unrecognised prefix
    # asks for the official name plus lever/tilt (owner directive).
    image_source = detected.get("g_input") or session.raw_images_dir
    if image_source:
        cam_scan = scan_cameras(image_source)
        questions += camera_questions(cam_scan, session.answers)

    for key in CHAIN_STAGES:
        if key not in session.enabled:
            continue
        for name, p in _module_registry()[key].get_parameters().items():
            if not p.prompt_user:
                continue
            if p.cli_long in _FORCED_ANSWERS:
                continue
            disabled_by = getattr(p, "disable_when_module_active", None)
            if disabled_by:
                if isinstance(disabled_by, str):
                    disabled_by = [disabled_by]
                if any(d in enabled_displays for d in disabled_by):
                    continue
            kind = _KIND_BY_NAME.get(name)
            if kind is None:
                kind = ("bool" if p.type is bool
                        else "number" if p.type in (int, float) else "text")
            default = (detected.get(p.cli_long)
                       or session.answers.get(p.cli_long)
                       or ("" if p.default_value is None
                           else str(p.default_value)))
            questions.append(Question(
                stage=key, arg=p.cli_long,
                prompt=(p.description or p.name).strip(),
                kind=kind, default=default,
                required=name in _REQUIRED,
                choices=_CHOICES_BY_NAME.get(name, ())))
    return questions


# ----------------------------------------------------------------- commands

@dataclass
class StageCommand:
    stage: str                   # display label for the gate screen
    argv: list[str]
    env: dict[str, str]
    needs_realityscan: bool = False

    @property
    def display(self) -> str:
        return " ".join(a if " " not in a else f'"{a}"' for a in self.argv)


def build_commands(session: Session) -> list[StageCommand]:
    """The run plan: ONE main.py invocation for every enabled chain module
    (in-process hand-off preserved - portal only), then each post stage as
    its own command with a gate between them."""
    commands: list[StageCommand] = []
    chain = [k for k in CHAIN_STAGES if k in session.enabled]
    ws = session.workspace()

    # RealityScan machine constants (RS_INSTANCE / RS_CACHE_DIR /
    # RS_HEADLESS), resolved ONCE per run plan from the settings store's
    # 'realityscan' section (module_base.settings_store.realityscan_env -
    # the single source of truth; headless defaults False = visible, owner
    # decision 2026-08-07). PRECEDENCE: a variable already set in the
    # user's environment wins over the stored default - realityscan_env
    # returns the env value unchanged in that case, so when CommandRunner
    # overlays this dict onto the inherited environment the user's
    # override survives.
    from module_base.settings_store import realityscan_env
    rs_env = realityscan_env(_settings())

    if chain:
        argv = [sys.executable, str(REPO / "main.py"),
                "--output_dir", session.results_root,
                "--continue_automatically", "true"]
        # ONLY the flags main.py's parser accepts for THIS selection.
        # session.answers is the persisted superset (it carries the whole
        # previous run's answers by design, so a resumed session keeps its
        # defaults) - forwarding all of it made argparse exit 2 with
        # "unrecognized arguments" before a single stage ran.
        accepted = chain_arg_names(chain)
        for arg, value in session.answers.items():
            # cam_* answers are the portal's camera record (persisted for
            # the maintainers + next session), never main.py arguments.
            if arg.startswith("cam_"):
                continue
            if arg not in accepted:
                continue
            if value.strip():
                argv += [f"--{arg}", value.strip()]
        # The forced model flags belong to RealityScan Alignment, so they
        # are only legal when 'align' is in the chain; they used to be
        # appended unconditionally, which alone rejected every
        # align-less selection.
        if "align" in chain:
            for arg, value in _FORCED_ANSWERS.items():
                argv += [f"--{arg}", value]
        env = {"RS_MODULES": ",".join(MODULE_DISPLAY[k] for k in chain),
               "RS_NO_INTERACTIVE": "1", "PYTHONIOENCODING": "utf-8"}
        needs_rs = "align" in chain
        if needs_rs:
            env.update(rs_env)
        commands.append(StageCommand(
            stage=" + ".join(MODULE_DISPLAY[k] for k in chain),
            argv=argv, env=env, needs_realityscan=needs_rs))

    if "merge" in session.enabled:
        argv = [sys.executable, str(REPO / "merge_zones.py"),
                "--components_root", str(ws.aligned),
                "--images_root", str(ws.batched),
                "--output", str(ws.root / "merged"),
                "--name", f"{session.label or ws.root.name}_Assembly",
                "--project_label", session.label,
                "--min_size", "50", "--target", "0.95",
                "--visible", "true", "--auto_model", "false",
                "--ladder", "merge_first", "--merge_scope", "neighbour",
                "--pair_gate", "overlap", "--assemble_only", "false",
                # 0.0025 = the owner's bounded-loss decision (2026-07-28):
                # 0.25% of input cameras, sized from the hull's real loss
                # (5-11 of 4,865) with an order of magnitude of headroom.
                # Pinned HERE deliberately (not rs_settings): drivers that
                # left merge options unpinned inherited another session's
                # stored values (final review 2026-07-29, item c), and
                # test_wildscan pins this flag by test. Scale band 0.90-1.10
                # is the metric-scale oracle gate (2026-07-26), set after two
                # align-time scale collapses (0.175, 0.236) shipped with
                # camera-count oracles green; known-good components measure
                # 0.937-1.119. Full provenance: merge_zones.merge_cluster's
                # loss_tolerance_frac comment.
                "--loss_tolerance", "0.0025", "--scale_gate", "true",
                "--scale_min", "0.9", "--scale_max", "1.1"]
        commands.append(StageCommand(
            stage="Merge Components", argv=argv,
            env={"PYTHONIOENCODING": "utf-8", **rs_env},
            needs_realityscan=True))

    if "model" in session.enabled:
        commands.append(StageCommand(
            stage="Generate Models",
            argv=[sys.executable, str(REPO / "run_models.py"),
                  "--workspace", session.results_root],
            env={"PYTHONIOENCODING": "utf-8", **rs_env},
            needs_realityscan=True))

    if "export" in session.enabled:
        # Through the python driver -> RealityScanCLI.run_batch_script,
        # like merge and model (hard rule 1). The old ["cmd","/c",bat,...]
        # Popen had no instance lock, no marker hygiene, no verified
        # shutdown, broke on space-containing checkout paths, and let the
        # 'start ""'-booted RealityScan GUI inherit the runner's stdout
        # PIPE (WINDOWS TRAP 2026-08-07) - run_batch_script gives the .bat
        # a log file instead. Deliverable pinning (OBJ_NiraParts /
        # FBX_Parts / dense PLY) stays in ExportDeliverables.bat and its
        # Metadata presets; the driver carries the three arguments the
        # .bat has always taken, plus the FRAME (planned_export_frame): the
        # driver refuses a georeferenced export with no CRS (2026-10-02).
        names_file = ws.exports / "components.names"
        frame, frame_env = planned_export_frame(ws, session.enabled)
        commands.append(StageCommand(
            stage="Export Deliverables",
            argv=[sys.executable,
                  str(REPO / "modules" / "export_deliverables.py"),
                  "--project", str(ws.assembly_project() or ""),
                  "--exports", str(ws.exports),
                  "--names", str(names_file),
                  "--log_dir", str(ws.root / "logs"),
                  *frame],
            env={"PYTHONIOENCODING": "utf-8", **rs_env, **frame_env},
            needs_realityscan=True))

    if "publish" in session.enabled:
        argv = [sys.executable, str(REPO / "publish_batch.py"),
                "--workspace", session.results_root,
                "--prefix", session.label or ws.root.name]
        # Placement comes from each mesh's own .rsInfo sidecar, which records
        # what the exporter actually did. The flight log is pinned here as the
        # INDEPENDENT nav check on that reading - and pinned rather than left
        # to publish_batch for the same reason --loss_tolerance is: the portal
        # states what it ran (audit 2026-08-07). Before 2026-08-31 this passed
        # --input-crs, which the exports needed because they carry raw UTM
        # metres; that flag is gone, and the vertical it could never express
        # was the reason every published wreck sat at the sea surface.
        log = workspace_flight_log(ws)
        if log:
            argv += ["--flight-log", str(log)]
        if not (os.environ.get("CESIUM_ION_TOKEN")
                or os.environ.get("NIRACLIENT_DIR")):
            argv.append("--dry-run")
        commands.append(StageCommand(
            stage="Publish (Cesium / Nira)", argv=argv,
            env={"PYTHONIOENCODING": "utf-8"}))

    return commands


# ---------------------------------------------------------------- preflight

# Stage -> the workflow scripts it launches against RealityScan, named as
# the rows of modules.rs_preflight.WORKFLOWS. () = the stage never starts
# RealityScan. EVERY key of ALL_STAGES has a row on purpose: a stage that
# is missing here would be planned and run with nothing checked for it,
# and "nothing to report because nothing was looked at" is the failure
# this table exists to remove (NA167, 2026-10-01: every deliverable went
# out in local coordinates off an export preset nobody had read, exit
# code 0). stage_workflows() refuses such a stage and
# testing/test_wildscan_preflight.py fails on it.
#
# Derived by reading what each stage's command runs:
#   align    main.py -> RealityScanAlignment -> AlignZone.bat (an
#            RS_ALIGN_SCRIPT variant is resolved by rs_preflight itself)
#   merge    merge_zones.py -> MergeZoneComponents.bat. Its GenerateModel
#            launch sits behind --auto_model, which build_commands pins to
#            false: modelling is the next stage, behind its own gate.
#   model    run_models.py -> GenerateModel.bat per component, then one
#            SaveProjectCopy.bat
#   export   modules/export_deliverables.py -> ExportDeliverables.bat
#   publish  publish_batch.py uploads files; RealityScan is not involved
STAGE_WORKFLOWS: dict[str, tuple[str, ...]] = {
    "extract": (),
    "georeference": (),
    "preprocess": (),
    "batch": (),
    "align": ("AlignZone.bat",),
    "merge": ("MergeZoneComponents.bat",),
    "model": ("GenerateModel.bat", "SaveProjectCopy.bat"),
    "export": ("ExportDeliverables.bat",),
    "publish": (),
}

# Every stage driver starts its own instance through run_batch_script, so
# the check is made as the gate will make it for a boot. Whether
# startRealityScan.bat ends up REUSING an instance that is already up is
# not knowable at plan time; the launcher's own gate settles that.
PREFLIGHT_MODE = "boot"

# Set - or cleared - by merge_zones.py itself before every launch of
# MergeZoneComponents.bat, with the params it generates for that attempt.
# A value inherited from the shell is therefore never what the workflow
# reads, and merge_zones.preflight takes it out of its own gate for that
# reason. Left in here, a stale path from a hand-run of the .bat would
# block a plan over a file the run never opens.
DRIVER_SET_ENV = ("RS_MERGE_FLIGHT_LOG_PARAMS",)

# Stage -> Metadata params files its DRIVER reads and gates, on top of what
# the rows of its workflow scripts name. merge_zones.py generates each
# attempt's flight-log params from one of these two templates - the frame
# of the zone logs picks which - and hands the copy to
# MergeZoneComponents.bat in RS_MERGE_FLIGHT_LOG_PARAMS (dropped above), so
# the .bat's row names neither and merge_zones.preflight gates both. The
# plan checked no params file at all for the merge stage: with a template
# gone, `wildscan.plan --validate` passed a run that merge_zones.py then
# refused in its first second (review 2026-10-02).
STAGE_PARAMS: dict[str, tuple[str, ...]] = {
    "merge": ("FlightLogParams.xml", "FlightLogParamsLocal.xml"),
}


def stage_workflows(enabled) -> dict[str, tuple[str, ...]]:
    """{stage: its workflow scripts} for the ENABLED stages that launch
    RealityScan, in pipeline order.

    A disabled stage contributes nothing - a broken export preset must not
    stop a run that only aligns - and a stage that never runs RealityScan
    is left out, so an empty result means there is nothing to check.
    """
    out: dict[str, tuple[str, ...]] = {}
    for key in ALL_STAGES:
        if key not in enabled:
            continue
        if key not in STAGE_WORKFLOWS:
            raise ValueError(
                f"stage {key!r} has no row in STAGE_WORKFLOWS "
                "(wildscan/session.py), so nothing says which workflow "
                "scripts the preflight must check for it. Add the row - "
                "() if the stage never runs RealityScan - before "
                "planning it.")
        if STAGE_WORKFLOWS[key]:
            out[key] = tuple(STAGE_WORKFLOWS[key])
    return out


def stage_params(enabled) -> tuple[str, ...]:
    """The STAGE_PARAMS files of the ENABLED stages that launch
    RealityScan, as paths in rs_preflight's Metadata directory, pipeline
    order, each once."""
    out: list[str] = []
    for key in stage_workflows(enabled):
        for name in STAGE_PARAMS.get(key, ()):
            path = os.path.join(rs_preflight.METADATA_DIR, name)
            if path not in out:
                out.append(path)
    return tuple(out)


def _ascii(text: str) -> str:
    """Finding messages quote paths; the cp1252 console crashes on
    anything that is not ASCII (CONTRIBUTING.md, Environment)."""
    return text.encode("ascii", "backslashreplace").decode("ascii")


@dataclass
class PreflightResult:
    """What modules.rs_preflight.check() established for ONE stage
    selection - the form both the headless plan and the TUI show.

    `findings` are rs_preflight's own rows (tier, severity, subject, code,
    message), not a re-reading of them: BLOCK stops the run, FIXABLE is
    repaired by the launchers' gate before the stage starts and is NOT a
    block, WARN is said out loud, OK is counted.
    """
    stages: dict = field(default_factory=dict)     # stage -> workflows
    params: tuple = ()         # the drivers' own params files (STAGE_PARAMS)
    findings: list = field(default_factory=list)
    checked: bool = False      # check() ran and answered
    bypassed: bool = False     # RS_PREFLIGHT=off: nothing was verified
    absent: bool = False       # no RealityScan.exe on this machine
    mode: str = PREFLIGHT_MODE
    policy: str | None = None
    exe: str | None = None
    build: str | None = None

    @property
    def workflows(self) -> tuple[str, ...]:
        """The union the check was scoped to, pipeline order, each once."""
        out: list[str] = []
        for names in self.stages.values():
            out += [name for name in names if name not in out]
        return tuple(out)

    def of(self, *severities: str) -> list[dict]:
        return [f for f in self.findings if f["severity"] in severities]

    @property
    def blocks(self) -> list[dict]:
        """The findings that stop the run."""
        return self.of(rs_preflight.BLOCK)

    @property
    def blocked(self) -> bool:
        return bool(self.blocks)

    def counts(self) -> dict[str, int]:
        return {severity: len(self.of(severity))
                for severity in rs_preflight.SEVERITIES}

    @property
    def command(self) -> str | None:
        """The command that prints the full report for this selection (OK
        lines included); None when there is nothing to check."""
        if not self.workflows:
            return None
        return ("python -m modules.rs_preflight --check"
                + "".join(f" --workflow {name}" for name in self.workflows)
                + "".join(f' --params "{path}"' for path in self.params))

    def summary(self) -> str:
        if not self.workflows:
            return "not needed - no enabled stage runs RealityScan"
        counts = self.counts()
        if self.bypassed:
            verdict = "BYPASSED"
        elif self.blocked:
            verdict = "REALITYSCAN ABSENT" if self.absent else "BLOCKED"
        else:
            verdict = "OK"
        tally = ", ".join(f"{counts[severity]} {severity}" for severity in (
            rs_preflight.BLOCK, rs_preflight.FIXABLE, rs_preflight.WARN,
            rs_preflight.OK))
        return (f"{verdict} ({tally}) for " + ", ".join(self.workflows))

    @staticmethod
    def line(finding: dict) -> str:
        """One finding on one ASCII line, as the gate logs it."""
        return _ascii(f"[{finding['severity']}] {finding['tier']} "
                      f"{finding['subject']}: {finding['message']}")

    def lines(self) -> list[tuple[str, str]]:
        """(severity, line) for everything that is not OK - what stops the
        run first, then what the gate repairs, then the warnings."""
        return [(finding["severity"], self.line(finding))
                for severity in (rs_preflight.BLOCK, rs_preflight.FIXABLE,
                                 rs_preflight.WARN)
                for finding in self.of(severity)]

    def as_dict(self) -> dict:
        return {
            "checked": self.checked,
            "bypassed": self.bypassed,
            "blocked": self.blocked,
            "absent": self.absent,
            "stages": {stage: list(names)
                       for stage, names in self.stages.items()},
            "workflows": list(self.workflows),
            "params": list(self.params),
            "mode": self.mode,
            "policy": self.policy,
            "exe": self.exe,
            "build": self.build,
            "counts": self.counts(),
            "summary": self.summary(),
            "command": self.command,
            "findings": [dict(f) for f in self.findings],
        }


def run_preflight(enabled, child_envs=(), *, check=None,
                  environ=None) -> PreflightResult:
    """rs_preflight.check() over the UNION of the enabled stages'
    workflows. Read-only: check() never repairs, never writes a report.

    The launchers gate - and repair - every execution for real; this is
    the same verdict, taken before the first command starts, so a run that
    is going to be refused at stage three is refused at the plan instead
    of four hours in.

    child_envs   the env overlay of each RealityScan command of the plan
                 (StageCommand.env; the charter's pins in plan mode). The
                 check reads the params overrides, RS_EXECUTABLE and the
                 repair policy from what the CHILD will see: this
                 process's environment with those overlays applied,
                 less the variables a driver sets itself (DRIVER_SET_ENV).
    check        rs_preflight.check, injectable so a test never reads the
                 real registry, install or Metadata.

    Never raises for the state of the machine. No RealityScan install is a
    BLOCK finding (check() reports it), and a check that refuses to run -
    an RS_PREFLIGHT_REPAIR value that is not a policy - is one too: the
    launchers would refuse every stage for the same reason, and a
    verdict that could not be reached must not read as a clean one.
    RS_PREFLIGHT=off is the gate's one bypass; the children inherit it,
    so nothing here would be enforced and nothing is checked - said as a
    finding, the way the gate says it with a banner.
    """
    result = PreflightResult(stages=stage_workflows(enabled),
                             params=stage_params(enabled))
    if not result.workflows:
        return result
    env = dict(os.environ if environ is None else environ)
    for overlay in child_envs:
        env.update(overlay)
    for name in DRIVER_SET_ENV:
        env.pop(name, None)

    def note(severity: str, subject: str, code: str, message: str) -> None:
        result.findings.append({
            "tier": rs_preflight.TIER_GATE, "severity": severity,
            "subject": subject, "code": code, "message": message})

    bypass = rs_preflight.BYPASS_ENV
    # The gate's own definition of "bypassed", not a second spelling of
    # it: a plan that read the switch differently from the launchers
    # would promise a check that never runs, or the reverse.
    if rs_preflight.bypassed(env):
        result.bypassed = True
        note(rs_preflight.WARN, bypass, "bypassed",
             f"{bypass}=off: the launchers' preflight gate is bypassed for "
             "every stage of this run, so NOTHING was verified - not the "
             "RealityScan install, not the params files, not the install "
             f"xml formats, not the app settings. Unset {bypass} to "
             "restore it.")
        return result
    try:
        # params None when no driver adds any. Passed params take the rows'
        # argument-dependent files (AlignZone.bat's flight-log templates)
        # out of scope, as for a launcher that knows its choice; the merge
        # templates ARE those files, which
        # testing/test_wildscan_preflight.py holds.
        report = (check or rs_preflight.check)(
            list(result.workflows), list(result.params) or None,
            mode=PREFLIGHT_MODE, env=env)
    except rs_preflight.PreflightError as exc:
        note(rs_preflight.BLOCK, "rs_preflight.check", "check-refused",
             f"{exc} The check could not be made, so nothing was verified; "
             "the launchers refuse every stage for the same reason until "
             "it is corrected.")
        return result
    result.checked = True
    result.absent = bool(report.absent)
    result.policy = report.policy
    result.exe = report.exe
    result.build = report.build
    result.findings = [f.as_dict() for f in report.findings]
    return result


def workspace_flight_log(ws: Workspace) -> Path | None:
    """The workspace's zone-tagged flight log, or None for a local-frame
    campaign (no zone tag anywhere).

    The merge output is searched first: the exported components were built
    against the merge's union log. The rule lives in the export driver
    (export_deliverables.workspace_flight_log), which reads it again at
    launch; one definition, so the plan and the export cannot disagree.
    """
    from modules import export_deliverables  # noqa: PLC0415
    return export_deliverables.workspace_flight_log(ws.root)


def workspace_input_crs(ws: Workspace) -> str | None:
    """``'EPSG:32654'`` for the workspace's imagery, or None.

    No longer what places an asset - that comes from each mesh's `.rsInfo`
    sidecar - but still the quickest way to state a workspace's zone.
    """
    from modules.flight_logs import crs_for_flight_log  # noqa: PLC0415
    log = workspace_flight_log(ws)
    return crs_for_flight_log(str(log)) if log else None


# The export driver's frame flags (modules/export_deliverables.py). Every one
# of them is replaced as a set by with_export_frame.
EXPORT_FRAME_FLAGS = {"--crs": 1, "--flight-log": 1, "--local-frame": 0,
                      "--frame-from-workspace": 1}


def export_frame_args(ws: Workspace) -> list[str]:
    """The frame of the export stage as the workspace says it NOW:
    ``--crs <epsg> --flight-log <log>`` from its zone-tagged flight log,
    or ``--local-frame`` when it has none - NEVER neither.

    The export driver refuses a georeferenced export with no coordinate
    system (2026-10-02: NA167 H2075 went out in the local frame under a
    valid label, NA165 H2060 labelled 55N for a 2S dive), so a command
    with neither flag is a stage that fails at launch. No tagged log is how
    this planner has always told a local-frame campaign
    (workspace_flight_log), and the flag says so on the gate screen
    instead of leaving it to whatever RS_PROJECT_CRS a shell holds. The
    rule is the driver's own (export_deliverables.workspace_frame_args).
    """
    from modules import export_deliverables  # noqa: PLC0415
    return export_deliverables.workspace_frame_args(ws.root)


def planned_export_frame(ws: Workspace, enabled
                         ) -> tuple[list[str], dict[str, str]]:
    """(frame flags, env overlay) of the export stage in a plan.

    The frame is read now only when no enabled stage runs before the
    export: then nothing in this plan can change it. Otherwise a stage
    before it - georeference, merge - may write the zone-tagged flight log
    after the plan is made, and a frame frozen now is --local-frame for a
    dive that is georeferenced by the time it exports. The TUI re-read the
    frame at launch (with_export_frame); the headless plan - the agent
    lane's executable JSON - did not, and baked --local-frame and
    RS_ALLOW_UNPINNED_CRS=1 into a georeferenced dive's export, which went
    out local, verified as local, exit 0 (review 2026-10-02). So the plan
    hands the driver the workspace (--frame-from-workspace) and the driver
    reads the frame itself at launch, for every consumer.

    The overlay is what the plan's preflight scopes the export profiles by
    (export_frame_env): the georeferenced ones when the dive is
    georeferenced now or a georeference stage will make it so, else the
    local ones. The driver sets the variable itself at launch whatever the
    overlay says.
    """
    now = export_frame_args(ws)
    first = ALL_STAGES.index("export")
    earlier = [key for key in ALL_STAGES[:first] if key in enabled]
    if not earlier:
        return now, export_frame_env(now)
    georeferenced = "--crs" in now or "georeference" in enabled
    return (["--frame-from-workspace", str(ws.root)],
            {"RS_ALLOW_UNPINNED_CRS": "0" if georeferenced else "1"})


def export_frame_env(frame_args: list[str]) -> dict[str, str]:
    """RS_ALLOW_UNPINNED_CRS as the export driver will set it for these
    flags ("1" local, "0" georeferenced), for the plan's preflight
    (run_preflight reads the child overlays): rs_preflight picks the
    profiles it checks for ExportDeliverables.bat by that variable, as
    the script picks the presets it exports with. The driver sets or
    clears it itself (export_deliverables.apply_frame) whatever this
    says, so a value in the operator's shell cannot decide either."""
    return {"RS_ALLOW_UNPINNED_CRS":
            "1" if "--local-frame" in frame_args else "0"}


def with_export_frame(argv: list[str], ws: Workspace) -> list[str]:
    """``argv`` of the export stage with its frame flags re-resolved from
    ``ws`` - for a launcher that re-reads the workspace just before the
    stage starts, as it does for --project and --names.

    The plan is built before any stage runs, and a run that georeferences
    or merges writes its zone-tagged flight log AFTER that: the frame read
    at plan time would be --local-frame for a dive that is georeferenced
    by the time it exports.
    """
    out: list[str] = []
    skip = 0
    for arg in argv:
        if skip:
            skip -= 1
            continue
        if arg in EXPORT_FRAME_FLAGS:
            skip = EXPORT_FRAME_FLAGS[arg]
            continue
        out.append(arg)
    return out + export_frame_args(ws)


def write_camera_records(session: Session) -> Path | None:
    """Persist the portal's per-camera answers beside the results.

    The wizard asks for a new camera's official name, lens, LEVER ARM and
    TILT as REQUIRED answers and then drops every cam_* key when building
    main.py's argv - by design (they are records, not pipeline arguments;
    the runtime truth is modules/cameras.json + MOUNTS). Collecting a
    required answer and leaving it only in rs_settings.json meant the
    measurement the operator just took was effectively lost
    (audit 2026-08-07). Writing them into the workspace keeps them with
    the dive they describe and gives the maintainer the exact text to port
    into cameras.json / MOUNTS.

    Returns the file path, or None when there were no camera answers.
    """
    records = {k: v for k, v in session.answers.items()
               if k.startswith("cam_") and str(v).strip()}
    if not records or not session.results_root:
        return None
    import json  # noqa: PLC0415
    root = Path(session.results_root)
    root.mkdir(parents=True, exist_ok=True)
    path = root / "camera_records.json"
    payload = {
        "_comment": [
            "Camera identities the WildScan operator supplied for filename",
            "prefixes the registry did not recognise. These are RECORDS,",
            "not runtime settings: the pipeline's camera truth is",
            "modules/cameras.json (optics/calibration groups) and",
            "modules/georeference/georeference_images.py MOUNTS (lever arm,",
            "tilt, pitch accuracy). Until a prefix is added there, its",
            "images get NO pitch prior at all - deliberately, so no run",
            "invents a mount that was never measured.",
        ],
        "expedition": session.expedition,
        "dive": session.dive,
        "cameras": records,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
    return path


def prepare_results_root(session: Session) -> list[str]:
    """Create the root (only the root - modules own their subfolders) and
    return the layout description for the operator."""
    root = Path(session.results_root)
    root.mkdir(parents=True, exist_ok=True)
    return [f"{name:28s} {desc}" for name, desc in RESULTS_LAYOUT]


def export_names_file(session: Session) -> None:
    """Author exports/components.names from the merge report (BOM-free)."""
    ws = session.workspace()
    merge = ws.latest_merge()
    if not merge:
        return
    from .workspace import _load_json, _records  # noqa: PLC0415
    rep = _load_json(merge / "merge_report.json")
    names = [c.get("key", "").split("/")[-1]
             for rec in _records(rep, "clusters")
             for c in _records(rec, "final_components")]
    names = [n for n in names if n]
    # `if names:` is deliberate but has a sharp edge the caller must cover:
    # when the CURRENT report yields nothing this returns without touching
    # an existing components.names, so a stale list survives. The export
    # stage re-resolves both --project and --names at launch time
    # (wildscan/app.py _refresh_export_command) for exactly that reason.
    if names:
        ws.exports.mkdir(parents=True, exist_ok=True)
        with open(ws.exports / "components.names", "w",
                  encoding="utf-8", newline="\r\n") as fh:
            fh.write("\n".join(names) + "\n")
