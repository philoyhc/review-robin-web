"""What an operator adds to an exercise's timeline from Messages (segment
AD7B, R8): who sees it and where, its email, and taking it down."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import select, update

from applydesk import (
    clock,
    entries,
    exercises,
    mail_clock,
    messages,
    panels_store,
    routes_me,
    timeline,
)
from applydesk.lookups import exercise_or_404
from applydesk.models import Application, Exercise, Message, Stage, TimelineEntry
from applydesk.tests.test_changes import LOBBY, OWNER, _client, _people, _writing
from applydesk.tests.test_changes import grant as grant  # the fixture
from cordware.app_mail import FakeAppMailer

DRAFT = "c4xh2ndv6s"


def _add(public_id: str, **over: Any) -> Any:
    sent = {
        "title": "Interviews",
        "text": "In the week of 9 March.\nBring your transcript.",
        "day": "",
        "audience": "everyone",
        "mark": str(entries.card(public_id).mark),
        **over,
    }
    return _client().post(f"{LOBBY}/{public_id}/messages/timeline", data=sent)


def _said(reply: Any) -> str:
    assert reply.status_code == 303
    return parse_qs(urlsplit(reply.headers["location"]).query)["tl_said"][0]


def _down(public_id: str, entry: int) -> str:
    return _said(_client().post(f"{LOBBY}/{public_id}/messages/timeline/{entry}/down"))


def _pass() -> FakeAppMailer:
    mailer = FakeAppMailer()
    with _writing() as session:
        mail_clock.run_pass(session, lambda: mailer, "https://desk.example.edu/applydesk")
    return mailer


def _states(public_id: str) -> set[tuple[str, str]]:
    with _writing() as session:
        return {(m.state, m.why) for m in session.scalars(select(Message))}


def test_an_announcement_shows_on_home_and_to_those_it_is_for(grant: str) -> None:
    assert _said(_add(grant)) == "posted"
    day = clock.today(clock.DEFAULT_ZONE)
    (mine,) = entries.on_timeline(grant, _people(grant, "draft")[0])
    assert mine.item.title == "Interviews"
    assert mine.item.kicker == f"Announcement · {clock.short(day)} {day.year}"
    home = _client().get(f"{LOBBY}/{grant}").text
    assert '<strong class="tl-i-t">Interviews</strong>' in home
    assert _states(grant) == set()  # not ticked


def test_one_for_those_who_submitted_is_not_shown_to_a_draft(grant: str) -> None:
    assert _said(_add(grant, audience="submitted")) == "posted"
    assert entries.on_timeline(grant, _people(grant, "draft")[0]) == ()
    assert len(entries.on_timeline(grant, _people(grant, "submitted")[0])) == 1
    (home,) = entries.on_timeline(grant)
    assert home.item.kicker.endswith("· only those who have submitted")
    with _writing() as session:
        session.execute(update(Application).values(state="withdrawn"))
    assert entries.on_timeline(grant, _people(grant, "withdrawn")[0]) == ()


def test_a_coming_day_makes_a_milestone_in_the_stage_it_falls_in() -> None:
    e = exercise_or_404("wa9juxbc2t")
    day = clock.SAMPLE_TODAY + timedelta(days=1)
    assert _said(_add(e.public_id, day=day.isoformat())) == "posted"
    added = entries.on_timeline(e.public_id)
    plain, drawn = timeline.of(e), timeline.of(e, added=added)
    where = [s.name for s, p in zip(drawn.stages, plain.stages, strict=True) if s.items != p.items]
    assert where == ["Interviews"]
    last = next(s for s in drawn.stages if s.name == "Interviews").items[-1]
    assert (last.kind, last.kicker) == ("milestone", f"Milestone · {clock.short(day)} {day.year}")
    early = timeline.Added(clock.SAMPLE_TODAY - timedelta(days=900), last)
    assert timeline.of(e, added=(early,)).stages[0].items[-1] == last


def test_with_no_stage_shown_an_entry_still_is(grant: str, monkeypatch: pytest.MonkeyPatch) -> None:
    _add(grant)
    with _writing() as session:
        session.execute(update(Stage).values(shown=False))
    person = _people(grant, "submitted")[0]
    monkeypatch.setattr(routes_me, "_person", lambda request: person)
    page = _client().get(f"/applydesk/me/exercises/{grant}").text
    assert "data-tl-stage=" not in page
    assert page.count('<strong class="tl-i-t">Interviews</strong>') == 1
    assert "0 stages" not in page and "Every stage is done" not in page


@pytest.mark.parametrize(
    ("over", "says"),
    [
        ({"title": "  "}, "give it a title and a text"),
        ({"text": ""}, "give it a title and a text"),
        ({"text": "x" * 2001}, "a text 2000"),
        ({"day": "2020-01-01"}, "the date has passed"),
        ({"day": "soon"}, "not a date"),
        ({"audience": "all"}, "choose who sees it"),
        ({"mark": "99"}, "something was posted since this page opened"),
    ],
)
def test_one_refused_comes_back_as_typed(grant: str, over: dict[str, str], says: str) -> None:
    reply = _add(grant, **{"title": "Kept <title>", "email": "1", **over})
    assert reply.status_code == 409 and says in reply.text
    assert "title" in over or 'value="Kept &lt;title&gt;"' in reply.text
    assert 'name="email" value="1" checked' in reply.text
    assert entries.card(grant).posted == () and _states(grant) == set()


def test_a_refused_page_s_filters_and_pager_still_work(
    grant: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Drawn at the post's own address, which answers no GET (cold read)."""
    monkeypatch.setattr(messages, "PAGE", 2)
    assert _said(_add(grant, email="1")) == "emailed"
    page = _add(grant, title="", mark=str(entries.card(grant).mark)).text
    assert f'method="get" action="/applydesk/operator/exercises/{grant}/messages"' in page
    assert f'href="/applydesk/operator/exercises/{grant}/messages?q=' in page


