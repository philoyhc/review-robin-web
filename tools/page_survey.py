"""Every page a link reaches, measured, so that two versions of the code can be
compared: for `tools/browser_check.py --pages`, which shows that the pages a
unit did not mean to change are as they were.

A page is its elements as Chromium lays them out at each of `WIDTHS`: where each
is, how big, in which colors and type, and what it says. Digits count as the
same digit, and so do the IDs in its links and `<code>`, because times, numbers
and IDs differ between two runs; a pixel either way is rounding. A page is known
by its address and title, IDs out.

It measures three pages of a kind, a kind being an address with its IDs and
query values out, or one where there is a query, and says what it left. What it
does not see: what shows only after a click, a page no link reaches, another
person's pages, a picture's contents, and a change of digits alone. A move by as
much as one it has already told of on that page is taken for its effect.
"""

from __future__ import annotations

import difflib
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from page_conventions import WIDTHS
from playwright.sync_api import Error, Page

#: Of one kind, such as three exercises' Homes: states differ.
EACH_KIND = 3
#: And of one kind with a query, such as a sorted list: the page is the same.
EACH_QUERY = 1
#: A survey that would go on past this says that it stopped.
MOST = 250
#: Links that are not pages, or that change who is looking.
NOT_PAGES = re.compile(
    r"/\.auth/|logout|sign-?out|switch|download|export|\.(csv|zip|pdf|xlsx|json)$"
)
#: A part of an address that is an ID: one with a digit, or Apply Desk's ten
#: characters, which are never i, l or o (`applydesk/ids.py`).
ID = re.compile(r"^(?=.*\d)[0-9a-zA-Z_-]+$|^[a-hjkmnp-z2-9]{10}$")

ORDER = "the same things in another order"

MEASURE = r"""ids => {
  const words = text => text.trim().replace(/\s+/g, " ");
  const plain = text => ids.reduce((all, id) => all.replaceAll(id, "0".repeat(id.length)), text)
    .replace(/\d/g, "0");
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const was = [];
  while (walk.nextNode()) {
    const node = walk.currentNode;
    if (node.parentElement.closest("script, style")) continue;
    const now = plain(node.data);
    if (now !== node.data) {
      was.push([node, node.data]);
      node.data = now;
    }
  }
  const STYLE = ["color", "backgroundColor", "backgroundImage", "fontFamily", "fontSize",
    "fontWeight", "fontStyle", "textDecorationLine", "textTransform", "textAlign", "opacity",
    "borderRadius", "boxShadow"];
  const drawn = (el, pseudo) => {
    const style = getComputedStyle(el, pseudo);
    const all = Object.fromEntries(STYLE.map(k => [k, style[k]]));
    for (const side of ["Top", "Right", "Bottom", "Left"]) {
      if (style[`border${side}Width`] === "0px") continue;
      all[`border${side}`] = ["Width", "Style", "Color"].map(k => style[`border${side}${k}`])
        .join(" ");
    }
    return all;
  };
  const found = [];
  const add = (el, depth) => {
    if (["SCRIPT", "STYLE", "TEMPLATE", "OPTION"].includes(el.tagName)) return;
    const style = getComputedStyle(el);
    const bare = style.display === "contents";  // no box, but its children have
    if (!bare && !el.checkVisibility()) return;
    const own = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.data).join(" ");
    if ((!bare || own.trim()) && style.visibility === "visible") {
      const box = el.getBoundingClientRect(), all = drawn(el);
      for (const pseudo of ["::before", "::after"]) {
        const content = getComputedStyle(el, pseudo).content;
        if (content === "none" || content === "normal") continue;
        all[pseudo] = content + " " + Object.values(drawn(el, pseudo)).join(" ");
      }
      if (el.disabled) all.disabled = "yes";
      if (el.checked) all.checked = "yes";
      if (el.placeholder) all.placeholder = plain(el.placeholder);
      if (el.tagName === "SELECT") all.chosen = plain(el.selectedOptions[0]?.text ?? "");
      else if (typeof el.value === "string" && el.value) all.value = plain(el.value);
      if (el.tagName === "A" && el.href) {
        all.link = plain(el.origin === location.origin ? el.pathname + el.search : el.href);
      }
      found.push({depth, name: el.tagName.toLowerCase(), text: words(own), style: all,
        box: [box.x + scrollX, box.y + scrollY, box.width, box.height].map(Math.round)});
    }
    if (el.tagName !== "svg") for (const child of el.children) add(child, depth + 1);
  };
  add(document.body, 0);
  for (const [node, data] of was) node.data = data;
  return found;
}"""

