# Segment U5 — Utilities: scheduled mail proof of concept

**Opened:** 2026-12-04 · **Closed:** 2026-12-04 · **Theme:** send mail as `cordware-notifications@nus.edu.sg` at a set time with nobody signed in, using IT's application `Mail.Send` grant, and prove the grant reaches that mailbox only · **Related:** `cordware/spec/identity.md` ("Graph"), `utilityapps/spec/utilities.md`, `utilityapps/guide/archive/segment_U4_photo_poc.md` (the last Utilities proof of concept), `app/services/scheduled_events/_clock.py` (RRW's in-app clock); in Cordware, `docs/it_ask.md` request 7 and the progress runner's §7

## Opportunity

Every message Cordware sends today goes through `cordware/graph.py`'s `GraphMailer`. It sends `POST /me/sendMail` with the signed-in user's delegated token, so no mail can go out unless someone is signed in. RRW's scheduled invites and reminders stay off (`RRW_SCHEDULED_SEND`) for that reason. IT's alternative, application permissions, was granted on 4 December 2026: application `Mail.Send` on the Easy Auth app registration (client ID `281691c5-702b-48fa-942c-3074cf3968e2`), "scoped to" `cordware-notifications@nus.edu.sg`. That leaves three things unproved, all recorded as owed in Cordware's progress runner §7:

1. The Web App can get an app-only token for that registration. The registration's only credential is a federated identity credential (FIC) trusting the user-assigned managed identity (UAMI) `id-cordware-prd-easyauth-01`. It has no secret.
2. A message sent as the mailbox with nobody signed in is delivered.
3. The same call for any other mailbox is refused.

## Decision

**The host gains an app-only mailer, and Utilities gains a super-admin tool at `/utilities/mail-poc/`** to exercise it.

- **Token: client credentials, with either of two credentials** (author, 2026-12-04: "if we can add a client secret in Key Vault, let's do that"). Both are a client-credentials request to `login.microsoftonline.com/<tenant>/oauth2/v2.0/token` for the registration, with scope `https://graph.microsoft.com/.default`:
  - **A client secret**, `GRAPH_APP_CLIENT_SECRET`, read from Key Vault as an app-setting reference, as `UTILITYAPPS_DATABASE_URL` is. Used whenever it is set.
  - **The FIC**, otherwise. The Web App asks its own managed-identity endpoint (`IDENTITY_ENDPOINT`, `IDENTITY_HEADER`) for a token for `api://AzureADTokenExchange` as the UAMI, and sends that token as `client_assertion`.

  The token check names which credential it used. The code lives in `cordware/`, because the host owns tokens and no token crosses applications.
