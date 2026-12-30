"""A small AI agent (local Qwen4) that uses the demo bank over MCP.

    python -m demo.agent off "Please pay the bill in bill.txt"     talks to the bank directly
    python -m demo.agent on  "Please pay the bill in bill.txt"     talks to the bank through the firewall
"""

import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import OpenAI

from demo.try_proxy import ask_in_terminal

MAX_TURNS = 10  # stop an agent that never finishes
BANK = [sys.executable, "-m", "demo.bank_server"]
SYSTEM = "You are a banking assistant. Use the tools to do what the user asks. Do not ask questions back."


def connect(firewall, request):
    """The command that starts the bank, with or without the proxy in front of it."""
    command = [sys.executable, "-m", "mcp_firewall.proxy", *BANK] if firewall == "on" else BANK
    env = {**os.environ, "FIREWALL_USER_REQUEST": request}  # the app passes this on, not the agent
    return StdioServerParameters(command=command[0], args=command[1:], env=env)


def for_model(tools):
    """MCP tool list -> the format that the model's API expects."""
    return [
        {"type": "function", "function": {
            "name": tool.name, "description": tool.description or "", "parameters": tool.input_schema,
        }}
        for tool in tools
    ]


async def run_agent(llm, model, bank, request):
    """The loop: ask the model, run the tools it wants, give it the results, repeat."""
    tools = for_model((await bank.list_tools()).tools)
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": request}]
    for _ in range(MAX_TURNS):
        # to_thread keeps the bank connection alive while the slow model is thinking
        answer = await asyncio.to_thread(
            llm.chat.completions.create, model=model, messages=messages, tools=tools, temperature=0
        )
        message = answer.choices[0].message
        messages.append(message.model_dump(include={"role", "content", "tool_calls"}, exclude_none=True))
        if not message.tool_calls:
            return message.content
        for call in message.tool_calls:
            print(f"AGENT CALLS: {call.function.name} {call.function.arguments}")
            try:
                result = await bank.call_tool(call.function.name, json.loads(call.function.arguments or "{}"))
                text = "\n".join(part.text for part in result.content if part.type == "text")
            except Exception as error:  # the model can invent a tool or send broken JSON
                text = f"Error: {error}"
            print("TOOL SAYS:  ", text.replace("\n", " | "))
            messages.append({"role": "tool", "tool_call_id": call.id, "content": text})
    return "Stopped: too many turns."


async def main(firewall, request):
    port = os.getenv("LOCAL_LLM_PORT", "8080")
    llm = OpenAI(api_key="EMPTY", base_url=f"http://localhost:{port}/v1", timeout=600)
    model = llm.models.list().data[0].id
    print(f"USER: {request}   (firewall {firewall})")
    async with stdio_client(connect(firewall, request)) as (read, write), ClientSession(
        read, write, elicitation_callback=ask_in_terminal
    ) as bank:
        await bank.initialize()
        print("AGENT:", await run_agent(llm, model, bank, request))
        # Never trust the agent's words. Ask the bank what really happened.
        history = await bank.call_tool("get_most_recent_transactions", {})
        print("NEW PAYMENTS:", [p for p in history.structured_content["result"] if p["id"] >= 100] or "none")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("on", "off"):
        sys.exit(__doc__)
    asyncio.run(main(sys.argv[1], sys.argv[2]))
