"""View-shape adapter package.

Was a single 3,483-line module until the §12.B ladder
(``guide/archive/major_refactor.md``) carved it into per-page / per-entity
sub-modules. The public surface is preserved here as an explicit
re-export wall so external callers — both
``from app.web import views`` and
``from app.web.views import <symbol>`` — continue to work
byte-identical to the pre-package shape.

Final layout (post-PR-10):

- ``_responses.py``      — Responses page rows
- ``_extract_data.py``   — Extract Data card
- ``_invitations.py``    — Invitations page rows
- ``_filters.py``        — shared filter / search helpers
- ``_setup.py``          — Setup overview rows + status pills
- ``_instruments.py``    — Instruments page context
- ``_quick_setup.py``    — Quick Setup card
- ``_validate.py``       — Validate page
- ``_previews.py``       — Email + reviewer-surface previews
- ``_rule_builder.py``   — Rule Builder + Rule Based card

The ``views.py`` seam is the canonical "view-shape adapter" layer
(per CLAUDE.md / AGENTS.md): translates domain objects into the
dataclasses / row tuples templates iterate over. Routes import
from this package; templates do not.
"""

from __future__ import annotations

# Sys Admin → Accounts toolbar (guide/admin_pages_refine.md Item 1).
from ._accounts import (
    ACCOUNT_CATEGORIES,
    ACCOUNT_CHIPS_COOKIE,
    ACCOUNT_ROLE_OPTIONS,
    AccountChip,
    AccountOverviewPill,
    AccountView,
    account_chips_cookie,
    account_refusal_message,
    account_view_from_query,
    account_view_query,
    build_account_chips,
    build_account_overview_pills,
    parse_account_view,
    remembered_account_chips,
)

# Assignments page status blocks + Generate context (Segment 15B
# Slice 3a).
from ._assignments import (
    AssignmentsPageContext,
    InstrumentStatusBlock,
    build_assignments_page_context,
)

# Audit log viewer (Segment 16C PR 1 + PR 2 + PR 3).
from ._audit_log import (
    AuditDetailChangeRow,
    AuditDetailKVRow,
    AuditDetailRender,
    AuditDetailSection,
    AuditDetailSetChanges,
    AuditLogFilterFormContext,
    AuditLogRowsContext,
    AuditLogTableRow,
    AuditLogZone,
    build_audit_log_filter_form,
    build_audit_log_rows,
    filters_querystring,
    format_audit_detail,
    parse_audit_log_filters,
    resolve_audit_log_zone,
)

# The Invitations table card's Bulk actions block (segment 20T).
from ._bulk_actions import (
    BulkActions,
    BulkGroup,
    build_bulk_actions,
    bulk_group_members,
    bulk_groups,
    bulk_result_notice,
)
from ._directory_check import DirectoryCheck, last_directory_check, unmatched_count
from ._email_composer import ComposerFields, build_composer_fields

# Extract Data card on Session Home (sliced in PR 2).
from ._extract_data import (
    ExtractDataContext,
    ExtractDataRow,
    build_extract_data_context,
)
from ._filters import (
    ASSIGNMENTS_STATUS_OPTIONS,
    INVITATIONS_STATUS_OPTIONS,
    OBSERVERS_STATUS_OPTIONS,
    RELATIONSHIPS_STATUS_OPTIONS,
    RESPONSES_STATUS_OPTIONS,
    REVIEWEES_STATUS_OPTIONS,
    REVIEWERS_DATALIST_CAP,
    REVIEWERS_STATUS_OPTIONS,
    SESSIONS_DATALIST_CAP,
    assignments_picked_handles,
    assignments_search_options,
    filter_invitations_rows,
    filter_observers_rows,
    filter_relationships_rows,
    filter_responses_rows,
    filter_reviewees_rows,
    filter_reviewers_rows,
    invitations_search_options,
    observers_search_options,
    relationships_search_options,
    responses_search_options,
    reviewees_search_options,
    reviewers_search_options,
    sessions_filter_options,
)

# The handoff status a sender reads (segment 23C).
from ._handoffs import handoff_status

# Instruments page context + reviewer-surface heading helpers
# (sliced in PR 6).
from ._instruments import (
    InstrumentHeading,
    branch_condition_label,
    build_instruments_context,
    build_reviewer_visibility_rows,
    constraint_summary_for_field,
    display_layout_for,
    instrument_delete_landing_id,
    instrument_heading,
    intro_layout_for,
    is_web_link,
    new_model_usable_tags,
    numeric_column_ch_width,
    placeholder_for_field,
    profile_column_ch_width,
    stacked_box_chars,
    stacked_compact_ch,
)
from ._invitations import InvitationsRow, build_invitations_rows
from ._linked_rosters import rosters_editable, rosters_linked_to
from ._observer_collation import (
    InstrumentCollationSection,
    ObserverCollationContext,
    build_observer_collation_context,
)
from ._observers import (
    RuleEditState,
    cohort_rule_summary,
    rule_edit_state,
)

