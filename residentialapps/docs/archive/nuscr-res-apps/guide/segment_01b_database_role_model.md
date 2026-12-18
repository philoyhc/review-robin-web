# Segment 01b — Database role model and the isolation gates

> **Retired 2026-12-18. Superseded design history, not a contract.**
> Copied unedited below this banner from `philoyhc/nuscr-res-apps` at
> commit `96eef85` (2026-10-09), an earlier standalone start on the
> residential platform that never got past its foundations. Residential
> Apps was designed afresh and reversed some of what follows (two
> databases, not four schemas; entitlement, leave types and approval
> routing owned by Leave, not core). The contract is
> `residentialapps/spec/`; open work and rulings are in
> `residentialapps/guide/todo_master.md`. Paths below are relative to the
> source repository; this folder keeps its tree, and its `README.md`
> lists what is kept for its reasoning and what was reversed.

**Opened:** 2026-09-20 · **Theme:** turn `spec/architecture.md` §3 from prose a reader is trusted to respect into checks that run · **Related:** `guide/archive/segment_01a_repository_initialization.md`, `spec/architecture.md`, `docs/database.md`

## Opportunity

`spec/architecture.md` §3 is this platform's data-security design: a
least-privilege database role per module (§3a), an absolute prohibition on
queries joining `support.*` to a peer domain (§3b), and application-layer
authorization on top (§3c). Six live documents state it. **Nothing enforces
any of it.** `docs/database.md` lists the roles under `Owed`, and the
repository contains no role, no grant, and no test that a role cannot reach
a schema it should not.

The default test dialect makes this worse rather than neutral. SQLite has no
schemas, so `app/db_schemas.py` collapses all four to one namespace — which
means a query joining `support` to `leave` runs green locally and nothing
notices. §3b is currently enforced by review, which is to say by whoever
remembers. `docs/database.md` already says so; this segment is the answer to
it.

The window is now, and it closes. Measured: **3 of 124 tests touch a
database**, and no domain table exists. The grant matrix is schema-level, so
it is provable today with nothing to grant on — verified against Postgres 16
before this plan was written:

```
leave->leave  USAGE  | t      leave->support USAGE | f
leave->core   USAGE  | t      leave->events  USAGE | f
leave->leave  CREATE | f      leave->public  CREATE| f
```

Every table that lands before the roles exist is a table that was never
gated.

## Decision

Provision four login roles **outside** the migration chain, assert the whole
grant matrix on the Postgres test path, and catch the source-code half of §3b
with a static gate that runs on both dialects.

**Roles are environment provisioning, not migration.** Granting requires the
owner role, and §3a says the application never routinely holds it — so a
migration that granted would have to run as exactly the principal the design
excludes. An idempotent script, run by `ci-postgres` and by whoever
provisions an environment. *Rejected:* a grant migration, for that reason;
`docs/database.md` already records the omission as a decision rather than a
gap, and this segment honours it.

**Default privileges for a role's own schema; explicit grants on `core`.**
`ALTER DEFAULT PRIVILEGES` in the module's own schema, so a table created
next year is covered without anyone re-running anything — **except an
append-only table**, which §3a carves out of the wildcard and which
therefore must not inherit `all` by being created. That is every audit
table, and now `leave`'s adjustment ledger (`spec/ra_leave.md`). Rung 1
owns the mechanism (a narrower default, or a default plus an explicit
revoke); either way each such table's actual grants are asserted, not
assumed. **Not in `core`**:
measured, a schema-wide default grant there gives the role `SELECT` on
every future `core` table — `core_audit`, `core_notification` and
`core_file` included, none of which a domain may read at all —
where §3a says "its own schema plus the `core` tables it **needs**". So
`core` is granted table by table from a declared per-module set, and a
test asserts each role's actual `core` grants equal that set, which is the
gate that keeps the forgotten-step risk from being silent. *Rejected:* the
same blanket default in `core` for symmetry; it is the exact disclosure
`core`'s exclusion rule exists to prevent, reached through privileges
instead of through a column.

