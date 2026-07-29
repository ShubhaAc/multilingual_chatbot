from src.services.ocr_extraction import normalize_text, strip_status_bar_noise


def test_normalize_lowercases_and_strips_punctuation():
    raw = "Invalid MPIN! Please try again."
    assert normalize_text(raw) == "invalid mpin please try again"


def test_normalize_removes_timestamp():
    raw = "9:41 AM Invalid MPIN"
    result = normalize_text(raw)
    assert "9:41" not in result
    assert "invalid mpin" in result


def test_normalize_removes_battery_percentage():
    raw = "100% Invalid MPIN"
    result = normalize_text(raw)
    assert "100" not in result
    assert "invalid mpin" in result


def test_normalize_removes_network_indicators():
    raw = "4G Invalid MPIN"
    result = normalize_text(raw)
    assert "4g" not in result
    assert "invalid mpin" in result


def test_strip_status_bar_noise_leaves_message_intact():
    raw = "9:41 AM  100%  4G  Session Expired"
    cleaned = strip_status_bar_noise(raw)
    assert "Session Expired" in cleaned


def test_normalize_collapses_whitespace():
    raw = "invalid   mpin\n\nerror"
    assert normalize_text(raw) == "invalid mpin error"