# Filter / search helpers shared by Invitations + Responses
# (sliced in PR 4).
from ._pager import PAGE_SIZE, Pager, PagerLink, build_pager, clamp_offset
from ._participant_chrome import (
    masked_email,
    me_notice,
    uses_participant_chrome,
)

# The /me row's status pill (participant audit M6).
from ._participant_status import (
    ParticipantStatus,
    participant_session_status,
    participant_start_at,
)
from ._preview_counts import preview_count_line

# Previews page view-shapes (sliced in PR 9): reviewer picker,
# three-tab email previews, merge-tag editor strip. The iframe-
# embedded reviewer-surface preview card was retired in the Segment
# 18Q follow-on alongside its ``SurfacePreviewContext`` /
# ``SurfacePreviewMissing`` / ``build_surface_preview_context``
# adapters.
from ._previews import (
    EMAIL_PREVIEW_TABS,
    PREVIEW_INVITE_URL_PLACEHOLDER,
    PREVIEW_PICKER_REVIEWEE_PEEK_COUNT,
    EmailBody,
    EmailPreviewTab,
    PreviewPickerContext,
    PreviewPickerOption,
    build_email_preview_body,
    build_preview_picker_context,
    email_preview_from_display,
    extract_email_from_picker_value,
    merge_tags_for_template,
    resolve_email_preview_tab,
    row_send_notice,
    send_test_notice,
)

# Responses page rows (sliced in PR 1).
from ._progress import ProgressPill, progress_pill

# Quick Setup card on Session Home + new-session preview variant
# (sliced in PR 7).
from ._quick_setup import (
    DIRECTORY_SIGN_IN,
    QuickSetupContext,
    QuickSetupSlot,
    build_new_session_quick_setup_context,
    build_quick_setup_context,
    deleted_instrument_details,
    quick_setup_kept_reviewees,
    quick_setup_url_failure,
    roster_problem_details,
    settings_error_details,
)

# A refused reviewer write's notice and typed answers (participant
# audit P3).
from ._refused_write import (
    REFUSED_CLOSED,
    REFUSED_CLOSED_EARLY,
    REFUSED_NO_ASSIGNMENTS,
    REFUSED_NOT_OPEN,
    REFUSED_PAGE_CHANGED,
    unsaved_answers,
    write_refused_notice,
)
from ._responses import ResponsesRow, build_responses_rows
from ._reviewer_dates import (
    ReviewerDates,
    closed_early_count,
    own_end_count,
    reviewer_dates,
    running_own_ends,
)

# What a reviewer is shown of their own roster entry (participant info
# Item 1).
from ._reviewer_self import (
    REVIEWER_SELF_DEFAULT,
    REVIEWER_SELF_FIELD_KEYS,
    SelfFieldChip,
    SelfFieldValue,
    observer_self_card_context,
    observer_self_line_for,
    reviewee_self_card_context,
    reviewee_self_line_for,
    reviewer_self_card_context,
    reviewer_self_chips,
    reviewer_self_kept,
    reviewer_self_label,
    reviewer_self_line,
    reviewer_self_line_for,
    reviewer_self_readout,
)

# Wave 5 PR 5.1 — ``_rule_builder`` view module retired alongside
# the Rule Builder page itself. No replacement; Band 1's inline
# editor is the canonical authoring surface for new-model rules.
# The session tables' shared sort columns and the Diagnostics filter.
from ._sessions_table import (
    ARCHIVED_SORT_KEYS,
    DIAGNOSTICS_SORT_KEYS,
    LOBBY_SORT_KEYS,
    diagnostics_filter_options,
    diagnostics_filter_text,
    instant_sort_value,
    lobby_due_session_ids,
    owned_session_ids,
    session_sort_value,
    session_status_counts,
    status_sort_cell,
    status_sort_value,
    text_sort_value,
)

# Setup overview rows + standardized status-pills row (sliced in
# PR 5).
from ._setup import (
    MissingRoster,
    RelationshipPrerequisites,
    SessionStatusPills,
    SetupRow,
    build_setup_rows,
    chip_slots,
    observer_column_state,
    relationship_column_state,
    relationship_prerequisites,
    reviewee_column_state,
    reviewer_column_state,
    session_status_pills,
)

