from abc import ABC, abstractmethod

from poser.schemas import VerificationResult


class NotificationChannel(ABC):
    """Interface for alerting a user that the agent hallucinated an action.
    Swap in a real channel (email, Slack webhook, etc.) later without touching
    the graph or verifier."""

    @abstractmethod
    def notify(self, result: VerificationResult) -> None: ...


class ConsoleNotifier(NotificationChannel):
    """Stub channel: prints a warning to the console. Good enough for local dev
    and demos; a real channel just implements the same `notify` method."""

    def notify(self, result: VerificationResult) -> None:
        if result.is_clean:
            return
        total = len(result.hallucinated_actions) + len(result.hallucinated_facts)
        print(f"\n[POSER ALERT] session={result.session_id}: {total} hallucination(s) detected")
        for flag in result.hallucinated_actions:
            print(f"  - claimed action '{flag.tool_name}' ({flag.description}): {flag.reason}")
        for flag in result.hallucinated_facts:
            print(f"  - claimed fact '{flag.fact}': {flag.reason}")
