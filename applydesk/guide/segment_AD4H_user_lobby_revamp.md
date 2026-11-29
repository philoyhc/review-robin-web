# Segment AD4H — The User Lobby, revamped

**Opened:** 2026-11-29 · **Theme:** `/me` as one table of the exercises a person takes part in: the exercise, its current stage, and their part in it · **Related:** `applydesk/guide/ad4_series.md`, `applydesk/guide/archive/segment_AD4A_user_lobby.md`, `spec/reviewer-surface.md` ("Dashboard (`/me`)"), `applydesk/spec/applications.md` ("The lobbies and the applicant's application"), mock-ups in `applydesk/docs/me_lobby/`

## Opportunity

- **`/me` is three lists of links**, not a lobby. *My applications*, *Open to me* and *Dossiers I am asked to evaluate* are each a card of `<p>` lines (`applydesk/templates/applydesk/me/home.html`). An exercise the person has applied to shows twice.
- **An open call shows to everyone.** *Open to me* lists every exercise whose Form admits *Anyone signed in*, so once Apply Desk is deployed every person in the institution would see every open call on `/me`. Review Robin's lobby can list every session a person touches because its participants are named at setup; Apply Desk's open calls name no one.
- **The author asked for a lobby after Review Robin's** (2026-11-29), taken before AD4D (same day, overriding the series' "AD4H after AD4D").

## Decision

- **One card, one table, a row per exercise the person takes part in** (author, 2026-11-29). Mock-up v1 in `applydesk/docs/me_lobby/` is the approved shape.
- **Who has a row** (author, 2026-11-29):
  - a person invited to apply: on the invite list, or holding a dossier made by Create dossiers;
  - a person who has started or submitted an application there.
  An open call is not listed until the person starts an application; they reach it by the link its organizers send. An evaluator's row waits on AD5 (see Out of scope).
- **Three columns:**
  - **Exercise**: its name, linking `/me/exercises/<id>`.
  - **Current stage**: the stage's name, with a muted line under it giving its state and date (*open · closes 15 Jan 2027*). The full timeline stays on the exercise page, since an exercise has several stages, each with its own window (author, 2026-11-29).
  - **My participation**: a pill per form the person answers, each linking where it acts. The label is the form's own title, numbered when the person has more than one (*Nomination form 1*, *Nomination form 2*). The state follows the label inside the pill, and the pill's tone shows it: *Start*, *Draft*, *Submitted*, *Not open yet*, *Closed*.
- **The next numbered form is offered** while the form is open, the person has no draft, and their applications are fewer than the Form's *Max dossiers per person* (`candidates.per_person`) (author, 2026-11-29).
- **The empty state says what lists an exercise** (invited, started, or asked to evaluate) and points an open call's applicant to its organizers' link.
- **The rows are computed in a view module**, `applydesk/me_lobby.py`, as `applydesk/lobby.py` is for the Operator Lobby; the template draws them and decides nothing.

**Rejected:**
- **Review Robin's columns** (Start, End, Timezone, Session status; mock-ups A–C). One window per session suits Review Robin; an exercise has a window per stage, which only the timeline shows well.
- **Listing open calls to everyone signed in** (today's *Open to me*): the whole institution would see them.
- **Role pills under the exercise's name**: *My participation* already says what the person does there.

## Semantics

- **Current stage** (as rung 4 settled it, author 2026-11-29). The stage under way, in bold, with *Closes <day>*. Before the first stage or in a gap between two, the next stage, with *Opens <day>*. After the last, the last, with *Closed <day>*. The form's stage is judged by the form's own open and close, not its stage's. An exercise with no dated stage reads its form's stage, else *Not started*, with no line. Once the exercise is Closed, *Closed*, with no line.
- **The form pill's target.** A draft or a submitted application links its page. *Start* (and the offered next form) links the exercise page, where *Start an application* posts; the lobby itself posts nothing.
- **States, in order of a pill's life.** *Not open yet*: the form is Draft or its open time has not come. *Start*: it is open and the person has no application, or may make another. *Draft*, *Submitted*: the application's state. *Closed*: invited, never started, and the form closed.
- **Numbering.** By the order the applications were started, the offered next one last. One form means no number.
- **A person no longer admitted** (invitation removed, entry retired) keeps their row while they hold an application there; without one, the row goes.
- **Order.** Newest-created exercise first, so a row never moves under an operator's edit (Review Robin's rule).

## Judgment calls — decided

- **The module is `me_lobby.py`**, not an addition to `participant.py`: `participant` decides who sees what, the view decides how a row reads (2026-11-29).
- **No sorting or filter controls**, as Review Robin's lobby has none (2026-11-29).
- **On a phone each row stacks**, its cells labelled, rather than scrolling sideways (mock-up v1, phone) (2026-11-29).
- **The lobby offers the next form before AD4D enforces the maximum** (author, 2026-11-29). AD4D adds the server's check at start and submit; until then the offer reads the same setting.

## Blast radius (measured)

Taken 2026-11-29 at `0055c85`.

