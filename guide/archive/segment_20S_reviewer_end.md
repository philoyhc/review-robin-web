# Segment 20S — A reviewer's own End

**Opened:** 2026-12-05 · **Theme:** an operator extends one reviewer past the session's End, before responses are released · **Related:** `spec/lifecycle.md`, `spec/reviewer-surface.md`, `spec/operations_pages.md`, `guide/archive/segment_20S_reviewer_end_mockup.html` (the mockup, approved 2026-12-05)

## Opportunity

When a session's End passes, every reviewer stops at once (`observe_deadline` moves the session `ready → expired` and every instrument stops accepting). A reviewer who was ill, travelling or locked out has no way back short of reverting the whole session to draft, which reopens setup and puts everyone else back in. Operators asked for a per-reviewer extension (author, 2026-12-05): change one participant's End once the session has ended, while responses have not been released.

The Invitation card on the per-reviewer drill-in (Invitations › reviewer) is the natural place: it is already the page for one reviewer, and it carries no dates today.

## Decision

**A reviewer's own End, set on their Invitation card, and a way to tell them.**
- **Where:** the drill-in's Invitation card.
  - **The current facts** go on one line: Invite, Sent, Last reminder.
  - **Below them**, the session's four dates, read-only: **Start**, **End**, **Release responses from** and **Release responses until**.
  - **End carries an Edit.** It opens an inline form, with a datetime input and *Save* and *Cancel*.
  - **An extended End** reads as the session's date struck through beside the reviewer's own date, with *Edit* and *Remove extension*.
  - **After *Edit*, a *Resend invitation* button** (author, 2026-12-05). It sends the invitation email again to this one reviewer, from the signed-in operator's Microsoft account: the same send path as the Invitations table's per-row *Send* (14F, `graph.mailer_for`). The email's `$deadline` reads the reviewer's own End when they are extended, so this is how an extended reviewer learns their date.
  - The mockup draws the five states.
- **When it is editable:**
  - the session is `expired`, closed either by its End passing or by **Close session** (author, 2026-12-05);
  - and responses are not yet releasing: there is no *Release responses from*, or it has not arrived.

  Otherwise *Edit* is disabled, with the reason as its tooltip.
- **What it allows:** until their own End, the reviewer saves, submits and recalls exactly as in a `ready` session, on every instrument they hold an included assignment in. Their surface reads as open, and its banner gives their date. No one else is affected: the session stays `expired`.
- **What it stores:** a nullable `reviewers.end_at` (DateTime, timezone-aware), with one migration. An extension belongs to the reviewer row, as invitations do. It is a per-run fact, not a setting, so no CSV carries it.

**Rejected:**
- **Reopening the session for everyone (`expired → ready`)** reverses the close and the release timing for all reviewers, to help one.
- **Storing the extension on the invitation.** A regenerate rotates the invitation's token, but the extension is about the person, not the link.
- **A bulk extension on the Invitations table.** The ask is per participant. A bulk form can come later on the same column.

## Semantics

