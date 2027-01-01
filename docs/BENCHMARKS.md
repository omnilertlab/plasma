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
| Binary size (Linux x86_64) | **912,880 bytes = 0.91 MB** | `ls -l` on the release binary |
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
- Release-asset sizes, v0.2.0 (GitHub Actions builds, same flags):
  Linux x86_64 **914,760 B**, Linux arm64 **839,544 B**, macOS Apple
  Silicon **854,144 B**, macOS Intel **984,352 B** (cross-built from the
  arm64 runner, ad-hoc codesigned). All sub-1 MB. macOS idle
  RAM/startup are not yet measured on real Mac hardware — only sizes
  are claimed. The 912,880 B figure above is the local VM build used
  for the timings; CI builds differ by ~2 KB.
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

Portainer is a server image plus database; that cell is approximate.

## Plasma vs lazydocker (measured by us, 1 Jan 2027)

lazydocker **v0.25.2** official release binary
(`lazydocker_0.25.2_Linux_x86_64.tar.gz`, 4,934,171 bytes, verified
against that release's `checksums.txt`: OK) vs Plasma **v0.2.0** release
build, same machine as above (Linux x86_64 VM, AMD EPYC 9D25, 8 GB RAM).
Both TUIs ran against the **same fake-Docker fixture socket**
(`tests/fake-docker.py`, 7 fictional containers) so the daemon side is
identical and only the dashboard process differs. Four runs of
`scripts/bench-compare.py`; ranges below are min–max across runs.

| Metric | Plasma 0.2.0 | lazydocker 0.25.2 | Method |
|---|---|---|---|
| Binary size | **912,880 B = 0.91 MB** | **12,853,432 B = 12.85 MB** (14.1×) | `ls -l` on extracted release binary |
| Cold start (`version`) | **1.15–1.27 ms** median | **41–46 ms** median | 30 runs each, `time.perf_counter` around subprocess |
| TUI idle RSS after 3 s | **3,124–3,432 KiB** (~3.1–3.4 MB) | **18,560–18,684 KiB** (~18.2 MB) | VmRSS in a 140×40 pty, fixture socket |
| TUI idle RSS after 8 s | **same as 3 s** (flat) | **20,540–20,836 KiB** (~20.3 MB, still growing) | same, +5 s |

Reproduce:

```sh
# download lazydocker v0.25.2 Linux_x86_64 from
# https://github.com/jesseduffield/lazydocker/releases and verify checksums.txt
python3 scripts/bench-compare.py ./plasma /path/to/lazydocker
```

Caveats, plainly:

- The fixture is not a real daemon. Against a real Docker/Podman socket
  both dashboards also pay daemon latency; Plasma's `doctor`/`ps`
  end-to-end against the fixture is ~4 ms (above), lazydocker has no
  equivalent one-shot CLI to compare.
- lazydocker does more than Plasma (compose/service views, image
  layers, bulk prune, mouse UI) and is a mature project; Plasma's edge
  is size, start/RAM cost, reclaim preview, why-did-it-die, `--json`
  and MCP. If you want lazydocker's feature set, use lazydocker — it
  costs ~18–20 MB RAM, which is fine on most machines.
- RSS figures are the dashboard process only, same caveat as above.

## Real-daemon benchmark (CI, 1 Jan 2027, v0.3.0)

The fixture numbers above isolate the dashboard process; this section
is the same comparison against a **real Docker daemon**. Method:
GitHub Actions `ubuntu-24.04` runner, Docker 29.4.2, **20 real running
containers** (16× `alpine:3.20 sleep`, 4× `nginx:alpine`), each TUI in
a PTY for a **60 s window**, RSS sampled every 5 s from
`/proc/<pid>/status`, CPU from `/proc/<pid>/stat`. Script:
`scripts/bench-real.py` (refuses to run with <10 running containers);
CI job `bench-real` in `.github/workflows/ci.yml`, re-run on every
push. lazydocker v0.25.2 tarball verified against its release
`checksums.txt` in the same job.

| Metric | Plasma 0.3.0 | lazydocker 0.25.2 |
|---|---|---|
| Binary size | **980,328 B** | **12,853,432 B** (13.1×) |
| Cold start (`version`, median of 30) | **0.72 ms** | **29.94 ms** |
| TUI RSS median (60 s, 20 containers) | **2,784 KiB** | **24,956 KiB** (9.0×) |
| TUI RSS max | **3,592 KiB** | **26,376 KiB** |
| TUI CPU over 60 s | **0.0 s** | **0.96 s** |

Caveats, plainly:

- GitHub-hosted runner, not a desktop; absolute numbers will differ
  on your machine, ratios are the point.
- Dashboard process only — the daemon's own CPU/RAM is excluded for
  both, and lazydocker does more (compose views, layers, mouse UI).
- Plasma's snapshot against a real daemon is not instant: `doctor`/
  `ps` took ~3.4–4.0 s end-to-end on the CI runner with 3 containers,
  because per-container stats (`stream=false`, ~1 s sample each) are
  fetched sequentially. The TUI therefore auto-refreshes every 5 s
  and navigation never refetches. Parallelising stats is future work;
  the 0.72 ms cold start is process start, not daemon round-trips.

## ps latency: v0.3 → v0.4 (the stats fix)

**Before (v0.3.0, real daemon, CI):** `doctor`/`ps` took
**~3.4–4.0 s** end-to-end on the GitHub Actions runner with just
3 containers. Cause: per-container stats were fetched sequentially
with `stream=false`, and Docker waits ~1 s per container to build
`precpu_stats`. At 20 containers that design costs tens of seconds;
the TUI hid it with a 5 s auto-refresh and no-refetch navigation,
but `ps` paid it in full.

**After (v0.4.0):** stats are pipelined one-shot requests
(`stats?stream=false&one-shot=true`, all connections opened and sent
before any response is read, batches of 32). Full mode takes two
rounds 200 ms apart and derives CPU% from the counter delta;
`--fast` takes one round (RAM exact, CPU honestly unknown unless
the daemon reports `precpu_stats`). The four list calls
(containers/images/volumes/df) are pipelined the same way — on a
real daemon `/system/df` is usually the long pole — and commands
that don't show stats fetch none. ssh:// endpoints fall
back to sequential per-request ssh (each request is its own
`dial-stdio`), so remote `ps` pays ssh round-trips per container —
`--fast` halves that; this is stated, not hidden.

Fixture measurement (this repo, `tests/test-transport.sh`: fake
daemon with 24 running containers, classic stats delayed 1 s each
to mimic a real daemon, one-shot delayed 10 ms):

| Command | v0.4.0 | Notes |
|---|---|---|
| `plasma ps --json` (full) | **115 ms** | two rounds, 50 ms CPU window |
| `plasma ps --fast --json` | **43 ms** | one round, `cpu_known: false` |
| `plasma doctor` | **7 ms** | no stats fetched |

Real-daemon measurement (CI job `bench-real`, 1 Jan 2027, Docker
29.4.2, 20 real running containers, median of 7):

| Command | v0.4.0 median | Runs |
|---|---|---|
| `plasma ps --json` (full) | **304 ms** | 299–308 ms |
| `plasma ps --fast --json` | **247 ms** | 241–251 ms |
| `plasma doctor` | **238 ms** | 234–246 ms |
| `plasma stacks --json` | **334 ms** | — |

CPU was known for 20/20 running containers in full mode. Most of
the remaining time is the daemon's own `/system/df` on a runner
full of preinstalled images (`doctor`, which fetches no stats, is
238 ms) — Plasma's stats rounds add ~60 ms over that floor in full
mode. Earlier iterations of this fix measured 481 ms and 504 ms
median on slower-df runs; the shipped design (lists pipelined from
t=0, 50 ms CPU window) is the 304 ms above. CI asserts both `ps`
medians < 500 ms with `pipefail` set, so a regression — or a much
slower daemon — turns CI red rather than the claim quietly
rotting. Your daemon's df cost will differ; `plasma doctor` timing
is a quick proxy for it.

Same run, TUI vs lazydocker (60 s, 20 containers): Plasma binary
1,084,296 B, cold start 0.61 ms median, TUI RSS median/max
3,972 KiB, CPU 0.03 s; lazydocker 12,853,432 B, 29.67 ms,
24,796/26,268 KiB, 0.94 s. Plasma grew from v0.3 (980,328 B,
2,784 KiB) with the tcp/ssh transports and stacks — stated, not
hidden; it is still ~12× smaller and ~6× lighter than lazydocker
in this measurement.

## v0.5.0: scale, remote parallelism, TLS, fuzz, reproducibility

- **Per-platform sizes** (v0.4.0 release assets; v0.5.0 assets are
  listed on the release page and in the flake/brew hashes):
  Linux x86_64 1,084,296 B, Linux arm64 984,952 B,
  macOS Apple Silicon 1,005,024 B, macOS Intel 1,155,360 B.
  "~1 MB" is that range. Local v0.5.0 Linux x86_64 build:
  1,093,808 B.
- **Lead number is end-to-end latency, not cold start.** Cold start
  (~0.6 ms) is process start only; what a user waits for is `ps`
  against a real daemon (~304 ms median at 20 containers, v0.4 CI;
  p95 now asserted in CI too, 15 runs). Scale job `bench-scale`
  measures median + p95 at **120 real containers** on every push
  and asserts ps p95 < 2 s. First CI run (1 Jan 2027, Docker
  29.4.2, ubuntu-24.04 runner, 15 runs): `ps` full **median
  669 ms, p95 742 ms** (CPU known 120/120), `ps --fast` median
  582 / p95 588 ms, `doctor` 535/557 ms, `stacks` 677/701 ms.
  Same run at 20 containers: `ps` full **median 302 ms, p95
  308 ms**. Most of the floor is the daemon's own `/system/df`
  (doctor at 120 containers, no stats: 535 ms).
- **ssh/TLS parallelism** (fixture, `tests/test-transport.sh`):
  24 running containers, 100 ms simulated RTT per ssh connection.
  Sequential per-request ssh (v0.4 design) would pay ~52 connections
  ≈ 5.2 s of RTT alone; v0.5 parallel batches (16) measured
  **1,039 ms** end-to-end in CI (2,096 ms on the local 1.5-CPU VM;
  the remainder is mostly spawning 52 Python shim processes, which
  real `ssh`, a small C binary, does not cost). The test asserts
  < 3 s.
- **TLS fixture**: `ps --json` over mTLS (openssl s_client children,
  7-container fixture) measured 198 ms locally; wrong-CA and
  plain-to-TLS-daemon both fail closed (exit 3) in the same suite.
- **TUI refresh** is event-driven (`GET /events` stream + 30 s
  stats tick) instead of 5 s polling: idle daemon traffic is zero
  between events; verified in a PTY against the fixture's `/events`
  stream and its fallback when the stream dies.
- **Fuzzing**: `tests/fuzz_parsers.py`, seeded (20270101), bounded
  in CI (150 daemon-response + 100 MCP-input + 50 endpoint cases):
  no trap, no hang, stdout JSON stays valid.
- **Reproducible builds**: two clean-directory builds produced
  identical SHA-256 locally
  (`750dea73c67f85bf68793794408741d2d41c157c221a811cf663b9072b05aeca`
  for the local v0.5.0 Linux x86_64 build at the time of writing);
  CI job `reproducible` re-verifies on every push and publishes
  the hashes.
