# Segment U8 — Utilities: the admin page and per-tool grants

**Opened:** 2026-12-07 · **Theme:** the super-admin grants Utilities tools to named people, from an Admin page reached through the account menu · **Related:** `utilityapps/docs/handoff_utilities_access_v0.1.md` (the brief), `utilityapps/guide/archive/segment_U7_chrome_and_landing.md` (the bar and the index this builds on), `utilityapps/guide/segment_U6_calibrator.md` (its first grantable tool), `cordware/spec/identity.md` ("Matching a person"), `applydesk/templates/applydesk/admin/operators.html` (the nearest analogue)

## Opportunity

Every Utilities tool answers the platform super-admin alone
(`utilityapps/access.py`, `require_super_admin` on each tool's router). The
author wants team members to test tools, the Calibrator first, without
making them super-admins (brief §1–§2). U7 left the index showing "No
tools have been given to you yet." to anyone else; nothing can give them
one.

## Decision

**An Admin page at `/utilities/admin`, super-admin only, reached from
the account menu's *Admin* entry** (author, 2026-12-07: "as with the other
apps"; `cordware/spec/header_chrome.md` §4), with two cards as the brief
asks (§2): **Add user** (directory search with typeahead, comma-separated
addresses, pills, *Add user*) and **Users** (Name, Email, one checkbox per
grantable tool, *Delete*).

- **Grants live in Utilities' own database**: `utility_users` and
  `utility_grants`, one migration (brief §4.4). A person is bound by tenant
  and Entra object ID, never by an address (`cordware/spec/identity.md`).
- **One gate per tool**, `require_tool("<key>")`, in place of
  `require_super_admin` on each tool's router: the super-admin passes with
  no database read; a listed user passes for a granted tool; anyone else
  gets `403` (brief §4.3). The admin page keeps `require_super_admin`.
- **The registry is U7's `utilityapps/tools.py`**, gaining a stable `key`
  and `grantable`; a test fails when a gated router and the registry
  disagree (brief §4.1).
- **The index shows a listed user their granted tools** (U7's
  `tools_for`), never naming the others.

**Rejected:** grants in the host's settings or Key Vault, as the
super-admin list is: every change would be a deployment. Apply Desk's
admit list as a shared store: packages may not import one another
(`utilityapps/spec/utilities.md` "Import boundaries").

## Semantics

The brief's §4.2 access matrix, §4.4 storage and §4.5 requests are the
contract until the spec is written, as amended by the answers to the
open questions below. Boundaries the build must hold: a grant for a key
no longer in the registry is ignored; every write is idempotent (set a
set grant, delete a deleted user); the super-admin is never refused, even
with the database down; directory text reaches the page by
`textContent` only.

## Judgment calls — decided

- **The registry is U7's module**, extended, not a second one
  (2026-12-07).

## Blast radius (measured)

Taken 2026-12-07 at `f20154323`.

| What | Count | Command |
|---|---|---|
| `require_super_admin` uses outside tests | 11 in 6 files | `grep -rn require_super_admin utilityapps --include=*.py \| grep -v tests \| wc -l` |
| Test files assuming super-admin-only access | 18 | `grep -rln "require_super_admin\|fake_auth_super_admin" utilityapps/tests \| wc -l` |
| Utilities migrations | 3 | `ls utilityapps/alembic/versions \| wc -l` |
| Utilities tables | 3 | `grep -n __tablename__ utilityapps/models.py` |

## PR ladder

1. **Plan** (this PR). Prose only.
2. **Storage:** the two models, the migration, a service for add, bind,
   grant, revoke and delete, with tests (migration round trip as
   `utilityapps/tests/test_utilityapps_db.py`). No routes.
3. **Admin page, scaffold:** `GET /admin`, the account menu's *Admin*
   entry for the super-admin, both cards as static markup with real copy
   and inert controls. The author checks it in a browser.
4. **Admin page, wired:** directory search, pills, *Add user*, grant
   checkboxes, *Delete* with an in-page confirmation, the write header;
   a browser test as `utilityapps/tests/test_mail_poc_browser.py`.
5. **The gate:** `require_tool` on every tool, the index by grants, the
   registry-and-router test, the forbidden page's wording. **Last build
   rung: the cumulative `diff-reviewer` read** from rung 2's base.
6. **Close.**

## Definition of done

- A listed user with one tool ticked sees and reaches that tool alone; a
  deleted user is refused on the next request; the super-admin is never
  refused (tests, brief §7).
- `## Doc impact` section present and current
- `python3 tools/close_check.py U8` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

Answered by the author on 2026-12-07; the brief's numbers.

- ~~**Where Admin is reached**~~ — the account menu (author, 2026-12-07).
- ~~**Q1. Which tools get a checkbox**~~ — all but the Interop and Mail
  proofs of concept (author, 2026-12-07).
- ~~**Q2. The index for someone not listed**~~ — a listed user with no
  tools keeps U7's "No tools have been given to you yet."; anyone not
  listed gets `403` (author).
- ~~**Q3. An address the directory does not know**~~ — refused, naming
  the address: the list holds only real directory accounts (author).
- ~~**Q4. Checkboxes save at once**~~ — yes (author).
- ~~**Q5. The forbidden page**~~ — bare (author).
- ~~**Q6. A record of changes**~~ — structured log events, with the
  Users table as the current list of who holds what; no audit table
  (author).
- ~~**Q7. Super-admins in the table**~~ — hidden (author).
- **Graph for a granted user** (brief §5): what the checker and the
  admin search do when the directory refuses an ordinary account's
  token. Found at rung 4; the plan says what they see.

## Out of scope

The brief's §6: roles beyond super-admin and listed user, groups, expiry,
self-service requests, other applications' access. The Calibrator (U6).
Cordware's import rules and the release's migration: in Cordware, at the
author's word.

## Doc impact

- `utilityapps/spec/utilities.md` — "Pages" (every tool's "Reached by", the index by grants, the Admin page), an access section, the database's tables and migration.
- `utilityapps/spec/email_check.md` — "Access": the tool's gate.
- `cordware/spec/header_chrome.md` — §4 and §8: Utilities' account menu gains *Admin*.
- `utilityapps/README.md` — the path table and the access paragraph.
