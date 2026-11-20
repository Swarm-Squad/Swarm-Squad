"""
Swarm Squad Application Entry Point.

Handles command-line interface routing and application startup.
"""

import sys

from swarm_squad.utils.logger import get_logger

# Initialize logger for the entry point
logger = get_logger("app_entry")


def main():
    """
    Main entry point function.
    Parses command-line arguments and executes the appropriate command.

    Command-line usage:
        swarm-squad                       # Run web UI with debug mode on
        swarm-squad webui [--debug]       # Run web UI
        swarm-squad list                  # List available simulations
        swarm-squad run <sim> [args...]   # Run a specific simulation

    Returns:
        int: Exit code (0 for success, non-zero for failure)
    """
    try:
        from swarm_squad.cli.command import execute_command, get_main_parser

        args = get_main_parser().parse_args()
        logger.debug(f"Parsed CLI arguments: {args}")
        return execute_command(args)
    except ImportError as e:
        logger.critical(f"Failed to import necessary modules: {e}", exc_info=True)
        print(
            f"Import Error: {e}. Please ensure dependencies are installed.",
            file=sys.stderr,
        )
        return 1
    except Exception as e:
        logger.critical(f"An unexpected error occurred: {e}", exc_info=True)
        print(f"Unexpected Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
