import csv
from functools import lru_cache
from pathlib import Path

from src.services.issue_resolution import ISSUE_CLASSES

STEPS_KB_PATH = Path("Data/issue_resolution_steps.csv")
VALID_KINDS = {"quick_fix", "diagnostic", "guided_fix", "escalation"}
MAX_STEPS_PER_ISSUE = 4


def _as_bool(value: str | None) -> bool:
    return (value or "").strip().lower() == "true"


@lru_cache(maxsize=1)
def load_issue_resolution_steps() -> dict[str, list[dict]]:
    by_class: dict[str, list[dict]] = {}
    seen_ids: set[str] = set()

    with STEPS_KB_PATH.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            issue_class = (row.get("issue_class") or "").strip()
            if issue_class not in ISSUE_CLASSES:
                continue

            step_id = (row.get("step_id") or "").strip()
            if not step_id or step_id in seen_ids:

                continue

            instruction = (row.get("instruction") or "").strip()
            if not instruction:
                continue

            step_number_raw = (row.get("step_number") or "").strip()
            if not step_number_raw.isdigit():
                continue

            kind = (row.get("kind") or "guided_fix").strip().lower()
            if kind not in VALID_KINDS:
                kind = "guided_fix"

            seen_ids.add(step_id)
            by_class.setdefault(issue_class, []).append(
                {
                    "step_id": step_id,
                    "step_number": int(step_number_raw),
                    "kind": kind,
                    "instruction": instruction,
                    "purpose": (row.get("purpose") or "").strip(),
                    "success_signal": (row.get("success_signal") or "").strip(),
                    "failure_signal": (row.get("failure_signal") or "").strip(),
                    "escalation": _as_bool(row.get("escalation")),
                    "terminal": _as_bool(row.get("terminal")),
                }
            )

    for steps in by_class.values():
        steps.sort(key=lambda step: step["step_number"])
    return by_class


def get_steps_for_class(issue_class: str) -> list[dict]:
    return load_issue_resolution_steps().get(issue_class, [])


def has_step_flow(issue_class: str) -> bool:
    return bool(get_steps_for_class(issue_class))


def get_escalation_step(issue_class: str) -> dict | None:
    return next((s for s in get_steps_for_class(issue_class) if s["escalation"]), None)


def get_first_step(issue_class: str) -> dict | None:

    steps = get_steps_for_class(issue_class)
    return steps[0] if steps else None
