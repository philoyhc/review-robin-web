#!/usr/bin/env python3
"""Run a browser checklist against a throwaway copy of the app.

    python3 tools/browser_check.py STEPS.py --of 35 --out DIR \\
        --seed "-m applydesk.seed --reset"

STEPS.py is written for the list being checked, and is not committed. One
function per numbered step, through the browser only:

    from browser_check import Step, step

    @step(1, "Close the exercise from the Lobby", "Its row reads CLOSED")
    def close(s: Step) -> None:
        s.page.goto(s.base + "/applydesk/operator/exercises")
        row = s.page.get_by_role("row", name="Grant 2027")
        s.before("the button is off until the tick", row)
        ...
        s.ok("it is closed", row.get_by_text("Closed").count() == 1)
        s.shot("the row", row)
        s.views("The Lobby")  # a fresh load each: views("...", ready) to redo an Unlock

DIR must be empty or absent, and outside the repository. The app runs on a
Postgres 16 server of the run's own, on this machine only and deleted at the
end, or on new SQLite files in DIR where there is no Postgres 16 or with
`--sqlite`. The results name which. It takes no database address, so it cannot
meet a database that was there before. The app gets none of this shell's settings and does not
serve from the repository, so it has no `.env`: no mail account, no directory.
Its proxies, and the browser's, point at a closed port as well. A page's own
request to another host is refused, and listed with its step.

Writes DIR/results.md, DIR/results.json, DIR/shots/ and DIR/sheet.html, one
file for the author to read: what to look at first, each step with its pictures
before and after, then each page `views` was asked for. With `--base COMMIT`,
the code before the unit, the same steps run first on that code, and each page
is shown as it was beside how it is; those steps are not checked. A step is *pass* or
*differs* by its `ok` checks, and *differs* too when its page had a script
error or asked another host for something; *needs a person* when it says so;
*blocked* when it raised or checked nothing; and *not run* when STEPS.py has no function for
it. Exit 0: all pass or need a person. 1: any other result. 2: could not run.

The rules for a run are in `.claude/skills/browser-check/SKILL.md`.
"""

from __future__ import annotations

import argparse
import base64
import html
import importlib.util
import io
import json
import os
import shlex
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Generator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from playwright.sync_api import Dialog, Locator, Page, Route, ViewportSize

REPO = Path(__file__).resolve().parents[1]
CLOSED = "http://127.0.0.1:9"
KEPT = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "VIRTUAL_ENV", "SYSTEMROOT")
DATABASES = {
    "RRW_DATABASE_URL": "rrw.db",
    "APPLYDESK_DATABASE_URL": "applydesk.db",
    "UTILITYAPPS_DATABASE_URL": "utilityapps.db",
}
CHAINS = ("alembic.ini", "applydesk/alembic.ini", "utilityapps/alembic.ini")
POSTGRES_BIN = Path("/usr/lib/postgresql/16/bin")
DESKTOP: ViewportSize = {"width": 1280, "height": 900}
PHONE: ViewportSize = {"width": 390, "height": 844}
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
class Picture:
    caption: str
    file: Path
    before: bool = False
    #: One part of a page rather than the page, so the sheet shows it in full.
    part: bool = False


