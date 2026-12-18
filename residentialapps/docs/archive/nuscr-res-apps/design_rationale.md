# NUSCR-RES-APPS — design rationale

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

The *why*. What problem this platform is for, the constraints that make it
look the way it does, and the trade-offs it knowingly accepts.

This is not a plan and not a contract. Plans live in `guide/`, contracts in
`spec/`, ship-state in `docs/`. This document changes rarely, and when it
does it is because the reasoning changed — not because the code did.

---

## The problem

Residential operations run on three workflows that have no shared home.
Leave sits in a Power Apps / Power Automate / SharePoint implementation
that is awkward to change and hard to reason about. Event proposals move by
email and attachment. Support encounters are logged wherever staff can find
to log them.

Each is small. Together they share almost everything that is expensive to
build once and ruinous to build three times: who a person is, which
residential unit they belong to, whether an RA appointment is currently
active, how an approval is recorded, how a notification is sent, what the
audit trail says.

## What it is

One Azure-hosted web application, one PostgreSQL database, three domain
modules over a deliberately small shared platform layer.

| Module | Audience | What it does |
|---|---|---|
| **Resident Support Log** | RFs and RSLMs, plus Admin | Lightweight encounter and support logging. Residents are the subjects of records, not users of the module. Staff see their own encounters by default; Admin retrieval across all of them happens under the Master's authority and is a deliberate, audited act. RAs have no access at all. |
| **RA Leave** | RAs, and the staff who approve | Balances and history, applications, covering RAs, approval, administrative correction. Entitlement is provisioned per RA cycle; discretionary extra leave is an appeal, not an entitlement. No kind of staff takes leave here — staff approve, and are never subjects. |
| **RA Events** | RAs, and the staff who approve | Proposals for events on official residential budget: organizers, date and expected attendance, venue, budget lines, supporting documents, approval and revision, and preparation of venue-application material. |

Genuinely sensitive conduct and HR records stay off this platform
entirely. Support is the most sensitive of the three domains, not the
place for the most sensitive records.

## The decisions that shape it

### A modular monolith, not services

One deployment, one database, one telemetry setup, one repository. Three
domains this size do not justify the operational cost of separate
services, and the thing they most need to share — institutional identity
— is exactly what a service split makes expensive.

*Trade-off.* Shared process and shared database mean isolation has to be
designed rather than inherited. Everything below is the price of this
decision.

### `core` holds facts about users, and only about users

What the institution decides about the platform's **users** — staff and
RAs — and the structure they sit in: person, Entra identity, residential
unit, RA cycle, RA appointment, role and scope assignment, the default
approval route, leave entitlement and the leave-type catalog, and
`core`'s own audit, notifications and file metadata — those last three
being per-schema rather than central (`spec/architecture.md` §8).

Two exclusions, and they are not the same rule. Nothing a domain
**derives** — leave status, proposal status, a consumed balance — because
a domain already owns that number and a copy is a second source of
truth. And nothing about a person **as a subject** of a domain: no
`has_support_record`, no welfare flag, and not *this resident needs a
regular check-in*.

That second one is the sharp edge, because a check-in schedule **is** an
institutional decision. So the test cannot be who decided a fact; it is
whom the fact is about, and in what capacity. Residents are the subjects
of Support records, not users of the platform — and an RA who becomes a
subject is still only an RA in `core`. The structural form of the rule
is that **`core` has no resident entity at all**, so there is nowhere to
put such a fact even in a hurry for a dashboard.

The rule cuts the other way too: entitlement is consumed only by Leave
and still belongs in `core`, because the office decides it about an RA.
"Only one domain needs it" was the wrong test. The catalog of leave types
sits there on the weaker of the rule's two clauses — not a fact *about* a
user, only part of the structure they sit in — and was settled on that
reading rather than derived from it.

*Trade-off.* Some questions need a join where a denormalized column would
be faster. That is the intended cost.

### Support must stay extractable

The Support module is designed so it could later move to its own database
without redesigning the platform. Concretely: `leave` and `events`
import nothing from `support`, and no query joins `support.*` to
`leave.*` or `events.*` — a design error even where privileges would
allow it. The composition root that assembles the single web application
is the one place that references every module; it mounts Support's router
without reading across it.

*Trade-off.* Cross-domain reporting that spans Support has no cheap path,
by construction. If it is ever needed it is built deliberately, at the
boundary, not by a join someone reaches for.

### One database, but not one set of privileges

Each module's execution path gets a least-privilege database role
reaching its own schema plus the `core` tables it needs — `/support` →
`support.*` + `core.*`, `/leave` → `leave.*` + `core.*`, `/events` →
`events.*` + `core.*`, and a fourth platform role for `/core` itself,
which is the only one that writes institutional facts. The application
never routinely runs as the database owner, and default and public
privileges are restricted.

**The role follows the module, not the person.** An Admin approving
leave runs as the `leave` role and is authorized as an Admin in
application code; no request borrows a wider database role because of
who sent it. That one rule is why final approval, cross-role dashboards
and Admin retrieval in Support need no privilege of their own, and it is
why the three domain roles can hold exactly one verb on `core` —
`SELECT`.

