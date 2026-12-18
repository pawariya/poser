import argparse

from poser.config import DB_PATH
from poser.db import get_connection
from poser.pacman_gate import run_change, trial_summary


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="poser-pacman",
        description="Ask for a Pacman change, then check the claim against the game's tests.",
    )
    parser.add_argument("prompt", nargs="+", help="what you want changed or checked")
    args = parser.parse_args()

    conn = get_connection(DB_PATH)
    gate = run_change(" ".join(args.prompt), conn)
    stats = trial_summary(conn)

    if gate.retried:
        print(f'\n[gate] withheld the first claim:\n  "{gate.attempted_summary}"')
    print(f"\n{gate.delivered_summary}")

    accuracy = stats["accuracy"]
    low = stats["interval_low"]
    high = stats["interval_high"]
    print(
        f"\n[first-claim accuracy {stats['successes']}/{stats['trials']} = {accuracy:.0%}, "
        f"95% interval {low:.0%}–{high:.0%}, "
        f"p = {stats['p_value']:.3f} against a {stats['baseline']:.0%} baseline]"
    )


if __name__ == "__main__":
    main()
