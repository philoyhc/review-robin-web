# Database

Review Robin Web uses **SQLAlchemy 2.x** with **Alembic** for migrations.

The original implementation contract is Segment 4A's plan,
`guide/archive/segment_04A.md`. This document is the operator-facing how-to.

## Local development

The default `database_url` is `sqlite:///./review_robin_web.db`. SQLite is
sufficient for unit tests and local development.

**Local Postgres is intentionally deferred** (see `guide/archive/segment_05A.md`
§3.5). The repo no longer ships a `docker-compose.yml` for Postgres, and
`docs/local_setup.md` does not require Docker. Postgres-vs-SQLite parity
is enforced by the CI workflow at `.github/workflows/ci-postgres.yml` (every
PR that changes more than prose, and every push to `main` — runs the Alembic
round-trip *and* the pytest suite, less `tests/browser/`, against Postgres,
in three parallel shards)
and by the release's migrate-before-deploy step (`docs/deployment.md`).

If you do need a local Postgres for a Postgres-only investigation, install
any local Postgres 16 you prefer (Postgres.app, Homebrew, native package,
or `docker run postgres:16`), create a database, and set `DATABASE_URL` in
your `.env` to point at it — `.env.example` shows the format.

### First-time setup

```bash
pip install -e .[dev]
alembic upgrade head
```

That creates `review_robin_web.db` in the project root with the full schema.

### Pointing at a different database

`database_url` is read by `app.config.settings` from either `.env` or the
environment, as `RRW_DATABASE_URL` or, when that is unset, `DATABASE_URL`:

```bash
DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/rrw" alembic upgrade head
```

The Alembic `env.py` script reads this same setting, so the same value
applies to migrations and runtime.

## Generating a new migration

```bash
alembic revision --autogenerate -m "describe the change"
```

**Always review the generated migration by hand before committing.** Alembic
autogenerate is good but not perfect — it can miss column-type changes,
mis-order operations, and produce SQLite-incompatible DDL when batch mode is
needed. Run the migration up and down at least once before pushing.

```bash
alembic upgrade head
alembic downgrade -1
alembic upgrade head
```

Migration filenames live in `alembic/versions/`. They are checked in and
should never be edited after they ship in `main` — write a follow-up
migration instead.

## SQLite vs PostgreSQL

Segment 4 keeps every column type cross-dialect so the same migration runs
on both:

| Need              | Used in Segment 4              | Postgres-specific upgrade (deferred) |
|-------------------|-------------------------------|--------------------------------------|
| JSON blob         | `sqlalchemy.JSON`             | `JSONB`                                  |
| Datetime          | `DateTime(timezone=True)`     | n/a                                      |
| Enum-like field   | `String` + Python enum check  | optional DB-level `ENUM`                 |

The Postgres-specific upgrades are **deferred** — they are
destructive, Postgres-only migrations that break the cross-dialect
contract, so they sit outside the in-app feature work. They are
tracked in `guide/deferred_consolidated.md` (the Segment 14A index review
deliberately added plain cross-dialect B-tree indexes only).

Do **not** import from `sqlalchemy.dialects.postgresql` in `app/db/models/` —
those imports break SQLite tests and tie the models to one dialect
prematurely.

## The session lock and its timeout

State-gated saves, lifecycle transitions, operator invitation actions and
the scheduled passes take `SELECT … FOR NO KEY UPDATE` on the session row
(`lock_session` in `app/services/session_guard.py`) and hold it to their
commit. On Postgres the wait for that lock is bounded by
**`LOCK_TIMEOUT_MS`, 5 s** (author, 2026-11-01):

- **Where it is set:** per lock, not per role or connection. `lock_session`
  sets `lock_timeout` with `set_config(…, true)` inside a savepoint, takes
  the lock, then puts the previous value back, so no other statement's
  wait changes.
- **What a timeout answers:** Postgres raises `lock_not_available`
  (`55P03`); the savepoint rolls back, so the caller's transaction stays
  usable, and `SessionBusy` renders the 409 page: "Someone else is
  changing this session right now. Try again in a moment." It is logged
  as `session.lock_timeout`.
