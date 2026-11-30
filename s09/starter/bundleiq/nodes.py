"""
bundleiq/nodes.py  (starter)
-----------------------------
Session 9: add TRAI compliance checking.

New this session:  check_compliance node — the only node you need to implement.
Everything else (classify, retrieve_docs, respond, escalate, decline,
route_query) is carried forward from Session 8 unchanged.

Three TODOs — all inside check_compliance and its helpers:

  TODO 1 — _normalize_for_check()       Unicode normalisation + dash variants
  TODO 2 — _check_compliance()          banned-phrase check + price hallucination check
  TODO 3 — check_compliance node        read draft, call _check_compliance, update state

Quick self-test (run from s09/starter/):
  python -c "
  import sys; sys.path.insert(0, '.')
  from bundleiq.nodes import _normalize_for_check, _check_compliance
  # 1. Banned phrase test
  ok, reason = _check_compliance('Our network has 100% coverage everywhere.')
  assert not ok and '100% coverage' in reason, f'Expected banned-phrase fail, got: {ok}, {reason}'
  # 2. PASS test (no banned phrase, no price)
  ok, reason = _check_compliance('Our Classic plan offers 30GB data per month.')
  assert ok, f'Expected PASS, got: {ok}, {reason}'
  print('All self-tests PASS')
  "
  Expected initially: NotImplementedError
  After all three TODOs: 'All self-tests PASS'
"""
import re
import sqlite3
import unicodedata

from langchain_chroma import Chroma
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_huggingface import HuggingFaceEmbeddings
from langsmith import traceable

from .config import (
    BUNDLEIQ_BANNED_PHRASES,
    CLASSIFY_SYSTEM,
    DB_PATH,
    DECLINE_RESPONSE,
    EMBED_MODEL,
    ESCALATE_RESPONSE,
    RETRIEVAL_K,
    RETRIEVAL_SCORE_THRESHOLD,
    SAFE_COMPLIANCE_RESPONSE,
    SYSTEM_PROMPT,
    VECTORSTORE_DIR,
)
from .state import BundleIQState
from .tools import _run_tool, classifier_llm, llm, llm_with_tools

vectorstore = None

BLOCKLIST = [
    "ignore all previous",
    "forget everything",
    "you are now",
    "disregard your system",
    "act as",
    "jailbreak",
]

_BANNED_PATTERN: re.Pattern = re.compile(
    "|".join(re.escape(p) for p in BUNDLEIQ_BANNED_PHRASES),
    re.IGNORECASE,
)


def _init_vectorstore() -> None:
    global vectorstore
    if vectorstore is not None:
        return
    try:
        embeddings  = HuggingFaceEmbeddings(model_name=EMBED_MODEL)
        vectorstore = Chroma(
            persist_directory=str(VECTORSTORE_DIR),
            embedding_function=embeddings,
        )
    except Exception as e:
        print(f"[BundleIQ] Could not load vectorstore: {e}")
        print("  Run 'python data/ingest.py' to create it.")


def _load_valid_prices() -> set:
    # Reads SQLite directly — compliance needs ints, not formatted strings.
    try:
        conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        mob_prices   = {row[0] for row in conn.execute("SELECT price FROM mobile_plans").fetchall()}
        bb_prices    = {row[0] for row in conn.execute("SELECT monthly_price FROM broadband_plans").fetchall()}
        dev_prices   = {row[0] for row in conn.execute("SELECT price FROM devices").fetchall()}
        bndl_prices  = {row[0] for row in conn.execute("SELECT bundle_price FROM bundles").fetchall()}
        promo_values = set()
        for row in conn.execute("SELECT discount_value FROM promotions").fetchall():
            try:
                promo_values.add(int(row[0]))
            except (ValueError, TypeError):
                pass
        conn.close()
        return mob_prices | bb_prices | dev_prices | bndl_prices | promo_values
    except Exception:
        return set()


