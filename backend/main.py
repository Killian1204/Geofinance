import json
import sqlite3
from pathlib import Path
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

DB_PATH = Path(__file__).resolve().parent / "geofinance.db"

app = FastAPI(title="géofinance API", version="0.2.0")

# Autorise le futur frontend React (Vite tourne sur le port 5173)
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


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "project": "geofinance"}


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
def get_prices(symbol: str, limit: int = Query(default=120, ge=1, le=1000)) -> dict:
    normalized = symbol.upper()
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT date, close, mm20, rsi14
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

    items = [dict(row) for row in reversed(rows)]
    return {
        "symbol": normalized,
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
        table_exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='news_articles'"
        ).fetchone()
        if not table_exists:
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
