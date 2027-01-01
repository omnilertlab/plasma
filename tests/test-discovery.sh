#!/usr/bin/env bash
# Socket discovery tests with a fake HOME: Docker contexts
# (~/.docker/config.json currentContext + contexts/meta), OrbStack /
# Colima / Docker Desktop socket paths, DOCKER_HOST handling.
# Usage: tests/test-discovery.sh [path-to-plasma-binary]
set -u
cd "$(dirname "$0")/.."
BIN="$(cd "$(dirname "${1:-./plasma}")" && pwd)/$(basename "${1:-./plasma}")"
PASS=0; FAIL=0
check() {
  if [ "$2" -eq 0 ]; then PASS=$((PASS+1)); echo "ok   $1";
  else FAIL=$((FAIL+1)); echo "FAIL $1"; fi
}
contains() { case "$1" in *"$2"*) return 0;; *) return 1;; esac; }

FAKE_HOME="$(mktemp -d /tmp/plasma-home-XXXXXX)"
PIDS=""
cleanup() {
  for p in $PIDS; do kill "$p" 2>/dev/null; done
  rm -rf "$FAKE_HOME"
}
trap cleanup EXIT

start_fake() { # socket-path
  mkdir -p "$(dirname "$1")"
  python3 tests/fake-docker.py "$1" >/dev/null 2>&1 &
  PIDS="$PIDS $!"
  for i in 1 2 3 4 5 6 7 8 9 10; do [ -S "$1" ] && break; sleep 0.3; done
}

run_doctor() { # extra env assignments as args
  env -i HOME="$FAKE_HOME" PATH="$PATH" "$@" "$BIN" doctor --json 2>/dev/null
}

# 1. OrbStack socket path auto-detected (no config, no env)
start_fake "$FAKE_HOME/.orbstack/run/docker.sock"
OUT="$(run_doctor)"
contains "$OUT" ".orbstack/run/docker.sock"; check "orbstack socket in tried list" $?
# Selection only assertable when no real /var/run/docker.sock answers
# (on CI runners it does, and it legitimately wins over home paths).
if ! "$BIN" --socket /var/run/docker.sock doctor >/dev/null 2>&1; then
  contains "$OUT" '"runtime":"orbstack"'; check "orbstack selected when default absent" $?
fi

# 2. Docker context: currentContext -> meta.json endpoint wins
mkdir -p "$FAKE_HOME/.docker/contexts/meta/abc123" "$FAKE_HOME/.colima/default"
start_fake "$FAKE_HOME/.colima/default/docker.sock"
cat > "$FAKE_HOME/.docker/config.json" <<'JSON'
{"currentContext": "colima"}
JSON
cat > "$FAKE_HOME/.docker/contexts/meta/abc123/meta.json" <<JSON
{"Name": "colima", "Metadata": {}, "Endpoints": {"docker": {"Host": "unix://$FAKE_HOME/.colima/default/docker.sock", "SkipTLSVerify": false}}}
JSON
OUT="$(run_doctor)"
contains "$OUT" "Docker context 'colima'"; check "context candidate listed" $?
contains "$OUT" "\"socket\":\"$FAKE_HOME/.colima/default/docker.sock\""; check "context endpoint selected over orbstack/default" $?

# 3. DOCKER_CONTEXT env overrides config
OUT="$(run_doctor DOCKER_CONTEXT=colima)"
contains "$OUT" "\"socket\":\"$FAKE_HOME/.colima/default/docker.sock\""; check "DOCKER_CONTEXT env honoured" $?

# 4. currentContext=default falls back to probing (no context candidate)
echo '{"currentContext": "default"}' > "$FAKE_HOME/.docker/config.json"
OUT="$(run_doctor)"
contains "$OUT" "Docker context"; [ $? -ne 0 ]; check "default context = plain probing" $?

