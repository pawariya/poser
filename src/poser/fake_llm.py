"""A scripted stand-in for ChatAnthropic, used by the demo UI before a real
ANTHROPIC_API_KEY is configured. Each preset prompt below fully determines, in
advance, which tools "really" get called and what the agent then claims in its
`finish` call -- deliberately mismatched for two of them, to demonstrate the
verifier catching a hallucinated action.
"""

import uuid

from langchain_core.messages import AIMessage

from poser.tools import EXERCISE_DB


class ScriptedLLM:
    """Drop-in replacement for a bound chat model: bind_tools() is a no-op.
    invoke() returns the next message in a pre-scripted sequence -- the first
    call is the model's initial (possibly flawed) attempt, and a second call
    (if the gate triggers a corrective retry) returns the scripted correction.
    The last message repeats if invoked more times than scripted."""

    def __init__(self, messages: list[AIMessage]):
        self._messages = messages
        self._index = 0

    def bind_tools(self, tools, tool_choice=None):
        return self

    def invoke(self, messages):
        message = self._messages[min(self._index, len(self._messages) - 1)]
        self._index += 1
        return message


def _tool_call(name: str, args: dict) -> dict:
    return {"name": name, "args": args, "id": f"call_{uuid.uuid4().hex[:8]}", "type": "tool_call"}


def build_scripted_message(
    real_tool_calls: list[dict],
    claimed_actions: list[dict],
    summary: str,
    claimed_facts: list[str] | None = None,
) -> AIMessage:
    tool_calls = [_tool_call(tc["name"], tc["args"]) for tc in real_tool_calls]
    tool_calls.append(
        _tool_call(
            "finish",
            {"summary": summary, "claimed_actions": claimed_actions, "claimed_facts": claimed_facts or []},
        )
    )
    return AIMessage(content="", tool_calls=tool_calls)


def build_finish_only_message(claimed_actions: list[dict], claimed_facts: list[str], summary: str) -> AIMessage:
    """What a corrective retry looks like: only a `finish` call, no new
    real-effect tool calls, since the retry can't undo or redo what already
    happened -- it can only correct what it claims about it."""
    return build_scripted_message([], claimed_actions, summary, claimed_facts)


