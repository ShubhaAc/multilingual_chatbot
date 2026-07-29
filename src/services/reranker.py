from config import RERANK_WEIGHT_EMBEDDING, RERANK_WEIGHT_FUZZY, RERANK_WEIGHT_KEYWORD


def keyword_overlap_score(normalized_text: str, pattern: str) -> float:
    pattern_tokens = set(pattern.split())
    if not pattern_tokens:
        return 0.0

    text_tokens = set(normalized_text.split())
    overlap = text_tokens & pattern_tokens
    return len(overlap) / len(pattern_tokens)


def _merge_candidates(candidates: list[dict]) -> dict[str, dict]:
    merged: dict[str, dict] = {}

    for candidate in candidates:
        key = candidate["issue_class"]
        entry = merged.setdefault(
            key,
            {
                "issue_class": key,
                "matched_pattern": candidate["matched_pattern"],
                "embedding_score": 0.0,
                "fuzzy_score": 0.0,
            },
        )

        if candidate["method"] == "vector":
            entry["embedding_score"] = max(entry["embedding_score"], candidate["score"])
        elif candidate["method"] == "fuzzy":
            entry["fuzzy_score"] = max(entry["fuzzy_score"], candidate["score"])
            entry["matched_pattern"] = candidate["matched_pattern"]

    return merged


def rerank_candidates(normalized_text: str, candidates: list[dict]) -> list[dict]:
    merged = _merge_candidates(candidates)

    ranked = []
    for entry in merged.values():
        keyword_score = keyword_overlap_score(normalized_text, entry["matched_pattern"])
        combined_score = (
            RERANK_WEIGHT_EMBEDDING * entry["embedding_score"]
            + RERANK_WEIGHT_FUZZY * entry["fuzzy_score"]
            + RERANK_WEIGHT_KEYWORD * keyword_score
        )
        ranked.append(
            {
                "issue_class": entry["issue_class"],
                "matched_pattern": entry["matched_pattern"],
                "embedding_score": round(entry["embedding_score"], 4),
                "fuzzy_score": round(entry["fuzzy_score"], 4),
                "keyword_score": round(keyword_score, 4),
                "combined_score": round(combined_score, 4),
            }
        )

    ranked.sort(key=lambda r: r["combined_score"], reverse=True)
    return ranked


def score_candidates(normalized_text: str, search_result: dict) -> list[dict]:
    exact = search_result.get("exact_match")
    if exact:
        return [
            {
                "issue_class": exact["issue_class"],
                "matched_pattern": exact["matched_pattern"],
                "embedding_score": 0.0,
                "fuzzy_score": 0.0,
                "keyword_score": 1.0,
                "combined_score": 1.0,
            }
        ]

    return rerank_candidates(normalized_text, search_result.get("candidates", []))

    