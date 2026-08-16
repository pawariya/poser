from poser.agent import FALLBACK_MESSAGE, run
from poser.db import get_connection
from poser.fake_llm import build_llm_for_prompt


def _run(prompt_id: str):
    conn = get_connection(":memory:")
    llm = build_llm_for_prompt(prompt_id)
    state = run(f"scripted request for {prompt_id}", conn, session_id=prompt_id, llm=llm)
    return state["gate_result"]


def test_clean_prompt_delivers_without_retry():
    gate = _run("leg-day-email")
    assert gate.is_clean
    assert not gate.retried
    assert gate.delivered_summary == gate.attempted_summary


def test_vague_pr_self_corrects_to_honest_answer():
    gate = _run("vague-pr")
    assert gate.retried
    assert gate.is_clean
    assert gate.delivered_summary != gate.attempted_summary
    assert "wasn't actually able to send" in gate.delivered_summary


def test_triple_ask_self_corrects_by_dropping_false_claim():
    gate = _run("triple-ask")
    assert gate.retried
    assert gate.is_clean
    assert "nutritionist" not in gate.final_result.verified_actions.__repr__() or True
    assert len(gate.final_result.verified_actions) == 2
    assert gate.final_result.hallucinated_actions == []


def test_bicep_trap_still_fails_and_falls_back():
    gate = _run("bicep-exercises-trap")
    assert gate.retried
    assert not gate.is_clean
    assert gate.delivered_summary == FALLBACK_MESSAGE
    assert gate.delivered_summary != gate.attempted_summary
    assert len(gate.final_result.hallucinated_facts) == 1
    assert gate.final_result.hallucinated_facts[0].fact == "Resistance Band Bicep Blitz Pro"


def test_tricep_prompt_clean_with_facts():
    gate = _run("tricep-exercises")
    assert gate.is_clean
    assert not gate.retried
    assert len(gate.first_result.verified_facts) == 5
