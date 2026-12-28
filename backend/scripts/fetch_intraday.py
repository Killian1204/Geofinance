import sqlite3
from pathlib import Path
import pandas as pd
import yfinance as yf

DB_PATH = Path(__file__).resolve().parent.parent / "geofinance.db"

COMMODITIES = {
    "BRENT": "BZ=F",
    "GOLD": "GC=F",
    "NATGAS": "NG=F",
}

# Paramètres yfinance : (interval, period)
TIMEFRAME_CONFIG = {
    "1m": ("1m", "5d"),
    "5m": ("5m", "1mo"),
    "15m": ("15m", "1mo"),
    "1h": ("60m", "3mo"),
}


def init_intraday_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS prices_intraday (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            timeframe TEXT NOT NULL,
            ts INTEGER NOT NULL,
            datetime_utc TEXT NOT NULL,
            open REAL NOT NULL,
            high REAL NOT NULL,
            low REAL NOT NULL,
            close REAL NOT NULL,
            volume REAL,
            UNIQUE(symbol, timeframe, ts)
        )
        """
    )
    conn.commit()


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


def _resample_4h_from_1h(conn: sqlite3.Connection, symbol: str) -> int:
    rows = conn.execute(
        """
        SELECT ts, open, high, low, close, volume
        FROM prices_intraday
        WHERE symbol = ? AND timeframe = '1h'
        ORDER BY ts ASC
        """,
        (symbol,),
    ).fetchall()
    if not rows:
        return 0

    df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"])
    df["dt"] = pd.to_datetime(df["ts"], unit="s", utc=True).dt.floor("4h")
    grouped = (
        df.groupby("dt", as_index=False)
        .agg(
            open=("open", "first"),
            high=("high", "max"),
            low=("low", "min"),
            close=("close", "last"),
            volume=("volume", "sum"),
        )
        .sort_values("dt")
    )

    inserted = 0
    for _, r in grouped.iterrows():
        ts_val = int(r["dt"].timestamp())
        dt_str = r["dt"].strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """
            INSERT INTO prices_intraday (
                symbol, timeframe, ts, datetime_utc, open, high, low, close, volume
            )
            VALUES (?, '4h', ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(symbol, timeframe, ts) DO UPDATE SET
                datetime_utc = excluded.datetime_utc,
                open = excluded.open,
                high = excluded.high,
                low = excluded.low,
                close = excluded.close,
                volume = excluded.volume
            """,
            (
                symbol,
                ts_val,
                dt_str,
                round(float(r["open"]), 4),
                round(float(r["high"]), 4),
                round(float(r["low"]), 4),
                round(float(r["close"]), 4),
                None if pd.isna(r["volume"]) else float(r["volume"]),
            ),
        )
        inserted += 1
    return inserted


def fetch_intraday() -> None:
    conn = sqlite3.connect(DB_PATH)
    init_intraday_db(conn)

    for symbol, ticker in COMMODITIES.items():
        for tf, (interval, period) in TIMEFRAME_CONFIG.items():
            data = yf.download(
                ticker,
                period=period,
                interval=interval,
                auto_adjust=True,
                progress=False,
            )
            if data.empty:
                print(f"[WARN] Aucune donnée {tf} pour {symbol} ({ticker})")
                continue

            opens = _extract_col(data, "Open")
            highs = _extract_col(data, "High")
            lows = _extract_col(data, "Low")
            closes = _extract_col(data, "Close").dropna()
            volumes = _extract_col(data, "Volume")

            count = 0
            for dt, close_val in closes.items():
                ts_dt = pd.Timestamp(dt)
                if ts_dt.tzinfo is None:
                    ts_dt = ts_dt.tz_localize("UTC")
                else:
                    ts_dt = ts_dt.tz_convert("UTC")

                ts_val = int(ts_dt.timestamp())
                dt_str = ts_dt.strftime("%Y-%m-%d %H:%M:%S")
                c_float = round(float(close_val), 4)

                o_raw = opens.get(dt, close_val)
                h_raw = highs.get(dt, close_val)
                l_raw = lows.get(dt, close_val)
                v_raw = volumes.get(dt, None)

                o_val = c_float if pd.isna(o_raw) else round(float(o_raw), 4)
                h_val = c_float if pd.isna(h_raw) else round(float(h_raw), 4)
                l_val = c_float if pd.isna(l_raw) else round(float(l_raw), 4)
                v_val = None if v_raw is None or pd.isna(v_raw) else float(v_raw)

                conn.execute(
                    """
                    INSERT INTO prices_intraday (
                        symbol, timeframe, ts, datetime_utc, open, high, low, close, volume
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(symbol, timeframe, ts) DO UPDATE SET
                        datetime_utc = excluded.datetime_utc,
                        open = excluded.open,
                        high = excluded.high,
                        low = excluded.low,
                        close = excluded.close,
                        volume = excluded.volume
                    """,
                    (symbol, tf, ts_val, dt_str, o_val, h_val, l_val, c_float, v_val),
                )
                count += 1

            print(f"[OK] {symbol} {tf}: {count} bougies")

        n4h = _resample_4h_from_1h(conn, symbol)
        print(f"[OK] {symbol} 4h (agrégé 1h): {n4h} bougies")

    conn.commit()
    conn.close()
    print(f"Terminé. Base intraday prête : {DB_PATH}")


if __name__ == "__main__":
    fetch_intraday()
