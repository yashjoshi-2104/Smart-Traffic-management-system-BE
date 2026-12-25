// store/TrafficStore.ts
import { create } from "zustand";
import type {
  BackendStateMessage,
  ConnectionStatus,
  DualSimState,
  EmergencyData,
  MetricsHistory,
  SimulationState,
  TrafficLight,
} from "../types";
import { normalizeDualSimMessage } from "./normalizeState";

const MAX_HISTORY = 60;

interface TrafficStore {
  // Connection
  connectionStatus: ConnectionStatus;
  setConnectionStatus: (s: ConnectionStatus) => void;

  // Simulation lifecycle flags
  isRunning: boolean;
  setIsRunning: (v: boolean) => void;
  isConfiguring: boolean;
  setIsConfiguring: (v: boolean) => void;

  // Latest sim states
  baseline: SimulationState | null;
  rl: SimulationState | null;
  syncDiff: number;
  emergency: EmergencyData | null;

  // Traffic lights
  trafficLights: TrafficLight[];
  setTrafficLights: (tls: TrafficLight[]) => void;

  // Rolling chart metrics history
  metricsHistory: MetricsHistory;

  // Actions
  applyDualState: (state: DualSimState | BackendStateMessage) => void;
  resetHistory: () => void;
}

// ── Store helpers ─────────────────────────────────────────────────────────────
const emptyMetrics = (): MetricsHistory => ({
  timestamps: [],
  baseline: { avg_speed: [], avg_waiting_time: [], queue_length: [], throughput: [] },
  rl:       { avg_speed: [], avg_waiting_time: [], queue_length: [], throughput: [] },
});

// Keep rolling window bounded to MAX_HISTORY points so charts stay smooth
const push = (arr: number[], val: number) => {
  const next = [...arr, val];
  return next.length > MAX_HISTORY ? next.slice(-MAX_HISTORY) : next;
};

// ── Zustand store ─────────────────────────────────────────────────────────────
export const useTrafficStore = create<TrafficStore>((set) => ({
  connectionStatus: "disconnected",
  setConnectionStatus: (s) => set({ connectionStatus: s }),

  isRunning: false,
  setIsRunning: (v) => set({ isRunning: v }),

  isConfiguring: false,
  setIsConfiguring: (v) => set({ isConfiguring: v }),

  baseline:  null,
  rl:        null,
  syncDiff:  0,
  emergency: null,

  trafficLights: [],
  setTrafficLights: (tls) => set({ trafficLights: tls }),

  metricsHistory: emptyMetrics(),

  applyDualState: (raw) => {
    set((store) => {
      const h = store.metricsHistory;
      const { baseline, rl, syncDiff, isRunning, emergency } = normalizeDualSimMessage(raw);

      if (!baseline && !rl) {
        return { baseline: null, rl: null, syncDiff, isRunning, emergency };
      }

      const bm = baseline?.metrics;
      const rm = rl?.metrics;

      return {
        baseline,
        rl,
        syncDiff,
        isRunning,
        emergency,
        metricsHistory: {
          timestamps: push(h.timestamps, Date.now()),
          baseline: {
            avg_speed:        push(h.baseline.avg_speed,        bm?.avg_speed ?? 0),
            avg_waiting_time: push(h.baseline.avg_waiting_time, bm?.avg_waiting_time ?? 0),
            queue_length:     push(h.baseline.queue_length,     bm?.queue_length ?? 0),
            throughput:       push(h.baseline.throughput,       bm?.throughput ?? 0),
          },
          rl: {
            avg_speed:        push(h.rl.avg_speed,        rm?.avg_speed ?? 0),
            avg_waiting_time: push(h.rl.avg_waiting_time, rm?.avg_waiting_time ?? 0),
            queue_length:     push(h.rl.queue_length,     rm?.queue_length ?? 0),
            throughput:       push(h.rl.throughput,       rm?.throughput ?? 0),
          },
        },
      };
    });
  },

  resetHistory: () =>
    set({ metricsHistory: emptyMetrics(), baseline: null, rl: null, emergency: null }),
}));
