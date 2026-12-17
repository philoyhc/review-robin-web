"""Which CI lanes a change needs (guide/archive/segment_22A_ci_lanes.md;
the ``residential`` lane is Residential segment 1A's, the ``applydesk``,
``utilities`` and ``rrw`` lanes segment 22K's).

Reads the changed paths, one per line, on stdin and prints ``lane=<name>``,
the line a workflow appends to ``$GITHUB_OUTPUT``.

    git diff --name-only --no-renames HEAD^1 HEAD | python3 tools/ci_lanes.py --event pull_request

A change is ``prose`` only when every path is Markdown in a prose folder
or at the root, or a README outside the shipped folders. Each Cordware app
folder beside RRW (``APP_DIRS``) brings its own ``docs/``, ``guide/`` and
``spec/`` and its top README as prose; a new top-level folder fails
``tests/unit/test_ci_lanes.py`` until it is classified here. A change
whose other paths all sit in one package takes that package's lane:
``residentialapps/`` is ``residential``, ``applydesk/`` is ``applydesk``,
``utilityapps/`` is ``utilities``, and RRW's ``app/``, ``alembic/`` and
``tests/`` are ``rrw``. The host (``cordware/``), anything shared, two
packages at once, an empty list, any event but ``pull_request``, or any
error is ``full``: the classifier fails toward running everything.

``--tests`` prints what the change's lane runs, the targets the local
pre-push gate hands to pytest:

    git diff --name-only --no-renames origin/main...HEAD \
        | python3 tools/ci_lanes.py --event pull_request --tests

``--lane <name> --tests`` prints what a named lane runs, which is how the
workflows' lane jobs, told the lane by the ``changes`` job, find their
targets. ``--prose-tests`` and ``--residential-tests`` print what those
lanes run.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# The Cordware apps developed here beside RRW, one top-level folder each.
# Each ships (Cordware's import carries it once its allowlist names it),
# but its prose folders and top README are prose. Add a new app's folder
# here when it is created: `test_every_top_level_folder_is_classified`
# fails until then, and a registered app's package must be here too.
APP_DIRS = ("applydesk/", "residentialapps/", "utilityapps/")
APP_PROSE = ("docs/", "guide/", "spec/")

PROSE_DIRS = (
    "spec/",
    "docs/",
    "guide/",
    "cordware/spec/",
    "cordware/docs/",
    *(app + sub for app in APP_DIRS for sub in APP_PROSE),
)
# A README anywhere is prose, except in what ships to the host: the deploy
# artefact and Cordware's import carry these folders. Their prose folders
# (``cordware/spec/`` and ``cordware/docs/``, each app's ``docs/``, ``guide/``
# and ``spec/``) stay prose.
README = "README.md"
PROSE_FILES = frozenset(app + README for app in APP_DIRS)
SHIPPED_DIRS = ("app/", "alembic/", "cordware/", *APP_DIRS)
# Every other top-level folder, so a new one is a decision, not a default.
OTHER_DIRS = (
    "docs/",
    "guide/",
    "spec/",
    "tests/",
    "tools/",
    ".claude/",
    ".devcontainer/",
    ".github/",
)

# What the prose lane runs: every unit test (the doc gates live there), plus
# each test file elsewhere that reads a prose path.
PROSE_TESTS = (
    "tests/unit",
    "tests/integration/test_guide_scaffold.py",
    # Who can see what holds the staff explainer's text, which an edit to
    # residentialapps/docs alone changes (2026-11-07).
    "residentialapps/tests/test_supportlogs_explainer.py",
    # The desktop-oriented pages follow the page map (2026-11-08).
    "residentialapps/tests/test_desktop_pages.py",
    # The calibration engine is checked against the rules of record, which
    # live in utilityapps/docs (segment U6, 2026-12-07).
    "utilityapps/tests/test_calibrator_engine.py",
)

# What the residential lane runs beside the prose lane's tests: Residential's
# own tests and the host's, which hold the import boundaries and mount it.
# RRW's suite and the Postgres round-trip are skipped. RRW never imports
# Residential (the boundary test), but its tests that import `cordware.main`
# build every registered factory; Residential's tests build them the same
# way, so a factory that fails to import or build fails here too. A side
# effect beyond that, such as a database hook once Residential has one
# (segment 1B), shows first on `main`, where every push runs everything.
RESIDENTIAL = "residentialapps/"
RESIDENTIAL_TESTS = ("residentialapps/tests", "cordware/tests")

# The package lanes (segment 22K): each package's folder, the module its
# code imports as, and its own tests. A lane runs its package's tests, the
# host's, the prose lane's, and every other test file that imports the
# package or reads a path in its folder (`dependents`), derived from the
# tree rather than listed, so a
# new handoff test joins its lane with no edit here. The host's own change
# is `full`: every package mounts on it.
HOST_TESTS = "cordware/tests"
PACKAGES = {
    "residential": (RESIDENTIAL, "residentialapps", "residentialapps/tests"),
    "applydesk": ("applydesk/", "applydesk", "applydesk/tests"),
    "utilities": ("utilityapps/", "utilityapps", "utilityapps/tests"),
    "rrw": ("", "app", "tests"),
}
# RRW is the one package not in a folder of its own.
RRW_DIRS = ("app/", "alembic/", "tests/")
# Every lane but `full`, as the workflows name them.
LANES = ("prose", *PACKAGES)

# Test files outside the unit tests are scanned for any string literal naming
# a prose path. Each file that matches must be in PROSE_TESTS or here, with
# the reason it reads no prose: a new match forces a decision, never a skip.
TEST_ROOTS = ("tests", "cordware/tests", *(app + "tests" for app in APP_DIRS))
NOT_PROSE_READERS = {
    "tests/browser/test_builder_branching.py": "a docstring cites a guide plan",
    "tests/integration/test_guide_screencaps.py": "reads app/web/static/guide, not guide/",
    "tests/integration/test_url_crawl.py": '"guide" is the in-app /guide URL',
    "tests/browser/test_participant_pages_phone.py": '"/guide" is the in-app Guide page',
    "applydesk/tests/test_account_menu.py": '"/guide" is Apply Desk\'s in-app Guide page',
    "residentialapps/tests/test_sample_data.py": (
        "reads the mock CSVs, not prose; the residential lane runs it"
    ),
    "residentialapps/tests/test_supportlogs.py": (
        "reads the Staff roster mock CSV, not prose; the residential lane runs it"
    ),
    "residentialapps/tests/test_supportlogs_sys_admin.py": (
        "reads the Staff roster mock CSV, not prose; the residential lane runs it"
    ),
    "residentialapps/tests/test_supportlogs_records.py": (
        "reads the terms mock CSV, not prose; the residential lane runs it"
    ),
    "residentialapps/tests/test_preview_gate.py": (
        "writes and reads a temporary preview list, not prose; the residential lane runs it"
    ),
}
PROSE_LITERAL = re.compile(
    r"""["'](?:spec|docs|guide|cordware/(?:spec|docs)|(?:"""
    + "|".join(app.rstrip("/") for app in APP_DIRS)
    + r""")/(?:docs|guide|spec|README\.md))(?:/[^"'\n]*)?["']"""
    r"""|["'][A-Za-z0-9_-]+\.md["']"""
    r"""|["'](?:[A-Za-z0-9_.-]+/)+README\.md["']"""
)


