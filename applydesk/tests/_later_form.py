"""An exercise whose Form follows *Create dossiers*, published and open
(segment AD4F), built through the operator's own posts as the localhost
seed builds its scenarios: one entry per (email, title, department, note)."""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence

from sqlalchemy import select

from applydesk import db, dossier_fields, form_store, local_seed
from applydesk.dossier_fields import Field
from applydesk.models import Exercise

#: The dossiers' fields, and the Form's questions drawn from them.
FIELDS = [
    Field("", "Department", "list", options="Physics, Chemistry"),
    Field("", "Note", "string"),
    Field("", "Year", "integer"),
]


def later_form(entries: Sequence[tuple[str, str, str, str]]) -> str:
    """The exercise's public ID. *Department* is pre-filled and editable
    (Physics or Chemistry), *Note* shown only, *Plain* linked to nothing;
    *Year* is a field no question draws on."""
    owner = local_seed.owner()
    client = local_seed._client()
    public_id = local_seed._make(client, "Later form")
    base = f"/operator/exercises/{public_id}"
    session = db.new_session()
    try:
        row = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
        dossier_fields.save(session, row, FIELDS, owner)
        session.commit()
    finally:
        session.close()

    form: dict[str, object] = {
        "revision": form_store.revision(public_id),
        "title": "Tell us more",
        "description": "",
        "cards": [
            local_seed._field(
                "Department", "list", options="Physics, Chemistry", prefill="d1", required=True
            ),
            local_seed._field("Note", prefill="d2", prefill_mode="show"),
            local_seed._field("Plain"),
        ],
    }
    local_seed._ok(client.post(f"{base}/form", json=form), "Form")

    def stage(name: str, *, form: bool) -> dict[str, object]:
        return {
            "name": name,
            "from": "",
            "to": "",
            "shown": True,
            "published": True,
            "form": {"receipt": False, "reminder": False} if form else None,
            "candidates": not form,
            "gates": [],
            "outcome": None,
        }

    process: dict[str, object] = {
        "revision": local_seed._revision(client.get(f"{base}/process").text),
        "stages": [stage("Dossiers", form=False), stage("Applications", form=True)],
    }
    local_seed._ok(client.post(f"{base}/process", json=process), "Process")
    out = io.StringIO()
    rows = csv.writer(out, lineterminator="\n")
    rows.writerow(["Email", "Title", "Department", "Note"])
    rows.writerows(entries)
    sent = {"action": "csv", "text": out.getvalue()}
    local_seed._ok(client.post(f"{base}/candidates", json=sent), "CSV")
    moved = client.post(f"{base}/form/move", data={"to": "open"}, follow_redirects=False)
    assert moved.headers["location"].endswith("form_said=open"), moved.headers["location"]
    return public_id