- **Why 5 s:** long enough to ride out a normal save or import holding the
  lock, far inside the gateway's 120 s request limit and App Service's
  230 s. The server itself sets no `lock_timeout` or `statement_timeout`.
- **SQLite** never blocks (one writer), so the bound is Postgres-only;
  `tests/integration/test_session_lock_timeout.py` holds the lock in one
  connection and times the other out, in the `ci-postgres` job.

## Tests

The session-scoped `engine` fixture in `tests/conftest.py` creates an
in-memory SQLite database and builds the schema **directly from the ORM
metadata** (`Base.metadata.create_all`) — the deliberate fast path, so a
default `pytest` run does not replay the migration chain. The Alembic
migration chain (`alembic upgrade head` **and** the full `downgrade base +
upgrade head` round-trip) is instead exercised on every PR in the `rrw`
or `full` lane (`tools/ci_lanes.py`, segment 22K) by the
`ci-postgres` job against `postgres:16`, so model/migration drift surfaces
in CI. The same fixture honours `TEST_DATABASE_URL` — and only that, never
`DATABASE_URL`, because on Postgres it **drops and rebuilds the `public`
schema** — so the suite can be pointed at a scratch Postgres locally (see
`docs/local_setup.md` §9 "Postgres parity").

Under xdist (`pytest -n …`) on Postgres each worker runs on its own
database, the named one plus its worker id (`rrw` becomes `rrw_gw0`,
`rrw_gw1`, …), created on first use and reused after, so no worker drops
another's schema (segment 22B). Creating them needs the role in
`TEST_DATABASE_URL` to hold `CREATEDB`; without it, run the suite on
Postgres serially. A serial run uses the named database alone, as before.

Each test gets a per-test transactional session that rolls back on
teardown, so tests do not pollute each other.

## Where Postgres lives

- **Local Postgres for development** — deferred (see §3.5 of
  `guide/archive/segment_05A.md`). SQLite is the local default; install your own
  Postgres only when a Postgres-only bug demands it.
- **Azure Database for PostgreSQL Flexible Server** — the host's,
  migrated by each release before its code starts (`docs/deployment.md`).
  The dormant dev slot's server and deploy workflow (deleted 2026-11-02)
  are recorded with the deployment.
- **Postgres-against-Docker CI** — `ci-postgres.yml` applies and
  round-trips migrations *and* runs the pytest suite, less
  `tests/browser/`, against a `postgres:16` service container, in three
  shards (`postgres (unit)`, which also runs the migrations, and
  `tests/integration` cut in two by file name, at a point measured by time,
  `postgres (integration-a)` and `postgres (integration-b)`; segment
  22I) on every PR in the `rrw` or `full` lane (`tools/ci_lanes.py`); a PR
  touching only `applydesk/` or `utilityapps/` runs `postgres (<lane>)`
  instead, that package's own chain and its lane's tests (segment 22K). The `engine` fixture
  in `tests/conftest.py` honours `TEST_DATABASE_URL` (the job sets it
  from its `DATABASE_URL`) so the same test bodies cover both dialects.

## Adding a new model

1. Add a new file in `app/db/models/`.
2. Re-export the class in `app/db/models/__init__.py` (Alembic autogenerate
   only sees what's been imported onto `Base.metadata`).
3. Run `alembic revision --autogenerate -m "add <thing>"`.
4. Review the generated migration; tighten anything autogenerate got wrong.
5. Apply locally (`alembic upgrade head`), confirm round-trip
   (`alembic downgrade -1 && alembic upgrade head`).
6. Add tests under `tests/db/`.

## Indexes

Most indexes are implicit: every `ForeignKey` column declares
`index=True`, every natural key (`sessions.code`, `users.email`,
`invitations.token_hash`, …) is `unique=True, index=True`, and a
multi-column `UniqueConstraint` (e.g. `assignments
(session_id, reviewer_id, reviewee_id, instrument_id)`,
`session_operators (session_id, user_id)`) also serves as a
B-tree index whose **leading-column prefixes** cover prefix
lookups.

`sessions.public_id` (`String(16)`, not null) is the session's URL
handle: 10 random characters from `23456789abcdefghjkmnpqrstuvwxyz`,
set once by the model default `_new_public_id` and never changed. Its
unique index `ix_sessions_public_id` serves every session URL lookup
(`sessions.get_by_public_id`); `sessions.id` stays the primary key and
the target of every foreign key. Migration `a9d4f2c7e1b8` adds the
column, backfills existing rows, then makes it `NOT NULL` and unique.
It is not exported in any CSV.

`sessions.form_key` (`String(64)`, not null; 19V Item 2) is a random
secret, 32 bytes hex, set by the model default `_new_form_key`: the key
of the review form's page digest (`spec/reviewer-surface.md`, Form HTML
mechanics). No page renders it and no CSV exports it; Duplicate and
Rehydrate draw their own. Migration `c4e8b2f6a1d9` adds and backfills it.