**Who the people are is a separate question from what the code paths
are.** "Staff" here means Admin, RF and RSLM together; almost nothing in
the platform distinguishes them, and the one system role that is not an
office post — sysadmin — is deliberately left unspecified until
something needs it. The word *admin* alone is ambiguous between an
office post and a system role, so the documents name one or the other.
`spec/architecture.md` §7 carries the model.

Application-layer authorization applies **in addition**, never instead.
Two independent mechanisms have to fail before a disclosure happens.

*Trade-off.* More connection pools, more roles to provision, and a
migration story that has to grant deliberately. Untested at this scale
here; recorded as an open question in the segment plan rather than
assumed.

### Authentication is institutional; authorization is local

Microsoft Entra ID establishes who someone is. No separate local password
system exists. Local records establish what they may do: module-specific
roles and scopes, with RA-facing access to Leave and Events normally
deriving from an active RA appointment.

Durable identity uses Entra identifiers where available; institutional
email is for matching and display, because email changes and identifiers
do not. No dependency on the Student Information System is planned.

*Trade-off.* The platform is unusable to anyone outside the institutional
tenant, and an Entra outage is a total outage.

### One RA roster, consumed twice

RA membership is represented once, at platform level. Each cycle an
Admin uploads a roster CSV that populates a `core` person match, a
`core` RA appointment, and a `core` leave entitlement per leave type.
Both RA Leave and RA Events consume that same active-appointment roster.
Manual add/edit/deactivate exists alongside it.

There is no second RA directory. Two directories disagree, and the
disagreement is discovered by an RA who cannot submit something.

### Approvals share infrastructure, never a decision row

Leave and Events both have approvals. Their business semantics differ,
so `leave.application_decision` and `events.proposal_decision` are
distinct tables. Their names are distinct too, which is a constraint
rather than a design choice; `docs/database.md` has it. Shared code
covers approval queues, approve/reject/revise interactions, remarks,
notification generation, auditing and permission checks.

The roster determines who approves whom, so both domains read one
default route from `core` rather than keeping their own. Every decision
row records the person who decided *and* the route position they acted
in, which makes an alternate approver a data question rather than a
migration — worth doing now precisely because the delegation process is
not yet designed.

No generic workflow engine. Two workflows that look alike are not
evidence that a third abstraction is owed; they are evidence that two
things are similar.

*Trade-off.* Some duplication between the two domains, accepted
deliberately over a generic table whose columns mean different things
depending on which module wrote the row.

### Audit rides with the initiating module

A cross-domain read is recorded once, by the module that initiated it: a
read of `core` by Leave writes a row into `leave`'s audit, and `core`'s
audit holds only `core`'s own mutations. Each schema carries its own
audit table rather than sharing one, because a central table is one
every module writes and every module's role can read.

The alternative was symmetric — a row on both sides of every
cross-domain read, so `core` could answer *who read this person's
record* from one stream. It was considered and declined. Symmetric audit
doubles the write volume of every page that touches the roster, and it
requires the one privilege this design otherwise avoids: a domain role
with `INSERT` on a `core` table. Dropping it let "no peer domain writes
`core`" become absolute, which is a rule with no exception to remember
and a gate with no special case.

*Trade-off.* Nothing the application runs can reconstruct a
cross-domain read history, because those rows are scattered across three
domain audit streams and no role holds `USAGE` on two domain schemas.
That question moves out-of-band to the database owner. It is the same
property that keeps Support's audit unreadable by anything but Support,
so the platform cannot have both; a per-request correlation id is
carried in every audit row so that a later reconstruction stays
possible.

### Notifications are secondary effects, and belong to their domain

Database state is authoritative even when delivery fails. Nothing in a
core workflow depends on Power Automate or Teams Approvals.

A notification lives in the schema whose event produced it, written by
that subsystem — not in one central table, and file metadata follows the
same rule. That comes from the privilege model rather than from taste: a
domain role holds only `SELECT` on `core`, so a central `core`
notification table would have had no writer for a Leave approval, and
granting domains `INSERT` there would have reopened the one privilege the
model exists to deny.

*Trade-off.* A silently undelivered notification leaves correct state and
an uninformed person. Delivery needs its own visibility; that is a
feature, not a consequence. And because no role reaches two domain
schemas, **no single query can merge them into one sorted stream** — a
page assembled from per-module requests is still permitted, so one place
to look is a product choice rather than something the model forbids. One
delivery process is likewise permitted; what it costs is holding all four
roles at once, which is the concentration the split exists to avoid.

### Files live outside the database

Attachments and generated documents go to Blob Storage; the database
keeps metadata and authorized references. Access follows module
authorization like everything else.

## Working technology assumptions

Azure App Service · Python 3.12 · server-rendered HTML · HTMX for targeted
interactivity · Bootstrap or a similar responsive layer · Azure Database
for PostgreSQL · Microsoft Entra ID · Microsoft Graph where required ·
Azure Blob Storage · Alembic · one deployment pipeline · one telemetry
setup.

These are working decisions, not immutable requirements. A reason to
revise one gets written down before the direction changes.

## What this document is not

It does not say what to build next — `guide/todo_master.md` and the open
segment plan do. It does not define a contract — `spec/` does, written at
a segment's close. It does not describe what shipped — the archived
plans in `guide/archive/README.md` and `guide/decisions.md` do. And it does not say how to work
here: `constitution.md` and
`CLAUDE.md` do, and they are the authority where anything disagrees.
