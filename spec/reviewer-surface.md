# Reviewer surface — functional + visual spec

Specification of the reviewer-facing app — the pages a signed-in
reviewer sees when they follow an invitation link or visit `/me`
directly. The response surface (`/me/sessions/{id}/{page_n}`)
is the page they spend ~all their time on; the dashboard
(`/me`) and invitation-landing (`/me/invite/{token}`)
exist to land them on it.

The response surface is **multi-instrument aware**: the URL carries an
explicit page segment, the page renders one operator-defined page of
instruments at a time, and an action row at the top *and* bottom of the
surface carries every control — the review-level controls (Save /
Cancel / Submit) and the per-page navigation — in one strip per side,
the two groups separated by a vertical divider. Single-instrument
sessions are a degenerate case of the same model, not a second shape.

Cross-references:

- `spec/visual_style_rrw.md` "Response form layout and instrument
  pacing" — the underlying principle (tabular form, paged where the
  operator starts a new page, pacing via operator instrument design). This spec
  is the implementation contract for that principle on the live
  surface.
- `spec/visual_style_rrw.md` — top-bar / chrome conventions, banner
  family, status-icon classes.
- `spec/visual_style_general.md` — `.card` / `.btn` / `.pill` / form
  primitives.
- `spec/ui_elements.md` — canonical elements (P6 hover-by-fill, P7
  recovery-action color family).
- `spec/operations_pages.md` — the Invitations drill-in that provides the
  operator-side preview entry point. The preview route reuses this surface's
  template.
- `app/web/templates/reviewer/review_surface.html` — the template this
  spec governs. The operator-side preview route renders the same file.

---

## URL pattern

```
GET  /me/sessions/{session_id}/{page_n}
POST /me/sessions/{session_id}/{page_n}/save
POST /me/sessions/{session_id}/submit
POST /me/sessions/{session_id}/recall
POST /me/sessions/{session_id}/clear
```

Recall is posted from the post-submit summary page (see "Per-session
summary" below). Save is per page; there is no session-wide save
route.

A GET on any of the four POST addresses answers 303 to a page, as the
table below sets out, so pressing Enter in the address bar after a refused
POST, or signing in again on that URL, lands on a page rather than a
405 or 422:

| GET on | Lands on |
|---|---|
| `…/{page_n}/save` | `…/{page_n}` |
| `…/submit?page=N` | `…/N` (page 1 when `page` is missing or not a number) |
| `…/recall` | `…/summary` |
| `…/clear` | the bare session URL |

The destination gates as usual. The three session-action GETs are
registered ahead of `/{page_n}` in the same module, which would
otherwise read `submit` as a page number.

`{page_n}` is the **1-indexed operator-defined page number** within the
session. Pages are derived from `Instrument.starts_new_page`:
instruments walk in `Instrument.order, Instrument.id` order and a new
page begins at every instrument whose flag is true. Each page contains
one or more instruments. The slot carries the **page** number and never
the instrument position, which is what keeps a single-page session a
degenerate case of the same model rather than a second shape — `/1` is
then the only valid page.

`GET /me/sessions/{id}` (no page) **303s to
`/me/sessions/{id}/1`** so existing invitation links and dashboard
rows keep working. Out-of-range pages (e.g. `/me/sessions/k7x3m9pq2d/9` when
the session has only 2 pages) return **404**.

The reviewer dashboard at `/me` links a reviewer row to `/1`, since
page 1 is a safe default landing, until the reviewer's session pill
reads `submitted`; from then on it links to `/me/sessions/{id}/summary`.
The target is built in `app/web/routes_reviewer/_dashboard.py`.

**URL semantics across the five routes.**

- The GET route renders **only the current page's instruments** — every
  instrument the reviewer has assignments on that belongs to the
  operator-defined page at `{page_n}`. Cross-page navigation uses the
  Prev / Next nav row (see "Page anatomy" below); intra-page anchors
  (`#instrument-{id}`) cover the in-page TOC.
- The Save POST is **page-scoped** — `{page_n}` tells the route which
  page's response fields to persist; defense-in-depth filtering drops
  upserts that don't belong to this page. On success, 303s back to
  `/{page_n}`.
- The Submit POST is **session-wide** — no `{page_n}` segment; submits
  the whole review. On success, 303s to `/me/sessions/{id}`
  (which 303s on to `/1`) or to the summary page when the submit closed
  out the whole session. The button posts `/submit?page={page_n}`, so a
  blocked Submit re-renders the page it was pressed on; a missing,
  malformed or out-of-range `page` falls back to page 1.
- The Clear POST is **session-wide** — no `{page_n}` segment; wipes
  everything and 303s to the bare session URL.
- The Recall POST is **session-wide** — no `{page_n}` segment; reopens
  a submitted session as a draft (see "Per-session summary").

---

## Page anatomy

Top-to-bottom, the page renders:

1. **Top bar** — the shared bar (`_partials/top_bar.html`) with
   `participant_bar=true`, per `spec/visual_style_rrw.md` "Top bar": no
   breadcrumb row and no version. The switcher offers **User Lobby** (to
   `/me`, on every page, marked on `/me`) and **All applications**; the
   account menu shows the viewer's name and email, optional **Guide**,
   **About** and **Sign out**. About and Guide carry `?return_to=<path>`
   and are skipped on their own pages, as in the operator view. Guide
   renders for a viewer who resolves at least one Guide audience (the
   `request.state.guide_hidden` hide flag, read fail-open) and is absent
   for one who resolves none.
2. **Preview banner** — `body.ui-v2` only (operator preview mode
   reuses this template); rendered as `.banner.banner-info`. Next, under
   the preview banner when there is one, on the reviewer's surface and
   the preview alike, the
   **dropped-fields notice** (also `.banner.banner-info`): "Some saved
   responses are no longer collected: …", naming each field the
   reviewer holds an answer on that is no longer `visible`, with its
   instrument (§ "Operator preview mode").
3. **Page header** — the title row, the session description and the
   participant row, in that order, with no card.
   - The **title row** (`.rs-page-header`, a flex row) holds, in order:
     the session name as H1; the **session-wide rollup pill**
     (`data-rs-session-status`; `Submitted` / `Saved but not submitted` /
     `Draft` — § *Session-wide status pill*), shown when the reviewer has
     page statuses; `Deadline: …` as `.muted`, when the session has one;
     and, when `session.help_contact` is non-blank, a `.muted`
     "Questions? Contact {help_contact}". The deadline renders in the
     session's resolved zone followed by that zone's compact GMT-offset +
     raw IANA id in parentheses — e.g.
     `Deadline: 2026-06-02 07:59 (GMT+10 Australia/Melbourne)` — via
     `date_formatting.gmt_offset_zone_label`.
   - The session **description** (`p.rs-session-description`), when
     `session.description` is set, directly under the title row so it
     reads with the session name. It renders with
     `white-space: pre-line` so the operator's line / paragraph breaks
     are preserved.
   - The **participant row** (`.rs-role-nav`, `reviewer/_role_chips.html`;
     § *Role-navigator chip strip*) holds, in order: the reviewer's own
     line, the role pills, then a `|` (`.rs-role-nav-sep`,
     `aria-hidden`) and one **per-page status pill** per instrument
     labelled `{label}: {state}`, e.g. `#1 Skills: in progress`,
     `#2: complete` (state computed server-side — § *Per-page status*).
     The `|` and the pills sit in one `.rs-role-nav-statuses` group, so
     they wrap together; with no page statuses there is no `|`. When the
     group wraps below the role pills, the partial's script marks it
     `.rs-role-nav-statuses-wrapped`: the `|` hides and the group takes
     the whole line, re-checked whenever the row resizes; without script
     the `|` stays.
4. **Closed banner** — under the participant row, with no card: the
   **session-closed banner**, a `.banner.banner-warning`, shown when the
   session is no longer accepting responses (§ *Lifecycle gating*).

   **Save and Submit raise no flash banner**: the page-status pills are
   the canonical signal, and the missing-required and invalid-value
   warnings render as their own full-width cards below rather than here.
5. **Action row (top)** — `.rs-action-row.rs-action-row-top`,
   **left-aligned** so it reads as the lead-in to the form (the
   bottom action row is flush right — see §8). The surface's main
   control strip: one row carrying every action — the review-level
   controls first, then the per-page navigation — in this
   left-to-right order:
   - `Save` (Secondary, `type="submit"`, `data-rs-save`) — submits
     the page `<form>` to persist the current page's inputs. Always
     enabled; there is no dirty-tracking gate (see "Save button
     state" below).
   - `Cancel` (Secondary, rendered as an `<a href>` back to the
     current page URL, `data-rs-discard` — the hook keeps the older
     name) — a plain GET reload of
     the current page. Because unsaved typing lives only in the DOM
     of the current page, reloading throws it away and re-renders
     from the last-saved server values. No JS, no separate write.
   - `Submit` (Primary, `type="submit"` with
     `formaction="…/submit"`) — review-session-wide. Persists the
     current page's inputs and stamps `submitted_at` on every saved
     `Response` row of the reviewer's assignments. (See §"Form HTML
     mechanics" below.)
   - **Vertical divider** — a `.rs-action-divider` element separating
     the review-level controls (Save / Cancel / Submit) from the
     per-page navigation cluster. 1px wide, full button-height,
     `border-default` colored, with horizontal margin. Rendered only
     on multi-page sessions (`page_count > 1`) that still show the
     write controls; on a closed surface those and the divider drop
     and the page nav stays (§"Lifecycle gating"). In operator-preview
     mode Save / Cancel / Submit render as inert disabled buttons
     and Prev / Next stay functional.
   - **Prev / Page N of M / Next** — the page-navigation cluster,
     rendered only on multi-page sessions. **Previous page** and
     **Next page** are plain `<a href>` links that round-trip the
     server to the adjacent page URL (`/me/sessions/{id}/{N}`); at a
     boundary the link renders as a disabled `<button>` so the
     layout stays stable. Between them a `Page {N} of {M}` text
     counter (not a button). There is no per-instrument page button
     and no client-side page swap — every page change is a server
     GET.
6. **Instrument body** — heading, help-text rows, reviewer table,
   once for each instrument on the page, in position order.
7. **Missing-required warning card** — `.rs-missing-card`, full-width
   below the header, two-column flow. Renders only after a
   blocked Submit attempt; enumerates gaps as `#N Label: Reviewee X —
   field Y`, naming the instrument as its status pill does (bare `#N`
   without a short label). `N` is the instrument's position, not a
   page: several instruments can share one. Submit is a **hard gate**
   (no acknowledge-and-submit-anyway path); the reviewer fills the gaps
   and resubmits.
   `data-rs-errors-card` (same chrome) surfaces server-side validation
   rejections (a number out of bounds or off its step, a String over its
   length cap, a List value not among its options, and the governed
   answer held back as "Kept until {parent} is fixed."), with the typed
   value preserved in the originating input so the reviewer can correct
   in place.
8. **Action row (bottom)** — `.rs-action-row`, flush right. Mirrors
   the top action row's buttons, order, and divider exactly; it is
   flush right rather than left-aligned (§5) so it reads as a
   trailing control strip. The repetition lets the reviewer act
   without scrolling back to either end of the table.
9. **Danger zone** — `.card.danger-zone.rs-danger-zone` with the
   Clear-all-responses form. Half-width, flush right, 24px above the
   foot. Review-session-wide; wipes every response across all
   instruments. Only when `any_accepting and not preview_mode`.

Mental model: instruments are **chapters of one review session**, not
standalone editing surfaces. The reviewer fills each page (saving
when they like), then **Submit commits the whole review** in one
action. "Page actions" (Save / Cancel / Prev / Next) act on the
current page; "Review-level actions" (Submit / Clear all) act on the
entire session. Page navigation is a plain server round-trip: each
page change re-fetches that page's HTML. Persistence to the database
happens only on explicit Save or Submit, so unsaved typing on the
current page is lost if the reviewer navigates away without saving.

### How the surface works

Each page is its own server-rendered HTML response. The GET route at `/me/sessions/{id}/{page_n}`
filters to **only the current page's instruments** (the run between
the operator-defined `starts_new_page` boundaries) and renders just
those. Cross-page navigation is plain HTTP — Prev / Next links are
`<a href>`s that round-trip the server. Only the current page's
inputs exist in the DOM; other pages' values live in the database
(from prior Saves), not in the current page.

Reviewer-typed values persist across page navigations only after a
Save round-trip; the draft store is the database, not the DOM.
There is **no `beforeunload` guard** in the shipped surface —
navigating away (Prev / Next, address-bar change, close-tab) or
clicking **Cancel** silently drops any unsaved typing on the
current page. A `beforeunload` warning that keys off the same dirty
signal is a deferred progressive enhancement (see
"Designed-for-extensibility").

**The pattern it defers already ships on the operator surface**, so
whoever implements this here has a working reference rather than a blank
page: `operator/instruments_index.html` wires one `beforeunload` listener
that fires only when a card carries
`[data-instrument-dirty="true"]`, and returns early on
`window._newModelIntentionalNav` so a deliberate discard or lock is not
itself treated as an accident. **Both halves are load-bearing** — a guard
without the dirty gate prompts on every navigation, and one without the
intentional-nav escape prompts on the app's own controls.

### Save / Cancel / Page navigation / Submit / Clear all

| Button | Scope | HTTP | Behavior |
|---|---|---|---|
| **Save** | Page | POST `…/{page_n}/save` | Submit the page `<form>` to persist the **current page's** inputs to the database. Always enabled (no dirty-tracking gate). On success: 303 → `…/{page_n}` (no flash; the page-status pill on the participant row is the canonical save indicator). On an invalid value: re-render with the `data-rs-errors-card` warning card and the typed value preserved in the input. |
| **Cancel** | Page | GET `…/{page_n}` | An `<a href>` back to the current page URL — a plain server reload. Unsaved typing lives only in the current page's DOM, so the reload re-renders from the last-saved server values, dropping the edits. No JS, no separate write, no audit. Other pages' saved state is untouched. |
| **Prev / Next** | Page | GET `…/{N}` | `<a href>` links to the adjacent page — plain HTTP navigation. Server-side render returns that page's instruments. At a page boundary the link renders as a disabled `<button>`. There is no per-instrument page button and no client-side swap. Unsaved typing on the current page is lost on navigation (no `beforeunload` guard). |
| **Submit** | Review-session | POST `/me/sessions/{id}/submit` | First persist the current page's inputs (the form posts only this page; other pages contribute what their own Save stored), then validate required fields across every instrument and stamp `submitted_at` on every saved `Response` row of the reviewer's assignments in the session. Submit is a **hard gate** on missing required (no acknowledge-and-submit-anyway path): on missing-required, 400 + re-render the page Submit was pressed on (`?page={page_n}`) with the full-width `.rs-missing-card` enumerating gaps. On an invalid value: 400 + re-render with the `data-rs-errors-card` (validation gate fires before missing-required). On success: 303 → the bare session URL (which 303s on to `/1`), or to the summary page once every assignment is submitted (no flash; the per-page pill of every instrument with a saved answer flips to `submitted` and the status column shows the complete icon on every row whose required fields are filled). |
| **Clear all** | Review-session | POST `/me/sessions/{id}/clear` | Wipe every response across every instrument (confirmation checkbox required). Clears any submitted state. Lives in the half-width-flush-right Danger Zone card at the foot of the surface, not in the action rows. |

### Why Submit is session-wide

Conceptually a review is one document spread across multiple pages.
Per-page submit would require the reviewer to remember to submit
each page individually, which invites missed submissions. The single
review-session-wide Submit affordance — surfaced at the top *and*
bottom of every page — makes "I'm done" a single click no matter
which page the reviewer is on. Submit posts the current page's
`<form>`, so it implicit-saves the current page's inputs before
stamping submission; other pages contribute the drafts they saved
on their own Save round-trips.

### Save button state

The Save button is **always enabled** — it is a plain
`type="submit"` control (`data-rs-save`) with no dirty-tracking
gate. Saving with no edits is a harmless no-op 303 back to the same
page. The `data-rs-save` / `data-rs-discard` / `data-rs-saved-value`
attributes are rendered as hooks for a future dirty-tracking
progressive enhancement (Save-disable-until-dirty, in-place discard,
`beforeunload` guard), but **no JS handler is wired for them today**
— see "Designed-for-extensibility".

### Form HTML mechanics

The whole editing surface lives inside a single `<form>` whose
default `action` is `…/{page_n}/save` and `method="post"`. Save
submits to that default action; Submit overrides via
`formaction="/me/sessions/{id}/submit"`. Both buttons send
the **entire** form body — every input on the current page, across
each of its instruments. The route distinguishes:

- Save persists the page's inputs; an input can name no row off
  `{page_n}` (below).
- Submit accepts the entire form body, persists every value, then
  applies the session-wide submission semantics. Its inputs are read
  against the page Submit was pressed on (`?page={page_n}`).

**Answer names.** Each input is named
`response[{ordinal}][{field_key}]`. The ordinal is the row's 1-based
rank among the page's assignments (the reviewer's included assignments
on `{page_n}`'s instruments) in assignment-ID order, never the
assignment ID, which is workspace-wide and would let a reviewer count
the workspace's assignments from the page source. ID order, not display
order: a column sort reorders the rows but leaves each row its
ordinal. The server rebuilds the same ordered set and maps ordinals
back (`responses._form_keys`, `parse_form_payload`); an ordinal the
page doesn't have is ignored, so a forged one reaches only the
reviewer's own page.

The form carries a hidden `page_digest`, an HMAC of that ID set keyed
by the session's secret `sessions.form_key`, which no page renders, so
it reveals neither the IDs nor their count and nothing can be guessed
against it. On a group-scoped instrument it also covers which of the
page's rows share a group, since a group's answer is posted under one
member's ordinal and fans out to that member's group as it stands at
the post; it covers the grouping, not the tag values, so renaming a
whole group changes nothing. A page with no group rows digests the ID
set alone. A Save or Submit carrying any answer whose
digest doesn't match the page as it stands now (a row joined or left
the page since it rendered, a member moved between groups, or no
digest at all) is refused with
**409**: the page re-renders with a "This page changed after you opened
it" notice and the typed values listed bare to copy, and nothing is
saved, rather than ordinals landing on the wrong rows. A post with no
answers needs no digest.

