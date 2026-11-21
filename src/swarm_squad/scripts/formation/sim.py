"""
Communication-aware formation control: agents move until every link reaches high
communication quality, tracked by the indicators Jn (link quality) and rn
(neighbour distance).

Pure computation, no I/O. Within an iteration agents move one at a time, each
seeing the agents already moved, as in the original demo. Positions are in the
controller's own units; `world()` scales them to map metres.
"""

from dataclasses import dataclass

import numpy as np

AGENTS = ((-5, 14), (-5, -19), (0, 0), (35, -4), (68, 0), (72, 13), (72, -18))
ALTITUDE = 50.0
CONVERGED_AFTER = 20  # iterations with an unchanged Jn (to 4 decimals)


@dataclass(frozen=True)
class FormationConfig:
    iterations: int = 500
    alpha: float = 1e-5  # antenna characteristic
    delta: float = 2  # required application data rate
    exponent: float = 3  # path-loss exponent
    r0: float = 5  # reference distance
    threshold: float = 0.94  # reception probability that makes two agents neighbours
    positions: tuple = AGENTS
    metres_per_unit: float = 6.0


class Formation:
    def __init__(self, cfg: FormationConfig):
        self.cfg = cfg
        self.positions = np.array(cfg.positions, dtype=float)
        n = len(self.positions)
        self.quality = np.zeros((n, n))  # phi_ij = g_ij * a_ij
        self.distances = np.zeros((n, n))
        self.links = np.zeros((n, n))  # a_ij, the far-field reception probability
        self.Jn, self.rn = [], []
        self.centre = self.positions.mean(0)

    @property
    def iteration(self):
        return len(self.Jn)

    @property
    def converged(self):
        return (
            len(self.Jn) >= CONVERGED_AFTER
            and len(set(self.Jn[-CONVERGED_AFTER:])) == 1
        )

    def step(self):
        """Move every agent once; returns (Jn, rn) rounded to 4 decimals."""
        cfg, q = self.cfg, self.positions
        beta = cfg.alpha * (2**cfg.delta - 1)
        for i in range(len(q)):
            u = np.zeros(2)
            for j in range(len(q)):
                if j == i:
                    continue
                rij = calculate_distance(q[i], q[j])
                aij = calculate_aij(cfg.alpha, cfg.delta, rij, cfg.r0, cfg.exponent)
                gij = calculate_gij(rij, cfg.r0)
                rho = (
                    calculate_rho_ij(beta, cfg.exponent, rij, cfg.r0)
                    if aij >= cfg.threshold
                    else 0
                )
                eij = (q[i] - q[j]) / np.sqrt(rij)
                u[0] += rho * eij[0]
                u[1] += rho * eij[1]
                self.quality[i, j] = self.quality[j, i] = gij * aij
                self.distances[i, j] = self.distances[j, i] = rij
                self.links[i, j] = self.links[j, i] = aij
            q[i, 0] += u[0]
            q[i, 1] += u[1]
        self.Jn.append(round(calculate_Jn(self.quality, self.links, cfg.threshold), 4))
        self.rn.append(
            round(calculate_rn(self.distances, self.links, cfg.threshold), 4)
        )
        return self.Jn[-1], self.rn[-1]

    def world(self):
        """Agent positions in map metres, centred on the starting formation, at flight altitude."""
        xy = (self.positions - self.centre) * self.cfg.metres_per_unit
        return np.column_stack([xy, np.full(len(xy), ALTITUDE)])


def calculate_distance(agent_i, agent_j):
    return np.sqrt((agent_i[0] - agent_j[0]) ** 2 + (agent_i[1] - agent_j[1]) ** 2)


def calculate_aij(alpha, delta, rij, r0, v):
    """Communication quality in the antenna far field."""
    return np.exp(-alpha * (2**delta - 1) * (rij / r0) ** v)


def calculate_gij(rij, r0):
    """Communication quality in the antenna near field."""
    return rij / np.sqrt(rij**2 + r0**2)


def calculate_rho_ij(beta, v, rij, r0):
    """Derivative of phi_ij = g_ij * a_ij with respect to the distance, beta = alpha (2^delta - 1)."""
    return (
        (-beta * v * rij ** (v + 2) - beta * v * (r0**2) * (rij**v) + r0 ** (v + 2))
        * np.exp(-beta * (rij / r0) ** v)
        / np.sqrt((rij**2 + r0**2) ** 3)
    )


def calculate_Jn(quality, links, threshold):
    """Average communication quality over neighbour links; NaN when no link clears the threshold."""
    return _neighbour_mean(quality, links, threshold)


def calculate_rn(distances, links, threshold):
    """Average neighbour distance; NaN when no link clears the threshold."""
    return _neighbour_mean(distances, links, threshold)


def _neighbour_mean(values, links, threshold):
    total, count = 0, 0
    for i in range(len(values)):
        for j in range(len(values)):
            if j != i and links[i, j] > threshold:
                total += values[i, j]
                count += 1
    return total / count if count else float("nan")
