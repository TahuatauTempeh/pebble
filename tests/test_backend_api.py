# integration tests for Pebble's local HTTP/JSON API bridge (backend/server.py)

import json
import threading
import urllib.error
import urllib.request

from backend.server import create_server
from tests.synthetic_log_builder import SyntheticLogBuilder


def _request_json(port, method, path, token=None, body=None):
    url = f"http://127.0.0.1:{port}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Pebble-Token"] = token
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def test_backend_api_end_to_end(tmp_path):
    xes_path = tmp_path / "api_sample.xes"
    (
        SyntheticLogBuilder()
        .add_event("C1", "Register", "2026-01-01T08:00:00Z", resource="Alice")
        .add_event("C1", "Approve", "2026-01-01T10:00:00Z", resource="Bob")
        .add_event("C2", "Register", "2026-01-02T09:00:00Z", resource="Bob")
        .add_event("C2", "Reject", "2026-01-02T11:00:00Z", resource="Alice")
        .write_xes(str(xes_path))
    )

    server, _service, token = create_server(port=0, auth_token="test-secret-token")
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        status, health = _request_json(port, "GET", "/api/health")
        assert status == 200 and health["status"] == "ok"

        # verify unauthorized request without token is rejected
        try:
            _request_json(port, "GET", "/api/state", token="wrong-token")
            assert False, "Expected 401 Unauthorized"
        except urllib.error.HTTPError as err:
            assert err.code == 401

        status, loaded = _request_json(
            port,
            "POST",
            "/api/load",
            token=token,
            body={"file_path": str(xes_path)},
        )
        assert status == 200
        assert loaded["summary"]["total_cases"] == 2
        assert loaded["summary"]["total_events"] == 4

        status, res_data = _request_json(port, "GET", "/api/overview/resources", token=token)
        assert status == 200 and res_data["has_resource"] is True

        status, attr_vals = _request_json(
            port,
            "GET",
            "/api/overview/attribute-values?column=concept:name",
            token=token,
        )
        assert status == 200 and attr_vals["total_unique"] == 3

        status, map_resp = _request_json(
            port,
            "POST",
            "/api/map",
            token=token,
            body={"metric_mode": "frequency_abs", "activity_pct": 100, "path_pct": 100},
        )
        assert status == 200 and "<svg" in map_resp["svg"].lower()

        status, query_resp = _request_json(
            port,
            "POST",
            "/api/query",
            token=token,
            body={
                "rule_type": "contains",
                "params": {"activity_a": "Approve"},
                "add_to_stack": True,
            },
        )
        assert status == 200
        assert query_resp["state"]["total_cases"] == 1
        assert query_resp["state"]["filter_stack_count"] == 1

        status, detail = _request_json(port, "GET", "/api/cases/C1", token=token)
        assert status == 200 and len(detail["events"]) == 2

        status, disc = _request_json(
            port,
            "POST",
            "/api/discovery/run",
            token=token,
            body={"algorithm": "Inductive Miner", "param_value": 0.0, "renderer": "matplotlib"},
        )
        assert status == 200 and "<svg" in disc["svg"].lower()

        status, ev = _request_json(
            port,
            "POST",
            "/api/discovery/evaluate",
            token=token,
            body={"algorithm": "Inductive Miner", "fast_eval": False},
        )
        assert status == 200 and ev["model"]["soundness"]["status"] == "Sound"

        status, restored = _request_json(port, "POST", "/api/restore", token=token, body={})
        assert status == 200 and restored["state"]["total_cases"] == 2

        status, cancel_resp = _request_json(port, "POST", "/api/cancel", token=token, body={})
        assert status == 200 and cancel_resp["cancelled"] is True
    finally:
        server.shutdown()
        server.server_close()
