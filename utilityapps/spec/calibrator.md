# Calibrator

The brief it follows is `utilityapps/docs/handoff_calibration_utility_v0.1.md`
("the brief"). Where this file and the brief differ, this file is the
contract.

The Calibrator's contract: what it reads, what the page shows, how it
calculates, and what it writes. The pages and where they mount are
`utilityapps/spec/utilities.md`. The code is
`utilityapps/calibrator/fileio.py` (files in and out),
`utilityapps/calibrator/engine.py` (the calibration),
`utilityapps/calibrator/view.py` (what the page shows),
`utilityapps/calibrator/routes.py` (the routes) and
`utilityapps/templates/calibrator/page.html` (the page and its script).

The tool calibrates one cohort's marks to a target mean, spread and bounds,
shows the result as it is set, lets the user adjust single marks by hand, and
exports. **Nothing is kept on the server**: the loaded page holds the file's
data and sends it back with every recalculation.

## Access

Every route is gated by `require_tool("calibrator")`
(`utilityapps/spec/utilities.md` "Access"): the platform super-admin, and a
user the Admin page has granted it; the tool is grantable. Anyone else signed
in gets the bare `403` page; nobody signed in gets the host's `401`. Every
response is `Cache-Control: no-store` (with `Pragma: no-cache`), except the
gate's `403`, which holds no data.

## Routes

Paths are under the `/utilities` mount.

| Route | Does |
|---|---|
| `GET /calibrator/` | The empty state: a file box, and a link to a synthetic sample. `?sample=1` loads that sample (60 students, three components, fixed seed, never real data) for a first look |
| `POST /calibrator/load` | The upload (multipart, field `file`). Refused with the reasons and a `400` on the empty state, or answered with the loaded page |
| `POST /calibrator/calculate` | JSON in: `marks`, `weights`, `settings`, `tweaks`, and optionally `headers` (the mark columns' names, for a tweak's note). JSON out: `view.compute`'s result |
| `POST /calibrator/export` | The same JSON plus `file` (ID header, IDs, every column, file weights, carried values, name) and `format` (`xlsx` or `csv`). Recalculates, and answers the file as an attachment named `<stem>_calibrated.<format>` |
| `GET /calibrator/sample.xlsx`, `sample.csv` | The sample as a file in the input's shape; any other extension is `404` |

- **The write header.** `calculate` and `export` need `X-Calibrator: 1`
  (`WRITE_HEADER`), which a cross-site form cannot send; without it they
  answer `403`. `load` is an ordinary form post and relies on the host's
  `SameSite=Lax` sign-in cookie, as every Cordware form does
  (`docs/security_posture.md`, "CSRF posture").
- **Bodies are checked, never trusted.** A JSON body is size-checked from
  `Content-Length` before it is read: no length, or over the cap, is `400`.
  Malformed JSON, a wrong shape, a mark outside 0-100 or not whole, a weight
  not above zero or not finite, a tweak without a whole-number value, and
  more than 12 mark columns, 514 columns or 2,000 rows are `400` ("The request was not
  understood."). Invalid settings are `422` with the problem per field. The
  export recalculates from the marks and settings sent and uses no figure the
  page computed.
- **`load`'s size is bounded before the form is read**, from `Content-Length`
  over 1 MiB, so nothing larger is spooled to disk. The length counts the
  form's own lines, so a file a little under the cap may be refused; the
  message says to choose a file under 1 MiB. A missing length, an unreadable
  body or no file is the same `400`.
- **The work runs off the event loop.** `load`, `calculate` and `export` read
  the request there and do the rest in the threadpool: a file at the limits
  takes seconds to write, and the loop serves every application on the host.
- **Logging.** Logger `utilityapps.calibrator.routes`: `calibrator.loaded`
  (rows, mark columns), `calibrator.refused` (the number of reasons),
  `calibrator.exported` (rows, format, tweak count). Never an ID, a header, a
  mark or a file name.

## The file

`utilityapps/calibrator/fileio.py`. A `.csv` (UTF-8, with or without a BOM) or
the first worksheet of an `.xlsx`. A file is refused whole, with every reason
listed, rather than read in part.

| Row | Holds |
|---|---|
| 1 | Weights: a number above zero over each mark column; blank elsewhere |
| 2 | Headers. The first column is the student ID; a blank header is named by its spreadsheet column letter |
| 3 on | One student per row |

- **The ID** is the first column: opaque text kept as given, unique and never
  blank. A blank or repeated ID refuses the file, naming the rows (at most
  20 listed).
- **A mark column** is one with a weight; there must be at least one. A
  column without a weight is carried to the export unchanged and shown
  nowhere else. A weight that is not a number above zero refuses the file.
- **A mark** is a whole number 0-100 or blank. A decimal in range is rounded
  half away from zero and counted; the page warns how many. Anything else
  (text, a negative, above 100, a form such as `1e2`) refuses the file naming
  the cells, at most 20. In an `.xlsx` a date under a weight is refused as a
  mark, and a formula with no saved value is refused (open and save the file
  in Excel); a formula's value is the one Excel saved.
- **An earlier export loads back in.** It is known by its signature:
  unweighted `Overall` and `Overall-N` as its last two columns. Then a
  `<header>-N` column with the same weight as `<header>` is that export's
  calibrated column and is carried, not read as a mark, so the originals are
  the marks and the 12-column cap counts only them.
- **CSV cells are guarded.** In the CSV, a cell starting `=`, `+`, `-`, `@`,
  a tab or a carriage return, or `'`, gets a leading `'`, so a spreadsheet
  shows it as text. The guard is undone only on reading an export's CSV (by
  its signature), one `'` per such cell; a source file's own apostrophes are
  never touched. An `.xlsx`'s text is written as text, so it needs none.

