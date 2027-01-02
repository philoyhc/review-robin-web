# Practice update, December 2026

**Opened:** 2027-01-02, at the author's ask, from a brief of 2026-12-30 that the author supplied · **Theme:** the agent does more of the checking, so that the author's attention goes where only a person's will do

The overall plan. Each row is built through a plan or a PR of its own; this file says only what the work is, in what order, and where it stands. Where it disagrees with `rrw_sdd_in_practice.md`, `constitution.md` or `CLAUDE.md`, they win. The ideas behind items 1 to 5 and 10 come from [pstack](https://github.com/PickleBoxer/pstack) (MIT).

**The limit it works on.** Half of RRW's real defects are ones only a person looking at a page can catch, and that person's attention bounds the practice (`rrw_sdd_in_practice.md` §6.6).

## Where it stands

| # | Item | State |
|---|---|---|
| 1 | The agent runs the browser checklist first, in a fresh agent | **Done** 2026-12-31 (#4563) |
| 2 | The run uses Postgres 16, as production does | **Done** 2026-12-31 (#4565; 24A Item 1) |
| 3 | Conventions as code | **Next**: segment 24B |
| 4 | Keep what a run learns | **Next**: segment 24B |
| 5a | A review sheet the author reads | **Done** (#4566, #4578; 24A Item 2) |
| 5b | A second agent that only looks at the pictures | **Done** (#4566; 24A Item 2) |
| 5 | The author's walk is optional | **Ruled and done** 2027-01-02 (#4586; 24A Item 2) |
| 5c | Show that pages a unit did not mean to change are unchanged | Waits for a ruling |
| 5d | How much is checked, by kind of unit | Waits for a ruling |
| 5e | When the author looks: at each unit's close, or before a release | Waits for a ruling |
| 6 | A gate on suppressions that suppress nothing | Not started |
| 7 | Say in each hand-off whether a sweep is due | Not started |
| 8 | A word budget for `CLAUDE.md` | Not started: needs the author's number |
| 9 | Count again which defects get through | About the end of January 2027 |
| 10 | Optional: prove the safety fact of a risky change | Not started; changes `diff-reviewer`'s charter, so it needs a ruling |
| 11 | Optional: try [Bombadil](https://github.com/antithesishq/bombadil), which explores pages by itself | Not started; only if the author wants it |

## What is left, and when each is done

- **3. Conventions as code.** The run checks, on every page a step visits, the conventions of `spec/ui_elements.md` that can be read by a program: a button that needs a tick is off until the tick, a control that belongs to a lock is off until *Unlock*, and a narrow page does not scroll sideways. What breaks one makes the step differ, listed apart from the step's own checks. The gap between a list and what follows stays with whoever looks (Article VI). *Done when* the check fails on a known past fault and passes on the fixed page, and the skill lists only the conventions left to a person.
- **4. Keep what a run learns.** Shared helpers for the moves every list repeats, committed, while steps files stay uncommitted; a journey that matters again becomes a browser test; and guidance on writing a checklist, in the register's header. *Done when* a list has been run with the helpers, and one journey from AD3 is a browser test.
- **5c to 5e.** The agent's recommendation: 5c with `tools/css_parity_check.py`, 5d as the brief has it, and for 5e, keep the look before each unit closes, because a layout mistake on `main` is built on.

  | Kind of unit (5d) | The agent | The author |
  |---|---|---|
  | Nothing a person sees changed | No browser check | Nothing |
  | Behavior wired behind an agreed scaffold, no new template or style | Runs the list, sends the sheet | Reads what stands out |
  | A new or changed surface | Runs, sends the sheet, and a second agent looks | Reads the sheet; walks a new page once |
  | Something only a deployment shows | Nothing | Checks on Azure |

- **6. Dead suppressions.** `rrw_sdd_in_practice.md` §6.3 counts the suppressions that name a rule already off. *Done when* they are cleared, and CI fails on a new one.
- **7. Staleness.** `tools/close_check.py --stale` is shown in the `babysit-merge` hand-off and at a segment's close. Nothing scheduled (Article IV). *Done when* a hand-off shows the line.
- **8. The budget.** The number is stated in `CLAUDE.md` and held by a test; procedure moves into skills. About 3,100 words on 2027-01-02.
- **9. The census.** The 30 most recent fix commits, classified as in September, when 15 were ones only a browser shows; the result goes in `rrw_sdd_in_practice.md` §8.

## Considered and not taken

- Recordings of a run: as long to watch as to walk, and not answerable by number (24A Item 2).
- From the brief, because the practice already has them: a review verdict pinned to its patch, a decision log for delegated work, a skill to explain subsystems, a map of features to verify, a second conventions file, a general pass to turn mistakes into checks, a bug-hunting agent, and a store of session learnings.

## When this closes

When each row is done, declined or moved to a plan of its own, this file goes to `guide/archive/` with an index row.
