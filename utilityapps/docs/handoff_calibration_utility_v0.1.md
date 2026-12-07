# Handoff: Calibration utility (proof of concept)

**For:** Claude Code, working in `philoyhc/review-robin-web` (package `utilityapps/`)
**From:** planning session with the author, 6 and 7 December 2026
**Read at:** RRW `e0d60f3` (2026-12-07)
**Travels with:** `calibration_reference.py` (the rules, runnable, with checks) and `calibration_mockup.html` (the approved screen, static)

This is a brief, not a segment plan. Write the segment plan from it in the usual
form (`guide/segment_plan_template.md`), measure the blast radius yourself, and
take the open questions at the end to the author before the first build rung.

## 1. What this is

A new tool in Cordware Utilities that calibrates one cohort's marks. The user
uploads an Excel or CSV file of student IDs and marks out of 100, with a weight
for each mark column. The page shows the original marks beside calibrated
marks, lets the user change the calibration settings and see the result at
once, lets them adjust individual calibrated marks by hand, and exports the
originals and the calibrated marks together.

It is a proof of concept for the calibration engine of a larger planned
application (working name Marks Registry). Its purpose is to prove the engine
in Python, with unequal weights, behind a usable screen. It is deliberately not
the larger application: no accounts of its own, no roster, no tutors, no
workflow, no database.

The method comes from the HSH1000 assessment workbooks (private repository
`philoyhc/hsh1000-automate`, engine 4.1.2), where it runs as Excel formulas on
a DASHBOARD sheet. The screen follows that DASHBOARD closely on purpose, so
that tutors who know the workbook recognise it.

## 2. Decisions already made by the author

Treat these as settled. Each is the author's ruling from the planning session.

| # | Decision |
|---|---|
| D1 | It is a Utilities tool, listed on the Utilities index. It need not be hidden. |
| D2 | Access is the platform super-admin for now. A separate piece of work (`handoff_utilities_access.md`) lets the super-admin grant tools to named people; this tool should then be grantable like any other. |
| D3 | Input is `.xlsx` or `.csv`. **Row 1 holds the weights**, each above its mark column. **Row 2 holds the headers.** Data starts at row 3. |
| D4 | Every mark is a whole number from 0 to 100. |
| D5 | The engine runs **in Python on the server**. There is no second implementation in JavaScript. |
| D6 | Recalculation is **live**: the table, chart and diagnostics update as a setting changes, with no Apply button. |
| D7 | Hand tweaks of individual calibrated marks are **in scope**. |
| D8 | Export is Excel or CSV: ID, the original mark columns, and the calibrated mark columns. The **Excel** export also carries a second sheet with the settings and diagnostics. The CSV export carries data only. |
| D9 | The page is full width at Review Robin's size (the `body` max-width of 1400 px in `app/web/templates/base.html`), in two columns: the data on the left, a floating panel for settings, chart and diagnostics on the right. |
| D10 | The settings follow the DASHBOARD: rows for Mean, SD, Lower bound, Upper bound and Cutoff, with **Current, Target and New** columns; each Target is an edit box with two stacked half-height arrow buttons at its right end. |
| D11 | Smoothing has an edit box (with the same arrows) and a slider that uses the panel's full width. The two stay in step. |
| D12 | The chart shows **smoothed curves, as the Excel DASHBOARD does**: Current, New and Target, the target dotted. |
| D13 | Unequal weights follow the rules in section 5, adopted on 6 December 2026: the same shift for every deliverable; nearest reachable overall for the last fraction; residual flagged at the smallest weight share; the lower-bound flaw fixed; one pair of bounds for the whole grouping. |

## 3. What I verified, and what I did not

- **Verified by reading the repository:** Utilities' factory, gate, index,
  templates and spec (`utilityapps/main.py`, `access.py`, `routes_home.py`,
  `templates/utilities/base.html`, `spec/utilities.md`); the Email Address
  Checker's upload handling (`email_check/routes.py`, `csvio.py`); the pill and
  typeahead code in `templates/mail_poc/page.html`.
