"""Safe file tools. All paths are confined to the workspace + extra allowed dirs.

Tools:
- file_read    (L0) read a file (size-capped)
- file_list    (L0) list a directory
- file_write   (L1) create/overwrite a file (creates parents)
- file_edit    (L2) exact-string replacement inside a file
- file_delete  (L3) delete a file (requires confirmation)
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolDefinition

MAX_READ_CHARS = 60_000

_PROTECTED_SECRET_FILENAMES = frozenset({
    ".env", ".env.local", ".env.production",
    "owner_binding.json", "token.json", "credentials.json",
    "id_rsa", "id_ed25519",
})


def _allowed_roots() -> list[Path]:
    roots = [Path(os.path.realpath(settings.workspace))]
    for d in settings.extra_allowed_dirs:
        try:
            roots.append(Path(os.path.realpath(d)))
        except Exception:
            continue
    return roots


def resolve_safe(user_path: str) -> Path:
    """Resolve a user path via os.path.realpath and enforce workspace + secret boundaries."""
    raw = str(user_path or "").strip()
    if "\x00" in raw:
        raise PermissionError("Invalid null byte in file path.")
    p = Path(raw).expanduser()
    joined = (settings.workspace / p) if not p.is_absolute() else p
    p_real = Path(os.path.realpath(joined))
    if p_real.name.lower() in _PROTECTED_SECRET_FILENAMES:
        raise PermissionError(f"Access to protected secret/auth file '{p_real.name}' is blocked.")
    for root in _allowed_roots():
        try:
            if os.path.commonpath([str(p_real), str(root)]) == str(root):
                return p_real
        except Exception:
            continue
    raise PermissionError(
        f"Path '{user_path}' is outside the allowed workspace ({settings.workspace}). "
        f"Add it via ROXI_EXTRA_ALLOWED_DIRS to permit access."
    )


def _h_read(args: dict[str, Any]) -> str:
    p = resolve_safe(str(args.get("path", "")))
    if not p.exists():
        return f"ERROR: file not found: {p}"
    if p.is_dir():
        return f"ERROR: {p} is a directory — use file_list instead."
    text = p.read_text(encoding="utf-8", errors="replace")
    if len(text) > MAX_READ_CHARS:
        text = text[:MAX_READ_CHARS] + f"\n... [truncated, file has more content]"
    return f"--- {p} ({len(text)} chars shown) ---\n{text}"


def _h_list(args: dict[str, Any]) -> str:
    p = resolve_safe(str(args.get("path", ".")))
    if not p.exists():
        return f"ERROR: path not found: {p}"
    if p.is_file():
        return f"{p} (file, {p.stat().st_size} bytes)"
    entries = sorted(p.iterdir(), key=lambda e: (e.is_file(), e.name.lower()))[:200]
    lines = [f"[dir]  {e.name}/" if e.is_dir() else f"[file] {e.name} ({e.stat().st_size}b)" for e in entries]
    return f"--- listing {p} ({len(lines)} entries) ---\n" + "\n".join(lines)


def _h_write(args: dict[str, Any]) -> str:
    p = resolve_safe(str(args.get("path", "")))
    content = str(args.get("content", ""))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"OK: wrote {len(content)} chars to {p}"


def _h_edit(args: dict[str, Any]) -> str:
    p = resolve_safe(str(args.get("path", "")))
    old = str(args.get("old_string", ""))
    new = str(args.get("new_string", ""))
    if not p.is_file():
        return f"ERROR: file not found: {p}"
    text = p.read_text(encoding="utf-8", errors="replace")
    if old not in text:
        return "ERROR: old_string not found in file — no changes made."
    if text.count(old) > 1 and not bool(args.get("replace_all", False)):
        return "ERROR: old_string matches multiple locations. Provide more context or set replace_all=true."
    text = text.replace(old, new) if args.get("replace_all") else text.replace(old, new, 1)
    p.write_text(text, encoding="utf-8")
    return f"OK: edited {p}"


def _h_delete(args: dict[str, Any]) -> str:
    p = resolve_safe(str(args.get("path", "")))
    if not p.exists():
        return f"ERROR: path not found: {p}"
    if p.is_dir():
        return "ERROR: refusing to delete a directory with file_delete (safety rule)."
    p.unlink()
    return f"OK: deleted {p}"


FILE_TOOLS = [
    ToolDefinition(
        name="file_read", description="Read a text file inside the workspace.",
        level=PermissionLevel.L0_READ,
        parameters={"path": "relative or absolute path"},
        handler=_h_read,
    ),
    ToolDefinition(
        name="file_list", description="List a directory inside the workspace.",
        level=PermissionLevel.L0_READ,
        parameters={"path": "directory path, default '.'"},
        handler=_h_list,
    ),
    ToolDefinition(
        name="file_write", description="Create or overwrite a file with given content.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"path": "file path", "content": "full text content"},
        handler=_h_write, confirm_message="Create/overwrite a file",
    ),
    ToolDefinition(
        name="file_edit", description="Replace exact old_string with new_string in a file.",
        level=PermissionLevel.L2_CONSEQUENTIAL,
        parameters={"path": "file", "old_string": "exact text", "new_string": "replacement", "replace_all": "bool opt"},
        handler=_h_edit, confirm_message="Modify an existing file",
    ),
    ToolDefinition(
        name="file_delete", description="Delete a single file. Directories are refused.",
        level=PermissionLevel.L3_HIGH_RISK,
        parameters={"path": "file path"},
        handler=_h_delete, confirm_message="Permanently delete a file",
    ),
]


def register_file_tools(reg) -> None:
    for t in FILE_TOOLS:
        reg.register(t)
