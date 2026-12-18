# Resident Support Log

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

**Status: stub.** This document will govern the Support surface when it
is built. Nothing here is implemented; `spec/architecture.md` §3 is the
contract that binds the module in the meantime.

Support is staff-only encounter logging: RFs and RSLMs record
interactions with residents, and residents are the subjects of records
rather than users of the module. The two are the **same role** here —
nothing in this document distinguishes them (`spec/architecture.md` §7)
— and "staff" below means either. **RAs have no Support access of any
kind.**

Because residents are subjects rather than users, **`core` holds no
resident entity** and learns nothing about anyone's subject-hood
(`spec/architecture.md` §4). Where a subject is also a platform user —
an RA, say — Support references `core` from its own side and `core`
carries no back-reference. It is the most sensitive of the
three domains, and the one whose isolation shapes the platform —
`spec/architecture.md` §3b requires it to stay movable to its own
database, so no query may join `support.*` to `leave.*` or `events.*`.

## Read scope — settled ahead of the build

Three rules, decided 2026-09-24 and binding on the build:

1. **Staff see their own encounters.** That is the default and the
   whole of it; being an RF or an RSLM confers no visibility into
   another's records, in the same unit or anywhere else.
2. **Access widens by explicit grant.** An encounter may be shared with
   or handed over to another staff member. The grant is a record — who
   granted it, to whom, and why — not a role someone holds.
3. **Admin retrieval is a deliberate, audited act.** An Admin can reach
   any encounter, and cannot do so quietly: the read is gated on its own
   audit row, and if that row cannot be written the read does not happen
   (`spec/architecture.md` §3d). This is the one place on the platform
   where an audit write blocks rather than degrades.

Rule 3 carries the reason for its own strictness. An Admin retrieves a
record **under the Master's authority**, not their own
(`spec/architecture.md` §7), so the audit row is the record of a
delegated power being used — which is the thing that would otherwise
leave no trace.

It is also why Support's protection is not left to database privileges
alone. The `support` role is the same database role either way; what
separates a normal read from an Admin retrieval is an application check
plus a mandatory record. Privileges cannot express *may read, but
visibly*.

When it is written, this document will govern: the encounter record and
its fields, the grant and hand-over mechanics the rules above imply,
retention and redaction, the boundary against genuinely sensitive
conduct and HR material that stays off this platform entirely, and what
Support may read from `core` — never the reverse.

**Open:**

- **Whether an Admin retrieval must carry a stated reason**, or whether
  the audit row alone is the record. Rule 2 makes a grant record *why*;
  rule 3 does not yet say, and `spec/architecture.md` §3d requires only
  that the row be written.
- **Whether encounters group into a *case*** that grants apply to as a
  unit, or whether a grant is always per encounter.
- **Who owns subject identity.** An ordinary resident has no `core` row
  at all, so `support` must identify its own subjects; an RA who becomes
  a subject can additionally be referenced in `core`. That is two kinds
  of subject reference, and this document does not yet say how they
  relate or whether the second is even used.
