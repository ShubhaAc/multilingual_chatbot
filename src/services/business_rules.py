from functools import lru_cache

from config import TIE_BREAK_MARGIN
from src.services.issue_resolution import load_issue_resolution_kb


@lru_cache(maxsize=1)
def _priority_lookup() -> dict:
    kb_rows = load_issue_resolution_kb()

    priorities: dict[str, int] = {}
    for row in kb_rows:
        cls = row["issue_class"]
        if cls not in priorities or row["priority"] < priorities[cls]:
            priorities[cls] = row["priority"]

    return priorities


def apply_priority_reranking(
    ranked_candidates: list[dict],
    margin: float = TIE_BREAK_MARGIN,
) -> list[dict]:
    if len(ranked_candidates) < 2:
        return ranked_candidates

    priorities = _priority_lookup()
    top_score = ranked_candidates[0]["combined_score"]

    tied, rest = [], []
    for candidate in ranked_candidates:
        if top_score - candidate["combined_score"] <= margin:
            tied.append(candidate)
        else:
            rest.append(candidate)

    # Lower priority number = more severe, e.g. service_blocked before invalid_mpin.
    tied.sort(key=lambda c: priorities.get(c["issue_class"], 999))

    return tied + rest