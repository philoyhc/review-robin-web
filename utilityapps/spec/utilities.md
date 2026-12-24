# Cordware Utilities

The Email Address Checker's contract is `utilityapps/spec/email_check.md`; the Calibrator's is `utilityapps/spec/calibrator.md`.

The contract of the Utilities application as the Cordware host sees it.
The host's side is `cordware/spec/host.md`; this file states only what
Utilities adds. The design it follows is
`utilityapps/docs/email_address_checker_functional_spec_v0.1.md` §1 and §9,
a frozen baseline, superseded by `utilityapps/spec/email_check.md` where
the two differ.

## One application, one mount

| | Utilities |
|---|---|
| Registry name | `utilities` |
| Mount path | `/utilities` |
| Factory | `utilityapps.main:create_app` |
| Logger prefix | `utilityapps` |
| Landing-page title | `Cordware Utilities` (author, 2026-11-13: as its pages' own title) |
| Health | `GET /utilities/health`, route name `utilities_health` |

- The registry lists it third, after Review Robin and Apply Desk and
  before Residential's two (author, 2026-12-07), and the landing page
  lists it so whatever `CORDWARE_APPS` mounts.
- The factory is a zero-argument callable returning a new `FastAPI`
  application with no schema pages. It reads no setting and opens no
  database.
- **Utilities' database** (segment U4): `utilityapps`, its own, at
  `UTILITYAPPS_DATABASE_URL` (locally a SQLite file, `utilityapps.db`).
  `utilityapps/db.py` makes the engine and sessions on first use, so the
  factory and `/health` never open it. A tool that keeps nothing still
  reads `utility_grants` at its gate (`utilityapps/access.py`), unless the
  viewer is the super-admin.
  - **Models** are declared on Utilities' own `Base`
    (`utilityapps/models.py`); no RRW, Residential or Apply Desk model is
    shared. Tables: `photo_poc_photos` (`PhotoPocPhoto`), `mail_poc_sends`
    (`MailPocSend`) and `diagnostic_events` (`DiagnosticEvent`), the last
    shared by every tool's diagnostics log through its `source` column;
    `utility_users` (`UtilityUser`) and `utility_grants` (`UtilityGrant`),
    the Admin page's people and their tools (segment U8). `utility_users`
    is unique on `public_id` and on `object_id` (lower-cased); a grant is
    unique on `(user_id, tool_key)`. `photo_poc_photos.uploaded_by_oid`
    (nullable) holds the uploader's object ID.
  - **Migrations** are Utilities' own history, `utilityapps/alembic/`,
    run with `alembic -c utilityapps/alembic.ini`. Its version table is
    `utilityapps_alembic_version`, so it is never mistaken for RRW's, and
    its autogenerate compares only Utilities' own tables. `u4a1photopoc01`
    creates `photo_poc_photos`; `u5a1mailpoc01` creates `mail_poc_sends`
    and `diagnostic_events`; `u8a1grants01` creates `utility_users` and
    `utility_grants`; `u8a2photooid01` adds `uploaded_by_oid`.
- Each tool is a feature module inside this one application. A tool with
  a materially different trust boundary becomes its own mount instead.

## Health

`/utilities/health` answers `{"status": "ok"}` with no identity, no
setting and no Graph call, so Easy Auth can exclude it from sign-in, as it
does the other applications' probes. Cordware's deployment excluded it on
2026-10-30, ahead of the first release.

## Pages

| Page | Path | Reached by |
|---|---|---|
| Index | `/` (the bare mount) | Resolves the viewer, `401` with none. The platform super-admin sees every tool as a card from `utilityapps/tools.py`, in its order, four across. A listed user (see Access) sees the cards of the tools granted to them, never naming the others, or "No tools have been given to you yet." when they hold none. Anyone not listed gets `403`. Each tool gates its own routes. |
| Admin | `/admin`, with the routes under it | The platform super-admin only (see Admin page) |
| About | `/about` | The account menu's *About*, last of its entries (`cordware/spec/header_chrome.md` §4). Any signed-in viewer, `401` with none (not gated by access). See About page |
| Email Address Checker | `/email-check/` and the steps it posts to | The super-admin and users granted it (`utilityapps/spec/email_check.md` "Access") |
| Calibrator | `/calibrator/` and the routes it posts to | The super-admin and users granted it (`utilityapps/spec/calibrator.md` "Access"). A card of kind "Tool" on the index, like the Email Address Checker's |
| Telegram egress probe | `/diagnostics/telegram-egress`, and `…/run` it posts to | The super-admin and users granted it. An operator diagnostic |
| Interop proof of concept | `/interop-poc/` | The platform super-admin only, never grantable. A working model for the next application that hands work to Review Robin |
| Photo proof of concept | `/photo-poc/` | The super-admin and users granted it. A model for participant photos without Blob storage (segment U4, `utilityapps/guide/archive/segment_U4_photo_poc.md`) |
| Mail proof of concept | `/mail-poc/` | The platform super-admin only, never grantable. A model for sending as Cordware's notifications mailbox at set times with nobody signed in (segment U5, `utilityapps/guide/archive/segment_U5_scheduled_mail_poc.md`) |

A card links to its tool's first page.

- **Every page carries the shared bar** of `cordware/spec/header_chrome.md`
  (`utilityapps/templates/utilities/base.html`), whose switcher and account
  menu give All applications and Sign out.
- **Layout.** `main` starts at the bar's top and left margins in a 40 rem
  column; `main.wide` (the index, the Admin page and the Calibrator) takes
  up to 1,320 px.
- **Theme.** A Light/Dark toggle in the bar, on Review Robin's `rrw-theme`
  key so one choice holds across applications; tokens sit under
  `data-theme`.
- **Accent.** Amber is the favicon's, the bar's and the index's Open
  buttons only; nothing in a tool's page. Status uses `--warn`, never the
  accent.

## Access

Segment U8 (`utilityapps/guide/archive/segment_U8_admin_and_grants.md`).

- **The gate** is `require_tool("<key>")` (`utilityapps/access.py`) on each
  grantable tool's router, `key` being the tool's stable key in
  `utilityapps/tools.py`; a test holds the gated routers and the registry
  together. `require_super_admin` gates the Admin page and the tools that
  are never grantable (`grantable=False`: the Interop and Mail proofs of
  concept). Nobody signed in gets `401`; anyone signed in and not allowed
  gets a bare `403` page ("Not available"), with no invitation to ask.
- **The super-admin** passes every gate with no database read, so a
  database fault cannot lock them out.
- **A listed user** is a row of `utility_users` and passes a tool's gate
  when a `utility_grants` row names its key. A grant for a key no longer
  grantable is ignored. A deleted user is refused on their next request.
- **Binding is by Entra object ID** (`Identity.principal_id`, compared
  lower-cased), never by an address (`cordware/spec/identity.md` "Matching
  a person"). The name and address kept on a row are display snapshots.

## About page

`/about` (`utilityapps/routes_about.py`): one line on what Utilities is and
its version, `UTILITIES_VERSION` (else `APP_VERSION`, else `dev`;
`spec/settings_inventory.md`). It goes back to `return_to` when that is a
path within the mount (`own_path` in `utilityapps/web.py`: one starting `/`
but not `//` or `/.auth/`, with no backslash, control character, trailing space or dot
segment), else to All tools. The menu records the page it was opened from as `return_to`;
on a page a form posted, that is the tool's own page above it (the path's
parent), which a GET reaches.

## Admin page

`/admin`, the platform super-admin only (`require_super_admin`), reached
from the account menu's *Admin* entry (`cordware/spec/header_chrome.md`
§4). Every response is `no-store`.

