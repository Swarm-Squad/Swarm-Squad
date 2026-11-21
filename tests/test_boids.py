import numpy as np

from swarm_squad import store
from swarm_squad.scripts import boids
from swarm_squad.scripts.boids.sim import (
    MAX_SPEED,
    MIN_SPEED,
    BoidsConfig,
    Flock,
    metrics,
)


def original_step(positions, velocities, weights):
    """The per-boid update of the original boids.py, kept as the reference."""
    cohesion_w, separation_w, alignment_w = weights
    n, colors = len(positions), []
    for i in range(n):
        pos, vel = positions[i], velocities[i]
        others = [j for j in range(n) if j != i]
        near = [j for j in others if np.linalg.norm(positions[j] - pos) < 20]
        v1 = (
            (np.mean([positions[j] for j in near], axis=0) - pos) * 0.05
            if near
            else np.zeros(3)
        ) * cohesion_w
        separation = np.zeros(3)
        for j in others:
            diff = pos - positions[j]
            dist = np.linalg.norm(diff)
            if dist < 10:
                separation += diff / (dist * dist)
        v2 = separation * 0.05 * separation_w
        near = [j for j in others if np.linalg.norm(positions[j] - pos) < 15]
        v3 = (
            (np.mean([velocities[j] for j in near], axis=0) - vel) * 0.25
            if near
            else np.zeros(3)
        ) * alignment_w
        force = np.zeros(3)
        for k, (lo, hi) in enumerate([(0, 100), (0, 100), (0, 45)]):
            force[k] = 2.0 if pos[k] < lo else -2.0 if pos[k] > hi else 0.0
        mags = [np.linalg.norm(v1), np.linalg.norm(v2), np.linalg.norm(v3)]
        colors.append(int(np.argmax(mags)))
        vel += v1 + v2 + v3 + force * 0.5
        speed = np.linalg.norm(vel)
        if speed > 15.0:
            vel[:] = vel / speed * 15.0
        elif speed < 5.0:
            vel[:] = vel / speed * 5.0
        pos += vel * 0.5
    return colors


def test_flock_follows_the_original_rules():
    flock = Flock(BoidsConfig(boids=30, seed=4))
    flock.positions[:] = np.random.default_rng(0).random((30, 3)) * [
        40,
        40,
        20,
    ]  # crowded, so all rules act
    positions, velocities = flock.positions.copy(), flock.velocities.copy()
    weights = (0.2, 0.1, 0.3)
    for _ in range(5):
        expected = original_step(positions, velocities, weights)
        assert flock.step(*weights).tolist() == expected
        np.testing.assert_allclose(flock.positions, positions, rtol=1e-9, atol=1e-9)
        np.testing.assert_allclose(flock.velocities, velocities, rtol=1e-9, atol=1e-9)


def test_same_seed_same_flock_and_bounded_speed():
    a, b = Flock(BoidsConfig(seed=7)), Flock(BoidsConfig(seed=7))
    for _ in range(3):
        a.step(0.2, 0.1, 0.3), b.step(0.2, 0.1, 0.3)
    np.testing.assert_array_equal(a.positions, b.positions)
    speed = np.linalg.norm(a.velocities, axis=1)
    assert ((speed > MIN_SPEED - 1e-9) & (speed < MAX_SPEED + 1e-9)).all()
    assert set(metrics(a)) == {
        "Mean speed (m/s)",
        "Flock spread (m)",
        "Nearest neighbour (m)",
    }


def test_headless_run_publishes_and_owns_the_store(store_db):
    store.write("event", {"t": [1.0], "text": ["left over from another scenario"]})
    assert (
        boids.main(["--headless", "--duration", "0.3", "--boids", "12", "--seed", "1"])
        == 0
    )
    telemetry = store.read("telemetry")
    assert telemetry["vehicle"].tolist() == list(range(1, 13))
    assert set(telemetry["behaviour"]) <= {"cohesion", "separation", "alignment"}
    assert store.read("mission").iloc[0]["scenario"] == "boids"
    assert len(store.read("metric")) >= 1
    assert store.read("event").empty
