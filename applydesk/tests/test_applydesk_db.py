"""Apply Desk's own database (segment AD2A, rung 2): its Alembic history
runs up, down and up again, matches the models and keeps its own version
table; the factory still opens no database; and the localhost seed gives
each sample exercise its row and Owner, once, and only locally."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.exc import IntegrityError

from applydesk import db, sample_data
from applydesk.models import Exercise, ExerciseOperator, Person
from applydesk.seed import SeedRefused, main, seed
from cordware.settings import identity_settings

# These test an empty database, before the seed (segment AD2M).
pytestmark = pytest.mark.usefixtures("unseeded")

ROOT = Path(__file__).resolve().parents[2]
TABLES = {
    "person",
    "exercise",
    "exercise_operator",
    "exercise_tag",
    "audit_event",
    # AD2C: the timeline, its gates and outcomes, and Create dossiers.
    "stage",
    "gate",
    "gate_field",
    "gate_result",
    "gate_source",
    "outcome",
    "outcome_value",
    "outcome_weight",
    "outcome_release",
    "result_change",  # AD7A
    "outcome_text",  # AD7A
    # AD2H: the Dossiers grid's cells.
    "gate_entry",
    "gate_dossier",
    "pair",
    # AD2T: a gate's Review Robin transfers and progress.
    "gate_transfer",
    "gate_progress",
    "gate_result_value",
    "outcome_decision",
    "candidate",
    # AD2J: applications.
    "application",
    # AD3: each application as it was submitted.
    "application_version",
    # AD4E: a photo question's kept picture.
    "application_photo",
    # AD2F: dossiers.
    "dossier",
    # AD3: the changes applicants are told about.
    "exercise_change",
    # AD2I: a Form's invitees.
    "invitee",
    "message",
    "timeline_entry",
    # AD2E: panels, the Panels roster and memberships.
    "panel",
    "roster_entry",
    "panel_member",
    # AD2D: the form's cards.
    "form_card",
    # AD4B: the form as published.
    "form_version",
    # AD4G: a Create dossiers dossier's own fields.
    "dossier_field",
    # AD2L: email ticks and templates.
    "email_send",
    "email_template",
    # AD2V: who sees what of a dossier.
    "visibility",
    "view_item",
    "view_mode",
}


def _config(url: str) -> Config:
    config = Config(str(ROOT / "applydesk" / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    return config


def test_the_history_round_trips_and_matches_the_models(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'a.db'}"
    config = _config(url)
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    command.check(config)  # raises if the models and the history differ
    tables = set(inspect(create_engine(url)).get_table_names())
    assert tables == TABLES | {"applydesk_alembic_version"}


def test_each_submitted_application_takes_its_first_version(tmp_path: Path) -> None:
    """Segment AD3 rung 2: what a submitted or withdrawn application holds
    becomes version 1; a draft, and a sample's with no answers kept, take
    none."""
    url = f"sqlite:///{tmp_path / 'a.db'}"
    config = _config(url)
    command.upgrade(config, "ad4f1applicationdossier")
    engine = create_engine(url)
    at = "2026-12-01 09:00:00.000000"
    with engine.begin() as connection:
        rows: list[tuple[int, str, str | None, str | None]] = [
            (1, "submitted", at, '{"q1": "One"}'),
            (2, "withdrawn", at, '{"q1": "Two"}'),
            (3, "draft", None, '{"q1": "Three"}'),
            (4, "submitted", at, None),
            (5, "submitted", at, "null"),
        ]
        for i, state, submitted, answers in rows:
            connection.exec_driver_sql(
                "INSERT INTO application (id, public_id, exercise_id, person_id, name, title,"
                " state, started_at, submitted_at, withdraw_reason, answers)"
                " VALUES (?, ?, 1, 1, '', '', ?, ?, ?, '', ?)",
                (i, f"app{i}", state, at, submitted, answers),
            )
        connection.exec_driver_sql(
            "INSERT INTO application_photo (application_id, question_key, file_name, kept_as,"
            " content_type, width, height, sha256, content, saved_at)"
            " VALUES (1, 'q2', 'a.jpg', 'photo', 'image/jpeg', 1, 1, 'abc', x'00', ?)",
            (at,),
        )
    command.upgrade(config, "head")
    with engine.connect() as connection:
        kept = connection.exec_driver_sql(
            "SELECT application_id, number, answers, pictures FROM application_version"
            " ORDER BY application_id"
        ).all()
    assert [(a, n, json.loads(b), json.loads(p)) for a, n, b, p in kept] == [
        (1, 1, {"q1": "One"}, {"q2": "abc"}),
        (2, 1, {"q1": "Two"}, {}),
    ]


def test_another_application_s_tables_are_left_alone(tmp_path: Path) -> None:
    """CI's Postgres holds RRW's and Utilities' tables beside Apply Desk's:
    the history's check compares Apply Desk's own tables only, and never
    drops another's."""
    url = f"sqlite:///{tmp_path / 'shared.db'}"
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE sessions (id INTEGER PRIMARY KEY)")
    config = _config(url)
    command.upgrade(config, "head")
    command.check(config)
    command.downgrade(config, "base")
    assert "sessions" in inspect(create_engine(url)).get_table_names()