- **Add user**: a box that searches the directory after two characters
  (`GET /admin/people?q=…`, as the signed-in super-admin; a failure is a
  `502` whose message says whether the directory access expired) and takes
  typed or pasted addresses, up to 50 people at once. Someone picked from
  the search shows as a pill; a typed address is a plain entry until *Add
  user* finds it. *Add user* posts
  `POST /admin/users` (JSON `{"people": [{"address", "id"}]}`).
- **The server resolves every address** exactly against the directory
  (`find_users`), all lookups before any write, so a directory failure adds
  nobody. A pick's object ID is used only if the lookup returns it; the
  object ID the directory gives is what is stored. Someone already listed
  keeps their row (their snapshots refresh); a new row starts with no tools.
  A name is kept to 200 characters.
- **Refused, with the reason beside the address** and the rest still added:
  an address the directory does not know (the list holds only real
  accounts), one that more than one account has and the page did not pick,
  and a super-admin, who holds every tool and is never listed (they are
  also hidden from the Users table).
- **Users**: Name (with the address), one checkbox per grantable tool, and
  *Delete*. A checkbox saves at once: `POST` ticks and `DELETE` clears
  `/admin/users/{public_id}/grants/{tool_key}`; a failure restores the box.
  *Delete* asks in the row, then `DELETE /admin/users/{public_id}`, which
  removes the user and their grants. Every write is idempotent.
