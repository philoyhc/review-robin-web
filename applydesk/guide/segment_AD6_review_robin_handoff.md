# Segment AD6 — The real Review Robin handoff

**Opened:** 2026-12-08 · **Theme:** a gate's Review Robin steps (set up, send, re-send, pull, conclude) reach the real Review Robin, from the operator's browser, and its results fill the gate's column on Dossiers · **Related:** `spec/handoffs.md`, `applydesk/guide/archive/segment_AD2T_gate_lifecycle.md`, `applydesk/guide/todo_master.md` (rulings 24, 27, 43, 55, 80; "What a linked Review Robin gate needs", 23F), `docs/interoperability_example.md`

## Opportunity

- **Nothing reaches Review Robin.** Every step on a gate's Review Robin card is answered by `applydesk/review_robin.py`, a stand-in that never refuses and reads progress from a sample table (ruling 55). The card says "(simulated)" on every step. A live test needs the sessions to exist.
- **The call is on the wrong side.** `rr_store.step` calls the adapter on Apply Desk's server. Review Robin's handoff takes the bundle only from the operator's own browser, signed in as the same operator, on the same origin. There is no server-to-server call and no cross-app credential (`spec/handoffs.md` §1; interop spec §7.1).
- **Results never come back.** A pull stores progress only. No path writes `gate_result_value`, so the gate's column on Dossiers stays empty after a real review (AD2T, Out of scope; ruling 24).
- **Review Robin's side is ready.** It has the create, the re-send (§6a), discard (§6b), status, `results.csv` and `completion.csv` (§10). Apply Desk's `linked` profile exists (`app/services/linked_apps.py`). Utilities' interop proof of concept already drives all of these from a browser.

## Decision

- **Each step splits into prepare, send and record.**
  - **Prepare (server).** The server checks the step as `rr_store.step` does today: the revision, the state, the code, Ready, and unchanged. It builds the bundle and stores the transfer with its `transfer_id` as *pending*.
  - **Send (browser).** The card's script posts the envelope to Review Robin. For a create it opens the tab during the click, as the contract requires.
  - **Record (server).** The script posts Review Robin's answer back to Apply Desk, which records the receipt, moves the gate's state and audits it.
  - Only a recorded receipt moves the state. A pending transfer moves nothing.
