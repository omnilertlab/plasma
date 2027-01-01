#!/usr/bin/env python3
"""Adversarial fake Docker: malformed/hostile daemon responses.

Plasma must never crash (Blood trap = exit 101) or emit invalid JSON
when the socket returns garbage. Mode via MALFORMED_MODE env:
  garbage-version      /version returns non-JSON
  truncated            /containers/json returns truncated JSON
  hostile-names        containers with quotes/backslash/unicode names,
                       negative and absurd sizes
  wrong-types          fields with wrong JSON types everywhere
Usage: fake-malformed.py <unix-socket-path>
"""
import json, os, re, socket, sys, threading

MODE = os.environ.get("MALFORMED_MODE", "garbage-version")

def payload(path):
    if path == "/version":
        if MODE == "garbage-version":
            return 200, b"<html>not json at all {{{"
        return 200, json.dumps({"ApiVersion": "1.47", "Version": "27.5.1",
                                "Os": "linux", "Arch": "amd64"}).encode()
    if path == "/containers/json":
        if MODE == "truncated":
            return 200, b'[{"Id": "abc", "Names": ["/x"], "State": "run'
        if MODE == "hostile-names":
            ctrs = [
                {"Id": "a" * 64, "Names": ['/evil"name\\with\ttab'], "Image": "x:1",
                 "State": "running", "Status": "Up", "SizeRw": -5, "Ports": [],
                 "Labels": {}},
                {"Id": "b" * 64, "Names": ["/emoji-🚀-ünïcode"], "Image": "y:2",
                 "State": "exited", "Status": "Exited (1)", "SizeRw": 999999999999999,
                 "Ports": [{"PrivatePort": 80, "PublicPort": 99999, "Type": "tcp"}],
                 "Labels": {"com.docker.compose.project": 'p"roject'}},
            ]
            return 200, json.dumps(ctrs).encode()
        if MODE == "wrong-types":
            return 200, json.dumps([
                {"Id": 12345, "Names": "not-an-array", "Image": None,
                 "State": True, "Status": [], "SizeRw": "lots",
                 "Ports": "none", "Labels": [1, 2, 3]},
            ]).encode()
        return 200, b"[]"
    if path == "/images/json":
        if MODE == "wrong-types":
            return 200, json.dumps([{"Id": None, "RepoTags": "x", "Size": -1,
                                     "Containers": "many"}]).encode()
        return 200, b"[]"
    if path == "/volumes":
        return 200, json.dumps({"Volumes": None}).encode()
    if path == "/system/df":
        if MODE == "wrong-types":
            return 200, json.dumps({"LayersSize": "big", "Images": {},
                                    "Volumes": "no", "BuildCache": [None, 42]}).encode()
        return 200, json.dumps({"LayersSize": 0, "Images": [], "Containers": [],
                                "Volumes": [], "BuildCache": []}).encode()
    if re.match(r"^/containers/[^/]+/stats$", path):
        return 200, b'{"memory_stats": {"usage": "lots"}}'
    if re.match(r"^/containers/[^/]+/json$", path):
        if MODE == "wrong-types":
            return 200, json.dumps({"Name": 42, "Config": [], "State": "running",
                                    "Mounts": "none"}).encode()
        return 404, json.dumps({"message": "No such container"}).encode()
    if re.match(r"^/containers/[^/]+/logs$", path):
        return 200, b"\x01\x00\x00\x00\xff\xff\xff\xfftruncated-frame"
    return 404, json.dumps({"message": "no route"}).encode()

def serve_conn(conn):
    try:
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = conn.recv(65536)
            if not chunk:
                return
            data += chunk
        target = data.split(b"\r\n")[0].decode(errors="replace").split(" ")[1]
        path = re.sub(r"^/v\d+\.\d+", "", target.partition("?")[0])
        status, body = payload(path)
        conn.sendall(f"HTTP/1.1 {status} X\r\nContent-Type: application/json\r\n"
                     f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
    finally:
        conn.close()

if __name__ == "__main__":
    unix_path = sys.argv[1]
    if os.path.exists(unix_path):
        os.unlink(unix_path)
    us = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    us.bind(unix_path)
    us.listen(64)
    while True:
        conn, _ = us.accept()
        threading.Thread(target=serve_conn, args=(conn,), daemon=True).start()
