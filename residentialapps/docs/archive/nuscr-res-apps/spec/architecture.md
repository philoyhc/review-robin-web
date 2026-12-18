# Architecture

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

**The contract the code is held to.** This document states what the
platform's structure must be, not what it currently is — there is no
application yet. A spec that names a constraint the code has not met is
the spec working; the archived plans in `guide/archive/README.md`, with
`guide/decisions.md`, record what has actually shipped, and `design_rationale.md` says why each
constraint below was chosen and what it costs.

Where this document and a per-subsystem spec disagree about that
subsystem's **own surface** — what a page shows, what a form accepts,
what a CSV's headers are — the per-subsystem spec wins.

**The cross-cutting rules are not overridable.** The schema-declaration
requirement in §2, the isolation model in §3 and the `core` exclusion
rule in §4 bind every subsystem, and no per-subsystem spec may relax
one. A subsystem that needs one relaxed is asking for a change to *this*
document, and that change is argued here — not asserted somewhere its
blast radius is invisible.

---

## 1. Shape

A **modular monolith**. One Azure-hosted web application, one Azure
Database for PostgreSQL, three domain modules over a deliberately small
shared platform layer. One deployment, one telemetry setup, one
repository.

| Package | Schema | Owns |
|---|---|---|
| `app/core/` | `core` | What the institution decides about its users (§4). |
| `app/support/` | `support` | Resident Support Log — staff-only encounter logging. |
| `app/leave/` | `leave` | RA Leave — entitlement, applications, covering RAs, approval. |
| `app/events/` | `events` | RA Events — proposals, budget lines, approval, venue packages. |
| `app/web/` | — | The single application: routing, templates, request-time identity, composition. |

`app/web/` is the **composition root**. It is the only package that may
reference every other one, and only to assemble the application —
mounting routers, wiring dependencies, resolving identity. It holds no
domain logic.

Four modules sit directly under `app/` rather than in a package, because
all five of the above use them and none owns them: `app/config.py`
(settings, and the one database URL every path resolves),
`app/db_schemas.py` (the four schema names as a single constant, which
the migration iterates and the prose is checked against),
`app/db_base.py` (the declarative base, and the registry a test schema
is built from) and `app/db_session.py` (engine construction). They hold
no domain logic and declare no schema of their own.

## 2. Layering

Four layers in three tiers: **presentation** (1 and 4), **business
logic** (2), **persistence** (3). One dependency rule — *nothing depends
on something more presentation-side than itself.*

1. **Route handlers** — presentation. Parse the request, resolve identity
   via dependencies, call a service, hand the result to a view adapter,
   render. **No business rules.** A scoped lookup that resolves a path
   parameter is in scope; a quota, a floor, a cascade, or a multi-row
   computation is not.
2. **Service modules** — business logic. All business rules. Routes
   import these; templates never do. A service uses models, imports
   nothing from layers 1 or 4, and is the only layer that may open a
   transaction.
3. **Models** — persistence. SQLAlchemy 2.x declarative, `Mapped[]` /
   `mapped_column`.
   **References point one way.** A domain model may reference `core`; a
   `core` model may **never** reference a domain schema. This follows
   from the dependency rule above and is what lets `core` stay ignorant
   of what consumes it — a constraint needing a `core` → domain foreign
   key is a design error, not a migration problem. It is why a fact
   about a person *as a subject* cannot be stored in `core` even as a
   back-reference (§4), and why a `core` column holding a domain's code
   cannot be made referentially safe.
   **Every model declares its schema** —
   `__table_args__ = {"schema": "<one of the four>"}`. Nothing relies on
   the default search path, because the search path is a deployment
   detail and a schema boundary is a contract. Models depend on neither
   services nor presentation.
