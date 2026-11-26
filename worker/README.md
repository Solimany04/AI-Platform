# Worker

Python command-line app that runs jobs on your own PC (D-12, D-13).

```bash
pip install -e .

# On the website: Dashboard > Add a worker, then:
aiplatform-worker pair K7MQ-2XPA            # add --server URL if not localhost:8000
aiplatform-worker status
```

Pairing saves the worker's token to `~/.aiplatform/worker.json`, readable
by your user only. The WebSocket link (M2b) and the built-in model (M2c)
come next.

Tests: `pip install -e ".[dev]" && pytest`
