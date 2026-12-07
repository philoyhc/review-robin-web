# Handoff: Utilities index and access

**For:** Claude Code, working in `philoyhc/review-robin-web` (package `utilityapps/`)
**From:** planning session with the author, 7 December 2026
**Read at:** RRW `e0d60f3` (2026-12-07)

This is a brief, not a segment plan. Write the segment plan from it in the usual
form (`guide/segment_plan_template.md`), measure the blast radius yourself, and
take the open questions at the end to the author before the first build rung.

It is separate from `handoff_calibration_utility.md` and can land before or
after it. Section 8 says how the two meet.

## 1. What is wrong today

- Every Utilities tool answers the platform super-admin alone
  (`utilityapps/access.py`, `require_super_admin`, a dependency on each tool's
  router). The author wants team members to test tools, the coming calibration
  tool first, without making them super-admins.
- The index at `/utilities/` lists one tool, the Email Address Checker
  (`templates/utilities/index.html`). Four more exist and are reachable only by
  typing their paths: the Telegram egress probe, the Interop proof of concept,
  the Photo proof of concept and the Mail proof of concept
  (`utilityapps/spec/utilities.md`, "Pages").
- The index checks no identity at all: anyone Easy Auth lets in can open it
  (`routes_home.py`).

## 2. What the author asked for

1. **The index shows all the utilities.** `/utilities/` lists every tool, not
   only the Email Address Checker.
2. **A new admin page at `/utilities/admin`** that manages who may use
   Utilities.
   - **Top: an "Add user" card.** A box that searches the directory (Graph) by
     name or email, with typeahead. It also takes comma-separated addresses.
     Each person found or selected becomes a pill, as in Apply Desk. An "Add
     user" button adds them.
   - **Bottom: a "Users" card.** A table with one row per user. Columns: Name,
     Email, then one checkbox per utility, and a Delete button at the end of
     the row.
3. **What a user can reach.** Anyone added can at least open `/utilities/`.
   Which tools they can see and use depends on the checkboxes in their row.

## 3. What exists to build on

All read at the commit above.

- **Directory search.** `cordware/graph.py`: `Directory.search_users(prefix)`
  returns up to ten `DirectoryUser` (`id`, `display_name`, `mail`,
  `user_principal_name`) whose name, surname, mail or sign-in name starts with
  the prefix. `directory_for(request)` gives the real directory with the
  signed-in user's delegated token, or the fake one under fake auth.
- **A search endpoint already in Utilities.** `GET /mail-poc/people`
  (`mail_poc/routes.py`): trims the query, needs two characters, runs the
  search in a thread pool, and turns a `GraphError` into a plain message. Reuse
  its shape. Do not call the Mail proof of concept's route from the admin page:
  give the admin page its own, or move the shared part into one helper.
- **Pills and typeahead already in Utilities.** `templates/mail_poc/page.html`
  has the addressee box: pills with a remove button, a suggestion list with
  keyboard handling, typed entries that become pills, Backspace removing the
  last pill. The styles (`.pills`, `.pill`, `.pill-x`, `.suggest`) are already
  in `templates/utilities/base.html`. This is the nearest thing to copy.
- **Apply Desk's analogue.** The Admin page's operator list
  (`applydesk/templates/applydesk/admin/operators.html`, `applydesk/allowlist.py`,
  `applydesk/operators.py`): search, Admit, Revoke, with guards. Its people
  lists script is `applydesk/templates/applydesk/operator/_people_list_js.html`.
- **How a person is matched.** `cordware/spec/identity.md`, "Matching a
  person": match on the Entra object ID (`Identity.principal_id`), never on an
  email or sign-in name written in a list. Apply Desk's `people.py` is the
  worked model: a person is bound by tenant and object ID; someone known only
  by an address waits as pending and is bound at first sign-in; after binding,
  email and name are snapshots only.
- **Utilities' own database.** `utilityapps/db.py`, `models.py`,
  `alembic/` (version table `utilityapps_alembic_version`). The factory and
  `/health` never open it; keep that true.
