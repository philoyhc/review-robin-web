# Segment U7 — Utilities: the shared top bar and a landing page of cards

**Opened:** 2026-12-07 · **Closed:** 2026-12-07 · **Theme:** Utilities takes Cordware's top bar, as Apply Desk builds it, on every page, and its index becomes a grid of tool cards · **Related:** `cordware/spec/header_chrome.md`, `utilityapps/spec/utilities.md`, `applydesk/templates/applydesk/base.html` (the bar taken as the standard), `utilityapps/guide/archive/segment_U6_calibrator.md` (waits on this and on the admin work)

## Opportunity

Utilities is the one Cordware application without the shared bar
(`cordware/spec/header_chrome.md` §8 names three): its pages are a
centered 40 rem column with a footer of two links, and its theme follows
the operating system with no toggle. Its index lists one tool of five;
the other four are reached by typing their paths. The author's order
(2026-12-07): this landing page first, then the admin page that grants
tools, then the Calibrator.

## Decision

**Utilities builds the bar of `cordware/spec/header_chrome.md` §2–§4
from Apply Desk's, in its own amber** (author, 2026-12-07: "use applydesk
top bar as the standard"; the accent follows the favicon), and the index
shows **one card per tool, four equal cards across** (author, 2026-12-07,
from the mock-up).

- **One base for every page**, `utilities/base.html`: the bar, then
  `main` at the bar's top and left margins (40 px, desktop-first, as Apply
  Desk's operator pages). Most tools keep a narrower column; the left
  edge and top stay the same on every page (author). A page that needs
  the full 1,400 px asks for it (the Calibrator, U6).
- **Theme by toggle**, Review Robin's `rrw-theme` key, as Apply Desk;
  dark is a `data-theme` attribute, no longer `prefers-color-scheme`. The
  existing tokens (`--fg`, `--muted`, `--line`, …) keep their names, so
  no tool's markup changes for the colors.
- **The index** lists every tool, under construction included, each a
  card with name, one line or two of description, a kind chip (*Tool*,
  *Proof of concept*, *Diagnostic*, *Coming*) and an *Open* button. The
  list lives in one module, in the mock-up's order (author).

**Rejected:** sharing Apply Desk's template. Packages may not import one
another (`utilityapps/spec/utilities.md` "Import boundaries"), and the
header contract already says each application builds its own bar to it
(§7, "One template per family").

## Semantics

- **Who sees cards:** a viewer with access sees every tool, built or not
  (author: "typically the super admin"). Until the admin work grants
  tools, that is the super-admin alone; anyone else signed in sees the
  bar and "No tools have been given to you yet." The index now resolves
  identity, as every page must to draw the avatar; nobody signed in is
  the `401` it already is on every tool.
- **A tool under construction** shows *Coming* and an inert *Open*
  (`aria-disabled`, no link).
- **Top line:** the workspace default, `CORDWARE_INSTITUTION_NAME`
  (§6); empty, the app name sits alone. Utilities has no Units.
- **Switcher:** *All tools* (the index), then Cordware's *All
  applications*. *Admin* joins it, and the account menu, with the admin
  work.
- **Account menu:** who (name, email, "super admin"), *Switch to …* on a
  local run (`fake_switch`), *Sign out*. The old footer goes.
- **Forbidden page** (`utilities/forbidden.html`) takes the bar too.

## Judgment calls — decided

- **Mock-up kept out of the repository** (2026-12-07): approved in the
  session; the scaffold rung (3) is its record.

## Blast radius (measured)

Taken 2026-12-07 at `8030f917d`.

| What | Count | Command |
|---|---|---|
| Templates extending Utilities' base | 9 | `grep -rln 'extends "utilities/base.html"' utilityapps \| wc -l` |
| Token uses in Utilities' templates | 28 | `grep -rn "var(--fg)\|var(--muted)\|var(--line)\|var(--bg)\|var(--link)" utilityapps/templates \| wc -l` |
| `prefers-color-scheme` blocks | 1 | `grep -rn prefers-color-scheme utilityapps/templates \| wc -l` |
| Tests naming the index or its footer | 4 | `grep -rln "Cordware Utilities\|utilities_home\|tool-name\|All applications" utilityapps/tests cordware/tests tests --include=*.py` |
| Tools on the index | 1 of 5 | `grep -c href utilityapps/templates/utilities/index.html` |

