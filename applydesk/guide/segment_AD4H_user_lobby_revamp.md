# Segment AD4H — The User Lobby, revamped

**Opened:** 2026-11-29 · **Theme:** `/me` as one table of the person's exercises, after Review Robin's User Lobby · **Related:** `applydesk/guide/ad4_series.md`, `applydesk/guide/archive/segment_AD4A_user_lobby.md`, `spec/reviewer-surface.md` ("Dashboard (`/me`)"), `applydesk/spec/applications.md` ("The lobbies and the applicant's application")

## Opportunity

- **`/me` is three lists of links**, not a lobby. *My applications*, *Open to me* and *Dossiers I am asked to evaluate* are each a card of `<p>` lines (`applydesk/templates/applydesk/me/home.html`). An exercise the person has applied to shows twice: its application under *My applications* and the exercise under *Open to me*.
- **What a person needs to know is missing**: when applications open and close, in which zone, and whether the form takes answers now. The exercise page shows these; the lobby shows only *Applications open* or *closed*.
- **Review Robin's User Lobby already answers this** for a participant (`spec/reviewer-surface.md`, "Dashboard (`/me`)"): one card, one table, a row per session with the roles on it, its dates, its status and the person's progress. The author asked for Apply Desk's to follow it (2026-11-29), and to take it before AD4D (2026-11-29, overriding the series' "AD4H after AD4D").

## Decision

- **One card, one table, a row per exercise** the person touches: an exercise *Open to me* admits them to, or one they hold an application in (`participant.lobby`, unchanged in what it admits). The two lists merge on the exercise's ID, so each exercise is one row.
- **Six columns, after Review Robin's:**
  - **Exercise**: its name, linking the exercise's `/me` page, with the person's roles as pills on the line below (see Semantics).
  - **Opens** and **Closes**: the form's window (`stages.form_window`), as `pill-count` chips; *Closes* turns red once passed; *—* when unset.
  - **Timezone**: the exercise's zone (`sample_data.timezone`) as a compact GMT offset, the full name on hover, as Review Robin's.
  - **Status**: one pill from a fixed vocabulary, *Not open yet* / *Open* / *Closed* / *Results*, from the form's state, its window and released results (see Semantics).
  - **My application**: each of the person's applications there as its state chip, linking its page; *Not started* otherwise.
- **The empty state is Review Robin's card**, worded for Apply Desk: signed in as the address, nothing here yet, ask the person running it.
- **The row shape is computed in a view module**, `applydesk/me_lobby.py`, as `applydesk/lobby.py` is for the Operator Lobby: the template draws rows and decides nothing.

**Rejected:**
- **Keeping three cards and adding dates to each.** The duplication stays, and a person with one application still reads three cards to learn one thing.
- **A table per role** (applicant, evaluator). Review Robin rejected it for the same reason it is rejected here: a row is an exercise, and the roles are pills on it.

## Semantics

- **Roles.** *Applicant* on every row the person may apply to or has applied in. *Invited* where an invitation admits them, and *Dossier held* where a Create dossiers entry does, as today's chips say. *Evaluator* waits on AD5's pairing: no row carries it until then, and the column set does not change when it comes.
- **Status vocabulary.** *Not open yet*: the form is Draft, or its open time has not come. *Open*: the form takes answers now (`submissions.is_open`). *Closed*: it does not, and nothing is released to the person. *Results*: an outcome is released to applicants and the person has an application there (`stages.released_results`). One rule for every row, as Review Robin's *Session status* is.
- **Order.** Newest-created first, so a row never moves under an operator's edit (Review Robin's rule). Rows with an open draft are not pinned to the top; that would be a second rule for one table.
- **Several applications in one exercise** (once AD4D lets a person submit again): one chip each, oldest first, in the one cell.
- **An exercise that left `/me`** (archived, deleted, or no longer admitting the person with no application there) has no row, as today.
- **An application with no title** reads *Untitled application* in its chip's link label.

## Judgment calls — decided

- **The module is `me_lobby.py`**, not an addition to `participant.py`: `participant` decides who sees what, the view decides how a row reads (2026-11-29).
- **No sorting or filter controls.** Review Robin's User Lobby has none; a person holds a handful of exercises (2026-11-29).

## Blast radius (measured)

Taken 2026-11-29 at `0055c85`.

| What | Count | Command |
|---|---|---|
| Templates drawing `/me` | 1 (`me/home.html`) | `grep -rln "me/home.html" applydesk --include=*.py` |
| Callers of `participant.lobby` | 2 (`routes_me.py`, `test_eligibility.py`) | `grep -rn "participant.lobby(" applydesk --include=*.py` |
| Test files requesting `/applydesk/me` | 8 | `grep -rln '"/applydesk/me"' applydesk/tests --include=*.py` |
| Tests asserting the old card text | 2 (`test_apply_pages.py`, `test_eligibility.py`) | `grep -rn "Untitled application\|Open to me" applydesk/tests --include=*.py` |
| Specs naming the lobby's cards | 3 (`applications.md`, `architecture.md`, `permissions.md`) | `grep -rln "Open to me\|My applications" applydesk/spec` |

## PR ladder

1. **This plan** (prose).
2. **Scaffold.** `me/home.html` becomes the one card and table, with the six headings, the empty state's card and the role pills' CSS; the rows are drawn from today's `lobby` pairs with the new columns' cells as *—*. The old three cards go. Tests move to the table's markers. Must not touch `participant.py`'s admission rules.
3. **The rows.** `applydesk/me_lobby.py` builds each row: the merge, roles, Opens, Closes, Timezone, Status and the application chips; unit tests per Semantics bullet; the route passes rows. *Last build rung*: `diff-reviewer` reads rungs 2–3 together.
4. **Author iteration** after the browser check, if any (layout and copy only).
5. **Close.**

## Definition of done

- `/me` is one `.card` with one table, a row per exercise, six columns as Decision says.
- An exercise the person applied to and may apply to is one row (`applydesk/tests/test_me_lobby.py`).
- Each Status label and each role pill has a test.
- The empty state shows for a person with no row.
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD4H` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- **The *Status* vocabulary**: *Results* or Review Robin's *Available* for a closed exercise with something to read? The author decides at the scaffold's browser check.
- **Evaluator rows before AD5**: none (this plan), or a row per exercise where the person sits on a panel, with nothing to open yet? The author decides.

## Out of scope

- The evaluator's dossier list itself: AD5 (`applydesk/guide/ad4_series.md`, "Outside the series").
- A notice banner (`?notice=`) as Review Robin's: no Apply Desk page redirects to `/me` with a reason yet.
- The exercise page and the application page: unchanged.

## Doc impact

- `applydesk/spec/applications.md` — "The User Lobby" rewritten for the table: rows, columns, roles, status vocabulary, order, empty state.
- `applydesk/spec/architecture.md` — a row for `applydesk/me_lobby.py`; `participant.py`'s row no longer names the cards.
- `applydesk/spec/permissions.md` — the lobby's wording where it names *Open to me* and *My applications*.
- `applydesk/guide/ad4_series.md` — AD4H's row points to this plan, then to the archive; the order line says AD4H before AD4D (author, 2026-11-29).
- `applydesk/README.md` — a row for this plan while open; removed at close.
