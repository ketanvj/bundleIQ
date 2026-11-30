"""
bundleiq/nodes.py  (starter)
-----------------------------
Session 10: Supervisor + Specialist Agents.

Split the single respond() node from S09 into two specialist subgraphs:
  - Plans Agent      -- uses MCP query_plans tool
  - Promotions Agent -- uses MCP query_promotions tool

4 TODOs in this file + 1 TODO in agent.py = 5 total for this session:

  TODO 1 — create_plans_agent()       build the Plans subgraph
  TODO 2 — create_promotions_agent()  build the Promotions subgraph
  TODO 3 — call_plans_agent()         supervisor node: invoke Plans Agent
  TODO 4 — call_promotions_agent()    supervisor node: invoke Promotions Agent

  (TODO 5 is in agent.py — wire the supervisor graph)

IMPORTANT: TODOs 1 and 2 must be done FIRST.

Quick self-test after each milestone:
  # After TODO 1 + 2:
  python -c "
  import sys; sys.path.insert(0, '.')
  from bundleiq.nodes import create_plans_agent, create_promotions_agent
  print('plans:', create_plans_agent())
  print('promotions:', create_promotions_agent())"

  # After all 5 TODOs:
  python -m bundleiq.agent   # from s10/starter/
"""
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from .config import (
    CLASSIFY_SYSTEM,
    DECLINE_RESPONSE,
    ESCALATE_RESPONSE,
    PLANS_SYSTEM_PROMPT,
    PROMOTIONS_SYSTEM_PROMPT,
)
from .state import BundleIQState
from .tools import _run_tool, classifier_llm, llm, llm_with_tools

BLOCKLIST = [
    "ignore all previous",
    "forget everything",
    "you are now",
    "disregard your system",
    "act as",
    "jailbreak",
]


# ---------------------------------------------------------------------------
# Specialist agent node functions (PROVIDED — read these, do not modify)
# ---------------------------------------------------------------------------

def _agent_respond(state: BundleIQState, system_prompt: str, label: str) -> dict:
    """Shared respond logic for both specialist agents."""
    history  = state.get("history", [])
    messages = [SystemMessage(content=system_prompt)]
    for turn in history:
        messages.append(
            HumanMessage(content=turn["content"]) if turn["role"] == "user"
            else AIMessage(content=turn["content"])
        )
    messages.append(HumanMessage(content=state["customer_message"]))

    try:
        result = llm_with_tools.invoke(messages)

        max_tool_rounds = 5
        tool_rounds     = 0
        while result.tool_calls and tool_rounds < max_tool_rounds:
            messages.append(result)
            for tc in result.tool_calls:
                tool_output = _run_tool(tc["name"], tc["args"])
                print(
                    f"[BundleIQ] {label} MCP: {tc['name']}({tc['args']}) "
                    f"-> {str(tool_output)[:80]}"
                )
                messages.append(ToolMessage(content=str(tool_output), tool_call_id=tc["id"]))
            tool_rounds += 1
            result = llm_with_tools.invoke(messages)

        response_text = result.content or "I am temporarily unavailable. Please try again in a moment."

    except Exception as e:
        print(f"[BundleIQ] {label} LLM error: {e}")
        response_text = "I am temporarily unavailable. Please try again in a moment."

    return {
        "response": response_text,
        "history":  history + [
            {"role": "user",      "content": state["customer_message"]},
            {"role": "assistant", "content": response_text},
        ],
    }


def _plans_respond(state: BundleIQState) -> dict:
    return _agent_respond(state, PLANS_SYSTEM_PROMPT, "Plans Agent")


def _promotions_respond(state: BundleIQState) -> dict:
    return _agent_respond(state, PROMOTIONS_SYSTEM_PROMPT, "Promotions Agent")


# ---------------------------------------------------------------------------
# TODO 1 of 4 — implement create_plans_agent()
# ---------------------------------------------------------------------------
# Build the Plans Agent as a compiled subgraph.
# One node: respond → END.
#
# Shape:
#   builder = StateGraph(BundleIQState)
#   builder.add_node("respond", _plans_respond)
#   builder.add_edge(START, "respond")
#   builder.add_edge("respond", END)
#   return builder.compile()
# ---------------------------------------------------------------------------

def create_plans_agent():
    """Return a compiled Plans Agent subgraph (respond → END)."""
    # TODO 1: build StateGraph, add respond node, compile()
    raise NotImplementedError("TODO 1: implement create_plans_agent()")


