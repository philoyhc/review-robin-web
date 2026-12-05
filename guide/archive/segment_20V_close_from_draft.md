# Segment 20V — Close a reverted session again, and say why Prepare failed

**Opened:** 2026-12-05 · **Theme:** a session reverted to Draft after it ran can return to Closed without reopening, and a failed Prepare names its error on the card · **Related:** `spec/lifecycle.md`, `spec/workflow_card.md`, `guide/archive/segment_20S_reviewer_end.md`

## Opportunity

The author reverted a Closed session to Draft, not expecting to use it for testing, and could not get it back (2026-12-05). Prepare refused it: the End had passed, and validation errors on a past End, since activating would close the session at once (`_check_session_end_passed`, segment 14E). The only way back is to move End into the future and Prepare, Activate and Close. That reopens the session for every reviewer, and the reminders and scheduled sends can fire in between.

The refusal was also hard to read. The Workflow card said "Prepare session failed at the Validate setup. Validation reported errors. The Validate page lists them." It took a second page to learn that the End had passed.

## Decision

**1. The failure line quotes the first validation error** (author, 2026-12-05). After a failed Prepare, the Workflow card's line reads the first error's own message, for example *End has passed: activating would close the session at once. Move it later, or clear it.* When there are more, it adds *N more on the Validate page*, linked. The message is re-read from the setup when the page renders, never carried in the URL (findings O7). With no error left, the generic sentence stays.

**2. *Close again* on a Draft session that has run before.**
- **Where:** the Workflow card in Draft, beside Prepare session. It is offered only when the session has been activated at least once (`review_sessions.activated_at` is set and survives revert), and is hidden otherwise.
- **What it does:** moves the session Draft → Closed (`expired`), as Close session does from Activated. Every response, invitation and reviewer's own End is kept, and instruments stay closed. No email is sent and no scheduled event runs.
- **What it checks first:**
  - Validation, without the past-End check. The past-End check is the reason Prepare refuses, and here the session is meant to close.
  - That no instrument's assignments are stale (`staleness_by_instrument`). Edits made in Draft that need a regenerate send the operator to Prepare.

  Any error refuses, and the line quotes it as in part 1.
- **Confirm:** one click. The operator can revert again.

**Rejected:**
- **Letting Prepare and Activate through with a past End.** The session would open for a moment and close, and the activation sends could fire.
- **Regenerating on *Close again*.** Generate's reconcile can drop responses. A session going straight back to Closed should keep exactly what it had.
- **Offering it on a session that never ran.** Closing a session no one could answer has no use, and it would look like a run that never happened.

## Semantics

- **The past End is not required.** A session reverted with its End still ahead can also close again. Its End then closes nothing, as with Close session.
- **Release dates** work as after any close. *Release responses from*, if passed, starts releasing on the next request (`spec/lifecycle.md` §8.3).
- **Audit:** `session.expired` with `context={"from": "draft"}` and no `reason`, so `_closed_by_hand_at` (20S) reads it as a close by hand.
- **Linked sessions:** a linked application owns its rosters, not the lifecycle, so the button is offered as Close session is.
- **The validated state:** a Validated session has passed validation, so its End is ahead. It uses Activate, and *Close again* is not offered there.

## Judgment calls — decided

- **`activated_at`, not the audit log, says the session has run.** It is stamped once on first activation and revert leaves it, so it needs no migration.
- ***Close again* is offered only when the review's end has passed, or there is none** (author, 2026-12-05). This replaces Semantics' "the past End is not required": with an End ahead, Prepare and Activate run the session as usual. The route refuses with `end_ahead`.
- ***Close again* warns first when closing would start a release at once** (author, 2026-12-05): a browser confirm when *Release responses from* has passed and *until* has not. Otherwise it is one click.
- **Both parts in one segment** (author, 2026-12-05). They answer the same stuck session, and part 1 is the message part 2's refusals use.

## Blast radius (measured)

Taken 2026-12-05 at `fb1d97652`.

| What | Count | Command |
|---|---|---|
| Callers of `expire_session` | 1 | `grep -rn "expire_session(" app --include=*.py \| grep -v "def " \| wc -l` |
| Validation rules gated on status | 1 | `grep -rn "status not in (" app/services/validation \| wc -l` |
| Callers of `parse_super_failure` | 6 | `grep -rn "parse_super_failure(" app --include=*.py \| grep -v "def " \| wc -l` |
| Tests naming the close route | 13 | `grep -rln "workflow/close" tests \| wc -l` |

## Status

**Closed 2026-12-05.** The ladder ran as planned: plan (#4383, shared with 20U and 20T), the inline error (#4384), *Close again* (#4385), and the close.

**Intended vs done:**
- **Part 1, the inline error:** as planned.
- **Part 2, *Close again*:**
  - **Where it lives:** `app/services/close_again.py`, not `lifecycle.close_from_draft`, because it reads validation and validation imports the lifecycle module. `lifecycle.close_locked` is the body shared with `expire_session`.
  - **Stale check:** the `instruments.stale_generated` validation warning counts as blocking. The plan named a separate `staleness_by_instrument` call; validation already runs that once.
  - **Two rulings at build changed its Semantics** (see Judgment calls). It is offered only when the review's end has passed or there is none (`end_ahead` otherwise), and it warns first when closing would start a release.

**Reads:** one `diff-reviewer` read, cumulative from `a812e15da` over rungs 2 and 3.
- It found no bugs, and four minor findings, all fixed:
  - its own refusal code, `close_again_blocked`, so the fallback and "N more" no longer point at the Validate page;
  - a stale-assignments test that proves the stale rule blocks;
  - the docstring and spec button lists;
  - a misplaced `noqa`.
- It raised the instant release, which became the warn-first ruling.

`spec-writer` at close wrote `spec/lifecycle.md` §2.8, the Workflow card's *Close again* rows and failure line, and button audit row #284. It flagged the per-state button table's *Visible total* as approximate for *Close again*, which is noted there.

## PR ladder

1. **Plan** (this file), its README row and `guide/todo_master.md` entry, queued first. Prose only.
2. **The inline error** (part 1): `_with_first_validation_error` in `app/web/views/_workflow_card.py`, the card's line, a test on a past End, and `spec/workflow_card.md`. Already built (`3e4449471`), held until this plan merges.
3. ***Close again*** (part 2): `lifecycle.close_from_draft`, the past-End-free validation and the staleness check, its route, the button and its visibility, and tests. This is the last build rung, which takes the cumulative `diff-reviewer` read from rung 1's base.
4. **Close:** `spec-writer` over Doc impact, `close_check`, and the archive.

## Definition of done

- A failed Prepare on a past End shows that error's message on the card. `tests/integration/test_workflow_super_button.py` pins it.
- On a Draft session with `activated_at` set and a past End, *Close again* lands it in `expired` with its responses intact. It is refused when assignments are stale, and hidden on a session that never ran. `tests/integration/` pins all three.
- `## Doc impact` section present and current
- `python3 tools/close_check.py 20V` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- **The button's label:** *Close again* (author, 2026-12-05).

## Out of scope

- **Undoing a revert for a session that never closed** (Activated → Draft → Activated without Prepare). It is not asked for, and Prepare covers it while the End is ahead.

## Doc impact

- `spec/lifecycle.md` — the Draft → Closed transition, its guards, and its audit event.
- `spec/workflow_card.md` — the failure line's first error, and *Close again* in Draft.
- `spec/operator_button_audit.md` — *Close again* on the Workflow card.
