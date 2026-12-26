# Geofinance

Full-stack market and geopolitical intelligence dashboard for tracking commodities (**BRENT**, **GOLD**, **NATGAS**), technical indicators (**SMA20**, **RSI14**, realized volatility), and RSS news classified by theme and impact.

## Tech Stack

- **Backend**: FastAPI, SQLite, Python (`.venv`)
- **Ingestion**: RSS scraping (`feedparser`), heuristic classification, optional Gemini enrichment (`google-genai`)
- **Frontend**: React, Vite, Recharts, Lucide Icons
- **Automation**: `./refresh.sh` for sequential price and news updates

## Features

- Commodity switcher (`BRENT`, `GOLD`, `NATGAS`)
- KPI cards with latest close, `1D` / `5D` / `20D` returns, `SMA20` spread, `5D` / `20D` annualized volatility, and `RSI (14)` status
- Interactive charts for price vs. `SMA20` and `RSI (14)` with `70` / `30` thresholds
- News feed with article count and filters by **theme** (`energy`, `geopolitics`, `macro_rates`, `weather_supply`, `other`) and **impact** (`high`, `medium`, `low`)

## Quick Start

1. Backend & data refresh:
   `source .venv/bin/activate && ./refresh.sh`
   `uvicorn backend.main:app --reload --port 8000`
2. Frontend:
   `cd frontend && npm run dev`
   Open `http://localhost:5173`.