- **Every write carries the header `X-Utilities-Admin: 1`**, which only the
  page's script sends (as the photo and mail proofs of concept's); without
  it, `403`. An unknown tool key is `400`, an unlisted user on a grant `404`.
- **The Users rows** come back from `POST /admin/users` as `rows_html`,
  rendered and escaped by the server (`admin/_rows.html`); the page
  inserts that, and directory text elsewhere reaches the page by
  `textContent` only.
- **The change log**: structured events on `utilityapps.grants`,
  `utilities.user_added`, `utilities.grant_added`,
  `utilities.grant_removed` and `utilities.user_deleted`, carrying the
  acting super-admin's and the subject's object IDs and, for a grant, the
  tool key; never an address. A change that changes nothing logs nothing.
  The Users table is the current record of who holds what; there is no audit
  table.

## Telegram egress probe

A temporary diagnostic (`utilityapps/docs/cordware_telegram_egress_probe_handover_v0.1.md`):
can this App Service reach `api.telegram.org:443`? Removed when Telegram
Test replaces it.

- **`GET`** explains and offers **Run probe**; it sends nothing.
- **`POST …/run`** sends one `GET` to Telegram's `getMe` with a fixed,
  invalid token: no retry, redirects not followed, certificates and host
  names verified, each socket operation held to 3 s, the whole attempt
  (DNS included) to 7 s, at most 4 KiB read. Nothing in the request comes
  from the caller.
- **The pass** is Telegram's own error envelope (`ok` false, `error_code`
  equal to the HTTP status), whatever the status: `TELEGRAM_REACHABLE`.
  Any other answer, a proxy refusing the tunnel included, is
  `HTTP_INTERMEDIARY_OR_UNEXPECTED`; a failure is
  `DNS_FAILURE`, `CONNECT_TIMEOUT`, `READ_TIMEOUT`, `TLS_FAILURE`,
  `NETWORK_ERROR` or `OTHER_ERROR`, shown without its detail.
