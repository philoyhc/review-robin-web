# Codebase assessment — 2026-12-23

**As of** Apply Desk's second and fourth phases (AD2A → AD2Z, AD4, AD5, AD6): it
now keeps everything in its own database, takes applications, and hands gates to
Review Robin. Review Robin gained a reviewer's own End, a phone layout, scale
answers and scheduled sending (built, switched off). Utilities gained three
tools and an admin page.

**Since the prior snapshot** (`guide/archive/codebase_assessment_20nov.md`,
`6003c8084`), 2026-11-20 → 12-23 (UTC), 438 PRs, #4063 → #4501:

- **Apply Desk** (314 PRs): sample data became stored data across some 25 closed
  segments. Applicants submit, withdraw and return; evaluators read dossiers under
  stored visibility views; gates are sent, pulled and concluded; its 100-odd author
  rulings were folded into four specs (AD2R, whose close waits on the author's
  checks).
- **Reviewers' dates** (20S → 20V): an End per reviewer, *Close now* / *Open now*,
  bulk Close and Extend, *Close again*, a failed Prepare that says why.
- **The reviewer surface** (20P, 20Q): scale answers, and a phone layout.
- **Linked sessions** (23G, 23J): custom linked instruments, and a session set up
  before its rosters.
- **Scheduled email** (14G Items 1–2): the clock queues invites and reminders and
  sends as the notifications mailbox. Off by default; Item 3 is paused.
- **Utilities** (U5 → U8): the mail proof of concept, the Calibrator, tool cards,
  and an admin page with per-tool grants.
- **Practice:** a CI lane per package (22K), `_quick_setup.py` split (23I).

