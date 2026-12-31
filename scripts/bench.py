#!/usr/bin/env python3
"""Measure Plasma: binary size, cold start, idle RSS. Method in docs/BENCHMARKS.md.
Usage: scripts/bench.py [./plasma] [socket]
"""
import os, pty, select, statistics, subprocess, sys, time

BIN = sys.argv[1] if len(sys.argv) > 1 else "./plasma"
SOCK = sys.argv[2] if len(sys.argv) > 2 else "/tmp/plasma-fake.sock"
env = dict(os.environ, PLASMA_SOCKET=SOCK)

size = os.path.getsize(BIN)
print(f"binary_size_bytes={size}")
print(f"binary_size_mb={size/1e6:.2f}")

def timed(args, n=30):
    times = []
    for _ in range(n):
        t0 = time.perf_counter()
        subprocess.run([BIN] + args, env=env, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=False)
        times.append((time.perf_counter() - t0) * 1000)
    return statistics.median(times)

print(f"cold_start_version_ms_median={timed(['version']):.2f} (n=30)")
print(f"doctor_vs_fixture_ms_median={timed(['doctor']):.2f} (n=30, includes full snapshot fetch)")
print(f"ps_vs_fixture_ms_median={timed(['ps']):.2f} (n=30)")

# Idle RSS: MCP server waiting on stdin
proc = subprocess.Popen([BIN, "mcp"], env=env, stdin=subprocess.PIPE,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.5)
with open(f"/proc/{proc.pid}/status") as f:
    rss = [l for l in f if l.startswith("VmRSS")][0].split()[1]
print(f"idle_rss_mcp_kb={rss}")
proc.kill()

# Idle RSS: TUI in a pty
pid, fd = pty.fork()
if pid == 0:
    os.execve(BIN, [BIN], dict(env, TERM="xterm-256color"))
time.sleep(1.5)
while select.select([fd], [], [], 0)[0]:
    try: os.read(fd, 65536)
    except OSError: break
with open(f"/proc/{pid}/status") as f:
    rss = [l for l in f if l.startswith("VmRSS")][0].split()[1]
print(f"idle_rss_tui_kb={rss}")
os.write(fd, b"q")
time.sleep(0.5)
try: os.waitpid(pid, 0)
except ChildProcessError: pass
