import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from src.nodes.step_response_node import FALLBACK_STEP_RESPONSE, generate_step_response

SAMPLE_STEP = {
    "step_number": 1,
    "instruction": "Please try entering your MPIN again carefully, one digit at a time.",
    "is_final": False,
}

SAMPLE_FINAL_STEP = {
    "step_number": 3,
    "instruction": "Please contact your nearest branch or customer support.",
    "is_final": True,
}


def _patch_llm(fake_content: str):
    fake_response = MagicMock()
    fake_response.content = fake_content
    fake_llm = MagicMock()
    fake_llm.ainvoke = AsyncMock(return_value=fake_response)
    return patch(
        "src.nodes.step_response_node.get_step_response_llm", return_value=fake_llm
    )


def test_generate_step_response_returns_llm_text():
    with _patch_llm("Try entering your MPIN again, one digit at a time."):
        result = asyncio.run(
            generate_step_response("invalid_mpin", SAMPLE_STEP, is_first_step=True)
        )

    assert result["response"] == "Try entering your MPIN again, one digit at a time."
    assert result["error"] is None


def test_generate_step_response_falls_back_on_llm_error():
    fake_llm = MagicMock()
    fake_llm.ainvoke = AsyncMock(side_effect=RuntimeError("boom"))

    with patch(
        "src.nodes.step_response_node.get_step_response_llm", return_value=fake_llm
    ):
        result = asyncio.run(
            generate_step_response("invalid_mpin", SAMPLE_STEP, is_first_step=True)
        )

    assert result["response"] == FALLBACK_STEP_RESPONSE
    assert "step_response_generation_failed" in result["error"]


def test_prompt_includes_step_instruction_and_issue_class():
    captured = {}

    async def fake_ainvoke(messages, config=None):
        captured["messages"] = messages
        response = MagicMock()
        response.content = "ok"
        return response

    fake_llm = MagicMock()
    fake_llm.ainvoke = fake_ainvoke

    with patch(
        "src.nodes.step_response_node.get_step_response_llm", return_value=fake_llm
    ):
        asyncio.run(
            generate_step_response("invalid_mpin", SAMPLE_STEP, is_first_step=True)
        )

    user_content = captured["messages"][1]["content"]
    assert "ISSUE_CLASS: invalid_mpin" in user_content
    assert SAMPLE_STEP["instruction"] in user_content
    assert "STEP_NUMBER: 1" in user_content
    assert "IS_FINAL_STEP: False" in user_content


def test_turn_context_first_step_for_new_issue():
    captured = {}

    async def fake_ainvoke(messages, config=None):
        captured["messages"] = messages
        response = MagicMock()
        response.content = "ok"
        return response

    fake_llm = MagicMock()
    fake_llm.ainvoke = fake_ainvoke

    with patch(
        "src.nodes.step_response_node.get_step_response_llm", return_value=fake_llm
    ):
        asyncio.run(
            generate_step_response("invalid_mpin", SAMPLE_STEP, is_first_step=True)
        )

    assert "TURN_CONTEXT: first_step_for_new_issue" in captured["messages"][1]["content"]


def test_turn_context_follow_up_after_continuing_decision():
    captured = {}

    async def fake_ainvoke(messages, config=None):
        captured["messages"] = messages
        response = MagicMock()
        response.content = "ok"
        return response

    fake_llm = MagicMock()
    fake_llm.ainvoke = fake_ainvoke

    with patch(
        "src.nodes.step_response_node.get_step_response_llm", return_value=fake_llm
    ):
        asyncio.run(
            generate_step_response(
                "invalid_mpin",
                SAMPLE_FINAL_STEP,
                is_first_step=False,
                turn_decision="continuing",
                last_user_message="it still didn't work",
            )
        )

    user_content = captured["messages"][1]["content"]
    assert "TURN_CONTEXT: follow_up_after_previous_step" in user_content
    assert "LAST_USER_MESSAGE: it still didn't work" in user_content
    assert "IS_FINAL_STEP: True" in user_content


def test_handles_non_string_response_content():
    fake_response = MagicMock()
    fake_response.content = ["unexpected", "list", "content"]
    fake_llm = MagicMock()
    fake_llm.ainvoke = AsyncMock(return_value=fake_response)

    with patch(
        "src.nodes.step_response_node.get_step_response_llm", return_value=fake_llm
    ):
        result = asyncio.run(
            generate_step_response("network_issue", SAMPLE_STEP, is_first_step=True)
        )

    assert result["response"] == "['unexpected', 'list', 'content']"
    assert result["error"] is None