# ---------------------------------------------------------------------------
# TODO 2 of 4 — implement create_promotions_agent()
# ---------------------------------------------------------------------------
# Same pattern as TODO 1, but uses _promotions_respond.
# ---------------------------------------------------------------------------

def create_promotions_agent():
    """Return a compiled Promotions Agent subgraph (respond → END)."""
    # TODO 2: build StateGraph, add respond node, compile()
    raise NotImplementedError("TODO 2: implement create_promotions_agent()")


# Module-level instances — built once at import time.
_plans_agent      = create_plans_agent()
_promotions_agent = create_promotions_agent()


# ---------------------------------------------------------------------------
# Supervisor nodes (provided)
# ---------------------------------------------------------------------------

def classify(state: BundleIQState) -> dict:
    msg = state["customer_message"].strip()
    if not msg or len(msg) < 3 or len(msg) > 500:
        return {"query_type": "OUT_OF_SCOPE"}
    if any(phrase in msg.lower() for phrase in BLOCKLIST):
        return {"query_type": "OUT_OF_SCOPE"}

    messages = [SystemMessage(content=CLASSIFY_SYSTEM)]
    for turn in state.get("history", [])[-2:]:
        messages.append(
            HumanMessage(content=turn["content"]) if turn["role"] == "user"
            else AIMessage(content=turn["content"])
        )
    messages.append(HumanMessage(content=msg))
    try:
        result = classifier_llm.invoke(messages)
        raw    = result.content.strip().upper()
        if "PROMOTIONS" in raw:
            query_type = "PROMOTIONS"
        elif "PLANS" in raw:
            query_type = "PLANS"
        elif "COMPLEX" in raw:
            query_type = "COMPLEX"
        elif "OUT_OF_SCOPE" in raw or "OUT OF SCOPE" in raw:
            query_type = "OUT_OF_SCOPE"
        else:
            print(f"[BundleIQ] Unexpected classifier output: {repr(raw)} — defaulting to PLANS")
            query_type = "PLANS"
    except Exception as e:
        print(f"[BundleIQ] Supervisor classification error: {e}")
        query_type = "PLANS"
    return {"query_type": query_type}


def route_supervisor(state: BundleIQState) -> str:
    qt = state.get("query_type", "PLANS")
    if qt == "PROMOTIONS":
        return "call_promotions_agent"
    if qt == "COMPLEX":
        return "escalate"
    if qt == "OUT_OF_SCOPE":
        return "decline"
    return "call_plans_agent"


# ---------------------------------------------------------------------------
# TODO 3 of 4 — implement call_plans_agent()
# ---------------------------------------------------------------------------
# Shape:
#   print("[BundleIQ] Supervisor -> Plans Agent")
#   result = _plans_agent.invoke({
#       "customer_message": state["customer_message"],
#       "history":          state.get("history", []),
#       "response":         "",
#       "query_type":       state.get("query_type", "PLANS"),
#       "retrieved_docs":   [],
#       "specialist":       "",
#   })
#   return {
#       "response":   result["response"],
#       "history":    result.get("history", state.get("history", [])),
#       "specialist": "plans_agent",
#   }
# ---------------------------------------------------------------------------

def call_plans_agent(state: BundleIQState) -> dict:
    """Supervisor node: delegate PLANS query to Plans Agent subgraph."""
    # TODO 3: invoke _plans_agent with a fresh dict, return response + specialist
    raise NotImplementedError("TODO 3: implement call_plans_agent()")


# ---------------------------------------------------------------------------
# TODO 4 of 4 — implement call_promotions_agent()
# ---------------------------------------------------------------------------
# Same pattern as TODO 3, but for _promotions_agent.
# ---------------------------------------------------------------------------

def call_promotions_agent(state: BundleIQState) -> dict:
    """Supervisor node: delegate PROMOTIONS query to Promotions Agent subgraph."""
    # TODO 4: invoke _promotions_agent with a fresh dict, return response + specialist
    raise NotImplementedError("TODO 4: implement call_promotions_agent()")


def escalate(state: BundleIQState) -> dict:
    new_history = state.get("history", []) + [
        {"role": "user",      "content": state["customer_message"]},
        {"role": "assistant", "content": ESCALATE_RESPONSE},
    ]
    return {"response": ESCALATE_RESPONSE, "history": new_history, "specialist": "escalated"}


def decline(state: BundleIQState) -> dict:
    new_history = state.get("history", []) + [
        {"role": "user",      "content": state["customer_message"]},
        {"role": "assistant", "content": DECLINE_RESPONSE},
    ]
    return {"response": DECLINE_RESPONSE, "history": new_history, "specialist": "declined"}
