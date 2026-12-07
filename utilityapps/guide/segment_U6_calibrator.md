# Segment U6 — Utilities: Calibrator

**Opened:** 2026-12-07 · **Theme:** calibrate one cohort's marks from an uploaded file, live, with hand tweaks and an export; a proof of the calibration engine for the planned Marks Registry · **Related:** `utilityapps/docs/handoff_calibration_utility_v0.1.md` (the brief, rulings D1–D13), `utilityapps/docs/calibration_reference.py.txt` (the engine of record), `utilityapps/docs/handoff_utilities_access_v0.1.md` (the grant work, separate), `utilityapps/spec/utilities.md`

## Opportunity

The HSH1000 assessment workbooks calibrate marks with Excel formulas on a
DASHBOARD sheet (engine 4.1.2, private `philoyhc/hsh1000-automate`). The
larger application planned to replace them needs that engine in Python,
with unequal weights, which the workbook never had. The brief records the
method the author adopted on 6 December 2026 (D13) and a reference that
passes its own checks: on 7,200 synthetic students with equal weights it
agrees with a port of 4.1.2 bar one, the known lower-bound flaw. Nothing
yet runs it behind a screen a tutor would recognise, and no result has
been compared with Excel itself.

## Decision

**A Utilities tool, the Calibrator, at `/utilities/calibrator/`** (author,
2026-12-07: the name), package `utilityapps/calibrator/`, following the
brief's D1–D13 as settled:

- **A pure engine module** (`engine.py`), ported from the reference, with
  no web, file or database code, so the larger application takes it over
  unchanged. Recalculation stays under 50 ms at 1,200 rows (sorted
  positions, one target per distinct overall; brief §5.5).
- **File reading and export in their own module** (`fileio.py`): row 1
  weights, row 2 headers, data from row 3; whole marks 0–100 or blank;
  `.csv` and `.xlsx` (D3, D4, D8; brief §4).
- **Nothing stored** (brief §7): the loaded page carries the data and
  sends it with each recalculation and export, as the Email Address
  Checker carries a file between steps. `no-store`, no IDs or marks in
  logs, writes behind Utilities' custom write header with JSON bodies.
- **Live recalculation on the server** (D5, D6): the page posts after a
  200 ms pause, ignores a late response, keeps the last good result on a
  failure.
- **The DASHBOARD's panel** (D9–D12): settings grid with Current, Target
  and New; smoothing box and slider in step; a smoothed inline-SVG chart
  with no library; diagnostics.
- **Access:** grantable like any tool (D2), through
  `require_tool("calibrator")` (segment U8 landed first: the registry
  entry exists, grantable).

**Rejected:**
- **A JavaScript engine for instant feedback:** two implementations to
  keep in agreement, and the point is to prove the Python one (D5).
- **Keeping the upload on the server between requests:** the tool would
  hold student marks, which the author ruled out for the proof of concept.
- **A grid or chart library:** Utilities has no build step, and a plain
  table and a small SVG script suffice (brief §6.4, §9).

## Semantics

The brief is the contract until the spec is written: file shape and
refusals §4.1, export §4.2, engine terms and rules §5.2–§5.4, tweaks §5.6,
screen §6, live recalculation §6.5. They move to
`utilityapps/spec/calibrator.md` at close. Boundaries the build must test
are the brief's §10 list. Two the brief leaves open are Q3 and Q4 below.

## Judgment calls — decided

- **The reference is kept verbatim as `calibration_reference.py.txt`**
  (2026-12-07): as `.py` it fails `ruff` (29) and `pyright` strict (281),
  and it is the author's statement of record, not code to restyle. It
  still runs: `python3 -I utilityapps/docs/calibration_reference.py.txt`.
- **The handoffs keep a `_v0.1` suffix**, as Utilities' other handovers
  do, so the path gate reads them as dated (they name files in other
  repositories and the unsent mock-up).

## Blast radius (measured)

Taken 2026-12-07 at `e0d60f36a`.

| What | Count | Command |
|---|---|---|
| Routers Utilities includes | 7 | `grep -c include_router utilityapps/main.py` |
| Tools on the index | 1 | `grep -c href utilityapps/templates/utilities/index.html` |
| `require_super_admin` uses in Utilities | 11 | `grep -rn require_super_admin utilityapps --include=*.py \| wc -l` |
| Width rules on Utilities' `main` | 1 (40 rem) | `grep -n "main {" utilityapps/templates/utilities/base.html` |
| Excel library in the manifests | 0 | `grep -n openpyxl pyproject.toml requirements.txt \| wc -l` |
| Test files in `utilityapps/tests/` | 20 | `ls utilityapps/tests/*.py \| wc -l` |

New: one subpackage (engine, file I/O, routes, a template), its tests, a
spec. Touched: `utilityapps/main.py`, the index template, Utilities' base
template (a wide variant), `utilityapps/spec/utilities.md`,
`utilityapps/README.md`; with Q1, `pyproject.toml`, `requirements.txt`
and the root `README.md`.

## Status

