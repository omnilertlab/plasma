#!/usr/bin/env python3
"""Fake Docker Engine API (unix socket) with realistic demo data.

Used by Plasma's test suite and to record the README demo. The data is
fictional but shaped exactly like Docker API 1.47 responses. Mutations
(start/stop/restart/remove/prune) change in-memory state so tests can
verify reclaim actually frees the previewed bytes.

Usage: fake-docker.py <unix-socket-path> [tcp-port]

Env knobs (all optional, defaults keep the classic fixture):
  FAKE_DOCKER_LOG=path          append "METHOD target" per request
  FAKE_DOCKER_EXTRA_RUNNING=N   add N extra running containers
                                (bench-1..N, compose project "bench")
  FAKE_DOCKER_STATS_DELAY_MS=M  classic stats sleep M ms (like a real
                                daemon building precpu_stats, ~1 s);
                                one-shot stats sleep M/100 ms
"""
import json, os, re, socket, struct, sys, threading, time

GB = 1000 ** 3
MB = 1000 ** 2

def ctr(cid, name, image, state, status, size_rw, ports=None, labels=None, created=1767000000):
    return {
        "Id": cid, "Names": ["/" + name], "Image": image, "ImageID": "sha256:" + cid[:12],
        "Command": "/entrypoint.sh", "Created": created, "Ports": ports or [],
        "Labels": labels or {}, "State": state, "Status": status,
        "SizeRw": size_rw, "SizeRootFs": size_rw + 180 * MB,
        "HostConfig": {"NetworkMode": "bridge"},
        "NetworkSettings": {"Networks": {}},
        "Mounts": [],
    }

