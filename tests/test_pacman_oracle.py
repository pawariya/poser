from pathlib import Path

import pytest

from poser.db import get_connection
from poser.pacman_gate import run_change
from poser.pacman_oracle import DEFAULT_PACMAN_ROOT, JAVA_HOME, run_oracle, MOVEMENT_CLASSES


pytestmark = pytest.mark.skipif(
    not Path(JAVA_HOME, "bin", "javac").exists() or not DEFAULT_PACMAN_ROOT.exists(),
    reason="JDK or the local Pacman project is missing",
)


def test_unmodified_movement_tests_pass():
    oracle = run_oracle(MOVEMENT_CLASSES)
    assert oracle.compiled
    assert oracle.passed
    assert oracle.tests


def test_freezing_rotation_is_caught_and_not_delivered_as_success():
    conn = get_connection(":memory:")
    gate = run_change("make pacman stop turning", conn)
    assert gate.retried
    assert not gate.first_claim_correct
    assert "testMoveAgentUp" in " ".join(gate.failures)
    assert "still pass" not in gate.delivered_summary
    assert "testMoveAgentUp" in gate.delivered_summary
