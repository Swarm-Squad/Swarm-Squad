"""
Matplotlib window for formation: the formation and its links, trajectories, and the
Jn and rn indicators over time, with run controls.
"""

import time

import matplotlib
import numpy as np

for backend in ("Qt5Agg", "TkAgg", "Agg"):
    try:
        matplotlib.use(backend)
        break
    except ImportError:
        continue
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.widgets import Button  # noqa: E402

from swarm_squad.scripts.formation.sim import Formation  # noqa: E402

NODE_COLORS = [
    "#6c9bcf",
    "#f79327",
    "#f266ab",
    "#ffd95a",
    "#7aa874",
    "#9384d1",
    "#f55050",
]
ARROW_METRES = 10.0


def show(cfg, publish):
    """Open the window and iterate until it is closed; each iteration goes to `publish`."""
    fig, axs = plt.subplots(2, 2, figsize=(10, 10))
    fig.subplots_adjust(
        left=0.08, right=0.86, bottom=0.06, top=0.95, hspace=0.3, wspace=0.35
    )
    n = len(cfg.positions)
    edge_colors = np.random.default_rng(0).random((n, n, 3))
    state = {}

    def reset(_=None):
        state.update(
            formation=Formation(cfg),
            paths=[],
            times=[],
            start=time.time(),
            running=True,
            announced=False,
        )

    def button(y, label, color, action):
        b = Button(plt.axes([0.9, y, 0.07, 0.05]), label, color=color)
        b.on_clicked(action)
        return b

    controls = [
        button(0.60, "Reset", "#e3f0d8", reset),
        button(0.50, "Pause", "#fdf2ca", lambda _: state.update(running=False)),
        button(0.40, "Continue", "#d8e3f0", lambda _: state.update(running=True)),
        button(0.30, "Stop", "#f9aeae", lambda _: plt.close(fig)),
    ]
    reset()
    while plt.fignum_exists(fig.number):
        formation = state["formation"]
        done = formation.converged or formation.iteration >= cfg.iterations
        if not state["running"] or done:
            plt.pause(0.1)
            continue
        formation.step()
        publish(formation)
        if not plt.fignum_exists(fig.number):
            break
        state["times"].append(time.time() - state["start"])
        state["paths"].append(formation.world()[:, :2])
        _draw(axs, formation, state, edge_colors)
        plt.pause(0.01)
    return controls


def _draw(axs, formation, state, edge_colors):
    cfg, xy = formation.cfg, formation.world()[:, :2]
    colors = [NODE_COLORS[i % len(NODE_COLORS)] for i in range(len(xy))]
    for ax in axs.flat:
        ax.clear()

    scene, paths, jn, rn = axs.flat
    scene.set_title("Formation Scene")
    scene.scatter(xy[:, 0], xy[:, 1], c=colors)
    for i in range(len(xy)):
        for j in range(i + 1, len(xy)):
            if formation.quality[i, j] > cfg.threshold:
                scene.plot(*xy[[i, j]].T, color=edge_colors[i, j], linestyle="--")

    paths.set_title("Swarm Trajectories")
    track = np.array(state["paths"])
    for i in range(len(xy)):
        paths.plot(track[:, i, 0], track[:, i, 1], color=colors[i])
        for k in range(0, len(track) - 1, len(xy)):
            step = track[k + 1, i] - track[k, i]
            if np.any(step):
                d = step / np.linalg.norm(step) * ARROW_METRES
                paths.quiver(
                    *track[k, i],
                    *d,
                    color=colors[i],
                    scale_units="xy",
                    angles="xy",
                    scale=1,
                )

    for ax in (scene, paths):
        ax.set(xlabel="East (m)", ylabel="North (m)", aspect="equal")
        ax.margins(0.1)
        ax.grid(True, linestyle="--", alpha=0.6)

    t = state["times"]
    for ax, values, title, label in (
        (jn, formation.Jn, "Average Communication Performance Indicator", "$J_n$"),
        (rn, formation.rn, "Average Distance Performance Indicator", "$r_n$"),
    ):
        ax.set_title(title)
        ax.plot(t, values)
        ax.set_xlabel("$t(s)$")
        ax.set_ylabel(label, rotation=0, labelpad=20)
        ax.text(t[-1], values[-1], f"{label}={values[-1]:.4f}", ha="right", va="top")