- **Verified by running:** `calibration_reference.py` passes its own checks.
  With equal weights the new rules give the same suggestions as my
  re-implementation of engine 4.1.2 on 7,200 synthetic students, bar one, which
  is the known lower-bound flaw.
- **Not verified:** nothing here has been checked against a recalculation in
  Excel itself. My version of engine 4.1.2 is a re-implementation from the
  workbook's formulas. The author holds the workbook
  (`HSH1000_MASTER_LOCAL_PROJ4_4.1.2.xlsx`) and can produce Excel results for
  equal-weight cases to compare with (see section 10).
- **Not verified:** the mock-up was never rendered and inspected by me. The
  author has looked at it and approved the layout.
- **Dependency gap:** `requirements.txt` and `pyproject.toml` have
  `python-multipart` but **no Excel library**. Reading and writing `.xlsx`
  needs one (openpyxl is the obvious choice). Adding a dependency is the
  author's call: ask before adding it (open question Q1).

## 4. The file contract

### 4.1 Input

| Row | Content |
|---|---|
| 1 | Weights. A number above each mark column. Blank above every other column. |
| 2 | Headers. The first column is the student ID. |
| 3 onwards | One student per row. |

- **ID column:** the first column. IDs are opaque text, kept exactly as given
  (leading zeros and all), and must be unique and non-blank. A duplicate or a
  blank ID refuses the file, naming the rows.
- **Mark columns:** every column with a weight in row 1. A weight is a number
  above zero. Weights need not add up to 100: only their proportions matter
  within the file, since the file is one grouping. At least one mark column is
  required.
- **Other columns:** a column with no weight is not a mark column. Carry it
  through to the export unchanged and show it nowhere else (judgment call, see
  Q3).
- **Marks:** a whole number from 0 to 100, or blank.
  - A decimal within 0 to 100 is rounded to a whole number (half away from
    zero), and the page warns how many were rounded.
  - Anything else (text, a negative, above 100) refuses the file, listing the
    cells, at most the first twenty.
  - This follows the larger application's rule for imported marks. It differs
    from the tutor workbook, which keeps provisional text in mark cells; that
    is not needed here.
- **Blank and zero:** a blank is a mark not given. A zero is a mark of zero.
  They are different and both are protected (section 5.2).
- **Limits:** take the file-size cap from the Email Address Checker
  (`csvio.MAX_BYTES`) unless it is too small for a 1,200-row workbook; cap rows
  (suggest 2,000) and mark columns (suggest 12, since the last-fraction step
  tries every subset of the freely moving deliverables). Past a cap, refuse
  with a plain message.
- **One cohort per file:** every row is calibrated together.
- **CSV:** UTF-8, with or without a byte-order mark, as the Email Address
  Checker reads it.
- **Excel:** the first worksheet. Read cell values, never formulas' text; a
  formula cell contributes its cached value.

### 4.2 Export

Both formats repeat the input's two-row shape, so an export can be read back in.

- **Columns, in order:** the ID; every original column in its original order
  (mark columns and carried columns alike); then, for each mark column, a
  calibrated column named `<header>-N` (the workbook's suffix for a suggested
  mark); then `Overall` and `Overall-N`.
- **Row 1:** the weight above each original mark column and above each `-N`
  column.
- **Calibrated values:** the engine's suggestion, or the hand tweak where one
  was made. A blank stays blank.
- **Overall:** the weighted average, to one decimal.
- **Excel only, second sheet "Calibration":** the six settings; current and new
  mean, SD, lowest and highest; scale factor, status and scale note; every
  diagnostic count; the weights; the source file's name; the time of export in
  UTC and SGT; the list of tweaked marks (ID, column, engine's suggestion, the
  tweak).
- **File names:** `<source name>_calibrated.xlsx` or `.csv`.