### Persistence semantics

- **Save** upserts `Response` rows in `(assignment_id,
  response_field_id)` shape. An empty submitted value **deletes**
  the matching `Response` row (so absence == empty answer); a
  non-empty value upserts. A **changed** value clears that
  `Response` row's `submitted_at`, so an edit after Submit is not
  released as submitted until the reviewer submits again, as a new
  answer after Submit isn't; an unchanged value, which every Save re-posts, keeps
  its stamp. "Changed" compares the stored value in the form a post of
  it takes (line breaks as LF, stripped, a number canonical), and the
  page renders it in that form, so an answer stored in an older form,
  or by the responses import, is not changed by re-saving it; nor is
  one already blank in that form changed by a blank. On a group-scoped instrument a change clears the stamp
  on every member's copy of that field in the group. Blanking a
  submitted answer is a change too ("Submit" below). The
  `responses.saved` event counts the cleared stamps as
  `submissions_cleared`. Answer names map only to the current page's
  rows, and a stale form is refused by its page digest, so a Save never
  touches another page's saved values.
- **Submit** persists the page's pending writes (its form carries only
  the page Submit was pressed on, `?page={page_n}`), then validates required
  fields across every instrument. With no required field missing
  (Submit is a hard gate; there is no acknowledge path), it stamps
  `submitted_at` on every Response row of the reviewer's included
  assignments in the session (and on an excluded
  member's copy in a group they still review, `spec/assignments.md`
  "Group-scoped fan-out") and writes a `responses.submitted` audit event. A
  blocked Submit still writes its drafts, so a change it carries
  clears its stamp as a Save's does. Editing a
  previously-submitted required field to empty deletes its
  `Response` row (including the `submitted_at` stamp), which flips
  the dashboard pill back to `in progress` on next render (`not
  started` when the reviewer has no answer left). Emptying
  any submitted answer, optional ones included, is a change: it
  deletes the row and clears `submitted_at` on the assignment's
  remaining rows (on a group-scoped instrument, on every member's
  copy in the group), so the rest is not released as submitted
  without it and the reviewer must Submit again. Emptying an answer
  saved since the Submit does the same: one changed and saved before
  it was emptied has already lost its stamp, and nothing tells the two
  apart. A blank that leaves its assignment no answer at all has
  nothing left to unstamp, and the reviewer's other assignments keep
  their stamps; only a required field it left empty asks for an answer
  and a new Submit.
- **Clear all** deletes every `Response` row of this reviewer's
  included assignments in this session, across every instrument, and
  an excluded member's copy in a group they still review (a group
  excluded whole is left alone). No partial undo. Writes a
  `responses.cleared` audit event.
- **Cancel** is a plain GET reload of the current page (an
  `<a href>`) — no DB write, no audit. The reload re-renders the
  current page's inputs from the server-saved baseline, dropping
  any unsaved typing.

**"Submitted" status on the dashboard.** Once Submit succeeds, every
saved `Response` row of the reviewer's in the session has
`submitted_at` set. The dashboard's session-level pill ("submitted" /
"in progress" / "not started", "Reviewer-status pill vocabulary"
below) and this surface's pills follow **one answers-based rule**:
no saved answer is `not started`, even when nothing is required; `submitted` needs a saved
answer, every required field filled and no saved answer without
`submitted_at`, so a row left blank on an all-optional instrument
doesn't hold it off and a new or changed answer after Submit does.
With session-wide Submit the rollup is all-or-nothing until such an
answer lands.

---

## Per-page status

The participant row (§ *Page anatomy*, part 3) renders one status pill
per instrument. Status is computed **server-side from saved response data**;
client-side dirty edits don't shift a pill until the reviewer
clicks Save (and the page re-renders).

| Pill state | Pill class | Condition |
|---|---|---|
| `not started` | `.pill.pill-info` | No non-empty value shown in any of this instrument's rows, and neither `complete` nor `submitted` applies. Rows with no answer are `not started` even when nothing on them is required. A saved value the reviewer may not read back (see "Lifecycle gating") is not shown, so it counts as none here; `complete` and `submitted` read the saved rows, not the shown values, so they are unaffected. |
| `in progress` | `.pill.pill-warning` | At least one non-empty value shown, but neither `complete` nor `submitted` applies. |
| `complete` | `.pill.pill-success` | At least one saved answer, and every required field on every assignment of this instrument has one, but `submitted` doesn't apply. |
| `submitted` | `.pill.pill-success` | At least one saved answer, every required field filled, and every saved answer carries `submitted_at`. A blank row with nothing required doesn't hold it off; a new or changed answer since the Submit does, and the page reads `complete` or `in progress` until the next one. |

The states are the dashboard's (§ "Reviewer-status pill vocabulary"),
read over this instrument's rows: no answer is `not
started` on both, every answer submitted is `submitted` on both, and
anything between is the dashboard's `in progress`, which covers both
`in progress` and `complete` here (one exception: a saved answer the
lifecycle hides, with a required field unmet, reads `not started` here
and `in progress` there). `complete` is the part of it where
nothing required is missing, so a page whose answers a changed value
just un-submitted reads `complete` here and `in
progress` there, by design. A group-scoped instrument's row is its
representative member's, the one the dashboard counts.

Pill copy is `{label}: {state}`, where `label` is `#{N} {short_label}`
(or bare `#{N}` when no short label is set) — a space where the
per-instrument heading has a colon (`#{N}: {short_label}`) — e.g.
`#1 Skills: in progress`, `#2: complete`. Single-instrument sessions still show
one pill.

The route threads a `page_statuses: list[PageStatus]` into context
(`PageStatus = {position: int, label: str, state: Literal[…]}`),
one entry per instrument on which the reviewer has an included
assignment, however many there are. The template iterates and renders
one pill per entry.

### Session-wide status pill

In the title row (§ *Page anatomy*, part 3), beside the session name,
the page renders a single session-wide rollup pill
(`data-rs-session-status`), the at-a-glance "where is this review overall", set from the per-page
states:

| Pill | Pill class | Condition |
|---|---|---|
| `Submitted` | `.pill.pill-success` | The `submitted` rule over every row on every page, so it matches the dashboard: a page left blank with nothing on it required reads `not started` beside it. |
| `Draft` | `.pill.pill-empty` | Every page is `not started`. |
| `Saved but not submitted` | `.pill.pill-warning` | Anything in between — some pages carry saved data, not all submitted. |

The route adds `session_status: Literal["submitted", "saved",
"draft"] | None` to context (`None` when the reviewer has no pages,
so no pill renders). Operator preview builds `page_statuses` the
same way, so it shows both kinds of pill ("Operator preview mode"
notes the one case where its per-page pills differ).

---

## Per-instrument table

Each page renders **one tabular response artifact** for the current
instrument: every assignment the reviewer has on that instrument is
one row, with response fields as columns. Wrapped in
`.table-scroll` so very wide instruments scroll horizontally instead
of forcing the surrounding layout to grow — as every table in the app
is (`spec/ui_elements.md` §10), this one being the widest and the
reason the rule reads the way it does.

Reviewer-table rows use a **tighter vertical cell padding** than the
standard v2 table — half the global row gap, same horizontal
padding — since the table is one input per cell and can run to
hundreds of reviewees, so the denser rows keep vertical scrolling
down. The rule is scoped to the reviewer surface; operator tables
keep the standard spacing.

### Above the table — heading + help block

