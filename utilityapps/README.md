# Cordware Utilities

**Cordware Utilities** (package `utilityapps/`, mounted at `/utilities`):
small, general-purpose institutional tools that belong to neither Review
Robin nor Residential Apps. Its first tool, the Email Address Checker, is
built (segment U1, closed 2026-10-30). Production carries its runtime code
from 2026-10-30: Cordware's import rules split `utilityapps/` and import
everything but its prose and tests. The import of 2026-10-31 brought the
favicon below. `/utilities/health` is excluded from
sign-in. Its first release is Cordware's interim one (2026-10-31): the host
and Utilities alone, deployed without migrations, with Review Robin off until
the full release deploy can migrate its database. The real-tenant smoke test
ran at that release and passed (Cordware's private records): a mail
address, a sign-in name and an unknown address came back `OK`,
`USE_PRIMARY` and `NOT_FOUND`, and a past class list of student addresses
classified the same way.

**Identity** (author, 2026-10-30): the name **Cordware Utilities**, mounted at
`/utilities`. Its accent is **amber `#b45309`**; white on it is about 5:1.
It is distinct from Cordware's black, Review Robin's blue, Residential
Operations' fuchsia and Support Logs' teal. The favicon is a white wrench on
a 32×32 amber rounded square, `rx` 7: Lucide's "wrench", mirrored, filled and
scaled 1.75, its head at top-left and its handle running off the bottom-right
like RRW's robin (author, 2026-11-01; the 2026-10-30 outline wrench before
it), inline in `templates/utilities/base.html`.

Rejected:
- Cordware's black cord, which would have made the tab identical to the
  landing page's (2026-10-30; the host's icon has since become a knot).
- The cord on a colored tile, which is unreadable at 16 px.

Amber can read as "warning", so alerts use the status token `--warn`, never
the accent.

