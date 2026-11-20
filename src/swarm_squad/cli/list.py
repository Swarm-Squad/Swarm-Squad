"""
List available simulation scripts in Swarm Squad.
"""

import sys
from pathlib import Path

from swarm_squad.utils.logger import get_logger

# Create module logger
logger = get_logger("cli.list")


def get_simulation_scripts():
    """
    Get a list of available simulation scripts from the scripts directory.

    Returns:
        list: Script modules (without .py) and scenario packages
    """
    scripts_dir = Path(__file__).resolve().parent.parent / "scripts"
    if not scripts_dir.is_dir():
        logger.error(f"Scripts directory not found: {scripts_dir}")
        return []

    return sorted(
        p.stem
        for p in scripts_dir.iterdir()
        if not p.name.startswith("__")
        and (p.suffix == ".py" or (p / "__init__.py").exists())
    )


def main():
    """
    List available simulation scripts.
    """
    scripts = get_simulation_scripts()

    if not scripts:
        logger.warning("No simulation scripts found.")
        # No need to print here, logger handles it if level is WARNING or lower
        return 1

    logger.info(f"Found {len(scripts)} simulation scripts.")
    # Print the list directly to stdout, regardless of log level
    print("Available simulations:")
    for script in scripts:
        print(f"  - {script}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
