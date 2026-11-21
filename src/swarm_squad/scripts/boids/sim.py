"""
Boids: Reynolds flocking (cohesion, separation, alignment) in a 100 m x 100 m x 45 m box.

Pure computation, no I/O. Boids move one at a time, each seeing the boids already
moved this step, as in the original demo.
"""

from dataclasses import dataclass

import numpy as np

BEHAVIOURS = ("cohesion", "separation", "alignment")
BOX = np.array([100.0, 100.0, 45.0])
COHESION_RADIUS, SEPARATION_RADIUS, ALIGNMENT_RADIUS = 20.0, 10.0, 15.0
COHESION_GAIN, SEPARATION_GAIN, ALIGNMENT_GAIN = 0.05, 0.05, 0.25
WALL_PUSH = 1.0
MIN_SPEED, MAX_SPEED = 5.0, 15.0
STEP = 0.5
ALTITUDE = (30.0, 100.0)  # map altitude range the box height is drawn at


@dataclass(frozen=True)
class BoidsConfig:
    boids: int = 50
    cohesion: float = 0.2
    separation: float = 0.1
    alignment: float = 0.3
    seed: int | None = None


class Flock:
    def __init__(self, cfg: BoidsConfig):
        rng = np.random.default_rng(cfg.seed)
        self.positions = rng.random((cfg.boids, 3)) * BOX
        self.velocities = rng.random((cfg.boids, 3)) - 0.5

    def step(self, cohesion, separation, alignment):
        """Move every boid once; returns each boid's dominant behaviour (index into BEHAVIOURS)."""
        p, v = self.positions, self.velocities
        dominant = np.empty(len(p), dtype=int)
        for i in range(len(p)):
            diff = p[i] - p
            dist = np.linalg.norm(diff, axis=1)
            others = np.arange(len(p)) != i
            pulls = (
                _toward(p[others & (dist < COHESION_RADIUS)], p[i])
                * COHESION_GAIN
                * cohesion,
                _away(diff, dist, others & (dist < SEPARATION_RADIUS))
                * SEPARATION_GAIN
                * separation,
                _toward(v[others & (dist < ALIGNMENT_RADIUS)], v[i])
                * ALIGNMENT_GAIN
                * alignment,
            )
            dominant[i] = np.argmax([np.linalg.norm(f) for f in pulls])
            wall = np.where(p[i] < 0, WALL_PUSH, np.where(p[i] > BOX, -WALL_PUSH, 0.0))
            v[i] += pulls[0] + pulls[1] + pulls[2] + wall
            speed = np.linalg.norm(v[i])
            if speed > MAX_SPEED:
                v[i] = v[i] / speed * MAX_SPEED
            elif speed < MIN_SPEED:
                v[i] = v[i] / speed * MIN_SPEED
            p[i] += v[i] * STEP
        return dominant


def world(positions):
    """Box coordinates to map metres: centred on the map origin, height drawn at 30-100 m."""
    lo, hi = ALTITUDE
    return np.column_stack(
        [positions[:, :2] - BOX[:2] / 2, lo + positions[:, 2] / BOX[2] * (hi - lo)]
    )


def metrics(flock):
    """Flock-level indicators for the live plot."""
    p, v = flock.positions, flock.velocities
    gaps = np.linalg.norm(p[:, None] - p[None], axis=-1)
    np.fill_diagonal(gaps, np.inf)
    return {
        "Mean speed (m/s)": float(np.linalg.norm(v, axis=1).mean()),
        "Flock spread (m)": float(np.sqrt(((p - p.mean(0)) ** 2).sum(1).mean())),
        "Nearest neighbour (m)": float(gaps.min(1).mean()) if len(p) > 1 else 0.0,
    }


def _toward(targets, current):
    return targets.mean(0) - current if len(targets) else np.zeros(3)


def _away(diff, dist, close):
    return (diff[close] / (dist[close] * dist[close])[:, None]).sum(0)
