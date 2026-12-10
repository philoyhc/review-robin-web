# Segment AD4E — The photo answer, and document scans

**Opened:** 2026-12-08 · **Theme:** the Form's photo question answered: framed in the browser, kept on the server as a JPEG, read back only by those who may see the application; a document scan kept large enough to read an A4 page · **Related:** `applydesk/guide/ad4_series.md`, `applydesk/docs/photo_field_design.md`, `utilityapps/guide/archive/segment_U4_photo_poc.md`, `applydesk/spec/applications.md`

## Opportunity

- **A photo question can be built but not answered.** The Form builder has a photo type with a ratio per question (ruling 12), but the applicant's page says "Photo upload comes later" (`me/_answer_form.html`). `submissions.ANSWERED` leaves photos out, so a *Required* photo cannot be enforced.
- **The live test needs a verification scan** (author, 2026-12-08): an applicant photographs a document, such as an ID or a letter, and the people verifying it read it. The kept size of 600 px on the longer side (`sample_data.kept_size`) suits a face, but not a page of text.
- **The pipeline exists, in Utilities.** U4 built and checked the cropper, the server's decode–orient–crop–re-encode, and authorized reading back (`utilityapps/photo_poc/`). Apply Desk keeps its own copy, as it does RRW's ID alphabet: no package imports another.

## Decision

- **A photo question gets a *Kept as* setting: *Photo* or *Document*.** *Photo* is kept at 600 px on the longer side, as now. *Document* is kept at **1754 px** on the longer side, which is an A4 page at 150 dpi: readable body text (author, 2026-12-08: "up to readable A4 page"). Choosing *Document* sets the ratio to A4, 210 : 297, which the operator may change. The setting is stored on the card and frozen with the version (AD4B).
- **The applicant frames it on the application page**, as U4 does. They drag, zoom, rotate and pinch, and the frame shows exactly what is kept. *Save draft* and *Submit* send the original file and the frame with the other answers; the field has no Save of its own. *Remove photo* clears an optional one before submit. A document's frame is drawn at its ratio within the same field width.
- **The server keeps only the processed JPEG.** It decodes JPEG, PNG, WebP or a phone's MPO, 40 Mpx at most, orients it, checks the frame lies over the image, crops and turns it, converts it to sRGB, and re-encodes it with no metadata. The upload limit is 5 MB for *Photo* and 10 MB for *Document*, since a phone's full-size picture of a page often exceeds 5 MB. The original is never kept.
- **Stored in its own table**, `application_photo`: application, question key, the JPEG's bytes, width, height and the file's name. The answer in `application.answers` holds a reference: the photo's row ID and the file's name. The bytes are not stored inline in the answers JSON, which is read whole on every page.
- **Who sees it follows the question's visibility, as any answer does** (ruling 71; author, 2026-12-08: evaluators may see a scan, so verifying can be assigned to evaluators rather than only operators). These people may read it:
  - the applicant;
  - the exercise's operators;
  - evaluators who reach the dossier, where the question is *Shown to evaluators*.

  Read through an authorized route, `private, no-store`, never a public URL.
- **Extract** keeps the file name in the cell (as specified). The images themselves are not bundled.

**Rejected:**
- **A separate *Document* question type.** It would duplicate the photo's builder, cropper and pipeline to change one number and a default ratio.
- **Accepting PDF for scans.** Ruling 3 allows no uploads beyond the photo. A PDF needs its own renderer and sanitizing, and a phone camera produces an image anyway.
- **Keeping the original file.** It carries location metadata, and anything beyond the frame was not chosen to be shown (U4).
- **Operator-only scans.** The author ruled (2026-12-08) that evaluators may verify. Where a scan should be hidden from them, the operator marks the question *Not shown*.

## Semantics

- **Drafts.** A photo is processed when the draft is saved, so a bad file is refused then with its reason, and the rest of the draft is still saved. Saving a draft with a new photo replaces the draft's earlier one, and the replaced bytes are deleted (Judgment calls). Saving without a new file keeps the photo held.
- **Submit.** A *Required* photo question needs a held photo. A submitted application's photo is never replaced. *Return to draft* (AD4D) makes it replaceable again.
- **Withdrawn.** A withdrawn application's photos are kept, as its answers are, until the retention rule applies (Open questions).
- **Blind review** (ruling 71): a photo follows the question's visibility in a blind exercise too.
- **A version's kept size is its own.** Changing *Kept as* on a later version leaves photos already kept at their size.

## Judgment calls — decided

- **A draft's replaced photo is deleted, not retired** (2026-12-08), an exception to "nothing hard-deleted" (AD2's rules): it is personal data never submitted, and keeping each discarded attempt adds risk without adding any record. The replacement is audited, without the bytes.
- **150 dpi for an A4 page** (2026-12-08): small print stays readable, and a JPEG at that size is typically 300–700 KB, small enough for the database.

## Blast radius (measured)

Taken 2026-12-08 at `aa449fa`.

| What | Count | Command |
|---|---|---|
| Non-test files naming a photo | 9 | `grep -rli photo applydesk --include=*.py --include=*.html \| grep -v tests` |
| Non-test readers of `submissions.ANSWERED` | 3 | `grep -rn "ANSWERED" applydesk --include=*.py \| grep -v tests` |
| Non-test modules reading `.answers` | 7 | `grep -rln "\.answers" applydesk --include=*.py \| grep -v tests` |
| Test files naming a photo | 11 | `grep -rli photo applydesk/tests` |
| Spec lines naming a photo | 9 (`applications.md`) | `grep -ci photo applydesk/spec/applications.md` |
| U4's pipeline to copy | 262 lines (`service.py`) | `wc -l utilityapps/photo_poc/service.py` |

