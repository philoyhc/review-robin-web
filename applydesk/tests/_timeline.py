"""A sample's timeline changed for one test (segment AD2H): the seed stores
each sample's timeline (`cells.store_sample_timeline`), so the pages read it
from the store, not the code. This sets both, so a test that reshapes a
sample reads its reshaped timeline either way. Its pairs are the fill's,
as the reshaped gates draw them, since no write reconciled the stored
ones (segment AD2P rung 3; rung 4 reconciles on Process's save)."""

from __future__ import annotations

import pytest

from applydesk import pairs, stages


def patch_sample_timeline(
    monkeypatch: pytest.MonkeyPatch, exercise_id: str, timeline: tuple[stages.Stage, ...]
) -> None:
    monkeypatch.setitem(stages._STAGES, exercise_id, timeline)  # pyright: ignore[reportPrivateUsage]  -- a test's sample
    real = stages._stored_stages  # pyright: ignore[reportPrivateUsage]  -- wrapped, not replaced

    def stored(public_id: str) -> tuple[stages.Stage, ...] | None:
        if public_id == exercise_id:
            return stages.form_keyed(timeline, exercise_id)
        return real(public_id)

    monkeypatch.setattr(stages, "_stored_stages", stored)
    kept = pairs.stored

    def stored_pairs(
        public_id: str, gate_key: str
    ) -> dict[str, list[tuple[str, str, str, int]]] | None:
        return None if public_id == exercise_id else kept(public_id, gate_key)

    monkeypatch.setattr(pairs, "stored", stored_pairs)
