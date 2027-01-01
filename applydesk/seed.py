"""The seeds (segment AD2A; ruling 74). `python -m applydesk.seed` builds
localhost's scenario exercises (`applydesk/local_seed.py`, segment AD2X);
`seed()` below, and the CLI's `--samples`, load the sample exercises the
tests use.

On a fresh checkout, after `alembic -c applydesk/alembic.ini upgrade head`,
`seed()` gives every sample exercise its `exercise` row, its applications
(segment AD2J) and their dossiers (AD2F), and makes one person its Owner,
allowlisted to operate (ruling 75), so every page works on localhost. That person is
Cordware's fake identity (`FAKE_AUTH_*` in `.env`), bound by its tenant
and principal ID, or the email `--owner` names, kept pending until it
signs in.

It is idempotent: a second run changes nothing. It refuses to run unless
`APP_ENV=local`, since the samples are seeds for localhost and tests,
never production (ruling 74). Tests seed through `seed()`.

Two flags (segment AD2G): `--reset` empties Apply Desk's local database
first (its Alembic history down to base and up to head, Apply Desk's own
tables only), and `--blank N` adds N blank drafts, ordinary exercises
Owned by the same person, as *New exercise* makes them.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import make_url, select, text
from sqlalchemy.orm import Session

from applydesk import (
    applications,
    cells,
    db,
    dossiers,
    exercises,
    operators,
    pairs,
    people,
    rr_store,
    sample_data,
    visibility,
)
from applydesk.models import Exercise, Person
from cordware.identity import Identity, is_local
from cordware.settings import IdentitySettings, identity_settings

#: The seed acts as the platform: the super-admin with no person row.
_PLATFORM = operators.Actor(None, is_super_admin=True, platform=True)


class SeedRefused(RuntimeError):
    """The seed was asked to run outside a local environment."""


@dataclass(frozen=True)
class SeedResult:
    owner_id: int
    exercises_added: int
    grants_added: int
    applications_added: int = 0
    dossiers_added: int = 0
    cells_added: int = 0
    pairs_added: int = 0
    gates_added: int = 0


def _fake_identity(settings: IdentitySettings) -> Identity:
    """Cordware's fake identity, as its host builds it (`cordware/identity.py`)."""
    return Identity(
        principal_id=settings.fake_auth_principal_id,
        email=settings.fake_auth_email,
        name=settings.fake_auth_name,
        provider="fake",
        is_fake=True,
        tenant_id=settings.fake_auth_tenant_id.strip() or None,
        upn=settings.fake_auth_upn.strip() or settings.fake_auth_email,
        mail=settings.fake_auth_mail.strip() or settings.fake_auth_email,
    )


def seed(
    session: Session,
    owner_email: str | None = None,
    settings: IdentitySettings | None = None,
    *,
    record_settings: bool = True,
) -> SeedResult:
    """Give each sample exercise its row and its Owner; commit. Refused
    outside `APP_ENV=local`. Everything goes through `people` and
    `operators`, so seeded rows are matched and audited as any others
    (cold read): the person is bound as a sign-in would bind them, or kept
    pending by address; admitted by no one (the seed acts as the
    platform); each exercise made with them its Owner."""
    settings = settings or identity_settings
    if not is_local(settings):
        raise SeedRefused("the seed runs only with APP_ENV=local (ruling 74)")
    if owner_email:
        owner = people.pending(session, owner_email, actor=None)
    else:
        found = people.resolve(session, _fake_identity(settings))
        if found is None:
            raise SeedRefused("the fake identity has no tenant or principal ID to bind")
        owner = found
    if not operators.may_operate(owner):
        operators.admit(session, _PLATFORM, owner)
    exercises_added = grants_added = applications_added = dossiers_added = cells_added = 0
    pairs_added = gates_added = 0
    for sample in sample_data.EXERCISES:  # the samples only, never an ordinary row (AD2G)
        exercise = session.scalar(select(Exercise).where(Exercise.public_id == sample.public_id))
        if exercise is None:
            exercise = operators.create_exercise(session, operators.Actor(owner), sample.public_id)
            exercises_added += 1
            grants_added += 1
        # Its settings too (segment AD2B), once: a later save is kept.
        if record_settings:
            exercises.record_sample(session, exercise, sample, owner)
        # Its applications (segment AD2J), each once.
        applications_added += applications.record_samples(
            session, exercise, sample_data.sample_applications(sample.public_id), owner
        )
        # And their dossiers (segment AD2F), by the IDs the samples carry.
        dossiers_added += dossiers.record_samples(session, exercise, owner)
        # Segment AD2H: its timeline stored as Process stores one, then its
        # cells against it, each once.
        cells.store_sample_timeline(session, exercise, owner)
        cells_added += cells.record_samples(session, exercise, owner)
        # Segment AD2P: its gates' pairs, proposed once by the fill.
        pairs_added += pairs.reconcile(session, exercise, owner, seeding=True).added
        # Segment AD2T: its gates' Review Robin states and progress, once,
        # counted from the pairs just stored.
        gates_added += rr_store.seed_samples(session, exercise, owner)
        # Segment AD2V: what its gates' evaluators read until its views are
        # first saved, as *Shown to evaluators* had it.
        visibility.seed_sample(session, exercise, owner)
    session.commit()
    return SeedResult(
        owner_id=owner.id,
        exercises_added=exercises_added,
        grants_added=grants_added,
        applications_added=applications_added,
        dossiers_added=dossiers_added,
        cells_added=cells_added,
        pairs_added=pairs_added,
        gates_added=gates_added,
    )


