# Session round-trip coverage

**What survives when a session's configuration is exported and
re-imported — and what silently doesn't.** This is the authoritative
coverage matrix for the three round-trip mechanisms. It exists because
"export the settings and re-import them" is load-bearing for backup /
restore, porting a session between environments, cloning, and the
[rehydrate](rehydrate.md) feature (built, behind the `rehydrate_enabled`
flag) — and several hand-set settings
do **not** come back.

Companion to `spec/settings_inventory.md` (the full index of every
persisted setting). Where that doc's §10 coverage table and this doc
disagree, **this doc governs** — it is the field-by-field matrix, and it
covers several config surfaces the inventory's matrix does not name (view
policies, observer cohort rules, `band1_touched_links`, reviewer
`profile_link`).

## Scope

- **In scope:** per-session *configuration* and *populations* — everything
  an operator sets by hand.
- **Out of scope, by design:** reviewer-typed **responses** and the
  **audit log** (data, not config); per-operator **UI state** (sort
  cookies, column-toggle localStorage — see `settings_inventory.md` §7);
  deployer **env vars**; and machine-derived runtime state (`status`,
  `activated_at`, `deadline_closed_at`, `cached_*`).

## The three mechanisms

| Mechanism | Direction | Carries | Entry points |
|---|---|---|---|
| **Settings CSV** | `session_config_io.serialize_session_config` → `apply_session_config` | Config only (no rosters, no data). The `field,value,data_type` file. | Export `GET …/export/settings.csv`; import Quick Setup's Settings slot / `POST …/import-config` |
| **Roster CSVs** | `extracts/*_extract.py` → `csv_imports` / `relationships` | Reviewers, reviewees, observers, relationships | Per-entity export routes; Quick Setup / Setup-page uploads |
| **Clone** | `session_clone.clone_session` (in-DB, no CSV) | Config graph; `"all"` mode adds rosters | Lobby row-expander → Duplicate / Duplicate settings only |

`rehydrate` composes the settings CSV + roster CSVs + the responses
importer; its coverage is the union of the first two columns below plus
responses. See `spec/rehydrate.md`.

**Legend:** ✅ round-trips · ⚠️ partial / asymmetric (see notes) · ❌ lost ·
— not applicable.

## Coverage matrix — configuration

### Session metadata (`sessions`)

| Setting | Settings CSV | Clone | Notes |
|---|:--:|:--:|---|
| `name`, `code`, `description`, `deadline`, `help_contact` | ✅ | ✅ | Settings-CSV applies these only when the target is empty (fallback semantics); clone rewrites name→"Copy of …", derives a unique code, resets deadline |
| `display_timezone`, `self_reviews_active` | ✅ | ✅ | Force-applied. The session's `self_reviews_active` only seeds a new instrument's own flag (below), so it reaches no imported instrument whose block carries one |
| `email_template_overrides` (12 keys + `responses_received_enabled`) | ✅ | ✅ | Whole-JSON replace |
| `scheduled_activate_at`, `responses_release_at`, `responses_release_until`, `invite_offsets`, `reminder_offsets`, `archive_offset` | ✅ | ❌ *(by design)* | Clone resets the schedule **on purpose** — a clone is a fresh cycle the operator re-schedules, like the deadline. Settings-CSV round-trips these for backup / restore |
| `retention_exception`, `retention_overrides` | ✅ | ✅ | Clone copies retention config |
| **`relationships_enabled`, `observers_enabled`** | ✅ | ✅ | Both paths carry them — a cloned "all"-mode session's copied observer / relationship rows would otherwise be hidden by a `False` toggle |
| `symmetric_review` | ✅ | ✅ | Settings-CSV turns it on only while both rosters are empty, else leaves it off; off clears the mirror links (`spec/csv_contracts.md` §3.3). Clone copies the flag and points the copied reviewees' `mirrors_reviewer_id` at the copied reviewers |
| `reviewer_self_fields` | ✅ | ✅ | Force-applied. The Settings CSV row `session.reviewer_self_fields` is a JSON list: blank restores NULL (the default), `[]` restores "nothing", so a cleared selection and an unset one stay distinct. Clone copies the column as it stands |
| `reviewee_self_fields` | ✅ | ✅ | As `reviewer_self_fields`, row `session.reviewee_self_fields`: blank restores NULL (the default), `[]` restores "nothing" |
| `observer_self_fields` | ✅ | ✅ | As `reviewer_self_fields`, row `session.observer_self_fields`: blank restores NULL (the default), `[]` restores "nothing" |
| `assignment_mode` | ❌ | ❌ | Machine-derived: the Settings CSV drops it, and a clone starts NULL because it copies no assignment rows |
| `status`, `activated_at`, `created_by_user_id` | — | — | Runtime / identity — intentionally reset |
| `linked_app` | — | — | Which linked application the session belongs to, set by a handoff alone (`spec/linked_sessions.md`). An import leaves the target's own; a clone is native |
| `public_id`, `form_key` | — | — | Handle / secret, carried by neither. The Settings CSV does not export them, and its apply leaves the target session's own. A clone draws fresh ones from the column defaults, as every new session does |

