"""
Evaluation Script — Universal DDQN vs Fixed-Time Baseline
Runs both controllers on both networks, collects metrics, saves CSV + summary.

Usage (from backend/ directory):
    python rl/evaluate.py
    python rl/evaluate.py --model ml/ddqn_final.pth --episodes 10
"""

import os
import sys
import csv
import argparse
import time
from pathlib import Path
import numpy as np

# ── Path setup ────────────────────────────────────────────────────────────────
RL_DIR      = Path(__file__).resolve().parent        # backend/rl/
BACKEND_DIR = RL_DIR.parent                          # backend/
REPO_ROOT   = BACKEND_DIR.parent                     # repo root
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(RL_DIR))

from services.sumo_controller import SumoController
from ml.ddqn_agent import DDQNAgent
from ml.state_extractor import ACTION_DIM, STATE_DIM, extract_traffic_state
from networks import NETWORK_CONFIGS


# ── Network configs ───────────────────────────────────────────────────────────
NETWORKS = [
    {
        "name":   "simple_intersection",
        "config": NETWORK_CONFIGS["simple_intersection"]["config_file"],
        "tls_id": NETWORK_CONFIGS["simple_intersection"]["tls_id"],
        "port":   8817,
        "edges":  NETWORK_CONFIGS["simple_intersection"]["edges"],
        "lanes":  NETWORK_CONFIGS["simple_intersection"]["lanes"],
    },
    {
        "name":   "urban_arterial",
        "config": NETWORK_CONFIGS["urban_arterial"]["config_file"],
        "tls_id": NETWORK_CONFIGS["urban_arterial"]["tls_id"],
        "port":   8818,
        "edges":  NETWORK_CONFIGS["urban_arterial"]["edges"],
        "lanes":  NETWORK_CONFIGS["urban_arterial"]["lanes"],
    },
]

EVAL_STEPS     = 500    # Steps per episode
WARMUP_STEPS   = 50     # Skip first N steps before recording


# ── State extractor ───────────────────────────────────────────────────────────

def get_state(sumo, net, current_phase, time_in_phase):
    return extract_traffic_state(
        conn=sumo.conn,
        tls_id=net["tls_id"],
        edges=net["edges"],
        lanes=net["lanes"],
        current_phase=current_phase,
        time_in_phase=time_in_phase,
    )


# ── Metric collection ─────────────────────────────────────────────────────────

def collect_step_metrics(sumo):
    try:
        vids = sumo.conn.vehicle.getIDList()
        if not vids:
            return {"avg_wait": 0.0, "avg_speed": 0.0, "queue": 0,
                    "stopped": 0, "vehicle_count": 0, "emerg_wait": 0.0}

        avg_wait  = float(np.mean([sumo.conn.vehicle.getWaitingTime(v) for v in vids]))
        avg_speed = float(np.mean([sumo.conn.vehicle.getSpeed(v) for v in vids]))
        stopped   = sum(1 for v in vids if sumo.conn.vehicle.getSpeed(v) < 0.1)
        queue     = sum(sumo.conn.lane.getLastStepHaltingNumber(l)
                        for l in sumo.conn.lane.getIDList()
                        if not l.startswith(":"))

        # Emergency vehicle waiting time
        emerg_waits = [sumo.conn.vehicle.getWaitingTime(v) for v in vids
                       if sumo.conn.vehicle.getTypeID(v) == "emergency"]
        emerg_wait = float(np.mean(emerg_waits)) if emerg_waits else 0.0

        return {
            "avg_wait":      avg_wait,
            "avg_speed":     avg_speed,
            "queue":         queue,
            "stopped":       stopped,
            "vehicle_count": len(vids),
            "emerg_wait":    emerg_wait,
        }
    except Exception:
        return {"avg_wait": 0.0, "avg_speed": 0.0, "queue": 0,
                "stopped": 0, "vehicle_count": 0, "emerg_wait": 0.0}


# ── Run one episode ───────────────────────────────────────────────────────────

