"""Review Robin as Apply Desk reaches it (segment AD2T): the one seam the
gate's steps go through, so AD6's real calls replace this module's body
and nothing else.

Until AD6 Review Robin is simulated here, on the server (ruling 55): it
knows the sample gates' sessions as their sample has them, and reports
each evaluator's progress as that share of their pairs. A session it does
not know has not opened."""

from __future__ import annotations

import re
from dataclasses import dataclass

#: What the simulated Review Robin reports for each sample gate's session
#: (ruling 14's states, segment AD1M's lines), by exercise and gate. Its
#: line gives the share of each evaluator's pairs reported done.
_SAMPLE: dict[str, dict[str, tuple[str, str]]] = {
    "wa9juxbc2t": {
        "g1": ("Results in", "100 of 100 reviewed"),
        "g2": ("Results in", "100 of 100 reviewed"),
    },
    "k7mfr3pq8z": {
        "g1": ("Sent", "3 of 5 reviewed"),
        "g2": ("Closed", "4 of 4 reviewed"),
        "g3": ("Detached", "2 of 4 reviewed when unlinked"),
    },
}

#: The sample's labels as stored states (`models.RR_STATES`).
_STATE = {"Results in": "results_in", "Closed": "closed", "Detached": "detached"}


@dataclass(frozen=True)
class Report:
    """What a pull reads: the session's state (one of `models.RR_STATES`)
    and each evaluator's reviews done, by person ID."""

    state: str
    done: dict[int, int]


def pull(exercise_id: str, gate_key: str, held: dict[int, int]) -> Report | None:
    """Review Robin's report of a gate's session, given each paired
    evaluator's pairs by person ID; None for a session it does not know."""
    known = _SAMPLE.get(exercise_id, {}).get(gate_key)
    if known is None:
        return None
    label, line = known
    found = re.match(r"\s*(\d+) of (\d+)", line)
    if label in ("Results in", "Closed"):
        share = 1.0
    elif found and int(found.group(2)):
        share = int(found.group(1)) / int(found.group(2))
    else:
        share = 0.0
    state = _STATE.get(label) or ("opened" if line else "sent")
    return Report(state=state, done={p: round(n * share) for p, n in held.items()})
