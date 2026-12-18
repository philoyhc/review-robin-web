# Segment 21G — One account menu across Cordware, and each app's version

**Opened:** 2026-12-17 · **Theme:** every Cordware application's account menu built to one standard, the same test accounts to switch among on a local run wherever you are, and each application stamped with its own version · **Related:** `cordware/spec/header_chrome.md` §4 and §8, `cordware/spec/identity.md`, `applydesk/guide/segment_AD1U_ui_adjustments.md` Item 6

## Opportunity

- **The menus differ by application** (`cordware/spec/header_chrome.md` §4): Review Robin offers *Settings*, *Admin*, *Guide* and *About* with the version; Apply Desk gains the same in AD1U Item 6; Utilities offers *Admin* alone, Residential *Sys admin*, the host's landing page nothing but *Sign out*. A viewer moving between them finds a different menu in each, and only Review Robin says which version is running.
- **A local run switches between two fake accounts only**, and not at all from Utilities or the landing page (author, 2026-12-07). The browser checks keep needing a third account (AD5's Priya Rao, AD2V's Aisha Bello), each so far a restart with `FAKE_AUTH_*` changed.
- **One version for everything.** Cordware's release sets one `APP_VERSION`, the imported Review Robin commit, so an application that did not change between two imports shows a new stamp anyway (the author, 2026-12-17: "something to be said for each app to have its own").

## Decision

The author's rulings (2026-12-17):

- **One menu, in one order, in every application and on the landing page**: who (name, email, tier); the application's entries in a fixed order, *Settings*, *Admin*, *Guide*, *About*, each only where the application has it and the viewer may use it; on a local run, *Switch to …*; *Sign out*, last. Entries carry `?return_to=` and are hidden on their own page, as now.
- **Every application has *About*, with its version**, the landing page included: Utilities, Residential and the host gain an About page; *Settings*, *Admin* and *Guide* only where an application has them.
- **The switch is everywhere on a local run**, the landing page and Utilities included (reversing 2026-12-07), and lists **every other configured account**: `FAKE_AUTH_ALT_*` as now, plus `FAKE_AUTH_MORE` (`address=Name; …`), defaulting to Aisha Bello and Priya Rao. The cookie names the account by address, checked against the configured list.
- **Each application's own version**: the importer records, per imported application folder, the last Review Robin commit that changed it (`git log -1 -- <folder>`), in `release-manifest.json`; the release sets `<APP>_VERSION` beside `APP_VERSION`, in the same form (`2026-12-16 15:20 UTC 32c9440`); each About reads its own and falls back to `APP_VERSION`, then `dev`.

Rejected: a per-app version stamped in Review Robin's tree (nothing there builds, and a committed stamp is stale by its own commit); a stamp computed at release (the in-VNet runner never fetches Review Robin, strategy v1.0 §6); an account picker page (four accounts need no page).

## Semantics

- **The switch's guards stay**: local only (`APP_ENV=local`, fake auth on), never the main account's address nor a super-admin's; a cookie naming no configured account reads as the main one.
- **Where a switch lands**: back to the page, as now, except where an application names its lobbies (Apply Desk: the main account on the Operator Lobby, any other on the User Lobby).
- **A manifest from before this segment** has no per-app entries: every app shows `APP_VERSION`, as today.

## Blast radius (measured)

Taken 2026-12-17 at `04fb5ae2f`.

| What | Count | Command |
|---|---|---|
| Files naming the switch | 9 | `grep -rln "fake_switch\|switch_allowed\|alternate_identity\|FAKE_AS_COOKIE" --include=*.py --include=*.html .` |
| Account menus to bring to the standard | 4 (Review Robin, Apply Desk, Utilities, Residential) and the landing page | `grep -rln "data-tb-menu" --include=*.html .` |

## Status

**Closed 2026-12-18**, after the author's browser check (all five steps passed). The ladder ran as planned: plan #4484; rung 2 #4485 (more accounts); rung 3 #4486 (About everywhere, per-app version reading); rung 4 philoyhc/cordware#248 (the importer's `apps` record and the release's `<APP>_VERSION`).

