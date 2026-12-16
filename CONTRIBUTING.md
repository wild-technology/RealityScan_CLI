# Contributing to RealityScan_CLI

ROV underwater photogrammetry pipeline driving **RealityScan 2.2** (Epic
Games; the product formerly named RealityCapture) via its CLI. Runs on
Windows with a multi-GPU CUDA setup.

Continuation of `wild-technology/RC_Main` (July 2026 overhaul, full
history preserved — `git log` reaches all the way back). RC_Main is frozen;
new work happens here.

`docs/log/HANDOFF.md` holds the current state — what is running, ranked loose ends,
exact next commands. Read it before changing anything. This file holds the
hard rules, invariants and routing; `docs/ARCHITECTURE.md` is the module
map, and `docs/AGENT_OPERATIONS.md` holds the working practices and the
contract for driving a run. **Do not read the findings log cover to cover**
(`docs/log/FINDINGS.md` and its frozen predecessor
`docs/log/FINDINGS-2026-Q3.md` run to thousands of lines) — grep them;
`docs/` and `docs/history/` are cited sources too.

## Repository layout (documents)

- `docs/log/` — the two living logs: `docs/log/HANDOFF.md` (current state) and
  `docs/log/FINDINGS.md` (established facts, entries from 2026-10-01 on), plus
  `FINDINGS-2026-Q3.md`, the frozen entries before that date.
- `docs/rs-reference/` — the RealityScan documentation of record.
- Repository root — `README.md` (what the pipeline does and how to run
  it), this file, `LICENSE`, and `pyproject.toml` (the lint configuration).
- `docs/` — living design and operations documents (`ARCHITECTURE.md`,
  `CONVENTIONS.md`, `AGENT_OPERATIONS.md`, `FLIGHTLOG_ARCHITECTURE.md`,
  `WORKFLOW_WALKTHROUGH.md`, `RUN_CHARTER.template.md`, and the two working
  queues `PRODUCT_READINESS.md` and `VERIFICATION_BACKLOG.md`);
  `docs/README.md` indexes them.
- `docs/history/` — dated, one-off and frozen documents: reviews, audits,
  run records, the historical test matrices and session notes, the frozen
  NA167 numbered log (`TESTING_FINDINGS.md`), its raw `results/`, and the
  handoff sections dated 2026-09-03 and earlier (`HANDOFF-archive.md`).
  Read for provenance, not for current behavior.
- `testing/` — the test suite only (`conftest.py`, `test_*.py`).

## Repository layout (code)

- Repository root — the pipeline drivers only: `main.py`, `grow_zone.py`,
  `merge_zones.py`, `run_models.py`, `run_decimate.py`, `finish_model.py`,
  `publish_batch.py`, `publish_cesium.py`, `publish_nira.py`; plus the
  RealityScan format files `flightlogs.xml` and `calibration.xml`,
  `requirements.txt` and `pyproject.toml`.
- `modules/` — domain logic and the `python -m modules.<name>` entry points;
  `modules/realityscan_interface/` (with `RS_CLI/`) is the only place
  RealityScan is executed.
- `module_base/` — the framework (`RSModule`, `Parameter`, `SettingsStore`).
- `wildscan/` — the interactive TUI and its headless planner.
- `tools/` — standalone utilities that are not pipeline drivers: data prep
  (`geoall.py`, `poses2flightlog.py`, `decimator.py`, `timestamp_rename.py`,
  `organize_by_date.py`), the metric-scale report (`scale_oracle.py`) and
  the export-frame probe driver (`probe_export_frames.py`). Run them as
  `py -3.13 tools/<name>.py`; `decimator.py` is interactive only (no
  `--help`, it prompts for its inputs).
- `archive/` — retired code kept as citation targets; never wired back in.
  `archive/README.md` indexes it and describes `colmap/`;
  `campaign_drivers/` and `legacy_scripts/` each have their own README.

## Test baseline

