"""
DDQN Controller - Trained RL Model for Traffic Signal Control

Integrates trained DDQN model with the backend SUMO controller.
Uses universal 25-value state (matches train_universal.py).
"""

import os
import numpy as np
from typing import Optional, Dict

from .ddqn_agent import DDQNAgent
from .state_extractor import ACTION_DIM, STATE_DIM, extract_traffic_state


class DDQNController:
    """
    Controller that uses trained DDQN model for traffic signal control.
    Supports any network topology via injected edge/lane configuration.
    State dim: 25 (universal — matches train_universal.py)

    Phase mapping for B1 (urban arterial — 8 phases):
        Agent action 0 → SUMO phase 0  (N/S left-turn green)
        Agent action 1 → SUMO phase 2  (N/S straight green)
        Agent action 2 → SUMO phase 4  (E/W left-turn green)
        Agent action 3 → SUMO phase 6  (E/W straight green)
    Yellow phases (1, 3, 5, 7) are handled by SUMO automatically
    when the controller holds a green phase long enough.

    For simple intersection (4 phases), PHASE_MAP is identity (0→0,1→1,2→2,3→3).
    """

    def __init__(
        self,
        sumo_controller,
        model_path: Optional[str] = None,
        tls_id: str = "center",
        edges: Optional[Dict[str, str]] = None,
        lanes: Optional[Dict[str, str]] = None,
        phase_map: Optional[Dict[int, int]] = None,
    ):
        self.sumo   = sumo_controller
        self.tls_id = tls_id

        self.edges = edges or {
            'north': 'north_in',
            'south': 'south_in',
            'east':  'east_in',
            'west':  'west_in',
        }
        self.lanes = lanes or {
            'north': 'north_in_0',
            'south': 'south_in_0',
            'east':  'east_in_0',
            'west':  'west_in_0',
        }

        # Phase map: agent action (0-3) → actual SUMO phase index
        # Default is identity (simple intersection has 4 phases: 0,1,2,3)
        # For urban arterial B1 (8 phases), dual_sim_manager passes {0:0,1:2,2:4,3:6}
        self.PHASE_MAP = phase_map if phase_map else {0: 0, 1: 1, 2: 2, 3: 3}

        # State tracking (always in agent action space 0-3)
        self.current_phase   = 0
        self.time_in_phase   = 0
        self.step_count      = 0
        self.MIN_PHASE_STEPS = 10    # Hold each phase at least 10 steps
        self.MAX_PHASE_STEPS = 45    # Force switch after 45 steps
        self.STARVATION_LIMIT = 60   # Max steps any phase can be skipped
        self.last_phase_step = {0: 0, 1: 0, 2: 0, 3: 0}

        # Initialize DDQN agent — 25-value state, 4 actions
        print(f"🤖 Initializing DDQN agent (state_dim={STATE_DIM})...")
        self.agent = DDQNAgent(
            state_dim=STATE_DIM,
            action_dim=ACTION_DIM,
            lr=0.0005,
            gamma=0.99,
            epsilon_start=0.0,
            epsilon_end=0.0,
            epsilon_decay=1.0,
        )

        # Resolve model path
        if model_path is None:
            model_path = os.path.join(os.path.dirname(__file__), "ddqn_simple.pth")

        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"❌ Trained model not found at: {model_path}\n"
                f"Please copy the trained .pth file to backend/ml/ after training completes."
            )

        print(f"📂 Loading model from: {model_path}")
        self.agent.load(model_path)
        self.agent.set_eval_mode()
        print("✅ DDQN Controller ready (25-value state)!")
        print(f"   Phase map: {self.PHASE_MAP}")

    # ── Inference ─────────────────────────────────────────────────────────────

    def get_action(self) -> int:
        """
        Get next action from trained DDQN model.
        Returns actual SUMO phase index (mapped from agent action 0-3).
        """
        self.time_in_phase += 1
        self.step_count    += 1

        # Track when current phase last ran
        self.last_phase_step[self.current_phase] = self.step_count

        # Check for starving phase (not run in STARVATION_LIMIT steps)
        starving_phase = None
        max_skipped    = 0
        for phase in range(4):
            if phase == self.current_phase:
                continue
            steps_since = self.step_count - self.last_phase_step[phase]
            if steps_since > self.STARVATION_LIMIT and steps_since > max_skipped:
                max_skipped    = steps_since
                starving_phase = phase

        # Force switch to starving phase
        if starving_phase is not None:
            self.current_phase = starving_phase
            self.time_in_phase = 0
            return self.PHASE_MAP.get(self.current_phase, self.current_phase)

        # Force switch after max steps
        if self.time_in_phase >= self.MAX_PHASE_STEPS:
            state      = self._get_state()
            new_action = self.agent.select_action(state, training=False)
            if new_action in (0, 1, 2, 3) and new_action != self.current_phase:
                self.current_phase = new_action
            else:
                self.current_phase = min(
                    [p for p in range(4) if p != self.current_phase],
                    key=lambda p: self.last_phase_step[p]
                )
            self.time_in_phase = 0
            return self.PHASE_MAP.get(self.current_phase, self.current_phase)

        # Normal operation: query agent after minimum phase duration
        if self.time_in_phase >= self.MIN_PHASE_STEPS:
            state      = self._get_state()
            new_action = self.agent.select_action(state, training=False)
            if new_action in (0, 1, 2, 3) and new_action != self.current_phase:
                self.current_phase = new_action
                self.time_in_phase = 0

        # ── KEY FIX: map agent action to actual SUMO phase index ─────────────
        return self.PHASE_MAP.get(self.current_phase, self.current_phase)

    def reset(self):
        self.current_phase   = 0
        self.time_in_phase   = 0
        self.step_count      = 0
        self.last_phase_step = {0: 0, 1: 0, 2: 0, 3: 0}

    # ── State extraction (shared across train / eval / serve) ─────────────────

    def _get_state(self) -> np.ndarray:
        return extract_traffic_state(
            conn=self.sumo.conn,
            tls_id=self.tls_id,
            edges=self.edges,
            lanes=self.lanes,
            current_phase=self.current_phase,
            time_in_phase=self.time_in_phase,
        )