- **Shown:** the outcome, HTTP status, whether the envelope matched (with
  Telegram's description, cut to 80 printable characters), elapsed ms, the
  time in UTC and SGT, a correlation ID and one line of guidance.
- **Logged:** outcome, status, elapsed ms, on a failure the exception's
  class (and the class urllib wrapped in it) with its errno, never its
  message, and correlation ID. Nothing is kept.
- **Spacing:** one run at a time, at least 30 s apart across the process;
  sooner is a `429` page. Every response is `no-store`.
- **Cross-site posts:** the host's `SameSite=Lax` sign-in cookie, as every
  Cordware form (`docs/security_posture.md`, "CSRF posture"), so no token:
  that is a platform property no in-app test can show. No Easy Auth
  exclusion: the probe is behind sign-in like every other page.
- **No feature flag:** the probe reads no setting, and its grant
  (`require_tool("telegram_egress")`) is the access control.

## Interop proof of concept

Segment 23A (`guide/archive/segment_23A_interop_poc.md`): one click
creates a populated Review Robin draft session and opens its Session
Home in a new tab. Review Robin's side is `spec/handoffs.md`. It is the
example code for interoperability, kept once Apply Desk's handoff exists
(author, 2026-11-11): `docs/interoperability_example.md` says what a
sender takes from it.

- **The mock** (`utilityapps/interop_poc/mock.py`): *Mock Scholarship
  2027*, three synthetic `example.edu` reviewers plus the signed-in
  super-admin, and six applications whose IDs are the reviewees' opaque
  `RevieweeEmail` keys, each with a placeholder `ProfileLink`
  (`applydesk.invalid`), with no roster tags; a Relationships file
  pairing every reviewer with every application, each pair's
  `PairContextTag1` the reviewer's panel under the friendly label
  *Apply-Desk-Link*, so the fixed rule assigns them
  all (segment 23F); and a Settings CSV filling every part a linked
  application owns (author, 2026-11-16): the description, help contact,
  the display timezone `Asia/Singapore` (a zone unlike the host's, for
  testing), Start, End and the tag every Apply Desk session carries,
  `applydesk` (author, 2026-11-16), and the gate's instrument, *Gate 1:
  Panel review* with the gate's description, a 1-5 score keyed `score`
  and a comment keyed `comment`, each with help text, the score required and the comment not (the application decides); no release date.
  Its re-send changes the description, End, the gate's name and the
  help text, and keeps the tags. Shown on the page as the CSVs it sends. Its `source_app`,
  `utilities`, has a linked profile in Review Robin (`spec/handoffs.md`
  §5), so each draft it creates is linked, as Apply Desk's will be, and
  its status card says so.
- **The bundle** sits in the page as JSON; the script adds a fresh
  `transfer_id` and a `POC-<YYMMDD-HHMMSS>` code per transfer.
- **Create in Review Robin** opens the holding tab during the click,
  posts with `redirect: "manual"` (a non-operator's `303` reads as
  `not_authorized`), then moves the tab to the receipt's Session Home, or
  shows the link when the tab was blocked.
- **A refusal** closes the tab and names the error, with the slot,
  reason and issue lines of an `invalid_setup`, and the draft's link on
  a `transfer_incomplete`; the next click is a new transfer. **A `5xx`,
  no answer, an answer it cannot read, or `transfer_in_progress`** keeps the transfer, so trying
  again finds a session already made.
- Text is inserted with `textContent` only; every response is `no-store`.
- **Sent to Review Robin**: the sessions this browser
  created, kept in `localStorage` (not in Utilities' database; clearing it
  forgets the list, not the sessions; open tabs keep it in step). **Clear
  list** (Destructive), shown while the list has a session, asks, then
  empties it, with any pending re-send and the open detail panel, in every
  open tab (author, 2026-11-16); the sessions stay in Review Robin, out of
  this page's reach.
  Each offers:
  - **Refresh status**: reads Review Robin's status (`spec/handoffs.md`
    §10, version 3) and shows each section as Review Robin
    reports it, its keys as sent (only the state carries its display
    label): the state, the status row (four rosters, instruments set
    up, assignments, invitations, responses), the Workflow card's reading
    and actions, the Validate issues, the instruments, progress (marked
    *provisional*, with its reason, while an instrument is not set up),
    the schedule, and Monitoring's reviewer and reviewee tables, folded.
    Another version, or a failed read, shows *Unavailable, last checked …*
    and why, never old counts or zero.
  - **Fetch results**: reads `results.csv`, then `completion.csv`, shows
    the answers in a table and offers both downloads. A refused
    `results.csv` fetches no `completion.csv`.
  - **Re-send** (segment 23F rung 4): posts the update bundle
    (`mock.resend_bundle`, operation `reviewrobin.update_draft_session`)
    to `/operator/handoffs/{transfer_id}/update`, named by the session's
    creating transfer. It drops one reviewer and one application and
    re-sends the relationships of those left and the owned settings,
    changed as an update would change them: the description, a later End,
    the gate renamed and its help text fuller, the tag kept
    (`mock.resend_settings_csv`; what a re-send may carry,
    `spec/linked_sessions.md`). A refusal names the error, with
    the slot, reason and detail lines; a `5xx` or no answer keeps the
    re-send's transfer, so trying again applies it once.

Templates write app paths through `url()` in `utilityapps/web.py`, which
adds the mount's prefix; `host_url()` marks a path that is the host's.

## Photo proof of concept

Segment U4 (`utilityapps/guide/archive/segment_U4_photo_poc.md`): a photo
uploaded, framed in a fixed window, cropped, resized and kept in
Utilities' own database, with no Blob storage.

- **The page** (`/photo-poc/`): a drop box (JPEG, PNG or WebP, 5 MB at
  most, checked in the browser first), the 4:5 window with its zoom bar
  (1 to 4) upright on its right and its rotate bar (−180° to 180°) below
  it, which snaps to −90°, 0° and 90° within 4° when dragged (not when
  stepped with the arrow keys, nor under a two-finger twist), and
  **Save**, then **Saved photos**, newest first, each with its uploader,
  time and size and a **Delete** (Destructive, after a confirmation: a
  deleted photo cannot be brought back). The controls stay disabled until
  a photo is chosen. The
  photo always covers the window, at any zoom and turn. It is dragged
  with one finger, a pointer or the arrow keys; on a touch screen two
  fingers pinch to zoom and twist to rotate, about the point between them;
  a trackpad's pinch zooms.
