import CandlestickChart from "./CandlestickChart";
import CompareChart from "./CompareChart";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  Newspaper,
  ExternalLink,
  RefreshCw,
  AlertTriangle,
} from "lucide-react";
import "./App.css";

const API_BASE = "http://127.0.0.1:8000";
const TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d"];
const REFRESH_INTERVALS = [
  { label: "Off", ms: 0 },
  { label: "30s", ms: 30_000 },
  { label: "60s", ms: 60_000 },
  { label: "5m", ms: 300_000 },
];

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
  const [showVolume, setShowVolume] = useState(true);
  const [showCompare, setShowCompare] = useState(true);
  const [compareData, setCompareData] = useState(null);
  const [refreshMs, setRefreshMs] = useState(60_000);
  const [lastUpdated, setLastUpdated] = useState(null);
  const [prices, setPrices] = useState([]);
  const [news, setNews] = useState([]);
  const [alertSpike, setAlertSpike] = useState(null);
  const [explanation, setExplanation] = useState(null);
  const [selectedTs, setSelectedTs] = useState(null);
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
    const headers = [
      "date",
      "open",
      "high",
      "low",
      "close",
      "volume",
      "mm20",
      "rsi14",
    ];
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

  const handleSelectCandle = useCallback((epoch) => {
    if (epoch !== null && epoch !== undefined && Number.isFinite(Number(epoch))) {
      setSelectedTs(Number(epoch));
    }
  }, []);

  const fetchPrices = useCallback(async (sym, tf, { silent = false } = {}) => {
    if (!silent) setLoading(true);
    setError("");
    try {
      const res = await fetch(
        `${API_BASE}/api/prices/${sym}?timeframe=${tf}&limit=240`
      );
      const data = await res.json();
      setUnsupportedTimeframe(Boolean(data.unsupported_timeframe));
      setPrices(data.items ?? data.prices ?? []);
      setLastUpdated(new Date());
    } catch {
      setError(`Failed to load ${sym} prices.`);
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  const fetchNews = useCallback(async (theme, impact) => {
    const params = new URLSearchParams();
    if (theme) params.set("theme", theme);
    if (impact) params.set("impact", impact);
    const qs = params.toString() ? `?${params.toString()}` : "";
    try {
      const res = await fetch(`${API_BASE}/api/news${qs}`);
      const data = await res.json();
      setNews(Array.isArray(data) ? data : []);
    } catch {
      // ignore transient errors
    }
  }, []);

  const fetchAlerts = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/alerts?threshold=3&window_hours=24`);
      const data = await res.json();
      const first = Array.isArray(data?.alerts) ? data.alerts[0] : null;
      setAlertSpike(first);
    } catch {
      // ignore transient errors
    }
  }, []);

  const fetchExplanation = useCallback(async (sym, tf, ts) => {
    const qs = new URLSearchParams({ timeframe: tf, window_hours: "24" });
    if (ts !== null && ts !== undefined) {
      qs.set("ts", String(ts));
    }
    try {
      const res = await fetch(
        `${API_BASE}/api/candles/${sym}/explain?${qs.toString()}`
      );
      const data = await res.json();
      setExplanation(data);
    } catch {
      // ignore transient errors
    }
  }, []);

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
    setSelectedTs(null);
  }, [symbol, timeframe]);

  useEffect(() => {
    fetchPrices(symbol, timeframe);
  }, [symbol, timeframe, fetchPrices]);

  useEffect(() => {
    fetchExplanation(symbol, timeframe, selectedTs);
  }, [symbol, timeframe, selectedTs, fetchExplanation]);

  useEffect(() => {
    if (!showCompare) return;
    fetch(
      `${API_BASE}/api/compare?symbols=BRENT,GOLD,NATGAS&timeframe=${timeframe}&limit=120`
    )
      .then((res) => res.json())
      .then((data) => setCompareData(data))
      .catch(() => {});
  }, [showCompare, timeframe, lastUpdated]);

  useEffect(() => {
    fetchNews(themeFilter, impactFilter);
  }, [themeFilter, impactFilter, fetchNews]);

  useEffect(() => {
    fetchAlerts();
  }, [news.length, fetchAlerts]);

  useEffect(() => {
    if (!refreshMs) return;
    const id = setInterval(() => {
      if (document.hidden) return;
      fetchPrices(symbol, timeframe, { silent: true });
      fetchExplanation(symbol, timeframe, selectedTs);
      fetchNews(themeFilter, impactFilter);
      fetchAlerts();
    }, refreshMs);
    return () => clearInterval(id);
  }, [
    refreshMs,
    symbol,
    timeframe,
    selectedTs,
    themeFilter,
    impactFilter,
    fetchPrices,
    fetchExplanation,
    fetchNews,
    fetchAlerts,
  ]);

  const handleManualRefresh = () => {
    fetchPrices(symbol, timeframe);
    fetchExplanation(symbol, timeframe, selectedTs);
    fetchNews(themeFilter, impactFilter);
    fetchAlerts();
  };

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
          <span className="badge">Dashboard v0.8</span>
        </div>

        <div className="selector">
          <select
            value={refreshMs}
            onChange={(e) => setRefreshMs(Number(e.target.value))}
            className="filter-select"
            aria-label="Auto-refresh interval"
            title="Auto-refresh interval"
          >
            {REFRESH_INTERVALS.map((opt) => (
              <option key={opt.label} value={opt.ms}>
                Auto: {opt.label}
              </option>
            ))}
          </select>

          <button
            type="button"
            className="btn"
            onClick={handleManualRefresh}
            title="Refresh now"
          >
            <RefreshCw size={14} className={loading ? "spin" : ""} />
          </button>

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
                {lastUpdated && (
                  <span className="updated-at">
                    {" "}
                    · {lastUpdated.toLocaleTimeString()}
                  </span>
                )}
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
                  <button
                    type="button"
                    className={showVolume ? "tab active" : "tab"}
                    onClick={() => setShowVolume((v) => !v)}
                  >
                    Vol
                  </button>
                  <button
                    type="button"
                    className={showCompare ? "tab active" : "tab"}
                    onClick={() => setShowCompare((v) => !v)}
                  >
                    Compare %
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
                  height={360}
                  showSma={showSma}
                  showRsi={showRsi}
                  showVolume={showVolume}
                  showMarkers={true}
                  shockThreshold={45}
                  onSelectCandle={handleSelectCandle}
                />
              )}
            </div>
          </div>

          {explanation?.found && (
            <div className="chart-card inspector-card">
              <div className="card-header">
                <h2>Event Inspector — {explanation.candle.datetime}</h2>
                <div className="inspector-pills">
                  <span className="pill">Return: {explanation.candle.return_pct}%</span>
                  <span className="pill">Z-score: {explanation.candle.z_score}</span>
                  <span className="pill">ATR x{explanation.candle.atr_ratio}</span>
                  {explanation.candle.rvol != null && (
                    <span className="pill">RVOL x{explanation.candle.rvol}</span>
                  )}
                  <span className="pill impact-high">
                    Shock {explanation.candle.shock_score}/100
                  </span>
                </div>
              </div>

              {explanation.top_shocks?.length > 0 && (
                <div className="shock-strip">
                  <span className="kpi-label">Top shocks:</span>
                  {explanation.top_shocks.map((s) => (
                    <button
                      key={String(s.time)}
                      type="button"
                      className={
                        String(selectedTs) === String(s.epoch) ? "tab active" : "tab"
                      }
                      onClick={() => setSelectedTs(s.epoch)}
                    >
                      {String(s.time).slice(0, 16)} ({s.return_pct > 0 ? "+" : ""}
                      {s.return_pct}%, z={s.z_score})
                    </button>
                  ))}
                  {selectedTs !== null && (
                    <button
                      type="button"
                      className="btn"
                      onClick={() => setSelectedTs(null)}
                    >
                      Latest
                    </button>
                  )}
                </div>
              )}

              <div className="inspector-grid">
                <div>
                  <h3>Hypothèses causales</h3>
                  <ul className="hypothesis-list">
                    {explanation.hypotheses?.map((h) => (
                      <li key={h.driver}>
                        <strong>{h.confidence_pct}%</strong> — <span>{h.driver}</span>
                        <small>{h.rationale}</small>
                      </li>
                    ))}
                  </ul>
                </div>

                <div>
                  <h3>Catalyseurs calendrier</h3>
                  <div className="evidence-list">
                    {explanation.calendar_catalysts?.length ? (
                      explanation.calendar_catalysts.map((c) => (
                        <div key={`${c.code}-${c.event_utc}`} className="evidence-item">
                          <span>{c.title}</span>
                          <small>
                            {c.event_utc} · Δ {c.delta_hours}h · {c.theme}
                            {c.symbol_match ? " · match" : ""}
                          </small>
                        </div>
                      ))
                    ) : (
                      <p className="empty">Aucun catalyseur calendrier proche.</p>
                    )}
                  </div>

                  <h3 style={{ marginTop: 12 }}>Preuves (News proches)</h3>
                  <div className="evidence-list">
                    {explanation.evidence_news?.length ? (
                      explanation.evidence_news.map((n) => (
                        <a
                          key={n.id}
                          href={n.url}
                          target="_blank"
                          rel="noreferrer"
                          className="evidence-item"
                        >
                          <span>{n.title}</span>
                          <small>
                            {n.theme} · {n.impact}
                            {n.delta_hours != null ? ` · Δ ${n.delta_hours}h` : ""}
                          </small>
                        </a>
                      ))
                    ) : (
                      <p className="empty">Aucun article rattaché à cette fenêtre.</p>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {showCompare && compareData?.series && (
            <div className="chart-card">
              <div className="card-header">
                <h2>Cross-Market Normalized ({timeframe})</h2>
                {(() => {
                  const brentPts = compareData.series.BRENT || [];
                  const goldPts = compareData.series.GOLD || [];
                  const brentPct = brentPts.at(-1)?.pct;
                  const goldPct = goldPts.at(-1)?.pct;
                  if (brentPct == null || goldPct == null) return null;
                  const spread = (brentPct - goldPct).toFixed(2);
                  return (
                    <span className="pill">
                      Spread BRENT - GOLD: {Number(spread) >= 0 ? "+" : ""}
                      {spread}%
                    </span>
                  );
                })()}
              </div>

              <div className="chart-box" style={{ marginBottom: 12 }}>
                <CompareChart seriesMap={compareData.series} height={240} />
              </div>

              <div className="kpi-grid">
                {Object.entries(compareData.series).map(([sym, pts]) => {
                  const last = pts.length > 0 ? pts[pts.length - 1] : null;
                  const pct = last ? last.pct : null;
                  return (
                    <div key={sym} className="kpi-card">
                      <span className="kpi-label">{sym} (normalized)</span>
                      <strong className="kpi-value">
                        {pct === null ? "—" : `${pct >= 0 ? "+" : ""}${pct}%`}
                      </strong>
                      <span className="kpi-sub">
                        {last ? `Last: ${last.close.toFixed(2)}` : "No data"}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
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
