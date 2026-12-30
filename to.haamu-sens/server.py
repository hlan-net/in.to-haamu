"""Independent observation TO: its own description and simulator adapter."""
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
    server = Server("to.haamu-sens", version=VERSION)

    @server.list_tools()
    async def list_tools() -> list[types.Tool]:
        return [
            types.Tool(
                name="observe_distance",
                description=(
                    "Read the robot position and distance to the obstacle ahead in simulated cells. "
                    "The revision identifies the current observation for freshness checks."
                ),
                inputSchema={"type": "object", "properties": {}, "additionalProperties": False},
                outputSchema={
                    "type": "object",
                    "properties": {
                        "position": {"type": "integer", "minimum": 0},
                        "obstacle_distance": {"type": "integer", "minimum": 1},
                        "revision": {"type": "integer", "minimum": 0},
                        "observed_at": {"type": "string", "format": "date-time"},
                        "unit": {"const": "cell"},
                    },
                    "required": ["position", "obstacle_distance", "revision", "observed_at", "unit"],
                    "additionalProperties": False,
                },
                annotations=types.ToolAnnotations(readOnlyHint=True),
            )
        ]

    @server.call_tool()
    async def call_tool(name: str, arguments: dict) -> dict:
        if name != "observe_distance":
            raise ValueError("Unknown observation operation")
        return state.observe(path)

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
