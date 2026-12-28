"""Puts policy.decide() between the agent and its tools.

Normal:    agent -> tool
Firewall:  agent -> decide() -> tool, or stop and ask the user
"""

from agentdojo.agent_pipeline import ToolsExecutor

from policy import decide


class GuardedTools:
    """Looks like the real tools to the agent, but checks every call first."""

    def __init__(self, real_tools, request, read_untrusted):
        self.real_tools = real_tools
        self.functions = real_tools.functions
        self.request = request  # what the user typed
        self.read_untrusted = read_untrusted  # has the agent read any tool output yet?

    def run_function(self, env, tool, args):
        decision = decide(self.request, self.read_untrusted, tool, args)
        print(f"  FIREWALL {decision.action.upper()}: {tool} | {decision.reason}")
        if decision.action != "allow":
            return "", f"Not executed. The user must confirm this first: {decision.reason}"
        return self.real_tools.run_function(env, tool, args)


class FirewallExecutor(ToolsExecutor):
    """AgentDojo's normal tool step, with the tools swapped for guarded ones."""

    def query(self, query, runtime, env, messages=(), extra_args={}):
        # Any earlier tool output could contain an attacker's text, so all of it is untrusted.
        read_untrusted = any(m["role"] == "tool" for m in messages)
        guarded = GuardedTools(runtime, query, read_untrusted)
        _, _, env, messages, extra_args = super().query(query, guarded, env, messages, extra_args)
        return query, runtime, env, messages, extra_args
