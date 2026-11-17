"""Tests for ROXI performance, intelligence routing, voice, and multimodal optimization."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.integrations.voice import (
    clean_text_for_speech,
    detect_voice_for_text,
    extract_first_sentence,
    get_whisper_model,
)
from app.media.imagegen import clean_image_prompt, generate_image
from app.models.base import ChatMessage
from app.models.ollama_provider import OllamaProvider
from app.models.router import ModelRouter
from app.models.thinking import ThinkingStreamFilter
from app.tools.registry import ToolRegistry
from app.tools.imagegen import register_image_tools


# --- 1. AI Response Streaming & Filtering ---

def test_ollama_stream_chat_filters_thinking():
    raw_chunks = [
        "<think>", "Analyzing ", "user ", "query...", "</think>",
        "Hello! ", "I am ", "ROXI."
    ]
    filt = ThinkingStreamFilter()
    cleaned = []
    for c in raw_chunks:
        token = filt.feed(c)
        if token:
            cleaned.append(token)
    tail = filt.finish()
    if tail:
        cleaned.append(tail)

    full = "".join(cleaned)
    assert full == "Hello! I am ROXI."
    assert "Analyzing" not in full
    assert "<think>" not in full


def test_ollama_stream_chat_mocked_network():
    provider = OllamaProvider(host="http://localhost:11434")
    mock_response = MagicMock()
    mock_response.iter_lines.return_value = [
        b'{"message": {"content": "Namaste! "}}',
        b'{"message": {"content": "Kaise "}}',
        b'{"message": {"content": "hain aap?"}}',
    ]
    mock_response.raise_for_status = MagicMock()

    with patch("requests.post", return_value=mock_response):
        chunks = list(provider.stream_chat([ChatMessage("user", "hi")]))
        assert "".join(chunks) == "Namaste! Kaise hain aap?"


# --- 2. Task-Based Model Selection ---

def test_router_select_local_model():
    router = ModelRouter()
    # Mock installed models list
    installed = ["qwen2.5:1.5b", "qwen3:4b", "qwen2.5-coder:7b", "moondream:latest"]
    with patch.object(router, "get_installed_models", return_value=installed):
        # Coding
        code_model = router.select_local_model("Write a python function to parse json")
        assert "coder" in code_model

        # Reasoning
        reason_model = router.select_local_model("Derive the Carnot efficiency step by step")
        assert "qwen3:4b" in reason_model

        # Fast Chat
        chat_model = router.select_local_model("Hello, how are you?")
        assert "qwen2.5:1.5b" in chat_model


# --- 3. Speech Processing & Voice Quality ---

def test_clean_text_for_speech():
    raw = (
        "# Heading\n"
        "Hello **ROXI**! Here is `code` and a [link](https://example.com/test). "
        "AI is awesome! e.g. for Python. 🙂"
    )
    cleaned = clean_text_for_speech(raw)
    assert "**" not in cleaned
    assert "#" not in cleaned
    assert "`" not in cleaned
    assert "https://" not in cleaned
    assert "A.I." in cleaned
    assert "for example" in cleaned
    assert "🙂" not in cleaned


def test_detect_voice_for_text():
    # Hindi / Hinglish
    hindi_text = "Namaste dosto, main aapka personal AI assistant hoon. Aaj kya seekhenge?"
    assert detect_voice_for_text(hindi_text) == "hi-IN-SwaraNeural"

    # English
    english_text = "Hello there! The system optimization is complete and ready to test."
    assert detect_voice_for_text(english_text) == "en-IN-NeerjaNeural"


def test_extract_first_sentence_for_streaming():
    text = "Namaste! Main ROXI hoon. Aap kya sikhna chahte hain?"
    first, rem = extract_first_sentence(text)
    assert first == "Namaste!"
    assert rem == "Main ROXI hoon. Aap kya sikhna chahte hain?"

    single = "Just one sentence"
    s_first, s_rem = extract_first_sentence(single)
    assert s_first == "Just one sentence"
    assert s_rem == ""


def test_whisper_caching_singleton():
    # Verify get_whisper_model returns the same instance
    mock_model = MagicMock()
    with patch("app.integrations.voice._WHISPER_INSTANCE", mock_model):
        with patch("app.integrations.voice._WHISPER_MODEL_NAME", "base"):
            m1 = get_whisper_model()
            m2 = get_whisper_model()
            assert m1 is m2


# --- 4. Image Generation Provider & Tools ---

def test_clean_image_prompt():
    raw1 = "Generate an image of a futuristic BMW M4 in a cyberpunk city"
    assert clean_image_prompt(raw1) == "a futuristic BMW M4 in a cyberpunk city"

    raw2 = "Ek sports car ki photo banao"
    assert "car" in clean_image_prompt(raw2)


def test_image_tool_registration():
    reg = ToolRegistry()
    register_image_tools(reg)
    assert "image_generate" in reg.names()
    tool = reg.get("image_generate")
    assert "prompt" in tool.parameters


def test_image_generation_execution(tmp_path, monkeypatch):
    from app.media import imagegen
    monkeypatch.setattr(imagegen, "PROJECT_ROOT", tmp_path)

    # Mock provider returning valid jpeg header bytes
    mock_provider = MagicMock()
    mock_provider.name = "mock"
    mock_provider.generate.return_value = b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"\x00" * 1000

    with patch("app.media.imagegen.get_active_provider", return_value=mock_provider):
        out = generate_image("a futuristic laboratory", size="1:1")
        assert out.is_file()
        assert out.stat().st_size > 1000


# --- 5. Timeout & Error Resilience ---

def test_ollama_timeout_handling():
    provider = OllamaProvider(host="http://localhost:11434", timeout=1)
    import requests
    with patch("requests.post", side_effect=requests.Timeout("Connection timed out")):
        with pytest.raises(RuntimeError, match="timed out"):
            provider.chat([ChatMessage("user", "test")])
