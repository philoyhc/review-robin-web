# Residential Operations UI

> **Built:** the chrome, the placeholder screens of Rosters and setup,
> Sys admin and RA Leave, the row builders on the Assignments page, the
> roster tables, the slots and the Terms page, on sample data.

The conventions every Residential Operations screen follows. Where this
file is silent, RRW's design system applies: `spec/ui_elements.md` for
components and `spec/visual_style_general.md` for type, color and spacing.
Support Logs' screens follow their own UI spec,
`residentialapps/spec/supportlogs_ui.md`, which takes this file's chrome
and cites it for what the two share. The page map, with each page's path,
who reaches it and its device class, is
`residentialapps/spec/applications.md` ("Pages"): this file governs the
routes with it, and the path-and-grant contract is there. The styles are
in `residentialapps/web/templates/residential/base.html`.

## 1. Devices and widths

- **Device classes** follow `cordware/docs/cordware_mobile_to_desktop.md` §3:
  *mobile-critical*, *responsive* and *desktop-oriented*. The page map
  gives each page its class.
- **Phone first.** A mobile-critical page is designed at 390 px, holds at
  360 px and does not break at 320 px. Base styles are the phone's;
  `min-width` media queries widen them.
- **At most three columns, each at least 340 px, 24 px apart**
  (author, 2026-11-08), in every Residential app: three from 1116 px
  wide, two from 736 px, one below, stacked in column order. From
  1116 px a page's main column spans two and its side column one, and a
  card on its own spans two, never the third, unless it is a wide card:
  a table that earns the full width (`.wide`, author, 2026-11-08: Support
  Logs' Who supports whom on Staff Overview); from 736 px to 1115 px the
  side column is 340 px and the main column takes the rest. **The side
  column starts at the top** (author, 2026-11-08): what opens a page (a
  notice, the flags, the tiles, a page's first button) sits in the main
  column beside it (Support Logs' Students Overview puts its two counts
  at the top of the side instead, author, 2026-11-08), and a page's shorter cards go to the side, so the
  third column is not left empty where a page has a one-column card to
  put there; on a phone the side still follows the main column. A card's own
  inner split and a narrow notice card keep their widths, and a
  desktop-oriented page (the page map's class, listed in
  `residentialapps/web/pages.py`, with the pages beneath a listed path,
  as a person's page is beneath the rosters) keeps its split and its
  cards as they were: the full width.
- **The page is centered and at most 1232 px wide** (1184 px of content
  inside 24 px padding); the top bar and the tabs keep the same width.
  RRW's 1400 px left-aligned page is its own (author, 2026-10-27).
- **Desktop-oriented pages stay usable on a phone**: nothing breaks, and a
  wide table scrolls sideways in its box (`.table-wrap`, at least 640 px
  wide). They are not designed for one.
- **A text box resizes vertically only** (author, 2026-11-07), as RRW's
  do (`spec/ui_elements.md`): a sideways drag would push it past its
  column or a phone's edge. One rule in the shared stylesheet covers
  every Residential app.
- Routes and permissions are the same at every width
  (`cordware/docs/cordware_mobile_to_desktop.md` §7.5, §9).

## 2. Chrome

One chrome, phone first (author, 2026-10-26, from the RA Leave mockups).
Residential Operations is served to a browser, never as an installed app,
so its chrome is one slim top bar at every width and no bottom bar, which
would compete with a phone browser's own toolbar. The bar scrolls away
with the page.

- **On the left, the switcher**: the application's icon (its favicon),
  then the top line above the current area's name: the Unit's name, else
  the workspace default `CORDWARE_INSTITUTION_NAME`, else none
  (`cordware/spec/header_chrome.md` §6). The static switcher, on a page with no
  areas (not registered), shows the icon and the area alone. Its menu lists the areas the viewer reaches (Home, RA Leave, RA
  Events; RA Leave admin and Rosters and setup for sys admins),
  RA Leave at the viewer's own side, RA's or staff's, then one link,
  **All applications**, to the host's landing page, which lists what
  Cordware mounts and the viewer may open (author, 2026-10-26; 2026-12-07). An application cannot see the
  host's mounts without importing `cordware.main`, which it may not, nor
  read another application's permissions; the landing page knows both. A
  page with no areas (not registered) shows the switcher static.
- **On the right, the Light/Dark toggle and the account**: the toggle,
  sharing RRW's `rrw-theme` choice so one choice holds across the host,
  moves into the account menu under 640 px; initials, with the viewer's
  name beside them from 960 px. The initials open the **account menu**:
  who is signed in (their role once identity is wired, 1B item 3), then
  **Sys admin** for sys admins (the account's, not a place, as Review
  Robin's Settings and Admin are; omitted on its own area; author,
  2026-11-02), in Support Logs then **Who can see what** (its staff
  explainer, 2026-11-07), then **About**, then **Sign out** (`/.auth/logout`). One menu open at a time; Escape or a
  click outside closes it (`cordware/spec/header_chrome.md` §4, §7).
- **About** (`/about`, `residentialapps/residentialops/routes_about.py`):
  what the application is and its version, `RESIDENTIALOPS_VERSION`. Gated
  as the landing is, RA previewers included. It is the last of the account
  menu's entries, carrying `return_to` (a path within the mount, else
  Home), and is drawn for the sample viewer it was opened as: `?as=` from
  the request, else from `return_to`'s; an RA previewer is always the
  sample RA. A page with no entries (not registered) keeps its static bar.
  Pages follow the sample viewer, not the signed-in account, so switching
  fake accounts changes only the menu for now.
- **Under the bar, the area's page tabs**, with short labels, scrolling
  sideways on a phone. Rosters and setup's are Home, Assignments, Staff
  roster and RA roster (§7); RA Leave's split by audience (`residentialapps/spec/applications.md`):
  an RA's under `/ra-leave/`, staff's under `/ra-leave/staff/`, and sys
  admins' under `/ra-leave/admin/` (Dashboard, Policy, Entitlements,
  Approval chain, Records; Appeals moved to the staff side, 2026-11-10), each set its own. A detail page
  adds a back link instead of a breadcrumb, and marks the tab of the list
  it belongs to (`aria-current="true"`; author, 2026-10-29).
- **The favicon** is the accent behind a white glyph that runs off the
  bottom-right of the tile, as inline SVG: a house for Residential
  Operations, a ruled log sheet for Support Logs (author, 2026-11-01, in the
  style of RRW's robin; the 2026-10-27 outline icons before them). The
  shared chrome picks it by application; one icon serves both themes.

## 3. Color

- **Fuchsia is Residential Operations' accent** (`#a21caf`, dark
  `#e879f9`), for primary actions, selection, focus, links and the current
  navigation item. The accent follows the application, not the viewer, and
  never takes a status hue; the shared tokens are the `:root` custom
  properties of
  `residentialapps/web/templates/residential/base.html`.
- **Dark** takes RRW's dark neutrals and the accent's dark-surface tone.
- **Status is a chip with words**, never color alone: info, warning, OK,
  muted, each on the shared status tokens.

## 4. Buttons

RRW's roles (`spec/ui_elements.md` §6), under Residential's class names:

| Role | Class | Use |
|---|---|---|
| Primary | `.btn .btn-primary` | the page's or card's main action, accent filled |
| Secondary | `.btn .btn-secondary` | other actions, outlined |
| Destructive | `.btn .btn-danger` | remove, revoke, delete, outline red |
| Glyph | `.btn-glyph` with a role above | one-character row actions (+, X) |

A page action is at least 36 px tall; a back link, and the link that
opens an item in a phone list, at least 44 px (author, 2026-10-29). On a
phone, or under a finger (below 640 px, or a coarse pointer), every
control is at least 44 px: buttons, fields, the display-mode toggle, a
chip that is a link, a token's remove button and the token box, and a
tick box by its label; a link inside a sentence keeps its line, and the
desktop-oriented pages' row builders, column chips, sort buttons and
table tick boxes keep their size (author, 2026-10-29). A
control a placeholder cannot yet
perform is `disabled`, not hidden.

## 5. Row builders

A list the viewer edits row by row — the levels on Assignments — takes
RRW's Band 3 response-field rows as its model (author, 2026-10-27):

- **Each row ends in + and X**: a Secondary + adds a row below, a
  Destructive X removes the row. There is no fixed number of rows.
- **Each list has a limit**, and its + says so once the list is full:
  up to 5 levels (`residentialapps/guide/todo_master.md`, organization
  by units).
- **Measures, after RRW's rows** (measured in Chromium, 2026-10-27):
  16 px text in boxes padded 4 px 8 px, glyph buttons 32 px wide at
  weight 500, 4 px cells and a rule under each row (`.rows`). Boxes, selects and
  buttons are all 30 px tall (author, 2026-10-27; RRW's selects are
  32 px).
- On a phone the list's table scrolls in its box rather than squeezing
  its fields.

## 6. Roster tables and the slots

The Staff and RA rosters take RRW's roster pages and Sessions Lobby as their
model (author, 2026-10-27):

- **A filter card above the table**: one filter box over name and email,
  after the lobby's, beside the page's filter selects, then Clear and
  the page's add action (Primary).
- **A tick box leads each row**, with a select-all in the header. Ticked
  rows take accent rails at both ends.
- **Ticking opens an expander** under the last row ticked, closing the
  rails: the count selected, then the row actions. Edit takes one row, and
  more than one ticked fades it (author, 2026-10-27; RRW's rule,
  `spec/setup_pages.md`); End appointment end-dates and keeps the history; Delete, for a row made in
  error, waits on its confirm tick box. Unticking every row closes it.
- **The setup cards sit below the table, on one row** (`.bottom-row`,
  author, 2026-10-27): its CSV card takes two thirds from 960 px, beside
  the levels (a third) on Assignments and alone on a roster (author,
  2026-10-28); below 960 px the cards stack at full width. A CSV card carries the sample, then Upload and
  preview and Export.
- **A value has one home.** Where it is set, it is plain text and edited
  there; where another page repeats it, it is a pill (`.pill-derived`),
  read-only (author, 2026-10-27): a person's slots, on their detail page,
  come from the Assignments page's cells, and the Staff roster's Oversight
  column is read from Assignments for the current term: the Unit for those
  in every slot, else their slots named by the highest levels they make
  up (the Unit, a Wing, a Precinct) and any left over by name, or a None chip
  (author, 2026-10-29). The RA roster's Neighborhood column reads the same
  way: the slot each RA's cell names for the current term, by its own name,
  or a None chip (author, 2026-10-29). Sign-in stays a status chip (§3). The Staff roster shows no access: sys admin is listed on the Sys admin page, and other applications' grants stay in those applications (author, 2026-10-28).
- **Column chips and sorting**, after RRW's roster pages (author,
  2026-10-29): a chip row under a roster's heading shows or hides each
  column but Name, a shown column's chip accent filled (dark with light
  text in the light theme, the reverse in the dark) and a hidden one's a
  muted fill with body text, as RRW's chips, remembered per browser;
  each header's button sorts ascending, descending, then back to the
  page's order, the sort kept per browser by page and table (not by term
  or sample viewer) across a reload, and dropped once its column is hidden
  or gone (author, 2026-10-29). Assignments' slots table sorts the same way, with a chip
  for Notes alone; sorted, each row names its levels and the grouping
  rules go. Leave records, the staff's and the admin's (one table since
  2026-11-10), takes chips for all but ID and RA, in its Filters
  expander, and sorts by header. Entitlements, Approval chain's
  Precincts, Sys admin's grants and audit log, and the staff Records'
  Summary sort only (`data-sort-auto`). Policy's row
  builders, Terms, the dashboard's cards, Delegates and the appeals
  tables, short or edited in place, take neither (author, 2026-10-29).
  On every sorted table an empty value (a None chip, an empty cell) sorts
  last either way; a placeholder such as "—" or "No one" is text and
  sorts as text (author, 2026-10-29).
