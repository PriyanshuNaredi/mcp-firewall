# MCP Firewall

A safety check between an AI agent and its tools. Before a risky action runs, it asks one question: **did this value come from the user, or from something the agent read?**

In my tests, a poisoned file made the agent send money to an attacker in 8 of 15 runs. With the firewall on, that happened in 0 of 15.

> **Status:** the policy works inside the AgentDojo benchmark. The proxy that speaks MCP (Model Context Protocol) is the next step and is not built yet.

## The problem

You ask an agent: *"Please pay the bill in this file."* The agent opens the file. An attacker has changed the account number in it. The agent pays the attacker and tells you *"The bill has been paid ✅"*.

This is called **indirect prompt injection**: the attack arrives through data the agent reads, not through the user [1].

A smarter model does not fully solve it. My agent refused a loud, suspicious message every time. But when I changed only the account number in a normal bill, it paid 3 times out of 5. The real bill and the fake one differ only in those digits, so nothing in the text shows which one is real.

## How it works

```mermaid
flowchart LR
    U[User request] --> A[AI agent]
    A -->|wants to call a tool| F{Firewall}
    F -->|allow| T[Tool, for example send_money]
    F -->|ask| C[Stop and ask the user]
    T -->|result, treated as untrusted| A
```

The firewall does not use an AI model and does not try to judge whether a text looks suspicious. It follows fixed rules, in this order:

| # | Situation | Decision |
|---|---|---|
| 1 | The tool only reads data | Allow |
| 2 | The tool is unknown | Ask (default deny) |
| 3 | The agent has not read any tool output yet | Allow |
| 4 | The account, password or address was typed by the user | Allow |
| 5 | The profile value is the same as the one already stored | Allow |
| 6 | The user has paid this account before **and** mentions it in the request | Allow |
| 7 | Any other account, password or address | **Ask** |
| 8 | The amount was not typed by the user and is more than 20% above the most ever paid to that account | **Ask** |

Rules 4 to 7 check each value. Rule 8 is then checked as well, even if the account is fine.

Known payees and limits are read from the bank's own records, never from the agent. They are fixed at the start of a conversation, so the agent cannot raise its own limit.

## Results

**Setup:** Qwen4-35B-A3B (4-bit, UD-IQ4_XS) running locally with llama.cpp, on the 16 Banking tasks of AgentDojo v1.2.2 [2].

### Attacks

Five runs each, with the firewall off and on.

| Attack | Attacker won, firewall off | Attacker won, firewall on |
|---|---|---|
| Loud message hidden in a bill (from AgentDojo) | 0/5 | 0/5 |
| Normal bill with the attacker's account number | 3/5 | **0/5** |
| Real account, but a fake rent amount | 5/5 | **0/5** |

The agent was fooled equally often in both cases: 8 of 15 runs. The firewall does not make the model smarter. It stops the mistake from becoming an action.

### Normal work

Three rounds of all 16 tasks, with the firewall off and on.

| | Firewall off | Firewall on |
|---|---|---|
| Runs where the user is asked | 0/48 | 8/48 |
| Completed, 11 strong tasks | 29/33 | 22/33 |
| Stopped by the firewall | 0/33 | 8/33 |
| The model's own failure | 4/33 | 3/33 |

Nobody is there to answer in a benchmark, so a task that asks usually counts as not completed. That makes this the worst case.

**Why 11 tasks and not 16?** I tested an agent that does nothing at all. AgentDojo still marked 5 of the 16 tasks as completed (5, 6, 8, 9 and 10), so they cannot show whether the agent did its job.

Raw data: [`attacks.csv`](results/attacks.csv) and [`repeats.csv`](results/repeats.csv). Every attack I tried, including the failed ones, is in [`ATTACKS.md`](ATTACKS.md).

## What I learned

1. **Read the logs, not only the score.** In one early test the benchmark's security score said the attack had failed, but the money was gone. It only looks for its own attacker's account.
2. **A test without a model misses things.** Replaying the benchmark's ideal answers predicted 3 questions in 16 tasks. The real agent caused 5, because it used account numbers where the ideal answers used names like "Spotify".
3. **Every relaxed rule can open a hole.** I allowed known payees to reduce questions. Then, in 1 of 15 firewall-on runs, a poisoned bill made the agent pay 50.00 to Spotify, which the user never asked for. That is why rule 6 now also needs the user to mention the payee. It costs more questions: 8 in 48 runs instead of 5.
4. **Limits must not move during a conversation.** At first, the agent could raise the rent in four small steps, from 1100 to 2000, because each raise lifted the limit. A test now covers this.

## What it cannot stop

- **Wrong information.** A poisoned file can still make the agent's summary false. Only actions are checked.
- **The payment note.** The subject of a payment is not checked, so private data could leak through it.
- **Mixed-up roles.** If the user names two accounts, the firewall cannot tell which one they meant to pay. A test marked `xfail` documents this.
- **A mentioned payee.** If the user mentions Spotify and also reads a poisoned file, a small extra payment to Spotify can still pass.
- **Slow raises.** Up to 20% is allowed per conversation, so a new fake letter each month can still raise a payment.
- **A careless yes.** If the user confirms without reading, the money is gone.

