#!/usr/bin/env python3
"""Practice kit: the files a new repository inherits from this one.

Read-only against this repo. The manifest below is the constant the
setup procedure in ``new_project_practices_setup.md`` derives from; a
test keeps that document's table and this list identical, so neither can
drift from the other or from the tree.

    python3 tools/practice_kit.py --list              # the manifest, as a table
    python3 tools/practice_kit.py --export DEST       # copy the kit into DEST

Four tiers. ``verbatim`` files are copied and need at most a project
name. ``adapt`` files are copied and carry a named edit the setup
document spells out. ``skeleton`` files are not copied from here at all —
they are generated empty-but-well-formed, because this repo's version is
its own history, not a template. ``deferred`` files need something the
new project does not have on day one — the ``app`` group imports the
application, the ``theme`` group reads ``base.html``'s stylesheet — so
``--export`` leaves them out until ``--include-deferred app`` or
``--include-deferred theme`` (repeatable). Export never overwrites an
existing file; ``--force`` does.
"""

from __future__ import annotations

import argparse
import pathlib
import shutil
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]

#: (path, tier, needs, one-line note). ``needs`` is the deferred group, or "".
#: Order is the order the setup document works in.
MANIFEST: tuple[tuple[str, str, str, str], ...] = (
    (
        "CLAUDE.md",
        "adapt",
        "",
        (
            "rewrite Project conventions + Architecture + Where to look; keep Where work runs; "
            "cp to AGENTS.md"
        ),
    ),
    (
        "constitution.md",
        "adapt",
        "",
        "keep the six articles; drop the dated annotations; re-point 'derived from'",
    ),
    (
        "CONTRIBUTING.md",
        "adapt",
        "",
        "fill the merge-policy paragraph's <slow job> and <paths> for the new CI",
    ),
    (
        ".gitignore",
        "skeleton",
        "",
        (
            "the harness lines only — .claude/* negations plus the hook's build products; "
            "appended if absent"
        ),
    ),
    (
        ".claude/agents/diff-reviewer.md",
        "adapt",
        "",
        "project name in line 1, check 4's seams (routes_operator/_shared.py, base.html)",
    ),
    (
        ".claude/agents/spec-writer.md",
        "adapt",
        "",
        (
            "cites this project's specs and close procedure; "
            "re-point once your spec/ has a second file"
        ),
    ),
    (".claude/skills/segment-plan/SKILL.md", "verbatim", "", "the plan / item / close procedure"),
    (
        ".claude/skills/babysit-merge/SKILL.md",
        "adapt",
        "",
        "the merge-as-you-go procedure; re-point its gates, app folders and local URL",
    ),
    (
        ".claude/skills/browser-check/SKILL.md",
        "adapt",
        "",
        "the agent's run of a browser checklist; re-point its seed command and conventions",
    ),
    (
        "tools/browser_check.py",
        "adapt",
        "",
        "that run's harness; re-point its databases, migration chains and app",
    ),
    (
        "tools/page_conventions.py",
        "adapt",
        "",
        "the page rules that run asks; re-point its button classes, tick and lock names",
    ),
    (
        "tools/page_survey.py",
        "adapt",
        "",
        "the measure that run compares two versions' pages by; re-point what an ID looks like",
    ),
    (
        "tests/browser/test_page_survey.py",
        "adapt",
        "",
        "what that measure calls a difference; supply a `browser` fixture",
    ),
    (
        "tests/browser/test_page_conventions.py",
        "adapt",
        "",
        "each of those rules on a fault and on its fix; drop the test of RRW's own page"
        " with its imports, and supply a `browser` fixture",
    ),
    (
        ".claude/hooks/session-start.sh",
        "adapt",
        "",
        (
            "builds the 3.12 venv the pre-PR gate needs; "
            "retarget the node-warning comment at your own JS-parsing test"
        ),
    ),
    (
        ".claude/settings.json",
        "verbatim",
        "",
        "registers the SessionStart hook; project-relative, so it needs no edit",
    ),
    ("guide/segment_plan_template.md", "verbatim", "", "the shape every plan copies"),
    ("guide/sweep_template.md", "verbatim", "", "the shape every spec/docs sweep copies"),
    (
        "guide/README.md",
        "skeleton",
        "",
        "index with the documented shapes the guide-index gate reads",
    ),
    (
        "guide/archive/README.md",
        "skeleton",
        "",
        "index the archive gate reads; one row per file, no patterns",
    ),
    ("guide/todo_master.md", "skeleton", "", "Open work only"),
    ("guide/deferred_consolidated.md", "skeleton", "", "everything scoped but not scheduled"),
    ("spec/README.md", "skeleton", "", "index of the surface contracts"),
    ("docs/README.md", "skeleton", "", "index of the operational docs"),
    (
        "docs/unenforced_conventions.md",
        "skeleton",
        "",
        "constitution VI's short list; starts empty",
    ),
    (
        ".github/workflows/ci.yml",
        "adapt",
        "",
        "ruff + pytest -n auto on 3.12; the Chromium step waits for tests/browser/",
    ),
    (
        ".github/workflows/ci-postgres.yml",
        "adapt",
        "",
        "DB user / password / name; the alembic round-trip stays",
    ),
    (
        "tests/unit/test_doc_references.py",
        "verbatim",
        "",
        (
            "the twins, path-reference, section-reference and node-id gates; read only the tree. "
            "The node-id floor and archive check **skip** on a fresh export — "
            "both need a corpus a new repo has not got"
        ),
    ),
    (
        "tests/unit/test_guide_indexes.py",
        "verbatim",
        "",
        "the guide-index gate; reads the skeleton READMEs",
    ),
    (
        "tests/unit/_packages.py",
        "verbatim",
        "",
        "the package list the prose gates read, from the close check; none without one",
    ),
    (
        "tests/unit/__init__.py",
        "skeleton",
        "",
        "makes tests/unit a package; the contrast audit imports its helper relatively",
    ),
    (
        "app/web/spec_registry.py",
        "deferred",
        "app",
        (
            "imports the app; export with --include-deferred once app/main.py exists, "
            "then empty the table and lower _MINIMUM_ROUTES"
        ),
    ),
    (
        "tests/unit/test_spec_coverage.py",
        "deferred",
        "app",
        "pairs with spec_registry; imports the app, so it cannot collect before one exists",
    ),
    (
        "app/web/templates/base.html",
        "deferred",
        "theme",
        (
            "BUILT, not copied: the source's head through </style> (no-flash theme script, "
            "both :root blocks, every component class), a body.ui-v2 with the theme toggle and its "
            "script, a content block; rename the title, favicon and storage key"
        ),
    ),
    (
        "tools/_harness_common.py",
        "deferred",
        "theme",
        (
            "the stylesheet lift, token parse and contrast pairs; "
            "ACCEPTED_BELOW_AA is the inherited palette's list"
        ),
    ),
    (
        "tools/theme_customizer.gen.py",
        "deferred",
        "theme",
        "regenerate tools/theme_customizer.html after export and commit it",
    ),
    ("tests/unit/_base_css.py", "deferred", "theme", "parsing helpers the contrast audit imports"),
    (
        "tests/unit/test_generated_tools_are_current.py",
        "deferred",
        "theme",
        "fails until the page is regenerated and committed",
    ),
    (
        "tests/unit/test_contrast_audit.py",
        "deferred",
        "theme",
        (
            "14 of its 15 pass on the inherited stylesheet; "
            "test_the_muted_token_absorbed_the_retired_one asserts this project's template counts"
        ),
    ),
    (
        "spec/color_tokens.md",
        "deferred",
        "theme",
        (
            "the inherited palette's catalogue; it cites specs, an archived plan and a test that "
            "stay in the source, so the path gate goes red again on export"
        ),
    ),
    ("tools/close_check.py", "verbatim", "", "close check entry point"),
    ("tools/close_check/__init__.py", "verbatim", "", "close check package"),
    ("tools/close_check/_shared.py", "verbatim", "", "close check package"),
    ("tools/close_check/_manifest.py", "verbatim", "", "close check package"),
    ("tools/close_check/_archive.py", "verbatim", "", "close check package"),
    ("tools/close_check/_sweep.py", "verbatim", "", "close check package"),
    (
        "tests/unit/test_close_check.py",
        "verbatim",
        "",
        "builds its own repo; runs on an empty guide/",
    ),
    (
        "tests/unit/test_close_check_archived.py",
        "verbatim",
        "",
        "builds its own repo; passes on an empty archive",
    ),
    ("tools/pace_audit.py", "verbatim", "", "merge-history pace audit; needs full history"),
    ("tests/unit/test_pace_audit.py", "verbatim", "", "builds its own repo"),
    (
        "tools/practice_kit.py",
        "verbatim",
        "",
        "this tool, so the next project can inherit from yours",
    ),
    (
        "tests/unit/test_practice_kit.py",
        "verbatim",
        "",
        "keeps the manifest, the tree and the setup document in step",
    ),
    ("tools/README.md", "adapt", "", "keep the rows and sections for the tools you copied"),
    (
        "new_project_practices_setup.md",
        "adapt",
        "",
        "the procedure; set the Provenance line, and mark the paths that stay in the source",
    ),
)

