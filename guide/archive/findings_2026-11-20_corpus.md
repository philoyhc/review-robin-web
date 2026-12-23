# Findings — corpus sweep (2026-11-20)

**Found by:** `guide/archive/sweep_2026-11-20_corpus.md` · **Read at:** `6003c8084`
(#4063) · **Open:** none; archived 2026-11-21, every row struck with the PR that did it.

The register lists every divergence found when each live file in `spec/`,
`docs/` and the root, the two `cordware/spec/` files, and each application
package's `spec/` and `docs/` were read against the code they describe.
- **The reads:** seven verify-mode `spec-writer` reads, split by area.
- **The packages:** this is the first sweep to read them; segment 23H made
  their prose live.
- **No edits:** nothing in scope was edited. A sweeper may not re-align a
  spec to the code (`rrw_sdd_in_practice.md` §4), so each divergence is
  listed here and the fixes ship afterwards as ordinary PRs.
- **Striking rows:** a row is struck when it is done, with its PR, or
  marked declined with the reason.
- **Code defects:** those found by reading the code for bugs, rather than
  the specs for drift, are in the sibling register
  `guide/archive/findings_2026-11-20_assessment.md`. Two rows here and there
  are the same defect, seen from each side, and say so.
- **The packages' findings** are in each package's own guide folder:
  `applydesk/guide/archive/findings_2026-11-20.md` (7),
  `residentialapps/guide/archive/findings_2026-11-20.md` (10) and
  `utilityapps/guide/archive/findings_2026-11-20.md` (3).

**Ids** carry the area of the read, and restart at 1 in this file:

| Id | Area |
|---|---|
| **A** | the reviewer and participant surfaces |
| **B** | lifecycle, the Workflow card, assignments, Operations |
| **D** | data in and out |
| **E** | UI and visual style |
| **F** | architecture, permissions, identity, the functional spec and the Cordware specs |
| **H** | `docs/` and the root documents |

**Severity** is the reader's.

**Decides:**
- *spec*: the spec is wrong and an update in place fixes it;
- *code*: the code is wrong against a spec that is right;
- *author*: a choice between fixing the code and changing the contract;
- *trim*: provenance or a tally to strip, keeping the reason it carried.

In `docs/` and root rows, *doc* plays the part of *spec*. Line numbers
are at `6003c8084`.

## 1. Code defects

- ~~**B1**~~ — **Done in #4065** (assessment D1). (medium, code) — **the lobby's Due pill lights on a linked session whose card shows nothing due.**
  - `spec/workflow_card.md:766-769` and `spec/linked_sessions.md` hide the due prompts when the linked application takes `email`.
  - `build_due_lines` honours the lock (`app/web/views/_workflow_card.py:252-256`). `due_actions` and `sessions_with_something_due` do not (`app/services/due_actions.py:84-114`, `:192-199`), so `lobby_due_session_ids` (`app/web/views/_sessions_table.py:193-199`) still lights the pill.
  - A handoff's create-time Settings file may carry `session.scheduled_activate_at` and the offsets. The operator cannot clear the pill: details 409, a re-send 422 `not_owned`.
  - Reproduced by the assessment's defect read: the same defect is its **D1**.
- ~~**B2**~~ — **Fixed in #4076**: `observe_deadline` closes only a `ready` session. (low, code) — **a draft or validated session past End can be "closed" without expiring.**
  - The orchestrator guards on `is_ready` (`app/services/scheduled_events/__init__.py:342`). `observe_deadline`'s main branch does not (`app/services/session_lifecycle.py:1282`; `_expire_at_end` skips at `:1132`).
  - It is reached by the reviewer GET (`app/web/routes_reviewer/_surface/_context.py:153`) and the operator Instruments GET (`app/web/routes_operator/_instruments.py:76`). A settings import can leave an instrument `accepting_responses` on an editable session (`app/services/session_config_io/_apply_instrument.py:274`).
  - The result is `instrument.closed` and `session.deadline_reached` with no `session.expired`, against `spec/lifecycle.md:505-526`, `:975-979`.
  - Read, not run.
- ~~**B3**~~ — **Done in #4065**: the captions and Activate's warning show nothing under the email lock. (low, code; latent while `RRW_SCHEDULED_SEND` is off) — **the auto-send captions ignore the linked email lock.**
  - `build_auto_send_invites_caption`, `build_auto_send_reminders_caption` and `build_manual_activate_cancellation` (`app/web/views/_workflow_card.py:551-770`) never check `Lock.EMAIL`.
  - A linked session would read "System will dispatch automatically" while the trigger skips every entry. `spec/workflow_card.md:950-1010` needs the linked row too.
- ~~**E1**~~ — **Ruled 2026-11-20: a neutral pill, *Default* until an override is saved, *Customized* after; nothing amber. Done in #4067**, with Validate's coverage row reading the same `email_templates.is_customized`. (medium, author) — **Session Home's Email Template pill never reads *Set up*.**
  - `app/web/views/_setup.py:247` hard-codes `email_invites_set_up=False` under a stale "editor lands in Segment 15" comment. `session_setup_status_row.html:89` therefore always shows amber *Not set up*, however the template stands.
  - `spec/visual_style_rrw.md:210` promises both states.
  - Fix the predicate, or retire the pill.

## 2. For the author

- ~~**B4**~~ — **Ruled 2026-11-20: narrow the spec. Done in #4066**: `spec/lifecycle.md` §7 names the two idempotent transitions and the errors the rest raise. (medium) — **"Every transition is idempotent" holds for two of seven.**
  - `spec/lifecycle.md:794-796` says every state-machine function no-ops when the target state is current.
  - Only `mark_validated` (`app/services/session_lifecycle.py:351`) and `invalidate_session` (`:462`) do. `activate_session`, `expire_session`, `revert_session_to_draft`, `archive_session` and `unarchive_session` raise, and the Workflow routes guard them.
  - Narrow the principle to the two, or make the five idempotent.
- ~~**B5**~~ — **Fixed in #4077**: Release and Stop releasing refuse a session that is not `expired`. (low) — **Release can be stamped on a `ready` session by a direct POST.**
  - The predicate requires `expired`. `release_responses_now` and `stop_responses_release` (`app/services/session_lifecycle.py:339-454`) and their routes refuse only archived and linked sessions.
  - With no End, Release-from is then the review's end, and the next observation closes the session.
  - The service docstring (`:361-366`) admits it, and `spec/lifecycle.md:841` overclaims.
  - Gate on `expired`, or say so.
- ~~**B6**~~ — **Ruled 2026-11-20: retire the promise.** The spec half is done in #4066 (`spec/operations_pages.md` describes the aggregate page); the page's "future segment" help line went in #4067. (low) — **the Responses drill-in promises a per-reviewer breakdown it does not show.**
  - The promise is `spec/operations_pages.md:645`. The page shows aggregate coverage, and its help line says the breakdown "will land in a future segment" (`session_responses_reviewee_detail.html:36-47`).
  - Build it, or retire the promise.
- ~~**E2**~~ — **Ruled 2026-11-20: the roles rule stands. Done in #4066**: `spec/visual_style_rrw.md` drops the forbidding line; no code change. (medium) — **an operator who is also a reviewer sees operator links on reviewer pages.**
  - `spec/visual_style_rrw.md:523` forbids it, but `:341`, `:362` and `:535` say the bar's entries follow roles. `_partials/top_bar.html` keys on `_operator`, so `/me/sessions/...` shows Operator Lobby, Settings and Admin.
  - Choose which rule stands.
- ~~**E3**~~ — **Ruled 2026-11-20: rewrite to the shipped model. Done in #4066**: operator-defined pages, Prev and Next, the short label on the H2 and the page pill. (medium) — **"one page per instrument" is no longer the reviewer surface's principle.**
  - `spec/visual_style_rrw.md:476`, `:545-547`, `:562` and `:678-686` speak of page buttons, tabs and one instrument per page.
  - Pages are operator-defined (`starts_new_page`, `_pages_for_session`) and navigate by Prev, Next and `Page N of M`, as the same file says at `:459` and `:470`.
  - Rewrite the principle.
- ~~**F1**~~ — **Done in #4083**: a short section, §5.19, in the functional spec. (low) — **Ruled 2026-11-20: a short section at intent altitude in the functional spec (what a linked session is, what the application takes, Unlink, owner report emails), pointing at `spec/linked_sessions.md` and `spec/handoffs.md`.** **the functional spec does not mention linked sessions, handoffs, Unlink or owner report emails.**
  - All are user-visible capabilities.
  - A short section at intent altitude, or a deliberate omission.
- ~~**F2**~~ — **Done in #4083**: §9.13 names the six toggles, the owner report emails among them, and the Unit card. (low) — **§9.13 Settings misdescribes the page.**
  - `spec/rrw_functional_spec.md:1202-1207` describes "three per-operator toggles". The Email settings card also holds three report-email toggles (`app/services/operator_settings.py:335-340`), and a read-only Unit card follows (`operator_settings.html:134`).
- ~~**H1**~~ — **Ruled 2026-11-20, revised the same day: the doc is the shared bar's contract for all three applications, cited by section about 70 times, so it moved to `cordware/spec/header_chrome.md`, rewritten as built. Done in #4083.** (low) — **`cordware/spec/header_chrome.md` is a built contract still in `docs/`.**
  - `docs/README.md:26` calls it "proposed, not built". The file itself says built and "retires into `spec/`".
  - Its §1 describes the replaced chrome in the present tense, `:24` cites the removed `reviewer/_top_bar.html`, and `:4` says "envisioned ApplyDesk".
  - Move it into `spec/visual_style_rrw.md` "Top bar", or retire it, and fix the index row.
- ~~**H2**~~ — **Done in #4083**: a dated line in `rrw_design_rationale.md`; the dev-slot rows in their own table. (low) — **Ruled 2026-11-20: keep the rationale as written with one dated line that production has served from the institutional host since 2026-10-31; the dev-slot rows in `docs/security_posture.md` move under a before-the-cutover heading.** **`rrw_design_rationale.md:171`, `:197` read as if the institutional cutover were still ahead.**
  - The sentences are dated 2026-10-16, but nothing says production has served since 2026-10-31.
  - `docs/security_posture.md:556-567` keeps dev-slot rows in a current-looking table.
- ~~**H3**~~ — **Done in #4083**: the claim dropped; `cordware/spec/host.md` points to the private repository. (low) — **Ruled 2026-11-20: drop the claim; what production mounts is the private Cordware repository's record, which `cordware/spec/host.md` points to.** **`cordware/spec/host.md:53-55` makes a claim this repository cannot check.**
  - It says production "carries no `residentialapps/` for now (2026-10-30)".
  - That is about the private deployment, so confirm it or retire it.

## 3. Per-file findings

**A** — the reviewer and participant surfaces:
- ~~**A1**~~ — **Done in #4086**: the view shape is a list of plain dicts and lists `intro_layout`, `response_layout`, `display_layout`, `constraint_by_field_id` and the `stack_*` keys (`completion` stays `GroupCompletion`, a real dataclass in `_status.py`). `spec/reviewer-surface.md:909-950`: the view-shape dict omits `intro_layout`, `response_layout`, `display_layout`, `constraint_by_field_id` and the `stack_*` keys (`app/web/routes_reviewer/_surface/_context.py:597-643`), and names `InstrumentGroup` and `GroupCompletion` where the code passes dicts. Spec.
- ~~**A2**~~ — **Done in #4086**: the closed-window bullet says the preview never shows that state, since it forces `accepting` on. `spec/reviewer-surface.md:1136-1139`: the preview "shows" the closed state; `:1281-1283` and `_context.py:216-229` force `accepting` on. Spec.
- ~~**A3**~~ — **Done in #4086**: the Errors card and the Save / Submit rows name every rejection: number bounds and step, String length, List membership and the held-back governed answer. `spec/reviewer-surface.md:214-215`, `:270`: the Errors card is not only "numeric". It also takes String over `max_length`, List non-members, and the held-back "Kept until {parent} is fixed." rows. Spec.
- ~~**A4**~~ — **Done in #4086**: the heading card renders on a title or on Layout 1 help rows; the H2 only with a title. `spec/reviewer-surface.md:530`: the heading card renders on `heading.title or _help_in_heading`, as `:608-611` says. Spec.
- ~~**A5**~~ — **Done in #4086**: a row shows its status icon only with `submitted_at` set or `show_incomplete_marks` on. `spec/reviewer-surface.md:690-702`: the status icon shows only when `row.submitted_at or show_incomplete_marks` (`review_surface.html:549`). Spec.
- ~~**A6**~~ — **Done in #4086**: Page anatomy item 2 lists the dropped-fields notice, on the reviewer surface and the preview alike. `spec/reviewer-surface.md:1337-1342`: the dropped-fields notice renders on the real surface too (`review_surface.html:56-72`), and Page anatomy does not list it. Write.
- ~~**A7**~~ — **Done in #4086**: Keyboard navigation names the fit script's Enter block as the one `keydown` handler. `spec/reviewer-surface.md:2054-2057`: "no keydown handler" is false. `base.html` blocks Enter in one-line fit boxes, as `:813-815` says. Spec.
- ~~**A8**~~ — **Done in #4086**: Summary sections take the surface's column order (`Group` header, display fields, required marks) and the tag-then-members group cell. `spec/reviewer-surface.md:1549-1556`: the Summary page uses a `Group` header, display-field columns, and tag-then-members order (`summary.html`). Spec.
- ~~**A9**~~ — **Done in #4086**: §4 cites `app/web/templates/_partials/top_bar.html` with `participant_bar`, anchored. `spec/participant_model.md:72`: it cites `reviewer/_top_bar.html`, which no longer exists. The bar is `_partials/top_bar.html`; the path escaped the guard because it is unanchored. Spec.
- ~~**A10**~~ — **Done in #4086**: the README row says 6-column. `spec/README.md:68`: the `/me` dashboard is six columns, not eight. Trim.
- ~~**A11**~~ — **Done in #4086**: the welcome message is plain autoescaped `pre-line` text, no markdown. `spec/audience_and_identity_model.md:349-350`: the welcome message is plain, autoescaped `pre-line` text, not "limited markdown"; `:356-358` already says so. Spec.
- ~~**A12**~~ — **Done in #4086**: the chrome example names the per-instrument status pills, not a tab strip. `spec/audience_and_identity_model.md:520-521`: there is no tab strip; progress is the per-page pills. Spec.
- ~~**A13**~~ — **Done in #4086**: the self-heal runs on every authenticated request that resolves its user row. `spec/audience_and_identity_model.md:124`: the super-admin self-heal runs on every authenticated request (`deps._reassert_super_admin`), not just on sign-in. Spec, optional.

**B** — lifecycle, the Workflow card, assignments, Operations:
- ~~**B7**~~ — **Done in #4087**: the details card does not show Release from / until under the release lock. `spec/lifecycle.md:890-894`: on a linked session Release from and until are not shown, rather than shown as *Off* (`session_detail.html:362-367`, `:430-433`). `spec/session_home.md` is right. Spec.
- ~~**B8**~~ — **Done in #4087**: §5 gates the roster pages on `views.rosters_editable` and gives the lock card its linked branch, and §3.1 names the roster writes' second gate. `spec/lifecycle.md:563-604` (§5, and §3.1's 409 gates): the roster pages gate on `rosters_editable`, which is `is_editable and not Lock.ROSTERS`, narrower than the lifecycle's. The lock card has a fourth, linked branch; `spec/setup_pages.md:295` owns it. Spec.
- ~~**B9**~~ — **Done in #4087**: `mark_validated` raises `not_draft`, and the two release services `archived` and `linked`. `spec/lifecycle.md:82-98`: `mark_validated` also raises `not_draft`, and the release services raise `archived` and `linked`. Spec.
- ~~**B10**~~ — **Done in #4087**: the handoff status builder's `return_to="handoff"` is named, with why no POST carries it. `spec/workflow_card.md:34-63`: `views/_handoffs.py:96` builds the card's context with `return_to="handoff"`, which is in neither allowlist. One line. Write.
- ~~**B11**~~ — **Done in #4087**: a Band-1 save resets the flag on the two transitions `resolve_exclude_self_reviews` names. `spec/assignments.md:414-416`: `exclude_self_reviews` is reset on a Band-1 save (`resolve_exclude_self_reviews`). `spec/instruments.md:607-640` is right. Spec.
- ~~**B12**~~ — **Done in #4087**: the count line counts the matching pairs and never the session's total. `spec/assignments.md:1047`, `:1106`: the count line never shows `M` (`views/_preview_counts.py:68-100`). Spec.
- ~~**B13**~~ — **Done in #4087**: the warning also fires with no rows and before Generate. `spec/assignments.md:1473`: `assignments.no_included_pairs` also fires with no rows and before the first Generate (`validation/_assignments.py:41`). Spec.
- ~~**B14**~~ — **Done in #4087**: `skipped_inactive` counts only skipped rows currently excluded. `spec/assignments.md:807`: Activate counts a skip only when the row's `include` is currently False (`assignments/_generate.py:54-114`). Spec.
- ~~**B15**~~ — **Done in #4087**: an unloadable rule set's row keeps its counts, with no `stale` pill. `spec/assignments.md:909`: an unloadable rule set keeps its generated and included counts (`views/_assignments.py:200-250`). Spec.
- ~~**B16**~~ — **Done in #4087**: `"both"` groups every pair of the reviewer's, inactive reviewees included. `spec/assignments.md:624`: the `"both"` sentinel groups every pair, inactive reviewees included (`_group_reconciliation.py:221-250`). Spec.
- ~~**B17**~~ — **Done in #4087**: the Send note is omitted under the `invitation_send` lock. `spec/operations_pages.md:170-180`: the Send note is omitted under the linked `invitation_send` lock (`session_invitations.html:77-83`). Spec.
- ~~**B18**~~ — **Done in #4087**: columns 7-8 render `—` at a zero total and an incomplete Required Fields is `pill-empty`. `spec/operations_pages.md`, Invitations columns 7–8: Progress and Required Fields render `—` at a zero total, and an incomplete Required Fields is `pill-empty`. Spec.
- ~~**B19**~~ — **Done in #4087**: the handoff rows include the re-send route and its gate. `spec/permissions.md:143-144`: the handoff rows miss `POST /operator/handoffs/{transfer_id}/update` (`routes_operator/_quick_setup.py:1739`); `spec/handoffs.md:37` lists it. Spec.
- ~~**B20**~~ — **Done in #4087**: the segment, rung and dated-ruling provenance is gone from the linked-session text, the two rulings' reasons kept. Segment, rung and dated-ruling provenance in the new linked-session text of `spec/instruments.md`, `spec/operations_pages.md`, `spec/workflow_card.md`, `spec/lifecycle.md:954`, `spec/session_home.md` and `spec/setup_pages.md`. Grep `tests/` before cutting. Trim.

**D** — data in and out:
- ~~**D1**~~ — **Done in #4088**: `instruments[n].order` is parsed, a non-integer refused in phase 1, its value ignored. `spec/csv_contracts.md:993-994`: the `instruments[n].order` cell is parsed, so a non-integer is a phase-1 error (`_apply_instrument.py:272-273`); only the stored value is ignored. Spec.
- ~~**D2**~~ — **Done in #4088**: the cited lines state the rule without segment, rung or dated-ruling tags. Provenance in `spec/csv_contracts.md:388`, `:396`, `:706`, `:712`; `spec/handoffs.md:3-5`, `:109`, `:119-134`, `:173`, `:194`; `spec/rehydrate.md:406`; and the `spec/README.md` handoffs row. Trim.

**E** — UI and visual style:
- ~~**E4**~~ — **Done in #4088**: the strip drops the Email Template pill under the `email` lock and ends with *Linked: {name}*. `spec/visual_style_rrw.md:210-213`: the status strip hides the Email Template pill under the linked `email` lock, and adds a *Linked: {name}* pill. Spec.
- ~~**E5**~~ — **Done in #4088**: both H1 lines read `Operator Lobby`. `spec/visual_style_rrw.md:271`, `:391`: the lobby H1 is `Operator Lobby`, as `spec/sessions_overview.md` says. Spec.
- ~~**E6**~~ — **Done in #4088**: the User Lobby is the six-column table, pointing at `spec/reviewer-surface.md`. `spec/visual_style_rrw.md:441-445`: the review list is the six-column table, not "cards". Point at `spec/reviewer-surface.md`. Spec.
- ~~**E7**~~ — **Done in #4066.** `spec/visual_style_rrw.md:477`: "Dirty-state" names no heading; the heading is "Save button state". Spec.
- ~~**E8**~~ — **Done in #4088**: the examples quote the invite 404 and `pre_open.html`'s "This review is not currently open". `spec/visual_style_rrw.md:504-521`: the error wording has drifted from `pre_open.html` and the invite 404. Spec.
- ~~**E9**~~ — **Done in #4088**: the cited lines drop their segment and rung tags. Provenance in `spec/ui_elements.md:881`, `spec/visibility_policy.md:201`, `spec/audience_and_identity_model.md:362`, `:506` and `spec/email_infra_options.md:193`, `:393`. Trim.

**F** — architecture, permissions, identity, the functional spec and the Cordware specs:
- ~~**F3**~~ — **Done in #4088**: the `counts` list names `session.handoff_updated`. `spec/architecture.md:1025-1032`: the `counts` envelope list omits `session.handoff_updated` (`app/services/audit.py:443`). Spec.
- ~~**F4**~~ — **Done in #4088**: the cited lines drop their findings and segment tags. Provenance in `spec/architecture.md:947` and `spec/rrw_functional_spec.md:979`. Trim.
- ~~**F5**~~ — **Done in #4088**: all three packages' `tests/` folders are exempt from the `cordware.main` check. `cordware/spec/host.md:306-307`: the import check exempts the `tests/` folders of all three packages (`cordware/tests/test_import_boundary.py:113-123`), not only Residential's. Spec.

**H** — `docs/` and the root documents:
- ~~**H4**~~ — **Done in #4085**: the host's shape names Apply Desk among the applications it mounts. `docs/deployment.md:14-16`: the host mounts Apply Desk too (`cordware/main.py:74-100`). Doc.
- ~~**H5**~~ — **Done in #4085**: the 401 sentence no longer says the Residential applications serve only health paths. `docs/local_setup.md:93-95`: Residential serves pages, not only health. Doc.
- ~~**H6**~~ — **Done in #4085**: an unset `CORDWARE_APPS` mounts all five registered applications and `/` lists them all. `docs/local_setup.md:177-183`: an unset `CORDWARE_APPS` mounts all five applications, and `/` lists them. Medium-low. Doc.
- ~~**H7**~~ — **Done in #4085**: the README names all five mounts and says `/` lists all five, or only RRW with `CORDWARE_APPS=reviewrobin`. `README.md:137-141`: the same staleness as H5 and H6. Doc.
- ~~**H8**~~ — **Done in #4085**: pyright checks the five test trees. `README.md:176-179`: pyright checks five test roots (`pyproject.toml`), not four. Doc.
- ~~**H9**~~ — **Done in #4085**: the residential lane requires every `*_browser.py` in `residentialapps/tests/`, with no list to go stale. `README.md:195-200`: the residential lane runs all five Residential browser files, not three. Doc.
- ~~**H10**~~ — **Done in #4085**: §2 is four entries, and the parenthetical records that the count lagged twice. `docs/unenforced_conventions.md:513`: §2 has four entries, not three. Doc.
- ~~**H11**~~ — **Done in #4085**: the host's `/health` and each mounted application's are meant to be excluded, the host's setting (`docs/deployment.md`), with no dangling "(below)". `docs/security_posture.md:384-388`: only the host `/health` is excluded, and "(below)" points nowhere. `docs/deployment.md:38` says each mount's `/health`. Doc.
- ~~**H12**~~ — **Done in #4085**: the figure is re-taken (`len(SPEC_COVERAGE)` is 31) and stated with its commit, `ff05c7a02`. `rrw_sdd_in_practice.md:152`: `SPEC_COVERAGE` maps 31 feature modules, not 30. Date the figure, or re-take it. Doc.
- ~~**H13**~~ — **Done in #4085 and #4091**: Step 7 says seventeen tests, sixteen passing as exported (#4085); the kit's manifest in `tools/practice_kit.py` and its table say the contrast audit's 14 of 15 pass (#4091). `new_project_practices_setup.md`, Step 7 and the kit table: the contrast-audit group is 17 tests (15 + 2), not 16. Doc.
- ~~**H14**~~ — **Done in #4085**: only the foreign keys from sessions, session operators and audit events lack `ON DELETE`; the rest cascade or set null. `docs/operations_runbook.md:63-65`: some foreign keys to `users.id` do cascade or set null (`rehydrate_stash`, `directory_lookup`, `held_upload`, `data_shape`). The warning stands; the generalization does not. Doc.
- ~~**H15**~~ — **Done in #4085**: R1's "Where." says the group-pair columns were the precedent named when it was written, have no reader or writer, and the verdict shipped as `cached_reconcile_stamp`. `docs/performance.md:634-638`: R1 calls `instruments.cached_group_pair_count` a working precedent, but `docs/database.md:239` says it has no reader or writer. Mark R1 as history. Doc.

