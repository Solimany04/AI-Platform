"""
Command-line entry point for the PC worker.

  aiplatform-worker pair K7MQ-2XPA     link this PC to your account
  aiplatform-worker status             show which account this PC is linked to
  aiplatform-worker run                stay connected and wait for jobs
  aiplatform-worker ask "Hello"        try the built-in model on this PC
  aiplatform-worker summarize          open the local chat summary page

The first `run` or `ask` downloads the built-in model (about 2 GB).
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


# `run` exits with this when the PC must be paired (again), so scripts like
# start.bat can tell it apart from other errors and pair automatically.
EXIT_NEEDS_PAIRING = 3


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


def show_progress(done: int, total: int) -> None:
    if total:
        print(f"\rDownloading model: {done * 100 // total}% of {total // 1_000_000} MB", end="", flush=True)
        if done >= total:
            print()


def load_engine():
    """Download the model if needed, then load it. Returns None on failure."""
    from .model import DEFAULT_MODEL, DownloadError, Engine, ensure_model, model_path

    if not model_path().exists():
        print(f"First run: getting the built-in model {DEFAULT_MODEL.name}.")
    try:
        path = ensure_model(progress=show_progress)
    except DownloadError as err:
        print(err, file=sys.stderr)
        return None
    print("Loading model...")
    try:
        return Engine(path)
    except Exception as err:  # llama.cpp raises plain errors for bad files
        print(f"Could not load the model ({err}). Delete {path} and run again to re-download.", file=sys.stderr)
        return None


def cmd_ask(args) -> int:
    engine = load_engine()
    if engine is None:
        return 1
    print(engine.chat(args.prompt))
    return 0


def cmd_run(args) -> int:
    from .link import Unauthorized, run_forever
    from .model import describe

    data = config.load()
    if data is None:
        print("Not paired yet. Get a code on the website, then run: aiplatform-worker pair CODE")
        return EXIT_NEEDS_PAIRING
    engine = load_engine()
    if engine is None:
        return 1
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    try:
        asyncio.run(run_forever(data["server"], data["token"], models=[describe()], engine=engine))
    except Unauthorized:
        print("The server rejected this worker's token (revoked or unknown). Pair again with a new code.")
        return EXIT_NEEDS_PAIRING
    except KeyboardInterrupt:
        print("Stopped.")
    return 0


def cmd_check_search(args) -> int:
    """Download bge-m3 and check it loads and makes sense on this PC (V2-4)."""
    from .model import DownloadError, ensure_model
    from .search import EMBEDDING_MODEL, LlamaEmbedder, normalize

    print(f"Getting the search model {EMBEDDING_MODEL.name} (only the first time).")
    try:
        path = ensure_model(EMBEDDING_MODEL, progress=show_progress)
    except DownloadError as err:
        print(err, file=sys.stderr)
        return 1
    try:
        embedder = LlamaEmbedder(path)
    except Exception as err:  # llama.cpp raises plain errors for bad files
        print(f"Could not load the search model: {err}", file=sys.stderr)
        return 1
    texts = ["The exam moved to Sunday.", "الامتحان اتأجل ليوم الأحد", "I bought a new phone."]
    a, b, c = (normalize(v) for v in embedder.embed(texts))
    same = sum(x * y for x, y in zip(a, b))
    other = sum(x * y for x, y in zip(a, c))
    print(f"English vs Arabic, same meaning: {same:.2f}")
    print(f"Different meaning:               {other:.2f}")
    if same <= other:
        print("The model does not separate meaning as expected.", file=sys.stderr)
        return 1
    print("Search model works.")
    return 0


def cmd_summarize(args) -> int:
    """Open the chat summary page; it runs only on this PC (D-34)."""
    import webbrowser

    from .local_page import SummaryRun, serve
    from .model import ensure_model
    from .search import EMBEDDING_MODEL, LlamaEmbedder

    def load_models(report):
        engine = load_engine()
        if engine is None:
            raise RuntimeError("the chat model did not load; see the console")
        report("Getting the search model (only the first time).", None)
        return engine, LlamaEmbedder(ensure_model(EMBEDDING_MODEL, progress=show_progress))

    try:
        server = serve(SummaryRun(load_models), args.port)
    except OSError as err:
        print(f"Could not open port {args.port} ({err}). Try --port with another number, or 0 for any free one.", file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"Chat summary page: {url}  (only this PC can open it; Ctrl+C to stop)")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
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

    ask = sub.add_parser("ask", help="send one prompt to the built-in model and print the answer")
    ask.add_argument("prompt")
    ask.set_defaults(func=cmd_ask)

    check = sub.add_parser("check-search", help="download the chat search model and check it works on this PC")
    check.set_defaults(func=cmd_check_search)

    summ = sub.add_parser("summarize", help="open the chat summary page (runs only on this PC)")
    summ.add_argument("--port", type=int, default=None, help="port on 127.0.0.1 (default 8765, or a free one if Windows reserves it)")
    summ.add_argument("--no-browser", action="store_true", help="don't open the browser")
    summ.set_defaults(func=cmd_summarize)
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
