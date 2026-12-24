# Things to check in a browser: Utilities

Browser checks owed on Cordware Utilities' pages that the test suite cannot
settle, as Review Robin's register (`guide/things_to_check_in_browser.md`)
holds its own. Every PR that owes one adds a section here. Tick a row when
it is checked; once every row in a section is ticked, delete the section,
so this file lists only what is owed.

Run them locally at `http://127.0.0.1:8000/utilities/` (`uvicorn`, fake
auth), as a super-admin.

## Ruling owed

- [ ] **The Email Address Checker's no-directory message (U1's R3):** is
  "Sign out and in again" the right first step to offer when the sign-in
  carries no directory access (`utilityapps/templates/email_check/preview.html`)?

## The Admin page and who sees what (U8: #4421, #4423)

- [ ] **Full width.** *Admin*, from the account menu: its two cards run the
  full width under the top bar, at 1300px and wider.
- [ ] **A person with one tool.** On Admin, add `jane.tan@example.edu` (from
  the fake directory) and tick *Email Address Checker*. Restart with
  `FAKE_AUTH_EMAIL=jane.tan@example.edu`, `FAKE_AUTH_NAME=Jane Tan`,
  `FAKE_AUTH_PRINCIPAL_ID=11111111-1111-4111-8111-111111111111` and
  `FAKE_AUTH_SUPER_ADMIN=false`. The index shows that one card, *Open*
  opens it, and `/utilities/calibrator/` says *Not available*.
- [ ] **A person with none.** Back as the super-admin, use *Switch to Divya
  Petrova* in the account menu: `/utilities/` says *Not available*.

## Narrow windows (#4376, #4416)

- [ ] **The mail page's send times.** On *Mail proof of concept* at 390px,
  each send time's label and box stay on one row.
- [ ] **The name in the top bar.** Drag a window past 960px here, in Review
  Robin, Apply Desk and Residential: the name shows from 960px up, and only
  the initials below it.