def test_one_posted_as_the_exercise_is_deleted_is_not_found(
    grant: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def gone(*_: Any, **__: Any) -> Any:
        raise panels_store.Refused("gone")

    monkeypatch.setattr(panels_store, "lock", gone)
    assert _add(grant).status_code == 404


def test_pressed_twice_it_is_posted_once(grant: str) -> None:
    assert _said(_add(grant, mark="0", email="1")) == "emailed"
    assert _add(grant, mark="0", email="1").status_code == 409
    assert len(entries.card(grant).posted) == 1 and len(_pass().sent) == 6


def test_its_email_goes_once_to_each_it_is_for(grant: str) -> None:
    assert _said(_add(grant, email="1", audience="submitted", day="2099-03-09")) == "emailed"
    assert entries.card(grant).posted[0].emailed == 4
    sent = _pass().sent
    assert len(sent) == 4
    body = sent[0].body
    assert sent[0].subject.endswith(": Interviews")
    assert "In the week of 9 March.\nBring your transcript." in body
    assert "Date: 9 Mar 2099" in body and "https://desk.example.edu/applydesk/me/" in body


def test_an_announcement_s_email_has_no_date_line(grant: str) -> None:
    assert _said(_add(grant, email="1", text="Pay $closes")) == "emailed"
    body = _pass().sent[0].body
    assert "Date:" not in body and "Pay $closes" in body  # its text is not a template


def test_taken_down_it_leaves_and_its_emails_do_not_go(grant: str) -> None:
    assert _said(_add(grant, email="1")) == "emailed"
    (entry,) = entries.card(grant).posted
    assert entry.waiting == 6
    assert _down(grant, entry.id) == "down" and _down(grant, entry.id) == "gone"
    assert entries.on_timeline(grant) == () and _pass().sent == []
    assert _states(grant) == {("canceled", "taken_down")}
    page = _client().get(f"{LOBBY}/{grant}/messages?tl_said=down").text
    assert "Taken down." in page and "data-ms-was" in page and "data-ms-down>" not in page
    assert _down(grant, 10_000_000_000) == "gone"  # past what an ID can be


def test_one_read_as_it_is_taken_down_does_not_go(grant: str) -> None:
    """A server holds the email already, not yet written."""
    assert _said(_add(grant, email="1")) == "emailed"
    with _writing() as session:
        session.execute(update(TimelineEntry).values(taken_down_at=TimelineEntry.posted_at))
    assert _pass().sent == [] and _states(grant) == {("canceled", "taken_down")}


def test_another_exercise_s_entry_is_not_taken_down(grant: str) -> None:
    assert _said(_add(grant)) == "posted"
    assert _down("wa9juxbc2t", entries.card(grant).posted[0].id) == "gone"
    assert len(entries.on_timeline(grant)) == 1


def test_a_closed_exercise_takes_both_a_draft_and_an_archived_one_neither(grant: str) -> None:
    with _writing() as session:
        exercises.close(
            session, grant, OWNER, lambda: ("Completed", (), True), anyway=False, reason=""
        )
    assert _said(_add(grant)) == "posted"
    assert _down(grant, entries.card(grant).posted[0].id) == "down"
    reply = _add(DRAFT)
    assert reply.status_code == 409 and "publish the exercise first" in reply.text
    with _writing() as session:
        row = session.scalars(select(Exercise).where(Exercise.public_id == grant)).one()
        row.archived_at = clock.moment(clock.DEFAULT_ZONE)
    assert _add(grant).status_code == 409
    page = _client().get(f"{LOBBY}/{grant}/messages").text
    assert page.count("Archived: restore the exercise first") >= 6