| What | Count | Command |
|---|---|---|
| Templates drawing `/me` | 1 (`me/home.html`) | `grep -rln "me/home.html" applydesk --include=*.py` |
| Callers of `participant.lobby` | 2 (`routes_me.py`, `test_eligibility.py`) | `grep -rn "participant.lobby(" applydesk --include=*.py` |
| Test files requesting `/applydesk/me` | 8 | `grep -rln '"/applydesk/me"' applydesk/tests --include=*.py` |
| Tests asserting the old cards' text | 2 (`test_apply_pages.py`, `test_eligibility.py`) | `grep -rn "Untitled application\|Open to me" applydesk/tests --include=*.py` |
| Specs naming the lobby's cards | 3 (`applications.md`, `architecture.md`, `permissions.md`) | `grep -rln "Open to me\|My applications" applydesk/spec` |

## Status

Open. Rungs 1–3 merged (#4304, #4305, #4306); rung 4, the author's iteration, in review.

Rung 4 (author, 2026-11-29, after the browser check): *Current stage* is the stage under way in bold with *Closes <day>*; before the first or in a gap between two, the next stage with *Opens <day>*; after the last, the last with *Closed <day>*. The form's stage reads the form's own open and close. This replaces the line's form state (*open · closes …*, *applications closed*) and *Not started* for a dated exercise. The Exercise column is narrower.

Decisions confirmed at build (2026-11-29):
- **Not open yet is the form never opened on Home** (`workflow.form_state` Draft), or no published form. An open time still ahead does not hold it shut: Home's *Open form* is the switch, as the server's `submissions.is_open` (AD4C). The Semantics' "or its open time has not come" is superseded (the cold read).
- ~~The form stage's line reads `submissions.is_open`~~: superseded by rung 4's *Opens* / *Closes* line.
- **An exercise with no dated stage** reads its form's stage, else *Not started*, with no line. The form's stage is known by its number, not its name.
- **A withdrawn application keeps its pill**, numbered, and frees its place for the offered next form (series ruling, G4).
- Pills take the chips' colors (`chip-<tone>`); *Start* is outlined. *Closed* takes the form's Closed tone, *Not open yet* the muted one.
- The lobby's *Current stage* follows the exercise page's timeline, so its today is `clock.FROZEN`'s until AD2G; the pills (`submissions.start_refusal`) read the wall clock.

Reads: one `diff-reviewer` read of rungs 2–3 (`4f03115..`), 11 findings; fixed the four above, the test that could not fail, and the duplicated sort and colors; copy (*Applications opens 1 Dec 2026*, the close's time) left for the author's browser check; per-row reads noted for later. Rung 4 took its own read (it reopened `app` code after the first): one finding, a form whose window is narrower than its stage, fixed by judging the form's stage on the form's window.

## PR ladder

1. **This plan**, with the mock-ups (prose and images).
2. **Scaffold.** `me/home.html` becomes the one card and table: three headings, the phone stacking, the pills' CSS and the new empty state. Rows come from today's `lobby` data; *Current stage* is *—*, and each application is a pill. The old cards go, and tests move to the table's markers. Must not touch who has a row.
3. **The rows.** `applydesk/me_lobby.py` builds each row: who has one (open calls dropped unless started), the current stage and its line, and the pills with their labels, numbers, states, targets and the offered next form. Unit tests for each Semantics bullet; the route passes rows. *Last build rung*: `diff-reviewer` reads rungs 2–3 together.
4. **Author iteration** after the browser check, if any (layout and copy only).
5. **Close.**

## Definition of done

- `/me` is one `.card` with one table of three columns, a row per exercise as Decision says (`applydesk/tests/test_me_lobby.py`).
- An open call is not listed for someone who has not started there, and is listed once they have (tests).
- Each pill state, the numbering and the offered next form have a test.
- The empty state shows for a person with no row.
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD4H` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- Answered (author, 2026-11-29): the stage keeps its line (mock-up E over E′); evaluator rows wait; the next numbered form is offered.
- **Where does an organizer find the link to send for an open call?** Home or the Emails page could show it. It does not block this segment; the author decides whether it joins this plan.

## Out of scope

- **Evaluator rows** (a pill per gate the person's panel serves, e.g. *Peer review*): AD5, with the dossier list they open (author, 2026-11-29).
- **Enforcing *Max dossiers per person*** on the server at start and submit: AD4D.
- A notice banner (`?notice=`) as Review Robin's: no Apply Desk page redirects to `/me` with a reason yet.
- The exercise page and the application page: unchanged.

## Doc impact

- `applydesk/spec/applications.md` — "The User Lobby" rewritten for the table: who has a row, the columns, current stage, the pills, the offered next form, order, the empty state, the phone layout.
- `applydesk/spec/architecture.md` — a row for `applydesk/me_lobby.py`; `participant.py`'s row no longer names the cards.
- `applydesk/spec/permissions.md` — who sees an exercise on `/me` (an open call only once started), where it names *Open to me*.
- `applydesk/guide/ad4_series.md` — AD4H's row points to this plan, then to the archive; the order line says AD4H before AD4D (author, 2026-11-29).
- `applydesk/README.md` — a row for this plan while open, removed at close; a row for `applydesk/docs/me_lobby/`.
