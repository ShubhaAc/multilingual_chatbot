import json
from typing import Literal
from pydantic import BaseModel, Field
from src.llm.clients import get_resolution_planner_llm
from src.observability import opik_tracer
from src.prompts.resolution_turn_prompt import RESOLUTION_TURN_SYSTEM_PROMPT

PlannerAction = Literal["advance", "repeat", "clarify", "escalate", "resolved"]
StepOutcome = Literal["success", "failure", "ambiguous", "not_applicable"]

GENERIC_ESCALATION_MESSAGE = (
    "This one needs a person to look at it. Please contact customer support or "
    "visit your nearest branch with your citizenship ID, and they'll be able to "
    "help you further."
)


class ResolutionTurn(BaseModel):
    action: PlannerAction = Field(description="What to do next in the troubleshooting flow.")
    chosen_step_id: str | None = Field(
        default=None,
        description="Exact step_id from STEP_POOL, or null for clarify / bare escalation.",
    )
    response_text: str = Field(
        default="",
        description="The chat message to send the user for this turn. Empty for 'resolved'.",
    )
    evidence: str = Field(default="", description="One sentence citing what drove this decision.")
    last_step_outcome: StepOutcome = Field(
        default="not_applicable", description="How the previously delivered step went."
    )
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


def _serialize_step_pool(steps: list[dict]) -> str:
    pool = [
        {
            "step_id": step["step_id"],
            "kind": step["kind"],
            "instruction": step["instruction"],
            "purpose": step["purpose"],
            "success_signal": step["success_signal"],
            "failure_signal": step["failure_signal"],
            "escalation": step["escalation"],
        }
        for step in steps
    ]
    return json.dumps(pool, ensure_ascii=False, indent=2)


def _serialize_history(history: list[dict]) -> str:
    if not history:
        return "(no steps delivered yet - this is the first turn for this issue)"
    lines = []
    for index, entry in enumerate(history, start=1):
        lines.append(
            f"{index}. step_id={entry.get('step_id')} "
            f"kind={entry.get('kind')}\n"
            f"   delivered: {entry.get('instruction', '')[:200]}\n"
            f"   user_replied: {entry.get('user_reply') or '(nothing yet)'}\n"
            f"   outcome_read: {entry.get('outcome') or 'unknown'}"
        )
    return "\n".join(lines)


def _turn_context_label(is_first_step: bool) -> str:
    return "first_step_for_new_issue" if is_first_step else "follow_up"


def _build_user_message(
    issue_class: str,
    steps: list[dict],
    history: list[dict],
    last_user_message: str | None,
    ocr_text: str | None,
    max_steps: int,
    is_first_step: bool,
) -> str:
    return (
        f"ISSUE_CLASS: {issue_class}\n\n"
        f"STEP_POOL:\n{_serialize_step_pool(steps)}\n\n"
        f"STEP_HISTORY:\n{_serialize_history(history)}\n\n"
        f"LAST_USER_MESSAGE: {last_user_message or '(empty - image only)'}\n\n"
        f"OCR_TEXT: {ocr_text or '(none)'}\n\n"
        f"TURN_CONTEXT: {_turn_context_label(is_first_step)}\n\n"
        f"ATTEMPT_COUNT: {len(history)}\n\n"
        f"MAX_STEPS: {max_steps}"
    )


def _fallback_plan(steps: list[dict], history: list[dict], reason: str) -> ResolutionTurn:

    delivered = {entry.get("step_id") for entry in history}
    for step in steps:
        if step["step_id"] not in delivered:
            return ResolutionTurn(
                action="escalate" if step["escalation"] else "advance",
                chosen_step_id=step["step_id"],
                response_text=step["instruction"],
                evidence=f"planner_fallback: {reason}",
                last_step_outcome="ambiguous",
                confidence=0.0,
            )
    escalation_step = next((s for s in steps if s["escalation"]), None)
    return ResolutionTurn(
        action="escalate",
        chosen_step_id=escalation_step["step_id"] if escalation_step else None,
        response_text=escalation_step["instruction"] if escalation_step else GENERIC_ESCALATION_MESSAGE,
        evidence=f"planner_fallback_exhausted: {reason}",
        last_step_outcome="ambiguous",
        confidence=0.0,
    )


