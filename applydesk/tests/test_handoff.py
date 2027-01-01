"""The bundle a gate would be sent to Review Robin with (segment AD1M
rung 3, `applydesk/handoff.py`). Review Robin's own handoff route takes
these files in `tests/integration/test_handoffs.py`
(`test_an_apply_desk_gate_s_bundle_arrives_set_up`)."""

from __future__ import annotations

import csv
import dataclasses
import io
import re

import pytest
from fastapi.testclient import TestClient

from applydesk import handoff, rr_store, sample_data, stages, workflow
from applydesk.tests import _rr
from applydesk.tests._host import host_with

EX = "wa9juxbc2t"
BASE = f"/applydesk/operator/exercises/{EX}/evaluations"


@pytest.fixture
def client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0])


def _gate(exercise_id: str, number: int) -> tuple[sample_data.Exercise, stages.Gate]:
    exercise = next(e for e in sample_data.EXERCISES if e.public_id == exercise_id)
    gate = stages.gate_numbered(stages.plan_of(exercise_id), number)
    assert gate is not None
    return exercise, gate


def _rows(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text)))


def _bundle(exercise_id: str, number: int) -> handoff.Bundle:
    exercise, gate = _gate(exercise_id, number)
    return handoff.bundle(exercise, gate, lambda app: f"https://ad.invalid/d/{app.public_id}")


def test_the_files_carry_review_robin_s_columns() -> None:
    sent = _bundle(EX, 3)
    assert list(_rows(sent.files["reviewers"])[0]) == ["ReviewerName", "ReviewerEmail"]
    assert list(_rows(sent.files["reviewees"])[0]) == [
        "RevieweeName",
        "RevieweeEmail",
        "ProfileLink",
    ]
    assert list(_rows(sent.files["relationships"])[0]) == [
        "ReviewerEmail",
        "RevieweeEmail",
        "PairContextTag1.Apply-Desk-Link",
    ]
    assert sent.files["settings"].startswith("field,value,data_type\r\n")
    assert (sent.name, sent.code) == (
        "Recruitment and Selection of Residential Assistants — Interviews",
        f"{EX}-g3",
    )


def test_each_pair_and_person_is_the_gate_s() -> None:
    _, gate = _gate(EX, 3)
    rows, _ = stages.assignments(EX, gate)
    pairs = [p for p in stages.pairs_of(rows) if p.email]
    sent = _bundle(EX, 3)
    reviewers = _rows(sent.files["reviewers"])
    assert len(reviewers) == len({p.email for p in pairs})  # each evaluator once
    links = _rows(sent.files["relationships"])
    assert [(r["ReviewerEmail"], r["RevieweeEmail"]) for r in links] == [
        (p.email, p.of.dossier.key) for p in pairs
    ]
    assert all(r["PairContextTag1.Apply-Desk-Link"] == p.source for r, p in zip(links, pairs))
    reviewees = _rows(sent.files["reviewees"])
    assert [r["RevieweeEmail"] for r in reviewees] == [a.dossier.key for a in rows]
    assert reviewees[0]["ProfileLink"] == f"https://ad.invalid/d/{rows[0].dossier.public_id}"
    assert reviewees[0]["RevieweeName"] == rows[0].dossier.name


@pytest.mark.parametrize(("exercise_id", "number"), [(EX, 2), ("k7mfr3pq8z", 1)])
def test_a_confidential_gate_sends_no_name_or_application_id(exercise_id: str, number: int) -> None:
    """Rulings 42 and 43: the Dossier ID as the key, the name redacted,
    on a confidential gate (wa9's Gate 2) and a blind exercise (k7)."""
    exercise, gate = _gate(exercise_id, number)
    assert handoff.confidential(exercise, gate)
    rows, _ = stages.assignments(exercise_id, gate)
    sent = _bundle(exercise_id, number)
    every = "".join(sent.files.values())
    for a in rows:
        assert a.dossier.key not in every
        assert a.dossier.name not in every
    reviewees = _rows(sent.files["reviewees"])
    assert {r["RevieweeName"] for r in reviewees} == {handoff.REDACTED}
    assert [r["RevieweeEmail"] for r in reviewees] == [a.dossier.public_id for a in rows]


def test_the_settings_carry_the_gate_s_card() -> None:
    exercise, gate = _gate(EX, 3)
    settings = {r["field"]: r["value"] for r in _rows(_bundle(EX, 3).files["settings"])}
    assert settings["session.description"] == gate.description
    assert settings["session.help_contact"] == sample_data.help_contact(exercise)
    assert settings["session.display_timezone"] == "Asia/Singapore"
    assert settings["session.scheduled_activate_at"].endswith("+08:00")
    assert settings["session.deadline"].endswith("+08:00")
    assert settings["session_tags[1].tag"] == "applydesk"
    assert settings["instruments[1].name"] == gate.label
    for m, f in enumerate(stages.fields_of(gate), start=1):
        at = f"instruments[1].response_fields[{m}]"
        assert settings[f"{at}.field_key"] == f.key
        assert settings[f"{at}.required"] == ("true" if f.required else "false")
    # Never observers, release, rules or layouts.
    assert not any(
        k.startswith(("observers", "rule_sets", "session.responses_release")) for k in settings
    )