def test_a_percent_encoded_url_reaches_alembic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ConfigParser reads `%` as interpolation, so the URL from the setting
    is doubled on its way into Alembic's config (as Utilities')."""
    path = tmp_path / "p%40d.db"
    monkeypatch.setenv("APPLYDESK_DATABASE_URL", f"sqlite:///{path}")
    command.upgrade(Config(str(ROOT / "applydesk" / "alembic.ini")), "head")
    assert (tmp_path / "p@d.db").exists()


def test_the_url_comes_from_its_own_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APPLYDESK_DATABASE_URL", "sqlite:///./elsewhere.db")
    assert db.ApplyDeskSettings().database_url == "sqlite:///./elsewhere.db"
    monkeypatch.delenv("APPLYDESK_DATABASE_URL")
    monkeypatch.chdir(ROOT / "applydesk")  # no .env here
    assert db.ApplyDeskSettings().database_url == "sqlite:///./applydesk.db"


def test_the_factory_opens_no_database() -> None:
    from fastapi.testclient import TestClient

    from applydesk.tests._host import host_with

    db.engine.cache_clear()
    client = TestClient(host_with(("applydesk",))[0])
    assert client.get("/applydesk/health").status_code == 200
    assert db.engine.cache_info().currsize == 0


@pytest.mark.usefixtures("applydesk_db")
def test_the_seed_gives_each_sample_exercise_its_owner_once() -> None:
    session = db.new_session()
    first = seed(session)
    second = seed(session)
    samples = sample_data.exercises()
    assert (first.exercises_added, first.grants_added) == (len(samples), len(samples))
    assert (second.exercises_added, second.grants_added) == (0, 0)
    owner = session.get(Person, first.owner_id)
    assert owner is not None and owner.may_operate
    # Bound as Cordware's fake identity is.
    assert (owner.tenant_id, owner.object_id) == (
        identity_settings.fake_auth_tenant_id,
        identity_settings.fake_auth_principal_id,
    )
    ids = set(session.scalars(select(Exercise.public_id)))
    assert ids == {s.public_id for s in samples}
    owners = session.scalar(
        select(func.count()).where(
            ExerciseOperator.person_id == owner.id, ExerciseOperator.is_owner.is_(True)
        )
    )
    assert owners == len(samples)
    session.close()


@pytest.mark.usefixtures("applydesk_db")
def test_the_seed_may_name_a_pending_owner(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--samples", "--owner", "Someone@Example.EDU"]) == 0
    assert "seeded the samples: " in capsys.readouterr().out
    session = db.new_session()
    owner = session.scalars(select(Person).where(Person.may_operate)).one()
    assert owner.object_id is None and owner.email_key == "someone@example.edu"
    assert owner.may_operate
    session.close()


@pytest.mark.usefixtures("applydesk_db")
def test_the_seed_is_refused_outside_local(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(identity_settings, "app_env", "production")
    session = db.new_session()
    with pytest.raises(SeedRefused):
        seed(session)
    session.close()
    assert main([]) == 2
    assert "refused" in capsys.readouterr().err
    session = db.new_session()
    assert session.scalar(select(func.count()).select_from(Exercise)) == 0
    session.close()


def test_the_seed_is_audited_and_binds_as_a_sign_in_would() -> None:
    """Cold read: the seed goes through `people` and `operators`, so its
    rows are audited and a pending Owner named by `--owner` is bound by the
    fake identity's later run, not duplicated."""
    from applydesk.models import AuditEvent

    session = db.new_session()
    seed(session, owner_email="Admin@Example.edu ")
    seed(session)  # the fake identity (admin@example.edu) signs in: bound, not a second person
    people = list(session.scalars(select(Person).where(Person.may_operate)))
    assert len(people) == 1 and people[0].bound
    # The rest are the samples' applicants (segment AD2J), pending by address.
    assert all(
        p.object_id is None for p in session.scalars(select(Person).where(~Person.may_operate))
    )
    kinds = [e.event_type for e in session.scalars(select(AuditEvent).order_by(AuditEvent.id))]
    session.close()
    assert kinds[:2] == ["person.created", "person.admitted"]
    assert kinds.count("exercise.created") == len(sample_data.exercises())
    assert "person.bound" in kinds


