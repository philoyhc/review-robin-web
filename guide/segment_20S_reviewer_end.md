# Segment 20S — A reviewer's own End

**Opened:** 2026-12-05 · **Theme:** an operator extends one reviewer past the session's End, before responses are released · **Related:** `spec/lifecycle.md`, `spec/reviewer-surface.md`, `spec/operations_pages.md`, `guide/segment_20S_reviewer_end_mockup.html` (the mockup, approved 2026-12-05)

## Opportunity

When a session's End passes, every reviewer stops at once (`observe_deadline` moves the session `ready → expired` and every instrument stops accepting). A reviewer who was ill, travelling or locked out has no way back short of reverting the whole session to draft, which reopens setup and puts everyone else back in. Operators asked for a per-reviewer extension (author, 2026-12-05): change one participant's End once the session has ended, while responses have not been released.

The Invitation card on the per-reviewer drill-in (Invitations › reviewer) is the natural place: it is already the page for one reviewer, and it carries no dates today.

## Decision

**A reviewer's own End, set on their Invitation card.**
- **Where:** the drill-in's Invitation card.
  - **The current facts** go on one line: Invite, Sent, Last reminder.
  - **Below them**, the session's four dates, read-only: **Start**, **End**, **Release responses from** and **Release responses until**.
  - **End carries an Edit.** It opens an inline form, with a datetime input and *Save* and *Cancel*.
  - **An extended End** reads as the session's date struck through beside the reviewer's own date, with *Edit* and *Remove extension*.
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
- **Saving is refused** when:
  - the new time is not later than the session's End, or not before *Release responses from* (when set);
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
  - Both are registered in `EVENT_SCHEMAS`.
- **The Invitations table:** an extended reviewer's Progress cell adds a small note, *until 8 Dec*, after the pill, while the extension runs.

## Judgment calls — decided

- **The column is `end_at` on `reviewers`,** not a side table: one optional date per reviewer, read on every write, needs no join.
- **Edit and Cancel are Secondary, Save is Primary, and *Remove extension* is Outline-amber** (`spec/ui_elements.md` §6). Removing is serious but recoverable, because the operator can set it again.
- **The edit is inline, not a modal.** It matches the drill-in's other per-reviewer actions and keeps the dates in view while choosing one.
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
4. **The reviewer side.** The write gate's branch, the reviewer's `while_ongoing` window, the surface's banner date, and the Invitations table's *until* note. This is the last build rung, which takes the cumulative `diff-reviewer` read from rung 1's base.
5. **Close:** `spec-writer` over Doc impact, `close_check`, and the archive.

## Definition of done

- On an `expired` session before release, saving a later End on a reviewer's card lets that reviewer save and submit until it, and no other reviewer. `tests/integration/` pins both, and that the release start ends it.
- Saving is refused for each cause in Semantics, with the cause shown.
- Revert to draft and archive leave `reviewers.end_at` in place, and it applies again after the next close.
- `alembic upgrade head` and the full `downgrade base` round trip pass on Postgres (`ci-postgres`).
- `## Doc impact` section present and current
- `python3 tools/close_check.py 20S` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- **Telling the reviewer.** Review Robin sends no email unattended (14G), and an extension is not a reminder. Is the operator's own message enough, or should the card offer *Send reminder* once extended? The author decides at rung 3.

## Out of scope

- **Extending before the session ends.** Requested only after End; a later segment could open it.
- **Bulk extension** from the Invitations table.
- **Observers and reviewees:** only reviewers write, so only reviewers get an End.

## Doc impact

- `spec/lifecycle.md` — §4.1 the write gate's per-reviewer branch; §2.5 and the archive row: extensions survive revert and archive.
- `spec/reviewer-surface.md` — "Lifecycle gating": the extended reviewer's surface, banner and window.
- `spec/visibility_policy.md` — the `while_ongoing` window for a reviewer whose own End runs.
- `spec/operations_pages.md` — the Invitation card's line, dates and End edit; the Invitations table's *until* note.
- `spec/operator_button_audit.md` — Edit, Save, Cancel and Remove extension on the drill-in.
- `spec/architecture.md` — `reviewers.end_at`, and the two audit events' envelopes.