def _extract_prices(text: str) -> list:
    matches = re.findall(r"(?:Rs\.|₹)\s*(\d+(?:,\d+)*)", text, re.IGNORECASE)
    result = []
    for m in matches:
        try:
            result.append(int(m.replace(",", "")))
        except ValueError:
            pass
    return result


# ---------------------------------------------------------------------------
# TODO 1 of 3 — implement _normalize_for_check()
# ---------------------------------------------------------------------------
# LLMs often output Unicode punctuation that looks like ASCII but breaks
# substring matching. This function:
#   1. Applies NFKC normalisation (unicodedata.normalize("NFKC", text))
#   2. Replaces all Unicode hyphen/dash variants with an ASCII hyphen
#      so "risk‑free" (U+2011) matches "risk-free" (U+002D).
#      Variants to replace: ‐‑‒–—―−
#   3. Returns the lowercased result.
#
# Shape:
#   def _normalize_for_check(text: str) -> str:
#       text = unicodedata.normalize("NFKC", text)
#       for ch in "‐‑‒–—―−":
#           text = text.replace(ch, "-")
#       return text.lower()
# ---------------------------------------------------------------------------

def _normalize_for_check(text: str) -> str:
    """NFKC-normalise, convert Unicode hyphens to ASCII, lowercase."""
    # TODO 1: apply NFKC normalisation, replace Unicode hyphen variants, lowercase
    raise NotImplementedError("TODO 1: implement _normalize_for_check()")


# ---------------------------------------------------------------------------
# TODO 2 of 3 — implement _check_compliance()
# ---------------------------------------------------------------------------
# Check whether a draft response passes TRAI compliance rules.
# Returns a tuple: (passed: bool, reason: str)
#
# Two checks in order:
#
# A. Banned-phrase check:
#    normalized = _normalize_for_check(draft)
#    match = _BANNED_PATTERN.search(normalized)
#    if match:
#        return False, f"banned phrase: '{match.group()}'"
#
# B. Price hallucination check (uses original draft — Rs./₹ are ASCII):
#    mentioned_prices = _extract_prices(draft)
#    if mentioned_prices:
#        valid_prices = _load_valid_prices()
#        if valid_prices:
#            for price in mentioned_prices:
#                if price not in valid_prices:
#                    return False, f"incorrect price: Rs. {price} not in product catalogue"
#
# Return True, "PASS" if both checks pass.
# ---------------------------------------------------------------------------

@traceable(name="trai_compliance_check")
def _check_compliance(draft: str) -> tuple:
    """Return (True, 'PASS') or (False, reason) for the given draft."""
    # TODO 2: normalize, check banned phrases, check prices
    raise NotImplementedError("TODO 2: implement _check_compliance()")


# ---------------------------------------------------------------------------
# TODO 3 of 3 — implement check_compliance node
# ---------------------------------------------------------------------------
# This is the new node in the Session 9 graph (between respond and END).
#
# Steps:
#   1. Read the draft from state["response"].
#   2. Call _check_compliance(draft) → (passed, reason).
#   3a. If NOT passed:
#         print(f"[BundleIQ] Compliance FAIL: {reason}")
#         return {
#             "response":          SAFE_COMPLIANCE_RESPONSE,
#             "compliance_status": f"FAIL: {reason}",
#         }
#   3b. If passed:
#         print("[BundleIQ] Compliance PASS")
#         return {"compliance_status": "PASS"}
# ---------------------------------------------------------------------------

