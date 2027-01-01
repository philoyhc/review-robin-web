"""The localhost seed's scenarios (segment AD2X): built by posting what the
pages post, as Local Operator; a second run changes nothing."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from applydesk import (
    clock,
    db,
    local_seed,
    mail_clock,
    notices,
    panels_store,
    sample_data,
    stages,
    workflow,
)
from applydesk.lookups import exercise_or_404
from applydesk.models import Application, Exercise, Message
from applydesk.tests._host import host_with
from cordware.app_mail import FakeAppMailer
from cordware.settings import identity_settings

pytestmark = pytest.mark.usefixtures("applydesk_db")


@pytest.fixture(autouse=True)
def _second_account(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_alt_email", "divya.petrova@example.edu")
    monkeypatch.setattr(identity_settings, "fake_auth_alt_name", "Divya Petrova")


def _open_form() -> local_seed.Made:
    return next(m for m in local_seed.seed_local() if m.name == local_seed.OPEN_FORM)


def test_the_open_form_s_applications_answer_its_published_version() -> None:
    """Segment AD4B: Process publishes the form's stage, which freezes
    version 1, and the seeded applications name it."""
    from applydesk import form_store

    made = _open_form()
    session = db.new_session()
    try:
        row = session.scalars(select(Exercise).where(Exercise.public_id == made.public_id)).one()
        version = form_store.current_version(session, row)
        assert version is not None and version.number == 1
        named = set(
            session.scalars(
                select(Application.form_version_id).where(Application.exercise_id == row.id)
            )
        )
        assert named == {version.id}
    finally:
        session.close()


def test_the_open_form_scenario() -> None:
    made = _open_form()
    assert made.made
    plan = stages.plan_of(made.public_id)
    assert plan.stages[0].status == "Published" and plan.stages[0].form
    # Segment AD2Z: then a gate and an outcome, each a stage of its own,
    # in draft; the gate opens where the form closes, the outcome a day.
    assert [st.kind for st in plan.stages] == ["form", "gates", "outcome"]
    assert [st.status for st in plan.stages[1:]] == ["Draft", "Draft"]
    form, review, award = plan.stages
    assert form.when and review.when and award.when
    assert review.when.start == form.when.end
    assert award.when.start == award.when.end > review.when.end
    session = db.new_session()
    try:
        row = session.scalars(select(Exercise).where(Exercise.public_id == made.public_id)).one()
        assert row.eligibility in (None, "open")  # unset reads as Anyone signed in
        states = sorted(
            session.scalars(select(Application.state).where(Application.exercise_id == row.id))
        )
    finally:
        session.close()
    assert workflow.form_state(exercise_or_404(made.public_id)) == "Open"
    assert states == ["draft"] * 2 + ["submitted"] * 4
    state = panels_store.stored(made.public_id)
    assert state is not None and [p.name for p in state.panels] == ["Readers", "Mentors"]
    readers = {m.email for m, keys in state.roster if state.panels[0].key in keys}
    assert identity_settings.fake_auth_email in readers


def test_a_second_run_changes_nothing() -> None:
    first = _open_form()
    session = db.new_session()
    try:
        before = session.scalar(select(func.count()).select_from(Application))
    finally:
        session.close()
    again = _open_form()
    assert again.public_id == first.public_id and not again.made
    session = db.new_session()
    try:
        assert session.scalar(select(func.count()).select_from(Application)) == before
    finally:
        session.close()


def test_the_second_account_sees_its_application_and_the_open_form() -> None:
    made = _open_form()
    client = TestClient(host_with(("applydesk",))[0])
    client.cookies.set("cordware_fake_as", "alt")
    lobby = client.get("/applydesk/me").text
    assert local_seed.OPEN_FORM in lobby
    # Her application is a pill on the exercise's row (segment AD4H).
    assert f"/me/exercises/{made.public_id}/applications/" in lobby
    assert client.get(f"/applydesk/me/exercises/{made.public_id}").status_code == 200


def test_refused_without_fake_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "allow_fake_auth", False)
    with pytest.raises(local_seed.LocalSeedRefused):
        local_seed.seed_local()


def test_the_create_dossiers_scenario() -> None:
    from applydesk import candidates
    from applydesk.models import Dossier

    made = next(m for m in local_seed.seed_local() if m.name == local_seed.CREATE_DOSSIERS)
    assert made.made
    session = db.new_session()
    try:
        listed = candidates.listing(session, made.public_id)
        row = session.scalars(select(Exercise).where(Exercise.public_id == made.public_id)).one()
        minted = session.scalar(
            select(func.count()).select_from(Dossier).where(Dossier.exercise_id == row.id)
        )
        assert candidates.per_person(session, made.public_id) == 2
    finally:
        session.close()
    assert len(listed) == 10 and minted == 10
    holders = {c.email for c in listed}
    assert len(holders) == 5 and identity_settings.fake_auth_email in holders
    assert {c.title for c in listed if c.email == identity_settings.fake_auth_email} == {
        "Peer mentor · Semester 1",
        "Peer mentor · Semester 2",
    }
    state = panels_store.stored(made.public_id)
    assert state is not None and len(state.panels) == 2
    # Local Operator holds dossiers here, so /me lists the exercise with its
    # form's pill (segment AD4H).
    lobby = TestClient(host_with(("applydesk",))[0]).get("/applydesk/me").text
    shown = lobby[lobby.index(local_seed.CREATE_DOSSIERS) :]
    assert "data-me-pill" in shown[: shown.index("</tr>")]


def test_a_half_built_scenario_is_refused_not_skipped() -> None:
    """Cold read: a run that failed part-way leaves the exercise; a re-run
    says so and points at --reset rather than passing it off as there."""
    owner = local_seed.owner()
    client = local_seed._client()
    local_seed._make(client, local_seed.OPEN_FORM)
    assert owner.id
    with pytest.raises(local_seed.LocalSeedRefused, match="--reset"):
        local_seed.seed_local()


def test_the_second_account_is_a_plain_applicant() -> None:
    """Cold read: Divya Petrova applies, sits on no panel and holds no
    dossier."""
    from applydesk import candidates

    made = {m.name: m.public_id for m in local_seed.seed_local()}
    for name, public_id in made.items():
        if name == local_seed.EMAILS:  # which has no panels
            continue
        state = panels_store.stored(public_id)
        assert state is not None
        assert "divya.petrova@example.edu" not in {m.email for m, _ in state.roster}
    session = db.new_session()
    try:
        held = candidates.listing(session, made[local_seed.CREATE_DOSSIERS])
    finally:
        session.close()
    assert "divya.petrova@example.edu" not in {c.email for c in held}


def test_six_applications_without_a_second_account(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_alt_email", "")
    made = _open_form()
    session = db.new_session()
    try:
        row = session.scalars(select(Exercise).where(Exercise.public_id == made.public_id)).one()
        n = session.scalar(
            select(func.count()).select_from(Application).where(Application.exercise_id == row.id)
        )
    finally:
        session.close()
    assert n == local_seed.APPLICANTS
    assert not _open_form().made  # and a re-run finds it complete


def test_the_second_account_sits_on_no_panel() -> None:
    """Codex on #4279: the plain applicant is on neither panel, which keep
    their sizes (Readers: Local Operator and three; Mentors: four)."""
    made = _open_form()
    state = panels_store.stored(made.public_id)
    assert state is not None
    assert "divya.petrova@example.edu" not in {m.email for m, _ in state.roster}
    sizes = sorted(sum(1 for _, keys in state.roster if p.key in keys) for p in state.panels)
    assert sizes == [4, 4]


def test_the_second_account_holds_no_dossier() -> None:
    """The cold read: the plain applicant holds no Create dossiers entry."""
    from applydesk import candidates

    made = next(m for m in local_seed.seed_local() if m.name == local_seed.CREATE_DOSSIERS)
    session = db.new_session()
    try:
        held = candidates.listing(session, made.public_id)
    finally:
        session.close()
    assert "divya.petrova@example.edu" not in {c.email for c in held}


def test_the_second_account_s_application_is_its_own_if_it_signed_in_first() -> None:
    """Codex on #4279: Divya Petrova signing in before the seed runs still
    finds her application on /me, not on a pending duplicate."""
    client = TestClient(host_with(("applydesk",))[0])
    client.cookies.set("cordware_fake_as", "alt")
    assert client.get("/applydesk/me").status_code == 200  # signs in first
    made = _open_form()
    assert f"/me/exercises/{made.public_id}/applications/" in client.get("/applydesk/me").text


def test_the_create_dossiers_scenario_runs_once() -> None:
    first = {m.name: m for m in local_seed.seed_local()}
    again = {m.name: m for m in local_seed.seed_local()}
    made = again[local_seed.CREATE_DOSSIERS]
    assert not made.made and made.public_id == first[local_seed.CREATE_DOSSIERS].public_id
    assert local_seed._count(made.public_id, local_seed.Candidate) == 10


def test_a_comma_in_the_operator_s_name_survives_the_csv(monkeypatch: pytest.MonkeyPatch) -> None:
    """Codex on #4280: Create dossiers' CSV quotes a configured name with a
    comma, so Local Operator still holds two dossiers."""
    from applydesk import candidates

    monkeypatch.setattr(identity_settings, "fake_auth_name", "Operator, Local")
    made = next(m for m in local_seed.seed_local() if m.name == local_seed.CREATE_DOSSIERS)
    session = db.new_session()
    try:
        listed = candidates.listing(session, made.public_id)
    finally:
        session.close()
    assert len(listed) == 10
    assert sum(1 for c in listed if c.email == identity_settings.fake_auth_email) == 2


def test_the_dossiers_page_heads_its_rows_with_create_dossiers_stage() -> None:
    """Author, 2026-11-28: dossiers created by hand follow their stage's
    name and dates, as a form's applications do; "From elsewhere" is only
    for rows no stage made. A bound person's address is a pill."""
    import re

    made = next(m for m in local_seed.seed_local() if m.name == local_seed.CREATE_DOSSIERS)
    text = (
        TestClient(host_with(("applydesk",))[0])
        .get(f"/applydesk/operator/exercises/{made.public_id}/dossiers")
        .text
    )
    assert "From elsewhere" not in text
    head = re.search(
        r'<th class="ap-first" colspan="\d+"><b>([^<]+)</b><span class="ap-when">([^<]+)<', text
    )
    assert head is not None and head.groups() == ("Nominations", "Dates not set")
    pills = re.findall(r'<span class="pl-addr" data-verified[^>]*>([^<]+)</span>', text)
    # Segment AD2Y: the CSV's addresses are looked up in the local
    # directory, so all five holders are bound, Local Operator among them.
    assert len(set(pills)) == 5 and identity_settings.fake_auth_email in pills


