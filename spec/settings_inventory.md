# Settings inventory

**A single-stop reference for every setting Review Robin Web persists
on a user's behalf.** Each section names where the setting lives
(table + column / cookie / localStorage key), the UI surface that
edits it, and the canonical spec doc that describes its semantics
in detail. When a setting moves or grows, this file is the index
that should be updated alongside the per-page spec.

> **Scope.** Operator- and per-session settings the operator sets
> through the UI, plus the small handful of browser-local UI-state
> primitives (cookies / localStorage / URL params) that the operator
> implicitly drives. Deployer-set environment configuration appears
> at the end for context — it bounds what the operator can do, but
> the operator does not edit it through the app.

> **Scope exclusions.** Reviewer-side response state (the
> `responses` table — answers, autosave drafts, submission
> timestamps) is reviewer-determined, not operator-determined, and
> is documented in `spec/reviewer-surface.md`. The audit log
> (`audit_events`) is system-emitted and is documented in
> `spec/architecture.md` "Audit-event detail schema".

---

## 1. Operator-level settings (per signed-in user)

Stored on the `users` table. One row per authenticated principal
(matched by `external_principal_id`, then by `email`, from Azure
Easy Auth). The same row backs every session that operator owns or
co-operates.

**Surface:** `/operator/settings`. The **Date & time** card (its Save,
Secondary) edits the `display_timezone` preference key, with a live
worked-sample preview that names the selected zone in full. The **Email
settings** card holds three Toggle buttons (`spec/ui_elements.md` §6),
each a one-button form posting its next state to
`POST /operator/settings/email-preference` (`key`, `on`; 422 on an
unknown key), off by default: **Keep a copy in my Sent Items**
(`email_save_to_sent_items`), **Send a copy to myself**
(`email_bcc_self`) and **Replies go to the session's Help contact**
(`email_reply_to_help`). They apply to each invitation and reminder the
operator sends from Invitations and, for Sent Items and Reply-to, to
**Send a test to me**; `email_dispatch.send_options_for` reads them. The `← Back to {{ return_to_label }}` chrome back-link returns
the operator to wherever they came from (`?return_to=<path>`).

**The `smtp_*` columns are kept, and nothing on the page edits them.**
Mail goes through Microsoft Graph, as the operator or as a dedicated
mailbox: Microsoft 365 tenants typically block basic SMTP AUTH. The columns,
`SMTP_ENCRYPTION_KEY` (§8), the service functions
(`operator_settings.save_email_settings` / `clear_email_settings` /
`get_email_settings`, the first two still audited as
`operator_email_settings.updated` / `.cleared`) and `SmtpEmailTransport`
stay, unused here, because a deployment outside Microsoft 365 with an
SMTP relay could use them; restoring a form is the work, not a
migration.

