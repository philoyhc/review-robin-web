# Decisions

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

**Author rulings, recorded where they land rather than where they were
asked.** A ruling that sets a contract for a segment not yet opened has no
plan to live in, and parking it in whichever plan happened to be open
makes that plan carry records that were never its business. This file is
that home.

One entry per ruling: what was decided, where the contract now lives, and
what the cold reads found while it was written. Entries are **append-only
and dated** — a superseded ruling gets a later entry saying so, never an
edit, because the reasoning is the record.

A ruling that belongs to an open segment's own theme stays in that
segment's `## Status` instead. `guide/segment_01b_database_role_model.md`
keeps the approval-table naming and the role model for that reason; both
are §3's business, which is what 01b is for.

---

## 2026-09-24 — `core`'s scope rule, and where the entitlement lives

Shipped in PR #10. Contract: `spec/architecture.md` §4 and §5;
trade-offs in `design_rationale.md`.

**`core` holds what the institution decides about the platform's users,
and the structure those users sit in.** The users are staff and RAs.
Residents are the *subjects* of Support records — not users, not
participants.

The author's formulation replaced a weaker one of mine, *what the
institution decides, even when one domain consumes it*, which admits
*this resident needs a regular check-in* — an institutional decision that
must never reach `core`. So the test is not who decided a fact. It is
**whom the fact is about, and in what capacity.** Two exclusions follow,
for different reasons: nothing a domain *derives*, and nothing about a
person *as a subject* — the second holding even when that person is also
a user. Its structural form is that **`core` has no resident entity**, so
there is nowhere to put such a fact at all.

**Leave entitlement lives in `core`**, per appointment and per leave
type, because the office decides it about an RA even though only Leave
consumes it. "Only one domain needs it" was the wrong test. That closed
the roster import's cross-schema cell: the whole import writes `core`, so
the platform needs no privilege in any domain schema.

*Reads:* **21 findings across three readers, all correct.** The retired
"institutional facts only" framing survived in six sites, two of them
`app/` docstrings. And the balance formula — which both `spec-writer`
passes cleared as internally consistent — could not express four of the
cases it claimed to handle, which the requirements read caught.

*For Segment 01b:* §3a's matrix lost its one cross-schema cell.

## 2026-09-29 — the adjustment ledger, and three per-schema tables

Shipped in PR #11. Contract: `spec/architecture.md` §4, §5, §8 and
`spec/ra_leave.md`.

**The balance sum's third term is an append-only adjustment ledger in
`leave`:** `entitlement + Σ(adjustments) − Σ(charged days)`. Entitlement
and applications alone could not express an override of a quantity or a
discretionary grant, since Leave cannot write the entitlement and a
discretionary day is neither granted nor deducted from a grant. Three
properties are forced rather than chosen — keyed like the grant, each
entry timestamped, and append-only with the privilege model enforcing it.

**Notifications and file metadata are per-schema**, written by the
subsystem whose record owns them, joining audit under the naming
exception in §6. That is what gives each a writer: a domain role holds
only `SELECT` on `core`, so a central table had none, and granting
`INSERT` there would have reopened the privilege §3a exists to deny. It
also *removes* one — domains could read notifications among `core`'s
facts before and hold nothing on `core_notification` now.

**The leave-type catalog is `core`'s**, settled on the weaker of §4's two
clauses: part of the structure users sit in, not a fact about a user.

*Reads:* **nine findings across two readers, all correct.** The ledger
had no time column, so the snapshot reconciliation rule directly above it
was vacuous from its first row. Two notification claims were false: a
merged inbox is forbidden only as a *query*, and one dispatcher needs no
cross-schema privilege — what it costs is holding all four roles at once.

*For Segment 01b:* the append-only carve-out covers the ledger as well as
audit, and §3a's matrix gained `core_notification` and `core_file` rows.

## 2026-10-09 — the status file retires, and a close deletes rather than adds

Shipped in PR #13. Contract: `CLAUDE.md` / `AGENTS.md` "Where to look",
`constitution.md` I, and `.claude/skills/segment-plan/SKILL.md` step 5.

**Follow the source project: there is no status file.** It retired its
own on 2026-10-05 at 457 KB, nearly all of it restating an archived plan
or a spec. This repository's was 16 lines and already doing the same —
its newest rows restated PR bodies and this log. It is kept as a dated
record at `docs/archive/status.md`, outside every gate, not to be
updated.

**So a close now deletes.** `guide/todo_master.md` holds open work only;
a close removes the segment's queue entry and the stubs it absorbed, and
nothing moves to a Done list, because the archived plan indexed in
`guide/archive/README.md` is the record. This changes the close
procedure for **every segment not yet opened**, which is why the ruling
is here and not in 01b, whose theme is §3.

