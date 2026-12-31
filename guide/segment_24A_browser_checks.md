# Segment 24A — The agent's browser checks

**Opened:** 2026-12-31 · **Theme:** the agent's run of a browser checklist gets closer to what production does · **Related:** `.claude/skills/browser-check/SKILL.md`, `tools/browser_check.py`, `rrw_sdd_in_practice.md` §6

Items close independently. Item 1 is planned; later items are added when the author rules on them.

## Item 1 — Run on Postgres

### Opportunity

`tools/browser_check.py` runs the app on SQLite. Production runs on Postgres. On 2026-12-31 Codex found a deadlock in #4561 that only Postgres has, and which SQLite's single writer hides; other differences, such as sort order and boolean and date handling, can show on a page the same way. A run whose results say "pass" should say which database that was on, and it should be the production one when it can be.

### Decision

The harness starts its own Postgres 16 for the run, on a free loopback port, and deletes it afterwards. It is the default. Where the machine has no Postgres 16, the run uses SQLite as now. `results.md` and the closing line name the database and its version, and say so when it fell back. `--sqlite` asks for SQLite outright.

Tried in the agent's container on 2026-12-31: creating and starting the server took under a second, all three migration chains 4 seconds, and the Apply Desk seed ran unchanged.

Rejected:

- **Taking a database URL.** It would need a guard against a deployed database, as `tools/bench_roster_scale.py` has. A harness that accepts no URL has nothing to guard.
- **Using a Postgres that is already running.** It would break the rule that a run never meets a database that existed before it.
- **Docker.** The agent's container has the server's binaries already, and not a running Docker.

### Semantics

- **Finding Postgres.** `/usr/lib/postgresql/16/bin`, then `initdb` on `PATH` if it reports version 16. Any other major version counts as none, because CI tests 16.
- **None found:** SQLite, and the results say "SQLite (no Postgres 16 on this machine)".
- **Found, but it will not start:** the run stops with exit 2 and the server's log. It does not fall back, since that would hide a broken set-up behind a pass.
- **Running as root.** `initdb` refuses root, so the server runs as the `postgres` user when the harness is root. That user cannot read the scratch folder, so the data goes in a new folder under the system's temporary directory. The server's log goes in `--out`.
- **The three apps** each get their own database in the one server, as they get their own file on SQLite.
- **Sort order.** The server is created with ICU `en-US` rules, so text sorts `a A b B`. The container's only system locales sort `A B a b`, as SQLite does, which would leave that difference untested. The deployed database's own setting is not recorded here; a page whose order matters still needs a look on Azure.
- **The end of the run**, including a failed step, an error or Ctrl-C: the server is stopped and its folder deleted. A killed harness can leave both behind; the folder's name starts `browser-check-pg-`.

### Judgment calls — decided

- The data folder is outside the scratch folder, which departs from the brief: the `postgres` user cannot reach it there.
- `fsync` is off: the data is thrown away.
- No test in CI starts the server. The existing tests leave starting the app to the run itself, and this follows them.

### What it will not find

The harness drives one browser window, one step at a time. It will find a page that breaks or sorts differently on Postgres. It would **not** have found the #4561 deadlock, which needs two people submitting at once. That stays with `applydesk/tests/test_postgres_locks.py` and tests like it.

### Blast radius (measured)

Taken 2026-12-31 at `378ea10d5`.

| What | Count | Command |
|---|---|---|
| Uses of `environment(` in the harness and its tests | 3 | `grep -rn "environment(" tools/browser_check.py tests/unit/test_browser_check.py \| wc -l` |
| Documents that describe the harness's databases | 3 | `tools/README.md`, `new_project_practices_setup.md`, `.claude/skills/browser-check/SKILL.md` |
| Changes under `app/`, a package or `alembic/` | 0 | — |

### Status

- **Real run (2026-12-31).** The six resubmission steps from #4561 pass on PostgreSQL 16.16 and on SQLite 3.45.1; no server and no `browser-check-pg-` folder remained.
- **`diff-reviewer`:** one read, five findings, all fixed. The main one: a second Ctrl-C during the cleanup could leave the server or its folder, so signals are now ignored until the cleanup ends.

### PR ladder

1. **PR 1 — The Postgres option.** Lands: the server's start and stop, the database line in the results, `--sqlite`, unit tests, and the three documents. Must not touch: application code, migrations or CI.

### Definition of done

- `tests/unit/test_browser_check.py` holds that every database URL the app is given is loopback or a file in the run's folder; that no Postgres 16 means SQLite and says so; and that a server that will not start stops the run.
- One real run of the resubmission steps from #4561 passes on Postgres and on `--sqlite`, and `Status` records both.
- After that run, no `postgres` process the harness started and no `browser-check-pg-` folder remains.
- `### Doc impact` section present and current
- `python3 tools/close_check.py 24A.1` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `### Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row (when the last item closes)

### Open questions

None.

### Out of scope

- Two browser windows acting at once in one step. Worth its own item if a finding shows the need.
- Running the harness in CI. The steps files are written per checklist and not committed.
- The brief's other items: conventions as code, shared page helpers, and the length of the author's own sitting, which waits for the author's ruling.

### Doc impact

- `tools/README.md` — the `browser_check.py` row: Postgres by default, SQLite when there is none, `--sqlite`.
- `.claude/skills/browser-check/SKILL.md` — the results given to the author name the database and version.
- `new_project_practices_setup.md` — the harness's "adapt" note names the Postgres set-up.
