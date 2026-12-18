# Database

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

**How the database works today.** The contract it is held to is
`spec/architecture.md` §3; this page is ship-state, and says plainly
which parts of that contract are in place and which are owed.

## What exists

A migration chain that, once run, gives one PostgreSQL database **four
schemas and no tables**. No deployed database exists yet; what follows
describes what `alembic upgrade head` produces, and is exercised on every
PR by `ci-postgres`.


| Schema | For | Tables today |
|---|---|---|
| `core` | What the institution decides about the platform's users | none |
| `support` | Resident Support Log | none |
| `leave` | RA Leave | none |
| `events` | RA Events | none |

Created by `alembic/versions/0001_create_platform_schemas.py`, the whole
migration chain at the time of writing. The names come from
`app/db_schemas.py`; the migration iterates that constant rather than
restating it, and `tests/unit/test_schema_constants.py` fails if the
constant, the architecture spec and `CLAUDE.md`'s module table stop
agreeing.

## Connecting

One URL, resolved in `app/config.py` and used by every path — the
migrations, the test suite, and the application when there is one. The
suite picks its own (below) and writes it back to `app/config.py`, so a
no-argument `create_db_engine()` under `pytest` reaches the database the
fixtures built and not the file below:

- `DATABASE_URL` when set — what `ci-postgres` and any deployed
  environment supply;
- otherwise `sqlite:///./nuscr_res_apps.db`, a local file.

Engines are built in one place too, `app/db_session.py`, because three
things SQLite needs are easy to get right once and easy to forget
elsewhere: the schema translation below; `PRAGMA foreign_keys=ON`,
without which an `ON DELETE CASCADE` silently does nothing; and a
`StaticPool` for an in-memory database, without which a second thread
gets a new empty one rather than the one under test.

```bash
alembic upgrade head                 # apply
alembic downgrade -1                 # roll back one

# print the DDL without a server — Postgres only, see below
DATABASE_URL=postgresql+psycopg://user:pass@host/db alembic upgrade head --sql
```

Offline mode emits the exact SQL a migration will issue for a dialect,
with no database to connect to. It is how a Postgres-only statement gets
read before it runs anywhere.

**It refuses SQLite, deliberately.** `schema_translate_map` is a
connection execution option and offline mode has no connection — Alembic
has no offline equivalent — so `--sql` against SQLite would print
`CREATE TABLE core.person`: DDL the dialect it was generated for cannot
run, with nothing to say so. `alembic/env.py` raises instead, naming the
fix. `tests/unit/test_alembic_offline.py` pins both halves.

## Testing

Two paths, one suite.

| | Default | `ci-postgres` |
|---|---|---|
| URL | in-memory SQLite | `TEST_DATABASE_URL`, else `DATABASE_URL` |
| Schema from | `Base.metadata.create_all` | the full Alembic chain |
| Parallel | `pytest -n auto` | `pytest -q`, single process |

`tests/conftest.py` owns both. The session-scoped `engine` fixture picks
the path from the URL; `db` gives each test a session on a transaction
that is rolled back on teardown.

The SQLite path skips the migration replay on purpose — it is startup
cost that `create_all` avoids, and `ci-postgres` runs this same suite
with the chain applied on every PR, so nothing goes unexercised. What
`create_all` builds comes from `app/db_base.py`: `MODEL_MODULES` lists
the modules whose import registers tables, and
`tests/unit/test_db_harness.py` fails when a models module on disk is
missing from it — a table absent from the test schema is a green suite
testing nothing.

The Postgres path drops the four schemas and `public` before applying the
chain, since a CI container can carry schema over between retries and a
developer's database carries it over always. Two refusals guard it:

- **`-n` is refused**, because each xdist worker runs the fixture and
  would drop the schema out from under the others. One sentence beats a
  scatter of `UndefinedTable` errors.
- **A remote host is refused unless `TEST_DATABASE_URL` asked for it.**
  Exporting a Postgres `DATABASE_URL` is now the only way to run
  `--sql`, so it is the normal local state — and the next bare `pytest`
  in that shell reaches the drop. Locally that is a scratch database and
  the documented cost; against a remote host it is somebody's data, and
  naming it has to be deliberate.

## SQLite has no schemas

This is the difference that shapes everything below.

`CREATE SCHEMA` does not exist in SQLite. It does **not** follow that
SQLite ignores a schema-qualified name: it reads one as an attached
database and fails.

```
sqlite3.OperationalError: unknown database core
[SQL: CREATE TABLE core.person (...)]
```

So `app/db_schemas.py` defines a `schema_translate_map` for that dialect
only, collapsing all four to `None`, and `app/db_session.py` applies it
to every engine it builds. Postgres gets `core.person`; SQLite gets
`person` in its single file. Without it the local path this page
documents would break the moment the first model declared a schema —
which is a thing to know *before* writing that model, not after.

The schema boundary is therefore **a Postgres-side contract and an
application-side convention** — not something the default test dialect
can enforce either way.

The first migration therefore no-ops on SQLite rather than failing, and
the round-trip that means anything runs on Postgres in `ci-postgres`:
`alembic upgrade head`, then `downgrade base`, then `upgrade head` again.
Both Alembic steps in that job were guarded on `alembic.ini` existing, so
the job was green and inert from the practice kit landing until this
migration; from here it is load-bearing.

Practical consequence: **a test passing on SQLite is not evidence that a
cross-schema rule holds.** `spec/architecture.md` §3b's prohibition — no
query joining `support.*` to `leave.*` or `events.*` — is invisible to
SQLite entirely, because there the four namespaces collapse into one
file. It is enforced by review, and by the privileges below once they
exist.

