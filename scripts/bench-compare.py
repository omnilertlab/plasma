#!/usr/bin/env python3
"""Measured Plasma vs lazydocker comparison (docs/BENCHMARKS.md).

Both binaries run against the SAME fake-Docker fixture socket
(tests/fake-docker.py) so the daemon side is identical; what differs is
the dashboard process itself. Metrics: binary size, `version` cold start
(median of 30), TUI idle RSS in a 140x40 pty after 3 s and 8 s.

Usage: scripts/bench-compare.py [./plasma] [/path/to/lazydocker]
Download lazydocker from https://github.com/jesseduffield/lazydocker/releases
and verify it against that release's checksums.txt before measuring.
"""
import fcntl, os, pty, select, signal, statistics, struct, subprocess, sys, termios, time

PLASMA = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "./plasma")
LZ = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else "lazydocker")
SOCK = "/tmp/plasma-bench-compare.sock"
if os.path.exists(SOCK):
    os.unlink(SOCK)
fake = subprocess.Popen([sys.executable, "tests/fake-docker.py", SOCK],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(50):
        if os.path.exists(SOCK):
            break
        time.sleep(0.1)
    env = dict(os.environ, PLASMA_SOCKET=SOCK, DOCKER_HOST=f"unix://{SOCK}",
               TERM="xterm-256color", HOME="/tmp/plasma-bench-home")
    os.makedirs("/tmp/plasma-bench-home", exist_ok=True)

    def timed(binp, args, n=30):
        ts = []
        for _ in range(n):
            t0 = time.perf_counter()
            subprocess.run([binp] + args, env=env, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
            ts.append((time.perf_counter() - t0) * 1000)
        return statistics.median(ts)

    def tui_rss(binp):
        pid, fd = pty.fork()
        if pid == 0:
            os.execve(binp, [binp], env)
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 140, 0, 0))
        readings = []
        for wait in (3, 5):
            time.sleep(wait)
            while select.select([fd], [], [], 0)[0]:
                try:
                    os.read(fd, 65536)
                except OSError:
                    break
            with open(f"/proc/{pid}/status") as f:
                readings.append(int([l for l in f if l.startswith("VmRSS")][0].split()[1]))
        try:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        except (ProcessLookupError, ChildProcessError):
            pass
        return readings  # [after 3s, after 8s] in KiB

    for name, binp, vargs in [("plasma", PLASMA, ["version"]),
                              ("lazydocker", LZ, ["--version"])]:
        size = os.path.getsize(binp)
        rss3, rss8 = tui_rss(binp)
        print(f"{name}: size_bytes={size} size_mb={size/1e6:.2f} "
              f"version_median_ms={timed(binp, vargs):.2f} (n=30) "
              f"tui_rss_3s_kib={rss3} tui_rss_8s_kib={rss8}")
finally:
    fake.kill()
