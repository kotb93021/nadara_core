"""PROMPT 50D — live eval must refuse placeholder / pytest Gemini keys."""

from __future__ import annotations

import pytest

from lib.services.gemini_key_guard import gemini_key_is_usable, require_usable_gemini_key


def test_empty_key_rejected():
    assert gemini_key_is_usable("") is False
    assert gemini_key_is_usable(None) is False


def test_short_and_placeholder_rejected():
    assert gemini_key_is_usable("x") is False
    assert gemini_key_is_usable("test") is False
    assert gemini_key_is_usable("test-dummy-key-not-real") is False
    assert gemini_key_is_usable("short") is False


def test_long_real_looking_key_accepted():
    assert gemini_key_is_usable("A" * 40) is True


def test_require_raises_system_exit_on_placeholder():
    with pytest.raises(SystemExit):
        require_usable_gemini_key("x")


def test_pytest_env_rejects_test_prefixed_key(monkeypatch):
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "tests/test_foo.py::test_bar")
    assert gemini_key_is_usable("test-something-long-enough-key") is False
