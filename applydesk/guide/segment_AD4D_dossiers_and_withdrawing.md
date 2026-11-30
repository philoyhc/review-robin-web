# Segment AD4D — Dossiers from submissions, and withdrawing

**Opened:** 2026-11-30 · **Theme:** a submitted application makes its dossier, the Form's *Max dossiers per person* holds, an applicant may withdraw and an operator may return an application to draft until a gate holding its dossier completes · **Related:** `applydesk/guide/ad4_series.md`, `applydesk/guide/archive/segment_AD4C_drafts_and_submit.md`, `applydesk/spec/applications.md` ("The lobbies and the applicant's application")

## Opportunity

- **A submission makes no dossier.** `submissions.submit` moves the draft to *submitted* and stops; its docstring leaves the dossier to AD4D. Only the samples' applications have dossiers (`dossiers.record_samples`), so a real applicant's submission reaches no gate, Dossiers row or Extract line.
- **The per-person maximum is shown, never held.** `me_lobby` offers *Start* while a person's live applications are fewer than *Max dossiers per person*, but `submissions` never checks it. Two quick submits, or a draft finished after another was submitted, pass it.
- **No one can withdraw.** The application page's *Withdraw* is disabled ("Withdrawing is not built yet"). Its limit is already computed (`workflow.withdrawal_closed_by`, rulings 45 and 49).
- **No one can return an application to draft.** Dossiers' per-row *Return to draft* is disabled ("Returning to draft is not built yet"), with the same limit (`redraft_closed`, ruling 49).

## Decision

- **A submission writes its dossier at submit** (series ruling, 2026-11-28). With the Form the first stage, `submit` creates a `Dossier` for the application in the same transaction, with a fresh public ID (`dossiers._fresh_id`), audited. A draft has none (ruling 32).
- **The maximum is checked on the server at submit, race-safe.** It counts the person's submitted, not withdrawn, applications in the exercise. *Submit* refuses the one over it, after taking the person's row `FOR NO KEY UPDATE` as `start` does, so two submits are serialized. *Start* is refused at the maximum too, with its own `start_refusal` key, so the exercise page and the lobby say why.
- ***Withdraw*** (rulings 45 and 49): a submitted application may be withdrawn until a gate holding its dossier has *Results in*. The server checks the same rule the page shows (`workflow.closed_by`). It records `withdrawn_at` and an optional reason (`withdraw_reason`, up to 500 characters), is audited, and frees a place (G4). The button is Outline-amber with a confirm (`spec/ui_elements.md` §6).
- ***Return to draft*** (rulings 45 and 49; author, 2026-11-30: part of this segment): an operator returns a submitted application to draft, per row on Dossiers and for the ticked rows, under the same limit as withdrawing. The applicant may then edit and submit it again while the form is open. Audited, with an optional reason, Outline-amber with a confirm.
- **A withdrawn application's dossier is kept**, not retired: Dossiers shows it as *Withdrawn*, and a rule skips it as today (`rules.py`). It is never reopened; while the form is open the person may start a new application (series ruling).

**Rejected:**
- **Retiring a withdrawn dossier.** Dossiers and Extract already read a withdrawn one as such, and a gate already sent keeps its pairs; retiring would hide a record the operator still needs.
- **Counting drafts toward the maximum.** A person holds one draft at a time (AD4C), and a draft is not yet a dossier; counting it would block a person who means to replace a withdrawn application.
- **A unique constraint for the maximum.** The limit is a number the operator sets, not one; a row lock on the person serializes their submits without a schema change.

## Semantics