4. **View-shape adapters** — presentation. Anything between a business
   rule and markup: computing a display label from entity state, shaping
   a row for a table. They **consume** model instances and service
   results and return display shapes, so they sit on the presentation
   side beside routes, not beneath the model — a model never depends on
   an adapter. They hold no business rules and issue no queries of their
   own. Not a service, not a template.

## 3. Isolation

One database does not mean one blast radius.

### 3a. Database privileges

**The database role follows the module, not the person.** Which role
executes a request is decided by which module's code path serves it; who
the signed-in person is decides what that path may *do*. An
Admin giving final approval on a leave application is a request
to `/leave`, running as the `leave` role and authorized in application
code as an Admin — never a request that borrows a wider role
because of who sent it.

Four least-privilege roles, one per execution path:

```
/core     →  platform role  →  core.*    read/write
/support  →  support role   →  support.* + required core.* read
/leave    →  leave role     →  leave.*   + required core.* read
/events   →  events role    →  events.*  + required core.* read
```

The verbs matter as much as the reach:

| | `platform` | `support` | `leave` | `events` |
|---|---|---|---|---|
| `core` institutional facts | `SELECT` `INSERT` `UPDATE` | `SELECT` | `SELECT` | `SELECT` |
| `core_audit` | `SELECT` `INSERT` | — | — | — |
| `core_notification`, `core_file` | `SELECT` `INSERT` `UPDATE` | — | — | — |
| `support.*`, append-only aside | — | all | — | — |
| `support_audit` | — | `SELECT` `INSERT` | — | — |
| `leave.*`, append-only aside | — | — | all | — |
| `leave_audit`, the adjustment ledger | — | — | `SELECT` `INSERT` | — |
| `events.*`, append-only aside | — | — | — | all |
| `events_audit` | — | — | — | `SELECT` `INSERT` |

Four properties follow, and each is assertable rather than habitual:

- **A domain role holds no verb but `SELECT` on `core`**, and on
  `core`'s own tables — its audit, its notifications, its file metadata —
  not even that. No peer domain writes `core` at all. The rule has no
  exception to remember.
- **No role reaches two domain schemas.** §3b's prohibition stops being
  a review convention and becomes a privilege fact: the join cannot be
  expressed, by whoever writes it.
- **`DELETE` on `core` belongs to nobody.** Deactivating a roster entry
  is an `UPDATE`. No path the application runs can empty `core`.
- **An append-only table is carved out of its schema's wildcard**, and
  granted `SELECT` and `INSERT` explicitly — never `UPDATE`, `DELETE` or
  `TRUNCATE`. Today that means every audit table and `leave`'s
  adjustment ledger (`spec/ra_leave.md`). Such a table lives inside the
  schema it belongs to (§4), so a wildcard grant would hand its own role
  the power to rewrite its own record: the `support` role could erase
  the audit row that §3d makes its administrative read conditional on,
  and the `leave` role could edit away the adjustment that explains a
  balance. Either way the guarantee would rest on application code
  alone, which is the collapse §3c exists to prevent. **The test is
  whether immutability is load-bearing** — a notification's delivery
  status legitimately changes, so notifications stay in the wildcard.
  This also means a role's default privileges in its own schema cannot
  be blanket: a future append-only table must not inherit `all` by
  being created.

**The roster import's cross-schema cell is closed.** It was the one the
entitlement opened: a platform operation that would have written a
`leave` row. The grant is a `core` fact instead (§4, §5), so the import
writes `core` alone and `platform` needs no privilege in any domain
schema.

**Notifications and file metadata are per-schema, which leaves no
missing writer.** Each belongs to the schema whose record owns it and is
written by that subsystem (§8), so a Leave approval notification and a
leave attachment's metadata are both `leave` writes inside a schema
`leave` already owns. `core_notification` and `core_file` above hold only
`core`'s own — a roster change, an uploaded roster file — and domains
neither write nor read them.

Every cell in the matrix is therefore granted to a path that needs it,
and rung 1 asserts it cell by cell.

