import re
from src.state import AgentState

_HOUR_KEYWORDS = [
    "hour", "hours", "open", "opens", "opening", "close", "closes", "closing",
    "closed", "time", "timing", "am", "pm", "schedule",
    "sunday", "saturday", "monday", "tuesday", "wednesday", "thursday", "friday",
    "holiday", "weekend", "khulcha", "khula", "khulla", "banda", "samaya",
    "aitabar", "sombar", "mangalbar", "budhabar", "bihibar", "shukrabar", "shanibar",
]

_HOUR_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(word) for word in _HOUR_KEYWORDS) + r")\b",
    re.IGNORECASE,
)

def classify_intent(state:AgentState) -> AgentState:
    search_query = state.get("english_search_query") or state.get("user_query") or ""
    intent = "banking_hours" if _HOUR_PATTERN.search(search_query) else "general_info"

    return{
        **state,
        "intent": intent,
    }