Limits, each refusing the whole file with a plain message:

| Limit | Value |
|---|---|
| File size | 1 MiB (`MAX_BYTES`) |
| Students | 2,000 (`MAX_ROWS`); an `.xlsx` is scanned 10,000 rows past it (`_SCAN_CEILING`), and only blank rows may follow |
| Mark columns | 12 (`MAX_MARK_COLUMNS`): the last-fraction step tries every subset of a student's freely moving columns |
| Columns | 500 (`MAX_COLUMNS`), the ID and carried columns included; only blank cells may lie past them. An export may hold 514, the 14 it can add included, so a file at the cap does not outgrow it by being exported; an export of an export near the cap may not |
| Unpacked size | An `.xlsx` alone: about 3.2 million XML elements (`MAX_ELEMENTS`) and 80 MiB (`MAX_UNPACKED`), counted before it is parsed, since the parser reads every cell, blank ones too. The largest export fits both |
| Text held | 2,000,000 characters (`MAX_TEXT`) across IDs, headers, carried values and the file name: an `.xlsx` compresses, so its byte cap does not bound what the page holds and sends back |
| Characters | None an `.xlsx` cannot hold (control characters other than a tab or a line break): an ID, header or carried value with one is refused, naming the cells, at most 20. One in the file name is dropped |
| JSON body | `6 × MAX_TEXT + 1 MiB` (`_JSON_LIMIT` in `routes.py`), sized from the text cap |

## The engine

`utilityapps/calibrator/engine.py` is a pure module (no web, file or
database code), so the larger application can take it over unchanged. **The
rules of record are `utilityapps/docs/calibration_reference.py.txt`**; the
engine computes what that reference computes, faster, and the reference's
self-check runs against it. Where the engine and the reference differ, the
reference is right.

- **Settings** (`Settings`, defaults in parentheses): target mean (75), target
  SD (8), lower bound (50), upper bound (95), cutoff (50), smoothing (0.5).
  Mean, bounds and cutoff are 0-100; SD is above 0 and at most 100; smoothing
  is 0 (a straight-line adjustment) to 1 (a bell curve); lower is below upper.
- **Overall** is the sum of each column's share (its weight over the total)
  times the mark, a blank counting as zero, rounded to one decimal half away
  from zero. Weights need not total 100; only their proportions matter.
- **Eligible** students have an overall at or above the cutoff. Others are
  left unchanged.
- **Marks that never move:** a blank stays blank, a zero stays zero, and a mark
  above the upper bound is kept. Only an *active* mark (above zero, not kept)
  moves.
- **Targets and suggestions:** each eligible student's target overall comes
  from the eligible cohort's mean and SD, the scale factor (at least 1, so the
  spread is never reduced) and the smoothing blend; the marks then move by one
  common shift within the bounds, and the last fraction goes to the freely
  moving columns whose shares come nearest the gap. Every suggestion is a
  whole number.
- **Two students are never reversed** by the engine. A target it cannot reach
  within the bounds leaves a **residual**, flagged when it is as large as the
  smallest share.
- **Agreement with Excel is unproven.** The engine is shown equal to the
  reference port only; no results from the author's workbook (engine 4.1.2)
  were supplied to compare. The brief's claim of agreement at equal weights
  rests on the reference's own re-implementation.
- **Speed.** About 28 ms at 1,200 rows by 4 columns and 80 ms at 12 columns,
  measured. The test that guards it is relative, not a wall-clock bound.

