# Apply Desk as the host sees it

> **Built:** every page below, on the database, behind a real check of who may
> reach it. Exercises Diagnostics and System Status are scaffolds. Emails
> go where a server's mail clock is on ("The Messages page"). What is still sample data is listed at the top of
> `applydesk/spec/architecture.md`. A made exercise ("Ordinary exercises") is a row in the database like
> any other, and its gates reach the real Review Robin; a sample's are simulated
> ("The Evaluations page").

Apply Desk's contract with the Cordware host. The host's side is
`cordware/spec/host.md`; this file states only what Apply Desk adds. The
rulings behind it, cited here by number, are archived in
`applydesk/guide/archive/rulings_ad1_ad4.md`: a number says where a rule came from,
and the sentence here is the rule.

## The registry entry

| | |
|---|---|
| Registry name | `applydesk` |
| Mount path | `/applydesk` |
| Factory | `applydesk.main:create_app` |
| Logger prefix | `applydesk` |
| Landing-page title | `Apply Desk` |
| Icon | A white application sheet on a rose (`#be123c`) tile, running off the bottom-right, a tick cut in rose (author, 2026-11-02). The source is `applydesk/templates/applydesk/base.html`, copied to `cordware/web/app_icons.py` |

- The name is *Apply Desk*, two words, on every page, title and spec; the URL,
  the package and every identifier are `applydesk`. An older *ApplyDesk* in
  prose is corrected when its line is edited.
- The registry lists it second, after Review Robin and before
  Residential's two applications and Utilities: the landing page's
  order (author, 2026-11-13; `cordware/spec/host.md`).
- The factory is a zero-argument callable returning a new `FastAPI`
  application with no schema pages (`/docs`, `/redoc`,
  `/openapi.json`). It reads no setting and opens no database.

## Health

`GET /applydesk/health` returns `{"status": "ok"}`, route name
`applydesk_health`, with no sign-in, setting or database. Excluding it
from Easy Auth is a deployment step.

## Running alone

`CORDWARE_APPS=applydesk` starts with Apply Desk alone; an unset value
mounts it beside every other application. Its records are stamped
`application: applydesk` in the host's logs.

## The URL map

Paths are under `/applydesk`: operators under `/operator/exercises`,
participants under `/me`. `<id>` is an exercise's public ID, `<app>` an
application's, `<dossier>` a dossier's and `<gate>` a gate's key (`g1`…).
Every page is a `GET` (the `/me` posts are named above); the operator's are `applydesk/routes_operator.py`, the
participant's `applydesk/routes_me.py`, the Admins' (and the super-admin's)
`applydesk/routes_admin.py`, the account menu's `applydesk/routes_account.py`. The few `POST`s are named where they belong.

| Path | Page |
|---|---|
| `/health` | Health (above) |
| `/`, `/operator` | No page: they land by role (below) |
| `/about`, `/guide` | The account menu's *About* and *Guide* |
| `/operator/settings` | The account menu's *Settings*; 404 to a non-operator |
| `/operator/exercises` | The Operator Lobby: the exercises the viewer owns or operates, in two cards over one table |
| `/operator/exercises/archived` | The Archive: the archived exercises, each with *Restore* |
| `/operator/exercises/<id>` | Exercise Home: the timeline and Details |
| `…/<id>/process` | Process: stages, gates, outcomes, their rules, and which items email whom |
| `…/<id>/visibility` | Visibility: who sees what of a dossier; its post saves the whole grid ("The Visibility page") |
| `…/<id>/invitees` | Invitees: the Form's invite list; its tab shows only while the Form is for invitees |
| `…/<id>/form` | Form: the application form builder |
| `…/<id>/form/preview` | The form as an applicant sees it, in its own tab |
| `…/<id>/panels` | Panels: the exercise's rosters in one table |
| `…/<id>/emails` | Emails: every template the exercise owes |
| `…/<id>/dossiers` | Dossiers: a row per dossier, the exercise's control surface |
| `…/<id>/dossiers/<dossier>` | A dossier as the operator sees it; 404 for no such dossier |
| `…/<id>/dossiers/<dossier>/photos/<key>.jpg` | A picture on a dossier ("Photo answers"); 404 for a draft's or none |
| `…/<id>/evaluations` | Evaluations: each gate's state, progress and assignments |
| `…/<id>/evaluations/<gate>/pairs` | Post (JSON): one of the gate page's operations, saved at once ("The Evaluations page") |
| `…/<id>/evaluations/<gate>/rr` | Post (JSON): one step of the gate's Review Robin card, saved at once ("The Evaluations page") |
| `…/<id>/evaluations/<gate>/rr/answer` | Post (JSON): Review Robin's answer to a step the browser sent, recorded ("The Evaluations page") |
| `…/<id>/evaluations/<gate>` | A gate's pairs, a row each, read-only for a Draft exercise; 404 for no such gate or a removed gate's key. An old `gate_<n>` path redirects (302) to the gate it numbers now |
| `…/<id>/evaluations/<gate>/<kind>.csv` | One of the files a gate is sent with: `reviewers`, `reviewees`, `relationships` or `settings`; 404 for any other kind, a Draft exercise, or where the gate's page is |
| `…/<id>/messages` | Messages: the exercise's emails, and what is added to its timeline ("The Messages page") |
| `…/<id>/messages/timeline`, `…/<id>/messages/timeline/<entry>/down` | Posts: *Post* and *Take down* |
| `…/<id>/evaluations/<key>/mail` | Post: *Invite evaluators* and *Remind those not done*, shown and then sent |
| `…/<id>/messages/again` | Post: *Try ticked again* |
| `…/<id>/changes/email`, `…/<id>/changes/dismiss` | Posts: Home's *Email everyone concerned* and *Nothing to send* ("Changes for applicants") |
| `…/<id>/extract` | Extract data: the download cards |
| `…/<id>/extract/<file>` | One download (see Extract data, "The route") |
| `/admin/exercises` | Admin → Exercises Diagnostics: the exercises, a scaffold (Admins and the super-admin) |
| `/admin/exercises/<id>/manage` | Post: *Manage*, adopting the exercise first where the viewer holds no role, then opening Home |
| `/admin/operators` | Admin → Accounts Management: Workspace users and the Add card (Admins and the super-admin) |
| `/admin/operators/suggest` | The Add card's typeahead: JSON |
| `/admin/operators/admit`, `/admin/operators/bulk` | Posts: admit one pick; admit, revoke, promote or demote the ticked rows (promote and demote only for whoever may make Admins) |
| `/admin/system` | Admin → System Status: a scaffold |
| `/me` | The User Lobby |
| `/me/exercises/<id>` | An exercise as an applicant sees it: its timeline and *Apply* |
| `/me/exercises/<id>/applications` | Post: *Start an application* ("Applying") |
| `/me/exercises/<id>/applications/<app>` | The applicant's application; its post is *Save draft* and *Submit* |
| `/me/exercises/<id>/people` | *Select people*'s typeahead: JSON |
| `/me/exercises/<id>/applications/<app>/photos/<key>.jpg` | A picture the applicant's application holds ("Photo answers") |
| `/me/exercises/<id>/dossiers/<dossier>` | The dossier an evaluator opens |
| `/me/exercises/<id>/dossiers/<dossier>/photos/<key>.jpg` | A picture on that dossier, where its question is shown ("Photo answers") |

Any other page under an exercise is a 404; a browser asking for a page Apply Desk will not show gets a styled *Not found* page in Apply Desk's chrome, the same whether the page does not exist or the viewer may not open it, and a script's request keeps the plain answer. The `/me/exercises/<id>` pages
answer only for an exercise that shows on `/me` ("The User Lobby"), and the
exercise and application pages only to the people named there.

- **Public IDs** (`applydesk/ids.py`): 10 symbols from RRW's alphabet,
  `23456789abcdefghjkmnpqrstuvwxyz`, drawn at random. A path whose ID has
  any other shape, or names nothing, is a 404 before anything is read. A
  person's row ID (`ids.row_id`) is a whole number from 1 to 2³¹−1: out of
  range in a path it is a 422; a form's malformed one is never looked up
  (the post is refused, 400, unless it names a directory pick instead). So
  are a malformed revision on `/me`'s save (the Lobby panel's reads as a
  stale page), a Process date naming a timezone, and JSON holding text that
  is not valid Unicode or has a NUL.
- **The dossier**, what an evaluator opens, one per submitted application
  (`/me/exercises/<id>/dossiers/<dossier>`), is named by its own ID, never the
  application's, and shows only what the viewer's views name ("The Visibility page"). In a blind exercise it
  redacts the applicant's name and identifiers. A confidential gate does not: it
  hides names on its own page and files, and its evaluators' dossier still names
  the applicant. The page reads its sources as they stand at each view: a result
  pulled or an outcome decided since shows at the next load, where a view names
  it, and nothing is frozen when a gate is sent. It opens to the exercise's
  operators, who open every dossier (ruling 9), and to an evaluator paired
  with it at a gate in its window: from the gate's send until its results are
  in, i.e. the gate's state is *sent*, *opened*, *closed* or *detached*
  (`applydesk/evaluators.py`, `access`; the outcomes' *Past evaluators* view
  may reopen it read-only, "The Visibility page"). *Paired* is the gate's pairs
  as `stages.assignments` reads them, matched by address against the
  signed-in identity's UPN, mail and email, casefolded; an identity with none
  matches nothing. A draft application's dossier, a removed one and an exercise
  off `/me` answer 404. A *Create dossiers* dossier's page is titled by its
  entry, or its person where untitled (*A dossier* in a blind exercise), names
  its *Person*, and shows the fields its viewer's views name, then the same of
  its submitted application's answers, if it has one; with none, or a draft,
  the fields alone. Each evaluator's view, not an operator's, is audited as
  `dossier.viewed` (the dossier, the gates admitting it, the identity's
  addresses), once per render. The page's photos follow the same check ("Photo
  answers"). It and the applicant's own application page read the Form's
  questions (text blocks aside), the dossier only those its viewer's views name
  (a *Show only* question by its field alone), the applicant's page all, split
  by what any gate's view names, in the Form's order, with the answers Extract
  writes, *—* where there is none (`extract.form_answers`); the title is the
  page's heading alone. Each reads the version the application answers, not the
  live form ("The applicant's application").
- **The chrome** is the shared bar (`cordware/spec/header_chrome.md`): the app
  icon, the workspace's top line over *Apply Desk* (the app's name, as
  Review Robin's bar names Review Robin; author, 2026-11-13), a switcher of the
  *Operator Lobby* (`/operator/exercises`, operators only) and the *User
  Lobby* (`/me`) then *All applications*, the Light/Dark toggle and the
  account menu: under the name, a line reading *super admin* or *admin*, then
  in order *Settings* (operators only), *Admin* (Admins and the platform
  super-admin), *Guide*, *About* (operators also see `version …` after it), on
  a local run *Switch to …*, one per other account, and *Sign out*
  (`cordware/spec/header_chrome.md` §4). Each of the four carries
  `?return_to=` the page it was opened from and is hidden on its own page. The
  switch lands on `/me` for any other account and on `/operator` for the main
  account (`cordware.identity.fake_switches`' `lands`, passed by `web.py`),
  not on the page left. In Residential's applications the switch changes
  nothing shown yet. Each lobby's H1 and tab read its name, as Review Robin's
  do (author, 2026-11-13). An exercise's operator pages add Review Robin's chrome
  under a breadcrumb (ruling 14, segment AD1D): *Exercise Home*
  double-height on the left; a Setup row (Process, Visibility, Invitees while shown (segment AD2N), Form, Panels,
  Emails)
  and an Operations row (Dossiers, Evaluations, Messages, Extract data); and a
  status row of the exercise, its form, gates, outcomes, emails and
  applications.
- **Layout**: the operator's pages, `/operator/…`, take Review Robin's: a
  fixed 40 px left margin and up to 1400 px wide, desktop work surfaces.
  The participant's pages, `/me/…`, keep a centred column of 1232 px
  (author, 2026-11-13). The bar's icon sits 24 px under the browser's
  edge, and an exercise's breadcrumb just under the bar with no line
  between, as in Review Robin.
- **`/` and `/operator`** have no page of their own: they land an
  operator on the Operator Lobby and anyone else on the User Lobby, as
  Review Robin's do. An operator is the platform super-admin or someone
  on the operator list (`gate.is_operator`; an Admin is on it), whether or not
  they operate an exercise yet, so they can reach the Lobby to make one.
- **Who reaches what** (`applydesk/gate.py`; the target model, Owners and operators, is `applydesk/spec/permissions.md`). Anyone else, signed in or not,
  gets a 404 on a local run too, so a page does not say it exists.

  | Pages | Reached by |
  |---|---|
  | `/operator/…` | The platform super-admin, or someone on the operator list (Admins included) |
  | An exercise's pages, `/operator/exercises/<id>/…` | Whoever holds a current grant on that exercise, the super-admin and Admins included: one they hold none on, they adopt from Exercises Diagnostics |
  | `/admin/…` | Admins and the super-admin; an operator is not enough |
  | The landing, `/` and `/operator` | Any operator (so a deployed operator lands on the Lobby); anyone else signed in lands on the User Lobby (`gate.landing`) |
  | `/me`, `/me/exercises/<id>/…` except dossiers | Anyone signed in (`gate.signed_in`); each page then answers only the person it concerns ("The User Lobby") |
  | `/me/exercises/<id>/dossiers/<dossier>` and its photos | Anyone signed in, then the dossier's own check: the exercise's operators, or an evaluator paired with it at a gate in its window (`evaluators.access`; "The dossier"); anyone else 404 |
  | `/about`, `/guide` | Anyone signed in (`gate.signed_in`) |
  | `/operator/settings` | Operators only; anyone else a 404 |

  The switcher's *User Lobby* is offered to anyone signed in. A dossier's
  *View as evaluators see it* opens for the exercise's operators.

  Taking someone off the operator list ends their access at once and keeps
  their grants. The super-admin has no implicit reach to exercises: their
  reach is their grants, as anyone's. An unbound super-admin (a sign-in naming
  no tenant or object ID) reaches the Admin pages and the Lobby but no
  exercise, since adopting one needs a person.
- **The people** behind the check are bound by tenant and object ID, as
  Residential's are (`residentialapps/docs/residentialapps_email_identity_matching.md`):
  - A sign-in finds its person by (tenant, object ID). Failing that, a
    *pending* person, known only by address, whose address matches the UPN or
    the mail is bound. Failing that, a new person is made. A bound person's
    address is a snapshot and never matched again; only a pending person is
    matched by address.
  - Two different pending people matching one sign-in fail closed: neither is
    bound, and the new person has no access until the super-admin settles it.
  - A pending person has no access until bound. A person found in the
    directory is stored bound, so pending people are rare: an address the
    directory did not find.
  - A sign-in with no tenant or object ID cannot be bound and has no access
    (the super-admin excepted, who reaches the Admin pages and the Lobby but can
    make or adopt an exercise only once bound).
- **The account menu's pages** (`applydesk/routes_account.py`), each opening
  with *← Back to …*, named by where the menu was opened (`web.back_link`):
  *Operator Lobby*, *the exercise*, *Admin*, *User Lobby*, or *About*,
  *Guide* or *Settings* when opened from one another. A `return_to` that is
  not a whole Apply Desk page path (off-host, with a query or fragment, or
  unrecognized) falls back to the viewer's lobby.
  - **`/about`**: a card saying what Apply Desk is, `version …` (`APPLYDESK_VERSION`,
    else `APP_VERSION`, else `dev`) and an *Access* card.
  - **`/guide`**: a placeholder card; the Guide is not written.
  - **`/operator/settings`**: a placeholder card naming what it will hold, an
    operator's defaults for a new exercise's help contact and time zone; nothing
    is stored.
- **Admin** (`/admin/…`): the pages of Admins and the super-admin, laid out as Review Robin's
  Admin and reached, as it is, from the account menu's *Admin* (which opens
  *Accounts Management*), not the switcher. Every page has *← Back*, the
  *Admin* heading and one tab strip (`admin/_tabs.html`): *Exercises
  Diagnostics*, *Accounts Management*, *System Status*. *Back* returns to the
  page *Admin* was opened from (`return_to`, which every tab and redirect
  carries): a page path alone, never a query, fragment or dot segment, and an
  Apply Desk page; else *Back to Operator Lobby*.
  - **Exercises Diagnostics** and **System Status** are scaffolds: static
    copy and layout, no data wired but the Owners. Exercises Diagnostics lists
    the ordinary exercises and the samples (columns *Exercise*, *Exercise code*, *Owners*,
    *Opens*, *Applications close*, *Timezone*, *State*), with *Manage*, and
    *Outbox* and *Audit log*, disabled with a title saying each is not built
    yet. *Opens* and *Applications close* read the form's window from the
    timeline (`stages.opens_text`, `closes_text`), *—* where none is set.
    *Owners* is every current Owner on record, comma-separated
    (`operators.owner_labels`), each named as pages name a person; *—* where
    there is none, as before the local seed has run.
  - ***Manage*** is a plain link to the exercise's Home where the viewer
    owns or operates it. Where they hold no role it is a post
    (`/admin/exercises/<id>/manage`) that asks first, saying they will become
    an Owner, adopts the exercise (`operators.adopt`) and opens Home. A refusal
    redirects back with a status line chosen by key (`said`): `not_loaded` for
    an exercise with no database row (a sample not yet seeded: load the samples
    with `python -m applydesk.seed --samples`), `not_admin` for a viewer who cannot adopt
    (not an Admin or super-admin, or with no person row), `changed` for a lost
    race. A localhost run needs the seed for anyone to reach the samples, the
    super-admin included.