def reset(settings: IdentitySettings | None = None) -> None:
    """Empty Apply Desk's database: its own tables (its models' and its
    Alembic version table) dropped, then its history run up to head, so
    no other application's tables are touched. Not a downgrade, which
    would have to satisfy each old constraint against live data (Codex on
    #4188: two Owners of one exercise stop `ad2m2`'s downgrade). Refused
    outside `APP_ENV=local`, as the seed is."""
    from alembic import command
    from alembic.config import Config

    if not is_local(settings or identity_settings):
        raise SeedRefused("--reset runs only with APP_ENV=local (ruling 74)")
    # It destroys data, so the database must be local too, not only the
    # environment: SQLite, or a server on this machine (cold read).
    url = make_url(db.ApplyDeskSettings().database_url)
    if not (url.get_backend_name() == "sqlite" or url.host in ("localhost", "127.0.0.1", "::1")):
        raise SeedRefused("--reset empties only a SQLite file or a database on localhost")
    from applydesk import models

    engine = db.engine()
    engine.dispose()  # no pooled connection holds a table it drops
    models.Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text(f'DROP TABLE IF EXISTS "{db.VERSION_TABLE}"'))
    engine.dispose()
    config = Config(str(Path(__file__).resolve().parent / "alembic.ini"))
    command.upgrade(config, "head")


def blank(session: Session, owner_id: int, count: int) -> list[str]:
    """Add `count` blank drafts Owned by the person `owner_id`, named
    *Blank exercise 1*… after the ones already there; commit. Their
    public IDs, newest last. *New exercise*'s cap holds."""
    owner = session.get(Person, owner_id)
    if owner is None:
        raise SeedRefused("the seed's Owner is not on record")
    actor = operators.Actor(owner)
    taken = {
        name
        for name in session.scalars(select(Exercise.name).where(Exercise.created_by_id == owner_id))
        if name
    }
    made: list[str] = []
    n = 0
    while len(made) < count:
        n += 1
        name = f"Blank exercise {n}"
        if name in taken:
            continue
        try:
            made.append(exercises.make(session, actor, name).public_id)
        except exercises.Refused as why:
            session.rollback()
            raise SeedRefused(str(why)) from None
    session.commit()
    return made


#: The sample the browser check of who sees what reads (segment AD2V).
VISIBILITY_SAMPLE = "wa9juxbc2t"


