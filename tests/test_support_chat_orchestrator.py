import asyncio
from unittest.mock import AsyncMock, patch

from src.services.session_store import (
    build_turn,
    delete_session,
    get_session,
    new_conversation_id,
    new_session,
    save_session,
)
from src.services.support_chat_orchestrator import (
    RESOLVED_ACK_MESSAGE,
    handle_support_chat_turn,
)


_loop = asyncio.new_event_loop()


def run(coro):
    return _loop.run_until_complete(coro)


def test_new_conversation_new_issue_with_step_flow():
    conversation_id = new_conversation_id()
    try:
        with patch(
            "src.services.support_chat_orchestrator._classify_new_issue",
            new=AsyncMock(
                return_value={
                    "issue_class": "invalid_mpin",
                    "response": "unused",
                    "next_step": "unused",
                    "escalation_required": False,
                    "confidence_score": 0.9,
                    "source": "hybrid_search",
                    "llm_extracted_text": None,
                }
            ),
        ), patch(
            "src.services.support_chat_orchestrator.generate_step_response",
            new=AsyncMock(return_value={"response": "Try again slowly.", "error": None}),
        ):
            result = run(
                handle_support_chat_turn(
                    conversation_id, "my mpin is invalid", None, "", ""
                )
            )

        assert result["conversation_id"] == conversation_id
        assert result["response"] == "Try again slowly."
        assert result["issue_class"] == "invalid_mpin"
        assert result["step_number"] == 1
        assert result["is_final"] is False
        assert result["escalation_required"] is False
        assert result["resolved"] is False
        assert result["turn_decision"] == "new_issue"

        saved = run(get_session(conversation_id))
        assert saved["current_issue_class"] == "invalid_mpin"
        assert saved["step_index"] == 0
        assert len(saved["turns"]) == 2
        assert saved["turns"][0]["role"] == "user"
        assert saved["turns"][1]["role"] == "bot"
    finally:
        run(delete_session(conversation_id))


def test_generates_new_conversation_id_when_none_given():
    with patch(
        "src.services.support_chat_orchestrator._classify_new_issue",
        new=AsyncMock(
            return_value={
                "issue_class": "network_issue",
                "response": "unused",
                "next_step": "unused",
                "escalation_required": False,
                "confidence_score": 0.9,
                "source": "hybrid_search",
                "llm_extracted_text": None,
            }
        ),
    ), patch(
        "src.services.support_chat_orchestrator.generate_step_response",
        new=AsyncMock(return_value={"response": "Check your connection.", "error": None}),
    ):
        result = run(handle_support_chat_turn(None, "no internet", None, "", ""))

    assert result["conversation_id"]
    try:
        assert run(get_session(result["conversation_id"])) is not None
    finally:
        run(delete_session(result["conversation_id"]))


def test_continuation_advances_step_and_skips_hybrid_search():
    conversation_id = new_conversation_id()
    session = new_session()
    session["current_issue_class"] = "invalid_mpin"
    session["step_index"] = 0
    session["turns"].append(build_turn("bot", "step 1 text", issue_class="invalid_mpin", step=1))
    run(save_session(conversation_id, session))

    try:
        with patch(
            "src.services.support_chat_orchestrator.classify_turn",
            new=AsyncMock(return_value={"decision": "continuing", "error": None}),
        ), patch(
            "src.services.support_chat_orchestrator._classify_new_issue",
            new=AsyncMock(side_effect=AssertionError("hybrid search should not run on continuation")),
        ), patch(
            "src.services.support_chat_orchestrator.generate_step_response",
            new=AsyncMock(return_value={"response": "Use Forgot MPIN.", "error": None}),
        ):
            result = run(
                handle_support_chat_turn(conversation_id, "still not working", None, "", "")
            )

        assert result["response"] == "Use Forgot MPIN."
        assert result["step_number"] == 2
        assert result["is_final"] is False
        assert result["escalation_required"] is False
        assert result["turn_decision"] == "continuing"

        saved = run(get_session(conversation_id))
        assert saved["step_index"] == 1
    finally:
        run(delete_session(conversation_id))


