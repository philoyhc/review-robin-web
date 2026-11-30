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

**Closed 2026-11-30.** Every rung merged, from the plan (#4309) to rung 7i (#4325). The author checked each in a browser.

**What the ladder became.**
- Rungs 1–6 as planned (#4309–#4315). Rung 2 was split in two: 2a, the shape (#4310), and 2b, the schema (#4311).
- Rung 7 grew from one author-iteration rung into nine (#4316–#4325). The author reshaped the Process page over three browser checks (mock-ups v2–v7, `applydesk/docs/process_stages/`). Intent is unchanged: one name and one set of dates per stage.
  - 7a (#4317): a Kind dropdown replaces the item buttons; a single item is flat and named by its stage.
  - 7b (#4318): a group's gates are tabs; an Outcome's date is the stage row's *On*.
  - 7c (#4319): boxes on thirds; *Publish stage* at the card's foot; *Shown to candidates*.
  - 7d (#4320): five gate sub-cards.
  - 7e (#4321): `gate.shown`.
  - 7f (#4322): Create dossiers ahead of an existing Form.
  - 7g (#4323): the Outcome's and the Form's sub-cards.
  - 7h (#4324): a first stage holding a gate or an outcome is refused at Save.
  - 7i (#4325): collapsed cards tidied.

**Decisions confirmed at build.**
- The schema (2b, `ad2z1_stage_kind.py`):
  - `stage.kind` replaces `holds_form` and `holds_candidates`.
  - `form_opens_at`, `form_closes_at` and `outcome.due_at` are dropped.
  - A mixed stage's rows carry only its first kind, accepted since no exercise was stored.
  - An Outcome is a milestone (`stages.on`): it is stored as the stage's `ends_at`, with no start.
- Create dossiers is undated and unshown, off both timelines, and leads Home's operator part (`home_ops.lead`). It may come first ahead of an existing Form: ruling 84 was amended so it is refused only after the Form, and a Form for invitees asks first.
- The first stage never holds a gate or an outcome (7h, `stages.FIRST_HOLDS_COLUMNS`). Rulings 15 and 25, and this plan's Semantics, are annotated. A blank first stage still saves, left to `timeline_checks` at publish.
- A single item stays in the page, drawn flat, so the rules, emails and save code read it unchanged. Its name follows the stage's only when the operator types; loading and saving rename nothing.
- `gate.shown` (`ad2z2_gate_shown.py`) is backfilled from each gate's stage. A group's stage is shown while one of its gates is, and a lone gate takes its stage's value. Split, a lone gate joined or left alone, and a published stage all carry it (Codex, four rounds).
- *Values* stay rows (author, 7i): a value is keyed, which one comma-separated box could not keep through a reorder.

**Scope that moved.**
- *+Stage* adds a blank stage rather than a kind menu (7a).
- The Outline is one line per stage (7a); a group lists its gates, and its tag reads *N gates* (7i).
- An outcome's evaluator email takes its sample evaluator from the gates the outcome reads (`stages.scope`).
- An outcome's emails are named for its own stage.

**Cold reads: four** (`diff-reviewer`).
- Rungs 2a–5: six findings, four fixed:
  - a draft Create dossiers owed *Dates*;
  - Split dropped a gate's window;
  - a Create dossiers card could not move first;
  - stale prose.
- Rungs 7a–7b: ten findings, five fixed:
  - an opened gate renamed or discarded through its stage;
  - silent renames on load and save;
  - a stale name;
  - dead buttons;
  - lost tab focus.
- 7f: one defect fixed (the invitees prompt on the Form's own stage).
- 7g: none.
- 7h: none blocking; drag was made to match the keys.
- Codex found further defects in rungs 4, 5, 7b and 7e; each was fixed in its PR.

**`spec-writer` at close:** `applydesk/spec/applications.md` and `applydesk/spec/architecture.md` written to what shipped. Three flags were adjudicated:
- The first-stage rule is split as the code has it: `stages.problems` refuses a gate or outcome first at Save, and `timeline_checks` requires the Form or Create dossiers at publish.
- *Create dossiers* is refused anywhere but first, which covers "never after the Form".
- The timeline's *Next:* item stays, since an Outcome's own stage can be the stage under way. A group's gates keep a saved `position`.

**Left to the author's eye, not tested:** dragging a group's gates by pointer (keyboard-only), the Kind dropdown on arrow keys, and the tabs' partial ARIA.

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

- Answered (author, 2026-11-29): Create dossiers is undated, hidden from participants, and first when it exists.
- Answered (author, 2026-11-30): a group of gates is drawn as tabs (mock-up v3, option B).
- Answered (author, 2026-11-30): *Description*, *Confidential* and *Create Review Robin session* sit under *Method*. A stage is shown while one of its gates is. The checkbox reads *Shown to candidates* on every card.
- Answered (author's browser check): in the Outline, a group's stage name sits over its gates.

## Out of scope

- Anything but gates running together: a Form beside a gate, Create dossiers beside the Form (author, 2026-11-29: gates only for the MVP).
- The Process page at phone width (author, 2026-11-29: not the place for it).
- Release to audiences and what an outcome writes (AD2H, AD7).

## Doc impact

- `applydesk/spec/applications.md` — "The Process page" for stages of one kind: the cards, *+Stage*, *+Gate alongside*, a group's layout, a new stage's filled start; Create dossiers as the undated first stage; the timeline's milestone; Create dossiers off both timelines and in Home's operator part; the Form's window read from its stage.
- `applydesk/spec/architecture.md` — `stage.kind`; `gate.shown`; the dropped columns; `stages.problems` and `timeline_checks` on the new shape.
- `applydesk/guide/ad2_series.md` — the AD2Z row, then its archive pointer (at close).
- `applydesk/README.md` — rows for this plan while open and for `applydesk/docs/process_stages/`.
