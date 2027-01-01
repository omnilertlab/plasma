#!/usr/bin/env bash
# Integration tests: Plasma vs the fake Docker fixture (tests/fake-docker.py).
# Usage: tests/run-tests.sh [path-to-plasma-binary]
set -u
cd "$(dirname "$0")/.."
BIN="${1:-./plasma}"
SOCK="$(mktemp -u /tmp/plasma-test-XXXXXX.sock)"
PASS=0; FAIL=0
check() { # name, condition-result
  if [ "$2" -eq 0 ]; then PASS=$((PASS+1)); echo "ok   $1";
  else FAIL=$((FAIL+1)); echo "FAIL $1"; fi
}
contains() { case "$1" in *"$2"*) return 0;; *) return 1;; esac; }

REQ_LOG="$(mktemp /tmp/plasma-req-XXXXXX.log)"
FAKE_DOCKER_LOG="$REQ_LOG" python3 tests/fake-docker.py "$SOCK" >/tmp/plasma-fake-test.log 2>&1 &
FAKE_PID=$!
trap 'kill $FAKE_PID 2>/dev/null; rm -f "$SOCK" "$REQ_LOG"' EXIT
for i in 1 2 3 4 5 6 7 8 9 10; do [ -S "$SOCK" ] && break; sleep 0.3; done
export PLASMA_SOCKET="$SOCK"

OUT="$("$BIN" doctor)"; check "doctor finds runtime" $?
contains "$OUT" "containers: 7"; check "doctor counts containers" $?
OUT="$("$BIN" ps)"; contains "$OUT" "shop-db"; check "ps lists containers" $?
contains "$OUT" "reclaimable 11.38 GB"; check "ps header reclaimable" $?
contains "$OUT" "COMPOSE STACKS"; check "ps compose grouping" $?
contains "$OUT" "old-backups-2025"; check "ps volumes ranked" $?
"$BIN" ps --json | python3 -c "import json,sys; d=json.load(sys.stdin); assert d['reclaimable_bytes']==11378000000, d['reclaimable_bytes']; assert len(d['containers'])==7"
check "ps --json valid + reclaimable bytes exact" $?
# --- v0.4: stacks / --fast / cpu_known ---
OUT="$("$BIN" stacks)"; contains "$OUT" "shop"; check "stacks lists shop project" $?
contains "$OUT" "3/4 running"; check "stacks running count" $?
OUT="$("$BIN" stacks shop)"; contains "$OUT" "shop-db"; check "stacks detail lists members" $?
contains "$OUT" "plasma start|stop|restart shop"; check "stacks detail action hint" $?
"$BIN" stacks no-such-stack >/dev/null 2>&1; [ $? -eq 1 ]; check "stacks unknown exit 1" $?
"$BIN" stacks --json | python3 -c "import json,sys; d=json.load(sys.stdin); st=d['stacks'][0]; assert st['project']=='shop' and st['containers']==4 and st['running']==3 and st['cpu_known'], st"
check "stacks --json grouped + cpu known (full)" $?
"$BIN" ps --json | python3 -c "import json,sys; d=json.load(sys.stdin); assert d['endpoint_kind']=='unix'; assert d['stacks'][0]['project']=='shop'; web=[c for c in d['containers'] if c['name']=='shop-web'][0]; assert web['cpu_known'] and web['cpu_percent_x100']>0, web"
check "ps --json cpu_known + stacks + endpoint_kind" $?
"$BIN" ps --fast --json | python3 -c "import json,sys; d=json.load(sys.stdin); web=[c for c in d['containers'] if c['name']=='shop-web'][0]; assert web['ram_bytes']>0 and not web['cpu_known'], web; assert not d['stacks'][0]['cpu_known']"
check "ps --fast RAM exact, CPU honestly unknown" $?
OUT="$("$BIN" ps --fast)"; contains "$OUT" "CPU —"; check "ps --fast shows CPU dash not fake 0.0%" $?
OUT="$("$BIN" reclaim --dry-run)"; contains "$OUT" "nothing has been deleted"; check "reclaim dry-run banner" $?
contains "$OUT" "NOT included unless you explicitly opt in"; check "volumes excluded by default" $?
"$BIN" reclaim --dry-run --json | python3 -c "import json,sys; d=json.load(sys.stdin); assert d['dry_run'] and d['total_bytes']==11378000000 and d['volume_total_bytes']==4620000000 and all(i['kind']!='volume' for i in d['items'])"
check "reclaim dry-run json exact, no volumes in items" $?
OUT="$("$BIN" why worker-old)"; contains "$OUT" "out-of-memory killer"; check "why OOM explanation" $?
contains "$OUT" "Killed"; check "why shows last logs (demuxed)" $?
OUT="$("$BIN" why docs-preview)"; contains "$OUT" "Exited cleanly"; check "why clean exit" $?
OUT="$("$BIN" ports)"; contains "$OUT" "localhost:8080"; check "port map" $?
# fixture shop-web has IPv4+IPv6 entries for 8080 (like real Docker): must
# render once and must NOT trigger the duplicate-host-port warning
[ "$(printf '%s' "$OUT" | grep -o 'localhost:8080' | wc -l)" -eq 1 ]; check "IPv4+IPv6 port deduped" $?
contains "$OUT" "claimed by more than one"; [ $? -ne 0 ]; check "no false duplicate-port warning" $?
OUT="$("$BIN" logs shop-web)"; contains "$OUT" "ready"; check "logs demuxed" $?
OUT="$("$BIN" logs shop)"; contains "$OUT" "shop-api"; check "compose project logs" $?
# MCP handshake + tools
MCP_OUT="$(printf '%s\n%s\n%s\n%s\n%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"0"}}}' \
  '{"jsonrpc":"2.0","method":"notifications/initialized"}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"reclaim_preview","arguments":{}}}' \
  '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"stop_container","arguments":{"container":"cache"}}}' \
  | "$BIN" mcp)"