- **A roster row carries its appointment and its abbreviation**, in
  their own columns; a roster's appointments are the pairs its rows hold,
  with no types table and no limit (author, 2026-10-28).
- **Assignments' slots table** takes the same tick boxes and expander,
  with Retire in place of End appointment, and **Add new slot** at its
  bottom right (author, 2026-10-29). One row per slot, under its
  higher levels, whose names show on a group's first row only; a new top
  level opens under a heavier rule. Notes are small subtle text; the Staff
  and RA cells are typeahead boxes (organization by units, 2026-10-27),
  each person matched to a roster a token, filled as a selected chip, with its remove
  button, then the box to add the next (author, 2026-10-29); the Every
  slot card's names take the same box, as does every box for choosing
  people (Leave policy's named staff; a cover, and the RA an appeal is
  opened for, one person each, whose box drops the typeahead once someone
  is chosen). Delegates, a choice among the RAs' approvers, stays a
  select. Staff in every slot are not repeated in the cells.

## 7. Setup order

Rosters and setup runs in order, after RRW's Setup tabs (author,
2026-10-27): **Home**, **Assignments** (Organization until 2026-10-28),
**Staff roster**, **RA roster**.

- **Home** (`/rosters/`) summarizes four numbered steps (author,
  2026-10-28), each with its state, counts and a link: 1 Setup (the
  levels, the slots and the terms; its link opens Terms until done, then
  Assignments), 2 the Staff roster, 3 the RA roster (people and their
  appointments), 4 the assignments for a term, and a Checks card listing the warnings across the steps. Until setup is done it opens on how to do it, after RRW's
  first-run lobby card (`spec/sessions_overview.md`).
