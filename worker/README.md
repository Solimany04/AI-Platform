# Worker

Python command-line app that runs jobs on your own PC (D-12, D-13).

```bash
pip install -e .

# On the website: Dashboard > Add a worker, then:
aiplatform-worker pair K7MQ-2XPA            # add --server URL if not localhost:8000
                                            # (the live site: --server https://<your-service>.onrender.com,
                                            #  shown on the dashboard; not the vercel.app address)
aiplatform-worker status
aiplatform-worker run                       # stay online and wait for jobs
aiplatform-worker ask "Say hi in Arabic"    # try the built-in model
```

Pairing saves the worker's token to `~/.aiplatform/worker.json`, readable
by your user only. `run` keeps a WebSocket open to the server, sends a
heartbeat every 30 seconds and reconnects if the network drops. If the
worker is revoked on the website, `run` stops.

Jobs (M3b): while `run` is on, the worker takes your queued jobs one at a
time. It runs your uploaded script's `run(text, llm)` with the built-in
model, sends progress lines to the website, and sends back the result.
Cancel on the website stops the script at its next model call. If the PC
disconnects mid-job, the job fails and you can submit it again. See
`examples/quiz_script.py` for a script.

Built-in model (D-13): the first `run` or `ask` downloads Qwen2.5 1.5B
Instruct (Q4_K_M GGUF, about 1 GB) to `~/.aiplatform/models/`, checks its
SHA-256, and runs it with llama.cpp. `run` reports the model to the
website. Installing the worker compiles llama.cpp, which takes a few
minutes the first time.

## Windows

Use Python 3.12 and a virtual environment (cmd):

```
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -e .
```

Installing llama.cpp on Windows needs a C++ compiler unless you use a
prebuilt wheel. Newer prebuilt CPU wheels can crash on CPUs without
AVX-512 ("Windows Error 0xc000001d", illegal instruction) when the model
loads. Version 0.3.2 works without a compiler:

```
pip install "llama-cpp-python==0.3.2" --force-reinstall --no-deps --only-binary llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
```

To build the latest version for your own CPU instead, install Visual
Studio Build Tools with "Desktop development with C++", then:

```
set CMAKE_ARGS=-DGGML_NATIVE=ON
pip install "llama-cpp-python>=0.3,<0.4" --force-reinstall --no-deps --no-cache-dir --no-binary llama-cpp-python
```

Tests: `pip install -e ".[dev]" && pytest`