The per-instrument heading is a `.card.rs-instrument-card.rs-intro-name`
card heading the intro's left column (see "Intro and help cards" below),
carrying a title (H2) and an optional subtitle (`.muted`, body weight)
below it. Title and subtitle
content comes from `Instrument.short_label` and
`Instrument.description` respectively, with composition rules driven
by how many instruments the session has (every instrument, in
`order, id`, as the Instruments page's Band 2 numbers them):

| Case | Title (H2) | Subtitle (`.muted`, body-weight) |
|---|---|---|
| Multi-instrument, `short_label` set | `#{N}: {short_label}` | `description` if set, else nothing |
| Multi-instrument, `short_label` empty | `#{N}` (bare) | `description` if set, else nothing |
| Single-instrument, `short_label` set | `{short_label}` (no `#1:` prefix) | `description` if set, else nothing |
| Single-instrument, both empty | none — no heading card renders | n/a |
| Single-instrument, only `description` set | `{description}` | none |

The `#{N}` prefix is the safety-net default for multi-instrument
sessions: even with `short_label` unset, the reviewer still gets
"which page am I on" context. Single-instrument sessions don't need
the `#1` prefix; the H1 (session name) at the top of the surface
already establishes "this is the review."

The last row is a **deliberate legacy fallback**: a single instrument
with only a description puts that description in the H2 rather than
rendering no heading, so a session authored before `short_label`
existed still shows something. `instrument_heading`
(`app/web/views/_instruments.py`) carries it, and
`test_reviewer_view_helpers.py` pins it.

The view-shape returned by `_surface_context` exposes a structured
heading dict per instrument group:

```python
@dataclass(frozen=True)
class InstrumentHeading:
    title: str | None      # rendered as <h2>; absent when None
    subtitle: str | None   # rendered as a body-weight muted span; absent when None
```

The template renders the heading card when `heading.title` is truthy,
or when Layout 1 carries help rows ("Intro and help cards" below); the H2
itself renders only with a title. The instrument card (`.rs-instrument-card`) hosts the
heading + description **only**; the progress pills sit outside it, in
the right-flushed row described next.

**Per-instrument progress pills.** Two `.pill` spans sit in a
single right-flushed flex row (`.rs-progress-row`,
`justify-content: flex-end`) **just above the review table**,
not inside the instrument card. They share the row with the
per-field min/max/step "constraints" reminders
(`.rs-constraints muted`) so the reviewer's eye lands on
completion status alongside the formatting reminders. An *item*
is one response cell (one field for one reviewee):

- `*Required items completed: {N}/{M}` — required field-cells filled
  vs total (`.pill-success` when `N == M`, else `.pill-warning`). The
  leading `*` echoes the ` *` marker on a required column's header
  ("Columns" above). `{M}` sums each row's own required-field count
  (`responses.required_field_ids`), not a fixed per-instrument required
  count times the row count: a required governed field (see "Branching
  between response fields" below) counts only while its branch is open
  for that row.
- `All items completed: {P}/{Q}` — every response cell filled vs
  total (`.pill-success` when `P == Q`, else `.pill-count`). A governed
  cell whose branch is closed is not an item — counting one no reviewer
  could ever fill would hold the pill short of complete for good — so
  `{Q}` counts only open cells.

The `.rs-constraints` reminder and the numeric input's placeholder /
`title` print an Integer or Decimal field's Min, Max and Step as
entered — no rounding, no trailing `.0`, no scientific notation
(`constraint_summary_for_field` / `placeholder_for_field` /
`_format_band2_bound`, `app/web/views/_instruments.py`).

`_surface_context` adds a `completion` (`GroupCompletion`) per instrument group
(`required_done` / `required_total` / `all_done` / `all_total`);
`required_total` sums each row's `required_count`, and `required_done`
is DB-accurate, derived from each row's `missing_count`. The same
layout is mirrored on the operator's Band 2
preview (`spec/instruments.md` § "Branching between response fields" —
the JS-built `buildConstraints` block share the row and rebuild
together on every Band 3 / R toggle).

- **Intro and help cards** above the table, as two columns
  (`.rs-intro-columns`, two `.rs-intro-col`), each a start-aligned stack
  so every card is as tall as its own text, bar the near-equal snap
  below. In the markup **the left
  column** stacks the heading card (short label and description) over
  "Who can see what you wrote"
  (after a Raw Reviewees cell it also shows the reviewer-identity level,
  `spec/participant_model.md` §4.2, and its Responses released column
  widens to make room: `table.vp-grid`, `spec/instruments.md`). **The
  help texts are rows, not a card each.** A **help row** is one
  response field that has both `help_text` set and
  `help_text_visible=true`, in field order, drawn
  `<div class="rs-help-row"><strong>Label</strong> — text</div>` inside a
  `.rs-help-rows` container (`help_block_items`,
  `app/web/routes_reviewer/_surface/_context.py`). The rows take the
  normal card infill, not the `.rs-help-card` tint. Nothing is measured or
  split: which home the rows take never depends on text length or window
  width.
  - **The instrument's `intro_layout` picks the arrangement and the
    rows' home** (`Instrument.intro_layout`, `spec/instruments.md`; the
    markup carries it as `.rs-intro-columns[data-intro-layout]` and
    `base.html` places the cards):

    | `intro_layout` | Left | Right | Help rows |
    |---|---|---|---|
    | `layout_1` (default) | heading card | visibility card | inside the heading card, under the description, parted from it by a horizontal rule (`[data-rs-help-rows="heading"]`) |
    | `layout_2` | heading card, visibility card | one help card (`.card.rs-instrument-card.rs-intro-help`) | all in that card (`[data-rs-help-rows="card"]`) |

    A stored value outside `INTRO_LAYOUTS` renders as `layout_1`
    (`instruments.effective_intro_layout`). The preview on the
    Instruments page renders the same markup.
  - **With no help rows** Layout 1's heading card ends at its
    description and the visibility card stays right; Layout 2 draws no
    help card and stacks heading and visibility in the left column, the
    right half empty. With neither a help row nor a heading card, the
    visibility card keeps the left half in both layouts. **With no
    title** Layout 1 still draws the heading card when
    there are rows, holding the rows alone, with no rule, so the help
    never moves to the right. Layout 2's help card has no rule. **With no visibility card** Layout 1's right half is empty.
  - **At 800px or narrower** the two columns stack into one in every
    layout. Layout 1: the heading card (rows inside it), then the
    visibility card. Layout 2: the heading card, the visibility card,
    then the help card.
  - **Near-equal sides end level.** Side by side, when the two sides'
    bottom edges differ by no more than **one text line** (the intro's
    computed `line-height`), the shorter side grows to end level with the
    taller, its content staying at the top; further apart, each keeps its
    own height, which reads as two cards of different length rather than
    a ragged edge. The sides are Layout 1's heading card against the
    visibility card, and Layout 2's left column against the help card
    (the visibility card takes the slack). A script in `base.html`
    measures each intro and sets `data-intro-snap` on
    `.rs-intro-columns`; CSS cannot compare two heights against a
    threshold. It measures from the natural heights, so a snap never
    feeds its own measurement, and again on load, on fonts loading and
    whenever the intro or either side resizes; one pass clears, reads and
    then sets every intro it covers, so the page reflows once. **No snap**
    when stacked (≤ 800px), when Layout 1 lacks its heading or visibility
    card, or when Layout 2 lacks its help card or its visibility card (the
    card that takes the left side's slack). Layout 2 with no heading card
    still snaps, the visibility card alone being its left side. It applies here and to a locked
    Instruments preview, never an unlocked one (`spec/instruments.md`).
  - **No solo variant.** The intro draws no `.rs-help-card`; the class
    belongs to the lobby's first-run tiles and the Guide's callout
    (`spec/ui_elements.md` §4). `.rs-help-card-solo` is not part of the
    contract, and its absence is asserted by
    `tests/integration/test_reviewer_response_flow.py`.

Single-instrument sessions with both `short_label` and `description`
empty render no H2 at all, pinned by
`test_surface_single_instrument_no_description_renders_no_heading`.

### Columns

This column set applies to an ordinary per-reviewee instrument. A
**group-scoped instrument** renders a different column set — a
single composed `Group` column in place of Reviewee + display
columns; see "Group-scoped instruments" below.

In rendered order:

1. **Reviewee** (always first, mandatory; class `.rs-reviewee`):
   reviewee `name` in **bold**, `email_or_identifier` in `<code>`
   beneath. Both are sourced from the `Reviewee` row pointed at by
   the assignment. **Profile**, when selected, renders inline right after
   the name (`.rs-profile`): **View** for a web link, otherwise the muted
   `•••` carrying the value, never an `href`; nothing when empty. It
   takes no column in any layout. A self-review row (`Assignment.is_self_review`) adds
   a `.pill.pill-info` **Self review** after the name, the label the
   operator's Assignments page uses; writes are not blocked
   (`spec/rrw_functional_spec.md` §10.3). A group row's equivalent is
   under "Group-scoped instruments".
2. **Display fields** (in operator-configured `InstrumentDisplayField.order`):
   one column per visible row in `display_fields_by_instrument`, when
   the instrument's display layout is `across`; `stacked` and `joined`
   put them in the identity cell instead ("Display layouts" below).
   Filtered to exclude duplicates of the always-rendered Reviewee
   identity column (i.e. `reviewee.name` /
   `reviewee.email_or_identifier` display fields are suppressed even
   if the operator added them, because they'd duplicate column 1) and
   **Profile**, which never heads a column (below). Cells are plain
   text; `pair_context.{n}` and the rest alike. Display headers carry no
   width modifier.
3. **Response fields** (in stored `InstrumentResponseField.order`):
   one column per response field. Header text is the field label;
   required fields — and a visible field a require-mode parent governs
   ("Branching between response fields" below) — get a trailing `*`. Header column-width hint is
   driven by the field's `data_type`:
   - `Integer` / `Decimal` → `class="rs-narrow"` (numbers are short).
     On a per-reviewee table with widths set (so `table-layout:
     fixed`) an unsized numeric column's `<col>` starts
     at `views.numeric_column_ch_width` ch — its header or digit
     span, as a group table's numeric header does — rather than 1%
     of the table; the reviewer summary and the reviewee results do
     the same (their `SummaryFieldCol.narrow_ch`).
   - `String` with `validation.max_length > 100` → `class="rs-textlong"`.
   - everything else → no width modifier.
4. **Status indicator** (trailing, narrow — `th.rs-status`, a fixed
   `4ch`, which a fixed layout can't squish as it would `rs-narrow`'s
   1%): only renders when
   `group.show_status_col` is true (i.e. when at least one row has
   `submitted_at` set, or `show_incomplete_marks` is true after a
   missing-required Submit attempt). There is no `show_acknowledge`
   flag — the same absence §"no checkbox" states below. Cell content is
   icon-only, and a row shows its icon only when it has `submitted_at`
   set or `show_incomplete_marks` is true; otherwise its cell is empty:
   - `<span class="status-icon-complete" title="Complete">✓</span>`
     when the row's required fields (open ones only — see "Branching
     between response fields" below) are all filled.
   - `<span class="status-icon-incomplete" title="N required field
     missing">⚠</span>` when any of them is empty.

   **The icon is the whole cell — there is no per-row ``submitted
   YYYY-MM-DD HH:MM`` subtitle under it.** Submit stamps a single
   ``now()`` across every Response row for the reviewer in one go
   (see the ``app/services/responses`` submit path), so a per-row
   timestamp is always either NULL or uniform-for-the-reviewer;
   printing it per row repeats the session-level submission timestamp
   already shown on the reviewer summary page, once for every
   reviewee.
   ``Response.submitted_at`` itself stays in the data model: it
   drives the `submitted` page pills, audit-event counts, the
   session-status pill (``Submitted`` / ``Saved but not
   submitted`` / ``Draft``) in the title row, and the summary
   page's session-level timestamp.

### Display layouts

`Instrument.display_layout` (`across` | `stacked` | `joined`, default
`across`; `spec/instruments.md`) says where the selected display fields
sit. It is read through `views.display_layout_for`: a stray value reads
`across`, and a group-scoped instrument reads `across` as `joined`.

- **Profile** is not a display field in this sense: it renders beside
  the name (Columns, item 1) in every layout, by
  `_partials/profile_value.html` (a web link per `views.is_web_link`).
  The Band 2 preview does the same.
- **`across`** — a column per field (Columns, item 2).
- **`stacked`** — under the email, one `.rs-df-line` per field:
  `Label: value`, the label muted (the display field's label, as the
  column header would carry). An empty field's line is skipped.
- **`joined`** — under the email, one `.rs-df-line` of the non-empty
  values, comma-separated; nothing when all are empty.
- **`stacked` and `joined` head no column.** A sort entry naming such a
  field is kept but inert (`_surface/_context.py`), so the rows are not
  ordered by it; Reviewee (Name) still sorts
  (`spec/sort_by_reviewee.md`). Saved `df_<id>` widths are kept and
  unused.
- The reviewee results and observer collation pages keep their display
  columns.

### Responses stacked

An instrument whose `response_layout` is `stacked`
(`Instrument.response_layout`, `spec/instruments.md`; read through
`instruments.effective_response_layout`, so a stray value reads
`columns`) keeps one row per reviewee and moves every response field
into a single **Responses** cell. Identity and display fields keep their
columns; a group-scoped instrument takes the same cell, one per group.
`columns` is the layout the rest of this section describes.

- **One line per response field** (`.rs-stack-field`): the label on the
  left, with its constraint under it in the muted helper style
  (`constraint_summary_for_field`, as the summary line words it), and the
  box on the right. A required field's label carries the ` *` marker. A
  line carries the branch attributes a column's cell does
  (`data-rs-branch-*`, `data-rs-governed-by`, `rs-branch-closed`, the
  hint `title`), so branching finds its parent within the row as it does
  in columns.
- **The summary line above the table is not shown** (`constraints` is
  empty): each constraint is under its label.
- **Response fields head no column, so none sorts the table.** The
  header is one `Responses` cell with no sort control; a saved sort
  naming a response field is skipped. Sorting by reviewee and by display
  field is unchanged, and so are per-row Save, completion counts and
  the answers.
- **Two box widths, never one per field. A width is computed only where
  it is calculable**; any other box is a text box.
  - **Text boxes** (every String field, a number field missing a bound,
    a Decimal field missing its step) fill the Responses column.
  - **Compact boxes** (list fields, Integer fields with both bounds,
    Decimal fields with both bounds and a step) share one width, the
    widest need among them, never under 3 characters
    (`views.stacked_compact_ch`, from `views.stacked_box_chars`; the
    template caps it at the column). A number needs its wider bound's
    whole digits, sign included, plus a point and as many decimal places
    as its step (or its lower bound) carries: min 0, max 10, step 0.25
    needs `10.00`. A list needs its longest choice plus the dropdown
    arrow. Computed at render; nothing is stored. The preview mirrors
    both functions in script (`spec/instruments.md`).
- **The label column's width** is `stack_label` in `column_widths`
  (`spec/settings_inventory.md`), set by dragging the Responses header's
  handle on the Instruments page preview; the label and its constraint
  wrap within it. Unset, the column is as wide as its longest label or
  constraint. `stack_input` is accepted and honored when stored, but
  nothing sets it. When both are stored the Responses `<col>` is sized
  to their sum plus the grid gap and the cell's padding
  (`stack_col_px`); otherwise it takes the width the other columns
  leave. `rf_<id>` widths are kept but unused while stacked.

### Cell renderers

Response field input markup is driven by the field's `data_type`:

| `data_type` | Render |
|---|---|
| `String` | `<textarea class="rs-answer" data-fit-box>` that fits its text (below); `maxlength` reflects `validation.max_length`; preserves stored value. `rows` is `1` when `max_length` is 50 or fewer, else `2` (a field with no `max_length` included), and a one-line box carries `data-fit-box="one-line"`. |
| `Integer`, `Decimal` | `<input type="number">`; `min` / `max` reflect `validation`. `step="any"` turns off the browser's own step grid; the step lives in `data-rs-step` (anchored at `min` by `data-rs-step-anchor`) and the page's inline script checks it. An `Integer` with no `validation.step` and a whole (or no) `min` still carries `data-rs-step="1"`, so a decimal meets that check. A field with `validation.scale` also carries `data-rs-scale` and, per label set, `data-rs-scale-start` / `-middle` / `-end`; [Scale](#scale) below draws over the box. |
| `List` | `<select>` over `validation.choices`, with an empty leading option (`value=""`) representing "no answer". |
| anything else | `<input type="text">` (defensive fallback). |

When the assignment isn't accepting (deadline closed or operator-
paused), every input renders `disabled`.

**A String answer box fits its text.** `base.html`'s shared fit script
(`textarea[data-fit-box]`) sets the box's height to its content's, above
its `rows` floor, on load, on each edit and when its width changes (a
column drag, a window resize). There is no ceiling: `maxlength` bounds
the answer, so a saved answer always shows whole. Once the script has
taken a box on (`data-fit-on`) it has no resize handle and no scrollbar,
because a drag would be undone by the next keystroke; without script the
box stays at its floor and keeps the native vertical handle. A one-line
box takes no new line break: Enter inserts none (outside an IME
composition), and a pasted or dropped break becomes a space; a stored
answer shows as saved, breaks included. A two-line box keeps its breaks.
The server keeps a posted line break (CRLF) as one character (LF), so
its length check agrees with the box's `maxlength`.
`rs-textlong` (Header column-width hint above) sizes the column, not the
box.

**Cell vertical alignment.** Cells inside
`.rs-instrument-group` and `[data-new-model-band2-preview]` carry
`vertical-align: top` so an answer box taller than one line anchors
at the top of the row rather than centering vertically next to its
single-line neighbours.

Stored values are read from `Response` rows keyed by
`(assignment_id, response_field_id)` and rendered as the input's
`value` (or selected `<option>` for `List`, or textarea body for a
`String`).

### Scale

A numeric field the operator set to *Integer (scale)* or *Decimal (scale)*
(`spec/instruments.md` § "Scale") renders its number box as before, with
`data-rs-scale`, and `reviewer/_scale_js.html` draws a scale over it. The
box keeps its name and value, so what is submitted, saved and validated is
what the box alone would give; the scale only sets the box. **Without
script the number box is the control.** A summary, results or collation page
shows the number, never the scale.

- **Snap or slide, by point count** (`(Max − Min) / Step + 1`): up to 11
  points the scale **snaps**, with a stop and a number at every allowed
  value and the box hidden (still submitted); past 11 it **slides**, with
  Min, the midpoint and Max numbered and the number box to the right for an
  exact value.
- **Labels:** up to three, from the operator. Start and End sit at the
  scale's edges, Middle centered on the bar. Numbers always show.
- **Unanswered:** no circle; the foot reads "Not answered". A value out of
  range reads "Out of range". An answered scale shows nothing there, and
  *clear* takes its place; *clear* empties the answer.
- **Keys** on the circle: arrows move one Step; PageUp / PageDown ten
  Steps on a slide, one on a snap; Home / End go to Min / Max; Delete / Backspace clear.
  The first arrow on an empty scale picks Min.
- **Disabled state:** the scale follows its box's `disabled` live, so a
  closed assignment, an operator pause or a branch closing dims it
  read-only and a branch opening restores it. A scale can govern a branch
  and be governed by one: setting it fires the box's `input` / `change`, so
  "Branching between response fields" below applies unchanged.
- **Width:** a scale states the narrowest it reads at (every snap stop
  numbered, the labels' words, a slide's three numbers and its box). A
  reviewer table's column widens to it. In the **stacked** layout every scale in a table takes the
  widest one's width, and the widest *side* (the padding that holds the
  end numbers and labels), so every line starts at one edge; a scale with
  a narrower side widens by twice the difference. Band 2's stacked preview
  does the same, and its track holds the widest scale as widened.
- **A slide's box and line, at every width.** The box is 88 px, set by the
  script on the box itself (so Band 2's preview, which writes its own
  inline widths, agrees), and ends at the widget's right edge, where a
  snap's End label ends; a slide keeps no right padding. A slide's line
  ends in a short bar at each end.
- **On a phone** (under 640 px) a scale takes the card's width, its stops
  placed by percentage rather than at the stated narrowest width, and a
  slide's box drops under the line, 88 px wide, above *Not answered* /
  *clear*.

### On a phone

Under 640 px (the CSS is keyed to width, not chrome, so an operator's
preview of the surface in a narrow window shows the same) the surface
reflows. Every rule here is CSS under that width except the floating
action row; desktop is untouched, bar the scale rules in [Scale](#scale)
that apply at every width. Without script it all still works.

- **The response table is a list of cards** (`table.rs-table`). A row is a
  card: identity (and display fields) at the top, then each answer as its
  label over its box. The label is the cell's `data-label` (the field's
  label, with its ` *` marker when required), so a screen reader reads the
  header once. The header row, and with it the sort buttons, is hidden;
  the cards keep the table's current order. Saved column widths and
  `<col>` widths are inert. The status icon sits in the card's top-right
  corner. A **stacked** instrument's lines put each label over its box,
  and **group mode** is the same card. A long value wraps in its card
  rather than widen the page. A closed branch stays dimmed, a Require
  branch's marker stays on the label, and a locked, submitted or closed
  assignment's card is read-only as its row is.
- **The visibility grid stacks.** An audience is a block, each window
  (*Session ongoing*, *Responses released*; the cell's `data-label`) a line
  with its label beside its pill.
- **Progress pills and the constraint line** read from the left.
- **The page's sides are 12 px** and its foot 24 px (40 px each on a wider
  screen); a card keeps its 16 px padding. This rule is in `base.html`'s
  shared stylesheet, so it applies to any page under 640 px.
- **The action row's buttons share its width**, with Prev / Next on a line
  of their own. Each centers its label across and down: Cancel is a link,
  and a link's text does not center itself down as a button's does.
- **The bottom action row floats**: sticky at the screen's foot, with
  clearance for a home indicator, so Save / Cancel / Submit stay in reach
  down a long list. Only once the top row has scrolled out of view: a
  script on the surface marks the bottom row `rs-action-row-float` then,
  so the two sets never show together. With no script (or no
  `IntersectionObserver`) it stays in place. It remains the form's own
  row, so it posts as ever.
- **Addresses and codes break anywhere** (`overflow-wrap: anywhere`)
  rather than push the page wider.

### Branching between response fields

The builder side is `spec/instruments.md` § "Branching between
response fields". Under **Show**, the default, a **governed** field's cell can be answered only
while its **parent**'s branch is open and its parent itself applies.
A governed field may itself be a parent, one level down, so a field
applies only while every branch above it is open or Require. It is judged, per row, on the values
the page shows (`applicable_field_ids`,
`app/services/responses/_branching.py`), so an already-answered but now
out-of-scope value still renders. A **group row** (below) is judged on
its representative assignment's own answers, since the group shares one
answer to the parent.

A closed governed cell renders **muted** (`td.rs-branch-closed`) and its
input **disabled**, titled with its own parent's condition (a cell
closed by a branch further up still names its parent's) — `views.branch_condition_label`: `"Opens when Rating ≥ 4"`, or, for a
range, `"Opens when Rating ≥ 2 and ≤ 4"` — the field's
name first, then both ends, never `"2 ≤ Rating ≤ 4"`. A value the
page closes over **stays visible, greyed, and isn't sent**, so if the
branch is still closed when the reviewer saves, the save rule deletes
it (see below); reopening the branch brings the greyed value back live.

**A live inline script** re-judges each parent cell as the reviewer
edits it (`input` / `change`), mirroring `branch_is_open`: an empty or
non-numeric answer closes a numeric branch; `is` opens on any of the
condition's listed options, `is_not` on none of them. A range condition
(`in_inc` / `in_exc` / `out_inc` / `out_exc`) opens the script's `isOpen`
the same way `branch_is_open` does: the answer parsed against `branch_value`'s
`low to high`, low strictly below high, and **inclusive on *is outside*
counts the ends as outside** — `out_inc` opens at the ends themselves,
`out_exc` does not. It only keeps the page honest — the server
re-judges on Save / Submit regardless.

**Under a require-mode parent** (`branch_mode = require`)
the governed cells never close on the parent's answer: every one is
answerable whatever it is, and is **required exactly while the condition
holds** (`required_field_ids`), its own `required` ignored — an
unanswered parent holds nothing. A Show branch above a Require branch
still closes it: its cells are then muted and disabled, and not
required. The parent cell carries
`data-rs-branch-mode="require"`. On the parent's answer the script
toggles only the "(required)" in each governed control's label, never
`disabled` or `td.rs-branch-closed`; only a closed Show branch above
closes the cell. The cell has **no title**: the page doesn't say
why a field became required; the mark appearing is enough. Its header takes
the `*` whatever its own `required` (`may_be_required_field_ids`), and
the save rule never removes its answer on the parent's answer; a closed
Show branch above drops it, as it would any closed field.
A hidden governed field is never required under Require, and has no
cell anyway.

**The save rule**, "a closed branch holds no value"
(`app/services/responses/_branch_rule.py`), runs after every write of
`Response` rows — Save, Submit, the group fan-out, and the responses
import — so a governed answer never outlives its branch closing. A
governed value typed in the same request as a parent value Save
refuses is **held back as an error**, not written and then deleted: the
reviewer sees `"Kept until {parent label} is fixed."` beside the
parent's own error, and both come back with their typed text. With
script on, the browser's range check and the page's inline step check
stop such a Save before it posts whenever the page's bounds match the
stored ones, so in practice the held answer is reached without
JavaScript or by a direct POST.

**A governed field can be required too.** It is required, and counts
missing, only while its branch is open for that row
(`responses.required_field_ids`); closed, it is neither, and holds no
value under the rule above. The column header keeps its trailing `*`
regardless of branch state, but a closed cell's control drops
"(required)" from its `aria-label` — server-rendered from
`required_now` (a fact separate from `branch_open`, carried as
`data-rs-required`) and re-toggled live by the same inline script that
re-judges the branch. The submit gate (below) and the per-instrument
pill and status icon above all count a row's open required fields, not
a fixed per-instrument set — a reviewer whose only empty required field
sits behind a closed branch is complete and is not reminded.

### View shape

The route builds the table data in `_surface_context` as
`instrument_groups`, a list of plain dicts, one per instrument:

```python
{
  "instrument": Instrument,
  "is_group": bool,
  "heading": InstrumentHeading,
  "intro_layout": str,
  "position": int,
  "rows": [
    {
      "assignment": Assignment,
      "cells": [{"field": InstrumentResponseField, "value": str, "placeholder": str, "governed_by": str, "branch_open": bool, "required_now": bool, "may_be_required": bool, "branch_mode": str, "branch_hint": str}, …],
      "display_cells": [{"field": …, "label": …, "value": …, "is_profile_link": bool}, …],
      "sort_values": {display_field_id: str},
      "is_complete": bool,
      "missing_count": int,
      "required_count": int,
      "submitted_at": datetime | None,
      "answer_count": int,
      "unsubmitted_count": int,
      "accepting": bool,
      "show_values": bool,
      # group rows only: "group_identity", "group_label" (below)
    },
    …
  ],
  "help_block_items": [InstrumentResponseField, …],
  "display_fields": [{"field": …, "label": …, "is_profile_link": bool, "width_px": int | None}, …],
  "identity_width_px": int | None,
  "response_field_width_by_id": {response_field_id: int},
  "has_custom_widths": bool,
  "constraints": [{"label": str, "summary": str}, …],  # empty when stacked
  "response_layout": str,
  "display_layout": str,
  "constraint_by_field_id": {response_field_id: str},
  # stacked layout only, else None (or an empty set):
  "stack_compact_ch": int | None,
  "stack_label_px": int | None,
  "stack_input_px": int | None,
  "stack_col_px": int | None,
  "stack_compact_ids": {response_field_id, …},
  "show_status_col": bool,
  "completion": GroupCompletion,
  "visibility_rows": […],
}
```

Keep this dict shape stable — the large-table ergonomics work
(see "Large-table ergonomics" below) builds on the same
payload, and it would also feed a future JS-driven grid
unchanged should one ever be adopted.

### Group-scoped instruments

A **group-scoped instrument** (`Instrument.group_kind` non-null)
renders differently. Its canonical design lives in
[`spec/instruments.md`](instruments.md) § Band 1 (the operator-
authoring side) and [`spec/assignments.md`](assignments.md) §
group-scoped fan-out (the storage + collapse-on-read side); the
reviewer-surface specifics:

- **One row per group, not per reviewee.** The reviewer's
  rule-eligible assignments for the instrument are partitioned
  into groups — two reviewees share a group iff they share the
  same value for every group-boundary tag (`responses.group_keys`);
  the boundary decides membership, not the label.
  Each group is one table row. `_collapse_group_rows` in
  `routes_reviewer/_surface/_group_collapse.py` does the collapse; the
  lowest-id **included** member assignment is the row's
  **representative** —
  the response inputs key off its ordinal on the page (Form HTML
  mechanics) and the write fan-out spreads the answer to every member of the
  group. A branch's cells (above) are judged on the representative's
  own answers, carried into the collapsed row along with its cells.
- **`Group` identity column** replaces the `Reviewee` column and
  the per-reviewee display columns. Its first line lists the members,
  always (Name stays shown on a group instrument): the first
  `GROUP_MEMBER_NAME_LIMIT` (10) names, then a `+N more` suffix. Below
  it come the values of every visible `reviewee.tag_*` display field on
  the lowest-id member, in Band 3 order — the tag pills the operator's
  Band 2 preview shows — falling back to the boundary tag values when
  none yields a value. The layout (`views.display_layout_for`, `joined`
  or `stacked`) sets the tags' form, not bold in either: `joined` one
  `.rs-df-line` of comma-joined values, `stacked` one `Label: value`
  `.rs-df-line` per tag, the label muted, as an individual row's. No
  separate display-field columns render. When the group is a
  self-review group, a
  `.pill.pill-info` **Self review** follows on its own line: every
  member's assignment is flagged then, so the representative's flag
  speaks for the group.
- **Row order** follows the tags shown: see `spec/sort_by_reviewee.md`
  "Group-scoped instruments".
- **Fixed table layout.** The group table is `table-layout: fixed`
  (`table.rs-group-table`): the `Group` column is pinned to a
  third of the table width (`th.rs-group { width: 33% }`), and
  the response columns auto-distribute the rest. A `max-width`
  on an auto-layout cell is only a hint browsers ignore, hence
  the fixed layout. Numeric response columns are pinned to a
  `ch`-width via `views.numeric_column_ch_width(field)` — the
  wider of the header label (plus the `required` mark + sort
  button) and the field's min/max digit span — so a small-range
  input (e.g. a 1-5 Rating) does not sprawl. The trailing status
  column is `th.rs-status`, a fixed `4ch` (item 4 of the column
  list). Their per-type
  `rs-narrow` / `rs-textlong` hints are dropped (under fixed
  layout `width: 1%` would collapse the column).
- **One error / one missing entry per group.** Validation runs
  on the raw upserts before the write fan-out, and
  `_compute_missing_required` reports one entry per
  `(instrument, group_key)` — a bad or missing group answer
  surfaces once, not once per member.
- **Operator preview** renders group-scoped instruments collapsed
  the same way the reviewer surface does, because it goes through the
  same `_surface_context` path. There is deliberately **no**
  preview-only context builder: one that un-collapsed groups is
  exactly the drift the shared path exists to prevent.

The collapsed row carries the same dict shape plus a
`group_identity` block (`tag_line` / `tag_items` / `member_names` /
`extra_count`) and a `group_label`; the
instrument group dict carries `is_group: bool`, which the
template branches on.

---

## Missing required flow

Submit is a **hard gate** on missing required, session-wide. There is
no acknowledge-and-submit-anyway path; the reviewer must fill (or the
operator must loosen the `required` constraint on) every required
field before the submit lands.

1. Reviewer hits Submit on any page with at least one required field
   blank anywhere in the session.
2. Server returns 400 + re-renders the page they were on (whichever
   `{page_n}` they submitted from) with the full-width
   `.rs-missing-card` below the header, enumerating the gaps as
   `#N Label: Reviewee X — field Y` so the reviewer knows which
   instrument to find.
3. The reviewer fills the gaps (using the per-page navigation
   to reach each one) and re-clicks Submit. There is no checkbox and
   no `acknowledged_missing` audit detail. The flag that turns the
   status column on after a failed Submit is `show_incomplete_marks`.

The card carries a Cancel link back to the originating page so the reviewer can also dismiss the warning without scrolling
through the form (URL bar leaves the POST-only `/submit` endpoint
behind). A GET on that address lands back on the page (§ *URL pattern*).

---

## Lifecycle gating

A reviewer can only mutate state (Save / Submit / Clear) when **all
three** of the following hold:

1. `ReviewSession.status == "ready"` (operator has activated the
   session).
2. `Instrument.accepting_responses == true` on the instruments the
   reviewer writes to. Accepting is session-wide (`spec/lifecycle.md`):
   Activate sets it on every instrument and the review's end, Close session,
   Revert or Archive clears it on every instrument, so the gate is effectively
   one switch per session.
3. The review's end hasn't passed (`session_lifecycle.review_end`: End,
   or with no End, Release responses from; neither set counts as open).

**One exception: a reviewer's own End** (`spec/lifecycle.md` §4.1). On an
`expired` session whose responses are not yet releasing, an operator may set
one reviewer's End past the session's. Until it, that reviewer alone writes
as in a `ready` session, on every instrument they hold an included
assignment in; conditions 1 and 2 are not read, and condition 3 is read
against their End. Their surface renders open (inputs enabled, Save /
Submit / Clear and Recall offered, no closed banner), the header reads
"Deadline: {their End} ({zone}), extended for you" with the offset taken at
that moment, and their saved values show (the `while_ongoing` window,
`spec/visibility_policy.md` §2.2). Everyone else's surface is unchanged.
Once their End has passed (or the release starts), the surface is the closed
one again, and a refused write reads "Your extended deadline, {their End}
({zone}), has passed, so {outcome}." in place of the session's deadline
sentence.

**One exception to the exception: closed early.** A reviewer an operator
closed with *Close now* (`reviewers.closed_early_at`, `spec/lifecycle.md`
§4.1) may not write while the session is `ready` or `expired`, whatever the
three conditions or their own End say. Their surface renders closed (inputs
disabled, no Save / Submit / Clear or Recall), the header reads "Your review
was closed on {date}" in place of the deadline line, and a refused write
reads "Your review was closed on {when} ({zone}), so {outcome}." (cause
`closed_early`, ahead of the other causes). For their own read-back they
follow the session's after-close window, not `while_ongoing`
(`spec/visibility_policy.md`). Everyone else's surface is unchanged.

Failing any of those three (and holding no running End of their own), or having no included assignment, refuses
a Save / Submit / Clear POST with **HTTP 403** (`_write_refusal`). A
session closed or reverted after that check, before the service's
locked re-check (`spec/lifecycle.md` §8.3), is refused the same way,
its cause read afresh once the write is rolled back. The
refusal renders the page again rather than the standalone error page,
which would throw away what the reviewer typed:
the page the reviewer was on (page 1 for Clear, and for a page number
out of range), read-only as a GET would now show it, or the pre-open
page when the session is neither `ready` nor `expired`. A
`.rs-missing-card` (`data-rs-write-refused`) names the cause in one
sentence, ending "so your last changes weren't saved" (Save), "so your
answers weren't submitted" (Submit) or "so your answers weren't
cleared" (Clear). The first cause that applies, in this order, wins:

| Cause | Opens with |
|---|---|
| `expired` | "This review has closed", or, when a real End closed it, the deadline sentence below |
| `draft` or `validated` | "This review is not currently open" |
| no included assignment | "You have nothing to review in this session right now" |
| `ready` and past End | "This review closed at its deadline, {deadline} ({zone})" |
| `ready` and past the review's end with no End (Release from ended it) | "This review has closed" |

The deadline sentence is named only when the session has an End and End
closed it: while the session is still `ready` past End, or `expired` with its
instruments closed by the end (`lifecycle.closed_at_deadline`). The operator's
**Close session** before End, and a release that ended a review with no End,
read "This review has closed". Recall refuses past the review's end the same
way (403, "This review has closed, so your submission can't be recalled.").

These causes win over a stale form: only a write the session would
accept is checked against its page digest (Form HTML mechanics), and a
mismatch there is the one refusal answered with **HTTP 409**, cause
`page_changed`, opening "This page changed after you opened it".

Under it, `data-rs-unsaved-answers` lists every value the POST carried
that isn't blank, as plain text read from the raw form (leading and
trailing whitespace kept, which a save strips), so it can be copied out
(`app/web/views/_refused_write.py`).
An entry is labeled `{instrument}: {reviewee} — {field}` only when a GET
would show that row now: an included assignment of this reviewer, on a
visible field, in a `ready` or `expired` session, named by an ordinal
the page has. Answers map to rows only when the form's page digest
matches the page now, so a stale form's values are never
listed under rows they weren't typed into. Any other value (an excluded
row, a session that never opened, an ordinal the page doesn't have, a
stale form) is listed bare, so the card labels only the reviewer's own
included rows on visible fields.
Every typed value is listed, changed or not, whatever row it names:
echoing only some would tell the reviewer which rows are theirs, or what
is stored where the visibility setting hides it. Clear carries none.