STATE = {
    "containers": [
        ctr("a1b2c3d4e5f6" + "0" * 52, "shop-web", "nginx:1.27-alpine", "running",
            "Up 3 days", 42 * MB,
            [{"IP": "0.0.0.0", "PrivatePort": 80, "PublicPort": 8080, "Type": "tcp"},
             {"IP": "::", "PrivatePort": 80, "PublicPort": 8080, "Type": "tcp"}],
            {"com.docker.compose.project": "shop", "com.docker.compose.service": "web"}),
        ctr("b2c3d4e5f6a1" + "1" * 52, "shop-api", "shop/api:2.4.1", "running",
            "Up 3 days", 310 * MB,
            [{"IP": "0.0.0.0", "PrivatePort": 3000, "PublicPort": 3000, "Type": "tcp"}],
            {"com.docker.compose.project": "shop", "com.docker.compose.service": "api"}),
        ctr("c3d4e5f6a1b2" + "2" * 52, "shop-db", "postgres:16", "running",
            "Up 3 days", 1_240 * MB,
            [{"IP": "127.0.0.1", "PrivatePort": 5432, "PublicPort": 5432, "Type": "tcp"}],
            {"com.docker.compose.project": "shop", "com.docker.compose.service": "db"}),
        ctr("d4e5f6a1b2c3" + "3" * 52, "cache", "redis:7", "running",
            "Up 5 hours", 18 * MB,
            [{"IP": "0.0.0.0", "PrivatePort": 6379, "PublicPort": 6379, "Type": "tcp"}]),
        ctr("e5f6a1b2c3d4" + "4" * 52, "worker-old", "shop/worker:1.9.0", "exited",
            "Exited (137) 2 days ago", 890 * MB, [],
            {"com.docker.compose.project": "shop", "com.docker.compose.service": "worker"}),
        ctr("f6a1b2c3d4e5" + "5" * 52, "ml-train", "pytorch/pytorch:2.4", "exited",
            "Exited (1) 6 days ago", 2_100 * MB),
        ctr("0a1b2c3d4e5f" + "6" * 52, "docs-preview", "node:20", "exited",
            "Exited (0) 3 weeks ago", 640 * MB,
            [{"PrivatePort": 5173, "Type": "tcp"}]),
    ],
    "images": [
        {"Id": "sha256:1111aaaa", "RepoTags": ["postgres:16"], "Size": 430 * MB,
         "Created": 1766000000, "Containers": 1, "Labels": {}},
        {"Id": "sha256:2222bbbb", "RepoTags": ["shop/api:2.4.1"], "Size": 612 * MB,
         "Created": 1766500000, "Containers": 1, "Labels": {}},
        {"Id": "sha256:3333cccc", "RepoTags": ["pytorch/pytorch:2.4"], "Size": 6_800 * MB,
         "Created": 1764000000, "Containers": 1, "Labels": {}},
        {"Id": "sha256:4444dddd", "RepoTags": None, "Size": 1_900 * MB,
         "Created": 1763000000, "Containers": 0, "Labels": {}},
        {"Id": "sha256:5555eeee", "RepoTags": ["shop/api:2.3.0"], "Size": 598 * MB,
         "Created": 1762000000, "Containers": 0, "Labels": {}},
        {"Id": "sha256:6666ffff", "RepoTags": ["node:18"], "Size": 1_050 * MB,
         "Created": 1759000000, "Containers": 0, "Labels": {}},
        {"Id": "sha256:7777aaaa", "RepoTags": ["nginx:1.27-alpine"], "Size": 48 * MB,
         "Created": 1766800000, "Containers": 1, "Labels": {}},
        {"Id": "sha256:8888bbbb", "RepoTags": ["redis:7"], "Size": 138 * MB,
         "Created": 1766800000, "Containers": 1, "Labels": {}},
    ],
    "volumes": [
        {"Name": "shop_pgdata", "Driver": "local", "Mountpoint": "/var/lib/docker/volumes/shop_pgdata/_data",
         "CreatedAt": "2026-11-02T10:00:00Z", "Labels": {"com.docker.compose.project": "shop"},
         "Scope": "local", "UsageData": {"Size": 2_400 * MB, "RefCount": 1}},
        {"Name": "old-backups-2025", "Driver": "local", "Mountpoint": "/var/lib/docker/volumes/old-backups-2025/_data",
         "CreatedAt": "2025-08-14T09:00:00Z", "Labels": {}, "Scope": "local",
         "UsageData": {"Size": 3_700 * MB, "RefCount": 0}},
        {"Name": "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2", "Driver": "local",
         "Mountpoint": "/var/lib/docker/volumes/anon/_data", "CreatedAt": "2026-10-01T09:00:00Z",
         "Labels": {}, "Scope": "local", "UsageData": {"Size": 920 * MB, "RefCount": 0}},
    ],
    "build_cache": 4_200 * MB,
}
for _i in range(1, int(os.environ.get("FAKE_DOCKER_EXTRA_RUNNING", "0")) + 1):
    STATE["containers"].append(ctr(
        f"bench{_i:04d}" + "b" * 52, f"bench-{_i}", "alpine:3.20", "running",
        "Up 1 minute", 1 * MB, [],
        {"com.docker.compose.project": "bench",
         "com.docker.compose.service": f"svc-{_i}"}))
    STATS_MEM_EXTRA = 10 * MB
LOCK = threading.Lock()
T0 = time.time()

STATS_MEM = {"shop-web": 46 * MB, "shop-api": 384 * MB, "shop-db": 1_180 * MB, "cache": 92 * MB}
STATS_CPU = {"shop-web": 0.8, "shop-api": 12.4, "shop-db": 4.1, "cache": 0.3}
LOGS = {
    "worker-old": "worker: job 8812 started\nworker: loading model weights (1.9 GB)\n"
                  "worker: allocating batch buffers\nKilled\n",
    "ml-train": "epoch 41 loss=0.183\nTraceback (most recent call last):\n"
                "  File \"train.py\", line 212, in <module>\n"
                "RuntimeError: CUDA out of memory. Tried to allocate 2.20 GiB\n",
    "docs-preview": "vite v5.4.0 ready in 312 ms\n  Local: http://localhost:5173/\n"
                    "received SIGTERM, shutting down cleanly\n",
}
INSPECT_STATE = {
    "worker-old": {"Status": "exited", "Running": False, "ExitCode": 137, "OOMKilled": True,
                   "RestartCount": 3, "FinishedAt": "2026-12-29T14:02:11Z", "StartedAt": "2026-12-29T13:58:00Z"},
    "ml-train": {"Status": "exited", "Running": False, "ExitCode": 1, "OOMKilled": False,
                 "RestartCount": 0, "FinishedAt": "2026-12-25T03:41:52Z", "StartedAt": "2026-12-25T01:00:00Z"},
    "docs-preview": {"Status": "exited", "Running": False, "ExitCode": 0, "OOMKilled": False,
                     "RestartCount": 0, "FinishedAt": "2026-12-10T18:20:00Z", "StartedAt": "2026-12-10T17:00:00Z"},
}