def test_a_gate_listing_no_fields_sends_one_per_result() -> None:
    """Codex on #4018: the blind exercise's Gate 1 lists no response
    fields and reads one per result, as Process shows; its instrument
    must carry that Score field, not none."""
    # Its stored timeline (segment AD2H) records the one per result as its
    # own field; the instrument carries it either way.
    sent = _bundle("k7mfr3pq8z", 1)
    settings = {r["field"]: r["value"] for r in _rows(sent.files["settings"])}
    assert settings["instruments[1].response_fields[1].label"] == "Score"
    assert settings["instruments[1].response_fields[1].data_type"] == "Integer"
    assert (
        settings["instruments[1].response_fields[1].min"],
        settings["instruments[1].response_fields[1].max"],
    ) == ("1", "5")
    assert sent.fields == 1


def test_a_tag_never_holds_a_comma() -> None:
    _, gate = _gate(EX, 3)
    rows, _ = stages.assignments(EX, gate)
    pair = stages.Pair(rows[0], "Ann", "ann@example.edu", "Panel, A")
    text = handoff.relationships_csv((pair,), False)
    assert _rows(text)[0]["PairContextTag1.Apply-Desk-Link"] == "Panel A"


def test_the_digest_follows_the_files() -> None:
    sent = _bundle(EX, 3)
    assert sent.digest() == _bundle(EX, 3).digest()
    changed = handoff.Bundle(sent.name, sent.code, {**sent.files, "settings": ""})
    assert changed.digest() != sent.digest()


def test_each_file_downloads_under_its_code(client: TestClient) -> None:
    reply = client.get(f"{BASE}/g3/relationships.csv")
    assert reply.status_code == 200
    assert reply.headers["content-type"].startswith("text/csv")
    assert f'filename="{EX}-g3_relationships.csv"' in reply.headers["content-disposition"]
    reviewees = _rows(client.get(f"{BASE}/g3/reviewees.csv").text)
    assert reviewees[0]["ProfileLink"].startswith("http://testserver/applydesk/me/exercises/")
    assert client.get(f"{BASE}/g3/observers.csv").status_code == 404
    assert client.get(f"{BASE}/g9/reviewers.csv").status_code == 404