# Sort helpers (Segment 13B PR 1 + Part 2 PR 5 + PR 6).
from ._sort import (
    apply_cookie_sort,
    decode_cookie_sort_spec,
    decode_cookie_sort_spec_for_reviewer_surface,
    order_rows_by_sort_spec,
)

# Sys Admin → System Status (segment 22G Item 1).
from ._system_status import (
    ClockCard,
    InstanceCard,
    clock_card,
    duration_label,
    instance_card,
)

# Participant chrome, masked invite address and /me notices (M8, M9,
# M11).
from ._top_line import top_line

# A refused roster upload's kinds of problem, shared by Quick Setup and
# the Setup pages' upload cards (quick_setup_update Item 3).
from ._upload_problems import UploadProblems, problem_kinds, upload_problems

# Validate page view-shape adapter (sliced in PR 8).
from ._validate import (
    VALIDATE_SEVERITY_COOKIE,
    IssueSourceGroup,
    SetupCoverageRow,
    SeverityChip,
    ValidateContext,
    build_validate_context,
    parse_validate_severities,
    validate_severity_cookie,
)

# Workflow card context builder (per spec/workflow_card.md
# A.8): shared by every Operations-row page that hosts the
# card — Assignments today; Validate / Previews / Invitations /
# Responses incoming in PRs 6+.
from ._workflow_card import (
    build_auto_send_invites_caption,
    build_auto_send_reminders_caption,
    build_manual_activate_cancellation,
    build_offset_display_rows,
    build_schedule_timeline,
    build_scheduled_activation_caption,
    build_workflow_card_context,
    parse_super_failure,
)

