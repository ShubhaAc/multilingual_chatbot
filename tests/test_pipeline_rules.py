from unittest.mock import patch
from src.services.business_rules import _priority_lookup, apply_priority_reranking
from src.services.confidence import evaluate_confidence
from src.services.response_lookup import lookup_response_by_issue_class


def test_evaluate_confidence_high(monkeypatch):
    monkeypatch.setattr("src.services.confidence.CONFIDENCE_THRESHOLD", 0.75)
    candidates = [{"issue_class": "invalid_mpin", "combined_score": 0.9}]
    assert evaluate_confidence(candidates)["decision"] == "high_confidence"


def test_evaluate_confidence_low(monkeypatch):
    monkeypatch.setattr("src.services.confidence.CONFIDENCE_THRESHOLD", 0.75)
    candidates = [{"issue_class": "invalid_mpin", "combined_score": 0.4}]
    assert evaluate_confidence(candidates)["decision"] == "low_confidence"


def test_evaluate_confidence_empty_candidates():
    result = evaluate_confidence([])
    assert result["decision"] == "low_confidence"
    assert result["top_candidate"] is None


def test_priority_reranking_breaks_near_tie(sample_kb_rows):
    with patch("src.services.business_rules.load_issue_resolution_kb", return_value=sample_kb_rows):
        _priority_lookup.cache_clear()
        candidates = [
            {"issue_class": "invalid_mpin", "combined_score": 0.80},
            {"issue_class": "service_blocked", "combined_score": 0.78},
        ]
        ranked = apply_priority_reranking(candidates, margin=0.05)
        assert ranked[0]["issue_class"] == "service_blocked"


def test_priority_reranking_leaves_clear_winner(sample_kb_rows):
    with patch("src.services.business_rules.load_issue_resolution_kb", return_value=sample_kb_rows):
        _priority_lookup.cache_clear()
        candidates = [
            {"issue_class": "invalid_mpin", "combined_score": 0.95},
            {"issue_class": "service_blocked", "combined_score": 0.40},
        ]
        ranked = apply_priority_reranking(candidates, margin=0.05)
        assert ranked[0]["issue_class"] == "invalid_mpin"


def test_lookup_response_by_issue_class_found(sample_kb_rows):
    with patch("src.services.response_lookup.load_issue_resolution_kb", return_value=sample_kb_rows):
        result = lookup_response_by_issue_class("invalid_mpin")
        assert result["issue_class"] == "invalid_mpin"
        assert result["escalation_required"] is False


def test_lookup_response_falls_back_to_unknown(sample_kb_rows):
    with patch("src.services.response_lookup.load_issue_resolution_kb", return_value=sample_kb_rows):
        result = lookup_response_by_issue_class("nonexistent_class")
        assert result["issue_class"] == "unknown_error"