contains "$MCP_OUT" "list_containers"; check "mcp tools/list" $?
contains "$MCP_OUT" "11378000000"; check "mcp reclaim_preview exact bytes" $?
contains "$MCP_OUT" "Refusing to stop"; check "mcp write confirm-gated" $?


# --- v0.3: inspect / log search / exec ---
OUT="$("$BIN" inspect shop-db)"; contains "$OUT" "unhealthy (failing streak 3)"; check "inspect health" $?
contains "$OUT" "volume shop_pgdata"; check "inspect mounts" $?
contains "$OUT" "APP_ENV=production"; check "inspect env" $?
contains "$OUT" "127.0.0.1:5432"; check "inspect ports" $?
"$BIN" inspect shop-web --json | python3 -c "import json,sys; d=json.load(sys.stdin); assert d['health']=='healthy' and d['readonly_rootfs'] and 'APP_ENV=production' in d['env']"
check "inspect --json" $?
"$BIN" inspect no-such >/dev/null 2>&1; [ $? -eq 1 ]; check "inspect unknown exit 1" $?
OUT="$("$BIN" logs --grep READY shop-web)"; contains "$OUT" "ready"; check "logs --grep match (case-insensitive)" $?
OUT="$("$BIN" logs --grep zzz-no-match shop-web)"; contains "$OUT" "no log lines match"; check "logs --grep no match" $?
"$BIN" logs --grep ready --json shop-web | python3 -c "import json,sys; d=json.load(sys.stdin); assert 'ready' in d['logs'] and d['grep']=='ready'"
check "logs --grep --json" $?
OUT="$("$BIN" exec shop-web echo hello-from-exec)"; contains "$OUT" "hello-from-exec"; check "exec command output" $?
"$BIN" exec shop-web false >/dev/null 2>&1; [ $? -eq 1 ]; check "exec exit code passes through (false)" $?
"$BIN" exec shop-web exit 7 >/dev/null 2>&1; [ $? -eq 7 ]; check "exec exit code passes through (7)" $?
OUT="$(printf 'piped-data\n' | "$BIN" exec shop-web cat)"; contains "$OUT" "piped-data"; check "exec stdin pipe (cat)" $?
OUT="$(printf 'echo in-shell\nexit 5\n' | "$BIN" exec shop-web)"; CODE=$?
contains "$OUT" "in-shell"; check "exec shell (bash probe) runs commands" $?
[ "$CODE" -eq 5 ]; check "exec shell exit code" $?
OUT="$(printf 'whoami\nexit\n' | "$BIN" exec cache)"; contains "$OUT" "root"; check "exec shell falls back to sh (no bash)" $?
"$BIN" exec worker-old echo nope >/dev/null 2>&1; [ $? -eq 1 ]; check "exec stopped container refused" $?
"$BIN" exec no-such echo nope >/dev/null 2>&1; [ $? -eq 1 ]; check "exec unknown container refused" $?

