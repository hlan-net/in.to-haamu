"""Third-party test TO, defined outside the IN and unknown until operator enrollment."""
import asyncio
from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server

server = Server("independent.echo", version="1.0")


@server.list_tools()
async def list_tools():
    return [types.Tool(
        name="repeat",
        description="Return a supplied small text string.",
        inputSchema={"type": "object", "properties": {"text": {"type": "string", "maxLength": 20}},
                     "required": ["text"], "additionalProperties": False},
    )]


@server.call_tool()
async def call_tool(name, arguments):
    if name != "repeat":
        raise ValueError("Unknown tool")
    return {"text": arguments["text"]}


async def main():
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
