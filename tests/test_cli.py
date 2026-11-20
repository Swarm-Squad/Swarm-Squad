from swarm_squad.cli import run
from swarm_squad.cli.command import get_main_parser
from swarm_squad.cli.list import get_simulation_scripts
from swarm_squad.scripts.sentinel import dataset


def test_list_includes_scenario_packages():
    assert {"boids", "formation", "sentinel"} <= set(get_simulation_scripts())


def test_run_forwards_arguments_to_the_scenario(sentinel_dir):
    args = get_main_parser().parse_args(
        ["run", "sentinel", "generate", "--episodes", "2", "--name", "cli"]
    )
    assert run.main(args.script, args.args) == 0
    episodes, _ = dataset.load("cli")
    assert dataset.datasets() == ["cli"]
    assert episodes["episode"].tolist() == [0, 1]


def test_run_unknown_script_fails():
    assert run.main("nope") == 1
