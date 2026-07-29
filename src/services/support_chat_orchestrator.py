import asyncio
from pathlib import Path

from src.nodes.resolution_turn_node import plan_turn
from src.nodes.turn_classification_node import classify_turn
from src.services.classification import classify_and_resolve
from src.services.hybrid_search import get_candidates
from src.services.issue_resolution_steps import (
    MAX_STEPS_PER_ISSUE,
    get_escalation_step,
    get_first_step,
    get_steps_for_class,
)
from src.services.reranker import score_candidates
from src.services.session_store import (
    build_turn,
    get_session,
    new_conversation_id,
    new_session,
    save_session,
)
from src.services.text_preprocessing import merge_normalized_sources
from src.services.text_preprocessing import normalize_text as normalize_user_text

RESOLVED_ACK_MESSAGE = "Glad that's sorted! Let me know if anything else comes up."

GENERIC_ESCALATION_MESSAGE = (
    "This one needs a person to look at it. Please contact customer support or "
    "visit your nearest branch with your citizenship ID, and they'll be able to "
    "help you further."
)


def _last_bot_message(session: dict) -> str:
    for turn in reversed(session.get("turns", [])):
        if turn.get("role") == "bot":
            return turn.get("text") or ""
    return ""


def _has_active_issue(session: dict | None) -> bool:
    return bool(
        session and session.get("current_issue_class") and not session.get("resolved")
    )


def _record_user_reply(session: dict, user_message: str | None, ocr_raw: str) -> None:

    history = session.get("step_history") or []
    if not history:
        return
    reply = (user_message or "").strip()
    if ocr_raw:
        reply = f"{reply} [screenshot: {ocr_raw.strip()[:300]}]".strip()
    history[-1]["user_reply"] = reply or "(no text - image only)"


def _append_step_to_history(session: dict, step: dict) -> None:
    session.setdefault("step_history", []).append(
        {
            "step_id": step["step_id"],
            "step_number": step["step_number"],
            "kind": step["kind"],
            "instruction": step["instruction"],
            "user_reply": None,
            "outcome": None,
        }
    )


def _append_clarify_to_history(session: dict, question: str) -> None:
    history = session.setdefault("step_history", [])
    clarify_number = sum(1 for entry in history if entry.get("kind") == "clarify") + 1
    history.append(
        {
            "step_id": f"clarify_{clarify_number}",
            "step_number": None,
            "kind": "clarify",
            "instruction": question,
            "user_reply": None,
            "outcome": None,
        }
    )


def _mark_last_outcome(session: dict, outcome: str | None) -> None:
    history = session.get("step_history") or []
    if history and outcome:

        for entry in reversed(history):
            if entry.get("user_reply") is not None and entry.get("outcome") is None:
                entry["outcome"] = outcome
                break


def _reset_issue_state(session: dict, issue_class: str | None) -> None:
    session["current_issue_class"] = issue_class
    session["step_history"] = []
    session["resolved"] = False
    session["awaiting_escalation"] = False
    session["clarify_count"] = 0
    session["step_index"] = 0


async def _classify_new_issue(message: str | None, ocr_raw: str, ocr_normalized: str) -> dict:
    import time
    user_normalized = normalize_user_text(message) if message else ""
    combined_normalized = merge_normalized_sources(user_normalized, ocr_normalized)


    search_query = combined_normalized

    t1 = time.perf_counter()
    search_result = await asyncio.to_thread(get_candidates, search_query)
    print(f"  [1] get_candidates (embed+chroma): {time.perf_counter() - t1:.2f}s")
    ranked_candidates = score_candidates(search_query, search_result)

    t2 = time.perf_counter()
    result = await classify_and_resolve(
        ranked_candidates,
        image_path=None,
        user_text=message,
        ocr_text=ocr_raw or None,
    )
    print(f"  [2] classify_and_resolve (llm fallback?): {time.perf_counter() - t2:.2f}s")
    return result


