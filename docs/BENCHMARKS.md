# Plasma benchmarks — numbers, method, and how to reproduce them

Every number in the README comes from here. If you re-run these and get
materially different results, please open an issue with your machine —
that is exactly the kind of correction we want.

## Plasma (measured by us)

Date: **1 Jan 2027**. Machine: Linux x86_64 VM, AMD EPYC 9D25, 8 GB RAM,
glibc. Build: Blood 0.0.29 pinned, `BLOOD_CPU=generic`,
`blood build --release --opt=z --lto=full`. Binary links only libc
(`ldd` shows `libc.so.6` + loader).

| Metric | Result | Method |
|---|---|---|
| Binary size (Linux x86_64) | **912,448 bytes = 0.91 MB** | `ls -l` on the release binary |
| Cold start (`plasma version`) | **1.2 ms** median | 30 runs, `time.perf_counter` around subprocess |
| `plasma doctor` end-to-end | **4.2 ms** median | 30 runs vs fake-Docker fixture; includes full snapshot fetch (containers + stats + images + volumes + df) |
| `plasma ps` end-to-end | **4.0 ms** median | same |
| Idle RSS, MCP server | **2.4 MB** | `/proc/<pid>/status` VmRSS after 0.5 s |
| Idle RSS, TUI dashboard | **3.0 MB** | VmRSS in a pty after 1.5 s, auto-refresh running |

Reproduce:

```sh
python3 tests/fake-docker.py /tmp/plasma-fake.sock &
PLASMA_SOCKET=/tmp/plasma-fake.sock python3 scripts/bench.py ./plasma /tmp/plasma-fake.sock
```

Caveats, plainly:

- `doctor`/`ps` timings are against the **fixture**, not a real daemon.
  A real Docker daemon adds its own latency, especially `/system/df`
  with many images/volumes. Plasma's own overhead is the small part.
- macOS Apple Silicon binary: **835,971 bytes = 0.84 MB** (GitHub
  Actions macos-15 build, same flags). macOS idle RAM/startup are not
  yet measured on real Mac hardware — only the size is claimed.
- RSS is resident set size of the Plasma process only. Your runtime's
  VM (Docker Desktop/Colima) uses whatever it uses — Plasma does not
  change that, and does not claim to.

## Competitors (cited, not measured by us)

Docker Desktop / OrbStack / Colima figures in the README table are from
a Dec 2026 comparison on an M4 Mac with 24 GB RAM (Docker Desktop 4.97,
OrbStack 2.2.5, Colima 0.10.3):
<https://computingforgeeks.com/docker-desktop-vs-orbstack-vs-colima/>

Reported there: Docker Desktop idle 2.9 GB RAM (engine + 1 nginx),
2.1 GB app+data disk, 2.4 s cold start to API-ready; OrbStack idle
1.0 GB; Colima idle 2.2 GB (fixed 2 GiB VM). Those are **runtime**
numbers including the VM that runs your containers. Plasma is only the
dashboard, so the honest comparison is: dashboard cost ~3 MB vs the
dashboard you get bundled with a multi-GB runtime — and if you already
run OrbStack/Colima/Podman, Plasma adds ~3 MB on top and changes
nothing else.

lazydocker binary size (~15–30 MB) is the usual Go release size range;
Portainer is a server image plus database. Neither was re-measured for
v0.1; treat those cells as approximate.
