"""Minimal SphinxGo REST client built on :mod:`urllib`.

Only the standard library is used. Every method returns the decoded JSON body
exactly as the server produced it; no field is renamed or dropped. Network
calls happen only when a method is invoked, never at import time.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional
from urllib import error, parse, request

DEFAULT_BASE_URL = "http://127.0.0.1:8001"

#: Request states that end the wait loop.
TERMINAL_STATUSES: frozenset[str] = frozenset(
    {"approved", "rejected", "auto_approved", "auto_rejected", "cancelled"}
)


class SphinxError(Exception):
    """A non-2xx response or a malformed body from Sphinx."""

    def __init__(self, status: Optional[int], body: str, path: str) -> None:
        self.status = status
        self.body = body
        self.path = path
        detail = f"HTTP {status}" if status is not None else "invalid response"
        super().__init__(f"{detail} on {path}: {body[:200]}")


class SphinxUnavailable(SphinxError):
    """Sphinx could not be reached (connection refused or timed out)."""


@dataclass(frozen=True)
class DecisionResult:
    """Wrapper returned by :meth:`SphinxClient.wait_for_decision`.

    ``request`` is the untouched server body. ``timed_out`` is the only field
    added on the client side.
    """

    request: Mapping[str, Any] = field(default_factory=dict)
    timed_out: bool = False


class SphinxClient:
    """Thin HTTP client for the SphinxGo control plane.

    Parameters
    ----------
    base_url:
        Server root. Defaults to ``SPHINX_BASE_URL`` and then to
        ``http://127.0.0.1:8001``.
    timeout:
        Per-request socket timeout in seconds.
    headers:
        Extra headers merged into every request.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: float = 30.0,
        headers: Optional[Mapping[str, str]] = None,
    ) -> None:
        resolved = base_url or os.environ.get("SPHINX_BASE_URL") or DEFAULT_BASE_URL
        self.base_url = resolved.rstrip("/")
        self.timeout = float(timeout)
        self.headers = dict(headers or {})

    # -- endpoints -------------------------------------------------------------

    def health(self) -> dict[str, Any]:
        return self._get("/api/health")

    def create_request(self, **fields: Any) -> dict[str, Any]:
        return self._request("POST", "/api/requests", payload=fields)

    def get_request(self, id_or_ref: str) -> dict[str, Any]:
        quoted = parse.quote(str(id_or_ref), safe="")
        return self._get(f"/api/requests/{quoted}")

    def wait_for_decision(
        self,
        id_or_ref: str,
        timeout_s: float = 300.0,
        poll_interval_s: float = 1.0,
    ) -> DecisionResult:
        """Poll until the request reaches a terminal state or ``timeout_s``."""
        deadline = time.monotonic() + timeout_s
        body: Mapping[str, Any] = {}
        while True:
            body = self.get_request(id_or_ref)
            if body.get("status") in TERMINAL_STATUSES:
                return DecisionResult(request=body, timed_out=False)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return DecisionResult(request=body, timed_out=True)
            time.sleep(min(max(poll_interval_s, 0.0), remaining))

    def capture(
        self,
        agent_id: str,
        session_id: str,
        events: list[Mapping[str, Any]],
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/capture",
            payload={
                "agent_id": agent_id,
                "session_id": session_id,
                "events": list(events),
            },
        )

    def verify_chain(self, agent_id: str, session_id: str) -> dict[str, Any]:
        return self._get(
            "/api/capture/verify",
            {"agent_id": agent_id, "session_id": session_id},
        )

    def metrics(self, since_days: Optional[int] = None) -> dict[str, Any]:
        return self._get("/api/metrics", {"since_days": since_days})

    def list_decisions(
        self,
        source: Optional[str] = None,
        agreement: Optional[str] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> dict[str, Any]:
        return self._get(
            "/api/decisions",
            {"source": source, "agreement": agreement, "limit": limit, "offset": offset},
        )

    # -- transport -------------------------------------------------------------

    def _get(self, path: str, query: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
        return self._request("GET", path, query=query)

    def _request(
        self,
        method: str,
        path: str,
        payload: Optional[Mapping[str, Any]] = None,
        query: Optional[Mapping[str, Any]] = None,
    ) -> dict[str, Any]:
        url = self.base_url + path
        if query:
            filtered = {key: value for key, value in query.items() if value is not None}
            if filtered:
                url = f"{url}?{parse.urlencode(filtered)}"

        headers = {"Accept": "application/json", **self.headers}
        data: Optional[bytes] = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        http_request = request.Request(url, data=data, headers=headers, method=method)
        try:
            with request.urlopen(http_request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            raise SphinxError(exc.code, body, path) from exc
        except (error.URLError, TimeoutError, OSError) as exc:
            raise SphinxUnavailable(None, str(exc), path) from exc

        if not raw:
            return {}
        try:
            decoded = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise SphinxError(200, raw, path) from exc
        if not isinstance(decoded, dict):
            raise SphinxError(200, raw, path)
        return decoded
