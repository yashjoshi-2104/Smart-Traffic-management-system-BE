// components/MetricsComparison/QueueLengthChart.tsx
import { useTrafficStore } from "../../store/TrafficStore";
import MetricLineChart from "./MetricLineChart";

// Traffic-signal severity colour for current halting vehicle count
function getQueueColor(queue: number): string {
  if (queue <= 3) return "#16a34a";
  if (queue <= 8) return "#f59e0b";
  return "#dc2626";
}

const formatQueueTick = (v: string | number) => `${v}`;

// ── Component ─────────────────────────────────────────────────────────────────
export default function QueueLengthChart() {
  const { metricsHistory: h } = useTrafficStore();

  const lastBase  = h.baseline.queue_length.at(-1) ?? 0;
  const lastRl    = h.rl.queue_length.at(-1) ?? 0;
  const baseColor = getQueueColor(lastBase);
  const rlColor   = getQueueColor(lastRl);

  const severityBars = (
    <div className="qlc-bars">
      <div className="qlc-bar-row">
        <span className="qlc-bar-label">BASELINE</span>
        <div className="qlc-bar-track">
          <div
            className="qlc-bar-fill"
            style={{ width: `${Math.min((lastBase / 20) * 100, 100)}%`, background: baseColor }}
          />
        </div>
        <span className="qlc-bar-val" style={{ color: baseColor }}>{lastBase.toFixed(1)}</span>
      </div>
      <div className="qlc-bar-row">
        <span className="qlc-bar-label">RL AGENT</span>
        <div className="qlc-bar-track">
          <div
            className="qlc-bar-fill"
            style={{ width: `${Math.min((lastRl / 20) * 100, 100)}%`, background: rlColor }}
          />
        </div>
        <span className="qlc-bar-val" style={{ color: rlColor }}>{lastRl.toFixed(1)}</span>
      </div>
      <style>{`
        .qlc-bars { padding:10px 14px; background:#fafaf7; border-bottom:1px solid #e2ddd5; display:flex; flex-direction:column; gap:7px; }
        .qlc-bar-row { display:grid; grid-template-columns:62px 1fr 38px; align-items:center; gap:8px; }
        .qlc-bar-label { font-family:'JetBrains Mono',monospace; font-size:8px; font-weight:700; color:#71717a; letter-spacing:0.06em; }
        .qlc-bar-track { height:14px; background:#f2f1ec; border:1px solid #e2ddd5; border-radius:2px; overflow:hidden; }
        .qlc-bar-fill { height:100%; transition:width 0.4s ease, background 0.3s ease; border-radius:2px; }
        .qlc-bar-val { font-family:'JetBrains Mono',monospace; font-size:10px; font-weight:800; text-align:right; }
      `}</style>
    </div>
  );

  return (
    <MetricLineChart
      title="QUEUE LENGTH"
      baseData={h.baseline.queue_length}
      rlData={h.rl.queue_length}
      unit="veh"
      tooltipUnit=" veh"
      higherIsBetter={false}
      height={90}
      decimals={1}
      yTickFormatter={formatQueueTick}
      middleSlot={severityBars}
    />
  );
}
