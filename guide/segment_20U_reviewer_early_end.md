# Segment 20U — Ending a session early for one reviewer

**Opened:** 2026-12-05 · **Theme:** an operator closes the session for one reviewer before the session's End, and the early end survives revert · **Related:** `guide/archive/segment_20S_reviewer_end.md` (one reviewer's extension), `guide/segment_20T_invitations_bulk.md` (bulk actions), `spec/lifecycle.md`

## Opportunity

Segment 20S lets an operator move one reviewer's End later, once the session has closed. The opposite is missing (author, 2026-12-05): taking one reviewer out of an open session before its End. Examples are a reviewer who withdrew, one who should not have been invited, or one whose review is done and should be frozen. Today the only tools are making the reviewer inactive, which removes them from the roster's assignments and changes what is generated, or closing the session for everyone.

## Decision

**A reviewer's early end: a second date beside the extension, set on the same Invitation card.**
- **What it stores:** a nullable `reviewers.ended_early_at` (DateTime, timezone-aware), with one migration that only adds the column. It is kept apart from 20S's `end_at` on purpose. If one column held both, the meaning of a stored date would flip when the session's End moves. For example, a reviewer extended to 8 Dec after a 5 Dec End would read as "ended early" once a revert moves the End to 20 Dec.
- **Where:** the End row's *Edit* on the drill-in's Invitation card. A date before the session's End is an early end, and a date after it is an extension (20S). Setting one clears the other for that reviewer. An early end reads as the session's End struck through beside *ended early 6 Dec, 14:00*, with *Edit* and *Remove early end*.
- **When it is editable:** the session is Activated or Closed, not archived, and responses are not yet releasing. A Closed session allows it too, so an operator can take someone out before a revert.
- **Revert keeps it** (author, 2026-12-05). A reviewer taken out stays out of the next run. The revert confirmation says so and offers a checkbox, unticked by default: *Also reopen the 3 reviewers ended early*. Ticked, the revert clears every `ended_early_at` in the same commit. Archive keeps it too.

**Rejected:**
- **One column for both directions.** The meaning flips when the End moves (above).
- **Clearing early ends on every revert.** It undoes a deliberate act without asking (author, 2026-12-05).
- **Tracking which run a date belongs to.** It is heavier than a second column, and an early end is meant to outlive a run.
- **Making the reviewer inactive instead.** That changes the roster and Generate's output, while an early end changes only when they may write.

## Semantics

- **When it applies:** whenever it is set and has passed, in an Activated or Closed session, whatever the session's End. Until then the reviewer writes as normal.
- **Saving is refused** when:
  - the time is not before the session's End (with no End, any time is allowed);
  - the time is in the past (a *Now* control fills in the current time);
  - the session is Draft or archived;
  - the release has started.

  Each refusal names its cause, as in 20S (`reviewer_end.MESSAGES`).
- **The write gate** (`spec/lifecycle.md` §4.1) gains one refusal. A reviewer whose early end has passed may not save, submit, recall or clear, even while the session is `ready`. Their surface reads as closed, with *Your review closed on 6 Dec, 14:00*, and `/me` shows Closed for them.
- **Visibility:** once their early end passes, the reviewer's own surface follows the session's after-close window. Everyone else is unaffected.
- **Progress and reminders:** a reviewer who was ended early keeps their progress state. *Send reminders* skips them, and the Invitations table's Progress cell notes *ended 6 Dec*.
- **Revert's checkbox** appears only when at least one reviewer is ended early. It is on every revert form: the Workflow card, the Instruments page and the roster lock card.
- **Audit:**
  - `reviewer.ended_early` writes `changes` (`ended_early_at` old → new) and refs the reviewer.
  - `reviewer.early_end_cleared` writes a `snapshot`, once per reviewer whether cleared on the card or by the revert's checkbox. The revert event carries `reason="reopen_ended_early"` and the count in `context`.
  - All are registered in `EVENT_SCHEMAS`.
- **Linked sessions:** no email is sent, so the email lock does not apply.

## Judgment calls — decided

- **One *Edit* for both directions.** The date the operator types says which one it is, and the card has one End row.
- **The checkbox is unticked by default.** Keeping a deliberate early end is the safe reading of a revert.

## Blast radius (measured)

Taken 2026-12-05 at `fb1d97652`.

| What | Count | Command |
|---|---|---|
| Callers of the accept, recall and own-End checks | 13 | `grep -rn "session_accepts_responses(\|recall_allowed(\|reviewer_end_open(" app --include=*.py \| grep -v "def " \| wc -l` |
| Templates posting a revert | 3 | `grep -rln "/revert" app/web/templates \| wc -l` |
| Tests naming revert | 68 | `grep -rln "revert" tests/integration \| wc -l` |
| Migrations (head `c4e2a9f7d1b3`) | 110 | `ls alembic/versions \| wc -l` |

## PR ladder

1. **Plan** (this file), its README row and `guide/todo_master.md` entry, and 20T's two bulk actions for early ends. Prose only.
2. **The early end:** the column and its migration, `reviewer_end.set_early_end` / `clear_early_end` with their refusals and events, the card's *Edit* reading the direction from the date, *Remove early end*, and the card's ended-early state. It must not touch the write gate.
3. **The reviewer side:** the write gate's refusal, the surface banner, `/me`, the reminders skip, and the table's *ended* note.
4. **Revert's checkbox:** on the three forms, the service flag, and the cleared events. This is the last build rung, which takes the cumulative `diff-reviewer` read from rung 1's base.
5. **Close:** `spec-writer` over Doc impact, `close_check`, and the archive.

## Definition of done

- In an Activated session, a reviewer whose early end has passed is refused on save, submit, recall and clear, and others are not. `tests/integration/` pins both.
- Revert keeps `ended_early_at`. With the checkbox ticked it clears every one and writes one `reviewer.early_end_cleared` each. Tests pin both.
- Setting an early end clears an extension, and the reverse.
- `alembic upgrade head` and the full `downgrade base` round trip pass on Postgres (`ci-postgres`).
- `## Doc impact` section present and current
- `python3 tools/close_check.py 20U` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- **A mockup first? (author)** The card's ended-early state and the revert checkbox could be drawn before rung 2, as 20S's were.

## Out of scope

- **Bulk early ends:** 20T's Bulk actions card (*End early*, *Remove early ends*), built after this segment.
- **An early end in Draft:** there is nothing to end yet.

## Doc impact

- `spec/lifecycle.md` — §4.1 the early-end refusal; §2.5 revert keeps early ends, and its reopen checkbox; the archive row.
- `spec/reviewer-surface.md` — "Lifecycle gating": the ended-early reviewer's surface and banner.
- `spec/visibility_policy.md` — the after-close window for a reviewer whose early end has passed.
- `spec/operations_pages.md` — the Invitation card's ended-early state and the table's *ended* note.
- `spec/operator_button_audit.md` — *Remove early end*, the *Now* control and the revert checkbox.
- `spec/architecture.md` — `reviewers.ended_early_at`, and the two audit events' envelopes.