## 5. The engine

`calibration_reference.py` is the statement of record: `targets()` and
`weighted()`. It is written to be read, not to be fast. Port it; do not design
a new method. Keep the engine a pure module with no web, file or database code
in it, so the larger application can take it over unchanged.

### 5.1 Settings

| Setting | Meaning | Suggested default | Arrow step |
|---|---|---|---|
| Target mean | Where the cohort's mean should land | 75 | 1 |
| Target SD | The least spread wanted. Never compresses | 8 | 1, minimum 1 |
| Lower bound | No calibrated mark goes below it | 50 | 1 |
| Upper bound | No calibrated mark goes above it | 95 | 1 |
| Cutoff | A student whose overall is below it is left alone | 50 | 1 |
| Smoothing λ | 0 is a straight-line adjustment, 1 fits a bell curve | 0.50 | 0.01 |

The steps are the DASHBOARD's (`docs/dashboard_look_and_feel.md` in
hsh1000-automate, sections 8 to 11). The defaults are the mock-up's and are not
a ruling (Q2). Typing any value in range is allowed; decimals are allowed for
mean and SD.

Validate settings before calculating: lower bound below upper bound; cutoff,
bounds and mean within 0 to 100; SD above zero; λ within 0 to 1. An invalid
setting shows a message beside it and leaves the last good result on screen.

### 5.2 Terms

- **Share:** a mark column's weight divided by the sum of the weights.
- **Overall:** the sum of share times mark, rounded to one decimal, half away
  from zero. A blank counts as zero in the sum.
- **Eligible:** overall at or above the cutoff. Only eligible students are
  calibrated, and only they enter the current mean and SD.
- **Kept:** a mark already above the upper bound. Never changed.
- **Protected:** a blank stays blank and a zero stays zero.
- **Active:** a mark above zero that is not kept. Only active marks move.

### 5.3 Target overall (unchanged from engine 4.1.2)

Over the eligible students, with μ the mean and σ the sample standard deviation
of the overall, M and S the target mean and SD:

1. `scale = max(1, S / σ)`; 1 if σ is zero or there is one eligible student.
2. Linear target `L = M + scale × (O − μ)`.
3. Position `p = (eligible below O + half the eligible equal to O) / n`, and
   `z = Φ⁻¹(p)`. Ties share a position, so p is never 0 or 1.
4. `nscore = 1 / SD(z)` over the eligible. Normal target
   `N = M + max(S, σ) × nscore × z`.
5. Blend `b = (1 − λ) L + λ N`. `spread = max(S, σ) / SD(b)`.
6. Target `T = M + spread × (b − M)`. At λ = 0, `T = L`.

