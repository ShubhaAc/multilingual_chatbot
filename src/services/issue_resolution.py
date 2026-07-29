import csv
from pathlib import Path


KB_PATH = Path("Data/issue_resolution_kb.csv")

ISSUE_CLASSES = {
    "invalid_mpin",
    "invalid_otp",
    "login_failed",
    "session_expired",
    "transaction_failed",
    "transaction_pending",
    "network_issue",
    "beneficiary_issue",
    "verification_issue",
    "app_not_opening",
    "app_crash",
    "service_blocked",
    "device_binding_issue",
    "insufficient_balance",
    "limit_exceeded",
    "account_restricted",
    "statement_issue",
    "statement_date_range_limit",
    "feature_not_available",
    "unknown_error",
}


def load_issue_resolution_kb() -> list[dict]:
    rows: list[dict] = []

    with KB_PATH.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        for row in reader:
            error_text_pattern = (row.get("error_text_pattern") or "").strip().lower()
            issue_class = (row.get("issue_class") or "unknown_error").strip()

            if issue_class not in ISSUE_CLASSES:
                issue_class = "unknown_error"

            rows.append(
                {
                    "error_text_pattern": error_text_pattern,
                    "issue_class": issue_class,
                    "response": (row.get("response") or "").strip(),
                    "next_step": (row.get("next_step") or "").strip(),
                    "escalation_required": (
                        (row.get("escalation_required") or "").strip().lower() == "true"
                    ),
                    "priority": int((row.get("priority") or "999").strip()),
                }
            )

    rows.sort(key=lambda item: item["priority"])
    return rows