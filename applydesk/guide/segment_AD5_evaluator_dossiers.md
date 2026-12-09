# Segment AD5 — Evaluators open their dossiers

**Opened:** 2026-12-09 · **Theme:** an evaluator paired at a gate opens the dossiers they are asked to review, on Apply Desk, from Review Robin's `ProfileLink` or their `/me` exercise page, and no others · **Related:** `applydesk/guide/todo_master.md` (rulings 5, 6, 9, 25, 27, 42, 79; the MVP roadmap's AD5 row), `applydesk/guide/segment_AD6_review_robin_handoff.md`, `applydesk/docs/data_and_visibility_model.md`

## Opportunity

- **Evaluators cannot open a dossier.** The `/me` dossier page, and its photo route, sit behind the placeholders' gate (`gate.placeholders_only`). Deployed, only the super-admin passes it, so every `ProfileLink` a real gate sends to Review Robin answers 404 for its evaluators (`applydesk/routes_me.py`, "until AD5 pairs evaluators with dossiers").
- **Nothing checks the pairing.** Locally, anyone signed in opens any dossier. Ruling 9 says a reviewer opens only the dossiers of the applications they are asked to review; operators open every one.
- **No way in from Apply Desk.** An evaluator's `/me` shows an exercise only to applicants (`participant.may_see`), so an evaluator never sees the exercise, or which dossiers are theirs.
- **No trail.** Nobody can tell who read a dossier (the roadmap's AD5 row: "the dossier with its access check, audit and blind redaction").

## Decision

- **A dossier opens to its exercise's operators, and to an evaluator paired with it at a gate in its window.**
  - *Paired*: the gate's pairs as the gate holds them (`stages.assignments`, stored pairs once reconciled), matched by email against the signed-in identity's UPN, mail and email, casefolded. These are the pairs sent to Review Robin as `reviewers.csv` and `relationships.csv`, so who Review Robin sends to a dossier is who opens it.
  - *In its window* (author, 2026-12-09): from the gate's send until its results are in, i.e. the gate's state is *sent*, *opened*, *closed* or *detached*. Before it is sent, or once its results are in or it is concluded, it answers 404. An outcome opening it again is AD2V's (ruling 79).
  - The placeholders' gate comes off both routes. An operator who operates the exercise passes as before ("View as evaluators see it").
- **One reader, `applydesk/evaluators.py`**, answers "which dossiers may this identity open in this exercise, and at which gates". The dossier route, its photo route and the `/me` exercise page all ask it, so they cannot disagree.
- **Each evaluator's view is audited**: `dossier.viewed`, the dossier and the gates that admitted it, written by the page as it renders. An operator's view is not (they open every dossier, ruling 9).
- **A way in on `/me`** (author, 2026-12-09): the exercise's `/me` page gains a *Dossiers to review* card for a paired evaluator, a list per gate of the dossiers they may open now, each by its Dossier ID and, outside a blind exercise, the applicant's name. `participant.may_see` admits a paired evaluator, and the User Lobby lists the exercise for them.
- **Blind stays as it is.** A blind exercise's dossier already redacts the applicant's name and identifiers and shows only *Shown to evaluators* answers (rulings 5, 6). A confidential gate leaves its evaluators' dossier unchanged (ruling 42).

**Rejected:**
- **Matching by `Person` row.** A pair's evaluator may be a pending person while the signed-in evaluator is already bound to another row (`pairs._person_ids`), so an ID match could miss them. Email is what Review Robin itself matches on.
- **Opening a dossier whenever paired.** Simpler, but it leaves applications readable long after their gate ended; ruling 79's window is the reason.
- **A per-view token in `ProfileLink`.** A link that grants access by itself can be forwarded; the signed-in identity is the check.

## Semantics

- **Several gates.** A dossier paired with the evaluator at any gate in its window opens; the audit names every such gate.
- **A sample gate** (seeded state, pairs filled in memory) follows the same rule, so the local samples can be walked as an evaluator.
- **Draft.** A dossier whose application is a draft again (returned or redrafted) answers 404 on the page as it already does on its photo route.
- **Archived or closed exercise.** The `/me` rule stands: off `/me`, 404 (`participant.on_me`).
- **No identity email.** An identity with no UPN, mail or email matches no pair.
- **Hand-made dossiers** (*Create dossiers*) have no `/me` page and stay operator-only (author, 2026-12-09); their `ProfileLink` 404s, recorded below.

## Judgment calls — decided

- **Audit on render, not on first view** (2026-12-09): one row per page view; deduplication can come later if the table grows.
- **The list card shows the dossiers open now**, not every pair ever made: a gate out of its window drops off.

## Blast radius (measured)

Taken 2026-12-09 at `a88b1a2`.

| What | Count | Command |
|---|---|---|
| Non-test files naming the `/me` dossier | 3 | `grep -rln "applydesk_me_dossier\|/me/exercises/.*/dossiers" applydesk --include=*.py --include=*.html \| grep -v tests` |
| Test files naming a dossier route | 21 | `grep -rln "applydesk_me_dossier\|/dossiers/" applydesk/tests` |
| Non-test uses of `placeholders_only` | 5 | `grep -rn "placeholders_only" applydesk --include=*.py \| grep -v tests` |
| Non-test callers of `participant.may_see` | 4 | `grep -rn "may_see(" applydesk --include=*.py \| grep -v tests` |
| `applications.md` lines on the placeholders' gate for the dossier | 2 | `grep -c "placeholders' gate\|evaluators are paired" applydesk/spec/applications.md` |

## Status

Open; the cumulative read's base is `76f05b7`.
- Rung 3's scaffold showed on a local run only; rung 4 replaced it with the evaluator's card and dropped the placeholders' gate entirely (`gate.placeholders_only`, `gate.reaches_placeholders` and `participant_pages` had no caller left).
- A paired evaluator is admitted on the `/me` exercise route itself, not through `participant.may_see`, so they reach the page and its card but not the Form's start or the people search, which stay AD4A's.
- **The cumulative read** (one `diff-reviewer` pass, `76f05b7..7262c1b`, 2026-12-09) found no path to a dossier, picture or name for anyone neither operating nor paired. It found 10 lesser items. Fixed in rung 4:
  - the Lobby's pill counted a dossier once per gate, so it now counts distinct dossiers;
  - the audit write and the Lobby's count moved into `applydesk/evaluators.py` (`record_view`, `counts`);
  - `dossier.viewed` names the matched address (`by`), so a row names its reader with no person bound;
  - `addresses` uses `people.email_key`;
  - dead code and comments from the placeholders' gate were removed;
  - a photo test that passed regardless was dropped (`applydesk/tests/test_photo_read.py` covers the real case), and a UPN and mail match test was added.

  Noted, not built:
  - the Lobby runs `reviewing` across every live exercise, about 60 ms locally at today's scale (an early exit when no pair names the address would cut it);
  - no test has a paired evaluator fetch a shown photo, nor a gate whose pairs are filled rather than stored (every sample's are stored).

## PR ladder

1. **Plan** (this file), its README row and the roadmap row's pointer. Prose only.
2. **Access.** `applydesk/evaluators.py`; the `/me` dossier and its photo route admit operators and paired evaluators in the window, the placeholders' gate off them; a draft's page answers 404; `dossier.viewed` audited (registered). Tests: allowed, refused unpaired, before send and after results in, operator always, photo the same, blind unchanged. Record rung 2's base SHA in its PR body for the cumulative read.
3. **Scaffold the way in.** The `/me` exercise page's *Dossiers to review* card, static: its copy and layout, no rows. Must not touch the access rule.
4. **Wire the way in.** The card lists each gate's dossiers open now; `participant.may_see` admits a paired evaluator; the User Lobby lists the exercise. **Last build rung:** `diff-reviewer` on the cumulative diff from rung 2's base.
5. **Close** after the author's browser check (an evaluator's `/me`, a dossier from Review Robin's link, a refused one): `spec-writer`, Status compacted, the plan archived.

## Definition of done

- A paired evaluator opens their dossier and its shown photos in the gate's window, and is refused outside it or unpaired (tests).
- An operator of the exercise opens every application dossier (tests).
- Each evaluator view writes `dossier.viewed` (tests).
- A paired evaluator's `/me` exercise page lists their dossiers per gate, and the User Lobby lists the exercise (tests).
- `applydesk/spec/applications.md` says who opens the `/me` dossier and when, and describes the *Dossiers to review* card.
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD5` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `applydesk/guide/todo_master.md` entries deleted; plan moved to `applydesk/guide/archive/` + index row

## Open questions

- ~~When a paired evaluator may open a dossier~~: from send until results in (author, 2026-12-09).
- ~~Ruling 25's freeze at send~~: deferred (author, 2026-12-09); the live test runs its gates after the form closes, so answers do not change under evaluators. With AD2V.
- ~~A way in beyond `ProfileLink`~~: the `/me` exercise page's card (author, 2026-12-09).
- ~~Hand-made dossiers' evaluator page~~: not now (author, 2026-12-09).

## Out of scope

- **Ruling 25's frozen version**: deferred to AD2V, recorded in `applydesk/guide/todo_master.md`.
- **Ruling 79's gate × panel views and outcome reopening**: AD2V.
- **Hand-made dossiers on `/me`**: their `ProfileLink` 404s; recorded in `applydesk/guide/todo_master.md`.
- **The AD1G follow-up** (a panel used twice in one gate, or a max above its panel's size, not flagged): Process validation, off this segment's surface; it stays in `applydesk/guide/todo_master.md`.

## Doc impact

- `applydesk/spec/applications.md` — the `/me` dossier: who opens it (operators; paired evaluators from send to results in), the placeholders' gate gone, the audit; the `/me` exercise page's *Dossiers to review* card and the User Lobby row for an evaluator.
- `applydesk/spec/architecture.md` — `applydesk/evaluators.py` in the module map; `dossier.viewed` in the audit events.
- `applydesk/docs/data_and_visibility_model.md` — which dossiers an evaluator opens, and when, as built; its line that Review Robin always receives the Dossier ID corrected (blind or confidential only).
- `applydesk/spec/permissions.md` — the dossier page's access as built, in place of the placeholders' gate (added at the cumulative read).
- `applydesk/guide/todo_master.md` — the AD5 row's pointer and, at close, its entry; ruling 25's freeze and hand-made dossiers' `/me` page recorded as follow-ups.
- `applydesk/README.md` — this plan's row, and at close its move to the archive.
