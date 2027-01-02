---
name: browser-check
description: Run a segment's or item's browser checklist yourself, headless, on a throwaway local copy of the app, before the author is handed the review sheet. Use once the last build rung of a closing unit that changes what a person sees has merged, when the user says "run the browser checks" or "do the browser check list yourself", and before walking the author through one.
---

# Browser check

The agent runs the unit's browser checklist and hands the author a review sheet of pictures. Reading the sheet is the author's look; walking the list is their choice, except for what a picture cannot settle ("Handing over"). The run itself verifies nothing: `rrw_sdd_in_practice.md` §6.6 says why. `CLAUDE.md` "Where work runs" is the authority if this skill disagrees with it.

## When

- **Once per closing unit** (the same unit `diff-reviewer` reads), after its last build rung merges and before the list is handed over.
- **How much, by kind of unit** (ruled 2027-01-02). Say in `Status` which kind it was; when in doubt, take the lower row.

  | Kind of unit | The agent | The author |
  |---|---|---|
  | Nothing a person sees changed | No browser check | Nothing |
  | Behavior wired behind an agreed scaffold, with no new template or style | Runs the list and sends the sheet | Reads what the sheet puts first |
  | A new or changed surface | Runs the list, a second agent looks, and sends the sheet | Reads the whole sheet; walks a brand-new page or flow once |
  | Something only a deployment shows | Nothing | Checks on Azure |

- **Before the unit closes, not before a release** (ruled 2027-01-02): a layout mistake on `main` is built on.
- **After a fix that came out of it**, run the steps the fix touched, not the whole list.

## The list

The unit's rows in its package's `things_to_check_in_browser.md`, in walking order and numbered. Number the list once, and use the same numbers in the script, the results and what the author is given. A step names the page, the action, and what should be seen.

## Who runs it

A **fresh agent**, not the one that built the unit: whoever built it knows what each step is meant to show, and sees that. Start a general-purpose subagent and give it this skill, the numbered list with its Setup block, the commit to run and a scratch folder. Leave out the diff, the plan and your own expectations. It writes the steps, runs them and hands back the results; you check that each step's assertion matches its wording, then hand over.

## Running it

1. Write a steps file in a scratch folder: one `@step(n, title, expected)` function per numbered step, both in the list's own words. `tools/browser_check.py`'s docstring shows the shape. The file is not committed. Apply Desk's repeated moves (open an exercise, switch person, *Unlock*, move a stage's end) are ready in `applydesk/tests/_pages.py`: `from applydesk.tests import _pages`, and run with `PYTHONPATH=.`. Add a move there when a second list needs it.
2. Run it:

   ```bash
   python3 tools/browser_check.py <steps.py> --of <count> --out <empty scratch folder> \
       --base <commit before the unit> --seed "-m applydesk.seed --reset" \
       --pages /applydesk/operator/exercises --pages /applydesk/me
   ```

   The tool gives the app new databases: its own Postgres 16, as production uses, deleted after the run, or SQLite where the machine has none (`--sqlite` asks for it). It gives the app no settings from the shell or a `.env`, and no way out to mail or the directory. `RRW_CHROMIUM` names a Chromium when Playwright's own is missing.
   Give `ok` a real True or False, with what was seen. A script error, a request to another host, or a page that breaks a convention makes a step differ by itself.
   `--base` first runs the same steps on the code before the unit, for the pictures only, so that the sheet shows each page as it was above how it is. Leave it out for a unit that is all new pages, or whose seed the earlier code does not have. It doubles the time.
   `--pages START` with it, once per address, shows whether the pages the unit did not mean to change have changed: before the steps, the pages links reach from there, three of a kind (one where the address has a query), are measured on both, at 1280 and 700 px. Every difference is in `results.md` with each page and element it is on, and on the sheet on one of those pages, before and now. Start from the unit's own application and, when a shared file changed (`cordware/`), from each application's front page. A difference the unit meant is fine; **any other is a finding**, so read the whole list: one page can have both. "The same things in another order" may only be the seed, whose times fall differently each run: check before setting it aside. Review Robin's *System Status* says how long the app has run, so it may always differ. What was not measured is listed too, and the head of `tools/page_survey.py` says what it cannot see. The measuring opens pages, so a step about a person's *first* visit needs a run without it.
3. Read the browser prompts in the results: one that no step expects is a finding.
4. Look at every screenshot. The script finds what the list asked about; the picture shows what it did not.

## Writing a step