- **Which submissions make a dossier.** One whose Form is the first item. A Form after *Create dossiers* writes to the dossier made for the person, which is AD4F's; until then such a submission makes none, and says nothing about it (it is not reachable: AD4F's entry rule admits no one yet).
- **The count.** Submitted applications of the person in the exercise, `withdrawn_at` empty. The one being submitted counts once it passes. The maximum read is the exercise's `dossiers_per_person` at submit time; lowering it below what a person holds refuses only their next submit.
- **Order of checks at submit.** Who may apply and the window (AD4C), then the answers, then the maximum. A refusal for the maximum keeps the answers as a draft, as a failed answer check does.
- **Withdraw.**
  - Only the applicant's own submitted application; a draft is not withdrawn (it is simply left), a withdrawn one stays so.
  - Allowed while no gate holding its dossier has *Results in*, whatever the form's window.
  - The reason is trimmed and capped at 500 characters; blank is allowed.
  - A stale page (the application already withdrawn, or the limit passed since it loaded) is refused and redrawn with the reason.
- **What withdrawing changes elsewhere.** The lobby's pill turns *Withdrawn* and *Start* comes back if the form is open (already so in `me_lobby`). Dossiers, Extract and rules read the state as they do for the samples.

- ***Return to draft*.**
  - Only a submitted application, while no gate holding its dossier has *Results in*; a withdrawn one is not returned.
  - Its dossier is kept, linked, and reused when the application is submitted again, so its ID and any pairs in an unsent gate stand. While the application is a draft, the dossier is read as a draft's (ruling 32): rules skip it and gates not yet sent leave it out.
  - It no longer counts toward the maximum; submitting it again counts it again, under the same check.
  - Refused while the person holds another draft in the exercise (one draft at a time, AD4C); the row says why.
  - After the form's close the applicant cannot submit again: the confirm says so, and the operator may still return it.
  - For the ticked rows, each is checked on its own; the refused ones are named and the rest are returned.

## Judgment calls — decided

- **The maximum is checked at submit and at start**, never at save (2026-11-30): a draft is not a dossier.
- **The reason is optional** (2026-11-30): asking for one would make withdrawing harder than applying.

## Blast radius (measured)

Taken 2026-11-30 at `3b813d9`.

| What | Count | Command |
|---|---|---|
| Callers of `submissions.submit` / `start` | 2 (`routes_me.py`) | `grep -rn "submissions.submit(\|submissions\.start(" applydesk --include=*.py \| grep -v tests` |
| Modules constructing a `Dossier` | 4 (`stages`, `rules`, `dossiers`, `models`) | `grep -rln "Dossier(" applydesk --include=*.py \| grep -v tests` |
| Non-test files reading the per-person maximum | 8 | `grep -rln "per_person\|dossiers_per_person" applydesk --include=*.py \| grep -v tests` |
| Non-test files naming withdrawal | 15 | `grep -rln -i "withdraw" applydesk --include=*.py --include=*.html \| grep -v tests` |
| Test files calling `submissions` | 4 | `grep -rln "submissions\." applydesk/tests --include=*.py` |
| Spec lines naming withdrawal | 16 (`applications.md`) | `grep -c -i "withdraw" applydesk/spec/applications.md` |

## Status

