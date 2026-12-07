# Segment 14G — Scheduled email

**Opened:** 2026-11-05, at the author's request, as a **draft** ·
**Revised:** 2026-12-06, once IT granted the dedicated mailbox ·
**Theme:** the mail an operator schedules goes out at its time with
nobody signed in · **Related:** `guide/archive/segment_14F_manual_email.md`
(built first), `guide/archive/segment_14C_email_related_ui.md`,
`guide/archive/segment_14E_clock.md`, `guide/archive/no_scheduling_fallback.md`,
`guide/archive/email_and_scheduling.md`, `cordware/app_mail.py` (Utilities U5)

Five items, each closing on its own (Item 5, bulk sending, added
2026-11-05 when 14F handed it over). **All five can now be built**: 14F's
send shipped (closed 2026-11-06), and IT answered on 2026-12-04 by
granting application `Mail.Send` scoped to one Cordware notifications
mailbox, which the host already sends from (`cordware/app_mail.py`). The
plan's first gate, *which* offline path, is settled; see `## Status`.

## Opportunity

- **The clock queues nothing that mails.** 14E's in-app clock runs
  scheduled activation, the close at End and the release stamps with no
  page view (`spec/lifecycle.md` §8.3). Scheduled invitations and
  reminders stay off behind `RRW_SCHEDULED_SEND`. Even with it on, the
  clock calls `observe_scheduled_events` without `build_invite_url`, so
  `_invites.py` and `_reminders.py` return early. A page view builds that
  URL from its request; a clock has no request. The deployment's origin is
  `CORDWARE_PUBLIC_ORIGIN`, which only `cordware/main.py` reads.
- **A failed scheduled invite or reminder retries forever.** Since B20
  (2026-10-02) a failing pass rolls back, writes
  `session.scheduled_event_failed` and tries again next pass, with no cap
  and no terminal state. Activation has both (`failed_persistent`).
- **Nothing sends with nobody signed in.** 14F sends on a click, with the
  clicking operator's token. A clock has no token unless IT allows one.
  *(2026-12-06: IT now allows one, the notifications mailbox; RRW does
  not call it yet.)*
- **Some mail has no click at all:** the responses-received confirmation
  on a reviewer's submit, and 14C Item 2's report groups C and D
  (activation done or failed, all submitted, all acknowledged, due
  actions). Those render disabled until this segment ships.

## Decision

**The clock queues on time, and a dispatcher sends what it queued through
whichever offline path IT allows.**

- **Item 1, now:** the app reads the deployment's origin, the clock
  passes `build_invite_url`, and scheduled invites and reminders gain a
  retry cap and a terminal state like activation's. With the setting on,
  rows land in the outbox at their time and stay `queued`; with it off,
  nothing changes. Testable without IT or a transport.
- **Item 2, the offline send path,** one of two, chosen by IT's answer:
  - ~~**(a) As the operator.**~~ *Rejected by IT (2026-12-04): no
    delegated scheduled jobs.* Store the scheduling operator's delegated
    refresh token, encrypted (the `SMTP_ENCRYPTION_KEY` pattern), redeem
    it server-side, and send through `/me/sendMail` with 14F's host
    primitive. Mail goes from the operator's own mailbox, as 14F's does.
  - **(b) A dedicated mailbox.** Application `Mail.Send`, restricted to
    one mailbox by an access policy, with a managed identity or a
    certificate, through `/users/{mailbox}/sendMail`. **Granted
    2026-12-04**: one Cordware-wide notifications mailbox, sent through
    by `cordware/app_mail.py` (a client secret, else the managed
    identity's federated credential). The path in use.
  - Either sends through 14F's dispatch helper: it claims each row
    `queued` → `sending` and stamps `sent` or `failed` (14F Semantics,
    "One send per row"). 14G adds a caller, not a second sender.
- **Item 3, switching on:** `RRW_SCHEDULED_SEND` on, the auto-send fields
  live again, and reminders already past due marked skipped, not sent.
- **Item 4, mail with no click:** confirmations and the report groups C
  and D, through Item 2's path.

Rejected: *a scheduled Cordware workflow calling an internal endpoint*
(`guide/archive/email_and_scheduling.md`, choice 3): 14E's clock already runs in
the app. Rejected: *SMTP for the dedicated mailbox*: institutional tenants
block basic SMTP AUTH under MFA (author, 2026-11-01).

## Semantics

- **No origin configured:** the clock queues no invite or reminder and
  says so once in the log and on System Status. It never builds a
  relative link.
- **Retry:** a scheduled invite or reminder failing at queue or send
  retries on later passes up to the activation cap, then reads
  `failed_persistent` with its reason, shown where activation's is.
  The dedupe stamp already committed with an outbox row stops a requeue
  (B31).
- ~~**Which operator sends, under (a)**~~ and ~~**how far ahead, under
  (a)**~~: moot with path (b) (2026-12-06).
- **Who it is from:** the notifications mailbox is the sender; the
  session's operator who set the schedule is the *Reply-To*, so a
  reviewer's reply reaches a person (proposed, 2026-12-06; Open
  questions). One reviewer a message, as 14F sends: a personal link
  cannot share a message, so the host's ten-addressee cap never binds.
