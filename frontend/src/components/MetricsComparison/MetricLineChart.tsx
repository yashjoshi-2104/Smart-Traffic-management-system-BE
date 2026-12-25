// components/MetricsComparison/MetricLineChart.tsx
import { useEffect, useRef, type ReactNode } from "react";
import {
  Chart,
  LineController,
  LineElement,
  PointElement,
  LinearScale,
  CategoryScale,
  Filler,
  Tooltip,
} from "chart.js";

Chart.register(
  LineController,
  LineElement,
  PointElement,
  LinearScale,
  CategoryScale,
  Filler,
  Tooltip
);

const BASE_COLOR = "#1d4ed8";
const RL_COLOR   = "#15803d";

interface MetricLineChartProps {
  title: string;
  baseData: number[];
  rlData: number[];
  unit: string;
  tooltipUnit?: string;
  higherIsBetter: boolean;
  height?: number;
  decimals?: number;
  borderWidth?: number;
  maxTicksLimit?: number;
  yTickFormatter?: (value: string | number) => string;
  middleSlot?: ReactNode;
}

// ── Shared Chart.js comparison line chart ─────────────────────────────────────
export default function MetricLineChart({
  title,
  baseData,
  rlData,
  unit,
  tooltipUnit,
  higherIsBetter,
  height = 110,
  decimals = 2,
  borderWidth = 1.5,
  maxTicksLimit = 4,
  yTickFormatter,
  middleSlot,
}: MetricLineChartProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const chartRef  = useRef<Chart | null>(null);
  const tipSuffix = tooltipUnit ?? ` ${unit}`;

  // ── Chart initialization ──────────────────────────────────────────────────
  useEffect(() => {
    if (!canvasRef.current) return;
    const ctx = canvasRef.current.getContext("2d");
    if (!ctx) return;

    chartRef.current = new Chart(ctx, {
      type: "line",
      data: {
        labels: [],
        datasets: [
          {
            label: "Baseline",
            data: [],
            borderColor: BASE_COLOR,
            backgroundColor: "rgba(29,78,216,0.06)",
            borderWidth,
            pointRadius: 0,
            fill: true,
            tension: 0.4,
          },
          {
            label: "RL Agent",
            data: [],
            borderColor: RL_COLOR,
            backgroundColor: "rgba(21,128,61,0.06)",
            borderWidth,
            pointRadius: 0,
            fill: true,
            tension: 0.4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#fff",
            borderColor: "#e2ddd5",
            borderWidth: 1,
            titleColor: "#71717a",
            bodyColor: "#3f3f46",
            bodyFont: { family: "'JetBrains Mono',monospace", size: 11 },
            titleFont: { family: "'JetBrains Mono',monospace", size: 10 },
            callbacks: {
              label: (item) =>
                ` ${item.dataset.label}: ${(item.raw as number).toFixed(decimals)}${tipSuffix}`,
            },
          },
        },
        scales: {
          x: { display: false },
          y: {
            position: "right",
            grid: { color: "#f2f1ec", lineWidth: 1 },
            border: { color: "#e2ddd5" },
            ticks: {
              color: "#a1a1aa",
              font: { family: "'JetBrains Mono',monospace", size: 9 },
              maxTicksLimit,
              ...(yTickFormatter ? { callback: yTickFormatter } : {}),
            },
          },
        },
      },
    });

    return () => {
      chartRef.current?.destroy();
      chartRef.current = null;
    };
  }, [borderWidth, decimals, maxTicksLimit, tipSuffix, yTickFormatter]);

  // ── Sync rolling history without animation ────────────────────────────────
  useEffect(() => {
    if (!chartRef.current) return;
    chartRef.current.data.labels           = baseData.map((_, i) => i.toString());
    chartRef.current.data.datasets[0].data = baseData;
    chartRef.current.data.datasets[1].data = rlData;
    chartRef.current.update("none");
  }, [baseData, rlData]);

  // ── Latest snapshot & delta ───────────────────────────────────────────────
  const lastBase = baseData.at(-1) ?? 0;
  const lastRl   = rlData.at(-1) ?? 0;
  const delta    = lastBase > 0 ? ((lastRl - lastBase) / lastBase) * 100 : 0;
  const rlWins   = higherIsBetter ? lastRl > lastBase : lastRl < lastBase;
  const suffix   = unit === "seconds" ? "s" : "";

  return (
    <div className="mlc-wrap">
      <div className="mlc-head">
        <span className="mlc-title">{title}</span>
        <div className="mlc-legend">
          <div className="mlc-dot" style={{ background: BASE_COLOR }} />
          <span className="mlc-num" style={{ color: BASE_COLOR }}>
            {lastBase.toFixed(decimals)}{suffix}
          </span>
          <div className="mlc-dot" style={{ background: RL_COLOR }} />
          <span className="mlc-num" style={{ color: RL_COLOR }}>
            {lastRl.toFixed(decimals)}{suffix}
          </span>
          {baseData.length > 1 && (
            <span className={`mlc-badge ${rlWins ? "win" : "lose"}`}>
              {rlWins ? (higherIsBetter ? "▲" : "▼") : higherIsBetter ? "▼" : "▲"}{" "}
              {Math.abs(delta).toFixed(1)}%
            </span>
          )}
        </div>
        <span className="mlc-unit">{unit}</span>
      </div>

      {middleSlot}

      <div className="mlc-canvas" style={{ height }}>
        <canvas ref={canvasRef} />
      </div>

      <style>{`
        .mlc-wrap { background:#fff; border:1px solid #e2ddd5; border-radius:6px; display:flex; flex-direction:column; overflow:hidden; }
        .mlc-head { display:flex; align-items:center; gap:8px; padding:8px 14px; border-bottom:1px solid #e2ddd5; background:#fafaf7; flex-wrap:wrap; }
        .mlc-title { font-family:'JetBrains Mono',monospace; font-size:9px; font-weight:700; letter-spacing:0.14em; color:#71717a; flex:1; }
        .mlc-legend { display:flex; align-items:center; gap:5px; }
        .mlc-dot { width:8px; height:8px; border-radius:50%; }
        .mlc-num { font-family:'JetBrains Mono',monospace; font-size:10px; font-weight:700; }
        .mlc-badge { font-family:'JetBrains Mono',monospace; font-size:9px; font-weight:700; padding:2px 6px; border-radius:3px; }
        .mlc-badge.win  { color:#15803d; background:#dcfce7; }
        .mlc-badge.lose { color:#b91c1c; background:#fef2f2; }
        .mlc-unit { font-family:'JetBrains Mono',monospace; font-size:8px; color:#a1a1aa; }
        .mlc-canvas { padding:10px 8px 6px 12px; }
        .mlc-canvas canvas { width:100% !important; height:100% !important; }
      `}</style>
    </div>
  );
}
