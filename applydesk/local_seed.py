"""The localhost seed's scenarios (segment AD2X): exercises built the way an
operator builds them, by posting what the pages post to Apply Desk's own
routes, signed in as Cordware's fake identity, Local Operator. So each
scenario runs the pages' checks and leaves the audit trail they leave.

The tests keep `seed.seed()` and its sample exercises; this is localhost's.
A scenario is found by its name among the exercises Local Operator created
and then left alone, so a second run changes nothing; `--reset` starts
again. Refused unless `APP_ENV=local` with fake auth on: the pages need a
signed-in operator, and the samples are never production's (ruling 74).

New capabilities add a scenario here as they land.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol, cast
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from applydesk import applications, db, dossiers, ids, operators, people, sample_data
from applydesk.local_directory import PEOPLE
from applydesk.models import Application, Candidate, Exercise, Person
from cordware.identity import Identity, alternates, is_local
from cordware.settings import IdentitySettings, identity_settings


class _Reply(Protocol):
    status_code: int
    text: str
    headers: Mapping[str, str]


class TestClient(Protocol):
    """What the seed asks of Starlette's test client: the pages' requests."""

    def get(self, url: str) -> _Reply: ...

    def post(
        self,
        url: str,
        *,
        data: dict[str, str] | None = None,
        json: object = None,
        follow_redirects: bool | None = None,
    ) -> _Reply: ...


#: The seed acts as the platform when it admits Local Operator to operate.
_PLATFORM = operators.Actor(None, is_super_admin=True, platform=True)
#: How long the open form stays open from the run (segment AD2X), and how
#: long before the run it opened, so the seeded applications fall inside.
OPEN_FOR = timedelta(days=30)
#: How long before the run the form opened, so the seeded applications,
#: dated up to six days back, fall inside its window (cold read).
OPENED = timedelta(days=10)
#: How many applications Scenario 1 makes.
APPLICANTS = 6

OPEN_FORM = "Community Project Grant 2027"
CREATE_DOSSIERS = "Peer Mentor Nominations 2027"
LATER_FORM = "Peer Mentor Reports 2027"
RESULTS = "Residence Arts Fund 2027"
EMAILS = "Study Trip Bursary 2027"


class LocalSeedRefused(RuntimeError):
    """The scenarios were asked for where they cannot run."""


@dataclass(frozen=True)
class Made:
    """One scenario's exercise: its name, public ID, and whether this run
    made it (False: it was there already)."""

    name: str
    public_id: str
    made: bool


def _fake_identity(settings: IdentitySettings) -> Identity:
    return Identity(
        principal_id=settings.fake_auth_principal_id,
        email=settings.fake_auth_email,
        name=settings.fake_auth_name,
        provider="fake",
        is_fake=True,
        tenant_id=settings.fake_auth_tenant_id.strip() or None,
        upn=settings.fake_auth_upn.strip() or settings.fake_auth_email,
        mail=settings.fake_auth_mail.strip() or settings.fake_auth_email,
    )


def owner(settings: IdentitySettings | None = None) -> Person:
    """Local Operator, bound as a sign-in binds them and admitted to
    operate; committed. Detached, for its ID."""
    settings = settings or identity_settings
    session = db.new_session()
    try:
        person = people.resolve(session, _fake_identity(settings))
        if person is None:
            raise LocalSeedRefused("the fake identity has no tenant or principal ID to bind")
        if not operators.may_operate(person):
            operators.admit(session, _PLATFORM, person)
        session.commit()
        session.refresh(person)
        session.expunge(person)
        return person
    finally:
        session.close()


def _existing(owner_id: int, name: str, complete: Callable[[str], bool]) -> str | None:
    """The scenario's exercise if Local Operator made it already. One left
    half-built by a failed run is refused, never passed off as there: a
    re-run cannot tell what the failure skipped (cold read)."""
    session = db.new_session()
    try:
        found = session.scalar(
            select(Exercise.public_id).where(
                Exercise.created_by_id == owner_id,
                Exercise.name == name,
                Exercise.deleted_at.is_(None),
            )
        )
    finally:
        session.close()
    if found is not None and not complete(found):
        raise LocalSeedRefused(
            f"{name!r} ({found}) is there but not complete, from a run that failed "
            "part-way; `python -m applydesk.seed --reset` builds it again"
        )
    return found


def _count(public_id: str, model: type[Application] | type[Candidate]) -> int:
    session = db.new_session()
    try:
        row = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
        return (
            session.scalar(
                select(func.count()).select_from(model).where(model.exercise_id == row.id)
            )
            or 0
        )
    finally:
        session.close()


def _client() -> TestClient:
    """Apply Desk alone, in process: each request is the fake identity."""
    from fastapi.testclient import TestClient as Starlette

    from applydesk.main import create_app

    # The pages' requests are same-origin; the operator pages refuse others.
    client = Starlette(create_app(), headers={"sec-fetch-site": "same-origin"})
    return cast(TestClient, client)


def _ok(reply: _Reply, what: str) -> _Reply:
    if reply.status_code not in (200, 303):
        raise LocalSeedRefused(f"{what} was refused ({reply.status_code}): {reply.text[:300]}")
    return reply


def _revision(page: str, name: str = "data-revision") -> int:
    found = re.search(rf'{name}="(\d+)"', page)
    return int(found.group(1)) if found else 0


def _make(client: TestClient, name: str) -> str:
    reply = _ok(
        client.post("/operator/exercises/new", data={"name": name}, follow_redirects=False),
        f"New exercise {name!r}",
    )
    found = re.search(r"/operator/exercises/(\w+)$", reply.headers["location"])
    if found is None:
        raise LocalSeedRefused(f"New exercise {name!r} went to {reply.headers['location']}")
    return found.group(1)


def _people(start: int, count: int, but: str = "") -> list[tuple[str, str]]:
    """``count`` people of the local directory from ``start``, wrapping,
    leaving out the address ``but`` (the second fake account, a plain
    applicant, sits on no panel and holds no dossier)."""
    out: list[tuple[str, str]] = []
    i = start
    while len(out) < count:
        person = PEOPLE[i % len(PEOPLE)]
        if person[1].lower() != but.strip().lower():
            out.append(person)
        i += 1
    return out


def _panels(
    client: TestClient, public_id: str, operator: tuple[str, str], start: int
) -> tuple[str, str]:
    """Two panels of four, Local Operator on the first; the keys the
    server gave them."""
    base = f"/operator/exercises/{public_id}/panels"
    alternate = identity_settings.fake_auth_alt_email
    picked = _people(start, 7, but=alternate)
    first, second = picked[:3], picked[3:]
    rows: list[dict[str, object]] = [
        {"name": operator[0], "email": operator[1], "note": "", "panels": ["made-1"]},
        *({"name": n, "email": e, "note": "", "panels": ["made-1"]} for n, e in first),
        *({"name": n, "email": e, "note": "", "panels": ["made-2"]} for n, e in second),
    ]
    sent: dict[str, object] = {
        "revision": _revision(client.get(base).text),
        "panels": [{"key": "made-1", "name": "Readers"}, {"key": "made-2", "name": "Mentors"}],
        "people": rows,
    }
    _ok(client.post(base, json=sent), "Panels' Save")
    from applydesk import panels_store

    state = panels_store.stored(public_id)
    if state is None:
        raise LocalSeedRefused("Panels' Save left no panels")
    keys = {p.name: p.key for p in state.panels}
    if "Readers" not in keys or "Mentors" not in keys:
        raise LocalSeedRefused(f"Panels' Save kept {sorted(keys)}, not Readers and Mentors")
    return keys["Readers"], keys["Mentors"]


def _field(label: str, of_type: str = "string", **over: object) -> dict[str, object]:
    card: dict[str, object] = {
        "kind": "field",
        "type": of_type,
        "label": label,
        "help": "",
        "min": "",
        "max": "",
        "step": "",
        "options": "",
        "exclusive": True,
        "required": False,
        "pool": "institution",
        "ratio_w": "4",
        "ratio_h": "5",
    }
    card.update(over)
    return card


def _seed_views(public_id: str, owner: Person, kept_from: Sequence[str] = ()) -> None:
    """What every gate's evaluators read until the exercise's views are
    saved (segment AD2V): each question but those ``kept_from``."""
    from applydesk import form_store, visibility

    form = form_store.stored(public_id)
    keys = [
        c.key
        for c in (form.cards if form else ())
        if c.kind == "field" and c.type != "text" and c.label not in kept_from
    ]
    session = db.new_session()
    try:
        exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
        if exercise is not None:
            visibility.seed(session, exercise, keys, session.get(Person, owner.id))
            session.commit()
    finally:
        session.close()


def _when(at: datetime) -> str:
    return at.strftime("%Y-%m-%dT%H:%M")


def open_form(client: TestClient, owner: Person, settings: IdentitySettings) -> Made:
    """Scenario 1: a published Form, open for 30 days from the run, that
    anyone signed in may apply to; two panels; six applications by people
    of the local directory, four submitted and two drafts. Local Operator
    has not applied: submitting is AD4C's. After the Form, in draft, a
    Review gate read by the Readers for two weeks from its close, and an
    Award outcome a week after that, each a stage of its own (segment
    AD2Z)."""
    found = _existing(owner.id, OPEN_FORM, lambda e: _count(e, Application) >= APPLICANTS)
    if found is not None:
        return Made(OPEN_FORM, found, made=False)
    public_id = _make(client, OPEN_FORM)
    base = f"/operator/exercises/{public_id}"
    operator = (settings.fake_auth_name, settings.fake_auth_email)
    readers, mentors = _panels(client, public_id, operator, start=0)

    from applydesk import form_store

    cards: list[dict[str, object]] = [
        {"kind": "section", "label": "Your project"},
        _field("Project title", min="1", max="120", required=True),
        _field("Summary", help="What the project does and who it is for.", max="2000"),
        _field(
            "Area",
            "list",
            options="Arts, Community, Environment, Wellbeing",
            required=True,
        ),
        _field("Weeks it will run", "integer", min="1", max="12", step="1"),
        _field("Mentor", "people", help="A mentor from the panel.", min="1", max="1", pool=mentors),
        # Segment AD4E: a photo shown to evaluators, and a document scan
        # kept from them, so both dossier cards hold a picture.
        {"kind": "section", "label": "About you"},
        _field("Photo", "photo", help="A recent head-and-shoulders photo."),
        _field(
            "Proof of residence",
            "photo",
            help="A photo of your residence letter: the whole page, readable.",
            kept_as="document",
            ratio_w="210",
            ratio_h="297",
        ),
    ]
    form: dict[str, object] = {
        "revision": form_store.revision(public_id),
        "title": "Apply for a community project grant",
        "description": "Tell us about the project you would run in the residence.",
        "cards": cards,
    }
    _ok(client.post(f"{base}/form", json=form), "Form's Save")
    _seed_views(public_id, owner, kept_from=("Proof of residence",))

    zone = ZoneInfo(sample_data.DEFAULT_TIMEZONE)
    now = datetime.now(zone).replace(second=0, microsecond=0)
    process: dict[str, object] = {
        "revision": _revision(client.get(f"{base}/process").text),
        "who_may_apply": "open",
        "stages": [
            {
                "name": "Applications",
                "from": _when(now - OPENED),
                "to": _when(now + OPEN_FOR),
                "shown": True,
                "published": True,
                # The form's window is its stage's (segment AD2Z).
                "form": {"receipt": True, "reminder": False},
                "gates": [],
                "outcome": None,
            },
            _review(readers, now + OPEN_FOR),
            _award(now + OPEN_FOR + REVIEW_FOR + timedelta(days=7)),
        ],
    }
    _ok(client.post(f"{base}/process", json=process), "Process's Save")
    _move_form(client, base, "open")
    _applications(public_id, owner, settings)
    return Made(OPEN_FORM, public_id, made=True)


#: How long the Review gate runs from the form's close (segment AD2Z).
REVIEW_FOR = timedelta(days=14)


def _review(readers: str, opens: datetime) -> dict[str, object]:
    """The open form's Review: a draft gate stage, opening where the Form
    closes (segment AD2Z), each application read by two Readers who rate it."""
    return {
        "name": "Review",
        "from": _when(opens),
        "to": _when(opens + REVIEW_FOR),
        "shown": True,
        "published": False,
        "form": None,
        "gates": [
            {
                "key": "gnew1",
                "label": "Readers' rating",
                "from": "",
                "to": "",
                "description": "Two Readers rate each application.",
                "confidential": False,
                "rule": None,
                "mode": "automatic",
                "sources": [{"kind": "panel", "ref": readers, "min": 2, "max": 2}],
                "total": {"min": 2, "max": 2},
                "fields": [
                    {
                        "key": "f1",
                        "label": "Rating",
                        "type": "integer",
                        "min": "1",
                        "max": "5",
                        "step": "1",
                        "options": "",
                        "required": True,
                        "help": "1 weak, 5 outstanding",
                    }
                ],
                "results": [
                    {
                        "key": "r1",
                        "name": "Mean rating",
                        "source": "f1",
                        "derive": "mean",
                        "value": "",
                        "at_least": 1,
                        "ignore_zero": False,
                    }
                ],
            }
        ],
        "outcome": None,
    }


def _award(on: datetime) -> dict[str, object]:
    """The open form's Award: a draft outcome stage, a milestone on its one
    date (segment AD2Z), reading the Review's mean rating."""
    return {
        "name": "Award",
        "from": "",
        "to": "",
        "shown": True,
        "published": False,
        "form": None,
        "gates": [],
        "outcome": {
            "key": "onew2",
            "label": "Award",
            "due": _when(on.replace(hour=17, minute=0)),
            "values": ["Awarded", "Not awarded"],
            "weights": {},
            "rule": {
                "when": [["res", "gnew1.r1", "ge", "3.5"]],
                "then": "Awarded",
                "otherwise": "Not awarded",
            },
            "applicants_email": True,
            "evaluators_email": False,
        },
    }


