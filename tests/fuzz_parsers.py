#!/usr/bin/env python3
"""Bounded fuzzing of Plasma's two untrusted-input parsers.

1. Daemon-response parser: a fake daemon returns seeded mutations of
   valid Docker API payloads (truncations, byte flips, type swaps,
   absurd numbers, deep nesting, invalid UTF-8, chunked garbage,
   broken status lines). Plasma must never trap (exit 101), hang, or
   emit invalid JSON on stdout when it exits 0.
2. MCP input parser: mutated JSON-RPC lines on stdin. Same bar, plus
   every stdout line must parse as JSON.
3. Endpoint strings: mutated ssh:// / tcp:// --socket values must be
   clean exit-3 errors, never crashes (option-injection surface).

Deterministic: fixed seed, case count from FUZZ_CASES (default 300
daemon + 200 MCP + 100 endpoint). CI runs this on every push; a
failure prints the seed + case index so it reproduces locally with
FUZZ_CASES set to that index+1.

Usage: python3 tests/fuzz_parsers.py [path-to-plasma-binary]
"""
import json
import os
import random
import socket
import subprocess
import sys
import tempfile
import threading

BIN = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "./plasma")
SEED = 20270101
CASES = int(os.environ.get("FUZZ_CASES", "300"))
rng = random.Random(SEED)

VALID = {
    "/version": b'{"Version":"27.5.1","ApiVersion":"1.47","Os":"linux","Arch":"amd64"}',
    "/containers/json": json.dumps([{
        "Id": "a" * 64, "Names": ["/shop-web"], "Image": "nginx:1.27",
        "State": "running", "Status": "Up 3 days", "SizeRw": 42000000,
        "SizeRootFs": 222000000,
        "Ports": [{"IP": "0.0.0.0", "PrivatePort": 80, "PublicPort": 8080, "Type": "tcp"}],
        "Labels": {"com.docker.compose.project": "shop"},
    }]).encode(),
    "/images/json": b'[{"Id":"sha256:abc","RepoTags":["nginx:1.27"],"Size":187000000,"Containers":1}]',
    "/volumes": b'{"Volumes":[{"Name":"shop-data","Driver":"local","Mountpoint":"/var/lib/docker/volumes/shop-data/_data"}]}',
    "/system/df": b'{"LayersSize":5000000000,"Images":[],"Containers":[],"Volumes":[],"BuildCache":[]}',
}
STATS = (b'{"cpu_stats":{"cpu_usage":{"total_usage":2000000000},"system_cpu_usage":80000000000,'
         b'"online_cpus":4},"precpu_stats":{"cpu_usage":{"total_usage":1000000000},'
         b'"system_cpu_usage":70000000000},"memory_stats":{"usage":46000000,'
         b'"stats":{"inactive_file":6000000}},"networks":{"eth0":{"rx_bytes":1000,"tx_bytes":2000}}}')

# The path whose payload is mutated for the current case (None = valid).
MUTATE = {"path": None, "payload": b"", "raw": None}


def mutate(data: bytes) -> bytes:
    kind = rng.randrange(10)
    if kind == 0 and data:  # truncate
        return data[: rng.randrange(len(data))]
    if kind == 1 and data:  # byte flips
        b = bytearray(data)
        for _ in range(rng.randrange(1, 12)):
            b[rng.randrange(len(b))] = rng.randrange(256)
        return bytes(b)
    if kind == 2:  # type swaps / absurd numbers
        return rng.choice([
            b'[{"Id":123,"Names":"x","SizeRw":-999999999999999999999,"Ports":"none","Labels":[1]}]',
            b'{"Volumes":"nope","LayersSize":"big","BuildCache":[null,42,{}]}',
            b'[{"Id":null,"Names":[null,42,{}],"State":true,"SizeRootFs":1e999}]',
            b'{"cpu_stats":{"cpu_usage":{"total_usage":-1}},"memory_stats":{"usage":"lots"}}',
            b'[{"Id":"' + b"a" * 5000 + b'","Names":["/' + b"x" * 5000 + b'"]}]',
        ])
    if kind == 3:  # deep nesting
        return b"[" * rng.randrange(50, 500) + b"]" * rng.randrange(0, 500)
    if kind == 4:  # invalid utf-8 / control bytes
        return bytes(rng.randrange(256) for _ in range(rng.randrange(0, 400)))
    if kind == 5:  # duplicate / hostile strings
        return json.dumps([{"Id": "b" * 64,
                            "Names": ['/evil"name\\with\ttab\x01\x1b[31m'],
                            "Image": "x:1", "State": "running", "Status": "Up",
                            "SizeRw": -5, "Ports": [{"PrivatePort": -1, "PublicPort": 999999}],
                            "Labels": {"com.docker.compose.project": 'p"roject'}}]).encode()
    if kind == 6:  # empty / whitespace / scalar
        return rng.choice([b"", b" ", b"null", b"42", b'"str"', b"true", b"[]", b"{}"])
    if kind == 7 and data:  # splice two payloads
        other = rng.choice(list(VALID.values()))
        cut = rng.randrange(len(data) + 1)
        return data[:cut] + other
    if kind == 8:  # huge flat array
        return b"[" + b",".join(b'{"Id":"%064d"}' % i for i in range(2000)) + b"]"
    # kind 9: valid payload, mutated only in whitespace/ordering noise
    return data.replace(b",", b" , ", 3)