Sample standard deviations throughout (Excel's `STDEV.S`). With fewer than two
eligible students, `nscore` and `spread` are 1.

### 5.4 From target overall to whole marks (the adopted rules)

For each eligible student:

1. **Reachable range.** Set aside the kept marks' contribution. Hold the target
   between `sum of active shares × lower` and `sum of active shares × upper`.
2. **Common shift.** Find the largest whole number d such that adding d to
   every active mark, holding each within the bounds, gives a weighted overall
   that does not exceed the target. A mark that reaches a bound stops there and
   the others carry on. Because the shares sum to 1, adding d to every mark
   moves the overall by exactly d, so each student's profile across
   deliverables is preserved.
3. **Last fraction.** The gap left is less than one overall point. One extra
   mark on a deliverable closes it by that deliverable's share. Among the
   deliverables that are **moving freely** (not held at either bound), choose
   the set whose shares add up nearest to the gap. A tie goes to the larger
   sum. A further tie follows the workbook's order rule: when marks are going
   up, earlier columns first; when going down, later columns first.
4. **Output.** A blank stays blank. Below cutoff, a zero and a kept mark keep
   their original value. Every other mark gets its shifted value.
5. **Residual.** Target overall minus achieved overall, in overall points.
   **Flag it when its size is at least the smallest share** in the file. A
   smaller residual is only the grain of whole marks: show it, do not count it.

The reference finds the common shift by bisection on a real-valued shift and
then floors. Any method that returns the same whole marks is fine.

### 5.5 Speed

The reference took 7 ms for 90 students, 29 ms for 300 and 239 ms for 1,200 in
a sandbox, unoptimised. Its cost grows faster than the row count because
`pos()` scans every eligible student for each student. Sort the eligible
overalls once and find positions by bisection, and compute each distinct
overall's target once. Aim for a recalculation well under 50 ms at 1,200 rows.

### 5.6 Hand tweaks

- A tweak replaces one student's calibrated mark in one column.
- It must be a whole number from 0 to 100. It **may go outside the calibration
  bounds**: it is a deliberate human judgement.
- A blank original cannot be tweaked (there is no mark to adjust).
- The student's new overall, the cohort's new mean and SD, the chart and the
  diagnostics all take tweaks into account.
- A tweak **survives a change of settings**. When the engine's suggestion for
  that cell changes after the tweak was made, mark the tweak for a second look,
  showing the new suggestion beside it.
- The page flags a tweak that reverses the order of two students by overall.
- "Reset tweaks" clears them all; clearing one cell's tweak restores the
  engine's suggestion.

## 6. The screen

`calibration_mockup.html` is the approved layout with sample data. Open it in a
browser. It is static: nothing in it works. Match its structure and content;
restyle to the repository's conventions where they differ.

### 6.1 Frame

- Breadcrumb `Cordware Utilities / Calibration`, an `h1`, one line of
  description.
- Utilities' `main` is 40 rem wide (`templates/utilities/base.html`). This page
  needs Review Robin's width. Give the base template a wide variant (a block or
  a class on `main`), leaving the other tools as they are.
- Two columns on a wide screen: the data column flexible, the panel about
  420 px and sticky, so it stays in view while the table scrolls. On a narrow
  screen the panel stacks under the data and is not sticky.
- Colours and type are Utilities' tokens (`--fg`, `--muted`, `--line`,
  `--link`, `--warn`, `--danger`), in light and dark. The amber accent is the
  favicon's only.

### 6.2 Before a file is loaded

One card: choose or drop a file, a sentence on the expected shape (row 1
weights, row 2 headers, first column the ID), and a link to download a small
sample file in each format. The mock-up shows only the loaded state; design
this one in the same style.

### 6.3 Data column, file loaded

1. **File card.** File name; "N students, weights in row 1, headers in row 2,
   ID column: <header>, read for this page only, not saved"; a Replace file
   button. Any rounding warning appears here.
2. **Components and weights card.** One labelled edit box per mark column,
   showing the weight read from row 1 and editable; the total weight and each
   share as a percentage. Changing a weight recalculates.
3. **Marks card.**
   - Toolbar: search by ID; a filter (All rows, Changed, Tweaked, Needs
     attention); Reset tweaks with its count; Export CSV; Export Excel.
   - Table: Student ID; an Original group (each mark column, then Overall); a
     Calibrated group, tinted (each mark column, then Overall); Change; Note.
   - **Change** shows the difference in overall with a cue: ▲ and the amount
     when up, ▼ when down, – when unchanged. The cue is a glyph and a number,
     with a colour that also differs in lightness; never colour alone.
   - **Note** says why a row is unusual: a mark kept above the upper bound;
     marks stopped at a bound; below cutoff, unchanged; a blank; a tweak with
     the engine's value; a flagged residual.
   - A calibrated mark is clicked or focused and typed over to tweak it. A
     tweaked cell is outlined and filled so it stands out.
   - "Needs attention" means a flagged residual, a tweak marked for a second
     look, or a tweak that reverses a rank.
   - Sort on any column. Show all rows; if the table is long, the page
     scrolls, with the header row sticky.
   - Footer: "Showing n of N".