- **Saving** (`POST /photo-poc/photos`): the original file and the window
  over it in the oriented photo's pixels: `cx` and `cy` (its center),
  `width` (its height follows from 4:5) and `angle` (the photo's turn on
  screen, degrees clockwise), plain decimals (a malformed one is a
  `400`). The server decodes, applies the EXIF orientation, refuses a
  photo of more than 40 megapixels from its header before reading any
  pixel, checks every corner of the window lies over the photo (to within
  a pixel), cuts out and turns what the window shows (never turning the
  whole photo), converts any color profile to sRGB, puts transparency on
  white and keeps only a 480 × 600 JPEG at quality 85 with no metadata
  (`utilityapps/photo_poc/service.py`). The row holds a public ID (RRW's
  alphabet), the uploader's email (or name), the time, the bytes, their
  SHA-256, width and height; the upload itself is never kept. Success is
  a `201` with the new tile. A refusal is a
  `400` (`413` over 5 MB, `411` with no size given) whose message the
  page shows; nothing is kept. A phone JPEG that Pillow reads as `MPO`
  (a second picture in it) is a JPEG here: its first picture is kept.
  Saving runs off the event loop.
- **Reading back** (`GET /photo-poc/photos/<id>.jpg`): `Cache-Control:
  private, no-store` and an `ETag` (the bytes' SHA-256); a malformed or
  unknown ID is a `404`.
- **Deleting** (`DELETE /photo-poc/photos/<id>`): `204`, or `404` when it
  is gone.
- **The writes carry the header `X-Photo-Poc: 1`**, which only the page's
  own script sends: a cross-site form cannot set it, and a cross-site
  script would need a preflight the host never answers. Without it, `403`.
- **Every route**, the image included, is gated by the tool's grant
  (Access): `403` for anyone without it, `401` for nobody signed in.
- **Per owner.** A photo is saved with its uploader's object ID
  (`uploaded_by_oid`); a granted user lists, reads and deletes only their
  own, and another's is a `404`. The super-admin sees and deletes every
  photo. A photo saved with no object ID belongs to no granted user.
- **Retention.** A proof of concept on the author's own test photos:
  each can be deleted. Real participant photos need a retention rule
  first (PDPA).

## Mail proof of concept

Segment U5 (`utilityapps/guide/archive/segment_U5_scheduled_mail_poc.md`): mail
sent as the notifications mailbox at set times with nobody signed in,
through the host's app-only mailer (`cordware/spec/identity.md`, "Sending
as the notifications mailbox").

- **The page** (`/mail-poc/`): five cards, *Token check*, *Compose*,
  *Scheduled sends*, *Scope check* and *Diagnostics log*. With the clock
  off, the page says so.
- **Access.** Every route is the platform super-admin's alone (anyone
  else `403`, nobody signed in `401`), every response `no-store`. Every
  write (`POST`) carries the header `X-Mail-Poc: 1`, which only the page's
  script sends; without it, `403`.
- **Token check** (`POST /mail-poc/token-check`, with the page's header):
  the host's `token_info()`, shown as the credential (client secret,
  managed identity, or fake locally), app ID, tenant, roles and expiry,
  and whether the roles hold `Mail.Send`. Never the token. A failure names
  where it failed (settings, the managed identity, the token endpoint) and
  the missing setting or the endpoint's error and request ID. Logged as
  `check.token`, ok once a token comes back, with `no_mail_send_role` when
  the roles lack `Mail.Send`: a grant IT limits in Exchange (RBAC for
  Applications) puts no role in the token, and on Cordware that is how it
  was granted (2026-12-04: no role, yet a send arrived), so the page says a
  send decides rather than that the grant is missing.
