# Segment AD2P — Pairs

**Opened:** 2026-12-02 · **Theme:** a gate's evaluator–dossier pairs kept in the database: proposed once by the fill, edited and approved on the gate's page, recomputed only where a change touches them · **Related:** `applydesk/guide/ad2_series.md` (AD2P), rulings 27, 29, 34, 48 and 82 (`applydesk/guide/todo_master.md`), AD-47 and AD-50's rest (`applydesk/guide/ad2_deferred_findings.md`)

## Opportunity

- **Pairs are recomputed on every request** (AD-47). `stages.assignments` runs `fill()` over the gate's entered dossiers, in Dossiers' order, with one running load. A roster edit, or a dossier entered above another, silently reshuffles every gate's pairs, a sent gate's included. Ruling 82 says a change recomputes only the dossiers it touches. Nothing can honor that while nothing is stored.
- **The operator's edits live in the tab.** *+Pair*, *Remove*, *Approve* and *Approve all* are kept in `sessionStorage` (`_gate_ops_js.html`, 384 lines), and Evaluations' overview reads them back (`_evaluations.html`). Another tab, another browser or a cleared session loses them. The server approves per dossier (ruling 34); the script keeps approvals per pair.
- **Seven readers each re-run the fill:** the gate page, Evaluations, Home, Extract (twice), the Review Robin hand-off and `workflow`. Each pays for it (AD-125: `fill` runs up to 8 times for one `all.zip`).
- **`Assessor` and `Evaluator` survive in `sample_data`** (AD-50's rest). They are a second assignment model (`asked_to_review`) and a copy of a panel member, both replaced by pairs (ruling 27).

## Decision

- **Two tables, keyed on the gate and the dossier:**
  - `pair`: one row per gate, dossier and evaluator (`person_id`). It records the source the evaluator came from (a panel, or *Nominated*), how it was made (`fill` or `hand`) and when.
  - `gate_dossier`: one row per gate and dossier holding the dossier's state there:
    - `approved_at` and `approved_by` (ruling 34);
    - `edited_at`, set by any hand change, removals included, so a removed pair is never filled back;
    - `flagged`, the reason a recompute left it alone (ruling 82).
- **The fill becomes a proposer** (`pairs.reconcile`). For each entered dossier, the gate:
  - keeps an approved or hand-edited dossier's pairs, flagging it when the change made them wrong;
  - keeps any other dossier whose pairs still stand;
  - refills only those left short or invalid, with a load counted from every pair kept.
  - A dossier no longer entered loses its unapproved, unedited pairs; an approved or edited one is flagged, not emptied.
  - Run twice, it changes nothing.
- **Reconcile runs where its inputs change**, in the same transaction: Dossiers' *Lock* (entries), Panels' save (members), Process's save (sources, Total, mode), withdraw, *Return to draft*, minting and retiring dossiers, and the seed. A gate whose session has opened is never reconciled (rulings 29, 82).
- **The gate page saves.** Its operations post to the server, guarded by a per-gate revision:
  - *+Pair*, *Remove*, *Approve* and *Approve all* (per dossier: ruling 34);
  - *Approve* clicked again takes a dossier's approval back.
  - `sessionStorage` and *Discard changes* go.
- **Readers read stored pairs.** `stages.assignments` loads them; nothing on a request path calls `fill()`.
- **`Assessor` and `Evaluator` are dropped,** with their readers: `assessors_of`, `pool_of`, `interviewers_of` and the section route's unused context.

**Rejected:**
- **Reconcile on the gate page's load.** It is idempotent, but it writes on a GET. Every other reader would either wait for a page view or reconcile itself.
- **One `assignment` row per dossier holding its evaluators as JSON.** Who is paired with whom is what Review Robin, Extract and AD5's evaluator pages read; a person per row keeps that queryable.
- **Keeping the tab's batch and a *Save*.** Dossiers batches because it is worked down its columns (ruling 23). A gate's page is worked one dossier at a time, and its operations were already discrete.

## Semantics

- **Touched (ruling 82):** a dossier newly entered at the gate; one whose stored evaluator has left the panel source or is now its own candidate; one short of the Total's or a source's min; one no longer entered.
- **Approved or hand-edited:** never changed by reconcile. When a change touches it, `flagged` gives the reason ("Its evaluator left Current RAs"), shown on the gate's page until the operator acts on the dossier.
- **Mode (ruling 27):**
  - *Assigned by the operator* fills nothing. Switching to it keeps hand pairs and drops unapproved fill pairs.
    - *Amended 2026-12-03 (author):* except on a hand-edited dossier, which keeps its fill pairs too, flagged, as the line above says.
  - *Automatic* and *Suggested, then approved* fill.
  - *Approve* exists only under *Suggested*. A dossier approved there keeps `approved_at` across a mode change, and reads as approved only under *Suggested*.
    - *Amended 2026-12-03 (author):* reconcile still treats it as fixed under every mode, so a mode change neither refills nor drops its pairs.
- **Sent but unopened (ruling 29):** reconciled as before the send. Once its session opens, the gate's pairs are fixed. AD2T freezes them at send.
- **Concurrent edits:** two pages acting on the same gate are told apart by the gate's revision; the second is refused with *reload*. A reconcile triggered elsewhere also moves the revision.
- **A retired gate** keeps its pairs; its page 404s, as now.
- **Load:** counted from every stored pair of the gate's panel sources, so a refill spreads as the first fill did.

## Judgment calls — decided

- **A removal marks its dossier hand-edited** rather than storing a tombstone pair: one flag carries ruling 82's "edited by hand" (2026-12-02).
- **`gate_dossier.flagged` is stored, not derived:** the reason belongs to the change that raised it, which a later read can no longer see (2026-12-02).
- **Nominated sources read `sample_data.nominees`** until AD4 stores nominations; the proposer does not care where its offers come from (2026-12-02).

## Blast radius (measured)

Taken 2026-12-02 at `70ebe84`.

| What | Count | Command |
|---|---|---|
| Readers of `stages.assignments` | 7 (gate page, `_evaluations.html`, `home_ops`, `extract` ×2, `handoff`, `workflow`) | `grep -rn "assignments(" applydesk --include=*.py --include=*.html \| grep -v "def assignments\|/tests/"` |
| Callers of `fill()` | 1 (`assignments`) | `grep -rn "\bfill(" applydesk --include=*.py \| grep -v "def fill\|/tests/"` |
| The gate page and its script | 591 lines | `wc -l applydesk/templates/applydesk/operator/gate_evaluations.html applydesk/templates/applydesk/operator/_gate_ops_js.html` |
| Test files on pairs and the gate page | 11 | `grep -rln "evaluations/\|assignments(\|stages.fill\|data-ev-" applydesk/tests --include=*.py` |
| `Assessor` / `Evaluator` readers outside tests | 14 lines | `grep -rn "assessors_of\|pool_of\|interviewers_of\|ASSESSORS\|Assessor\b\|Evaluator(" applydesk --include=*.py \| grep -v /tests/` |
| Writers that must reconcile | 7 (`cells.save`, `panels_store.save`, `process_store.save`, `submissions.withdraw` / `return_many`, `dossiers.sync_candidates` / `retire_for`) plus the seed | `grep -n "^def save\|^def withdraw\|^def return_many\|^def sync_candidates\|^def retire_for" applydesk/{cells,panels_store,process_store,submissions,dossiers}.py` |
| Specs naming pairs or the tab's store | 4 | `grep -rln "sessionStorage\|Suggested, then approved\|pairs\b" applydesk/spec applydesk/docs` |

## Status

Closed 2026-12-03 (#4348 plan; #4354–#4357 build). The ladder held, except that rungs 3 and 4 shipped as one PR (#4355, Codex P1): on their own, stored pairs would have gone stale until the writers reconcile.

**Done as intended.** `pair`, `gate_dossier` and `gate.pairs_revision` (`ad2p1_pairs.py`), seeded once per sample (`pair.seeded`). `pairs.reconcile` runs in the transaction of each writer that touches pairs: Lock, Panels' and Process's saves, withdraw, *Return to draft*, a retired dossier, and submit (Codex P2 on #4355). The gate page saves each operation to `…/evaluations/<gate>/pairs` (`pairs.edit`, audited `pair.edited`) and reloads. Approvals count toward readiness, so `workflow.awaits_approval` went. `Assessor` and `Evaluator` were dropped.

**Diverged.**
- A gate never reconciled (`pairs_revision` 0) still fills on read. Removing that would empty a gate saved before rung 4 until its next write. A save on such a gate reconciles it first.
- `_evaluations.html` is unchanged: its `sessionStorage` is the Review Robin simulation's, which AD2T replaces, so the definition of done's grep was narrowed to `_gate_ops_js.html`.

**Decided at build.**
- Reconcile reads through the caller's session (`applications.in_session`).
- A short dossier counts as touched only when a refill could give it more.
- The evaluators the pairs name become pending people.
- Approval stays per dossier, so *+Pair* takes it back.
- A dossier no longer entered that a hand kept is listed with *Release*.
- An approve that changes nothing moves no revision and clears no flag.
- What a save did rides the reload in the URL's hash, as a fixed word and a dossier key.
- An approved or hand-edited dossier stays fixed under every mode (author, 2026-12-03; Semantics amended).

**Reads.**
- One cumulative `diff-reviewer` read from `c561c83`, split at the rung boundary at about 2,800 lines. Nothing blocking. Eight findings on rung 5 and three on rungs 2–4 were fixed: among them, the revision now moves in SQL, and rung 4's missing tests were added.
- Rung 6 took its own read: nothing blocking, and its one wording note was fixed.
- Codex found one bug: *Release* threw once no dossier was entered (#4356). It was fixed with a browser test.
- Recorded, not changed: a minted dossier is reconciled at Lock, not at minting. An evaluator off the Panels roster is a pending person even where someone bound holds the address (AD5). Submit's reconcile of every gate is left to AD2G's *Loading at scale*.

## PR ladder

1. **Plan** (this file), the series row. Prose only.
2. **The tables, the proposer and the seed.**
   - Lands: models and migration `ad2p1_pairs` (`pair`, `gate_dossier`, `gate.pairs_revision`); `pairs.reconcile`, built on `fill()`; the seed reconciles each sample's gates once, audited `pair.seeded`.
   - Must not touch: any reader. A test compares the stored pairs with today's `assignments` on every sample gate.
3. **Readers read the store.** `stages.assignments` loads stored pairs, so the seven readers stop filling. Must not change what any page shows (the rung-2 test, now through the pages).
4. **Reconcile on every write that touches pairs.**
   - Lands: the seven writers each call `pairs.reconcile` in their transaction. Tests cover each touch in ruling 82's list, and that an approved or edited dossier is flagged, never changed.
   - Must not touch: the gate page's script.
5. **The gate page saves.**
   - Lands: `POST …/evaluations/<gate>/pairs` for *+Pair*, *Remove*, *Approve* and *Approve all*, revision-guarded and audited; the page's script posts them; `sessionStorage` and *Discard changes* go from `_gate_ops_js.html` and `_evaluations.html`; flagged dossiers are shown.
   - **Last build rung:** `diff-reviewer` on the cumulative diff from rung 2's base.
6. **`Assessor` and `Evaluator` dropped** with their readers (AD-50's rest). A code slice outside the pairs ladder, so it takes its own read.
7. **Close:** `spec-writer` on `applydesk/spec/` and `applydesk/docs/`; AD-47 struck and AD-50 closed; Status compacted; the plan archived.

## Definition of done

- `pair` and `gate_dossier` round-trip on SQLite and Postgres 16 (`ci-postgres.yml`).
- Every sample gate's pairs read the same before and after rung 3 (a test).
- No request path calls `fill()`: only `pairs.reconcile` does (a test over the module's callers). (Amended 2026-12-03: holds for every reconciled gate; a gate never reconciled still fills on read, as Status records.)
- Each of ruling 82's touches recomputes only the touched dossier; an approved or hand-edited dossier is flagged, never changed; an opened gate is never reconciled (tests).
- A gate page's edits survive a reload and another tab; a stale one is refused (tests, browser).
- `grep -rn "sessionStorage" applydesk/templates/applydesk/operator/_gate_ops_js.html` finds nothing. (Amended 2026-12-02: `_evaluations.html`'s store is the Review Robin simulation's, which AD2T replaces.)
- The classes `Assessor` and `Evaluator`, and `assessors_of`, `pool_of` and `interviewers_of`, are gone from `applydesk/` (the word *Evaluator* stays as a UI label).
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD2P` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- ~~When the fill runs~~: at each write that changes its inputs, in its transaction (author, 2026-12-02).
- ~~How the gate page saves~~: each operation at once; *Discard changes* goes (author, 2026-12-02).
- ~~A dossier no longer entered but approved or edited~~: kept and flagged (author, 2026-12-02).
- ~~An approval across a mode change~~: an approved or hand-edited dossier stays fixed under every mode, fill pairs included (author, 2026-12-03); Semantics amended.

## Out of scope

- **Freezing pairs at send, and the gate's own state** (AD2T). Sends still live in `sessionStorage` (`_rr_js.html`).
- **Nominations stored** (AD4); the proposer reads `sample_data.nominees` until then.
- **Who an evaluator sees, and their pages** (AD5, AD2V).
- **Paging the gate page in SQL** (AD2G's Item 2 follow-up, *Loading at scale*); stored pairs make it possible.

## Doc impact

- `applydesk/spec/applications.md` — the gate page's operations saved per dossier, *Discard changes* and the tab's store gone, flagged dossiers; Evaluations' overview reads stored pairs.
- `applydesk/spec/architecture.md` — `pair`, `gate_dossier`, the migration, `pairs.reconcile` and the writers that call it; `Assessor` and `Evaluator` gone from `sample_data`.
- `applydesk/docs/data_and_visibility_model.md` — the pair as built.
- `applydesk/guide/ad2_deferred_findings.md` — AD-47 struck, AD-50 closed (at close).
- `applydesk/guide/ad2_series.md` — the AD2P row (at plan and close).
