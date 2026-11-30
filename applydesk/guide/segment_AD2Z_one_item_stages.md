# Segment AD2Z — One item per stage

**Opened:** 2026-11-29 · **Theme:** a stage is its item, so Process asks for one name and one set of dates; only gates that run together share a stage · **Related:** `applydesk/guide/ad2_series.md`, `applydesk/spec/applications.md` ("The Process page"), `applydesk/stages.py`, `applydesk/timeline_checks.py`, mock-up in `applydesk/docs/process_stages/`

## Opportunity

- **Two layers to fill in for one thing.** A stage holds items (the Form, Create dossiers, gates, an outcome), and each layer has its own name and dates. Building "Applications, then Review, then Shortlisting" today means a stage card, its name and dates, then an item inside it with its own. Only parallel work needs a stage holding several items, and the author expects that to be rare (2026-11-29).
- **The outcome is folded into its gate's stage.** Three of the seven sample stages hold a gate and an outcome together (`stages._STAGES`). Yet a gate stores what it collects as it is entered, and an outcome is a separate act: it writes a decision to Dossiers, the timeline and announcements. A process can run with no outcome until the end (author, 2026-11-29).
- **No exercise is stored yet** (author, 2026-11-29), so the model can change without a data migration's care.

## Decision

- **A stage holds one item, or gates running together** (author, 2026-11-29). Its kind is one of *Form*, *Create dossiers*, *Gate* (one or more gates) or *Outcome*. Only gates may run together, for the MVP.
- **The word stays *stage*** (author, 2026-11-29): Home, the applicant's timeline, the rulings, the specs and the code use it.
- **A single-item stage is its item.** Its name and dates are the item's, entered once.
  - **Form:** the stage's dates are the form's window. `stage.form_opens_at` and `form_closes_at` go.
  - **Create dossiers is a setup stage** (author, 2026-11-29). It is undated, it is never shown to participants, and when it exists it is stage 1. Its card is pinned to the top of Process. It still publishes, since publishing is what creates its dossiers (ruling 81).
  - **Gate:** the stage's dates are the gate's review window. A gate's own `review_from` / `review_to` are used only inside a stage of several gates, blank meaning the stage's.
  - **Outcome:** one date, a **milestone**, not a span (author, 2026-11-29). It is the stage's `ends_at`, and `starts_at` stays NULL. `outcome.due_at` goes.
- **A stage of several gates** takes a name of its own (*Interviews and references*), and its dates span its gates.
- **A stage's kind is stored**, as a `stage.kind` column in place of `holds_form` and `holds_candidates`. The checks read it.
- **Each stage publishes on its own**, as today (author, 2026-11-29).
- **A new stage opens where the previous one ends** (author, 2026-11-29): its start is filled from the previous stage's end, or from its date for an Outcome. Create dossiers, being undated, fills nothing.
- **The Process page as mock-up v1:**
  - a card per stage, showing its number, its kind as a tag, its name, a line of essentials and its status;
  - *+Stage* between stages, with a menu of the four kinds, greyed where the rules refuse;
  - *+Gate alongside* in a gate's button row, before *Replicate*;
  - in a stage of several gates, one gate open at a time across the stage, the others side by side below it;
  - an Outline listing the stages, a group's gates indented under it.
- **The timelines draw an Outcome as a milestone**, a dot on its date, on Home and on the applicant's page. Create dossiers is on neither timeline (author, 2026-11-29). On Home it belongs to the operator's part (*Operator only*, `home_ops`): a lead row before the first stage's, giving its status, its count of dossiers (*10 dossiers*), anything blocking its publication, and a link to Dossiers.

**Rejected:**
- **Items with their own dates and dependencies, no stages.** It is the most general option, but it scatters publishing, applicant visibility and the timeline's names across items, for a case the author calls rare.
- **The outcome as a footer of its gate's stage.** An outcome is its own act and may come later or not at all (author, 2026-11-29).
- **The word *step*.** It would be a rename with nothing gained once a stage is its item (author, 2026-11-29).

## Semantics

