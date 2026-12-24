# Workflow card

The **Workflow card** is the single persistent action card at the
top of every operator session page. It carries state-aware
explanatory copy, a **single row of action buttons** (≤ 4 visible
buttons per state, each fixed at 25% of the column width, inactive
hidden), and a right-column status aside. The card is the canonical
entry-point for every lifecycle-advancing action on a session —
from preparing the assignment pairs through to sending reminders,
manually releasing responses, closing, and archiving.

The H2 the operator reads is "Workflow"; the template, partial and
CSS class names all use the `next_action` prefix. The two do not
match, and the prefix stays: it reaches the partial, the context keys,
the form ids and a block of `base.html`, and renaming it would change
every one of them for no behaviour difference.

## Where it renders

The card renders on every session-scoped operator page that's
useful while the session is mid-lifecycle:

- **Session Home** (`/operator/sessions/{id}`) — full-width, just
  below the chrome.
- **Operations-row pages** — full-width, just below the chrome,
  on Assignments / Validate / Invitations / Responses.
- **Extract data** (`/operator/sessions/{id}/extract-data`) — just
  below the chrome.

The card does not render on Setup-row pages (Reviewers / Reviewees /
Relationships / Observers / Instruments / Email Template) or on the
outbox surfaces.

Each host page sets `next_action_return_to` to its slug so that
every POST the card emits — `/workflow/prepare`, `/workflow/activate`,
`/workflow/close`, `/workflow/release-responses`, `/workflow/stop-release`,
`/workflow/archive`, `/revert`,
`/invitations/send-all`, `/invitations/remind-incomplete`,
`/workflow/due-done` —
303s back to the page that rendered the card (except Archive,
which 303s to `/operator/sessions/archived`). The host pages pass
`home` (Session Home), `assignments`, `validate`, `invitations`,
`responses` and `extract-data`.

There are two allowlists. `_REVERT_RETURN_TO` in
`app/web/routes_operator/_shared.py` governs the card's POST
redirects: `reviewers` / `reviewees` /
`relationships` / `observers` / `assignments` / `instruments` /
`validate` / `invitations` / `responses` / `extract-data`, each
resolving to `/operator/sessions/{id}/{slug}`. `home` is not in it;
it, and any value outside the list, resolves to
`/operator/sessions/{id}`. `_WORKFLOW_RETURN_TO`
(`_REVERT_RETURN_TO | {"home"}`, in
`app/web/routes_operator/_workflow.py`) governs which `return_to`
the Activate warnings-detour URL carries through to Validate, so
`home` survives that hop. The handoff status builder
(`app/web/views/_handoffs.py`) also calls the card's builder, with
`return_to="handoff"`, in neither list; it renders no card and reads only
the setup checklist, so no POST carries that value.

## Inputs the card reads

Every page route builds the card's context with one call to
`views.build_workflow_card_context(db, review_session, *,
return_to, issues=None, super_failure=None, prepare_confirm=None)` and merges the returned dict into its template
context via `**workflow_ctx`.

`issues` is a readiness issue list the caller already built **in this
same request**, so the builder does not run
`validation.validate_session_setup` a second time. Only the Validate
route passes it, being the only page that needs the issue list for its
own body as well as for the card; every other caller leaves it `None`
and the builder runs the orchestrator itself. It is a per-request
hand-off and never a cache — `spec/validate_page.md` §5.1 owns that
contract.
The builder lives in `app/web/views/_workflow_card.py`. It
returns:

- `is_draft` / `is_validated` / `is_ready` / `is_expired` /
  `is_archived` — lifecycle booleans from `lifecycle.is_*`.
- `is_setup_empty` — `True` iff the session is in draft AND any of:
  reviewer count is 0, reviewee count is 0, or at least one
  instrument is not configured (checked via
  `instruments.has_unconfigured`, which returns `True` when the
  session has zero instruments OR any instrument fails the
  `is_configured(db, instrument)` predicate). There is one rule
  for every instrument: configured iff it has at least one
  `visible=True` response field **and** all three Band 1 links
  touched (`band1_touched_links`). A NULL `rule_set_id` does not
  fail it.
- `invitations_generated` — `True` iff at least one `Invitation`
  row exists for the session.
- `invitations_sent` — `True` iff at least one `Invitation` row
  has a non-NULL `sent_at`.
- Ten `*_visible` flags — one per button slot (`revert_visible`,
  `prepare_visible`,
  `send_invites_visible`, `activate_visible`,
  `send_reminders_visible`, `close_visible`, `close_again_visible`,
  `release_responses_visible`, `stop_release_visible`,
  `archive_visible`). The single-row layout renders only the
  visible buttons. See "Workflow stepper — single-row button
  layout" below for the per-slot formula + the contract that
  every state caps at ≤ 4 visible.
- `validation_summary` — `dict | None`. Populated when the
  session is `validated`. Keys: `error_count` / `warning_count` /
  `info_count` (from the readiness report); `can_activate`
  (`report.can_activate AND is_validated(session)`);
  `needs_acknowledge` (`report.has_non_blocking_findings`).
- `validation_issues_by_severity` — `dict[str, list]` with
  `errors` / `warnings` / `info` lists from
  `lifecycle.build_readiness_report`.
- `setup_checklist` — three-boolean dict (`reviewers_ok`,
  `reviewees_ok`, `instruments_configured_ok`) driving the
  right-column checklist, which renders in every draft state
  (1 and 2), not State 1 alone.
- `super_failure` — `dict | None` decoded from the redirect's
  `?super_status=failed&super_button=...&super_step=...&super_error=...`
  query-param set via `views.parse_super_failure`. Slots:
  `button` (one of `"prepare"`, `"activate"`, `"close"`,
  `"release_responses"`, `"stop_release"`, `"close_again"`), `step`,
  `error`.
  Drives the workflow-failure signal line. On a failure at the
  `validate` step the builder re-runs validation and adds
  `first_error` (the first error's message) and `more_errors` (how
  many follow, or empty). The line then quotes that error in place of
  the generic sentence, with *N more on the Validate page* linking
  there when there are more. The message is read from the setup as it
  is now, never from the URL, which carries only the code (findings
  O7). With no error left, the generic sentence stays.

  A `close_again` failure at the `validate` step reads its error from
  `close_again.blocking_errors` instead (validation without the past-End
  rule, then the stale-assignments warning), and its first message is
  quoted the same way. The remainder reads *N more to fix*, **unlinked**:
  the Validate page lists the past End this action ignores and shows stale
  assignments as a warning, so it would not show what blocks. The
  builder marks it with `more_unlinked`.
- `close_again_visible` / `close_again_confirm` — whether *Close again* is
  offered (`close_again.offered`), and the browser-confirm text
  (`close_again.RELEASE_WARNING`) when closing would start a release at
  once, else `""`. See "Close again" below.
- `prepare_confirm` — `dict | None`. Populated
  (`responses_lost` / `responses_deleted` / `group_responses_cleared`
  / `deleted_pairs` keys) when the builder
  is called with `prepare_confirm="responses"` AND a dry-run
  reconcile shows a Prepare run would delete one or more
  responses. Drives the saved-response confirmation banner in
  the card body.
- `scheduled_activation_caption` — `dict | None` shaped
  `{"tone": ..., "text": ...}`, built by
  `build_scheduled_activation_caption`. Drives the scheduled-
  activation signal line. `None` when there's nothing to surface.
- `auto_send_invites_caption` — `dict | None` of the same shape,
  built by `build_auto_send_invites_caption`. Drives the auto-
  send invites signal line.
- `auto_send_reminders_caption` — `dict | None` of the same shape,
  built by `build_auto_send_reminders_caption`. Drives the auto-
  send reminders signal line.
