"""Generic IN capability discovery, policy and execution over MCP stdio."""
import json
import uuid
from contextlib import AsyncExitStack
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client


class HaamuError(RuntimeError):
    """Stop the goal safely; never replay an uncertain operation."""


def read_json(path: Path) -> dict:
    obj = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise HaamuError("Expected a JSON object")
    return obj


class Audit:
    """Minimal durable, redacted event journal; never store raw arguments/results."""
    def __init__(self, path: Path):
        self.path = path
        self.run_id = uuid.uuid4().hex
        path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event: str, **fields: Any) -> None:
        record = {"time": datetime.now(timezone.utc).isoformat(),
                  "run": self.run_id, "event": event, **fields}
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


def schema_validator(schema: dict) -> Draft202012Validator:
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise HaamuError("Only object input schemas are supported in this prototype")
    if len(json.dumps(schema)) > 32768:
        raise HaamuError("Schema exceeds prototype size limit")

    def check(value: Any) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key in {"$ref", "$dynamicRef", "$recursiveRef"} and (
                    not isinstance(child, str) or not child.startswith("#")
                ):
                    raise HaamuError("External schema references are not allowed")
                check(child)
        elif isinstance(value, list):
            for child in value:
                check(child)
    check(schema)
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as exc:
        raise HaamuError("Invalid input schema") from exc
    return Draft202012Validator(schema)


def locator_for(raw: dict, base: Path) -> dict:
    if not isinstance(raw, dict) or set(raw) != {"command", "args", "cwd"}:
        raise HaamuError("Invalid stdio locator")
    if (not isinstance(raw["command"], str) or not raw["command"]
            or not isinstance(raw["cwd"], str)
            or not isinstance(raw["args"], list)
            or not all(isinstance(a, str) for a in raw["args"])):
        raise HaamuError("Invalid stdio locator")
    return {"command": raw["command"], "args": raw["args"],
            "cwd": str((base / raw["cwd"]).resolve())}


@dataclass
class Capability:
    alias: str
    endpoint: str
    provider: str
    tool: types.Tool
    session: ClientSession
    provider_validator: Draft202012Validator
    policy_validator: Draft202012Validator


