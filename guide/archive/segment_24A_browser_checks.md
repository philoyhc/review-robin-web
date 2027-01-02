# Segment 24A — The agent's browser checks

**Opened:** 2026-12-31 · **Theme:** the agent's run of a browser checklist gets closer to what production does · **Related:** `.claude/skills/browser-check/SKILL.md`, `tools/browser_check.py`, `rrw_sdd_in_practice.md` §6

**Closed 2027-01-02**, both items, at the author's ask. What follows it is in `guide/practice_update_dec2026.md`.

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
- Built as planned, in one PR (#4565).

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
- The brief's other items: conventions as code, and shared page helpers. The length of the author's own sitting is Item 2.

### Doc impact

- `tools/README.md` — the `browser_check.py` row: Postgres by default, SQLite when there is none, `--sqlite`.
- `.claude/skills/browser-check/SKILL.md` — the results given to the author name the database and version.
- `new_project_practices_setup.md` — the harness's "adapt" note names the Postgres set-up.

## Item 2 — The review sheet, so the walk becomes optional

**Ruled 2026-12-31**, on a sample sheet.

### Opportunity

After the agent's run, the author walks the whole list again. On AD3 both runs passed the same steps, and the author still raised four things: a missing gap, two sets of buttons live too early, and a rule worth reconsidering. Each could be seen in a picture taken at the right moment, with the result beside it. The clicking was not what found them. The run's present screenshots mostly show a step's end, which misses the two about buttons.

### Decision

The run also writes a **review sheet**: one self-contained HTML file the author scrolls through instead of walking the list. The author answers by step number *(by the picture's number since 2027-01-01)*. The walk stays available, and stops being required for what the sheet can show.

- **At the top:** each step that did not plainly pass, in the list's order, each with no picture before or after, and any page that scrolls sideways.
- **Each step:** what was done, what was expected, pictures before and after, and the wording of each browser prompt.
- **Each page the unit changed:** desktop (1280px) and phone (390px), light and dark, and locked and unlocked where it has a lock.
- **Each of those pages as it was before the unit**, beside how it is, so that a change nobody meant is visible. *(Added 2026-12-31, the author's ruling on the brief's item 5; above it, not beside it, since 2027-01-01.)*

**A second agent only looks.** After the run, a fresh agent reads the pictures against `spec/ui_elements.md` and says what a person would find wrong or odd. AD3's missing gap was in the run's own pictures, and nobody looked. What it reports is evidence for the author, not a verdict. *(Added with the same ruling.)*

**Still walked in a browser:** real sign-in, mail and anything on Azure, always; a new page or flow, once, since a picture does not show that something is awkward or slow; and whatever the author chooses.

**The switch is earned.** For the next two units the author reads the sheet first, then walks the list as now, and `Status` records what only the walk found. Then the author rules. *(For AD7B, the author reads only the sheet: ladder item 2.)* The agent never makes the switch itself.

Rejected:

- **Results only, no pictures** (the brief's stage 2). A table of passes shows only what the list asked, and three of AD3's four were things it did not ask.
- **A video of the run.** It takes as long to watch as to walk, and cannot be answered by number.
- **Comparing pictures with the last run automatically.** Every intended change would be reported as a difference.

### Semantics

- **A step with no before picture, or with neither an after picture nor a page,** is listed at the top, so it is not taken for a complete one.
- **A page that does not load again**, or goes elsewhere, blocks its step rather than being pictured.
- **A step that differs** keeps its pictures and shows what was seen.
- **Before means before the control is ready**: ahead of the tick, or of *Unlock*.
- **The sheet is sent in the session and not committed.** It holds seeded data only.
- **Sign-off:** a register row is ticked on the author's word after reading the sheet, and says it was read rather than walked.

### Judgment calls — decided

- **The earlier pictures come from running the same steps on the earlier code**, not from opening an address: a page's state is what the steps made it. A step that fails there is not a finding, and a page it never reached is said to have no earlier picture.
- **What the conventions pass and the looking agent found comes with the sheet, not inside it**, apart from sideways scrolling, which the tool sees. They cite its picture numbers.
- **No before picture is listed, not failed.** Some steps only look at a page.
- **Sideways scrolling is listed at the top, and does not make a step differ.** Whether a convention should is the brief's item 3.
- **The sheet reads straight down** (author, 2027-01-01, after AD7A): always a number, what to look for (one thing or several), the whole picture, and a rule. Before comes ahead of now, desktop ahead of phone, and dark mode is folded. Side by side, pictures were small and confusing on a laptop.
- **A phone is 390px**, not the 700px `tools/css_parity_check.py` samples, which is there to sit below one breakpoint.

### Blast radius (measured)

Taken 2026-12-31 at `7221416a7`.

| What | Count | Command |
|---|---|---|
| Rule documents that say who verifies | 4 | `constitution.md` Article IV, `rrw_sdd_in_practice.md` §6.6, `CLAUDE.md` and its twin |
| Skills that hand the author a list | 2 | `browser-check`, `babysit-merge` |
| Changes under `app/`, a package or `alembic/` | 0 | — |

### Status

Built as planned: #4566, then #4578, which set the sheet's format after the author read the first one; the ruling's wording in #4586.

- **The two units.** AD7A: the walk found nothing that the sheet should have shown. AD7B: the author read only the sheet and accepted all 57 pictures, so there was no walk to compare with (the two plans in `applydesk/guide/archive/`).
- **What the trial changed:** pictures run straight down, each under what to look for, because side by side they were small and confusing on a laptop.
- **Ruled 2027-01-02: the walk is optional**, with three things still done by hand: anything on Azure, a new page or flow once, and any step the sheet could not show.
- **`diff-reviewer`:** four reads of the tool, all acted on. #4566: nine points, then six; the main ones were that a page that failed to reload was pictured as if it were fine, and that two views of one name were paired with the wrong earlier picture. Two low ones were left: a second stop signal can leave the earlier code's files in the run's own folder, and a steps file edited mid-run is saved as it was before. #4578: a gap in the tests, then a step's expected result that had dropped off the sheet and a picture that could have nothing to look for. #4586 was prose, so no read.
- **`spec-writer` at the close**, over both items: four small corrections, in the skill and the practice kit's guide, and no contradiction found.

### PR ladder

1. **PR 1 — The sheet, and the looking agent.** Lands: before and after pictures, the changed pages' views, `--base` and the HTML file in `tools/browser_check.py`; the looking agent's rules and the hand-over in the `browser-check` skill. Must not touch: who walks what.
2. **Two units on both.** No PR. They are Apply Desk's AD7A, then AD7B, which has the new page (author, 2026-12-31). Each unit's `Status` records what only the walk found. *AD7A, closed 2027-01-01: nothing (`applydesk/guide/archive/segment_AD7A_outcomes.md`).* **For AD7B the author reads only the sheet** (author, 2027-01-01): a walk of it is the author's to choose, and `Status` records what the sheet could not settle. Real email is still checked on Azure. *AD7B, closed 2027-01-02: the author accepted every picture without a walk; only real email was left to check (`applydesk/guide/archive/segment_AD7B_messages.md`).*
3. **PR 2 — The walk becomes optional**, only on the author's ruling. Lands, in this order: the practice document, an annotation to Article IV, `CLAUDE.md` and its twin, the two skills. The author approves the wording before it merges.

### Definition of done

- `tests/unit/test_browser_check.py` holds that the sheet gives every picture its number, what to look for and a rule; lists every step, names at the top those that did not pass, and names a step with no before picture; and that a page is shown under how it was, or said to have no earlier picture.
- AD7A's `Status` says what the walk found that the sheet did not, and AD7B's what the sheet could not settle.
- The author's ruling is recorded here, with its date.
- `### Doc impact` section present and current
- `python3 tools/close_check.py 24A.2` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `### Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row (when the last item closes)

### Open questions

Answered by the author, 2026-12-31:

- The sample's format is right.
- The trial is two units, one of them with a new page.
- The walk becomes optional if neither walk finds something the sheet should have shown and did not. **Ruled 2027-01-02: the walk is optional.** AD7B had no walk, so it shows that the sheet can be used alone, not that it missed nothing; the author ruled knowing that. Still walked: as the Decision says.

### Out of scope

- From the brief's item 5, for the author after the trial: its tiers by kind of unit, showing the other pages unchanged with `tools/css_parity_check.py`, moving the look to a release, and recordings.
- Judging layout by program. The conventions the brief wants as code are its own item 3.
- Any change to what is checked on Azure.

### Doc impact

- `rrw_sdd_in_practice.md` — §6.6: what the sheet replaces and what is still walked.
- `constitution.md` — Article IV: an annotation that reading the sheet counts as the author's look, and where it does not.
- `CLAUDE.md` — "Where work runs": the sheet, and when the walk is owed.
- `AGENTS.md` — its twin.
- `.claude/skills/browser-check/SKILL.md` — before and after pictures, the sheet, the looking agent, the hand-over.
- `.claude/skills/babysit-merge/SKILL.md` — the hand-off report sends the sheet.
- `tools/README.md` — the `browser_check.py` row names the sheet.
