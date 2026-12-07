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

**Closed 2026-12-07.** Intended versus done:

- **Ladder as planned, plus a fix rung and three author rounds.** Plan
  `#4410`; engine `#4424`; files `#4425`; **3b** `#4426` (the first
  cumulative read's engine and file findings); scaffold `#4427`; live page
  `#4428`; tweaks, export and the second read's page fixes `#4429`; then,
  from the author's localhost check, `#4430` (headers read bottom to top,
  Reset asks first, notes name their column), `#4431` ("Current", even
  columns, `Target` aligned, weights as %) and `#4432` (live slider and
  held arrows); this close.
- **Engine**: the reference's `targets` and `weighted` ported, tested
  against the reference file itself to 12 columns. Two changes of method,
  none of result: the common shift solved exactly on its corners, and the
  last-fraction step weighing only the subsets near the gap (it searched
  all of them: about 4 s at 1,200 × 12). Measured, not asserted: about
  28 ms at 1,200 × 4, 80 ms at 12; the test is relative (a wall-clock bound
  failed under CI load on `#4424`). **Excel agreement with the 4.1.2
  workbook is unproven**: no workbook results were supplied, and
  `utilityapps/spec/calibrator.md` says so.
- **Files**: brief §4 as written, with rulings the reads prompted, all in
  the spec: the Checker's 1 MiB cap and a 2,000,000-character text cap
  (an .xlsx compresses); an export known by its signature and its `-N`
  columns carried on reload; a CSV guard undone only in an export, .xlsx
  text written as text; formulas with no saved value refused. Carried
  numbers and dates come back as text.
- **Page, beyond brief §6** (author, 2026-12-07): the groups read
  "Current" and "Calibrated", headers bottom to top; weights as % with a
  warning when they do not make 100; Reset tweaks is Destructive and asks
  first (against RRW `spec/ui_elements.md` §6's Secondary opener, after
  Utilities' own Delete and Clear list); a slider or held arrow
  recalculates at most every 120 ms, besides brief §6.5's 200 ms after the
  last change. No amber in the tool's page: calibrated is the link's blue.
- **Reads**: two cumulative `diff-reviewer` reads at the last build rung,
  split at the rung 3 boundary (about 2,800 lines): rungs 2–3 found the
  12-column speed, a NaN SD, and round-trip and formula faults (`#4426`);
  rungs 4–6 found the accent, a tool named on every page, misattributed
  reversals, an unbounded upload, stale-reply and focus faults (`#4427`,
  `#4429`). The two author-round PRs that changed logic took a read each
  (`#4430`, `#4432`): stale counts and focus in the Reset question; lost
  and swallowed presses in held arrows. Codex raised 19 findings across
  the ladder; 18 were fixed with a test, and one (`#4428`) was already
  fixed in the rung that followed.
- **Out of scope, still**: storage, history, several cohorts (brief §9).
  Cordware's import rules took the new subpackages as v20.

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
- ~~**The mock-up**~~ — never sent; the screen follows brief §6 and the
  author's localhost check.
- ~~**Excel results**~~ — not supplied; agreement is recorded as unproven.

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
