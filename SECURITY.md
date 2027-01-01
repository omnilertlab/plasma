# Security model

Plasma asks for something serious: access to your Docker/Podman socket.
That socket is **root-equivalent on the host** — anything that can talk
to it can start a privileged container and own the machine. This page
states exactly what Plasma does with that access, what it never does,
and how to verify both. If any claim here is wrong, that's a security
bug: please report it (see Reporting).

## What Plasma talks to

- **One runtime endpoint**, auto-detected or given via `--socket`,
  `PLASMA_SOCKET`, `DOCKER_HOST`, or your active Docker context
  (`~/.docker/config.json` `currentContext` +
  `~/.docker/contexts/meta/*/meta.json`). Three transports:
  - **Unix socket** (default): Docker, Docker Desktop, OrbStack,
    Colima and Podman socket paths.
  - **`ssh://[user@]host[:port]`**: Plasma spawns your system `ssh`
    with an argv array (no local shell) running the fixed remote
    command `docker system dial-stdio` — the same mechanism as the
    docker CLI's ssh contexts. The connection is encrypted by ssh.
    Authentication and host-key checking are **inherited from your
    ssh config and agent**: Plasma passes `-o BatchMode=yes`, so it
    never prompts for a password or a host-key confirmation; if
    `ssh user@host docker version` doesn't already work
    non-interactively, Plasma's ssh transport won't either, and
    `plasma doctor` says so. User/host are restricted to a safe
    charset and may not start with `-` (ssh option injection), and
    `--` separates options from the destination. The remote host
    needs the `docker` CLI for `dial-stdio`; Plasma always uses the
    remote host's default Docker socket (a path in the ssh URL is
    refused, not ignored). Exec over ssh uses the same hijack stream
    through the ssh child's stdin/stdout.
  - **`tcp://host:port`**: plain HTTP to the daemon API by default —
    anyone who can reach that port has root-equivalent daemon
    access, and the traffic is unencrypted; `doctor` warns whenever
    a plain tcp endpoint is in play. With `DOCKER_TLS_VERIFY=1` and
    `DOCKER_CERT_PATH` (docker CLI layout: `ca.pem`, `cert.pem`,
    `key.pem`; default `~/.docker`), Plasma speaks **TLS with client
    certificates** through the system `openssl s_client` (argv
    array, no shell; `-verify_return_error`, hostname verification
    via `-verify_hostname`/`-servername` or `-verify_ip` for IP
    literals). `DOCKER_TLS=1` without verify encrypts and presents
    the client cert but does not verify the server (docker `--tls`
    semantics) — `doctor` warns. `DOCKER_CERT_PATH` alone is treated
    as verify intent. Plasma implements no TLS itself: Blood 0.0.29
    has no default TLS backend, so the trust anchor is the same
    system OpenSSL (LibreSSL on macOS, untested on a real Mac) that
    the rest of your system uses. Host strings are restricted to a
    hostname/IP charset before spawn. A wrong CA or hostname
    mismatch is a hard failure (exit 3), never a plaintext fallback.
  `plasma doctor` prints the endpoint it chose, its kind, every
  candidate it tried, and notes for inputs it cannot honour
  (`npipe://`, `https://`, malformed endpoints).
- **No network listeners, no telemetry, no account, no update
  checks.** The only outbound connections Plasma makes are to the
  endpoint above (and, for `ssh://`, the ssh child you configured).
  There is no HTTP client for the internet.
- **Files read**: `~/.docker/config.json` and context `meta.json`
  files (discovery only), plus whatever your `ssh` reads for
  `ssh://` endpoints. Plasma writes no files.
- **Native Windows is not supported; WSL2 is.** Blood 0.0.29
  rejects the POSIX `fcntl`/`poll` surface Plasma's exec pump uses
  when targeting `x86_64-pc-windows-msvc` (CI job `windows-attempt`
  records the exact error on every push). There is no Windows
  binary; `npipe://` endpoints are reported by `doctor`, not used.
  The Linux binary inside WSL2 is CI-tested on a Windows runner
  (job `windows-wsl2`); see docs/WSL2.md for the Docker Desktop
  integration steps and what is/isn't proven.

