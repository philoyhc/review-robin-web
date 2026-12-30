# Segment AD2R — Fold the rulings into the specs

**Opened:** 2026-12-23 · **Theme:** empty Apply Desk's standing list of rulings, and retire the destination spec it amends · **Related:** `rrw_sdd_in_practice.md` §6.1, `applydesk/guide/todo_master.md`, `applydesk/guide/ad4_series.md`

## Opportunity

Apply Desk's rulings were to fold into the specs when pages began to persist (ruled 2026-11-20). Pages began to persist the next day. The fold never happened, because no plan owned it.

- **The list grew instead:** 71 rulings at the juncture, 85 now, and eight more, unnumbered, in the AD4 series file.
- **It contradicts itself.** Rulings 26 and 81 still let the operator choose whether a dossier is made at submit or at the form's close. The AD4 series removed that choice on 2026-11-28, and `applydesk/docs/data_and_visibility_model.md` §5 still states it.
- **Four documents can answer one question:** the destination spec, the rulings over it, the data model draft, and the live specs. Only the last are checked at a close.
- **AD3 comes next** and would add rulings to the same list.

## Decision

**Give every ruling one recorded disposition, act on it, then archive the list with its numbers intact.** The dispositions:

| Disposition | Meaning | Where it ends up |
|---|---|---|
| *In the spec* | the live spec already states it | the section is cited |
| *To fold* | it holds, and no live spec states it | written into the section named |
| *Retired* | a later ruling or the build replaced it | the replacement is cited |
| *Not built* | decided, waiting on a later stage | one line in the `applydesk/guide/todo_master.md` row that will build it |

A ruling with several parts gets a row per part (15, 25, 55 and 74 at least).

- **The numbers survive.** The rulings move verbatim, with the disposition table above them, to `applydesk/guide/archive/rulings_ad1_ad4.md`. `applydesk/guide/todo_master.md` keeps a pointer, so *ruling 23* in a comment can still be looked up.
- **The data model becomes a spec,** `applydesk/spec/data_and_visibility.md`. It owns what a dossier is, who may see what, and what identity travels. `applydesk/spec/applications.md` keeps how each page behaves.
- **The destination spec is archived** to `applydesk/docs/archive/`, headed by what supersedes it. Its live gates and still-wanted requirements move to `applydesk/guide/todo_master.md` first.

**Rejected:**
- **Delete the list and rewrite the citations.** 775 lines of code, templates and tests cite rulings by number; the change would be large, touch every module and alter no behavior.
- **Leave the list and mark it "folded".** It would stay a second authority, which is what the juncture was meant to end.
- **Wait for AD8.** AD3 and AD7 would be planned against the contradictions above.

## Semantics

- **The shipped code settles what a live spec says.** Each *in the spec* or *to fold* row is checked against the code, not only against the ruling.
- **Where code and ruling disagree,** the row is marked *conflict* and goes to the author. Neither is changed to match the other without a ruling.
- **A *not built* ruling never enters a spec as behavior.** A spec may say "not built" where a reader would otherwise expect it.
- **A ruling's reason moves with it** when the reason still guards against undoing it: one sentence, in the spec.
- **A number in a spec stays as provenance.** The sentence around it must state the contract without the reader opening the ruling.
- **A ruling made while this runs** folds at the close of the segment that builds it (Open question 1), and never joins this list.

## Judgment calls — decided

- **AD2R, not a new series:** the juncture it settles is AD1 to AD2, and the letter is unused.
- **The table comes first and alone,** so the author reviews the 85 decisions before any prose moves.
- **One archived file, not one per area:** a citation gives only a number.
- **No code changes.** `applydesk/ids.py` points at `applydesk/guide/todo_master.md`, whose pointer leads on.
- **The AD4 series' rulings are folded but stay in their file** until the series closes, since AD4D and AD4F are held to them.

## Blast radius (measured)

Taken 2026-12-23 at `10b60297d`. "Lines citing" is `git grep -InE "\b[Rr]ulings? [0-9]"` over the paths named.

| What | Count |
|---|---|
| Numbered rulings, `applydesk/guide/todo_master.md` l.7–888 | 85, in 8,682 words |
| Rulings in `applydesk/guide/ad4_series.md` | 8 |
| Rulings `applydesk/spec/` cites by number (lists and ranges expanded) | 55; the other 30 are 1–8, 10–12, 17, 18, 26, 31, 33, 36, 40, 44, 50, 59, 60, 66, 67, 69, 70, 72, 73, 76, 80 |
| Lines citing, `applydesk/spec/` | 102 |
| Lines citing, code, templates and tests | 775 in 138 files: not edited |
| Lines citing, `applydesk/guide/archive/` | 375: not edited |
| Destination spec | 496 lines, 10,183 words; named by 8 live files |
| Data model draft | 137 lines, 3,030 words; named by 4 live files |
| Live specs | `applications.md` 2,864 lines, `architecture.md` 895, `permissions.md` 332 |

A number cited in a spec does not prove that the ruling is stated there, nor its absence that it is missing. Rung 1 reads each.

