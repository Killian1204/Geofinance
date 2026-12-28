import { useEffect, useRef } from "react";
import { createChart, ColorType, LineSeries } from "lightweight-charts";

const SERIES_COLORS = {
  BRENT: "#38bdf8",
  GOLD: "#facc15",
  NATGAS: "#fb7185",
};

function toChartTime(label) {
  if (!label) return null;
  const str = String(label).trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(str)) {
    return str;
  }
  const normalized = str.endsWith("Z") ? str : `${str.replace(" ", "T")}Z`;
  const ms = Date.parse(normalized);
  if (Number.isNaN(ms)) return null;
  return Math.floor(ms / 1000);
}

export default function CompareChart({ seriesMap = {}, height = 240 }) {
  const containerRef = useRef(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = createChart(el, {
      width: el.clientWidth || 800,
      height,
      layout: {
        background: { type: ColorType.Solid, color: "#0f172a" },
        textColor: "#cbd5e1",
      },
      grid: {
        vertLines: { color: "#1e293b" },
        horzLines: { color: "#1e293b" },
      },
      rightPriceScale: {
        borderColor: "#334155",
      },
      timeScale: {
        borderColor: "#334155",
        timeVisible: true,
      },
    });

    const entries = Object.entries(seriesMap || {});
    entries.forEach(([sym, pts], idx) => {
      if (!Array.isArray(pts) || pts.length === 0) return;

      const dedup = new Map();
      for (const p of pts) {
        const t = toChartTime(p.label);
        if (t === null || typeof p.pct !== "number") continue;
        dedup.set(t, { time: t, value: p.pct });
      }

      const data = Array.from(dedup.values()).sort((a, b) =>
        String(a.time).localeCompare(String(b.time))
      );
      if (data.length === 0) return;

      const fallbackColors = ["#38bdf8", "#facc15", "#fb7185", "#34d399"];
      const color = SERIES_COLORS[sym] || fallbackColors[idx % fallbackColors.length];

      const line = chart.addSeries(LineSeries, {
        color,
        lineWidth: 2,
        title: sym,
        priceFormat: {
          type: "custom",
          formatter: (val) => `${val >= 0 ? "+" : ""}${Number(val).toFixed(2)}%`,
        },
      });
      line.setData(data);
    });

    chart.timeScale().fitContent();

    const ro = new ResizeObserver(() => {
      if (containerRef.current) {
        chart.applyOptions({ width: containerRef.current.clientWidth });
      }
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      chart.remove();
    };
  }, [seriesMap, height]);

  return <div ref={containerRef} style={{ width: "100%", height }} />;
}