def test_a_download_is_guarded_and_the_handoff_is_not(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cell a spreadsheet would run gets an apostrophe in the file a
    person downloads; the bundle sent to Review Robin keeps its bytes, the
    import contract (findings 2026-11-20 S12, ruled 2026-11-20)."""
    from starlette.requests import Request

    from applydesk import routes_operator

    real = routes_operator._bundle

    def tainted(
        request: Request, exercise: sample_data.Exercise, gate: stages.Gate
    ) -> handoff.Bundle:
        sent = real(request, exercise, gate)
        files = dict(sent.files)
        files["reviewers"] = files["reviewers"].replace("\r\n", '\r\n=HYPERLINK("x"),', 1)
        return dataclasses.replace(sent, files=files)

    monkeypatch.setattr(routes_operator, "_bundle", tainted)
    down = client.get(f"{BASE}/g3/reviewers.csv").text
    assert "'=HYPERLINK" in down and "\n=HYPERLINK" not in down
    # What Review Robin is sent stays unguarded: the page's digest, which
    # *Changed since sent* compares, is the raw files'.
    raw: list[handoff.Bundle] = []

    def keep(request: Request, exercise: sample_data.Exercise, gate: stages.Gate) -> handoff.Bundle:
        raw.append(tainted(request, exercise, gate))
        return raw[-1]

    monkeypatch.setattr(routes_operator, "_bundle", keep)
    page = client.get(f"{BASE}/g3").text
    assert "=HYPERLINK" in raw[-1].files["reviewers"]
    assert raw[-1].digest() in page


def test_guarded_marks_a_formula_and_leaves_a_number() -> None:
    from applydesk import extract

    assert extract.guarded('a,b\r\n=1+1,-5\r\n@x,"q,r"\r\n') == (
        "a,b\r\n'=1+1,-5\r\n'@x,\"q,r\"\r\n"
    )


def test_the_card_counts_and_offers_each_file(client: TestClient) -> None:
    page = client.get(f"{BASE}/g3").text
    card = page.split('id="ev-rr"')[1].split("</section>")[0]
    sent = _bundle(EX, 3)
    assert f"{sent.rows('reviewers')} evaluators, by name and email" in card
    assert f"{sent.rows('reviewees')} dossiers, each with its" in card
    assert f"{sent.rows('relationships')} pairs, each tagged" in card
    for kind in handoff.KINDS:
        assert f'href="{BASE}/g3/{kind}.csv" download data-rr-file="{kind}"' in card


def test_the_sample_shows_each_later_link_state(client: TestClient) -> None:
    """The second exercise's gates (author, 2026-11-19): one under way,
    one closed in Review Robin but not pulled (ruling 57), one detached."""
    base = "/applydesk/operator/exercises/k7mfr3pq8z/evaluations"
    table = client.get(base).text
    states = re.findall(r"data-gate-state>([^<]+)<", table)
    assert states == ["Sent", "Closed", "Detached"]
    lines = {
        2: "Linked; its session has closed, its results not yet pulled",
        3: "Detached: unlinked in Review Robin; mark it concluded, or set up a new session",
    }
    for n, line in lines.items():
        card = client.get(f"{base}/g{n}").text.split('id="ev-rr"')[1]
        assert f"<dd data-rr-link>{line}</dd>" in card
    # Both opened: their pairs are Review Robin's, as an open session's.
    assert workflow.gate_opened("Closed", "") and workflow.gate_opened("Detached", "")
    assert workflow.gate_sent("k7mfr3pq8z", "g2")[0] == "Closed"


def test_progress_is_what_the_last_pull_stored() -> None:
    """Segment AD2T: each evaluator's progress is the stored pull's,
    matched by email whatever its case; one it did not report has none
    done, and a gate not opened shows its line empty."""
    k7 = "k7mfr3pq8z"
    kept = rr_store.kept(k7, "g1")
    assert kept.state == "opened" and kept.done
    email, done = next(iter(kept.done.items()))
    people = (("Ann", email.upper(), 99), ("Ben", "nobody@example.org", 2))
    assert workflow.progress_of(k7, "g1", people) == (
        ("Ann", email.upper(), 99, done),
        ("Ben", "nobody@example.org", 2, 0),
    )
    assert workflow.gate_sent(k7, "g1") == ("Sent", f"{kept.reviewed:,} of {kept.pairs:,} reviewed")
    _rr.put(k7, "g1", "sent", 0)
    assert workflow.gate_sent(k7, "g1") == ("Sent", "")
    assert not workflow.gate_opened(*workflow.gate_sent(k7, "g1"))
    _rr.put(k7, "g1", "")
    assert workflow.gate_sent(k7, "g1") == ("Not sent", "")
    assert [p[3] for p in workflow.progress_of(k7, "g1", people)] == [0, 0]


def test_the_card_s_data_names_review_robin_s_handoffs(client: TestClient) -> None:
    page = client.get("/applydesk/operator/exercises/k7mfr3pq8z/evaluations/g1").text
    data = page.split('<script type="application/json" id="rr-data">')[1].split("</script>")[0]
    assert '"rrHandoffs": "/reviewrobin/operator/handoffs/"' in data
    assert '"opened": true' in data and '"state": "Sent"' in data


def test_every_gate_page_has_its_card(client: TestClient) -> None:
    """The plan's Definition of done: the card on every gate page."""
    for exercise in sample_data.EXERCISES:
        if exercise.state == "Draft":
            continue
        for gate in stages.plan_of(exercise.public_id).columns:
            if not isinstance(gate, stages.Gate):
                continue
            path = f"/applydesk/operator/exercises/{exercise.public_id}/evaluations/{gate.key}"
            page = client.get(path).text
            card = page.split('id="ev-rr"')[1].split("</section>")[0]
            for part in (
                "data-rr-name",
                "data-rr-code",
                "data-rr-link",
                "data-rr-last",
                "data-rr-files",
            ):
                assert part in card, (path, part)
            for act in ("send", "resend", "pull", "invite", "remind"):
                assert f'data-rr-act="{act}"' in card, (path, act)


def test_process_shows_a_closed_gate_as_under_way(client: TestClient) -> None:
    page = client.get("/applydesk/operator/exercises/k7mfr3pq8z/process").text
    assert '<span class="chip chip-bad" data-pi-state>Closed</span>' in page
    assert '<span class="chip chip-mute" data-pi-state>Detached</span>' in page


def test_the_emails_side_card_lists_only_tags_an_email_takes() -> None:
    """The cold read: a tag no email on the page can take is not offered."""
    owed = workflow.emails("wa9juxbc2t")
    receipt_only = tuple(e for e in owed if e.kind == "receipt")
    rows = workflow.tag_rows(receipt_only)
    assert [r[0] for r in rows] == list(workflow.EMAIL_FIELDS["receipt"])
    assert all(r[2] == ("Receipt",) for r in rows)
    every = owed + workflow.usual_emails("wa9juxbc2t")
    assert {r[0] for r in workflow.tag_rows(every)} == set(workflow.TAG_HELP)
