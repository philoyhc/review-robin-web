"""A gate's pairs, kept (segment AD2P rung 2): the seed records each sample
gate's pairs once through `pairs.reconcile`, the fill proposing them as it
does on every request today; a second reconcile changes nothing."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from applydesk import db, pairs, sample_data, stages
from applydesk.models import AuditEvent, Dossier, Exercise, Gate, Pair, Person

pytestmark = pytest.mark.usefixtures("applydesk_db")


def _stored(public_id: str, gate_key: str) -> dict[str, list[tuple[str, str]]]:
    """Each dossier's stored evaluators, by its key on the pages: (email,
    the source's kind and ref), in their order."""
    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
        gate = session.scalars(
            select(Gate).where(Gate.exercise_id == ex.id, Gate.key == gate_key)
        ).one()
        keys = {
            d.id: d.public_id
            for d in session.scalars(select(Dossier).where(Dossier.exercise_id == ex.id))
        }
        out: dict[str, list[tuple[str, str]]] = {}
        for p, email in session.execute(
            select(Pair, Person.email)
            .join(Person, Person.id == Pair.person_id)
            .where(Pair.gate_id == gate.id)
            .order_by(Pair.dossier_id, Pair.position)
        ):
            out.setdefault(keys[p.dossier_id], []).append(
                ((email or "").casefold(), f"{p.source_kind}:{p.source_ref}")
            )
        return out
    finally:
        session.close()


def _samples() -> list[tuple[str, str]]:
    return [
        (e.public_id, c.key)
        for e in sample_data.EXERCISES
        for c in stages.plan_of(e.public_id).columns
        if isinstance(c, stages.Gate)
    ]


def test_every_sample_gate_reads_the_pairs_the_fill_draws(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rung 3's promise: a gate's page, Home, Extract and the hand-off read
    stored pairs, and they are the fill's, short and unmet alike."""
    compared = 0
    for public_id, key in _samples():
        gate = next(
            c
            for c in stages.plan_of(public_id).columns
            if isinstance(c, stages.Gate) and c.key == key
        )
        kept = stages.assignments(public_id, gate)
        with monkeypatch.context() as m:
            m.setattr(pairs, "stored", lambda *_: None)  # never reconciled: the fill
            drawn = stages.assignments(public_id, gate)
        assert kept == drawn, (public_id, key)
        assert {d: [e for e, _ in v] for d, v in _stored(public_id, key).items()} == {
            a.dossier.public_id: [e.casefold() for _, e, _ in a.evaluators]
            for a in drawn[0]
            if a.evaluators
        }
        compared += sum(len(a.evaluators) for a in drawn[0])
    assert compared  # the model's gates are filled


def test_a_second_reconcile_changes_nothing() -> None:
    session = db.new_session()
    try:
        before = session.scalar(select(func.count()).select_from(Pair))
        for e in sample_data.EXERCISES:
            ex = session.scalars(select(Exercise).where(Exercise.public_id == e.public_id)).one()
            assert not pairs.reconcile(session, ex, None, seeding=True).changed, e.public_id
            assert not pairs.reconcile(session, ex, None).changed, e.public_id
        session.commit()
        assert session.scalar(select(func.count()).select_from(Pair)) == before
        assert (
            session.scalars(
                select(AuditEvent).where(AuditEvent.event_type == "pair.seeded")
            ).first()
            is not None
        )
    finally:
        session.close()


def test_a_panel_edit_is_reconciled_before_it_commits() -> None:
    """Codex on #4354: the panels are read in the caller's session, so a
    save that empties them reconciles its own, uncommitted, change: all of
    g3's pairs go before the commit."""
    from applydesk import panels_store

    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == "wa9juxbc2t")).one()
        gate = session.scalars(
            select(Gate).where(Gate.exercise_id == ex.id, Gate.key == "g3")
        ).one()
        held = session.scalar(select(func.count()).select_from(Pair).where(Pair.gate_id == gate.id))
        assert held
        panels = [{"key": p.key, "name": p.name} for p in sample_data.panels_of(ex.public_id)]
        panels_store.save(
            session,
            ex.public_id,
            {"panels": panels, "people": []},
            ex.panels_revision,
            None,
            frozenset,
        )
        # The save reconciles in its own transaction (rung 4), so a second
        # run finds nothing left to do.
        assert not pairs.reconcile(session, ex, None).changed
        assert not session.scalar(
            select(func.count()).select_from(Pair).where(Pair.gate_id == gate.id)
        )
    finally:
        session.rollback()
        session.close()


