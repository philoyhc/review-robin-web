"""Every lock on an exercise is `exercise_lock`'s, and every row locked
whole is read afresh.

The commonest bug a review found in Apply Desk was a write that did not
lock the exercise, or locked it and decided on the copy it already held
(#4154, #4552). A lock that says neither ``Exercise`` nor
``populate_existing`` looks right on the page, so this reads the code.

What it can't see: a write that takes no lock at all, which
`test_postgres_locks.py` races against a close.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select

from applydesk import db, exercise_lock, standing
from applydesk.models import Exercise

APP = Path(__file__).resolve().parents[1]
THE_LOCK = "exercise_lock.py"

#: Every other lock, by the row it holds. Add one here only for a row that
#: is not the exercise's: for that, call `exercise_lock`.
OTHER_ROWS = {
    "exercises.py::make": "the maker's person",
    "operators.py::_admin_now": "a person",
    "operators.py::_allowed": "a person",
    "operators.py::demote": "every Admin's person",
    "operators.py::promote": "a person",
    "pairs.py::edit": "a gate",
    "picking.py::entry_of": "a Create dossiers entry",
    "rr_store.py::_locked": "a gate",
    "rr_store.py::receive": "a gate",
    "submissions.py::_lock": "a person",
    "submissions.py::_locked": "an application",
}


def _functions(tree: ast.AST) -> Iterator[ast.FunctionDef | ast.AsyncFunctionDef]:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            yield node


def _locks(function: ast.AST) -> list[ast.Call]:
    """The calls that lock: ``….with_for_update()``, and a ``refresh`` or
    ``get`` passed ``with_for_update=``."""
    return [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Call)
        and (
            (isinstance(node.func, ast.Attribute) and node.func.attr == "with_for_update")
            or any(k.arg == "with_for_update" for k in node.keywords)
        )
    ]


def _statement(function: ast.AST, lock: ast.Call) -> ast.Call:
    """The whole statement a ``with_for_update`` is part of: its outermost
    call that is still a method of the same chain."""
    whole = lock
    for node in ast.walk(function):
        if isinstance(node, ast.Call) and lock in _links(node) and whole in _links(node):
            whole = node
    return whole


def _links(call: ast.Call) -> list[ast.expr]:
    """A chain's calls, outermost first: ``select(…).where(…)`` is two."""
    links: list[ast.expr] = [call]
    while isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Call):
        call = call.func.value
        links.append(call)
    return links


def _model(node: ast.AST) -> str:
    """The class a bare or dotted name gives, else ""."""
    name = node.id if isinstance(node, ast.Name) else ""
    name = node.attr if isinstance(node, ast.Attribute) else name
    return name if name[:1].isupper() else ""


def _wrong(function: ast.AST) -> list[str]:
    """What is wrong with the locks a function outside `exercise_lock` takes."""
    said: list[str] = []
    for lock in _locks(function):
        if not (isinstance(lock.func, ast.Attribute) and lock.func.attr == "with_for_update"):
            # A refresh reads afresh by itself; an exercise's is the module's.
            named = lock.args[0] if lock.args else None
            if not (isinstance(named, ast.Name) and named.id == "person"):
                said.append("a refresh that locks something other than a person")
            continue
        statement = _statement(function, lock)
        root = _links(statement)[-1]
        assert isinstance(root, ast.Call)
        if not (isinstance(root.func, ast.Name) and root.func.id == "select"):
            said.append("a lock on a query built elsewhere: write it as one statement")
            continue
        if any(_model(n) == "Exercise" for n in ast.walk(statement)):
            said.append("locks the exercise itself: call exercise_lock")
        afresh = any(
            k.arg == "populate_existing" and isinstance(k.value, ast.Constant) and k.value.value
            for link in _links(statement)
            if isinstance(link, ast.Call)
            for k in link.keywords
        )
        if any(_model(a) for a in root.args) and not afresh:
            said.append("locks a row but may keep the copy it held: add populate_existing")
    return said


def _sources() -> Iterator[tuple[str, ast.Module]]:
    for path in sorted(APP.rglob("*.py")):
        where = path.relative_to(APP).as_posix()
        if not where.startswith(("tests/", "alembic/")) and where != THE_LOCK:
            yield where, ast.parse(path.read_text())


def test_each_other_lock_is_known() -> None:
    found = {
        f"{where}::{function.name}"
        for where, tree in _sources()
        for function in _functions(tree)
        if _locks(function)
    }
    assert found == set(OTHER_ROWS), "lock an exercise with exercise_lock; list any other row's"
    outside = [
        where
        for where, tree in _sources()
        if len(_locks(tree)) != sum(len(_locks(f)) for f in _functions(tree))
    ]
    assert not outside, "a lock outside any function, or in a nested one"


