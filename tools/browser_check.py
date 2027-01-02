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
        s.shot("the row", row, look="The row reads Closed, and its button is gone")
        # Each a fresh load: views(name, look, ready) to redo an Unlock.
        s.views("The Lobby", ["The closed row is dimmed", "The count says 3 open"])

DIR must be empty or absent, and outside the repository. The app runs on a
Postgres 16 server of the run's own, on this machine only and deleted at the
end, or on new SQLite files in DIR where there is no Postgres 16 or with
`--sqlite`. The results name which. It takes no database address, so it cannot
meet a database that was there before. The app gets none of this shell's settings and does not
serve from the repository, so it has no `.env`: no mail account, no directory.
Its proxies, and the browser's, point at a closed port as well. A page's own
request to another host is refused, and listed with its step.

Writes DIR/results.md, DIR/results.json, DIR/shots/ and DIR/sheet.html, one
file for the author to read: what to look at first, then each picture in walking
order, always as its number, what to look for in it, the picture, a rule. With `--base COMMIT`,
the code before the unit, the same steps run first on that code, and each page
is shown as it was, then as it is; those steps are not checked. With `--pages START`
as well, the pages that links reach from START are measured on both, before the
steps, and every difference is listed and shown (`tools/page_survey.py`): the pages
the unit did not mean to change should have none. A step is *pass* or
*differs* by its `ok` checks, and *differs* too when its page had a script
error, asked another host for something or broke a convention
(`tools/page_conventions.py`: its buttons, on every page that loads, at each
picture and at the step's end; its width, at the step's end); *needs a person* when it says so;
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
import re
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
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from textwrap import shorten
from typing import TYPE_CHECKING, Any

import page_conventions
import page_survey

if TYPE_CHECKING:
    from playwright.sync_api import Browser, Dialog, Locator, Page, Route, ViewportSize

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
#: Asks a page what it breaks once its own scripts have run.
ON_LOAD = (
    "window.addEventListener('load', () => setTimeout(() => {"
    f"const broke = ({page_conventions.CONVENTIONS})();"
    "if (broke.length) window.rrwBroke(broke);}, 50));"
)


class CannotRun(Exception):
    """The run could not start; nothing was checked."""


@dataclass
class Picture:
    caption: str
    file: Path
    before: bool = False
    #: One part of a page rather than the page, shown at its own size.
    part: bool = False
    #: What the author is to look for in it.
    look: list[str] = field(default_factory=list[str])


@dataclass
class View:
    """A page the unit changed, at each width and in each theme."""

    name: str
    step: int = 0
    pictures: list[Picture] = field(default_factory=list[Picture])
    #: By caption, how far the page scrolls sideways.
    sideways: dict[str, int] = field(default_factory=dict[str, int])
    look: list[str] = field(default_factory=list[str])
    address: str = ""