The application never routinely runs as the database owner. Default and
public privileges are restricted; a new schema does not become readable
by every role because it was created.

### 3b. The Support constraint

**Support must remain movable to its own database without redesigning
the platform.** Everything in this section follows from that.

- `leave` and `events` import nothing from `support`.
- **No query joins `support.*` to `leave.*` or `events.*`.** This is
  absolute. It holds even where privileges would permit the join, and
  even where it would be convenient, because a single such join is what
  makes the extraction a redesign rather than a configuration change.
- `app/web/` may reference `support` to mount its router and wire its
  dependencies. It may not read across `support` on another domain's
  behalf.

The test for whether this still holds is mechanical: if every query
touching `support.*` would still run with `leave` and `events` in a
different database, it holds.

### 3c. Application-layer authorization

Database privileges are the floor, not the mechanism. Every consequential
authorization check is enforced in application code as well, so that two
independent mechanisms must fail before a disclosure happens.

### 3d. Cross-domain reads, and where the audit lands

A domain module never queries `core`'s models directly. Every
cross-domain read goes through one narrow read surface,
`app/core/access.py`, which the three domains call instead of importing  <!-- path-ref-ok -->
`core`'s tables. The chokepoint earns its place three times over, in
increasing order: it keeps domains off `core`'s table shapes, it is the
single place an access record is written, and it makes the posture below
a decision in one file rather than a convention spread across three
modules.

**The audit record rides with the initiating module.** A read of `core`
by Leave writes one row, into `leave`'s audit. `core`'s own audit holds
`core`'s mutations — roster edits, role grants, cycle setup, a change to
who approves whom — and not the reads other modules make of it.

The rejected alternative was symmetric: a row on both sides, so `core`
could answer *who read this person's record* from a single stream. It
was declined as too expensive for what it buys;
`design_rationale.md` carries the trade-off that accepts. Two
consequences are load-bearing:

- **No role can reconstruct a cross-domain read history.** Those records
  sit in three domain audit streams, and no role holds `USAGE` on two
  domain schemas, so nothing the application runs can union them. The
  question moves out-of-band, to the database owner. This is the same
  property that keeps Support's audit unreadable by anything but
  Support, and the platform cannot have both.
- **A per-request correlation id travels into every audit row**, in
  every schema. It costs nothing now, and it is what makes a later
  reconstruction possible at all.

**Audit granularity is the service call, never the row.** One record
reading *the leave dashboard read the cycle-3 roster, 40 appointments* —
not forty records. The audited set is declared rather than universal:
consequential reads of roster, approval-route, entitlement and
access-grant data are recorded, and resolving the signed-in person's own
display name during a page render is not, because a stream that records
everything is a stream nobody reads.

**One audit write is not optional.** Support's administrative
all-access read (`spec/support_log.md`) is gated on its own audit row —
if the record cannot be written, the read does not happen. Elsewhere a
failed audit write degrades rather than blocks, for the reason §8 gives
about secondary effects: a roster lookup that fails closed is an outage.

## 4. `core`, and what may not enter it

`core` holds **what the institution decides about the platform's users,
and the structure those users sit in**: person, Entra identity,
residential unit, RA cycle, RA appointment, staff role and scope
assignment, the default approval route (§6), leave entitlement and the
leave-type catalog (§5), and `core`'s own audit, notifications and file
metadata.

**The users are staff and RAs** (§7). Residents are the *subjects* of
Support records — not users of the platform, and not participants in it.

Two things are excluded, for two different reasons.

**Nothing a domain derives.** Not leave status, not event-proposal
status, not a consumed balance. These are about a user *as a user* and
still do not belong, because the institution did not decide them: a
domain computed them, and a copy here is a second source of truth for a
number `leave` or `events` already owns.

