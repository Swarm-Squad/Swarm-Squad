"""
Run a specific simulation script from Swarm Squad.
"""

import importlib
import sys

from swarm_squad.cli.list import get_simulation_scripts
from swarm_squad.utils.logger import get_logger

# Create module logger
logger = get_logger("cli.run")


def main(script_name=None, script_args=()):
    """
    Run a simulation script.

    Plain scripts (boids, formation) run when imported. Scenario packages
    (sentinel) expose `main(argv)` and receive the arguments after the name.

    Returns:
        int: Exit code (0 for success, 1 for failure)
    """
    available = get_simulation_scripts()
    if script_name not in available:
        if script_name:
            print(f"Error: Simulation '{script_name}' not found.", file=sys.stderr)
        print("Available simulations:", file=sys.stderr)
        for script in available:
            print(f"  - {script}", file=sys.stderr)
        return 1

    sys.argv = [f"swarm-squad run {script_name}", *script_args]
    try:
        logger.info(f"Running simulation: {script_name}")
        module = importlib.import_module(f"swarm_squad.scripts.{script_name}")
        if hasattr(module, "main"):
            return module.main(list(script_args)) or 0
        return 0
    except Exception as e:
        logger.error(f"Error running simulation '{script_name}': {e}", exc_info=True)
        print(f"Error running simulation '{script_name}': {e}", file=sys.stderr)
        return 1
