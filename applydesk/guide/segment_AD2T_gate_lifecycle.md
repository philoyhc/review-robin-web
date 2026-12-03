# Segment AD2T — Gate lifecycle and transfer

**Opened:** 2026-12-03 · **Theme:** a gate's life in Review Robin kept in the database: its state with when each step happened, a record of each transfer and what it sent, and progress counted from what a pull reports · **Related:** `applydesk/guide/ad2_series.md` (AD2T), rulings 24, 29, 48, 55–58 and 80 (`applydesk/guide/todo_master.md`), AD-32 (`applydesk/guide/ad2_deferred_findings.md`)

## Opportunity

- **A gate's state is canned** (AD-32). `workflow._GATES` fixes each sample gate's state and line per exercise ("Sent", "3 of 5 reviewed"). An ordinary exercise's gate can never be sent. *Opened* is inferred from the line being non-empty, yet it decides what may be edited (`locks`), whether pairs reconcile (`pairs`) and whether Extract has the gate's file.
- **Progress is text.** `progress_of` turns "3 of 5" into each evaluator's share of their pairs, so a gate's evaluators always finish at the same rate, and the numbers contradict the pairs and cells the gate now stores.
- **Every step on the Review Robin card lives in the tab** (ruling 55). *Set up*, *Send rosters*, *Re-send*, *Pull results*, *Invite* and *Remind* are kept in `sessionStorage` (`_rr_js.html`, 343 lines). Process and Evaluations read that store back. Another tab loses them, and nothing records what was sent.
- **Nothing is frozen at send.** AD2P stopped reconciling an opened gate, but what the gate sent is not kept, so "changed since sent" is a digest held in the tab.

## Decision

- **The gate's Review Robin state is stored** on `gate`: `rr_state`, one of *set up*, *sent*, *opened*, *closed*, *detached* and *results in*, or none, each step with its own timestamp. *Not ready* and *Ready* stay derived (`gate_readiness`, AD-33): they are Apply Desk's view, not Review Robin's.
- **A transfer is a row** (`gate_transfer`): its kind (*set up*, *send*, *re-send*), the sender's `transfer_id`, the session's name and code, who made it and when, the receipt (status, `session_home_url`), and **what it sent**: the bundle's digest and its four files (`handoff.KINDS`: reviewers, reviewees, relationships, settings) as text, so a change to settings alone is explained too. The latest send is the gate's frozen copy; "changed since sent" compares digests on the server.
- **Progress is counted.** A pull stores each evaluator's pairs and how many are done (`gate_progress`). The gate's line ("18 of 27 reviewed") is computed from those rows, never stored as text.
- **Review Robin's side stays simulated until AD6**, now on the server, amending ruling 55 (open question 1). An adapter (`applydesk/review_robin.py`) answers set-up, send, re-send and pull. The simulated adapter applies `spec/handoffs.md`'s refusals and answers a pull from the sample's seeded report. A session it never seeded stays *sent*, unopened, until AD6 makes the real calls.
- **The card's steps are server POSTs**, each audited and guarded by the gate's state: *Set up*, *Send rosters*, *Re-send*, *Pull results* and *Pull final results* (ruling 57), and *Mark concluded* for a detached gate (ruling 58). The tab's three stores go, and Process and Evaluations read the stored state.
- **Rejected: keep the steps in the tab and store only the samples' states.** The canned table would simply move into a seed. An ordinary exercise still could not send. The adapter seam is what AD6 needs anyway.
- **Rejected: freeze by copying `pair` rows into a snapshot table.** The files are what Review Robin received. Keeping them as text holds the exact bundle, needs no second pair model, and AD2P already stops reconciling an opened gate.

## Semantics

- **States and their moves** (rulings 24, 29, 48, 57, 58, 80):
  - none → *set up* (Set up) → *sent* (Send rosters). A gate may also be sent without setting up first.
  - *sent* → *opened* and *opened* → *closed* or *detached*: what a pull reports.
  - *closed* → *results in*: by *Pull final results*.
  - *detached* → *results in*: by *Mark concluded*.
  - *opened* → *sent*: when a pull reports that the session was reverted to draft (ruling 48).