def test_every_seeded_applicant_signed_in_so_each_address_is_a_pill() -> None:
    """Author, 2026-11-28: an applicant signs in to apply, so the seed binds
    each one as a sign-in would; the Dossiers table shows each address as a
    pill, the second account's among them."""
    import re

    from applydesk.models import Person

    made = _open_form()
    session = db.new_session()
    try:
        row = session.scalars(select(Exercise).where(Exercise.public_id == made.public_id)).one()
        applicants = session.scalars(
            select(Person)
            .join(Application, Application.person_id == Person.id)
            .where(Application.exercise_id == row.id)
        ).all()
    finally:
        session.close()
    assert len(applicants) == 6 and all(p.object_id for p in applicants)
    text = (
        TestClient(host_with(("applydesk",))[0])
        .get(f"/applydesk/operator/exercises/{made.public_id}/dossiers")
        .text
    )
    pills = re.findall(r'<span class="pl-addr" data-verified[^>]*>([^<]+)</span>', text)
    assert len(pills) == 6 and identity_settings.fake_auth_alt_email in pills


def test_each_submitted_application_holds_its_dossier_and_dossiers_links_it() -> None:
    """Each seeded submitted application holds its dossier, as a submit
    gives it (segment AD4D), so Dossiers names and links it; a draft shows
    none, never an empty link."""
    from applydesk import applications

    made = _open_form()
    apps = applications.of(made.public_id)
    submitted = [a for a in apps if a.state == "Submitted"]
    assert len(submitted) == 4 and all(a.dossier_id for a in submitted)
    assert all(not a.dossier_id for a in apps if a.state == "Draft")
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    page = client.get(f"/applydesk/operator/exercises/{made.public_id}/dossiers").text
    for a in submitted:
        url = f"/applydesk/operator/exercises/{made.public_id}/dossiers/{a.dossier_id}"
        assert f'<a href="{url}"><code>{a.dossier_id}</code></a>' in page
    assert "<code></code></a>" not in page