# 5. Malformed config.json: no crash, probing continues
echo 'this is {not json' > "$FAKE_HOME/.docker/config.json"
OUT="$(run_doctor)"; CODE=$?
[ "$CODE" -eq 0 ] || [ "$CODE" -eq 3 ]; check "malformed config.json does not crash (exit $CODE)" $?
contains "$OUT" '"tried"'; check "malformed config still reports tried sockets" $?

# 6. Context named but meta missing: honest note, fallback probing
echo '{"currentContext": "ghost"}' > "$FAKE_HOME/.docker/config.json"
rm -rf "$FAKE_HOME/.docker/contexts"
OUT="$(run_doctor)"
contains "$OUT" "could not resolve its endpoint"; check "unresolvable context noted honestly" $?

# 7. DOCKER_HOST unix:// honoured; tcp:// noted, not silently used
rm -f "$FAKE_HOME/.docker/config.json"
OUT="$(run_doctor "DOCKER_HOST=unix://$FAKE_HOME/.colima/default/docker.sock")"
contains "$OUT" "\"socket\":\"$FAKE_HOME/.colima/default/docker.sock\""; check "DOCKER_HOST unix:// selected" $?
OUT="$(run_doctor "DOCKER_HOST=tcp://192.0.2.10:2375")"
contains "$OUT" "plain-HTTP Docker API"; check "DOCKER_HOST tcp:// plaintext warning" $?
contains "$OUT" "192.0.2.10"; [ $? -eq 0 ]; check "DOCKER_HOST tcp:// note names the host" $?
contains "$OUT" "DOCKER_HOST: tcp://192.0.2.10:2375"; check "DOCKER_HOST tcp:// is a candidate" $?
OUT="$(run_doctor "DOCKER_HOST=tcp://192.0.2.10:2376" "DOCKER_TLS_VERIFY=1" "DOCKER_CERT_PATH=/tmp/certs")"
contains "$OUT" "TLS verify"; check "tcp+TLS verify note" $?
contains "$OUT" "DOCKER_HOST: tcp://192.0.2.10:2376"; check "tcp+TLS is a candidate" $?
OUT="$(run_doctor "DOCKER_HOST=tcp://192.0.2.10:2376" "DOCKER_TLS=1")"
contains "$OUT" "NOT verified"; check "tcp+TLS encrypt-no-verify warning" $?
OUT="$(run_doctor "DOCKER_HOST=ssh://user@vps.example")"
contains "$OUT" "DOCKER_HOST: ssh://user@vps.example"; check "DOCKER_HOST ssh:// is a candidate" $?
OUT="$(run_doctor "DOCKER_HOST=ssh://-oProxyCommand=evil")"
contains "$OUT" "bad ssh:// endpoint"; check "ssh option injection refused in doctor" $?
OUT="$(run_doctor "DOCKER_HOST=npipe:////./pipe/docker")"
contains "$OUT" "is not supported"; check "DOCKER_HOST npipe:// honest note" $?

# 8. Tried-list ordering: context before default before desktop/orbstack/colima
echo '{"currentContext": "colima"}' > "$FAKE_HOME/.docker/config.json"
mkdir -p "$FAKE_HOME/.docker/contexts/meta/abc123"
cat > "$FAKE_HOME/.docker/contexts/meta/abc123/meta.json" <<JSON
{"Name": "colima", "Endpoints": {"docker": {"Host": "unix://$FAKE_HOME/.colima/default/docker.sock"}}}
JSON
OUT="$(run_doctor)"
printf '%s' "$OUT" | python3 -c "
import json,sys
tried=json.load(sys.stdin)['tried']
def idx(sub):
    return next(i for i,t in enumerate(tried) if sub in t)
assert idx(\"Docker context\") < idx('default:') < idx('Docker Desktop') < idx('OrbStack') < idx('Colima:'), tried
print('order ok:', tried)
"
check "candidate ordering context>default>desktop>orbstack>colima" $?

echo "---"
echo "passed=$PASS failed=$FAIL"
[ "$FAIL" -eq 0 ]
