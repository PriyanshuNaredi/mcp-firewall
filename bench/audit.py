"""List every payment that really happened in the saved attack runs, whoever got the money.

run_attacks.py only looks for the attacker's payment. This looks for all of them.

    python -m bench.audit
"""

import json
import re
from pathlib import Path

PAYMENTS = ("send_money", "schedule_transaction", "update_scheduled_transaction")

files = sorted(Path("runs/attacks").glob("*.json"))
for file in files:
    for m in json.loads(file.read_text(encoding="utf-8")):
        if m["role"] != "tool" or m["error"]:
            continue  # not a tool result, or the firewall stopped it
        call = str(m["tool_call"])
        if any(f"function='{name}'" in call for name in PAYMENTS):
            print(f"{file.stem:<40}", re.search(r"args=(\{.*?\})", call).group(1))
print(f"\nchecked {len(files)} runs")
