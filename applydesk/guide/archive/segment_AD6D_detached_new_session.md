# Segment AD6D — A detached gate sets up a new session

**Opened:** 2026-12-15 · **Theme:** a gate unlinked in Review Robin (*Detached*) can start over with a new Review Robin session, rather than only being concluded by hand · **Related:** `applydesk/guide/archive/segment_AD6_review_robin_handoff.md`, `applydesk/guide/todo_master.md` (rulings 29, 56, 58), `spec/handoffs.md`, `applydesk/spec/applications.md` ("The Evaluations page")

## Opportunity

- **A detached gate has one way out.** Unlinking a session in Review Robin leaves the gate *Detached*, and ruling 58 lets the operator only *Mark concluded*, keeping what was last pulled. The author's end-to-end check (2026-12-14, AD6 check 7) found the gap: a session unlinked by mistake, or one that had to be rebuilt, leaves the gate with no Review Robin session and no way to make one short of removing the gate and adding a new one, which loses its pairs, entries and settings.
- **Re-linking is not wanted** (author, 2026-12-14). The old session stays unlinked in Review Robin; the gate starts a new one.

## Decision

The author's ruling (2026-12-14), amending ruling 58:

- **A *Detached* gate's card offers *Set up in Review Robin* again**, beside *Mark concluded*. It makes a new draft session in Review Robin, exactly as a first set-up does, and the gate is *set up* again; the steps after it (send, re-send, pull, final pull) are the ordinary ones.
- **The code proposed is the gate's code with `-2`** (`<id>-g<n>-2`, then `-3` for a third session, and so on), shown in the card's code box and editable, as a first set-up's is. Review Robin refuses a code another of its sessions holds, the unlinked one included, so the default never collides with it.
- **Kept:** the gate's pairs, entries and settings, and its results already pulled, until the new session's final pull replaces them. The old session's transfers stay on record.
- **The unlinked session is left alone** in Review Robin: Apply Desk neither reads it nor discards it.