def test_no_lock_is_an_exercises_or_keeps_a_stale_copy() -> None:
    wrong = {
        f"{where}::{function.name}": said
        for where, tree in _sources()
        for function in _functions(tree)
        if (said := _wrong(function))
    }
    assert not wrong


def _called(call: ast.Call) -> str:
    return call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")


def test_no_lock_is_written_as_sql() -> None:
    lock = re.compile(r"\bfor\s+(no\s+key\s+update|update|key\s+share|share)\b", re.IGNORECASE)
    texts = {
        where
        for where, tree in _sources()
        for call in ast.walk(tree)
        if isinstance(call, ast.Call) and _called(call) == "text"
        for a in ast.walk(call)
        if isinstance(a, ast.Constant) and lock.search(str(a.value))
    }
    assert not texts


def test_an_update_of_the_exercise_comes_under_its_lock() -> None:
    """An UPDATE holds the row too, but reads nothing afresh: `cells.save`
    once checked its gates first and took the exercise with one."""
    found: dict[str, bool] = {}
    for where, tree in _sources():
        for function in _functions(tree):
            calls = [c for c in ast.walk(function) if isinstance(c, ast.Call)]
            updates = [
                c.lineno
                for c in calls
                if _called(c) == "update" and any(_model(a) == "Exercise" for a in c.args)
            ]
            if updates:
                locked = [
                    c.lineno
                    for c in calls
                    if (_called(c) in ("take", "hold") and "exercise_lock" in ast.unparse(c.func))
                    or (_called(c) == "_exercise" and any(k.arg == "lock" for k in c.keywords))
                ]
                found[f"{where}::{function.name}"] = bool(locked) and min(locked) < min(updates)
    assert found == dict.fromkeys(
        ("candidates.py::_exercise", "cells.py::save", "panels_store.py::lock"), True
    )


def test_holding_an_exercise_keeps_what_was_set_on_it(applydesk_db: None) -> None:
    session = db.new_session()
    try:
        exercise = Exercise(public_id="ex0000lkw2", name="Before")
        session.add(exercise)
        session.commit()
        exercise.name = "After"
        exercise_lock.hold(session, exercise)
        assert exercise.name == "After"
    finally:
        session.close()


@pytest.mark.parametrize("how", ["take", "hold", "shared"])
def test_the_lock_reads_what_another_request_committed(applydesk_db: None, how: str) -> None:
    """A copy loaded before a close sees the close once it is locked."""
    session, other = db.new_session(), db.new_session()
    try:
        exercise = Exercise(public_id="ex0000lkw1", name="Locked")
        session.add(exercise)
        session.commit()
        assert exercise.closed_at is None
        there = other.scalars(select(Exercise).where(Exercise.public_id == "ex0000lkw1")).one()
        there.closed_at = datetime.now(UTC)
        other.commit()
        if how == "take":
            assert exercise_lock.take(session, "ex0000lkw1") is exercise
        else:
            exercise_lock.hold(session, exercise, shared=how == "shared")
        assert standing.read_only(exercise) == standing.CLOSED
    finally:
        session.close()
        other.close()


@pytest.mark.parametrize(
    ("body", "why"),
    [
        # As `exercises._locked` was until this module: the copy loaded
        # with the request decides.
        ("session.scalar(select(Exercise).where(Exercise.id == 1).with_for_update())", "itself"),
        # As `operators._lock` was: the row held, the copy not read again.
        ("session.execute(select(Exercise.id).with_for_update())", "itself"),
        # As `submissions.withdraw` was.
        ("session.refresh(exercise, with_for_update=True)", "refresh"),
        # As `panels_store._exercise` was (Codex on #4154, once fixed).
        ("session.scalar(query.with_for_update())", "built elsewhere"),
        # As the gates' were.
        ("session.scalar(select(Gate).with_for_update())", "populate_existing"),
        # Shapes the cold read got past this check.
        ("session.scalar(select(models.Exercise).with_for_update())", "itself"),
        ("session.scalar(select(models.Gate).with_for_update())", "populate_existing"),
        ("session.scalar(select(Gate).join(Exercise).with_for_update())", "itself"),
        ("session.scalar(select(Gate).with_for_update(of=Exercise))", "itself"),
        (
            "session.scalar(select(Gate).with_for_update()"
            ".execution_options(populate_existing=False))",
            "populate_existing",
        ),
    ],
)
def test_the_check_sees_each_past_shape(body: str, why: str) -> None:
    assert any(why in said for said in _wrong(ast.parse(f"def save(): {body}")))