def _listed(look: str | Sequence[str]) -> list[str]:
    return [look] if isinstance(look, str) and look else list(look)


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
    #: What a page broke of `tools/page_conventions.py`, with the page's address.
    conventions: list[str] = field(default_factory=list[str])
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

    def before(
        self, what: str = "", of: Locator | None = None, look: str | Sequence[str] = ""
    ) -> None:
        """The page, or one part of it, before the step's action: before the
        tick or the *Unlock* too, where a control should still be off.
        ``look`` is what the author is to look for; ``what``, if not given."""
        look = _listed(look) or _listed(what) or ["How it is before the step"]
        self._take(f"Before: {what}" if what else "Before", of, look, before=True)

    def shot(
        self, what: str = "", of: Locator | None = None, look: str | Sequence[str] = ""
    ) -> None:
        """The same, after it; ``look`` is what the step expects, if not given."""
        self._take(f"After: {what}" if what else "After", of, _listed(look))

    def broke(self, what: list[str], address: str = "") -> None:
        """Each convention the page at ``address`` breaks, once a step."""
        path = (address or self.page.url).removeprefix(self.base).split("#")[0]
        self.conventions += [
            said for one in what if (said := f"{one} ({path})") not in self.conventions
        ]

    def _take(
        self, caption: str, of: Locator | None, look: list[str], *, before: bool = False
    ) -> None:
        self.broke(page_conventions.broken(self.page))
        suffix = f"-{len(self.pictures) + 1}" if self.pictures else ""
        file = self.shots / f"step-{self.number:02d}{suffix}.jpg"
        if of is None:
            self._whole_page(file)
        else:
            of.screenshot(path=file, type="jpeg", quality=80)
        self.pictures.append(Picture(caption, file, before, of is not None, look))

    def stopped(self) -> None:
        """What the page showed when the step failed, once."""
        if not self.stop_pictured:
            self._take("When it stopped", None, ["Why the step could not go on"])
            self.stop_pictured = True

    def _whole_page(self, file: Path) -> None:
        # From the top: on a scrolled page a sticky bar is drawn over what is
        # below it, and a close-up scrolls the page to its part.
        was = self.page.evaluate("[scrollX, scrollY]")
        self.page.evaluate("scrollTo(0, 0)")
        self.page.wait_for_timeout(100)
        self.page.screenshot(path=file, type="jpeg", quality=70, full_page=True)
        self.page.evaluate("([x, y]) => scrollTo(x, y)", was)

    def views(
        self, name: str, look: str | Sequence[str], ready: Callable[[], object] | None = None
    ) -> None:
        """The page now open, on a desktop and a phone, light and dark, and
        what the author is to ``look`` for on it. Each is a fresh load, and so
        is the page the step goes on with: ``ready`` does again what a picture
        needs, such as *Unlock*."""
        if name in [view.name for view in self.pages]:
            raise ValueError(f"two views called {name}: each needs a name of its own")
        if not _listed(look):
            raise ValueError(f"{name}: say what to look for")
        address = self.page.url
        view = View(name, self.number, look=_listed(look), address=address)
        self.pages.append(view)
        self.viewing = True
        try:
            for theme in ("light", "dark"):
                self._theme(theme)
                for device, size in (("Desktop", DESKTOP), ("Phone", PHONE)):
                    self.page.set_viewport_size(size)
                    self._load(address)
                    if ready:
                        ready()
                    self.broke(page_conventions.broken(self.page))
                    caption = f"{device}, {theme}"
                    file = self.shots / (
                        f"view-{self.number:02d}-{len(self.pages)}-{device}-{theme}.jpg".lower()
                    )
                    self._whole_page(file)
                    view.pictures.append(Picture(caption, file))
                    over = self.page.evaluate("document.documentElement.scrollWidth - innerWidth")
                    if over > 0:
                        view.sideways[caption] = over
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
        if (
            self.outside
            or self.conventions
            or self.script_errors
            or any(not held for _, held, _ in self.checks)
        ):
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
    run's new databases, and proxies nothing answers. Apply Desk's mail clock
    is on, so an email is written and marked sent; a local run's mailer is a
    stand-in, from which nothing leaves."""
    env = {name: os.environ[name] for name in KEPT if name in os.environ}
    env |= urls
    env |= {"APP_ENV": "local", "ALLOW_FAKE_AUTH": "true", "PYTHONPATH": str(tree)}
    env["APPLYDESK_MAIL_CLOCK_SECONDS"] = "1"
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


def seeding(env: dict[str, str], out: Path) -> dict[str, str]:
    """The environment a seed runs in: the public IDs it draws are the same each
    time, and the sample answers that hang on them, so that two runs compare.
    The app itself still draws its own."""
    folder = out / "seeding"
    folder.mkdir(exist_ok=True)
    (folder / "sitecustomize.py").write_text(
        "import random, secrets, sys\n"
        "secrets.choice = random.Random(' '.join(sys.orig_argv[1:])).choice\n"
    )
    return env | {"PYTHONPATH": os.pathsep.join((str(folder), env["PYTHONPATH"]))}


@contextmanager
def serving(out: Path, seeds: list[str], urls: dict[str, str], tree: Path = REPO) -> Generator[str]:
    """The app, migrated and seeded, on a free port. It runs from ``out``, so
    the settings' relative `.env` is not the repository's. The migrations run
    from ``tree``, the code to run, where these databases still win over a `.env`."""
    env = environment(urls, tree)
    for chain in CHAINS:
        _run(["-m", "alembic", "-c", chain, "upgrade", "head"], env, tree)
    for seed in seeds:
        _run(shlex.split(seed), seeding(env, out), out)
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    # An email written with no request names its links by this.
    env["CORDWARE_PUBLIC_ORIGIN"] = base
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


@contextmanager
def chromium() -> Generator[Browser]:
    from playwright.sync_api import Error, sync_playwright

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
        yield browser
        browser.close()


def survey(base: str, out: Path, starts: list[str]) -> page_survey.Survey:
    """The pages links reach from ``starts``, as they are before any step."""
    if not starts:
        return page_survey.Survey()
    with chromium() as browser:
        context = browser.new_context()
        context.set_default_timeout(15000)
        context.route(
            "http*://**/*",
            lambda route: (
                route.continue_() if route.request.url.startswith(base + "/") else route.abort()
            ),
        )
        try:
            found = page_survey.survey(context.new_page(), base, starts, out / "pages")
        except page_survey.NotReached as exc:
            raise CannotRun(f"--pages: {exc}") from exc
    print(f"     {len(found.pages)} pages measured", flush=True)
    return found


def drive(base: str, out: Path) -> list[Step]:
    """Every registered step in order, in one signed-in browser window."""
    from playwright.sync_api import Error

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

    with chromium() as browser:
        context = browser.new_context(viewport=DESKTOP, device_scale_factor=2)
        context.set_default_timeout(8000)
        context.route("http*://**/*", refuse)
        context.on("page", watch)
        # Each page is asked as it loads, and again at a picture and a step's end.
        context.expose_binding(
            "rrwBroke", lambda source, what: done[-1].broke(what, source["page"].url)
        )
        context.add_init_script(ON_LOAD)
        page = context.new_page()
        for number, (title, expected, function) in sorted(STEPS.items()):
            current = Step(number, title, page, base, out / "shots", expected=expected)
            done.append(current)
            try:
                function(current)
                page.wait_for_timeout(100)  # a late script error is this step's
                current.broke(page_conventions.broken(page) + page_conventions.sideways(page))
            except Exception as exc:  # one step's fault must not end the run
                current.error = f"{type(exc).__name__}: {(str(exc).splitlines() or [''])[0]}"
                with suppress(Error):
                    current.stopped()
            print(f"{number:>3}  {current.result}  {title}", flush=True)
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
    survey: page_survey.Survey = field(default_factory=page_survey.Survey)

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
    print(f"on the code at {given.base}, to compare with:")
    try:
        with (
            code_at(given.base, folder / "code") as tree,
            databases(folder, sqlite=given.sqlite) as (urls, _),
            serving(folder, given.seed, urls, tree) as base,
        ):
            surveyed = survey(base, folder, given.pages)
            return Earlier(given.base, drive(base, folder), surveyed)
    except CannotRun as exc:
        raise CannotRun(f"on the earlier code (leave --base out to go without it): {exc}") from exc


class Others:
    """Every page reached by links, against itself on the code before the unit."""

    def __init__(self, was: page_survey.Survey, now: page_survey.Survey, done: list[Step]) -> None:
        self.was, self.now = was, now
        self.same, self.differences, self.alone = page_survey.compare(was, now)
        #: The pages a step showed, by their own address: the run's data is one.
        self.shown = {
            re.sub(r"^https?://[^/]+|#.*", "", view.address): view.name
            for item in done
            for view in item.pages
        }
        self.left = now.left + [f"{why} (before)" for why in was.left if why not in now.left]

    def _on(self, one: page_survey.Difference) -> str:
        """Each page a difference is on, the elements there, and its step's name."""
        said: list[str] = []
        for name, elements in one.pages.items():
            some = f" at {', '.join(elements)}" if any("“" in e for e in elements) else ""
            meant = self.shown.get(self.now.pages[name].address)
            said.append(name + some + (f", shown above as {meant}" if meant else ""))
        return "; ".join(said)

    def __str__(self) -> str:
        differ = len({name for one in self.differences for name in one.pages})
        return (
            f"Of {len(self.now.pages)} pages reached by links, {len(self.same)} are as they were, "
            f"{differ} differ and {len(self.alone)} are on one side only. "
            f"{len(self.left)} kinds of link were not measured, or not all: see results.md."
        )

    @property
    def lines(self) -> list[str]:
        return [
            "",
            "## Every page, against the code before",
            "",
            str(self),
            "",
            *(f"- Differs. {one}. On {self._on(one)}" for one in self.differences),
            *(f"- {name}" for name in self.alone),
            *(f"- Not measured: {why}" for why in self.left),
            *(f"- Same: {name}" for name in self.same),
        ]

    def entries(self) -> list[Entry]:
        """Pages that between them show every difference, each as it was and as
        it is, under all that differs on it."""
        shown: dict[tuple[str, int], None] = {}
        for one in self.differences:
            if not any((name, one.width) in shown for name in one.pages):
                shown[next(iter(one.pages)), one.width] = None
        entries: list[Entry] = []
        for name, width in shown:
            here = [str(one) for one in self.differences if name in one.pages]
            meant = [
                "Whether this was meant: " + shorten(one, 400, placeholder=" … (all in results.md)")
                for one in here
            ]
            for side, pages, look in (
                ("before", self.was.pages, ["How it was, to compare with the next picture"]),
                ("now", self.now.pages, meant),
            ):
                picture = Picture(f"{name}: {side}", pages[name].pictures[width], look=look)
                entries.append(Entry(0, picture.caption, picture.look, picture))
        return entries


