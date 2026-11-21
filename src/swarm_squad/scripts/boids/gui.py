"""
Matplotlib window for boids: a 3D view with live weight sliders and run controls.
"""

import dataclasses

import matplotlib

for backend in ("Qt5Agg", "TkAgg", "Agg"):
    try:
        matplotlib.use(backend)
        break
    except ImportError:
        continue
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.animation import FuncAnimation  # noqa: E402
from matplotlib.widgets import Button, Slider  # noqa: E402

from swarm_squad.scripts.boids.sim import ALTITUDE, BOX, Flock, world  # noqa: E402

COLORS = ("#98C379", "#E06C75", "#E5C07B")  # cohesion, separation, alignment


def show(cfg, publish):
    """Open the window; every frame steps the flock and hands it to `publish`."""
    fig = plt.figure(figsize=(12, 8))
    ax = fig.add_subplot(111, projection="3d")
    plt.subplots_adjust(left=0.1, bottom=0.3)

    def slider(y, label, hi, value, color=None, step=0.1):
        s = Slider(
            plt.axes([0.15, y, 0.75, 0.02]),
            label,
            0 if step < 1 else 1,
            hi,
            valinit=value,
            valstep=step,
        )
        if color:
            s.label.set_color(color)
        return s

    weights = [
        slider(0.20, "Cohesion", 5, cfg.cohesion, COLORS[0]),
        slider(0.15, "Separation", 5, cfg.separation, COLORS[1]),
        slider(0.10, "Alignment", 5, cfg.alignment, COLORS[2]),
    ]
    count = slider(0.05, "Boids", 500, cfg.boids, step=1)
    state = {"flock": Flock(cfg), "running": True}

    def respawn(_=None):
        state["flock"] = Flock(dataclasses.replace(cfg, boids=int(count.val)))

    def reset(_):
        for s, value in zip(weights, (cfg.cohesion, cfg.separation, cfg.alignment)):
            s.set_val(value)
        count.set_val(cfg.boids)
        respawn()
        state["running"] = True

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
    count.on_changed(respawn)

    def animate(_):
        if not state["running"]:
            return
        flock = state["flock"]
        current = tuple[float, ...](s.val for s in weights)
        dominant = flock.step(*current)
        publish(flock, dominant, current)
        x, y, z = world(flock.positions).T
        ax.clear()
        ax.scatter(x, y, z, c=[COLORS[d] for d in dominant])
        ax.set(
            xlim=(-BOX[0] / 2, BOX[0] / 2),
            ylim=(-BOX[1] / 2, BOX[1] / 2),
            zlim=ALTITUDE,
        )
        ax.set(xlabel="East (m)", ylabel="North (m)", zlabel="Altitude (m)")

    animation = FuncAnimation(fig, animate, interval=50, cache_frame_data=False)
    plt.show()
    return animation, controls
