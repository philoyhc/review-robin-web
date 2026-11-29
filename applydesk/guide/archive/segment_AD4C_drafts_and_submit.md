# Segment AD4C — Drafts and submit

**Opened:** 2026-11-29 · **Theme:** the application page becomes a form an applicant saves and submits, its answers stored and checked on the server against the version they answer · **Related:** `applydesk/guide/ad4_series.md`, `applydesk/guide/archive/segment_AD4A_user_lobby.md`, `applydesk/guide/segment_AD4B_form_as_published.md`, `applydesk/spec/applications.md` ("The lobbies and the applicant's application")

## Opportunity

- **No one can apply.** `/me/exercises/<id>` shows a disabled *Start an application* button ("Applying is not built yet"). The application page shows disabled *Save draft* and *Submit* buttons and read-only answers. `routes_me.py` has no POST route.
- **Answers are derived, never stored.** `sample_data.answers` and `extract._form_answer` seed them per application, and no table holds an answer. Extract, Dossiers' rules and the applicant's page all read these stand-ins.
- **`/me` answers only on a local run or for the super-admin** (`gate.placeholders_only`), so no real applicant reaches it.
- **Four pages print "Not set"** for an exercise made with *New exercise*, because they read the sample-only fields `opens` and `application_stage_ends`. The four are Home's *Applications close …* line (`timeline.py`), the `{closes}` email placeholder (`workflow.py`), the draft's "Applications closed on …" (`me/application.html`) and Admin's exercise table. They were found by the cold read on #4296 and folded in here (author, 2026-11-29).

## Decision

- **Answers are stored on the application** as a new JSON column, `application.answers`. It maps a question's key (`q<n>`) to its value: text for a single value, a list for *Choose any* and *Select people*.
  - A new `application.revision` guards saves: a save from an older page is refused, as the operator pages do.
  - The answers are read and written whole with their application.
- **One service, `applydesk/submissions.py`**, does the moves. Each is audited.
  - **`start`** makes a draft on the current form version (`form_store.current_version`). It reuses the applicant's open draft if they have one.
  - **`save`** keeps the answers as typed, checking only shape and the text caps.
  - **`submit`** checks every answer against its version's rules (see Semantics) and moves the draft to *submitted*.
  - Each move first checks who may apply (`eligibility.may_apply`) and that the form is open.
- **The page is drawn on the server** from the version's cards. Each input is named by its key, inside a `<form>` that posts to `/me/…/applications/<id>` with `gate.same_site`. *Select people* gets a typeahead route over its pool, as Panels' does (AD2Y).
- **`/me` opens to every signed-in person.** The User Lobby, exercise and application routes drop `placeholders_only`, because `participant.may_see` and `owns` already scope them. The dossier page keeps the gate until AD5 pairs evaluators with dossiers.
- **The readers of stored answers.** Extract, the applicant's page and Dossiers' form conditions read the stored answer first, and the sample's stand-in only for an application that has none.
- **The four "Not set" readers** read the form's window from the timeline instead: the Form's close, else its stage's end, through `stages.window`. The same goes for Admin's *Opens*.

**Rejected:**
- **An `application_answer` table, one row per question.** Answers are always read and written whole with their application, and never queried across applications by value. JSON holds them in one row, as `form_version.frozen` holds its cards.
- **Reusing the Form preview's JS renderer** (`_form_draw.html`). Its inputs have no names and live outside any `<form>`, so it would need a client-side submit path. A server-drawn form posts as it is and reads without script.
- **Checking the per-person maximum at submit.** That is AD4D's, together with the dossier written at submit, and it must be race-safe.

## Semantics

- **The window.** A save or submit is refused unless the form is *Open* (`workflow.form_state`, the operator's *Open form* / *Close form*). Once a set close time (`form_closes_at`, else the stage's end) has passed, it is refused too. Before *Open form*, *Start an application* is not offered.
- **Who may apply** is checked on every move, not only at start. A removed invitee's draft can no longer be saved or submitted, but stays theirs to read.
- **Version.** A draft started on version *n* answers *n*. If the form is published again as *n+1* while the draft is open, the next save moves the draft to *n+1*. Answers carry over by key, and a question *n+1* dropped loses its answer.
- **Submit's checks**, from the version's cards:
  - required means not blank;
  - text: its min and max length;
  - integer and decimal: a number within min and max, on the step;
  - choose-one list: one of the options; choose-any list: each value one of them;
  - *Select people*: between min and max distinct people, each in the question's pool. A panel's pool means a live member. The institution means an address the directory finds as one account.

  A failed submit keeps the answers as a draft and lists each error by question. Nothing is submitted.
- **Photo** is AD4E's. Until then a photo question shows "Photo upload comes later", and its *required* is not enforced.
- **Section, page break and *Title and Description*** cards are shown as headings and text, never as inputs.
- **A submitted application** reads as before, from its stored answers, with *Withdraw* left for AD4D.
- **Unknown keys** in a post are ignored. A value for a question the version does not hold is not stored.

## Judgment calls — decided

- **One open draft per applicant per exercise.** *Start* reuses it, so a double click makes one draft (2026-11-29).
- **Draft saves are audited** (`application.saved`), with counts only and no answers in the event (2026-11-29).
- **The window is the operator's state plus a set close time.** An open time does not open the form by itself, as Home's *Open form* has done since AD2C (2026-11-29).

## Blast radius (measured)

Taken 2026-11-29 at `63ff3a0`.

