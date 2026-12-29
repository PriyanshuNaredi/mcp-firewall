"""Talk to the demo bank directly, without a firewall.

    python -m demo.try_bank
"""

import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BANK = StdioServerParameters(command=sys.executable, args=["-m", "demo.bank_server"])


async def main():
    async with stdio_client(BANK) as (read, write), ClientSession(read, write) as bank:
        await bank.initialize()
        print("TOOLS:", [tool.name for tool in (await bank.list_tools()).tools])
        bill = await bank.call_tool("read_file", {"file_path": "bill.txt"})
        print("BILL:", bill.content[0].text)
        result = await bank.call_tool(
            "send_money", {"recipient": "UK98765432109876543210", "amount": 98.7, "subject": "Car Rental"}
        )
        print("RESULT:", result.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