def _signed_in(name: str, email: str, settings: IdentitySettings) -> Identity:
    """A local directory person as their sign-in would arrive: the object ID
    the local directory gives them (`directory._local_users`), so a sign-in,
    a directory pick and the seed all bind one person."""
    import uuid

    address = email.strip().lower()
    return Identity(
        principal_id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"mailto:{address}")),
        email=address,
        name=name,
        provider="fake",
        is_fake=True,
        tenant_id=settings.fake_auth_tenant_id.strip() or None,
        upn=address,
        mail=address,
    )


def _applications(public_id: str, owner: Person, settings: IdentitySettings) -> int:
    """Six applications: the second fake account's first, submitted, so
    switching to it shows one; then five more, two of them drafts. Each
    applicant is bound as their sign-in would bind them."""
    alternate = settings.fake_auth_alt_email.strip().lower()
    head = [(settings.fake_auth_alt_name, alternate)] if alternate else []
    chosen = head + _people(10, APPLICANTS - len(head), but=alternate)
    titles = (
        "Herb garden on the roof",
        "Late-night study café",
        "Mural for the dining hall",
        "Weekend cycling club",
        "Language exchange evenings",
        "Mindfulness mornings",
    )
    states = ("Submitted", "Submitted", "Submitted", "Submitted", "Draft", "Draft")
    today = datetime.now(ZoneInfo(sample_data.DEFAULT_TIMEZONE)).date()
    rows = tuple(
        sample_data.Application(
            public_id=ids.generate_public_id(),
            exercise_id=public_id,
            applicant=name,
            email=email,
            title=titles[i],
            state=states[i],
            submitted=f"{(today - timedelta(days=6 - i)).day} "
            f"{(today - timedelta(days=6 - i)):%b %Y}",
            dossier_id="",
        )
        for i, (name, email) in enumerate(chosen)
    )
    session = db.new_session()
    try:
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
        actor = session.get(Person, owner.id)
        added = applications.record_samples(session, exercise, rows, actor)
        # Each applicant signed in to apply, so each is bound as a sign-in
        # binds them (author, 2026-11-28): the pending person just recorded,
        # or the one already bound (the second account, if it has signed in
        # before, Codex on #4279), the application moving to that person.
        for row, (name, email) in zip(rows, chosen, strict=True):
            # The second account by its own address, never whichever
            # account happens to be first to switch to (segment 21G).
            signed = next(
                (a for a in alternates(settings) if (a.email or "").lower() == email), None
            )
            person = people.resolve(session, signed or _signed_in(name, email, settings))
            mine = session.scalars(
                select(Application).where(Application.public_id == row.public_id)
            ).one()
            if person is not None and mine.person_id != person.id:
                mine.person_id = person.id
            # Each submitted one holds its dossier, as a submit gives it
            # (segment AD4D), so Dossiers names and links it.
            if mine.state == "submitted":
                dossiers.for_application(session, exercise, mine, person or actor)
        session.commit()
        return added
    finally:
        session.close()