def test_a_submitted_row_without_a_dossier_reads_no_dossier_yet() -> None:
    """Cold read: a submission holding no dossier reads "No dossier yet",
    named by its application ID, never an empty link."""
    from sqlalchemy import delete

    from applydesk import applications
    from applydesk.models import Dossier

    made = _open_form()
    first = next(a for a in applications.of(made.public_id) if a.state == "Submitted")
    session = db.new_session()
    try:
        session.execute(delete(Dossier).where(Dossier.public_id == first.dossier_id))
        session.commit()
    finally:
        session.close()
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    page = client.get(f"/applydesk/operator/exercises/{made.public_id}/dossiers").text
    row = page[page.index(f'data-ap-app="{first.public_id}"') :]
    row = row[: row.index("</tr>")]
    assert "No dossier yet" in row and f'data-ap-name="{first.public_id}"' in row
    assert "<code></code>" not in row


def test_the_results_scenario_has_one_released_and_one_waiting() -> None:
    """Segment AD7A: the Shortlisting out with its texts, the Award at a set
    time, both as the second account reads them."""
    made = next(m for m in local_seed.seed_local() if m.name == local_seed.RESULTS)
    first, second = (
        c for c in stages.plan_of(made.public_id).columns if isinstance(c, stages.Outcome)
    )
    assert first.released and not first.opens and first.reaches == ("Applicants",)
    assert second.opens and not second.released and second.reaches == ("Applicants", "Evaluators")
    assert workflow.form_state(exercise_or_404(made.public_id)) == "Closed"
    client = TestClient(host_with(("applydesk",))[0])
    client.cookies.set("cordware_fake_as", "alt")
    page = client.get(f"/applydesk/me/exercises/{made.public_id}").text
    assert "<strong>Shortlisted</strong>" in page and "one-page budget" in page
    assert "Awarded" not in page and "grant letter" not in page
    again = next(m for m in local_seed.seed_local() if m.name == local_seed.RESULTS)
    assert again.public_id == made.public_id and not again.made