- **Opened** (ruling 29) means *opened*, *closed*, *detached* or *results in*. `workflow.gate_opened` reads it from the stored state, so `locks`, `pairs` and `extract` change no code.
- **Re-send** is offered only while *set up* or *sent*. It is refused, nothing having changed, when the digest, name and code all match the latest send. Each re-send is a new transfer row; earlier ones stay.
- **A taken session code** is refused as `session_code_conflict` against every other gate's latest set-up or send, case-insensitively (ruling 56).
- **A pull** is how a gate learns its state: *Pull results* is offered from *sent* on, so a sent gate can find it has opened, and a reverted one that it has reopened (ruling 57: before the session closes it reads state and progress only). It moves `rr_state` to what Review Robin reports and replaces the gate's `gate_progress` rows. It is refused for a gate never sent, *detached*, or *results in*.
- **Concurrency:** each step locks the gate row `FOR UPDATE` and carries the page's `rr_revision`, so two tabs cannot both send.
- **Withdrawal** (ruling 49) still ends when a gate holding the dossier completes: `locks` reads *results in* from the stored state.

## Judgment calls — decided

- `rr_state` holds Review Robin's states only; readiness stays derived and is never stored, so it cannot go stale.
- The bundle's files are stored as `Text`, not `JSON`. They are CSV as sent, and no column type is Postgres-specific.
- **Re-send follows a send** (2026-12-03, rung 4): after a set-up, the draft's first update is *Send rosters*, so *Re-send* is offered only once the gate is *sent*. This narrows Semantics' "while *set up* or *sent*".
- *Invite* and *Remind* stay in the tab until AD7. They send no email, and storing a record of an email that was never sent would claim something false. (Open question 3.)

## Blast radius (measured)

Taken 2026-12-03 at `7cbb499`.

| What | Count | Command |
|---|---|---|
| `gate_sent(` / `gate_state(` / `gate_opened(` calls outside tests | 11 / 5 / 9 | `grep -rn "gate_sent(\|gate_state(\|gate_opened(" applydesk --include=*.py \| grep -v /tests/` |
| Modules calling them | 6 | `locks.py`, `pairs.py`, `workflow.py`, `extract.py`, `home_ops.py`, `routes_operator.py` |
| `_GATES` readers outside tests; test files naming it | 4 (2 modules); 9 | `grep -rn "_GATES" applydesk --include=*.py` |
| `progress_of(` calls | 2 | `grep -rn "progress_of(" applydesk --include=*.py` |
| Templates on the card or its store | 5 | `grep -rln "_rr_js\|rr-data\|ev-rr" applydesk/templates` |
| Templates reading `applydesk-rr*` from `sessionStorage` | 3 | `_rr_js.html`, `_process.html`, `_evaluations.html` |
| Test files on the card or its store | 11 | `grep -rln "applydesk-rr\|_rr_js\|data-rr-" applydesk/tests` |
| Specs naming gate states or transfers | 3 | `grep -rln "gate_state\|SENT_STATES\|Results in\|Detached\|transfer" applydesk/spec applydesk/docs` |

## Status

- **Rung 2 (2026-12-03):** the tables, `review_robin.pull` and `rr_store.seed_samples`. The adapter keeps its own copy of the sample's states until rung 3 deletes `workflow._GATES`. *Sent* with a line is stored as *opened*. Each evaluator's progress is counted from the stored pairs. The samples get no seeded transfers, because nothing was sent through Apply Desk. Lines change in rung 3 where the canned text disagreed with the pairs (AD-32). Cumulative read base: `5006730`.
- **Rung 3 (2026-12-03):** `gate_sent` and `progress_of` read `rr_store.kept`; `_GATES` is gone. The line counts pairs, not dossiers: "100 of 100 reviewed" becomes "2,980 of 2,980 reviewed", and k7mfr3pq8z's Gate 1 reads "2 of 4", its 4 pairs (AD-32). *Set up* reads as not sent until rung 4 shows it. `gate_opened` keeps its signature, so `locks`, `pairs` and `extract` are unchanged; `process_save` never read `_GATES`. The fellowship test exercise, whose gates exist only in a patched timeline, patches `rr_store.kept` the way `_timeline.py` patches its pairs; the other tests move a gate through `tests/_rr.py`.
- **Rung 4 split (2026-12-03):** Process's *Create Review Robin session* sets up from its own script too, so rung 4 is two PRs. **4a** lands the server side: `rr_store.step` (`set_up`, `send`, `resend`), `POST …/evaluations/{gate}/rr`, and the card's stored revision, set-up and send in its data. **4b** switches `_rr_js.html`, `_process.html` and `_evaluations.html` from the tab's stores to the route. Following `spec/handoffs.md` §6a, each transfer has its own `transfer_id`. A send after a set-up is that draft's first update, `status` `updated`. Apply Desk refuses what Review Robin would before the adapter is called, so the simulated `review_robin.transfer` receives every transfer.
- **Rung 5 (2026-12-03):** `rr_store.pull` and `rr_store.conclude` behind the same `…/rr` POST (`step` `pull` or `conclude`), audited `gate.pulled` and `gate.concluded`. The server chooses *Pull final results* from the state: a pull of a *closed* gate brings its results in. A pull of a session the simulated Review Robin does not know keeps the gate's state, with each evaluator reported at none done. The page reloads after a pull or a conclusion, because a pull can open the gate and so lock its pairs; what was saved is shown once after the reload. The card's tab log keeps only *Invite* and *Remind*, and Evaluations' tab script is gone. Progress shows on load once pulled, including the samples' seeded progress, where before it showed only after a pull in the tab.

