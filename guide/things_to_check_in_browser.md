# Things to check in a browser

Browser checks owed on merged changes that the test suite cannot settle:
layout, in-browser behavior and what a page shows. Every PR that owes one
adds a section here. Run them locally (`uvicorn`, fake auth). Tick a row
when it is checked; once every row in a section is ticked, delete the
section (git history keeps it), so this file lists only what is owed. A
section may point to upload files under `guide/browser_check_files/`;
delete them once no remaining section points to them.

**The agent runs a unit's rows first** (the `browser-check` skill), but only
the author's look ticks one.

**Writing a check**, so that anyone can follow it without the code:

- Name the exact thing to act on: the exercise or session, the row, the
  button by its label. Not *a submitted row*, if only some will do.
- Say which control opens what is being checked, if it starts closed.
- Say when it shows: at once, after a reload, or after how many minutes.
- Say what must already be true, where a later step is refused without it.
- Say what should be seen, as something a picture can show.

**Some rows need more than a local run:** an Azure deployment (P5, the
landing page's gated cards) or the Rehydrate round trip (D28).

**Each package keeps its own register**, in its own `guide/`:
`applydesk/guide/things_to_check_in_browser.md` (Apply Desk),
`residentialapps/guide/things_to_check_in_browser.md` (Residential) and
`utilityapps/guide/things_to_check_in_browser.md` (Utilities). Cordware's
landing page has none, so its rows are here.

## Prepare's error (20V: #4384)

- [ ] **Several errors at once.** When Prepare fails on two or more
  errors, the Workflow card quotes the first and links the rest as *…
  more on the Validate page*, and it reads well with a long error. (A
  single error was checked 2026-12-29; two at once are hard to make by
  hand, since most are refused on save.)

## Replacing the reviewers (#4511)

- [ ] **The replace confirmation.** With one reviewer closed early or with
  an End of their own, and the session in Draft, the replace tick on
  Reviewers and on Quick Setup says so, and the longer label wraps well.

## Why an email failed (#4512)

- [ ] **The Invitation card.** After a failed Send (any bad address), the
  card adds *Last invitation email failed.* and the reason under its facts,
  and the admin Outbox page shows the reason under the row.

## A linked instrument's card (#4513)

- [ ] **No delete tick.** On a session made by Apply Desk or the Calibrator,
  the Instruments page has no *Yes, delete …* tick, and the space under the
  instrument's card looks right.

## Cordware's landing page (#4434)

- [ ] **The gated cards.** Signed in with an account that has no access to
  them, the *Residential Operations* and *Support Logs* cards are not
  there. *Needs an Azure deployment.*

## Zip all follows the other cards (D28)

- [ ] **Rehydrate still takes it.** Give an instrument the short label
  `responses`, then download Extract Setup's Zip all and this Zip all.
  Rehydrate both zips on the lobby: it accepts them. Rehydrate ships
  off, so run locally with `REHYDRATE_ENABLED=true`.

## Sign-in keeps its row when the email changes (P5)

These need real Easy Auth claims, so they are checks for an Azure
deployment, not a local run.

- **What they prove.** A real sign-in carries the account's directory
  principal id. The first sign-in records it on the user's row, and
  later sign-ins find the row by that id before the email
  (`app/services/users.py`). So an address change keeps the row. Fake
  auth never records one, which is why a local run can't show it.
- **Where.** The institutional deployment,
  `https://<institutional host>/reviewrobin/`, live since 2026-10-31.
  The dev slot is dormant.
- **What they need.**
  - Rows 1 and 2: the institution's IT changing the primary email of a test account
    in the tenant. Ask first, then work in this order: sign in, have IT
    change the email, send row 2's invite, sign in again.
  - Row 3: a second institutional account that has never signed in to Review
    Robin.
- **Where to look.** The event names below are in the sys-admin audit
  log.

- [ ] **A changed email keeps the account.** Sign in as an operator, have
  the tenant change that account's primary email, and sign in again:
  the same sessions, flags and SMTP settings are there, and the
  sys-admin audit log shows `workspace.user_email_changed`.
- [ ] **An invite for the new address folds in.** Before that sign-in,
  invite the new address as an operator on Accounts Management: after
  it, there is one account, an operator, and the log shows
  `workspace.user_absorbed`.
- [ ] **An invited user's first sign-in binds them.** Invite a new
  address, then sign in as it: the log shows
  `workspace.user_principal_recorded`.
