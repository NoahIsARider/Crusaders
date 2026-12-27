"""In-process fake SphinxGo server for offline tests.

The server binds ``127.0.0.1:0`` (ephemeral port) and implements only the
endpoints the plugin uses, with the field names and status values documented
by SphinxGo's ``docs/API.md``.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

APPROVED = "approved"
AUTO_APPROVED = "auto_approved"
REJECTED = "rejected"
PENDING = "pending"


class FakeSphinx:
    """Scripted Sphinx control plane.

    ``script`` is consumed one action per created request. Supported actions:
    ``approve``, ``amend``, ``reject``, ``auto_approve`` and ``hold``. When the
    script is empty, requests are approved.
    """

    def __init__(self, script: Optional[list[str]] = None) -> None:
        self.script = list(script or [])
        self.requests: dict[str, dict[str, Any]] = {}
        self.captured: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self.created_payloads: list[dict[str, Any]] = []
        self._counter = 0
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(self))
        self._server.daemon_threads = True
        self._thread = threading.Thread(
            target=lambda: self._server.serve_forever(poll_interval=0.01), daemon=True
        )

    # -- lifecycle -------------------------------------------------------------

    def start(self) -> "FakeSphinx":
        self._thread.start()
        return self

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2.0)

    def __enter__(self) -> "FakeSphinx":
        return self.start()

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    @property
    def base_url(self) -> str:
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}"

    # -- behaviour -------------------------------------------------------------

    def create_request(self, payload: dict[str, Any]) -> dict[str, Any]:
        self._counter += 1
        request_id = f"req-{self._counter}"
        ref = f"REF-{self._counter}"
        action = self.script.pop(0) if self.script else "approve"
        body: dict[str, Any] = {
            "id": request_id,
            "ref": ref,
            "status": PENDING,
            "action_payload": payload.get("action_payload", {}),
            "risk_level": payload.get("risk_level", "medium"),
            "title": payload.get("title", ""),
            "session_id": payload.get("session_id", ""),
        }
        if action == "approve":
            body["status"] = APPROVED
            body["reviewer_id"] = "reviewer-1"
        elif action == "auto_approve":
            body["status"] = AUTO_APPROVED
        elif action == "reject":
            body["status"] = REJECTED
            body["reviewer_id"] = "reviewer-2"
            body["note"] = "rejected"
        elif action == "amend":
            body["status"] = APPROVED
            body["reviewer_id"] = "reviewer-3"
            body["decision_payload"] = {
                "step_id": payload.get("action_payload", {}).get("step_id"),
                "amended": True,
            }
        elif action == "hold":
            body["status"] = PENDING
        else:
            raise ValueError(f"unknown script action: {action!r}")
        self.requests[request_id] = body
        self.requests[ref] = body
        self.created_payloads.append(payload)
        return body

    def record_capture(self, payload: dict[str, Any]) -> dict[str, Any]:
        agent_id = payload.get("agent_id", "")
        session_id = payload.get("session_id", "")
        events = list(payload.get("events", []))
        key = (agent_id, session_id)
        bucket = self.captured.setdefault(key, [])
        first = len(bucket) + 1 if events else 0
        bucket.extend(events)
        last = len(bucket)
        return {
            "received": len(events),
            "agent_id": agent_id,
            "session_id": session_id,
            "first": first,
            "last": last,
        }


def _make_handler(fake: FakeSphinx):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args: Any) -> None:  # keep test output clean
            pass

        def _send(self, status: int, body: dict[str, Any]) -> None:
            raw = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", 0))
            if not length:
                return {}
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def do_GET(self) -> None:  # noqa: N802 - http.server API
            parsed = urlparse(self.path)
            path = parsed.path
            if path == "/api/health":
                self._send(200, {"service": "sphinx", "status": "ok"})
                return
            if path.startswith("/api/requests/"):
                key = path.rsplit("/", 1)[-1]
                body = fake.requests.get(key)
                if body is None:
                    self._send(404, {"error": "not found"})
                    return
                self._send(200, body)
                return
            if path == "/api/capture/verify":
                query = parse_qs(parsed.query)
                key = (
                    query.get("agent_id", [""])[0],
                    query.get("session_id", [""])[0],
                )
                checked = len(fake.captured.get(key, []))
                self._send(
                    200,
                    {"valid": True, "checked": checked, "chains": 1 if checked else 0, "errors": []},
                )
                return
            if path == "/api/metrics":
                self._send(200, {"metrics": {}, "since_days": None})
                return
            if path == "/api/decisions":
                self._send(200, {"decisions": []})
                return
            self._send(404, {"error": "not found"})

        def do_POST(self) -> None:  # noqa: N802 - http.server API
            path = urlparse(self.path).path
            try:
                payload = self._body()
            except json.JSONDecodeError:
                self._send(400, {"error": "invalid json"})
                return
            if path == "/api/requests":
                self._send(201, fake.create_request(payload))
                return
            if path == "/api/capture":
                self._send(200, fake.record_capture(payload))
                return
            self._send(404, {"error": "not found"})

    return Handler
