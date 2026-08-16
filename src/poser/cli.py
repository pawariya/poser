import argparse
import sys

from poser.agent import run
from poser.config import DB_PATH
from poser.db import get_connection


def main() -> None:
    parser = argparse.ArgumentParser(prog="poser", description="Run a request through the POSER agent.")
    parser.add_argument("request", nargs="+", help="the request to send to the agent")
    args = parser.parse_args()

    conn = get_connection(DB_PATH)
    final_state = run(" ".join(args.request), conn)

    gate = final_state["gate_result"]
    result = final_state["verification_result"]

    if gate.retried:
        print(f"\n[gate] first draft flagged, retried:\n  \"{gate.attempted_summary}\"")

    print(f"\n{final_state['summary']}")

    if gate.is_clean:
        label = "verified after correction" if gate.retried else "verified"
        print(f"\n[{label}: all {len(result.verified_actions)} claimed action(s) and {len(result.verified_facts)} claimed fact(s) actually happened]")
    else:
        print(
            f"\n[BLOCKED: {len(result.hallucinated_actions)} action(s) and {len(result.hallucinated_facts)} "
            "fact(s) still unverified after a corrective retry -- fallback message delivered instead]"
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
