# Security posture

The security / compliance posture of Review Robin Web: who can do
what, what the app trusts, and which hardening items are
deliberately deferred. Pairs with `docs/known_limitations.md`.

## Authorization model

Every gate is a dependency in `app/web/deps.py`:

- **`require_operator`** — workspace allowlist gate. Mounted as a
  router-level dependency on the whole `routes_operator` package
  (`routes_operator/__init__.py`), so *every* `/operator/*` route is
  behind it. A signed-in user not on the operator/sys-admin
  allowlist is redirected to `/me?notice=organizers`.
- **`require_session_operator`** — per-session membership gate.
  Resolves `{session_id}` and **404s, bare,** unless the caller is an
  operator of *that* session — see *Session-id enumeration — found and
  closed* below for why, and for the one sys-admin exemption (403 on a
  session that exists and they do not own; existence is checked first).
  Before Segment 19F this was a 403 with a role-naming `detail`. Applied per-route on session-scoped operator
  routes, either directly or via slice helpers
  (`_require_instrument_in_session`, and its siblings)
  that also re-scope any child id to the session.
- **`require_sys_admin`** — workspace sys-admin gate; strictly
  tighter than `require_operator`. `require_sys_admin_or_session_operator`
  relaxes the per-session check for sys-admins — **narrowed by Segment 18S
  Item 3** to only `owners/add` (self-add bootstrap, self-only in the handler
  for non-owners) and `clone`. Every other session mutation (edit config,
  lobby rename/tag, remove owners) now requires `require_session_operator`
  (real ownership); a non-owner sys-admin elevates via the audited self-add
  door `POST /operator/sys-admin/sessions/{id}/adopt` (Diagnostics "Manage").
- **`require_reviewer_in_session`** — reviewer identity gate. **404s,
  bare,** on an archived session, and unless the caller has an *active* `Reviewer` row whose email
  matches the authenticated identity (case-insensitive).
- **`require_reviewee_in_session`** — reviewee identity gate. **404s,
  bare,** on an archived session, and unless the caller matches an *active* `Reviewee` row by email
  (case-insensitive); reviewees with a non-email identifier fail the
  reachability check. The reviewee results surface
  (`/me/sessions/{id}/results`) is gated by
  **`require_reviewee_with_current_grant`**, which composes this check
  with `visibility_policies.reviewee_has_current_grant` and gives the
  same bare 404 when no grant currently resolves (Segment 19F).
- **`require_observer_in_session`** — observer identity gate for the
  observer collation surface (`/me/sessions/{id}/collation`). **404s,
  bare,** on an archived session, and unless the caller matches an *active* `Observer` row by email
  (case-insensitive).

### Three-tier role hierarchy (Segment 18S)

**operator ⊂ admin (`is_sys_admin`) ⊂ super-admin.** Capabilities nest
strictly (super-admin ⊇ admin ⊇ operator). The top tier is
**config-anchored and protected**:

- **Super-admin is derived from `SUPER_ADMIN_EMAILS`** (deployer config),
  never a DB column. It is Cordware's platform role (segment 21C):
  Cordware reads the list and RRW reads the result through
  `app/auth/roles.py` (`is_super_admin`, `super_admin_configured`). No in-app path
  adds or removes one — only editing the App Setting can. App Settings are
  unreachable from inside the app, so this is the hard anchor. A super-admin
  **self-heals** to full admin rights on every sign-in
  (`_reassert_super_admin`).
- **Admin promote / demote is super-admin-only, and so is inviting as an
  admin.** The `promote` / `demote` service functions, and `invite` when the
  role chip is on `Invite as sys-admin`, require the **actor** to be a
  super-admin (`requires_super_admin`: 403 on Promote / Demote, a banner on
  Invite, whose chip a plain admin never sees); a plain sys-admin can no
  longer change who is an admin. Operator admit / revoke stays admin-gated. **No-super-tier
  fallback (18S Item 2):** when `SUPER_ADMIN_EMAILS` is empty (no super tier
  configured at all), this guard falls back to the pre-18S rule — any admin may
  promote/demote or invite admins — so a deploy that never sets the list can't lock its
  own admin management out. The strict rule engages only once a super-admin
  exists. A deployed env that boots with no super-admin logs a startup warning
  (`super_admin.unconfigured`, from the host).