def find_ctr(key):
    for c in STATE["containers"]:
        if c["Id"].startswith(key) or c["Names"][0][1:] == key:
            return c
    return None

def stats_for(c, one_shot=False):
    name = c["Names"][0][1:]
    mem = STATS_MEM.get(name, 10 * MB if name.startswith("bench-") else 0)
    # gentle wobble so sparklines move
    wob = 1.0 + 0.06 * ((int(time.time() * 2) + len(name)) % 5 - 2) / 2
    mem = int(mem * wob)
    # CPU rate is fixed (no wobble): cpu_total must be monotonic or a
    # two-sample delta can go backwards when the wobble phase flips.
    cpu_pct = STATS_CPU.get(name, 2.0 if name.startswith("bench-") else 0.0)
    online = 8
    # Counters advance with wall time like a real daemon, so a client
    # taking two one-shot samples 200 ms apart can derive CPU% from
    # the delta. Classic stats carry precpu_stats from 1 s ago;
    # one-shot stats zero it (real Docker behaviour).
    elapsed = max(0.0, time.time() - T0)
    cpu_rate = cpu_pct / 100.0 * 1_000_000_000
    cpu_total = int(5_000_000_000 + cpu_rate * elapsed)
    system = int(10_000_000_000_000 + online * 1_000_000_000 * elapsed)
    if one_shot:
        pre_cpu, pre_sys = 0, 0
    else:
        back = min(1.0, elapsed)
        pre_cpu = int(cpu_total - cpu_rate * back)
        pre_sys = int(system - online * 1_000_000_000 * back)
    return {
        "read": "2027-01-01T00:00:00Z", "name": "/" + name, "id": c["Id"],
        "memory_stats": {"usage": mem + 12 * MB, "limit": 16 * GB,
                         "stats": {"inactive_file": 12 * MB}},
        "cpu_stats": {"cpu_usage": {"total_usage": cpu_total},
                      "system_cpu_usage": system, "online_cpus": online},
        "precpu_stats": {"cpu_usage": {"total_usage": pre_cpu},
                         "system_cpu_usage": pre_sys, "online_cpus": online},
        "networks": {"eth0": {"rx_bytes": 840 * MB, "tx_bytes": 1_260 * MB}},
        "blkio_stats": {"io_service_bytes_recursive": [
            {"op": "read", "value": 320 * MB}, {"op": "write", "value": 540 * MB}]},
        "pids_stats": {"current": 24},
    }

def df_payload():
    with LOCK:
        imgs = [dict(i, SharedSize=0, VirtualSize=i["Size"]) for i in STATE["images"]]
        ctrs = [dict(c) for c in STATE["containers"]]
        vols = [dict(v) for v in STATE["volumes"]]
        cache = STATE["build_cache"]
    return {
        "LayersSize": sum(i["Size"] for i in imgs),
        "Images": imgs, "Containers": ctrs, "Volumes": vols,
        "BuildCache": [{"ID": "cache1", "Type": "regular", "Description": "mount cache",
                        "InUse": False, "Shared": False, "Size": cache,
                        "CreatedAt": "2026-12-01T00:00:00Z", "LastUsedAt": "2026-12-20T00:00:00Z",
                        "UsageCount": 3}] if cache else [],
    }

