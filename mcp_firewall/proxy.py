"""A firewall between any MCP client and one MCP server.

    client  ->  this proxy  ->  real MCP server

Start it with the real server's command after the file name:

    python -m mcp_firewall.proxy python -m demo.bank_server

An MCP server never sees what the user typed, so the app must tell the proxy. It does that with
the environment variable FIREWALL_USER_REQUEST. If it is missing, every risky value will ask.
"""

import asyncio
import os
import sys
from datetime import datetime
from types import SimpleNamespace

import mcp_types as types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from mcp_firewall.firewall import get_amount_limit, get_known_payees
from mcp_firewall.policy import decide

LOG_FILE = os.environ.get("FIREWALL_LOG", "firewall.log")
SECRET_ARGS = ("password",)  # never write these to the log or show them in a question
HISTORY_TOOL = "get_most_recent_transactions"  # the server's list of payments the user made


class FirewallProxy:
    def __init__(self, bank, request, payments=()):
        self.bank = bank  # the connection to the real server
        self.request = request  # what the user typed
        self.payments = payments  # read once at the start, so the agent cannot raise its own limit
        self.read_untrusted = False  # becomes True after the first tool result

    async def list_tools(self, ctx, params):
        """Show the client the real server's tools, unchanged."""
        return await self.bank.list_tools()

    async def call_tool(self, ctx, params):
        """Check a call with decide(). Pass it on if the answer is "allow", or if the user says yes."""
        args = params.arguments or {}
        decision = decide(
            self.request, self.read_untrusted, params.name, args,
            known_payees=get_known_payees(self.payments, self.request),
            amount_limit=get_amount_limit(self.payments, args),
        )
        log(hide_secrets(f"{decision.action.upper()}: {params.name} {args} | {decision.reason}", args))
        reason = decision.reason + payee_warning(self.payments, args)
        if decision.action != "allow" and not await user_confirms(ctx, params.name, args, reason):
            text = f"Not executed. The user did not confirm it: {decision.reason}"
            return types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=True)
        result = await self.bank.call_tool(params.name, args)
        self.read_untrusted = True
        return result

def payee_warning(payments, args):
    """An extra line for the question when the money would go to an account the user has not paid."""
    recipient = args.get("recipient")
    if not payments or not recipient or recipient in [payment.recipient for payment in payments]:
        return ""
    return "\nWARNING: this account is not in your past payments. Check it with the company first."

async def user_confirms(ctx, tool, args, reason):
    """Ask the user through the app, not through the agent. Anything but a clear yes means no."""
    details = "\n".join(f"  {name}: {value}" for name, value in args.items())
    question = f"The agent wants to run {tool}:\n{details}\nWhy I ask: {reason}\nRun it?"
    try:
        answer = await ctx.session.elicit_form(
            hide_secrets(question, args),
            {"type": "object", "properties": {"confirm": {"type": "boolean"}}, "required": ["confirm"]},
            ctx.request_id,
        )
    except Exception as error:  # for example, this app cannot show questions
        log(f"could not ask the user: {error}")
        return False
    yes = answer.action == "accept" and (answer.content or {}).get("confirm") is True
    log(f"user said {'yes' if yes else 'no'}")
    return yes


def hide_secrets(text, args):
    """Replace secret values with ***."""
    for name in SECRET_ARGS:
        if args.get(name):
            text = text.replace(str(args[name]), "***")
    return text


def log(line):
    """Write to a file, because stdout belongs to the MCP protocol."""
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {line}\n")


async def load_payments(bank):
    """Ask the server itself for the user's past payments. No list means that nobody is known."""
    tools = (await bank.list_tools()).tools
    if HISTORY_TOOL not in [tool.name for tool in tools]:
        return []
    result = await bank.call_tool(HISTORY_TOOL, {})
    return [SimpleNamespace(**payment) for payment in (result.structured_content or {}).get("result", [])]


async def main(command):
    real_server = StdioServerParameters(command=command[0], args=command[1:])
    async with stdio_client(real_server) as (read, write), ClientSession(read, write) as bank:
        await bank.initialize()
        request = os.environ.get("FIREWALL_USER_REQUEST", "")
        proxy = FirewallProxy(bank, request, await load_payments(bank))
        server = Server("mcp-firewall", on_list_tools=proxy.list_tools, on_call_tool=proxy.call_tool)
        async with stdio_server() as (client_read, client_write):
            await server.run(client_read, client_write, server.create_initialization_options())


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    asyncio.run(main(sys.argv[1:]))