- **Protected-super-admin guarantee.** No in-app action can demote, revoke,
  hard-remove, or detach-from-all-sessions a super-admin: `demote` /
  `revoke` / `remove_user` / `remove_from_all_sessions` refuse a super-admin
  **target** (`protected_super_admin` → 409), a guard that sits *above* the
  count-based `last_admin` floor (it protects a specific identity, not just a
  count). The Sys Admin UI mirrors this (controls hidden/disabled), but the
  service guards are the enforcement.
- **Local dev.** With `ALLOW_FAKE_AUTH=true`, `FAKE_AUTH_SUPER_ADMIN`
  (default on) treats the fake operator as a super-admin — inert in any
  deployed env, where the host refuses fake auth (below).

## §5.5a Identity matching — the fold

Every identity comparison in the app decides on an email match —
`get_or_create_user` once the Entra object id has not (below). Most
sit behind a gate audited in §5.6; three do not appear in that table
at all — `get_or_create_user` (which `User` row an authenticated
principal becomes), `auth.roles.is_super_admin`, and the reviewer
dashboard's roster match. Roster uniqueness and CSV de-duplication fold too, so read this
as the convention rather than as an enumeration. Settled 19N Item 2
(2026-09-13):

**`email_identity.normalize_email` — strip, then `str.lower`.** Not
`str.casefold`, and the reason is a security one rather than a
stylistic one. Casefold is the Unicode-correct fold for caseless
*search*; identity is not search. It maps `ß` to `ss`, so
`straße@example.com` and `strasse@example.com` — two different
mailboxes — become one comparison key. That key decides access at
`require_reviewer_in_session` / `require_reviewee_in_session` /
`require_observer_in_session` (`web/deps.py`), at
`auth.roles.is_super_admin`, at the reviewer dashboard's roster match
and at invite acceptance. Merging two people at any of them lets one
reach the other's surface: a fail-**open**. Lowering keeps them
distinct.

**The fold also strips**, which four of the sites it reached did not
do before — `is_super_admin`, the dashboard match, invite acceptance
and `get_or_create_user` all compared unstripped. Surrounding
whitespace on an identity now matches where it previously did not. A
widening, stated rather than absorbed: these identities arrive from
Easy Auth headers and a roster whose emails are stripped on write, so
the case is not expected, but the semantics changed and the change was
not the point of the item. `get_or_create_user` is the sharpest of the
four, because `auth/identity.py` never strips the parsed claim: before
this, a padded claim would have missed its own row and created a
second one. The row it creates now stores the address stripped too,
and `find_user` trims the stored side as well, so a row stored padded
before that still finds its owner; stored padded, it missed its own
stripped lookup on the next request, and the second insert answered
500 (findings P3). It is also the one site here the fail-open paragraph
above does not name, which is not an inconsistency: it always folded
with `.lower()`, never `.casefold()`, so it was exposed to the
whitespace gap but never to the merge.

**The Entra object id decides before the email** (findings P5).
`find_user` delegates to `users.find_signed_in_user`. First, a row
whose `external_principal_id` is the identity's object id is the user:
the one already holding the resolved email if several carry the id (a
build before this one gave a principal whose email changed a second
row), else the newest, the one that build created last and so the one
in use, whatever email the claims now resolve to, so a user whose
resolved email changes (under the claim priority below, or because
Entra renamed them) keeps their row, flags and session
ownership, and a pre-seeded invite for the new address cannot strand
that account. A row whose email differs from the resolved one, folded
as above, takes it, stripped, audited as `workspace.user_email_changed`
with no actor. If another row already holds that email, typically an
invite pre-seeded for the new address with newly granted flags or
ownerships, and it has never been signed in to (no principal id, no
audit activity as actor, no session, stash or data shape it
created), it is absorbed in the same transaction: flags OR'd,
memberships moved, the row deleted and its email taken, audited once as
`workspace.user_absorbed` naming both ids. A holder that has been
signed in to is someone's account: the row keeps its email, a warning
is logged, and nothing is merged. Only then does the email decide, as
above. An email match whose row holds no
principal id records this one, audited as
`workspace.user_principal_recorded` with no actor, so an invited row (`users.invite` stores none) is
found by principal id from its first sign-in on. A stored principal id
that differs is never overwritten. A missing or blank principal id
never matches and is never recorded on an existing row, and neither is
a fake one:
`FAKE_AUTH_PRINCIPAL_ID` is one slot every fake email shares.
`/auth/me/debug` finds the same row but writes, renames and absorbs
nothing. The object id is the Easy Auth `X-MS-CLIENT-PRINCIPAL-ID` header or the token's own
claim, never caller input. One case is left: an invited row that has
never recorded a principal id, whose email under the claim priority
differs from the one it was invited under, gets a fresh row on its next
sign-in; so does a row whose stored object id an older build took from a
different claim (`sub` before `oid`), when its email has changed too
and the `X-MS-CLIENT-PRINCIPAL-ID` header is absent.