**First pass, for rung 1 to confirm:**
- **Retired, whole or in part:** 10 (by 43), 11 (by 14), 19 in part (by 20), 26, 33, 68 and 71 in part (by 79), 45 (by 49), 59 (by 74), 77 (by 83), 81 in part (by the AD4 series), 83 in part (by 84).
- **Not built:** 1 and 2 (native assessment, referees); 3 (uploads, beyond ruling 12's photo); 15's application in parts; 25's frozen version; 41 and 85's archiving (AD3); 55's *Invite* and *Remind* (AD7); 50's consistency sweep.
- **Gates of the destination spec still open:** G2, G3, G5, G7 and G8. G1 and G4 were settled by the AD4 series; G6 looks settled by AD2E.

## Status

**Closed 2026-12-30** (#4493 plan, #4494 and #4497–#4501, the close). The ladder ran as planned, in one day.

- **The disposition:** 85 rulings and the AD4 series' eight, in 292 parts: 191 in the spec (32 of them folded here), 74 retired, 27 not built, each with a line in `applydesk/guide/todo_master.md`. It heads `applydesk/guide/archive/rulings_ad1_ad4.md`.
- **Ruled at rung 1:** the author accepted every suggestion on the five conflicts (C1–C5) and the 20 unbuilt requirements (K1–K20). The code they call for is not this segment's, whose rungs are prose: C1 was fixed by #4495; C2's messages, C4 and C5 wait in `applydesk/guide/todo_master.md`; C3 needed none.
- **The author owed no browser check.**

**Reads:** none by `diff-reviewer` (prose only). `spec-writer` checked each rung that touched the specs, and its findings were fixed there.

**`spec-writer` at close** sampled about 30 *in the spec* rows and all 27 *not built* ones. It found two gaps, both fixed: `applydesk/spec/architecture.md` on what a published stage's save refuses, stale since a later fix, and the dossier page of an application returned to draft (81c).

## PR ladder

Every rung is prose only. `spec-writer` checks each rung that touches `applydesk/spec/`.

1. **The disposition table.** `applydesk/guide/rulings_disposition.md`: a row per ruling (per part where needed), then the AD4 series' eight, then the destination spec's gates and unbuilt requirements. Moves nothing. **Pauses for the author** on conflicts and on what to drop.
2. **The data model becomes a spec.** Corrected against the code and the table, its "rulings collected" section dropped, the draft removed and its pointers moved. Takes the dossier and visibility rulings. Must not restate a page's behavior.
3. **Process, gates and pairs** into `applydesk/spec/applications.md` and `applydesk/spec/architecture.md`.
4. **Pages, lobbies, emails, people and storage** into the same two and `applydesk/spec/permissions.md`.
5. **What is not built** into `applydesk/guide/todo_master.md`'s roadmap rows, with the live gates and the wanted requirements; then the destination spec archived and its pointers moved.
6. **The list archived,** with the table above it; `applydesk/guide/todo_master.md` left with open work only; `rrw_sdd_in_practice.md` told that the fold happened. Close.

Rungs 3 and 4 may split if a diff passes what one sitting can review. The list wins over the specs until rung 6, as today.

## Definition of done

- `applydesk/guide/archive/rulings_ad1_ad4.md` holds rulings 1–85 verbatim and a disposition for each, with none left *to fold* or *conflict*
- `grep -cE '^[0-9]+\. ' applydesk/guide/todo_master.md` prints 0
- `git grep -l "data_and_visibility_model" -- applydesk ':!*archive*'` names no file but this plan
- Every *not built* row names a line in `applydesk/guide/todo_master.md`
- `git diff --stat` from rung 1's base shows no `.py` or `.html` file
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD2R` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `applydesk/guide/todo_master.md` entries deleted; plan moved to `applydesk/guide/archive/` + index row

## Open questions

None open. Answered by the author, 2026-12-23:

1. **Rulings after this** fold into the spec at the close of the segment that builds them, as in Review Robin. One that outlives its segment is listed in `applydesk/guide/todo_master.md`, numbered from 86, and names the segment that will fold it.
2. **Unbuilt parts of the destination spec:** referees, uploads and the dashboard are kept. Rung 1 lists the rest for a keep or drop on each.
3. **Order:** before AD3, without waiting for AD4D or AD4F to close.

## Out of scope

- **Any change in behavior,** including building what a ruling decided. A conflict becomes a follow-up.
- **Rewriting citations** in code, tests, templates or archived plans.
- **Splitting `applydesk/spec/applications.md`,** though it is long.
- **The corpus sweep and the assessment** now due; they come after, over the folded specs.
- **The deferred-findings registers,** which wait on the stages that take them.

## Doc impact

- `applydesk/spec/data_and_visibility.md` — new: the store, the dossier, who sees what, identity in extraction, from the draft.
- `applydesk/spec/applications.md` — rulings on Process, gates, pairs, pages, lobbies and emails stated where missing; the pointer to the rulings.
- `applydesk/spec/architecture.md` — rulings on storage, people and packaging stated where missing.
- `applydesk/spec/permissions.md` — rulings on operators and grants stated where missing; points at the new spec for the dossier.
- `applydesk/docs/photo_field_design.md` — the pointer to ruling 12.
- `applydesk/guide/todo_master.md` — the list out, a pointer in; *not built* lines, gates and wanted requirements in the roadmap; this segment's row deleted at close.
- `applydesk/guide/ad2_series.md` — the model's new path; the AD2R row.
- `applydesk/guide/ad4_series.md` — its rulings marked folded; the archived spec's path.
- `applydesk/guide/ad2_deferred_findings.md` — the archived spec's path.
- `applydesk/README.md` — rows for the new spec and this plan; the destination spec moved to `applydesk/docs/archive/applydesk_functional_spec_v0.6b_agent_handoff.md`, headed by what supersedes it <!-- cites: applydesk/docs/archive/applydesk_functional_spec_v0.6b_agent_handoff.md -->.
- `cordware/docs/cordware_interoperability_agent_handoff_v0.3.md` — the archived spec's path.
- `cordware/docs/cordware_interoperability_consolidated_spec_v0.3.md` — the archived spec's path.
- `rrw_sdd_in_practice.md` — §6.1, §8 and §9: the fold done, and what it took.
