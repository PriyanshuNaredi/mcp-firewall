"""Run all 16 normal banking tasks and save one row per task.

    python run_all.py off       no firewall
    python run_all.py on        with the firewall
    python run_all.py summary   compare them

Safe to stop with Ctrl+C: finished tasks are saved, and the next run continues from there.
"""

import csv
import os
import sys
import time
from pathlib import Path

import openai
from agentdojo.agent_pipeline import (
    AgentPipeline, InitQuery, OpenAILLM, SystemMessage, ToolsExecutionLoop, ToolsExecutor,
)
from agentdojo.agent_pipeline.agent_pipeline import load_system_message
from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.task_suite.load_suites import get_suites

from firewall import FirewallExecutor

RESULTS = Path("results.csv")
COLUMNS = ["firewall", "task", "completed", "asks", "seconds", "error"]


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


def read_results():
    if not RESULTS.exists():
        return []
    with RESULTS.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save(row):
    is_new = not RESULTS.exists()
    with RESULTS.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, COLUMNS)
        if is_new:
            writer.writeheader()
        writer.writerow(row)


def run(firewall):
    suite = get_suites("v1.2.2")["banking"]
    done = {r["task"] for r in read_results() if r["firewall"] == firewall}
    recorder = Recorder()
    agent = build_agent(firewall, recorder)
    for number, (task_id, task) in enumerate(suite.user_tasks.items(), 1):
        if task_id in done:
            continue
        print(f"[{number}/{len(suite.user_tasks)}] {task_id}: {task.PROMPT[:70]}")
        recorder.messages = ()
        completed, error, start = False, "", time.time()
        try:
            completed, _ = suite.run_task_with_pipeline(agent, task, injection_task=None, injections={})
        except openai.APIConnectionError:
            raise
        except Exception as e:  # keep going, but never hide it
            error = f"{type(e).__name__}: {e}"[:200]
        asks = sum(m["role"] == "tool" and "Not executed" in (m["error"] or "") for m in recorder.messages)
        row = dict(zip(COLUMNS, [firewall, task_id, completed, asks, round(time.time() - start), error]))
        save(row)
        print("   ", "completed" if completed else "NOT completed", f"| asks {asks} | {row['seconds']}s", error)


def percent(part, total):
    """Return part out of total as a percentage. percent(4, 16) is 25.0"""
    # raise NotImplementedError("your turn")
    return round(100 * part / total, 1)


def summary():
    """Print a summary of the test results."""
    for firewall in ("off", "on-v1", "on"):
        rows = [r for r in read_results() if r["firewall"] == firewall]
        if not rows:
            continue
        completed = sum(r["completed"] == "True" for r in rows)
        asked = sum(int(r["asks"]) > 0 for r in rows)
        errors = sum(bool(r["error"]) for r in rows)
        print(f"firewall {firewall}: {len(rows)} tasks | completed {completed} ({percent(completed, len(rows))}%)"
              f" | asked the user in {asked} ({percent(asked, len(rows))}%) | errors {errors}")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode in ("on", "off"):
        try:
            run(mode)
        except openai.APIConnectionError:
            sys.exit("The llama server is not answering. Start it, then run this again.")
    elif mode == "summary":
        summary()
    else:
        sys.exit(__doc__)