**Resumed 2026-12-07** after U7 and U8 (author's order). The author
answered Q1–Q3 and Q6; Q4 takes the proposal.

- **Rung 2, the engine** (`utilityapps/calibrator/engine.py`): ports the
  reference's `targets` and `weighted`. The tests run the reference file
  itself as the oracle, and the port gives the same whole marks and
  residuals on 60 random cohorts (unequal weights, blanks, zeros, kept
  marks, every smoothing). One change of method, not of result: the
  common shift is solved exactly on its piecewise-linear corners rather
  than by 60 bisection steps, landing where the bisection does (1,200 rows
  in about 45 ms here, from about 110 ms).
- **Rung 3, the files** (`fileio.py`), with rulings Codex's reads and the
  cumulative read prompted: the cap is the Checker's 1 MiB (brief §4.1);
  an earlier export is known by its signature (unweighted `Overall`,
  `Overall-N` last) and its `<H>-N` columns weighted as `<H>` are carried,
  so it reloads under the twelve-column cap; an .xlsx with students past
  the row limit is refused, not trimmed; a formula with no saved value is
  refused, not read as a blank; IDs and carried text keep their spaces;
  a CSV cell is guarded with `'` against formulas and unguarded on reading,
  an .xlsx writes text as text, so both round-trip exactly. Carried
  numbers and dates come back as text (same visible value).
- **Rung 3b, the read's engine findings**: the last-fraction step searched
  every subset of a student's free columns, about 4 s at 1,200 rows and
  12 columns. It now keeps each set of columns' subsets by total, sorted,
  and weighs only those near the gap; the choice is the reference's, shown
  against it to 12 columns. 1,200 rows: about 28 ms at 4 columns, 80 ms
  at 12. A NaN or infinite SD or weight is refused. The speed test is
  relative (a wall-clock bound failed under CI load on #4424): twice the
  reference's speed at 4 columns, and 12 under 8 × 4.

## PR ladder

1. **Plan and brief** (this PR): the two handoffs and the reference in
   `utilityapps/docs/`, this plan. Prose only.
2. **The engine:** `utilityapps/calibrator/engine.py` and its tests — the
   reference's `self_check` ported (the four weighted students; equal-weight
   agreement with the 4.1.2 port, one permitted difference) and the brief's
   property list; the 1,200-row timing. No routes.
3. **File reading and export:** `fileio.py`, both formats if Q1 allows,
   the refusals and caps, a round trip, the Calibration sheet. No routes.
4. **Scaffold:** the route, the index card, the wide page, every card as
   a static placeholder with real copy (empty state and loaded state).
   Inert controls. The author checks the shape in a browser.
5. **Load and live panel:** `load`, `calculate`, the table, settings,
   chart and diagnostics wired; access tests.
6. **Tweaks, export and samples:** tweak, second look, rank flag, reset,
   both exports, the sample files; the browser test. **Last build rung:
   the cumulative `diff-reviewer` read** from rung 2's base.
7. **Close:** `utilityapps/spec/calibrator.md`, the Pages table, the README.

## Definition of done

- `pytest utilityapps/tests` covers engine, file, export, access and
  browser as rungs 2–6 name, on synthetic data only.
- A 1,200-row recalculation measures under 50 ms in the engine test.
  (Rung 3b: measured, not asserted — 28 ms at 4 columns, 80 ms at 12; the
  test is relative, see `Status`.)
- Excel agreement: asserted against the author's 4.1.2 workbook results,
  or the spec says plainly it is unproven.
- `## Doc impact` section present and current
- `python3 tools/close_check.py U6` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

All the author's, before rung 2 unless noted.

- ~~**Q1. openpyxl**~~ — added (author, 2026-12-07).
- ~~**Q2. Defaults**~~ — 75, 8, 50, 95, 50, 0.50 (author).
- ~~**Q3. Unweighted columns**~~ — carried through to the export (author).
- ~~**Q4. A tweak that reverses a rank**~~ — flagged, not blocked (the
  proposal, taken 2026-12-07).
- ~~**Q5. Name and path**~~ — Calibrator, `/utilities/calibrator/`
  (author, 2026-12-07).
- ~~**Q6. The tweak box**~~ — type straight into the cell (author).
- **The mock-up** (`calibration_mockup.html`) did not travel with the
  brief: the screen follows brief §6 until it does. Author, before rung 4.
- **Excel results** for a few equal-weight cases from the 4.1.2 workbook.
  Before close.

## Out of scope

The brief's §9: storage, history, several cohorts, tutors, rosters,
sign-off, penalties, a grid library, any change to the workbooks. The
grant page and the full index (`handoff_utilities_access_v0.1.md`): its
own segment. Cordware's import rules for the new subpackage: a rules
version bump in Cordware, at the author's word.

## Doc impact

- `utilityapps/spec/calibrator.md` — new: the tool's contract (file, engine, screen, access).
- `utilityapps/spec/utilities.md` — the Pages table row and the index card.
- `utilityapps/README.md` — the tool and its paths.