LINKS = """all => Object.fromEntries(all
  .filter(a => a.origin === location.origin && !a.download)
  .reverse().map(a => {
    const to = new URL(a.href);
    to.searchParams.delete("return_to");  // the same page, whatever it goes back to
    return [to.pathname + to.search, a.innerText];
  }))"""

Shape = list[dict[str, Any]]


class NotReached(Exception):
    """An address the survey starts from did not answer."""


@dataclass
class Surveyed:
    """One page: what it measures and its picture, by width."""

    address: str
    shapes: dict[int, Shape] = field(default_factory=dict[int, Shape])
    pictures: dict[int, Path] = field(default_factory=dict[int, Path])


@dataclass
class Survey:
    pages: dict[str, Surveyed] = field(default_factory=dict[str, Surveyed])
    #: What was not measured and why, so that nothing is left silently.
    left: list[str] = field(default_factory=list[str])


@dataclass
class Difference:
    """What differs, and by page which elements it is on."""

    what: str
    width: int
    pages: dict[str, list[str]] = field(default_factory=dict[str, list[str]])

    def __str__(self) -> str:
        return f"At {self.width}px, {self.what}"


def kind(address: str) -> str:
    """An address with its IDs and its query's values out."""
    path, _, query = address.split("#")[0].partition("?")
    parts = ["*" if ID.match(part) else part for part in path.split("/")]
    asked = sorted({one.split("=")[0] for one in query.split("&") if one})
    return "/".join(parts) + (f"?{'&'.join(asked)}" if asked else "")


def _enough(kinds: Counter[str], address: str) -> bool:
    return kinds[kind(address)] >= (EACH_QUERY if "?" in address else EACH_KIND)


def _plain(text: str, ids: list[str]) -> str:
    for one in ids:
        text = text.replace(one, "0" * len(one))
    return re.sub("[0-9]", "0", text)