class Catalog:
    def __init__(self, audit: Audit):
        self.audit = audit
        self.tools: dict[str, Capability] = {}

    async def discover(self, stack: AsyncExitStack, hints_file: Path, policy_file: Path) -> None:
        hints = read_json(hints_file).get("endpoints")
        enrolled = read_json(policy_file).get("providers")
        if not isinstance(hints, list) or not isinstance(enrolled, dict):
            raise HaamuError("Invalid hints or policy")
        if len(hints) > 16:
            raise HaamuError("Too many endpoints")
        seen: set[str] = set()
        for hint in hints:
            endpoint = hint.get("id")
            if not isinstance(endpoint, str) or not endpoint or endpoint in seen:
                raise HaamuError("Invalid or duplicate endpoint ID")
            seen.add(endpoint)
            approval = enrolled.get(endpoint)
            if approval is None:
                self.audit.write("endpoint_denied", endpoint=endpoint, reason="not_enrolled")
                continue
            if hint.get("transport") != "mcp-stdio":
                raise HaamuError("Unsupported transport")
            locator = locator_for(hint["locator"], hints_file.parent)
            approved_locator = locator_for(approval["locator"], policy_file.parent)
            if locator != approved_locator:
                self.audit.write("endpoint_denied", endpoint=endpoint, reason="locator_mismatch")
                raise HaamuError("Locator does not match local enrollment")
            # Operator approval is checked before launching a program from prepared data.
            params = StdioServerParameters(**locator)
            read, write = await stack.enter_async_context(stdio_client(params))
            session = await stack.enter_async_context(
                ClientSession(read, write, read_timeout_seconds=timedelta(seconds=10),
                              client_info=types.Implementation(name="in.haamu", version="0.1.0"))
            )
            init = await session.initialize()
            provider = init.serverInfo.name
            if (provider != approval.get("expected_name")
                    or init.serverInfo.version != approval.get("expected_version")):
                self.audit.write("endpoint_denied", endpoint=endpoint, reason="identity_mismatch")
                raise HaamuError("Provider identity/version does not match local enrollment")
            self.audit.write("endpoint_connected", endpoint=endpoint, provider=provider,
                             version=init.serverInfo.version, protocol=init.protocolVersion)
            allowed = approval.get("tools", {})
            if not isinstance(allowed, dict):
                raise HaamuError("Invalid capability policy")
            cursor = None
            cursors = set()
            names = set()
            for _ in range(10):
                page = await session.list_tools(cursor=cursor)
                for tool in page.tools:
                    if tool.name in names:
                        raise HaamuError("Duplicate tool description")
                    names.add(tool.name)
                    if len(names) > 128:
                        raise HaamuError("Provider has too many tools")
                    if tool.name not in allowed:
                        self.audit.write("capability_denied", endpoint=endpoint, tool=tool.name)
                        continue
                    if len(tool.description or "") > 4096:
                        raise HaamuError("Description exceeds prototype limit")
                    alias = f"tool_{len(self.tools) + 1:03d}"
                    self.tools[alias] = Capability(
                        alias, endpoint, provider, tool, session,
                        schema_validator(tool.inputSchema),
                        schema_validator(allowed[tool.name]["argument_schema"]),
                    )
                    self.audit.write("capability_available", endpoint=endpoint, provider=provider,
                                     tool=tool.name, alias=alias)
                cursor = page.nextCursor
                if cursor is None:
                    break
                if cursor in cursors:
                    raise HaamuError("Repeated discovery cursor")
                cursors.add(cursor)
            else:
                raise HaamuError("Discovery exceeded pagination limit")
        if not self.tools:
            raise HaamuError("No authorized capabilities discovered")

    def resolve(self, endpoint: str, tool: str) -> str:
        # Used by externally supplied generic scripted fixtures; not by IN policy.
        matches = [c.alias for c in self.tools.values() if c.endpoint == endpoint and c.tool.name == tool]
        if len(matches) != 1:
            raise HaamuError("Fixture refers to an unavailable capability")
        return matches[0]

    def model_tools(self) -> list[dict]:
        return [{"type": "function", "function": {
            "name": c.alias,
            "description": f"{c.provider}/{c.tool.name}: {c.tool.description or ''}",
            "parameters": c.tool.inputSchema,
        }} for c in self.tools.values()]

    async def invoke(self, alias: str, args: dict) -> dict:
        correlation = uuid.uuid4().hex
        cap = self.tools.get(alias)
        if cap is None:
            self.audit.write("action_denied", correlation=correlation, reason="unknown_capability")
            raise HaamuError("Unapproved capability")
        context = {"correlation": correlation, "endpoint": cap.endpoint,
                   "provider": cap.provider, "tool": cap.tool.name}
        try:
            if not isinstance(args, dict) or len(json.dumps(args)) > 16384:
                raise HaamuError("Invalid arguments")
            cap.provider_validator.validate(args)
            cap.policy_validator.validate(args)
        except (ValidationError, HaamuError) as exc:
            self.audit.write("action_denied", **context, reason="argument_validation")
            raise HaamuError("Tool arguments violate declared schema or local policy") from exc
        self.audit.write("action_authorized", **context)
        try:
            result = await cap.session.call_tool(cap.tool.name, arguments=args)
        except Exception as exc:
            self.audit.write("action_uncertain", **context)
            self.tools.pop(alias, None)
            raise HaamuError("Transport failed; action outcome may be uncertain; no replay") from exc
        if result.isError:
            self.audit.write("action_reported_error", **context)
            raise HaamuError("TO reported an error; no automatic replay")
        if result.structuredContent is not None:
            output = result.structuredContent
        else:
            output = {"content": [block.text for block in result.content if isinstance(block, types.TextContent)]}
        if len(json.dumps(output)) > 32768:
            self.audit.write("action_outcome_too_large", **context)
            raise HaamuError("Tool output exceeded prototype limit; no replay")
        self.audit.write("action_succeeded", **context)
        return output
