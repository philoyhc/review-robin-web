# RA Leave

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

**Status: stub.** This document will govern the Leave surface when it is
built. Nothing here is implemented; `spec/architecture.md` §3 and §6 are
the contracts that bind the module in the meantime.

RA Leave replaces a Power Apps / Power Automate / SharePoint
implementation: entitlement and balance per RA cycle, leave applications,
covering RAs, and approval. RA-facing access normally derives from
an active RA appointment on the shared roster (`spec/architecture.md`
§5), never from a second directory.

## Who is in it — settled ahead of the build

**The subject of a leave application is an RA appointment, not a
person.** No kind of staff takes leave on this platform: an RF approves,
an RSLM can act as alternate, an Admin gives the final approval as
Master's Delegate, and none of them is ever a subject
(`spec/architecture.md` §7). Keying the application to the appointment
rather than the person scopes it to a cycle without a second column
saying so.

It does **not** make a submission from an ended appointment
unrepresentable. An ended appointment is still a row and still a valid
foreign-key target, and applications have to outlive the appointments
they were made under — a cycle's history would otherwise disappear when
the cycle did. **Whether the appointment is active is a service-layer
check at submission**, enforced server-side like every other
consequential authorization check, not a property the foreign key
supplies.

**The approval route comes from `core`, and the decision row records who
actually decided.** The roster determines the default approver; Leave
reads that route rather than storing its own. Each decision row carries
both the deciding person and the route position they acted in, so an
alternate approver needs data rather than a migration
(`spec/architecture.md` §6).

## Entitlement and balance

**Settled: the grant is in `core`, and Leave keeps no running total.** An
RA's entitlement is granted per appointment and per **leave type** by the
roster import, and lives in `core` because it is an institutional
decision about a user (`spec/architecture.md` §4, §5). Leave reads it and
never writes it. **The applications are the ledger**, and a balance is
computed from them rather than stored.

A stored total would have to invalidate correctly across approve,
reject, cancel, administrative override, backdated correction and a
mid-cycle entitlement change, where a wrong answer is serious in both
directions: leave refused that was owed, or granted that was not. The
volume does not justify that risk. An RA files a handful of applications
a cycle, and an approver's dashboard over twenty RAs and four types is
one grouped query rather than eighty.

**Settled: each decision row snapshots what it decided against** — the
days deducted, and the balance before. That is not a running total: a
running total is mutable and authoritative, a snapshot is immutable and
evidentiary. It answers *what did this RA have when this was approved*
without recomputing against an entitlement that may since have changed,
and it needs no invalidation because nothing updates it. Where a
snapshot and the derivation disagree, **the derivation is correct** and
the snapshot says when it moved.

**Settled: a third term, an append-only adjustment ledger in `leave`.**
Entitlement and applications alone could not express an override or a
discretionary grant: Leave cannot write the entitlement, which is
`core`'s (`spec/architecture.md` §3a), and a discretionary day is neither
granted nor deducted from a grant. So `leave` owns a ledger of signed day
adjustments, and the balance is

```
entitlement  +  Σ(adjustments)  −  Σ(charged days)
```

where every term but the first is Leave's own. The author's ruling was
that the term belongs in `leave`; the shape below is derived from what
the sum and the surrounding rules already require.

**Three properties are forced, not chosen.**

- **It is keyed the way the grant is** — per appointment and per leave
  type (`spec/architecture.md` §5). An adjustment keyed any other way
  makes the sum unevaluable as a per-type balance, because there is no
  fact saying which grant it adjusts.
- **Each entry records when it was entered.** The snapshot rule above
  requires deriving a balance *as of* the instant a decision was made;
  a term whose members carry no time makes that derivation impossible,
  and the reconciliation rule — derivation correct, snapshot says when it
  moved — would be vacuous from the ledger's first row.
- **It is append-only, and the privilege model enforces it.** Restoring
  days charged in error is a positive entry, not an edit, so the ledger
  reads as the history of why a balance is what it is. A guarantee is
  worth no more than the grants behind it, so the ledger is **carved out
  of `leave`'s schema wildcard** exactly as the audit tables are —
  `SELECT` and `INSERT`, never `UPDATE`, `DELETE` or `TRUNCATE`
  (`spec/architecture.md` §3a). Without the carve-out the `leave` role,
  which is the same role serving an RA's own page, could edit away the
  entry explaining a balance.

**Two things land in the ledger:** administrative override of a
*quantity* — override of a *decision* is another decision row — and
discretionary extra leave, an appeal rather than an entitlement
(`design_rationale.md`), which enters as an adjustment rather than a
grant and so stays distinct from the entitlement while still counting.
Neither was expressible while the sum had two terms and `core` owned the
entitlement.

**Still open: whether an adjustment has an effective date of its own.** A
backdated correction is exactly a quantity whose effect predates its
entry, so an entry time alone cannot express one — and a backdated
adjustment would change the answer the decision snapshot was created to
preserve, which the reconciliation rule above does not anticipate.
Either adjustments carry both dates and the rule says which one the
as-of derivation uses, or corrections are not backdated. Undecided.

**Still open: three columns the two cases above do not settle.** Whether
an entry carries a *kind*, since a signed integer and a free-text reason
make a discretionary grant structurally identical to an error
restoration, and *how many discretionary days this cycle* is a question
the office will ask. Whether a mistaken entry is corrected by a
compensating entry that *names the one it reverses*, since an unlinked
counter-entry is indistinguishable from a genuine negative adjustment.
And whether a balance may go **negative** at all — under a two-term sum
`balance ≥ 0` was checkable at the approval gate, and a negative
adjustment entered afterwards can breach it retroactively.

**Still open: what "charged" means.** An application approved and then
cancelled before it starts contributes nothing; one cancelled after two
of five days were taken contributes two. The derivation is correct only
once the lifecycle fixes this, and the lifecycle is not written.

**Still open: what an approver sees before deciding.** A balance
counting only approved days is not the *available* balance — three
pending five-day applications against a ten-day entitlement each pass a
sufficiency check independently. Whether pending days are reserved, and
from which state, is a rule this document owes. It cannot be a fourth
term or an adjustment: a reservation has to be released when an
application is rejected, and nothing in the ledger is ever updated. It
folds into what "charged" means.

If deriving is ever measurably too slow, the escalation is a
materialized view inside `leave`, refreshed on write — never a
hand-maintained column.

When it is written, this document will govern: how each leave type
behaves — pro-rating, whether it needs a covering RA, consecutive-day
limits — the application lifecycle and its states, the covering-RA rule,
the approval queue and decision row — distinct from Events' by
`spec/architecture.md` §6 — administrative override, and what Leave
reads from `core`.

**Open:**

- **How an alternate approver is appointed** when the routed approver is
  unavailable. An RSLM is who acts (`spec/architecture.md` §7) and the
  decision row is shaped to record it; the process that appoints one for
  a given application is not designed.
- **How entitlement behaves across cycles** — whether an unused balance
  rolls over, lapses, or is re-granted per cycle. Rollover is the case
  that would put a derived number in `core`, which §4 forbids, so it is
  worth settling before the first migration rather than after.
- **What happens at the cycle boundary, and across appointments.** A
  grant is keyed to an appointment, which carries one cycle — so an RA
  reassigned mid-cycle holds two appointments and two grants, and an
  application spanning a boundary has two it could charge. Neither this
  document nor `spec/architecture.md` §5 says which.
