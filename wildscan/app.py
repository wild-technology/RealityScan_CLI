"""WildScan - the Wild Technology user interaction portal.

RC_Main's flow, kept faithfully, as screens:

    SessionScreen    expedition / dive / data location / results root,
                     with live raw-data detection and the results layout
    StagePickScreen  the RC_Main checkbox - stages in order, resume-aware
                     pre-selection (done stages start unticked)
    WizardScreen     ONE question at a time, in module order, each
                     parameter's own description as the prompt
    SummaryScreen    the parameter printout, then Run
    RunScreen        the RealityScan preflight for the enabled stages, then
                     sequential stage commands with live log + progress and
                     a press-enter gate between stages (unless Continue
                     Automatically)
    StatusScreen     the pipeline census + final-components browser

The portal never touches data handling: chained modules run in one main.py
invocation (their in-process hand-off IS the pipeline), post stages run the
canonical drivers, and every answer round-trips through rs_settings.json so
the last run becomes the next run's defaults.
"""
from __future__ import annotations

import sys
import textwrap
from datetime import datetime
from pathlib import Path

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import (Button, DataTable, Footer, Input, Label,
                             ProgressBar, RichLog, SelectionList, Static,
                             Switch)
from textual.widgets.selection_list import Selection

from modules import rs_preflight

from . import APP_NAME, ORG, TAGLINE, __version__
from .branding import (CSS, MIST, OK, SAND, STATUS_COLOR, STATUS_GLYPH, TEAL,
                       WARN, WORDMARK)
from .runner import REPO, CommandRunner, LogLine, ProgressUpdate, RunFinished
from .session import (ALL_STAGES, Session, build_commands, build_questions,
                      default_enabled, default_session, export_frame_env,
                      export_names_file, prepare_results_root, run_preflight,
                      save_last_run, scan_raw_data, with_export_frame,
                      write_camera_records)
from .workspace import STAGE_TITLES, Workspace

# The run log does not wrap (stage output is tabular), and a preflight
# finding is one long sentence that ends with what to do next - the part
# that would scroll off the right edge. Folded by hand, because lines
# written in on_mount are rendered later, at whatever width the log then
# has.
PREFLIGHT_WRAP = 100
PREFLIGHT_STYLE = {rs_preflight.BLOCK: "bold red",
                   rs_preflight.FIXABLE: TEAL,
                   rs_preflight.WARN: WARN}

# What a stage's exit code means when it is one of the gate's own. main.py
# and the stage drivers leave with these when the preflight refuses - at
# their start, or hours later at a launch - and with 1 when a stage RAN and
# failed. "Stage failed" for both sent an operator looking through hours of
# output for a failure when nothing had been started.
PREFLIGHT_REFUSALS = {
    rs_preflight.EXIT_BLOCKED: "the RealityScan preflight blocked it",
    rs_preflight.EXIT_ABSENT: "RealityScan was not found",
    rs_preflight.EXIT_USAGE: "the RealityScan preflight was asked wrongly",
}

# The guided flow (UX audit 2026-10-06, section c). WildScan asks for the
# plan first and checks the machine when Run is pressed, so the screens
# show Step 2 before Step 1; the numbers are the operator's checklist.
STEPS = ("Preflight", "Plan", "Run", "Verify", "Export", "Publish")
STEP_TITLES = {
    1: "Preflight: can RealityScan run here?",
    2: "Plan: what are we processing?",
    3: "Run: the stages, one after another",
    4: "Verify: what is on disk now",
    5: "Export: the deliverables",
    6: "Publish: Cesium ion / Nira",
}

# The words the Stop confirmation shows (owner wording, 2026-10-06).
# terminate() ends only the Python driver (runner.py): a RealityScan
# instance it started carries on with its current command.
STOP_QUESTION = ("Stop the run? RealityScan keeps working on its current "
                 "command until it finishes; nothing is saved by stopping. "
                 "y/N")
STOP_NOTE = ("RealityScan keeps working on its current command until it "
             "finishes; nothing is saved by stopping.\n"
             "Before starting another run, check in Task Manager that "
             "RealityScan.exe has finished.")


def step_header(number: int) -> str:
    return f"Step {number} of {len(STEPS)} - {STEP_TITLES[number]}"


def stage_step(stage: str) -> int:
    """Which guided step a run-plan stage is: export and publish have
    their own steps, everything else is Step 3 - Run."""
    if stage.startswith("Export"):
        return 5
    if stage.startswith("Publish"):
        return 6
    return 3


def next_hint(text: str) -> Text:
    """The one-line 'What happens next' at the bottom of every screen."""
    return Text(f"What happens next: {text}", style=MIST)


def repo_command(module_args: str) -> str:
    """A command the operator can paste into a Windows terminal as
    printed: from the repository folder, with the interpreter that runs
    WildScan (audit #27 - "python -m ..." alone ran nowhere)."""
    return f'cd /d "{REPO}" && "{sys.executable}" -m {module_args}'


