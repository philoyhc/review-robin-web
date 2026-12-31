#!/usr/bin/env python3
"""Run a browser checklist against a throwaway copy of the app.

    python3 tools/browser_check.py STEPS.py --of 35 --out DIR \\
        --seed "-m applydesk.seed --reset"

STEPS.py is written for the list being checked, and is not committed. One
function per numbered step, through the browser only:

    from browser_check import Step, step

    @step(1, "The Lobby lists the exercise")
    def lobby(s: Step) -> None:
        s.page.goto(s.base + "/applydesk/operator/exercises")
        s.ok("it is listed", s.page.get_by_text("Grant 2027").count() == 1)
        s.shot()

The app runs on new SQLite databases in DIR, which must be empty or absent
and outside the repository. It gets none of this shell's settings and does not
serve from the repository, so it has no `.env`: no mail account, no directory.
Its proxies, and the browser's, point at a closed port as well. A page's own
request to another host is refused, and listed with its step.

Writes DIR/results.md, DIR/results.json and DIR/shots/. A step is *pass* or
*differs* by its `ok` checks, and *differs* too when its page had a script
error or asked another host for something; *needs a person* when it says so;
*blocked* when it raised or checked nothing; and *not run* when STEPS.py has no function for
it. Exit 0: all pass or need a person. 1: any other result. 2: could not run.

The rules for a run are in `.claude/skills/browser-check/SKILL.md`.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shlex
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Generator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from playwright.sync_api import Dialog, Page, Route

REPO = Path(__file__).resolve().parents[1]
CLOSED = "http://127.0.0.1:9"
KEPT = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "VIRTUAL_ENV", "SYSTEMROOT")
DATABASES = {
    "RRW_DATABASE_URL": "rrw.db",
    "APPLYDESK_DATABASE_URL": "applydesk.db",
    "UTILITYAPPS_DATABASE_URL": "utilityapps.db",
}
CHAINS = ("alembic.ini", "applydesk/alembic.ini", "utilityapps/alembic.ini")
PASS, DIFFERS, PERSON, BLOCKED, NOT_RUN = (
    "pass",
    "differs",
    "needs a person",
    "blocked",
    "not run",
)


class CannotRun(Exception):
    """The run could not start; nothing was checked."""


@dataclass
class Step:
    """What one step's function is handed, and what it found."""

    number: int
    title: str
    page: Page
    base: str
    shots: Path
    #: This step's browser prompts, in order, each answered by `accept`; the
    #: results list them, since a prompt nobody expected is a finding.
    dialogs: list[str] = field(default_factory=list[str])
    outside: list[str] = field(default_factory=list[str])
    script_errors: list[str] = field(default_factory=list[str])
    accept: bool = True
    checks: list[tuple[str, bool, str]] = field(default_factory=list[tuple[str, bool, str]])
    person: list[str] = field(default_factory=list[str])
    error: str = ""
    taken: int = 0

    def ok(self, what: str, held: bool, saw: object = "") -> None:
        """One thing the list expects, whether it held, and what was seen."""
        if held is not True and held is not False:
            # A locator, or a method missing its (), is always true.
            raise TypeError(f"{what!r} was given {held!r}, not True or False")
        self.checks.append((what, held, str(saw)))

    def needs_person(self, what: str) -> None:
        """Something in the step that only the author can judge."""
        self.person.append(what)

    def shot(self) -> None:
        self.taken += 1
        suffix = f"-{self.taken}" if self.taken > 1 else ""
        self.page.screenshot(
            path=self.shots / f"step-{self.number:02d}{suffix}.png", full_page=True
        )

    @property
    def result(self) -> str:
        if self.outside or self.script_errors or any(not held for _, held, _ in self.checks):
            return DIFFERS
        if self.error:
            return BLOCKED
        if self.person:
            return PERSON
        return PASS if self.checks else BLOCKED


StepFunction = Callable[[Step], None]
STEPS: dict[int, tuple[str, StepFunction]] = {}


def step(number: int, title: str) -> Callable[[StepFunction], StepFunction]:
    """Register a function as the list's step ``number``."""

    def register(function: StepFunction) -> StepFunction:
        if number in STEPS:
            raise CannotRun(f"step {number} is written twice")
        STEPS[number] = (title, function)
        return function

    return register


def prepare(out: Path) -> Path:
    """The run's folder: new or empty, and outside the repository."""
    out = out.resolve()
    if out.is_relative_to(REPO):
        raise CannotRun("--out must be outside the repository: nothing here is committed")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise CannotRun(f"{out} is not an empty folder")
    (out / "shots").mkdir(parents=True)
    return out


def environment(out: Path) -> dict[str, str]:
    """The app's whole environment: none of this shell's own settings, new
    databases, and proxies nothing answers."""
    env = {name: os.environ[name] for name in KEPT if name in os.environ}
    env |= {name: f"sqlite:///{out / file}" for name, file in DATABASES.items()}
    env |= {"APP_ENV": "local", "ALLOW_FAKE_AUTH": "true", "PYTHONPATH": str(REPO)}
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        env[name] = env[name.lower()] = CLOSED
    env["NO_PROXY"] = env["no_proxy"] = "127.0.0.1,localhost"
    return env


def _run(args: list[str], env: dict[str, str], cwd: Path) -> None:
    done = subprocess.run(
        [sys.executable, *args], env=env, cwd=cwd, capture_output=True, text=True, check=False
    )
    if done.returncode:
        raise CannotRun(f"{shlex.join(args)} failed:\n{(done.stderr or done.stdout)[-2000:]}")


