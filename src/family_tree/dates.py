"""GEDCOM 5.5.1 date parsing into a comparable range.

Every date becomes a DateRange(lo, hi) of ordinal days (proleptic Gregorian), wide enough to
contain the real date. Approximate dates get a tolerance: ABT/EST/CAL ±APPROX_YEARS,
BEF/AFT are open-ended up to OPEN_YEARS. Validation only reports an error when a rule is
broken for *every* date in the ranges, so incomplete data never produces false errors.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date

MONTHS = {m: i for i, m in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], start=1)}
APPROX_YEARS = 2
OPEN_YEARS = 100

SIMPLE_RE = re.compile(r"^(?:(\d{1,2}) )?(?:([A-Z]{3}) )?(\d{3,4})(?:/\d{2})?$")


class DateError(ValueError):
    pass


@dataclass(frozen=True)
class DateRange:
    lo: int  # ordinal day
    hi: int
    exact: bool = False

    @property
    def lo_year(self) -> int:
        return date.fromordinal(self.lo).year

    @property
    def hi_year(self) -> int:
        return date.fromordinal(self.hi).year

    def years(self) -> str:
        a, b = self.lo_year, self.hi_year
        return str(a) if a == b else f"{a}–{b}"


def _simple(text: str) -> tuple[int, int, bool]:
    m = SIMPLE_RE.match(text)
    if not m:
        raise DateError(f"unrecognised date: {text!r}")
    day, mon, year = m.group(1), m.group(2), int(m.group(3))
    if mon is None:
        if day:
            raise DateError(f"day without month: {text!r}")
        return date(year, 1, 1).toordinal(), date(year, 12, 31).toordinal(), False
    if mon not in MONTHS:
        raise DateError(f"unknown month {mon!r} in {text!r}")
    month = MONTHS[mon]
    if day is None:
        last = calendar.monthrange(year, month)[1]
        return date(year, month, 1).toordinal(), date(year, month, last).toordinal(), False
    try:
        d = date(year, month, int(day)).toordinal()
    except ValueError as e:
        raise DateError(f"invalid day in {text!r}") from e
    return d, d, True


def _shift_years(ordinal: int, years: int) -> int:
    d = date.fromordinal(ordinal)
    y = min(max(d.year + years, 1), 9999)
    return date(y, d.month, min(d.day, 28) if d.month == 2 else d.day).toordinal()


def parse_date(text: str) -> DateRange:
    """Parse a GEDCOM date value. Raises DateError for anything not in 5.5.1 syntax."""
    t = " ".join(text.upper().split())
    if not t:
        raise DateError("empty date")
    if t.startswith("(") or "(" in t:
        # date phrase: '(...)' or 'INT <date> (...)'
        inner = t.split("(", 1)[0].strip()
        if inner.startswith("INT "):
            return parse_date(inner[4:])
        raise DateError(f"date phrase without a date: {text!r}")
    for prefix in ("ABT ", "EST ", "CAL "):
        if t.startswith(prefix):
            lo, hi, _ = _simple(t[len(prefix):])
            return DateRange(_shift_years(lo, -APPROX_YEARS), _shift_years(hi, APPROX_YEARS))
    if t.startswith("BEF "):
        lo, hi, _ = _simple(t[4:])
        return DateRange(_shift_years(lo, -OPEN_YEARS), lo - 1)
    if t.startswith("AFT "):
        lo, hi, _ = _simple(t[4:])
        return DateRange(hi + 1, _shift_years(hi, OPEN_YEARS))
    m = re.match(r"^BET (.+) AND (.+)$", t)
    if m:
        a, b = _simple(m.group(1)), _simple(m.group(2))
        if a[0] > b[1]:
            raise DateError(f"BET range reversed: {text!r}")
        return DateRange(a[0], b[1])
    m = re.match(r"^FROM (.+?)(?: TO (.+))?$", t)
    if m:
        a = _simple(m.group(1))
        b = _simple(m.group(2)) if m.group(2) else a
        return DateRange(a[0], b[1])
    if t.startswith("TO "):
        b = _simple(t[3:])
        return DateRange(b[0], b[1])
    lo, hi, exact = _simple(t)
    return DateRange(lo, hi, exact)


def try_parse(text: str | None) -> DateRange | None:
    if not text:
        return None
    try:
        return parse_date(text)
    except DateError:
        return None


def years_between_min(earlier: DateRange, later: DateRange) -> float:
    """Smallest possible number of years from `earlier` to `later` (may be negative)."""
    return (later.lo - earlier.hi) / 365.2425


def years_between_max(earlier: DateRange, later: DateRange) -> float:
    return (later.hi - earlier.lo) / 365.2425


def years_overlap(a: DateRange, b: DateRange, tolerance: int = 0) -> bool:
    return a.lo_year - tolerance <= b.hi_year and b.lo_year - tolerance <= a.hi_year
