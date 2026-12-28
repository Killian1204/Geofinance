import json
import math
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

try:
    from backend.calendar_events import nearby_catalysts
except ImportError:
    from calendar_events import nearby_catalysts


def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    s = str(value).strip()
    if not s:
        return None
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


def _to_epoch(row: Dict[str, Any], is_intraday: bool) -> Optional[float]:
    if is_intraday:
        if row.get("ts") is not None:
            return float(row["ts"])
        dt = _parse_dt(row.get("datetime_utc") or row.get("date"))
        return dt.timestamp() if dt else None
    dt = _parse_dt(row.get("date"))
    return dt.timestamp() if dt else None


def _compute_metrics(rows: List[Dict[str, Any]], is_intraday: bool) -> List[Dict[str, Any]]:
    returns: List[Optional[float]] = [None]
    ranges: List[float] = []

    for i, r in enumerate(rows):
        close = float(r["close"])
        high = float(r.get("high") if r.get("high") is not None else close)
        low = float(r.get("low") if r.get("low") is not None else close)
        ranges.append(max(0.0, high - low))

        if i == 0:
            continue
        prev_close = float(rows[i - 1]["close"])
        if prev_close > 0:
            returns.append((close - prev_close) / prev_close)
        else:
            returns.append(None)

    enriched: List[Dict[str, Any]] = []
    for i, r in enumerate(rows):
        ret = returns[i]
        win_start = max(1, i - 19)
        win_rets = [x for x in returns[win_start : i + 1] if x is not None]

        z_score = 0.0
        if ret is not None and len(win_rets) >= 5:
            mean = sum(win_rets) / len(win_rets)
            var = sum((x - mean) ** 2 for x in win_rets) / (len(win_rets) - 1)
            std = math.sqrt(var)
            if std > 1e-12:
                z_score = (ret - mean) / std

        atr_start = max(0, i - 13)
        atr_slice = ranges[atr_start : i + 1]
        atr = (sum(atr_slice) / len(atr_slice)) if atr_slice else 0.0
        range_ratio = (ranges[i] / atr) if atr > 1e-12 else 1.0

        vol = r.get("volume")
        rvol = None
        if vol is not None and float(vol) > 0:
            vol_start = max(0, i - 19)
            vols = [
                float(rows[j]["volume"])
                for j in range(vol_start, i + 1)
                if rows[j].get("volume") is not None and float(rows[j]["volume"]) > 0
            ]
            if len(vols) >= 3:
                avg_vol = sum(vols) / len(vols)
                if avg_vol > 1e-12:
                    rvol = float(vol) / avg_vol

        abs_z = abs(z_score)
        vol_factor = max(0.0, (rvol - 1.0) * 0.4) if rvol is not None else 0.0
        range_factor = max(0.0, (range_ratio - 1.0) * 0.35)
        shock_score = round(
            min(100.0, abs_z * 22.0 + vol_factor * 15.0 + range_factor * 15.0), 1
        )

        item = dict(r)
        item["epoch"] = _to_epoch(r, is_intraday)
        item["return_pct"] = round(ret * 100.0, 2) if ret is not None else 0.0
        item["z_score"] = round(z_score, 2)
        item["atr_ratio"] = round(range_ratio, 2)
        item["rvol"] = round(rvol, 2) if rvol is not None else None
        item["shock_score"] = shock_score
        enriched.append(item)

    return enriched


def _load_candles(
    conn: sqlite3.Connection, symbol: str, timeframe: str, limit: int = 300
) -> Tuple[List[Dict[str, Any]], bool]:
    sym = symbol.upper()
    if timeframe == "1d":
        rows = conn.execute(
            """
            SELECT date, open, high, low, close, volume, mm20, rsi14
            FROM commodity_prices
            WHERE symbol = ?
            ORDER BY date DESC
            LIMIT ?
            """,
            (sym, limit),
        ).fetchall()
        return [dict(r) for r in reversed(rows)], False

    exists = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='prices_intraday'"
    ).fetchone()
    if not exists:
        return [], True

    rows = conn.execute(
        """
        SELECT ts, datetime_utc, open, high, low, close, volume
        FROM prices_intraday
        WHERE symbol = ? AND timeframe = ?
        ORDER BY ts DESC
        LIMIT ?
        """,
        (sym, timeframe, limit),
    ).fetchall()
    return [dict(r) for r in reversed(rows)], True


