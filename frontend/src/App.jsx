import CandlestickChart from "./CandlestickChart";
import { useEffect, useMemo, useState } from "react";
import { Activity, Newspaper, ExternalLink, RefreshCw, AlertTriangle } from "lucide-react";
import "./App.css";

const API_BASE = "http://127.0.0.1:8000";
const TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d"];

function pctChange(curr, prev) {
  if (!curr || !prev || !prev.close) return null;
  return (((curr.close - prev.close) / prev.close) * 100).toFixed(2);
}

function realizedVolatilityPct(items, windowSize) {
  if (!Array.isArray(items) || items.length <= windowSize) return null;
  const slice = items.slice(-(windowSize + 1));
  const returns = [];
  for (let i = 1; i < slice.length; i++) {
    const prev = slice[i - 1].close;
    const curr = slice[i].close;
    if (prev > 0 && curr > 0) {
      returns.push(Math.log(curr / prev));
    }
  }
  if (returns.length < 2) return null;
  const mean = returns.reduce((acc, r) => acc + r, 0) / returns.length;
  const variance =
    returns.reduce((acc, r) => acc + (r - mean) ** 2, 0) / (returns.length - 1);
  const annualized = Math.sqrt(variance) * Math.sqrt(252) * 100;
  return annualized.toFixed(1);
}

