"""Operator / independent test CLI. No MCP service is exposed here."""
import argparse
import json
import sqlite3
import sys
import state


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", default=".haamu/sandbox.db")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init")
    init.add_argument("--position", type=int, default=0)
    init.add_argument("--obstacle", type=int, default=5)
    commands.add_parser("inspect")
    args = parser.parse_args()
    try:
        if args.command == "init":
            state.initialize(args.state, args.position, args.obstacle)
        print(json.dumps(state.inspect(args.state)))
        return 0
    except (ValueError, sqlite3.Error) as exc:
        print(f"Sandbox: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
