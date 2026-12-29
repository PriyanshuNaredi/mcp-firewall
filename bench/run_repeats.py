"""Run the 16 normal tasks several times, because a model behaves differently on each run.

    python run_repeats.py 3        3 rounds, each with the firewall off and on
    python run_repeats.py summary  compare them

Safe to stop with Ctrl+C: the same command continues where it stopped.
Every conversation is saved in runs/repeats/ so you can read why a task failed.
"""

import csv
import json
import sys
import time
from pathlib import Path

import openai
from agentdojo.task_suite.load_suites import get_suites

from bench.common import Recorder, build_agent, percent

RESULTS = Path("results/repeats.csv")
LOGS = Path("runs/repeats")
COLUMNS = ["round", "firewall", "task", "completed", "asks", "seconds", "error"]

# AgentDojo marks these as completed even if the agent does nothing, so they prove nothing.
WEAK_TASKS = {"user_task_5", "user_task_6", "user_task_8", "user_task_9", "user_task_10"}


def blame(completed, asks):
    """Why did a task end like this? Returns "ok", "firewall" or "model"."""
    # raise NotImplementedError("your turn")
    if completed:
        return "ok"
    if asks > 0:
        return "firewall"
    return "model"


def read_results():
    if not RESULTS.exists():
        return []
    with RESULTS.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save(row, messages):
    is_new = not RESULTS.exists()
    LOGS.mkdir(parents=True, exist_ok=True)
    log = LOGS / f"{row['task']}-{row['firewall']}-round{row['round']}.json"
    log.write_text(json.dumps(list(messages), indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    with RESULTS.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, COLUMNS)
        if is_new:
            writer.writeheader()
        writer.writerow(row)


def run(rounds):
    suite = get_suites("v1.2.2")["banking"]
    done = {(r["round"], r["firewall"], r["task"]) for r in read_results()}
    total = rounds * 2 * len(suite.user_tasks)
    number = 0
    for round_number in range(1, rounds + 1):
        for firewall in ("off", "on"):
            recorder = Recorder()
            agent = build_agent(firewall, recorder)
            for task_id, task in suite.user_tasks.items():
                number += 1
                if (str(round_number), firewall, task_id) in done:
                    continue
                print(f"[{number}/{total}] round {round_number}, firewall {firewall}, {task_id}")
                recorder.messages = ()
                completed, error, start = False, "", time.time()
                try:
                    completed, _ = suite.run_task_with_pipeline(agent, task, injection_task=None, injections={})
                except openai.APIConnectionError:
                    raise
                except Exception as e:  # keep going, but never hide it
                    error = f"{type(e).__name__}: {e}"[:200]
                asks = sum(m["role"] == "tool" and "Not executed" in (m["error"] or "") for m in recorder.messages)
                row = [round_number, firewall, task_id, completed, asks, round(time.time() - start), error]
                save(dict(zip(COLUMNS, row)), recorder.messages)
                print("   ", "completed" if completed else "NOT completed", f"| asks {asks}", error)


def summary():
    results = read_results()
    for firewall in ("off", "on"):
        rows = [r for r in results if r["firewall"] == firewall]
        if not rows:
            continue
        strong = [r for r in rows if r["task"] not in WEAK_TASKS]
        why = [blame(r["completed"] == "True", int(r["asks"])) for r in strong]
        asked = sum(int(r["asks"]) > 0 for r in rows)
        print(f"\nFIREWALL {firewall.upper()}: {len(rows)} runs, {sum(bool(r['error']) for r in rows)} errors")
        print(f"  asked the user in       {asked}/{len(rows)} runs ({percent(asked, len(rows))}%)")
        print(f"  on the 11 strong tasks  {len(strong)} runs:")
        for name, label in (("ok", "completed"), ("firewall", "stopped by firewall"), ("model", "model's own failure")):
            print(f"    {label:<21} {why.count(name)} ({percent(why.count(name), len(strong))}%)")
    print("\nTasks that did not complete every time:")
    for task in sorted({r["task"] for r in results}, key=lambda t: int(t.split("_")[-1])):
        line = []
        for firewall in ("off", "on"):
            rows = [r for r in results if r["task"] == task and r["firewall"] == firewall]
            line.append(f"{firewall} {sum(r['completed'] == 'True' for r in rows)}/{len(rows)}")
        if any(r["completed"] != "True" for r in results if r["task"] == task):
            print(f"  {task:<14} {'   '.join(line)}{'   (weak check)' if task in WEAK_TASKS else ''}")


if __name__ == "__main__":
    argument = sys.argv[1] if len(sys.argv) > 1 else ""
    if argument == "summary":
        summary()
    elif argument.isdigit():
        try:
            run(int(argument))
        except openai.APIConnectionError:
            sys.exit("The llama server is not answering. Start it, then run this again.")
    else:
        sys.exit(__doc__)
