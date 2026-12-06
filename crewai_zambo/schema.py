"""Build pydantic arg models from MCP JSON-Schema tool definitions."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import Field, create_model

_SKIP_ARGS = {"zambo_key"}  # injected by the client, never agent-supplied


def _annotation(spec: Any) -> Any:
    if not isinstance(spec, dict):
        return Any
    enum = spec.get("enum")
    if enum and all(isinstance(e, str) for e in enum):
        return Literal.__getitem__(tuple(enum))
    if enum and all(isinstance(e, (int, float)) and not isinstance(e, bool) for e in enum):
        return Literal.__getitem__(tuple(enum))
    schema_type = spec.get("type")
    if schema_type == "string":
        return str
    if schema_type == "integer":
        return int
    if schema_type == "number":
        return float
    if schema_type == "boolean":
        return bool
    if schema_type == "array":
        item_ann = _annotation(spec.get("items"))
        return List[item_ann] if item_ann is not Any else list
    if schema_type == "object":
        return Dict[str, Any]
    return Any


def args_model(tool_name: str, input_schema: Optional[Dict[str, Any]]):
    """Create a pydantic model for one tool's arguments.

    ``zambo_key`` is skipped (the client injects it). Optional fields
    default to ``None`` and are dropped before the call, so the server
    applies its own defaults.
    """
    schema = input_schema or {}
    properties = schema.get("properties", {}) or {}
    required = set(schema.get("required", []) or [])
    fields: Dict[str, Any] = {}
    for prop_name, spec in properties.items():
        if prop_name in _SKIP_ARGS or not prop_name.isidentifier():
            continue
        if not isinstance(spec, dict):
            spec = {}
        annotation = _annotation(spec)
        description = (spec.get("description") or "")[:300]
        if prop_name in required:
            fields[prop_name] = (annotation, Field(description=description))
        else:
            fields[prop_name] = (
                Optional[annotation],
                Field(default=None, description=description),
            )
    model_name = "".join(part.capitalize() for part in tool_name.split("_")) + "Args"
    return create_model(model_name, **fields)
