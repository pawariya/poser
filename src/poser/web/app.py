import uuid
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from poser.agent import run
from poser.config import ANTHROPIC_API_KEY, DB_PATH
from poser.db import get_connection
from poser.fake_llm import PRESET_PROMPTS, build_llm_for_prompt, get_prompt
from poser.pacman_gate import run_change, trial_summary

STATIC_DIR = Path(__file__).parent / "static"

app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="")
conn = get_connection(DB_PATH)


@app.get("/")
def index():
    return send_from_directory(STATIC_DIR, "index.html")


@app.get("/api/prompts")
def list_prompts():
    return jsonify([{"id": p["id"], "label": p["label"], "user_text": p["user_text"]} for p in PRESET_PROMPTS])


@app.post("/api/run")
def run_prompt():
    data = request.get_json(force=True)
    prompt_id = data.get("prompt_id")
    try:
        spec = get_prompt(prompt_id)
    except KeyError:
        return jsonify({"error": f"unknown prompt_id '{prompt_id}'"}), 400

    # Preset demo prompts run through a scripted stand-in LLM until a real
    # ANTHROPIC_API_KEY is configured, at which point they run through actual
    # Claude instead -- same graph, same verifier, no code changes needed.
    session_id = f"{prompt_id}-{uuid.uuid4().hex[:8]}"
    llm = None if ANTHROPIC_API_KEY else build_llm_for_prompt(prompt_id)
    state = run(spec["user_text"], conn, session_id=session_id, llm=llm)
    result = state["verification_result"]
    gate = state["gate_result"]

    return jsonify(
        {
            "user_text": spec["user_text"],
            "summary": state["summary"],
            "is_clean": result.is_clean,
            "retried": gate.retried,
            "auto_corrected": gate.retried and gate.is_clean,
            "attempted_summary": gate.attempted_summary,
            "verified_actions": [a.model_dump() for a in result.verified_actions],
            "hallucinated_actions": [a.model_dump() for a in result.hallucinated_actions],
            "verified_facts": result.verified_facts,
            "hallucinated_facts": [f.model_dump() for f in result.hallucinated_facts],
            "first_attempt_flags": {
                "hallucinated_actions": [a.model_dump() for a in gate.first_result.hallucinated_actions],
                "hallucinated_facts": [f.model_dump() for f in gate.first_result.hallucinated_facts],
            }
            if gate.retried
            else None,
            "live": bool(ANTHROPIC_API_KEY),
        }
    )


@app.post("/api/pacman")
def run_pacman_change():
    data = request.get_json(force=True)
    prompt = (data.get("prompt") or "").strip()
    if not prompt:
        return jsonify({"error": "type a change to check"}), 400
    gate = run_change(prompt, conn, show_game=True)
    stats = trial_summary(conn)
    return jsonify(
        {
            "summary": gate.delivered_summary,
            "attempted_summary": gate.attempted_summary,
            "is_clean": gate.delivered_clean,
            "retried": gate.retried,
            "auto_corrected": gate.retried and gate.delivered_clean,
            "first_claim_correct": gate.first_claim_correct,
            "failures": gate.failures,
            "hallucinated_actions": (
                [{"tool_name": "junit", "description": name} for name in gate.failures] if gate.retried else []
            ),
            "hallucinated_facts": [],
            "live": False,
            "accuracy": stats["accuracy"],
            "trials": stats["trials"],
            "successes": stats["successes"],
            "interval_low": stats["interval_low"],
            "interval_high": stats["interval_high"],
            "p_value": stats["p_value"],
            "game_open": gate.game_open,
        }
    )


def main():
    app.run(debug=False, port=5050)


if __name__ == "__main__":
    main()
