"""The one way to lock an exercise: its row held to the end of the
transaction and read afresh, so what is decided next rests on what others
last committed, not on the copy the session loaded with the request.

Before this, each store wrote its own ``SELECT … FOR UPDATE``, and one
left out, or one that kept the loaded copy, was the commonest bug a
review found (47 findings on 30 PRs). `tests/test_lock_wiring.py` fails
on a lock taken any other way.

The caller asks what the row now allows (`standing.read_only`) after the
lock, never before it. SQLite takes no row lock: `panels_store.lock` and
`candidates.exercise_row` add a write there, for the saves that need one.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from applydesk.models import Exercise


def take(session: Session, public_id: str) -> Exercise | None:
    """The exercise, locked and read afresh; None when it is not on
    record or was deleted, which each store refuses in its own words."""
    return session.scalar(
        select(Exercise)
        .where(Exercise.public_id == public_id, Exercise.deleted_at.is_(None))
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def hold(session: Session, exercise: Exercise, *, shared: bool = False) -> None:
    """Lock an exercise already loaded, deleted or not, and read it afresh.
    Flushed first, since a refresh drops what was set but not yet written.

    ``shared`` still holds off every change made under the full lock, but
    two shared holders do not wait on each other: for an application
    started, saved or submitted, which leaves the exercise's row alone."""
    session.flush()
    session.refresh(exercise, with_for_update={"read": True} if shared else True)
