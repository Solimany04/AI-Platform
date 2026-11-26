"""
Command-line entry point for the PC worker.

  aiplatform-worker pair K7MQ-2XPA     link this PC to your account
  aiplatform-worker status             show which account this PC is linked to
  aiplatform-worker run                stay connected and wait for jobs

The built-in model (M2c) comes next.
"""

import argparse
import asyncio
import logging
import platform
import socket
import sys

from . import __version__, config
from .api import ApiError, post_json

DEFAULT_SERVER = "http://localhost:8000"


def detect_os() -> str:
    return {"Windows": "windows", "Darwin": "macos"}.get(platform.system(), "linux")


def cmd_pair(args) -> int:
    server = args.server.rstrip("/")
    try:
        result = post_json(
            f"{server}/api/workers/pair/",
            {"code": args.code, "name": args.name, "os": detect_os(), "app_version": __version__},
        )
    except ApiError as err:
        print(f"Pairing failed: {err}", file=sys.stderr)
        return 1

    config.save({"server": server, "worker_id": result["worker_id"], "token": result["token"], "name": args.name})
    print(f"Paired. This PC is now '{args.name}' on {server}.")
    print(f"Settings saved to {config.DEFAULT_PATH}")
    return 0


def cmd_status(args) -> int:
    data = config.load()
    if data is None:
        print("Not paired yet. Get a code on the website, then run: aiplatform-worker pair CODE")
        return 1
    print(f"Paired as '{data['name']}' with {data['server']} (worker {data['worker_id']}).")
    return 0


def cmd_run(args) -> int:
    from .link import Unauthorized, run_forever

    data = config.load()
    if data is None:
        print("Not paired yet. Get a code on the website, then run: aiplatform-worker pair CODE")
        return 1
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    try:
        asyncio.run(run_forever(data["server"], data["token"]))
    except Unauthorized:
        print("The server rejected this worker's token (revoked or unknown). Pair again with a new code.")
        return 1
    except KeyboardInterrupt:
        print("Stopped.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="aiplatform-worker", description="Run your AI Platform jobs on this computer.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    pair = sub.add_parser("pair", help="link this PC to your account with a code from the website")
    pair.add_argument("code", help="the one-time code shown on the website, for example K7MQ-2XPA")
    pair.add_argument("--server", default=DEFAULT_SERVER, help=f"API address (default {DEFAULT_SERVER})")
    pair.add_argument("--name", default=socket.gethostname(), help="name shown on the website (default: this PC's name)")
    pair.set_defaults(func=cmd_pair)

    status = sub.add_parser("status", help="show which account this PC is linked to")
    status.set_defaults(func=cmd_status)

    run = sub.add_parser("run", help="stay connected to the website and wait for jobs")
    run.set_defaults(func=cmd_run)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