def test_the_emails_scenario_s_go_on_the_first_pass() -> None:
    """Segment AD7B: the milestone's to all six, and the reminder to both
    drafts; its Selection is written, so releasing it can email. The
    milestone is on an applicant's page."""
    made = next(m for m in local_seed.seed_local() if m.name == local_seed.EMAILS)
    assert [e.name for e in workflow.emails(made.public_id) if not e.ok] == []
    session = db.new_session()
    try:
        mailer = FakeAppMailer()
        mail_clock.run_pass(session, lambda: mailer, "https://desk.example.edu/applydesk")
        mine = select(Message.kind, Message.state, func.count()).join(Exercise)
        rows = session.execute(
            mine.where(Exercise.public_id == made.public_id).group_by(Message.kind, Message.state)
        ).all()
    finally:
        session.close()
    assert {tuple(r) for r in rows} == {("timeline", "sent", 6), ("reminder", "sent", 2)}


def test_the_emails_scenario_s_drafts_are_reminded_at_any_hour() -> None:
    """Made just after midnight, its reminder is still due after each draft
    was begun (failed in CI at 00:00 Singapore time)."""
    made = next(m for m in local_seed.seed_local() if m.name == local_seed.EMAILS)
    zone = ZoneInfo(sample_data.DEFAULT_TIMEZONE)
    session = db.new_session()
    try:
        begun = session.scalars(
            select(Application.started_at)
            .join(Exercise)
            .where(Exercise.public_id == made.public_id, Application.state == "draft")
        ).all()
    finally:
        session.close()
    assert len(begun) == 2
    for at in (clock.aware(b).astimezone(zone) for b in begun):
        midnight = datetime.combine(at.date() + timedelta(days=1), time(), zone)
        assert at <= midnight + local_seed.CLOSES_IN - notices.BEFORE
    client = TestClient(host_with(("applydesk",))[0])
    client.cookies.set("cordware_fake_as", "alt")
    page = client.get(f"/applydesk/me/exercises/{made.public_id}").text
    assert '<strong class="tl-i-t">Briefing for everyone travelling</strong>' in page
    again = next(m for m in local_seed.seed_local() if m.name == local_seed.EMAILS)
    assert again.public_id == made.public_id and not again.made