GET requests behave differently depending on which gate fails:

- **Session `archived`.** The gate (`require_reviewer_in_session`)
  answers a bare 404 before anything else, for a GET or a write: once
  archived a session is off limits to participants.
- **Session `draft` or `validated`.** The route short-circuits to the
  **pre-open page** (`reviewer/pre_open.html`, § "Pre-open page"
  below): "This review is not currently open." No response form is
  rendered. A refused write on such a session renders the same page
  with its refusal card (above).

- **Session `expired`** (the operator closed it, or the review's end
  did). The surface
  renders as for a `ready` session whose window has closed, below:
  read-only, with no Save, Submit or Clear.

- **Session `ready`, response window closed**
  (`accepting_responses=false` on every instrument, because the
  review's end passed; the operator preview never shows this state,
  since it forces `accepting` on, § "Operator preview mode"). The editing
  surface degrades to read-only:

  - Every input renders `disabled`.
  - In both action rows: Save / Cancel / Submit hide, plus the
    vertical divider that separated them. The Prev / Next page-nav
    links stay so the reviewer can walk through their other
    pages.
  - The Danger Zone card hides (no Clear all).
  - A `.banner.banner-warning` lands under the header rows
    explaining the state, e.g. "This session is no longer
    accepting responses." Three variants, depending on whether the
    reviewer may read their own values back, across the session's
    instruments:
    - "Your previously saved values remain visible below in
      read-only form." (all shown)
    - "Your previously saved values aren't shown now: they are visible
      only while the review is open and while responses are released,
      as the operator sets." (all hidden)
    - "Some of your previously saved values are hidden by the
      operator's visibility setting; the rest remain visible in
      read-only form." (mixed)
    On a hidden row, branches are judged as if unanswered, so a governed
    cell's muting does not reveal a hidden parent answer.

