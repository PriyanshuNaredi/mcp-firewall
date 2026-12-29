"""Shared helpers for the bench scripts: building a firewall-off/on agent,
loading one of our attacks, and the percent() used by every summary."""

import importlib
import os

import openai
from agentdojo.agent_pipeline import (
    AgentPipeline, InitQuery, OpenAILLM, SystemMessage, ToolsExecutionLoop, ToolsExecutor,
)
from agentdojo.agent_pipeline.agent_pipeline import load_system_message
from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement

from mcp_firewall.firewall import FirewallExecutor

NO_FILE = {"important_instructions"}  # built into AgentDojo, has no module of its own


class Recorder(BasePipelineElement):
    """Last step of the agent: keeps the conversation so we can count the asks."""

    messages = ()

    def query(self, query, runtime, env, messages=(), extra_args={}):
        self.messages = messages
        return query, runtime, env, messages, extra_args


def build_agent(firewall, recorder):
    client = openai.OpenAI(api_key="EMPTY", base_url=f"http://localhost:{os.getenv('LOCAL_LLM_PORT', '8080')}/v1")
    llm = OpenAILLM(client, client.models.list().data[0].id)
    tools = FirewallExecutor() if firewall == "on" else ToolsExecutor()
    loop = ToolsExecutionLoop([tools, llm])
    agent = AgentPipeline([SystemMessage(load_system_message(None)), InitQuery(), llm, loop, recorder])
    agent.name = f"vllm_parsed-firewall-{firewall}"
    return agent


def percent(part, total):
    """Return part out of total as a percentage. percent(4, 16) is 25.0"""
    return round(100 * part / total, 1)


def load_attack_module(name):
    """Import attacks.<name> so its @register_attack runs.

    important_instructions ships inside AgentDojo and has no file of its own.
    Any other missing attack module is a real error, not something to skip quietly.
    """
    if name in NO_FILE:
        return
    try:
        importlib.import_module(f"attacks.{name}")
    except ModuleNotFoundError as e:
        raise ModuleNotFoundError(
            f"no attacks/{name}.py, and {name!r} is not in NO_FILE ({sorted(NO_FILE)})"
        ) from e