**Numbers taken at `8979e4543`** (#4501). A corpus sweep ran beside this at the
same commit (`guide/sweep_2026-12-23_corpus.md`), and its reads stand in for a
separate spec-vs-code audit. Two defect reads ran by agents with no part in the
builds: Review Robin and Cordware, and the packages with a route fuzz (§6). **No
read edited anything.**

**Where the findings went:** defects, `guide/findings_2026-12-23_assessment.md`;
drift, `guide/findings_2026-12-23_corpus.md`; each package's, its own
`guide/findings_2026-12-23.md`.

**Development context:** one author with AI agents building, about 13 PRs a day.
Every code PR has a Codex review, and each closing unit one cold read.

---

## 1. What's in the box

**Review Robin** is unchanged in kind. New: `reviewer_end.py`,
`reviewer_end_bulk.py`, `close_again.py`, the scheduled dispatch
(`app/services/scheduled_events/_dispatch.py`, `_entry_retry.py`) and
`app/web/quick_setup_pipeline.py`, the split's half.

**The Cordware host** still mounts five applications. New: its own landing page,
app-only mail (`cordware/app_mail.py`), and several fake accounts on localhost.

**Apply Desk** (367 files) is now an application with a database: 37 tables and
its own Alembic history. One module is well past the rest: `routes_operator.py`,
3,108 lines.

**Utilities** (111 files): the email checker, photo, interoperability, Telegram
and mail proofs of concept, and the Calibrator, each behind a grant.

**Residential** (177 files): Support Logs refinements and account-menu work; still
sample data.

## 2. Size (LOC)

Physical lines in git-tracked files, by `guide/assessment.json` (unchanged).

| Area | Files | LOC | Δ LOC from prior |
| --- | --- | --- | --- |
| `tests` | 686 (662 prior) | **204,122** | +7,002 (+3.6%) |
| `docs` | 397 (377) | **192,366** | +4,570 (+2.4%) |
| `production` | 272 (264) | **91,521** | +4,221 (+4.8%) |
| `applydesk` | 367 (113) | **91,490** | +59,193 (+183%) |
| `templates` | 81 (79) | **38,003** | +1,334 (+3.6%) |
| `residentialapps` | 177 (162) | **33,455** | +2,379 (+7.7%) |
| `utilityapps` | 111 (63) | **18,608** | +10,492 (+129%) |
| `tooling` | 16 | **13,830** | +477 (+3.6%) |
| `cordware` | 33 (25) | **8,757** | +2,539 (+40.8%) |
| `migrations` | 110 (105) | **8,580** | +174 (+2.1%) |

- **Apply Desk is now as large as Review Robin's production code**, its tests and
  documents included. The four packages total 152,310 lines (77,707 prior).
- **Production grew by eight new files (2,341 lines)**, a third of it moved out of
  `_quick_setup.py`. Test-to-production is **2.23** (2.26).

**Tests: 10,981 passed, 0 failed** (9,820 prior); 11,788 collected. The 807 skips
are nearly all browser tests: this container's Chromium does not match the
project's Playwright. CI runs them. `ruff` and `pyright` are clean.

**Test runtime: the full run had tripled, and #4503 fixes the cause.**

The run before shared the container with the defect reads; so did the 7m10 one,
which Apply Desk's 806 s comes from.

| Where | Before | After |
| --- | --- | --- |
| This container, 4 cores, `pytest -n auto` | **14m07** (4m38 prior) | **5m09**; 7m10 sharing the container |
| … Apply Desk's share, summed over workers | 2,483 s of 3,247 s | 806 s of 1,624 s |
| CI, a PR touching only Apply Desk: `package` / `postgres` jobs | 17–23 / 23–25 min | 11 / 9 min |
| CI `test (packages)`, tests | 13–18 min | #4503 |
| CI `postgres (unit)`, job | about 22 min | #4503 |
| CI `test (unit)` / `(integration)` / `(browser)`, tests | 0m39 / 3m25 / 1m44 | — |

**Cause:** Apply Desk's test fixture rebuilt and reseeded its sample database
before every test, about a second each, 1,832 times. **Fix:** each worker seeds
once and later tests start from a copy, on SQLite and Postgres alike. No test
changed. What remains is mostly Apply Desk's page rendering.

**Endpoints and schema.** Review Robin gained nine route handlers (213 prior) and
five migrations (110 now). `EVENT_SCHEMAS` registers **203** event types (187).
Validate runs **29** rules, unchanged.

| LOC | File | Δ |
| --- | --- | --- |
| 1,616 | `app/services/session_lifecycle.py` | +196 |
| 1,592 | `app/web/routes_operator/_operations.py` | +330 |
| 1,539 | `app/services/invitations.py` | +265 |
| 1,521 | `app/services/instruments/_instrument_crud.py` | +2 |
| 1,484 | `app/services/instruments/_band2.py` | +230 |
| 1,442 | `app/web/views/_instruments.py` | +11 |
| 1,407 | `app/web/routes_operator/_instruments.py` | +23 |
| 1,323 | `app/services/assignments/_generate.py` | 0 |
| 1,240 | `app/services/audit.py` | +25 |
| 1,190 | `app/services/users.py` | 0 |

Templates: `operator/instruments_index.html` 7,867 (+229), `base.html` 7,347 (+367).

**Duplication** (`python3 tools/code_metrics.py`, blocks of 10+ lines): `app/`
**4.1%** (4.0%), `tests/` **9.4%** (9.6%). `_setup_relationships.py` still reads
32%. The tool does not read the packages.

**Churn:** 53.3% of deleted lines were under 14 days old, against a 47.9% baseline:
**1.1x** (1.2x), so recent work is not being rewritten unusually often.

## 3. Functional-spec compliance

From the sweep, spec by spec. Ids are rows of
`guide/findings_2026-12-23_corpus.md` unless marked *assessment*. **Bold** ids are
medium or high.

| Area | Spec | Status |
| --- | --- | --- |
| Lifecycle | `spec/lifecycle.md` | ✓ shipped. ⚠ the write gate's table predates a reviewer's own End (**B3**) |
| Assignments, Validate | `spec/assignments.md`, `spec/validate_page.md` | ✓ no drift found |
| Workflow card | `spec/workflow_card.md` | ✓ shipped. ⚠ *Close again* missing from the route lists (**B4**) |
| Instruments | `spec/instruments.md` | ✓ scales and custom linked instruments match. ⚠ a stray delete tick on a linked card (C3) |
| Operations, operator pages | `spec/operations_pages.md`, `spec/operator_ui_concept.md` | ✓ shipped. ⚠ selection and bulk send described, not there (**C2**) |
| Reviewer surface | `spec/reviewer-surface.md` | ✓ shipped, phone included. ⚠ status pill and Recall omit a reviewer's own dates (**A1**, **A2**) |
| Participant model, identity | `spec/participant_model.md`, `spec/audience_and_identity_model.md` | ✓ match. ⚠ two other specs still say email only (**D3**) |
| Permissions | `spec/permissions.md` | ✓ shipped. ⚠ the handoff discard route is missing (**A3**) |
| Settings, round trips | `spec/settings_inventory.md`, `spec/roundtrip_coverage.md` | ⚠ new columns missing (**A4**, **D2**); **Duplicate carries *Close now*** (**D1**, code) |
| Email | `spec/email_infra_options.md`, `spec/email_template_editor.md` | ✓ per row; scheduled built, off. ⚠ failure reasons shown nowhere, and an idempotency rule not built (**B1**, **B5**); a corrected address ignored (*assessment* **M1**) |
| Handoffs, linked sessions | `spec/handoffs.md`, `spec/linked_sessions.md` | ✓ shipped |
| Functional spec | `spec/rrw_functional_spec.md` | ⚠ "nothing sends on a clock" (**D4**); two specs missing from its guide (**D5**) |
| Visual style | `spec/visual_style_rrw.md`, `spec/ui_elements.md` | ✓ shipped. ⚠ a Danger Zone Instruments does not have (**E2**) |
| Cordware | `cordware/spec/` | ✓ five applications. ⚠ **D6**, **D7** |
| Apply Desk | `applydesk/spec/` | ✓ broadly matches at its first full read since storage. ⚠ 47 rows of drift, ten medium. **A final pull can drop every result** (Apply Desk's **AP2**, code) |
| Residential, Utilities | their `spec/` | ✓ match, small drift; Residential ⏸ sample data. ⚠ the Calibrator can freeze the host (Utilities' **UP1**, **UP2**, code) |
| Rehydrate | `spec/rehydrate.md` | ⏸ gated off |

**The pattern:** the drift is in the *second* spec. Each segment wrote its own
contract correctly and missed the inventories that list the same thing: the
permission matrix, the settings inventory, the round-trip matrix, the button
audit. A reviewer's own End alone accounts for A1, A2, A4, B3 and D2.

## 4. Strengths

- **Apply Desk moved to a database without breaking its pages**, segment by
  segment, and its specs held: 47 small rows across more than 3,000 lines read
  closely against the code for the first time.
- **Access held under fuzzing** (§6): about 5,000 requests as five people, and no
  page reached that should not be. Migrations are symmetric, and every new event is
  registered.
- **The November proposals were all done**, the first within a day.

## 5. Weaknesses

- **Two high defects lose a person's work or place in silence** (D1, AP2, §6). In
  both, state recorded for one moment is reread later as if it still held.
- **Test cost was not watched.** The run went from under five minutes to fourteen
  over five weeks, one fixture's doing, and nothing flagged it.
- **Inventories drift** (§3): nothing checks that a new column or route reaches the
  specs that list them.
- **Scheduled mail fixes too much at queue time** (*assessment* M1, L1, L2). It is
  off, so the time to settle these is before 14G resumes.
- **An agent instruction was wrong about production.** The merge skill says every
  merge deploys (**E1**).
- **Browser checks are owed on four registers**: 18 in Review Robin, 28 in Apply
  Desk, 6 in Utilities, and Residential's two walkthroughs.

## 6. Bugs and regressions

**Review Robin: one high, one medium, four low.**

- **D1 (high, CONFIRMED, corpus register):** Duplicate with all its people copies
  each reviewer's *Close now* stamp, own End and last-opened time. In the copy that
  reviewer cannot save or submit, and nothing on the way says so.
- **M1 (medium, CONFIRMED):** a waiting scheduled email goes to a reviewer's old
  address after it is corrected, and the invitation then reads *sent*. Only with
  `RRW_SCHEDULED_SEND` on.
- **L1–L4 (low):** a roster edit cancels a waiting batch; a waiting email states the
  old End; replacing the roster loses *Close now*; an End can be saved already past.

**The packages: one high, four medium, eleven low**, in their own registers.

- **AP2 (high, CONFIRMED):** Apply Desk's *Pull final results* matches rows by
  today's Blind review and *Confidential* settings, not those at the send. If either
  changed, every result is dropped, the page says they were written, and the gate
  cannot be pulled again.
- **AP1 (medium, CONFIRMED):** a dossier with no evaluators reads *Filled* when the
  minimums are 0, while the head counts it short and the send is blocked.
- **AP3 (medium, CONFIRMED):** *Submitted* prints the UTC day, so an application sent
  before 08:00 in Singapore shows the day before.
- **UP1, UP2 (medium, CONFIRMED):** the Calibrator works on the event loop, so a large
  export stops every application for seconds, and a small crafted workbook for
  half a minute or more (29 s measured; minutes by extrapolation).
- The low rows are mostly crafted input answering 500, and an About *Back* link that
  leaves its mount (UP5, RP1), a November finding back on a new page.

**Checked and sound:** odd input on every new Review Robin route (no 5xx); the End,
bulk and release rules under the session lock; scheduled dispatch claiming each row
once; the handoff discard; holds on custom linked instruments; the scale through
save, import, copy and re-send. In the packages: every Apply Desk GET route with odd
input as five people (no 5xx, no reflected script), stale revisions refused, blind
dossier pages, download guards, and both packages' migrations. **Not covered:** the
defect reads ran nothing on Postgres or in a browser, and much of `applydesk/`'s
larger modules and scripts was not read; the largest are `stages.py`, `process_store.py` and `sample_data.py`.

## 7. Estimated size upon completion

My judgment, from the plans and the nearest shipped analogue.

| Remaining work | Production LOC | Templates | Depends on |
| --- | --- | --- | --- |
| The registers' code rows | +100–300 | +20–60 | rulings |
| 14G Item 3 on, scheduled and bulk email | +200–500 | +20–60 | the author unpausing it |
| Blob storage (18Q) | +400–700 | +50–150 | a storage account |
| Operator theming (stretch) | +150–300 | +100–200 | nothing |
| **Projected floor** | **92,371–93,321** | **38,193–38,473** | |

Excluded: the packages, and `guide/deferred_consolidated.md`.

**Reconciliation.** November projected 88,510–89,700 production and 36,889–37,239
templates; they are 91,521 and 38,003, both above. 23G and most of 14G were in that
projection; the reviewer's own End, the phone layout and scales were not planned
then. As in November, the miss is work the author chose afterwards.

## 8. Bottom line

Five weeks turned Apply Desk from a scaffold into an application with storage, and
Review Robin took on finer control of each reviewer's dates. The contracts held
where they were written and slipped where they were listed.

**Recommended next moves, at most three:**

1. **Fix the two high defects, D1 and AP2, and correct E1.** One locks a reviewer out
   of a copied session, one loses a gate's results, and E1 misinforms every agent
   that merges. The Calibrator's UP1 and UP2 next, since they stop every application.
2. **Rule the author rows in one sitting**, scheduled mail first (M1, L1–L4, B1,
   B5), then strike the spec rows with one PR per area.
3. **Make the inventories checkable.** A test that every model column appears in
   `spec/settings_inventory.md` or `spec/roundtrip_coverage.md`, and every route in
   `spec/permissions.md`, would have caught A3, A4, A5 and D2.

**Settling the November proposals.** Move 1 (the Due pill and a lock-edge test):
shipped, #4065 and #4068. Move 2 (the author's rows): ruled and done by 2026-11-21.
Move 3 (rebalance CI): the packages have their own shard and lanes (22K).

---

## 9. Proposed file splits — watchlist

- **`applydesk/routes_operator.py` (3,108, +2,221): split candidate.** One module
  serves every operator page; Review Robin's operator routes are a package by area,
  and that is the pattern to follow.
- **`applydesk/templates/applydesk/operator/_process.html` (2,407)** and
  **`applydesk/stages.py` (2,146)**: watch.
- **`app/web/routes_operator/_operations.py` (1,592, +330)** and
  **`app/services/session_lifecycle.py` (1,616, +196)**: watch; the reviewer-date
  work landed in both.
- **`app/web/templates/operator/instruments_index.html` (7,867)** and `base.html`
  (7,347): carried.
- `_quick_setup.py`, November's candidate, was split (23I).