def is_prose(path: str) -> bool:
    """Whether a changed path is prose: Markdown in a prose folder or at the
    root, or a README outside what ships with the app."""
    if path in PROSE_FILES:
        return True
    if path.rsplit("/", 1)[-1] == README and not path.startswith(SHIPPED_DIRS):
        return True
    if not path.endswith(".md"):
        return False
    if "/" not in path:
        return True
    return path.startswith(PROSE_DIRS)


def package_of(path: str) -> str:
    """The package lane a non-prose path belongs to, or ``full``."""
    if path.startswith(RRW_DIRS):
        return "rrw"
    for name, (folder, _module, _tests) in PACKAGES.items():
        if folder and path.startswith(folder):
            return name
    return "full"


def lane(paths: list[str], event: str) -> str:
    """``prose`` when a pull request changes only prose; a package's lane
    when every other path is in that one package; else ``full``."""
    paths = [p.strip() for p in paths if p.strip()]
    if event != "pull_request" or not paths:
        return "full"
    packages = {package_of(p) for p in paths if not is_prose(p)}
    if not packages:
        return "prose"
    if len(packages) == 1:
        return packages.pop()
    return "full"


def depends_on(module: str) -> re.Pattern[str]:
    """What marks a test file as depending on a package: an import of it,
    or a path into its folder (``ROOT / "app" / ...``, ``"app/web/..."``),
    since a test can read a package's file without importing it, as Apply
    Desk's style parity reads RRW's ``base.html``. A slug such as
    ``linked_app = "applydesk"`` is neither."""
    name = re.escape(module)
    return re.compile(
        rf"^\s*(?:from|import)\s+{name}(?:\.|\s|$)"
        rf"|/\s*[\"']{name}[\"']|[\"']{name}[\"']\s*/|[\"']{name}/[^\"'\n]*[\"']",
        re.MULTILINE,
    )


