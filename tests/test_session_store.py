import asyncio

from src.services.session_store import (
    build_turn,
    delete_session,
    get_redis_client,
    get_session,
    new_conversation_id,
    new_session,
    ping,
    save_session,
)


_loop = asyncio.new_event_loop()


def run(coro):
    return _loop.run_until_complete(coro)


def test_ping_succeeds_against_local_redis():
    assert run(ping()) is True


def test_new_session_has_expected_shape():
    session = new_session()
    assert session == {
        "current_issue_class": None,
        "step_index": 0,
        "resolved": False,
        "turns": [],
    }


def test_save_and_get_session_round_trips():
    async def _run():
        conversation_id = new_conversation_id()
        session = new_session()
        session["current_issue_class"] = "invalid_mpin"
        session["step_index"] = 1
        session["turns"].append(
            build_turn("user", "my mpin is invalid", issue_class="invalid_mpin", step=1)
        )

        await save_session(conversation_id, session)
        loaded = await get_session(conversation_id)

        await delete_session(conversation_id)
        return loaded

    loaded = run(_run())
    assert loaded["current_issue_class"] == "invalid_mpin"
    assert loaded["step_index"] == 1
    assert len(loaded["turns"]) == 1
    assert loaded["turns"][0]["role"] == "user"
    assert loaded["turns"][0]["text"] == "my mpin is invalid"


def test_get_session_returns_none_for_missing_conversation():
    result = run(get_session(new_conversation_id()))
    assert result is None


def test_get_session_refreshes_ttl():
    async def _run():
        conversation_id = new_conversation_id()
        await save_session(conversation_id, new_session())

        client = get_redis_client()
        ttl_after_save = await client.ttl(f"conv:{conversation_id}")

        await client.expire(f"conv:{conversation_id}", 5)
        ttl_after_shrink = await client.ttl(f"conv:{conversation_id}")

        await get_session(conversation_id)
        ttl_after_read = await client.ttl(f"conv:{conversation_id}")

        await delete_session(conversation_id)
        return ttl_after_save, ttl_after_shrink, ttl_after_read

    ttl_after_save, ttl_after_shrink, ttl_after_read = run(_run())
    assert ttl_after_save > 5
    assert ttl_after_shrink <= 5
    assert ttl_after_read > 5


def test_delete_session_removes_it():
    async def _run():
        conversation_id = new_conversation_id()
        await save_session(conversation_id, new_session())
        await delete_session(conversation_id)
        return await get_session(conversation_id)

    assert run(_run()) is None


def test_build_turn_sets_all_fields_and_timestamp():
    turn = build_turn(
        "bot",
        "Please try again.",
        image_path="/uploads/x.png",
        ocr_text="invalid mpin",
        issue_class="invalid_mpin",
        step=1,
    )
    assert turn["role"] == "bot"
    assert turn["text"] == "Please try again."
    assert turn["image_path"] == "/uploads/x.png"
    assert turn["ocr_text"] == "invalid mpin"
    assert turn["issue_class"] == "invalid_mpin"
    assert turn["step"] == 1
    assert "timestamp" in turn and turn["timestamp"]