- **A send the mailbox refuses** (`403`, throttled `429`, a `5xx`):
  the row is stamped `failed` with the reason, as 14F stamps one; the
  host never retries (`app_mail`: a `5xx` may follow an accepted
  message). Item 5 paces under the measured rate so a `429` is rare.
- **Switching on:** a reminder or invite whose time passed while the
  setting was off is marked skipped with a reason, never sent late.
- **The backlog** of rows queued before Item 2: 14F's rule, unchanged.

## Judgment calls — decided

- 14G reuses 14F's dispatcher and host primitive (2026-11-05).
- Item 1 ships behind the setting, off by default (2026-11-05).
- Path (b), the host's `app_mail`, not a second Graph client in `app/`:
  the host keeps the credential, as it keeps the delegated one
  (2026-12-06).
- Item 5 drives the queue from the clock, option (b): Item 2 lands
  first, so the tab-held option (a) buys nothing (2026-12-06).

## Blast radius (measured)

Taken 2026-11-05 at `c0cd4dcc`; re-taken 2026-12-06 at `40894c669`
(the second column).

| What | 11-05 | 12-06 | Command |
|---|---|---|---|
| Files in `app/` passing `build_invite_url` | 6 | 6 | `git grep -l "build_invite_url" -- app \| wc -l` |
| Files reading the origin | 1 (+ its test) | 1 (+ 2 tests, a spec) | `git grep -l "public_origin" -- app cordware '*.py'` |
| Files in `app/` gating on the setting | 7 | 7 | `git grep -l "scheduled_send_enabled()" -- app \| wc -l` |
| Test files naming the setting | 4 | 6 | `git grep -l "scheduled_send\|RRW_SCHEDULED_SEND" -- tests \| wc -l` |
| Specs and docs naming scheduled send | 9 | 10 | `git grep -l "RRW_SCHEDULED_SEND\|scheduled send\|Scheduled sending" -- spec docs \| wc -l` |
| Lines in `app/` calling the host mailer | — | 0 | `git grep -n "app_mail\|AppMessage" -- app \| wc -l` |
| Files in `app/` reading the bulk gate | — | 7 | `git grep -n "bulk_send_enabled" -- app \| wc -l` (lines) |

## Status

**Revised 2026-12-06, before any build.** IT answered on 2026-12-04:
no delegated scheduled jobs; application `Mail.Send` on one Cordware
notifications mailbox, which the host's `app_mail` (Utilities U5)
already sends from. Path (a) struck; Item 2 planned around `app_mail`;
Item 5 driven by the clock and gaining 20T's email actions. Absorbed the
retired fallback note's open questions and the checklist's items 7 (now
Item 3) and 9 (now Item 4). Order: Items 1, 2, 3, 5, 4.

**Items 1 and 2 closed 2026-12-07; the segment paused** (author): Item 3
and the rest resume later. Nothing from Items 1–2 is imported into
Cordware or deployed, and `RRW_SCHEDULED_SEND` stays off; Item 2's Azure
check moved to Item 3's Definition of done.

## Item 1 — the clock queues on time

### PR ladder

