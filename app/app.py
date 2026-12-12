"""Assemble ROXI: providers, tools, agents, memory, loop, CLI."""
from app.agents.supervisor import Supervisor
from app.agents.jarvis import register_jarvis_tools
from app.browser import register_browser_tools
from app.coding import register_coding_tools
from app.media.videogen import register_video_tools
from app.memory import register_episodic_tools
from app.security import register_security_tools
from app.tasks import register_task_tools
from app.computer import register_computer_tools
from app.integrations.google import register_google_tools
from app.core.config import settings
from app.core.logger import get_logger
from app.core.loop import AutonomousLoop
from app.integrations import register_integration_tools
from app.integrations.phone import register_phone_tools
from app.integrations.telegram import register_telegram_tools
from app.memory.store import LongTermMemory, ShortTermMemory
from app.models.ollama_provider import OllamaProvider
from app.models.router import ModelRouter
from app.tools.files import register_file_tools
from app.tools.imagegen import register_image_tools
from app.tools.registry import ToolDefinition, registry
from app.tools.terminal import register_terminal_tools
from app.ui import CLI

log = get_logger("app")


def _register_memory_tools(long_mem: LongTermMemory, short: ShortTermMemory) -> None:
    from app.security.permissions import PermissionLevel
    registry.register(ToolDefinition(
        name="memory_remember", description="Store an approved long-term memory (secrets refused).",
        level=PermissionLevel.L1_LOW_RISK, parameters={"text": "what to remember"},
        handler=lambda a: long_mem.remember(str(a.get("text", ""))),
        confirm_message="Store a long-term memory"))
    registry.register(ToolDefinition(
        name="memory_search", description="Search long-term memories.",
        level=PermissionLevel.L0_READ, parameters={"query": "search text"},
        handler=lambda a: long_mem.search(str(a.get("query", "")))))
    registry.register(ToolDefinition(
        name="memory_list", description="List long-term memories.",
        level=PermissionLevel.L0_READ, parameters={},
        handler=lambda a: long_mem.list()))


_TOOLS_REGISTERED = False


def ensure_tools_registered(target_registry=None):
    """Idempotently register all ROXI tools (used by both CLI build() and WS server)."""
    global _TOOLS_REGISTERED
    reg = target_registry or registry
    if reg is registry and _TOOLS_REGISTERED and len(reg.names()) > 0:
        return reg

    short = ShortTermMemory()
    long_mem = LongTermMemory()
    register_file_tools(reg)
    register_terminal_tools(reg)
    register_image_tools(reg)
    register_video_tools(reg)
    register_jarvis_tools(reg)
    register_browser_tools(reg)
    register_computer_tools(reg)
    register_google_tools(reg)
    register_coding_tools(reg)
    register_task_tools(reg)
    register_security_tools(reg)
    register_episodic_tools(reg)
    register_integration_tools(reg)
    register_phone_tools(reg)
    register_telegram_tools(reg)
    _register_memory_tools(long_mem, short)
    if reg is registry:
        _TOOLS_REGISTERED = True
    return reg


def build() -> CLI:
    router = ModelRouter()
    short = ShortTermMemory()
    long_mem = LongTermMemory()
    ensure_tools_registered(registry)

    supervisor = Supervisor(router=router)
    loop = AutonomousLoop(router=router, tools=registry, short=short, long=long_mem)
    ollama = OllamaProvider()
    return CLI(loop=loop, supervisor=supervisor, long_mem=long_mem,
               ollama_models_fn=ollama.list_models)
