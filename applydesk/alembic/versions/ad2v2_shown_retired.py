"""AD2V: the Shown to evaluators switch retired

Revision ID: ad2v2shownretired
Revises: ad2v1views
Create Date: 2026-12-10

Segment AD2V rung 7 (`applydesk/guide/segment_AD2V_dossier_visibility.md`):
who reads a form question or dossier field is the Visibility page's. Each
exercise whose views were never saved keeps what the switch showed as its
seed (``view_item`` rows under the view ``*``), every gate's view until
the first save: its form's questions *Shown to evaluators*, retired ones
too, so a question only an answered version asks is still read, less any
a published version kept from evaluators (its applicants were told so).
Then ``form_card.shown`` and ``dossier_field.shown`` are dropped. Dossier
fields are not seeded, as before: no evaluator page draws them.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast

import sqlalchemy as sa
from alembic import op

revision: str = "ad2v2shownretired"
down_revision: str | Sequence[str] | None = "ad2v1views"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _view_item() -> sa.TableClause:
    return sa.table(
        "view_item",
        sa.column("exercise_id", sa.Integer),
        sa.column("view", sa.String),
        sa.column("item", sa.String),
    )


def _seed(bind: sa.Connection) -> list[dict[str, object]]:
    """Each unsaved exercise's seed: its questions *Shown to evaluators*,
    less any a published version asking it kept from them, so no one reads
    an answer its applicant was told stays hidden (the cold read)."""
    card = sa.table(
        "form_card",
        sa.column("exercise_id", sa.Integer),
        sa.column("key", sa.String),
        sa.column("kind", sa.String),
        sa.column("type", sa.String),
        sa.column("label", sa.String),
        sa.column("shown", sa.Boolean),
    )
    version = sa.table(
        "form_version", sa.column("exercise_id", sa.Integer), sa.column("frozen", sa.JSON)
    )
    saved = sa.table("visibility", sa.column("exercise_id", sa.Integer))
    items = _view_item()
    done = {e for (e,) in bind.execute(sa.select(saved.c.exercise_id))} | {
        e for (e,) in bind.execute(sa.select(items.c.exercise_id).where(items.c.view == "*"))
    }
    shown: dict[int, set[str]] = {}
    for exercise_id, key, kind, of_type, label, flag in bind.execute(sa.select(card)):
        asked = kind == "field" and of_type != "text" and label and key
        if flag and asked and exercise_id not in done:
            shown.setdefault(exercise_id, set()).add(key)
    for exercise_id, frozen in bind.execute(sa.select(version)):
        kept = shown.get(exercise_id)
        if not kept or not isinstance(frozen, dict):
            continue
        cards: Any = cast(dict[str, Any], frozen).get("cards")
        for c in cast(list[Any], cards if isinstance(cards, list) else []):
            if not isinstance(c, dict):
                continue
            card_json = cast(dict[str, Any], c)
            key = card_json.get("key")
            if isinstance(key, str) and key in kept and not card_json.get("shown"):
                kept.discard(key)
    return [
        {"exercise_id": e, "view": "*", "item": k}
        for e, keys in sorted(shown.items())
        for k in sorted(keys)
    ]


def upgrade() -> None:
    rows = _seed(op.get_bind())
    if rows:
        op.bulk_insert(_view_item(), rows)
    with op.batch_alter_table("form_card") as batch:
        batch.drop_column("shown")
    with op.batch_alter_table("dossier_field") as batch:
        batch.drop_column("shown")


def downgrade() -> None:
    with op.batch_alter_table("dossier_field") as batch:
        batch.add_column(
            sa.Column("shown", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    with op.batch_alter_table("form_card") as batch:
        batch.add_column(
            sa.Column("shown", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    op.execute(
        "UPDATE form_card SET shown = TRUE WHERE EXISTS (SELECT 1 FROM view_item vi"
        " WHERE vi.exercise_id = form_card.exercise_id AND vi.view = '*'"
        " AND vi.item = form_card.key)"
    )
    op.execute("DELETE FROM view_item WHERE view = '*'")
