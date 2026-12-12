"""Real-Time Voice Pipeline & Conversational Session Manager for ROXI.
Manages continuous voice sessions, streaming speech-to-text, sentence-by-sentence TTS,
instant barge-in interruption, and accurate per-stage latency benchmarking.
"""
from __future__ import annotations

import asyncio
import base64
import os
import struct
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger
from app.integrations.voice import clean_text_for_speech, speak_to_mp3, transcribe_file
from app.models.base import ChatMessage
from app.models.router import ModelRouter
from app.voice.chunker import StreamingSentenceChunker
from app.voice.commands import get_voice_command_dispatcher

log = get_logger("voice.pipeline")


@dataclass
class LatencyBenchmark:
    vad_time_ms: float = 0.0
    stt_time_ms: float = 0.0
    first_token_time_ms: float = 0.0
    first_audio_time_ms: float = 0.0
    total_generation_time_ms: float = 0.0
    total_response_duration_ms: float = 0.0
    interruption_latency_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "vad_ms": round(self.vad_time_ms, 1),
            "stt_ms": round(self.stt_time_ms, 1),
            "first_token_ms": round(self.first_token_time_ms, 1),
            "first_audio_ms": round(self.first_audio_time_ms, 1),
            "generation_ms": round(self.total_generation_time_ms, 1),
            "total_ms": round(self.total_response_duration_ms, 1),
        }


