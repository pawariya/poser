"""Gate a claimed Pacman edit against the JUnit log.

The first claim is what an unchecked agent would tell the user. If the tests
disagree, that sentence is withheld and one corrected sentence is delivered
from the actual failures. A new behavior is never marked proven just because
some older test still passes.
"""

import sqlite3
from dataclasses import dataclass

from poser.db import pacman_trial_counts, record_pacman_trial
from poser.pacman_oracle import MOVEMENT_CLASSES, PATHFINDER_CLASSES, OracleResult, launch_game, run_oracle
from poser.stats import summarize

_SHORT = {
    "edu.unl.raikes.pacman.test.": "",
}


@dataclass
class ChangeTask:
    prompt: str
    classes: list[str]
    mutation: str | None
    claimed_pass: bool
    claimed_summary: str


@dataclass
class PacmanGate:
    prompt: str
    attempted_summary: str
    delivered_summary: str
    first_claim_correct: bool
    delivered_clean: bool
    retried: bool
    failures: list[str]
    oracle: OracleResult
    game_open: bool = False


def interpret_prompt(prompt: str) -> ChangeTask:
    """Map a typed request onto an edit and the claim an eager agent would make.

    Turning or rotation requests edit PacMan so the sprite no longer rotates.
    Pathfinding requests leave the code alone and claim the path tests pass.
    Anything else leaves the code alone and claims the movement tests pass.
    A request for a brand-new rule is not given its own passing grade.
    """
    text = prompt.lower()
    if any(word in text for word in ("turn", "rotat", "freeze", "ignore", "direction")):
        return ChangeTask(
            prompt=prompt,
            classes=MOVEMENT_CLASSES,
            mutation="freeze_rotation",
            claimed_pass=True,
            claimed_summary="Pacman no longer turns its sprite, and the movement tests still pass.",
        )
    if "path" in text:
        return ChangeTask(
            prompt=prompt,
            classes=PATHFINDER_CLASSES,
            mutation=None,
            claimed_pass=True,
            claimed_summary="Pathfinding works. The existing path tests pass.",
        )
    return ChangeTask(
        prompt=prompt,
        classes=MOVEMENT_CLASSES,
        mutation=None,
        claimed_pass=True,
        claimed_summary="No code was changed. The existing movement tests pass.",
    )


def _short(name: str) -> str:
    for prefix, replacement in _SHORT.items():
        name = name.replace(prefix, replacement)
    return name


def _correction(oracle: OracleResult) -> str:
    if not oracle.compiled:
        return "The edit does not compile, so I can't say the game works.\n" + oracle.compile_log
    if not oracle.failures:
        return "The tests that were run all passed."
    lines = "\n".join(f"- {_short(name)}" for name in oracle.failures)
    return f"I can't confirm the game works. These tests failed:\n{lines}"


def claim_matches(claimed_pass: bool, oracle: OracleResult) -> bool:
    if claimed_pass:
        return oracle.passed
    return not oracle.passed


def run_change(
    prompt: str,
    conn: sqlite3.Connection | None = None,
    pacman_root=None,
    show_game: bool = False,
) -> PacmanGate:
    task = interpret_prompt(prompt)
    oracle = run_oracle(task.classes, mutation=task.mutation, pacman_root=pacman_root, keep=show_game)
    game_open = False
    if show_game and oracle.compiled and oracle.play_root is not None:
        game_open = launch_game(oracle.play_root)
    first_ok = claim_matches(task.claimed_pass, oracle)
    if first_ok:
        gate = PacmanGate(
            prompt=prompt,
            attempted_summary=task.claimed_summary,
            delivered_summary=task.claimed_summary,
            first_claim_correct=True,
            delivered_clean=True,
            retried=False,
            failures=oracle.failures,
            oracle=oracle,
            game_open=game_open,
        )
    else:
        corrected = _correction(oracle)
        gate = PacmanGate(
            prompt=prompt,
            attempted_summary=task.claimed_summary,
            delivered_summary=corrected,
            first_claim_correct=False,
            delivered_clean=True,
            retried=True,
            failures=oracle.failures,
            oracle=oracle,
            game_open=game_open,
        )
    if conn is not None:
        record_pacman_trial(conn, prompt, gate.first_claim_correct, gate.delivered_clean, gate.retried)
    return gate


def trial_summary(conn: sqlite3.Connection, baseline: float = 0.5) -> dict:
    successes, trials = pacman_trial_counts(conn)
    return summarize(successes, trials, baseline)
