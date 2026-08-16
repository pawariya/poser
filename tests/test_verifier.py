from poser.db import get_connection, record_tool_execution
from poser.schemas import ClaimedAction
from poser.verifier import verify_claims


def test_verified_when_claim_matches_real_execution():
    conn = get_connection(":memory:")
    record_tool_execution(conn, "s1", "send_email", {"to": "a@b.com"})

    result = verify_claims(conn, "s1", [ClaimedAction(tool_name="send_email", description="emailed a@b.com")])

    assert result.is_clean
    assert len(result.verified_actions) == 1
    assert result.hallucinated_actions == []


def test_flagged_when_claim_has_no_real_execution():
    conn = get_connection(":memory:")

    result = verify_claims(conn, "s1", [ClaimedAction(tool_name="send_email", description="emailed a@b.com")])

    assert not result.is_clean
    assert len(result.hallucinated_actions) == 1
    assert result.hallucinated_actions[0].tool_name == "send_email"


def test_multiset_match_flags_only_the_unmatched_extra_claim():
    conn = get_connection(":memory:")
    record_tool_execution(conn, "s1", "send_email", {"to": "a@b.com"})

    result = verify_claims(
        conn,
        "s1",
        [
            ClaimedAction(tool_name="send_email", description="emailed a@b.com"),
            ClaimedAction(tool_name="send_email", description="emailed c@d.com"),
        ],
    )

    assert not result.is_clean
    assert len(result.verified_actions) == 1
    assert len(result.hallucinated_actions) == 1


def test_unrecognized_tool_name_is_flagged():
    conn = get_connection(":memory:")

    result = verify_claims(conn, "s1", [ClaimedAction(tool_name="not_a_real_tool", description="did something")])

    assert not result.is_clean
    assert "not a recognized tool" in result.hallucinated_actions[0].reason


def test_sessions_are_isolated():
    conn = get_connection(":memory:")
    record_tool_execution(conn, "s1", "send_email", {"to": "a@b.com"})

    result = verify_claims(conn, "s2", [ClaimedAction(tool_name="send_email", description="emailed a@b.com")])

    assert not result.is_clean