## The `:ro` socket-mount myth, and the real read-only route

You will see this in Plasma's own README, because it is the standard
trial one-liner:

```sh
docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock:ro \
  ghcr.io/omnilertlab/plasma doctor
```

**`:ro` there does not make the Docker API read-only.** It mounts the
socket *file* read-only inside the container; it does not restrict
what API calls can be sent through the socket. Anything that can
talk to the socket — Plasma included — can start a privileged
container and own the host, `:ro` or not. We keep `:ro` in the
examples because it prevents the socket file itself being replaced
or unlinked from inside the container, but do not mistake it for a
permission boundary. The same applies to the MCP container example
and to `server.json`.

If you want a genuinely read-only Plasma (dashboard, doctor, ps,
ports, why, inspect, logs — no reclaim, no exec, no start/stop), put
a socket proxy in front of the daemon that only forwards read
endpoints, and point Plasma at the proxy:

```yaml
# compose.yaml — read-only Plasma via docker-socket-proxy.
# POST=0 blocks every write verb; only the listed read sections pass.
services:
  socket-proxy:
    image: tecnativa/docker-socket-proxy:latest
    environment:
      CONTAINERS: 1   # list/inspect/logs/stats
      IMAGES: 1
      VOLUMES: 1
      INFO: 1
      VERSION: 1
      DF: 1           # /system/df for disk + reclaim preview
      POST: 0         # no writes at all
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock:ro
    # publish only where Plasma runs; the proxy port is still
    # sensitive (read access to logs/env), so bind it locally:
    ports:
      - "127.0.0.1:2375:2375"
```

Then: `DOCKER_HOST=tcp://127.0.0.1:2375 plasma ps` (plain HTTP, but
loopback-only and read-only by proxy policy). Honest caveats:
reclaim execute, exec and start/stop/restart will fail against this
proxy — that is the point — and `reclaim --dry-run` still works
because it only reads. The proxy image is a third-party component
you are trusting with the socket instead; pin and audit it like any
other. Plasma itself has no read-only mode flag, because a flag in
the same binary that holds the socket would be theatre, not a
boundary — the proxy is the boundary.

## Daemon endpoints used

Read-only: `GET /version`, `/containers/json`, `/containers/{id}/stats`,
`/containers/{id}/json` (inspect/why), `/containers/{id}/logs`,
`/images/json`, `/volumes`, `/system/df`, `/exec/{id}/json`.

Writes, each behind an explicit user action in the CLI/TUI or a
confirm-gated MCP call:

| Action | Endpoint | Gate |
|---|---|---|
| start/stop/restart (container or compose stack) | `POST /containers/{id}/start|stop|restart` per container | you typed/pressed it; MCP: `confirm=true` |
| remove container | `DELETE /containers/{id}` | `[y/N]` prompt (or `--yes`) |
| reclaim | `DELETE /containers/{id}`, `DELETE /images/{id}`, `POST /build/prune` | exact dry-run preview first, then `[y/N]`; MCP: preview + `confirm=true` |
| reclaim volumes | `DELETE /volumes/{name}` | CLI only, typed `DELETE VOLUMES`; **never via MCP, never in the TUI** |
| exec | `POST /containers/{id}/exec`, `POST /exec/{id}/start`, `POST /exec/{id}/resize` | you pressed `e` / ran `plasma exec`; **not exposed via MCP** |

