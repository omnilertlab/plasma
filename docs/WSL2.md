# Plasma on Windows: the WSL2 path

There is **no native Windows binary**. Blood 0.0.29 rejects the
POSIX `fcntl`/`poll` surface Plasma's exec pump uses when targeting
`x86_64-pc-windows-msvc`; CI job `windows-attempt` records the exact
compiler error on every push so the claim stays honest. `npipe://`
endpoints are reported by `plasma doctor`, not used.

The supported Windows path is **WSL2**: run the Linux binary inside
your WSL2 distro, where it talks to a Unix socket exactly as on
Linux. CI job `windows-wsl2` proves this on a Windows runner: the
release Linux x86_64 binary inside a real WSL2 Ubuntu-24.04 distro
passes `version`, `doctor`, `ps --json`, `exec` and `stacks`
against a daemon socket inside the distro.

What CI does **not** prove: Docker Desktop itself is not installed
on GitHub's Windows runners, so the Docker Desktop WSL-integration
socket below is documented from Docker's own behaviour, not
CI-verified against Desktop. If it differs on your machine,
`plasma doctor` output in an issue is the fastest fix.

## Option A: Docker Desktop with WSL integration (usual case)

1. Install Docker Desktop and enable WSL2 integration for your
   distro: Docker Desktop → Settings → Resources → WSL Integration
   → enable your distro → Apply & restart.
2. Open your WSL2 distro and install Plasma there (Linux x86_64 or
   arm64 to match `uname -m`):

   ```sh
   curl -fsSL https://raw.githubusercontent.com/omnilertlab/plasma/main/install.sh | sh
   # or download plasma-linux-x86_64 from GitHub Releases into ~/bin
   ```

3. With integration enabled, Docker Desktop exposes the daemon
   socket inside the distro at `/var/run/docker.sock` — Plasma's
   default probe path, so zero config:

   ```sh
   plasma doctor   # should report the docker endpoint + containers
   plasma          # dashboard
   ```

4. If `doctor` finds nothing: confirm integration is on for *this*
   distro (`docker version` inside the distro should answer), then
   check the socket exists (`ls -l /var/run/docker.sock`). If your
   setup exposes it elsewhere, point Plasma at it explicitly:
   `PLASMA_SOCKET=/path/to/docker.sock plasma doctor`.

## Option B: daemon inside the distro (no Docker Desktop)

Install Docker Engine or Podman inside the WSL2 distro itself
(systemd enabled in `/etc/wsl.conf` for dockerd, or rootless
Podman). Plasma auto-detects `/var/run/docker.sock`, rootless
Docker (`$XDG_RUNTIME_DIR/docker.sock`) and Podman sockets
(`$XDG_RUNTIME_DIR/podman/podman.sock`, `/run/podman/podman.sock`)
the same way as on Linux.

## Option C: remote daemon from WSL2

`DOCKER_HOST=ssh://user@host plasma ps` and TLS
(`DOCKER_HOST=tcp://host:2376 DOCKER_TLS_VERIFY=1
DOCKER_CERT_PATH=~/.docker plasma ps`) work from inside WSL2
exactly as on Linux — they need the distro's `ssh` / `openssl`
packages, which Ubuntu ships by default.

## Notes

- Run Plasma **inside** the distro, not from PowerShell/cmd: the
  binary is a Linux ELF and the socket paths are distro paths.
- Keep the binary on the distro filesystem (`~/bin`), not
  `/mnt/c/...`, for sane exec permissions and speed.
- The TUI needs a real terminal: Windows Terminal with a WSL tab
  works; `plasma ps --json` etc. work anywhere.