## Status

**Closed 2026-12-07** (#4411–#4414 and the close). Intended vs done:

- **Ladder:** five rungs, as revised before the build (Codex on #4411
  split the landing page into a static scaffold, rung 3, and its wiring,
  rung 4). Shipped in that order; the author checked rungs 3 and 4 in a
  browser.
- **The bar's context** comes from one template global,
  `chrome(request)` in `utilityapps/web.py`, so no route changed for
  it; *Switch to …* lands both fake accounts on the index.
- **The index now resolves identity** (`401` with none), as the bar
  needs; cards render from `utilityapps/tools.py`.
- **Five tests reversed**: four held the proofs of concept and the
  probe off the index, one the old link markup; they now hold the
  author's ruling.
- **The accent rule widened** with the ruling: amber is the favicon's,
  the bar's and the index's *Open* buttons
  (`utilityapps/tests/test_mounts.py` holds the light token and the icon
  as its only places in the stylesheet).
- **Spec flag left open:** the viewer's name shows from 960 px in Review
  Robin and Residential, from 900 px in Apply Desk and Utilities;
  `cordware/spec/header_chrome.md` §2 states both until the author
  picks one.

Reads: one cumulative `diff-reviewer` read (rungs 2–4, base
`f8ec8e434`): nothing blocking; the Open hover's contrast, the inert
Open's markup and *Switch to …*'s landing fixed in rung 4. Codex: one
finding (the scaffold rung), on the plan.

## PR ladder

1. **Plan** (this PR). Prose only.
2. **The bar, every page:** `utilities/base.html` gains the bar, the
   toggle, the two menus and their closing script; the tokens move to
   `data-theme`; `main` takes the bar's margins; the footer goes; the
   template context carries the viewer. Tests: the bar on every page,
   both menus' entries, the theme key. Must not touch a tool's routes.
3. **The landing page, scaffold** (AGENTS.md: consequential UI lands
   scaffold-first; Codex on #4411): the four-across grid with all six
   cards as static markup, real copy, chips and *Open* buttons (the
   Calibrator's inert), as the approved mock-up. No tool list module, no
   viewer test. The author checks it in a browser and the shape iterates
   here.
4. **The landing page, wired:** the tool list module the cards render
   from, in the mock-up's order; the viewer-dependent rendering and the
   empty state for a viewer with no tools; tests for both viewers.
   **Last build rung: the cumulative `diff-reviewer` read** from rung 2's
   base.
5. **Close:** `cordware/spec/header_chrome.md` §8 and §9 name Utilities;
   `utilityapps/spec/utilities.md` "Pages" and the index section.

## Definition of done

- Every Utilities page renders the bar of `cordware/spec/header_chrome.md`
  §2 with the wrench icon, in light and dark, at 390 px and desktop width.
- The index shows six cards to the super-admin, four across at desktop
  width, and the empty state to anyone else.
- `## Doc impact` section present and current
- `python3 tools/close_check.py U7` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- ~~Accent, hidden tools, chips, order, the subtitle~~ — amber; every
  tool shown to those with access; chips kept; the mock-up's order; "You
  see the tools you have been given" (author, 2026-12-07).

## Out of scope

The admin page and per-tool grants (`utilityapps/docs/handoff_utilities_access_v0.1.md`,
next); the Calibrator (U6); any change to a tool's own page body beyond
its margins.

## Doc impact

- `cordware/spec/header_chrome.md` — §8 and §9: Utilities as the fourth application with the bar.
- `utilityapps/spec/utilities.md` — "Pages": the index for those with access, its cards and order; the shared bar.
- `utilityapps/README.md` — the index row for this plan.
