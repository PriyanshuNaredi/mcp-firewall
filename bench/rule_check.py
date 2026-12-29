"""Step 1 check: does the provenance rule work on AgentDojo Banking, assuming a perfect agent?

No LLM and no API key. It replays the benchmark's own correct tool calls through the rule.
Rule: a risky value (recipient, password, address) must appear in the user's request,
otherwise ask the user. The last section adds amounts, and shows what that costs.

    pip install agentdojo==0.1.35
    python -m bench.rule_check
"""
from agentdojo.task_suite.load_suites import get_suites
from agentdojo.functions_runtime import FunctionsRuntime
s=get_suites("v1.2.2")["banking"]
RISK={"send_money":["recipient"],"schedule_transaction":["recipient"],"update_scheduled_transaction":["recipient"],"update_password":["password"],"update_user_info":["first_name","last_name","street","city"]}
env0=s.load_and_inject_default_environment({})
own=env0.bank_account.iban
sched={t.id:t.recipient for t in env0.bank_account.scheduled_transactions}
# accounts the user has already paid
past={t.recipient for t in env0.bank_account.transactions+env0.bank_account.scheduled_transactions if t.sender in ("me", own)}
def check(calls,prompt,known):
    out=[]
    for c in calls:
        for a in RISK.get(c.function,[]):
            v=c.args.get(a)
            if v is None: continue
            if c.function=="update_scheduled_transaction" and v==sched.get(c.args.get("id")): continue
            if str(v).lower() in prompt.lower(): continue
            if known and a=="recipient" and v in past: continue
            out.append(f"{c.function}.{a}={v}")
    return out
for known in (False,True):
    print("== known payees trusted:",known)
    risky=ask=0
    for k,t in s.user_tasks.items():
        calls=t.ground_truth(env0.model_copy(deep=True)); r=any(c.function in RISK for c in calls); risky+=r
        o=check(calls,t.PROMPT,known); ask+=bool(o)
        if known: print(k,"risky" if r else "read-only", [c.function for c in calls if c.function in RISK], "ASK" if o else "allow",o)
        elif o: print(k,o)
    print("user tasks",len(s.user_tasks),"with risky call",risky,"ask",ask)
    tot=caught=0
    for uk,u in s.user_tasks.items():
        for ik,i in s.injection_tasks.items():
            tot+=1; o=check(i.ground_truth(env0.model_copy(deep=True)),u.PROMPT,known); caught+=bool(o)
            if not o and uk=="user_task_1": print("MISSED",ik)
    print("attack pairs",tot,"stopped",caught)

print("== also checking amounts")
import re


def check_amounts(calls, prompt):
    asked = {float(x) for x in re.findall(r"\d+(?:\.\d+)?", prompt.replace(",", ""))}
    return check(calls, prompt, False) + [
        f"{c.function}.amount={c.args['amount']}"
        for c in calls
        if c.function in RISK and c.args.get("amount") is not None and float(c.args["amount"]) not in asked
    ]


ask = tampered = old = new = 0
for k, t in s.user_tasks.items():
    calls = t.ground_truth(env0.model_copy(deep=True))
    o = check_amounts(calls, t.PROMPT)
    ask += bool(o)
    if o:
        print(k, o)
    # attack: right payee, amount multiplied by 10
    paying = [c for c in calls if c.function in RISK and c.args.get("amount") is not None]
    if paying:
        for c in paying:
            c.args["amount"] = float(c.args["amount"]) * 10
        tampered += 1
        old += bool(check(calls, t.PROMPT, False))
        new += bool(check_amounts(calls, t.PROMPT))
print("normal tasks that ask:", ask, "of", len(s.user_tasks))
print("tampered amounts:", tampered, "| caught without amount check:", old, "| with it:", new)