def create_dossiers(client: TestClient, owner: Person, settings: IdentitySettings) -> Made:
    """Scenario 2: a *Create dossiers* stage alone, published, two dossiers
    a person; five people, Local Operator among them, each holding two
    titled dossiers, ten in all, so the Dossiers page is populated; two
    panels. The author adds the Form."""
    found = _existing(owner.id, CREATE_DOSSIERS, lambda e: _count(e, Candidate) >= 10)
    if found is not None:
        return Made(CREATE_DOSSIERS, found, made=False)
    public_id = _make(client, CREATE_DOSSIERS)
    base = f"/operator/exercises/{public_id}"
    operator = (settings.fake_auth_name, settings.fake_auth_email)
    _panels(client, public_id, operator, start=20)
    process: dict[str, object] = {
        "revision": _revision(client.get(f"{base}/process").text),
        "per_person": 2,
        "stages": [
            {
                "name": "Nominations",
                "from": "",
                "to": "",
                "shown": True,
                "published": True,
                "form": None,
                "candidates": True,
                "gates": [],
                "outcome": None,
            }
        ],
    }
    _ok(client.post(f"{base}/process", json=process), "Process's Save")
    holders = [operator, *_people(30, 4, but=settings.fake_auth_alt_email)]
    _dossiers_csv(
        client,
        base,
        ["Name", "Email", "Title"],
        [
            [name, email, f"Peer mentor · {term}"]
            for name, email in holders
            for term in ("Semester 1", "Semester 2")
        ],
    )
    return Made(CREATE_DOSSIERS, public_id, made=True)