def handle(method, path, query):
    """Returns (status, content_type, body_bytes, chunked)."""
    def j(obj, status=200, chunked=False):
        return status, "application/json", json.dumps(obj).encode(), chunked
    if path in ("/version", "/v1.47/version"):
        return j({"ApiVersion": "1.47", "Version": "27.5.1", "Os": "linux",
                  "Arch": "amd64", "GitCommit": "fake", "Platform": {"Name": "Docker Engine (fake fixture)"}})
    if path == "/_ping":
        return 200, "text/plain", b"OK", False
    if path == "/info":
        with LOCK:
            n = len(STATE["containers"]); ni = len(STATE["images"])
        return j({"Containers": n, "ContainersRunning": 4, "Images": ni, "NCPU": 8,
                  "MemTotal": 16 * GB, "ServerVersion": "27.5.1", "OperatingSystem": "Linux (fake)"})
    if path == "/containers/json":
        with LOCK:
            return j([dict(c) for c in STATE["containers"]], chunked=True)
    if path == "/images/json":
        with LOCK:
            return j([dict(i) for i in STATE["images"]])
    if path == "/volumes":
        with LOCK:
            return j({"Volumes": [dict(v) for v in STATE["volumes"]], "Warnings": []})
    if path == "/system/df":
        return j(df_payload())
    m = re.match(r"^/containers/([^/]+)/stats$", path)
    if m:
        c = find_ctr(m.group(1))
        if not c:
            return j({"message": "No such container"}, 404)
        one_shot = "one-shot=true" in query
        delay_ms = int(os.environ.get("FAKE_DOCKER_STATS_DELAY_MS", "0"))
        if delay_ms:
            time.sleep((delay_ms / 100.0 if one_shot else delay_ms) / 1000.0)
        return j(stats_for(c, one_shot))
    m = re.match(r"^/containers/([^/]+)/json$", path)
    if m:
        c = find_ctr(m.group(1))
        if not c:
            return j({"message": "No such container"}, 404)
        name = c["Names"][0][1:]
        st = INSPECT_STATE.get(name, {"Status": c["State"], "Running": c["State"] == "running",
                                      "ExitCode": 0, "OOMKilled": False, "RestartCount": 0,
                                      "FinishedAt": "0001-01-01T00:00:00Z", "StartedAt": "2026-12-28T00:00:00Z"})
        health = {}
        if name == "shop-web":
            health = {"Health": {"Status": "healthy", "FailingStreak": 0,
                      "Log": [{"Start": "2027-01-01T00:00:00Z", "End": "2027-01-01T00:00:01Z",
                               "ExitCode": 0, "Output": "HTTP/1.1 200 OK"}]}}
        elif name == "shop-db":
            health = {"Health": {"Status": "unhealthy", "FailingStreak": 3,
                      "Log": [{"Start": "2027-01-01T00:00:00Z", "End": "2027-01-01T00:00:01Z",
                               "ExitCode": 1, "Output": "pg_isready: no response"}]}}
        mounts = []
        if name == "shop-db":
            mounts = [{"Type": "volume", "Name": "shop_pgdata",
                       "Source": "/var/lib/docker/volumes/shop_pgdata/_data",
                       "Destination": "/var/lib/postgresql/data", "Mode": "rw", "RW": True},
                      {"Type": "bind", "Source": "/srv/shop/config",
                       "Destination": "/etc/shop", "Mode": "ro", "RW": False}]
        return j({"Id": c["Id"], "Name": c["Names"][0], "Image": c["ImageID"],
                  "Created": "2026-12-28T10:00:00Z",
                  "Config": {"Image": c["Image"], "Labels": c["Labels"],
                             "Env": ["PATH=/usr/local/bin:/usr/bin", "APP_ENV=production",
                                     "TZ=Europe/London"],
                             "Cmd": ["serve", "--port", "3000"],
                             "Entrypoint": ["/entrypoint.sh"]},
                  "State": dict(st, Pid=1234 if st["Running"] else 0, Error="", **health),
                  "RestartCount": st.get("RestartCount", 0),
                  "HostConfig": {"RestartPolicy": {"Name": "unless-stopped"},
                                 "Memory": 512 * MB if name == "cache" else 0,
                                 "NanoCpus": 1500000000 if name == "shop-api" else 0,
                                 "NetworkMode": "bridge", "Privileged": False,
                                 "ReadonlyRootfs": name == "shop-web"},
                  "Mounts": mounts,
                  "NetworkSettings": {"Ports": {}}})
    m = re.match(r"^/containers/([^/]+)/logs$", path)
    if m:
        c = find_ctr(m.group(1))
        if not c:
            return j({"message": "No such container"}, 404)
        name = c["Names"][0][1:]
        text = LOGS.get(name, f"{name}: ready\n{name}: handling requests\n")
        if "follow=1" in query or "follow=true" in query:
            text += "".join(f"{name}: request {i} ok 200 {12 + i}ms\n" for i in range(1, 6))
        # Docker multiplexed stream: 8-byte header per frame
        out = b""
        for line in text.splitlines(keepends=True):
            payload = line.encode()
            out += struct.pack(">BxxxI", 1, len(payload)) + payload
        return 200, "application/vnd.docker.raw-stream", out, True
    m = re.match(r"^/containers/([^/]+)/(start|stop|restart|kill)$", path)
    if m and method == "POST":
        c = find_ctr(m.group(1))
        if not c:
            return j({"message": "No such container"}, 404)
        with LOCK:
            if m.group(2) in ("start", "restart"):
                c["State"], c["Status"] = "running", "Up 1 second"
            else:
                c["State"], c["Status"] = "exited", "Exited (0) 1 second ago"
        return 204, "text/plain", b"", False
    m = re.match(r"^/containers/([^/]+)$", path)
    if m and method == "DELETE":
        c = find_ctr(m.group(1))
        if not c:
            return j({"message": "No such container"}, 404)
        with LOCK:
            STATE["containers"].remove(c)
        return 204, "text/plain", b"", False
    m = re.match(r"^/images/(.+)$", path)
    if m and method == "DELETE":
        key = m.group(1)
        with LOCK:
            hit = [i for i in STATE["images"] if i["Id"] == key or key in (i["RepoTags"] or [])]
            for i in hit:
                STATE["images"].remove(i)
        return (j([{"Deleted": key}]) if hit else j({"message": "No such image"}, 404))
    m = re.match(r"^/volumes/(.+)$", path)
    if m and method == "DELETE":
        key = m.group(1)
        with LOCK:
            hit = [v for v in STATE["volumes"] if v["Name"] == key]
            for v in hit:
                STATE["volumes"].remove(v)
        return (204, "text/plain", b"", False) if hit else j({"message": "No such volume"}, 404)
    if path == "/build/prune" and method == "POST":
        with LOCK:
            freed, STATE["build_cache"] = STATE["build_cache"], 0
        return j({"CachesDeleted": ["cache1"], "SpaceReclaimed": freed})
    if path == "/containers/prune" and method == "POST":
        with LOCK:
            dead = [c for c in STATE["containers"] if c["State"] != "running"]
            freed = sum(c["SizeRw"] for c in dead)
            STATE["containers"] = [c for c in STATE["containers"] if c["State"] == "running"]
        return j({"ContainersDeleted": [c["Id"] for c in dead], "SpaceReclaimed": freed})
    if path == "/images/prune" and method == "POST":
        with LOCK:
            dead = [i for i in STATE["images"] if i["Containers"] == 0]
            freed = sum(i["Size"] for i in dead)
            STATE["images"] = [i for i in STATE["images"] if i["Containers"] != 0]
        return j({"ImagesDeleted": [{"Deleted": i["Id"]} for i in dead], "SpaceReclaimed": freed})
    if path == "/volumes/prune" and method == "POST":
        with LOCK:
            dead = [v for v in STATE["volumes"] if v["UsageData"]["RefCount"] == 0]
            freed = sum(v["UsageData"]["Size"] for v in dead)
            STATE["volumes"] = [v for v in STATE["volumes"] if v["UsageData"]["RefCount"] != 0]
        return j({"VolumesDeleted": [v["Name"] for v in dead], "SpaceReclaimed": freed})
    m = re.match(r"^/containers/([^/]+)/exec$", path)
    if m and method == "POST":
        c = find_ctr(m.group(1))
        if not c:
            return j({"message": "No such container"}, 404)
        if c["State"] != "running":
            return j({"message": f"Container {c['Id'][:12]} is not running"}, 409)
        return ("EXEC_CREATE", c, None, False)
    m = re.match(r"^/exec/([^/]+)/json$", path)
    if m:
        ex = EXECS.get(m.group(1))
        if not ex:
            return j({"message": "No such exec"}, 404)
        return j({"Id": m.group(1), "Running": ex["running"],
                  "ExitCode": ex["exit_code"], "ProcessConfig": {"tty": ex["tty"]}})
    m = re.match(r"^/exec/([^/]+)/resize$", path)
    if m and method == "POST":
        ex = EXECS.get(m.group(1))
        if ex:
            ex["resize"] = query
        return j({})
    return j({"message": f"fake-docker: no route {method} {path}"}, 404)

