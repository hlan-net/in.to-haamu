# Initial validation scope

Architecture reference: [in.to draft 0.4](https://github.com/hlan-net/in.to/blob/main/docs/requirements.md). Implementation prototype 0.1.0; protocol negotiated in the local test: MCP 2025-11-25 using Python MCP SDK 1.29.0 over stdio. This scope is not a conformance claim.

## Observed local smoke test

Test environment: CPython 3.12.16; locally installed MCP SDK 1.29.0, httpx 0.28.1, jsonschema 4.26.0. No actual model call or physical device was used. The initial local scripted run discovered independent sensor and motion TOs, invoked five MCP tools, and independent ground-truth inspection showed position 3, obstacle 5 and revision 2 (from position 0, revision 0).

The automated suite also passed all eight tests (`python3 -m unittest discover -s tests -v`): real MCP goal execution, independent actuator rejection of an invalid/stale/collision request, stricter IN policy denial, mismatch and unenrolled locator denial, adoption of an independent echo provider, model adapter mock round-trip, and model response failure. No live model or container runtime was involved.

## Evidence and gaps

| Architecture concern | Initial evidence / limitation |
| --- | --- |
| IN-01, IN-08 | Two selectable reasoning backends; scripted real MCP test is offline; model adapter exercises mocked HTTP tool-call interface, not actual inference. |
| IN-02, IN-10; TO-01; NET-01/02/04 | Actual stdio initialization, tool listing and calls with prepared locator data; test enrols a new independent TO. No network or physical transport profile tested. |
| IN-05, IN-06; TO-02/05 | Explicit allowlist and independent input/state bounds, redacted action decision/outcome journal. No physical safety, strong authentication or production audit guarantee. |
| IN-04 | Observation carries revision and observation time; TO enforces revision freshness. No wall-clock observation expiry or systematic provenance model. |
| IN-07; TO-04 | Model/TO/transport errors stop the run; no automatic uncertain-action replay. Fault coverage is partial; no distributed operation reconciliation. |
| IN-09 | IN owns a supplied goal and selects the available capabilities through its reasoning backend; deterministic fixture is not a general goal interpreter. |
| IN-11 | Persistent prepared hints and event journal; sandbox state persists separately. Learned memory, lifecycle and retrieval across runs are not implemented. |
| IN-03, SEC-01/02 | Local operator-controlled enrollment checks the executable locator and MCP reported identity/version, with deny-by-default tool permissions. Dynamic revocation, cryptographic provider identity, availability management and secure process isolation remain unimplemented. |
| REF-01/02 | Delegated reflexes not implemented. |

The initial milestone does not claim general model-independent goal achievement, physical integration, autonomous discovery without hints, real-time guarantees or safety certification. Container targets are unverified until built and run on an available container runtime. Future stages use the [Haamu reference plan](https://github.com/hlan-net/in.to/blob/main/docs/haamu.md) and [agent-guided Architecture Review](https://github.com/hlan-net/in.to/tree/main/review).