- **Kinds and counts.**
  - At most one Form stage and one Create dossiers stage per exercise.
  - The first stage is a Form or Create dossiers, as `timeline_checks` requires today.
  - Create dossiers, when it exists, is the first stage (author, 2026-11-29). This replaces "never after the Form": nothing may come before it, a gate included.
  - A Gate stage holds one or more gates. Every other kind holds exactly one item.
- **Order.**
  - An Outcome may follow anything, including another Outcome.
  - A gate may come before the Form, its outcome deciding who may apply (author, 2026-11-13). *Amended at rung 7h: only after Create dossiers, which is first; a gate or an outcome never is.*
  - The warning "no outcome follows the last gate" stays.
- **Dates.**
  - A span's end follows its start, as `StageDates.valid` checks.
  - An Outcome has one date and no start.
  - Create dossiers has no dates. Publishing it does not ask for any, and it carries no *Shown to applicants*.
  - A gate inside a stage of several keeps its window within the stage's dates.
  - The filled start of a new stage is a proposal; the operator may change it.
- **A stage of several gates.**
  - *+Gate alongside* on a gate stage adds a gate to it.
  - *Split into separate stages* gives each gate a stage of its own, each taking its gate's window.
  - Removing a group's last gate but one leaves a one-gate stage, which keeps the group's name.
- **Readers of the form's window** (`stages.form_window`, `submissions.is_open`, AD4C's close time, AD4H's *Current stage*) read the Form stage's dates.

## Judgment calls — decided

- **Drop the columns, not just stop reading them** (2026-11-29): with no stored exercises, a column left unused is a trap for the next reader.
- **The Outcome's date in `stage.ends_at`** (2026-11-29): one date column per stage, read the same way for "opens where the previous ends".

## Blast radius (measured)

Taken 2026-11-29 at `4e158cd`.

| What | Count | Command |
|---|---|---|
| App modules reading `holds_form` / `holds_candidates` | 5 / 6 | `grep -rln "holds_form" applydesk --include=*.py \| grep -v tests \| wc -l` (same for `holds_candidates`) |
| App modules reading the form's own window | 4 (`form_opens_at`/`form_closes_at`), 2 (`form_when`) | `grep -rln "form_opens_at\|form_closes_at" applydesk --include=*.py \| grep -v tests` |
| App modules walking a stage's `.columns` | 12 | `grep -rln "\.columns" applydesk --include=*.py \| grep -v tests \| wc -l` |
| Sample stages holding a gate and an outcome | 3 of 7 | `stages._STAGES`, each stage's kinds counted |
| Process templates | 2 files, 2,491 lines | `wc -l applydesk/templates/applydesk/operator/_process*.html` |
| Timeline readers | 5 (`me_lobby`, `routes_me`, `routes_operator`, `operator/home.html`, `me/exercise.html`) | `grep -rln "timeline.of\|_timeline.html" applydesk --include=*.py --include=*.html \| grep -v tests` |
| Test files naming a stage | 44 | `grep -rln "stage" applydesk/tests --include=*.py \| wc -l` |
| Specs naming a stage | 3 (`applications.md`: 167 lines) | `grep -c "stage" applydesk/spec/applications.md` |

## Status

