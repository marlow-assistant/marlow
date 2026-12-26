"""Weekends and holidays: which days get the later start
(docs/tasks/later-start.md).

The dates come from the `holidays` package, worked out offline. It is imported
inside the functions, never at the top: server/preferences.py imports this, and
so does the cron entrypoint, which runs on the system Python with no venv. With
the package missing or a region it no longer knows, only weekends count.

"Optional" means a different thing in each country, and only in Canada does the
package have it as a category:
- Canada: the province's optional holidays (Boxing Day in Alberta).
- US: the base is the federal holidays the state also keeps. Optional is the
  rest: the state's own (the day after Thanksgiving in California) and the
  federal ones it doesn't keep (Columbus Day there). The package's state list
  alone would be too long a base: it has every day a state marks.
- UK: none. Bank holidays are the whole list, so clients show no switch.
"""
from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache
from typing import Any

from server.log import get_logger

logger = get_logger(__name__)

# In the order clients show them. `about_url` is where someone who wants to
# read about their holidays is sent; the first two cover optional ones too.
_COUNTRIES = (
    ("CA", "Canada", "https://en.wikipedia.org/wiki/Public_holidays_in_Canada"),
    ("US", "United States", "https://en.wikipedia.org/wiki/Public_holidays_in_the_United_States"),
    ("GB", "United Kingdom", "https://www.gov.uk/bank-holidays"),
)
_COUNTRY_CODES = frozenset(code for code, _, _ in _COUNTRIES)
# Uninhabited islands: nobody's region.
_NOT_REGIONS = frozenset({"US-UM"})


def _region_names(country: str) -> dict[str, str]:
    """"CA-AB" -> "Alberta", by name."""
    import holidays

    entity = getattr(holidays, country)
    aliases = entity.get_subdivision_aliases()
    names = {f"{country}-{sub}": (aliases.get(sub) or [sub])[0] for sub in entity.subdivisions}
    return dict(sorted(
        ((code, name) for code, name in names.items() if code not in _NOT_REGIONS), key=lambda kv: kv[1]
    ))


def valid_region(region: str) -> bool:
    country = region.partition("-")[0]
    if country not in _COUNTRY_CODES:
        return False
    try:
        return region in _region_names(country)
    except Exception:
        logger.exception("could not check holiday region %r", region)
        return False


@lru_cache(maxsize=256)
def _year(region: str, year: int) -> tuple[dict[date, str], dict[date, str]]:
    """(base, optional) for one region and year; no date is in both."""
    import holidays

    country, _, sub = region.partition("-")

    def fetch(subdiv: str | None, category: str) -> dict[date, str]:
        return dict(holidays.country_holidays(country, subdiv=subdiv, years=year, categories=(category,)))

    base = fetch(sub, "public")
    extra: dict[date, str] = {}
    if country == "CA":
        extra = fetch(sub, "optional")
    elif country == "US":
        state, federal = base, fetch(None, "public")
        base = {day: name for day, name in federal.items() if day in state}
        extra = federal | state
    return base, {day: name for day, name in extra.items() if day not in base}


def is_day_off(day: date, region: str | None, include_optional: bool) -> bool:
    """Whether `day` is a weekend or a holiday in `region`. Never raises: the
    morning's jobs wait on the answer, and a wrong "no" only means on time."""
    if day.weekday() >= 5:
        return True
    if region is None:
        return False
    try:
        base, optional = _year(region, day.year)
    except Exception:
        logger.exception("no holidays for region %r; only weekends count", region)
        return False
    return day in base or (include_optional and day in optional)


def _optional_names(region: str, today: date) -> list[str]:
    """What the optional switch adds over the next year, in calendar order."""
    end = today + timedelta(days=365)
    days = _year(region, today.year)[1] | _year(region, end.year)[1]
    names = (name.removesuffix(" (observed)") for day, name in sorted(days.items()) if today <= day < end)
    # The package joins two holidays on one date with "; ".
    return list(dict.fromkeys(part for name in names for part in name.split("; ")))


def countries(today: date) -> list[dict[str, Any]]:
    """Every region a client can offer, with the names its optional switch
    adds. [] when the package is missing: clients then offer weekends only."""
    try:
        return [
            {
                "code": code,
                "name": name,
                "about_url": url,
                "regions": [
                    {"code": region, "name": label, "optional": _optional_names(region, today)}
                    for region, label in _region_names(code).items()
                ],
            }
            for code, name, url in _COUNTRIES
        ]
    except Exception:
        logger.exception("could not list holiday regions")
        return []
