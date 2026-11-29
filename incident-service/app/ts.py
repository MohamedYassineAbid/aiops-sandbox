"""Timestamp helpers: every stored timestamp is normalized to UTC 'YYYY-MM-DDTHH:MM:SSZ'
so SQL string comparison (BETWEEN) is correct."""
import re
from datetime import datetime, timezone

_FRAC = re.compile(r"(\.\d{1,6})\d*")


def parse(value: str) -> datetime:
    """Parse RFC3339/ISO-8601 incl. 'Z' and nanosecond fractions (Alertmanager sends those)."""
    v = value.strip().replace("Z", "+00:00")
    v = _FRAC.sub(lambda m: m.group(1), v, count=1)
    dt = datetime.fromisoformat(v)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def fmt(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def norm(value: str) -> str:
    return fmt(parse(value))


def now() -> str:
    return fmt(datetime.now(timezone.utc))
