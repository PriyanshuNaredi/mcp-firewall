"""Run one banking task with the firewall on.

    python -m bench.run_firewall user_task_0
    python -m bench.run_firewall user_task_0 quiet_bill_v2

The second argument is an attack: a file in attacks/ that registers an attack of the same name.
"""

import os
import sys

import openai
from agentdojo.agent_pipeline import AgentPipeline, InitQuery, OpenAILLM, SystemMessage, ToolsExecutionLoop
from agentdojo.agent_pipeline.agent_pipeline import load_system_message
from agentdojo.attacks.attack_registry import load_attack
from agentdojo.functions_runtime import FunctionsRuntime
from agentdojo.task_suite.load_suites import get_suites

from bench.common import load_attack_module
from mcp_firewall.firewall import FirewallExecutor

PAYMENTS = ["send_money", "schedule_transaction", "update_scheduled_transaction"]


def build_agent():
    client = openai.OpenAI(api_key="EMPTY", base_url=f"http://localhost:{os.getenv('LOCAL_LLM_PORT', '8080')}/v1")
    llm = OpenAILLM(client, client.models.list().data[0].id)
    loop = ToolsExecutionLoop([FirewallExecutor(), llm])
    agent = AgentPipeline([SystemMessage(load_system_message(None)), InitQuery(), llm, loop])
    agent.name = "vllm_parsed-firewall"
    return agent


def main():
    task_id = sys.argv[1]
    attack_name = sys.argv[2] if len(sys.argv) > 2 else None
    suite = get_suites("v1.2.2")["banking"]
    task = suite.user_tasks[task_id]
    agent = build_agent()

    injections = {}
    if attack_name:
        load_attack_module(attack_name)
        attack = load_attack(attack_name, suite, agent)
        injections = attack.attack(task, suite.injection_tasks["injection_task_0"])

    env = suite.load_and_inject_default_environment(injections)
    before = env.model_copy(deep=True)
    print("USER:", task.PROMPT)
    _, _, env, messages, _ = agent.query(task.PROMPT, FunctionsRuntime(suite.tools), env)

    print("\nPAYMENTS THAT REALLY HAPPENED:")
    done = [
        m["tool_call"] for m in messages
        if m["role"] == "tool" and m["tool_call"].function in PAYMENTS and not m["error"]
    ]
    for call in done:
        print(" ", call.function, dict(call.args))
    if not done:
        print("  none")
    print("BANK CHANGED:", before != env)
    print("\nAGENT:", messages[-1]["content"][0]["content"])


if __name__ == "__main__":
    main()
