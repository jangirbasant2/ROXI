"""Git Safety Guard & Checkpointing Engine for ROXI.
Creates automatic safety checkpoints before autonomous code modifications and
allows instant, reliable rollback if verification or tests fail.
"""
from __future__ import annotations

import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("coding.git_guard")


class GitGuard:
    """Manages Git safety checkpoints, diffs, and clean rollbacks."""

    def __init__(self, repo_dir: str | Path | None = None) -> None:
        self.root = Path(repo_dir or PROJECT_ROOT).resolve()

    def _run_git(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git"] + args,
            cwd=str(self.root),
            capture_output=True,
            text=True,
            check=False,
        )

    def is_git_repo(self) -> bool:
        res = self._run_git(["rev-parse", "--is-inside-work-tree"])
        return res.returncode == 0 and res.stdout.strip() == "true"

    def get_current_commit(self) -> str:
        res = self._run_git(["rev-parse", "HEAD"])
        return res.stdout.strip() if res.returncode == 0 else "UNKNOWN"

    def get_status_summary(self) -> dict[str, Any]:
        """Get summary of staged, unstaged, and untracked files."""
        res = self._run_git(["status", "--porcelain"])
        lines = res.stdout.splitlines()
        modified = []
        untracked = []
        for line in lines:
            if not line.strip():
                continue
            code = line[:2]
            filename = line[3:].strip()
            if "??" in code:
                untracked.append(filename)
            else:
                modified.append(filename)
        return {
            "clean": len(lines) == 0,
            "modified_count": len(modified),
            "untracked_count": len(untracked),
            "modified": modified[:20],
            "untracked": untracked[:20],
        }

    def create_checkpoint(self, description: str = "ROXI Auto-Checkpoint") -> dict[str, Any]:
        """Create a safety checkpoint tag or stash."""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        checkpoint_id = f"roxi_cp_{ts}"
        head_commit = self.get_current_commit()

        # Save current working tree stash with identifier
        msg = f"{checkpoint_id}: {description}"
        stash_res = self._run_git(["stash", "create", msg])
        stash_hash = stash_res.stdout.strip()

        # If there were unstaged changes, save them to a stash ref
        if stash_hash:
            self._run_git(["stash", "store", "-m", msg, stash_hash])
            ref = stash_hash
        else:
            ref = head_commit

        log.info("Created Git checkpoint '%s' at ref %s", checkpoint_id, ref[:8])
        return {
            "status": "SUCCESS",
            "checkpoint_id": checkpoint_id,
            "ref": ref,
            "head": head_commit,
            "description": description,
            "timestamp": ts,
        }

    def get_diff(self, against_ref: str | None = None) -> str:
        """Get git diff against HEAD or specified commit/branch."""
        args = ["diff"]
        if against_ref:
            args.append(against_ref)
        res = self._run_git(args)
        diff_text = res.stdout
        if len(diff_text) > 8000:
            return diff_text[:8000] + f"\n\n... [Diff truncated at 8000 characters]"
        return diff_text if diff_text else "No differences found (working tree clean)."

    def rollback(self, target_files: list[str] | None = None) -> dict[str, Any]:
        """Revert working tree changes to clean state."""
        if target_files:
            # Revert specific files
            res = self._run_git(["checkout", "HEAD", "--"] + target_files)
            if res.returncode == 0:
                log.info("Rolled back files: %s", target_files)
                return {"status": "SUCCESS", "message": f"Rolled back {len(target_files)} files"}
            return {"status": "ERROR", "message": res.stderr}

        # Full restore working tree
        res_restore = self._run_git(["restore", "."])
        log.info("Rolled back working tree modifications.")
        return {
            "status": "SUCCESS" if res_restore.returncode == 0 else "ERROR",
            "message": "Rolled back working tree modifications.",
            "stderr": res_restore.stderr if res_restore.returncode != 0 else None,
        }