def visibility_sample(session: Session, owner_id: int) -> bool:
    """Segment AD2V's browser check, on the RA sample: its views saved, so
    each gate shows its questions and what earlier gates wrote, Shortlisting
    opens Peer review's results, entry and its own reason to its applicants,
    and Office checks' too to past evaluators, Shortlisting being released
    to reviewers as well. Once; False when its views are saved already.
    Commits."""
    from datetime import UTC, datetime

    from applydesk import visibility_grid
    from applydesk.models import Outcome, OutcomeRelease
    from applydesk.models import Visibility as VisibilityRow

    exercise = session.scalar(select(Exercise).where(Exercise.public_id == VISIBILITY_SAMPLE))
    if exercise is None:
        raise SeedRefused(f"seed the samples first: {VISIBILITY_SAMPLE} is not there")
    if session.scalar(select(VisibilityRow.id).where(VisibilityRow.exercise_id == exercise.id)):
        return False
    owner = session.get(Person, owner_id)
    # Its form kept, so a ceiling may be set on a question (the browser
    # check, 2026-12-11): a published sample's Form cannot save it.
    from applydesk import form_store

    form_store.store_sample(session, exercise)
    shortlisting = session.scalar(
        select(Outcome).where(Outcome.exercise_id == exercise.id, Outcome.key == "o1")
    )
    if shortlisting is not None and not session.scalar(
        select(OutcomeRelease.id).where(
            OutcomeRelease.outcome_id == shortlisting.id, OutcomeRelease.audience == "reviewers"
        )
    ):
        session.add(
            OutcomeRelease(
                outcome_id=shortlisting.id,
                audience="reviewers",
                released_at=datetime.now(UTC),
                notified_at=datetime.now(UTC),
                released_by_id=owner_id,
            )
        )
        session.flush()
    grid = visibility_grid.grid(VISIBILITY_SAMPLE)
    offered = visibility_grid.offers(grid)
    seen = sample_data.sample_seen(VISIBILITY_SAMPLE)
    items: dict[str, list[str]] = {}
    for view in grid.views:
        if view.outcome:
            continue
        # A gate: the seeded questions and everything earlier gates wrote.
        items[view.key] = [
            it.key
            for g in grid.groups
            for it in g.items
            if (view.key, it.key) in offered and (it.key in seen or it.since >= 0)
        ]
    opens = {
        "o1:candidates": ["g1.r1", "g1.entry", "o1.reason"],
        "o1:evaluators": ["g1.r1", "g1.entry", "g2.r1", "g2.entry", "o1.reason"],
    }
    for view, keys in opens.items():
        items[view] = [k for k in keys if (view, k) in offered]
    modes = {view: "add" for view in opens}
    visibility.save(
        session,
        VISIBILITY_SAMPLE,
        visibility.revision(VISIBILITY_SAMPLE),
        items,
        modes,
        {},
        owner,
        allowed=lambda view, item: (view, item) in offered,
        ceilinged=visibility_grid.ceilinged(grid),
        outcome_views=frozenset(v.key for v in grid.views if v.outcome),
    )
    session.commit()
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m applydesk.seed",
        description=(
            "Seed Apply Desk's local database with the scenario exercises "
            "(applydesk/local_seed.py), built as Local Operator."
        ),
    )
    parser.add_argument(
        "--samples",
        action="store_true",
        help="load the sample exercises the tests use instead of the scenarios",
    )
    parser.add_argument(
        "--owner",
        metavar="EMAIL",
        help="with --samples: make this address the Owner (pending until it signs in)",
    )
    parser.add_argument(
        "--visibility",
        action="store_true",
        help=f"with --samples: save {VISIBILITY_SAMPLE}'s views for AD2V's browser check",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="empty Apply Desk's local database first (down to base, up to head)",
    )
    parser.add_argument(
        "--blank",
        metavar="N",
        type=int,
        default=0,
        help=f"add N blank drafts Owned by the same person (at most {exercises.MOST_MADE})",
    )
    args = parser.parse_args(argv)
    if not 0 <= args.blank <= exercises.MOST_MADE:
        parser.error(f"--blank takes 0 to {exercises.MOST_MADE}")
    if args.visibility and not args.samples:
        parser.error("--visibility goes with --samples: it reads the RA sample")
    if args.owner and not args.samples:
        parser.error("--owner goes with --samples: the scenarios are built as Local Operator")
    from applydesk import local_seed

    try:
        if args.reset:
            reset()
        if args.samples:
            session = db.new_session()
            try:
                result = seed(session, owner_email=args.owner)
                made = blank(session, result.owner_id, args.blank) if args.blank else []
                views = args.visibility and visibility_sample(session, result.owner_id)
            finally:
                session.close()
            said = (
                f"seeded the samples: {result.exercises_added} exercises and "
                f"{result.grants_added} Owner grants added (owner person {result.owner_id}); "
                f"{result.applications_added} applications and {result.dossiers_added} "
                "dossiers added"
            )
            if args.visibility:
                said += f"; {VISIBILITY_SAMPLE}'s views " + (
                    "saved" if views else "were saved already"
                )
        else:
            scenarios = local_seed.seed_local()
            owner = local_seed.owner()
            session = db.new_session()
            try:
                made = blank(session, owner.id, args.blank) if args.blank else []
            finally:
                session.close()
            said = "seeded: " + "; ".join(
                f"{m.name} ({m.public_id}{'' if m.made else ', there already'})" for m in scenarios
            )
            said += (
                f". The form of {local_seed.OPEN_FORM} closes "
                f"{local_seed.OPEN_FOR.days} days after it was first seeded"
            )
    except (SeedRefused, local_seed.LocalSeedRefused) as refused:
        print(f"refused: {refused}", file=sys.stderr)
        return 2
    print(
        ("reset, then " if args.reset else "")
        + said
        + (f"; {len(made)} blank drafts added" if made else "")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
