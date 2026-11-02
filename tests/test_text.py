import pytest

from voice_transcript.text import split_text


def test_short_text_is_single_chunk() -> None:
    assert split_text("hello", 10) == ["hello"]


def test_empty_text_returns_no_chunks() -> None:
    assert split_text("   ", 10) == []


def test_splits_on_newline() -> None:
    text = "a" * 5 + "\n" + "b" * 5

    assert split_text(text, 6) == ["a" * 5, "b" * 5]


def test_splits_on_space() -> None:
    assert split_text("hello world", 6) == ["hello", "world"]


def test_hard_splits_long_word() -> None:
    assert split_text("a" * 12, 5) == ["aaaaa", "aaaaa", "aa"]


def test_chunks_never_exceed_limit() -> None:
    text = "word " * 100

    chunks = split_text(text, 20)

    assert all(len(chunk) <= 20 for chunk in chunks)
    assert " ".join(chunks).split() == text.split()


def test_rejects_non_positive_limit() -> None:
    with pytest.raises(ValueError):
        split_text("hello", 0)