def _peer_moves(
    conn: sqlite3.Connection,
    symbol: str,
    timeframe: str,
    target_epoch: Optional[float],
    target_date: Optional[str],
) -> List[Dict[str, Any]]:
    sym = symbol.upper()
    peers: List[Dict[str, Any]] = []

    if timeframe == "1d" and target_date:
        rows = conn.execute(
            """
            SELECT symbol, date, close
            FROM commodity_prices
            WHERE symbol != ? AND date <= ?
            ORDER BY symbol, date DESC
            """,
            (sym, target_date),
        ).fetchall()
        by_sym: Dict[str, List[sqlite3.Row]] = {}
        for r in rows:
            by_sym.setdefault(r["symbol"], []).append(r)
            if len(by_sym[r["symbol"]]) > 2:
                by_sym[r["symbol"]].pop()

        for p_sym, pair in by_sym.items():
            if len(pair) == 2 and pair[1]["close"]:
                curr, prev = float(pair[0]["close"]), float(pair[1]["close"])
                pct = ((curr - prev) / prev) * 100.0
                peers.append({"symbol": p_sym, "return_pct": round(pct, 2)})
        return peers

    if target_epoch is not None:
        exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='prices_intraday'"
        ).fetchone()
        if not exists:
            return peers
        rows = conn.execute(
            """
            SELECT symbol, ts, close
            FROM prices_intraday
            WHERE symbol != ? AND timeframe = ? AND ts <= ?
            ORDER BY symbol, ts DESC
            """,
            (sym, timeframe, int(target_epoch)),
        ).fetchall()
        by_sym = {}
        for r in rows:
            by_sym.setdefault(r["symbol"], []).append(r)
            if len(by_sym[r["symbol"]]) > 2:
                by_sym[r["symbol"]].pop()
        for p_sym, pair in by_sym.items():
            if len(pair) == 2 and pair[1]["close"]:
                curr, prev = float(pair[0]["close"]), float(pair[1]["close"])
                pct = ((curr - prev) / prev) * 100.0
                peers.append({"symbol": p_sym, "return_pct": round(pct, 2)})
    return peers


def _score_articles(
    conn: sqlite3.Connection,
    symbol: str,
    target_epoch: Optional[float],
    window_hours: int,
) -> List[Dict[str, Any]]:
    exists = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='news_articles'"
    ).fetchone()
    if not exists:
        return []

    cols = {r["name"] for r in conn.execute("PRAGMA table_info(news_articles)").fetchall()}
    date_col = "published_at" if "published_at" in cols else "published"
    rows = conn.execute(
        f"""
        SELECT id, title, summary, url, source, theme, impact, commodities_json, {date_col} AS pub_dt
        FROM news_articles
        ORDER BY id DESC
        LIMIT 300
        """
    ).fetchall()

    impact_weight = {"high": 3.0, "medium": 1.8, "low": 1.0}
    scored: List[Dict[str, Any]] = []
    sym = symbol.upper()

    for r in rows:
        item = dict(r)
        commodities = json.loads(item.pop("commodities_json") or "[]")
        pub_dt = _parse_dt(item.pop("pub_dt"))
        pub_epoch = pub_dt.timestamp() if pub_dt else None

        delta_hours: Optional[float] = None
        proximity = 0.4
        if target_epoch is not None and pub_epoch is not None:
            delta_hours = round((pub_epoch - target_epoch) / 3600.0, 1)
            abs_h = abs(delta_hours)
            if abs_h > window_hours * 3:
                continue
            proximity = max(0.1, 1.0 - (abs_h / float(max(1, window_hours * 3))))

        sym_match = 1.4 if sym in commodities else 1.0
        theme = (item.get("theme") or "other").lower()
        theme_boost = 1.3 if theme in ("geopolitics", "energy", "weather_supply") else 1.0
        imp = (item.get("impact") or "low").lower()

        relevance = round(proximity * impact_weight.get(imp, 1.0) * sym_match * theme_boost, 2)
        scored.append(
            {
                "id": item["id"],
                "title": item["title"],
                "summary": item["summary"],
                "url": item["url"],
                "source": item["source"],
                "theme": theme,
                "impact": imp,
                "commodities": commodities,
                "delta_hours": delta_hours,
                "relevance": relevance,
            }
        )

    scored.sort(key=lambda x: x["relevance"], reverse=True)
    return scored[:6]


