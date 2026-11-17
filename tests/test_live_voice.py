"""Unit tests for ROXI Real-Time Voice Pipeline, VAD, Sentence Chunker, and Barge-In."""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from app.voice.chunker import StreamingSentenceChunker
from app.voice.vad import VoiceActivityDetector
from app.voice.pipeline import RealTimeVoiceSession, LatencyBenchmark


def test_streaming_sentence_chunker_delimiters():
    chunker = StreamingSentenceChunker(min_words_first_chunk=1)

    tokens = ["Hello", " world", "!", " How", " are", " you", " doing", " today", "?", " I", " am", " fine", "."]
    chunks = []
    for token in tokens:
        for sentence in chunker.feed(token):
            chunks.append(sentence)
    for remaining in chunker.flush():
        chunks.append(remaining)

    assert len(chunks) == 3
    assert chunks[0] == "Hello world!"
    assert chunks[1] == "How are you doing today?"
    assert chunks[2] == "I am fine."


def test_sentence_chunker_flush_without_trailing_delimiter():
    chunker = StreamingSentenceChunker()
    tokens = ["This", " is", " an", " incomplete", " thought"]
    chunks = []
    for t in tokens:
        for sentence in chunker.feed(t):
            chunks.append(sentence)

    assert len(chunks) == 0  # no delimiter yet

    for flushed in chunker.flush():
        chunks.append(flushed)

    assert len(chunks) == 1
    assert chunks[0] == "This is an incomplete thought"


def test_voice_activity_detector_frame_analysis():
    vad = VoiceActivityDetector(sample_rate=16000, frame_duration_ms=30)
    assert vad.frame_size == 960

    # Silent PCM audio frame (all zeros)
    silence_frame = b"\x00" * 960
    assert not vad.is_speech_frame(silence_frame)

    # Audio chunk processing
    chunk = b"\x00" * 1920
    assert vad.process_chunk(chunk) is None


def test_real_time_voice_session_lifecycle():
    session = RealTimeVoiceSession()
    assert session.state == "IDLE"
    assert not session.active

    # Start session
    start_info = session.start_session()
    assert session.active is True
    assert session.state == "LISTENING"
    assert start_info["status"] == "ACTIVE"

    # End session
    end_info = session.end_session()
    assert session.active is False
    assert session.state == "IDLE"
    assert end_info["status"] == "INACTIVE"


def test_barge_in_interruption_latency():
    session = RealTimeVoiceSession()
    session.start_session()
    session.state = "SPEAKING"

    # Mock active tasks
    async def dummy_coro():
        await asyncio.sleep(10)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    task1 = loop.create_task(dummy_coro())
    task2 = loop.create_task(dummy_coro())
    session._current_gen_task = task1
    session._current_tts_task = task2

    # Trigger instant interruption
    res = session.interrupt()
    assert res["status"] == "INTERRUPTED"
    assert session.state == "INTERRUPTED"
    assert task1.cancelling() > 0 or task1.cancelled()
    assert task2.cancelling() > 0 or task2.cancelled()
    assert res["latency_ms"] < 50.0  # sub-50ms instant cancel
    assert session.benchmarks.interruption_latency_ms < 50.0

    # Clean up tasks in loop
    try:
        loop.run_until_complete(asyncio.gather(task1, task2, return_exceptions=True))
    except Exception:
        pass
    loop.close()


def test_latency_benchmark_dataclass():
    b = LatencyBenchmark(
        vad_time_ms=12.4,
        stt_time_ms=280.5,
        first_token_time_ms=320.1,
        first_audio_time_ms=950.0,
        total_generation_time_ms=1100.0,
        total_response_duration_ms=1250.0,
    )
    d = b.to_dict()
    assert d["vad_ms"] == 12.4
    assert d["stt_ms"] == 280.5
    assert d["first_token_ms"] == 320.1
    assert d["first_audio_ms"] == 950.0
    assert d["total_ms"] == 1250.0
