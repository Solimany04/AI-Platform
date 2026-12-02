import base64
import json
import socket
import threading
import time
import urllib.error
import urllib.request

import pytest

from aiplatform_worker.local_page import DEFAULT_PORT, SummaryRun, serve
from test_summary import CHAT, FakeEmbedder, FakeEngine


@pytest.fixture
def page():
    loads = []

    def load_models(report):
        loads.append(1)
        return FakeEngine(), FakeEmbedder()

    server = serve(SummaryRun(load_models), port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    yield f"http://127.0.0.1:{port}", loads
    server.shutdown()


def call(url, path, body=None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url + path, data=data, headers=headers or {})
    if body is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=5) as res:
            return res.status, res.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()


def wait_until_finished(url):
    for _ in range(100):
        state = json.loads(call(url, "/status")[1])
        if state["status"] != "running":
            return state
        time.sleep(0.05)
    raise AssertionError("still running")


def summarize_body(**extra):
    return {"export_name": "chat.txt", "export_data": base64.b64encode(CHAT.encode()).decode(), "script": None, "goal": "When is the exam?", **extra}


def test_page_loads(page):
    url, _ = page
    status, body = call(url, "/")
    assert status == 200
    assert b"never sent to the website" in body


def test_summarize_with_the_example_script(page):
    url, loads = page
    status, _ = call(url, "/summarize", summarize_body())
    assert status == 202
    state = wait_until_finished(url)
    assert state["status"] == "done"
    assert state["summary"] == "## Summary\n- Exam moved to Sunday\n- exam room 4 at 9"
    call(url, "/summarize", summarize_body())
    wait_until_finished(url)
    assert loads == [1]  # models load once, not per summary


def test_a_broken_script_shows_its_error(page):
    url, _ = page
    call(url, "/summarize", summarize_body(script="def run(chat, llm):\n    return 1 / 0\n"))
    state = wait_until_finished(url)
    assert state["status"] == "failed"
    assert "ZeroDivisionError" in state["error"]


def test_bad_export_shows_its_error(page):
    url, _ = page
    call(url, "/summarize", summarize_body(export_name="chat.pdf"))
    assert "WhatsApp .txt" in wait_until_finished(url)["error"]


def test_other_hosts_and_origins_are_refused(page):
    url, _ = page
    assert call(url, "/status", headers={"Host": "evil.example"})[0] == 403
    assert call(url, "/summarize", summarize_body(), headers={"Origin": "https://evil.example"})[0] == 403
    form = urllib.request.Request(url + "/summarize", data=b"goal=x", headers={"Content-Type": "application/x-www-form-urlencoded"})
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(form, timeout=5)
    assert err.value.code == 403


def test_listens_on_this_pc_only(page):
    url, _ = page
    assert url.startswith("http://127.0.0.1:")


def test_a_taken_default_port_falls_back_to_a_free_one():
    blocker = socket.socket()
    try:
        blocker.bind(("127.0.0.1", DEFAULT_PORT))
    except OSError:
        pass  # something else already holds it, which is the same test
    try:
        server = serve(SummaryRun(lambda report: None))
        assert server.server_address[1] != DEFAULT_PORT
        server.server_close()
        with pytest.raises(OSError):
            serve(SummaryRun(lambda report: None), port=DEFAULT_PORT)  # a port the user chose is not swapped
    finally:
        blocker.close()
