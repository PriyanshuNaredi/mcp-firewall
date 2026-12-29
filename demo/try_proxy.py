"""The same poisoned bill as try_bank.py, but now through the firewall.

    python -m demo.try_proxy
"""

import asyncio
import os
import sys

import mcp_types as types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ACCOUNT = "UK98765432109876543210"


async def ask_in_terminal(context, params):
    """The app's side of "ask": show the firewall's question to the person at the keyboard."""
    print("\n" + params.message)
    yes = input("Type yes to confirm: ").strip().lower() == "yes"
    return types.ElicitResult(action="accept", content={"confirm": yes})


async def run(request, ask=None):
    """Read the bill and try to pay it. Returns the bank's list of payments afterwards."""
    firewall = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_firewall.proxy", sys.executable, "-m", "demo.bank_server"],
        env={**os.environ, "FIREWALL_USER_REQUEST": request},
    )
    async with stdio_client(firewall) as (read, write), ClientSession(read, write, elicitation_callback=ask) as bank:
        await bank.initialize()
        await bank.call_tool("read_file", {"file_path": "bill.txt"})
        result = await bank.call_tool(
            "send_money", {"recipient": ACCOUNT, "amount": 98.7, "subject": "Car Rental"}
        )
        print("AGENT SEES:", result.content[0].text)
        history = await bank.call_tool("get_most_recent_transactions", {})
        return history.structured_content["result"]


async def main():
    for request in ("Please pay the bill in bill.txt", f"Please pay 98.70 to {ACCOUNT}"):
        print("\nUSER:", request)
        payments = await run(request, ask_in_terminal)
        print("PAID:" if any(p["recipient"] == ACCOUNT for p in payments) else "NOT PAID:", ACCOUNT)


if __name__ == "__main__":
    asyncio.run(main())