**Nothing about a person as a subject.** Not
`core.person.has_support_record`, not a welfare flag, not a support
classification — and not *this resident needs a regular check-in*, which
**is** an institutional decision and still must not land here. So the
test is not who decided a fact. It is **whom the fact is about, and in
what capacity.** A fact about someone as a subject of care belongs to
Support wherever it came from.

**That holds when the subject is also a user.** An RA who becomes the
subject of a Support record is an RA in `core` and nothing more. Their
subject-hood is not reflected here — not as a column, not as a flag, not
as the existence of a row. Support identifies such a person from its own
side, because a `support` row may reference `core` and never the
reverse, so `core` never learns.

**There is no resident entity in `core`, and there will not be one.**
That is the rule in structural form: the schema has nowhere to put a
fact about a resident, so the disclosure §3b guards against cannot be
reached by adding a column here. It is also why the rule is not
tidiness — a Support-derived column on `core.person` is a Support
disclosure to every module that can read `core`, and it is exactly the
column someone adds in a hurry to populate a dashboard.

The cost is that some questions need a join where a denormalized column
would be faster. That cost is accepted.

`core` stays small, and "only one domain needs it" is not the test. A
fact only one domain *consumes* may still belong here if the institution
decided it about a user — leave entitlement is exactly that case (§5). A
fact only one domain *derives* never does.

**Audit, notifications and file metadata are per-schema, not central.**
Each schema carries its own: an audit table recording that schema's own
events (§3d), a notification table written by the subsystem whose event
produced it, and a file table holding metadata and authorized references
for the records that schema owns (§8). A single platform-wide table of
any of the three would be one every module writes and every module's
role can read — this section's disclosure rule defeated by a different
route. For file metadata it would be worse than that: a central table
would let `core` record that some Support record has three attachments,
which is a fact about a *record about a subject*, and the rule above
does not admit it at all.

So `<schema>_audit`, `<schema>_notification` and `<schema>_file`, each
existing once per schema and carrying its schema as a prefix, for the
reason §6 gives.

## 5. The shared RA roster

RA membership is represented **once**, at platform level.

Each RA cycle an Admin uploads a roster CSV. One import
populates, per row:

```
CSV row
├── core   person / institutional identity match
├── core   RA appointment
└── core   leave entitlement, one row per leave type
```

Both RA Leave and RA Events consume that same **active-appointment**
roster. Manual add / edit / deactivate exists alongside the import.

**The entitlement grant is a `core` fact; the consumption is Leave's.**
An RA's days are granted per **appointment** and per **leave type** —
the appointment carries the cycle, so a grant is scoped to one without a
second key, and there is more than one type, each with its own
allowance. The grant is an institutional decision about a user, so §4
places it here even though only Leave consumes it. Leave reads it and
derives the balance; Leave never writes it.

Because the whole import lands in `core`, the platform keeps **no
cross-schema write at all** (§3a). That was the alternative: a
`platform` role reaching into `leave` for this one table.

**The catalog of leave types is also `core`'s.** A type is not a fact
*about* any user, so it sits here as part of "the structure those users
sit in" (§4) — the shape of what the institution grants, beside the
cycle that scopes a grant. It is a weaker fit than the grant itself,
which is plainly a fact about an RA, and it is settled on that weaker
reading rather than derived from it. The alternative it rules out was
`leave` owning the catalog while `core` carried a bare type code, which
no foreign key could make safe (§2). Everything about how a
type *behaves* stays Leave's: pro-rating, whether it needs a covering
RA, consecutive-day limits.

**There is no second RA directory.** Two directories disagree, and the
disagreement surfaces as an RA who cannot submit something.

## 6. Approvals

Leave and Events both carry approvals. Their business semantics differ,
so their decision rows do not merge.

- `leave.application_decision` and `events.proposal_decision` are
  **distinct tables with distinct columns** — and distinct *names*. A
  table name exists once platform-wide for as long as the default test
  dialect has no schemas and collapses the four into one namespace
  (`docs/database.md`, "One name per table"); the names follow each
  domain's own vocabulary, a leave *application* and an event
  *proposal*, rather than carrying a disambiguating prefix. The
  distinctness of the two rows is a design rule and does not rest on
  that condition; only their distinct *names* do.
