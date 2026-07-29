import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from src.nodes.turn_classification_node import TurnClassificationResult, classify_turn


def test_classify_turn_returns_llm_decision():
    fake_result = TurnClassificationResult(decision="resolved")
    fake_structured_llm = MagicMock()
    fake_structured_llm.ainvoke = AsyncMock(return_value=fake_result)
    fake_llm = MagicMock()
    fake_llm.with_structured_output.return_value = fake_structured_llm

    with patch(
        "src.nodes.turn_classification_node.get_turn_classification_llm",
        return_value=fake_llm,
    ):
        result = asyncio.run(
            classify_turn("invalid_mpin", "Please try again.", "yep it worked thanks")
        )

    assert result["decision"] == "resolved"
    assert result["error"] is None


def test_classify_turn_falls_back_to_continuing_on_error():
    fake_llm = MagicMock()
    fake_llm.with_structured_output.side_effect = RuntimeError("boom")

    with patch(
        "src.nodes.turn_classification_node.get_turn_classification_llm",
        return_value=fake_llm,
    ):
        result = asyncio.run(
            classify_turn("network_issue", "Check your connection.", "still broken")
        )

    assert result["decision"] == "continuing"
    assert "turn_classification_failed" in result["error"]


def test_classify_turn_passes_ocr_text_and_issue_class_into_prompt():
    captured = {}

    async def fake_ainvoke(messages, config=None):
        captured["messages"] = messages
        return TurnClassificationResult(decision="new_issue")

    fake_structured_llm = MagicMock()
    fake_structured_llm.ainvoke = fake_ainvoke
    fake_llm = MagicMock()
    fake_llm.with_structured_output.return_value = fake_structured_llm

    with patch(
        "src.nodes.turn_classification_node.get_turn_classification_llm",
        return_value=fake_llm,
    ):
        result = asyncio.run(
            classify_turn(
                "invalid_mpin",
                "Try again.",
                "",
                ocr_text="session expired error shown",
            )
        )

    assert result["decision"] == "new_issue"
    user_content = captured["messages"][1]["content"]
    assert "session expired error shown" in user_content
    assert "CURRENT_ISSUE_CLASS: invalid_mpin" in user_content


def test_classify_turn_handles_empty_user_message():
    fake_result = TurnClassificationResult(decision="continuing")
    fake_structured_llm = MagicMock()
    fake_structured_llm.ainvoke = AsyncMock(return_value=fake_result)
    fake_llm = MagicMock()
    fake_llm.with_structured_output.return_value = fake_structured_llm

    with patch(
        "src.nodes.turn_classification_node.get_turn_classification_llm",
        return_value=fake_llm,
    ):
        result = asyncio.run(
            classify_turn("device_binding_issue", "Retry binding.", "")
        )

    assert result["decision"] == "continuing"