@contextmanager
def serving(out: Path, seeds: list[str]) -> Generator[str]:
    """The app, migrated and seeded, on a free port. It runs from ``out``, so
    the settings' relative `.env` is not the repository's. The migrations run
    from the repository, where these databases still win over a `.env`."""
    env = environment(out)
    for chain in CHAINS:
        _run(["-m", "alembic", "-c", chain, "upgrade", "head"], env, REPO)
    for seed in seeds:
        _run(shlex.split(seed), env, out)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = int(probe.getsockname()[1])
    base = f"http://127.0.0.1:{port}"
    command = [sys.executable, "-m", "uvicorn", "cordware.main:app", "--port", str(port)]
    with (out / "server.log").open("w") as log:
        server = subprocess.Popen(command, env=env, cwd=out, stdout=log, stderr=log)
        try:
            for _ in range(120):
                if server.poll() is not None or _answers(base):
                    break
                time.sleep(0.5)
            if server.poll() is not None or not _answers(base):
                raise CannotRun(f"the app did not start; see {out / 'server.log'}")
            yield base
        finally:
            server.terminate()
            server.wait(timeout=20)


def _answers(base: str) -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        opener.open(base, timeout=5).close()
    except urllib.error.HTTPError:
        return True
    except OSError:
        return False
    return True


def drive(base: str, out: Path) -> list[Step]:
    """Every registered step in order, in one signed-in browser window."""
    from playwright.sync_api import Error, sync_playwright

    done: list[Step] = []

    def answer(dialog: Dialog) -> None:
        done[-1].dialogs.append(dialog.message)
        if done[-1].accept:
            dialog.accept()
        else:
            dialog.dismiss()

    def refuse(route: Route) -> None:
        if route.request.url.startswith(base + "/"):
            route.continue_()
        else:
            done[-1].outside.append(route.request.url)
            route.abort()

    def watch(page: Page) -> None:
        page.on("dialog", answer)
        page.on("pageerror", lambda error: done[-1].script_errors.append(str(error)))

    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(
                executable_path=os.environ.get("RRW_CHROMIUM") or None,
                # Not `proxy=`, which would send this machine's own address there too.
                args=[f"--proxy-server={CLOSED}"],
            )
        except Error as exc:
            why = exc.message.splitlines()[0]
            raise CannotRun(f"no Chromium; set RRW_CHROMIUM to one. {why}") from exc
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        context.set_default_timeout(8000)
        context.route("http*://**/*", refuse)
        context.on("page", watch)
        page = context.new_page()
        for number, (title, function) in sorted(STEPS.items()):
            current = Step(number, title, page, base, out / "shots")
            done.append(current)
            try:
                function(current)
                page.wait_for_timeout(100)  # a late script error is this step's
            except Exception as exc:  # noqa: BLE001  -- one step's fault must not end the run
                current.error = f"{type(exc).__name__}: {(str(exc).splitlines() or [''])[0]}"
                with suppress(Error):
                    current.shot()
            print(f"{number:>3}  {current.result}  {title}", flush=True)
        browser.close()
    return done


def report(done: list[Step], of: int, out: Path) -> bool:
    """Writes the results; true when nothing differs, blocks or is missing."""
    found = {item.number: item for item in done}
    rows: list[dict[str, Any]] = []
    for number in sorted({*range(1, of + 1), *found}):
        item = found.get(number)
        if item is None:
            rows.append({"step": number, "title": "", "result": NOT_RUN, "notes": []})
            continue
        notes = [f"{what} (saw: {saw})" for what, held, saw in item.checks if not held]
        notes += [f"script error: {error}" for error in item.script_errors]
        notes += [f"asked another host: {url}" for url in item.outside]
        notes += [f"for a person: {what}" for what in item.person]
        notes += [f"browser prompt: {message}" for message in item.dialogs]
        notes += [item.error] if item.error else []
        notes += [] if item.checks or item.error or item.person else ["checked nothing"]
        rows.append({"step": number, "title": item.title, "result": item.result, "notes": notes})
    tally = ", ".join(
        f"{count} {name}"
        for name in (PASS, DIFFERS, PERSON, BLOCKED, NOT_RUN)
        if (count := sum(row["result"] == name for row in rows))
    )
    lines = ["# Browser check", "", f"{tally}.", ""]
    lines += ["| Step | What | Result | Notes |", "|---|---|---|---|"]
    for row in rows:
        cells = (row["step"], row["title"], row["result"], "; ".join(row["notes"]))
        lines.append(
            "| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in cells) + " |"
        )
    (out / "results.md").write_text("\n".join(lines) + "\n")
    (out / "results.json").write_text(json.dumps(rows, indent=1))
    print(f"{tally}. {out / 'results.md'}")
    return all(row["result"] in (PASS, PERSON) for row in rows)


def _load(path: Path) -> None:
    spec = importlib.util.spec_from_file_location("browser_check_steps", path)
    if spec is None or spec.loader is None or not path.is_file():
        raise CannotRun(f"{path} is not a Python file")
    spec.loader.exec_module(importlib.util.module_from_spec(spec))
    if not STEPS:
        raise CannotRun(f"{path} has no @step function")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("steps", type=Path, help="the file of @step functions")
    parser.add_argument("--of", type=int, required=True, help="how many steps the list has")
    parser.add_argument("--out", type=Path, required=True, help="an empty folder for the run")
    parser.add_argument("--seed", action="append", default=[], help="arguments to python")
    given = parser.parse_args(argv)
    try:
        _load(given.steps)
        out = prepare(given.out)
        shutil.copy(given.steps, out / "steps.py")
        with serving(out, given.seed) as base:
            done = drive(base, out)
    except CannotRun as exc:
        print(f"could not run: {exc}", file=sys.stderr)
        return 2
    return 0 if report(done, given.of, out) else 1


if __name__ == "__main__":
    # The steps file imports this module by name, so run that copy's `main`.
    from browser_check import main as run

    sys.exit(run())