export default function App() {
  const [commodities, setCommodities] = useState([]);
  const [symbol, setSymbol] = useState("BRENT");
  const [timeframe, setTimeframe] = useState("1d");
  const [unsupportedTimeframe, setUnsupportedTimeframe] = useState(false);
  const [showSma, setShowSma] = useState(true);
  const [showRsi, setShowRsi] = useState(true);
  const [prices, setPrices] = useState([]);
  const [news, setNews] = useState([]);
  const [alertSpike, setAlertSpike] = useState(null);
  const [themeFilter, setThemeFilter] = useState("");
  const [impactFilter, setImpactFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState("date_desc");

  const impactRank = { high: 3, medium: 2, low: 1 };

  const filteredNews = useMemo(() => {
    const q = search.trim().toLowerCase();
    return [...news]
      .filter((item) => {
        const matchTheme = !themeFilter || item.theme === themeFilter;
        const matchImpact = !impactFilter || item.impact === impactFilter;
        const matchQuery =
          !q ||
          item.title?.toLowerCase().includes(q) ||
          item.summary?.toLowerCase().includes(q);
        return matchTheme && matchImpact && matchQuery;
      })
      .sort((a, b) => {
        if (sortBy === "impact_desc") {
          return (impactRank[b.impact] || 0) - (impactRank[a.impact] || 0);
        }
        return (
          new Date(b.published_at || b.published) -
          new Date(a.published_at || a.published)
        );
      });
  }, [news, themeFilter, impactFilter, search, sortBy]);

  function exportPricesCsv(sym, rows) {
    const headers = ["date", "open", "high", "low", "close", "mm20", "rsi14"];
    const lines = [
      headers.join(","),
      ...rows.map((r) =>
        headers.map((h) => JSON.stringify(r[h] ?? "")).join(",")
      ),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${sym.toLowerCase()}_${timeframe}_metrics.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function handleAlertClick() {
    setThemeFilter((prev) => (prev === "geopolitics" ? "" : "geopolitics"));
  }

  useEffect(() => {
    fetch(`${API_BASE}/api/commodities`)
      .then((res) => res.json())
      .then((data) => {
        setCommodities(data);
        if (data.length > 0 && !data.some((c) => c.symbol === symbol)) {
          setSymbol(data[0].symbol);
        }
      })
      .catch(() => setError("Unable to reach the FastAPI backend (port 8000)."));
  }, []);

  useEffect(() => {
    setLoading(true);
    setError("");
    fetch(`${API_BASE}/api/prices/${symbol}?timeframe=${timeframe}&limit=240`)
      .then((res) => res.json())
      .then((data) => {
        setUnsupportedTimeframe(Boolean(data.unsupported_timeframe));
        setPrices(data.items ?? data.prices ?? []);
      })
      .catch(() => setError(`Failed to load ${symbol} prices.`))
      .finally(() => setLoading(false));
  }, [symbol, timeframe]);

  useEffect(() => {
    const params = new URLSearchParams();
    if (themeFilter) params.set("theme", themeFilter);
    if (impactFilter) params.set("impact", impactFilter);
    const qs = params.toString() ? `?${params.toString()}` : "";

    fetch(`${API_BASE}/api/news${qs}`)
      .then((res) => res.json())
      .then((data) => setNews(Array.isArray(data) ? data : []))
      .catch(() => {});
  }, [themeFilter, impactFilter]);

  useEffect(() => {
    fetch(`${API_BASE}/api/alerts?threshold=3&window_hours=24`)
      .then((res) => res.json())
      .then((data) => {
        const first = Array.isArray(data?.alerts) ? data.alerts[0] : null;
        setAlertSpike(first);
      })
      .catch(() => {});
  }, [news.length]);

  const latest = prices.length > 0 ? prices[prices.length - 1] : null;
  const prev1d = prices.length > 1 ? prices[prices.length - 2] : null;
  const prev5d = prices.length > 5 ? prices[prices.length - 6] : null;
  const prev20d = prices.length > 20 ? prices[prices.length - 21] : null;

  const change1d = pctChange(latest, prev1d);
  const change5d = pctChange(latest, prev5d);
  const change20d = pctChange(latest, prev20d);

  const vol5d = realizedVolatilityPct(prices, 5);
  const vol20d = realizedVolatilityPct(prices, 20);

  const mm20Diff =
    latest && latest.mm20
      ? (((latest.close - latest.mm20) / latest.mm20) * 100).toFixed(2)
      : null;

  const formatDelta = (val) =>
    val === null ? "—" : `${Number(val) >= 0 ? "+" : ""}${val}%`;

  const isGeoFilterActive = themeFilter === "geopolitics";

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <Activity size={20} />
          <h1>geofinance</h1>
          <span className="badge">Dashboard v0.5</span>
        </div>

        <div className="selector">
          <button
            type="button"
            className="btn"
            onClick={() => exportPricesCsv(symbol, prices)}
            disabled={!prices?.length}
          >
            Export CSV
          </button>
          {(commodities.length > 0
            ? commodities
            : [{ symbol: "BRENT" }, { symbol: "GOLD" }, { symbol: "NATGAS" }]
          ).map((c) => (
            <button
              key={c.symbol}
              className={symbol === c.symbol ? "tab active" : "tab"}
              onClick={() => setSymbol(c.symbol)}
            >
              {c.symbol}
            </button>
          ))}
        </div>
      </header>

      {alertSpike && (
        <button
          type="button"
          onClick={handleAlertClick}
          className={`alert-banner clickable ${
            alertSpike.triggered ? "alert-active" : "alert-calm"
          } ${isGeoFilterActive ? "alert-selected" : ""}`}
        >
          <AlertTriangle size={16} />
          <span>
            {alertSpike.triggered
              ? `Geopolitical spike detected (${
                  alertSpike.count ?? alertSpike.hits ?? "alert"
                } events / ${alertSpike.window_hours ?? 24}h)`
              : `No geopolitical spike (${alertSpike.count ?? 0} events / ${
                  alertSpike.window_hours ?? 24
                }h)`}
          </span>
          <span className="alert-cta">
            {isGeoFilterActive ? "Clear geopolitics filter" : "Filter geopolitics news"}
          </span>
        </button>
      )}

      {error && <div className="error-banner">{error}</div>}

      <main className="layout">
        <section className="main-panel">
          <div className="kpi-grid">
            <div className="kpi-card">
              <span className="kpi-label">Latest close ({symbol})</span>
              <strong className="kpi-value">
                {latest ? latest.close.toFixed(2) : "—"}
              </strong>
              {change1d !== null && (
                <span className={Number(change1d) >= 0 ? "kpi-delta up" : "kpi-delta down"}>
                  1D: {formatDelta(change1d)} · 5D: {formatDelta(change5d)} · 20D:{" "}
                  {formatDelta(change20d)}
                </span>
              )}
            </div>

            <div className="kpi-card">
              <span className="kpi-label">SMA 20 & Volatility</span>
              <strong className="kpi-value">
                {latest && latest.mm20 ? latest.mm20.toFixed(2) : "—"}
              </strong>
              <span className="kpi-sub">
                {mm20Diff !== null ? `Spread: ${formatDelta(mm20Diff)} · ` : ""}
                Vol 5D: {vol5d ? `${vol5d}%` : "—"} · 20D: {vol20d ? `${vol20d}%` : "—"}
              </span>
            </div>

            <div className="kpi-card">
              <span className="kpi-label">RSI (14)</span>
              <strong className="kpi-value">
                {latest && latest.rsi14 ? latest.rsi14.toFixed(1) : "—"}
              </strong>
              <span className="kpi-sub">
                {latest?.rsi14 >= 70
                  ? "Overbought"
                  : latest?.rsi14 <= 30
                  ? "Oversold"
                  : "Neutral"}
              </span>
            </div>
          </div>

          <div className="chart-card">
            <div className="card-header">
              <h2>
                Candlesticks ({symbol} · {timeframe})
              </h2>
              <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <div className="timeframe-bar">
                  {TIMEFRAMES.map((tf) => (
                    <button
                      key={tf}
                      type="button"
                      className={timeframe === tf ? "tab active" : "tab"}
                      onClick={() => setTimeframe(tf)}
                    >
                      {tf}
                    </button>
                  ))}
                </div>

                <div className="indicator-toggles">
                  <button
                    type="button"
                    className={showSma ? "tab active" : "tab"}
                    onClick={() => setShowSma((v) => !v)}
                  >
                    SMA 20
                  </button>
                  <button
                    type="button"
                    className={showRsi ? "tab active" : "tab"}
                    onClick={() => setShowRsi((v) => !v)}
                  >
                    RSI 14
                  </button>
                </div>

                {loading && <RefreshCw size={16} className="spin" />}
              </div>
            </div>

            <div className="chart-box">
              {unsupportedTimeframe ? (
                <p className="empty">
                  Intraday data ({timeframe}) is not available yet. Run fetch_intraday.py or switch to 1d.
                </p>
              ) : (
                <CandlestickChart
                  rows={prices}
                  height={340}
                  showSma={showSma}
                  showRsi={showRsi}
                />
              )}
            </div>
          </div>
        </section>

        <aside className="news-panel">
          <div className="card-header">
            <h2>
              <Newspaper size={18} /> News ({news.length})
            </h2>
            <div style={{ display: "flex", gap: 6 }}>
              <select
                value={themeFilter}
                onChange={(e) => setThemeFilter(e.target.value)}
                className="filter-select"
                aria-label="Filter by theme"
              >
                <option value="">All themes</option>
                <option value="energy">Energy</option>
                <option value="geopolitics">Geopolitics</option>
                <option value="macro_rates">Macro / Rates</option>
                <option value="weather_supply">Weather / Supply</option>
                <option value="other">Other</option>
              </select>

              <select
                value={impactFilter}
                onChange={(e) => setImpactFilter(e.target.value)}
                className="filter-select"
                aria-label="Filter by impact"
              >
                <option value="">All impacts</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
          </div>

          <div className="news-toolbar">
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search news..."
            />

            <select value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
              <option value="date_desc">Newest first</option>
              <option value="impact_desc">Highest impact</option>
            </select>
          </div>

          <div className="news-list">
            {filteredNews.length === 0 ? (
              <p className="empty">No articles match these filters.</p>
            ) : (
              filteredNews.map((item) => (
                <article key={item.id} className="news-card">
                  <div className="news-meta">
                    <span className="pill">{item.theme}</span>
                    <span className={`pill impact-${item.impact}`}>{item.impact}</span>
                    <span className="source">{item.source}</span>
                  </div>
                  <h3>{item.title}</h3>
                  <p>{item.summary}</p>
                  <a href={item.url} target="_blank" rel="noreferrer" className="read-link">
                    Read article <ExternalLink size={12} />
                  </a>
                </article>
              ))
            )}
          </div>
        </aside>
      </main>
    </div>
  );
}
