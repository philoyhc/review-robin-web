# Operator UI concept

**Conceptual map of the operator-facing page surface plus per-page contracts.** Names the page set's groupings, the navigation principles that govern movement between them, the lifecycle vocabulary the surface is built around, and a per-page contract summary for each operator page.

This file sits one level above the visual style spec for Review Robin (`spec/visual_style_rrw.md`, which owns chrome and component details) and one level below the audience model (`spec/audience_and_identity_model.md`) and the architecture spec (`spec/architecture.md`, which owns the domain). When the page set or its navigation changes, this is the file to update first; visual chrome decisions in `visual_style_rrw.md` follow from the page taxonomy here, and per-page deep-dive specs (e.g. `spec/session_home.md`, `spec/instruments.md`) assume this doc's contracts as their starting point.

For the reviewer-facing surface — out of scope here — see `spec/reviewer-surface.md` and the reviewer chrome section of `spec/visual_style_rrw.md`.

## Reading order

This doc reads downstream from:

- **`spec/audience_and_identity_model.md`** — audience definitions, auth posture, customization boundaries. Establishes that *operator* and *reviewer* are distinct audiences each with their own chrome conventions; this file covers the operator audience.
- **`spec/architecture.md`** — domain entities and layering.
- **`spec/visual_style_general.md`** — portable design system (palette, type, components).

…and upstream of (or peer to):

- **`spec/visual_style_rrw.md`** — Review-Robin instantiation of the design system, including chrome implementation details. Where this doc says "two-row chrome", `visual_style_rrw.md` says exactly which colors, classes, and tints realize it.
- **`spec/session_home.md`** — functional spec for the Session Home (Control Panel) page in detail.
- **`spec/instruments.md`** — locked spec for the Instruments page.
- **`spec/operations_pages.md`** — the Operations pages, including the email previews and the reviewer-surface link on the Invitations drill-in.
- **`spec/quick_setup_card_spec.md`** — the Quick Setup card on Session Home.

When this doc disagrees with one of those, the more specific doc wins for the area it covers; this doc is canonical for the *taxonomy*, *navigation model*, and *contract-level page roles*.

## Lifecycle vocabulary

Sessions move through a small lifecycle. Every state is live. Internal enum values appear here; user-facing display labels are mapped through the helper documented in `spec/session_home.md` (notably `ready` → "Activated").

| Enum | Display label | Status |
|---|---|---|
| `draft` | Draft | live |
| `validated` | Validated | live |
| `ready` | **Activated** | live |
| `expired` | Closed | live (Workflow-card "Close session": `ready → expired`) |
| `archived` | Archived | live (Workflow "Archive" / lobby "Purge and archive"; reversible via unarchive → draft) |

There is no `closed` state in the canonical enum — `expired` is the post-response-window state, and it *displays* as "Closed". `expired` and `archived` are the post-life states.

## Page taxonomy

The operator's pages fall into the groupings below.

In every session-scoped URL in this document, `{id}` is the session's `public_id`, not its integer key (`spec/architecture.md`); an integer in that position answers 404, with no redirect.

### 1. Operator's Overview

The **top level** for a signed-in operator. Lists every session the operator has access to. The single launch point for everything session-scoped — to do anything inside a session, the operator clicks into it from here.

- `sessions_list.html` — `GET /operator/sessions`.

**Children of the Overview** (not session-scoped, but reached from this page):

- `session_new.html` — `GET /operator/sessions/new` — the Create-Session form.

### 2. Per Session Home / Control Panel

Once an operator is **inside a session**, the Control Panel is that session's home. It is the **launch point for lifecycle transitions**, not a control centre for ongoing work.

- `session_detail.html` — `GET /operator/sessions/{id}`.

Most of the operator's time is spent doing **phase work** — configuring setup, then running operations — on the phase pages where that work belongs. But the **transitions between lifecycle states** are session-level commits and the Workflow card on every session-scoped page surfaces the next one explicitly: validating a setup, activating, and reverting to draft all happen via the Workflow card's stepper.

Home's body, layout, and per-state behaviour are specified in **`spec/session_home.md`**. The Workflow card itself is specified in **`spec/workflow_card.md`** (same partial renders on Session Home and every Operations-row page). The high-level Home shape: a full-width **Workflow card**, the in-place `#session-config` card below it, then a `.bottom-grid` of **Quick Setup** (left) + the **Owners** card over **Danger Zone** (right) — see `spec/session_home.md` §3-4, which is the source of truth this summary follows. The Workflow card's single-row button layout (≤ 4 visible buttons per state, each at 25% column width, inactive hidden) is the canonical entry point for every lifecycle-advancing action; **Prepare session** runs Generate + Validate + Invite in sequence — the third step creating one invitation per eligible reviewer — and the standalone **Activate session** button fires from `validated` (with a warnings-detour link when there are non-blocking findings to acknowledge).

#### Sub-pages of Home

**Home has no sub-pages.** Session config is edited in place on the `#session-config` card (`?editing=1`), and the detailed Validate page is an Operations tab — see §5 below. `GET /operator/sessions/{id}/edit` survives only as a 308 redirect into the card; see the per-page contract below.

### 3. Per Session Setup Pages

The surfaces where the operator does the work needed to make the session run properly (Relationships and Observers render only when enabled — see their gate below). Each one has full edit affordance while the session is `draft` / `validated`, and locks down once it is not — `ready`, `expired` or `archived` (yellow lock card pattern; see `spec/visual_style_rrw.md` "Warning surfaces — shared brown framing"). The card branches per locked state and `archived` carries no control; `spec/lifecycle.md` §5 is the contract.

| Page | Template | URL |
|---|---|---|
| Reviewers | `session_reviewers.html` | `/operator/sessions/{id}/reviewers` |
| Reviewees | `session_reviewees.html` | `/operator/sessions/{id}/reviewees` |
| Relationships | `session_relationships.html` | `/operator/sessions/{id}/relationships` |
| Observers | `session_observers.html` | `/operator/sessions/{id}/observers` |
| Instruments | `instruments_index.html` | `/operator/sessions/{id}/instruments` |
| Email Template | `session_setupinvite.html` | `/operator/sessions/{id}/setup-invite` |

**Relationships and Observers page gate.** Each of these tabs is
only visible in the Setup chrome, and its routes only resolve (rather
than 404), when its own toggle is on — `session.relationships_enabled`
or `session.observers_enabled`. The operator sets these toggles via
the **User interface settings** card on the Create Session form or the
**Optional setup tabs and pages** field of Session Home's `#session-config` card.

The URL slug is `setup-invite`; the page's name is **Email Template**. The two differ and the slug stays — it is in operator bookmarks and in the route table — so prose naming the page uses the name, not the slug. The page houses the email-template editor: per-template overrides for Invitation / Reminder / Responses-received emails, with merge-tag reference, per-field reset, and a "Send / Don't send response confirmation" chip on the Responses received tab. The run-time invitation management lives in the Operations Page below.

