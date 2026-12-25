// components/MetricsComparison/MetricsComparison.tsx
import WaitingTimeChart from "./WaitingTimeChart";
import QueueLengthChart from "./QueueLengthChart";
import MetricLineChart from "./MetricLineChart";
import { useTrafficStore } from "../../store/TrafficStore";

// ── Main ──────────────────────────────────────────────────────────────────────
export default function MetricsComparison() {
  const { metricsHistory: h, isRunning } = useTrafficStore();

  return (
    <div className="mc">
      <div className="mc-toolbar">
        <div className="mc-legend">
          <div className="mc-dot" style={{ background: "#1d4ed8" }} />
          <span className="mc-lbl" style={{ color: "#1d4ed8" }}>Baseline</span>
          <div className="mc-dot" style={{ background: "#15803d" }} />
          <span className="mc-lbl" style={{ color: "#15803d" }}>RL Agent</span>
        </div>
        {isRunning && (
          <div className="mc-live">
            <div className="mc-live-dot" />
            <span>LIVE</span>
          </div>
        )}
      </div>

      {/* 2-column chart grid */}
      <div className="mc-grid">
        <div className="mc-full"><WaitingTimeChart /></div>
        <div className="mc-half">
          <MetricLineChart
            title="AVG SPEED"
            baseData={h.baseline.avg_speed}
            rlData={h.rl.avg_speed}
            unit="m/s"
            higherIsBetter={true}
            height={110}
          />
        </div>
        <div className="mc-half"><QueueLengthChart /></div>
        <div className="mc-full">
          <MetricLineChart
            title="THROUGHPUT"
            baseData={h.baseline.throughput}
            rlData={h.rl.throughput}
            unit="veh"
            higherIsBetter={true}
            height={110}
          />
        </div>
      </div>

      <style>{`
        .mc { display:flex; flex-direction:column; height:100%; background:#f7f6f1; }

        .mc-toolbar {
          display:flex; align-items:center; gap:10px;
          padding:8px 14px;
          background:#fff; border-bottom:1px solid #e2ddd5;
          flex-shrink:0;
        }
        .mc-legend { display:flex; align-items:center; gap:6px; flex:1; }
        .mc-dot { width:9px; height:9px; border-radius:50%; }
        .mc-lbl { font-family:'JetBrains Mono',monospace; font-size:9px; font-weight:700; margin-right:4px; }

        /* EASTER EGG: live dot = traffic green */
        .mc-live {
          display:flex; align-items:center; gap:5px;
          font-family:'JetBrains Mono',monospace; font-size:9px; font-weight:700;
          color:#16a34a; letter-spacing:0.12em;
        }
        .mc-live-dot {
          width:7px; height:7px; border-radius:50%;
          background:#16a34a; box-shadow:0 0 8px rgba(22,163,74,0.4);
          animation:signal-pulse 1.5s ease-in-out infinite;
        }

        .mc-grid {
          flex:1; overflow-y:auto;
          display:grid; grid-template-columns:1fr 1fr;
          gap:10px; padding:12px;
          align-content:start;
        }
        .mc-full { grid-column:1 / -1; }
        .mc-half { grid-column:span 1; }
      `}</style>
    </div>
  );
}
