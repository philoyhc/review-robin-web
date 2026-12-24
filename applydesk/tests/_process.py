"""Saving a changed timeline as an operator must: a published stage keeps
its settings (FA2), so its edit is saved as a draft and then published
again."""

from __future__ import annotations

from dataclasses import replace

from applydesk import db, process_store, stages


def save_edited(public_id: str, built: tuple[stages.Stage, ...]) -> None:
    """Save ``built`` with every stage a draft, then with its own statuses."""
    session = db.new_session()
    try:
        for status in ("Draft", None):
            process_store.save(
                session,
                public_id,
                tuple(replace(st, status=status or st.status) for st in built),
                process_store.revision(public_id),
                None,
            )
            session.commit()
    finally:
        session.close()
