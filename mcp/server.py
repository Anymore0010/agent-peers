#!/usr/bin/env python3
"""agent-peers MCP entry (stdio, JSON-RPC 2.0, newline-delimited).

External MCP clients (Claude Desktop, ChatGPT, ...) drive the `agent-peers` CLI:
list/find peers, send/ask/steer, read inbox, spawn/close.

Everything sent through this entry carries authority: user — the caller is the
user at their own machine, not another agent (see AGENTS.md). The sender name
is derived from the client's clientInfo.name and doubles as this caller's
mailbox, so peers' answers land in `peers_inbox` with no extra flags.

Run:  python mcp/server.py          (spawned by an MCP client over stdio)
Check: python mcp/selftest.py       (initialize + tools/list + one tool call)
"""

import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# CLI always comes from this checkout; the data root is the CLI's own AGENTS_ROOT.
REPO = os.path.dirname(HERE).replace("\\", "/").rstrip("/")
CLI = os.environ.get("AGENTS_BIN") or f"{REPO}/bin/agent-peers"
SERVER_VERSION = "0.6.0"


def _bash():
    env = os.environ.get("AGENTS_BASH")
    if env:
        return env
    candidates = [
        "C:/Program Files/Git/bin/bash.exe",
        "C:/Program Files/Git/usr/bin/bash.exe",
        shutil.which("bash") or "",
        "/bin/bash",
        "/usr/bin/bash",
    ]
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return candidate
    return "bash"


BASH = _bash()
caller = "user-mcp"


def _sanitize(name):
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", (name or "").strip()).strip("-").lower()
    return cleaned or "user-mcp"


