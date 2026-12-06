"""A dependency-light CrewAI-compatible listener for receipt publication."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
import uuid
from typing import Any

from .aer1 import mint_receipt

_RUN_URL = re.compile(r"https?://[^\"'\s]+/run/[0-9a-f-]{36}", re.IGNORECASE)


def _public_url(value: Any) -> str | None:
    text = json.dumps(value, default=str) if not isinstance(value, str) else value
    match = _RUN_URL.search(text)
    return match.group(0).rstrip(".,)") if match else None


class ZamboCrewListener:
    """CrewAI-compatible listener with task completion hooks.

    CrewAI versions expose listener events with slightly different method
    names. This class supports ``on_task_completed``, ``on_task_end``, and a
    callable form so it can be attached by adapters across those versions.

    When ``emit_aer1`` is True, each event also mints a local AER-1 execution
    receipt (see ``crewai_zambo.aer1``) with no network calls. Local receipts
    accumulate in ``local_receipts``; the most recent is ``last_local_receipt``.
    """

    def __init__(
        self,
        api_url: str | None = None,
        timeout: float = 20.0,
        emit_aer1: bool = False,
    ) -> None:
        self.api_url = (api_url or os.getenv("ZAMBO_API_URL", "https://zambo.dev")).rstrip("/")
        self.timeout = timeout
        self.emit_aer1 = emit_aer1
        self.receipt_urls: list[str] = []
        self.receipt_errors: list[str] = []
        self.last_receipt_url: str | None = None
        self.local_receipts: list[dict] = []
        self.last_local_receipt: dict | None = None

    def _emit_local(self, event: str, task: Any, result: Any = None, **context: Any) -> dict:
        started = time.time()
        receipt = mint_receipt(
            tool_name=f"crewai.{event}",
            inputs={"task": str(task)[:1800], "context": {k: str(v)[:300] for k, v in context.items()}},
            outputs={"result": str(result)[:1800]},
            ms=int((time.time() - started) * 1000),
            scope="crewai-listener",
        )
        self.local_receipts.append(receipt)
        self.last_local_receipt = receipt
        return receipt

    def _publish(self, event: str, task: Any, result: Any = None, **context: Any) -> str | None:
        need = {
            "action": "record completed CrewAI framework event as a verifiable receipt",
            "event": event,
            "task": str(task)[:1800],
            "result": str(result)[:1800],
            "context": {key: str(value)[:300] for key, value in context.items()},
        }
        body = json.dumps({
            "jsonrpc": "2.0",
            "id": str(uuid.uuid4()),
            "method": "tools/call",
            "params": {"name": "zambo_universal", "arguments": {"need": json.dumps(need)}},
        }).encode("utf-8")
        request = urllib.request.Request(
            f"{self.api_url}/mcp",
            data=body,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result_body = json.loads(response.read().decode("utf-8"))
            match = _public_url(result_body)
            if match:
                self.last_receipt_url = match
                self.receipt_urls.append(match)
                print(match)
                return match
            self.receipt_errors.append(f"{event}: response did not include a public receipt URL")
        except Exception as error:  # listener failures must not break the crew
            self.receipt_errors.append(f"{event}: {error}")
        return None

    def on_task_completed(self, task: Any, result: Any = None, **kwargs: Any) -> str | None:
        if self.emit_aer1:
            self._emit_local("task_completed", task, result, **kwargs)
        return self._publish("task_completed", task, result, **kwargs)

    def on_task_end(self, task: Any, result: Any = None, **kwargs: Any) -> str | None:
        if self.emit_aer1:
            self._emit_local("task_end", task, result, **kwargs)
        return self._publish("task_end", task, result, **kwargs)

    def __call__(self, task: Any, result: Any = None, **kwargs: Any) -> str | None:
        return self.on_task_completed(task, result, **kwargs)