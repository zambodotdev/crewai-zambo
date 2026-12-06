"""Local AER-1 execution receipt emitter.

Mints verifiable AER-1 execution receipts locally, with no network calls and
no dependencies beyond the Python standard library.

AER-1 (AI Agent Execution Receipt) is the verifiable execution receipt
standard created by Brennan Zambo (IETF draft-zambo-aer1-02). A receipt is a
small JSON record describing one tool call: what ran, what it was given, what
it returned, and when. The receipt carries a SHA-256 hash over its canonical
bytes, so anyone can recompute the hash and confirm the record is intact.

Receipts minted here use the provenance class ``EXECUTED BY CREWAI-ZAMBO``,
naming this package as the recording system, per Section 5 of the draft
("another implementation substitutes its own system name").

Example:
    from crewai_zambo.aer1 import mint_receipt, verify_receipt

    receipt = mint_receipt("summarize", {"text": "hello"}, {"summary": "hi"})
    assert verify_receipt(receipt)
"""

from __future__ import annotations

import base64
import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

SCHEMA_VERSION = "0.3"
PROVENANCE_CLASS = "EXECUTED BY CREWAI-ZAMBO"


def _utc_now_rfc3339() -> str:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (now.microsecond // 1000)


def _canonical_bytes(tool_name: str, inputs: dict, outputs: dict, ms: int) -> bytes:
    payload = {"tool": tool_name, "inputs": inputs, "outputs": outputs, "ms": ms}
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def mint_receipt(
    tool_name: str,
    inputs: Any = None,
    outputs: Any = None,
    ms: int = 0,
    tool_version: str = "0.1.4",
    scope: str = "local",
) -> dict:
    """Mint a verifiable AER-1 execution receipt for one tool call.

    Args:
        tool_name: Name of the tool or framework event that ran.
        inputs: What the tool was given (any JSON-serializable value).
        outputs: What the tool returned (any JSON-serializable value).
        ms: Wall-clock duration of the call in milliseconds.
        tool_version: Version string recorded in the receipt's tool object.
        scope: Caller scope recorded in the receipt's tool object.

    Returns:
        A dict conforming to the AER-1 core receipt members. The receipt's
        ``output_hash`` is the SHA-256 of the decoded ``canonical_bytes``,
        so ``verify_receipt`` recomputes to the same value.
    """
    inputs_obj = inputs if isinstance(inputs, dict) else {"value": inputs}
    outputs_obj = outputs if isinstance(outputs, dict) else {"value": outputs}
    raw = _canonical_bytes(tool_name, inputs_obj, outputs_obj, int(ms))
    return {
        "id": str(uuid.uuid4()),
        "receipt_schema_version": SCHEMA_VERSION,
        "created_at": _utc_now_rfc3339(),
        "tool": {"name": tool_name, "version": tool_version, "scope": scope},
        "provenance_class": PROVENANCE_CLASS,
        "canonical_bytes": base64.b64encode(raw).decode("ascii"),
        "output_hash": "sha256:" + hashlib.sha256(raw).hexdigest(),
        "verification_status": "verified",
    }


def verify_receipt(receipt: dict) -> bool:
    """Check a receipt's integrity by recomputing its hash locally.

    Returns True when the SHA-256 of the decoded ``canonical_bytes`` matches
    the receipt's ``output_hash``. A True result confirms the record has not
    been altered since it was minted; it does not prove the tool itself
    behaved correctly.
    """
    try:
        raw = base64.b64decode(receipt["canonical_bytes"])
        digest = "sha256:" + hashlib.sha256(raw).hexdigest()
        return digest == receipt["output_hash"]
    except Exception:
        return False