Decisions confirmed at build:
- **Default accounts** are Priya Rao and Prof Ivan Petrov, panel members, not the Decision's Aisha Bello: a sample applicant's name in the menu broke Apply Desk's check that a confidential gate's page names no applicant.
- **The host's own version** (author, 2026-12-17): a change to `cordware/` moves only the landing page's `CORDWARE_VERSION`, never an application's.
- **GitHub's commit list, not `git log`**: the import fetches one commit and no history, so the importer asks GitHub for each folder's last change, and `verify` asks again.
- **Residential's About** is drawn for the sample viewer it was opened as; a not-registered page keeps its static bar. Utilities' About from a page a form posted goes back to the tool's own page.
- **Residential's pages ignore the switch** (author, 2026-12-18): they follow the sample viewer (`?as=`), so a switch changes only the menu; recorded as a stub in `residentialapps/guide/todo_master.md`.

Reads: one `diff-reviewer` read of rungs 2–3 (base `13ce4ca46`), which found four defects (Residential's About with no way back, Residential's narrow toggle after the entries, a no-switch test that could not fail, the Apply Desk seed binding by position) and the dead `fake_switch`, all fixed in rung 3. Codex found one plan gap (#4484, the read's placement) and two defects on #4486 (Residential's About with the administrator's bar; Utilities' About recording a POST-only path), all fixed.

## PR ladder

1. **Plan** (this file), its README row, and AD1U Item 6's rung 3 moved here. Prose only.
2. **More accounts.** `cordware/identity.py`, `cordware/settings.py`, the switch route: the list, the cookie by address, `fake_switches`; every menu lists them, Utilities and the landing page included. Tests on the guards. Record rung 2's base SHA in its PR body.
3. **About everywhere.** Utilities', Residential's and the host's About pages, each with its version, and every menu put in the standard order. Every About reads its own `<APP>_VERSION` and falls back to `APP_VERSION`, so rung 4 needs no change here. **Last build rung in this repository:** `diff-reviewer` on the cumulative diff from rung 2's base.
4. **Each app's version (Cordware).** The importer's per-app entries and `verify`, the release's `<APP>_VERSION`, in `philoyhc/cordware` only. Should it need a change in this repository after all, that rung takes its own read.
5. **Close** after the author's browser check.

## Definition of done

- Every application's menu and the landing page's follow the one order; each has *About* with a version (tests).
- On a local run every menu offers *Switch to …* for each other configured account; none outside `APP_ENV=local` (tests).
- An import records each application's last change; a release sets its `<APP>_VERSION`; About shows it (tests in both repositories).
- `## Doc impact` section present and current
- `python3 tools/close_check.py 21G` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- **What Utilities' and Residential's About say beyond the version**: one line on what the application is; passed at the author's browser check (2026-12-18).

## Out of scope

- *Settings* and *Guide* pages where an application has none: they come with that application's own segments.
- Residential's pages following the signed-in account rather than the sample viewer: the wiring's (stub in `residentialapps/guide/todo_master.md`).

## Doc impact

- `cordware/spec/header_chrome.md` — §4, the one menu and its order, *About* everywhere, the switch everywhere locally; §8, each application's share.
- `cordware/spec/identity.md` — the switch among several fake accounts, `FAKE_AUTH_MORE`, the cookie by address.
- `spec/settings_inventory.md` — `FAKE_AUTH_MORE`; the per-app `<APP>_VERSION`.
- `docs/deployment.md` — the release's per-app `<APP>_VERSION` beside `APP_VERSION`.
- `applydesk/guide/segment_AD1U_ui_adjustments.md` — Item 6's rung 3 moved here.
- `utilityapps/spec/utilities.md` — `/about`, and *About* after *Admin* in the menu (added at build).
- `residentialapps/spec/residentialops_ui.md` — `/about`, last of the account menu's entries, drawn for the viewer it was opened as (added at build).
- `residentialapps/spec/supportlogs_ui.md` — `/about`, last of the account menu's entries after *Who can see what* (added at build).
- `cordware/spec/host.md` — "Identity switch": the cookie by address, `to=main` (found at the close).
- `applydesk/spec/applications.md` — the menu's switches, one per other account (found at the close).
- `residentialapps/guide/todo_master.md` — a stub: Residential's pages follow the sample viewer (`?as=`), not the signed-in account, so a switch changes only the menu (author, 2026-12-18).
