# crewai-zambo

Two ways to put Zambo to work in CrewAI:

1. **Zambo's tools for your crew:** real work tools (prices, web
   research, memory, handovers between AIs, site audits, lead tools,
   crypto) whose every result carries a verifiable receipt.
2. **Receipts for your crew's own work:** publish CrewAI task events
   as public, verifiable AER-1 receipts at
   [zambo.dev](https://zambo.dev).

**Zambo** ([zambo.dev](https://zambo.dev)) is the verifiable work layer
for AI: the full tool catalog behind one MCP endpoint
([zambo.dev/mcp](https://zambo.dev/mcp)), and a verifiable receipt for
every job. Receipts follow [AER-1](https://zambo.dev/aer-1/), the open standard for AI agent execution receipts, created by Brennan Zambo.

## Install

```bash
pip install crewai-zambo   # the tools half also needs: pip install crewai
```

## Run a job, get a receipt (no crew or LLM needed)

```bash
export ZAMBO_KEY=<your trial or pass key>   # see "Trial and pricing"
```

```python
from crewai_zambo.tools import get_zambo_tools

tools = get_zambo_tools()                    # one CrewAI tool per Zambo tool
price = next(t for t in tools if t.name == "live_price")

print(price.run(symbol="BTC"))
# BTC · $46,750.33 USD
# ▲ 8.22% (24h) · Market cap: $941.62B
# ...
# Receipt: https://zambo.dev/run/cf4e9d08-91df-4f79-9230-09be7295ebe2
```

Open the receipt URL: it is the public record of that exact call. Anyone
can check any receipt at [zambo.dev/verify](https://zambo.dev/verify/):
no account, no key.

Hand the tools to an agent the usual way:

```python
from crewai import Agent
from crewai_zambo.tools import get_zambo_tools

researcher = Agent(
    role="Market researcher",
    goal="Answer with live data and cite the receipt URL for each call",
    backstory="You check every claim against a verifiable receipt.",
    tools=get_zambo_tools(),
)
```

Prefer one generic tool? `ZamboRunTool` runs any Zambo tool by name:

```python
from crewai_zambo.tools import ZamboRunTool

tool = ZamboRunTool()                        # zambo_key= or ZAMBO_KEY env
print(tool.run(tool_name="live_price", arguments={"symbol": "ETH"}))
```

## Trial and pricing

Start the free 72-hour trial inside the MCP
(https://zambo.dev/mcp): call request_trial with your email, open the
confirmation link it sends you, and your 72 hours start on your first
real work call, not at claim time. No card. After the trial:

- **Day Pass:** $0.99 for 24 hours
- **Zambo Pass:** $29 for 30 days
- **Lifetime Pass:** $250 once

One payment, no auto-renewal. The first real job for a new caller is free. After that, the Day Pass settles inside the job itself: an agent pays $0.99 in USDC on Base over x402 from its own wallet, or its human approves the pending request in one tap. Paying never asks for an email; the email belongs to the trial claim only. Pass your key with
`get_zambo_tools(zambo_key=...)` / `ZamboRunTool(zambo_key=...)` or the
`ZAMBO_KEY` environment variable. The key is injected into each call
and never printed.

**No key yet?** The trial flow rides inside the tools: call any work
tool without a key and the result comes back with the trial claim path
and next steps instead of a dead error, so an agent can hand its user
the claim link and retry the same call after the claim.

## Receipts for your crew's own work

```python
from crewai_zambo import ZamboCrewListener

listener = ZamboCrewListener()
result = listener.on_task_completed("Summarize this task", "completed")
print(listener.last_receipt_url or result)
```

Attach `ZamboCrewListener` to the CrewAI listener mechanism supported by your installed CrewAI version, or call `on_task_completed` from a task completion hook. The listener prints each public `https://zambo.dev/run/{id}` URL and keeps the most recent URL in `last_receipt_url`.

The receipt describes what the live endpoint recorded and observed. It does not prove an outside outcome that the endpoint did not observe. Set `ZAMBO_API_URL` when using a compatible Zambo host. Listener failures are available in `receipt_errors`.

## Local AER-1 receipts (no network needed)

The package also mints AER-1 execution receipts locally, with no API calls. Pass `emit_aer1=True` to record every event as a verifiable receipt on your own machine:

```python
from crewai_zambo import ZamboCrewListener

listener = ZamboCrewListener(emit_aer1=True)
listener.on_task_completed("Summarize this task", "completed")

receipt = listener.last_local_receipt
print(receipt["id"], receipt["output_hash"])
```

Or mint receipts directly for any tool call:

```python
from crewai_zambo import mint_receipt, verify_receipt

receipt = mint_receipt("my_tool", {"query": "hello"}, {"answer": "hi"}, ms=42)
assert verify_receipt(receipt)  # recomputes the SHA-256 locally
```

Local receipts follow the AER-1 core members (`id`, `created_at`, `tool`, `provenance_class`, `canonical_bytes`, `output_hash`) and use the provenance class `EXECUTED BY CREWAI-ZAMBO`, naming this package as the recording system. They pass the same hash-recomputation check as any AER-1 receipt.

Project homepage: [https://zambo.dev](https://zambo.dev)
AER-1 receipt spec: [https://zambo.dev/aer-1/](https://zambo.dev/aer-1/)

## Guides

- [Execution Receipts for AI Agent Frameworks](https://zambo.dev/guides/framework-agent-execution-receipts/)
- [What Is an AI Agent Execution Receipt?](https://zambo.dev/guides/ai-agent-execution-receipt/)