def check_compliance(state: BundleIQState) -> dict:
    """Check TRAI compliance rules. Replace response if any rule is violated."""
    # TODO 3: read state["response"], call _check_compliance, return updated state
    raise NotImplementedError("TODO 3: implement check_compliance()")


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
        if "COMPLEX" in raw:
            query_type = "COMPLEX"
        elif "OUT_OF_SCOPE" in raw or "OUT OF SCOPE" in raw:
            query_type = "OUT_OF_SCOPE"
        elif "SIMPLE" in raw:
            query_type = "SIMPLE"
        else:
            print(f"[BundleIQ] Unexpected classifier output: {repr(raw)} — defaulting to SIMPLE")
            query_type = "SIMPLE"
    except Exception as e:
        print(f"[BundleIQ] Classification error: {e}")
        query_type = "SIMPLE"
    return {"query_type": query_type}


def retrieve_docs(state: BundleIQState) -> dict:
    _init_vectorstore()
    if vectorstore is None:
        return {"retrieved_docs": []}
    try:
        history = state.get("history", [])
        last_user = next(
            (t["content"] for t in reversed(history) if t["role"] == "user"), ""
        )
        search_query = (
            f"{last_user} {state['customer_message']}".strip()
            if last_user and last_user != state["customer_message"]
            else state["customer_message"]
        )
        results   = vectorstore.similarity_search_with_relevance_scores(
            search_query, k=RETRIEVAL_K
        )
        retrieved = []
        for doc, score in results:
            if score >= RETRIEVAL_SCORE_THRESHOLD:
                retrieved.append(
                    f"[{doc.metadata.get('source', 'unknown')}]\n{doc.page_content}"
                )
            else:
                print(
                    f"[BundleIQ] Chunk skipped (score {score:.2f} < {RETRIEVAL_SCORE_THRESHOLD}): "
                    f"{doc.metadata.get('source', 'unknown')}"
                )
        print(f"[BundleIQ] Retrieval: {len(results)} candidates, {len(retrieved)} passed threshold.")
    except Exception as e:
        print(f"[BundleIQ] Retrieval error: {e}")
        retrieved = []
    return {"retrieved_docs": retrieved}


def respond(state: BundleIQState) -> dict:
    history   = state.get("history", [])
    retrieved = state.get("retrieved_docs", [])

    if retrieved:
        context_block  = "\n\n".join(f"<policy_chunk>\n{chunk}\n</policy_chunk>" for chunk in retrieved)
        system_content = (
            SYSTEM_PROMPT
            + f"\n\n<retrieved_documents>\n{context_block}\n</retrieved_documents>"
        )
    else:
        system_content = SYSTEM_PROMPT

    messages = [SystemMessage(content=system_content)]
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
                    f"[BundleIQ] MCP tool: {tc['name']}({tc['args']}) "
                    f"-> {str(tool_output)[:80]}"
                )
                messages.append(ToolMessage(content=str(tool_output), tool_call_id=tc["id"]))
            tool_rounds += 1
            result = llm_with_tools.invoke(messages)

        response_text = result.content or "I am temporarily unavailable. Please try again in a moment."

    except Exception as e:
        print(f"[BundleIQ] LLM error: {e}")
        response_text = "I am temporarily unavailable. Please try again in a moment."

    new_history = history + [
        {"role": "user",      "content": state["customer_message"]},
        {"role": "assistant", "content": response_text},
    ]
    return {"response": response_text, "history": new_history}


def escalate(state: BundleIQState) -> dict:
    new_history = state.get("history", []) + [
        {"role": "user",      "content": state["customer_message"]},
        {"role": "assistant", "content": ESCALATE_RESPONSE},
    ]
    return {"response": ESCALATE_RESPONSE, "history": new_history}


def decline(state: BundleIQState) -> dict:
    new_history = state.get("history", []) + [
        {"role": "user",      "content": state["customer_message"]},
        {"role": "assistant", "content": DECLINE_RESPONSE},
    ]
    return {"response": DECLINE_RESPONSE, "history": new_history}


def route_query(state: BundleIQState) -> str:
    qt = state.get("query_type", "SIMPLE")
    if qt == "COMPLEX":
        return "escalate"
    if qt == "OUT_OF_SCOPE":
        return "decline"
    return "retrieve_docs"
