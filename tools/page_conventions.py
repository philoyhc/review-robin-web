"""The layout conventions a program can read off a page (`spec/ui_elements.md`
§4, "Delete-confirm standard" and "A lock's own buttons"), for
`tools/browser_check.py`, which asks about buttons at every page and picture of
a run, and about width on the page each step ends on.

A rule names only what the page itself shows: a button's role by its class, a
confirming tick by its key, its `required` or its *Yes, delete* label (which
confirms a red button that begins *Delete*), a lock by its *Unlock*. What needs
taste, such as the gap after a list, stays with a person
(`constitution.md` Article VI).
"""

from __future__ import annotations

from playwright.sync_api import Page

#: Desktop, and the narrow width `tools/css_parity_check.py` samples too.
WIDTHS = (1280, 700)

#: Evaluates to what the page breaks, in words, as it stands now.
CONVENTIONS = r"""() => {
  const RED = ".btn.destructive, .btn-destructive, .btn-danger";
  const SERIOUS = RED + ", .btn.alert, .btn-alert";
  const words = el => (el.textContent || "").trim().replace(/\s+/g, " ").slice(0, 60);
  const live = el => el.checkVisibility({visibilityProperty: true})
    && !el.matches(":disabled, .disabled") && !el.closest("[inert]")
    && el.getAttribute("aria-disabled") !== "true";
  const broken = [];
  for (const box of document.querySelectorAll("input[type=checkbox]:not(:checked)")) {
    const key = box.dataset.deleteConfirm;
    const label = box.labels && box.labels[0] ? words(box.labels[0]) : "";
    let buttons = [];
    if (key) {
      const same = '[data-delete-confirm="' + CSS.escape(key) + '"]:checked';
      if (!document.querySelector(same)) {
        buttons = document.querySelectorAll('[data-delete-btn="' + CSS.escape(key) + '"]');
      }
    } else if (box.form) {
      const verb = (/^yes, (\w+)/i.exec(label) || [])[1];
      const role = box.required ? SERIOUS : verb ? RED : "";
      // A button with a key has a box of its own.
      buttons = !role ? [] : [...box.form.elements].filter(el => el.matches(role)
        && !el.dataset.deleteBtn
        && (box.required || words(el).toLowerCase().startsWith(verb.toLowerCase())));
    }
    for (const button of buttons) {
      if (live(button)) broken.push(words(button) + " is live before its tick, " + (label || key));
    }
  }
  for (const lock of document.querySelectorAll("button, a")) {
    if (words(lock) !== "Unlock" || !lock.checkVisibility({visibilityProperty: true})) continue;
    const card = lock.closest(".card");
    for (const button of (card || document).querySelectorAll(SERIOUS)) {
      // A lock in no card is the page's own: another card's buttons are not under it.
      if (!card && button.closest(".card")) continue;
      if (button.closest("[data-outside-lock]")) continue;
      if (live(button)) broken.push(words(button) + " is live before Unlock");
    }
  }
  return [...new Set(broken)];
}"""


def broken(page: Page) -> list[str]:
    """What the page breaks as it stands, in words; nothing, mostly."""
    return page.evaluate(CONVENTIONS)


def sideways(page: Page) -> list[str]:
    """Each of `WIDTHS` at which the page scrolls sideways. The page is put
    back as it was, though one that redraws on a resize has been redrawn."""
    was = page.viewport_size
    found: list[str] = []
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": was["height"] if was else 900})
        over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        if over > 0:
            found.append(f"scrolls sideways by {over}px at {width}px wide")
    if was:
        page.set_viewport_size(was)
    return found