### Instruments (`instruments`)

| Setting | Settings CSV | Clone | Notes |
|---|:--:|:--:|---|
| `name`, `short_label`, `description`, `sort_display_fields`, `group_kind`, `rule_set_id` (by name), `column_widths`, `starts_new_page`, `band2_state` | ✅ | ✅ | Full config round-trip both paths. `sort_display_fields` and `column_widths` name fields by id, so both paths re-point them at the copy's fields: the clone through its id maps, the Settings CSV by field position (`spec/csv_contracts.md` §3.3). `band2_state` leaves its session without `sample_group_member_ids`, the preview's reviewee ids, on both paths and on import; the next Refresh recomputes them |
| `accepting_responses` | ✅ | ❌ | Settings-CSV restores the runtime open/closed flag; clone resets it (fresh draft) |
| `order` | ⚠️ | ✅ | Settings-CSV serializes + parses it but **apply ignores it**: the `instruments[n]` number decides, stored as its 0-based rank. The cell round-trips because the export writes the 0-based position, not the stored value |
| **`band1_touched_links`** | ✅ | ✅ | `instruments[n].band1_touched_links` in the Settings CSV; clone copies the column |
| **`self_reviews_active`** (the Assignments page's Self review toggle) | ✅ | ✅ | `instruments[n].self_reviews_active` in the Settings CSV; an older file without the row, or a blank cell, seeds it from the file's `session.self_reviews_active`. Clone copies the column |
| **`intro_layout`** (the Instruments card's layout chip) | ✅ | ✅ | `instruments[n].intro_layout` in the Settings CSV, an `enum` row; an absent row or blank cell leaves the default `layout_1`, an unknown value is refused. A stored value outside `INTRO_LAYOUTS` exports as `layout_1`. Clone copies the column |
| **`response_layout`, `display_layout`** (the *Responses* and *Display fields* chips) | ✅ | ✅ | As `intro_layout`, against `RESPONSE_LAYOUTS` (default `columns`) and `DISPLAY_LAYOUTS` (default `across`) |
| `linked_mode` (a linked instrument's type) | ✅ | ✅ | Exported only when it is not the default `locked` (`spec/csv_contracts.md` §3.3). Inert unless the session is linked |
| `held_field_keys` (a linked application's fields) | ❌ | ✅ | In no CSV: written by the handoff's create and re-send alone. Inert unless the session is linked |
| `session_seq` (the stable `Instrument_{N}` number) | ⚠️ | ✅ | Not in the Settings CSV. Import rebuilds the instruments and the column default numbers them 1…n in file order, so a gap (1, 3) or a post-drag sequence (1, 3, 2) comes back renumbered. Clone copies the value verbatim. Both satisfy `uq_instruments_session_seq` (one number per instrument within a session): the import's 1…n are distinct, and the clone's values were unique in the source |
| `deadline_closed_at`, `cached_group_pair_count/_stamp` | — | — | Runtime / cache |
| `cached_reconcile_stamp/_stale/_eligible/_self_reviews_excluded` | — | — | Cache. Not in the Settings CSV; the import rebuilds the instruments, so they start NULL, a miss. Clone copies them with the rest of the row, but the stamp hashes the roster and rule-set rows by id, so a copied verdict whose inputs differ reads as a miss and is recomputed |

### Instrument display fields (`instrument_display_fields`)

| Setting | Settings CSV | Clone | Notes |
|---|:--:|:--:|---|
| `source_type`, `source_field`, `visible` | ✅ | ✅ | |
| `label` | ❌ | ⚠️ | Not serialized; import tolerates + drops the row if a bundle carries one → always restored empty. Clone copies the (dead) column |

### Instrument response fields (`instrument_response_fields`)

| Setting | Settings CSV | Clone | Notes |
|---|:--:|:--:|---|
| `field_key`, `label`, `response_type`, `required`, `help_text`, `help_text_visible`, `data_type`, `min`, `max`, `step`, `list_csv`, `visible` | ✅ | ✅ | Inline bounds carried on the response-field row |
| `validation` (JSON) | ⚠️ | ✅ | Settings-CSV **recomputes** it from the inline bounds on import (derived, not carried); clone copies it verbatim |
| **`scale`, `scale_labels`** | ✅ | ✅ | `spec/csv_contracts.md` §3.3 |
| **`branch_mode`** (a parent's `show` / `require`; null reads `show`) | ✅ | ✅ | The Settings CSV exports `require` or blank and imports `require`, `show` or blank (`spec/csv_contracts.md` §3.3); clone and **Replicate instrument** copy it |
| **`branch_parent_id`, `branch_op`, `branch_value`** (branching) | ✅ | ✅ | The parent goes by `field_key` in the Settings CSV (`spec/csv_contracts.md` §3.3), since ids don't survive an export; clone re-points the parent at its own clone via `response_field_map`. **Replicate instrument** (a same-session duplicate, not a session-porting mechanism) also copies the condition and re-points the parent at its copy |

### Instrument visibility policies (`instrument_view_policies`)

| Setting | Settings CSV | Clone | Notes |
|---|:--:|:--:|---|
| `audience`, `while_ongoing_granularity/_identification`, `after_release_granularity/_identification` (a retired `observer_tag` row in an older bundle is accepted and dropped, and a retired reviewer `summarized` released cell is read as off) | ✅ | ✅ | Settings-CSV carries the visibility grid (`instruments[n].view_policies[<audience>].*`, recreated in the instrument rebuild). Clone copies it through the visibility editor's writer, as Replicate does, so each cell is checked against the per-cell rule. **The import validates each `(audience, window)` cell** against the same table the editor uses and rejects the whole apply on an illegal one (`spec/visibility_policy.md` §3.1). A round-trip is unaffected: every stored cell is legal — the editor writes only legal ones, and the `ck_view_policy_cell` constraint refuses any other (`spec/visibility_policy.md` §3.1) — and an off cell exports as two empty strings that parse back to `None` |
| `after_release_reviewer_identity` (reviewee and observer rows) | ✅ | ✅ | Settings-CSV carries it as `instruments[n].view_policies[<audience>].after_release_reviewer_identity`; empty is the default and a bad value is refused (`spec/csv_contracts.md` §3.3). Clone and Replicate copy it with the row; a stored value invalid for its audience is not carried (`spec/visibility_policy.md` §4). |

### Rule sets (`session_rule_sets`)

| Setting | Settings CSV | Clone | Notes |
|---|:--:|:--:|---|
| `name`, `description`, `combinator`, `exclude_self_reviews`, `seed`, `rules_json` | ✅ | ✅ | `exclude_self_reviews` is operator-settable and load-bearing: the rule *engine* still hardcodes `False`, but the generator honors the column after the pair fan-out, so a round-tripped `True` changes which rows generate |

### Field labels (`session_field_labels`)

The **roster CSV header** is the sole round-trip carrier (see
`spec/csv_contracts.md` §1a): a tag friendly label rides on its column
as a `ReviewerTag1.<label>` suffix, import ↔ export **symmetric**. The
Settings CSV carries no `field_labels.*` row, and one in an older bundle
is silently ignored on apply rather than failing the import.

| Setting | Roster CSV | Settings CSV | Clone | Notes |
|---|:--:|:--:|:--:|---|
| `reviewer/reviewee.tag_1..3`, `pair_context.1..3` | ✅ | ❌ | ✅ | Roster header suffix (import upserts, bare header / absent column clears — mirrors the roster's wipe-and-replace). Clone copies all |

### Data shapes (`data_shapes`)

| Setting | Settings CSV | Clone | Notes |
|---|:--:|:--:|---|
| `name`, `axis`, instrument/response-field refs (portable), `column_chip_slots`, `self_review_handling`, `include_empty_rows` | ✅ | ✅ | Clone copies data shapes (scope chips re-pointed at the clone's instrument + response field); settings-CSV round-trips them via portable refs — the instrument by `short_label`, else by its `instruments[n]` number, so an unlabeled instrument's shape keeps its scope (`spec/settings_inventory.md` §10) |

### Session tags (`session_tags`)

| Setting | Settings CSV | Clone | Notes |
|---|:--:|:--:|---|
| `tag` | ⚠️ | ✅ | `session_tags[i].tag` in the Settings CSV, wipe-and-replace; clone copies them. **One import path overrides the bundle**: a Settings CSV uploaded through the Create page alongside a non-empty Tags box loses its `session_tags[]` rows, because the typed box writes after the bundle by design (`spec/csv_contracts.md` § *Settings CSV — apply precedence*). Every other path round-trips them unconditionally, the empty box included. **Import lowercases**, so a tag stored with capitals comes back lower case. |

### Populations — reviewers / reviewees / observers / relationships

| Setting | Roster CSV | Clone (`all`) | Notes |
|---|:--:|:--:|---|
| Reviewer `name`, `email`, `profile_link`, `tag_1..3` | ✅ | ✅ | |
| Reviewer `end_at`, `closed_early_at`, `last_opened_at` | ❌ | ❌ *(by design)* | The reviewer's own End, *Close now* and last-opened time belong to the source's cycle; a carried *Close now* would lock the reviewer out of the clone |
| Reviewee `name`, `email_or_identifier`, `profile_link`, `tag_1..3` | ✅ | ✅ | |
| Reviewer / Reviewee **`status`** (active vs inactive) | ✅ | ✅ | The roster CSVs carry a `Status` column (blank/absent → active); clone preserves status |
| Reviewee `results_acknowledged_at` | ❌ | ❌ | Participant-set; carried by no CSV and not cloned |
| Observer `email`, `display_name`, `tag_1` | ✅ | ✅ | Clone copies observers in `"all"` mode (Duplicate) |
| Observer **`status`** | ✅ | ✅ | `parse_observer_csv` reads back the `Status` the extract emits; clone copies it |
| Observer **`cohort_rule`** (JSON) | ✅ | ✅ | Round-trips via the observers CSV's `CohortRule` column, re-validated through `CohortRuleSet` on import. Clone copies the JSON as is — a rule holds no roster ids, only tag fields and observer attributes |
| Relationship refs, `tag_1..3`, `status` | ✅ | ✅ | `status` round-trips by both paths, as it does for reviewers, reviewees and observers above |

### Assignments (`assignments`) — derived

| Setting | Any path | Notes |
|---|:--:|---|
| **Manual per-pair include overrides** (`Assignment.include`, set via the Assignments page's bulk Activate / Inactivate) | ❌ | **Gap — no path, and not reproducible.** Not exported: the coverage CSV emits column labels only, no row data, and there is no assignments importer at all. Clone doesn't copy assignments, and **regenerating from the rule set recomputes `include`** — the instrument's `self_reviews_active` for a self-review pair, `False` when either side is inactive, otherwise `True` — discarding the override. Matches the `spec/rehydrate.md` caveat |
| `is_self_review`, `created_by_mode` | — | Engine-derived, not operator overrides |

### Permissions (`session_operators`)

| Setting | Settings CSV | Clone | Notes |
|---|:--:|:--:|---|
| `role` (owner / manager) | ❌ | ❌ | Only the acting operator's owner row is created; co-operator grants aren't carried by any config path |

## Not covered by any round-trip — the gap list

The settings an operator can set that survive **no** export/import path
(and, where relevant, aren't reproducible by regeneration):

1. **Assignment row status does not round-trip** (`Assignment.include`,
   the Assignments page's bulk Activate / Inactivate) — no export, no
   clone, and regenerating resets it to `True`. **This is the one place
   the author's contract is knowingly unmet**: *"individual rows can be
   turned inactive, and that's the extent of operator manual work and
   export import round trip."* Inactivation is the whole manual surface,
   and it is the part that does not survive a round trip.
   **Carrying it is deferred future work.**
2. **Session-operator role grants** — co-operators aren't carried by any
   config path; only the acting operator's own owner row is created.

Covered by **one** path but lost by another (footguns when you pick the
wrong tool):

3. **Scheduling anchors** stay clone-reset **by design** — a clone is a
   fresh cycle the operator re-schedules. The Settings CSV round-trips
   them, so use it, not clone, for backup / restore.
4. **`assignment_mode`** travels by neither mechanism. The Settings CSV
   drops it as machine-derived, and a clone starts NULL rather than
   copying it: a clone carries no `Assignment` rows, and NULL is how
   this codebase says *never Generated* — the state the delete-all path
   restores, and the one three validation rules skip on. There is no
   `library_origin_id` to carry — that column, its FK and its index were
   dropped with the rule-set library, so neither mechanism has anything
   to omit.

## Asymmetries and footguns

Places where a value *looks* carried but isn't faithfully restored:

- **`instruments[n].order`** — serialized + parsed, but apply ignores it;
  the `[n]` number is authoritative *by design* (`spec/csv_contracts.md`
  §3.3). Renumbering the blocks reorders the instruments; moving rows
  without renumbering does not, and the `order` cell is informational.
  Both sides use the 0-based position, so the cell is byte-stable even
  for a session whose stored orders are not 0..n-1.
- **`display_fields.label`** — a dead column: not serialized, import
  tolerates + drops it, always restored empty (`spec/csv_contracts.md`
  §3.3).
- **`response_fields.validation`** — recomputed from inline bounds on
  import, not carried (fine as long as inline bounds are present).
- **Field labels outside the tag allowlist** — only the nine labelable tag
  columns take a label suffix on export (`field_label_csv._LABELABLE_COLUMNS`),
  so nothing is exported that import would reject.
- **Roster `Status`** — all four roster CSVs (reviewers, reviewees,
  observers, relationships) round-trip `status`; blank/absent → active.
- **`status` / `assignment_mode` session rows** — settings-CSV drops them
  on import even if hand-added to the file.

## Recommendations

Ordered by user-visible impact:

1. **Manual assignment overrides** (gap 1) — only worth an importer if
   field use shows operators rely on hand-toggling pairs; otherwise
   document that assignments always regenerate from rules.

## References

- Settings CSV: `app/services/session_config_io/` (`_serialize.py`,
  `_apply*.py`, `_rows.py`).
- Roster CSVs: `app/services/extracts/{reviewers,reviewees,observers,relationships}_extract.py`,
  `app/services/csv_imports/`, `app/services/relationships.py`.
- Clone: `app/services/session_clone.py`.
- Assignments: `app/services/assignments/` (`_generate.py`,
  `_coverage.py`), `app/web/routes_operator/_assignments.py`.
- Full setting index: `spec/settings_inventory.md`.
- Consumer: `spec/rehydrate.md`.