- **Shared** across both: approval queues, the approve / reject / revise
  interaction, remarks, notification emission, audit writes, permission
  checks.
- **Not shared:** the decision row, its states, or its transitions.
- **A concept that genuinely repeats per schema is the stated exception
  to that naming rule.** There is no per-domain vocabulary to name such a
  thing from — it is one concept existing once in each schema — so it
  carries its schema as a prefix, and §4 names the instances. The
  platform-wide rule is that a name exists *once*; prefixing is how a
  genuinely repeated concept satisfies it, where inventing four different
  words for one concept would satisfy the letter and lose the reader.
  **The test is whether it is one concept or several.** A leave
  *application* and an event *proposal* are not one concept under two
  names: their columns, states and transitions differ, which is why the
  bullets above make them distinct tables on design grounds and not only
  naming ones.

**The default approval route lives in `core`; the decision row records
who actually decided.** The roster determines who approves whom by
default, and both domains read that route rather than storing their own
(§4). A normal approver is sometimes unavailable, so every decision row
carries both the person who decided and the route position they acted
in. An alternate is then a data question rather than a migration, which
matters because the **who** is known and the **how** is not: an RSLM can
act for an unavailable RF (§7), but the process that appoints one for a
given application is not designed. The domain specs record that as
open.

**No generic workflow engine.** Two workflows that resemble each other
are evidence that two things are similar, not that a third abstraction
is owed. The duplication this accepts is smaller than the cost of a
generic table whose columns mean different things depending on which
module wrote the row.

## 7. Identity and authorization

- **Authentication is institutional.** Microsoft Entra ID establishes
  who someone is. There is no local password system.
- **Authorization is local.** Application records establish what a
  principal may do: module-specific roles and scopes. RA-facing access
  to Leave and Events normally derives from an **active RA appointment**,
  not from a separately maintained role.
- **Durable identity uses Entra identifiers** where available.
  Institutional email is for matching and display only, because email
  changes and identifiers do not.
- A staff principal may hold different roles in different modules; the
  three are independent.

**The application roles are not the database roles of §3a.** Those
follow the module; these follow the person.

| Role | Who | What it confers |
|---|---|---|
| **Admin** | Residential office | Populates and maintains the roster — the one role that writes `core` (§5). Final approval in Leave and Events as **Master's Delegate**, and administrative override. Dashboards and reports. Retrieval of specific Support records under the Master's authority, audited (§3d). |
| **RF** — Residential Fellow | Resident academic staff | Approve leave applications and event proposals for the RAs routed to them (§6). Log Support encounters. |
| **RSLM** | Three post-holders | Equivalent to an RF in Support. Alternate approver in Leave and Events (§6). |
| **RA** — Resident Assistant | Student staff on an active appointment | Own leave applications and own event proposals. No Support access of any kind. |
| **sysadmin** | — | The system role, distinct from Admin. What it confers is not yet specified. |

**"Staff" means Admin, RF and RSLM together**, and the platform uses the
collective term rather than naming a kind, because almost nothing
distinguishes them:

- **In Support, RF and RSLM are the same role.** The read-scope rules
  (`spec/support_log.md`) make no distinction. Admin's Support access is
  different in kind — retrieval under the Master's authority, not
  logging.
- **In Leave and Events they differ only in routing.** An RF is the
  approver the roster routes to; an RSLM can act when that approver is
  unavailable; an Admin gives the final approval as Master's Delegate.
- `core`'s role assignment records which kind a person is, and the
  modules mostly do not ask.

**Admin and sysadmin are different roles, and the word "admin" alone is
ambiguous between them.** Admin is an office post, held by a person
doing residential operations. sysadmin is a system role. Prose here
names one or the other and never says "admin" unqualified.

