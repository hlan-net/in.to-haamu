# in.to/haamu

**Haamu is the virtual reference implementation of the IN/TO architecture.** Its name means *ghost* in Finnish. This repository implements a small, deliberately non-physical experimental system, separate from the [in.to architecture](https://github.com/hlan-net/in.to).

Status: **0.1 prototype**. The first milestone exercises real MCP capability discovery and calls to independent providers over local stdio, with a reproducible scripted test and a replaceable, optional model adapter. It is not a certified or complete in.to implementation, and is not for physical control.

## Components and boundaries

| Component | Purpose |
| --- | --- |
| `in.haamu` | Goal, reasoning loop, prepared attachment hints, generic MCP client, capability catalog, policy and audit. |
| `to.haamu-sens` | Independent observation provider; advertises simulated position, obstacle distance and freshness revision. |
| `to.haamu-limb` | Independent movement provider; enforces bounds, stale-state rejection and obstacle clearance. |
| `haamu-sandbox` | Shared simulated state and independent validation CLI; not an IN or TO. |
| `examples` | Operator-supplied attachment hints, separate enrollment/authorization policy and deterministic test fixture. |

```mermaid
flowchart TD
    G["Operator goal"] --> IN["in.haamu"]
    IN <--> R["Scripted fixture or model endpoint"]
    IN <--> P["Prepared hints / policy / audit"]
    IN <-->|MCP stdio| S["to.haamu-sens"]
    IN <-->|MCP stdio| L["to.haamu-limb"]
    S <--> DB["haamu-sandbox: shared simulated state"]
    L <--> DB
    T["Independent test tooling"] -.-> DB
```

The IN does not import sandbox code or inspect the simulator state. The independent TO processes own their own MCP descriptions and interact with the shared sandbox. The demo uses a local, non-IP MCP stdio profile and does not require DNS, IPv4, IPv6 or an AI endpoint. It does not imply a serial-bus binding. The same IN executable can connect to a newly enrolled local stdio provider without a device-specific software change.

## Quick start (offline reasoning fixture)

Requires Python 3.12. Install the pinned direct dependencies in a virtual environment:

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
sh examples/run-demo.sh
```

The last commands initialize sample state at cell 0 with an obstacle at cell 5, discover the two providers, then invoke three observations and two bounded movements using the fixture. The independent sandbox inspection should report:

```json
{"position": 3, "obstacle": 5, "revision": 2}
```

This fixture is not GenAI or a general planner. Its tool calls are data in `examples/demo.json`, with observed revisions carried forward from prior results. The actual MCP client discovers the tools and validates their parameters dynamically. The fixture's declared goal is independently checked in the integration test. The result status `reasoner_finished` means the backend reported completion, not that every possible goal has been proven.

For another fresh test, use a fresh working copy or explicitly remove only the sample `.haamu/sandbox.db` from the demo. Initialization refuses to replace existing world state. The redacted IN event journal `.haamu/audit.ndjson` is separate from simulator ground truth.

## Run with a local or cloud reasoning engine

An operator may replace the scripted backend with a model that supports function/tool calling through the OpenAI-compatible Chat Completions interface. It receives the goal and only policy-authorized capabilities discovered from providers; the IN validates each proposed call against both the declared tool schema and local policy. One request per reasoning turn is supported; repeated or parallel calls are not automatically replayed.

After creating a fresh sandbox (`python3 haamu-sandbox/main.py init`), use an already installed local tool-capable model (example endpoint as provided by Ollama's compatibility interface; replace the model name with one supported in your own environment):

```sh
python3 in.haamu/main.py \
  --hints examples/hints.json --policy examples/policy.json \
  --goal "Observe the robot and move forward to cell 3 without reaching the obstacle." \
  --model YOUR_TOOL_CAPABLE_MODEL --base-url http://127.0.0.1:11434/v1
```

For an optional remote provider, specify its HTTPS `/v1` base URL and model identifier. If an API key is required, provide it through the `HAAMU_MODEL_API_KEY` environment variable rather than a command argument or config file. Do not send sensitive goals or TO information to a model endpoint unless authorized. The model API is never contacted in scripted tests. A non-loopback HTTP endpoint requires the explicit `--allow-insecure-model-http` option and cannot receive a model API key.

No model is built into the repository. The adapter has mocked HTTP contract tests, but no actual LLM performance, reliability, cloud billing or model/endpoint compatibility has been validated. A local model's tool-use reliability is a deployment decision.

## Enrollment and authorization

`examples/hints.json` describes **where and how** to contact a provider. `examples/policy.json` is a distinct, operator-controlled enrollment and authorization file: approved exact stdio locator, expected reported provider name/version, and explicitly permitted tools with additional parameter schemas. Unknown or mismatched locators are denied before a process is launched. The IN learns provider-owned tool definitions through MCP, not from the attachment hint.

To add another provider, install or otherwise make its trusted executable available, configure its locator and separately enroll its identity and tool names/argument restrictions. No device-specific IN code is needed. A test adds an independently implemented echo provider this way.

Discovery alone never authorizes invocation. The TO additionally checks its own declared input schema and simulator operating constraints. Stale observation revisions, out-of-range movement and collisions are rejected. Tool errors, uncertain communication failures and reasoning failures stop the run; no automatic replay is implemented. The audit includes correlation IDs, provider/operation names, decisions and outcome categories, not raw argument values, model prompts, secrets or observations.

This prototype assumes an operator-controlled local host and trusted executable files. MCP reported names and version numbers are not cryptographically authenticated, and the launcher is not a process sandbox. SQLite access is a logical component boundary, not OS-level access isolation between subprocesses. Do not attach physical actuators or untrusted executables.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

See [validation and limitations](docs/validation.md). See [container builds](docs/containers.md) for separate build targets, a combined demo image and the intended GHCR namespace (`ghcr.io/hlan-net/in.to-haamu`). No registry package is required for local development.

## License

Apache-2.0; see [LICENSE](LICENSE).
