"""Actual MCP SDK integration tests; model HTTP calls are mocked."""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "in.haamu"))
from reasoning import ModelReasoner, Action, Finish
from core import HaamuError

sys.path.insert(0, str(ROOT / "haamu-sandbox"))
import state


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.db = self.directory / "sandbox.db"
        state.initialize(str(self.db))
        self.hints = json.loads((ROOT / "examples/hints.json").read_text())
        self.policy = json.loads((ROOT / "examples/policy.json").read_text())
        self.demo = json.loads((ROOT / "examples/demo.json").read_text())
        for hint in self.hints["endpoints"]:
            loc = {"command": sys.executable,
                   "args": [str(ROOT / hint["locator"]["args"][0]), "--state", str(self.db)],
                   "cwd": str(ROOT)}
            hint["locator"] = loc
            self.policy["providers"][hint["id"]]["locator"] = loc

    def execute(self, steps=None):
        for name, value in [("hints", self.hints), ("policy", self.policy),
                            ("demo", self.demo if steps is None else {"steps": steps})]:
            (self.directory / f"{name}.json").write_text(json.dumps(value))
        return subprocess.run(
            [sys.executable, str(ROOT / "in.haamu/main.py"),
             "--goal", "Test fixture: reach cell 3",
             "--hints", str(self.directory / "hints.json"),
             "--policy", str(self.directory / "policy.json"),
             "--script", str(self.directory / "demo.json"),
             "--audit", str(self.directory / "audit.ndjson")],
            cwd=ROOT, capture_output=True, text=True, timeout=30,
        )

    def events(self):
        return [json.loads(line) for line in (self.directory / "audit.ndjson").read_text().splitlines()]

    def test_goal_with_two_actual_mcp_servers(self):
        result = self.execute()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["calls"], 5)
        self.assertEqual(state.inspect(str(self.db)), {"position": 3, "obstacle": 5, "revision": 2})
        self.assertEqual({e["provider"] for e in self.events() if e["event"] == "endpoint_connected"},
                         {"to.haamu-sens", "to.haamu-limb"})
        self.assertEqual(sum(e["event"] == "action_succeeded" for e in self.events()), 5)

    def test_policy_can_be_stricter_than_provider_schema(self):
        self.policy["providers"]["limb"]["tools"]["move_forward"]["argument_schema"]["properties"]["steps"]["maximum"] = 1
        result = self.execute()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(state.inspect(str(self.db))["position"], 0)
        self.assertTrue(any(e["event"] == "action_denied" for e in self.events()))

    def test_unenrolled_hint_never_launches(self):
        self.hints["endpoints"].append({
            "id": "untrusted", "transport": "mcp-stdio",
            "locator": {"command": "nonexistent-program-must-not-launch", "args": [], "cwd": "."}
        })
        result = self.execute()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(any(e["event"] == "endpoint_denied" and e["endpoint"] == "untrusted"
                            for e in self.events()))

    def test_locator_mismatch_never_launches(self):
        self.hints["endpoints"][0]["locator"] = {"command": "nonexistent-program-must-not-launch",
                                                 "args": [], "cwd": "."}
        result = self.execute()
        self.assertEqual(result.returncode, 1)
        self.assertTrue(any(e["event"] == "endpoint_denied" and e["reason"] == "locator_mismatch"
                            for e in self.events()))
        self.assertEqual(state.inspect(str(self.db))["revision"], 0)

    def test_new_independent_provider_without_in_code_change(self):
        locator = {"command": sys.executable, "args": [str(ROOT / "tests/fixtures/third_to.py")],
                   "cwd": str(ROOT)}
        self.hints["endpoints"].append({"id": "third", "transport": "mcp-stdio", "locator": locator})
        self.policy["providers"]["third"] = {
            "expected_name": "independent.echo", "expected_version": "1.0",
            "locator": locator,
            "tools": {"repeat": {"argument_schema": {
                "type": "object", "properties": {"text": {"type": "string", "maxLength": 20}},
                "required": ["text"], "additionalProperties": False,
            }}},
        }
        result = self.execute([{"endpoint": "third", "tool": "repeat", "arguments": {"text": "Hi"}}])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(any(e["event"] == "action_succeeded" and e["provider"] == "independent.echo"
                            for e in self.events()))

    def test_actuator_rejects_stale_out_of_bounds_and_collision_without_in(self):
        async def try_actuator():
            params = StdioServerParameters(command=sys.executable,
                       args=[str(ROOT / "to.haamu-limb/server.py"), "--state", str(self.db)])
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    too_far = await session.call_tool("move_forward", {"steps": 3, "observed_revision": 0})
                    self.assertTrue(too_far.isError)
                    move = await session.call_tool("move_forward", {"steps": 2, "observed_revision": 0})
                    self.assertFalse(move.isError)
                    stale = await session.call_tool("move_forward", {"steps": 1, "observed_revision": 0})
                    self.assertTrue(stale.isError)
                    move2 = await session.call_tool("move_forward", {"steps": 2, "observed_revision": 1})
                    self.assertFalse(move2.isError)
                    collision = await session.call_tool("move_forward", {"steps": 1, "observed_revision": 2})
                    self.assertTrue(collision.isError)
        asyncio.run(try_actuator())
        self.assertEqual(state.inspect(str(self.db)), {"position": 4, "obstacle": 5, "revision": 2})


class ModelTests(unittest.IsolatedAsyncioTestCase):
    async def test_tool_call_and_result_round_trip_without_live_model(self):
        class FakeCatalog:
            def model_tools(self):
                return [{"type": "function", "function": {"name": "tool_001", "parameters": {"type": "object"}}}]
        requests = []
        def handler(request):
            body = json.loads(request.content)
            requests.append(body)
            if len(requests) == 1:
                return httpx.Response(200, json={"choices": [{"message": {
                    "role": "assistant", "content": None,
                    "tool_calls": [{"id": "one", "type": "function",
                                    "function": {"name": "tool_001", "arguments": "{}"}}],
                }}]})
            return httpx.Response(200, json={"choices": [{"message": {"content": "Observed position."}}]})
        client_type = httpx.AsyncClient
        transport = httpx.MockTransport(handler)
        with patch("reasoning.httpx.AsyncClient", side_effect=lambda **kw: client_type(transport=transport, **kw)):
            with patch.dict(os.environ, {"HAAMU_MODEL_API_KEY": ""}):
                reasoner = ModelReasoner("https://example.invalid/v1", "fixture")
                step = await reasoner.next("Observe", FakeCatalog())
                self.assertEqual(step, Action("tool_001", {}))
                reasoner.accept({"position": 3})
                done = await reasoner.next("Observe", FakeCatalog())
                self.assertEqual(done, Finish("Observed position."))
        self.assertEqual(requests[0]["tools"][0]["function"]["name"], "tool_001")
        self.assertEqual(requests[0]["model"], "fixture")
        self.assertEqual(requests[1]["messages"][-1]["tool_call_id"], "one")
        self.assertEqual(json.loads(requests[1]["messages"][-1]["content"]), {"position": 3})

    async def test_model_failure_stops_before_action(self):
        class FakeCatalog:
            def model_tools(self):
                return []
        client_type = httpx.AsyncClient
        transport = httpx.MockTransport(lambda request: httpx.Response(503))
        with patch("reasoning.httpx.AsyncClient", side_effect=lambda **kw: client_type(transport=transport, **kw)):
            with self.assertRaises(HaamuError):
                await ModelReasoner("https://example.invalid/v1", "fixture").next("Observe", FakeCatalog())


if __name__ == "__main__":
    unittest.main()
