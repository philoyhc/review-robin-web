# Setup Pages — UI spec

Per-session **Setup Pages** are the per-entity import + edit
surfaces reachable from the chrome's Setup row:

| Page | URL | Template |
|---|---|---|
| Reviewers | `/operator/sessions/{id}/reviewers` | `session_reviewers.html` |
| Reviewees | `/operator/sessions/{id}/reviewees` | `session_reviewees.html` |
| Relationships | `/operator/sessions/{id}/relationships` | `session_relationships.html` |
| Observers | `/operator/sessions/{id}/observers` | `session_observers.html` |
| Instruments | `/operator/sessions/{id}/instruments` | `instruments_index.html` |
| Email Template | `/operator/sessions/{id}/setup-invite` | `session_setupinvite.html` |

Each Setup Page follows the same shell (chrome + Setup row +
status strip + a body of cards). The Reviewers, Reviewees,
Relationships, and Observers pages additionally render a **preview
table** of the session's current rows. Three of those four share
the **column-visibility pattern** described below — Observers
carries a single tag and no chips — and that pattern is a shared
primitive other operator tables use too. This spec is its
canonical description, alongside the per-page idiosyncrasies.

**Relationships page gate.** Every Relationships Setup route
(`app/web/routes_operator/_setup_relationships.py`) is gated by
`require_relationships_enabled_session`, which answers 404 unless
`session.relationships_enabled` is on — the **Relationships page**
toggle on New session (Session Home's **Relationships** chip), set beside
the Observers one (below). The
permission check runs first.

**Observers page gate.** The Observers Setup page routes
(`app/web/routes_operator/_setup_observers.py`) are gated by
`require_observers_enabled_session` — the page returns 404 until
the operator enables observers via the **User interface settings**
card on the Create Session form or the **Optional setup tabs and pages** field of
Session Home's **Session details** card. When
`session.observers_enabled` is `True` the page offers the same CRUD
operations as Reviewees — per-row edit, add, bulk status flips,
delete, CSV import.

**Assignments is not a Setup page.** It sits on the Operations row
and is not a per-entity Setup primitive: pair-level context lives on
the first-class `relationships` table and is authored on the
Relationships page above, while the Operations Assignments page is
the materialized-derivative surface where the operator runs the rule
engine. See `spec/operator_ui_concept.md` §5 and
`spec/assignments.md` for that page's contract.

For the cross-page chrome contract (two-row navigation, status
strip, lock cards, principles P1–P4), see
[`spec/operator_ui_concept.md`](operator_ui_concept.md). For the
Quick Setup card on Session Home that bulk-uploads into the same
import paths these pages expose, see
[`spec/quick_setup_card_spec.md`](quick_setup_card_spec.md).

## Shared body shape

Every Setup Page renders, top-to-bottom. **The four roster pages
interpose one more card**, and their real order is in § *The roster
card and the Unlock panel*: guidance, then the **roster card** carrying
the index and the Unlock panel, then the preview table. Items 4 and 6
below describe what that panel holds.

0. **Page guidance** (`partials/_page_guidance.html`).
   A `<details class="card page-guidance">` — a **half-width
   card**, not an inline band, on Instruments and Email Template. **The
   four roster pages render it full width** at the top of the page
   (`.page-guidance-wide`), where one measure would otherwise run to
   ~150 characters, so its open body sets two columns. **Closed by default**, showing one
   line: the summary `What this page is for`, set in **card-header
   type** (`--fs-h2`, weight 600 — the summary *is* this card's
   heading, so it reads as one and starts flush with every other card
   heading on the page), followed by the **same solid triangle the
   collapsible instrument cards use** (`.instrument-card-toggle-icon`,
   U+25BE) with the same rotate-180-when-open convention — down closed,
   up expanded. One disclosure glyph across the app, so an operator
   learns it once. The glyph sits **after** the text rather than before
   it: leading with it would indent the heading out of line with its
   neighbours. The native marker is suppressed both ways engines need
   (`list-style: none` and `::-webkit-details-marker`). Open, the card
   grows downwards in place.

   It fills with the shared `--card-help-*` tokens
   (`spec/color_tokens.md`), the same set `.rs-help-card` uses — which
   is why the theme customizer's facet is named `Help card` rather than
   after either caller.

   Width comes from the column the page puts it in. **The one
   exception is the macro's only argument**, `full_width` (default
   `false`), which **all four roster pages** pass: none sits in
   `.card-columns`, so none has a column to take width from. A card spanning the page and its prose being laid out
   for that span are separate things — at full width one measure runs
   past 150 characters, so the argument gives the body `column-count:
   2`. Nothing
   else is parameterized, and the summary wording still is not. Closed, the card is
   one line: `padding: 12px 16px` and `align-self: start`, so a
   stretching grid cannot inflate it to a neighbour's height.

   **Every half-width card above the preview table shares one
   `.card-columns`, not a row grid — and not two of them** (the four
   roster pages excepted; see the table below). Two
   containers look identical while everything is closed and still lose
   the point: growth in the upper one pushes both columns of the lower
   one down. A full-width card (the Activated lock card) therefore
   cannot sit between the pairs; `.card-columns` has no spanning slot,
   so it goes above the container, where its "cannot edit" notice
   reads anyway. (The lock card renders in **every** non-editable
   state, not only `ready`.) `.card-columns` is `1fr 1fr` with `align-items: start`, and
   each child is a *column* that stacks its own cards — so opening the
   guidance pushes down only what is below it in its own column, and
   the other column neither moves nor stretches. That is the whole
   reason the primitive exists; `.page-grid` and `.bottom-grid` lay
   cards out in rows and would drag the neighbour's height along.

   | Page | Placement |
   |---|---|
   | The four roster pages | **Not in the container.** The guidance card leads the page at **full width**, above everything else. `.card-columns` is absent in every state: the tag-label editor lives only in the Unlock panel (§ *The roster card and the Unlock panel*). The lock card sits above the guidance card, as elsewhere. |
   | Email Template | `.card-columns` — composer left; guidance then `Merge tags` right |
   | Instruments | `.card-columns` — guidance left, `Session deadline` right; the `Expand all` / `Collapse all` toggles sit in the deadline card |

   The summary wording is
   fixed in the macro rather than passed per page, because it is a
   repeated affordance and an operator learns a control faster when
   it reads identically everywhere; a page needing different wording
   is a finding about the scaffold. Body content is supplied by each
   page through `{% call %}`.

   The prose is **short and links to `/guide` rather than restating
   it** — each Guide section card carries `id="guide-<section key>"`,
   derived from the key `app/web/views/_guide.py` gates on, so a
   renamed section breaks a test rather than becoming a dead link.
   Links carry `?return_to=<this page>`, which the Setup-page paths
   satisfy under `app/web/return_to.py`'s allowlist.

   Distinct from the per-form `.form-help` text, which stays: that is
   mechanics for one field, this is purpose for the page. Also
   distinct from the `.banner` family, specced behaviourally as
   *transient* page-level feedback — persistent explanation is not
   that.

   **Every one of the six pages carries the card**, with real copy —
   none is exempt.

   **The copy contract.** The shipped words live in the six templates
   and nowhere else — reproducing them here would make every wording
   tweak a two-file edit, and a second copy drifts. What is specced is
   what an edit is *held to*:

   1. **One paragraph per question, and no paragraph without a
      question.** There is no paragraph ceiling, because a count is the
      wrong instrument: an operator opening a disclosure wants the
      things they were missing, not the page's manual. Each paragraph
      earns its place by answering one question a reader actually has
      (*what is this? who must have an email? what do the tags do?
      what does upload cost me?*), and the card ends when the questions
      do. Five paragraphs of that is shorter to read than two that
      bundle four subjects.
   2. **Say what the page's own controls do not.** A card labelled
      "Upload Reviewers" already says it uploads reviewers. Each page's
      guidance earns its place by carrying one fact the page is
      otherwise silent about, listed in the table below;
      `test_every_setup_page_states_its_own_invisible_fact` pins each
      one, so a rewrite that loses the fact fails rather than merely
      reading differently.
   3. **Link to the Guide; never restate it**, and put the link **at
      the end** — a link mid-card invites the reader out before they
      have finished. Five pages point at `#guide-create_and_set_up`;
      Email Template points at `#guide-give_access`. One Guide card
      serving five pages holds only because each body links after
      making its own point; the day a body needs to send an operator to
      a *particular* explanation, the fix is splitting that Guide card,
      not lengthening the guidance.
   4. **Guide vocabulary, verbatim** — "Prepare", "Activate",
      "Validated", "instrument", "assignment" — so an operator moving
      between the two does not have to translate.
   5. **No layout references.** "The card on the right" survives
      exactly until someone moves the card; name things by their label.
      **One sanctioned exception:** Email Template's "the merge tags on
      the right", because that card has no label an operator could
      match on beyond its `Merge tags` heading, and "on the right" is
      how they will look for it. Recorded as an exception so it is not
      read as licence.

   | Page | The fact its card must carry |
   |---|---|
   | Reviewers | The email is mandatory and should be the institutional MS365 account they sign in with, not contact detail; upload **replaces** the roster and clears assignments; `inactive` is the non-destructive alternative to delete; and an empty roster blocks `draft → validated` (`reviewers.empty`, error severity); and an upload or a delete also destroys **every relationship involving the rows it removes** |
   | Reviewees | An email is **optional** when you are only collecting data about someone — and **required, tied to their institutional MS365 account**, the moment they must see responses or summaries, since that is what a sign-in is matched against (the gap surfaces only as `reviewees.unreachable_for_results` on Validate); an empty roster blocks `draft → validated` (`reviewees.empty`, error severity); and an upload or a delete also destroys **every relationship involving the rows it removes** |
   | Relationships | The page is **optional** — a session works without any — and earns its keep only for context *not already derivable from reviewer and reviewee tags*; its three tags are a real assignment-rule namespace (`pair_context.tagN` → `Relationship.tag_N`, `spec/assignments.md` "Predicate vocabulary"), so they can affect who reviews, or does not review, whom — **but only once populated**, since `views._instruments.new_model_usable_tags` offers a slot, as a Band 1 Link 2 field judging the pair, only when some `active` row fills it (`spec/instruments.md`, Band 1, for its four operators); and **this roster depends on the other two** — every row names one reviewer and one reviewee, so replacing or emptying either of those rosters deletes the rows that referenced them, irreversibly, which is why it is set last and re-set after any change to them |
   | Observers | The page is **optional** — a session works without any; the cohort rule grants sight rather than narrowing it, so an observer with no rule sees **nothing** (see "Cohort match rule editor" below); and what they see of each response is a **per-instrument** Band 3 policy, not a setting on this page |
   | Instruments | The instrument carries the assignment rule, and pairs materialise at Prepare rather than as the rule is edited; a session **must keep at least one** (`routes_operator/_instruments.py` refuses the last delete) |
   | Email Template | Send and Send reminder on Invitations email one reviewer at a time from your own mailbox, bulk sending is off (the session link is the way), and no part of reviewer access depends on email |

   **The three "must have at least one" sentences do not describe the same
   mechanism, and the cards say so.** Instruments is a **hard guard** — the
   route refuses the last delete outright (`Cannot delete the last
   instrument`), so the card states it flatly. Reviewers and Reviewees are
   **not** guarded: an operator can empty either roster in Draft and the app
   allows it. What they cannot do is leave Draft — `reviewers.empty` and
   `reviewees.empty` are error-severity rules, and
   `session_lifecycle.mark_validated` refuses the transition while any error
   stands. So those two cards add *"to proceed. Validation will block you"* —
   which names the thing the operator will actually meet (a blocking issue on
   Validate) rather than the lifecycle state it gates, and leaves no reader
   expecting a delete to be refused.

   Instruments runs *what an instrument is* → *when you want another* →
   *what each one controls*: the order the questions arrive in, and the
   order that keeps the Guide link at the end.

   **Mode names are quoted from the app, not translated.** The
   Observers card writes `Anonymized` / `Summarized` with the app's own
   US spellings, because those are the words on the Band 3 policy
   control an operator is being sent to
   (`app/services/visibility_policies.py`, `spec/visibility_policy.md`).
   Rule 4 settles it independently of whatever the surrounding prose
   convention is: a card that says "anonymised" sends a reader looking
   for a label that does not exist. Reviewers and Reviewees
   run the same way — *who they are* → *what identifies them* → *what
   the tags do* → *what upload costs* → the Guide link on its own line.
   The two pages are deliberately near-parallel: an operator reads them
   minutes apart, and the sentences that differ are then the ones
   carrying the difference.

1. **Chrome** (`session-nav-card` partial — two-row top nav with the
   Setup row highlighted).
2. **Status strip** (`session_setup_status_row` partial) — counts
   pills per entity.
3. **Lifecycle gate cards** (whenever the page's own gate says the
   session is locked — `not is_editable` everywhere except Observers,
   which passes `lock_when = is_archived`): the shared `card lock`
   (`operator/partials/_roster_lock_card.html`), which branches per
   locked state — `ready` and `expired` carry an inline Revert
   form, `archived` links Unarchive and carries no control. The
   three branches and their copy are specified in
   `spec/lifecycle.md` §5. Sits directly under the
   status strip, so the yellow card immediately follows the status
   info card — the same status-info-then-yellow-lock pattern the
   Instruments page uses. On all four roster pages the card below it
   is the **full-width guidance card**. **Not
   Assignments**: that page carries no yellow `.card.lock` at all —
   the Workflow card's stepper already states the lifecycle, per
   `spec/operator_ui_concept.md` P4.