## PR ladder

1. **Plan** (this PR).
2. **Tables, adapter, seed.**
   - Lands: `gate.rr_state` and its timestamps, `gate.rr_revision`, `gate_transfer`, `gate_progress` (`ad2t1_gate_lifecycle.py`); the simulated adapter; the samples seeded once from `_GATES` (`gate.seeded`).
   - Lands: a test holding every sample gate's state and line to today's.
   - Must not touch: readers, templates.
3. **Readers read stored state.**
   - Lands: `gate_sent`, `gate_state`, `gate_opened` and `progress_of` read the tables; `_GATES` and the line parsing go; `process_save`'s use follows.
   - Must not touch: the card's script.
4. **Set up, send and re-send saved.**
   - Lands: the three POSTs (audited `gate.set_up`, `gate.sent`), the refusals on the server, and `_rr_js.html` posting them; the send and set-up stores go from `_rr_js.html`, `_process.html` and `_evaluations.html`.
5. **Pulls and concluding saved.**
   - Lands: *Pull results*, *Pull final results* and *Mark concluded* (audited `gate.pulled`, `gate.concluded`); the log store goes, except *Invite* and *Remind* (open question 3).
   - **Last build rung:** `diff-reviewer` on the cumulative diff from rung 2's base.
6. **Close:** `spec-writer` on `applydesk/spec/` and `applydesk/docs/`; AD-32 struck; Status compacted; the plan archived.

## Definition of done

- `gate_transfer` and `gate_progress` round-trip on SQLite and Postgres 16 (`ci-postgres.yml`).
- Every sample gate's state reads the same before and after rung 3, its line now counting the stored pairs (`test_rr_seed.py`; amended at rung 3, Status).
- `grep -rnw "_GATES" applydesk --include=*.py` finds nothing (`-w`: `process_save.MAX_GATES` is another name).
- `grep -rn "applydesk-rr:\|applydesk-rr-setup:" applydesk/templates` finds nothing.
- An ordinary exercise's gate can be set up, sent and re-sent, and survives a reload and another tab; a stale or duplicate step is refused (tests, browser).
- A sent gate's transfer holds the files it sent, and *Re-send* compares against them (a test).
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD2T` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- **Where Review Robin's answers come from until AD6:** a simulated adapter on the server; a newly sent session stays unopened (the author, 2026-12-03).
- **What the freeze keeps:** each transfer's files as sent (the author, 2026-12-03).
- **Invite and Remind:** left in the tab until AD7 (the author, 2026-12-03).

## Out of scope

- **The real calls to Review Robin** (AD6), and the emails *Invite* and *Remind* send (AD7).
- **Results written to Dossiers by a pull** (ruling 24's mapping): a pull stores progress only, and results stay as entered until AD6 reads them.
- **Discarding a removed gate's draft** (`spec/handoffs.md` §6b): with AD6.
- **Paging the gate page in SQL** (AD2G's *Loading at scale*).

## Doc impact

- `applydesk/spec/applications.md` — the Review Robin card's steps saved on the server, its refusals, *Mark concluded*, the tab's stores gone; progress counted per evaluator.
- `applydesk/spec/architecture.md` — `gate.rr_state`, `gate_transfer`, `gate_progress`, the migration, the adapter and the audit events.
- `applydesk/docs/data_and_visibility_model.md` — the gate's lifecycle and the transfer as built.
- `applydesk/guide/ad2_deferred_findings.md` — AD-32 struck (at close).
- `applydesk/guide/ad2_series.md` — the AD2T row (at plan and close).
