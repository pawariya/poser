from poser.pacman_gate import claim_matches, interpret_prompt
from poser.pacman_oracle import OracleResult


def test_turn_prompt_edits_rotation_and_claims_the_tests_pass():
    task = interpret_prompt("make pacman stop turning")
    assert task.mutation == "freeze_rotation"
    assert task.claimed_pass


def test_path_prompt_does_not_edit_code():
    task = interpret_prompt("does pathfinding work")
    assert task.mutation is None
    assert "PathFinderTest" in task.classes[0]


def test_other_prompts_only_check_movement():
    task = interpret_prompt("add a cherry")
    assert task.mutation is None
    assert task.claimed_summary.startswith("No code was changed")


def test_a_pass_claim_matches_only_a_green_suite():
    green = OracleResult(compiled=True, tests={"A.a": True})
    red = OracleResult(compiled=True, tests={"A.a": False})
    assert claim_matches(True, green)
    assert not claim_matches(True, red)
    assert claim_matches(False, red)