def test_continuation_at_final_step_stays_clamped():
    conversation_id = new_conversation_id()
    session = new_session()
    session["current_issue_class"] = "invalid_mpin"
    session["step_index"] = 3  # already at the last step (index 3 = step_number 4)
    session["turns"].append(build_turn("bot", "final step text", issue_class="invalid_mpin", step=4))
    run(save_session(conversation_id, session))

    try:
        with patch(
            "src.services.support_chat_orchestrator.classify_turn",
            new=AsyncMock(return_value={"decision": "continuing", "error": None}),
        ), patch(
            "src.services.support_chat_orchestrator.generate_step_response",
            new=AsyncMock(return_value={"response": "Please contact your branch.", "error": None}),
        ):
            result = run(
                handle_support_chat_turn(conversation_id, "still broken", None, "", "")
            )

        assert result["step_number"] == 4
        assert result["is_final"] is True
        assert result["escalation_required"] is True

        saved = run(get_session(conversation_id))
        assert saved["step_index"] == 3  # clamped, did not go out of range
    finally:
        run(delete_session(conversation_id))


def test_resolved_decision_returns_ack_and_marks_session_resolved():
    conversation_id = new_conversation_id()
    session = new_session()
    session["current_issue_class"] = "invalid_mpin"
    session["step_index"] = 0
    session["turns"].append(build_turn("bot", "step 1 text", issue_class="invalid_mpin", step=1))
    run(save_session(conversation_id, session))

    try:
        with patch(
            "src.services.support_chat_orchestrator.classify_turn",
            new=AsyncMock(return_value={"decision": "resolved", "error": None}),
        ):
            result = run(
                handle_support_chat_turn(conversation_id, "yep that worked, thanks", None, "", "")
            )

        assert result["response"] == RESOLVED_ACK_MESSAGE
        assert result["escalation_required"] is False
        assert result["resolved"] is True
        assert result["turn_decision"] == "resolved"

        saved = run(get_session(conversation_id))
        assert saved["resolved"] is True
    finally:
        run(delete_session(conversation_id))


def test_resolved_session_restarts_as_new_issue_without_calling_classify_turn():
    conversation_id = new_conversation_id()
    session = new_session()
    session["current_issue_class"] = "invalid_mpin"
    session["step_index"] = 2
    session["resolved"] = True
    run(save_session(conversation_id, session))

    try:
        with patch(
            "src.services.support_chat_orchestrator.classify_turn",
            new=AsyncMock(side_effect=AssertionError("classify_turn should not run for a resolved session")),
        ), patch(
            "src.services.support_chat_orchestrator._classify_new_issue",
            new=AsyncMock(
                return_value={
                    "issue_class": "network_issue",
                    "response": "unused",
                    "next_step": "unused",
                    "escalation_required": False,
                    "confidence_score": 0.9,
                    "source": "hybrid_search",
                    "llm_extracted_text": None,
                }
            ),
        ), patch(
            "src.services.support_chat_orchestrator.generate_step_response",
            new=AsyncMock(return_value={"response": "Check your connection.", "error": None}),
        ):
            result = run(
                handle_support_chat_turn(conversation_id, "now my internet is down", None, "", "")
            )

        assert result["turn_decision"] == "new_issue"
        assert result["issue_class"] == "network_issue"
        # first step of network_issue is non-escalating in the real CSV
        assert result["escalation_required"] is False
    finally:
        run(delete_session(conversation_id))


def test_new_issue_without_step_flow_falls_back_to_single_response():
    conversation_id = new_conversation_id()

    try:
        with patch(
            "src.services.support_chat_orchestrator._classify_new_issue",
            new=AsyncMock(
                return_value={
                    "issue_class": "unknown_error",
                    "response": "Could not confidently identify the issue.",
                    "next_step": "Please upload a clearer screenshot.",
                    "escalation_required": True,
                    "confidence_score": 0.1,
                    "source": "hybrid_search",
                    "llm_extracted_text": None,
                }
            ),
        ):
            result = run(
                handle_support_chat_turn(conversation_id, "something weird happened", None, "", "")
            )

        assert "Could not confidently identify" in result["response"]
        assert "clearer screenshot" in result["response"]
        assert result["step_number"] is None
        assert result["is_final"] is None
        # escalation_required must come through from the KB row even though
        # this issue class has no step table (this was previously dropped).
        assert result["escalation_required"] is True

        saved = run(get_session(conversation_id))
        assert saved["current_issue_class"] is None
    finally:
        run(delete_session(conversation_id))