### 6.4 Panel

1. **Calibration.** A grid with columns Setting, Current, Target, New.
   - Rows: Mean, SD, Lower bound, Upper bound, Cutoff.
   - Current and New for Mean and SD are the cohort's mean and sample SD of
     overall before and after, over the eligible. For Lower bound and Upper
     bound they are the lowest and highest overall before and after. Cutoff has
     a target only.
   - Each Target is an edit box about 26 px tall, the number right-aligned,
     with two stacked half-height buttons at its right end (▲ above ▼), each a
     real `<button>` with an `aria-label`.
   - **Smoothing λ:** a row with its own edit box and arrows in the Target
     column, then a slider on its own row across the panel's full width,
     between "0 = linear" and "1 = bell". Moving either updates the other.
   - Below a rule: **Scale factor** (two decimals); **Status**; **Scale note**.
   - Status, in the workbook's words and order of precedence: "No eligible
     students"; "1 eligible: mean shift only"; "All eligible scores equal";
     otherwise "OK" (a green pill). The workbook's first status, "Fix invalid
     inputs first", cannot occur here because invalid marks refuse the file.
   - Scale note: "Review: scale 1.62 > 1.5" when the scale factor is above 1.5,
     otherwise nothing. 1.5 is the threshold in engine 4.1.2's formulas. The
     author has considered raising it to 2.0; keep it a named constant.
2. **Overall scores chart.** As the DASHBOARD's.
   - Thirteen bins of the overall: below 40, then 40–44, 45–49 and so on to
     95–100.
   - Three smoothed lines with no markers: **Original** (count of eligible
     students per bin, before), **Calibrated** (after, tweaks included) and
     **Target**, dotted, in the workbook's purple `#7C3AED`.
   - Target per bin is `n × (Φ((upper edge − M) / s) − Φ((lower edge − M) / s))`
     with `s = max(S, σ)`, the first bin taking everything below 40 and the
     last everything from 95 up.
   - Axes "Overall score" and "Students". A legend. A text alternative that
     states the figures.
   - Draw it as inline SVG from a small script. The repository ships no
     JavaScript library and has no build step; do not add a chart library.
     Smooth with a monotone or Catmull-Rom curve that never dips below zero.
3. **Diagnostics.** A list of counts: eligible; below cutoff, left unchanged;
   blank marks, left blank; marks at the upper bound; marks tweaked by hand;
   residual flagged; rank reversals; largest change in overall.

### 6.5 Live recalculation

- A change to a setting, a weight or a tweak triggers a recalculation about
  200 ms after the last change, so typing does not fire one per keystroke.
- A later response must never be overwritten by an earlier one arriving late.
- While a request is out, the old figures stay on screen. No spinner unless a
  request takes longer than about half a second.
- A failed request shows one line near the panel and leaves the last good
  result in place.

## 7. Nothing is stored

The author's direction for this proof of concept: no student data kept on the
server.

- No database table, no file written to disk, no cache keyed by user.
- The upload request parses the file and returns the page with the parsed data
  in it. After that the page holds the IDs, marks, weights, settings and
  tweaks, and sends them with each recalculation and each export request. For
  90 rows this is a few kilobytes.
- This is the pattern the Email Address Checker already uses to carry a file
  between its steps (`_CARRIED_LIMIT` in `email_check/routes.py`).
- Never log an ID or a mark. Log counts, timings and outcomes only, as the
  other tools do.
- Every response is `no-store`.
- Writes follow the existing cross-site posture: the Mail proof of concept's
  custom write header (`WRITE_HEADER` in `mail_poc/routes.py`) and JSON bodies.

## 8. Routes (suggested)

Under a router with prefix `/calibration`, gated like the other tools.

