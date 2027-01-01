<div align="center">

<img src="assets/readme-hero.png" alt="Plasma — a sub-1MB container TUI and safe MCP server" width="720">

**A sub-1MB container TUI + safe MCP server: disk reclaim,
OOM crash diagnostics and port maps.**

A **0.91 MB** native dashboard for every container on your machine —
Docker and Podman verified against real daemons in CI; Colima and
OrbStack sockets auto-detected but **experimental (not yet verified —
see Honesty box)**. See what each container costs you in
RAM and disk, reclaim gigabytes with an exact preview first, and let your
AI agent inspect it all over MCP.

No Electron. No account. No telemetry. Written in [Blood](https://github.com/anomalyco/blood).

[Install](#install) · [Demo](#demo) · [MCP](#mcp-for-ai-agents) · [Benchmarks](docs/BENCHMARKS.md) · [Site](https://omnilertlab.github.io/plasma/)

</div>

![Plasma demo](assets/demo.gif)

<sub>Demo recorded 1 Jan 2027 against a **real Docker daemon** (28.0.4,
GitHub Actions ubuntu-24.04) with real containers: nginx + redis running,
one stopped, one memory-limit-killed (exit 137). The 2.56 GB reclaimable
is mostly the CI runner's preinstalled unused images — real, and exactly
the kind of thing reclaim preview exists for. Frames are rendered from
Plasma's captured CLI output; full [transcript](assets/demo-transcript.txt)
and [asciinema cast](assets/demo.cast) are in the repo. Reproduce:
`scripts/record-real-demo.py` (needs a real daemon).</sub>

> [!WARNING]
> **Plasma is new (v0.2) and Blood is early pre-alpha.** Plasma talks to
> your existing Docker/Podman socket; it never deletes anything without
> showing you exactly what will go first, and volumes are excluded unless
> you explicitly opt in. Expect bugs — please file them.

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/omnilertlab/plasma/main/install.sh | sh
# or: brew install omnilertlab/tap/plasma
plasma doctor   # finds your Docker / Podman / Colima / OrbStack socket
plasma          # keyboard-first dashboard
```

Or download the binary directly from
[Releases](https://github.com/omnilertlab/plasma/releases) (Linux
x86_64 + arm64, macOS Apple Silicon + Intel), verify it against
`SHA256SUMS` (build provenance is attested — `gh attestation verify`),
and put it anywhere on your `PATH`. It is one file, linked only against
libc. macOS binaries are ad-hoc codesigned, **not notarized** (no Apple
Developer ID yet): if Gatekeeper objects, right-click → Open once.

Or paste this prompt into your coding agent:

```text
Install Plasma from https://github.com/omnilertlab/plasma and run `plasma doctor`.
Then show me `plasma reclaim --dry-run` before deleting anything.
```

Build from source (Blood 0.0.29, pinned):

```sh
curl -fsSL https://blood-lang.org/install.sh | sh -s -- --version 0.0.29
git clone https://github.com/omnilertlab/plasma && cd plasma
blood build --release --opt=z --lto=full -o plasma
```

## What it does

- **Auto-detects your runtime** — Docker, Docker Desktop, OrbStack,
  Colima and Podman (rootful + rootless) sockets, plus `DOCKER_HOST` and
  `PLASMA_SOCKET`. `plasma doctor` shows what it found. Zero config.
- **One-screen cost view** — containers ranked by live RAM with CPU%,
  disk and a RAM bar; images and volumes ranked by size; compose
  projects grouped; header shows total RAM, total disk and
  **reclaimable GB**.
- **Reclaim wizard with dry-run** — `plasma reclaim --dry-run` lists the
  exact items and bytes (stopped containers, unused/dangling images,
  build cache). Volumes are listed separately, **off by default**, and
  need a typed `DELETE VOLUMES` confirmation. Execute and watch the
  freed counter.
- **Why did it die?** — `plasma why worker-old` explains exit code,
  OOMKilled, restart count and last log lines in plain English
  (137 = SIGKILL/OOM, 127 = command not found, …).
- **Container ops** — start/stop/restart/remove, live logs (`-f`),
  compose-project grouping for restart/logs.
- **Port map** — `plasma ports`: host→container ports, duplicate
  host-port warnings.
- **MCP server** — `plasma mcp`: your agent can list, diagnose and
  preview reclaim; writes are confirm-gated; volumes are never deleted
  via MCP in v0.2.
- **`--json` everywhere** + documented exit codes (0 ok · 1 error ·
  2 usage · 3 no runtime) for scripts and CI.
- **Keyboard-first TUI** — `j/k` select, `r` refresh (auto-refreshes
  every 2 s on the dashboard), `R` reclaim preview, `p` ports, `w` why,
  `l` logs, `s/x/t` start/stop/restart, `q` quit.

```sh
plasma doctor                  # what runtime am I talking to?
plasma ps                      # the cost view (--json for scripts)
plasma reclaim --dry-run       # exact preview, deletes nothing
plasma reclaim                 # asks first; volumes excluded
plasma reclaim --volumes       # + unused volumes, typed confirm
plasma why <container>         # exit code, OOM, last logs, plain English
plasma ports                   # who owns localhost:8080?
plasma logs -f <container>     # or a compose project name
plasma mcp                     # MCP server on stdio
```

## MCP for AI agents

Claude Code:

```sh
claude mcp add plasma -- plasma mcp
```

Cursor / any MCP client (`mcp.json`):

```json
{
  "mcpServers": {
    "plasma": { "command": "plasma", "args": ["mcp"] }
  }
}
```

Tools: `list_containers`, `disk_report`, `reclaim_preview`, `port_map`,
`why_did_it_die`, `logs` (read-only) and `stop_container`,
`start_container`, `restart_container`, `reclaim_execute`
(confirm-gated: the agent must show you the preview and get your
approval, then call again with `confirm: true`). **Volumes are never
deleted via MCP in v0.2.**

Then ask your agent: *"Why is my disk full, and what can I safely
reclaim?"* — it will answer with exact gigabytes.

## Compared with the alternatives

|  | **Plasma** | Docker Desktop | lazydocker | Portainer |
|---|---|---|---|---|
| App size | **0.91 MB**¹ | ~2.1 GB² | 12.85 MB³ | server image + DB |
| Idle RAM (dashboard) | **~3.1–3.4 MB**¹ | 2.9 GB² (engine + 1 nginx) | ~18.2 MB³ (TUI, 3 s) | server + browser tab |
| Cold start | **~1.2 ms**¹ | 2.4 s to API-ready² | 41–46 ms³ (`--version`) | boot + login |
| Works with Docker / Podman / Colima / OrbStack | ✅ Docker + Podman verified in CI (real daemons, real containers); Colima/OrbStack auto-detected, experimental/untested | Docker only | one socket; Podman unofficial | ✅ (server-side) |
| "What ate my disk?" ranked by GB | ✅ | buried | ❌ | ◐ |
| Reclaim with exact dry-run preview | ✅ volumes separate, off by default | blunt prune | bulk prune, no preview | ◐ |
| Why did it die? (plain English) | ✅ | exit code (+ Gordon, account) | status + logs | status + logs |
| Built-in MCP for your agent | ✅ confirm-gated writes | MCP Toolkit for other servers; Gordon needs account | ❌ | ❌ |
| `--json` / CI | ✅ | ◐ | ❌ | REST API |
| Account / telemetry | none / none | account for AI features | none | admin login; BE licence key |
| Price | Free, MIT | free <250 staff, then paid | Free, MIT | CE free; BE paid |
| Kubernetes / extensions / Windows | ❌ not yet | ✅ | ❌ | ✅ K8s |
| Runs your containers (is a runtime) | ❌ — uses yours | ✅ | ❌ | ❌ |

<sub>¹ Measured 1 Jan 2027 on Linux x86_64 (AMD EPYC VM), generic-CPU
release build; method + reproduce scripts: [docs/BENCHMARKS.md](docs/BENCHMARKS.md).
³ lazydocker v0.25.2 official release binary, measured by us 1 Jan 2027 on
the same machine, both TUIs against the same fixture socket;
method + caveats in [docs/BENCHMARKS.md](docs/BENCHMARKS.md). lazydocker
does more (compose views, layers, bulk prune) — Plasma's edge is cost,
reclaim preview, why-did-it-die, `--json` and MCP.
² Dec 2026, M4 Mac 24 GB, Docker Desktop 4.97:
[computingforgeeks.com/docker-desktop-vs-orbstack-vs-colima](https://computingforgeeks.com/docker-desktop-vs-orbstack-vs-colima/) —
their measurement, not ours, and it includes the engine VM.
Docker Desktop and Portainer do a lot more than Plasma. Plasma is for
seeing what your containers cost, reclaiming disk safely, and letting
your agent help. Keep OrbStack or Colima as your runtime — Plasma sits
on top.</sub>

## Honesty box

- **Podman is verified in CI** (real Podman socket + real nginx
  container on a Linux runner, explicit socket and auto-detect, every
  push). **Colima / OrbStack are still experimental (untested)** on real
  machines as of v0.2.0 — socket paths are auto-detected; if yours
  fails, `plasma doctor` output in an issue helps us fix it fast.
  (Colima CI attempt 1 Jan 2027: Colima 0.10.3 installs on a macOS
  runner but its VZ virtual machine cannot start there — no nested
  virtualization — so Colima needs a real-Mac test; OrbStack likewise.)

- **Plasma is a dashboard, not a runtime.** It cannot shrink your Docker
  Desktop VM's RAM. If the VM itself is the problem, switch runtime
  (OrbStack/Colima/Podman) — Plasma works with all of them.
- **Blood is early pre-alpha** (pinned 0.0.29). The binary is small and
  fast; the language underneath may change. Plasma's core is a thin
  Docker-API client, so it can move if it must.
- **Local socket only.** No TLS, no remote hosts in v0.2 — partly
  because Blood's crypto is unaudited, mostly because local-first is
  the point.
- **No account, no telemetry, no phone-home.** Audit `main.blood` —
  it is one file.

## Roadmap

- Windows build · remote hosts (SSH/TLS) · image layer inspector (lite)
- Port conflict finder vs host listeners · log search
- Volume backup/restore · scheduled reclaim (only once trust is earned)
- Homebrew tap · GUI (only if the TUI proves demand)

Not planned: Kubernetes, extensions, registry UI, team/RBAC — Docker
Desktop and Portainer own those, and do them well.

## Development

```sh
blood check && blood test          # 7 unit tests
blood build --release --opt=z --lto=full -o plasma
bash tests/run-tests.sh ./plasma   # 33 integration tests vs fake Docker
python3 scripts/bench.py ./plasma  # size / startup / idle RSS
PLASMA_DEMO_SOURCE='real Docker daemon · <machine> · <date>' python3 scripts/record-real-demo.py ./plasma  # re-record demo (real daemon)
```

The integration suite runs against `tests/fake-docker.py`, a fake Docker
Engine API with realistic data and real mutations — reclaim must free
exactly the previewed bytes, or the suite fails.

## Licence

MIT © OmniLertLab. If Plasma saved you disk, a star helps other
developers find it. ⭐
