# Sweep — corpus (2026-12-23)

**Swept:** 2026-12-23 at `8979e4543` (#4501) · **Scope:** `spec/`, `docs/`, the root
practice docs, the `guide/` indexes and ledgers, `cordware/spec/`, and each
application package's `spec/`, `docs/` and README · **Previous sweep:**
`guide/archive/sweep_2026-11-20_corpus.md` · **Trigger:** due by the cadence, 691
merges of 500 (33 of 56 days).

<!-- sweep-scope: corpus -->

Nine read-only reads, split by area; **none edited a file in scope.** Five
covered Review Robin and Cordware (register ids A–E), three Apply Desk (F, FA,
FB; the last two took page behavior against the code, which the first had left
unverified) and one Residential and Utilities (R, U). Findings are rows of
`guide/findings_2026-12-23_corpus.md` and of each package's own
`guide/findings_2026-12-23.md`. The codebase assessment ran beside it at the same
commit: `guide/codebase_assessment_23dec.md`.

## 0. Carried forward

| Finding | From | Age | Now | Note |
|---|---|---|---|---|
| old D4: `responses_import._stage` overwrites duplicate rows | 2026-10-03 | 81 d | carried | Rehydrate, `guide/deferred_consolidated.md`. |
| old D19: Rehydrate is incomplete | 2026-10-01 | 83 d | carried | Same entry. |

The five 2026-11-20 registers closed on 2026-11-21 with nothing open.

## 1. Write or deepen

- `spec/roundtrip_coverage.md`: ten columns added since the matrix was drawn (**D2**).
- `spec/settings_inventory.md`: a reviewer's own End and *Close now* (**A4**), and the linked-instrument columns (A5).
- `spec/permissions.md`: the handoff discard route (**A3**).
- `spec/operator_button_audit.md`: five live buttons with no row (**C1**).

## 2. Update in place

**Bold** is medium or high. Rows for the author are marked *(a)*, code *(c)*, trims *(t)*.

- `spec/lifecycle.md`: **B3**, B6, B10, B14 *(t)*.
- `spec/workflow_card.md`: **B4**, B9, B13 *(t)*, B14 *(t)*.
- `spec/reviewer-surface.md`: **A1**, **A2**, A6.
- `spec/role_landing_and_visibility.md`: **A1**.
- `spec/permissions.md`: A7, A10 *(t)*.
- `spec/settings_inventory.md`: A8, A9, A10 *(t)*.
- `spec/email_infra_options.md`: **B1** *(a)*, **B5** *(a)*, B8, B12 *(t)*, B14 *(t)*.
- `spec/email_template_editor.md`: **B2**, B11, B14 *(t)*.
- `spec/operations_pages.md`: B7 *(a)*.
- `spec/operator_ui_concept.md`: **C2**, C7, C8.
- `spec/instruments.md`: C3 *(c)*, C4, C5, C15 *(t)*.
- `spec/session_home.md`: C6 *(a)*, C15 *(t)*.
- `spec/sessions_overview.md`: C9, C10.
- `spec/quick_setup_card_spec.md`: C11, C15 *(t)*.
- `spec/operator_button_audit.md`: C12, C13, C15 *(t)*.
- `spec/setup_pages.md`: C14.
- `spec/architecture.md`: **D3**, D8, D9, D10.
- `spec/rrw_functional_spec.md`: **D3**, **D4**, **D5**, D11.
- `spec/csv_contracts.md`: D12. `spec/handoffs.md`: D13. `spec/rehydrate.md`: D14 *(t)*.
- `spec/visual_style_rrw.md`: **E2**, E11, E13, E14.
- `spec/visual_style_general.md`: E12 *(a)*.
- `spec/ui_elements.md`: E15, E16, E17 *(t)*.
- `cordware/spec/host.md`: **D6**, **D7**. `cordware/spec/header_chrome.md`: D15 *(t)*.
- `docs/security_posture.md`: **E3**, **E4**.
- `docs/local_setup.md`: E25. `docs/unenforced_conventions.md`: E27 *(t)*.
- `CONTRIBUTING.md`: E19, E27 *(t)*. `README.md`: E26. `tools/README.md`: E18.
- `CLAUDE.md` / `AGENTS.md`: **E10** *(a)*, E21.
- `rrw_sdd_in_practice.md`: E20. `new_project_practices_setup.md`: **E9**.
- `.claude/skills/babysit-merge/SKILL.md`: **E1** (high).
- `guide/deferred_consolidated.md`: **E5**, **E6**, **E7** *(a)*, E22, E23, E24 *(t)*.
- `guide/todo_master.md`: **E8**.
- **Apply Desk:** `applydesk/spec/applications.md` has most of the rows, then
  `applydesk/spec/architecture.md` and `applydesk/spec/permissions.md`; its README,
  todo list and three findings ledgers have six.
- **Residential:** `residentialapps/spec/applications.md`,
  `residentialapps/spec/architecture.md`, `residentialapps/docs/graph_learnings.md`,
  `residentialapps/docs/residentialapps_email_identity_matching.md`, its README.
- **Utilities:** its three specs and its README.

One row is a code defect with no prose to fix: **D1**, high (Duplicate carries
*Close now* into the copy).

## 3. Consolidate

- `spec/reviewer-surface.md`'s two account-menu lists into `spec/visual_style_rrw.md` "Top bar" (A6).
- `applydesk/spec/permissions.md`'s audit event list into `applydesk/spec/architecture.md` "Audit" (F12).

## 4. Retire

- ~~Utilities' U1 browser walkthrough, once walked and ruled (U1).~~ Walked and retired 2026-12-24; R3 is in Utilities' browser register.
- `spec/email_infra_options.md` Option B's pre-build plan (B12).

## 5. Move

None.

## 6. Read, no action

- **`spec/`:** `spec/README.md`, `spec/assignments.md`, `spec/audience_and_identity_model.md`,
  `spec/color_tokens.md`, `spec/extract_data.md`, `spec/linked_sessions.md`,
  `spec/participant_model.md`, `spec/session_owners.md`, `spec/sort_by_reviewee.md`,
  `spec/timezone_display.md`, `spec/validate_page.md`, `spec/visibility_policy.md`.
- **`docs/`:** `docs/README.md`, `docs/database.md`, `docs/deployment.md`,
  `docs/interoperability_example.md`, `docs/known_limitations.md`,
  `docs/operations_runbook.md`, `docs/performance.md`, `docs/setup_codespaces.md`,
  `docs/sample_data/basic_cohort/README.md`.
- **Root and `guide/`:** `constitution.md`, `rrw_design_rationale.md`, `guide/README.md`,
  the `segment-plan` skill, the `diff-reviewer` agent.
- **`cordware/`:** `cordware/spec/identity.md`, its `docs/`.
- **Packages:** `applydesk/spec/data_and_visibility.md`,
  `applydesk/docs/photo_field_design.md`, Residential's two UI specs and its roles
  and confidentiality docs; every frozen document is still labeled frozen.

## 7. Not read

- **Nothing ran in a browser**, so layout, focus and script behavior rest on search
  and sampling: the Instruments page's script, `spec/ui_elements.md`'s behavioral
  prose, Residential's visual figures, Apply Desk's Process page claim by claim.
- **Long specs were read whole but verified by sample.** Claims about code this
  window did not change rest on the last sweep.
- **`spec/settings_inventory.md`** §9 and §10 were skimmed.
- **External facts** in `spec/email_infra_options.md` Options A–D, and the private
  deployment's.
- **Frozen documents' bodies**, and closed plans in the archives.

## Headline numbers

| | |
|---|---|
| In scope | 80 live documents (57 RRW `spec/`, `docs/` and root; 3 `cordware/spec/`; 20 package), plus the `guide/` indexes and ledgers |
| Findings | 145: Review Robin and Cordware 81, Apply Desk 47, Residential 8, Utilities 9 |
| High | 2: D1 (code), E1 (the merge skill's false deploy claim) |
| Medium | 39: Review Robin 26, Apply Desk 10, Residential 2, Utilities 1 |
| Not counted here | the defect reads: 5 rows in Review Robin, 16 in the packages, and 4 seen beside the browser checks (S1–S4) |
| Carried in / closed / still open | 2 / 0 / 2 |

## Entry-point commands

- **Staleness and the trigger:** `python3 tools/close_check.py --stale`.
- **Dropped commitments:** `python3 tools/close_check.py --archived`.
- **The window:** `git diff --stat 6003c8084..8979e4543 -- spec docs cordware/spec '*.md'`.