def test_the_first_sign_in_backfill_takes_only_a_person_s_own_binding(tmp_path: Path) -> None:
    """AD2W's migration (Codex on #4121): an administrator's pick of someone
    else names the administrator as actor, so it is not their sign-in; a
    sign-in binding names the person as both actor and subject."""
    url = f"sqlite:///{tmp_path / 'b.db'}"
    config = _config(url)
    command.upgrade(config, "ad2a3onepending")
    engine = create_engine(url)
    with engine.begin() as c:
        c.exec_driver_sql(
            "INSERT INTO person (id, email, email_key, may_operate, created_at)"
            " VALUES (1, 'a@x', 'a@x', 0, '2026-11-01'), (2, 'b@x', 'b@x', 0, '2026-11-01')"
        )
        c.exec_driver_sql(
            "INSERT INTO audit_event (at, event_type, actor_id, detail) VALUES"
            " ('2026-11-02 09:00:00', 'person.created', 1, '{\"refs\": {\"person_id\": 2}}'),"
            " ('2026-11-03 09:00:00', 'person.bound', 1, '{\"refs\": {\"person_id\": 1}}'),"
            " ('2026-11-04 09:00:00', 'person.bound', 2, '{\"refs\": {\"person_id\": 2}}')"
        )
    command.upgrade(config, "head")
    with engine.connect() as c:
        got = dict(c.exec_driver_sql("SELECT id, first_signed_in_at FROM person").all())
    assert str(got[1]).startswith("2026-11-03") and str(got[2]).startswith("2026-11-04")


def test_releases_made_again_run_up_and_down(tmp_path: Path) -> None:
    """Segment AD7A: one live row a pair with the withdrawn ones kept. Going
    down keeps one, the live row first, and drops one still to open, which
    the older code would read as released."""
    url = f"sqlite:///{tmp_path / 'a.db'}"
    config = _config(url)
    command.upgrade(config, "ad3e1changesince")
    engine = create_engine(url)
    made = "INSERT INTO outcome_release (id, outcome_id, audience, released_at, withdrawn_at"
    with engine.begin() as c:
        c.exec_driver_sql(
            made + ") VALUES (1, 1, 'applicants', '2026-11-01 09:00:00', '2026-11-02 09:00:00'),"
            " (2, 2, 'applicants', '2026-11-01 09:00:00', NULL)"
        )
    command.upgrade(config, "ad7a1timedrelease")
    with engine.begin() as c:
        c.exec_driver_sql(
            made + ", opens_at) VALUES"
            " (3, 1, 'applicants', '2026-11-03 09:00:00', NULL, NULL),"
            " (4, 1, 'applicants', '2026-11-02 12:00:00', '2026-11-02 13:00:00', NULL),"
            " (5, 3, 'applicants', '2026-11-03 09:00:00', NULL, '2999-01-01 09:00:00'),"
            " (7, 4, 'applicants', '2026-11-03 09:00:00', NULL, '2026-11-05 09:00:00')"
        )
    with pytest.raises(IntegrityError), engine.begin() as c:
        c.exec_driver_sql(made + ") VALUES (6, 1, 'applicants', '2026-11-04 09:00:00', NULL)")
    command.downgrade(config, "ad3e1changesince")
    with engine.connect() as c:
        kept = c.exec_driver_sql("SELECT id, released_at FROM outcome_release ORDER BY id").all()
    # One that opened at its time reads as released then.
    assert [(n, str(at)[:10]) for n, at in kept] == [
        (2, "2026-11-01"),
        (3, "2026-11-03"),
        (7, "2026-11-05"),
    ]
    command.upgrade(config, "head")


