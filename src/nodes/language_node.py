import re
from typing import Literal
from pydantic import BaseModel, Field
from src.state import AgentState
from src.llm.clients import get_language_detection_llm
from src.prompts.language_detection_prompt import (
    LANGUAGE_DETECTION_SYSTEM_PROMPT,
    DEVANAGARI_TRANSLATION_SYSTEM_PROMPT,
)
from src.observability import opik_tracer


DEVANAGARI_PATTERN = re.compile(r"[\u0900-\u097F]")


NEPALI_FUNCTION_WORDS = [
    # postpositions
    "ko", "ki", "ka", "ma", "lai", "bata", "samma", "dekhi", "sanga", "sita",
    # question words
    "kati", "kasari", "kina", "ke", "kaha", "kahile", "kun", "ko",
    # common copulas / verb endings (romanized Nepali verbs very often end in
   
    "cha", "chan", "chu", "chau", "ho", "hun", "vayo", "bhayo",
    "garne", "garcha", "garchu", "garchau", "gareko",
    "herne", "hercha", "hunxa", "huncha", "painxa", "painchha", "paincha",
]
# Build a single regex alternation with word boundaries once, at import time.
_NEPALI_WORD_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(w) for w in NEPALI_FUNCTION_WORDS) + r")\b",
    re.IGNORECASE,
)

_NEPALI_VERB_SUFFIX_PATTERN = re.compile(
    r"\b\w+(cha|chha|xa|ncha|nchha)\b", re.IGNORECASE
)


def _looks_like_romanized_nepali(text: str) -> bool:
    return bool(_NEPALI_WORD_PATTERN.search(text)) or bool(_NEPALI_VERB_SUFFIX_PATTERN.search(text))


class LanguageDetectionResult(BaseModel):
    # Detect language of the query. Can be either "en" (English) or "ne_romanized" (Nepali in Roman script).
    detected_language: Literal["en", "ne_romanized"] = Field(
        description="Detected script/language of the query."
    )
    english_search_query: str = Field(
        description="English translation/normalization of the query for vector search."
)

class TranslationOnlyResult(BaseModel):
    # Translate Devanagari Nepali query to English. This is only used when the input is detected as Devanagari.
    english_search_query: str = Field(
        description="English translation of the Devanagari query for vector search."
    )



async def detect_language_and_translate(state: AgentState) -> AgentState:
    """
    Detects the language of the user query and translates it to English if necessary.
    Updates the AgentState with detected language and English search query.
    """

    user_query = state["user_query"]

    # Handle empty user query
    if not user_query or not user_query.strip():
        return {
            **state,
            "detected_language": "en",
            "english_search_query": "",
            "error": "Empty user query received.",
        }

    # Call the LLM for language detection and translation
    llm = get_language_detection_llm()
    is_devanagari = bool(DEVANAGARI_PATTERN.search(user_query)) # Check if the query contains Devanagari characters

    try:
        if is_devanagari:
            # If the query is in Devanagari, use the translation prompt

            structured_llm = llm.with_structured_output(TranslationOnlyResult)
            result: TranslationOnlyResult = await structured_llm.ainvoke(
                [
                    {"role": "system", "content": DEVANAGARI_TRANSLATION_SYSTEM_PROMPT},
                    {"role": "user", "content": user_query},
                ],
                config={"callbacks": [opik_tracer]},

            )

            return {
                **state,
                "detected_language": "ne_devanagari",
                "english_search_query": result.english_search_query,
                "error": None,
            }
        else:
            # Use structured output to ensure we get a predictable response format
            structured_llm = llm.with_structured_output(LanguageDetectionResult)

            result: LanguageDetectionResult = await structured_llm.ainvoke(
                [
                    {"role": "system", "content": LANGUAGE_DETECTION_SYSTEM_PROMPT},
                    {"role": "user", "content": user_query},
                ],
                config={"callbacks": [opik_tracer]},
            )

        detected_language = result.detected_language


        if detected_language == "en" and _looks_like_romanized_nepali(user_query):
            detected_language = "ne_romanized"

        # Update the state with detected language and English search query
        return {
            **state,
            "detected_language": detected_language,
            "english_search_query": result.english_search_query,
            "error": None,
        }

    except Exception as e:
        
        return {
            **state,
            "detected_language": "ne_devanagari" if is_devanagari else "en",
            "english_search_query": user_query,
            "error": f"Error during language detection: {str(e)}",
        }