1. **The origin, the builder and the retry (one PR).** The settings read
   `CORDWARE_PUBLIC_ORIGIN` where `app` can; the clock passes
   `build_invite_url`; scheduled invites and reminders gain the cap and
   `failed_persistent`. Tests: the clock queues a due invite and reminder
   with an absolute link; no origin queues none; a repeated failure ends
   `failed_persistent`. Its own read. **And no "sent" before an email**
   (findings N10, moved here 2026-11-06; L2's principle): today, with
   `RRW_SCHEDULED_SEND` on, `_invites.py` and `_reminders.py` call
   `send_invitation` / `send_reminder`, which stamp the row sent and
   queue it, and nothing dispatches it. Until Item 2 dispatches, a
   queued scheduled send is recorded as queued, not sent. Repoint the
   five code comments that still name guide text retired on 2026-12-06
   (`app/config.py`, `app/db/models/email_outbox.py`,
   `app/services/invitations.py`, `scheduled_events/_clock.py`, and
   `scheduled_events/__init__.py`'s checklist item 7).
2. **Close.**

### Definition of done

- With the setting on in a test, the clock queues a due invitation and a
  reminder whose links start with the configured origin.
- `## Doc impact` section present and current
- `python3 tools/close_check.py 14G.1` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

### Doc impact

- `spec/lifecycle.md` — §8.3: the clock passes the invite builder; the retry and terminal state for invites and reminders.
- `docs/deployment.md` — `CORDWARE_PUBLIC_ORIGIN` read by the application too.
- `docs/known_limitations.md` — the scheduled-send limitation narrowed to the send.

### Status

**Closed 2026-12-07** (#4405). Shipped as one rung, as planned. Three
things the ladder line did not name, each needed for its Definition of
done:

- *The origin reaches the app through the host*: the host stores each
  mount's public base URL on its `state` (`cordware/spec/host.md`), so
  `CORDWARE_PUBLIC_ORIGIN` is parsed in one place.
- *The clock visits a session with a send due*
  (`due_session_ids(include_sends=…)`); entry retries keep activation's
  15-minute spacing.
- *N10's waiting-row rule*: a later entry skips an invitation whose email
  still waits, and any send of an invitation fails its still-queued rows
  as replaced.

Reads: one `diff-reviewer` read; its finding (a dispatched scheduled row
must stamp what Item 1 left unstamped) became Item 2 rung 3.

## Item 2 — the send path: the notifications mailbox

*Planned in full 2026-12-06*, as the draft said it would be once 14F and
IT had answered. **Before rung 1:** the author records U5 rung 8's scope
check (a send as any other mailbox is refused) in Cordware's IT record;
RRW does not depend on the mailbox until it is.

### PR ladder

1. **A Reply-To on the host's message.** `AppMessage` gains an optional
   `reply_to`, sent as Graph's `replyTo` (the delegated `MailMessage`
   already has one). Host tests; Utilities' POC unchanged.
2. **An `EmailTransport` over `app_mail`** in `app/services/email_send.py`,
   beside `GraphEmailTransport`: renders 14F's `EmailMessage` into an
   `AppMessage` (sender the mailbox, Reply-To the operator), maps a
   receipt to `sent` and an `AppMailError` to `failed` with its code. A
   fake sender in tests; no network.
3. **The clock dispatches** what Item 1 queued through that transport,
   one row at a time through `email_dispatch.dispatch`, under the
   clock's advisory lock, at most a bounded number of rows a pass (Item
   5 sets the pace; until then a small constant). `RRW_SCHEDULED_SEND`
   still gates it, so nothing sends until Item 3. **A sent scheduled row
   stamps what Item 1 left unstamped** (diff-reviewer on Item 1): the
   invitation `sent` with `invitation.sent` (trigger `scheduled`), or
   `last_reminder_at`; otherwise the next invite entry would queue the
   invitation again and rotate the link just delivered.
4. **Close.**

### Definition of done

- In tests, a due scheduled invitation and reminder are queued by the
  clock and dispatched on a later pass through the app-only transport,
  stamped `sent` with the mailbox as sender and the operator as Reply-To;
  a refused send is stamped `failed`, never retried by the host.
- ~~On Azure (the author's)~~ — moved to Item 3 (2026-12-07).
- `## Doc impact` section present and current
- `python3 tools/close_check.py 14G.2` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

### Doc impact

- `spec/email_infra_options.md` — the app-only path in use, beside 14F's delegated one.
- `cordware/spec/identity.md` — "Sending as the notifications mailbox": the Reply-To, and Review Robin as a caller.
- `docs/security_posture.md` — what sends as the mailbox, and that no credential reaches `app/`.

### Status

**Closed 2026-12-07** (#4406–#4408), three rungs as planned. Rung 1 also
gave `AppMessage` Cc and Bcc beside Reply-To. Rung 3 grew, each step
answering a read: the dispatch refreshes the session and reviewer per
row and refuses a closed session, a reviewer closed early, no longer
eligible or already submitted (`email.send_failed`); the stamp is
token-matched and conditional, also for an opened invitation; a reply
lost between send and stamp is recovered on a later pass
(`_restamp_missed`); a reminder with no link stamps unconditionally; the
legacy `reminder:` prefix still dedupes. Reply-To is the last schedule
setter, else the session's creator. A gave-up invite entry no longer
holds activation (`spec/lifecycle.md` §8.3). The Azure line of the
Definition of done moved to Item 3 (segment paused before deploy).

Reads: one cumulative `diff-reviewer` read and four Codex rounds on
#4408, every finding fixed with a test.

## Item 3 — switching on

### PR ladder

1. **The setting on:** the auto-send fields live, the past-due rows
   skipped, the Workflow caption's dispatch line back. **Fix the
   caption with it** (from the checklist's item 7, author's ruling
   2026-10-02): `build_auto_send_invites_caption`
   (`app/web/views/_workflow_card.py`) treats `expired` and `archived`
   as prepared and can promise a dispatch the trigger skips with
   `not_prepared`; it should use the trigger's own test, `validated` or
   `ready` (`spec/workflow_card.md` records the defect until then).
2. **Close:** the Guide's "Running a session by hand" says what is now
   automatic. (`guide/archive/no_scheduling_fallback.md` retired early,
   2026-12-06, its open questions moved here.)

### Definition of done

- `RRW_SCHEDULED_SEND` is on in the deployment, and
  `tests/integration/test_scheduled_send_off.py` still covers the off state.
- On Azure (the author's; from Item 2): with the setting on for one test
  session, a scheduled invitation and reminder arrive at their time with
  no page open, and their links open on the deployed host.
- `## Doc impact` section present and current
- `python3 tools/close_check.py 14G.3` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

### Doc impact

- `spec/workflow_card.md` — the auto-send caption with the setting on, its known defect gone.
- `spec/settings_inventory.md` — the setting, on where a send path exists.
- `docs/deployment.md` — the setting in its table: when to turn it on.

## Item 4 — mail with no click

### PR ladder

1. **Confirmations** on a reviewer's submit, through Item 2's path, under
   14F's backlog rule. A submit queues one `responses_received` row when
   the session's box is ticked (`invitations.queue_responses_received`;
   a second submit refreshes it); today nothing sends it. **Decide
   first** (from the checklist's item 9): rows queued before go-live
   are sent, dropped or cut off by date, and whether a recall, a
   clear-all or Delete Data drops a queued row. Done when a submit on a
   session set to send gets the confirmation and one set not to gets
   nothing.
2. **Report groups C and D** (`guide/archive/segment_14C_email_related_ui.md`
   Item 2), their toggles live.
3. **Close.**

### Definition of done

- A submit's confirmation and an activation report each arrive with
  nobody signed in (a check on Azure, the author's).
- `## Doc impact` section present and current
- `python3 tools/close_check.py 14G.4` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

### Doc impact

- `spec/email_template_editor.md` — the confirmation sent on submit.
- `spec/lifecycle.md` — what a recall, clear-all or Delete Data does to a queued confirmation.

## Item 5 — bulk sending, paced (from 14F, 2026-11-05)

### Opportunity

14F builds Send all, Remind incomplete, Send queued confirmations and the
Workflow card's Send invites, but leaves them disabled behind
`RRW_BULK_SEND`. 1,500 reviewers is 1,500 messages, one per personal link.
In one request that runs far past the gateway's 120 s, and it meets the
sending mailbox's own limits (Exchange Online documents a per-minute
message rate and a daily recipient cap; to be measured on the tenant).
Until this item ships, operators share 14F's session link instead.

### Decision (draft)

- **Paced and resumable.** The dispatcher already claims each row once
  and stamps it, so a bulk send is a loop over queued rows that can stop
  and resume without sending anything twice. It paces under the measured
  mailbox rate and backs off on a `429`.
- **Two ways to drive it:**
  - **(a) page-driven batches:** the browser posts the queue in chunks
    with a progress line. This needs no IT, but the tab must stay open.
  - **(b) the clock drains the queue** with Item 2's offline send path,
    with nobody's tab open. This needs Item 2.

  The draft favors (b) once Item 2 lands, and (a) only if bulk is wanted
  sooner. *Decided (b), 2026-12-06: Item 2 lands first. A Send all
  queues every row and returns; the clock drains the queue under the
  measured rate, and the Invitations page shows the queue's progress.*
- **Send queued confirmations** sends under 14F's backlog rule (author,
  2026-11-05): confirmations queued before go-live are not resent, nor
  any for a recalled or deleted submission.

### PR ladder

1. **Measure:** per-send time and the mailbox's rate on Azure, through
   Utilities' mail POC on the same mailbox (per-minute and daily limits,
   and what a `429` looks like).
2. **The paced drain** behind `RRW_BULK_SEND`, on the clock. Since
   findings L2 (2026-11-06) `email_dispatch.bulk_send_enabled()` returns
   False whatever the flag, so this rung makes it read the flag again,
   and restores route-level tests of Send all and Remind incomplete (their
   redirect and mount-aware invite URLs), which went untested while the
   routes refused.
3. **Switch on:** the four buttons live; `docs/deployment.md` says when.
4. **Bulk email by status group** on 20T's Bulk actions block: *Resend
   invitation* and *Remind* for the ticked groups, re-reading each
   reviewer's group under the lock as 20T's actions do
   (`reviewer_end_bulk`); absorbs most of `guide/deferred_consolidated.md`'s
   targeted reminder cohorts (18G 3c).
5. **Close.**

### Definition of done

- A Send all of 1,500 test rows completes, paced, with every row
  stamped `sent` or `failed` and none sent twice (a test, plus a check
  on Azure, the author's).
- `## Doc impact` section present and current
- `python3 tools/close_check.py 14G.5` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

### Doc impact

- `spec/operations_pages.md` — the bulk buttons live, with their progress line, and the Bulk actions block's email actions.
- `docs/deployment.md` — `RRW_BULK_SEND`: when to turn it on.

## Open questions

- ~~**Item 5's driver**~~ — (b), the clock (2026-12-06).
- ~~**Path (a) or (b)**~~ — (b): IT granted the mailbox, 2026-12-04.
- ~~**Which operator's token sends under (a)**~~ — moot.
- ~~**From and Reply-To**~~ — the mailbox as sender, the operator as
  Reply-To (author, 2026-12-06).
- ~~**One mailbox for every mounted app**~~ — shared, accepted (author,
  2026-12-06). The scope check passed the same day: a send as another
  mailbox is refused (`cordware` #244).
- ~~**When to switch the setting on**~~ — with Item 3 (segment paused
  after Item 2, 2026-12-07).
- ~~**The retry cap**~~ — activation's, three retries (Item 1, 2026-12-06).
- **Do due-action prompts also go to the owner by email?** Proposed no.
  Author. *(From the retired fallback note.)*
- **Per deployment or per session?** Proposed per deployment. *(Same.)*
- **The confirmation backlog** (Item 4): send, drop or cut off by date.
  Author, before Item 4.

## Out of scope

- Sending on a click: 14F.
- The Email settings card itself: 14C Item 2.
- Reviewee and observer notifications and magic links (W20 / W21,
  `guide/magic_links.md`).
- A separate background worker or queue service: Item 5 paces sending
  inside the app.
- A message the operator writes, to a group of reviewers (free subject
  and body): a later segment on Items 2 and 5's machinery, with W20.
- Auto-archive on the clock: independent of mail
  (`guide/deferred_consolidated.md`, 18G Part 4).
