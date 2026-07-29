from functools import lru_cache

from langchain_openai import ChatOpenAI

from config import OPENAI_API_KEY, OPENAI_MODEL
from src.observability import opik_tracer
from src.prompts.step_response_prompt import STEP_RESPONSE_SYSTEM_PROMPT

FALLBACK_STEP_RESPONSE = (
    "We're sorry, we're unable to process your request right now. "
    "Please try again shortly or contact your branch for assistance."
)


@lru_cache(maxsize=None)
def get_step_response_llm() -> ChatOpenAI:
    """
    Cached singleton for phrasing grounded KB steps into natural chat replies.
    Low max_tokens - these are single short instructions, not open-ended answers.
    """
    return ChatOpenAI(
        model=OPENAI_MODEL,
        api_key=OPENAI_API_KEY,
        temperature=0.0,
        max_tokens=150,
        max_retries=1,
    )


def _turn_context_label(is_first_step: bool, turn_decision: str | None) -> str:
    if is_first_step:
        return "first_step_for_new_issue"
    if turn_decision == "continuing":
        return "follow_up_after_previous_step"
    return "follow_up"


def _build_user_message(
    issue_class: str,
    step: dict,
    last_user_message: str | None,
    is_first_step: bool,
    turn_decision: str | None,
    ocr_text: str | None,
) -> str:
    is_final = step.get("terminal", step.get("is_final", False))
    return (
        f"ISSUE_CLASS: {issue_class}\n\n"
        f"STEP_INSTRUCTION: {step['instruction']}\n\n"
        f"STEP_KIND: {step.get('kind', 'guided_fix')}\n\n"
        f"IS_FINAL_STEP: {is_final}\n\n"
        f"LAST_USER_MESSAGE: {last_user_message or '(none)'}\n\n"
        f"OCR_TEXT: {ocr_text or '(none)'}\n\n"
        f"TURN_CONTEXT: {_turn_context_label(is_first_step, turn_decision)}"
    )


async def generate_step_response(
    issue_class: str,
    step: dict,
    last_user_message: str | None = None,
    is_first_step: bool = True,
    turn_decision: str | None = None,
    ocr_text: str | None = None,
) -> dict:
    llm = get_step_response_llm()
    user_message = _build_user_message(
        issue_class, step, last_user_message, is_first_step, turn_decision, ocr_text
    )
    messages = [
        {"role": "system", "content": STEP_RESPONSE_SYSTEM_PROMPT},
        {"role": "user", "content": user_message},
    ]
    try:
        response = await llm.ainvoke(
            messages,
            config={
                "callbacks": [opik_tracer],
                "run_name": "generate_step_response",
                "metadata": {
                    "issue_class": issue_class,
                    "step_id": step.get("step_id"),
                    "step_number": step.get("step_number"),
                    "kind": step.get("kind"),
                    "escalation": step.get("escalation"),
                },
                "tags": ["support_chat", "step_response"],
            },
        )
        answer = (
            response.content.strip()
            if isinstance(response.content, str)
            else str(response.content)
        )
        return {"response": answer, "error": None}
    except Exception as e:
        return {
            "response": step.get("instruction") or FALLBACK_STEP_RESPONSE,
            "error": f"step_response_generation_failed: {str(e)}",
        }