To build it, **each transfer carries the session round it belongs to** (`gate_transfer.session_round`, and `gate.rr_round` for the gate's current one, both starting at 1). An update names the transfer that created the *current* session's draft (§6a), and the card shows the current session's set-up and send. Today both read a gate's first transfer ever, which after a new set-up would be the old session's.

**Rejected:**
- **Deriving the round from timestamps** (transfers after `detached_at`): a new set-up clears the gate's step stamps, so the boundary would be lost on the next detach.
- **Re-linking the old session**: ruled out by the author, and Review Robin would have to accept a second link for an unlinked session.
- **Removing the gate and adding it again**: what operators do today, and it loses pairs, entries and the gate's key.

## Semantics

- **Which gates offer it:** *Detached* only. *Results in* (pulled, or concluded by hand) is final, so it does not.
- **The new set-up** clears the gate's step stamps (`sent_at` … `detached_at`) and sets `set_up_at`, increments `gate.rr_round`, and moves the gate to *set up*. Audited `gate.set_up`, with the round in `context`.
- **Pairs and settings unlock** until the new session opens, since the gate is no longer opened (ruling 29's lock follows the state; author, 2026-12-15).
- **Progress rows** (`gate_progress`) from the old session are cleared by the new set-up, so the card does not show the old session's counts against the new one.
- **Evaluators' access** (AD5) follows the state: between the new set-up and its send, the gate is outside its review window, so its evaluators cannot open its dossiers.
- **A pending transfer** of the old round (none should exist once detached) is expired at the new set-up, as `PENDING_FOR` does.
- **The code check** still compares with the other gates' current codes; a round's own earlier code is Review Robin's to refuse.

## Judgment calls — decided

- **A column, not a new transfer kind** (2026-12-15): `session_round` on every transfer keeps "latest set-up", "latest send" and "creator" one query each, filtered by round.

## Blast radius (measured)

Taken 2026-12-15 at `2bcf962f5`.

| What | Count | Command |
|---|---|---|
| Non-test modules reading `rr_state` or *detached* | 8 | `grep -rln "rr_state\|detached" applydesk --include=*.py \| grep -v tests \| grep -v alembic` |
| `rr_state` reads outside tests | 27 | `grep -rn "rr_state\b" applydesk --include=*.py \| grep -v tests \| wc -l` |
| Test files naming *detached* | 17 | `grep -rln "detached\|Detached" applydesk/tests \| wc -l` |
| Card script lines naming *Detached* | 5 | `grep -n "detached\|Detached" applydesk/templates/applydesk/operator/_rr_js.html` |

## Status

Closed 2026-12-16. The ladder ran as planned: the plan (#4475), the round (#4476), the card (#4477); the author's end-to-end check on a local host passed on 2026-12-16, its two copy fixes in #4478.
- **Decisions confirmed at build:** the new set-up is the next round's create, never an update; the gate takes the round only when Review Robin receives it, so a refused one leaves it *Detached*; a round only moves forward; the card reloads once the new session is made. Two differ from Semantics: the old stamps and progress clear when Review Robin's receipt is recorded, not at the press; the unlinked session's own pending transfer is expired at once, not after `PENDING_FOR`.
- **Reads.** One cumulative `diff-reviewer` read (`78246fab4..`, 2026-12-16): four findings, all fixed in rung 3 with tests (the unlinked session's own pending transfer now expired by the new set-up; a non-code refusal keeping the new code in the box; the sample stand-in knowing only a gate's first session; *Mark concluded*'s pending refusal naming any transfer). Codex found one on #4476, fixed there: *Mark concluded* is refused while a transfer awaits its answer. #4478 took its own read: nothing blocking, its two wording points taken.
- **From the browser check:** the *Detached* card's Link line and *Pull results* name both ways out, and *Last send* says *Sent (sample)* only for a sample (#4478).

## PR ladder

1. **Plan** (this file), its README row and the todo entry's pointer. Prose only.
2. **The round.** `gate.rr_round` and `gate_transfer.session_round` (model and migration, round-tripped on Postgres); `_creator`, `card` and `_latest` read the current round; a new set-up allowed from *detached*, clearing the stamps and the progress rows. Tests: the creator after a new set-up, the card's set-up and send, the refusals from every other state. Record rung 2's base SHA in its PR body for the cumulative read.
3. **The card.** *Set up in Review Robin* on a *Detached* card beside *Mark concluded*, the code box proposing `-2`, `-3`; the relay as for a first set-up. A browser test against the stub. **Last build rung:** `diff-reviewer` on the cumulative diff from rung 2's base.
4. **Close** after the author's browser check (set up, send, unlink in Review Robin, set up again, send, pull final results): `spec-writer`, Status compacted, the plan archived.

## Definition of done

- A *Detached* gate sets up a new session, proposed `<id>-g<n>-2`, and is *set up*; no other state offers it (tests).
- After it, a re-send names the new session's creating transfer, and the card shows the new set-up and send (tests).
- Pairs, entries, settings and pulled results are kept; progress rows are cleared (tests).
- `alembic upgrade head` and `downgrade base` pass on Postgres (`ci-postgres`).
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD6D` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `applydesk/guide/todo_master.md` entries deleted; plan moved to `applydesk/guide/archive/` + index row

## Open questions

- Answered (author, 2026-12-15): pairs are editable again after the new set-up, until the new session opens (ruling 29).
- Answered (author, 2026-12-15): the old session's progress rows are cleared at the new set-up.
- Answered (author, 2026-12-15): evaluators are outside the window between the new set-up and its send, as for a first set-up.

## Out of scope

- Re-linking an unlinked session: not wanted (author, 2026-12-14).
- Reading or discarding the old session in Review Robin: it is left alone.
- A *Results in* gate starting over.

## Doc impact

- `applydesk/spec/applications.md` — "The Evaluations page": *Set up in Review Robin* on a *Detached* card, the `-2` code, what is kept and cleared.
- `applydesk/spec/architecture.md` — `gate.rr_round`, `gate_transfer.session_round`, the migration; `rr_store`'s creator and card by round.
- `applydesk/guide/todo_master.md` — ruling 58 amended; the follow-up entry's pointer, then its deletion at close.
- `applydesk/README.md` — a row for this plan while open.