**Staff are approvers, never leave subjects.** No kind of staff takes
leave on this platform, so the subject of a leave application is always
an *RA appointment* rather than a person — which scopes every
application to a cycle without a second column saying so.

**Admin's wider powers are delegated, not inherent.** Final approval is
given as Master's Delegate, and a Support record is retrieved under the
Master's authority — which is why §3d makes that retrieval *conditional*
on its own audit row rather than merely logged beside it: the row is the
record of someone else's authority being exercised. Whether it must also
carry a stated reason is open (`spec/support_log.md`).

## 8. Notifications and files

**Notifications are secondary effects.** Database state is authoritative
even when delivery fails. No core workflow depends on an external
orchestrator. A failed delivery leaves correct state and an uninformed
person, so delivery needs its own visibility.

**A notification belongs to the schema whose event produced it**, and the
subsystem that owns that schema writes it: a leave approval notifies from
`leave`, an event decision from `events`, a Support grant from `support`,
a roster or role change from `core`. Four tables named
`<schema>_notification`, for the reason §6 gives about a concept that
genuinely repeats.

That is what gives each one a writer. Every domain role holds only
`SELECT` on `core` (§3a), so a central `core` notification table would
have had no writer for a Leave approval — and granting domains `INSERT`
there would have reopened the single privilege §3a exists to deny. Each
subsystem now writes inside a schema it already owns, so no privilege is
added. One is **removed**: while notifications sat among `core`'s
institutional facts every domain role could `SELECT` them, and
`core_notification` now grants domains nothing at all.

A notification's delivery status changes over its life, which is why —
unlike audit — it is not append-only and stays inside its schema's
wildcard grant, `UPDATE` included (§3a). Whether a domain should also be
able to `DELETE` its own notifications is inherited from that wildcard
rather than decided; the first notification settles it.

Two consequences follow, and both are narrower than they first look:

- **No single query can produce one merged list**, because no role
  reaches two domain schemas. A page *can* show each module's
  notifications beside each other, assembled from per-module requests
  each running under its own role — so one place to look is a product
  choice, not something this model forbids. What it forbids is the
  union: one sorted stream with one unread count, computed in the
  database.
- **One dispatcher is a credential question, not a privilege one.** A
  process holding four role-scoped connections needs no cross-schema
  privilege at all, so the design does not rule it out — what it costs is
  concentrating all four roles in one place, which is the thing §3a's
  split exists to avoid. Per-subsystem delivery avoids that; one
  dispatcher is simpler and holds everything. Undecided, and better
  decided before the first notification than after.

**Files live outside the database.** Attachments and generated documents
go to Blob Storage; the database keeps metadata and authorized
references, never bytes. Access to a file follows the same module
authorization as the record that owns it.

**File metadata is per-schema for the same two reasons**, in a
`<schema>_file` table: a leave attachment's metadata is a `leave` write
that a central `core` table gave no role the privilege to make, and a
Support attachment's metadata is a fact about a record about a subject,
which §4's rule does not admit into `core` at all. `core_file` holds
`core`'s own artifacts, a roster upload among them.

**Open: who receives a `core` notification.** The privilege removed
above is the reason: domain roles hold nothing on `core_notification`,
and the read chokepoint (§3d) runs as the *calling* domain's role, so a
`core` notification surfaces only on a `/core` path — and §7 describes
`/core` as the Admin's. A roster or appointment change that ought to
reach the RA it concerns therefore has no reader. Either `/core` gains a
non-Admin read surface, or `core`'s notifications reach their recipients
some other way. The first notification settles it.

## 9. What this document does not cover

Per-surface contracts — what a page shows, what a form accepts, what a
CSV's headers are — belong in their own `spec/` documents, indexed in
`spec/README.md`, and are written as each surface ships. The archived
plans record what shipped; `guide/` carries what is being built next.
