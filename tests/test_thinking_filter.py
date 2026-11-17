"""Unit tests for ThinkingStreamFilter and strip_think covering all streaming and non-streaming edge cases."""
from __future__ import annotations

import pytest

from app.models.thinking import ThinkingStreamFilter, strip_think


def _stream_chunks(text: str, chunk_size: int = 5) -> list[str]:
    return [text[i:i + chunk_size] for i in range(0, len(text), chunk_size)]


def test_scenario_1_normal_response_without_thinking():
    filt = ThinkingStreamFilter()
    text = "Normal response about thermodynamics without any thinking tags."
    chunks = _stream_chunks(text, chunk_size=7)
    res = "".join(filt.feed(c) for c in chunks) + filt.finish()
    assert res == text


def test_scenario_2_complete_think_block():
    filt = ThinkingStreamFilter()
    text = "<think>\nLet me analyze the problem...\nInternal reasoning.\n</think>\n\nFinal answer goes here."
    chunks = _stream_chunks(text, chunk_size=8)
    res = "".join(filt.feed(c) for c in chunks) + filt.finish()
    assert "reasoning" not in res.lower()
    assert res == "Final answer goes here."


def test_scenario_3_tags_split_across_chunks():
    filt = ThinkingStreamFilter()
    tokens = ["<", "th", "ink>", "internal thought", "</", "th", "in", "k>", "Visible output."]
    res = "".join(filt.feed(t) for t in tokens) + filt.finish()
    assert "internal" not in res
    assert res == "Visible output."


def test_scenario_4_multiple_reasoning_blocks():
    filt = ThinkingStreamFilter()
    tokens = [
        "<think>r1</think>Part 1. ",
        "<think>r2</think>",
        "Part 2. ",
        "<think>", "r3", "</think>",
        "Part 3.",
    ]
    res = "".join(filt.feed(t) for t in tokens) + filt.finish()
    assert "r1" not in res and "r2" not in res and "r3" not in res
    assert res == "Part 1. Part 2. Part 3."


def test_scenario_5_empty_thinking_block():
    filt = ThinkingStreamFilter()
    tokens = ["<think></think>Direct answer."]
    res = "".join(filt.feed(t) for t in tokens) + filt.finish()
    assert res == "Direct answer."


def test_scenario_6_incomplete_opening_tag_at_end():
    filt = ThinkingStreamFilter()
    tokens = ["Mathematical expression: x < thi"]
    res = "".join(filt.feed(t) for t in tokens) + filt.finish()
    assert res == "Mathematical expression: x < thi"


def test_scenario_7_incomplete_closing_tag_at_end():
    filt = ThinkingStreamFilter()
    tokens = ["<think>Reasoning in progress... </thi"]
    res = "".join(filt.feed(t) for t in tokens) + filt.finish()
    assert res == ""


def test_scenario_8_empty_stream():
    filt = ThinkingStreamFilter()
    assert filt.feed("") == ""
    assert filt.finish() == ""


def test_scenario_9_unicode_and_multiline():
    filt = ThinkingStreamFilter()
    text = (
        "<think>\n"
        "विचार कर रहा हूँ...\n"
        "दूसरा नियम स्पष्ट करना है।\n"
        "</think>\n\n"
        "ऊष्मागतिकी का द्वितीय नियम: किसी विलगित निकाय की एंट्रॉपी हमेशा बढ़ती है।"
    )
    chunks = _stream_chunks(text, chunk_size=6)
    res = "".join(filt.feed(c) for c in chunks) + filt.finish()
    assert "विचार" not in res
    assert "निकाय की एंट्रॉपी हमेशा बढ़ती है" in res


def test_scenario_10_answer_immediately_following_close_tag():
    filt = ThinkingStreamFilter()
    text = "<think>reason</think>ImmediateAnswer"
    chunks = _stream_chunks(text, chunk_size=4)
    res = "".join(filt.feed(c) for c in chunks) + filt.finish()
    assert "reason" not in res
    assert res == "ImmediateAnswer"


def test_scenario_11_orphan_close_tag_split():
    filt = ThinkingStreamFilter()
    tokens = ["Let me think...\n", "</", "think>\n\n", "The answer is 42."]
    res = "".join(filt.feed(t) for t in tokens) + filt.finish()
    assert "think" not in res
    assert res == "The answer is 42."


def test_scenario_12_strip_think_function():
    assert strip_think("<think>reason</think>Answer") == "Answer"
    assert strip_think("reason\n</think>\n\nAnswer") == "Answer"
    assert strip_think("No thinking") == "No thinking"
    assert strip_think("") == ""