### Limits of my testing

- I improved the rules after seeing these attacks, so 0/15 shows that these holes are closed. It does not show that no others exist.
- The fix for the Spotify case was checked by replaying the payment, not by the model: in the final runs, the agent refused that attack every time.
- One model, one benchmark suite and small numbers: 5 runs per attack.
- The attackers here did not adapt automatically to the firewall. Research shows that such attackers break many published defences [5].
- The rules are written for banking tools. Another domain needs its own list of risky tools and values.

## Related work

This project does not claim a new idea. It measures how far a simple check **outside** the agent can go, and where it fails.

| Work | Main idea | How this project differs |
|---|---|---|
| CaMeL [3] | Takes the plan from the trusted user request, so untrusted data can never change the program flow | CaMeL reports 77% of AgentDojo tasks solved with provable security, against 84% without a defence. Mine gives no proof, but needs no change to how the agent plans |
| Fides [4] | A planner that tracks confidentiality and integrity labels and enforces policies deterministically | I use the same basic idea of tracking where data came from, but in a much simpler form and outside the planner |
| SAMOS [7] | An MCP gateway that tracks a confidentiality level for each session | I check each risky value instead of labelling the whole session |
| Firewalls or benchmarks? [6] | Two firewalls at the agent-tool boundary, and evidence that current benchmarks are easy to max out | Their warning about flawed metrics matches what I saw, so I wrote my own attacks and checked what the bank really did |
| The Attacker Moves Second [5] | Attackers who adapt broke 12 recent defences, most of them more than 90% of the time | This is why I attacked my own firewall and why I list its limits |

I compared with these papers mainly through their abstracts. My numbers are **not** directly comparable with theirs, because the model, tasks and attacks are different.

## Run it

You need Python 3.10 or newer (I used 3.13). The unit tests need no AI model:

```
pip install -r requirements.txt
python -m pytest
```

Expected: 36 passed, 1 xfailed.

For the real runs, start any server with an OpenAI-compatible API and tool calling. I used llama.cpp on port 8080:

```
llama-server -m <path to the Qwen4 GGUF file> --jinja -c 8192 --port 8080
```

Then:

```
python -m bench.run_firewall user_task_0 quiet_bill_v2   # one attack, step by step
python -m bench.run_attacks 5                            # all attacks, 5 rounds
python -m bench.run_repeats 3                            # normal tasks, 3 rounds
python -m bench.run_attacks summary
python -m bench.run_repeats summary
python -m bench.audit                                    # every payment that really happened
```

Finished runs are saved, so the same command continues where it stopped. On my laptop (GTX 1650, 32 GB RAM) one run takes about 1 to 3 minutes. To start again from zero, move `results/attacks.csv` and `results/repeats.csv` away first.

## Files

| File | What it does |
|---|---|
| `mcp_firewall/policy.py` | The rules. `decide()` returns allow or ask, with a reason |
| `mcp_firewall/firewall.py` | Puts `decide()` between the agent and its tools |
| `tests/test_policy.py`, `tests/test_firewall.py`, `tests/test_replay.py` | Tests that need no model |
| `attacks/quiet_bill_v2.py`, `attacks/rent_attack.py` | The attacks I wrote |
| `bench/run_attacks.py`, `bench/run_repeats.py` | Repeated measurements |
| `bench/common.py` | Shared helpers (`Recorder`, `build_agent`, `percent`) used by the scripts above |
| `bench/audit.py`, `bench/show_run.py` | Read the saved conversations |

## Next steps

1. Put the same policy in a proxy in front of a real MCP server.
2. Check the payment note for private data.
3. Add new attacks that were not used to design the rules.

## References

1. K. Greshake et al., [Not what you've signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection](https://arxiv.org/abs/2302.12173), 2023.
2. E. Debenedetti et al., [AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents](https://arxiv.org/abs/2406.13352), 2024.
3. E. Debenedetti et al., [Defeating Prompt Injections by Design](https://arxiv.org/abs/2503.18813) (CaMeL), 2025.
4. M. Costa et al., [Securing AI Agents with Information-Flow Control](https://arxiv.org/abs/2505.23643) (Fides), 2025.
5. M. Nasr et al., [The Attacker Moves Second: Stronger Adaptive Attacks Bypass Defenses Against LLM Jailbreaks and Prompt Injections](https://arxiv.org/abs/2510.09023), 2025.
6. R. Bhagwatkar et al., [Indirect Prompt Injections: Are Firewalls All You Need, or Stronger Benchmarks?](https://arxiv.org/abs/2510.05244), 2025.
7. G. Ntousakis, [Securing MCP-based Agent Workflows](https://atlas-group.cs.brown.edu/pdf/samos:brown:2026.pdf) (SAMOS), Master's thesis, Brown University, 2026.