def test_a_source_that_cannot_give_more_is_not_refilled_again() -> None:
    """Codex on #4354: a source short of its min with no one more to give,
    beside another with spare people, leaves the dossier as the fill did."""
    a = stages.Source("panel", "a", 2, 2)
    b = stages.Source("panel", "b", 0, 2)
    total = stages.Total(2, 4)
    offers = (("one@x.co",), ("two@x.co", "three@x.co"))
    got = stages.fill((a, b), total, offers)
    held = list(got.evaluators)
    assert pairs._why_wrong((a, b), total, offers, "", held) == ""  # pyright: ignore[reportPrivateUsage]  -- the rule itself


def test_a_cleared_flag_is_a_change() -> None:
    """Codex on #4354: a flag that no longer holds is cleared, which moves
    the gate's revision and is audited, as raising it was."""
    from datetime import UTC, datetime

    from applydesk.models import GateDossier

    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == "wa9juxbc2t")).one()
        gate = session.scalars(
            select(Gate).where(Gate.exercise_id == ex.id, Gate.key == "g3")
        ).one()
        dossier_id = session.scalars(select(Pair.dossier_id).where(Pair.gate_id == gate.id)).first()
        session.add(
            GateDossier(
                gate_id=gate.id,
                dossier_id=dossier_id,
                approved_at=datetime.now(UTC),
                flagged="A stale reason",
            )
        )
        session.flush()
        before = gate.pairs_revision
        got = pairs.reconcile(session, ex, None)
        assert got.cleared == 1 and got.changed and gate.pairs_revision == before + 1
        event = session.scalars(
            select(AuditEvent)
            .where(AuditEvent.event_type == "pair.reconciled")
            .order_by(AuditEvent.id.desc())
        ).first()
        assert event is not None and event.detail["counts"]["cleared"] == 1
    finally:
        session.rollback()
        session.close()


def test_a_total_the_fill_cannot_meet_is_not_refilled_again() -> None:
    """Codex on #4354: room kept for a lower source's min means spare people
    above cannot meet the Total; the dossier stays as the fill left it."""
    a = stages.Source("panel", "a", 0, 2)
    b = stages.Source("panel", "b", 2, 2)
    total = stages.Total(3, 3)
    offers = (("one@x.co", "two@x.co", "three@x.co"), ("four@x.co",))
    got = stages.fill((a, b), total, offers)
    held = list(got.evaluators)
    assert pairs._why_wrong((a, b), total, offers, "", held) == ""  # pyright: ignore[reportPrivateUsage]  -- the rule itself
    # One evaluator fewer than the fill gives is short, and refilled.
    assert pairs._why_wrong((a, b), total, offers, "", held[:-1])  # pyright: ignore[reportPrivateUsage]  -- the rule itself


def test_an_evaluator_is_never_matched_to_a_bound_snapshot() -> None:
    """Codex on #4354: a bound person's address is a snapshot, so an
    evaluator known by address alone is the pending person for it, never a
    bound account sharing it; a Panels member keeps their roster's person."""
    from applydesk import people
    from applydesk.models import Person, RosterEntry

    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == "wa9juxbc2t")).one()
        bound = Person(
            tenant_id="t",
            object_id="o-twin",
            email="twin@example.edu",
            email_key="twin@example.edu",
        )
        member = people.pending(session, "member@example.edu", None)
        session.add(bound)
        session.add(
            RosterEntry(exercise_id=ex.id, person_id=member.id, name="Member", position=999)
        )
        session.flush()
        ids = pairs._person_ids(session, ex, {"twin@example.edu", "member@example.edu"})  # pyright: ignore[reportPrivateUsage]  -- the rule itself
        assert ids["twin@example.edu"] != bound.id
        assert ids["member@example.edu"] == member.id
    finally:
        session.rollback()
        session.close()


