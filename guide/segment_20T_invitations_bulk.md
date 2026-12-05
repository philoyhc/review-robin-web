# Segment 20T — Show all invitations, and bulk actions by status

**Opened:** 2026-12-05 · **Mockup:** `guide/segment_20T_invitations_bulk_mockup.html` (approved 2026-12-05) · **Theme:** see every invitation on one page, and act on a status group of reviewers at once, starting with the End extension · **Related:** `guide/archive/segment_20S_reviewer_end.md` (one reviewer's End), `spec/operations_pages.md`, `spec/lifecycle.md`

## Opportunity

Segment 20S lets an operator give one reviewer their own End on that reviewer's Invitation card, once the session has closed and before responses release. The common case is wider (author, 2026-12-05): after the close, everyone who hasn't submitted gets a few more days. With 20S alone that is one drill-in per reviewer: open the page, Edit, type the date, Save, go back. For 40 late reviewers that is 200 steps.

The Invitations table pages at 200 rows unfiltered, and a filtered view shows every match with no pager (`spec/operations_pages.md`, *This page is paged*). On a large session the operator cannot see everyone at once, so an action that reads "whoever is on screen" would quietly cover only one page.

## Decision

**Two parts, as the author framed it (2026-12-05).**

**1. A *Show all* mode on the Invitations page.**
- The pager cluster gains *Show all N*. It sets `?show=all`, and the table renders every matching row with no pager. *Show 200 per page* returns to paging.
- It composes with the status filter and the search, which are uncapped already. It only lifts the unfiltered page.
- The mode lives in the URL, not a cookie: a large page is opted into each time, never left on by accident.

**2. Bulk actions by status, on a card of their own.**
- A **Bulk actions** card above the Invitations table. Its targets are the table's status groups (`INVITATIONS_STATUS_OPTIONS`): *Not yet sent*, *Sent, not started*, *In progress*, *Submitted*. Each is a checkbox with its count. The default is every group but *Submitted*: everyone who hasn't submitted.
- A group means every reviewer in it, worked out on the server. It never means the rows on one page or the search, so *Show all* is for seeing the set, not for defining it.
- **The first action: *Extend End…*** It opens an inline form with one End (the shared `datetime_field`, in the session's zone) and a line counting who it reaches, for example *Extends 38 reviewers until 12 Dec, 17:00*. Then *Extend* (Primary) and *Cancel*. It is available under 20S's rule: the session is Closed and responses are not yet releasing. Otherwise it is disabled, with the reason as its tooltip.
- **The second: *Remove extensions*** (Outline-amber), with the same groups.
- **Then *Close now* and *Open now*,** the bulk form of segment 20U's buttons (`guide/archive/segment_20U_reviewer_early_end.md`), under its rule: before the session's end only. They are built after 20U lands. (Renamed 2026-12-05 from *End early…* / *Remove early ends*, when the author revised 20U.)
- The card is where later bulk actions land. A bulk *Resend invitation* waits on 14G.

**Rejected:**
- **Checkboxes on the table rows.** They act on one page of a paged table, and selecting across pages needs a second mechanism that status groups make unnecessary.
- **Acting on the current filter or search.** It is harder to read back ("who did that reach?") than a named status group. The author framed the groups by status.
- **The Workflow card.** It holds the phase's session-wide steps (Release, Archive). Per-reviewer actions in bulk are a different kind, and they need room for the group picker.
- **Show all by default.** Paging was added because large rosters were slow to render (19J.5). It stays the default.

## Semantics

- **Show all:** `show=all` overrides `offset`, and an unknown value pages as before. A filtered view ignores it, since it is uncapped already. Sorting is unchanged (cookie sort, applied before paging).
- **Groups are read under the lock.** One session lock covers the whole set, and the set is recomputed from `summary_state` under it. A reviewer who submits between the form and the save drops out of a group that excludes *Submitted*. The result names any difference: *Extended 37 of 38: 1 submitted meanwhile*.
- **Each reviewer follows 20S's rule** (`reviewer_end.check_end`): later than the session's End (or now, with no End), and before *Release responses from*. The rule depends only on the session, so a date that fails it fails for everyone, and the form says so once.
- **Never shorten:** a reviewer whose own End is later than the new one is skipped and counted (*2 already later*). Shortening is a deliberate per-reviewer act on their card.
- **Inactive reviewers and those with no included assignment** are outside every group, as they are outside the table's status.
- **Remove extensions** clears `end_at` where set, and skips the rest.
- **Audit:** one `reviewer.end_extended` or `reviewer.end_cleared` per reviewer, as 20S writes them, so the drill-in's history reads the same however the End was set. A batch event (`reviewers.end_extended` / `reviewers.end_cleared`, `counts` with the groups in `context`) heads them. All are registered in `EVENT_SCHEMAS`.
- **Linked sessions:** an extension sends no email, so the 23F email lock does not apply, and the card's End actions stay available.

## Judgment calls — decided

- **Groups are status checkboxes, not one radio.** "Everyone who hasn't submitted" is three statuses ticked, and other unions come free.
- **A per-reviewer event plus a batch event.** The drill-in's history stays complete, and the audit log still shows the bulk action as one.

## Blast radius (measured)

Taken 2026-12-05 at `fb1d97652`.

| What | Count | Command |
|---|---|---|
| Callers of the Invitations/Responses pager cut | 2 | `grep -rn "_page_operations_rows(" app --include=*.py \| grep -v "def " \| wc -l` |
| Templates carrying a pager | 9 | `grep -rln "pager" app/web/templates \| wc -l` |
| Modules reading `summary_state` | 2 | `grep -rln "summary_state" app --include=*.py \| wc -l` |
| Integration tests naming invitations | 107 | `grep -rln "invitations" tests/integration \| wc -l` |

## Status

**Placement revised before the build** (author, 2026-12-05):
- **Not a card above the table.** The Bulk actions block sits inside the Invitations table card, at the top of the toolbar's left pane, above *Show columns*.
- **Collapsible:** a `<details>` disclosure, closed by default, with the page guidance's triangle (`.page-guidance`) but the card's own background.
- **Approved in the mockup:**
  - The groups are checkboxes with counts, and every group but *Submitted* is ticked by default.
  - A count line names who an action reaches.
  - The actions follow the phase:
    - *Close now* (Outline-amber, with a confirm) and *Open now* while Activated and before the end (20U, now shipped);
    - *Extend End…* (Primary) and *Remove extensions* (Outline-amber) once Closed and before release.
  - In any other phase the block is not shown, rather than shown disabled.
  - A result notice follows each action.

So rung 3's scaffold is that block, and rung 4 builds all four actions, since 20U has landed. They live in one service, `app/services/reviewer_end_bulk.py` (`apply`), not four functions on `reviewer_end`. Each action takes the lock once, re-reads each reviewer and their progress, and writes the one-reviewer event plus a batch event. *Extend End…* opens its form in place, without a reload, so the ticked groups survive.

**Cold read at rung 4** (one `diff-reviewer`, cumulative from `d7865ae23`). Fixed in rung 4:
- **Enter in the End box submitted *Remove extensions*.** The form's first submit is now *Extend*.
- **The set is resolved at the click,** from every row, as the table's own groups. The page posts the count it showed, so the result says how many left the groups since. It replaces the under-lock re-check of "submitted meanwhile", which double-counted a submitted reviewer whose invitation is unsent, since the table lists them under *Not yet sent*.
- **Refusals keep the ticks and the typed End,** and the codes keep released and archived apart.
- **An empty selection is refused** and writes nothing.
- **Close stamps one time** for the whole batch.
- **The per-reviewer writes are shared** with the card (`reviewer_end.extend_locked`, `clear_locked`, `close_locked`).
- **Tests added:** more than 200 reviewers; a count of the events; an extension reopening a closed reviewer; remove; an empty selection; Enter.

**Groups are the table's** (judgment call): a submitted reviewer whose invitation was never sent is in *Not yet sent*, as the Status filter shows them, and a bulk action over that group reaches them.

## PR ladder

1. **Plan** (this file), a README row and a `guide/todo_master.md` entry. Prose only.
2. **Show all:** `?show=all` on the Invitations route, *Show all N* / *Show 200 per page* in its pager cluster, and tests: the whole set renders, and a filter is unaffected. It does not touch the Responses page (rung 2 must not change `_page_operations_rows`' behavior for it).
3. **Scaffold:** the Bulk actions card with its group checkboxes and counts, *Extend End…* opening its form, and *Remove extensions*, enabled and disabled by 20S's rule, inert. This is for the author's browser check.
4. **The bulk service and routes:** `reviewer_end.set_end_many` and `clear_end_many`, and the early-end pair after 20U, the batch events, the routes and the result notice. This is the last build rung, which takes the `diff-reviewer` read of the cumulative diff from rung 1's base.
5. **Close:** `spec-writer` over Doc impact, `close_check`, and the archive.

## Definition of done

- `?show=all` renders every Invitations row unfiltered with no pager. `tests/integration/` pins it on more than 200 reviewers.
- On a Closed session, *Extend End* over the default groups sets `end_at` on exactly the reviewers who haven't submitted, skips any with a later End, and writes one event each plus the batch event. `tests/integration/` pins it on more than one page of reviewers.
- `## Doc impact` section present and current
- `python3 tools/close_check.py 20T` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- **A mockup first:** yes; it was drawn and approved (author, 2026-12-05).
- **Show all on the Responses page too? (author)** Not asked for. The plan keeps it to Invitations.

## Out of scope

- **Bulk Resend and bulk reminders by group:** these wait on 14G's bulk email. *Send reminders* stays on the Workflow card.
- **Extending before the session closes:** as in 20S.

## Doc impact

- `spec/operations_pages.md` — the Invitations page's *Show all* mode, and the Bulk actions block in the table card's toolbar: groups, the four actions by phase, forms, result notices.
- `spec/lifecycle.md` — a bulk extension follows §4.1's per-reviewer rule, never shortens a later End, and reads its set under the lock.
- `spec/architecture.md` — the batch audit events' envelopes (`reviewers.end_extended`, `reviewers.end_cleared`, `reviewers.closed_early`, `reviewers.reopened`).
- `spec/operator_button_audit.md` — the Bulk actions card's buttons and the pager's *Show all*.