async def handle_support_chat_turn(
    conversation_id: str | None,
    message: str | None,
    image_path: Path | None,
    ocr_raw: str,
    ocr_normalized: str,
    ocr_engine: str | None = None,
) -> dict:
    conversation_id = conversation_id or new_conversation_id()
    session = await get_session(conversation_id) or new_session()

    if _has_active_issue(session):
        import time
        _t = time.perf_counter()
        turn_result = await classify_turn(
            current_issue_class=session["current_issue_class"],
            last_bot_message=_last_bot_message(session),
            user_message=message or "",
            ocr_text=ocr_raw or None,
        )
        print(f"  [classify_turn]: {time.perf_counter() - _t:.2f}s")
        decision = turn_result["decision"]
    else:
        decision = "new_issue"

    issue_class: str | None = None
    step: dict | None = None
    escalation_required = False
    planner_action: str | None = None
    planner_evidence: str | None = None

    if decision == "resolved":
        session["resolved"] = True
        session["awaiting_escalation"] = False
        issue_class = session.get("current_issue_class")
        reply_text = RESOLVED_ACK_MESSAGE
        planner_action = "resolved"

    elif decision == "continuing":
        issue_class = session["current_issue_class"]
        steps = get_steps_for_class(issue_class)
        _record_user_reply(session, message, ocr_raw)


        if session.get("awaiting_escalation"):
            reply_text = (
                "You're already set up for a handoff on this one - our branch or "
                "support team will need to complete it. Is there anything else I "
                "can help you with in the meantime?"
            )
            escalation_required = True
            planner_action = "escalate"
            planner_evidence = "already_escalated"
        else:
            import time
            _t = time.perf_counter()
            plan = await plan_turn(
                issue_class=issue_class,
                steps=steps,
                history=session.get("step_history") or [],
                last_user_message=message,
                ocr_text=ocr_raw or None,
                max_steps=MAX_STEPS_PER_ISSUE,
                is_first_step=False,
            )
            print(f"  [plan_turn - continuing]: {time.perf_counter() - _t:.2f}s")
            planner_action = plan["action"]
            planner_evidence = plan["evidence"]
            _mark_last_outcome(session, plan["last_step_outcome"])

            if plan["action"] == "resolved":
                session["resolved"] = True
                reply_text = RESOLVED_ACK_MESSAGE

            elif plan["action"] == "clarify":
                session["clarify_count"] = session.get("clarify_count", 0) + 1
                reply_text = plan["response_text"]
                _append_clarify_to_history(session, reply_text)

            elif plan["action"] == "escalate":
                step = plan["step"] or get_escalation_step(issue_class)
                session["awaiting_escalation"] = True
                escalation_required = True
                if step is not None:
                    _append_step_to_history(session, step)
                    reply_text = plan["response_text"]
                else:
                    reply_text = GENERIC_ESCALATION_MESSAGE

            else:  # advance / repeat
                step = plan["step"]
                if step is not None:
                    if plan["action"] == "advance":
                        _append_step_to_history(session, step)
                    reply_text = plan["response_text"]
                    escalation_required = step["escalation"]
                else:
                    session["awaiting_escalation"] = True
                    escalation_required = True
                    reply_text = GENERIC_ESCALATION_MESSAGE

    else:  # new_issue
        resolution = await _classify_new_issue(message, ocr_raw, ocr_normalized)
        issue_class = resolution["issue_class"]
        steps = get_steps_for_class(issue_class) if issue_class else []

        if steps:
            _reset_issue_state(session, issue_class)


            import time
            _t = time.perf_counter()
            plan = await plan_turn(
                issue_class=issue_class,
                steps=steps,
                history=[],
                last_user_message=message,
                ocr_text=ocr_raw or None,
                max_steps=MAX_STEPS_PER_ISSUE,
                is_first_step=True,
            )
            print(f"  [plan_turn - new_issue]: {time.perf_counter() - _t:.2f}s")
            planner_action = plan["action"]
            planner_evidence = plan["evidence"]

            if plan["action"] == "clarify":
                session["clarify_count"] = session.get("clarify_count", 0) + 1
                reply_text = plan["response_text"]
                _append_clarify_to_history(session, reply_text)

            elif plan["action"] == "escalate":
                step = plan["step"] or get_escalation_step(issue_class)
                session["awaiting_escalation"] = True
                escalation_required = True
                if step is not None:
                    _append_step_to_history(session, step)
                    reply_text = plan["response_text"]
                else:
                    reply_text = GENERIC_ESCALATION_MESSAGE

            else:  # advance / repeat / resolved (nonsensical here) all fall back to advance
                step = plan["step"] or get_first_step(issue_class)
                planner_action = "advance"
                if step is not None:
                    _append_step_to_history(session, step)
                    reply_text = plan["response_text"]
                    escalation_required = step["escalation"]
                    if step["escalation"]:
                        session["awaiting_escalation"] = True
                        planner_action = "escalate"
                else:
                    session["awaiting_escalation"] = True
                    escalation_required = True
                    reply_text = GENERIC_ESCALATION_MESSAGE
        else:
            reply_text = " ".join(
                part
                for part in (resolution.get("response"), resolution.get("next_step"))
                if part
            )
            _reset_issue_state(session, None)
            escalation_required = bool(resolution.get("escalation_required", False))
            session["awaiting_escalation"] = escalation_required
            planner_action = "advance"
            planner_evidence = "single-shot response; no step flow configured for this issue class"

    session["turns"].append(
        build_turn(
            "user",
            message or "",
            image_path=str(image_path) if image_path else None,
            ocr_text=ocr_raw or None,
            issue_class=issue_class,
            step=step["step_number"] if step else None,
        )
    )
    session["turns"].append(
        build_turn(
            "bot",
            reply_text,
            issue_class=issue_class,
            step=step["step_number"] if step else None,
        )
    )

    await save_session(conversation_id, session)

    return {
        "conversation_id": conversation_id,
        "response": reply_text,
        "issue_class": issue_class,
        "step_number": step["step_number"] if step else None,
        "step_id": step["step_id"] if step else None,
        "is_final": step["terminal"] if step else None,
        "escalation_required": escalation_required,
        "resolved": session["resolved"],
        "turn_decision": decision,
        "planner_action": planner_action,
        "planner_evidence": planner_evidence,
        "attempt_count": len(session.get("step_history") or []),
        "awaiting_escalation": session.get("awaiting_escalation", False),
        "ocr_raw_text": ocr_raw if image_path else None,
        "ocr_normalized_text": ocr_normalized if image_path else None,
        "ocr_engine": ocr_engine if image_path else None,
    }