*Rejected:* **waiting for tables.** The matrix is schema-level and provable
now; deferring means writing the role model under the pressure of a domain
build, with every table landing before then ungated.

*Rejected:* **one application role plus §3c alone.** §3c is explicit that
database privileges are the floor and the application check is additional, so
that two independent mechanisms must fail before a disclosure. One role
removes the floor and leaves one mechanism.

## Semantics

**Provisioning runs *after* the schemas exist, never before.** Measured: a
grant lives on the schema object, so `DROP SCHEMA ... CASCADE` takes it
with it — `USAGE` reads `t` before the drop and `f` after the recreate.
The suite's Postgres fixture drops all four schemas and `public` before
applying the chain (`tests/conftest.py`), so provisioning ahead of
`pytest` would grant on schemas the fixture then destroys, and the
assertions would run against fresh schemas with no grants at all. Both
`ci-postgres` and the fixture therefore provision **after** the migration.

**Second run.** The script is idempotent. `CREATE ROLE` errors on an existing
role, so it guards on `pg_roles`; grants and `ALTER DEFAULT PRIVILEGES` are
idempotent by nature.

**Teardown.** Measured: `DROP ROLE` fails while any grant survives —
`role "probe_leave" cannot be dropped because some objects depend on it`. So
a teardown path revokes (or `DROP OWNED BY`) first. The script never drops in
a deployed environment; CI's container is fresh each run.

**A fifth schema does not become readable because it was created.** `PUBLIC`
is revoked at the database and `public` schema level, and default privileges
are granted per schema by name, so a new schema needs an explicit grant.

**Credentials.** Each role needs its own. CI uses literals in the workflow; a
deployed environment supplies them per role through settings. Neither lands
in the repository.

**On SQLite the privilege tests cannot run at all.** They skip with an
explicit reason naming the dialect — never silently, and never by passing
vacuously.

**The §3b import gate reads source, not a database.** An import of
`app.support` from anywhere under `app/leave/` or `app/events/` fails it.
`app/web/` is §3b's documented exception and is excluded **by name**, so the
exception cannot quietly widen.

## Judgment calls — decided

- **2026-09-20.** Roles provisioned by a script rather than a migration — §3a excludes the owner role from the application's routine path, and a granting migration would need exactly that principal.
- **2026-09-20.** Schema-level assertions before table-level ones. They are provable with zero tables, and they are what a later table or schema inherits; table grants follow from default privileges rather than being restated.
- **2026-09-20.** The §3b import gate runs on both dialects, because it reads source rather than a database — so the fast local loop catches the common violation even though the query half cannot run there.
- **2026-09-20.** Per-role engines land with the tests that consume them, not ahead of them. A registry with no caller is speculative; the privilege tests are a real caller.
- **2026-09-20.** The denials are asserted as explicitly as the grants. A matrix test that checks only what a role *can* reach passes unchanged when a role can reach everything.

## Blast radius (measured)

Measured 2026-09-20, on `db53993`, before the first slice.

| What | Count | Command |
|---|---|---|
| Python files under `app/` | 10 | `git ls-files 'app/*.py' \| wc -l` |
| Tests that touch a database | 3, in 1 file | `grep -rnE 'def test_[a-z_]*\((db\|engine)' tests/ \| wc -l` |
| Live documents stating the role model | 6 | `grep -rln '3a\|least-privilege' spec/*.md docs/*.md *.md` |
| Rows under `Owed` in `docs/database.md` | 5 | `sed -n '/^## Owed/,$p' docs/database.md \| grep -c '^\| '` |
| Steps in the Postgres job | 8 | `grep -c 'name:' .github/workflows/ci-postgres.yml` |
| Tables any role could be granted on | 0 | `python3 tools/check_schemas.py --expect present` |

The radius is small because the application is. The risk in this segment is
not breakage but writing a role model that reads well and grants wrongly,
which is why every cell of the matrix is asserted rather than sampled.

## Status

*A running log of slices landed outside the ladder; it compacts to
intended-versus-done at the close. Rung 1 has not started.*

