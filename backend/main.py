import json
import sqlite3
from pathlib import Path
from typing import Any, List, Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

try:
    from backend.alerts import compute_geopolitical_spike
except ImportError:
    from alerts import compute_geopolitical_spike

try:
    from backend.attribution import explain_candle
except ImportError:
    from attribution import explain_candle

DB_PATH = Path(__file__).resolve().parent / "geofinance.db"

app = FastAPI(title="géofinance API", version="0.5.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_connection() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise HTTPException(
            status_code=500,
            detail="Base SQLite introuvable. Lance fetch_prices.py.",
        )
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {row["name"] for row in rows}


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def _compute_sma_rsi(items: list[dict[str, Any]]) -> None:
    closes = [float(x["close"]) for x in items if x.get("close") is not None]
    if not closes:
        return

    gains: list[float] = []
    losses: list[float] = []

    for i, item in enumerate(items):
        if i >= 19:
            win = closes[i - 19 : i + 1]
            item["mm20"] = round(sum(win) / 20.0, 4)
        else:
            item["mm20"] = None

        if i == 0:
            item["rsi14"] = None
            continue

        delta = closes[i] - closes[i - 1]
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))
        if i >= 14:
            avg_gain = sum(gains[-14:]) / 14.0
            avg_loss = sum(losses[-14:]) / 14.0
            if avg_loss == 0:
                item["rsi14"] = 100.0
            else:
                rs = avg_gain / avg_loss
                item["rsi14"] = round(100.0 - (100.0 / (1.0 + rs)), 2)
        else:
            item["rsi14"] = None


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "project": "geofinance"}


@app.get("/api/status")
def api_status() -> dict:
    log_path = Path(__file__).resolve().parent / "logs" / "refresh.log"
    last_log_line = None
    if log_path.exists():
        lines = log_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        if lines:
            last_log_line = lines[-1]

    conn = get_connection()
    try:
        counts = {}
        for tbl in ("commodity_prices", "prices_intraday", "news_articles"):
            if _table_exists(conn, tbl):
                counts[tbl] = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            else:
                counts[tbl] = 0
    finally:
        conn.close()

    return {
        "status": "ok",
        "db_exists": DB_PATH.exists(),
        "tables": counts,
        "last_refresh_log": last_log_line,
    }


@app.get("/api/commodities")
def list_commodities() -> List[dict]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT
                symbol,
                COUNT(*) AS points,
                MIN(date) AS start_date,
                MAX(date) AS end_date
            FROM commodity_prices
            GROUP BY symbol
            ORDER BY symbol
            """
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


@app.get("/api/prices/{symbol}")
def get_prices(
    symbol: str,
    timeframe: str = Query(default="1d", pattern="^(1m|5m|15m|1h|4h|1d)$"),
    limit: int = Query(default=240, ge=1, le=2000),
) -> dict:
    normalized = symbol.upper()
    conn = get_connection()
    try:
        if timeframe != "1d":
            if not _table_exists(conn, "prices_intraday"):
                return {
                    "symbol": normalized,
                    "timeframe": timeframe,
                    "unsupported_timeframe": True,
                    "count": 0,
                    "items": [],
                }

            rows = conn.execute(
                """
                SELECT ts, datetime_utc, open, high, low, close, volume
                FROM prices_intraday
                WHERE symbol = ? AND timeframe = ?
                ORDER BY ts DESC
                LIMIT ?
                """,
                (normalized, timeframe, limit),
            ).fetchall()

            if not rows:
                return {
                    "symbol": normalized,
                    "timeframe": timeframe,
                    "unsupported_timeframe": True,
                    "count": 0,
                    "items": [],
                }

            items: list[dict[str, Any]] = []
            for row in reversed(rows):
                item = dict(row)
                item["time"] = int(item["ts"])
                item["date"] = item["datetime_utc"]
                items.append(item)

            _compute_sma_rsi(items)

            return {
                "symbol": normalized,
                "timeframe": timeframe,
                "unsupported_timeframe": False,
                "count": len(items),
                "items": items,
            }

        cols = _table_columns(conn, "commodity_prices")
        select_cols = ["date"]
        for col in ("open", "high", "low", "close", "volume", "mm20", "rsi14"):
            if col in cols:
                select_cols.append(col)

        rows = conn.execute(
            f"""
            SELECT {", ".join(select_cols)}
            FROM commodity_prices
            WHERE symbol = ?
            ORDER BY date DESC
            LIMIT ?
            """,
            (normalized, limit),
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        raise HTTPException(status_code=404, detail=f"Symbole inconnu : {normalized}")

    items = []
    for row in reversed(rows):
        item = dict(row)
        close_val = item.get("close")
        if close_val is not None:
            item.setdefault("open", close_val)
            item.setdefault("high", close_val)
            item.setdefault("low", close_val)
        item["time"] = item["date"]
        items.append(item)

    return {
        "symbol": normalized,
        "timeframe": timeframe,
        "unsupported_timeframe": False,
        "count": len(items),
        "items": items,
    }


@app.get("/api/news")
def list_news(
    theme: Optional[str] = Query(default=None),
    impact: Optional[str] = Query(default=None),
    symbol: Optional[str] = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
) -> List[dict]:
    conn = get_connection()
    try:
        if not _table_exists(conn, "news_articles"):
            return []

        query = """
            SELECT id, url, title, published, source, summary, theme, impact, commodities_json
            FROM news_articles
            WHERE 1=1
        """
        params: list = []

        if theme:
            query += " AND theme = ?"
            params.append(theme.lower())
        if impact:
            query += " AND impact = ?"
            params.append(impact.lower())

        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)

        rows = conn.execute(query, params).fetchall()
    finally:
        conn.close()

    results = []
    for row in rows:
        item = dict(row)
        commodities = json.loads(item.pop("commodities_json") or "[]")
        if symbol and symbol.upper() not in commodities:
            continue
        item["commodities"] = commodities
        results.append(item)
    return results


@app.get("/api/alerts")
def get_alerts(
    threshold: int = Query(default=3, ge=1, le=100),
    window_hours: int = Query(default=24, ge=1, le=168),
    geopolitics_only: bool = False,
    limit: int = Query(default=200, ge=1, le=1000),
) -> dict:
    conn = get_connection()
    try:
        if not _table_exists(conn, "news_articles"):
            articles = []
        else:
            cols = _table_columns(conn, "news_articles")
            date_col = "published_at" if "published_at" in cols else "published"
            rows = conn.execute(
                f"""
                SELECT title, summary, theme, impact, {date_col} AS published_at
                FROM news_articles
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            articles = [dict(row) for row in rows]
    finally:
        conn.close()

    spike = compute_geopolitical_spike(
        articles=articles,
        threshold=threshold,
        window_hours=window_hours,
        geopolitics_only=geopolitics_only,
    )
    return {"alerts": [spike]}


