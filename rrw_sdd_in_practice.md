# Review Robin Web — Spec-Driven Development in Practice

## 1. Introduction

Review Robin Web (RRW) is a web application for running structured institutional review cycles. `rrw_design_rationale.md` explains what it *is* and why it looks the way it does. This document is its companion on a different axis. It explains how RRW is *worked on*: the practice by which a single author, working through AI coding agents and checking changes in a browser, had landed 4,478 pull requests by 2026-12-23, and had taken the application into institutional production on 2026-10-31, without the codebase taking the shape that AI-authored codebases are reported to take.

The practice has a name now. Through 2026 the term **spec-driven development** (SDD) went mainstream for the family of methods in which specifications are the durable source of truth and code is kept in agreement with them. RRW was doing a form of this before the term went mainstream. More usefully for a reader, it is doing a *particular* form of it, with rules about which direction authority runs and when, which the general term does not fix. This document states that form and records why each of its parts is the way it is. It also says plainly where the practice departs from what SDD prescribes and where it falls short of it.

**The practice now has more than one home.** RRW runs under the Cordware host, a small package in the same repository that mounts it at `/reviewrobin` and parses the Easy Auth identity, beside three other application packages: Residential, Utilities and Apply Desk. Apply Desk, an application intake and selection system begun on 2026-11-12, is where most of the work since then has gone, and it is this document's main test of whether the practice carries. **This repository never deploys.** The private Cordware repository imports an allowlisted snapshot of one `main` commit whose CI is green, and a release dispatched by hand migrates and deploys it (`docs/deployment.md`). That repository works by the same rules, stated in its own `CLAUDE.md` and a copy of `constitution.md`.

It is not a how-to; `CONTRIBUTING.md`, `CLAUDE.md` and the `segment-plan` and `babysit-merge` skills are that. It is not an audit either; `docs/archive/practice-audit-2026-09-04.md` is that, and this document leans on its findings rather than repeating its evidence. It records the rationale for the practice, in the same register as the design rationale: where a choice could plausibly have gone another way, the point is to record why it went the way it did. `constitution.md` distills Section 6 into six articles that bind every change: five of its seven decisions, plus the rule §6.3's trade-off implies. So change this document first.

