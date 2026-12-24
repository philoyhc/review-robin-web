# Things to check in a browser

Browser checks owed on merged changes that the test suite cannot settle:
layout, in-browser behavior and what a page shows. Every PR that owes one
adds a section here. Run them locally (`uvicorn`, fake auth). Tick a row
when it is checked; once every row in a section is ticked, delete the
section (git history keeps it), so this file lists only what is owed. A
section may point to upload files under `guide/browser_check_files/`;
delete them once no remaining section points to them.

**Some rows need more than a local run:** an Azure deployment (#2720, P5,
the reviewer page on a phone, the landing page's gated cards) or the
Rehydrate round trip (D28).

**Each package keeps its own register**, in its own `guide/`:
`applydesk/guide/things_to_check_in_browser.md` (Apply Desk),
`residentialapps/guide/things_to_check_in_browser.md` (Residential) and
`utilityapps/guide/things_to_check_in_browser.md` (Utilities). Cordware's
landing page has none, so its rows are here.

## Closing one reviewer early (20U: #4392–#4394)

On an activated session with three or more reviewers, one of them the
account you can switch to. Look at each at 1300px, in light and dark.

- [ ] **Close now, on the reviewer's page.** On the Invitation card, *Close
  now* asks first. After it the card shows a *closed for …* pill with the
  time, and *Open now* where *Close now* was.
- [ ] **What the reviewer sees.** Open the review as that reviewer before
  closing them, close them in another window, then save: the page says the
  review was closed, with the time, and its header reads closed.
- [ ] **Revert reopens them.** With one reviewer closed early, the Workflow
  card's revert shows *Also reopen the 1 reviewer closed early.* Untick it:
  the line under it says they stay closed after the revert.

## Invitations: Bulk actions and Show all (20T: #4397–#4399, #4401, #4402)

- [ ] **The block's look.** On Invitations, *Bulk actions* sits above *Show
  columns*, closed. Open it: *Not yet invited*, *Not yet started*, *Not yet
  submitted* and *Submitted*, each with its count, and the buttons under
  them; nothing crowds the table.
- [ ] **Close and open a group.** Tick a group, *Close now*: the confirm
  names how many reviewers, and the page says what was done. *Open now*
  puts them back.
- [ ] **Extend a group.** After the session's End, *Extend End…* opens its
  form in place. Pick a time and press Enter in the box: it does what
  *Extend* does. *Remove extensions* undoes it.
- [ ] **Show all.** With more than 200 reviewers, *Show all …* sits under
  the pager; click it and the line reads *Showing all …*, with *Show 200
  per page* to go back.

## Prepare's error and Close again (20V: #4384, #4385)

- [ ] **A failed Prepare.** Prepare a session that fails validation: the
  Workflow card says it failed, quotes the first error and links the rest
  as *… more on the Validate page*. It reads well with a long error.
- [ ] **Close again.** Close a session, revert it to Draft, with its End
  passed: the Workflow card offers *Close again*, and it goes back to
  Closed. Where *Release responses from* has also passed, it asks first.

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

## Smaller looks (#4405, #4236)

- [ ] **System Status.** Its *Due next* card ends with *Scheduled sends
  that gave up, 7 days*, and its *Sending* card with *Invite links on the
  clock*; both rows line up with the rest.
- [ ] **A reviewer's page on a real phone.** The page sides are narrow and
  *Cancel* sits centered in its button. *Needs a phone on the Azure
  deployment.*

## Cordware's landing page (#4434)

- [ ] **The page.** `http://127.0.0.1:8000/` at 1300px and 390px, light and
  dark: the top bar, the *Applications* cards and the *Sign-in details*
  card.
- [ ] **The gated cards.** Signed in with an account that has no access to
  them, the *Residential Operations* and *Support Logs* cards are not
  there. *Needs an Azure deployment.*

## Email dates in the session's zone (#2720)

- [ ] **The submitted time does too.** Preview the responses-received
  email for a reviewer who has submitted; `$submitted_at` reads in the
  session's zone. *Needs an Azure deployment; not checkable locally (author,
  2026-10-13).*

## Zip all follows the other cards (D28)

- [ ] **Rehydrate still takes it.** Give an instrument the short label
  `responses`, then download Extract Setup's Zip all and this Zip all.
  Rehydrate both zips on the lobby: it accepts them.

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