def run_episode(sumo, net, agent=None):
    """
    Run one episode.
    agent=None → fixed-time baseline (no phase changes, SUMO uses its own TLS logic)
    agent=DDQNAgent → RL controller
    """
    tls_id = net["tls_id"]

    if sumo.is_running:
        sumo.close()
    sumo.start()

    if agent is not None:
        sumo.set_manual_control(tls_id)

    current_phase = 0
    time_in_phase = 0

    all_metrics = []

    for step in range(EVAL_STEPS):
        if agent is not None:
            state  = get_state(sumo, net, current_phase, time_in_phase)
            action = agent.select_action(state, training=False)

            if action != current_phase:
                time_in_phase = 0
                current_phase = action
            else:
                time_in_phase += 1

            sumo.set_traffic_light_phase(tls_id, current_phase)

        sumo.step()

        if step >= WARMUP_STEPS:
            all_metrics.append(collect_step_metrics(sumo))

    sumo.close()

    if not all_metrics:
        return {}

    return {
        "avg_wait":      float(np.mean([m["avg_wait"]      for m in all_metrics])),
        "avg_speed":     float(np.mean([m["avg_speed"]      for m in all_metrics])),
        "avg_queue":     float(np.mean([m["queue"]          for m in all_metrics])),
        "avg_stopped":   float(np.mean([m["stopped"]        for m in all_metrics])),
        "avg_vehicles":  float(np.mean([m["vehicle_count"]  for m in all_metrics])),
        "avg_emerg_wait":float(np.mean([m["emerg_wait"]     for m in all_metrics])),
        "peak_wait":     float(np.max( [m["avg_wait"]       for m in all_metrics])),
        "peak_queue":    float(np.max( [m["queue"]          for m in all_metrics])),
    }


# ── Main evaluation ───────────────────────────────────────────────────────────