EXECS = {}
EXEC_SEQ = [0]
# Which fixture containers have bash (others are sh-only, like Alpine).
HAS_BASH = {"shop-web", "shop-api", "shop-db"}

def frame(stream, payload):
    return struct.pack(">BxxxI", stream, len(payload)) + payload

def run_fake_command(ctr_name, cmd):
    """Returns (exit_code, stdout_text, stderr_text) for a non-shell exec."""
    if len(cmd) >= 3 and cmd[1] == "-c":
        script = cmd[2]
        if "command -v bash" in script:
            shell = "/bin/bash" if ctr_name in HAS_BASH else "/bin/sh"
            return 0, shell + "\n", ""
        out, code = "", 0
        for part in script.split(";"):
            part = part.strip()
            if part.startswith("echo "):
                out += part[5:].strip("\"'") + "\n"
            elif part.startswith("exit "):
                code = int(part[5:] or 0)
            elif part == "pwd":
                out += "/\n"
        return code, out, ""
    if not cmd:
        return 0, "", ""
    prog, args = cmd[0].rsplit("/", 1)[-1], cmd[1:]
    if prog == "echo":
        return 0, " ".join(args) + "\n", ""
    if prog == "pwd":
        return 0, "/\n", ""
    if prog == "whoami":
        return 0, "root\n", ""
    if prog == "id":
        return 0, "uid=0(root) gid=0(root) groups=0(root)\n", ""
    if prog == "hostname":
        return 0, ctr_name + "\n", ""
    if prog == "env":
        return 0, "PATH=/usr/local/bin:/usr/bin\nAPP_ENV=production\n", ""
    if prog == "true":
        return 0, "", ""
    if prog == "false":
        return 1, "", ""
    if prog == "exit":
        return (int(args[0]) if args else 0), "", ""
    return 127, "", f"{prog}: executable file not found in $PATH\n"


