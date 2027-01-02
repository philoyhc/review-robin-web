# Practice update, December 2026 and January 2027

**Opened:** 2027-01-02, from a brief of 2026-12-30 · **Second round:** added 2027-01-02, from the author's proposal; one plan for both rounds, with the purpose and aims stated, by the author's ruling that day · **Purpose:** the author's attention goes only where a person is needed

The overall plan. Each row is built through a plan or a PR of its own; this file says only what the work is, in what order, and where it stands. Where it disagrees with `rrw_sdd_in_practice.md`, `constitution.md` or `CLAUDE.md`, they win.

**The limit it works on.** Half of RRW's real defects were ones only a person looking at a page can catch, and that person's attention bounds the practice (`rrw_sdd_in_practice.md` §6.6). The first round moved checking to the agent. The second is about the two places the attention still goes: deciding what to build, and ruling during a build.

**The test for every item:** does it save the author's attention, or direct it better? Five aims serve it:

1. Automate checking that was left to manual work.
2. Improve planning and design.
3. Make improvements stable by moving them into structure.
4. Know whether an update worked.
5. Take things out.

## Where it stands

| # | Item | Aim | State |
|---|---|---|---|
| 1 | The agent runs the browser checklist first, in a fresh agent | 1 | **Done** 2026-12-31 (#4563) |
| 2 | The run uses Postgres 16, as production does | 1 | **Done** 2026-12-31 (#4565; 24A Item 1) |
| 3 | Conventions as code | 3 | **Done** 2027-01-02 (#4589; 24B) |
| 4 | Keep what a run learns | 3 | **Done** 2027-01-02 (#4590; 24B) |
| 5a | A review sheet the author reads | 1 | **Done** (#4566, #4578; 24A Item 2) |
| 5b | A second agent that only looks at the pictures | 1 | **Done** (#4566; 24A Item 2) |
| 5 | The author's walk is optional | 1 | **Ruled and done** 2027-01-02 (#4586; 24A Item 2) |
| 5c | Show that pages a unit did not mean to change are unchanged | 1 | **Done** 2027-01-02 (#4595) |
| 5d | How much is checked, by kind of unit | 1 | **Done** 2027-01-02 (#4595) |
| 5e | When the author looks: at each unit's close, or before a release | 1 | **Done** 2027-01-02 (#4595): before each unit closes |
| 6 | A gate on suppressions that suppress nothing | 5 | **Done** 2027-01-02 (#4593) |
| 7 | Say in each hand-off whether a sweep is due | Purpose | **Done** 2027-01-02 (#4594) |
| 8 | A word budget for `CLAUDE.md` | 5 | **Done** 2027-01-02 (#4596): 3,000 words |
| 9 | Count again which defects get through, and what each check caught | 4, 5 | About the end of January 2027 |
| 10 | Optional: prove the safety fact of a risky change | 1 | Not now (2027-01-02) |
| 11 | Optional: try [Bombadil](https://github.com/antithesishq/bombadil), which explores pages by itself | 1 | Not now (2027-01-02) |
| 12 | An interview before the plan | 2 | To rule (question 2) |
| 13 | Each application's terms, in one place | 2 | To rule (question 2) |
| 14 | A question does not stop the build | Purpose | To rule (question 3) |
| 15 | A bug fix starts with its failing test | 1 | To rule (question 4) |
| 16 | Mock-ups before a layout is settled | 2 | To rule (question 4) |
| 17 | Test a change to the instructions, blind | 4 | To rule (question 5) |

## What is left, and when each is done

- **9. The census.** The 30 most recent fix commits, classified as in September, when 15 were ones only a browser shows. Each figure says how it was counted and what else it could be measuring. It also lists what each check caught, the second looking agent (5b) among them; whether it must name one to retire is question 1. The result goes in `rrw_sdd_in_practice.md` §8.

- **12. The interview.** A new skill, `interview`, run when the author brings a problem rather than a decision. It writes no code and no design.
  - **Questions come in rounds,** at most three. A round holds every question that can be answered now, numbered, each with a recommended answer and worded so that "yes" accepts it. One that waits on another answer waits for a later round. What remains becomes Open questions.
  - **The agent looks up facts itself;** decisions go to the author. It marks the recommendations it is least sure of, because a list that can be accepted whole usually is.
  - **For a new tool,** the first round asks who does what today and with which files, one real recent case from start to finish, what went wrong last time, what must never happen, and what is not this tool's job.
  - **It ends with a playback:** the problem, the approach and every point it guessed, in the agent's own words. The author corrects it once.
  - **It hands over to `segment-plan`,** filling the plan's Opportunity, Decision, Out of scope and Open questions with nothing the author did not say.
  - **When a colleague holds the answers,** it drafts a short document for the author to send them instead.

  *Done when* one segment has opened through it and the author says whether to keep it.

- **13. Terms.** One glossary per application, terms only. Review Robin's is there already (`spec/rrw_functional_spec.md` §18). Apply Desk, Residential Operations and Support Logs each get a section in their own `spec/`. A term settled in an interview or a build goes in the plan, and into the glossary at the close, as everything in `spec/` does. No gate. *Done when* the interview's trial segment has closed with its terms in Apply Desk's.

- **14. Questions.** Today a question parks the PR, and the agent starts nothing else until the author rules (`babysit-merge`, "Stop and ask for a ruling when"). Instead it records the question and its recommended answer in the plan's Open questions, goes on with rungs that do not depend on it, and gives the author the batch, in 12's form, when nothing independent is left.
  - It never builds on an answer not yet ruled. When unsure whether a rung depends on one, it does.
  - Questions about migrations, auth, deployment, personal data or loosening a test still stop the run.
  - `Status` records any rung taken out of order.

  *Done when* `babysit-merge`, `CLAUDE.md` and §6.6 say so.

- **15. Bug fixes.** `CLAUDE.md` already asks for a test with every behavior change. The addition: for a bug, write it first and see it fail for the reason reported. Where no cheap test can, the PR says so and names the closest check. *Done when* the sentence is in `CLAUDE.md`, inside its budget.

- **16. Mock-ups.** For a layout or wording choice, two or three numbered versions made from the real page, as pictures or one HTML file, before the scaffold. The plan records the choice and why. They live in a scratch folder, never on a branch. This writes down what has been done since AD7A. *Done when* `segment-plan` says so.

- **17. Testing instructions.** Replay two or three past rungs under the old and new instructions, compared by a judge that wrote neither and does not know which is which. For the next change that moves a procedure out of `CLAUDE.md` or rewrites a rule, if the author asks for it then.

**Order, if accepted:** 15 and 16, one small PR. Then 14. Then 12 with 13, tried on the next segment that opens. 9 at the end of January.

## Open questions

Items 12 to 17 are described as recommended. None is built until the author rules; each question is worded so that "yes" accepts the recommendation.

1. **Retiring.** Should each update name one thing it retires, or say that nothing earned it? Recommended: yes, and no fixed quota, which could remove a check that works. It starts with item 9's count.
2. **12 and 13.** Should the interview and the glossaries be built together and tried on the next segment that opens? Recommended: yes, on Apply Desk's Dashboard (AD8) if that is next.
3. **14.** May the agent carry on past an open question, with the stops listed? Recommended: yes. It reverses today's rule, and rungs may land out of order.
4. **15 and 16.** Should they go in as one small PR? Recommended: yes.
5. **17.** Should it wait until a rule is next rewritten or moved? Recommended: yes. Item 8, which it was proposed for, had merged, and two or three replays are few to judge by.

## Considered and not taken

- Recordings of a run: as long to watch as to walk, and not answerable by number (24A Item 2).
- From the first brief, because the practice already has them: a review verdict pinned to its patch, a decision log for delegated work, a skill to explain subsystems, a map of features to verify, a second conventions file, a general pass to turn mistakes into checks, a bug-hunting agent, and a store of session learnings.
- From the second proposal:
  - Screenshot comparison of unchanged pages: 5a and 5c do it. The sheet pairs before and now, and `--pages` measures every page it reaches, without a pixel comparison's noise.
  - SkillOpt as a tool: it needs scored tasks, adds text to `CLAUDE.md` and runs on a schedule (Article IV).
  - More reviewing models: the practice has its readers, and checks bought twice were cut on 2026-12-22.
  - Pause and pickup notes: a plan's `Status` does this.
  - Scheduled triage and unattended loops: Article IV.
  - User-story specs and decision tickets on an issue tracker: the plan template covers the same ground.
  - Writing the spec first with its assumptions marked: a plausible draft tends to be accepted as it stands.
  - Comment stripping, prose clean-up, and the TypeScript and Cursor parts of pstack: another stack, or already covered.

## When this closes

When each row is done, declined or moved to a plan of its own, this file goes to `guide/archive/` with an index row.

_Items 1 to 5, 10 and 14 to 17 draw on [pstack](https://github.com/PickleBoxer/pstack); 12, 13 and 16 on [mattpocock/skills](https://github.com/mattpocock/skills); 17 on [SkillOpt](https://github.com/microsoft/SkillOpt) (all MIT). The playback in 12 is from a post on X by aChow\_hz._