4. **Friendly-label editor.** The inline editor card via
   `operator/partials/_field_labels_editor.html`. Reviewers,
   Reviewees and Relationships each render one row of three tag
   cells. Save + Cancel pair in Secondary style,
   both starting `disabled` until the form is dirty (inline JS toggles
   via an initial-value snapshot). The POST routes are declared in the
   per-entity setup modules (`app/web/routes_operator/_setup_reviewers.py` /
   `_setup_reviewees.py` / `_setup_relationships.py`) and share one body,
   `save_field_labels` in `app/web/roster_actions.py`, which upserts /
   clears via `app/services/field_labels.py`. Observers has no label slots and
   no editor.

   Gated by `is_editable`: in every locked state the Unlock panel that
   holds it is suppressed, so the editor does not render, and
   `POST …/field-labels` answers 409. The lifecycle-gate card above
   carries the way out for that state. A label longer than
   `session_field_labels.label` (255) answers 422, and every slot is
   checked before any is written, so the save lands whole or not at all.
   A slot saved with the label it already has is a no-op: no event, and
   a validated session stays validated.

   **On the roster pages it lives only in the Unlock panel** — §
   *The roster card and the Unlock panel*.

5. **Preview table card** — all four roster pages. Always renders when
   the entity is non-empty (or when Add mode is active), regardless of
   lifecycle state, and on an empty roster too while the page is
   editable (Observers: while not archived), with the empty-roster
   message where the rows would be. A **leftmost checkbox column** drives the **row
   expander** injected beneath the selection (a header select-all
   checkbox toggles every visible row). Tag column headers render the
   resolved friendly label via
   `operator/partials/_field_label_header.html`; when an override is
   set, the canonical name appears as `.field-label-canonical` muted
   subtext below the friendly label and the sort `↕` button. Identity
   and `Profile` headers are literals (see "Labels come from the same
   place the table's headers do" below). While a
   row is being edited (`?edit_id=`) or a blank Add row is active
   (`?add=1`), that row's cells render as inputs / pickers — see
   "Per-row Edit / Add / bulk actions".

   The card opens with the **two-pane toolbar** carrying the filter
   strip, and the selection-driven controls render in the expander.
   Both are specified in § *Roster controls and their route contracts*.

6. **Nothing below the preview table.** The Upload and Danger Zone
   cards are in the Unlock panel, behind its `is_editable`-and-not-editing
   condition (Observers' predicate differs; see its section). CSV
   upload stays the bulk-create path; the row expander covers
   single-row authoring.

## A linked application's rosters

On a session whose linked application takes the rosters lock
(`linked_apps.Lock.ROSTERS`) the Reviewers, Reviewees and
Relationships pages render as a locked page does (`is_editable` false,
`rosters_editable`): the lock card says the rosters come from the
application and links Session Home's Linked application card, with no
revert form. Every roster write is `409`: import, add, edit,
inactivate, reactivate, delete, delete-all, the field-label editor and
the directory recheck (`require_rosters_open_session` and its two
siblings in `_shared.py`). The application re-sends them
(`spec/handoffs.md` §6a). Editor URLs (`?add=1`, `?edit_id=`) open no editor
there. The **What reviewers / reviewees see of their own entry** cards
are not offered, since a linked session's roster tags are unused, and their `/self-fields` saves are `409` with the rosters.

## The roster card and the Unlock panel

**All four roster pages have this shape**, and none of them differs in
kind. It is stated once here rather than per page, because
near-identical copies drift; where a page genuinely differs, its own
section says so and this one names the axis.

Top-to-bottom, every roster page renders: chrome, the status strip, the
**lock card** when locked, the **full-width guidance card**, the
**roster card**, and the **preview table card**.
Nothing below the table.

**The roster card** (`.card.roster-card#roster-card`) always renders.
It carries the **roster index** — the roster count, and one pill per
populated column showing that column's resolved friendly label and how
many rows hold a value — and, when the panel can render, the **Unlock**
control. **The card is not gated with the panel**: the index is
informational in every lifecycle state, which a mutating control is
not, so an operator on a locked session still reads the roster size and
which columns arrived.

**The Unlock panel** (`#roster-unlock-panel`) holds, in two columns,
the tag-label editor, `Upload` and `Danger Zone` cards (Reviewers and
Reviewees each add a fourth, the own-entry card, § *Reviewers page* and
§ *Reviewees page*; Observers has no label slots, so its own-entry card
takes the tag-label editor's place, § *Observers page*): **`Upload` on the left**, and **the tag-label
editor over the `Danger Zone` on the right**. While the panel
is open, **`Lock` ends the right column**, flush right and 20px under
its last card. The right column stretches to the row; it always holds
a card on every page (Observers' own-entry card renders on an empty
roster, where the `Danger Zone` does not).
Collapsed, the same control is the roster card's last child; the toggle
moves the one element between the two, and a page arriving open
(`?unlocked=1`, a failed import) renders it at the end of the right
column already. The label
editor is the same shared partial used elsewhere, and the two
destructive cards' routes and gates are specified in § *The Danger Zone's `delete-all`* and § *The Upload
card's replace*.

- **Suppressed, not disabled, when the page's own gate says the session
  is locked**, and likewise in edit / add mode. A locked page must
  carry no `Save labels` and no live `Upload` anywhere, so the whole
  panel stands down rather than rendering disabled controls.
- **The tag-label editor lives only in the panel.** Where the panel
  cannot render — a locked session, or while a row is edited or added —
  no copy of it renders elsewhere. The labels still read in the table's
  tag headers and the roster index's pills, but only for populated
  columns, so a label on an empty tag column is not shown on a locked
  page; and labels cannot be edited mid-edit or mid-add (Cancel, then
  Unlock).
- **The `Danger Zone` renders only when the roster has rows** — and for
  a reason worth stating, because the route does *not* refuse an empty
  one: it answers 303 and writes an audit row reading "Deleted all 0
  reviewers". `_delete_all` calls `invalidate_if_validated(...)` before
  it counts anything, so an ungated Delete-all knocks a `validated`
  session back to `draft` while deleting nothing at all.
- **It carries the `danger-zone` class** and its amber framing inside
  the panel.

**Where the four pages differ, inside this section's subject.** The
**panel** differs on two axes, both of them Observers':

| Axis | Reviewers / Reviewees / Relationships | Observers |
|---|---|---|
| Suppression predicate | `is_editable` | `not is_archived` — every mutating observers route refuses an archived session, so on `ready` and `expired` every card in the panel is live and hiding them would withhold controls the routes accept |
| Right column | the tag-label editor over the `Danger Zone` | the own-entry card over the `Danger Zone` — no label slots — so on an **empty** roster the card alone; `Lock` ends it either way |

**Observers differs elsewhere on the page too**, and those are not
this table's subject — they are listed once in its own § *Body layout*
so a reader has one place to count them: no `Show columns:` chips, no
sortable headers, a literal-labeled index that lists its one tag slot
even at zero, a lock card passed the matching predicate, and no
`acknowledge_response_loss` cascade on its destructive routes (which
Relationships also lacks).

**The roster card differs on one further axis, and it is
Relationships'** — its index can be empty, where the other three
always list identity columns. That is the card rather than the panel,
so it is stated in § *The roster index* below rather than added to a
table about the panel's tenants.

### The panel's start-open contract

**This section owns the contract; `spec/settings_inventory.md` § *URL
state* owns the param.** That table is where `?unlocked=1` is inventoried
with the app's other URL state, and it points back here rather than
restating the rule.

The panel ships `hidden` and the Unlock control opens it, but the
server decides what the page *arrives* as, because a panel that always
shipped collapsed would shut itself on every save. One rule, stated
about the panel rather than about each control:

> Whenever a control inside the panel answers, the page comes back with
> the panel open.

Two mechanisms implement it, and both are required because the controls
answer differently. The ones that redirect (`Save labels`, `Delete all
…`) and a **successful** import carry `?unlocked=1` on the redirect. A
**failed** import does not redirect at all — the parse, confirm and
acknowledgment failures re-render the page in place with a 400, and what they show
renders *inside* the upload card (a refused file's error banner lists
its kinds of problem with a count for each, never the rows: the lines
Quick Setup's banner shows; a clean file onto a populated roster without
the replace tick says "Tick the replacement-confirmation box just above
Upload, then upload again.") — so that path sets the
panel's open state server-side instead. Leave it closed and a failed
import answers with a collapsed panel and no visible errors.

**Every upload card has two such in-place paths**: a blocked CSV, and
the `missing_confirm` replace state (a clean file onto a populated
roster without the tick). Reviewers and Reviewees have a third: a
replace that would discard saved responses without
`acknowledge_response_loss`, which says "This session now holds
reviewer responses, which replacing this roster would discard. The
replacement-confirmation box now names them: tick it, then upload
again." All of them set the panel open.

**Opening is sticky; staying open is not.** `?unlocked=1` is a query
param, so every navigation that does not carry it closes the panel —
Search, Clear, a page turn, `Add new`, and the expander's `Edit` all
do. That is intended: those navigate the table, and the panel is not
what they act on. What the contract guarantees is narrower than "the
panel stays open until Lock" — it is that **a control inside the panel
never closes the panel it was used from.** The **Lock** control is the
only thing that closes it deliberately.

### Reachable without JavaScript

The panel is opened by an inline handler, so each control renders a
`<noscript>` link beside it — `?unlocked=1#roster-card` to open and
`#roster-card` alone to close, so both land on the card rather than at
the top of the document. `?unlocked=1` is a real server-rendered state
(it is what the redirects above use), so this links to behavior that
already exists.

Both confirm-gated buttons are enabled only by `base.html`'s
confirm-pairing script, so with JS off `Delete all …` (always gated)
and any upload into a roster with rows (gated on its replace, append or
merge tick) are both unreachable, deliberately, as for every gated
button. The routes still refuse a missing or
doubled tick. What the fallback reaches is the **empty-roster import**,
plus the ability to read every card the panel holds.

### The roster index

One row of readouts in the roster card, the same on all four pages:
`Roster:`, then one run of `pill-count` pills — the roster count as
`<Noun> (N)` (`Reviewers (3)`, `Relationships (0)`), a muted `|`
divider (`.roster-readout-sep`, `aria-hidden`), then one pill per
column showing its label and how many rows hold a value. Reviewers,
Reviewees and Observers each add a second readout to the row,
`Reviewers see:`, `Reviewees see:` and `Observers see:` (§ *Reviewers
page*, § *Reviewees page*, § *Observers page*).

**Whole-roster counts** — a search or a page turn does not shrink them.

**The readouts mirror the columns the preview table renders.** Identity
columns always, optional columns (`Profile`, each tag slot) only where
populated — which is exactly when the table renders them, because both
read the same `col_data` flags.

**Labels come from the same place the table's headers do, which is not
one place.** A renamable column (a tag slot) goes through
`field_labels.resolve_pair`, so an override shows in the chip and the
`<th>` together. An identity column, and the display-only `Profile`,
is a literal on every roster page, because `field_labels.upsert`
refuses those slots — the built-in default is the only string either
surface can render, and routing it through the resolver would suggest
otherwise.
Observers is literals throughout: it has no labels editor at all.

**Relationships lists its pair-context tags and nothing else**, and is
the only page whose index can be empty. Its `reviewer_id` /
`reviewee_id` are non-nullable integer foreign keys: a readout answers
"how many rows carry a value in this column", and for a column that
cannot be without one the answer is the roster total by construction —
which the roster count beside it already states. So a Relationships
roster with no pair-context tags has no column pills, and its row
stops at the count — no `|` divider, nothing after it; the other three
always list their identity columns.

## Preview tables (shared toggle pattern)

**The preview-count line** renders at the **top-left of the
preview-table card**, above the table, whenever the cap or a filter
has trimmed the list (`.table-showing-hint`). It belongs with the rows
it counts, reading left-to-right with the page. An untrimmed
list renders no line: "Showing 6 of 6" is noise.

It appears on every page that previews rows — the four roster
pages, Assignments, Invitations and Responses — through **one** view
helper (`app.web.views.preview_count_line`) and **one** partial
(`operator/partials/_preview_count_line.html`), never a per-page
variant.

**Every preview table sits in `.table-scroll`** (`spec/ui_elements.md`
§10). The wrapper is not a per-page decision, on these or anywhere
else: a roster table wider than its card scrolls inside it rather than
pushing the document sideways.

### The row pager

**The 200-row cap is a page size, not a truncation.** Each of the four
roster pages renders the `.table-pager-cluster` (`spec/ui_elements.md`
§10) **twice** — on the column-chip line above the table, and again
below it, because a 200-row table is several screens tall. It is five
cells — `«` first, `‹` back, a range menu, `›` forward, `»` last — so
any page is one move away whatever the roster size. Ranges, not page
numbers (`201–400`). The menu's summary names the range the operator
is on, and that range appears inside as a marker carrying
`aria-current="page"` rather than a link back to itself.

**Every page is one move away, whatever the roster size** — which is
why the cluster carries `«` first and `»` last rather than a sliding
window of numbered ranges. A window bounds the control's *width* and
leaves its *reach* at two pages per click, so crossing a long roster
costs page loads linear in its length.

`?offset=` selects the page. It is **clamped, never rejected**: past
the end lands on the last page and a negative lands on the first, and
an offset inside a page snaps down to that page's boundary. A link
that was valid before someone deleted forty rows is not an error page.

**The pager is suppressed whenever a search or status filter is
active.** The operator's own partition of the roster wins, and a
second partition stacked on it is two mental models for one table. A
filtered view therefore keeps the **500 cap**, and truncates for real — which is why the count line still has a
withheld branch.

**The pager carries no selection.** Selection is page-local: the
checkboxes act on the rows in view, and carrying a hidden selection
across a page boundary is how an operator deletes something they
cannot see.

**Editing a row off the current page lands the operator on that row's
page**, rather than prepending the row to whatever page they were on.
A filtered view, and a row the filter itself excludes, keep the
prepend.

**The wording follows from that.** Where the pager renders, the
operator can reach every row and the sentence says nothing — the
ranges already state the position. So the count line is **the
filter's** caption, not the table's:

| State | Line |
|---|---|
| Filter active, under the cap | `Showing 37 reviewers.` |
| Filter active, capped | `Showing 500 of 900 reviewers, 400 more not shown.` |
| No filter | *(nothing renders — the pager speaks)* |

A count of exactly one takes the singular (`Showing 1 reviewer.`): the
sentence puts the noun against the count rather than against the
pool, and a search matching one person is the commonest case there is.

The line carries no roster denominator (`Showing 3 reviewers.`, not
`Showing 3 of 1,240 reviewers.`) and no word `matching`: `of M` can
only mean the matching set. **A filter that happens to match every row is still a
filtered view** and still reports (`Showing 1,240 reviewers.`): the
sentence and the pager read the same flag, so they cannot disagree
about which mode the page is in.

**All of those pages carry the pager**, so no page carries an unfiltered
"showing first N of M" notice.

**A filter matching nothing renders no count line, on any of
them.** The roster toolbar that carries the line sits inside the table
card (`session_reviewers.html`'s `{% if reviewers or add_mode or
total_row_count > 0 or is_editable %}`, and the same shape on the
other rosters), so it renders on a no-match view too; the rows themselves are
replaced by a "No … match the current filter." message (`{% if not
(reviewers or add_mode) %}` … `{% if total_row_count > 0 %}`).
Invitations and Responses render the card in every state but put the
count line inside `{% if rows %}`, with the message in its `{% elif
total_row_count > 0 %}`. On the rosters the
helper is what keeps the two from saying the same thing twice:
`preview_count_line(shown=0, …, is_filtered=True)` returns `None`.
**Add mode is the one state with neither**: the message is suppressed
while the blank Add row renders, so a filter that matches nothing then
shows the Add row alone under the (locked) filter. **Relationships has
a third branch below those two** — an empty roster that cannot yet be
filled, § *The table toolbar*; the no-match branch itself is the same
on all of them.

In every branch **M is the pool the numerator was drawn from** —
always the matching set, since the unfiltered branches say nothing;
and the withheld clause
appears only when the cap actually bit. The noun is the page's
subject: `reviewers`, `reviewees`, `relationships`, `observers`,
`assignments`, and — because those tables are one row per person —
`reviewers` on Invitations and `reviewees` on Responses. Counts carry
thousands separators.

The Reviewers, Reviewees, and Relationships preview tables carry
a **column-visibility chip row** that lets the operator hide
optional columns. The mechanism is a shared primitive, documented
here, and **six** operator tables opt into it — these three plus
Operations Assignments, Invitations and Responses. The three
non-Setup surfaces are specified in `spec/operations_pages.md`;
everything below describes the pattern itself.

A page opts in with **markup only**. The table carries an `id` and
`data-rrw-col-toggles="<storage-key>"`; each chip row carries
`data-col-toggles-for="<table-id>"`; each chip carries
`data-col-toggle="<slot>"`. The key rides on the *table* rather
than the row because one table may have several rows of chips —
Assignments groups its nine slots into three rows against one key.

The pattern:

- A `Show columns:` chip row sits **inside the preview-table card**,
  immediately above the count line and the rows it governs — never in
  a card of its own a grid away. Each chip is
  a `<span class="pill … tag-chip" data-col-toggle="<slot>"
  role="button" tabindex="0">` carrying the column's **friendly
  label** (the operator-set field label, falling back to the
  default — same label the header renders). The chips reuse the
  Sessions-lobby tag-filter chip styling (`.pill` + `.tag-chip` +
  `.is-selected`); the inline JS binds both `click` and
  `keydown` (Enter / Space).
- A populated optional tag / context column renders in the DOM
  whether or not it is shown, so a hidden one can be revealed (an
  empty one does not render; see the next bullet). Clicking a chip toggles
  per-column visibility via a CSS class on the table (e.g.
  `col-hidden-tag-1` → `display: none` for cells with class
  `tag-col-1`). The chip flips between filled (`is-selected`,
  column shown) and plain pill (column hidden), with `aria-pressed`
  tracking the state.
- **A chip exists iff its column holds data somewhere in the
  session's roster** — and so does the column. A slot with nothing
  in it renders neither: no chip, no `<th>`, no `<td>`.

  **The question is roster-wide, and must be answered by a query, not
  by scanning the rendered rows.** A surface that scans its own row
  list is wrong whenever the cap or a filter bites — the Setup rosters
  render a filtered, 200/500-capped list, and Assignments samples
  unfiltered but capped at `PAIR_PREVIEW_LIMIT` — so a tag populated
  only past the cap reads as "no data".

  **There is no struck "no data in this column" chip.** The chip and
  its column go together: a struck chip was what hid the empty
  column, so dropping the chip alone would leave the empty column
  *visible*.

  **`edit_mode` overrides the gate** on the three roster pages: an
  operator adding or editing a row sees every tag column and can type
  into an empty one, which is the only way a tag ever stops being
  empty. The Profile column works the same way.
- The Reviewers and Reviewees rows also carry a chip for the
  **profile-link column** (`data-col-toggle="profile"`, cells
  `class="profile-col"`). Chip and column are gated on the same
  `col_data["profile"]`, so neither can appear without the other.
- Operator choice persists per browser via `localStorage` under a
  per-table key, which the primitive reads from the table's
  `data-rrw-col-toggles` attribute:
  - Reviewers preview: `rrw-reviewer-tag-visibility`.
  - Reviewees preview: `rrw-reviewee-tag-visibility`.
  - Relationships preview: `rrw-relationship-tag-visibility`.
  - Operations Assignments: `rrw-assignment-col-visibility`.
  - Operations Invitations: `rrw-invitation-tag-visibility`.
  - Operations Responses: `rrw-response-tag-visibility`.

  **The keys are fixed.** Renaming one silently resets every
  operator's saved columns on that page, so
  `tests/unit/test_column_visibility_primitive.py` pins all six.
  Full inventory in `spec/settings_inventory.md`.
- Stored choice wins over the data-driven default. Stored "hide"
  keeps a populated column hidden; stored "show" reveals an
  explicitly-toggled-on column on next load. A stored entry naming
  a slot the page no longer renders is ignored — the primitive
  iterates chips and consults storage, never the reverse — so
  hiding a tag, importing a roster without it, then importing one
  with it again restores the saved state.
- The shared JS targets `[data-col-toggle]` and binds every chip it
  finds. There is no `is-disabled` state: **every chip rendered is a
  live one**.

**What is shared, and what is not.** The behavior is one
implementation in `base.html`, never a per-template copy. The
**markup and the scoped `<style>` block stay
per-template**: each page's column shape differs enough (Reviewers
and Reviewees add the profile-link chip; Assignments renders three chip rows)
that a Jinja macro would need a sprawling parameter list to say
less than the markup already does. The primitive is deliberately
ignorant of slot vocabulary — it toggles `col-hidden-{slot}` on
the table, and the page's own CSS decides which cells that hides.

## Sortable headers (shared affordance)

All three preview tables — Reviewers, Reviewees, Relationships
— **opt into the shared sort primitive** that
`spec/sort_by_reviewee.md` documents. Each table:

- Carries a `<table data-rrw-sortable="rrw-sort-{surface}-{session_id}">`
  marker. Surface tokens: `reviewers` / `reviewees` /
  `relationships`. The marker is dropped while a row is being edited
  or added (`edit_mode`), so the table does not sort under an open
  row editor.
- Wraps its data rows in `<tbody class="rrw-rows">`.
- Renders every sortable header with `class="rrw-sortable"` +
  `data-sort-key="..."` + a child `<button class="rrw-sort-btn">`
  carrying the `↕` / `1↑` / `2↓` badge.

Cookie persistence is per-(browser, session, table) — see
`spec/settings_inventory.md` §7 for the cookie shape. Sort state
survives reloads on the same browser; clearing all cookies
returns to insertion order. The route layer reads the cookie at
render time so the initial HTML lands sorted (no JS-reorder
flicker on first paint).

Sortable columns per table:

- **Reviewers:** `name`, `email`, `tag_1` / `tag_2` / `tag_3`,
  `status`, `updated_at`.
- **Reviewees:** `name`, `email_or_identifier`, `tag_1` /
  `tag_2` / `tag_3`, `status`, `updated_at`. (The Profile column
  stays non-sortable — it renders a link, not a comparable
  value.)
- **Relationships:** `reviewer` / `reviewee` (both sort on the
  resolved member **name**, which is the prominent identity text in
  the cell), `tag_1` / `tag_2` / `tag_3`, `status`, `updated_at`.

The right-end **Updated** column shows each row's `updated_at`
timestamp (`%Y-%m-%d %H:%M`); sorting it descending surfaces the
most recently added / edited rows. Freshly inserted rows carry
`updated_at == created_at`; a per-row edit bumps it. The
server-rendered Add / Edit rows show `—` in this cell (no
committed value yet).

Sortable affordance and visibility-toggle affordance are
orthogonal — toggling a column's visibility doesn't affect its
sort state, and a sort spec referencing a hidden column still
applies (the column data is still present in the DOM).

## Roster controls and their route contracts

**The roster controls sit with what they act on**, on three surfaces —
there is no `Operator actions` card:

| Controls | Surface |
|---|---|
| Search + filter strip | the right pane of the preview table's **two-pane toolbar** (`.table-card-toolbar.is-split`) |
| Edit / Inactivate / Activate / Delete, the selected count and the delete confirm | the **row expander**, injected beneath the selection |
| `Upload` + `Danger Zone` | the **Unlock panel** — § *The roster card and the Unlock panel* |

**The route contracts in the sub-sections below are page-independent**
— `confirm` / `confirm_replace` / `acknowledge_response_loss`, the
failure modes, the three-state wording. They govern every roster page
regardless of which control surface reaches them, which is why they are
stated here once rather than copied into four page sections.

### The table toolbar

The preview-table card opens with a **two-pane toolbar**
(`.table-card-toolbar.is-split`): the left pane says what the table is
showing — the column chips, the pager cluster, the count line — and the
right pane carries the **filter strip**. The panes are bare: card
geometry without a card's border, fill or padding.

The strip is a **Status** filter (`all` / `active` / `inactive`) and a
search box backed by a `<datalist>` typeahead, then a `Clear` link (only
when a filter is active), `Add new`, and the `Search` submit last. What
the search matches and what the typeahead offers is § *Search matching
and suggestions* below.

**Relationships carries the same Status filter as the rest** — it has a
row `status` and ships the Inactivate / Activate buttons that set it —
and its search reaches both sides of the pair without being told which,
so there is no "Search by" side-picker.

The strip greys out (`.is-locked`) and stops accepting clicks while a
row is being edited or added, and `Add new` and `Search` render
disabled in that state.

`Add` is labeled **`Add new`** on all four pages. It is a toolbar link,
not an expander control, so it is live whatever the selection; it
renders only while the page's own gate allows edits (`is_editable`;
Observers `not is_archived`).

**Relationships has one more gate than the other three, and it is not a
lifecycle gate.** A `Relationship` names one `Reviewer` and one
`Reviewee` through non-nullable foreign keys, so with either roster
empty there is no pair to make: `Add new` renders disabled, and an
upload is no way round it — every row of the CSV fails validation
naming the side that is missing (*"Unknown reviewer … import reviewers
first"* / *"Unknown reviewee … import reviewees first"*, checked in
that order). The page states that in
two places and both read one answer
(`views.relationship_prerequisites`), so they cannot disagree about
whether a relationship can be made:

- the disabled button's `title=`, which **names the roster that is
  actually empty** rather than both — an operator with a full Reviewers
  roster is not told to add a reviewer;
- the empty state, which for this reason has **three** branches where
  the other three pages have two: no match for the filter, nothing yet
  *and nothing possible yet* (naming the missing roster and linking to
  its page), and nothing yet (the ordinary "Upload a CSV or add a row to
  get started"). The second branch is the state a `delete-all` on either
  roster leaves behind.

Both read every row, active or not: an inactive reviewer is still a
reviewer a relationship can name, and `create_relationship` checks
membership rather than status.

### The row expander

The selection-driven button row is a **row injected into the table**
beneath the selected row, not a card beside it. It carries the selected
count and the controls — `Edit`, `Inactivate`, `Activate`, `Delete` and
the delete confirm — rendered client-side from the current selection.

Sys Admin → Accounts uses the same expander for its multi-row actions
(`spec/operator_ui_concept.md` §6): the count, the controls grouped
under `Operator:` / `Admin:` / `|`, and Delete behind its confirm tick,
which shares this section's two-stage gate. Its controls and refusals
are `spec/operator_button_audit.md` §19 and `spec/permissions.md` §4.1.

**The status pair renders only what is actionable** for the
selection — `Inactivate` when every selected row is active, `Activate`
when every one is inactive, both when the selection is mixed.

It renders the selected count as **bare text rather than a pill** — a
sibling of the confirm label, not inside it: the expander's own
background and the info-pill background resolve to the same primitive
in both themes, so a pill anywhere in the expander is invisible. The
lobby renders the same fact the same way.

**The delete gate is two-stage.** A selection enables the checkbox;
ticking the checkbox enables `Delete`, through the app-wide
`data-delete-confirm` / `data-delete-btn` pairing in `base.html`. With
nothing selected **both** are inactive — a tickable box with nothing to
confirm invites confirming before selecting. Changing the selection
**clears** the tick rather than merely disabling it, because "these"
names the selection as it stood when the box was ticked.

**Entering edit or add mode** replaces the row's cells with inputs, and
the `Save` / `Cancel` pair renders in an **expander bar directly
beneath the edited row** — styled as that row's own expander — rather
than below a divider in a card. There is no divider and no editor card:
the row is the editor.

**The preview-count line does not belong to either surface.** It sits
at the top-left of the preview-table card, with the rows it counts.
See § *Preview tables*.

### Deleting the selected rows

`POST /operator/sessions/{id}/{reviewers|reviewees|observers|relationships}/bulk-delete`
— the selection-driven sibling of `bulk-inactivate`, one route per
page, taking the same `<entity>_ids` list and the same `filter_status`
/ `filter_q` round-trip.

**Two gates, both checked server-side:**

1. `confirm` must be exactly `"true"`, or **400** — the same refusal
   the Danger Zone's `delete-all` uses. The expander's checkbox is a
   convenience, and unlike the Danger Zone's it is **not** `required`:
   it shares `<noun>-bulk-form` with `Inactivate` and `Activate`
   (`spec/ui_elements.md` §6 *Delete-confirm standard*).
2. When the **selected rows** carry saved responses,
   `acknowledge_response_loss` must be `"true"`, or **400** naming the
   exact number. `delete-all` can only ask whether the *session* has
   responses; a selected delete knows which rows are going, so it
   counts theirs. Selecting a reviewer with no answers therefore
   deletes without an acknowledgement even on a session full of them.

**What a delete takes with it** is mostly the ORM cascade:
`Reviewer` / `Reviewee` → their `assignments` → those assignments'
`responses`, plus a reviewer's `invitations`. **The cascade is not
sufficient on its own.** `email_outbox` references both `reviewers` and
`invitations` with no `ON DELETE` and no cascade from either parent, so
every reviewer delete first unlinks those two columns via
`invitations.detach_outbox`; without it the database rejects the
cascaded invitation delete. The outbox rows themselves are kept — they
are the email audit log, and each carries its own `to_email`, `subject`,
`body` and `sent_at`, so a sent email survives the recipient's roster
row. A surviving row with `reviewer_id IS NULL` **and** `sent_at` set is
exactly that: sent, recipient since removed — `spec/email_infra_options.md`
"Audit log" owns the column-level detail. **Observers
and Relationships cascade to nothing** — no table references them — so
their gate never fires and their expander never offers the
acknowledgement. An Observers delete loses no response. A
Relationships delete can: a pair it moves to another pair-context
group clears the group it joins if that group already had members, and
that asks through the group-clear tick, not this cascade gate (§ *Saves
that clear group answers*). A Reviewees delete leaves the groups the
deleted rows leave with their answers, since those only shrink, and
keeps its gate unchanged.

**The confirmation names what goes**, on the pattern of the
Instruments page's *"Yes, delete Instrument_1 and its associated
assignments and reviewer responses."* — where the name is that
instrument's operator-facing handle, per `spec/instruments.md`. Three states, because a roster
whose rows carry assignments loses them even when nothing has been
answered:

| what the delete reaches | the label reads |
|---|---|
| assignments **and** responses | "Yes, delete these and their associated assignments and reviewer responses" |
| assignments only | "Yes, delete these and their associated assignments" |
| neither | "Yes, delete these" |

**A fourth clause, scoped differently from the three above.** A
reviewer or reviewee delete also destroys every relationship
referencing it, through an `ondelete="CASCADE"` foreign key with no ORM
collection on either parent — so nothing in Python observes it. Where the selection
carries any, the label gains *"and the relationships involving them"*.

**It reads the selection; the three rows above read the session.**
`delete_discards_assignments` is a session-wide flag, so those clauses
fire for a selection carrying none — a known imprecision. The relationship clause cannot afford it: each `<tr>` carries
`data-relationships` and the expander's script sums the ticked rows, so
a selection touching no pair stays silent. This is the same principle
§ *Deleting the selected rows* already states about the count — *"the
confirmation therefore states the **selected** count and never the
match count"* — applied to a clause rather than a number, and the same
one `acknowledge_response_loss` enforces server-side.

**"involving", not "between".** Every relationship pairs a reviewer
*with a reviewee*, so on a page listing one roster "between them" reads
as relationships among the selected rows, which cannot exist.

Observers and Relationships are always the third row: nothing
references them, so neither delete can reach an assignment or a
response, and a label implying otherwise would be describing a loss
that cannot happen.

**The acknowledgement rides with the tick.** The expander has one
checkbox, so where responses exist a hidden
`acknowledge_response_loss` field accompanies it rather than a second
box appearing beside it. The route still requires both fields and
still refuses without the tick that carries them. The one exception is
a Relationships bulk action refused for clearing group answers, whose
panel gains a second tick (§ *Saves that clear group answers*).

An id from another session is a **400** and deletes nothing, including
the valid ids in the same request — `roster_bulk.bulk_delete` raises
before it deletes, matching `bulk_set_status`. A validated session is
invalidated first, as every roster mutation does; a non-editable one
refuses.

**The redirect keeps the filters and carries no `selected=`.** Every
other bulk action re-checks the rows it acted on; these rows no longer
exist. It also keeps the pager offset and lands on
`#<noun>-table-card` rather than a row, for the same reason — the
rows it would have landed on are the ones it deleted. Services: `delete_selected` on each roster service, over
`app/services/roster_bulk.py`'s `bulk_delete`. Audit:
`reviewer.bulk_deleted` / `reviewee.*` / `observer.*` /
`relationship.*`, one event per call carrying `deleted`,
`cascaded_assignments` and `cascaded_responses` — plus
**`cascaded_relationships`** on the two that can reach one, Reviewers
and Reviewees. It is **omitted rather than zero** on Observers
and Relationships: nothing references either, so a key reading 0 would
describe a cascade that cannot exist, exactly as their confirmations
never mention assignments. The same field rides
`{roster}.deleted_all` and `{roster}.imported`, a replace being a
delete-and-re-add.

**The whole selection surface is gated on the page's own predicate** —
`is_editable` (`draft` or `validated`) on three pages, which is what
`_require_editable` enforces on every route behind it; `not
is_archived` on Observers, whose routes take `_require_not_archived`
instead (§ *Observers page* § *Lifecycle gate*). In the locked states
the row checkboxes, the selection-driven buttons, the selected count,
the delete confirmation and the bulk form they post to are all absent;
the Status filter, the search box, the preview-count line and `Clear`
remain, because reading a finished roster is legitimate. On the three
`is_editable` pages, `ready` is open for receiving responses and
`expired` / `archived` are over. The route still answers 409 either
way — the page is a courtesy, not the guarantee. See
`spec/lifecycle.md` §5.

**Select-all takes the rendered window, not the match.** The header
checkbox toggles the rows on the page, and the page is capped at
200 / 500. A tag matching 600 rows renders 500 of them, so select-all
takes 500 and a delete leaves 100 behind **having looked complete** —
the sharp edge of the partition workflow the search exists to enable.
The confirmation therefore states the **selected** count and never the
match count. Two numbers say the rest, and on that same 600-row tag
they read: `Showing 500 of 600 reviewers, 100 more not shown.` above
the table — a filtered view carries no pager and so still truncates,
and the line says the window is not the match — against
`500 of 500 selected` in the row expander, meaning every rendered row
is picked. Both sit inside the preview-table card — the count line
in the toolbar's left pane, the selected count in the expander beneath
the rows — and the selected count still states its own denominator,
because a bare `500 selected` a table's height below `Showing 500 of
600` is not read as the same sentence.

### The Danger Zone's `delete-all`

`POST /operator/sessions/{id}/{roster}/delete-all` deletes the whole
roster. **What a delete takes with it** — the cascade, and the
`email_outbox` unlink a reviewer delete needs on top of it — is stated
once under *Deleting the selected rows* above and governs this surface
identically. It carries the **same two gates and the same label rule** as
the selected-rows delete — the wording differs, since this one names
counts ("the existing 12 reviewers and their associated…") where the
strip says "these" — and the same single tick: `confirm` plus, where
the roster's rows carry responses, a hidden
`acknowledge_response_loss`.

**The hidden field is load-bearing.** The route requires the
acknowledgement, so a template that does not send it makes
`delete-all` return **400 with no path forward from the page** on any
session carrying a response — and the Danger Zone must be able to
delete a roster that has responses.

**Observers' `delete-all` has no response-loss gate at all.** Nothing
references an observer, so the delete destroys no assignment and no
response — requiring an acknowledgement would ask the operator to
accept a loss that cannot occur. Relationships has no cascade gate
either; its loss is the group answers the delete clears (§ *Saves that
clear group answers*), and its tick names them as the other rosters name
theirs: "Yes, delete the existing 12 relationships and the 4 reviewer
responses on the groups they form", the clause only when the count is
above 0. The page counts them by running the delete in a savepoint it
rolls back, and the tick carries the count as a hidden
`acknowledge_response_loss`, so the page's own form deletes without an
ask; while the ask shows, the field is left out, since the banner's
`Yes, clear them` carries that field. The ask is left for a post with no
count or a stale one, such as a count that moved after the page rendered:
then the page renders the `confirm` tick ticked again, since the
operator ticked it to get there, so the group-clear tick and the button
are all that remain. The cascade requirement stands only where the
cascade does, on Reviewers and Reviewees.

The card itself is hidden whenever the session is not editable, and so
is the Upload card — both are tenants of the Unlock panel, which is
suppressed as a whole. Observers' predicate is not `is_editable` at
all; see its § *Lifecycle gate*. `spec/lifecycle.md` §5.

### The Upload card's banners

Every banner an upload card shows sits in one stack, directly under the
card's intro and above the form, in one order: the upload problems (`partials/_upload_problems.html`), the
directory renew (`partials/_directory_renew.html`), then the
group-clear ask (`data-group-clear-banner`; Reviewers, Reviewees and
Relationships). Quick Setup's card keeps its own banners in one stack
above its slots (`spec/quick_setup_card_spec.md`). A control inside a
banner (the group clear's tick, a Dismiss that ends a hold) names
`upload-csv-form` with `form=`, so it submits with the file. Nothing
touches: 16px sits above the first banner (`#upload-csv > .form-help +
.banner`, segment 20I Item 3), between banners and below the last.
Quick Setup's card keeps the intro's 12px above its first banner.
`tests/unit/test_upload_card_banners.py` pins the order.

### The Upload card's renew ask

On Reviewers, Reviewees and Observers, an upload whose directory check
Graph refused on an expired token (`spec/csv_contracts.md` §3.1) saves
nothing and answers 400 with the card again: the file held (segment 19W), the mode
ticks as they were, and a `banner-warning` in the banner stack
(`partials/_directory_renew.html`, `data-directory-renew`): "Nothing was
saved. Your sign-in to the directory had expired, so the addresses could
not be checked." Its **Renew sign-in and upload** (Primary) renews the
delegated Graph token (`cordwareRenewGraph()`, `base.html`) and, when
that answers, submits the form again with the held file. A renewal that
fails shows a line asking to sign out and in again. **Dismiss** ends the
hold. It is a button rather than an automatic renew, so the operator
sees why the upload stopped (author, 2026-11-03). No other failure asks:
renewing cures none of them, so they save and the directory-check line
says why. Quick Setup's card
shows the same banner above its slots ("Renew sign-in and submit"), and
the Rehydrate page shows it in its upload card ("Renew sign-in and
rehydrate", Dismiss a link back to the page).

### The Upload card's directory-check line

The Reviewers, Reviewees and Observers upload cards show one muted line
for the latest import or recheck, whichever ran last, from
`partials/_directory_check.html` (`data-directory-check`), below the
card's actions row, 8px under the buttons (segment 20I Item 4). It reads the counts that event's audit event
recorded (`views.last_directory_check`, `spec/csv_contracts.md` §3.1;
`spec/architecture.md` for the recheck's), so it survives the redirect
after the save and shows for any viewer of the card.

- **Checked** (the directory answered for at least one address): the
  time, then the counts matched by mail, by sign-in name, not found,
  ambiguous, and not checked (shown only when non-zero, with how many
  kept the account an earlier import matched when any did), then a closing
  sentence that not-found and ambiguous addresses still work by the
  address as written.
- **Not checked** (every address unchecked): one sentence saying the
  addresses weren't checked against the directory, so rows match by the
  address as written (except those that kept the account an earlier
  import matched, counted when any did), and that importing again tries
  again.
- **Why** (segment 20G): either form names the cause the import recorded
  (`directory_unchecked`, `spec/csv_contracts.md` §3.1) in words
  (`views._directory_check._REASONS`): no directory access on this
  sign-in, the directory refusing this account, an expired sign-in, the
  directory busy, the check out of time, or the directory not answering.
  An import from before 20G recorded none, and its line names none.
- **A recheck's line** reads "Recheck of the unmatched addresses": the
  time, then matched by mail, by sign-in name, not found, ambiguous, on
  an account another row already holds (when any), and not checked (when
  any), with the cause, which for a recheck can also be "the recheck was
  stopped" (*Stop and save*, below). A recheck that checked nothing says
  it couldn't check the addresses, and why.
- **Nothing** for an import with no counts (one that ran no check) or
  with no address to check (anonymous reviewee identifiers only). A
  recheck with nothing to check writes no event, so the line keeps the
  last check that did something.

#### Recheck N unmatched

On the same three cards, a Secondary `.btn` "Recheck N unmatched"
(`data-directory-recheck`) sits left of Upload in the actions row. It
shows only while at least one active row has an address and no directory
account (`directory_recheck.unmatched_rows`, counted by
`views.unmatched_count`), whatever import or form added it; N is that
count. On Reviewees under symmetric review it is hidden (the Reviewers
recheck binds the mirror). It submits its own form
(`directory-recheck-form`), so the chosen file and the ticks play no part.

- **Route:** `POST /operator/sessions/{id}/directory-recheck`
  (`_directory.py`, `app/services/directory_recheck.py`), open while the
  roster's other writes are: Reviewers and Reviewees while the session is
  editable (draft or validated), Observers until it is archived (author,
  2026-11-04). A refused recheck is the 409 page and looks nothing up.
  Otherwise it redirects to the card (`?unlocked=1#upload-csv`, with
  `&recheck_renew=1` when an expired sign-in stopped it).
- **Validated sessions:** a recheck that binds any row, or whose
  symmetric sync changes the Reviewees mirror, sends a validated session
  back to draft, as every roster write does (`spec/lifecycle.md` §2.3);
  one that changes nothing leaves it validated.
- **What it binds:** a row the directory now finds binds as an upload
  binds it (`directory_accounts.columns`). Not found, ambiguous and not
  checked stay unbound, and a found row whose account another row of the
  roster holds stays unbound too, counted as held (§ *One account, one row*, applied to a recheck). A
  recheck with nothing unmatched writes nothing. A binding can make a
  reviewer and a reviewee one person, so a recheck that binds either
  recomputes self-review, as an edit does (under symmetric review, the
  mirror's sync does it).
- **An expired sign-in** saves nothing, and the card shows the renew
  banner's variant (`partials/_directory_renew.html`) in its stack:
  **Renew sign-in and recheck**, which renews and submits the recheck
  form again; Dismiss links back to the card.

### The Upload card's directory-check countdown

On the same three cards, Upload counts the directory check down from the
page (segment 20H Item 6). A muted line under the directory-check line,
below the actions row, or 8px under the buttons when no line shows
(segment 20I Item 4) (`partials/_directory_countdown.html`,
`data-directory-countdown`) reads
"Directory check: N more to go." and falls as each batch comes back.
It is hidden until the count starts.

- **Which addresses:** `POST /operator/sessions/{id}/directory-keys`
  (`_directory.py`) takes the chosen file, or the held one, and the
  roster's name. It parses the file with that roster's own upload parser
  and answers the lookup keys with no answer kept. A file that does not
  parse answers none, and the upload then shows the file's problems.
- **The lookups:** `POST /operator/sessions/{id}/directory-lookup` takes
  a JSON batch of up to 25 keys; the script sends batches of 10, two in
  flight, and the count falls by each batch's size (segment 20I Item 2:
  one key a request paid a gateway round trip per address). The server
  looks each batch up four at a time, so at most eight directory calls
  run at once. It answers each key's
  status and nothing about the account, and it keeps each answer the
  server fetched in `directory_lookups` for 15 minutes, per operator and
  session. With no key left to look up, the form submits at once.
- **The upload:** once the count reaches zero, the form submits as it
  was. The upload reads the kept answers
  (`directory_lookups.known_for`) and asks the directory only for the
  rest, so the save binds only answers the server fetched. A failed
  lookup is never kept, and the upload asks again.
- **Stopping early:** any failed lookup (a refused sign-in, the
  directory busy, timing out or failing), a failed request or no
  directory access stops the count and submits at once, so the count is
  never held up by a directory that is not answering. The upload then
  takes its usual path: the renew banner for an expired sign-in, and a
  lookup of whatever is left, within its own budget, otherwise.
- **The recheck** counts down the same way. `directory-keys` with
  `recheck=true` reads no file: it answers every unmatched key of the
  roster, kept answers or not, and a `since` time. The recheck's POST
  reads only the answers fetched since then, so a recheck never binds
  from an old answer.
- **Stop and save:** while the recheck counts, its button reads "Stop
  and save" (author, 2026-11-04). Clicking it sends no more batches and
  reads "Saving…" until those in flight are back, then posts the recheck
  with `stop=true`. The server asks the directory nothing: it binds from
  the answers the count fetched since its `since`, and counts every
  other row not checked, "because the recheck was stopped". `stop` is
  ignored without `since`. A lookup that fails while saving ends the
  count as under *Stopping early*, not as a stop: an expired sign-in
  shows the renew banner, and otherwise the server checks what is left.
  A page restored from the back/forward cache clears `since` and `stop`. Clicked before the keys come back, there is
  nothing to save: the count is dropped, nothing is posted, and a renew
  banner's button that started it is usable again (the form fires
  `directory-count-stopped`, which the banner listens for). Upload has no
  stop.
- **Without the script** the line never shows, and the upload checks
  every address on the server as before; a recheck then has no `since`
  and looks every address up on the server.

### The Upload card's modes

On all four roster pages (Reviewers, Reviewees, Relationships, Observers)
the Upload card offers three ways to apply a file to a roster that already
has rows. With an empty roster none of the ticks shows, and an upload is
simply the roster.

> `[ ] Yes, replace the existing N reviewers …` (§ *The Upload card's replace*)
> `[ ] Yes, append to, [ ] merge with the existing roster.`

- **Replace** (`confirm_replace=true`) wipes and reloads, as below.
- **Append** (`append=true`) adds the file's rows and leaves every existing
  row, assignment and response alone.
- **Merge** (`merge=true`) is the upsert: a file row matching a roster row
  updates it, any other is added, and rows absent from the file are kept.
  Matching, blank cells, Status and the audit are
  `spec/csv_contracts.md` §3.1a.

**The ticks are unticked by default and mutually exclusive**: all three
share one `data-exclusive-tick="upload-mode"` group, so ticking one unticks
the others and all may be unticked (`spec/ui_elements.md` § *Delete-confirm
standard*). They share one delete-confirm key, so Upload stays disabled
until one is ticked. Without a script the page cannot enforce this, so the
server does.

**What the server asks and refuses**, on a populated roster:

| Posted | Answer |
|---|---|
| no tick | **400**, "Tick replace, append or merge just above Upload, then upload again."; the file is held |
| more than one tick | **400**, "Tick only one of replace, append or merge, then upload again."; the file is held |
| append, a row already on the roster, or on a directory account already bound there | **400**, the file's problems naming each row (`spec/csv_contracts.md` §3.1a); nothing written |
| merge, two file rows for one person, or landing on one roster row | **400**, the same |
| merge, a name that fails the cross-roster name check | **400**, naming the row |
| merge on Reviewees (and Reviewers under symmetric review) whose tag change redraws an answered group; Relationships append or merge that does | the group-clear ask (§ *Saves that clear group answers*), the file held, the ticked mode re-ticked |

An append or merge needs no response-loss acknowledgment, since neither
deletes. Replace's label still names every loss. An ask holds the file as
§ *The Upload card's replace* describes, and the held page re-ticks the
mode that was posted (neither tick on the both-ticks ask). Append and merge
share the Replace gates' editable states.

### The Upload card's replace

`POST /operator/sessions/{id}/{roster}/import` replaces the whole
roster from a CSV. Replacing deletes the outgoing rows, so **what a
delete takes with it** — stated under *Deleting the selected rows*
above — governs this surface too. Where a roster already exists it carries the **same
two gates** as the two deletes above — `confirm_replace` must be
`"true"`, and on Reviewers and Reviewees an
`acknowledge_response_loss` where the session carries responses — and
the same single tick, with the acknowledgement riding as a hidden
field beside it.

**The confirmation names what the replace destroys**, in the same
states and the same order as `delete-all`:

> Yes, replace the existing `3 reviewers` and delete the
> `1 assignment` and `2 reviewer responses` and the
> `3 relationships` involving them.

**This gate supplies its own verb, where `delete-all` does not.**
`delete-all` opens *"delete the existing N reviewers"*, which governs
every clause after it. This one opens *"**replace** the existing N
reviewers"*, which governs none of them — the assignments, responses
and relationships are destroyed and nothing re-creates them. `delete`
is introduced by the assignment clause when there is one, so the
relationship clause supplies it only when there is not:

> Yes, replace the existing `3 reviewers` and delete the
> `3 relationships` involving them.

Without that conditional the sentence reads *"replace … and the 3
relationships"*, promising a roster that comes back. That is the
commonest state: relationships are normally uploaded before assignments
are generated, so the assignment clause that would supply the verb is
usually absent.

The assignment clause appears when the roster's rows carry
assignments, the response clause when the session carries responses;
with neither, the label is the bare "Yes, replace the existing
3 reviewers." On Reviewers, where any reviewer is closed early or has
an End of their own (`spec/lifecycle.md` §4.1), the label ends "Replacing
the reviewers also reopens the N reviewers closed early." and "Replacing
the reviewers also removes the End of their own that N reviewers have.",
since the replaced rows carried both; Quick Setup's replace tick says
the same. Both pages say **reviewer responses**, Reviewees
included: the answers are the reviewers' whichever roster is being
replaced.

**The response clause and its hidden field are load-bearing.** As
with `delete-all`, the route requires the acknowledgement,
so an upload form that omits it makes the replace return **400** on
any session carrying a response — and that state is reached by the
documented workflow, since editing a started session means reverting it
to `draft`, which is precisely where the Upload card reappears. The
form sends it whenever the label names responses, so the 400 is reached
only from a tab loaded before the session had any, or a direct POST. It
renders in the upload card's banner, not as an error page, and the
re-rendered card names the responses and carries the field, so a
second tick goes through.

**Observers' import has no response-loss gate**, for the reason its
`delete-all` has none: nothing references an observer, so replacing
that roster destroys no assignment and no response. It keeps its
`confirm_replace` tick, which guards the observer roster itself.
Relationships' import has no cascade gate either, but can be refused for
clearing group answers (§ *Saves that clear group answers*).

**An ask holds the file.** A refusal that a tick
answers holds the file of that submit in `held_uploads`, so the
operator answers with the tick and Upload and chooses nothing again.
Those refusals are no mode tick, more than one, the response-loss ack
missing, and a replace, append or merge that would clear group answers.

- **The card.** It names the held file under its input ("Holding
  `roster.csv` from your last upload…"). The input stops being
  `required`, and a hidden `held_token` names the hold.
- **The route.** It takes the held file when no file is chosen; a
  newly chosen file wins over it. A file is chosen when it has a
  filename, as an untouched input posts none, so an empty file chosen
  is refused as a fresh empty upload is ("CSV has no header row")
  rather than swapped for the held one. The held bytes are parsed again as a fresh upload's would be.
- **The ticks.** After a group-clear or response-loss ask the posted mode
  renders ticked again, since the operator had ticked it to get there.
  After a no-tick or both-ticks ask none renders ticked.
- **Ending the hold.** A save ends it, and so does a blocked file (the
  card's parse and validation refusals). So does the banner's Dismiss, which submits the form
  to `…/{roster}/import/dismiss`; that route deletes the hold and lands
  on `?unlocked=1#upload-csv`.
- **Scope.** A hold belongs to one operator and one session and lapses
  after an hour (`docs/operations_runbook.md` § *Import files*). A token
  that names none reads as lapsed: "The file held from your last upload
  has expired. Choose it again."

**A parse-blocked upload re-renders the page from a context the
import handler builds itself**, key by key, rather than from the one
the GET route builds — so every key the confirmation label reads has
to be repeated there by hand. Omitting one fails silently rather than
loudly: Jinja's `Undefined` is falsy in `{% if %}`, so the label takes
its no-loss branch on that path alone. Check the second builder
whenever a key is added.

### Saves that clear group answers

A reviewee tag edit and a relationship change can add a member to a
group that has saved answers, which deletes them
(`spec/assignments.md` "Group-scoped fan-out"). The route refuses,
persists nothing, and re-renders at **400** with "This change clears N
saved responses on groups whose members it changes." (singular at one)
and a `Yes, clear them` tick named `acknowledge_response_loss`. The
tick's value is the count shown, not `true`: a tick left on after
further edits that change the count is refused afresh. The gate and its
service parameter are in `spec/lifecycle.md` §3.2. A change that clears
nothing, such as a group that only shrank, never asks.

| Route | Re-rendered | The tick |
|---|---|---|
| Reviewees `…/reviewees/{id}/update` | the row editor, with the typed values, filter, search and offset | on `reviewee-edit-form` |
| Relationships `…/relationships/create` and `…/relationships/{id}/update` | the row editor, with the typed values and view kept | on `relationship-edit-form` |
| Relationships `…/relationships/import` | the Upload card, panel open, CSV issues kept; the file is held (§ *The Upload card's replace*) and `confirm_replace` renders ticked | inside the red banner, under the line, with Dismiss; `confirm_replace` stays where it is |
| Relationships `…/relationships/delete-all`, when the count moved after the page rendered (the Danger Zone's tick names it up front, § *The Danger Zone's `delete-all`*) | the Danger Zone, panel open, and `confirm` renders ticked | inside the red banner, under the line, with Dismiss; the `confirm` tick stays where it is |
| Relationships `…/relationships/bulk-inactivate`, `bulk-reactivate`, `bulk-delete` | the page, with the same rows selected and the view kept | in the row expander, on `relationships-bulk-form` |

On a bulk action the expander shows the line and the tick beside its
own confirmation. Reviewees' bulk Inactivate and Activate never clear
groups and are not gated.

### One account, one row

On Reviewers, Reviewees and Observers, the single-row **Add** and an
**address edit** refuse an address that resolves to a directory account
another row of the same roster already holds, an inactive row included,
with append's words naming that row: "'e0123456@example.edu' is the same
directory account as the reviewer 'jane.tan@example.edu' already on the
roster. Edit that row instead." The service resolves the address once,
before anything is written, finds the holder
(`directory_accounts.account_holder`) and binds with that same answer. An
address the
directory cannot bind (not found, ambiguous, not checked) matches no
account and is allowed, as an upload allows it; the holder itself may
move to its other address. Validate's `*.duplicate_account` warnings
remain for the pairs an upload can still make: a replace, or two rows of
one appended file (`spec/validate_page.md`).

### Bound addresses

A roster row bound to a directory account (`directory_object_id`, set at
upload or on a single-row save, `spec/csv_contracts.md` §3.1) shows its
address as a display pill: `<code class="pill pill-count pill-address">`
with the title "Matched to a directory account", the address's case kept
(`pill-address`, `spec/ui_elements.md` §9). Any other address stays plain
`<code>`. One macro, `operator/partials/_roster_address.html`
(`roster_address`), renders it everywhere a roster address appears: the
three roster tables, Relationships' reviewer and reviewee cells, the
Assignments table, the Invitations and Responses tables, and their
per-reviewer and per-reviewee drill-ins. A new surface that shows a roster
address takes the macro rather than a bare `<code>`.

### Directory pickers on the add and edit rows

On Reviewers, Reviewees and Observers the Add and Edit rows search the
directory as the operator types, in the name box or the address box:
`GET /operator/sessions/{id}/directory-search?q=` (`_directory.py`; the
session's operators, on the caller's own delegated token; a local run asks
the fake directory). Three or more characters ask; up to 10 people come
back, and the answer says when the directory cannot be asked and why.

- **A pick fills both boxes**: the address, and the name with the
  directory's display name, which the operator may edit before saving. A
  pick fills the other box only when it is empty or holds the picker's own
  last fill, so an edited row's address (or a reviewee's identifier) stays.
- **Each box offers its own value**: the name box names (address beneath),
  the address box plain addresses (name beneath). A name two people share is
  offered once per person as "Name <address>"; typing the name in full picks
  no one. The name box never picks a nameless account.
- **A typed value always works.** A Reviewees identifier that is not an
  address is still typed freely; the save's own directory check binds the
  row as an upload does. Relationships keeps picking from the session's
  rosters.

### Search matching and suggestions

**What the search box matches — per column, unioned.** A row is
kept when *any* of its columns matches:

| Column | Rule |
|---|---|
| Name — Reviewers / Reviewees `name`, Observers `display_name` (blank when unset) | substring, case-insensitive |
| Handle — Reviewers / Observers `email`, Reviewees `email_or_identifier` | substring, case-insensitive |
| Tag slots — `tag_1..3`; Observers have `tag_1` only | **whole value**, case- and surrounding-whitespace-insensitive |

Relationships applies the name and handle rules to **both sides**
of the pair, and the tag rule to the *row's own* pair-context
tags. Pair-context tags belong to the relationship rather than to
either member, so there is no side to attribute them to; matching
both removes the question rather than answering it. A row whose
reviewer or reviewee FK does not resolve is matched on the side
that does.

The rule is stated per column rather than per input on purpose.
An input-level rule ("exact if the input equals some tag value,
else substring") makes one input mean different things on
different rosters: searching `Ethan` would stop returning every
Ethan-by-name the moment any row acquired a tag of exactly
`Ethan`. Whole-value on tags is what keeps `Team A` from dragging
in `Team A2`; substring on names is what makes a partial name
useful. Prefix matching is not a middle ground, since `Team A` is
a prefix of `Team A2`.

**Picking a person from the typeahead.** When the input is
*exactly* one of the `"Name (handle)"` labels the page offered,
the parenthesized handle is exact-matched instead — otherwise
picking `Ana Lim (ana@example.edu)` would also return
`ana2@example.edu`. On Relationships that exact match is checked
against **either** side of the pair, as the substring rules are.
The trigger is "equals an offered label", not "ends in
parentheses": punctuation cannot tell a label from a tag value
like `Group (B)`, and a reviewee handle need not contain `@`. The
check runs against the **uncapped** label set, so a label past
the suggestion cap that an operator types from memory is still
recognized.

**What the typeahead offers.** The distinct **tag values** first,
then the `"Name (handle)"` people labels sorted
case-insensitively:

- One option per distinct *value*, not per row — a 1,000-row
  roster across 55 groups contributes 55 options.
- Built from the **unfiltered, uncapped** roster, so the list can
  name a partition whose rows currently fall past the display
  cap; picking it brings them into the window. This is the
  large-roster case the strip exists for.
- Tags lead because browsers filter a `<datalist>` in document
  order, so the partition values stay visible when both halves
  match.
- Two caps, kept separate so a long roster cannot crowd the tags
  out: `SEARCH_TAG_OPTIONS_CAP` (200) on the tag half,
  `REVIEWERS_DATALIST_CAP` (200) on the people half.

**Two more surfaces follow these rules by a different mechanism.**
The Session Lobby and the Archived page filter *client-side* — they
hide rows already rendered rather than re-querying — and match on the
per-column rules above: substring on the two identity columns, whole
value on tags. Their
contract is in `spec/sessions_overview.md`; two things differ and are
worth knowing here.

- **No `"Name (handle)"` label.** That form works on the roster and
  operations surfaces because the server exact-matches the parenthesized handle when the
  input equals a label it offered. A client-side per-column filter
  cannot do that, so the label would be a suggestion matching nothing.
  Names and codes are offered as themselves.
- **The session cap counts sessions, not strings**, each contributing
  up to two options, so a capped session never keeps one spelling of
  its identity and loses the other. The per-person cap here has no
  equivalent problem: one label is one person.

Relationships ships **one** merged list carrying both sides'
people and the pair-context tag values, not one list per
dimension. (The Edit / Add row's reviewer and reviewee pickers
are separate datalists with their own contract — see
"Relationships pickers" below.)

Status counts as a filter everywhere it appears: it lifts the cap
to 500 and it makes the **Clear** link render, so an operator who
narrows to Inactive has a one-click way back.

Predicates and option builders: `app/web/views/_filters.py`
(`filter_reviewers_rows` / `filter_reviewees_rows` /
`filter_observers_rows` / `filter_relationships_rows` and the
matching `*_search_options`).

## Per-row Edit / Add / bulk actions

**Selection.** The leftmost checkbox column is the sole selection
mechanism — rows carry no per-row action buttons. The row expander
renders only while at least one row is selected; with none, there is
no Edit, Inactivate / Activate or Delete on the page. Button state in
the expander:

| Selection | Edit | Inactivate / Activate | Delete |
|---|---|---|---|
| 1 row | enabled | whichever is actionable | gated |
| ≥2 rows | disabled | whichever is actionable | gated |

**gated** = enabled only once the expander's confirmation checkbox is
ticked, which the selection itself enables. It is the one button in
the expander that a selection alone does not light up. `Add new` is a
toolbar link, unaffected by the selection (§ *The table toolbar*).

**Observers differs on `Edit`**: it is enabled at any arity, because the
cohort rule can be edited for several rows at once (§ *Cohort match rule
editor*).

**Edit** (`?edit_id=<id>`) and **Add** (`?add=1`) are
server-rendered states — no client-side DOM surgery. The target
row's cells render as `<input>` / `<select>`; Add prepends a
blank row at the top of the table. The Save / Cancel pair renders in
an expander bar beneath the edited row, and the toolbar locks: the
filter form greys out and stops
accepting clicks (`.is-locked`), and `Add new` and `Search` render
disabled.
A value longer than its column is refused like any other invalid
input — the row re-renders with `<Field> is N characters; at most L fit.`
and nothing is written — with the limits the CSV import uses, read from
the models (`csv_imports.over_long_field_message`; `spec/csv_contracts.md`
§1, *Cell lengths*). A tag column is named by its slot (`Tag 1`) in the
message, not by its friendly label. A tag holding a comma is refused the
same way, with `<Tag N> may not contain a comma.`
(`csv_imports.comma_tag_message`; `spec/csv_contracts.md` §1, *Tag
commas*). The Edit form posts every field, so a row whose stored tag
already holds one refuses any save, a rename or status change
included, until that tag is changed.
Editing a row's **status** to `inactive` /
`active` is the inactivate / reactivate path — there is no
separate per-row toggle. **Inactivate** / **Activate** flip the
`status` of every checkbox-selected row in one POST (reversible,
so no confirm checkbox).

After an Edit or a bulk action the redirect **preserves the row
selection** (`?selected=` query params re-check those rows) and
the **active search / status filter** (so the operator lands
back on the same filtered view, not the unfiltered list). CSV
bulk upload stays as the bulk-create path.

**Every roster page carries three more.** The redirect also preserves
the **pager offset** (`offset=`), lands on a **fragment**, and on a
create carries **`focus=<id>`**, so a row action taken mid-table comes
back to that row and its page rather than to the top of page 1. The
fragment is the first
acted-on row (`#reviewer-row-<id>`), or the table card
(`#reviewers-table-card`) where the action leaves no row to land on —
a delete. (Each page names its own row: `#reviewer-row-<id>`,
`#reviewee-row-<id>`, `#relationship-row-<id>`, `#observer-row-<id>`,
and the corresponding `#<page>-table-card`.) A fragment that cannot resolve is ignored by the browser and
lands at the top again, so the page also ships a fallback script that
catches a missing target and falls back to the card. **Two cases reach
that script** — a row the active filter excludes, and a row moved by a
cookie-held sort. **Observers reaches only the first**: its table is
not sortable. A delete is handled a step earlier, by the route:
having no row to land on it sends `#reviewers-table-card` itself, so
the script never fires on it. `focus=` exists because the fragment cannot cover a create: rows list
by id, so a new row appends past the end and on any roster over one
page is not on the page the form was submitted from — the anchor would
name a row the response never rendered. **All it does is relocate the
pager window** so the created row's page is the one rendered; the
fragment then resolves and lands on it. It places no caret — the
response is a plain list, not an edit state. (Caret placement is a
separate mechanism on a different flow: `?add=1` renders a blank row
*as an edit state*, and the landing script focuses that row's first
field. After a create there is no input to focus.)

**What a create or an edit refuses.** Two identity guards, on
every roster, at both entry points:

1. **Within the roster** — the mailbox is already on another row
   of the same roster (`reviewers` / `reviewees` by
   `email_or_identifier` / `observers`).
2. **Across the rosters** — the mailbox is held in *another*
   roster under a **different name**
   (`csv_imports.cross_table_identity_conflict`). Same email +
   same name stays legal, and is the self-review case. The Add
   and Edit forms consult it exactly as the CSV importer does.

Either raises the roster's `*OperationError`, and the form
re-renders at **400** in place with the message — the same shape
as the within-roster duplicate.

An **edit** keys on the *resulting* pair rather than on what
changed, so renaming a row into disagreement with its mailbox's
other holder is caught. A consequence worth stating: on a session
that already holds a conflicting pair, editing any field of
either row — a tag, say — answers 400 about the identity the
operator did not touch. That is deliberate. The conflict is
reported on Validate, the fix is a rename either way, and a guard
that ignored untouched identities would let a row be edited
around its own unresolved conflict indefinitely.

Conflicting rows already in a session are not rewritten. The three `*.cross_roster_identity` Validate rules
report them (`spec/validate_page.md` §3.2).

**Relationships pickers.** The Relationships Edit / Add rows
choose reviewer + reviewee via **name-or-email search-box
pickers** — a text `<input>` backed by a `<datalist>` of
`"Name (handle)"` options (inactive members suffixed
`— inactive`), not a native `<select>`. This scales past
1,000-row rosters; the submitted label resolves back to a roster
id server-side. Add is disabled with a hint when either roster
is empty — a pairwise relationship needs both sides.

Mutating service modules: `app/services/reviewers.py` /
`reviewees.py` / `observers.py` and the per-row mutators on
`relationships.py`.
Audit events: `reviewer.created` / `.updated` /
`.bulk_inactivated` / `.bulk_reactivated` and the parallel
`reviewee.*` / `relationship.*` / `observer.*` families
(all registered in `EVENT_SCHEMAS` in `app/services/audit.py`).

## Reviewers page (`session_reviewers.html`)

### Body shape

The shared shape — § *The roster card and the Unlock panel*, which
reads as this page's description with Observers' differences named
beside it — plus one card and one readout of its own, below.

Its panel holds the **What reviewers see of their own entry** card
above `Upload Reviewers` on the left, the tag-label editor over the
`Danger Zone` on the right, and `Lock` ending the right column. The
suppression predicate is `is_editable`.

CSV header copy lists `ReviewerName`, `ReviewerEmail` required;
`ProfileLink`, `ReviewerTag1..3`, `Status` optional (§3.1 in
`spec/csv_contracts.md`).

**Under `symmetric_review` this is the only roster editor.** Every write
here is mirrored to Reviewees in the same transaction
(`spec/architecture.md`, "Symmetric review"), so the Reviewers delete
confirmations also name the reviewee loss: **Delete all** and a replacing
upload add "Each is also deleted as a reviewee (symmetric review)." to their
text, and a selection delete adds " — each also as a reviewee (symmetric
review)" to its confirmation and counts the mirrored reviewees'
assignments, responses and relationships in its loss gate, result and
audit (`roster_bulk`). No extra step.

### What a reviewer sees of their own entry

The setting is `sessions.reviewer_self_fields`; its keys, default and
gate are in `spec/settings_inventory.md` §2, and the line it drives is
in `spec/reviewer-surface.md` § *Role-navigator chip strip*. Two
surfaces on this page:

- **The `Reviewers see:` readout**, last in the roster card's
  readout row, in every lifecycle state (so a locked session still
  reports what its reviewers see). One `pill-count` pill per selected
  field, in roster order, each under the label this page shows for that
  column — `Name`, `Email`, `Profile`, a tag under its friendly label —
  or `none` when nothing is selected.
- **The card** (`#reviewer-self-fields`), in the Unlock panel's left
  column above `Upload Reviewers`, so it renders only while the panel
  does. One selector chip (`label.tag-chip` wrapping a checkbox, named
  `fields`) per column that has data: `Name` and `Email` always,
  `Profile` and each tag only while some reviewer row holds a value —
  the same whole-roster flags the roster index reads. A chip starts
  checked when its key is selected. The card's Save and Cancel
  (`btn secondary`) start `disabled` and enable when a chip differs
  from its loaded state; Cancel restores the loaded state. Save posts
  `POST …/reviewers/self-fields` and returns to `?unlocked=1#roster-card`,
  so the panel stays open.

**A selected key with no chip on offer is not lost on Save.** It rides
as a hidden `keep` input and is stored with the ticked chips, so
`profile_link` stays selected while no reviewer has a profile and shows
the moment one does; a key leaves the selection only by unticking its
chip. The route answers 409 when the session is not `is_editable` and
422 on an unknown key.

### Preview table

| # | Column | Toggle? | Notes |
|---|---|---|---|
| 0 | (select) | — | Leftmost checkbox column — per-row select + header select-all; drives the **row expander** below |
| 1 | Name | — | `reviewer.name` |
| 2 | Email | — | The address in `<code>`, a display pill when bound (§ *Bound addresses*) |
| 3 | Profile | ✓ | Conditional: rendered only when at least one reviewer has `profile_link` **or** while a row is being edited (`edit_mode`). Cell renders `<a href="…" target="_blank">link</a>` for an `http(s)` value and a muted `•••` with the value as its hover for any other (`_partials/profile_value.html`); input in edit mode. `data-col-toggle="profile"` / `class="profile-col"`. Uses the display-only `("reviewer", "profile_link")` label "Profile"; it is not in `_VALID_SOURCE_FIELDS`, so a session cannot rename it. |
| 4 | Tag1 | ✓ | `data-col-toggle="tag-1"` / `class="tag-col tag-col-1"` |
| 5 | Tag2 | ✓ | `data-col-toggle="tag-2"` / `class="tag-col tag-col-2"` |
| 6 | Tag3 | ✓ | `data-col-toggle="tag-3"` / `class="tag-col tag-col-3"` |
| 7 | Status | — | `reviewer.status` |
| 8 | Updated | — | `reviewer.updated_at` (`%Y-%m-%d %H:%M`) |

The `Show columns:` chip row sits in the preview-table card, above
the rows; see "Preview tables (shared toggle pattern)" above for
which chips render and for the persistence rules.

#### The toolbar and the row expander

Both are the shared surfaces — § *Roster controls and their route
contracts*. This page has nothing of its own in either beyond its
identifiers: the add row carries `id="reviewers-row-editor"`, and an
edited row is reached as `#reviewer-row-<id>`.

## Reviewees page (`session_reviewees.html`)

### Body shape

The shared shape — § *The roster card and the Unlock panel* — on the
same terms as Reviewers, with neither of Observers' two differences: the
panel holds the **What reviewees see of their own entry** card above
`Upload Reviewees` on the left, the tag-label editor over the
`Danger Zone` on the right, `Lock` ending the right column, and the
suppression predicate is `is_editable`.

CSV header copy lists `RevieweeName`, `RevieweeEmail` required;
`ProfileLink`, `RevieweeTag1..3`, `Status` optional.

**Under `symmetric_review` the page is read-only.** The tab stays, marked
with the fixed chips' lock glyph in its top-right corner (`.nav-tab.is-mirrored`,
out of the flow, so the strip's layout is unchanged; its title and its
screen-reader name both "Reviewees (mirrors Reviewers, read-only)"), and the table shows the mirrored rows, but the Unlock panel (the self-fields card,
`Upload Reviewees`, the tag-label editor and the `Danger Zone`) and every row
control are gone, and a banner links to Reviewers, the roster to edit. Every
Reviewees write route (`require_reviewees_editable_session`) answers **409**
whatever the lifecycle, and no row editor renders. The reviewee-only state
(results acknowledgment, `/results` reachability, the directory match) still
shows. The tag labels and the self-fields list are the reviewers' (§ *What a
reviewee sees of their own entry*).

### What a reviewee sees of their own entry

As reviewers' (§ *Reviewers page*), for `sessions.reviewee_self_fields`;
its keys, default and gate are in `spec/settings_inventory.md` §2 and
the line it drives is in `spec/participant_model.md` §4.1.

- **The `Reviewees see:` readout**, last in the roster card's readout
  row, in every lifecycle state, with the same pills and `none`.
- **The card** (`#reviewee-self-fields`), in the Unlock panel's left
  column above `Upload Reviewees`: one `label.tag-chip` per column that
  has data, from the reviewee roster's whole-roster flags. The identifier
  column is the `Email` chip and the `Email` pill, as the roster index
  labels it. Save and Cancel as reviewers'; Save posts
  `POST …/reviewees/self-fields` and returns to `?unlocked=1#roster-card`.

A selected key with no chip on offer is kept on Save, as reviewers'. The
route answers 409 when the session is not `is_editable` and 422 on an
unknown key.

### Preview table

| # | Column | Toggle? | Notes |
|---|---|---|---|
| 0 | (select) | — | Leftmost checkbox column — per-row select + header select-all; drives the **row expander** below |
| 1 | Name | — | `reviewee.name` |
| 2 | Email (`Email / Identifier` in edit mode) | — | The address or identifier in `<code>`, a display pill when bound (§ *Bound addresses*) |
| 3 | Profile | ✓ | Conditional: rendered only when at least one reviewee has `profile_link` **or** while a row is being edited (`edit_mode`). Cell renders `<a href="…" target="_blank">link</a>` for an `http(s)` value and a muted `•••` with the value as its hover for any other (`_partials/profile_value.html`). `data-col-toggle="profile"` / `class="profile-col"`. Uses the display-only `("reviewee", "profile_link")` label "Profile"; it is not in `_VALID_SOURCE_FIELDS`, so a session cannot rename it. |
| 4 | Tag1 | ✓ | `data-col-toggle="tag-1"` / `class="tag-col tag-col-1"` |
| 5 | Tag2 | ✓ | `data-col-toggle="tag-2"` / `class="tag-col tag-col-2"` |
| 6 | Tag3 | ✓ | `data-col-toggle="tag-3"` / `class="tag-col tag-col-3"` |
| 7 | Status | — | `reviewee.status` |
| 8 | Updated | — | `reviewee.updated_at` (`%Y-%m-%d %H:%M`) |

Outside `edit_mode`, whether the Profile column renders at all is
governed by whether any reviewee in the session's roster has a
populated `profile_link`; when it renders, its `Show columns:` chip
can hide / show it like the tag columns. Position 3 sits between the identity columns
and the toggleable tag columns so the canonical column order is
consistent across reviewers / reviewees.

## Relationships page (`session_relationships.html`)

The home for **pair-level context** — the `relationships` table. One
row per `(reviewer, reviewee)` pair within a session, carrying three
`tag_N` slots consumed by the rule engine via the
`pair_context.tag1` / `pair_context.tag2` / `pair_context.tag3`
predicate field names, plus a per-row `active` / `inactive` status.

### Body shape

The shared shape — § *The roster card and the Unlock panel* — on the
same terms as Reviewers and Reviewees: `Upload Relationships` left,
the tag-label editor over the `Danger Zone` right, `Lock` at the
right column's end, suppression on `is_editable`.

**Two in-place 400 paths**, as on every upload card (§ *The roster
card and the Unlock panel*), both of which set the panel open
server-side: a blocked CSV, and the `missing_confirm` replace state.

**Its roster index lists pair-context tags only**, and is the only one
of the four that can be empty — see § *The roster index*.

CSV header copy lists `ReviewerEmail`, `RevieweeEmail` required;
`PairContextTag1..3`, `Status` (`active` / `inactive`) optional,
defaulting to `active` when omitted. POSTs to
`/operator/sessions/{id}/relationships/import` via
`save_relationships(...)`.

### Preview table

| # | Column | Toggle? | Notes |
|---|---|---|---|
| 0 | (select) | — | Leftmost checkbox column — per-row select + header select-all; drives the **row expander** below |
| 1 | Reviewer | — | Resolved **name** stacked above the address (`<code>`, a display pill when bound, § *Bound addresses*); sorts on name |
| 2 | Reviewee | — | Resolved **name** stacked above the address or identifier (as Reviewer); sorts on name |
| 3 | Tag1 | ✓ | `data-col-toggle="tag-1"` / `class="tag-col tag-col-1"` |
| 4 | Tag2 | ✓ | `data-col-toggle="tag-2"` / `class="tag-col tag-col-2"` |
| 5 | Tag3 | ✓ | `data-col-toggle="tag-3"` / `class="tag-col tag-col-3"` |
| 6 | Status | — | `<span class="pill pill-info\|pill-empty">active\|inactive</span>` per the canonical pill treatment |
| 7 | Updated | — | `relationship.updated_at` (`%Y-%m-%d %H:%M`) |

The `Show columns:` chip row sits in the preview-table card, above
the rows; same rules as Reviewers / Reviewees per the shared section
above.

The Status column is *not* toggleable — every relationship has a
status by design, and the pill treatment makes the value visually
distinct without needing an explicit hide affordance.

### Round-trip with the Relationships extract

The CSV column shape here is the inverse of
`app/services/extracts/relationships_extract.py` (6-column wide
CSV: `ReviewerEmail`, `RevieweeEmail`, `PairContextTag1..3`,
`Status` — the same six columns the importer accepts). Round-trip is
byte-stable on the export's own output. The Extract Setup card on the
**Extract data** Operations tab carries the corresponding Download
button (`spec/session_home.md` §2).

## Observers page (`session_observers.html`)

The Observers page is the third participant-roster Setup page. Its
**model** mirrors Reviewers / Reviewees, more simply:
`email` is the required identity (NOT NULL, unique per session),
`display_name` is an optional human-facing label, and a single
`tag_1` is the only categorical axis (no `tag_2` / `tag_3`). The
page is **gate-hidden by default** — it is only reachable (and
only rendered in the Setup chrome navigation) when
`session.observers_enabled == True`.

### Body layout

The shared shape — § *The roster card and the Unlock panel* — and this
page is the one that supplies both of that section's difference
axes. Restated here only as far as its own reasons go:

- **The suppression predicate is `not is_archived`**, not the others'
  `is_editable`. Every mutating observers route takes
  `_require_not_archived` (§ *Lifecycle gate* below), import,
  `delete-all` and the own-entry save included, so on `ready` and
  `expired` every card in the panel is live and hiding them would
  withhold controls their own routes accept.
- **`Upload Observers` is on the left, as on the other three, and the
  own-entry card over the `Danger Zone` on the right**: this page has
  no label slots. The `Danger Zone` is gated on rows and the card is
  not, so on an empty roster the right column holds the card with
  `Lock` under it.
- **`.card-columns` is absent**, as on the other three; the cohort
  editor lives in the row editor (§ *Cohort match rule editor*).

**And elsewhere on the page, which the shared section's table
deliberately does not cover.** Counted here so a reader has one place
to count them:

- **No `Show columns:` chips.** One fixed tag slot, so there is nothing
  to toggle; `observer_column_state` returns an empty `col_data`. The
  toolbar's left pane renders empty on an unpaged roster, which is the
  intended shape rather than a gap to fill.
- **No sortable headers.** The table carries no `data-rrw-sortable` and
  `_list_observers` orders by id, so this page is not one of the sort
  affordance's adopters (`spec/operator_ui_concept.md` § *Page
  taxonomy*). It is also why the row-landing fallback script reaches
  **one** case here and two elsewhere — a row the filter excludes, and
  no cookie-held sort to move one.
- **Its index is literal-labeled and lists `Tag` even at zero** —
  § *The roster index* below.
- **No `acknowledge_response_loss` cascade**, because nothing
  references `observers`; Relationships is the same, though a
  relationship change can still be refused for clearing group answers.
  § *Deleting the selected rows*, § *Saves that clear group answers*.

**The lock card's condition is this page's too.**
`_roster_lock_card.html` defaults to `not is_editable`; Observers
passes `lock_when = is_archived` so the card cannot read *"cannot be
modified while the session is ongoing"* above a roster that is still
live. The card and the controls agree about which states are locked,
which is the rule — the predicate they agree *on* is the one this
page's routes enforce.

### The roster index

The shared rule — § *The roster index* — resolves differently here
because the table does. Reviewers hides an unpopulated tag column, so
its index lists identity plus only the *populated* tag slots. Observers
hides none: one fixed tag slot, no column chips, so the index lists all
three — `Name` / `Email` / `Tag` — and a zero is the point rather than
an omission. `Tag (0)` says the CSV carried no `ObserverTag1` column.

Labels come from this page's own headers, not a resolver: it has no
`_field_labels_editor`, so `Tag` is the literal `<th>` string and a
resolver call would invent a label the table never shows.

### What an observer sees of their own entry

As reviewers' (§ *Reviewers page*), for `sessions.observer_self_fields`;
its keys, default and gate are in `spec/settings_inventory.md` §2 and
the line it drives is in `spec/participant_model.md` §4.

- **The `Observers see:` readout**, last in the roster card's readout
  row, in every lifecycle state, with the same pills and `none`. The
  pills read `Name`, `Email` and `Tag`, the index's own labels.
- **The card** (`#observer-self-fields`), heading the Unlock panel's
  right column above the `Danger Zone`: `Name` and `Email` always, and
  `Tag` while some row holds one. The index lists `Tag` even at zero
  (above); the card does not offer a field no observer could show. Save
  and Cancel as reviewers'; Save posts `POST …/observers/self-fields`
  and returns to `?unlocked=1#roster-card`.

A selected key with no chip on offer is kept on Save, as reviewers'. The
route answers 409 only when the session is archived, the page's own gate
(§ *Lifecycle gate*), and 422 on an unknown key.

### Lifecycle gate

**Observers is the stated exception to the four-roster rule** (see
`spec/lifecycle.md` §5). Its roster stays editable to `archived`:
every mutating route takes `_require_not_archived` — `create`,
`update`, the two bulk status actions, `bulk-delete`, `delete-all`,
`import` and `cohort-rule` — so every one of them accepts on `ready`
and `expired`.

The reason is what an observer *is*. They never appear in assignments,
never produce responses, and no readiness rule references them — so
freezing their roster at Activate protects nothing, while refining who
sees what mid-session is a legitimate flow.

`import` and `delete-all` take the same gate as the rest: the template
gates both with one condition, and a rendered control the server
refuses is a silent failure.


### Preview table

| # | Column | Toggle? | Notes |
|---|---|---|---|
| 0 | (select) | — | Leftmost checkbox column — per-row select + header select-all; drives the **row expander** below |
| 1 | Name | — | `observer.display_name`; `—` when null |
| 2 | Email | — | `observer.email` in `<code>`, a display pill when bound (§ *Bound addresses*) |
| 3 | Tag | — | `observer.tag_1`; `—` when null |
| 4 | Status | — | `observer.status` |
| 5 | Cohort | — | Friendly summary of `observer.cohort_rule` (e.g. `Reviewer: Mentor IS THE SAME AS Observer: Email + 1 more`); `—` when no rule saved |
| 6 | Updated | — | `observer.updated_at` (`%Y-%m-%d %H:%M`) |

### Cohort match rule editor

**The rule is what grants sight, not what narrows it.** An observer
whose `cohort_rule` is null or carries an empty `rules` list matches
**no** assignments — `observer_cohort.observer_has_rule` returns
`False`, `materialize_cohort_assignments` short-circuits to
`EMPTY_COHORT`, and the collation surface renders its empty-cohort
message rather than a section list. So an observer saved without a rule
is silently blind: the roster shows them `—` in the Cohort column and
nothing warns the operator. The page's guidance card states this, and
`tests/integration/test_page_guidance.py`
pins that sentence to this behaviour so a flipped default fails a test
rather than turning the copy into a lie.

The Observers page is the only Setup page with a per-observer
rule-builder surface (no equivalent on Reviewers / Reviewees).

**It lives in the row editor.** `Add new`, and `Edit` on one row, show
the builder in the editor bar directly beneath the row — a two-pane
`.row-expander-body.is-split` bar, the builder on the left under the
heading *"This observer is able to see responses where"* (*"The new
observer is able to see responses where"* on `Add new`), the error,
`Save` and `Cancel` on the right. The **selection expander carries no
builder**: it holds the selected count and the row actions
(§ *The row expander*), and `Edit` there is live at any arity (§ *Editing
several observers' rule* below).

The builder is one Jinja macro, `cohort_builder(form_id)`, server-rendered
into the page because the attribute dropdowns carry live per-session tag
labels. The observer's stored rule rides as JSON on the left pane and
`window.observerFillRule` loads it into the builder's cells.

Layout mirrors Band 1 Link 2 on the
Instruments page (`new_model_rule_list("link2", …)` in
`instruments_index.html`):

- Left column (`+` add-rule + `AND` / `OR` combinator toggle).
- 3px vertical rule.
- One or more rule cells stacked. Each cell is two rows:
  - Row 1: cross-roster attribute dropdown (Reviewer /
    Reviewee tags — live tags only, friendly labels) +
    operator-cycle button (`IS THE SAME AS` /
    `IS DIFFERENT FROM` / `IS` / `IS NOT` / `CONTAINS` /
    `DOES NOT CONTAIN`). The dropdown **leads with a blank
    `Choose a field`**: a preselected first tag would make an untouched
    builder a complete rule the operator never chose.
    `pair_context.*` tags are accepted
    by the schema but **dropped from the dropdown** since the
    pair-level join isn't implemented; a saved rule naming one — or a
    tag whose label was cleared — loads as an extra option suffixed
    `(missing label)`. The option is **selectable**, so the stored key is
    posted back and round-trips unchanged on a save that does not touch
    it (a disabled option is left out of the submission, which would
    clear or scramble the rule on a rename).
  - Row 2: operand dropdown (Observer attrs only — Name /
    Email / Tag) **only shown for the two cross-attribute
    ops**; otherwise a text input (for the four literal ops)
    + the `X` remove-rule button (disabled on the first
    cell). Cross-roster `Reviewer:` / `Reviewee:` operands
    are accepted by the schema but dropped from the dropdown, the
    same pair-level deferral.

**Empty values** follow the assignment rule's (`spec/assignments.md`,
Predicate vocabulary): a blank value is no value,
`IS` and `CONTAINS` fail no value while `IS NOT` and `DOES NOT CONTAIN`
pass it, `IS THE SAME AS` passes when the two sides
hold the same value with no value counting as one, and `IS DIFFERENT
FROM` is its negation — so a tag against an observer with none passes
`IS DIFFERENT FROM`, and no value against no value passes `IS THE SAME
AS` (`observer_cohort._rule_matches_row`).

The builder carries no `Save` of its own; the editor's `Save` is the
one submit.

**One Save writes the row and its rule.** `POST …/observers/create` and
`…/observers/{id}/update` carry the builder's cells with the row's
fields. `create_observer` / `update_observer` take `cohort_rule`,
validate it (`CohortRuleSet`) before anything is written, and commit it
with the row, so a rejected rule or a rejected email leaves nothing half
saved; the editor re-renders (400) with what was posted, the builder
included. `observer.cohort_rule_assigned` is audited beside the row's own
event under one correlation id; an edit that leaves the rule as stored
emits none, and a rule edit never demotes a `validated` session.

**Blank, half-filled, complete.** The rule is **optional** on every save
(a required rule would block fixing a typo on an observer imported without
one), so cells are read thus:

| Cell | Read as |
|---|---|
| No field, nothing typed | Blank — dropped. All cells blank = no rule: `Add new` creates an observer with none, and `Edit` **clears** a stored one (`NULL`). |
| A field, and either a cross-attribute operator or a typed operator (`IS` / `IS NOT` / `CONTAINS` / `DOES NOT CONTAIN`) with a value | Complete. |
| A field with a typed operator and no value, or a typed value with no field | **Half-filled** — refused with a **400**, the editor re-rendered with the row fields, the cells as posted and the error `Finish or clear each rule cell: every cell needs a field and an operand.` |

**`Save` is disabled until the editor is savable**: a non-blank email
(where the editor has the row's fields) and no half-filled cell. The server refuses
the same cases, so the disabled state spares a round trip and is not the
guard. In the row editor `Save` gates on validity, not on change — `Cancel`
already discards; the several-row editor also waits for a change (below).

**Leaving with unsaved changes is guarded.** The editor raises the
browser's `beforeunload` prompt when any control it owns — row fields and
rule cells alike — differs from what the page loaded with. `Save` and
`Cancel`, leaving on purpose, are exempt. A page re-rendered by a
rejected save counts as changed from arrival: what it holds was posted,
not stored. The predicate is exposed as
`window.rrwLeaveWillPrompt`, which the navigation busy indicator reads so
the bar does not sit behind the prompt (`spec/ui_elements.md`, *Navigation busy indicator*).

#### Editing several observers' rule

`Edit` in the selection expander is enabled at any arity. One row
navigates to `?edit_id=<id>`, the row editor above. Several navigate to
`?rule_id=<a>&rule_id=<b>…`, a **rule-only editor**: the builder's bar
hangs under the last selected row on the page, the selected rows stay
read-only and highlighted, and there are no row fields. The heading reads
*"The N selected observers are able to see responses where"*.

- **Load.** One shared rule (all-unset included) loads into the builder.
  Differing rules load nothing and the bar adds *"The selected observers
  currently have different cohort rules. Saving replaces them all with
  the rule above."* The note reads the **stored** rules, so a rejected
  save shows it too, over the rule as posted. Ids not on the rendered
  page are dropped.
- **A lone `rule_id`** — given, or left after dropping — opens nothing:
  one row is the row editor's job.
- **Save** posts `POST /operator/sessions/{id}/observers/cohort-rule`
  with hidden `observer_ids`, and sets every selected observer's rule to
  whatever the builder holds; observers whose rule it leaves unchanged
  are not written and get no audit event. Cells are read exactly as
  above: all blank **clears** every selected observer's rule (to `NULL`,
  an explicit empty set being left as it is — the same "no rule"); a
  half-filled cell answers **400** with the editor re-rendered (one id
  re-renders as that row's editor). An empty or foreign `observer_ids`
  answers a plain 400 with no editor.
- **`Save` waits for a change** here, as well as for no half-filled cell
  (there is no email field): over differing rules the builder arrives
  empty, and a live `Save` would clear every one of them in one click.
  After a rejected save it is live on arrival, the posted rule not being
  stored.
- **`Edit` keeps the view.** The navigation carries the status filter,
  search and page offset, so the editor opens over the rows that were
  selected.

Storage: `observers.cohort_rule` (`sa.JSON()`, nullable). The
payload validates through
`app.schemas.observer_cohort_rule.CohortRuleSet` —
`combinator` (`AND` / `OR`) plus a list of per-cell
`{field, op, operand_tag, operand_value}` dicts. "No rule" is stored two
ways — `NULL` (never authored, or cleared from an editor) and an explicit
empty `{"combinator": "AND", "rules": []}` (an import or an older save) —
and both mean the same: the observer sees nothing. Every comparison
treats them alike (`observers.same_cohort_rule`), so saving a name never
rewrites one as the other, and the several-row editor does not call them
different rules. See `guide/archive/observers.md` "Match-axis schema —
decided" for the storage rationale.

Route gate: `require_observers_enabled_session` +
`_require_not_archived` on `create`, `update` and `cohort-rule` alike, as
on every Observers route: cohort rules govern observer
visibility, not response data or roster shape, so mid-session refinement
(during `ready` / `expired`) is the legitimate flow. Only `archived` is a
hard stop, and on `archived` neither editor opens. `cohort-rule` emits
one `observer.cohort_rule_assigned` audit event per observer whose rule
it changes (`refs={"observer_id": id}` + `snapshot={"cohort_rule": …}`).

### CSV import

Route: `POST /operator/sessions/{id}/observers/import`, handled by
`_handle_import` in `app/web/roster_import.py` as Reviewers' and
Reviewees' imports are (Relationships keeps its own). Parsed by
`csv_imports.parse_observer_csv` / `csv_imports.save_observers` in
`app/services/csv_imports/`. CSV schema: `ObserverEmail`
required; `ObserverName`, `ObserverTag1`, `Status` and `CohortRule`
optional (`spec/csv_contracts.md` §3.2b). A non-blank `CohortRule` cell
is compact JSON validated through `CohortRuleSet`, so an imported rule
is held to the editor's shape; a bad cell is a per-row error that
blocks the import. Emits
`observers.imported` audit event on success.

Its Upload card takes the replace, append and merge ticks of § *The
Upload card's modes*; `append` and `merge` are read by the same import
route. Bulk delete: `POST /operator/sessions/{id}/observers/delete-all`
— emits `observers.deleted_all`.

## Out of scope for these pages

- **A row-local delete affordance (a ✕ on the row itself).** Deleting
  selected rows is in scope and documented under "Deleting the
  selected rows" above; a *second*, row-local affordance for the same
  act would need its own justification now that the selection
  mechanism carries it.
- **Cross-entity validation.** Surfaced via the dedicated Validate
  page; not rendered inline on these pages.
- **Assignments generation.** It lives on the Operations row — see
  `spec/operator_ui_concept.md` §5.

## Implementation pointers

- The shared visibility-toggle **behavior** lives in `base.html`;
  each template supplies only the HTML structure and its scoped
  `<style>`, naming its own storage key and CSS classes so pages
  don't collide. A page that
  re-implements the toggle instead of opting in fails
  `tests/unit/test_column_visibility_primitive.py`.
- **Which columns hold data** is answered over the whole roster, not
  the rendered rows. On the Setup rosters it comes from
  `views.<roster>_column_state` (`app/web/views/_setup.py`), which
  counts each slot with `app/services/_queries.py::tag_slot_counts`
  and derives `col_data["tag-n"]` as that count being non-zero — one
  set of queries for both the column pills and the
  visibility flags. Invitations and Responses ask `tag_slot_presence`
  and re-key it with `views.chip_slots`. The route passes one
  `col_data` map; **no template computes the flag**.
- **Lifecycle gating on the roster pages is one predicate,
  `is_editable` — `draft` or `validated` — and nothing may use a
  narrower one.** Observers is the exception, on `not is_archived`
  (§ *Lifecycle gate*). The Upload + Danger Zone cards, the friendly-label
  editor and the whole selection surface render behind
  `{% if is_editable %}`; the `card lock` at the top of the body
  renders behind `{% if not is_editable %}`. Because both halves read
  the same flag, the explanation and the controls cannot disagree.

  **The Unlock panel takes the same predicate**, `is_editable` (plus
  "not mid-edit"), and is *suppressed*, not rendered disabled, so a
  locked page carries no `Save labels`. The tag-label editor has no
  second position: it lives only in the panel.

  **`is_ready` is the wrong predicate here, and the failure mode is
  silent.** It is true only in `ready`, so a control keyed to it stays
  live on `expired` and `archived` while its route answers 409 or 303
  — a page offering a Save the server will refuse, with no yellow card
  to explain why. Every gate on these pages reads `is_editable` for
  that reason, template and route alike (`_save_field_labels` in
  `app/web/roster_import.py`). What the operator meets in
  every locked state:

  | State | `POST …/field-labels` | Card locked | Save button |
  |---|---|---|---|
  | `draft` | 303 | no | yes |
  | `validated` | 303 | no | yes |
  | `ready` | 409 | yes | no |
  | `expired` | 409 | yes | no |
  | `archived` | 409 | yes | no |

  The page offers what its routes will accept and nothing else, in
  every state. Renaming labels on a finished session means reverting it
  to draft, which is what the card already says.

  The card's three branches — one per locked state, `archived`
  carrying no control — are specified in `spec/lifecycle.md` §5; all
  four pages render it from
  `operator/partials/_roster_lock_card.html`. The preview table
  renders unconditionally so the operator can read the current rows
  even while the session is Activated.

