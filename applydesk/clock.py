"""Apply Desk's one clock and its date words (segment AD2B rung 4,
AD-40 and AD-97).

Today is the wall clock's, in the exercise's own timezone, so a stage's
state turns at its local midnight. A sample exercise's is a fixed day,
`FROZEN`: its stages, outcomes and gates are dated around it (the model
exercise is mid Stage 3, ruling 30). Pages ask `sample_data.today` and
`sample_data.midday`, which know a sample from an ordinary exercise.

Every page words a date through here:
- `short(d)`: a day within its context's year, "4 Dec";
- `short_at(at, zone)`: a stored moment's day in the zone, "4 Dec";
- `span(a, b)`: a range, its year said once, "1–30 Sep 2026",
  "1 Sep – 4 Dec 2026", "30 Dec 2026 – 4 Jan 2027";
- `day_and_time(at, zone)`: a stored moment as applicants read it,
  "4 Dec 2026, 09:12", in the zone;
- `stamp(at, zone)`: a stored moment, "2026-08-04 09:12", in the zone.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

#: The operator settings' default zone (`sample_data.DEFAULT_TIMEZONE`).
DEFAULT_ZONE = "Asia/Singapore"
#: The sample's today: the day its stages, outcomes and gates are dated around.
SAMPLE_TODAY = date(2026, 11, 17)
#: Today in a sample exercise (None: the wall clock's there too).
FROZEN: date | None = SAMPLE_TODAY


def today(zone: str, *, sample: bool = False) -> date:
    """Today, in `zone` (an IANA name); a ``sample`` exercise's fixed day."""
    if sample and FROZEN is not None:
        return FROZEN
    return datetime.now(ZoneInfo(zone)).date()


def midday(zone: str, *, sample: bool = False) -> datetime:
    """Midday of `today`, naive, as stage dates are."""
    return datetime.combine(today(zone, sample=sample), time(12))


def wall(zone: str, *, sample: bool = False, at: datetime | None = None) -> datetime:
    """The time on the wall in `zone`, naive and to the minute, as a form's
    close is held (segment AD3): ``at``, a zoned moment, else now; midday of
    a ``sample`` exercise's fixed day."""
    if at is None and sample and FROZEN is not None:
        return midday(zone, sample=True)
    there = (at or datetime.now(UTC)).astimezone(ZoneInfo(zone))
    return there.replace(tzinfo=None, second=0, microsecond=0)


def moment(zone: str, *, sample: bool = False) -> datetime:
    """Now, as a stored moment (UTC): what a release opens against (segment
    AD7A); midday of a ``sample`` exercise's fixed day."""
    if sample and FROZEN is not None:
        return at_wall(midday(zone, sample=True), zone)
    return datetime.now(UTC)


def aware(at: datetime) -> datetime:
    """A stored moment, zoned: a naive one is UTC, as `stamp`'s."""
    return at if at.tzinfo else at.replace(tzinfo=UTC)


def at_wall(there: datetime, zone: str) -> datetime:
    """A time on the wall in ``zone`` as the stored moment it stands for."""
    return there.replace(tzinfo=ZoneInfo(zone)).astimezone(UTC)


def skipped(there: datetime, zone: str) -> bool:
    """Whether no clock in ``zone`` shows this time on the wall: clocks go
    forward over it, so `at_wall` would give another hour."""
    return wall(zone, at=at_wall(there, zone)) != there


def short(d: date | datetime) -> str:
    """A day as the pages print it inside a dated context, e.g. "4 Dec"."""
    return f"{d.day} {d.strftime('%b')}"


def short_at(at: datetime, zone: str | None) -> str:
    """A stored moment's day in ``zone``, the exercise's (None: the operator
    settings' default). A naive moment is UTC, as `stamp`'s."""
    aware = at if at.tzinfo else at.replace(tzinfo=UTC)
    return short(aware.astimezone(ZoneInfo(zone or DEFAULT_ZONE)))


def span(a: date | datetime, b: date | datetime) -> str:
    """A range of days, its year said once (AD-97)."""
    if a.year != b.year:
        return f"{short(a)} {a.year} – {short(b)} {b.year}"
    if a.month != b.month:
        return f"{short(a)} – {short(b)} {b.year}"
    if a.day != b.day:
        return f"{a.day}–{short(b)} {b.year}"
    return f"{short(b)} {b.year}"


def day_and_time(at: datetime, zone: str | None) -> str:
    """A stored moment as applicants read it, e.g. "30 Dec 2026, 14:05", in
    ``zone``, the exercise's (None: the operator settings' default). A naive
    moment is UTC, as `stamp`'s."""
    aware = at if at.tzinfo else at.replace(tzinfo=UTC)
    there = aware.astimezone(ZoneInfo(zone or DEFAULT_ZONE))
    return f"{short(there)} {there.year}, {there:%H:%M}"


def stamp(at: datetime, zone: str) -> str:
    """A stored moment in `zone`, as operator pages print it. A naive
    moment is UTC (SQLite keeps no offset)."""
    aware = at if at.tzinfo else at.replace(tzinfo=UTC)
    return aware.astimezone(ZoneInfo(zone)).strftime("%Y-%m-%d %H:%M")
