"""tools/ci_lanes.py: which CI lanes a change needs (segments 22A, 22K)."""

from __future__ import annotations

import importlib.util
import io
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("ci_lanes", REPO / "tools" / "ci_lanes.py")
assert _spec is not None
ci_lanes = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(ci_lanes)


@pytest.mark.parametrize(
    "path",
    [
        "spec/permissions.md",
        "docs/database.md",
        "guide/archive/segment_21D_prefix_flip.md",
        "cordware/spec/host.md",
        "residentialapps/docs/residentialapps_roles.md",
        "residentialapps/guide/todo_master.md",
        "residentialapps/spec/applications.md",
        "residentialapps/README.md",
        "utilityapps/docs/email_address_checker_functional_spec_v0.1.md",
        "utilityapps/README.md",
        "tools/README.md",
        "cordware/spec/README.md",
        "cordware/docs/cordware_mobile_to_desktop.md",
        "cordware/docs/README.md",
        "CLAUDE.md",
        "README.md",
    ],
)
def test_prose_paths(path):
    assert ci_lanes.is_prose(path)


@pytest.mark.parametrize(
    "path",
    [
        "app/main.py",
        "app/web/templates/base.html",
        "tests/unit/test_doc_references.py",
        "alembic/env.py",
        ".github/workflows/ci.yml",
        "pyproject.toml",
        "tools/ci_lanes.py",
        "docs/sample_data/basic_cohort/mock_observers.csv",  # not Markdown
        "guide/theme_preview.html",
        "cordware/main.py",
        "cordware/NOTES.md",  # Markdown, but not in a prose folder or a README
        "cordware/docs/diagram.png",  # a prose folder, but not Markdown
        "app/README.md",  # ships with the app
        "app/web/static/guide/README.md",
        "alembic/README.md",
        "cordware/README.md",  # cordware/ ships
        "cordware/web/README.md",
        "residentialapps/core/README.md",  # Residential's code ships
        "utilityapps/email_check/README.md",  # so will the Utilities' code
        "utilityapps/NOTES.md",
        "tools/README.md.bak",
        "residentialapps/core/models.py",
        "app/web/static/guide/notes.md",
    ],
)
def test_other_paths_are_not_prose(path):
    assert not ci_lanes.is_prose(path)


def test_a_pull_request_touching_only_prose_is_the_prose_lane():
    assert ci_lanes.lane(["spec/lifecycle.md", "CLAUDE.md", "AGENTS.md"], "pull_request") == "prose"


@pytest.mark.parametrize(
    ("paths", "expected"),
    [
        (["spec/lifecycle.md", "app/main.py"], "rrw"),
        (["alembic/versions/x.py", "tests/unit/test_x.py"], "rrw"),
        (["applydesk/gate.py", "applydesk/spec/gate.md"], "applydesk"),
        (["applydesk/tests/test_gate.py"], "applydesk"),
        (["utilityapps/templates/mail_poc/page.html", "guide/todo_master.md"], "utilities"),
        (["utilityapps/alembic/versions/u5a1_mail_poc.py"], "utilities"),
    ],
)
def test_one_package_and_prose_is_that_packages_lane(paths, expected):
    assert ci_lanes.lane(paths, "pull_request") == expected


@pytest.mark.parametrize(
    "paths",
    [
        ["cordware/main.py"],  # the host: every package mounts on it
        ["cordware/tests/test_host.py"],
        ["applydesk/gate.py", "utilityapps/main.py"],
        ["app/main.py", "applydesk/gate.py"],
        ["utilityapps/main.py", "residentialapps/core/models.py"],
        ["app/main.py", "tools/ci_lanes.py"],
        ["utilityapps/main.py", "pyproject.toml"],
        ["applydesk/gate.py", ".github/workflows/ci.yml"],
        ["requirements.txt"],
    ],
)
def test_the_host_shared_files_or_two_packages_are_full(paths):
    assert ci_lanes.lane(paths, "pull_request") == "full"