Open. Rung 1 merged (#4309). Rung 2 split in two (2026-11-29, author: "split if necessary"):
- **2a, the shape.** `stages.problems` refuses a stage holding more than one kind of item and Create dossiers anywhere but first. `timeline_checks.POPULATE_NOT_FIRST` replaces `POPULATE_AFTER_FORM`. Process's add buttons follow, on the server and in the script. The samples' and the fellowship fixture's mixed stages are split, each outcome a one-day stage after its gates. No schema change yet.
- **2b, the schema.**
  - `stage.kind` replaces `holds_form` and `holds_candidates`.
  - `form_opens_at`, `form_closes_at` and `outcome.due_at` are dropped (`ad2z1_stage_kind.py`). Rows are carried both ways for the one-kind stages; a mixed stage keeps its first kind and loses the rest, accepted since no exercise is stored. No test runs the revision with rows.
  - The Form's window is its stage's dates: the form item's own Opens and Closes are gone.
  - An outcome's stage is a milestone (`stages.on`) on its outcome's Due, stored as the stage's `ends_at` with no start. Its stage dates are hidden on Process.
  - Create dossiers is stored undated and unshown, its stage dates and *Shown to applicants* hidden.
  - Publishing an outcome's stage asks for its date, and Create dossiers' asks for none.
  - `StageDates.valid` admits a start equal to its end, which is what a milestone is.

Found at 2a:
- An outcome's evaluator email takes its sample evaluator from the gates the outcome reads (`stages.scope`), no longer its stage's gates, which it no longer shares.
- An outcome's emails are named for its own stage now (*Selection: Outcome · Applicants*).
- The stage under way no longer carries a *Next: Outcome* item: the outcome is its own stage after it. Rung 5's milestone takes this up.
- Replicating a stage no longer copies an outcome with its gates, so a replica's rule renaming has nothing to rename. Its tests now check that an outcome reads the copied gates by its scope.

Rungs 3 and 4 (2026-11-30):
- *+Stage* sits in a bar below each card, inside it, so the cards stay siblings for moving. It replaces the card's own *+Stage*. Its *Create dossiers* is always greyed, since a stage added below another is never first.
- A stage's item buttons (`pc-adds`) show only while it is empty. A gate stage takes more gates from *+Gate alongside*.
- A gate alone in its stage has its own window hidden, and cleared while the stage is a draft. The RA model's Interviews stage now ends on 2 Dec, where its gate's own window did, and that gate has no window of its own.
- One gate open at a time applies to opening by hand and to adding a gate. A page loaded with several open leaves them open.
- Found: rung 2b's hidden Starts and Ends (an outcome's stage, Create dossiers) still showed, because `.fc-l`'s display beat `[hidden]`. This is fixed by `.pc-row > [hidden]`.
- Deferred to the author's check: a single-item stage's name is still entered twice, once for the stage and once for its gate or outcome. Gate and outcome names feed Review Robin, rules and emails.

Rung 5 (2026-11-30):
- `timeline.of` leaves Create dossiers off both pages. Home's operator part leads with it (`home_ops.lead`), and `home_ops.timeline_rows` keeps the other stages' rows lined up with the timeline.
- An Outcome's stage is `StageView.milestone`. Horizontally it is a dot on a line; vertically its number sits in a square. Its *Now* marker reads *Today*.