- **Assignments** (`/rosters/assignments`) shows one term at a time,
  chosen in a term card above the slots table (`?term=AY2026-2027.1`),
  opening on the term today falls in, else the next. The card also holds
  Copy from (an earlier term's assignments, to edit) and Set up terms.
  Below it, full width above the slots table, the **Every slot** card
  sets who is in every slot for the term, by Unit-level appointment, by
  name, or both; they oversee every RA, and copying a term's assignments
  copies its choices (author, 2026-10-29). It opens with the Staff
  cells; a past term, or one before the slots stand, has none. Its
  choices are set on the card, not carried by the Assignments CSV. A
  past term is read-only, under a notice and with no Copy from; a term
  before the slots stand lists none; a term without assignments says so
  and offers the copy. A partial-overlap warning, one notice per
  assignee, names the gap in days. Below the table, the Assignments CSV
  card (its upload mode chosen by radio buttons, none chosen at first:
  New slots, Refresh a term, Add a term, each with what it does; Upload
  and preview unavailable until one is chosen; and Export over a From–To
  run of terms, the term shown by default, author, 2026-10-28) beside the
  levels.
- **Terms** (`/rosters/assignments/terms`) is a detour, after RRW's
  `/guide`: a "← Back to" link returns to the roster page named in
  `?return_to=`, else to Assignments. It lists each year's terms (up to 5,
  each a name and dates, never overlapping) with their length in days and
  their status, under an Add year Primary; each row but a past term's has
  an Edit button, since a past term is read-only. Its CSV card sits below.