The document is drafted with the help of Claude Code, with access to the repository. **The current-state numbers were taken on 2026-12-23 at `main` = `db9d6146d` (#4491)**, and the appendix lists how to re-take them. "Since 22 November" below means the 370 pull requests merged from 2026-11-22 to that commit. A figure that describes a particular day is dated in the sentence that uses it; those are findings about that day, and they stay true when the codebase moves on.

---

## 2. Spec-driven development, as the term is used

Strip away the vendor framing and the 2026 usage covers a small family of shapes, distinguished by which direction authority runs between spec and code:

- **Spec-first.** The spec is written, the code is produced from it, and the spec is the input to every change. The tool shapes that popularized this are workflows for getting from a stated intent to reviewed code with the intent still legible. One is a requirements / design / tasks triple; another is a constitution / specify / plan / tasks / implement ladder.
- **Spec-anchored.** The spec is the durable contract; code evolves against it and both are maintained. Authority runs both ways, but the spec is where disputes are settled.
- **Spec-as-source.** The code is a build artifact, regenerated from the spec, and not edited by hand. This is the most radical shape and the least common in working codebases.
- **Spec-as-test.** The acceptance criteria are executable, so agreement between spec and code is checked rather than read.

Two claims sit under all four. The first is that **a spec catches architectural violations and contract drift that unit tests structurally cannot**. A test checks that the code does what the test author expected; a spec checks that it does what was *asked*; those are different questions. The second is that **the implementing role and the verifying role must be separate**, because a model checking its own output is not a check.

RRW's practice is best read as spec-anchored, with four qualifications:
- a phase rule about direction (6.1);
- mechanized checks wherever the repository itself, or the language, states something a check can be derived from (6.3);
- separate readers where it does not (6.4);
- a human as the verifier of last resort where nothing else can look (6.6).

The rest of this document is the evidence for that reading and the reasoning behind each qualification.

---

## 3. Where the practice came from

The first day of the repository is unusually legible about intent. On 2026-04-27, before any application code, the commit sequence reads: `README.md` → `AGENTS.md` → `FUNCTIONAL_SPEC.md` → `TECH_STACK.md` → `ARCHITECTURE.md` → `pyproject.toml` → `main.py` → `test_health.py` → `ci.yml`. The agent-instruction file, the functional spec, the stack decision and the architecture note all precede the first route. That was spec-first in the literal sense, on day one.

It predates the term going mainstream. The tool shapes that later carried the name already existed, but the practice here was not taken from them. It was the same habit that produced Review Robin (VBA)'s documented, rerunnable workbook: write the rules down before acting on them, and keep the control surface visible.

The practice then changed shape twice, and both changes are instructive.

**The destination spec was retired.** The day-one `FUNCTIONAL_SPEC.md` described where the application was meant to end up. By 2026-05-11, two weeks and some eight hundred merges in, it was retired to `guide/archive/functional_spec.md` with a note that says exactly why: "its acceptance criteria, MVP list, and divergence notes all referred to a world that had already shipped (or been deliberately rescoped via segment plans)". A destination spec ages out of usefulness the moment the destination moves, which in AI-assisted development is daily.

It was replaced by a *contract* spec, `spec/rrw_functional_spec.md`, with a per-page spec set underneath it. The contract spec is technology-neutral and ran to 2,565 lines on 2026-10-07 and 1,968 on 2026-12-23. It carries no currency header of its own: `spec/README.md` gives its currency to the sweep records in `guide/` that read it against the code, because an "aligned as of" date moves only when someone remembers it. The shift from *destination* to *contract* is the shift from spec-first to spec-anchored, and it happened because the first form stopped working.

**The specs moved into a three-layer document model.** On 2026-04-27 itself, `doc/` was renamed `guide/` and took the plans. On 2026-05-01 the root-level specs moved into `spec/` and `docs/`. That model (Section 4) is what the rest of the practice hangs off.

---

## 4. The three-layer document model

RRW keeps three documentation folders. Each has a README that states its question and indexes its contents, and each has an `archive/` subfolder with a hand-maintained index: its own README in `spec/` and `guide/`, rows in `docs/README.md` for `docs/`. The split is by *question answered*, not by audience or format:

| Folder | Answers | Authority | At `db9d6146d` (2026-12-23) |
|---|---|---|---|
| `spec/` | *What is X supposed to look like and behave like?* | The contract. "When the code drifts from a spec, the spec is the canonical source — fix the code (or update the spec deliberately as part of a feature change, never silently)." | 37 live files, 30,770 lines; 9 archived |
| `docs/` | *How does X work today?* | Reference on the running system. Until 2026-10-05 the status file (now `docs/archive/status.md`) claimed to be "authoritative for what does the code currently do". | 11 live files; 13 archived |
| `guide/` | *What are we building next, and how?* | The plan. A segment plan is "the day-to-day source of truth for its own slices" while it is live. | 2 live segment plans; 169 archived, in a 286-row index |

**Each package keeps the same three folders for itself.** Apply Desk has 3 spec files of 4,091 lines in all, 4 live plans and 51 archived ones; Utilities and Residential have 3 and 4 spec files, and 7 archived plans and 1. The host has `cordware/spec/` and `cordware/docs/`, and no plans of its own.

Read those three authority statements together and they contradicted each other: the spec is canonical, ship-state is authoritative, and the plan is the source of truth. The contradiction is resolved by *phase*, and stating that resolution is the most useful thing this document does (Section 6.1). In one line: **the plan leads while a segment is open, the spec is settled when it closes, and the archived plan records that it did.**

Four features of the model carry more weight than they look:

- **Archives are records, not contracts.** Everything under an `archive/` is exempt from the prose gates (Section 6.3): its paths, pointers and labels are not checked. Two things there still are: the indexes that list archived documents, and the archived plans the index-currency checks read, including the `Blast radius` anchor on plans from Segment 19S on. It is kept for its reasoning, not for behavior. Specs can therefore be consolidated and retired freely without losing the reasoning behind them, and without a retired spec ever being mistaken for a live one. An archived spec's header names the spec that supersedes it.
- **The functional spec is an entry point, not a monolith.** Its §19 "Reading guide" maps each subject to the per-page or per-subsystem spec that carries the implementation-level contract (Section 6.2).
- **Author rulings can stand as a layer of their own during major building.** A ruling settles a decision across segments, and while a phase of major building runs, rulings may stand numbered in the package's `todo_master` or beside it, above the plans that cite them. They are not a fourth authority for good: they fold into the spec at a major juncture (Section 6.1).
- **Whatever is not done has one home, by kind.** What is decided but not scheduled is in `guide/deferred_consolidated.md`, each item with the trigger that would lift it back into a plan. What is *found* but not yet acted on is in a findings register beside the assessment that found it (Section 6.5). What the author still has to *look at* is in a browser-check register, one per package since 2026-11-22 (Section 6.6). A finding is not left in a closed plan's margins, where compaction would lose it.

---

## 5. The unit of work: the segment plan

Everything in RRW lands through a **segment**: a coherent scope with a plan in `guide/segment_*.md` (or the package's own `guide/`), a PR ladder and a definition of done. Larger segments are divided into **items** that close independently, each with the same shape one heading level down. The plan is the practice's equivalent of the requirements / design / tasks triple, held in one file per segment. The shape is fixed by `guide/segment_plan_template.md` and the `segment-plan` skill (`.claude/skills/segment-plan/SKILL.md`):

> Opportunity → Decision (with the alternative rejected) → Semantics → Judgment calls — decided → Blast radius (measured) → PR ladder → Definition of done → Open questions → Out of scope → Doc impact → Status

Two sections are what the popular shapes lack:
- **Blast radius, measured.** The files, routes and tests the change will touch, counted before the first slice is cut, with the command that produced each count and the commit it was taken at. Since Segment 19S, `tests/unit/test_index_currency.py` checks the anchor.
- **Doc impact.** Which `spec/` and `docs/` files the segment will change, named at planning time, even though the spec edit lands last (Section 6.1). It is machine-read at the close.

Five things about how plans are used matter more than their shape:

- **Plan-to-build is hours, not weeks.** A plan is not a phase gate. It is the thinking, written down, so that the agent building slice 3 has the same intent as the one that built slice 1. 19C Item 1 was planned and shipped on the same day, 2026-08-20 (#2010). On 2026-11-23 Apply Desk planned, built and closed its panels, its form and its email templates in turn (AD2E, AD2D and AD2L, #4168–#4183).
- **Plans are revised by the build, and say so.** A `Status` block records what the ladder became and why; an amended `Decision` is annotated beside the original rather than rewritten over it. Segment 19S Item 10 is the fullest example. Its first ladder was struck once its second rung had been built (rung 1, #2581, closed unmerged), and a re-cut ladder shipped. After the item closed, the author changed the design twice more, and a second amendment records both. The plan still shows what was intended, what was done, and why they differ. That is the plan behaving as a spec-anchored artifact rather than a spec-first one.
- **Plans have a length budget, because the record of the build outgrew the build.** Across 19A–19M, plans ran 370 to 4,840 lines, and one item reached 951. Measured over one 377-line item, every section written at planning time came in under 50 lines, while `Status` ran 110 and a closed `Open questions` block 61. The skill now sets budgets, under ~250 lines for a plan and ~120 for an item, and `Status` and answered questions are compacted at the close. **The budget holds where it was there from the first line.** The 46 plans built and closed since 22 November run 78 to 233 lines, with a median of 125, and none is over. The plans over it are ones that stay open: 14G (426 lines, paused before its third item), 18Q (351, waiting on storage) and Apply Desk's standing AD1U (368).
- **Consequential UI lands scaffold-first.** A new page, card or navigation affordance lands in its own PR as a static placeholder: real copy and layout, inert controls. The surface is agreed on the placeholder, so the PRs that wire it carry no UI churn. It is the UI-shaped version of writing the contract before the implementation, and the practice's one foothold on the defect class nothing else reaches (Section 6.6): layout is agreed by a human at the one moment it is cheapest to change. Apply Desk took it up a scale. Every page of the application was built as a working scaffold on sample data across its AD1 segments, and agreed in a browser before anything persisted. The AD2 series then moved the data into a database one area at a time behind pages already agreed. Agreement on a scaffold is not final: once Process held real stages, the author redrew it from new mock-ups over nine rungs (AD2Z rung 7, 2026-11-30). But that was a redesign with its own plan, not churn inside the wiring.
- **Small things get a standing home.** A segment per layout fix costs more than the fix, and folding the fix into an unrelated segment hides it. AD1U, opened 2026-11-23, stays open for as long as Apply Desk's pages are being built and takes each small adjustment as an item of its own, with its own `Status` and `Doc impact`. An item that grows a new page or a stored setting leaves for a segment.

---

## 6. The core decisions

Each decision below is stated as *what was decided, why, and what it trades off*, with the evidence that it is actually followed rather than merely written down.

### 6.1 Plan on the way in, spec on the way out

**Decision.** Within a segment, the *plan* carries the intent and leads the code; the *spec* is updated at the close, to match what shipped. Segment 19A states the rule in one clause: "every shipped segment that locks a UI contract writes its spec on the way out."

The `spec-writer` agent's charter is the same rule from the other side:
- **At a close**, its job is to align the spec to what shipped, because the shipped behavior *is* the intended new contract.
- **Outside one**, the spec wins, and a divergence is reported rather than re-aligned. Its own phrasing, "if you cannot tell which mode you are in, you are in Mode B", puts the default on the reporting side.

**Why.** A spec edited slice by slice during a build describes a moving target and is wrong between every pair of slices. A spec written once at the close describes the settled contract and is right until the next segment opens it. The plan absorbs the in-flight ambiguity, since it is expected to be revised by the build, so the spec never has to. This is a deliberate departure from spec-first at PR granularity, and it is the most important thing to understand about how RRW's practice differs from the textbook.

**Evidence that it is followed.** Classifying each pull request on `main`'s first-parent line by the folders it touches, with a package's own `guide/` and `spec/` counted as RRW's are:

| PRs | Touch code | …and a live plan document | …and a live spec | Touch a live spec and no code |
|---|---|---|---|---|
| All 4,478 | 2,805 | 1,403 (50%) | 1,009 (36%) | 442 |
| 2026-11-07 to 11-21 (430) | 299 | 218 (73%) | 182 (61%) | 40 |
| Since 22 November (370) | 260 | 122 (47%) | 54 (21%) | 37 |

A code PR usually carries no spec edit, and that is the rule working: the spec is owed at the close. The rates move with the size of the closing unit. In early November items closed within hours, so an item's close often landed its spec beside its last build rung. Since 22 November the unit has been a whole segment with a ladder of several rungs, the author's browser check comes before the close, and the specs land in the closing PR.

A falling co-change rate could also mean that specs were being skipped, and the rate alone cannot tell the two apart. The close check can (below): run on 2026-12-23 over the 46 plans built and closed since 22 November, it passes all 46.

The cleanest single case is still the semantic-token migration (#2047 → #2062, 2026-08-23). Of its sixteen PRs, the first five touched only `guide/` (the plan), the next ten touched `app/` and no spec, and the sixteenth touched two specs and closed the item.

**Trade-off.** There is a window of spec drift inside every open segment, by design. During it, `spec/` describes the last settled state and `guide/` describes the intended next one, so a reader who consults only `spec/` mid-segment will be wrong about what is being built. Segments are short and the plan names its doc impact up front, so the window is usually narrow, but a segment that changes something the whole corpus assumes widens it. 14F is the example. "No email is sent" was true for six months and stated in a dozen places; when per-row sending shipped on 2026-11-05 with the segment still open, the 2026-11-06 assessment found twelve drifts, four of them in spec files 14F's `Doc impact` had not named (`guide/archive/findings_2026-11-06_assessment.md`, D1). The window was narrow in time and wide in reach.

**The rule is asymmetric at its exit.** A missing plan is *self-revealing*: an agent asked to build slice 3 with no plan has nothing to build from, and the gap surfaces before code lands. A missing spec edit is *silent*: the code works, the tests pass, the plan records the ship, and nothing looks for the spec. When the audit took stock on 2026-09-04, two Tier-1 specs had been missing since 2026-05-11 without anything noticing.

The exit has since been made *checkable*, in two halves:
- **Declared impact is verified.** `tools/close_check.py <id>` reads a plan's `Doc impact` manifest and confirms that each committed path was edited inside the plan's window. It is run by whoever closes the segment, before archiving. When it landed, on 2026-09-05, 11 of 32 archived plans had dropped at least one commitment. A tool works only where the closer believes it applies: Apply Desk's first closes recorded that it read "only RRW's `guide/`" and checked by hand, though it had read Apply Desk's plans since 2026-11-02. The skill and `spec-writer`'s charter now say a package plan closes like a root one.
- **Undeclared surfaces are gated.** `tests/unit/test_spec_coverage.py` fails when a routing module of RRW's has no governing spec at all, and `tests/unit/test_package_spec_coverage.py` holds the packages to the same rule.

Neither half makes the exit *mechanical*, and the distinction matters. The close check is not a CI gate, because a per-PR spec-sync gate would contradict this very rule. It asks only whether an edit happened, never whether it was right, and only for the files the plan named; that stays `spec-writer`'s job at the close, and the author's. So the rule is held by visibility on the way in and by convention *with a tool* on the way out. What neither covers is drift that goes unnoticed at the close (Section 6.5), a spec the plan did not name, or a spec that exists but says too little.

**Rulings fold at a juncture, not at a close (ruled 2026-11-20).** Apply Desk was built on three sources: a destination functional spec (`applydesk/docs/archive/applydesk_functional_spec_v0.6b_agent_handoff.md`), numbered author rulings in `applydesk/guide/todo_master.md` (since archived), and the contract spec `applydesk/spec/applications.md`. A ruling outlives the segment that prompted it, so folding each one at a segment's close would rewrite the spec on every close while the design was still moving. The author ruled instead:
- **While a phase of major building runs,** rulings stand in their own layer and win over the destination spec where they differ. A segment close still writes what it shipped into the spec and cites the rulings it relied on, but does not move them.
- **At a major juncture** (for Apply Desk, the end of UI prototyping, AD1 to AD2, when pages start to persist), each ruling goes into the spec it governs or is recorded as retired, and the standing list empties. The destination spec is archived then, with a header naming the spec and the rulings that supersede it, as RRW's own was (Section 3).

So the phase rule gains a longer phase above it: the plan leads a segment, the spec settles at its close, and the rulings settle at the juncture.

**The first fold came a month late, because nothing owned it.** Pages began to persist on 2026-11-21, and the list went on growing, from 71 rulings that day to 85. Each segment did write its spec, so the contract was not missing; what was missing was the point at which a reader could stop consulting the other sources. The reason is the asymmetry above, one level up. A segment has a close, with a checklist and a tool. A juncture is a date in prose that no step of any plan carries, so it was crossed without the fold being scheduled. The lesson is that **a juncture needs what a segment has: a plan that owns the fold**.

That plan was AD2R, built on 2026-12-23. It gave every ruling a recorded disposition before moving any prose: in the spec, to fold, retired, not built, or in conflict with the code. Split into parts, the 85 and the AD4 series' eight came to 292. Of these, 159 were already in the specs, 32 were folded in, 74 were retired and 27 are waiting on a later stage. The numbers survive in `applydesk/guide/archive/rulings_ad1_ad4.md`, because some 775 lines of code, templates and tests cite them. Reading each ruling against the code also found what no close had: five conflicts between a ruling and the app, and two live bugs on real exercises. Rulings made since fold at the close of the segment that builds them, as Review Robin's do.

### 6.2 Two altitudes of spec

**Decision.** Keep a technology-neutral functional spec that describes intent in user and concept terms, and a per-page / per-subsystem spec set that names routes, services, data types and audit events. The functional spec points down, through its §19 reading guide; the per-page specs point up.

**Why.** A single spec at one altitude is either too abstract to check code against or too concrete to survive a refactor. Splitting the altitudes lets the functional contract stay stable while the per-page specs move with the surface. It is also the split a new reader needs: the functional spec is the entry point; the per-page spec is where a diff reviewer looks.

**Trade-off.** Two places to update, and **no live spec dates itself**. The specs that once carried a currency date dropped it, and `spec/README.md` gives currency to the dated sweep records that read the specs end to end (Segment 19M). 19J.1 gave the reason when it did this to `spec/README.md` first: *a date nobody owns is what let §9.7 describe a card that never shipped*. The trade replaces a figure that rots quietly with one that rots visibly, since a sweep record carries its own date and its own scope. Currency is therefore *assumed* for every live spec, backed by the gates (6.3) and the sweeps (6.5). The assumption has been found false before: in three places by the practice audit, in seventy-five more by 19M, and on 2026-11-06 in the functional spec's §§9.13 and 11.6, which a segment plan scoped to the per-page specs did not think to name (6.1).

### 6.3 A convention becomes a failing test, not a paragraph

**Decision.** Where a convention can be derived from something the repository itself states, enforce it with a test that reads that thing, so the check cannot go stale when it changes. The source can be a code constant, the route table or the file tree. The main gates, by what they read:

- **Code constants.**
  - The `EVENT_SCHEMAS` audit-envelope allowlist: strict in tests, log-and-write-through in production. RRW's registers 203 event types.
  - `tests/unit/test_doc_conventions.py`, nine checks, most of them against code constants. Examples: every lifecycle table in a live spec agrees with `DISPLAY_LABELS`, and the retired button vocabulary is not prescribed in live prose.
  - `tests/unit/test_practice_kit.py`: the practice kit's manifest, the tree and the setup document agree, the document's kit table word for word with the manifest.
- **The route table.** `tests/unit/test_spec_coverage.py` maps each feature routing module to the specs that govern it, 31 of them (`app/web/spec_registry.py`; three infrastructure modules are exempt), and fails on one that has none. `tests/unit/test_package_spec_coverage.py` reads the host's route table against each package's own registry. `tests/integration/test_url_crawl.py` fails on a page that emits a URL outside the mount, and on a new GET route it does not visit.
- **The file tree and the documents' own structure.**
  - `tests/unit/test_doc_references.py` checks that `CLAUDE.md` and `AGENTS.md` are byte-identical, and that every anchored path, every `§N` pointer and every cited pytest node id in live prose resolves.
  - `tests/unit/test_guide_indexes.py` requires a README row for every `guide/` document, live or archived.
  - `tests/unit/test_index_currency.py` checks that no queued-work pointer names an archived plan and that, from Segment 19S on, a `Blast radius` states when it was taken.
- **The rendered pages.** `applydesk/tests/test_pages.py` renders Apply Desk's pages and fails on any visible text, tooltip or script string that cites a ruling, a segment or an AD number. The rule it holds is that a page speaks to its reader, not to the project's history; its first run found 34 such citations (AD1S, #4102). Lines that carried something the reader still needs are kept in `applydesk/guide/removed_help_lines.md` rather than lost (`docs/unenforced_conventions.md` §1.14).
- **The stylesheet.** `tests/unit/test_generated_tools_are_current.py` and `tests/unit/test_contrast_audit.py` both read `base.html`'s inline stylesheet, and `applydesk/tests/test_style_parity.py` holds Apply Desk's to it.
- **The CI workflows.** `tests/unit/test_ci_shards.py` fails when a test file falls out of every shard or lands in two. `tools/ci_lanes.py` picks the lane a PR runs from the paths it touches (Segments 22A and 22K): prose only, one package with what depends on it, RRW alone, or everything. A package's dependents are derived from the test files that import it or read its files, not listed, and `tests/unit/test_ci_lanes.py` fails if one is missed.

**The language-level gates.** Segments 22C–22F and 22H (#3584–#3630, 2026-11-04 to 11-05) added gates that derive from the *language* rather than from something the repository states: pyright in strict mode over every application package (22C took basic mode from 307 errors to 0, 22E strict mode from 1,846), and `ruff format`, with both tools pinned exactly so that the check agrees with the tree. `# type: ignore` is disabled (22F); the only suppression left is a reasoned `# pyright: ignore[rule]`. They are the same decision at a different source: "prefer explicit types", a line of `CLAUDE.md` from the start, became a failing check.

What they found, said plainly, was six behavior defects in about 91k lines, such as an observer collation headed `<h2>None</h2>` and a malformed audit timestamp that raised on Session Home. That is a low yield looking back. The gate's value is forward, on the agent output that arrives every day: application code has since grown to about 138k lines and holds 13 suppressions. The tests are where noise collects. Their suppressions went from 24 on 2026-11-05 to 174 on 2026-12-23, and most of those silenced nothing: 108 named only `reportPrivateUsage`, a rule 22E had turned off for the whole repository. Agents copied the annotation from file to file, and no gate objected to an ignore that ignored nothing. Apply Desk's were cleared the next day, and since 2027-01-02 two gates do: pyright's `reportUnnecessaryTypeIgnoreComment` and ruff's `RUF100`, which reports a `# noqa` that silences nothing or names a rule that is not on. Turning them on cleared 38 of the 110 pyright lines left and 44 of 118 `noqa` lines.

**Why.** The practice audit's decisive finding was not a stale word. `expired → "Closed"` landed on 2026-06-01, and three live specs still said "Expired" three months later. The contradiction had **survived a deliberate whole-folder documentation sweep** that re-read exactly those files. In the audit's words: "Vigilance is not failing here through carelessness. It is failing at the thing vigilance is structurally bad at."

The remedy was the `EVENT_SCHEMAS` idiom applied a second time: the rule lives in code, so drift fails the suite. It caught five live violations on its first run. The later gates follow the same idiom.

**A gate should be proved to catch what it claims.** Segment 19R produced four guards that passed while seeing less than they claimed. So an item that adds a guard can adopt an evidence bar in its definition of done. Before a guard is called complete, its fixture reaches the case, a mutation of the protected property fails, and its recognizer is exercised beyond the current examples. The bar is adopted item by item rather than as a standing rule, and it is left unenforced on purpose, because a check could only confirm that a mutation was *mentioned* (`docs/unenforced_conventions.md` §1.8). The first item to adopt it, 19S Item 2, was caught by it and by its cold read together: three of the four index checks first saw less than they claimed. The readers now look for this too: 21G's cumulative read found a test that could not fail, and so did AD4H's.

**Trade-off.** A gate checks only what is derivable. It verifies *agreement* where the repository states something to agree with; it cannot judge *adequacy*. The coverage gate shows the limit well. Neither of the two missing Tier-1 specs would have tripped it, because both surfaces *had* sections in `spec/operator_ui_concept.md` and lacked only a dedicated contract. It detects a surface with no spec, not a spec that says too little, nor one that says something no longer true.

Not every convention should become a test. The audit rejected a British-spelling check because it cannot tell prose from identifiers and would need an allowlist that grows forever; when the author later set US spelling for new prose (2026-09-07), it was set as a tie-breaker that nothing enforces, for the same reason. `docs/unenforced_conventions.md` records each convention that is deliberately left to a reader, and why.

**A gate reads only the folders it was written for.** Every prose gate was first written when the repository had one home for prose, and named RRW's root folders. Apply Desk then wrote 17 plans, a 1,220-line contract spec and a 125-row findings register, and none of them was read. Dangling paths, unindexed plans and 26 routing modules with no spec mapping passed unseen across the three packages. Nothing was wrong with the gates; the repository had grown homes they did not know about. Segment 23H (2026-11-20) extended each from one list, `APP_DIRS` in `tools/close_check/_manifest.py`, so a new package is added once, and rejected copying the gates per package, which is the drift this section exists to prevent.

**No gate reaches across repositories.** Cordware's `constitution.md` is a copy of RRW's. When the two were compared on 2026-12-23, the copy had missed both rulings of 2026-11-20, a month earlier, and its `CLAUDE.md` still told agents to merge only on the author's word. Both were brought in line that day (`philoyhc/cordware#250`). The copy now names the commit it was taken from, which makes the next gap visible to a reader but not to a test.

One more consequence is operational: **a green `ruff` is not evidence**. Most of these gates read no Python and run only under `pytest`, so a lint-only run passes all of them by not running them.

### 6.4 Separate readers

**Decision.** A change is read by something other than what wrote it. Two readers are checked-in agent definitions under `.claude/agents/`, separate from whichever agent wrote the code. Neither is confined by construction: both have `Bash`. `diff-reviewer` has no `Write` or `Edit` and is read-only by its charter ("You never edit: report, don't fix"); `spec-writer` has them and is held to `spec/` by its charter:

- **`spec-writer`** updates `spec/` to match what shipped **at a close**, may write only under `spec/` (or, at a package's close, that package's own `spec/`), and outside a close verifies and reports: its charter says "Do not re-align the spec to the code" and "Report it".
- **`diff-reviewer`** reads a PR diff cold, with no prior context, and checks it against the governing spec. Among other things, it reports claims in the commit message that the diff does not support and scope beyond the stated purpose, and it reports nothing at all if nothing is wrong. Its charter says "inventing findings to look thorough makes you worse than no reviewer". It carries no model pin, deliberately, because a reviewer should not be capped at a smaller model than the author.

A third reader is external: Codex, a different vendor's model, reviews each pull request when its draft is marked ready. It has gone from a sometime reader to a merge condition: from June to 2026-09-13 it commented on 64 PRs against 658 merged, and since 22 November on **365 of 366**. The agent answers each finding on its thread with a fix or a traced reason not to, and merges only once Codex reports clean on the head.

A fourth reading is periodic: each codebase assessment (6.5) runs three reads by agents with no part in the window's builds, a spec-vs-code audit, a defect read with scratch tests, and a read of the non-RRW packages with a route fuzz. On 2026-11-06 that read found a medium defect the per-PR readers had all passed: a per-row send that Microsoft refused still read as sent (`guide/archive/findings_2026-11-06_assessment.md`, M1). Each reader sees what its framing points it at, and the cold whole-window read is framed differently from any per-PR one.

**A finding is evidence, not an order.** Each finding from any reader is judged on its merits: fixed, or answered with the reason it was not. Another agent's objection is not a ruling (`CLAUDE.md` "Working approach", 2026-12-22). A reader that is always obeyed becomes a second author, and one with less context than the first.

**Why.** This is SDD's second core claim, that maker and checker must be separate, arrived at from RRW's own defect history. The audit classified the thirty most recent fix commits. Six (20%) were documentation corrections a spec reader would have caught. Nine (30%) were logic bugs, several "discovered by review-like activity rather than by the suite". One was a case-insensitive-email P0 found by a fresh reader who thought of the case, and fixed with 265 lines of new tests. Before the readers existed, "a diff goes from written to merged with nothing reading it". The readers close that gap for two of the three defect classes.

**Evidence that the reader catches the class it claims.** The first test was retrospective. `diff-reviewer` was run cold, in a worktree at `9b9cc457` (2026-05-11, "Segment 16A PR 6: Accounts Management tab"), against that commit's diff and the specs as they stood that day, with no hint of what to look for. That commit made the sys-admin invite path match emails case-insensitively while sign-in still matched exactly. Codex reported that inconsistency 25 days later as P0.2, and `ab043317` fixed it. The reviewer's finding #6 names the defect, its mechanism and the test gap, from the diff alone; it came from checking the commit message's claim that the pre-seeded row "picks up the principal naturally". One caveat: the checklist was written after the defect was known, so this shows the checklist *as written* finds it cold, not that one written blind would have.

The record since then is prospective. All 46 plans built and closed since 22 November record their reads in `Status`, most of them one cumulative read, and most reads found something worth fixing. Among it:
- a form save that could drop a question a rule still read (AD2D);
- a final pull of results capped at 256 KB (AD6);
- a mail scope check that passed on a refusal from the token endpoint (U5);
- one ingest alias that could duplicate or retire a dossier (AD4G).

Codex, reading rung by rung, found a different class in the same work, mostly races and orderings: two admins demoting each other into a deadlock (AD2M), a bundle built before its lock, and a pull that concluded a session just reverted to draft (AD2T). Both found some of the same defects, and neither found all of the other's.

**The cadence was measured into shape.** A reader works only when run, and the history of this decision is the history of finding out what "when run" costs.

- **Unrun.** From 2026-09-06 to 2026-09-14, 70 pull requests named `spec-writer` and none named `diff-reviewer`. The reader validated above had not read a diff since the arc that created it. `spec-writer`, chartered for the close, had become the per-rung reader by default. The two were then given separate cadences.
- **Per rung: effective and too dear.** The per-rung read ran from 2026-09-14, and a merge-history audit measured it four days later, recorded here on 2026-09-19 (`tools/pace_audit.py`). A slice carrying a read took a median 49 minutes merge to merge, against 23 without; Codex was reading every slice in the same week, so both readers are in those figures. Of 78 response commits, 58 changed code or tests and fixed live defects. The 20 that changed only prose described the author overclaiming in a plan or a close.
- **Per item (ruled 2026-09-18).** `diff-reviewer` reads once per item, on the item's cumulative diff. A code slice outside any ladder still takes its own read, and a prose-only slice takes none. At `3559c7a7` (2026-09-23), over 134 slices, the median cycle was down from 44 minutes to 31, and a product slice with a response to a read took 38 minutes against 27 without.
- **Per closing unit (ruled 2026-11-20).** Apply Desk's plans have no items, so "per item" had no unit to attach to, and the reads drifted back toward per rung: AD1B recorded five and AD1F eleven. The author ruled that the read attaches to what closes. A segment with no items takes one cumulative read at its last build rung; a segment whose items close independently keeps one per item. Past about 1,500 changed lines the read happens at a rung boundary and a new base starts, and a rung that only adjusts layout or copy after the author's browser check takes none, since the reader cannot see layout (`CLAUDE.md` "Where work runs").

**Say the check once.** The agents changed under this practice as well. A newer model checks its own work unasked, so instructions written to make an older one check at all now buy the same check twice. A review of recent sessions on 2026-12-22 led to a rule with the readers' logic: do what was asked, check it once, and don't re-run tests that already passed on the same tree unless a gate requires it. A bug that is hard to reproduce, or a change to migrations, auth or deployment, still gets as much checking as it needs (#4490). It removed no gate.

**Parallel builders, one read.** Apply Desk's AD1R and AD1S (2026-11-21) built their rungs at the same time: one agent per rung, each in its own git worktree off the plan's merge, while the agent that opened the plan stacked the finished rungs, resolved their overlaps and opened each as its own PR in turn. The closing unit's one cumulative read then covered all of them together, and found what no single rung's builder could: in AD1R, a focus that rung 4's hidden table broke; in AD1S, a spec sentence describing a row another commit had removed. One hazard was new. Git's stash is shared by every worktree of a repository, so two builders checking their tests against the old code with `git stash` swapped each other's changes once. Build briefs now say never to stash.

**What the cadence does not touch.** Under every cadence sits *turn*, the time from the previous merge to a slice's first commit. A whole-history audit on 2026-09-20 found it a floor of 8–10 minutes in every era, barely scaling with the slice's size. To split it into the wait for an instruction and the build before the first commit, a campaign stamped slices' first commits with an `Instruction-Received` trailer (#2495–#2516). Across 37 stamped slices, *wait* was a median **1.9** minutes and *build* **5.8**, so the floor is mostly the agent's own work before it commits: loading context, reading the plan, running the gates. Git reads trailers only from a message's last block, so 21 of the 37 stamps, written in a paragraph of their own, were silently discarded until the tool read the line anywhere. Nothing catches a slice that omits the line, so stamping is a campaign run when a figure is being re-taken, not a standing rule.

**The pace is slower now, and the tool can say less about why.** Since #4125 the median cycle is 31 minutes, and 35 for a product slice, against 27 for product slices over the whole period since #2460. Three limits on that reading are known:
- **Stacked slices have no turn.** 194 of the 367 slices were committed before the previous one merged. The audit once gave such slices a negative turn; since 23H it marks them unknown and says how many there are.
- **Squash merges hide the branch.** Between 2026-10-19 and early November about half of RRW's PRs were squash-merged, which keeps one commit and discards the rest, and the tools, reading merge commits only, missed those PRs altogether until 2026-11-06. They are counted now, with their turn and iteration unknown. Since 22 November every PR here has been a merge commit.
- **The suite grew.** It is part of every slice's floor, and is the next paragraph.

**What the gates cost.** The suite collects 11,784 tests, up from 8,463 on 2026-11-06. A full local run went from about 4 minutes that day to 13 m 36 s on 2026-12-22, both on 4 cores: 39% more tests, and more than three times the time. Three rules hold the cost down. Between edits, only the test files the change reaches are run (22H). Before a push, the change's *lane* is run rather than the full suite (22K): a prose change takes about 35 seconds, a Utilities change about a minute. And CI runs the same lanes, sharded, so the wait after a push stays short: at `db9d6146d`, where everything ran, the longest `CI` job took 2 m 45 s and the longest `CI - Postgres` job 3 m 17 s. The lanes save least where most of the work is: Apply Desk's own lane took 15 m 23 s locally on 2026-12-05, about as long as everything, because its 1,828 tests are most of the suite's time. That is the next cost to measure.

**Trade-off.** Each round of reading costs time, and the cold read happens only because the agent runs it. A skipped read leaves no trace except that its unit's `Status` records no findings, so that record is how the next audit re-measures whether the cadence holds. On the evidence since 22 November, it does. Codex is the exception: as a merge condition it leaves a review on every PR, which is the one reader whose absence the history would show.

### 6.5 Periodic sweeps and snapshots, not continuous synchronization

**Decision.** Keep spec and code in agreement through scheduled sweeps and dated snapshots rather than a per-PR sync requirement.
- **Snapshots.** Twenty-seven dated codebase assessments have been written in the Claude Code lineage, and four whole-repository assessments in a separate Codex lineage that ended on 2026-09-30. Each audits the functional areas against the code — "a route registered, a service function called, a test covering it — not against the spec's own claims". Each measures the same things the same way: lines by area under the classification pinned in `guide/assessment.json`, duplication and churn from `tools/code_metrics.py`, and test runtime locally and per CI job. The current one is `guide/codebase_assessment_23dec.md`.
- **Registers.** Since 2026-11-02 every assessment files a findings register beside it, `guide/findings_<date>_assessment.md`: one row per defect, drift or gap, tagged by who decides it (the code, the author, or the spec), and struck by the PR that fixes it. Apply Desk took the idea to a single application: `applydesk/guide/archive/findings_2026-11-18_assessment.md` drove every screen in Chromium through four lenses and filed 125 rows. Three days later every row had an end: struck, declined, or moved verbatim into a deferred file named for the stage that would take it. The five registers of the 2026-11-20 sweep and assessment, 94 rows, were worked to empty in about a day. A register's end state is not "all fixed" but "nothing left without a home". The deferred rows did get taken: each AD2 segment names the findings it takes, and strikes them at its close.
- **Sweeps.** A whole-folder drift sweep is due every eight weeks or 500 merges, whichever comes first. `tools/close_check.py --stale` answers whether one is due.

**Why.** Per-PR sync would be a rule the practice already breaks by design (6.1). Sweeps fit the phase model: a segment closes, its spec is written on the way out, and periodically someone reads a whole folder against the whole codebase to catch what the closes missed. A register turns a snapshot from an opinion into a checklist: what it found cannot evaporate between snapshots, because the next one opens by settling the last one's moves.

The snapshots have paid. One fixed two real logic bugs with regression tests. The 2026-09-04 assessment caught its own area-classification error, where generated HTML had been counted as templates for a phantom +38%, and pinned the classification so that every later snapshot counts the same way. The 3 November snapshot's medium defect, a directory recheck that changed setup without sending a validated session back to draft, was found by its defect read and fixed the next morning (#3568).

**Trade-off.** This is the mechanism that missed a one-word, three-place contradiction for three months. A sweep is only as good as the reader's attention on the day, and a reader re-reading a familiar file is the weakest reader there is. That is why 6.3 exists: the sweep finds what a person can find, and the gate finds what a person cannot. Neither replaces the other. A snapshot also finds a defect only after it has shipped.

**And a sweep runs only when someone asks whether it is due.** The last one was due at 500 merges and ran at 670. On 2026-12-23 the tool read 704 merges since 2026-11-20, so the next was overdue too, and with it the assessment that goes alongside. Twice in a row is a trigger nobody is watching, not bad luck. At the pace since then, 500 merges is little more than three weeks, well inside the eight the calendar half allows, so the merge count is the half to watch. Since 2027-01-02 the agent shows the tool's answer in every hand-off and at every segment close. Nothing is scheduled: the author still decides when a sweep runs.

### 6.6 The human is the verifier of last resort — and there is no autonomous loop

**Decision.** End-to-end verification of anything the test suite cannot exercise is done by the author looking at it. That covers templates, redirects, layout, in-browser JS and real auth. The author looks at each closing unit that changes what a person sees: on a local run, or, since 2027-01-02, in the agent's review sheet (below). What only a deployment shows, real auth, the directory, mail and the network, is checked on Azure after a release the author dispatches. A PR description must say what was not verified rather than claim that it was.

When the author cannot look yet, the work still merges, and the look that is owed is recorded, never assumed. Since 2026-11-22 it goes to a register, one per package (`guide/things_to_check_in_browser.md`, `applydesk/guide/things_to_check_in_browser.md` and Residential's). A row is ticked when it is checked, and a section is deleted when all its rows are. On 2026-12-23 the three registers hold 45 open rows, 38 of them Apply Desk's. A segment that changes what a person sees now usually closes *after* its browser check, and that check has kept finding things: AD4E, AD5 and AD6 were checked in one sitting, and its fixes took three PRs (#4470–#4472).

No agent runs unattended. An agent follows a pull request it opened through CI and review, under the instruction that opened it. It does not start new work on its own, and it merges only on the author's word. Since 2026-12-23 that word is standing, and takes three forms:

- **"Build it."** Telling an agent to build a plan, an item or a set of slices delegates the merging of every PR in it. The agent works down the ladder, merging each PR once CI is green on the head, Codex has reviewed that head and any valid finding is fixed, and any read owed is done. It pauses for rulings: a design or spec question, a finding that needs the author's judgment, or a migration, auth or deployment change the plan did not cover. The author's browser check follows the run, and the pages it owes are listed at the end.
- **A batch handed over by name** as `babysit-merge` (ruled 2026-10-23) runs the same way; that skill holds the detailed gates for both.
- **A single PR outside a build** merges on the same gates, unless it is of a kind `CLAUDE.md` "Working approach" reserves for the author, such as one that touches migrations or auth or needs a browser check first.

"Don't merge" or "wait" always wins. Before this, the author gave the word PR by PR or run by run ("merge when passing"), and the answer was nearly always yes: asking added a turn and no judgment. What stays the author's each time is a segment close, and a release to the deployment with the import that precedes it.

**Why.** Half of RRW's real defects live where no reader can see them. The audit's census put **fifteen of thirty** fix commits (50%) in the browser-only class: caption selectability, a 4 px misalignment, a keypress toggling a card, all "touching only templates and `tools/`". Against SDD's central claim that specs catch what unit tests cannot, this is the class *neither* catches, because a layout has no machine-checkable definition of done.

The practice has three partial answers. Scaffold-first (Section 5) puts a new surface in front of a person before it is wired. The agent can also drive a headless browser to measure a layout or take a screenshot, and render a mockup from the real page for the author to choose from. And it runs a unit's checklist before the author does (below). None of these is a person looking at the shipped page. Scaffold-first applies only to new surfaces, and a measured layout is only as good as the question asked of it. So the gap is not "nothing looks at layout" but "nothing looks at layout *twice*".

**The author may look at pictures instead of walking the list** (ruled 2027-01-02). The agent's run also writes a review sheet: numbered pictures, each under what to look for, read top to bottom and answered by number. Reading it counts as the author's look, and walking the list becomes the author's choice. Three things are still done by hand:

- real sign-in, mail and anything else on Azure, always;
- a new page or flow, once, because a picture does not show that something is awkward or slow;
- any step the sheet could not show.

It was tried on two units. On Apply Desk's AD7A the author read the sheet and then walked all nine steps, and the walk found nothing the sheet should have shown. The author's one finding came from a picture that the run and two looking agents had passed over. On AD7B the author read only the sheet, 57 pictures, and accepted them all. That shows that the sheet can be used alone, not that it missed nothing: no walk was there to compare. So the person has not left the loop. They look at what the agent saw, in less time, and what they look at is still the page. If a fault turns up later that the sheet should have shown, the ruling is the author's to take again.

**How much is checked depends on what the unit changed** (ruled 2027-01-02). A unit that changes nothing a person sees takes no browser check. One that wires behavior behind an agreed scaffold, with no new template or style, gets the run and the sheet, and the author reads what the sheet puts first. A new or changed surface also gets a second agent that only looks, and the author reads the whole sheet. What only a deployment shows is the author's, on Azure. The `browser-check` skill has the table. The look stays **before the unit closes**, not before a release: a layout mistake that reaches `main` is built on by the next unit.

**The run also looks where nobody asked it to** (since 2027-01-02). It measures the pages that links reach, three of each kind, on the code before the unit and after it, and lists every difference (`tools/browser_check.py --pages`). That answers a question no step asks, whether a page the unit was not about has moved. It does not see what only a click opens, or another person's pages, and it lists what it left.

**The agent looks first.** Since 2026-12-31 the agent runs a unit's browser checklist itself before the author is handed it (the `browser-check` skill, `tools/browser_check.py`): in a fresh agent that did not build the unit, headless, on a throwaway local copy that can send nothing, through the browser only, with nothing relaxed and no code changed during the run. The trial was Apply Desk's AD3. The agent ran its 35 steps; 34 passed, and the other was a fault in the list's wording. The author then walked the same list: every step passed, and they still raised four things no step asked about, a missing gap, two sets of buttons live too early, and a rule worth reconsidering. The run settles whether the page does what the list says, and it finds a step nobody could follow. It does not find what the list forgot to ask, which is where the author's attention is worth most. That attention now goes to the sheet. So the run ticks no row: the author does, or says to, after the sheet or a walk. Of the three that were conventions, the run has asked every page about the two sets of buttons since 2027-01-02 (`tools/page_conventions.py`); the gap stays with whoever looks, because no stylesheet rule states it.

The loop-engineering threshold for running autonomously is a machine-checkable definition of done, and work long enough for autonomy to matter. A solo project whose slices are sized to be reviewed in one sitting does not meet it, and the audit says so in as many words. The `diff-reviewer` says the same about itself: "You will not catch rendering, layout, or in-browser JS behaviour. Those need a browser, not a reader."

**Why delegated merging is not a loop.** Merging on standing gates moves the author's word from each PR to the start of the work. It removes a question that had one answer, and nothing else. The agent still works a queue the author named, stops at the end of it, and stops earlier at anything undecided. What it does change is when the author looks: the browser check follows the run, so a layout mistake in rung 2 may be built on by rung 5. Scaffold-first is what limits that, because the shape was agreed before the run began.

**Trade-off.** The verifier is a person, and the practice's throughput is bounded by that person's attention. That is accepted deliberately as the right shape for the project's scale, not as an immature version of an autonomous one. It is also where the practice's answer is most partial: the browser-only class is "both the largest measured category of real defects here and the one no layer of the current practice catches". A deployment adds a second class with the same property: a refused send, a missing mail permission or a directory that answers slowly can be faked in a test but only met on Azure, and the author's check there is the only thing that meets it.

### 6.7 The reasoning travels with the change

**Decision.** Commit messages and PR bodies carry the *reasoning* — what was found, what was measured, why the obvious alternative was not taken — and not only the change. Plans record what was intended and what was done. Dated documents such as audits and assessments are annotated rather than silently rewritten. The merge policy is written in `CONTRIBUTING.md` rather than enforced by branch protection, after measurement showed it was already followed: wait for the Postgres job when the diff touches `alembic/`, `app/db/` or any querying service; merge ahead of it for docs and dev tooling. A reviewer's finding that is not fixed is answered on its thread with the path traced and the reason, so the decision not to act is itself on the record.

**Why.** The failure mode the vibe-coding literature names most sharply is "debugging code *nobody fully wrote or owns*". RRW's mitigation is that the intent is recoverable. The audit reconstructed a three-month-old drift's frequency evidence from commit messages alone, "precisely because of that". It is the same principle as the audit-event envelope on every mutating service (design rationale §6.7), applied to the codebase instead of the data: defensibility by construction. Writing the merge policy down rather than enforcing it comes from the same instinct. The audit found the judgment was sound, and one paragraph "survives a second contributor or a six-month gap" where branch protection would have added ceremony to a process that did not need it.

**Trade-off.** Long commit messages, long PR bodies, and an instruction file that grows. `CLAUDE.md` reached 266 lines before the audit's context-hygiene finding cut it to 183, by removing a fifty-module inventory that was duplicated in `spec/architecture.md` and *incomplete* there. It had grown back to 345 lines by 2026-11-20, each addition with a good reason, and that was the trouble: the file had come to carry the reasons as well as the rules, and an agent reads it at the start of every session, whatever the task. On 2026-12-23 it was cut again, from about 3,710 words to 2,800, by one test: *a rule stays, and its reason moves to the document that owns it*, mostly this one. With the merge rules added the same day it stands at 3,003 words and 315 lines. Nothing held it there, and ten days later it stood at 3,176 words. Since 2027-01-02 it has a budget of 3,000 words (author), stated at its head and held by a test. A rule that would pass it has to displace something: a procedure to its skill, or a reason to this document.

Reasoning written everywhere is written twice, and twice-written reasoning drifts; that is the same lesson as 6.3, one layer up. The plan budgets and `Status` compaction (Section 5) are the counter-pressure inside `guide/`. This document is no exception: between 2026-11-21 and 2026-12-23 it was touched only where a segment needed it, and by the end its headline figures were six weeks old and described a repository without Apply Desk's database in it.

---

## 7. What RRW's practice deliberately is not

Scope discipline is part of the practice, so the exclusions are worth stating directly.

- **Not spec-as-source.** Code is edited by hand (by an agent, at the author's direction), and no spec is compiled into anything.
- **Not spec-first at PR granularity.** About a third of code PRs also touch a spec, and a fifth of recent ones, and the phase rule (6.1) makes that a design rather than a lapse.
- **Not executable-spec.** The gates derive from what the repository states, or, for the type and format gates of §6.3, from the language itself, not from acceptance criteria written as tests.
- **No branch protection.** It measured that the stratified merge policy was followed without it.
- **Spec adequacy is not gated.** `tests/unit/test_spec_coverage.py` fails when a routing module has no spec at all. It does not judge whether a spec says enough, and there is no per-PR spec-sync gate, which would contradict the phase rule.
- **No spelling check.** The check was rejected on evidence.
- **No security scanning in CI.** That is recorded as a candidate in `guide/deferred_consolidated.md`, not silently absent.
- **No deployment from this repository.** It holds no cloud credential and no deploy workflow; a private repository imports a green commit and releases it.
- **No autonomous loop** of any kind. An agent merges, on standing gates, only work the author started (6.6).

Most of these are chosen. The security scan is deferred with a stated reason, which is the practice's way of saying "not yet" without saying "never". The coverage gate and the type checker were once in the same position, and both shipped, which is what "not yet" is supposed to turn into.

---

## 8. Measured against the claim

SDD's central claim is that specs catch what unit tests structurally cannot. Against RRW's own defect census (the practice audit's thirty most recent fix commits, 2026-05-16 → 2026-09-04):

| Defect class | Share | What catches it in RRW |
|---|---|---|
| Documentation drift: spec says one thing, code does another | 6 (20%) | The gates where the repository states something to derive a check from; `diff-reviewer` and `spec-writer` otherwise; the sweeps and assessments last |
| Logic bugs that landed with regression tests | 9 (30%) | The suite for the regression; a separate reader (`diff-reviewer` per closing unit, Codex on every PR, an assessment's defect read) for the discovery |
| Browser-only: layout, selection, keypress, template JS | 15 (50%) | The author, looking, at the page or at its pictures. Nothing else |

The claim holds for the first class and half-holds for the second. For the largest class it is simply not the relevant mechanism, and a practice that pretended otherwise would be worse for it. The census has not been re-taken, and it predates the readers' current cadence, Codex as a merge condition, and Apply Desk. Its shares should be read as September's.

The 2026 literature characterizes AI-authored code by its shape: churn up 41%, duplication up 4×, refactoring collapsed. RRW measures itself with `tools/code_metrics.py`.
- **Churn is 1.1×** at `db9d6146d`, over all PRs on `main`. Of the deleted Python lines, 53.4% were under fourteen days old, against 48.0% of all lines in those files at that moment. The ratio was 1.0× on 2026-09-04, 1.1× on 2026-09-23 and 1.2× on 2026-11-06 and 11-20. So recent work is rewritten a little more than its age alone explains, which matches a project that refines each surface in small passes after the author looks at it. It is the figure to watch, because the literature's AI shape starts here.
- **Duplication is 4.1%** at ten-line blocks for production code (`app/`), from 6.3% on 2026-09-23 and 4.5% on 2026-11-06. The largest hits are still the sibling roster route slices, up to 32% of a file in duplicated blocks, which is the one real finding. The tool reads `app/` and `tests/` only, so what Apply Desk copied from RRW on purpose (its audit envelope, its styles) is not in the figure.

The codebase does not have the shape. Whether that is *because of* the practice is an inference; that the practice was in place while the codebase was built is a fact.

Where the practice is measurably behind:
- the browser-only class, and its deployment-only cousin (6.6), with 45 looks owed;
- a spec set that is reliably right only at the boundaries of segments and items, and not across the whole corpus when one segment changes something the corpus assumed (6.1);
- its periodic cadences: the sweep and the assessment are overdue, for the second time running (6.5);
- a separate reader whose running depends on the agent that runs it (6.4), though the record since 22 November is complete;
- its reach: a gate or a tool that names its folders has to be told when the repository grows one, and nothing checks the copies in other repositories (6.3); the duplication figure still covers RRW alone;
- its suite, whose local time has more than tripled in seven weeks (6.4).

Several of these share a cause. What runs on every change or at every close held. What waits for a date, a count or a phase slipped.

---

## 9. Where the practice sits now

Read against the four shapes in Section 2, RRW is **spec-anchored with a phase rule**: plans lead in, specs settle out, the archived plan records the close, and disputes are settled in `spec/`. It is **mechanized at the seams** where the repository or the language states something a check can be derived from, it offers new gates an evidence bar of proof by mutation, adopted item by item, and it has shown it will retire a convention rather than mechanize it badly. It has **separate readers** on a cadence measured into shape: one cold read per closing unit, an external model on every PR as a condition of merging, and a cold whole-window read at each assessment, whose findings become a checklist. And it has a **human verifier** where nothing else can look, held deliberately rather than as a stopgap, who starts, rules on, looks at, closes and releases the work, and no longer has to be asked before each merge.

**It carries.** Apply Desk went from an empty folder on 2026-11-12 to an application with its own database, a form its applicants fill in, evaluators, and a working handoff to Review Robin, by 2026-12-16: about 30,000 lines of application code, 51 archived plans, and specs written at each close. It kept the plan shape, the length budget and the read record better than RRW did over most of its own history, because it began with them. Where it strained was not the habits but the machinery's reach and the authority model: gates that did not know its folders, a read cadence with no unit to attach to, a ruling layer with no one to fold it. The first two were fixed within days of being noticed. The third waited a month for a plan of its own (6.1).

The practice audit's verdict was that RRW is "ahead on the thing that is hardest to retrofit and behind on the thing that is cheapest to fix". It was ahead because a spec set, a layered document model and a habit of writing reasoning down were there from the first commit and cannot be bolted on later. It was behind because the specific gates, the reviewer and the merge policy were each a file, and each was written in an afternoon once the evidence pointed at it.

The months since bear the asymmetry out. The language-level gates, the formatter, the CI split, the package lanes and the readers' cadence each arrived in a day or two, and each was measured first. They also show the cost of the cheap part's absence. A pace tool nobody re-ran stopped counting half the PRs; a sweep nobody asked about ran late twice; a juncture nobody planned went by, and its fold came a month late. That is the audit's original lesson about vigilance, met again at a larger grain. **The expensive part of spec-driven development is the culture of writing things down before and after acting on them, and that part has to be there on day one. The cheap part is the tooling, and it can wait for the evidence, but only if someone keeps taking the evidence, and the surest way to do that is to tie the taking to something that already happens.**

---

## 10. The thesis in one paragraph

RRW practices a form of spec-driven development in which **plans carry intent into a segment, specs settle it on the way out, and the archived plan records that they did**. That phase rule makes the spec reliably right at segment boundaries and the plan reliably right inside them, rather than pretending either is right always. Where a convention can be derived from something the repository or the language states, the convention is a failing test, and an item that adds one can adopt the bar of showing it fails when the rule is broken. Where it cannot, a separate reader checks the diff against the spec, and periodically a cold reader checks the whole window and leaves a checklist. Where nothing can read — layout, selection, the browser, the live deployment — a person looks, and the practice says so instead of claiming otherwise. An agent may carry a build the author has started through to its last merge, but the practice runs no autonomous loop, because its definition of done is not machine-checkable for the defects that actually occur. It writes its reasoning down at every step, so that a codebase no one fully wrote is still one someone can fully explain. It was doing this before the term went mainstream, it measured itself against the term when the term arrived, and it kept the parts that held.

---

## Appendix — SDD prescription mapped to RRW practice

| What SDD prescribes | RRW's response | Evidence (re-takeable) |
|---|---|---|
| Specs are the source of truth | Yes, at segment boundaries; the plan is the source of truth inside a segment (§6.1) | `spec/README.md` authority statement; `guide/todo_master.md` "day-to-day source of truth for its own slices"; 19A "writes its spec on the way out" |
| Spec before code | On day one, literally; thereafter *plan* before code, *spec* after | First-day commit order 2026-04-27; over code PRs in any package at `db9d6146d`, spec co-change 36% (21% since 22 November) against plan co-change 50% (47%); all 46 plans closed since then pass `tools/close_check.py`; the #2047 → #2062 arc |
| Requirements / design / tasks | One plan per scope, items within it: Opportunity → Decision → Judgment calls → Blast radius (measured) → PR ladder → Definition of done → Doc impact → Status | `guide/segment_plan_template.md`; `.claude/skills/segment-plan/SKILL.md`; `guide/archive/segment_19S_post_assessment.md` Item 10 |
| Spec catches drift tests cannot | A gate derived from what the repository states, where it states something; elsewhere a separate reader; last, the sweeps and assessments | The gates in §6.3; `app/services/audit.py` `EVENT_SCHEMAS`; 6/30 fix commits were doc drift; `guide/archive/findings_2026-11-06_assessment.md` §4 |
| Maker and checker separate | `spec-writer` (at a close; reports divergence otherwise), `diff-reviewer` (cold, report-only, no model pin, once per closing unit), Codex on every PR the agent opens, as a merge condition, and an assessment's cold whole-window reads. Validated retrospectively: run cold at `9b9cc457`, `diff-reviewer` found Codex's P0.2 (`ab043317`) 25 days early | `.claude/agents/`; `CLAUDE.md` "Where work runs"; each closed plan's `Status`; the Codex search in the note below |
| Machine-checkable definition of done | For code and specs, yes: 11,784 tests, run on two dialects less the browser tests, plus the gates, with pyright strict and `ruff format` among them. For UI and the live deployment, no: the author, looking | 15/30 fix commits browser-only; `CLAUDE.md` "Where work runs"; `guide/things_to_check_in_browser.md`; `pyright`; `ruff format --check .` |
| Spec coverage enforced | For absence, yes: every routing module registered, RRW's and the packages', every mapped spec a live file, the declared-debt baseline empty. Adequacy, no | `tests/unit/test_spec_coverage.py`; `tests/unit/test_package_spec_coverage.py`; `constitution.md` II |
| Living spec, continuously synced | Periodic instead: 27 + 4 dated assessments in two model lineages, each with a findings register since 2026-11-02, drift sweeps on a cadence that has twice run late | `guide/codebase_assessment_23dec.md`; `guide/archive/codebase_assessment_*.md`; `tools/close_check.py --stale`; `docs/archive/practice-audit-2026-09-04.md` §2 |
| Code as a generated artifact | No. Hand-edited by agents at the author's direction; specs are prose | — |
| Autonomous agent loops | No, on stated grounds: the definition of done is not machine-checkable for the defects that occur. Merging is delegated, on gates, inside work the author started (§6.6) | `docs/archive/practice-audit-2026-09-04.md` A.5; `CLAUDE.md` "Working approach" |
| The codebase should not take the AI-authored shape | Measured: churn 1.1×, duplication 4.1% at ≥10 lines | `python3 tools/code_metrics.py` (deterministic; about eight minutes, most of it the churn walk) |

**Re-taking the numbers.** The current-state figures above were taken at `db9d6146d` on 2026-12-23. They need the full history: in a shallow clone, run `git fetch --unshallow` first, or every count from `git log` is silently short.

- **Spec folder size:** `ls spec/*.md | wc -l; cat spec/*.md | wc -l`.
- **Archive counts:** `ls guide/archive/segment_*.md | wc -l`, and the same under each package's `guide/`.
- **Co-change rates:** classify each pull request on `git log origin/main --first-parent` by the paths in `git diff --name-only <sha>^1 <sha>`. A pull request is a merge commit, or, since #3150 (2026-10-19), a squash commit whose subject ends `(#N)`; `--merges` alone misses the squash-merged ones. Code is a `.py` or `.html` file under `app/`, `cordware/` or a package folder, outside `tests/`. A live spec or plan document is under the root's or a package's `spec/` or `guide/`, but not its `archive/`. Until 2026-12-23 this document counted RRW's `app/` alone; that classifier reads 32% spec and 46% plan over 2,249 PRs, as it did on 2026-11-06.
- **Closes:** `tools/close_check.py <id>` for each plan archived in the window; the reads are in each plan's `Status`.
- **Test count:** `pytest --collect-only -q`.
- **Test runtime:** `pytest -n auto --durations=15` timed on the container, and the per-job times of the `CI` and `CI - Postgres` runs on `main` at the pinned SHA (the codebase assessment records both).
- **Type and format gates:** `pyright; ruff format --check .`; suppressions, `git grep -c "pyright: ignore" -- '*.py'`.
- **Cadence figures:** `python3 tools/pace_audit.py --cut 2460`, or a later cut for a recent window. Turn and iteration rest on the merge-committed PRs that were not stacked.
- **Churn and duplication:** `python3 tools/code_metrics.py`.
- **Codex coverage:** a GitHub search, `is:pr is:merged commenter:chatgpt-codex-connector[bot] created:>=2026-11-22` against the same without `commenter:`, in `repo:philoyhc/review-robin-web`. It needs the API, because PR comments are not in git.
- **Browser checks owed:** `grep -c '^\s*- \[ \]'` over the three registers.
- **Defect census:** `docs/archive/practice-audit-2026-09-04.md` §4 R2, as of that audit.
