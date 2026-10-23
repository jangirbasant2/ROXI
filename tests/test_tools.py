"""File tools stay inside the workspace; terminal blocks forbidden patterns."""
import pathlib

from app.core.config import settings
from app.tools.files import resolve_safe
from app.tools.registry import ToolRegistry
from app.tools.files import register_file_tools
from app.tools.terminal import BLOCKED_SUBSTRINGS, register_terminal_tools


def _reg():
    reg = ToolRegistry()
    register_file_tools(reg)
    register_terminal_tools(reg)
    return reg


def test_path_traversal_blocked(tmp_path):
    reg = _reg()
    outside = pathlib.Path("C:/Windows/System32/drivers/etc/hosts")
    try:
        resolve_safe(str(outside))
        # If workspace happens to be that root (it isn't), skip
        assert False, "outside path should have been rejected"
    except PermissionError:
        pass


def test_file_write_read_roundtrip():
    reg = _reg()
    target = "tests_tmp_roxi_probe.txt"
    try:
        out = reg.run("file_write", {"path": target, "content": "hello roxi"}, auto_approve=True)
        assert out.startswith("OK")
        out2 = reg.run("file_read", {"path": target}, auto_approve=True)
        assert "hello roxi" in out2
    finally:
        (settings.workspace / target).unlink(missing_ok=True)


def test_terminal_blocked_pattern():
    reg = _reg()
    out = reg.run("terminal_run", {"command": "vssadmin delete shadows /all"}, auto_approve=True)
    assert "BLOCKED" in out


def test_terminal_runs_echo():
    reg = _reg()
    out = reg.run("terminal_run", {"command": "echo roxi-ok"}, auto_approve=True)
    assert "roxi-ok" in out
