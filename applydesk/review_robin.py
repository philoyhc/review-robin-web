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


def pull(
    exercise_id: str, gate_key: str, held: dict[int, int], session_round: int = 1
) -> Report | None:
    """Review Robin's report of a gate's session, given each paired
    evaluator's pairs by person ID; None for a session it does not know.
    It knows each sample gate's first session alone: a detached sample
    gate's new one (segment AD6D) keeps whatever state it was last given."""
    if session_round > 1:
        return None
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


@dataclass(frozen=True)
class Receipt:
    """Review Robin's answer to a transfer (`spec/handoffs.md` §5, §6a):
    ``created`` for a set-up or a first send, ``updated`` for a re-send,
    and the session's Session Home."""

    status: str
    session_home_url: str


def transfer(
    kind: str, transfer_id: str, creating: str, name: str, code: str, files: dict[str, str]
) -> Receipt:
    """Hand a gate's session to Review Robin: ``set_up`` makes an empty
    draft, ``send`` a draft with its rosters, ``resend`` replaces a draft's
    files, naming the ``creating`` transfer (§6a). Simulated until AD6:
    Apply Desk has already refused what Review Robin would, so every
    transfer is received, and its Session Home is found by code."""
    del transfer_id, name, files  # what AD6 sends
    status = "updated" if creating else "created"
    return Receipt(status=status, session_home_url=f"/operator/sessions/by-code/{code}")