def test_an_outcome_keeps_whom_its_release_reached(tmp_path: Path) -> None:
    """AD7A's R8: each outcome reaches whom Process emails for it, or
    applicants where it emails nobody, as its release did until now."""
    url = f"sqlite:///{tmp_path / 'r.db'}"
    config = _config(url)
    command.upgrade(config, "ad7a3outcometexts")
    engine = create_engine(url)
    with engine.begin() as c:
        c.exec_driver_sql(
            "INSERT INTO exercise (id, public_id, name, sends_saved, created_at) VALUES"
            " (1, 'saved', 'A', 1, '2026-11-01'), (2, 'wa9juxbc2t', 'B', 0, '2026-11-01')"
        )
        for exercise, first in ((1, 1), (2, 11)):
            c.exec_driver_sql(
                "INSERT INTO stage (id, exercise_id, key, position, status, shown) VALUES"
                f" ({exercise}, {exercise}, 's1', 1, 'draft', 1)"
            )
            for n in range(1, 6):
                c.exec_driver_sql(
                    "INSERT INTO outcome (id, exercise_id, stage_id, key, label) VALUES"
                    f" ({first + n - 1}, {exercise}, {exercise}, 'o{n}', 'O{n}')"
                )
        for item, to, gone in (
            ("o1", "Applicants", None),
            ("o2", "Applicants", None),
            ("o2", "Evaluators", None),
            ("o3", "Evaluators", None),
            ("o4", "Evaluators", "2026-12-01 09:00:00"),
        ):
            c.exec_driver_sql(
                "INSERT INTO email_send (exercise_id, item, audience, retired_at)"
                " VALUES (1, ?, ?, ?)",
                (item, to, gone),
            )
    command.upgrade(config, "head")
    with engine.connect() as c:
        got = {
            row[0]: (bool(row[1]), bool(row[2]))
            for row in c.exec_driver_sql(
                "SELECT id, reaches_applicants, reaches_evaluators FROM outcome"
            )
        }
    assert [got[n] for n in range(1, 6)] == [
        (True, False),
        (True, True),
        (False, True),
        (True, False),
        (True, False),
    ]
    assert got[11] == (True, False) and got[12] == (True, True)
    command.downgrade(config, "ad7a3outcometexts")
    command.upgrade(config, "head")


def _fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """A database built by its migration history, as a localhost one is,
    in place of the fixture's (made from the models, with no history)."""
    url = f"sqlite:///{tmp_path / 'local.db'}"
    monkeypatch.setenv("APPLYDESK_DATABASE_URL", url)
    db.engine.cache_clear()
    db._sessions.cache_clear()
    command.upgrade(_config(url), "head")
    return url


@pytest.mark.usefixtures("applydesk_db")
def test_reset_and_blank_drafts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Segment AD2G: `--reset --blank 3` leaves the seed's exercises and
    three blank drafts, whatever was there before; a second `--blank`
    numbers on from the drafts already there. Since AD2X the seed's are the
    scenarios (`local_seed.SCENARIOS`)."""
    from applydesk import local_seed

    _fresh(tmp_path, monkeypatch)
    assert main(["--blank", "2"]) == 0
    assert main(["--reset", "--blank", "3"]) == 0
    assert "reset, then seeded" in capsys.readouterr().out
    session = db.new_session()
    names = sorted(
        n for n in session.scalars(select(Exercise.name)) if n and n.startswith("Blank exercise")
    )
    assert names == ["Blank exercise 1", "Blank exercise 2", "Blank exercise 3"]
    total = session.scalar(select(func.count()).select_from(Exercise))
    assert total == len(local_seed.SCENARIOS) + 3
    session.close()
    assert main(["--blank", "1"]) == 0
    session = db.new_session()
    assert session.scalar(select(Exercise.id).where(Exercise.name == "Blank exercise 4"))
    session.close()


@pytest.mark.usefixtures("applydesk_db")
def test_reset_is_refused_outside_local(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _fresh(tmp_path, monkeypatch)
    assert main(["--blank", "1"]) == 0
    monkeypatch.setattr(identity_settings, "app_env", "production")
    assert main(["--reset"]) == 2
    assert "refused" in capsys.readouterr().err
    monkeypatch.setattr(identity_settings, "app_env", "local")
    session = db.new_session()
    assert session.scalar(select(Exercise.id).where(Exercise.name == "Blank exercise 1"))
    session.close()


@pytest.mark.usefixtures("applydesk_db")
def test_blank_takes_at_most_the_cap() -> None:
    with pytest.raises(SystemExit):
        main(["--blank", "51"])


@pytest.mark.usefixtures("applydesk_db")
def test_the_seed_builds_the_scenarios_not_the_samples(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Segment AD2X: `python -m applydesk.seed` on a fresh database makes the
    scenario exercises and no sample exercise; `--owner` goes with
    `--samples` only."""
    from applydesk import local_seed

    _fresh(tmp_path, monkeypatch)
    assert main([]) == 0
    out = capsys.readouterr().out
    assert local_seed.OPEN_FORM in out and local_seed.CREATE_DOSSIERS in out
    session = db.new_session()
    names = set(session.scalars(select(Exercise.name)))
    ids = set(session.scalars(select(Exercise.public_id)))
    session.close()
    assert names == {
        local_seed.OPEN_FORM,
        local_seed.CREATE_DOSSIERS,
        local_seed.LATER_FORM,
        local_seed.RESULTS,
        local_seed.EMAILS,
    }
    assert not ids & {e.public_id for e in sample_data.EXERCISES}
    with pytest.raises(SystemExit):
        main(["--owner", "someone@example.edu"])


