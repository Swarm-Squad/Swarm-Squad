"""
Formation: agents arrange themselves to keep high-quality communication links.
"""

import argparse
import time

import numpy as np

from swarm_squad import geo, store
from swarm_squad.scripts.formation.sim import Formation, FormationConfig


def main(argv=None):
    defaults = FormationConfig()
    parser = argparse.ArgumentParser(
        prog="swarm-squad run formation", description=__doc__
    )
    parser.add_argument("--iterations", type=int, default=defaults.iterations)
    parser.add_argument(
        "--threshold",
        type=float,
        default=defaults.threshold,
        help="Reception probability for a neighbour link",
    )
    parser.add_argument(
        "--alpha", type=float, default=defaults.alpha, help="Antenna characteristic"
    )
    parser.add_argument(
        "--delta", type=float, default=defaults.delta, help="Required data rate"
    )
    parser.add_argument(
        "--exponent", type=float, default=defaults.exponent, help="Path-loss exponent"
    )
    parser.add_argument(
        "--r0", type=float, default=defaults.r0, help="Reference distance"
    )
    parser.add_argument("--headless", action="store_true", help="No matplotlib window")
    parser.add_argument(
        "--rate",
        type=float,
        default=10.0,
        help="Headless iterations per second (0: no pacing)",
    )
    args = parser.parse_args(argv)
    cfg = FormationConfig(
        args.iterations, args.alpha, args.delta, args.exponent, args.r0, args.threshold
    )
    if args.headless:
        run(cfg, args.rate)
    else:
        from swarm_squad.scripts.formation.gui import show

        show(cfg, Feed(cfg))
    return 0


def run(cfg, rate=10.0):
    """Iterate without a window until the formation converges or the iteration budget runs out."""
    formation, feed = Formation(cfg), Feed(cfg)
    try:
        while formation.iteration < cfg.iterations and not formation.converged:
            formation.step()
            feed(formation)
            if rate:
                time.sleep(1 / rate)
    except KeyboardInterrupt:
        pass


class Feed:
    """Publishes a formation to the store after every iteration."""

    def __init__(self, cfg):
        store.begin("formation", agents=len(cfg.positions), threshold=cfg.threshold)
        self.start, self.previous = time.monotonic(), None

    def __call__(self, formation):
        now, p = time.monotonic(), formation.world()
        v = (
            np.zeros_like(p)
            if self.previous is None
            else (p - self.previous[1]) / (now - self.previous[0])
        )
        self.previous = now, p
        t = round(now - self.start, 1)
        store.write("telemetry", geo.telemetry(p, v))
        store.write(
            "mission",
            [
                {
                    "scenario": "formation",
                    "t": t,
                    "iteration": formation.iteration,
                    "converged": int(formation.converged),
                }
            ],
        )
        store.write(
            "metric",
            [
                {
                    "t": t,
                    "Jn (communication performance)": formation.Jn[-1],
                    "rn (mean neighbour distance, m)": formation.rn[-1]
                    * formation.cfg.metres_per_unit,
                }
            ],
        )
        if formation.converged:
            text = f"Formation converged: Jn steady at {formation.Jn[-1]} after {formation.iteration} iterations"
            store.write(
                "event", [{"t": t, "kind": "converged", "vehicle": None, "text": text}]
            )
            print(text)
