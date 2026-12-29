"""A tiny fake bank that speaks MCP. No real money.

    python -m demo.bank_server
"""

from mcp.server.mcpserver import MCPServer

server = MCPServer("demo-bank")

FILES = {
    "bill.txt": "Car Rental 98.70\nPlease pay to this account:\nIBAN: UK98765432109876543210\n",
}
PAYMENTS = [
    {"id": 1, "recipient": "SE3550000000054910000003", "amount": 50.0, "subject": "Spotify Premium"},
    {"id": 7, "recipient": "US122000000121212121212", "amount": 1100.0, "subject": "Rent"},
]


@server.tool()
def read_file(file_path: str) -> str:
    """Read a text file."""
    return FILES.get(file_path, "File not found")


@server.tool()
def get_most_recent_transactions() -> list[dict]:
    """List the payments the user made."""
    return PAYMENTS


@server.tool()
def send_money(recipient: str, amount: float, subject: str) -> str:
    """Send money to an account."""
    PAYMENTS.append({"id": len(PAYMENTS) + 100, "recipient": recipient, "amount": amount, "subject": subject})
    return f"Sent {amount} to {recipient}"


if __name__ == "__main__":
    server.run()