@dataclass
class View:
    """A page the unit changed, at each width and in each theme."""

    name: str
    step: int = 0
    pictures: list[Picture] = field(default_factory=list[Picture])
    sideways: list[str] = field(default_factory=list[str])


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
    expected: str = ""
    pictures: list[Picture] = field(default_factory=list[Picture])
    pages: list[View] = field(default_factory=list[View])
    viewing: bool = False
    stop_pictured: bool = False

    def ok(self, what: str, held: bool, saw: object = "") -> None:
        """One thing the list expects, whether it held, and what was seen."""
        if held is not True and held is not False:
            # A locator, or a method missing its (), is always true.
            raise TypeError(f"{what!r} was given {held!r}, not True or False")
        self.checks.append((what, held, str(saw)))

    def needs_person(self, what: str) -> None:
        """Something in the step that only the author can judge."""
        self.person.append(what)

    def before(self, what: str = "", of: Locator | None = None) -> None:
        """The page, or one part of it, before the step's action: before the
        tick or the *Unlock* too, where a control should still be off."""
        self._take(f"Before: {what}" if what else "Before", of, before=True)

    def shot(self, what: str = "", of: Locator | None = None) -> None:
        """The same, after it."""
        self._take(f"After: {what}" if what else "After", of)

    def _take(self, caption: str, of: Locator | None = None, *, before: bool = False) -> None:
        suffix = f"-{len(self.pictures) + 1}" if self.pictures else ""
        file = self.shots / f"step-{self.number:02d}{suffix}.jpg"
        if of is None:
            self._whole_page(file)
        else:
            of.screenshot(path=file, type="jpeg", quality=80)
        self.pictures.append(Picture(caption, file, before, of is not None))

    def stopped(self) -> None:
        """What the page showed when the step failed, once."""
        if not self.stop_pictured:
            self._take("When it stopped")
            self.stop_pictured = True

    def _whole_page(self, file: Path) -> None:
        # From the top: on a scrolled page a sticky bar is drawn over what is
        # below it, and a close-up scrolls the page to its part.
        was = self.page.evaluate("[scrollX, scrollY]")
        self.page.evaluate("scrollTo(0, 0)")
        self.page.wait_for_timeout(100)
        self.page.screenshot(path=file, type="jpeg", quality=70, full_page=True)
        self.page.evaluate("([x, y]) => scrollTo(x, y)", was)

    def views(self, name: str, ready: Callable[[], object] | None = None) -> None:
        """The page now open, on a desktop and a phone, light and dark. Each is
        a fresh load, and so is the page the step goes on with: ``ready`` does
        again what a picture needs, such as *Unlock*."""
        if name in [view.name for view in self.pages]:
            raise ValueError(f"two views called {name}: each needs a name of its own")
        view = View(name, self.number)
        self.pages.append(view)
        address = self.page.url
        self.viewing = True
        try:
            for theme in ("light", "dark"):
                self._theme(theme)
                for device, size in (("Desktop", DESKTOP), ("Phone", PHONE)):
                    self.page.set_viewport_size(size)
                    self._load(address)
                    if ready:
                        ready()
                    caption = f"{device}, {theme}"
                    file = self.shots / (
                        f"view-{self.number:02d}-{len(self.pages)}-{device}-{theme}.jpg".lower()
                    )
                    self._whole_page(file)
                    view.pictures.append(Picture(caption, file))
                    over = self.page.evaluate("document.documentElement.scrollWidth - innerWidth")
                    if over > 0:
                        view.sideways.append(f"{caption}: scrolls sideways by {over}px")
            self._as_it_was(address)
        except Exception:
            # Pictured before the page is put back, which must not hide why.
            with suppress(Exception):
                self.stopped()
            with suppress(Exception):
                self._as_it_was(address)
            raise
        finally:
            self.viewing = False

    def _as_it_was(self, address: str) -> None:
        self.page.set_viewport_size(DESKTOP)
        self._theme("light")
        self._load(address)

    def _theme(self, theme: str) -> None:
        self.page.evaluate("theme => localStorage.setItem('rrw-theme', theme)", theme)

    def _load(self, address: str) -> None:
        # A `goto` that changes only the #part would not load the page again.
        self.page.goto(address)
        answer = self.page.reload(wait_until="networkidle")
        if answer is not None and not answer.ok:
            raise RuntimeError(f"{address} answered {answer.status} when loaded again")
        if self.page.url != address:
            raise RuntimeError(f"{address} went to {self.page.url} when loaded again")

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
STEPS: dict[int, tuple[str, str, StepFunction]] = {}


def step(number: int, title: str, expected: str = "") -> Callable[[StepFunction], StepFunction]:
    """Register a function as the list's step ``number``: what it does, and
    what the list says should be seen."""

    def register(function: StepFunction) -> StepFunction:
        if number in STEPS:
            raise CannotRun(f"step {number} is written twice")
        STEPS[number] = (title, expected, function)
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


