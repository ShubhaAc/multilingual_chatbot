from typing import Literal
from pydantic import BaseModel, Field
from src.llm.clients import get_turn_classification_llm
from src.observability import opik_tracer
from src.prompts.turn_classification_prompt import TURN_CLASSIFICATION_SYSTEM_PROMPT


class TurnClassificationResult(BaseModel):
    decision: Literal["continuing", "new_issue", "resolved"] = Field(
        description=(
            "Whether the user's new message continues the current issue, "
            "reports a new one, or confirms the current issue is resolved."
        )
    )


def _build_user_message(
    current_issue_class: str,
    last_bot_message: str,
    user_message: str,
    ocr_text: str | None,
) -> str:
    return (
        f"CURRENT_ISSUE_CLASS: {current_issue_class}\n\n"
        f"LAST_BOT_MESSAGE: {last_bot_message}\n\n"
        f"USER_MESSAGE: {user_message or '(empty)'}\n\n"
        f"OCR_TEXT: {ocr_text or '(none)'}"
    )


async def classify_turn(
    current_issue_class: str,
    last_bot_message: str,
    user_message: str,
    ocr_text: str | None = None,
) -> dict:

    user_content = _build_user_message(current_issue_class, last_bot_message, user_message, ocr_text)

    try:
        llm = get_turn_classification_llm()
        structured_llm = llm.with_structured_output(TurnClassificationResult)
        result: TurnClassificationResult = await structured_llm.ainvoke(
            [
                {"role": "system", "content": TURN_CLASSIFICATION_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            config={
                "run_name": "classify_turn",
                "metadata": {"current_issue_class": current_issue_class},
                "tags": ["turn_classification"],
            },
        )
        return {"decision": result.decision, "error": None}

    except Exception as e:
        return {"decision": "continuing", "error": f"turn_classification_failed: {str(e)}"}