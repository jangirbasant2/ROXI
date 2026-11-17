"""Stateful stream filter that removes internal reasoning blocks (<think>...</think>).

Preserves clean output for user interfaces, streaming, storage, and chat integrations.
"""
from __future__ import annotations


class ThinkingStreamFilter:
    """Stateful stream filter that removes internal reasoning blocks (<think>...</think>).

    Handles:
    - Explicit tags: <think>...</think>
    - Orphan closing tag: ...reasoning...</think> (e.g. Qwen3 templates where <think>
      was emitted in the prompt prefix)
    - Tags split across arbitrary token boundaries
    - Multiple thinking blocks
    - Empty thinking blocks (<think></think>)
    - Partial tags at the end of a stream
    - Both streaming and non-streaming responses
    """

    OPEN_TAG = "<think>"
    CLOSE_TAG = "</think>"
    MAX_PROBE_CHARS = 4096

    def __init__(self, probe_for_orphan: bool = True):
        self.buffer = ""
        self.in_think = False
        self.probe_orphan = probe_for_orphan

    def feed(self, token: str) -> str:
        self.buffer += token or ""
        out: list[str] = []

        while self.buffer:
            if self.in_think:
                close_idx = self.buffer.find(self.CLOSE_TAG)
                if close_idx != -1:
                    self.buffer = self.buffer[close_idx + len(self.CLOSE_TAG):]
                    self.in_think = False
                    self.probe_orphan = False
                    self.buffer = self.buffer.lstrip("\r\n ")
                    continue

                partial_len = 0
                for i in range(len(self.CLOSE_TAG) - 1, 0, -1):
                    prefix = self.CLOSE_TAG[:i]
                    if self.buffer.endswith(prefix):
                        partial_len = len(prefix)
                        break

                if partial_len > 0:
                    self.buffer = self.buffer[-partial_len:]
                else:
                    self.buffer = ""
                break

            else:
                if self.probe_orphan:
                    open_idx = self.buffer.find(self.OPEN_TAG)
                    close_idx = self.buffer.find(self.CLOSE_TAG)

                    if open_idx != -1 and (close_idx == -1 or open_idx < close_idx):
                        pre = self.buffer[:open_idx]
                        if pre.strip():
                            out.append(pre)
                        self.buffer = self.buffer[open_idx + len(self.OPEN_TAG):]
                        self.in_think = True
                        self.probe_orphan = False
                        continue

                    if close_idx != -1:
                        self.buffer = self.buffer[close_idx + len(self.CLOSE_TAG):]
                        self.probe_orphan = False
                        self.buffer = self.buffer.lstrip("\r\n ")
                        continue

                    if len(self.buffer) < self.MAX_PROBE_CHARS:
                        break
                    else:
                        self.probe_orphan = False

                open_idx = self.buffer.find(self.OPEN_TAG)
                if open_idx != -1:
                    pre = self.buffer[:open_idx]
                    if pre:
                        out.append(pre)
                    self.buffer = self.buffer[open_idx + len(self.OPEN_TAG):]
                    self.in_think = True
                    continue

                partial_len = 0
                for i in range(len(self.OPEN_TAG) - 1, 0, -1):
                    prefix = self.OPEN_TAG[:i]
                    if self.buffer.endswith(prefix):
                        partial_len = len(prefix)
                        break

                if partial_len > 0:
                    pre = self.buffer[:-partial_len]
                    if pre:
                        out.append(pre)
                    self.buffer = self.buffer[-partial_len:]
                    break
                else:
                    out.append(self.buffer)
                    self.buffer = ""
                    break

        return "".join(out)

    def finish(self) -> str:
        """Flush any non-thinking remainder at the end of the stream."""
        if self.in_think:
            self.buffer = ""
            return ""
        remaining, self.buffer = self.buffer, ""
        return remaining

    @classmethod
    def filter_text(cls, text: str) -> str:
        """Convenience helper for non-streaming strings."""
        if not text:
            return ""
        filt = cls(probe_for_orphan=True)
        out = filt.feed(text)
        tail = filt.finish()
        return (out + tail).strip()


def strip_think(text: str) -> str:
    """Convenience function to strip internal reasoning from text."""
    return ThinkingStreamFilter.filter_text(text)
