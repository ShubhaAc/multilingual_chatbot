import pytest

from src.services.issue_resolution_steps import (
    get_steps_for_class,
    has_step_flow,
    load_issue_resolution_steps,
)


@pytest.fixture(autouse=True)
def _reset_steps_cache():

    load_issue_resolution_steps.cache_clear()
    yield
    load_issue_resolution_steps.cache_clear()

SAMPLE_STEPS_CSV = """issue_class,step_number,instruction,is_final,escalation_required
invalid_mpin,1,Try again carefully.,false,false
invalid_mpin,3,Contact your branch.,true,true
invalid_mpin,2,Use the Forgot MPIN option.,false,false
session_expired,1,Log in again.,true,false
unmapped_typo_class,1,Should be skipped.,false,false
"""


def _write_sample_csv(tmp_path, monkeypatch):
    csv_path = tmp_path / "issue_resolution_steps.csv"
    csv_path.write_text(SAMPLE_STEPS_CSV, encoding="utf-8")
    monkeypatch.setattr(
        "src.services.issue_resolution_steps.STEPS_KB_PATH", csv_path
    )

    load_issue_resolution_steps.cache_clear()
    return csv_path


def test_load_orders_steps_ascending_regardless_of_csv_order(tmp_path, monkeypatch):
    _write_sample_csv(tmp_path, monkeypatch)
    steps = load_issue_resolution_steps()["invalid_mpin"]
    assert [s["step_number"] for s in steps] == [1, 2, 3]


def test_only_last_step_is_flagged_final(tmp_path, monkeypatch):
    _write_sample_csv(tmp_path, monkeypatch)
    steps = load_issue_resolution_steps()["invalid_mpin"]
    assert [s["is_final"] for s in steps] == [False, False, True]


def test_only_last_step_requires_escalation(tmp_path, monkeypatch):
    _write_sample_csv(tmp_path, monkeypatch)
    steps = load_issue_resolution_steps()["invalid_mpin"]
    assert [s["escalation_required"] for s in steps] == [False, False, True]


def test_missing_escalation_column_defaults_to_false(tmp_path, monkeypatch):
    csv_path = tmp_path / "issue_resolution_steps.csv"
    csv_path.write_text(
        "issue_class,step_number,instruction,is_final\n"
        "session_expired,1,Log in again.,true\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "src.services.issue_resolution_steps.STEPS_KB_PATH", csv_path
    )
    load_issue_resolution_steps.cache_clear()

    steps = get_steps_for_class("session_expired")
    assert steps[0]["escalation_required"] is False


def test_unknown_issue_class_row_is_skipped(tmp_path, monkeypatch):
    _write_sample_csv(tmp_path, monkeypatch)
    steps = load_issue_resolution_steps()
    assert "unmapped_typo_class" not in steps


def test_single_step_class_is_final_true(tmp_path, monkeypatch):
    _write_sample_csv(tmp_path, monkeypatch)
    steps = get_steps_for_class("session_expired")
    assert len(steps) == 1
    assert steps[0]["is_final"] is True


def test_has_step_flow_true_for_seeded_class(tmp_path, monkeypatch):
    _write_sample_csv(tmp_path, monkeypatch)
    assert has_step_flow("invalid_mpin") is True


def test_has_step_flow_false_for_class_without_steps(tmp_path, monkeypatch):
    _write_sample_csv(tmp_path, monkeypatch)
    assert has_step_flow("network_issue") is False


def test_get_steps_for_class_missing_returns_empty(tmp_path, monkeypatch):
    _write_sample_csv(tmp_path, monkeypatch)
    assert get_steps_for_class("nonexistent_class") == []


def test_repeated_calls_are_served_from_cache_not_reread_from_disk(tmp_path, monkeypatch):

    csv_path = _write_sample_csv(tmp_path, monkeypatch)

    first = load_issue_resolution_steps()
    csv_path.unlink()  # if the second call touched disk, this would now raise

    second = load_issue_resolution_steps()
    assert second is first  # lru_cache returns the exact same object


def test_real_seeded_csv_loads_pilot_classes():

    load_issue_resolution_steps.cache_clear()

    steps = load_issue_resolution_steps()
    for issue_class in ("invalid_mpin", "device_binding_issue", "network_issue"):
        assert issue_class in steps
        assert steps[issue_class][-1]["is_final"] is True
        assert steps[issue_class][-1]["escalation_required"] is True
        assert [s["step_number"] for s in steps[issue_class]] == list(
            range(1, len(steps[issue_class]) + 1)
        )