@app.get("/api/candles/{symbol}/explain")
def get_candle_explanation(
    symbol: str,
    timeframe: str = Query(default="1d", pattern="^(1m|5m|15m|1h|4h|1d)$"),
    ts: Optional[float] = Query(default=None),
    window_hours: int = Query(default=24, ge=1, le=168),
) -> dict:
    conn = get_connection()
    try:
        return explain_candle(
            conn=conn,
            symbol=symbol,
            timeframe=timeframe,
            ts=ts,
            window_hours=window_hours,
        )
    finally:
        conn.close()


@app.get("/api/compare")
def compare_commodities(
    symbols: str = Query(default="BRENT,GOLD,NATGAS"),
    timeframe: str = Query(default="1d", pattern="^(1m|5m|15m|1h|4h|1d)$"),
    limit: int = Query(default=120, ge=10, le=1000),
) -> dict:
    requested = [s.strip().upper() for s in symbols.split(",") if s.strip()]
    if not requested:
        requested = ["BRENT", "GOLD", "NATGAS"]

    conn = get_connection()
    series: dict[str, list[dict]] = {}
    try:
        for sym in requested:
            if timeframe == "1d":
                rows = conn.execute(
                    """
                    SELECT date AS label, close
                    FROM commodity_prices
                    WHERE symbol = ?
                    ORDER BY date DESC
                    LIMIT ?
                    """,
                    (sym, limit),
                ).fetchall()
            else:
                if not _table_exists(conn, "prices_intraday"):
                    series[sym] = []
                    continue
                rows = conn.execute(
                    """
                    SELECT datetime_utc AS label, close
                    FROM prices_intraday
                    WHERE symbol = ? AND timeframe = ?
                    ORDER BY ts DESC
                    LIMIT ?
                    """,
                    (sym, timeframe, limit),
                ).fetchall()

            ordered = [dict(r) for r in reversed(rows)]
            if not ordered:
                series[sym] = []
                continue

            base = float(ordered[0]["close"])
            if base <= 0:
                series[sym] = []
                continue

            series[sym] = [
                {
                    "label": r["label"],
                    "close": float(r["close"]),
                    "pct": round(((float(r["close"]) - base) / base) * 100.0, 2),
                }
                for r in ordered
            ]
    finally:
        conn.close()

    return {
        "timeframe": timeframe,
        "limit": limit,
        "series": series,
    }