## Status

Open; the cumulative read's base is `656bbfc`. Rungs 2–4 merged (#4438, #4439, #4440); rung 5 is the last build rung.
- Codex found five on rungs 2 and 4, all fixed with tests: a ratio or crop rounding to no pixels, an oversized intermediate crop, a body with no `Content-Length`, and pictures written before the application's lock.
- Cumulative read of rungs 2–5 (`656bbfc..`, 2026-12-08): thirteen findings, no access hole. Fixed in rung 5:
  - a photo's ratio is refused at *Save* unless two whole numbers (a `4.5` crashed a save);
  - U4's pipeline tests ported (`test_photos_pipeline.py`);
  - a drop of several files keeps the first;
  - operators get a *Not shown to evaluators* card, so a scan kept from evaluators is read somewhere;
  - the picture's alt is the question, never the file's name (blind exercises);
  - ownership is checked before the body is read;
  - the applicant's image route follows the application page off `/me`;
  - access tests for a redrafted application and a refused viewer.
- Left, as built:
  - the answer holds the file name, not the row ID the Decision names (Extract's cell and *Required* need no more);
  - choosing *Photo* resets the ratio to 4:5;
  - a crop of up to 80 Mpx is allowed, bounded but heavy;
  - the `/me` dossier page itself still opens for a redrafted application (pre-AD4E).
- Diverged: the dossier pages read the version the application answers (`extract.answered_by`), not the live form, for every answer, not only photos.

## PR ladder

1. **Plan** (this file), its README row and the series' AD4E row. Prose only.
2. **The store and the pipeline.** `application_photo` (model and migration, round-tripped on Postgres); Apply Desk's copy of U4's pipeline, sized by *Kept as*; the audit events registered. Must not touch: any page. Record rung 2's base SHA in its PR body for the cumulative read.
3. ***Kept as* in the builder.** The card's setting, A4 by default for *Document*, the kept size in the summary and in Preview, frozen with the version. Must not touch: the applicant's page.
4. **The applicant's field.** The cropper on the application page; the file and frame sent with *Save draft* and *Submit*; processing, replacement and *Remove photo*; *Required* enforced. Tests on each refusal (type, size, pixels, frame).
5. **Reading back.** The authorized image route; the photo shown on the applicant's page, the operator's dossier page and the `/me` dossier page by visibility; Extract's file name. **Last build rung:** `diff-reviewer` on the cumulative diff from rung 2's base.
6. **Close** after the author's browser check, which includes a phone photographing an A4 page: the local seed's open form gains a photo and a document question; `spec-writer` on the specs below; Status compacted; the plan archived.

## Definition of done

- An applicant frames and saves a photo with the draft, replaces it, removes an optional one, and cannot submit without a *Required* one (tests).
- *Document* keeps 1754 px on the longer side at A4 by default; *Photo* keeps 600 px; each frozen with the version (tests).
- Only the applicant, the exercise's operators, and evaluators reaching the dossier where the question is shown can read a photo; it is served `private, no-store` (tests).
- The original file is never stored; the JPEG has no metadata (tests).
- `alembic upgrade head` and `downgrade base` pass on Postgres (`ci-postgres`).
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD4E` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- **A redrafted application's photo, replaced.** After *Return to draft* (AD4D) the picture held was submitted; replacing it now overwrites it, as a draft's (Judgment calls). Recommended: keep that overwrite, since the operator chose to reopen the application and the audit records the replacement. The author decides.
- **Retention, before any real applicant's photo is kept** (PDPA; U4 and `photo_field_design.md` both left it open). Recommended: an exercise's photos are deleted a set time after it is archived, with that time set by the institution. The author decides, with whoever owns the data protection policy, before the live test.
- Answered (author, 2026-12-08): scans are kept large enough to read an A4 page; evaluators may see them, by the question's visibility.

## Out of scope

- Images in Extract's bundle: the file name only, as specified.
- Retention's own mechanism (a scheduled deletion): its own slice once the rule is set.
- PDF and other uploads: ruling 3, until Blob storage.

## Doc impact

- `applydesk/spec/applications.md` — "The Form page": the photo's *Kept as* (*Photo* / *Document*), the kept sizes and A4 default; "The lobbies and the applicant's application": answering a photo, replacing, *Remove photo*, *Required*; who reads a photo; Extract's photo cell unchanged.
- `applydesk/spec/applications.md` — "The Dossiers page" and the dossier pages: they read the version the application answers (`extract.answered_by`); the operator's *Not shown to evaluators* card; a photo's ratio refused unless two whole numbers, and unless its short side keeps at least a pixel at its *Kept as* (Codex on cordware#246).
- `applydesk/spec/architecture.md` — `application_photo`, the photo pipeline module, the image route and its access rule, the new audit events.
- `applydesk/docs/photo_field_design.md` — its open questions on storage, *Required* and removing settled, pointing at the spec.
- `applydesk/guide/ad4_series.md` — the AD4E row's plan pointer, then its archive pointer (at close).
- `applydesk/README.md` — a row for this plan while open.
