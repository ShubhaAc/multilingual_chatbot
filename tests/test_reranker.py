from src.services.reranker import keyword_overlap_score, rerank_candidates, score_candidates


def test_keyword_overlap_full_match():
    assert keyword_overlap_score("invalid mpin error", "invalid mpin") == 1.0


def test_keyword_overlap_partial_match():
    score = keyword_overlap_score("invalid otp error", "invalid mpin")
    assert 0 < score < 1


def test_keyword_overlap_empty_pattern_returns_zero():
    assert keyword_overlap_score("invalid mpin", "") == 0.0


def test_rerank_merges_by_issue_class_and_sorts_desc():
    candidates = [
        {"issue_class": "invalid_mpin", "matched_pattern": "invalid mpin", "score": 0.9, "method": "vector"},
        {"issue_class": "invalid_mpin", "matched_pattern": "invalid mpin", "score": 0.6, "method": "fuzzy"},
        {"issue_class": "session_expired", "matched_pattern": "session expired", "score": 0.3, "method": "vector"},
    ]
    ranked = rerank_candidates("invalid mpin error screen", candidates)
    assert ranked[0]["issue_class"] == "invalid_mpin"
    assert ranked[0]["combined_score"] >= ranked[1]["combined_score"]


def test_score_candidates_short_circuits_on_exact_match():
    search_result = {
        "exact_match": {
            "issue_class": "invalid_mpin",
            "matched_pattern": "invalid mpin",
            "score": 1.0,
            "method": "exact",
        },
        "candidates": [],
    }
    ranked = score_candidates("invalid mpin", search_result)
    assert len(ranked) == 1
    assert ranked[0]["combined_score"] == 1.0