- **Writes.** The Mail proof of concept guards its posts with a custom header
  (`WRITE_HEADER`) on top of the host's `SameSite=Lax` cookie
  (`docs/security_posture.md`, "CSRF posture").
- **The 403 page.** `main.py` turns a `403` into `utilities/forbidden.html`.

## 4. Proposed design

Nothing in this section is the author's ruling unless section 2 says it. It is
my reading of how to meet section 2 with what exists. Challenge it in the plan.

### 4.1 One registry of tools

Today the list of tools lives in three places: the routers included in
`main.py`, the index template, and the spec's table. Add one registry (a tuple
of small frozen records in a module such as `utilityapps/tools.py`), read by
the index, the admin page's columns and the gate.

| Field | Use |
|---|---|
| `key` | Stable identifier stored with each grant, such as `email_check`. Never renamed once granted. |
| `title` | Shown on the index and as the admin table's column header. |
| `description` | The index's line under the title. |
| `path` | The tool's first page. |
| `grantable` | Whether it gets a checkbox. See Q1. |

A test should fail when a router with a gate has no registry entry, or an entry
has no router, so the three cannot drift apart again.

### 4.2 Who sees what

| Viewer | `/utilities/` | A tool | `/utilities/admin` |
|---|---|---|---|
| Platform super-admin | Every tool, plus a link to Admin | Yes, all | Yes |
| Listed user | Only the tools ticked in their row. With none ticked, the page says no tools have been granted yet | Only if ticked | 403 |
| Anyone else signed in | 403 | 403 | 403 |
| Not signed in | 401, as now | 401 | 401 |

- The super-admin's access comes from the host's list
  (`Identity.is_super_admin`), never from a row in the table, so the table can
  never lock the super-admin out. A super-admin needs no row. If one is added,
  their checkboxes are shown ticked and disabled.
- **This changes the index.** Today anyone signed in can open it. Section 2,
  point 3 ("users added can at least get to `/utilities/`") implies that others
  cannot. Confirm with the author (Q2), then update the spec's Pages table,
  which says the opposite today.
- The index must not reveal tools a viewer cannot use, by name or by link.
- `/health` stays open, as now.

### 4.3 The gate

Replace `require_super_admin` on each tool's router with a dependency that
names the tool, for example `Depends(require_tool("email_check"))`: allow the
super-admin; otherwise allow a listed user with that tool granted; otherwise
`403`.

- Resolve the viewer once per request and keep the answer on `request.state`,
  as Apply Desk's `gate.py` does, so the gate and the page read one lookup.
- The gate opens the database for anyone who is not a super-admin. Keep the
  super-admin's path free of a database read, so a database fault cannot lock
  out the one person who can fix things.
- Keep `require_super_admin` for the admin page.

### 4.4 Storage

Two tables on Utilities' own `Base`, one migration in `utilityapps/alembic/`.

**`utility_users`**

| Column | Notes |
|---|---|
| `id` | Primary key |
| `tenant_id`, `object_id` | The binding, normalised as RRW does (`email_identity.normalize_object_id`: stripped, lower-cased). Null while pending |
| `email_key` | The casefolded address, for finding a pending user at first sign-in |
| `email`, `name` | Snapshots for display |
| `added_by`, `added_at` | The actor's object ID and the time |

Unique on (`tenant_id`, `object_id`) where bound, and on `email_key`.

**`utility_grants`**

| Column | Notes |
|---|---|
| `user_id` | Foreign key, cascade on delete |
| `tool_key` | A registry key |
| `granted_by`, `granted_at` | |

Unique on (`user_id`, `tool_key`). A grant whose key is no longer in the
registry is ignored, not an error.

- **A person picked from the directory** arrives with an object ID and is bound
  at once.
- **A typed or pasted address** is resolved against the directory when added
  (exact match on mail or sign-in name). Found: bound at once. Not found: see
  Q3. My suggestion is to refuse it with a line naming the address, since a
  tool-access list should hold only real accounts.