`instruments (session_id, session_seq)` is unique
(`uq_instruments_session_seq`; 19V Item 3): the observer's collation CSV
is addressed by the instrument's per-session number, so no two
instruments in a session may share one. Migration `d2f7a3c9b5e4`
renumbers any duplicate first (the lowest `id` keeps the number, the
others take the next ones past their session's highest), then adds the
constraint.

### §5.5 query-path review (Segment 14A PR 3)

The main workflow queries were reviewed against the indexes
above:

| Query path | Covered by |
|---|---|
| Sessions for an operator | `session_operators.user_id` index (join), `sessions.id` PK |
| Reviewers / reviewees by session | `reviewers.session_id` / `reviewees.session_id` FK indexes |
| Assignments by reviewer / session | `uq_assignment_unique` prefix `(session_id, reviewer_id, …)` + FK indexes |
| Responses by assignment | `responses.assignment_id` FK index |
| Monitoring counts | session-scoped selects on the FK indexes above |
| Export queries | per-session `WHERE session_id = ?` selects on FK indexes |
| Audit events by session / date | **`ix_audit_events_session_created`** |

The audit-log path is the one that needs its own index: the
single-column `session_id` index does not cover the `created_at`
predicate the CSV exporter (`ORDER BY created_at, id`) and the in-app
viewer's date-range filter both use, so the composite
`ix_audit_events_session_created (session_id, created_at)` does.

Index work here stays **plain cross-dialect B-tree**. Postgres-only
index types (e.g. `JSONB` GIN) wait on the deferred type
migrations — see `guide/deferred_consolidated.md`.

## Derived cache columns

A few columns hold a **derived value plus the content stamp it was
derived from** — a lazy persisted cache, not a fact about the domain.
The pattern is always the same: on read, recompute the stamp from the
inputs and compare; a mismatch means recompute the value. A NULL stamp
is a miss, so the columns land inert and need no backfill.

| Table / columns | Holds | Stamped against |
|---|---|---|
| `instruments.cached_reconcile_stamp` / `_stale` / `_eligible` / `_self_reviews_excluded` | the per-instrument staleness verdict and the two counts beside it (19R Item 2) | both rosters, the relationships rows, the pinned rule, `rule_set_id`, `group_kind`, the instrument's self-review setting, **and** a summary of the instrument's own `assignments` rows |
| `instruments.cached_group_pair_count` / `_stamp` | the reviewer-group pair count on a group-scoped instrument's rule card (13C) | roster + pinned rule + `group_kind`. **No reader or writer exists** — the helper that was to populate it never landed. |

Two things worth knowing before adding another:

- **A stamp carries a version prefix** (`v1:` ahead of the digest) so a
  change to the stamp's *shape* reads as a miss rather than colliding
  with a value computed some other way. That is why
  `cached_reconcile_stamp` is `VARCHAR(80)` where the older
  `cached_group_pair_stamp` is `VARCHAR(64)`.
- **Row-count plus `max(id)` is a Postgres-only invalidator.** The
  reconcile stamp includes `count` + `max(id)` over an instrument's
  `assignments` rows, on the reasoning that an insert always takes a
  fresh id above the current maximum. That holds where the id comes from
  a sequence. **SQLite does not**: an `INTEGER PRIMARY KEY` is a rowid
  alias and reuses ids freed by deleting the highest rows, so
  delete-then-insert can return both figures to their old values over a
  different row set. Production is Postgres; SQLite is the dev and
  unit-test dialect, so a cache leaning on this shape is right in CI and
  wrong in the sandbox.
