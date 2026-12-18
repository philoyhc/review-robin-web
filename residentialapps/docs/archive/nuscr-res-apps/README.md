# residentialapps/docs/archive/nuscr-res-apps/

> **Retired 2026-12-18. Superseded design history, not a contract.** The
> contract is `residentialapps/spec/`; open work and rulings are in
> `residentialapps/guide/todo_master.md`.

Nine design documents from `philoyhc/nuscr-res-apps` at commit `96eef85`
(2026-10-09): an earlier standalone start on the residential platform
(FastAPI, one Postgres database, four schemas) that stopped at its
foundations. Residential Apps was built from scratch with its own, later
design, and nothing was copied across. The owner then consolidated
everything residential that involves Azure here (2026-12-18), and these
files came with that decision because some of their reasoning exists
nowhere else.

Each file keeps its path from the source repository beneath this folder,
because the files cite each other by those paths. Below each file's
retirement banner the text is unedited, so its pointers name the source
repository's files, not this one's.

| Path | Holds |
|---|---|
| `spec/architecture.md` | The platform architecture: shape, layering, isolation by database role (§3a), the Support constraint, cross-domain reads and audit (§3d), what may enter `core` (§4), the roster, approvals, identity, notifications and files |
| `design_rationale.md` | The why: the problem, the three domains, and each architectural decision with the trade-off it accepts |
| `guide/decisions.md` | Author rulings for segments not yet opened, with what the reads found and what each left open |
| `spec/ra_leave.md` | RA Leave: who is in it, entitlement and the derived balance, the adjustment ledger, and the open questions |
| `spec/support_log.md` | Resident Support Log: access and the audited retrieval under the Master's authority |
| `spec/ra_events.md` | RA Events: a stub |
| `docs/database.md` | The database as built: four schemas, the engine builder, SQLite schema translation, the two test paths, "One name per table" |
| `guide/segment_01b_database_role_model.md` | Segment 01b plan: the four database roles and the isolation gates (open when the source stopped) |
| `guide/archive/segment_01a_repository_initialization.md` | Segment 01a plan, closed: initializing the repository from the inherited practice |

## Reasoning found nowhere else

A comparison against Residential Apps' own prose on 2026-12-18 (keyword
searches and a read of the RA Leave functional spec, not line by line)
found these only here:

- **Append-only tables enforced by grants.** Every audit table and
  Leave's adjustment ledger is carved out of its schema's wildcard and
  granted `SELECT` and `INSERT` only (`spec/architecture.md` §3a,
  `spec/ra_leave.md` "Entitlement and balance").
- **The balance is derived, never stored.** Each leave decision snapshots
  the days deducted and the balance before (`spec/ra_leave.md`).
- **A per-request correlation ID in every audit row, and audit per
  service call, not per row** (`spec/architecture.md` §3d).
- **A sensitive read is refused when its audit row cannot be written**
  (`spec/architecture.md` §3d, `spec/support_log.md`).
- **The test for what may enter the shared core:** whom a fact is about,
  and in what capacity, not who decided it (`spec/architecture.md` §4).
- **Open Leave questions:** backdated adjustments, negative balances,
  partial cancellation, mid-cycle reassignment (`spec/ra_leave.md`
  "Open", `guide/decisions.md`).

## Decisions since reversed

- **Two databases, not one database with four schemas.** Residential
  Operations and Support Logs each have their own
  (`residentialapps/guide/todo_master.md`, rulings 1 and 4), where here
  Support was a schema kept movable to a database of its own
  (`spec/architecture.md` §3b).
- **Entitlement, leave types and approval routing belong to Leave, not
  the shared core** (the Leave policy ruling of 2026-10-28 in
  `residentialapps/guide/todo_master.md`). Here they sat in `core`
  (`spec/architecture.md` §4).

Anything else here that Residential Apps' specs contradict is superseded
by them too; these are the two the comparison found.