Before touching anything: `python -m pytest testing -q` with the
interpreter that has every requirement — 3003 passed, 1 skipped (offline:
geoid grid), roughly 3-7 minutes. An interpreter without `textual` skips
`testing/test_wildscan.py` whole at import (43 tests) and reports 2960
passed, 2 skipped — that is the same green tree, not a broken one
(`textual` is the only optional package whose absence moves the count).
Any other result on a clean checkout means the tree is broken: stop and
report it — anything built on a broken tree is suspect.

## Before you stop

`docs/log/HANDOFF.md` outlives the session and is what the next person reads first.
Before you stop: findings flushed to `docs/log/FINDINGS.md`; running processes
documented with resume commands; work committed or explicitly stashed with
reasons; `docs/log/HANDOFF.md` refreshed with done / running / ranked loose ends /
artifact locations / exact next commands.

## Environment

- Windows 11, native. **No WSL** — cmd, `.bat`, PowerShell, VBS are the
  substrate. `.bat` and `.vbs` must be CRLF (`.gitattributes` pins it);
  LF breaks cmd's byte-offset label search nondeterministically.
- Python is `py -3.13` where the launcher exists; a box without it (the
  NA165/NA168 machine has Microsoft Store 3.13 and no launcher) uses plain
  `python`.
- Lint standard: `ruff` (pyflakes rules `F` plus syntax errors `E9`),
  configured in `pyproject.toml`; `archive/` is excluded. It is not in
  `requirements.txt` - install it with `py -3.13 -m pip install ruff`, then
  run `py -3.13 -m ruff check --no-cache .` from the repository root; it
  must report no findings. An intentional exception carries a targeted
  `# noqa: Fxxx` with a short reason. If ruff cannot be installed, record
  that the lint did not run.
- ASCII-only console output; the cp1252 console crashes on non-ASCII. Set
  `PYTHONIOENCODING=utf-8` when parsing UTF-8 sources.
- Data lives on large local/NAS volumes with user-specific paths. Never
  hardcode them — prompt through `SettingsStore`.

## RealityScan reference

**`docs/rs-reference/`** is the RealityScan documentation of record. Consult it
before writing any new RealityScan workflow; start at its `README.md` — the
routing index (any RealityScan question reaches one of its documents in one
hop) and the "facts that silently destroy a run" table, the highest-value
page in the repo. Check a CLI behaviour against `docs/rs-reference/` before
relying on it. The few facts worth knowing without a lookup are in
`docs/AGENT_OPERATIONS.md`, "RealityScan facts to know without a lookup".

## Code conventions

`docs/CONVENTIONS.md` holds the working conventions for the workflow
scripts (`RS_CLI/`), the execution layer and its drivers, and the test
suite - the sticky errors file, one command per `-delegateTo`, the
preflight gate every script and launcher passes through, how a script is
retired, and how tests stay out of the checkout and away from RealityScan.
Read the matching section before changing code in one of those areas.

## Findings log

`docs/log/FINDINGS.md` is the running log of every discovered fact — CLI
behaviors, merge semantics, rig data, process conventions — each with HOW it
was discovered. Append whenever a fact is established; keep entries short
and dated. Entries dated before 2026-10-01 are frozen in
`docs/log/FINDINGS-2026-Q3.md`; a citation such as "FINDINGS 2026-08-08"
resolves by date to whichever of the two holds it. It is the raw log; the
distilled counterpart is `docs/rs-reference/`, and deep rationale lives in
`docs/` and `docs/history/`.

## Naming

Everything in this repo says **RealityScan** (`RS`), never RealityCapture.
Exceptions that must NOT be renamed: RealityScan API identifiers that happen to
be current product strings (e.g. `reader="RealityScan.Import.CSVFlightLog"` in
`flightlogs.xml`, feature-detector ids in `Metadata/AlignmentParams.xml`);
legacy file extensions `.rcalign`/`.rcproj`, still accepted when reading old
outputs (new saves use `.rsproj`).

## Architecture

