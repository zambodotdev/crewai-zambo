"""Direct JSON-RPC client for the Zambo MCP endpoint.

Zambo (https://zambo.dev) is the verifiable work layer for AI: 153 tools
behind one MCP endpoint, https://zambo.dev/mcp, and a verifiable receipt
for every job. This client speaks plain JSON-RPC over HTTP (the transport
the endpoint supports for keyless and keyed callers alike) instead of
depending on a full MCP SDK session. It backs the CrewAI work tools in
:mod:`crewai_zambo.tools`; the receipt listener in
:mod:`crewai_zambo.listener` does not use it.

Access model: claim the free 72-hour trial at
https://zambo.dev/pricing/#free-trial (email-verified key, no card). The
trial timer starts after your first successful work tool. After the
trial: Day Pass $0.99 for 24 hours or Zambo Pass $29 for 30 days, one
payment, no auto-renewal. Pass the key as ``zambo_key=`` or via the
``ZAMBO_KEY`` environment variable; it is injected into every tool call
as the ``zambo_key`` argument and never printed.

Trial flow: when a call is refused because the caller has no active
trial or pass, :meth:`ZamboClient.call_tool_text` returns the refusal
together with the trial claim path instead of raising, so an agent can
surface the claim link to its user and continue after the claim.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

ZAMBO_MCP_URL = "https://zambo.dev/mcp"
TRIAL_CLAIM_URL = "https://zambo.dev/pricing/#free-trial"
VERIFY_URL = "https://zambo.dev/verify/"

_RUN_URL_RE = re.compile(r"https://zambo\.dev/run/[0-9a-fA-F-]{36}")
_RECEIPT_KEYS = ("receipt_url", "receiptUrl", "run_url")


class ZamboError(RuntimeError):
    """Raised for transport or JSON-RPC level failures."""


class ZamboResult:
    """One Zambo tool call, normalised."""

    def __init__(self, text: str, receipt_url: Optional[str], is_error: bool,
                 trial_required: bool, raw: Dict[str, Any]):
        self.text = text
        self.receipt_url = receipt_url
        self.is_error = is_error
        self.trial_required = trial_required
        self.raw = raw

    def __repr__(self) -> str:  # never includes the key
        return (f"ZamboResult(is_error={self.is_error}, "
                f"trial_required={self.trial_required}, "
                f"receipt_url={self.receipt_url!r})")


def _post_json(url: str, payload: Dict[str, Any], timeout: float) -> Dict[str, Any]:
    """POST JSON with an ``Accept: application/json`` header.

    Prefers ``requests``; falls back to ``urllib`` so the client also
    works in dependency-light environments.
    """
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    try:
        import requests

        resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except ImportError:
        import urllib.request

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))


def _find_receipt_url(node: Any) -> Optional[str]:
    if isinstance(node, dict):
        for key in _RECEIPT_KEYS:
            value = node.get(key)
            if isinstance(value, str) and _RUN_URL_RE.fullmatch(value):
                return value
        for value in node.values():
            found = _find_receipt_url(value)
            if found:
                return found
    elif isinstance(node, list):
        for item in node:
            found = _find_receipt_url(item)
            if found:
                return found
    return None


class ZamboClient:
    """A small stateful client for one Zambo endpoint + optional key."""

    def __init__(self, zambo_key: Optional[str] = None,
                 url: str = ZAMBO_MCP_URL, timeout: float = 90.0):
        self.url = url
        self.zambo_key = (
            zambo_key if zambo_key is not None else os.environ.get("ZAMBO_KEY")
        )
        self.timeout = timeout
        self._id = 0
        self._tools: Optional[List[Dict[str, Any]]] = None

    # -- JSON-RPC plumbing -------------------------------------------------
    def _rpc(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        self._id += 1
        body: Dict[str, Any] = {"jsonrpc": "2.0", "id": self._id, "method": method}
        if params is not None:
            body["params"] = params
        try:
            data = _post_json(self.url, body, self.timeout)
        except Exception as exc:  # transport failure
            raise ZamboError(f"Zambo endpoint unreachable: {exc}") from exc
        if "error" in data:
            err = data["error"] or {}
            raise ZamboError(f"Zambo JSON-RPC error: {err.get('message', err)}")
        return data.get("result") or {}

    def initialize(self) -> Dict[str, Any]:
        return self._rpc("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "crewai-zambo", "version": "0.1.7"},
        })

    def list_tools(self) -> List[Dict[str, Any]]:
        """Return the endpoint's tool definitions (name/description/schema)."""
        if self._tools is None:
            self.initialize()
            self._tools = self._rpc("tools/list", {}).get("tools", [])
        return self._tools

    # -- Tool calls ---------------------------------------------------------
    def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> ZamboResult:
        args = dict(arguments or {})
        args.pop("zambo_key", None)
        if self.zambo_key:
            args["zambo_key"] = self.zambo_key
        result = self._rpc("tools/call", {"name": name, "arguments": args})

        texts: List[str] = []
        for item in result.get("content", []) or []:
            if isinstance(item, dict) and item.get("type") == "text":
                texts.append(item.get("text", ""))
        text = "\n".join(t for t in texts if t)

        receipt_url = _find_receipt_url(result.get("structuredContent"))
        if receipt_url is None:
            match = _RUN_URL_RE.search(text)
            receipt_url = match.group(0) if match else None

        is_error = bool(result.get("isError"))
        lowered = text.lower()
        trial_required = is_error and (
            "trial" in lowered or "did not run" in lowered or "day pass" in lowered
        )
        return ZamboResult(text=text, receipt_url=receipt_url,
                           is_error=is_error, trial_required=trial_required,
                           raw=result)

    def call_tool_text(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> str:
        """Call a tool and return agent-ready text.

        Success: the tool's own text, with the receipt URL appended when
        the tool did not already include it. Trial/payment refusal: the
        refusal text plus the free-trial claim path, never an exception.
        """
        result = self.call_tool(name, arguments)
        if result.trial_required:
            lines = [result.text.strip()] if result.text.strip() else []
            lines.append(
                "This job needs a Zambo trial or pass. Claim the free 72-hour "
                f"trial (no card, email-verified key): {TRIAL_CLAIM_URL} — the "
                "timer starts after your first successful work tool. After the "
                "trial: Day Pass $0.99 for 24 hours or Zambo Pass $29 for 30 "
                "days, one payment, no auto-renewal. Then retry the same call "
                "with your key."
            )
            return "\n\n".join(lines)
        if result.is_error:
            return result.text or "The Zambo tool returned an error with no message."
        text = result.text
        if result.receipt_url and result.receipt_url not in text:
            text += (f"\n\nReceipt: {result.receipt_url}\n"
                     f"Anyone can check this receipt at {VERIFY_URL}")
        return text


def server_config(url: str = ZAMBO_MCP_URL) -> Dict[str, Dict[str, str]]:
    """Return a raw MCP connection dict for Zambo (for MCP-SDK users).

    For anyone managing their own MCP-SDK client.
    """
    return {"zambo": {"url": url, "transport": "streamable_http"}}