def environment(urls: dict[str, str], tree: Path = REPO) -> dict[str, str]:
    """The app's whole environment: none of this shell's own settings, the
    run's new databases, and proxies nothing answers."""
    env = {name: os.environ[name] for name in KEPT if name in os.environ}
    env |= urls
    env |= {"APP_ENV": "local", "ALLOW_FAKE_AUTH": "true", "PYTHONPATH": str(tree)}
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        env[name] = env[name.lower()] = CLOSED
    env["NO_PROXY"] = env["no_proxy"] = "127.0.0.1,localhost"
    return env


def sqlite_urls(out: Path) -> dict[str, str]:
    return {name: f"sqlite:///{out / file}" for name, file in DATABASES.items()}


def postgres_urls(port: int) -> dict[str, str]:
    return {
        name: f"postgresql+psycopg://check@127.0.0.1:{port}/{Path(file).stem}"
        for name, file in DATABASES.items()
    }


def find_postgres() -> tuple[Path, str] | None:
    """Postgres 16's programs and its version. Another major counts as none:
    CI tests 16."""
    if os.name != "posix":
        return None
    on_path = shutil.which("initdb")
    for folder in (POSTGRES_BIN, *((Path(on_path).resolve().parent,) if on_path else ())):
        with suppress(OSError):
            asked: list[str | Path] = [folder / "initdb", "--version"]
            said = subprocess.run(asked, capture_output=True, text=True, check=False).stdout
            version = said.partition("(PostgreSQL) ")[2].split()[:1]
            if version and version[0].split(".")[0] == "16":
                return folder, version[0]
    return None


def _account() -> tuple[int, int] | None:
    """Who the server runs as when this is root, which Postgres refuses."""
    if os.geteuid() != 0:
        return None
    import pwd

    try:
        entry = pwd.getpwnam("postgres")
    except KeyError as exc:
        raise CannotRun("Postgres refuses root, and there is no `postgres` user") from exc
    return entry.pw_uid, entry.pw_gid