TIERS = ("verbatim", "adapt", "skeleton", "deferred")

#: Deferred group -> the file whose presence means the group applies.
DEFERRED_GROUPS = {
    "app": "app/main.py",
    "theme": "app/web/templates/base.html",
}

#: Every line the harness-config rule needs. Checked one by one: a
#: destination that already ignores ``.claude/*`` but lacks a negation would
#: swallow the exported agent and skill files silently — the failure the
#: rule exists to prevent.
GITIGNORE_REQUIRED = (
    ".claude/*",
    "!.claude/agents/",
    "!.claude/skills/",
    "!.claude/hooks/",
    "!.claude/settings.json",
    ".venv/",
    "__pycache__/",
)
GITIGNORE_HEADER = (
    "# Kept by the practice kit. Agent-harness config is local, EXCEPT the\n"
    "# checked-in agent definitions and the SessionStart hook that builds the\n"
    "# container — without the negation a new file there is silently ignored\n"
    "# and never committed. The last two are what that hook and its test run\n"
    "# create; a fresh repo commits the whole virtualenv without them.\n"
)

SKELETONS: dict[str, str] = {
    "tests/unit/__init__.py": "",
    "guide/README.md": """# guide/

**Forward-looking planning and todos.** Once a segment ships, move its plan
into `guide/archive/` and add its row to `guide/archive/README.md` in the
same change. `tests/unit/test_guide_indexes.py` reads this table: a file in
this folder must match a row below, by name or by documented shape.

| Path | What it is |
|---|---|
| `todo_master.md` | Open work only; a close deletes its entries. |
| `deferred_consolidated.md` | Everything scoped but not scheduled. |
| `segment_plan_template.md` | The shape every segment plan copies. |
| `sweep_template.md` | The shape every spec/docs sweep copies. |
| `segment_*.md` | Live segment plans. |
| `sweep_<YYYY-MM-DD>_<scope>.md` | Dated sweep records. |
| `codebase_assessment_*.md` | Dated code-vs-spec snapshots. |
""",
    "guide/archive/README.md": """# guide/archive/

**Shipped and superseded planning documents — historical reference only.**
Whenever a file is added here, add its row in the same change; the
archive is a closed set, so every row names one file and none is a
pattern (`tests/unit/test_guide_indexes.py`).

| Path | What it was | Archived |
|---|---|---|
""",
    "guide/todo_master.md": """# Roadmap

Open work only. A segment's close deletes its entries here; the
archived plan is the record of what shipped.

## Upcoming

- Segment 01 — repository setup: the practice kit, CI, the first spec.
""",
    "guide/deferred_consolidated.md": """# Deferred — consolidated

Everything scoped but not scheduled, one entry per item with the reason it
waits and what would unblock it.

- (nothing yet)
""",
    "spec/README.md": """# spec/

**The surface contracts.** One document per surface or subsystem, written
at a segment's close to match what shipped (constitution I). This table is
the index `spec-writer` and `app/web/spec_registry.py` point at.

| Path | Covers |
|---|---|
| `README.md` | This index. |
""",
    "docs/README.md": """# docs/

**Operational documents**: setup, deployment, security posture.

| Path | What it is |
|---|---|
| `unenforced_conventions.md` | Conventions deliberately left to prose (constitution VI). |
""",
    "docs/unenforced_conventions.md": """# Unenforced conventions

The short list constitution VI promises: rules that stay prose because no
code constant exists to derive a check from. Revisit each when one appears.

| Convention | Why no check | Revisit when |
|---|---|---|
| (none yet) | | |
""",
}


