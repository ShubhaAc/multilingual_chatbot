from config import CONFIDENCE_THRESHOLD


def evaluate_confidence(ranked_candidates: list[dict]) -> dict:
    if not ranked_candidates:
        return {"decision": "low_confidence", "top_candidate": None}

    top = ranked_candidates[0]
    decision = "high_confidence" if top["combined_score"] >= CONFIDENCE_THRESHOLD else "low_confidence"

    return {"decision": decision, "top_candidate": top}