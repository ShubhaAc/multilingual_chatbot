from rapidfuzz import fuzz

from src.services.issue_resolution import load_issue_resolution_kb

FALLBACK_RESPONSE = {
    "issue_class": "unknown_error",
    "response": "I could not confidently identify the issue from the uploaded image.",
    "next_step": "Please upload a clearer screenshot or type the exact error message shown on the screen.",
    "escalation_required": False,
    "priority": 999,
}


MIN_PATTERN_MATCH_SCORE = 45


def _serialize(row: dict) -> dict:
    return {
        "issue_class": row["issue_class"],
        "response": row["response"],
        "next_step": row["next_step"],
        "escalation_required": row["escalation_required"],
        "priority": row["priority"],
    }


def _best_matching_row(match_text: str, rows: list[dict]) -> dict | None:

    if not match_text:
        return None

    text = match_text.strip().lower()
    if not text:
        return None

    best_row = None
    best_score = 0.0

    for row in rows:
        pattern = row["error_text_pattern"]
        if not pattern:
            continue

        # Exact substring is the strongest signal.
        if pattern in text:
            return row

        score = fuzz.token_set_ratio(text, pattern)
        if score > best_score:
            best_score = score
            best_row = row

    if best_row is not None and best_score >= MIN_PATTERN_MATCH_SCORE:
        return best_row

    return None


def lookup_response_by_issue_class(issue_class: str, match_text: str | None = None) -> dict:
    kb_rows = load_issue_resolution_kb()

    matches = [row for row in kb_rows if row["issue_class"] == issue_class]
    if not matches:
        matches = [row for row in kb_rows if row["issue_class"] == "unknown_error"]

    if not matches:
        return dict(FALLBACK_RESPONSE)

    best = _best_matching_row(match_text, matches) if match_text else None
    if best is not None:
        return _serialize(best)


    return _serialize(matches[0])