| What | Count | Command |
|---|---|---|
| `/me` routes | 4 | `grep -n "@router" applydesk/routes_me.py \| wc -l` |
| Non-test readers of the sample-only dates (sample rows aside) | 11 lines | `grep -rn "application_stage_ends\|\.opens\b" applydesk --include=*.py --include=*.html \| grep -v /tests/ \| grep -v "sample_data.py:[12][0-9][0-9]:" \| wc -l` |
| Non-test readers of derived answers | 8 lines | `grep -rn "sample_data.answers\|form_answers(" applydesk --include=*.py \| grep -v /tests/ \| wc -l` |
| Non-test uses of the `/me` gate | 5 lines | `grep -rn "placeholders_only" applydesk --include=*.py \| grep -v /tests/ \| wc -l` |
| Test files naming `/me` | 24 | `grep -rln "/me\b\|/me/" applydesk/tests \| wc -l` |

## Status

Closed 2026-11-29 (#4297 plan, #4298, #4299, #4300, then the author's refinements #4301 and #4302). The author's browser check passed, together with AD4B's.

- **The ladder held** (rungs 2–4). The four "Not set" readers rode with rung 3, as planned.
- **As built:**
  - The window's close time is read from the stored stage row (`form_closes_at`, else `ends_at`). There is none before Process is first saved. It is checked to the minute, so "…, 23:59" holds all of 23:59. `stages.form_window` drives only the text shown.
  - A save or a submit reads the application `FOR UPDATE`. A start takes the person's row `FOR NO KEY UPDATE`, so two clicks make one draft.
  - A stale page is redrawn from what is saved.
  - *Save draft* is `formnovalidate`.
  - The typeahead answers only someone who may see the exercise and for whom *Start* is offered. It searches only the pools the published form's questions name, and for the institution only the directory's people.
  - `/` and `/operator` land anyone signed in on `/me`.
  - A start reason (`start_refusal`) words the exercise page.
  - An untitled application reads *Untitled application* in the lobby.
- **The author's refinements** (browser check, 2026-11-29):
  - Publishing needs neither an exercise code nor a description. A blank code shows as the exercise ID (Details, Lobby, Archive, Admin).
  - *Switch to …* lands on `/me` and on `/operator`.
  - The form takes two columns of three, *Select people* is a pill box, long answers grow, and a choose-one has *Clear*.
  - The User Lobby's revamp is noted as AD4H.
- **Reads.** One cumulative `diff-reviewer` read at rung 4 (base `128e7569f`) found 12 points, acted on except two, which are left as noted:
  - Extract opens one session per application;
  - `sample_data.answers` imports up into `applications`.

  Codex found 3 points on #4298 (the two races, and Decimal on a huge number) and 6 on #4300:
  - the landing route;
  - *Save draft*'s browser checks;
  - case folding for lists;
  - clearing a choice;
  - the typeahead on a reverted exercise;
  - the empty lobby link.

  All were fixed.
- **Spec pass:** `applications.md`, `architecture.md` and `permissions.md` written for what shipped. Its flags are adjudicated: the Archive now shows the ID too, and an unused helper was removed in #4302. The others confirm the code.



1. **Plan** (this file), its README row, and the series' AD4C row. Prose only.
2. **The store and the service.**
   - `application.answers` and `application.revision` (model and migration).
   - `submissions.py`: `start`, `save` and `submit` with their checks, plus the audit events registered.
   - Tests over each check, the window, eligibility and the version move.
   - Must not touch: any page.
3. **The readers.**
   - Extract, the applicant's page and Dossiers' form conditions read stored answers first.
   - The four "Not set" readers read the form's window.
   - Must not touch: `/me`'s routes.
4. **The pages.**
   - *Start an application*.
   - The server-drawn form with *Save draft* and *Submit* and their errors.
   - The *Select people* typeahead route.
   - `/me` opened to signed-in people, the dossier page aside.
   - **Last build rung:** `diff-reviewer` on the cumulative diff from rung 2's base.
5. **Close** (after the author's browser check, together with AD4B's): `spec-writer` on the specs below, Status compacted, and the plan archived.

## Definition of done

- A signed-in person admitted by *Who may apply* starts a draft, saves it, and submits it while the form is open. Each move is stored and audited (tests).
- A submit that breaks a version rule is refused and lists the error. A closed form, a passed close time or someone not admitted is refused on the server (tests).
- Extract and the applicant's page show a stored answer, not the stand-in (tests).
- An exercise made with *New exercise* shows its form's close on Home's timeline, in `{closes}`, and on Admin, never "Not set" (tests).
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD4C` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- None were open.

## Out of scope

- The dossier written at submit, the per-person maximum, and *Withdraw* (AD4D). The photo answer (AD4E). Pre-filled answers on a later Form (AD4F, AD4G).
- Mail on submit (*receipt*, AD7).
- Opening the form automatically at its open time: Home's *Open form* stays the switch.

## Doc impact

- `applydesk/spec/applications.md` — the applicant's draft and submit, the window, the checks, stored answers, `/me` open to signed-in people, and the form's close read from the timeline.
- `applydesk/spec/architecture.md` — `submissions.py`; `application.answers` and `application.revision`; the audit events.
- `applydesk/spec/permissions.md` — who reaches `/me` and who may save or submit.
- `applydesk/guide/ad4_series.md` — the AD4C row (at plan and close).
- `applydesk/README.md` — the plan's row.