Module-by-module map: **`docs/ARCHITECTURE.md`** — grep it when you touch a
subsystem (`main.py`, the post-align drivers and `modules/` domain logic sit on
`module_base/`: `RSModule`, `Parameter`, `SettingsStore`). Two invariants to
know before the first change: **`modules/realityscan_interface/`** is the ONLY
place RealityScan is executed — `realityscan_cli.py` (`RealityScanCLI`) owns
executable discovery, per-instance locks, marker-file hygiene, progress tailing
and verified shutdown, and every `RS_CLI/Scripts/*.bat` workflow runs through
the shared `:run` subroutine; **`wildscan/session.py`** is a PURE PLANNER
(`build_commands`) whose three consumers are the TUI, `wildscan/runner.py` and
`wildscan/plan.py` — add a fourth consumer rather than a second planner.

### Machine-readable entry points (fixed schemas — prefer them over greps)

- `python -m modules.verify --workspace <ws> --json` — the census/verify
  **oracle** as JSON from disk; exit 0 ok / 1 incomplete / 2 blocked / 3 absent.
- `python -m modules.run_charter --init|--validate <charter>` — the run contract
  as DATA, plus the `--check`/`--path` and `--instance` guards.
- `python -m wildscan.plan --charter <charter> --validate` — the run plan,
  headless, proven against `main.py`'s own parser before anyone runs it; a
  preflight BLOCK in the enabled stages also fails `--validate`.
