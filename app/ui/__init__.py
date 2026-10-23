"""Terminal chat UI (Phase 1 interface).

Supports: send message, see tool use, approve/reject, see errors, stop task.
Commands: /help /tools /model /route /memory /remember /forget /clear /delegate /stop /exit
"""
from __future__ import annotations

import threading

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from app.core.config import settings
from app.core.logger import get_logger
from app.core.loop import AutonomousLoop, TaskCancelled
from app.security.permissions import describe_level

console = Console()
log = get_logger("ui.cli")

HELP = """**Commands**
- `/help` — this help
- `/tools` — list available tools
- `/model` — show current model + Ollama models
- `/route local|cloud|auto` — set model routing
- `/memory` — show long-term memories
- `/remember <text>` — store a memory (secrets refused)
- `/forget <id>` — delete a memory · `/clear-mem` — delete all
- `/clear` — clear short-term context
- `/delegate <task>` — run supervisor → specialists → QA → reviewer
- `/stop` — stop the running task
- `/exit` — quit
"""


def make_approver(console: Console):
    def approve(req) -> bool:
        # Trusted automation rule (opt-in via .env): auto-approve phone calls
        # so "call me when done" works even if you step away. Default is off.
        if req.tool == "phone_call":
            import os
            if os.getenv("PHONE_AUTO_APPROVE", "false").lower() == "true":
                log.info("phone_call auto-approved via PHONE_AUTO_APPROVE=true")
                return True
        console.print(Panel(
            f"[bold]{req.tool}[/bold] — {req.description}\n"
            f"{describe_level(req.level)}\n"
            f"[dim]{req.detail}[/dim]",
            title="Approval required", border_style="yellow",
        ))
        try:
            ans = console.input("[bold yellow]Approve? (y/N): [/]").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False
        return ans in ("y", "yes")
    return approve


class CLI:
    def __init__(self, loop: AutonomousLoop, supervisor, long_mem, ollama_models_fn=None):
        self.loop = loop
        self.supervisor = supervisor
        self.long_mem = long_mem
        self.ollama_models_fn = ollama_models_fn
        self._worker: threading.Thread | None = None
        self._result: str = ""

    def cmd_tools(self):
        lines = [f"- **{n}**" for n in self.loop.tools.names()]
        console.print(Panel("\n".join(lines), title="Tools"))

    def cmd_model(self):
        console.print(f"Model route: [bold]{settings.model_route}[/] · "
                      f"Ollama: [bold]{settings.ollama_model}[/] @ {settings.ollama_host} · "
                      f"Gemini: [bold]{settings.gemini_model}[/] "
                      f"({'configured' if settings.has_gemini else 'not configured'})")
        if self.ollama_models_fn:
            try:
                models = self.ollama_models_fn()
                console.print("Ollama models: " + (", ".join(models) if models else "(none found — is `ollama serve` running?)"))
            except Exception as e:
                console.print(f"[red]Could not list models: {e}[/]")

    def run_task(self, text: str):
        approver = make_approver(console)
        stop_hint = "Type /stop to cancel."
        console.print(f"[dim]{stop_hint}[/]")
        self.loop.cancel.clear()
        holder: dict = {}
        def target():
            try:
                holder["out"] = self.loop.run(text, approver=approver)
            except TaskCancelled:
                holder["out"] = "_Stopped by user._"
            except Exception as e:
                holder["out"] = f"Error: {e}"
        self._worker = threading.Thread(target=target, daemon=True)
        self._worker.start()
        try:
            while self._worker.is_alive():
                self._worker.join(timeout=0.2)
        except KeyboardInterrupt:
            self.loop.stop()
            console.print("\n[yellow]Stopping…[/]")
            self._worker.join(timeout=5)
        out = holder.get("out", "(no output)")
        console.print(Panel(Markdown(out), title="ROXI", border_style="green"))

    def run_delegate(self, task: str):
        console.print("[dim]Supervisor delegating to specialists…[/]")
        try:
            res = self.supervisor.execute(task)
        except Exception as e:
            console.print(f"[red]Delegation failed: {e}[/]")
            return
        table = "\n".join(f"- #{t['id']} [{t['agent']}] {t['status']}: {t['title']}" for t in res["tasks"])
        console.print(Panel(Markdown(f"## Tasks\n{table}\n\n## Final\n{res['summary']}\n\n## QA\n{res['qa']}\n\n## Review\n{res['review']}"),
                              title="Supervisor report", border_style="cyan"))

    def start(self):
        console.print(Panel("**ROXI** — local-first assistant. Type `/help` for commands. `/exit` to quit.",
                            border_style="green"))
        self.cmd_model()
        while True:
            try:
                text = console.input("\n[bold cyan]you>[/] ").strip()
            except (EOFError, KeyboardInterrupt):
                console.print("\nBye.")
                break
            if not text:
                continue
            if text.startswith("/"):
                cmd, _, rest = text[1:].partition(" ")
                cmd, rest = cmd.lower(), rest.strip()
                if cmd in ("exit", "quit"):
                    if self._worker and self._worker.is_alive():
                        self.loop.stop()
                    console.print("Bye.")
                    break
                elif cmd == "help":
                    console.print(Markdown(HELP))
                elif cmd == "tools":
                    self.cmd_tools()
                elif cmd == "model":
                    self.cmd_model()
                elif cmd == "route" and rest in ("local", "cloud", "auto"):
                    settings.model_route = rest
                    console.print(f"Route set to [bold]{rest}[/]")
                elif cmd == "memory":
                    console.print(Panel(self.long_mem.list(), title="Long-term memory"))
                elif cmd == "remember" and rest:
                    console.print(self.long_mem.remember(rest))
                elif cmd == "forget" and rest.isdigit():
                    console.print(self.long_mem.forget(int(rest)))
                elif cmd == "clear-mem":
                    console.print(self.long_mem.clear())
                elif cmd == "clear":
                    self.loop.short.clear()
                    console.print("Short-term context cleared.")
                elif cmd == "delegate" and rest:
                    self.run_delegate(rest)
                elif cmd == "stop":
                    self.loop.stop()
                    console.print("[yellow]Stop requested.[/]")
                else:
                    console.print("[red]Unknown command. /help for list.[/]")
                continue
            self.run_task(text)
