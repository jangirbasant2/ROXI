"""PYQ analyzer — frequency-based Priority A/B/C (never fake predictions).

Heuristics: question-like lines (end with ? / contain marks like [5]/5 marks/
'OR' separators / 'Q1' numbering). Counts repeated concept mentions across
papers. Wording is always 'high priority based on historical repetition'.
"""
from __future__ import annotations

import re
from collections import Counter

from app.core.logger import get_logger

log = get_logger("study.pyq")

_Q_RE = re.compile(r"(Q\.?\s*\d+|\b\d+\s*marks?|\[\s*\d+\s*\]|OR\s*$|\?\s*$)", re.IGNORECASE)
_CONCEPT_RE = re.compile(r"\b([A-Z][a-z]+(?:\s+[a-z]+){0,3})\b")


def extract_questions(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        s = line.strip()
        if 20 < len(s) < 400 and _Q_RE.search(s):
            out.append(re.sub(r"\s+", " ", s)[:300])
    return out


def analyze_pyqs(docs_text: str) -> str:
    questions = extract_questions(docs_text)
    if not questions:
        return ("No clear PYQ patterns found — papers may be scanned images. "
                "If so, send clearer photos or tell me the subject/unit.")
    concepts = Counter()
    for q in questions:
        for m in _CONCEPT_RE.finditer(q):
            concepts[m.group(1).strip()] += 1
    lines = [f"Analyzed {len(questions)} questions.\n",
             "🅰️ **Priority A — MUST STUDY** (repeated / high exam relevance):"]
    ranked = concepts.most_common(12)
    for c, n in ranked[:5]:
        lines.append(f"- {c} (seen ~{n}×) — high priority based on historical repetition.")
    lines.append("\n🅱️ **Priority B — IMPORTANT**:")
    for c, n in ranked[5:9]:
        lines.append(f"- {c} (seen ~{n}×)")
    lines.append("\n🅲 **Priority C — IF TIME ALLOWS**:")
    for c, n in ranked[9:]:
        lines.append(f"- {c} (seen ~{n}×)")
    lines.append("\nSample questions:\n" + "\n".join(f"{i+1}. {q}" for i, q in enumerate(questions[:10])))
    log.info("PYQ analysis: %d questions, %d concepts", len(questions), len(concepts))
    return "\n".join(lines)