| Route | Does |
|---|---|
| `GET /calibration/` | The empty state. |
| `POST /calibration/load` | Takes the file. Refuses with a page and the reasons, or returns the loaded page. |
| `POST /calibration/calculate` | JSON in (marks, weights, settings, tweaks), JSON out (calibrated marks, overalls, notes, panel figures, chart series, diagnostics). |
| `POST /calibration/export` | JSON in as above plus the format; the file out. Recalculates on the server; never trusts figures sent by the page. |
| `GET /calibration/sample.xlsx`, `sample.csv` | Small synthetic samples. |

Add the tool to the Utilities index. If `handoff_utilities_access.md` has
landed, register it there so it can be granted; if not, gate it with
`require_super_admin` and leave a note for that work.

## 9. Out of scope

- Any storage, history or saved sessions.
- More than one cohort or grouping per file; tutors; rosters; sign-off.
- Penalties, non-mark fields, components above deliverables.
- The preview as a separate mode: here the table is always the preview.
- A grid library. A plain table with typed cells is enough for this tool. The
  choice of grid for the larger application is a separate decision.
- Changing the Excel workbooks or hsh1000-automate.

## 10. Tests

- **Engine, pure:** port the checks in `calibration_reference.py`'s
  `self_check()`: the four worked students with weights 5, 10 and 15 (marks,
  overalls, targets and suggestions are asserted there), and equal-weight
  agreement with the 4.1.2 port across the synthetic cohorts, with the single
  permitted difference.
- **Engine, properties** (the hsh1000-automate conventions): empty and partial
  cohorts; no eligible students; one eligible; all overalls equal; a blank; a
  zero; a mark above the upper bound; a target unreachable within the bounds
  (0, 80, 80 with bounds 50 to 90 can reach only 180 in total); λ at 0, 0.5 and
  1; the spread is never reduced; no pair of students is reversed; the mean of
  the targets is the target mean at λ = 0 and within about 0.15 otherwise.
- **Engine, against Excel:** ask the author for a small set of equal-weight
  cases recalculated in the 4.1.2 workbook, and assert them. Until then say
  plainly in the plan that Excel agreement is unproven. Never claim it from the
  Python port alone.
- **File reading:** both formats; the two-row shape; rounding with its warning;
  each refusal; the limits; a byte-order mark; duplicate and blank IDs; a
  carried column.
- **Export:** both formats; round trip (an export loads back in and the
  originals match); the second sheet's contents; tweaks in the output.
- **Access:** as `tests/test_email_check_access.py` does for the checker.
- **Browser:** as `tests/test_mail_poc_browser.py` and
  `test_photo_poc_browser.py` do: load a sample, change a setting, see New
  change; tweak a cell; reset; export.
- **Synthetic data only**, in fixtures and samples.

## 11. Documents to update

- `utilityapps/spec/utilities.md`: the Pages table and a section for the tool;
  better, a contract of its own, `utilityapps/spec/calibration.md`, as the
  checker has.
- `utilityapps/README.md`: the tool and its paths.
- `README.md` at the root if a dependency is added (CLAUDE.md asks for it).
- Tell the author what Cordware's import rules will need
  (`tools/import_rules.toml` in the private repository imports `utilityapps/`
  selectively, so a new subpackage needs a rules version bump). That change is
  made in the Cordware repository, not from here.

## 12. Open questions for the author

- **Q1. Excel library.** May openpyxl be added as a dependency for reading and
  writing `.xlsx`? Without it only CSV is possible.
- **Q2. Default settings.** Are 75, 8, 50, 95, 50 and 0.50 the right defaults,
  or should the page open with the targets blank until typed?
- **Q3. Unweighted columns.** Carry them through to the export unchanged (as
  proposed), or refuse a file that has them?
- **Q4. Tweaks and ranks.** A tweak that reverses two students' order is
  flagged, not blocked. Confirm.
- **Q5. Name and path.** "Calibration" at `/utilities/calibration/`?
- **Q6. Sorting and the tweak box.** Is typing straight into the calibrated
  cell right, or should a click open a small editor showing the engine's value
  beside the tweak?
