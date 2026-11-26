# Worker

Python command-line app that runs jobs on your own PC (D-12, D-13).

```bash
pip install -e .

# On the website: Dashboard > Add a worker, then:
aiplatform-worker pair K7MQ-2XPA            # add --server URL if not localhost:8000
aiplatform-worker status
aiplatform-worker run                       # stay online and wait for jobs
```

Pairing saves the worker's token to `~/.aiplatform/worker.json`, readable
by your user only. `run` keeps a WebSocket open to the server, sends a
heartbeat every 30 seconds and reconnects if the network drops. If the
worker is revoked on the website, `run` stops. The built-in model (M2c)
comes next.

Tests: `pip install -e ".[dev]" && pytest`