def test_a_hand_emptied_dossier_that_leaves_the_gate_is_flagged() -> None:
    """Codex on #4354: every pair removed by hand, then taken off the gate:
    its standing is flagged though no pair is left to find it by."""
    from datetime import UTC, datetime

    from applydesk.models import GateDossier, GateEntry

    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == "wa9juxbc2t")).one()
        gate = session.scalars(
            select(Gate).where(Gate.exercise_id == ex.id, Gate.key == "g3")
        ).one()
        dossier_id = session.scalars(select(Pair.dossier_id).where(Pair.gate_id == gate.id)).first()
        for p in session.scalars(
            select(Pair).where(Pair.gate_id == gate.id, Pair.dossier_id == dossier_id)
        ):
            session.delete(p)
        session.add(
            GateDossier(gate_id=gate.id, dossier_id=dossier_id, edited_at=datetime.now(UTC))
        )
        entry = session.scalars(
            select(GateEntry).where(
                GateEntry.gate_id == gate.id, GateEntry.dossier_id == dossier_id
            )
        ).one()
        entry.entered = False
        session.flush()
        got = pairs.reconcile(session, ex, None)
        assert got.flagged == 1
        standing = session.scalars(
            select(GateDossier).where(GateDossier.dossier_id == dossier_id)
        ).one()
        assert standing.flagged == "No longer entered at this gate"
    finally:
        session.rollback()
        session.close()


def test_two_all_panels_sharing_a_member_are_not_refilled_again() -> None:
    """Codex on #4354: the member counts for the higher panel, as `fill`
    counts them, so the lower one is not short by them."""
    a = stages.Source("panel", "a", 1, 1, all_members=True)
    b = stages.Source("panel", "b", 1, 1, all_members=True)
    total = stages.Total(2, 2)
    offers = (("x@example.com",), ("x@example.com",))
    got = stages.fill((a, b), total, offers)
    held = list(got.evaluators)
    assert pairs._why_wrong((a, b), total, offers, "", held) == ""  # pyright: ignore[reportPrivateUsage]  -- the rule itself


def test_a_refill_is_judged_under_the_load_it_would_see() -> None:
    """Codex on #4354: with overlapping panels the load changes the count,
    so the trial fill runs under the other kept pairs' load."""
    a = stages.Source("panel", "a", 1, 1)
    b = stages.Source("panel", "b", 1, 1)
    total = stages.Total(2, 2)
    offers = (("y@x.co", "x@x.co"), ("x@x.co",))
    load = {"y@x.co": 1}  # a protected dossier holds y
    got = stages.fill((a, b), total, offers, load=dict(load))
    held = list(got.evaluators)
    assert [e for e, _ in held] == ["x@x.co"]  # the load moved A to x, leaving B none
    assert pairs._why_wrong((a, b), total, offers, "", held, load) == ""  # pyright: ignore[reportPrivateUsage]  -- the rule itself


def test_a_departed_hand_decision_still_counts_toward_the_load() -> None:
    """Codex on #4354: a dossier a hand decided keeps its pairs on leaving
    the gate, so they count toward the load a refill spreads by; a departed
    dossier no hand decided lets its pairs go, and they do not."""
    stored = {1: ["a@x.co"], 2: ["b@x.co"], 3: ["c@x.co"]}  # 1 entered, 2 and 3 departed
    got = pairs._kept_load(stored, still={1}, fixed={2})  # pyright: ignore[reportPrivateUsage]  -- the rule itself
    assert got == {"a@x.co": 1, "b@x.co": 1}


def test_pairs_over_a_lowered_maximum_are_refilled() -> None:
    """Codex on #4354: a source's or the Total's max lowered under what a
    dossier holds makes its pairs wrong, refilled or flagged."""
    a = stages.Source("panel", "a", 1, 1)
    offers = (("y@x.co", "x@x.co"),)
    held = [("y@x.co", 0), ("x@x.co", 0)]
    assert pairs._why_wrong((a,), stages.Total(1, 1), offers, "", held) == "Over a source's maximum"  # pyright: ignore[reportPrivateUsage]  -- the rule itself
    wide = stages.Source("panel", "a", 0, 2)
    assert (
        pairs._why_wrong((wide,), stages.Total(1, 1), offers, "", held)
        == "Over the Total's maximum"
    )  # pyright: ignore[reportPrivateUsage]  -- the rule itself


def test_a_panel_named_on_two_rows_is_two_sources() -> None:
    """Codex on #4354: each row keeps its own min and max, so the fill's
    allocation over two rows of one panel stands."""
    a = stages.Source("panel", "a", 1, 1)
    again = stages.Source("panel", "a", 1, 1)
    total = stages.Total(2, 2)
    offers = (("x@x.co", "y@x.co"), ("x@x.co", "y@x.co"))
    got = stages.fill((a, again), total, offers)
    assert len(got.evaluators) == 2
    assert pairs._why_wrong((a, again), total, offers, "", list(got.evaluators)) == ""  # pyright: ignore[reportPrivateUsage]  -- the rule itself