class RealTimeVoiceSession:
    """Coordinates a live full-duplex voice conversation session with barge-in support."""

    def __init__(self, router: ModelRouter | None = None) -> None:
        self.router = router or ModelRouter()
        self.dispatcher = get_voice_command_dispatcher()
        self.state: str = "IDLE"  # IDLE, LISTENING, TRANSCRIBING, THINKING, SPEAKING, EXECUTING, INTERRUPTED, ERROR
        self.active: bool = False
        self.benchmarks: LatencyBenchmark = LatencyBenchmark()
        self._current_gen_task: asyncio.Task | None = None
        self._current_tts_task: asyncio.Task | None = None
        self._speech_end_ts: float = 0.0
        self._chunk_index: int = 0
        self._interrupted: bool = False

    def start_session(self) -> dict[str, Any]:
        self.active = True
        self.state = "LISTENING"
        self._interrupted = False
        log.info("Started real-time conversational voice session.")
        return {"status": "ACTIVE", "state": self.state, "mode": self.router.intelligence_mode}

    def end_session(self) -> dict[str, Any]:
        self.interrupt()
        self.active = False
        self.state = "IDLE"
        log.info("Ended real-time conversational voice session.")
        return {"status": "INACTIVE", "state": self.state}

    def interrupt(self) -> dict[str, Any]:
        """Trigger immediate barge-in interruption. Cancels active generation and TTS."""
        t0 = time.time()
        self._interrupted = True
        if self._current_gen_task and not self._current_gen_task.done():
            self._current_gen_task.cancel()
        if self._current_tts_task and not self._current_tts_task.done():
            self._current_tts_task.cancel()

        self.state = "INTERRUPTED"
        elapsed_ms = (time.time() - t0) * 1000.0
        self.benchmarks.interruption_latency_ms = elapsed_ms
        log.info("Voice session interrupted in %.1fms", elapsed_ms)
        return {"status": "INTERRUPTED", "latency_ms": elapsed_ms}

    async def process_voice_audio(
        self,
        audio_bytes: bytes,
        send_fn: Callable[[dict[str, Any]], Any],
        system_instruction: str = "",
        voice_params: tuple[str, str, str, str] | None = None,
    ) -> None:
        """Full pipeline: audio bytes -> STT -> Command/LLM -> Streaming TTS Chunks."""
        if not audio_bytes:
            return

        self._speech_end_ts = time.time()
        self._interrupted = False
        self._chunk_index = 0
        self.state = "TRANSCRIBING"
        await send_fn({"type": "roxi:voice_state", "state": "transcribing"})

        # 1. Speech to Text via Faster-Whisper
        t_stt_start = time.time()
        transcribed_text = ""
        audio_suffix = ".wav" if audio_bytes[:4] == b"RIFF" else ".webm"
        with tempfile.NamedTemporaryFile(suffix=audio_suffix, delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name

        try:
            transcribed_text = await asyncio.to_thread(transcribe_file, tmp_path)
        except Exception as stt_err:
            log.error("STT error in voice pipeline: %s", stt_err)
            self.state = "ERROR"
            await send_fn({"type": "roxi:voice_state", "state": "error", "error": str(stt_err)})
            return
        finally:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

        stt_time_ms = (time.time() - t_stt_start) * 1000.0
        self.benchmarks.stt_time_ms = stt_time_ms
        log.info("Voice transcribed in %.1fms: '%s'", stt_time_ms, transcribed_text)

        # Ignore empty audio or common Whisper hallucination artifacts
        cleaned_input = transcribed_text.strip().strip(".?!")
        if not cleaned_input or cleaned_input in (
            "[inaudible]", "Thank you.", "Thanks for watching.", "Subtitles by", "MBC"
        ):
            self.state = "LISTENING" if self.active else "IDLE"
            await send_fn({"type": "roxi:voice_state", "state": self.state.lower()})
            return

        # Broadcast recognized user transcript
        await send_fn({
            "type": "roxi:user_speech",
            "text": transcribed_text,
            "stt_ms": stt_time_ms,
        })

        # 2. Check Natural Language Computer Command Dispatcher first!
        if self.dispatcher.is_computer_command(transcribed_text):
            self.state = "EXECUTING"
            await send_fn({"type": "roxi:voice_state", "state": "executing"})
            cmd_res = await asyncio.to_thread(self.dispatcher.execute_voice_command, transcribed_text)
            if cmd_res:
                reply_text = cmd_res.get("speech", "Action completed.")
                await send_fn({
                    "type": "roxi:command_executed",
                    "action": cmd_res.get("action"),
                    "verified": cmd_res.get("verified", False),
                    "speech": reply_text,
                })
                # Synthesize and speak verification response
                await self._synthesize_and_stream_chunk(reply_text, send_fn, voice_params, is_final=True)
                self.state = "LISTENING" if self.active else "IDLE"
                await send_fn({"type": "roxi:voice_state", "state": self.state.lower()})
                return

        # 2b. Check JARVIS / FRIDAY desktop tool execution for non-regex window/folder phrasing
        try:
            from app.agents.jarvis import get_jarvis_orchestrator
            orch = get_jarvis_orchestrator()
            lead_agent, _ = orch.classify_request(transcribed_text)
            if lead_agent == "friday":
                self.state = "EXECUTING"
                await send_fn({"type": "roxi:voice_state", "state": "executing"})
                step_res = await asyncio.to_thread(orch.run_agent_step, "friday", transcribed_text)
                reply_text = step_res.get("text", "Done.")
                await send_fn({
                    "type": "roxi:command_executed",
                    "action": "friday_tool",
                    "verified": True,
                    "speech": reply_text,
                })
                await self._synthesize_and_stream_chunk(reply_text, send_fn, voice_params, is_final=True)
                self.state = "LISTENING" if self.active else "IDLE"
                await send_fn({"type": "roxi:voice_state", "state": self.state.lower()})
                return
        except Exception as orch_err:
            log.debug("FRIDAY tool routing skipped: %s", orch_err)

        # 3. Conversational Response Generation (LLM Streaming + Streaming TTS)
        self.state = "THINKING"
        await send_fn({"type": "roxi:voice_state", "state": "thinking"})

        mode = self.router.detect_mode(transcribed_text)
        mode_instruction = self.router.get_mode_instruction(transcribed_text)
        combined_instruction = f"{system_instruction}\n\n{mode_instruction}".strip()

        messages = [
            ChatMessage(role="system", content=combined_instruction),
            ChatMessage(role="user", content=transcribed_text),
        ]

        chunker = StreamingSentenceChunker(min_words_first_chunk=3)
        stream_id = f"voice_{int(time.time() * 1000)}"
        full_response_text = ""
        first_token_recorded = False

        def _token_generator():
            return self.router.stream_chat(messages, user_text=transcribed_text)

        t_gen_start = time.time()
        try:
            tokens_iter = await asyncio.to_thread(_token_generator)
            for token in tokens_iter:
                if self._interrupted:
                    log.info("Response generation cancelled due to user interruption.")
                    break

                if token:
                    if not first_token_recorded:
                        first_token_recorded = True
                        self.benchmarks.first_token_time_ms = (time.time() - self._speech_end_ts) * 1000.0

                    full_response_text += token
                    await send_fn({"type": "roxi:token", "stream_id": stream_id, "text": token})

                    # Feed sentence chunker
                    for sentence in chunker.feed(token):
                        if self._interrupted:
                            break
                        await self._synthesize_and_stream_chunk(sentence, send_fn, voice_params, is_final=False)

            # Flush remaining tokens
            if not self._interrupted:
                for sentence in chunker.flush():
                    await self._synthesize_and_stream_chunk(sentence, send_fn, voice_params, is_final=True)

        except asyncio.CancelledError:
            log.info("Generation task cancelled by user interruption.")
            return
        except Exception as gen_err:
            log.error("Generation error in voice pipeline: %s", gen_err)
            self.state = "ERROR"
            await send_fn({"type": "roxi:voice_state", "state": "error", "error": str(gen_err)})
            return

        self.benchmarks.total_generation_time_ms = (time.time() - t_gen_start) * 1000.0
        self.benchmarks.total_response_duration_ms = (time.time() - self._speech_end_ts) * 1000.0

        # Broadcast completion with benchmark telemetry
        await send_fn({
            "type": "roxi:voice_response_complete",
            "stream_id": stream_id,
            "full_text": full_response_text,
            "mode": mode,
            "benchmarks": self.benchmarks.to_dict(),
        })

        if not self._interrupted:
            self.state = "LISTENING" if self.active else "IDLE"
            await send_fn({"type": "roxi:voice_state", "state": self.state.lower()})

    async def _synthesize_and_stream_chunk(
        self,
        sentence: str,
        send_fn: Callable[[dict[str, Any]], Any],
        voice_params: tuple[str, str, str, str] | None,
        is_final: bool = False,
    ) -> None:
        """Synthesize a single sentence chunk and stream audio MP3 immediately."""
        if not sentence or self._interrupted:
            return

        self.state = "SPEAKING"
        await send_fn({"type": "roxi:voice_state", "state": "speaking"})

        t0 = time.time()
        media_dir = PROJECT_ROOT / "data" / "media"
        media_dir.mkdir(parents=True, exist_ok=True)
        chunk_mp3 = media_dir / f"chunk_{int(time.time() * 1000)}_{self._chunk_index}.mp3"
        self._chunk_index += 1

        voice_name, rate, pitch, volume = voice_params or ("en-IN-NeerjaNeural", "-4%", "+0Hz", "+0%")

        try:
            await asyncio.to_thread(
                speak_to_mp3,
                sentence,
                chunk_mp3,
                voice=voice_name,
                rate=rate,
                pitch=pitch,
                volume=volume,
            )

            if chunk_mp3.is_file() and chunk_mp3.stat().st_size > 0:
                b64_audio = base64.b64encode(chunk_mp3.read_bytes()).decode("ascii")

                # Track first audio chunk latency
                if self.benchmarks.first_audio_time_ms == 0.0:
                    self.benchmarks.first_audio_time_ms = (time.time() - self._speech_end_ts) * 1000.0
                    log.info("First voice response chunk produced in %.1fms", self.benchmarks.first_audio_time_ms)

                await send_fn({
                    "type": "roxi:audio_chunk",
                    "chunk_index": self._chunk_index,
                    "text": sentence,
                    "audio_base64": b64_audio,
                    "is_final": is_final,
                })
        except Exception as tts_err:
            log.warning("Streaming TTS chunk synthesis failed: %s", tts_err)
        finally:
            try:
                chunk_mp3.unlink(missing_ok=True)
            except Exception:
                pass


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Wrap raw 16-bit signed LE mono PCM bytes in a canonical RIFF/WAVE header."""
    data_len = len(pcm_bytes)
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_len,
        b"WAVE",
        b"fmt ",
        16,
        1,
        1,
        sample_rate,
        sample_rate * 2,
        2,
        16,
        b"data",
        data_len,
    )
    return header + pcm_bytes


class LocalContinuousVoiceRunner:
    """Hands-free offline voice mode powered by continuous WebRTC VAD + Faster-Whisper + Edge-TTS."""

    def __init__(
        self,
        voice_session: RealTimeVoiceSession | None = None,
        silence_threshold_ms: int = 600,
    ) -> None:
        from app.voice.vad import VoiceActivityDetector

        self.voice_session = voice_session or RealTimeVoiceSession()
        self.vad = VoiceActivityDetector(
            sample_rate=16000,
            frame_duration_ms=30,
            aggressiveness=2,
            silence_threshold_ms=silence_threshold_ms,
            energy_threshold=260.0,
        )
        self.active: bool = False
        self._send_fn: Callable[[dict[str, Any]], Any] | None = None
        self._system_instruction: str = ""
        self._voice_params: tuple[str, str, str, str] | None = None
        self._utterance_task: asyncio.Task[Any] | None = None

    async def start(
        self,
        send_fn: Callable[[dict[str, Any]], Any],
        system_instruction: str = "",
        voice_params: tuple[str, str, str, str] | None = None,
    ) -> None:
        if self.active:
            await self.stop()
        self.vad.reset()
        self._send_fn = send_fn
        self._system_instruction = system_instruction
        self._voice_params = voice_params
        self.active = True
        self.voice_session.start_session()
        await self._emit({
            "type": "roxi:live_session_status",
            "active": True,
            "provider": "local_vad",
            "state": "listening",
        })

    async def stop(self) -> None:
        was_active = self.active
        self.active = False
        if self._utterance_task and not self._utterance_task.done():
            self._utterance_task.cancel()
            try:
                await self._utterance_task
            except (asyncio.CancelledError, Exception):
                pass
        self._utterance_task = None
        self.vad.reset()
        self.voice_session.end_session()
        if was_active:
            await self._emit({
                "type": "roxi:live_session_status",
                "active": False,
                "provider": "local_vad",
                "state": "idle",
            })

    async def feed_pcm(self, pcm_bytes: bytes, sample_rate: int = 16000) -> bool:
        """Ingest continuous 16 kHz Int16 PCM frames; endpoint utterances automatically via VAD."""
        if not self.active or not pcm_bytes:
            return False

        barge_in_triggered = False

        def _on_onset() -> None:
            nonlocal barge_in_triggered
            if self.voice_session.state in ("SPEAKING", "THINKING", "EXECUTING"):
                barge_in_triggered = True

        utterance_pcm = self.vad.process_chunk(pcm_bytes, on_speech_start=_on_onset)

        if barge_in_triggered:
            self.voice_session.interrupt()
            if self._utterance_task and not self._utterance_task.done():
                self._utterance_task.cancel()
            await self._emit({"type": "roxi:voice_interrupted"})
            await self._emit({"type": "roxi:voice_state", "state": "listening"})

        if utterance_pcm and len(utterance_pcm) >= 3200:
            wav_bytes = pcm16_to_wav(utterance_pcm, sample_rate=sample_rate)
            # Cancel any previous finished/stalled utterance cleanly before spawning new turn
            if self._utterance_task and not self._utterance_task.done():
                self._utterance_task.cancel()
            self._utterance_task = asyncio.create_task(self._process_turn(wav_bytes))
            return True

        return False

    async def _process_turn(self, wav_bytes: bytes) -> None:
        if not self.active or not self._send_fn:
            return
        try:
            await self.voice_session.process_voice_audio(
                wav_bytes,
                send_fn=self._emit,
                system_instruction=self._system_instruction,
                voice_params=self._voice_params,
            )
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            log.error("Local continuous voice turn failed: %s", exc)
            if self.active:
                await self._emit({"type": "roxi:voice_state", "state": "listening"})

    async def _emit(self, payload: dict[str, Any]) -> None:
        if self._send_fn is None:
            return
        try:
            await self._send_fn(payload)
        except Exception:
            pass
