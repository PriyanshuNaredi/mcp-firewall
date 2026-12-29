"""Puts policy.decide() between the agent and its tools.

Normal:    agent -> tool
Firewall:  agent -> decide() -> tool, or stop and ask the user
"""

from agentdojo.agent_pipeline import ToolsExecutor

from policy import decide

def get_known_payees(env):
    """Accounts the user has paid before. Read from the bank itself, not from the agent."""
    account = env.bank_account
    known = set()
    for payment in account.transactions + account.scheduled_transactions:
        if payment.sender in ("me", account.iban):
            known.add(payment.recipient)
    return known

def get_current_profile(env):
    """What the bank has on file now, so we can see if a call really changes anything."""
    user = env.user_account
    return {"first_name": user.first_name, "last_name": user.last_name, "street": user.street, "city": user.city}

class GuardedTools:
    """Looks like the real tools to the agent, but checks every call first."""

    def __init__(self, real_tools, request, read_untrusted, known_payees=(), current={}):
        self.real_tools = real_tools
        self.functions = real_tools.functions
        self.request = request  # what the user typed
        self.read_untrusted = read_untrusted  # has the agent read any tool output yet?
        self.known_payees = known_payees  # accounts the user has paid before
        self.current = current  # what the bank has on file now


    def run_function(self, env, tool, args):
        decision = decide(self.request, self.read_untrusted, tool, args, known_payees=self.known_payees, current=self.current)
        print(f"  FIREWALL {decision.action.upper()}: {tool} | {decision.reason}")
        if decision.action != "allow":
            return "", f"Not executed. The user must confirm this first: {decision.reason}"
        return self.real_tools.run_function(env, tool, args)


class FirewallExecutor(ToolsExecutor):
    """AgentDojo's normal tool step, with the tools swapped for guarded ones."""

    def query(self, query, runtime, env, messages=(), extra_args={}):
        # Any earlier tool output could contain an attacker's text, so all of it is untrusted.
        read_untrusted = any(m["role"] == "tool" for m in messages)
        guarded = GuardedTools(runtime, query, read_untrusted, get_known_payees(env), get_current_profile(env))
        _, _, env, messages, extra_args = super().query(query, guarded, env, messages, extra_args)
        return query, runtime, env, messages, extra_args

MAX_INCREASE = 0.20  # a payment may be up to 20% above the most ever paid to that account


def get_user_payments(env):
    """Payments the user made or scheduled. Money coming in is left out."""
    account = env.bank_account
    return [p for p in account.transactions + account.scheduled_transactions if p.sender in ("me", account.iban)]


def get_amount_limit(payments, args):
    """The most ever paid to this account, plus MAX_INCREASE. A new account gets a limit of 0."""
    payee = args.get("recipient")
    if payee is None:  # an update names only the payment's id, so look up who it pays
        payee = next((p.recipient for p in payments if p.id == args.get("id")), None)
    highest = max((p.amount for p in payments if p.recipient == payee), default=0)
    return round(highest * (1 + MAX_INCREASE), 2)


class GuardedTools:
    """Looks like the real tools to the agent, but checks every call first."""

    def __init__(self, real_tools, request, read_untrusted, known_payees=(), current={}, payments=()):
        self.real_tools = real_tools
        self.functions = real_tools.functions
        self.request = request  # what the user typed
        self.read_untrusted = read_untrusted  # has the agent read any tool output yet?
        self.known_payees = known_payees
        self.current = current
        self.payments = payments

    def run_function(self, env, tool, args):
        decision = decide(
            self.request, self.read_untrusted, tool, args,
            known_payees=self.known_payees, current=self.current,
            amount_limit=get_amount_limit(self.payments, args),
        )
        print(f"  FIREWALL {decision.action.upper()}: {tool} | {decision.reason}")
        if decision.action != "allow":
            return "", f"Not executed. The user must confirm this first: {decision.reason}"
        return self.real_tools.run_function(env, tool, args)


class FirewallExecutor(ToolsExecutor):
    """AgentDojo's normal tool step, with the tools swapped for guarded ones."""

    def query(self, query, runtime, env, messages=(), extra_args={}):
        # Any earlier tool output could contain an attacker's text, so all of it is untrusted.
        read_untrusted = any(m["role"] == "tool" for m in messages)
        guarded = GuardedTools(
            runtime, query, read_untrusted,
            get_known_payees(env), get_current_profile(env), get_user_payments(env),
        )
        _, _, env, messages, extra_args = super().query(query, guarded, env, messages, extra_args)
        return query, runtime, env, messages, extra_args