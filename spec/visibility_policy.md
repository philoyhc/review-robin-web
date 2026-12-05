# Response visibility policy

Per-instrument, per-audience grants controlling **who** can see this instrument's responses, **in what form**, and **during which window**. The schema lives on `instrument_view_policies`; the resolver consumes one row per (instrument, audience) pair at view time (no materialisation onto `assignments`).

This spec is the operator-facing functional contract. The cross-cutting participant-model design lives in `guide/archive/participant_model_upgrade.md`; the per-page operator UI sits in `spec/instruments.md` (Band 2's visibility card).

## Scope of this policy — strictly per-pair flow

The visibility policy governs **the information flow from reviewers to the reviewees they are reviewing** (and the mirrors of that flow back to the reviewer themselves and out to the relevant observers). It is deliberately **not** a mechanism for surfacing cross-cohort summaries — e.g. *"every reviewer sees the cohort-wide average of every instrument, anonymised"*. That kind of cohort-aggregate publication belongs to a separate, future mechanism: an **Operator- or Observer-published report** that someone with cohort-wide standing explicitly makes available to one or more audiences.

Keeping the two mechanisms separate avoids loading the per-instrument audience policy with cohort-aggregate semantics it isn't shaped for (e.g. a reviewer who reviewed only Alice would otherwise need to see *"summarised across all reviewees"* they have no pairwise connection to). The pairwise flow is small and local; the resolver can be implemented cleanly against each `(reviewer, reviewee)` edge. Cohort-aggregate publication is a separate slice if and when it lands — design rationale in `guide/archive/participant_model_upgrade.md` §3.3.

A corollary: the **Reviewer scope is strictly self-only** in this policy table (§1.1). A future operator-level "Self only / All peers" toggle is sketched as **S13** in `guide/archive/participant_model_upgrade.md` Appendix A — parked, not actively in design, because the same use case is more likely to be served by an Operator- or Observer-published report instead.

---

## 1. Audiences

Three audiences are configurable per instrument. The **operator** is not a configurable audience — the operator always sees everything, identified and per-line. That is the baseline, not a policy.

| Audience | Stored as |
|---|---|
| Peer reviewer (reviewers viewing their own work + peers') | `audience = "peer_reviewer"` |
| Reviewee | `audience = "reviewee"` |
| Observer | `audience = "observer"` |

### 1.1 Audience scope

The audience name implies a **scope rule** the resolver applies in addition to the policy lookup. Scope is intrinsic to the audience identity; the schema does not store it.

| Audience | Scope of "responses they may see" |
|---|---|
| Peer reviewer | The reviewer's **own** submitted responses on this instrument — **never** responses keyed in by another reviewer. The stored name `peer_reviewer` is wider than the grant it names: the policy governs a reviewer viewing **their own** work post-submit / across pages of the review, never a peer's. |
| Reviewee | Responses **about this reviewee** — or about a group this reviewee is a member of, for group-scoped instruments. Never about another reviewee or another group. |
| Observer | Responses on instruments granted to observers, within the observer's own **cohort rule** (`app/services/observer_cohort.py`): an observer with no rule sees no one. The grant is per instrument and applies to every observer; which observer sees which instruments is not configurable (instrument scoping inside the cohort rule is deferred, `guide/deferred_consolidated.md`). Observers are the only audience whose grant spans reviewer–reviewee pairs they are not part of. |

---

## 2. Form axes (what they see)

Two orthogonal columns on `instrument_view_policies` encode the form:

| Column | Values |
|---|---|
| `granularity` | `row` (each reviewer's response shown as its own line) / `aggregated` (summarised across reviewers) |
| `identification` | `identified` (reviewer name shown) / `deidentified` (reviewer name hidden) |

Of the four combinations, three are coherent for participant audiences and one is reserved as incoherent:

| Operator-facing mode | granularity | identification | Notes |
|---|---|---|---|
| **Raw** | `row` | `identified` | Each reviewer's response, attributed. |
| **Anonymized** | `row` | `deidentified` | Each reviewer's response, attribution stripped. |
| **Summarized** | `aggregated` | `deidentified` | Per-data-type aggregate stats; no individual rows. |
| *(reserved)* | `aggregated` | `identified` | Incoherent — "averaging Alice" isn't a thing. The service rejects this combination. |

### 2.1 Per-data-type "Summarized" semantics

"Summarized" needs a per-data-type interpretation:

| Data type | Summarized rendering |
|---|---|
| Integer / Decimal | Average, Median, Min, Max, (based on N responses). Em-dash placeholders at zero responses. |
| List (enum) | Per-choice frequency with percentage, e.g. `A: 2 (33.3%)`. Every declared option surfaces including zeros. |
| String (free-text) | Total length (characters) + Average length (characters), (based on N responses). Em-dash placeholders at zero responses. Also the fallback for unrecognised data types. |

The policy row carries `aggregated` regardless of data type. The per-type rendering lives in `app/web/views/_reviewee_results.py::summarize_field` (for the reviewee surface and the observer collation stats rows) and the corresponding template branches in `reviewer/results.html` + `reviewer/_collation_field_cell.html`. The Reviewee / Observer surfaces present the same per-type aggregate shapes.

### 2.2 Peer reviewer special case

The peer-reviewer audience is constrained per window:

| Window | Allowed modes |
|---|---|
| Session ongoing (`while_ongoing`) | **Raw only** — the baseline self-view-during-session guarantee. The editor renders this cell as a static "Raw responses" pill; the operator cannot turn it off. |
| Responses released (`after_release`) | `None` (off) / **Raw**. The reviewer either sees nothing or their own raw submissions, read-only (no recall / resubmit). |

`Anonymized` (row + deidentified) is **not** offered for peer reviewers — anonymizing one's own work against oneself is incoherent. Nor is `Summarized` (aggregated + deidentified): there is no reviewer-facing summary view for it to open. A settings CSV that carries a reviewer `summarized` "Responses released" cell imports it as off (§3.1). The scope rule (§1.1) still holds: the reviewer's grant covers only responses they themselves keyed in.

**Where the reviewer cells are read.** Once an instrument stops
accepting, the review surface, the summary page and its CSV show the
reviewer's own saved values only as this policy allows
(`visibility_policies.reviewer_sees_own_responses`): always while the
review is ongoing (`ready` and before its end, `session_lifecycle.is_ongoing`,
§3), likewise for a reviewer whose own End is running (below), inside the
release window only for a Raw "Responses released" cell,
and never once the session is archived. A `ready` session past its end,
before the close runs, shows nothing.
`spec/reviewer-surface.md` "Lifecycle gating" carries the table.

**A reviewer's own End** (`spec/lifecycle.md` §4.1) opens the `while_ongoing`
window for that reviewer alone: `reviewer_sees_own_responses(...,
reviewer=)` answers `True` while `session_lifecycle.reviewer_end_open` does
(the session is `expired` and their End, as it counts, is ahead), so they
read back what they can still edit. The window is not the session's: every
other reviewer, and every observer and reviewee grant, follows the session,
which stays closed (`is_ongoing` is unchanged). The reviewer cell stays
Raw by rule.

**A reviewer closed early** (`reviewers.closed_early_at`, `spec/lifecycle.md`
§4.1) does not take the session's `while_ongoing` window for their own
read-back: `reviewer_sees_own_responses` skips the `is_ongoing` branch for
them. While the session is `ready` they read nothing back; once it is
`expired` they follow the release window like anyone else. `is_ongoing` is
unchanged for every other reader.

---

## 3. Window axis (when they see)

**No column stores the window.** It is carried by the two per-window
`(granularity, identification)` pairs: a pair that decodes to a mode is a
grant in that window, NULL in both members is "off". The table below
defines what each window *means*, which the pairs do not restate; read
`while_ongoing` / `after_release` as the names of the two pairs, and
`throughout` as "both pairs set" rather than as a stored value.

| Window | What it means |
|---|---|
| `while_ongoing` | **`session_lifecycle.is_ongoing`** — `sessions.status = "ready"` **and** the review's end, if any, has not passed. The end is End, or with no End, Release responses from (`review_end`). The window is Start to the end itself, checked at read time on every page: the end also closes the session (`observe_deadline`, `ready → expired`), but that runs on the clock's next pass or the next request, and visibility does not wait for it. With neither End nor Release from set the window runs until the operator closes the session from the Workflow card. |
| `after_release` | **`sessions.status = "expired"`** AND `[sessions.responses_release_at, sessions.responses_release_until)`. The Release-responses window authored on Create New Session / Session Home's Session details card; the Release-now / Stop-release buttons write the same columns. The closed-session half of the condition is load-bearing — §3.2 carries why. |
| `throughout` | Union of `while_ongoing` and `after_release` — viewable in either window. Not a stored value: it is both pairs set. Useful when the operator wants results visible during the review *and* after release without authoring two grants. |
| `always` | **Reserved**, and not authorable — no pair encodes it. Viewing irrespective of window is the operator's baseline, and the operator is not a row in this table. |

### 3.1 Per-cell valid modes

Each `(audience, window)` cell accepts only these modes. `None` means
"off in this window" and is stored as NULL in both members of the pair.

**The table is derived, not transcribed** — it is
`_PER_CELL_VALID_MODES` in `app/services/visibility_policies.py`, the
constant both writers read.
`tests/unit/test_doc_conventions.py` parses it — audiences from the row
labels, windows from the column headers, modes from the backticked
tokens in each cell — and fails if it disagrees with
`_PER_CELL_VALID_MODES`. Edit the constant and this table goes red until
it is corrected; edit the table wrongly and it goes red immediately. The
prose around the values is free text and is not checked, so keep the
cells' backticked mode names intact when rewording.

| Audience | `while_ongoing` | `after_release` |
|---|---|---|
| `peer_reviewer` | `raw` only — a reviewer sees their own work in full while writing it. | `None` or `raw`. |
| `reviewee` | **`None` only.** A reviewee may never read responses while the review is running: the two windows mean literally *as data is coming in* and *after the review has closed*, and the second is the only one that is theirs. | `None`, `raw`, `anonymized`, `summarized`. No default: an instrument starts with no row, so this cell is off until the operator opts in (§4.1). |
| `observer` | `None` or `summarized`. Raw / Anonymized rows are gated on `after_release` — per-row downloads during a live session carry an unfinished-data risk the summary view dodges. | `None`, `raw`, `anonymized`, `summarized`. |

**Both writers enforce it, and both must.** The instrument's visibility
editor refuses an illegal cell in `upsert_policy` → `_validate_per_window`; the
**Settings-CSV import** refuses it in the parse phase
(`session_config_io/_apply_parse._view_policy_cell_errors`), naming the
field and the legal modes, before any row is written. One exception
runs first: an older bundle may carry a reviewer `summarized`
"Responses released" cell, and the import reads it as off (`_drop_retired_view_policy_modes`, §2.2). Checking the
vocabulary is not enough on the import path: a value can be one of `row`
/ `aggregated` / `identified` / `deidentified` and still be illegal in
the cell it lands in. A hand-edited or hand-built bundle can carry such
a cell; the import names it, where the database would only refuse the
write as an `IntegrityError` (`ck_view_policy_cell`, below).
Rehydrate applies its settings bundle through the same call and inherits
the check, and so do Replicate and Duplicate session, which copy the
grid through it (`spec/roundtrip_coverage.md`).

Two shapes that are not modes are refused by the same pass, each with
its own message: a **half-set** cell (one member of the pair set, the
other empty), which would otherwise read as "off"; and the
**reserved-incoherent** `aggregated` + `identified` pair.

**Stored rows obey it too.** Every stored row passes both writers, so
an Instrument card's Save or a Settings re-import never meets one it
refuses. No access check reads the reviewer's *Session ongoing* cell —
the reviewer sees their own answers while the session is ongoing
regardless — but the reviewer surface's transparency table shows
`Raw responses` there, as the editor does.

**The database enforces it.** `instrument_view_policies` carries the
CHECK constraint `ck_view_policy_cell` (migration `e5c1a9d3b7f2`,
`app/db/models/instrument_view_policy.py`): a row is stored only if its
audience is one of the three and each window's pair is off or a mode
this table allows in that cell. Half-set and reserved-incoherent pairs
fail it too. So a cell the two writers refuse cannot be stored by any
other path either, present or future. Such a write is a bug in the path
that skipped the validator, and it fails loudly as an `IntegrityError`.
`tests/db/test_view_policy_cell_constraint.py` inserts every audience ×
pair × pair combination and requires the database to accept exactly
what `_PER_CELL_VALID_MODES` accepts, so the two statements of the rule
cannot drift. Because nothing can store an
illegal cell, nothing has to look for one after the fact. The cell
that matters most is an observer `raw` / `anonymized` grant on
`while_ongoing`, which would let an observer read individual responses
while the review is running. The readers' tolerance of a corrupt row
(`decode_pair_to_mode` reads one as off) stays as cheap defense.

### 3.2 Anchor-null inertness

The `after_release` and `throughout` windows depend on `responses_release_at`. When the anchor is `NULL`, the §8.2.2 anchor-null rule applies — the after-release half is treated as "no scheduled fire". Per the view-time predicate:

> *Release window is open* ⇔ **`sessions.status = "expired"`** AND `responses_release_at IS NOT NULL` AND `now() ≥ responses_release_at` AND (`responses_release_until IS NULL` OR `now() < responses_release_until`).

A policy whose `after_release` pair is set while `responses_release_at` is NULL is **inert** — the resolver returns "not viewable" until the operator sets the anchor. Saving the policy without an anchor is allowed and harmless.

**The session must have closed.** The two windows mean literally *as data is coming in* and *after the review has closed*, so responses are released **because the session is over**. Visibility exists only in these two windows: past End a reviewer no longer reads back their own answers except through a release window that grants them, and a closed session releases on the operator's Workflow card or, when Release from was set beforehand, unattended at that moment. The Workflow card gates both Release and Stop-release on `is_expired`, but the predicate must carry the lifecycle condition itself, because every path that writes the anchors without that button would otherwise open a window the UI never offers:

- an anchor **backdated** on the Session details card or Quick Setup, where `parse_and_validate_responses_release_at` deliberately applies no lead-time floor, would open the window on a `draft` session; and
- **`revert_session_to_draft`** (`expired` → `draft`) does not clear the anchor, so a session the operator had *withdrawn* would go on showing released responses to every non-operator audience — and an operator who reverts to draft believes the session is back to before activation.

The anchor is deliberately **left in place** across a revert rather than cleared. It simply goes inert, so re-closing the session re-opens the window on the schedule the operator originally set — which is what "release at time T" should mean.

**Where the rule lives.** In `session_lifecycle.is_response_release_window_open`. The import and apply-config paths also write these columns and are not guarded: on a session in setup the anchor they write stays inert until the session closes. The Workflow card's two actions are the exception: `release_responses_now` and `stop_responses_release` refuse any session that is not `expired` (`not_expired`), since on a `ready` session with no End a Release-from stamped now would be the review's end and close it (`spec/lifecycle.md` §4), and a Release-until stamped early would shut a window scheduled for later.

### 3.3 Archive overrides

When `sessions.status = "archived"`, the resolver treats every per-window pair as `(NULL, NULL)` ≡ off for every non-operator audience regardless of window state. No schema change — pure view-time gate. Mirrors how archive retires a session out of reviewer reach today.

**Enforced at each reader, deliberately.** The rule already holds *arithmetically*: `while_ongoing` requires `ready` and `after_release` requires `expired`, and an archived session is neither, so no grant resolves for any audience without anything checking `is_archived` at all. Ahead of every reader, the reviewer, reviewee and observer participant gates refuse an archived session with a 404 (`spec/role_landing_and_visibility.md` §4), so no participant page or CSV runs at all. Every reader nonetheless short-circuits on `is_archived` before touching the policy: `_reviewee_results.py`, `_observer_collation.py`, `visibility_policies.observer_has_current_grant` (the observer half of `/me`'s "Available"), `visibility_policies.reviewee_has_current_grant` (the `/results` gate) and `visibility_policies.reviewer_sees_own_responses` (the reviewer's own read-back, pinned by `tests/unit/test_reviewer_sees_own_responses.py`). The redundancy is the point — otherwise this section describes an *emergent* property of two lifecycle predicates rather than a rule the views enforce, and relaxing either predicate would silently reopen archived sessions to non-operators. `tests/unit/test_observer_archive_short_circuit.py` pins that by simulating exactly such a relaxation. For the CSV, which has no reader-level short-circuit, `tests/integration/test_observer_collation_body.py::test_collation_csv_archive_guard_holds_if_a_window_predicate_relaxes` simulates the same relaxation and shows the observer gate's 404 holding.

### 3.4 Linked sessions

A session linked to another application (`ReviewSession.linked_app`, `app/services/linked_apps.py`) leaves results to that application: its profile turns the release window off. `is_response_release_window_open` is False on it whatever the anchors say, so no `after_release` grant resolves for any audience and the reviewee `/results` gate never passes; observers are off (`require_observer_in_session` 404s). The visibility card reads **See in {application}** in the *Responses released* column for the reviewer and reviewee rows, in the operator's editor (fixed, not cycled) and on the reviewer's card alike, and drops the observers row; *Session ongoing* is unchanged. Stored modes are kept, unread, so Unlink restores them.

---

## 4. Storage shape

```
instrument_view_policies
  id              PK
  instrument_id   FK -> instruments.id    (indexed, NOT NULL)
  audience        String(16)  NOT NULL    'reviewee' | 'peer_reviewer' | 'observer'

  -- Per-window mode pairs. NULL in both members ≡ "off in this
  -- window". (aggregated, identified) is the reserved-incoherent
  -- combo and rejected by the service and by ck_view_policy_cell.
  while_ongoing_granularity     String(16)  NULL  'row' | 'aggregated' | NULL
  while_ongoing_identification  String(16)  NULL  'identified' | 'deidentified' | NULL
  after_release_granularity     String(16)  NULL  'row' | 'aggregated' | NULL
  after_release_identification  String(16)  NULL  'identified' | 'deidentified' | NULL

  -- How much of the reviewer a Raw released view names (see below).
  after_release_reviewer_identity  String(24)  NULL  'name' | 'name_email' | 'name_email_profile' | NULL

  created_at      DateTime(tz) NOT NULL
  updated_at      DateTime(tz) NOT NULL
  UNIQUE (instrument_id, audience)
  CHECK ck_view_policy_cell  -- the per-cell rule, §3.1
```

- One row per (instrument, audience). Upserts cover both the create and update cases.
- Reviewee and observer rows with both windows off (all four pair columns NULL) persist; the resolver reads them as off. A `peer_reviewer` row always carries Raw while ongoing (§3.1), so it is never off in both.
- **Reviewer-identity level** (`after_release_reviewer_identity`; Alembic `b7e3d91a4c62`). How much of the reviewer a Raw released view names: `name`, `name_email` or `name_email_profile` (the reviewer's `ProfileLink`). `NULL` reads as `name_email`, which is Raw as it was before the level existed. Only the `reviewee` and `observer` rows carry it; a level on `peer_reviewer` is refused (`validate_reviewer_identity`, `invalid_reviewer_identity`), since a reviewer reading their own work is identified to no one. Only **Raw** reads it; `Anonymized` and `Summarized` never do. A stored level is kept when the cell's mode changes, so cycling back to Raw restores it. `upsert_policy` leaves the stored level alone unless a value is passed; the card's Save passes the level when its form carries one (absent input keeps, empty clears). The Settings CSV, Replicate and Duplicate carry it. What each reader shows per level: `spec/participant_model.md`; the control: `spec/instruments.md` § *Visibility card*.
- There is no `observer_tag` column. An older settings CSV that still carries `…view_policies[observer].observer_tag` imports the row with that value dropped.

### 4.1 Default state

Default on instrument create: no rows. Resolver treats a missing row as "off in both windows" — instrument is invisible to that audience. The operator opts each audience in deliberately on the instrument's visibility editor. **`peer_reviewer` while ongoing is the one cell a missing row does not turn off:** it is `raw` by rule (§2.2), so with no row the reviewer still reads back their own answers while the session is ongoing (`reviewer_sees_own_responses`), and the editor and the transparency card show Raw there (`_BAND3_VISIBILITY_DEFAULTS`, `app/web/views/_instruments.py`). **Replicate and Duplicate session are the exceptions to "no rows":** each copied instrument starts with its source's rows, written through the same `upsert_policy` writer, so each is checked against the per-cell rule and audited as in §5 (`spec/instruments.md` "Replicate semantics").

---

## 5. Audit

Every write emits `instrument.view_policy_set` per the canonical envelope (changes + refs). One event per (instrument, audience) row touched in a single save:

- `payload = audit.changes({field: [old, new], ...})` — every field that actually changed.
- `refs = {"instrument_id": …, "policy_id": …}`.
- `session = …`.

A no-op save (operator clicked Save with no changes) emits nothing.

---

## 6. Where this is wired

| Surface | What carries it |
|---|---|
| Persistence | `app/services/visibility_policies.py` — mode encoder / decoder, per-audience vocabulary, `upsert_policy`, `upsert_many`. `app/db/models/instrument_view_policy.py` — the `ck_view_policy_cell` constraint (§3.1). |
| Band 2's "Who can see what you wrote" card | One card, in Band 2's intro, in the column the instrument's `intro_layout` gives it (`spec/reviewer-surface.md`, "Intro and help cards"), is both the preview and the editor (`spec/instruments.md` § *Visibility card*). Locked, it renders `band2_preview_visibility_rows_by_instrument` (`build_reviewer_visibility_rows`, same rows as the reviewer surface's `visibility_rows`) — two rows, Observers omitted, each mode a display-only `pill pill-count`, as on the reviewer surface, and after a Raw Reviewees cell a second one naming the reviewer-identity level (§4). Unlocked, the chip table renders hidden inputs that hitch on the card's main Save form (`form="dfsave-<id>"`), from `band3_visibility_by_instrument`; both the consolidated `POST /operator/sessions/{id}/instruments/{instrument_id}/save` and its no-JS `/fields/save` fallback read them and call `upsert_many`, so there is no standalone visibility submit to keep in step. A cycle chip (`newModelCycleVisibilityCell`) repaints the locked table's matching cell live on click, so an unsaved edit shows there before Save; Cancel's discard reload restores the saved state. |
| Reviewer-surface transparency card | `views.build_reviewer_visibility_rows` (in `app/web/views/_instruments.py`) + a read-only "Who can see what you wrote" card in each per-instrument intro, in the column the instrument's `intro_layout` gives it (`.rs-intro-columns`; `spec/reviewer-surface.md`, "Intro and help cards") on `review_surface.html`. Two rows (You / Reviewees; Observers omitted) × two windows, with the persisted mode labels (Raw responses / Anonymized responses / Anonymized summaries / Not shown), each a display-only `pill pill-count`; after a Raw Reviewees cell a second pill names the reviewer-identity level (§4). |
| Resolver | `app/services/visibility_policies.py::resolve_mode` decodes one `(instrument, audience)` row to a mode for the two window flags its caller passes (`after_release` wins when both are open and it grants). It applies no scope: the callers work out which windows are open, short-circuit on archive (§3.3) and scope the rows — the reviewee to their own assignments, the observer to their cohort (`app/services/observer_cohort.py`). |
| Reviewer's own read-back | `visibility_policies.reviewer_sees_own_responses` over `peer_reviewer_policies`, applied per instrument by the review surface (`routes_reviewer/_surface/_context.py`), the summary page (`views/_reviewer_summary.py`) and the summary CSV (`extracts/responses_extract.py`). Raw shows, off hides, nothing once archived (§2.2). |
| Reviewee `/results` body | `build_reviewee_results_context` renders the raw / anonymized / summarized modes, plus the Acknowledge card at the foot of the page. |
| Observer `/collation` body | The per-instrument 3-row table (Row 1 distinct-reviewer headcount + shared aggregate over the in-cohort assignment pool / Row 2 distinct-reviewee headcount + same aggregate / Row 3 conditional CSV download), scoped to the observer's cohort. Identification mode follows Band 3 (`raw` / `anonymized`); `summarized` returns no per-row download. A cohort that takes in no assignment on the instrument, in any mode, gets no table and no download (the CSV route would answer 404), only a line saying there is nothing to download. |

---

## Cross-references

- `guide/archive/participant_model_upgrade.md` §3.3 — design rationale + the audience-scope table.
- `guide/archive/participant_model_upgrade.md` Appendix A — the S / P / W implementation-phase identifier glossary, for reading the slice ids that the archived status log (`docs/archive/status.md`) and the segment records use (S13, cited above, is one of them).
- `spec/participant_model.md` — cross-cutting participant-model contract; release-window columns.
- `spec/instruments.md` — the per-instrument card layout; Band 2's visibility card sits here.
- `spec/lifecycle.md` — schedule columns (`responses_release_at` / `responses_release_until`), §8.2.2 anchor-null, §8.2.7 save-time ordering.
