"""Zambo's MCP work tools as CrewAI tools.

Give a crew real tools (prices, web research, memory, handovers between
AIs, site audits, lead tools, crypto) whose every result carries a
verifiable receipt URL. Two shapes:

- :func:`get_zambo_tools` — one CrewAI tool per tool on the Zambo
  endpoint, built from the live schemas.
- :class:`ZamboRunTool` — a single generic tool that runs any Zambo
  tool by name.

Access: claim the free 72-hour trial at
https://zambo.dev/pricing/#free-trial (email-verified key, no card; the
timer starts after your first successful work tool). After the trial:
Day Pass $0.99 for 24 hours or Zambo Pass $29 for 30 days, one payment,
no auto-renewal. Pass the key as ``zambo_key=`` or set ``ZAMBO_KEY``.
Without a key, work tools return the trial claim path in their result
instead of failing.

This module is imported on demand so the receipt listener in
:mod:`crewai_zambo.listener` keeps working without CrewAI installed.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

try:
    from crewai.tools import BaseTool
except ImportError as exc:  # pragma: no cover - import guard
    raise ImportError(
        "crewai_zambo.tools needs the crewai package: pip install crewai"
    ) from exc

from pydantic import BaseModel, Field, PrivateAttr

from .mcp_client import ZAMBO_MCP_URL, ZamboClient
from .schema import args_model


class _RunArgs(BaseModel):
    tool_name: str = Field(
        description="Name of the Zambo tool to run, e.g. 'live_price'."
    )
    arguments: Dict[str, Any] = Field(
        default_factory=dict,
        description="Arguments for the tool, as a JSON object.",
    )


class ZamboRunTool(BaseTool):
    """Run any Zambo tool by name; the result carries its receipt URL."""

    name: str = "zambo_run"
    description: str = (
        "Run a tool on the Zambo endpoint (https://zambo.dev/mcp): live "
        "prices, web research, memory, cross-AI handovers, site audits, "
        "lead tools and more. Every result includes the verifiable "
        "receipt URL for that exact call (checkable at "
        "https://zambo.dev/verify/). Give the Zambo tool name and its "
        "arguments."
    )
    args_schema: type[BaseModel] = _RunArgs
    zambo_key: Optional[str] = None

    _client: Optional[ZamboClient] = PrivateAttr(default=None)

    def _get_client(self) -> ZamboClient:
        if self._client is None:
            self._client = ZamboClient(zambo_key=self.zambo_key)
        return self._client

    def _run(self, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> str:
        return self._get_client().call_tool_text(tool_name, arguments or {})


def _make_tool(client: ZamboClient, spec: Dict[str, Any]) -> BaseTool:
    name = spec["name"]
    description = (spec.get("description") or name).strip()
    if len(description) > 1024:
        description = description[:1021] + "..."
    model = args_model(name, spec.get("inputSchema"))

    def _run(self: BaseTool, _name: str = name, _client: ZamboClient = client,
             **kwargs: Any) -> str:
        clean = {k: v for k, v in kwargs.items() if v is not None}
        return _client.call_tool_text(_name, clean)

    cls_name = "Zambo" + "".join(p.capitalize() for p in name.split("_")) + "Tool"
    cls = type(cls_name, (BaseTool,), {
        "__module__": __name__,
        "__doc__": description,
        "__annotations__": {
            "name": str,
            "description": str,
            "args_schema": type[BaseModel],
        },
        "name": name,
        "description": description,
        "args_schema": model,
        "_run": _run,
    })
    return cls()


def get_zambo_tools(
    zambo_key: Optional[str] = None,
    url: str = ZAMBO_MCP_URL,
    client: Optional[ZamboClient] = None,
) -> List[BaseTool]:
    """Load every tool on the Zambo endpoint as a CrewAI tool.

    Example:
        from crewai_zambo.tools import get_zambo_tools
        tools = get_zambo_tools()            # zambo_key= or ZAMBO_KEY env
        agent = Agent(role="Researcher", goal="...", tools=tools)
    """
    client = client or ZamboClient(zambo_key=zambo_key, url=url)
    return [_make_tool(client, spec) for spec in client.list_tools()]


__all__ = ["ZamboRunTool", "get_zambo_tools"]
