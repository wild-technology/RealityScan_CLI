# Documentation index

What each document under `docs/` is for. The hard rules and the repository
layout are in `../CONTRIBUTING.md`; how to run the pipeline is in
`../README.md`.

## Living documents (current)

| Document | What it holds |
|---|---|
| `ARCHITECTURE.md` | Module-by-module map of the code; grep it when you touch a subsystem. |
| `CONVENTIONS.md` | Working conventions for the workflow scripts (`RS_CLI/`), the execution layer and its drivers, and the test suite. |
| `AGENT_OPERATIONS.md` | The contract for driving a run unattended (the nine mandates, each traced to an incident), working practices for any session, and the RealityScan facts to know without a lookup. |
| `RUN_CHARTER.template.md` | Prose companion of the run charter: the intake questions and the sign-off line. |
| `WORKFLOW_WALKTHROUGH.md` | End-to-end walkthrough of a run. |
| `FLIGHTLOG_ARCHITECTURE.md` | How priors travel into RealityScan through the flight log, and the investigation behind it. |
| `PRODUCT_READINESS.md` | Working queue: must-fix items before the pipeline is a product. |
| `VERIFICATION_BACKLOG.md` | Working queue: claims that still need proof; update STATUS in place. |

## `log/` - the running logs

| Document | What it holds |
|---|---|
| `log/HANDOFF.md` | Current state, what is running, ranked loose ends, exact next commands. Read first. |
| `log/FINDINGS.md` | Every established fact from 2026-10-01 on, dated, with how it was found. Append; grep, do not read cover to cover. |
| `log/FINDINGS-2026-Q3.md` | The findings entries dated before 2026-10-01 (frozen). |

## `rs-reference/` - the RealityScan documentation of record

Start at `rs-reference/README.md`: it routes any RealityScan question to one
of its documents and holds the "facts that silently destroy a run" table.

## `history/` - dated and frozen records

Read for provenance, not for current behavior; each record is superseded by
the living documents above and the code.

| Record | What it was |
|---|---|
| `HANDOFF-archive.md` | Handoff sections dated 2026-09-03 and earlier. |
| `TESTING_FINDINGS.md`, `NA167_SESSION_NOTES.md` | The frozen NA167 numbered log (#1-31) and the NA167 session notes (`NA167 B*` citations). |
| `MERGE_TEST_PLAN.md`, `ALIGN_MERGE_HARDENING_PLAN.md`, `PRIORS_DISTORTION_TEST_PLAN.md`, `EULER_PIN_TEST_PLAN.md`, `TEST_PLAN.md` | Historical test matrices; settled cells graduated into the findings log. |
| `MERGE_STRATEGY_REPORT.md`, `MERGE_REWORK_RECOMMENDATIONS.md`, `merge-growth-strategy-2026-07.md` | The July 2026 merge-strategy study and the rework it led to (now `merge_zones.py` / `grow_zone.py`). |
| `settings-evaluation-2026-07.md` | July 2026 evaluation of the alignment and reconstruction settings. |
| `code-review-2026-07.md` | What the first-machine validation changed in the CLI layer, and why. |
| `COLMAP_CROSSOVER.md`, `COLMAP_FINDINGS_UNIFIED.md` | COLMAP comparison work (the COLMAP scripts are in `../archive/colmap/`). |
| `FRESH_RUN_2026-07-24.md`, `GOAL_VERIFICATION_SESSION.md` | Run and goal-verification records. |
| `UX_AUDIT_2026-10-06.md`, `DIFF_REVIEW_2026-10-07.md` | The operator-UX audit and the October diff review. |
| `results/` | Raw result files cited by the records above. |
