# Segment U5 — Utilities: scheduled mail proof of concept

**Opened:** 2026-12-04 · **Theme:** send mail as `cordware-notifications@nus.edu.sg` at a set time with nobody signed in, using IT's application `Mail.Send` grant, and prove the grant reaches that mailbox only · **Related:** `cordware/spec/identity.md` ("Graph"), `utilityapps/spec/utilities.md`, `utilityapps/guide/archive/segment_U4_photo_poc.md` (the last Utilities proof of concept), `app/services/scheduled_events/_clock.py` (RRW's in-app clock); in Cordware, `docs/it_ask.md` request 7 and the progress runner's §7

## Opportunity

Every message Cordware sends today goes through `cordware/graph.py`'s `GraphMailer`. It sends `POST /me/sendMail` with the signed-in user's delegated token, so no mail can go out unless someone is signed in. RRW's scheduled invites and reminders stay off (`RRW_SCHEDULED_SEND`) for that reason. IT's alternative, application permissions, was granted on 4 December 2026: application `Mail.Send` on the Easy Auth app registration (client ID `281691c5-702b-48fa-942c-3074cf3968e2`), "scoped to" `cordware-notifications@nus.edu.sg`. That leaves three things unproved, all recorded as owed in Cordware's progress runner §7:

1. The Web App can get an app-only token for that registration. The registration's only credential is a federated identity credential (FIC) trusting the user-assigned managed identity (UAMI) `id-cordware-prd-easyauth-01`. It has no secret.
2. A message sent as the mailbox with nobody signed in is delivered.
3. The same call for any other mailbox is refused.

## Decision

**The host gains an app-only mailer, and Utilities gains a super-admin tool at `/utilities/mail-poc/`** to exercise it.