def full_report_command(command: str) -> str:
    """PreflightResult.command ("python -m modules.rs_preflight ...")
    made runnable as printed."""
    return repo_command(command.split(" -m ", 1)[1])


def status_text(status: str, text: str) -> Text:
    colour = STATUS_COLOR.get(status, MIST)
    return Text(f"{STATUS_GLYPH.get(status, '?')} {text}", style=colour)


class SessionScreen(Screen):
    """Question order exactly as the pipeline has always asked: who and
    where, before anything else."""

    BINDINGS = [Binding("q", "quit", "Quit")]

    def compose(self) -> ComposeResult:
        yield Static(WORDMARK, id="wordmark")
        yield Static(f"{ORG} - {TAGLINE} - v{__version__}", id="tagline")
        with VerticalScroll(classes="panel"):
            yield Label(step_header(2), classes="panel-title")
            yield Static("Name the dive, say where its raw data is, and "
                         "where results should go.")
            yield Label("Expedition (e.g. NA156)")
            yield Input(id="s-expedition")
            yield Label("Dive (e.g. H2024)")
            yield Input(id="s-dive")
            yield Static(Text("Raw data: fill ONE of the next four boxes - "
                              "whichever you have.", style=SAND))
            yield Label("Raw data - Cruise Dive Folder (video + navigation, "
                        "as delivered)")
            yield Input(id="s-cruise")
            yield Label("Raw data - Raw Images (folder of still photos)")
            yield Input(id="s-rawimages")
            yield Label("Raw data - Video (one survey video file)")
            yield Input(id="s-video")
            yield Label("Raw data - Processed Data (navigation tables "
                        "already made by ROVDataConcat, no zones yet)")
            yield Input(id="s-processed")
            yield Label("Results root (required; created if missing - the "
                        "pipeline builds its folders inside)")
            yield Input(id="s-results")
            yield Static("", id="s-detect")
            yield Button("Continue", id="s-continue", variant="primary")
        yield Static(next_hint(
            "press Continue to choose which stages to run. Nothing runs "
            "yet."), id="next-hint")
        yield Footer()

    def on_mount(self) -> None:
        app: WildScanApp = self.app  # type: ignore[assignment]
        s = app.session
        self.query_one("#s-expedition", Input).value = s.expedition
        self.query_one("#s-dive", Input).value = s.dive
        self.query_one("#s-cruise", Input).value = s.cruise_folder
        self.query_one("#s-rawimages", Input).value = s.raw_images_dir
        self.query_one("#s-video", Input).value = s.video_path
        self.query_one("#s-processed", Input).value = s.processed_data
        self.query_one("#s-results", Input).value = s.results_root
        self._refresh_detection()

    def _pull(self) -> None:
        app: WildScanApp = self.app  # type: ignore[assignment]
        s = app.session
        s.expedition = self.query_one("#s-expedition", Input).value.strip()
        s.dive = self.query_one("#s-dive", Input).value.strip()
        s.cruise_folder = self.query_one("#s-cruise", Input).value.strip()
        s.raw_images_dir = self.query_one("#s-rawimages", Input).value.strip()
        s.video_path = self.query_one("#s-video", Input).value.strip()
        s.processed_data = self.query_one("#s-processed", Input).value.strip()
        s.results_root = self.query_one("#s-results", Input).value.strip()

    def _refresh_detection(self) -> None:
        from .session import scan_cameras, scan_processed_data
        app: WildScanApp = self.app  # type: ignore[assignment]
        self._pull()
        s = app.session
        text = Text()
        if s.cruise_folder:
            app.scan = scan_raw_data(s.cruise_folder)
            text.append("Cruise folder:\n", style=SAND)
            for line in app.scan.summary_lines():
                text.append("  - ", style=TEAL)
                text.append(line + "\n")
        if s.raw_images_dir:
            cams = scan_cameras(s.raw_images_dir)
            text.append("Raw images - camera identification:\n", style=SAND)
            for line in cams.summary_lines() or ["no imagery found there"]:
                style = WARN if line.startswith("UNRECOGNISED") else TEAL
                text.append("  - ", style=style)
                text.append(line + "\n")
        if s.processed_data:
            processed = scan_processed_data(s.processed_data)
            text.append("Processed data:\n", style=SAND)
            if processed["datatables"]:
                text.append("  - ", style=TEAL)
                text.append(f"navigation table (ROVDataConcat output): "
                            f"{processed['datatables'][0].name}\n")
            if processed["utm_logs"]:
                text.append("  - ", style=TEAL)
                text.append(f"georeferenced flight log: "
                            f"{processed['utm_logs'][0].name}\n")
            if not (processed["datatables"] or processed["utm_logs"]):
                text.append("  - ", style=WARN)
                text.append("no navigation tables found there - check the "
                            "folder\n")
        if s.results_root:
            text.append("\nResults structure (pipeline-created):\n",
                        style=SAND)
            for name, desc in (
                    ("raw_images/", "imagery"),
                    ("batched_images_by_zone/", "zones"),
                    ("aligned_components/", "components"),
                    ("merged/ - exports/", "deliverables"),
                    ("RC_projects/", "dated project copies")):
                text.append(f"  {name:32s}", style=MIST)
                text.append(desc + "\n", style=MIST)
        self.query_one("#s-detect", Static).update(text)

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id in ("s-cruise", "s-rawimages", "s-processed",
                              "s-video"):
            self._refresh_detection()
        elif event.input.id in ("s-expedition", "s-dive"):
            app: WildScanApp = self.app  # type: ignore[assignment]
            self._pull()
            results = self.query_one("#s-results", Input)
            if app.session.label and not results.value.strip():
                results.value = app.session.suggested_results_root(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id != "s-continue":
            return
        app: WildScanApp = self.app  # type: ignore[assignment]
        self._pull()
        s = app.session
        if not s.results_root:
            self.query_one("#s-detect", Static).update(
                Text("Results root is empty.\nType the folder where "
                     "results should go, then press Continue.", style=WARN))
            return
        prepare_results_root(s)
        s.enabled = default_enabled(s.workspace())
        app.push_screen(StagePickScreen())


class StagePickScreen(Screen):
    """RC_Main's checkbox, verbatim in spirit: arrow keys to move, space to
    select, enter to confirm."""

    BINDINGS = [
        Binding("escape", "back", "Back"),
        Binding("enter", "confirm", "Confirm", priority=True),
    ]

    def compose(self) -> ComposeResult:
        with Vertical(classes="panel"):
            yield Label(step_header(2), classes="panel-title")
            yield Label("Select stages to run (arrow keys to move, space to "
                        "tick, Enter to confirm)")
            yield SelectionList(id="stage-pick")
            yield Static("", id="pick-note")
        yield Static(next_hint(
            "press Enter to answer the questions for the ticked stages. "
            "Nothing runs yet; Esc goes back."), id="next-hint")
        yield Footer()

    def on_mount(self) -> None:
        app: WildScanApp = self.app  # type: ignore[assignment]
        ws = app.session.workspace()
        statuses = ws.detect()
        picker = self.query_one("#stage-pick", SelectionList)
        for key in ALL_STAGES:
            st = statuses.get(key)
            note = f" - {st.summary}" if st and st.summary else ""
            picker.add_option(Selection(
                f"{STAGE_TITLES.get(key, key)}{note}", key,
                key in app.session.enabled))
        done = [STAGE_TITLES[k] for k in ALL_STAGES
                if statuses.get(k) and statuses[k].status == "done"]
        if done:
            self.query_one("#pick-note", Static).update(
                Text("Already done, so left unticked: " + ", ".join(done),
                     style=MIST))

    def action_back(self) -> None:
        self.app.pop_screen()

    def action_confirm(self) -> None:
        app: WildScanApp = self.app  # type: ignore[assignment]
        picker = self.query_one("#stage-pick", SelectionList)
        app.session.enabled = [k for k in ALL_STAGES
                               if k in picker.selected]
        if not app.session.enabled:
            self.query_one("#pick-note", Static).update(
                Text("No stage is ticked.\nPress Space on at least one "
                     "stage, then Enter.", style=WARN))
            return
        app.questions = build_questions(app.session, app.scan)
        if app.questions:
            app.push_screen(WizardScreen())
        else:
            app.push_screen(SummaryScreen())


class WizardScreen(Screen):
    """One question at a time - the parameter's own description, prefilled
    from detection, then the last run, then the module default."""

    BINDINGS = [Binding("escape", "back", "Back")]

    def __init__(self) -> None:
        super().__init__()
        self.index = 0

    def compose(self) -> ComposeResult:
        with Vertical(classes="panel"):
            yield Label(step_header(2), classes="panel-title")
            yield Label("", id="w-progress", classes="panel-title")
            yield Static("", id="w-stage")
            yield Label("", id="w-prompt")
            yield Input(id="w-answer")
            yield Static("", id="w-problem")
            with Horizontal():
                yield Button("Back", id="w-back")
                yield Button("Next", id="w-next", variant="primary")
        yield Static(next_hint(
            "press Enter for the next question, Esc to go back. Nothing "
            "runs until you press Run on the summary."), id="next-hint")
        yield Footer()

    def on_mount(self) -> None:
        self._show()

    def _question(self):
        app: WildScanApp = self.app  # type: ignore[assignment]
        return app.questions[self.index]

    def _show(self) -> None:
        app: WildScanApp = self.app  # type: ignore[assignment]
        q = self._question()
        total = len(app.questions)
        self.query_one("#w-progress", Label).update(
            f"Question {self.index + 1} of {total}")
        self.query_one("#w-stage", Static).update(
            Text(STAGE_TITLES.get(q.stage,
                                  "Camera identification"
                                  if q.stage == "cameras" else q.stage),
                 style=TEAL))
        self.query_one("#w-prompt", Label).update(
            q.prompt + (" (required)" if q.required else ""))
        answer = self.query_one("#w-answer", Input)
        answer.value = app.session.answers.get(q.arg, q.default)
        self.query_one("#w-problem", Static).update("")
        answer.focus()

    def _commit_and(self, delta: int) -> None:
        app: WildScanApp = self.app  # type: ignore[assignment]
        q = self._question()
        value = self.query_one("#w-answer", Input).value
        if delta > 0:
            problem = q.validate(value)
            if problem:
                self.query_one("#w-problem", Static).update(
                    Text(f"Not accepted: {problem}\nCorrect it, then press "
                         "Enter.", style=WARN))
                return
        app.session.answers[q.arg] = value.strip()
        self.index += delta
        if self.index < 0:
            self.app.pop_screen()
        elif self.index >= len(app.questions):
            app.push_screen(SummaryScreen())
        else:
            self._show()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "w-answer":
            self._commit_and(+1)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "w-next":
            self._commit_and(+1)
        elif event.button.id == "w-back":
            self._commit_and(-1)

    def action_back(self) -> None:
        self._commit_and(-1)


class SummaryScreen(Screen):
    """RC_Main printed 'Parameters:' before running - same, plus the gate
    style choice, then Run."""

    BINDINGS = [Binding("escape", "back", "Back")]

    def compose(self) -> ComposeResult:
        with VerticalScroll(classes="panel"):
            yield Label(step_header(2), classes="panel-title")
            yield Label("Check the plan below")
            yield Static("", id="sum-params")
            with Horizontal(id="sum-auto-row"):
                yield Switch(id="sum-auto")
                yield Label("Run all stages without stopping between them "
                            "(off: you press Enter before each stage)")
            yield Button("Run", id="sum-run", variant="primary")
        yield Static(next_hint(
            "press Run. WildScan first checks that RealityScan can run here "
            "(Step 1), then starts the stages in order. Esc goes back."),
            id="next-hint")
        yield Footer()

    def on_mount(self) -> None:
        app: WildScanApp = self.app  # type: ignore[assignment]
        s = app.session
        text = Text()
        text.append(f"  expedition_dive: {s.label or '(unset)'}\n")
        text.append(f"  cruise folder:   {s.cruise_folder or '(unset)'}\n")
        text.append(f"  raw images:      {s.raw_images_dir or '(unset)'}\n")
        text.append(f"  video:           {s.video_path or '(unset)'}\n")
        text.append(f"  processed data:  {s.processed_data or '(unset)'}\n")
        text.append(f"  results root:    {s.results_root}\n")
        text.append(f"  stages:          "
                    f"{', '.join(STAGE_TITLES.get(k, k) for k in s.enabled)}\n\n")
        for q in app.questions:
            text.append(f"  {q.arg:24s} {s.answers.get(q.arg, '')}\n",
                        style=MIST)
        self.query_one("#sum-params", Static).update(text)
        self.query_one("#sum-auto", Switch).value = bool(
            s.continue_automatically)

    def action_back(self) -> None:
        self.app.pop_screen()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id != "sum-run":
            return
        app: WildScanApp = self.app  # type: ignore[assignment]
        app.session.continue_automatically = self.query_one(
            "#sum-auto", Switch).value
        save_last_run(app.session)     # the next session's defaults
        app.push_screen(RunScreen())


class RunScreen(Screen):
    """The RealityScan preflight, then the stages in sequence; between
    stages, a gate - RC_Main's 'Press enter to continue...' - unless
    Continue Automatically.

    A stage that fails, is refused or cannot be started stops at a
    failure gate with three explicit choices: R re-runs the SAME stage,
    S skips to the next one (whose input may then be missing), X ends
    the run. Every outcome is kept, so the end of the run says how many
    stages failed or never ran - green only when every stage succeeded.
    """

    BINDINGS = [
        Binding("enter", "gate", "Continue", priority=True),
        Binding("r", "retry", "Retry stage"),
        Binding("s", "skip", "Skip stage"),
        Binding("x", "stop", "Stop"),
        Binding("y", "confirm_stop", "Yes, stop", show=False),
        Binding("n", "cancel_stop", "No", show=False),
        Binding("escape", "leave", "Status"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.runner = CommandRunner(self)
        self.commands = []
        self.current = -1
        self.waiting_gate = False
        # True while a preflight BLOCK is what keeps the first stage from
        # starting; enter then means "check again", never "continue".
        self.preflight_blocked = False
        # index -> "ok" / "failed" / "refused" / "stopped"; a stage with
        # no entry never ran. A retried stage's entry is overwritten.
        self.outcomes: dict[int, str] = {}
        self.failure_gate = False      # R / S / X are the choices now
        self.launch_failed = False     # ... and Enter means "Try again"
        self.confirming_stop = False   # the y/N question is on screen
        self.stop_requested = False    # y was pressed; driver terminated
        self.finished = False
        self.log_path: Path | None = None

    def compose(self) -> ComposeResult:
        with Vertical(classes="panel"):
            yield Label("", id="r-step", classes="panel-title")
            yield Label("", id="r-title", classes="panel-title")
            yield Static("", id="r-gate")
            with Horizontal():
                yield Button("Continue", id="r-continue", variant="primary",
                             disabled=True)
                yield Button("Retry stage", id="r-retry", disabled=True)
                yield Button("Skip stage", id="r-skip", disabled=True)
                yield Button("Stop", id="r-stop", variant="warning",
                             disabled=True)
                yield ProgressBar(id="r-progress", total=100, show_eta=False)
                yield Static("", id="r-eta")
        yield RichLog(id="r-log", max_lines=3000, wrap=False)
        yield Static("", id="next-hint")
        yield Footer()

    def on_mount(self) -> None:
        app: WildScanApp = self.app  # type: ignore[assignment]
        self._open_log_file(app.session.results_root)
        if "export" in app.session.enabled:
            export_names_file(app.session)
        write_camera_records(app.session)
        self.commands = build_commands(app.session)
        self._begin()

    # ------------------------------------------------------------ the log
    def _open_log_file(self, results_root: str) -> None:
        """Everything the run log shows is also written to
        <results root>/logs/wildscan_run_<time>.txt, so a message can name
        a file to open (the on-screen log is gone once WildScan closes)."""
        try:
            folder = Path(results_root) / "logs"
            folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.log_path = folder / f"wildscan_run_{stamp}.txt"
            self.log_path.write_text("", encoding="utf-8")
        except OSError:
            self.log_path = None

    def _write(self, line) -> None:
        self.query_one("#r-log", RichLog).write(line)
        if self.log_path is None:
            return
        plain = line.plain if isinstance(line, Text) else str(line)
        try:
            with self.log_path.open("a", encoding="utf-8",
                                    errors="replace") as fh:
                fh.write(plain + "\n")
        except OSError:
            self.log_path = None

    def _log_ref(self) -> str:
        return (f"  {self.log_path}" if self.log_path else
                "  (could not be saved to disk - use the log above)")

    # ------------------------------------------------------- the controls
    def _controls(self, *, proceed: str | None = None, retry: bool = False,
                  skip: bool = False, stop: bool = False) -> None:
        button = self.query_one("#r-continue", Button)
        if proceed is not None:
            button.label = proceed
        button.disabled = proceed is None
        self.query_one("#r-retry", Button).disabled = not retry
        self.query_one("#r-skip", Button).disabled = not skip
        self.query_one("#r-stop", Button).disabled = not stop

    def _say(self, text: str, style: str = WARN) -> None:
        self.query_one("#r-gate", Static).update(Text(text, style=style))

    def _hint(self, text: str) -> None:
        self.query_one("#next-hint", Static).update(next_hint(text))

    # ---------------------------------------------------------- preflight
    def _begin(self) -> None:
        """Start the first stage - unless the preflight says the launchers
        would refuse it."""
        if self._preflight_blocks():
            return
        self._advance()

    def _preflight_blocks(self) -> bool:
        """Check what RealityScan will read for the ENABLED stages before
        the first command starts; True when the run must not start.

        The stage drivers gate - and repair - every launch themselves, so
        this changes nothing a run does. What it changes is WHEN a refusal
        arrives: a preset the export stage will be refused on is otherwise
        discovered after the align, the merge and the models have run
        (and the NA167 exports, 2026-10-01, were never refused at all:
        local coordinates, exit code 0).

        BLOCK findings stop the run HERE, each message on screen with what
        to do next. FIXABLE findings (the gate repairs them) and warnings
        are shown and the run proceeds. No RealityScan on this machine is
        a BLOCK like any other, never an exception: the portal still opens
        a workspace for inspection where RealityScan cannot run.
        """
        app: WildScanApp = self.app  # type: ignore[assignment]
        self.query_one("#r-step", Label).update(step_header(1))
        result = run_preflight(
            app.session.enabled,
            [cmd.env for cmd in self.commands if cmd.needs_realityscan])
        self.preflight_blocked = result.blocked
        self._write(Text(f"preflight: {result.summary()}",
                         style="bold red" if result.blocked else TEAL))
        for severity, line in result.lines():
            # Paths and commands stay in one piece: a remedy broken in
            # the middle of a path cannot be copied.
            for part in textwrap.wrap(line, PREFLIGHT_WRAP,
                                      subsequent_indent="    ",
                                      break_long_words=False,
                                      break_on_hyphens=False):
                self._write(Text(part, style=PREFLIGHT_STYLE[severity]))
        if not result.blocked:
            self.query_one("#r-continue", Button).label = "Continue"
            return False
        if result.command:
            self._write(Text("Full report (run in a terminal):", style=MIST))
            self._write(Text("  " + full_report_command(result.command),
                             style=MIST))
        self.query_one("#r-title", Label).update(
            "Preflight BLOCKED - no stage was started")
        self._say(
            f"BLOCKED - {len(result.blocks)} problem(s) would make "
            "RealityScan's launchers refuse this run.\n"
            "Each [BLOCK] line in the log below says what to do.\n"
            "Fix them, then press Enter to check again. Nothing was started.")
        self._controls(proceed="Check again")
        self._hint("fix each [BLOCK] line, then press Enter to check "
                   "again. The run starts by itself once nothing blocks.")
        return True

    def _refresh_export_command(self) -> None:
        """Re-resolve the Export stage's --project/--names from a FRESH
        workspace, immediately before it launches.

        Both were baked in at plan time (on_mount), before any stage ran,
        so a run that included Merge exported the PREVIOUS run's assembly
        under the new run's name: the argv carried the old
        ws.assembly_project() and export_names_file's `if names:` guard
        left a stale components.names in place (audit 2026-08-07).

        The FRAME too (--crs/--flight-log or --local-frame, and the
        RS_ALLOW_UNPINNED_CRS overlay the plan's preflight scoped by): a
        run from raw data writes its zone-tagged flight log at georeference
        or merge, after on_mount, so the plan-time frame of such a dive is
        --local-frame - a local export of a georeferenced dive, which no
        publisher accepts (plan step 6, 2026-10-02).
        """
        app: WildScanApp = self.app  # type: ignore[assignment]
        cmd = self.commands[self.current]
        if "export_deliverables.py" not in " ".join(cmd.argv):
            return
        export_names_file(app.session)
        ws = Workspace(app.session.results_root)
        project = str(ws.assembly_project() or "")
        for flag, value in (("--project", project),
                            ("--names", str(ws.exports / "components.names"))):
            if flag in cmd.argv:
                cmd.argv[cmd.argv.index(flag) + 1] = value
        cmd.argv[:] = with_export_frame(cmd.argv, ws)
        cmd.env.update(export_frame_env(cmd.argv))

    # ------------------------------------------------------------- stages
    def _advance(self) -> None:
        self.current += 1
        self.failure_gate = self.launch_failed = False
        self.waiting_gate = False
        if self.current >= len(self.commands):
            self._finish()
            return
        app: WildScanApp = self.app  # type: ignore[assignment]
        self._refresh_export_command()
        cmd = self.commands[self.current]
        self.query_one("#r-step", Label).update(
            step_header(stage_step(cmd.stage)))
        self.query_one("#r-title", Label).update(
            f"Stage {self.current + 1} of {len(self.commands)}: {cmd.stage}")
        self._write(Text(f"launching: {cmd.display}", style=TEAL))
        try:
            self.runner.start(cmd)
        except (OSError, RuntimeError) as exc:
            self._launch_failed(cmd, exc)
            return
        self._controls(stop=True)
        self.query_one("#r-gate", Static).update("")
        then = ("the next stage starts by itself"
                if app.session.continue_automatically
                and self.current + 1 < len(self.commands)
                else "you choose what happens next")
        self._hint(f"{cmd.stage} is running; when it ends, {then}. "
                   "X stops the run (you are asked first).")

    def _launch_failed(self, cmd, exc) -> None:
        """The stage never started - say why, where the log is, and offer
        Try again (audit #3: this used to be a dead end)."""
        self.outcomes[self.current] = "failed"
        self.failure_gate = self.launch_failed = True
        self._write(Text(f"Could not start {cmd.stage}: {exc}",
                         style="bold red"))
        self._say(
            f"FAILED TO START - {cmd.stage} could not be started.\n"
            f"Reason: {exc}\n"
            "Nothing was run. Check that Python and the repository folder "
            f"are reachable:\n  {REPO}\n"
            f"This run's log is saved in:\n{self._log_ref()}")
        self._controls(proceed="Try again", skip=True, stop=True)
        self.query_one("#r-stop", Button).label = "Stop run"
        self._hint("press Enter (Try again) to start this stage again, S to "
                   "skip it (later stages then lack its output), or X to "
                   "end the run.")

    def on_log_line(self, message: LogLine) -> None:
        self._write(message.line)

    def on_progress_update(self, message: ProgressUpdate) -> None:
        self.query_one("#r-progress", ProgressBar).update(
            progress=message.fraction * 100)
        minutes = max(1, round(message.eta_s / 60))
        self.query_one("#r-eta", Static).update(
            Text(f" current step: {message.fraction * 100:.0f}% - about "
                 f"{minutes} min left for this step", style=MIST))

    def on_run_finished(self, message: RunFinished) -> None:
        app: WildScanApp = self.app  # type: ignore[assignment]
        ok = message.returncode == 0
        self._write(Text(f"stage finished with exit code {message.returncode}",
                         style=OK if ok else "bold red"))
        self.query_one("#r-stop", Button).disabled = True
        self.confirming_stop = False
        cmd = self.commands[self.current]
        if self.stop_requested:
            self.stop_requested = False
            self.outcomes[self.current] = "stopped"
            self._finish(stopped=True)
            return
        if not ok:
            self._failure_gate(cmd, message.returncode)
            return
        self.outcomes[self.current] = "ok"
        if (app.session.continue_automatically
                or self.current + 1 >= len(self.commands)):
            self._advance()
        else:
            nxt = self.commands[self.current + 1].stage
            self._say(f"{cmd.stage} finished (exit code 0).\n"
                       f"Press Enter to start the next stage: {nxt}",
                       style=SAND)
            self._controls(proceed="Continue", stop=True)
            self.query_one("#r-stop", Button).label = "Stop run"
            self.waiting_gate = True
            self._hint(f"Enter starts {nxt}; X ends the run here.")

    def _failure_gate(self, cmd, code: int) -> None:
        """Retry / Skip / Stop - each saying exactly what it does."""
        refusal = PREFLIGHT_REFUSALS.get(code)
        self.outcomes[self.current] = "refused" if refusal else "failed"
        if refusal is None:
            head = (f"FAILED - {cmd.stage} ended with exit code {code}.\n"
                    "The log above shows why. Fix the cause first.")
        else:
            # 2 is also what argparse returns for a command line it
            # rejects, so the gate's reading is offered, not asserted: the
            # log above holds the report or the usage message.
            head = (f"REFUSED - nothing ran: exit code {code} means "
                    f"{refusal}.\nThe [BLOCK] lines in the log above say "
                    "what to fix (a rejected command line also exits 2).")
        self._say(
            f"{head}\n"
            f"This run's log is saved in:\n{self._log_ref()}\n"
            "R - Retry stage: run this same stage again.\n"
            "S - Skip stage: go on to the next stage; later stages then run "
            "on this stage's missing output.\n"
            "X - Stop run: end the run here.")
        self.failure_gate = True
        self._controls(retry=True, skip=True, stop=True)
        self.query_one("#r-stop", Button).label = "Stop run"
        self._hint("fix the cause, then press R to run this stage again.")

    def _finish(self, stopped: bool = False) -> None:
        """The end of the run: green only when every stage succeeded."""
        self.finished = True
        self.failure_gate = self.launch_failed = self.waiting_gate = False
        total = len(self.commands)
        failed = [self.commands[i].stage
                  for i, outcome in sorted(self.outcomes.items())
                  if outcome != "ok"]
        skipped = [cmd.stage for i, cmd in enumerate(self.commands)
                   if i not in self.outcomes]
        lines = []
        if stopped:
            lines += ["You stopped the run.", STOP_NOTE]
        if failed or skipped:
            title = (f"Finished with {len(failed)} failed / "
                     f"{len(skipped)} skipped stages")
            style = "bold red" if failed else WARN
            if failed:
                lines.append("FAILED (did not finish): " + ", ".join(failed))
            if skipped:
                lines.append("NOT RUN (skipped): " + ", ".join(skipped))
            lines.append(f"This run's log is saved in:\n{self._log_ref()}")
            lines.append("Next: press Esc to see what is on disk "
                         "(Step 4 - Verify).")
            hint = ("press Esc to check what is usable on disk, then run "
                    "the failed or skipped stages again.")
        else:
            title = f"All {total} stages finished"
            style = OK
            lines.append(f"{total} of {total} stages ended with exit code 0. "
                         "Exit codes are not proof - check the files.")
            lines.append("Next: press Esc to see what is on disk "
                         "(Step 4 - Verify).")
            hint = "press Esc for Step 4 - Verify (counted from disk)."
        self.query_one("#r-title", Label).update(Text(title, style=style))
        self._say("\n".join(lines), style=style)
        self._write(Text(f"run ended: {title}", style=style))
        self._controls()
        self._hint(hint)

    # ------------------------------------------------------------ actions
    def action_gate(self) -> None:
        if self.confirming_stop:
            self.action_cancel_stop()      # Enter = the default, N
            return
        if self.runner.running:
            return
        if self.preflight_blocked:
            # The gate of a blocked preflight is the check itself: the
            # only way past it is a fresh verdict that no longer blocks.
            self._begin()
        elif self.failure_gate and self.launch_failed:
            self.action_retry()
        elif self.waiting_gate:
            self.waiting_gate = False
            self._advance()

    def action_retry(self) -> None:
        """Run the SAME stage again (never the next one)."""
        if not self.failure_gate or self.runner.running:
            return
        self._write(Text(f"retrying: {self.commands[self.current].stage}",
                         style=SAND))
        self.current -= 1
        self._advance()

    def action_skip(self) -> None:
        if not self.failure_gate or self.runner.running:
            return
        stage = self.commands[self.current].stage
        self._write(Text(f"skipped past {stage}: later stages run without "
                         "its output", style=WARN))
        self._advance()

    def action_stop(self) -> None:
        if self.finished or self.preflight_blocked:
            return
        if self.runner.running:
            if not self.confirming_stop:
                self.confirming_stop = True
                self._say(STOP_QUESTION)
                self._hint("press Y to stop, or N (or Enter) to keep the "
                           "stage running.")
            return
        if self.failure_gate or self.waiting_gate:
            # Nothing is running: ending here loses nothing.
            self._finish(stopped=True)

    def action_confirm_stop(self) -> None:
        if not self.confirming_stop:
            return
        self.confirming_stop = False
        if not self.runner.running:
            return
        self.stop_requested = True
        self.runner.terminate()
        self._say(f"Stopping {self.commands[self.current].stage}...\n"
                   + STOP_NOTE)

    def action_cancel_stop(self) -> None:
        if not self.confirming_stop:
            return
        self.confirming_stop = False
        stage = self.commands[self.current].stage
        self._say(f"Not stopped - {stage} keeps running.", style=SAND)
        self._hint(f"{stage} is running. X stops the run (you are asked "
                   "first).")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "r-continue":
            self.action_gate()
        elif event.button.id == "r-retry":
            self.action_retry()
        elif event.button.id == "r-skip":
            self.action_skip()
        elif event.button.id == "r-stop":
            self.action_stop()

    def action_leave(self) -> None:
        if self.confirming_stop:
            self.action_cancel_stop()
            return
        if not self.runner.running:
            self.app.push_screen(StatusScreen())


SCALE_LEGEND = ("scale check: the scale test on that component - pass = "
                "within tolerance; anything else: open "
                "merged\\merge_report.json before using it; - = not measured")


class StatusScreen(Screen):
    """The census + final components - presenting results."""

    BINDINGS = [Binding("escape", "back", "Back")]

    def compose(self) -> ComposeResult:
        with Vertical(classes="panel"):
            yield Label(step_header(4), classes="panel-title")
            yield Label("Pipeline (counted from the files on disk, not from "
                        "exit codes)")
            table = DataTable(id="st-pipeline", cursor_type="row")
            table.add_columns("stage", "state", "summary")
            yield table
        with VerticalScroll(classes="panel"):
            yield Label("Final components", classes="panel-title")
            comps = DataTable(id="st-components", cursor_type="row")
            comps.add_columns("component", "cameras", "scale", "scale check",
                              "model", "exports")
            yield comps
            yield Static(Text(SCALE_LEGEND, style=MIST), id="st-legend")
        yield Static("", id="next-hint")
        yield Footer()

    def on_mount(self) -> None:
        app: WildScanApp = self.app  # type: ignore[assignment]
        ws = app.session.workspace()
        table = self.query_one("#st-pipeline", DataTable)
        for key, st in ws.detect().items():
            table.add_row(Text(st.title, style=SAND),
                          status_text(st.status, st.status), st.summary)
        comps = self.query_one("#st-components", DataTable)
        for c in ws.components():
            scale = "-" if c.scale is None else f"{c.scale:.3f}"
            comps.add_row(
                Text(c.key, style=SAND),
                f"{c.cameras:,}" if c.cameras else "-",
                scale, c.scale_status or "-",
                "done" if c.modelled else "-",
                ", ".join(c.exported) or "-")
        self.query_one("#next-hint", Static).update(next_hint(
            "a stage that is not 'done' can be run again from WildScan (it "
            "resumes). When every stage is done: Step 5 Export, then Step 6 "
            "Publish. Full check from disk, in a terminal:\n  "
            + repo_command(f'modules.verify --workspace "{ws.root}"')))

    def action_back(self) -> None:
        self.app.pop_screen()


class WildScanApp(App):
    TITLE = f"{APP_NAME} - {ORG}"
    CSS = CSS

    def __init__(self, workspace: str | None = None) -> None:
        super().__init__()
        self.session: Session = default_session()
        if workspace:
            self.session.results_root = workspace
        self.scan = scan_raw_data(self.session.cruise_folder) \
            if self.session.cruise_folder else scan_raw_data("")
        self.questions = []

    @property
    def workspace(self) -> Workspace | None:
        return (Workspace(self.session.results_root)
                if self.session.results_root else None)

    def on_mount(self) -> None:
        self.push_screen(SessionScreen())


def main() -> int:
    workspace = sys.argv[1] if len(sys.argv) > 1 else None
    WildScanApp(workspace).run()
    return 0
