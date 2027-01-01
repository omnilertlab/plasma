# Security model

Plasma asks for something serious: access to your Docker/Podman socket.
That socket is **root-equivalent on the host** — anything that can talk
to it can start a privileged container and own the machine. This page
states exactly what Plasma does with that access, what it never does,
and how to verify both. If any claim here is wrong, that's a security
bug: please report it (see Reporting).

## What Plasma talks to

- **One local Unix socket**, auto-detected or given via `--socket`,
  `PLASMA_SOCKET`, `DOCKER_HOST=unix://…`, or your active Docker
  context (`~/.docker/config.json` `currentContext` +
  `~/.docker/contexts/meta/*/meta.json`). `plasma doctor` prints the
  socket it chose and every candidate it tried.
- **No network listeners, no outbound connections, no telemetry, no
  account, no update checks.** The binary contains no HTTP client for
  the internet; its only socket code is the runtime Unix socket.
  `tcp://` and `ssh://` Docker hosts are refused with an explanation,
  not silently used.
- **Files read**: `~/.docker/config.json` and context `meta.json`
  files (discovery only). Plasma writes no files.

## Daemon endpoints used

Read-only: `GET /version`, `/containers/json`, `/containers/{id}/stats`,
`/containers/{id}/json` (inspect/why), `/containers/{id}/logs`,
`/images/json`, `/volumes`, `/system/df`, `/exec/{id}/json`.

Writes, each behind an explicit user action in the CLI/TUI or a
confirm-gated MCP call:

| Action | Endpoint | Gate |
|---|---|---|
| start/stop/restart | `POST /containers/{id}/start|stop|restart` | you typed/pressed it; MCP: `confirm=true` |
| remove container | `DELETE /containers/{id}` | `[y/N]` prompt (or `--yes`) |
| reclaim | `DELETE /containers/{id}`, `DELETE /images/{id}`, `POST /build/prune` | exact dry-run preview first, then `[y/N]`; MCP: preview + `confirm=true` |
| reclaim volumes | `DELETE /volumes/{name}` | CLI only, typed `DELETE VOLUMES`; **never via MCP, never in the TUI** |
| exec | `POST /containers/{id}/exec`, `POST /exec/{id}/start`, `POST /exec/{id}/resize` | you pressed `e` / ran `plasma exec`; **not exposed via MCP** |

Plasma never: creates containers, pulls images, runs `prune` endpoints
that delete beyond the previewed plan, touches volumes without the
typed confirmation, or shells out to the `docker` CLI.

## The MCP confirm gate

`plasma mcp` exposes read-only tools plus four writes
(`stop_container`, `start_container`, `restart_container`,
`reclaim_execute`). A write executes only when the call carries
`"confirm": true` — a real JSON boolean. `"true"`, `1`, `"yes"`, a
missing field, or malformed arguments all refuse, and the refusal
tells the agent to show you the preview and get your approval first.
This is a guardrail against a careless or manipulated agent, not a
cryptographic boundary: an agent that can call MCP tools can also set
`confirm=true`, so keep your MCP client's own approval prompts on for
write tools. Volumes and exec are not reachable via MCP at all.

## Input handling

- Container names/IDs from the CLI, TUI and MCP are validated
  (`valid_key`: no `/`, `?`, `#`, whitespace or control characters)
  and percent-encoded before entering a URL path, so a crafted name
  cannot smuggle extra path segments or query strings
  (`../../images/…`, `cache?force=true`) into a daemon request.
- Daemon responses are treated as untrusted: malformed JSON, wrong
  types, hostile container names and absurd sizes must not crash
  Plasma or corrupt its `--json` output. CI runs an adversarial
  fixture suite (`tests/test-adversarial.sh`) plus injection and
  confirm-bypass tests (`tests/run-tests.sh`) on every push.
- Terminal output from containers (logs, exec) is passed through as
  the container produced it — the same trust you place in
  `docker logs`/`docker exec`. Plasma's own TUI renders daemon strings
  as untrusted text.

## Supply chain

- Source is eight Blood files in this repo (`main.blood` + modules);
  Blood is early pre-alpha (pinned 0.0.29), which is itself a risk to
  weigh. The only FFI in Plasma is three termios calls + `ioctl` for
  the exec terminal handoff (`exec.blood`), declared in
  `package.blood`.
- Release binaries are built by GitHub Actions from the tagged source
  and carry **build-provenance attestations**:
  `gh attestation verify plasma-linux-x86_64 --repo omnilertlab/plasma`.
  `SHA256SUMS` is published with every release; `install.sh` verifies
  it before installing.
- The container image (`ghcr.io/omnilertlab/plasma`) is built by the
  committed `Dockerfile`: Blood 0.0.29 pinned by SHA-256 in the
  builder, static musl binary, `FROM scratch`. Rebuild it yourself
  with `docker build -t plasma .` and compare behaviour; mounting the
  socket into any image — including ours — is root-equivalent, so
  prefer building from source if that matters to you.
- macOS binaries are ad-hoc codesigned, **not notarized** (no Apple
  Developer ID). Gatekeeper will warn on direct downloads; the
  Homebrew tap and `install.sh` paths avoid quarantine. Verify the
  checksum/attestation either way.

## Reporting

Open a GitHub issue for anything that contradicts this page, or a
private security advisory on the repo for exploitable flaws. There is
no bug bounty; there is a maintainer who reads issues. Plasma is new
and has few users — assume bugs, check the reclaim preview before
confirming, and keep backups of volumes you care about.