- **Token: the managed identity as the app's credential.** The Web App asks its own managed-identity endpoint (`IDENTITY_ENDPOINT`, `IDENTITY_HEADER`) for a token for `api://AzureADTokenExchange` as the UAMI. It then makes a client-credentials request to `login.microsoftonline.com/<tenant>/oauth2/v2.0/token` for the registration, using that token as `client_assertion` and scope `https://graph.microsoft.com/.default`. This is the route the existing FIC already allows, so it adds no secret. It lives in `cordware/`, because the host owns tokens and no token crosses applications.
- **Send: `POST /v1.0/users/<sender>/sendMail`** with the same `MailMessage` and payload `GraphMailer` uses. The sender is one host setting, `NOTIFICATIONS_MAILBOX`. Applications cannot name another sender, apart from the tool's one scope check (below).
- **Schedule: Utilities' own clock.** A loop started in Utilities' lifespan (the host already enters each application's lifespan) wakes every 30 s and sends the due rows from a table in Utilities' own database. This is the shape RRW's `_clock` already runs in production, and it is the same process that will later send RRW's mail.
- **The page has four cards:**
  - **Token check:** gets a token and shows its claims (`appid`, `tid`, `roles`), never the token itself.
  - **Send now:** sends one message from the app.
  - **Scheduled sends:** queues a message for a set time and lists every queued message with its status.
  - **Scope check:** makes one `sendMail` call as another mailbox and reports whether Graph refused it.

**Rejected:**
- **A client secret on the registration:** a credential to rotate and keep in Key Vault, when the FIC already trusts a managed identity the Web App holds. It is the fallback only if the FIC route fails (open question 2).
- **A dispatched workflow on the in-VNet runner as the scheduler:** the runner signs in as the deploy principal, which the FIC does not trust. Using it would mean a second credential, and would test a path production mail would not take.
- **Sending from a request handler with a delay:** it proves nothing about sending with nobody signed in.

## Semantics

- **Recipients.** *Send now* and *Scheduled sends* address a message to the signed-in super-admin's own mail address. The address is not typed in, so the tool cannot be used to mail anyone else from the institutional mailbox (open question 1).
- **Scheduled time.** Entered in Singapore time and stored in UTC. It must be at least one minute and at most seven days ahead. A row is due once its time has passed; the clock sends it on its next pass, so up to about 30 s late.
- **One send per row.** A pass claims a due row with a conditional update (`pending` → `sending`) and sends only the rows it claimed. Two workers therefore never send the same row. After the call, the row becomes `sent` (Graph's `202`) or `failed` with the `GraphError` kind. A row is never retried: as `GraphMailer` notes, a `5xx` may come after Graph has accepted the message. A row left `sending` by a restart stays `sending` and shows as *Interrupted*.
- **Scope check.** One call as the signed-in super-admin's own mailbox, sending a message to themselves.
  - Graph answering `403` (`ErrorAccessDenied`) is the pass, shown as *Refused, as it should be*.
  - A `202` is the failure, shown as *Sent: the grant is not scoped*. It means one message reached the super-admin from their own mailbox.
  - It is never scheduled and never runs against any other mailbox.
- **Token check.** Reports which step failed: the managed-identity endpoint, the token endpoint (including egress to `login.microsoftonline.com`), or the claims (`roles` lacking `Mail.Send`). It shows claims only, never the token. The token is cached in memory until five minutes before it expires.
- **Local runs.** With fake auth on, the app-only mailer is a `FakeMailer` and the token check returns fixed claims, so the whole tool, clock included, runs on `uvicorn`.
- **Retention.** Rows hold the subject, recipient and times. The close deletes them, unless the author keeps them.

## Judgment calls — decided

- **Proof-of-concept scope, not RRW's sender.** The host primitive is built to last; the page and its table are not. Wiring RRW's `RRW_SCHEDULED_SEND` to the primitive is its own segment (Out of scope).
- **Settings, all non-secret:** `GRAPH_APP_TENANT_ID`, `GRAPH_APP_CLIENT_ID`, `GRAPH_APP_MI_CLIENT_ID` (the UAMI's client ID) and `NOTIFICATIONS_MAILBOX`. If any is blank, the app-only mailer reports `not_configured`, and the page says which setting is missing.

## Blast radius (measured)

Taken 2026-12-04 at `a1b3dba`.

| What | Count | Command |
|---|---|---|
| Mailers in `cordware/graph.py` | 2 (`GraphMailer`, `FakeMailer`), 3 `sendMail` mentions | `grep -c "sendMail" cordware/graph.py` |
| Callers of the delegated mailer outside tests | 5 files in `app/` | `grep -rln "mailer_for\|GraphMailer" --include=*.py . \| grep -v tests` |
| App-only token code today | 0 | `grep -rn "IDENTITY_ENDPOINT\|login.microsoftonline" --include=*.py cordware app utilityapps` |
| Utilities' tools | 4 (`diagnostics`, `email_check`, `interop_poc`, `photo_poc`) | `ls -d utilityapps/*/` |
| Utilities' migrations | 1 (`u4a1_photo_poc_photos.py`) | `ls utilityapps/alembic/versions` |

## PR ladder

1. **Plan** (this PR).
2. **Host: app-only token and mailer.**
   - Lands: `cordware/app_mail.py`, which gets the token (managed identity, then FIC client credentials) and sends with `AppMailer`. Also `app_mailer(settings)` (a fake under fake auth), the four settings, `cordware/spec/identity.md`'s "Sending as the notifications mailbox", and tests with an injected transport.
   - Must not touch: `GraphMailer`, `utilityapps/`.
3. **Scaffold:** the page at `/utilities/mail-poc/` (super-admin only, not on the index), its four cards static, with real copy and inert controls.
4. **Table and clock.**
   - Lands: `u5a1_mail_poc_sends.py`, the service, *Send now* and *Scheduled sends* wired, and the clock in Utilities' lifespan.
5. **Token and scope checks wired.**
   - **Last build rung:** `diff-reviewer` on the cumulative diff from rung 2's base.
6. **Close:** `spec-writer` on the doc-impact files; Status compacted; the plan archived.
7. **Cordware rung (author and Cordware PRs):**
   - import the closing commit;
   - set the four app settings;
   - release;
   - run token check, send now, a send scheduled five minutes ahead with the author signed out, and the scope check;
   - log each result in the progress runner §7 and `docs/it_ask.md` request 7.

## Definition of done

- `pytest utilityapps/tests cordware/tests` passes. The tests prove:
  - the token exchange's two requests;
  - `POST /users/<mailbox>/sendMail`;
  - one send per row when two passes race;
  - no retry after a `5xx`;
  - the scope check's two outcomes.
- With fake auth on, the page queues a send and the clock marks it `sent`.
- `cordware/spec/identity.md` and `utilityapps/spec/utilities.md` describe the mailer and the page.
- `## Doc impact` section present and current
- `python3 tools/close_check.py U5` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

1. **Recipients beyond oneself?** For example, a typed address restricted to `@nus.edu.sg`, to test delivery to a colleague. *Author.*
2. **If the FIC route fails** (for example, if IT's grant expects a secret), do we fall back to a client secret in Key Vault, or ask IT? *Author, after rung 7's token check.*
3. **Egress to `login.microsoftonline.com`** from the Web App is unproved; Graph itself is reachable (segment 1B). The token check is the probe; a failure there becomes a request in `docs/it_ask.md`. *Rung 7.*

## Out of scope

- **RRW's scheduled invites and reminders** (`RRW_SCHEDULED_SEND`, 14G) moving to the app-only mailer: a segment of their own once rung 7 passes.
- **HTML bodies, attachments, and saving to Sent Items:** the proof needs plain text only.
- **Telegram:** egress is still blocked (`docs/it_ask.md` request 8, in Cordware).

## Doc impact

- `cordware/spec/identity.md` — "Graph" gains the app-only mailer: the token route, settings, `not_configured`, and the single sender (rung 2).
- `utilityapps/spec/utilities.md` — the *Mail proof of concept* row in "Pages", and its section (rungs 3–5).
- `utilityapps/README.md` — rows for `mail_poc/` and this plan (rung 2; at close).
- `docs/deployment.md` — the four app settings the host reads (rung 2).
