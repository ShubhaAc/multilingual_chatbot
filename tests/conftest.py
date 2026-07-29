import pytest

SAMPLE_KB_ROWS = [
    {
        "error_text_pattern": "service blocked due to multiple unsuccessful attempts",
        "issue_class": "service_blocked",
        "response": "Your mobile banking service appears to be blocked.",
        "next_step": "Contact your nearest branch.",
        "escalation_required": True,
        "priority": 1,
    },
    {
        "error_text_pattern": "invalid mpin",
        "issue_class": "invalid_mpin",
        "response": "The screen shows an invalid MPIN error.",
        "next_step": "Re-enter or reset your MPIN.",
        "escalation_required": False,
        "priority": 2,
    },
    {
        "error_text_pattern": "session expired",
        "issue_class": "session_expired",
        "response": "Your session has expired.",
        "next_step": "Log in again.",
        "escalation_required": False,
        "priority": 7,
    },
    {
        "error_text_pattern": "unknown error",
        "issue_class": "unknown_error",
        "response": "Could not confidently identify the issue.",
        "next_step": "Upload a clearer screenshot.",
        "escalation_required": False,
        "priority": 999,
    },
]


@pytest.fixture
def sample_kb_rows():
    return [dict(row) for row in SAMPLE_KB_ROWS]