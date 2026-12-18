# RA Events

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

**Status: stub.** This document will govern the Events surface when it is
built. Nothing here is implemented; `spec/architecture.md` §3 and §6 are
the contracts that bind the module in the meantime.

RA Events carries proposals for RA-organized events on official
residential budget: organizers, venue, budget lines, supporting
documents, approval, and the venue-application material that comes out
of an approved proposal. Like Leave, it consumes the shared
active-appointment roster (`spec/architecture.md` §5).

Its approval posture is Leave's, for the same reasons: **RAs propose,
RFs approve, RSLMs can act as alternates, and an Admin gives the final
approval as Master's Delegate**
(`spec/architecture.md` §7); the route comes from `core` and each
decision row records the deciding person alongside the route position
they acted in, so an alternate approver is data rather than a migration
(`spec/architecture.md` §6).

When it is written, this document will govern: the proposal and its
budget lines, the document set attached to one, the approval queue and
decision row — distinct from Leave's by `spec/architecture.md` §6 — the
venue package generated from an approved proposal, administrative
override, and what Events reads from `core`.

**Open:**

- **How an alternate approver is appointed** when the routed approver is
  unavailable. Shared with Leave (`spec/ra_leave.md`), and open for the
  same reason: an RSLM is who acts, the decision row is shaped to record
  it, and the process that appoints one for a given proposal is not
  designed.
- **What the venue-application entity is called.**
  `application_decision` is taken platform-wide by Leave
  (`docs/database.md`, "One name per table"), and Events has
  applications of its own for venue material. The name has to not
  collide.
