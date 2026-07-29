from src.services.hybrid_search import exact_match, fuzzy_candidates, get_candidates
from unittest.mock import patch


def test_exact_match_found(sample_kb_rows):
    result = exact_match("your account shows invalid mpin right now", sample_kb_rows)
    assert result["issue_class"] == "invalid_mpin"
    assert result["method"] == "exact"
    assert result["score"] == 1.0


def test_exact_match_none_when_no_pattern_present(sample_kb_rows):
    assert exact_match("everything looks fine today", sample_kb_rows) is None


def test_fuzzy_candidates_returns_close_matches(sample_kb_rows):
    candidates = fuzzy_candidates("invalid mpn error screen", sample_kb_rows, top_k=3)
    classes = [c["issue_class"] for c in candidates]
    assert "invalid_mpin" in classes


def test_fuzzy_candidates_filters_below_min_score(sample_kb_rows):
    candidates = fuzzy_candidates("completely unrelated text about weather", sample_kb_rows, top_k=3)
    assert all(c["score"] >= 0.7 for c in candidates)


def test_fuzzy_candidates_empty_text_returns_empty(sample_kb_rows):
    assert fuzzy_candidates("", sample_kb_rows) == []


def test_get_candidates_specific_exact_match_short_circuits(sample_kb_rows):
    with patch("src.services.hybrid_search.load_issue_resolution_kb", return_value=sample_kb_rows), \
         patch("src.services.hybrid_search.vector_candidates", return_value=[]):
        result = get_candidates("your invalid mpin error occurred")
        assert result["exact_match"] is not None
        assert result["exact_match"]["issue_class"] == "invalid_mpin"
        assert len(result["candidates"]) == 1


def test_get_candidates_generic_catchall_does_not_short_circuit(sample_kb_rows):
    with patch("src.services.hybrid_search.load_issue_resolution_kb", return_value=sample_kb_rows), \
         patch("src.services.hybrid_search.vector_candidates", return_value=[
             {"issue_class": "session_expired", "matched_pattern": "session expired", "score": 0.5, "method": "vector"}
         ]):
        result = get_candidates("unknown error something unexpected happened")
        assert result["exact_match"] is None
        classes = {c["issue_class"] for c in result["candidates"]}
        assert "unknown_error" in classes
        assert len(result["candidates"]) > 1