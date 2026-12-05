# Segment 22K — A CI lane per package

**Opened:** 2026-12-04 · **Theme:** a change to one package runs that package's tests and what depends on it, not every test in the repository · **Related:** `guide/archive/segment_22A_ci_lanes.md` (the lanes), `tools/ci_lanes.py`, `CONTRIBUTING.md` ("When to wait for CI")

## Opportunity

22A split CI into `prose` and `full`, and Residential segment 1A added `residential`. Every other code change runs `full`: the whole suite, about 11,000 tests, plus the three Postgres shards. A one-line template fix in `utilityapps/` (the send-time rows, 2026-12-04) waited 17 minutes on the local gate and the same again in CI, for a change that 27 tests and the host's cover.

The author's ruling (2026-12-04): **a dedicated lane for each major group**: Cordware (the host), RRW, Residential and Apply Desk, plus Utilities.

## Decision

**Lanes by the package a change touches, each running that package's tests and its dependents'.** `tools/ci_lanes.py` keeps its single entry point and fail-toward-running rules, and gains a lane per package:

| Lane | When every non-prose path is under | Runs |
|---|---|---|
| `prose` | (none: prose only) | unchanged (22A) |
| `residential` | `residentialapps/` | unchanged (1A) |
| `applydesk` | `applydesk/` | `applydesk/tests`, `cordware/tests`, the RRW tests that import `applydesk`, the prose lane's tests, lint, type check; Postgres for `applydesk/tests` and its migration round-trip |
| `utilities` | `utilityapps/` | `utilityapps/tests`, `cordware/tests`, the RRW tests that import `utilityapps`, the prose lane's tests, lint, type check; Postgres for `utilityapps/tests` and its migration round-trip |
| `rrw` | `app/`, `alembic/`, `tests/` | today's `test` shards, less `packages`, plus `cordware/tests`; all three Postgres shards |
| `full` | `cordware/` (the host), `pyproject.toml`, `tools/`, `.github/`, or paths in two or more packages | everything, as today |

**Cordware's lane is `full`.** Every package mounts on the host and 82 test files import it, so a host change can break any of them. The lane is still named, so the `changes` summary says *why* everything ran.

**The dependents are derived, not listed.** Like the prose readers (22A Semantics), a test file that imports a package belongs to that package's lane, and a unit test fails if a dependent is missed.

**The local gate follows the lane.** `CLAUDE.md` "Where work runs" changes from "the full suite gates the push" to "the change's lane gates the push", which `python3 tools/ci_lanes.py --tests` prints from `git diff --name-only origin/main...HEAD`. A push to `main` stays `full` in CI, so Cordware's importer still gates on complete runs.

**Rejected: a union of lanes for a change spanning two packages.** It would be correct, but two packages in one PR are rare and usually mean shared code moved. `full` is simpler and fails safe.

**Rejected: an `rrw` lane that skips the packages' tests.** RRW's handoff and linked-session tests import `applydesk` and `utilityapps`, but nothing in the packages imports `app`. RRW's lane therefore needs `cordware/tests` but not the packages' own tests.

## Semantics

- **Fail toward running**, as 22A: an unknown path, an empty diff, an error, or any event but `pull_request` gives `full`.
- **Prose beside one package** keeps that package's lane: prose adds no lane.
- **A new test file that imports a package** joins its lane through the derivation, with no edit to `ci_lanes.py`.
- **Each package's own database runs on Postgres in its lane.** Apply Desk's (`applydesk/alembic`) and Utilities' (`utilityapps/alembic`, segment U4) each get their own chain round-trip, as `ci-postgres.yml` does today, plus that package's tests on Postgres. RRW's three shards and chain are skipped. Residential keeps 1A's lane.

## Judgment calls — decided

- `ruff` and `pyright` run whole-tree in every code lane: they take about 2 minutes, and a narrower type check could miss a broken import across packages.
- One `--tests` flag that prints the lane's targets for the given paths, rather than a flag per lane (22A's `--prose-tests` and `--residential-tests` stay as aliases).

## Blast radius (measured)

Taken 2026-12-04 at `ca90663`.

| What | Count | Command |
|---|---|---|
| Test files by root | `tests/` 665 (unit 169, integration 408, browser 67, db 21); `applydesk/tests` 102; `utilityapps/tests` 20; `residentialapps/tests` 27; `cordware/tests` 11 | `git ls-files '<root>/**/*.py' \| cut -d/ -f1-2 \| sort \| uniq -c` |
| RRW tests importing a package | `applydesk` 1, `utilityapps` 9 | `grep -rlE "^\s*(from\|import) <pkg>\b" tests \| wc -l` |
| Package code importing `app` | 0 | `grep -rlE "^\s*(from\|import) app\b" applydesk utilityapps residentialapps` |
| Test files importing `cordware` | 82 | `grep -rlE "^\s*(from\|import) cordware\b" tests applydesk/tests utilityapps/tests residentialapps/tests \| wc -l` |
| Workflows changed | 2 (`ci.yml`, `ci-postgres.yml`) | `grep -ln "ci_lanes" .github/workflows/*` |

## PR ladder

1. **This plan** (prose).
2. **The classifier.** `tools/ci_lanes.py`: the `applydesk`, `utilities` and `rrw` lanes; the derived dependents; `--tests`. `tests/unit/test_ci_lanes.py`: each lane, the cross-package `full`, and the derivation. No workflow change.
3. **Wire the workflows.** Lane jobs in `ci.yml` and `ci-postgres.yml`, following the existing `residential` job's pattern. `actionlint` before the push. Measure one PR per lane in `Status`.
4. **The local gate and close.** `CLAUDE.md` and `AGENTS.md` "Where work runs", `CONTRIBUTING.md`, `tools/README.md`; then the close.

## Definition of done

- A `utilityapps/`-only PR runs the `utilities` lane, with `test` and `postgres` skipped; the same holds for `applydesk` and `rrw`. Each is measured in `Status`.
- A `cordware/` PR, a PR spanning two packages, and every push to `main` run `full`.
- `tests/unit/test_ci_lanes.py` fails when a test file importing a package is missing from that package's lane.
- `CLAUDE.md` "Where work runs" names the lane as the local gate.
- `## Doc impact` section present and current
- `python3 tools/close_check.py 22K` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- None open. *(Answered 2026-12-04, author: Utilities has its own Postgres database and chain since U4, so its lane runs Postgres.)*

## Out of scope

- Speeding up the suites themselves (`pytest --durations` profiling is a separate question).
- Branch protection or required checks: deliberately absent (`CONTRIBUTING.md`).

## Doc impact

- `CLAUDE.md` — "Where work runs": the lane gates the push; `--tests` prints it.
- `AGENTS.md` — twin of `CLAUDE.md`.
- `CONTRIBUTING.md` — "When to wait for CI": the package lanes.
- `tools/README.md` — the `ci_lanes.py` row names the new lanes and `--tests`.
- `docs/database.md` — which lanes run the Postgres job.
- `guide/todo_master.md` — the 22K queue entry, deleted at close.