- `python -m modules.rs_preflight --check [--json]` - what RealityScan will
  actually read (install, first launch, install-xml formats, params files
  against the owner's GUI universes, app pins, reconstruction params), as a
  report; never writes. `--fix` repairs, `--gate` is what every launcher runs.
  Exit 0 ok / 2 blocked / 3 RealityScan absent / 4 usage. `RS_PREFLIGHT=off`
  is the owner's only bypass - only the owner sets it.
- `python -m modules.export_oracle <dir> --preset <xml> --crs <epsg>
  [--flight-log <txt>] [--json]` - proves an export is what its preset asked
  for and sits where its CRS says (frame, rotation, scale, parts, layers,
  type 2 offset, other-hemisphere diagnosis). Exit 0 / 2 blocked / 4 usage.
- `python -m modules.hemisphere_relabel DIR --from epsg:32753 --to
  epsg:32653 --reason TEXT --flight-log TXT [--dry-run] [--json]` /
  `DIR --undo` - the ONLY sanctioned edit of an export's georeferencing
  labels (owner remedy (A) for NA167, FINDINGS 2026-10-03), never by hand,
  never unasked; the flight log is required (only the nav catches a wrong
  zone); recorded in `DIR/hemisphere_relabel.json` for a byte-identical
  undo, which also clears the tool's leftover temp files. Exit 0 done or
  already / 2 refused / 4 usage / 1 a rollback that did not finish (run
  `--undo`). The export driver's `--relabel-to EPSG --flight-log TXT
  --relabel-reason TEXT` runs it on every format folder.

## Driving a run against a dataset

MANDATORY whenever the owner says "run this against that dataset".
`docs/AGENT_OPERATIONS.md` is the contract (every mandate in full, each
traced to an incident) and wins on conflict; this section is one-line
pointers.

1. **No writes before the charter** — ask, never infer; charter as DATA (`modules.run_charter`, `RS_RUN_CHARTER`). Mandate 1.
2. **Source data is read-only, forever** — align only from trees the driver created, or with consent. Mandate 2; hard rule 0.
3. **Protected paths are never touched; deliverables never overwritten** — collisions are stop-and-ask. Mandate 3.
4. **Driver working files live in ONE place** (`<results_root>/_agent/`) — checked by `python -m modules.run_charter --check`. Mandate 4.
5. **Own instance, own processes** — never kill/quit/delegate-to anything the driver did not start. Mandate 5.
6. **Long runs are scheduler-owned** (schtasks + CRLF launcher), budget declared and monitors live first. Mandate 6.
7. **Frames and fingerprints** — honor FRAME_WARNING and align_inputs.json; never mix frames. Mandate 7.
8. **Every science argument explicit; owner gates are stops** — plan with `wildscan.plan --validate`. Mandate 8.
9. **Destructive ops need per-instance user approval.** Mandate 9.

## Hard rules

0. **NO XMP SIDECARS. The input image tree is READ-ONLY to this
   pipeline.** Owner directive 2026-08-16: "Sidecars are forbidden in the
   workflow — they keep messing things up." The reason is structural, not
   stylistic: an `.xmp` beside an image is READ BY RealityScan on import,
   so anything left there silently becomes a PRIOR for the next run (7,694
   inherited sidecars once confounded a distortion A/B; 6,024 were
   re-created on H2080 in a tree that had just been certified clean).
   Priors travel IN via the flight log — position, orientation, their
   accuracies, and `FocalLength` (a documented CSV flight-log variable,
   along with PrincipalU/V, Skew, AspectRatio and the distortion
   coefficients) — plus `-setPriorCalibrationGroup` / `-setPriorLensGroup`
   in-session. Identity travels OUT via `-exportRegistration` into the
   OUTPUT tree. Anything a stage produces goes to the output tree; if a
   new writer needs to put a file next to an image, the design is wrong.
   NOTE (merge 2026-09-03): main's `AlignZone` identity default still
   harvests `-exportXMP` sidecars in-session (and `realityscan_interface.py`
   repairs calibration XMPs on every exit path); the non-destructive
   `-exportRegistration` CSV path is kept behind `RS_LEGACY_XMP_IDENTITY=0`,
   the VOYIS sidecar writer stays env-gated off (`RS_VOYIS_CALIB_SIDECARS`),
   and `prior_groups.py` groups run on every align — which mechanism
   RealityScan honours is open decision D1, FINDINGS `[RECON] 2026-09-03 -
   prior-groups claim: main and remove-xmp-sidecars disagree`.
1. Never add a second way to launch/monitor RealityScan — extend
   `RealityScanCLI` and the `:run` pattern instead.
2. Never infer completion from process names (`tasklist`); the pre-2.x code
   did that with `RealityCapture.exe` and silently broke at the rename.
3. No overall timeouts on RealityScan operations — 10+ hour runs are
   normal. Startup and shutdown are the only bounds; the authoritative
   values are the constants in `realityscan_cli.py`
   (`SHUTDOWN_VERIFY_TIMEOUT_SECONDS`, `STATUS_CALL_TIMEOUT_SECONDS`),
   not a number quoted in prose.
4. Clear `progress.txt` / `errors.txt` / `results.log` only through
   `RealityScanCLI` (it does this pre-run); they are the source of truth
   while a run is live.
5. Data lives on large local/NAS volumes with user-specific paths — never
   hardcode them. Use `SettingsStore` prompts with the previous value as
   default.
6. `tools/geoall.py` is the canonical georeferencing implementation; port
   improvements from it into `modules/georeference/` rather than letting
   the two diverge further.
7. Import components (`-importComponent`) ONLY from their original export
   location — a relocated `.rsalign` hangs the instance forever in a
   `#timeout` state.
8. Never pass delimited data as `.bat` arguments: cmd splits unquoted
   `;` `,` `=` and Python's subprocess only quotes on whitespace. Lists
   cross the boundary as files (`.complist`/`.imagelist`); settings as
   `key:value` (converted inside the workflow).
9. `docs/rs-reference/` is the RealityScan documentation of record —
   consult it before writing any new workflow. The historical test matrices
   (`docs/history/MERGE_TEST_PLAN.md`,
   `docs/history/ALIGN_MERGE_HARDENING_PLAN.md`,
   `docs/history/PRIORS_DISTORTION_TEST_PLAN.md`) track design assumptions not
   settled by documentation; cells graduate into `docs/log/FINDINGS.md` with
   results. `docs/history/NA167_SESSION_NOTES.md` is a **frozen** raw log kept
   as the citation target for `NA167 B*`/`#*` references — read it for
   provenance, not for current behavior.

## History notes

An earlier, richer iteration (delegation client, GUI, tests, docs) was
reverted by the `main_v2` merge — it survives only in git history around
commit `4bc8549`. Its race-condition lessons are baked into the current
execution layer; consult it before re-deriving old solutions.
