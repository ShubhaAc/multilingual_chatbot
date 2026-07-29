import asyncio
from datetime import datetime, timezone
import json
from uuid import uuid4
from redis.asyncio import Redis
from config import REDIS_URL, SESSION_TTL_SECONDS

SESSION_KEY_PREFIX = "conv:"

_client: Redis | None = None
_client_loop: asyncio.AbstractEventLoop | None = None


def get_redis_client() -> Redis:
    global _client, _client_loop

    current_loop = asyncio.get_running_loop()
    if _client is None or _client_loop is not current_loop:
        _client = Redis.from_url(REDIS_URL, decode_responses=True)
        _client_loop = current_loop

    return _client


def _session_key(conversation_id: str) -> str:
    return f"{SESSION_KEY_PREFIX}{conversation_id}"


def new_conversation_id() -> str:
    return str(uuid4())


def new_session() -> dict:
    return {
        "current_issue_class": None,
        "step_index": 0,
        "step_history": [],
        "clarify_count": 0,
        "resolved": False,
        "awaiting_escalation": False,
        "turns": [],
    }


def build_turn(
    role: str,
    text: str,
    image_path: str | None = None,
    ocr_text: str | None = None,
    issue_class: str | None = None,
    step: int | None = None,
) -> dict:
    return {
        "role": role,
        "text": text,
        "image_path": image_path,
        "ocr_text": ocr_text,
        "issue_class": issue_class,
        "step": step,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def _migrate_session(session: dict) -> dict:

    session.setdefault("current_issue_class", None)
    session.setdefault("step_index", 0)
    session.setdefault("step_history", [])
    session.setdefault("clarify_count", 0)
    session.setdefault("resolved", False)
    session.setdefault("awaiting_escalation", False)
    session.setdefault("turns", [])


    if not session["step_history"] and session["current_issue_class"]:
        delivered = int(session.get("step_index") or 0) + 1
        session["step_history"] = [
            {
                "step_id": f"legacy_step_{index + 1}",
                "step_number": index + 1,
                "kind": "guided_fix",
                "instruction": "(delivered before the planner upgrade)",
                "user_reply": "(not recorded)",
                "outcome": "failure",
            }
            for index in range(delivered)
        ]

    return session


async def get_session(conversation_id: str) -> dict | None:

    client = get_redis_client()
    raw = await client.get(_session_key(conversation_id))
    if raw is None:
        return None

    try:
        session = json.loads(raw)
    except (TypeError, ValueError):
        return None

    session = _migrate_session(session)

    await client.expire(_session_key(conversation_id), SESSION_TTL_SECONDS)
    return session


async def save_session(conversation_id: str, session: dict) -> None:
    client = get_redis_client()
    await client.set(
        _session_key(conversation_id),
        json.dumps(session),
        ex=SESSION_TTL_SECONDS,
    )


async def delete_session(conversation_id: str) -> None:
    client = get_redis_client()
    await client.delete(_session_key(conversation_id))


async def ping() -> bool:
    client = get_redis_client()
    return bool(await client.ping())