- **Fake auth:** the fake identity's `principal_id` is one shared constant that
  binds nothing (`cordware/spec/identity.md`). Follow Apply Desk's handling so
  the two fake accounts can be told apart on a local run.
- Cordware's release already migrates Utilities' database; tell the author this
  work adds a migration, so the release that carries it runs it.

### 4.5 The admin page, `/utilities/admin`

Super-admin only. Linked from the index for the super-admin. It is not a tool:
it has no registry entry and no checkbox.

**Add user card**

- One box. Typing two or more characters searches the directory and shows up
  to ten matches, each with name and address. Arrow keys and Enter choose; a
  click chooses. The chosen person becomes a pill showing name and address,
  with a remove button.
- Typing or pasting addresses separated by commas (also semicolons or new
  lines, which is what a paste from Outlook gives) turns each into a pill once
  resolved. One that cannot be resolved stays in the box as text with a short
  message, as the Mail proof of concept does with a bad address.
- A pill for someone already in the Users table is marked "already added" and
  is skipped on submit.
- **Add user** adds every pill as a user with no tools ticked, then shows them
  in the table. The button is disabled with no pills.
- A cap on pills per submit (suggest 50).
- A directory failure shows the existing messages ("Your sign-in's directory
  access has expired", "The directory could not be searched; type the address
  instead") and uses `cordwareRenewGraph()` to renew and retry once on an
  expired token, as the base template's script allows.

**Users card**

- A table, one row per user: Name, Email, one checkbox column per grantable
  tool (the registry's order and titles), and a Delete button at the row's end.
- Sorted by name. A count above the table. With many tools the table scrolls
  sideways inside its card, with Name kept in view.
- **Ticking or clearing a checkbox saves at once** and confirms quietly beside
  it. A failed save puts the box back and says so. There is no separate Save
  button (Q4).
- **Delete** asks for confirmation in the page (not a browser `confirm`), then
  removes the user and their grants. Their next request to any Utilities page
  gets a `403`.
- An empty table says no users have been added.
- A pending user (if Q3 allows them) is shown as such.

**Requests**

| Route | Does |
|---|---|
| `GET /admin` | The page. |
| `GET /admin/people?q=` | The directory search, JSON, `no-store`. |
| `POST /admin/users` | Adds the listed people. Answers with the rows as they now stand. |
| `POST /admin/users/{id}/grants/{tool_key}` and `DELETE` on the same | Sets or clears one grant. |
| `DELETE /admin/users/{id}` | Removes a user. |

- Identify users in URLs by an opaque public ID, not the object ID or address.
- Every write carries the write header and is refused without it. Every
  response is `no-store`.
- Text from the directory goes into the page with `textContent`, never
  `innerHTML`.
- Two super-admins editing at once: each write is small and idempotent (set a
  grant that is set, clear one that is clear, delete a user already gone all
  succeed), so the last write wins without an error.

### 4.6 The index

- Lists every registry tool the viewer may use, each with its title and
  description, in registry order. For the super-admin that is all of them,
  including the four that are hidden today.
- Write a one-line description for each of the four; the spec's Pages table
  has the facts. Mark the proofs of concept and the diagnostic as what they
  are, so a tester does not mistake them for finished tools.
- The super-admin sees a link to Admin.

### 4.7 The forbidden page

`utilities/forbidden.html` should say plainly that the viewer has no access to
this page, without naming tools. The spec says a `403` here is "not an
invitation to ask for access"; keep that tone unless the author wants a
contact line (Q5).

### 4.8 Record of changes

Log each add, delete, grant and revoke as a structured event with the actor's
and the subject's object IDs and the tool key, never an address, in the manner
of the other tools' events. The shared `diagnostic_events` table forbids
addresses and is for diagnostics, so it is not the place for these. Whether an
audit table is wanted is Q6.

## 5. Things to check before building

- **Graph for non-super-admins.** Some tools call Graph with the signed-in
  user's own delegated token: the Email Address Checker looks up the directory;
  the admin page's search does too. A granted team member's token may not carry
  the same directory permissions as the super-admin's. Find out what the
  checker does for an ordinary account in production (`utilityapps/README.md`
  records a real-tenant smoke test, but not whether an account other than the
  super-admin's ran it) and say in the plan what a granted user will see if
  the directory refuses them.
- **Tools that reach other applications.** The Interop proof of concept creates
  a Review Robin draft session and relies on the viewer being a Review Robin
  operator. Granting it to someone who is not one gives them a button that
  fails. That is an argument for `grantable = false` on it (Q1).
- **The Mail proof of concept** sends as Cordware's notifications mailbox with
  nobody signed in. Granting it lets a team member send mail from that mailbox.
  Raise this with the author explicitly (Q1).
- **The Photo proof of concept** stores uploads in Utilities' database and
  records who uploaded each. Check that one user cannot read or delete another's photo before
  it is made grantable.

## 6. Out of scope

- Roles within Utilities beyond super-admin and listed user.
- Groups, expiry dates on grants, or self-service requests for access.
- Access changes in any other Cordware application.
- The calibration tool itself.

## 7. Tests

- **Access matrix:** each viewer of section 4.2 against the index, each tool
  and the admin page; a user with one tool sees and reaches only that one; a
  deleted user is refused on the next request; the super-admin is never
  refused, even with the database unavailable.
- **Registry:** every gated router has an entry and every entry a router.
- **Binding:** a directory pick is bound at once; a match is by object ID, not
  address; two accounts sharing an address string (the fake directory models
  this) are not confused.
- **Admin writes:** add, add again (no duplicate), grant, grant again, revoke,
  delete, delete again; the write header required; an unknown tool key refused;
  the cap on pills.
- **Index:** contents per viewer; nothing leaked about tools not granted.
- **Browser:** as `tests/test_mail_poc_browser.py`: search, pick, pills, paste
  of comma-separated addresses, Add user, tick a box, reload and see it kept,
  delete with confirmation.
- **Migration:** as `tests/test_utilityapps_db.py`.

## 8. How this meets the calibration tool

- If this lands first, the calibration tool adds one registry entry with
  `grantable = true` and uses `require_tool("calibration")`. Nothing else.
- If the calibration tool lands first, it ships behind `require_super_admin`
  with a line on the index, and this work moves it into the registry with the
  others.
- Either way the author's aim is met once both are in: add a team member on
  the admin page, tick Calibration, and they can test it.

## 9. Documents to update

- `utilityapps/spec/utilities.md`: the Pages table (the index's access changes;
  every tool's "Reached by"), a new section for access and the admin page, and
  the database section's table list and migration.
- `utilityapps/spec/email_check.md`, "Access".
- `utilityapps/README.md`: the path table and the access paragraph.
- Tell the author what Cordware will need: `tools/import_rules.toml` in the
  private repository imports `utilityapps/` selectively, so new modules and
  templates need a rules version bump, and the release must run the new
  migration. Those changes are made in the Cordware repository, not from here.

## 10. Open questions for the author

- **Q1. Which tools get a checkbox?** "One for each utility app" read literally
  includes the Telegram egress probe and the three proofs of concept. Section 5
  gives reasons to hold back the Interop and Mail proofs of concept at least.
  Options: all of them; only finished tools (the checker now, calibration
  next); or all but those two.
- **Q2. The index for people not on the list.** Today anyone signed in can open
  `/utilities/`. Under this design they get a `403`. Confirm.
- **Q3. An address the directory does not know.** Refuse it (suggested), or add
  it as pending, to be bound when that person first signs in?
- **Q4. Checkboxes save at once.** Or would you rather tick several and press
  Save?
- **Q5. The forbidden page.** Keep it bare, or add a line saying whom to ask
  for access?
- **Q6. A record of changes.** Are structured log events enough, or do you want
  an audit table and a view of it on the admin page?
- **Q7. Super-admins in the table.** Hidden altogether, or shown read-only so
  the page lists everyone with access?