REASONS = {200: "OK", 204: "No Content", 404: "Not Found", 500: "Internal Server Error"}

def log_request(method, target):
    log_path = os.environ.get("FAKE_DOCKER_LOG")
    if log_path:
        with LOCK:
            with open(log_path, "a") as fh:
                fh.write(f"{method} {target}\n")

def serve_conn(conn):
    try:
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = conn.recv(65536)
            if not chunk:
                return
            data += chunk
        head, _, rest = data.partition(b"\r\n\r\n")
        head = head.decode(errors="replace")
        parts = head.split("\r\n")[0].split(" ")
        method, target = parts[0], parts[1] if len(parts) > 1 else "/"
        path, _, query = target.partition("?")
        path = re.sub(r"^/v\d+\.\d+", "", path)
        log_request(method, target)
        # request body (exec create/start)
        body = rest
        m_len = re.search(r"content-length:\s*(\d+)", head, re.I)
        want = int(m_len.group(1)) if m_len else 0
        while len(body) < want:
            chunk = conn.recv(65536)
            if not chunk:
                break
            body += chunk
        # exec start: hijack the connection as the TTY stream
        m = re.match(r"^/exec/([^/]+)/start$", path)
        if m and method == "POST":
            ex = EXECS.get(m.group(1))
            if not ex:
                payload = json.dumps({"message": "No such exec"}).encode()
                conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Type: application/json\r\n"
                             b"Content-Length: " + str(len(payload)).encode() + b"\r\n\r\n" + payload)
                return
            conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\n"
                         b"Connection: Upgrade\r\nUpgrade: tcp\r\n"
                         b"Content-Type: application/vnd.docker.raw-stream\r\n\r\n")
            serve_exec(conn, ex, body[want:])
            return
        if path == "/events" and method == "GET":
            # docker events stream: chunked, one event, then hold open
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                         b"Transfer-Encoding: chunked\r\n\r\n")
            ev = json.dumps({"Type": "container", "Action": "start",
                             "Actor": {"ID": "a1b2", "Attributes": {"name": "shop-web"}},
                             "time": 1767000000}).encode() + b"\n"
            conn.sendall(f"{len(ev):x}\r\n".encode() + ev + b"\r\n")
            try:
                while conn.recv(4096):
                    pass
            except OSError:
                pass
            return
        status, ctype, payload, chunked = handle(method, path, query)
        if status == "EXEC_CREATE":
            ctr = ctype
            try:
                spec = json.loads(body[:want] or b"{}")
            except Exception:
                spec = {}
            with LOCK:
                EXEC_SEQ[0] += 1
                exec_id = f"exec{EXEC_SEQ[0]:04d}" + "f" * 56
                EXECS[exec_id] = {"ctr": ctr["Names"][0][1:], "cmd": spec.get("Cmd") or [],
                                  "tty": bool(spec.get("Tty")), "running": True,
                                  "exit_code": None, "resize": ""}
            payload = json.dumps({"Id": exec_id}).encode()
            conn.sendall(b"HTTP/1.1 201 Created\r\nContent-Type: application/json\r\n"
                         b"Content-Length: " + str(len(payload)).encode() + b"\r\n\r\n" + payload)
            return
        if chunked and payload:
            conn.sendall(f"HTTP/1.1 {status} {REASONS.get(status,'')}\r\nContent-Type: {ctype}\r\n"
                         "Transfer-Encoding: chunked\r\nConnection: close\r\n\r\n".encode())
            for i in range(0, len(payload), 8192):
                part = payload[i:i + 8192]
                conn.sendall(f"{len(part):x}\r\n".encode() + part + b"\r\n")
            conn.sendall(b"0\r\n\r\n")
        else:
            conn.sendall(f"HTTP/1.1 {status} {REASONS.get(status,'')}\r\nContent-Type: {ctype}\r\n"
                         f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n".encode() + payload)
    finally:
        conn.close()

def serve_exec(conn, ex, initial):
    """Tiny fake shell / command runner over the hijacked stream."""
    cmd, tty = ex["cmd"], ex["tty"]
    is_shell = len(cmd) == 1 and cmd[0].rsplit("/", 1)[-1] in ("sh", "bash", "ash")
    try:
        if not is_shell:
            if cmd and cmd[0].rsplit("/", 1)[-1] == "cat":
                data = initial
                while True:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    data += chunk
                ex["exit_code"] = 0
                conn.sendall(data if tty else frame(1, data))
            else:
                code, out, err = run_fake_command(ex["ctr"], cmd)
                ex["exit_code"] = code
                if tty:
                    conn.sendall((out + err).replace("\n", "\r\n").encode())
                else:
                    if out:
                        conn.sendall(frame(1, out.encode()))
                    if err:
                        conn.sendall(frame(2, err.encode()))
            return
        # interactive shell: prompt, echo input, run line commands
        prompt = b"bash-5.2# " if cmd[0].endswith("bash") else b"/ # "
        conn.sendall(prompt if tty else frame(1, prompt))
        buf = initial
        while True:
            while b"\n" not in buf and b"\r" not in buf:
                chunk = conn.recv(65536)
                if not chunk:
                    ex["exit_code"] = 0
                    return
                if tty:
                    conn.sendall(chunk.replace(b"\r", b"\r\n"))  # tty echo
                buf += chunk
            parts = re.split(rb"[\r\n]", buf, maxsplit=1)
            line, buf = parts[0], (parts[1] if len(parts) > 1 else b"")
            text = line.decode(errors="replace").strip()
            if text.startswith("exit"):
                rest = text[4:].strip()
                ex["exit_code"] = int(rest) if rest.isdigit() else 0
                conn.sendall(b"logout\r\n" if tty else frame(1, b"logout\n"))
                return
            if text:
                code, out, err = run_fake_command(ex["ctr"], text.split())
                payload = (out + err).replace("\n", "\r\n").encode()
                conn.sendall(payload if tty else frame(1, (out + err).encode()))
            conn.sendall(prompt if tty else frame(1, prompt))
    except (BrokenPipeError, ConnectionResetError):
        if ex["exit_code"] is None:
            ex["exit_code"] = 0
    finally:
        ex["running"] = False
        if ex["exit_code"] is None:
            ex["exit_code"] = 0

def serve(sock):
    while True:
        conn, _ = sock.accept()
        threading.Thread(target=serve_conn, args=(conn,), daemon=True).start()

if __name__ == "__main__":
    unix_path = sys.argv[1]
    if os.path.exists(unix_path):
        os.unlink(unix_path)
    us = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    us.bind(unix_path); us.listen(64)
    if len(sys.argv) > 2:
        ts = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        ts.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        ts.bind(("127.0.0.1", int(sys.argv[2]))); ts.listen(64)
        threading.Thread(target=serve, args=(ts,), daemon=True).start()
    print(f"fake-docker unix={unix_path}", flush=True)
    serve(us)
