import sqlite3
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

DB_PATH = Path(__file__).resolve().parent / "geofinance.db"

app = FastAPI(title="géofinance API", version="0.1.0")

# Autorise le futur frontend React (Vite tourne souvent sur le port 5173)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_connection() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise HTTPException(status_code=500, detail="Base SQLite introuvable. Lance fetch_prices.py.")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "project": "geofinance"}


@app.get("/api/commodities")
def list_commodities() -> list[dict]:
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

    # On remet dans l'ordre chronologique pour tracer un graphique propre
    items = [dict(row) for row in reversed(rows)]
    return {
        "symbol": normalized,
        "count": len(items),
        "items": items,
    }