def run(args):
    timeout_s = float(os.environ.get("AGENTS_MCP_TIMEOUT", "900"))
    try:
        proc = subprocess.run(
            [BASH, CLI, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired:
        return 124, "", f"timed out after {timeout_s:g}s (raise AGENTS_MCP_TIMEOUT for long ask/steer/spawn)"
    except OSError as exc:
        return 127, "", f"cannot run {BASH}: {exc}\nSet AGENTS_BASH (interpreter) or AGENTS_BIN (CLI)"
    return proc.returncode, (proc.stdout or "").strip(), (proc.stderr or "").strip()


def tool_specs():
    def spec(name, description, props=None, required=None):
        return {
            "name": name,
            "description": description,
            "inputSchema": {
                "type": "object",
                "properties": props or {},
                "required": required or [],
                "additionalProperties": False,
            },
        }

    return [
        spec("peers_ls", "List coordinated peer sessions with live status, pane, doing and role."),
        spec("peers_status", "One peer's live state: status, pane, cwd, doing, charter.",
             {"peer": {"type": "string"}}, ["peer"]),
        spec("peers_find", "Find peers by words in name, role, cwd, doing or charter.",
             {"words": {"type": "string"}}, ["words"]),
        spec("peers_register",
             "Adopt an existing Kero pane or session (id from kero ls) as a peer: session ids resolve to their concrete pane, origin=external, close refuses unless forced.",
             {"name": {"type": "string"}, "pane": {"type": "string"}, "role": {"type": "string"},
              "parent": {"type": "string"}}, ["name", "pane"]),
        spec("peers_send",
             "Send a message to a peer's durable mailbox (pushed when the peer is idle); peer may be @group to write to "
             "the group's shared inbox (read with inbox @group --ack; --to mentions are CLI-only). Messages from this entry " \
             "carry authority=user. Unread messages queue in order; replace=true supersedes your pending mail to that peer; kind task|note|question.",
             {"peer": {"type": "string"}, "text": {"type": "string"},
              "kind": {"type": "string", "enum": ["task", "note", "question"]},
              "replace": {"type": "boolean"}}, ["peer", "text"]),
        spec("peers_ask",
             "Ask a peer a question and wait for its answer (blocks up to timeout seconds, default 300; exit 124 on timeout).",
             {"peer": {"type": "string"}, "question": {"type": "string"}, "timeout": {"type": "number"}},
             ["peer", "question"]),
        spec("peers_steer",
             "Queue a note for a busy peer and push it once the peer is idle (never injects into a running turn). "
             "Blocks until pushed, timeout, or the peer needs the user. replace=true supersedes an unread note of yours.",
             {"peer": {"type": "string"}, "text": {"type": "string"}, "timeout": {"type": "number"},
              "replace": {"type": "boolean"}},
             ["peer", "text"]),
        spec("peers_push", "Deliver mail that queued while a peer was busy (only when the peer is idle now).",
             {"peer": {"type": "string"}}, ["peer"]),
        spec("peers_inflight", "List messages a peer claimed with inbox --ack but never settled with reply/done.",
             {"peer": {"type": "string"}}),
        spec("peers_redeliver", "Put a peer's claimed-but-unresolved messages back in its mailbox and try to wake it.",
             {"peer": {"type": "string"}}, ["peer"]),
        spec("peers_settle", "Mark a peer's claimed mail handled without replying (e.g. read receipts).",
             {"peer": {"type": "string"}}, ["peer"]),
        spec("peers_inbox", "Read unread mail for a peer (default: this caller's own mailbox); ack=true archives it.",
             {"peer": {"type": "string"}, "ack": {"type": "boolean"}}),
        spec("peers_reply", "Reply to a message by id; the recipient comes from the message file, keeping the thread.",
             {"message_id": {"type": "string"}, "text": {"type": "string"}}, ["message_id", "text"]),
        spec("peers_spawn",
             "Start a new omp peer in a Kero pane and register it; its parent is this caller, and a task is delivered "
             "as the user's own instruction. Use worktree for repo work, session for its own session.",
             {"name": {"type": "string"}, "role": {"type": "string"}, "dir": {"type": "string"},
              "worktree": {"type": "string"}, "task": {"type": "string"}, "model": {"type": "string"},
              "session": {"type": "boolean"}}, ["name", "role"]),
        spec("peers_close", "Close a peer's pane and unregister it; purge removes its worktree and branch.",
             {"peer": {"type": "string"}, "purge": {"type": "boolean"}}, ["peer"]),
        spec("peers_done", "Report a peer finished to its parent.",
             {"peer": {"type": "string"}, "summary": {"type": "string"}}, ["peer", "summary"]),
        spec("peers_task",
             "Shared task board (revision CAS + blockedBy DAG + advisory write scopes). action=create|list|get|"
             "claim|release|complete|reopen|edit|set-deps|reassign|delete; task_id and rev (current revision) are "
             "required for transitions; task changes never wake a peer — send a message for that.",
             {"action": {"type": "string",
                         "enum": ["create", "list", "get", "claim", "release", "complete", "reopen",
                                  "edit", "set-deps", "reassign", "delete"]},
              "task_id": {"type": "string"}, "rev": {"type": "number"},
              "subject": {"type": "string"}, "text": {"type": "string"},
              "blocked_by": {"type": "string"}, "scopes": {"type": "string"},
              "owner": {"type": "string"}, "status": {"type": "string"},
              "ready": {"type": "boolean"}, "mine": {"type": "boolean"}},
             ["action"]),
        spec("peers_doctor", "Self-check the peer setup: kero on PATH, Kero reachable, CLI, state, registry row."),
    ]


def call_tool(name, args):
    a = args or {}
    if name == "peers_ls":
        argv = ["ls"]
    elif name == "peers_status":
        argv = ["status", a["peer"]]
    elif name == "peers_find":
        argv = ["find", a["words"]]
    elif name == "peers_register":
        argv = ["register", a["name"], "--pane", a["pane"]]
        if a.get("role"):
            argv += ["--role", a["role"]]
        if a.get("parent"):
            argv += ["--parent", a["parent"]]
    elif name == "peers_send":
        argv = ["send", a["peer"], "--as", caller, "--user"]
        if a.get("kind"):
            argv += ["--kind", a["kind"]]
        if a.get("replace"):
            argv.append("--replace")
        argv += ["--", a["text"]]
    elif name == "peers_ask":
        argv = ["ask", a["peer"], "--as", caller]
        if a.get("timeout") is not None:
            argv += ["--timeout", str(int(a["timeout"]))]
        argv += ["--", a["question"]]
    elif name == "peers_steer":
        argv = ["steer", a["peer"], "--as", caller]
        if a.get("timeout") is not None:
            argv += ["--timeout", str(int(a["timeout"]))]
        if a.get("replace"):
            argv.append("--replace")
        argv += ["--", a["text"]]
    elif name == "peers_push":
        argv = ["push", a["peer"]]
    elif name == "peers_inflight":
        argv = ["inflight"] + ([a["peer"]] if a.get("peer") else [])
    elif name == "peers_redeliver":
        argv = ["redeliver", a["peer"]]
    elif name == "peers_settle":
        argv = ["settle", a["peer"]]
    elif name == "peers_inbox":
        argv = ["inbox", a.get("peer") or caller]
        if a.get("ack"):
            argv.append("--ack")
    elif name == "peers_reply":
        argv = ["reply", a["message_id"], a["text"]]
    elif name == "peers_spawn":
        argv = ["spawn", a["name"], "--role", a["role"], "--parent", caller, "--user"]
        if a.get("dir"):
            argv += ["--dir", a["dir"]]
        if a.get("worktree"):
            argv += ["--worktree", a["worktree"]]
        if a.get("task"):
            argv += ["--task", a["task"]]
        if a.get("model"):
            argv += ["--model", a["model"]]
        if a.get("session"):
            argv.append("--session")
    elif name == "peers_close":
        argv = ["close", a["peer"]]
        if a.get("purge"):
            argv.append("--purge")
    elif name == "peers_done":
        argv = ["done", a["peer"], a["summary"]]
    elif name == "peers_task":
        action = a["action"]
        argv = ["task", action]
        if a.get("task_id"):
            argv.append(a["task_id"])
        argv += ["--as", caller]
        if action == "create":
            argv += ["--subject", a.get("subject") or ""]
            if a.get("text"):
                argv += ["--desc", a["text"]]
            if a.get("blocked_by"):
                argv += ["--blocked-by", a["blocked_by"]]
            if a.get("scopes"):
                argv += ["--scopes", a["scopes"]]
        elif action == "list":
            if a.get("status"):
                argv += ["--status", a["status"]]
            if a.get("ready"):
                argv.append("--ready")
            if a.get("mine"):
                argv.append("--mine")
        elif action != "get":
            if a.get("rev") is None:
                raise ValueError("peers_task: rev is required for transitions")
            argv += ["--rev", str(int(a["rev"]))]
            if a.get("subject"):
                argv += ["--subject", a["subject"]]
            if a.get("text"):
                argv += ["--desc", a["text"]]
            if a.get("scopes") is not None:
                argv += ["--scopes", a["scopes"]]
            if a.get("blocked_by") is not None:
                argv += ["--blocked-by", a["blocked_by"]]
            if a.get("owner") is not None:
                argv += ["--owner", a["owner"]]
    elif name == "peers_doctor":
        argv = ["doctor"]
    else:
        raise ValueError(f"unknown tool: {name}")
    return run(argv)


def _send(message):
    sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def handle(request):
    global caller
    method = request.get("method")
    rid = request.get("id")
    params = request.get("params") or {}

    if method == "initialize":
        client_name = (params.get("clientInfo") or {}).get("name") or ""
        caller = os.environ.get("AGENTS_MCP_CALLER") or _sanitize(client_name)
        _send({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": params.get("protocolVersion") or "2024-11-05",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "agent-peers", "version": SERVER_VERSION},
            },
        })
    elif method == "tools/list":
        _send({"jsonrpc": "2.0", "id": rid, "result": {"tools": tool_specs()}})
    elif method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            _send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": "arguments must be an object"}})
            return
        spec = next((tool for tool in tool_specs() if tool["name"] == name), None)
        if spec is None:
            _send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": f"unknown tool: {name}"}})
            return
        missing = [key for key in spec["inputSchema"]["required"] if key not in args]
        if missing:
            _send({
                "jsonrpc": "2.0",
                "id": rid,
                "error": {"code": -32602, "message": f"missing required argument(s): {', '.join(missing)}"},
            })
            return
        try:
            code, out, err = call_tool(name, args)
        except Exception as exc:  # a bad argument must not take the stdio server down
            _send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32603, "message": f"{name} failed: {exc}"}})
            return
        text = "\n".join(part for part in (out, err) if part) or "(no output)"
        _send({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"content": [{"type": "text", "text": text}], "isError": code != 0},
        })
    elif method == "ping":
        if rid is not None:
            _send({"jsonrpc": "2.0", "id": rid, "result": {}})
    elif rid is not None:
        _send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"method not found: {method}"}})


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError as exc:
            sys.stderr.write(f"agent-peers mcp: bad json: {exc}\n")
            continue
        if isinstance(request, dict):
            handle(request)


if __name__ == "__main__":
    main()