- **Scope check** (`POST /mail-poc/scope-check`): first a control
  `send_mail` as the notifications mailbox to the signed-in super-admin
  (their `mail`, else `email`), then one `try_as` as their own mailbox, to
  themselves. Without the grant every send is refused, so a refusal proves
  the scope only when the control goes at the same check: neither the
  token's roles (a grant limited in Exchange puts none there) nor an
  earlier send (the grant may since be revoked) shows the grant now. A
  control Graph refuses is *no grant* (`control_failed`), run no further,
  with its failure shown; one that fails before Graph (settings, the
  managed identity, the token endpoint) is `error`. Graph's own `403
  ErrorAccessDenied` on the send is the pass, *Refused, as it should be*;
  a 403 from the managed identity or the token endpoint is not (`error`);
  a `202` is the
  failure (`not_scoped`), *Sent: the permission is not limited*, and they receive that
  one message; any other failure is inconclusive. Never scheduled, never
  for any other mailbox; signed in as the notifications mailbox itself, it
  sends nothing and says so (`same_mailbox`); a sign-in with neither `mail`
  nor `email` is a `422`. Logged as `check.scope`.
- **Compose.** Addressees as pills, up to 10, deduplicated ignoring
  case, all in *To*. Typing two characters or more searches the directory
  after a pause (`GET /mail-poc/people?q=…`, the host's `search_users` as
  the signed-in super-admin, the fake directory under fake auth): each
  match's name and mail address, or its sign-in name when it has none; a
  search under two characters returns nothing, and a failed one is a `502`
  that says whether the sign-in's directory access expired.
  Arrow keys and Enter, or a click, pick one, which shows as *Name
  <address>*. An expired sign-in renews once (`cordwareRenewGraph`) and
  searches again. A typed address becomes a pill on Enter or a comma, a
  pasted list one each; one that is not a plain address stays in the box
  and the page says why, and *Schedule* or *Send now* queues nothing
  while it is there. A subject (200 characters at most), a
  message (plain text, 10,000 at most), and five send times in Singapore
  time, the first defaulting to five minutes ahead; a blank one is
  ignored. *Schedule* (`POST /mail-poc/sends`, JSON, with the page's
  `X-Mail-Poc` header) queues one row per filled time, sharing a batch ID,
  all or nothing: it refuses with no time, a past time, one more than
  seven days ahead, or two in the same minute. *Send now* (`"now": true`)
  queues one row due at once. A refused compose is a `422` with its reason;
  a body that is not the expected JSON is a `400`, one over 64 KiB a `413`.
  Nothing is sent from the request.
- **Scheduled sends.** Every row, newest first (100 at most): send time,
  subject, addressees, and *Waiting*, *Sending*, *Sent* or *Failed*, with a
  failure's reason and Graph's request ID. A row left *Sending* over five
  minutes (a restart mid-send) shows *Interrupted*.
- **The clock** (`mail_poc/clock.py`), started by Utilities' lifespan when
  `UTILITYAPPS_MAIL_CLOCK_SECONDS` is set (off unless set). Each pass, in a
  worker thread, prunes the diagnostics log and takes up to 20 due rows,
  claiming each just before sending it (`pending` → `sending`, a
  conditional update, so a row is sent once however many workers run the
  clock), with the host's app-only mailer and nobody's token. A row ends
  `sent` or `failed`, whatever the send raised, and is never retried; an unconfigured mailer fails every claimed row with
  the setting it lacks. A pass that raises is logged and the loop carries
  on.
- **The diagnostics log** (`diaglog.py`, table `diagnostic_events`, a
  `source` per tool): one row per step, each written and committed on its
  own: `send.queued`, each `cordware.app_mail` step (`token.identity`,
  `token.exchange`, `token.cached`, `mail.send`, and `mail.try_as` for the scope check),
  `check.token`, `check.scope`, `mail.send` failed with `not_configured`
  or an unexpected error's class name when no `Step` was reached, and `clock.pass` for a pass that claimed a row (an idle
  pass writes nothing), its counts in the error-identifier column. A row holds the outcome, status, error identifier, the server's
  and the client's request IDs, the duration, the credential, the
  addressee count and a reference (a send's ID, a batch's ID, or
  `token-check` or `scope-check`): never a
  token, a secret, a message body or an address; each value is cut to its
  column's length. A row that cannot be written is logged and skipped: the
  log never stops the work it records. Rows are kept 30 days: each
  write, and each clock pass, deletes the older ones, and a write whose
  delete fails is kept and the failure logged. The card
  shows the newest 200, filtered by event (`?event=`, an unknown one
  showing all), times in Singapore time; `GET /mail-poc/diagnostics.csv`
  downloads every kept row, oldest first, times in UTC.

## Import boundaries

Enforced by `cordware/tests/test_import_boundary.py`:

- `utilityapps` imports none of `app` (Review Robin), `residentialapps`
  and `applydesk`, and none of them imports it. It may import `cordware`, never
  `cordware.main`, except in `utilityapps/tests/`, which builds the host.
- `cordware` imports it only through the registry's factory string.
