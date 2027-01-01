<div align="center">

<img src="assets/readme-hero.png" alt="Plasma — a ~1MB container TUI and safe MCP server" width="720">

**A ~1MB container TUI + safe MCP server: disk reclaim,
OOM crash diagnostics and port maps.**

A **~1MB** native dashboard for every container on your machine —
Docker and Podman verified against real daemons in CI, local socket,
plain `tcp://` or encrypted `ssh://` — including interactive `exec`
and compose-stack grouping; Colima and OrbStack sockets and Docker
contexts auto-detected but **experimental on real Macs (see Honesty
box)**. See what each container (or stack) costs you in RAM and
disk, reclaim gigabytes with an exact preview first, and let your
AI agent inspect it all over MCP. `plasma ps` against 20 real
containers lands in well under half a second (pipelined one-shot
stats — measured numbers in [docs/BENCHMARKS.md](docs/BENCHMARKS.md)).

No Electron. No account. No telemetry. Written in [Blood](https://github.com/anomalyco/blood).

[Install](#install) · [Demo](#demo) · [MCP](#mcp-for-ai-agents) · [Benchmarks](docs/BENCHMARKS.md) · [Site](https://omnilertlab.github.io/plasma/)

</div>

![Plasma TUI demo — chaptered recording of the real binary](assets/preview.gif)

<sub>Interactive TUI recorded 1 Jan 2027 in a PTY against a **real Docker
daemon** (29.4.2, GitHub Actions ubuntu-24.04): navigate, why-did-it-die on
a memory-limit-killed container, reclaim preview (nothing deleted),
inspect, log search, exec shell inside nginx, back, quit. The multi-GB
reclaimable figure is mostly the CI runner's preinstalled unused images —
real, and exactly what reclaim preview exists for. Play the
[asciinema cast](assets/tui-demo.cast) interactively on the
[site](https://omnilertlab.github.io/plasma/), or locally with
`asciinema play assets/tui-demo.cast`. The MCP confirm gate has its own
recording: [assets/mcp-demo.cast](assets/mcp-demo.cast) (real daemon;
preview, unconfirmed execute refused, stop refused then approved; long
payloads truncated and marked). Reproduce: `scripts/record-tui.py`,
`scripts/record-mcp.py` (need a real daemon).</sub>

> [!WARNING]
> **Plasma is new (v0.4) and Blood is early pre-alpha.** Plasma talks to
> your existing Docker/Podman socket; it never deletes anything without
> showing you exactly what will go first, and volumes are excluded unless
> you explicitly opt in. Expect bugs — please file them.

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/omnilertlab/plasma/main/install.sh | sh
# or: brew install omnilertlab/tap/plasma
# or: nix run github:omnilertlab/plasma -- doctor
plasma doctor   # finds your Docker / Podman / Colima / OrbStack socket
plasma          # keyboard-first dashboard
```

No install at all — trial it as a container. Note the `:ro` on the
socket mount does **not** make the Docker API read-only (socket
access is root-equivalent; [SECURITY.md](SECURITY.md) explains, and
gives a socket-proxy compose example for a genuinely read-only
setup):

```sh
docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock:ro \
  ghcr.io/omnilertlab/plasma doctor
docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock:ro \
  ghcr.io/omnilertlab/plasma          # the TUI
```

The image is `FROM scratch` with one static binary, built by the
committed [Dockerfile](Dockerfile) (Blood 0.0.29 pinned by SHA-256),
so `docker build -t plasma .` reproduces it from source with zero
local toolchain setup.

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

Verify a downloaded binary against its build provenance:

```sh
gh attestation verify plasma-linux-x86_64 --repo omnilertlab/plasma
```

Build from source (Blood 0.0.29, pinned):

```sh
curl -fsSL https://blood-lang.org/install.sh | sh -s -- --version 0.0.29
git clone https://github.com/omnilertlab/plasma && cd plasma
blood build --release --opt=z --lto=full -o plasma
```

## What it does

- **Auto-detects your runtime** — Docker, Docker Desktop, OrbStack,
  Colima and Podman (rootful + rootless) sockets, your active Docker
  context (`~/.docker/config.json` + `contexts/meta`), `DOCKER_CONTEXT`,
  `DOCKER_HOST=unix://…|tcp://…|ssh://…` and `PLASMA_SOCKET`.
  Remote hosts work too: `DOCKER_HOST=ssh://user@vps plasma ps`
  (system ssh + `docker system dial-stdio`, encrypted, auth/host-key
  inherited from your ssh config) or plain `tcp://host:2375`
  (no TLS — trusted LAN only, `doctor` warns, and Plasma refuses it
  if you have TLS env set rather than downgrading silently).
  `plasma doctor` shows what it found, everything it tried, and
  honest notes for inputs it cannot honour. Zero config.
- **Fast stats** — per-container stats are pipelined one-shot
  requests (all connections open at once, two rounds 50 ms apart
  for a real CPU% delta), not the sequential ~1 s-per-container
  `stream=false` sampling that made v0.3 `ps` take 3.4–4.0 s.
  `--fast` takes one round: RAM exact, CPU shown as `—` (JSON
  `cpu_known: false`) instead of a fake 0.0% when the daemon
  doesn't report it. `doctor`/`ports`/`reclaim`/actions fetch no
  stats at all.
- **One-screen cost view** — containers ranked by live RAM with CPU%,
  disk and a RAM bar; images and volumes ranked by size; header
  shows total RAM, total disk and **reclaimable GB**.
- **Compose stacks** — `plasma stacks` groups containers by compose
  project with per-stack running count, RAM, CPU and disk;
  `plasma stacks <project>` shows members; `start|stop|restart
  <project>` and `logs <project>` act on the whole stack. Same in
  the TUI (`c` for the stack view, `s/x/t` act on the selected
  stack) and MCP (`list_stacks`, confirm-gated `stack_action`).
  Grouping comes from daemon labels — Plasma never reads compose
  files or shells out to `docker compose`.
- **Reclaim wizard with dry-run** — `plasma reclaim --dry-run` lists the
  exact items and bytes (stopped containers, unused/dangling images,
  build cache). Volumes are listed separately, **off by default**, and
  need a typed `DELETE VOLUMES` confirmation. Execute and watch the
  freed counter.
- **Why did it die?** — `plasma why worker-old` explains exit code,
  OOMKilled, restart count and last log lines in plain English
  (137 = SIGKILL/OOM, 127 = command not found, …).
- **Container ops** — start/stop/restart/remove, live logs (`-f`),
  per container or per compose stack.
- **Exec shell** — press `e` in the TUI or `plasma exec <container>`:
  bash if the image has it, else sh; raw terminal with clean restore,
  resize following, exit-code passthrough. `plasma exec <c> <cmd…>`
  runs one command; stdin pipes through (`… | plasma exec web cat`).
  Works over Unix socket, `tcp://` and `ssh://` endpoints.
- **Inspect** — `plasma inspect <container>` (or `i`): env, mounts,
  health status + last check, limits, ports, restart policy.
- **Log search** — `plasma logs --grep error web`, `/` in the TUI
  (live filter), `grep` argument on the MCP `logs` tool.
- **Port map** — `plasma ports`: host→container ports, duplicate
  host-port warnings.
- **MCP server** — `plasma mcp`: your agent can list, inspect,
  diagnose and preview reclaim; writes are confirm-gated (only a real
  JSON `true` counts); volumes are never deleted and exec is never
  exposed via MCP.
- **`--json` everywhere** + documented exit codes (0 ok · 1 error ·
  2 usage · 3 no runtime) for scripts and CI.
- **Keyboard-first TUI** — `j/k` select, `e` exec shell, `i` inspect,
  `l` logs (`/` searches), `c` compose stacks, `R` reclaim preview,
  `p` ports, `w` why, `s/x/t` start/stop/restart (container or
  stack), `r` refresh (auto-refreshes every 5 s on the dashboard),
  `q` quit.

```sh
plasma doctor                  # what runtime am I talking to?
plasma ps                      # the cost view (--json, --fast)
plasma stacks                  # compose stacks grouped (plasma stacks shop)
DOCKER_HOST=ssh://user@vps plasma ps   # remote host over ssh
plasma reclaim --dry-run       # exact preview, deletes nothing
plasma reclaim                 # asks first; volumes excluded
plasma reclaim --volumes       # + unused volumes, typed confirm
plasma why <container>         # exit code, OOM, last logs, plain English
plasma inspect <container>     # env, mounts, health, limits, ports
plasma exec <container>        # shell inside it (bash, else sh)
plasma exec <container> <cmd>  # one command, exit code passes through
plasma ports                   # who owns localhost:8080?
plasma logs -f --grep error <container>   # or a compose project name
plasma mcp                     # MCP server on stdio
```

## MCP for AI agents

Claude Code:

```sh
claude mcp add plasma -- plasma mcp
```

Claude Desktop (`claude_desktop_config.json`), Cursor (`.cursor/mcp.json`)
and any other MCP client use the same shape:

```json
{
  "mcpServers": {
    "plasma": { "command": "plasma", "args": ["mcp"] }
  }
}
```

No local install? Run the MCP server from the container image
(socket mount required — see [SECURITY.md](SECURITY.md)):

```json
{
  "mcpServers": {
    "plasma": {
      "command": "docker",
      "args": ["run", "--rm", "-i",
               "-v", "/var/run/docker.sock:/var/run/docker.sock:ro",
               "ghcr.io/omnilertlab/plasma", "mcp"]
    }
  }
}
```

Tools: `list_containers`, `list_stacks`, `disk_report`,
`reclaim_preview`, `port_map`, `why_did_it_die`, `inspect_container`,
`logs` (read-only, optional `grep`) and `stop_container`,
`start_container`, `restart_container`, `stack_action`,
`reclaim_execute` (confirm-gated: the agent must show you the preview
and get your approval, then call again with `confirm: true` — only a
real JSON boolean counts; `"true"` and `1` are refused). **Volumes
are never deleted and exec is never exposed via MCP.**

Wondering why not just give your agent Bash + the docker CLI?
[docs/MCP-VS-BASH.md](docs/MCP-VS-BASH.md) is the honest comparison —
including when Plasma MCP is not worth it.

Then ask your agent: *"Why is my disk full, and what can I safely
reclaim?"* — it will answer with exact gigabytes.

## Compared with the alternatives

|  | **Plasma** | Docker Desktop | lazydocker | Portainer |
|---|---|---|---|---|
| App size | **1.08 MB**¹ (Linux x86_64; 0.98–0.99 MB arm64) | ~2.1 GB² | 12.85 MB³ | server image + DB |
| Idle RAM (dashboard) | **~4.0 MB**¹ (real daemon, 20 containers) | 2.9 GB² (engine + 1 nginx) | ~18.2 MB³ (TUI, 3 s) | server + browser tab |
| Cold start | **~0.6–1.2 ms**¹ | 2.4 s to API-ready² | 41–46 ms³ (`--version`) | boot + login |
| Works with Docker / Podman / Colima / OrbStack | ✅ Docker + Podman verified in CI (real daemons, real containers, exec included); Colima/OrbStack + Docker contexts auto-detected, experimental on real Macs; remote via `ssh://`/`tcp://` | Docker only | one socket; Podman unofficial | ✅ (server-side) |
| Exec shell into container | ✅ `e` / `plasma exec`, bash→sh probe | ✅ | ✅ | ✅ |
| Inspect env/mounts/health | ✅ | ✅ | ◐ | ✅ |
| "What ate my disk?" ranked by GB | ✅ | buried | ❌ | ◐ |
| Reclaim with exact dry-run preview | ✅ volumes separate, off by default | blunt prune | bulk prune, no preview | ◐ |
| Why did it die? (plain English) | ✅ | exit code (+ Gordon, account) | status + logs | status + logs |
| Built-in MCP for your agent | ✅ confirm-gated writes | MCP Toolkit for other servers; Gordon needs account | ❌ | ❌ |
| `--json` / CI | ✅ | ◐ | ❌ | REST API |
| Account / telemetry | none / none | account for AI features | none | admin login; BE licence key |
| Price | Free, MIT | free <250 staff, then paid | Free, MIT | CE free; BE paid |
| Compose stack view | ✅ grouped RAM/CPU/disk, stack actions (CLI/TUI/MCP) | ✅ | ✅ | ✅ |
| Kubernetes / extensions / Windows | ❌ not yet (Windows blocked upstream — see Honesty box) | ✅ | ❌ | ✅ K8s |
| Runs your containers (is a runtime) | ❌ — uses yours | ✅ | ❌ | ❌ |

<sub>¹ Measured 1 Jan 2027 on Linux x86_64 (AMD EPYC VM), generic-CPU
release build; method + reproduce scripts: [docs/BENCHMARKS.md](docs/BENCHMARKS.md).
³ lazydocker v0.25.2 official release binary, measured by us 1 Jan 2027 on
the same machine, both TUIs against the same fixture socket;
method + caveats in [docs/BENCHMARKS.md](docs/BENCHMARKS.md). lazydocker
does more (image layers, bulk prune, mouse UI) — Plasma's edge is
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
  machines as of v0.3.0 — socket paths and Docker contexts are
  auto-detected and covered by fake-HOME tests in CI; if yours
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
- **Remote hosts: ssh yes, TLS no.** `ssh://` endpoints ride your
  system ssh (encrypted, your config/agent for auth and host keys,
  BatchMode — must work unattended; verified in CI against a real
  sshd + `docker system dial-stdio`). `tcp://` is plain HTTP with
  **no TLS client certs** — trusted LAN only, warned about in
  `doctor`, and refused when TLS env vars are set. There is no
  Plasma-implemented TLS, partly because Blood's crypto is
  unaudited.
- **No Windows build.** Blood 0.0.29 rejects the POSIX
  `fcntl`/`poll` surface Plasma's exec pump uses when targeting
  `x86_64-pc-windows-msvc`; CI records the exact error on every
  push (job `windows-attempt`). WSL2 with a Linux binary + socket
  forwarding is untested. We will not claim Windows until a binary
  exists and passes the suite.
- **The `:ro` socket mount is not read-only.** See SECURITY.md —
  including the socket-proxy compose example for a genuinely
  read-only dashboard.
- **No account, no telemetry, no phone-home.** Audit the source: eight
  small Blood modules (`main`, `util`, `client`, `reclaim`, `render`,
  `cli`, `mcp`, `tui`, `exec`). What Plasma does with your socket is
  spelled out in [SECURITY.md](SECURITY.md).

## Roadmap

- Windows build (blocked on Blood's POSIX-only exec surface) ·
  TLS client certs for `tcp://` · image layer inspector (lite)
- Port conflict finder vs host listeners
- Volume backup/restore · scheduled reclaim (only once trust is earned)
- GUI (only if the TUI proves demand)

Not planned: Kubernetes, extensions, registry UI, team/RBAC — Docker
Desktop and Portainer own those, and do them well.

## Development

```sh
blood check && blood test          # 15 unit tests
blood build --release --opt=z --lto=full -o plasma
bash tests/run-tests.sh ./plasma        # 70 integration tests vs fake Docker
bash tests/test-discovery.sh ./plasma   # fake-HOME context/socket discovery
bash tests/test-adversarial.sh ./plasma # malformed-daemon fixtures
bash tests/test-transport.sh ./plasma   # tcp/ssh endpoints + stats latency
python3 scripts/bench.py ./plasma       # size / startup / idle RSS
python3 scripts/record-tui.py ./plasma assets/tui-demo.cast  # PTY TUI recording
python3 scripts/record-mcp.py ./plasma assets/mcp-demo.cast  # MCP confirm-gate recording
```

The integration suite runs against `tests/fake-docker.py`, a fake Docker
Engine API with realistic data and real mutations — reclaim must free
exactly the previewed bytes, or the suite fails. CI additionally runs
everything against **real Docker and real Podman** daemons (exec,
inspect, logs, compose stacks, `tcp://` and real-sshd `ssh://`
included), builds the container image, benchmarks against
lazydocker with 20 real containers (including `ps` latency, target
<500 ms), records the TUI/MCP demos in a PTY, and records the
Windows build rejection.

## Licence

MIT © OmniLertLab. If Plasma saved you disk, a star helps other
developers find it. ⭐