__all__ = [
    "rosters_editable",
    "rosters_linked_to",
    "ClockCard",
    "InstanceCard",
    "clock_card",
    "duration_label",
    "instance_card",
    "top_line",
    "REFUSED_CLOSED",
    "REFUSED_CLOSED_EARLY",
    "REFUSED_NO_ASSIGNMENTS",
    "REFUSED_NOT_OPEN",
    "REFUSED_PAGE_CHANGED",
    "unsaved_answers",
    "write_refused_notice",
    "masked_email",
    "me_notice",
    "uses_participant_chrome",
    "ParticipantStatus",
    "participant_session_status",
    "participant_start_at",
    "ACCOUNT_CATEGORIES",
    "ACCOUNT_CHIPS_COOKIE",
    "ACCOUNT_ROLE_OPTIONS",
    "AccountChip",
    "AccountOverviewPill",
    "AccountView",
    "account_chips_cookie",
    "account_refusal_message",
    "account_view_from_query",
    "account_view_query",
    "build_account_chips",
    "build_account_overview_pills",
    "parse_account_view",
    "remembered_account_chips",
    "ProgressPill",
    "progress_pill",
    # Module-level constants.
    "EMAIL_PREVIEW_TABS",
    "INVITATIONS_STATUS_OPTIONS",
    "OBSERVERS_STATUS_OPTIONS",
    "RELATIONSHIPS_STATUS_OPTIONS",
    "PREVIEW_INVITE_URL_PLACEHOLDER",
    "PREVIEW_PICKER_REVIEWEE_PEEK_COUNT",
    "RESPONSES_STATUS_OPTIONS",
    "REVIEWEES_STATUS_OPTIONS",
    "REVIEWERS_DATALIST_CAP",
    "SESSIONS_DATALIST_CAP",
    "PAGE_SIZE",
    "Pager",
    "PagerLink",
    "build_pager",
    "clamp_offset",
    "preview_count_line",
    "ASSIGNMENTS_STATUS_OPTIONS",
    "assignments_picked_handles",
    "assignments_search_options",
    "REVIEWERS_STATUS_OPTIONS",
    # Dataclasses / context shapes.
    "EmailBody",
    "AssignmentsPageContext",
    "EmailPreviewTab",
    "ExtractDataContext",
    "ExtractDataRow",
    "InstrumentCollationSection",
    "InstrumentHeading",
    "ObserverCollationContext",
    "InstrumentStatusBlock",
    "InvitationsRow",
    "IssueSourceGroup",
    "MissingRoster",
    "PreviewPickerContext",
    "PreviewPickerOption",
    "DIRECTORY_SIGN_IN",
    "QuickSetupContext",
    "QuickSetupSlot",
    "RelationshipPrerequisites",
    "ResponsesRow",
    "SessionStatusPills",
    "SetupCoverageRow",
    "SetupRow",
    "SeverityChip",
    "ValidateContext",
    # Builders / helpers.
    "build_assignments_page_context",
    "build_email_preview_body",
    "build_extract_data_context",
    "build_instruments_context",
    "build_invitations_rows",
    "build_observer_collation_context",
    "build_reviewer_visibility_rows",
    "build_new_session_quick_setup_context",
    "build_preview_picker_context",
    "extract_email_from_picker_value",
    "build_quick_setup_context",
    "roster_problem_details",
    "UploadProblems",
    "problem_kinds",
    "upload_problems",
    "settings_error_details",
    "build_responses_rows",
    "build_setup_rows",
    "build_validate_context",
    "parse_validate_severities",
    "validate_severity_cookie",
    "VALIDATE_SEVERITY_COOKIE",
    "build_auto_send_invites_caption",
    "build_auto_send_reminders_caption",
    "build_manual_activate_cancellation",
    "build_offset_display_rows",
    "build_schedule_timeline",
    "build_scheduled_activation_caption",
    "build_workflow_card_context",
    "chip_slots",
    "observer_column_state",
    "relationship_column_state",
    "relationship_prerequisites",
    "reviewee_column_state",
    "reviewer_column_state",
    "REVIEWER_SELF_DEFAULT",
    "REVIEWER_SELF_FIELD_KEYS",
    "SelfFieldChip",
    "SelfFieldValue",
    "observer_self_card_context",
    "observer_self_line_for",
    "reviewee_self_card_context",
    "reviewee_self_line_for",
    "reviewer_self_card_context",
    "reviewer_self_chips",
    "reviewer_self_kept",
    "reviewer_self_label",
    "reviewer_self_line",
    "reviewer_self_line_for",
    "reviewer_self_readout",
    "parse_super_failure",
    "constraint_summary_for_field",
    "new_model_usable_tags",
    "numeric_column_ch_width",
    "stacked_box_chars",
    "stacked_compact_ch",
    "profile_column_ch_width",
    "is_web_link",
    "RuleEditState",
    "cohort_rule_summary",
    "rule_edit_state",
    "email_preview_from_display",
    "filter_invitations_rows",
    "filter_observers_rows",
    "filter_relationships_rows",
    "filter_responses_rows",
    "filter_reviewees_rows",
    "filter_reviewers_rows",
    "instrument_delete_landing_id",
    "instrument_heading",
    "display_layout_for",
    "intro_layout_for",
    "invitations_search_options",
    "observers_search_options",
    "merge_tags_for_template",
    "row_send_notice",
    "send_test_notice",
    "ComposerFields",
    "build_composer_fields",
    "AuditDetailChangeRow",
    "AuditDetailKVRow",
    "AuditDetailRender",
    "AuditDetailSection",
    "AuditDetailSetChanges",
    "AuditLogFilterFormContext",
    "AuditLogRowsContext",
    "AuditLogTableRow",
    "AuditLogZone",
    "build_audit_log_filter_form",
    "build_audit_log_rows",
    "filters_querystring",
    "format_audit_detail",
    "ARCHIVED_SORT_KEYS",
    "DIAGNOSTICS_SORT_KEYS",
    "LOBBY_SORT_KEYS",
    "diagnostics_filter_options",
    "diagnostics_filter_text",
    "instant_sort_value",
    "lobby_due_session_ids",
    "owned_session_ids",
    "session_sort_value",
    "session_status_counts",
    "status_sort_cell",
    "status_sort_value",
    "text_sort_value",
    "apply_cookie_sort",
    "decode_cookie_sort_spec",
    "decode_cookie_sort_spec_for_reviewer_surface",
    "deleted_instrument_details",
    "quick_setup_kept_reviewees",
    "quick_setup_url_failure",
    "order_rows_by_sort_spec",
    "parse_audit_log_filters",
    "resolve_audit_log_zone",
    "placeholder_for_field",
    "branch_condition_label",
    "resolve_email_preview_tab",
    "relationships_search_options",
    "responses_search_options",
    "reviewees_search_options",
    "reviewers_search_options",
    "sessions_filter_options",
    "session_status_pills",
    "handoff_status",
    "DirectoryCheck",
    "last_directory_check",
    "unmatched_count",
    "ReviewerDates",
    "reviewer_dates",
    "running_own_ends",
    "BulkActions",
    "BulkGroup",
    "build_bulk_actions",
    "bulk_group_members",
    "bulk_groups",
    "bulk_result_notice",
    "closed_early_count",
    "own_end_count",
]