def build_base_template(source: pathlib.Path) -> str:
    """A starter ``base.html``: the source's head through ``</style>``, then a
    minimal body that makes the stylesheet live. The stylesheet is the design
    system — both ``:root`` blocks and every component class — but its v2
    primitives are scoped to ``body.ui-v2``, so the body carries that class
    (and the ``body_class`` block this repo's pages override). The no-flash
    script in the head reads the saved theme before first paint; the body
    carries the toggle that writes it — the source's ``_partials/theme_toggle``
    markup and the click handler that follows the stylesheet — so both themes
    are reachable from the page, not only by editing storage. Everything else
    after the stylesheet in the source is this app's chrome and stays behind."""
    text = (source / "app/web/templates/base.html").read_text(encoding="utf-8")
    end = text.index("</style>") + len("</style>")
    toggle_markup = _toggle_markup(source, text)
    start = text.index('var opts = document.querySelectorAll(".theme-toggle-opt")')
    script_open = text.rindex("<script>", 0, start)
    script_close = text.index("</script>", start) + len("</script>")
    toggle_script = text[script_open:script_close]
    return (
        text[:end]
        + """
    {% block extra_head %}{% endblock %}
  </head>
  <body class="ui-v2 {% block body_class %}{% endblock %}">
    <header class="site-header">
"""
        + toggle_markup.rstrip("\n")
        + """
    </header>
    <main id="main-content">
      {% block content %}{% endblock %}
    </main>
    """
        + toggle_script
        + """
  </body>
</html>
"""
    )


