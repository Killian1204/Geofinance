import { useEffect, useRef } from "react";
import {
  createChart,
  CandlestickSeries,
  HistogramSeries,
  LineSeries,
} from "lightweight-charts";

function toChartTime(row) {
  if (typeof row.time === "number") return row.time;
  if (typeof row.ts === "number") return row.ts;
  return row.date || row.time;
}

export default function CandlestickChart({
  rows = [],
  height = 340,
  showSma = true,
  showRsi = true,
  showVolume = true,
}) {
  const priceContainerRef = useRef(null);
  const rsiContainerRef = useRef(null);

  useEffect(() => {
    const priceEl = priceContainerRef.current;
    if (!priceEl) return;

    const priceChart = createChart(priceEl, {
      height,
      layout: {
        background: { color: "transparent" },
        textColor: "#9ca3af",
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: "rgba(148, 163, 184, 0.12)" },
        horzLines: { color: "rgba(148, 163, 184, 0.12)" },
      },
      rightPriceScale: {
        borderColor: "rgba(148, 163, 184, 0.2)",
        scaleMargins: { top: 0.08, bottom: showVolume ? 0.26 : 0.08 },
      },
      timeScale: {
        borderColor: "rgba(148, 163, 184, 0.2)",
        timeVisible: true,
        secondsVisible: false,
        visible: !showRsi,
      },
      crosshair: {
        mode: 0,
      },
    });

    const candleSeries = priceChart.addSeries(CandlestickSeries, {
      upColor: "#22c55e",
      downColor: "#ef4444",
      borderVisible: false,
      wickUpColor: "#22c55e",
      wickDownColor: "#ef4444",
    });

    const candles = rows
      .map((r) => ({
        time: toChartTime(r),
        open: Number(r.open ?? r.close),
        high: Number(r.high ?? r.close),
        low: Number(r.low ?? r.close),
        close: Number(r.close),
      }))
      .filter((d) => d.time && Number.isFinite(d.close));

    candleSeries.setData(candles);

    if (showVolume) {
      const volumeSeries = priceChart.addSeries(HistogramSeries, {
        priceFormat: { type: "volume" },
        priceScaleId: "volume",
        lastValueVisible: false,
        priceLineVisible: false,
      });

      priceChart.priceScale("volume").applyOptions({
        scaleMargins: { top: 0.8, bottom: 0 },
      });

      const volumeData = rows
        .filter(
          (r) =>
            r.volume !== null &&
            r.volume !== undefined &&
            Number.isFinite(Number(r.volume))
        )
        .map((r) => {
          const openVal = Number(r.open ?? r.close);
          const closeVal = Number(r.close);
          const isUp = closeVal >= openVal;
          return {
            time: toChartTime(r),
            value: Number(r.volume),
            color: isUp
              ? "rgba(34, 197, 94, 0.35)"
              : "rgba(239, 68, 68, 0.35)",
          };
        });

      volumeSeries.setData(volumeData);
    }

    let smaSeries = null;
    if (showSma) {
      smaSeries = priceChart.addSeries(LineSeries, {
        color: "#f59e0b",
        lineWidth: 2,
        priceLineVisible: false,
        lastValueVisible: true,
      });

      const smaData = rows
        .filter(
          (r) =>
            r.mm20 !== null &&
            r.mm20 !== undefined &&
            Number.isFinite(Number(r.mm20))
        )
        .map((r) => ({
          time: toChartTime(r),
          value: Number(r.mm20),
        }));
      smaSeries.setData(smaData);
    }

    let rsiChart = null;
    let rsiSeries = null;
    let syncingRange = false;
    let syncingCrosshair = false;

    if (showRsi && rsiContainerRef.current) {
      const rsiEl = rsiContainerRef.current;
      rsiChart = createChart(rsiEl, {
        height: 150,
        layout: {
          background: { color: "transparent" },
          textColor: "#9ca3af",
          attributionLogo: false,
        },
        grid: {
          vertLines: { color: "rgba(148, 163, 184, 0.12)" },
          horzLines: { color: "rgba(148, 163, 184, 0.12)" },
        },
        rightPriceScale: {
          borderColor: "rgba(148, 163, 184, 0.2)",
          scaleMargins: { top: 0.1, bottom: 0.1 },
        },
        timeScale: {
          borderColor: "rgba(148, 163, 184, 0.2)",
          timeVisible: true,
          secondsVisible: false,
        },
        crosshair: {
          mode: 0,
        },
      });

      rsiSeries = rsiChart.addSeries(LineSeries, {
        color: "#a78bfa",
        lineWidth: 2,
        priceLineVisible: false,
      });

      rsiSeries.createPriceLine({
        price: 70,
        color: "#ef4444",
        lineWidth: 1,
        lineStyle: 2,
        axisLabelVisible: true,
        title: "70",
      });
      rsiSeries.createPriceLine({
        price: 30,
        color: "#22c55e",
        lineWidth: 1,
        lineStyle: 2,
        axisLabelVisible: true,
        title: "30",
      });

      const rsiData = rows
        .filter(
          (r) =>
            r.rsi14 !== null &&
            r.rsi14 !== undefined &&
            Number.isFinite(Number(r.rsi14))
        )
        .map((r) => ({
          time: toChartTime(r),
          value: Number(r.rsi14),
        }));
      rsiSeries.setData(rsiData);

      priceChart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
        if (syncingRange || !range || !rsiChart) return;
        syncingRange = true;
        rsiChart.timeScale().setVisibleLogicalRange(range);
        syncingRange = false;
      });

      rsiChart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
        if (syncingRange || !range) return;
        syncingRange = true;
        priceChart.timeScale().setVisibleLogicalRange(range);
        syncingRange = false;
      });

      priceChart.subscribeCrosshairMove((param) => {
        if (syncingCrosshair || !rsiChart || !rsiSeries) return;
        syncingCrosshair = true;
        if (!param.time || param.point === undefined) {
          rsiChart.clearCrosshairPosition();
        } else {
          const rsiPoint = rsiData.find((d) => d.time === param.time);
          if (rsiPoint) {
            rsiChart.setCrosshairPosition(rsiPoint.value, param.time, rsiSeries);
          }
        }
        syncingCrosshair = false;
      });

      rsiChart.subscribeCrosshairMove((param) => {
        if (syncingCrosshair || !candleSeries) return;
        syncingCrosshair = true;
        if (!param.time || param.point === undefined) {
          priceChart.clearCrosshairPosition();
        } else {
          const candlePoint = candles.find((d) => d.time === param.time);
          if (candlePoint) {
            priceChart.setCrosshairPosition(
              candlePoint.close,
              param.time,
              candleSeries
            );
          }
        }
        syncingCrosshair = false;
      });
    }

    priceChart.timeScale().fitContent();
    if (rsiChart) {
      rsiChart.timeScale().fitContent();
    }

    const observer = new ResizeObserver(() => {
      priceChart.applyOptions({ width: priceEl.clientWidth });
      if (rsiChart && rsiContainerRef.current) {
        rsiChart.applyOptions({ width: rsiContainerRef.current.clientWidth });
      }
    });
    observer.observe(priceEl);
    if (rsiContainerRef.current) {
      observer.observe(rsiContainerRef.current);
    }

    return () => {
      observer.disconnect();
      if (rsiChart) rsiChart.remove();
      priceChart.remove();
    };
  }, [rows, height, showSma, showRsi, showVolume]);

  return (
    <div className="synced-charts">
      <div ref={priceContainerRef} style={{ width: "100%" }} />
      {showRsi && (
        <div className="rsi-sync-box">
          <div className="rsi-sync-label">RSI (14) — synchronisé</div>
          <div ref={rsiContainerRef} style={{ width: "100%" }} />
        </div>
      )}
    </div>
  );
}
