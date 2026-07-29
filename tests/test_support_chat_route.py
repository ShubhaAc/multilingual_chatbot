import asyncio
import io
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from starlette.datastructures import Headers, UploadFile

from src.models.schema import ConversationSupportResponse
from src.routes.support_chat import _is_supported_image, _save_upload, support_chat

_loop = asyncio.new_event_loop()


def run(coro):
    return _loop.run_until_complete(coro)


def _make_upload_file(filename: str, content_type: str, content: bytes = b"fake-bytes") -> UploadFile:
    return UploadFile(
        file=io.BytesIO(content),
        filename=filename,
        headers=Headers({"content-type": content_type}),
    )


ORCHESTRATOR_RESULT = {
    "conversation_id": "11111111-1111-1111-1111-111111111111",
    "response": "Please re-enter your MPIN carefully.",
    "issue_class": "invalid_mpin",
    "step_number": 1,
    "is_final": False,
    "escalation_required": False,
    "resolved": False,
    "turn_decision": "new_issue",
}


def test_missing_message_and_file_raises_400():
    with pytest.raises(HTTPException) as exc_info:
        run(support_chat(message=None, file=None, conversation_id=None))

    assert exc_info.value.status_code == 400
    assert "message" in exc_info.value.detail.lower()


def test_unsupported_image_type_raises_400():
    bad_file = _make_upload_file("notes.txt", "text/plain")

    with pytest.raises(HTTPException) as exc_info:
        run(support_chat(message=None, file=bad_file, conversation_id=None))

    assert exc_info.value.status_code == 400
    assert "unsupported image type" in exc_info.value.detail.lower()


def test_is_supported_image_accepts_allowed_content_type():
    good_file = _make_upload_file("screenshot.png", "image/png")
    assert _is_supported_image(good_file) is True


def test_is_supported_image_falls_back_to_extension_when_content_type_missing():
    file_without_content_type = _make_upload_file("screenshot.png", "")
    assert _is_supported_image(file_without_content_type) is True


def test_is_supported_image_rejects_disallowed_type_and_extension():
    bad_file = _make_upload_file("report.pdf", "application/pdf")
    assert _is_supported_image(bad_file) is False


def test_text_only_message_calls_orchestrator_and_returns_response_model():
    with patch(
        "src.routes.support_chat.handle_support_chat_turn",
        new=AsyncMock(return_value=ORCHESTRATOR_RESULT),
    ) as mock_orchestrator:
        result = run(
            support_chat(message="my mpin is invalid", file=None, conversation_id=None)
        )

    assert isinstance(result, ConversationSupportResponse)
    assert result.conversation_id == ORCHESTRATOR_RESULT["conversation_id"]
    assert result.response == ORCHESTRATOR_RESULT["response"]
    assert result.issue_class == "invalid_mpin"
    assert result.step_number == 1
    assert result.is_final is False
    assert result.escalation_required is False
    assert result.resolved is False
    assert result.turn_decision == "new_issue"

    mock_orchestrator.assert_awaited_once()
    _, kwargs = mock_orchestrator.call_args
    assert kwargs["conversation_id"] is None
    assert kwargs["message"] == "my mpin is invalid"
    assert kwargs["image_path"] is None
    assert kwargs["ocr_raw"] == ""
    assert kwargs["ocr_normalized"] == ""


def test_conversation_id_is_forwarded_when_provided():
    with patch(
        "src.routes.support_chat.handle_support_chat_turn",
        new=AsyncMock(return_value=ORCHESTRATOR_RESULT),
    ) as mock_orchestrator:
        run(
            support_chat(
                message="still broken",
                file=None,
                conversation_id="11111111-1111-1111-1111-111111111111",
            )
        )

    _, kwargs = mock_orchestrator.call_args
    assert kwargs["conversation_id"] == "11111111-1111-1111-1111-111111111111"


def test_escalation_required_true_is_preserved_in_response_model():
    escalated_result = {**ORCHESTRATOR_RESULT, "escalation_required": True, "is_final": True}
    with patch(
        "src.routes.support_chat.handle_support_chat_turn",
        new=AsyncMock(return_value=escalated_result),
    ):
        result = run(support_chat(message="still not working", file=None, conversation_id=None))

    assert result.escalation_required is True
    assert result.is_final is True


def test_image_upload_saves_file_runs_ocr_and_calls_orchestrator():
    image_file = _make_upload_file("screenshot.png", "image/png", content=b"\x89PNG-fake-bytes")
    fake_ocr_result = {"raw_text": "invalid mpin", "normalized_text": "invalid mpin"}

    saved_paths = []
    real_save_upload = _save_upload

    async def _tracking_save_upload(file):
        path = await real_save_upload(file)
        saved_paths.append(path)
        return path

    try:
        with patch(
            "src.routes.support_chat._save_upload", new=AsyncMock(side_effect=_tracking_save_upload)
        ), patch(
            "src.routes.support_chat.run_ocr_pipeline", return_value=fake_ocr_result
        ) as mock_ocr, patch(
            "src.routes.support_chat.handle_support_chat_turn",
            new=AsyncMock(return_value=ORCHESTRATOR_RESULT),
        ) as mock_orchestrator:
            result = run(support_chat(message=None, file=image_file, conversation_id=None))

        assert isinstance(result, ConversationSupportResponse)
        mock_ocr.assert_called_once()
        mock_orchestrator.assert_awaited_once()

        _, kwargs = mock_orchestrator.call_args
        assert kwargs["ocr_raw"] == "invalid mpin"
        assert kwargs["ocr_normalized"] == "invalid mpin"
        assert kwargs["image_path"] == saved_paths[0]
    finally:
        for path in saved_paths:
            path.unlink(missing_ok=True)