| Field | Type | Notes |
|---|---|---|
| `email` | `String(320)` | Identity. Set by Easy Auth on first sign-in, and moved by a later sign-in whose resolved email changed (`docs/security_posture.md` §5.5a); not user-editable from the Operator Settings form. |
| `display_name` | `String(255)` | Identity. Same as `email` — Easy Auth-supplied, not user-editable; an invite also writes it (the directory's name, else the name the picker filled, capped at 255). |
| `external_principal_id` | `String(255)` | Identity. Set by Easy Auth on first sign-in, or recorded by the first sign-in on an email-matched row without one (an invite, typically), or set at invite when the directory resolves the address to one person (`spec/permissions.md` §4.1); never overwritten once non-blank. A non-blank value is what makes an account *verified*. |
| `smtp_host` | `String(255)` | SMTP server hostname. |
| `smtp_port` | `Integer` | SMTP server port. |
| `smtp_username` | `String(320)` | SMTP login. |
| `smtp_password_encrypted` | `LargeBinary` | Fernet ciphertext keyed off the deployer's `SMTP_ENCRYPTION_KEY` env var. **Plaintext is never persisted.** |
| `smtp_from_display_name` | `String(255)` | Friendly name used in the `From:` header. |
| `smtp_encryption` | `String(16)` | `starttls` / `ssl` (validated against `operator_settings.SMTP_ENCRYPTION_MODES`); unset / empty = no encryption. |
| `smtp_transport` | `String(16)` | `smtp` (default; the only value supported). Microsoft Graph, the transport in use, is not selected by this column. |
| `is_operator` | `Boolean` | Workspace operator allowlist flag; every operator route requires `is_operator` or `is_sys_admin`. Seeded once, on first sign-in, from `OPERATOR_EMAILS`; after that the column is authoritative and changes only on Accounts Management (`/operator/sys-admin/users`, `spec/permissions.md` §4.1). Not on the Operator Settings page. |
| `is_sys_admin` | `Boolean` | Admin flag gating the Sys Admin pages and the audit-log CSV. Seeded and edited as `is_operator`, from `SYS_ADMIN_EMAILS`. A super-admin (`SUPER_ADMIN_EMAILS`, §8) has both flags re-asserted on every sign-in. |
| `unit` | `String(80)`, nullable | The operator's Unit, the top bar's top line on the sessions they create (`cordware/spec/header_chrome.md` §6). Set or cleared **only by a sys admin**, on Accounts Management (`users.set_unit`; audited `workspace.user_unit_set`); the operator sees it read-only on Settings. Trimmed, whitespace collapsed, at most 80 characters; `NULL` means the workspace default (`CORDWARE_INSTITUTION_NAME`, §8). Alembic `c3e9a1f7d2b4`. |
| `preferences` | `JSON` | General per-operator preferences container. JSON object keyed by individual operator-level display preferences. First key `display_timezone` — the operator's default display timezone (an IANA zone name), edited on the **Date & time** card on `/operator/settings`. NULL / absent key = "no preference set" → consumer falls through to its in-code default (`UTC` for the timezone key). Future operator-level display settings become new keys, not new migrations. Operator surfaces render dates / times converted into this zone; the canonical render is bare `YYYY-MM-DD HH:MM` (no zone token) via the `format_datetime` Jinja filter — the card carries a worked sample that names the zone. The trailing zone token is behind one internal switch, `date_formatting.SHOW_ZONE_TOKEN` (off by default; flip + restart, no env var or migration). Six more keys are the Email settings card's booleans (above): `email_save_to_sent_items`, `email_bcc_self` and `email_reply_to_help`, and the Report emails choices `email_report_lifecycle` (a session activated, reverted to draft, archived, unarchived or deleted), `email_report_destructive` (responses or rosters purged or deleted) and `email_report_owners` (an owner added or removed, responses released or the release stopped). The report keys say which of another owner's actions on a session you own mail *you*. An absent key or anything but a stored `true` reads as off, and a change writes `operator.email_preference_set` (`changes` envelope, `{key: [old, new]}`); a save that changes nothing writes none. The card's other three Report emails rows (summaries of the sends the operator starts; scheduled events; reviewer and reviewee progress) are inactive Toggles with no key until bulk sending and scheduled email exist. |

**Who sends:** the operator who clicks, through delegated Microsoft
Graph, from their own mailbox (`cordware/spec/identity.md`, "Graph"). No
sender credential is stored.

**Canonical spec:** `spec/email_infra_options.md` for the wider
email-infra story; `spec/operator_button_audit.md` Section 15 + 15-supplement
for the form's button taxonomy.

---

## 2. Per-session settings (session metadata)

Stored on the `sessions` table. Owned by the creating operator;
co-owners are surfaced + managed via the `session_operators`
table (per-session permission rows, not settings — see the
Owners card on Session Home, `spec/session_owners.md`).

**Surface:**

- **Create:** `/operator/sessions/new` (Session Details form —
  incl. a Timezone field that sets `display_timezone` and scopes
  the date boxes — plus optional Quick Setup uploads).
- **Read:** Session Home > Session Details card (`session_detail.html`).
- **Edit:** **inline on Session Home** —
  `/operator/sessions/{id}?editing=1`, reached via the Edit
  Secondary in the Session Details card. There is no Edit sub-page;
  `/operator/sessions/{id}/edit` survives only as a **308** shim to the
  inline surface, so an old bookmark still lands in the right place.
  The Session Details form carries a **Timezone** field,
  placed before the deadline it scopes; lifecycle-gated like the
  rest of the form. Also hosts the **Owners** card — current
  co-owners + Add-owner typeahead picker over the workspace
  operator allowlist. The editing surface is gated by
  `require_session_operator` (real ownership), so a sys-admin must
  own the session to manage owners — they self-add first via the
  Sessions Diagnostics **"Manage"** (adopt) action. The
  `owners/add` route keeps a relaxed entry
  (`require_sys_admin_or_session_operator`) but is **self-only**
  for a non-owner sys-admin, so the bypass cannot be used to grant
  anyone else access; the remove route requires ownership.

| Field | Type | Notes |
|---|---|---|
| `public_id` | `String(16)` (unique) | **Not directly editable.** The session's handle in every session URL and in the session-scoped cookie and `localStorage` keys (§7), in place of the integer `id`, which would count the workspace. Ten random symbols, drawn by the column default (`generate_public_id` in `app/db/models/review_session.py`) for every session made, Create, Duplicate and Rehydrate alike; set once and never changed. Not exported. Alembic `a9d4f2c7e1b8`. |
| `form_key` | `String(64)` | **Not directly editable.** The secret key of the review form's page digest (`app/services/responses/_form_keys.py`), so a post made against a page whose rows changed since it rendered is refused. Drawn at random by the column default; never rendered or exported, and a session made by Duplicate or Rehydrate draws its own. Alembic `c4e8b2f6a1d9`. |
| `name` | `String(255)` | Display name. |
| `code` | `String(64)` (unique) | Stable short code; appears in `<code>` on lobby + Session Details. |
| `description` | `String(2000)` | Free-text. |
| `status` | `String(32)` | `draft` / `validated` / `ready` / `expired` / `archived`. **Not directly editable** — driven by the lifecycle-transition actions (Prepare / Activate / Revert to draft / Close session / Archive). Listed here because it's the ground truth that gates every other operator action. |
| `activated_at` | `DateTime(timezone=True)`, nullable | **Not directly editable** — stamped the first time the session goes `ready` and kept through later reverts and re-activations. The reviewer dashboard shows it as the session's **Start**. NULL until first activation. |
| `deadline` | `DateTime(timezone=True)` | Optional. Rendered on operator + reviewer surfaces via the `format_datetime` Jinja filter as bare `YYYY-MM-DD HH:MM` in the session's resolved display timezone; CSV extracts and audit-detail JSON keep ISO 8601. The Create / Session Home date-time field (24-hour `YYYY-MM-DD HH:MM` text, `spec/ui_elements.md` §8) is wall-clock in the form's Timezone field — `parse_local_datetime` (`T` or a space between date and time) converts it to a stored UTC instant, `format_datetime_box` renders it back; changing the zone keeps the instant: on Create and Session Home's details card the script re-renders every filled date box in the new zone, and on Session Home without script a box still holding its old-zone text keeps its stored instant (`spec/session_home.md` §4). Create without script has no stored instant and reads every box in the submitted zone. Cross-field ordering rule **Start < End** (and **End ≤ Release-from**) enforced by `scheduled_events.validate_schedule_ordering` after parse. End is the review's end: past it the session closes (`ready → expired`) and reviewer saves are refused (`spec/lifecycle.md` §4). With no End, Release-from is the review's end instead. |
| `assignment_mode` | `String(32)`, nullable | `rule_based`, or NULL. **Not directly editable** — the rule engine is the only writer, and it is the only path: assignments are never hand-created, uploaded or edited. **NULL means never Generated**, and is the state after deleting every assignment; three validation rules skip on it so a session with no pairs is not also told every reviewer is missing. A clone starts NULL, because it copies no assignment rows. `rule_based` and NULL are what is *written*; nothing has rewritten the rows stored before the manual CSV-upload path retired, so a reader must still tolerate a legacy `manual` or `full_matrix` value. |
| `self_reviews_active` | `Boolean` | The seed for each new instrument's `self_reviews_active` (§4), which is what Prepare / Generate reads for that instrument's self-review pairs. Defaults to `True`. **No editor:** set only by the Settings CSV import (force-applied, see §10) and by Duplicate. Changing it moves no existing instrument; the Assignments page's per-instrument Self review toggle writes the instrument's flag, never this one. |
| `help_contact` | `String(320)` | Free-text contact info shown to reviewers. |
| `email_template_overrides` | `JSON` | Free-form JSON with the recognised keys named in §3 below. |
| `display_timezone` | `String(64)` | IANA zone name used to render this session's dates / times. Resolution order: session value → creating operator's default → UTC. NULL means "inherit the operator default"; the Create and Edit forms both write a concrete zone, so a new session is never NULL, and the middle resolution step exists for the rows that are. Set on the Create Session form's **Timezone** field and Session Home's details card **Timezone** field — both pre-filled, both also scoping the date boxes (a typed date is wall-clock in this zone; a zone change re-renders the boxes as the same instants, `spec/session_home.md` §4). Every session-scoped operator + reviewer surface renders dates / times in the resolved zone. |
| `scheduled_activate_at` | `DateTime(timezone=True)` | Operator-set Start anchor. When set, the scheduled pass (the in-app clock, or a page view; `spec/lifecycle.md` §8.3) fires the `validated → ready` transition at this moment. Editor sits in the Schedule sub-grid of Create / Edit Session; save-time validator enforces a minimum lead-time of `SCHEDULED_OPERATIONAL_LEAD_HOURS` (default 1), plus the cross-field ordering rule **Start < End** via `scheduled_events.validate_schedule_ordering`. Cleared as a side effect of activation (auto or manual). Persists across `validated → draft` reverts. |
| `invite_offsets` | `JSON` (`list[str] \| None`) | Operator-set list of ISO 8601 durations anchored on `scheduled_activate_at`. Each entry resolves to a fire moment `scheduled_activate_at + offset` for the auto-send-invites trigger. Editor entries are comma-separated; per-entry save-time rules: must parse as ISO 8601 duration, must be negative (fires before Start), `\|offset\| >=` `REVIEWER_NOTICE_MIN_HOURS`, `\|offset\| <=` 10 days, resolved fire moment `>= now + SCHEDULED_OPERATIONAL_LEAD_HOURS`. An entry already sent or skipped on the Start the session keeps stays at its position (`spec/lifecycle.md` §8.2.6). Inert when `scheduled_activate_at` is unset (§8.2.2 anchor-null). **While `RRW_SCHEDULED_SEND` is off** (§8) the field is live as a **prompt** ("Prompt to send invites"): saved and validated by the same rules, each entry shown with its due moment, and it fires nothing; once due it raises a prompt on the Workflow card (`spec/lifecycle.md` §8.1). |
| `reminder_offsets` | `JSON` (`list[str] \| None`) | Operator-set list of ISO 8601 durations anchored on `deadline`. Each entry resolves to a fire moment `deadline + offset` for the auto-send-reminders trigger. Same per-entry rules as `invite_offsets` (must be negative; 10-day magnitude cap; lead-time + notice-gap minimums), and the same rule for an entry already sent on the End the session keeps. Inert when `deadline` is unset. **While `RRW_SCHEDULED_SEND` is off** (§8) it is live as a prompt ("Prompt to send reminders"), as for `invite_offsets`. |
| `archive_offset` | `String(16)` | ISO 8601 duration anchored on `deadline`, meant to resolve to `deadline + archive_offset` for an auto-archive trigger. **No editor**: no form writes it, so it is set only by a Settings CSV import (and carried by its export). **Pre-positioned inert — no consumer wired yet.** |
| `responses_release_at` | `DateTime(timezone=True)` | Operator-set Release-from anchor — the moment reviewees / observers can start viewing collated results. Editor sits in the Schedule sub-grid of Create / Edit Session. Save-time validator `parse_and_validate_responses_release_at` converts a date-time box's value to UTC; **no minimum lead-time floor** (the operator can backdate to "immediately viewable"). Cross-field ordering rule **End ≤ Release-from** enforced by `scheduled_events.validate_schedule_ordering` after parse; with no End, Release-from must be after Start, since it is then the review's end (`spec/lifecycle.md` §8.2.7). |
| `responses_release_until` | `DateTime(timezone=True)` | Operator-set absolute close datetime for the responses-release window. Editor in the Schedule sub-grid alongside Release-from — a date-time field matching the Release-from shape. Save-time validator `parse_and_validate_responses_release_until` in `app/services/scheduled_events/` enforces ordering (must close *after* `responses_release_at` when both are set) and a 365-day magnitude check (must be within 365 days of `responses_release_at`). Accepts an until without an anchor (the resolver treats the window as inert per the §8.2.2 anchor-null rule). An absolute datetime rather than an offset, so the form input and the operator's forthcoming **Stop release** button write to the same column. |
| `relationships_enabled` | `Boolean` | Per-session toggle enabling the Relationships Setup tab and roster. Default `False`. Authored on the **User interface settings** card on the Create Session form and the **Optional setup tabs and pages** field of Session Home's Session details card; also turned on by a Quick Setup upload that gives the roster rows (`spec/quick_setup_card_spec.md` "Turning tabs on"). When `True`, the Relationships tab appears in the Setup chrome and the `/operator/sessions/{id}/relationships` routes resolve; when `False` those routes return 404 (gated by `require_relationships_enabled_session` in `app/web/routes_operator/_shared.py`). |
| `observers_enabled` | `Boolean` | Per-session toggle enabling the Observers Setup tab and roster. Default `False`. Authored on the **User interface settings** card on the Create Session form and the **Optional setup tabs and pages** field of Session Home's Session details card; also turned on by a Quick Setup upload that gives the roster rows (`spec/quick_setup_card_spec.md` "Turning tabs on"). When `True`, the Observers tab appears in the Setup chrome and `GET /operator/sessions/{id}/observers` resolves; when `False` that route returns 404 (gated by `require_observers_enabled_session` in `app/web/routes_operator/_shared.py`). |
| `symmetric_review` | `Boolean` | Per-session toggle: the reviewers are the reviewees. Default `False`. Authored on the **Symmetric review** checkbox of the Create Session form and the **Rosters** group of Session Home's Session details card (`spec/session_home.md`). **Turns on only while both rosters are empty** and turns off at any time (`sessions.update_session`; a direct call to turn it on beside rows is a silent no-op, as the lock-on-data rule is). While on, the Reviewers roster is the only one edited and `symmetric_review.sync_reviewees_from_reviewers` mirrors every write to Reviewees, so the tag labels and `reviewee_self_fields` follow the reviewers' too (`spec/architecture.md`, "Symmetric review"). Turning it off clears the `reviewees.mirrors_reviewer_id` links and leaves two ordinary rosters. Round-trips through the Settings CSV (`session.symmetric_review`, §10), where an import that would turn it on beside roster rows leaves it off (`spec/csv_contracts.md` §3.3), and through Duplicate. Alembic `b2f8d4a6c1e9`. |
| `linked_app` | `String(32)`, nullable | **Not a setting.** The application that created the session through the handoff (`app/services/linked_apps.py`, segment 23E); NULL for a native session. Set only by the handoff's create from its `source_app`, never by a Settings import, Duplicate or Rehydrate; cleared by **Unlink** on Session Home (`session.unlinked`). Alembic `d4e7a2c9f1b3`. |
| `reviewer_self_fields` | `JSON` (`list[str] \| None`) | What a reviewer is shown of their own roster entry, inline after the role pills on the reviewer surface and its operator preview (`spec/reviewer-surface.md` § *Role-navigator chip strip*). A list of keys from `name`, `email`, `profile_link`, `tag_1`, `tag_2`, `tag_3`; shown in that order, in roster order, whatever order is stored. **NULL = the default**: `name`, `email`, `profile_link`. **`[]` = nothing.** Edited on the Reviewers page's **What reviewers see of their own entry** card in the Unlock panel (`spec/setup_pages.md` § *Reviewers page*), reported in the roster card's `Reviewers see:` readout in every lifecycle state. Saved by `POST …/reviewers/self-fields` through `participant_info.set_self_fields`: gated by `is_editable` (409 otherwise), 422 on an unknown key, never demotes a `validated` session (the setting is display-only), audit event `session.reviewer_self_fields_set` (`changes` envelope); saving a selection equal to the stored one is a no-op, while saving the default as it stands against NULL stores it. A stored value that no longer normalizes reads as the default. Round-trips through the Settings CSV (force-applied, `session.reviewer_self_fields`, §10) and Duplicate. Alembic `c4a8e2f6d1b3`. |
| `reviewee_self_fields` | `JSON` (`list[str] \| None`) | What a reviewee is shown of their own roster entry, inline after the role pills on `/results` (`spec/participant_model.md` §4.1). As `reviewer_self_fields`, except: keys `name`, `email_or_identifier`, `profile_link`, `tag_1`–`tag_3` (a tag under its reviewee friendly label); default (NULL) `name`, `email_or_identifier`, `profile_link`. Edited on the Reviewees page's **What reviewees see of their own entry** card (`spec/setup_pages.md` § *Reviewees page*), reported in the roster card's `Reviewees see:` readout. Saved by `POST …/reviewees/self-fields` through `participant_info.set_self_fields` (`participant="reviewee"`), audit event `session.reviewee_self_fields_set`. Round-trips through the Settings CSV (force-applied, `session.reviewee_self_fields`, §10) and Duplicate. Column added by `c4a8e2f6d1b3`. |
| `observer_self_fields` | `JSON` (`list[str] \| None`) | What an observer is shown of their own roster entry, inline after the role pills on `/collation` (`spec/participant_model.md` §4). As `reviewer_self_fields`, except: keys `display_name`, `email`, `tag_1`, shown as `Name`, `Email` and `Tag` (observers have no friendly labels); default (NULL) `display_name`, `email`. Edited on the Observers page's **What observers see of their own entry** card (`spec/setup_pages.md` § *Observers page*), reported in the roster card's `Observers see:` readout. Saved by `POST …/observers/self-fields` through `participant_info.set_self_fields` (`participant="observer"`), **gated by `not is_archived`** like every Observers-page route (409 only on an archived session), audit event `session.observer_self_fields_set`. Round-trips through the Settings CSV (force-applied, `session.observer_self_fields`, §10) and Duplicate. Column added by `c4a8e2f6d1b3`. |
| `retention_exception` | `Boolean \| None` | Per-session opt-out of the deployment retention policy. **Pre-positioned inert — no consumer wired yet.** |
| `retention_overrides` | `JSON \| None` | Per-session retention-policy overrides. **Pre-positioned inert — no consumer wired yet.** Recognised keys: `response_days`, `audit_days`, `archived_days`, `delete_after_archive` (ISO 8601 duration anchored on the system-stamped archive timestamp). |
| `created_by_user_id` | `Integer` (FK) | Identity. Not user-editable. |

**Canonical specs:** `spec/session_home.md` (Session Details card),
`spec/sessions_overview.md` (lobby table),
`spec/quick_setup_card_spec.md` (new-session variant).

---

## 2.5. Per-session friendly labels

Operator-renamable display labels for the **nine in-scope tag
slots** across the three Setup pages (reviewer / reviewee tag 1-3
+ pair-context 1-3). The reviewee identity slots (Name / Email /
Profile) are **not renamable** — they are identity, not labels, and
renaming them added no signal — so they appear in neither the
editor nor the allowlist, though their built-in defaults ("Name" /
"Email" / "Profile") still render. Stored as one row per
`(session_id, source_type, source_field)` override on the
`session_field_labels` table.

**Surface:**

- **Edit:** One inline editor, on each of the three pages that have
  tag slots — `/operator/sessions/{id}/reviewers` (3 reviewer-tag
  slots), `/operator/sessions/{id}/reviewees` (3 reviewee-tag slots)
  and `/operator/sessions/{id}/relationships` (3 pair-context slots).
  Observers has no slots and no editor.

  **It renders only in the roster card's Unlock panel** on all three;
  where the panel cannot render (a locked session, or while a row is
  edited or added) it does not render at all (`spec/setup_pages.md` § *The roster
  card and the Unlock panel*).

  Save / Cancel pair (both Secondary, both disabled-until-dirty).
  **Gated by `is_editable`**, not `is_ready` (`status == "ready"`
  alone), so `expired` and `archived` suppress it too, and the page's
  `.card.lock` messages the way out. The same
  nine slots can also be set via the roster CSV header suffix (see
  **Round-trip** below).
- **Read:** Friendly label flows through every operator
  preview surface (Reviewers / Reviewees / Relationships /
  Assignments column headers + the Assignments
  column-toggle widget), the Instrument editor's read-only
  Friendly Label column, the reviewer-surface preview, and
  the reviewer surface itself.

| Field | Type | Notes |
|---|---|---|
| `session_id` | `Integer` (FK → `sessions.id` ON DELETE CASCADE) | Owning session. |
| `source_type` | `String(32)` | `reviewer` / `reviewee` / `pair_context`. |
| `source_field` | `String(64)` | The nine renamable slots: `tag_1` / `tag_2` / `tag_3` for the reviewer + reviewee tag sources, and `1` / `2` / `3` for `pair_context`. The reviewee identity sources `name` / `email_or_identifier` / `profile_link` are **not renamable**: `resolve` is permissive on read, so a row already stored for one still resolves, but `upsert` / `clear` are strict, so no new one can be created. Allowlist enforced by `app.services.field_labels._VALID_SOURCE_FIELDS` + the parallel `field_label_csv._LABELABLE_COLUMNS` on roster-CSV import. The column is `VARCHAR(64)` with no enum gate, so that allowlist is the only validation layer. |
| `label` | `String(255)` | The override label (stripped on upsert; empty input clears the row). |

Unique on `(session_id, source_type, source_field)`. Resolver
chain: session override → built-in default in
`_DEFAULT_LABELS` → `f"{source_type}:{source_field}"` fallback.
The per-instrument `InstrumentDisplayField.label` override is
**not** in the chain; the column stays in the schema as dead data.

**Round-trip:** **roster CSV headers only.** A tag friendly label
rides on its column as a `ReviewerTag1.<label>` suffix — import
upserts, bare header / absent column clears (mirrors the roster's
wipe-and-replace). Export re-emits the suffix when an override
exists. The Settings CSV carries no `field_labels.*` row, and one in
an older bundle is silently ignored on apply rather than failing the
import. See `spec/csv_contracts.md` §1a; handled by
`app.services.field_label_csv`.

**Logic vs display layer:** friendly labels are a
display-layer concern only. The underlying logic (Band 1
rule-cell operand sentences, CSV-import header validation +
error copy, validation error messages, audit-event payloads)
keeps the canonical machine name. On operator-facing display surfaces
the canonical name renders below the friendly label as `.muted`
subtext when an override is in effect, so operators stay
oriented to the underlying field.

**Canonical spec:** `spec/csv_contracts.md` §1a (the CSV carrier);
design record in `guide/archive/segment_15A_friendly_labels.md`.

---

## 3. Per-session email-template overrides

Stored as JSON inside `sessions.email_template_overrides`. Recognised
keys are pinned in `app.services.email_templates.OVERRIDE_KEYS` plus
the `responses_received_enabled` flag.

**Surface:** `/operator/sessions/{id}/setup-invite` (Email Template
page). The page has three internal nav tabs (Invitation / Reminder /
Responses received) over two card columns: the composer on the left,
the page-guidance card above a merge-tag reference card on the right
(rendered previews live on the Manage Invitations per-reviewer
drill-in). Full page contract: `spec/email_template_editor.md`.

**String overrides** (per template kind, with the empty string
meaning "use the default"):

| Template kind | Subject | Body | Cc | Bcc |
|---|---|---|---|---|
| Invitation | `invitation_subject` | `invitation_body` | `invitation_cc` | `invitation_bcc` |
| Reminder | `reminder_subject` | `reminder_body` | `reminder_cc` | `reminder_bcc` |
| Responses received | `responses_received_subject` | `responses_received_body` | `responses_received_cc` | `responses_received_bcc` |

**Boolean toggle:**

| Key | Default | Notes |
|---|---|---|
| `responses_received_enabled` | `True` (when absent) | Gates the post-submit confirmation. A successful submit with it on queues one `responses_received` outbox row, which stays `queued`: no control sends it yet (`spec/email_template_editor.md` §7). |

**Canonical spec:** `spec/operator_ui_concept.md` "Email Template"
section; `app/services/email_templates.py` for the resolver
semantics.

---

## 4. Per-instrument settings (per session)

Stored on the `instruments` table — one row per instrument, scoped
to a session.

**Surface:** `/operator/sessions/{id}/instruments`. Each instrument
renders as its own collapsible card whose action row carries Lock /
Unlock, Save, Cancel, Replicate, Delete (behind a confirm tick),
+Instrument and +Page break; there is no separate Danger sub-card
(`spec/instruments.md`).

| Field | Type | Notes |
|---|---|---|
| `name` | `String(255)` | Internal handle: no page sets or shows it. Operator pages and audit summaries name an instrument by `short_label`, else the `Instrument_{N}` fallback; the two validation messages for an instrument with no response or display fields lead with its `description`, then that fallback. The name travels only in the Settings CSV and in audit-event detail snapshots. Set at creation (`Default`, `instrument_N`), by Replicate (`… (copy)`), by Duplicate, and by the Settings CSV, where it is the only way to choose it and is required. |
| `short_label` | `String(32)` | Short label used in the reviewer-surface chrome and in dashboards. |
| `description` | `String(2000)` | Operator-visible explanation. |
| `order` | `Integer` | Position within the session. |
| `session_seq` | `Integer` | The instrument's stable per-session number — the `N` in the `Instrument_{N}` fallback label and the key for the card tint. Assigned once at creation (`max + 1` within the session) and never updated, so a drag that changes `order` leaves it alone. Unique within the session (`uq_instruments_session_seq`, Alembic `d2f7a3c9b5e4`), because the observer's collation CSV is addressed by it. Not operator-editable. |
| `self_reviews_active` | `Boolean` | Whether this instrument's self-review pairs are included: Prepare / Generate writes each self-review row whose sides are both active with it (`spec/assignments.md` "Self-review policy"). Set by the Assignments page's per-instrument Self review toggle, which also flips the rows at once; seeded from the session's `self_reviews_active` at creation; carried by Replicate, Duplicate and the Settings CSV. |
| `intro_layout` | `String(16)` | Which arrangement the instrument's intro takes on the reviewer surface and the preview: `layout_1` (default; heading card left with the help texts as rows inside it, visibility right) or `layout_2` (heading and visibility left, the help texts as rows in one card right) — `INTRO_LAYOUTS`. Set by the Instruments card's layout chip through both Saves (`instruments.set_intro_layout`); a value outside `INTRO_LAYOUTS` reads as `layout_1`; carried by Replicate, Duplicate and the Settings CSV. See `spec/instruments.md`. |
| `starts_new_page` | `Boolean` | Page break before this instrument on the reviewer surface. Set by the Instruments page's `+Page break` / clear actions and by reorder; ignored on the first instrument. |
| `accepting_responses` | `Boolean` | Whether reviewers can write. Set on every instrument by Activate and cleared on every instrument by the deadline, Close session, Revert or Archive; no per-instrument control. |
| `deadline_closed_at` | `DateTime` | Auto-closed timestamp; populated when the deadline passes. |
| `sort_display_fields` | `JSON` | Operator-defined default sort spec for this instrument's reviewer-surface table. Canonical shape: `[{"display_field_id": int, "dir": "asc|desc"}, ...]`, max 3 entries. NULL or `[]` = "no operator default" (insertion order). Edited via the sort badges on the Band 2 preview headers of the per-instrument card; reviewer-side override + cookie persistence on top, see `spec/sort_by_reviewee.md`. The Settings CSV carries it by field position, not id (`spec/csv_contracts.md` §3.3). |
| `group_kind` | `String(32)` | Group-scoping flavour — one shared answer covers a whole group of reviewees instead of per-reviewee. NULL = "regular per-reviewee instrument". |
| `rule_set_id` | `Integer` (FK → `session_rule_sets.id` ON DELETE SET NULL) | Per-instrument selection of which `session_rule_sets` row applies. NULL = "no RuleSet currently selected" — the initial state for a new instrument and the state after a reset-assignments action. |
| `band1_touched_links` | `JSON` (`list[str] \| None`) | Which Band 1 link pills (`link1` / `link2` / `link3`) the operator has deliberately set. Until all three are present the instrument reads as not yet configured. NULL reads as none. |
| `response_layout` | `String(16)` | How the instrument lays out its response fields on the reviewer surface and the preview: `columns` (default; a column per field) or `stacked` (one line per field in a single *Responses* cell) — `RESPONSE_LAYOUTS`. Alembic `b9e2d4f7a1c6`. Set by the Instruments card's *Responses* chip through both Saves (`instruments.set_response_layout`); a change invalidates a validated session and writes `instrument.response_layout_set`; a value outside `RESPONSE_LAYOUTS` reads as `columns`; carried by Replicate, Duplicate and the Settings CSV. See `spec/instruments.md`. |
| `display_layout` | `String(16)` | Where the instrument's selected display fields sit on the reviewer surface and the preview: `across` (default; a column per field), `stacked` (a `Label: value` line per field under the email) or `joined` (the values on one comma-separated line) — `DISPLAY_LAYOUTS`. A group-scoped instrument reads `across` as `joined` (`views.display_layout_for`). Alembic `c3f8a1d6e2b7`. Set by the Instruments card's *Display fields* chip through both Saves (`instruments.set_display_layout`); a change invalidates a validated session and writes `instrument.display_layout_set`; a value outside `DISPLAY_LAYOUTS` reads as `across`; carried by Replicate, Duplicate and the Settings CSV. See `spec/instruments.md`. |
| `linked_mode` | `String(8)` | **Not operator-editable.** A linked instrument's gate type, `locked` (default) or `custom` (`LINKED_MODES`), set by the linked application's settings rows; inert on any other instrument. See `spec/instruments.md` "A custom linked instrument". |
| `held_field_keys` | `JSON` (`list[str] \| None`) | **Not operator-editable.** The response-field keys a linked application sent, held in `custom` mode; NULL on any other instrument. Same section. |
| `column_widths` | `JSON` | Per-column pixel widths from drag-resizing the Band 2 preview table (`{"identity": 200, "df_<id>": 150, ...}`); the reviewer-surface table uses them. A *Responses stacked* instrument adds `stack_label` (the label column) and `stack_input` (the response column), positive integer pixels through `set_column_widths`; `rf_<id>` keys are kept but unused while stacked. Only `stack_label` is set today: `stack_input` is accepted and honored, and the preview's next Save drops a saved one. NULL = auto layout. The Settings CSV carries it by field position, not id (`spec/csv_contracts.md` §3.3). |
| `band2_state` | `JSON` | The card's Band 2 display-key selections and response-field rows as last saved (`set_band2_state`). NULL = nothing selected. |
| `cached_reconcile_stamp` / `_stale` / `_eligible` / `_self_reviews_excluded` | `String(80)` / `Boolean` / `Integer` / `Integer`, all nullable | **Not settings: a cache.** The instrument's last reconcile verdict (would regenerating change which pairs exist, how many pairs are eligible, how many self-reviews the rule dropped) and the content stamp it was computed against (`app/services/assignments/_reconcile_cache.py`). Read as one unit: a NULL or mismatched stamp is a miss, and the engine runs again. Written by `assignments._generate`; never operator-editable. Alembic `d8c31f7a6b40`. |
| `cached_group_pair_count` / `cached_group_pair_stamp` | `Integer` / `String(64)`, nullable | **Not settings: a cache.** The reviewer-group pair count a group-scoped instrument's rule card shows, and the content stamp of roster, pinned rule and `group_kind` it was computed against; a mismatch recomputes. NULL on a per-reviewee or unpinned instrument. Never operator-editable. |
| Display fields (per-instrument list) | rows in `instrument_display_fields` | Operator picks which reviewee attributes (name, email, tags, etc.) the reviewer sees on the response surface. |
| Response fields (per-instrument list) | rows in `instrument_response_fields` | The actual question schema — labels, types, options. **This table is the sole source of truth for response fields.** Data type + bounds live inline on the row (`_inline_data_type` / `_inline_response_type` / `_inline_min` / `_inline_max` / `_inline_step` / `_inline_list_csv`), alongside `visible` (Boolean, default true), `help_text` and `help_text_visible`. There is no FK to a per-session type table. **Scale** adds `scale` (Boolean NOT NULL, default false: an Integer or Decimal field answers as a scale, `spec/reviewer-surface.md` "Scale") and `scale_labels` (Text, nullable: `start|middle|end`, each part at most 60 characters, NULL when all three are blank), Alembic `e5f9b3a7c2d4`; a field that cannot be a scale keeps its flag but the reviewer surface draws the box. Written by the card's Save and the Settings CSV; see `spec/instruments.md` § "Scale". **Branching** adds `branch_parent_id` (self FK, `ON DELETE SET NULL`), `branch_op` (`String(8)` token), `branch_value` (Text) and, on a parent, `branch_mode` (`String(8)`, nullable; `require`, or null for Show) — written by the card's Save and the Settings CSV; see `spec/instruments.md` § "Branching between response fields". |
| Visibility policy (per-instrument list) | rows in `instrument_view_policies` | One row per audience; the grid is `spec/visibility_policy.md`. Beside the modes, `after_release_reviewer_identity` (`String(24)`, NULL = `name_email`) is how much of the reviewer a Raw released view names (`name` / `name_email` / `name_email_profile`), on the `reviewee` and `observer` rows only. Set by the Band 2 "Who can see what you wrote" card's identity chip and by the Settings CSV. |

**Canonical spec:** `spec/instruments.md`.

---

## 5. Per-reviewer / per-reviewee / per-pair / per-observer data

Stored on `reviewers`, `reviewees`, `relationships`, and `observers`
tables. Owned by the session. Tags are operator-determined; status
is a mix of operator action (soft-delete via Inactivate) and system
state.

**Surface:** Setup Pages — `/operator/sessions/{id}/reviewers`,
`/operator/sessions/{id}/reviewees`,
`/operator/sessions/{id}/relationships`, and
`/operator/sessions/{id}/observers` (gated by
`session.observers_enabled`). Bulk-populated via Quick Setup or
per-entity CSV; managed inline — per-row Edit / Add /
bulk inactivate-reactivate on all four pages, observers included.

### Reviewer

| Field | Type | Notes |
|---|---|---|
| `name` | `String(255)` | |
| `email` | `String(320)` | The address as written: invitations go to it, and an unbound row matches by it. |
| `directory_object_id`, `directory_mail`, `directory_upn` | `String(64)` / `String(320)` / `String(320)`, all nullable | **Not settings: the directory account the address resolved to** (`spec/csv_contracts.md` §3.1, *Directory resolution*). Set by an import, a single add or edit, or the Upload card's recheck; never operator-typed. A bound row matches a signed-in person by object id, an unbound one by address (`spec/audience_and_identity_model.md`, "Identity match"). |
| `profile_link` | `String(2000)` | Optional. Any string; only an `http(s)` address renders as a link, anything else as a muted `•••` (`spec/reviewer-surface.md`). Mirrors the reviewee column. |
| `status` | `String(32)` | `active` / `inactive`. Flipped via the per-row Edit / bulk inactivate-reactivate UI. |
| `tag_1`, `tag_2`, `tag_3` | `String(255)` | Free-form labels. Used by rule-based assignment matching and surfaced on the reviewer surface when the corresponding column toggle is enabled. |
| `last_opened_at` | `DateTime(timezone=True)`, nullable | **Not a setting: a reading.** When the reviewer last arrived on the review surface or the summary, through the shared session link or a personal one (`reviewers.mark_opened`, audited `reviewer.opened`). Refreshed at most once per `ARRIVAL_GAP` (30 minutes) measured from the last stamp, so it can lag the latest request by that much; it leaves `updated_at` alone, so a visit is not a roster edit. Read by Extract data's Timestamps chip as `LastOpened` (`spec/extract_data.md`). Not in the Reviewers CSV. Alembic `a3d7f1c9e2b4`. |
| `end_at` | `DateTime(timezone=True)`, nullable | This reviewer's own End, set by an operator once the session has closed (`spec/lifecycle.md` §4.1). NULL for everyone else. |
| `closed_early_at` | `DateTime(timezone=True)`, nullable | When an operator's *Close now* closed the review for this reviewer alone (`spec/lifecycle.md` §4.1). NULL = not closed early. |

### Reviewee

| Field | Type | Notes |
|---|---|---|
| `name` | `String(255)` | |
| `email_or_identifier` | `String(320)` | Identity (may be a non-email identifier in non-email cohorts). |
| `directory_object_id`, `directory_mail`, `directory_upn` | `String(64)` / `String(320)` / `String(320)`, all nullable | **Not settings: the directory account the address resolved to** (`spec/csv_contracts.md` §3.1, *Directory resolution*). Set by an import, a single add or edit, or the Upload card's recheck; never operator-typed. A bound row matches a signed-in person by object id, an unbound one by address (`spec/audience_and_identity_model.md`, "Identity match"). |
| `mirrors_reviewer_id` | `Integer`, nullable (FK → `reviewers.id`) | **Not a setting.** Under symmetric review, the reviewer this reviewee mirrors (`symmetric_review.sync_reviewees_from_reviewers`); NULL otherwise. |
| `profile_link` | `String(2000)` | Optional. Any string (a URL, a photo link or a plain id); only an `http(s)` address renders as a link (`spec/reviewer-surface.md`). |
| `status` | `String(32)` | `active` / `inactive`. |
| `tag_1`, `tag_2`, `tag_3` | `String(255)` | Same shape as reviewer tags. |

### Relationship (per-pair)

Per-pair attributes table — one row per `(session_id, reviewer_id,
reviewee_id)` triple. The home for pair-context tags, held here
rather than on `assignments` so per-pair attributes exist
independently of whether the rule engine has materialized an
assignment for the pair.

| Field | Type | Notes |
|---|---|---|
| `reviewer_id` | `Integer` (FK → `reviewers.id` ON DELETE CASCADE) | Identity. |
| `reviewee_id` | `Integer` (FK → `reviewees.id` ON DELETE CASCADE) | Identity. Unique with `reviewer_id` per session via `uq_relationships_session_reviewer_reviewee`. |
| `tag_1`, `tag_2`, `tag_3` | `String(255)` | Free-form pair-context labels. Consumed by the rule-based engine via the eager `pair_context_lookup` dict. Surfaced as the third Ctx-toggle group on the Assignments preview table. |
| `status` | `String(32)` | `active` / `inactive`. Defaults to `active`. |

### Observer

Per-session observer rows — one per audience member who will view
collated results. Identity is `email` (required, NOT NULL, unique
per session). Unlike reviewers / reviewees, observers are not
enrolled in the reviewer response surface.

| Field | Type | Notes |
|---|---|---|
| `email` | `String(320)` | Required. Unique per session: a case-insensitive check at the service layer in `app/services/observers.py`, backed by the `uq_observer_session_email` constraint on `(session_id, email)`. |
| `directory_object_id`, `directory_mail`, `directory_upn` | `String(64)` / `String(320)` / `String(320)`, all nullable | **Not settings: the directory account the address resolved to** (`spec/csv_contracts.md` §3.1, *Directory resolution*). Set by an import, a single add or edit, or the Upload card's recheck; never operator-typed. A bound row matches a signed-in person by object id, an unbound one by address (`spec/audience_and_identity_model.md`, "Identity match"). |
| `display_name` | `String(255)` | Optional human-facing label. |
| `status` | `String(32)` | `active` / `inactive`. Managed via per-row Edit / bulk inactivate-reactivate on the Observers Setup page. |
| `tag_1` | `String(255)` | Single free-form label (no `tag_2` / `tag_3`). |
| `cohort_rule` | `JSON` | The observer's cohort match rule — which reviewees they see — authored in the Observers page's Cohort match rule editor and validated by `CohortRuleSet`. "No rule" is NULL (never authored, or cleared from an editor) or an explicit empty `rules` list (an import or an older save); both mean the observer sees nothing and compare as equal (`observers.same_cohort_rule`). |

**Canonical spec:** `spec/setup_pages.md` (Reviewers / Reviewees /
Relationships / Observers preview tables, column toggles, per-page
column orders).

---

## 7. Browser-local UI state

State the operator implicitly drives via interaction; not persisted
server-side. Listed here so a developer chasing "where is this
preference stored?" finds the answer quickly.

### Cookies

The `Path` values below are app-relative. Under a mount they take its
prefix (`root_path`; `/operator/sys-admin` is `/reviewrobin/operator/sys-admin`
under `/reviewrobin`, where RRW is served).
The server cookies (`rrw-admin-return-to`, `rrw-accounts-chips`,
`rrw-validate-severity`) pass `path=cookie_path(request, …)`; the sort
cookies are written by `_rrwCookiePath` in `base.html`, whose roots are
rendered with `url()` (`spec/architecture.md` "URL emission"). Where no
session path applies it scopes to the mount root, `/reviewrobin/`.

| Cookie | Scope | Purpose |
|---|---|---|
| `rrw-sort-{surface}-{session_id}[-{instrument_seq}]` | path `/operator/sessions/{id}` (`/me/sessions/{id}` for `rs`); `{session_id}` and `{id}` are the session's `public_id`, `{instrument_seq}` the instrument's per-session `session_seq`, `SameSite=Lax`, 1-year Max-Age, **not** `HttpOnly` | Per-(browser, session, table) sort spec for any opt-in `<table data-rrw-sortable="...">`. Carries JSON `[{"key": "...", "dir": "asc|desc"}, ...]` in cascade order (max 3 entries; malformed JSON / unknown keys silently drop), **percent-encoded** by the browser (`encodeURIComponent`), so the SSR decoders must `unquote()` before `json.loads` (see `spec/sort_by_reviewee.md`). Surfaces: `rs` (reviewer-surface, one cookie per instrument), `reviewers` / `reviewees` / `relationships` / `assignments` / `invitations` / `responses` (operator setup + operations tables, one cookie per page). The three Setup tables also offer an `updated_at` sort key. Written by `_rrwWriteCookie` in `base.html` on every click; read by the JS on `DOMContentLoaded` to seed badges + by the route layer at render time so the initial HTML lands in the persisted order (no JS-reorder flicker). The exception is an `rs` spec holding a `response:` key: the server cannot sort by response values, so it renders the operator default and the on-load script re-sorts by the whole spec (`spec/sort_by_reviewee.md`). Clearing the sort writes an expired cookie. |
| `rrw-sort-lobby` / `rrw-sort-archived` / `rrw-sort-sys-admin-sessions` | path the mount root (`/reviewrobin/`), `SameSite=Lax`, 1-year Max-Age, **not** `HttpOnly` | The same sort-spec cookie for the three session-list tables — the Sessions lobby, the archived-sessions index and Sys Admin → Sessions Diagnostics. Not session-scoped, so no id in the name, and read at render time by their routes (the lobby's two and Sessions Diagnostics') like the per-session ones. |
| `rrw-admin-return-to` | path `/operator/sys-admin`, `SameSite=Lax`, `HttpOnly`, browser-session lifetime | Where the Admin pages' back link returns: set from `?return_to=` when the chrome's Admin link is followed (or any Admin tab is opened with one), read by every tab, so a later bookmark visit in the same browser session still returns there. The path is re-validated on every read (`app/web/return_to.py`); anything else falls back to the Sessions lobby. |
| `rrw-accounts-chips` | path `/operator/sys-admin/users`, `SameSite=Lax`, `HttpOnly`, 1-year Max-Age | The Accounts Management chips last asked for, so leaving the tab and coming back keeps them: written on every render as the chips the page shows (a chip `?selected=` turned on included, as a click would be), comma-joined keys or `none` when every chip is off, and read only when the URL carries no `?show=`. On the wire the comma is cookie-quoted (`"operators\054admins"`) and unquoted on read. Unknown keys are dropped on read, as from the URL. |
| `rrw-validate-severity` | path `/operator/sessions`, `SameSite=Lax`, `HttpOnly`, 1-year Max-Age | The Validate page's severity chips last asked for, one choice for every session: written on every render as the chips the page shows, comma-joined keys (`error`, `warning`, `info`) or `none` when every chip is off, and read only when the URL carries no `?severity=`. Cookie-quoted on the wire as `rrw-accounts-chips` is. Unknown keys are dropped on read, as from the URL, and a value with no known key and no blank reads as all three. |

The table covers Review Robin's cookies; the host's one, the local-only
`cordware_fake_as`, is in `cordware/spec/identity.md` "The second fake
account".

### `localStorage` (per browser, per origin; survives sessions)

| Key | Surface | Purpose |
|---|---|---|
| `rrw-reviewer-tag-visibility` | Setup > Reviewers preview table | Per-column toggle state (Profile / Tag1 / Tag2 / Tag3). |
| `rrw-reviewee-tag-visibility` | Setup > Reviewees preview table | Per-column toggle state (Profile / Tag1 / Tag2 / Tag3). |
| `rrw-relationship-tag-visibility` | Setup > Relationships preview table | Per-column toggle state (Tag1 / Tag2 / Tag3). |
| `rrw-assignment-col-visibility` | Operations > Assignments preview table | Per-column toggle state — three groups of three (Reviewer Tag{n} / Reviewee Tag{n} / Relationship Ctx{n}). Three chip rows, one key: the key rides on the table, not the row. |
| `rrw-invitation-tag-visibility` | Operations > Invitations table | Per-column toggle state (reviewer Tag1 / Tag2 / Tag3). |
| `rrw-response-tag-visibility` | Operations > Responses table | Per-column toggle state (reviewee Tag1 / Tag2 / Tag3). |
| `rrw-lobby-tag-filter` | Sessions lobby tag-filter strip | The selected tag chips and the `OR` / `AND` mode chip, as `{"tags": [...], "mode": "or"\|"and"}`. Stored tags no longer in the operator's vocabulary are dropped on load. |
| `rrw-archived-tag-filter` | Archived-sessions tag-filter strip | The selected tag chips, as a JSON list; no mode. Same vocabulary pruning on load. |
| `rrw-extract-data-chips-{session_id}` (the session's `public_id`) | Extract data page — the four canned-lens cards | `aria-pressed` state of every chip on the intro, By-instrument and two metadata cards (`spec/extract_data.md`). |
| `rrw-self-review-handling-{session_id}` (the session's `public_id`) | Extract data page — the two metadata cards | Each card's Self-review handling chip state (`include_self` / `exclude_self` / `both`). |
| `cordware.graphRenewedAt` | Every page of RRW and Utilities (`<script data-graph-renewal>` in each base template) | When the page last tried to renew the delegated Graph token through `/.auth/refresh`, as epoch milliseconds; a page tries again once 45 minutes have passed (`cordware/spec/identity.md`, "Graph"). Named `cordware.` rather than `rrw-` because Utilities shares it on the same origin, so one renewal serves both. Holds only the time, never a token or address. |
| `rrw-theme` | Chrome light/dark toggle (every page) | Display mode. Values `"light"` / `"dark"` (absent = light). Applied as `data-theme` on `<html>` — Light removes the attribute (bare `:root`), Dark stamps `data-theme="dark"` (the `:root[data-theme="dark"]` palette + `color-scheme: dark`). A synchronous no-FOUC `<script>` at the top of `base.html`'s `<head>` reads the key and sets the attribute before first paint; the shared `_partials/theme_toggle.html` pill (in the operator chrome + reviewer top bar) writes it. **Two-state, no OS-follow** (no `prefers-color-scheme`). Browser-local only — never synced to the server. `error.html` (standalone) carries its own copy of the same read-script + palette. |

**The six column-visibility keys share one implementation and no
naming scheme.** One primitive in `base.html` reads its key from the
table's `data-rrw-col-toggles` attribute, so the six keys are data,
not code — and **none of them may be renamed**, because a rename
silently resets every operator's saved columns on that page. That is
why Assignments says `col-visibility` where the rest say
`tag-visibility`; the inconsistency is cheaper than the reset. All
six are pinned by `tests/unit/test_column_visibility_primitive.py`;
the pattern itself is specified in `spec/setup_pages.md`.

### `sessionStorage` (per browser tab; cleared on tab close)

| Key | Surface | Purpose |
|---|---|---|
| `instrumentsScrollY:{path}` | Instruments page | Restore scroll position after a Save/Edit cycle reload. |
| `sessionHomeScrollY:{pathname}` | Session Home | Restore scroll position after the Session details card's Save reloads the page. The card form's submit writes `{y, t}` (scroll offset, timestamp); the head script reads it once and removes it, and restores it only when it is under 15 s old and the load is the one Save's redirect lands on (`?editing=1`, no fragment), so a refused Save does not hand its scroll to a later visit (`app/web/templates/operator/session_detail.html`). |
| `rrw_instruments_pending_open` | Instruments page | Each instrument card's open / collapsed state, captured before a reload the page triggers itself (drag reorder, `+Page break`, Cancel's discard) and restored once, then removed. |

### URL state

| Param | Surface | Purpose |
|---|---|---|
| `?return_to=<path>` | Chrome-detour pages (Operator Settings, About, the Guide, Sys Admin, `/auth/me/debug`) | Round-trip target for the `← Back to {{ return_to_label }}` back-link. `app/web/return_to.py` accepts the Sessions lobby, Archived sessions, New session, Settings, any page of a session that a GET serves (labeled with the session's name; a page a POST rendered, such as an import's error page, carries the POST's path and so falls back), and the reviewer's `/me` and `/me/sessions/{id}` (`{id}` the session's `public_id`). A session path is named only for a viewer who could see that session anyway (`permissions.may_name_session`): a sys-admin, one of its operators, or a participant whose role on it may be disclosed (`participants.disclosable_roles`, so a reviewee only while a grant resolves). Anyone else gets the fallback, the same answer as for a session that does not exist. Anything else, a trailing control character included, falls back to the Sessions lobby for an operator or sys-admin, and to `/me` ("your reviews") for anyone else. Sys Admin also remembers it (`rrw-admin-return-to`, §7). |
| `?activate=1` | Validate detail page | Surfaces the activate-warns acknowledgment banner. |
| `?severity=<key>` (repeatable) | Validate detail page | Which severity chips are on: `error`, `warning`, `info`. **Absent** means the chips last asked for (the `rrw-validate-severity` cookie), else all three; **present but blank** means none, which is why the chip form always sends one blank `severity`. `all` means all three; unknown keys are dropped, and values with no key and no blank read as all three (`spec/validate_page.md` §1). |
| `?quick_setup_error=…&quick_setup_reason=…` | Session Home | Codes, never text, so a link cannot put text on the page: the slot whose staged file the New session page refused, and `refused`, its one reason; the banner's sentence is fixed copy and lists no lines. Any other pair shows nothing (`views.quick_setup_url_failure`). A refusal on an existing session is not carried here: the route renders Session Home again at 422 with the file's lines (`spec/quick_setup_card_spec.md`, "Result reporting"). `quick_setup_detail`, which carried those lines, is retired. |
| `?quick_setup_notice=kept_reviewees` | Session Home | A Quick Setup submit-all whose Settings file asked for symmetric review beside roster rows, with no Reviewees file: the card's notice that the reviewees were left as they were (`spec/quick_setup_card_spec.md`). A code, never text; any other value shows nothing. Dismiss drops it. |
| `?edit_id=<id>` | All four roster Setup pages | Server-rendered inline-Edit state — that row's cells render as inputs / pickers. On Reviewers and Observers the Save / Cancel pair renders in an expander bar beneath the row rather than in a card. |
| `?add=1` | All four roster Setup pages | Server-rendered Add-new-row state — a blank input row prepends the table. |
| `?selected=<id>` (repeatable) | All four roster Setup pages | Row selection carried through the post-Edit / post-bulk-action redirect so the acted-on rows stay checked. On Reviewers and Observers the restored selection also rebuilds the row expander, since the panel is a function of the checked rows. |
| `?status=…` / `?q=…` | Reviewers / Reviewees / Relationships / Observers Setup pages | Operator-actions status filter (`all` / `active` / `inactive`) + search term, one shape on all four pages. Preserved through Edit / bulk actions via hidden `filter_status` / `filter_q` form fields. One search box per page, no side-picker — see `spec/setup_pages.md` "Search matching and suggestions". |
| `?unlocked=1` | All four roster Setup pages | **The Unlock panel's open state, carried in the URL.** The panel ships `hidden` and the Unlock button opens it, but this param makes the page *arrive* open, which is what stops a control inside the panel closing the panel it was used from. Set by every redirect out of the panel — the labels save (not on Observers, which has no labels editor), the own-entry save (not on Relationships, which has no own-entry card), `delete-all` and a successful import — and by the `<noscript>` link that is the no-JS way in. **Not** set on the in-place re-render a failed import answers with: that path has no redirect to hang a param on and sets the panel's open state server-side instead, which is the other half of one contract (`spec/setup_pages.md` § *The roster card and the Unlock panel*). Every upload card has two such in-place paths — a blocked CSV and the `missing_confirm` replace state — and Reviewers and Reviewees a third, the missing response-loss acknowledgment; all of them set it. **One rule, four pages**, which is why it is stated here rather than four times by page. Dropped by Search / Clear and by the pager, which is intended — those navigate the table, not the panel, and the page then renders closed (`panel_open=bool(unlocked)`). So the contract is **not** "the panel stays open until Lock": it is that a control *inside* the panel never closes the panel it was used from. Lock is the only control that closes it deliberately. |
| `?recheck_renew=1` | Reviewers / Reviewees / Observers Setup pages | Set by the recheck's redirect when an expired token stopped it (`app/web/routes_operator/_directory.py`): the Upload card shows the renew banner aimed at the recheck form (`spec/setup_pages.md`, "Recheck"). Any other value shows nothing. |
| `?offset=<n>` | All four roster Setup pages | Pager offset, carried through a row action's redirect so a mid-table action returns to the page it was taken on rather than to page 1. Carried by every POST that redirects to a row — `create`, `update`, the two bulk status actions, `bulk-delete`, and Observers' `cohort-rule`; `delete-all` and `import` land on the roster card instead, having no row to return to. |
| `?focus=<id>` | All four roster Setup pages | The newly created row. **Relocates the pager window only** — rows list by id, so a create appends past the end and on a multi-page roster is not on the page the form was submitted from, which would leave the redirect's row fragment naming a row the response never rendered. It places no caret; the response is a plain list. (The caret in a *blank* Add row comes from `?add=1`, which renders an edit state the landing script can focus.) |
| `?show=<key>` (repeatable) | Accounts Management (`/operator/sys-admin/users`) | Which category chips are on: `operators`, `admins`, `no_role`, `unused`. **Absent** means the chips last asked for (the `rrw-accounts-chips` cookie), else the default, Operators and Admins; **present but blank** means none, which is why the filter form always posts one blank `show`. Unknown keys are dropped. |
| `?role=…` | Accounts Management | Session role filter: `reviewer`, `reviewee`, `observer`, `owner`; anything else (or absent) is `any`. |
| `?q=…` | Accounts Management | Search over email and name, trimmed and capped at 200 characters. |
| `?offset=<n>` | Accounts Management | Pager offset, 200 rows a page, clamped onto a page boundary; the pager stays under a role or search. Row actions post the whole view (`show`, `role`, `q`, `offset`) as one hidden `view` field, which the redirect re-parses and re-encodes, so the chips, filter and page survive an action. |
| `?selected=<id>` | Accounts Management | The row a one-row, non-Delete action just changed, or the account Invite just created: turns its chip on (and the chips cookie remembers it), as if clicked, renders the row checked so the row expander is open on it, and, while the role and search still match it, lands on the page holding it. The chip then stays on in every link the page renders. A single id, not the roster pages' repeatable selection. |
| `?toggle_error=<code>` + `?refused=<id>` | Accounts Management | A refused bulk action (`spec/permissions.md` §4.1): renders the *Nothing changed* banner for the code, naming the email of account `id`. The reason comes from the view's own table by code, never from the URL; an unknown code gets the generic *Couldn't apply that change* line. |
| `?tz=utc` | Sys Admin per-session audit log (`/operator/sys-admin/sessions/{id}/audit-log`) and its CSV route | Reads the page in UTC rather than the viewer's Settings timezone: the "When" column and the From / To days. Absent, or any other value, means the Settings zone. Every link the page builds carries it (Apply, Clear, Older events, Download CSV); not remembered between visits (`spec/timezone_display.md`). |
| `?email={sent\|failed\|superseded\|already_sent}` (+ `&kind=<Graph failure kind>`) | Invitations | The result of a per-row Send or Send reminder, set by the redirect that follows it: a notice atop the page (`spec/operations_pages.md`). A code, never text; any other value shows nothing. |
| `?template={invitation\|reminder\|responses_received}` | Email Template page (`/operator/sessions/{id}/setup-invite`) | Selects which of the three template tabs is active. Defaults to `invitation`. |
| `?editing=…&saved=…` plus `?sort_save_error=…&sort_save_error_instrument_id=…` flash params | Instruments page | Per-instrument editing target + post-Save success flash, plus flash params for sort-order errors and would-empty / delete-blocked confirmation flows. `sort_save_error` is a code the page maps to fixed copy; an unlisted one shows nothing. |

**Canonical specs:** `spec/setup_pages.md` (visibility-toggle
pattern), `spec/operator_ui_concept.md` (chrome-detour return-to-origin).

---

## 8. Deployer-set environment configuration

Listed for context — these are not operator-determined. Set in
`.env` locally and via Azure App Service "Application settings" in
deployed environments. Source: `app/config.py`, except `LOG_LEVEL` and
`CORDWARE_APPS`, which are the host's (`cordware/main.py`), and the
identity settings (`APP_ENV`, `ALLOW_FAKE_AUTH`, `FAKE_AUTH_PRINCIPAL_ID`,
`FAKE_AUTH_EMAIL`, `FAKE_AUTH_NAME`, `FAKE_AUTH_TENANT_ID`, `FAKE_AUTH_UPN`,
`FAKE_AUTH_MAIL`, `FAKE_AUTH_ALT_PRINCIPAL_ID`, `FAKE_AUTH_ALT_EMAIL`,
`FAKE_AUTH_ALT_NAME`, `FAKE_AUTH_MORE`, `FAKE_AUTH_SUPER_ADMIN`, `SUPER_ADMIN_EMAILS`), which are
Cordware's: `IdentitySettings` in
`cordware/settings.py`, read from the same root `.env` under the names and
defaults below (contract: `cordware/spec/identity.md`). RRW reads them only
through `cordware.identity`; `FAKE_AUTH_OPERATOR` and `FAKE_AUTH_SYS_ADMIN`
stay RRW's. The host's app-only mail settings (`GRAPH_APP_*`,
`NOTIFICATIONS_MAILBOX`) are in `cordware/spec/identity.md` "Sending as the
notifications mailbox".

| Var | Default | Purpose |
|---|---|---|
| `APP_ENV` | `local` | `local` / `dev` / `prod`. Any value but `local` turns on the boot-time checks: RRW's startup fails when `OPERATOR_EMAILS` and `SYS_ADMIN_EMAILS` are both empty (`app/config.py`), and the host logs a warning when no super-admin is configured (`super_admin.unconfigured`, `cordware/spec/host.md`). Only `local` permits fake auth. |
| `APP_VERSION` | `dev` | The release's version for the whole import: the imported commit's first seven characters. Every application's fallback when its own is unset (below). |
| `REVIEWROBIN_VERSION` | unset | Review Robin's version: the build label in the account menu (operators and sys admins), on the About page and on Admin → System Status. `app/config.py` reads it ahead of `APP_VERSION`. |
| `APPLYDESK_VERSION`, `UTILITIES_VERSION`, `RESIDENTIALOPS_VERSION`, `SUPPORTLOGS_VERSION`, `CORDWARE_VERSION` | unset | Each application's own version on its About page; `CORDWARE_VERSION` is the host's landing page. `cordware/version.py` reads the application's own, then `APP_VERSION`, then `dev`. Cordware's release sets each from the importer's record of that application's last change; a change to the shared host moves only `CORDWARE_VERSION`. |
| `CORDWARE_INSTITUTION_NAME` | empty | The workspace default for the top bar's top line, trimmed; empty means no top line. A Cordware platform setting read through `cordware.identity.institution_name()` (`cordware/spec/identity.md`); an operator's `users.unit` replaces it on their sessions (`cordware/spec/header_chrome.md` §6). |
| `ALLOW_FAKE_AUTH` | `False` | When `True`, a request without Easy Auth headers is the fake user instead of a 401. **Enforced, not advisory:** with it on and `APP_ENV` not `local`, the host refuses to start (`cordware/spec/host.md` "Fake-auth guard"). |
| `FAKE_AUTH_PRINCIPAL_ID` | `local-dev` | Fake-auth identity slot. |
| `FAKE_AUTH_EMAIL` | `operator@example.edu` | Fake-auth identity slot. |
| `FAKE_AUTH_NAME` | `Local Operator` | Fake-auth identity slot. |
| `FAKE_AUTH_TENANT_ID` | `local-tenant` | Fake-auth identity slot: the fake identity's `tenant_id`. |
| `FAKE_AUTH_UPN` | empty | Fake-auth identity slot: the fake identity's `upn`; blank is `FAKE_AUTH_EMAIL`. Set apart from the email to try an alias locally. |
| `FAKE_AUTH_MAIL` | empty | Fake-auth identity slot: the fake identity's `mail`; blank is `FAKE_AUTH_EMAIL`. |
| `FAKE_AUTH_ALT_PRINCIPAL_ID` | empty | The first alternate's object ID; blank derives it from `FAKE_AUTH_ALT_EMAIL`, as a local run's directory derives each account's, so a directory pick and a switch bind one person. |
| `FAKE_AUTH_ALT_EMAIL` | `divya.petrova@example.edu` | The first fake account a local run switches to from the account menu (*Switch to …*, `cordware.identity.fake_switches`); blank leaves only `FAKE_AUTH_MORE`'s. Honored only with `ALLOW_FAKE_AUTH` on and `APP_ENV=local`; never the super-admin. |
| `FAKE_AUTH_ALT_NAME` | `Divya Petrova` | The first alternate's name. |
| `FAKE_AUTH_MORE` | `priya.rao@example.edu=Priya Rao; ivan.petrov@example.edu=Prof Ivan Petrov` | Further accounts to switch among after the first: `address=Name` pairs separated by `;`; blank, none. Same guard and rules as `FAKE_AUTH_ALT_EMAIL` (`cordware/spec/identity.md` "The second fake account"). |
| `FAKE_AUTH_OPERATOR` | `True` | Sandbox-only: the fake identity is seeded as operator. Honored only for the fake identity (`Identity.is_fake`), which exists only while `ALLOW_FAKE_AUTH` is `True`; inert in deployed envs. |
| `FAKE_AUTH_SYS_ADMIN` | `True` | Sandbox-only: the fake identity is seeded as sys-admin (admin tier). Same gating. |
| `FAKE_AUTH_SUPER_ADMIN` | `True` | Sandbox-only: the fake identity is treated as **super-admin** — its email is folded into the effective super-admin list by `cordware.identity`. Honored only when `ALLOW_FAKE_AUTH` is also `True`, so the localhost operator holds super-admin for testing with zero env coordination; inert in deployed envs. |
| `OPERATOR_EMAILS` | empty | Comma-separated operator allowlist (first-sign-in bootstrap of `users.is_operator`). Like every `*_EMAILS` list here it is compared with `Identity.email`, which is the account's mail address, so it lists mail addresses, not sign-in names where the two differ (`cordware/spec/identity.md`). |
| `SYS_ADMIN_EMAILS` | empty | Comma-separated admin allowlist (first-sign-in bootstrap of `users.is_sys_admin`). In a deployed env, at least one of `OPERATOR_EMAILS` / `SYS_ADMIN_EMAILS` must be non-empty or the app refuses to boot. |
| `SUPER_ADMIN_EMAILS` | empty | Comma-separated **super-admin** allowlist — the protected top tier. **Derived, not stored**: `is_super_admin` is computed from this list (case-insensitive; blank entries never count), never a DB column, so it can't drift or be flipped in-app. Set **only** via App Settings. Optional (not part of the boot fail-fast); a super-admin self-heals to full admin rights on every sign-in and can't be demoted/removed in-app. |
| `RRW_DATABASE_URL` | unset | SQLAlchemy connection string for RRW's database. Wins over `DATABASE_URL` when both are set in the same source; as for every setting, the environment is read before `.env`, so an exported `DATABASE_URL` still beats an `RRW_DATABASE_URL` in `.env`. |
| `DATABASE_URL` | `sqlite:///./review_robin_web.db` | The older name for the same setting, read when `RRW_DATABASE_URL` is unset. Postgres in deployed environments; SQLite locally / in tests. |
| `SMTP_ENCRYPTION_KEY` | `None` | Symmetric Fernet key (Base64-urlsafe-encoded 32 bytes) used to encrypt operator SMTP passwords at rest. Generate with `cryptography.fernet.Fernet.generate_key()`. Fail-loud at encrypt / decrypt time, not at startup. Nothing on a page needs it since the SMTP cards retired (§1); kept with the `smtp_*` columns it serves. |
| `AUDIT_STRICT_MODE` | `False` | When `True`, `audit.write_event` raises on a detail-shape violation. Production stays `False` (logs + writes through). Test runner flips to `True` so drift surfaces in CI. |
| `OPERATOR_CONTACT_EMAIL` | `None` | Optional contact address on `/about` (the signed-in-but-no-access landing). When set, the page renders a `mailto:` access-request link; when unset, generic copy. |
| `LOG_LEVEL` | `INFO` | The host's setting, not RRW's: read by `CordwareSettings` (`cordware/main.py`), not `Settings`. Root level for the structured logging `configure_logging` (`cordware/logging.py`) sets up. Any standard `logging` level name; an unrecognized value falls back to `INFO`. |
| `CORDWARE_APPS` | unset | The host's setting, read by `CordwareSettings` (`cordware/main.py`), not `Settings`. Comma-separated names of the registered applications to mount (whitespace trimmed, case kept). Unset mounts every registered application; `""` runs the host alone. An unknown or repeated name refuses to start, naming it. Contract: `cordware/spec/host.md`. |
| `CORDWARE_PUBLIC_ORIGIN` | unset | The host's setting, read by `CordwareSettings` (`cordware/main.py`), not `Settings`. `https://host[:port]`, the address users reach the host at. When set, every request's scheme and host are rewritten to it, so URLs built from the request (invitation links, trailing-slash redirects) name it whatever host the request carried. `http://` only at `APP_ENV=local`; a path, query, fragment or user info refuses to start. Unset, requests are left as they come, and the clock builds no invite link, so it queues no scheduled invitation or reminder (14G Item 1). Contract: `cordware/spec/host.md`. |
| `SCHEDULED_OPERATIONAL_LEAD_HOURS` | `1` | Minimum lead time (hours) between now and a `scheduled_activate_at` set at save, and between now and each resolved auto-send fire moment (§2). |
| `REVIEWER_NOTICE_MIN_HOURS` | `1` | Minimum `\|offset\|` (hours) of each `invite_offsets` / `reminder_offsets` entry (§2). |
| `REHYDRATE_ENABLED` | `False` | Gates the Rehydrate page and its routes, which 404 while it is off, and the lobby button (`spec/rehydrate.md`). The test suite turns it on. |
| `SCHEDULER_INTERVAL_SECONDS` | `120` | Seconds between passes of the in-app clock (`app/services/scheduled_events/_clock.py`, started by RRW's lifespan), which fires the scheduled steps due: Start, the close at the review's end, the release-window stamps, and, with `RRW_SCHEDULED_SEND` on and a public origin, the invite and reminder entries, which it then sends as the notifications mailbox when the host's app-only mail is configured (14G Items 1–2). `0` turns the clock off, leaving the page-view trigger alone; the test suite sets `0`. Contract: `spec/lifecycle.md` §8.3. |
| `RRW_SCHEDULED_SEND` | `False` | Whether scheduled invites and reminders may fire (`scheduled_send` in `app/config.py`). Off, the `invite_offsets` / `reminder_offsets` fields are live as prompts ("Prompt to send invites" / "Prompt to send reminders", with the line "Scheduled email under development."), saved and validated as when on, and still exported in the Settings CSV; the scheduled pass fires neither, no page promises an automatic send, and an entry that comes due raises a prompt on the Workflow card. The test suite turns it on. Contract: `spec/lifecycle.md` §8.1. |
| `RRW_BULK_SEND` | `False` | Reserved for the bulk email actions (the Workflow card's Send invites and Send reminders, and `send-all` / `remind-incomplete`; `bulk_send` in `app/config.py`). **No effect until 14G wires bulk dispatch** (findings L2): whatever it says, `email_dispatch.bulk_send_enabled` is false, the buttons render disabled with a line pointing to the Share the session link card and the routes answer 409. Per-row Send and Send reminder are unaffected. Contract: `spec/lifecycle.md` §3.5. |

One more variable is read outside `Settings`:
`PARTICIPANT_TOKEN_SALT` (`app/services/participant_tokens.py`), the
deployment salt mixed into every participant token. Unset, it falls
back to a fixed built-in default.

**Canonical spec:** `docs/local_setup.md` (env-var setup),
`docs/deployment.md` (the settings a deployment sets),
`docs/security_posture.md` (Easy Auth + `ALLOW_FAKE_AUTH`),
`cordware/spec/identity.md` (the identity settings).

---

## 8.5. Internal display switches (source constants)

Listed for context — these are neither operator- nor
deployer-determined. They are module-level constants in `app/`,
flipped by editing the source and restarting; no env var, no
database migration, no UI. Reserved for display-shape decisions
that a deployment might want to reverse without a feature-flag
framework.

| Constant | Default | Purpose |
|---|---|---|
| `date_formatting.SHOW_ZONE_TOKEN` | `False` | When `True`, the `format_datetime` helper appends the resolved zone's `%Z` token (`UTC` / `+08` / `EDT`) to every date-time render, and the `/operator/settings` timezone card's live preview follows via the operator Jinja env's `show_zone_token` global. Off by default — IANA reports a numeric offset for many zones and a letter code for others, so the mixed token reads unevenly; the zone is instead named on the `/operator/settings` card. |

---

## 9. `session_rule_sets` — backing store for Band 1's inline rule editor

``session_rule_sets`` is the only RuleSet tier: `instruments.rule_set_id`
points into it, Band 1's inline editor on the per-instrument card is the
sole authoring surface, and rows are auto-managed by `set_band1_*`
service calls.

Per-session rule rows. Each row carries a complete snapshot of
the rule tree.

| Field | Type | Notes |
|---|---|---|
| `session_id` | `Integer` (FK → `sessions.id` ON DELETE CASCADE) | Owning session. |
| `name` | `String(255)` | Snapshot name. Unique per session via `uq_session_rule_set_session_name`. |
| `description` | `Text` | Snapshot description. |
| `combinator` | `String(16)` | `ALL_OF` / `ANY_OF` / `PIPELINE` — see `app/schemas/rules.py::Combinator`. |
| `exclude_self_reviews` | `Boolean` | Operator-settable and load-bearing — written by the Link 3 **Include / Exclude self reviews** chip and by this CSV. The rule *engine* still hardcodes `excludeSelfReviews=False` (project-wide policy; see `spec/assignments.md` "Self-review policy"), but the generator honors a `True` after the pair fan-out, so an imported `True` changes which rows generate. On import it is cleared for any instrument whose Band 1 has an unset Link, matching the save path — the control is hidden in that state, and a flag that is invisible must not be in force. |
| `seed` | `Integer` | Global RNG seed for any RANDOM-strategy quota rule whose own selection seed is unset. |
| `rules_json` | `JSON` | Serialised rule tree. Schema validated against `RuleSetSchema` in `app/schemas/rules.py`. Empty list = Full Matrix. |

**Canonical spec:** `spec/assignments.md` (engine + Assignments
page); `spec/instruments.md` § Band 1 (per-instrument authoring
surface). Backing model: `app/db/models/session_rule_set.py`.

---

## 9.5. `data_shapes` — operator-saved Data shaper shapes

Per-session library of custom column compositions the operator
composes via the Data shaper card and downloads as CSVs.
``UNIQUE (session_id, name)`` keeps shape names unique inside
a session. Round-trips through the Settings CSV via portable
references (instrument by ``short_label``, falling back to its
``instruments[n]`` number in the same bundle when the label is blank,
unknown or shared; response field by
``field_key``) — see §10 below.

| Field | Type | Notes |
|---|---|---|
| `session_id` | `Integer` (FK → `sessions.id` ON DELETE CASCADE) | Owning session. |
| `name` | `String(255)` | Operator-typed name; unique per session via `uq_data_shape_session_name`. |
| `axis` | `String(16)` | ``reviewer`` / ``reviewee`` — drives the row-key contract (see `guide/archive/extract_data.md` § *Row-key semantics*). |
| `instrument_id` | `Integer` (FK → `instruments.id` ON DELETE CASCADE; nullable) | Scope-filter chip: NULL = aggregates span every session instrument. |
| `response_field_id` | `Integer` (FK → `instrument_response_fields.id` ON DELETE CASCADE; nullable) | Scope-filter chip: NULL = aggregates span every field on the chosen instrument. |
| `column_chip_slots` | `Text` (JSON list) | Operator's column-chip selection in click order. Drives the preview-row + CSV header order. |
| `self_review_handling` | `String(16)` | Self-review handling chip state: ``include_self`` (default) / ``exclude_self`` / ``both``. Drives the column-name suffix (`_self` / `_noself` / `_both`), filename suffix, audit ``context.self_review_handling`` slot, and the in-pool ``Assignment.is_self_review.is_(False)`` filter on the non-default states. |
| `include_empty_rows` | `Boolean` | Empty-row drop chip state: ``True`` (default, "All rows" — every relevant row ships, including empty ones) / ``False`` ("Rows with data" — drops body rows whose ``_Acc.is_empty()`` on per-individual / per-tag-combo shapes; single-summary always emits its one row). |
| `created_by_user_id` | `Integer` (FK → `users.id` ON DELETE SET NULL; nullable) | Audit-trail anchor for the operator who saved the shape. |

**Canonical spec:** `guide/archive/extract_data.md` (the
shipped feature surface). Backing model:
`app/db/models/data_shape.py`. File-gen lives in
`app/services/extracts/data_shape_extract.py`; service-layer
CRUD + validation lives in `app/services/data_shapes.py`.

---

## 10. CSV export / import coverage

> **Inclusion rule:** *if the operator were setting up an
> equivalent new session from scratch, would they have to retype
> this?* Yes → in the export. No (machine-derived from operator
> typing, system-emitted record, per-instance state, or per-operator
> credential) → excluded.

The CSVs split the work three ways:

1. **Settings CSV** (`{code}_settings.csv`) — 3-column
   `field,value,data_type` shape capturing every per-session
   configuration field the operator typed.
2. **Per-entity CSVs** (`{code}_reviewers.csv`,
   `{code}_reviewees.csv`, `{code}_relationships.csv`,
   `{code}_observers.csv`) — round-trip with the per-entity
   importers. **There is no `{code}_assignments.csv`:** assignments
   are derived (rule-based engine + roster + relationships), not an
   input to a new session, so the download has no place in a
   porting bundle. The RuleSet selection itself travels in the
   Settings CSV via the per-instrument `rule_set_name` field.
3. **Responses CSV** (`{code}_responses.csv`) — long,
   row-per-answer shape for downstream analysis.
   **Independent of the porting workflow** — no operator-facing
   importer and not part of the settings round-trip; Rehydrate is its
   one reader (`spec/rehydrate.md`).

### What wins when a form and a Settings CSV both set a field

`POST /operator/sessions` applies a Settings CSV after creating the
session. `name`, `code`, `description`, `deadline` and `help_contact`
are *fill-blanks* (the form wins where it was filled in); every other
`session.*` key is *force-applied* (the CSV wins); `assignment_mode`
and `status` are ignored on import; and the Create page's Tags box wins
by being written after the CSV. The rule, and what it rules out, is
`spec/csv_contracts.md` § *Settings CSV — apply precedence*; the §2 row
below lists the fields.

### Coverage by inventory section

| § | Section | In CSV? | Where / why |
|---|---------|---------|-------------|
| §1 | Operator-level (`users` + SMTP) | ❌ | Per-operator identity and preferences, plus the kept, unedited `smtp_*` columns; not per-session. |
| §2 | Per-session metadata | ✅ All | `name`, `code`, `description`, `deadline`, `help_contact`, `display_timezone`, `self_reviews_active`, `relationships_enabled`, `observers_enabled`, `symmetric_review`, `reviewer_self_fields`, `reviewee_self_fields`, `observer_self_fields`, plus the scheduled-event columns (`scheduled_activate_at`, `responses_release_at`, `responses_release_until`, `invite_offsets`, `reminder_offsets`, `archive_offset`, `retention_exception`, `retention_overrides`) → Settings CSV. `status`, `assignment_mode` and `activated_at` are machine-derived (excluded); `created_by_user_id` is identity, and `public_id` and `form_key` are a handle and a secret (excluded). On import the first five are fallback values and the rest are force-applied (above): each forced slot is session config rather than operator-typed identity, and a created session always has it set, so a fallback would never fire. The two feature toggles are forced except off while their roster has rows, which leaves them on (`spec/participant_model.md` §2); `symmetric_review` is forced except on while either roster has rows, which leaves it off (`spec/csv_contracts.md` §3.3). |
| §3 | Email-template overrides | ✅ All | All 12 string keys + `responses_received_enabled` → Settings CSV. None / `""` / key-absent collapse to empty cell on export; importer treats empty as "use the default". |
| §4 | Per-instrument | ✅ All | All operator-typed columns → Settings CSV, plus `accepting_responses`, which is lifecycle-set (Activate opens every instrument) and round-trips only for a faithful copy. **Instrument-level:** `name` / `short_label` / `description` / `order` / `accepting_responses` / `sort_display_fields` / `group_kind` / `rule_set_id` (resolved to `rule_set_name`) / `column_widths` (Band 2 drag-gripper widths) / `starts_new_page` (page-break flag) / `self_reviews_active` (the Self review toggle; a file without the row seeds it from the session's flag) / `intro_layout` (the intro layout chip; an absent row keeps the default) / `band2_state` (Band 2 chip selections + sample-reviewee pick; not the sample-group member ids, which name this session's reviewees). **Per response field:** `field_key` / `label` / `response_type` / `required` / `help_text` / `help_text_visible` / inline `data_type` / `min` / `max` / `step` / `list_csv` / `scale` / `scale_labels` / `visible` / branching's `branch_parent` (by `field_key`) / `branch_op` / `branch_value` / `branch_mode` (`spec/csv_contracts.md` §3.3). **Per display field:** `source_type` / `source_field` / `visible` (a locked Name or Email row imports shown whatever its `visible` says). **Per-instrument visibility policy:** the `instruments[n].view_policies[<audience>].*` rows (the 3 × 2 chip grid — Reviewers / Reviewees / Observers × Session-ongoing / Responses-released, each cell taking the modes `spec/visibility_policy.md` §3.1 allows it, plus the reviewee and observer rows' `after_release_reviewer_identity`). The columns take only the values legal for their `(audience, window)` **cell**, not merely any word from the vocabulary: the import validates each cell against `_PER_CELL_VALID_MODES` and rejects the apply with a named error on an illegal one. The case that matters is an observer `raw` / `anonymized` grant on `while_ongoing`, which would show individual responses mid-review; the database refuses any illegal cell as well (`spec/visibility_policy.md` §3.1). An older bundle's retired reviewer `summarized` released cell is read as off instead. **Band 1 link rule:** `band1_touched_links` (the operator's hand-touched link set; an import whose list lacks any of `link1` / `link2` / `link3` leaves that instrument not set up). `deadline_closed_at`, `session_seq` and the `cached_reconcile_*` columns are machine-derived (excluded). `rule_set_id` is the sole source of truth for a pinned instrument. |
| §5 | Reviewers / Reviewees / Relationships / Observers | ✅ All | Reviewers / Reviewees / Relationships / Observers each in their own per-entity CSV; round-trips with the existing importers (`reviewers.imported` / `reviewees.imported` / `relationships.imported` / `observers.imported` audit-event paths). The `{code}_observers.csv` download is exposed on the Extract Setup card (conditionally, when `observers_enabled`) via `GET /operator/sessions/{id}/export/observers.csv`; the Zip-all bundle includes it when the toggle is on. |
| §7 | Browser-local UI state | ❌ | Cosmetic per-browser preferences; carry over via the operator's own browser, not via export. |
| §8 | Deployer env config | ❌ | Deployer-set; not operator-determined. |
| §2.5 | `session_field_labels` (per-session friendly labels) | ✅ Roster headers | Round-trip via the **roster CSV headers** as the sole carrier: the tag friendly label rides on its column as a `ReviewerTag1.<label>` suffix. **Not** in the Settings CSV (a stale `field_labels.*` row in an old bundle is silently ignored on apply). Allowlist: the nine tag slots, via `field_label_csv._LABELABLE_COLUMNS`. |
| §9 | `session_rule_sets` | ✅ All | All rows → Settings CSV. **An unrecognized `session_rule_sets[n].<attr>` row on input is rejected, not skipped**: the parse phase raises and the whole apply fails before anything is written. The same holds for every structured section — an unknown attribute of `instruments[n]` or of its `display_fields[m]`, `response_fields[m]` or `view_policies[<audience>]`, of `session_tags[n]` or `data_shapes[n]`, and an unknown `email_overrides` slot are all refused, apart from the retired attributes `spec/csv_contracts.md` §3.3 accepts and drops. Only an unrecognized top-level path, or an unrecognized `session.<key>`, falls to the silent ignore — so a `library_name` rule-set row fails the apply until it is removed. |
| §9.5 | `data_shapes` | ✅ All | Each saved Data shape ships these `data_shapes[N].*` rows in the Settings CSV — `name`, `axis`, `instrument_short_label` (portable ref), `instrument` (the instrument's `instruments[n]` number in the same bundle, blank for an unscoped shape), `response_field_key` (portable ref), `column_chip_slots` (JSON list), `self_review_handling` (Self-review handling chip state), and `include_empty_rows` (Empty-row drop chip state). The import resolves the instrument by `short_label` and, when that is blank, matches nothing, or matches more than one instrument (short labels need not be unique), by the `instrument` number — the instrument the apply built from that block — so a shape on an instrument with no short label keeps its scope; the response field resolves by `field_key` within it. Unresolved refs drop the shape's FK columns to NULL (CASCADE-on-instrument-delete handles the same case post-import). A bundle without the `instrument` row (exported before 2026-10-06) resolves by label alone, except that a label shared by two instruments leaves the shape unscoped rather than picking one; a non-number in the row fails the apply. **A bundle missing either chip row still imports:** absent `self_review_handling` applies `include_self`, absent `include_empty_rows` applies `True` — the chip defaults. An unrecognized `self_review_handling` string falls back to `include_self` rather than failing the apply. |
| n/a | Responses (reviewer-typed) | ✅ (analytics only) | `{code}_responses.csv` — long row-per-answer shape for downstream analysis. **No operator-facing importer** and no settings round-trip; Rehydrate reads it back (`spec/rehydrate.md`). |
| n/a | Audit events (`audit_events`) | ✅ (analytics only) | `{code}_audit_log.csv` — 7-column wide CSV (`EventType` / `Severity` / `Summary` / `ActorEmail` / `CorrelationId` / `CreatedAt` / `DetailJson`) with the canonical detail envelope JSON-encoded in the trailing column. **No import counterpart**, no round-trip — audit events are system-emitted. The route carries **no Extract Data tile**: the operator-facing surface is the Sys Admin page's per-session Diagnostics row, which is where audit-data downloads belong. **The ✅ is about the extract, not about this inventory**: audit events are system-emitted, so they are outside the operator-settings scope this document covers (see the top-of-doc exclusion) and there is nothing here to round-trip. The row is listed so a reader looking for the audit CSV finds it. |

### Bundles

Two whole-session bundles: the **setup bundle** (`{code}_setup.zip`,
all setup CSVs including Observers when enabled) via the Extract
Setup card's Zip-all tile, and the **responses bundle**
(`{code}_responses.zip`) via the Extract data tab's intro card; the
By instrument and Data shaper cards zip their own files
(`spec/csv_contracts.md` §6). Quick Setup and the Setup-page uploads
read one CSV per upload. Rehydrate is the one path that takes the
bundles, unpacking each uploaded ZIP's CSV members (`spec/rehydrate.md`
§4); it is gated off by `REHYDRATE_ENABLED` (§8).

**Canonical spec:** `spec/csv_contracts.md` (column shapes, parsing
rules, and the round-trip stability contract).

---

## See also

- `app/config.py` — env-config source of truth.
- `app/db/models/` — SQLAlchemy declarations for every persisted
  setting named here. The §2.5 / §9 backing tables live in
  `session_field_label.py` and `session_rule_set.py`.
- `app/services/operator_settings.py` — Operator Settings save /
  load flow.
- `app/services/email_templates.py` — `OVERRIDE_KEYS` +
  `RESPONSES_RECEIVED_ENABLED_KEY`.
- `spec/csv_contracts.md` — the CSV export / import contract
  referenced by §10.
- `spec/setup_pages.md` — the inline-editable Setup rows + Add +
  Inactivate / Reactivate UI for Reviewers / Reviewees /
  Relationships / Observers.
