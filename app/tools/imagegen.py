"""Image generation tool for ROXI agents and autonomous loop."""
from __future__ import annotations

from typing import Any

from app.media.imagegen import generate_image
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolDefinition, ToolRegistry


def register_image_tools(registry: ToolRegistry) -> None:
    def _handle_image_generate(args: dict[str, Any]) -> str:
        prompt = str(args.get("prompt", "")).strip()
        if not prompt:
            raise ValueError("Prompt is required for image generation.")
        size = str(args.get("size", "1:1")).strip()
        path = generate_image(prompt, size=size)
        return f"Image generated successfully and saved to: {path}"

    registry.register(ToolDefinition(
        name="image_generate",
        description="Generate an AI image from a descriptive text prompt and save it locally.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={
            "prompt": "Description of the image to generate",
            "size": "Image aspect ratio/size: '1:1', '16:9', '9:16', 'a4' (default: '1:1')"
        },
        handler=_handle_image_generate,
        confirm_message="Generate and save an AI image"
    ))
