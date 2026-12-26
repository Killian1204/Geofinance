from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            dt = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_geopolitical_spike(
    articles: list[dict[str, Any]],
    threshold: int = 3,
    window_hours: int = 24,
    geopolitics_only: bool = False,
) -> dict[str, Any]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=window_hours)

    high_24h = []
    for art in articles:
        if (art.get("impact") or "").lower() != "high":
            continue
        if geopolitics_only and (art.get("theme") or "").lower() != "geopolitics":
            continue
        dt = _parse_dt(art.get("published_at"))
        if dt and dt >= cutoff:
            high_24h.append(art)

    count = len(high_24h)
    by_theme: dict[str, int] = {}
    for art in high_24h:
        theme = (art.get("theme") or "other").lower()
        by_theme[theme] = by_theme.get(theme, 0) + 1

    triggered = count >= threshold
    return {
        "code": "geopolitical_spike",
        "triggered": triggered,
        "severity": "high" if triggered else "none",
        "count_24h": count,
        "threshold": threshold,
        "window_hours": window_hours,
        "by_theme": by_theme,
        "sample_titles": [a.get("title") for a in high_24h[:5] if a.get("title")],
    }
