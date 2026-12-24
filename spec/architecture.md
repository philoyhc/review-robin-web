# Architecture Notes

Domain entities, the three-layer code split, and the conceptual
data-model hierarchy. Per-page
surface behaviour lives in the surface specs (`spec/lifecycle.md`,
`spec/instruments.md`, `spec/assignments.md`,
`spec/participant_model.md`, `spec/session_home.md`, …); this file
stays at the architectural altitude and points to them.

Review Robin Web is organized around explicit domain entities:

- sessions
- reviewers
- reviewees
- observers
- relationships (per-pair context)
- instruments (+ their response / display fields)
- rule sets (per-instrument assignment rules)
- assignments
- responses
- invitations
- audit events
- extracts (CSV / ZIP data exports)
- retention actions (operator-triggered archive, purge and delete;
  nothing is scheduled, and the per-session retention columns are
  stored but inert)

**A session's URL handle is its `public_id`, not its `id`.**
`sessions.public_id` is 10 characters from the 31-symbol alphabet
`23456789abcdefghjkmnpqrstuvwxyz` (`PUBLIC_ID_ALPHABET`,
`app/db/models/review_session.py`), unique and not null, drawn at
random on every create path (Create, Duplicate, Rehydrate) by the
model default, and never changed. Every session-scoped URL
(`/operator/sessions/{id}/…`, `/me/sessions/{id}/…`,
`/operator/sys-admin/sessions/{id}/…`) carries it in place of the
integer, so a URL does not reveal how many sessions the workspace has
made. The path parameter keeps the name `{session_id}` (written `{id}`
in the specs), and the gates in `app/web/deps.py` resolve it with
`sessions.get_by_public_id`; an ill-formed value, an unknown one and an
integer all answer 404, with no redirect. Below the route layer
nothing changes: foreign keys, services, audit `refs` and form fields
such as the lobby's `session_ids` keep the integer `id`. The public ID
is not a secret and grants nothing (every route still checks
permission), and no CSV carries it, the Settings CSV included.

**Participant-model context.** The domain has **four participant
roles** — operator, reviewer, reviewee, observer. The three
participant rosters (reviewers, reviewees, observers) are
per-session tables whose rows are matched to a signed-in user by
case-insensitive email; only email-identified rows confer access
(a confidential reviewee with a non-email identifier never reaches
their results surface, by construction). Both participant-facing
read surfaces are live:

- **Reviewee results** — `GET /me/sessions/{id}/results` renders a
  reviewee's own incoming results per instrument (raw / anonymized
  / summarized, per the per-instrument visibility policy) plus an
  Acknowledge gesture. Gated by `require_reviewee_with_current_grant`
  (`app/web/deps.py`), which composes the roster check with a
  currently-resolving visibility grant.
- **Observer collation** — observers view *collated* results across
  the session (not just their own). `observers` has a dedicated CRUD
  Setup page gated by `session.observers_enabled` and an
  `observers.cohort_rule` JSON column scoping each observer's view.
  `GET /me/sessions/{id}/collation` renders a per-instrument 3-row
  table (reviewer / reviewee aggregates + a conditional cohort-scoped
  CSV download). Gated by `require_observer_in_session`.

See `spec/participant_model.md`, `spec/visibility_policy.md`, and
`spec/audience_and_identity_model.md` for the full participant model.

## Three-layer split

The app is a server-rendered FastAPI + Jinja monolith with a strict
three-layer separation (mirrors CLAUDE.md "Architecture at a glance"):

1. **Route handlers** parse the request, resolve identity via
   dependencies, and call into services — **no business rules**.

   *What "no SQL" means here.* The prohibition is on rules, not on
   statements. A **scoped entity lookup** — load the row named by a
   path parameter, scoped to the session, 404 if absent — is a route
   resolving its own arguments, and is allowed. Where more than one
   route needs the same lookup, factor it into a
   `_require_*_in_session` helper in `_shared.py`; that is the
   preferred shape.

   What may **not** live in a handler is a rule with a domain
   consequence — a floor, a quota, a cascade, a precondition beyond
   the gates in `deps.py` — or a computation over several rows that
   a service or a view would otherwise own. Worked example: deleting
   an instrument. Its "cannot delete the last instrument" floor is
   `instruments.LastInstrumentError`, so every caller gets it rather
   than only the route; its next-sibling landing choice is
   `views.instrument_delete_landing_id`, per the fourth seam below.
   Operator routes live in the `app/web/routes_operator/` package
   (split by feature area — `_lobby.py`, `_session_home.py`,
   `_settings.py`, the `_setup_*` slices, `_assignments.py`,
   `_operations.py`, `_instruments*.py`, `_extracts.py`,
   `_extract_data.py`, `_rehydrate.py`, `_workflow.py`,
   `_sys_admin.py`, …, with shared plumbing in `_shared.py`). The Setup
   cards' upload handling, the roster import every card posts to and the
   upload holds, is `app/web/roster_import.py`, outside the package; Quick
   Setup's pipeline, which checks every attached file and saves them all
   in one unit for Quick Setup, New session and the handoffs, is
   `app/web/quick_setup_pipeline.py` beside it (segment 23I). The slices
   import both, and each reads the package's guards and templates from
   `_shared.py` inside the functions that need them, never at its top, so
   neither imports the package at load
   (`tests/unit/test_import_order.py`). Reviewers, Reviewees and
   Observers all post their imports to its `_handle_import`. The bodies
   the roster slices would otherwise repeat (bulk inactivate, reactivate
   and delete, delete all, the self-fields and field-label saves, and
   the redirect back to the Unlock panel) are `app/web/roster_actions.py`,
   on the same terms and driven by a `RosterKind` per roster. Each slice
   still declares its own routes, since their form fields are the forms'
   contract. Relationships keeps its own import, bulk and delete-all
   bodies, which acknowledge a response loss and refuse a group clear.
   Participant-facing routes live in `app/web/routes_reviewer/`
   under the `/me/` prefix (`_dashboard.py`, `_surface/`,
   `_summary.py`, `_results.py`, `_collation.py`, `_invite.py`).

   **One dependency runs before every route.** `create_app()` gives
   the app `refuse_oversized_ids` (`app/web/oversized_ids.py`), so an
   id past `MAX_SQL_INT` (the 32-bit `Integer` an id column holds)
   answers a bare **404** before any route's own dependencies reach
   the database, which would otherwise fail to bind it and answer
   500. It reads the path and query parameters that name an id (`id`,
   `*_id`, `*_ids`, and `sid`, `editing`, `saved`, `selected`,
   `focus`, `cursor`), and the form fields that do, but only on a route
   that declares a `Form` or `File` body. It skips any path or query
   parameter the route, or a dependency of it, declares `str` (form
   fields are checked whatever their type; a session's `{session_id}`
   is its `public_id`, which may be all digits), and leaves a value
   that is not digits to the route, which refuses it as malformed.