def _toggle_markup(source: pathlib.Path, base_text: str) -> str:
    """The theme toggle's markup: this repo keeps it in a partial that
    ``base.html`` includes; a project the kit built carries it inline in its
    ``base.html``. Read the partial when it exists, else slice the inline
    block, so a kit-built project can be the source for the next one."""
    partial = source / "app/web/templates/_partials/theme_toggle.html"
    if partial.is_file():
        return partial.read_text(encoding="utf-8")
    open_at = base_text.index('<div class="theme-toggle"')
    close_at = base_text.index(
        "</div>", base_text.index("</button>", base_text.index("</button>", open_at) + 1)
    )
    return base_text[open_at : close_at + len("</div>")] + "\n"


#: Deferred entries that are generated from the source rather than copied.
BUILDERS = {"app/web/templates/base.html": build_base_template}


def manifest_paths() -> list[str]:
    return [path for path, _tier, _needs, _note in MANIFEST]


def render_table() -> str:
    lines = ["| Path | Tier | Needs | Note |", "|---|---|---|---|"]
    for path, tier, needs, note in MANIFEST:
        lines.append(f"| `{path}` | {tier} | {needs or '—'} | {note} |")
    return "\n".join(lines)


def _gitignore_lines_missing(target: pathlib.Path) -> list[str]:
    present = set()
    if target.exists():
        present = {line.strip() for line in target.read_text().splitlines()}
    return [line for line in GITIGNORE_REQUIRED if line not in present]


def export(
    dest: pathlib.Path,
    source: pathlib.Path = REPO,
    force: bool = False,
    include_deferred: frozenset[str] | set[str] = frozenset(),
) -> list[str]:
    """Copy the kit into ``dest``. Returns one report line per manifest entry."""
    unknown = set(include_deferred) - set(DEFERRED_GROUPS)
    if unknown:
        raise ValueError(
            f"unknown deferred group(s) {sorted(unknown)}; known: {sorted(DEFERRED_GROUPS)}"
        )
    report: list[str] = []
    for path, tier, needs, _note in MANIFEST:
        target = dest / path
        if tier == "deferred" and needs not in include_deferred:
            report.append(f"deferred {path} (--include-deferred {needs})")
            continue
        if tier == "deferred" and path in BUILDERS:
            if target.exists() and not force:
                report.append(f"kept     {path} (exists)")
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(BUILDERS[path](source), encoding="utf-8")
            report.append(f"built    {path}")
            continue
        if tier == "skeleton":
            if path == ".gitignore":
                missing = _gitignore_lines_missing(target)
                if not missing:
                    report.append(
                        f"kept     {path} (all {len(GITIGNORE_REQUIRED)} harness lines present)"
                    )
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("a", encoding="utf-8") as fh:
                    fh.write("\n" + GITIGNORE_HEADER + "".join(f"{line}\n" for line in missing))
                report.append(f"appended {path} ({', '.join(missing)})")
                continue
            if target.exists() and not force:
                report.append(f"kept     {path} (exists)")
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(SKELETONS[path], encoding="utf-8")
            report.append(f"skeleton {path}")
            continue
        src = source / path
        if not src.is_file():
            report.append(f"MISSING  {path} (not in source)")
            continue
        if target.exists() and not force:
            report.append(f"kept     {path} (exists)")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, target)  # copy, not copyfile: the hook must stay executable
        report.append(f"{'copied' if tier == 'deferred' else tier:8} {path}")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--list", action="store_true", help="print the manifest as a markdown table")
    ap.add_argument("--export", metavar="DEST", help="copy the kit into DEST")
    ap.add_argument(
        "--force", action="store_true", help="overwrite files that already exist in DEST"
    )
    ap.add_argument(
        "--include-deferred",
        action="append",
        choices=sorted(DEFERRED_GROUPS),
        default=[],
        metavar="GROUP",
        help="also export a deferred group: app (imports the application) "
        "or theme (reads base.html); repeatable",
    )
    args = ap.parse_args(argv)
    if args.list:
        print(render_table())
        return 0
    if args.export:
        dest = pathlib.Path(args.export).resolve()
        dest.mkdir(parents=True, exist_ok=True)
        lines = export(dest, force=args.force, include_deferred=set(args.include_deferred))
        print("\n".join(lines))
        missing = [line for line in lines if line.startswith("MISSING")]
        return 1 if missing else 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
