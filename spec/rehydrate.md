# Rehydrate an extracted session — functional spec

> **Gated off.** The pipeline is built and covered by tests — the
> `/operator/sessions/rehydrate` page (Validate + Rehydrate), the
> pre-flight analyzer, the operator-scoped stash, the responses importer,
> and the `session_rehydrate.rehydrate_session` orchestrator — but
> `rehydrate_enabled` ships **false**, the four routes (the page,
> `validate`, `commit` and `dropped.csv`) 404, and the
> lobby button does not render. **It is incomplete**: the pipeline has
> never been exercised on live data, and
> a failure other than `RehydrateError` still answers 500 where
> [§7](#7-atomicity-and-audit) says the failing step is reported.
> What is open before it is exposed is in
> `guide/deferred_consolidated.md`. A response the
> regenerated rules cannot place is dropped, reported and downloadable
> ([§6.6](#66-report-what-could-not-be-placed)). This spec describes the
> contract the feature meets, not a surface an operator can use today.
> Companion to `spec/sessions_overview.md` (the lobby),
> `spec/setup_pages.md`, and `spec/assignments.md`.

## 1. What this is

**Rehydrate** turns a *complete set of extract CSV files* from a past
session back into a live, working session — same settings, same
populations, and with the collected response data repopulated. It is the
inverse of the Extract surfaces (`app/web/routes_operator/_extracts.py`).

The reconstructed session is always named **`<original name>_REHYD`**
(with a numeric suffix on collision — [§5](#5-naming-and-description)),
carries a provenance note appended to its Description, and is created on a
**dedicated `/operator/sessions/rehydrate` page** reached from a
**`Rehydrate`** button in the Operator Lobby. Every run is **gated on a
mandatory pre-flight validation** ([§3](#3-entry-point-and-page)): the
operator uploads the extract set, runs **Validate**, sees a findings +
preview report, and only then can **Rehydrate**.

### Why it's not just "clone"

`session_clone.clone_session` already deep-copies a session's config +
roster into a fresh draft, and `session_config_io.apply_session_config`
already round-trips settings via CSV. Both operate on an **in-database
source** and neither copies **responses**. Rehydrate differs on two axes:

1. its source is **external CSV files** (an extract taken earlier, possibly
   from a session that has since been purged or archived), not a live row;
2. it **repopulates response data**, which no other path does.

## 2. Capability boundary — what rehydrate can and cannot reconstruct

Grounded in what the extract actually captures and what importers exist:

| Session facet | Extract source | Import path today | Rehydrate approach |
|---|---|---|---|
| Session metadata, instruments (+ display/response fields), rule sets, email overrides, data shapes | `settings.csv` | ✅ `session_config_io.apply_session_config` | Apply as-is. A schedule out of order fails the commit, not the pre-flight: the extract of a session closed before its End and then released (`spec/lifecycle.md` §8.2.7) |
| Reviewers / Reviewees / Observers (+ reviewer/reviewee tag friendly labels) | `reviewers.csv` / `reviewees.csv` / `observers.csv` | ✅ `csv_imports.save_*` | Import as-is; tag friendly labels ride the roster header |
| Relationships (reviewer↔reviewee pairs + status + pair tags + pair-context friendly labels) | `relationships.csv` | ✅ `relationships.save_relationships` | Import as-is; pair-context friendly labels ride the header |
| **Assignments** | derived (rule-generated) | ⚠️ no importer — regenerated from rules | Regenerate from imported rule sets. Never created to fit a response: a `responses.csv` row naming a pair the rules did not produce is dropped and reported |
| **Responses** (the data) | `responses.csv` (in the responses bundle) | ✅ `responses_import.py` — Rehydrate's own; no operator-facing upload | Load through it ([§6.4](#64-load-responses)) |
| Instrument visibility policies (`instrument_view_policies`) | `settings.csv` | ✅ | Apply as-is |
| `relationships_enabled` / `observers_enabled` / `symmetric_review` toggles | `settings.csv` | ✅ | Apply as-is; `symmetric_review` applies before any roster ([§6.3](#63-import-populations-and-regenerate-assignments)) |
| Invitations, email outbox, `results_acknowledged_at`, participant tokens | not reconstructable / regenerated | — | Not restored ([§9](#9-limitations-and-known-gaps)) |

Rows one to three, plus the two rows closed by the
[prerequisite](#prerequisite-the-settings-round-trip-covers-visibility--toggles), reuse
existing (or prerequisite-extended) settings/roster seams. The **responses**
row is the genuinely new work.

## Prerequisite: the settings round-trip covers visibility + toggles

The per-instrument `instrument_view_policies` grid (the 3×2 visibility grid)
and the session-level `relationships_enabled` / `observers_enabled` /
`symmetric_review` toggles round-trip through `settings.csv` — serialized by
`session_config_io._serialize` (as `instruments[n].view_policies[audience].*`
rows plus `session.relationships_enabled` / `session.observers_enabled` /
`session.symmetric_review`) and
restored by `_apply` within its instrument wipe-and-rebuild pass.

Rehydrate therefore carries **no view-policy code of its own**: it
inherits both from the ordinary settings round-trip, which the Settings
CSV import on Create and Session Home shares, as does backup / restore.
Duplicate session is not one of them: it copies in the database and
never goes through the CSV, and copies the grid through
`copy_view_policies`. If the settings
carrier ever stopped emitting them, rehydrate would silently rebuild
sessions at default visibility — which is why this is a prerequisite of
the feature rather than a part of it.

## 3. Entry point and page

### 3.1 Getting there — the lobby "Rehydrate" button

Rehydrate has its **own page**, not a card on Add New Session. It's reached
from the **Operator Lobby** (`/operator/sessions`): the Filter card's
button row (`app/web/templates/operator/sessions_list.html`) is `Clear` ·
`Add new session` · **`Rehydrate`** · `Go to Archive`. `Rehydrate` is a
`.btn.secondary` linking to `GET /operator/sessions/rehydrate`, rendered
only while `rehydrate_enabled` is on.

Its own page means there is no create form here for the upload to bleed
into, and nothing on the page the operator has to be told to ignore.

### 3.2 The rehydrate page (`GET /operator/sessions/rehydrate`)

Same operator chrome and header nav as `/operator/sessions/new` (breadcrumb
back to the lobby; no session context yet — this page creates one). Layout:

```
┌─ Instructions (½, top-left) ──┐  ┌─ Upload + actions (½, top-right) ─┐
│ what a complete extract set   │  │ file upload (loose CSVs / ZIPs)   │
│ is; what's restored / not     │  │ [ Validate ]   [ Rehydrate ]      │
│ restored                      │  │        (Rehydrate disabled        │
│                               │  │         until validation passes)  │
└───────────────────────────────┘  └───────────────────────────────────┘
┌─ Details + validation output (full width) ────────────────────────────┐
│ empty until Validate runs; then the derived _REHYD name/code, preview  │
│ counts, and the findings list (blocking errors vs warnings)            │
└────────────────────────────────────────────────────────────────────────┘
```

- **Instructions card (½, top-left).** Brief: what a complete extract set
  is ([§4](#4-required-file-set)) and the restored / not-restored summary
  (mirrors the description note, [§5](#5-naming-and-description)). A
  plain `.card`, no tint. No "other inputs ignored" warning — there are
  none here.
- **Upload + actions card (½, top-right).** A `multiple` file input taking
  the loose CSVs and/or the two ZIP bundles (Setup + Responses, unpacked
  server-side — [§4](#4-required-file-set)), plus two buttons:
  - **Validate** — Secondary; always available. Runs the pre-flight
    ([§3.3](#33-pre-flight-validation-mandatory)).
  - **Rehydrate** — Primary; **disabled until the current upload has passed
    validation**. Commits the validated set.
- **Details + validation card (full width, below).** Empty on first load.
  After Validate it populates with the run's **basic details** (derived
  `_REHYD` name + unique code; preview counts — reviewers, reviewees,
  observers, relationships, instruments, assignments-to-generate,
  responses) and the **validation findings**, severity-chipped, reusing the
  Validate page's vocabulary (`spec/validate_page.md`).

### 3.3 Pre-flight validation (mandatory)

**Every rehydration passes through validation first — there is no blind
rehydrate.** The Rehydrate button is inert until a Validate run on the
current upload returns no blocking errors.

**One shared analyzer.** Both buttons route through a single function,
`analyze_rehydrate_set(db, *, files, user) -> RehydrateReport`
(`app/services/session_rehydrate.py`), so a green preview cannot diverge from
what the commit actually does. It writes nothing; it reads the database only
to derive the preview's unique name and code. The report carries:

- **Completeness** — the required files present (three under `symmetric_review`)
  ([§4](#4-required-file-set)), `settings.csv`'s header exact,
  `responses.csv` carrying its 21-column header, `reviewers.csv` /
  `reviewees.csv` carrying their email column, and `relationships.csv` /
  `observers.csv` present when `settings.csv` enables them.
- **Readability** — every resolved file parses as CSV. A cell past the
  `csv` module's 131,072-character field limit refuses the set with
  `<kind>.csv: A cell is longer than 131,072 characters.`, and the commit
  path refuses it the same way rather than answering 500. So a free-text
  answer that long cannot be rehydrated (§9).
- **Cross-file integrity** — every reviewer/reviewee email in
  `responses.csv` resolves in the roster CSVs, and every instrument
  short-label + field-key in `responses.csv` resolves in `settings.csv`.
  These catch the most common real mistake — **files from two different
  sessions or a stale re-export**.
- **Preview** — the derived `_REHYD` name + code and the counts, so the
  operator can confirm it's the right session before committing.
- **Verdict** — blocking errors (block Rehydrate) vs warnings (allow, but
  surfaced).

The analyzer checks no other header and does not resolve relationship or
observer emails: those problems surface at commit, when the importers
parse the files, and fail the whole rehydrate. The fuller pre-flight is
open work (`guide/deferred_consolidated.md`).

**Straight-from-verdict-to-run flow (the stash design).**

1. **Validate** POSTs the upload to
   `POST /operator/sessions/rehydrate/validate`. The handler runs
   `analyze_rehydrate_set`, **stashes the uploaded set server-side** under a
   short-TTL, operator-scoped token, and re-renders the page with the
   full-width report + the token.
2. On a clean verdict the **Rehydrate** button activates, carrying the
   token. **The operator does not re-upload.**
3. **Rehydrate** POSTs the token to
   `POST /operator/sessions/rehydrate/commit`, which **re-runs
   `analyze_rehydrate_set` on the stashed set** (so an expired or altered
   stash fails safely), and — if still clean — re-reads the operator
   under the owner-add lock, bouncing to `/me` if they are no longer a
   workspace operator or sys-admin (`spec/permissions.md` §4.2), runs the
   reconstruction pipeline ([§6](#6-reconstruction-pipeline)) and
   redirects to the new Session Home.

**Stash mechanism — a Postgres `bytea` row, no blob storage.** The stash
holds the uploaded set between the Validate and Commit requests, keyed by an
opaque, operator-scoped, short-TTL token (cleaned up after commit, or once
expired, when it is next read or another set is stashed; a foreign or expired token is rejected and the page asks for a
re-upload). It is backed by a `rehydrate_stashes` row — the zipped file set
in a `bytea` (`LargeBinary`) `payload` column
(`app/db/models/rehydrate_stash.py`, migration `a3f1c7e9b204`). This survives
instance recycle **and** scale-out — which matters if the App Service plan
runs more than one instance, so a Validate on one instance and Commit on
another still find the stash — using infrastructure already provisioned (the
database), with no Storage Account. A local temp file or a
re-upload-on-commit would not survive that: **scale-out is the constraint
that picks the storage**, not payload size.

**Button styles.** Validate = Secondary; Rehydrate = Primary (per
`spec/ui_elements.md` §6). Rehydrate is additive — it creates a new
session and never mutates or deletes an existing one.

## 4. Required file set

Rehydrate needs the union of the **Setup bundle** and the **Responses
bundle**. The operator may upload the two ZIPs, the loose CSVs, or a mix;
the handler resolves files by name.

**Required always:**

| File | Header (as extracted) | Provides |
|---|---|---|
| `*_settings.csv` | `field,value,data_type` (`session_config_io._rows.HEADER`) | All config: session metadata, instruments + fields, rule sets, email overrides, data shapes |
| `*_reviewers.csv` | `ReviewerName,ReviewerEmail,ReviewerTag1..3,ProfileLink,Status` | Reviewer population (tag columns may carry a `.<label>` friendly-label suffix) |
| `*_reviewees.csv` | `RevieweeName,RevieweeEmail,RevieweeTag1..3,ProfileLink,Status` | Reviewee population (tag columns may carry a `.<label>` friendly-label suffix). Not required when `settings.csv` turns `symmetric_review` on: the reviewers are the reviewees ([§6.3](#63-import-populations-and-regenerate-assignments)) |
| `*_responses.csv` | the 21-column responses header (`responses_extract.HEADER`) | The response data + `SavedAt`/`SubmittedAt`/`Version` |

Bundles exported before `ProfileLink`'s rename still re-import: rehydrate
runs the roster files through the same parsers as Setup upload, and those
accept the legacy `PhotoLink` header too (§3.1 in `spec/csv_contracts.md`).

**Required conditionally** (presence also *sets the feature toggle* — see
[§6.2](#62-apply-settings)):

| File | Needed when | Provides |
|---|---|---|
| `*_relationships.csv` | the session used relationships | `ReviewerEmail,RevieweeEmail,PairContextTag1..3,Status` pairs |
| `*_observers.csv` | the session used observers | `ObserverEmail,ObserverName,ObserverTag1,Status,CohortRule` |

**Completeness validation (the card's promise, enforced).** Before
creating anything, the analyzer runs the completeness checks of
[§3.3](#33-pre-flight-validation-mandatory). On any miss it rejects the
whole upload with a specific, actionable error and creates **no**
session — e.g.
*"Missing settings.csv — rehydrate needs the full extract set"* or
*"responses.csv is missing its expected 21-column header row"*. Filenames are matched by suffix
(`*_settings.csv` etc.), tolerating the `{code}_` prefix the extracts
emit and any operator renaming that preserves the suffix and does not
put `_by_instrument_` in the name (see Ignored files below).

**Ignored files.** The By-instrument CSVs, the two response metadata
CSVs, saved data-shape CSVs and `participant_tokens.csv` may be present
in the Zip-all bundle, and older bundles also carry `reviewer_stats.csv`,
`reviewee_stats.csv` and per-instrument `*_instrument_{N}.csv`. None is
**read** by rehydrate (each is derived from, or a cut of, the files
above); they are silently ignored, not errors. A By-instrument file is
ignored **by name** (`_by_instrument_` anywhere in it): it is named
`{code}_by_instrument_{slug}.csv` after the instrument's short label, and
one labelled `responses` or `Peer relationships` would otherwise end in a
file kind's suffix — for the optional relationships and observers files,
with no real file present to win. **Accepted limitation:** a session
whose code (in any case) contains `_by_instrument_`, or ends in
`_by_instrument` — the `{code}_` prefix supplies the final underscore —
has every file skipped, so rehydrate reports its files missing; renaming
them (keeping the suffix) clears it. A clear error on that rare code
beats a looser name rule that would misread a By-instrument file on an
ordinary renamed upload.

## 5. Naming and description

**Name.** Read the original name from the `session.name` row of
`settings.csv`. The rehydrated name is:

- `"<original name>_REHYD"` if no session with that exact name exists;
- otherwise `"<original name>_REHYD_1"`, `"_REHYD_2"`, … choosing the
  lowest free integer.

Collision is checked by exact-match against existing **session names the
operator owns** (`session_operators` for the caller). Names are **not**
unique in the schema (only `code` is — `review_session.py`), so this is a
service-level scan, mirroring how `session_clone` derives a unique *code*.
If appending the suffix would exceed the 255-char `name` limit, the base
is truncated to fit. Rehydrating an already-`_REHYD` session yields
`…_REHYD_REHYD` (literal rule; acceptable).

**Code.** The original `session.code` from `settings.csv` **cannot** be
reused — `sessions.code` has a unique index. Derive a fresh unique code
the way `session_clone._unique_code` does: `"<original code>-rehyd"`, then
`"-rehyd-2"`, … until free, with the original trimmed so the suffix always
fits the 64-char column.

**Description.** Take the original `session.description` and append a
provenance paragraph that states, succinctly, what was and wasn't brought
across:

```
[Rehydrated {YYYY-MM-DD} from an extract of "{original name}"
({original code}).
Restored: settings, reviewers, reviewees, observers, relationships,
assignments (regenerated), and submitted responses.
Not restored: invitations, email send history, and participant
results-acknowledgements.]
```

(The date is stamped by the caller, not inside any pure/deterministic
layer. The restored/not-restored split is grounded in
`spec/roundtrip_coverage.md`.)

## 6. Reconstruction pipeline

Order matters — responses key onto assignments, which key onto instruments
+ rosters, which key onto the applied settings. The whole pipeline runs as
one logical unit; on any failure the partially-built session is hard-deleted
so no half-rehydrated session survives ([§7](#7-atomicity-and-audit)).

### 6.1 Create the shell session

Parse `settings.csv` first to learn the original name/code, then create a
new **draft** via `sessions.create_session` with:

- `name` = the computed `_REHYD[_n]` name,
- `code` = the derived unique code,
- `description` = original + provenance note,
- `relationships_enabled` / `observers_enabled` = presence of the
  respective CSV ([§6.2](#62-apply-settings)).

`create_session` adds the owner `SessionOperator`, seeds a default
instrument (immediately replaced by the settings apply), and writes
`session.created`.

### 6.2 Apply settings

Call `session_config_io.apply_session_config(db, new_session, rows)` with
the parsed `settings.csv` rows, **after rewriting two rows**: replace the
`session.name` value with the `_REHYD` name and the `session.code` value
with the derived code. The shell already holds both, and `apply` fills
`name` and `code` only where the destination is blank
(`spec/csv_contracts.md` § *Settings CSV — apply precedence*), so the
rewrite is a guard: no path lets the extract's own name or code reach
the new session. `apply` rebuilds instruments (+ display/response
fields), session rule sets, email overrides, and data
shapes, and restores the per-instrument runtime flag
`accepting_responses`. Tag friendly
labels are rebuilt separately from the roster CSV headers when those files
import, not from `settings.csv`.

`relationships_enabled` / `observers_enabled` **and** the instrument
visibility policies are carried in `settings.csv` and restored by `apply`
— no rehydrate-specific handling
([prerequisite](#prerequisite-the-settings-round-trip-covers-visibility--toggles)).
**An older extract whose `settings.csv` carries neither still rehydrates:**
the shell session is created with the toggles inferred from *file
presence* (`relationships` / `observers` in the resolved set) before
`apply` runs, so a bundle with those rows overrides the inference and one
without keeps it; view policies fall back to defaults.

**A bundle carrying an illegal visibility cell fails here.**
`apply_session_config` validates each
`instruments[n].view_policies[<audience>].*` cell against the same table
the instrument card's visibility editor uses (`spec/visibility_policy.md` §3.1) and returns an
`ApplyError` naming the field. Rehydrate treats that like any other
settings failure — `RehydrateError("settings.csv failed to apply: …")`,
the whole rehydrate rolls back, and the operator gets the message. (An older extract's retired reviewer `summarized` released cell is read as off rather than failing, `spec/visibility_policy.md` §3.1.) An
extract taken from a session the editor authored cannot trip this: the
forbidden cells serialize as empty and parse back to "off".

**So does an extract carrying a fractional Min, Max or Step on an
`Integer` response field** (`spec/instruments.md`, the Bounds rules).
Band 2 keeps such a bound only on a field that already has responses,
so only an older session can carry one; the analysis step does not
catch it, and the rehydrate fails at this step with the import's
whole-number message.

**So does an older extract whose instruments use a rule set Band 1's
card can't show.** The import refuses a rule set an instrument uses
when its `rules_json` holds a rule the card can't show as stored, or
when its `combinator` is not `ALL_OF`, naming the rule set and the
instrument (`spec/csv_contracts.md` §3.3, phase 1), and the rehydrate
fails at this step like any other settings error. A rule set no
instrument uses imports as stored.

### 6.3 Import populations and regenerate assignments

1. **Reviewers / Reviewees / Observers** via `csv_imports.save_reviewers`
   / `save_reviewees` / `save_observers` (observers only if enabled). Same
   dedup rules as normal import: emails are stored as typed and compared
   case-insensitively; `reviewees` keep their `email_or_identifier`
   (non-email handles allowed).
   **Under `symmetric_review`** (applied with `settings.csv`, before any
   roster) `reviewees.csv` is not required by the pre-flight, which resolves
   `responses.csv`'s reviewee references against `reviewers.csv`. If
   present it is only scanned for readability, as every file in the set is
   ([§3](#3-entry-point-and-page)), and is not imported: not parsed as a roster, looked up or saved. The Reviewers save mirrors the
   reviewees (`spec/architecture.md`, "Symmetric review"), and the result's
   reviewee count is the reviewers'.

   **Directory resolution.** An extract carries no directory binding
   (the roster CSVs hold only the address as written), so a rehydrate
   resolves the rebuilt rosters as an import does
   (`spec/csv_contracts.md` §3.1, *Directory resolution*): all three
   rosters are parsed first, then their addresses looked up in one lookup
   under one budget through the operator's delegated Graph token
   (`rehydrate_session(directory=...)`). Each roster's `*.imported`
   event records its `directory_*` counts. Without this the rebuilt
   session would match everyone by mail alone. `None` (no delegated
   token) checks nothing, and every row matches by mail. **An expired
   token** (Graph's `unauthorized`) raises
   `RehydrateSignInStopped`: nothing is created, as for any
   failure ([§7](#7-atomicity-and-audit)), but the page keeps the stash
   and its token and asks to renew the sign-in and rehydrate again
   (`spec/setup_pages.md` "The Upload card's renew ask").

   **The cross-roster identity check does not run here**: this step
   calls the `save_*` functions directly, while the check sits on the
   import routes. The rehydrated session can hold a conflicting pair,
   but only one its source already held, and the
   `*.cross_roster_identity` Validate rules report it there
   (`guide/deferred_consolidated.md`).
2. **Relationships** (if enabled) via `relationships.save_relationships`,
   resolving emails against the just-imported rosters.
3. **Assignments** — regenerate from the imported rule sets via
   `assignments.replace_assignments`, the path Generate uses (deterministic given seed + rules
   + populations, so it reproduces the original assignment graph for
   rule-driven sessions). **This is the only step that creates assignment
   rows.** Loading responses never adds one: assignments are only ever
   generated (`spec/assignments.md`), so a pair the rules did not produce
   has no legitimate row to carry a response and the response is dropped
   instead ([§6.4](#64-load-responses)).

### 6.4 Load responses

Responses are the one facet with no other import path;
`app/services/extracts/responses_import.py` carries it —
`parse_responses_csv` + `load_responses`. For each data row, resolve
identity to the newly-created PKs and insert a `Response`:

- **Reviewer** ← `ReviewerEmail` (matched case-insensitively) → new `Reviewer.id`.
- **Instrument** ← `InstrumentShortLabel` (primary key for the match),
  falling back to the positional `InstrumentName` = `instrument_{n}` →
  the n-th instrument by `(order, id)`. Short labels need not be unique
  (`spec/settings_inventory.md` §10): a label two instruments share
  matches neither, and the positional key settles the row.
- **Response field** ← `(instrument, FieldKey)` →
  `InstrumentResponseField.id` (unique `(instrument_id, field_key)`).
- **Per-reviewee rows** (`InstrumentFlavour = per-reviewee`) — **Reviewee**
  ← `RevieweeEmail` (matched case-insensitively, or the identifier); **Assignment** ←
  `(reviewer, reviewee, instrument)`, **resolved, never created**. A pair
  step 3 did not generate drops the row.
- **Insert** `Response(assignment_id, response_field_id, value=Value,
  saved_at=parse(SavedAt), submitted_at=parse(SubmittedAt),
  version=Version)`, respecting the unique `(assignment_id,
  response_field_id)` constraint. `Value` maps straight to the `Text`
  column (empty cell → `NULL`; no type coercion).

**Every row has exactly two outcomes: loaded, or dropped with a reason.**
A row is dropped when any identity above fails to resolve (unknown
reviewer, instrument, response field or reviewee), when `SavedAt` will not
parse, when a group-scoped row's identity matches no group or the group
has no member assignments, or when the pair exists on the roster but
generation did not produce an assignment for it. A row is also dropped
when it answers a governed field whose branch the parent field's
imported answer closes ("its branch is closed by the parent field's
answer") — reported once per row even when a group row fanned out.
A non-blank row with fewer cells than the 21-column header is dropped
as `row has N of 21 columns`; a blank row is not a row. Nothing is
created to make a row fit.

`ResponseLoadResult.dropped` carries each dropped row with its reason, and
`serialize_dropped_responses` renders the set as a CSV: the responses
extract's own 21-column header plus a trailing `DropReason`, so the file
sits under the column names it arrived with and diffs against the upload.
The header is emitted even when nothing was dropped. Rows keep the width
the header promises — short rows padded, over-long rows truncated — so a
reader parsing it as a table never sees a shifted column.

`session.rehydrated` records the drop count in `counts.responses_dropped`.

**Group-scoped instruments — fan-out.** The export **collapses** a
group-scoped instrument's per-member Response rows to *one row per group*:
`RevieweeEmail` is empty and the group identity is composed into
`RevieweeName` (e.g. `"Team A (Ana, Bo)"`), with
`InstrumentFlavour = group-scoped`. So a group row is **fanned back out**
to every member assignment of the matching group. The group is matched by
**reusing the exporter's own identity computation**
(`responses_extract._group_export_index`) on the reconstructed session —
so the import identity is byte-identical to what the export composed — then
the value is written to each member assignment's `Response`. A row naming
the group by its tag values alone (`"Team A"`), as a file exported before
2026-10-07 may when the instrument's Name was hidden, also matches,
wherever that label names one group and is not another group's composed
identity; otherwise it is dropped as unmatched. (This is why
the responses round-trip needs the assignments regenerated first: the
member assignments are the fan-out targets.)

**Format.** `responses.csv` is a field-dictionary **preamble** (per
instrument: an `instrument_{n}` row then `(field_key, help_text)` rows), a
blank row, then the single 21-column header, then one data table. The
parser streams to the header, then reads data rows; the
`InstrumentShortLabel` column (positional `InstrumentName` fallback) is the
durable instrument key.

**Scale.** `responses.csv` for a large session (e.g. 1,500 reviewers) far
exceeds the roster importer's `MAX_ROWS = 5000` / `MAX_BYTES = 1 MiB`
caps (`csv_imports/`). The responses parser therefore **does not** reuse
those limits, because reusing `csv_imports`' guard rails here would
silently truncate real data. What ships is unbounded and in memory:
`parse_responses_csv` decodes the whole file into a list of rows, and
`load_responses` stages every row and flushes once at the end, with no
row or byte cap of its own. A streaming parser with batched inserts and
its own, higher bound is deferred with the rest of the incomplete
feature (`guide/deferred_consolidated.md`, "Rehydrate is incomplete and
not exposed").

### 6.5 Land the session

Leave the session in **`draft`** — assignments are generated
([§6.3](#63-import-populations-and-regenerate-assignments)) and all data is
loaded, but the session is **not activated** ([§8](#8-target-lifecycle-state)) —
and write the `session.rehydrated` audit event.

### 6.6 Report what could not be placed

A commit that placed every response redirects to the new session's Home
(`303`, `?rehydrated=1`). A commit that dropped rows **does not redirect**
— it re-renders the Rehydrate page with an outcome card naming the count,
a link to the new session, and a **download of the dropped-responses
CSV**.

The divergence is the point. A `303` cannot carry a file, and a count
alone cannot tell an operator *which* responses did not survive, so the
flow stops where the loss happened rather than handing them a number on
the way past. The session is still created: a drop is a report, not a
failure.

The CSV rides the same operator-scoped, TTL-bounded stash as the
Validate → Commit hand-off (`rehydrate_stash`), served by
`GET /operator/sessions/rehydrate/dropped.csv?token=…`. Because the stash
is scoped to the operator who created it, another operator's token reads
as **absent** rather than as a refusal, and a link kept past the TTL
simply expires — the route 404s in both cases, and is gated by
`rehydrate_enabled` like every other rehydrate route.

## 7. Atomicity and audit

- **All-or-nothing.** If any step fails (bad file, unresolvable identity,
  constraint violation), roll back and **hard-delete** the new session
  (`sessions.delete_session`) so the lobby never shows a half-built
  rehydrated session. Report the failing step to the operator.
- **Audit.** Emit one `session.rehydrated` event on success carrying a
  `counts` payload and a `context` recording the original name + code from
  the extract. The counts are `reviewers`, `reviewees`, `responses` and
  `responses_dropped` — the last being the one an operator acts on, since
  a rehydrate that silently loses rows looks identical to one that does
  not. `refs` is not carried: `EVENT_SCHEMAS` admits only `counts` and
  `context` for this event type. Register `session.rehydrated` in
  `EVENT_SCHEMAS` (the strict-mode test gate rejects unregistered emitters
  — see `CLAUDE.md` "Audit events").

## 8. Target lifecycle state

The rehydrated session lands in **`draft`**, with **all assignments
generated** ([§6.3](#63-import-populations-and-regenerate-assignments)) and
all response data loaded, but **not activated**. The operator reviews the
rebuilt session and runs Validate → Activate themselves when ready.

Rationale for not auto-activating: `activate_session` has real gates (a
clean `ReadinessReport`, acknowledged warnings) that a rehydrate shouldn't
silently bypass, and activation force-flips **every** instrument to
`accepting_responses=True` — which would *re-open* a previously-closed
session for new input and overwrite the per-instrument runtime flags that
[§6.2](#62-apply-settings) just restored. A rehydrated draft with fully
generated assignments and loaded data is completely viewable and operable;
activation stays a deliberate, separate operator gesture.

## 9. Limitations and known gaps

Stated plainly so the card copy and the PR description stay honest:

- **Visibility policies + feature toggles** (`instrument_view_policies`,
  `relationships_enabled`, `observers_enabled`) round-trip through
  `settings.csv` via the
  [prerequisite](#prerequisite-the-settings-round-trip-covers-visibility--toggles),
  a hard dependency of rehydrate — so these are not gaps. An extract
  whose `settings.csv` predates that carrier falls back to default view
  policies and presence-inferred toggles ([§6.2](#62-apply-settings)).
- **Manual per-pair assignment overrides don't round-trip**
  (`spec/roundtrip_coverage.md`). A pair the operator hand-toggled via the
  Assignments page's bulk Activate / Inactivate (the `Assignment.include`
  flag) is captured by no export, and regenerating assignments recomputes
  `include` from the session and roster state, discarding the override. Rehydrate creates no assignment for such a
  pair, so a response belonging to one is **dropped and reported**
  ([§6.4](#64-load-responses)) rather than silently given a fabricated
  home; an *empty-but-included* manual assignment won't reappear either.
- **An instrument whose links were never set generates nothing**:
  there is no Full Matrix default. An extract whose
  `settings.csv` leaves an instrument's `band1_touched_links` empty —
  one from a session that ran on that default — rehydrates with no
  assignments for it, so its responses are **dropped and reported**
  ([§6.4](#64-load-responses)) like any other unplaced row.
- **The gate is a judgement, not an open defect.** Every response a
  legitimate assignment can carry is loaded; every other row is dropped
  with a reason, counted in the audit event, and handed to the operator
  as a CSV ([§6.4](#64-load-responses),
  [§6.6](#66-report-what-could-not-be-placed)). `rehydrate_enabled`
  stays **false** because the pipeline has not run on real data and not
  every detail is settled; opening it is a deliberate act.
- **Observer cohort rules round-trip, so rehydrate must keep them** —
  not a gap. The observers CSV carries a `CohortRule` column (compact
  JSON) alongside `ObserverEmail` / `ObserverName` / `ObserverTag1` /
  `Status`, re-validated through `CohortRuleSet` on import, so a
  rehydrated observer keeps its cohort scoping (`spec/csv_contracts.md`
  §3.2b).
- **Not restored** (confirmed): invitations, email-outbox send history,
  `Reviewee.results_acknowledged_at`, and participant anonymization tokens
  (regenerated fresh for the new session, so they won't match the original
  `participant_tokens.csv`). These match `session_clone`'s existing
  exclusions and are acceptable for a working copy — and are the basis of
  the [description note](#5-naming-and-description)'s "not restored" line.
- **A session code containing `_by_instrument_`, or ending in
  `_by_instrument`, can't be rehydrated from its files as named**: they
  are skipped as By-instrument CSVs and reported missing until renamed
  (Ignored files, [§4](#4-required-file-set)).
- **A free-text answer longer than 131,072 characters can't be
  rehydrated.** A String field with no maximum stores any length and the
  responses extract writes it out, but the `csv` module refuses a cell
  that long, so the set is refused ([§3.3](#33-pre-flight-validation-mandatory)).
  Raising the parser's limit or capping answers is declined while
  Rehydrate stays disabled.
- **Group-scoped instruments / self-reviews** reconstruct correctly as
  long as the rule sets + `group_kind` in `settings.csv` regenerate the
  same graph. Where they do not, the affected responses are dropped and
  reported — there is no backfill to absorb a residual pair.

## 10. References

- Extract surfaces: `app/web/routes_operator/_extracts.py`,
  `app/services/extracts/` (`responses_extract.py`, `reviewers_extract.py`,
  `reviewees_extract.py`, `relationships_extract.py`, `observers_extract.py`,
  `zip_bundle.py`).
- Config round-trip: `app/services/session_config_io/`
  (`_serialize.py`, `_apply.py`, `_rows.py`).
- Roster import: `app/services/csv_imports/`,
  `app/services/relationships.py`.
- Create / clone / lifecycle: `app/services/sessions.py`,
  `app/services/session_clone.py`, `app/services/session_lifecycle.py`.
- Assignments: `app/services/assignments/` + `spec/assignments.md`.
- Round-trip coverage matrix: `spec/roundtrip_coverage.md` (what survives
  export→import today, and the gaps this spec depends on closing).
- Lobby / entry UI: `spec/sessions_overview.md`,
  `app/web/templates/operator/sessions_list.html` (the Filter-card button
  row that gains `Rehydrate`), `app/web/routes_operator/_session_home.py`
  (the `/operator/sessions/new` page whose chrome the rehydrate page
  mirrors).
- Validate-page vocabulary (findings / severity chips reused by the
  full-width output card): `spec/validate_page.md`.
