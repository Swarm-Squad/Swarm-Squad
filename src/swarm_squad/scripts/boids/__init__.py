"""
Boids: Reynolds flocking over the campus with adjustable cohesion, separation and alignment.
"""

import argparse
import math
import time

from swarm_squad import geo, store
from swarm_squad.scripts.boids.sim import BEHAVIOURS, BoidsConfig, Flock, metrics, world

FRAME_SECONDS = 0.05
METRIC_SECONDS = 1.0


def main(argv=None):
    defaults = BoidsConfig()
    parser = argparse.ArgumentParser(prog="swarm-squad run boids", description=__doc__)
    parser.add_argument("--boids", type=int, default=defaults.boids)
    parser.add_argument("--cohesion", type=float, default=defaults.cohesion)
    parser.add_argument("--separation", type=float, default=defaults.separation)
    parser.add_argument("--alignment", type=float, default=defaults.alignment)
    parser.add_argument("--seed", type=int, default=defaults.seed)
    parser.add_argument("--headless", action="store_true", help="No matplotlib window")
    parser.add_argument(
        "--duration",
        type=float,
        help="Headless run time in seconds (default: until Ctrl+C)",
    )
    args = parser.parse_args(argv)
    cfg = BoidsConfig(
        args.boids, args.cohesion, args.separation, args.alignment, args.seed
    )
    if args.headless:
        run(cfg, args.duration)
    else:
        from swarm_squad.scripts.boids.gui import show

        show(cfg, Feed(cfg))
    return 0


def run(cfg, duration=None):
    """Fly the flock without a window, publishing to the store until `duration` seconds pass."""
    flock, feed = Flock(cfg), Feed(cfg)
    weights = (cfg.cohesion, cfg.separation, cfg.alignment)
    end = time.monotonic() + duration if duration else math.inf
    try:
        while time.monotonic() < end:
            feed(flock, flock.step(*weights), weights)
            time.sleep(FRAME_SECONDS)
    except KeyboardInterrupt:
        pass


class Feed:
    """Publishes a flock to the store: telemetry every call, metrics once a second."""

    def __init__(self, cfg):
        store.begin("boids", boids=cfg.boids, seed=cfg.seed)
        self.start, self.last_metric = time.monotonic(), -math.inf

    def __call__(self, flock, dominant, weights):
        t = time.monotonic() - self.start
        behaviour = [BEHAVIOURS[d] for d in dominant]
        store.write(
            "telemetry",
            geo.telemetry(
                world(flock.positions), flock.velocities, behaviour=behaviour
            ),
        )
        cohesion, separation, alignment = weights
        store.write(
            "mission",
            [
                {
                    "scenario": "boids",
                    "t": round(t, 1),
                    "boids": len(flock.positions),
                    "cohesion": cohesion,
                    "separation": separation,
                    "alignment": alignment,
                }
            ],
        )
        if t - self.last_metric >= METRIC_SECONDS:
            store.write("metric", [{"t": round(t, 1), **metrics(flock)}])
            self.last_metric = t
