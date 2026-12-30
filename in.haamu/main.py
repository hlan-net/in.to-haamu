"""Haamu IN orchestration CLI; an MCP client, not a general-purpose MCP server."""
import argparse
import asyncio
import json
import sys
from contextlib import AsyncExitStack
from pathlib import Path

from core import Audit, Catalog, HaamuError
from reasoning import Finish, ModelReasoner, ScriptedReasoner


async def run_goal(args, reasoner, audit: Audit) -> dict:
    audit.write("run_started", backend=reasoner.name)
    async with AsyncExitStack() as stack:
        catalog = Catalog(audit)
        await catalog.discover(stack, args.hints, args.policy)
        for count in range(args.max_steps + 1):
            decision = await reasoner.next(args.goal, catalog)
            if isinstance(decision, Finish):
                audit.write("reasoner_finished", calls=count)
                return {"status": "reasoner_finished", "backend": reasoner.name,
                        "calls": count, "summary": decision.summary}
            if count == args.max_steps:
                raise HaamuError("Tool-call limit reached")
            result = await catalog.invoke(decision.alias, decision.arguments)
            reasoner.accept(result)
        raise HaamuError("Goal did not finish")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--hints", required=True, type=Path)
    p.add_argument("--policy", required=True, type=Path)
    p.add_argument("--goal", required=True)
    p.add_argument("--audit", type=Path, default=Path(".haamu/audit.ndjson"))
    p.add_argument("--max-steps", type=int, default=12)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--script", type=Path, help="Deterministic fixture; not GenAI")
    mode.add_argument("--model", help="Tool-capable model ID")
    p.add_argument("--base-url", help="OpenAI-compatible /v1 base URL")
    p.add_argument("--allow-insecure-model-http", action="store_true")
    args = p.parse_args()
    if not 1 <= args.max_steps <= 32:
        p.error("--max-steps must be in [1,32]")
    if args.model and not args.base_url:
        p.error("--model requires --base-url")
    audit = Audit(args.audit)
    try:
        reasoner = (ScriptedReasoner(args.script) if args.script
                    else ModelReasoner(args.base_url, args.model,
                                       allow_insecure_http=args.allow_insecure_model_http))
        result = asyncio.run(run_goal(args, reasoner, audit))
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        # ExceptionGroup can arise while closing nested SDK task groups. Avoid dumping
        # model payloads, subprocess invocation details, or raw exception data.
        def first_controlled(error):
            if isinstance(error, HaamuError):
                return error
            if isinstance(error, BaseExceptionGroup):
                for nested in error.exceptions:
                    found = first_controlled(nested)
                    if found:
                        return found
            return None
        controlled = first_controlled(exc)
        audit.write("run_stopped", reason="controlled_failure" if controlled else "unexpected_failure")
        print(str(controlled) if controlled else "IN stopped safely after an unexpected failure", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
