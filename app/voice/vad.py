"""Voice Activity Detection (VAD) & Continuous Speech Frame Processor for ROXI.
Provides low-latency speech onset and silence/pause detection using WebRTC VAD
with energy-based fallback and ring-buffered pre-speech capture.
"""
from __future__ import annotations

import collections
import math
import struct
from typing import Callable

from app.core.logger import get_logger

log = get_logger("voice.vad")


class VoiceActivityDetector:
    """Detects voice activity in real-time 16kHz mono PCM audio streams."""

    def __init__(
        self,
        sample_rate: int = 16000,
        frame_duration_ms: int = 30,
        aggressiveness: int = 2,
        silence_threshold_ms: int = 500,
        pre_speech_buffer_ms: int = 300,
        energy_threshold: float = 300.0,
    ) -> None:
        self.sample_rate = sample_rate
        self.frame_duration_ms = frame_duration_ms
        self.bytes_per_sample = 2  # 16-bit PCM
        self.frame_size = int(sample_rate * (frame_duration_ms / 1000.0) * self.bytes_per_sample)
        self.silence_threshold_frames = int(silence_threshold_ms / frame_duration_ms)
        self.pre_speech_frames_count = int(pre_speech_buffer_ms / frame_duration_ms)
        self.energy_threshold = energy_threshold

        self._vad = None
        try:
            import webrtcvad
            self._vad = webrtcvad.Vad(aggressiveness)
            log.info("Initialized WebRTC VAD (aggressiveness=%d, sample_rate=%d)", aggressiveness, sample_rate)
        except Exception as e:
            log.warning("WebRTC VAD unavailable (%s), using energy-based VAD fallback", e)

        self._pre_buffer: collections.deque[bytes] = collections.deque(maxlen=self.pre_speech_frames_count)
        self._voice_buffer: list[bytes] = []
        self._in_speech: bool = False
        self._silence_frames: int = 0
        self._partial_bytes: bytearray = bytearray()

    def reset(self) -> None:
        self._pre_buffer.clear()
        self._voice_buffer.clear()
        self._in_speech = False
        self._silence_frames = 0
        self._partial_bytes.clear()

    def _calc_rms(self, frame_bytes: bytes) -> float:
        """Calculate Root Mean Square energy of 16-bit PCM audio frame."""
        count = len(frame_bytes) // 2
        if count == 0:
            return 0.0
        shorts = struct.unpack(f"{count}h", frame_bytes)
        sum_squares = sum(s * s for s in shorts)
        return math.sqrt(sum_squares / count)

    def is_speech_frame(self, frame_bytes: bytes) -> bool:
        """Check if a single frame (exact frame_size) contains human speech."""
        if len(frame_bytes) != self.frame_size:
            return False

        # WebRTC VAD check
        if self._vad:
            try:
                vad_active = self._vad.is_speech(frame_bytes, self.sample_rate)
                if not vad_active:
                    return False
            except Exception:
                pass

        # Energy gate (suppresses low-level microphone hiss and breathing)
        rms = self._calc_rms(frame_bytes)
        return rms >= self.energy_threshold

    def process_chunk(
        self,
        raw_pcm_bytes: bytes,
        on_speech_start: Callable[[], None] | None = None,
    ) -> bytes | None:
        """Process incoming raw audio chunk.
        
        Returns full speech audio bytes when user finishes speaking (silence detected),
        or None while speech is still in progress / idle.
        """
        self._partial_bytes.extend(raw_pcm_bytes)
        completed_utterance: bytes | None = None

        while len(self._partial_bytes) >= self.frame_size:
            frame = bytes(self._partial_bytes[:self.frame_size])
            del self._partial_bytes[:self.frame_size]

            is_speech = self.is_speech_frame(frame)

            if is_speech:
                if not self._in_speech:
                    # Speech onset detected!
                    self._in_speech = True
                    self._silence_frames = 0
                    # Prepend pre-speech buffer to avoid clipping first consonant
                    self._voice_buffer.extend(self._pre_buffer)
                    self._pre_buffer.clear()
                    if on_speech_start:
                        on_speech_start()
                    log.debug("VAD: Speech onset detected")

                self._voice_buffer.append(frame)
                self._silence_frames = 0
            else:
                if self._in_speech:
                    self._voice_buffer.append(frame)
                    self._silence_frames += 1

                    if self._silence_frames >= self.silence_threshold_frames:
                        # User stopped speaking!
                        log.debug("VAD: Speech completed after %d silence frames", self._silence_frames)
                        completed_utterance = b"".join(self._voice_buffer)
                        self._voice_buffer.clear()
                        self._in_speech = False
                        self._silence_frames = 0
                        break
                else:
                    self._pre_buffer.append(frame)

        return completed_utterance

    @property
    def is_speaking(self) -> bool:
        return self._in_speech
