"""Workspace Inspector & Codebase Perception Engine for ROXI.
Analyzes project architecture, detected languages, frameworks, dependencies, and structure.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("coding.workspace")


class WorkspaceInspector:
    """Perceives and analyzes local project repositories."""

    def __init__(self, root_dir: str | Path | None = None) -> None:
        self.root = Path(root_dir or PROJECT_ROOT).resolve()

    def detect_languages_and_frameworks(self) -> dict[str, Any]:
        """Detect primary languages, package managers, and frameworks."""
        detected = {
            "languages": set(),
            "package_managers": set(),
            "frameworks": set(),
            "test_frameworks": set(),
        }

        # Check files
        if (self.root / "requirements.txt").exists() or (self.root / "pyproject.toml").exists():
            detected["languages"].add("Python")
            detected["package_managers"].add("pip")
            detected["test_frameworks"].add("pytest")

        if (self.root / "package.json").exists():
            detected["languages"].add("JavaScript/TypeScript")
            detected["package_managers"].add("npm")
            try:
                pkg_data = json.loads((self.root / "package.json").read_text(encoding="utf-8"))
                deps = {**pkg_data.get("dependencies", {}), **pkg_data.get("devDependencies", {})}
                if "react" in deps:
                    detected["frameworks"].add("React")
                if "vue" in deps:
                    detected["frameworks"].add("Vue")
                if "tailwindcss" in deps:
                    detected["frameworks"].add("TailwindCSS")
                if "jest" in deps or "vitest" in deps:
                    detected["test_frameworks"].add("Jest/Vitest")
            except Exception:
                pass

        if (self.root / "Cargo.toml").exists():
            detected["languages"].add("Rust")
            detected["package_managers"].add("cargo")

        if (self.root / "go.mod").exists():
            detected["languages"].add("Go")

        # Scan top level directory extensions
        for p in self.root.glob("*"):
            if p.suffix == ".py":
                detected["languages"].add("Python")
            elif p.suffix in (".js", ".ts", ".jsx", ".tsx"):
                detected["languages"].add("JavaScript/TypeScript")
            elif p.suffix == ".rs":
                detected["languages"].add("Rust")

        return {
            "root": str(self.root),
            "languages": sorted(list(detected["languages"])),
            "package_managers": sorted(list(detected["package_managers"])),
            "frameworks": sorted(list(detected["frameworks"])),
            "test_frameworks": sorted(list(detected["test_frameworks"])),
        }

    def get_structure_tree(self, max_depth: int = 3, ignore_dirs: set[str] | None = None) -> list[str]:
        """Generate a clean directory structure outline."""
        ignores = ignore_dirs or {
            ".git", "__pycache__", ".pytest_cache", "node_modules", "dist", "build",
            ".venv", "venv", ".idea", ".vscode"
        }
        lines: list[str] = []

        def _walk(current: Path, prefix: str, depth: int) -> None:
            if depth > max_depth:
                return
            try:
                entries = sorted(list(current.iterdir()), key=lambda e: (not e.is_dir(), e.name.lower()))
            except PermissionError:
                return

            filtered = [e for e in entries if e.name not in ignores]
            for idx, entry in enumerate(filtered):
                is_last = idx == len(filtered) - 1
                connector = "└── " if is_last else "├── "
                sub_prefix = "    " if is_last else "│   "

                if entry.is_dir():
                    lines.append(f"{prefix}{connector}{entry.name}/")
                    _walk(entry, prefix + sub_prefix, depth + 1)
                else:
                    lines.append(f"{prefix}{connector}{entry.name}")

        lines.append(f"{self.root.name}/")
        _walk(self.root, "", 1)
        return lines

    def read_manifests(self) -> dict[str, Any]:
        """Read top-level dependency manifests."""
        manifests: dict[str, Any] = {}
        req_file = self.root / "requirements.txt"
        if req_file.exists():
            manifests["requirements.txt"] = [
                line.strip() for line in req_file.read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.strip().startswith("#")
            ]

        pkg_file = self.root / "package.json"
        if pkg_file.exists():
            try:
                manifests["package.json"] = json.loads(pkg_file.read_text(encoding="utf-8"))
            except Exception:
                pass

        return manifests

    def full_inspection(self) -> dict[str, Any]:
        """Return comprehensive workspace metadata."""
        env_info = self.detect_languages_and_frameworks()
        tree = self.get_structure_tree(max_depth=2)
        manifests = self.read_manifests()
        return {
            "workspace_root": str(self.root),
            "environment": env_info,
            "manifest_summary": {k: len(v) if isinstance(v, list) else list(v.keys()) for k, v in manifests.items()},
            "structure": "\n".join(tree[:60]) + ("\n... (truncated)" if len(tree) > 60 else ""),
        }
