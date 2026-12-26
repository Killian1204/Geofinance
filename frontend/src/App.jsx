import { useEffect, useState } from "react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ReferenceLine,
} from "recharts";
import { Activity, Newspaper, ExternalLink, RefreshCw } from "lucide-react";
import "./App.css";

const API_BASE = "http://127.0.0.1:8000";

export default function App() {
  const [commodities, setCommodities] = useState([]);
  const [symbol, setSymbol] = useState("BRENT");
  const [prices, setPrices] = useState([]);
  const [news, setNews] = useState([]);
  const [themeFilter, setThemeFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch(`${API_BASE}/api/commodities`)
      .then((res) => res.json())
      .then((data) => {
        setCommodities(data);
        if (data.length > 0 && !data.some((c) => c.symbol === symbol)) {
          setSymbol(data[0].symbol);
        }
      })
      .catch(() => setError("Impossible de contacter l'API FastAPI (port 8000)."));
  }, []);

  useEffect(() => {
    setLoading(true);
    setError("");
    fetch(`${API_BASE}/api/prices/${symbol}?limit=120`)
      .then((res) => res.json())
      .then((data) => setPrices(data.items || []))
      .catch(() => setError(`Erreur lors du chargement de ${symbol}.`))
      .finally(() => setLoading(false));
  }, [symbol]);

  useEffect(() => {
    const query = themeFilter ? `?theme=${themeFilter}` : "";
    fetch(`${API_BASE}/api/news${query}`)
      .then((res) => res.json())
      .then((data) => setNews(Array.isArray(data) ? data : []))
      .catch(() => {});
  }, [themeFilter]);

  const latest = prices.length > 0 ? prices[prices.length - 1] : null;
  const previous = prices.length > 1 ? prices[prices.length - 2] : null;
  const changePct =
    latest && previous && previous.close
      ? (((latest.close - previous.close) / previous.close) * 100).toFixed(2)
      : null;
  const mm20Diff =
    latest && latest.mm20
      ? (((latest.close - latest.mm20) / latest.mm20) * 100).toFixed(2)
      : null;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <Activity size={20} />
          <h1>géofinance</h1>
          <span className="badge">Dashboard v0.1</span>
        </div>

        <div className="selector">
          {(commodities.length > 0 ? commodities : [{ symbol: "BRENT" }, { symbol: "GOLD" }, { symbol: "NATGAS" }]).map(
            (c) => (
              <button
                key={c.symbol}
                className={symbol === c.symbol ? "tab active" : "tab"}
                onClick={() => setSymbol(c.symbol)}
              >
                {c.symbol}
              </button>
            )
          )}
        </div>
      </header>

      {error && <div className="error-banner">{error}</div>}

      <main className="layout">
        <section className="main-panel">
          <div className="kpi-grid">
            <div className="kpi-card">
              <span className="kpi-label">Dernier cours ({symbol})</span>
              <strong className="kpi-value">
                {latest ? latest.close.toFixed(2) : "—"}
              </strong>
              {changePct !== null && (
                <span className={Number(changePct) >= 0 ? "kpi-delta up" : "kpi-delta down"}>
                  {Number(changePct) >= 0 ? "+" : ""}
                  {changePct}%
                </span>
              )}
            </div>

            <div className="kpi-card">
              <span className="kpi-label">MM20</span>
              <strong className="kpi-value">
                {latest && latest.mm20 ? latest.mm20.toFixed(2) : "—"}
              </strong>
              {mm20Diff !== null && (
                <span className={Number(mm20Diff) >= 0 ? "kpi-delta up" : "kpi-delta down"}>
                  Écart : {Number(mm20Diff) >= 0 ? "+" : ""}
                  {mm20Diff}%
                </span>
              )}
            </div>

            <div className="kpi-card">
              <span className="kpi-label">RSI (14)</span>
              <strong className="kpi-value">
                {latest && latest.rsi14 ? latest.rsi14.toFixed(1) : "—"}
              </strong>
              <span className="kpi-sub">
                {latest?.rsi14 >= 70
                  ? "Zone de surachat"
                  : latest?.rsi14 <= 30
                  ? "Zone de survente"
                  : "Zone neutre"}
              </span>
            </div>
          </div>

          <div className="chart-card">
            <div className="card-header">
              <h2>Cours & Moyenne mobile (MM20)</h2>
              {loading && <RefreshCw size={16} className="spin" />}
            </div>
            <div className="chart-box">
              <ResponsiveContainer width="100%" height={280}>
                <LineChart data={prices}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#232936" />
                  <XAxis dataKey="date" tick={{ fill: "#8b949e", fontSize: 11 }} minTickGap={30} />
                  <YAxis domain={["auto", "auto"]} tick={{ fill: "#8b949e", fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{ background: "#11161f", border: "1px solid #2b3242", borderRadius: 8 }}
                  />
                  <Line type="monotone" dataKey="close" stroke="#58a6ff" dot={false} strokeWidth={2} name="Clôture" />
                  <Line type="monotone" dataKey="mm20" stroke="#f59e0b" dot={false} strokeWidth={1.6} name="MM20" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="chart-card">
            <div className="card-header">
              <h2>RSI 14</h2>
            </div>
            <div className="chart-box">
              <ResponsiveContainer width="100%" height={180}>
                <LineChart data={prices}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#232936" />
                  <XAxis dataKey="date" tick={{ fill: "#8b949e", fontSize: 11 }} minTickGap={30} />
                  <YAxis domain={[0, 100]} tick={{ fill: "#8b949e", fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{ background: "#11161f", border: "1px solid #2b3242", borderRadius: 8 }}
                  />
                  <ReferenceLine y={70} stroke="#ef4444" strokeDasharray="4 4" />
                  <ReferenceLine y={30} stroke="#22c55e" strokeDasharray="4 4" />
                  <Line type="monotone" dataKey="rsi14" stroke="#a78bfa" dot={false} strokeWidth={2} name="RSI14" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </section>

        <aside className="news-panel">
          <div className="card-header">
            <h2>
              <Newspaper size={18} /> Actualités
            </h2>
            <select
              value={themeFilter}
              onChange={(e) => setThemeFilter(e.target.value)}
              className="filter-select"
            >
              <option value="">Tous les thèmes</option>
              <option value="energie">Énergie</option>
              <option value="geopolitique">Géopolitique</option>
              <option value="taux_macro">Macro / Taux</option>
              <option value="meteo_offre">Météo / Offre</option>
              <option value="autre">Autre</option>
            </select>
          </div>

          <div className="news-list">
            {news.length === 0 ? (
              <p className="empty">Aucun article trouvé.</p>
            ) : (
              news.map((item) => (
                <article key={item.id} className="news-card">
                  <div className="news-meta">
                    <span className="pill">{item.theme}</span>
                    <span className={`pill impact-${item.impact}`}>{item.impact}</span>
                    <span className="source">{item.source}</span>
                  </div>
                  <h3>{item.title}</h3>
                  <p>{item.summary}</p>
                  <a href={item.url} target="_blank" rel="noreferrer" className="read-link">
                    Lire l'article <ExternalLink size={12} />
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
