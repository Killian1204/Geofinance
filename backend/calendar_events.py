from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional


RECURRING_CATALYSTS = [
    {
        "code": "EIA_CRUDE",
        "title": "EIA Weekly Petroleum Status Report",
        "weekday": 2,  # Mercredi (UTC)
        "hour_utc": 15,
        "minute_utc": 30,
        "theme": "energy",
        "impact": "high",
        "commodities": ["BRENT", "WTI"],
    },
    {
        "code": "EIA_NATGAS",
        "title": "EIA Weekly Natural Gas Storage Report",
        "weekday": 3,  # Jeudi (UTC)
        "hour_utc": 15,
        "minute_utc": 30,
        "theme": "weather_supply",
        "impact": "high",
        "commodities": ["NATGAS"],
    },
    {
        "code": "US_NFP",
        "title": "US Non-Farm Payrolls (1st Friday)",
        "weekday": 4,  # Vendredi (UTC)
        "hour_utc": 13,
        "minute_utc": 30,
        "theme": "macro_rates",
        "impact": "high",
        "commodities": ["GOLD", "BRENT", "NATGAS"],
        "first_friday_only": True,
    },
]


def _parse_utc(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    s = str(value).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(s, fmt)
                break
            except ValueError:
                dt = None
        if dt is None:
            return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def nearby_catalysts(
    symbol: str,
    target_dt_str: Optional[str],
    window_hours: int = 24,
) -> List[Dict[str, Any]]:
    target = _parse_utc(target_dt_str)
    if target is None:
        return []

    sym = symbol.upper()
    results: List[Dict[str, Any]] = []

    for day_offset in range(-3, 4):
        candidate_day = (target + timedelta(days=day_offset)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        for cat in RECURRING_CATALYSTS:
            if candidate_day.weekday() != cat["weekday"]:
                continue
            if cat.get("first_friday_only") and candidate_day.day > 7:
                continue

            event_dt = candidate_day.replace(
                hour=cat["hour_utc"], minute=cat["minute_utc"]
            )
            delta_hours = round((event_dt - target).total_seconds() / 3600.0, 1)
            if abs(delta_hours) <= max(window_hours, 12):
                matched = sym in cat["commodities"]
                results.append(
                    {
                        "code": cat["code"],
                        "title": cat["title"],
                        "theme": cat["theme"],
                        "impact": cat["impact"],
                        "event_utc": event_dt.strftime("%Y-%m-%d %H:%M UTC"),
                        "delta_hours": delta_hours,
                        "symbol_match": matched,
                    }
                )

    results.sort(key=lambda x: (not x["symbol_match"], abs(x["delta_hours"])))
    return results[:5]