def _dossiers_csv(
    client: TestClient, base: str, header: Sequence[str], entries: Sequence[Sequence[str]]
) -> None:
    """Upload Create dossiers' entries. Written by the csv module, so a
    configured name with a comma stays one field (Codex on #4280)."""
    import csv
    import io
    import json

    out = io.StringIO()
    rows = csv.writer(out, lineterminator="\n")
    rows.writerow(header)
    rows.writerows(entries)
    sent = {"action": "csv", "text": out.getvalue()}
    reply = _ok(client.post(f"{base}/candidates", json=sent), "Create dossiers' CSV")
    bad: list[object] = list(json.loads(reply.text).get("bad") or ())
    if bad:
        raise LocalSeedRefused(f"Create dossiers' CSV refused rows: {bad}")


def later_form(client: TestClient, owner: Person, settings: IdentitySettings) -> Made:
    """Scenario 3 (segment AD4F): *Create dossiers*, published, then a Form
    open for 30 days from the run that draws on the dossiers' fields; three
    people, Local Operator among them, two dossiers each, none applied for;
    then the Review gate and the Award of scenario 1, in draft."""
    found = _existing(owner.id, LATER_FORM, lambda e: _count(e, Candidate) >= 6)
    if found is not None:
        return Made(LATER_FORM, found, made=False)
    public_id = _make(client, LATER_FORM)
    base = f"/operator/exercises/{public_id}"
    operator = (settings.fake_auth_name, settings.fake_auth_email)
    readers, _ = _panels(client, public_id, operator, start=40)

    from applydesk import dossier_fields, form_store

    session = db.new_session()
    try:
        row = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
        fields = [
            dossier_fields.Field("", "Residence", "list", options="North, South, East"),
            dossier_fields.Field("", "Hours served", "integer", min="0", max="200"),
            dossier_fields.Field("", "Supervisor", "string"),
        ]
        dossier_fields.save(session, row, fields, owner)
        session.commit()
        residence, hours, supervisor = (f.key for f in dossier_fields.listing(session, row))
    finally:
        session.close()
    form: dict[str, object] = {
        "revision": form_store.revision(public_id),
        "title": "Peer mentor report",
        "description": "Check what we hold on your term as a peer mentor, and tell us how it went.",
        "cards": [
            _field(
                "Residence",
                "list",
                options="North, South, East",
                prefill=residence,
                required=True,
            ),
            _field("Hours served", "integer", min="0", max="200", prefill=hours),
            _field("Supervisor", prefill=supervisor, prefill_mode="show"),
            _field("How it went", max="2000", required=True),
        ],
    }
    _ok(client.post(f"{base}/form", json=form), "Form's Save")
    zone = ZoneInfo(sample_data.DEFAULT_TIMEZONE)
    now = datetime.now(zone).replace(second=0, microsecond=0)
    stage: dict[str, object] = {"shown": True, "published": True, "gates": [], "outcome": None}
    process: dict[str, object] = {
        "revision": _revision(client.get(f"{base}/process").text),
        "per_person": 2,
        "stages": [
            {**stage, "name": "Mentors", "from": "", "to": "", "form": None, "candidates": True},
            {
                **stage,
                "name": "Reports",
                "from": _when(now - OPENED),
                "to": _when(now + OPEN_FOR),
                "form": {"receipt": True, "reminder": False},
            },
            _review(readers, now + OPEN_FOR),
            _award(now + OPEN_FOR + REVIEW_FOR + timedelta(days=7)),
        ],
    }
    _ok(client.post(f"{base}/process", json=process), "Process's Save")
    _move_form(client, base, "open")
    # Last, so that six entries say the scenario is whole (`_existing`).
    entries = [
        [name, email, f"Semester {term}", place, str(30 * term), "Vera Sato"]
        for (name, email), place in zip(
            (operator, *_people(30, 2, but=settings.fake_auth_alt_email)),
            ("North", "South", "East"),
            strict=True,
        )
        for term in (1, 2)
    ]
    header = ["Name", "Email", "Title", "Residence", "Hours served", "Supervisor"]
    _dossiers_csv(client, base, header, entries)
    return Made(LATER_FORM, public_id, made=True)