What replaces the file, by question: what the platform *is* → `spec/`;
what is deliberately not built → `guide/deferred_consolidated.md`; what
is still to build → `guide/todo_master.md`; what shipped and when → the
archived plans; an author ruling → this file.

**Two kit entries were entangled with the retirement** and are re-ported
and adapted: `.claude/skills/segment-plan/SKILL.md` and
`guide/segment_plan_template.md`. The blast-radius anchor comes across as
a genuine improvement; its *enforcement* does not, because the source's
index-currency gate is not in the kit — so it is
convention here until a gate derives it (`constitution.md` II, VI).

**What the resync held, and what is still held.** The 2026-10-09 resync
with the source found 10 of this repository's 19 `verbatim` entries
drifted, ported 4 and held 6. This PR releases three of those holds by
reclassifying them `adapt`, which is where a deliberate divergence
belongs: `.claude/skills/segment-plan/SKILL.md`,
`guide/segment_plan_template.md` and `.github/workflows/ci.yml`. Two
more follow from the reads below. **What remains held is
`tools/practice_kit.py` and `tests/unit/test_practice_kit.py`** — and
those are not drift: the exporter ships itself, so the manifest it
carries is each project's own, which the tier paragraph now says.

**Reads: two, 21 findings, no blocking defect** — the most expensive
slice here so far, and all of it prose. `spec-writer` found 9: three
caused by the PR (a `Doc impact` bullet missing behind the struck one,
`Owed` called a column when it is a table, the blast-radius anchor
stated twice), three pre-existing source text in `SKILL.md` that the
adaptation had not reached, two manifest mislabels, one stale folder
blurb. `diff-reviewer` then found 12, and the sharpest were in the fix
for the first nine: a remedy written into
`tests/unit/test_doc_references.py` told a future reader to retire a
test whose own docstring says one of its assertions is a live guard and
must not be deleted, and the same docstring stated the red condition as
*the first* resolving archived citation when the body needs *every* one
to resolve. Both are now written per assertion. It also caught that
`tests/unit/test_doc_references.py` and `tests/unit/test_guide_indexes.py`
were still labelled `verbatim` while carrying this repository's own
docstring prose — the same mislabel the slice had just fixed twice
elsewhere, on a file the slice itself was editing.

**Declined, with reasons.** The archived 01a plan's six citations of the
status file's old live path stay dangling: it is a dated record, `DATED_DOC` exempts it by
name, and repointing it would falsify it. `## Done` stays deleted rather
than archived as the source did, its single entry being the
`guide/archive/README.md` row.

## Open, from the rulings above

Each waits on the segment that first needs it, not on 01b.

- **Whether an adjustment carries an effective date** distinct from its
  entry date. A backdated correction needs one, and it would change the
  answer a decision snapshot exists to preserve, which the reconciliation
  rule does not anticipate. With it: whether an entry carries a *kind*,
  how a mistaken entry is reversed, and whether a balance may go
  negative. *Waits on:* RA Leave.
- **What "charged" means across a cancellation**, and whether pending
  days are reserved. The second cannot be a ledger term — a reservation
  is released on rejection and nothing in the ledger is updated — so it
  folds into the first. *Waits on:* RA Leave.
- **Who delivers a notification.** One dispatcher is permitted; the
  question is whether to concentrate all four roles in one process.
  *Waits on:* the first notification.
- **Whether an inherited gate that asserts nothing here should be kept
  at all.** `test_archived_prose_is_exempt_from_the_node_id_check` skips
  in this repository, so neither of its assertions runs, and the one
  whose premise is the source project's is scheduled to go red on a
  legitimate event. 2026-10-09 chose a better failure message over
  retiring it, which `constitution.md` VI can be read against. Keeping
  it costs a skip line and buys the guard the moment the archive cites a
  node id. *Waits on:* the first practice audit, or the first archived
  plan that cites one.
- **Who reads `core`'s notifications.** A roster change addressed to an
  RA has no reader until `/core` gains a non-Admin surface, or `core`
  notifies another way. *Waits on:* identity and authorization.

## The reading cadence, measured

**66 findings across ten reads on five slices, every one from a reader
and none from a gate.** The gates check that paths and `§N` pointers
resolve, never that a sentence is true, and they exempt dated documents
wholesale. Twice a `spec-writer` pass cleared prose a later reader found
unworkable — so a consistency read and a requirements read are not
substitutes for each other, which is the thing
`constitution.md` III's "when run" wants measured. On 2026-10-09 the
sharper case appeared: `diff-reviewer` found its worst two findings
*inside the fix for* `spec-writer`'s, so a read is owed on what a read
caused, and one remedy written into a test contradicted the docstring
directly above it.
