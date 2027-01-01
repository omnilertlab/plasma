#!/usr/bin/env python3
"""Real-daemon benchmark: Plasma vs lazydocker against a live Docker
daemon with many real containers (docs/BENCHMARKS.md).

Unlike scripts/bench-compare.py (fixture socket, identical daemon
side), this runs both TUIs against the REAL daemon for BENCH_SECONDS
(default 60), sampling RSS every 5 s and measuring CPU time consumed
over the window via /proc/<pid>/stat. The caller is responsible for
starting the containers first (CI starts 20); the script refuses to
run with fewer than 10 running containers so numbers can't be
accidentally labelled "real-daemon, many containers" when they aren't.

Usage: PLASMA_BIN=./plasma LAZYDOCKER_BIN=/path/to/lazydocker \
       python3 scripts/bench-real.py
Prints one JSON object per tool plus a markdown table.
"""
import fcntl, json, os, pty, select, signal, statistics, struct
import subprocess, sys, termios, time

PLASMA = os.path.abspath(os.environ.get("PLASMA_BIN", "./plasma"))
LZ = os.path.abspath(os.environ.get("LAZYDOCKER_BIN", "lazydocker"))
SECONDS = int(os.environ.get("BENCH_SECONDS", "60"))
CLK = os.sysconf("SC_CLK_TCK")

def running_containers():
    out = subprocess.run(["docker", "ps", "-q"], capture_output=True, text=True)
    return len([l for l in out.stdout.splitlines() if l.strip()])

def rss_kib(pid):
    with open(f"/proc/{pid}/status") as f:
        return int([l for l in f if l.startswith("VmRSS")][0].split()[1])

def cpu_seconds(pid):
    with open(f"/proc/{pid}/stat") as f:
        parts = f.read().rsplit(") ", 1)[1].split()
    utime, stime = int(parts[11]), int(parts[12])  # fields 14,15 overall
    return (utime + stime) / CLK

def measure(name, binp, version_args, env):
    # cold start
    ts = []
    for _ in range(30):
        t0 = time.perf_counter()
        subprocess.run([binp] + version_args, env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ts.append((time.perf_counter() - t0) * 1000)
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(binp, [binp], env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 140, 0, 0))
    samples, cpu0, t_start = [], None, time.time()
    while time.time() - t_start < SECONDS:
        time.sleep(5)
        while select.select([fd], [], [], 0)[0]:
            try:
                os.read(fd, 65536)
            except OSError:
                break
        try:
            samples.append(rss_kib(pid))
            if cpu0 is None:
                cpu0 = cpu_seconds(pid)
        except (FileNotFoundError, ProcessLookupError):
            break
    cpu = cpu_seconds(pid) - (cpu0 or 0)
    try:
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
    except (ProcessLookupError, ChildProcessError):
        pass
    return {
        "tool": name,
        "size_bytes": os.path.getsize(binp),
        "version_median_ms": round(statistics.median(ts), 2),
        "rss_median_kib": int(statistics.median(samples)) if samples else None,
        "rss_max_kib": max(samples) if samples else None,
        "rss_samples_kib": samples,
        "cpu_seconds_over_window": round(cpu, 3),
        "window_seconds": SECONDS,
    }

def main():
    n = running_containers()
    if n < 10:
        print(f"refusing: only {n} running containers (need >=10 for a "
              f"real-daemon benchmark label)", file=sys.stderr)
        return 1
    home = "/tmp/plasma-bench-real-home"
    os.makedirs(home, exist_ok=True)
    env = dict(os.environ, TERM="xterm-256color", HOME=home)
    env.pop("PLASMA_SOCKET", None)
    docker_version = subprocess.run(
        ["docker", "version", "--format", "{{.Server.Version}}"],
        capture_output=True, text=True).stdout.strip()
    print(f"# real-daemon bench: {n} running containers, "
          f"Docker {docker_version}, {SECONDS}s window per tool")
    results = [measure("plasma", PLASMA, ["version"], env),
               measure("lazydocker", LZ, ["--version"], env)]
    for r in results:
        print(json.dumps(r))
    p, l = results
    print(f"\n| Metric | Plasma | lazydocker |")
    print(f"|---|---|---|")
    print(f"| Binary size | {p['size_bytes']:,} B | {l['size_bytes']:,} B |")
    print(f"| Cold start (version, median of 30) | {p['version_median_ms']} ms | {l['version_median_ms']} ms |")
    print(f"| TUI RSS median ({SECONDS}s, {n} containers) | {p['rss_median_kib']:,} KiB | {l['rss_median_kib']:,} KiB |")
    print(f"| TUI RSS max | {p['rss_max_kib']:,} KiB | {l['rss_max_kib']:,} KiB |")
    print(f"| TUI CPU over {SECONDS}s | {p['cpu_seconds_over_window']} s | {l['cpu_seconds_over_window']} s |")
    return 0

if __name__ == "__main__":
    sys.exit(main())
