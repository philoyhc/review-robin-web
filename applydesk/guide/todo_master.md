# ApplyDesk — rulings and open work

Open work only, as RRW's `guide/todo_master.md`. What Apply Desk does is in
`applydesk/spec/`. The functional baseline it was built from is archived
(`applydesk/docs/archive/applydesk_functional_spec_v0.6b_agent_handoff.md`);
its open gates and the parts of it still wanted are below.

## Rulings (author, 2026-11-12)

These stand while Apply Desk's major building runs, and a plan cites
them by number. They fold into the spec they govern, or are recorded as
retired, at the first major juncture: the end of the UI prototyping
phase, AD1 to AD2, when pages start to persist (RRW
`rrw_sdd_in_practice.md` §6.1, ruled 2026-11-20). A segment close cites
the rulings it relied on but does not move them.

1. **No native assessment engine in the MVP.** Assessment runs in Review
   Robin: ApplyDesk pushes rosters to it and pulls results back, on the
   handoff that segments 23A and 23B proved (`spec/handoffs.md`). The
   spec's native assessor instruments, panels and assessor CSV import
   (§4.1, §7.6–§7.8) are not built for the MVP.
2. **Referees are native to ApplyDesk, but set aside** until the Blob
   storage questions are settled with IT (spec §5.3, G8).
3. **No uploads in MVP applications**: form answers only. Attachments
   come with Blob storage, alongside referees.
4. **ApplyDesk keeps the roster of recognized assessors and referees, and
   what each may view.** To Review Robin they are ordinary reviewers; it
   holds no ApplyDesk authorization.
5. **Reviewers read an application on ApplyDesk's dossier** (*the parts
   their panel may see: ruling 26*)
   (the profile page, renamed by rulings 13 and 25), linked as each reviewee's `ProfileLink` in the handoff.
   ApplyDesk decides each view itself, from the signed-in Cordware
   identity and its own roster. The page shows only the *Shown to
   reviewers* section.
6. **Blind review is possible**: in a blind exercise the dossier
   redacts the applicant's name and identifiers.
7. **Every exercise has a 10-character public ID**, in RRW's alphabet
   (`app/db/models/review_session.py`, `PUBLIC_ID_ALPHABET`).
8. **The URL map follows RRW's.** Operators work under
   `/applydesk/operator/exercises` and
   `/applydesk/operator/exercises/<id>/…`; participants under
   `/applydesk/me` and `/applydesk/me/exercises/<id>/…`.
9. **A reviewer opens only the dossiers of the applications they are
   asked to review** (AD5). ApplyDesk's roster holds that permission.
   **The exercise's operators open every dossier** (author, 2026-11-12).
   How the same pairs reach Review Robin's assignments, through reviewer,
   reviewee or relationship tags, is decided at AD6. *(Settled by 23F and
   ruling 27: a linked gate sends `relationships.csv`.)*
10. **A blind exercise sends Review Robin an alias key** in place of the
    application ID, minted per handoff and mapped back only by
    ApplyDesk (AD6), since RRW shows `RevieweeEmail` under each name.
11. **The operator's pages are Home, Setup, Form, Applications, Panels,
    Review and Reports** (author, 2026-11-12; *the tabs superseded by
    ruling 14*: Process, Gates, Evaluations and Extract data take them). Home shows the timeline and
    the current stage; Setup holds the timeline's setup; Form builds and
    previews the application form; Applications generates application
    files (ruling 13). **Panels holds the rosters ApplyDesk keeps (ruling 4)**:
    assessment panels, a reviewer pool applicants choose from on the form,
    and interviewers. Ruling 1's "panels" are the native assessment
    engine's, still out of the MVP; these are rosters. **Reports collates
    every evaluation response**, Review Robin's included, beside the data
    export. *(Reports became Extract data, ruling 14; AD1J built the
    bundle.)*

12. **A photo is a question type in the MVP** (author, 2026-11-12): the
    one upload ruling 3 allows, since it needs no Blob storage (the
    applicant frames it, the server keeps a re-encoded JPEG;
    `applydesk/docs/photo_field_design.md`). Its aspect ratio is set per
    question.

13. **Evaluation runs in rounds of gates and outcomes, driven from the
    Applications page** (author, 2026-11-12; *the page renamed Dossiers by
    ruling 25*; *rounds and the timeline's
    stages became one, the stage, in ruling 15*):
    - A **round** is sequential; a round holds one or more **gates**,
      which may run at the same time. A gate is who evaluates (a Panels
      roster), what they see (which sections), how (a Review Robin
      session, or results the operator enters), who enters, and a window
      of dates.
    - An **outcome** (shortlisted, finalist, awarded …) sits after a
      gate or at the end. It is a point on the Timeline, with its own
      date; each outcome has a *Released* switch, and what a release does
      (to applicants, to reviewers, by email) is set on Process.
    - Rounds, gates, outcomes and their dates are set up on **Setup**
      and the Timeline (*stages, on Process: rulings 14, 15*). **Dossiers** (*Applications* until ruling 25) is the control surface: who
      enters each gate (*—* for no status yet, *Entered*, *Not entered*;
      author, 2026-11-13) and each
      outcome's value, set by hand, by the column's rule, or uploaded as
      a CSV keyed by application ID. **Rules are set on Setup, not here**
      (author, 2026-11-13): Dossiers applies them, and the operator
      overrides any cell by hand. A gate's rule reads the application's
      status, whether it is the applicant's last submitted, and earlier
      outcomes, never another gate; an outcome's reads the gates in its
      scope (those since the previous outcome) and earlier outcomes. An
      outcome may be a function of its gates' results: a weighted
      average (e.g. 30% / 70%), a gate not entered dropping out and the
      rest re-weighted; conditions combine with AND. A rule or an upload
      is a proposal the operator reviews before saving.
    - ~~The word **stage** stays with the exercise's timeline (Setup,
      Application, Review …); evaluation steps are **rounds**.~~ One word,
      the **stage**, since ruling 15.
    - An applicant may send more than one application; the page shows
      all of them, or each applicant's last **submitted** one.
    - What a reviewer opens is the **dossier** (ruling 25), one per
      application, or per candidate where there is none (ruling 5's
      "profile page"); it keeps its own ID apart
      from the application ID, for ruling 10's blind exercises.
14. **An exercise's pages follow the operator's workflow, in Review
    Robin's chrome** (author, 2026-11-13; segment AD1D):
    - **Home**, then a **Setup** row: *Process* (stages, gates, outcomes,
      dates, every rule, what a release does), *Form*, *Gates* (one card
      per gate, its panel roster on it; *a panel picked from Panels: ruling 19*), *Emails* (every template to
      applicants, kept in one place; Process sets which steps send one,
      and when; *who it is to and how templates are named: ruling 16*); then
      an **Operations** row: *Dossiers* (*Applications* until ruling 25), *Evaluations* (each gate's
      progress and results), *Extract data*. Panels folds into Gates,
      Review becomes Evaluations, Reports becomes Extract data, Setup
      becomes Process. Ruling 13's "Setup and the Timeline" is Process.
      *Panels came back as its own tab after Gates: ruling 19; Gates
      folded into Process, Panels in its slot: ruling 20.*
    - **Each item goes live on its own**: the form (*Draft → Open →
      Closed*), each gate (*Not ready → Ready → Sent → Results in*), each
      outcome (*Pending → Decided → Released*), then the exercise is
      closed and archived. An item locks when it goes live; the rest
      stays editable, so a later gate can be set up just in time.
    - ~~**A Workflow card** on Home and every Operations page steps
      through them in timeline order, the next one carrying its action
      and what blocks it~~ (*removed, author 2026-11-15: derivative of the
      other pages, it can wait*); there is no Validate tab.