**Relationships** carries pair-level context — the `relationships` table. Reviewer × reviewee rows carry three `tag_N` slots consumed by the rule engine via the `pair_context.tag1` / `pair_context.tag2` / `pair_context.tag3` predicate field names, plus an `active` / `inactive` status. The page mirrors the other roster pages — CSV upload behind the Unlock panel, preview table with per-row authoring and its `Show columns:` chips, Danger Zone.

The roster pages share one body shape (chrome → status strip → optional lifecycle lock card → full-width guidance card → roster card, whose **Unlock panel** holds `Upload CSV` on the left and the tag-label editor over the `Danger Zone` on the right → preview table card, its two-pane toolbar carrying the `Show columns:` chips and pager on the left and the filter strip on the right, above a table with a leftmost checkbox column driving a **row expander** and a right-end Updated column → **nothing below the table**). `spec/setup_pages.md` § *The roster card and the Unlock panel* has it in full. **Nothing else heads the roster card**: a pill row naming the columns that hold data is exactly what it carries, and the chips say the rest — a chip both reports the fact and acts on it. Observers is the one that differs, and `spec/setup_pages.md` § *Body layout* counts the ways in one place: no friendly-label editor and no `Show columns:` chips (a simpler fixed schema, one tag slot), no sortable headers, a `Danger Zone` alone in the panel's right column, and a `not is_archived` gate. The others are sort adopters — see the sort-affordance paragraph below. The full UI contract for these pages — including the per-page preview-table column order, the shared visibility-toggle pattern, the shared sort affordance, the per-row Edit / Add / bulk authoring surface, and the Observers page gate — is in `spec/setup_pages.md`. Instruments has a heavier custom layout — see `spec/instruments.md` for the locked spec.

The **sort affordance** is the shared rrw-sort primitive. Any operator table that wants clickable sort headers opts in via a small annotation contract on the `<table>` + `<th>`s + `<td>`s; the shared JS in `base.html` + cookie persistence layer take care of state. Adopters: the Sessions lobby and its Archived page, Reviewers / Reviewees / Relationships (Setup row), the Operations Assignments table, Invitations and Responses. Per-instrument `sort_display_fields` on the reviewer surface is a separate but compatible mechanism — the operator picks a default for reviewers from the sort badges on the column headers of the Band 2 preview on the Instruments page; reviewers override live via the `↕` header buttons. Functional spec at `spec/sort_by_reviewee.md`.

**Assignments is not a Setup page.** Pair-level context lives on the first-class `relationships` table, with its own Setup page above; the Operations Assignments page is a materialized derivative — see §5 below.

### 4. Preview Pages

Read-only renderings spun off from one or other Setup Page, showing what the configured setup will look like to its audience (reviewers today; future reviewees or other audiences once they exist).

The reviewer-surface render lives at the satellite route `GET /operator/sessions/{id}/preview-surface/{page_n}`, reached from a reviewer's Progress pill on the Invitations table and from **Open reviewer surface** on the per-reviewer drill-in. It renders the same `reviewer/review_surface.html` template through the same `_surface_context` plumbing the live reviewer route uses. `GET /operator/sessions/{id}/preview` (singular) is a permanent (308) redirect to `/preview-surface/1`, kept for stale bookmarks. The preview surface bypasses session-status / deadline / acceptance gates. There is no Previews hub: `GET /operator/sessions/{id}/previews` is a permanent (308) redirect to Invitations.

The grouping name stays plural because additional Preview surfaces are anticipated (e.g. per-instrument preview integration is open per `spec/instruments.md` Section D).

### 5. Per Session Operations Pages

Surfaces for running a session and intervening when needed — validating setup, generating / previewing the materialized reviewer-facing artifacts, engaging reviewers, tracking reviewee coverage, getting the data back out. The chrome's Operations row carries these tabs, in this order:

| Page | Template | URL |
|---|---|---|
| Assignments | `session_assignments.html` | `/operator/sessions/{id}/assignments` |
| Validate | `session_validate.html` | `/operator/sessions/{id}/validate` |
| Invitations | `session_invitations.html` | `/operator/sessions/{id}/invitations` |
| Responses | `session_responses.html` | `/operator/sessions/{id}/responses` |
| Extract data | `session_extract_data.html` | `/operator/sessions/{id}/extract-data` |

**Assignments is an Operations page, not a Setup one**: pair-level context is configured on the Relationships Setup page above, and this page is where the reviewer × reviewee × instrument materialization is **generated**. Body shape (top-to-bottom): chrome → **Per-instrument status** card (first under chrome — sticky across draft + ready states) → the Assignments preview table card, which opens with the **two-pane toolbar** the roster pages, Invitations, Responses and Accounts Management also carry — its `Show reviewers:` / `Show reviewees:` / `Show relationships:` chip groups, the pager cluster and the preview-count line in the left pane, the `Status:` / `Search by:` / search filter strip in the right. **The preview card carries no `<h2>`** — a preview-table card does not take one, and this page's single `<h2>` is `Per-instrument status` on the card above (`spec/assignments.md` § *Assignments operator page*). **Nothing sits between the two cards**: the search strip is the toolbar's right pane, and `Inactivate` / `Activate` and the selected count are in the row expander, beside the rows they act on. The status card carries per-instrument columns for Type (Individual / Group), Generated, Groups, Self review, Included and an Edit link to the matching Instruments card; the instrument's name is a chip that client-side-filters the preview table, and the Self review chip flips include flags for that instrument's self-review rows in bulk. **Generation is driven from the Workflow card's stepper** — there is no standalone Generate card here, and no manual-CSV upload affordance; the manual-import route survives as a dev-diagnostic surface only.

When the session is `ready`, the status card remains visible (operators inspect mid-cycle), but the per-instrument Self review chip renders fixed (its box `disabled`) — review is ongoing and flipping include flags would silently change live invitation eligibility. The instrument-name filter chips and Edit stay interactive.

The ordering is deliberate: pre-flight (Assignments, Validate), then monitoring (Invitations, Responses), then **Extract data** last because it is an end-of-flow surface. See `spec/operations_pages.md` for the Invitations + Responses split and per-page contracts; `spec/assignments.md` covers the Assignments page and the per-instrument status table; `spec/session_home.md` §2 the Extract Setup card the Extract data tab hosts.

**Naming:** "Invitations" + "Responses" rather than "Reviewers" + "Reviewees" — those nouns are claimed by the Setup tabs (configuring the rosters); the Operations tabs are about working with them mid-session. Distinct nouns for distinct activities.

**There is no Monitoring page.** Reviewer-centric sending, monitoring and reminders are one surface — Invitations — and `/operator/sessions/{id}/monitoring` is a redirect to `/invitations`, kept for stale bookmarks.

**The email outbox is not a chrome tab and not a session-scoped page.** It is a dev-diagnostic surface for inspecting a rendered email body / token URL while debugging a send, so it sits behind the Sys Admin doorway at `/operator/sys-admin/sessions/{id}/outbox` (`sys_admin_session_outbox.html`), reached from the Sessions Diagnostics table — see §6. Day-to-day operator work does not need it.

### 6. System Admin / System Setup Pages