Plasma never: creates containers, pulls images, runs `prune` endpoints
that delete beyond the previewed plan, touches volumes without the
typed confirmation, or shells out to the `docker` CLI locally. (For
`ssh://` endpoints it spawns your system `ssh` with a fixed remote
command — see above; that is the one child process Plasma runs.)
Stats are fetched as pipelined one-shot requests
(`GET /containers/{id}/stats?stream=false&one-shot=true`, two rounds
200 ms apart for CPU%, one round with `--fast`); commands that don't
show stats (`doctor`, `ports`, `reclaim`, actions) fetch none.

## The MCP confirm gate

`plasma mcp` exposes read-only tools (including `list_stacks`) plus
five writes (`stop_container`, `start_container`,
`restart_container`, `stack_action`, `reclaim_execute`).
[docs/MCP-VS-BASH.md](docs/MCP-VS-BASH.md) compares this honestly
with giving your agent Bash + the docker CLI instead — including
when you shouldn't bother with Plasma MCP at all. A write executes only when the call carries
`"confirm": true` — a real JSON boolean. `"true"`, `1`, `"yes"`, a
missing field, or malformed arguments all refuse, and the refusal
tells the agent to show you the preview and get your approval first.
This is a guardrail against a careless or manipulated agent, not a
cryptographic boundary: an agent that can call MCP tools can also set
`confirm=true`, so keep your MCP client's own approval prompts on for
write tools. Volumes and exec are not reachable via MCP at all.

## Input handling

- Endpoint strings are validated before use: `tcp://` needs a real
  host:port; `ssh://` user/host may not start with `-` or contain
  shell metacharacters, and a path component is refused. A crafted
  `DOCKER_HOST` cannot smuggle ssh options (`-oProxyCommand=…` is
  rejected in `doctor` and in unit tests).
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

- Source is nine Blood files in this repo (`main.blood` + modules);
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
  prefer building from source if that matters to you. And remember
  the `:ro` mount in the trial one-liner is not a read-only API —
  see the socket-proxy section above for the real thing.
- macOS binaries are ad-hoc codesigned, **not notarized** (no Apple
  Developer ID). Gatekeeper will warn on direct downloads; the
  Homebrew tap and `install.sh` paths avoid quarantine. Verify the
  checksum/attestation either way.

## Threat model (summary)

Assets: the daemon socket (root-equivalent), your TLS client key
(`key.pem` — Plasma never reads it; only the `openssl` child opens
it, by path), container logs/env shown on screen, and the integrity
of reclaim (deleting the wrong thing).

Attackers considered: (1) a hostile or compromised daemon / MITM on
a tcp endpoint returning crafted responses; (2) a hostile MCP
client (prompt-injected agent) trying to turn read tools into
writes; (3) hostile container metadata (names, labels, log lines)
rendered in your terminal; (4) a tampered binary or build.

Mitigations, each covered by tests in CI: daemon/MCP/endpoint
parsers are fuzzed with seeded mutations on every push
(`tests/fuzz_parsers.py` — no trap, no hang, stdout JSON stays
valid) on top of the malformed-daemon adversarial suite; MCP writes
require a real JSON `true` confirm, volumes are never deleted and
exec is never exposed via MCP; endpoint strings are charset-validated
before any spawn (ssh/openssl option injection), children are
exec'd with argv arrays and fixed arguments, never a shell; TLS
verify mode fails closed on CA/hostname mismatch; reclaim shows a
byte-exact dry-run first and volumes need a typed confirmation;
release binaries carry build-provenance attestations and CI verifies
reproducible builds (two clean builds, identical SHA-256).

Out of scope, plainly: a compromised host/daemon itself (socket
access is already root), the security of your ssh/openssl
installation and config, and Blood compiler bugs (pre-alpha —
pinned version + reproducible builds bound, but do not eliminate,
that risk; see the README honesty box for the stall contingency).

## Reporting

Open a GitHub issue for anything that contradicts this page, or a
private security advisory on the repo for exploitable flaws. There is
no bug bounty; there is a maintainer who reads issues. Plasma is new
and has few users — assume bugs, check the reclaim preview before
confirming, and keep backups of volumes you care about.