**This was a live fail-open, not a hypothetical.** A `ß` holder
could not match their *own* lower-cased row — the closed direction —
but their casefolded key matched an unrelated *`ss`-spelled* row
exactly, at every gate above. Low likelihood in an
ASCII tenancy, no evidence it ever occurred, and closed now — but it
was a fail-open path and is recorded as one.

**The fold is applied in Python and never composed in SQL.** A site
that matches an email in SQL lowers the column (`func.lower(column)`,
trimmed as well on most roster lookups) and compares it with a value
folded in Python;
that is sound because the three implementations agree on every ASCII
identity. It is not extended to non-ASCII because **no two of them
agree there**. Measured 2026-09-13 against Postgres 16 (`C.UTF-8`),
SQLite, and CPython:

| input | Python `.lower()` | Postgres `lower()` | SQLite `lower()` |
|---|---|---|---|
| `ÄÖÜ` | `äöü` | `äöü` | `ÄÖÜ` — unchanged |
| `İstanbul` | `i̇stanbul` — 9 chars, `i` + U+0307 | `istanbul` — 8 chars | `İstanbul` — unchanged |

Two separate hazards, not one. **SQLite's `lower()` is ASCII-only**,
so a `func.lower` comparison means something different in the test
suite than in production. And **Python and Postgres disagree on `İ`**
— Python keeps a combining dot the database drops — so the Python and
SQL sides of one comparison can disagree *in production*, with no test
able to show it. A fold split across that boundary cannot be made
correct for non-ASCII; it can only be kept out of the way.

**Known and accepted limits.**

- **Non-ASCII case** (`Ä`, `İ`) does not fold. A roster row and an
  access check could disagree, which fails *closed* — a legitimate
  participant refused, never a stranger admitted. Closing this needs a
  stored normalized column folded in Python at write and compared with
  `==`; deferred, and unjustified while the tenancy is ASCII.
- **The local part is lower-cased**, which RFC 5321 does not licence —
  local parts are case-sensitive there. Universally ignored by mail
  systems and contrary to user expectation if honoured. A deliberate
  concession.

**How it is held.** Two structural tests in
`tests/unit/test_email_identity_fold.py`. The first forbids a second,
inline fold inside a listed set of identity-deciding modules. The
second scans **all** of `app/` for a comparison or fold against
`.email` / `.email_or_identifier` and requires it to reach
`normalize_email` — on the line or anywhere in its enclosing function
— or to carry a `# not-identity:` comment above it inside that
function. The second exists because the first is a list someone has to
remember to extend, and two verification passes each found a gate it
had not been extended to; the column set is closed where the module
set is not. A fold or comparison that is not an identity match — a
picker filter, a dirty check, a CSV `Status` value or a tag — stays
only with a `# not-identity:` comment saying so, which makes whoever
adds the next one state which kind it is.

Coverage also includes the eszett distinctness and the
SQLite/Postgres divergence.

## §5.6 Permission audit

Reviewed 2026-05-18. Every route family resolves identity through
the dependencies above; no route trusts a client-supplied actor id.

| Route family | Gate | Notes |
|---|---|---|
| `/operator/*` (all) | `require_operator` | Router-level dependency — no operator route can skip it. |
| Operator session-scoped routes | `require_session_operator` | Direct or via `_require_*_in_session` helpers. |
| `/operator/sessions` bulk routes (tags / archive / bulk-delete) | `require_operator` + per-id check | Each client-supplied `session_id` is re-resolved with `sessions.get_for_user`; non-owned ids are skipped. |
| `/operator/sys-admin/*` | `require_sys_admin` | Includes user admit/revoke/promote/demote/remove. Segment 18S adds a service-layer actor-super guard on promote/demote and on invite-as-admin (`requires_super_admin`) and a target-super protection on demote/revoke/remove/remove-from-sessions (`protected_super_admin`). |
| Export routes (`/export/*.csv`, `bundle.zip`) | `require_session_operator` | |
| `/export/audit_log.csv` | `require_sys_admin` | Tightened in Segment 16C PR 1. |
| Reviewer surface + save/submit/clear | `require_reviewer_in_session` | Refusal is a bare 404 (19F). The save / submit / clear **403s** are a separate post-gate check on a caller already confirmed as a reviewer — the session isn't accepting, isn't open, or the reviewer has nothing assigned; the 403 renders the page again with the cause and what was typed (`spec/reviewer-surface.md` "Lifecycle gating"). |
| Reviewee results (`/me/sessions/{id}/results` + acknowledge) | `require_reviewee_with_current_grant` | Active-`Reviewee` email match **plus** a currently-resolving visibility grant (19F); non-email identifiers fail reachability. Every refusal is a bare 404, so "no grant" and "not a reviewee" are indistinguishable. |
| Observer collation (`/me/sessions/{id}/collation` + CSV) | `require_observer_in_session` | Active-`Observer` email match; refusal is a bare 404 (19F). |
| `/me/invite/{token}` | identity + token lookup | Email-mismatch → dedicated 403 page. |
| `/about`, `/guide` | `get_or_create_user` | Authentication only: any signed-in user. `/guide` shows the sections the viewer's roles resolve and 303s to `/about` when none do. |
| `/templates/*.zip` | `get_current_user` | Authentication only: the payload is the same constant CSV headers and mock rows for everyone, with no session and no database read. |

