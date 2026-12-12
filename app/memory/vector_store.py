"""SQLite Per-Agent + Shared Hybrid Vector Memory for ROXI Jarvis OS.

Provides persistent isolated namespaces per agent (`roxi`, `atlas`, `jarvis_dev`,
`athena`, `nova`, `friday`) plus a `shared` long-term memory namespace. Uses local
Ollama `nomic-embed-text` embeddings when reachable and falls back cleanly to a
deterministic hashed token vector + lexical overlap scorer offline.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

import requests

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger
from app.memory.store import _SECRET_RE

log = get_logger("memory.vector_store")

DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "memory" / "jarvis_memory.db"


def _offline_hash_vector(text: str, dims: int = 64) -> list[float]:
    """Lightweight deterministic bag-of-words hashed embedding for offline cosine similarity."""
    vec = [0.0] * dims
    tokens = re.findall(r"[a-z0-9_]+", (text or "").lower())
    if not tokens:
        return vec
    for tok in tokens:
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dims
        sign = 1.0 if (digest[4] & 1) else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 5) for v in vec]


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class JarvisMemoryStore:
    """Thread-safe SQLite memory store supporting per-agent isolation + shared recall."""

    def __init__(self, db_path: Path | str | None = None, enable_ollama_embed: bool = False) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.enable_ollama_embed = enable_ollama_embed
        self.ollama_host = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    namespace TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'note',
                    content TEXT NOT NULL,
                    tags TEXT NOT NULL DEFAULT '[]',
                    embedding_json TEXT NOT NULL,
                    importance REAL NOT NULL DEFAULT 1.0,
                    created_at REAL NOT NULL
                );
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_memories_ns ON memories(namespace, created_at DESC);")
            conn.commit()

    def _embed(self, text: str) -> list[float]:
        if self.enable_ollama_embed:
            try:
                r = requests.post(
                    f"{self.ollama_host}/api/embeddings",
                    json={"model": "nomic-embed-text:latest", "prompt": text[:1500]},
                    timeout=1.5,
                )
                if r.status_code == 200:
                    emb = r.json().get("embedding")
                    if isinstance(emb, list) and emb:
                        return emb
            except Exception:
                pass
        return _offline_hash_vector(text)

    def remember(
        self,
        content: str,
        namespace: str = "shared",
        kind: str = "note",
        tags: list[str] | None = None,
        importance: float = 1.0,
    ) -> dict[str, Any]:
        """Store a memory entry inside `namespace` (refuses secrets)."""
        clean = (content or "").strip()
        if not clean:
            return {"status": "ERROR", "message": "Memory content cannot be empty."}
        if _SECRET_RE.search(clean):
            log.warning("Refused to persist secret-like content in JarvisMemoryStore (%s)", namespace)
            return {"status": "REFUSED", "message": "REFUSED: secret-like values cannot be stored in memory."}

        ns = (namespace or "shared").lower().strip()
        emb = self._embed(clean)
        now = time.time()
        tags_json = json.dumps(tags or [])
        emb_json = json.dumps(emb)

        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO memories (namespace, kind, content, tags, embedding_json, importance, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (ns, kind, clean[:3000], tags_json, emb_json, float(importance), now),
            )
            conn.commit()
            mem_id = cur.lastrowid

        return {"status": "OK", "id": mem_id, "namespace": ns, "kind": kind}

    def list_namespace(self, namespace: str = "shared", limit: int = 20) -> list[dict[str, Any]]:
        """Return recent entries strictly from one namespace."""
        ns = (namespace or "shared").lower().strip()
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, namespace, kind, content, tags, importance, created_at FROM memories "
                "WHERE namespace = ? ORDER BY created_at DESC LIMIT ?",
                (ns, int(limit)),
            ).fetchall()

        return [
            {
                "id": r["id"],
                "namespace": r["namespace"],
                "kind": r["kind"],
                "content": r["content"],
                "tags": json.loads(r["tags"] or "[]"),
                "importance": r["importance"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def search(
        self,
        query: str,
        namespace: str = "shared",
        include_shared: bool = True,
        limit: int = 6,
    ) -> list[dict[str, Any]]:
        """Hybrid vector + lexical recall across `namespace` (plus `shared` if requested)."""
        ns = (namespace or "shared").lower().strip()
        target_ns = [ns]
        if include_shared and ns != "shared":
            target_ns.append("shared")

        placeholders = ",".join("?" for _ in target_ns)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                f"SELECT id, namespace, kind, content, tags, embedding_json, importance, created_at "
                f"FROM memories WHERE namespace IN ({placeholders}) ORDER BY created_at DESC LIMIT 300",
                tuple(target_ns),
            ).fetchall()

        if not rows:
            return []

        q_clean = (query or "").strip()
        q_tokens = set(re.findall(r"[a-z0-9_]+", q_clean.lower()))
        q_vec = self._embed(q_clean) if q_clean else []

        scored: list[tuple[float, dict[str, Any]]] = []
        for r in rows:
            content = r["content"]
            try:
                emb = json.loads(r["embedding_json"] or "[]")
            except Exception:
                emb = []

            vec_score = _cosine(q_vec, emb) if (q_vec and len(q_vec) == len(emb)) else 0.0
            c_tokens = set(re.findall(r"[a-z0-9_]+", content.lower()))
            lex_score = (len(q_tokens & c_tokens) / max(1, len(q_tokens))) if q_tokens else 0.0
            ns_boost = 0.12 if r["namespace"] == ns else 0.0
            total = (0.55 * lex_score) + (0.45 * max(0.0, vec_score)) + ns_boost

            if total > 0.05 or not q_clean:
                scored.append((
                    round(total, 4),
                    {
                        "id": r["id"],
                        "namespace": r["namespace"],
                        "kind": r["kind"],
                        "content": content,
                        "tags": json.loads(r["tags"] or "[]"),
                        "score": round(total, 4),
                        "created_at": r["created_at"],
                    },
                ))

        scored.sort(key=lambda pair: (pair[0], pair[1]["created_at"]), reverse=True)
        return [item for _, item in scored[:limit]]

    def clear_namespace(self, namespace: str) -> int:
        ns = (namespace or "").lower().strip()
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM memories WHERE namespace = ?", (ns,))
            conn.commit()
            return int(cur.rowcount)


_memory_singleton: JarvisMemoryStore | None = None


def get_jarvis_memory() -> JarvisMemoryStore:
    global _memory_singleton
    if _memory_singleton is None:
        _memory_singleton = JarvisMemoryStore()
    return _memory_singleton
