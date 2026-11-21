import numpy as np

from swarm_squad import store
from swarm_squad.scripts import formation
from swarm_squad.scripts.formation.sim import (
    Formation,
    FormationConfig,
    calculate_aij,
    calculate_distance,
    calculate_gij,
    calculate_Jn,
    calculate_rho_ij,
    calculate_rn,
)


def original_iteration(
    swarm_position, matrices, alpha=1e-5, delta=2, v=3, r0=5, PT=0.94
):
    """One pass of the original formation.py control loop, kept as the reference."""
    communication_qualities_matrix, distances_matrix, neighbor_agent_matrix = matrices
    beta = alpha * (2**delta - 1)
    swarm_size = len(swarm_position)
    swarm_control_ui = np.zeros((swarm_size, 2))
    for i in range(swarm_size):
        for j in [x for x in range(swarm_size) if x != i]:
            rij = calculate_distance(swarm_position[i], swarm_position[j])
            aij = calculate_aij(alpha, delta, rij, r0, v)
            gij = calculate_gij(rij, r0)
            rho_ij = calculate_rho_ij(beta, v, rij, r0) if aij >= PT else 0
            eij = (swarm_position[i, :] - swarm_position[j, :]) / np.sqrt(rij)
            swarm_control_ui[i, 0] += rho_ij * eij[0]
            swarm_control_ui[i, 1] += rho_ij * eij[1]
            communication_qualities_matrix[i, j] = communication_qualities_matrix[
                j, i
            ] = gij * aij
            distances_matrix[i, j] = distances_matrix[j, i] = rij
            neighbor_agent_matrix[i, j] = neighbor_agent_matrix[j, i] = aij
        swarm_position[i, 0] += swarm_control_ui[i, 0]
        swarm_position[i, 1] += swarm_control_ui[i, 1]
        swarm_control_ui[i] = 0
    Jn = calculate_Jn(communication_qualities_matrix, neighbor_agent_matrix, PT)
    rn = calculate_rn(distances_matrix, neighbor_agent_matrix, PT)
    return round(Jn, 4), round(rn, 4)


def test_formation_matches_the_original_controller():
    f = Formation(FormationConfig())
    positions = np.array(FormationConfig().positions, dtype=float)
    matrices = [np.zeros((7, 7)) for _ in range(3)]
    for _ in range(10):
        assert f.step() == original_iteration(positions, matrices)
        np.testing.assert_array_equal(f.positions, positions)


def test_default_formation_converges_and_is_centred():
    f = Formation(FormationConfig())
    while not f.converged and f.iteration < 500:
        f.step()
    assert f.converged and f.iteration < 500
    world = f.world()
    assert np.allclose(world[:, 2], 50) and np.abs(world[:, :2]).max() < 300


def test_no_links_gives_nan_instead_of_a_crash():
    f = Formation(FormationConfig(threshold=1.0))
    jn, rn = f.step()
    assert np.isnan(jn) and np.isnan(rn)


def test_headless_run_publishes_jn_and_rn(store_db):
    store.write("message", {"agent": ["A"], "message": ["left over from sentinel"]})
    assert formation.main(["--headless", "--iterations", "25", "--rate", "0"]) == 0
    assert store.read("telemetry")["vehicle"].tolist() == list(range(1, 8))
    metric = store.read("metric")
    assert len(metric) == 25 and "Jn (communication performance)" in metric
    assert store.read("mission").iloc[0]["scenario"] == "formation"
    assert store.read("message").empty