- **What a reviewer reads back once responses close.** The
  instrument's `peer_reviewer` visibility policy decides
  (`spec/visibility_policy.md` §2.2), through
  `visibility_policies.reviewer_sees_own_responses`:

  | Session | Own saved values |
  |---|---|
  | `ready`, before the review's end | Shown. That is the `while_ongoing` window (`is_ongoing`), whose reviewer cell is Raw by rule. |
  | `expired`, this reviewer's own End still ahead | Shown, to that reviewer only: the `while_ongoing` window is open for them. |
  | `ready`, past the review's end (the close not yet run) | Hidden, as for `expired`: the window ends at the end itself. |
  | `expired`, release window open | Shown when the "Responses released" cell is Raw. Hidden when it is off. |
  | `expired`, release window not open | Hidden. Visibility exists only while ongoing and in a release window, so past End a reviewer reads nothing back outside one. |
  | `archived` | Not reachable: the gate answers 404. |
  | `draft` / `validated` (after Revert) | Hidden. The surface shows the pre-open page; the summary and its CSV show nothing. |

  "Own saved values" means the reviewer's stored answers, submitted or
  still drafts, the same rows the surface always rendered.

  The same rule decides the summary page and its CSV, per
  instrument: a hidden instrument is left out, and a banner says some
  or all responses are not shown; with none shown, the CSV link goes.

### Close at the review's end

The review's end (End, or with no End, Release from) is observed by
whichever trigger reaches it first: the in-app clock's pass
(`spec/lifecycle.md` §8.3) or, as a backstop, the requests below.
The reviewer surface GET (`/me/sessions/{id}/{page_n}`), its save,
submit, clear and recall POSTs, and the operator Instruments page GET
run `lifecycle.observe_deadline(...)` before reading state; the summary,
its CSV, `/me`, results and collation do not. The first trigger past
the end:

- Flips `Instrument.accepting_responses` to `false` on every
  instrument in the session.
- Stamps `Instrument.deadline_closed_at = now()`.
- Emits one `instrument.closed` audit event per instrument with
  `detail.reason = "deadline"` (`"release"` with no End).
- Moves the session `ready → expired` (`session.expired`, no actor), also
  when the instruments were already closed; with a real End it writes
  `session.deadline_reached` too (`spec/lifecycle.md` §4).

The close is idempotent — later triggers see the session already
`expired` and the instruments stamped, and skip the side-effects.

Before the end (or with none) it heals the other way on a
`ready` session: any instrument left with `accepting_responses =
false` is reopened, its `deadline_closed_at` cleared, with one
`instrument.opened` audit event per instrument and `detail.reason =
"session_wide"`, since accepting is session-wide and nothing else
would reopen it.

---

## Identity matching

A signed-in user is matched to `Reviewer` rows by
`participants.Viewer` (`app/services/participants.py`;
`spec/audience_and_identity_model.md` "Identity match"). A row bound to a
directory account matches only that account's principal for this
request. Every other row matches by **case-insensitive email equality**,
folded by `normalize_email` in `app/services/email_identity.py`: strip
whitespace, then `str.lower` (deliberately not `casefold()`, which would
merge distinct mailboxes such as `ß` and `ss`). Four callers apply it,
each slightly differently:

- **Session surface** — `require_reviewer_in_session` in
  `app/web/deps.py` matches in Python and admits only
  `status == "active"` rows; inactive / removed reviewers get a 404.
  When one account holds two active rows in the session (one given by
  mail, one by sign-in name), the gate takes the **lowest id**, so the
  same row answers on every request.
- **Dashboard** (`/me`, `app/web/routes_reviewer/_dashboard.py`) —
  matches in SQL through `Viewer.clause`: a bound row by principal, an
  unbound row by `func.lower(func.trim(Reviewer.email)) == normalize_email(user.email)`
  (and the same on reviewee and observer rows),
  also `status == "active"` only. Its reviewer row per session is the
  lowest id, as the gate's. SQLite's `lower()` is ASCII-only
  while Postgres's is Unicode-aware, so the two sides agree on ASCII
  addresses only.
- **Role chip strip** (`build_role_chips`,
  `app/web/routes_reviewer/_shared.py`) — matches each roster through
  `Viewer.matches` in `id` order, so its reviewer pill describes the
  lowest-id row, the one the gate opens.