- **Admin → Accounts Management** (`/admin/operators`): who may operate, and
  who is an Admin. Admins and the super-admin admit and revoke operators; only
  whoever may make Admins (the super-admin, or any Admin when no super-admin is
  configured) promotes and demotes. Only
  someone on the operator list may make an exercise, be added as an
  exercise's operator or take its ownership. The page has:
  - Side by side, an *Add an operator* card and an *Accounts Overview* card
    (counts: operators, *not yet signed in* by `first_signed_in_at`, revoked).
  - *Add an operator*: one *Name or email* box, as Review Robin's *Invite by
    email*, with *Cancel* and *Add* on the row below and no *Search* button
    or results table. From 2 characters it offers matches as one types
    (`/admin/operators/suggest`, JSON, never cached): at most 20 of each
    kind, people on record first (*On record*), then the directory
    (*Directory*; Graph on the searcher's delegated token, the fake
    directory on a local run). People already on the list are left out
    before the limit, and so are their directory entries, so they cannot
    crowd the offers out; a directory person already on record by object ID,
    or by a pending address, is not offered twice. Each offer's label,
    "Name <address>", is unique: repeats are numbered, because the box finds
    a pick by its label. When the directory does not answer, the box says so
    and offers people on record only.
  - *Add* is live only for a pick and posts the pick, never the typed text;
    *Cancel* clears the box. A post with no pick is refused with a status
    line saying to pick someone from the suggestions (`said=pick`).
  - *Admit* on a directory pick looks the account up again by address,
    matches its object ID and stores it bound in the searcher's tenant;
    nothing about the person is taken from the form. A sign-in naming no
    tenant refuses it.
  - *Workspace users*: everyone on record, as Review Robin's table. Above it,
    two panes: the title and *Show:* chips on the left; *Exercise role* and a
    *Search:* box (email or name), with *Clear* (when a role or search is
    set) and *Search*, on the right. Seven columns: a checkbox, *Email*,
    *Name*, *Unit*, *First sign-in*, *Operator*, *Admin*. Empty, the table
    says nothing matches.
  - **Chips**, each with its count; every person is under exactly one, the
    first that applies: *Admins* (Admins, and the super-admin's own row), *Operators* (on the list
    and not revoked), *No role* (neither, but ever admitted, ever granted an
    exercise, or ever the actor of an audit event), *Unused* (none of that,
    an application is not history, so an applicant with none of the
    above is here).
    *Operators* and *Admins* are on by default. A chip is a checkbox label
    that submits the filter form without script. Counts take the role and
    the search but not the chips.
  - **`show`** is the chips on: absent altogether means the defaults; present
    but empty means none; an unknown value is ignored.
  - **Exercise role**: *Any*, *Owner of an exercise*, *Operator of an
    exercise* (a current grant, the Owner included), *No exercise* (no
    current grant).
  - *First sign-in* is `first_signed_in_at`, the date of the person's first
    sign-in (a directory pick is bound without one); else *Not yet signed
    in*. *Unit* shows the workspace's top line as a default pill for an
    operator, else blank. *Admin* shows *Super-admin* for a super-admin's row,
    *Admin* for an Admin, else *no*.
  - The signed-in viewer's own row is marked *(self)* in place of its
    checkbox and is never tickable. With no person row they are a row of
    their own, first, shown under *Admins* when it matches the role (*Any* or
    *No exercise*) and the search. Their *Operator* reads *yes*, listed or
    not, titled *The super-admin may operate, as every Admin may*, and their
    *Unit* the workspace default.
  - **The bulk bar**: *Admit* and *Revoke* act on every ticked row, live once
    one is ticked; *Revoke* asks first. *Promote to Admin* and *Demote from
    Admin* sit beside them, shown only to whoever may make Admins; *Demote
    from Admin* asks first. The header box ticks every row shown.
    The post (`/admin/operators/bulk`) runs each person once, in ID order,
    through `allowlist.BULK_ACTIONS` (`operators.admit`, `revoke`, `promote`,
    `demote`), audited there, in one transaction. A refusal (already so, not
    listed, gone; for *Revoke*, an Admin; for *Promote*, someone not yet signed
    in or a super-admin's row; for *Demote*, a non-Admin, the last Admin or a
    super-admin's row) or the viewer's own row skips that person, not the
    batch. The guards are `applydesk/spec/permissions.md` §8. Nothing ticked is refused
    (`said=none_ticked`); more than 1,000 is refused (`said=too_many`). The
    redirect keeps the chips, role and search.
  - A change that loses a race with another (a unique clash, or a busy
    SQLite file on a local run) says the list changed and to check it.
  - The status line is chosen by a key (`said`), never by text from the URL.
    The one exception is the bulk line, built from the redirect's `done`
    (`admit`, `revoke`, `promote` or `demote`) and its counts, changed and skipped, which are read
    as bounded whole numbers: it says what changed and how many were skipped,
    and no other text from the URL reaches the page.
- **An exercise's *Owners and operators* card**, on Home under Details: each
  current operator, Owners first and marked *Owner*, the rest *Operator*; a
  pending person carries *Not yet signed in*, and the viewer's own row *(you)*.
  - **Owner rules.** Every exercise has one or more Owners, each one of its
    operators. Whoever makes an exercise is its Owner; an Admin or the
    super-admin who adopts it becomes another. Other operators do
    everything on the exercise; only an Owner adds and removes operators,
    makes Owners and transfers ownership. The moves, and the rule that an
    exercise keeps an Owner who can act, are
    `applydesk/spec/permissions.md` §3 and §8. A person made an Owner or
    transferred to must be on the operator list. Adding someone already an
    operator, or yourself, is refused; re-adding a removed operator restores
    them.
  - **For an Owner**: *Add operator* opens a
    *Name or email, on the operator list* search over the operator list only
    (no directory; current operators left out), each hit with *Add*. On
    another operator's row: *Make Owner* (Secondary), *Transfer ownership*
    (Outline-amber) and *Remove* (Destructive); on another Owner's: *Make
    operator* (Secondary); on their own: *Step down to operator*
    (Secondary), or, while they are the only Owner who can act, a note saying
    to make another Owner or transfer first. *Transfer ownership*, *Remove*
    and *Leave* ask first.
  - **For an operator** the card is read-only except *Leave* (Destructive),
    on their own row, which returns them to the Lobby; it says only Owners
    change who.
  - Each move posts to its own route under
    `/operator/exercises/{id}/operators/{person_id}/` (`owner`, `make-owner`,
    `demote`, `step-down`, `leave`, `remove`;
    `routes_operator.operators_*`), `owner` being *Transfer ownership*. The
    result is a status line chosen by key (`routes_operator.OPS_SAID`), never
    text from the URL. An archived or closed exercise refuses every move.
  - An exercise with no row in the database (a sample not yet seeded) shows no
    operators and says so; a localhost run loads it with
    `python -m applydesk.seed --samples`.
  - A change that loses a race with another is refused and says to look
    again.

## One look across pages

Apply Desk's pages share Review Robin's look and vocabulary (`spec/ui_elements.md`),
so the two read as one family; they need not match exactly, and a difference is
stated here.

- **One state-to-tone map** (`applydesk/tones.py`) colors every chip, so no
  page names a state in another color, Home's outcome rows included. Amber: Draft, Not ready, Withdrawn,
  Pending. Info: Published, Open, Ready, Sent. Green: Completed, Results in,
  Submitted, Entered, Released, Done. Red: Overdue, Closed. Grey: Archived,
  Detached, Next, Not entered. Chips are uppercase, an outline marking a
  clickable one; a panel's name chip is no exception. A field's type summary
  is muted text, not a chip.
- **A gate** is named `Gate N · label` wherever it is listed or chosen (Home's
  timeline rows too), an outcome `Outcome N · label`.
- **An evaluator** is a person who evaluates at a gate, on every page, the
  operator's and the applicant's. *Reviewers* and *reviewees* appear only as the
  names of Review Robin's files, but for a release's line, which still reads
  *to applicants and reviewers* (to be changed).
- **Toggles** share one shape: rounded sides at one height, `--tog-h`, for a pill
  (`.pn-show`), a segmented choice (`.seg`) and a switch (`.tl-switch`,
  `.theme-toggle`) alike. An on/off toggle in a row of buttons, as *All* among a
  source's controls, keeps the button's shape (`.btn-toggle`).
- **Controls.** Among a form's or toolbar's choices, where several may be chosen
  each is a `.pn-show` pill, and where one is, a `.seg` control or a menu; a
  table's ticks are checkboxes. A lone on/off setting in a form is a
  native checkbox: *Required* and *Released* are checkboxes, not pills. An add
  button reads `+Noun` in a builder (*+Panel*, *+Question*),
  *Add new* in a table's toolbar. Creating a panel is *+Panel*, Secondary,
  wherever it is made. CSV files are *Upload CSV* and *Download CSV*, both
  Secondary. A cross-page link reads `Verb on Page →` (*Open Gate 2 →*,
  *Review Robin card →*, *Pairs (n) →*); `↓` jumps within a page.
- **Every *find people* box looks and works alike** (author, 2026-11-29):
  Process's Panel and Create dossiers' add, Panels' members, the Form's
  invite list, and the applicant's *Select people*. One box (`.tokens`)
  takes a name or an address; suggestions come as one types; each person
  picked becomes a pill (`.token`) with ×, and Backspace in an empty box
  takes the last pill back. A new box of this kind follows the same.
- **No citations on a page.** A page's copy carries no ruling, segment, AD
  or gate citation. A control not built yet is disabled and its title says
  *… is not built yet* (*Filtering is not built yet*), never *comes with AD4*.
- **Buttons** take Review Robin's roles and hovers (`spec/ui_elements.md` §6):
  each of Primary, Secondary, Outline-amber and Destructive has its own hover,
  none while disabled. Primary comes first in its row, but after *Discard changes*, and is kept for the page's
  one affirmative act; a page's *Save* is Secondary, but for Manage panels'
  (Visibility's is still Primary, to be changed). A disabled Primary also takes Secondary's colors, so a
  step not yet open never reads as the one to press (the author's browser
  check, 2026-12-14). A page context never reshapes `.btn`. A small button is
  `.btn-short` (`spec/ui_elements.md`); the two exceptions are a field and its
  button side by side, which meet at 40px, and Process's one-glyph source
  buttons (▲ ▼ + × All), which keep `.btn`'s 38px and trim only their sides.
- **Counts** read `Showing N of M <noun>` (*dossiers*, *pairs*), as Review
  Robin's, a page's range as `Showing a–b of M pairs`.
- **An intro** (`pc-intro`, muted) sits under the h1 of every operator section
  page and says what the page is.
- **Empty states.** An operator page with nothing to show draws one block
  (`_empty.html`): a title, one line saying why and a link to the page that
  fixes it. A control over nothing is disabled with the reason in its title,
  and keeps its place, so the page does not reflow when data arrives.
- **Locks.** One pattern on Details and Dossiers: *Discard
  changes*, then *Lock*, with one unsaved note. The gate page has none:
  each of its operations saves at once ("The Evaluations page"). Where a whole page or card is locked the reason shows as a
  line; one blocked control is disabled with the reason in its title.
- **The unsaved marker** is one class, `.fb-unsaved` (amber, 13px, weight 600),
  on every page: its text is *Unsaved changes*, or Dossiers' change count, or
  Panels' per-panel *not saved yet* notes.
- **Tables** (Dossiers, Evaluations' pairs, the lobby, Panels) take Review
  Robin's (`spec/ui_elements.md` §7): row borders in `--border-default`, a muted
  header band with `↕` badges, a muted row hover (a table of filled cells, as
  Dossiers', hovers its cells); no sticky header. A click on a header cycles
  its column up, down and off, and shift-click adds it to a cascade (`1↑`,
  `2↓`), as Review Robin's.
- **Dates** are worded by `applydesk/clock.py`, and no page words one itself.
  Applicant pages and a dated context keep friendly dates: `short` (*4 Dec*)
  and `span`, a range with its year said once (*1–30 Sep 2026*, *1 Sep – 4 Dec
  2026*), and print a stored moment as *4 Dec 2026, 09:12* in the exercise's own
  timezone (`day_and_time`). Operator pages print a stored moment as `YYYY-MM-DD HH:MM` in the
  exercise's own timezone (`stamp`), and a stored moment's day (an
  application's, a release's, a decision's, a listed person's) in the same
  timezone (`applications.day`, `clock.short_at`); a release's set time and
  the times under *Earlier results* read as applicant pages' do
  (`day_and_time`). Today is the wall clock's in the
  exercise's timezone (`sample_data.today`); a sample exercise's is a fixed day
  (`clock.FROZEN`), since its stages are dated around it.

## The lobbies and the applicant's application

- **The Operator Lobby** (`applydesk/templates/applydesk/operator/exercises.html`,
  `routes_operator.exercises`), laid out as Review Robin's Sessions lobby: two
  cards over one table of the exercises the viewer owns or operates (the
  super-admin and Admins included; the others are on Exercises Diagnostics),
  newest *Created* first by default (`sample_data.newest_first`). One not
  recorded goes last. The rows come from the database: an archived or deleted
  exercise is not in the Lobby.
  - **Cards.** *Exercises*: a chip for the total, then one per status in
    `locks.STATUS_ORDER` but Archived, whose count is the Archive's
    (`locks.status_counts`, empty ones kept, so the chips add up to the total), then *Show exercises tagged with:* the tags shown
    (`sample_data.all_tags`), *OR* and *Clear*. *Filter*: a box (name, code
    or tag), *Clear*, *New exercise* (Primary; opens the name form, "Ordinary exercises")
    and *Go to Archive* (the Archive, below).
  - **Columns**, in order: *Exercise* (its name, linking Home), *Exercise
    code* (the exercise's ID, muted, while none is set; on Admin's table and Details too), *Your
    role*, *Created*, *Timezone*, *Status*, *Tags*, and a tick box. Every
    column but *Tags* and the tick sorts; *Created* carries the descending
    arrow by default.
    - *Created* is `YYYY-MM-DD HH:MM` in the exercise's own timezone
      (`sample_data.created_label`, `clock.stamp`); the stamp holds its UTC
      offset, so it follows a timezone Details sets.
    - *Timezone* is a chip of the offset now (`GMT+8`, `GMT+5:30`, `GMT`),
      the zone's name as its title (`sample_data.utc_offset`).
    - *Status* is the state chip (`locks.exercise_status`) over *Stage N of
      M*, then ` · <stage name>` when the stage has one
      (`workflow.stage_position`); omitted when the exercise has no stages. N
      is the number of the stage holding the next step, or the last once
      every step is done; M counts the exercise's stages.
    - *Your role* is an *Owner* or *Operator* chip for the viewer on that
      exercise (`gate.owns`); it sorts Owner first, then Operator (`role`,
      `applydesk/lobby.py`). The exercise's Owners are named on Home's
      *Owners and operators* card.
    - *Tags* are the exercise's stored tags (*No tags* when none).
  - **The tick panel**, Review Robin's. Ticked rows are highlighted and one
    panel sits under the most recently ticked row still ticked; unticking
    every row closes it. The header box ticks every row shown and shows a dash
    when only some are ticked.
    - **One row ticked**: *Name*, *Exercise code* and *Tags* (filled from the
      row), *Yes, delete*, *Archive after purging* with Applications,
      Dossiers and Audit log (disabled: purging is not built); buttons
      *Save*, *Cancel*, *Duplicate*, *Duplicate settings only*, *Purge and
      archive* (Outline-amber), *Delete* (Destructive). There is no deadline field: an exercise's dates
      are its stages', set on Process.
    - **Several**: *Tags*, the same delete and purge controls; buttons
      *Cancel*, *Unselect others*, *Unselect all*, *All tags to all*, *Remove
      from all*, *Purge and archive all*, *Delete all*.
    - ***Cancel*** unticks the row the panel sits under, so the panel moves
      back to the row ticked before it (the tick order is kept). *Unselect
      others* keeps only that row ticked; *Unselect all* unticks every row.
  - **Sorting, tags and the filter** ride the query string (`sort`, `dir`,
    `tag`, `any`, `q`; `applydesk/lobby.py`), so a reload or a shared link
    keeps them. A header sorts by its column, ascending (*Created*: newest
    first), and again the other way; a row with no value in the sorted column goes last either way, ties keeping
    *Created*, newest first. Each `tag` chip narrows to exercises carrying
    every chosen tag; *OR* (`any=1`) shows those carrying any. The filter
    keeps exercises whose name, code or a tag contains the text, ignoring
    case. The filter's *Clear* drops the text, the chips' *Clear* every
    chosen tag, and a chip pressed again drops its tag.
    An unknown value is ignored, never echoed. A panel post returns to the
    Lobby with the query kept.
  - **The panel posts** to `/operator/exercises/panel` (`routes_operator.exercises_panel`):
    a same-site form post of at most `web.MAX_BODY`; it ends on the
    Lobby with a status line chosen by key (`routes_operator.SAID`). Every
    ticked exercise must be one the viewer operates, and at most 500
    (`routes_operator.MOST_TICKED`) are taken.
    - *Save* (one row): name, code and tags, revision-guarded: the Lobby
      names the revision each row was drawn at, and a save over a newer one
      is refused and saves nothing. The name is 1–200 characters and the code
      at most 40, held by no other live exercise, ignoring case; a blank
      code stores none. A published exercise's code is fixed here as on
      Details (G2): the panel shows it read-only and the server refuses a
      change, while its name and tags still save.
    - *All tags to all* and *Remove from all* (several rows): the typed tags
      added to, or taken from, each ticked exercise; an exercise that would
      pass 20 tags refuses the lot.
    - *Duplicate settings only*: a new Draft exercise with the source's
      settings and tags, named *Copy of <name>* with no code, its Owner the
      viewer. It is made as *New exercise* makes one (`exercises.make`: the
      same refusals and the same cap, "Ordinary exercises"), and lands on its
      Home. *Duplicate*, which would copy
      the whole setup, stays disabled until its own segment builds it
      (`applydesk/guide/todo_master.md`).
    - *Purge and archive* **archives, and deletes the pictures** (below);
      purging anything else is to build after AD7, so the Archive after
      purging boxes stay disabled and the button's title says so.
    - **A published exercise is closed before it is archived** ("Exercise
      Home"); a draft is archived directly. While a ticked row is published and
      not closed the button is off and a note names it, and the server refuses
      the lot, naming up to five.
    - **Archiving deletes the applications' pictures and scans at once, for
      good** (ruling 85; segment AD3, R9). With any held, the button first asks
      in the panel: how many, how large together, that *Restore* does not bring
      them back, and a tick, *Delete the n pictures*. The post carries that
      number, and one that is not what the exercises now hold is refused,
      deleting nothing. With none held it does not ask.
    - *Delete* asks first: it is off until *Yes, delete* is ticked, which
      changing the ticked rows clears, and the server refuses one without it
      (*Not deleted*). The exercise leaves every page, and its row, grants and
      audit trail stay. **Its applications' pictures and scans are deleted for
      good**, asked and checked as an archive's are (the author, 2026-12-31);
      nothing else is hard-deleted. It need not be closed first.
    - *Archive*, *Restore* and *Delete* are Owner-only
      (`applydesk/spec/permissions.md` §3): the server refuses an operator,
      saying so, and does nothing for any of a ticked set when one is refused.
      The panel disables *Purge and archive* and *Delete* (and their *all*
      forms) while a ticked row is one the viewer only operates, and a note
      names those exercises; the server's refusal stands whatever the page
      shows.
    - Each change is audited (`applydesk/spec/architecture.md` "Audit").
  - **The Archive** (`/operator/exercises/archived`,
    `routes_operator.exercises_archived`): the archived exercises the viewer
    operates, newest archived first, as the Lobby's table, with *Your role* and an *Archived* column (the
    moment, `clock.stamp`, the fixed sort) and a *Restore* button on each row, filtered by
    tag and text as the Lobby. *Restore* posts to
    `/operator/exercises/archived/restore`, an Owner's: it returns the
    exercise to the Lobby as it was, closed if it was closed and without its
    deleted pictures, unless another live exercise has taken its code
    since, when it is refused saying so and the exercise stays archived. An
    archived exercise frees its code. With none archived the page says an
    Owner archives one from the Lobby's panel.
  - **An archived exercise is read-only** until restored (the author,
    2026-11-22), as Review Robin's archived sessions are. Its pages open, and
    Home says it is archived, linking to the Archive, with Details' *Unlock*
    and the *Owners and operators* buttons disabled, *Add operator* included. Every post to its pages is refused with a 409 by the operator
    router's gate (`gate.require_exercise_operator`); a form sent from a page
    left open gets a *Not saved* page saying why, linking Exercise Home. The Lobby panel's
    *Save* and tag actions refuse it too. Review Robin also offers *Delete*
    on its archived page; Apply Desk deletes only from the Lobby, so an
    archived exercise is restored before it is deleted.
  - **Still inert**, each disabled with a "… is not built yet" title or one
    saying what it waits for: *Duplicate* and the purge boxes (above).
    *Cancel*, *Unselect others* and *Unselect all* only untick rows in the
    browser. *New exercise*, the tick boxes and the panel's opening work.
- **Ordinary exercises.** Every live `exercise` row that is not a sample
  (`sample_data.is_sample`, `SAMPLE_IDS`) is an ordinary exercise, however it
  was made. An operator sets one up end to end: every page of it saves to
  the database, as any exercise's (Details; "The Process page"; "The Panels
  page"; "The Form page"; "The Emails page"). A sample stays a fixed fixture, and `sample_data.sample` reads one with no
  database read.
  - **Making.** *New exercise* opens a form asking for a name (1–200
    characters); *Create* makes a blank Draft and lands on its Home.
    *Duplicate settings only* makes one too. Both go through
    `exercises.make`, which makes the row and its Owner, the viewer, in one
    transaction. A refusal returns to the Lobby saying why, by key
    (`exercises.MAKE_REFUSALS`): `name_needed`, `name_long`, `not_listed` (the
    viewer is not on the operator list, or not bindable: nothing is made) and
    `full`. The super-admin needs no list membership, only a person row, and
    is the Owner. The Lobby's status line shows only its own messages: the
    redirect carries a key (`routes_operator.SAID`), never the text, so a link
    cannot put words on the page.
  - **The cap.** A person may hold at most 50 live exercises of their making
    (`exercises.MOST_MADE`): archived and deleted ones, and the samples, do
    not count. The allowlist is checked before the cap. The count is taken
    under `FOR NO KEY UPDATE` on the person's row, so two makes at once cannot
    both pass.
  - **What one reads.** `exercises.from_row` builds it: a blank Draft named
    by its row (*Untitled exercise* when the name is NULL), its *Created* the
    row's `created_at`, no code, no tags, one blank stage (ruling 83), a blank
    form and blank emails (every template *Owed*), no applications, so
    Dossiers and Evaluations show their empty states. `sample_data.exercise`
    and `exercises()` return a sample, else an ordinary exercise's row;
    `exercises()` lists the ordinary ones newest first, then the samples.
    Stored settings overlay it as they do a sample's. Its first change marks
    its revision recorded; it is not recorded as a sample.
  - **Who sees one.** The grant gate decides ("The Lobbies" above;
    `applydesk/spec/permissions.md` §3), so a co-operator sees it.   - **Deleting.** *Delete* on the Lobby's panel (above) is the only way, and
    an Owner's alone: the row and its grants stay, its pictures go for good, and its code is free again.
    There is no second route and no exception for the person who made it.
  - **A save** is a same-site JSON post (403 for another site, 415 for
    non-JSON, 400 for malformed JSON) of at most `web.MAX_BODY` (256 KiB; 413
    past it). The page says *Saved.* or the reason it was refused, and a
    saved page's *Unsaved changes* marker clears. A page edited while its
    save was on the way stays unsaved. Shapes are checked, not the plan: what
    a page flags itself (dates out of order, weights not adding up) is kept as
    left and flagged again; only what has no shape to be kept in is refused.
    The Setup pages' save script is `_page_save_js.html`.
  - **Details** (*Lock*, to `…/details`) saves to the database for every
    exercise ("Details").
  - **Form** (to `…/form`, `applydeskFormSnapshot`): at most 200 cards, a
    title of at most 200 characters, a description of at most 4,000; each
    card of a known kind, a field of a type offered, its text within its
    length, its toggles true or false, and a question choosing from a panel
    the exercise has (blank reads *Institution-wide*); a refusal names the
    card's number. A new form is empty (one blank question), not the
    sample's. `sample_data.form_cards` and `form_heading` read it back.
  - **Process**, **Panels** and **Emails** save to the database for every
    exercise, a panel made with *+New panel…* on Form or Process with the
    save that names it; their checks are in "The Process page", "The Panels
    page" and "The Emails page".
  - **Reload.** A save that keys something anew (a panel) reloads the page
    so it holds the keys kept, and says it saved once back.
- **The User Lobby** (`applydesk/templates/applydesk/me/home.html`) is the
  signed-in person's: `/me` reads the viewer (`participant.signed_in`, which
  binds the identity to a person as the operator pages do, `people.resolve`),
  never a fixed sample. The super-admin sees their own, as anyone does. It is
  one card holding one table, a row per exercise the person takes part in;
  `applydesk/me_lobby.py` builds the rows and the template draws them.
  - **Who has a row.** An exercise that shows on `/me` and that invites the
    person (the invite list, or a dossier made for them by Create dossiers),
    or where they hold an application, a draft or withdrawn one included. An
    open call (*Anyone signed in*) is listed only once the person starts an
    application there; until then they reach it by the link its organizers
    sent. A person no longer admitted (invitation removed, entry retired)
    keeps the row while they hold an application there, and loses it without
    one. Nobody else's applications, and no deleted or archived exercise,
    ever appear.
  - **Columns.** *Exercise*, the name linking `/me/exercises/<id>`; *Current
    stage*; *My participation*. On a phone each row stacks, its cells
    labelled. There are no sort or filter controls.
  - **Current stage.** The stage under way, in bold, with *Closes <day>*.
    Before the first stage or in a gap between two, the next stage, with
    *Opens <day>*. After the last, the last, with *Closed <day>*. An Outcome,
    a milestone, reads *On <day>* in each case. The form's
    stage is judged on the form's window, its stage's dates. An
    exercise with no dated stage reads its form's stage, else *Not started*,
    with no line; a closed exercise reads *Exercise closed*, with no line. The day is
    the exercise page timeline's.
  - **My participation**, a pill per form the person answers, each linking:
    - Titled as the published form (*Application form* where it has no title),
      and numbered in the order the applications were started when there are
      several, the offered next one last; one form carries no number. The
      state follows the label (*Draft*, *Submitted*, and the rest of an
      application's states), the pill taking that state's chip color.
    - An application's pill links its page
      (`/me/exercises/<id>/applications/<app>`).
    - *Start*, outlined, is offered for the next form while the form takes
      applications (`submissions.start_refusal`), the person holds no draft,
      and their live applications are fewer than *Max dossiers per person*; for a
      person with dossiers, while one of theirs is free, whatever draft they
      hold ("Applying"). It links the exercise page, where *Start an application* posts; the lobby
      posts nothing.
    - An invited person with no application reads *Not open yet* (the form was
      never opened on Home, there is no published form, or their dossiers are not
      made yet; an open time still
      ahead does not hold it shut) or *Closed*, linking the exercise page.
    - A withdrawn application keeps its pill and frees its place for the
      offered next form.
  - **Order.** Newest-created exercise first, so an operator's edit never
    moves a row.
  - **Empty.** A person with no row sees who they are signed in as and *Nothing
    is listed for you yet: an exercise shows here once you are invited to
    apply, once you start an application, or once you are asked to evaluate.*,
    with *Answering an open call? Use the link its organizers sent you.*
  - **An evaluator's row.** An exercise on `/me` where the person is paired
    at a gate in its window, or was paired at a gate whose results are in and
    whose dossiers a released outcome reopens to them (`evaluators.counts`), is
    listed even with no application of theirs. Its *My participation* carries a
    pill with the number of distinct dossiers they may open (one paired at
    several gates counts once), linking the exercise page: *Dossiers to review*
    while any gate is in its window, else *Dossiers reviewed*.

  An exercise shows on `/me` (`participant.on_me`) by its state
  (Published, Completed, Closed) for a sample, and by `locks.exercise_status`
  for one made with *New exercise*; never one with `archived_at` set.
  `/me` is open to anyone signed in (`gate.signed_in`). The exercise page
  (`/me/exercises/<id>`) answers anyone its Form admits (`eligibility.may_apply`,
  so an open call answers anyone signed in, listed or not), who has an
  application there (`participant.may_see`), or who is paired with a dossier at
  a gate in its window or reopened to them after it (`evaluators.listed`);
  anyone else has a 404. An
  evaluator so admitted reaches the page and its card below, not the Form's
  start or the people search, which stay the Form's own checks.
  - **The *Dossiers to review* card**, on that page and the evaluator's alone: a
    table per gate (headed by its label, *Gate N* when it has none, and how
    many; `evaluators.tables`) of the dossiers the person may open now: *Name*,
    the link to the dossier's page, *Email* and *Dossier ID*; in a blind
    exercise the ID alone, as the link. It opens by name, or by ID where
    blind; each header sorts, and again reverses. Past ten dossiers it has a
    *Search* over those columns, and about a dozen rows show at a time. On a
    phone the email and ID go under the name. A gate out of its window
    drops off, unless a released outcome reopens its dossiers to them (the
    past evaluator, "The Visibility page"): those gates follow, after a line
    saying they open again read-only, and with none in its window the card is
    headed *Dossiers you reviewed*. Such a gate's table has a column for each
    outcome after it that is released to evaluators, by the outcome's name:
    the value decided, or *—* where there is none; a long table filters by
    it. An outcome released to applicants alone, or still to open, has no
    column (author, 2027-01-02). The application page answers only its own applicant
  (`participant.owns`); anyone else, the super-admin included, has a 404.
- **The applicant's application**
  (`applydesk/templates/applydesk/me/application.html`): the crumb *User
  Lobby / exercise / <name>*; the page's title and heading, its name, with
  its state. An application's name on its applicant's pages
  (`me_lobby.names`; author, 2026-12-30) is *Application 1*, *Application 2*
  and so on, in the order the person started them there, a single one
  included. A User Lobby pill goes by the form's title ("The User Lobby").
  - **Read**: *Shown to evaluators* and *Not shown to evaluators*, each a
    card of the questions with the answers as one fact list, *—* where there
    is none and *None* for a card with no question; the split is what any
    gate's view names (`visibility_grid.evaluators_split`; before the views are
    first saved, the seed). A *Pre-fill, editable* answer whose field a view
    names counts as shown here, as evaluators read it in the field. *Your
    results* (`results.mine`), a card likewise, once an outcome is
    released to applicants. *From the evaluation* lists what the current
    *Candidates* view names of gates' results and entries and outcomes'
    reasons, over the released outcomes decided for them
    (`visibility_grid.candidate_view`); the card is absent when it names none.
    The questions are the version the application answers
    (`applications.answered_form`: its `form_version_id`'s, as published), else
    the live form's for one that names none (a sample's). The answers are the
    applicant's stored ones (its row's `answers`, by question key), the
    sample's derived ones (`sample_data.answers`) only for an application
    holding none; Extract and Dossiers' form conditions read the same
    (`extract.form_answers`).
  - **Edit**: a draft that its applicant may save now (see "Applying") is the
    form in place of the two cards, in two of the page's three columns
    (`hm-grid ap-grid`; the third is kept for a card to come).
  - Below: a draft with the form *Closed* says *Applications closed on <when>*
    (*Applications closed* with no time on record; `workflow.form_closed`: when
    an operator closed it, else its stage's end); a
    submitted application's *Withdraw* (Outline-amber)
    until a gate holding its dossier completes, then *You can no longer
    withdraw: your application has gone to <gate>*
    (`workflow.withdrawal_closed_by`). In a closed exercise one line says instead
    that it is closed and what can no longer be done.

- **Applying** (`applydesk/submissions.py`; the routes are `routes_me.py`'s).
  - **Start.** The exercise page's *Apply* card offers *Start an application*
    (Primary; *Continue your draft* while one is open) to someone for whom
    `submissions.start_refusal` is empty: they may apply (`eligibility.may_apply`),
    the form is open, a version is published and, with no draft to continue,
    they are under *Max dossiers per person* ("How many"); after *Create
    dossiers*, one of their dossiers is free instead ("For a dossier").
    Otherwise the card says why. The post (`/me/exercises/<id>/applications`,
    same-site) makes a draft on `form_store.current_version` and lands on its
    page, or returns to the exercise page with the refusal's key
    (`not_admitted`, `closed`, `no_form`, `at_most`), never text from the
    query. Where the Form is the first item a person has one open draft per
    exercise: *Start* returns it, and two clicks at once make one (the person's
    row is locked `FOR NO KEY UPDATE`).
  - **For a dossier.** Where the Form follows *Create dossiers*, each
    application is for one of the person's dossiers there (`picking.offered`:
    minted, its entry not removed), fixed at start. With one free, the card
    names it and *Start an application* (Primary) takes it. With several, it
    lists them by title (*Dossier n* where untitled), each with its own *Start*
    (Secondary). With none free it says each already has an application, and
    with none made yet that they are not ready. The post carries the Dossier ID
    (`dossier`); one that is not the person's, has an application or names none
    of several returns with its key (`not_your_dossier`, `dossier_taken`,
    `pick`). A dossier is free while no application for it is a draft or submitted;
    withdrawing one frees it. A person so holds one draft or submitted
    application per dossier, and *Max dossiers per person* is not applied. The
    draft starts with each *Pre-fill, editable* question's field value.
  - **The window.** The form takes a save or a submit only while Home's *Open
    form* has opened it and the stored close time, the
    stage's end, has not passed (`workflow.form_state`), to the
    minute and in the exercise's timezone ("…, 23:59" holds all of 23:59). An
    open time does not open the form by itself. Before Process has saved a
    timeline there is no close time. The applicant's move is refused on the
    server whatever the page showed, and **who may apply is checked on every
    move**, not only at start: a removed invitee's draft stays theirs to read
    and can no longer be saved or submitted.
  - **Save draft** and **Submit** post to `…/applications/<app>` (same-site)
    with the page's `revision` and `action` (`save` or `submit`, else 400). The
    application's row is locked `FOR UPDATE` and `application.revision`
    guards it: a post from a page older than the stored revision is refused and
    the page redrawn from what is saved, so a newer save is never overwritten
    unseen. Every refused move (stale, closed, not admitted, no longer a draft)
    is a 409 saying why on the page, the typed answers kept except for a stale
    one; an application not the person's is a 404.
    - A save keeps each answer as typed, by question key: trimmed, text at
      most 20,000 characters, at most 200 values for a list or people answer,
      a blank one not kept, a value for a key the version lacks dropped. It
      checks no rule, so a partly filled draft always saves (*Save draft*
      skips the browser's own checks). It raises the revision and says *Draft
      saved.*
    - **Version move.** A draft started on version *n* answers *n* until its
      next save after *n+1* is published; that save moves it to *n+1*, its
      answers carried by key, and a dropped question's answer is lost. For an
      application for a dossier, a question newly linked *Pre-fill, editable*
      and unanswered starts with its field's value.
    - **Submit** saves, then checks every answer against its version's cards;
      with none broken the application is *Submitted* (`submitted_at`,
      `form_revision`) and the page says *Submitted.* A broken one leaves the
      draft saved, says *Not submitted: see the questions marked below.* and
      marks each question with its reason. The checks:
      - required means not blank;
      - String: its min and max length;
      - Integer and Decimal: a number written plainly, in the digits 0 to 9 with an
        optional minus sign and, for Decimal, a point (never `1e1`, `1_0` or
        `+5`), within
        min and max, on the step counted from min (0 when none);
      - List: *Choose one* exactly one of the options, *Choose any* each
        value one of them;
      - Select people: between min and max distinct people (an address in any
        case), each in the question's pool: a panel's live members; for
        *Institution-wide*, an address the directory finds as exactly one
        account (`submissions.known_in`). A directory that cannot be asked is
        said as that, never as the person not found.
    - Section, page-break and Title and Description cards are headings and
      text, never inputs. A photo question needs a held picture to count as
      answered, so *Required* reads *A picture is required.* ("Photo answers").
    - **The dossier.** Where the Form is the first item, submitting makes the
      application's dossier in the same transaction, with an ID of its own
      (`dossiers.for_application`); an application never submitted has none,
      and one already held, as after a return to draft, is kept.
    - **Written back.** For an application for a Create dossiers dossier,
      submitting writes each *Pre-fill, editable* answer over its field on the
      dossier (`picking.write_back`), in the same transaction; a blank answer
      clears it, and the application keeps its own answer. A save writes
      nothing back. An answer the field's own rules refuse leaves the draft
      saved and is marked under its question, like any broken one. A blank does
      not clear a field the question no longer fits.
    - ***Show only*** draws the field's value as it is when the page is drawn,
      not an input, "—" when it has none; the question takes no answer. The
      submitted application's page shows the same, under *Shown to evaluators*
      or not as the field is.
    - **Its dossier removed.** Once the operator removes the Create dossiers
      entry, the application's page says *Dossier removed.* A draft for it keeps
      its answers and its *Submit* is refused (`dossier_removed`); a submitted
      application stands.
  - **How many.** Where the Form is the first item, a person may hold as many
    submitted applications as *Max dossiers per person* allows (one when
    unset); drafts and withdrawn ones do not count. *Start* of a new draft and
    *Submit* both refuse one more (`at_most`), on the server; a refused
    *Submit* keeps the answers as a draft. Lowering the maximum withdraws
    nothing. Each application is a new record with its own answers (and, where
    the Form is first, its own dossier); starting another leaves the earlier
    ones as they were.
  - **Withdraw** opens a confirm with an optional reason of up to 500
    characters (`submissions.withdraw`). Only the applicant's own submitted
    application is withdrawn, whether or not the form is open. It is refused
    once a gate after the Form holding the dossier has its results in; a refusal from a stale
    page is a 409 saying why. Withdrawing keeps the dossier, read as
    withdrawn. At gates not yet opened its pairs go, as after any entry change;
    one whose pairs an operator settled by hand keeps them, flagged *No longer
    entered at this gate*. A Create dossiers dossier instead stays entered
    without the application. A withdrawn application is never reopened, but it
    frees its place: the applicant may start a new one while the form is open.
    An operator's *Return to draft* is different: the same application becomes
    a draft again and keeps its dossier ("The Dossiers page").
  - **Versions kept** (AD3, R3). Each submit keeps a numbered copy, from 1, of
    the answers, the form version they answer, when, and each picture's
    fingerprint, not the picture (`versions.keep`, `application_version`). A
    copy is never changed, though the application is returned to draft and
    submitted again. Every reader, evaluators included, still reads the
    application itself, its latest answers; only the operator's dossier page
    shows the copies ("The Dossiers page").
    An application submitted again goes back to undecided at each gate after the
    Form not yet sent, and so does a new one for the same Create dossiers dossier
    (the author, 2026-12-31; `submissions._undecide`), so the operator decides on
    what it says now: *Entered* and *Not entered* both go, and with them the
    gate's pairs not approved or edited by hand. An application with a dossier of
    its own goes back at its *Return to draft* too, so a gate sent meanwhile
    without it is left undecided. A gate already sent keeps its entry ("The
    Dossiers page"), as does one whose send waits for Review Robin's answer, even
    if that send is then refused. A Dossiers page opened before is refused at
    *Lock*. `application.submitted` and `application.returned_to_draft` count the
    entries that went (`context.undecided`).
    Versions overwritten before this was built are lost, and a sample's
    application has none.
  - **The form drawn** (`me/_answer_form.html`) on the server from the
    version's cards, each input named by its key. A long String answer (Max
    length over 200) is a box that grows with its text, with no resize handle.
    A *Choose one* has a *Clear* button. *Select people* is the `.tokens` pill
    box of "One look across pages": typing asks the typeahead, a suggestion
    or a comma or Enter makes a pill, and an address left typed is kept as one
    on submit.
  - **The typeahead** (`GET /me/exercises/<id>/people?pool=<pool>&q=<text>`,
    `routes_me.people_search`) answers JSON, `{"people": [[name, email], …]}`,
    at most 20. It is a 404 unless the exercise shows on `/me` to the person
    and they may work on an application now, a draft of theirs or a new one
    (`submissions.workable`), and unless `pool` is one a *Select people* question of the published form names
    (`submissions.people_pools`). A panel pool offers the members whose name
    or address holds the text; the institution offers the directory's people
    for two characters or more, never Apply Desk's own records, and nobody
    when the directory fails.
  - **Photo answers** (`applydesk/photos.py`, `routes_me.save_application`;
    storage in `applydesk/spec/architecture.md` "Photo answers"). A photo
    question is answered by a picture kept as a JPEG, never by text the page
    posts.
    - **The field.** A file box, JPEG, PNG or WebP, naming its size limit.
      A chosen file opens a frame at the question's ratio, in the field's
      width, which the applicant drags, zooms and rotates (bars; pinch and
      twist on a phone), the frame showing exactly what is kept; a *Document*
      says to fit the page inside it. The field has no Save of its own:
      *Save draft* and *Submit* send the original file and the frame (center,
      width and turn, in the picture's pixels) with the other answers. With no
      script, or no frame, the server keeps the largest centered frame of the
      ratio. A drop of several files keeps the first.
    - **A held picture** shows as a thumbnail linking the full picture in a new
      tab, with its file name and kept size. On an optional question the
      thumbnail carries an "×" that marks it for removal at *Save draft*, saying
      so with *Undo* until then; a *Required* question has none. A new
      picture's frame has its own "×", which cancels it and restores what stood
      before the choice: the kept picture, or a pending removal. A refused new
      file leaves a pending removal standing.
    - **What is kept.** The upload is at most 5 MB for *Photo* and 10 MB for
      *Document* and at most 40 megapixels, a JPEG, PNG, WebP or a phone's
      multi-picture JPEG. The server orients it by its EXIF, refuses a frame
      not lying over the picture, cuts and turns what the frame shows,
      converts it to sRGB and re-encodes it with no metadata at the card's
      kept size ("The Form page"). **The original is never kept.** On a form
      with photo questions, a post without a declared length, or over their
      limits together, is refused (411, 413) before its files are read.
    - **Drafts.** A picture is processed when the draft is saved. A bad file or
      frame is refused with its reason on that question (422, *Saved, but a
      picture was not kept: see the questions marked below.*), the draft's other
      answers are still saved, and a *Submit* with a refusal saves without
      submitting. A new picture replaces the draft's earlier one, whose bytes
      are **deleted, not retired** (personal data never submitted; the only
      other hard delete is an archive's or a delete's, below); a draft saved without a new file
      keeps the picture held. After *Return to draft* the picture held was
      submitted, and replacing it overwrites it likewise: the operator chose to
      reopen the application, and the audit records the replacement.
    - **Submit.** A *Required* photo question needs a picture held. A submitted
      application's pictures are never replaced or removed; a withdrawn one's
      are kept with its answers.
    - **Deleted when the exercise is archived or deleted** ("The Operator Lobby"): the file's name,
      its size in pixels and when it was deleted stay. Where the picture was,
      pages say *Picture deleted* and when, and the applicant's own page the
      file's name and size too. If the exercise is restored and reopened, a
      draft's deleted picture does not answer its question: it is chosen again.
    - **A version's kept size is its own:** changing *Kept as* on a later
      version leaves pictures already kept at their size.
    - **Who reads a picture** follows the question's visibility as any answer
      does (ruling 71), in a blind exercise too: the applicant on their own
      application page; the exercise's operators on every submitted
      application's dossier, shown to evaluators or not; and an evaluator on
      a dossier they open, only where the question is in their gates' views
      ("The dossier"). Each is read through its own route, served `private, no-store` with an `ETag` (an unchanged one answers 304), never at a
      public URL, and 404 for another viewer, a draft's dossier or a key
      naming no picture. A picture's alt text is its question, never the file's
      name. Extract's cell holds the file name ("Extract data").
  - **Audited** (`applydesk/spec/architecture.md` "Audit"): `application.started`,
    `application.saved` (counts only; no answer is in an event),
    `application.submitted`, `dossier.created`, `application.withdrawn`,
    `application.returned_to_draft`, and `application.photo_kept` and
    `application.photo_removed` (no bytes).

## The Form page

The application form builder on the Form tab,
`/operator/exercises/<id>/form`. Every move works in the browser, and *Save*
keeps the form in the database for every exercise ("Saving
Form"). Until it is first saved, a sample exercise shows its sample form. A
blank exercise shows the form's own card and one empty String card, open.

- **Layout.** The form's own *Form title* and *Description* at the top: it
  cannot be deleted or moved, collapses like a card, and its title is
  larger than a card's. Then the cards, and the Outline beside them, kept
  in view: in the right third on a wide screen, a narrower fixed column on
  a middle one, below the cards on a phone.
- **Cards.** A question or text card (*field*), a *section* (a title) or a
  *page break*. A field's type, chosen in a menu at the card's top right,
  is one of:

  | Type | Settings | Collapsed summary |
  |---|---|---|
  | String | Min length, Max length | `String · 1 to 120 characters` |
  | Integer, Decimal | Min, Max, Step | `Integer · 1 to 6, step 1` |
  | List | Options (comma-separated), *Choose one* / *Choose any* | `List · choose one · A, B, C` |
  | Photo | *Kept as* (*Photo* / *Document*), Ratio width : height | `Photo · 4:5, kept 480 × 600` |
  | Select people | Min and Max people, *Chosen from* | `Select people · 1 to 3 people · Panel A` |
  | Title and Description | *Title* and *Description* in place of *Question* and *Help text*; nothing else | `Title and Description · display only` |

  Every type but Title and Description also has *Required*, a checkbox
  (ruling 64). An empty bound
  is left out of the summary (`Integer · up to 6`); both bounds equal read
  `exactly N`; a list with no options reads `no options yet`; a photo with
  no valid ratio reads `Photo · ratio not set`.
  A photo is kept as a JPEG at its *Kept as* size on its longer side, the
  other side by the ratio, rounded half up. *Photo* is 600 px (4:5 is
  480 × 600; 1:1 is 600 × 600); *Document* is 1754 px, an A4 page at 150 dpi,
  readable body text (210:297 is 1240 × 1754), and its summary leads with
  `Document`. Choosing *Document* sets the ratio to 210 : 297 and *Photo* to
  4 : 5; the operator may change it after. The setting is on the card, frozen
  with the version, and its note names the kept size. *Save* refuses a ratio that is
  not two whole numbers or whose short side would keep no pixel, and a *Kept
  as* that is neither choice. *Chosen
  from* is a menu of *Institution-wide*, then the exercise's panels by name
  (`sample_data.Panel`), then *+New panel…*. That choice opens a box under
  the row: *Panel name* and *Members*, a token box as Residential's people
  boxes are (names or emails, comma-separated, each found in the sample
  institution a pill with ×; one not found stays in the box with
  the reason), then
  *+Panel* (Secondary, as on Panels) and *Cancel*. A panel created joins every *Chosen from*
  menu on the page and Preview's lookup, and is selected; it is stored, as a
  panel of the exercise, with the page's *Save* ("The Panels page"), under
  the exercise's lock, or not at all. *Edit on Panels →* beside the menu links to the chosen panel
  on Panels, hidden for *Institution-wide* and for a panel made here and not
  yet saved. A
  panel the exercise lacks reads as *Institution-wide* on the card, in its
  summary and in Preview. Help text and descriptions grow to fit what is typed, with no
  resize handle, as does a long answer's box in Preview. Changing the type
  keeps the question, help text and *Required*, and empties the
  new type's settings: a photo's ratio starts at 4:5 and its *Kept as* at
  *Photo*, a list at *Choose one* and Select people at *Institution-wide*.
- **From the dossier.** A question card gets a *From the dossier* menu where
  Create dossiers defines fields ("The Process page"), and a card already
  linked keeps it: *—* or one field, then *Pre-fill,
  editable* (the answer box starts with the field's value, and what the
  applicant submits is theirs to overwrite) or *Show only* (the value is
  displayed, not an input, and the question takes no answer; it cannot be
  *Required*). The menu enables only fields of the question's type and, for a
  List, the same options in any order and the same choose one or any. The
  link is the card's `prefill` (the field's key) and `prefill_mode` (`edit` or
  `show`), kept on the card and frozen with the version; changing the card's
  type drops it. *Save* refuses a link to a field of another type, one no
  longer kept and a *Required* *Show only* question, naming it; publishing
  the Form's stage names one still wrong. A link whose field has been removed
  draws as *(removed)* for *Save* to name. What the applicant
  sees and what is written back are under "Applying".
- **Visibility** is not a setting of the card: a question has no *Shown to
  evaluators* switch. Its field card says *Who reads it is set on Visibility*,
  linking there, and names the question's ceiling when it has one; the
  collapsed card carries the ceiling as a chip. Who reads a question, and the
  ceiling, are set on "The Visibility page". A new question is in no view.
- **Collapsed**, a card shows its question and help text (a text card's
  title and description), the summary of its settings, and chips: *Required*
  or *Optional* (a text card has none) and its ceiling when it has one. Expanded, it
  shows its fields and its buttons. Cards load collapsed, the form's own
  card too; a form with one card opens both. Several can be open at once.
  No card shows a number. A card with no question reads *Untitled
  question* (*Untitled text*, *Untitled section*).
- **Buttons** along each card's foot, flush right, in this order:
  *Replicate* (a field card only), *+Question* (an empty String card),
  *+Section*, *+Page break*, *Delete*. Each insert lands right after the
  card, and a new card opens. *Delete* has no confirmation and is disabled,
  with a reason in its title, on the form's last question or text card.
  Sections and page breaks never count toward the last card. A page break
  has *Remove* only.
- **Reordering** by dragging a card's handle, or by focusing the handle and
  pressing ↑ or ↓, which announces the new position. Sections and page
  breaks move too; the form's own card stays first.
- **The Outline** lists sections, cards and page breaks in order, each
  card, and the counts of pages, sections, questions
  (a text card is no question) and required ones; a click goes to the card
  (leaving Preview if it is showing). Nothing in it is numbered. It follows
  every change.
- **Keeping an edit** (ruling 23). One *Save*, in the Outline, live on every
  exercise ("Saving Form"); an *Unsaved changes* marker beside it once anything is edited
  (a move, a toggle, an added, replicated or removed card; opening a card or
  the preview is no edit), and a warning on leaving the page with it showing.
- **Preview**, at the foot of the Outline with *Save* beside it, shows the form in place of the cards, as an applicant sees it,
  page by page, built from the cards on screen; the button reads *Back to
  edit* meanwhile. *Open the preview in a new tab →*, under them, shows the
  same at `/operator/exercises/<id>/form/preview`, with *Submit* disabled.
  The tab reads the builder that opened it, so a reload picks up later
  edits; opened on its own, or once the Form page has gone to another
  exercise, it shows the saved form and says so. Both are drawn by one
  renderer. A string with a maximum of 200 characters or fewer previews as
  one line, longer or unbounded as a box; a number as a field with its
  bounds; a list as radio buttons (*Choose one*) or tick boxes; a photo as
  a frame at its ratio. Select people previews as a box of pills, after Residential's
  Staff box: each comma-separated name or email found in its pool becomes a
  pill, one not found (or matching more than one person) stays in the box
  with the reason, a repeat is declined, and the box takes no more at the
  maximum, naming what it dropped. A panel's pool is its
  members; the *Institution-wide* pool is a sample roster, where the
  applicant's form searches the directory. Nothing typed in a preview is kept.
- **Read-only once its stage is published** (`locks.form_lock`). Every control
  but each card's toggle is disabled with the reason in its title, a line says
  so, and the cards still open and shut to be read; the Outline and Preview
  still work.
- **Published form** (`form_store.freeze`, `current_version`, `as_form`;
  table `form_version`). A Process save that leaves the stage holding the Form
  *Published* freezes the form in that transaction, under the exercise's lock.
  - A **version** is the form's title, description and live cards (every kind,
    in order, keys included) as the pages read them, numbered 1, 2, … per
    exercise (`uq_form_version_number`) with the `form_revision` it froze. It
    is written once and never changed or deleted. Retired cards are not in it.
  - **Reuse.** A save finding the latest version already froze the current
    `form_revision` writes none, so reverting a stage to draft and publishing
    it again unedited keeps the version; an edit between raises the revision
    and writes the next. An application keeps the version it answers.
  - **Nothing is frozen** for a form never saved (a sample's form is the
    sample's) or a published stage holding no Form. A version written is
    audited `exercise.form_frozen`; a reuse writes no event.
  - `form_store.current_version` is the latest, what an application starts on.
- **Conditional questions** (branching) are not built: deferred, see
  `applydesk/guide/todo_master.md`.
- **Saving Form** (`applydesk/form_store.py`; the post is
  `routes_operator.exercise_form_save`, a same-site JSON post of at most
  `web.MAX_BODY`). *Save* replaces the form, its title, description and
  cards, in one transaction under the exercise's lock, guarded by
  `exercise.form_revision` (0 until Form is first saved). The post names the
  revision the page opened at, and a save returns the new one. A sample's
  form is recorded at its first save. Nothing is deleted: a card a save
  drops is retired.
  - **Refused**, each a 400 naming why, bar the stale one:
    - a post with no revision (malformed);
    - an archived exercise;
    - a published form (`locks.form_lock`);
    - a revision older than the stored one, a 409 (*Form was saved since this
      page opened. Reload to see it.*); a concurrent first save losing the race
      is a 409 likewise;
    - a card or field malformed, of an unknown kind or type, or past its
      length caps, more than 200 cards, or a *Chosen from* naming a panel the
      exercise lacks;
    - a save that drops, or makes another type, a question a rule on Process
      reads (a choose-one *List*) or a nominated source reads (*Select
      people*). Both are read under the lock, so a Process save landing first
      is seen.
  - **Keys.** Each card (a section and a page break too, so the order is one
    list) has a `key`, `q<n>`, minted by the server past every key the
    exercise has held, retired ones and the sample's included, and never
    reused. A card keeps its key through a rename and a move; a new card, a
    replicated card and a page's placeholder are given a fresh one. A removed
    question keeps its key, so a rule naming it is refused, not re-pointed. A
    sample's cards take `q1`… in order at the first save.
  - **Reload.** A save that keys a new card, or a panel made with *+New
    panel…* ("The Panels page"), answers that the page must reload to hold its
    keys, and edits made while it was on its way cannot be saved before then
    ("strict").
  - **Audit.** `exercise.form_saved` (`applydesk/spec/architecture.md`).

## Exercise Home

Home, `/operator/exercises/<id>`, is two columns: the **Timeline** card
(two-thirds) and the **Details** card (one-third), one column from 899px down,
Details below. The status row (`workflow.status_row`) opens with the exercise's status,
derived from its stages ("Stage status"), and carries *Applications: N
submitted · M drafts*. The stage under way's marker reads *Now · until
<end>* ("The timeline"); on Home each gate's row in its operator part links
the gate's page. A line under the timeline (`timeline.next_step`) shows only
for a draft (*A draft: the timeline is what participants will see once it is
published.*) or when no stage is under way. Home has no Publish card: publishing is per stage,
on Process, and the timeline's operator part says what blocks each stage.
Cards side by
side share a height only when within a fifth of the taller; a short card
beside a much taller one keeps its own.

Under *Owners and operators*, a published exercise has a **Close exercise** card
(`applydesk/closing.py`; segment AD3, R8): what closing does, what is still
outstanding by stage, and any gate still out in Review Robin. A draft or
archived exercise has no such card.

- **Closing** is an Owner's; any other operator reads the card with its controls
  off. With every stage Completed it closes at once. With anything outstanding (a
  gate waiting for Review Robin's answer counts, as its answer would be refused)
  it asks for a reason, at most 500 characters and kept in the audit trail, and a
  tick; *Close exercise* is off until it is ticked. A gate's Review Robin session
  is left as it is.
- **A closed exercise is read-only for its operators**: every page still opens
  and every download still works, under a line saying *Exercise closed*, and any
  change is refused (`applydesk/standing.py`, asked by each operator's store under its lock,
  and by the pages' own check, which answers a form from a page left open as for
  an archived one, above, with *Owners and operators* disabled alike). *Duplicate settings only* still copies it, and Messages'
  *Try ticked again*, *Post* and *Take down* and Home's two buttons for *Changes for
  applicants* still work.
- Its application form is *Closed* with it and cannot be opened; nobody can start,
  save, submit or withdraw an application; evaluators of a gate whose results are
  not in lose its dossiers, keeping what a released outcome opened to them.
- **Reopen exercise**, an Owner's, undoes all of that until the exercise is
  archived. The card then names when it was closed and by whom.
- `standing.MOVES` names the states each move starts from: *Close* from Published
  or Completed, *Reopen* from Closed, *Archive* from Draft or Closed, *Restore*
  from Archived. Any other is refused with a key.

### Changes for applicants

`applydesk/changes.py` (segment AD3, R5 and R6) records four changes to an
exercise once its form has opened, though the form be taken off the timeline since:

| Change | Concerns |
|---|---|
| The closing date moves: the form's stage's end, or the timezone it is read in | A submitted application, a draft, and anyone invited or named on *Create dossiers*, whether they begin before or after it |
| The form is republished with its questions changed (order does not count, nor do headings, text and *Show only* questions, which take no answer) | A submitted application, a draft |
| *Results expected* changes | A submitted application |
| The exercise is closed before every outcome is released, or with none set up, or reopened after people were told that | A submitted application, a draft |

- **Whom it concerns** is worked out on read, from those who began,
  or were named, before the change (for *Results expected*, first submitted
  before it), and stays with them if they submit later or again. A withdrawn
  application is not concerned.
- **One entry per kind** until it is told. A further change updates it, keeping
  what people last knew; a change back to that takes it off. The audit trail keeps
  each (`exercise.change_noted`).
- **A closing date moved, then moved back** (the author, 2026-12-31): those who
  began an application while it was moved, and still hold it, are told
  *Closing date is <date> again* (*Closing date removed again* where there was
  none). Nobody else is told anything, and with nobody to tell nothing is listed.
  A further move starts an entry of its own; while the date stands moved, the
  *again* line is not shown.
- **Home** lists them on a **Changes for applicants** card, above *Close
  exercise*: what changed, when, by whom, and how many people it concerns. With none
  listed the card shows only to say what its button just did. The applicant's exercise page lists those that concern
  the reader under *What has changed*, without who made them or a close's reason.
- **A closing date** is listed only while it governs: not once the form is
  closed by hand or the exercise is closed, nor while its stage is in draft or
  the form is off the timeline. It
  stays listed after the date passes.
- ***Email everyone concerned*** (`notices.tell`) queues one email to each
  person a listed change concerns, from the *Something changed* template,
  listing only what concerns them, and marks the changes told. Someone who
  withdraws before theirs is written is not emailed.
- ***Nothing to send*** asks first, then clears the list and emails nobody.
- Either way the list clears, the changes stay on the exercise page of those
  they concern, and a further change is measured from there. Neither acts
  where the list has changed since the page opened: it says so, or that nothing
  is left to tell. A closed
  exercise allows both, as its close may be the news; an archived one neither.

### The timeline

Drawn from Process's stages by `applydesk/timeline.py` (the participant-safe
adapter) through the partial `applydesk/templates/applydesk/_timeline.html`,
which Home and the applicant's exercise page (`/me/exercises/<id>`) both
include.

- **Stage**: name, dates and a state. On Home the chip is the stage's status
  (Draft, Published, Overdue, Completed: "Stage status"); the applicant's page
  says where it stands: *Done* when its last date has passed
  (*Closed* for the stage holding the form), *Now* when today falls within it,
  *Next* otherwise (the calendar's, apart from the stage's status); a stage with no (or impossible) dates is *Next* and reads
  *Dates not set*. Today ("Dates") is marked on the current
  stage at its share of that stage's days. The marker reads *Now · until
  <the stage's last date>* (*Now* when it has none); between stages the
  line under the timeline says where today falls.
- **Items**: the form as *Applicants* (items name their audience, never
  *you*), its close as a *Milestone* (*Applications close 30 Sep 2026, 23:59.*,
  from the form's window, `stages.form_window`: its stage's end; no
  Milestone while none is set), each gate as a
  *Step* by name (*A step.* unnamed; the applicant's page lists only the gates
  *Shown to candidates*), each outcome by name with *released
  <date>* or *expected <the exercise's expected outcome>*. In the stage
  under way, its first outcome due replaces its place in the list as a
  *Next:* item, in the outcome's tint. Outcome values
  appear only once released to applicants. An Outcome's stage is a
  *milestone*, one date: a dot on its day horizontally, its number in a square
  vertically, its *Now* marker reading *Today*. Create dossiers is on neither
  page's timeline. Nothing operator-only (panels,
  rules, pairs, modes) is in this shape.
- **What an operator added** ("The Messages page"): a *Milestone · <day>* or an
  *Announcement · <day posted>*, with its title and text, after the items of
  the last stage begun by its day (of the first, before any has begun). Home
  shows every one, and says where only those who have submitted see it; the
  applicant's page shows those for the person, and none to someone there only
  as an evaluator. With no stage *Shown to candidates* its timeline is the
  entries alone, in day order.
- **Layouts**: *Horizontal*, a bar of equal-width segments each heading its
  stage's column, the current one filled to today, the marker's label kept
  within the bars; *Vertical*, a date gutter
  and a spine through each stage's node, items beside it, the marker's label
  clear of the dates. The switch is per
  viewer, operator or applicant, in `localStorage` `applydesk-timeline`
  (`h` / `v`), one choice for every exercise. With no stored choice it starts
  Vertical past four stages, Horizontal otherwise; storage blocked, that rule
  applies. A phone (max-width 639px) is always Vertical and has no switch,
  whatever is stored, which a wider window still follows.
- **No stage to show** (an exercise of Create dossiers alone): the card says
  *No stages for participants yet.* (*No stages to show yet.* to an applicant) in place of its count, and no *Every stage
  is done.* line. Where something was posted, its entries stand alone.
- **The operator's part** (`applydesk/home_ops.py`), only where the page
  passes `ops`, which is Home alone. Below a rule (Horizontal, aligned across
  stages, under one visible *Operator only* label: every stage keeps its
  label for screen readers, only the first is seen, and each stage's rows
  share one grid row), to the right of each stage (Vertical), under the items on a phone,
  each stage leads with its status chip (`locks.stage_rows`):
  - a Draft lists *Blocking publication*, each one `locks.publish_problems`
    names, or says *Ready to publish.* The first stage's missing setup is
    linked to where each is set (Process, Form), in place of
    the problem that repeats it;
  - an Overdue stage says *Waiting on:* what is outstanding;
  - each row links to Process.

  Create dossiers, being on no timeline, leads the operator's part as a row
  before the first stage's (`home_ops.lead`): its status, its count (*N
  dossiers* once published, *N people listed* before), what blocks its
  publication and any warnings, and *Open Dossiers →*.

  Then the form's state with submitted and draft counts; each gate's state, mode,
  evaluators, pairs and progress, linking to its Evaluations gate page (no
  link for a Draft); each outcome's Dossiers tally and *Released* /
  *Pending* (with *opens* and when, for a release at a set time), linking to Dossiers. It never appears on the applicant's page.
- **The applicant's page** draws the same partial beside *Apply*, without the
  operator's part or the Next step line, for an exercise that shows on `/me`.
  *Apply* links each of the applicant's own applications there by its name
  ("The applicant's application"). The line below gives its state and when it
  came to it (`me_lobby.since`): when it was submitted or withdrawn, or for a draft
  *started* and when, as *30 Dec 2026, 14:05* in the exercise's timezone. The
  User Lobby's pills list them all
  (`participant.my_applications`, the stored applications the viewer owns).
  Under each, every outcome released to applicants, or since withdrawn from
  them, is headed *Your result ·
  Shortlisting*, in the style of *Note*, over the applicant's own value and
  when (`results.mine`; the application page lists them under *Your results*,
  worded alike):
  *released 6 Nov*, *Corrected 4 Mar 2026, 10:12*, or *This result was
  withdrawn on 4 Mar 2026.* with the exercise's help contact
  ("The Dossiers page", Changing released results), then its note and next
  steps, if it has them. A line parts one result from the next and the
  applications from what follows them; a double line parts one application from
  another and, where there are several, from what follows. `/me`
  shows only the exercises "The User Lobby" names (ruling 41): a Closed one
  stays, read-only, its *Apply* saying it is closed; Draft and Archived do
  not, and their application and dossier pages answer 404 (author,
  2026-11-18). *Your results* is the applicant's own, as the page is.
  A submitted application may be withdrawn (*Withdraw*, Outline-amber, with a
  confirm) until a gate holding its dossier completes (ruling 49) or the
  exercise is closed; then the page says so, or names the
  gate it has gone to (`workflow.closed_by`, rulings 45, 49).
  A stage left unticked in Process's *Shown to candidates* is not on it
  (`Stage.shown`, ruling 46), nor a gate unticked in a group (`Gate.shown`);
  the operator's Home shows every stage.

### The form's state

The application form is `draft`, `open` or `closed`, kept on the stage that
holds it ("Saving Process"). Home's next step carries
its move, *Open form*, *Close form* (both Primary) or *Reopen form*
(Secondary) (`workflow.form_action`, posting to `…/form/move`,
`routes_operator.form_move`): *Open form* is disabled, with its reason, while
the exercise is a draft (published as its stages are, `locks.exercise_status`)
or its stage's end has passed.
- **It closes on its date** (AD3, R1). An open form is *Closed* once its stage's
  end has passed, to the minute in the exercise's timezone ("23:59" holds all
  of 23:59; a sample's clock is midday of its fixed day, `sample_data.now`).
  Nothing is written or audited, as nobody acted: a later end opens it again.
  Home's *Form* row says *Closed on its date*, and a line below says when, and
  that moving the end later opens it again (`workflow.form_note`). A form
  with no end closes only by *Close form*.
- **Once a gate after the form has *Results in*, a form that closed stays
  closed** (author, 2026-12-30). Its stage's end can still move later on Process,
  but the save records the form as closed at its old end
  (`process_store._kept_closed`, audited `exercise.form_closed` with the reason;
  a new timezone in Details likewise, `keep_form_closed`),
  and Home's line names the gate.
- ***Reopen form*** undoes *Close form*. It is refused once the end has passed
  (move the end later first) and once a gate after the form has *Results in*
  (`workflow.concluded_after_form`); Home then offers no button.
- A move is a same-site form post, from the state before it only, and is
  refused, with the reason in a line on Home, for a form that has moved
  meanwhile, an exercise with no form, or a closed or archived one. A timeline Process
  never saved is recorded first, as its save would. Each move is audited
  (`exercise.form_opened`, `exercise.form_closed`, `exercise.form_reopened`);
  opening and closing stamp when, and reopening clears the close.
- `workflow.form_state` reads the stored state and the stage's end once Process
  has saved the exercise, else the exercise's: Home's operator part, the applicant's exercise
  page, a stage's completion (`locks`) and `workflow.steps` follow it.

### Details

Name, Exercise code, Description (`Exercise.summary`), Help contact,
Timezone, *Results expected* and Blind review, locked until *Unlock*. A Help
contact or Timezone left unset reads the operator settings' default
(`DEFAULT_HELP_CONTACT`, `DEFAULT_TIMEZONE`) followed by *· the default*
(`help_contact(e)` / `timezone(e)`, template globals in `applydesk/web.py`).
Unlocked, each is a field with a line saying where it is used.

- *Discard changes* then *Lock*, as Review Robin orders them: *Lock* keeps
  the changes on the page; *Discard changes*, or Esc, restores
  the last kept values, saying *Changes discarded.* only when something
  changed. *Unsaved changes* shows, and the browser warns on leaving, from
  any change since load.
- A blank Exercise code reads as the exercise's ID, said so (*the exercise
  ID, until one is set*).
- *Lock* refuses an empty Name (at most 200 characters), an Exercise code of
  more than 40 characters or one a live exercise holds (any case), a Description of more than 2,000 characters, and a Help contact that
  is not an email address. The Timezone is chosen from `sample_data.TIMEZONES`,
  the default first. A refusal points at the field it names. The page's own code check lists
  only exercises the viewer operates; a clash with any other is the
  server's to refuse, saying *<code> is already another live exercise's
  code* and naming no exercise, and *Restore* on the Archive likewise says
  the code *is now another live exercise's code*.
- **Results expected** is applicants' estimate, as typed (*Early March 2027*): at
  most 80 characters, runs of spaces made one, and it stays editable after
  publishing ("Changes for applicants"). The timeline and the applicant's
  exercise page show it. *Duplicate settings only* does not copy it.
- A published exercise's Exercise code is fixed, saying so; changing it
  waits for re-publishing (G2). Who may apply is not Details': the Form's
  item holds it ("The Process page").
- **Blind review** is fixed, with its reason, once the first stage holding a
  gate is published, and by a gate whose Review Robin session has opened, a
  revert to draft notwithstanding (`locks.blind_lock`). A line under it says
  what it hides from evaluators.
- **The server refuses what the page locks**: a changed Exercise code on a
  published exercise, and a changed Blind review once it is fixed, are
  refused whatever the post says. A post's `eligibility` is not read.
- **Saved to the database**, for any exercise the viewer operates, sample or
  ordinary: *Lock* posts JSON to `…/details` (`routes_operator.exercise_details`;
  415 for non-JSON, 413 past `web.MAX_BODY`), and a reload or a restart
  shows the saved values. The post names the revision the page opened at;
  one older than the stored revision is refused with a 409 saying someone else
  changed the details, saves nothing, and the page keeps the unsaved values.
  An accepted save returns the new revision, which the page then names; a save
  that changes nothing leaves the revision alone. A change is audited
  `exercise.details_changed`.
- **Unset is NULL**, never the text *Not set*. The page prints *Not set* for
  *Results expected*; a Help
  contact or Timezone left unset, or chosen as the default, is stored unset
  and reads the operator settings' default followed by *· the default*.
- Process shows Help contact and Timezone read-only.

## The Process page

The exercise's timeline as a stack of stage cards, on the Process tab,
`/operator/exercises/<id>/process` (rulings 13–16). Process sets up the whole
flow and every rule Dossiers applies; Form, Panels and Emails flesh out its
nodes. Every move works in the browser, and *Save* keeps the timeline in the
database for every exercise ("Saving Process"). A blank exercise shows one
open card, *Stage 1*, holding nothing, its *Kind* unchosen (ruling 83); a
sample's first stage holds its form. The cards are drawn from
`stages.plan_of`, which reads the stored timeline once Process has saved the
exercise and the sample before then, so Process, Dossiers and the status row
agree on load. There is no Workflow card:
ruling 14's was removed (author, 2026-11-15: derivative of the other
pages, it can wait). Its steps stay as a contract, which no page draws
but the lobby's *Stage* column reads:

- `workflow.steps` is the timeline a step at a time: each stage's
  *Application form*, gates and outcomes in their set order, then *Close
  and archive*. A step carries its stage, state, dates, a line (the form's
  submitted count or *Not open yet*; a gate's progress or why it is not
  ready; the close's *Extract data first*), the action it would take
  (*Open form…* or *Close form…*, *Send…* for a gate not sent, *Release…*,
  *Close…*; none once done, and a sent gate links to Evaluations instead)
  and whether it is done. An outcome not yet released whose emails are
  owed is blocked: *Not ready: its email to applicants is not written*, or
  *its emails to applicants and evaluators are not written*. One that reaches
  nobody is blocked too: *Not ready: it reaches nobody*.
- `workflow.next_step` is the earliest step not done;
  `workflow.current_stage` is the stage holding it, else the last stage.
- Setting up and closing are the exercise's state, not stages: neither has a
  stage card, and *Close and archive* is a step after the last stage.

- **Layout.** The cards in timeline order, the Outline beside them (as
  Form's), *Save* at its foot. *+Stage* is a short button centered in the gap
  below each card.
- **A stage holds one item, or gates running together** (ruling 15 as
  segment AD2Z recasts it). Its kind is *Form*, *Create dossiers*, *Outcome*
  or *Gate* (one or more); only gates share a stage. The shape:
  - at most one stage holds the form and at most one Create dossiers
    (ruling 77); an outcome may follow anything, another outcome included;
  - Create dossiers is the first stage when it exists: nothing comes before
    it, so it is never after a Form, and a Form may follow it (ruling 84 as
    amended, 2026-11-30);
  - the first stage holds no gate and no outcome: it begins with the Form or
    Create dossiers. An empty stage, the first included, is allowed while the
    process is set up and saves; publishing refuses a first stage holding
    neither (`timeline_checks.NO_FIRST_ITEM`), which a timeline saved
    without one is still named by on the Outline.

  `stages.problems` words these rules (`FIRST_HOLDS_COLUMNS` the first-stage
  one) and the Outline names any breach; the server refuses a save that
  breaks one ("Saving Process"). The kind is stored as `stage.kind` (`form`,
  `candidates`, `outcome`, `gates`, or empty); the server derives it from the
  items a snapshot carries, so the post names no kind.

  An outcome is optional. The Outline warns, without blocking publication, when
  no outcome follows the last gate, since its results then decide nothing
  (`timeline_checks.NO_LAST_OUTCOME`), and when Create dossiers has no one on
  it (`NO_ENTRIES`).
- **The Kind dropdown** gives a stage its item: *Choose…* (an empty stage),
  *Form*, *Create dossiers*, *Gate*, *Outcome*. A kind the rules refuse is
  greyed, its reason in the option's text:

  | Kind | Greyed, saying |
  |---|---|
  | Form | *another stage holds the form* |
  | Create dossiers | *another stage holds Create dossiers*; on any stage but the first, *Create dossiers is the first stage* |
  | Gate, Outcome | on the first stage, *the first stage holds the Form or Create dossiers*; elsewhere, while no stage holds the Form or Create dossiers, *begin with the Form or Create dossiers* (ruling 84) |

  Changing the kind of a stage that holds something asks first: what it holds
  goes once Process is saved, and the confirm says when a gate set up in
  Review Robin has its draft there discarded, with any instrument built
  there. Choosing *Create dossiers* ahead of a Form for invitees asks again:
  the Form's *Who may apply* becomes *Dossiers* and its invite list stops
  applying. The dropdown is fixed while its stage is published, and while a
  gate in it has its Review Robin session opened (ruling 29), the reason in
  its title.
- **A single item is flat and named by its stage.** Its settings are sections
  of the stage card, with no head, no name and no *Remove* of its own. A lone
  gate or outcome takes the stage's name as the operator types it, when the
  item is added and when a gate is left alone (a sibling removed, *Split into
  separate stages*); loading or saving renames nothing, and the server keeps
  the name it is sent. A gate whose Review Robin session has opened is never
  renamed through its stage.
- **A group of gates** takes a name of its own (*Interviews and references*)
  and dates spanning its gates. It is drawn as **tabs**, one per gate named
  by the gate, with *+Gate alongside* as the last tab. One gate is open at a
  time, the tab shown (the first when none is open); opening or adding one
  closes the others. Each tab holds the gate's *Name*, its own window and its
  own *Shown to candidates* above its sub-cards, which are editable only in a
  group. The shown gate keeps its head, with its state chips and a grip that
  reorders the group's gates with ↑ ↓ (saved as `gate.position`).
  - *+Gate alongside* (the card's foot, on a gate stage) adds a gate to the
    stage.
  - *Split into separate stages* (two or more gates) gives each gate a stage
    of its own, named as the gate and taking its gate's window, else the
    group's, and its *Shown to candidates*.
  - A group reduced to one gate is a one-gate stage and keeps the group's
    name.
- **A stage card.** Its head: the number, a kind tag (*Form*, *Create
  dossiers*, *Gate*, *Outcome*; a group's reads *N gates*), the name (empty
  reads *Stage N*), the dates and the status chip, which is the only chip a
  collapsed card shows. Cards load collapsed; a lone card is open. The body
  sits on thirds of the card's width: *Kind* takes one and *Stage name* two;
  then *Starts*, *Ends* and *Shown to candidates*, one each, an Outcome's
  stage showing *On* in place of *Ends* and no *Starts*, Create dossiers none
  of the three. Below come the item's sections ("Sub-cards"). At the foot,
  *Publish stage* first with what blocks it ("Stage status"), then the
  buttons.
- **Dates are typed** (author, 2026-11-18). A stage's *Starts* and *Ends* are
  date-time inputs (`stages.StageDates`, in the exercise's time zone; a bare
  day's end is its last minute, 23:59). An empty pair is unset: stored NULL,
  printed *Dates not set*. A pair with one end alone, or ending before it
  starts, is refused at save. Each kind's dates are entered once:
  - the Form's window is its stage's (`stages.form_window` reads it);
  - a lone gate's review window is its stage's; a gate in a group may carry
    its own *From* and *To* inside the stage's, blank meaning the stage's
    (`stages.window`, `Gate.when`);
  - an Outcome has one date, a **milestone**: the stage row's *On*, stored as
    the stage's `ends_at` with no start (`stages.on`; `StageDates.valid`
    admits a start equal to its end);
  - Create dossiers has none, and publishing it asks for none.

  An outcome is due no sooner than the gates it reads close, those of an
  earlier stage included. `stages.date_problems` words what breaks this: a
  gate outside its stage, reversed, or an outcome due before its gate
  closes. The stage's end is what completes it, whatever its gates' dates.
- **Shown to candidates** (ruling 46; `stage.shown`, `gate.shown`) says
  whether the candidates' timeline lists a stage. A lone gate takes its
  stage's value. In a group each gate has its own, the stage's box is hidden,
  and the stage is shown while one of its gates is; the candidates' timeline
  lists only the gates shown, Home all. Save writes the stage's value from its
  gates' (`process_save`); a gate left alone, or split out, gives its value
  to its stage, and a gate joined by another takes its stage's. Create
  dossiers carries none: it is never shown to participants.
- **Buttons.** At a card's foot, after *Publish stage*: *Split into separate
  stages* and *+Gate alongside* on a gate stage, then, flush right,
  *Replicate* and *Delete*. *Delete* has no confirmation and is disabled on
  the last stage. A replica leaves the Form and Create dossiers behind; its
  gates and outcome take keys of their own, and its rules and weights read
  them. Its gates' lines say their pages wait for the save (ruling 61), and
  its ticked emails have no *Template →* until saved. *+Stage* adds a blank
  stage, its *Kind* unchosen, after its card and opened (after the last
  published stage when its card comes before it). Its *Starts* is the previous
  stage's *Ends*, or that stage's date when it is an Outcome; after Create
  dossiers, being undated, it fills nothing. The operator may change it.
- **Gates reorder within their group** by the grip on the shown gate's head,
  with ↑ ↓. A published stage keeps its gates' order: the page refuses the
  move, and the server refuses a save that reorders them
  (`process_store.Refused`, key `published`). Gates never move between stages
  (remove and re-add).
- **Links in** (ruling 65). A hash names a card: `#form`, `#gate-<key>` or
  `#outcome-<key>`. Process opens and scrolls to it, on load and on a hash
  change; a name it does not know opens the page as usual.
- **Reordering** by the card's handle, dragged or with ↑ ↓ (announcing the new
  position). A gate's or outcome's number is its place in the timeline, for display
  only, and follows as cards move; its key never changes, and the Outline and
  Dossiers' headers follow. A published stage keeps its place, Create dossiers
  stays first once it is, and the page refuses a move that would put a gate or
  an outcome first, saying the first stage holds the Form or Create dossiers.
- **Sub-cards.** An item's settings are `details` sub-cards. They start
  shut, each saying what it holds on a summary line that follows the edits:
  - a gate: *Entry rule* (*Enters: …*, else *Entry decided by hand*),
    *Evaluators* (*Nominated 0–2 · Panel A 1–3 · Total 3*, or *No evaluators*;
    amber on a problem; `stages.evaluators_summary`), *Response fields*,
    *Method* (its type, *Confidential*) and *Results*, in that order;
  - an outcome: *Values*, *Combined results*, *Rule* and *When released*;
  - the Form: *Emails*.

  A new gate opens its *Method*, a new outcome its *Values*; a lone item is
  open.
- **The form item.** *Who may apply* and *Max dossiers per person* on one
  row (two on a phone; author, 2026-11-27), one line under them (it is open
  for its stage's dates; a link to Form), then its *Emails* sub-card to
  applicants: *Receipt on submitting* and *Reminder to drafts*. A new form
  ticks the receipt only.
  - **Who may apply** (ruling 84) is a menu: *Anyone signed in*, *Invitees*
    or *Dossiers*. *Anyone signed in* and *Invitees* are stored in
    `exercise.eligibility` as `open` and `invitation`, saved with Process
    (`exercises.set_eligibility`, audited `exercise.details_changed`);
    unset reads *Anyone signed in*. *Dossiers* is derived, never stored or
    sent: while a *Create dossiers* is on the timeline the menu shows it,
    locked, and without one it is greyed out. Removing *Create dossiers*
    returns the menu to the stored value. Under the Form's lock, a changed
    value is refused by the server while its stage is published.
  - **Invitees** (`applydesk/invitees.py`): while *Invitees* is chosen the
    item says only those listed may apply, even with the link, and shows *Add invitees* and *Upload CSV…* and a count line, *4
    invitees · Manage on Invitees →*; the list itself is the Invitees tab's
    (segment AD2N). *Add invitees* takes names or emails separated by
    commas, as a panel's members box (author, 2026-11-27): each that names
    one person (by address, or the only match) becomes a pill, its name the
    record's or the directory's; one not found, already invited or matching
    several stays in the box as typed, and the line says so. Suggestions
    list under the box as a name is typed, the people search's matches; a
    pick is that account's pill. The box grows with its pills to five
    rows, then scrolls. *Add* invites each pill; *Upload CSV…* takes an
    *Email* column, each address looked up in the directory as Create
    dossiers' CSV's are (its *CSV* item, under Create dossiers), recorded as
    `invitee.imported`; two addresses of one account are one invitee. Each add and removal is made at once, audited
    (`invitee.added`, `invitee.removed`), outside the Form's lock and not
    waiting for *Save*. Routes: `GET …/invitees/search`, `POST
    …/invitees` (`add`, `remove`, `recheck` and `csv` changes, as Create
    dossiers').
    A person is listed once; *Remove* retires the row and adding them again
    revives it. The list stays when another choice is picked, unused. An
    invitee may submit up to *Max dossiers per person*; their dossiers are made
    only as they submit. The list is checked on every start, save and
    submit ("Applying"). *Invitees* with no one on the list is an Outline warning
    (`timeline_checks.NO_INVITEES`), not an error.
- **The Invitees tab** (segment AD2N, author 2026-11-27), `…/invitees`: in
  the Setup row after *Process* and before *Form*, shown only while the
  Form's *Who may apply* is *Invitees* as saved and no Create dossiers is on
  the timeline (`invitees.tab_shown`); the page answers either way, saying
  when the list is kept unused. Modeled on Panels: a roster card, the count
  on the left and *Add invitees* with *Upload CSV…* on the right (author,
  2026-11-27), above the full list (Name, Email, *How added*: Search or CSV,
  Added, *Remove*), each change kept as made. An address bound to a
  directory account is a pill, as Panels shows a verified one; its name is
  the directory's. A *Recheck the directory* button on the tab asks
  again for the pending people (*Recheck the directory* under Create
  dossiers' CSV; audited with `context.list` `invitees`).
- **A gate** is one Review Robin run (ruling 28), in five sub-cards in this
  order: *Entry rule*, *Evaluators*, *Response fields*, *Method* and
  *Results* ("Sub-cards"), under its *Name*, which shows only in a group (a
  lone gate is named by its stage). Its window is its own dates in a group,
  else the stage's.
  The gate is *fixed* once its Review Robin session has opened
  (`workflow.gate_opened`: *Results in*, *Closed* in Review Robin and not
  yet pulled, *Detached* there, or *Sent* with its session under way): every control in it is disabled and a line says so, a revert of its
  stage leaving it so (ruling 29). A save changing its *Confidential*, or
  dropping it or its stage, is refused (`process_store`), and its stage's
  *Delete* is disabled. Sent but unopened, it is still changed
  here, each change re-sent, unless its stage is published ("Stage
  status"). Before it is sent a gate is *Ready* only when its stage is
  published, it has a result and evaluators, every submitted row's entry
  is decided with at least one entered, every dossier entered is assigned
  with none short, and, under *Suggested, then approved*, every dossier's
  evaluators are approved; else it is *Not ready*, with the first reason
  missing (`workflow.gate_readiness`, rulings 24, 27, 34), shown beside
  the chip on Home, Evaluations and the gate page. They read what is
  saved, approvals included: a *Suggested* gate is *Ready* once every
  dossier is approved.
  - **Its page** (rulings 61, 65): the gate's body opens, shut card or
    open, with a line saying its pairs, Review Robin session and progress
    are on its page under Evaluations, and *Open Gate n →*
    (`…/evaluations/<key>`). For a new gate the line says instead that the
    page is there once the gate is saved.
  - **Method**: *Type* (`stages.GATE_TYPES`): *Review Robin Session*
    (`RRW`, the instrument fixed whole) or *Review Robin Session (custom)*
    (`RRW-custom`), whose instrument Review Robin may extend around the
    gate's response fields, which it holds (`spec/linked_sessions.md`
    `instrument_structure`). The menu is live until the gate's session
    opens and as wide as its longest choice. Process's Save writes it
    (`process_save` refuses any other value). It shows on the sub-card's
    line, in Evaluations' *Type* column and in `process.csv`'s gate
    `detail` as `type=`; the handoff's `settings.csv` always carries
    `instruments[1].linked_mode`, `custom` or `locked`, so a gate switched
    back to the default sends the switch; *Description* (Review Robin's instrument description);
    *Confidential* (per gate: Review Robin shows each applicant as *Name
    redacted* with their Dossier ID). The exercise's *Help
    contact* and *Timezone* show read-only, linking to Home, where they are
    set: they are Review Robin's for every gate.
  - **Evaluators** (ruling 27): a row per ranked **source**, in order
    (▲ ▼; a row's **+** adds the next, × removes; *+Source* shows only
    when there is none), each a *Kind*, its *Min* and *Max* per dossier:
    - *Nominated*, the people a applicant named in a *Select people*
      question of Form, picked by its label and kept by its key, offered only
      when the form has one; or
    - *Panel*, by the shared menu and *+New panel…* box Form uses (above)
      with *Edit on Panels →*; a panel's members are on Panels, not listed.
      After its *Min* and *Max*, **All** (a Toggle, ruling 62) gives each
      dossier the whole panel: *Min* and *Max* show the panel's size and are
      disabled while it is on, and `stages.sources_of` reads them as the
      panel's size when the gate is read, so the bounds, the filling and the
      handoff follow the panel as members join or leave. A sample gate
      naming only a panel reads as one such source. A *Nominated* source has
      no *All*. Source rows stack below a 640px card width.

    Then the **Total**: its *Min* and *Max*, with the bounds the sources allow
    (their mins together, their maxes together) beside it. A Total outside
    them is a problem on the Outline, never silently clamped
    (`stages.total_problem`). When any source takes *All*, the gate takes
    that whole panel whatever its size, and every other source gives as
    many as it has, up to its max (`stages.fill`): the Total is the
    sources' bounds, shown disabled and never flagged, so a member joining
    or leaving changes nothing to retype (ruling 62, amended). A candidate
    on their own *All* panel is not counted short. The Outline also names a gate with no source,
    a source with no panel or question, a min above its max and a missing
    number. **Assignment** is a menu: *Automatic*, *Suggested, then
    approved*, *Assigned by the operator* (what each does is "The
    Evaluations page"). The filling rule is `stages.fill`: sources in rank
    order, the first giving as many as it has up to its max, each lower one
    topping up to the Total's min and never under its own min, nothing past
    the Total's max; evaluators distinct by email, a person in two sources
    counted for the higher; the applicant never their own evaluator. A
    dossier it cannot fill is *Short*. A panel gives its least-loaded
    members first. Referees are not a source.
  - **Response fields**: what each evaluator answers in Review Robin, a row
    each, edited in place: *Label*, *Type* (Integer, Integer (scale), Decimal,
    Decimal (scale), List or String, with Min/Max/Step, Max length or
    Options; `stages.FIELD_CHOICES`), *Required*, and *Help* (shown under the
    field in Review Robin); *+Field*, *Remove the field*.
    A **scale** is stored as its number type plus a flag, as Review Robin
    keeps it; its Min/Max/Step line stays and a second line takes the
    optional *Start*, *Middle* and *End* labels (60 characters each; a typed
    `|` is kept as `¦`). Switching to or from a scale keeps the bounds;
    switching to List or String keeps no scale and no labels. The row reads
    *Integer scale 1 to 5, step 1, labelled Weak / Strong*, and a result
    collating a scale reads it as a number. A scale Review Robin would
    refuse (`stages.field_problems`, mirroring Review Robin's
    `scale_shape_error`: bounds or Step missing, Max not above Min, an
    Integer scale not whole, Max not Min plus a whole number of Steps; a
    bound is a plain decimal) is a problem on the Outline, blocks publishing
    (`locks.publish_problems`) and is refused by the Review Robin card's
    send and re-send.
    Each shows its **Key**, read-only: what Review Robin reports the field's
    answers under. A new field takes `f<n>`, the first not in use on the gate.
    A gate with none lists one per result.
  - **Results**: up to three (*+Result* disabled at three), rows that read
    as Form's card summaries and edit in place. Each has a *Name*, the
    response field it collates (*From*), *Derived as*, and *From at least*
    responses (default 1; fewer and the result is none yet). A result whose
    field was removed reads *No field chosen* and is a problem on the Outline.
    **The derivation fixes the result's type; there is no second
    definition:**

    | Field | Derivation | Result |
    |---|---|---|
    | Integer, Decimal | Mean, Median | Decimal |
    | | Lowest, Highest | the field's type |
    | | Sum | the field's type, n × its bounds |
    | List | Share choosing a value | Decimal, 0 to 100 (%) |
    | | Most common | List, the field's options |
    | String | All, joined | String, for reading |
    | any | Count of responses | Integer, from 0 |

    A List is never mapped to numbers: a numeric scale is a numeric field,
    its help text saying what the numbers mean. A Mean or Median offers
    *Ignoring 0 (no view)*, for a scale whose 0 means *no view*: the 0s are
    left out (`stages.averaged`), the result's line reads *Mean, ignoring 0*
    and the note under its chip says how many scores it took (*3.9 from 26
    of 30*). A dossier whose every score is 0 has no result (*No view from
    30*), and a rule reading it waits. Under the fields, *For Review Robin*
    lists what each evaluator answers, a required field saying so and a field
    with help carrying it (`(<type>, required; help: “…”)`). Result 1
    is the gate's headline.
  - **What Review Robin receives**: a line above that list, `Review Robin
    receives <name>: <description>, open <window> (<timezone>); help contact
    <contact>; tagged applydesk.` The window is the gate's own (`<From> to
    <To>`, `stages.window_text`), else its stage's. The description loses its
    trailing periods and is left out, with its colon, when empty; the window
    reads *when its stage's dates are set* while there is none valid. The
    page's script redraws it on every edit of the gate's name, description or
    dates, or the stage's. Once the gate's session has opened it is frozen as
    sent (`data-fixed`), though the dates may still change.
  - **Removing a gate set up in Review Robin** (or changing its stage's
    kind) whose rosters are not sent asks first: the draft there is discarded once Process is saved, with any
    instrument built in Review Robin. Review Robin's discard
    (`spec/handoffs.md` §6b) refuses anything else, so a gate with rosters
    sent or an opened session is never discarded. Process warns; for a made
    exercise's gate its *Save* then posts the discard of the empty draft from
    the browser (`rr_store.discards`) and says how it went once *Saved.*
    shows: discarded, or kept with Review Robin's reason, a draft the operator
    deletes there. Nothing is retried or stored. A sample's gate discards
    nothing.
  - **Set up in Review Robin** (*Secondary*), the Evaluations card's step and
    label (the author's browser check, 2026-12-14), sits in *Method*, outside
    the gate's lock, so a published stage's locked gate is the one to set up. It is off, its reason in its
    title, until the exercise is published, the gate is saved and no field
    is one Review Robin would refuse (`stages.field_problems`); it is also
    off while the page holds unsaved changes, as the gate is set up as
    saved. A click posts *Set up* to the gate's `…/evaluations/<gate>/rr`
    (the Review Robin card's route), with the gate's derived name and code
    (ruling 56) and the revision the page loaded with. For a made exercise
    the server prepares the transfer and the page sends it to Review Robin
    and posts its answer back, as the card does ("The Evaluations page"); the
    tab opened during the click shows Review Robin's holding page, then the
    session by its code
    (`…/reviewrobin/operator/sessions/by-code/<code>`) once Review Robin has
    received it, and is closed if the set-up is refused (its reason shows
    beside the button). The button then gives way to *Open Review Robin
    session ↗*, as it does for a gate already set up or sent. On a published exercise, a saved gate's
    *Method* also links to its Review Robin card on Evaluations (*Its Review
    Robin card on Evaluations →*); a replicated stage's gates, not yet saved,
    have none. A replicated stage's gates start off until
    saved. The set-up is the card's, saved on the server; a sample's is
    simulated.
- **The outcome** is named by its stage; its one date is the stage row's *On*
  (a milestone, "Dates are typed"). Its sub-cards: *Values* (a row each,
  *+Value*, *Remove*; the list's order is the order of its values; rows, not
  one comma-separated box, because a value is keyed; those of an outcome
  released or set to be are fixed, and one may only be added after them,
  until its release is withdrawn on Dossiers, segment AD7A; the save refuses
  the same, and the outcome's removal, `process_store.save`), *Combined results*,
  *Rule*, and *When released*. *Combined results* is a weight per gate's
  numeric result, as percentages, and is hidden under two weighed results;
  weights that all sit at 0 are no combined result, flagged only when a rule
  reads one. The combined result is the weighted average (`stages.combined`): a
  gate the dossier was not entered into is left out and the other weights are
  rescaled; a gate it was entered into with no result yet, or whose entry is
  undecided, leaves the combined result blank. Scope is the gates since the previous outcome (ruling 13); the
  weights follow as gates are added, removed or moved, a new gate takes what is
  left of 100, and the item says when the gates changed. *When released*, per
  audience, *Applicants* and *Evaluators* each with *Update timeline* and
  *Send email*. *Update timeline* decides whom its release reaches
  (`Outcome.reaches`; segment AD7A, R8): Applicants alone on a new outcome.
  An email needs it, as it must not point to a page that shows nothing:
  ticking *Send email* ticks it, unticking it unticks *Send email*, and the
  save refuses an email without it. With neither ticked the head reads
  *Reaches nobody*, and it cannot be released. The ticks are fixed with the
  stage's other settings once it is published, and a change is read when the
  outcome is next released. A release still to open follows the ticks as saved, and
  is taken off when neither is left (`process_store._follow_ticks`). Whether it is released is set on Dossiers.
- **The rule editor** (*Add a rule* / *Edit the rule*, on a gate or an outcome).
  A rule is **branches** (ruling 30): *if … then A; else if … then B; …
  else Z*. Each branch is a row per condition, joined by AND, with its own
  *+Condition* and *Then*; *+Else if* adds a branch, *Remove branch* drops
  one, and a branch whose last condition goes is dropped; the rule has one
  *Otherwise*. The first branch whose conditions all hold decides, none
  holding gives *Otherwise*; a one-branch rule is a single *if … then …,
  else …*. *Decide by hand* clears it. Conditions:

  | On | Kinds |
  |---|---|
  | A gate | Status; the applicant's last N submitted; an earlier outcome; a form answer |
  | An outcome | A named gate result (`≥` / `<` a number, or *is* a list's option); entry at a gate; the combined result; an earlier outcome; a form answer; the best N |

  - **A form answer** is the application's answer, as submitted, to a
    choose-one *List* question of Form, *is* one of its options (a Create
    dossiers dossier's, of its submitted application); a *Show only* question
    is not offered, its field being. It also
    reads a Create dossiers dossier's choose-one *List* field, named by the
    field's label, *is* one of its options (`sample_data.rule_lists`); the
    value is read off the dossier itself (`dossier_fields.rule_values`), a
    field once *Choose any* holding one pick read as that pick, and a retired
    field's stored values never read. A condition naming a field no longer
    kept as a choose-one *List* field is flagged on the Outline, and a save
    that would leave it so is refused, as a removed question's is.
  - **The best N** (`top`, an outcome's) ranks, by a gate's numeric result,
    the dossiers its branch reaches and keeps the N highest; a tie at the cut
    takes every tied dossier, and Dossiers' proposal says so (*21 at the cut
    of 20: tied*). Fewer than N take them all. A dossier not entered at the
    gate has no place in the ranking and falls to the next branch; while any
    dossier the branch could still take lacks a result, the branch waits and
    proposes nothing.

  A gate's *Then*s and *Otherwise* are *Entered* / *Not entered*; an
  outcome's are its values. The item's line reads as Dossiers' header does
  (`stages.rule_text`), *Decided by hand* for none. A rule names every target
  by key (gate, result, outcome, value, form question), so moving a stage or
  renaming a question keeps its meaning. A form condition and a nominated
  source name a question by its `q<n>` key ("Saving Form"); the editor offers
  the questions by label. One stored before keys may name a label, read
  through to the key of the question that carries it and written back by key at
  the next Process save.
  - **Checked on the server** (ruling 78; `rules.py` and `stages.rule_problems`
    are the only rule code; no page evaluates a rule). The page posts its
    snapshot to `…/process/problems` and shows what comes back; nothing is
    kept.
  - **Flagged**, on its item and in the Outline: a rule that reads a later
    outcome or a gate outside its outcome's scope; a form question gone from
    Form, or no longer asked as a choose-one *List* (shown "(removed)" in
    place of its label), or an answer not among its options; a best N that is not a whole
    number or ranks by a result that is not a number; deciding or comparing
    with a value its target lacks; a count or threshold that is not a number.
    It is saved as left and flagged again. Weights that are not numbers or do
    not total 100 are flagged likewise.
  - **Refused at save**, not flagged: a rule naming a gate, result or outcome
    the snapshot drops, a form condition naming a question the form no longer
    asks as a choose-one *List* ("Saving Form"), and a gate's rule reading a gate (a gate never reads
    a gate). The refusal names the rule and the target. A rule is never
    rewritten to match a removal: it means what it says.
  A rule or weight names a gate's *result* (`stages.result_label`, *Rating at
  Peer Review*), and Dossiers' headers say the same: a number (a mean,
  median, sum, count, share, or a numeric field's lowest, highest or entered
  value) is compared and weighed, a list matched, a string offered to
  neither (`stages.comparable`). Only numeric results take a weight.
- **Stage status** (ruling 35; author, 2026-11-18). Each stage is *Draft*,
  *Published*, *Overdue* or *Completed* (`locks.stage_status`); the operator
  declares only Draft and Published (`Stage.status`), the rest follow from its
  end and its items, against now (midday of the exercise's today, `sample_data.midday`; for
  the stage holding the form, the time itself, as the form closes then, `sample_data.now`; the page's script
  derives them again as an end moves). The status box, in the card's body, and
  its chip carry it.
  - **Publish stage** takes a Draft to Published, and is disabled, saying why,
    while `locks.publish_problems` names anything, which the box lists: the
    stage has no start and end (an Outcome's, no date; Create dossiers asks
    for none), or ends before it starts; an item's dates (above); the stage before it is not published (a stage is never published
    before the one before it); a form with no questions; a gate with no
    evaluators, a source with none to give, a
    Total outside its sources' bounds (a gate with no result is to be named too,
    ruling 24, and is not yet: it publishes, then waits at *No result yet*); an outcome with no values; any rule that
    reads what no longer holds (`stages.rule_problems`). A stage added on the
    page waits to be checked until saved. Neither an Exercise code nor a
    Description is required. A save that leaves the stage holding the Form
    *Published* freezes the form ("The Form page", "Published form").
  - **Completed** and **Overdue** are derived, never set: once the stage's end
    has passed it is Completed when every item is complete (each
    gate's results in, the outcome released; an open form closes with its
    stage, and one never opened is outstanding)
    and Overdue otherwise, saying *Waiting on* what is outstanding
    (`locks.outstanding`). Items done
    before the end leave it Published until then. Moving the end, or an item's,
    past now makes it Published again: an **extension** is how a stage is kept
    open or reopened. Create dossiers has no end: published, it is Completed
    at once.
  - **Revert to draft** takes a Published stage back, with a reason (required;
    audited as `exercise.stage_reverted` with it), from the last published stage back, so no Draft precedes a
    Published one. Its confirm says an opened gate stays fixed and how many
    submitted applications stay submitted (`locks.revert_warnings`).
  - **The exercise's status** is derived (`locks.exercise_status`): Draft while
    every stage is, Completed when every stage is, otherwise Published. The
    lobby's *Status* chip, the status row and Home read it. Closed and Archived
    are stored, each an Owner's move ("Exercise Home").
  - **A published stage fixes**, each control disabled with its reason
    (`locks.stage_lock`, `item_lock`; one source, so no page disagrees): its
    name, *Kind*, *Starts*, *Shown to candidates* (each gate's too) and its
    place in the order; adding to it and deleting it; and every setting of
    every item (the form's emails, a gate's name, rule, sources, fields and
    results, an outcome's values, rule, whom its release reaches and release
    emails), also a gate's own start. Only ends stay editable (the stage's *Ends*, or an Outcome's
    *On*, a group gate's own *To*), a stage's own fix being a revert. A gate whose session has opened is
    fixed whatever its stage's status. Draft stages stay fully editable.
  - **Elsewhere**, the same locks: Form is read-only ("The Form page"),
    Dossiers fixes an opened gate's cells and gates *Released* on owed emails
    and on its reaching someone ("The Dossiers page"), and Home fixes blind review ("Details").
- **The Outline** lists a line per stage (number, kind tag, name, dates; a
  lone gate adds its evaluators), a group's gates beneath it, the counts
  (stages, gates, outcomes) and every problem, among them a gate
  with no evaluators. A stage or item is a button: it opens its card and goes to
  it. *Save* and the *Unsaved changes* marker sit at its foot, kept as Form's
  are (ruling 23): a warning on leaving with changes pending.
- **Saving Process** (`applydesk/process_store.py`; the post is
  `routes_operator.exercise_process_save`, a same-site JSON post of at
  most `web.MAX_BODY`). *Save* is live on every
  exercise and keeps the page's whole snapshot in the
  database, replacing the draft (ruling 23); a reload or a restart shows it.
  - **One transaction**, under the exercise's row lock, guarded by
    `exercise.process_revision` (0 until the first save). The post names the
    revision the page opened at; an older one is refused with a 409
    (*Process was saved since this page opened; reload*), nothing merged.
    Two first saves meeting are refused likewise. An archived exercise is
    refused. Every refusal is a 400 naming why, bar the stale one.
  - **Checked** as before the store (the limits and shapes of the post:
    20 stages, 10 gates a stage, 50 in any list, at least one stage;
    refused as having no shape to be kept in: a date range with one end alone,
    a weight that is blank or not a whole percent, an evaluator count that is
    not a whole number, a result reading a field its gate lacks, a panel
    source the exercise lacks), then ruling 15's shape (`stages.problems`, the first-stage rule included),
    dates that run backwards, two items sharing a key or an outcome two
    values of one label, and rules naming a removed target (above).
  - **Keys** (ruling 37). A stage, gate, outcome, gate field, result and
    outcome value keeps its key across saves, whatever its position; the
    server mints the key of a new one (`s<n>`, `g<n>`, `o<n>`, `f<n>`,
    `r<n>`, `v<n>`), and a key a page minted for it (`gnew1`) never reaches a
    row. A stage's, gate's or outcome's key is never reused within its
    exercise: what a save drops is retired, not deleted, so an old link
    404s rather than reaching a new gate. A field, result or value a save
    drops may be added back and takes its row again. A sample exercise's
    own keys count as held, and its timeline is recorded by the seed
    (`cells.store_sample_timeline`) so the cells it records name their gates
    and outcomes.
    Evaluator sources and outcome weights are replaced by each save.
  - **Published stages** (ruling 35). The server refuses what the page
    disables on a published stage: removing it, changing its name, start or
    *Shown to candidates* (a gate's too), adding a gate, outcome or form to
    it or taking one off, and changing a gate's or an outcome's settings: a
    gate's all but its end, an outcome's all but its *On*, their rules and
    the outcome's values and weights included. So too the emails its form or
    outcome sends, and, with the Form, *Max dossiers per person*. An opened
    gate keeps its settings whatever its stage's status (ruling 29), its
    own start too while it has one: left alone in a draft stage it takes the
    stage's. The
    save compares what the page would draw, so one that changes none of it
    is never refused. Ends stay editable. Reverting a stage to draft goes
    with the save that records it, audited with its reason
    (`exercise.stage_reverted`); that save may change the stage's gates,
    outcome and emails, while *Max dossiers per person* waits for the next.
  - **The form's window and state** are on the stage holding the form: its
    `starts_at` and `ends_at`, and `form_state`; that stage is their one
    source. A form moved to another stage takes its state with it, and the
    state it is first stored with is the exercise's (a draft's `draft`,
    a published one's `open` or `closed`).
  - **Audited** as `exercise.process_saved` with the counts of stages,
    gates and outcomes saved and retired, and the new revision.
  - **The emails it ticks** are recorded with the save, in its transaction,
    for every exercise (`email_store.save_sends`; "The Emails page"). A
    panel made with *+New panel…* is
    stored with the save, on a sample too ("The Panels page").
- **The outcome values editor.** An outcome's values are rows, each carrying
  its key; a renamed value keeps its key and the page rewrites the rules
  naming it, so a rename changes no stored rule. A value whose label no row
  carries a key for takes its old label's key if unclaimed, else a new key;
  carried keys are assigned first, so reordering rows hands no key to
  another value. A removed value's key stays on its retired row.
- **The *Create dossiers* item** (rulings 77 and 83, `applydesk/candidates.py`; *Candidates* in code): people
  kept by hand, each holding the dossiers added for them, shown as a stage
  item with a count, one row of *Add people*, *Dossiers per person*, *Add*
  and *Upload CSV…*, and a count line, *34 dossiers for 12 people · Manage
  on Dossiers →*. The entries are rows of the Dossiers page's one table
  (author, 2026-11-27), before and after publishing. A Form after it invites
  from its dossiers (the Form's *Who may apply*). Its dossiers enter
  gates like any other (*Dossiers*, below). It is a stage of its own, the first, undated and never
  shown to participants, on neither timeline; at most one stage holds it
  (`stages.problems`). Its *Kind* option is greyed with its reason once an
  exercise has one, and changing its stage's kind removes the item, not the
  list. It still publishes, which is what creates its dossiers. Each add and removal is made at once, audited, not waiting
  for *Save*.
  - **No most per person** (author, 2026-11-27): *Max dossiers per person*
    is the Form's alone; a person holds as many dossiers as are added.
  - **Search** is the people search of ruling 75 (`applydesk/directory.py`:
    people on record, then the directory, a person on record by address
    alone whom the directory finds offered as that account so a pick takes
    its name; a failed directory search says
    so). *Add people* is the *Add invitees* box (author, 2026-11-27): names
    or emails separated by commas, each found a pill, suggestions as a name
    is typed. *Add* makes *Dossiers per person* entries (1 to 20) for each
    pill, added as `search` (`candidates.add_many`); an entry without a
    title is *Dossier n*, numbered after the ones the person holds. More
    than that is the CSV's or the Dossiers page's.
  - **CSV** (`applydesk/dossier_upload.py`) has an *Email* column and, if
    given, a *Name*, a *Title* and a column for each dossier field (any case,
    any order), one dossier a row, at most 2,000 rows. A column whose header is
    a field's label (any case, trimmed) fills that field; any other column is
    ignored, and the reply says which (*Columns not read: …*). A row without a
    title is *Dossier n*, `n` its place among that person's rows in the
    file, so the same file matches the same entries again; a person may be in
    it as often as they are to hold dossiers, each with its own title. The
    file is read whole before anything is written.
    - ***Upsert* or *Replace*.** A row matches a live entry by its person
      (named by address or sign-in name, so an alias matches; an address the
      directory resolves names that account's person) and *Title* (case
      ignored). *Upsert*: a matched entry's fields take the row's values, an
      unmatched row adds an entry, nothing is removed. *Replace*: as *Upsert*,
      and every live entry no row matches is removed as by hand (its dossier
      retired, ruling 83). A column absent leaves a matched entry's value as it
      was; a blank cell clears it, unless the field is *Required*, when it is a bad row.
    - **Preview, then confirm.** Choosing a file asks first: the confirm says
      how many rows the file holds and what *Upsert* would add and change and
      what *Replace* would add, change and remove, with *Upsert*, *Replace* and
      *Cancel*. Nothing is written until one is chosen. The preview is the
      upload run as *Replace* and rolled back, so its counts and bad rows are
      the upload's own.
    - **A bad row refuses the whole file**, nothing changed, each listed back by
      row number: an address that is not an email address, a title twice for one
      person, a cell its field's rules refuse (naming the column; the Form's own
      checks, `submissions.problem`), a quote left open (the file is read
      strictly, and the rows after it are not read), more rows than allowed. A
      *Required* field's column absent from the file is refused once, not row
      by row. A field's column twice, a file with no *Email* column, an empty
      file or one that cannot be read is refused whole likewise.
    - A List cell separates its options with commas; a *Choose one* field
      takes one.
    - **The directory.** Before anything is written, each distinct address is
      looked up in the directory (`applydesk/directory_check.py`; the route,
      not the service, asks). One found, by mail or by UPN, is bound to its
      account's person (`people.from_directory`; a pending person on that
      address is bound in place). One not found, or matching several accounts,
      is made a pending person (`people.pending`) and counted, never refused;
      a name fills a pending person's blank name. Two addresses that resolve to
      one account are one person. The reply's `said` is the counts (*n added, n
      changed, n unchanged, n removed*) then one directory line (*Directory: n
      found, n not found, n matching more than one account, n on an account
      already on record under another address, n not checked (why)*; *Those not
      found are kept, unverified.*), and the upload is audited as
      `candidate.imported` with the counts and its mode. With no directory to
      ask (no token, a refused sign-in, no tenant) the file saves with every
      address *not checked*; an expired sign-in (`unauthorized`) saves nothing
      and asks the operator to sign in again. Entries added are `csv`.
  - **Dossier fields** (`applydesk/dossier_fields.py`), a sub-card of the
    item, as a gate's *Response fields* are: what each dossier carries beyond
    its person and title, field by field. Each field has a label, a type, the
    type's bounds or options and *Required*, and is
    added with *+Field*, edited in its row and removed with *Remove*. The types
    are the Form's that a CSV cell can carry:

    | Type | Settings |
    |---|---|
    | String | Max length |
    | Integer, Decimal | Min, Max, Step |
    | List | Options (comma-separated), *Choose one* / *Choose any* |

    Photo and Select people are not offered: a cell carries neither a picture
    nor a resolved person. A String takes a maximum length alone.
    - **Keys.** The server gives each field a key, `d<n>`, past every key the
      exercise has held, and never reuses one; a rename keeps the key, so a
      rule or a Form question naming it follows. A removed field is retired
      (ruling 74), its stored values kept and never read. At most 40 fields.
    - **Saved with Process's *Save***, with the page's revision and under the
      exercise's lock, as the item's other settings are, not at once; audited
      `dossier_field.saved`. A page sending none leaves them as they are.
    - **Fixed while Create dossiers is published**, before and after a save:
      every control is disabled with the reason, and a save changing a field
      is refused. Reverting the stage to draft opens them.
    - **A change that held values would break is refused,** naming one: a type
      change, narrowed options, a tighter bound or length, once an entry's
      value for the field is held. Widening stays open, and so does *Required*:
      a blank is not a held value, since an entry added through the search
      starts blank.
    - **A save refuses** a field with no label, a label past 200 characters
      or one of *Email*, *Name* and *Title* (the CSV's own columns, any case),
      two fields of one label (any case: a CSV column names one), a List with
      no options, a bound that is not a number or a minimum above its maximum.
    - **Values come from the CSV**, and from a submitted application's
      *Pre-fill, editable* answers ("Applying"). None is edited by hand; an operator's
      change is a re-upload, which may overwrite a written-back value. An entry
      added through the search has every field blank until an upload fills it
      (an *Upsert* row with its address and title). An upload while the stage
      is published still fills fields and adds entries; *Replace*'s removals
      follow removing by hand.
    - **Readers.** Dossiers, a dossier's own page, Extract and a rule read them
      ("The Dossiers page", "Extract data", the rule editor); a Form question
      may draw on one ("The Form page").
  - **Recheck the directory** (`recheck` action on the same route) asks again
    for the entries' people still pending, those found are bound, and the
    reply names the counts in the same line, *Rechecked.* first. A person
    found on an account another person already holds by its other address
    stays pending and is counted as held, not found. An expired sign-in
    refuses it; nothing asked is not audited. Audited
    `exercise.directory_rechecked` (`context.list`: `candidates`). The button
    is in the *Add people* row on Dossiers.
  - **Dossiers.** Each entry is one dossier. Where the item is the first of
    the first stage (`dossiers.feeds_gates`), its dossiers are minted with
    their own IDs once the exercise is published (`dossiers.sync_candidates`)
    and on each later add, a CSV minting once for the file; a timeline never
    saved mints nothing. A dossier made this way has an operator page of its
    own ("The Dossiers page"), its ID a link on Dossiers; its `/me`
    counterpart opens for the evaluators paired with it (segment AD4F).
  - **Remove** retires the entry and its dossier; adding the person again
    makes a new entry and dossier (ruling 83).
  - A Form after it invites from these dossiers: a live entry admits
    its person, checked on every start, save and submit
    (`eligibility.may_apply`).
- **Emails** (ruling 16). Process picks no template. Each email ticked, the
  form's receipt and reminder or an outcome's *Send email* per audience, is a
  template owed on the Emails page, named for its stage (*Review: Outcome ·
  Applicants*, *Call for applications: Receipt · Applicants*), one section each
  in timeline order with a *Written* or *Owed* chip (`workflow.emails`). Each
  saved tick is followed by *Template →*, to its card on Emails (ruling
  65); a tick not yet saved has none until Emails lists it. An
  outcome with an owed email, or one that reaches nobody, is not ready to
  release. `workflow.steps` records which audiences' emails are not written, but no page shows it
  until a Workflow card returns; meanwhile the *Owed* chips and the status
  row's Emails pill do. Template text is written on Emails; "The Messages page" says when
  each goes.
- **Preview** of the timeline the cards describe is not built.

## The Visibility page

Setup, after Process (`…/<id>/visibility`, ruling 79; `applydesk/visibility.py`,
`applydesk/visibility_grid.py`). Who sees what of a dossier is set here and
nowhere else: neither a Form question nor a dossier field carries a switch.

- **The grid** is items as rows and views as columns, a checkbox per cell. With
  no questions, dossier fields, gates or outcomes it says nothing is there to
  show yet, linking to Form.
  - **Rows**, in order: *Form* (each question, a photo question its own row,
    labelled by its title alone; text blocks and *Show only* questions
    excepted, the latter's field having its own row), *Dossier fields*, then
    one group per gate, *Gate: <name>* (each result, then *Entry and its
    reason*), and per outcome, *Outcome: <name>* (*Decision's reason*), in
    Process order.
  - **Columns**, in Process order: each gate's *Evaluators* (every evaluator
    paired at that gate, whatever panel they came from), and each outcome's
    *Candidates* and *Past evaluators*. An outcome's two columns each carry
    *Continue*, *Add* or *Reset*: *Continue* keeps what the previous outcome
    showed that audience and names nothing of its own (its cells are off); *Add*
    shows that and its own ticks; *Reset* shows its own alone. The first
    outcome's *Continue* starts from nothing.
  - **A cell a view may not name is greyed**: an item written at or after the
    gate or outcome (a gate's own results are never in its own view; a later
    Form's answers are in no view of a gate or outcome before it).
- **Ceilings** (ruling 71), a column on each Form question and dossier field:
  *No limit*, *Never to evaluators*, *Never to candidates* or *Operators only*
  (both). A ceiling greys the cells of the audiences it bars and no view may
  name the item past it. Gate results, entries and outcome reasons have none.
- **Seen by no one but operators** flags a row no view shows. A new question,
  field, gate or outcome starts in no view; a removed item leaves every view.
- **Shows the answer to <question>, set <ceiling>** flags a dossier field some
  view shows to an audience barred by the ceiling of a *Pre-fill, editable*
  question that writes to it. It warns and does not refuse: the question and
  the field each keep their own setting (author, 2026-12-30).
- **Save** writes the whole grid with the views' own revision
  (`visibility.revision`) the page opened at; one saved since is refused (409), as is an archived exercise, a cell or
  mode the page does not offer, and a ceiling on a question the Form never saved
  (*Save the Form once…*). *Saved.* shows under the button. Audited
  `exercise.visibility_saved`.
- **Before the first save** each gate's view is the seed, kept as view `*` in
  `view_item`: what the retired *Shown to evaluators* switch showed (a sample's,
  stored by `visibility.seed_sample`), or nothing for a new exercise; outcome views are
  empty. The first save replaces it.
- **Who reads what.**
  - **An evaluator** (`/me/exercises/<id>/dossiers/<dossier>` and its photos)
    reads the union of the views of the gates that admit them, a photo served
    when its question is in the result. The page's *Shown to evaluators* lists
    those answers; *From earlier stages* lists the gates' results and entries and
    outcomes' reasons the views name. An operator opening it (*View as
    evaluators see it*) sees every gate's view together.
  - **A past evaluator** (their gate's results are in, `evaluators.past_gates_for`)
    reads the dossier again, read-only, once the views are saved and an outcome
    released to evaluators comes after their gate and the current *Past
    evaluators* view names something. On the dossier they see that view alone, resolved over the
    outcomes released to evaluators in Process order, not what their gate showed
    them; the value each such outcome gave it is on the exercise page's table
    (the *Dossiers to review* card), by its release, not by a view. The read is
    recorded as *opened again*.
  - **A candidate** reads their own submitted form always, and *From the
    evaluation* (see "The applicant's application"): the current *Candidates*
    view over the outcomes released to applicants and decided for them. A line
    naming no audience releases to both. *Never to candidates* binds what an
    outcome may open, not the candidate's own answers.
  - **Operators** read everything.
  - Blind and Confidential are unchanged: a view governs answers, not the name
    or the email.

## The Panels page

The Setup tab for everyone on the exercise's panels (rulings 19, 20, 22, 23),
`/operator/exercises/<id>/panels`. A **panel** (`sample_data.Panel`: key,
name, members) is a named roster Apply Desk keeps: an assessment panel, the
evaluator pool, the interviewers. Every panel is generic (ruling 39): what
it does comes from where it is used (a Select people question, a gate's
evaluator source), never from its key. Form and Process hold a panel's
*key*, not its name, so a rename follows everywhere. Panels laid out as Review Robin's
roster pages: a roster card, then one full-width table. Every move works in
the browser; nothing is kept until the page's *Save* (below).
A panel made on Form or Process appears here once that page is saved.

- **The roster card.** *People* (the count of rows), a pill per panel with its
  count, how many panels are in use, and *Manage panels*. Problems list under
  it: an email not found in the directory, one listed twice, a panel in use
  with nobody on it. *Recheck the directory* on the card asks again for the
  saved roster's people not yet matched to an account, those found are
  bound (counts as Create dossiers' *Recheck*, `exercise.directory_rechecked`
  with `context.list` `panels`), and the page reloads with the reply's line.
  The page refuses it (*Save first, then recheck.*) while anything is
  unsaved. An expired sign-in refuses it.
- **Manage panels** opens a card of actions (ruling 23), where Review Robin
  has *Unlock*:
  - *Panels*: each panel's name edited in place, *Copy emails* (its addresses,
    comma-separated, to the clipboard) and *Retire*, disabled with its
    reason while a question or gate uses the panel. Each shows its count and
    *Used by* (*Gate 1 · Peer Review*) or *Not used yet*; a panel an opened
    gate uses says that gate keeps it.
  - *Add new panel*: *Name*, then *People* (*None: a blank panel* or *Copy
    from* a panel). A blank panel takes *Members* in the token box Form's
    *+New panel…* has; a row is added for anyone not yet in the table.
    *+Panel* is Secondary.
  - *Upload*: *Upload CSV* and *Download CSV*. The CSV has `Name`, `Email` and
    `Note` and a column per panel by name, marked for each member. The file's
    addresses are first asked of the directory (`POST …/panels/lookup`; it
    saves nothing, and an expired sign-in imports nothing). People not found
    are added unverified and named; a row is one person by the address they
    will hold, so a UPN the directory resolves to its mail meets that mail's
    row, their panels joining.
  - *Cancel*, *Save* and *Close* at the card's bottom right. A rename, a
    panel added and a panel retired wait for *Save*: each is marked *not
    saved yet* (a retired panel's heading and chip struck through), and the
    columns, pills and menus follow at once. *Cancel* takes them back, with
    the rows an added panel brought (a row kept with its own ✓ stays); neither
    closes the card. Enter in a name box is *Save*, Esc puts that name back.
    *Close* asks first while any waits. *Copy emails* and the CSV act at once.
  - Whatever ✓, ×, *Save* or an import changes is on the page only until the
    page's *Save*: ✓ says *kept on this page* (*nothing changed* on an
    untouched row), *Unsaved changes* shows beside the page's *Save*, and
    leaving asks first, as it does while a ticked row holds changes ✓ has not
    kept. ×
    on a member of a panel an opened gate keeps (as kept, not as ticked
    while editing) asks before removing them.
- **The table.** Above it, in two columns (ruling 65): on the left, *Show
  columns:*, a chip per panel, pressed while its column shows; on the
  right, *Filter* (matches name, email, note and the names of the panels a
  row is on; a row being edited stays in view) with *Add new* under it,
  which opens a blank row at the top (an imported row joins the end). Columns:
  a select box, *Name*, *Email*, *Note*, one per panel and a ✓ and × column;
  *Name*, *Email* and *Note* sort with ↕, three-state with shift-cascade, as the gate page's; an
  empty roster shows the empty-state card in the table's place. A panel's heading carries its count
  and an *Opened* chip once a gate it feeds has opened (`workflow.panels_sent`),
  the chip's tooltip naming those gates; the heading's tooltip says *Used by*
  or *Not used yet*.
  Widths are fixed, so selecting a row moves nothing.
- **Editing a row** (ruling 22; how Panels keeps an edit, ruling 23). A row
  is inert until its box is ticked: then its cells are edit boxes and its
  panel ticks live. Several rows may be ticked at once. ✓ at the row's end
  (Enter too) keeps its changes on the page; unticking without ✓ puts the row
  back, and a new row never kept goes. A verified email, found in the
  directory, is a pill, clicked to change it; unticked it reads as text, red
  when the directory has no such person. A member is a pill on load when a
  bound person holds the address (`panels_store.bound_among`). The email
  box's typeahead is the directory's people search (`GET …/panels/search`:
  people on record and bound first, then the directory; a failed search says
  so), not the sample institution; a person picked there is already found.
- **Checks.** An email is required, found in the directory and listed once.
  A typed entry must be found: looked up as typed (`…/panels/lookup`, or
  a name searched), or picked from the typeahead. An unchanged
  unverified row already on the roster (an upload's not-found address) may
  be kept with ✓.
  When the directory cannot be asked the row reads *Not checked in the
  directory*, not *Not found*.
- **Save** (`routes_operator._save_panels`; `applydesk/panels_store.py`),
  for every exercise: the page's panels and roster are
  kept in the database, and a page saved says *Saved.*.
  - **Revision.** The page carries the `exercise.panels_revision` it opened
    at (read before its panels). A save from an older one is refused whole
    (409; *Panels was saved since this page opened*): nothing merges. A save
    returns its new revision, which the page keeps, so edits made while it
    was on the way can be saved next.
  - **One transaction** under the exercise's lock, audited as
    `exercise.panels_saved`. Refused on an
    archived exercise.
  - **Refused** by the page when a row or a *Manage panels* change is still
    open (✓ or *Save* or *Cancel* it first). Refused by the server (400):
    - a panel with no name, a name over 80 characters, a name a CSV column's
      (`Name`, `Email`, `Note`; any case) or two panels with one name (case
      ignored);
    - a row with no email address, or an address on two rows;
    - a tick naming a panel not on the page;
    - retiring a panel a Form question or a gate uses;
    - more than 50 panels or 2,000 people (the author's ruling).
  - **Keys** are `panel-<n>`, minted by the server for a panel the page made
    and never reused: a retired panel keeps its key, so a question or gate
    naming it reads as missing, never as another panel. A page's own
    placeholder key (`made-1`, `new-1`) never reaches a row.
  - **People.** Before the transaction, Save asks the directory about the
    members no bound person holds (`panels_store.unbound_addresses`) and
    binds those found (`people.from_directory`); a roster already bound
    costs no lookup. Any other address is matched to a person on record, else
    made pending (`people.pending`), as Create dossiers' CSV is, never
    refused for not being found. An expired sign-in saves nothing (400,
    *Sign in again, then save again*); with no directory to ask the roster
    saves unbound. An account's mail and its UPN on two rows are one member,
    kept once and on every panel either row ticks. The note belongs to the person's row, not to each panel.
    A name left blank is stored blank and shown as the address. A row ticked
    on no panel stays on the roster; a row removed retires its entry and
    memberships, and adding the person again revives them.
  - **Sample exercises.** The sample's panels stand until the first save,
    which records them with the page's changes and keeps their keys.
  - **After a save** the page reloads to hold the keys kept.
- **A panel made on Form or Process** (*+New panel…*) is stored with that
  page's own save, for every exercise (a sample's included), in the same
  transaction and under the
  exercise's lock, so a refusal of either keeps neither. It is minted a key,
  named and capped as above, its members join the roster, and a panel the
  exercise already holds by that name is that panel, not a second one. A
  save naming no new panel writes no panels save. Its members box still
  checks against the sample institution, not the directory (deferred).
- **An opened gate** (`workflow.gate_opened`: its Review Robin session has
  opened, ruling 29) keeps the roster it opened with: its panel says so here,
  with an *Opened* chip, and on Process. Every panel source of a gate counts
  (`stages.gate_panels`), for *Used by* and the *Retire* guard too.

## The Dossiers page

At `/operator/exercises/<id>/dossiers` (the Applications page until ruling
25): a row per dossier: an application's where it has one, else one created by
hand (*Create dossiers*, ruling 83), which stays one row with the application
a later Form takes for it; before any is made, the rows are the
sample's applications. A row is named by its *Dossier* ID, linking a submitted one
to its operator page (below), with its *Application* ID under it; a draft has no
dossier yet (ruling 32) and says so. Search reads both IDs, the cells,
proposals and messages name the row as it shows, and the CSV keys rows
by Application ID. The dossier page shows its
Dossier ID, as Review Robin does for a confidential gate.

**A dossier's operator page** (`…/dossiers/<dossier>`, ruling 64): under
Dossiers, its breadcrumb back there, as Review Robin's drill-ins. Read
only: its *Application* (applicant, email, status, Application ID), its
row's *Gates and outcomes* (each column's chip and note, as Dossiers
holds them), and its answers split into *Shown to evaluators* and *Not shown
to evaluators* by what any gate's view names (`visibility_grid.evaluators_split`;
before the views are first saved, the seed), both cards of the version the
application answers (`applications.answered_form`), not the live form, so a
question edited since is read as it was asked; a photo question draws its
picture ("Photo answers"), shown or not. *View as evaluators see it
↗* opens the dossier's `/me` page, the one evaluators open (every gate's view
together), in a new tab,
as Review Robin's *Open reviewer surface*. A draft has no dossier (ruling
32), but for one returned to draft, which keeps its own; either way the page
is a 404. A withdrawn application's still answers. An **Earlier versions** card
follows once the application was submitted more than once (AD3, R4): each
version but the one the page shows, newest first, folded (so every one on a
Create dossiers dossier whose application is a draft again or withdrawn, and
those of an application since replaced, by its ID), with when it was
submitted and its answers under the questions of the form it answered
(`versions.earlier`, `extract.version_answers`). A picture is drawn while the
application still holds the same one (by file name alone for an application whose
answers the page does not show), else *Picture since replaced*, *Picture since removed* or *Picture deleted*. It is on no page an evaluator or applicant opens. An **Earlier results** card lists
its released results since corrected or withdrawn ("Changing released results").

**Submitted again after a gate was sent** (AD3, R4; `versions.newer`). A gate's
latest received send notes the version each dossier entered with. Where the
dossier's submitted application now has a later one, the operator is told
*Submitted again on 4 Mar, after this gate was sent (version 1 sent, version 2
now)*: under the gate's cell on Dossiers, on the dossier's page, and in a card
on the gate's page, by Dossier ID; Evaluations' *Gates* table counts them. Where
a Create dossiers dossier's noted application was withdrawn and another
submitted, it reads *A new application was submitted on 4 Mar, after this gate
was sent*. A review already given stands, and no record says which version an
evaluator read: the operator decides whether to ask again, and the dossier keeps
its entry there, as clearing it would hold up a gate under review. Nothing is said
while the application is a draft again, once a re-send notes the later version
(a re-send with nothing else changed is refused, so the note then stays), once a
detached gate has a new session, or for a gate sent before versions were kept.

**A Create dossiers dossier's own page** (same route, by its Dossier ID,
linked from the ID on Dossiers): its *Created by hand* card (person, email,
title; the person marked *Redacted to evaluators* in a blind exercise),
its *Application* card where a later Form has taken one, its
*Gates and outcomes* as a dossier's, and its dossier fields under *Shown to
evaluators* and *Not shown* by whether any gate's view names the field (before the
views are saved, all *Not shown*), a value read from the entry
(*—* when blank), then the application's answers split the same way, once
submitted. Read only: the fields change by uploading a CSV on Process's
or Dossiers' *Add people* row, or by the application's submit. *View as
evaluators see it ↗* opens its `/me` page, as any dossier's does.

A control surface (ruling 23), worked down its columns. The whole table is
locked until *Unlock*; then every cell, *Set ticked rows*, *Apply rules…*,
*Upload CSV* and each outcome's *Released* are live, but for the fixed ones
below. *Discard changes* puts the table back as it was when unlocked, then
*Lock* saves what changed (below); meanwhile a count of the changes shows, and
leaving the page with changes pending asks first. *Return to draft* is a submitted row's own (Outline-amber)
until a gate after the Form holding its dossier completes, as withdrawal is, and *Return
ticked to draft* (Outline-amber) the ticked rows', gates or none (rulings 45, 49).
Both wait for *Unlock* (the author, 2026-12-31) and, with changes pending, say to
lock them and unlock again, or discard them; each is then kept at once. Its prompt is the confirm,
takes an optional reason of up to 500 characters, says that it goes
back to undecided at every gate not yet sent ("Versions kept") and says when applications are closed. Where a gate after the Form holding the dossier has already been sent
(`workflow.sent_with`), the prompt warns so, names the gate (or counts such
rows among the ticked), and says that evaluators may have read it, cannot again
until it is submitted again, and that a review already given stands (AD3, R4). A submitted application goes back to a draft, keeping its dossier and
ID, which its applicant may edit and submit again while the form is open; as a
draft it does not count toward *Max dossiers per person*. It is refused once a
gate after the Form holding its dossier has its results in, and, unless it is
for a Create dossiers dossier, while the applicant holds another draft in the
exercise. Of the ticked rows the submitted ones are sent,
each returned or refused on its own, and each refused one says why. Ticks
only choose rows; the *Dossier* header's tick ticks every
row in view, or clears them. *Set ticked rows*, *Return ticked to draft* and
*Remove ticked* are off while no row in view is ticked (the author, 2026-12-31). *Download CSV* writes the rows in view in the shape *Upload
CSV* reads, a cell a spreadsheet would run as a formula guarded with `'` (a
lone `-`, no status, is not), named `<code>_dossiers_<date>.csv`; *Upload
CSV* undoes the guard.

**Lock saves.** *Lock* posts the cells, the notes and next steps and the
outcomes' *Released* switches changed since *Unlock*, one JSON post to
`…/dossiers/cells` (`routes_operator.dossiers_cells`, `cells.save`), saved in
one transaction or not at all. The grid is still while it saves; a refused
save says why (409 for a refusal, 400 for a malformed post) and leaves the
table unlocked with the changes kept. Nothing is saved per cell as it changes.
- **The guard.** The post carries the revision the page opened at; it is
  refused as *the table was saved since this page opened* unless it equals
  `exercise.dossiers_revision`, which each save raises by one (one counter for
  the grid, as Process and Panels each keep theirs). Two Locks racing: the
  second is refused, nothing partial written. A new timezone in Details raises
  it too, as the page's release times are in the old one.
- **Refused, nothing written:** a stale page; a row or column the table no
  longer holds, including a gate or outcome retired meanwhile; a gate fixed by
  its Review Robin session (the server checks, not only the page); a value the
  column does not offer; a cell its dossier does not reach once the changes
  are made (a draft, a withdrawn application, *No dossier yet*, or a column
  past an outcome that does not take the dossier on); a note or next steps for
  a row with no dossier to set, or over 2,000 characters; a release while its
  emails are owed, or while it reaches nobody. *—* (gate) and *Pending* (outcome) clear a cell and need no
  reaching; an outcome's *—* is a clear too.
- **What is kept.** A gate's cell is *Entered* or *Not entered*, an outcome's
  one of its values, each recorded with how it was set (`rule`, `hand` or
  `csv`), who and when, at the exercise's time now (`sample_data.moment`); the page
  shows the day. A cell with no row is *—* at a gate and *Pending* at an
  outcome; absence is the one "nothing". A CSV's cell, like a hand change,
  overrides its column's rule, so *Apply rules…* leaves it unless *Also replace
  cells set by hand* is ticked. A gate's results are never written here: they
  come from the seed (a sample's) or from *Pull final results* ("The
  Evaluations page"), which replaces them.
- **Notes are derived on read**, never stored. An outcome's: the day it was
  decided, or *Set by hand: <reason>* when a hand change has a reason (a
  reason is optional). A gate's: its headline result's text, or the same hand
  note.
- **Retired** dossiers leave the grid and keep their rows; so do the cells of
  a gate or outcome removed on Process.
- **Release per audience.** *Released* is saved by the same Lock: on records a
  release to each audience Process ticks *Update timeline* for
  (`Outcome.reaches`), and is refused when it ticks none; off keeps the rows
  and sets `withdrawn_at`, and on again is a new row. A release still waiting
  follows Process's ticks as they are saved. What a release opens, and to whom, is each outcome's views on Visibility.
- **A release at a set time** (segment AD7A) is held on the row (`opens_at`) and
  asked of the clock whenever a page is read (`process_store.is_waiting`), so
  nothing runs at that time. Until it has passed, the outcome is not released
  to any reader: `stages.Outcome.released` is empty, and only `opens` and
  `opens_at`, for operators, carry it. The applicants' timeline goes on saying
  *expected*. One time serves every audience.
  - It may be changed, made at once or taken off freely until it opens.
  - A time not after now is refused, and one that clocks going forward skip in
    the exercise's timezone. A post also names the outcomes whose
    release was still to open when the page was read: if one has opened since, a change to
    its results or its release is refused, saying it has just been released.
  - A release already open that is taken off and set to a time in one *Lock* is
    withdrawn and made again, so it needs the withdrawal's reason.
  - A new timezone in Details keeps the time on the wall, as for a closing date
    (`process_store.move_releases`), and is refused where that would bring the
    release into the past or to such a skipped time. One already open never moves.
  - It counts as outstanding, with its time, on its stage and on *Close
    exercise*; closing does not stop it opening.
- **Changing released results** (segment AD7A). A released result, whichever
  audience its release reaches, is not changed or hidden without a reason,
  one for the *Lock*'s changed values and one for each release withdrawn; the
  save refuses a post without it. Each
  result that stops showing is kept as it read (`result_change`): its value,
  from when to when, whether the applicant could read it, who changed it and
  why.
  - **Corrected**: the applicant reads the new result at once, with
    *Corrected* and when, but not what the earlier one said.
  - **Withdrawn**: one put back to *Pending*, or its outcome's release
    withdrawn. The applicant reads that it was withdrawn and when, until a
    result shows there again; an outcome then removed on Process still says so,
    after the others. Setting one meanwhile needs no reason.
  - Shown again, a result that differs from the one the applicant last read is
    *Corrected*, from when it shows; the same one is *released* on the new day.
    One first set after the release is *released* on the day it was set
    (`outcome_decision.result_at`).
  - A release taken off before it opened was never shown: nothing is kept, and
    nobody is told.
  - A dossier whose application is a draft again (*Return to draft*) or
    withdrawn shows its applicant no results, and none is recorded as
    withdrawn; they show again once it is submitted again.
  - The dossier's page lists them for operators under *Earlier results*, newest
    first (`results.before`). Applicants never read a reason.
- **A note and next steps** (segment AD7A, R7). Each dossier's result at an
  outcome may carry both: plain text of up to 2,000 characters each, line
  breaks kept, no formatting or merge tags (`outcome_text`, `cells.save`).
  - They are set by *Set ticked rows* or *Upload CSV* and saved by *Lock*. The
    table marks a cell that has any (*Note · Next steps*, its title the text).
  - The applicant reads them under the result, while it shows, and operators on
    the dossier's page, earlier results' included. No evaluator's page has them,
    and no email.
  - One on a *Pending* result, or on a dossier not yet at the outcome, is kept
    and shown to nobody; a value put back to *Pending* keeps its texts.
  - On a result released to applicants, a changed text is a correction: it needs
    a reason, moves *Corrected*, and keeps the result as it read. On one released
    to evaluators alone, who never read it, it is not.
- **Decided** (ruling 38) is derived, never stored: an outcome's header shows
  it when at least one dossier is at the outcome and none reached is *Pending*
  (`stages.decided`); the page follows it live as cells change.

**One table** (author, 2026-11-27): Create dossiers' entries are its rows too.
A minted one is its dossier's row, *Created by hand · <title>* under its ID
and a *By hand* chip. Where a later Form has taken an application for it, the
row also gives its *Application* ID, its state's chip and its *Submitted* date:
the draft or submitted one, else the latest withdrawn. *Return to draft* and
*Return ticked to draft* act on that application, Search finds it by its ID and
the Status filter by its state as well as by *By hand*; the row's cells stay the
dossier's, whatever becomes of the application. One with no dossier yet (before publishing) is drawn
as a draft application is, *No dossier yet*, every cell *—*, left out of
the CSV download. Any row without a dossier reads *No dossier yet*, never
an empty link: a draft, or a submission that has none. While Create dossiers is in the process (as saved), Add
people's row (as Process's) sits above the table, the page drawn again
after an add or a CSV, what the box still held (pills not added, entries not
found, a CSV's unread rows) kept across it (Codex on #4267); *Remove ticked* removes the ticked rows created by hand, each
kept at once (a minted dossier retired, ruling 83), not under the lock. The
Status filter's *By hand* shows them alone. Process's
link to it reads *Save, then manage on Dossiers* on an item not yet saved, as
the Form's link to Invitees does while the tab is not shown.
An address bound to a directory account is a pill, as Panels shows a
verified one (author, 2026-11-28).

- **Dossier fields.** Where Create dossiers defines fields, each is a column
  after *Status*, headed by its label with its ceiling, or *Who reads it: Visibility*
  when it has none, sorted by its value like any column. A Create dossiers dossier's
  cell holds the entry's value (a List's several options joined by `; `); an
  application's row reads *—*.
- **The first stage group.** The stage that makes the rows heads the
  identity columns with its name and dates when it is first: the form's,
  or Create dossiers' (author, 2026-11-28). Otherwise the group reads
  *Dossiers*, with *From elsewhere* only when no stage holds the form or
  Create dossiers (ruling 15: the table is loaded upstream).
- **The header** (ruling 52). Under the stages, an information row holds
  each column's kind, counts, rule, lock and *Released*, top-aligned; under
  it the column headers stand on one line, each name a sort button with a
  `↕` badge (`1↑` / `1↓` once sorted). A rule's text clamps to two lines, in
  full on focus and in its title.
- **Sorting** (ruling 52). A column's name sorts the rows by it:
  ascending, then descending, then the page's own order. *Dossier* by ID,
  drafts last; *Applicant* by name; *Status* as Submitted, Draft,
  Withdrawn, then date; a gate by its chip (Entered, Not entered, —), then
  its headline result, highest first; an outcome by its values in
  Process's order, then *Pending*, then —, then date; descending
  reverses the whole order. Ties keep the page's order. It moves rows, never a cell, so it works while the table
  is locked; the CSV follows it; the tab keeps it (`sessionStorage`).
- **Finding rows.** The filters stand together at the top, each labelled
  (ruling 64): *Search* matches, in any case, a row's Dossier ID (a draft
  has none), Application ID, applicant's name and email; *Status* is *All
  statuses*, *Submitted*, *Draft*, *Withdrawn* or, where
  Create dossiers is in the process or has rows, *By hand*; *Rows* is *All dossiers*
  or *Last applications*: per applicant, by email, the latest submitted,
  else the latest started of any status (`stages.last_submitted`), latest
  by time in UTC, ties by Application ID (segment AD2J). Every Create dossiers
  row counts. A gate rule's *last N submitted* ranks submissions by time too
  (`stages.submitted_rank`), a Create dossiers dossier by its submitted
  application. The three combine, and *Showing N of M dossiers* beside them
  counts the rows in view. The changes' count, *Discard changes* and *Lock*
  end the filters' row, *Lock* where *Unlock* was. The ticked rows' actions
  (*Set ticked rows*, *Return ticked to draft*, *Remove ticked*), *Apply rules…*,
  *Upload CSV* and *Download CSV* stand in a row above the table.
- ***Set ticked rows*** offers each gate and outcome, and under each outcome its
  *Note* and *Next steps*. Choosing one of those swaps the value list for a text
  box, holding what the ticked rows share, if anything, and following the ticks
  until something is typed; set blank, it clears the text. Where they
  hold different texts the box is blank and says so.
- **The CSV.** *Download CSV* writes `Application ID`, `Applicant`, `Email`,
  `Status`, then a column per gate and outcome headed by its label, each outcome's
  followed by `<label>: Note` and `<label>: Next steps` (`Outcome N: <label>: Note`
  where the plain one would name another column), UTF-8
  with a byte-order mark; no status yet (*—*) is written `-`. A Create
  dossiers row is keyed by its Dossier ID, which *Upload CSV* matches, with
  its application's status once it has one. *Upload CSV*
  needs an `Application ID` column, matched in any case; any other column
  is matched to a gate or outcome by its label, `Gate N: label` or
  `Gate N`, and `Applicant`, `Email` and `Status` are read past. A cell `-`
  reads as *—*, a blank cell leaves it as it is, and a value must be one of
  the column's, in any case. In a text's column a blank cell leaves it, `-`
  clears it (a text that is itself a dash downloads as `'-`, and reads back as
  it was), and one over 2,000 characters is left alone and listed; a column
  whose own label reads so wins over the text. The upload is a proposal, as *Apply rules…*'s:
  it lists what would change and, left alone, unknown IDs, columns not on
  the page, values not the column's, cells that cannot be set (a draft's,
  one never admitted, a fixed one it would change) and a cell given two values; nothing
  changes until *Apply*. A file downloaded and uploaded back changes
  nothing.
- **Released** asks first, in a panel above the table (Esc is its
  *Cancel*). Turning it on asks *Release <outcome>?*, naming how many
  dossiers it reaches are still undecided or *Pending*, saying whom it reaches as Process
  has it now (*It reaches applicants, not evaluators.*), and that Process sets
  that and any email. One open at *Unlock*, unticked and ticked again to open
  now, says instead that nothing changes. It says whom it emails as the table stands
  (*it emails 12 applicants and 3 evaluators once it opens*, or *It emails
  nobody*) and, where it emails applicants, that one decided later is emailed
  then. It opens *Now, when you Lock* or
  *At a set time*, a later date and time in the exercise's timezone. Turning it off asks *Withdraw the
  release of <outcome>?* and needs a reason; *Email the N applicants affected*,
  ticked to start with, is offered where any could read a result. The checkbox moves only once confirmed; the note
  under it then reads today's date *· as Process sets*, *Opens 5 Mar 2026,
  09:00*, or *Not yet*, and *Lock* saves it (above). A release still to open,
  or not saved yet, is taken off without asking; ticked again, it offers the
  time it had.
- **Changing released results asks too.** When *Lock* would change a value an
  outcome released before *Unlock*, and still ticked *Released*, already held,
  or its note or next steps,
  it first lists each, from and to, under *N released results will change*, with how many of the
  dossiers are already entered at a later gate, whose entries stay. It also lists
  each note and next steps that applicants will go on reading, unchanged, under a
  result changed to another. *Save and
  lock* needs a reason, offers the same *Email* tick where an applicant could read one of them, and saves; *Back to the table* does not. Any change to the table closes a
  panel.

*Apply rules…* proposes each outcome and gate cell from the rule Process
holds (branches in order, a form answer from the application's answers, the
best N), as a proposal the operator approves (Esc is its *Cancel*). The
proposal is the server's (`applydesk/rules.py`, ruling 78, posted to
`…/dossiers/proposal`: a same-site JSON post, 415 for non-JSON, 413 past
4 MiB): the page sends the cells as it holds them, hand changes included, and
the engine answers for them under the timeline as saved, so an unsaved Process
edit is not seen until saved. The page waits on the answer and, past about
two seconds, says it is working. Nothing changes until the operator approves.
A hand-set cell is kept unless
*Also replace cells set by hand* is ticked. An outcome whose gates a dossier entered none of is not reached
and stays as it is, unless its cell is already open (*Pending* or decided) or
a branch of its rule reads earlier outcomes' values alone and they hold, set
by hand or by the same run: re-appointment skips the interview and still
reaches *Selection*. An outcome's **going-on values** are every one but its
last (`stages.going_on`; *Re-appointment* and *Interview*, not *Not
shortlisted*): each is counted in its column head and toned green, the rest
muted, undecided amber. A mean's note under its chip says how many scores it
took (`stages.mean_note`); where a branch left a field unasked it also
says how many were not asked, kept apart from those who left it blank
(*4.1 from 26 of 30 · 4 not asked*). The sample exercise's Gate 1 is
custom.

- **A gate's cells are fixed once its Review Robin session has opened**
  (`locks.cells_lock`; entry flips there change who the results cover). The
  column says so, its cells stay disabled when the table is unlocked, and
  *Set ticked rows*, *Apply rules…* and *Upload CSV* skip them, naming what
  they skipped (*Upload CSV*, only a cell it would change). A gate whose stage is published but not yet opened keeps live
  cells: entering applications is that stage's work while it runs.
- **Released waits on its emails** (`locks.release_lock`): the checkbox is off,
  with the reason, while Process has the release reach nobody, or an email it
  sends is owed on Emails, and a
  release withdrawn waits on them to be made again. Before a release, the
  dossiers it reaches that are still undecided or *Pending* are counted; a
  row none of whose gates entered it is not reached, unless a branch of the
  rule reads earlier outcomes alone and they hold.

## The Evaluations page

At `/operator/exercises/<id>/evaluations`: the **Gates** table (gate, type,
state, progress, with how many of its dossiers were submitted again since it was
sent, and a link to the gate's Review Robin card, *Review Robin card
→*, ruling 64, flush right, ruling 65; below 640px on a line of its own under
the gate), then **Assignments**, one card with a row per gate:
its mode, its counts (*42 dossiers · 40 filled · 2 short*, over every pair),
its load line per panel source (*Ana 6 · Ben 5 …*) and a link, *Pairs (n)
→*, to the gate's own page. A draft exercise's gates show here once saved, to
read (ruling 60; segment AD3), under a line saying so. The counts and load
lines read the gate's stored pairs.

Every gate is assessed in Review Robin. Apply Desk has no assessment
instrument or scoring page of its own, and no import of assessors' scores.

**The gate page**, `…/evaluations/<key>` (`routes_operator.gate_evaluations`),
the gate's own key, 404 for a gate the exercise lacks (a removed gate's key
included: it is never given to another gate). A draft exercise's gate opens to
read: its Review Robin card is open with every control off, each saying *Once
the exercise is published*, no file is offered, and its pairs cannot be changed
(`…/pairs` answers 409 `draft`; `…/rr` and its files, 404). An old
`gate_<n>` link, which sent emails and bookmarks hold, redirects once (302,
not cached, its query kept) to the gate numbered so now; the same holds for
its `<kind>.csv` files. A number naming no gate is a 404. Its breadcrumb runs
Exercise / Evaluations / *Gate n · label*. Under its banner, a line says its name,
dates, evaluators and rules are set on Process, and *Set on Process →* opens
its card there (`…/process#gate-<key>`, ruling 65). The gate's head (its
state chip, as Evaluations' Gates table, its mode and counts, and *Review
Robin ↓* to the card below), the **Review Robin card**, its load lines and a table with **a row per pair**,
*Applicant*, *Evaluator*, *Source*, *State*; a dossier with no evaluator yet
is one row, *None yet*. A blind exercise, or a confidential gate (ruling 42),
shows the dossier ID as the applicant, and is searched and sorted by it. The pairs are `stages.assignments`, which reads the gate's stored
pairs (`pair`; `spec/architecture.md` "Pairs"), proposed once by the fill and
kept; a roster or entry change recomputes only the dossiers it touches. A gate
never reconciled (`gate.pairs_revision` 0) is still filled on read, and its
first save stores that fill before making the change. A gate can pair 30 evaluators with 100 dossiers, so the
table is paged and queried in the URL (`offset`, `q`, `sort`), and a link
keeps all of them.

- **The Review Robin card** (ruling 55), laid out as ruling 65. The whole
  card folds, shut as the page loads (author, 2026-11-20), its heading line
  keeping the counts of evaluators, dossiers and pairs; a link to it (the
  head's *Review Robin ↓*, Evaluations' *Review Robin card →*) opens it.
  Open: at the
  top, two columns. On the left are the session's name and code, derived
  as *exercise name — gate label* and *public ID*`-g`*n* (ruling 56). On
  the right are the link (*Not linked: nothing sent yet*, *Linked; set up, its rosters not
  yet sent*, *Linked; sent,
  its session not yet open*, *Linked; its session is open*, *Linked; its
  session has closed, its results not yet pulled*, *Detached: unlinked in
  Review Robin; mark it concluded, or set up a new session*, *Linked; its results are
  in*), the last send (*Sent (sample)* for a sample gate alone, else when the
  send went), *Invited* and *Reminded*. Then *What is sent*, four
  tiles 2 × 2, each a title, a line and *Download*. Then *Progress*, a
  full-width panel: its line, then *Set up in Review Robin* (*Secondary*),
  *Send rosters* (*Primary*), *Re-send*,
  *Pull results*, *Invite evaluators* and *Remind those not done*, then
  a progress row per paired evaluator, in an *Evaluators* section shut
  until opened (author, 2026-11-20): the actions stay in view. At a
  phone's width each pair of columns stacks.
- **The steps are saved on the server** (`_rr_js.html`; `rr_store`,
  `spec/architecture.md` "Review Robin"). *Set up*, *Send rosters*,
  *Re-send*, *Pull results*, *Pull final results* and *Mark concluded* each
  post `{step, revision, name, code}` (`step`: `set_up`, `send`, `resend`,
  `pull`, `conclude`; the server chooses *Pull final results* from the
  gate's state) to `POST …/evaluations/<gate>/rr`, answering the card's new
  `revision` and what to say, or 409 with `error` and `key`. The gate's
  Review Robin state, its transfers and its progress are stored, so they
  survive a reload and read the same in another tab; the head's chip, the link
  line, Evaluations' row and Process read the stored state. Each step runs
  under the exercise's lock and the gate's and is guarded by
  `gate.rr_revision`, which the page sends back: a step posted from a card
  that has changed since it loaded is refused `stale`, so two tabs cannot both
  send. Each is audited (`gate.set_up`, `gate.sent`, `gate.pulled`,
  `gate.concluded`). The page reloads after a pull or a conclusion, since a
  pull can open the gate and so lock its pairs, and says what was saved once it
  has.
- **A made exercise's steps reach the real Review Robin**, from the
  operator's own browser, one origin and no server-to-server call
  (`spec/handoffs.md` §1). Its URLs are the host's: the request's mount with
  `/applydesk` swapped for `/reviewrobin`, not a setting. A *Set up*, *Send
  rosters* or *Re-send* splits in three:
  - **Prepare** (the route above): the server checks the step as the
    refusals below do, builds the bundle and stores the transfer `pending`
    under its `transfer_id`, answering the envelope to post (the path under
    Review Robin's `/operator/handoffs/`, the body, and whether it creates the
    draft). Pressing the step again while its transfer is pending answers that
    transfer unchanged, so a double click sends one `transfer_id`; another step
    is refused `pending`. A transfer still pending after `rr_store.PENDING_FOR`
    (15 minutes) is closed `expired` by the next press and audited
    `gate.refused`.
  - **Send:** the script posts the envelope to Review Robin; a create opens
    its tab during the click, on Review Robin's holding page.
  - **Record:** the script posts Review Robin's word back to
    `POST …/evaluations/<gate>/rr/answer` (`{transfer, answer}`); only a
    recorded receipt moves the gate. A receipt for a transfer that is not
    pending (recorded or closed already, or its gate removed meanwhile) changes
    nothing and answers 409 `stale`. If the tab was blocked, the receipt is
    still recorded and the card says *Open in Review Robin ↗* opens it.
  - **The retry rule** (§6, §7): after a 5xx, a network error, an unreadable
    answer or `transfer_in_progress`, the transfer stays pending and the next
    press sends the same one again, saying so. `created`, `already_created`,
    `updated` and `already_updated` are received. Any other word, among them
    `duplicate_conflict`, `session_discarded`, `transfer_incomplete`,
    `session_code_conflict`, `invalid_setup`, `invalid_package`, `not_linked`,
    `session_opened`, `session_has_responses`, and `not_authorized` (Review
    Robin's redirect to an operator it does not know: its operator rights are
    granted there by hand, and the card says so), closes the transfer with that
    word, audits it `gate.refused` and leaves the gate as it was; the next press
    prepares a new transfer. Each is said in words (`rr_store.REFUSED_SAID`). A
    refused code or setup (`session_code_conflict`, `invalid_setup`) keeps the
    typed name and code in the card to be corrected, the code box marked
    `aria-invalid` for a code conflict alone; any other answer shows the name and code Review Robin holds.
  - The browser's relay of Review Robin's answers, status and files is accepted
    as it comes: it is the operator's own. Pull's reads are below.
  - **A sample exercise's gates never call out:** `applydesk/review_robin.py`
    answers them from seeded reports, and every message the card shows for a
    saved step says *(simulated)*. Only a sample's gate page carries the
    *Placeholder* line under its heading and the card's closing *Simulated:
    nothing reaches Review Robin, and no email leaves this server.*; a made exercise's
    carries neither.
- **Refusals** (`409`, `key`): `gone` (exercise or gate no longer on
  record), `archived`, `stale`, `bad_step`; `opened` (the session has
  opened: it is Review Robin's now); `made` (*Set up* on a gate already in
  Review Robin); `sent` (*Send rosters* on a sent gate: its changes are
  re-sent); `not_sent` (*Re-send* or a pull before it is sent); `unchanged`
  (*Re-send* with the digest, name and code of the latest send); `detached`
  and `results_in` (a pull); `not_detached` (*Mark concluded* on any other
  state); `pending` (a transfer awaits its answer: another step, or *Mark
  concluded*);
  `unreadable` (a made exercise's pull whose reading of Review Robin could not
  be placed, or whose final pull came without its results); `unmatched` (a final pull
  with answers, none for a dossier here); and Review
  Robin's own codes where it would refuse (`spec/handoffs.md`), checked before
  a transfer is prepared, so every transfer sent is one it would accept:
  `invalid_package`, `session_code_conflict` and `invalid_setup`. A name is
  1–255 characters, a code 1–64.
- **A gate's Review Robin state** is stored on the gate, one of *set up*,
  *sent*, *opened*, *closed*, *detached* and *results in*, or none; each
  step is stamped when it is first reached. *Not ready* and *Ready* are
  Apply Desk's, derived on read, never stored. The moves are *Set up* then
  *Send rosters* (a send may come first), and what a pull reports: *sent*
  to *opened*, *opened* to *closed* or *detached*, and *opened* back to
  *sent* when the session was reverted to draft (ruling 48); *closed* to
  *results in* by *Pull final results*, *detached* to *results in* by
  *Mark concluded* (ruling 58), and *detached* back to *set up* by a new
  set-up (below). A gate counts as opened (ruling 29) from
  *opened* on. A made exercise's gate reads the session's lifecycle state
  (`rr_store.LIFECYCLE`): draft and validated are *sent*, activated (`ready`)
  is *opened*, ended (`expired`) and filed (`archived`) are *closed*. A session
  Review Robin answers `not_linked` for, or whose status names another
  application, was unlinked there: the gate is *detached*, before it opened too,
  its progress kept.
- **Set up in Review Robin** (`_rr_js.html`), a step before *Send rosters*
  (segment 23J), makes the gate's session as an empty linked draft carrying
  its settings and response fields, so a custom gate's instrument can be
  built there before the rosters are known. It is offered once the exercise
  is published, for either gate type, and is a manual step, never made by
  a Save. It checks the session's name and code (against the exercise's
  other gates' codes, set-up ones included) and any field Review Robin would
  refuse; the pairs and the gate's readiness wait for *Send rosters*. The
  gate is then *Set up*: a state between *Not set up* and *Sent*, read on the
  link line, its transfer stored with the files it sent (the gate's
  settings alone); *Set up* is off from then on, but for a *Detached* gate (below). *Open in Review Robin ↗*
  (new tab) is live from set-up on, and goes to the session by its code
  (`/operator/sessions/by-code/<code>`, `spec/session_home.md`): the code it
  was sent or set up with, else the sample's. *Send rosters* after a
  set-up sends to the set-up's transfer, as a re-send. Review Robin's
  step is a linked create without rosters (`spec/handoffs.md` §5), sent
  as *A made exercise's steps reach the real Review Robin* says. Each
  transfer carries its own `transfer_id`; a send after a set-up is that
  draft's first update.
- **Send rosters and Re-send** (`_rr_js.html`): a send is a stored transfer
  (`gate_transfer`) holding its name, code, time, transfer ID, the bundle's
  digest, the four files as sent and which version of its application each
  dossier entered with (`versions.entered`). The latest send is the gate's frozen
  copy. The head's chip and Evaluations' row then read *Sent*, and *Send
  rosters* is off. *Re-send* is offered only once the gate is sent (after a
  set-up, the draft's first update is *Send rosters*), and is on while the
  name, the code or the files differ from the latest send's, compared by
  digest on the server and marked *Changed since sent*; each re-send is a
  new transfer and earlier ones stay. A code is refused as
  `session_code_conflict` when any other gate's latest set-up or send holds
  it, any case, else the code its gate would be sent with (ruling 56). A
  *Re-send* is refused for the same field problems and *Ready* check as
  a send. A gate opened, closed or detached in Review Robin sends and
  re-sends nothing, its name and code fixed, the reason in each title; Review
  Robin's `session_opened` reaches only a gate opened since the page loaded.
  A re-send writes the name and code the card shows on the draft (§6a: an
  update replaces them, so a rename arrives) and carries the instrument the
  profile owns (`handoff.owned_settings`), so a changed field or mode arrives
  too.
- **When to send, and who opens the session.** A *Ready* gate may be sent
  before its stage's dates; *Send rosters* does not check them. The operator then
  checks and prepares the session in Review Robin. A gate with dates sends its
  window, so a prepared session activates at the window's start
  (`spec/handoffs.md`); otherwise the operator activates it there. Apply Desk
  never activates it, and learns its state from a pull.
- **Pull results** (ruling 57) is offered from *sent* on, so a sent gate
  can learn that its session has opened, and a reverted one that it has
  reopened; before the session closes it reads state and progress only. A
  pull records the state Review Robin reports and replaces the gate's
  progress (`gate_progress`): each paired evaluator's pairs and how many are
  done, shown as *Done* per evaluator (`workflow.progress_of`; none done for
  an evaluator the pull did not report, and a dash until a pull has
  stored any). **Progress is counted, never kept as text**: the gate's line
  (*18 of 27 reviewed*) adds those rows, so it counts pairs, not dossiers,
  and evaluators finish at their own rates. A detached gate shows what Review
  Robin last reported (*… when unlinked*). A session the simulated Review
  Robin does not know keeps the gate's state and the progress last pulled,
  an evaluator never pulled reading none done. On a gate *Closed* in Review
  Robin it reads **Pull final results**, which marks the gate *Results in*
  (head chip, link line, Evaluations' row) while Review Robin still reports
  the session closed; one reverted to draft is recorded as reported. Off,
  with the reason, before it is sent, once its results are in, or detached.
  - **A made exercise's pull** reads Review Robin in the browser
    (`spec/handoffs.md` §10), by the transfer that created the draft: its
    `GET …/status`, and at *Pull final results* its `results.csv` too. The
    script posts what it read with the step: the session's lifecycle state and
    each reviewer's completed count (matched to evaluators by address), or that
    the session is no longer linked, and the answered rows. Progress and state
    come from that reading; a reading the server cannot place is refused
    `unreadable`, and one Review Robin refused (not an operator there, an error
    status, unreachable) is said and changes nothing.
  - **Results fill the gate's column at *Pull final results*.** Each result
    collates one response field by its key (`FieldKey`, Apply Desk's own, sent
    in the settings file: no mapping step). Its rows are matched to dossiers
    by `RevieweeEmail`, the key the handoff sent (the application ID, or the
    Dossier ID when the exercise was blind or the gate confidential, ruling
    43); either is taken, so changing those settings after the send loses
    nothing. They are derived as the result says (ruling 21: mean, median, lowest,
    highest, sum, count, share choosing an option, most common, joined
    comments) and written to `gate_result_value`, replacing the gate's earlier
    values (`applydesk/results_in.py`). Fewer answers than the result's *at
    least* leave a dossier's result blank; a headline keeps its note as its text
    (*4.5 from 2 of 3*, counted against the evaluators paired with the
    dossier). A field key no row carries is named in the reply and leaves the
    results collating it blank. A reviewee with no dossier here (added in
    Review Robin, or its dossier gone since) is left out and named, ten at
    most; when there are answers and none is for a dossier here, the pull is
    refused `unmatched` and nothing changes; if the dossiers are gone, the
    way on is to unlink the session in Review Robin, pull, and *Mark
    concluded*. `gate.pulled` counts the results written.
    *Mark concluded* writes none: a detached gate keeps the progress last pulled
    and has no results of its own, and none is entered by hand. Setting up a
    new session is how it gets them.
- **Mark concluded** (ruling 58) appears on a *Detached* gate alone, beside
  *Set up in Review Robin*: a gate unlinked in Review Robin never reaches
  *Results in* by a pull, so the operator concludes it, its progress staying as
  last pulled, or starts over (below). It is refused `not_detached` on any
  other state, and `pending` while a transfer awaits Review Robin's answer
  (one past `PENDING_FOR` is expired first), so a new session's set-up cannot
  land afterward and undo the conclusion.
- **A *Detached* gate sets up a new session** (ruling 58, amended): *Set up in
  Review Robin* is offered again on its card and makes a new draft session as
  a first set-up does; the steps after it (send, re-send, pull, final pull)
  are the ordinary ones. No other state offers it (`made`, `opened`).
  - **The code** is proposed as the gate's own with `-2` (`<id>-g<n>-2`, then
    `-3`, and so on), in the card's editable code box. Review Robin refuses a
    code another of its sessions holds, the unlinked one included. The check
    against the other gates' codes is unchanged.
  - **Kept:** the gate's pairs, entries and settings, its pulled results (until
    the new session's final pull replaces them) and every earlier transfer.
    **Cleared** when Review Robin's receipt is recorded: the old session's step
    stamps (*sent* through *detached*) and its progress rows, so the card never
    shows the old session's counts. The gate is *set up*; its pairs and
    settings are editable again until the new session opens (ruling 29), and
    its evaluators are outside its window until the new send.
  - **Each transfer carries its session round** (`spec/architecture.md`
    "Review Robin"): the card's set-up and send, a re-send's comparison and the
    creating transfer an update names are the current session's alone.
  - **The unlinked session is left alone** in Review Robin: Apply Desk neither
    reads nor discards it, and never links the gate to it again. Its own transfer, if left pending, is expired by the
    new set-up. A refused new set-up leaves the gate *Detached*.
  - **A sample gate's stand-in** knows only its first session: a new
    session's pull keeps the state last given.
- **Invite evaluators** (a gate sent, with
  evaluators paired, its session neither closed nor detached, its results
  not in)
  and **Remind those not done** (an open session, someone not done) show
  the email first, under the buttons, as it would go to the first person, but
  for a closing line that nobody reads replies:
  whom it goes to, its subject and body, and *Change its wording →* to Emails.
  The server writes it from the gate's own template (`applydesk/gate_mail.py`,
  `POST …/evaluations/<key>/mail`), linking Review Robin's `/me`, where an
  evaluator signs in. *Send* queues it ("The Messages page"); *Cancel* or
  Escape closes it. The card's *Invited* and *Reminded* say how many and when
  last, for the gate's current session.
  - **An invitation may go once the rosters are sent, before the session
    opens.** Its evaluators may sign in and see the exercise meanwhile
    (`applydesk/spec/permissions.md`, "Who reads which dossier item").
  - **An invitation goes once to each person paired**, for each session the
    gate has. Pressed again, it goes only to those paired since, or whose own was
    canceled before it went; with none, it
    says everyone has been invited.
  - **A reminder goes to those not done** as last pulled, each time it is
    pressed, but not to anyone whose last still waits.
  - Refused where someone else sent the same since the email was shown, and on
    a closed or archived exercise. It goes to those it concerns when sent: a
    pairing, or the template, may have changed since it was shown.
  - One waiting is canceled if, as it is written, the session has closed or
    been unlinked, or the person is no longer paired; a reminder also if the
    session is not open or the person is done.
- **What is sent** (`applydesk/handoff.py`, built from the gate's stored pairs
  and its card): **reviewers**, each paired
  evaluator once by name and email, no tags; **reviewees**, each dossier
  entered, keyed by its application ID with its dossier page as an
  absolute `ProfileLink`, or on a blind exercise or confidential gate by
  its Dossier ID with the name *Name redacted* (ruling 43);
  **relationships**, each pair tagged `PairContextTag1.Apply-Desk-Link`
  with its evaluator's source, commas dropped; **settings**, the gate's
  description, the exercise's help contact and timezone, the gate's
  window with its offset, the tag `applydesk`, and one instrument named
  for the gate holding its response fields (a scale's `scale` = `true` and, when
  set, `scale_labels`, beside its `data_type`, which stays Integer or
  Decimal; the extract's field detail shows both, a result's never). Never observers, release,
  rules or layouts. Each file downloads from
  `…/evaluations/<key>/<kind>.csv` as `<code>_<kind>.csv`, each cell a
  spreadsheet would run as a formula guarded with `'` (`extract.guarded`);
  the handoff sends Review Robin the files unguarded, as its handoff route
  takes them (`tests/integration/test_handoffs.py`).
- **Paging** (`applydesk/paging.py`): 200 rows a page, a pager as Review
  Robin's rosters, « ‹, a range menu of every page (*201–400*), › », kept
  on one line and repeated below a table longer than a page; an
  offset is snapped to a page and one past the last clamps to the last, one
  that is not a whole number is the first page.
- **Filter**, *Find an applicant or an evaluator*: the applicant's name, email,
  application or dossier ID, or the pair's evaluator's name or email, any
  case (`stages.matching`). A blind exercise's or a confidential gate's applicant is found by the
  dossier ID alone, never by who they are. *Clear* drops the filter, not the
  sort.
- **Sort**, as Review Robin's tables (`spec/sort_by_reviewee.md`), on the
  server because a page holds 200 of the gate's rows (`paging.parse_sort`,
  `stages.sorted_pairs`): a column's ↕ sorts it up, again down, again clears
  it; shift-click adds it to a cascade of three. A header shows its place
  and direction, `1↑`, `2↓`. An empty cell sorts last either way and numbers
  sort as numbers (*Short by 2* before *Short by 10*); the fill's order
  breaks ties. A new order starts at the first page; the pager, range menu
  and filter keep it. A blind exercise's or a confidential gate's table sorts by dossier ID.
- **States**, by mode (`stages.assignment_state`): *Short by n* when the
  Total's min is not met, *Short* when a source gives less than its own min,
  *No evaluators* when no min asks for one and none is paired,
  else *Filled* (Automatic), *Suggested* then *Approved* (Suggested), *Not
  assigned* then *Assigned* (Assigned). The head's counts and the load lines follow **every** pair, not
  the page's.

**Operations**, by the gate's mode (`Assignment` on Process). Each is saved at
once: the script (`_gate_ops_js.html`) posts `{op, revision, dossiers,
evaluator}` to `…/evaluations/<key>/pairs` (`routes_operator.gate_pairs`,
`pairs.edit`), the gate's `pairs_revision` riding along, and the page reloads
on success, saying what was done in its status line. Nothing is kept in the
tab, and there is no *Discard changes* or *Undo*.

| Mode | Starts as | Operations |
|---|---|---|
| Automatic | every dossier filled as its sources give | *+Pair*, *Remove*. Until the session opens, a change refills the dossiers it touches, never one edited by hand (ruling 82) |
| Suggested, then approved | the fill, each pair *Suggested* | *Approve* on any of a dossier's pairs approves them all, as ruling 34 has it (*Approved*, clicked again, takes them back), *Approve all* (asking first while a dossier is short), *Remove*, *+Pair* |
| Assigned by the operator | empty, every dossier *Not assigned* | *+Pair*, *Remove* |

- **Refused.** A save whose revision is not the gate's, because another page
  or a reconcile elsewhere moved it, is refused with *Reload to see them*.
  So is one on a gate whose session has opened or an archived exercise, a
  *+Pair* that breaks a limit ("+Pair"), and an approval under a
  mode other than *Suggested, then approved*. Each is audited `pair.edited`
  when it changes something; one that changes nothing moves no revision and
  clears no flag.
- **A hand change fixes its dossier.** *+Pair* and *Remove* mark the dossier
  hand-edited, *Approve* approved; either way no recompute changes it, under
  every mode and its fill pairs included, and its flag is cleared. *+Pair* takes the dossier's approval back; a pair added
  later waits for its own approval.
- **Flagged dossiers.** A change that makes a fixed dossier's pairs wrong
  (its evaluator left the panel, is now its own candidate, or the limits
  moved) leaves them as they are and shows its reason on the dossier's row,
  until the operator acts on it.
- **Dossiers no longer entered** that a hand kept are listed under the
  pairs, with their reason and a *Release*, which lets their pairs and their
  standing go.
- **Ticks** (ruling 51). Each pair's row has a tick, in its first cell,
  and the header's ticks every pair on the page. With rows ticked,
  *Approve all* becomes *Approve ticked (n)*: each ticked row's dossier
  approved whole (ruling 34), asking first if any is short. Ticks are the
  page's own and clear on the reload. A row's own buttons sit at its end.
- **+Pair** opens a panel to choose a dossier and an evaluator. The
  evaluators offered are the gate's panel members less the applicant and
  those already on the dossier; it refuses a pair that would pass the
  Total's max or the source's max, saying why. The
  server checks the same limits again and says why it refused.
- **Off** once the gate's session has opened (`workflow.gate_opened`: its
  pairs are Review Robin's to change), with the reason in each button's title;
  and off until the page's script has run.
- **A blind or confidential gate's +Pair** still never offers an applicant
  as their own evaluator: the page's data names no applicant, but gives each
  dossier the one panel member it may not take, its applicant when they sit
  on the gate's panels (author, 2026-11-18). `pairs.edit` checks it again.

The model exercise, *Recruitment and Selection of Residential Assistants*
(`wa9juxbc2t`), has gates that pair a panel of 30 with every applicant, so
the paged table is exercised there. The second exercise (`k7mfr3pq8z`)
shows the gate states the model lacks: *Panel review* *Sent* and under
way, *Second reading* *Closed* in Review Robin and not yet pulled, and
*Moderation* *Detached*; the seed records each gate's state and progress
once (`gate.seeded`), the last three counting as opened.

## Extract data

At `/operator/exercises/<id>/extract`: Review Robin's Extract data, a
workbench that cuts the exercise's data into files and **shows none of it**
(Dossiers shows one application, a gate's page one gate). Files are built by
`applydesk/extract.py` from the stored exercise: its applications, setup and
applicants' answers. A gate's per-pair answers are not stored (the handoff
returns each gate's results, not each pair's answers), so those columns are
seeded sample answers.

**Every file the server makes is audited** before it is sent, here and a gate
page's four (`applydesk/downloads.py`, `exercise.file_downloaded`; segment AD3):
who, which file, how many rows, and whether it names applicants, never what it
holds. Two files are made in the browser from the page already open, so they are
not: Dossiers' CSV and a panels CSV.

- **Cards.** Six, two to a row and one column under 900px: *Extract all
  data*, *Applications*, *By gate*, *Outcomes*, *Alias key*, *Extract
  setup*. Each has a heading, a line on what its file answers, chips, the
  file's columns in a line and its download at the foot. No card draws a
  data table; *By gate* lists its gates with row counts.
- **Chips** shape the download's link: a many-of chip (*Carries*, Extract
  setup's pages) is a `.pn-show` pill, a one-of choice a `.seg` (ruling 47),
  both with rounded sides at one height, `--tog-h` (ruling 63).
  Each viewer's are kept in `localStorage` `applydesk-extract-<id>`; with storage blocked, or no script,
  the defaults apply. *Download all (ZIP)*'s link also takes the other cards' settings
  (Applications' rows and drafts, By gate's shape, Outcomes' rows, Extract
  setup's pages) so the ZIP carries each file as its card is set.
  While its files line names only `manifest.csv` (nothing carried, or Setup
  carried with every setup page off), *Download all (ZIP)* is off, titled *Tick a file
  to carry first*.

| Card | Chips (default first) | Download |
|---|---|---|
| Extract all data | *Carries*: Applications, Gates, Outcomes on; Setup off. *Applicants as*: Names, Dossier IDs | *Download all (ZIP)* |
| Applications | *Rows*: Last applications, All applications. *Drafts*: Left out, Included | *Download CSV* |
| By gate | *Shape*: A row per pair, A row per application. *Applicants as*: Names, Dossier IDs (Dossier IDs pressed) | a *Download CSV* per gate; *Download gates (ZIP)* |
| Outcomes | *Rows*: Last applications, All applications | *Download CSV* |
| Alias key | none | *Download key (CSV)* |
| Extract setup | *Carries*: Form, Process, Panels, Emails, all on | *Download setup (ZIP)* |

- **The route** `GET /operator/exercises/<id>/extract/<file>`
  (`routes_operator.extract_file`, `applydesk_extract_file`; 404 for an
  unknown exercise or file). Files: `applications.csv`, `outcomes.csv`,
  `alias_key.csv`, `gate_<key>.csv`, `gates.zip`, `all.zip`, `setup.zip`.
  Query parameters, an unrecognized value reading as its default:

  | Parameter | Values | Read by |
  |---|---|---|
  | `rows` | `last`, `all` | applications, outcomes, `all.zip` |
  | `drafts` | `1` | applications, `all.zip` |
  | `shape` | `pair`, `application` | gate files, `gates.zip`, `all.zip` |
  | `applicants` | `names`, `ids` | gate files, outcomes, the ZIPs |
  | `carries` | comma-separated | `all.zip`: `applications`, `gates`, `outcomes`, `setup`; `setup.zip`: `form`, `process`, `panels`, `emails` (`none` for none) |
  | `orows` | `last`, `all` | `all.zip`'s outcomes |
  | `sparts` | comma-separated setup pages | `all.zip`'s `setup/` files |

  Without `applicants`, `extract.names_by_default` decides: a gate's files
  by Dossier ID; outcomes by name unless blind review is on; `all.zip` by name unless blind review is
  on or any gate is confidential, when it starts on Dossier IDs and the card
  says why. The operator may still choose *Names*: the files are the
  operator's, and a dossier part's visibility governs only what applicants
  and evaluators see.
- **The files.** CSV with a header row, UTF-8 **with a byte-order mark**
  (Apply Desk's choice, so Excel reads UTF-8; Review Robin's importers
  tolerate it on read though its own extracts write none), CRLF line ends.
  Every cell goes through `extract.safe`: one starting `=`, `+`, `-`, `@`, a
  tab or a return gets a leading apostrophe, a plain number aside.
  - **`applications.csv`**: a row per application, `application_id`,
    `dossier_id`, `applicant`, `email`, `state`, `submitted`, then a column
    per form question, headed by its label and read by its key, in the form's
    order (a section, page break or text block no column), then a column per
    Create dossiers dossier field, headed by its label (a List's options
    joined by `; `). A Create dossiers dossier is a row too, always, whatever
    the rows chosen: its `state` *By hand*, no `application_id`, its
    `dossier_id`, applicant and email from its entry, no answers, and its field
    values; once a later Form's application for it is submitted, that one's
    ID, state, date and answers (a draft's with *Drafts*). A *Show only*
    question is no column: its field is. An application's field columns are
    blank. *Last applications* is each applicant's
    last submitted one (Dossiers', ruling 13); *All applications* every
    submitted one; *Drafts* adds every draft, one whose applicant has also
    submitted included, never a withdrawn application. It always names its applicants. A list answer is one cell, items joined by
    `; ` (Select people: the nominees); a photo its file name. An
    application holding stored answers (`application.answers`) writes those,
    by question key. For one that holds none, where the
    sample holds no answer, one is seeded per application, the same every
    time: a *Choose one* list's and a Select people's by question key (a
    rename keeps it), any other's by the question's label.
  - **`gate_<key>.csv`**, by the gate's key and downloaded as
    `<key>_<slug>.csv` (the gate's name in lower case, other runs as `_`). An
    old `gate_<n>.csv` is a 404: only this page links to it.
    The file: *A row per pair* is `dossier_id`
    (then `applicant`, `email` for *Names*), `evaluator`, `evaluator_email`,
    then a column per response field by label; a dossier with no evaluator
    yet has no row. The response-field columns hold seeded sample answers,
    the same every time, and *By gate*'s card says so. *A row per
    application* is `dossier_id` (and names), then a column per result by
    name, as Dossiers collates them. A gate **not sent** (its Review Robin
    session has not opened, or the exercise is a Draft) has no file: its
    download is absent on the card, which says *Not sent* in place of a row
    count, and the route 404s.
  - **`outcomes.csv`**: a row per submitted application (*Rows* as above, no
    drafts): `dossier_id` (and names), then in the timeline's order each
    gate's results (`<gate>: <result>`), then each outcome's value and
    `<outcome> released`, the date once decided and released, else empty.
  - **`alias_key.csv`**: `dossier_id`, `application_id`, `applicant`,
    `email` for **every** application, drafts included, and every Create
    dossiers dossier, its `application_id` that of the application a later
    Form took for it (as on Dossiers), blank with none. Never inside *Extract
    all data*.
  - **Setup CSVs**, one per Setup page, in Setup's order, from `extract.setup`:
    `form.csv` (a row per card: order, kind, type, label, help, bounds,
    options, choose, required, pool); `process.csv` (a
    row per stage item, *form*, *gate* or *outcome*, with its evaluators,
    mode, results, values, due and rule in words, and under each gate a
    *field* row per response field and a *result* row per result, their
    settings in `detail` as `name=value; …`, enough to rebuild the gate);
    `panels.csv` (long, a row per member: panel, name, email, note; Panels' own CSV is wide, a column per panel, and Extract's card says so); `emails.csv` (each template
    owed and whether it is written).
- **The ZIPs.** Named `<code>_<kind>_<date>.zip` (the Exercise code, or the
  ID if none, as a file-name slug; today's date; kind `extract`, `gates` or
  `setup`), each with `manifest.csv` first: a row per file with its row
  count, then a row per gate left out with the note *Not sent*. *Download all (ZIP)*
  holds `applications.csv`, each sent gate's file, `outcomes.csv`, and with
  *Setup* the pages Extract setup's chips leave on, under `setup/`. *Download
  gates (ZIP)* holds the sent gates' files.
- **Empty and Draft.** With no submitted applications the empty-state card
  above the cards says so, linking to Home for a Draft exercise (only its
  setup can be extracted) and to Dossiers otherwise, and every download but
  *Download setup (ZIP)* is off, its chips off with it and each saying why in
  its title; *Download setup (ZIP)* works
  for a Draft too, as it needs no applications. *Download gates (ZIP)* is off while no
  gate is sent, and *By gate*'s chips with it. An exercise with no gates says so in *By gate*.

## The Emails page

Every template the exercise owes (see Process, "Emails"), a card each in
timeline order (`workflow.emails`). A line above them says Process ticks
which items email whom, that evaluators' invitations and reminders for a
linked gate come from Apply Desk (Review Robin sends none).

After them come those Process does not tick (`workflow.usual_emails`, segment
AD7B): each gate's *Gate 1, Peer review: Invitation · Evaluators* and its
*Reminder*; *Results: Corrected or withdrawn · Applicants*, where the exercise has
an outcome; *Exercise: Something changed · Applicants*; and *Exercise: Added to
the timeline · Applicants*. Each starts from
its default, so it is always *Written* and never holds anything back; its card
says the text shown is sent until another is saved, and a save with no subject
or no body is refused (400).

- **Each card** is named for its email, `em-<item>-<audience>`
  (`workflow.email_anchor`), so a link reaches it wherever it falls; its
  *when* line ends *Set on Process →* (but for one Process does not tick), to the form's card (`#form`) or the
  outcome's (`#outcome-<key>`), which Process opens and scrolls to (ruling
  65). A name Process does not know opens the page as usual.
- **Layout** (author, 2026-11-19), as Form's and Process's (`fb-split`):
  the template cards in the main two columns, and on the right a card
  that stays in view (scrolling within itself when taller than the
  window) with the **Outline**, a link to each email beside its *Written*
  or *Owed* chip, kept in step as cards are saved, and the counts (*5
  emails · 3 written · 2 owed*); then the **Merge tags**, each with its
  description and the kinds that take it, listing only the tags some
  email on the page takes (`workflow.tag_rows`). Clicking a tag puts it in
  the box last used, as *Insert field* does on that card; on
  an email whose kind lacks it, it is refused and says so, and with no
  box used yet it asks for one first.
- **A card**: the template's name with a *Written* or
  *Owed* chip; when it goes (*When an application is submitted*, *To
  drafts, 7 days before the form closes*, *When <outcome> is released*, *When
  you correct or withdraw a released result and tick its email*, *When you
  press Email everyone concerned on Home*, *When you press Invite evaluators
  on the gate's page*, *When you press Remind those not done on the gate's page*,
  *When you post to the timeline on Messages and tick Also email it*);
  then *Subject* and *Body*, both editable. A template written in the
  sample shows its kind's default; an owed one starts empty.
- **Its kind** (`Email.kind`): *receipt*, *reminder*, an outcome to
  applicants, an outcome to evaluators, *Result changed*, *Exercise
  changed*, *Added to the timeline*, or a gate's *Invitation* or *Reminder* to evaluators. The kind sets the template's
  default (`workflow.DEFAULT_TEMPLATES`).
- **Save**, each card's own (ruling 23; the page has none): on while the
  card differs from what it last saved, an *Unsaved changes* marker beside
  it. It posts to `…/emails` for every exercise and keeps the template in the
  database (`email_store.save_template`), by the item, audience and name
  Process owes it for; the status row's *Emails*, Home and Dossiers'
  *Released* follow it. A template is *Written* once it has a subject and a
  body, else *Owed* (*Saved, still owed*). A kept template shows only while
  Process still makes it owed. A sample's card never saved keeps its default
  (*Written*) or empty (*Owed*) state, and an ordinary exercise's is empty
  and *Owed*. Leaving with a card unsaved asks first. A save says *Saved.*
  (or *Saved, still owed: it needs a subject and a body.*), or is refused,
  saying why, when:
  - the post is malformed (400);
  - the email is not one Process owes, or the page opened before Process last
    saved (`workflow.process_revision`, sent as the page's revision), checked
    under the exercise's lock so no stale key lands on another outcome (400,
    *reload Emails*);
  - the template was saved since the page opened (409, *saved since the page
    opened; reload*): each card carries its own `version`, how many times it
    was saved, sent back with the save, taken from the same read as its text
    and updated after each save, so a card's save does not stale the others;
  - a subject is over 300 characters or a body over 20,000 (400);
  - the text names another kind's merge tag (`workflow.foreign_tags`; 400);
  - the exercise is archived, or deleted meanwhile (400);
  - another save of a new template lost the race (409, *reload and retry*).

  Saved audited as `exercise.email_saved` (`context`: `item`, `audience`,
  `version`, `written`). Process's *Save* records the emails it ticks for
  every exercise, with its timeline; until a sample's is first saved the
  sample keeps its own ticks (`workflow.sends`). A template whose email
  Process retires is kept, not shown.
- **Reset to default** puts the kind's default in the card, asking first
  over other text; on the default already it says so. The button reads
  *Start from the default* while the subject or the body is empty, but asks
  whenever either holds text. The default waits for *Save*.
- **Merge tags** (`workflow.EMAIL_FIELDS`, ruling 54): Review Robin's
  syntax (`spec/email_template_editor.md` §6), `$tag` or `${tag}`, case as
  written, `$$` a literal `$`. *Receipt*: `$applicant_name`,
  `$exercise_name`, `$application_id`, `$exercise_url`, `$help_contact`.
  *Reminder*: `$applicant_name`, `$exercise_name`, `$closes`,
  `$exercise_url`, `$help_contact`. *An outcome to applicants*:
  `$applicant_name`, `$exercise_name`, `$stage_name`, `$outcome`,
  `$exercise_url`, `$help_contact`. *An outcome to evaluators*:
  `$evaluator_name` in place of `$applicant_name`, and `$outcome` the
  outcome's tally; no applicant tag, so a blind exercise's names no one.
  *Result changed*: an outcome to applicants' with `$application_id` and
  `$change`, *corrected* or *withdrawn*; once withdrawn, `$outcome` is *none*.
  *Exercise changed*: `$applicant_name`, `$exercise_name`, `$changes` (one to a
  line), `$exercise_url`, `$help_contact`. *A gate's*: `$evaluator_name`,
  `$exercise_name`, `$gate_name`, `$review_robin_url`, `$help_contact`, and
  `$dossiers` (*12 dossiers*) in the invitation or `$remaining` (*3 of 12
  reviews*) in the reminder; no applicant tag. *Added to the timeline*:
  `$applicant_name`, `$exercise_name`, `$title`, `$text`, `$date` (empty for an
  announcement), `$exercise_url`, `$help_contact`.
  *Insert field*, on each card, is a menu of the kind's tags, each with
  what it stands for (`workflow.TAG_HELP`), and an *Insert* button, as tall
  as the menu and in line with it, which
  puts the chosen tag at the cursor in the box last used on that card,
  else at the end of the body, braced (`${tag}`) before a letter, digit
  or `_`. *Save* refuses a template naming another kind's tag, saying
  which; an unknown tag stays as typed, as Review Robin's.
- **Paragraphs** (ruling 53): one body per template, never one per
  outcome value. The body box grows with its text, as the page's other
  boxes do, with no resize handle. A blank line in it separates
  paragraphs; Preview shows each with a small gap, and a single line
  break stays a line break.
- ***Preview*** (*Hide preview* while open) shows the card as it stands,
  saved or not, under it: the subject and the body with each tag filled
  from the sample (`workflow.sample_values`): the first submitted
  application's applicant and ID; `$closes` the form's close date;
  `$help_contact` the exercise's; `$outcome` the outcome's value in that
  row (*Pending* when undecided) or, to evaluators, its tally;
  `$evaluator_name` the first member of the first panel at the gates the
  outcome reads, or at a gate email's own gate; `$exercise_url` the participant page, under the mount (the route
  adds it, `_email_sample`). As Review Robin's, a default body drops each
  line whose tag comes out empty; here a body is a default when it equals
  its kind's default, saved or not. Elsewhere, in a subject or a body of one's own, a tag with no
  value in the sample (a draft has no application) shows dimmed. Another
  kind's tag shows marked.
  It follows the card as it is typed.

## The Messages page

`…/<id>/messages`, in the Operations row (segment AD7B): every email the
exercise has queued, newest first, 50 a page, and beside it what is added to
the timeline. The server draws it
(`messages.listing`); the filters are a GET, so a link keeps them.

### Its emails

- **What is emailed.** Where Process ticks it:
  - *Receipt*: each time an application is submitted.
  - *Reminder*: 7 days before the form closes, to each application still a
    draft and begun before then, once ever. It goes up to a day late, then not
    at all, unless it was *Not sent* and is tried again.
  - *Outcome · Applicants*: when a release to applicants opens, one for each
    submitted application with a result in it; one decided later, or again after
    being withdrawn, when *Lock* saves it; one returned to draft then, once it is
    submitted again. A dossier with no application gets none: its person has no page
    to read the result on.
  - *Outcome · Evaluators*: when a release to evaluators opens, one to each
    person paired at a sent gate since the outcome before it.

  And *Result changed*, when a result an applicant could read is corrected or
  withdrawn and the prompt's *Email* is ticked; and *Exercise changed*, when an
  operator presses *Email everyone concerned* on Home ("Changes for
  applicants"); and a gate's invitations and reminders, when an operator sends
  them from its page; and *Added to the timeline*, below. A release made before these
  notices existed, or set before them for a later time, sends none to those
  already decided in it, unless its time is set again.
- **An email says how things stand when it is written**, except that *Exercise
  changed* gives each change as it was told: one made since is a new entry on
  Home. A result corrected
  while its notice waits goes corrected, with no second email; one withdrawn and
  given again before either email goes is one email. One withdrawn,
  or whose application was, is canceled, as is a reminder to a draft since
  submitted, whose form has closed, or that waited past its time.
- **A release opens whether or not its email is written.** Process can add an
  email to one already set for a later time; unwritten, it is *Not sent*, to be
  written and tried again.
- **A row** names the person and address, the kind and subject (opened, the
  email as it was sent), its status and when. One never
  tried has no text: it is written each time it is tried, from the template and
  the details as they then stand.
- **The statuses.** *Waiting*; *Sent* (the mail service took it, which does
  not prove it arrived, as the page says); *May have gone*; *Not sent*, with
  why; *Canceled*, where it no longer applied (above), the exercise was archived
  or deleted first, or it is a sample.
- **Tried again by itself** only where nothing can have gone: the service was
  busy, could not be reached, or turned Apply Desk away (its mailbox or its sign-in
  refused) before taking the email.
  Five tries in about an hour, then *Not sent*.
- **Try ticked again** puts the ticked *May have gone* and *Not sent* rows
  back to *Waiting*. It asks first where one may have gone, as that person
  could get it twice. A closed exercise allows it; an archived one does not.
- **Above the rows**: how many wait and about how long they take, at 25 a
  minute for the whole of Apply Desk; or, where this server does not send,
  that they wait. There, a release at a set time queues its emails only at
  the next *Lock* after it opens, or once sending is on, and a reminder whose
  day passes meanwhile is never sent.
- **Replies** go to the exercise's own help contact where that is an email
  address; otherwise the email ends by saying nobody reads replies. The
  default that pages show for an unset one is a placeholder
  (`sample_data.DEFAULT_HELP_CONTACT`) and goes in no email.
- **An evaluator is called** by their own name, else by the one the Panels
  table has for them (or had, once removed), as they may never have signed in
  to Apply Desk; else by the one a gate's page shows for their address; else by
  the address. Messages names everyone the same way, and its search finds
  them by it.
- **A default template's line** whose tag is empty (no help contact) is left
  out. An edited template is sent as written.
- **A sample exercise** emails nobody but through local fake auth's stand-in.

Home says so, with a link here, while any email was not sent or may not have
been.

### Add to the timeline

- **The form** takes a title (200 characters), a text (2,000), an optional
  *Date*, who sees it, and *Also email it*. With a date, today or later in the
  exercise's timezone, it is a milestone; without, an announcement.
- **Who sees it**: *Everyone applying, invited or named*, those with a draft or
  submitted application and those on the invite list or among Create
  dossiers' people; or *Only those who have submitted*. Each says how many that is now. Someone
  whose applications are all withdrawn is in neither. The page asks each time it is
  opened, so someone who begins later sees it too; the email goes only to
  those it is for when it is posted, and not to one it is no longer for as it is
  written.
- **Refused** (409), the page comes back with what was typed: no title or text, one too
  long, a day that has passed, a draft exercise, or something posted since the
  page opened, so one pressed twice is posted once.
- **Posted** lists each, newest first, with who posted it and when, for whom and how many emails.
  None is edited. *Take down* asks first, on the page: the entry leaves the
  timeline, its emails still waiting are canceled, and its row stays, saying
  who took it down and when.
- A closed exercise takes both; an archived one neither.
