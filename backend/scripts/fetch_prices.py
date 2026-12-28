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


def _ensure_ohlc_columns(conn: sqlite3.Connection) -> None:
    existing = {
        row[1] for row in conn.execute("PRAGMA table_info(commodity_prices)").fetchall()
    }
    for col in ("open", "high", "low", "volume"):
        if col not in existing:
            conn.execute(f"ALTER TABLE commodity_prices ADD COLUMN {col} REAL")
    conn.commit()


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS commodity_prices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            date TEXT NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL NOT NULL,
            volume REAL,
            mm20 REAL,
            rsi14 REAL,
            UNIQUE(symbol, date)
        )
        """
    )
    conn.commit()
    _ensure_ohlc_columns(conn)


def _extract_col(data: pd.DataFrame, name: str) -> pd.Series:
    if isinstance(data.columns, pd.MultiIndex):
        if name in data.columns.get_level_values(0):
            col = data[name]
            if isinstance(col, pd.DataFrame):
                col = col.iloc[:, 0]
            return col
    if name in data.columns:
        col = data[name]
        if isinstance(col, pd.DataFrame):
            col = col.iloc[:, 0]
        return col
    return pd.Series(dtype="float64")


def fetch_and_store() -> None:
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    for symbol, ticker in COMMODITIES.items():
        data = yf.download(
            ticker,
            period="6mo",
            interval="1d",
            auto_adjust=True,
            progress=False,
        )
        if data.empty:
            print(f"[WARN] Aucune donnée pour {symbol} ({ticker})")
            continue

        opens = _extract_col(data, "Open")
        highs = _extract_col(data, "High")
        lows = _extract_col(data, "Low")
        closes = _extract_col(data, "Close").dropna()
        volumes = _extract_col(data, "Volume")

        mm20 = closes.rolling(window=20).mean()
        rsi14 = compute_rsi(closes, period=14)

        for dt, close_val in closes.items():
            date_str = dt.strftime("%Y-%m-%d")
            c_float = round(float(close_val), 4)

            open_raw = opens.get(dt, close_val)
            high_raw = highs.get(dt, close_val)
            low_raw = lows.get(dt, close_val)
            vol_raw = volumes.get(dt, None)

            o_val = c_float if pd.isna(open_raw) else round(float(open_raw), 4)
            h_val = c_float if pd.isna(high_raw) else round(float(high_raw), 4)
            l_val = c_float if pd.isna(low_raw) else round(float(low_raw), 4)
            v_val = None if vol_raw is None or pd.isna(vol_raw) else float(vol_raw)

            mm_val = None if pd.isna(mm20.loc[dt]) else round(float(mm20.loc[dt]), 4)
            rsi_val = None if pd.isna(rsi14.loc[dt]) else round(float(rsi14.loc[dt]), 2)

            conn.execute(
                """
                INSERT INTO commodity_prices (
                    symbol, date, open, high, low, close, volume, mm20, rsi14
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(symbol, date) DO UPDATE SET
                    open = excluded.open,
                    high = excluded.high,
                    low = excluded.low,
                    close = excluded.close,
                    volume = excluded.volume,
                    mm20 = excluded.mm20,
                    rsi14 = excluded.rsi14
                """,
                (symbol, date_str, o_val, h_val, l_val, c_float, v_val, mm_val, rsi_val),
            )

    conn.commit()
    conn.close()
    print(f"Terminé. Base SQLite prête : {DB_PATH}")


if __name__ == "__main__":
    fetch_and_store()
