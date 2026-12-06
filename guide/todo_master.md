# Master todo sequence

**Open work only.** What is queued, what is filed but small, and the
order constraints between them. Nothing here is history: when a
segment closes it deletes its own entries from this file (its queue
line, any stub it shipped or absorbed, any sequencing note that named
it — the `segment-plan` skill, "Closing a segment"), and the record of
what shipped is the archived plan (`guide/archive/README.md`), its PRs
and the git log. The `## Done` section this file carried until
2026-10-05 is verbatim in `guide/archive/todo_master_done.md`.

When a segment plan exists, that plan is the day-to-day source of truth
for its own slices; this file points at it without duplicating its PR
ladder.

Two sibling registers hold the open work that is not queued here:

- `guide/post_azure_todo_checklist.md` — work **blocked on the
  institutional Azure deployment** itself, not merely unscheduled.
- `guide/deferred_consolidated.md` — work scoped but not scheduled,
  ordered by disposition.

---

## Upcoming

### Queued segments

20 is **gated on the institutional Azure deployment concluding**
(decision 2026-09-05). 14G's gate lifted on 2026-12-04, when IT granted
the notifications mailbox. 14B was retired 2026-11-02 for 14E, 14F and
14G. The host is provisioned and serving Review Robin since 2026-10-31;
whether the deployment has *concluded* (verified, the personal web app
retired) is the author's call.

**Order (author, 2026-11-12; 2026-12-06):** 14G, revised for the
mailbox.

1. **14G — Scheduled email** (unblocked 2026-12-04: application
   `Mail.Send` on one Cordware notifications mailbox, sent through by
   the host's `cordware/app_mail.py`). Sends due invitations, reminders
   and confirmations from 14E's clock, and paces bulk sends, turning the
   offset fields from prompts (14F rung 5) back into sends and the bulk
   buttons on. **Plan:** `guide/segment_14G_scheduled_email.md` (revised
   2026-12-06); order Items 1, 2, 3, 5, 4. **Before Item 2:** the author
   records U5's scope check, and rules on From / Reply-To and on one
   mailbox for every app (14G's open questions).
   **Switching `RRW_SCHEDULED_SEND` on** (14E rung 0) would fire every
   reminder already past due on every open session in one pass, after
   operators may have reminded by hand: 14G marks those skipped, not
   sent, when it turns the setting on.

### Stubs

Small items with no plan doc; each fits one PR and its reasoning fits
the PR body unless it says otherwise.

- **A linked re-send may leave an instrument's name out** (Codex on
  cordware#213, 2026-11-19; held for Apply Desk's AD6 by the author,
  2026-11-20). `app/services/linked_settings.py` checks a re-send's
  settings as if they were new: every instrument it mentions needs a
  name, so a re-send changing only a description or the response fields
  is refused whole (`422 invalid_setup`), its roster changes with it,
  though `linked_instruments.apply_owned()` keeps what a re-send omits.
  No sender reaches it today: Apply Desk's handoff and the Utilities
  proof of concept send the name every time. Make the check
  update-aware (a missing name read from the stored instrument) when
  AD6 builds the real re-send, or close this if AD6 always sends it.


### Sequencing notes

- **The email pipeline:** 14F (closed) sends by hand; 14G adds mail on
  14E's clock and makes 14C's waiting report rows live.
- **20** is independent of the email pipeline but gated on the
  deployment, so it does not interleave with other work.
