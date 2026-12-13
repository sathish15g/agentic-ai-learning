"""Test the leave server's `completions` capability over Streamable HTTP.

Start the server first:
    .venv/Scripts/python.exe src/mcp_warmup/server.py     (from _08_MCP/mcp-warmup)

Run:
    python _08_MCP/test_completion.py [url] [protocolVersion]
"""

import json
import sys
import urllib.error
import urllib.request

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/mcp"
VERSION = sys.argv[2] if len(sys.argv) > 2 else "2025-06-18"

session_id = None


def call(body: dict) -> dict | None:
    """POST one JSON-RPC message; return the parsed reply (None for notifications)."""
    global session_id
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if session_id:
        headers["mcp-session-id"] = session_id
        headers["mcp-protocol-version"] = VERSION
    request = urllib.request.Request(URL, json.dumps(body).encode(), headers)
    try:
        response = urllib.request.urlopen(request, timeout=10)
    except urllib.error.HTTPError as e:  # still carries a JSON-RPC body
        response = e
    session_id = response.headers.get("mcp-session-id") or session_id
    data = [line[6:] for line in response.read().decode().splitlines() if line.startswith("data: ")]
    return json.loads(data[0]) if data else None


def complete(ref: dict, name: str, value: str) -> dict:
    return call({
        "jsonrpc": "2.0", "id": 2, "method": "completion/complete",
        "params": {"ref": ref, "argument": {"name": name, "value": value}},
    })


def values(reply: dict):
    return reply["result"]["completion"]["values"] if "result" in reply else reply["error"]["message"]


PROMPT = {"type": "ref/prompt", "name": "draft_request"}
# (description, ref, argument name, typed value, expected values)
CASES = [
    ("prefix 'w'", PROMPT, "reason", "w", ["wedding"]),
    ("prefix 'm'", PROMPT, "reason", "m", ["medical"]),
    ("uppercase 'W'", PROMPT, "reason", "W", ["wedding"]),
    ("empty prefix", PROMPT, "reason", "", ["wedding", "medical", "vacation", "family emergency"]),
    ("no match 'x'", PROMPT, "reason", "x", []),
    ("other argument", PROMPT, "other", "w", []),
    ("unknown prompt", {"type": "ref/prompt", "name": "nope"}, "reason", "w", []),
    ("resource template", {"type": "ref/resource", "uri": "leave://balance/{employee_id}"}, "employee_id", "E", []),
]

init = call({
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {"protocolVersion": VERSION, "capabilities": {},
               "clientInfo": {"name": "test_completion", "version": "0"}},
})
call({"jsonrpc": "2.0", "method": "notifications/initialized"})

caps = init["result"]["capabilities"]
print(f"server: {URL}  requested version: {VERSION}  agreed: {init['result']['protocolVersion']}")
print(f"capabilities: {sorted(caps)}")

failed = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global failed
    failed += not ok
    print(f"  {'PASS' if ok else 'FAIL'}  {label}{(' -> ' + detail) if detail else ''}")


check("announces 'completions'", "completions" in caps)
for label, ref, arg, value, expected in CASES:
    got = values(complete(ref, arg, value))
    check(label, got == expected, f"{got}")

print(f"\n{'ALL PASSED' if not failed else f'{failed} FAILED'}")
sys.exit(1 if failed else 0)