# --- v0.3: injection / confirm-bypass adversarial ---
"$BIN" why '../../images' >/dev/null 2>&1; [ $? -eq 2 ]; check "why path-injection rejected (usage)" $?
"$BIN" exec 'a/b' echo x >/dev/null 2>&1; [ $? -eq 2 ]; check "exec path-injection rejected (usage)" $?
"$BIN" stop 'cache?force=true' >/dev/null 2>&1; [ $? -eq 2 ]; check "stop query-injection rejected (usage)" $?
MCP_EVIL="$(printf '%s\n%s\n%s\n%s\n%s\n%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"0"}}}' \
  '{"jsonrpc":"2.0","method":"notifications/initialized"}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"stop_container","arguments":{"container":"cache","confirm":"true"}}}' \
  '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"reclaim_execute","arguments":{"confirm":1}}}' \
  '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"inspect_container","arguments":{"container":"shop-db"}}}' \
  '{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"logs","arguments":{"container":"shop-web","grep":"ready"}}}' \
  '{"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"list_stacks","arguments":{}}}' \
  '{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"stack_action","arguments":{"stack":"shop","action":"restart"}}}' \
  | "$BIN" mcp)"
contains "$MCP_EVIL" "Refusing to stop"; check "mcp confirm as string refused" $?
contains "$MCP_EVIL" "Refusing to reclaim"; check "mcp confirm as number refused" $?
contains "$MCP_EVIL" "unhealthy"; check "mcp inspect_container" $?
contains "$MCP_EVIL" "shop-web: ready"; check "mcp logs grep" $?
contains "$MCP_EVIL" '\"project\":\"shop\"'; check "mcp list_stacks" $?
contains "$MCP_EVIL" "Refusing to restart stack shop"; check "mcp stack_action confirm-gated" $?
# nothing the daemon saw may contain a smuggled path segment or query
if grep -qE '\.\./|%2e%2e|force=true' "$REQ_LOG"; then check "daemon never saw injection" 1; else check "daemon never saw injection" 0; fi

# Reclaim execute (no volumes): freed must equal preview
OUT="$(echo y | "$BIN" reclaim)"
contains "$OUT" "Reclaimed 11.38 GB"; check "reclaim executes previewed bytes" $?
OUT="$("$BIN" ps)"; contains "$OUT" "reclaimable 0 B"; check "after reclaim nothing left (excl volumes)" $?
contains "$OUT" "old-backups-2025"; check "volumes untouched by reclaim" $?
# Volume reclaim requires typed confirm; wrong answer deletes nothing
OUT="$(echo no | "$BIN" reclaim --volumes)"; CODE=$?
[ "$CODE" -ne 0 ]; check "volume reclaim wrong confirm refused" $?
OUT="$(echo 'DELETE VOLUMES' | "$BIN" reclaim --volumes)"
contains "$OUT" "Reclaimed 4.62 GB"; check "volume reclaim with typed confirm" $?

OUT="$("$BIN" stop cache)"; contains "$OUT" "ok"; check "stop container" $?
OUT="$("$BIN" start cache)"; contains "$OUT" "ok"; check "start container" $?
OUT="$("$BIN" restart shop)"; contains "$OUT" "shop-web"; check "restart compose project" $?

# No-runtime path
OUT="$("$BIN" --socket /tmp/plasma-no-such.sock doctor 2>&1)"; CODE=$?
[ "$CODE" -eq 3 ]; check "no runtime exit code 3" $?
contains "$OUT" "no container runtime found"; check "no runtime message" $?
"$BIN" nonsense-command >/dev/null 2>&1; [ $? -eq 2 ]; check "unknown command exit code 2" $?
"$BIN" why no-such-container >/dev/null 2>&1; [ $? -eq 1 ]; check "why unknown container exit code 1" $?

echo "---"
echo "passed=$PASS failed=$FAIL"
[ "$FAIL" -eq 0 ]