**Graph, 2026-10-30 and 2026-10-31** (Cordware's private progress report):
with a user's delegated token, a lookup by UPN works and a lookup by mail
needs `$filter=mail eq '…'`. From 2026-10-31 the checker's combined query
runs from application code in production, for staff and student accounts.
This is the checker spec's Phase 0, done but for two cases not yet
exercised: a secondary alias, and the sign-in-again message once the
token's hour is up.

| Path | What it is |
|---|---|
| `main.py`, `routes_*.py`, `web.py`, `templates/` | The application: factory, routes, mount-aware URLs and templates |
| `email_check/` | The Email Address Checker: `csvio.py` (CSV in and out), `check.py` (lookup and classification), `routes.py` (the pages) |
| `calibrator/` | The Calibrator (segment U6): `fileio.py` (the two-row file in and out), `engine.py` (the calibration, after `docs/calibration_reference.py.txt`), `view.py` (what the page shows), `routes.py` (the pages, at `/calibrator/`); its page is `templates/calibrator/page.html` |
| `db.py`, `models.py`, `alembic.ini`, `alembic/` | Utilities' own database, `utilityapps` (segment U4): engine and session from `UTILITYAPPS_DATABASE_URL`, its tables, and its migration history (`alembic -c utilityapps/alembic.ini upgrade head`) |
| `photo_poc/` | The photo upload proof of concept (segment U4): `service.py` decodes an upload, applies its orientation, checks the 4:5 crop, and keeps a metadata-free 480 × 600 JPEG; `routes.py` serves the page at `/photo-poc/`, saves, reads back and deletes |
| `mail_poc/`, `diaglog.py` | The scheduled mail proof of concept (segment U5): `service.py` checks *Compose* and queues a row per send time, `clock.py` sends due rows with the host's app-only mailer, `routes.py` serves the page at `/mail-poc/`; `diaglog.py` is the one writer of the shared diagnostics log, `diagnostic_events` |
| `access.py`, `grants.py`, `tools.py`, `admin/` | Who may use which tool (segment U8): `tools.py` is the registry (each tool's stable `key`, whether it is grantable); `access.py` the gates (`require_tool`, `require_super_admin`) and the index's `viewer_tools`; `grants.py` the people and grants in `utility_users` and `utility_grants`; `admin/routes.py` the super-admin's Admin page at `/utilities/admin`, reached from the account menu |
| `tests/` | Utilities' tests; they build the host |
| `spec/utilities.md` | The application's contract: mount, health, index, access, the Admin page, import boundaries |
| `spec/calibrator.md` | The Calibrator's contract: access, routes, the file, the engine's rules, the page, tweaks, export and limits |
| `docs/email_address_checker_functional_spec_v0.1.md` | Email Address Checker, functional spec v0.1 (2026-10-30), a frozen baseline: the checker is built, and `spec/email_check.md` is its contract: CSV in, CSV out, each address checked against the directory for its primary email and duplicated accounts; read-only, super-admin only |
| `docs/cordware_telegram_test_handover_v0.2.md` | Telegram Test, implementation handover v0.2 (proposed, 2026-11-10): the second Utilities tool at `/utilities/telegramtest`, linking a signed-in user's Telegram chat and sending them a test notification with a Cordware link; open decisions on access, storage and the webhook's auth exemption |
| `docs/cordware_telegram_test_handover_v0.2_review.md` | Review of the Telegram Test handover (2026-11-11): link by polling rather than webhook for v1, ask for egress and approval first, keep the link in memory, super-admin only, and a suggested segment U3 ladder |
| `docs/cordware_telegram_egress_probe_handover_v0.1.md` | Telegram outbound connectivity probe, implementation handover v0.1 (2026-11-11), a frozen baseline: the probe is built (`diagnostics/`), and `spec/utilities.md` is its contract: a super-admin-only, on-demand diagnostic that checks from inside the running App Service whether `api.telegram.org:443` is reachable, before any Telegram Test build or egress request |
| `docs/handoff_calibration_utility_v0.1.md` | Calibration utility, handoff brief v0.1 (2026-12-07), from the author's planning session: the author's rulings D1–D13, the file contract, the engine's rules for unequal weights, the screen, and open questions Q1–Q6. Built as segment U6 (closed 2026-12-07) |
| `docs/calibration_reference.py.txt` | The calibration engine of record that travels with that brief, kept verbatim. It is Python stored as text, so the lint gates skip it. Run it with `python3 -I utilityapps/docs/calibration_reference.py.txt` to run its self-check |
| `docs/handoff_utilities_access_v0.1.md` | Utilities index and access, handoff brief v0.1 (2026-12-07): every tool on the index, and a `/utilities/admin` page where the super-admin grants tools to named people. Built as segment U8 (closed 2026-12-07) |
| `guide/U1_browser_checks.md` | Segment U1's browser walkthrough: the index and a check end to end against the fake directory, with the PowerShell block that runs it; still owed though U1 has closed; deleted once walked |
| `guide/findings_2026-12-23.md` | **Open findings** from RRW's corpus sweep and codebase assessment of 2026-12-23: 16 rows, one done; a fix strikes its row |
| `guide/things_to_check_in_browser.md` | Browser checks owed on Utilities' pages, the walkthrough above among them; ticked by the author and deleted section by section |
| `guide/archive/findings_2026-11-20.md` | **Archived 2026-11-21, every row struck (#4090).** Utilities' findings from RRW's corpus sweep and codebase assessment of 2026-11-20 (the first to read the packages' prose): 3 rows, two formatting slips and two stale "(proposed)" labels |
| `guide/archive/segment_U1_email_checker.md` | Segment U1, closed 2026-10-30 (`#3406`→`#3411` and the close): the package and mount, the checker on a fake directory, and the shared Graph helper in `cordware/`. **Read `Status`** for the divergences and what the reads caught |
| `guide/archive/segment_U2_check_progress.md` | Segment U2, opened and closed 2026-10-31 (`#3420`, `#3421` and the close): the preview reads in the order its numbers add up, and *Check addresses* counts down as addresses are checked |
| `guide/archive/segment_U4_photo_poc.md` | Segment U4, closed 2026-11-13 (`#3822`→`#3826`, its iterations and the close): a photo upload proof of concept, cropped to a fixed 4:5 window with zoom and rotate, re-encoded by the server and kept in Utilities' own database `utilityapps`, with no Blob storage. Its Cordware rung is cordware#212, held for the import. **Read `Status`** for what the reads caught |
| `guide/archive/segment_U5_scheduled_mail_poc.md` | Segment U5, closed 2026-12-04: a scheduled mail proof of concept at `/mail-poc/`, sending as the notifications mailbox to picked addressees at set times with an app-only token, logging each step to a table read back on the page, and proving the grant reaches that mailbox only. Its Cordware-side rung (exercising it on Azure) follows the import |
| `guide/archive/segment_U7_chrome_and_landing.md` | Segment U7, closed 2026-12-07 (`#4411`→`#4414` and the close): Cordware's top bar on every Utilities page, built from Apply Desk's in amber, at the bar's margins; the index as four-across tool cards from `tools.py`, every tool for the super-admin and an empty state for anyone else. The name-breakpoint flag in its `Status` was settled at 960 px everywhere (author, 2026-12-07) |
| `guide/archive/segment_U8_admin_and_grants.md` | Segment U8, closed 2026-12-07 (`#4417`→`#4421` and the close): the Admin page at `/utilities/admin`, reached from the account menu, where the super-admin adds directory-confirmed people and ticks the tools each may use; one gate per tool; the index by grants; the Photo proof of concept scoped per owner. **Read `Status`** for the reads and the divergences from the brief |
| `guide/archive/segment_U6_calibrator.md` | Segment U6, closed 2026-12-07 (`#4410`, `#4424`→`#4432` and the close): the Calibrator at `/utilities/calibrator/`, which calibrates one cohort's marks from an uploaded file, live, with hand tweaks and an export; the engine ports the reference of record. **Read `Status`** for the reads, the author's rulings beyond the brief, and Excel agreement left unproven |