def report(
    done: list[Step],
    of: int,
    out: Path,
    database: str,
    earlier: Earlier | None = None,
    others: Others | None = None,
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
        notes += [f"breaks a convention: {what}" for what in item.conventions]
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
    entries = _entries(rows, found, earlier) + (others.entries() if others else [])
    if any(entry.picture for entry in entries):
        lines += ["", "Pictures, by their number in the sheet:", ""]
    lines += [
        f"- {n}. {f'Step {entry.step}. ' if entry.step else ''}{entry.caption}: "
        f"{os.path.relpath(entry.picture.file, out)}"
        for n, entry in enumerate(entries, 1)
        if entry.picture
    ]
    lines += others.lines if others else []
    (out / "results.md").write_text("\n".join(lines) + "\n")
    (out / "results.json").write_text(json.dumps(rows, indent=1))
    sheet = out / "sheet.html"
    sheet.write_text(_sheet(rows, found, summary, entries, others))
    size = sheet.stat().st_size / 1_000_000
    print(f"{summary} {out / 'results.md'}")
    print(f"For the author: {sheet} ({size:.1f} MB)")
    return all(row["result"] in (PASS, PERSON) for row in rows)


SHEET_STYLE = """
:root{color-scheme:light dark;--line:light-dark(#ccc,#555)}
body{font:16px/1.5 system-ui,sans-serif;max-width:1280px;margin:0 auto;padding:24px 16px}
h1{font-size:26px;margin:0}h2{font-size:19px;margin:0 0 8px}p,ul{margin:0 0 8px}
section h2{position:sticky;top:0;background:Canvas;padding:4px 0}
hr{border:0;border-top:2px solid var(--line);margin:32px 0}
blockquote{margin:0 0 8px;padding:8px 12px;border:1px solid var(--line)}
.result{font-size:14px;padding:2px 8px;border-radius:4px;white-space:nowrap;
background:#991b1b;color:#fff}.result.pass{background:#166534}
summary{font-weight:600;cursor:pointer}details[open] summary{margin-bottom:32px}
img{display:block;width:100%;box-sizing:border-box;border:1px solid var(--line);margin-top:16px}
img.phone{width:520px;max-width:100%}img.part{width:auto;max-width:100%}
"""


@dataclass
class Entry:
    """One numbered thing in the sheet: what to look for, and its picture."""

    step: int
    caption: str
    look: list[str]
    picture: Picture | None = None
    page: View | None = None

    @property
    def dark(self) -> bool:
        return bool(self.page and self.picture and self.picture.caption.endswith(", dark"))


def _entries(
    rows: list[dict[str, Any]], found: dict[int, Step], earlier: Earlier | None
) -> list[Entry]:
    """Every picture in walking order: a step's own, then its pages', each page
    light and then dark, and each as it was and then as it is. A step without
    one is still there, to say how it went."""
    entries: list[Entry] = []
    for row in rows:
        number, item = row["step"], found.get(row["step"])
        if item is None:
            entries.append(Entry(number, "Not run", []))
            continue
        # Never nothing to look for: the step's own words, last its title.
        expected = _listed(item.expected) or [what for what, _, _ in item.checks]
        expected = expected or item.person or [item.title]
        mine = [Entry(number, p.caption, p.look or expected, p) for p in item.pictures]
        for view in item.pages:
            mine += _page_entries(view, earlier)
        entries += mine or [Entry(number, "No picture", expected)]
    return entries


def _page_entries(view: View, earlier: Earlier | None) -> list[Entry]:
    was = {
        picture.caption: picture
        for old in (earlier.views if earlier else [])
        if (old.step, old.name) == (view.step, view.name)
        for picture in old.pictures
    }
    entries: list[Entry] = []
    for picture in view.pictures:
        caption = f"{view.name}. {picture.caption}"
        look = list(view.look)
        if old := was.get(picture.caption):
            compare = ["How it was before the change, to compare with the next picture"]
            entries.append(Entry(view.step, f"{caption}: before", compare, old, view))
            look.append("Nothing else has changed from the picture before this one")
        elif earlier:
            look.append(
                "All of it: there is no earlier picture, so the page is new or was not reached"
            )
        now = f"{caption}: now" if earlier else caption
        entries.append(Entry(view.step, now, look, picture, view))
    return entries


def _sheet(
    rows: list[dict[str, Any]],
    found: dict[int, Step],
    summary: str,
    entries: list[Entry],
    others: Others | None = None,
) -> str:
    """The run as one file with its pictures inside, for the author to read.
    Always the same: a number, what to look for, the picture, a rule (author,
    2027-01-01; side by side was small and confusing on a laptop)."""
    text = html.escape
    first = [
        f"Step {row['step']} {row['result']}: {'; '.join(row['notes'])}".rstrip(": ")
        for row in rows
        if row["result"] != PASS
    ]
    for number, entry in enumerate(entries, 1):
        now = entry.page and any(entry.picture is picture for picture in entry.page.pictures)
        over = entry.page.sideways.get(entry.picture.caption) if entry.page and entry.picture else 0
        if now and over:
            first.append(f"Picture {number}, {entry.caption}: scrolls sideways by {over}px")
    for which in ("before", "after"):
        bare = [
            str(n)
            for n, item in sorted(found.items())
            if not any(p.before == (which == "before") for p in item.pictures)
            and not (which == "after" and item.pages)
        ]
        first += [f"No {which} picture: step {', '.join(bare)}"] if bare else []
    if others:
        first += [str(others), *others.alone]
    body = "".join(f"<li>{text(line)}</li>" for line in first) or "<li>Nothing.</li>"
    body = f"<h2>To look at first</h2><ul>{body}</ul><hr>"
    by_step = {row["step"]: row for row in rows}
    said: set[int] = set()
    folding = False
    for number, entry in enumerate(entries, 1):
        if folding and not (entry.dark and entry.page is entries[number - 2].page):
            body += "</details><hr>"
            folding = False
        if entry.dark and not folding:
            body += f"<details><summary>{text(entry.page.name if entry.page else '')}, in dark mode"
            body += "</summary>"
            folding = True
        if not entry.step:  # a page no step is about
            body += f"<section><h2>{number}. {text(entry.caption)}</h2><p><b>Look for:</b></p><ul>"
            body += "".join(f"<li>{text(look)}</li>" for look in entry.look) + "</ul>"
            body += _image(entry.picture, entry.caption) if entry.picture else ""
            body += "</section><hr>"
            continue
        row = by_step[entry.step]
        mark = "result pass" if row["result"] == PASS else "result"
        body += f"<section><h2>{number}. {text(entry.caption)}</h2>"
        body += f"<p>Step {entry.step}. {text(row['title'])} "
        body += f'<span class="{mark}">{row["result"]}</span></p>'
        if entry.look:
            body += "<p><b>Look for:</b></p><ul>"
            body += "".join(f"<li>{text(look)}</li>" for look in entry.look) + "</ul>"
        if entry.step not in said:
            said.add(entry.step)
            body += _told(row, found.get(entry.step))
        if entry.picture:
            body += _image(entry.picture, entry.caption)
        body += "</section><hr>"
    body += "</details>" if folding else ""
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width"><title>Review sheet</title>'
        f"<style>{SHEET_STYLE}</style><h1>Review sheet</h1><p>{text(summary)}</p>"
        "<p>Read down: each number says what to look for, then shows it whole. Reply with a "
        "number and what is wrong. Dark mode is folded under each page.</p>"
        f"{body}</html>"
    )