@pytest.mark.usefixtures("applydesk_db")
def test_reset_refuses_a_database_off_this_machine(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Cold read: APP_ENV=local with a remote URL in `.env` must not wipe it."""
    monkeypatch.setenv(
        "APPLYDESK_DATABASE_URL", "postgresql+psycopg://u:p@db.example.org:5432/applydesk"
    )
    assert main(["--reset"]) == 2
    assert "localhost" in capsys.readouterr().err


@pytest.mark.usefixtures("applydesk_db")
def test_reset_survives_data_old_constraints_forbid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Codex on #4188: an exercise with two Owners (`operators.adopt` allows
    it) would stop a downgrade at `ad2m2`'s one-Owner index; the reset drops
    the tables instead, so it still empties and reseeds."""
    from applydesk.models import ExerciseOperator

    _fresh(tmp_path, monkeypatch)
    assert main(["--blank", "1"]) == 0
    session = db.new_session()
    try:
        exercise = session.scalars(select(Exercise)).first()
        assert exercise is not None
        from applydesk import people

        other = people.pending(session, "two@x.edu", actor=None)
        session.flush()
        session.add(ExerciseOperator(exercise_id=exercise.id, person_id=other.id, is_owner=True))
        session.commit()
    finally:
        session.close()
    assert main(["--reset"]) == 0
    from applydesk import local_seed

    session = db.new_session()
    try:
        assert session.scalar(select(func.count()).select_from(Exercise)) == len(
            local_seed.SCENARIOS
        )
    finally:
        session.close()


def test_an_invitation_roster_moves_onto_the_invite_list(tmp_path: Path) -> None:
    """AD2I's migration (ruling 84): an Invitation only exercise with
    Create dossiers on its Form's stage has each live entry's person
    invited once, from their earliest entry; removed entries, and an open
    exercise's, are left off."""
    url = f"sqlite:///{tmp_path / 'i.db'}"
    config = _config(url)
    command.upgrade(config, "ad2k1entries")
    engine = create_engine(url)
    with engine.begin() as c:
        c.exec_driver_sql(
            "INSERT INTO person (id, email, email_key, may_operate, created_at) VALUES"
            " (1, 'a@x', 'a@x', 0, '2026-11-01'), (2, 'b@x', 'b@x', 0, '2026-11-01'),"
            " (3, 'c@x', 'c@x', 0, '2026-11-01')"
        )
        c.exec_driver_sql(
            "INSERT INTO exercise (id, public_id, eligibility, created_at) VALUES"
            " (1, 'inv', 'invitation', '2026-11-01'), (2, 'opn', 'open', '2026-11-01')"
        )
        c.exec_driver_sql(
            "INSERT INTO stage (exercise_id, key, position, status, shown, holds_form,"
            " holds_candidates) VALUES (1, 's1', 1, 'draft', 1, 1, 1),"
            " (2, 's1', 1, 'draft', 1, 1, 1)"
        )
        c.exec_driver_sql(
            "INSERT INTO candidate (id, exercise_id, person_id, via, added_by_id, added_at,"
            " removed_at) VALUES"
            " (1, 1, 1, 'search', 3, '2026-11-02', NULL),"
            " (2, 1, 1, 'csv', 2, '2026-11-03', NULL),"
            " (3, 1, 2, 'csv', NULL, '2026-11-02', '2026-11-04'),"
            " (4, 2, 3, 'search', NULL, '2026-11-02', NULL)"
        )
    command.upgrade(config, "head")
    with engine.connect() as c:
        got = c.exec_driver_sql(
            "SELECT exercise_id, person_id, via, added_by_id FROM invitee ORDER BY id"
        ).all()
    assert [tuple(r) for r in got] == [(1, 1, "search", 3)]


def test_the_retired_switch_becomes_each_unsaved_exercises_seed(tmp_path: Path) -> None:
    """AD2V rung 7: each exercise whose views were never saved keeps its
    questions *Shown to evaluators* as its seed (view ``*``), a retired one
    too, less any a published version kept from evaluators; text blocks,
    unkeyed cards and an exercise with saved views get none. Then the
    switch's columns are dropped."""
    url = f"sqlite:///{tmp_path / 'v.db'}"
    config = _config(url)
    command.upgrade(config, "ad2v1views")
    engine = create_engine(url)
    cols = (
        "exercise_id, key, position, kind, type, label, help, min, max, step, options,"
        " exclusive, ratio_w, ratio_h, pool, required, shown, retired_at"
    )
    with engine.begin() as c:
        c.exec_driver_sql(
            "INSERT INTO exercise (id, public_id, created_at) VALUES"
            " (1, 'unsaved', '2026-12-01'), (2, 'saved', '2026-12-01')"
        )

        def card(ex: int, key: str, kind: str, of_type: str, shown: int, retired: str) -> None:
            c.exec_driver_sql(
                f"INSERT INTO form_card ({cols}) VALUES"
                f" ({ex}, '{key}', 0, '{kind}', '{of_type}', 'L {key}', '', '', '', '', '',"
                f" 1, '4', '5', 'institution', 0, {shown}, {retired})"
            )

        card(1, "q1", "field", "string", 1, "NULL")  # seeded
        card(1, "q2", "field", "string", 0, "NULL")  # not shown
        card(1, "q3", "field", "string", 1, "'2026-12-02'")  # retired, still seeded
        card(1, "q4", "field", "text", 1, "NULL")  # a text block
        card(1, "q5", "field", "string", 1, "NULL")  # hidden in a published version
        card(1, "", "field", "string", 1, "NULL")  # never keyed
        card(2, "q1", "field", "string", 1, "NULL")  # views saved already
        c.exec_driver_sql(
            "INSERT INTO form_version (exercise_id, number, form_revision, frozen, frozen_at)"
            " VALUES (1, 1, 1, ?, '2026-12-01')",
            ('{"cards": [{"key": "q1", "shown": true}, {"key": "q5", "shown": false}]}',),
        )
        c.exec_driver_sql("INSERT INTO visibility (exercise_id, revision) VALUES (2, 1)")
    command.upgrade(config, "head")
    with engine.connect() as c:
        got = c.exec_driver_sql(
            "SELECT exercise_id, view, item FROM view_item ORDER BY exercise_id, item"
        ).all()
    assert [tuple(r) for r in got] == [(1, "*", "q1"), (1, "*", "q3")]
    names = {col["name"] for col in inspect(engine).get_columns("form_card")}
    assert "shown" not in names
    assert "shown" not in {col["name"] for col in inspect(engine).get_columns("dossier_field")}


def test_releases_made_before_emails_count_as_dealt_with(tmp_path: Path) -> None:
    """AD7B: nothing is emailed for the past, a release still to open at the
    migration included."""
    url = f"sqlite:///{tmp_path / 'n.db'}"
    config = _config(url)
    command.upgrade(config, "ad7b1message")
    engine = create_engine(url)
    with engine.begin() as c:
        for statement in (
            "INSERT INTO exercise (id, public_id, name, sends_saved, created_at) VALUES"
            " (1, 'saved', 'A', 1, '2026-11-01')",
            "INSERT INTO stage (id, exercise_id, key, position, status, shown) VALUES"
            " (1, 1, 's1', 1, 'draft', 1)",
            "INSERT INTO outcome (id, exercise_id, stage_id, key, label) VALUES"
            " (1, 1, 1, 'o1', 'O1'), (2, 1, 1, 'o2', 'O2')",
            "INSERT INTO outcome_release (outcome_id, audience, released_at, opens_at) VALUES"
            " (1, 'applicants', '2026-12-01', NULL), (2, 'applicants', '2026-12-01', '2099-01-01')",
        ):
            c.exec_driver_sql(statement)
    command.upgrade(config, "head")
    with engine.connect() as c:
        got = c.exec_driver_sql("SELECT released_at, notified_at FROM outcome_release").all()
    assert len(got) == 2 and all(released == notified for released, notified in got)
    command.downgrade(config, "ad7b1message")
    command.upgrade(config, "head")