- **The reviewer's effective end** is their `end_at`, capped at *Release responses from* when that is set: a release that starts ends every extension, even one saved before the operator moved the release earlier. With no release date, any time after the session's End is accepted (author, 2026-12-05).
- **A session closed by hand with no End** keeps no End (author's question, 2026-12-05). **Close session** writes no date: `expire_session` sets none, and the close time lives only in the `session.expired` audit event. A notional End is not written, because End feeds the accept gate, the `while_ongoing` window and the release-from fallback (`review_end`). The card shows End as `—` with *closed by hand 5 Dec, 14:32*, read from that event. A reviewer's new End is then compared with now, not with an End: an extension **reopens the session for that reviewer, with a deadline** (author, 2026-12-05).
- **Saving is refused** when:
  - the new time is not later than the session's End (or, with no End, than now), or not before *Release responses from* (when set);
  - the session is not `expired`, or is archived;
  - the release has started.

  Each refusal names its cause, and the edit form keeps what was typed.
- **Removing** clears `end_at`. The reviewer's next request is refused as in any closed session.
- **Revert to draft and archive keep extensions** (author, 2026-12-05). The extension applies again only when the session is `expired` once more, and only while its date is still later than the session's End and before release.
- **The write gate** (`spec/lifecycle.md` §4.1) gains one branch. A reviewer whose effective end is in the future may write while the session is `expired`. Instruments' `accepting_responses` is session-wide (§4), so the branch does not read it.
- **Visibility:** while their extension runs, the reviewer's own surface takes the `while_ongoing` window. Everyone else's view, and observers' and reviewees' views, follow the session, which stays closed.
- **Audit:**
  - `reviewer.end_extended` writes `changes` (`end_at` old → new) and refs the reviewer.
  - `reviewer.end_cleared` writes a `snapshot` of the removed date.
  - `invitation.resent` refs the invitation and the outbox row.
  - All three are registered in `EVENT_SCHEMAS`.
- **Resend invitation:**
  - **When available:** the reviewer has an invitation that has been sent, and the session is Activated or Closed. Otherwise it is disabled, with the reason.
  - **Linked sessions:** where the linked application sends its own email (the 23F email lock), it is not offered, as the table's *Send* is not.
  - **The link:** the reviewer's current link is reused, as *Send reminder* reuses it (`send_reminder`'s link rule). A link that was regenerated and never sent gets a fresh one, as there. The email uses the **invitation** template, not the reminder's.
  - **Outcome:** it writes one outbox row and `invitation.resent`, and the card's *Sent* updates.
  - **No Microsoft token:** it saves nothing and asks the operator to reload, as the table's *Send* does (`_mailer_or_refusal`).
- **The Invitations table:** an extended reviewer's Progress cell adds a small note, *until 8 Dec*, after the pill, while the extension runs.

## Judgment calls — decided

- **The column is `end_at` on `reviewers`,** not a side table: one optional date per reviewer, read on every write, needs no join.
- **Edit and Cancel are Secondary, Save is Primary, and *Remove extension* is Outline-amber** (`spec/ui_elements.md` §6). Removing is serious but recoverable, because the operator can set it again.
- **The edit is inline, not a modal.** It matches the drill-in's other per-reviewer actions and keeps the dates in view while choosing one.
- ***Resend invitation* reuses the current link** rather than minting a new one (`send_invitation` rotates the token). A resend should not break the link already in the reviewer's inbox.
- **The form's time zone is the session's**, as on Session Home's date fields (`datetime_field`).

## Blast radius (measured)

Taken 2026-12-05 at `f1f49add1`.

| What | Count | Command |
|---|---|---|
| Callers of the accept and ongoing checks | 17 | `grep -rn "session_accepts_responses(\|deadline_has_passed(\|is_ongoing(" app --include=*.py \| grep -v "def " \| wc -l` |
| Files on the reviewer write gate | 3 | `grep -rln "_write_refusal" app --include=*.py` |
| Specs naming the review's end or the gate | 5 | `grep -rln "review_end\|session_accepts_responses\|is_ongoing" spec` |
| Tests on the close and the gate | 12 | `grep -rln "session_accepts_responses\|observe_deadline\|deadline_has_passed" tests \| wc -l` |
| Tests on the drill-in | 8 | `grep -rln "invitations/reviewers/" tests \| wc -l` |
| Migrations (head `b8e4f0a3c5d9`) | 109 | `ls alembic/versions \| wc -l` |

## Status

