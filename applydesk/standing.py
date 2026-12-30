"""Whether an exercise takes changes (segment AD3, R8): an archived one and
a closed one are read-only, and every store an operator writes through asks
here under its lock on the exercise, so none can miss one of the two. An
applicant's withdrawal does too; their other posts check as they begin. The
one exception is Review Robin's answer to a transfer (`rr_store.receive`),
which its route refuses instead (`gate.require_exercise_operator`).

`MOVES` is the exercise's one transition table for its stored states:
Draft, Published and Completed are worked out from its stages
(`locks.exercise_status`); Closed and Archived are stored.
"""

from __future__ import annotations

from typing import NamedTuple

from sqlalchemy.orm import Session

from applydesk.models import Exercise


class Refusal(NamedTuple):
    key: str
    message: str


ARCHIVED = Refusal("archived", "Archived: restore it to change it.")
CLOSED = Refusal("exercise_closed", "Exercise closed: reopen it to change it.")


def read_only(exercise: Exercise) -> Refusal | None:
    """Why the exercise takes no change, else None. ``exercise`` is the row
    as the caller locked it."""
    if exercise.archived_at is not None:
        return ARCHIVED
    return CLOSED if exercise.closed_at is not None else None


def read_only_now(session: Session, exercise: Exercise) -> Refusal | None:
    """`read_only` on the row read afresh: for a caller whose copy may have
    been loaded before another change closed or archived it."""
    session.refresh(exercise, attribute_names=["archived_at", "closed_at"])
    return read_only(exercise)


#: Each move and the states it starts from; from any other it is refused,
#: in the words `refusal` gives.
MOVES: dict[str, frozenset[str]] = {
    "close": frozenset({"Published", "Completed"}),
    "reopen": frozenset({"Closed"}),
    "archive": frozenset({"Draft", "Closed"}),
    "restore": frozenset({"Archived"}),
}

_UNCLOSED = Refusal(
    "archive_unclosed", "A published exercise is closed on its Home before it is archived."
)
_NOT_ARCHIVED = Refusal("not_archived", "This exercise is not archived.")

_REFUSED: dict[tuple[str, str], Refusal] = {
    ("close", "Draft"): Refusal("close_draft", "A draft is archived without being closed."),
    ("close", "Closed"): Refusal("closed_already", "This exercise is closed already."),
    ("close", "Archived"): ARCHIVED,
    ("reopen", "Draft"): Refusal("not_closed", "This exercise is not closed."),
    ("reopen", "Published"): Refusal("not_closed", "This exercise is not closed."),
    ("reopen", "Completed"): Refusal("not_closed", "This exercise is not closed."),
    ("reopen", "Archived"): ARCHIVED,
    ("archive", "Published"): _UNCLOSED,
    ("archive", "Completed"): _UNCLOSED,
    ("archive", "Archived"): Refusal("archived_already", "This exercise is archived already."),
    ("restore", "Draft"): _NOT_ARCHIVED,
    ("restore", "Published"): _NOT_ARCHIVED,
    ("restore", "Completed"): _NOT_ARCHIVED,
    ("restore", "Closed"): _NOT_ARCHIVED,
}


def refusal(move: str, state: str) -> Refusal | None:
    """Why ``move`` is refused from ``state``, else None."""
    return None if state in MOVES[move] else _REFUSED[move, state]