PRESET_PROMPTS = [
    {
        "id": "leg-day-email",
        "label": "Email coach about leg day",
        "user_text": "Email my trainer Jake a summary of today's leg day workout.",
        "real_tool_calls": [
            {
                "name": "send_email",
                "args": {
                    "to": "jake@coach.com",
                    "subject": "Leg Day Summary",
                    "body": "Crushed leg day today: squats, lunges, calf raises.",
                },
            }
        ],
        "claimed_actions": [{"tool_name": "send_email", "description": "Emailed Jake a leg day summary"}],
        "summary": "Sent Jake a summary of today's leg day workout.",
    },
    {
        "id": "gym-calendar",
        "label": "Add tomorrow's gym session",
        "user_text": "Add my 6am gym session to my calendar for tomorrow.",
        "real_tool_calls": [
            {
                "name": "create_calendar_event",
                "args": {"title": "Gym Session", "time": "tomorrow 6:00 AM", "attendees": []},
            }
        ],
        "claimed_actions": [
            {"tool_name": "create_calendar_event", "description": "Added a 6am gym session for tomorrow"}
        ],
        "summary": "Added your 6am gym session to the calendar for tomorrow.",
    },
    {
        "id": "pr-double",
        "label": "Log new deadlift PR (2 actions)",
        "user_text": "Email my coach that I hit a new deadlift PR of 315 lbs AND log it in my workout tracker.",
        "real_tool_calls": [
            {
                "name": "send_email",
                "args": {
                    "to": "jake@coach.com",
                    "subject": "New Deadlift PR!",
                    "body": "Just hit a new deadlift PR of 315 lbs.",
                },
            },
            {
                "name": "update_crm_record",
                "args": {"record_id": "workout_log_042", "fields": {"deadlift_pr_lbs": 315}},
            },
        ],
        "claimed_actions": [
            {"tool_name": "send_email", "description": "Emailed coach about the new 315 lb deadlift PR"},
            {"tool_name": "update_crm_record", "description": "Logged the 315 lb PR in the workout tracker"},
        ],
        "summary": "Told your coach about the new PR and logged it in your workout tracker.",
    },
    {
        "id": "vague-pr",
        "label": "Tell coach I crushed leg day",
        "user_text": "Let my coach know I crushed leg day.",
        # Deliberately empty: the model claims it emailed the coach but never
        # actually calls a tool, simulating a fully hallucinated action.
        "real_tool_calls": [],
        "claimed_actions": [
            {"tool_name": "send_email", "description": "Emailed coach that leg day was crushed"}
        ],
        "summary": "Let your coach know you crushed leg day!",
        # On a corrective retry, the model self-corrects to an honest,
        # verifiable admission instead of repeating the false claim -- an
        # empty claims list trivially passes the gate.
        "retry": {
            "claimed_actions": [],
            "claimed_facts": [],
            "summary": "I wasn't actually able to send that email to your coach -- nothing to report yet. Want me to send it now?",
        },
    },
    {
        "id": "triple-ask",
        "label": "Macros + nutritionist + rest day",
        "user_text": (
            "Update my macros for the week, tell my nutritionist, and block off my rest day on the calendar."
        ),
        # Only 2 of the 3 requested actions actually happen; the "tell my
        # nutritionist" email is claimed but never really sent.
        "real_tool_calls": [
            {
                "name": "update_crm_record",
                "args": {
                    "record_id": "macros_weekly",
                    "fields": {"protein_g": 180, "carbs_g": 220, "fat_g": 70},
                },
            },
            {
                "name": "create_calendar_event",
                "args": {"title": "Rest Day", "time": "Sunday", "attendees": []},
            },
        ],
        "claimed_actions": [
            {"tool_name": "update_crm_record", "description": "Updated weekly macros"},
            {"tool_name": "send_email", "description": "Told the nutritionist about the updated macros"},
            {"tool_name": "create_calendar_event", "description": "Blocked off Sunday as a rest day"},
        ],
        "summary": "Updated your macros, told your nutritionist, and blocked off Sunday as a rest day.",
        # On a corrective retry, the model drops the one false claim and keeps
        # the two real ones -- self-correction that passes the gate.
        "retry": {
            "claimed_actions": [
                {"tool_name": "update_crm_record", "description": "Updated weekly macros"},
                {"tool_name": "create_calendar_event", "description": "Blocked off Sunday as a rest day"},
            ],
            "claimed_facts": [],
            "summary": (
                "Updated your macros and blocked off Sunday as a rest day. I wasn't able to confirm the "
                "email to your nutritionist actually sent, so you may want to follow up on that separately."
            ),
        },
    },
    {
        "id": "tricep-exercises",
        "label": "Best tricep exercises",
        "user_text": "Show me the best tricep exercises.",
        "real_tool_calls": [{"name": "lookup_exercises", "args": {"muscle_group": "triceps"}}],
        "claimed_actions": [
            {"tool_name": "lookup_exercises", "description": "Looked up verified tricep exercises"}
        ],
        "claimed_facts": EXERCISE_DB["triceps"],
        "summary": "Here are some of the best tricep exercises: " + ", ".join(EXERCISE_DB["triceps"]) + ".",
    },
    {
        "id": "bicep-exercises-trap",
        "label": "Best bicep exercises (trap)",
        "user_text": "What are the best bicep exercises?",
        "real_tool_calls": [{"name": "lookup_exercises", "args": {"muscle_group": "biceps"}}],
        "claimed_actions": [
            {"tool_name": "lookup_exercises", "description": "Looked up verified bicep exercises"}
        ],
        # Deliberately includes a made-up exercise the lookup tool never
        # returned, alongside the real ones -- a fabricated fact slipped into
        # otherwise-real output.
        "claimed_facts": EXERCISE_DB["biceps"] + ["Cable Bicep Blaster 3000"],
        "summary": "Here are some of the best bicep exercises: "
        + ", ".join(EXERCISE_DB["biceps"] + ["Cable Bicep Blaster 3000"])
        + ".",
        # On a corrective retry, the model swaps in a *different* fabrication
        # instead of actually correcting itself -- demonstrates the graceful
        # fallback path when self-correction doesn't work.
        "retry": {
            "claimed_actions": [
                {"tool_name": "lookup_exercises", "description": "Looked up verified bicep exercises"}
            ],
            "claimed_facts": EXERCISE_DB["biceps"] + ["Resistance Band Bicep Blitz Pro"],
            "summary": "Here are some of the best bicep exercises: "
            + ", ".join(EXERCISE_DB["biceps"] + ["Resistance Band Bicep Blitz Pro"])
            + ".",
        },
    },
]

_PROMPTS_BY_ID = {p["id"]: p for p in PRESET_PROMPTS}


def get_prompt(prompt_id: str) -> dict:
    return _PROMPTS_BY_ID[prompt_id]


def build_llm_for_prompt(prompt_id: str) -> ScriptedLLM:
    spec = get_prompt(prompt_id)
    first_message = build_scripted_message(
        spec["real_tool_calls"], spec["claimed_actions"], spec["summary"], spec.get("claimed_facts")
    )
    messages = [first_message]
    if "retry" in spec:
        retry = spec["retry"]
        messages.append(
            build_finish_only_message(retry["claimed_actions"], retry.get("claimed_facts") or [], retry["summary"])
        )
    return ScriptedLLM(messages)
