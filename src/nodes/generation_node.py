from functools import lru_cache
from datetime import date
import re

import nepali_datetime
from langchain_openai import ChatOpenAI

from config import OPENAI_API_KEY, OPENAI_MODEL
from src.observability import opik_tracer
from src.prompts.banking_hours_prompt import build_banking_hours_prompt
from src.prompts.general_prompt import build_general_prompt
from src.prompts.shared_schemas import FALLBACK_STRINGS, NEPALI_LEXICON_FILTER
from src.state import AgentState


PROMPT_BUILDERS = {
    "banking_hours": build_banking_hours_prompt,
    "general_info": build_general_prompt,
}


AVOID_WORDS = NEPALI_LEXICON_FILTER.get("avoid", [])
LEXICON_BANNED_PATTERN = (
    re.compile(
        r"\b(" + "|".join(re.escape(word) for word in AVOID_WORDS) + r")\b",
        re.IGNORECASE,
    )
    if AVOID_WORDS
    else None
)


def contains_banned_lexicon(text: str) -> str | None:
    """Return the matched banned substring, or None if the text is clean."""
    if not LEXICON_BANNED_PATTERN:
        return None

    match = LEXICON_BANNED_PATTERN.search(text)
    return match.group(0) if match else None


@lru_cache(maxsize=None)
def get_generation_llm() -> ChatOpenAI:
    """
    Get a cached instance of the ChatOpenAI model for generation tasks.
    """
    return ChatOpenAI(
        model=OPENAI_MODEL,
        api_key=OPENAI_API_KEY,
        temperature=0.0,
        max_tokens=250,
        max_retries=1,
    )


def get_current_date_context() -> str:
    today_ad = date.today()
    today_bs = nepali_datetime.date.today()
    return (
        f"Gregorian date: {today_ad.isoformat()} ({today_ad.strftime('%A')}). "
        f"Nepali (Bikram Sambat) date: {today_bs.strftime('%B %d, %Y')} "
        f"({today_bs.strftime('%A')})."
    )


def format_structured_fact(facts: dict) -> str:
    parts = []
    for key, val in facts.items():
        if isinstance(val, list):
            val = ", ".join(val)
        parts.append(f"{key}: {val}")
    return "FACT | " + " | ".join(parts)


def describe_row_for_index(facts: dict) -> str:
    branch = facts.get("branch", "")
    branch_list = facts.get("branch_list")
    open_time = facts.get("open_time", "")
    close_time = facts.get("close_time", "")
    notes = facts.get("notes", "")

    who = ", ".join(branch_list) if branch_list else branch
    parts = [who]

    if open_time or close_time:
        parts.append(f"({open_time} - {close_time})")

    if notes:
        parts.append(f"[{notes}]")

    return " ".join(part for part in parts if part)


def build_day_availability_index(retrieved_documents: list[dict]) -> str:
    """
    Build a deterministic day-to-branches index from structured facts.
    Only used for banking-hours queries.
    """
    by_day: dict[str, list[str]] = {}

    for doc in retrieved_documents:
        facts = doc.get("structured_facts")
        if not facts:
            continue

        days = facts.get("days")
        if not days:
            continue

        description = describe_row_for_index(facts)
        for day in days:
            by_day.setdefault(day, []).append(description)

    if not by_day:
        return ""

    day_order = [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
        "Public Holiday",
    ]

    lines = []
    for day in day_order:
        if day in by_day:
            lines.append(f"{day}: " + "; ".join(by_day[day]))

    return "\n".join(lines)


def format_context(retrieved_documents: list[dict]) -> str:
    """
    Format retrieved documents into a single context block for the LLM.
    """
    if not retrieved_documents:
        return "No relevant context found."

    blocks = []
    for doc in retrieved_documents:
        facts = doc.get("structured_facts")
        if facts:
            blocks.append(format_structured_fact(facts))
        else:
            blocks.append(doc["content"])

    return "\n".join(blocks)


async def generate_answer(state: AgentState) -> AgentState:
    """
    Generate an answer using the retrieved context and the intent-specific prompt.
    """
    user_query = state["user_query"]
    language_flag = state.get("detected_language") or "en"
    retrieved_documents = state.get("retrieved_documents", [])
    intent = state.get("intent")

    if intent is None:
        raise RuntimeError(
            "generate_answer received state with no 'intent' key. "
            "classify_intent must run before generate_answer."
        )

    context_block = format_context(retrieved_documents)
    day_index_block = (
        build_day_availability_index(retrieved_documents)
        if intent == "banking_hours"
        else ""
    )
    date_context = get_current_date_context()

    user_message = (
        f"LANGUAGE_FLAG: {language_flag}\n\n"
        f"CURRENT_DATE: {date_context}\n\n"
        f"ORIGINAL_USER_QUERY: {user_query}\n\n"
        f"RETRIEVED_CONTEXT:\n{context_block}"
    )

    if intent == "banking_hours":
        user_message += (
            f"\n\nDAY_AVAILABILITY_INDEX:\n"
            f"{day_index_block if day_index_block else '(not provided)'}"
        )

    llm = get_generation_llm()

    build_prompt = PROMPT_BUILDERS.get(intent, build_general_prompt)
    system_prompt = build_prompt(language_flag, context_block)

    print(
        "GENERATION DEBUG:",
        {
            "intent": intent,
            "language_flag": language_flag,
            "prompt_builder": build_prompt.__name__,
            "system_prompt_chars": len(system_prompt),
        },
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message},
    ]

    try:
        response = await llm.ainvoke(messages, config={"callbacks": [opik_tracer]})
        answer = response.content.strip() if isinstance(response.content, str) else str(response.content)

        # Lightweight guardrail for Romanized Nepali only.
        if language_flag == "ne_romanized":
            bad_match = contains_banned_lexicon(answer)

            if bad_match:
                print("GENERATION DEBUG: banned lexicon detected, retrying once:", bad_match)

                correction_note = (
                    f'Your previous draft used this banned expression: "{bad_match}". '
                    "Rewrite the full answer in natural Nepali written in Latin letters. "
                    "Do not use Hindi possessives like ka/ki/ke/k. "
                    "Do not use literal phrases like ghanta haru. "
                    "Do not repeat the banned expression."
                )

                retry_messages = messages + [
                    {"role": "assistant", "content": answer},
                    {"role": "user", "content": correction_note},
                ]

                retry_response = await llm.ainvoke(
                    retry_messages,
                    config={"callbacks": [opik_tracer]},
                )
                retry_answer = (
                    retry_response.content.strip()
                    if isinstance(retry_response.content, str)
                    else str(retry_response.content)
                )

                if contains_banned_lexicon(retry_answer):
                    print("GENERATION DEBUG: retry still contains banned lexicon, using fallback")
                    answer = FALLBACK_STRINGS.get(language_flag, FALLBACK_STRINGS["en"])
                else:
                    answer = retry_answer

        return {
            **state,
            "final_answer": answer,
            "error": None,
        }

    except Exception as e:
        return {
            **state,
            "final_answer": (
                "We're sorry, we're unable to process your request right now. "
                "Please try again shortly or contact your branch for assistance."
            ),
            "error": f"generation_failed: {str(e)}",
        }