The `diff-reviewer` read of `549f753..3265d5f` (rungs 2a–5), 2026-11-30. It ran once and found six things:
- Fixed: a draft Create dossiers first owed *Dates* on Home. `setup_missing` now reads the first stage after it.
- Fixed: *Split* left the first gate's own window behind. Each stage now takes its gate's window.
- Fixed: a Create dossiers card that was not first could not move up to first. It is pinned only once first.
- Fixed: stale prose (Process's intro, `me_lobby`, `form_window`, `Outcome.due_at`). `me_lobby`'s Form branch is gone, since the form's window is its stage's.
- Accepted: the migration's lossy carry of mixed stages (above).
- Not a defect: Replicate on a Form or Create dossiers stage, since the copy leaves that item behind.
- The rung 2 sentence "the save payload takes a stage's kind" overclaims. The server derives the kind from the stage's items.

Rung 7a (2026-11-30):
- A stage's single item stays in the page, so the rules, emails and save code read it as before. It is drawn flat, with its head, its name and its Remove hidden.
- A single gate or outcome takes its stage's name when the operator types the stage name, when the item is added, and when it is left alone. Loading the page renames nothing, and the server keeps whatever name it is sent (cold read).
- The samples' and the fellowship fixture's single items were renamed to match their stages, for example the RA model's g3 *Interviews* and the draft's gate *Selection*.
- *+Stage* adds a blank stage. Changing a filled stage's kind asks first, and warns when a gate is set up in Review Robin.
- An outcome's date stays on its item (*Due*), not on the stage row as mock-up v3 shows. Superseded in 7b (author, 2026-11-30): it is the stage row's *On*, the stage's end field, with the hidden Due following it.

The `diff-reviewer` read of rungs 7a and 7b (`608ccdb..2102c2a`), 2026-11-30, found ten things:
- Fixed:
  - a gate whose Review Robin session has opened could be renamed or discarded through its stage. Its stage's Kind is now fixed, and its name is never synced;
  - names were rewritten silently on load and on save. They now follow only typing;
  - clearing a stage name left a stale item name;
  - dead Remove buttons;
  - a tab click lost keyboard focus (7b).
- For the author's browser check:
  - pointer dragging of a group's gates, which is keyboard-only now that hidden gates have no box;
  - whether the Kind dropdown fires on arrow keys in some browsers;
  - Split naming the first gate after its stage;
  - the tabs' partial ARIA;
  - *Choose…* not being guarded on the only Form stage.

Rung 7d (2026-11-30): the old *Gate* sub-card is gone. Its name moves above the sub-cards (shown only in a group) and its type, description and *Confidential* move into *Method*. The entry rule gets its own sub-card. The lock is split into several fieldsets so *Create Review Robin session* can sit in *Method* while staying outside the lock, as before (23J).

Rung 7e (2026-11-30): `gate.shown` (`ad2z2_gate_shown.py`, defaulting to true). On save, a group's stage is shown while one of its gates is, and a gate alone takes its stage's value (`process_save`). The candidates' timeline lists only the shown gates. Codex: existing gates are backfilled from their stage, and on Split, or when a gate is left alone, its stage takes that gate's value. Codex's later rounds: a lone gate joined by another takes its stage's value, and a published stage's gates keep theirs.

Rung 7f (2026-11-30): ruling 84 amended. *Create dossiers* is refused only after the Form, so a blank first stage ahead of an existing Form may take it (author's browser check). A Form for invitees asks first.

Rung 7g (2026-11-30): the Outcome's *Values*, *Combined results* (hidden under two weighed results), *Rule* and *When released*, and the Form's *Emails*, are `details.gsec` sub-cards. Each shut one says what it holds (`itemLine`), and a new outcome opens its *Values* as a new gate opens *Method*.

Rung 7h (2026-11-30, author): Save refuses a first stage holding a gate or an outcome (`stages.FIRST_HOLDS_COLUMNS`, in `stages.problems`). The page greys *Gate* and *Outcome* on the first stage and refuses a move that would put one first. A blank first stage still saves; publishing refuses it (`timeline_checks`).

Rung 7i (2026-11-30, mock-up v7): a collapsed stage loses the grey pill that said what it held. A group's kind tag says how many (*2 gates*), on the card and the Outline. *+Stage* is a short button, centered in the gap between cards. The author kept *Values* as rows: a value is keyed, which one comma-separated box could not keep.

Rung 7b (2026-11-30):
- The script draws a group's tab bar (`drawTabs`) from its gates on every redraw, with *+Gate alongside* as the last tab. The gate shown is the one open: `openOne` closes the rest, and a group with none open shows its first.
- The shown gate keeps its head, with its state chips and the grip that reorders it by keyboard, but without its toggle.

## PR ladder

1. **This plan and mock-up v1** (prose and an image).
2. **The model.**
   - `stage.kind` in place of `holds_form` and `holds_candidates`.
   - `form_opens_at`, `form_closes_at` and `outcome.due_at` dropped, in one Alembic revision that round-trips on Postgres.
   - `stages.Stage` and `process_store` follow, and `stages.problems` and `timeline_checks` check the new shape.
   - The samples' mixed stages are split.
   - Process's save payload takes a stage's kind. The local seed posts the new payload, so it keeps building.
   - The Process page draws the new model in its current layout, with no new controls.
3. **The Process page, scaffold:**
   - the cards, kind tags, essentials line and *+Stage* menu;
   - a group's one-open-at-a-time layout;
   - *+Gate alongside*, which is inert until rung 4;
   - the Outline.
4. **The Process page, wired:**
   - *+Stage* by kind, with the new start filled from the previous end;
   - *+Gate alongside* and *Split into separate stages*;
   - saving, and the guards the Semantics name.
5. **The timelines:** an Outcome drawn as a milestone on Home and on the applicant's page. AD4H's *Current stage* reads a milestone as *On <day>*. This is the *last build rung*: `diff-reviewer` reads rungs 2–5 together.
6. **The local seed's scenarios** rebuilt in the new shape: an open Form, then a gate and an outcome as their own stages.
7. **Author iteration** after the browser check, if any.
   - *Rung 7 as the author shaped it (2026-11-30, mock-ups v2 and v3, `applydesk/docs/process_stages/v3_process.png`):*
     - **7a, flat stages.** A *Kind* dropdown on each stage replaces the item buttons (*+Form*, *+Gate*, *+Outcome*, *+Create dossiers*). Kinds the rules refuse are greyed with the reason, and changing a filled stage's kind asks first. A single-item stage has no card inside it: the item's settings are sections of the stage card, and the item is named by its stage, with no name field of its own. *+Stage* adds a blank stage. The Outline is a line per stage.
     - *At the author's second browser check (2026-11-30, mock-ups v5 and v6):*
       - **7c, thirds.** Every box sits on thirds of the card: Kind takes a third, Stage name two; the dates, *Shown to candidates* and the shorter boxes a third each. "Before it can be published" and *Publish stage* go to the card's foot, ahead of the other buttons. *Shown to applicants* becomes *Shown to candidates* on every card. A group's gates have no order.
       - **7d, gate sub-cards.** A gate's settings are five sub-cards: *Entry rule*, *Evaluators*, *Response fields*, *Method* and *Results*. *Method* holds the session type, *Description*, *Confidential* and *Create Review Robin session*. In a group, each tab holds its gate's name, own dates and own *Shown to candidates*.
       - **7e, shown per gate.** A `gate.shown` column holds each gate's *Shown to candidates*. A group's stage is shown on the timeline so long as one of its gates is.
       - **7f, Create dossiers before the Form** (author's browser check, 2026-11-30). Ruling 84 amended: refused only after the Form.
       - **7g, sub-cards for the Outcome and the Form** (author, 2026-11-30). The Outcome card follows the Gate card: *Values*, *Combined results*, *Rule* and *When released* become sub-cards, and so do the Form's *Emails*.
       - **7h, the first stage holds no gate or outcome, refused at Save** (author, 2026-11-30). A blank first stage is left to publishing.
       - **7i, collapsed cards tidied** (author, mock-up v7): no grey pill; *N gates* as a group's tag; a short *+Stage*, centered.
     - **7b, gates as tabs.** A stage of several gates shows one tab per gate, named by the gate, with *+Gate alongside* as the last tab. A gate's name and own window are editable only in such a group. A gate left alone takes its stage's name again.
8. **Close.**

## Definition of done

- A stage holds one item, or one or more gates. `stages.problems` refuses anything else (tests).
- The Form's window, a gate's window and an Outcome's date are each entered once on Process (tests, and the browser check).
- A new stage's start is filled from the previous stage's end (a browser test).
- Home and the applicant's timeline draw an Outcome as a milestone (tests).
- `alembic upgrade head` and `downgrade base` pass on Postgres (`ci-postgres`).
- The local seed builds its scenarios (`test_local_seed.py`).
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD2Z` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- Answered (author, 2026-11-30): a group of gates is drawn as tabs (mock-up v3, option B), not cards.
- Answered (author, 2026-11-30): *Description*, *Confidential* and *Create Review Robin session* belong under *Method*. A stage is shown while one of its gates is. "Candidates" names the checkbox on every card.

- Answered (author, 2026-11-29): Create dossiers is undated, hidden from participants, and first when it exists.
- **Gate kind in the Outline when a stage holds several:** the stage's name over its gates (mock-up v1), settled unless the author's browser check says otherwise.

## Out of scope

- Anything but gates running together: a Form beside a gate, Create dossiers beside the Form (author, 2026-11-29: gates only for the MVP).
- The Process page at phone width (author, 2026-11-29: not the place for it).
- Release to audiences and what an outcome writes (AD2H, AD7).

## Doc impact

- `applydesk/spec/applications.md` — "The Process page" for stages of one kind: the cards, *+Stage*, *+Gate alongside*, a group's layout, a new stage's filled start; Create dossiers as the undated first stage; the timeline's milestone; Create dossiers off both timelines and in Home's operator part; the Form's window read from its stage.
- `applydesk/spec/architecture.md` — `stage.kind`; `gate.shown`; the dropped columns; `stages.problems` and `timeline_checks` on the new shape.
- `applydesk/guide/ad2_series.md` — the AD2Z row, then its archive pointer (at close).
- `applydesk/README.md` — rows for this plan while open and for `applydesk/docs/process_stages/`.
