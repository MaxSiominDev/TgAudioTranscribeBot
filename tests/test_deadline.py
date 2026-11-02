import pytest

from voice_transcript.deadline import Deadline, timeout_for
from voice_transcript.service import FINAL_MESSAGE_BUDGET_SECONDS, HANDLER_BUDGET_SECONDS


def test_deadline_is_not_expired_initially() -> None:
    deadline = Deadline.after(10)

    assert not deadline.expired()
    assert deadline.remaining() > 0


def test_deadline_expires() -> None:
    deadline = Deadline.after(-1)

    assert deadline.expired()
    assert deadline.remaining() == 0


def test_timeout_for_without_deadline() -> None:
    assert timeout_for((5, 30), None) == (5, 30)


def test_timeout_for_clamps_to_deadline() -> None:
    connect, read = timeout_for((5, 30), Deadline.after(1))

    assert 0 < connect <= 1
    assert 0 < read <= 1


def test_timeout_for_expired_deadline() -> None:
    with pytest.raises(TimeoutError):
        timeout_for((5, 30), Deadline.after(-1))


def test_budget_constants_fit_function_timeout() -> None:
    assert HANDLER_BUDGET_SECONDS < 900
    assert HANDLER_BUDGET_SECONDS + FINAL_MESSAGE_BUDGET_SECONDS <= 900 - 60