**2026-09-20 — the approval table names.** `leave.approval_decision` and
`events.approval_decision` became `leave.application_decision` and
`events.proposal_decision`, and "a table name exists once platform-wide"
became a `CLAUDE.md` convention rather than a footnote to approvals
(`docs/database.md`, "One name per table"). Outside the ladder because
rung 1 must not touch `app/` or `tests/` and this touched both. **One
read, ten findings, all correct;** two changed the work: the gate
compared names case-sensitively, so `remark` and `Remark` passed it and
then collided in the fixture, and the rule was stated unconditionally in
three documents while only `docs/database.md` recorded that it holds just
while SQLite is the default dialect.

**2026-09-24 — the role and audit model** (PR #9). §3a gained the fourth
`platform` role and the verb matrix, under the rule that the database
role follows the *module*, not the person; a new §3d carries the
cross-domain read chokepoint and audit riding with the initiating module,
the symmetric alternative declined with its cost in
`design_rationale.md`. **For this plan:** rung 1 provisions four roles
and asserts a matrix §3a already states, and `Decision`'s blanket default
privileges gained their exception. **Five findings across two readers** —
`spec-writer` found three cross-reference defects, then Codex found two
it had passed, one being a wildcard grant that let the `support` role
erase the audit row §3d makes its own read conditional on.

**Two further slices landed outside the ladder and are recorded
elsewhere.** `core`'s scope rule with the entitlement's placement
(2026-09-24, PR #10) and the adjustment ledger with per-schema
notifications and file metadata (2026-09-29, PR #11) are author rulings
about §4, §5 and §8 — the `core` contract and the Leave domain model, not
§3's role model, which is this segment's theme. They set contracts for
segments `guide/todo_master.md` has not opened yet, so they live in
`guide/decisions.md` with their reads and their open questions.

What they changed **here** is small and already folded in above: §3a's
matrix lost its one cross-schema cell and gained rows for
`core_notification` and `core_file`, and `Decision`'s append-only
carve-out now covers `leave`'s adjustment ledger as well as audit.

## PR ladder

1. **PR 1 — the four roles, and the script that provisions them.** Lands
   `tools/provision_roles.py` <!-- path-ref-ok --> (idempotent; `CREATE ROLE`
   guarded on `pg_roles`, `REVOKE` from `PUBLIC`, per-schema `GRANT USAGE`
   and `ALTER DEFAULT PRIVILEGES`) for `platform`, `support`, `leave` and
   `events` — matching the matrix `spec/architecture.md` §3a already
   states — the `ci-postgres` step that runs it **after**
   `alembic upgrade head` and before the suite, and the `docs/database.md`
   rows that leave `Owed`. **Must not
   touch:** `app/`, `tests/`, the migration chain.
2. **PR 2 — per-role engines, and the assertions.** Lands per-role
   credentials in `app/config.py`, a role registry in `app/db_session.py`,
   the fixture step that re-provisions after the chain (the reset drops
   the schemas the grants live on), and the tests asserting **every cell**
   of the matrix,
   denials included — each role reaches its own schema plus `core`, reaches
   no peer domain, holds no `CREATE` anywhere, and `PUBLIC` holds nothing.
   Skipped with a named reason on SQLite. **Must not touch:** the migration
   chain, `tools/provision_roles.py` <!-- path-ref-ok -->.
3. **PR 3 — the static §3b gate.** Lands an AST walk over `app/`: no module
   under `app/leave/` or `app/events/` imports `app.support`, with `app/web/`
   excluded by name. Runs on both dialects. Mutation-checked by planting an
   import and watching it fail. **Must not touch:** application behavior, the
   privilege tests.
4. **PR 4 — the close.** `spec-writer` over the doc-impact specs, `Status`
   compacted, `guide/todo_master.md` entries deleted, plan archived with
   its index row. **Must
   not touch:** anything PR 1–3 landed.

## Definition of done

- `python3 tools/provision_roles.py` <!-- path-ref-ok --> is idempotent: two consecutive runs both exit 0 and the second changes nothing
- every cell of §3a's matrix is asserted by a test, grants and denials alike — four roles, including `platform`
- a domain role holding any verb but `SELECT` on `core` fails the suite; `DELETE` on `core` is held by no role at all
- each role's actual `core` table grants equal its declared set — no blanket default privilege in `core`
- a role holding a privilege §3a does not give it fails the suite — proved by granting one and watching it fail
- an `app.support` import from `app/leave/` or `app/events/` fails the suite — proved by planting one
- `spec/architecture.md` §3a's matrix and the script agree, cell for cell, in both directions
- no row for a database role remains under `Owed` in `docs/database.md`
- `pytest -n auto` and `ruff check .` pass; the Postgres path passes with the roles provisioned
- `## Doc impact` section present and current
- `python3 tools/close_check.py 01b` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- **What pool sizes?** Carried from Segment 01a, and narrowed: the *seam* is decided here — one engine per role — so what remains is sizing, which needs load to measure. Decided by the first slice that serves real traffic.
- **Does `core` get a login role of its own?** *Answered 2026-09-24 by the author: yes.* A fourth `platform` role serves `/core` and is the only role that writes institutional facts; the three domain roles hold `SELECT` there and nothing else. `spec/architecture.md` §3a carries the matrix, and rung 1 provisions four roles rather than three.
- **How do the two approval decision tables coexist, given SQLite has no schemas?** *Answered 2026-09-20 by the author: distinct names.* They are `leave.application_decision` and `events.proposal_decision`, and a table name now exists once platform-wide — the cheapest of the three ways out, since attaching a database per schema loses every cross-schema foreign key and Postgres-only testing loses the no-server loop. `spec/architecture.md` §6 carries the rule and `tests/unit/test_db_harness.py` enforces it.
- **The rulings in `guide/decisions.md` carry four open questions of their own** — the adjustment ledger's effective date, what "charged" means, who delivers a notification, and who reads `core`'s. None waits on this segment.
- **How do per-role credentials reach a deployed environment?** App Service settings, a managed identity per role, or one secret store entry each. Decided with the first deployment, and recorded in `docs/security_posture.md` <!-- path-ref-ok --> when there is one.

## Out of scope

- **Table- and column-level grants.** Nothing to grant on; `ALTER DEFAULT PRIVILEGES` covers tables as they arrive, and restating them per migration is the step that gets forgotten.
- **The query half of §3b** — no query may join `support.*` to a peer. It needs tables to be checkable; the import half lands here, and the query half joins the segment that lands the first cross-domain read.
- **Application-layer authorization (§3c).** Its own segment, with identity; this one delivers the floor it sits on.
- **Nothing** — the table-name question moved *into* this segment at Segment 01a's close rather than out of it; see `## Open questions`.
- **Azure provisioning of the roles in a real environment.** No such environment exists (`constitution.md` IV); the script is written so one can run it.

## Doc impact

- `spec/architecture.md` — §3a gains the explicit grant matrix and the sentence that provisioning is environment work rather than migration work (PR 1).
- `docs/database.md` — the role rows leave `Owed`; a section on provisioning, what the privilege tests assert, and why the matrix is schema-level (PR 1, PR 2).
- `CLAUDE.md` — the gate list gains the privilege matrix tests and the §3b import gate; `AGENTS.md` kept byte-identical (PR 2, PR 3).
- `tools/README.md` — row and detail section for the provisioning script (PR 1).
- `.github/workflows/ci-postgres.yml` — provisioning step before the suite (PR 1).
- `spec/architecture.md` — §6 also: the approval tables take distinct names, and the condition that rule rests on (decision slice, outside the ladder — see `## Status`).
- `design_rationale.md`, `CLAUDE.md` — the names, and the platform-wide naming rule as a convention in its own right (decision slice).
- `docs/database.md` — "One name per table" records the decision beside the measurements that forced it (decision slice).
- `guide/todo_master.md` — delete the segment's queue entry (at close).
- ~~the status file — row per PR as it lands, plus one for the naming decision~~ (retired 2026-10-09)
