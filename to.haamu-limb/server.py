"""Independent actuation TO: it owns its capability definition and local limits."""
import argparse
import asyncio
import sys
from pathlib import Path

from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "haamu-sandbox"))
import state

VERSION = "0.1.0"


def make_server(path: str) -> Server:
    server = Server("to.haamu-limb", version=VERSION)

    @server.list_tools()
    async def list_tools() -> list[types.Tool]:
        return [
            types.Tool(
                name="move_forward",
                description=(
                    "Move forward by one or two simulated cells. Provide the revision of the latest "
                    "observation. Refuses stale state and motion into or beyond the obstacle."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "steps": {"type": "integer", "minimum": 1, "maximum": 2},
                        "observed_revision": {"type": "integer", "minimum": 0},
                    },
                    "required": ["steps", "observed_revision"],
                    "additionalProperties": False,
                },
                outputSchema={
                    "type": "object",
                    "properties": {
                        "position": {"type": "integer", "minimum": 0},
                        "revision": {"type": "integer", "minimum": 1},
                        "steps": {"type": "integer", "minimum": 1, "maximum": 2},
                        "unit": {"const": "cell"},
                    },
                    "required": ["position", "revision", "steps", "unit"],
                    "additionalProperties": False,
                },
                annotations=types.ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False),
            )
        ]

    @server.call_tool()
    async def call_tool(name: str, arguments: dict) -> dict:
        if name != "move_forward":
            raise ValueError("Unknown actuation operation")
        return state.move(path, arguments["steps"], arguments["observed_revision"])

    return server


async def serve(path: str) -> None:
    server = make_server(path)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state", required=True)
    asyncio.run(serve(p.parse_args().state))


if __name__ == "__main__":
    main()
