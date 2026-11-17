"""Assemble ROXI: providers, tools, agents, memory, loop, CLI."""
from app.agents.supervisor import Supervisor
from app.browser import register_browser_tools
from app.coding import register_coding_tools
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


def build() -> CLI:
    router = ModelRouter()
    short = ShortTermMemory()
    long_mem = LongTermMemory()

    register_file_tools(registry)
    register_terminal_tools(registry)
    register_image_tools(registry)
    register_browser_tools(registry)
    register_computer_tools(registry)
    register_google_tools(registry)
    register_coding_tools(registry)
    register_task_tools(registry)
    register_security_tools(registry)
    register_episodic_tools(registry)
    register_integration_tools(registry)
    register_phone_tools(registry)
    register_telegram_tools(registry)
    _register_memory_tools(long_mem, short)

    supervisor = Supervisor(router=router)
    loop = AutonomousLoop(router=router, tools=registry, short=short, long=long_mem)
    ollama = OllamaProvider()
    return CLI(loop=loop, supervisor=supervisor, long_mem=long_mem,
               ollama_models_fn=ollama.list_models)
