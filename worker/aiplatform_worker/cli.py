"""
Command-line entry point for the PC worker.

M1 only ships this placeholder. M2 adds `pair` (type the one-time code
from the website), the WebSocket link and the built-in model download.
"""

import argparse

from . import __version__


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="aiplatform-worker",
        description="Run your AI Platform jobs on this computer.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.parse_args(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
