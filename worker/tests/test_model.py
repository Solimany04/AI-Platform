import hashlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from aiplatform_worker import model

CONTENT = b"fake gguf bytes " * 1000


def serve(etag: str):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(CONTENT)))
            self.send_header("X-Linked-Etag", f'"{etag}"')
            self.end_headers()
            self.wfile.write(CONTENT)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}/model.gguf"


@pytest.fixture(autouse=True)
def models_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "MODELS_DIR", tmp_path)
    monkeypatch.setenv("NO_PROXY", "*")
    return tmp_path


def spec_for(url):
    return model.ModelSpec(name="test", filename="test.gguf", url=url)


def test_downloads_once_and_checks_sha256(models_dir):
    server, url = serve(hashlib.sha256(CONTENT).hexdigest())
    seen = []
    with server:
        path = model.ensure_model(spec_for(url), progress=lambda done, total: seen.append((done, total)))
        assert path.read_bytes() == CONTENT
        assert seen[-1] == (len(CONTENT), len(CONTENT))

        # Second call finds the file and does not download again.
        seen.clear()
        assert model.ensure_model(spec_for(url), progress=lambda *a: seen.append(a)) == path
        assert seen == []


def test_checksum_mismatch_keeps_nothing(models_dir):
    server, url = serve("0" * 64)
    with server:
        with pytest.raises(model.DownloadError, match="checksum"):
            model.ensure_model(spec_for(url))
    assert list(models_dir.iterdir()) == []


def test_unreachable_server(models_dir):
    with pytest.raises(model.DownloadError):
        model.ensure_model(spec_for("http://127.0.0.1:9/model.gguf"))
    assert list(models_dir.iterdir()) == []


def test_describe_reports_availability(models_dir):
    spec = spec_for("http://unused")
    assert model.describe(spec) == {"name": "test", "runtime": "llama.cpp", "is_available": False}
    (models_dir / "test.gguf").write_bytes(b"x")
    assert model.describe(spec)["is_available"] is True


def test_new_model_download_removes_the_old_one(models_dir):
    old = models_dir / model.OLD_MODEL_FILES[0]
    old.write_bytes(b"old model")
    server, url = serve(hashlib.sha256(CONTENT).hexdigest())
    with server:
        model.ensure_model(spec_for(url))
    assert not old.exists()
    assert (models_dir / "test.gguf").exists()