- **Send: `POST /v1.0/users/<sender>/sendMail`** with the same `MailMessage` and payload `GraphMailer` uses. The sender is one host setting, `NOTIFICATIONS_MAILBOX`. Applications cannot name another sender, apart from the tool's one scope check (below).
- **Schedule: Utilities' own clock.** A loop started in Utilities' lifespan (the host already enters each application's lifespan) wakes every 30 s and sends the due rows from a table in Utilities' own database. This is the shape RRW's `_clock` already runs in production, and it is the same process that will later send RRW's mail.
- **The page has five cards:**
  - **Token check:** gets a token and shows its claims (`appid`, `tid`, `roles`) and which credential gave it, never the token itself.
  - **Compose:** addressees, subject, body and up to five send times; *Send now* or *Schedule*.
  - **Scheduled sends:** every queued message with its status.
  - **Scope check:** makes one `sendMail` call as another mailbox and reports whether Graph refused it.
  - **Diagnostics log:** the latest events, filterable by kind, with a download.
- **Diagnostics are kept in Utilities' database** (author, 2026-12-04), not only in App Service's console log. That way a failure can be read back from the page and handed to IT with Graph's request IDs. The table `diagnostic_events` carries a `source` column, so later tools can write to it too; `utilityapps/diaglog.py` is its one writer.

**Rejected:**
- **A client secret on the registration:** a credential to rotate and keep in Key Vault, when the FIC already trusts a managed identity the Web App holds. It is the fallback only if the FIC route fails (open question 2).
- **A dispatched workflow on the in-VNet runner as the scheduler:** the runner signs in as the deploy principal, which the FIC does not trust. Using it would mean a second credential, and would test a path production mail would not take.
- **Sending from a request handler with a delay:** it proves nothing about sending with nobody signed in.

## Semantics

- **Addressees** (author, 2026-12-04). One box.
  - Typing searches the directory as the signed-in super-admin (`directory_for(...).search_users`, after a pause in typing, from two characters). Locally, under fake auth, it searches the fake directory.
  - A pick, or a typed address confirmed with Enter or a comma, becomes a pill showing the name and address, with a × to remove it.
  - A typed address must look like an address; an unknown one is allowed, since delivery is what is being tested.
  - At most 10 addressees, all in *To*, sent as one message. A paste of comma-separated addresses becomes one pill each.
- **Send times** (author, 2026-12-04: "allow up to 5 sending times; unfilled ones are ignored").
  - *Compose* has five date-and-time fields in Singapore time. The first defaults to five minutes ahead; the others start blank, and a blank field is ignored.
  - *Schedule* queues one row per filled time, each a copy of the same message, all in one save. It is refused, saving nothing, if no field is filled, if a time is past or more than seven days ahead, or if two times are the same minute.
  - The rows share a batch ID, so *Scheduled sends* groups them, and the log ties each send to its batch.
  - *Send now* ignores the times and queues one row for the clock's next pass, so both buttons take the same path with nobody's token.
  - Times are stored in UTC. A row is due once its time has passed; the clock sends it on its next pass, so up to about 30 s late.
- **One send per row.** A pass claims a due row with a conditional update (`pending` → `sending`) and sends only the rows it claimed. Two workers therefore never send the same row. After the call, the row becomes `sent` (Graph's `202`) or `failed` with the `GraphError` kind. A row is never retried: as `GraphMailer` notes, a `5xx` may come after Graph has accepted the message. A row left `sending` by a restart stays `sending` and shows as *Interrupted*.
- **Scope check.** One call as the signed-in super-admin's own mailbox, sending a message to themselves.
  - Graph answering `403` (`ErrorAccessDenied`) is the pass, shown as *Refused, as it should be*.
  - A `202` is the failure, shown as *Sent: the grant is not scoped*. It means one message reached the super-admin from their own mailbox.
  - It is never scheduled and never runs against any other mailbox.
- **Token check.** Reports which step failed: the managed-identity endpoint, the token endpoint (including egress to `login.microsoftonline.com`), or the claims (`roles` lacking `Mail.Send`). It shows claims only, never the token. The token is cached in memory until five minutes before it expires.
- **What is logged.** One `diagnostic_events` row for each:
  - managed-identity or secret step;
  - token exchange (or cache hit);
  - clock pass (rows claimed);
  - send attempt and result;
  - token or scope check.

  Each row has `at`, `source` (`mail_poc`), `event`, `outcome`, the HTTP status, Graph's `error.code`, the `request-id` and `client-request-id` response headers, the duration in ms and the send row's ID. It never holds a token, a secret, a message body or an address: addressees are a count.
- **Reading it back.** The *Diagnostics log* card shows the latest 200 rows, newest first, filtered by event. `GET /utilities/mail-poc/diagnostics.csv` downloads every kept row. Both are for the super-admin only.
- **Retention.** Rows older than 30 days are deleted by the clock's pass.
- **Local runs.** With fake auth on, the app-only mailer is a `FakeMailer` and the token check returns fixed claims, so the whole tool, clock included, runs on `uvicorn`.
- **Sends' retention.** Send rows hold the subject, addressees and times. The close deletes them unless the author keeps them.

## Judgment calls — decided

- **Proof-of-concept scope, not RRW's sender.** The host primitive is built to last; the page and its table are not. Wiring RRW's `RRW_SCHEDULED_SEND` to the primitive is its own segment (Out of scope).
- **Settings:** `GRAPH_APP_TENANT_ID`, `GRAPH_APP_CLIENT_ID`, `NOTIFICATIONS_MAILBOX`, and one credential: `GRAPH_APP_CLIENT_SECRET` (a Key Vault reference) or `GRAPH_APP_MI_CLIENT_ID` (the UAMI's client ID). If one is missing, the app-only mailer reports `not_configured`, and the page says which.
- **Utilities' own picker**, not Apply Desk's `_people_list_js.html`, because the import boundary forbids it (`utilityapps/spec/utilities.md`). It is small: one input, pills, and one search route.
- **The log is a table, not a log query.** App Service's console logs need Log Analytics access and a KQL query; a table on the page needs neither.

## Blast radius (measured)

Taken 2026-12-04 at `a1b3dba`.

| What | Count | Command |
|---|---|---|
| Mailers in `cordware/graph.py` | 2 (`GraphMailer`, `FakeMailer`), 3 `sendMail` mentions | `grep -c "sendMail" cordware/graph.py` |
| Callers of the delegated mailer outside tests | 5 files in `app/` | `grep -rln "mailer_for\|GraphMailer" --include=*.py . \| grep -v tests` |
| App-only token code today | 0 | `grep -rn "IDENTITY_ENDPOINT\|login.microsoftonline" --include=*.py cordware app utilityapps` |
| Utilities' tools | 4 (`diagnostics`, `email_check`, `interop_poc`, `photo_poc`) | `ls -d utilityapps/*/` |
| Utilities' migrations | 1 (`u4a1_photo_poc_photos.py`) | `ls utilityapps/alembic/versions` |

## Status

**Closed 2026-12-04**, rungs 1–7 as laddered: plan #4367, host mailer #4368, scaffold #4369, tables, clock and log #4370, picker #4371, checks and log #4372, and the close. Rung 8, the Cordware side, is the author's and IT's, from the import of the closing commit.

Decisions confirmed at build:
- A failure is the host's own `AppMailError`, carrying the step and Graph's request ID; `graph.GraphError` is untouched. The message type is `AppMessage` (one to ten addressees in *To*) and the local fake `FakeAppMailer`, not `MailMessage` and `FakeMailer` as Decision and Semantics name them.
- The client secret is used whenever it is set, the FIC otherwise, as Decision says; its "Rejected" line on the secret predates the author's ruling and is superseded by it.
- The clock is off unless `UTILITYAPPS_MAIL_CLOCK_SECONDS` is set, so no test or local run starts a loop; a deployment sets `30`, and the page says when it is off. Each due row is claimed just before its own send, and any error ends the row `failed`.
- The scope check passes only on Graph's own `403 ErrorAccessDenied` on the send, and runs only once the token holds `Mail.Send` (without it every send is refused, so a refusal proves nothing).
- An idle clock pass writes no `clock.pass` row; a pass that claimed rows writes one, its counts in the error-identifier column.

Scope that moved: *Scheduled sends* lists rows newest first with their batch ID as a data attribute but does not group them by batch (Semantics). Send rows hold no live data at close, so "the close deletes them" passes to rung 8.

Reads: one `diff-reviewer` read, cumulative from `f97173f` at rung 6, found five defects, all fixed in #4372 with tests: the scope check passing on a 403 from the token endpoint; *Schedule* dropping a rejected typed address; a non-`AppMailError` stranding rows `sending`; a stale search picked by Enter; the same-mailbox check unlogged. Codex found two in its rung reviews, both real and fixed there: the dropped address again (#4370) and old matches surviving an edit (#4371). Unrelated to U5: `applydesk/tests/test_rr_browser.py::test_set_up_then_send_rosters_and_the_link_opens` reads the card's message without waiting and failed once under a parallel run.

## PR ladder

1. **Plan** (this PR).
2. **Host: app-only token and mailer.**
   - Lands: `cordware/app_mail.py`, with the token by secret or FIC and `AppMailer`. Each send returns Graph's request IDs and duration for the log, and a `GraphError` carries them too.
   - Also lands: `app_mailer(settings)` (a fake under fake auth), the settings, `cordware/spec/identity.md`'s "Sending as the notifications mailbox", and tests with an injected transport.
   - Must not touch: `GraphMailer`, `utilityapps/`.
3. **Scaffold:** the page at `/utilities/mail-poc/` (super-admin only, not on the index), its five cards static, with real copy and inert controls; the addressee box drawn with sample pills.
4. **Tables, clock and log.**
   - Lands: `u5a1_mail_poc.py` (`mail_poc_sends`, `diagnostic_events`), `diaglog.py`, the service, *Compose* and *Scheduled sends* wired, and the clock in Utilities' lifespan, writing the log.
5. **Addressee picker wired:** the search route, pills, paste and the limit of 10.
6. **Checks and the log read back:** the token and scope checks, the *Diagnostics log* card, and the CSV download.
   - **Last build rung:** `diff-reviewer` on the cumulative diff from rung 2's base.
7. **Close:** `spec-writer` on the doc-impact files; Status compacted; the plan archived.
8. **Cordware rung (author, IT and Cordware PRs):**
   - a client secret on the registration, stored in Key Vault (open question 2);
   - import the closing commit;
   - set the app settings;
   - release;
   - run the token check, a send now, a batch of five sends scheduled a few minutes apart with the author signed out, and the scope check;
   - download the log, and record each result in the progress runner §7 and `docs/it_ask.md` request 7.

## Definition of done

- `pytest utilityapps/tests cordware/tests` passes. The tests prove:
  - the token exchange's two requests;
  - `POST /users/<mailbox>/sendMail`;
  - one send per row when two passes race;
  - a batch of up to five times, with blanks ignored and the refusals saving nothing;
  - no retry after a `5xx`;
  - the scope check's two outcomes;
  - a log row per step with no token, body or address in it;
  - the picker's pills and its limit of 10.
- With fake auth on, the page queues a send and the clock marks it `sent`.
- `cordware/spec/identity.md` and `utilityapps/spec/utilities.md` describe the mailer and the page.
- `## Doc impact` section present and current
- `python3 tools/close_check.py U5` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

1. ~~Recipients beyond oneself?~~ Any addressee, picked from the directory or typed, up to 10 (author, 2026-12-04).
2. **Who creates the client secret?** Creating one needs an owner of the app registration, or an Application Administrator. If that is IT, it is a new request in Cordware's `docs/it_ask.md`. Until then the FIC route serves. *Author.*
3. **Egress to `login.microsoftonline.com`** from the Web App is unproved; Graph itself is reachable (segment 1B). The token check is the probe; a failure there becomes a request in `docs/it_ask.md` (author, 2026-12-04: agreed). *Rung 8.*

## Out of scope

- **RRW's scheduled invites and reminders** (`RRW_SCHEDULED_SEND`, 14G) moving to the app-only mailer: a segment of their own once rung 7 passes.
- **HTML bodies, attachments, and saving to Sent Items:** the proof needs plain text only.
- **Telegram:** egress is still blocked (`docs/it_ask.md` request 8, in Cordware).

## Doc impact

- `cordware/spec/identity.md` — "Graph" gains the app-only mailer: the token route, settings, `not_configured`, and the single sender (rung 2).
- `utilityapps/spec/utilities.md` — the *Mail proof of concept* row in "Pages", its section, and `diagnostic_events` as a shared Utilities table (rungs 3–6).
- `utilityapps/README.md` — rows for `mail_poc/` and this plan (rung 2; at close).
- `docs/deployment.md` — the app settings the host reads (rung 2).