def _validate(plan: ResolutionTurn, steps: list[dict], history: list[dict]) -> ResolutionTurn:
    # Guardrails. The LLM decides; these stop it from doing something invalid.
    by_id = {step["step_id"]: step for step in steps}
    delivered = [entry.get("step_id") for entry in history]

    # Hallucinated step id -> degrade rather than crash.
    if plan.chosen_step_id and plan.chosen_step_id not in by_id:
        return _fallback_plan(steps, history, "planner returned unknown step_id")

    # Never re-send a step under 'advance'.
    if plan.action == "advance" and plan.chosen_step_id in delivered:
        return _fallback_plan(steps, history, "planner tried to re-advance a delivered step")

    # Never repeat the same step twice.
    if plan.action == "repeat" and delivered.count(plan.chosen_step_id) >= 2:
        return _fallback_plan(steps, history, "planner repeated a step too many times")

    if plan.action == "clarify" and history and history[-1].get("kind") == "clarify":
        return _fallback_plan(steps, history, "planner tried to clarify twice in a row")

    # A chosen escalation step forces the escalate action, and vice versa.
    if plan.chosen_step_id and by_id[plan.chosen_step_id]["escalation"]:
        plan.action = "escalate"

    # clarify must actually carry a question.
    if plan.action == "clarify" and not (plan.response_text or "").strip():
        return _fallback_plan(steps, history, "planner chose clarify with no question")

    if plan.action in ("advance", "repeat", "escalate"):

        step = by_id.get(plan.chosen_step_id)
        plan.response_text = step["instruction"] if step else GENERIC_ESCALATION_MESSAGE

    return plan


async def plan_turn(
    issue_class: str,
    steps: list[dict],
    history: list[dict],
    last_user_message: str | None = None,
    ocr_text: str | None = None,
    max_steps: int = 8,
    is_first_step: bool = False,
) -> dict:
    if not steps:
        return {
            "action": "escalate",
            "chosen_step_id": None,
            "step": None,
            "response_text": GENERIC_ESCALATION_MESSAGE,
            "evidence": "no steps configured for this issue class",
            "last_step_outcome": "not_applicable",
            "confidence": 0.0,
            "error": None,
        }


    if len(history) >= max_steps:
        escalation_step = next((s for s in steps if s["escalation"]), None)
        return {
            "action": "escalate",
            "chosen_step_id": escalation_step["step_id"] if escalation_step else None,
            "step": escalation_step,
            "response_text": escalation_step["instruction"] if escalation_step else GENERIC_ESCALATION_MESSAGE,
            "evidence": f"max_steps ({max_steps}) reached",
            "last_step_outcome": "failure",
            "confidence": 1.0,
            "error": None,
        }

    user_content = _build_user_message(
        issue_class, steps, history, last_user_message, ocr_text, max_steps, is_first_step
    )
    error: str | None = None

    try:
        llm = get_resolution_planner_llm()
        structured_llm = llm.with_structured_output(ResolutionTurn)
        plan: ResolutionTurn = await structured_llm.ainvoke(
            [
                {"role": "system", "content": RESOLUTION_TURN_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            config={
                "callbacks": [opik_tracer],
                "run_name": "plan_turn",
                "metadata": {
                    "issue_class": issue_class,
                    "attempt_count": len(history),
                    "pool_size": len(steps),
                },
                "tags": ["support_chat", "resolution_turn"],
            },
        )
        plan = _validate(plan, steps, history)
    except Exception as e:
        error = f"resolution_turn_failed: {str(e)}"
        plan = _fallback_plan(steps, history, "llm call failed")

    by_id = {step["step_id"]: step for step in steps}
    return {
        "action": plan.action,
        "chosen_step_id": plan.chosen_step_id,
        "step": by_id.get(plan.chosen_step_id) if plan.chosen_step_id else None,
        "response_text": plan.response_text,
        "evidence": plan.evidence,
        "last_step_outcome": plan.last_step_outcome,
        "confidence": plan.confidence,
        "error": error,
    }