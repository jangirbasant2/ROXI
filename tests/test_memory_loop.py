"""Memory refuses secrets; loop parses tool calls."""
import tempfile
from pathlib import Path

from app.core.loop import parse_tool_calls
from app.memory.store import LongTermMemory


def test_memory_refuses_secrets():
    with tempfile.TemporaryDirectory() as d:
        m = LongTermMemory(path=Path(d) / "m.json")
        out = m.remember("my api_key = ABCD1234")
        assert "REFUSED" in out
        assert m.list() == "(no long-term memories)"


def test_memory_roundtrip_and_forget():
    with tempfile.TemporaryDirectory() as d:
        m = LongTermMemory(path=Path(d) / "m.json")
        assert "OK" in m.remember("user prefers dark mode", kind="preference")
        assert "dark mode" in m.list()
        assert "dark mode" in m.search("dark")
        assert "OK" in m.forget(1)


def test_tool_call_parsing():
    text = 'Let me check. [[tool:file_list {"path": "."}]] done.'
    calls = parse_tool_calls(text)
    assert calls == [("file_list", {"path": "."})]


def test_tool_call_parsing_short_form():
    # Small local models often drop the 'tool:' prefix — accept both.
    calls = parse_tool_calls('[[file_list {"path": "."}]]')
    assert calls == [("file_list", {"path": "."})]
