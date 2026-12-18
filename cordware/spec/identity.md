# Cordware identity

The contract of the trusted identity Cordware supplies to every mounted
application. Design and rationale are in
`docs/archive/cordware_repository_strategy_v0.8.md` §3; the host's startup, guard and
log events are in `cordware/spec/host.md`. This file states what an
application can rely on.

Cordware is the only reader of Azure Easy Auth's `X-MS-CLIENT-PRINCIPAL*`
headers and the only source of the fake local identity. It decides **who the
request is from**. Each application maps that to its own users and
permissions; nothing here decides what anyone may do. The module is
`cordware/identity.py`; its settings are `cordware/settings.py`.

RRW re-exports it under its own names in `app/auth/identity.py`
(`spec/architecture.md`).

## `Identity`

A frozen dataclass.

| Field | Meaning |
|---|---|
| `principal_id` | The provider's stable id for the account (Entra object id), or `None`. |
| `email` | As the provider gave it, not normalized, or `None`. |
| `name` | Display name, or `None`. |
| `provider` | The identity provider, or `None`; `"fake"` on the fake identity. |
| `is_fake` | `True` only on the fake identity. Default `False`. |
| `is_alternate` | `True` only on an alternate fake account (below), which is also `is_fake`. Default `False`. |
| `tenant_id` | The account's directory tenant (Entra `tid`), or `None`. |
| `upn` | The account's user principal name, as the provider gave it, or `None`. |
| `mail` | The account's primary email, as the provider gave it, or `None`. Never the UPN standing in for it. |
| `resolved_with` | The `IdentitySettings` passed to `resolve_identity`, or `None`. Not part of equality or `repr`: two resolutions of one principal are the same identity. |

`tenant_id`, `upn` and `mail` are for an application that matches a roster
on first sign-in and then binds on the tenant and the Entra object ID:
Residential tries the UPN and the primary email as separate candidates, so
neither may stand in for the other
(`residentialapps/docs/residentialapps_email_identity_matching.md`).
`principal_id` is the object ID whenever `X-MS-CLIENT-PRINCIPAL-ID` or an
object-ID claim is present, which Easy Auth sends for Entra; its last
fallback, `sub`, is a per-application identifier, not the object ID, so an
application binding on it should hold out for one of the others.
`email` is unchanged: the one address RRW and the super-admin list read, by
its own order below, in which `preferred_username` (often the UPN) comes
before the `email` claim. All three new fields default to `None`, so an
`Identity` built without them is as before.

**Matching a person.** An application that keeps a roster of directory
accounts matches a signed-in person on `principal_id`, the object ID,
never on `email` or `upn` against an address written in the roster:
Entra does not keep one account's mail distinct from another account's
sign-in name, and the fake directory models exactly that collision
(`FAKE_USERS` in `cordware/graph.py`). RRW resolves each roster address
to an account at upload and compares the object ID with the current
request's `principal_id`; a row with no account matches by `email`
(`spec/audience_and_identity_model.md` "Identity match"). RRW stores the
object ID normalized, stripped and lower-cased
(`email_identity.normalize_object_id`), on roster rows and on
`users.external_principal_id` alike, and compares the request's
`principal_id` normalized the same way, so the account match is a plain
equality the column's index can serve (segment 20G). A `sub` fallback is
folded the same way. The fake
identity's `principal_id` is one shared constant and binds nothing.
`email` falls back to `preferred_username` when no email claim is
issued (table below), so a deployment must issue the email claim for
mail-only matching, and the allowlists, to compare mail.

Computed properties, never stored:

- `display_label` is `name`, else `email`, else `""`.
- `is_super_admin` is `is_super_admin_email(email)`.
- `super_admin_configured` is `super_admin_configured()`.

Both role properties read `resolved_with` when it is set, else the host's
settings. The flag, the predicate and `super_admin_configured` therefore agree
by construction, and an identity built by hand answers as a resolved one
would.

