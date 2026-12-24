# All buttons — operator surface audit

Every interactive button (and button-styled anchor) on the
operator-facing surface, organised by page and card. Each row names the
control and the **role it must carry**.

> **`spec/ui_elements.md` §6 owns the role definitions.** The legend
> below is the reading key for the *Canonical* column, never a second
> definition of a role; where the two could differ, §6 governs. For
> Session Home's behaviour rather than its buttons read
> `spec/session_home.md`; for the Workflow card's state machine,
> `spec/workflow_card.md`.

Use it to:

- spot drift between similar buttons on different pages,
- pick the canonical class when adding a new button,
- queue up button-style migration sweeps.

Scope:

- Operator-facing templates only — `app/web/templates/operator/`
  including its `partials/` folder. The reviewer surface is out of
  scope here.
- Excludes pure form controls (text inputs, checkboxes, file inputs,
  selects). Only includes button-shaped controls (`<button>`,
  `<input type="submit">`, button-styled `<a>`).
- Conditional / state-dependent buttons are listed per state when
  the canonical style differs (e.g. an active "Generate" vs a
  disabled placeholder "Generate").
- Per-row buttons in tables (Invitations, Responses, sessions list)
  are listed once with a "per row" note.
- Per-instrument buttons on the Instruments page are listed once
  (one instrument's worth) with a "per instrument card" note.
- Controls a shared partial renders on several pages — the date-time
  field's buttons and the row pager — are listed once, in Section 23.

Canonical-style column references the taxonomy in
[`spec/ui_elements.md`](../spec/ui_elements.md) §6 Buttons. The
shorthand:

| Tag | What it means |
|---|---|
| **Primary** | Solid fill. The page's single main affirmative action. |
| **Secondary** | White bg + `border-default` outline. The default button — routine submits, Cancel, View detail, etc. |
| **Destructive** | Outline red. The confirm step inside `.card.danger-zone`, and the roster Setup pages' `Delete` for checkbox-selected rows — which carries the role **outside** a danger zone. See `spec/ui_elements.md` §6. |
| **Outline-amber** | Outline amber. Serious but recoverable: archive, purge-and-archive, acknowledge-and-activate, and the recovery action inside a `.card.lock`. (See `spec/ui_elements.md` §6.) |
| **Nav (page-internal)** | Page-internal view switcher (e.g. Email Template tabs). Reuses the chrome's `.nav-tab` styling for visual consistency: active uses `<span class="nav-tab active" aria-current="page">`, siblings use `<a class="nav-tab">`, "coming soon" uses `<span class="nav-tab disabled" aria-disabled="true">`. Wrap in `.tab-strip`. (See `spec/ui_elements.md` §6.) |
| **Inline text-button (`.btn-reset`)** | Single-line link-styled button used to revert a single field inside an editor without cancelling and exiting. (See `spec/ui_elements.md` §6.) |
| **Icon button (`.btn-icon`)** | Borderless single-glyph affordance; the row pager's steps. (See `spec/ui_elements.md` §6.) |
| **Return-to (`.back-link`)** | Top-of-body inline link to "wherever you came from" (`return_to_url` round-trip). Required on chrome-detour pages (Operator Settings, About) and on the Sys Admin child pages. (See `spec/ui_elements.md` §6.) |
| **Account-menu entry** | The anchors in the top bar's account menu (`.tb-menu a`) — Settings / Admin / Guide / About and Sign out. Defined in `spec/ui_elements.md` §1 and `spec/visual_style_rrw.md` "Top bar", not in `.btn` family. |
| **Chrome nav** | The two-row session top-nav tabs (`.nav-tab`). Lives in `spec/visual_style_rrw.md` "Operator session chrome", not in the `.btn` family. |
| **Disabled** | Visual variant of any role — opacity 0.5, `cursor: not-allowed`, `aria-disabled="true"`; applied once, not again inside an already-faded locked strip. |
| **Inline link** | `<a>` rendered without a `.btn` class; reads as a hyperlink, not a button. |

Format note: counts for "per row" / "per instrument" buttons are
counted as 1 in the running number; the duplication is in markup,
not in distinct affordances.

---

## Section 1 — Chrome (every session-scoped operator page)

Source: `app/web/templates/operator/partials/session_top_nav.html`.
Rendered inside `.session-nav-card` on every session-scoped page.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 1 | Session-home anchor | Session Home | `<a>` | `session-home-anchor` (active variant when on Home) | Chrome nav | Tall left-column anchor, two-row chrome |
| 2 | Setup tab row | Reviewers | `<a>` | `nav-tab` (`.active` when current page) | Chrome nav | |
| 3 | Setup tab row | Reviewees | `<a>` | `nav-tab` | Chrome nav | |
| 4 | Setup tab row | Relationships | `<a>` | `nav-tab` | Chrome nav | Renders only when `relationships_enabled` |
| 5 | Setup tab row | Instruments | `<a>` | `nav-tab` | Chrome nav | |
| 6 | Setup tab row | Email Template | `<a>` | `nav-tab` | Chrome nav | |
| 7 | Operations tab row | Validate | `<a>` | `nav-tab` | Chrome nav | |
| 8 | Operations tab row | Assignments | `<a>` | `nav-tab` | Chrome nav | Operations row, never Setup |
| 10 | Operations tab row | Invitations | `<a>` | `nav-tab` | Chrome nav | |
| 11 | Operations tab row | Responses | `<a>` | `nav-tab` | Chrome nav | |
| 12 | Setup tab row | Observers | `<a>` | `nav-tab` | Chrome nav | Renders only when `observers_enabled`. **Numbered 12 rather than slotted after Relationships** — numbers here are stable identifiers other documents cite, so a new tab takes the next free one and the row order is not the render order |
| 13 | Operations tab row | Extract data | `<a>` | `nav-tab` | Chrome nav | The fifth Operations tab. Render order is Assignments, Validate, Invitations, Responses, Extract data — `spec/operator_ui_concept.md` §5 carries the row contract |

---

## Section 2 — Sessions overview (`/operator/sessions`)

Source: `app/web/templates/operator/sessions_list.html`.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 193 | Filter | Add new session | `<a>` | `btn` | Primary | The lobby's **only** create affordance, in every state — the first-run card names this button instead of carrying a second one (`spec/sessions_overview.md` "Empty state") |
| 194 | Filter | Rehydrate / Go to Archive | `<a>` | `btn secondary` | Secondary | Always rendered; `Go to Archive` is active in every state, `Rehydrate` in every state **in which it renders at all** — it is gated behind `rehydrate_enabled`, which ships false, so by default it is absent rather than inactive (`spec/rehydrate.md`) |
| 194a | Filter | Clear | `<button type="button">` | `btn secondary` | Secondary | Empties the filter box. `Clear`, not `Cancel`: the control is a filter, and a live filter has nothing in flight to cancel. Only when live sessions exist; inert as a `<span class="btn secondary disabled">`, not a disabled `<a>`, because `a.btn.disabled` still navigates. **Note the adjacency**: the `Sessions` card's tag strip carries its own `Clear` chip, which clears the selected tags rather than the box |
| 195 | Row expander (single / bulk) | Delete / Delete all | `<button type="submit">` | `btn destructive` | Destructive | Lives in the row expander, not a standalone Danger Zone card; gated behind a "Yes, delete" checkbox — see `spec/sessions_overview.md` |
| 199 | Row expander (single) | Save | `<button type="button">` | `btn secondary` | Secondary | Posts the row's Name / Code / Deadline / Tags to `{id}/lobby-edit`. Name, Code and Deadline are editable in `draft` and `validated` (`is_editable`, as on Session Home); Tags in any state |
| 200 | Row expander (single) | Cancel | `<button type="button">` | `btn secondary` | Secondary | Unticks the row, which closes the expander; writes nothing |
| 201 | Row expander (single) | Duplicate | `<button type="button">` | `btn secondary` | Secondary | Posts `{id}/clone` with `mode=all` |
| 202 | Row expander (single) | Duplicate settings only | `<button type="button">` | `btn secondary` | Secondary | Posts `{id}/clone` with `mode=config` |
| 203 | Row expander (single) | Purge and archive | `<button type="submit">` | `btn alert` | Outline-amber | Posts `bulk-archive` with the ticked purge options (Responses / Rosters / Audit log); inert when the row's lifecycle state cannot be archived |
| 204 | Row expander (bulk) | Cancel | `<button type="button">` | `btn secondary` | Secondary | Unticks the expander's anchor row, re-anchoring it to the previous selection (or swapping to the single-session expander once one row remains) |
| 205 | Row expander (bulk) | Unselect others | `<button type="button">` | `btn secondary` | Secondary | Unticks every selected row but the anchor |
| 206 | Row expander (bulk) | Unselect all | `<button type="button">` | `btn secondary` | Secondary | Clears the selection |
| 207 | Row expander (bulk) | All tags to all | `<button type="submit">` | `btn secondary` | Secondary | Posts `bulk-tags` with `op=add`: adds the Tags box's tags to every selected session |
| 208 | Row expander (bulk) | Remove from all | `<button type="submit">` | `btn secondary` | Secondary | Posts `bulk-tags` with `op=remove`. The Tags box is prefilled with the union of the selection's tags |
| 209 | Row expander (bulk) | Purge and archive all | `<button type="submit">` | `btn alert` | Outline-amber | Posts `bulk-archive`; non-archivable rows are skipped server-side, and the button is inert only when none of the selection can be archived |

---

## Section 2a — Archived sessions (`/operator/sessions/archived`)

Source: `app/web/templates/operator/sessions_archived.html`.

Its whole body is inside `{% if sessions %}`, so on an
empty archive none of these render at all — unlike the Lobby, which
keeps its card and inerts the controls because that card also holds the
ways out of an empty lobby.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 181 | Filter | Clear | `<button type="button">` | `btn secondary` | Secondary | Empties the filter box. Mirrors #194a; no inert variant, since the card is absent when there is nothing to filter |
| 182 | Row expander (bulk) | Unselect all | `<button type="button">` | `btn secondary` | Secondary | Clears the row selection |
| 183 | Row expander (bulk) | Unarchive | `<button type="submit">` | `btn` | Primary | Posts `/operator/sessions/bulk-unarchive`; the page's one forward action, hence Primary |
| 184 | Row expander (bulk) | Download | `<button type="button">` | `btn secondary` | Secondary | **Ships `disabled` unconditionally** — a placeholder for an export that does not exist. A permanently inert control with no explanation beside it |
| 185 | Row expander (bulk) | Delete | `<button type="submit">` | `btn destructive` | Destructive | Posts `/operator/sessions/bulk-delete-archived`; gated behind the "Yes, delete" checkbox, same shape as #195 |

---

## Section 2b — Rehydrate (`/operator/sessions/rehydrate`)

Source: `app/web/templates/operator/session_rehydrate.html`. The page
404s unless `rehydrate_enabled` is on (`spec/rehydrate.md`).

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 252 | Upload, validate, rehydrate | Validate | `<button type="submit">` | `btn secondary` | Secondary | Submits `#rehydrate-validate-form` (the file upload) via `form=` to `rehydrate/validate` |
| 253 | Upload, validate, rehydrate | Rehydrate (validated) | `<button type="submit">` | `btn` | Primary | Only when the last Validate run passed; submits the stash token in `#rehydrate-commit-form` to `rehydrate/commit` |
| 253a | Rehydrate — renew banner | Renew sign-in and rehydrate; Dismiss | `<button type="button">`; `<a>` | `btn`; `btn secondary` | Primary; Secondary | As #35b and #35c, when an expired token stopped a rehydrate; the stash goes with it, and Dismiss is a link back to the page. |
| 254 | Upload, validate, rehydrate | Rehydrate (not validated) | `<button type="button">` | `btn disabled` | Primary (Disabled) | Before a Validate run, or after one that failed |
| 255 | Rehydrate finished — with responses dropped | Download dropped responses | `<a>` | `btn secondary` | Secondary | Only on a commit that dropped responses; GETs `rehydrate/dropped.csv` with the outcome token |
| 256 | Rehydrate finished — with responses dropped | Go to {session name} | `<a>` | `btn` | Primary | Links to the new session's Home |

---

## Section 3 — New session (`/operator/sessions/new`)

Source: `app/web/templates/operator/session_new.html`.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 14 | Session details form | Create session | `<button type="submit">` | `btn` | Primary | Posts to `POST /operator/sessions` |
| 15 | Session details form | Cancel | `<a>` | `btn secondary` | Secondary | Returns to the sessions lobby |
| 186 | Owners card | Add owner | `<button type="button">` | `btn secondary` | Secondary | Stages a row via `_owners_stager_js`; the card has no save of its own — **Create session** (#14) submits the staged set. Ships `hidden`, un-hidden by the stager script (`spec/session_owners.md` §3) |
| 187 | Owners card | Remove (per staged row) | `<button type="button">` | `chrome-link` | **Not `.btn`, kept deliberately** — reuses the `chrome-link` class for an in-card control; no canonical role above covers a per-row remove, and the Owners cards' Removes (#187, #190) stay `chrome-link` rather than take one. The class has a base rule outside the chrome (`body.ui-v2 .chrome-link`: no background, border or padding, the link colour, a muted disabled state), so the button draws as a link. Removes a staged row client-side; nothing is written until **Create session**. Not present on the creator's fixed row |

---

## Section 4 — Edit session — no page, no buttons

**There is no Edit session page.**
`GET /operator/sessions/{id}/edit` is a **308 permanent redirect** to
`/operator/sessions/{id}?editing=1`
(`app/web/routes_operator/_session_home.py`), keeping the
`require_session_operator` gate so a stale bookmark from a non-owner is
refused rather than bounced. **No buttons render on this path.**

The affordances a reader may be looking for here are on Session Home:
Save / Cancel / Lock in the Session details card footer (§5b), and
Delete Data / Delete session in the Danger Zone (§5e).

---

## Section 5 — Session Home (`/operator/sessions/{id}`)

Source: `app/web/templates/operator/session_detail.html` plus the
included partials `partials/next_action_card.html`,
`partials/_quick_setup_card.html`, `partials/_linked_app_card.html`,
`partials/session_top_nav.html` and
`partials/session_setup_status_row.html`.

### 5a — Workflow card

Source: `partials/next_action_card.html`. **The state cascade must not
be duplicated here** — `spec/workflow_card.md` §"Workflow stepper — single-row
button layout" owns which button appears in which of the card's states,
and a second copy of that table is exactly the drift this document
exists to prevent. What belongs here is the **vocabulary**: which role
each button site carries, and that no site carries an inline style.

| # | Label | Element | CSS class | Canonical |
|---|---|---|---|---|
| 144 | Prepare session | `<button type="submit">` | `btn` / `btn secondary` | Primary / Secondary — rendered in both, per state |
| 146 | Send invites | `<button type="submit">` | `btn` | Primary |
| 147 | Activate session | `<a>` or `<button type="submit">` | `btn` | Primary — anchor to `/validate?activate=1` when warnings need acknowledging, otherwise a direct POST |
| 148 | Send reminders | `<button type="submit">` | `btn` | Primary |
| 149 | Revert to draft | `<button type="submit">` | `btn secondary` | Secondary — two sites, per state |
| 149a | Also reopen the N reviewers closed early | `<input type="checkbox" name="reopen_closed_early">` | — | — (a checkbox, not a `.btn`). On every revert form: Workflow card, Instruments, roster lock card. Unticked by default; rendered only while at least one reviewer is closed early. Ticked, the revert clears every `closed_early_at` (`spec/lifecycle.md` §2.5) |
| 150 | Close session | `<button type="submit">` | `btn secondary` | Secondary |
| 284 | Close again | `<button type="submit">` | `btn secondary` | Secondary — label `Close<br>again` on two lines; Draft only, when the session has run and its end has passed or there is none (`spec/workflow_card.md`). Asks first with a browser confirm when closing would start a release at once |
| 151 | Release responses | `<button type="submit">` | `btn secondary` | Secondary |
| 152 | Stop releasing responses | `<button type="submit">` | `btn secondary` | Secondary |
| 153 | Archive session | `<button type="submit">` | `btn alert` | **Outline-amber** — serious but recoverable, per §6 |
| 154 | Regenerate & prepare | `<button type="submit">` | `btn destructive` | **Destructive** — it deletes the saved responses on the pairs it drops |
| 155 | Cancel | `<a>` | `btn secondary` | **Secondary** — the mandatory Cancel on an inline `.banner.banner-warning`, per `spec/ui_elements.md` §5a |
| 285 | Mark as done | `<button type="submit">` | `btn secondary` | Secondary — one per due line (`spec/workflow_card.md`); posts `/workflow/due-done` |

### 5b — Session Details card (`#session-config`)

Source: `session_detail.html`, the `.card#session-config` below the
Workflow card. The session's fields are edited **in place** here, gated
by `?editing=1`; there is no Edit page to hop to.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 156 | Session details footer | Save | `<button type="submit">` | `btn secondary` | Secondary | Submits `form="config-save-{id}"` to the shared `/config` POST, which returns to Home still unlocked (`?editing=1`); only Lock locks |
| 157 | Session details footer | Cancel | `<a>` | `btn secondary` | Secondary | Returns to `#session-config` unedited |
| 158 | Session details footer | Lock / Unlock | `<a>` | `btn secondary` | Secondary | Two-state toggle; adds or drops `?editing=1`. Rendered `aria-disabled` with an explanatory `title` once the session is past `validated` — the lock-card recovery path, not a hidden control |

The Owners card is its own card, above the Danger Zone, not a sub-card
of this one; its buttons, including #159, are in §5f.

### 5c — Quick Setup card

Source: `partials/_quick_setup_card.html`. Also rendered on
`session_new.html`, where the slots' inputs associate with the
create-session form via `form="create-session-form"` and the card
renders no Submit of its own — the page's **Create
session** button submits both halves.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 31 | Quick Setup footer | Submit | `<button type="submit">` | `btn secondary` | Secondary | Disabled until ≥1 file selected; posts `/quick-setup/submit-all` |
| 160 | Quick Setup slot | Dismiss | `<a>`, or `<button type="submit" formaction>` while files are held | `btn secondary` | **Secondary** | Per-slot dismiss on an inline `.banner.banner-error` — the banner convention of #155, labeled Dismiss as an upload banner (`spec/ui_elements.md` §5a). While the banner's ask holds the submit's files it submits the card's form to `/quick-setup/dismiss`, ending the hold; the lapsed-hold banner above the slots carries the link form. |
| 160a | Quick Setup — renew banner | Renew sign-in and submit; Dismiss | `<button type="button">`; `<button type="submit" formaction>` | `btn`; `btn secondary` | Primary; Secondary | As #35b and #35c, above the slots, when an expired token stopped the submit; the held files go with it. |

### 5d — Extract Data — not on this page

`session_detail.html` does **not** include the Extract Data card.
`partials/_extract_data_card.html` renders only on
`session_extract_data.html` (`/operator/sessions/{id}/extract-data`).
That page's buttons are in Section 14.5.

### 5e — Danger Zone (`#danger-zone`)

Source: `session_detail.html`, `.card.danger-zone#danger-zone` — the
bottom-right of Home's `.bottom-grid`.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 17a | Danger Zone | Delete Data | `<button type="submit">` | `btn destructive` | Destructive (outline red) | Ships `disabled aria-disabled="true"`; a confirm checkbox enables it. The checkbox is itself disabled while the session is `ready`, so the button cannot be reached |
| 17b | Danger Zone | Delete session | `<button type="submit">` | `btn destructive` | Destructive (outline red) | Same gating. Session-delete subsumes data-delete: ticking it shows the data checkbox selected but inert |

These two keep the `17a` / `17b` numbers §4 lists them under, so a
reader following either reference lands on the same pair.

### 5f — Owners card (`#owners-card`)

Source: `session_detail.html`, `.card#owners-card` — stacked above
Danger Zone in the same `.bottom-left` column. Always
shown, no display/edit swap; full contract in `spec/session_owners.md`.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 159 | Owners card | Add owner | `<button type="submit" form="owners-add-form">` | `btn secondary` | Secondary | Posts the picker's address to `owners/add` and saves at once. Sits alone in the card's action row, outside its form. Live on load: the card has no Lock / Unlock. |
| 190 | Owners card | Remove (per row) | `<button type="submit">` | `chrome-link` | **Not `.btn`** — see #187's note | Its own form per row, posting to `owners/{user_id}/remove`; saves at once. `disabled` when one owner remains. Every other row's form asks first (`confirm()` on submit): your own that you will lose access; another owner's naming them, its text in a `data-confirm` attribute |

Rows 188, 189 and 191 — the card's staged **Save**, **Cancel** and a
`<noscript>` Remove fallback — are retired with the staging; the
numbers are not reused.

### 5g — Linked application card (`#linked-app-card`)

Source: `partials/_linked_app_card.html`. Renders only on a linked
session (`spec/linked_sessions.md`).

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 286 | Linked application | Unlink | `<button type="submit">` | `btn alert` | Outline-amber | Posts `/unlink`, behind a browser `confirm` |

---

## Section 6 — Reviewers Setup (`/operator/sessions/{id}/reviewers`)

Source: `app/web/templates/operator/session_reviewers.html`.

> **Lifecycle. This note governs §§6, 7, 8 and 8.5** — every roster
> Setup page — and is stated here once rather than four times.
>
> The selection-driven controls, the Upload button and the Danger Zone
> button render only while the session is `is_editable`
> (`draft` / `validated`); outside those states they must be
> **absent**, not disabled. That is achieved by suppressing the whole
> Unlock panel the cards live in, which is the same rule reaching them through one gate
> instead of three. The enable/disable rules in the Notes column
> describe behavior *within* an editable session. `Clear` and `Search`
> render in every state.
>
> **Observers is the exception, for the whole page.** Every one of its
> mutating routes takes `_require_not_archived`, so its row actions, its
> import and its `delete-all` are live through `ready` and `expired` and
> its Unlock panel is suppressed only on `archived`. See
> `spec/lifecycle.md` §5 for why an observer's roster is allowed the
> wider predicate.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 105 | Reviewer tag labels | Cancel | `<button type="button">` | `btn secondary` | Secondary | Inline JS reverts the three tag inputs to their initial snapshot and re-disables the pair. Suppressed whenever the session is not `is_editable`. **In the Unlock panel**, the editor's only home. |
| 106 | Reviewer tag labels | Save labels | `<button type="submit">` | `btn secondary` | Secondary | Posts `/reviewers/field-labels`. Starts `disabled`; inline JS flips both Save + Cancel on when the form is dirty. Suppressed whenever the session is not `is_editable` — which is why the whole panel is suppressed rather than disabled, since a locked page must carry no `Save labels` anywhere. **In the Unlock panel**; its redirect carries `?unlocked=1` so the save does not close the panel it was made from. |
| 269 | What reviewers see of their own entry | Cancel | `<button type="button">` | `btn secondary` | Secondary | Inline JS restores the chips to their loaded state and re-disables the pair. Starts `disabled`. **In the Unlock panel's left column**, above Upload Reviewers; suppressed with the panel whenever the session is not `is_editable`. |
| 270 | What reviewers see of their own entry | Save | `<button type="submit">` | `btn secondary` | Secondary | Posts `/reviewers/self-fields`. Starts `disabled`; inline JS enables the pair once a chip differs from its loaded state. The redirect carries `?unlocked=1` so the panel stays open. The route answers 409 when the session is not `is_editable`. |
| 34 | Lock card (when Activated or Closed) | Revert to draft | `<button type="submit">` | `btn alert` | Outline-amber | Inside `.card.lock` |
| 35 | Upload Reviewers | Upload | `<button type="submit">` | `btn secondary` | Secondary | Posts `/reviewers/import`. **In the roster card's Unlock panel**. On a roster with rows it ships `disabled` and opens on any one of the replace, append or merge ticks (`spec/setup_pages.md` § *The Upload card's modes*). |
| 35a | Upload Reviewers | Recheck N unmatched | `<button type="submit" form="directory-recheck-form">` | `btn secondary` | Secondary | Left of Upload, only while an active reviewer row has an address and no directory account (`views.unmatched_count`). Posts `/directory-recheck` in its own form, counting down first (`spec/setup_pages.md`, "Recheck"). While the count runs it reads "Stop and save": a click sends no more lookups and posts the recheck with `stop=true`, saving what was found. |
| 35b | Upload Reviewers — renew banner | Renew sign-in and upload / recheck | `<button type="button">` | `btn` | Primary | In `partials/_directory_renew.html`, when an expired token stopped an upload or a recheck: renews the Graph token (`cordwareRenewGraph()`) and submits the form again. |
| 35c | Upload Reviewers — renew banner | Dismiss | `<button type="submit" formaction>` | `btn secondary` | Secondary | Ends the ask; for an upload, submits the card's form to the dismiss route, ending the hold. |
| 36 | Row expander | Edit | `<button type="button">` | `btn secondary` | Secondary | Selection-driven — enabled on exactly one checked row; JS navigates to `?edit_id=` with `#reviewer-row-<id>`, so the page lands on the row rather than the top. Rendered into the expander row injected beneath the selection. |
| 123 | Row expander | Inactivate | `<button type="submit">` | `btn secondary` | Secondary | `formaction` `/reviewers/bulk-inactivate`; enabled on ≥1 selection **and** `can_edit`. Rendered **by status, not arity** — `statusActions()` emits `Inactivate` only when the selection holds an active row and `Activate` only when it holds an inactive one, so a single-status selection gets one button rather than two of which one would no-op. The same on all four roster pages (Observers: #168). |
| 124 | Row expander | Activate | `<button type="submit">` | `btn secondary` | Secondary | `formaction` `/reviewers/bulk-reactivate`; enabled on ≥1 selection **and** `can_edit`. Rendered **by status, not arity**, as #123. |
| 125 | Table toolbar | Add new | `<a>` | `btn secondary` | Secondary | Links to `?add=1`; renders disabled while a row is being edited / added. Labeled `Add new`, not `Add`: `Delete` lives in the row expander, so nothing shares this toolbar row with it. All four roster toolbars read `Add new` (rows 132, 139, 165); Observers' row is `Clear` / `Add new` / `Search`. |
| 161 | Row expander | Delete | `<button type="submit">` | `btn destructive` | Destructive | Deletes the checkbox-selected rows via `/reviewers/bulk-delete`. Sits in the row expander with the selection it acts on; nothing sits between `Add new` and `Search` in the toolbar. Two-stage gate: a selection enables the `Yes, delete these` checkbox beside it, which enables this button through the confirm-checkbox-gates-button standard below (`data-delete-btn="reviewers-bulk-delete"`). Posts the bulk form via `form=` + `formaction`, like Inactivate / Activate. The server re-checks both gates: `confirm` must be `"true"`, and where the selected rows carry saved responses so must `acknowledge_response_loss`. |
| 126 | Table toolbar | Search | `<button type="submit">` | `btn secondary` | Secondary | Submits the search + status filter GET. Sits last in the `filter-actions` row. The selection-driven buttons are not beside it — they are in the row expander, with the selected count. |
| 127 | Table toolbar | Clear | `<a>` | `btn secondary` | Secondary | Resets the filter; rendered only when a filter is active. |
| 128 | Row expander bar (Edit/Add) | Save | `<button type="submit">` | `btn secondary` | Secondary | Submits the `/{id}/update` or `/create` form. **Not "below the divider"**: there is no divider on Reviewers and no editor card — the pair renders in an expander bar directly beneath the edited row, styled as that row's own expander. **Secondary on all four roster pages**; whether the pair *should* be Primary is a question for the page that next revisits it. |
| 129 | Row expander bar (Edit/Add) | Cancel | `<a>` | `btn secondary` | Secondary | Returns to the plain list, carrying the pager anchor so Cancel lands where Save would. |
| 37 | Danger Zone | Delete all reviewers | `<button type="submit">` | `btn destructive` | Destructive | Posts `/reviewers/delete-all`. **In the roster card's Unlock panel**. Rendered only when the roster has rows — not because the route refuses an empty one (it answers 303 and writes "Deleted all 0 reviewers") but because `_delete_all` invalidates a `validated` session before it counts, so an ungated one demotes to `draft` while deleting nothing. |
| 231 | Roster card | Unlock / Lock | `<button type="button">` | `btn secondary` | Secondary | Toggles the Unlock panel; renders only while the session is `is_editable` and no row is being edited or added. **One element, two homes**, as Observers' #178: the card's last child when collapsed, the right column's last child when open. The label names the state it moves *to*. Each home carries a `<noscript>` twin (`?unlocked=1#roster-card` and back) |

---

## Section 7 — Reviewees Setup (`/operator/sessions/{id}/reviewees`)

Source: `app/web/templates/operator/session_reviewees.html`.
The lifecycle note above §6 governs this section. The page takes the
shared roster shape — toolbar, row expander, Unlock panel
(`spec/setup_pages.md` § *The roster card and the Unlock panel*).

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 107 | Reviewee tag labels | Cancel | `<button type="button">` | `btn secondary` | Secondary | Inline JS reverts the three tag inputs to their initial snapshot and re-disables the pair. Suppressed whenever the session is not `is_editable`. |
| 108 | Reviewee tag labels | Save labels | `<button type="submit">` | `btn secondary` | Secondary | Posts `/reviewees/field-labels`. Starts `disabled`; dirty-check via inline JS. Suppressed whenever the session is not `is_editable`. |
| 271 | What reviewees see of their own entry | Cancel | `<button type="button">` | `btn secondary` | Secondary | As #269. **In the Unlock panel's left column**, above Upload Reviewees; suppressed with the panel whenever the session is not `is_editable`. |
| 272 | What reviewees see of their own entry | Save | `<button type="submit">` | `btn secondary` | Secondary | As #270, posting `/reviewees/self-fields`. |
| 38 | Lock card (when Activated or Closed) | Revert to draft | `<button type="submit">` | `btn alert` | Outline-amber | |
| 39 | Upload Reviewees | Upload | `<button type="submit">` | `btn secondary` | Secondary | Posts `/reviewees/import`. In the **Unlock panel's left column**; nothing sits below the preview table. Ships `disabled` behind the `replace-roster` key whenever the roster has rows; it opens on any one of the replace, append or merge ticks. |
| 39a | Upload Reviewees | Recheck N unmatched | `<button type="submit" form="directory-recheck-form">` | `btn secondary` | Secondary | Left of Upload, only while an active reviewee row has an address and no directory account (`views.unmatched_count`). Posts `/directory-recheck` in its own form, counting down first (`spec/setup_pages.md`, "Recheck"). While the count runs it reads "Stop and save": a click sends no more lookups and posts the recheck with `stop=true`, saving what was found. |
| 39b | Upload Reviewees — renew banner | Renew sign-in and upload / recheck | `<button type="button">` | `btn` | Primary | In `partials/_directory_renew.html`, when an expired token stopped an upload or a recheck: renews the Graph token (`cordwareRenewGraph()`) and submits the form again. |
| 39c | Upload Reviewees — renew banner | Dismiss | `<button type="submit" formaction>` | `btn secondary` | Secondary | Ends the ask; for an upload, submits the card's form to the dismiss route, ending the hold. |
| 40 | Row expander | Edit | `<button type="button">` | `btn secondary` | Secondary | Selection-driven — enabled on exactly one checked row; JS navigates to `?edit_id=`. |
| 130 | Row expander | Inactivate | `<button type="submit">` | `btn secondary` | Secondary | `formaction` `/reviewees/bulk-inactivate`; enabled on ≥1 selection **and** `can_edit`. Rendered **by status, not arity**, as #123. |
| 131 | Row expander | Activate | `<button type="submit">` | `btn secondary` | Secondary | `formaction` `/reviewees/bulk-reactivate`; enabled on ≥1 selection **and** `can_edit`. Rendered **by status, not arity**, as #123. |
| 132 | Table toolbar | Add new | `<a>` | `btn secondary` | Secondary | Links to `?add=1`; renders disabled while a row is being edited / added. Labeled `Add new` — see #125. |
| 162 | Row expander | Delete | `<button type="submit">` | `btn destructive` | Destructive | Deletes the checkbox-selected rows via `/reviewees/bulk-delete`. Sits in the row expander with the selection it acts on; nothing sits between `Add new` and `Search` in the toolbar. Two-stage gate: a selection enables the `Yes, delete these` checkbox beside it, which enables this button through the confirm-checkbox-gates-button standard below (`data-delete-btn="reviewees-bulk-delete"`). Posts the bulk form via `form=` + `formaction`, like Inactivate / Activate. The server re-checks both gates: `confirm` must be `"true"`, and where the selected rows carry saved responses so must `acknowledge_response_loss`. |
| 133 | Table toolbar | Search | `<button type="submit">` | `btn secondary` | Secondary | Submits the search + status filter GET. Sits last in the `filter-actions` row. The selection-driven buttons are not beside it — they are in the row expander, with the selected count. |
| 134 | Table toolbar | Clear | `<a>` | `btn secondary` | Secondary | Resets the filter; rendered only when a filter is active. |
| 135 | Row expander bar (Edit/Add) | Save | `<button type="submit">` | `btn secondary` | Secondary | Submits the `/{id}/update` or `/create` form; shown below the divider in Edit/Add mode. Secondary, as #128. |
| 136 | Row expander bar (Edit/Add) | Cancel | `<a>` | `btn secondary` | Secondary | Returns to the plain list. |
| 41 | Danger Zone | Delete all reviewees | `<button type="submit">` | `btn destructive` | Destructive | Posts `/reviewees/delete-all`. In the **Unlock panel's right column**, beneath the tag-labels editor; the card renders only on a roster with rows. |
| 232 | Roster card | Unlock / Lock | `<button type="button">` | `btn secondary` | Secondary | Toggles the Unlock panel; renders only while the session is `is_editable` and no row is being edited or added. **One element, two homes**, as Observers' #178: the card's last child when collapsed, the right column's last child when open. The label names the state it moves *to*. Each home carries a `<noscript>` twin (`?unlocked=1#roster-card` and back) |

---

## Section 8 — Relationships Setup (`/operator/sessions/{id}/relationships`)

Source: `app/web/templates/operator/session_relationships.html`.
The lifecycle note above §6 governs this section. The per-pair context
table takes the shared roster shape — toolbar,
row expander, Unlock panel (`spec/setup_pages.md` § *The roster card
and the Unlock panel*).

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 109 | Pair-context labels | Cancel | `<button type="button">` | `btn secondary` | Secondary | Inline JS reverts the three pair-context inputs to their initial snapshot and re-disables the pair. Suppressed whenever the session is not `is_editable`. |
| 110 | Pair-context labels | Save labels | `<button type="submit">` | `btn secondary` | Secondary | Posts `/relationships/field-labels`. Starts `disabled`; dirty-check via inline JS. Suppressed whenever the session is not `is_editable`. |
| 42 | Lock card (when Activated or Closed) | Revert to draft | `<button type="submit">` | `btn alert` | Outline-amber | |
| 43 | Upload Relationships | Upload | `<button type="submit">` | `btn secondary` | Secondary | Posts `/relationships/import`. CSV columns: `ReviewerEmail`, `RevieweeEmail`, `PairContextTag1..3`, `Status`. In the **Unlock panel's left column**; nothing sits below the preview table. As the other roster pages, it opens on any one of the replace, append or merge ticks. A refusal for clearing group answers re-renders with the tick — see the note below the table. |
| 44 | Row expander | Edit | `<button type="button">` | `btn secondary` | Secondary | Selection-driven — enabled on exactly one checked row; JS navigates to `?edit_id=`. |
| 137 | Row expander | Inactivate | `<button type="submit">` | `btn secondary` | Secondary | `formaction` `/relationships/bulk-inactivate`; enabled on ≥1 selection **and** `can_edit`. Rendered **by status, not arity**, as #123. A refusal for clearing group answers re-renders with the tick — see the note below the table. |
| 138 | Row expander | Activate | `<button type="submit">` | `btn secondary` | Secondary | `formaction` `/relationships/bulk-reactivate`; enabled on ≥1 selection **and** `can_edit`. Rendered **by status, not arity**, as #123. A refusal for clearing group answers re-renders with the tick — see the note below the table. |
| 139 | Table toolbar | Add new | `<a>` | `btn secondary` | Secondary | Links to `?add=1`; disabled while editing / when either roster is empty. Labeled `Add new` — see #125. |
| 163 | Row expander | Delete | `<button type="submit">` | `btn destructive` | Destructive | Deletes the checkbox-selected rows via `/relationships/bulk-delete`. Sits in the row expander with the selection it acts on; nothing sits between `Add new` and `Search` in the toolbar. Two-stage gate: a selection enables the `Yes, delete these` checkbox beside it, which enables this button through the confirm-checkbox-gates-button standard below (`data-delete-btn="relationships-bulk-delete"`). Posts the bulk form via `form=` + `formaction`, like Inactivate / Activate. The server re-checks both gates: `confirm` must be `"true"`, and where the selected rows carry saved responses so must `acknowledge_response_loss`. A relationship carries none, so the second never applies; a pair the delete moves into a pair-context group that already had members clears that group, which asks through the group-clear tick instead (note below the table). |
| 140 | Table toolbar | Search | `<button type="submit">` | `btn secondary` | Secondary | Submits the Status + search GET; there is no "Search by" side-picker. Sits last in the `filter-actions` row. The selection-driven buttons are not beside it — they are in the row expander, with the selected count. |
| 141 | Table toolbar | Clear | `<a>` | `btn secondary` | Secondary | Resets the filter; rendered only when a filter is active. |
| 142 | Row expander bar (Edit/Add) | Save | `<button type="submit">` | `btn secondary` | Secondary | Submits the `/{id}/update` or `/create` form; reviewer / reviewee chosen via name-or-email `<datalist>` pickers. Secondary, as #128. A refusal for clearing group answers re-renders with the tick — see the note below the table. |
| 143 | Row expander bar (Edit/Add) | Cancel | `<a>` | `btn secondary` | Secondary | Returns to the plain list. |
| 45 | Danger Zone | Delete all relationships | `<button type="submit">` | `btn destructive` | Destructive | Posts `/relationships/delete-all`. In the **Unlock panel's right column**, beneath the pair-context labels editor; the card renders only on a roster with rows. A refusal for clearing group answers re-renders with the tick — see the note below the table. |
| 233 | Roster card | Unlock / Lock | `<button type="button">` | `btn secondary` | Secondary | Toggles the Unlock panel; renders only while the session is `is_editable` and no row is being edited or added. **One element, two homes**, as Observers' #178: the card's last child when collapsed, the right column's last child when open. The label names the state it moves *to*. Each home carries a `<noscript>` twin (`?unlocked=1#roster-card` and back) |

**The group-clear tick.** A relationship change that would clear group
answers (`spec/lifecycle.md` §3.2) is refused with a 400 re-render, and
the control that was used offers `Yes, clear them`
(`acknowledge_response_loss`, valued at the count shown) beside the line
"This change clears N saved responses on groups whose members it changes."
It is a checkbox on an existing row, not a new button role. It sits on
`relationship-edit-form` (#142) and on `relationships-bulk-form` in the
row expander for #137, #138 and #163, beside the line. On the Upload
card (#43) and in the Danger Zone (#45) the line is a red banner and the
tick sits inside it, under the line; `confirm_replace` and the Danger
Zone's `confirm` tick stay where they are. Both banners carry a
Secondary Dismiss: the Upload card's submits its form to
`/relationships/import/dismiss` while the file is held, else links back
to the card, as the Danger Zone's does. Every Setup page's
upload-problems banner Dismiss takes the same two forms, ending the hold
at `/{roster}/import/dismiss` (`spec/setup_pages.md` § *The Upload
card's replace*). It is absent until a
Save is refused. `spec/setup_pages.md` § *Saves that clear group answers*
has the surfaces.

---

## Section 8.5 — Observers Setup (`/operator/sessions/{id}/observers`)

Source: `app/web/templates/operator/session_observers.html`.

Numbered 8.5 so the three other roster sections keep their numbers and
the cross-references to them stay true.

> **Lifecycle.** This page does **not** read `is_editable`. Every
> mutating route takes `_require_not_archived`, so **every mutating
> control below** — rows 165, 167–174, 176–180 and 273–274 — renders through `ready` and
> `expired` and is absent only on `archived`. That is the exception the
> gate note above §6 describes; `spec/lifecycle.md` §5 carries the
> reason.
>
> **Rows 164 and 166 are outside that rule**, as the gate note also
> says: `Clear` and `Search` are read-only filter controls and render in
> every state, `archived` included — an archived roster with rows still
> renders its table card and toolbar, so it can still be searched. The
> claim here is about the surface that mutates, not the whole page.

> **Gate-hidden by default.** The page is only reachable, and its nav
> tab only rendered, when `session.observers_enabled` is true.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 164 | Table toolbar | Clear | `<a>` | `btn secondary` | Secondary | Renders only when a search or status filter is active; links back to the bare list with the pager fragment. |
| 165 | Table toolbar | Add new | `<a>` | `btn secondary` | Secondary | Links to `?add=1#observers-row-editor`. Renders `disabled` while a row is being edited / added. Labeled `Add new` — see #125. |
| 166 | Table toolbar | Search | `<button type="submit">` | `btn secondary` | Secondary | Submits the search + status filter GET. Last in the row; the toolbar carries no selection-driven controls. |
| 167 | Row expander | Edit | `<button type="button">` | `btn secondary` | Secondary | Selection-driven — enabled at **any arity**, unlike the other three rosters'. One checked row: JS navigates to `?edit_id=<id>#observer-row-<id>`, the row editor (#176). Several: `?rule_id=<a>&rule_id=<b>…#observer-row-<first id>`, the rule-only editor (§ *Editing several observers' rule* in `spec/setup_pages.md`). Built into the injected expander, not server-rendered. |
| 168 | Row expander | Inactivate | `<button type="submit">` | `btn secondary` | Secondary | `formaction` `/observers/bulk-inactivate`. **Offered by status, not arity** — it renders only when the selection holds an active row, so a selection admitting neither pair shows neither button rather than two disabled ones. |
| 169 | Row expander | Activate | `<button type="submit">` | `btn secondary` | Secondary | `formaction` `/observers/bulk-reactivate`; the mirror of row 168, offered when the selection holds an inactive row. |
| 170 | Row expander | Delete | `<button type="submit">` | `btn destructive` | Destructive | Deletes the checkbox-selected rows via `/observers/bulk-delete`. Ships `disabled`: nothing syncs an injected confirm pair until its first tick, so a live-by-default Delete would be a destructive control with its gate open. Two-stage gate — a selection enables the `Yes, delete these` checkbox in the same panel, which enables this button (`data-delete-btn="observers-bulk-delete"`). |
| 171 | Edit-row bar (cohort pane) | `+` | `<button type="button">` | `btn secondary cohort-combinator-btn` | Secondary | Adds a rule cell. Sized by a class, not an inline `style` (`spec/ui_elements.md` §6's no-inline-styled-buttons rule). |
| 172 | Edit-row bar (cohort pane) | `AND` / `OR` | `<button type="button">` | `btn secondary cohort-combinator-btn` | Secondary | Toggles the combinator; the label *is* the current value, written back to a hidden input. |
| 173 | Edit-row bar (cohort pane) | operator cycle | `<button type="button">` | `btn secondary cohort-cell-btn` | Secondary | Cycles the six operators (`IS THE SAME AS` / `IS DIFFERENT FROM` / `IS` / `IS NOT` / `CONTAINS` / `DOES NOT CONTAIN`); the label is the current value. One per rule cell. |
| 174 | Edit-row bar (cohort pane) | `X` | `<button type="button">` | `btn destructive cohort-cell-btn` | Destructive | Removes a rule cell; `disabled` on the first. |
| 176 | Edit-row bar | Save | `<button type="submit">` | `btn secondary` | Secondary | The editor's one Save, covering the row **and its cohort rule**: posts `/observers/create` or `/observers/{id}/update` via `form="observer-edit-form"`, or `/observers/cohort-rule` when `Edit` opened the rule of several rows. `disabled` until the editor is savable — a non-blank email (where the row's fields are present) and no half-filled rule cell; the server refuses the same cases (400). Renders in a bracketed expander beneath the row being edited, not in a card — the same shape as Reviewers' (#128). |
| 177 | Edit-row bar | Cancel | `<a>` | `btn secondary` | Secondary | Returns to the bare list with the pager fragment, abandoning the edit. Exempt from the editor's `beforeunload` guard, as #176 is. |
| 178 | Roster card | Unlock / Lock | `<button type="button">` | `btn secondary` | Secondary | Toggles the Unlock panel. **One element, two homes** — the card's last child when collapsed, the right column's last child when open, under its last card (on an empty roster, the own-entry card). The label names the state it moves *to*. Each home carries a `<noscript>` twin (`?unlocked=1#roster-card` and back), the panel being unreachable without JS otherwise. |
| 179 | Unlock panel — Upload Observers | Upload | `<button type="submit">` | `btn secondary` | Secondary | Posts `/observers/import`. On a roster with rows it ships `disabled` behind the `replace-observers` key, opening on any one of the replace, append or merge ticks; on an empty roster it renders enabled, that being the initial bulk create. **Left** column, as on the other three roster pages — see `spec/setup_pages.md` § *The roster card and the Unlock panel*. |
| 179a | Upload Observers | Recheck N unmatched | `<button type="submit" form="directory-recheck-form">` | `btn secondary` | Secondary | Left of Upload, only while an active observer row has an address and no directory account (`views.unmatched_count`). Posts `/directory-recheck` in its own form, counting down first (`spec/setup_pages.md`, "Recheck"). While the count runs it reads "Stop and save": a click sends no more lookups and posts the recheck with `stop=true`, saving what was found. |
| 179b | Upload Observers — renew banner | Renew sign-in and upload / recheck | `<button type="button">` | `btn` | Primary | In `partials/_directory_renew.html`, when an expired token stopped an upload or a recheck: renews the Graph token (`cordwareRenewGraph()`) and submits the form again. |
| 179c | Upload Observers — renew banner | Dismiss | `<button type="submit" formaction>` | `btn secondary` | Secondary | Ends the ask; for an upload, submits the card's form to the dismiss route, ending the hold. |
| 180 | Unlock panel — Danger Zone | Delete all observers | `<button type="submit">` | `btn destructive` | Destructive | Posts `/observers/delete-all`; `disabled` until the `delete-all` confirm is ticked, and the route 400s without it. No response-loss acknowledgement: nothing references an observer, so the loss the gate guards cannot occur. |
| 273 | What observers see of their own entry | Cancel | `<button type="button">` | `btn secondary` | Secondary | As #269. **Heads the Unlock panel's right column**, above the Danger Zone; suppressed with the panel only when the session is `archived`. |
| 274 | What observers see of their own entry | Save | `<button type="submit">` | `btn secondary` | Secondary | As #270, posting `/observers/self-fields`, except that the route answers 409 only when the session is `archived`. |

Row 175, the selection expander's cohort `Save`, is retired with that
expander's builder; the number is not reused.

## Section 9 — Instruments Setup (`/operator/sessions/{id}/instruments`)

Source: `app/web/templates/operator/instruments_index.html`.
Per-instrument buttons are listed once; the page renders one set
per instrument card.

### 9a — Page-level

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 49 | Lock card (when Activated or Closed) | Revert to draft | `<button type="submit">` | `btn alert` | Outline-amber | |
| 234 | Session status card | Expand all instruments | `<button type="button">` | `btn secondary` | Secondary | Opens every per-instrument card's `<details>` on the page |
| 235 | Session status card | Collapse all instruments | `<button type="button">` | `btn secondary` | Secondary | Closes every per-instrument card's `<details>` |
| 236 | Save-error banner (an instrument being edited) | Cancel | `<a>` | `btn secondary` | Secondary | The mandatory Cancel on the `.banner.banner-error` a rejected bulk save renders (`spec/ui_elements.md` §5a). Returns to `?editing=<id>#instrument-<id>`, so the card stays unlocked |
| 237 | Save-error banner (no instrument being edited) | Cancel | `<a>` | `btn secondary` | Secondary | The same banner's Cancel when no `editing` id is carried; returns to the bare page |
| 257 | Sort-save error banner | Cancel | `<a>` | `btn secondary` | Secondary | The Cancel on `#sort-save-error-banner`, which renders when the no-JS `/fields/save` fallback rejects a sort spec. Returns to `?editing=<id>#instrument-<id>` for the instrument named by `sort_save_error_instrument_id` |

### 9b — Per-instrument card (one set per instrument)

| # | Card / sub-section | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 52 | Bottom action row (unlocked) | Save | `<button type="submit" form="dfsave-{iid}">` | `btn secondary` | Secondary | Bulk-save covers Band 1 form fields + Band 3 row state. Starts `disabled`; activates on first dirty event. Preserves `?editing=<id>` on redirect. |
| 53 | Bottom action row (unlocked) | Cancel | `<button type="button">` | `btn secondary` | Secondary | Confirms then reloads to discard unsaved client-side state. Mirrors Save's dirty-aware enabled state. |
| 54 | Bottom action row | Replicate | `<button type="submit">` | `btn secondary` | Secondary | Posts `/instruments/{iid}/replicate` — clones the card immediately after it; disabled only when the session is not editable |
| 55 | Bottom action row | Delete | `<button type="submit">` | `btn destructive` | Destructive | Ships `disabled`; a paired confirm checkbox flush-right below the row (`data-delete-confirm` / `data-delete-btn`) gates it. Disabled outright when it is the only instrument or the session is not editable. |
| 56 | Bottom action row | +Instrument | `<button type="submit">` | `btn secondary` | Secondary | Posts `/instruments/add-new-model` with `after={iid}`. **The sole "create new instrument" affordance on the row** — every new instrument is a new-model one, so there is no separate `Add instrument` / `Add group instrument` pair. |
| 56b | Bottom action row | +Page break | `<button type="submit">` | `btn secondary` | Secondary | Posts `/instruments/{iid}/page-break/create` (sets `starts_new_page=true` on the successor). Same Secondary role as +Instrument. Disabled on the last instrument, when the successor already carries a break, or past the editable window. |
| 57 | Bottom action row | Lock / Unlock | `<a>` | `btn secondary` | Secondary | The gating toggle, both anchors always rendered and swapped in-page by the client lock layer; their `?editing=<id>` hrefs are the no-JS fallback. An in-page Lock strips `?editing` from the URL. Clicking Lock with a dirty Save prompts `confirm()`. Marked disabled (`.disabled`, `aria-disabled`) only when the session is not editable. |
| 238 | Card header (unlocked) | Lock | `<a>` | `btn secondary` | Secondary | Header mirror of #57's Lock, sharing its `data-instrument-lock-toggle` so the dirty-state `confirm()` fires from either; there so the operator need not scroll past Bands 1–3 to change mode. Marked disabled (`.disabled`, `aria-disabled`) when the session is not editable |
| 239 | Card header (unlocked) | Save | `<button type="submit" form="dfsave-{iid}">` | `btn secondary` | Secondary | Header mirror of #52; starts `disabled` and is enabled in lockstep with it by the dirty tracker |
| 240 | Card header (unlocked) | Cancel | `<button type="button">` | `btn secondary` | Secondary | Header mirror of #53; starts `disabled`, enabled with Save |
| 241 | Card header (locked) | Unlock | `<a>` | `btn secondary` | Secondary | Header mirror of #57's Unlock; its `?editing=<id>` href is the no-JS fallback. Marked disabled when the session is not editable |
| 242 | Page-break card (before an instrument that starts a page) | × | `<button type="submit">` | `page-break-card-delete` | **Not `.btn`** — the page-break card's own control, outside §6 | Posts `/instruments/{iid}/page-break/delete`; `aria-label="Remove page break"`. `disabled`, with a title naming the unlock, while the page cannot be edited. Not rendered before the first instrument |
| 243 | Band 2, beside the preview heading (unlocked) | ↻ Refresh sample | `<button type="button">` | `btn secondary cohort-combinator-btn` | Secondary | Picks a new preview sample reviewee from the current Link 1 and Link 2 rules. `disabled` until every Band 1 link is set, because running on a Not-set link uses an empty filter |

### 9c — Row controls — Band 3's display-field and response-field tables

**There is no Response Type Definitions card**, and no
`response_type_definitions` table behind one. Per-field type, bounds
and list options live inline on `InstrumentResponseField`'s
`_inline_*` columns and are edited directly in the response-field row
(Type select, Min / Max / Step inputs, List options text, R / ≡ / X
buttons) — see `spec/instruments.md` "Response fields". There is no ✓
button: a row commits to the preview by itself once its live name and
shape are valid.

Each row carries its field's on/off chip around a hidden Active checkbox
— a response field's labeled with its name (`spec/instruments.md`
"Response fields" and "Display-field table");
both carry ▲ ▼ move buttons, `btn secondary`, except Name and Email. The
bindings differ: a response-field chip's box is the field's
`InstrumentResponseField.visible`; a display-field chip's puts its key in
the instrument's `selected_display_keys`. The response-field row's ▲ ▼
are full-size, like its other row buttons; the display-field row's are
the short size, `btn secondary btn-short` — see `spec/instruments.md` "Display-field table".

The response-field row's **R** (required), **≡** (help-text card) and
**⑂** (branch) take §6's **Toggle** role: each renders `btn` (Primary's
fill) when on and `btn secondary` when off, with `aria-pressed`
carrying the state.

| # | Card / sub-section | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 223 | Response-field row | R | `<button type="button">` | `btn` (on) / `btn secondary` (off) | **Toggle** | Toggles the field's `required`; disabled ("Enter a field name first.") while the row has no field name, and while a Require branch governs the field |
| 224 | Response-field row | ≡ | `<button type="button">` | `btn` (on) / `btn secondary` (off) | **Toggle** | Toggles the field's help-text card on the reviewer surface (`help_text_visible`); disabled ("Enter a field name first.") while the row has no field name |
| 230 | Response-field row | ⑂ | `<button type="button">` | `btn rf-glyph` (on) / `btn secondary rf-glyph` (off) | **Toggle** | Adds a branch below the field. On (`aria-pressed="true"`) once the field has a branch, and disabled then; also disabled while the row has no field name, for a String field, and inside a branch whose responses lock it (`branch_locked`). Absent on level-2 rows, which cannot branch again |
| 244 | Response-field row | + | `<button type="button">` | `btn secondary rf-glyph` | Secondary | Adds a response field below this one — inside a branch, a field to that branch. The branch's condition row carries one too, which adds a field at the top of the branch and is `disabled` while the branch's responses lock it |
| 245 | Response-field row | ↰ | `<button type="button">` | `btn secondary rf-glyph` | Secondary | On a row outside any branch, joins the unit above: the deepest branch that ends directly above it, at that branch's level, or, under a named plain Integer, Decimal or List field, a new branch on that field with this row as its only field (no new field row, unlike ⑂). `disabled` on the first row, on a field with a branch, on a field with saved responses, on an unnamed field, in a locked branch, and when the plain field above is a String or unnamed. A level-1 row carries a second ↰, before its ↳, that does the same inside its own branch: joins the branch of the field directly above at level 2, or starts one on that field if it is a named plain Integer, Decimal or List field; `disabled` on a field with a branch, on an unnamed field, in a locked branch, on the branch's first field, and when the plain field above is a String or unnamed |
| 246 | Response-field row (inside a branch) | ↳ | `<button type="button">` | `btn secondary rf-glyph` | Secondary | The same control as #245's join on a row a branch governs: moves the field out of its branch, or, on the branch's only field, detaches it and ends the branch. `disabled` on a field with a branch and in a branch whose responses lock it |
| 265 | Display-field row | ▲ / ▼ | `<button type="button">` | `btn secondary btn-short` | Secondary | Moves the row up or down. Absent on a locked field; ▲ is `disabled` on the first row and below a locked one, ▼ on the last row |
| 266 | Response-field row | ▲ / ▼ | `<button type="button">` | `btn secondary` | Secondary | Moves the field up or down — inside a branch, within that branch. `disabled` at either end of its run |
| 267 | Response-field row | X | `<button type="button">` | `btn destructive` | Destructive | Removes the row client-side; the bulk Save (#52) writes it. `disabled` on a field with saved responses, a field with a branch, and a field in a branch whose responses lock it; a card's last row is never removed. A branch's condition row has no X — the branch goes with its last field |

---

## Section 10 — Email Template (`/operator/sessions/{id}/setup-invite`)

Source: `app/web/templates/operator/session_setupinvite.html`.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 63 | Template selector (top-of-body) | Invitation / Reminder / Responses received (active) | `<span aria-current="page">` | `nav-tab active` | **Nav (page-internal)** — current view | Reuses the chrome's `.nav-tab` styling for visual consistency |
| 64 | Template selector (top-of-body) | Invitation / Reminder / Responses received (inactive) | `<a>` | `nav-tab` | **Nav (page-internal)** — sibling views | One per template |
| 65 | Email composer (per-field reset) | Reset {{ row.field }} to default | `<button type="submit">` | `btn-reset` | Inline text-button (`.btn-reset`) | Canonical link-styled inline button — reverts a single field without exiting the editor |
| 66 | Email composer actions (bottom-left) | Cancel | `<a>` | `btn secondary` | Secondary | Returns to Session Home |
| 67 | Email composer actions (bottom-left) | Save | `<button type="submit">` | `btn secondary` | Secondary | Disabled until a composer field is touched; posts `/setup-invite` |
| 287 | Email composer actions (bottom-left) | Send a test to me | `<button type="submit" formaction>` | `btn secondary` | Secondary | Posts the composer form, as edited and unsaved, to `/setup-invite/send-test` (`spec/email_template_editor.md`) |

---

## Section 11 — Validate (`/operator/sessions/{id}/validate`)

Source: `app/web/templates/operator/session_validate.html`.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 68 | Activate banner (warnings present) | Cancel | `<a>` | `btn secondary` | Secondary | Returns to validate page without `?activate=1` |
| 69 | Activate banner (warnings present) | Acknowledge and activate | `<button type="submit">` | `btn alert` | Outline-amber | Posts `/activate` with `acknowledge_warnings=true` |
| 70 | Activate banner (errors present) | Cancel | `<a>` | `btn secondary` | Secondary | Errors block activation; this just dismisses the banner |
| 71 | Severity filter chip strip | Errors / Warnings / Info | `<label>` around a hidden checkbox | `pill tag-chip status-chip-{key}` | On/off chip with a status color (`spec/ui_elements.md` §9; not in §6) | One per severity, all on by default; a change submits the GET form. The `<noscript>` *Apply* is `btn secondary` |

---

## Section 11.5 — Assignments Operations (`/operator/sessions/{id}/assignments`)

Source: `app/web/templates/operator/session_assignments.html`.
Pair-level context lives on the Relationships Setup page (Section 8);
this page is the materialized-derivative surface where the operator
runs the rule engine to generate the `(reviewer, reviewee, instrument)`
assignment matrix.

**Generation fires from the Workflow card's stepper** (rendered by
`next_action_card.html`) — this page carries no standalone Generate or
Rule Based Assignment card, and no Self-reviews toggle card.
Per-instrument Self review and the instrument-name filter on the
Per-instrument status table are chips (`spec/ui_elements.md` §9)
rather than `.btn`-shaped controls, so they are not enumerated here. **The `.btn`-shaped controls sit where the four
roster pages put theirs**: the filter strip in the preview table's
toolbar right pane, the selection's status buttons in the row
expander.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 71g | Row expander | Inactivate | `<button type="submit">` | `btn secondary` | Secondary | `formaction` `/assignments/bulk-inactivate`; submits the `assignments-bulk-form` from the row-select checkbox column; enabled on ≥1 selection **and** `can_edit`. Rendered **by status, not arity**, as rows 123 / 124 are: emitted only when the selection holds an included pair, so a selection of entirely-included rows no longer also carries an `Activate` that would no-op on every row. Sits in the expander injected beneath the selection, after the `N of M selected` count. |
| 71h | Row expander | Activate | `<button type="submit">` | `btn secondary` | Secondary | `formaction` `/assignments/bulk-activate`; enabled on ≥1 selection **and** `can_edit`. Emitted only when the selection holds an excluded pair — see 71g. **No `Edit` and no `Delete` join them**: assignments are not edited row by row and not deleted, so this expander is the count and the status button(s) — two only on a mixed selection — where the rosters' also carries `Edit`, `Delete` and its confirm. |
| 71i | Table toolbar | Search | `<button type="submit">` | `btn secondary` | Secondary | Submits the "Search by" (All / Reviewers / Reviewees) + search GET; last in the `filter-actions` row, which is now the toolbar's right pane. Carries the `#assignments-table-card` fragment so a search lands on the table. |
| 71j | Table toolbar | Clear | `<a>` | `btn secondary` | Secondary | Resets the filter; rendered whenever a filter is on — a search term or a status other than All — as on the other table pages. |
| 71k | Replace-not-confirmed banner | Cancel | `<a>` | `btn secondary` | Secondary | The mandatory Cancel on the `.banner.banner-error` a direct POST to `/assignments/generate` without `confirm_replace` lands on (`?needs_confirm=1`; `spec/ui_elements.md` §5a). Returns to the bare page |

Button numbers in this section carry letter suffixes (`71g` etc.) so
that inserting the section did not renumber every section after it.
**Numbers are stable identifiers here** — other documents cite them —
so a later pass may flatten the sequence only together with those
citations.

---

## Section 12 — Previews — no page, no picker

**There is no Previews hub.** Its two jobs are on the Manage
Invitations per-reviewer drill-in. `GET /operator/sessions/{id}/previews`
is a **308 permanent redirect** to `/operator/sessions/{id}/invitations`,
and `POST /previews/random` does not exist — a POST is not a bookmark.
There is no `session_previews.html` or `_preview_picker.html`.

The affordances a reader may be looking for here are on the table and the drill-in:
the Progress pill (§13 row 87c), **Open reviewer surface** (§13 row 87b) and the email preview tab
strip (§12b). There is no previewing-as picker: no `Apply`,
`← Previous`, `Next →` or `Random`.

### 12b — Email preview tabs (partial, on the drill-in)

`_email_preview_region.html` renders on
`session_invitations_reviewer_detail.html`, for a named reviewer.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 76 | Email preview tabs (active) | {{ tab.label }} | `<span aria-current="page">` | `nav-tab active` | **Nav (page-internal)** — current view | Same pattern as Email Template selector |
| 77 | Email preview tabs (sibling) | {{ tab.label }} | `<a>` | `nav-tab` | **Nav (page-internal)** — sibling views | |
| 78 | Email preview tabs (coming soon) | {{ tab.label }} (coming soon) | `<span aria-disabled="true">` | `nav-tab disabled` | **Nav (page-internal)** — disabled | Reserved tabs not yet wired |

---

## Section 13 — Invitations (`/operator/sessions/{id}/invitations`)

Source: `app/web/templates/operator/session_invitations.html`.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 84 | Table toolbar | Clear | `<a>` | `btn secondary` | Secondary | Rendered only when a filter is active; carries the `#<noun>-table-card` fragment, so clearing lands on the table |
| 85 | Table toolbar | Search | `<button type="submit">` | `btn secondary` | Secondary | Labeled `Search`, not `Apply`, matching the four rosters and Assignments. |
| 86 | Invitations table (per row) | Send | `<button type="submit">` | `btn secondary` | Secondary (Disabled when session not ready) | One per row; visible while the invitation is `pending` |
| 87 | Invitations table (per row) | Send reminder | `<button type="submit">` | `btn secondary` | Secondary (Disabled when row is complete, session not ready, or the reviewer closed early: "This reviewer is closed") | One per row; visible once the invitation is past `pending` |
| 87a | Invitations table (per row) | Regenerate | `<button type="submit">` | `btn secondary` | Secondary (Disabled when session not ready) | One per row, whenever an `Invitation` row exists |
| 87b | **Per-reviewer drill-in** → Review Progress card | Open reviewer surface | `<a>` | `btn secondary` | Secondary | Source is `session_invitations_reviewer_detail.html`, not this section's page — the drill-in is filed here because it belongs to the Invitations tab and has no section of its own. In a `.card-action-row` at the card's foot; `target="_blank"` + `rel="noopener"`. Renders only when the reviewer has a table row with at least one assignment |
| 87c | Invitations table (per row) → Progress cell | `<state> (D/T) ↗` | `<a>` | `pill pill-link <state class>` | — (a linked pill, not a `.btn`) | The same address as 87b, in a new tab (`target="_blank"` + `rel="noopener"`); wears the chip edge (`spec/ui_elements.md` §9). Renders only at a non-zero total; a zero total is the plain `—` pill |
| 87d | **Per-reviewer drill-in** → Invitation card, End | Edit | `<a>` (enabled) / `<button type="button" disabled>` | `btn secondary` | Secondary (Disabled, reason as tooltip, unless the session is `expired` and responses are not yet releasing) | Opens End's inline form (`?edit=end`); not rendered while the form is open. `spec/operations_pages.md` "Invitation card" |
| 87e | Drill-in → End form | Save | `<button type="submit">` | `btn` | Primary | `POST .../invitations/reviewers/{reviewer_id}/end`; a refusal reopens the form with its cause and the typed text |
| 87f | Drill-in → End form | Cancel | `<a>` | `btn secondary` | Secondary | Back to the card |
| 87g | Drill-in → Invitation card, End | Remove extension | `<button type="submit">` | `btn alert` | Outline-amber | Serious but recoverable (the operator can set it again). Shown only while the reviewer has an End and the form is closed; `POST .../end/remove` |
| 87h | Drill-in → Invitation card, End | Resend invitation | `<button type="submit">` / `<button type="button" disabled>` | `btn secondary` | Secondary (Disabled, reason as tooltip, with no invitation, an unsent one, a session that is not Activated or Closed, a reviewer closed early, or an ineligible reviewer) | `POST .../resend`; not rendered where the linked application takes the invitation-send or email lock |
| 87i | Drill-in → Invitation card, End | Close now | `<button type="submit">` | `btn alert` | Outline-amber | Serious but recoverable (*Open now* reverses it). Shown only while the session is Activated, the review's end has not passed and the reviewer is open; `POST .../close-now`, behind a browser `confirm`. `spec/operations_pages.md` "Invitation card" |
| 87j | Drill-in → Invitation card, End | Open now | `<button type="submit">` | `btn secondary` | Secondary | Takes *Close now*'s place once the reviewer is closed early; `POST .../open-now`, no confirm |
| 87k | Table card → Bulk actions block (Activated, before the end) | Close now | `<button type="submit">` | `btn alert` | Outline-amber | Serious but recoverable (*Open now* reverses it). `POST .../invitations/bulk/close` over the ticked groups, behind a browser `confirm` that carries the count of reviewers it will close. `spec/operations_pages.md` "Bulk actions" |
| 87l | Bulk actions block (Activated, before the end) | Open now | `<button type="submit">` | `btn secondary` | Secondary | `POST .../invitations/bulk/open`; no confirm |
| 87m | Bulk actions block (Closed, before release) | Extend End… | `<a>` | `btn` | Primary | Opens the block's inline End form in place (script), or with `?bulk=extend` without script; not a submit |
| 87n | Bulk actions block → End form | Extend | `<button type="submit">` | `btn` | Primary | `POST .../invitations/bulk/extend`. The form's first submit, so Enter in the End box extends and never removes |
| 87o | Bulk actions block → End form | Cancel | `<a>` | `btn secondary` | Secondary | Closes the form (`?bulk=open`), keeping the block open |
| 87p | Bulk actions block (Closed, before release) | Remove extensions | `<button type="submit">` | `btn alert` | Outline-amber | Serious but recoverable (the operator can extend again). `POST .../invitations/bulk/remove`, no confirm |
| 87q | Table card → pager | Show all N / Show 200 per page | `<a>` in `.table-showing-hint` | — (a plain link, not a `.btn`) | **Not `.btn`** | *Show all N* (`?show=all`) follows the pager cluster while an unfiltered view is paged; once shown, *Showing all N · Show 200 per page* returns to paging. Neither renders under a filter. Invitations only |
| 288 | Share the session link | Copy link | `<button type="button">` | `btn secondary` | Secondary | Copies the link box's text; a status line beside it says whether it copied (`spec/operations_pages.md` "Share the session link card") |

**The page body carries no bulk-action bar**; the Bulk actions block above
sits inside the table card and acts on reviewer End and early close only.
Send invites and Send
reminders belong to the Workflow card's stepper (§5a), and the outbox
is reached from Sessions Diagnostics (§21), not from here —
`spec/operations_pages.md`. There is no Create invites button: Prepare
creates one invitation per eligible reviewer.

---

## Section 14 — Responses (`/operator/sessions/{id}/responses`)

Source: `app/web/templates/operator/session_responses.html`.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 90 | Table toolbar | Clear | `<a>` | `btn secondary` | Secondary | Rendered only when a filter is active; carries the `#<noun>-table-card` fragment, so clearing lands on the table |
| 91 | Table toolbar | Search | `<button type="submit">` | `btn secondary` | Secondary | Labeled `Search` — see row 85. |

**No bulk-action bar and no Actions column.** Send reminders belongs
to the Workflow card's stepper (§5a) and the Invitations tab is
reached from the chrome — `spec/operations_pages.md`.

---

## Section 14.5 — Extract data (`/operator/sessions/{id}/extract-data`)

Source: `app/web/templates/operator/session_extract_data.html`. The
Data shaper's action row repeats on every shape sub-card and is listed
once, as are the Extract Setup card's per-entity rows
(`operator/partials/_extract_data_card.html`, included by the page).

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 210 | Extract all data | Zip all | `<a download>` | `btn secondary` | Secondary | `GET …/export/responses_bundle.zip` |
| 211 | By instrument | Zip all | `<a download>` | `btn secondary` | Secondary | `GET …/export/by_instrument_bundle.zip` |
| 212 | Reviewer response metadata | Download | `<a download>` | `btn secondary` | Secondary | `GET …/export/reviewer_metadata.csv` |
| 213 | Reviewee response metadata | Download | `<a download>` | `btn secondary` | Secondary | `GET …/export/reviewee_metadata.csv` |
| 214 | Data shaper, shape sub-card | Save | `<button type="button">` | `btn secondary` | Secondary | `POST …/extract-data/shapes`, or `PATCH …/shapes/{shape_id}` once saved. Enabled in edit mode when the shape is valid and has unsaved changes |
| 215 | Data shaper, shape sub-card | Edit | `<button type="button">` | `btn secondary` | Secondary | Saved mode only; switches the sub-card into edit mode |
| 216 | Data shaper, shape sub-card | Cancel | `<button type="button">` | `btn secondary` | Secondary | Abandons unsaved edits and unselects the sub-card; disabled outside edit mode |
| 217 | Data shaper, shape sub-card | Delete | `<button type="button">` | `btn destructive` | Destructive | `DELETE …/shapes/{shape_id}`. Ships `disabled aria-disabled="true"`; the sub-card's confirm checkbox beneath the action row, flushed right, enables it (convention 6, keyed `shape-{id}` / `shape-new-N`). Cancel or a change of shape clears the tick. On the only sub-card it resets that card to blank |
| 218 | Data shaper, shape sub-card | +Shape | `<button type="button">` | `btn secondary` | Secondary | Spawns a blank sub-card after this one and selects it |
| 219 | Data shaper, shape sub-card | Download | `<a download>` | `btn secondary` | Secondary (Disabled until saved) | `aria-disabled` until the shape has an id, then `GET …/shapes/{shape_id}/download.csv` |
| 220 | Data shaper | Zip all | `<a download>` | `btn secondary` | Secondary (Disabled until a shape is saved) | `GET …/export/data_shapes_bundle.zip`, every saved shape's file; `href="#"` + `aria-disabled` while none is saved, re-synced as shapes save and delete |
| 221 | Archive session | Purge and archive / Already archived | `<button type="submit">` | `btn alert` | Outline-amber | Posts `/operator/sessions/bulk-archive` with the ticked purge options and `return_to=archived` — the lobby's #203 route. Disabled when the session is Activated or already archived |
| 222 | Token keys | Download token keys | `<a>` | `btn secondary` | Secondary | `GET …/export/participant_tokens.csv`. The card renders only when `observers_enabled` |
| 227 | Extract Setup, per-entity row (Reviewers / Reviewees / Relationships / Observers) | Download | `<a download>` | `btn secondary` | Secondary (Disabled when the roster is empty) | `GET …/export/{key}.csv`. With no rows it renders `aria-disabled="true"` with no `href`, titled "No {noun}s to download yet". The Observers row renders only when `observers_enabled` |
| 228 | Extract Setup | Download (Session settings) | `<a download>` | `btn secondary` | Secondary | `GET …/export/settings.csv`; always live |
| 229 | Extract Setup | Download (Zip all) | `<a download>` | `btn secondary` | Secondary | `GET …/export/bundle.zip` — the setup CSVs only |

---

## Section 15 — Operator Settings (`/operator/settings`)

Source: `app/web/templates/operator/operator_settings.html`.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 93a | Date & time card | Save timezone | `<button type="submit">` | `btn secondary` | Secondary | Posts `/operator/settings/timezone`; persists the `display_timezone` preference |
| 93b | Email settings card | On / Off (Keep a copy in my Sent Items) | `<button type="submit">` | `btn` (on) / `btn secondary` (off) | **Toggle** | Posts `/operator/settings/email-preference` with `key=email_save_to_sent_items` and the next state in `on`; `aria-pressed` carries the state, and `aria-labelledby` names the row's label. One-button form, no script |
| 93c | Email settings card | On / Off (Send a copy to myself) | `<button type="submit">` | `btn` (on) / `btn secondary` (off) | **Toggle** | As 93b, `key=email_bcc_self` |
| 93d | Email settings card | On / Off (Replies go to the session's Help contact) | `<button type="submit">` | `btn` (on) / `btn secondary` (off) | **Toggle** | As 93b, `key=email_reply_to_help` |
| 93e | Email settings card, Report emails | On / Off (Another owner changes a session's state) | `<button type="submit">` | `btn` (on) / `btn secondary` (off) | **Toggle** | As 93b, `key=email_report_lifecycle` |
| 93f | Email settings card, Report emails | On / Off (Another owner deletes data) | `<button type="submit">` | `btn` (on) / `btn secondary` (off) | **Toggle** | As 93b, `key=email_report_destructive` |
| 93g | Email settings card, Report emails | On / Off (Another owner changes owners or release) | `<button type="submit">` | `btn` (on) / `btn secondary` (off) | **Toggle** | As 93b, `key=email_report_owners` |
| 93h | Email settings card, Report emails | Off (Summaries of the sends I start) | `<button type="button" disabled>` | `btn secondary` | **Toggle** | Inactive: no form, always Off, `aria-pressed="false"`; the row says it waits on bulk sending |
| 93i | Email settings card, Report emails | Off (Scheduled events) | `<button type="button" disabled>` | `btn secondary` | **Toggle** | As 93h; waits on scheduled email |
| 93j | Email settings card, Report emails | Off (Reviewer and reviewee progress) | `<button type="button" disabled>` | `btn secondary` | **Toggle** | As 93h; waits on scheduled email |

Rows 92–94, the Email send (SMTP) form's Cancel and Save and the Clear
all settings (SMTP) button, are retired with those cards (segment 14C
Item 1); the numbers are not reused.

---

## Section 16 — Rule authoring — Band 1, not a page of its own

**There is no Rule Builder page and no Rule Based Assignment card.**
Band 1 of the per-instrument card on the Instruments page is the sole
rule-authoring surface — see [`spec/assignments.md`](assignments.md)
and `spec/instruments.md` "Link 1 / Link 2 — filter rule list" and
"Link 3 — Unit of review" for what each control does. Every control
here acts client-side; the card's bulk Save (#52) writes the rule.

| # | Card / sub-section | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 258 | Link 1 / Link 2 builder | + | `<button type="button">` | `btn secondary cohort-combinator-btn` | Secondary | Adds a rule cell |
| 259 | Link 1 / Link 2 builder | AND / OR | `<button type="button">` | `btn secondary cohort-combinator-btn` | Secondary | Labeled with the Link's current combinator; toggles it |
| 260 | Link 1 / Link 2 rule cell | Operator (`IS`, `IS NOT`, …) | `<button type="button">` | `btn secondary cohort-cell-btn` | Secondary | Labeled with the cell's current operator; cycles through the Link's operators |
| 261 | Link 1 / Link 2 rule cell | X | `<button type="button">` | `btn destructive cohort-cell-btn` | Destructive | Removes the cell; `disabled` on the first cell |
| 262 | Link 3 builder | + | `<button type="button">` | `btn secondary cohort-combinator-btn` | Secondary | Adds a boundary-tag cell |
| 263 | Link 3 builder | THE SAME | `<button type="button">` | `btn secondary cohort-combinator-btn` | Secondary (Disabled) | Always `disabled`: a marker that group members agree on every picked tag, not an action |
| 264 | Link 3 boundary cell | X | `<button type="button">` | `btn destructive cohort-cell-btn` | Destructive | On the last cell only; removes it. `disabled` when it is the only cell |
| 268 | Link 3 boundary cell | AND | `<button type="button">` | `btn secondary cohort-cell-btn` | Secondary (Disabled) | On every cell but the last, in place of the X: a marker, not an action |

---

## Section 17 — Account menu (every page)

Source: `app/web/templates/_partials/top_bar.html` (the avatar's menu).
Renders on every page (operator + participant); only the operator view
is enumerated here. The bar's own controls — the area switcher, the
Light / Dark toggle and, on a local run, the menu's *Switch to …*
entries — are host chrome, listed in `cordware/spec/header_chrome.md`
§§2–4 and not here.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 100 | Account menu | Settings | `<a>` | `.tb-menu a` | Account-menu entry | Operators and sys admins only (Settings sits behind `require_operator`). Round-trips via `?return_to=<path>`. Not rendered on `/operator/settings` itself |
| 101 | Account menu | About | `<a>` | `.tb-menu a` | Account-menu entry | Same `?return_to=<path>` pattern. Not rendered on `/about` itself |
| 102 | Account menu | Sign out | `<a>` | `.tb-menu a` (`data-sign-out`) | Account-menu entry | Hits `/.auth/logout` (Easy Auth) |
| 225 | Account menu | Admin | `<a>` | `.tb-menu a` | Account-menu entry | Sys-admins only, and not on the `/operator/sys-admin` pages; same `?return_to=<path>` pattern |
| 226 | Account menu | Guide | `<a>` | `.tb-menu a` | Account-menu entry | Same `?return_to=<path>` pattern. Suppressed on `/guide` itself and for a viewer who resolves no Guide audiences (`spec/operator_ui_concept.md` "`/guide` — Guide") |

---

## Section 18 — About page (`/about`)

Source: `app/web/templates/about.html`. Read-only chrome-detour
page; the only interactive control is the back-link.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 103 | Page top | ← Back to {{ return_to_label }} | `<a>` | `back-link` | Return-to (`.back-link`) | Returns operator to wherever they came from |

---

## Section 15 supplement — Operator Settings back-link

Operator Settings also renders a top-of-body back-link. Listed here
under a continuing number rather than inserted into Section 15; the
canonical role definition is the `.back-link` row in
`spec/ui_elements.md` §6.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 104 | Page top (above the Date & time card) | ← Back to {{ return_to_label }} | `<a>` | `back-link` | Return-to (`.back-link`) | |

---

## Section 21 — Sessions Diagnostics (`/operator/sys-admin/sessions`)

Source: `app/web/templates/operator/sys_admin_sessions.html`.
Sys-admin-gated. Sections 19, 20 and 22 catalogue this page's children and
link back to it.

**Section numbers are stable identifiers, not an ordering.** This page
is §21 rather than slotted before §19 because other documents cite
sections by number — `spec/email_template_editor.md` cites §10 — so
renumbering to tidy the order breaks those citations. A new section
takes the next free number.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 196 | Sessions table, per row (Actions) | Manage | `<button type="submit">` in a `<form>` | `btn secondary` | Secondary | POSTs `…/sessions/{id}/adopt` — self-adds the sys-admin as an owner (audited `session.owner_added`), then opens the session. **The only door**: no row may link straight into a session the sys-admin does not own. On a session the sys-admin already owns, a disabled `<button type="button">` labeled **Owned** replaces the form. |
| 197 | Sessions table, per row (Actions) | Outbox | `<a>` | `btn secondary` | Secondary | Child page, read-only for a non-owner sys-admin. |
| 198 | Sessions table, per row (Actions) | Audit log | `<a>` | `btn secondary` | Secondary | Child page (Section 20). The three sit on one line in a `.btn-pair.is-one-line`, however narrow the cell. |
| 275 | Filter card | Clear | `<button type="button">` | `btn secondary` | Secondary | Empties the Filter box (session name, code or owner, with a typeahead of every name, code and owner label) and shows every row again. `Clear`, as on the lobby's filter (#194a). The filter hides rendered rows live and never queries. In an empty workspace the card stays and Clear is inert, a `<span class="btn secondary disabled">` as on #194a. |
| 247 | Page top | ← Back to {{ return_to_label }} | `<a>` | `back-link` | Return-to (`.back-link`) | Returns to wherever the chrome's Admin link (#225) was followed from. `/operator/sys-admin` remembers that origin for the browser session, until a later Admin link replaces it (cookie `rrw-admin-return-to`), so this tab, Accounts (#111) and System Status (#283) keep it across the tab strip and every action's redirect |
| 248 | Sys Admin tab strip | Sessions Diagnostics | `<a>` | `nav-tab` (`.active` on this page and its Outbox and Audit log children) | Nav (page-internal) | `app/web/templates/operator/partials/sys_admin_top_nav.html`, in a `tab-strip tab-strip-page sys-admin-nav` wrapper, on all five Sys Admin pages (§§19–22, 24). The active tab stays an `<a>`, not the `<span aria-current>` convention 4 describes |
| 249 | Sys Admin tab strip | Accounts Management | `<a>` | `nav-tab` (`.active` on §19's page) | Nav (page-internal) | As #248 |
| 282 | Sys Admin tab strip | System Status | `<a>` | `nav-tab` (`.active` on §24's page) | Nav (page-internal) | As #248 |

Notes:

- **All three carry the same role, and the page carries no inline
  styles.** They sit in a `.btn-pair`, whose `> form { margin: 0 }`
  rule is what lets the form wrapper need none. Styling one of the
  three differently — a link-styled button beside two button-styled
  anchors, say — hides the inconsistency rather than resolving it.
- **Why Secondary and not Outline-amber.** Adopting a session grants yourself
  ownership, which is consequential — but it is reversible, audited, and
  the routine way a sys-admin opens someone else's session. Per
  `spec/ui_elements.md` §6, gravity belongs to the surrounding context,
  not the button colour; amber in every row of a diagnostics table would
  spend the alarm on the normal case.

---

## Section 19 — Accounts Management (`/operator/sys-admin/users`)

Source: `app/web/templates/operator/sys_admin_users.html`.
Sys-admin-gated. **A per-row selection checkbox (several rows may be
ticked) and a row expander** injected beneath the most recently ticked
row, carrying the selected count and the actions — never per-row inline
action buttons, which would put four destructive controls on every row.
Every expander control posts the one `users-bulk-form` to
`/sys-admin/users/bulk-<action>` through `form=` + `formaction` and acts
on every selected row, all or nothing (`spec/permissions.md` §4.1).

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 111 | Page top | ← Back to {{ return_to_label }} | `<a>` | `back-link` | Return-to (`.back-link`) | As #247: where the Admin visit began, from the remembered origin (`rrw-admin-return-to`), else the Sessions lobby |
| 112 | Invite by email | Invite | `<button type="submit">` | `btn secondary` | Secondary | Posts `/sys-admin/users/invite`. The box takes a name or `Name <address>` (the directory picker fills the latter; the address in the brackets is the one invited) and searches the directory after three characters. Starts `disabled`; inline JS enables when the box has text. Sits right of Cancel (#113), the pair flush right on the `.card-action-row` beside the role chip (`Invite as operator` ↔ `Invite as sys-admin`, rendered only where the actor can manage admins; `spec/ui_elements.md` §10). |
| 113 | Invite by email | Cancel | `<button type="reset">` | `btn secondary` | Secondary | Left of Invite. Resets the email and the role chip to `Invite as operator`. Starts `disabled`; same dirty-check as Invite. |
| 114 | Workspace users — row expander | Admit / Revoke | `<button type="submit">` | `btn secondary` | Secondary | Two buttons, each under `Operator:`. `Admit` renders when every selected row is under the **No role** or **Unused** chip; `Revoke` when every one is under **Operators** and owns no session (an admin's Operator flag is overridden by the admin flag, so Revoke is never offered on an Admins row). Server guards `protected_super_admin` and `still_owner` (a row that owns a session) refuse the whole batch. |
| 115 | Workspace users — row expander | Remove from all sessions | `<button type="submit">` | `btn secondary` | Secondary | Under `Operator:`. Renders when every selected row owns at least one session, is the sole owner of none (`data-sole-owner-count`), and none is a super-admin; the server refuses the batch when `sole_owner` would leave a session with no owner after every selected row is detached. |
| 116 | Workspace users — row expander | Promote / Demote | `<button type="submit">` | `btn secondary` | Secondary | Two buttons, each under `Admin:`, rendered only when the actor can manage admins (`data-can-manage-admins`). `Promote` when every selected row is under **Operators**; `Demote` when every one is under **Admins** and none is a super-admin. A row with no role is never offered Promote (`not_operator`). `last_admin` judges the state after the batch, and `still_owner` refuses it while a row with no Operator flag owns a session. |
| 117 | Workspace users — row expander | Delete | `<button type="submit">` | `btn destructive` | Destructive | Hard-deletes the `users` rows. Renders for any selection with no super-admin and no row with history (`data-has-history`, the Accounts category rule's history: created a session, owns one, or acted in the audit log), after the group label `\|`; with history in the selection, a muted line takes the confirm's place instead (*This user has sessions or audit-log activity and cannot be deleted.*; for several rows *These users have …* when all have history, else *1 of these users has …* or *N of these users have …*); ships `disabled` behind the `Yes, delete these` confirm beside the count (`data-delete-confirm` / `data-delete-btn="users-bulk-delete"`), and the route re-checks `confirm == "true"` (**400**). Server guards `owns_sessions`, `has_history` (created a session or acted in the audit log), `protected_super_admin` and `last_admin` refuse the whole batch; between them the first two refuse exactly the rows the expander's history rule hides Delete for. The redirect omits `?selected=`. |
| 289 | Workspace users — row expander | Set unit | `<button type="submit">` | `btn secondary` | Secondary | Under `Unit:`, after a text box. Renders when every selected row is under **Operators** or **Admins**; an empty box clears the Unit. Enter in the box presses it (`spec/permissions.md` §4.1) |

Notes:

- **Group labels.** `Operator:` / `Admin:` / `Unit:` / `|` are muted text spans
  inside `.row-expander-actions.is-labelled`, and each renders only when
  its group has a button for the selection, so a selection that offers
  only `Demote` shows `Admin:` and nothing else. The `|` labels Delete
  and is `aria-hidden`. The count and the confirm sit on one line with
  the buttons.
- **Only actionable controls render.** A control shows only when it
  applies to every selected row, as Inactivate / Activate do on the
  roster pages: Revoke needs every row to own no session, Remove from
  all sessions every row to own one and be the sole owner of none.
  Delete renders for any selection with no super-admin and no row
  with history (which includes owning a session), and a line in the
  confirm's place says why when history rules it out. The counts no
  single row decides — the last admin, a session's last co-owners —
  are the server's for every control.
- **Selection.** Rows tick independently; the header checkbox is a
  tri-state select-all over the page. Self-row renders `(self)` instead
  of a checkbox. Selection is page-local: a chip, role, search or page
  change reloads the page and clears it. `?selected={id}` arrives with
  that row ticked.
- **Refusals** redirect back with a *Nothing changed* banner giving the
  reason and, for a row-level guard, the row's email
  (`spec/permissions.md` §4.1).
- **No confirm checkbox on Promote / Demote.** The service-layer
  `last_admin` guard is the structural safety net, and a checkbox in
  front of it would be a second, weaker one.

---

## Section 20 — Per-session Audit log (`/operator/sys-admin/sessions/{id}/audit-log`)

Source: `app/web/templates/operator/sys_admin_session_audit_log.html`.
Sys-admin-gated.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 118 | Page top | ← Back to Sessions Diagnostics | `<a>` | `back-link` | Return-to (`.back-link`) | |
| 276 | Audit log card heading | `GMT+8 Asia/Singapore` ↔ `UTC` | `<a>` | `pill pill-count tag-chip is-selected` | **Not `.btn`** — a cycle chip (`spec/ui_elements.md` §9) | Names the zone the page reads in and links to the page in the other zone, the filters kept and the cursor dropped (`spec/timezone_display.md`). Follows a muted "Display times in", before Download CSV. A plain `pill pill-count` reading `UTC` when the viewer's Settings zone is zero-offset all year. |
| 277 | Filter strip (left column) | `info` / `warning` / `error` | `<label>` around a hidden `severity` checkbox | `pill tag-chip status-chip-{value}` | **Not `.btn`** — on/off chips in a status color (`spec/ui_elements.md` §9) | After `Event type \|` and a `Severity` label, on one line above the event-type list. Pale status tint when off, solid status fill when on; none on is no severity filter. Each carries `title="Show {value} events"`. |
| 119 | Audit log card heading | Download CSV | `<a download>` | `btn secondary` | Secondary | Links (GET) to `/operator/sessions/{id}/export/audit_log.csv`; the URL forward-carries the active filter set, and `tz` when the page reads in UTC, so the CSV holds the rows on screen. |
| 120 | Filter strip (right column) | Apply filters | `<button type="submit">` | `btn secondary` | Secondary | Right-aligned under the From / To dates in a `.btn-pair.audit-filter-actions`; **Secondary, never Primary**, so it doesn't compete with the Download CSV button up at the card heading. |
| 121 | Filter strip (right column) | Clear | `<a>` | `btn secondary` | Secondary | Always rendered, inline before Apply filters. Resets to the canonical viewer URL, keeping only `tz=utc` when the page reads in UTC. |
| 122 | Per-row detail | (expander) | `<summary>` inside `<details>` | `audit-detail summary` | Inline disclosure (custom) | Inline expander surfacing the canonical audit detail envelopes in human-readable sections + raw JSON in a nested `<details>`. Not a `.btn` but interactive — listed for completeness. |
| 250 | Below the table | Older events → | `<a>` | `chrome-link` | **Not `.btn`** — `chrome-link` reused in page content, as #187 | Renders only when a further page of events exists; carries the cursor and the active filter set |

Notes:

- **Filter strip layout:**
  - Left column: one line reading `Event type | Severity` with the
    three severity chips after it (`.audit-filter-head`, row 277), then
    the event-type multi-select and its hint (`data-audit-event-hint`).
    With JavaScript a click selects or unselects one type and leaves the
    others as they are, and the hint reads `Click a type to select or
    unselect it.` with the count selected; without it the list is a
    plain multi-select and the hint reads `Ctrl/Cmd-click to select
    multiple.`
  - Right column flows the **Event type filter** and actor email
    side-by-side (each half-width, `.audit-filter-pair`) → From / To
    date selectors side-by-side (each half-width, `.audit-filter-dates`),
    labelled with the page's zone → Clear / Apply filters,
    right-aligned (`.audit-filter-actions`), the last thing in the right
    column.
  - The **Event type filter** (`data-audit-event-filter`) narrows the
    event-type list as it is typed to the types beginning with the text,
    any case. A selected type the text hides stays selected and is still
    sent, so types found with one filter and then another are filtered
    on together. The keyboard keeps the listbox's own behavior for the
    types on view, but a type the text hides is never dropped by it.
    The box has no `name` and sends nothing, and Enter in
    it does nothing; the log is filtered by what the list selects.
    Without JavaScript it does nothing and the list is whole.
- **Spacing.** `.audit-filter-form` keeps the form 16px below the
  card's description and 24px above the audit-log table; there are no
  inline styles in the filter strip.

---

## Section 22 — Session outbox (`/operator/sys-admin/sessions/{id}/outbox`)

Source: `app/web/templates/operator/sys_admin_session_outbox.html`.
Sys-admin-gated and read-only; reached from §21's per-row Outbox (#197).

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 251 | Page top | ← Back to Sessions Diagnostics | `<a>` | `back-link` | Return-to (`.back-link`) | |

---

## Section 24 — System Status (`/operator/sys-admin/system`)

Source: `app/web/templates/operator/sys_admin_system.html`. Sys-admin-gated
and read-only: no button. The Due next card's session
names are plain links to each session's audit log (§20), not buttons.

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 283 | Page top | ← Back to {{ return_to_label }} | `<a>` | `back-link` | Return-to (`.back-link`) | As #247 |

---

## Section 23 — Shared partials (date-time field, row pager)

Controls that one partial renders on several pages, listed once here
rather than in each page's section.

**Date-time field.** Source: `operator/partials/_datetime_field.html`
(the `datetime_field` macro), wired by the date-time field script in
`base.html`; the contract is `spec/ui_elements.md` §8. It renders on
New session (§3: Start, End, Release responses from, Release responses
until), on Session Home's Session details card in edit mode (§5b, the
same fields, hidden with the box on a locked card) and in the lobby's
single-session row expander (§2: Deadline).

**Row pager.** Source: `operator/partials/_pager_cluster.html`, the
`.table-pager-cluster` of `spec/ui_elements.md` §10. It renders above
the table and again below it (`table-pager-cluster-bottom`) whenever the
table holds more than one page and no search or status filter is active,
on every roster Setup page (§§6, 7, 8 and 8.5), Assignments (§11.5),
Invitations (§13), Responses (§14) and Accounts Management (§19).
Accounts keeps its pager under a filter (`spec/ui_elements.md` §10).

| # | Card | Label | Element | CSS class | Canonical | Notes |
|---|---|---|---|---|---|---|
| 278 | Date-time field | 📅 | `<button type="button">` | `btn secondary dt-field-btn` | Secondary | Opens the browser's own picker on the field's hidden native `datetime-local` (`showPicker()`) and writes the choice back into the text box as 24-hour `YYYY-MM-DD HH:MM`. Ships `hidden`; the script reveals it only where `showPicker` exists and copies the box's `disabled` when it wires the field. Accessible name `Choose {label} date and time`. A square as tall as the box (`dt-field-btn`), the exception to §6's one `.btn` shape |
| 279 | Date-time field | ✕ | `<button type="button">` | `btn secondary dt-field-btn` | Secondary | Empties the text box and focuses it. Ships `hidden`, revealed by the same script, which copies the box's `disabled` when it wires the field. Accessible name `Clear {label}`. Same square as #278 |
| 280 | Row pager | « / ‹ / › / » | `<a>`, or `<span aria-disabled="true">` at either end | `btn-icon table-pager-step` (`.is-inactive` at the ends) | **Not `.btn`** — Icon button (`.btn-icon`) | First, previous, next and last rows; accessible names `First rows` / `Previous rows` / `Next rows` / `Last rows`. Each href carries the page's `#<noun>-table-card` fragment. At either end the step stays in place, inactive, rather than going |
| 281 | Row pager | Current range (e.g. `201–400`) | `<summary>` inside `<details>` | `table-pager-menu` | **Not `.btn`** — a disclosure, as #122 | Opens a menu of every range as an `<a class="table-pager-menu-item">`, the current one a `<span aria-current="page">`. No script navigates; the entries are plain links |

---

## Cross-page button conventions

Conventions that bind every operator page, and are not restated per
section.

### 1. "Return to where you came from" is one class

Pages reached as a detour from the account menu — Operator Settings (#104),
About (#103), the Guide, and the Sys Admin pages (#111, #118, #247,
#251) — carry a
**`.back-link`**, rendered as
`<a class="back-link" href="{{ return_to_url }}">← Back to
{{ return_to_label }}</a>` at the top of the body, above the working
cards. Settings, About and the Guide round-trip via `?return_to=<path>`
from the account menu (#100 / #101 / #226); the Admin
link (#225)
carries the same param, which `/operator/sys-admin` remembers for both
tabs (#111, #247), while Outbox and Audit log (#118, #251) go back to
Sessions Diagnostics. Documented in `spec/ui_elements.md` §6.

**A form editor uses Save + Cancel, not a back-link.** The two would
navigate to the same place, but Cancel belongs to the form and reads
with Save; adding a back-link beside them either duplicates Cancel or
silently changes its meaning to "revert the form in place". Session
Home's `#session-config` card (§5b) is the case that settles it: the
operator never left the page, so there is nowhere to go back to.

### 2. Send → Primary, generate → Secondary

Any button that **actually sends email** is Primary; a button that
prepares or rebuilds local state without sending is Secondary. Both
apply wherever the pair appears — today the Workflow card's stepper
(§5a), where Send invites is Primary and Prepare session is
Secondary in the states that also offer Activate. *Prepare is the
interesting case for this rule*: it creates the invitations, but it does not send them, so it stays Secondary.

Per-row Send / Send reminder (#86, #87) stay **Secondary**: per-row
context overrides the role-based convention, because a table of
Primary buttons has no primary action at all.

### 3. Which action earns Primary in an activated session

In `ready` the Primary is the next forward stage of the invitation
flow — Send invites, then Send reminders. **With no invitations at
all there is no forward stage**: Prepare creates them and a `ready`
session cannot run Prepare, so State 7 offers Revert and Close only,
and the body copy names Revert. Close
session and Revert to draft stay **Secondary** however consequential
they are: gravity belongs to the surrounding context, not to promoting
a supporting action. `spec/workflow_card.md`'s per-state table is the
contract.

### 4. Page-internal nav tabs reuse the chrome's `.nav-tab`

Page-internal view switchers — the Email Template selector (#63/#64)
and the email-preview tabs (#76/#77/#78) — reuse the chrome's
`.nav-tab` styling. Active tab is `<span class="nav-tab active"
aria-current="page">`; siblings are `<a class="nav-tab">`; reserved
"coming soon" tabs are `<span class="nav-tab disabled"
aria-disabled="true">`.

Wrapper is `<div class="tab-strip tab-strip-page">`. The
`.tab-strip-page` modifier (in `base.html`) gives the row a grey tint
(`--surface-muted`), a thin `--border-default` border, and rounded
corners, so the active tab's `--nav-tab-active-bg` reads against the
gray strip. The chrome's Setup row is tinted differently
(`--nav-strip-setup-bg`, a pale blue). Hover and disabled treatments
fall out of the existing `.nav-tab` rules. `spec/ui_elements.md` §6
"Nav button" documents the convention.

### 5. Reverting one field inside an editor is `.btn-reset`

A link-styled inline button that posts a form to revert a single field
without cancelling and exiting the editor — never an inline-styled
`chrome-link`. The Email composer's per-field reset (#65) is its one
caller; the rule sits in `base.html` and applies to any editor with
per-field overrides.

### 6. Confirm-checkbox-gates-button

Every destructive button (delete-all, delete-data, delete-session,
revert, replace-upload, per-instrument delete, per-shape delete,
clear-responses, clear-settings) ships `disabled` and is enabled only while a paired
confirm checkbox is ticked. **The pairing is declarative and there is
one implementation**: `data-delete-confirm="KEY"` on the checkbox,
`data-delete-btn="KEY"` on the button, wired by a single global JS block
in `app/web/templates/base.html`. Any operator or reviewer page picks it
up by tagging the pair; no page carries its own confirm-checkbox JS.
**A key may sit on more than one box** (the Upload card's replace, append and merge ticks): the button is enabled while any is ticked. A second shared script, `data-exclusive-tick="GROUP"`, unticks the others of a group when one is ticked; it gates nothing (`spec/ui_elements.md` § *Delete-confirm standard*). The one thing a page may do is **clear** a tick whose context has gone
— uncheck it and dispatch `change` — as the Data shaper does on Cancel
or a change of shape (#217); the pairing then re-disables the button.

## Maintenance

**A PR that adds, removes or restyles a button updates its row here in
the same PR.** A row and its control change together, or the row is
prescribing something nobody built.

Numbers are stable identifiers — other documents cite them — so a new
button takes the next free number or a letter suffix within its
section, never a renumber of what follows. A restyle bundle, or a
change to `spec/ui_elements.md` §6, is the point at which to re-read
the sections it touches.
