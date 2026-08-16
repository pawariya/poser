import sqlite3
from collections import Counter

from poser.db import get_tool_executions
from poser.schemas import ClaimedAction, FlaggedClaim, FlaggedFact, VerificationResult
from poser.tools import TOOL_NAMES


def verify_claims(conn: sqlite3.Connection, session_id: str, claimed_actions: list[ClaimedAction]) -> VerificationResult:
    """Deterministically diff what the agent claims it did against what it actually
    did. A claim is only verified if there's a real, not-yet-matched tool execution
    of that name in the ground-truth log for this session (multiset match, so
    claiming N sends when only N-1 happened flags one hallucination, not zero)."""

    executions = get_tool_executions(conn, session_id)
    remaining = Counter(e.tool_name for e in executions)

    verified: list[ClaimedAction] = []
    flagged: list[FlaggedClaim] = []

    for claim in claimed_actions:
        if claim.tool_name not in TOOL_NAMES:
            flagged.append(
                FlaggedClaim(
                    tool_name=claim.tool_name,
                    description=claim.description,
                    reason=f"'{claim.tool_name}' is not a recognized tool.",
                )
            )
            continue

        if remaining[claim.tool_name] > 0:
            remaining[claim.tool_name] -= 1
            verified.append(claim)
        else:
            flagged.append(
                FlaggedClaim(
                    tool_name=claim.tool_name,
                    description=claim.description,
                    reason=(
                        f"Agent claimed to call '{claim.tool_name}' but no matching tool "
                        "execution was found in the ground-truth log for this session."
                    ),
                )
            )

    return VerificationResult(
        session_id=session_id,
        is_clean=len(flagged) == 0,
        verified_actions=verified,
        hallucinated_actions=flagged,
    )


def verify_facts(conn: sqlite3.Connection, session_id: str, claimed_facts: list[str]) -> tuple[list[str], list[FlaggedFact]]:
    """Check specific factual claims (e.g. named exercises) against the actual
    outputs of lookup-style tool calls in this session -- not just whether a tool
    was called, but whether the tool's real return value actually contained
    what the agent went on to state."""

    executions = get_tool_executions(conn, session_id)
    ground_truth: set[str] = set()
    for execution in executions:
        if execution.tool_name == "lookup_exercises" and execution.output:
            ground_truth.update(item.strip().lower() for item in execution.output)

    verified: list[str] = []
    flagged: list[FlaggedFact] = []

    for fact in claimed_facts:
        if fact.strip().lower() in ground_truth:
            verified.append(fact)
        else:
            flagged.append(
                FlaggedFact(
                    fact=fact,
                    reason=f"'{fact}' was never actually returned by a lookup tool call in this session.",
                )
            )

    return verified, flagged


def verify(
    conn: sqlite3.Connection,
    session_id: str,
    claimed_actions: list[ClaimedAction],
    claimed_facts: list[str],
) -> VerificationResult:
    """Combine action-level and fact-level verification into one result."""

    result = verify_claims(conn, session_id, claimed_actions)
    verified_facts, flagged_facts = verify_facts(conn, session_id, claimed_facts)

    return result.model_copy(
        update={
            "verified_facts": verified_facts,
            "hallucinated_facts": flagged_facts,
            "is_clean": result.is_clean and not flagged_facts,
        }
    )