- **A blank cell in an upload** means what its mode makes it (author,
  2026-10-28):
  - a **roster** upload appends, so a blank optional column (enterprise
    name, student ID) leaves the value on file as it is;
  - an **Assignments** upload with **New slots** or **Refresh a term** is
    the term's whole content, so a blank Staff, RA or Notes cell is empty
    and replaces what was there; with **Add a term** there is nothing on
    file, and a blank is simply empty;
  - every **Terms** column is required, so a blank is refused;
  - a refused row raises no warning besides its refusal, in every upload.
- **The slots** open once terms exist; **both rosters** once the slots
  exist; the slots' Staff and RA cells once both rosters have people.
- **A step not yet open is shown, not hidden**: its content renders
  inactive (`.gated`, `inert`) under a note naming what to finish, with a
  link there.

## 8. Cards and notices

- **Cards**: 8 px corners, a subtle border, 16 px padding; a card's `h2`
  is 18 px with its explanation beneath in subtle text.
- **A notice** above the cards carries a page-level warning, such as an
  overlap; warnings that never block a save say so.
- **Stat tiles** (`.tiles`, RA Leave admin's dashboard, 2026-10-28): a
  count over its label, each tile a link to the rows it counts.
- **Banded cards** (`.band`, `.cards-3`, RA Leave admin's dashboard,
  author, 2026-11-10): a small uppercase band heading a group of cards,
  three across from 1116 px and two from 736 px as §1's columns, each
  card ending in a link to where its matter is fixed.
- **A pair** (`.pair`, RA Home's balance, author, 2026-11-09): two short
  blocks side by side in a card, kept two even on a phone.
- **A form pair** (`.form-pair`, RA Leave's Apply, author, 2026-11-09):
  a form's fields in two columns from 960 px, one column below with the
  left column's fields first; `.field-wide.full` lets a field's text box
  run the card's full width.
- **A leave calendar** (`.cal-grid`, `.cal-leave`; RA Leave staff Home,
  author, 2026-11-09): a month grid at every width, a phone's too
  (author, 2026-11-10). Where a mouse points from 640 px each entry is
  the full name, a link (`.cal-link`); otherwise a first name in a tag
  (`.cal-tag`), not a link, a day cell being too small for a finger's
  target. Approved is filled, pending outlined (named so on the links,
  and for a screen reader always); a blackout day names its blackout.
  Over it, on/off filter chips (`a.col-chip[data-filter]`, links, so
  `?hide=` rides the month links; author, 2026-11-10): Approved and
  Pending, each with its swatch, the chips being the key, and a chip a
  Wing besides for a viewer whose scope is the whole Unit.
- **A period applied on choosing** (Leave records, author, 2026-11-10):
  a select that reloads the page when changed, From and To beside it, the
  submit button kept only in `<noscript>`; `.period-row` (dates and
  button on one row, 2026-11-09) retired with the button.
- **Filter actions** (`.col-chip.chip-act`, Leave records, author,
  2026-11-10): Select all and Clear all close a group of filter chips,
  outlined and dashed, never filled, as an action is not a state.
- **Records' filters** (`.rec-period`, `.rec-filters-box`,
  `.rec-chiprows`; Leave records, author, 2026-11-10): Period, From, To and
  a Name box, two by two from 720 px and four in a row from 1000 px
  (2026-11-10); then a Filters expander, closed when the
  page opens, its summary naming what is off, holding the Status, Cover,
  Precinct and Columns chip rows, each labelled at the left. Two thirds
  and a third on a page is `.bottom-row` (the Summary beside its
  clashes).
- **Numbers in a table** sit right-aligned (`td.num`).
- **Phone lists** (`ul.items`, RA Leave's RA pages, 2026-10-28): on a
  mobile-critical page, rows are list items rather than table rows, each
  a head line (`.item-head`: what, then its date or chip) over a subtle
  line of details.

## 9. Placeholders and sample data

Until a screen is wired:

- it shows a **Sample data** chip by its title, and its sample data lives
  in one module, deleted in one place by the item that wires it;
- its controls are present and `disabled`, except a roster's tick boxes,
  which open the expander so its shape can be checked (§6), and
  Assignments' term selector and its Show term button, and Leave
  records' Period selector and filter chips, which are navigation, and Assignments' upload-mode radios, so the Upload button's
  unavailable state can be seen (§7);
- it answers anyone on a local run (`APP_ENV=local`) and, deployed, only a previewer, 404 to anyone else; RA Leave's RA pages and the landing also answer an RA previewer (`residentialapps/spec/applications.md`, "The preview gate");
- a page drawn for one person (RA Leave's RA and staff pages, the
  landing) says so in a **Viewing as** chip beside the Sample data chip,
  naming them with the line their switch gives them ("Viewing as Daniel
  Koh, RF"); the RA pages, the staff pages and the landing switch that
  person on the page (`?as=`; the RA and staff pages' tabs and links carry
  it), from a sample viewer card that comes **last on the page**, after
  everything the page shows, which the chip links down to
  (`#sample-viewer`, author 2026-10-31); a page with no card (a staff
  Application page) keeps the chip unlinked;
  the RA pages' viewers each reaching states the others do not (audit,
  2026-10-29);
- RA Leave's appeals are **By invitation by default** (author,
  2026-11-09), a product default that stays once the screens are wired: a
  default deployment does not show extra leave to RAs. An RA appeals
  offline; if it is agreed, an admin opens an invitation, and only that RA
  is then offered the appeal page. To every other RA no page offers or
  links it, and the page is not found. Extra leave already on an RA's record still
  shows in their balance, applications and History.
- RA Leave previews each appeal mode (`Open`, `By invitation`, `Off`) in
  the browser, from a sample switch on Leave policy, a cookie each request
  reads; while one is previewed a **Previewing appeals** chip by
  each RA Leave title says so and links back (audit, 2026-10-29);
- Rosters and setup previews each setup state with `?stage=start`,
  `?stage=slots` or the default, `done` (§7), switched from the title row.

## 10. Accessibility

RRW's floor applies: text at 4.5:1 and control boundaries at 3:1 in both
themes. Beyond it:

- **Every control has an accessible name.** A control repeated per row
  names its row: "Cypress A 04-05-06: Staff", "Remove Level 3".
- **A column of buttons has a header**, visually hidden when the buttons
  speak for themselves.
- **Color is never the only signal** (§3).

Links follow `residentialapps/spec/applications.md` ("URLs"): `url()` inside
the application, `host_url()` for the host's.
