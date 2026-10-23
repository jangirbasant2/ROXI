"""Per-chat file sessions — temporary task context for uploaded documents.

Files live sandboxed in data/sessions/<chat_id>/ (never the whole laptop).
Sessions are TEMPORARY: /clear or a new task wipes them. Nothing is kept
permanently unless Basant explicitly configures it later.
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger
from app.documents import Doc, read_any

log = get_logger("documents.session")

SESSIONS = PROJECT_ROOT / "data" / "sessions"


class FileSession:
    def __init__(self, chat_id: str | int):
        self.chat_id = str(chat_id)
        self.dir = SESSIONS / self.chat_id
        self.dir.mkdir(parents=True, exist_ok=True)

    def add_file(self, src: str | Path, orig_name: str = "") -> Path:
        dest = self.dir / (orig_name or Path(str(src)).name)
        i = 1
        while dest.exists():
            dest = self.dir / f"{dest.stem}_{i}{dest.suffix}"
            i += 1
        shutil.copy(src, dest)
        meta = {"name": dest.name, "added": int(time.time())}
        (self.dir / f"{dest.name}.meta.json").write_text(json.dumps(meta))
        log.info("Session %s: stored %s", self.chat_id, dest.name)
        return dest

    def files(self) -> list[Path]:
        return sorted([p for p in self.dir.iterdir()
                       if p.is_file() and not p.suffix == ".json" and not p.name.startswith("_task")],
                      key=lambda p: p.stat().st_mtime)

    def clear(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)
        self.dir.mkdir(parents=True, exist_ok=True)
        log.info("Session %s cleared", self.chat_id)

    def summary(self) -> str:
        fs = self.files()
        if not fs:
            return "(no files in this session — send PDFs/notes first)"
        return "\n".join(f"- {f.name} ({f.stat().st_size // 1024} KB)" for f in fs)

    def combined_text(self, max_chars: int = 90000) -> tuple[str, list[Doc]]:
        """Read all session files → marked text + Doc list for citations."""
        docs: list[Doc] = []
        parts: list[str] = []
        for f in self.files():
            try:
                doc = read_any(f)
            except Exception as e:
                parts.append(f"\n[{f.name}: READ FAILED — {e}]")
                continue
            docs.append(doc)
            parts.append(doc.full_text(max_chars // max(len(self.files()), 1)))
            if doc.tables:
                parts.append(f"\n[{doc.name} — tables]\n" + "\n".join(doc.tables[:3])[:4000])
        return "".join(parts)[: max_chars + 1000], docs
