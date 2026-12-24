# Residential applications

> **Built:** "Two applications, one package", "Health", "Running
> alone", "URLs", the per-application half of "Logging and lifespan", and
> the screens of "Pages" as placeholders on sample data (Rosters and
> setup, Sys admin, the not-registered preview, RA Leave and Support
> Logs). RA Events' pages and the shared-code log stamps (Residential's
> own `get_logger`) are contract, not yet built.

The contract of the two Residential applications as the Cordware host
sees them: how each is built, where it mounts, what it answers before it
has any pages. The host's side is `cordware/spec/host.md`; this file
states only what Residential adds.

## Two applications, one package

| | Residential Operations | Support Logs |
|---|---|---|
| Registry name | `residentialops` | `supportlogs` |
| Mount path | `/residentialops` | `/supportlogs` |
| Factory | `residentialapps.residentialops.main:create_app` | `residentialapps.supportlogs.main:create_app` |
| Logger prefix | `residentialapps.residentialops` | `residentialapps.supportlogs` |
| Landing-page title | `Residential Operations` | `Support Logs` |
| Health | `GET /residentialops/health` | `GET /supportlogs/health` |

- Nothing mounts at `/residentialapps`; it names the package only
  (ruling 1).
- Each factory is a zero-argument callable returning a new `FastAPI`
  application, as the registry requires. It reads no setting and opens no
  database in 1A.
- The registry lists them last, after `reviewrobin`, Apply Desk and
  Cordware Utilities, in the order above, so an unset `CORDWARE_APPS`
  mounts all five in that order; the landing page lists them in that
  order whatever is mounted (`cordware/spec/host.md`).

## Pages

Ruled by the author, 2026-10-26. Rosters and setup, Sys admin and the
not-registered page stand as placeholders on sample data (1B item 1),
answering anyone on a local run (`APP_ENV=local`) and, deployed, only
a previewer, until items 3–5 wire them ("The preview gate", below); the rest is the contract for 1B and later. Each page shows what the
viewer's role allows; the table says only who reaches it. *Sys admin* is the system
role and *admin* the appointment (`residentialapps/docs/residentialapps_roles.md`,
"Terms"). Paths are under each mount, hyphenated as RRW's are.

**Residential Operations** (`/residentialops`; named RA Operations until
2026-10-26). Its four areas and who reaches them:

| Area | Path | Reached by |
|---|---|---|
| RA Leave Management | `/ra-leave/` | RAs; staff who oversee RAs: those in every slot on Assignments (by default the Master and the admin) every RA, an RF or an RSLM the RAs on their slots, each only with a tick in the Leave policy's Permissions (none for an RSLM by default; a delegate standing in as first approver, and the Master while deciding appeals, have RA Leave without one; a person named there adds the scope chosen; 2026-11-10) (rostered staff in no slot and not in every slot see none; author, 2026-10-29); sys admins |
| RA Events Proposals | `/ra-events/` | As RA Leave |
| Rosters and setup | `/rosters/` | Sys admins only: Staff and RA rosters with their appointments, and the assignments: the terms, levels and slots, and who is assigned to each slot for a term |
| Sys admin | `/sys-admin/` | Sys admins, for the audit log; the super-admin, for the audit log and to grant and revoke sys admin |

**Residential Operations page map** (author, 2026-10-26). Each page, what
staff and RAs do on it, and its device class (`cordware/docs/cordware_mobile_to_desktop.md` §3:
*mobile-critical*, *responsive*, *desktop-oriented*); `—` is a page that side
never reaches. Section numbers (§N) are the RA Leave functional spec's
(`residentialapps/docs/ra_leave_management_functional_spec_v0.4.md`), a
frozen baseline, superseded by this page map: no live spec carries RA
Leave's functional contract beyond it, and where the two differ the map
holds. RA Events has no spec yet, so its rows are provisional.