def survey(page: Page, base: str, starts: list[str], shots: Path) -> Survey:
    """The pages reached by links from ``starts``, `EACH_KIND` of a kind."""
    found = Survey()
    shots.mkdir(parents=True, exist_ok=True)
    waiting, seen, kinds = list(starts), set(starts), Counter[str]()
    ids: set[str] = set()
    titled = Counter[str]()
    more, not_pages = Counter[str](), Counter[str]()
    while waiting:
        address = waiting.pop(0)
        if _enough(kinds, address):
            more[kind(address)] += 1
            continue
        if len(found.pages) >= MOST:
            found.left.append(f"{len(waiting) + 1} links, past {MOST} pages")
            break
        page.set_viewport_size({"width": WIDTHS[0], "height": 900})
        try:
            answer = page.goto(base + address, wait_until="load")
            if answer is None or not answer.ok:
                raise NotReached(f"{address} answered {answer.status if answer else 'nothing'}")
            landed = page.url.removeprefix(base).split("#")[0]
            if _enough(kinds, landed):
                more[kind(landed)] += 1
                continue
            if any(one.address == landed for one in found.pages.values()):
                continue  # two links to one page
            named: dict[str, str] = page.eval_on_selector_all("a[href]", LINKS)
            links = list(reversed(named))
            paths = [link.partition("?")[0] for link in [landed, *links]]
            ids |= {part for path in paths for part in path.split("/") if ID.match(part)}
            codes: list[str] = page.eval_on_selector_all("code", "all => all.map(c => c.innerText)")
            ids |= {code for code in codes if ID.match(code)}
            letters = sorted(one for one in ids if not one.isdigit())
            one = Surveyed(landed)
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_timeout(50)
                one.shapes[width] = page.evaluate(MEASURE, letters)
                one.pictures[width] = shots / f"page-{len(found.pages) + 1:03d}-{width}.jpg"
                page.screenshot(path=one.pictures[width], type="jpeg", quality=60, full_page=True)
            name = f"{kind(landed)} ({_plain(page.title(), letters)})"
        except (Error, NotReached) as exc:
            said = exc.message.splitlines()[0] if isinstance(exc, Error) else str(exc)
            if address in starts:
                raise NotReached(f"cannot start from {address}: {said}") from exc
            said = f"{kind(address)}: {said.replace(address, 'it')}"
            found.left += [said] if said not in found.left else []
            continue
        titled[name] += 1
        name += f" no. {titled[name]}" if titled[name] > 1 else ""
        kinds[kind(landed)] += 1
        found.pages[name] = one
        # By name, so that a list in another order leads to the same pages.
        for link in sorted(links, key=lambda link: (kind(link), _plain(named[link], letters))):
            if link in seen:
                continue
            seen.add(link)
            if NOT_PAGES.search(link.partition("?")[0]):
                not_pages[kind(link)] += 1
            else:
                waiting.append(link)
    found.left += [f"{what}: {n} more of this kind" for what, n in sorted(more.items())]
    found.left += [f"{what}: a file, or another person" for what in sorted(not_pages)]
    return found


def _key(one: dict[str, Any]) -> tuple[str, str]:
    return one["name"], one["text"]


def _called(one: dict[str, Any]) -> str:
    text = one["text"]
    text = text if len(text) <= 60 else f"{text[:60]}…"
    return f"{one['name']} “{text}”" if text else one["name"]


def _reworded(was: dict[str, Any], now: dict[str, Any]) -> str:
    """Both wordings, from just before they part."""
    old, new = was["text"], now["text"]
    part = next((i for i, (a, b) in enumerate(zip(old, new, strict=False)) if a != b), None)
    start = max(0, (min(len(old), len(new)) if part is None else part) - 20)
    said = [
        ("…" if start else "") + text[start : start + 60] + ("…" if len(text) > start + 60 else "")
        for text in (old, new)
    ]
    return f"{now['name']} “{said[0]}” became “{said[1]}”"


@dataclass
class _Pairs:
    """Each element of a page with its earlier self, by place in the list."""

    placed: list[tuple[int, int]] = field(default_factory=list[tuple[int, int]])
    moved: list[tuple[int, int]] = field(default_factory=list[tuple[int, int]])
    reworded: list[tuple[int, int]] = field(default_factory=list[tuple[int, int]])
    gone: list[int] = field(default_factory=list[int])
    new: list[int] = field(default_factory=list[int])


def _pairs(was: Shape, now: Shape) -> _Pairs:
    sides = [_key(one) for one in was], [_key(one) for one in now]
    found = _Pairs()
    gaps: list[tuple[list[int], list[int]]] = []
    opcodes = difflib.SequenceMatcher(None, *sides, autojunk=False).get_opcodes()
    for what, a, b, c, d in opcodes:
        if what == "equal":
            found.placed += zip(range(a, b), range(c, d), strict=True)
        else:
            gaps.append((list(range(a, b)), list(range(c, d))))
    left = [i for gone, _ in gaps for i in gone]
    for _, new in gaps:
        for j in list(new):
            i = next((i for i in left if sides[0][i] == sides[1][j]), None)
            if i is not None:
                found.moved.append((i, j))
                left.remove(i)
                new.remove(j)
    for gone, new in gaps:
        for j in new:
            i = next((i for i in gone if i in left and was[i]["name"] == now[j]["name"]), None)
            if i is None:
                found.new.append(j)
            else:
                found.reworded.append((i, j))
                left.remove(i)
    found.gone = left
    return found


