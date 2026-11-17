"""Incremental Token-to-Sentence Chunker for Streaming TTS in ROXI.
Buffers incoming LLM streaming tokens and emits complete, sanitized sentence chunks
as early as possible so speech synthesis can begin within 1-1.5s.
"""
from __future__ import annotations

import re
from typing import Generator

from app.integrations.voice import clean_text_for_speech

# Sentence delimiters: periods, question marks, exclamation marks, Devanagari danda, newlines
SENTENCE_SPLIT_RE = re.compile(r"([.!?।\n])\s*")


class StreamingSentenceChunker:
    """Accumulates streamed tokens and yields speakable sentence chunks as soon as ready."""

    def __init__(self, min_words_first_chunk: int = 4, max_chars_chunk: int = 250) -> None:
        self.buffer: str = ""
        self.emitted_chunks: list[str] = []
        self.min_words_first: int = min_words_first_chunk
        self.max_chars: int = max_chars_chunk
        self._is_first_chunk: bool = True

    def feed(self, token: str) -> Generator[str, None, None]:
        """Feed a new token from LLM stream and yield any completed sentences."""
        if not token:
            return

        self.buffer += token

        while True:
            # Check for standard sentence endings
            match = SENTENCE_SPLIT_RE.search(self.buffer)
            if not match:
                # If buffer is getting very long without punctuation, split on commas or clauses
                words = self.buffer.split()
                if len(self.buffer) >= self.max_chars or (len(words) >= 15 and "," in self.buffer):
                    comma_idx = self.buffer.rfind(",", 0, self.max_chars)
                    if comma_idx > 15:
                        chunk = self.buffer[:comma_idx + 1].strip()
                        self.buffer = self.buffer[comma_idx + 1:].strip()
                        cleaned = clean_text_for_speech(chunk)
                        if cleaned:
                            self.emitted_chunks.append(cleaned)
                            self._is_first_chunk = False
                            yield cleaned
                            continue
                break

            end_pos = match.end()
            candidate = self.buffer[:end_pos].strip()

            # Guard against false splits on decimals/abbreviations like "3.5", "e.g.", "Dr."
            if re.search(r"\b(?:[A-Z]|e\.g|i\.e|vs|etc|Dr|Mr|Mrs|approx)\.$", candidate, re.IGNORECASE):
                # Look for next delimiter
                next_match = SENTENCE_SPLIT_RE.search(self.buffer, end_pos)
                if not next_match:
                    break
                end_pos = next_match.end()
                candidate = self.buffer[:end_pos].strip()

            # Ensure first chunk has at least min_words so it doesn't just say "Yes." then pause awkwardly
            words = candidate.split()
            if self._is_first_chunk and len(words) < self.min_words_first:
                # Check if there is another sentence coming
                next_match = SENTENCE_SPLIT_RE.search(self.buffer, end_pos)
                if next_match:
                    end_pos = next_match.end()
                    candidate = self.buffer[:end_pos].strip()
                else:
                    # Wait for more tokens
                    break

            self.buffer = self.buffer[end_pos:].strip()
            cleaned = clean_text_for_speech(candidate)
            if cleaned:
                self.emitted_chunks.append(cleaned)
                self._is_first_chunk = False
                yield cleaned

    def flush(self) -> Generator[str, None, None]:
        """Emit any remaining buffered text when LLM generation finishes."""
        remaining = self.buffer.strip()
        self.buffer = ""
        if remaining:
            cleaned = clean_text_for_speech(remaining)
            if cleaned:
                self.emitted_chunks.append(cleaned)
                yield cleaned
