# Segment 24B — Conventions as code, and keeping what a run learns

**Opened:** 2027-01-02 · **Closed:** 2027-01-02 · **Theme:** a browser run checks by itself what a program can read, and leaves something for the next run · **Related:** `guide/practice_update_dec2026.md` (items 3 and 4), `guide/archive/segment_24A_browser_checks.md`, `spec/ui_elements.md` §4

Asked for by the author on 2027-01-02. The segment closes as a whole.

## Opportunity

- The `browser-check` skill lists four conventions for the agent to remember, and three can be read off a page. In AD3, three controls were live too early (*Close exercise* before its tick, the Lobby's *Delete* before *Yes, delete*, *Return to draft* before *Unlock*). The run missed the last; the author found it by hand (#4560).
- A steps file is thrown away after its run, so each run works out the same selectors again: the AD3 and AD7B files each open with about 100 lines of them.
- AD3's applicant submitting and operator closing the exercise was walked once, and nothing in a browser repeats it.
- Steps whose wording was unclear cost both trials time.

## Decision

**The run asks each page whether it breaks a convention**: when it loads, at each picture, and when the step ends. `tools/page_conventions.py` holds three rules:

1. **A tick.** A red button is off while the box that confirms it is unticked; an amber one too, where that box is required.
2. **A lock.** A red or amber button in a card that says *Unlock* is off. A lock in no card covers the page outside its cards. A button the design keeps outside its lock says so with `data-outside-lock`.
3. **Width.** The page does not scroll sideways at 1280 or 700 px, the widths `tools/css_parity_check.py` samples.

A broken convention makes the step *differ*, listed apart from the step's own checks. The phone's sideways scroll stays a line at the top of the sheet: operator pages are made for a desktop.

*Rejected:* a rule for the gap after a list or card. The stylesheet states none, so a program would be guessing (`constitution.md` Article VI). Also a crawl of every page on each pull request: most faults show only after something is ticked or opened, which is what steps and tests do.

**Helpers are plain functions of a page**, in `applydesk/tests/_pages.py`, so a browser test and a steps file use the same ones. Apply Desk only: another package gets its own with its first list.

*Rejected:* committing the steps files. They fit one list on one day.

## Semantics

- **What counts as off:** `disabled`, `aria-disabled="true"`, inside an `inert` part, or not showing.
- **Which box confirms a button:** one sharing its `data-delete-confirm` key; else, in the same form, a required box, or one labelled *Yes, delete …* for a red button that begins *Delete*. Any other pairing is the page's own test to hold. Any ticked box with the key opens it (`spec/ui_elements.md` §4).
- **Secondary buttons are never judged.** Whether one belongs to a lock can't be read off the page, so that stays in the page's own test.
- **Measuring at 700 px** resizes the page the step ended on, then puts it back.

## Judgment calls — decided

- The rules go in a file of their own: the tests use them without the runner.
- No pytest sweep over existing pages: 110 were crawled while planning and none broke a rule.

## Blast radius (measured)

Taken 2027-01-02 at `b108ca058`.

- Runner and its tests: `tools/browser_check.py` (868 lines), `tests/unit/test_browser_check.py`.
- The rules on `75e2f4366^1` (before #4560): all three past faults reported, on 11 pages. On this commit: none, on 110 pages.
- Past 700 px, 1 of 65 kinds of page scrolls sideways: `/utilities/interop-poc/`, a lab page, left alone.
- Buttons outside a lock on purpose: two, *Remove ticked* on Dossiers and an instrument card's *Delete* (`spec/instruments.md`, *Leaving with a dirty card*).

## Status

**Closed 2027-01-02.** Built as planned, in #4589 and #4590.

- **The rules, on the past faults:** on the code before #4560 the run reports all three controls that were live too early. On today's code a crawl reports none.
- **A list run with the helpers:** the two owed Apply Desk sections *An applicant's results, ruled off (AD7A)* and *Buttons that wait for their tick (AD3, after its checks)*, on PostgreSQL 16.16. Five steps, all pass. No row was ticked: that is the author's.
- **`diff-reviewer`:** one read of rungs 1 and 2, six findings. Five fixed in rung 1: the kit's manifest lacked the new file; an `inert` control and an instrument's *Delete* were misreported; a form with two confirmations blamed the wrong box; and a disabled *Unlock* silenced the rule. The sixth asked for the list's run to be recorded, which is the line above. Codex then found that pictures taken by `views()` were not asked what they broke; fixed in #4589.
- **`spec-writer` at the close:** the specs match the code. Five wording corrections, made in the close: four places said the width rule is asked on every page, where it is asked only on the page a step ends on; the skill now names the tick pairings the program does not read; and the kit says its copy of the rules' test needs a `browser` fixture.

## PR ladder

1. **PR 1 — Conventions.** `tools/page_conventions.py`, the runner, tests that each rule fails on the fault and passes on the fix, `data-outside-lock`, the spec, the skill and the kit. Must not change what any page does.
2. **PR 2 — Helpers and a journey.** `applydesk/tests/_pages.py`; the AD3 journey as `applydesk/tests/test_close_journey_browser.py`; guidance in the registers' headers; one owed list run with the helpers. The `diff-reviewer` read is here.
3. **Close.**

## Definition of done

- Each rule fails on its past fault and passes on the fixed page, in a test.
- The skill lists only the conventions left to a person.
- One owed list has been run with the helpers, and the AD3 journey is a browser test.
- `## Doc impact` section present and current
- `python3 tools/close_check.py 24B` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

None.

## Out of scope

Items 5c to 11 of the overall plan; helpers for Review Robin, Residential and Utilities.

## Doc impact

- `spec/ui_elements.md` — state the lock rule and `data-outside-lock` beside the delete-confirm standard.
- `rrw_sdd_in_practice.md` — §6.6: the run checks these conventions itself.
- `.claude/skills/browser-check/SKILL.md` — the conventions list reduced to the gap; the helpers and how a journey is kept.
- `tools/README.md` — what the run checks on every page, and the new file.
- `new_project_practices_setup.md` — the new file in the kit, and what to adapt.
- `guide/things_to_check_in_browser.md` — how to write a check, in the header.
- `guide/practice_update_dec2026.md` — items 3 and 4's state (at close).
- `guide/todo_master.md` — the segment's entry (at close).
