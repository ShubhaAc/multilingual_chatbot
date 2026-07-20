from functools import lru_cache
from config import OPENAI_API_KEY, OPENAI_MODEL
from langchain_openai import ChatOpenAI

@lru_cache(maxsize = None)
def get_language_detection_llm() -> ChatOpenAI:
    """
    Cached singleton :avoids re-creating the client (and its HTTP connection pool)
    on every request. 
    """
    return ChatOpenAI(
        model=OPENAI_MODEL,
        openai_api_key=OPENAI_API_KEY,
        temperature=0,  # deterministic output
        timeout=8,
        max_retries=1,
    )