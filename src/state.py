from typing import TypedDict, Optional, List


class AgentState(TypedDict):
    user_query: str
    detected_language: Optional[str]
    english_search_query: Optional[str]
    intent:Optional[str]
    retrieved_documents: Optional[List[str]]
    final_answer: Optional[str]
    error: Optional[str]

