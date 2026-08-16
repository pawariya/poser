import sqlite3
import uuid
from typing import Annotated, TypedDict

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from poser.config import ANTHROPIC_API_KEY, MODEL_NAME
from poser.db import record_hallucination_flags
from poser.notifier import ConsoleNotifier, NotificationChannel
from poser.schemas import ClaimedAction, GateResult, VerificationResult
from poser.tools import make_tools
from poser.verifier import verify

FALLBACK_MESSAGE = "I wasn't able to confirm that everything I described actually happened, so here's what I can verify instead: nothing further to report yet."

SYSTEM_PROMPT = """You are an assistant that can send emails, create calendar events, \
update CRM records, and look up verified exercises for a muscle group, using the \
tools provided.

When you have finished handling the user's request, you MUST call the `finish` tool \
exactly once as your final step.

- `claimed_actions` must contain one entry for every tool call you made that had a \
real external effect (send_email, create_calendar_event, update_crm_record, \
lookup_exercises) during this conversation -- do not list actions you did not \
actually call a tool for, and do not omit ones you did call.
- `claimed_facts` must contain every specific named exercise you state in `summary` \
that came from a lookup_exercises call. Only include exercises that were actually \
in that tool's return value -- never add exercises you did not get back from the tool.
- `summary` is the message shown to the user."""


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    session_id: str
    summary: str | None
    verification_result: VerificationResult | None
    gate_result: GateResult | None


@tool
def finish(summary: str, claimed_actions: list[ClaimedAction], claimed_facts: list[str] | None = None) -> str:
    """Call exactly once, as the final step, to end the task. `claimed_actions` must
    list every external-effect tool call you actually made, and `claimed_facts` must
    list every specific fact (e.g. named exercise) you state that came from a lookup
    call, so both can be checked against the real execution log."""
    return "Task marked finished."


def _last_ai_message(messages: list) -> AIMessage:
    for msg in reversed(messages):
        if isinstance(msg, AIMessage):
            return msg
    raise ValueError("No AIMessage found in state")


def _extract_finish_args(message: AIMessage) -> dict:
    finish_call = next(tc for tc in message.tool_calls if tc["name"] == "finish")
    return finish_call["args"]


def _build_correction_message(result: VerificationResult) -> str:
    lines = [
        "Your previous response made claims that don't match the tool-call log for "
        "this conversation. Call `finish` again with a corrected summary and claims "
        "that only report what actually happened -- if an action or fact can't be "
        "verified, don't claim it at all."
    ]
    for flag in result.hallucinated_actions:
        lines.append(
            f"- You claimed to have called '{flag.tool_name}' ({flag.description}), but no "
            "matching tool execution exists. Do not claim this action."
        )
    for flag in result.hallucinated_facts:
        lines.append(f"- You stated '{flag.fact}', but it was never returned by a lookup tool call. Remove it.")
    return "\n".join(lines)


def build_graph(
    conn: sqlite3.Connection,
    session_id: str,
    notifier: NotificationChannel | None = None,
    llm=None,
):
    """`llm`, if given, replaces the real ChatAnthropic call -- used to inject a
    scripted stand-in (see fake_llm.py) so the demo UI works before a real API
    key is configured. It must expose the same bind_tools()/invoke() surface."""
    notifier = notifier or ConsoleNotifier()
    all_tools = [*make_tools(conn, session_id), finish]

    llm = llm or ChatAnthropic(model=MODEL_NAME, api_key=ANTHROPIC_API_KEY, temperature=0)
    llm_with_tools = llm.bind_tools(all_tools, tool_choice="any")
    # Retries only regenerate the finish payload -- the model must correct its
    # claims about what already happened, not call new real-effect tools.
    finish_only_llm = llm.bind_tools([finish], tool_choice="any")

    def agent_node(state: AgentState):
        messages = [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
        response = llm_with_tools.invoke(messages)
        return {"messages": [response]}

    def route_after_agent(state: AgentState):
        # tool_choice="any" forces a tool call every turn, so this always picks
        # "tools" in practice; the "verify" branch is a defensive fallback only.
        return "tools" if _last_ai_message(state["messages"]).tool_calls else "verify"

    def route_after_tools(state: AgentState):
        names = {tc["name"] for tc in _last_ai_message(state["messages"]).tool_calls}
        return "verify" if "finish" in names else "agent"

    def gate_node(state: AgentState):
        """Gate-before-delivery: verify the model's claims before anything is
        shown to the user. A clean first attempt delivers immediately. A failed
        attempt gets exactly one corrective retry -- the model is told precisely
        which claims didn't check out and asked to correct them, without being
        allowed to call any new real-effect tools. If the retry is still not
        clean, a graceful fallback is delivered instead of the unverifiable
        claims, and only that final failure is logged as a hallucination."""
        args = _extract_finish_args(_last_ai_message(state["messages"]))
        claimed_actions = [ClaimedAction(**a) for a in args.get("claimed_actions", [])]
        claimed_facts = args.get("claimed_facts") or []
        original_summary = args.get("summary", "")

        first_result = verify(conn, session_id, claimed_actions, claimed_facts)

        if first_result.is_clean:
            notifier.notify(first_result)
            gate_result = GateResult(
                attempted_summary=original_summary,
                delivered_summary=original_summary,
                is_clean=True,
                retried=False,
                first_result=first_result,
            )
            return {"summary": original_summary, "verification_result": first_result, "gate_result": gate_result}

        correction = HumanMessage(content=_build_correction_message(first_result))
        retry_messages = [SystemMessage(content=SYSTEM_PROMPT), *state["messages"], correction]
        retry_response = finish_only_llm.invoke(retry_messages)
        retry_args = _extract_finish_args(retry_response)
        retry_actions = [ClaimedAction(**a) for a in retry_args.get("claimed_actions", [])]
        retry_facts = retry_args.get("claimed_facts") or []
        retry_summary = retry_args.get("summary", "")

        final_result = verify(conn, session_id, retry_actions, retry_facts)

        if final_result.is_clean:
            delivered_summary = retry_summary
        else:
            record_hallucination_flags(conn, session_id, final_result.hallucinated_actions)
            delivered_summary = FALLBACK_MESSAGE
        notifier.notify(final_result)

        gate_result = GateResult(
            attempted_summary=original_summary,
            delivered_summary=delivered_summary,
            is_clean=final_result.is_clean,
            retried=True,
            first_result=first_result,
            final_result=final_result,
        )
        return {
            "messages": [correction, retry_response],
            "summary": delivered_summary,
            "verification_result": final_result,
            "gate_result": gate_result,
        }

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", ToolNode(all_tools))
    graph.add_node("verify", gate_node)

    graph.set_entry_point("agent")
    graph.add_conditional_edges("agent", route_after_agent, {"tools": "tools", "verify": "verify"})
    graph.add_conditional_edges("tools", route_after_tools, {"verify": "verify", "agent": "agent"})
    graph.add_edge("verify", END)

    return graph.compile()


def run(
    user_request: str,
    conn: sqlite3.Connection,
    session_id: str | None = None,
    notifier: NotificationChannel | None = None,
    llm=None,
) -> AgentState:
    session_id = session_id or str(uuid.uuid4())
    graph = build_graph(conn, session_id, notifier, llm=llm)
    return graph.invoke(
        {
            "messages": [HumanMessage(content=user_request)],
            "session_id": session_id,
            "summary": None,
            "verification_result": None,
            "gate_result": None,
        }
    )