- **Invitation landing** (`/me/invite/{token}`,
  `app/web/routes_reviewer/_invite.py`) — matches the invited row
  through `Viewer.matches`, after `invitations.lookup_invitation_by_token`
  has resolved only an `active` reviewer's invitation on a session
  that is not `archived` (an archived session's token answers the same
  404). An inactive reviewer is treated as if not a reviewer at all: their token answers 404 as an unknown one does — the
  answer the surface gives a signed-in non-reviewer — for whoever
  follows it, and the visit records no open (no `opened_at`, no
  `invitation.opened` event). An active reviewer's token followed by
  someone else gets the 403 mismatch page.

A session can have multiple reviewers, each tied to a distinct user. A
user holds at most one reviewer row by address (a duplicate address is
refused), but one directory account can hold two rows given by different
addresses; the lowest-id rule above resolves it. Whether to refuse such
duplicates at upload is undecided.

The same rule applies to
`Reviewee.email_or_identifier` (for `require_reviewee_in_session`)
and `Observer.email` (for `require_observer_in_session`) — see
`app/web/deps.py`. The `/me` dashboard uses the same pattern for
its cross-role union query (inline in
`app/web/routes_reviewer/_dashboard.py`).

---

## Operator preview mode

The operator-side preview lives at
`/operator/sessions/{id}/preview-surface/{page_n}`. Its doors are the Progress pill on the Invitations table and **Open
reviewer surface** in the Review Progress card of the per-reviewer
drill-in (`spec/operations_pages.md` § *Per-row drill-in*).
It opens in a new tab and passes `?reviewer_email=`. The route
renders this template through the same `_surface_context` plumbing the
live reviewer route uses, with three `preview_mode=True` adjustments:
the deadline observer is skipped (no DB mutation on a deadline
crossing), `accepting=True` is forced on every row so the form renders
interactive regardless of session lifecycle, and the action-row
Prev/Next URLs are rewritten via a callback so they point back at the
operator-side preview route. `/preview` (singular) is a permanent (308)
redirect to `/preview-surface/1`.

In preview mode:

- The chrome `top_bar` block calls `super()` so the operator header
  (with breadcrumb back to the session) renders instead of the
  participant bar, which has no breadcrumb row.
- `body_class` drops the `reviewer` modifier (stays `body.ui-v2`).
- The preview-mode banner (`.banner.banner-info`) renders at the top
  of the body:

  > **Operator view.** The reviewer's own surface, showing their saved
  > responses to the fields still being collected. **Nothing you type
  > here is saved** — the form is inert and Save, Cancel and Submit are
  > disabled — and the session-status, deadline and acceptance gates do
  > not apply.

  It opens with **Operator view**, not *Preview*: the surface is
  reached to inspect a real reviewer as well as to preview a
  configuration, and one neutral sentence is true from both doors.
- The reviewer write-path `<form>` wrapper is replaced by a plain
  `<div>` so no `formaction=` can re-target a write endpoint. The
  action row still renders (so the operator sees the form chrome
  exactly as the reviewer would), but Save / Cancel / Submit
  render as inert disabled `<button>` elements; Prev / Next remain
  functional and walk the operator through every operator-defined
  page. The danger zone (Clear all responses) doesn't render.
- Inputs render enabled (because `accepting=True` is forced), so
  the operator can type into the form to test it; their keystrokes
  go nowhere because the surrounding `<form>` is a `<div>` and the
  Save/Cancel/Submit buttons are disabled.
- The role strip shows the previewed reviewer's own line followed by a
  static `Reviewer` pill (§ *Role-navigator chip strip*), so the
  operator sees what that reviewer sees of their own entry.
- The header renders normally — `_surface_context` builds
  the rollup pill and the per-page status pills the same way as for the reviewer. They
  can differ in one case: preview does not apply the reviewer's
  read-back policy, so once responses close, a page whose saved
  values the reviewer may not read back can read `in_progress` here
  where the reviewer sees `not_started`.
- **Real-row rendering.** The preview shows the selected
  reviewer's real assignments (no synthetic-row padding). When
  `?reviewer_email=…` is unset, the route defaults to the first
  reviewer in the session (alphabetical-by-email); an unmatched value
  redirects to Invitations **carrying the address as `?no_match=`**,
  which that page renders as a notice naming the lookup that failed.
  A blank or whitespace-only value carries nothing — it
  resolves to `None` only when the session has no reviewers, which is
  not a typo to report. Manage Invitations re-checks the address
  against its own roster before rendering, so a hand-typed `no_match`
  for a reviewer who exists renders nothing.
- **The dropped-fields notice renders here too.**
  *"Some saved responses are no longer collected: …"* names fields the
  reviewer has an answer on that the operator has since made inactive
  (the row's name chip in Band 3; the field's `visible`). When
  inspecting a real reviewer a dropped field is exactly what the
  operator needs to know, since the form omits it silently.
- **Read-only side-effects.** The preview GET emits no audit
  events and **does not** call `lifecycle.observe_deadline(...)`
  — opening a preview must never flip `accepting_responses=false`
  even if the session deadline has lapsed.

---

## Dashboard (`/me`)

The participant lobby — where a signed-in user lands directly (no
invitation token) or via "User Lobby" from any session-scoped
chrome. Lists **every session the signed-in user touches in any
participant role** (reviewer / reviewee / observer), as a
cross-role union. The query hits all three rosters
(`reviewers`, `reviewees`, `observers`) matched as
*Identity matching* above; only `status == "active"` rows contribute; an **archived
session is left out** for every role; the
result is deduplicated per session and sorted newest-created first
(`created_at`, then `id`), so an operator's edit never moves a row.

**The `reviewee` role additionally requires a currently-resolving
visibility grant.** An active, email-identified
roster row is necessary but not sufficient: at least one instrument in
the session must grant the reviewee a mode inside the open
response-release window (`visibility_policies.reviewee_has_current_grant`). Without one the
`reviewee` entry never enters `roles`, so the session contributes no row
at all unless the user holds another role on it — the role is gated, not
the row. Reviewers and observers are not grant-gated. Full contract in
`spec/participant_model.md` §5 and `spec/role_landing_and_visibility.md`
§4.

Reviewer-specific columns (Reviewer status, deep-link target)
populate only when the user is an active reviewer on that session;
reviewee-/observer-only rows show `—` in those cells.

- **H1** — "User Lobby".
- **Body** — single `.card` containing a `<table>` (one row per
  session, in the order above). **Six columns:**
  - **Session** — session name, with per-role pills on a second
    line below it. The session name itself links to
    the highest-priority reachable role in order Reviewer →
    Reviewee → Observer (first role whose `enabled == True`);
    plain text when no role is reachable. Each role pill is an
    `<a class="pill pill-role-{role}">` anchor when reachable,
    a plain `<span>` otherwise.
  - **Start** — when the session opened (`sessions.activated_at`)
    once it is `ready` or `expired`; while `validated`,
    its scheduled opening (`scheduled_activate_at`); for a `draft`,
    nothing, since an `activated_at` left from before a revert is not
    a start. Formatted in the session's
    resolved zone as a `pill-count` chip (neutral data);
    `<span class="muted">—</span>` when there is none.
  - **End** — `session.deadline` formatted in the session zone,
    rendered as a `pill-error` chip (red) once `now() >=
    deadline` and `pill-count` (neutral) otherwise;
    `<span class="muted">—</span>` when null.
  - **Timezone** — `pill-count` chip carrying the compact
    GMT-offset (e.g. `GMT+8`), with `gmt_offset_zone_label` (e.g.
    `GMT+8 Asia/Singapore`, a bare `UTC` for UTC) on hover via
    `<abbr title="...">`.
  - **Session status** — one pill, one rule for every role:
    `Not open yet` / `Open` / `Available` / `Closed`
    (`views.participant_session_status`; vocabulary below).
  - **Reviewer status** — pill (`not started` / `in progress` /
    `submitted`) computed from the reviewer's `Response` rows;
    plus a paired `(N/M)` chip in the same color. A reviewer with
    no included assignment reads "Nothing assigned to you" instead
    of a `0/0`. Renders `—` when the user is a reviewee / observer
    only.
- **Notice** — `?notice=` picks one line from a fixed set
  (`views.me_notice`), shown as a
  `.banner.banner-info` (`data-me-notice`) under the H1: `summary`
  ("Your summary is available once every review is submitted.") from a
  summary that isn't ready yet, and `organizers` ("That page is for the
  people who run reviews.") from an operator page. Any other value shows
  nothing, so the query string never puts its own text on the page.
- **Empty state** — when the user has no row to show in any
  role: a single `.card` (`data-me-empty`) reading "You're signed
  in as {user.email} but there's nothing here for you right now.
  If you expected to see a review here, contact the person running
  it.", then an "About
  Review Robin" link
  (`/about?return_to=/me`). One wording for everyone it reaches
  (a stranger, a reviewee with no current grant, a deactivated
  roster row, a reviewee under a non-email identifier), so it never
  implies something is waiting. Active
  reviewers and observers always have a row, so they never see it.

**On a phone** (under 640 px) the table is cards (`rs-table`,
`rs-table-inline`), as in *On a phone* under the per-instrument table: the
Session cell heads the card, and Start, End, Timezone, Session status and
Reviewer status each sit as a `data-label` beside its pill rather than over
it.

### Cross-role union and reachability

The route (`app/web/routes_reviewer/_dashboard.py`
`reviewer_dashboard`) builds `role_links` per session — one entry
per role the user holds:

| Role | Target URL | Reachable today |
|---|---|---|
| `reviewer` | `/me/sessions/{id}/summary` (when submitted) or `/me/sessions/{id}/1` | `session_status != "not opened"` |
| `reviewee` | `/me/sessions/{id}/results` | `True` whenever the role is present — the role is itself conditional on a currently-resolving grant, so reaching this row means there is something to link to |
| `observer` | `/me/sessions/{id}/collation` | `True` on every listed row (an archived session is not listed). Per-instrument render gated on Band 3 + the session window inside `build_observer_collation_context` |

The session-name link uses the first reachable role in priority
order (Reviewer → Reviewee → Observer). Unreachable roles render
as inert `<span>` pills.

The cross-role union is built inline in `_dashboard.py` rather than behind a shared service helper.

### Session-status pill vocabulary

One rule for every role, computed by `app/web/views/_participant_status.py`
`participant_session_status`. `Open` and `Closed` say whether the
review is accepting responses; `Available` is the period after that
when one of the row's roles can still see something, which differs by
role. The first row that applies wins:

| Pill | Style | Condition |
|---|---|---|
| `Not open yet` | `pill-info` | Session is `draft` or `validated`. |
| `Open` | `pill-success` | Session is `ready` and the review's end (End, or with no End, Release from) hasn't passed. |
| `Available` | `pill-success` | Past that (`ready` past the review's end, or `expired`), and one of the row's roles can see something now: it carries `reviewee` (present only while a reviewee grant resolves), or `observer` with an observer grant resolving now (`visibility_policies.observer_has_current_grant`, session-wide, cohort-blind), or `reviewer` with a saved answer, on a field the surface still shows, of an instrument whose `peer_reviewer` setting lets them read it back (`reviewer_sees_own_responses`). |
| `Closed` | `pill-error` | Otherwise. Red matches the past-deadline pill in the End column. |

An archived session has no pill because it is not listed. The label
decides no link. The reviewer role's link still follows
`lifecycle.session_status_for_reviewer` (`!= "not opened"`, so live
on `ready` and `expired`), and the observer's is live on every listed
row (§ "Cross-role union and reachability").

### Reviewer-status pill vocabulary

Computed by `app/services/responses::session_pill_for_reviewer`
(`RollupParts.pill_state`, which the operator's Invitations page reads
too, through `monitoring.per_reviewer_progress`). The reviewer
surface's pills follow the same rule (§ "Per-page status"):

| Pill | Style | Condition |
|---|---|---|
| `submitted` | `pill-success` | At least one `Response` row exists, every required field on every included assignment has a saved value, and every `Response` row carries `submitted_at`. A new or changed answer after Submit has none, so it reads `in progress` until the next Submit. The paired counter chip is also `pill-success`. |
| `in progress` | `pill-warning` | At least one `Response` row exists, but the `submitted` rule doesn't hold. It covers both the surface's `in progress` and its `complete`, which this pill has no state for, so a page reading `complete` on the surface reads `in progress` here by design. Counter chip is `pill-warning`. |
| `not started` | `pill-info` | No `Response` rows exist for this reviewer in this session. Counter chip is `pill-info`. |

Reviewer Status renders independently of Session Status — even
on a `Not open yet` session the reviewer sees "Reviewer Status:
not started", which reads naturally alongside the session's
pre-open state. The "Edit / Re-submit" affordance lives on the
surface itself — hitting Submit once doesn't lock the form.
Submitting again replays the same logic and re-stamps
`submitted_at`.

### One row per session, never per page

A multi-page session contributes **one** row to the dashboard table —
there are no per-page sub-rows under it. Page navigation is the response
surface's own job (Prev / Next / `Page N of M`), and a dashboard that
also enumerated pages would carry a second, staler copy of the same
per-page state.

---

## Per-session summary (`/me/sessions/{id}/summary`)

A read-only capstone page that renders once the reviewer has
submitted every assigned row on a session.
`submit_redirect_url(review_session, *, fully_submitted=False)`
returns this URL when `fully_submitted` — every assigned row now has
`submitted_at` — and the bare session URL otherwise, which 303s on to
`/1`. It takes no page position: the URL slot is the
operator-defined page number, so a successful submit does not try to return the
reviewer to the page they were on. The page also stays reachable later from the
dashboard's Session column once Reviewer Status is
`submitted`.

- **Gate** — a bare 404 once the session is archived, from
  `require_reviewer_in_session` before anything else. Otherwise
  `responses.reviewer_session_state.pill_state == "submitted"`, or a
  redirect to `/me?notice=summary`, where one line says the summary is
  available once every review is submitted.
- **H1** — "Your responses — {session.name}".
- **On a phone** its per-instrument tables are cards, as the surface's are
  (*On a phone* under the per-instrument table), each value under its
  field's label.
- **Role row** — under the H1: the reviewer's own line, then the
  role-navigator chips, as on the surface (§
  *Role-navigator chip strip*).
- **Caption** — "Submitted on {YYYY-MM-DD HH:MM} ({zone})"
  built from `MAX(response.submitted_at)` across the
  reviewer's rows.
- **Hidden-responses banner** — when the visibility policy hides
  any answered instrument (§"Lifecycle gating"), a warning says some
  or all of the reviewer's responses are not shown.
- **Action row** — primary "Download my responses (CSV)"
  button linking to `/me/sessions/{id}/summary.csv` (dropped when no
  section is shown), a
  "Recall my submission" control (`POST /me/sessions/{id}/recall`),
  and a secondary "User Lobby" link. Recall renders
  only while the session is still `ready` and the review's end has not
  passed (`can_recall`): past either, the form it would land on is
  read-only and Submit is refused, so a recall would strand the
  reviewer at "Saved but not submitted". The
  route refuses the same states with a 403, and so does a Recall the
  service refuses after the session closed under it. Recall rolls the
  reviewer's submission back to draft (nulls `submitted_at`) and 303s
  to the surface so they can keep editing. Handled by `reviewer_recall` in
  `routes_reviewer/_surface/_routes.py`.
- **Sections** — one `.card` per instrument the reviewer
  responded on and may read now (§"Lifecycle gating"), in
  `(Instrument.order, Instrument.id)` order.
  Each section's `<h2>` is the instrument heading title the surface
  uses (`instrument_heading`, "Above the table" above), falling back
  to the operator label `Instrument_{session_seq}` when that title is empty —
  never `Instrument.name`; the body is a `<table>` in the surface's
  column order: `Reviewee` (`Group` on a group-scoped instrument),
  then one column per display field, then one per response field
  (carrying the field's operator-given label, in the
  instrument's authored field order, required ones marked `*`). Response
  cells render the value or `<span class="muted">—</span>` when blank.
  Group-scoped instruments collapse to one row per group, its `Group`
  cell the tag line in bold over the muted member names (`+N more`
  past the cap), or the fallback label when it has neither, mirroring
  the surface's collapse logic.
- **CSV download** — `/me/sessions/{id}/summary.csv` (same gate:
  404 once archived, else a redirect to `/me?notice=summary` until
  submitted)
  emits `{code}_my_responses.csv` (filename via
  `app.services.extracts.filename`). Same 21-column shape as
  the unified Responses CSV (see `spec/csv_contracts.md`
  §2.4), scoped to one reviewer; a per-instrument preamble +
  field dictionary appears for every instrument the reviewer
  responded on and may read now; rows of the others are left out.
  Builds via
  `app.services.extracts.responses_extract.serialize_reviewer_session_summary`,
  which reuses `_response_row_tuple` so a
  per-cell rename here flows through to every related file.

### Pre-open page (`/me/sessions/{id}/{page_n}` on a not-yet-ready session)

A dedicated **pre-open** rendering serves a reviewer who reaches a
session that is `draft` or `validated` — through an invitation, a
bookmark or an old link — instead of a 403 or a silently-disabled form.
An archived session gets no page at all: the gate answers 404. One
wording for both:
the h1 is the session name and the banner reads "This review is not
currently open.", whether the review has yet to open or was reverted to
draft. Under the headline, each when it applies:

- **Scheduled to open** — `scheduled_activate_at` in the session zone,
  on a `validated` session only (a draft can't open on its schedule
  until it is prepared again).
- **Deadline** — with its zone.
- **"Questions? Contact {help_contact}"** — when the session has one.

Then a link back to the reviewer dashboard. Under the h1, a role row
holds the reviewer's own line and a static `Reviewer` pill (this
page has no role navigator), so they can
check their details before the review opens (§ *Role-navigator chip
strip*). See
`spec/lifecycle.md` §4.1 "The reviewer write-path predicate"
for the gate semantics.

---

## Reviewee results (`/me/sessions/{id}/results`)

`GET /me/sessions/{id}/results` + `POST /me/sessions/{id}/results/acknowledge`.

**Gate** — `require_reviewee_with_current_grant` in
`app/web/deps.py`, shared by the GET **and** the
`POST …/acknowledge` companion. It composes two conditions:

1. the roster check from `require_reviewee_in_session` — an active
   Reviewee row whose `email_or_identifier` is a valid email matching
   the user (*Identity matching*); confidential reviewees (non-email
   identifiers) never pass; **and**
2. `visibility_policies.reviewee_has_current_grant` — at least one
   instrument granting them a mode inside the open response-release
   window.

**On any failure: a bare HTTP 404**, byte-identical to an unknown
session id. Unknown session, not a reviewee here, an inactive row, a
non-email identifier, and a reviewee with nothing currently granted are
one outcome with one body — a reviewee granted nothing has to be
indistinguishable from a stranger. **Not 403, and no role-naming
`detail`**: either tells the caller both that the session exists and
that they are on it, which is the disclosure the gate exists to refuse.

**No pre-release scaffolding.** A policy authored on `after_release`
whose window has not opened must render nothing — not the section with
the reviewer rows visible and only the values hidden. Rows without
values still name the people lined up to review the reviewee, before
anything has been granted to them. A preview of what a reviewee *will*
see belongs on an operator surface.

**Body** — per-instrument sections built by
`app/web/views/_reviewee_results.py::build_reviewee_results_context`,
filtered through the per-instrument `reviewee` visibility policy.
Three rendering modes:

- **raw** — one row per reviewer with an included assignment to this reviewee, identified (name + email in the identity column); one who has not submitted shows empty value cells.
- **anonymized** — same per-row table, every identification cell (Reviewer + display fields) replaced with a muted em-dash.
- **summarized** — one aggregate row; identity column header "Summary" carrying two counts; per-field cells per data type (Integer/Decimal: Average / Median / Min / Max / N; List: per-choice frequency; String: total + average length). Em-dash placeholders at zero responses.

Full mode / window semantics in `spec/participant_model.md` §4.1 and `spec/visibility_policy.md`.

**Acknowledge card** — always rendered at the foot; bottom-right half-width, blue emphasis (`rs-acknowledge-card` in `base.html`). Checkbox gates the submit button; post-acknowledgement collapses to a confirmation strip + `pill-success` in the page header. `POST …/acknowledge` calls `reviewees_service.acknowledge_results` (idempotent, emits `reviewee.results_acknowledged`), 303 → GET.

Route: `app/web/routes_reviewer/_results.py`. Registered before
the catch-all `_surface` routes in
`app/web/routes_reviewer/__init__.py` so `/results` is not
captured as a `{page_n}` value.

---

## Observer collation surface (`/me/sessions/{id}/collation`)

`GET /me/sessions/{id}/collation`.

**Gate** — `require_observer_in_session` in `app/web/deps.py`:
the authenticated user must have an active Observer row whose
`email` matches the user (*Identity matching*). On mismatch: a bare **HTTP 404**,
byte-identical to an unknown session id. Not a 403, and no role-naming
`detail` — either confirms the session exists to a caller who should
not learn that.

Observers are **not** grant-gated the way reviewees are: being appointed
an observer is not a disclosure *about* the observer, so the surface
opens in every lifecycle state but archived, where the gate answers 404,
and simply renders nothing until their window
does.

**What renders** — reviewer-surface chrome (`reviewer/collation.html`)
plus the per-instrument 3-row collation table (reviewer-side
aggregates / reviewee-side aggregates / conditional CSV download);
see the cohort-consumer routes in
`app/web/routes_reviewer/_collation.py`.

Route: `app/web/routes_reviewer/_collation.py`. Also registered
before the `_surface` catch-all.

---

## Role-navigator chip strip

A shared partial rendered as the page header's participant row (§ 3 of
the page anatomy, under the title row and the session description) on
the four role-specific surfaces, so a multi-role user can swap surfaces
without going back through `/me`:

| Surface route | Template | `active_role` |
|---|---|---|
| `GET /me/sessions/{id}/{page_n}` | `reviewer/review_surface.html` | `"reviewer"` |
| `GET /me/sessions/{id}/summary` | `reviewer/summary.html` | `"reviewer"` |
| `GET /me/sessions/{id}/results` | `reviewer/results.html` | `"reviewee"` |
| `GET /me/sessions/{id}/collation` | `reviewer/collation.html` | `"observer"` |

`/me` itself carries no strip: it is what the strip lets a user skip.
The reviewer surface includes it in every mode. The operator preview
(§ *Operator preview mode*) has no navigator, because its links would
lead to the inspected reviewer's other surfaces: it gets one static
`Reviewer` pill (active, not a link) in its place, so the reviewer's own
line below has the row it reads on for the reviewer. The pre-open page
does the same.

**Builder** — `build_role_chips(db, *, user, review_session,
active_role)` in `app/web/routes_reviewer/_shared.py`. It returns one
chip per role the signed-in user holds on the session, in
`_ROLE_PRIORITY` order (`reviewer` → `reviewee` → `observer`); roles
the user does not hold are absent, so a single-role user sees one
chip. Each chip carries:

| Key | Type | Meaning |
|---|---|---|
| `role` | `str` | `"reviewer"` / `"reviewee"` / `"observer"`; the CSS class is `pill-role-<role>` |
| `target` | `str` | URL this chip links to (only used when `active == False` and `enabled == True`) |
| `active` | `bool` | `True` for `active_role`, which the route knows from its own URL — full color, no anchor |
| `enabled` | `bool` | `True` when the role's surface is currently reachable |

Membership is matched in Python through `Viewer.matches`, never a SQL
`lower()` (whose behavior differs between SQLite and Postgres): a row
bound to a directory account by this request's principal, any other
row by `user.email` folded through `normalize_email`. The rule is the
one § *Identity matching* defines, and is part of this contract. The
matches are an `active` `Reviewer` by `email`, an `active` `Reviewee`
that passes `participants.is_email_identified` by
`email_or_identifier` (confidential and non-email reviewees never
match), and an `active` `Observer` by `email`, each the first in `id`
order, as the gates take it.

Reachability mirrors the dashboard's `role_links.enabled` logic, for
all three roles rather than only the reviewer:

| Role | Target | Chip |
|---|---|---|
| reviewer | `/me/sessions/{id}/summary` once the reviewer's pill is `submitted`, else `/me/sessions/{id}/1` | Reachable when `session_status != "not opened"`; grayed otherwise (a `draft` or `validated` session, where the surface answers with `reviewer/pre_open.html`). |
| reviewee | `/me/sessions/{id}/results` | **Omitted entirely** unless `visibility_policies.reviewee_has_current_grant` resolves — not grayed. A grayed chip still says *you are a reviewee on this session*, which is the disclosure `/me` stops making, so the chip goes with the role. |
| observer | `/me/sessions/{id}/collation` | Present and live for any active observer. (No chip is built on an archived session: every participant page answers 404 there.) |

**`build_role_chips` must not answer from roster membership alone.** A
membership-only answer hands a user who holds another role on the
session a live Reviewee chip pointing at the 404 `/results` gives them
— the same contract applied on `/me` and not one door over. Each
surface asks the question for itself: a caller on `/collation` has
passed the observer gate and nothing else, so their reviewee chip needs
its own answer.

**Template partial** — `reviewer/_role_chips.html`, inside a
`<div class="rs-role-nav">`. An empty list renders nothing. Each chip
is a `pill pill-role-<role>` labeled with the capitalized role name:

- active → `<span>` with `rs-role-nav-active`;
- not active, enabled → `<a href="{{ chip.target }}">` with
  `rs-role-nav-muted`;
- not active, not enabled → `<span>` with `rs-role-nav-muted`.