def dependents(name: str, repo: Path = REPO) -> list[str]:
    """Test files outside a package's own tests that import it or read a
    path in its folder."""
    _folder, module, own = PACKAGES[name]
    marks = depends_on(module)
    found = []
    for root in TEST_ROOTS:
        for path in sorted((repo / root).rglob("*.py")):
            rel = path.relative_to(repo).as_posix()
            if rel.startswith(own + "/"):
                continue
            if marks.search(path.read_text(encoding="utf-8")):
                found.append(rel)
    return found


def _covered(entry: str, others: list[str]) -> bool:
    return any(entry != o and entry.startswith(o + "/") for o in others)


def lane_tests(name: str, repo: Path = REPO) -> list[str]:
    """What a lane runs, as pytest targets: no entry twice, and none inside
    a folder already listed."""
    if name == "prose":
        targets = list(PROSE_TESTS)
    elif name in PACKAGES:
        own = PACKAGES[name][2]
        targets = [own, HOST_TESTS, *dependents(name, repo), *PROSE_TESTS]
    else:
        targets = list(TEST_ROOTS)
    unique = list(dict.fromkeys(targets))
    return [t for t in unique if not _covered(t, unique)]


def prose_reading_tests(repo: Path = REPO) -> list[str]:
    """Test files outside ``tests/unit/`` with a string literal naming a prose path."""
    found = []
    for root in TEST_ROOTS:
        for path in sorted((repo / root).rglob("*.py")):
            rel = path.relative_to(repo).as_posix()
            if rel.startswith("tests/unit/"):
                continue
            if PROSE_LITERAL.search(path.read_text(encoding="utf-8")):
                found.append(rel)
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--event", default="", help="the GitHub event name")
    parser.add_argument("--prose-tests", action="store_true", help="print what the prose lane runs")
    parser.add_argument(
        "--residential-tests", action="store_true", help="print what the residential lane runs"
    )
    parser.add_argument(
        "--tests", action="store_true", help="print what the changed paths' lane runs"
    )
    parser.add_argument(
        "--lane",
        choices=(*LANES, "full"),
        help="with --tests, print what this lane runs instead of reading paths",
    )
    args = parser.parse_args(argv)
    if args.tests and args.lane:
        print(" ".join(lane_tests(args.lane)))
        return 0
    if args.prose_tests:
        print(" ".join(PROSE_TESTS))
        return 0
    if args.residential_tests:
        print(" ".join(lane_tests("residential")))
        return 0
    try:
        result = lane(sys.stdin.read().splitlines(), args.event)
    except Exception:  # fail toward running everything
        result = "full"
    if args.tests:
        print(f"lane={result}", file=sys.stderr)
        print(" ".join(lane_tests(result)))
        return 0
    print(f"lane={result}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