def evaluate(model_path: str, num_episodes: int = 5):
    print("\n" + "="*65)
    print("📊  DDQN EVALUATION — Baseline vs RL Agent")
    print("="*65)
    print(f"Model:    {model_path}")
    print(f"Episodes: {num_episodes} per network per controller")
    print(f"Steps:    {EVAL_STEPS} per episode (warmup {WARMUP_STEPS})")
    print("="*65 + "\n")

    # Load trained agent
    print("🤖 Loading DDQN agent...")
    agent = DDQNAgent(
        state_dim=STATE_DIM, action_dim=ACTION_DIM,
        lr=0.0005, gamma=0.99,
        epsilon_start=0.0, epsilon_end=0.0, epsilon_decay=1.0,
    )
    agent.load(model_path)
    agent.set_eval_mode()
    print("✅ Agent loaded\n")

    # Results storage
    all_results = []
    summary     = {}

    for net in NETWORKS:
        name = net["name"]
        print(f"\n{'─'*50}")
        print(f"🌐 Network: {name}")
        print(f"{'─'*50}")

        baseline_results = []
        rl_results       = []

        sumo = SumoController(
            config_file=net["config"],
            port=net["port"],
            gui=False,
        )

        # ── Baseline episodes ──────────────────────────────────────────────
        print(f"\n[BASELINE] Running {num_episodes} episodes...")
        for ep in range(num_episodes):
            metrics = run_episode(sumo, net, agent=None)
            baseline_results.append(metrics)
            print(f"  ep{ep+1}: wait={metrics.get('avg_wait',0):.2f}s  "
                  f"speed={metrics.get('avg_speed',0):.2f}m/s  "
                  f"queue={metrics.get('avg_queue',0):.1f}  "
                  f"emerg_wait={metrics.get('avg_emerg_wait',0):.2f}s")

        # ── RL episodes ────────────────────────────────────────────────────
        print(f"\n[RL AGENT] Running {num_episodes} episodes...")
        for ep in range(num_episodes):
            metrics = run_episode(sumo, net, agent=agent)
            rl_results.append(metrics)
            print(f"  ep{ep+1}: wait={metrics.get('avg_wait',0):.2f}s  "
                  f"speed={metrics.get('avg_speed',0):.2f}m/s  "
                  f"queue={metrics.get('avg_queue',0):.1f}  "
                  f"emerg_wait={metrics.get('avg_emerg_wait',0):.2f}s")

        # ── Aggregate ──────────────────────────────────────────────────────
        def mean_key(results, key):
            vals = [r.get(key, 0) for r in results if r]
            return float(np.mean(vals)) if vals else 0.0

        keys = ["avg_wait", "avg_speed", "avg_queue", "avg_stopped",
                "avg_vehicles", "avg_emerg_wait", "peak_wait", "peak_queue"]

        b_agg = {k: mean_key(baseline_results, k) for k in keys}
        r_agg = {k: mean_key(rl_results,       k) for k in keys}

        summary[name] = {"baseline": b_agg, "rl": r_agg}

        # Store per-episode rows for CSV
        for ep in range(num_episodes):
            row = {"network": name, "episode": ep + 1}
            for k in keys:
                row[f"baseline_{k}"] = baseline_results[ep].get(k, 0) if ep < len(baseline_results) else 0
                row[f"rl_{k}"]       = rl_results[ep].get(k, 0)       if ep < len(rl_results)       else 0
            all_results.append(row)

        # ── Print network summary ──────────────────────────────────────────
        def pct(b, r, lower_better=True):
            if b == 0: return "—"
            p = ((r - b) / b) * 100
            sign = "↓" if lower_better else "↑"
            good = (p < 0) if lower_better else (p > 0)
            arrow = f"{sign} {abs(p):.1f}%"
            tag = "✅" if good else "❌"
            return f"{arrow} {tag}"

        print(f"\n{'─'*50}")
        print(f"  SUMMARY — {name}")
        print(f"{'─'*50}")
        print(f"  {'Metric':<22} {'Baseline':>10} {'RL Agent':>10}  {'Delta':>14}")
        print(f"  {'─'*22} {'─'*10} {'─'*10}  {'─'*14}")
        print(f"  {'Avg wait (s)':<22} {b_agg['avg_wait']:>10.2f} {r_agg['avg_wait']:>10.2f}  {pct(b_agg['avg_wait'], r_agg['avg_wait']):>14}")
        print(f"  {'Avg speed (m/s)':<22} {b_agg['avg_speed']:>10.2f} {r_agg['avg_speed']:>10.2f}  {pct(b_agg['avg_speed'], r_agg['avg_speed'], False):>14}")
        print(f"  {'Avg queue (veh)':<22} {b_agg['avg_queue']:>10.1f} {r_agg['avg_queue']:>10.1f}  {pct(b_agg['avg_queue'], r_agg['avg_queue']):>14}")
        print(f"  {'Peak wait (s)':<22} {b_agg['peak_wait']:>10.2f} {r_agg['peak_wait']:>10.2f}  {pct(b_agg['peak_wait'], r_agg['peak_wait']):>14}")
        print(f"  {'Emerg wait (s)':<22} {b_agg['avg_emerg_wait']:>10.2f} {r_agg['avg_emerg_wait']:>10.2f}  {pct(b_agg['avg_emerg_wait'], r_agg['avg_emerg_wait']):>14}")

    # ── Save CSV ───────────────────────────────────────────────────────────────
    out_dir = str(RL_DIR / "logs")
    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, "evaluation_results.csv")

    if all_results:
        fieldnames = list(all_results[0].keys())
        with open(csv_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(all_results)
        print(f"\n💾 CSV saved to: {csv_path}")

    # ── Final cross-network summary ────────────────────────────────────────────
    print("\n" + "="*65)
    print("🏆  FINAL CROSS-NETWORK SUMMARY")
    print("="*65)

    all_b_waits, all_r_waits   = [], []
    all_b_speeds, all_r_speeds = [], []
    all_b_emerg, all_r_emerg   = [], []

    for name, res in summary.items():
        b, r = res["baseline"], res["rl"]
        all_b_waits.append(b["avg_wait"]);   all_r_waits.append(r["avg_wait"])
        all_b_speeds.append(b["avg_speed"]); all_r_speeds.append(r["avg_speed"])
        all_b_emerg.append(b["avg_emerg_wait"]); all_r_emerg.append(r["avg_emerg_wait"])

    def overall_improvement(b_list, r_list, lower_better=True):
        b = np.mean(b_list); r = np.mean(r_list)
        if b == 0: return 0.0
        pct = ((r - b) / b) * 100
        return -pct if lower_better else pct

    print(f"\n  Overall waiting time improvement:   {overall_improvement(all_b_waits, all_r_waits):.1f}%")
    print(f"  Overall speed improvement:          {overall_improvement(all_b_speeds, all_r_speeds, False):.1f}%")
    print(f"  Overall emergency wait improvement: {overall_improvement(all_b_emerg, all_r_emerg):.1f}%")
    print(f"\n  Results saved to: {csv_path}")
    print("="*65 + "\n")

    return summary


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    default_model = str(BACKEND_DIR / "ml" / "ddqn_simple.pth")
    parser = argparse.ArgumentParser(description="Evaluate trained DDQN vs baseline")
    parser.add_argument("--model",    type=str, default=default_model,
                        help="Path to trained model .pth file")
    parser.add_argument("--episodes", type=int, default=5,
                        help="Number of evaluation episodes per network (default: 5)")
    args = parser.parse_args()

    model_path = args.model if os.path.isabs(args.model) else str((BACKEND_DIR / args.model).resolve())

    if not os.path.exists(model_path):
        print(f"❌ Model not found at: {model_path}")
        print("   Run training first: python backend/rl/train_universal.py")
        sys.exit(1)

    evaluate(model_path, num_episodes=args.episodes)


if __name__ == "__main__":
    main()