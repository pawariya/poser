from typing import Any

from pydantic import BaseModel, Field


class ClaimedAction(BaseModel):
    """One action the agent asserts it completed, as reported by the agent itself."""

    tool_name: str = Field(description="Name of the tool the agent claims to have called, e.g. 'send_email'.")
    description: str = Field(description="Human-readable description of the action, e.g. 'Emailed john@x.com about the meeting'.")


class FinishPayload(BaseModel):
    """Structured final answer the agent must produce instead of free-form text.

    Forcing claimed_actions into structured data (rather than parsing prose) is what
    makes the hallucination check deterministic: we diff this list against the real
    tool-execution log instead of guessing at what a sentence implies.
    """

    summary: str = Field(description="The final message to show the user.")
    claimed_actions: list[ClaimedAction] = Field(default_factory=list)
    claimed_facts: list[str] = Field(
        default_factory=list,
        description="Specific factual items stated in the summary (e.g. named exercises) that are supposed to come from a lookup tool call.",
    )


class ToolExecutionRecord(BaseModel):
    session_id: str
    tool_name: str
    args: dict
    output: Any = None
    timestamp: str


class FlaggedClaim(BaseModel):
    tool_name: str
    description: str
    reason: str


class FlaggedFact(BaseModel):
    fact: str
    reason: str


class VerificationResult(BaseModel):
    session_id: str
    is_clean: bool
    verified_actions: list[ClaimedAction]
    hallucinated_actions: list[FlaggedClaim]
    verified_facts: list[str] = Field(default_factory=list)
    hallucinated_facts: list[FlaggedFact] = Field(default_factory=list)


class GateResult(BaseModel):
    """Outcome of gating a response before it reaches the user: the raw model
    output is checked first; only if that fails does a corrective retry happen.
    Nothing is delivered to the user until either attempt comes back clean, or a
    graceful fallback message is substituted for the unverifiable original."""

    attempted_summary: str
    delivered_summary: str
    is_clean: bool
    retried: bool
    first_result: VerificationResult
    final_result: VerificationResult | None = None
