#!/usr/bin/env python3
"""Record Plasma's MCP confirm gate as an asciinema cast.

Runs a real MCP stdio session against the real daemon (or fixture):
initialize, tools/list, reclaim_preview, reclaim_execute WITHOUT
confirm (refused, with the exact preview), then stop_container with
confirm after "approval". The cast renders the actual JSON-RPC
exchange line by line — nothing is mocked; long payloads are
truncated for legibility and marked as such.

Usage: scripts/record-mcp.py [./plasma] [out.cast] [container-to-stop]
"""
import json, os, subprocess, sys, time

BIN = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "./plasma")
OUT = sys.argv[2] if len(sys.argv) > 2 else "assets/mcp-demo.cast"
TARGET = sys.argv[3] if len(sys.argv) > 3 else "plasma-ci-web"
COLS, ROWS = 110, 36

def trunc(s, n=400):
    return s if len(s) <= n else s[:n] + f"… [{len(s)-n} more chars truncated for legibility]"

def main():
    proc = subprocess.Popen([BIN, "mcp"], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, text=True,
                            env=dict(os.environ))
    lines = []  # (delay, text)
    def say(delay, text=""):
        lines.append((delay, text))
    def rpc(obj, label, delay=1.1):
        say(delay, f"\x1b[36m→ {label}\x1b[0m")
        say(0.25, "  " + trunc(json.dumps(obj)))
        proc.stdin.write(json.dumps(obj) + "\n")
        proc.stdin.flush()
        if "id" not in obj:
            return None
        resp = proc.stdout.readline()
        say(0.7, f"\x1b[32m← plasma mcp\x1b[0m")
        try:
            parsed = json.loads(resp)
            content = parsed.get("result", {}).get("content", [])
            text = content[0].get("text", "") if content else json.dumps(parsed)
        except Exception:
            text = resp.strip()
        for ln in trunc(text, 900).splitlines()[:14]:
            say(0.12, "  " + ln)
        return text

    say(0.4, "\x1b[1mPlasma MCP — an AI agent meets the confirm gate\x1b[0m")
    say(0.6, f"$ plasma mcp   # {os.environ.get('PLASMA_DEMO_SOURCE', 'real daemon')}")
    rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                    "clientInfo": {"name": "demo-agent", "version": "0"}}},
        "initialize")
    rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}, "initialized")
    rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, "tools/list")
    rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "reclaim_preview", "arguments": {}}},
        "tools/call reclaim_preview (read-only)")
    say(1.0, "\x1b[33mAgent tries to execute without asking the user…\x1b[0m")
    rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
         "params": {"name": "reclaim_execute", "arguments": {}}},
        "tools/call reclaim_execute (NO confirm)")
    say(1.2, "\x1b[33mRefused. The agent shows the preview; the user approves a stop instead.\x1b[0m")
    rpc({"jsonrpc": "2.0", "id": 5, "method": "tools/call",
         "params": {"name": "stop_container",
                    "arguments": {"container": TARGET}}},
        f"tools/call stop_container {TARGET} (NO confirm)")
    rpc({"jsonrpc": "2.0", "id": 6, "method": "tools/call",
         "params": {"name": "stop_container",
                    "arguments": {"container": TARGET, "confirm": True}}},
        f"tools/call stop_container {TARGET} (confirm=true, user approved)")
    say(1.0, "\x1b[1mVolumes are never deleted via MCP. Exec is not exposed via MCP.\x1b[0m")
    proc.stdin.close()
    proc.wait(timeout=5)

    events, t = [], 0.0
    for delay, text in lines:
        t += delay
        events.append([round(t, 3), "o", text + "\r\n"])
    header = {"version": 2, "width": COLS, "height": ROWS,
              "timestamp": int(time.time()),
              "env": {"TERM": "xterm-256color"},
              "title": "Plasma MCP confirm gate — " + os.environ.get(
                  "PLASMA_DEMO_SOURCE", "real MCP stdio session")}
    with open(OUT, "w") as f:
        f.write(json.dumps(header) + "\n")
        for ev in events:
            f.write(json.dumps(ev) + "\n")
    print(f"cast: {OUT} events={len(events)} duration={t:.1f}s")
    return 0

if __name__ == "__main__":
    sys.exit(main())