def explain_candle(
    conn: sqlite3.Connection,
    symbol: str,
    timeframe: str = "1d",
    ts: Optional[float] = None,
    window_hours: int = 24,
) -> Dict[str, Any]:
    sym = symbol.upper()
    raw_rows, is_intraday = _load_candles(conn, sym, timeframe, limit=300)
    if not raw_rows:
        return {
            "symbol": sym,
            "timeframe": timeframe,
            "found": False,
            "message": "Aucune bougie disponible pour ce symbole/timeframe.",
        }

    enriched = _compute_metrics(raw_rows, is_intraday)

    shock_candidates = sorted(
        [
            {
                "time": r.get("ts") if is_intraday else r.get("date"),
                "epoch": r.get("epoch"),
                "return_pct": r.get("return_pct"),
                "z_score": r.get("z_score"),
                "shock_score": r.get("shock_score"),
            }
            for r in enriched
            if r.get("epoch") is not None
        ],
        key=lambda x: x["shock_score"],
        reverse=True,
    )[:8]

    selected = enriched[-1]
    if ts is not None:
        selected = min(
            enriched,
            key=lambda r: abs((r.get("epoch") or 0.0) - float(ts)),
        )

    target_epoch = selected.get("epoch")
    target_date = selected.get("date")
    peers = _peer_moves(conn, sym, timeframe, target_epoch, target_date)
    top_news = _score_articles(conn, sym, target_epoch, window_hours)

    target_dt_str = selected.get("datetime_utc") or selected.get("date")
    catalysts = nearby_catalysts(sym, target_dt_str, window_hours=window_hours)
    calendar_score = sum((2.6 if c["symbol_match"] else 1.2) for c in catalysts)

    # Hypothèses explicatives pondérées
    geo_score = sum(n["relevance"] for n in top_news if n["theme"] == "geopolitics")
    supply_score = (
        sum(n["relevance"] for n in top_news if n["theme"] in ("energy", "weather_supply"))
        + sum(
            (2.6 if c["symbol_match"] else 1.2)
            for c in catalysts
            if c["theme"] in ("energy", "weather_supply")
        )
    )
    macro_score = (
        sum(n["relevance"] for n in top_news if n["theme"] == "macro_rates")
        + sum(
            (2.6 if c["symbol_match"] else 1.2)
            for c in catalysts
            if c["theme"] == "macro_rates"
        )
    )

    same_dir_peers = [
        p
        for p in peers
        if (p["return_pct"] >= 0) == (selected["return_pct"] >= 0)
        and abs(p["return_pct"]) >= 0.4
    ]
    contagion_score = len(same_dir_peers) * 2.2

    unexplained_score = max(
        1.0,
        5.5
        - (geo_score + supply_score + macro_score + contagion_score + calendar_score)
        * 0.35,
    )
    total = (
        geo_score
        + supply_score
        + macro_score
        + contagion_score
        + calendar_score
        + unexplained_score
    )

    hypotheses = [
        {
            "driver": "Géopolitique / Risque d'approvisionnement",
            "confidence_pct": round((geo_score / total) * 100),
            "rationale": "Articles géopolitiques proches de la fenêtre temporelle.",
        },
        {
            "driver": "Fondamentaux Énergie / Stocks / Météo",
            "confidence_pct": round((supply_score / total) * 100),
            "rationale": "Actualités et catalyseurs calendrier liés à l'offre, la production ou la météo.",
        },
        {
            "driver": "Macro / Taux / Devises",
            "confidence_pct": round((macro_score / total) * 100),
            "rationale": "Signaux macroéconomiques, monétaires ou publications officielles.",
        },
        {
            "driver": "Contagion inter-marchés",
            "confidence_pct": round((contagion_score / total) * 100),
            "rationale": (
                f"Mouvement aligné avec {', '.join(p['symbol'] for p in same_dir_peers)}."
                if same_dir_peers
                else "Mouvement plutôt spécifique à l'actif."
            ),
        },
        {
            "driver": "Liquidité / Flux / Non attribué",
            "confidence_pct": round((unexplained_score / total) * 100),
            "rationale": "Part non expliquée par les flux RSS/calendrier/prix en base.",
        },
    ]
    hypotheses.sort(key=lambda h: h["confidence_pct"], reverse=True)

    return {
        "symbol": sym,
        "timeframe": timeframe,
        "found": True,
        "candle": {
            "time": selected.get("ts") if is_intraday else selected.get("date"),
            "datetime": selected.get("datetime_utc") or selected.get("date"),
            "open": selected.get("open"),
            "high": selected.get("high"),
            "low": selected.get("low"),
            "close": selected.get("close"),
            "volume": selected.get("volume"),
            "return_pct": selected.get("return_pct"),
            "z_score": selected.get("z_score"),
            "atr_ratio": selected.get("atr_ratio"),
            "rvol": selected.get("rvol"),
            "shock_score": selected.get("shock_score"),
        },
        "peers": peers,
        "hypotheses": hypotheses,
        "evidence_news": top_news,
        "calendar_catalysts": catalysts,
        "top_shocks": shock_candidates,
    }