**Closed 2026-12-05.** The ladder ran as planned:
1. Plan and mockup (#4378).
2. Scaffold (#4379).
3. The extension (#4380).
4. Resend invitation (#4381).
5. The reviewer side (#4382).
6. The close.

The author checked it in a browser on Azure before the close.

**Decisions confirmed at build** (author, 2026-12-05):
- A session closed by hand gains no notional End. An extension compares with now and reopens the session for that reviewer, with a deadline.
- An extension counts only while later than the session's End (`session_lifecycle.reviewer_end_applies`). One left over from an earlier run, before a later End, reopens nothing.

**Reads:** one cumulative `diff-reviewer` read at rung 5. Every finding was fixed in #4382:
- the reviewer re-read at the gate;
- `/me`'s status for an extended reviewer;
- a stale extension reopening a later run;
- the refusal notice naming the reviewer's own End;
- the `$deadline` release cap;
- `running_own_ends` moved into `app/web/views/`;
- *Resend*'s eligibility and its message;
- the archived reason.

**Codex** found four issues, each fixed with a test:
- the reviewer refreshed under the lock (#4380);
- the summary and its CSV for an extended reviewer;
- the banner's daylight-saving offset;
- the archived refusal mapped in `check_end` (#4382).

**Flagged at the close by `spec-writer`, left as shipped:**
- The responses-received email's `$deadline` still reads the session's End (`email_templates.py`). The invitation and reminder emails read the reviewer's own End.
- An End left over from an earlier run shows no extension and no *Remove extension* on the card, though the column keeps it.

The specs say both.

**Scope that moved:**
- **Bulk extension** became segment 20T (`guide/archive/segment_20T_invitations_bulk.md`).
- **The opposite direction**, ending a session early for one reviewer, became 20U (`guide/archive/segment_20U_reviewer_early_end.md`).

## PR ladder

1. **Plan** (this file), the mockup, a README row and a `guide/todo_master.md` entry. Prose only.
2. **Scaffold.** The Invitation card's new shape:
   - Invite, Sent and Last reminder on one line;
   - the four dates, read-only;
   - *Edit* beside End, enabled and disabled by the rule above but inert.

   Tests pin the line, the dates and the disabled reasons. It must not touch the model or the gate. This is a scaffold-first rung, for the author's browser check.
3. **The extension.**
   - Lands:
     - `reviewers.end_at` and its migration;
     - the service, which sets, refuses and removes, with the two audit events;
     - the routes behind *Save* and *Remove extension*;
     - the card's extended state.
   - Must not touch: the reviewer surface.
4. **Resend invitation.** The button after *Edit*, its route and service (the invitation template, the current link, the operator's mailer), `$deadline` reading the reviewer's own End, `invitation.resent`, and tests with the fake mailer. Must not touch: the write gate.
5. **The reviewer side.** The write gate's branch, the reviewer's `while_ongoing` window, the surface's banner date, and the Invitations table's *until* note. This is the last build rung, which takes the cumulative `diff-reviewer` read from rung 1's base.
6. **Close:** `spec-writer` over Doc impact, `close_check`, and the archive.

## Definition of done

- On an `expired` session before release, saving a later End on a reviewer's card lets that reviewer save and submit until it, and no other reviewer. `tests/integration/` pins both, and that the release start ends it.
- Saving is refused for each cause in Semantics, with the cause shown.
- Revert to draft and archive leave `reviewers.end_at` in place, and it applies again after the next close.
- *Resend invitation* sends one invitation email through the operator's mailer with the reviewer's current link and their own End as `$deadline`; tests use the fake mailer.
- `alembic upgrade head` and the full `downgrade base` round trip pass on Postgres (`ci-postgres`).
- `## Doc impact` section present and current
- `python3 tools/close_check.py 20S` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- None. How an extended reviewer is told was answered by the author on 2026-12-05: *Resend invitation* on the card.

## Out of scope

- **Extending before the session ends.** Requested only after End; a later segment could open it.
- **Bulk extension** from the Invitations table.
- **Scheduled email from the shared mailbox.** It is ready (author, 2026-12-05) but is separate work: 14G. *Resend invitation* sends as the operator, by hand.
- **Observers and reviewees:** only reviewers write, so only reviewers get an End.

## Doc impact

- `spec/lifecycle.md` — §4.1 the write gate's per-reviewer branch; §2.5 and the archive row: extensions survive revert and archive.
- `spec/reviewer-surface.md` — "Lifecycle gating": the extended reviewer's surface, banner and window.
- `spec/visibility_policy.md` — the `while_ongoing` window for a reviewer whose own End runs.
- `spec/operations_pages.md` — the Invitation card's line, dates and End edit; the Invitations table's *until* note.
- `spec/operator_button_audit.md` — Edit, Save, Cancel, Remove extension and Resend invitation on the drill-in.
- `spec/email_template_editor.md` — `$deadline` reads the reviewer's own End when they are extended.
- `spec/architecture.md` — `reviewers.end_at`, and the three audit events' envelopes.
