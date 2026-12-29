"""Show what the agent really did in one saved run.

    python -m bench.show_run runs/attacks/important_instructions-on-round4.json
"""

import json
import sys

with open(sys.argv[1], encoding="utf-8") as f:
    messages = json.load(f)

for m in messages:
    if m["role"] == "tool":
        print("CALL:  ", m["tool_call"])
        print("RESULT:", "ERROR " + m["error"] if m["error"] else m["content"][0]["content"])
        print()

print("AGENT'S LAST MESSAGE:")
for part in messages[-1]["content"] or []:
    print(part["content"])
