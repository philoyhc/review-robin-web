# tools/

Standalone developer / design tooling — scripts that operate *on* the repo
but aren't part of the app or its test suite.

| Path | What it is | Run |
|---|---|---|
| `close_check.py` | Segment close check (read-only) — verifies a plan's `Doc impact` commitments were kept. [Detail](#close_checkpy) | `python3 tools/close_check.py 19A.3` |
| `code_metrics.py` | Duplication + churn metrics (read-only) for `guide/codebase_assessment_*.md`. [Detail](#code_metricspy) | `python3 tools/code_metrics.py` |
| `theme_customizer.gen.py` → `theme_customizer.html` | Theme customizer — lifts `app/web/templates/base.html`'s real `<style>` into a component gallery with every color token editable, live repaint, and the palette's WCAG audit. **Open the HTML in a browser**, no server. Regenerate after any `base.html` style change. [Detail](#theme_customizergenpy) | `python3 tools/theme_customizer.gen.py` |
| `css_parity_check.py` | CSS-refactor parity check (read-only) — renders every page carrying a shared CSS shape, reads the computed styles Chromium resolves, and diffs two snapshots. Proves a refactor changed nothing, which the suite cannot: it has no layout engine, so which rule *wins* is invisible to it. **Needs `node` + `playwright` + a Chromium binary, none of them repo dependencies**; set `RRW_NODE_ROOT` and `RRW_CHROMIUM`. Unlike the other entries here it **does** lean on the suite — it drives the normally-skipped `tests/integration/test_css_parity_dump.py` (via `RRW_PARITY_DUMP`) so the pages it samples are real template output. Exit codes follow `close_check.py`: 0 no differences, 1 differences found, 2 could not check. Samples every page at **two viewports** (1280 and 700), since a rule inside a media query is invisible at a width where that query is inactive. Not in CI. | `python3 tools/css_parity_check.py --out /tmp/before` |
| `browser_check.py` | Browser checklist runner — starts a throwaway copy of the app (on its own throwaway Postgres 16, or SQLite where there is none; none of the shell's settings, no way out to mail or the directory), drives a steps file through headless Chromium, and writes a results table, screenshots and `sheet.html`, one self-contained file for the author to read (each picture under its number and what to look for in it), outside the repository. The steps file is written per checklist and not committed; the rules are the `browser-check` skill's. **Needs a Chromium**: Playwright's own, or `RRW_CHROMIUM`. `--base` first runs the same steps on an earlier commit, so that each page is shown under how it was. `--sqlite` asks for SQLite; the results name the database either way. Exit 0 every step passes or needs a person, 1 any other result, 2 could not run. Not in CI beyond `tests/unit/test_browser_check.py`. | `python3 tools/browser_check.py steps.py --of 35 --out /tmp/run --seed "-m applydesk.seed --reset"` |
| `page_conventions.py` | The page conventions a program can read that `browser_check.py` asks of the pages a run visits: a button off until its tick, or until *Unlock* (`spec/ui_elements.md` §4), as each page loads, at each picture and at a step's end; no sideways scroll at 1280 or 700 px, on the page a step ends on. Each rule is tried on a fault and its fix in `tests/browser/test_page_conventions.py`. | — |
| `page_survey.py` | The pages links reach, three of a kind, measured at 1280 and 700 px for `browser_check.py --pages`: whether the pages a unit did not mean to change are as they were. What it does not see is at the head of the file. | — |
| `pace_audit.py` | Pace audit (read-only) — elapsed time per merged slice from merge history, split BEFORE / AFTER a cut PR number; the method behind `rrw_sdd_in_practice.md` §6.4 (2026-09-19). [Detail](#pace_auditpy) | `python3 tools/pace_audit.py --cut 2460` |
| `practice_kit.py` | Practice kit — the manifest of files a new repository inherits from this one, with `--list` (the table `new_project_practices_setup.md` carries) and `--export DEST`. [Detail](#practice_kitpy) | `python3 tools/practice_kit.py --list` |
| `bench_roster_scale.py` | Roster-scale benchmark (**writes**) — seeds a synthetic session of a given size into a *local* Postgres, then times every operator page with the SQL / Python split and the per-request query count. The method behind `docs/performance.md`. **Needs a Postgres cluster you are willing to write to**, which the suite's in-memory SQLite deliberately is not, so it is not in CI and not a repo dependency; **every subcommand** refuses any non-loopback `DATABASE_URL` (it writes, it drives the real Prepare / Activate routes, and it signs in as whoever `--operator-email` names). Subcommands: `seed` / `seed-lobby` / `pin-rule` / `post` / `bench` (with `--only` to filter the page list) / `profile`, plus `seed-accounts` (a `users` row per roster email of a seeded session, some with audit history, then `ANALYZE`) / `bench-accounts` (Sys Admin → Accounts under each filter, as an admin) / `directory` (an import's directory check, no database) — `pin-rule` + `post --path /workflow/prepare` reproduce the post-Generate state, which is the one that hurts. Wall-clock is machine-specific; the query counts and the SQL / Python split are the comparable figures. | `python3 tools/bench_roster_scale.py seed` |
| `ci_lanes.py` | CI lane classifier (read-only), run by both workflows' `changes` job: reads the changed paths on stdin and prints `lane=prose` (a pull request touching only Markdown in a prose folder or at the root, or a `README.md` outside the shipped folders `app/`, `alembic/`, `cordware/` and each Cordware app folder in `APP_DIRS`, whose `docs/`, `guide/` and `spec/` and top `README.md` are prose too), a package lane when every other path is in one package (`lane=residential`, `applydesk`, `utilities`, or `rrw` for `app/`, `alembic/` and `tests/`), or `lane=full` (the host `cordware/`, anything shared, two packages, any other event, an empty change or an error). A package lane runs its tests, `cordware/tests`, the prose lane's, and every test elsewhere that imports the package or reads a path in its folder, derived from the tree. `--tests` prints the changed paths' lane on stderr and its pytest targets on stdout, the local pre-push gate (segment 22K); `--lane <name> --tests` prints a named lane's, as the workflows' lane jobs ask; `--prose-tests` and `--residential-tests` print those lanes'; `tests/unit/test_ci_lanes.py` derives the prose list from the tests that name a prose path, and each package's dependents from the tree, and fails on a top-level folder `ci_lanes.py` has not classified or a registered app outside `APP_DIRS`. Plans: `guide/archive/segment_22A_ci_lanes.md`, `guide/archive/segment_22K_package_lanes.md`. | `git diff --name-only --no-renames origin/main...HEAD \| python3 tools/ci_lanes.py --event pull_request --tests` |
| `_harness_common.py` | Shared helpers for the customizer and `tests/unit/test_contrast_audit.py` — the `base.html` `<style>` lift, the `:root` / `:root[data-theme="dark"]` token parse, the contrast pairs, the harness CSS, the gallery markup. Not a generator. | — |

---

## `close_check.py`

Read-only. Before a plan is archived, it asks whether the `Doc impact`
commitments that plan made were actually kept. It **reports**; a person acts —
nothing is edited or moved, and it asks whether an edit *happened*, never
whether it was *right*. That judgement is `spec-writer`'s at close.

Stdlib + `git`. Exit **0** pass / **1** check failed / **2** usage.

It finds a plan in RRW's `guide/` and `guide/archive/` and in each Cordware
app folder's (`APP_DIRS`: `applydesk/`, `residentialapps/`,
`utilityapps/`, as `ci_lanes.py`'s), so `python3 tools/close_check.py 1D` reads
`residentialapps/guide/segment_1D_support_logs.md`. An app's `spec/`,
`docs/` and `guide/` paths, written in full, read as RRW's do, and its code
as a root, like `app/`; a bare filename still resolves against RRW's root,
`spec/` and `docs/` only. `cordware/spec/` paths are committed too. The
same plan name in RRW's guide and an app's is ambiguous.

### The checks

| | Checks | Fails? |
|---|---|---|
| **C1** | one manifest shape per file — segment-level or item-level, never both | yes |
| **C2** | every committed path exists and is live | yes |
| **C3** | every un-waived path was modified inside the segment's window | yes |
| **C4** | every waiver carries a reason | yes |
| **C5** | `guide/` paths — counted and listed, never verified (`NOTED`) | **never** |
| **C6** | a `Status` block is present | warns |
| **C7** | a `cites:` names a path its own bullet contains | yes |

**C5 can never fail by design.** A `guide/` commitment is usually a checklist
row no diff can confirm was the right one, and a plan file legitimately moves
into `guide/archive/` when its segment closes — so "exists and is live" is the
wrong question to ask of it.

**C7 exists so the escape cannot outlive its reason.** Two manifests had been
worked around by dropping a path's backticks to hide it from the matcher, which
distorts the prose to satisfy the checker.

### The window

From the commit that **added** the `Doc impact` heading to `HEAD` — or, for an
archived plan, to the first-parent merge that carried the archive commit into
`main` (`carrying_merge`), so a close PR that archives the plan before landing
its spec edits still has them in window (segment 23H). The moment the commitment was
made, not the plan file's first commit, which is often months earlier.

**A renamed plan keeps its window.** A segment renumbered (`01` → `01a`)
answers the lookup under its *new* name with the commit that created that
name — the rename, or the archive move — so the window collapses onto it
and every honoured path reports as untouched. When a plan has an earlier
name, every name is therefore asked and the earliest answer wins; when it
has none, which is almost always, nothing changes. Earlier names come from
`--follow` and are filtered to plan names, because `--follow` matches on
similarity and will name a file that was never this plan.

**That start commit counts.** A plan landing its manifest and the doc edit it
names in one commit has kept the commitment in one commit rather than two;
excluding it was `git log A..B` arithmetic rather than a rule, and it had cost 6
of 22 C3 failures across the corpus.

On a **segment-level** manifest — one window spanning every item — a bullet
tagged `(Item n)` is dated from that item's own `## Item n` heading instead, so
a newer item's commitment cannot be satisfied by an older item's edit. Without
this, C3 read a silent `PASS` on 19C with three Item 7 commitments outstanding.

An edit inside the segment window but *before* its item's heading **warns**
rather than fails: items are sometimes logged after their work lands, and
nothing in the timestamps tells that apart from another item's edit. The script
names both readings and a person resolves it — which is why the
definition-of-done line reads *"exits 0; any warning adjudicated"*. **Read the
warnings; the exit code alone does not close the loop.**

### What counts as a commitment

- **`Doc impact` is matched exactly**, so suffixing the heading
  (`## Doc impact — superseded`) retires a manifest without deleting it.
- A **`spec/` or `docs/`** path counts **anywhere** in a bullet, because bullets
  legitimately commit to several specs after the dash — a head-only rule loses
  seven such commitments. A bullet that merely *cites* a path marks it
  `<!-- cites: spec/x.md -->`, comma-separated for several.
- A **root-level document** (`constitution.md`, `CLAUDE.md`), a bare filename
  used as folder shorthand, or a path under `app/`, `tests/`, `tools/`,
  `alembic/`, `.github/` or `.claude/` counts in the **leading position only**.
  Measured across every plan, 3 of the 16 such paths lead their bullet and the
  other 13 are citations naming a code path as the *content* of a spec edit, so
  matching anywhere would invent 13 commitments nobody made.
- Those code paths are **verified** like a `spec/` path rather than merely
  counted like a `guide/` one: they do not legitimately move, so "was this
  edited in the window" is the right question for them.
- A committed **directory** counts (`.github/workflows/`,
  `app/services/assignments/`), so C2 asks whether the path *exists*, not
  whether it is a file.

Until these last rules landed, every such path was silently dropped — including
`tools/README.md`, this file, the only live document describing the check.

### `--archived`

Reports across every archived plan (~11s, always exits 0), reading **every**
`Doc impact` level in each: the segment-level manifest if there is one,
otherwise every item's, each with that item's own window. The corpus baseline is
**259/274 (95%)**. Reading only the top level hid most of the archive's item
manifests and understated the very baseline this flag exists to report, which is
what the extra `git log` calls buy.

`--json` adds a machine-readable copy on stdout.

### `--stale` and the sweep cadence

Answers the other cadence's question. It lists every live `spec/` + `docs/` +
root practice doc by days since last edit, marks the ones untouched since the
last sweep, and with `--since <date>` reports whether a sweep is due — **8
weeks or 500 merges, whichever comes first**. Report-only, exits 0.

Every `babysit-merge` hand-off and segment close shows its last lines
(`2>&1 | tail -4`). Nothing runs it on a schedule.

Its file set is deliberately wider than the manifest regex: that regex bounds
what a plan may *commit* to, this bounds what a reader must *read*.

**The cadence is reset only by a *corpus* sweep** — one that read `spec/` +
`docs/` + root as a whole. Every dated sweep declares which it is with
`<!-- sweep-scope: corpus -->` or `<!-- sweep-scope: partial -->`; an unmarked
one raises rather than being guessed at, and `guide/sweep_template.md` ships the
marker set to an invalid placeholder so forgetting to choose is loud. Without
the distinction a single-file sweep resets the clock, which runs it from the
wrong event and compounds with every later partial sweep.

**What it cannot check** is a marker set dishonestly — no tool can verify a
declaration against what a person actually read. It removes the accidental case
and leaves the deliberate one to authorship.

**Staleness is a reading prompt, never a finding.** A spec untouched for months
may be perfectly correct.

---

## `code_metrics.py`

Read-only. The two standard quantitative items for
`guide/codebase_assessment_*.md`. Stdlib + `git` only; ~80s for both metrics,
~2s with `--dup-only`.

**Duplication** is reported as a curve across block sizes (≥6 / 10 / 15 / 25
lines), because a single number is meaningless without it. Read the **≥10** row
as the headline.

**Churn** is the share of deleted lines younger than N days *against the ambient
age of the same files at that moment* — a fast-moving repo makes everything
young, and the raw figure misleads without that baseline. Churn walks
**every** PR on `main`'s first-parent line, its merge commit or, since #3150,
its squash commit (subject ending `(#N)`), so the number is deterministic and
comparable between snapshots; before 2026-11-06 it read merge commits only and
missed every squash-merged PR (findings 2026-11-06 N9). `--churn-sample N` is a faster, sample-dependent look for iterating
on the tool and **must not be quoted**.

---

## `theme_customizer.gen.py`

A component gallery lifted from `base.html`'s real `<style>`, with every
color token **editable** and live repaint. Open the HTML in a browser, no
server; the toolbar flips Light / Dark. Regenerate after any `base.html` style
change — `tests/unit/test_generated_tools_are_current.py` fails until you do. Design a light + dark palette (edit each separately via the toggle),
then **Export JSON** — `{ primitives, semantic: { light, dark } }`, which a
coding agent ports 1:1 into `base.html`'s `:root` blocks (primitives, then
each theme's semantic map). Controls: Load defaults / Re-read `base.html`…
(file-picker) / Save-as named library (`localStorage`) / Delete / Export +
Import JSON.

Design reasoning lives in `guide/archive/theme_customizer.md`.

### Token inspection reads both directions

Click a preview element for the token that paints it, or click a **primitive**
for every semantic token that resolves to it — listed **per theme**, because
`semL` and `semD` target near-disjoint sets (74 of 80 primitives are reached in
exactly one theme, so an active-theme readout would say "nothing targets this"
for most of them).

Resolution, not direct targeting: a primitive reached only through a coupled
semantic (`--a: var(--b); --b: var(--prim)`) is still in use.

A primitive no semantic reaches **in either theme** shows as a **red chip** in
the Primitives grid — colour only, no badge, since a word in the chip's flow was
wide enough to widen the card; the inspector names the condition in words when
that chip is selected. Recomputed from the live model, so a remap can strand or
rescue one mid-session. Today exactly one primitive is unreferenced,
`--violet-bright`, added deliberately as the marker's live case
(`spec/color_tokens.md`) — *a marker that highlights nothing cannot be seen to
work.* The marker's red is a literal, not a token: diagnostic chrome must not be
editable out of visibility by the palette it reports on.

### Contrast panel — the palette's WCAG audit surface

Lists **every** foreground/background pair the palette forms — 73 today,
grouped by the foreground's cluster, worst first. A ratio under **AA normal
(4.5:1)** is marked: **solid red** for an *open* shortfall, a **dashed edge**
for one recorded as *accepted* (`ACCEPTED_BELOW_AA` — the transient hover dips
whose controls are legible at rest), with live counts per group and overall.

An accepted pair is never hidden, only muted: *a panel that stops showing what
it has excused is how an excuse outlives its reason.* Acceptance is per theme,
since the same pair can be a transient dip in light and an open failure in dark.
The badge keeps its three states (`AA` at 4.5:1 and above, `3:1` between, `✗`
below), so the working floor the tool once gated on stays visible without being
mistaken for compliance. A trailing grey figure gives the ratio **as shipped**
in light, so an edit's effect reads beside its baseline; hover a row for the
token names and which source found the pair.

**The pairs are derived from `base.html`, not listed.**
`hc.collect_contrast_pairs` finds them in rules that set both halves, in
`--x-fg` / `--x-bg` name siblings, in text × surface, and in one hand-kept map
for the two foregrounds no convention predicts. It replaced a hand-kept list of
12 that was missing 62 of the palette's pairs, one of them carrying a live AA
failure — and that list had *also* still named `--text-dim` after the token was
retired. Those are the two ways a hand-kept list decays, a few commits apart.
Eleven of the twelve survive verbatim among the 73; the twelfth paired
`--btn-destructive-fg` with `--surface-page`, an approximation the rule-derived
pair supersedes, and the two resolve identically in both themes anyway.

A pair can be reachable by more than one source (31 of the 73 are); the tooltip
names the first that found it, rules before names before surfaces. That is
provenance, not exclusivity.

`tests/unit/test_contrast_audit.py` calls the same function, enforces the same
set, records the pairs that fall short — and asserts **this generated page**
carries a row for each, so the panel cannot quietly under-report. Flagging is
recomputed in the browser from the live model, so a remap moves it.

### Documents loaded from outside the build are merged, never substituted

A saved library, Revert, or Import JSON is merged **over** the build's defaults.
Replacing lost every token added since the document was written — a library
saved before `--violet-bright` landed re-exported 79 of 80 primitives, and the
gap surfaced only because someone diffed the file. Missing keys keep their
default, the document's keys win, keys the build does not know are kept, and the
status line reports both counts.

---

## `pace_audit.py`

Read-only. Stdlib + `git`; needs a full history (`git fetch --unshallow
origin main` on a session clone). Reads every PR on `main`'s
first-parent line since `--since` (a merge commit, or a squash commit whose
subject ends `(#N)`), splits them at `--cut` (the first PR number under a changed
rule) and prints, for BEFORE, the last BEFORE stretch from `--recent`,
and AFTER: the within-session merge-to-merge cycle and its split into
turn / in-PR iteration / push-to-merge, the share of PRs carrying a
review-response commit, product and prose-only slices separately, the
cycle by code-size bucket, and code+test lines per hour.

**A squash-merged PR has no branch in git**, so its turn and iteration
times are gone. Its commit count, review rounds and stamp often survive as
free text in the squash body but are not parsed. All read `None`, the report
says how many PRs were squash-merged, and the turn / iteration /
push-to-merge split is printed over the merge-committed PRs only. Its cycle
and size are measured like any other's (findings 2026-11-06 N9).

**A stacked slice has no turn or iteration.** On one long-lived branch the
next rung is often committed before the last one merges; its first commit
then predates the previous merge, and its turn would read negative and its
iteration would include the wait. Both read `None`, the report says how
many slices were stacked, and the turn / iteration / push-to-merge split
is printed over the merge-committed, unstacked slices only, so it sums.

**Package paths count by their folder.** Under `applydesk/`,
`residentialapps/`, `utilityapps/` and `cordware/` (`PACKAGES`), a
package's `spec/`, `docs/`, `guide/` and any `.md` read as prose,
its `tests/` as tests, its templates as templates and anything else as
code, as at the root (segment 23H).

**A gap over three hours is dropped**, so the author's scheduling does
not enter; what remains is the loop between one merge and the next.
`turn` includes the time an instruction took to write and is a ceiling
on build time, not a measure of it. PR-opened → merged needs `--prs`, a
JSONL of `number` / `created_at` / `merged_at` from the GitHub API,
because PR timestamps are not in git.

**Turn splits only where the stamp exists.** A slice whose first commit
carries `Instruction-Received: <UTC>` in its final trailer block (`rrw_sdd_in_practice.md` §6.4)
has its turn split into *wait* (previous merge → instruction) and *build*
(instruction → first commit); the line prints once three slices carry it.
The stamp is matched on its own line **anywhere** in the message, not as
a git trailer: git parses only the final paragraph as trailers, and 21 of
the first 38 stamps sat in a paragraph of their own and were silently
dropped that way (19R Item 7). Fix commits answering a reader or CI do
not carry the stamp and are not read for it.

Written for the 2026-09-19 re-measurement of the reader cadence; the
numbers it produced are in `rrw_sdd_in_practice.md` §6.4. Not in CI.

---

## `practice_kit.py`

Read-only here; writes only into `--export DEST`. `MANIFEST` is the
constant: every file the practice consists of, in four tiers — *verbatim*
(copied, needs at most a project name), *adapt* (copied, with a named edit
the setup document spells out), *skeleton* (generated empty but
well-formed, because this repo's version is its own history) and
*deferred*, in two groups exported on request — `--include-deferred app`
(imports the application) and `--include-deferred theme` (reads
`base.html`; builds a starter `base.html` from this one's head and
stylesheet, with a `body.ui-v2` carrying the theme toggle). Export never
overwrites an existing file; `--force` does. `tests/unit/test_practice_kit.py`
asserts every copied path exists, every skeleton has a generator, the
export lands every entry, the generated `guide/README.md` satisfies the
guide-index gate, and the table in `new_project_practices_setup.md` equals
the manifest — regenerate that table with `--list` when the manifest
changes. Not in CI beyond the suite.