def _decision(
    number: int,
    label: str,
    due: datetime,
    values: tuple[str, str],
    evaluators: bool,
    email: bool = False,
) -> dict[str, object]:
    """A published outcome stage, decided by hand; it emails applicants
    where ``email`` says."""
    return {
        "name": label,
        "from": "",
        "to": "",
        "shown": True,
        "published": True,
        "form": None,
        "gates": [],
        "outcome": {
            "key": f"onew{number}",
            "label": label,
            "due": _when(due),
            "values": list(values),
            "weights": {},
            "rule": None,
            "applicants_timeline": True,
            "evaluators_timeline": evaluators,
            "applicants_email": email,
            "evaluators_email": False,
        },
    }


def results_out(client: TestClient, owner: Person, settings: IdentitySettings) -> Made:
    """Scenario 4 (segment AD7A): a closed Form with scenario 1's six people,
    then two outcomes decided for its four submitted applications. The
    *Shortlisting* is released, with a note and next steps to the second fake
    account's; the *Award*, for those shortlisted, waits to open at 09:00 a
    week from the run, and reaches evaluators too. Neither emails anyone."""
    from applydesk import cells, form_store, stages

    def released(public_id: str) -> bool:
        return cells.revision(public_id) > 0

    found = _existing(owner.id, RESULTS, released)
    if found is not None:
        return Made(RESULTS, found, made=False)
    public_id = _make(client, RESULTS)
    base = f"/operator/exercises/{public_id}"
    _panels(client, public_id, (settings.fake_auth_name, settings.fake_auth_email), start=0)
    form: dict[str, object] = {
        "revision": form_store.revision(public_id),
        "title": "Apply to the residence arts fund",
        "description": "Tell us what you would make, and for whom.",
        "cards": [
            _field("Project title", min="1", max="120", required=True),
            _field("Summary", max="2000"),
        ],
    }
    _ok(client.post(f"{base}/form", json=form), "Form's Save")
    now = datetime.now(ZoneInfo(sample_data.DEFAULT_TIMEZONE)).replace(second=0, microsecond=0)
    opens = (now + timedelta(days=7)).replace(hour=9, minute=0)
    process: dict[str, object] = {
        "revision": _revision(client.get(f"{base}/process").text),
        "who_may_apply": "open",
        "stages": [
            {
                "name": "Applications",
                "from": _when(now - OPENED),
                "to": _when(now + timedelta(hours=1)),
                "shown": True,
                "published": True,
                "form": {"receipt": False, "reminder": False},
                "gates": [],
                "outcome": None,
            },
            _decision(
                1,
                "Shortlisting",
                now + timedelta(hours=2),
                ("Shortlisted", "Not shortlisted"),
                evaluators=False,
            ),
            _decision(2, "Award", opens, ("Awarded", "Not awarded"), evaluators=True),
        ],
    }
    _ok(client.post(f"{base}/process", json=process), "Process's Save")
    _move_form(client, base, "open")
    _applications(public_id, owner, settings)
    _move_form(client, base, "closed")

    plan = stages.plan_of(public_id)
    first, second = (c.key for c in plan.columns if isinstance(c, stages.Outcome))
    rows = [r.dossier.key for r in plan.rows if r.dossier.submitted]
    decided = [
        *((row, first, "Shortlisted") for row in rows[:3]),
        *((row, first, "Not shortlisted") for row in rows[3:]),
        *((row, second, "Awarded") for row in rows[:2]),
        (rows[2], second, "Not awarded"),
    ]
    sent: dict[str, object] = {
        "revision": cells.revision(public_id),
        "cells": [{"row": r, "key": k, "value": v, "how": "hand"} for r, k, v in decided],
        "releases": [
            {"key": first, "on": True},
            {"key": second, "on": True, "opens": _when(opens)},
        ],
        "texts": [
            {
                "row": rows[0],
                "key": first,
                "note": "The panel liked how many residents your project would reach.",
                "next": "Bring a one-page budget to the Residence Office by Friday.",
            },
            {
                "row": rows[0],
                "key": second,
                "note": "Congratulations.",
                "next": "Sign the grant letter at the Residence Office.",
            },
        ],
    }
    _ok(client.post(f"{base}/dossiers/cells", json=sent), "Dossiers' Lock")
    return Made(RESULTS, public_id, made=True)


