// components/MainDashboard.tsx
import { useState } from "react";
import ControlPanel from "./ControlPanel/ControlPanel";
import LiveComparison from "./LiveComparison/LiveComparison";
import MetricsComparison from "./MetricsComparison/MetricsComparison";
import { NetworkSelector } from "./NetworkSelector/NetworkSelector";
import SessionRecorder from "./SessionRecorder/SessionRecorder";
import StatsCards from "./StatsCards/StatsCards";
import TopBar from "./TopBar";
import useKeyboardShortcuts from "../hooks/useKeyboardShortcuts";
import { getTrafficLights, startSimulation, stopSimulation } from "../services/apiClient";
import { useTrafficStore } from "../store/TrafficStore";

const T = {
  red:   "#dc2626",
  amber: "#f59e0b",
  green: "#16a34a",
};

// ── Shared layout chrome ──────────────────────────────────────────────────────
export function SectionHeader({
  title,
  sub,
  accentColor,
}: {
  title: string;
  sub?: string;
  accentColor: string;
}) {
  return (
    <div className="sh">
      <div className="sh-bar" style={{ background: accentColor, boxShadow: `0 0 6px ${accentColor}66` }} />
      <span className="sh-title" style={{ color: accentColor }}>{title}</span>
      {sub && <span className="sh-sub">{sub}</span>}
      <style>{`
        .sh { display:flex; align-items:center; gap:8px; padding:10px 14px; border-bottom:1px solid #e2ddd5; background:#fff; flex-shrink:0; }
        .sh-bar { width:3px; height:14px; border-radius:2px; flex-shrink:0; }
        .sh-title { font-family:'JetBrains Mono',monospace; font-size:9px; font-weight:800; letter-spacing:0.14em; }
        .sh-sub { font-family:'JetBrains Mono',monospace; font-size:8px; color:#a1a1aa; letter-spacing:0.08em; }
      `}</style>
    </div>
  );
}

function ErrorToast({ msg, onDismiss }: { msg: string; onDismiss: () => void }) {
  return (
    <div className="et" onClick={onDismiss}>
      <span style={{ color: T.red, fontSize: "0.8rem" }}>⚠</span>
      <span className="et-msg">{msg}</span>
      <span style={{ color: `${T.red}66`, fontSize: "0.65rem" }}>✕</span>
      <style>{`
        .et { position:fixed; bottom:1rem; left:50%; transform:translateX(-50%); display:flex; align-items:center; gap:0.6rem; padding:0.6rem 1rem; background:#fff; border:1px solid rgba(220,38,38,0.4); box-shadow:0 4px 20px rgba(220,38,38,0.15); cursor:pointer; z-index:1000; animation:slide-up 0.2s ease; max-width:440px; border-radius:4px; }
        .et-msg { font-family:'JetBrains Mono',monospace; font-size:0.6rem; color:${T.red}; flex:1; line-height:1.5; }
      `}</style>
    </div>
  );
}

// ── Main dashboard ────────────────────────────────────────────────────────────
export default function MainDashboard() {
  const { isRunning, isConfiguring, setIsRunning, resetHistory, setTrafficLights } =
    useTrafficStore();
  const [globalError, setGlobalError] = useState<string | null>(null);

  const handleStart = async () => {
    if (isConfiguring) return;
    try {
      await startSimulation();
      const tls = await getTrafficLights();
      setTrafficLights(tls);
      setIsRunning(true);
    } catch (e) {
      setGlobalError(e instanceof Error ? e.message : "Failed to start");
    }
  };

  const handleStop = async () => {
    try {
      await stopSimulation();
      setIsRunning(false);
      resetHistory();
    } catch (e) {
      setGlobalError(e instanceof Error ? e.message : "Failed to stop");
    }
  };

  useKeyboardShortcuts(handleStart, handleStop);

  return (
    <div className="dashboard">
      <TopBar />
      {isRunning && <StatsCards />}

      <div className="dashboard-body">
        <aside className="panel-left">
          <SectionHeader title="CONTROL" sub="simulation settings" accentColor={T.red} />
          <div className="left-scroll">
            <div className="left-section">
              <NetworkSelector disabled={isRunning} onError={setGlobalError} />
            </div>
            <div className="left-divider" />
            <ControlPanel />
            {isRunning && (
              <>
                <div className="left-divider" />
                <div className="left-section recorder-section">
                  <SessionRecorder />
                </div>
              </>
            )}
          </div>
        </aside>

        <main className="panel-center">
          <SectionHeader title="METRICS" sub="live comparison — baseline vs rl agent" accentColor={T.amber} />
          <div className="center-scroll">
            <MetricsComparison />
          </div>
        </main>

        <aside className="panel-right">
          <SectionHeader title="LIVE DATA" sub="real-time readout" accentColor={T.green} />
          <div className="right-scroll">
            <LiveComparison />
          </div>
        </aside>
      </div>

      {globalError && <ErrorToast msg={globalError} onDismiss={() => setGlobalError(null)} />}

      <style>{`
        .dashboard { display:flex; flex-direction:column; height:100vh; overflow:hidden; background:#f7f6f1; }
        .dashboard-body { display:grid; grid-template-columns:224px 1fr 292px; flex:1; overflow:hidden; min-height:0; }
        .panel-left  { display:flex; flex-direction:column; border-right:1px solid #e2ddd5; background:#f2f1ec; overflow:hidden; }
        .panel-center { display:flex; flex-direction:column; border-right:1px solid #e2ddd5; background:#f7f6f1; overflow:hidden; }
        .panel-right  { display:flex; flex-direction:column; background:#f2f1ec; overflow:hidden; }
        .left-scroll  { flex:1; overflow-y:auto; display:flex; flex-direction:column; }
        .center-scroll { flex:1; overflow-y:auto; min-height:0; }
        .right-scroll  { flex:1; overflow-y:auto; min-height:0; }
        .left-section { padding:0.65rem 0.75rem; }
        .left-divider { height:1px; background:#e2ddd5; flex-shrink:0; }
        .recorder-section { margin-top:auto; }
        @media (max-width:900px) {
          .dashboard-body { grid-template-columns:1fr; }
          .panel-left  { border-right:none; border-bottom:1px solid #e2ddd5; }
          .panel-center { border-right:none; border-bottom:1px solid #e2ddd5; }
        }
      `}</style>
    </div>
  );
}