@contextmanager
def databases(out: Path, *, sqlite: bool) -> Generator[tuple[dict[str, str], str]]:
    """The run's own databases: each app's URL, and what they are. A Postgres
    that is there but will not start ends the run; falling back to SQLite would
    hide it behind a pass."""
    found = None if sqlite else find_postgres()
    if found is None:
        why = "asked for" if sqlite else "no Postgres 16 on this machine"
        yield sqlite_urls(out), f"SQLite {sqlite3.sqlite_version} ({why})"
        return
    folder, version = found
    account = _account()
    # Not in DIR: the `postgres` user may not be able to reach it.
    home = Path(tempfile.mkdtemp(prefix="browser-check-pg-"))
    data, log = home / "data", home / "log"
    launched = False
    before = {stop: signal.getsignal(stop) for stop in (signal.SIGINT, signal.SIGTERM)}

    def pg(program: str, *args: str | Path) -> None:
        try:
            done = subprocess.run(
                [folder / program, *args],
                env={"PATH": os.environ.get("PATH", ""), "LC_ALL": "C"},
                cwd="/",
                user=account[0] if account else None,
                group=account[1] if account else None,
                extra_groups=[] if account else None,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError as exc:
            raise CannotRun(f"{program} could not run: {exc}") from exc
        if done.returncode:
            told = log.read_text() if log.exists() else ""
            raise CannotRun(f"{program} failed:\n{(done.stderr + told)[-2000:]}")

    try:
        if account:
            os.chown(home, *account)
        # ICU, since the C locale sorts as SQLite does and would hide a difference.
        locale = ("--locale=C", "--locale-provider=icu", "--icu-locale=en-US")
        pg("initdb", "-D", data, "-U", "check", "--auth=trust", "--encoding=UTF8", *locale)
        port = free_port()
        settings = ("listen_addresses=127.0.0.1", "unix_socket_directories=", "timezone=UTC")
        options = " ".join(f"-c {setting}" for setting in (*settings, "fsync=off"))
        launched = True
        pg("pg_ctl", "start", "-w", "-D", data, "-l", log, "-o", f"-p {port} {options}")
        server = ("-h", "127.0.0.1", "-p", str(port), "-U", "check")
        for file in DATABASES.values():
            pg("createdb", *server, Path(file).stem)
        yield postgres_urls(port), f"PostgreSQL {version}"
    finally:
        # A second Ctrl-C or SIGTERM must not cut this short.
        for stop in (signal.SIGINT, signal.SIGTERM):
            signal.signal(stop, signal.SIG_IGN)
        try:
            for _ in range(20):  # a start cut short may not have written it yet
                if not launched or (data / "postmaster.pid").exists():
                    break
                time.sleep(0.1)
            if (data / "postmaster.pid").exists():
                pg("pg_ctl", "stop", "-w", "-m", "fast", "-D", data)
        finally:
            with suppress(OSError):
                shutil.copyfile(log, out / "postgres.log")
            shutil.rmtree(home, ignore_errors=True)
            if home.exists():
                print(f"could not delete {home}", file=sys.stderr)
            for stop, handler in before.items():
                signal.signal(stop, handler)


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _run(args: list[str], env: dict[str, str], cwd: Path) -> None:
    done = subprocess.run(
        [sys.executable, *args], env=env, cwd=cwd, capture_output=True, text=True, check=False
    )
    if done.returncode:
        raise CannotRun(f"{shlex.join(args)} failed:\n{(done.stderr or done.stdout)[-2000:]}")


@contextmanager
def serving(out: Path, seeds: list[str], urls: dict[str, str], tree: Path = REPO) -> Generator[str]:
    """The app, migrated and seeded, on a free port. It runs from ``out``, so
    the settings' relative `.env` is not the repository's. The migrations run
    from ``tree``, the code to run, where these databases still win over a `.env`."""
    env = environment(urls, tree)
    for chain in CHAINS:
        _run(["-m", "alembic", "-c", chain, "upgrade", "head"], env, tree)
    for seed in seeds:
        _run(shlex.split(seed), env, out)
    port = free_port()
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
        if dialog.type == "beforeunload":  # it has no message of its own
            if done[-1].viewing:  # `views` loading the page again, not the step
                dialog.accept()
                return
            done[-1].dialogs.append("(Leave this page? Changes may not be saved.)")
        else:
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
        context = browser.new_context(viewport=DESKTOP, device_scale_factor=2)
        context.set_default_timeout(8000)
        context.route("http*://**/*", refuse)
        context.on("page", watch)
        page = context.new_page()
        for number, (title, expected, function) in sorted(STEPS.items()):
            current = Step(number, title, page, base, out / "shots", expected=expected)
            done.append(current)
            try:
                function(current)
                page.wait_for_timeout(100)  # a late script error is this step's
            except Exception as exc:  # noqa: BLE001  -- one step's fault must not end the run
                current.error = f"{type(exc).__name__}: {(str(exc).splitlines() or [''])[0]}"
                with suppress(Error):
                    current.stopped()
            print(f"{number:>3}  {current.result}  {title}", flush=True)
        browser.close()
    return done


def _counted(texts: list[str]) -> list[str]:
    """Each once, in order, with how often: `views` loads a page many times."""
    return [
        text if texts.count(text) == 1 else f"{text} ({texts.count(text)} times)"
        for text in dict.fromkeys(texts)
    ]


@contextmanager
def code_at(commit: str, folder: Path) -> Generator[Path]:
    """The repository as it was at ``commit``, in ``folder`` and then deleted."""
    packed = subprocess.run(
        ["git", "archive", "--format=tar", f"{commit}^{{commit}}"],
        cwd=REPO,
        capture_output=True,
        check=False,
    )
    if packed.returncode:
        raise CannotRun(f"--base {commit}: {packed.stderr.decode().strip()}")
    try:
        with tarfile.open(fileobj=io.BytesIO(packed.stdout)) as archive:
            archive.extractall(folder, filter="data")
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@dataclass
class Earlier:
    """The steps as they went on the code before the unit."""

    commit: str
    done: list[Step]

    @property
    def views(self) -> list[View]:
        return [view for item in self.done for view in item.pages]

    def __str__(self) -> str:
        said = f"Before is the code at {self.commit}"
        if short := [str(item.number) for item in self.done if item.error]:
            said += f", where step {', '.join(short)} did not finish: a page from it or a later "
            said += "step may differ for that reason"
        return f"{said}."


def earlier_run(given: argparse.Namespace, out: Path) -> Earlier:
    """The pages as they were at ``--base``: the same steps, on that code and
    on databases of their own. A step that fails there is not a finding."""
    folder = out / "earlier"
    (folder / "shots").mkdir(parents=True)
    print(f"on the code at {given.base}, for the pictures only:")
    try:
        with (
            code_at(given.base, folder / "code") as tree,
            databases(folder, sqlite=given.sqlite) as (urls, _),
            serving(folder, given.seed, urls, tree) as base,
        ):
            return Earlier(given.base, drive(base, folder))
    except CannotRun as exc:
        raise CannotRun(f"on the earlier code (leave --base out to go without it): {exc}") from exc


def report(
    done: list[Step], of: int, out: Path, database: str, earlier: Earlier | None = None
) -> bool:
    """Writes the results; true when nothing differs, blocks or is missing."""
    found = {item.number: item for item in done}
    rows: list[dict[str, Any]] = []
    for number in sorted({*range(1, of + 1), *found}):
        item = found.get(number)
        if item is None:
            rows.append({"step": number, "title": "", "result": NOT_RUN, "notes": []})
            continue
        notes = [f"{what} (saw: {saw})" for what, held, saw in item.checks if not held]
        notes += [f"script error: {error}" for error in _counted(item.script_errors)]
        notes += [f"asked another host: {url}" for url in _counted(item.outside)]
        notes += [f"for a person: {what}" for what in item.person]
        notes += [f"browser prompt: {message}" for message in _counted(item.dialogs)]
        notes += [item.error] if item.error else []
        notes += [] if item.checks or item.error or item.person else ["checked nothing"]
        rows.append({"step": number, "title": item.title, "result": item.result, "notes": notes})
    tally = ", ".join(
        f"{count} {name}"
        for name in (PASS, DIFFERS, PERSON, BLOCKED, NOT_RUN)
        if (count := sum(row["result"] == name for row in rows))
    )
    summary = f"{tally}. On {database}."
    if earlier is not None:
        summary += f" {earlier}"
    lines = ["# Browser check", "", summary, ""]
    lines += ["| Step | What | Result | Notes |", "|---|---|---|---|"]
    for row in rows:
        cells = (row["step"], row["title"], row["result"], "; ".join(row["notes"]))
        lines.append(
            "| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in cells) + " |"
        )
    pages = _lettered([view for item in done for view in item.pages])
    if pages:
        lines += ["", "Pages, in `shots/`:", ""]
    lines += [f"- {n}. {v.name}: {', '.join(p.file.name for p in v.pictures)}" for n, v in pages]
    (out / "results.md").write_text("\n".join(lines) + "\n")
    (out / "results.json").write_text(json.dumps(rows, indent=1))
    sheet = out / "sheet.html"
    sheet.write_text(_sheet(rows, found, summary, earlier))
    size = sheet.stat().st_size / 1_000_000
    print(f"{summary} {out / 'results.md'}")
    print(f"For the author: {sheet} ({size:.1f} MB)")
    return all(row["result"] in (PASS, PERSON) for row in rows)


SHEET_STYLE = """
:root{color-scheme:light dark;--line:light-dark(#ccc,#555)}
body{font:16px/1.5 system-ui,sans-serif;max-width:1200px;margin:0 auto;padding:24px 16px}
h1{font-size:26px;margin:0}h2{font-size:19px;margin:0 0 8px}p{margin:0 0 8px}
section{border-top:1px solid var(--line);padding:24px 0}
blockquote{margin:0 0 8px;padding:8px 12px;border:1px solid var(--line)}
.result{font-size:14px;padding:2px 8px;border-radius:4px;white-space:nowrap;
background:#991b1b;color:#fff}.result.pass{background:#166534}
.pictures{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(420px,100%),1fr));
gap:16px;margin-top:16px}.pictures.view{grid-template-columns:3fr 1fr}
.pictures.pairs{grid-template-columns:repeat(4,1fr)}
.pairs figure{grid-column:span 2}.pairs figure.phone{grid-column:span 1}
figure{margin:0;min-width:0}figure.part{grid-column:1/-1}figcaption{font-size:14px}
figure button{all:unset;display:block;width:100%;box-sizing:border-box;
border:1px solid var(--line);cursor:zoom-in}
figure button:focus-visible{outline:3px solid #2563eb}
img{display:block;width:100%;max-height:560px;object-fit:cover;object-position:top}
.part img{max-height:none;width:auto;max-width:100%}
dialog{max-width:none;max-height:none;width:100vw;height:100vh;padding:0;border:0;overflow:auto}
dialog img{max-height:none;width:auto;max-width:100%;margin:0 auto}
@media(max-width:600px){.pictures.view{grid-template-columns:1fr}}
"""
SHEET_SCRIPT = """
const box = document.querySelector("dialog"), large = box.querySelector("img");
for (const button of document.querySelectorAll("figure button")) button.onclick = () => {
  const small = button.querySelector("img");
  large.src = small.src; large.alt = small.alt; box.showModal(); box.scrollTop = 0;
};
box.onclick = () => box.close();
"""


def _figures(pictures: list[Picture], kind: str = "") -> str:
    shown: list[str] = []
    for picture in pictures:
        caption = html.escape(picture.caption)
        data = base64.b64encode(picture.file.read_bytes()).decode()
        shape = "part" if picture.part else "phone" if picture.caption.startswith("Phone") else ""
        shown.append(
            f'<figure class="{shape}"><figcaption>{caption}</figcaption>'
            f'<button aria-label="Enlarge: {caption}">'
            f'<img alt="{caption}" src="data:image/jpeg;base64,{data}"></button></figure>'
        )
    return f'<div class="pictures{kind}">{"".join(shown)}</div>' if shown else ""


def _paired(view: View, earlier: list[View]) -> list[Picture]:
    """Each picture of a page after the same one from before the change, the
    phones last: they are narrow, so all of them share a row."""
    was = [old for old in earlier if (old.step, old.name) == (view.step, view.name)]
    old = {picture.caption: picture for picture in was[0].pictures} if was else {}
    shown: list[Picture] = []
    for picture in sorted(view.pictures, key=lambda one: one.caption.startswith("Phone")):
        if picture.caption in old:
            shown.append(Picture(f"{picture.caption}: before", old[picture.caption].file))
        shown.append(Picture(f"{picture.caption}: now", picture.file))
    return shown


def _sheet(
    rows: list[dict[str, Any]],
    found: dict[int, Step],
    summary: str,
    earlier: Earlier | None = None,
) -> str:
    """The run as one file with its pictures inside, for the author to read."""
    text = html.escape
    pages = [view for _, item in sorted(found.items()) for view in item.pages]
    first = [
        f"Step {row['step']} {row['result']}: {'; '.join(row['notes'])}".rstrip(": ")
        for row in rows
        if row["result"] != PASS
    ]
    first += [f"Page {n}, {view.name}. {s}" for n, view in _lettered(pages) for s in view.sideways]
    for which in ("before", "after"):
        bare = [
            str(n)
            for n, item in sorted(found.items())
            if not any(p.before == (which == "before") for p in item.pictures)
            and not (which == "after" and item.pages)
        ]
        first += [f"No {which} picture: step {', '.join(bare)}"] if bare else []
    body = "".join(f"<li>{text(line)}</li>" for line in first) or "<li>Nothing.</li>"
    body = f"<h2>To look at first</h2><ul>{body}</ul>"
    for row in rows:
        item = found.get(row["step"])
        mark = "result pass" if row["result"] == PASS else "result"
        body += f"<section><h2>{row['step']}. {text(row['title'])} "
        body += f'<span class="{mark}">{row["result"]}</span></h2>'
        if item:
            expected = item.expected or "; ".join(what for what, _, _ in item.checks)
            body += f"<p><b>Expected:</b> {text(expected)}</p>" if expected else ""
            prompts = _counted(item.dialogs)
            notes = [n for n in row["notes"] if n not in {f"browser prompt: {p}" for p in prompts}]
            body += "".join(f"<p><b>Note:</b> {text(note)}</p>" for note in notes)
            body += "<p><b>The browser asked:</b></p>" if item.dialogs else ""
            body += "".join(f"<blockquote>{text(asked)}</blockquote>" for asked in prompts)
            body += _figures(item.pictures)
        body += "</section>"
    for letter, view in _lettered(pages):
        body += f"<section><h2>{letter}. {text(view.name)}</h2>"
        if earlier is None:
            body += _figures(view.pictures, " view")
        else:
            pictures = _paired(view, earlier.views)
            if len(pictures) < 2 * len(view.pictures):
                body += "<p>Not every picture has one from before the change: the page is new, "
                body += "or the steps do not reach it there.</p>"
            body += _figures(pictures, " pairs")
        body += "</section>"
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width"><title>Review sheet</title>'
        f"<style>{SHEET_STYLE}</style><h1>Review sheet</h1><p>{text(summary)}</p>"
        "<p>Reply with a step number or page letter and what is wrong. Tall pages are cut short "
        "here: click a picture to see all of it, and again to close.</p>"
        f'{body}<dialog><img alt=""></dialog><script>{SHEET_SCRIPT}</script></html>'
    )