## The page

`utilityapps/templates/calibrator/page.html`, with its numbers from
`utilityapps/calibrator/view.py` (`compute`), which the page asks for through
`calculate`. Two states.

**Empty:** the file box (drop or choose), the size and row limits, any refusal
reasons as a list, and the sample links.

**Loaded:** a file card (name, count, any rounding warning, *Replace file*,
which returns to the empty state), then:

- **Components and weights.** One box per mark column, each followed by "%".
  The line beneath reads "Total 100%" when the weights make 100; otherwise it
  warns that each component counts as its share of the total.
- **Settings panel.** Table of Setting / Current / Target / New for mean, SD,
  lower and upper bound and cutoff, with a stepper per target; smoothing has
  a stepper and a slider labeled "0 = linear" and "1 = bell". Beneath: the
  scale factor, a status ("OK", "No eligible students", "1 eligible: mean shift
  only" or "All eligible scores equal") and a scale note, "Review: scale N >
  1.5" when the scale factor exceeds `SCALE_REVIEW`. An invalid box shows its
  message beside it and holds the last good result.
- **The marks table.** Search by ID; a filter (*All rows*, *Changed*,
  *Tweaked*, *Needs attention*); sortable columns; the header row sticky. Two
  column groups, **Current** and **Calibrated**, each with one column per mark
  column and its Overall, then Change (the overall's difference) and Note. The mark and Overall headers
  read bottom to top.
- **Overall scores chart.** Students per band (below 40, fives to 95, then
  95-100) for current, calibrated and target. The calibrated line and the
  Calibrated columns' tint use the link blue (`--new-line`, `--new-tint`),
  never the amber accent (`utilityapps/spec/utilities.md` "Accent"). A text
  alternative gives the figures.
- **Diagnostics:** eligible; below cutoff; blank marks; marks at the upper
  bound; marks tweaked; residual flagged; rank reversals; largest change in
  overall.

### Recalculation

The page recalculates by `calculate`, never in script. It fires about 200 ms
after the last change. While the smoothing slider moves or a stepper arrow is
held it runs at most every 120 ms, the last change always sent, and the
table's redraw waits for the pointer to come up so only the panel and chart
move. A reply older than one already shown is dropped. A busy note shows if
a reply takes over 500 ms.

### Tweaks

A tweak replaces one calibrated mark with a whole number 0-100, which may lie
outside the bounds. It is typed straight into the cell (Enter keeps, Escape
cancels, an empty box gives the engine's mark back) and is **flagged, not
blocked**, when it reverses a rank.

- A blank original cannot be tweaked.
- **Reversals are judged against the engine's own overalls**, so a reversal the
  engine made is never put down to a tweak.
- The row's note names the column: "Tweaked `<header>`; the engine's mark is
  N". A reversal adds "The tweak reverses a rank".
- **A second look** (a dashed outline on the cell) shows when the engine's mark
  for it has moved since the tweak was made. Each tweak is sent with the
  engine's mark it was made against (`seen`).
- Tweaks survive a change of settings or weights.
- **Reset tweaks** is the **destructive** role and asks first: *Cancel*, then
  *Reset* last, with the question beneath. **This deliberately differs from
  `spec/ui_elements.md` §6**, which puts Secondary on an opener that asks
  first; Utilities follows its own precedent (the Clear list in
  `utilityapps/spec/utilities.md`, the Admin page's Delete). It is disabled
  with no tweaks.
- Resetting, and clearing one tweak, keep the last good result on screen
  until the reply.

## Export

Two buttons, *Export CSV* and *Export Excel* (the latter primary), disabled
until a result is shown. The export is built on the server from the marks,
weights, settings and tweaks sent.

- **The data** has the same two-row shape as the input, so it loads back in:
  row 1 the weights used (as edited on the page) above each original mark
  column and again above each calibrated column; row 2 the headers. Then the
  ID, every original column in order, each mark column's calibrated
  `<header>-N` (tweaks applied), `Overall` (unweighted, current) and
  `Overall-N`. The last two, unweighted, are the signature (File).
- **The CSV** is UTF-8 with a BOM, lines end `CRLF`, text cells guarded (File).
  Numbers are written as plain decimals.
- **The `.xlsx`** has a "Calibrated" sheet with the data, and a "Calibration"
  sheet: the source file, the export time in UTC and SGT, the six settings,
  the current and new mean, SD, lowest and highest, scale factor, status and
  note, every diagnostic, the weights, and each tweaked mark (student, column,
  engine's mark, tweak).