def differences(was: Shape, now: Shape) -> dict[str, list[str]]:
    """Everything that differs, in words, each with the elements it is on. A
    style an element only inherits, and a move or a growth by as much as one
    already told, are told once, where they start."""
    found: dict[str, list[str]] = {}
    pairs = _pairs(was, now)
    only = (
        ("gone", [_called(was[i]) for i in pairs.gone]),
        (
            "new",
            [_called(now[j]) for j in pairs.new],
        ),
    )
    if any(names for _, names in only):
        found["; ".join(f"{said}: {', '.join(names)}" for said, names in only if names)] = []
    for i, j in pairs.reworded:
        found[_reworded(was[i], now[j])] = []
    if pairs.moved:
        found[ORDER] = []
    above: list[tuple[int, set[str]]] = []
    for i, j in sorted(pairs.placed + pairs.moved + pairs.reworded, key=lambda pair: pair[1]):
        x, y = was[i], now[j]
        while above and above[-1][0] >= y["depth"]:
            above.pop()
        changed = {
            f"{k} {x['style'].get(k, 'none')} to {y['style'].get(k, 'none')}"
            for k in {**x["style"], **y["style"]}
            if x["style"].get(k) != y["style"].get(k)
        }
        if said := sorted(changed - (above[-1][1] if above else set())):
            found.setdefault(f"{y['name']}: {', '.join(said)}", []).append(_called(y))
        above.append((y["depth"], changed))
    off = {
        j: [b - a for a, b in zip(was[i]["box"], now[j]["box"], strict=True)]
        for i, j in pairs.placed
    }
    told: dict[int, list[int]] = {0: [], 1: []}  # across and wide; down and high
    for j, by in off.items():
        said: list[str] = []
        for at, way in enumerate(("across", "down", "wide", "high")):
            known = told[at % 2] + (_within(now, j, off, at % 2) if at > 1 else [])
            if abs(by[at]) > 1 and all(abs(by[at] - one) > 1 for one in known):
                told[at % 2].append(by[at])
                said.append(f"{by[at]:+d}px {way}")
        if said:
            found.setdefault(f"{now[j]['name']}: {', '.join(said)}", []).append(_called(now[j]))
    return found


def _within(shape: Shape, outer: int, off: dict[int, list[int]], axis: int) -> list[int]:
    """By how much what is inside an element moved or grew, along one axis."""
    found: list[int] = []
    for inner in range(outer + 1, len(shape)):
        if shape[inner]["depth"] <= shape[outer]["depth"]:
            break
        found += [by for by in off.get(inner, [])[axis::2] if abs(by) > 1]
    return found


def compare(was: Survey, now: Survey) -> tuple[list[str], list[Difference], list[str]]:
    """The pages that are the same, what differs on the others, the same
    change told once, and the pages only one side has."""
    same: list[str] = []
    found: dict[tuple[str, int], Difference] = {}
    for name in [name for name in now.pages if name in was.pages]:
        told: dict[str, list[str]] = {}
        for width in WIDTHS:
            here = differences(was.pages[name].shapes[width], now.pages[name].shapes[width])
            for what, elements in here.items():
                fresh = [one for one in elements if one not in told.get(what, [])]
                if what not in told or fresh:  # at 700 px, only what 1280 did not show
                    one = found.setdefault((what, width), Difference(what, width))
                    one.pages[name] = fresh
                told.setdefault(what, []).extend(fresh)
        if not told:
            same.append(name)
    alone = [f"only now: {name}" for name in now.pages if name not in was.pages]
    alone += [f"only before: {name}" for name in was.pages if name not in now.pages]
    return same, list(found.values()), alone