15. **The exercise's timeline is built of stages** (author, 2026-11-13;
    segment AD1D), one word for ruling 13's rounds and the timeline's
    stages:
    - A **stage** has dates and a name the operator gives it, *Stage N*
      until then. Stages run one after another.
    - A stage holds **the form** (the application form: *Form* names
      what a stage holds, so *application* means only the record an
      applicant submits; author, 2026-11-13), or **one or more gates**,
      and may hold an **outcome**: never the form and a gate together.
      Any stage may also hold a **Dossiers** item (ruling 25).
      Only one stage holds the form, anywhere in the timeline (a
      gate stage may come first, its outcome deciding who may apply
      *(superseded: the first stage holds the Form or Create dossiers,
      rulings 83 and 84; refused at Save from AD2Z rung 7h)*); an
      exercise may have none, its candidates collected upstream and
      loaded as dossiers (ruling 25). A stage may hold only an
      outcome: an offline gate, as the model exercise's *Decision*,
      where the reviews and interviews are collated for discussion
      before the final decision.
    - **An outcome is optional** (author, 2026-11-13): it officially
      notes a result that updates the timeline, and may tell reviewers,
      applicants and others. It sits naturally in the stage whose gates
      it is based on, though it need not: the sample could equally run
      Application, Review, Shortlist for interview, Interview, Finalists,
      Decision, each outcome a stage of its own.
    - **Next extension, not the MVP: one application in parts**
      (author, 2026-11-13). An exercise has one application per applicant,
      which may come in parts across stages: the stage holding the
      application creates it, and later form stages add a part (a full
      proposal after an expression of interest, a finalist's budget or
      referees, an award's acceptance). A later form stage admits by an
      earlier outcome, as a gate does, and opens its form only to those;
      its Dossiers column runs *Not invited → Invited → Draft →
      Submitted*; Form picks between the forms; the dossier
      joins the parts. Until then, ruling 15's one application stage
      stands; each form-holding stage names its form and an application
      keeps a status per part, so the extension adds without reworking.
    - The sample's stages are *Call for applications*, *Review*,
      *Interview* and *Decision*. *(The model exercise now has three:
      Applications, Review, Interviews; ruling 30.)* The exercise's current stage is worked out from the
      timeline (the one holding its next step), not stored. Setup (a
      draft) and Close are the exercise's state, not stages.
    - **Process is a stack of stage cards**, as Form is of question
      cards: a new exercise starts with one stage card offering the
      form and an outcome (an outcome is optional: the sample's
      Call for applications has none); stages are added, moved and deleted,
      but the last one cannot be deleted.
16. **Process says who is emailed; Emails lists every template owed**
    (author, 2026-11-13; segment AD1E):
    - On **Process** an item ticks whom it emails and never picks a
      template: the form, its applicants' receipt and reminder; an
      outcome's release, *Applicants* and *Panel evaluators*, each with
      *Update timeline* (the timeline they see on signing in to their
      participant page) and *Send email*.
    - **Emails** lists one template for each item and audience ticked,
      named for its stage: *Review: Outcome · Applicants*, *Review:
      Outcome · Panel evaluators*, *Call for applications: Receipt ·
      Applicants*. Each is *Written* or *Owed*; an outcome with one owed
      is not ready to release.
    - So Process is set up in full without visiting Emails first; the
      templates are written after, against the list it makes.
17. **The name is *Apply Desk*** (author, 2026-11-13), two words, as
    *Review Robin* and *Support Logs* are. It is what every page, title
    and spec says. The URL, the package and every identifier stay
    `applydesk`. New prose writes *Apply Desk*; older plans and docs keep
    *ApplyDesk* until edited, as the US-spelling rule handles a word.
18. **Apply Desk's lobbies are Review Robin's** (author, 2026-11-13): the
    switcher offers the *Operator Lobby* (`/operator/exercises`, operators
    only) and the *User Lobby* (`/me`), each page titled so; `/` and
    `/operator` land by role. An operator is the super-admin or someone
    on the operator list (segment AD2A, ruling 75).
19. **Panels is its own Setup tab, after Gates** (author, 2026-11-13;
    segment AD1F), superseding ruling 14's fold of Panels into Gates:
    - The Setup row is *Process · Form · Gates · Panels · Emails*
      (*Process · Form · Panels · Emails* since ruling 20). A
      **panel** is a named roster of people kept by Apply Desk (ruling 4):
      an assessment panel, the reviewer pool, the interviewers.
    - **Form and Gates pick a panel** where they need one (a *Select
      people* question's *Chosen from*, a gate's evaluators), and may make
      one there: *+ New panel*, a name and pasted emails, with *Edit on
      Panels →*. So Setup still runs forward without going back.
    - **Panels** holds the rosters in tables, Review Robin's roster page
      style (a table per panel, or everyone in one with a column per
      panel: open, AD1F), for the adjustments made after: rows added,
      edited and removed, a CSV in and out, a *Used by* line, *Copy
      panel*; a panel is retired only when nothing uses it. A gate already
      sent keeps the roster it was sent with.

20. **Gates folds into Process; Panels takes its slot** (author,
    2026-11-13; segment AD1F), amending rulings 14 and 19:
    - The Setup row is *Process · Form · Panels · Emails*. Process's
      items (the form, a gate, an outcome) collapse inside their stage
      card, and a gate item picks its panel there (*Evaluators*, with
      *+ New panel*).
    - **Panels is one table**: a row per person, a column per panel
      ticking who sits on it, and a control card floating on the right.
      *(Superseded by rulings 22 and 23: Manage panels above the table.)*
21. **A gate yields up to three results, each derived** (author,
    2026-11-14; segment AD1F; *amended by ruling 28: response fields and
    results are separate lists, and no gate runs as* Results entered here):
    - A gate item on Process holds its name, *Runs as*, entry rule,
      evaluators, and up to three **results**. A result has a name, the
      **response field** each evaluator fills in (String, Integer,
      Decimal or List, with Review Robin's bounds: Min, Max, Step,
      options), and a **derivation** that turns the responses into the
      gate's result for an application.
    - **The derivation sets the result's type**; there is no second
      definition. Numeric fields: mean or median (Decimal), min or max
      (the field's type), sum, count. List fields: share choosing a
      value (a percentage) or most common (the list) — never mapped to
      numbers: a numeric scale is a numeric field, explained in its
      help text. String fields: all, joined, for reading. Count is any
      field's (author, 2026-11-14). A result
      *Entered here* takes the field's type as it is. A result needs a
      minimum number of responses, else it has none yet.
    - **The fields are Review Robin's setup**: the gate lists what its
      session's instrument must ask; the handshake itself is AD6's.
    - Result 1 is the gate's headline (Dossiers' chip). Outcome rules
      and weights read a gate's named result; only numbers are weighed
      or compared, a list is matched, a string is read only (a count of
      either is a number).
22. **People are entered as Residential's and Review Robin's are**
    (author, 2026-11-14; segment AD1F), across Apply Desk:
    - **A box that takes several people** works and looks as the boxes on
      Residential's `/residentialops/rosters/assignments` do: names or
      emails typed, separated by commas, each found in the directory
      (Graph; the sample institution until AD4) a pill with ×; what is not
      found stays in the box, said why.
    - **A table of people with more about each** (a panel's roster) is
      Review Robin's roster table: a row is edited by selecting it, its
      cells then edit boxes; several rows may be selected at once; an
      unselected row is inert, its ticks too, so nothing is changed by
      accident. A verified email is a pill; a name is typed.
23. **How an edit is kept depends on the surface's shape** (author,
    2026-11-14; segment AD1F), so nothing waits out of sight:
    - **A roster table** (Panels): a row is ticked to edit, its ✓ keeps
      it (Enter too), and unticking without ✓ puts it back; no page Save.
    - **A control surface** (Dossiers), worked down its columns
      rather than along a row: the whole table is locked, and *Unlock*
      opens every cell, *Set ticked rows*, the rules, the CSV and the
      releases; *Lock* keeps what changed and *Undo changes* puts the
      table back as it was unlocked, a count of the changes showing
      meanwhile and a warning on leaving with any pending. Ticks only
      choose rows.
    - **A builder of cards that depend on each other** (Form, Process):
      one Save, in the Outline card that stays in view, with an *Unsaved
      changes* marker and a warning on leaving with changes pending.
    - **Cards that stand alone** (Emails): a Save on each card.
    - **A card of actions** (Manage panels, as Review Robin's Unlock
      panel): its buttons act at once, but what changes the panels' list
      (a name typed, a panel added or retired) waits for the card's own *Save*
      (Enter too), *Cancel* takes it back, neither closing the card, and
      *Close* asks first while any waits (author, 2026-11-14, replacing
      a ✓ by each box; *Add panel* an outline button, Save the card's
      one primary).
24. **A gate run in Review Robin is sent from Apply Desk** (author,
    2026-11-15): the session is Review Robin's, created through Apply
    Desk's handoff (`spec/handoffs.md`), and Apply Desk keeps the link.
    The sequence, set-up done (Process, Panels, Form):
    - **Publish** the exercise, refused while Process's Outline names a
      problem (a Review Robin gate with no panel, an empty panel, no
      result). **Open** the form, applicants apply, **close** it; an
      exercise with no form loads its candidates as dossiers instead.
    - **Dossiers** are made as the stage's Dossiers item says (ruling
      25; *the Dossiers item struck by ruling 26*): from the form at submit or when it closes, the operator's
      choice, or from an upload or an earlier outcome's list.
    - **Who enters the gate** is decided on Dossiers (the entry
      rule as a proposal, cells by hand or CSV, *Lock* keeping it),
      every row *Entered* or *Not entered*.
    - **The gate is Ready** once the exercise is published, its entry is
      decided with at least one entered, every row entered has a dossier
      (ruling 25), its panel has members and it has a result. It may be sent **before its stage's dates**, which
      guide.
    - **Send to Review Robin** shows the bundle first: the session's
      name and code; reviewers, the panel; reviewees, the entered
      rows (the application ID, or the dossier's own where there is no
      application, or ruling 10's alias, as `RevieweeEmail`; the dossier as `ProfileLink`); and *For
      Review Robin*, each result's field **with the field key Apply Desk
      prescribes**. Sent, Apply Desk keeps the transfer, the session and
      who was sent; the tab lands on the draft's Session Home.
    - **In Review Robin** the operator builds the instrument to that
      list (until Apply Desk sends it, ruling 26), the field keys as given, then sets assignments and the
      schedule, validates, invites and activates.
    - **Changes after Send**: while the session has not opened, made in
      Apply Desk and sent again to the same draft (a contract Review
      Robin's handoff does not offer yet); once it has opened, made in
      Review Robin.
    - **Results** come back on Evaluations by *Pull results*, matched on
      the prescribed field keys (a missing key asks for a mapping),
      each result derived as its gate says, filling the gate's column on
      Dossiers.
    - **Who reviews which dossier** is ruling 27's: Apply Desk makes the
      pairs and sends them as `relationships.csv`.

25. **What a panel opens is the dossier, made by a Dossiers item**
    (author, 2026-11-15), since an exercise need not start with an
    application: a nomination gate may come first *(superseded: the
    first stage holds the Form or Create dossiers, ruling 83; AD2Z rung
    7h)*, its outcome the invitees, or candidates from an upstream process may go straight
    through gates with no form at all.
    - **The dossier** is the record a panel opens about one candidate
      or proposal (rulings 5, 6, 9 and 13's *application file*, renamed),
      with its own ID; an **application** is only what an applicant
      submits through Form, one source of a dossier.
    - *Superseded by ruling 26: the form and gates write dossiers
      themselves; the one Dossiers item left is Create dossiers.* ~~**A
      Dossiers item** is a new kind of item a stage holds, beside
      the form, gates and an outcome, one at most per stage. It says
      where its dossiers come from (the form's submissions, at submit
      or when it closes; an upload of candidates; an earlier outcome's
      list) and what they show (the *Shown to reviewers* answers,
      uploaded fields, earlier gate results and outcomes as ticked).~~
    - **A dossier reads its sources as they change**, but sending a gate
      **freezes the version its panel sees**: a later form part or gate
      result adds to it without changing what an earlier panel read.
    - A gate is not Ready until every row entered at it has a dossier.
    - **The Applications page becomes Dossiers** (author, 2026-11-15),
      at `/operator/exercises/<id>/dossiers`: a row per dossier, an
      application's where it has one.
    - **Open:** Create dossiers' states, for when a Workflow card
      returns (ruling 14).
26. **A dossier is written in parts, by the form, gates and outcomes**
    (author, 2026-11-15), amending ruling 25:
    - **A dossier** is the complete, readable file on one candidate's
      one entry: a candidate with two applications has two dossiers.
    - ~~**It is made of parts**, each with an **audience**, any of:
      *Operators*; *Candidate*; a panel's *all members*; a panel's
      *assigned evaluators only*. And each with **when it becomes
      visible**: the stage from which its audience sees it. A part
      that opens to different audiences at different times is two
      parts.~~ *Who sees what, and when, is set where people read:
      ruling 79.*
    - **The form writes parts**: each section names its part (replacing
      *Shown to reviewers* / *Not shown*), written at submit or at the
      form's close (ruling 24's choice).
    - **A gate writes its raw results**: each evaluator's responses, as
      the parts it names, when it concludes. A Review Robin session run
      through Apply Desk releases nothing after its window; who sees
      results is the parts' audiences, on Apply Desk.
    - **An outcome writes the derived**: its value and combined result,
      as the parts it names.
    - **Create dossiers** is the one Dossiers item: an upload of
      candidates from upstream (an ID column and fields mapped to parts),
      in a stage before the first gate that needs them, where no form
      comes first. *Add dossiers* on the Dossiers page takes late or
      paper entries by the same upload, outside the timeline.
      *Both absorbed by the Candidates item: rulings 77, 81.*
    - **Apply Desk sends Review Robin the session's settings** with its
      rosters: the instrument (a field per result, its key prescribed),
      visibility releasing nothing after the window, and the schedule
      from the window of the stage holding the gate (a gate has no dates of
      its own: author, 2026-11-15; *amended by ruling 66*) as its start and end. Review Robin's
      handoff takes them since its segment 23D; its 23E (planned) marks
      the session as Apply Desk's, turning off Review Robin's release.
27. **A gate's evaluators come from ranked sources; Apply Desk makes the
    pairs** (author, 2026-11-15). Process sets the rules on the gate;
    the **Evaluations** page shows each gate's evaluator-by-candidate
    assignments and carries their operations.
    - **Sources**, ranked in order on the gate, each with a **min** and a
      **max** per dossier: **nominated evaluators** (named by the candidate
      in a *Select people* question on Form; referees, ruling 2, are not
      yet) and **panels**, one or more, each giving members to a
      dossier. A last row, **Total**, sets the overall min and max per
      dossier, within what the sources allow: its min no lower than the
      sources' mins together, its max no higher than their maxes.
    - **Counts are of distinct evaluators**: someone in two sources counts
      once, for the higher-ranked.
    - **Filling a dossier**: sources are taken in rank order, each giving
      as many as it has, up to its max; lower-ranked sources then supply
      what is still needed to reach the Total's min, never fewer than
      their own min; nothing passes the Total's max. With *nominated: 0-2*,
      *Panel A: 1-3* and *Total: 3-3*, a candidate who nominated no one
      gets three from Panel A, and one who nominated two gets one. A
      dossier that cannot be filled is not ready for the gate.
    - **Automatic assignment** gives every dossier its counts, spreads the
      work evenly across each panel's members, and never pairs a known
      conflict (a nominated evaluator who is also on the panel counts
      once; the candidate themselves never).
    - **Three modes**, set on the gate: **automatic**; **Apply Desk
      suggests, the operator approves** (on Evaluations); **the operator
      assigns** (on Evaluations). A gate is Ready only when every entered
      dossier is assigned, or approved.
    - **The pairs go to Review Robin** as `relationships.csv`, the
      instrument keeping only those pairs; they are a gate's *assigned
      evaluators* audience (ruling 26) and decide who opens which dossier
      (ruling 9). After Send, ruling 24: edited in Apply Desk until the
      session opens, then in Review Robin.

28. **A gate is one Review Robin run, and its card follows what that run
    needs** (author, 2026-11-17), amending rulings 21 and 24:
    - A gate puts those it enters through **one** evaluation run, yielding
      up to three results. More runs are more gates.
    - **Every gate runs in Review Robin** for now. The card's **Type** is a
      menu fixed at *Review Robin session*, kept for other kinds later.
      *Runs as* and *Results entered here* go: nothing in Apply Desk keys
      in a gate's results. An operator's decision needs no gate: it is an
      outcome *Decided by hand*, keyed on Dossiers.
    - **The card**, in order: a collapsible **Gate** card (Name and Type,
      Description, **Confidential**, Entry rule); a collapsible
      **Evaluators** card (sources, Total, members, Assignment); then
      **Response fields**, what each evaluator answers (type, bounds or
      options, required, help); then **Results**, up to three. Both cards
      start collapsed, each saying what it holds.
    - **A result names the response field it collates** and its
      derivation, which still sets its type (ruling 21); fields and
      results are no longer one row.
    - **Start and End are the stage's**, not the gate's. *Amended by
      ruling 66: a gate may carry its own, defaulting to the stage's.*
29. **A sent gate can be changed and re-sent until its session opens**
    (author, 2026-11-17), settling the open question below: its card
    stays editable while sent and unopened, each change re-sent; once the
    session opens it is fixed in Apply Desk (a linked session stays
    locked: changes then come by revert-and-re-send or Unlink, in Review
    Robin). **The model exercise is mid-stage**: its Review stage's gates
    are sent and their results in; its Interview stage is under way, its
    gate entered but not yet sent, its pairs being worked on Evaluations
    (AD1G rung 6), so no interview results or finalists yet.
30. **The model exercise is the author's residential assistants'
    recruitment** (author, 2026-11-17; segment AD1H), mid Stage 3, its
    staff interview gate entered and its pairs being approved. It needs,
    and so gets: rules with **ordered branches**, a condition on a **form
    answer**, and **the best N** by a result, the app proposing and the
    operator approving; a mean **ignoring 0** (a *Don't know* score); and
    **a page per gate** under Evaluations, its assignments paged 200 at a
    time, since one gate pairs 30 reviewers with 100 applicants. Its
    sample drops nominations; Gate 3's pairs are *Suggested, then
    approved*; *not Major concerns* means no one chose it.

31. **The rule engine stays in the MVP** (author, 2026-11-18, on the
    assessment's AD-61 to AD-63): branching rules, *the best N* and
    Automatic's even spread are confirmed, overriding the functional
    spec's "no decision engine" (§15.3) and "no balancing" (§7.7). How
    it is evaluated, and where (a server-side evaluator at AD2), needs
    thinking through before AD2.
32. **The dossier is its own table at AD2** (author, 2026-11-18; AD-44):
    pairs, cells, results, parts and the alias key hang off it, not the
    application. Proposed: minted at submit, so a draft has none. *When it
    is minted, with or without an application: ruling 81.*
33. **What a reader sees is set per dossier part** (author, 2026-11-18;
    AD-64): ~~the parts of ruling 26, each with its audiences, are the one
    vocabulary;~~ per-card *shown* and section *Shown / Not shown* go, and
    the terms are standardized to *part*. *Who sees a part is set by
    ruling 79's views, not on the part.*
34. **Approval is per dossier** (author, 2026-11-18; AD-47): under
    *Suggested, then approved*, the operator approves a dossier's
    evaluators together, not pair by pair.
35. **Each stage has its own status: Draft, Published, Completed**
    (author, 2026-11-18): what locks, locks when its stage is published
    (blind review among it, AD-05). A published stage may be reverted to
    draft, audited.
36. **A Review Robin gate comes in two types** (author, 2026-11-18):
    *Review Robin*, the default, its instrument locked as today; and
    *Review Robin Session (custom)*, whose instrument starts with the gate's
    response fields, which Review Robin may not delete, but may reorder,
    require or not, add fields to and branch between (e.g. a
    *Familiarity* rating, Score and Comments shown only above a
    threshold). Built and closed 2026-11-25:
    `guide/archive/segment_23G_linked_custom_instrument.md`.
37. **A gate's handle is a stable key** (author, 2026-11-18; AD-48): its
    URL and Extract file names use a per-exercise key that never moves;
    the number is for display only. Built at AD2, when gates are stored.
38. **An outcome's *Decided* is derived; release is per audience**
    (author, 2026-11-18; AD-34, AD-21): *Decided* shows when every reached
    cell has a value, and is not stored; release is recorded for each
    audience (applicants, reviewers) with its own time.
39. **Every panel is generic** (author, 2026-11-18; AD-50): what a panel
    does comes from where it is used; the sample's *pool* and
    *interviewers* keys lose any special meaning at AD2.
40. ***Results expected* is free text** (author, 2026-11-18; AD-56): typed
    on Details, shown to applicants as an estimate, never computed.
41. **A Closed exercise stays on `/me`, read-only** (author, 2026-11-18;
    AD-37, AD-28): the operator closes it after the last release, and
    applicants keep seeing it with their released results; Archived drops
    it from `/me`.
42. **A confidential gate hides names on its page and files** (author,
    2026-11-18; AD-65, completing ruling 35's open part): its page and
    files show Dossier IDs, as blind review does exercise-wide; its
    evaluators' dossier is unchanged.
43. **The confidential identity is the Dossier ID** (author, 2026-11-18;
    AD-67): Review Robin receives the Dossier ID in place of the
    application ID; Extract's *Alias key* maps it back. No per-handoff
    alias.
44. **One term: *evaluator*; the root stays *Operator Lobby*** (author,
    2026-11-18; AD-89, AD-90, AD-102): operators and applicants alike
    read *evaluator*.
45. **Withdrawal ends when a gate holding the dossier is sent** (author,
    2026-11-18; AD-30, AD-08): until then an applicant may withdraw
    (Outline-amber, with a confirm). The operator's *Return to draft* is
    a per-row action on Dossiers, and in bulk through the ticks;
    *Generate dossiers* goes.
46. ***Shown to applicants* is modelled per stage** (author, 2026-11-18;
    AD-09): a stage left unticked is hidden from the applicant's
    timeline.
47. **Pills pick many, a segmented control picks one** (author,
    2026-11-18; AD-68, AD-69): multi-select chips use the `.pn-show`
    pill, one-of choices the `.seg` control; no other variant.
48. **A gate reverts to draft until it completes** (author, 2026-11-18):
    as a Review Robin session, a gate may go back to draft while it is
    not closed or completed (*Results in*): not advisable, but kept for
    the extreme case. What is locked is an evaluator fill that is not
    idempotent: once made, it is never regenerated, only edited by hand.
    *Amended by ruling 82: a change recomputes the untouched dossiers it
    reaches, until the session opens.*
49. **Withdrawal and Return to draft follow the gate** (author,
    2026-11-18, amending ruling 45): an applicant may withdraw, and the
    operator return an application to draft, until a gate holding its
    dossier completes, not merely once it is sent.
50. **Checkboxes stay for now; a UI consistency sweep comes later**
    (author, 2026-11-18): the assessment's consistency rows (AD-69's
    checkboxes, AD-70 to AD-86, AD-91 to AD-98) wait for that sweep.
51. **A gate page's pairs can be ticked** (author, 2026-11-19): ticked
    rows narrow *Approve* and *Discard* to themselves, their labels
    saying so (*Approve ticked (n)*, *Discard ticked (n)*); a row's own
    buttons sit at its end, flush right.
52. **Dossiers' columns sort** (author, 2026-11-19): under the stages,
    an information row (kind, counts, rule, lock, *Released*) and then
    the column headers on one line, each with a sort handle. Dossier by
    ID, Applicant by name, Status in its order then date, a gate by its
    chip then its headline result (highest first), an outcome by its
    values in Process's order then date; ties keep the page's order;
    the sort is kept in the tab.
53. **One body per template; paragraphs with a small gap** (author,
    2026-11-19, on AD1L's open question): a template has one subject
    and one body, `[Outcome]` naming the value, never a body per value.
    The body holds paragraphs, separated by a blank line, each shown
    with a small gap (Preview now, the sent email at AD7); a single line
    break stays a line break.
54. **Merge tags are Review Robin's** (author, 2026-11-19): `$tag` or
    `${tag}`, `$$` a literal `$`, an unknown tag left as typed, and a
    default body dropping a line whose tag comes out empty
    (`spec/email_template_editor.md` §6). Apply Desk keeps its refusal of
    another kind's tag (an evaluator's email must never name an
    applicant) and a description beside each tag in *Insert field*.
55. **Layer B is simulated in the tab** (author, 2026-11-19): Send,
    Re-send, Status, Results, link state, Invite and Remind work on sample
    data and are kept in the tab; the bundle is built for real; nothing
    reaches Review Robin until AD2 stores a transfer record and AD6 makes
    the calls (segment AD1M). **Amended** (author, 2026-12-03, segment
    AD2T): Set up, Send, Re-send, the pulls and *Mark concluded* are
    saved on the server, with Review Robin simulated there behind
    `applydesk/review_robin.py` until AD6; Invite and Remind stay in the
    tab until AD7 sends them.
56. **A gate's session name and code are derived and editable**
    (author, 2026-11-19): *exercise name — gate label* and *public
    ID*`-g`*n*, editable until its session opens; a taken code is
    refused as Review Robin's `session_code_conflict`.
57. **A gate concludes when the operator pulls its final results**
    (author, 2026-11-19): after Review Robin's session closes, *Pull
    final results* writes the results and marks the gate *Results in*;
    an earlier pull reads progress only.
58. **A detached gate is concluded by hand** (author, 2026-11-19): a gate
    unlinked in Review Robin (*Detached*) never reaches *Results in* by a
    pull, so the operator marks it concluded on Apply Desk; its results
    are what was last pulled, or entered on Dossiers. Until then it holds
    its stage and the exercise open, as `locks` and `timeline` have it.
    - **Amended** (author, 2026-12-14; AD6's browser check): a *Detached*
      gate may also set up a new Review Robin session, its code proposed
      `<id>-g<n>-2`, its pairs, entries, settings and pulled results kept,
      the unlinked session left alone. Re-linking is not wanted. Built in
      AD6D (closed 2026-12-16,
      `applydesk/guide/archive/segment_AD6D_detached_new_session.md`).
59. **A scratch exercise is held in memory, per browser** (author,
    2026-11-19): until AD2, *New exercise* makes a blank draft the
    operator sets up page by page, each page's *Save* keeping it in the
    server's memory for that browser (an opaque cookie), never on disk,
    lost on a restart or deploy; every page reads it, so the setup flow
    can be walked whole (segment AD1N).
60. **Evaluations is open once a gate is saved** (author, 2026-11-20):
    once AD2 stores exercises, the Evaluations page and a gate's page show
    a gate's evaluators and pairs as soon as the gate is saved on Process,
    not only once the exercise is published. Today they wait for a
    published exercise (`routes_operator._gate_or_404`); AD2/AD3 lift that.
61. **A gate reaches its Review Robin card from Process** (author,
    2026-11-20): the gate's *Gate* card on Process links to its Review
    Robin card on its Evaluations page (segment AD1O).
62. **A panel source may take the whole panel** (author, 2026-11-20): an
    *All* toggle after a panel source's Min and Max gives each dossier
    every member of the panel, the two boxes disabled while it is on, its
    count following the panel as members join or leave (segment AD1O).
    **Amended** (author, 2026-11-20): "adding or removing panel members
    won't make a difference — that gate will simply take all panel
    members as evaluators." Beside an *All* source, each other source
    gives as many as it has, up to its max (the author's choice of three,
    2026-11-20); the Total is then the sources' bounds, disabled, never
    retyped or flagged.
63. **Every toggle has one shape** (author, 2026-11-20, opening the UI
    review): a toggle follows the same rounded sides and height as the
    others, pills (`.pn-show`), segmented choices (`.seg`) and switches
    (`.tl-switch`, `.theme-toggle`) alike, at `--tog-h`; unless it is an
    on/off toggle among a row of buttons, as *All* among a source's
    controls, which keeps the Toggle button's shape (`.btn-toggle`).
64. **The UI review's rulings, checked against Review Robin** (author,
    2026-11-20): Apply Desk need not match Review Robin exactly, but both
    are recognizably one family. The register in
    `applydesk/guide/archive/segment_AD1P_ui_consistency.md` (rows U1–U25) holds
    each ruling; among them RRW's state palette and uppercase pills, a
    native checkbox for a lone setting in a form, Primary first and
    sparingly, RRW's table headers and sort badges, Upload / Download,
    RRW's ISO dates on operator pages, and an operator dossier page.
65. **Links between Process, a gate and its emails, and the gate page's
    layout** (author, 2026-11-20, from mockups): a gate card on Process
    opens its gate page (*Open Gate N →*) and the gate page links back
    (*Set on Process →*); each email ticked on Process links its template
    (*Template →*) and each template links back. The gate page's Review
    Robin card is laid out in two columns, its four files as 2 × 2 tiles
    and its progress, actions first, as a full-width panel
    (`applydesk/guide/archive/segment_AD1Q_gate_links.md`).
66. **A gate may carry its own dates** (author, 2026-11-20, settling the
    corpus sweep's finding S1), amending rulings 26 and 28: a gate's
    *From* and *To* are optional, and an empty pair takes its stage's
    window. What Review Robin receives as Start and End is the gate's
    window, else the stage's (`stages.window`). The spec and the code
    already did this; the ruling records it.
67. **The 2026-11-18 register's last UI rows** (author, 2026-11-21, opening
    AD1R): "String" stays the field type's name, as Review Robin's editor
    has it (AD-92, ruling 64); the switcher's *All applications* stays,
    the host chrome being one contract across three apps (AD-98); Form's
    per-card *Shown* control and its chip words wait for ruling 33's parts
    rather than being reworked first (AD-69, AD-93); Extract's setup card
    says how its `panels.csv` differs from the Panels export rather than
    the two being made one shape (AD-84).
68. **Who sees each dossier item** (author, 2026-11-21), refining
    rulings 26 and 33: a candidate's dossier holds every section of the
    submitted form (when there is one), every gate's results and every
    outcome. ~~Each of those items is shown only to the grants set on it:
    *Applicant* (*Candidate*, ruling 71); *Assigned evaluators*, from named panels or from all;
    *Evaluators*, from named panels or from all. Each grant opens from a
    stage, as ruling 26's parts did; an item opening to two audiences at
    different times carries two grants.~~ Operators see every item, whatever
    its grants. ~~Grants are set on the item itself: a form section's on
    Form, a gate's results and an outcome's on Process.~~ *Who sees an
    item, and when, is set by ruling 79's views.* Recorded now; built
    with the store (AD4 for the form, AD5 for dossiers), and Form's per-card
    *Shown* control (AD-69, AD-93) goes when it is.
69. **The data lives in three places** (author, 2026-11-21): the store,
    the database tables, is the one source of truth and holds everything
    collected (the form, evaluators' responses through Review Robin,
    operator entries) and derived (results, outcomes); the dossier holds
    what must be read on screen, each item shown as ruling 79's views say;
    extraction, for operators, follows the dossier by default and may
    carry more from the store. Now a spec,
    `applydesk/spec/data_and_visibility.md` (AD2R).
70. **The model's first answers** (author, 2026-11-21, on ruling 69's
    open questions): extraction has two primary modes, following dossiers
    (around the data collected) and following the process (around the
    exercise's stages, gates and outcomes), and either may carry what no
    dossier shows, the exercise's settings the clearest case; an operator
    entry is either a dossier item or store-only, and both kinds exist;
    *candidate* is the person or people a dossier is about, an *applicant*
    a candidate who submitted through a Form; a photo is subject to
    visibility grants like any other item.
71. **The model's second answers** (author, 2026-11-21), amending
    rulings 6 and 68: ruling 68's first grant is *Candidate*, not
    *Applicant*, for consistency with ruling 70; a photo follows its
    grants in a blind exercise too, as blind review's redaction covers
    name and identifiers and a photo or screenshot asked for need not
    identify anyone; whether a field goes into the dossier is set on the
    field itself (a form section, a gate's result, an outcome, an operator
    entry), and a field in the dossier ~~needs its visibility grants~~
    is meant to be seen by someone: at least one of ruling 79's views
    shows it.
72. **Scores by hand, and grants live in Apply Desk** (author,
    2026-11-21): an operator sets only outcomes by hand for now; a
    *manual gate*, whose result an operator enters, may come later. Review
    Robin gives no visibility grants at all: who sees what is Apply
    Desk's, through its dossiers (rulings 68–71, 79).
73. **An exercise's Owner and its operators** (author, 2026-11-21): the
    Owner is one of the exercise's operators; there may be others, who do
    everything else on it. Only the Owner adds and removes operators and
    hands ownership to another operator. The Owner cannot be removed,
    only replaced by a handover. Whoever makes an exercise is its Owner;
    the platform super-admin reaches every exercise. People are bound by
    tenant and object ID; one known only by email waits as a pending
    person, bound at first sign-in or straight away from a directory
    search.
74. **How AD2 stores** (author, 2026-11-21): AD2 is a series of segments
    (`applydesk/guide/ad2_series.md`), its database checkable on
    localhost as Review Robin's is. The sample exercises are seeds for
    localhost and tests, never production; a scratch exercise becomes a
    draft exercise in the database. A save names the revision it started
    from and is refused if a newer one exists. Audit uses Review Robin's
    envelope, copied. Nothing is hard-deleted; retention of applicants'
    data comes after AD7. Versions are stored from AD2; what a published
    exercise fixes is AD3's (G2).
75. **Adding people, and who may operate** (author, 2026-11-21): every
    place that adds a person searches by name or email, people already on
    record first, then the institution's directory through Graph, as
    Review Robin's pickers do (`cordware/graph.py`, `search_users`).
    Who may be an operator, and so an Owner, is an allowlist the
    platform super-admin keeps on Apply Desk's admin page, as Review
    Robin's *Users* page admits and revokes operators; an Owner adds
    operators only from it.
76. ***Open form* and *Close form* are Home's next step** (author,
    2026-11-22; AD2C): the action `workflow.steps` already words
    (*Open form…*, *Close form…*) becomes live there, not a button on
    Process.
77. **Candidates is a stage item** *(renamed Populate Dossiers, its role recast: ruling 83)* (author, 2026-11-22; AD2C, replacing
    an invitee list for AD-52): a list of people the operator keeps by
    hand, added through the people search (ruling 75) or a CSV upload.
    It can be a form's roster (who may apply to an *Invitation only*
    exercise) or feed gates directly (ruling 24's exercise with no form,
    its candidates loaded as dossiers).
    At most one per exercise; it may share a stage with the form or with
    gates, or stand alone (ruling 15 otherwise unchanged).
78. **The rule engine runs on the server only** (author, 2026-11-22;
    AD2C, answering ruling 31): rules are evaluated by one server-side
    service, the pages ask it for proposals and checks, and the pages'
    JS evaluator retires.
79. **Visibility is set where people read, not where data is written**
    (author, 2026-11-23), superseding the per-item grants of rulings 26,
    33, 68 and 71:
    - **Each gate × panel** sets what that panel's evaluators see of the
      dossier during the gate, its assigned evaluators and the whole
      panel apart (ruling 68's distinction). Its window is the gate's
      review window, nothing before or after: once its gate closes, an
      evaluator sees nothing of it unless an outcome opens it to them.
    - **Each outcome** sets what becomes visible to candidates and to
      evaluators of past gates, from its release to that audience
      (ruling 38) until the next outcome updates it, or the end of the
      exercise. The next outcome either **continues** what was shown,
      **adds** to it, or **resets** it to what it names alone.
    - **A candidate always sees their own submitted form**, before any
      outcome.
    - **A new item starts hidden from every view**, and the page flags
      an item in the dossier that no view shows: an item in the dossier
      is meant to be seen by someone (ruling 71).
    - **Each field keeps its own switch** (ruling 71): whether it goes
      into the dossier, and a ceiling the views cannot pass (*never to
      candidates*, *never to evaluators*).
    - **Operators see every item**, as before (ruling 68).
    - Built in AD2V (closed 2026-12-11,
      `applydesk/guide/archive/segment_AD2V_dossier_visibility.md`): one
      view per gate, not per gate × panel (author, 2026-12-10); a past
      evaluator reads what the outcome's *Past evaluators* view decides
      (author, 2026-12-11).
80. **A gate's Review Robin session is set up before its rosters**
    (author, 2026-11-25): the gate's page has two steps.
    - *Set up in Review Robin* creates the linked draft from the gate's
      settings and instrument, with no rosters. From then on the Review
      Robin card shows *Open in Review Robin ↗*, a new tab at Review
      Robin's `session_home_url`. A custom gate's instrument is built
      there, at design time.
    - *Send rosters* sends the reviewers, reviewees and pairs once the
      gate is *Ready*.

    The step is manual, offered once the exercise is published, and both
    gate types take it. A gate removed after set-up has its empty draft
    discarded in Review Robin. Amended (author, 2026-11-25): the step is
    also *Set up in Review Robin* at the end of the Process gate
    card, active once the gate's set-up fields are complete, which opens
    the new session's home in a new tab; and *Open in Review Robin ↗*
    goes to the session by its code, through Review Robin's
    `/operator/sessions/by-code/<code>`. Its own segment:
    `guide/archive/segment_23J_linked_setup_first.md`. The link needs no stored
    `session_home_url` now; Apply Desk keeps the gate's transfer record
    (AD2T) and makes the real calls with AD6.

81. **A dossier is its own record, with or without an application** *(its Candidates test, "no form", replaced by "the first item": ruling 83)*
    (author, 2026-11-26; AD-44), settling ruling 32's proposal and
    amending rulings 26 and 77:
    - **From the form**, a dossier is minted at submit or at the form's
      close, the operator's choice (ruling 24); a draft application has
      none.
    - **From Candidates** (ruling 77), where the item feeds gates rather
      than a form's roster, each candidate's dossier is minted when the
      exercise is published, and on each later add. A Candidates item that
      is only a form's roster mints nothing.
    - **Candidates absorbs *Create dossiers* and *Add dossiers*** (ruling
      26): its people search and CSV are the one way in for a candidate
      with no application.
    - **Candidates feed gates when the timeline holds no form** (author,
      2026-11-26, ruling 24's exercise with no form); with a form, they are
      its roster. The at-submit or at-close choice comes with AD4.
    - Built in segment AD2F (`applydesk/guide/archive/segment_AD2F_dossiers.md`).
82. **A change recomputes only the pairs it touches** (author,
    2026-11-26; AD-47), amending ruling 48:
    - **What recomputes:** a dossier the change touches (an evaluator
      leaving a panel, a dossier entered or withdrawn, a dossier now short
      of its min) that is neither approved (ruling 34) nor edited by hand.
      Every other dossier keeps its pairs.
    - **Approved or hand-edited dossiers** are flagged on the gate's page,
      never changed silently.
    - **Nothing recomputes once the session opens** (ruling 29).
    - Built in segment AD2P (`applydesk/guide/archive/segment_AD2P_pairs.md`).

83. **The first item populates dossiers: a Form, or Populate Dossiers**
    (author, 2026-11-26), amending rulings 24, 26, 77 and 81:
    - **Candidates is renamed *Populate Dossiers*.** Each entry on it is one
      dossier, with its person and an optional title: one person may hold
      more than one dossier, so an entry is a dossier, not a person.
    - **An exercise's first item is either a Form or Populate Dossiers**,
      and that item populates the dossier roster. A first Form mints a
      dossier per submission; Populate Dossiers mints one per entry, at
      publish and on each later add (ruling 81).
    - **A Form that is not first adds to dossiers already populated**,
      never mints one: its submission becomes a part of an existing
      dossier (ruling 26). Who it invites is an entry rule over the
      roster, as a gate's, defaulting to every dossier. Someone not on the
      roster cannot apply.
    - **"Invitation only" stops being an eligibility setting**: it is
      Populate Dossiers first, then a Form with an entry rule. A first Form
      is open.
    - **The populating item sets dossiers per person**: one, or up to a
      maximum the operator sets (replacing AD-38's allowance per
      applicant).
    - **Validation** (Process's Outline, publishing, Home's Validate):
      errors when the first item is neither, when Populate Dossiers comes
      after a Form, when a later Form has no entry rule (at most one Form
      and one Populate Dossiers stand); warnings when Populate Dossiers
      has no entries, and when no outcome follows the last gate.
    - **Built**: the rename, the per-person setting, a dossier populated
      and later linked to an application, and validation in segment AD2K
      (`applydesk/guide/archive/segment_AD2K_populate_dossiers.md`); a later Form's entry rule and its
      submissions joining dossiers with AD4.
    - **Amended** (author, 2026-11-27): the item is *Create dossiers*.
      Once a Form exists, *+Create dossiers* is not offered: the Form
      creates the dossiers *(superseded: refused only after the Form,
      ruling 84 as amended 2026-11-30)*. *Create dossiers* may be followed by a Form,
      on its own stage or a later one, which writes to the dossiers it
      made; the Form follows its dossiers per person. A Form after it is
      no longer an error: its entry rule defaults to every dossier (AD4).

84. **The Form chooses who may apply; Create dossiers only creates**
    (author, 2026-11-27), amending ruling 83's amendment:
    - **Three ways in.** (1) *Create dossiers*, then a Form that writes to
      the dossiers made and invites from them. (2) A Form open to anyone
      signed in, creating dossiers as it receives submissions. (3) A Form
      with an invite list, creating dossiers only for invitees who submit.
      In (2) and (3), *+Create dossiers* is not offered *(as amended
      below: not after the Form)*.
    - **The Form's *Who may apply*** is a dropdown: *Anyone signed in*,
      *Invitees*, *Dossiers*. *Dossiers* is greyed out without a Create
      dossiers earlier; with one, the box shows *Dossiers* and cannot be
      changed. *Invitees* shows the invite list (search and CSV, one row
      per person). Dossiers per person bounds each invitee's submissions,
      so no one's dossiers are made in advance.
    - **Details' *Who may apply* retires now**: the Form's dropdown is the
      one place it is set.
    - **Until a Form or Create dossiers exists**, a stage offers only those
      two: *+Gate* and *+Outcome* wait.
    - **Grip handles reorder a stage's items, within the stage**, refused
      with the reason when a move breaks the rules above (the first stage
      begins with a Form or Create dossiers; Create dossiers never after a
      Form).
    - **Built** in segment AD2I (closed 2026-11-27, `applydesk/guide/ad2_series.md`); a Form's
      submissions joining dossiers stay AD4's.
    - **Amended** (author, 2026-11-30): *Create dossiers* is refused only
      after the Form, never before it. A blank first stage ahead of an
      existing Form may take it, turning that Form to way (1); a Form for
      invitees asks first, since its invite list stops applying. Built in
      segment AD2Z rung 7f.
85. **Uploaded photos and scans are kept until the exercise is archived**
    (author, 2026-12-10; answering AD4E's open question on retention):
    an application's photo and document answers are kept, withdrawn or
    not, while its exercise lives, and deleted when the exercise is
    archived. Amends ruling 74's "nothing is hard-deleted" for these
    files only. Not built: archiving deletes nothing yet; the deletion
    comes with the exercise's archive (AD3).

## What a linked Review Robin gate still needs

The sender is built (AD6, closed 2026-12-15,
`applydesk/guide/archive/segment_AD6_review_robin_handoff.md`), and
evaluators reach their dossiers (AD5, closed 2026-12-15). The list of
2026-11-16 is done but for these:
- **Invite and remind (AD7)**: Review Robin emails no one on a linked
  session; Apply Desk emails reviewers a link to Review Robin's `/me`,
  with the gate invitation and reminder templates (ruling 55).
- **The version frozen at send** (ruling 25): deferred (author,
  2026-12-09); the live test runs its gates after the form closes.
- **A pair on a blind gate** cannot leave out the candidate themself
  without saying which dossier is whose: the server checks the pair
  (AD1G rung 6b's cold read).

## MVP roadmap

Segments in order; each gets a plan in this folder when it starts.

| Segment | Lands | Gates and dependencies |
|---|---|---|
| AD2 — Database (a series) | The `applydesk` database, checkable on localhost, area by area: AD2A foundations (people, operators, audit; closed 2026-11-21, `applydesk/guide/archive/segment_AD2A_foundations.md`); AD2W, Accounts Management's table as Review Robin's Workspace users (closed 2026-11-21, `applydesk/guide/archive/segment_AD2W_workspace_users.md`); then exercises, Process (AD2C closed 2026-11-23, `applydesk/guide/archive/segment_AD2C_process.md`); next, in order (author, 2026-11-23): AD2E panels (closed 2026-11-23, `applydesk/guide/archive/segment_AD2E_panels.md`), AD2D version 1, the form's questions (closed 2026-11-23, `applydesk/guide/archive/segment_AD2D_form.md`), AD2L email templates (closed 2026-11-23, `applydesk/guide/archive/segment_AD2L_emails.md`), AD2G Item 1, the browser store removed and test exercises seeded (closed 2026-11-23; plan `applydesk/guide/archive/segment_AD2G_retire_simulation.md`, retired 2026-12-01 with its Item 2 a follow-up); then applications (AD2J, closed 2026-11-26, `applydesk/guide/archive/segment_AD2J_applications.md`), and, split four ways (author, 2026-11-26), dossiers (AD2F, closed 2026-11-27, with AD2K's *Create dossiers* and AD2N's lists off Process, `applydesk/guide/archive/`), gate entries and outcomes (AD2H, closed 2026-12-01, `applydesk/guide/archive/segment_AD2H_gate_entries.md`), pairs (AD2P, closed 2026-12-03, `applydesk/guide/archive/segment_AD2P_pairs.md`) and the gate lifecycle (AD2T, closed 2026-12-03, `applydesk/guide/archive/segment_AD2T_gate_lifecycle.md`), visibility (AD2V, closed 2026-12-11, `applydesk/guide/archive/segment_AD2V_dossier_visibility.md`) and the rest of the simulation's retirement (`applydesk/guide/ad2_series.md`) | Cordware: the database and its runtime principal (private), before AD2's first release |
| AD2R — Fold the rulings | The list above folded into the specs and archived, with the functional baseline (`applydesk/guide/segment_AD2R_fold_rulings.md`) | Before AD3 (author, 2026-12-23) |
| AD3 — Exercises | *Closed* between published and archived, Validate, the form closing and the next stage opening (ruling 15); and "Kept, by stage" below | G2 (published changes), G3 (stages) |
| AD4 — Applicant forms and portal | A series (author, 2026-11-28; taken before AD2H): `applydesk/guide/ad4_series.md`. The applicant form, versioned, each section carrying its visibility grants (ruling 68); drafts, submit, withdraw; who may apply | G1 and G4, both settled (the series' rulings) |
| AD7 — Timeline and outcomes | Milestones, announcements, outcome import, embargo on read, release, correction | G5 (sender), G7 (publication) |
| AD8 — Dashboard | Counts by state, late reviews, submissions by date, export history; the export bundle is Extract data, built in AD1J (ruling 14) | — |
| Later | Blob storage, then uploads and referees | G8, with IT |

## Open gates

The functional baseline's gates (its §15.2) still open; G1, G4 and G6 are
settled. A stage does not start on what its gate covers until the author
has ruled.

| Gate | Left to rule | Stage |
|---|---|---|
| G2 | Which edits to a published exercise count as changes worth telling people about, who is told, how several are batched, and what happens when a send fails | AD3 rules, AD7 sends |
| G3 | What the form's close does by itself; which version of an application a review is of, and whether an earlier response stands after a resubmission | AD3 |
| G5 | Which mail goes from the operator and which from the notifications mailbox; retries; reminders. IT's half is answered: the mailbox was granted on 2026-12-04 and the host has a sender (`cordware/app_mail.py`) | AD7 |
| G7 | The embargo's time and time zone; correcting or withdrawing a release | AD7 |
| G8 | Blob storage and scanning, with IT; how long anything but a photo is kept. What revoking an invitation does to an application already begun is built (`applydesk/spec/permissions.md` §4), not ruled | Later |

## Kept, by stage

Ruled or kept, and not built (author, 2026-12-23; AD2R). Each goes into its
stage's plan when that starts.

- **AD3:**
  - closing an exercise after its last release, and the close that comes
    before archiving (rulings 14, 41);
  - *Results expected* as free text typed on Details, shown to applicants as
    an estimate (ruling 40);
  - a gate shown on Evaluations once saved, before the exercise is published
    (ruling 60);
  - photos and scans deleted when the exercise is archived (ruling 85);
  - each submitted version kept, with a warning when a review was of an
    earlier one (with G3; ruling 25's version frozen at send);
  - an audit event for every export and download;
  - a stronger warning when returning an application already under review.
- **AD4F:** a later Form writes to dossiers already made, never makes one,
  and may be answered by everyone with a dossier (rulings 83, 84); a person
  with several picks which; the form draws the dossier's values and writes
  back over them (the AD4 series' rulings).
- **AD7:**
  - invitations, reminders, receipts and outcome notices sent, each attempt
    recorded and retried safely, in the email's own layout (rulings 53, 55);
  - *Update timeline* per audience (ruling 16);
  - operator-written milestones and announcements;
  - embargo and scheduled release, enforced on read;
  - outcomes imported with applicant-facing text and next steps;
  - a corrected outcome keeping its earlier value, times and who was
    affected. Today a changed value overwrites it: the riskiest gap here.
- **After AD7:** how long applicants' data is kept, and its purge (ruling 74).
- **AD8:**
  - each evaluator's own answers collated and exported (rulings 11, 26):
    "Follow-ups from closed plans", *Extract's per-pair answers*;
  - an export's manifest giving its time, form version and filters;
  - a line for an application withdrawn after it was paired.
- **Before the first large exercise:** one load test of lists, bulk actions
  and exports, at 200 applications and 5,000 pairs.
- **Small, no stage:**
  - while filling in the form, applicants see which answers evaluators will
    read;
  - pages holding personal data send `no-store`;
  - *+New panel…*'s members found in the directory, as on Panels (rulings 22,
    75);
  - publishing a stage names a gate with no result (ruling 24);
  - a detached gate's messages stop offering results by hand (ruling 58);
  - Visibility's *Save* is Secondary (ruling 64);
  - a release's line says *evaluators*, not *reviewers*.
- **Later, with referees and uploads (G8):** native referees, their roster,
  and attachments (rulings 2, 3, 4). Held with them: confidential and
  non-confidential sections, the applicant's waiver of the right to see a
  reference, ranked nominees with their order kept, invitations sent from the
  applicant's own mailbox, and accept or decline.
- **Later:** a manual gate, whose result an operator enters (ruling 72).

## Follow-ups from closed plans (AD-124)

- **Help that came off the pages:** decide how to show the lines in
  `applydesk/guide/removed_help_lines.md` (a help panel, tooltips, an
  *About this page*, or the Guide). Any PR that removes help text adds its
  rows there.
- **Browser checks owed** (AD1R, AD1S, AD2M and later): one register,
  `applydesk/guide/things_to_check_in_browser.md` (2026-11-22). A PR that
  owes one adds its section there.
- **Dossiers:** a list headline (Result 1) has no value on Dossiers (AD1F).
- **Process:** a panel used twice in one gate, or a max above its panel's
  size, is not flagged (AD1G).
- **AD2:** operator pages' dates as Review Robin's `YYYY-MM-DD HH:MM`
  through one helper, once dates are stored (U18; AD1P).
- **Form:** card drag has no Escape and no auto-scroll (AD1B).
- **Loading at scale** (AD2G Item 2, retired unbuilt 2026-12-01):
  request-scoped loading, SQL paging for the Lobby, Archive and Home
  (each reads every ordinary row before filtering by grant), and the
  sample exercises off production. Plan it when it is taken.
- **Evaluators** (AD5's close): the Lobby's count scans every live
  exercise's pairs; no test has a paired evaluator fetch a shown photo,
  or a gate whose pairs are filled. (A past evaluator's reopened dossier
  is now listed, #4480.)
- **Photo answers** (AD4E's close): a draft's photo is processed
  against the version the draft held, then the draft may move to the
  current one, so a later *Kept as* or ratio change could keep it at the
  old size; the server honors `__remove` on a *Required* photo (only the
  page omits the control), refused at *Submit*.
- **Extract's per-pair answers** are seeded for every exercise, real
  ones too, until Review Robin's handoff brings each pair's answers
  back (AD6 brings results only); *By gate* says so (#4471).
- **An open call's link:** `/me` lists an open call only once the person
  starts there (AD4H), so organizers send its link; where they find it
  (Home, or the Emails page) is the author's call.

## Open decisions

- **Back to Review Robin (AD1P):** should RRW adopt anything Apply Desk
  settled in its UI sweep, such as U10's link rules? The author. (Add
  buttons: Apply Desk follows Review Robin's `+Noun`, AD1U Item 5.)
- **Scratch exercises (AD1N): test applications**, so Dossiers and
  Evaluations can be walked on one too (*Add sample applicants*?), and
  the applicant's side with them; and **a sample exercise copied into
  a scratch one**, to edit the model exercise rather than start blank.
  The author decides.

- **Process's Preview** (AD1E): held until the builder is complete
  (author, 2026-11-13); what it shows is decided then.
- **What a gate before the form evaluates** (AD1D, AD1E): its rows
  before any application exists.
- **Applications in parts (ruling 15's next extension):** when it lands,
  and whether a part may be optional or repeated (references from more
  than one referee are their own case, with uploads and referees, G8).

- **The 23A open items** (stand as Review Robin records them, AD6): ~~`reviewees.unreachable_for_results` on
  every application ID~~ (not raised under the `release` lock, RRW 23F);
  two concurrent first posts of one transfer; the
  new-user race in `get_or_create_user` (`guide/archive/interoperability.md` §4).
- **The applicant photo field:** designed and saved
  (`applydesk/docs/photo_field_design.md`), from Utilities' photo proof of
  concept, which needs no Blob storage. It is in the MVP (ruling 12); how
  a blind exercise treats a face is still the author's (its Open
  questions).
- **Conditional questions: deferred** (author, 2026-11-12). A typical
  application form is linear; optional questions with help text cover
  the rest, and branching would reach Required, server checks, form
  versions, the dossier and exports. If needed, the smallest shape:
  a section shown when one earlier *Choose one* list has a given option,
  one condition per section, hidden answers discarded on submit.
  Revisit when a real exercise would otherwise need two near-identical
  forms, or operators keep writing "skip this if…" in help text.
- **A panel shared across exercises** (AD1F): an institution's standing
  pool, the author's when AD5 stores panels.
- **Raise early with IT:** Blob storage (G8).