## One name per table

A consequence of the translation above, and a live constraint on model
design rather than a footnote.

Because SQLite collapses the four schemas to one namespace,
**two schemas may not declare the same table name** while SQLite is the
default test dialect. The approval tables were the first pair to hit it —
`spec/architecture.md` §6 named both `approval_decision` — and the
collision was measured, not predicted:

```
sqlite3.OperationalError: table approval_decision already exists
```

The obvious alternative does not work. Attaching one in-memory database
per schema (`ATTACH DATABASE ':memory:' AS core`) does preserve the
namespaces — and makes SQLAlchemy's SQLite dialect **silently omit every
cross-schema foreign key from the DDL**. Measured: a
`leave.approval_decision.person_id` declared `REFERENCES core.person(id)`
compiles to a plain column, and an orphan insert is accepted with
`PRAGMA foreign_keys=ON`. Every domain table on this platform references
`core`, so that trades one loud failure for a broad silent one.

So the loud failure is kept, and moved earlier:
`tests/unit/test_db_harness.py` fails at design time, naming both
schemas, rather than inside a fixture with the dialect's wording.

**Settled 2026-09-20: distinct names.** Of the three ways out — rename,
attach and give up SQLite-side FK enforcement, or make Postgres the only
test dialect — the author chose the first, and it is the one that costs
nothing else. The approval tables are `leave.application_decision` and
`events.proposal_decision`, named from each domain's own vocabulary
rather than prefixed, and **a table name now exists once platform-wide**.
The rule outlives the pair that forced it, and holds only while SQLite
is the default test dialect. `spec/architecture.md` §6 and `CLAUDE.md`
both carry that condition, so reopening the dialect question means
revisiting all three — and §6 separates what depends on it, the distinct
*names*, from what does not: the two decision rows are distinct tables
by design either way. Remarks are the next
plausible pressure: §6 lists them under *shared* behavior, so they may
well be one table, but if they follow the decision row into two they
collide. `application_decision` carries a second pressure worth knowing
before the first Events model — Events has applications too, for venue
material (`spec/ra_events.md`), and the unprefixed name is now taken
platform-wide by Leave.

**The audit tables are the rule's one stated exception, settled
2026-09-24.** Each schema carries its own audit table
(`spec/architecture.md` §4), which is the same concept four times over —
so there is no per-domain vocabulary to name them from, the way
*application* and *proposal* came from Leave's and Events'. They are
`core_audit`, `support_audit`, `leave_audit` and `events_audit`. This is
not a weakening of the rule: four names, each existing once, which is
what the rule asks for. Measured before choosing, with three same-named
tables declared:

```
{'audit_event': ['events.audit_event', 'leave.audit_event',
                 'support.audit_event']}
```

— `tests/unit/test_db_harness.py` catches it today, with no audit table
in the tree, which is why this case needs no gate of its own. The rule
worth carrying forward: prefix when a concept genuinely repeats across
schemas, and name from the domain when the concept differs. Inventing
four words for one concept would satisfy the letter and lose the reader.

## Where the version table lives

`alembic_version` lands in the connection's default schema — `public` on
Postgres — not in `core`.

This is forced rather than chosen. Alembic creates its version table
*before* running the migration that would create the schema to hold it,
so `version_table_schema="core"` fails on a fresh database:

```
psycopg.errors.InvalidSchemaName: schema "core" does not exist
LINE 2: CREATE TABLE core.alembic_version (
```

Verified against a real Postgres 16, not reasoned about. The alternative
— creating the schemas outside the chain, in `env.py` — would put DDL
where no downgrade can reverse it and stop the chain being the whole
truth about the database's shape, which is a worse trade than one table
in `public`.

It is worth knowing because `spec/architecture.md` §3a restricts default
and public privileges: whatever role runs migrations needs access to
`public` for this table, and that is a migration-time grant rather than
an application-time one. Listed under Owed below.

## Migration portability

Alembic runs against both dialects, and SQLite is the more permissive of
the two. The traps that bite this stack:

- `BOOLEAN DEFAULT 1` — use `sa.true()` / `sa.false()`.
- `WHERE bool_col = 1` — use `IS TRUE`.
- FK constraints are not enforced at `DROP TABLE` time on SQLite — drop
  FKs explicitly first, or recreate them on downgrade.
- Index and FK **name** mismatches between upgrade and downgrade — use
  the *original* names, so a downgrade further back in the chain can
  still drop them.

Every migration must survive both directions on Postgres, which is what
the round-trip checks.

## Owed

| What | Why not yet | Lands when |
|---|---|---|
| Least-privilege roles per execution path — three domain roles plus the platform role for `/core` (`spec/architecture.md` §3a) | Nothing connects as an application yet, and a role model with no application to scope is untestable | The first module opens a connection |
| Restricted default and public privileges | Same | With the roles |
| Any table at all | No domain is being implemented yet (`guide/todo_master.md`) | Its own segment |
| A home for `alembic_version` outside `public`, or a documented grant for it | Alembic creates it before the chain creates any schema | Whenever the role model above is provisioned |

The roles are deliberately **not** provisioned by a migration. Granting
privileges requires the owner role, and §3a says the application never
routinely holds it — so a migration that granted would have to run as
exactly the principal the design excludes. They are environment
provisioning, recorded here so the omission reads as a decision rather
than a gap.
