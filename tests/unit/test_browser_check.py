"""``tools/browser_check.py``: what keeps a browser-check run harmless, and
how it counts. Starting the app and Chromium is the run itself, not tested."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import browser_check  # noqa: E402
from browser_check import BLOCKED, DIFFERS, PASS, PERSON, CannotRun, Step  # noqa: E402


@pytest.fixture(autouse=True)
def _no_steps() -> Iterator[None]:
    browser_check.STEPS.clear()
    yield
    browser_check.STEPS.clear()


def _step(number: int = 1) -> Step:
    return Step(number, "A step", cast("browser_check.Page", None), "", Path())


def test_the_app_gets_none_of_this_shells_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://somewhere/real")
    monkeypatch.setenv("APPLYDESK_DATABASE_URL", "postgresql://somewhere/real")
    for name in ("CORDWARE_ANY_SECRET", "SMTP_ENCRYPTION_KEY"):  # no key, no mail account
        monkeypatch.setenv(name, "x")
    env = browser_check.environment(browser_check.sqlite_urls(tmp_path))
    assert "real" not in "".join(env.values()) and not {
        "CORDWARE_ANY_SECRET",
        "SMTP_ENCRYPTION_KEY",
    } & set(env)
    assert all(
        env[name] == f"sqlite:///{tmp_path / f}" for name, f in browser_check.DATABASES.items()
    )
    assert env["HTTPS_PROXY"] == env["https_proxy"] == browser_check.CLOSED


def test_a_run_never_writes_in_the_repository_or_over_a_folder(tmp_path: Path) -> None:
    with pytest.raises(CannotRun, match="outside the repository"):
        browser_check.prepare(REPO / "run")
    (tmp_path / "kept").write_text("x")
    with pytest.raises(CannotRun, match="not an empty folder"):
        browser_check.prepare(tmp_path)
    assert (browser_check.prepare(tmp_path / "new") / "shots").is_dir()


def test_a_step_that_checked_nothing_does_not_pass() -> None:
    assert _step().result == BLOCKED
    passed = _step()
    passed.ok("shown", True)
    assert passed.result == PASS
    passed.needs_person("the look of it")
    assert passed.result == PERSON
    passed.ok("gone", False, "still there")
    assert passed.result == DIFFERS
    raised = _step()
    raised.ok("shown", True)
    raised.error = "TimeoutError"
    assert raised.result == BLOCKED


def test_a_locator_or_an_uncalled_method_is_not_a_check() -> None:
    """Both are always true, so a step would pass on a page without them."""
    with pytest.raises(TypeError, match="not True or False"):
        _step().ok("visible", cast(bool, "text".isalpha))


def test_a_script_error_or_another_host_is_a_difference() -> None:
    for name in ("script_errors", "outside", "conventions"):
        one = _step()
        one.ok("shown", True)
        getattr(one, name).append("x")
        assert one.result == DIFFERS


def test_a_broken_convention_is_told_apart_from_the_steps_own_checks(tmp_path: Path) -> None:
    one = _step()
    one.base = "http://127.0.0.1:1"
    one.ok("shown", True)
    for address in ("/grants#top", "/grants", "/awards"):
        one.broke(["Close is live before Unlock"], one.base + address)
    assert one.conventions == [
        "Close is live before Unlock (/grants)",
        "Close is live before Unlock (/awards)",
    ]
    assert not browser_check.report([one], 1, tmp_path, "SQLite 3")
    (row,) = json.loads((tmp_path / "results.json").read_text())
    assert row["result"] == DIFFERS
    assert row["notes"] == [f"breaks a convention: {one}" for one in one.conventions]


def test_a_step_with_no_function_is_reported_and_fails_the_run(tmp_path: Path) -> None:
    one = _step(1)
    one.ok("shown", True)
    assert browser_check.report([one], 1, tmp_path, "SQLite 3")
    one.dialogs.append("Delete it?")
    assert not browser_check.report([one], 2, tmp_path, "SQLite 3")
    kept = json.loads((tmp_path / "results.json").read_text())
    assert [row["result"] for row in kept] == ["pass", "not run"]
    results = (tmp_path / "results.md").read_text()
    assert "browser prompt: Delete it?" in results and "On SQLite 3." in results


def test_the_sheet_has_every_step_and_puts_what_needs_the_author_first(tmp_path: Path) -> None:
    (tmp_path / "x.jpg").write_bytes(b"picture")
    fine, wrong = _step(1), _step(2)
    fine.ok("shown", True)
    fine.expected = "It is <listed>"
    fine.pictures.append(browser_check.Picture("Before", tmp_path / "x.jpg", before=True))
    fine.pages.append(
        browser_check.View(
            "The Lobby", 1, [browser_check.Picture("Phone, dark", tmp_path / "x.jpg")]
        )
    )
    wrong.ok("closed", False, "still open")
    wrong.dialogs.append("Close it?")
    browser_check.report([fine, wrong], 3, tmp_path, "SQLite 3")
    sheet = (tmp_path / "sheet.html").read_text()
    first, *steps = sheet.split("<section>")
    assert "Step 2 differs: closed (saw: still open)" in first and "Step 3 not run" in first
    assert "No before picture: step 2<" in first and "Step 1" not in first
    assert "No after picture: step 2<" in first  # step 1 has a page of its own
    assert [_headings(part) for part in steps] == [
        ["1. Before"],
        ["2. The Lobby. Phone, dark"],
        ["3. No picture"],
        ["4. Not run"],
    ]
    assert "It is &lt;listed&gt;" in steps[0] and "data:image/jpeg;base64," in steps[0]
    assert "<blockquote>Close it?</blockquote>" in steps[2]


class _Page:
    """Enough of a Playwright page for `views`, answering ``status``."""

    url = "http://app/x"

    def __init__(self, status: int) -> None:
        self.status, self.ok = status, status < 400
        self.width = 1280
        self.widths_pictured: list[int] = []
        self.breaks: list[str] = []

    def set_viewport_size(self, size: dict[str, int]) -> None:
        self.width = size["width"]

    def evaluate(self, script: str, _given: object = None) -> object:
        if script == browser_check.page_conventions.CONVENTIONS:
            return list(self.breaks)
        return 0 if "scrollWidth" in script else [0, 0]

    def goto(self, _address: str) -> None: ...

    def reload(self, wait_until: str) -> _Page:
        return self

    def wait_for_timeout(self, _ms: int) -> None: ...

    def screenshot(self, path: Path, **_how: object) -> None:
        self.widths_pictured.append(self.width)
        path.write_bytes(b"picture")


def test_a_page_that_does_not_load_again_is_not_pictured_as_fine(tmp_path: Path) -> None:
    page = _Page(404)
    one = Step(1, "A step", cast("browser_check.Page", page), "", tmp_path)
    with pytest.raises(RuntimeError, match="answered 404"):
        one.views("The Lobby", "The row")
    assert not one.pages[0].pictures


def test_what_only_a_view_opens_is_asked_what_it_breaks(tmp_path: Path) -> None:
    page = _Page(200)
    one = Step(1, "A step", cast("browser_check.Page", page), "http://app", tmp_path)
    one.ok("shown", True)

    def ready() -> None:
        page.breaks = ["Delete is live before its tick"]

    one.views("The Lobby", "The row", ready)
    assert one.conventions == ["Delete is live before its tick (/x)"]
    assert one.result == DIFFERS


def test_a_view_that_fails_is_pictured_as_it_failed_and_the_page_put_back(tmp_path: Path) -> None:
    page = _Page(200)
    one = Step(1, "A step", cast("browser_check.Page", page), "", tmp_path)

    def ready() -> None:
        if page.width != 1280:
            raise ValueError("no Unlock here")

    with pytest.raises(ValueError, match="no Unlock here"):
        one.views("The Lobby", "The row", ready)
    one.stopped()  # as `drive` does: already pictured
    assert [picture.caption for picture in one.pictures] == ["When it stopped"]
    assert page.widths_pictured == [1280, 390] and page.width == 1280
    with pytest.raises(ValueError, match="two views called The Lobby"):
        one.views("The Lobby", "The row")


def test_the_same_note_is_given_once_with_its_count(tmp_path: Path) -> None:
    one = _step()
    one.ok("browser prompt: shown", False)
    one.script_errors += ["boom", "boom", "bang"]
    browser_check.report([one], 1, tmp_path, "SQLite 3")
    notes = json.loads((tmp_path / "results.json").read_text())[0]["notes"]
    assert notes[1:] == ["script error: boom (2 times)", "script error: bang"]
    assert "browser prompt: shown" in (tmp_path / "sheet.html").read_text().split("<section>")[1]


def _sections(folder: Path) -> list[str]:
    return (folder / "sheet.html").read_text().split("<section>")[1:]


def _headings(html: str) -> list[str]:
    return re.findall(r"<h2>(\d.*?)</h2>", html)


def test_each_picture_is_its_number_what_to_look_for_the_picture_and_a_rule(
    tmp_path: Path,
) -> None:
    (tmp_path / "x.jpg").write_bytes(b"picture")
    one = _step(1)
    one.expected = "It is closed"
    one.ok("closed", True)
    one.pictures += [
        browser_check.Picture("Before", tmp_path / "x.jpg", True, look=["The button is off"]),
        browser_check.Picture("After", tmp_path / "x.jpg", look=["The row", "The count"]),
        browser_check.Picture("After: nothing said", tmp_path / "x.jpg"),
    ]
    browser_check.report([one], 1, tmp_path, "SQLite 3")
    parts = _sections(tmp_path)
    assert [_headings(part) for part in parts] == [
        ["1. Before"],
        ["2. After"],
        ["3. After: nothing said"],
    ]
    for part, look in zip(
        parts, (["The button is off"], ["The row", "The count"], ["It is closed"]), strict=True
    ):
        assert re.findall(r"<li>(.*?)</li>", part) == look
        order = [part.index(tag) for tag in ("<h2>", "Look for:", "<img", "<hr>")]
        assert order == sorted(order) and part.count("<img") == 1
    # The list's own words, once, whatever each picture says to look for.
    said = "<b>The step expects:</b> It is closed<"
    assert said in parts[0] and (tmp_path / "sheet.html").read_text().count(said) == 1
    assert "- 2. Step 1. After: x.jpg" in (tmp_path / "results.md").read_text()


def test_a_picture_with_nothing_said_of_it_is_not_left_bare(tmp_path: Path) -> None:
    (tmp_path / "x.jpg").write_bytes(b"picture")
    one, two = _step(1), _step(2)
    one.needs_person("the spacing")
    for step in (one, two):
        step.pictures.append(browser_check.Picture("After", tmp_path / "x.jpg"))
    browser_check.report([one, two], 2, tmp_path, "SQLite 3")
    looks = [re.findall(r"<li>(.*?)</li>", part) for part in _sections(tmp_path)]
    assert looks == [["the spacing"], ["A step"]]


def test_a_page_says_what_to_look_for() -> None:
    with pytest.raises(ValueError, match="say what to look for"):
        _step().views("The Lobby", "")


def test_a_page_is_shown_under_how_it_was(tmp_path: Path) -> None:
    def view(name: str, picture: bytes) -> browser_check.View:
        pictures: list[browser_check.Picture] = []
        for caption in ("Desktop, light", "Phone, light", "Desktop, dark", "Phone, dark"):
            file = tmp_path / f"{name}-{caption}-{picture.decode()}.jpg"
            file.write_bytes(picture)
            pictures.append(browser_check.Picture(caption, file))
        return browser_check.View(name, 1, pictures, {"Phone, dark": 9}, ["The new card"])

    one = _step(1)
    one.pages += [view("Lobby", b"new"), view("Fresh", b"new")]
    was = _step(1)
    was.pages.append(view("Lobby", b"old"))
    was.error = "no such button"
    browser_check.report([one], 1, tmp_path, "SQLite 3", browser_check.Earlier("abc123", [was]))
    sheet = (tmp_path / "sheet.html").read_text()
    # Straight down, each theme together, and every dark picture folded.
    shown = "".join(re.sub(r"<details>.*?</details>", "", sheet, flags=re.S))
    folded = "".join(re.findall(r"<details>.*?</details>", sheet, flags=re.S))
    assert _headings(shown) == [
        "1. Lobby. Desktop, light: before",
        "2. Lobby. Desktop, light: now",
        "3. Lobby. Phone, light: before",
        "4. Lobby. Phone, light: now",
        "9. Fresh. Desktop, light: now",
        "10. Fresh. Phone, light: now",
    ]
    assert _headings(folded) == [
        "5. Lobby. Desktop, dark: before",
        "6. Lobby. Desktop, dark: now",
        "7. Lobby. Phone, dark: before",
        "8. Lobby. Phone, dark: now",
        "11. Fresh. Desktop, dark: now",
        "12. Fresh. Phone, dark: now",
    ]
    assert sheet.count("<details>") == sheet.count("</details>") == 2
    parts = _sections(tmp_path)
    assert "How it was before the change" in parts[0] and "The new card" not in parts[0]
    assert "The new card" in parts[1] and "Nothing else has changed" in parts[1]
    assert "there is no earlier picture" in parts[8]
    # How far the page scrolls now, not how far it did.
    assert re.findall(r"Picture (\d+), [^<]*scrolls sideways by 9px", sheet) == ["8", "12"]
    # A page there after a step that stopped may be in another state.
    assert "Before is the code at abc123, where step 1 did not finish" in sheet


def test_the_earlier_code_is_the_commits_and_is_deleted(tmp_path: Path) -> None:
    with browser_check.code_at("HEAD", tmp_path / "code") as tree:
        assert (tree / "tools" / "browser_check.py").is_file() and not (tree / ".git").exists()
        env = browser_check.environment({}, tree)
        assert env["PYTHONPATH"] == str(tree)
    assert not (tmp_path / "code").exists()
    with (
        pytest.raises(CannotRun, match="--base no-such-commit"),
        browser_check.code_at("no-such-commit", tmp_path / "code"),
    ):
        pytest.fail("the run went on")


def test_pages_no_step_is_about_are_told_and_shown_as_they_were(tmp_path: Path) -> None:
    shot = tmp_path / "x.jpg"
    shot.write_bytes(b"picture")

    def surveyed(text: str) -> browser_check.page_survey.Survey:
        shape = [{"depth": 0, "name": "p", "text": text, "box": [0] * 4, "style": {}}]
        page = browser_check.page_survey.Surveyed(
            "/a", {1280: shape, 700: shape}, {1280: shot, 700: shot}
        )
        return browser_check.page_survey.Survey({"/a (A)": page})

    one = _step()
    one.ok("shown", True)
    one.pages.append(browser_check.View("The A page", 1, address="http://127.0.0.1:1/a"))
    others = browser_check.Others(surveyed("old"), surveyed("new"), [one])
    earlier = browser_check.Earlier("abc", [])
    # A difference is the author's to judge, so it fails nothing.
    assert browser_check.report([one], 1, tmp_path, "SQLite 3", earlier, others)
    told = (tmp_path / "results.md").read_text()
    assert "0 are as they were, 1 differ" in told
    assert "p “old” became “new”. On /a (A), shown above as The A page" in told
    sheet = (tmp_path / "sheet.html").read_text()
    assert sheet.index("/a (A): before") < sheet.index("/a (A): now")


def test_a_seed_draws_the_same_ids_each_time(tmp_path: Path) -> None:
    script = tmp_path / "seed.py"
    script.write_text("import secrets\nprint([secrets.choice('abcdefgh') for _ in range(30)])")
    env = browser_check.seeding({"PYTHONPATH": ""}, tmp_path)
    drawn = [
        subprocess.run([sys.executable, script], env=env, capture_output=True, text=True).stdout
        for _ in range(2)
    ]
    assert drawn[0] == drawn[1] and "a" in drawn[0]


def test_the_pages_are_compared_only_with_an_earlier_commit() -> None:
    with pytest.raises(SystemExit):
        browser_check.main(["steps.py", "--of", "1", "--out", "x", "--pages", "/"])


def test_the_sheet_reaches_nothing_outside_itself(tmp_path: Path) -> None:
    browser_check.report([_step()], 1, tmp_path, "SQLite 3")
    sheet = (tmp_path / "sheet.html").read_text()
    assert "http" not in sheet and "url(" not in sheet and "Nothing." not in sheet


def test_a_number_is_written_once() -> None:
    browser_check.step(3, "First")(lambda _s: None)
    with pytest.raises(CannotRun, match="step 3 is written twice"):
        browser_check.step(3, "Again")(lambda _s: None)


def _programs(folder: Path, **scripts: str) -> Path:
    folder.mkdir()
    for name, script in scripts.items():
        (folder / name).write_text(f"#!/bin/sh\n{script}\n")
        (folder / name).chmod(0o755)
    return folder


def test_postgres_is_only_ever_on_this_machine() -> None:
    urls = browser_check.postgres_urls(5999)
    assert urls.keys() == browser_check.DATABASES.keys() and len(set(urls.values())) == len(urls)
    assert all(
        url.startswith("postgresql+psycopg://check@127.0.0.1:5999/") for url in urls.values()
    )


def test_without_postgres_16_the_run_is_on_sqlite_and_says_so(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    older = _programs(tmp_path / "pg15", initdb='echo "initdb (PostgreSQL) 15.4"')
    monkeypatch.setattr(browser_check, "POSTGRES_BIN", tmp_path / "absent")
    monkeypatch.setenv("PATH", str(older), prepend=os.pathsep)
    with browser_check.databases(tmp_path, sqlite=False) as (urls, named):
        assert urls == browser_check.sqlite_urls(tmp_path)
        assert named.startswith("SQLite") and "no Postgres 16" in named


def test_sqlite_can_be_asked_for(tmp_path: Path) -> None:
    with browser_check.databases(tmp_path, sqlite=True) as (urls, named):
        assert urls == browser_check.sqlite_urls(tmp_path) and "asked for" in named


@pytest.mark.parametrize(
    ("pg_ctl", "why"),
    [
        ({"pg_ctl": "echo no shared memory >&2; exit 1"}, "no shared memory"),
        ({}, "pg_ctl could not run"),
    ],
)
def test_a_postgres_that_will_not_start_ends_the_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, pg_ctl: dict[str, str], why: str
) -> None:
    broken = _programs(
        tmp_path / "pg16",
        initdb='echo "initdb (PostgreSQL) 16.2"',
        **pg_ctl,
    )
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    monkeypatch.setattr(browser_check, "POSTGRES_BIN", broken)
    monkeypatch.setattr(browser_check, "_account", lambda: None)
    monkeypatch.setattr("tempfile.tempdir", str(temporary))
    with (
        pytest.raises(CannotRun, match=why),
        browser_check.databases(tmp_path, sqlite=False),
    ):
        pytest.fail("the run went on")
    assert not list(temporary.iterdir())