The **cross-session** admin grouping, carrying the three-tier operator / admin / super-admin role model (see `spec/audience_and_identity_model.md` §4). It sits at the Operator's Overview level (above any single session, not inside one), is gated by `require_sys_admin`, and carries its own chrome distinct from the per-session two-row nav. Routes live in `app/web/routes_operator/_sys_admin.py`; the entry point `GET /operator/sys-admin` redirects to the default tab (Sessions Diagnostics).

Its surfaces:

- **Accounts Management** (`/operator/sys-admin/users`, `sys_admin_users.html`) — the workspace allowlist: admit / revoke `is_operator`, promote / demote `is_sys_admin` (a super-admin actor, or any admin while none is configured), set an operator's Unit, invite, delete users, and remove users from every session. Server-side guards in `app/services/users.py`.
  Above the table, an **Invite by email** card and an **Accounts Overview** card sit side by side at equal height (`.page-grid`, stacked at 800px or narrower). A successful invite lands on the table as the admin left it: the new row is not selected (the redirect carries no `?selected=`), so remembered chips that hide it stay as they were. **Accounts Overview** is one line of count pills over the whole workspace, each pill holding its number and its label, and nothing else: **Operators** · **Admins** · **super-admins** · **No role** · **Unused**. The kinds count as their chips do (the same query); the super-admins are accounts the config names (`account_listing.count_super_admins`). Each label follows its count, *1 Operator* but *0 Operators* (No role and Unused read the same either way), and the pills keep the pill's capitals. No pill is a link.
  The **Workspace users** table is a server-filtered, paged preview table under the Setup pages' two-pane toolbar (`spec/setup_pages.md` § *The table toolbar*): the card's **Workspace users** heading at the top of the left half, level with the filter strip on the right, and the category chips (where those pages put column chips) then the pager at the left half's foot. Filtering, counting and paging run in SQL (`app/services/account_listing.py`), never in the browser.
  - **Chips** are on/off and partition the table, so every account is under exactly one. **Operators**: operator, not admin. **Admins**: sys-admin or super-admin; admins win, because an admin has operator access whatever its Operator flag says. **No role**: neither, with history: created a session, owns one, or acted in the audit log, each of which refuses Delete. **Unused**: neither, no history. Operators and Admins are on by default; after that the page remembers the chips last asked for (a cookie), so leaving the tab and coming back keeps them. Each chip's count is over the whole table, ignoring the Session role and the search, so it says what turning the chip on would add.
  - **Filter strip**: a **Session role** dropdown (`Any` / `Reviewer` / `Reviewee` / `Observer` / `Owner`), a search box with a typeahead (up to 200 emails and names of the accounts under the chips whose email or name contains what is typed, asked again as the box changes, so typing more narrows the list to any account), `Clear` (only while a role or search is active) and `Search`. A role matches the account's email, case-insensitively, on a roster row in any session; `Owner` matches a `session_operators` row. Search matches email and name. A chip submits as soon as it changes; the role and the search wait for `Search`. `Clear` drops the role and the search and keeps the chips.
  - **Selection and the row expander.** Any number of rows tick (your own row shows `(self)`), with a select-all over the page; selection is page-local, so a chip, role, search or page change clears it. The expander (`spec/setup_pages.md` § *The row expander*) opens beneath the most recently ticked row with the count and only the controls that apply to the selection, grouped `Operator:` (Admit, Revoke, Remove from all sessions), `Admin:` (Promote, Demote), `Unit:` (a text box, at most 80 characters, and **Set unit**; offered when every selected row is an operator or admin, and an empty box clears the Unit back to the workspace default) and `|` (Delete behind its confirm tick, offered only when no selected row has history; otherwise a line in the confirm's place says the user has sessions or audit-log activity and cannot be deleted). Each acts on every selected row, all or nothing (`spec/permissions.md` §4.1); which controls render for which chip is the button audit's, §19 (`spec/operator_button_audit.md`). A refusal returns to the page with a *Nothing changed* banner giving the reason, and the row's email where a row-level guard refused.
  - **Unit column**, after Name: an operator's or admin's Unit (`users.unit`, the top line of the bar on the sessions they create; `cordware/spec/header_chrome.md` §6). Unset, the workspace default (`CORDWARE_INSTITUTION_NAME`) shows as a display pill; blank for an account with no role. Set only here, audited `workspace.user_unit_set`; an operator sees theirs read-only on Settings.
  - **Verified accounts.** An account with a non-blank `users.external_principal_id` (bound at a checked invite, or by signing in) shows its Email as the roster pill (`_roster_address.html`, "Matched to a directory account") and its Name as the plain display pill (`pill pill-count`); other accounts stay plain.
  - **The invite box checks the directory.** It searches as one types (three characters, up to 10 people: `GET /operator/sys-admin/users/directory-search`, on the admin's own token, sys-admins only), a pick filling "Name <address>"; a typed address still works. The invite itself is checked against the directory (`spec/permissions.md` §4.1).
  - **Paging** is 200 rows a page and stays under a role or search, since a role can match every account; the roster pages' count line therefore shows here only when one page holds every match. `?offset=` clamps onto a page.
  - **The view lives in the URL** (`spec/settings_inventory.md` § *URL state*); only the chips are also remembered, for a URL that carries none. Row actions post it back as a hidden `view` field and their redirect restores it; an unknown chip or role is dropped and an out-of-range offset clamps, neither an error. `?selected=<id>` turns that row's chip on, as if clicked, so it stays on in every link the page renders, and, while the role and search still match the row, opens the page holding it.
  - **Empty states**: "No users in this workspace yet." when the table is empty; "No accounts match the chips above." when every chip is off; otherwise "No accounts match the current filter."
- **Sessions Diagnostics** (`/operator/sys-admin/sessions`, `sys_admin_sessions.html`) — every session in the workspace, in the lobby's columns (Session Name, Session Code, Created by, Created, Deadline, Timezone, Status, then Actions), all but Status and Actions sorting with the lobby's primitive (`rrw-sortable`, its own cookie). As on the lobby (`spec/sessions_overview.md`), Name, Code and Created by sort as a click does (case aside, digit runs as numbers, with the caveats `spec/sessions_overview.md` lists) and the Created, Deadline and Timezone cells carry the route's sort value — the stored instant as UTC ISO 8601 to the microsecond (none last either way) and the zone's IANA name — so a click orders them as a reload does, except where the browser's collation and Python's differ on some zone names (hyphen against underscore, `Port-au-Prince` / `Port_of_Spain`, and legacy names such as `Etc/GMT+10`). Above the table sit the lobby's half-width cards (`.sessions-lobby-row`): **Sessions Overview**, the lobby's count pills (sessions, draft, activated, archived) over every session in the workspace, and **Filter**, whose box and **Clear** (the lobby's word, #194a) hide rows live by session name, code or owner (any owner's name or email), offering every name, code and owner label as a typeahead. With no sessions, the cards stay and the filter is disabled. Each row exposes Outbox + Audit log (read-only for a non-owner sys-admin) and a **Manage** action that self-adds the sys-admin as an owner (`POST …/sessions/{id}/adopt`, audited `session.owner_added`) before opening the session. On a session the sys-admin already owns, a grayed-out **Owned** stands in its place. **Adopt is the only door**: there is no back-door link that opens a session the sys-admin does not own.

- **System Status** (`/operator/sys-admin/system`, `sys_admin_system.html`), the third tab: what the host does in the background, read-only, in four cards (`.page-grid`, two by two), each a label column and a value column (`.status-list`).
  - **Clock**: running (on, off by `SCHEDULER_INTERVAL_SECONDS` 0, or set on but not running), the interval, the last pass (when, how long, sessions visited, or "None yet"), the last failure's time and exception type, the failure count, and the sessions a pass found busy and the passes another process held. The figures are this process's, kept in memory from its start (`scheduled_events.clock_status()`), so a restart clears them and the card says since when.
  - **Due next**, across the workspace, by the clock's own rules (`app/services/system_status.py`): the next scheduled Start, the next close of an open session (End, or with no End, Release from), the next release-window stamp (a window needs its Release from; a draft session stamps nothing), the sessions due now (the clock's next pick; one still listed after a pass is not being moved), activations that failed for good in the last 7 days, and scheduled invite and reminder entries that gave up in the last 7 days (14G Item 1). Archived sessions are left out. Each session named links to its audit log.
  - **Sending**: whether `RRW_SCHEDULED_SEND` lets scheduled invites and reminders fire (off, the offsets time due prompts), and where the clock's invite links point: the application's public base URL, none with no `CORDWARE_PUBLIC_ORIGIN`, or none while the clock is not running (14G Item 1).
  - **This instance**: `APP_VERSION` (the release deploy sets it to the imported commit), the process's start and uptime, the database dialect, and the schema revision against the head this code expects (`app/db/schema_head.py`): current, at another revision (behind this code or ahead of it, which the app cannot tell: the running app has no migration scripts to read), or none recorded. No host name, address or connection string reaches the page.

System-wide settings + multi-tenant config remain forward-looking.

## Design principles

### P1 — One session at a time

The operator is always **inside exactly one session, or in the Overview**. Session-scoped chrome never offers cross-session navigation; to switch sessions, the operator returns to the Overview.

### P2 — Both phases always reachable

Within a session, **Setup and Operations are both navigable from the chrome on every session-scoped page**. The operator is never required to traverse Home to switch phases.

### P3 — Home is the launch point for lifecycle transitions

Home is the session's **identity** and the canonical anchor for session-level concerns (metadata, Quick Setup, Owners, Danger Zone). Lifecycle-advancing actions live on the Workflow card, which renders on Home AND on every Operations-row page (per `spec/workflow_card.md`), so the operator can advance the session from wherever they happen to be looking.

### P4 — Lifecycle disables, never hides

Pages remain reachable across all session lifecycle states. Affordances that don't apply to the current state render disabled. The default disabled treatment for setup-mutation surfaces is the yellow lock card pattern (`spec/visual_style_rrw.md`). **A page that renders the Workflow card carries no yellow `.card.lock`** — the card's stepper already makes lifecycle state explicit, and two explanations on one page is one too many. That exempts Home and the Operations-row pages (Assignments / Invitations / Responses included); it does not exempt the Setup row, which renders no Workflow card.

The shape: P1 and P2 are about *where the operator can go*, P3 about *what Home is for*, P4 about *what stays reachable*. None of them overlap.

## Navigation model

The chrome that implements P1–P4. Visual implementation details (colors, tints, marker tones, exact CSS classes) live in **`spec/visual_style_rrw.md`** "Operator session chrome"; what follows is the conceptual contract.

### Chrome layout

A double-height **Home** anchor on the left, two rows of phase tabs to its right:

```
┌────────┬─ SETUP ▶      [Reviewers][Reviewees][Relationships][Observers][Instruments][Email Template]
│  Home  │
└────────┴─ OPERATIONS ▶ [Assignments][Validate][Invitations][Responses][Extract data]
```

The Relationships and Observers tabs render conditionally — each only
when its toggle (`session.relationships_enabled` /
`session.observers_enabled`) is on. When disabled the tab is hidden
from the chrome so the Setup row stays uncluttered for sessions that
don't use it.

- **Home** is double-height to span both rows, signalling that it's one level up from the phase tabs rather than a peer of any of them. It reads "Session Home"; the session's name is its `title` tooltip, and the breadcrumb's current segment names the session in the page itself. The session's lifecycle state surfaces in the status row below the chrome, not inside the Home anchor.
- **Row labels** ("SETUP", "OPERATIONS") sit at the left edge of each row. Labels carry the row-identity job; row tints reinforce but shouldn't be the only signal.
- **Same tab shape across rows.** The labels and rows do the grouping work; tabs themselves don't need to differ in shape.
- **Active tab** uses an underline marker. The marker uses one tone per row (lighter than the row's full accent) so the marker says *"you are here"* without competing with the label.

Below the chrome, a **status row** renders the at-a-glance session status, identical on every session-scoped page: lifecycle pill first, then the Setup-entity counts (Reviewers / Reviewees / Relationships / Observers / Instruments — reported `configured / total` — / Email Template; Relationships and Observers only when their tab is enabled), then the operations indicators (Invitations, Responses). A linked session adds a `Linked: {application}` pill and may lose the Email Template tab and count (`spec/linked_sessions.md`). Composition and visual treatment are in `visual_style_rrw.md`.

### Behaviour

- **From any phase page**, both rows are visible and any tab is one click away. No traversal through Home is required to switch phases.
- **From Home**, the chrome renders the same way, with no tab active. Both phase rows remain visible and clickable; Home's body is what's distinctive, not its chrome.
- **Lifecycle states don't hide pages.** Setup tabs remain visible and reachable once the session is no longer editable — `ready`, `expired` or `archived` — but their pages render locked behind the yellow lock card. Operations tabs remain visible and reachable when the session is `draft` or `validated`, but their actions render disabled. The chrome is stable across the lifecycle; the page bodies adapt.

### Sub-pages and Preview

- **A page outside the two phase rows** renders the chrome normally with no tab active, and identifies itself via H1 in the page body. **Home is the exception: it has no H1** (`visual_style_rrw.md` "Page header conventions").
- **Operator-side preview-surface route** (`/preview-surface/{page_n}`): renders the reviewer surface for one reviewer (`?reviewer_email=`) in a new tab, opened from their Invitations Progress pill or their drill-in, reusing the live ``_surface_context`` plumbing. `/preview` (singular) is a permanent (308) redirect to `/preview-surface/1`.

### What the chrome does not do

- It doesn't carry **lifecycle-transition actions**. Activate session and Revert to draft are body-level actions on the Workflow card (which renders on Home + every Operations-row page), not chrome buttons. Keeping them off the chrome leaves the chrome a stable launch-point surface, while the Workflow card carries the per-state stepper next to the page body the operator is currently working in.
- It doesn't carry **cross-session navigation**. Switching sessions means returning to the Overview.
- It doesn't **change shape** based on lifecycle state or sysadmin mode. Stability matters; the operator should learn the chrome once.

## Cross-page chrome (top of every page)

Every page, operator or participant, session-scoped or not, renders the same header (`_partials/top_bar.html`; `cordware/spec/header_chrome.md` is the cross-application contract) before the session top nav and page body. Participant pages differ only in having no breadcrumb row. Visual treatment is `spec/visual_style_rrw.md` "Top bar".

- **Bar (one row, scrolls with the page).** Left: the Review Robin icon, then the **top line** (the Unit or the institution name, omitted when empty; `cordware/spec/header_chrome.md` §6) over "Review Robin ▾". The group opens the **switcher**: Operator Lobby (operators and sys admins) and User Lobby, current one marked, then **All applications** under "Cordware". Right: the Light/Dark toggle, the viewer's name (from 960 px) and the avatar, which opens the **account menu**.
- **Account menu.** The viewer's name, email and tier ("super admin" or "sys admin"); under 640 px the toggle; **Settings** (operators and sys admins), **Admin** (sys admins), **Guide** (not for a viewer who resolves no Guide audience) and **About** (with `{num}`, the `APP_VERSION` setting, for operators and sys admins; `spec/settings_inventory.md`), each carrying `?return_to=` and omitted on its own page; then **Sign out** (`/.auth/logout`). The version appears nowhere else on the bar.
- **Favicon.** An inline-SVG data URI in `base.html`'s `<link rel="icon">`: a white robin on RRW's primary blue (`--blue-strong`), in the 32×32 tile with corner radius 7 the other Cordware applications' icons use. `cordware/web/app_icons.py` carries the copy the host's landing page draws, held to this one by `cordware/tests/test_landing.py`; the bar's icon is the same drawing. A real graphic asset would go under `app/web/static/`, served by the `/static` mount in `app/main.py`, with `href` pointed at its `/static/...` URL.
- **Breadcrumb trail**, on its own row under the bar and inside the header, reflecting the page's position in the surface hierarchy; rendered only where a page has one. Each segment except the current page is a link to that ancestor; the current page renders as a plain non-link label. Under 640 px the middle crumbs collapse to "…".
  - Operator root: `Sessions` → `/operator/sessions`.
  - Reviewer root: `Reviewer` → `/me` (covered in `spec/reviewer-surface.md`).

Visual treatment (typography, spacing, link colors) is per `spec/visual_style_general.md` ("Breadcrumb", "Links") and `spec/visual_style_rrw.md`.

## Entry & landing

The app has no page of its own at the root or the bare operator prefix (paths here are app-relative; the root is `/reviewrobin/` in the browser, and the host's own `/` lists it) — both are **role-aware redirects** so a freshly-signed-in user lands somewhere useful without knowing a deep URL.

- **`GET /`** — a **302** redirect by role: an **operator or sys-admin** lands on `/operator/sessions` (the lobby); **everyone else** (a participant, or a signed-in user with no roles yet) lands on `/me`, which renders its own empty state. Routes on `is_operator OR is_sys_admin`. Temporary (302), never 301 — the target follows the user's role, which can change. The root serves no JSON; liveness / metadata live only at `/health`.
- **`GET /operator`** (and `/operator/`) — a 302 **by role**, as `GET /` does: `/operator/sessions` for an operator or sys-admin, `/me` for anyone else. Defined app-level behind `get_or_create_user` only; the lobby's router-level `require_operator` stays the gate that decides operator access.
- **Non-operator/non-sys-admin who reaches any `/operator/*` page** — bounced to `/me?notice=organizers` by the `OperatorAllowlistDenied` handler, where one line says that page is for the people who run reviews. There is no `/request-access` page; the "signed in but no access / how to get in" messaging lives on **`/about`**, which carries the signed-in identity + the operator contact.

## Per-page contracts

A short contract per page: URL + template + role + key affordances. For each route family's gate, see `spec/permissions.md` §3; the routes themselves are the routing modules under `app/web/`. For deep-dive layout / behaviour specs, see the linked per-page docs.

### `/operator/sessions` — Sessions list

Top-level operator lobby. A table of sessions, one row per session — its columns are specified in `spec/sessions_overview.md` § *Columns* — with a trailing select-row checkbox that opens a row **expander** (edit / clone / purge-and-archive / delete; § *Row affordances*). The **Add new session** button sits in the Filter card above the table, not below it, and is the page's only create affordance. There are no per-row Access or Delete buttons outside the expander.

### `/operator/sessions/{id}` — Session Home / Control Panel

The per-session home. **Detailed spec: `spec/session_home.md`.** Full-width **Workflow card**, then the in-place `#session-config` card, then a `.bottom-grid` of **Quick Setup** (left) + the **Owners** card (`spec/session_owners.md`) over **Danger Zone** (right) — and no Extract Data card (that lives on the Extract data Operations tab). The Workflow card (specified in `spec/workflow_card.md`) carries every lifecycle-advancing action via a single-row button layout (≤ 4 visible buttons per state) — Prepare session (and Regenerate & prepare, the confirmation Prepare asks for when regenerating would delete saved responses), Send invites, Activate session, Send reminders, Close session, Release responses, Stop releasing, Archive session, plus Revert to draft. Prepare creates the invitations, so there is no separate Create invites button.

### `/operator/sessions/new` — Create new session

Single-page form. No session top nav (the session doesn't exist yet); breadcrumb reads `Sessions → New session`.

Fields: Name (required, max 255), Code (required, max 64; unique across the workspace — a taken code answers 422 and creates nothing, as does a Name or Code over its maximum), Timezone (required, IANA-zone `<datalist>`, pre-filled with the operator's default), Description (optional, max 2000), Help contact (optional). The Schedule sub-grid holds **Start** (`scheduled_activate_at`) and **End** (`deadline`), both optional and read as wall-clock in the picked Timezone; the invite and reminder offsets (`spec/session_home.md` §4); **Release responses from** (`responses_release_at`) and **Release responses until** (`responses_release_until`, an absolute close date-time, never a duration). Each of the Start / End / Release-from / Release-until boxes is the date-time field of `spec/ui_elements.md` §8: 24-hour `YYYY-MM-DD HH:MM` text with a picker and a clear button. A small shared partial (`operator/partials/_schedule_ordering_js.html`) checks the chain Start < End ≤ Release-from < Release-until as the operator types, each adjacent pair only when both boxes hold a time: it marks the later box invalid with the server's wording, so the browser blocks the submit, and bounds the picker to the neighboring values; it sets no `min` / `max` on the text boxes. The server re-runs `scheduled_events.validate_schedule_ordering` as the load-bearing safety net (see `spec/lifecycle.md` §8.2.7). A **User interface settings** card above the Quick Setup card carries the **Relationships page** (`relationships_enabled`), **Observers page** (`observers_enabled`) and **Symmetric review** (`symmetric_review`) checkboxes in one row; all default unchecked, with the help text "Symmetric review: the reviewers are also the reviewees. Upload the Reviewers roster only, and the app makes the same people the reviewees." beneath. Symmetric review makes the Reviewers roster also the Reviewees roster (`spec/architecture.md`, "Symmetric review"); the new session's rosters are empty, so the box is never disabled here. While it is ticked a script greys the Quick Setup Reviewees slot and shows the reason. Heading the right column, a **Tags (optional)** card carries one comma-separated text box that completes the tag at the end of the line from the operator's own tags as it is typed (the shared tag typeahead described in `spec/sessions_overview.md`). Below the Session details card the page is a `.bottom-grid` of two `.bottom-left` columns — User interface settings over Quick Setup on the left, Tags over Owners on the right — so each column's `gap` spaces its cards (cards inside `.bottom-grid` carry no `margin-bottom`). The Tags card's `<h3>` is the field's visible label (`aria-labelledby`), so there is no second "Tags (optional)" above the box. Like the UI toggles, it associates with the create form via `form="create-session-form"` and submits with **Create session**; there is no second button. Under Tags, an **Owners (optional)** card — its shape, staging and how it compares with Session Home's own Owners card are in `spec/session_owners.md`. Action row: **Create session** (Primary) renders enabled and a script disables it until Name and Code are both filled, so without JavaScript the form still submits (`required` on both catches an empty one, and a `pattern` one of only spaces); it submits to `POST /operator/sessions` → resolves the staged owners first (an address that is not a workspace operator is a 422 and creates nothing), then inserts the session + a `SessionOperator` row + a `session.created` audit event, then any tag writes, then a `session.owner_added` event per co-owner, all under one correlation id + 303 to `/operator/sessions/{id}` (its top) when files were staged and applied, or to `?editing=1` when none were; a refused file lands on Home with the slot's error banner shown (`spec/quick_setup_card_spec.md`, *New-session variant*). No Create landing carries a fragment. **Cancel** (Secondary) → `/operator/sessions`. (Session Home holds Tags and the optional-tab toggles as fields of its details card, not as cards.)

### `/operator/sessions/{id}/edit` — a redirect, not a page

**There is no Edit session page.** Session config is edited in place on
Session Home's `#session-config` card, and this route is a **308
redirect** to `…?editing=1`
(`app/web/routes_operator/_session_home.py`). It keeps the
`require_session_operator` gate, so a stale bookmark from a non-owner
is refused rather than bounced. The fields, the lifecycle gate and the
`session.updated` audit event live with the card — see
`spec/session_home.md` §4.

*A page-by-page concept document names pages, so this entry stays:
without it a reader looking up `/edit` finds nothing, and the next
author is free to re-create the page.*

### Setup roster pages — shared shape

**Every roster page** — Reviewers, Reviewees, Relationships, Observers —
carries one shape. `spec/setup_pages.md` § *The roster card and the
Unlock panel* is the contract; this is the chrome-level summary:

1. Session top nav.
2. Yellow lock card whenever the page's own gate says the session is
   locked. It carries `return_to=reviewers` / `reviewees` /
   `relationships` / `observers` so the operator returns *here* after
   reverting — **every one of those slugs must be in the revert route's
   allowlist**, or the revert silently lands on Session Home instead.
   Sits directly under the status strip, above the full-width guidance
   card. **Not Assignments** — per P4, a page rendering the Workflow
   card carries no lock card.
3. **Full-width guidance card**, then the **roster card**: the roster
   index, and the **Unlock** control when the panel can render.
4. The **Unlock panel**: the `Upload CSV` card — still anchored at
   `#upload-csv` — on the left; on the right the tag-label editor
   (every roster page but Observers, which has none) over the `Danger Zone` with its
   **Delete all** confirm-checkbox form, and `Lock` ending that column.
5. Browseable data-preview table of the saved rows, always visible even
   while locked. Its card opens with a two-pane toolbar carrying the
   filter strip; the leftmost checkbox column drives a **row expander**
   holding Edit · Inactivate · Activate · Delete; a row flips to inline
   inputs in Edit (`?edit_id=`) / Add (`?add=1`) mode.
6. **Nothing below the table.**

Per-row inline **Edit**, bulk **Inactivate / Reactivate** and a
selection-driven **Delete** live in the row expander; **Add new** is in
the toolbar with `Clear` and `Search`, since it needs no selection. CSV
Upload stays the bulk-create path.

**One gate differs, and it is the only axis on which a *route* does.**
The layout differences are Observers' too and are listed above.
Reviewers, Reviewees and Relationships suppress the panel on
`is_editable`, the
same predicate their cards always read. Observers reads `not
is_archived`, because every mutating route on that page was relaxed to
match (`spec/setup_pages.md` § *Observers page* § *Lifecycle gate*,
`spec/lifecycle.md` §5) — the first roster page whose mutating surface
outlives `is_editable`. The lock card is passed the matching condition
on each page, so the card and the controls cannot disagree about which
states are locked.

**Rules are authored on the Instruments page, nowhere else.** Band 1 of each instrument card owns its rule; there is no Rule Based Assignment card and no standalone Rule Builder page, and the Operations Assignments page confines itself to materialization + reconciliation. See `spec/assignments.md` for the engine contract and `spec/instruments.md` § Band 1 for the authoring surface.

### `/operator/sessions/{id}/instruments` — Instruments

A consolidated page for everything per-instrument: session-wide status + bulk toggles, then one card per instrument with in-place editing for description, response fields, and display fields, ending with a live Preview Instrument table.

**Detailed spec: `spec/instruments.md`.** That doc holds the locked surface definition (single bulk-save form, `?editing={iid}` URL state machine, mutual-exclusion edit lock, zero-RF save guard). Each instrument card carries a `+Instrument` / `Replicate` button row and a per-instrument **Delete** gated by a confirm checkbox — there is no per-card Danger Zone sub-card. Group-scoped instruments — one reviewer answer covering a group of reviewees — are part of the model.

**Collapsible cards + drag-to-reorder + page breaks.**
Each per-instrument card is
wrapped in a native `<details>` so cards collapse to a
single-row `<summary>` carrying a left-edge grip-dot drag
handle, the title (operator-facing short label with the
muted-italic `Instrument_{session_seq}` fallback when no short
label is set — see `spec/instruments.md` "Title" and its
operator-identifier policy), which is a
lock-driven view/edit swap — a
read-only span when the card is locked, an inline rename
`<input>` bound to the card's bulk-Save form when unlocked,
committed by the consolidated `/save` (no per-title ✎/✓
button, no immediate `/identity` POST) — status pills
(`Set up` / `Not set up` +
`Locked` / `Unlocked`), and a right-edge chevron toggle. Default state on first render is
all-collapsed; an `Expand all instruments` /
`Collapse all instruments` pair lives in the Status +
bulk-actions card. Vanilla HTML5 drag-and-drop on the
grip-dot persists a new order via JSON POST to
`/instruments/order`; rejection snaps the card back with
an inline toast. Reorder reloads preserve every card's
exact collapse state via `sessionStorage`. A per-card
`+Page break` button in the action row inserts a page
break (rendered between adjacent instruments as a thin
horizontal divider with `Page break` centred + an inline
`×` delete). The break flag persists on the next
instrument's `starts_new_page` column. Locked decisions —
page breaks are create-+-delete only (never dragged); the
reorder invariants (no leading / no trailing / no
double-stack) are enforced server-side and surfaced to
the operator via the rejection toast. Full surface
contract in `spec/instruments.md`.

### `/operator/sessions/{id}/setup-invite` — Email Template

Per-session email-template editor for the Invitation, Reminder, and Responses-received outbound emails. Reached from the Email Template tab in the chrome's Setup row.

The page renders, top-to-bottom: chrome (with `Email Template` highlighted as the current Setup tab); a `<div class="tab-strip tab-strip-page">` row of page-internal nav tabs (`Invitation` / `Reminder` / `Responses received`) using the chrome's `.nav-tab` styling — see `spec/ui_elements.md` §6 "Nav button"; then a body with the email composer card on the left (form fields per template + per-field `Reset to default` `.btn-reset` button) and the Merge tags reference card on the right. Cancel + Save sit bottom-left of the composer card; Save is Secondary (routine submit) and renders disabled until any composer field is touched.

The composer's `?template=` query param keeps each tab bookmarkable. The `responses_received` tab also surfaces a "Send response confirmation" / "Don't send response confirmation" chip under its heading that gates the per-session auto-send.

### `/operator/sessions/{id}/validate` — Setup validation

Operations row tab. **Detailed spec: `spec/validate_page.md`.** The find-and-fix readiness surface: every setup issue the session has, with per-issue deep-links to the row that triggered it. There is no Activate button in the page body — activation fires from the Workflow card — but the page owns the warnings-detour banner (`/validate?activate=1`) that the Activate button redirects to when there are non-blocking findings to acknowledge.

### `/operator/sessions/{id}/previews` — retired hub redirect

Not an Operations tab. Permanently redirects to Invitations; the drill-in owns email previews and the door to the operator-side reviewer surface. `spec/operations_pages.md` "Page identity" lists the redirects.

The reviewer-surface render lives at the satellite route `/operator/sessions/{id}/preview-surface/{page_n}`, reachable from the Progress pill on the Invitations table and from **Open reviewer surface** on the per-reviewer drill-in. `/operator/sessions/{id}/preview` (singular) is a permanent (308) redirect to `/preview-surface/1`.

### `/operator/sessions/{id}/invitations` — Invitations (reviewer-centric)

Operations row tab. **Detailed spec: `spec/operations_pages.md` "Invitations page".** Reviewer-centric working surface — sending invitations, sending reminders, monitoring per-reviewer progress. It is the single reviewer-centric surface; there is no separate Monitoring page.

Pattern: a table of reviewers with search and status filtering, per-row Send / Send reminder / Regenerate, and a per-row drill-in into a reviewer's full engagement history. There is no row selection: the table card's **Bulk actions** block closes, reopens or extends reviewers by status group, and Send invites / Send reminders to everyone are on the Workflow card. Gates by action (`spec/lifecycle.md` §3.3–§3.5): per-row and bulk Send and Regenerate require `validated` or `ready`; reminders require `ready`; the bulk sends also answer 409 until 14G whatever `RRW_BULK_SEND` says (findings L2), their buttons rendering disabled. Per-row Send and Send reminder send from the operator's own mailbox, in the request that clicked.

### `/operator/sessions/{id}/responses` — Responses (reviewee-centric)

Operations row tab. **Detailed spec: `spec/operations_pages.md` "Responses page".** Reviewee-centric coverage view — surfaces under-served reviewees that the reviewer-centric Invitations view doesn't make visible.

Pattern: a table of reviewees with search and status filtering, per-reviewee coverage status (`Complete` / `Adequate` / `At risk` / `No responses`), and a per-row drill-in to that reviewee's coverage in aggregate. It sends nothing: no row selection and no per-row actions.

### `/operator/sessions/{id}/monitoring` — a redirect, not a page

**There is no Monitoring page.** Its work is split between Invitations (reviewer-centric) and Responses (reviewee-centric) per `spec/operations_pages.md`, and the URL is a redirect to `/operator/sessions/{id}/invitations`, kept for stale bookmarks.

### `/operator/sys-admin/sessions/{id}/outbox` — Email outbox

Dev-diagnostic page; **not an Operations row tab and not session-scoped chrome**. It sits behind the Sys Admin doorway, reached from the Sessions Diagnostics table's per-row **Outbox** button (§6). Read-only.

- **Page intro** (muted text): says that a per-row Send or Send reminder sends its row from the operator's mailbox and marks it `sent` or `failed`, that a row still `queued` was recorded but not sent, and that an invitation's rendered body includes the raw invitation URL.
- **Per-row card** (newest first): kind (`invitation` / `reminder` / `responses_received`), recipient email, status pill, sent-at timestamp, then the rendered subject + body (`<pre class="code-block">`).
- **Empty state** — "No outbox rows yet for this session."
- **Chrome.** `sys_admin_session_outbox.html` extends `base.html` and renders the **Sys Admin** top nav plus a `.back-link` to Sessions Diagnostics — not the per-session two-row chrome.

The outbox table is useful for debugging in any environment.

### `/operator/settings` — Settings

A chrome detour from the account menu, with a `.back-link` to wherever the operator came from (`?return_to=`). Two columns (`.bottom-grid`): **Email settings**, the tallest card, alone on the left; **Unit** (read-only), then **Date & time** (the `display_timezone` preference), on the right, where any later card joins them.

- **Email settings** holds three Toggles (`spec/ui_elements.md` §6), one per row, each a one-button form posting its next state: **Keep a copy in my Sent Items**, **Send a copy to myself** and **Replies go to the session's Help contact**. All are off by default. They apply to each invitation and reminder the operator sends from Invitations; the test send honors Sent Items and Reply-to but not the copy to self, which would send it twice. Reply-to takes effect only when the session's Help contact is an email address. Storage, route and audit event: `spec/settings_inventory.md` §1.

  Below them, a **Report emails** section (`#email-reports`) chooses which of another owner's actions on a session you own are emailed to you, from that owner's mailbox (`spec/session_owners.md` §8). Six Toggles, off by default: three live (**Another owner changes a session's state**, **Another owner deletes data**, **Another owner changes owners or release**) and three inactive, disabled, each with its reason on the row: **Summaries of the sends I start** (waits on bulk sending), **Scheduled events** and **Reviewer and reviewee progress** (both wait on scheduled email).

### `/about` — About

Reached from the **account menu** (the avatar, top right); the bar's title is not a link. Carries the
app description and the access note, so it renders usefully for a signed-in user
with no role; there is no `/request-access` page.
Takes `?return_to=` and renders a "← Back to {context}" affordance.

**The Access card is where "how do I get in?" is answered**, not the Guide.
It opens with how to reach the app and sign in — hosted, nothing to
install, single sign-on with an institutional MS365 account, no separate
password — and states that someone who runs reviews lands on the Sessions
lobby. Participants read this page as well as operators, so its copy uses no
operator vocabulary ("operator", "allowlist"). A reader of the Guide has
already signed in; on `/about` the same facts answer the question a stranger
is actually asking. What an *empty*
lobby means belongs to the lobby's own first-run card, not here.

### `/guide` — Guide

The in-app documentation page. Sits **beside `/about`** in the same account menu and takes the same `?return_to=` treatment; the two are siblings and neither
absorbs the other. `/about` is identity and access — what this software is, who
to contact. `/guide` is how to run a session; a participant's subtitle instead
says what to expect in the reviews they take part in (`participant_chrome`).

Suppressed on its own path, exactly as `/about` is, so the menu never offers a
link to the page already being viewed. **Also suppressed for a viewer who
resolves no Guide audiences** — they would only be bounced to
`/about`, and offering the link there would hand them a route straight back to
the page that bounced them.

The flag is stamped on `request.state` by `get_or_create_user` and read as
`guide_hidden is not true`, so it **fails open**: a page that never reaches
that dependency still renders the link, and the route's redirect is what
actually decides. Failing closed would hide the Guide from operators on any
page that missed the stamp — a worse error, and a silent one.

**Every viewer's menu carries the link, under the same condition.** One
partial, `_partials/top_bar.html`, serves the operator pages and the
participant surfaces (`/me`, the review surface, `/results`, `/collation`)
alike, and `/about`, `/guide` and `/auth/me/debug` for everyone. A reviewer
or observer holding roster rows can reach `/guide`, so a menu that omits the
link leaves them no route to it from the pages they actually land on.
`tests/integration/test_guide_scaffold.py` asserts it in both directions.

**`/guide` is the canonical operator documentation.** Corrections belong here
and not in any parallel quickstart document.

**`Before you start` and `Getting help` are not sections of the Guide.** The
first belongs on `/about` (above), since a Guide reader has already signed in;
the second was one sentence pointing at the Validate page — a troubleshooting
tip rather than a section — and is the last bullet of
`Tips and troubleshooting`. `tests/integration/test_guide_scaffold.py` asserts
both in both directions: the card is absent from `/guide`, and the content is
present where it belongs.

Sections are declared with an audience in `app/web/views/_guide.py` and the
template renders only sections whose audience is visible. **The filter
narrows; it never admits everything.** `visible_audiences()` unions the
viewer's operator flag — taken from `require_operator`'s own predicate,
`is_operator or is_sys_admin`, rather than restated — with whatever roles are
disclosable to them, via `participants.disclosable_roles`. So an operator
sees the operator sections and not the role-addressed ones; a
reviewer sees `For reviewers`; someone who is both sees both sets.

**A viewer who resolves no audiences is redirected to `/about`** — never
shown everything as a fallback. A stranger seeing more of the Guide than any
role-holder does is backwards. The chrome also stops offering them the Guide
link. The audience contract and the full reasoning live in
`spec/audience_and_identity_model.md`.

**Setup templates.** The "Create and set up a session"
card offers `GET /templates/starter.zip` — a generic template for each roster
(reviewers, reviewees, relationships, observers) with derived headers and
one mock row each, for an operator to fill in *before*
creating the session and upload through Quick Setup. The link sits in the
paragraph that points at each Upload card's column list, since it is that
paragraph's worked example. What follows the link is the friendly-tag-label
detour: a screencap of the Reviewer tag labels editor, then a `.muted` line
carrying the consequence that is easiest to lose — **a bare tag header clears
the label a session already has**, because the header after the period is the
one place a label travels, in both directions. The scenario paragraph — the
tutorial groups and the `<Column>.<label>` suffixes it demonstrates — belongs
to the `Sample session` card instead, where the populated session it describes
actually is. Contract: `spec/csv_contracts.md` §5a.

**Sample session card.** A card between "Tips and
troubleshooting" and "For reviewers" — after the operator walkthrough, before
the role-addressed sections, because it is the optional "see it working first"
step rather than part of the sequence above it. It offers
`GET /templates/demo.zip` and numbered steps: create a disposable
session, attach every file in Quick Setup, set the default
instrument's assignment-rule pills on Instruments (the Workflow
card offers no Prepare until they are set — `spec/instruments.md`
§ *"Not set" pill safety gate*), Prepare, then look around a populated
session. A `.muted` line notes that everyone in it is fictional on
`@example.edu`, that the session should be archived when done, and that the
tag labels rename the session's tag columns as the setup templates do. The
same card also offers `GET /templates/full.zip` — the rosters at a realistic
class size (154 people, `reviewers.csv` and `reviewees.csv` only), for trying
the app at scale rather than walking through the six-student demo. The
card is **not** repeated on the lobby first-run card: that card is for someone
about to set up for real, and the sample session is a detour needing room to
explain. Contract: `spec/csv_contracts.md` §5a.

Whether `/guide` should be viewable **without signing in** is open:
`resolve_current_user` raises 401 today, so an anonymous Guide
would be this app's first unauthenticated surface, needing both a
`docs/security_posture.md` change and Easy Auth configured on the host.

## Out of scope / forward-looking notes

Recorded for visibility; **none are committed**. Capture additional ideas here as they surface so the taxonomy doesn't get redesigned to accommodate them later.

- **Central Control and Operations Panel** — a cross-session operator surface that aggregates run-state across all of an operator's sessions. Conceivable but ROI unclear, and P1 ("one session at a time") is stronger when the whole app respects it. Not on any segment plan.
- **Adjacent capabilities likely to land sooner:** shared operator permissions on a session, session duplication (sans response data), shared setup data between sessions (e.g. reusable reviewer rosters or instrument templates), session tagging / grouping. These compose with the Overview surface — none would force a redesign of the Setup / Control / Operations groupings.
- **Two-row chrome → single row.** The two-row layout is unlikely to collapse; the Operations row carries Assignments, Validate, Invitations, Responses and Extract data (`spec/operations_pages.md`). Recorded for completeness; not on any roadmap.
- **Cross-session System Admin** — see §6 above. Sits at Operator's Overview level (above any single session), with its own chrome distinct from the per-session two-row nav. Remaining cross-session admin (system-wide settings, multi-tenant config) is still forward-looking.

## Cross-references

- **`spec/audience_and_identity_model.md`** — audience definitions and customization boundaries. This file covers the operator audience.
- **`spec/visual_style_general.md`** — portable design system.
- **`spec/visual_style_rrw.md`** — Review-Robin chrome instantiation, including all visual specifics elided here.
- **`spec/architecture.md`** — domain entities and layering. Reads upstream of this file.
- **`spec/session_home.md`** — Session Home (Control Panel) functional spec, including layout + lifecycle display-label mapping.
- **`spec/workflow_card.md`** — Workflow card (the single persistent action card that renders on Session Home + every Operations-row page); per-state cascade, single-row button layout (≤ 4 visible buttons per state, each at 25% column width, inactive hidden), Prepare-then-Activate split + warnings detour.
- **`spec/quick_setup_card_spec.md`** — Quick Setup card on Session Home.
- **`spec/operations_pages.md`** — Invitations + Responses functional spec (reviewer-centric Invitations + reviewee-centric Responses; bulk-action affordances live on the Workflow card stepper).
- **`spec/reviewer-surface.md`** — reviewer-facing surface contracts (separate audience).
- **`spec/ui_elements.md`** — implementation catalogue mapping the canonical primitives to CSS classes and templates.
- **`spec/instruments.md`** — locked spec for the Instruments page.
