from functools import lru_cache
from config import OPENAI_API_KEY, OPENAI_MODEL
from langchain_openai import ChatOpenAI


@lru_cache(maxsize=None)
def get_language_detection_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=OPENAI_MODEL,
        openai_api_key=OPENAI_API_KEY,
        temperature=0,  
        timeout=8,
        max_retries=1,
    )


@lru_cache(maxsize=None)
def get_turn_classification_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=OPENAI_MODEL,
        openai_api_key=OPENAI_API_KEY,
        temperature=0, 
        timeout=8,
        max_retries=1,
    )


@lru_cache(maxsize=None)
def get_resolution_planner_llm() -> ChatOpenAI:

    return ChatOpenAI(
        model=OPENAI_MODEL,
        openai_api_key=OPENAI_API_KEY,
        temperature=0,
        timeout=12,
        max_retries=1,
    )
