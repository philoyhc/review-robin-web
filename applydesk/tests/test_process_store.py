"""Process in the database (segment AD2C rung 4, `applydesk/process_store.py`):
the timeline saved whole and loaded back as the pages read it; keys kept
across saves and never reused; a stale save, a rule naming what the
snapshot drops, a gate's rule reading a gate, reversed dates and a
published stage's removal refused; each save audited."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from applydesk import db, models, process_save, process_store, stages
from applydesk.models import AuditEvent, Exercise, Outcome, OutcomeRelease
from applydesk.models import Gate as GateRow
from applydesk.process_store import Refused
from applydesk.tests import _rr

SAMPLES = tuple(stages._STAGES)
MODEL = "wa9juxbc2t"


@pytest.fixture
def session() -> Iterator[Session]:
    s = db.new_session()
    yield s
    s.close()


def _built(public_id: str) -> tuple[stages.Stage, ...]:
    return stages.plan_of(public_id).stages


def _withdraw(public_id: str) -> None:
    """Every release withdrawn: a released outcome's values are fixed
    (segment AD7A)."""
    with db.new_session() as s:
        for row in s.scalars(
            select(OutcomeRelease)
            .join(Outcome, Outcome.id == OutcomeRelease.outcome_id)
            .join(Exercise, Exercise.id == Outcome.exercise_id)
            .where(Exercise.public_id == public_id, OutcomeRelease.withdrawn_at.is_(None))
        ):
            row.withdrawn_at = datetime.now(UTC)
        s.commit()


def _drafts(public_id: str) -> tuple[stages.Stage, ...]:
    """The sample's timeline with every stage a draft, no gate's session
    opened and nothing released, for a test of what an edit does: a published
    stage's settings, an opened gate's (FA2) and a released outcome's values
    are fixed."""
    built = _built(public_id)
    _withdraw(public_id)
    for st in built:
        for c in st.columns:
            if isinstance(c, stages.Gate):
                _rr.put(public_id, c.key, "")
    return tuple(replace(st, status="Draft") for st in built)


def _as_read(public_id: str, built: tuple[stages.Stage, ...]) -> list[object]:
    """What the pages read of a timeline: each stage's own settings, and
    each gate and outcome as `fields_of`, `sources_of` and the rules show
    them, keys included."""
    out: list[object] = []
    for st in built:
        out.append((st.name, st.when, st.form, st.status, st.shown, st.candidates))
        for c in st.columns:
            if isinstance(c, stages.Gate):
                n = process_store._normalized(public_id, c)
                out.append(
                    (
                        n.key,
                        n.label,
                        n.mode,
                        n.description,
                        n.confidential,
                        n.when,
                        n.rule,
                        n.fields,
                        tuple(
                            (r.key, r.name, r.derive, r.value, r.at_least, r.source)
                            for r in n.results
                        ),
                        stages.sources_of(public_id, n),
                    )
                )
            else:
                out.append((c.key, c.label, c.values, c.due_at, c.weights, c.rule))
    return out


def _rev(session: Session, public_id: str) -> int:
    """The revision a page opening now would send: a sample's timeline is
    stored by the seed (segment AD2H), so it is past 0 already."""
    return (
        session.scalar(select(Exercise.process_revision).where(Exercise.public_id == public_id))
        or 0
    )


def _save(session: Session, public_id: str, built: tuple[stages.Stage, ...]) -> int:
    revision = session.scalar(
        select(Exercise.process_revision).where(Exercise.public_id == public_id)
    )
    saved = process_store.save(session, public_id, built, revision or 0, None)
    session.commit()
    return saved


@pytest.mark.parametrize("public_id", SAMPLES)
def test_every_sample_timeline_round_trips(session: Session, public_id: str) -> None:
    built = _built(public_id)
    # The seed stores each sample's timeline once (segment AD2H).
    stored = process_store.load(session, public_id)
    assert stored is not None and stored.revision == 1
    assert _as_read(public_id, stored.stages) == _as_read(public_id, built)
    # Stages took keys; a second save keeps them.
    keys = [st.key for st in stored.stages]
    assert all(keys) and len(set(keys)) == len(keys)
    assert _save(session, public_id, stored.stages) == 2
    again = process_store.load(session, public_id)
    assert again is not None and [st.key for st in again.stages] == keys


def test_a_stale_save_is_refused(session: Session) -> None:
    built = _built(MODEL)
    _save(session, MODEL, built)
    with pytest.raises(Refused) as stale:
        process_store.save(session, MODEL, built, 0, None)  # opened before any save
    assert stale.value.key == "stale"


def test_a_removed_gate_is_retired_and_its_key_never_reused(session: Session) -> None:
    built = _drafts(MODEL)
    _save(session, MODEL, built)
    stored = process_store.load(session, MODEL)
    assert stored is not None
    first = next(c for st in stored.stages for c in st.columns if isinstance(c, stages.Gate))
    session.commit()
    # Drop the first gate and every rule or weight naming it.
    trimmed = _without(stored.stages, first.key)
    _save(session, MODEL, trimmed)
    row = session.scalar(
        select(GateRow)
        .join(Exercise, Exercise.id == GateRow.exercise_id)
        .where(Exercise.public_id == MODEL, GateRow.key == first.key)
    )  # each seeded sample has a gate of this key
    assert row is not None and row.retired_at is not None
    assert first.key in process_store.taken_keys(session, MODEL)
    reloaded = process_store.load(session, MODEL)
    assert reloaded is not None
    assert first.key not in {c.key for st in reloaded.stages for c in st.columns}
    # Bringing it back under its old key is refused: a link to it must not
    # reach something new.
    with pytest.raises(Refused) as reused:
        process_store.save(session, MODEL, stored.stages, _rev(session, MODEL), None)
    assert reused.value.key == "keys"


def _without(built: tuple[stages.Stage, ...], gate_key: str) -> tuple[stages.Stage, ...]:
    def clean(c: stages.Gate | stages.Outcome) -> stages.Gate | stages.Outcome:
        if isinstance(c, stages.Outcome):
            weights = tuple(w for w in c.weights if stages.split_key(w[0])[0] != gate_key)
            rule = c.rule
            if rule and any(
                stages.split_key(key)[0] == gate_key
                for when, _ in rule.branches
                for _k, key, _o, _v in when
            ):
                rule = None
            return replace(c, weights=weights, rule=rule)
        return c

    return tuple(
        replace(st, columns=tuple(clean(c) for c in st.columns if c.key != gate_key))
        for st in built
    )


def test_a_rule_naming_a_dropped_gate_is_refused(session: Session) -> None:
    built = _built(MODEL)
    outcome = next(
        c
        for st in built
        for c in st.columns
        if isinstance(c, stages.Outcome)
        and c.rule
        and any(k in ("res", "top") for when, _ in c.rule.branches for k, *_ in when)
    )
    read = next(
        stages.split_key(key)[0]
        for when, _ in (outcome.rule.branches if outcome.rule else ())
        for k, key, _o, _v in when
        if k in ("res", "top")
    )
    dropped = tuple(
        replace(st, columns=tuple(c for c in st.columns if c.key != read)) for st in built
    )
    with pytest.raises(Refused) as gone:
        process_store.save(session, MODEL, dropped, _rev(session, MODEL), None)
    assert gone.value.key == "rule_target"
    assert "no longer" in str(gone.value)


def test_a_gates_rule_reading_a_gate_is_refused(session: Session) -> None:
    built = _built(MODEL)
    gates = [c for st in built for c in st.columns if isinstance(c, stages.Gate)]
    reading = replace(
        gates[1], rule=stages.Rule((("res", f"{gates[0].key}.r1", "ge", "3"),), "Entered", "")
    )
    changed = tuple(
        replace(st, columns=tuple(reading if c.key == reading.key else c for c in st.columns))
        for st in built
    )
    with pytest.raises(Refused) as scope:
        process_store.save(session, MODEL, changed, _rev(session, MODEL), None)
    assert scope.value.key == "rule_scope"


def test_reversed_dates_are_refused(session: Session) -> None:
    built = _built(MODEL)
    backwards = stages.StageDates(datetime(2026, 9, 30), datetime(2026, 9, 1))
    changed = (replace(built[0], when=backwards), *built[1:])
    with pytest.raises(Refused) as dates:
        process_store.save(session, MODEL, changed, _rev(session, MODEL), None)
    assert dates.value.key == "dates"


def test_a_published_stage_is_not_removed_by_a_save(session: Session) -> None:
    built = _built(MODEL)
    published = tuple(replace(st, status="Published") for st in built)
    _save(session, MODEL, published)
    stored = process_store.load(session, MODEL)
    assert stored is not None
    last = stored.stages[-1]
    keep = tuple(
        st for st in stored.stages if st.key != last.key
    )  # the outcome's stage may be read by none: drop the last
    with pytest.raises(Refused) as published_gone:
        process_store.save(session, MODEL, _drop_reads(keep, last), _rev(session, MODEL), None)
    assert published_gone.value.key == "published"


def _drop_reads(built: tuple[stages.Stage, ...], gone: stages.Stage) -> tuple[stages.Stage, ...]:
    keys = {c.key for c in gone.columns}
    out = built
    for key in keys:
        out = _without(out, key)
    return out


def test_each_save_is_audited_with_its_counts(session: Session) -> None:
    _save(session, MODEL, _built(MODEL))
    event = session.scalars(
        select(AuditEvent)
        .where(AuditEvent.event_type == "exercise.process_saved")
        .order_by(AuditEvent.id.desc())
    ).first()
    assert event is not None
    counts = event.detail["counts"]
    built = _built(MODEL)
    assert counts["stages"] == len(built)
    assert counts["gates"] == sum(isinstance(c, stages.Gate) for st in built for c in st.columns)
    assert event.detail["context"]["revision"] == _rev(session, MODEL)


def test_outcome_values_keep_their_keys_by_label(session: Session) -> None:
    built = _built(MODEL)
    _save(session, MODEL, built)
    from applydesk.models import OutcomeValue

    before = {v.label: v.key for v in session.scalars(select(OutcomeValue))}
    stored = process_store.load(session, MODEL)
    assert stored is not None
    _save(session, MODEL, stored.stages)
    after = {
        v.label: v.key
        for v in session.scalars(select(OutcomeValue).where(OutcomeValue.retired_at.is_(None)))
    }
    assert after == before
    assert (
        session.scalar(select(func.count()).select_from(OutcomeValue))
        == len(before)  # nothing new minted for the same labels
    )


def test_a_stale_save_is_refused_though_the_session_holds_the_exercise(
    session: Session,
) -> None:
    """Codex on #4154: a session that loaded the exercise before another
    saved reads the committed revision under the lock, not its own copy."""
    built = _built(MODEL)
    now = _save(session, MODEL, built)  # the exercise now in this session
    held = session.scalar(select(Exercise).where(Exercise.public_id == MODEL))
    assert held is not None and held.process_revision == now  # kept, as a caller would
    stored = process_store.load(session, MODEL)
    assert stored is not None
    # Its copy of the exercise kept past the commit (SQLite allows one
    # writer, so this session's read ends first): still at revision 1.
    session.expire_on_commit = False
    session.commit()
    other = db.new_session()
    try:
        process_store.save(other, MODEL, stored.stages, now, None)
        other.commit()  # one past it
    finally:
        other.close()
    with pytest.raises(Refused) as stale:
        process_store.save(session, MODEL, stored.stages, now, None)
    assert stale.value.key == "stale" and held.process_revision == now + 1


def test_a_weight_on_a_gate_dropped_is_refused_without_a_rule(session: Session) -> None:
    """Codex on #4154: an outcome decided by hand still has its weights
    checked; one naming a dropped gate is refused, not saved dangling."""
    built = _built(MODEL)
    weighed = next(
        c for st in built for c in st.columns if isinstance(c, stages.Outcome) and c.weights
    )
    gone = stages.split_key(weighed.weights[0][0])[0]
    changed = tuple(
        replace(
            st,
            columns=tuple(
                replace(c, rule=None) if c.key == weighed.key else c
                for c in st.columns
                if c.key != gone
            ),
        )
        for st in built
    )
    changed = tuple(
        replace(
            st,
            columns=tuple(
                replace(c, rule=None)
                if isinstance(c, stages.Outcome) and c.key != weighed.key and c.rule
                else c
                for c in st.columns
            ),
        )
        for st in changed
    )
    with pytest.raises(Refused) as dangling:
        process_store.save(session, MODEL, changed, _rev(session, MODEL), None)
    assert dangling.value.key == "rule_target" and "weighs" in str(dangling.value)


def test_a_single_outcome_value_advances(session: Session) -> None:
    """Codex on #4154: as ``stages.going_on`` reads it, a lone value takes
    an application on; with several, every one but the last does."""
    from applydesk.models import OutcomeValue

    built = _drafts(MODEL)
    first = next(c for st in built for c in st.columns if isinstance(c, stages.Outcome))
    lone = tuple(
        replace(
            st,
            columns=tuple(
                replace(c, values=("Go",), rule=None) if c.key == first.key else c
                for c in st.columns
            ),
        )
        for st in built
    )
    _save(session, MODEL, lone)
    rows = {v.label: v.advances for v in session.scalars(select(OutcomeValue))}
    assert rows["Go"] is True
    others = [
        c for st in built for c in st.columns if isinstance(c, stages.Outcome) and c is not first
    ]
    for o in others:
        assert [rows[v] for v in o.values] == [True] * (len(o.values) - 1) + [False]


def test_an_outcome_with_a_value_twice_is_refused(session: Session) -> None:
    """Codex on #4154: values are keyed by label, so a repeated one is
    refused, not left to fail the transaction on a duplicate key."""
    built = _built(MODEL)
    first = next(c for st in built for c in st.columns if isinstance(c, stages.Outcome))
    twice = tuple(
        replace(
            st,
            columns=tuple(
                replace(c, values=("Yes", "Yes"), rule=None) if c.key == first.key else c
                for c in st.columns
            ),
        )
        for st in built
    )
    with pytest.raises(Refused) as refused:
        process_store.save(session, MODEL, twice, _rev(session, MODEL), None)
    assert refused.value.key == "values" and "Yes" in str(refused.value)


def test_a_field_or_result_removed_then_added_again_saves(session: Session) -> None:
    """The cold read on rungs 2-5: the page mints a gate's lowest free field
    key and the next result key, so a removed one comes back; its row is
    revived, not refused (which left Process unsaveable)."""
    built = _drafts(MODEL)
    _save(session, MODEL, built)
    stored = process_store.load(session, MODEL)
    assert stored is not None
    gate = next(
        c
        for st in stored.stages
        for c in st.columns
        if isinstance(c, stages.Gate) and len(c.fields) > 1 and len(c.results) > 1
    )
    last_field, last_result = gate.fields[-1], gate.results[-1]
    fewer = replace(
        gate,
        fields=gate.fields[:-1],
        results=tuple(
            replace(r, source="", derive="") if r.source == last_field.key else r
            for r in gate.results[:-1]
        ),
    )

    def with_gate(g: stages.Gate) -> tuple[stages.Stage, ...]:
        return tuple(
            replace(st, columns=tuple(g if c.key == g.key else c for c in st.columns))
            for st in stored.stages
        )

    trimmed = _without_reads(with_gate(fewer), f"{gate.key}.{last_result.key}")
    _save(session, MODEL, trimmed)
    # Added again under the same keys, as the page mints them.
    again = process_store.load(session, MODEL)
    assert again is not None
    back = tuple(
        replace(st, columns=tuple(gate if c.key == gate.key else c for c in st.columns))
        for st in again.stages
    )
    _save(session, MODEL, back)
    reloaded = process_store.load(session, MODEL)
    assert reloaded is not None
    got = next(c for st in reloaded.stages for c in st.columns if c.key == gate.key)
    assert isinstance(got, stages.Gate)
    assert [f.key for f in got.fields] == [f.key for f in gate.fields]
    assert [r.key for r in got.results] == [r.key for r in gate.results]


def _without_reads(built: tuple[stages.Stage, ...], result: str) -> tuple[stages.Stage, ...]:
    """Every rule and weight reading ``result`` ("g1.r2") dropped."""

    def clean(c: stages.Gate | stages.Outcome) -> stages.Gate | stages.Outcome:
        if not isinstance(c, stages.Outcome):
            return c
        rule = c.rule
        if rule and any(key == result for when, _ in rule.branches for _k, key, _o, _v in when):
            rule = None
        return replace(c, rule=rule, weights=tuple(w for w in c.weights if w[0] != result))

    return tuple(replace(st, columns=tuple(clean(c) for c in st.columns)) for st in built)


def test_a_stored_time_reads_back_as_utc_wall_clock() -> None:
    """The cold read on rungs 2-5: a timestamptz comes back in the database
    session's zone; the pages' wall clock is the UTC one stored."""
    from datetime import timedelta, timezone

    stored = datetime(2027, 1, 4, 9, 0)
    elsewhere = process_store._stored(stored).astimezone(timezone(timedelta(hours=8)))  # pyright: ignore[reportOptionalMemberAccess]
    assert process_store._naive(elsewhere) == stored


def test_a_weight_in_a_superscript_digit_is_refused() -> None:
    """AD-129: ``"²".isdigit()`` holds and ``int`` refuses it."""
    with pytest.raises(process_save.Refused):
        process_save._outcome(
            {"key": "o1", "label": "Shortlist", "values": ["Yes"], "weights": {"g1": "²"}}, 1
        )


def _with_values(
    built: tuple[stages.Stage, ...], key: str, values: tuple[str, ...], value_keys: tuple[str, ...]
) -> tuple[stages.Stage, ...]:
    return tuple(
        replace(
            st,
            columns=tuple(
                replace(c, values=values, value_keys=value_keys, rule=None) if c.key == key else c
                for c in st.columns
            ),
        )
        for st in built
    )


def test_a_renamed_value_keeps_its_key(session: Session) -> None:
    """The values editor (AD-57): a value renamed on Process carries its key,
    so the stored row is relabelled rather than retired and minted anew."""
    from applydesk.models import OutcomeValue

    _save(session, MODEL, _drafts(MODEL))
    stored = process_store.load(session, MODEL)
    assert stored is not None
    first = next(c for st in stored.stages for c in st.columns if isinstance(c, stages.Outcome))
    assert len(first.value_keys) == len(first.values) and all(first.value_keys)
    renamed = ("Renamed", *first.values[1:])
    _save(session, MODEL, _with_values(stored.stages, first.key, renamed, first.value_keys))
    again = process_store.load(session, MODEL)
    assert again is not None
    now = next(c for st in again.stages for c in st.columns if c.key == first.key)
    assert isinstance(now, stages.Outcome)
    assert now.values == renamed and now.value_keys == first.value_keys
    assert (
        session.scalar(
            select(func.count())
            .select_from(OutcomeValue)
            .where(OutcomeValue.label == first.values[0])
        )
        == 0
    )


def test_a_new_value_named_as_a_renamed_one_takes_a_new_key(session: Session) -> None:
    """A value renamed away and a new value under its old label, the new one
    listed first: the carried key stays with the renamed value."""
    _save(session, MODEL, _drafts(MODEL))
    stored = process_store.load(session, MODEL)
    assert stored is not None
    first = next(c for st in stored.stages for c in st.columns if isinstance(c, stages.Outcome))
    old, k = first.values[0], first.value_keys[0]
    values = (old, "Renamed", *first.values[1:])
    value_keys = ("", k, *first.value_keys[1:])
    _save(session, MODEL, _with_values(stored.stages, first.key, values, value_keys))
    again = process_store.load(session, MODEL)
    assert again is not None
    now = next(c for st in again.stages for c in st.columns if c.key == first.key)
    assert isinstance(now, stages.Outcome)
    got = dict(zip(now.values, now.value_keys, strict=True))
    assert got["Renamed"] == k and got[old] not in first.value_keys


def test_value_keys_are_read_from_the_snapshot() -> None:
    """`process_save` reads each value's key beside it; a blank value drops
    with its key, and a malformed key is refused."""
    from applydesk.process_save import Refused as SaveRefused

    raw = {
        "key": "o1",
        "label": "Decide",
        "values": ["Yes", "", "No"],
        "value_keys": ["v1", "v9", ""],
    }
    got = process_save._outcome(raw, 1)
    assert got.values == ("Yes", "No") and got.value_keys == ("v1", "")
    with pytest.raises(SaveRefused):
        process_save._outcome({**raw, "value_keys": ["v1"]}, 1)
    with pytest.raises(SaveRefused):
        process_save._outcome({**raw, "value_keys": ["bad key", "", ""]}, 1)


def _gate_post(
    field: dict[str, object] | None = None,
    result: dict[str, object] | None = None,
    **over: object,
) -> dict[str, object]:
    """A gate as Process posts it: one Integer field, one result reading it."""
    base_field: dict[str, object] = {
        "key": "f1",
        "label": "Rating",
        "type": "integer",
        "min": "1",
        "max": "5",
        "step": "",
        "options": "",
        "required": False,
        "help": "",
    }
    base_result: dict[str, object] = {
        "key": "r1",
        "name": "Mean",
        "source": "f1",
        "derive": "mean",
        "value": "",
        "at_least": 1,
        "ignore_zero": False,
    }
    gate: dict[str, object] = {
        "key": "g9",
        "label": "Read",
        "mode": "automatic",
        "fields": [{**base_field, **(field or {})}],
        "results": [{**base_result, **(result or {})}],
        "sources": [],
        "total": {"min": 0, "max": 0},
        "confidential": False,
        "description": "",
        "rule": None,
        "from": "",
        "to": "",
    }
    gate.update(over)
    return gate


_WIDE = "x" * 201


@pytest.mark.parametrize(
    ("post", "said"),
    [
        (_gate_post(label=_WIDE), "Gate 1's name is too long."),
        (_gate_post(field={"label": _WIDE}), "Gate 1's field label is too long."),
        (_gate_post(field={"min": "1" * 33}), "Gate 1's field Min is too long."),
        (_gate_post(field={"max": "9" * 33}), "Gate 1's field Max is too long."),
        (_gate_post(field={"step": "1" * 33}), "Gate 1's field Step is too long."),
        (_gate_post(result={"name": _WIDE}), "Gate 1's result name is too long."),
        (_gate_post(result={"value": _WIDE}), "Gate 1's result value is too long."),
        (
            _gate_post(field={"type": "list", "min": "", "max": "", "options": f"Yes, {_WIDE}"}),
            "Gate 1's field's option is too long.",
        ),
        (
            _gate_post(sources=[{"kind": "panel", "ref": _WIDE, "min": 1, "max": 1}]),
            "Gate 1's source is too long.",
        ),
    ],
)
def test_gate_text_wider_than_its_column_is_refused(post: dict[str, object], said: str) -> None:
    """Codex on cordware#230: text the parser took but its column could
    not hold (``String(200)``, a field's bounds ``String(32)``) failed the
    write on Postgres, a 500 for the whole Process save; SQLite does not
    enforce the width. Each is refused at its column's width, by name."""
    with pytest.raises(process_save.Refused) as refused:
        process_save._gate(post, 1, frozenset(), {})
    assert str(refused.value) == said


def test_gate_text_at_its_column_width_is_kept() -> None:
    post = _gate_post(
        label="x" * 200,
        field={"label": "x" * 200, "min": "1", "max": "9" * 32},
        result={"name": "x" * 200},
    )
    gate = process_save._gate(post, 1, frozenset(), {})
    assert len(gate.label) == 200 and len(gate.fields[0].field.max) == 32


@pytest.mark.parametrize(
    ("post", "said"),
    [
        ({"key": "o1", "label": _WIDE, "values": ["Yes"]}, "Outcome 1's name is too long."),
        ({"key": "o1", "label": "Shortlist", "values": [_WIDE]}, "Outcome 1's values is too long."),
    ],
)
def test_outcome_text_wider_than_its_column_is_refused(post: dict[str, object], said: str) -> None:
    with pytest.raises(process_save.Refused) as refused:
        process_save._outcome(post, 1)
    assert str(refused.value) == said


def test_an_outcome_s_date_is_its_stage_s_and_create_dossiers_is_undated(
    session: Session,
) -> None:
    """Segment AD2Z: an outcome's one date is stored as its stage's end,
    with no start, and read back as a milestone; Create dossiers is stored
    undated and never shown to participants, whatever the page sent."""
    from applydesk import locks, sample_data
    from applydesk.models import Stage as StageRow

    built = _built(MODEL)
    people = stages.Stage(
        1,
        "People",
        stages.span(stages.day(2026, 8, 1), stages.day(2026, 8, 2)),
        status="Draft",
        candidates=True,
    )
    _save(session, MODEL, (people, *(replace(st, status="Draft") for st in built)))
    session.commit()
    rows = {
        r.name: r for r in session.scalars(select(StageRow).where(StageRow.retired_at.is_(None)))
    }
    short, held = rows["Shortlisting"], rows["People"]
    assert short.kind == "outcome" and short.starts_at is None and short.ends_at is not None
    assert (held.kind, held.starts_at, held.ends_at, held.shown) == (
        "candidates",
        None,
        None,
        False,
    )
    assert rows["Applications"].kind == "form" and rows["Review"].kind == "gates"
    stored = process_store.load(session, MODEL)
    assert stored is not None
    by_name = {st.name: st for st in stored.stages}
    o1 = by_name["Shortlisting"].columns[0]
    assert isinstance(o1, stages.Outcome) and o1.due_at is not None
    assert by_name["Shortlisting"].when == stages.on(o1.due_at)
    assert by_name["People"].when is None
    e = sample_data.exercise(MODEL)
    assert e is not None
    assert not any("People has no" in p for p in locks.publish_problems(e, by_name["People"]))
    blank = replace(by_name["Shortlisting"], when=None, columns=(replace(o1, due_at=None),))
    assert "Shortlisting has no date." in locks.publish_problems(e, blank)


@pytest.mark.parametrize("state", models.RR_STATES)
def test_an_opened_gate_keeps_its_confidential_setting(session: Session, state: str) -> None:
    """AP9: a save changed it whatever its session's state, so evaluators
    could be shown the names it was sent without."""
    public_id = "c4xh2ndv6s"
    built = _built(public_id)
    gate = next(c for st in built for c in st.columns if isinstance(c, stages.Gate))
    _rr.put(public_id, gate.key, state)
    flipped = tuple(
        replace(
            st,
            columns=tuple(
                replace(c, confidential=not c.confidential)
                if isinstance(c, stages.Gate) and c.key == gate.key
                else c
                for c in st.columns
            ),
        )
        for st in built
    )
    if state in ("set_up", "sent"):
        _save(session, public_id, flipped)
        return
    with pytest.raises(process_store.Refused) as refused:
        _save(session, public_id, flipped)
    assert refused.value.key == "opened"
    session.rollback()
    _save(session, public_id, built)  # unchanged, the save stands


def test_an_opened_gate_is_not_dropped_with_its_stage(session: Session) -> None:
    """Cold read of #4525: its draft stage's *Delete* took it, and blind
    review came free with it."""
    public_id = "c4xh2ndv6s"
    built = _built(public_id)
    keys = [c.key for st in built for c in st.columns if isinstance(c, stages.Gate)]
    _rr.put(public_id, keys[-1], "opened")
    with pytest.raises(process_store.Refused) as refused:
        _save(session, public_id, _without(built, keys[-1]))
    assert refused.value.key == "opened"


def test_a_release_s_day_is_the_exercise_s_own(session: Session) -> None:
    row = session.scalars(select(Exercise).where(Exercise.public_id == MODEL)).one()
    release = session.scalars(
        select(models.OutcomeRelease)
        .join(models.Outcome, models.Outcome.id == models.OutcomeRelease.outcome_id)
        .where(models.Outcome.exercise_id == row.id)
    ).first()
    assert release is not None
    for other in session.scalars(
        select(models.OutcomeRelease).where(models.OutcomeRelease.outcome_id == release.outcome_id)
    ):
        other.released_at = datetime(2026, 9, 4, 23, 30, tzinfo=UTC)
    session.commit()
    said = [
        c.released
        for st in stages.plan_of(MODEL).stages
        for c in st.columns
        if isinstance(c, stages.Outcome) and c.released
    ]
    assert any(s.startswith("5 Sep · to ") for s in said)


def _gate_with(built: tuple[stages.Stage, ...]) -> stages.Gate:
    return next(
        c
        for st in built
        if st.status == "Published"
        for c in st.columns
        if isinstance(c, stages.Gate) and c.fields and c.results
    )


def _put(built: tuple[stages.Stage, ...], c: stages.Gate | stages.Outcome) -> Any:
    return tuple(
        replace(st, columns=tuple(c if x.key == c.key else x for x in st.columns)) for st in built
    )


def _published(session: Session) -> tuple[stages.Stage, ...]:
    """The model's timeline as stored, no gate opened, each stage holding a
    gate or an outcome published."""
    for st in _built(MODEL):
        for c in st.columns:
            if isinstance(c, stages.Gate):
                _rr.put(MODEL, c.key, "")
    for row in session.scalars(
        select(models.Stage).join(Exercise).where(Exercise.public_id == MODEL)
    ):
        row.status = "published"
    session.commit()
    stored = process_store.load(session, MODEL)
    assert stored is not None
    return stored.stages


GATE_EDITS: dict[str, Any] = {
    "type": lambda g: replace(g, via="RRW" if g.via == "RRW-custom" else "RRW-custom"),
    "own start": lambda g: replace(
        g, when=stages.StageDates(datetime(2026, 1, 1, 9), datetime(2030, 1, 1, 9))
    ),
    "label": lambda g: replace(g, label="Another name"),
    "description": lambda g: replace(g, description="Something else"),
    "confidential": lambda g: replace(g, confidential=not g.confidential),
    "mode": lambda g: replace(g, mode="all" if g.mode != "all" else "some"),
    "field label": lambda g: replace(
        g, fields=(replace(g.fields[0], label="Asked anew"), *g.fields[1:])
    ),
    "field dropped": lambda g: replace(g, fields=g.fields[:-1]),
    "result name": lambda g: replace(
        g, results=(replace(g.results[0], name="Renamed"), *g.results[1:])
    ),
    "at least": lambda g: replace(
        g, results=(replace(g.results[0], at_least=g.results[0].at_least + 1), *g.results[1:])
    ),
    "sources": lambda g: replace(
        g,
        sources=tuple(
            replace(s, max=s.max + 1) for s in stages.sources_of(MODEL, g)[0]
        ),
        total=stages.sources_of(MODEL, g)[1],
    ),
}  # fmt: skip


@pytest.mark.parametrize("edit", GATE_EDITS)
def test_a_published_gate_s_settings_are_refused(session: Session, edit: str) -> None:
    """FA2: the page disables them; a hand-made or stale-script save changed
    them all the same."""
    built = _published(session)
    changed = _put(built, GATE_EDITS[edit](_gate_with(built)))
    with pytest.raises(Refused) as refused:
        _save(session, MODEL, changed)
    assert refused.value.key == "published" and "'s settings" in str(refused.value)
    session.rollback()
    _save(session, MODEL, built)  # unchanged, it saves
    # Its stage reverted in the same save, the edit stands.
    _save(session, MODEL, tuple(replace(st, status="Draft") for st in changed))


OUTCOME_EDITS: dict[str, Any] = {
    "label": lambda o: replace(o, label="Another name"),
    "value renamed": lambda o: replace(o, values=("Renamed", *o.values[1:]), rule=None),
    "values reordered": lambda o: replace(
        o, values=o.values[::-1], value_keys=o.value_keys[::-1]
    ),
    "rule": lambda o: replace(o, rule=None),
    "weights": lambda o: replace(o, weights=(("g1.r1", 0.5),)),
}  # fmt: skip


@pytest.mark.parametrize("edit", OUTCOME_EDITS)
def test_a_published_outcome_s_settings_are_refused(session: Session, edit: str) -> None:
    built = _published(session)
    session.commit()
    _withdraw(MODEL)  # its stage alone holds them
    outcome = next(
        c for st in built for c in st.columns if isinstance(c, stages.Outcome) and c.rule
    )
    with pytest.raises(Refused) as refused:
        _save(session, MODEL, _put(built, OUTCOME_EDITS[edit](outcome)))
    assert refused.value.key == "published" and "'s settings" in str(refused.value)


def test_a_published_stage_keeps_its_gate_and_its_outcome(session: Session) -> None:
    built = _published(session)
    held = [c for st in reversed(built) for c in st.columns]
    gate = next(c.key for c in held if isinstance(c, stages.Gate))
    outcome = next(c.key for c in held if isinstance(c, stages.Outcome))
    for key in (gate, outcome):
        with pytest.raises(Refused) as refused:
            _save(session, MODEL, _without(built, key))
        assert refused.value.key == "published" and "before removing" in str(refused.value)
        session.rollback()


def test_a_published_stage_s_end_may_still_move(session: Session) -> None:
    built = _published(session)
    st = next(s for s in built if s.kind == "gates" and s.when)
    assert st.when is not None
    later = st.when.end.replace(year=st.when.end.year + 1)
    moved = replace(st, when=replace(st.when, end=later))
    due = tuple(
        moved
        if s.key == st.key
        else replace(
            s,
            columns=tuple(
                replace(c, due_at=later) if isinstance(c, stages.Outcome) else c for c in s.columns
            ),
        )
        for s in built
    )
    _save(session, MODEL, due)


def test_an_opened_gate_s_settings_are_refused_in_a_draft_stage(session: Session) -> None:
    """Ruling 29: what its session was opened with stays, whatever its
    stage's status; the page fixes it so."""
    built = _drafts(MODEL)
    _save(session, MODEL, built)
    gate = next(
        c for st in built for c in st.columns if isinstance(c, stages.Gate) and len(c.fields) > 1
    )
    _rr.put(MODEL, gate.key, "opened")
    with pytest.raises(Refused) as refused:
        _save(session, MODEL, _put(built, replace(gate, description="Something else")))
    assert refused.value.key == "opened"
    session.rollback()
    _save(session, MODEL, built)


def _two_gated(built: tuple[stages.Stage, ...]) -> tuple[stages.Stage, stages.Gate, stages.Gate]:
    st = next(s for s in built if len([c for c in s.columns if isinstance(c, stages.Gate)]) == 2)
    first, second = (c for c in st.columns if isinstance(c, stages.Gate))
    return st, first, second


def test_an_opened_gate_is_not_moved_off_a_published_stage(session: Session) -> None:
    """Cold read: its settings unchanged, it left *Review* published
    without it."""
    built = _published(session)
    st, first, second = _two_gated(built)
    session.commit()
    _rr.put(MODEL, first.key, "opened")
    moved: list[stages.Stage] = []
    for s in built:
        if s.key != st.key:
            moved.append(s)
            continue
        moved.append(replace(s, columns=(second,)))
        moved.append(replace(s, key="", name="Apart", status="Draft", columns=(first,)))
    with pytest.raises(Refused) as refused:
        _save(session, MODEL, tuple(moved))
    assert refused.value.key == "published" and "before removing" in str(refused.value)


def test_an_opened_gate_left_alone_takes_its_stage_s_dates(session: Session) -> None:
    """Cold read: in a draft stage the page moves a lone gate's own dates to
    its stage, so removing its neighbor left Process unsaveable; its own
    start, while it has one, still stays."""
    built = _drafts(MODEL)
    st, first, second = _two_gated(built)
    assert st.when is not None
    own = replace(st.when, start=st.when.start.replace(minute=17))
    apart = tuple(
        replace(s, columns=(replace(first, when=own), replace(second, when=st.when)))
        if s.key == st.key and s.name == st.name
        else s
        for s in built
    )
    _save(session, MODEL, apart)
    _rr.put(MODEL, first.key, "opened")
    stored = process_store.load(session, MODEL)
    assert stored is not None
    other = replace(first, when=replace(own, start=own.start.replace(minute=18)))
    with pytest.raises(Refused) as refused:
        _save(session, MODEL, _put(stored.stages, other))
    assert refused.value.key == "opened"
    session.rollback()
    alone = tuple(
        replace(s, when=own, columns=(replace(first, when=None),))
        if first.key in {c.key for c in s.columns}
        else s
        for s in _without(stored.stages, second.key)
    )
    _save(session, MODEL, alone)


def test_a_value_an_opened_gate_s_rule_reads_may_go(session: Session) -> None:
    """Cold read: the refusal blamed the gate, which nobody had touched; the
    rule left naming a missing value is flagged, as any other's is."""
    built = _drafts(MODEL)
    _save(session, MODEL, built)
    stored = process_store.load(session, MODEL)
    assert stored is not None
    gate, _, key, value = next(
        (c, *cond[:2], cond[3])
        for st in stored.stages
        for c in st.columns
        if isinstance(c, stages.Gate) and c.rule
        for when, _ in c.rule.branches
        for cond in when
        if cond[0] == "out"
    )
    session.commit()
    _rr.put(MODEL, gate.key, "opened")
    o = next(c for st in stored.stages for c in st.columns if c.key == key)
    assert isinstance(o, stages.Outcome)
    left = [(v, k) for v, k in zip(o.values, o.value_keys, strict=True) if v != value]
    assert len(left) == len(o.values) - 1
    values, keys = zip(*left, strict=True)
    _save(session, MODEL, _with_values(stored.stages, key, values, keys))
    session.commit()
    again = process_store.load(session, MODEL)
    assert again is not None
    with pytest.raises(Refused) as refused:  # the rule itself stays
        _save(session, MODEL, _put(again.stages, replace(gate, rule=None)))
    assert refused.value.key == "opened"