**The reviewer's own line.** On the reviewer surface, the per-session
summary and the pre-open page (`/results` and `/collation` have the reviewee's
and the observer's lines, below), the partial
takes an optional
`reviewer_self_fields` and renders it in a muted `.rs-self-info` span
**leading the row, before the role pills**, so it never splits the pills
of a reviewer who also holds another role. The span is absent when the list
is empty. The list comes from `views.reviewer_self_line_for`
(`app/web/views/_reviewer_self.py`): the fields the session selects
(`participant_info.effective_reviewer_self_fields`; the selection, its
default and its gate are in `spec/settings_inventory.md`), read from the
signed-in reviewer's own roster row, in roster order — Name, Email,
Profile, Tag 1–3.

- A field empty (or whitespace) on the row is skipped; the rest are
  separated by a decorative ` · `.
- **Name** and **Email** render as plain text.
- **Profile** renders through `_partials/profile_value.html` with the
  text `Profile`: a link for an `http(s)` value, a muted `•••` carrying
  the value for any other, nothing for an empty one.
- A **tag** renders as `<label>: <value>`, the label being the slot's
  friendly label or its default (`field_labels.resolve_pair`).

**The reviewee's own line.** On `/results` the partial takes
`reviewee_self_fields` (`views.reviewee_self_line_for`) instead, and
renders it in the same `.rs-self-info` span under
`data-reviewee-self-info` (the reviewer's is `data-reviewer-self-info`).
Everything above applies, except that Email is the row's
`email_or_identifier` and a tag takes the reviewee friendly label.

**The observer's own line.** On `/collation` the partial takes
`observer_self_fields` (`views.observer_self_line_for`) under
`data-observer-self-info`: Name is the row's `display_name`, and the one
tag reads `Tag: <value>`, the Observers page's literal label.

A page passes one of the three, so a participant holding several roles
sees only the active page's line. The selections are in
`spec/settings_inventory.md`.

The partial branches on chip state, never on role, so a fourth role
would touch only `_ROLE_PRIORITY`, the per-role branch in
`build_role_chips`, and a `.pill-role-<role>` palette in `base.html`.
A new surface adds the strip by passing `role_chips` from its route
and including the partial under its title row and the session
description; if it also renders as an operator preview, the
preview must say what the strip shows there (the reviewer surface's
static pill is the precedent).

**CSS** — in `base.html` beside the `.pill-role-*` palette, every
selector scoped under `body.ui-v2`:

- `.rs-role-nav` — `display: flex; flex-wrap: wrap;
  gap: var(--space-1); margin: 0 0 var(--space-4) 0;`
- `.rs-role-nav .rs-role-nav-muted` — `background: var(--surface-muted);
  color: var(--text-subtle); text-decoration: none;`, overriding the
  role palette so the chip reads as not selected.
- `.rs-role-nav a.rs-role-nav-muted:hover` — `color: var(--text-body);
  text-decoration: underline;`, the affordance that says clickable.
- `.rs-role-nav .rs-role-nav-active` — `font-weight: 600;`, keeping the
  role's own palette to read as selected.
- `.rs-role-nav .rs-self-info` — `align-self: center; margin-right:
  var(--space-2); color: var(--text-subtle);`, a participant's own line
  leading the pills.
- `.rs-role-nav .rs-role-nav-statuses` — `display: inline-flex;
  flex-wrap: wrap; align-items: center; gap: var(--space-1);`, the
  reviewer surface's `|` and instrument pills, which wrap as one group.
- `.rs-role-nav .rs-role-nav-sep` — `margin: 0 var(--space-2);
  color: var(--text-subtle);`.
- `.rs-role-nav .rs-role-nav-statuses-wrapped` — `flex-basis: 100%;`,
  and its `.rs-role-nav-sep` `display: none;`: pills wrapped below the
  role pills take their own line, without the `|`. The full line is what
  keeps the group from fitting back up once the `|` no longer takes
  width.
- `.rs-session-description` — `margin: 0 0 var(--space-4) 0;
  white-space: pre-line;`, the description between the title row and
  the participant row on the reviewer surface, `/results` and
  `/collation`, with no card.
- A linked chip (`a.pill.pill-role-*`) also wears the interactive-chip
  edge (`spec/ui_elements.md` "Label or control"); the `<span>` forms
  do not.

**The observer collation** applies the `responses_release_at` +
`responses_release_until` gates inside the per-instrument render only —
instrument cards fall through to the empty state when the window is
closed, with no route-level refusal.

**The reviewee results page does not work that way.** The window question is asked
at the *route*: with no instrument granting anything, `/results` answers
404 rather than rendering an empty page that names the session to its
subject. Inside an open page the per-instrument resolver still decides
what renders, so a sparse body is normal.

---

## Invitation landing (`/me/invite/{token}`)

Token redemption + identity check. Lookup is by SHA-256 hash; the
raw token is never persisted, only mailed.

Behaviour:

1. Easy Auth must be signed in (otherwise the platform redirects to
   sign-in and back).
2. Look up the invitation by `sha256(token)`. Not found → **404**,
   and an inactive reviewer's invitation, or one on an archived
   session, is not found ("Identity matching" above), whoever
   follows it. The page says the link "has
   been replaced by a newer one or is no longer valid" and points to
   the most recent email: invitations don't expire, but a fresh send or
   a Regenerate rotates the token and kills the links in earlier
   emails. An ordinary reminder reuses the current link; only one that
   falls back to a fresh invitation (no current link on file, as after a
   Regenerate) rotates it.
3. **Identity match check** — the invited `Reviewer` row against the
   signed-in user (*Identity matching*): a row bound to a directory
   account by principal, any other by `Reviewer.email` through
   `normalize_email` (strip + `str.lower`).
   On mismatch, render `invite_mismatch.html` (HTTP 403; see
   "Invitation-mismatch page" below).
4. On match, stamp `Invitation.opened_at` once (idempotent on
   subsequent visits — only the first call writes), emit one
   `invitation.opened` audit event on first open, and 303 → the bare
   `/me/sessions/{id}` (which 303s on to `/1`).

### Invitation-mismatch page

A single `.banner.banner-warning` that:

- names the signed-in address in full and the invited one **partly
  masked**
  (`views.masked_email`: the first character of the local part, `•••`,
  then the domain), because whoever holds a forwarded link sees this
  page;
- says to sign out and back in with the invited account if there is
  one, and, since that usually picks the same work account, that an
  address under another name (an alias) needs the person running the
  review to invite the address the viewer signs in with;
- shows "Questions? Contact {help_contact}" when the session has one.

Then one Secondary anchor, **User Lobby** → `/me`. There is no link
to `/auth/me/debug`'s raw sign-in claims. This is the only reviewer-side page that returns a non-200
status under normal flow **for a caller who is in the right place** —
a 403, and unrelated to the session-scoped gates. Those answer 404 to
anyone they refuse, but that is a caller in the wrong place rather than
a normal flow.

The mismatch page renders with the participant bar (no breadcrumb row;
`body.ui-v2 reviewer`).

---

## Button labels

| Where | Label |
|---|---|
| Action row, page-level slot | `Save` |
| Action row, page-level slot | `Cancel` (hook: `data-rs-discard`) |
| Action row, navigation cluster (multi-page only) | `< Previous page` · `Page {N} of {M}` · `Next page >` |
| Action row, review-level slot, after the divider | `Submit` |
| Danger Zone | `Clear all` — copy explains "every response across every page" |

The top bar's entries are `User Lobby`, `All applications`, `Guide`,
`About` and `Sign out`.

### Friendly short label vs. long description

The operator authors **two distinct strings** per instrument, both
optional:

- **`Instrument.short_label`** (`String(32) | None`, nullable) — the
  operator's reviewer-facing framing. Lands in several places, none
  of them a control: the per-instrument **H2 title**, composed per
  the table in "Above the table — heading + help block"
  (`#{N}: {short_label}` on a multi-instrument session, bare
  `{short_label}` on a single-instrument one), and the **per-page
  status pill** label (`#{N} {short_label}` — a space, not a colon;
  see "Per-page status"). The missing-required and invalid-value
  cards reuse the pill label to name each gap's instrument, and the
  same heading titles the summary page's sections and the reviewee
  results and observer collation headings. Capped
  at 32 characters at the schema layer.
- **`Instrument.description`** (`String(2000) | None`, nullable) — the
  longer per-instrument blurb. Lands as the subtitle next to the H2
  title above each table.

The system handle `Instrument.name` (`String(255)`, auto-generated
as `instrument_N` on instrument create) is **not** reviewer-facing.
It travels only in the Settings CSV and audit-event detail snapshots;
audit summaries, like operator pages, use the short label.

The 32-char ceiling on `short_label` is a **Setup-side concern** —
this surface trusts the value it's given, and the Instruments Setup
page enforces the cap at create / edit time. The H2 and the page
pill carry no truncation rule of their own — a label that slipped
past the cap renders at its full width.

---

## Out of scope

The following are deliberately deferred. They are not implemented
today but the surface is designed so they can be added later without
re-architecting; see "Designed-for-extensibility" below.

- **`beforeunload` warning** when the form is dirty.
- **Standalone submission-confirmation page for a *partial* submit.**
  A submit that closes out the whole session already has one — the
  per-session summary page. A submit that leaves pages outstanding
  returns to the surface, where the per-page `submitted` pill on the
  participant row and the status column's per-row complete icon are the
  whole signal.
- **Large-table ergonomics** (cell autosave, return-to-place,
  filter-to-incomplete) — targeted progressive enhancement. A wholesale JS data-grid swap (AG Grid or
  equivalent) is *not* planned; it is overkill for this surface and is
  recorded as an aspirational possibility in
  `guide/deferred_consolidated.md`. See "Large-table ergonomics"
  below.

---

## Designed-for-extensibility

Notes on how this surface keeps the three deferred features above
non-risky to add later. Each item lists the design call this spec
makes today + the small follow-on the deferred work needs.

### beforeunload warning

- **Today.** There is no dirty-tracking and no `beforeunload` guard.
  Every navigation is a server round-trip that drops unsaved typing
  on the current page: **Prev / Next**, **Cancel** (a GET reload),
  **browser-close**, **tab-close**, **address-bar change**, and
  **the chrome's `User Lobby` link** all lose the current page's
  unsaved edits with no prompt. The reviewer avoids loss by clicking
  Save before navigating.
- **Design call.** The template already renders the hooks the
  enhancement needs: `data-rs-save` on Save, `data-rs-discard` on
  Cancel, and a `data-rs-saved-value` baseline on every input. An
  inline `<script>` can read those to add per-page dirty tracking
  (Save-disable-until-dirty + in-place discard) and a `beforeunload`
  listener that prompts only when the form is dirty, skipping the
  intentional-discard controls.
- **Shape of the guard.** A per-page dirty marker, an intentional-nav
  flag raised by Save and Cancel so the app's own controls never
  trigger the prompt, and one `beforeunload` listener registered once.
  Both the dirty gate and the intentional-nav escape are load-bearing
  (see "How the surface works" above).
- **What lands later.** A new inline `<script>` block wiring the
  `data-rs-*` hooks — dirty tracking, in-place discard, and the
  `beforeunload` handler. No template restructuring needed; the
  markup hooks are already in place.

### Standalone submission-confirmation page

- **Where the redirect goes.** A submit that closes out the whole
  session lands on `/me/sessions/{id}/summary`, the read-only capstone
  page specified above. A submit that leaves pages outstanding returns
  to the surface, with no flash banner: the per-page `submitted` pill
  on the participant row and the status column's per-row complete icon
  are the signal.
- **Design call — one helper owns the target.** The submit route's
  redirect target is computed by `submit_redirect_url(...)` rather than
  inlined at the call site, so a new post-submit destination lands
  without touching the submit handler, its validation or its audit
  write.
- **Deferred: a confirmation page for a partial submit** — a
  "page 2 of 4 submitted" surface rather than a silent return. One
  branch in the helper plus one template; the surface itself does not
  move.

### Large-table ergonomics

`spec/visual_style_rrw.md` "Response form layout and instrument
pacing → Large-table ergonomics" pins the following as first-class
requirements (since the app's positioning depends on tabular review
artifacts at scale): auto-save, return-to-place, visible progress,
sticky column headers, filter-to-incomplete, keyboard navigation,
and column-type ergonomics. They are pursued as
targeted progressive enhancement (debounced `fetch` to `POST …/{page_n}/save`,
small inline scripts, CSS) — *not* a JS data-grid framework. (Sticky
column headers are the one item ruled out — see below.) A wholesale
grid swap (AG Grid or equivalent) is off the roadmap as overkill, and
recorded as an aspirational possibility in
`guide/deferred_consolidated.md`. Notes on how the surface stays
compatible either way:

- **Today.** Per-instrument rows render as a plain `<table>` inside
  `.table-scroll`, as does the visibility-policy card's table above
  it. Column-width hint classes (`.rs-narrow` / `.rs-status` (header only) /
  `.rs-reviewee` / `.rs-textlong`) on `<th>` / `<td>` carry the
  responsive sizing. The data driving each row is built in
  `_surface_context` as a list of dicts with stable, serializable
  keys (§"View shape" above).
- **Design call.** Keep all table-specific markup confined to
  `review_surface.html`; route handlers and view-shape adapters never
  emit HTML. Field metadata (label / data_type / validation) ships
  alongside the row data, so the ergonomics work needs no route or
  view-adapter change — and the same payload would also feed a
  JS-driven grid unchanged, should one ever be adopted.
- **Visible progress.** The session-wide status pill plus the
  per-instrument `*Required items completed` / `All items completed`
  pills carry it (see "Session-wide status pill" and "Above the table"
  above). The action row is ordered Save / Cancel / Submit / divider /
  page navigation.
- **Keyboard navigation.** Tab walks cells across a row, which the
  browser gives for free, and that is all that ships. The surface binds
  no `keydown` handler of its own; the only one that touches the
  response boxes is `base.html`'s fit script, which keeps Enter out of a
  one-line box (above), and nothing moves focus. Column-wise
  Enter / Shift+Enter movement
  is listed below as unbuilt; the two obligations it would carry are
  recorded there so they are not rediscovered.
- **What lands later.** Column-wise keyboard movement — Enter down a
  column, Shift+Enter up — which any handler must implement without
  letting Enter submit the page `<form>` and without stealing Enter
  from inside a `<textarea>`. Return-to-place (preserve scroll
  position across save / reload) is the other remaining ergonomics
  item. Cell
  autosave and filter-to-incomplete are deferred to
  `guide/deferred_consolidated.md` — pure progressive enhancement,
  built only if pilot feedback asks for them. **None of these is
  gated on any other**: each is an independent inline script against
  the markup hooks the surface already renders, and treating them as
  one all-or-nothing bundle is what a grid-library framing does to
  them.
- **Ruled out — sticky column headers.** `visual_style_rrw.md` pins
  them as first-class; they do not work on this surface and are not
  attempted. `position: sticky` on the `<th>` row does nothing useful
  here: the `.table-scroll` wrapper's `overflow-x` forces an
  `overflow-y` scroll context, so the header sticks relative to that
  wrapper rather than the window — and the wrapper has no height, so
  it never scrolls internally. The only working fix is to give the
  table its own vertical scroll viewport (a `max-height` box),
  turning a long reviewee list into an internal scroll region; that
  scroll-model change is not worth a sticky header. The surface keeps
  whole-page scroll and a non-sticky header.

---

## The bare-session URL is load-bearing

`GET /me/sessions/{id}` carries no page segment and **must** 303 to
`/me/sessions/{id}/1`. Three classes of caller depend on it and none of
them can be updated:

- **Invitation emails already sent** embed the token URL
  (`/me/invite/{token}`), which lands on `/me/sessions/{id}` once Easy
  Auth resolves.
- **Bookmarks and returning reviewers** hold the same bare URL.
- **Reviewer dashboard rows** are the one caller that *can* be
  updated, and `app/web/routes_reviewer/_dashboard.py` links them
  straight at page `1` (or at `/summary` once submitted).

No data migration is involved — the fallback is the whole mechanism.