| Page | Path | Staff | RA |
|---|---|---|---|
| Landing | `/` | Choose an application the viewer reaches: RA Leave now, on the viewer's own side (RA or staff), RA Events later, hidden from RAs for now (author, 2026-11-09); RA Leave admin, Rosters and setup and Sys admin for sys admins (author, 2026-10-28) · mobile-critical | The same · mobile-critical |
| Not registered | any path | First sign-in not yet linked · mobile-critical | The same · mobile-critical |
| **RA Leave, RAs** | `/ra-leave/` | — | — |
| RA home | `/ra-leave/` | — | Balance and Apply, then (the side column on a desktop) current applications, drafts and cover requests to answer (§8; author, 2026-11-09) · mobile-critical |
| Apply for leave | `/ra-leave/apply` | — | No one is on leave while covering (author, 2026-11-10): the dates are refused where the RA covers someone, agreed or named, and, for a saved draft, where its cover is on leave or has asked to be; the live check names those away on the dates, for the cover list to leave out once it is wired. First and last day beside leave type and the days of leave they count, then covering RA and remarks the full width (§9; author, 2026-11-09); under the days, what is wrong with the dates as they are keyed in (a known leave type, in order, not past, within the term, clear of the RA's own leave, counting a day, clear of a Refused blackout, within the balance), Submit disabled until they pass; where the RA may appeal, an Appeal-only blackout or more than the balance is a note and still submits, as an appeal (author, 2026-11-09); dates counting no day under the policy are not submitted (author, 2026-10-29); Save draft keeps an application unsent, the RA's alone, asking or telling no one and using no days, reopened here (`?draft=`) to submit or discard (§11 Draft; author, 2026-10-29); names the RA's approvers from their slot (§9.1) and lists this term's blackouts still ahead, as they apply to the RA (§6); a draft that asks more days than the RA has says so (§10, scenario G; audit, 2026-10-29) · mobile-critical |
| Request extra leave | `/ra-leave/appeal` | — | Its dates refused, as Apply's, where the RA covers someone then (author, 2026-11-10). Dates beside leave type and the days of leave, as Apply has them, checked as they are keyed in, an appeal allowed past the balance or into an Appeal-only blackout, Send disabled until they pass; reason and cover the full width (§7, §15; author, 2026-11-09); open to every RA, or by invitation only to an invited RA (not shown to the rest), never while off; by invitation is the default (author, 2026-11-09: a default deployment does not show extra leave to RAs, who appeal offline, an admin opening an invitation once one is agreed; to an RA not invited the page is not found, and no RA page links it or offers appeals, though an appeal already on record still shows); a worked example from the RA's balance: their own days first, the rest extra (§7.5; audit, 2026-10-29) · mobile-critical |
| Application detail | `/ra-leave/applications/{id}` | — | Status timeline with each decision's date and remarks; name new cover while open, no one away on its dates offered (author, 2026-11-10), which a declined cover requires where the policy asks cover to confirm, and the page urges otherwise (§12, scenario L); withdraw while pending, ordinary leave going back to the RA's drafts as sent (My history keeping it as Withdrawn) and an appeal ending, and cancel approved ordinary leave not yet begun, its days and cover released and its record kept as Cancelled; leave under way, and granted extra leave (§30 giving appeals no cancelled state of the RA's own), a request to cancel, to the RF of the RA's slot to approve, the days not yet taken coming back once approved (author, 2026-11-10); the blackouts its dates touch, and an appeal's split between entitlement and extra leave (§7.5; audit, 2026-10-29); the emails the RA's actions sent, one not sent with Resend (§17.2; author, 2026-10-29) · mobile-critical |
| Cover | `/ra-leave/cover` | — | A request for days the RA is on leave, or has asked to be, says so and leaves Confirm unavailable: decline, so the applicant names someone else (author, 2026-11-10). Acknowledge or decline being named as cover; notification links land here (§12, §23); a Summary side card: leave days covered, days now or upcoming, requests to answer, declined (author, 2026-11-09) · mobile-critical |
| My history | `/ra-leave/history` | — | Own drafts, then applications and leave, with decision dates and remarks (§19) · responsive |
| **RA Leave, staff** | `/ra-leave/staff/` | — | — |
| Staff home | `/ra-leave/staff/` | What awaits my decision, every item, oldest first, filtered to those waiting on cover by `?cover=waiting` (recent decisions dropped with Decided, author, 2026-11-10, superseding §24's recent decisions: Records holds them); at the side, who is away today in my Precinct(s) and approved leave starting later this week, leave further ahead being on Leave records, which This week links to (§24; author, 2026-11-09, folding in Awaiting my decision and dropping the count tiles); under the cards, the page's width, a leave calendar for a month (`?month=YYYY-MM`, this month by default): the approved and pending leave of RAs in scope (open appeals left off, wherever they wait), pending named so, each a link to its Application page, blackout days named and hatched; the month on a phone too, each entry a first name in a tag rather than a link (author, 2026-11-10); on/off filter chips over it, Approved and Pending, and for a whole-Unit viewer a Wing each (`?hide=`, author, 2026-11-10); the same pages for every overseer, and a staff member who oversees no RA, or has no tick in the Leave policy's Permissions (2026-11-10), is told so and sees no leave (author, 2026-10-29) · mobile-critical | — |
| Awaiting my decision | `/ra-leave/staff/decide` | Folded into Staff home (author, 2026-11-09): an old link redirects there, its query kept. Staff home lists first approval, final approval (whoever the policy names, for the RAs in whose slots they hold a place) and appeals (the Master: while appeals are on and the Master decides them (an invited appeal may go to the usual approvers instead, Leave policy, 2026-11-10), and any already made), oldest first (§16, §24) | — |
| Application (staff; Decide until 2026-11-10) | `/ra-leave/staff/applications/{id}` | The old `…/decide/{id}` redirects here, its query kept (author, 2026-11-10). Entitlement, cover status, Precinct context; Approve or Reject with remarks in a few taps; the timeline shows earlier decisions' dates and remarks, the first approver's to the final approver and staff remarks on an appeal to the Master; read-only once decided (§13–§15); staff in the RA's slot who do not decide an appeal add remarks for the Master (§15); the blackouts its dates touch, and an appeal's days split between entitlement and extra leave (§6, §7.5; audit, 2026-10-29); the emails the viewer's actions sent, one not sent with Resend (§17.2; author, 2026-10-29); leave under way cancelled by a senior (any staff above RF whose scope holds the RA), the RA and their RF told (author, 2026-11-10) · **mobile-critical** | — |
| Decided | `/ra-leave/staff/decided` | Folded into Records (author, 2026-11-10): an RF's first approvals are their own, so the tab is dropped and an old link redirects to Records, its query kept; Records marks an application first approved by a cover in the RF's place (`1st: name`); an application's back link to Records opens the whole term, so a decision is on it | — |
| Leave records (its tab Records, 2026-11-10; Precinct, My Precinct for an RF, until 2026-11-10; Precinct leave until 2026-11-09) | `/ra-leave/staff/records` | The complete record for a period (the old Precinct address redirects here, its query kept), scoped by Assignments for the current term: an RF their Precinct(s), an RSLM their Wing (only with a tick in Permissions, none by default, 2026-11-10), those in every slot on Assignments the whole Unit (§22). The period (`?period=`: this week by default, last week, next week, these four weeks, the rest of the term, the term so far, or the whole term; author, 2026-10-29; the looking-back three 2026-11-10), or the From and To boxes beside it (`?period=custom&from=&to=`, at most two years; changing either applies the range; author, 2026-11-10), drives the page. A full-width Leave applications card (author, 2026-11-10): every application in scope whose dates touch the period, whatever its stage, the table (ID, RA, Precinct, Type, Dates, Days, Cover, Submitted, Stage, Remarks (`1st: name`, Cover away, Pending N days); the admin's Leave records' too, author, 2026-11-10), its stage On leave (approved, today in it), Approved (still to come), Taken (past), or its stage, the chips for stages the policy uses; over the table, Period, From and To in a row, a quarter each, and beside them a Name box narrowing the table, as typed and in the browser, to rows whose RA or cover matches, its typeahead the roster's RAs the viewer may see and the covers in the rows (author, 2026-11-10), then a Filters expander, closed until opened, naming what is off, with on/off chips: a status each, a cover status each (Cover confirmed, awaiting, declined, released; author, 2026-11-10) and, for a viewer over more than one Precinct, a Precinct each, then a column each but ID and RA, hidden in the browser and kept there per page (the chips `?hide=`, kept by the period form and the chips); the period and the chips a viewer chooses kept in the browser too, per page and viewer, a visit naming no filter taking the last ones back, a link naming its own (a tile, a back link) shown as it is and not kept; each group ending in Select all and Clear all, which keep the other groups as they are; choosing a period applies it, no Show period button, and every change lands at the top of the page (author, 2026-11-10); On leave and Approved together are who is away. Under it, a Summary (two thirds) per Precinct, its establishment strength and, leave being by days, the days counted (the card says how many) at full strength, one, two, and three or more RAs down (Estab., Full, −1, −2, −3), with chips for what counts an RA down on a day, Leave taken (approved, up to today), Leave approved (after today) and Leave approval pending (an appeal awaiting the Master included: once the invitation is given it counts as normal leave), and for which days, Weekdays (Mon–Fri) and Weekends (Sat–Sun) (`?uncount=`, kept by the other filter links and the period form; author, 2026-11-10), and Clashes (a third) for the period · desktop-oriented | — |
| Appeals (staff) | `/ra-leave/staff/appeals` | Every overseer but an RF, whose pages have no Appeals tab (author, 2026-11-09), while the Master decides appeals: the invitations and appeals of the RAs they oversee, read-only; staff the policy lets open appeals (slot appointments for their slots' RAs, Unit appointments, or named staff) open one here too (author, 2026-10-29) · responsive | — |
| **RA Leave, sys admins** | `/ra-leave/admin/` | — | — |
| Leave dashboard | `/ra-leave/admin/` | The leave system's set-up and where it needs attention (author, 2026-11-10): the pending tiles, each opening Records on what it counts; then three cards across, each linking where it is fixed. Set-up: Term and cycle (to Rosters), Rosters (staff by appointment, RAs, slots, Precincts; to Rosters), Policy at a glance (to Policy), Approval chain (approvers, gaps, delegates standing in; to Approval chain), Who reaches the staff pages (from Permissions), Coming up (the next blackout and public holidays; to Leave days). Needs attention: Records (pending too long, cover declined or away, clashes), Entitlements (anomalies), Roster mismatches (an RA in no slot, a slot with no RF, no one in every slot next term, a named person off the Staff roster; to Assignments). Cards about leave itself rather than the system went (Away this week, Upcoming leave, Extra leave granted, Recent corrections, Emails not sent); a failed email is listed under Records, and resent from its application's page, by its sender or a Leave admin | — |
| Leave policy | `/ra-leave/admin/policy` | Permissions (author, 2026-11-10): one table saying who may give first or final approval, open appeals, view records or reach the admin pages, each tick read from what grants it (Policy, Policy's View records or a named grant, the sys admins); a row per appointment, for what all its holders may do (its scope the RAs in its slots, or in every slot, from Assignments), and per person holding more, or named with a scope chosen as pills (All RAs, a Wing, a Precinct or a slot, a choice inside another not added and a broader one replacing those it holds). Controls are inert. Access to the staff pages follows the table (author, 2026-11-10): staff with no tick but Admin pages see no RA Leave (a delegate standing in, and the Master while deciding appeals, excepted), so RSLMs, who have View records only if it is ticked (it is not by default), see none; a named scope adds the Precincts it holds. A first approval is needed while someone has First approval, and with no one ticked none is (author, 2026-11-10: the Approvals card retired); Appeals keeps the mode and its terms. Cards in order (author, 2026-11-10): Leave types; Leave days (how days count, then public holidays and blackouts side by side); Cover and Appeals side by side; Permissions. Leave types needing an application (at least two, typically personal and official), each earned per term or per month served and capped per year or term, a term's days available only within it; blackout periods by week of a term, refused or appeal only; appeals beyond entitlement, open, by invitation or off, an invited appeal approved by the usual first and final approvers or by the usual first approver then the Master (either skipping a first approver the policy does not have; an appeal made while appeals are Open going straight to the Master), and their terms; how leave days count (every day, weekdays, or working days less public holidays); cover required or not, named or confirmed, and from whom; first approval by the RAs' slot appointments ticked in Permissions (several: whichever approves first), none needed when no one is ticked; final approval as ticked in Permissions (§6, §7, §9.1, §12, §21.1; author, 2026-10-28 and 2026-10-29) · desktop-oriented | — |
| Entitlements | `/ra-leave/admin/entitlements` | Each RA's entitlement for a term, by RA and their Neighborhood (their slots this term as the RA roster names them, or None; sorting by it groups RAs by where they are, author, 2026-11-11), worked out from the policy's rules, used and pending; adjustments with a reason, one at a time or by CSV (§21.1, §21.3) · desktop-oriented | — |
| Approval chain | `/ra-leave/admin/routing` | Approvers per Precinct, derived from Assignments and the policy (first approver from the RA's slot, final the policy's final approver, appeals the Master while they are on (or, by invitation, the usual approvers where Leave policy says so)), a Precincts table of Wing, Precinct, RAs, First approval, Final, Opens appeals (while by invitation) and Appeals final (while appeals are on, or one awaits the Master), a name chosen by role followed by its Staff-roster abbreviation and a delegate by name alone, several comma separated (author, 2026-11-10); delegates by person, each standing in for one of the slots' approvers on all their slots with optional From–To dates, first approval only; only staff holding a place in a Precinct's slots approve for it, first or final, decide or open its appeals, or stand in there (those in every slot on Assignments hold one in each), any other named role a gap; gaps flagged (§21.2; author, 2026-10-28 and 2026-10-29) · desktop-oriented | — |
| Leave records (its tab Records, as the staff's, 2026-11-10; Applications until 2026-11-10) | `/ra-leave/admin/records`, `…/{id}` | The staff Records' Leave applications card over the whole Unit (author, 2026-11-10): the same Period, From, To and Name in a row, Filters expander (Status, Cover, Precinct and Columns chips) and table (ID, RA, Precinct, Type, the leave type's Policy abbreviation (PL, OL; its full name on hover) with an Extra pill (author, 2026-11-10), Dates, Days, Cover with its status pill, Submitted, Stage, Remarks: what is out of the ordinary, `1st: name` for a first approval in the RF's place, Cover away where the cover is on leave, or has asked to be, on some of those days, and Pending N days past the days allowed), Export and Record external leave under the table; it opens on the whole term (the old Applications listed every application), as an application's back link does; the old `…/applications` addresses redirect, their query kept; the free-text Filter, Leave type and Clear controls are gone with the chips (2026-11-10). From it: correct, cancel (leave under way too, the RA and their RF told, author, 2026-11-10; approved leave cancelled keeps its record, as Cancelled, and releases its days and its cover, as withdrawn leave does, §20, §30), reassign, record external leave (§21.4); export what the filters show as CSV (§4.6); extra leave marked as such, and on an application its blackouts, an appeal's split between entitlement and extra leave (§7.5), and the RA's balance of its leave type, for correcting the record (§21.4, scenario M); an application's emails, each sent or not, one not sent with Resend (§17.2; author, 2026-10-29) · desktop-oriented | — |
| Appeals (retired from the admin pages, 2026-11-10) | `/ra-leave/admin/appeals` | Redirects to the staff Appeals as the Residential Admin sees it (`?as=Rachel Yeo` in the sample): the admin pages manage the system, and appeals are handled on the staff side (author, 2026-11-10), each inviter opening appeals as themselves for the RAs they may; no page lists every inviter or opens one on another's behalf any more | — |
| Propose an event | `/ra-events/propose` | — | Provisional · mobile-critical |
| My proposals | `/ra-events/mine` | — | Provisional · responsive |
| Review proposals | `/ra-events/review` | Provisional · responsive | — |
| Events calendar | `/ra-events/` | Provisional · responsive | Provisional · responsive |
| Events admin | `/ra-events/admin/` | Provisional: event policy · desktop-oriented | — |
| Home, Assignments, Terms, Staff roster, RA roster | `/rosters/`, `/rosters/assignments`, `/rosters/assignments/terms`, `/rosters/staff`, `/rosters/ras` | Sys admins; Assignments also sets, per term, who is in every slot, by Unit-level appointment or by name, and so oversees every RA (author, 2026-10-29) · desktop-oriented | — |
| Sys admin | `/sys-admin/` | Audit log; sys admin grants (super-admin) · desktop-oriented | — |
| About | `/about` (`?return_to=`, a path within the mount, else Home) | What the application is and its version; the account menu's last application entry · responsive | The same |

- **Two routes are not pages.** `/ra-leave/check-dates` answers Apply's
  and Request extra leave's live check of the dates keyed in, as JSON:
  the days they count, what is wrong, whether the form may be sent, and
  who is away on them, for the cover list to leave out.
  `/ra-leave/admin/policy/preview-appeals` (`?mode=`) previews every RA
  Leave page in an appeals mode, in this browser, by a cookie, and
  redirects to Leave policy; the policy's own mode clears it.
- **RA Leave by audience** (author, 2026-10-28): RAs' pages under
  `/ra-leave/`, staff's under `/ra-leave/staff/`, sys admins' under
  `/ra-leave/admin/`, each with its own home and tabs; RA Events follows the
  same shape when built. The RA roster is the Rosters and setup area's, not Leave
  admin's.
- **Configurable, not fixed** (author, 2026-10-28), on Leave policy: each
  leave type's entitlement rule and cap, blackouts, cover, and who approves
  first and finally.
- **Approver pages are mobile-critical** (author, 2026-10-26): Awaiting my
  decision and Decide must work one-handed on a phone. This raises the RA
  Leave spec's §2.5, which classed approver actions as responsive.
- **How the pages look** — device widths, the chrome, color, buttons,
  row builders, roster tables, placeholders — is `residentialapps/spec/residentialops_ui.md`.
- **Policy lives with its application** (author, 2026-10-27): leave policy
  on Leave admin, event policy on Events admin. Rosters and setup stays the
  organization's slots and the two rosters, the data every application shares.

**Support Logs** (`/supportlogs`). Access is by authorization, never by
appointment, and RAs never reach it:

| Page | Path | Reached by |
|---|---|---|
| Home | `/` | Anyone with a grant: the frontline's dashboard; otherwise the pages the viewer reaches, or straight there when there is one; a safety-flag recipient with nothing else, the flags |
| Log encounter | `/log`, `/log/saved` (the confirmation), `/log/safety` and `/log/safety/raised` (a safety concern and its confirmation) | Frontline authorization (RFs and RSLMs, by default) |
| Students | `/students/`, `/students/{id}` (the student view, for the viewer's own students, those shared with them and their teams'), `…/share` and `…/refer` (Share past records; Flag for formal assignment), `…/records.csv` and `…/records-template.csv` (Your records' encounters) | Frontline, with a filter of All, Plans, Following or Teams; Your records, encounters and plans, at the page's end on a phone (beside Find on a wider screen while locked), locked until its holder confirms |
| A safety flag | `/flags/{id}` | Its raiser, and safety-flag recipients; the flags list on Home and Students Overview, with the unacknowledged count on that tab |
| A plan | `/plans/{id}`, and `/plans/records.csv` and `/plans/records-template.csv` (Your records' plans, downloaded from Students) | Frontline, their own and those shared with them, read-only, from Students, a student's page or Home; a formal plan, any, for senior identifiable and, read-only, Other Staff identifiable view; a follow-up only for its owner and those it is shared with |
| Students Overview (paths, author, 2026-11-08) | `/oversight-students/`, `…/{id}` (a student's history across staff; not found for a student the working Unit's records do not name) | Senior identifiable (the Master and the admin, by default), who alone open a history (the staff with records, each with Request a share), the audit, who holds access (read-only) or records across staff (upload tagged to a staff member, download staff and student pairs and plans by staff, student and term, delete purged records by staff, or only a student's), locked until confirmed; Other Staff with view, read-only: students across staff (who supports whom is on Staff Overview), metadata only, students named for identifiable view and counts only for aggregate; safety-flag recipients' flags list here, Formal plans for identifiable viewers, and the students flagged for formal assignment for senior staff |
| Staff Overview | `/oversight-staff/` (`?term=`, the current term by default, or `all`), `…/audit` (the support-activity audit), `…/records` with `…/records.csv` and `…/records-template.csv` (records across staff), `…/access` (who holds each grant, read-only), each returning to it; every one the working Unit's alone (§3.7) | Senior staff and Other Staff view, beside Students Overview (author, 2026-11-08): Who supports whom at the page's full width, then senior staff's who holds access (an expander, closed), support-activity audit and records across staff; senior staff alone see each staff member's workload for the term, assigned and own |
| Working Unit | `/unit` (`?name=`, `&back=`) | Anyone holding Support Logs grants in more than one Unit, from the switcher's Unit group: sets this browser's working Unit and returns to the page (Unit-scoping rung 3, 2026-11-08); an unknown Unit clears it, a return path off the application, Easy Auth's `/.auth/…` included, goes Home |
| Who can see what | `/who-can-see-what` | Anyone signed in to Support Logs, grant or none: the staff explainer of the confidentiality rules, linked from the account menu wherever it has other entries and from the notice on every page that names students |
| About | `/about` (`?return_to=`, a path within the mount, else Home) | Anyone signed in to Support Logs, grant or none: what it is and its version; the account menu's last application entry |
| Consultation check | `/consultation/`, `…/check` (a check's result) | Consultation check: a purpose and a list of emails in; each student's state (*No consultation indicated*, *Consultation suggested*, *Consultation required*), its named reasons and whom to consult out, never notes or a score |
| Sys admin | `/sys-admin/` (Access), `…/configuration`, `…/audit` | Support Logs sys admins: access over the Staff roster, configuration, the administrative audit log, purged records' counts and each senior's count of identifiable reads, a warning when no one holds Senior identifiable, with no support content or support-activity audit; the super-admin, for the same and to grant Support Logs sys admin |

The main area's tabs follow the viewer's grants (Log and Students for
the frontline, plans a filter on Students since 2026-11-07; Students Overview and Staff Overview; Consultation check), in RA Leave's RA layout
with no bottom bar; Home is a tab only where it is a page of its own, not
where it would redirect; Sys admin is an area of its own (segment 1D,
author, 2026-10-29). A detail page (a student, a plan, a safety flag) is
built with its rung, after its list. A linked viewer at a page their
grants do not reach gets the `403` page too. Placeholders until wired
(1D item 1).

Each application also has:

- **a home** at its bare mount. Residential Operations' is the landing
  (page map above), choosing an application the viewer reaches; Support
  Logs' lists the pages the viewer reaches, or redirects when there is
  exactly one;
- **the not-registered page** (`residentialapps/docs/residentialapps_identity.md`),
  for a signed-in person Residential cannot link.

A linked viewer who reaches none of an application's pages gets a `403`
page saying so, never an empty home.

**Plans** (author, 2026-10-26) are check-in plans for a student under
support: assigned, often offline by counselling and recorded as a formal
assignment (spec §7, source *Counselling*), or set up by the staff member
themselves (§10.1). A plan may be for a student who already has
encounter-log entries.

## Health

- `GET /health` inside each mount returns `200` with `{"status": "ok"}`,
  as RRW's does. Its route name is `residentialops_health` or
  `supportlogs_health` (below).
- **Every route name carries its application's prefix**, `residentialops_`
  or `supportlogs_`. Inside a mount, `url_for` resolves a name through the
  host's router first, and the host's mounts carry no name, so the first
  mount with a matching route wins: an unprefixed `health` in either
  application would resolve to `/reviewrobin/health`. The mounted tests
  resolve each application's health name from inside its own mount and
  check it lands there.
- Health needs no identity and no database. A deployment excludes both paths
  from sign-in, as it does RRW's.
- Neither application serves `/docs`, `/redoc` or `/openapi.json`
  (`docs_url`, `redoc_url` and `openapi_url` are `None`). Neither is an
  API, and a schema page would list routes to anyone signed out.

## Running alone

Every combination starts and answers both health paths it mounts (ruling 5):

| `CORDWARE_APPS` | Mounts |
|---|---|
| `residentialops` | Residential Operations alone; `/` lists it |
| `supportlogs` | Support Logs alone; `/` lists it |
| `residentialops,supportlogs` | Both; `/` lists both |
| unset | RRW, Apply Desk, both and Cordware Utilities; `/` lists all five |

A bare mount path answered `404` in 1A. Residential Operations' landing
(`/residentialops/`) now answers as its placeholders do, behind the
preview gate; so does Support Logs' Home (`/supportlogs/`, segment 1D).

### The preview gate

While the screens are placeholders on sample data (author, 2026-10-31),
every placeholder router depends on `placeholders_previewers_only`
(`residentialapps/web/pages.py`), except RA Leave's RA pages and the
landing, which take `ra_pages_previewers` (RA previewers, below). A local run (`APP_ENV=local`) answers
anyone. Deployed, a placeholder answers only a **previewer**: the
platform super-admin, or an account whose mail, sign-in name (UPN) or
address the preview list names, compared folded; anyone else, signed in
or not, gets `404`. `/health` is never gated. The host's landing page
shows each application's card to whoever its home admits, by
`landing_shows_residentialops` and `landing_shows_supportlogs` in the
same module (author, 2026-12-07).

- **The list** is `residential_preview.md`, beside the `residentialapps/`
  package. A deployment's build puts it there; the file names real people,
  so it is never committed to this repository (`.gitignore` keeps a local
  copy out), and the deployment keeps it.
- **Its format:** Markdown; a top-level list item (`-`, `*` or `+` at
  the left margin) whose first word is an address names that address.
  Indented lines are never read, so a nested item or an indented example
  names nobody. The word may be
  backticked or in angle brackets, and trailing `.,;:` is dropped; what
  is left must be one plain address (a Markdown link is not). The rest
  of the item, and every other line, is free prose. HTML comments and
  fenced code blocks are not read, so commenting an entry out removes it.
- **RA previewers** (author, 2026-11-09): addresses in the RA
  previewers section reach only RA Leave's RA pages and the landing,
  which shows them the sample RA's view with no viewer to switch to;
  every other page, and Support Logs, is `404`. An address also named
  outside the section is a full previewer. The section **fails safe**:
  any line that is not a list item and says "RA previewer(s)", however
  marked up (`## RA previewers`, `**RA previewers:**`, an underlined
  heading, prose), starts it, and only a `#` heading that does not say
  it ends it, so a heading written differently can only narrow access.
  In the section a line at the margin may also be a distribution list
  as a mail client copies it, `Name <a@b.edu>; Name <c@d.edu>`: when the
  whole line is names and angle-bracketed addresses, separated by `;` or
  `,` (one person alone as `Name <a@b.edu>;`), and no name holds a colon,
  each address names it, so the list is pasted as it is; any other line,
  `Contact: <a@b.edu>` included, stays free prose.
- **Staff previewers** (author, 2026-11-09): under a `#` heading that
  says "Staff previewer(s)", a distribution line pasted the same way names
  full previewers; any other `#` heading ends the section. Outside these
  two sections a pasted line names nobody, so a misspelt heading leaves
  its list unread rather than wider. List items name full previewers
  anywhere outside the RA section, as before.
- **A file that cannot be read** names nobody, as no file does, and is
  logged; the count of addresses read is logged at the first request.
- **Read once per process**, so a change to the list ships with a
  deployment. No file names nobody.
- **Retired** when the rosters gate the screens (1B items 3–5).

A host whose deployment does not carry `residentialapps/` must name its
applications in `CORDWARE_APPS`: unset, the host loads every factory and
fails to start on the missing package (`host.app_startup_failed`).

## Logging and lifespan

- Each application logs under named loggers below its prefix
  (`logging.getLogger("residentialapps.residentialops.…")`), never configures the
  root logger, and is stamped `residentialops` or `supportlogs` by the
  host's `ApplicationFilter`. The prefixes do not nest, so a record is
  never stamped with the wrong one (ruling 6).
- **Residential stamps its own shared code** (not built; 1B and later). Code both applications use
  (`residentialapps.core` and `residentialapps.web`, from 1B) logs under
  `residentialapps.core…` or `residentialapps.web…`, which no registry
  prefix covers, so the host alone would stamp it `cordware`. Instead it
  logs through Residential's own `get_logger`, which stamps `application`
  on each record with the application serving the request
  (`residentialops` or `supportlogs`, set per request by each
  application), or `residentialapps` outside a request. The host's filter
  keeps a stamp a record already carries (`cordware/spec/host.md`
  "Logging"), so this needs no change to the host.
  **Until it lands**, `residentialapps.web` already logs two lines (the
  preview list's unreadable warning and its address count,
  `residentialapps/web/pages.py`), and the host stamps both `cordware`.
- Neither application has a lifespan in 1A. When one does, every state key
  it yields starts `residentialops_` or `supportlogs_`, so the host's
  duplicate-key check can never trip between them (ruling 6).

## URLs

Each application emits its paths under its mount the way RRW does
(`spec/architecture.md` "URL emission"), through Residential's own helper,
`residentialapps/web/urls.py`, since Residential may not import RRW's:

- a template writes `url('/…')` for a path inside the application and
  `host_url('/')` for the host's landing page;
- comparisons read `is_here()`.

`residentialapps/tests/test_pages.py` holds both checks, the leak rule
over every template in the package and Residential Operations' GET crawl,
and `residentialapps/tests/test_supportlogs.py` Support Logs' crawl: the
leak rule fails on a template link written out without a helper, and a
crawl fails on a page that emits a path outside its mount (other than `/`, a
fragment or Easy Auth's `/.auth/`). The JSON health body emits no URL.