@pytest.mark.parametrize(
    "paths",
    [
        ["residentialapps/residentialops/main.py"],
        ["residentialapps/tests/test_mounts.py", "residentialapps/spec/applications.md"],
        ["residentialapps/supportlogs/routes_health.py", "guide/todo_master.md"],
        ["residentialapps/core/README.md"],  # shipped, so not prose
    ],
)
def test_only_prose_and_residential_is_the_residential_lane(paths):
    assert ci_lanes.lane(paths, "pull_request") == "residential"


@pytest.mark.parametrize(
    "outside",
    [
        "cordware/main.py",
        "pyproject.toml",
        "app/main.py",
        ".github/workflows/ci.yml",
        "tools/ci_lanes.py",
    ],
)
def test_residential_with_anything_shared_is_full(outside):
    assert (
        ci_lanes.lane(["residentialapps/residentialops/main.py", outside], "pull_request") == "full"
    )


@pytest.mark.parametrize("path", ["residentialapps_notes.py", "applydesk.py", "apps/x.py"])
def test_a_path_merely_named_like_a_package_is_not(path):
    assert ci_lanes.lane([path], "pull_request") == "full"


@pytest.mark.parametrize("event", ["push", "workflow_dispatch", "merge_group", ""])
def test_any_event_but_a_pull_request_is_full(event):
    assert ci_lanes.lane(["spec/lifecycle.md"], event) == "full"
    assert ci_lanes.lane(["residentialapps/residentialops/main.py"], event) == "full"
    assert ci_lanes.lane(["utilityapps/main.py"], event) == "full"


def test_the_residential_lane_runs_residential_host_and_prose_tests(capsys):
    assert ci_lanes.main(["--residential-tests"]) == 0
    targets = capsys.readouterr().out.split()
    assert targets[:2] == ["residentialapps/tests", "cordware/tests"]
    assert all(_runs(t, targets) for t in ci_lanes.PROSE_TESTS)
    for entry in targets:
        assert (REPO / entry).exists(), entry


def _runs(target, targets):
    """Whether a target runs: listed, or inside a folder that is."""
    return any(target == t or target.startswith(t + "/") for t in targets)


@pytest.mark.parametrize("name", ["residential", "applydesk", "utilities", "rrw"])
def test_a_package_lane_runs_its_own_the_hosts_and_the_prose_tests(name):
    targets = ci_lanes.lane_tests(name)
    own = ci_lanes.PACKAGES[name][2]
    assert targets[:2] == [own, "cordware/tests"]
    assert all(_runs(t, targets) for t in ci_lanes.PROSE_TESTS)
    for entry in targets:
        assert (REPO / entry).exists(), entry


@pytest.mark.parametrize("name", ["prose", "residential", "applydesk", "utilities", "rrw", "full"])
def test_a_lane_names_each_target_once(name):
    targets = ci_lanes.lane_tests(name)
    assert len(targets) == len(set(targets))
    assert not [t for t in targets if _runs(t, [o for o in targets if o != t])]


def test_the_full_lane_runs_every_testpath():
    source = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    block = re.search(r"testpaths = \[(.*?)\]", source, re.S)
    assert block, "testpaths not found in pyproject.toml"
    assert set(re.findall(r'"([^"]+)"', block.group(1))) == set(ci_lanes.lane_tests("full"))


@pytest.mark.parametrize("name", ["residential", "applydesk", "utilities", "rrw"])
def test_a_package_lane_runs_every_test_that_imports_it(name):
    """Derived, not listed: any test file outside the package's own tests
    that imports it runs in its lane, so a new handoff test cannot be
    left out (segment 22K)."""
    _folder, module, own = ci_lanes.PACKAGES[name]
    imports = re.compile(rf"^\s*(?:from|import)\s+{module}(?:\.|\s|$)", re.M)
    targets = ci_lanes.lane_tests(name)
    for root in ci_lanes.TEST_ROOTS:
        for path in (REPO / root).rglob("*.py"):
            rel = path.relative_to(REPO).as_posix()
            if imports.search(path.read_text(encoding="utf-8")):
                assert _runs(rel, targets), f"{rel} imports {module}; the {name} lane skips it"