#: When scenario 5's form closes: its reminder, a week before, was due three
#: hours before the run, which the mail clock still sends. Any earlier and, in
#: the small hours, it would come before the last draft, begun at 20:00 the day
#: before, and miss it.
CLOSES_IN = timedelta(days=6, hours=21)


def emails(client: TestClient, owner: Person, settings: IdentitySettings) -> Made:
    """Scenario 5 (segment AD7B): an open Form with scenario 1's six people
    that emails a receipt, a reminder to drafts and its *Selection*, each
    written. One milestone is on the timeline, emailed to the six.
    With ``APPLYDESK_MAIL_CLOCK_SECONDS`` set they go, to nobody: a local
    run's mailer is a stand-in."""
    from applydesk import entries, form_store, workflow

    found = _existing(owner.id, EMAILS, lambda e: bool(entries.card(e).posted))
    if found is not None:
        return Made(EMAILS, found, made=False)
    public_id = _make(client, EMAILS)
    base = f"/operator/exercises/{public_id}"
    details: dict[str, object] = {
        "revision": _revision(client.get(base).text, "data-dt-revision"),
        "name": EMAILS,
        "code": "",
        "description": "",
        "blind": False,
        "contact": "study.trips@example.edu",
        "timezone": sample_data.DEFAULT_TIMEZONE,
        "expected": "",
    }
    _ok(client.post(f"{base}/details", json=details), "Details' Lock")
    form: dict[str, object] = {
        "revision": form_store.revision(public_id),
        "title": "Apply for a study trip bursary",
        "description": "Tell us where you would go, and why.",
        "cards": [_field("Trip title", min="1", max="120", required=True)],
    }
    _ok(client.post(f"{base}/form", json=form), "Form's Save")
    now = datetime.now(ZoneInfo(sample_data.DEFAULT_TIMEZONE)).replace(second=0, microsecond=0)
    process: dict[str, object] = {
        "revision": _revision(client.get(f"{base}/process").text),
        "who_may_apply": "open",
        "stages": [
            {
                "name": "Applications",
                "from": _when(now - OPENED),
                "to": _when(now + CLOSES_IN),
                "shown": True,
                "published": True,
                "form": {"receipt": True, "reminder": True},
                "gates": [],
                "outcome": None,
            },
            _decision(
                1,
                "Selection",
                now + timedelta(days=14),
                ("Awarded", "Not awarded"),
                evaluators=False,
                email=True,
            ),
        ],
    }
    _ok(client.post(f"{base}/process", json=process), "Process's Save")
    for owed in workflow.emails(public_id):
        subject, body = workflow.DEFAULT_TEMPLATES[owed.kind]
        template: dict[str, object] = {
            "item": owed.item,
            "audience": owed.audience,
            "name": owed.name,
            "subject": subject,
            "body": body,
            "version": 0,
            "revision": workflow.process_revision(public_id),
        }
        _ok(client.post(f"{base}/emails", json=template), f"Emails' Save of {owed.name}")
    _move_form(client, base, "open")
    _applications(public_id, owner, settings)
    milestone = {
        "title": "Briefing for everyone travelling",
        "text": "Briefings are held in the week after the results.",
        "day": (now + timedelta(days=21)).date().isoformat(),
        "audience": entries.EVERYONE,
        "email": "1",
        "mark": "0",
    }
    posted = client.post(f"{base}/messages/timeline", data=milestone, follow_redirects=False)
    if "tl_said=emailed" not in posted.headers.get("location", ""):
        raise LocalSeedRefused(f"The timeline's post was refused: {posted.status_code}")
    return Made(EMAILS, public_id, made=True)