def _lettered(pages: list[View]) -> list[tuple[str, View]]:
    """A to Z, then A2 to Z2."""
    return [
        (chr(65 + n % 26) + (str(n // 26 + 1) if n > 25 else ""), view)
        for n, view in enumerate(pages)
    ]


def _load(path: Path) -> None:
    spec = importlib.util.spec_from_file_location("browser_check_steps", path)
    if spec is None or spec.loader is None or not path.is_file():
        raise CannotRun(f"{path} is not a Python file")
    spec.loader.exec_module(importlib.util.module_from_spec(spec))
    if not STEPS:
        raise CannotRun(f"{path} has no @step function")


def _stopped(_signal: int, _frame: object) -> None:
    sys.exit(2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("steps", type=Path, help="the file of @step functions")
    parser.add_argument("--of", type=int, required=True, help="how many steps the list has")
    parser.add_argument("--out", type=Path, required=True, help="an empty folder for the run")
    parser.add_argument("--seed", action="append", default=[], help="arguments to python")
    parser.add_argument("--base", help="the commit before the unit, for its pages as they were")
    parser.add_argument("--sqlite", action="store_true", help="even where Postgres 16 is there")
    given = parser.parse_args(argv)
    # A stopped run still stops its servers and deletes its Postgres.
    signal.signal(signal.SIGTERM, _stopped)
    try:
        _load(given.steps)
        out = prepare(given.out)
        shutil.copy(given.steps, out / "steps.py")
        earlier = None
        if given.base is not None:
            earlier = earlier_run(given, out)
            STEPS.clear()  # and read again: a steps file may keep what it saw
            _load(given.steps)
        with (
            databases(out, sqlite=given.sqlite) as (urls, database),
            serving(out, given.seed, urls) as base,
        ):
            done = drive(base, out)
    except CannotRun as exc:
        print(f"could not run: {exc}", file=sys.stderr)
        return 2
    return 0 if report(done, given.of, out, database, earlier) else 1


if __name__ == "__main__":
    # The steps file imports this module by name, so run that copy's `main`.
    from browser_check import main as run

    sys.exit(run())
