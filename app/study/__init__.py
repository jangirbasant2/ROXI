"""Study-note generation — time-aware, source-prioritized, cited.

Source priority (strict): 1) Basant's files → 2) syllabus → 3) reliable edu
sources → 4) general web. Output labels each part so nothing is silently
swapped. Scope rule: concise question → concise answer; 'detailed' → detailed;
exam tomorrow → 1-day crash mode (formulas, PYQs, traps, min theory).
"""
from __future__ import annotations

import re

from app.core.logger import get_logger
from app.models.base import ChatMessage
from app.models.router import ModelRouter

log = get_logger("study.notes")

NOTES_SYSTEM = (
    "You are ROXI Study Mode 📚. Build exam notes for a Mechanical Engineering "
    "student (RTU Kota, GATE ME). Structure per topic: Definition → Concept → "
    "Formula (+variables+units) → Derivation (if asked/important) → Example → "
    "Important points → PYQ relevance → Common mistakes. Use headings + bullets, "
    "no walls of text. Mark every section's origin: [from files], [syllabus], "
    "[web: <source>], or [ROXI explanation]. Never invent PYQ claims — write "
    "'High priority based on historical repetition'."
)

TIME_MODES = {
    "crash": ("EXAM MODE (1 day left) 🚨: ONLY high-weightage concepts, key definitions, "
              "must-know formulas, repeated PYQs, common derivations, traps, high-probability "
              "questions. Minimum theory. End with a 10-line quick-revision checklist."),
    "week": ("You have 3-7 days: solid conceptual depth + derivations + examples + PYQs."),
    "deep": ("Full depth: concepts, derivations, examples, edge cases, PYQs, practice questions."),
}


def detect_time_mode(text: str) -> str:
    t = text.lower()
    if re.search(r"(tomorrow|1 day|one day|kal\b.*exam|exam.*tomorrow|tonight)", t):
        return "crash"
    if re.search(r"(3|week|\b7\b.*day|few days)", t):
        return "week"
    return "deep"


def build_notes(router: ModelRouter, docs_text: str, instruction: str,
                web_text: str = "") -> str:
    mode = detect_time_mode(instruction)
    brief = bool(re.search(r"(short|brief|concise|overview|in short|kya hai isme|what.*(about|inside))", instruction.lower()))
    depth = ("CONCISE MODE: short overview only, no full notes." if brief
             else TIME_MODES[mode])
    prompt = (f"TASK: {instruction}\n\n{depth}\n\n"
              f"=== BASANT'S FILES (Priority 1 — trust these first) ===\n{docs_text[:70000]}\n\n"
              f"=== WEB SUPPLEMENT (Priority 4 — label as [web]) ===\n{web_text[:8000]}")
    log.info("Notes request mode=%s brief=%s doc_chars=%d", mode, brief, len(docs_text))
    res = router.chat([ChatMessage(role="system", content=NOTES_SYSTEM),
                       ChatMessage(role="user", content=prompt)], user_text=instruction, route="local")
    return res.text