2. **Service modules** (`app/services/*.py`) hold all business logic —
   querying, mutation, validation, lifecycle transitions, audit-event
   emission. Several are **packages split by concern**, each
   re-exporting its public surface via `__init__.py` so callers write
   the unqualified import unchanged:
   - `app/services/instruments/` — `_state.py`, `_display_fields.py`,
     `_response_fields.py`, `_band1.py`, `_preview.py` (the Band 1
     card's sample-reviewee preview), `_band2.py`, `_pagination.py`,
     `_instrument_crud.py`, `_field_presets.py`, and `_field_refs.py`
     (an instrument's sort and widths re-pointed across a copy; imported
     directly by Replicate, the clone and the settings CSV, not
     re-exported).
   - `app/services/assignments/` — `_shared.py`, `_coverage.py`,
     `_self_review.py`, `_generate.py`, `_reconcile_cache.py` (the
     staleness verdict's content stamp).
   - `app/services/responses/` — `_core.py` (save, submit, recall,
     clear), `_rollups.py` (the read-only tallies: per-reviewer session
     state, rollup parts, response counts), `_group_reconciliation.py`,
     `_branching.py` (branching between response fields — conditions,
     whether a branch is open, which fields an assignment can answer;
     pure), `_branch_rule.py` (the save invariant, "a closed branch
     holds no value"), `_form_keys.py` (the review form's ordinal answer
     names and page digest).
   - `app/services/csv_imports/` — the roster CSV imports: `_parse.py`
     (decoding and the three parsers), `_identity.py` (the directory
     check and the same-person checks), `_modes.py` (append and merge),
     `_saving.py` (the saves and deletes); each imports only the ones
     before it, and `__init__.py` re-exports every name.
   - `app/services/validation/` — the Validate rules: `_inputs.py`
     (what every rule reads), `_rosters.py`, `_assignments.py`,
     `_instruments.py` (the rules by area) and `_registry.py`
     (`REGISTERED_RULES`, `validate_session_setup`).
   - `app/services/rules/` — the pure rule engine (`engine.py`,
     `predicates.py`, `quotas.py`, `fields.py`).
   Other notable services: `session_lifecycle.py`,
   `visibility_policies.py`, `observers.py` / `observer_cohort.py`,
   `participant_tokens.py`, `audit.py`, the `extracts/` package, the
   `scheduled_events/` package, and `session_config_io/`.
   `owner_reports.py` decides, inside an owner's action, which other
   owners are to be told (`audit.write_event` calls it for each reported
   event type); the app-wide dependency `app/web/owner_report_sender.py`
   mails what committed once the route has answered
   (`spec/session_owners.md` §8).
   Some services commit their own work and some leave the commit to
   their route. `unit_of_work.py` lets a route that calls several
   committing ones make them all or nothing: inside `single_commit(db)`,
   a service's `unit_of_work.commit(db)` only flushes, and the route
   commits once (the Instrument card's Save). `atomic(db)` is the same
   unit that commits for itself and rolls back on a raise, for the
   callers that hold the session lock from their gate to their one
   commit (its docstring lists them). `after_commit(db, fn)` defers a
   side effect, such as a log line saying work was done, to that commit
   and drops it on a rollback.

   **A lifecycle-state gate is a service rule.** Whether a session's
   state allows a write is decided in the service, not the route:
   `app/services/session_guard.py` holds the primitive, `lock_session`
   (`SELECT … FOR NO KEY UPDATE` and a re-read) and
   `require_state(...)`, which raises `SessionStateConflict`, a
   `LifecycleError`. The services' wrappers are in
   `session_lifecycle.py` (`spec/lifecycle.md` §3.1) and an app-level
   handler renders the refusal as the 409 page, so a route needs no
   `try`. A route's own `_require_*` check is only an early refusal.
   On Postgres `lock_session` waits at most 5 s for the lock, then
   raises `SessionBusy`, also rendered as the 409 page
   (`spec/lifecycle.md` §3.1, `docs/database.md`).

3. **Models** (`app/db/models/`) are SQLAlchemy 2.x declarative
   classes using `Mapped[]` / `mapped_column`. **No
   `sqlalchemy.dialects.postgresql` imports here** — Postgres-specific
   column types are deferred infrastructure.

   **Three column defaults query**, each context-sensitive:
   `Instrument.session_seq` reads `max(session_seq) + 1` within the
   row's session; `Instrument.self_reviews_active` reads the owning
   session's `self_reviews_active`; and `ReviewSession.public_id`
   draws again while the value it drew is taken. Recorded rather than
   hidden, because a
   reader auditing "no logic in models" will find them. They sit here
   instead of in a service so that *no* creation path can forget them —
   the alternative was the same logic repeated at every creation
   path, including every test fixture that constructs `Instrument(...)`
   or `ReviewSession(...)` directly rather than through a creation
   service. `app/db/models/instrument.py` and
   `app/db/models/review_session.py` are the only models that do this;
   the rule otherwise holds.

   **Branching between response fields** (`InstrumentResponseField
   .branch_parent_id` / `.branch_op` / `.branch_value` / `.branch_mode`):
   `branch_parent_id` is a self-referencing FK, `ON DELETE SET NULL`,
   so deleting an instrument's fields in any order passes a Postgres FK
   check — the service, not the database, refuses deleting a parent
   with a branch. `branch_op` is a `String(8)` token (`eq` / `ne` / `gt`
   / `ge` / `lt` / `le` / `is` / `is_not`, or — a range —
   `in_inc` / `in_exc` / `out_inc` / `out_exc`, with `branch_value` then
   `"low to high"`), not a symbol, since a settings-CSV cell starting
   with `=` or `>` reads as a formula to spreadsheet software.
   `branch_mode` is `require` or null, which reads Show. The
   rules themselves live in
   `app/services/responses/_branching.py` and `_branch_rule.py`, not on
   the model.

A fourth seam — **`app/web/views/`** — holds view-shape adapters that
translate domain objects into the dataclasses / row tuples templates
iterate over (`_setup.py`, `_instruments.py`, `_validate.py`,
`_reviewee_results.py`, `_observer_collation.py`, `_workflow_card.py`,
…). Services stay business-logic-only, templates stay markup-only, and
anything in between (e.g. computing a status label from instrument
state) lives here.

**Construction and hosting.** RRW is a mounted application, not a
process: `create_app()` in `app/main.py` builds it, once per process, and
importing `app.main` builds nothing. It is served through the Cordware
host (`cordware.main:app`; contract in `cordware/spec/host.md`) at
**`/reviewrobin`** (`REGISTRY` in `cordware/main.py`), and its routes are
app-relative: every path in `spec/` is written without the prefix, and a
browser sees it under `/reviewrobin`. `return_to`'s GET-route check reads the routes of
the app handling the request (`request.app.routes`). The host owns root
logging; RRW logs under named `app.*` loggers via
`app.logging_config.get_logger` and never configures the root logger.

What a browser meets at the mount's edge:

- `/` is the host's landing page, listing the mounted applications
  (RRW among them) with the viewer's sign-in details
  (`cordware/spec/host.md` "Landing page"); RRW's role-aware root is
  `/reviewrobin/`.
- `/reviewrobin` redirects (307, Starlette's slash redirect) to
  `/reviewrobin/`.
- A root path from before the mount, such as `/operator/sessions`, answers
  the host's 404. Nothing redirects from the old paths.
- `/health` is the host's probe and `/reviewrobin/health` is RRW's.
- Easy Auth's `/.auth/*` stays host-level, outside the mount; RRW links to
  it unprefixed.

**Identity is Cordware's** (`cordware/identity.py`; contract in
`cordware/spec/identity.md`). Cordware is the only reader of the Easy Auth
`X-MS-CLIENT-PRINCIPAL*` headers and the only source of the fake local
identity; RRW maps the identity it is handed to its own `users` and
permissions.

- `app/auth/identity.py` is a re-export under RRW's names, so no importer
  changed: `AuthenticatedUser` is `cordware.identity.Identity`;
  `get_current_user` is `get_identity`, the only dependency, taking the
  request alone; `resolve_current_user` is `resolve_identity`, which also
  takes settings and is for tests, never a dependency;
  `decode_client_principal` and `extract_claims` pass through.
- `app/auth/roles.py` is the one place RRW reads the platform
  super-admin role: `is_super_admin(email)`, `super_admin_configured()`
  and `super_admin_emails()`, from `cordware.identity`. No RRW module
  parses `SUPER_ADMIN_EMAILS`.
- `app/config.py` reads `APP_ENV` through `cordware.identity.app_env()`;
  the other identity settings are not on RRW's `Settings`
  (`spec/settings_inventory.md` §8). `FAKE_AUTH_OPERATOR` and
  `FAKE_AUTH_SYS_ADMIN` stay RRW's and key off `Identity.is_fake` alone.
- The fake-auth guard is the host's: `cordware.main` refuses to start
  with `ALLOW_FAKE_AUTH` on and `APP_ENV` not `local`
  (`cordware/spec/host.md`). RRW does not re-check it.
- An application imports `cordware.identity`,
  never `cordware.main` (`cordware/spec/host.md` "Import boundary").
- **Directory lookups are Cordware's too** (`cordware/graph.py`,
  `cordware/spec/identity.md` "Graph"). RRW imports it directly in
  `app/services/directory_accounts.py` (the lookup and its outcomes, for
  roster upload), `app/web/routes_operator/_shared.py` and
  `app/web/quick_setup_pipeline.py` (the operator's `Directory`,
  from `directory_for`; none without a delegated token). Services receive
  a `Directory` (or `None`) and never read a request. Roster matching by
  directory account is `spec/audience_and_identity_model.md` "Identity
  match".

**Static assets** — `app/web/static/`, served by the one `StaticFiles`
mount at `/static` (`app/main.py`). It exists for the Guide's
screencaps, which cannot be inlined at a sane size, and is a
directory of files, not an asset pipeline: CSS remains inline in
`base.html` per the templating conventions, and nothing here is compiled,
fingerprinted, or versioned. The inline CSS is paid on every page, so
the Cordware host gzips responses (`cordware/spec/host.md`,
"Compression"; measured and decided in
`docs/performance.md` Finding 5). `app/` ships wholesale in the deploy
artefact (the host's release, `docs/deployment.md`), so this directory needs no
workflow change — and equally, anything left in it is shipped.
`tests/integration/test_guide_screencaps.py` fails both ways: on a file a
template references but which is not committed, and on a committed file
no template references. Every capture is a **light/dark pair** —
`x.png` beside `x-dark.png` in the same flat directory, the theme
picking one (`spec/ui_elements.md` §`.guide-figure`). The suffix rather
than a `dark/` subdirectory is what keeps every check above running
over both halves unchanged: the test collects committed files from a
non-recursive `iterdir()`. A third failure joins the two: a capture
with no twin, which would render an empty figure in one theme while
every per-file check still passed.

The mount sends **`Cache-Control: no-cache`** — store, but revalidate
before use. Without it Starlette sends only `etag` and `last-modified`,
and a browser may reuse a stored copy for a fraction of its age without
asking, so a capture **replaced under an unchanged filename** goes on
showing the old picture while a newly added one appears at once, being a
new URL. Revalidation stays cheap: an unchanged
capture still answers 304 with no body. Fingerprinted filenames would
also solve it and are still refused — versioning the names is the asset
pipeline this directory exists without.

### URL emission

RRW is mounted, so the prefix its host serves it under (`root_path` in the
ASGI scope; `/reviewrobin`) is not RRW's to know. **App-relative values
travel; the prefix is added once, at emission.** Routes, views, services,
breadcrumbs and `return_to` build app-relative strings
(`/operator/sessions/…`), and a URL leaves RRW only through
`app/web/urls.py`:

| Where | Helper |
|---|---|
| Template `href`, `action`, `formaction`, `src`, and every root string in an inline script | `url('/…')`; in a script, `{{ url('/…') \| tojson }}` |
| Template comparison with the current page | `here()`, `is_here()`, `here_in()`, `here_under()` |
| Redirect | `redirect(request, url, status_code=307, headers=None)`, the only place a `RedirectResponse` is built |
| Cookie `Path` | `cookie_path(request, path)` on every `set_cookie` |
| Python comparison, or a `return_to` built from the current page | `app_path(request)`, the request path without `root_path` |

`url_path` underlies `url()`, `redirect()` and `cookie_path()`; the Jinja
globals are installed on every template environment (`urls.install`). A
route or helper that redirects takes `request`.

- **What `url()` leaves alone.** `""` and `None` render `""`; `/.auth/…`
  (Easy Auth's, at the host), `//host…`, `scheme:…`, `#…`, `?…` and
  relative paths pass through unchanged. It is **idempotent**: a path
  already under `root_path` comes back as it is. Templates `{% set %}` an
  app-relative value and hand it to a partial that emits it, so wrapping at
  both ends is what keeps the static rules below mechanical.
- **`return_to` stays app-relative**, going in and coming out
  (`app/web/return_to.py`). Pages put `here()` in it, never the
  prefixed `request.url.path`; the prefix is added when the value is
  finally emitted as a link or redirect.
- **Services may build app-relative URL strings** (`services/validation/`'s
  `fix_url`); templates add the prefix. A service never imports
  `app.web.urls`.
- **Absolute links** (`request.url_for("reviewer_invite", …)`, the
  invitation and reminder links) are built from the request's scheme, host
  and `root_path`, so they carry the prefix and are not routed through these
  helpers. The scheme and host are the request's own, or the host's
  `CORDWARE_PUBLIC_ORIGIN` when that is set: the host then rewrites every
  request to it before RRW sees it (`cordware/spec/host.md`). RRW reads no
  base-URL setting of its own. With no request, the clock builds the link
  from the public base URL the host stores on RRW's `state`
  (`_clock.invite_url_builder`, 14G Item 1); with no public origin there is
  none, and the scheduled invite and reminder triggers do nothing.
- **A script's URL comes from the template.** A URL a route passes to an
  inline script through context still needs `url()` where the template
  emits it; the static rules cannot see that value, the crawl can.
- The helpers read `request` from the template context, so a macro that
  calls them is imported `with context`, and no template rebinds a
  helper's name (`url`, `here`, `is_here`, `here_in`, `here_under`).

**Two gates.** Neither has an allowlist; any finding fails the suite.

- **The static leak test** (`tests/unit/test_url_leaks.py`) reads the
  source. A "root literal" is a quoted string starting with one of RRW's
  top-level segments, read from its router, so a new top-level route is
  covered with no edit.
  - **T1.** In a template, a root literal (and a bare `"/"` link) appears
    only inside `url(`, `is_here(`, `here_in(` or `here_under(`.
  - **T2.** A templated `href`, `action`, `formaction` or `src` value starts
    with `url(`.
  - **P1.** `RedirectResponse(` is called only in `app/web/urls.py`.
  - **P2.** Every `set_cookie` passes `path=cookie_path(...)`.
  - **P3.** `request.url.path` is read only in `app/web/urls.py`;
    templates use `here()`.
- **The crawl** (`tests/integration/test_url_crawl.py`) serves RRW under
  `/reviewrobin` (the harness in `cordware/spec/host.md`) and visits every
  registered GET route, schema or not; a new GET route fails
  `test_every_get_route_is_crawled` until it is visited. One seeded session
  is read in draft, live, submitted and released phases, and the operator's
  session pages in draft, live and released, since each state renders forms
  the others do not. Every emitted `href`, `action`, `formaction`, `src`,
  `data-*` URL attribute, string in an inline script, JSON string value
  (keys are not read), `Location` and cookie `Path` must sit under the
  prefix, or be external, a fragment, `mailto:` or `/.auth/…`. Only one route
  is pinned at 404, the rehydrate `dropped.csv`, whose token a rehydrate
  commit stashes.

### Route conventions

Operator + participant **mutations** follow one house style: a `POST`
to a verb-in-path URL (`.../delete`, `.../activate`,
`.../bulk-inactivate`), a `Form(...)` body, and a **303 See-Other
redirect** back to the page (`status.HTTP_303_SEE_OTHER`) so a browser
refresh re-GETs rather than re-POSTs. Legacy GET URLs that have moved
redirect with **308** (`HTTP_308_PERMANENT_REDIRECT`, which preserves
the method), not 301.

**Verb naming.** Selection-driven bulk actions are `bulk-<verb>`
(`bulk-inactivate`, `bulk-archive`, `bulk-delete`), never
`<verb>-selected`. Row/collection destruction distinguishes intent:
**`delete`** destroys a row you own (`instruments/{id}/delete`,
`sessions/{id}/delete`, `sys-admin/users/{id}/delete`,
`reviewers/delete-all`), while **`remove`** detaches a
relationship/membership without destroying the far side
(`owners/{uid}/remove`, `users/{id}/remove-from-all-sessions`).
Creation follows the same split: **`create`** makes a new row in a
collection (`reviewers/create`, `reviewees/create`,
`relationships/create`, `observers/create`,
`instruments/{id}/page-break/create`), while **`add`** attaches an
existing row as a member and pairs with `remove` (`owners/add` /
`owners/{uid}/remove`). `instruments/add-new-model` is the one legacy
exception: a verb-first, kind-naming URL, not a pattern to copy.

**Whole-set saves end in `/save`, verb last**:
`instruments/{id}/fields/save` (the Band 1 + Link 3 + visibility
whole-form save) follows this shape, distinct from the per-item
`{collection}/add` / `{collection}/{id}/remove` routes above.

**Error redisplay.** A failed **row create / edit** re-renders its page
inline with the validation message in the form banner (`edit_error` →
`_render_*_page`). A failed **lifecycle action** (Prepare / Activate)
bounces to the Session Home `super_*` flash (`_redirect_url`) — both the
Workflow-card and Validate-page activate buttons use it. The
setup-page **bulk / delete-all** handlers keep a plain
`HTTPException(400)` (the shared error page): their only failures
(`not_in_session` / `invalid_status` / missing-`confirm`) are
unreachable through the UI, so a page-level inline banner for them is
deferred (`guide/deferred_consolidated.md` Part C).

**Documented exception — the Extract-data "Data shaper" sub-API**
(`routes_operator/_extract_data.py`). This one surface is a deliberate
AJAX/JSON sub-API: it uses REST verbs (`POST` / `PATCH` / `DELETE` on
`.../extract-data/shapes/{id}`), a Pydantic request body, and JSON
responses with REST status codes (`201` / `200` / `204`) instead of the
Form-and-redirect house style. It is driven entirely by client-side
`fetch`, so a redirect would be meaningless. This is the blessed
pattern for AJAX endpoints — new client-scripted endpoints should
**converge on it** (a Pydantic request model + a JSON response) rather
than inventing a third contract. The instrument-card AJAX endpoints
(`_instruments_band2.py`, `_instruments_pagination.py`, and the
display-field-order and identity endpoints in `_instruments.py`) are
the deliberate exception: they call `require_json_object`
(`_shared.py`), which keeps the 400-plus-tailored-message contract
their client JS expects rather than a Pydantic 422. The convergence
rule above governs *new* endpoints.

**Spec registration.** A new routing module must be registered in
`app/web/spec_registry.py`, in exactly one of three ways: mapped in
`SPEC_COVERAGE` to the live spec that governs its routes; listed in
`INFRASTRUCTURE_MODULES` if it carries no user-facing contract; or
mapped to `SPEC_PENDING` **with a matching `EXPECTED_PENDING` entry**,
which is how a surface ships ahead of its spec — declaring the debt
rather than hiding it. Do not reach for `INFRASTRUCTURE_MODULES` to get
a spec-less page past the check; that is what the pending path is for. A
mapped path must be a live file under `spec/` or `docs/`, never one
moved to an `archive/`. `tests/unit/test_spec_coverage.py` enumerates
the route table at runtime and fails on any module the registry does not
name, so a surface cannot ship with no spec at all. An application
package maps its own routing modules to its own `spec/` in
`<pkg>/spec_registry.py`, and `tests/unit/test_package_spec_coverage.py`
holds the host's route table to those registries the same way.

## Conceptual hierarchy

The shape of the data model is deliberate. From the operator's
perspective:

- **Session** is the top-level container. A session defines the
  *universe* of reviewers and reviewees. It does **not** carry a
  single session-wide matrix — assignments are generated
  **per-instrument** (see below), so a session can carry several
  distinct assignment sets at once. Operators group sessions with
  free-form lobby tags (`app/services/session_tags.py`) and can
  duplicate one without its responses, assignments, invitations or
  audit history (`app/services/session_clone.py`). Reviewers are not
  notified when a session's setup or an instrument is edited.
- **Instruments** are the *response forms* attached to a session. A
  session has one or more instruments, each defining its own set of
  response fields and display fields **and its own assignment rule**
  (`Instrument.rule_set_id` → a `session_rule_sets` row, or NULL for
  the synthetic Full Matrix when all three Links are set to *All* /
  *All* / *Individual*). The schema, services, and
  audit events are fully multi-instrument-aware
  (`Instrument.session_id`, `Instrument.order`, FK delete-orphan
  cascades, `create_instrument` / `delete_instrument` services with
  `instrument.created` / `instrument.deleted` events). Every
  session is auto-created with one instrument (system handle
  `Default`, operator-editable `description`); each instrument card's
  action row carries `+Instrument`, Replicate and Delete, all
  disabled outside the editable window, and Delete is refused on the
  only instrument (`instruments.LastInstrumentError`). Sessions
  typically carry one to six, which describes usage and is not a
  cap. An instrument has no
  operator-set status: accepting responses is session-wide
  (*Session lifecycle* below), and what a reviewer sees of their
  answers after close is the instrument's visibility policy.
  See `spec/instruments.md`.
- **Rule sets** drive assignment generation. Each instrument's
  Band 1 either materialises one `session_rule_sets` row (when any
  Link carries filter / group rules) or leaves `rule_set_id=NULL`
  with all three Links set and gets the synthetic **Full Matrix**.
  An instrument with any Link still `Not set` has no assignments. The rule
  engine lives in `app/services/rules/` (`engine.py`,
  `predicates.py`, `quotas.py`, `fields.py`) and is
  pure — it evaluates a rule set against the reviewer × active-
  reviewee universe and returns surviving pairs. The write-side
  caller (`app/services/assignments/`) materialises those pairs into
  `Assignment` rows. Every rule lives on its instrument's Band 1:
  there is no cross-session RuleSet *library* tier and no standalone
  Rule Builder page, so an instrument's rule cannot be edited from
  anywhere else. See `spec/assignments.md`.
- **Assignments** are `(session, reviewer, reviewee, instrument)`
  rows (`session_id` is denormalised onto the row; the logical key is
  the reviewer × reviewee × instrument triple). Each row carries
  `include` (whether the reviewer sees this reviewee on their
  per-instrument page) and `is_self_review` (the persisted self-review
  classification). Group scoping is a computed collapse over the
  boundary tags rather than a stored column. The same
  `(reviewer, reviewee)` pair may appear in zero, one, or many
  instruments within a session, depending on how generation ran
  against each instrument's rule. Every row is the rule engine's:
  `AssignmentMode` has one member, `rule_based`, and Full Matrix is a
  rule set rather than a mode of its own.
- **Responses** are `(assignment, response_field)` rows: the
  reviewer's answer to one field on one instrument for one assigned
  reviewee.
- **User** (`users`) carries, beside the identity and role columns, a
  nullable `unit` (`String(80)`): the operator's Unit, which the top bar
  shows as its top line on the sessions that operator created, in place of
  the workspace's `CORDWARE_INSTITUTION_NAME`. Only a sys admin sets it
  (`users.set_unit`), and the session's pages read the creator's value
  when they render (`cordware/spec/header_chrome.md` §6; Alembic `c3e9a1f7d2b4`).

### Tabular response artifacts

The reviewer surface presents one **tabular response artifact** per
instrument the reviewer is assigned on. Within a single instrument:

- **Rows** are the assigned reviewees (one per `(reviewer, reviewee,
  instrument)` assignment).
- **Columns** are a fixed reviewee identity column (name, with email
  in smaller font beneath) followed by operator-configured **display
  fields** (`InstrumentDisplayField` rows — reviewee tags, pair
  contexts) and the instrument's **response fields**
  (`InstrumentResponseField` rows — the inputs the reviewer fills
  in).
- **Per-field help text** above the table explains each response
  field in plain prose; visibility is per-field via
  `InstrumentResponseField.help_text_visible`.
- **Section heading** is composed from the instrument's
  `short_label` (prefixed `#{N}: ` when the session has more than one
  instrument), with its `description` as the subtitle. Without a
  `short_label`, a single instrument's heading is its `description`
  with no subtitle, and one of several is a bare `#{N}`
  (`instrument_heading` in `app/web/views/_instruments.py`; the full
  table is `spec/reviewer-surface.md` "Above the table — heading +
  help block"). The system handle (`name`; `Default` on the
  auto-created instrument) is internal-only and never reviewer-visible.

Across instruments — a reviewer assigned on multiple instruments for
the same session sees one such tabular artifact per instrument,
stacked. Each table is independent: its own rows (assignments scoped
to that instrument), its own display columns, its own response
columns. The same `(reviewer, reviewee)` pair may appear in zero,
one, or many instruments depending on how generation ran. The
reviewer-surface render path loops by instrument. Each instrument
runs its own Band 1 rule at generation time, and a group-scoped
instrument collapses its per-member rows into one card per group at
render time.

### Practical implications today

For what works today, read the per-surface specs indexed in
`spec/README.md`; for what is deliberately not built, read
`guide/deferred_consolidated.md` and `docs/known_limitations.md`.

- Session creation auto-seeds one instrument (system handle
  `Default`) with two response fields (`rating` integer 1–5
  required, `comments` long text optional) and the two locked
  display-field rows, Name and Email. The other display fields are
  seeded lazily from import data, not on session creation (see
  "Lazy display-field seeding" below). See
  `app/services/instruments/_instrument_crud.py`
  (`ensure_default_instrument`).
- Response fields carry a plain `data_type` (String / Integer /
  Decimal / List) plus bounds and an optional `list_csv` column (the Band 2
  payload carries it as `list_options`).
  There is no shared type-definition table — every response field
  carries its own type inline, and the operator-facing quick-fill list
  presets (`instruments/_field_presets.py`) are convenience only: the
  preset's identity is not stored.
- `/operator/sessions/{id}/instruments` is the single consolidated
  page for everything per-instrument: a Session status card (deadline,
  accepting counts, Expand / Collapse all) + one card per instrument
  (identity + Bands 1/2/3 — the assignment rule, response fields,
  display fields — live preview, and the action row). See
  `spec/instruments.md` for the per-section contract.
- The reviewer surface renders one tabular artifact per instrument
  in DOM order, with section heading from `Instrument.short_label`
  (subtitle `Instrument.description`; the no-label cases are above)
  and a per-field help block above each table.
- Schema + services + operator UI are multi-instrument-aware
  (`create_instrument`, `replicate_instrument`, `delete_instrument`,
  FK cascades; the action row's `+Instrument`, Replicate and Delete).

What is deliberately deferred is listed in
`guide/deferred_consolidated.md`. A response field's type and bounds can
change until it has saved responses, then lock (`spec/instruments.md`
"Response fields").

### Session lifecycle

`ReviewSession.status` is the canonical lifecycle column. **Five
states are live**: `draft`, `validated`, `ready`, `expired`, and
`archived`. `expired` is written by `expire_session` (the Workflow
card's **Close session** button, `ready → expired`); `archived` by
`archive_session` / `unarchive_session`. No `SessionStatus` value is
purely reserved today. The column stays a `String(32)` — the value
set is enforced at the application layer (the `SessionStatus` enum in
`app/services/session_lifecycle.py`), not via a DB CHECK constraint.
Operators read `ready` as **Activated** and `expired` as **Closed**
(`app/services/lifecycle_display.py`).

`reviewers.end_at` (`Reviewer.end_at`, nullable `DateTime(timezone=True)`,
Alembic `c4e2a9f7d1b3`) is one reviewer's own End: set by an operator once
the session is `expired` and before responses release, it lets that
reviewer alone keep writing until it (`spec/lifecycle.md` §4.1). It is a
per-run fact, not a setting, so no CSV carries it, and revert and archive
leave it. `app/services/reviewer_end.py` sets and clears it under the
session lock, with the two audit events below. The Invitations table's
Bulk actions block (`spec/operations_pages.md`) acts on many reviewers at
once through `app/services/reviewer_end_bulk.py`: one session lock, the
phase and End rules checked once, then per reviewer the same
`reviewer_end` helpers the one-reviewer card calls (`extend_locked`,
`clear_locked`, `close_locked`, `reopen`), so each reviewer's own event
reads the same however the End was set.

`reviewers.closed_early_at` (`Reviewer.closed_early_at`, nullable
`DateTime(timezone=True)`, Alembic `d7a3c1e9f4b2`) is the moment an operator's
*Close now* closed the session for that reviewer alone: while it is set the
reviewer may not write and any End of their own is masked
(`spec/lifecycle.md` §4.1). Also a per-run fact, no CSV carries it; archive
and revert keep it unless revert's reopen checkbox is ticked (§2.5).
`reviewer_end.close_now` / `open_now` set and clear it under the session lock.

Archiving files a session out of the active lobby; it is
**reversible and deletes no data** (`archive_session`), so it is a
filing state, not a disposal one. The archive *action* can delete,
though: "Purge and archive" (`purge_and_archive` in
`app/services/session_purge.py`) first hard-deletes whichever of the
responses, rosters and audit log the operator ticks, and unarchiving
does not bring them back.

**`spec/lifecycle.md` is the single source of truth** for the state
machine — the transitions (`mark_validated`, `activate_session`,
`invalidate_session` / `invalidate_if_validated`,
`revert_session_to_draft`, `expire_session`, `archive_session` /
`unarchive_session`), the route-layer gates, session-wide accepting (no per-instrument
open/close), and the UI lock-card pattern. The paragraphs below
carry the write-path narrative at architectural altitude; where they
and `spec/lifecycle.md` diverge, the lifecycle spec wins.

**Session status overrides instrument acceptance.** Activation
(`validated → ready`, `activate_session`) flips every instrument's
`accepting_responses` to `true`. Revert (`ready → draft` or
`expired → draft`, `revert_session_to_draft`), Close
(`ready → expired`, `expire_session`) and Archive (`archive_session`)
flip them all back to `false` in the same transaction — revert emits a single `session.reverted_to_draft`
audit event (no per-instrument close events on that path). Existing
`Response` rows are preserved untouched on revert and on close; the
reviewer surface returns to read-only.

The reviewer write-path predicate
`session_lifecycle.session_accepts_responses(session, instrument)`
gates `save`/`submit`/`clear`. Saving requires all of: session is
`ready`, the assignment's instrument has `accepting_responses=true`,
and the review's end has not passed (End, or with no End Release from,
`session_lifecycle.review_end`). The end closes the instrument — the
in-app clock or the first reviewer or operator request past it sets
`accepting_responses=false`,
stamps `Instrument.deadline_closed_at`, and emits a single
`instrument.closed reason=deadline` audit event per instrument
(`reason=release` when, with no End, Release from ended the review), and
moves the session `ready → expired` (`spec/lifecycle.md` §4).

Setup is open only while the session is **editable** — `draft` OR
`validated` (`is_editable`). Once the session leaves that band
(`ready` / `expired` / `archived`), every operator setup-mutation
endpoint (session edit, roster import + delete-all, instrument
CRUD, assignment generate) refuses. Most return **HTTP 409** via the
`_require_editable` route gate in
`app/web/routes_operator/_shared.py`; instrument CRUD applies the same
predicate through `_require_instrument_editable`, and Quick Setup and
the settings import test it inline and re-render Session Home at 422
instead (the New session page, which has no session yet, cannot hit
it). Session Home's Delete Data and
Delete session are an exception: `_require_not_ready` refuses them
only in `ready`. So are the Observers roster, which accepts edits
until the session is archived, and the email-template editor, which
is not gated at all (`spec/lifecycle.md` §3.1). The corresponding GET pages
render read-only banners. Operators must revert to draft to make
further setup changes; if any `Response` rows already exist,
response-loss acknowledgment (`acknowledge_response_loss=true`) is
required on operations that would invalidate them.

### Invitations + outbox

`Invitation` rows are operator-issued, per-reviewer access tokens. The
DB stores only `sha256(token)` in `Invitation.token_hash` — the raw
token is shown to the operator at outbox-write time (and persisted in
the `email_outbox.body` so the operator can re-copy the link). Sending
an invitation always rotates the token, so a previously delivered URL
becomes stale; the one exception is the drill-in's **Resend invitation**
(`invitations.resend_invitation`), which reuses the current link. A per-row Send is refused unless the invitation is still
`pending`, under the session lock.

State machine: `pending` → `sent` → `opened`; a per-row send the
transport refuses goes back to `pending` (`invitation.send_reverted`,
`spec/operations_pages.md`), but only after a definite refusal
(`email_dispatch.REFUSED_KINDS`); an ambiguous `5xx` or network failure
keeps the stamps. Creating invitations is
idempotent — a Prepare step (`invitations.generate_invitations`), with
no separate Generate control and no auto-trigger on activation. Bulk Send all and
Regenerate all require the session to be `validated` or `ready`
(`_require_validated_or_ready`, 409 otherwise) so the emailed link
never points at a draft session, and so do per-row Send / Regenerate
too; every reminder requires `ready` (`_require_ready`). The invitation services
decide both again under the session lock (`spec/lifecycle.md` §3.1).

`/me/invite/{token}` requires Easy Auth sign-in (magic links are not
built; `spec/audience_and_identity_model.md` "Auth posture"). The route
looks up the invitation by token hash (404 when unknown, its reviewer
is inactive or its session is archived), refuses with **403** + a dedicated page if the signed-in
user isn't the invitation's reviewer (`spec/audience_and_identity_model.md`
"Identity match"), and
otherwise stamps `opened_at` once and 303s to `/me/sessions/{id}`.

The `email_outbox` table records each email the app means to send.
A row is `queued` when recorded. A per-row Send or Send reminder claims
it (`queued` → `sending`, a conditional update, so a row is sent once)
and sends it in the same request through the signed-in operator's
delegated Graph mailbox (`cordware/graph.py`, `app/services/email_dispatch.py`;
`spec/email_infra_options.md`), then stamps `sent` or `failed` and writes
`email.sent` / `email.send_failed`. Rows a scheduled pass queued are sent
by the in-app clock instead, as the host's notifications mailbox
(`spec/lifecycle.md` §8.3). Bulk sends are off until 14G,
whatever `RRW_BULK_SEND` says, and the responses-received confirmation stays `queued`.
The sys-admin outbox page reads the table in any environment.

### Reminders

There is no standalone monitoring page: reviewer progress lives on the
**Invitations** Operations page (reviewer-centric) and reviewee
coverage on the **Responses** page (reviewee-centric); see
`spec/operations_pages.md`. `GET /operator/sessions/{id}/monitoring`
308s to `/operator/sessions/{id}/invitations` so an old bookmark still
lands somewhere real.

A reviewer is **incomplete** iff their session pill is anything other
than `submitted` — i.e. "never opened" and "opened but not submitted"
alike. The Workflow card's **Send
reminders** stepper action targets every incomplete
reviewer session-wide; the Invitations page's per-row **Send
reminder** button (`POST /operator/sessions/{id}/invitations/{iid}/remind`)
targets one reviewer.

Reminders **reuse the token in the most recent invitation outbox row's
link** while it is still current — the token is **not** rotated, so the
reviewer's previously delivered link keeps working. The link is built
again from that token by the same builder a fresh invitation uses (the
`reviewer_invite` route, on the request that sends it;
`invitations.current_invite_url`), so one sent under an older prefix
goes out, and shows on the reviewer's Invitation card, under the current
one (findings C1).
When no prior invitation outbox row exists for an invitation (operator
never sent the original), or that row's link no longer matches
`token_hash` because a Regenerate rotated it since, the reminder
action falls back to `send_invitation` (mints a fresh token, writes a
`kind='invitation'` row); the operator's intent always lands as a
deliverable message in one click. `Invitation.last_reminder_at`
stamps every successful reminder; a refused per-row one is put back,
and a Regenerate clears it with `sent_at`. There is no throttle. Bulk reminders
emit a single `reminders.sent` audit event: a `set_changes` envelope
whose `updated` list carries one `{invitation_id, reviewer_id}` entry
per reminder sent, plus `context.fell_back`, the number that fell back
to `send_invitation`. The per-row Send reminder emits the same event
with one entry.

### Symmetric review

With `sessions.symmetric_review` on, the Reviewers roster is the only one
edited and the Reviewees roster mirrors it, so a session where everyone
reviews everyone is set up from one roster. Both rosters still exist, so
assignments, responses and results keep their reviewee rows. Setup surfaces
are in `spec/setup_pages.md`, `spec/session_home.md` and
`spec/quick_setup_card_spec.md`; the setting is in `spec/settings_inventory.md` §2.

- **The link.** `reviewees.mirrors_reviewer_id` (`Reviewee` model; nullable
  FK to `reviewers.id`, `ON DELETE SET NULL`; Alembic `b2f8d4a6c1e9`, with
  `sessions.symmetric_review`) ties each mirrored reviewee to its reviewer. A
  reviewer's address correction therefore updates the same reviewee in place,
  keeping its `id`, assignments and responses. The reconcile deletes a gone
  reviewer's reviewee itself; the key's rule only stops a reviewer delete that
  bypasses it from failing on Postgres. Turning the mode off clears the links.
- **One reconcile, not a mirror per writer.**
  `app/services/symmetric_review.py::sync_reviewees_from_reviewers(db, session)`
  adds, updates (fields, status, tags, directory match) and deletes reviewees to
  match the reviewers, copies the three reviewee tag labels and
  `reviewee_self_fields` from the reviewers', seeds the instruments' reviewee
  display field for a slot the change newly fills (so a deleted field stays
  deleted), clears the answers of a group a mirrored tag change redraws
  (asking first where the caller can: `acknowledged_loss`), and then recomputes
  the self-review classification (`spec/assignments.md`). An unlinked reviewee
  (a copy made by a clone) is adopted by address, else dropped, as is a
  second reviewee linked to the same reviewer. It reads the reviewee rows with
  `populate_existing`, so it sees the database's links, and returns the
  created / updated / deleted counts (`MirrorChanges`). A no-op while the mode
  is off. Reviewee-only state (`results_acknowledged_at`) is kept.
- **Callers.** Every writer of reviewers, or of what the mirror copies from
  them, calls it before it commits:
  - the services `reviewers.create_reviewer` / `update_reviewer`,
    `roster_bulk`'s status and delete paths, `csv_imports`' reviewer save,
    merge and delete-all, `session_clone`, `participant_info.set_self_fields`,
    `directory_recheck.recheck`,
    and the Settings CSV apply (`session_config_io.apply_session_config`,
    whose reviewer self-fields and labels reach the mirror);
  - the reviewer tag-label save, a route helper (`roster_import._save_field_labels`).

  A new writer of reviewers owes the call. Validate's
  `reviewees.mirror_drift` (error, `spec/validate_page.md` §3.2) reports a
  roster left out of step, so a writer that skipped the call cannot reach
  Prepare. A reviewer save that changes nothing still re-runs the sync under
  the mode; if that changed rows it invalidates a validated session and writes
  `reviewees.mirror_repaired` (the cascade-slot table below). The integration
  suite also checks those faults at every commit
  made through its `db` fixture (`tests/_mirror_guard.py`). It compares the
  rows, not the mirrored self-fields and labels, so it catches a skipped call
  on any row-writing path the suite exercises.
- **Audit.** A flip on Session Home (`sessions.update_session`) is a
  `session.feature_toggled` event (`changes` envelope, with the other two
  toggles; `reason` slot). Quick Setup's flip ahead of a Settings file carries
  `reason="settings_import"`. As with the other two toggles, two paths set it
  without that event:
  - **Create:** `session.created` carries the new session.
  - **A Settings CSV applied elsewhere** (Session Home's import, Rehydrate): it writes the flag directly.
  The mirror writes **no audit rows of its own**: its creates, updates and
  deletes are consequences of the reviewer write, which is audited, as a
  bulk delete's cascaded assignments are counted in its event.
- **Reviewee writes refuse.** Every Reviewees write route answers 409 under
  the mode (`require_reviewees_editable_session`). The two writers that
  create reviewees (`reviewees.create_reviewee`, `csv_imports.save_reviewees`)
  re-check the flag under the session lock (`refuse_reviewee_write`), so a
  turn-on committed after the route's check still refuses.

### Pair-level context

Per-pair context (three `tag_N` slots — e.g. "morning interview",
"room A", "panel-1") lives on the first-class **`relationships`**
table — one row per `(session_id, reviewer_id, reviewee_id)`
triple, authored on the Relationships Setup page. Each row
carries:

- `tag_1`, `tag_2`, `tag_3` — free-form per-pair labels.
- `status` — `active` / `inactive`. Defaults to `active`.

**Two consumers, one source:**

- **Reviewer surface.** Displayed alongside the reviewee via
  `InstrumentDisplayField` rows of `source_type='pair_context'`
  and `source_field='1'|'2'|'3'`. Render-time lookup
  (`display_field_value(field, assignment)`) reads off the
  relationship row matching the assignment's `(reviewer_id,
  reviewee_id)` pair.
- **Rule engine.** The `pair_context.tag1` / `pair_context.tag2`
  / `pair_context.tag3` predicate field names read via an eager
  `relationships.pair_context_lookup(db, session_id) -> dict`
  pre-built once per `engine.evaluate` call. This
  dodges N×M re-queries — the dict is `{(reviewer_id,
  reviewee_id): Relationship}` and the predicate evaluator runs
  single-pass.

CSV columns on the Relationships extract / importer are
`ReviewerEmail`, `RevieweeEmail`, `PairContextTag1`,
`PairContextTag2`, `PairContextTag3`, `Status` (round-trip via
`app/services/extracts/relationships_extract.py` ↔
`app/services/relationships.py`).

`relationships` is the only home for pair context: there is no
per-assignment context column and no `assignment_context_*` family
(the logic-engaging variant was scoped and never built). Audit rows
may carry `relationships.migrated_from_assignment_context` from the
one-time backfill that filled the table — the event type stays
registered in `EVENT_SCHEMAS`.

#### Lazy display-field seeding

Apart from the two locked rows, `InstrumentDisplayField` rows are
seeded **lazily** from import data, never unconditionally on session
creation. An unconditional
seed assumes something will populate every slot; on a full-matrix
session nothing does, and the reviewer is shown three blank
`Pair Context` columns that look like lost data.

- `ensure_default_instrument` and `create_instrument` create only the
  two locked rows, Name (`reviewee` / `name`, order 0) and Email
  (`reviewee` / `email_or_identifier`, order 1), through
  `ensure_locked_display_fields`. They are always kept, can't be
  hidden, moved or deleted, and pruning skips them.
- After a successful reviewees CSV import, `save_reviewees` calls
  `seed_display_fields_from_reviewees`, which adds a row for any
  reviewee column (`profile_link`, `tag_1/2/3`) with at least one
  populated value across the imported set. Idempotent —
  re-importing reviewees does not duplicate rows.
- After a successful relationships CSV import,
  `save_relationships` calls `seed_display_fields_from_assignments`
  (which, despite its name, reads `relationships.tag_N`), which
  adds a `pair_context_N` row for any
  slot with at least one populated value across the session's
  relationships. Sessions without populated pair-context slots
  are a no-op.
- Rendering the Instruments page repairs these rows — the locked
  pair, the prune of unpopulated rows, then both seeds — through
  `instruments.repair_display_fields`, but only while setup is editable,
  decided under the session lock (findings Bc8): a session past setup
  keeps its rows as they stand.
- On the reviewer surface Name and Email are still rendered by the
  hardcoded reviewee-identity column in `review_surface.html`, not as
  display-field columns. On the Instruments page they are the
  display-field table's locked first two rows (`spec/instruments.md`
  "Display-field table").

## Audit-event detail schema

`AuditEvent.detail` is a free-form `JSON` column, but every new
write composes from a small set of named envelopes plus a few
orthogonal slots. Emitters pick the envelope that fits the
event's nature; mixing two payload envelopes in one event is a
smell that reads as the event trying to do two things at once.

The convention is enforced by the typed helpers in
`app/services/audit.py` (`audit.changes(...)` /
`audit.snapshot(...)` / `audit.counts(...)` /
`audit.set_changes(...)`) and by the per-event-type allowlist
`EVENT_SCHEMAS` in the same module, which every emitter's
`event_type` must be registered in. A Pydantic write-validation
gate holds the shape — strict mode (flipped on in tests) raises
`AuditDetailValidationError` on any registered-but-malformed
event; production mode logs and writes through: a `WARNING` record
under `app.services.audit` carrying `event` `audit.detail_schema_violation`
and the `event_type`, which the host's JSON log keeps.

### Identity slots (top-level, almost always present)

```jsonc
{
  "session_id": <int | null>,
  "session_code": "<str | null>",
  // … plus exactly one payload envelope, see below …
}
```

`session_id` mirrors the FK column; including it in `detail`
costs ~6 bytes per row and saves the audit-export consumer a
join. `session_code` is the operator-typed stable identifier;
including it stabilises bookmarks and search ("show me every
event for code 'CS101'") without joining against `sessions`.

For events whose FK column is null because the session row is
gone (`session.deleted`), top-level identity slots are absent
and identity lives inside the `snapshot` envelope on
column-mirror keys (`id` / `code`) instead.

### Payload envelopes (pick one)

#### `changes` — scalar-key updates

```jsonc
{
  "changes": {
    "name": ["old", "new"],
    "deadline": ["2026-05-01T00:00:00+00:00", "2026-05-15T00:00:00+00:00"],
    "help_contact": [null, "support@x.edu"]
  }
}
```

For `session.updated`, `instrument.field_updated`,
`email_template.updated`, `operator_email_settings.updated`.
Each value is a `[old, new]` two-tuple; `null` is allowed on
either side. No nested keys (use `set_changes` if you're
mutating a collection). Datetime / date values are serialised
to ISO-8601 strings by the helper.

#### `snapshot` — full-state capture

```jsonc
{
  "snapshot": {
    "id": 17,
    "name": "Final Review",
    "code": "FR2026",
    "deadline": "2026-06-01T00:00:00+00:00",
    "status": "draft"
    // … every column at the moment of the event …
  }
}
```

For events where the row is the subject — `session.created`,
`session.deleted`, `instrument.deleted`, `reviewer.created`.
Snapshot keys mirror DB column names; nested objects are
allowed (e.g. `snapshot.instruments` on `session.deleted`).

#### `counts` — aggregate ops

```jsonc
{
  "counts": {
    "reviewers": 8,
    "reviewees": 13,
    "assignments": 104
  }
}
```

For bulk operations — `assignments.generated`,
`reviewers.imported`, `reviewees.imported`,
`responses.deleted_all`, `responses.cleared`, and the handoff
create's `session.handoff_created` (`files`) and
`session.handoff_completed` (`reviewers`, `reviewees`); the re-send's
`session.handoff_updated` (`reviewers`, `reviewees`; its `context`
carries `transfer_id` and `source_app`); and the sender's fetch, `session.handoff_results_exported` (`rows`; `context`
`transfer_id`, `file`, `etag`) (`spec/handoffs.md` §8). All values are non-negative integers.

**Cascade slots.** A roster replace, delete-all or bulk delete
destroys rows in other tables, and each destroyed kind gets its own
count. The slots are **not the same on every event**:

| Event | Slots |
|---|---|
| `reviewers.imported` / `reviewees.imported` | `new`, `replaced`, `cascaded_assignments`, `cascaded_relationships` |
| the four roster `*.imported` events, **append** | `new`, `kept`; no cascade slots (an append deletes nothing); `context.mode = "append"` |
| the four roster `*.imported` events, **merge** | `new`, `updated`, `unchanged`; no cascade slots; `context.mode = "upsert"` |
| `reviewers.deleted_all` / `reviewees.deleted_all` | `deleted`, `cascaded_assignments`, `cascaded_relationships` |
| `reviewer.bulk_deleted` / `reviewee.bulk_deleted` | `deleted`, `cascaded_assignments`, `cascaded_responses`, `cascaded_relationships` |
| `reviewees.mirror_repaired` | `created`, `updated`, `deleted`: the reviewee rows an unchanged reviewer save brought into step under symmetric review, with `refs.reviewer_id` |

The import events (`reviewers.` / `reviewees.` / `observers.imported`)
also carry `directory_by_mail`, `directory_by_upn`,
`directory_not_found`, `directory_ambiguous` and `directory_not_checked`
in `counts` when the import ran a directory check, plus `directory_kept`
when a replace kept any not-checked row on its earlier account
(`spec/csv_contracts.md` §3.1).

`reviewers.directory_rechecked` / `reviewees.directory_rechecked` /
`observers.directory_rechecked` (the Upload card's recheck,
`app/services/directory_recheck.py`) carry `counts` of
`directory_by_mail`, `directory_by_upn`, `directory_not_found`,
`directory_ambiguous`, `directory_not_checked` and `directory_held` (found
on an account another row holds, left unbound), and
`context.directory_unchecked` when any address went unchecked (`"stopped"`
when the operator stopped it, *Stop and save*). A recheck
with nothing unmatched writes none.

**`context.mode`.** A replace carries no `mode`; an append is
`"append"` and a merge `"upsert"` (`spec/csv_contracts.md` §3.1a;
`EVENT_SCHEMAS` allows `context` on these events). A merge also writes
each updated row's own `reviewer.updated` / `reviewee.updated` /
`observer.updated` / `relationship.updated` event with the `changes`
envelope, so a row's history stays row by row.

`cascaded_responses` rides the **bulk delete alone**
(`app/services/roster_bulk.py`) — a roster import or delete-all
(`app/services/csv_imports/`) does not carry it. Note the event names
differ in number as well as in suffix: the import and delete-all events
are plural (`reviewers.`), the bulk-delete ones singular
(`reviewer.`); `app/services/audit.py` is the list.
`spec/setup_pages.md` states the contract per page.

`cascaded_relationships` is there because
`relationships.reviewer_id` / `reviewee_id` are `ondelete="CASCADE"`
and a roster replace takes every pair with it. It is **omitted rather
than zero** on the rosters that reach no relationship — all three
emitters splat an empty dict — so its absence means "not a roster this
cascade reaches" and `0` means "reached, and there were none".
`cascaded_assignments` is omitted the same way on `observers.imported`
and `observers.deleted_all`: no assignment references an observer.

#### `set_changes` — collection mutations

```jsonc
{
  "set_changes": {
    "added":   [{ "key": "tag_1", "label": "Department" }],
    "removed": [{ "key": "tag_old", "label": "Legacy" }],
    "updated": [{ "key": "tag_2", "changes": { "label": ["A", "B"] }}]
  }
}
```

For events that mutate a collection of children —
`instrument.display_fields_saved`,
`instrument.response_fields_saved`. Each entry in `added` /
`removed` is a flat dict (no nested envelopes). `updated`
entries carry their own `changes` sub-dict (same shape as the
top-level `changes` envelope; one level of nesting only).

### Orthogonal slots (combine freely with any envelope)

#### `reason` — top-level string

```jsonc
{ "reason": "deadline", "refs": { "instrument_id": 7 } }
```

For events triggered by a known cause: `session.invalidated` (a token
naming the setup mutation, e.g. `"reviewer_created"` or
`"instrument_added"`, or `"operator_revert"` when the operator reverts
a validated session; `session.reverted_to_draft` carries no reason),
cascade close (`reason: "deadline"`, or `"release"` when Release-from ends a review with no End; past rows may carry `"manual"`).
Free-form `str`; emitters pick from a small documented set per event
family rather than typing freely.

#### `refs` — cross-entity reference IDs

```jsonc
{ "refs": { "instrument_id": 7, "reviewer_id": 42 } }
```

For events whose subject isn't the session itself — when an
event scoped to a session is *about* a child entity (an
instrument, a reviewer, a response field). Keys end in `_id`
and values are integer PKs. The audit-export consumer reads
this to thread cross-entity rows together without re-joining
through every event's bespoke detail shape.

#### `context` — descriptive scalar metadata

```jsonc
{ "context": { "mode": "rule_based", "filename": "reviewers.csv" } }
```

For events that carry descriptive scalars that are part of the
audit story but don't fit any payload envelope or other slot —
`assignments.generated`'s `mode` (`"rule_based"`, the only mode),
`csv_imports`' `filename`,
`email_template.updated`'s `template`,
`session.activated`'s `prev_status`, `override_warnings` and `trigger`.
Keys are
short identifiers; values are `str`, `int`, or `bool` (no
nesting, no lists). `refs` stays int-PKs only and `counts`
stays non-negative-int only — `context` is the slot for
everything else that's a single scalar describing the *how*
or *from where* of the event.

`context` is small by design: if a key list reaches more than
4-5 entries, the event is probably trying to do two things at
once and should split.

### Empty-detail case

For events that need no payload (rare but legal, e.g. a
"viewed" event), `detail = None` is correct. Don't write
`detail = {}` — the model column is nullable; `None` is the
canonical "no payload" marker.

### Worked examples

| Event type | Envelope(s) | Canonical detail |
|---|---|---|
| `session.created` | `snapshot` | `{"session_id": 17, "session_code": "CS101", "snapshot": {"id": 17, "code": "CS101", "name": "Final Review"}}` |
| `session.updated` | `changes` | `{"session_id": 17, "session_code": "CS101", "changes": {"name": ["Spring", "Spring v2"]}}` |
| `session.deleted` | `snapshot` (no top-level identity) | `{"snapshot": {"id": 17, "code": "CS101", "name": "Final Review"}}` |
| `session.invalidated` | `reason` (no payload) | `{"session_id": 17, "session_code": "CS101", "reason": "reviewer_created"}` |
| `instrument.renamed` | `changes` + `refs` | `{"session_id": 17, "session_code": "GATE-2", "refs": {"instrument_id": 7}, "changes": {"name": ["Gate 1", "Gate 2: Interviews"]}}`; written when a linked application's re-send renames its instrument (segment 23F rung 7b) |
| `instrument.band1_links_set` | `changes` + `refs` | `{"session_id": 17, "session_code": "CS101", "refs": {"instrument_id": 7}, "changes": {"band1_touched_links": [["link1"], ["link1", "link2"]]}}`; a change to which Links are set also reverts a validated session to draft |
| `instrument.closed` | `reason` + `refs` | `{"session_id": 17, "session_code": "CS101", "refs": {"instrument_id": 7}, "reason": "deadline", "context": {"deadline": "2026-06-01T00:00:00+00:00"}}` |
| `assignments.generated` | `counts` + `context` + `refs` | `{"session_id": 17, "session_code": "CS101", "refs": {"instrument_id": 7}, "counts": {"new": 104, "deleted": 0, "kept": 0, "responses_deleted": 0, "pairs": 104, "instruments": 1}, "context": {"mode": "rule_based"}}` |
| `responses.saved` | `refs` + `counts` | `{"session_id": 17, "session_code": "CS101", "refs": {"reviewer_id": 42}, "counts": {"assignments_touched": 3, "responses_saved": 5}}` |
| `instrument.display_fields_saved` | `set_changes` + `refs` | `{"session_id": 17, "session_code": "CS101", "refs": {"instrument_id": 7}, "set_changes": {"added": [], "removed": [], "updated": [...]}}` |
| `workspace.user_unit_set` | `changes` + `refs` | `{"changes": {"unit": [null, "Department of Example"]}, "refs": {"target_user_id": 42}}` (no session identity; one event per row changed) |
| `session.owner_added` | `snapshot` + `refs` | `{"session_id": 17, "session_code": "CS101", "refs": {"target_user_id": 42}, "snapshot": {"user_id": 42, "email": "bob@example.edu", "role": "owner"}}` |
| `session.activation_scheduled` | `changes` | `{"session_id": 17, "session_code": "CS101", "changes": {"scheduled_activate_at": [null, "2026-06-01T09:00:00+00:00"]}}` |
| `session.scheduled_activation_skipped` | `reason` + `context` | `{"session_id": 17, "session_code": "CS101", "reason": "not_validated", "context": {"scheduled_at": "2026-06-01T09:00:00+00:00", "status_at_fire": "draft"}}` |
| `session.scheduled_activation_retry` / `_failed_persistent` | `reason` + `context` | `{"session_id": 17, ..., "reason": "<repr(exc)>", "context": {"scheduled_at": "...", "attempt": 1}}` (`attempts` on `_failed_persistent`) |
| `session.invite_schedule_updated` / `session.reminder_schedule_updated` | `changes` | `{"session_id": 17, ..., "changes": {"invite_offsets": [null, ["-P1D", "-PT2H"]]}}` |
| `session.scheduled_invites_fired` | `counts` + `context` | `{"session_id": 17, ..., "counts": {"sent": 12}, "context": {"anchor_at": "2026-06-01T09:00:00+00:00", "offset_index": 0, "offset": "-P1D", "scheduled_at": "2026-05-31T09:00:00+00:00", "actual_fired_at": "2026-05-31T09:00:42+00:00"}}` |
| `session.scheduled_invites_skipped` | `reason` + `context` | `{"session_id": 17, ..., "reason": "linked_app_email_off" \| "not_prepared" \| "invitations_not_created", "context": {"anchor_at": "...", "offset_index": 0, "offset": "-P1D", "scheduled_at": "..."}}` |
| `session.scheduled_reminders_fired` | `counts` + `context` | Same shape as `scheduled_invites_fired`, anchored on `deadline`. |
| `session.scheduled_reminders_skipped` | `reason` + `context` | `reason ∈ {"linked_app_email_off", "not_ready", "no_invitations", "outside_response_window"}`; same context keys. |
| `session.scheduled_invites_handled` / `session.scheduled_reminders_handled` | `context` | The Workflow card's **Mark as done** on a due prompt; same context keys as `_fired` (`anchor_at`, `offset_index`, `offset`, `scheduled_at`). Counted as fired for dedup (`spec/lifecycle.md` §8.2.6). |
| `session.scheduled_invites_retry` / `_failed_persistent` (and `session.scheduled_reminders_…`) | `reason` + `context` | An invite or reminder entry that raised (14G Item 1); the entry's context keys plus `attempt` (`attempts` on `_failed_persistent`, which consumes the entry). |
| `session.scheduled_event_failed` | `reason` + `context` | `{"session_id": 17, ..., "reason": "<repr(exc), first 200 characters>", "context": {"trigger": "invites" \| "activation" \| "reminders"}}`. Written by `observe_scheduled_events` when a trigger raises; not repeated while that trigger's latest one records the same reason. |

**Email and send events** (registered in `EVENT_SCHEMAS`):

| Event type | Envelope(s) |
|---|---|
| `invitation.queued` | `refs` (`invitation_id`, `reviewer_id`, `outbox_id`) + `context` (`trigger`) (+ identity); a scheduled pass queued the invitation email without stamping the invitation sent (14G Item 1, findings N10) |
| `email.sent` | `refs` (`outbox_id`, `invitation_id`, `reviewer_id`) + `context` (`kind`, `backend`) (+ identity) |
| `email.send_failed` | `reason` (the transport response) + `refs` + `context`, severity `warning` (+ identity) |
| `email.test_sent` | `reason` + `context`; the composer's **Send a test to me**, no outbox row (+ identity) |
| `invitation.send_reverted` | `changes` (the restored stamps) + `refs` (`invitation_id`, `reviewer_id`, `outbox_id`) (+ identity); a definite Graph refusal put the invitation's stamps back |
| `invitation.resent` | `refs` (`invitation_id`, `reviewer_id`, `outbox_id`) (+ identity); the drill-in's **Resend invitation** (`invitations.resend_invitation`) |
| `reviewer.end_extended` | `changes` (`{"end_at": [old, new]}`, ISO-8601 or `null`) + `refs` (`reviewer_id`) (+ identity); `reviewer_end.set_end` |
| `reviewer.end_cleared` | `snapshot` (`{"end_at": <the removed date>}`) + `refs` (`reviewer_id`) (+ identity); `reviewer_end.clear_end` |
| `reviewer.closed_early` | `snapshot` (`{"closed_early_at": <ISO-8601>}`) + `refs` (`reviewer_id`) (+ identity); `reviewer_end.close_now` |
| `reviewer.reopened` | `snapshot` (`{"closed_early_at": <the cleared time>}`) + `refs` (`reviewer_id`) + `reason` (`open_now`, `extended` or `revert`) (+ identity); `reviewer_end.open_now`, `reviewer_end.set_end` (a later End) and `revert_session_to_draft` (the checkbox) |
| `reviewers.end_extended` / `reviewers.end_cleared` / `reviewers.closed_early` / `reviewers.reopened` | `counts` (`selected`, `done`, `left_groups`, `unchanged`) + `context` (`groups`: the ticked status-group keys, comma-joined) (+ identity); one batch event per Bulk actions click (`reviewer_end_bulk.apply`), written after the per-reviewer `reviewer.*` events and in the same commit. `selected` is the count the page showed, `done` the reviewers changed, `left_groups` those shown but no longer in the ticked groups at the click or, by their progress, under the lock, `unchanged` those with nothing to do (an End already later, no extension, already closed, not closed) |
| `reviewer.opened` | `refs` (`reviewer_id`); the reviewer's arrival, at most once per 30 minutes |
| `operator.email_preference_set` | `changes` (`{key: [old, new]}`), no session identity; an Email settings toggle |
| `report.sent` | `counts` (`recipients`) + `context` (`event`, `session_code`) (+ identity); one report email to another owner, recorded after the action committed |
| `report.send_failed` | `counts` + `reason` (the refusal's kind, never its message) + `context` (+ identity); the report was not sent and the action stands |

**Observer roster events** (registered in `EVENT_SCHEMAS`):

| Event type | Envelope(s) |
|---|---|
| `observer.created` | `snapshot` (+ identity) |
| `observer.updated` | `changes` + `refs` (+ identity) |
| `observer.cohort_rule_assigned` | `snapshot` + `refs` (+ identity) |
| `observer.bulk_inactivated` / `.bulk_reactivated` | `snapshot` (+ identity) |
| `observer.bulk_deleted` | `counts` (+ identity) |
| `observers.imported` | `counts` + `context` (+ identity) |
| `observers.deleted_all` | `counts` (+ identity) |

The `observer.created` and `observers.imported` events emit
in `app/services/observers.py` and `app/services/csv_imports/`
respectively, following the same per-row / bulk-replace pattern
as the `reviewer.*` / `reviewers.*` family.

### Cutover boundary — 2026-05-07

**Rows written before 2026-05-07 do not follow the envelopes
above.** Each event family had its own idiosyncratic dict layout,
and the audit log is append-only, so those rows are never
rewritten. Anything that reads `detail` across the whole table —
the audit export above all — must branch on
`audit_events.created_at`, which is the only cutover marker there
is. Every write from that date onward is canonical.

## Access-control invariants

- **Operator lobby gate** — `GET /operator/*` is gated by
  `require_operator` / `require_session_operator` in
  `app/web/deps.py`. The router-level gate passes only
  `users.is_operator` or `users.is_sys_admin`; a `session_operators`
  row then scopes which sessions an operator reaches but does not by
  itself admit anyone. Membership in **any participant roster**
  (reviewer, reviewee, or observer) never confers operator access.
  This invariant is pinned by a regression test in
  `tests/integration/test_operator_lobby_access_gate.py`.

- **Three-tier role model.** The admin surface is a
  strict, nested hierarchy: **super-admin ⊇ admin ⊇ operator**.
  `users.is_operator` and `users.is_sys_admin` (admin) are stored
  columns; **super-admin is derived, never stored** — Cordware's
  platform role, which `app/auth/roles.py::is_super_admin` reads as
  case-insensitive membership in the deployer-config
  `SUPER_ADMIN_EMAILS`. Gates
  treat admin as implying operator; a super-admin self-heals to
  `is_sys_admin = is_operator = True` on every sign-in
  (`deps.py::_reassert_super_admin`). Admins add/revoke operators;
  super-admins add/revoke admins; the super-admin tier moves only in
  Azure App Settings. See `spec/audience_and_identity_model.md` §4.

- **Per-session owner delegation.** The session creator becomes the
  inaugural `session_operators` row (`role="owner"`); additional
  owners are added/removed by current owners, guarded by a
  last-owner floor, and audited via `session.owner_added` /
  `session.owner_removed`.

- **Participant gates** — `require_reviewee_with_current_grant` (which
  wraps `require_reviewee_in_session`) / `require_observer_in_session`
  gate the reviewee results and observer collation routes;
  `require_reviewer_in_session` gates the reviewer write-path. All
  refuse with a bare **404**, indistinguishable from an unknown session
  id, so a signed-in stranger cannot enumerate session ids by reading
  status codes. They match the signed-in user against the session roster
  (by object ID for a row bound to a directory account, else by email:
  `spec/audience_and_identity_model.md` "Identity match") and require the
  row to be `active`.

## Implementation principles

- Keep routes thin.
- Put business logic in services.
- Use explicit schemas at application boundaries.
- Keep authentication separate from authorization.
- Treat audit events as domain records, not ordinary logs.
- Keep the reviewer tabular surface isolated from the rest of the
  frontend complexity.
- Replace-all over append/merge for destructive operator workflows,
  with explicit confirm checkboxes and audit trails. Cascade effects
  (e.g. assignments deleted when a reviewer roster is replaced) are
  surfaced to the operator before they confirm. The one deliberate
  exception is assignment **regeneration**, which reconciles rather
  than replaces — inserting newly eligible pairs, dropping orphaned
  ones, and leaving matched pairs (and their saved responses)
  untouched. See `spec/assignments.md` "Reconcile + regenerate".
- Materialise rather than virtualise: the rule engine (including the
  synthetic Full Matrix) generates concrete Assignment rows
  rather than implying them, so downstream features query one uniform
  table regardless of instrument rule or group scoping.