Open. Plan merged (#4327); the cumulative read's base is `f3d62cf`.
- Rung 2 (2026-11-30): `dossiers.for_application` mints the dossier at submit where the Form is the first stage (`dossiers.form_first`), audited as `dossier.created`; one already held is kept for rung 5.
- Rung 3 (2026-11-30): `submissions.held` counts the person's submitted applications. `start` refuses at the maximum unless a draft is there to continue (`start_refusal`'s `at_most`, worded on the exercise page). `submit` takes the person's row lock, then refuses past the maximum after the answers pass; the route commits the save, so the draft keeps them. As built, the one-draft rule already keeps a person from holding two drafts, so the maximum is crossed only when it is lowered or an application returns to draft (rung 5). The tests cover that path; the lock serializes a person's submits rather than a concurrency test proving it.
- Rung 4 (2026-11-30): `submissions.withdraw`, under the application's row lock, refuses another's, a draft, one already withdrawn (`not_submitted`), and one whose dossier a gate holds with *Results in* (`gone_to_gate`, `workflow.withdrawal_closed_by`). It ignores the form's window. The reason is optional, its whitespace collapsed and kept to 500 characters, and audited as `application.withdrawn` in the `reason` slot. The page's confirm is a `<details>` whose summary is the Outline-amber *Withdraw*, opening an optional reason and *Withdraw application*, with no script. A stale send is refused with 409 and redrawn.
- Rung 5 (2026-11-30): `submissions.return_to_draft` (and `return_many` for the ticked rows, each in its own savepoint) applies withdrawal's limit, refuses one not submitted, and refuses while the applicant holds another draft (`has_draft`). It clears `submitted_at`, raises the revision so an open page is stale, and is audited as `application.returned_to_draft`. The dossier row is kept and reused at the next submit, and `applications.from_row` shows a draft with no Dossier ID. Dossiers' row and ticked buttons post `/dossiers/redraft`. Their prompt is the confirm, takes the optional reason, and warns when applications are closed; the refused rows are named.
- Cold read of rungs 2–5 (`f3d62cf..9bfecda`, 2026-11-30): nine findings, none blocking.
  - Fixed:
    - `return_to_draft` takes the applicant's row lock before the application's, as `submit` does;
    - withdraw refuses an exercise off /me;
    - `return_many` holds the exercise's lock and refuses an archived one inside the transaction;
    - the route answers a lost race with 409;
    - `closed_by` is worked out once for the ticked rows;
    - Extract and the routes' refusals are tested.
  - Left: no concurrency test (as rung 3 says); the lobby hides *Start* at the maximum without words of its own; a sample exercise whose Process was never saved mints no dossier; the spec lines, at the close.

## PR ladder

1. **Plan** (this file), its README row and the series' AD4D row. Prose only.
2. **The dossier at submit.** `submissions.submit` creates the dossier; the audit event registered; tests that a submit makes exactly one, a draft none, and Dossiers and Extract show it. Must not touch: the maximum, withdrawing, any page. Record rung 2's base SHA in its PR body for the cumulative read.
3. **The maximum.** The count at submit under the person's lock, the refusal kept as a draft with its message; `start_refusal`'s new key and the exercise page's and lobby's words. Tests: at, under and over the maximum; a withdrawn one freeing a place; two submits racing (Postgres in `ci-postgres`). Must not touch: withdrawing.
4. **Withdraw.** The service move and its audit event; the POST route with `gate.same_site`; the page's Outline-amber button, confirm and optional reason; a stale page refused. Must not touch: Dossiers.
5. **Return to draft.** The service move and its audit event, the dossier kept and reused at the next submit; the operator route under the exercise's lock; Dossiers' per-row button and the ticked rows' bulk action, each with its confirm and reason. **Last build rung:** `diff-reviewer` on the cumulative diff from rung 2's base.
6. **Close** after the author's browser check: `spec-writer` on the specs below, Status compacted, the plan archived.

## Definition of done

- A submitted application has exactly one dossier, shown on Dossiers and in Extract; a draft has none (tests).
- A submit over *Max dossiers per person* is refused on the server and kept as a draft; a withdrawn application frees its place; two racing submits make no more than the maximum (tests, `ci-postgres`).
- An applicant withdraws a submitted application until a gate holding its dossier has *Results in*, and is refused after; the move is audited (tests).
- An operator returns a submitted application to draft, per row and for the ticked rows, under the same limit; submitted again, it keeps its dossier (tests).
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD4D` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- Answered (author, 2026-11-30): the operator's *Return to draft* — an application's, not a stage's — is part of this segment (rung 5).

## Out of scope

- A Form after *Create dossiers* writing to the dossier made for the person, and choosing among several: AD4F.
- The applicant's emails on submitting or withdrawing (receipt): AD7.

## Doc impact

- `applydesk/spec/applications.md` — "The lobbies and the applicant's application": the dossier written at submit, the maximum enforced at submit and at start, *Withdraw* and its limit; the "Not built here" line goes. Dossiers: *Return to draft*, per row and ticked.
- `applydesk/spec/architecture.md` — `submissions` holding the dossier, the maximum, withdrawing and returning to draft; the new audit events.
- `applydesk/guide/ad4_series.md` — the AD4D row's plan pointer, then its archive pointer (at close).
- `applydesk/README.md` — a row for this plan while open.
