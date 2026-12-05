"""Email-template rendering for invitations, reminders, and the
post-submit responses-received confirmation.

Layered between its consumers — ``app/services/invitations.py`` today;
the reviewer-submit enqueue once Segment 14B wires it — and the
``email_template_overrides`` JSON column on ``ReviewSession`` (populated by the operator-facing
editor — Segment 11E PRs 2 + 6). Per-session overrides fall through
key-by-key to the in-code defaults below; rendering uses
``string.Template.safe_substitute`` so a typo'd merge tag in an
override doesn't 500 the send path.

Merge-field sets:

- Invitation / reminder: ``$reviewer_name``, ``$session_name``,
  ``$deadline``, ``$help_contact``, ``$invite_url`` — five tags.
- Responses-received: ``$reviewer_name``, ``$session_name``,
  ``$deadline``, ``$help_contact``, ``$submitted_at`` — drops
  ``$invite_url`` (moot post-submit), adds ``$submitted_at``.

Operators type their templates with these tags and we substitute at
send time.

The ``string.Template``-style ``$placeholder`` syntax is preferred
over ``{{placeholder}}`` (Jinja-style) because ``Template`` is in
the stdlib and the renderer never needs full template-engine
machinery (loops / conditionals / filters) — substitution is the
whole job. The editor surface in PR 2 will document the tag
notation in operator-facing copy.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from string import Template
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session as ORMSession
from sqlalchemy.orm.exc import UnmappedInstanceError

from app.db.models import Assignment, Response, Reviewer, ReviewSession, User
from app.services import audit as audit_service
from app.services.date_formatting import format_datetime, gmt_offset_zone_label
from app.services.sessions import resolve_session_timezone

# Default templates: what a session whose ``email_template_overrides``
# is ``NULL`` renders, less any line whose tag resolves empty
# (``_drop_empty_lines``).

DEFAULT_INVITATION_SUBJECT = "Invitation to review: $session_name"
DEFAULT_INVITATION_BODY = (
    "Hi $reviewer_name,\n"
    "\n"
    "You've been invited to review for $session_name.\n"
    "Please complete your review by $deadline.\n"
    "\n"
    "Open this link and sign in with your institutional MS365 account: "
    "$invite_url\n"
    "\n"
    "Questions? Contact $help_contact.\n"
)
DEFAULT_REMINDER_SUBJECT = "Reminder: review for $session_name"
DEFAULT_REMINDER_BODY = (
    "Hi $reviewer_name,\n"
    "\n"
    "Your review for $session_name isn't complete yet.\n"
    "Please complete your review by $deadline.\n"
    "\n"
    "Open this link and sign in with your institutional MS365 account: "
    "$invite_url\n"
    "\n"
    "Questions? Contact $help_contact.\n"
)
DEFAULT_RESPONSES_RECEIVED_SUBJECT = "Responses received: $session_name"
DEFAULT_RESPONSES_RECEIVED_BODY = (
    "Hi $reviewer_name,\n"
    "\n"
    "Thanks. Your responses for $session_name are recorded as of "
    "$submitted_at.\n"
    "\n"
    "Questions? Contact $help_contact.\n"
)

# What an operator's own body reads for ``$help_contact`` when the
# session has none: an override is prose we can't reshape, and
# "Contact ." is worse than naming who to ask (participant audit L5).
# A default body drops the line instead (``_drop_empty_lines``).
HELP_CONTACT_FALLBACK = "the person running this review"

_TAG = re.compile(r"\$(?:([A-Za-z_][A-Za-z0-9_]*)|\{([A-Za-z_][A-Za-z0-9_]*)\})")


# Override-keys recognised on ``ReviewSession.email_template_overrides``.
# Listed here so a future addition (or the editor in PR 2) has one
# place to update. The ``responses_received_enabled`` boolean toggle
# lives outside this tuple — ``set_overrides`` only handles string
# overrides; ``responses_received_enabled`` has its own getter / setter.
OVERRIDE_KEYS = (
    "invitation_subject",
    "invitation_body",
    "invitation_cc",
    "invitation_bcc",
    "reminder_subject",
    "reminder_body",
    "reminder_cc",
    "reminder_bcc",
    "responses_received_subject",
    "responses_received_body",
    "responses_received_cc",
    "responses_received_bcc",
)
RESPONSES_RECEIVED_ENABLED_KEY = "responses_received_enabled"


def _resolve(review_session: ReviewSession, key: str, default: str) -> str:
    """Return the operator-supplied override for ``key`` if non-empty,
    otherwise ``default``. Treats ``NULL`` (no overrides at all) and
    a missing-or-empty key both as fall-through."""
    overrides = review_session.email_template_overrides or {}
    value = overrides.get(key)
    if isinstance(value, str) and value.strip():
        return value
    return default


def _substitute(template_str: str, **merge: Any) -> str:
    """``string.Template.safe_substitute`` with stringified values.

    ``safe_substitute`` returns the literal placeholder when a key
    is missing or unknown — the editor surface in PR 2 will warn an
    operator who introduces an unrecognised tag, but at send time
    we never want a typo to 500 the request.
    """
    return Template(template_str).safe_substitute(
        {k: ("" if v is None else str(v)) for k, v in merge.items()}
    )


def _format_in_session_zone(review_session: ReviewSession, value: datetime) -> str:
    """A date in the session's resolved zone, like every other
    session-scoped surface (spec/timezone_display.md), named after it:
    an email is read outside the app, where nothing else says which
    zone ``17:00`` is in (participant audit L5)."""
    zone = resolve_session_timezone(review_session)
    return f"{format_datetime(value, zone)} ({gmt_offset_zone_label(zone, value)})"


def _format_deadline(review_session: ReviewSession, reviewer: Reviewer | None = None) -> str:
    """``$deadline``: the session's End, or the reviewer's own End when
    they have one later than it (segment 20S); empty with neither."""
    end = review_session.deadline
    # Previews pass a stand-in reviewer with no `end_at`.
    own: datetime | None = getattr(reviewer, "end_at", None)
    if own is not None and (end is None or _utc(own) > _utc(end)):
        end = own
    if end is None:
        return ""
    return _format_in_session_zone(review_session, end)


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _drop_empty_lines(template_str: str, merge: dict[str, str]) -> str:
    """For a default body only: drop each line naming a tag that
    resolves empty (no deadline, no help contact, a nameless reviewer),
    then any blank line left doubled or trailing, so the default never
    mails "Contact ." or "by ." An operator's own body is rendered as
    written."""
    kept = [
        line
        for line in template_str.split("\n")
        if not any(merge.get(m.group(1) or m.group(2)) == "" for m in _TAG.finditer(line))
    ]
    lines: list[str] = []
    for line in kept:
        if line == "" and (not lines or lines[-1] == ""):
            continue
        lines.append(line)
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines) + "\n"


def _body(review_session: ReviewSession, key: str, default: str, merge: dict[str, str]) -> str:
    """Render a body: the operator's override as written, with
    ``$help_contact`` falling back to ``HELP_CONTACT_FALLBACK``; or the
    default with its empty lines dropped."""
    override = get_override(review_session, key)
    if override is not None and override.strip():
        return _substitute(
            override,
            **{**merge, "help_contact": merge["help_contact"] or HELP_CONTACT_FALLBACK},
        )
    return _substitute(_drop_empty_lines(default, merge), **merge)


def _help_contact(review_session: ReviewSession) -> str:
    """The contact as a merge value: spaces alone are no contact, so it
    resolves empty, and an overridden body gets ``HELP_CONTACT_FALLBACK``
    (``_body``) rather than whitespace."""
    return (review_session.help_contact or "").strip()


def _merge_context(
    review_session: ReviewSession,
    reviewer: Reviewer | None,
    invite_url: str,
) -> dict[str, str]:
    return {
        "reviewer_name": (reviewer.name if reviewer is not None else ""),
        "session_name": review_session.name,
        "deadline": _format_deadline(review_session, reviewer),
        "help_contact": _help_contact(review_session),
        "invite_url": invite_url,
    }


def render_invitation(
    review_session: ReviewSession,
    reviewer: Reviewer,
    invite_url: str,
) -> tuple[str, str]:
    """Returns ``(subject, body)`` for the invitation email."""
    merge = _merge_context(review_session, reviewer, invite_url)
    subject = _substitute(
        _resolve(review_session, "invitation_subject", DEFAULT_INVITATION_SUBJECT),
        **merge,
    )
    body = _body(review_session, "invitation_body", DEFAULT_INVITATION_BODY, merge)
    # Every invitation carries its link. Reminders reuse the token in the
    # link found in the latest invitation's body (``most_recent_invitation_url``),
    # so an override without ``$invite_url`` made every later reminder
    # a fresh invitation that rotated the token (participant audit L5).
    # Checked on the rendered body, so an escaped ``$$invite_url`` (which
    # renders as the literal tag, not the link) still gets the line.
    if invite_url and invite_url not in body:
        body = body.rstrip("\n") + f"\n\nOpen this link: {invite_url}\n"
    return subject, body


def render_reminder(
    review_session: ReviewSession,
    reviewer: Reviewer,
    invite_url: str,
) -> tuple[str, str]:
    """Returns ``(subject, body)`` for the reminder email."""
    merge = _merge_context(review_session, reviewer, invite_url)
    subject = _substitute(
        _resolve(review_session, "reminder_subject", DEFAULT_REMINDER_SUBJECT),
        **merge,
    )
    body = _body(review_session, "reminder_body", DEFAULT_REMINDER_BODY, merge)
    return subject, body


def _latest_submitted_at(review_session: ReviewSession, reviewer: Reviewer) -> datetime | None:
    """Most recent ``Response.submitted_at`` across all responses for
    ``reviewer`` in ``review_session``, or ``None`` if nothing has been
    submitted yet.

    Used by ``render_responses_received`` to resolve ``$submitted_at``.
    Pulls the SQLAlchemy session off ``reviewer`` via ``object_session``
    to keep the render signature symmetric with ``render_invitation``
    / ``render_reminder`` (no ``db`` parameter). Returns ``None`` for
    duck-typed test stand-ins (``object_session`` raises
    ``UnmappedInstanceError``) and for mapped instances detached from
    a session — callers fall back to a placeholder string."""
    try:
        db = ORMSession.object_session(reviewer)
    except UnmappedInstanceError:
        return None
    if db is None:
        return None
    return db.execute(
        select(func.max(Response.submitted_at))
        .join(Assignment, Response.assignment_id == Assignment.id)
        .where(
            Assignment.session_id == review_session.id,
            Assignment.reviewer_id == reviewer.id,
        )
    ).scalar()


def _format_submitted_at(review_session: ReviewSession, submitted_at: datetime | None) -> str:
    """Format ``$submitted_at`` for the responses-received body, in the
    session's resolved zone.

    Returns ``"(not yet submitted)"`` when no submission exists yet —
    only the editor preview path hits this branch in practice; the
    live send path always has a stamped ``submitted_at``."""
    if submitted_at is None:
        return "(not yet submitted)"
    return _format_in_session_zone(review_session, submitted_at)


def render_responses_received(review_session: ReviewSession, reviewer: Reviewer) -> tuple[str, str]:
    """Returns ``(subject, body)`` for the responses-received
    confirmation sent when a reviewer submits their review.

    Drops ``$invite_url`` (moot post-submit); adds ``$submitted_at``,
    formatted ``YYYY-MM-DD HH:MM (GMT+8 Asia/Singapore)`` in the session's zone. Empty
    lines and the help-contact fallback follow ``_body``."""
    submitted_at = _latest_submitted_at(review_session, reviewer)
    merge: dict[str, str] = {
        "reviewer_name": reviewer.name,
        "session_name": review_session.name,
        "deadline": _format_deadline(review_session),
        "help_contact": _help_contact(review_session),
        "submitted_at": _format_submitted_at(review_session, submitted_at),
    }
    subject = _substitute(
        _resolve(
            review_session,
            "responses_received_subject",
            DEFAULT_RESPONSES_RECEIVED_SUBJECT,
        ),
        **merge,
    )
    body = _body(
        review_session,
        "responses_received_body",
        DEFAULT_RESPONSES_RECEIVED_BODY,
        merge,
    )
    return subject, body


def responses_received_enabled(review_session: ReviewSession) -> bool:
    """Per-session toggle: should the responses-received confirmation
    auto-send when a reviewer submits?

    Default ``True`` when the override key is missing or stored as a
    non-bool (the editor's checkbox starts checked). Honours an
    explicit ``True`` and an explicit ``False``. Read at submit time by
    ``invitations.queue_responses_received``, which queues the
    confirmation in the outbox; nothing transmits it until a transport
    exists (spec/email_template_editor.md §7)."""
    overrides = review_session.email_template_overrides or {}
    value = overrides.get(RESPONSES_RECEIVED_ENABLED_KEY)
    if isinstance(value, bool):
        return value
    return True


def set_responses_received_enabled(
    review_session: ReviewSession, enabled: bool
) -> list[Any] | None:
    """Update the per-session "send on submit" toggle.

    Stores explicit ``False`` when the operator opts out. When
    ``enabled`` is ``True`` (the default), removes the key entirely so
    the JSON stays minimal — the reader treats both "key absent" and
    "explicit ``True``" identically. Returns ``[old, new]`` for the
    audit detail when the effective value changes; ``None`` otherwise."""
    current: dict[str, Any] = dict(review_session.email_template_overrides or {})
    raw = current.get(RESPONSES_RECEIVED_ENABLED_KEY)
    old_effective = raw if isinstance(raw, bool) else True
    if old_effective == enabled:
        return None
    if enabled:
        current.pop(RESPONSES_RECEIVED_ENABLED_KEY, None)
    else:
        current[RESPONSES_RECEIVED_ENABLED_KEY] = False
    review_session.email_template_overrides = current or None
    return [old_effective, enabled]


def cc_bcc_for(review_session: ReviewSession, kind: str) -> tuple[str | None, str | None]:
    """Returns ``(cc, bcc)`` from the override JSON for the given email
    kind. ``kind`` is ``"invitation"``, ``"reminder"``, or
    ``"responses_received"``; values are the raw operator-entered
    comma-separated strings, or ``None`` when the override is unset
    / blank.

    Consumed by the queue path in ``app.services.invitations`` to
    populate ``EmailOutbox.cc_emails`` / ``bcc_emails`` (added by the
    Segment 11C PR 2 outbox-schema slice)."""
    cc_key = f"{kind}_cc"
    bcc_key = f"{kind}_bcc"
    overrides = review_session.email_template_overrides or {}
    cc = overrides.get(cc_key)
    bcc = overrides.get(bcc_key)
    cc_value = cc.strip() if isinstance(cc, str) and cc.strip() else None
    bcc_value = bcc.strip() if isinstance(bcc, str) and bcc.strip() else None
    return cc_value, bcc_value


# ── Editor helpers (Segment 11E PR 2) ────────────────────────────────────


# Maps each (template, field) pair to its override key + default value.
# The editor's GET / POST handlers iterate the appropriate slice; the
# table is the single source of truth for which (template, field)
# pairs the editor surfaces.
TEMPLATE_FIELDS: dict[str, list[dict[str, str]]] = {
    "invitation": [
        {"field": "subject", "key": "invitation_subject", "default": DEFAULT_INVITATION_SUBJECT},
        {"field": "body", "key": "invitation_body", "default": DEFAULT_INVITATION_BODY},
        {"field": "cc", "key": "invitation_cc", "default": ""},
        {"field": "bcc", "key": "invitation_bcc", "default": ""},
    ],
    "reminder": [
        {"field": "subject", "key": "reminder_subject", "default": DEFAULT_REMINDER_SUBJECT},
        {"field": "body", "key": "reminder_body", "default": DEFAULT_REMINDER_BODY},
        {"field": "cc", "key": "reminder_cc", "default": ""},
        {"field": "bcc", "key": "reminder_bcc", "default": ""},
    ],
    "responses_received": [
        {
            "field": "subject",
            "key": "responses_received_subject",
            "default": DEFAULT_RESPONSES_RECEIVED_SUBJECT,
        },
        {
            "field": "body",
            "key": "responses_received_body",
            "default": DEFAULT_RESPONSES_RECEIVED_BODY,
        },
        {"field": "cc", "key": "responses_received_cc", "default": ""},
        {"field": "bcc", "key": "responses_received_bcc", "default": ""},
    ],
}


def is_customized(review_session: ReviewSession) -> bool:
    """Whether any of the session's email templates carries an override.

    An override is a non-blank string under one of ``OVERRIDE_KEYS``, the
    same test ``_resolve`` applies; ``responses_received_enabled`` is a
    toggle, not template text, so it does not count. Session Home's Email
    Template pill reads *Customized* or *Default* from this, and the
    Validate page's coverage row reads *Custom overrides* or *Default (no
    overrides)*: a session always has usable email, from the defaults, so
    neither state is missing anything."""
    return any((get_override(review_session, key) or "").strip() for key in OVERRIDE_KEYS)


def get_override(review_session: ReviewSession, key: str) -> str | None:
    """Returns the operator-supplied override for ``key``, or ``None``
    if no override is set. Distinct from ``_resolve`` which falls back
    to the default — the editor needs to know whether an override
    exists so it can decide whether to render a "Reset to default"
    link next to the field."""
    overrides = review_session.email_template_overrides or {}
    value = overrides.get(key)
    if isinstance(value, str):
        return value
    return None


def set_overrides(
    review_session: ReviewSession,
    updates: dict[str, str | None],
) -> dict[str, list[Any]]:
    """Apply per-key updates to the session's
    ``email_template_overrides`` JSON. Returns a ``{key: [old, new]}``
    diff for audit. ``None`` value removes the key (resets to default);
    a string value upserts."""
    current: dict[str, Any] = dict(review_session.email_template_overrides or {})
    changes: dict[str, list[Any]] = {}
    for key, new_value in updates.items():
        if key not in OVERRIDE_KEYS:
            continue
        old_value = current.get(key)
        if new_value is None:
            if old_value is not None:
                changes[key] = [old_value, None]
                del current[key]
        else:
            if old_value != new_value:
                changes[key] = [old_value, new_value]
                current[key] = new_value
    review_session.email_template_overrides = current or None
    return changes


# --------------------------------------------------------------------------- #
# Audit emit helpers (Segment 11K PR 6)
#
# These two helpers were lifted from the ``setupinvite_save`` and
# ``setupinvite_reset`` route handlers in ``app/web/routes_operator.py``
# so the route stays thin and PR 7 of Segment 11K can sweep them
# through the canonical-shape migration alongside the other settings
# emitters in one PR. The emitted ``detail`` shape is byte-identical
# to the pre-relocation form; canonical-shape conversion happens in
# PR 7.
# --------------------------------------------------------------------------- #


ARCHIVED_MESSAGE = "Session is archived; its email templates are read-only."


def lock_for_edit(db: ORMSession, review_session: ReviewSession) -> ReviewSession:
    """Lock and re-read the session before an editor write, refusing an
    archived one: an edit moved ``updated_at``, which the Archive page
    reads as the archived date (findings O2, author's ruling
    2026-10-22). Under the lock, so an archive committed since the page
    loaded refuses too."""
    from app.services import session_lifecycle

    return session_lifecycle.require_not_archived(db, review_session, message=ARCHIVED_MESSAGE)


def record_template_change(
    db: ORMSession,
    *,
    review_session: ReviewSession,
    user: User,
    template: str,
    changes: dict[str, list[Any]],
    correlation_id: str | None,
) -> None:
    """Emit ``email_template.updated`` for a Save on the editor.

    No-op if ``changes`` is empty (a Save with no diffs writes no
    audit row, matching the pre-relocation behaviour).
    """
    if not changes:
        return
    audit_service.write_event(
        db,
        event_type="email_template.updated",
        summary=(f"Session {review_session.code}: {template} template updated"),
        actor_user_id=user.id,
        session=review_session,
        payload=audit_service.changes({k: list(v) for k, v in changes.items()}),
        context={"template": template},
        correlation_id=correlation_id,
    )


def record_template_reset(
    db: ORMSession,
    *,
    review_session: ReviewSession,
    user: User,
    template: str,
    field: str,
    changes: dict[str, list[Any]],
    correlation_id: str | None,
) -> None:
    """Emit ``email_template.reset`` for a per-field Reset to default.

    No-op if ``changes`` is empty (the field was already at default).
    """
    if not changes:
        return
    audit_service.write_event(
        db,
        event_type="email_template.reset",
        summary=(f"Session {review_session.code}: {template}.{field} reset to default"),
        actor_user_id=user.id,
        session=review_session,
        payload=audit_service.changes({k: list(v) for k, v in changes.items()}),
        context={"template": template, "field": field},
        correlation_id=correlation_id,
    )