POST endpoints verified not to trust client-side identifiers:
reviewer `save`/`submit` name answers by ordinal among the reviewer's
own assignments on the page (19V Item 2), so a form body carries no
assignment ID; a form posted against a changed page answers 409, and
the write service still builds its index from `_reviewer_assignments`
(scoped to `reviewer_id`), dropping anything else. Operator child-id routes 404 on cross-session ids via the
`_require_*_in_session` helpers.

**Result:** no route trusts a client-supplied identity. The audit did
miss one gap — the gates' 404/403 split leaked which session ids exist —
since closed ("Session-id enumeration — found and closed" below).

## §5.7 Destructive-action audit

Reviewed 2026-05-18. Each destructive action carries an explicit
confirmation, a permission gate, and an audit event (every mutating
service writes an `audit_events` row).

| Action | Confirm | Permission | Audit |
|---|---|---|---|
| Delete response data (`/delete-data`) | `confirm=true`, **plus `_require_not_ready`** (any state but `ready`) | `require_session_operator` | ✓ |
| Delete session (`/delete`, `/bulk-delete`, `/bulk-delete-archived`) | `confirm=true`, **plus `_require_not_ready`** on `/delete` (any state but `ready`); `/bulk-delete` skips sessions that are `ready` or `archived` (it accepts `draft`, `validated` and `expired`), and `/bulk-delete-archived` deletes only archived ones | `require_session_operator` / per-id check | ✓ |
| Close / reopen session (`/activate`, `/revert`, `/workflow/activate`) | `acknowledge_warnings=true` on `/activate` when the readiness report has warnings (`/workflow/activate` sends those to the Validate page instead); `confirm=true` on `/revert` from `ready` or `expired` | `require_session_operator` | ✓ |
| Replace reviewers / reviewees roster | `confirm_replace` + response-loss ack | `require_session_operator` | ✓ |
| Append to / merge with a roster (the four Upload cards; 19Z) | the `append` or `merge` tick, exclusive with `confirm_replace`; no response-loss ack (nothing is deleted); a merge that would clear group answers asks with `acknowledge_group_clear` | `require_session_operator` | ✓ |
| Delete all reviewers / reviewees (`delete-all`) | `confirm=true` + response-loss ack | `require_session_operator` | ✓ |
| Delete all observers (`delete-all`) | `confirm=true` only — nothing references an observer, so no response can be lost | `require_session_operator` (via `require_observers_enabled_session`) | ✓ |
| Replace assignments (generate) | `confirm_replace` + response-loss ack | `require_session_operator` | ✓ |
| Replace relationships (`delete-all`) | `confirm=true` | `require_session_operator` | ✓ |
| Replace settings (`/import-config`, Quick Setup Settings) — rebuilds every instrument, deleting assignments and responses | `confirm_replace` + response-loss ack (findings C3), + `acknowledge_instrument_deletion` carrying the count when the file deletes instruments it does not name (findings S4) | `require_session_operator` | ✓ |
| Delete instrument / field | `confirm=true` | `require_session_operator` (via helper) | ✓ |
| Reviewer clear (`/clear`) | `confirm=true` | `require_reviewer_in_session` | ✓ |
| Revoke / regenerate invitation links | operator UI action | `require_session_operator` | ✓ |
| Purge and archive (`/bulk-archive`, the lobby expander and the Extract data Archive card) | each ticked **Archive after purging** box (responses / rosters / audit log) is the confirmation for that deletion; none ticked is a plain archive that deletes nothing (author's ruling, 2026-10-07) | per-id `sessions.get_for_user`; an activated session is skipped | ✓ |
| Remove a user from all sessions / Delete a user (Sys Admin → Accounts) | the selected rows and the row expander's own button; Delete needs the expander's `confirm=true` tick (**400** without it), Remove from all sessions needs none. The batch is all or nothing, and the guards refuse anything with data behind it (`sole_owner`, `owns_sessions`, `has_history`, `last_admin`, `protected_super_admin`), the two counts judged on the state after the batch (`spec/permissions.md` §4.1) | `require_sys_admin` | ✓ |

**The lifecycle gate is a third gate, not a restatement of the other two** (19C Item 3; now `_require_not_ready`, defined in `app/web/routes_operator/_shared.py` and called by the two routes in `_session_home.py`, which widened it from `_require_editable` on 2026-10-02 so a finished or archived session can be deleted). Permission says *who*, the confirm token says *they meant it*, and this says *the session is in a state where destroying data is coherent*: both routes refuse while the session is `ready`, so an operator has to pause it first. A live review is the one moment when deleting its responses is most likely to be a mistake and least likely to be recoverable. See `spec/session_home.md` §3.

User-facing warnings are rendered by the operator templates that
own each confirm checkbox; they are not exercised by the test
suite and are verified in a browser, locally or on a deployment.

**Result: no gaps found.** Re-checked 2026-10-07, when the corpus sweep
found purge-and-archive and the two Sys Admin removes missing from the
table (findings H2); they are listed above.

## Session-id enumeration — found and closed (2026-09-07)

**Vector.** Until Segment 19F PR 1 the four session-scoped gates split
their refusals: **404** for "no such session", **403** for "the session
exists but you are not on it", each 403 carrying a `detail` that named
the role in prose — *"You are not an active reviewer in this session"*,
*"You do not have access to this session"*. Any signed-in account could
therefore walk `/operator/sessions/{n}` or `/me/sessions/{n}/results`
and learn, from the status code alone, **which session ids exist and how
many there are**. Sign-in is open to the whole tenant
(`spec/role_landing_and_visibility.md` §1), so "any signed-in account"
means anyone in the institution.

**Severity: low, and worth fixing anyway.** No content leaked — every
gate refused before rendering — and session ids are sequential integers,
so the count was inferable from a single owned session's id. What leaked
was existence, count and rate of creation.

**Found by probing a running app**, not by reading the gates: the four
of them were exercised with a signed-in stranger against both an
existing session and an absent id, and the responses differed. The
reading had in fact gone the other way — `spec/permissions.md` argued
that `require_session_operator` checking membership first meant "a
non-member sees 403, never a 404 that leaks existence", which has the
threat model backwards. That inverted note is corrected in place rather
than deleted; it is why the vector survived review.

**Closed** by making every session-scoped refusal a bare 404, identical
to an unknown id in both status and body.
`tests/integration/test_session_enumeration_gate.py` asserts the
indistinguishability per gate by probing *both* sides, so a gate that
answered 404 for one and something else for the other still fails.
`require_operator` (303) and `require_sys_admin` (403) are untouched:
neither takes a session id.

**One exemption** (author, 2026-09-07): a **sys-admin** — and so a
super-admin, since both sign-in paths force `is_sys_admin` for them —
who is not an owner of an **existing** session gets a 403 naming the
adopt door rather than the uniform 404, on `require_session_operator`
only. It conceals nothing from them: `/operator/sys-admin/sessions`
lists every session by name and links each to that very route, so the
404 would have broken a link the app itself renders while hiding
something the same person can read on the previous page. It sits behind
an existence check, or it would answer "you are not an owner" for ids
that never existed — a worse leak than the one being closed. The three
participant gates carry no exemption: nothing routes a sys-admin to
`/results` or `/collation`.

**Not closed by this, and deliberately so:** sign-in itself stays open
to the tenant. That is the author's decision of 2026-09-07, recorded in
`spec/role_landing_and_visibility.md` §6. The 404 change is what makes
that posture cheap to hold — a signed-in stranger can now learn nothing
from the session surfaces at all.

## Denial-path test coverage

| Gate | Test |
|---|---|
| `require_operator` | `test_operator_allowlist_gate.py` |
| `require_session_operator` | `test_assignment_routes.py::test_non_operator_gets_404_on_assignments_hub_and_post` |
| `require_sys_admin` | `test_sys_admin_chrome.py` (root + diagnostics) |
| `require_reviewer_in_session` | `test_reviewer_response_flow.py::test_other_session_url_returns_404`, `::test_inactive_reviewer_row_404s_on_surface` |
| Client-id trust (reviewer POST) | `test_reviewer_response_flow.py::test_save_drops_foreign_assignment_id_from_post` |
| Export sys-admin gate | `test_extracts_audit_log_route.py::test_audit_log_route_rejects_non_sys_admin` |
| Session-id enumeration (all four session-scoped gates) | `test_session_enumeration_gate.py` |

## Identity trust model — Azure Easy Auth

In deployed environments the app does **not** implement
authentication itself. Azure App Service Authentication ("Easy
Auth") sits in front of the app: an unauthenticated request is
bounced to Microsoft Entra ID and never reaches Python. A request
that does reach a route handler has already been authenticated by
the platform, and Easy Auth injects the identity as request
headers (`X-MS-CLIENT-PRINCIPAL` and friends).

What this means for the trust boundary:

- `cordware/identity.py`, the host's Easy Auth parser, which
  `app/auth/identity.py` re-exports, **trusts** the
  `X-MS-CLIENT-PRINCIPAL*` headers. That trust is only sound because Easy Auth strips
  client-supplied copies of those headers before forwarding — a
  caller cannot forge identity by setting the header themselves.
  This holds **only** while the app is reached through the App
  Service front end with Easy Auth enabled. Exposing the
  container directly (or disabling Easy Auth) would break the
  model.
- The app's own gates (`require_operator` / `require_session_operator`
  / `require_sys_admin` / `require_reviewer_in_session`, see the
  Authorization model above) are layered **on top** of that
  authenticated identity — they decide *what* an authenticated
  user may do, not *whether* they are who they claim.
- The health probes are the only routes meant to be excluded from Easy
  Auth (so platform probes don't bounce through sign-in): the Cordware
  host's `/health` and each mounted application's, `/reviewrobin/health`
  among them, none exposing data. The exclusion is the host's setting
  (`docs/deployment.md`). RRW is served under `/reviewrobin` (segment 21D); Easy Auth's
  `/.auth/*` paths stay at the host level, so sign-out is
  `/.auth/logout` from every page.

### Identity-subsystem mechanics

*Easy Auth is App Service Authentication V2; the app never implements
MSAL / OpenID Connect itself — it only reads the headers Easy Auth
injects.*

- **Easy Auth config the host needs** (`docs/deployment.md`):
  authentication enabled, "Require authentication", unauthenticated →
  HTTP 302 to Microsoft, token store enabled, and each mount's `/health`
  in `globalValidation.excludedPaths` of the `authsettingsV2` resource.
- **Headers consumed** by `cordware/identity.py`:
  `X-MS-CLIENT-PRINCIPAL-NAME` (UPN/email),
  `X-MS-CLIENT-PRINCIPAL-ID` (Entra object id),
  `X-MS-CLIENT-PRINCIPAL-IDP` (provider, e.g. `aad`), and
  `X-MS-CLIENT-PRINCIPAL` (base64 JSON claim set). Its claims are read
  first: `X-MS-CLIENT-PRINCIPAL-NAME` supplies the email only when the
  claim set has none, and only the object id and the provider prefer
  the simple headers. Each slot takes the first claim type its priority
  names, whatever order the token lists them in (findings P5): the
  email is `emailaddress`, then `preferred_username`, then `email`; the
  object id is the `objectidentifier` URI, then `oid`, then `sub`; the
  name is `name`, then the `name` URI. A changed email reaches the same
  `users` row through the object id (§5.5a). Beside them, `tenant_id`
  (`tenantid`, `tid`), `upn` (the `upn` claims, then
  `preferred_username`) and `mail` (`emailaddress`, `email`) are kept
  apart for roster matching (`cordware/spec/identity.md`). On the
  institutional deployment `emailaddress` is the mail address and
  `preferred_username` the sign-in name, which differ, so `email` is the
  mail address and every `*_EMAILS` list holds mail addresses. The parser is
  defensive: a malformed `X-MS-CLIENT-PRINCIPAL` falls back to the
  simple headers rather than raising.
- **Fake auth** (local only): with `ALLOW_FAKE_AUTH=true`,
  `FAKE_AUTH_EMAIL` / `FAKE_AUTH_NAME` inject an identity carrying
  `is_fake=True` / `provider="fake"`. Activates only when no Easy Auth
  headers are present. See "`ALLOW_FAKE_AUTH` gating" below for the
  deployed-environment guard.
- **Diagnostic routes** (under RRW's `/reviewrobin` prefix): `GET /auth/me` (JSON — `principal_id`,
  `email`, `name`, `provider`, `is_fake`, `is_super_admin`) and `GET /auth/me/debug`
  (HTML — the parsed `AuthenticatedUser`, the raw decoded claims list,
  a fake-auth pill when the local fallback is in use, and a
  `/.auth/logout` sign-out link).

## Outbound mail

Since segment 14F an operator's click sends email: per-row Send and Send
reminder, and Send a test to me, go out as `POST /me/sendMail` on the
operator's own delegated Graph token, from their own mailbox. RRW holds no
mail credential and sets no From. The host's mailer
(`cordware/spec/identity.md`, "Sending mail") follows no redirect, so the
token never reaches another host; never retries a `5xx` or a network
failure, which could send twice; and logs no address.

**Scheduled mail (14G Item 2)** goes out as the host's notifications
mailbox with nobody signed in, through the host's app-only mailer
(`cordware/app_mail.py`, "Sending as the notifications mailbox"): IT's
application `Mail.Send`, scoped to that one mailbox and checked so
(2026-12-06: a send as another mailbox is refused). The app-only token,
like the delegated one, stays in the host, and no credential reaches `app/`; RRW's clock hands over a message
and the operator as its Reply-To. Only rows a scheduled pass queued are
sent, and only while `RRW_SCHEDULED_SEND` is on. Bulk sending stays off
until 14G Item 5.

## CSRF posture (decided 2026-05-03)

Review Robin relies on **Easy Auth + `SameSite=Lax` session cookies**
for CSRF protection and does not implement anti-CSRF tokens in app code
(segment-plan decision 2). A deliberate fit-for-purpose choice for a
single-tenant pilot behind Easy Auth, not an oversight.

**Threat model.** Authenticated session cookies are the only thing a
forged cross-origin POST could replay. Easy Auth's session cookie
(`AppServiceAuthSession`) is set by the App Service platform with
`HttpOnly`, `Secure` (HTTPS-only), and `SameSite=Lax` (the modern
browser default). A `SameSite=Lax` cookie is **not** sent on a
cross-origin POST / PUT / DELETE / PATCH — so a forged form submit from
another origin reaches the app with no auth cookie, fails Easy Auth's
gate, and never hits a route handler. Top-level cross-origin GET
navigation still sends the cookie (the `Lax` exception), but every
route that changes state on the caller's say-so is a POST, so the GET
exception isn't exploitable. The GETs that write record or follow
through on what is already set, never a caller's choice:

- **Session Home, the four Operations pages (Validate, Assignments,
  Invitations, Responses) and the Sessions lobby** run
  `observe_scheduled_events` first, which fires the session's past-due
  scheduled activation, invites and reminders; the lobby runs it for
  each session it lists.
- **The Instruments page and the reviewer surface** run
  `lifecycle.observe_deadline` first, which closes the session's
  instruments and writes the close's audit events once the deadline
  has passed. A reviewer's GET of the surface or the summary also stamps
  when they last opened it, with an audit row, at most once per half hour
  (`reviewers.mark_opened`). The Instruments GET also seeds and prunes the
  display-field rows its rosters imply (`build_instruments_context`).
- **Every extract download** (`/sessions/{id}/export/*` and the saved
  data-shape `download.csv`), and a handoff's `results.csv` or
  `completion.csv` fetch (`spec/handoffs.md` §10), writes and commits its
  own audit row.
- **`/me/invite/{token}`** records the invitation open
  (`invitations.record_open`) once the signed-in email matches the
  invited reviewer.
- **The first authenticated request** from a new principal creates its
  `users` row (`get_or_create_user`) or records its principal id on
  the invited row it matches, and the first after a known principal's
  email changes moves its row to the new email or folds a never-used
  invite row for that email into it (§5.5a).

None takes input that changes what is written, and a cross-origin page
cannot read the response, so a forged navigation gains at most what the
next legitimate visit would have written anyway: a due transition fired
early, derived rows brought up to date, an opened stamp, or an audit row
of a download its author never sees.

**Verification.** The `SameSite=Lax` default has been App Service's
behaviour since 2020 (Chrome 80). Confirm on the first deployment by inspecting the `Set-Cookie` header on the auth response
(`AppServiceAuthSession=`). If Microsoft ever changes the platform
default, this section is the canonical place to revisit the decision.

**Alternatives ruled out (and why that's fine).**

- *CSRF tokens per form* — would need a token-mint-and-verify
  middleware + per-form plumbing across every state-changing POST.
  Defence in depth, but redundant with `SameSite=Lax` behind Easy Auth.
- *Origin / Referer checks* — possible without tokens, but again
  redundant with the cookie's `SameSite=Lax`.
- *Custom request headers (`X-Requested-With`)* — a `<form>`
  cannot send one, and most of the app's POSTs are forms, so it could
  cover only the few sent by `fetch`; redundant there too.

**The posture covers every application the host mounts**, not RRW
alone: Residential's forms, and the Email Address Checker's `/check` and
`/preview`, which take ordinary form posts (its `/lookup` takes JSON
only, beside the cookie). A cross-site post to any of them arrives
signed out and Easy Auth refuses it (findings N3, 2026-11-03, ruled
closed by the author on 2026-11-04). The one residue is a page on
another host under the institution's own registrable domain, which a
browser counts as the same *site* and so sends a `Lax` cookie to: such
a page could make a signed-in super-admin's browser run the Checker's
lookups of addresses it chose, whose results it cannot read. The cost is
directory calls, not data; an Origin check on those two routes would
close it if a co-hosted institutional site ever became a concern.

If the deployment model ever shifts (multi-tenant, embedded iframe from
a foreign origin), revisit this and likely add CSRF tokens.

**Local dev / `ALLOW_FAKE_AUTH=true`.** The fake-auth path reads no
headers and no cookies — it injects an identity from settings when no
Easy Auth header is present — so SameSite-on-the-cookie doesn't apply; local
dev is single-origin (`127.0.0.1:8000`), so cross-origin CSRF isn't a
realistic threat anyway.

## `ALLOW_FAKE_AUTH` gating

`ALLOW_FAKE_AUTH=true` swaps the Easy Auth header parsing for a
fake injected identity — the local development escape hatch, since
there is no Easy Auth in front of a laptop / sandbox. It **must
stay `false` in every deployed environment**; with it on, anyone
would be handed a fake operator identity.

Defence against that footgun (segment 21C, enforced by the host):

- It defaults to `false` (`cordware/settings.py`).
- **The host refuses to start** with `ALLOW_FAKE_AUTH` on and
  `APP_ENV` anything but `local`: `cordware.main.check_fake_auth` logs
  `identity.fake_auth_refused` and raises before any application is
  built. With it on locally, the host warns on every start
  (`identity.fake_auth_enabled`).
- The companion `FAKE_AUTH_OPERATOR` / `FAKE_AUTH_SYS_ADMIN`
  flags are honoured only for an identity marked `is_fake`, which
  Cordware sets only on the fake user, so they are inert in a
  deployed environment regardless.
- `docs/deployment.md` says it must stay off in a deployment, which
  sets `APP_ENV` to a non-`local` value.

Identity is interpreted by the host, not RRW: `cordware/identity.py`
is the one Easy Auth parser, and `app/auth/identity.py` re-exports it
(`cordware/spec/identity.md`).

## Deferred hardening

The following are out of scope for the Segment 14A in-app
hardening ladder — they need the Azure portal or a later segment.
Tracked in `guide/deferred_consolidated.md`. The infrastructure rows,
in the second table, describe the dormant dev slot, whose notes are
archived with the deployment. The institutional
environment already has private endpoints for the Web App and Key Vault,
a privately provisioned Postgres (no public access), VNet integration,
an in-VNet runner, an Application Insights resource, and its database
URLs as Key Vault references; nothing sends the app's logs to Insights
yet (recorded privately with the deployment).

| Item | Status |
|---|---|
| Staging slot + manual-approval production deploy gate | Not a slot: production is released privately, with its own approval gate (`docs/deployment.md`) |
| Postgres-specific column types / `ENUM` / `JSONB` GIN indexes | Deferred infrastructure (`guide/deferred_consolidated.md`) |
| CSV formula injection | Deferred — extracts write cells verbatim, participant answers included, so a spreadsheet evaluates a leading `=` / `+` / `-` / `@` (`spec/csv_contracts.md` §2) |

**Before the cutover: the dormant dev slot.** Production has served from
the institutional environment since 2026-10-31. These rows describe the
dev slot that served until then, kept as it stood:

| Item | Status on the dev slot |
|---|---|
| Key Vault references for App Settings secrets | Deferred — secrets lived as plain App Settings / GitHub secrets |
| VNet integration / private endpoints for Postgres | Deferred — public access + firewall allow-list |
| Application Insights resource | Deferred — logs are already structured/JSON and ingestible once it exists (PR 1) |
