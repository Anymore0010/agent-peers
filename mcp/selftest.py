#!/usr/bin/env python3
"""Smoke test for the MCP entry: initialize, tools/list, peers_ls, and a send that must carry authority=user.

Usage: python mcp/selftest.py [--keep]
Exits non-zero on the first failure. Cleans the probe mailbox it creates.
"""

import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("AGENTS_ROOT", os.path.dirname(HERE)).replace("\\", "/").rstrip("/")
CALLER = "mcp-selftest"
PROBE = "mcp-probe"


def main():
    env = dict(os.environ, AGENTS_MCP_CALLER=CALLER)
    proc = subprocess.Popen(
        [sys.executable, os.path.join(HERE, "server.py")],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=env,
    )

    def rpc(message):
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()
        if "id" not in message:
            return None
        line = proc.stdout.readline()
        if not line:
            raise SystemExit(f"server closed stdout; stderr={proc.stderr.read()}")
        return json.loads(line)

    failures = []

    def check(label, ok, detail=""):
        print(("PASS " if ok else "FAIL ") + label + (f" — {detail}" if detail and not ok else ""))
        if not ok:
            failures.append(label)

    try:
        init = rpc({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                       "clientInfo": {"name": "selftest", "version": "1"}},
        })
        check("initialize", init.get("result", {}).get("serverInfo", {}).get("name") == "agent-peers", init)
        rpc({"jsonrpc": "2.0", "method": "notifications/initialized"})

        listed = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tools = [t["name"] for t in listed.get("result", {}).get("tools", [])]
        check("tools/list has peers_ls/peers_send/peers_steer/peers_task",
              all(t in tools for t in ("peers_ls", "peers_send", "peers_ask", "peers_steer",
                                       "peers_spawn", "peers_task")),
              str(tools))

        ls = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                  "params": {"name": "peers_ls", "arguments": {}}})
        text = "".join(c.get("text", "") for c in ls.get("result", {}).get("content", []))
        check("peers_ls returns the registry", "NAME" in text and not ls["result"].get("isError"), text)

        # a leftover unread probe from an aborted run would trip the single-slot rule (exit 3)
        shutil.rmtree(os.path.join(ROOT, "mail", PROBE), ignore_errors=True)
        sent = rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                    "params": {"name": "peers_send",
                               "arguments": {"peer": PROBE, "text": "mcp authority probe"}}})
        result = sent.get("result", {})
        probe_dir = os.path.join(ROOT, "mail", PROBE)
        msgs = []
        if os.path.isdir(probe_dir):
            msgs = [f for f in os.listdir(probe_dir) if f.endswith(".msg")]
        body = ""
        if msgs:
            with open(os.path.join(probe_dir, msgs[0]), encoding="utf-8") as fh:
                body = fh.read()
        check("peers_send queues mail", bool(msgs), str(sent))
        check("mail authority is user", "authority: user" in body, body)
        check("mail from is the caller", f"from: {CALLER}" in body, body)
        check("send result is not an error", result.get("isError") is False, str(result))

        bad_args = rpc({"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                        "params": {"name": "peers_send", "arguments": {"peer": PROBE}}})
        check("missing required argument -> -32602",
              bad_args.get("error", {}).get("code") == -32602, str(bad_args))

        rpc({"jsonrpc": "2.0", "id": 50, "method": "tools/call",
             "params": {"name": "no_such_tool", "arguments": {}}})
        # unknown tool replies with a JSON-RPC error but keeps the server alive
        alive = rpc({"jsonrpc": "2.0", "id": 6, "method": "ping"})
        check("server survives unknown tool", alive.get("result") == {}, str(alive))
    finally:
        proc.stdin.close()
        proc.wait(timeout=10)
        if "--keep" not in sys.argv:
            shutil.rmtree(os.path.join(ROOT, "mail", PROBE), ignore_errors=True)

    if failures:
        print(f"\n{len(failures)} check(s) failed")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