- **Wait for the state the step expects**, never a fixed interval: Playwright's `expect(...)` and `wait_for`. A step about the clock waits for what the clock changes.
- **Picture it before and after.** `s.before(...)` ahead of the action, and `s.shot(...)` after it. Before means before a control is ready: ahead of the tick, or of *Unlock*. Give either a row or a card as well when the page is long.
- **Say what to look for in every picture**: `look=`, one line or several, in words the author can judge the picture by (*The row reads Closed*, *A gap above the button*), never the name of the page. Left out, `s.shot` says what the step expects. `s.views` will not run without it.
- **Show each page the unit changed** with `s.views(name, look)`, from the step that leaves it in the state worth seeing, and again, under a name of its own, unlocked where it has a lock. Each picture is a fresh load, on a desktop and a phone, light and dark, so an *Unlock*, a tick or an opened panel is lost: pass `s.views(name, look, ready)` a function that does it again. The step goes on from a fresh load too.
- **Find things by role and accessible name first**, `data-` attributes second, class names last.

## The rules

- **Local only.** Never Azure, and never a database that was there before the run. Seeded data only.
- **Through the browser only.** Do what the step says with clicks and typing, and judge it by what the page shows. Reading the source, posting to a route or querying the database is not a check. Something the UI cannot set up is *blocked*, with the reason.
- **Do not relax what the list expects.** If the page is right and the step is badly worded, it still *differs*: report it, and correct the list afterwards.
- **Change no application code during the run.** Report every difference first, then fix in a PR of its own through the usual gates.
- **Say *needs a person*** for look, the browser's own prompts, real sign-in, mail and Azure. Do not turn these into a pass.

## Beside the list

The run asks every page what a list forgets to: whether a red or amber button is live before its tick or before *Unlock*, and, on the page each step ends on, whether it scrolls sideways at 1280 or 700 px (`tools/page_conventions.py`). The results list each as *breaks a convention*. Where the page is right, because the design keeps that button outside its lock, the page says so with `data-outside-lock` (`spec/ui_elements.md` §4); never work round it in the steps file.

What a program cannot read is still yours to check, on each page the unit changed:

- there is a gap between a list or card and what follows it;
- an ordinary button that belongs to a lock is off until *Unlock*;
- a button that waits for a tick the program does not pair with it is off until the tick (the head of `tools/page_conventions.py` says which pairs it reads);
- a page that no step ends on does not scroll sideways.

## The agent that only looks

After the run of a new or changed surface, start a second fresh agent. Give it the run's folder and `spec/ui_elements.md` (with the package's own design document, where it has one), and nothing about the unit or what you think of it. `results.md` says which picture is which page. Its task:

- Look at every picture, the phone and dark ones too, and at each page beside its earlier self in `earlier/shots/`.
- Report layout faults, breaks of the conventions above or of `spec/ui_elements.md`, every difference between a page and its earlier self (IDs differ between the two runs, and are not one), and anything a person using it would find odd. For each: the picture's number, where on the page, and what is wrong.
- Say what is seen, not why, and change nothing. **Finding nothing is a valid result.**

Check each finding against the picture, set aside the differences the unit meant to make, and give the author every other one that is there, including those you would not act on. One that is only the screenshot's doing is a fault in the tool: fix that.

## Handing over

Send the author `sheet.html`, the **review sheet**: one file, with what to look at first at the top, and then always the same (author, 2027-01-01): **a number, what to look for, the whole picture, a rule**, straight down. They answer by number. Since 2027-01-02 they need not walk the list, so each thing a step expects must be something they can see in a picture. With it, give them:

- how many pages `--pages` compared, and every difference the unit did not mean;
- the tally, the database and version the results name, and a row for each step that is not a plain pass, with what was seen;
- what they still do by hand, first: anything on Azure, a page or flow that is new, once, and any step the sheet could not show;
- what the conventions pass and the looking agent found, by the picture's number;
- the corrected list, with its Setup block, for the steps above, and for the rest if they choose to walk it;
- wording that was unclear, and anything guessed.

**Do not tick a register row on the strength of this run.** The author ticks, or says to, after reading the sheet or walking; the unit's `Status` says which. Screenshots and results are not committed; at the close, `Status` says in a line what the run found.

**Keep a journey that will matter again.** When the list proves one whose break would hurt, such as an applicant submitting and the operator closing the exercise, offer to add it as a browser test in the form of those already there (`tests/browser/`, or a package's `*_browser.py`), on the shared moves. Not every step: most are about one change, once.

_The fresh agent and the rules for writing a step draw on [pstack](https://github.com/PickleBoxer/pstack) (MIT)._