def test_the_handoff_tests_follow_applydesk_and_utilities():
    """What the derivation finds today (2026-12-05): RRW's handoff tests
    import the linked apps, and Apply Desk's style parity reads RRW's
    base.html without importing app, so the rrw lane runs it."""
    assert "tests/integration/test_handoffs.py" in ci_lanes.dependents("applydesk")
    assert "tests/integration/test_linked_mode.py" in ci_lanes.dependents("utilities")
    assert "applydesk/tests/test_style_parity.py" in ci_lanes.lane_tests("rrw")


@pytest.mark.parametrize(
    "line",
    [
        'RRW = ROOT / "app" / "web" / "templates" / "base.html"',
        "css = (REPO / 'app').rglob('*.css')",
        'Path("app/web/templates/base.html")',
        "from app.services import audit",
        "import app",
    ],
)
def test_a_path_into_a_package_or_an_import_marks_a_dependent(line):
    assert ci_lanes.depends_on("app").search(line)


@pytest.mark.parametrize(
    "line",
    [
        'return {"app": name}',
        'logger="app",',
        'review_session.linked_app = "applydesk"',
        '"application/json"',
        "# from app import x is a comment, not an import",
    ],
)
def test_a_slug_or_a_name_alone_does_not(line):
    assert not ci_lanes.depends_on("app").search(line)


def test_a_new_importer_joins_its_lane(tmp_path):
    (tmp_path / "tests" / "integration").mkdir(parents=True)
    (tmp_path / "tests" / "integration" / "test_new.py").write_text(
        "from utilityapps.mail_poc import service\n"
    )
    (tmp_path / "tests" / "integration" / "test_other.py").write_text(
        "import utilityapps_like\n# from utilityapps import x\n"
    )
    assert ci_lanes.dependents("utilities", tmp_path) == ["tests/integration/test_new.py"]


def test_the_cli_prints_the_lanes_tests(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("utilityapps/main.py\nguide/todo_master.md\n"))
    assert ci_lanes.main(["--event", "pull_request", "--tests"]) == 0
    out, err = capsys.readouterr()
    assert err == "lane=utilities\n"
    assert out.split() == ci_lanes.lane_tests("utilities")


def test_the_cli_prints_every_test_when_full(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("cordware/main.py\n"))
    assert ci_lanes.main(["--event", "pull_request", "--tests"]) == 0
    out, err = capsys.readouterr()
    assert err == "lane=full\n"
    assert out.split() == list(ci_lanes.TEST_ROOTS)


@pytest.mark.parametrize("paths", [[], [""], ["   "]])
def test_an_empty_change_is_full(paths):
    assert ci_lanes.lane(paths, "pull_request") == "full"


def test_the_cli_prints_the_lane(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("docs/database.md\nguide/todo_master.md\n"))
    assert ci_lanes.main(["--event", "pull_request"]) == 0
    assert capsys.readouterr().out == "lane=prose\n"


def test_the_cli_fails_toward_full(monkeypatch, capsys):
    def broken(*_args):
        raise RuntimeError("boom")

    monkeypatch.setattr(ci_lanes, "lane", broken)
    monkeypatch.setattr("sys.stdin", io.StringIO("docs/database.md\n"))
    assert ci_lanes.main(["--event", "pull_request"]) == 0
    assert capsys.readouterr().out == "lane=full\n"


def test_the_prose_lane_runs_every_test_that_reads_prose():
    """Derived, not listed by hand: a test file outside tests/unit/ naming a
    prose path must run in the prose lane or be ruled not to read prose."""
    readers = set(ci_lanes.prose_reading_tests())
    assert readers, "the scan found nothing; its pattern no longer matches the tree"
    undecided = readers - set(ci_lanes.PROSE_TESTS) - set(ci_lanes.NOT_PROSE_READERS)
    assert not undecided, f"add to PROSE_TESTS or NOT_PROSE_READERS: {sorted(undecided)}"


