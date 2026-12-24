import json

import numpy as np

from aeroflow.data import download
from aeroflow.graphs import network
from aeroflow.orchestration.status import Status


def test_status_resumes_and_records_failure(tmp_path):
    calls = []

    def boom():
        calls.append(1)
        raise ValueError("broken")

    s = Status(tmp_path, ["a", "b"])
    assert s.run("a", lambda: None) and not s.run("b", boom) and len(calls) == 1
    t = Status(tmp_path, ["a", "b"])
    assert t.done("a") and not t.done("b")
    d = json.loads((tmp_path / "STATUS.json").read_text())
    assert d["failed_stages"] == ["b"] and "broken" in d["stages"]["b"]["error"] and not d["complete"]


def test_partial_download_resumes(tmp_path):
    import http.server
    import threading
    blob, ranges = bytes(range(256)) * 40, []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            r = self.headers.get("Range")
            ranges.append(r)
            body = blob[int(r[6:-1]):] if r else blob
            self.send_response(206 if r else 200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    (tmp_path / "f.bin.part").write_bytes(blob[:1000])
    out = download.fetch(f"http://127.0.0.1:{srv.server_port}/f", tmp_path / "f.bin")
    srv.shutdown()
    assert out.read_bytes() == blob and ranges == ["bytes=1000-"]
    assert download.manifest(tmp_path)[0]["bytes"] == len(blob)


def test_disconnected_and_empty_networks():
    od = np.zeros((4, 4))
    od[0, 1] = od[1, 0] = 5
    r = network.analyse(list("ABCD"), od)
    assert r["strong_components"] == 3
    assert network.analyse(list("AB"), np.zeros((2, 2)))["efficiency"] == 0
    w = network.inbound_weights(np.array([[0, 4.], [2, 0]]))
    np.testing.assert_allclose(w, [[0, 1], [1, 0]])
