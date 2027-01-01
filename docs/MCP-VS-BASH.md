# Plasma MCP vs Bash + docker CLI — an honest comparison

Your agent already has a shell. It can run `docker ps`, `docker stats`,
`docker system df`, `docker logs`, `docker inspect` and `docker prune`.
So why would it ever need Plasma's MCP server?

Short answer: **it doesn't need it.** Bash + the docker CLI can do
everything Plasma MCP can do, and a great deal more (build, pull,
create, exec, volumes, networks — Plasma deliberately exposes none of
those writes). If your agent is competent with the CLI and you trust
it with a shell, that is the more powerful route, and it is one less
server to install and trust.

Plasma MCP exists for the cases where that power is exactly what you
don't want to hand over. Here is the trade, plainly.

## What Plasma MCP gives you that Bash doesn't

- **Structured JSON, not screen-scraping.** `list_containers` and
  `list_stacks` return typed numbers (RAM bytes, CPU ×100 with an
  explicit `cpu_known` flag, disk bytes, reclaimable bytes per stack).
  The agent doesn't parse `docker stats` table formatting or guess
  units, and "CPU unknown" is represented honestly instead of as 0.
- **An exact reclaim preview.** `reclaim_preview` lists the precise
  items and bytes that `reclaim_execute` would delete, computed the
  same way the CLI preview is. `docker system prune --dry-run`
  doesn't exist; agents approximating it from `docker system df`
  routinely over- or under-count shared layers and build cache.
- **Confirm-gated writes.** Every write tool
  (`stop_container`, `start_container`, `restart_container`,
  `stack_action`, `reclaim_execute`) refuses unless the call carries
  `"confirm": true` — a real JSON boolean; `"true"`, `1` and `"yes"`
  are refused. The refusal text tells the agent to show you the
  preview and get approval first. Bash has no equivalent gate: a
  shell command either runs or it doesn't.
- **A hard write ceiling.** Volumes are never deleted via MCP. Exec
  is never exposed via MCP. There is no create/pull/prune-everything
  tool to talk the agent into. The worst an MCP-only agent can do is
  stop/restart containers and reclaim the previewed non-volume items.
- **No shell parsing surface.** Arguments are JSON values, validated
  and percent-encoded before they enter a daemon URL. There is no
  quoting, no `$(...)`, no `; rm -rf` class of accident — the
  injection tests in `tests/run-tests.sh` cover the names we could
  think of, and the daemon never sees a smuggled path segment.
- **Plain-English diagnostics.** `why_did_it_die` returns exit code,
  OOM flag, a human explanation (137 = SIGKILL/OOM, 127 = command not
  found, …) and the last log lines in one call, instead of the agent
  stitching `docker inspect` + `docker logs` and interpreting codes
  itself.

## What it costs you

- **Another server holding a root-equivalent socket.** Plasma talks
  to your Docker/Podman socket, and socket access is root-equivalent
  on the host (see [SECURITY.md](../SECURITY.md)). Running
  `plasma mcp` means trusting this ~1 MB binary — source in this
  repo, nine small Blood modules — with that access. Bash + docker
  CLI needs no new trust: the CLI already has it.
- **The confirm gate is a guardrail, not a boundary.** An agent that
  can call MCP tools can also set `confirm=true` without asking you.
  The gate stops careless or prompt-injected one-shot writes and
  forces a preview into the transcript; it does not cryptographically
  prove you approved. Keep your MCP client's own approval prompts on
  for write tools. (Same warning in SECURITY.md.)
- **Less power, on purpose.** No exec, no volume deletion, no image
  pull/build, no container create, no networks. If the task needs
  those, the agent needs Bash (or you) anyway.
- **A process to run.** `plasma mcp` is a stdio server your MCP
  client spawns; that's one more moving part than a shell the agent
  already has, even if it idles at ~2–3 MB.

## Rule of thumb

- Agent should **observe, diagnose and propose** (disk full? why did
  it die? what's eating RAM? what can I safely reclaim?) → Plasma
  MCP: structured, previewed, confirm-gated, volume/exec-free.
- Agent should **build, deploy and operate** (compose up, exec
  debugging, image management) → Bash + docker CLI, with whatever
  shell-approval discipline you already use.
- Both at once is fine: MCP for the read/preview path, Bash for the
  rest. They talk to the same daemon; Plasma adds no state of its own.

If that trade doesn't sound worth it for your setup, don't install
the MCP server — the TUI/CLI still work, and `plasma ps --json` gives
scripts the same structured output.
