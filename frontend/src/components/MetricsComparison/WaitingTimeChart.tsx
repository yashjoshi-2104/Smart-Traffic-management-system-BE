// components/MetricsComparison/WaitingTimeChart.tsx
import { useTrafficStore } from "../../store/TrafficStore";
import MetricLineChart from "./MetricLineChart";

const formatSecondsTick = (v: string | number) => `${v}s`;

// ── Component ─────────────────────────────────────────────────────────────────
export default function WaitingTimeChart() {
  const { metricsHistory: h } = useTrafficStore();

  return (
    <MetricLineChart
      title="WAIT TIME"
      baseData={h.baseline.avg_waiting_time}
      rlData={h.rl.avg_waiting_time}
      unit="seconds"
      tooltipUnit="s"
      higherIsBetter={false}
      height={130}
      decimals={2}
      borderWidth={2}
      maxTicksLimit={5}
      yTickFormatter={formatSecondsTick}
    />
  );
}