- **The transfer_id follows the contract's retry rule.** After a 5xx, a network error, an unreadable answer or `transfer_in_progress`, the next try sends the same pending transfer again. After any other refusal (`duplicate_conflict`, `session_discarded`, `not_linked`, `session_opened`, `session_has_responses`, 403), the pending transfer is closed with that answer and the next try prepares a new one. `already_created` and `already_updated` count as success.
- **Pulls go the same way.** The script reads `GET …/{creating transfer}/status`; at *Pull final results* it also reads `results.csv`. It posts what it read to Apply Desk. Apply Desk maps the session's lifecycle `state` (`app/services/session_lifecycle.py`) onto the gate's (AD2T): `draft` or `validated` → *sent*, `ready` → *opened*, `expired` → *closed*. A session that went back to `draft` after opening → *sent* (AD2T's revert). Progress per evaluator comes from the status's reviewer table. A read answered `404 not_linked` after the gate opened means Review Robin's operator pressed Unlink → *detached* (`spec/handoffs.md` §10).
- **Results fill the gate's column at *Pull final results*.** Each result reads `results.csv`'s rows for its response field's key (`FieldKey`), matched to dossiers by `RevieweeEmail`, the key `handoff.py` sent: the application ID, or the Dossier ID when blind or confidential (ruling 43). It is derived as the result says (ruling 21: mean, median, min, max, sum, count, share, most common) and written to `gate_result_value`. A field key the file lacks is named and leaves that result blank. There is no mapping step: Apply Desk sent the keys.
- **Review Robin's place is the host's.** The card's URLs come from one helper, the request's `root_path` with `/applydesk` swapped for `/reviewrobin`, as `_rr_me` does now. It is not a setting.
- **The simulated adapter is kept for the sample exercises only.** A gate whose transfer was seeded (`rr_store.seed_samples`) keeps answering from `_SAMPLE`, so the tests' fixtures and Dossiers' samples stand. Every other gate is real.
- **A removed gate's empty draft is discarded (§6b)** when the operator removes the gate on Process. The script posts the discard; a refusal leaves the draft, and its reason is said.

**Rejected:**
- **A server-to-server call** with the operator's token forwarded: refused by both contracts, and it would put a credential in transit between apps.
- **Trusting nothing the browser relays.** Apply Desk cannot read Review Robin by itself, so a relayed status or file is what there is. The relay is the operator's own, and the operator may already enter a gate's results by hand (ruling 24). The record stores the file's `ETag` and `X-Review-Robin-As-Of` with it.
- **A results-mapping page.** The keys are Apply Desk's own, sent in the settings file. A key lost because someone edited the instrument in Review Robin is named for the operator to fix there.

## Semantics

- **Prepare is idempotent while pending.** Pressing a step again with a pending transfer of the same kind returns that transfer, so a double click sends one `transfer_id`.
- **A stale record is refused.** A receipt for a transfer that is not pending (already recorded, or closed) changes nothing and answers 409.
- **Blocked tab.** If the tab could not open, the receipt is still recorded and the card shows *Open in Review Robin ↗* (ruling 80, by code).
- **Not an operator in Review Robin.** A `not_authorized` answer (Review Robin's 303) closes the pending transfer and says the operator must be granted operator rights in Review Robin first.
- **Pull of a gate never sent** is refused as today. A pull answering 403, or `not_linked` before the gate opened, is said and changes nothing. An `archived` session reads as *closed*.
- **Results replace.** Pulling final results again rewrites the gate's values from the new file. A result whose field had no rows reads blank.
- **Sample gates** never call out. A real gate never reads `_SAMPLE`.

## Judgment calls — decided

- **One record route per gate**, taking the step, the transfer_id and the answer (2026-12-08), rather than one per step: the state machine is `rr_store`'s, and the route only relays.
- **The as-of time is stored, not trusted for ordering** (2026-12-08): a later pull always replaces an earlier one.

## Blast radius (measured)

Taken 2026-12-08 at `5a16108`.

| What | Count | Command |
|---|---|---|
| Non-test modules calling `review_robin.` | 1 (`rr_store`) | `grep -rln 'review_robin\.' applydesk --include=*.py \| grep -v tests` |
| Non-test modules calling `rr_store.` | 3 (`seed`, `workflow`, `routes_operator`) | `grep -rln "rr_store\." applydesk --include=*.py \| grep -v tests` |
| Templates naming the card or its state | 4 | `grep -rln 'data-rr\|rr_state' applydesk/templates` |
| Test files naming `rr_store` or `review_robin` | 31 | `grep -rln 'rr_store\|review_robin' applydesk/tests` |
| Non-test writers of `GateResultValue` | 2 | `grep -rln 'GateResultValue(' applydesk --include=*.py \| grep -v tests` |
| "simulated" in `applications.md` | 5 | `grep -ci simulated applydesk/spec/applications.md` |

## Status

Open; the cumulative read's base is `2e17723`.
- Rungs 2 and 3 land as one PR (2026-12-08): prepare/record without the card's send would leave every real gate pending on `main` between them.
- The browser test answers Review Robin's handoff routes with a stub that follows the contract; a real draft made across both applications is the close's end-to-end check, since no test yet runs both packages' databases on one host.
- A re-send carries the name and code the card shows, as `session.name` and `session.code` rows (Codex on #4444; the cumulative read): §6a writes them on an update rather than filling blanks, so a rename reaches the draft. The interim `renamed` lock (cf078c726) misread that rule and is reverted.
- A re-send carries the gate's instrument too (Codex on #4444): Apply Desk's profile takes the instrument lock, so the instrument's rows are its to send (`handoff.owned`, matching Review Robin's `linked_settings.is_owned`); a changed field or mode reaches the draft.
- Rung 4 (2026-12-08): the card reads `/status` for the transfer that created the draft and posts what it read with the pull (`reported`: the lifecycle state and each reviewer's completed count, or `notLinked`); `rr_store.LIFECYCLE` maps draft/validated → sent, ready → opened, expired/archived → closed. A real gate's pull without a reading, or with one it cannot place, is refused `unreadable`; unlinked before it opened is refused `not_linked`, after it, detached with its progress kept. Unlinking in Review Robin keeps the transfer readable (status 200, `linked_app` null), so the card reads that as not linked too (Codex on #4445).
- Rung 5 splits in two (2026-12-08): **5a** results at *Pull final results*; **5b** *Discard* of a removed gate's draft, which is Process's script, not the card's. 5b is the last build rung and takes the cumulative read. In 5a the card reads `results.csv` after `/status` when the gate is *closed*, and sends the answered rows; `results_in.fill` derives each result (`stages.averaged` for a mean or median) and replaces the gate's `gate_result_value` rows. Fewer answers than *at least* leaves a dossier's result blank; a headline keeps its note (`4.5 from 2 of 2`) as its text, as the seed's do. A real gate's final pull without the rows is refused `unreadable`. Answers come in whole, the card's route taking up to 16 MB (a Setup page's 256 KB would refuse a real final pull), and a mean's note counts against the evaluators paired with the dossier (Codex on #4446).
- 5b: Process's save reads a real exercise's gates set up and not sent (`rr_store.set_up_only`) before it saves, and names each it removed in its reply (`discards`: the path `{creator}/discard`, a new transfer's envelope, the session's code). The shared Save handler waits on the page's `data-fb-after` hook, which posts each discard and says how it went after *Saved.* Nothing is retried or stored: a draft Review Robin keeps (or could not be reached for) is the operator's to delete there, and the page says so.
- **The cumulative read** (one `diff-reviewer` pass, `2e17723..c64abf466`, 2026-12-08) found 2 material defects and 12 lesser. Fixed: the 256 KB body cap on a final pull (with Codex's two in f298cca); the `renamed` lock reverted, a re-send now carrying name and code; an answer for a gate removed meanwhile refused; Review Robin's refusals audited (`gate.refused`) and the likely ones said plainly; the headline read by key `r1`; a result with no field collating nothing; *at least* counting scores after 0s are dropped; an oversized reviewer list refused, not cut; dead code and stale docstrings. Two it raised were ruled by the author (2026-12-09) and built: a transfer pending past 15 minutes closes as `expired` on the next press (`rr_store.PENDING_FOR`, audited as `gate.refused`), and a draft unlinked in Review Robin before it opened is *detached* too, so it can be marked concluded.

## PR ladder

1. **Plan** (this file), its README row and the roadmap row's pointer. Prose only.
2. **Prepare and record.** `rr_store` split into `prepare` and `record`, with `gate_transfer.status` `pending` and the retry rule. Sample gates keep the adapter. The route's JSON gains the envelope and Review Robin's URLs. Must not touch: the card's script. Record rung 2's base SHA in its PR body for the cumulative read.
3. **The card sends.** `_rr_js.html` opens the tab, posts the envelope, and relays the answer. Each refusal is said; a blocked tab is handled. A browser test runs both applications on one host and makes a real draft in Review Robin.
4. **Pulls read the real status.** The status read and relayed; the state and progress taken from it; a revert to *sent*.
5. **Results.** `results.csv` at *Pull final results*; each result derived and written to `gate_result_value`; a missing key named. The gate's column on Dossiers shows them. *Discard* of a removed gate's draft. **Last build rung:** `diff-reviewer` on the cumulative diff from rung 2's base.
6. **Close** after the author's browser check, which includes an end-to-end run on a local host: set up, send, review in Review Robin, close, pull final results. `spec-writer` on the specs below, Status compacted, the plan archived.

## Definition of done

- Set up, send and re-send make and update a real draft in Review Robin from the operator's browser; each of the contract's refusals is said and leaves the gate as it was (tests, a browser test across both applications).
- A retried step re-sends the same `transfer_id` only where the contract says to (tests).
- *Pull results* takes the gate's state and progress from Review Robin's status (tests).
- *Pull final results* writes each result, derived as its gate says, to `gate_result_value`, read on Dossiers (tests).
- A sample gate never calls out (tests).
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD6` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- Answered (author, 2026-12-08): Review Robin operator rights are granted by hand for the live test; the card says so when Review Robin refuses.
- Answered (author, 2026-12-08): what the browser relays from Review Robin is accepted for the MVP.

## Out of scope

- Invite and Remind from Apply Desk: AD7 (ruling 55).
- What evaluators may open of a dossier (AD5), and what each gate × panel sees (AD2V).
- Review Robin's own changes: none are needed; its contract is `spec/handoffs.md` as shipped.
- The two 23A open items, concurrent first posts and the new-user race, stand as Review Robin records them (`spec/handoffs.md`).

## Doc impact

- `applydesk/spec/applications.md` — "The Evaluations page": the Review Robin card's steps made real, their refusals, the blocked tab, *Pull final results* filling the gate's column; "(simulated)" kept for sample gates only; *Discard* on removing a gate; and on Process, *Create Review Robin session*, which relays a real gate's set-up the same way (Codex on cordware#246).
- `applydesk/spec/architecture.md` — `rr_store`'s prepare and record, `gate_transfer.status` *pending*, `review_robin.py` for samples only, the results written by a pull.
- `spec/handoffs.md` — Apply Desk named as the real sender, its final paths settled (the "Apply Desk's segment settles" line).
- `applydesk/guide/todo_master.md` — the AD6 roadmap row's pointer; ruling 10 noted as superseded by ruling 43; the 23F checklist lines this segment meets.
- `applydesk/README.md` — a row for this plan while open.