## Resolution

- **`get_identity(request)`** is the only dependency. It takes the request and
  nothing else, and calls `resolve_identity(request)`. FastAPI reads every
  parameter of a dependency from the request, so a settings parameter would
  become an optional body and a caller could post
  `{"allow_fake_auth": true}`. A test pins the signature to `request` alone.
- **`resolve_identity(request, settings=None)`** is the same resolution with
  an `IdentitySettings` passed in, for tests. **Never a dependency.** With
  `settings` given, the identity returned carries them as `resolved_with`.
- **`current_identity(request, settings=None)`** runs steps 1 and 2 below
  and returns `None` where step 3 would refuse: no 401, no count, no
  `identity.headers_missing` (`identity.header_malformed` is still logged,
  as on every request). `resolve_identity` calls it, so the two cannot
  diverge. For a page that shows who is signed in without requiring it
  (the host's landing page, `cordware/spec/host.md`).

Resolution order:

1. Easy Auth headers present: the identity parsed from them (below).
2. Else, if `ALLOW_FAKE_AUTH` is on: the fake identity, or the fake account its
   cookie names while the switch is allowed (below).
3. Else a **401** `Not authenticated` (`HTTPException`), and the request is
   counted as missing headers (Logging).

Easy Auth headers win over the fake identity when both could apply. Whether the
identity is *enough* for an application (RRW answers 401 when there is no
email) is the application's rule.

## Easy Auth headers

Headers count as present when any of `X-MS-CLIENT-PRINCIPAL-NAME`,
`X-MS-CLIENT-PRINCIPAL-ID` or `X-MS-CLIENT-PRINCIPAL` is non-empty
(`X-MS-CLIENT-PRINCIPAL-IDP` alone does not).

`X-MS-CLIENT-PRINCIPAL` is base64 (strict) of JSON text, an object with a
`claims` list of `{typ, val}` objects. The text is read as `json.loads` reads
bytes: UTF-8, a UTF-8 BOM, or the UTF-16 / UTF-32 it detects. A value that is
not base64, not decodable JSON, or not a JSON object is malformed, as is one
past Python's integer-digit or nesting limits: the header contributes
nothing and `identity.header_malformed` is logged. An object without a
`claims` list is not malformed; it contributes no claims, and a non-empty
string `auth_typ` (or else `identityProvider`) still names the provider.
Entries of `claims` that are not objects with a non-empty string `val` are
skipped.

A claim is chosen by the **order of the types listed below**, not the token's
own claim order; within one type the first non-empty value wins. Each field
takes the first source that has a value:

| Field | Sources, in order |
|---|---|
| `email` | claim `http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress`, `preferred_username`, `email`, each counting only when non-empty after strip; then `X-MS-CLIENT-PRINCIPAL-NAME` if it contains `@` |
| `name` | claim `name`, `http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name`; then `X-MS-CLIENT-PRINCIPAL-NAME` if it has no `@` and no claim gave an email |
| `principal_id` | `X-MS-CLIENT-PRINCIPAL-ID`; then claim `http://schemas.microsoft.com/identity/claims/objectidentifier`, `oid`, `sub`; the header and each claim counting only when non-empty after strip |
| `provider` | `X-MS-CLIENT-PRINCIPAL-IDP`; then the payload's `auth_typ`, then `identityProvider` |
| `tenant_id` | claim `http://schemas.microsoft.com/identity/claims/tenantid`, `tid` |
| `upn` | claim `http://schemas.xmlsoap.org/ws/2005/05/identity/claims/upn`, `upn`, then `preferred_username` (usually the UPN in Entra's v2 tokens when no `upn` claim is issued, though it may be another username; v1's `unique_name` is not read) |
| `mail` | claim `http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress`, `email`; never `preferred_username` or `X-MS-CLIENT-PRINCIPAL-NAME` |

`tenant_id`, `upn` and `mail` come from `X-MS-CLIENT-PRINCIPAL` alone, each
claim counting only when non-empty after strip. With the simple headers only,
all three are `None`. Which claims a deployment's tokens carry is a fact of
the deployment. On the institutional one (2026-10-30, Cordware's private
progress report): `emailaddress` carries the mail and `preferred_username`
the sign-in name, which differ there; `tenantid` is present; there is no
`upn` claim. So `email` and `mail` are the mail address, `upn` is the sign-in
name, and `tenant_id` is set.

A malformed `X-MS-CLIENT-PRINCIPAL` with none of the simple headers still
counts as headers present: the result is an `Identity` with every field
`None`, not the fake identity and not a 401 here. The application then
refuses it for want of an email.

`decode_client_principal(request)` returns the decoded payload object, or
`None` when the header is absent or malformed (nothing is logged).
`extract_claims(request)` returns its claims as `{"typ", "val"}` string pairs
in token order, `[]` when there are none. Both are for diagnostic pages.

## The fake identity

`principal_id`, `email` and `name` from `FAKE_AUTH_PRINCIPAL_ID`,
`FAKE_AUTH_EMAIL` and `FAKE_AUTH_NAME`; `tenant_id` from
`FAKE_AUTH_TENANT_ID` (`None` when blank); `upn` and `mail` from `FAKE_AUTH_UPN` and
`FAKE_AUTH_MAIL`, each the fake email when blank, so one setting serves the
usual case and either can be set apart to try an alias; `provider="fake"`;
`is_fake=True`.
`is_fake` is set nowhere else, so an application may key local-only
behavior off it alone. The host's guard confines fake auth to
`APP_ENV=local` (`cordware/spec/host.md` "Fake-auth guard"), so `is_fake` is
never true in a deployed environment.

### The second fake account

A local run may switch between the fake identity and other fake accounts
(the second, then any more), plain participants, from the account menu
(`cordware/spec/header_chrome.md` §4).

- **`alternates(settings=None)`** returns them in order: the account of
  `FAKE_AUTH_ALT_EMAIL` / `FAKE_AUTH_ALT_NAME`, then each `address=Name`
  of `FAKE_AUTH_MORE` (separated by `;`; a missing name is the address).
  Never the main account's address nor a super-admin's (an application
  reading super-admin by email would grant it), an entry without `@` is
  skipped, and each address (casefolded) appears once. `alternate_identity`
  is the first, or `None`. Each one's `principal_id` is
  `FAKE_AUTH_ALT_PRINCIPAL_ID` (the first only), or, when blank,
  `uuid5(NAMESPACE_URL, "mailto:<email, lowercased>")`, the ID a local
  run's directory gives each account, so picking the person there and
  switching to them bind one person. `upn` and `mail` are its email;
  `provider="fake"`, `is_fake=True`, `is_alternate=True`.
- **`switch_allowed(settings=None)`** holds only with `ALLOW_FAKE_AUTH` on,
  `APP_ENV=local` and at least one alternate. The switch is off only when
  no alternate remains: blanking `FAKE_AUTH_ALT_EMAIL` and
  `FAKE_AUTH_MORE` both.
- **`FAKE_AS_COOKIE`** (`cordware_fake_as`) names the account by address,
  casefolded; honored only while `switch_allowed` holds, ignored anywhere
  else. A legacy `alt` means the first alternate; a value naming no
  configured account reads as the main one. Easy Auth headers win over it
  as over the fake identity.
- **It is never the super-admin**: `is_super_admin` is false on every
  alternate whatever its email. An application grants it nothing it
  grants the fake user for being fake (Review Robin keys its fake roles on
  `is_fake and not is_alternate`).
- **`fake_switches(request, settings=None, lands=None)`** returns the
  account menu's items, `FakeSwitch(label, href)`, one per fake account
  other than the signed-in one (the main account included), and none
  unless `switch_allowed` holds and the viewer is fake. The label is
  *Switch to* the account's name; the href is `SWITCH_PATH` with
  `to=<address>` (or `main`) and `return_to` the current path and query.
  With `lands`, `return_to` is its first path for the main account and its
  second for any other (Apply Desk's lobbies).
- **The route** `GET /.cordware/switch-identity?to=<address>|main&return_to=…`
  sets or clears the cookie (`cordware/spec/host.md` "Identity switch").

## Host-level reads

Valid outside a request. Each takes an optional `IdentitySettings`, else reads
the host's.

| Name | Returns |
|---|---|
| `fake_auth()` | `FakeAuth(enabled, email)`: `ALLOW_FAKE_AUTH` and `FAKE_AUTH_EMAIL`. |
| `app_env()` | `APP_ENV`. |
| `is_local()` | `app_env() == "local"`. |
| `institution_name()` | `CORDWARE_INSTITUTION_NAME`, trimmed: the workspace default for the top bar's top line; empty means none (`cordware/spec/header_chrome.md` §6). |
| `super_admin_emails()` | The effective super-admin list: a tuple, normalized. |
| `super_admin_configured()` | Whether that list is non-empty. |
| `is_super_admin_email(email)` | Whether `email` is in that list. `None` or blank never is. |

`missing_header_count()` returns the requests this process has refused for want
of headers.

### Email comparison

`strip()` then `str.lower()`; deliberately not `casefold`. This is the rule
RRW's `normalize_email` states (`app/services/email_identity.py`). Cordware
cannot import an application, so it keeps its own copy, and a test beside
`normalize_email`'s own pins the two equal on that file's cases
(`tests/unit/test_email_identity_fold.py`).

### The effective super-admin list

`SUPER_ADMIN_EMAILS`, plus `FAKE_AUTH_EMAIL` while both `ALLOW_FAKE_AUTH` and
`FAKE_AUTH_SUPER_ADMIN` are on. Entries are normalized and de-duplicated in
order; a blank entry never counts, the fake email included, so a blank
`FAKE_AUTH_EMAIL` adds nothing. Local fake auth with `SUPER_ADMIN_EMAILS`
empty therefore has a non-empty list while the fold-in is on, and an
application's "no super-admin" fallback stays off.

Super-admin is a **platform role**: Cordware asserts it, every application
reads it the same way, and nothing in-app can change it.

## Settings

`IdentitySettings` (`cordware/settings.py`), read once at import into
`identity_settings`, from the `.env` in the working directory (the repository
root, the file RRW uses); a shell value overrides the file; unknown keys in
the file are ignored. It is separate from the host's `CordwareSettings` because
applications import identity and never the entry point (`cordware/spec/host.md`
"Import boundary").

| Setting | Default | Meaning |
|---|---|---|
| `APP_ENV` | `local` | The deployment's environment. Only `local` permits fake auth. |
| `CORDWARE_INSTITUTION_NAME` | empty | The hosting institution's name, the top bar's top line in every application unless an application replaces it with a narrower one (Review Robin's operator Unit, Residential's top-level Unit). Set only by the deployer. |
| `ALLOW_FAKE_AUTH` | `false` | Whether a request without Easy Auth headers is the fake identity. |
| `FAKE_AUTH_PRINCIPAL_ID` | `local-dev` | The fake identity's `principal_id`. |
| `FAKE_AUTH_EMAIL` | `operator@example.edu` | The fake identity's `email`. |
| `FAKE_AUTH_NAME` | `Local Operator` | The fake identity's `name`. |
| `FAKE_AUTH_TENANT_ID` | `local-tenant` | The fake identity's `tenant_id`. |
| `FAKE_AUTH_UPN` | empty | The fake identity's `upn`; blank is `FAKE_AUTH_EMAIL`. |
| `FAKE_AUTH_MAIL` | empty | The fake identity's `mail`; blank is `FAKE_AUTH_EMAIL`. |
| `FAKE_AUTH_ALT_PRINCIPAL_ID` | empty | The first alternate's `principal_id`; blank derives it from its email. |
| `FAKE_AUTH_ALT_EMAIL` | `divya.petrova@example.edu` | The first alternate's `email`; blank leaves only `FAKE_AUTH_MORE`'s. |
| `FAKE_AUTH_ALT_NAME` | `Divya Petrova` | The first alternate's `name`. |
| `FAKE_AUTH_MORE` | `priya.rao@example.edu=Priya Rao; ivan.petrov@example.edu=Prof Ivan Petrov` | Further alternates, `address=Name` pairs separated by `;`; blank, none. |
| `FAKE_AUTH_SUPER_ADMIN` | `true` | Whether the fake email joins the effective super-admin list while fake auth is on. |
| `SUPER_ADMIN_EMAILS` | empty | Comma-separated emails (not JSON), trimmed, empty items dropped. Set only by the deployer. Compared with `email`, so list each account's mail address, not its sign-in name where the two differ. |

Every setting can be set per run (`$env:NAME=…` or `export NAME=…`) over
`.env`. The inventory entry for each is `spec/settings_inventory.md` §8.

## Logging

Logger `cordware.identity`, `extra["event"]`; the shape of a record is
`cordware/spec/host.md` "Logging". The host's identity events
(`identity.fake_auth_refused`, `identity.fake_auth_enabled`,
`super_admin.unconfigured`) are listed there.

| Event | Level | When |
|---|---|---|
| `identity.header_malformed` | warning | **Every time** an `X-MS-CLIENT-PRINCIPAL` header is malformed (§ Easy Auth headers). The fact only, never the header's contents. |
| `identity.headers_missing` | warning | **Once per process**, on the first request refused for want of headers. |

With fake auth off every unauthenticated probe is a request without headers, so
the later ones are counted, not logged. The running count is read by
`missing_header_count()` and carried as `missing_identity_headers` on the
host's `host.stopping` line. The counter and the once-only check share a lock,
because FastAPI runs a plain-function dependency on a worker thread.

## Graph

`cordware/graph.py`: Microsoft Graph as the signed-in user, with the
delegated token Easy Auth's token store keeps for them. The host owns the
token, so it owns the one client every application uses. Built for the
Email Address Checker's directory lookups, and it also sends mail as that
user (see "Sending mail" below).

- **Which directory.** `directory_for(request, settings=None)` returns
  `FakeDirectory` on a local run with fake auth on. Otherwise it returns
  `GraphDirectory` with the token Easy Auth passes in
  `X-MS-TOKEN-AAD-ACCESS-TOKEN`; with none (the token store off, or the
  sign-in not asking for Graph) it raises `GraphError("no_token")`.
- **`find_users(address)`** sends one `GET /v1.0/users` with
  `$filter=mail eq '…' or userPrincipalName eq '…'` (an OData literal, a
  quote doubled), `$select=id,displayName,mail,userPrincipalName` and
  `$top=5`, and returns each match as a `DirectoryUser`; an empty `mail`
  is `None`. More than one match is the caller's to judge.
- **`search_users(prefix)`** is a picker's prefix search: one
  `GET /v1.0/users` with `$filter=startswith(displayName,'…') or
  startswith(surname,'…') or startswith(mail,'…') or
  startswith(userPrincipalName,'…')` (an OData literal), the same
  `$select`, and `$top=SEARCH_TOP` (10). It makes **one attempt**: no
  retry and no `Retry-After` wait, since the picker asks again at the next
  pause in typing and a wait would hold a worker. It is asked on the
  caller's own token, so it shows what that person can already see. The
  fake directory matches the same four fields by prefix, any case.
  A failure is a `GraphError` as above; its `reason` is the kind, then the
  status and Graph's `error.code` when it is a plain identifier, never
  Graph's message. `graph.request_failed` carries it.
- **Redirects are not followed**, so the bearer token is never re-sent to
  another host; a `3xx` is answered as `bad_response`.
- **A failure is never an empty answer.** It is a `GraphError` whose
  `kind` is `no_token`, `unauthorized` (`401`), `forbidden` (`403`),
  `throttled` (`429`), `server` (`5xx`), `network` or `bad_response` (any
  other non-`2xx`, or a body that is not a `value` list of objects with an
  `id`). A `429` waits its `Retry-After`, up to 30 s (a longer one is
  raised at once), and a `5xx` or network failure waits 1 s then 2 s: at
  most two retries, then the error. `401` and `403` are raised at once.
  Each request times out at 10 s.
- **The fake directory** is a fixed set of invented `example.edu`
  accounts, one per case a caller must handle: a UPN that is not the
  mail, an account with no mail, and an address that is one account's
  mail and another's UPN. Three addresses fail on purpose
  (`throttled@`, `outage@`, `denied@`, each `@example.edu`), at once, with
  no retry. It is never real data.
- **No dependency.** Requests go through the standard library;
  `GraphDirectory` takes the transport as a parameter, so the tests never
  touch the network; one test drives the real transport against a
  loopback server, to prove it does not follow a redirect.
- **Sending mail.** The host's send primitive sits beside the directory
  lookup, for the same reason. An application builds the message, keeps
  its own outbox and stamps, and hands the host a flat `MailMessage`
  (`to`, `subject`, `body`, `cc`, `bcc`, `reply_to`, `save_to_sent_items`;
  plain text). No token crosses applications.
  - **Which mailer.** `mailer_for(request, settings=None)` resolves as
    `directory_for` does: `FakeMailer` on a local run with fake auth on,
    else `GraphMailer` with the token Easy Auth passes, and with none
    `GraphError("no_token")`. `FakeMailer` sends nothing: it keeps each
    message on its own `sent` and logs a recipient count only
    (`graph.fake_send`), never an address.
  - **`send_mail(message)`** sends `POST /v1.0/me/sendMail` as the signed-in
    user, with `saveToSentItems` as given (Graph's own default is true; the
    message's default is false). Returning is Graph's `202 Accepted`: queued
    for delivery, not delivered. The sender is the user's own mailbox; the
    host sets no From.
  - **No retry on a `5xx` or a network failure**, unlike a lookup: Graph
    may have accepted the message, and a retry could send it twice.
    The caller records the failure and a person decides. A `429` waits its
    `Retry-After` once (up to 30 s, else raised at once), because Graph
    refused before accepting anything; `mailer_for`'s mailer, which sends
    on a request, waits at most 5 s (`REQUEST_MAX_WAIT`), so one click
    cannot hold the page for a minute (findings N4). `401`, `403` and any other non-`2xx`
    raise at once. The error kinds are those above.
  - Each send times out at 20 s.
- **Looking addresses up.** `look_up_all(directory, keys, *, budget,
  workers=4)` looks each distinct key up once, `workers` at a time, within
  `budget` seconds, and `classify` turns what the directory returned into
  an `Outcome`: `OK`, `USE_PRIMARY`, `FOUND_NO_PRIMARY`, `NOT_FOUND`,
  `AMBIGUOUS` or `ERROR`. A lookup unfinished at the budget is `ERROR`
  (`timeout`), and a refused sign-in stops every lookup not yet started.
  Built for the Email Address Checker (`utilityapps/spec/email_check.md`
  "Classification"), and shared with RRW's roster upload, which binds a
  row only to a `RESOLVED` outcome (`OK`, `USE_PRIMARY`,
  `FOUND_NO_PRIMARY`).
- **Logging.** Logger `cordware.graph`: `graph.request_failed`, a
  warning carrying `kind`, `status` and Graph's `error.code` only,
  never the address, the query, Graph's message or the token.
- **Renewing the token.** Easy Auth's Graph token lasts about an hour.
  `/.auth/refresh` renews it from the refresh token Easy Auth also keeps
  (the sign-in asks for `offline_access`), even after the access token has
  expired; only the browser can call it, since it needs the Easy Auth
  cookie. RRW's and Utilities' base templates carry the same
  `<script data-graph-renewal>`:
  - **On each page:** it calls `/.auth/refresh` in the background once
    45 minutes have passed since the last attempt (`localStorage` key
    `cordware.graphRenewedAt`), so the next request carries a fresh token.
  - **`window.cordwareRenewGraph()`:** renews now and resolves `true` on
    success. The directory pickers call it when a search answers
    `no_token` or `unauthorized`, then search once more; only a failed
    renewal tells the operator to sign out and in. The Email Address
    Checker's result page calls it when a lookup was `unauthorized`.
  - On a local run `/.auth/refresh` does not exist; the attempt fails
    quietly and is stamped, so it is not repeated on every page. A
    redirect (an ended Easy Auth session) is not followed: the attempt
    reports failure.
  - **A server-side lookup with no page load in between**, such as a
    roster upload posted from a page opened over an hour ago, can still
    come back `unauthorized`. RRW's upload then saves nothing, holds the
    file and offers *Renew sign-in and upload*, which calls
    `cordwareRenewGraph()` and submits again (segment 20G;
    `spec/setup_pages.md` "The Upload card's renew ask" in RRW).

Proved from application code on 2026-10-31, at Cordware's first
release (its private records): the Email Address Checker's lookups go
through the Web App's own egress and classify staff and student accounts
alike. `/.auth/refresh` was proved by hand on 2026-11-01 (`200`, and
`/.auth/me`'s `expires_on` moved later). Not yet exercised: an address
that is only a secondary alias.

## Sending as the notifications mailbox

`cordware/app_mail.py` (Utilities segment U5): mail sent with **nobody
signed in**, as the one mailbox the host's app registration may send as,
under IT's application `Mail.Send` grant, limited to that mailbox. The host owns the token, as it owns the delegated one: an
application hands over an `AppMessage` (`to`, one to ten addresses in
*To*, a plain `name@domain.tld` each (`looks_like_address`); `subject`;
`body`, plain text; a message with none or more than ten raises `ValueError`;
optionally `cc`, `bcc` and a `reply_to`, sent as Graph's `ccRecipients`,
`bccRecipients` and `replyTo` only when given, as `graph.MailMessage`'s are:
segment 14G Item 2, so a scheduled invitation replies to its operator)
and gets back an `AppReceipt` or an
`AppMailError`, never the token.

- **Which sender.** `app_mailer(settings=None, mail_settings=None, environ=None)` returns
  `FakeAppMailer` on a local run with fake auth on, else `AppMailer`. With
  a setting missing, it raises `AppMailError("not_configured")` whose
  `missing` names the setting. `FakeAppMailer` sends nothing; it keeps each
  message on `sent`, refuses the scope check with `403 ErrorAccessDenied`
  (as the real grant should), and reports fixed claims.
- **The token** is an app-only client-credentials token for
  `https://graph.microsoft.com/.default`, from
  `login.microsoftonline.com/<tenant>/oauth2/v2.0/token`, by one of two
  credentials:
  - `GRAPH_APP_CLIENT_SECRET`, whenever it is set (a Key Vault reference
    on the App Service);
  - otherwise the registration's federated identity credential: the Web
    App's managed-identity endpoint (`IDENTITY_ENDPOINT`,
    `IDENTITY_HEADER`) gives the user-assigned identity
    `GRAPH_APP_MI_CLIENT_ID` a token for `api://AzureADTokenExchange`, sent
    as the `client_assertion`.

  It is cached in memory, one per configuration, until five minutes
  before it expires. `token_info()` reports its claims (`appid`, `tid`,
  `roles`), which credential gave it and whether it came from the cache,
  never the token. A grant made in Entra puts `Mail.Send` in `roles`; one
  IT limits in Exchange (RBAC for Applications) puts none, and Exchange
  decides at the send. Cordware's is the second (2026-12-04: no role, yet
  a send arrived).
- **`send_mail(message)`** sends `POST /v1.0/users/<NOTIFICATIONS_MAILBOX>/sendMail`,
  not saved to Sent Items, with a fresh `client-request-id`. Returning is
  Graph's `202 Accepted`, with Graph's `request-id`. An application cannot
  name another sender.
- **`try_as(mailbox, message)`** makes the same call as another mailbox.
  It exists only for Utilities' scope check, which expects a `403`.
- **Never retried**, a `429` included: a `5xx` or a network failure may
  come after Graph accepted the message. An `AppMailError` has a `kind`
  (`not_configured`, `unauthorized`, `forbidden`, `throttled`, `server`,
  `network`, `bad_response`), the `step` where it failed (`config`,
  `identity`, `token`, `send`), the status, the service's own error
  identifier (`error.code` from Graph, `error` from the token endpoint;
  kept only if it looks like an identifier, never a message) and the server's request ID. A token request times out
  at 10 s, a send at 20 s.
- **Tracing.** Every call takes an optional `trace` callback, handed one
  `Step` per request made or cached token used: `event`
  (`token.identity`, `token.exchange`, `token.cached`, `mail.send`,
  `mail.try_as`), `outcome`, status, error identifier, the server's and
  the client's request IDs, duration, the credential, and the addressee
  count; `credential` is `secret` or `managed_identity` (`fake` under
  `FakeAppMailer`). A `Step` never carries a token, a secret, a body or an address.
  The host keeps none; Utilities writes them to its diagnostics log.
- **Logging.** Logger `cordware.app_mail`: `app_mail.failed`, a warning
  with the kind, step, status, error identifier and request ID only;
  `app_mail.fake_send`, a recipient count.
- **Settings** (`AppMailSettings`, `cordware/settings.py`, read like
  `IdentitySettings`; all blank by default): `GRAPH_APP_TENANT_ID`,
  `GRAPH_APP_CLIENT_ID`, `NOTIFICATIONS_MAILBOX`, and
  `GRAPH_APP_CLIENT_SECRET` or `GRAPH_APP_MI_CLIENT_ID`.

On Azure the scope check passed on 2026-12-06: a send as another
mailbox is refused with `403 ErrorAccessDenied` (Cordware's IT record,
request 7; `utilityapps/spec/utilities.md`, "Mail proof of concept").

**Callers.** Utilities' mail proof of concept, and Review Robin's clock
(segment 14G Item 2): its `email_send.AppMailTransport` sends the rows the
scheduled passes queued, the operator as Reply-To.

## Tests

`cordware/tests/test_graph.py` covers the Graph helper: the query, each
failure and its retries, the log line, the fake directory and
`directory_for`. `cordware/tests/test_graph_mail.py` covers the send
primitive: the payload, each failure and its (non-)retries, `FakeMailer`
and `mailer_for`. `cordware/tests/test_app_mail.py` covers the app-only mailer: each credential's requests, the cache, each missing setting, each failure, what a step may carry, and `app_mailer`. `cordware/tests/test_graph_renewal.py` holds RRW's and
Utilities' renewal scripts equal; the browser tests
`tests/browser/test_invite_directory_picker.py` and
`tests/browser/test_roster_directory_picker.py` cover renew-and-retry in
both pickers and the 45-minute throttle. `cordware/tests/test_identity.py` covers the parser, the fake identity, every
switch set per run, the dependency's signature, the guard, the log events and
the super-admin reads. RRW's suite keeps exercising the re-export
(`tests/integration/test_setup_template_download.py` passes settings to
`resolve_current_user`; `tests/unit/test_roles_super_admin.py` covers the
super-admin reads through `app/auth/roles.py`).