- `bulk_send_enabled` / `bulk_off_line` — whether bulk email may run,
  false until 14G whatever `RRW_BULK_SEND` says (findings L2), and the
  line shown while it is off (`email_dispatch.bulk_send_enabled`,
  `BULK_OFF_LINE`).
- `due_lines` — `list[dict]`, built by `build_due_lines` from
  `due_actions.due_actions`: one per due prompt, with `kind`,
  `offset_index`, `offset`, `anchor_at` (what **Mark as done** posts
  back) and `text`. Empty while `RRW_SCHEDULED_SEND` is on.
- `manual_activate_cancellation` — `dict | None`. Confirmation-
  modal payload for the Activate button when a manual Activate
  click would cancel pending auto-sends, built by
  `build_manual_activate_cancellation`. Shape:
  `{"pending_count": int, "message": str}`. `None` unless the
  session is `validated`, `scheduled_activate_at` is set,
  `invite_offsets` is non-empty and `RRW_SCHEDULED_SEND` is on. The modal lives on the button
  itself, not the right column — see §"Manual-activate cancellation modal".
- `next_action_return_to` — the `return_to` slug, passed
  through.

The builder is read-only; the Workflow card's Prepare is how a
session is validated.

A companion helper `views.parse_super_failure(super_status,
super_step, super_error, super_button)` decodes the workflow
buttons' redirect failure params into the `super_failure` dict
(or `None`). The `super_button` slot identifies which button
failed (one of the six above) so the failure line's copy
varies accordingly. **The slot is optional**: when a URL omits it the
helper falls back from the step name (`generate` / `validate` →
`"prepare"`; `activate` → `"activate"`; `precondition` →
`"prepare"`), so a hand-built or bookmarked URL still resolves.

## State machine

The card has **ten states over nine live numbers** — 1-10, with
`4Err` branching off 4 and **number 3 retired** — plus a **`W`
overlay** that rides on States 4, 5 and 6 rather than replacing them.
Prose elsewhere calls this the *ten-state cascade*, counting the states.
The body and right column are chosen by this cascade in
`next_action_card.html`. **Number 3 is unused**: the builder computes
`validation_summary` only for a `validated` session, so a draft never
carries one, and a Prepare whose Validate step fails lands in State 2
with the failure signal line. The number is not reused, so the other
states keep theirs.

```
if is_setup_empty:                              → State 1
elif is_draft:                                  → State 2
elif is_validated:
    if not validation_summary.can_activate:     → State 4Err
    elif invitations.none:                      → State 4
    elif invitations.generated_not_sent:        → State 5
    else (invitations.sent):                    → State 6
    # independently of which of those three rendered:
    if needs_acknowledge:                       → + the W overlay
elif is_ready:
    if invitations.none:                        → State 7
    elif invitations.generated_not_sent:        → State 8
    else (invitations.sent):                    → State 9
elif is_expired:                                → State 10
```

**`archived` matches no branch.** The card still renders on an
archived session's pages, with no body copy, no buttons (every
visibility flag is false there) and no per-state status detail; only
a signal line whose condition holds appears in the right column.

**`W` is an overlay, not a state.** `needs_acknowledge` is
`report.has_non_blocking_findings`, computed without reference to invitation
state (`app/web/views/_workflow_card.py`), and the template appends its
help-line *after* the body branch instead of in place of it. So `4W` is State
4 with the overlay on, and `5W` and `6W` exist and are reachable. The overlay
adds three things — the help-line under the body, the warning / info pill row
and the Validate link in the right column, and the warnings detour on **Activate
session** ("Warnings detour" below) — and changes no button's visibility,
because `send_invites_visible` reads invitation state alone.

State 4Err is defensive — `mark_validated` only flips
`draft → validated` on a clean report, so re-running Validate in
the `validated` lifecycle and finding errors is rare (it requires
a setup edit that the lifecycle's `invalidate_if_validated` hook
missed).

### Per-state body copy

