# residentialapps/

Residential Apps: one package, mounted under Cordware as two applications, **Residential Operations** at `/residentialops` and **Support Logs** at `/supportlogs` (author, 2026-10-25). Both mount and answer `/health`. Behind them are placeholder screens on sample data, with no database yet: Residential Operations' landing, rosters, access and RA Leave screens and the Support Logs screens (segments 1B to 1D). Deployed, the preview gate (`web/pages.py`) lets only the accounts in its preview list and the platform super-admin open them. Open work, rulings and what Residential depends on are in `guide/todo_master.md`.

| Path | Holds |
|---|---|
| `residentialops/` | Residential Operations: its factory (`main.py`, `create_app`) and routes |
| `supportlogs/` | Support Logs: its factory and routes |
| `tests/` | Residential's tests, including the mounted ones through its own host harness (`tests/_host.py`) |
| `docs/graph_learnings.md` | Microsoft Graph as RRW and Utilities found it on the institutional host: reuse the host's client, sign-in name vs mail and aliases, token renewal, who can send email, and the limits to design around (learning notes, 2026-11-01) |
| `docs/ra_leave_management_functional_spec_v0.4.md` | RA Leave functional spec (Residential Operations): a frozen baseline, superseded by `spec/applications.md`'s page map |
| `docs/resident_support_log_functional_spec_v0.3.md` | Support Logs functional spec: a frozen baseline, superseded by `spec/applications.md` ("Support Logs") and `spec/supportlogs_ui.md` where they differ |
| `docs/residentialapps_email_identity_matching.md` | Email aliases and institutional identity matching: the email is a provisional hint, the Entra tenant/object ID the account key; exact trusted UPN and primary-email matching only, administrator correction otherwise (design note, 2026-10-30) |
| `docs/residentialapps_identity.md` | Identity and roster linking: permanent `person_id`, Entra binding at first matching sign-in, the not-registered response (adopted 2026-10-26) |
| `docs/residentialapps_roles.md` | Roles in both applications, read across from RRW's super-admin, admin and operator (ruled) |
| `docs/archive/residentialapps_roster_structure.md` | **Retired 2026-11-20, superseded by the 2026-10-27 units ruling**: rosters, appointments and residential geography in the vocabulary before Unit-defined levels and slots. Design history; the contract is `spec/applications.md`. |
| `docs/archive/nuscr-res-apps/README.md` | **Retired 2026-12-18, superseded design history**: nine design documents from `philoyhc/nuscr-res-apps` at `96eef85`, the earlier standalone start on this platform (one database, four schemas), kept for reasoning found nowhere else: append-only audit and ledger by grant, the derived leave balance, correlation IDs, what may enter the shared core. Its README lists the files and what was since reversed. |
| `docs/sample_data/README.md` | Mock data for browser tests: Example College's 30 Neighborhoods (the author's breakdown), its terms, Staff and RA rosters and Assignments CSVs (clean and error cases), and fake sign-in scenarios, each with its expected outcome |
| `docs/support_logs_confidentiality.md` | Support Logs' confidentiality model for the staff who use it: own records, sharing, teams, handovers, what senior and other staff see, the audit (agreed 2026-11-07) |
| `docs/support_logs_ui_spec_v0.1.md` | Support Logs UI spec (draft): RF / RSLM phone screens on RRW's design system; a frozen baseline, superseded by `spec/supportlogs_ui.md` |
| `spec/applications.md` | The two applications as the host sees them: registry entries, factories, health, running alone, logging and lifespan |
| `spec/architecture.md` | Package layout, import boundaries, packaging, tests and the `residential` CI lane |
| `spec/residentialops_ui.md` | Residential Operations' UI conventions: widths, chrome, color, buttons, row builders, roster tables, placeholders, accessibility |
| `spec/supportlogs_ui.md` | Support Logs' UI conventions: devices, chrome and tabs by grant, color and safety, controls, lists and tables, what the screens say about privacy, sample data |
| `guide/archive/segment_1A_package_and_mounts.md` | Segment 1A, closed 2026-10-26 (`#3274`→`#3281`): the package, both mounts with health paths, and the `residential` CI lane. **Read `Status`** for the restructures and what the reads caught |
| `guide/segment_1B_rosters_and_organization.md` | Segment 1B plan: the shared core's admin screens scaffolded, then databases, identity, organization and rosters wired to them (paused after item 1 for RA Leave's screens, ruling 13) |
| `guide/segment_1C_ra_leave.md` | Segment 1C plan: RA Leave's screens, phone first, settling Residential's UX conventions (item 1, built and approved 2026-10-29); then wired on 1B's core (items 2–5) |
| `guide/1B_browser_checks.md` | Segment 1B item 1's browser walkthrough: the landing, Rosters and setup, a person's page and Sys admin, step by step; deleted when the screens are approved |
| `guide/segment_1D_support_logs.md` | Segment 1D plan: Support Logs' screens on placeholders, phone first for the frontline, as RA Leave's were; then wired on the shared core |
| `guide/1D_unit_scoping.md` | Segment 1D: the plan for scoping Support Logs by Residential Unit (opened and closed 2026-11-08, #3731→#3735) |
| `guide/1D_browser_checks.md` | Segment 1D item 1's browser walkthrough: every Support Logs screen, step by step, with the PowerShell fake-auth commands; deleted when item 1 closes |
| `guide/1D_sharing_screens.md` | Segment 1D: the plan to bring Support Logs' screens in line with the sharing model, rung by rung (opened 2026-11-07) |
| `guide/1D_sharing_model.md` | Segment 1D: who sees whose records, decided 2026-11-07: shared past records and shares at logging, agreed to by the receiver; teams for a student, with Students' Teams filter; handovers |
| `guide/1D_refinements.md` | Segment 1D item 1's rungs 11–12, from the author's browser check of 2026-11-06: the sample viewers cut to the roles in practice, Home's Log encounter button gone, Log's favorites, durations and types |
| `guide/things_to_check_in_browser.md` | **Browser checks owed**: the walkthroughs still owed (1B, 1D) and any smaller check, as Review Robin's and Apply Desk's registers (2026-11-22) |
| `guide/fake_ids.md` | Every command the browser walkthroughs need: copy-and-paste PowerShell blocks that run Residential Apps locally as each sample viewer, the sample-viewer tables, and the browser settings |
| `guide/todo_master.md` | Rulings, dependencies, open decisions and pending revisions |
| `guide/archive/findings_2026-12-23.md` | **Archived 2026-12-24, every row struck (#4519, #4521).** Findings from RRW's corpus sweep and codebase assessment of 2026-12-23 |
| `guide/archive/findings_2026-11-20.md` | **Archived 2026-11-21, every row struck (#4079, #4084, #4090).** Residential's findings from RRW's corpus sweep and codebase assessment of 2026-11-20 (the first to read the packages' prose): 11 rows, the page map, frozen drafts still leaned on, and docs that predate the units ruling |

Shared UX guidance for every Cordware application is `cordware/docs/cordware_mobile_to_desktop.md`.