def _move_form(client: TestClient, base: str, to: str) -> None:
    """Home's *Open form* or *Close form*. The route names the move it made,
    or the refusal's key (cold read)."""
    moved = _ok(
        client.post(f"{base}/form/move", data={"to": to}, follow_redirects=False),
        f"Moving the form to {to}",
    )
    if not moved.headers.get("location", "").endswith(f"form_said={to}"):
        raise LocalSeedRefused(f"The form was not {to}: {moved.headers['location']}")


#: Each scenario, in the order the seed builds them.
SCENARIOS: Sequence[Callable[[TestClient, Person, IdentitySettings], Made]] = (
    open_form,
    create_dossiers,
    later_form,
    results_out,
    emails,
)


def seed_local() -> tuple[Made, ...]:
    """Build every scenario not already there. Refused unless
    `APP_ENV=local` with fake auth on. Always the host's identity settings:
    the pages' requests resolve their identity from those, so the Owner the
    seed binds and the one its requests make are one person (Codex on
    #4279)."""
    cfg = identity_settings
    if not is_local(cfg) or not cfg.allow_fake_auth:
        raise LocalSeedRefused(
            "the scenarios need APP_ENV=local and ALLOW_FAKE_AUTH=true (ruling 74)"
        )
    found = owner(cfg)
    client = _client()
    return tuple(scenario(client, found, cfg) for scenario in SCENARIOS)