def _told(row: dict[str, Any], item: Step | None) -> str:
    """Once a step: what the list expects of it, what the run noted, and what
    the browser asked in it."""
    prompts = _counted(item.dialogs) if item else []
    notes = [n for n in row["notes"] if n not in {f"browser prompt: {p}" for p in prompts}]
    told = (
        f"<p><b>The step expects:</b> {html.escape(item.expected)}</p>"
        if item and item.expected
        else ""
    )
    told += "".join(f"<p><b>Note:</b> {html.escape(note)}</p>" for note in notes)
    told += "<p><b>The browser asked:</b></p>" if prompts else ""
    return told + "".join(f"<blockquote>{html.escape(asked)}</blockquote>" for asked in prompts)


def _image(picture: Picture, caption: str) -> str:
    data = base64.b64encode(picture.file.read_bytes()).decode()
    shape = "part" if picture.part else "phone" if picture.caption.startswith("Phone") else ""
    return f'<img class="{shape}" alt="{html.escape(caption)}" src="data:image/jpeg;base64,{data}">'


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
    parser.add_argument(
        "--pages",
        action="append",
        default=[],
        metavar="START",
        help="with --base: compare the pages links reach from this address",
    )
    parser.add_argument("--sqlite", action="store_true", help="even where Postgres 16 is there")
    given = parser.parse_args(argv)
    if given.pages and given.base is None:
        parser.error("--pages compares with the code at --base: give that too")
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
            surveyed = survey(base, out, given.pages)
            done = drive(base, out)
            others = Others(earlier.survey, surveyed, done) if earlier and given.pages else None
    except CannotRun as exc:
        print(f"could not run: {exc}", file=sys.stderr)
        return 2
    return 0 if report(done, given.of, out, database, earlier, others) else 1


if __name__ == "__main__":
    # The steps file imports this module by name, so run that copy's `main`.
    from browser_check import main as run

    sys.exit(run())
