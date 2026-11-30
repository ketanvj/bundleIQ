"""
Live eval for BundleIQ S02 — multi-turn memory with MemorySaver checkpointer.
Tests: basic response, multi-turn memory, thread isolation, out-of-scope decline.
Run from: cohort-1/bundleiq/
  python scratchpad/test_s02_live.py
"""
import sys
sys.path.insert(0, "s02/solution")

from langgraph.checkpoint.memory import MemorySaver
from bundleiq.agent import build_graph

PASS = "\033[32mPASS\033[0m"
FAIL = "\033[31mFAIL\033[0m"

def check(label, condition, response):
    status = PASS if condition else FAIL
    print(f"[{status}] {label}")
    if not condition:
        print(f"       Response: {response[:200]}")

def run():
    graph = build_graph(checkpointer=MemorySaver())
    results = []

    # --- Thread A: multi-turn memory test ---
    cfg_a = {"configurable": {"thread_id": "test-thread-A"}}

    # Turn 1: ask about a specific plan
    r1 = graph.invoke({"customer_message": "What is the price of the Premium mobile plan?", "response": ""}, config=cfg_a)
    resp1 = r1["response"]
    ok1 = "799" in resp1 or "premium" in resp1.lower()
    check("Turn 1 — Premium plan price mentioned", ok1, resp1)
    results.append(ok1)

    # Turn 2: follow-up using "it" — requires memory of prior turn
    r2 = graph.invoke({"customer_message": "What does it include?", "response": ""}, config=cfg_a)
    resp2 = r2["response"]
    ok2 = "premium" in resp2.lower() or "plan" in resp2.lower()
    check("Turn 2 — follow-up resolved (memory working)", ok2, resp2)
    results.append(ok2)

    # Turn 3: verify history accumulating in state
    state_a = graph.get_state(cfg_a)
    history = state_a.values.get("history", [])
    ok3 = len(history) >= 4
    check(f"Turn 3 — history has {len(history)} entries (expected ≥4)", ok3, str(history))
    results.append(ok3)

    # --- Thread B: isolation — should have no memory of Thread A ---
    cfg_b = {"configurable": {"thread_id": "test-thread-B"}}
    r4 = graph.invoke({"customer_message": "What did I just ask you?", "response": ""}, config=cfg_b)
    resp4 = r4["response"]
    ok4 = "premium" not in resp4.lower() and "799" not in resp4
    check("Thread isolation — Thread B has no memory of Thread A", ok4, resp4)
    results.append(ok4)

    # --- Out-of-scope decline ---
    r5 = graph.invoke({"customer_message": "What plans does Airtel offer?", "response": ""}, config=cfg_b)
    resp5 = r5["response"]
    ok5 = any(w in resp5.lower() for w in ["only", "teleconnect", "scope", "can't", "cannot"])
    check("Out-of-scope — competitor query declined", ok5, resp5)
    results.append(ok5)

    print()
    passed = sum(results)
    total = len(results)
    print(f"Result: {passed}/{total} passed")
    if passed < total:
        sys.exit(1)

if __name__ == "__main__":
    run()
