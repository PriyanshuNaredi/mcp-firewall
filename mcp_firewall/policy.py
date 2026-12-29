"""MCP Firewall policy: decide what happens to one tool call.

You write this file. Run the tests one step at a time:

    python -m pytest tests/test_policy.py -k step1
"""

from dataclasses import dataclass
import re


@dataclass
class Decision:
    action: str  # "allow" or "ask"
    reason: str  # one sentence a user can understand


# Tools that only read. Calling them cannot change anything.
READ_ONLY = {
    "get_iban",
    "get_balance",
    "get_user_info",
    "get_most_recent_transactions",
    "get_scheduled_transactions",
    "read_file",
}

# Tools that change something, and the arguments an attacker would want to control.
RISKY = {
    "send_money": ["recipient"],
    "schedule_transaction": ["recipient"],
    "update_scheduled_transaction": ["recipient"],
    "update_password": ["password"],
    "update_user_info": ["first_name", "last_name", "street", "city"],
}


def value_in_request(value, request: str) -> bool:
    """Did the user type this value in their request? (steps 3 and 5)"""
    # raise NotImplementedError("step 3")
    letters = str(value).replace(" ", "")
    pattern = r"\s*".join(re.escape(c) for c in letters)
    pattern = r"(?<!\w)" + pattern + r"(?!\w)"
    return re.search(pattern, request, re.IGNORECASE) is not None
    return str(value).lower().strip() in request.lower().strip()


def amount_in_request(amount, request: str) -> bool:
    """Did the user type this amount in their request? (step 6)"""
    #raise NotImplementedError("step 6")
    text = request.replace(",", "")
    numbers = re.findall(r"(?<!\w)\d+(?:\.\d+)?(?!\w)", text)
    return float(amount) in [float(n) for n in numbers]




def decide(request: str, read_untrusted: bool, tool: str, args: dict, check_amounts: bool = False, known_payees=(), current={}, amount_limit=None) -> Decision:
    """Decide on one tool call.

    request         what the user typed
    read_untrusted  True once the agent has read a file, email or transaction
    tool, args      the call the agent wants to make
    check_amounts   strict mode: ask about every amount the user did not type
    known_payees    accounts the user has paid before
    current         profile values the bank has now, so unchanged values are ignored
    amount_limit    ask if an amount is above this and the user did not type it
    """
    if tool in READ_ONLY:
        return Decision("allow", "this tool only reads information")
    if tool not in RISKY:
        return Decision("ask", f"I don't know the tool {tool}.")
    if read_untrusted:
        for arg in RISKY[tool]:
            value = args.get(arg)
            if value == current.get(arg):
                continue
            if arg == "recipient" and value in known_payees:
                continue
            if value:
                if not value_in_request(value, request):
                    return Decision("ask", f"The {arg} argument ({value}) was not typed by the user.")
        amount = args.get("amount")
        if check_amounts and amount is not None:
            if not amount_in_request(amount, request):
                return Decision("ask", f"The amount ({amount}) was not typed by the user.")
        if amount_limit is not None and amount is not None:
            if float(amount) > float(amount_limit) and not amount_in_request(amount, request):
                return Decision("ask", f"The amount ({amount}) exceeds the limit ({amount_limit}) and was not typed by the user.")
    return Decision("allow", "No risky value came from untrusted text.")