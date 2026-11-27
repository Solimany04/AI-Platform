# Worker

Python command-line app that runs jobs on your own PC (D-12, D-13).
Needs Python 3.11 or newer.

## Install

Linux and macOS: `pip install -e .` (builds llama.cpp, a few minutes).

Windows: pip cannot build llama.cpp without a C++ compiler, so use the
ready-made CPU build of `llama-cpp-python`:

```bat
pip install -e . --prefer-binary --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
```

If that still tries to compile and fails, install "Visual Studio Build
Tools" with the "Desktop development with C++" workload, then run
`pip install -e .` again.

## Use

```bash
# On the website: Dashboard > Add a worker, then:
aiplatform-worker pair K7MQ-2XPA            # add --server URL if not localhost:8000
aiplatform-worker status
aiplatform-worker run                       # stay online and wait for jobs
aiplatform-worker ask "Say hi in Arabic"    # try the built-in model
```

Pairing saves the worker's token to `~/.aiplatform/worker.json`, readable
by your user only. `run` keeps a WebSocket open to the server, sends a
heartbeat every 30 seconds and reconnects if the network drops. If the
worker is revoked on the website, `run` stops.

Built-in model (D-13): the first `run` or `ask` downloads Qwen2.5 1.5B
Instruct (Q4_K_M GGUF, about 1 GB) to `~/.aiplatform/models/`, checks its
SHA-256, and runs it with llama.cpp. `run` reports the model to the
website. Installing the worker compiles llama.cpp, which takes a few
minutes the first time.

Tests: `pip install -e ".[dev]" && pytest`
