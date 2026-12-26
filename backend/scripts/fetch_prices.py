import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd
import yfinance as yf

DB_PATH = Path(__file__).resolve().parent.parent / "geofinance.db"

COMMODITIES = {
    "BRENT": "BZ=F",
    "GOLD": "GC=F",
    "NATGAS": "NG=F",
}


def compute_rsi(closes: pd.Series, period: int = 14) -> pd.Series:
    delta = closes.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)

    avg_gain = gains.rolling(window=period, min_periods=period).mean()
    avg_loss = losses.rolling(window=period, min_periods=period).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS commodity_prices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            date TEXT NOT NULL,
            close REAL NOT NULL,
            mm20 REAL,
            rsi14 REAL,
            UNIQUE(symbol, date)
        )
        """
    )
    conn.commit()


def fetch_and_store() -> None:
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    for symbol, ticker in COMMODITIES.items():
        data = yf.download(ticker, period="6mo", interval="1d", auto_adjust=True, progress=False)
        if data.empty:
            print(f"[WARN] Aucune donnée pour {symbol} ({ticker})")
            continue

        closes = data["Close"].squeeze().dropna()
        mm20 = closes.rolling(window=20).mean()
        rsi14 = compute_rsi(closes, period=14)

        for dt, close_val in closes.items():
            date_str = dt.strftime("%Y-%m-%d")
            mm_val = None if pd.isna(mm20.loc[dt]) else round(float(mm20.loc[dt]), 4)
            rsi_val = None if pd.isna(rsi14.loc[dt]) else round(float(rsi14.loc[dt]), 2)

            conn.execute(
                """
                INSERT OR IGNORE INTO commodity_prices (symbol, date, close, mm20, rsi14)
                VALUES (?, ?, ?, ?, ?)
                """,
                (symbol, date_str, round(float(close_val), 4), mm_val, rsi_val),
            )

    conn.commit()
    conn.close()
    print(f"Terminé. Base SQLite prête : {DB_PATH}")


if __name__ == "__main__":
    fetch_and_store()