| State | Trigger | Body |
| --- | --- | --- |
| **1** | `is_setup_empty` | "Session not fully set up. Make sure that reviewers, reviewees, relationships (optional), and instruments have been set up before continuing." Where a linked application takes the rosters: "Session not fully set up. The reviewers and reviewees come from {application}: send them from there. Make sure that the instruments have been set up before continuing." The middle sentence goes once both rosters have arrived. |
| **2** | `is_draft`, no `validation_summary` | "Run **Prepare session** to generate the assignment pairs, create an invitation for each eligible reviewer, and validate that the setup is ready for prime time. Nothing goes live until you activate." |
| ~~**3**~~ | Unused | — |
| **4** | `is_validated` + `can_activate` + no invitations | "Setup is prepared and the reviewer surface is previewable, but there are no invitations. **Prepare session** creates one per eligible reviewer — run it, and if it still creates none, no reviewer is both active and assigned. Or Activate now to receive responses." |
| **4Err** | `is_validated`, not `can_activate` (defensive) | "Validation shows that there are error(s). Resolve them and re-run **Prepare session** before activating." |
| **5** | `is_validated`, invites generated, none sent | "Invitations are ready to send. Send them from Invitations ahead of Activation, or share the session link, or Activate now and send afterwards." |
| **6** | `is_validated`, invites sent | "Invitations are sent; check each one’s delivery on Invitations. Activate the session when you’re ready to receive responses." **The copy claims no more than the send path knows**: `invitations_sent` means an invitation was recorded as sent, and a per-row send after an ambiguous Graph failure keeps that stamp (`spec/operations_pages.md`), so whether it arrived is each row's delivery state on Invitations. |
| **7** | `is_ready`, no Invitation rows yet | "Session is open for responses, but no invitations exist — nobody has been told they can start. Only **Prepare session** creates them and an open session cannot run it: **Revert to draft** first, which stops responses, then fix the roster, Prepare, and activate again." |
| **8** | `is_ready`, invites generated, none sent | "Session is open. Send the prepared invitations so reviewers know they can start." |
| **9** | `is_ready`, invites sent | "Session is open. Send reminders if reviewers fall behind." |
| **10** | `is_expired` (post-Close-session, or closed by the review's end) | "Session is closed. No further responses are being accepted. Revert to draft to reopen for editing — responses are preserved." |

**The `W` overlay** — `is_validated` + `can_activate` +
`needs_acknowledge`, on top of whichever of States 4 / 5 / 6 the invitation
state selected — appends the help-line "{N} warning(s) — review on Validate
before activating." below that state's body. Written `4W` / `5W` / `6W`. It
does not apply in 4Err: the overlay hangs off the `can_activate` branch,
and 4Err is that branch's `{% else %}`.

## Layout

Two-column inner grid: the body copy and a **single row of
action buttons** in the left column, the per-state status aside
in the right column:

```
┌── Workflow (H2) ──────────────────────────────────────────────┐
│ ┌─ .next-action-main (~55%) ─┐ ┌─ .next-action-status (~45%) ┐│
│ │ <p>State-specific body</p> │ │ Per-state status detail +   ││
│ │                            │ │ signal lines (failure /     ││
│ │ (reserved vertical space)  │ │ scheduled / auto-send).     ││
│ │                            │ │                             ││
│ │ ┌── button row (25% × 4) ─┐│ │                             ││
│ │ │ A │ B │ C │ D            ││ │                             ││
│ │ └─────────────────────────┘│ │                             ││
│ └────────────────────────────┘ └─────────────────────────────┘│
└───────────────────────────────────────────────────────────────┘
```

`grid-template-columns: minmax(0, 11fr) minmax(0, 9fr)` — the
left column takes ~55% and the right column ~45% (the left
column carries up to four buttons in its row, so it gets
slightly more room than 50/50). The left column carries a 1px
right border that reads as a vertical divider; below ~720 px
viewport width the columns collapse to a single stacked column
and the divider becomes a horizontal rule above the right-column
content.

The button row is a `.next-action-buttons.next-action-buttons-row`
CSS grid (`grid-template-columns: repeat(4, 1fr)`) so each
visible button locks at exactly 25% of the column width
regardless of how many slots render. With N ≤ 4 visible
buttons the row left-aligns naturally — the empty grid cells
on the right collapse.

**Stable card height.** The `.next-action-body` div flex-grows
(`flex: 1 1 auto`) and carries `min-height: 7.5em`, which reserves
enough vertical space that the button row lands at the same Y
position in every state. The card doesn't grow / shrink as
the state-specific copy or the visible-button count varies.
Multi-paragraph states or the
prepare-confirm banner still expand the body beyond the min —
the rule sets a floor, not a ceiling.

CSS lives in `app/web/templates/base.html` next to the
`.card.next-action` rules.

## Workflow stepper — single-row button layout

The left column hosts a **single row of action buttons** at the
bottom of the column. **Every state surfaces ≤ 4 visible
buttons; inactive buttons are not rendered at all.** The row
uses a 4-column CSS grid so each visible button locks at 25% of
the column width regardless of how many slots render; the row
left-aligns naturally as the empty grid cells collapse on the
right.

**Two-line labels.** Each button's text wraps to two lines via a
literal `<br>` after the first word — `Revert<br>to draft`,
`Prepare<br>session`, `Release<br>responses`, etc. The only
three-word label, `Stop releasing<br>responses`, keeps the verb
phrase together on the first line. Two-line labels stabilise
the row height across states (regardless of which buttons
render, every cell is the same height) and absorb the narrower
visual width the 25% column-width grid gives each button.

The body div above the buttons carries `min-height: 7.5em` (see
"Stable card height" above) so the card
height stays stable when the visible-button count drops from 4 to 0,
and the buttons land at the same Y position in every state.

The 10 conceptual button slots, in prep-then-run order, are:

```
1. Revert to draft   2. Prepare session   3. Close again   4. Send invites
5. Activate session  6. Send reminders    7. Close session  8. Release responses
9. Stop releasing                         10. Archive session
```

### Visibility gates

The view-builder (``views.build_workflow_card_context``) emits
one boolean per slot. Inactive buttons are hidden:

| Slot | ``*_visible`` formula |
|---|---|
| Revert to draft | `is_validated or is_ready or is_expired` |
| Prepare session | `(is_draft and not is_setup_empty) or is_validated` |
| Close again | `close_again.offered`: `is_draft`, `activated_at` set, and the review's end passed or none |
| Send invites | `(is_validated or is_ready) and invitations_generated and not invitations_sent` |
| Activate session | `is_validated` (warnings-detour link when `validation_summary.needs_acknowledge`) |
| Send reminders | `is_ready and invitations_sent` |
| Close session | `is_ready` |
| Release responses | `is_expired and not is_archived and not response_release_window_open` |
| Stop releasing | `response_release_window_open and is_expired and not is_archived` |
| Archive session | `is_expired` |

Two slot pairs are mutually exclusive by construction so they
never co-render: Send invites disappears once they're sent;
Release responses
and Stop releasing share a slot, flipping on
`is_response_release_window_open`, and both stay hidden until
the session has **closed (expired)**, by the Close session button or
by the review's end — the operator only takes the manual release shortcut
once the session is closed.

### Per-state visible-button table

`Pri` = Primary (`.btn`), `Sec` = Secondary (`.btn.secondary`),
`Amber` = Outline-amber (`.btn.alert`), per
`spec/ui_elements.md` §6; blank = not rendered. Order preserved across the row;
blank cells collapse so the row reads left-to-right with no
gaps.

| Button | 1 | 2 | ~~3~~ | 4 | 4Err | 5 | 6 | 7 | 8 | 9 | 10 | 10‡ |
| --- | - | - | - | - | ---- | - | - | - | - | - | -- | --- |
| Revert to draft | | | | Sec | Sec | Sec | Sec | Sec | Sec | Sec | Sec | Sec |
| Prepare session | | Pri | | Sec | Sec | Sec | Sec | | | | | |
| Close again‡‡ | Sec | Sec | | | | | | | | | | |
| Send invites | | | | | Pri† | Pri | | | Pri | | | |
| Activate session | | | | Pri | Pri | Pri | Pri | | | | | |
| Send reminders | | | | | | | | | | Pri | | |
| Close session | | | | | | | | Sec | Sec | Sec | | |
| Release responses | | | | | | | | | | | Sec | |
| Stop releasing | | | | | | | | | | | | Sec |
| Archive session | | | | | | | | | | | Amber | Amber |
| **Visible total** | **0** | **1** | — | **3** | **3–4†** | **4** | **3** | **2** | **3** | **3** | **3** | **3** |

‡‡ **Close again** renders in State 1 or 2 only when `close_again_visible`
(a session that has run, its end passed or none); it adds one to that
column's total (State 1 → 1, State 2 → 2). Its role is Secondary even
beside State 2's Primary Prepare, since Prepare is the forward action.

**The `W` overlay has no column**, because it changes no cell's visibility:
in States 4, 5 and 6 with `needs_acknowledge`, the same buttons render and
**Activate session** becomes an `<a>` to the warnings detour instead of a
form POST. So `4W` is 3 buttons, `5W` is 4 and `6W` is 3 — the same totals as
the states they ride on, and the ≤4 cap holds.

**4Err renders Activate**, by design: `activate_visible` is
`is_validated` alone (`_workflow_card.py`), and 4Err *is*
`is_validated`. 4Err is defensive — a fresh validate found errors in a
session the lifecycle still calls `validated` — and Activate re-runs
validation before it flips (`_workflow.py`), so pressing it in this
state fails safely rather than activating a broken session. The copy
steers toward Prepare because that is the productive move; the button
stays because removing it would be a lifecycle gate that
`activate_visible` does not otherwise draw.

† **4Err is the one column that varies with invitation state.** Every
other state's definition fixes it — State 4 is *"no invitations"*,
State 5 is *"invites drafted"* — but 4Err is defined by
`is_validated` and `not can_activate` alone, so a session that was
Prepared (creating invitations) and then broken renders **Send
invites** as well: four buttons, not three. The ≤4 contract
still holds, with 4Err joining State 5 at the cap.

‡ = `is_response_release_window_open(session)` is True in the `expired` state (i.e. the operator has run Release responses post-close, or a scheduled release has fired). Release and Stop are both gated on `is_expired` — they stay hidden in every pre-expired state regardless of any backdated `responses_release_at`, so the ≤4-button contract holds for every state.

Each state caps at 4 visible buttons; States 5 and 4Err† reach
the cap. The pruning rules above (drop Send invites
once sent, hide Archive
outside `expired`, hide Release/Stop outside `expired`,
Release/Stop share a slot when both eligible) are what keep
the total within budget — without them states 5 / 8 / 9 would
surface 5+ buttons.

`Generate assignments` and `Validate setup` don't render as their
own slots — they live inside **Prepare session**, which runs
Generate + Validate + Invite in sequence (see below).

### Prepare session

The Prepare session button POSTs to
`/operator/sessions/{id}/workflow/prepare` in `_workflow.py`,
which runs three steps in sequence. The run takes seconds on a large
roster, so on submit the clicked button (this
one, or the confirmation's **Regenerate &amp; prepare**, which renders
with it in normal use) reads `Preparing<br>session…`, keeping the
two-line `Prepare<br>session` label's height (one-line
`Preparing…` on Regenerate &amp; prepare), with `aria-busy="true"`,
and a second submit from either is refused until the page changes or a
back-forward cache return. No timeout lifts the refusal, since a
Prepare at scale can outlast any, and a second
one would run concurrently; a load stopped by hand is recovered by
reloading. The buttons stay enabled: busy is `aria-busy`, never
`disabled` (`spec/ui_elements.md` §1, "Navigation busy indicator").
The steps:

1. **Generate.** `assignments.replace_assignments(...)` —
   materialises one `Assignment` row per `(reviewer, reviewee,
   instrument)` triple eligible under each instrument's pinned
   rule. It **reconciles** the existing rows (see
   `spec/assignments.md` "Reconcile + regenerate") — inserting newly eligible
   pairs, deleting pairs the rule no longer produces along with
   their responses, and leaving matched pairs and their responses
   untouched, except that a group-scoped instrument's group it adds
   a member to is cleared. The saved-response confirmation
   detour below gates this step when it would delete responses.
2. **Validate.** `validation.validate_session_setup(...)` →
   `lifecycle.build_readiness_report(...)`. When the report is
   clean and the session is still `draft`,
   `lifecycle.mark_validated(...)` flips `draft → validated`.
   When the report has errors, the chain stops here — assignment
   pairs survive, the session stays in `draft`, and the card shows
   State 2 with the failure signal line ("Validation reported
   errors. The Validate page lists them."); the Validate page
   carries the diagnostic.
3. **Invite.** `invitations.generate_invitations(...)` —
   idempotently creates one `Invitation` row per eligible
   reviewer (assigned, with at least one `include=True`
   assignment, and `status == "active"`), skipping reviewers who
   already have one so existing tokens and states survive. It
   runs **only after a clean Validate**: a failed validation
   returns above this line and creates nothing, so no invitation
   exists for a setup the operator is still fixing. A session
   that validates with zero eligible reviewers creates none and
   leaves `invitations_generated` false, which is a supported
   outcome rather than a failure.

Pre-flight: Prepare runs only while the session is editable
(`draft` / `validated`). A `ready` session must be reverted first.

#### Saved-response confirmation detour

A session reverted from `ready` back to `draft` keeps its
responses (`revert_session_to_draft` preserves them). The
Generate step's reconcile deletes responses for any pair the rule
no longer produces, so re-preparing such a session could destroy
recorded data without warning.

The detour is **impact-driven**: it fires only when a run would
actually delete a response, not whenever responses merely exist.
When the session has responses and the POST carried no
`acknowledge_response_loss` field, the route dry-runs the
reconcile via `assignments.reconcile_impact(...)`. Its
`responses_lost` is the responses on pairs the run would drop
(`responses_deleted`) plus the answers it would clear in groups it
redraws (`group_responses_cleared`). If that is zero, the run
proceeds straight through — no confirmation. If it is non-zero, the
route 303s back to the host page with `?prepare_confirm=responses`.

The workflow card decodes that param (via the `prepare_confirm`
builder kwarg, which re-runs `reconcile_impact` to populate the
`responses_lost` / `responses_deleted` / `group_responses_cleared` /
`deleted_pairs` counts) and renders a confirmation banner in the card
body: *"Preparing will delete N saved responses"* over, when dropped
pairs hold responses, *"Regenerating drops M assignment pairs that the
current setup no longer produces, along with their K saved
responses."*, when a group that gains members holds answers, *"J are on groups
it adds members to, which it clears: a group with someone new in it
is answered again."*, and *"Responses on unchanged pairs, and on groups
that gain no one, are kept."*, then two buttons:

- **Regenerate & prepare** (`.btn.destructive`, since it deletes saved responses) posts back to `/workflow/prepare`
  with `acknowledge_response_loss=true`, which skips the detour
  so the run proceeds: the reconcile deletes the responses on
  the orphaned pairs, keeps the rest, and Validate follows.
- **Cancel** (`.btn.secondary`, per `spec/ui_elements.md` §5a) is a plain link back to
  the host page — nothing runs.

Like the warnings detour on Activate, the confirmation detour
writes no `workflow_run_failed` event — the run is paused at the
operator-choice step, not failed.

### Activate session

The Activate session button POSTs to
`/operator/sessions/{id}/workflow/activate`. Pre-flight requires
`validated` (Prepare must have run first) and refuses `ready`
(already activated).

The route recomputes the readiness report so a setup edit
between Prepare and Activate is caught before the live flip.
When the report has non-blocking findings, the route 303s to
the **warnings detour** at `/validate?activate=1`; the operator
acknowledges warnings inline and the Validate page's banner
POSTs to the per-step `/activate` route (`session_activate`) with
`acknowledge_warnings=true`. When the report has errors (a
regression vs the Prepare report), Activate raises and the route
303s back with `super_status=failed`.

On clean activation, `lifecycle.activate_session(...)` flips
`validated → ready`, opens every instrument
(`accepting_responses = True`), and emits `session.activated`.

If Activate fails — errors at re-validation, or a `LifecycleError`
from `activate_session`'s own pre-checks — the session **stays
`validated`**. Every refusal comes before anything is written, so
there is nothing to roll back; the card renders the failure banner over
the state the session is still in (4Err when re-validation found
errors), and Prepare remains the productive next step.

#### Warnings detour

When the Activate route's recomputed readiness report has
non-blocking findings, the route does NOT fire `activate_session`
directly. Instead it 303s to
`/operator/sessions/{id}/validate?activate=1&return_to=...`. The
Validate page renders a yellow `.banner.banner-warning` with the
warnings inline + an "Acknowledge and activate" submit; the
operator clicks Acknowledge, and a follow-up `/activate` POST
(not `/workflow/activate`) fires from that banner with
`acknowledge_warnings=true`.

Under the `W` overlay — States 4, 5 or 6 with `needs_acknowledge` — the
workflow card renders the Activate session button as an `<a>` to the same
warnings-detour URL so operators reach the acknowledgement step without going
through the Activate POST in the first place. The gate
(`_activate_needs_warnings_detour`) reads `is_validated`, `can_activate` and
`needs_acknowledge`, never invitation state.

#### Failure handling

Both routes wrap their step chain in a try/except that catches
`lifecycle.LifecycleError`, `ValueError`, and the route's
internal `_StepFailed` sentinel; Prepare also catches anything else,
to audit it before it answers 500 (**Any other exception** below). For
the caught set the redirect URL carries
`super_status=failed&super_button=<prepare|activate|close|release_responses|stop_release>&super_step=<step>&super_error=<code>`
so the workflow-failure signal line adapts. `<code>` is the caught
`LifecycleError.code` (or `_StepFailed`'s), absent for a bare
`ValueError`; the message itself stays in the audit event.

**Prepare failures:**

- **Generate raises.** Generate (`assignments.replace_assignments`) is
  one `unit_of_work.atomic` unit, so it rolls itself back whole: no
  assignment change lands and the session keeps its status. The run's
  `session.workflow_run_started` is committed before the steps and
  survives that rollback, so the failure row has its start. A refusal
  from the session-state guard (the session left `draft`/`validated`
  since the page loaded) lands here too. Redirect carries
  `super_button=prepare&super_step=generate&super_error=<code>`.
  The card renders the session's unchanged state on next render.
- **Validate finds errors.** No rollback. The fresh assignments
  stay. The summary is computed only for a `validated` session, so
  the card shows State 2 with the failure signal line. Redirect
  carries `super_button=prepare&super_step=validate`. The audit
  event records the failure for observability.
- **Invite raises.** No rollback: the fresh assignments and the
  `validated` status both stand, and the session is left with
  fewer invitations than it should have. Redirect carries
  `super_button=prepare&super_step=invite`. Recoverable by
  clicking Prepare again — the step is idempotent and picks up
  where it stopped.
- **Any other exception.** An error outside the caught set (an
  `IntegrityError`, an `OperationalError`) still answers 500, but the
  route first rolls back what the failed step flushed and writes the
  run's `session.workflow_run_failed`, with
  `error_message="Unexpected error (<exception class>)."`, so the
  committed start has its failure unless the database itself is
  unreachable, when the attempt is logged.

**Activate failures:**

- **Activate raises.** The session stays `validated`; nothing is
  invalidated and no `session.invalidated` is written. Redirect
  carries `super_button=activate&super_step=activate`.

Each route emits two audit events bracketing the run:

- `session.workflow_run_started` — once per click, with
  `context.button` carrying `"prepare_session"` or
  `"activate_session"`. Prepare commits it before its first step.
  Activate's lands in whichever commit ends the run: the activation's,
  the failure row's, or the warnings detour's own, where the run pauses
  for the acknowledgement rather than failing. An exception Activate
  does not catch commits nothing, its start included.
- `session.workflow_run_failed` — emitted in the except branches
  with `context.button`, `context.step`, and
  `context.error_message`. Successful runs are documented by the
  per-step events (`assignments.generated` + `session.validated`
  + `invitations.generated` for Prepare; `session.activated` for
  Activate) — no separate "succeeded" envelope. All three of
  Prepare's carry the run's `correlation_id`, so the log reads as
  one action. `invitations.generated` is emitted only when rows
  were actually created, so a re-Prepare that finds everyone
  already invited leaves two events, not three.

The warnings detour and the saved-response confirmation detour
both write no `workflow_run_failed` event — the run is paused at
the operator-choice step, not failed.

Pre-flight gates:

- **Prepare** — session not editable (already `ready`) → 303
  with `super_button=prepare&super_step=precondition&super_error=not_editable`
- **Activate** — session already `ready` → 303 with
  `super_button=activate&super_step=precondition&super_error=already_active`
- **Activate** — session not yet `validated` → 303 with
  `super_button=activate&super_step=precondition&super_error=not_validated`
- `is_setup_empty` is True → no defensive gate at the route
  layer; the workflow card renders no Prepare button in State 1
  (`prepare_visible` excludes a setup-empty draft), so there is no
  form to post.

### Other button slots

**There is no Create invites button**; invitations are created by
Prepare's third step (above): `generate_invitations` idempotently
creates one `Invitation` row per assigned active reviewer, skipping
reviewers with no `include=True` assignment and reviewers already
invited. **The step is unreachable from `ready`** — `prepare_visible`
excludes it and the route refuses on `is_editable` — so a session that
reaches `ready` with no invitations has no forward action here, and
States 7's copy names Revert to draft.

- **Send invites** posts to
  `/operator/sessions/{id}/invitations/send-all` via
  `next-action-send-invites-form`, which calls
  `invitations.send_all_invitations`. **It renders disabled until
  14G, whatever `RRW_BULK_SEND` says** (findings L2), with
  `BULK_OFF_LINE` as its hover title, and the route answers 409 before
  reaching the service; see "Bulk email off" below. Under the session lock the service lists
  `invitations.list_sendable_invitations` — every `pending`
  invitation whose reviewer is **still** assigned and active — sends
  each via `invitations.send_invitation`, and commits once (findings
  Bc5). A reviewer
  inactivated or dropped from every included assignment after being
  invited keeps their row and is skipped, not deleted.

  The **eligibility test** is the one the Manage Invitations table
  filters its rows by and the one `generate_invitations` enrols on —
  assigned (at least one `include=True`) and `status == "active"`.
  The *sets* differ, and only the test is shared: the table lists
  eligible reviewers whether or not they have an invitation and
  whatever its status, while the send set is the `pending` subset of
  those. Four surfaces share one helper,
  `invitations._assigned_active_reviewer_ids`:
  `generate_invitations`, this button, the scheduled auto-send and the
  per-row **Send**. Those four cannot drift apart, because there is
  one query.

  **The Manage Invitations table is a fifth surface and a second
  copy.** It reaches the same predicate through
  `monitoring._assigned_active_reviewers`, a separate `select` with
  the same three filters. Two copies of a query agree by luck, not by
  construction.
- **Send reminders** posts to
  `/operator/sessions/{id}/invitations/remind-incomplete` via
  `next-action-send-reminders-form`. Calls
  `invitations.send_reminders_to_incomplete` for reviewers whose
  assignments aren't complete. Disabled, and its route refusing, until
  14G as Send invites is.

Each invitation form is rendered alongside its visible button —
Send invites only when `send_invites_visible` is True
(generated but not sent), Send reminders only when
`send_reminders_visible` is True (`is_ready and invitations_sent`).
Each form carries a hidden `return_to=<slug>` field; the route's
`_invitation_redirect_url` helper consults `_REVERT_RETURN_TO` +
the special `"home"` slug to resolve the 303 target. Direct form
posts elsewhere (e.g. tests hitting the route without the form's
hidden field) fall back to `/operator/sessions/{id}/invitations`.
The underlying routes gate whatever the form's visibility: both answer
409 until 14G, whatever `RRW_BULK_SEND` says (`spec/lifecycle.md` §3.5); `send-all`
accepts `validated` or `ready`, and `remind-incomplete` accepts `ready`
only (409 otherwise), each decided again under the session lock by the
invitation service (`spec/lifecycle.md` §3.1).

**Bulk email off.** Until 14G wires paced bulk dispatch, whatever
`RRW_BULK_SEND` says (findings L2: on, the routes stamped invitations
`sent` and queued outbox rows that nothing dispatched), the two bulk buttons stay
visible, disabled, rather than hidden: this departs from the card's
hide-inactive rule on purpose, because the operator asked for them
inactive. The visibility rules above are unchanged. While either is
visible, an `amber-grey` signal line (`#next-action-bulk-off`) says
"Bulk email isn't available yet: share the session link from
Invitations instead.", linking to `#share-session-link` on Invitations
(`spec/operations_pages.md`). Sending one reviewer's email stays live
per row on Invitations.

- **Revert to draft** posts to `/operator/sessions/{id}/revert`, which
  calls `lifecycle.operator_revert`. It locks and re-reads the session and
  dispatches by the status it reads there, not the row loaded with the
  request (`spec/lifecycle.md` §2.6), so the form the page showed does
  not decide the branch:
  - States 4 / 4Err / 5 / 6 (`is_validated`): via
    `next-action-revert-form`. Dispatches to
    `lifecycle.invalidate_session(reason="operator_revert")` →
    `validated → draft`, audit `session.invalidated`.
  - States 7 / 8 / 9 (`is_ready`) + State 10 (`is_expired`):
    via `next-action-pause-form` with hidden `confirm=true`.
    Dispatches to `lifecycle.revert_session_to_draft` →
    `ready → draft` or `expired → draft` (it accepts
    both starting states), audit `session.reverted_to_draft`.
    Instruments flip `accepting_responses = False`; responses
    are preserved.

### Close / Release / Stop / Archive buttons

The post-activation buttons, and *Close again*, share a workflow-routes
sub-module (`app/web/routes_operator/_workflow.py`):

- **Close session** posts to
  `/operator/sessions/{id}/workflow/close` via
  `next-action-close-form`. Live in States 7, 8 and 9
  (`close_visible = is_ready`). Calls `lifecycle.expire_session`
  — the service keeps the enum's name, the button keeps the
  operator's — for `ready → expired` + closes every instrument
  (`accepting_responses = False`); each instrument's visibility
  policy then governs whether reviewers can still see what they
  submitted (`spec/reviewer-surface.md` "Lifecycle gating"). Emits
  `session.expired`. The button is not the only way to `expired`: the
  review's end (End, or with no End, Release responses from) closes a
  `ready` session unattended (`observe_deadline`; `spec/lifecycle.md` §4),
  with the same effect, so a session can arrive in State 10 with no
  click, and its release window can open without one.
- **Close again** posts to
  `/operator/sessions/{id}/workflow/close-again` via
  `next-action-close-again-form`, labeled `Close<br>again`. Live in Draft
  (State 1 or 2) when `close_again_visible`. It is for a Draft session that
  has been activated before whose review's end has passed, or has none:
  Prepare refuses the past End, so this is the way back to Closed without
  reopening the session to reviewers. Calls
  `close_again.close_from_draft` (`spec/lifecycle.md` §2.8) → `draft →
  expired`, every response kept, no email sent, no regenerate. Emits
  `session.expired` with `context={"from": "draft"}`. Refusals redirect
  with `super_status=failed&super_button=close_again` and a code, each with
  its fixed line in `SUPER_ERROR_MESSAGES`: `not_draft`, `never_ran`,
  `end_ahead` (step `precondition`) and `close_again_blocked` (step
  `validate`, which quotes the first blocking error; "Workflow-failure
  signal"). **Confirm:** one click, except when *Release responses from* has
  passed and *until* has not: closing would start the release at once, so
  the form carries `data-close-again-confirm` (`close_again_confirm`) and a
  native browser confirm asks first; cancelling submits nothing.
- **Release responses** posts to
  `/operator/sessions/{id}/workflow/release-responses` via
  `next-action-release-responses-form`. Live in State 10 only,
  when the release window isn't currently open
  (`release_responses_visible = is_expired and not is_archived
  and not response_release_window_open`) — the operator only
  takes the manual release shortcut after a session has closed.
  Calls `lifecycle.release_responses_now` → stamps
  `responses_release_at = now()` and clears any prior
  `responses_release_until`. Emits `session.responses_released`.
- **Stop releasing** posts to
  `/operator/sessions/{id}/workflow/stop-release` via
  `next-action-stop-release-form`. Live in State 10 only, when
  the release window is currently open
  (`stop_release_visible = response_release_window_open and
  is_expired and not is_archived`) — the `is_expired` gate
  prevents a backdated `responses_release_at` on a pre-close
  session from surfacing the button. Calls
  `lifecycle.stop_responses_release` → stamps
  `responses_release_until = now()` (the release window closes
  immediately). Emits `session.responses_release_stopped`.
- **Neither Send invites nor Send reminders on a linked session** whose
  application takes the email lock (`linked_apps.Lock.EMAIL`): both visibility flags are false, no due prompt is listed, and
  `invitations/send-all` and `invitations/remind-incomplete` are `409`.
  The application sends its own email.
- **Neither Release nor Stop release on a linked session**
  (`linked_apps.locks(session, Lock.RELEASE)`, `spec/handoffs.md` §5):
  both visibility predicates also require the lock off, and a direct POST to either
  route redirects with `super_error=linked_release`.
- **Archive session** posts to
  `/operator/sessions/{id}/workflow/archive` via
  `next-action-archive-form`. Live in State 10 only
  (`archive_visible = is_expired`) — the operator must click
  Close session first. The underlying
  `lifecycle.archive_session` service is permissive (accepts
  any non-archived state) so deep-link / curl POSTs from
  `ready` still work; the chrome focuses on the
  close-then-file-away sequence to keep the per-state button
  count manageable. Emits `session.archived`. Redirects to
  `/operator/sessions/archived` so the operator sees their
  just-archived row in context (this is the only post-activation
  button whose 303 target isn't the host page).

## Right column

The right column is a `<aside class="next-action-status"
id="next-action-status">` block. It carries up to two layers,
stacked top-to-bottom:

1. **Per-state status detail** — a heading + content block
   (checklist, validation counts + Validate link, or short status
   copy), keyed on the workflow state.
2. **Signal lines** — inline icon-prefixed paragraphs (no
   background, no border). Up to four lines render depending on
   the data; they're driven by `super_failure`,
   `scheduled_activation_caption`, `auto_send_invites_caption`,
   and `auto_send_reminders_caption`, plus the bulk-off line and the due
   prompts (below). The signals are largely
   state-independent — they appear in any state when their
   source caption is non-None.

### Right-column content by state

The cell shows the per-state status detail. Any non-None signal
line (failure / scheduled-activation / auto-send invites / auto-
send reminders) renders below the detail; the per-signal
condition tables in the next section say when each is non-None.

Each row is a single inline paragraph — the bold label (e.g.
**Setup checklist**, **Validation issues**, **Status**) leads,
an em dash follows, then the content flows inline. Lists wrap as
needed but the label stays on the same line as the first content
item; there's no separate heading row.

| State | Per-state status detail |
| --- | --- |
| **1** (setup empty) | **Setup checklist** — renders in every draft state (1 and 2), not State 1 alone, so an all-✓ row confirms the operator is ready to Prepare. Three inline entries (Reviewers / Reviewees / Instruments), each prefixed by a ✓ or ✗ pill and linked to the relevant Operations-row page. Wraps on narrow viewports. The Instruments entry is `instruments_configured_ok`, i.e. `not has_unconfigured`: every instrument has at least one visible response field **and** all three Band 1 links touched (`instruments/_instrument_crud.py` `configured_counts`). It is **not** a rule-pinning check — a NULL `rule_set_id` (all three Links set to *All* / *All* / *Individual*, Full Matrix) does not fail it; a Link still `Not set` does. |
| **2** (draft, not yet validated) | **Setup checklist** only (as State 1). |
| ~~**3**~~ | Unused. |
| **4** (validated, no invites) | **Status** — "Setup validated." |
| **4Err** (validated + errors, defensive) | **Validation issues** — error / warning / info count pills inline, followed by a single **Review on Validate** link (rendered by `operator/partials/_next_action_issue_list.html`). The card carries the counts, not the issues: the Validate page is the authoritative diagnostic surface. |
| **5** (validated + invites generated) | Same as State 4 — **Status** — "Setup validated." |
| **6** (validated + invites sent) | Same as State 4 — **Status** — "Setup validated." |
| **7** (ready, no invitations yet) | (no detail) |
| **8** (ready, invites generated) | (no detail) |
| **9** (ready, invites sent) | (no detail) |
| **10** (expired) | (no detail) |

**Under the `W` overlay** the "Setup validated." line is followed by a
per-warning pill row and the Validate link, so the operator can see how much
they're about to acknowledge before clicking the detour — and read what, on
Validate. (The left column's help-line already says "review on Validate before
activating", so the overlay names Validate in both columns.) That block hangs off
the shared `is_validated` + `can_activate` branch, so it renders over States 4,
5 and 6 alike — not over 4Err, which takes its own shape above instead.

States 5 / 6 otherwise share State 4's status block; an
invite-counter / deadline aside can land as a follow-up.
States 7 / 8 / 9 / 10 have no detail block yet — invitation-status
counters + a "closed at «X»" stamp are deferred.

### Signal lines

All signal lines live inside a `.next-action-signals` flex column
beneath the per-state status detail. Each line is a
`.next-action-signal.next-action-signal--<tone>` paragraph with a
leading `.next-action-signal-icon` span. No banner background, no
border — the icon tone carries the urgency cue:

| Tone | Icon | Meaning |
| --- | --- | --- |
| `error` | ✗ (error colour) | Workflow failure (Prepare or Activate). |
| `amber-warning` | ⚠ (warning colour) | Caption is configured but precondition not yet met. |
| `amber-grey` | ⓘ (muted text colour) | Caption is configured but inert (anchor-null, or post-skip one-shot). |
| `green` | ✓ (success colour) | Caption is effective (will fire / dispatch as scheduled). |

Lines render in this top-to-bottom order: failure first (most
urgent), then scheduled-activation, then auto-send invites, then
auto-send reminders, then the bulk-off line, then the due prompts.

**With `RRW_SCHEDULED_SEND` off** (the default; `spec/lifecycle.md` §8.1),
`build_auto_send_invites_caption` and `build_auto_send_reminders_caption`
return `None` whatever the offsets hold, so no line promises an automatic
send and the "System will dispatch automatically" rows below do not render;
the schedule timeline lists no auto-send row, and
`build_manual_activate_cancellation` returns `None`. The scheduled-activation
signal is unaffected. The offsets time **due prompts** instead (next).

#### Due prompts

While `RRW_SCHEDULED_SEND` is off, an invite or reminder offset whose
moment has passed (`due_actions.due_actions`, rules in
`spec/lifecycle.md` §8.1) renders one `amber-warning` line, in the
operator's session zone, with a count and a **Mark as done** button:

- invites: "Invitations due («offset» from Start, «moment»): N not yet
  sent." N is the invitations still to send; due in `validated` or `ready`.
- reminders: "Reminders due («offset» from End, «moment»): N reviewers
  not finished." N is the incomplete reviewers with an invitation; due in
  `ready` only.

No line renders for an entry that is sent, skipped or handled, or when
the count is zero. Each line links to Invitations and to the session link
card (`#share-session-link`).

**Mark as done** posts `kind`, `offset_index`, `offset` and `anchor_at`
(ISO 8601) to `POST /operator/sessions/{id}/workflow/due-done`
(`due_actions.mark_done`). The four name the entry the line was drawn
from, so a form from a page drawn before another tab changed the offset
or moved Start or End is refused rather than marking whatever entry now
holds that position; an entry no longer due just redirects, as does any
entry on a session whose linked application takes the `email` lock, where
nothing is due. It writes
`session.scheduled_invites_handled` / `session.scheduled_reminders_handled`,
which count as fired for dedup (`spec/lifecycle.md` §8.2.6). Any session
operator may press it, in any state.

#### Workflow-failure signal

Renders when `super_failure` is populated (i.e. the page was hit
with `?super_status=failed&super_button=<button>&super_step=<step>&super_error=<code>`).
Bold headline: **"<Button label> failed at the <step>."** — the
label comes from `super_failure.button` through a map in the
partial that carries **all six** values the routes pass, each
spelled as its button renders it: `prepare` → "Prepare session",
`activate` → "Activate session", `close` → "Close session",
`release_responses` → "Release responses", `stop_release` →
"Stop releasing responses", `close_again` → "Close again". An unrecognised value headlines the
generic **"Action failed"** rather than any named button, so a
seventh value added to the vocabulary reads vague instead of wrong.
The step maps via `_step_label_map` (`generate` → "Generate
assignments", `validate` → "Validate setup", `invite` → "Create
invitations", `activate` → "Activate session", `close` → "Close
session", `precondition` → "pre-flight check"), and **the step
phrase is suppressed when it repeats the button label** — "Close session failed at the Close
session." says nothing twice. The error detail (when
present) renders inline below the headline: fixed copy looked up by
the `super_error` code in `SUPER_ERROR_MESSAGES`
(`app/web/views/_workflow_card.py`), and nothing for an unlisted code,
so a link cannot put its own words on the card. When `first_error` is
set it replaces that copy: the first error's message, then *N more on the
Validate page* (linked) after a Prepare or Activate failure, or *N more to
fix* (unlinked) after a *Close again* failure (`super_failure`, above). State 4Err's
validation counts and their Validate link continue to render in
the per-state detail block — the failure signal doesn't suppress
them.

#### Scheduled-activation signal

Built by `views.build_scheduled_activation_caption` from session
state × `sessions.scheduled_activate_at` (the operator-set Start
anchor):

| Session state | `scheduled_activate_at` | Signal |
| --- | --- | --- |
| any but `ready` | unset, no skip / failure event (below) | (none) |
| `draft`, `expired` or `archived` | set | ⚠ "Scheduled activation at «X» — currently inactive: Prepare session before then or the schedule will skip." |
| any but `ready` | unset, and the session's newest audit event is `session.scheduled_activation_skipped` / `session.scheduled_activation_failed_persistent` | ⓘ "Scheduled activation at «X» — reason: «reason»." (the failed event reads "Scheduled activation gave up at «X» — …"), «X» and «reason» from that event; «X» is the event's `context.scheduled_at`, and reads "unknown" when that is missing, not a string or not a parseable ISO datetime. One-shot: any newer audit event for the session clears it. |
| `validated` | set | ✓ "System will auto-activate at «X». You can also click Activate now." |
| `ready` | (any — moot post-activation) | (none — the existing "Activated at «X»" treatment covers it) |

`build_scheduled_activation_caption` returns `None` early only for
`ready`, so the skip / failure notice and the ⚠ row also reach
`expired` and `archived`.

See `guide/archive/segment_18G_scheduled_events.md` Part 1 for the
service-side contract (editor gate, persistence across
invalidation, fire-time skip semantics).

#### Auto-send invites signal

Built by `views.build_auto_send_invites_caption` from
`sessions.invite_offsets` + `scheduled_activate_at` + session
state + whether any `Invitation` rows exist. «X» is the earliest
fire moment the offsets resolve to against Start. Two preconditions
gate the trigger:

- **Prepared** — `session.status` is `validated` or `ready`. The
  trigger refuses to dispatch from `draft` because manual Send
  also refuses (`_require_validated_or_ready` on the route, and
  `require_validated_or_ready` under the lock in the service). The
  skip reason is
  `not_prepared`.
- **Invitations created** — at least one `Invitation` row exists
  for the session. The skip reason is `invitations_not_created`.

On a session whose linked application takes the `email` lock there is
no caption: the trigger skips every entry (`linked_app_email_off`,
`spec/linked_sessions.md`).

| `invite_offsets` | `scheduled_activate_at` | Prepared? | Invitations created? | Signal |
| --- | --- | --- | --- | --- |
| empty / null | (any) | (any) | (any) | (none) |
| set | unset | (any) | (any) | ⓘ "Auto-send invites are configured (N entries) but currently inactive — no Start to anchor against. They reactivate when Start is re-set." |
| set | set | no (draft) | (any) | ⚠ "Auto-send scheduled at «X» — currently inactive: Prepare session before then or these will skip." |
| set | set | yes (`validated`) | no | ⚠ "Auto-send scheduled at «X» — currently inactive: there are no invitations to send. Prepare creates one per eligible reviewer — run Prepare session before then, or these will skip." |
| set | set | yes (`ready`) | no | ⚠ "Auto-send scheduled at «X» — currently inactive: there are no invitations to send. Creating them needs Prepare, which an open session cannot run — revert to draft (this stops responses), fix the roster, then Prepare and activate again before then, or these will skip." |
| set | set | yes | yes | ✓ "Auto-send scheduled at «X». System will dispatch automatically; you can also Send all now." |

In this table **Prepared?** follows the trigger: `validated` or `ready`.
**Known defect** (`guide/segment_14G_scheduled_email.md` Item 3): the
caption builder tests `is_draft` and then `is_ready`, so it treats
`expired` and `archived` as prepared — with invitations it shows those
states the ✓ "System will dispatch automatically" row, without them the
`validated` row's ⚠ copy — while the trigger skips both with
`not_prepared` (an inline `is_validated` / `is_ready` test in
`_fire_invite_entry`, `app/services/scheduled_events/_invites.py`). The caption is wrong in
those two states, not the contract.

#### Auto-send reminders signal

Built by `views.build_auto_send_reminders_caption` from
`sessions.reminder_offsets` + `deadline` + session state +
whether any `Invitation` rows exist. «X» is the earliest fire
moment the offsets resolve to against End. Two preconditions gate
the trigger:

- **Prepared + activated** — `session.status == "ready"`. This
  subsumes the auto-send-invites "Prepared" condition; reminders
  fire only after the session has opened.
- **Invitations created** — reminders piggyback on existing
  `Invitation` rows (each reminder reuses the previously-issued
  invitation URL, or sends a fresh invitation when a Regenerate has
  rotated it), so the trigger requires invitations to be
  **created**, not necessarily sent. The skip reason is
  `no_invitations`.

As for invites, a session whose linked application takes the `email`
lock has no caption.

| `reminder_offsets` | `deadline` | Session `ready`? | Invitations created? | Signal |
| --- | --- | --- | --- | --- |
| empty / null | (any) | (any) | (any) | (none) |
| set | unset | (any) | (any) | ⓘ "Auto-send reminders are configured (N entries) but currently inactive — no End to anchor against. They reactivate when End is re-set." |
| set | set | no | (any) | ⚠ "Auto-send reminders scheduled at «X» — currently inactive: activate the session before then or these will skip." |
| set | set | yes | no | ⚠ "Auto-send reminders scheduled at «X» — currently inactive: there are no invitations, so there is nobody to remind. This caption renders only once the session is open, and an open session cannot run Prepare — revert to draft (this stops responses), fix the roster, then Prepare and activate again before then, or these will skip." |
| set | set | yes | yes | ✓ "Auto-send reminders scheduled at «X». System will dispatch automatically; you can also Send reminders to incomplete now." |

### Manual-activate cancellation modal

Drives a browser confirm dialog on the Activate button, not a
right-column signal. The `manual_activate_cancellation` context
key is populated when a manual Activate click would cancel
pending auto-sends — i.e. when the session is `validated`,
`scheduled_activate_at` is set (the builder does not test that it
is in the future) **and** `invite_offsets` has at least one entry **and** scheduled
send is on (`RRW_SCHEDULED_SEND`; off, there is nothing to cancel)
**and** no linked application takes the `email` lock (its entries are
skipped, so activating cancels nothing).
Payload: `pending_count`, the length of the whole `invite_offsets`
list rather than the future-only subset, and `message`, which the
Activate form carries as `data-manual-activate-confirm` ("N
scheduled auto-send invitation(s) will be cancelled by activating
now. Continue with manual activation?"). On confirm, the
existing `/workflow/activate` POST runs and `scheduled_activate_at`
clears in the same transaction; `invite_offsets` stays on the
column but becomes inert via the §8.2.2 anchor-null rule (per
`spec/lifecycle.md`).

## POST routes

Quick reference. Every action ultimately resolves to one of these
routes:

| Route | Service | Allowed prior state | Resulting state | Audit event |
| --- | --- | --- | --- | --- |
| `POST /operator/sessions/{id}/workflow/prepare` | `assignments.replace_assignments` → `lifecycle.mark_validated` (on clean Validate) → `invitations.generate_invitations` | `draft` or `validated` (`is_editable`) | `validated` (or `draft` on Validate errors; detour to host page with `prepare_confirm=responses` in the saved-response case) | `session.workflow_run_started` with `context.button="prepare_session"` + per-step events; `session.workflow_run_failed` on failure |
| `POST /operator/sessions/{id}/workflow/activate` | `lifecycle.activate_session` (re-validates first) | `validated` | `ready` (or detour to Validate page in the warnings case) | `session.workflow_run_started` with `context.button="activate_session"`; `session.workflow_run_failed` on failure |
| `POST /operator/sessions/{id}/workflow/close` | `lifecycle.expire_session` | `ready` | `expired` (every instrument flips `accepting_responses = False`) | `session.expired` |
| `POST /operator/sessions/{id}/workflow/release-responses` | `lifecycle.release_responses_now` | `expired`, not linked (else `super_error` `archived_*`, `linked_release` or `open_*`) | unchanged (stamps `responses_release_at = now()`, clears `responses_release_until`) | `session.responses_released` |
| `POST /operator/sessions/{id}/workflow/stop-release` | `lifecycle.stop_responses_release` | `expired`, not linked (else `super_error` `archived_*`, `linked_release` or `open_*`) | unchanged (stamps `responses_release_until = now()`) | `session.responses_release_stopped` |
| `POST /operator/sessions/{id}/workflow/archive` | `lifecycle.archive_session` | any non-archived state | `archived` (every instrument flips `accepting_responses = False`); 303 → `/operator/sessions/archived` | `session.archived` |
| `POST /operator/sessions/{id}/assignments/generate` | `assignments.replace_assignments` | `draft` or `validated`; once rows exist it needs `confirm_replace=true` (else 303 to `/assignments?needs_confirm=1`) and, when any response exists, `acknowledge_response_loss=true` (else 400) | `draft` (`replace_assignments` calls `lifecycle.invalidate_if_validated`, so `validated` falls back to `draft`) | `assignments.generated`; `session.invalidated` (reason `assignments_generated`) when it was `validated` |
| `POST /operator/sessions/{id}/activate` | `lifecycle.activate_session` | `validated` | `ready` | `session.activated` |
| `POST /operator/sessions/{id}/revert` (when `is_validated`) | `lifecycle.operator_revert` → `invalidate_session` | `validated` | `draft` | `session.invalidated` |
| `POST /operator/sessions/{id}/revert` (when `is_ready` or `is_expired`) | `lifecycle.operator_revert` → `revert_session_to_draft` | `ready` or `expired` | `draft` | `session.reverted_to_draft` |
| `POST /operator/sessions/{id}/invitations/send-all` | `invitations.send_all_invitations` (`send_invitation` per row of `list_sendable_invitations` — `pending` **and** still eligible — in one commit) | `validated` or `ready` — but the route answers 409 until 14G whatever `RRW_BULK_SEND` says (findings L2) | unchanged | per-invitation send events |
| `POST /operator/sessions/{id}/invitations/remind-incomplete` | `invitations.send_reminders_to_incomplete` | `ready` — but the route answers 409 until 14G whatever `RRW_BULK_SEND` says (findings L2) | unchanged | one batch `reminders.sent` |
| `POST /operator/sessions/{id}/workflow/due-done` | `due_actions.mark_done` | any (session operator); only an entry still due is recorded | unchanged | `session.scheduled_invites_handled` / `session.scheduled_reminders_handled` |

**The per-step `/assignments/generate` and `/activate` routes stay
alive although the Workflow card POSTs to neither directly.**
`/activate` is load-bearing for the Validate page's warnings-detour
banner; `/assignments/generate` is not on the card; it stays as a small
surface for direct callers (test fixtures, programmatic-validate
hooks).

All `/activate` and `/revert` routes honour the form field
`return_to` against the `_REVERT_RETURN_TO` allowlist and 303 to
the corresponding child page; values outside the allowlist
(including `home`) 303 to `/operator/sessions/{id}`.

## Source-of-truth pointers

- Partial: `app/web/templates/operator/partials/next_action_card.html`
- Right-column Validate-link partial:
  `app/web/templates/operator/partials/_next_action_issue_list.html`
- Context builder: `app/web/views/_workflow_card.py`
- Prepare + Activate routes: `app/web/routes_operator/_workflow.py`
- Per-step lifecycle routes: `app/web/routes_operator/_session_home.py`
  (`session_activate` / `session_revert_to_draft`),
  `app/web/routes_operator/_assignments.py` (`assignments_generate`)
- Per-step invitation routes: `app/web/routes_operator/_operations.py`
  (`invitations_send_all` / `invitations_remind_incomplete`).
  Prepare creates the invitations; there is no per-step route.
- Lifecycle service: `app/services/session_lifecycle.py`
- Invitations service: `app/services/invitations.py`
- Audit-event registry: `app/services/audit.py` (`EVENT_SCHEMAS`)
- CSS: `app/web/templates/base.html` (`.card.next-action` family)