def test_every_top_level_folder_is_classified():
    """A new top-level folder, such as a new Cordware app, is a decision:
    an app goes in APP_DIRS (its prose folders and README become prose),
    anything else in OTHER_DIRS. Unclassified, its Markdown would run the
    full lane without anyone having chosen that."""
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    folders = {p.split("/", 1)[0] + "/" for p in tracked if "/" in p}
    known = set(ci_lanes.SHIPPED_DIRS) | set(ci_lanes.OTHER_DIRS)
    assert folders - known == set(), "classify these in tools/ci_lanes.py"


def test_every_registered_app_is_an_app_dir():
    """An app the host registers (`cordware/main.py`), other than RRW's
    own `app`, lives in an APP_DIRS folder."""
    source = (REPO / "cordware" / "main.py").read_text(encoding="utf-8")
    packages = set(re.findall(r'factory="([A-Za-z0-9_]+)\.', source)) - {"app"}
    assert packages, "no factory found; the pattern no longer matches cordware/main.py"
    assert {p + "/" for p in packages} <= set(ci_lanes.APP_DIRS)


def test_every_ruled_non_reader_still_matches():
    """A stale entry would hide the next real reader in that file."""
    readers = set(ci_lanes.prose_reading_tests())
    assert set(ci_lanes.NOT_PROSE_READERS) <= readers


@pytest.mark.parametrize(
    "source",
    [
        'REPO / "docs/quickstart.md"',
        'ROOT / "residentialapps/README.md"',
        'Path("guide/README.md")',
        "REPO / 'docs'",
        'HERE.parent.parent / "spec"',
        'open("CLAUDE.md")',
        'Path("cordware/spec/host.md")',
        'ROOT / "residentialapps/spec/architecture.md"',
        'REPO / "tools/README.md"',
    ],
)
def test_the_scan_sees_each_way_of_naming_prose(source):
    assert ci_lanes.PROSE_LITERAL.search(source)


@pytest.mark.parametrize(
    "source", ['Path("app/web/static/x.png")', '"operator/settings"', '"specimen"']
)
def test_the_scan_ignores_other_literals(source):
    assert not ci_lanes.PROSE_LITERAL.search(source)


def test_every_listed_prose_test_exists():
    for entry in ci_lanes.PROSE_TESTS:
        assert (REPO / entry).exists(), entry


def test_a_file_moved_into_a_prose_folder_is_full(tmp_path):
    """The workflows' diff lists both sides of a rename, so a non-prose file
    moved under guide/ is classified by its old path too."""
    import subprocess

    def git(*args):
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=tmp_path,
            check=True,
            capture_output=True,
            text=True,
        ).stdout

    git("init", "-q")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "notes.md").write_text("a tool's notes\n" * 20)
    git("add", "-A")
    git("commit", "-q", "-m", "base")
    (tmp_path / "guide").mkdir()
    git("mv", "tools/notes.md", "guide/notes.md")
    git("commit", "-q", "-m", "move")
    changed = git("diff", "--name-only", "--no-renames", "HEAD^1", "HEAD").splitlines()
    assert sorted(changed) == ["guide/notes.md", "tools/notes.md"]
    assert ci_lanes.lane(changed, "pull_request") == "full"


@pytest.mark.parametrize("name", ["prose", "residential", "applydesk", "utilities", "rrw", "full"])
def test_the_cli_prints_a_named_lanes_tests(monkeypatch, capsys, name):
    """The workflows' lane jobs ask by name; stdin is not read."""
    monkeypatch.setattr("sys.stdin", io.StringIO("cordware/main.py\n"))
    assert ci_lanes.main(["--lane", name, "--tests"]) == 0
    assert capsys.readouterr().out.split() == ci_lanes.lane_tests(name)


def test_every_lane_a_workflow_names_is_one_the_classifier_prints():
    """A lane named in a workflow's `if:` that the classifier never prints
    would leave that job dead (segment 22K)."""
    for workflow in ("ci.yml", "ci-postgres.yml"):
        text = (REPO / ".github" / "workflows" / workflow).read_text(encoding="utf-8")
        named = set(re.findall(r"needs\.changes\.outputs\.lane [!=]= '([a-z]+)'", text))
        assert named, f"{workflow} names no lane"
        assert named <= {*ci_lanes.LANES, "full"}, workflow
