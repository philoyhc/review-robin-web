# Practice update, December 2026

**Opened:** 2027-01-02, at the author's ask, from a brief of 2026-12-30 that the author supplied · **Theme:** the agent does more of the checking, so that the author's attention goes where only a person's will do

The overall plan. Each row is built through a plan or a PR of its own; this file says only what the work is, in what order, and where it stands. Where it disagrees with `rrw_sdd_in_practice.md`, `constitution.md` or `CLAUDE.md`, they win. The ideas behind items 1 to 5 and 10 come from [pstack](https://github.com/PickleBoxer/pstack) (MIT).

**The limit it works on.** Half of RRW's real defects are ones only a person looking at a page can catch, and that person's attention bounds the practice (`rrw_sdd_in_practice.md` §6.6).

## Where it stands

| # | Item | State |
|---|---|---|
| 1 | The agent runs the browser checklist first, in a fresh agent | **Done** 2026-12-31 (#4563) |
| 2 | The run uses Postgres 16, as production does | **Done** 2026-12-31 (#4565; 24A Item 1) |
| 3 | Conventions as code | **Done** 2027-01-02 (#4589; 24B) |
| 4 | Keep what a run learns | **Done** 2027-01-02 (#4590; 24B) |
| 5a | A review sheet the author reads | **Done** (#4566, #4578; 24A Item 2) |
| 5b | A second agent that only looks at the pictures | **Done** (#4566; 24A Item 2) |
| 5 | The author's walk is optional | **Ruled and done** 2027-01-02 (#4586; 24A Item 2) |
| 5c | Show that pages a unit did not mean to change are unchanged | **Done** 2027-01-02 (#4595) |
| 5d | How much is checked, by kind of unit | **Done** 2027-01-02 (#4595) |
| 5e | When the author looks: at each unit's close, or before a release | **Done** 2027-01-02 (#4595): before each unit closes |
| 6 | A gate on suppressions that suppress nothing | **Done** 2027-01-02 (#4593) |
| 7 | Say in each hand-off whether a sweep is due | **Done** 2027-01-02 (#4594) |
| 8 | A word budget for `CLAUDE.md` | Ruled 2027-01-02: 3,000 words; not started |
| 9 | Count again which defects get through | About the end of January 2027 |
| 10 | Optional: prove the safety fact of a risky change | Not now (2027-01-02) |
| 11 | Optional: try [Bombadil](https://github.com/antithesishq/bombadil), which explores pages by itself | Not now (2027-01-02) |

## What is left, and when each is done

- **8. The budget.** The number is stated in `CLAUDE.md` and held by a test; procedure moves into skills. About 3,100 words on 2027-01-02.
- **9. The census.** The 30 most recent fix commits, classified as in September, when 15 were ones only a browser shows; the result goes in `rrw_sdd_in_practice.md` §8.

## Considered and not taken

- Recordings of a run: as long to watch as to walk, and not answerable by number (24A Item 2).
- From the brief, because the practice already has them: a review verdict pinned to its patch, a decision log for delegated work, a skill to explain subsystems, a map of features to verify, a second conventions file, a general pass to turn mistakes into checks, a bug-hunting agent, and a store of session learnings.

## When this closes

When each row is done, declined or moved to a plan of its own, this file goes to `guide/archive/` with an index row.