def raw_mutation() -> bytes:
    """Whole-response mutations: status line / headers / chunking."""
    body = VALID["/containers/json"]
    return rng.choice([
        b"GARBAGE\r\n\r\n" + body,
        b"HTTP/1.1 999 Weird\r\nContent-Length: 5\r\n\r\nhello",
        b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nzzzz\r\n" + body + b"\r\n0\r\n\r\n",
        b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n" + body,  # no chunk sizes
        b"HTTP/1.1 200 OK\r\nContent-Length: 999999999\r\n\r\n" + body[:20],
        b"HTTP/1.1 200 OK\r\nContent-Length: -5\r\n\r\n" + body,
        b"\x00\x01\x02\x03" * 100,
        b"HTTP/1.1 200 OK\r\n" + b"X-Pad: " + b"A" * 100000 + b"\r\n\r\n" + body,
        b"",
    ])


def serve(sock_path):
    if os.path.exists(sock_path):
        os.unlink(sock_path)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(sock_path)
    srv.listen(64)

    def handle(conn):
        try:
            data = b""
            while b"\r\n\r\n" not in data:
                chunk = conn.recv(65536)
                if not chunk:
                    return
                data += chunk
            target = data.split(b"\r\n")[0].decode(errors="replace").split(" ")[1]
            path = target.partition("?")[0]
            if MUTATE["raw"] is not None and path != "/version":
                conn.sendall(MUTATE["raw"])
                return
            if "/stats" in path:
                body = MUTATE["payload"] if MUTATE["path"] == "stats" else STATS
            elif path == MUTATE["path"]:
                body = MUTATE["payload"]
            else:
                body = VALID.get(path, b'{"message":"no route"}')
            status = 200 if path in VALID or "/stats" in path else 404
            conn.sendall(f"HTTP/1.1 {status} X\r\nContent-Type: application/json\r\n"
                         f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
        except OSError:
            pass
        finally:
            conn.close()

    while True:
        conn, _ = srv.accept()
        threading.Thread(target=handle, args=(conn,), daemon=True).start()


def check_run(args, env, inp=None, timeout=6):
    try:
        out = subprocess.run([BIN] + args, env=env, input=inp,
                             capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return f"timeout running {args}"
    if out.returncode == 101:
        return f"Blood trap (exit 101) running {args}: {out.stderr[:300]}"
    if "blood trap" in out.stdout + out.stderr:
        return f"trap text running {args}"
    return out


def main():
    failures = []
    sock = tempfile.mktemp(prefix="plasma-fuzz-", suffix=".sock")
    threading.Thread(target=serve, args=(sock,), daemon=True).start()
    for _ in range(50):
        if os.path.exists(sock):
            break
        threading.Event().wait(0.1)
    env = dict(os.environ, PLASMA_SOCKET=sock)
    env.pop("DOCKER_HOST", None)

    paths = list(VALID) + ["stats"]
    for i in range(CASES):
        if rng.random() < 0.15:
            MUTATE.update(path=None, payload=b"", raw=raw_mutation())
        else:
            path = rng.choice(paths)
            base = STATS if path == "stats" else VALID[path]
            MUTATE.update(path=path, payload=mutate(base), raw=None)
        cmd = rng.choice([["ps", "--json"], ["doctor", "--json"],
                          ["ps"], ["stacks", "--json"], ["reclaim", "--dry-run", "--json"]])
        out = check_run(cmd, env)
        if isinstance(out, str):
            failures.append(f"daemon case {i} ({MUTATE['path']}): {out}")
            continue
        if out.returncode == 0 and "--json" in cmd:
            try:
                json.loads(out.stdout)
            except ValueError:
                failures.append(f"daemon case {i} ({MUTATE['path']}): exit 0 but invalid JSON: {out.stdout[:200]!r}")
    MUTATE.update(path=None, payload=b"", raw=None)
    print(f"daemon-response fuzz: {CASES} cases (seed {SEED})")

    mcp_cases = max(50, CASES * 2 // 3)
    init = ('{"jsonrpc":"2.0","id":1,"method":"initialize","params":'
            '{"protocolVersion":"2025-06-18","capabilities":{},'
            '"clientInfo":{"name":"fuzz","version":"0"}}}\n')
    seeds = [
        '{"jsonrpc":"2.0","id":2,"method":"tools/list"}',
        '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"list_containers","arguments":{}}}',
        '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"container_action","arguments":{"name":"shop-web","action":"stop","confirm":true}}}',
        '{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"reclaim_execute","arguments":{"confirm":"yes"}}}',
    ]
    for i in range(mcp_cases):
        line = mutate(rng.choice(seeds).encode()).decode(errors="replace")
        out = check_run(["mcp"], env, inp=init + line + "\n", timeout=6)
        if isinstance(out, str):
            failures.append(f"mcp case {i}: {out}")
            continue
        for ln in out.stdout.splitlines():
            if ln.strip():
                try:
                    json.loads(ln)
                except ValueError:
                    failures.append(f"mcp case {i}: non-JSON stdout line: {ln[:200]!r}")
                    break
    print(f"mcp-input fuzz: {mcp_cases} cases")

    ep_cases = max(25, CASES // 3)
    ep_seeds = ["ssh://deploy@vps.example:2222", "tcp://127.0.0.1:2376",
                "ssh://user@host", "tcp://[::1]:2375"]
    for i in range(ep_cases):
        ep = mutate(rng.choice(ep_seeds).encode()).decode(errors="replace")
        ep = ep.replace("\n", " ").replace("\x00", "")[:200]
        out = check_run(["--socket", ep, "doctor"], env, timeout=6)
        if isinstance(out, str):
            failures.append(f"endpoint case {i} ({ep!r}): {out}")
        elif out.returncode not in (0, 3):
            failures.append(f"endpoint case {i} ({ep!r}): exit {out.returncode}")
    print(f"endpoint-string fuzz: {ep_cases} cases")

    if failures:
        print(f"FUZZ FAILURES ({len(failures)}), seed {SEED}:")
        for f in failures[:20]:
            print("  " + f)
        return 1
    print("fuzz: all parsers held (no trap, no hang, JSON stayed valid)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
