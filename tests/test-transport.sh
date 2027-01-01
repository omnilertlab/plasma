#!/usr/bin/env bash
# Transport tests: tcp:// and ssh:// endpoints against the fake daemon,
# plus the pipelined-stats latency regression test (20 containers).
#
# ssh is exercised through a shim `ssh` on PATH that bridges
# stdin/stdout to the fake daemon's Unix socket — the same byte stream
# `docker system dial-stdio` would carry. It proves Plasma's ssh
# spawn/argv, HTTP-over-ssh and exec-over-ssh paths end to end; a real
# OpenSSH server is not available in CI, and README/SECURITY say so.
#
# Usage: tests/test-transport.sh [path-to-plasma-binary]
set -u
cd "$(dirname "$0")/.."
BIN="$(cd "$(dirname "${1:-./plasma}")" && pwd)/$(basename "${1:-./plasma}")"
PASS=0; FAIL=0
check() {
  if [ "$2" -eq 0 ]; then PASS=$((PASS+1)); echo "ok   $1";
  else FAIL=$((FAIL+1)); echo "FAIL $1"; fi
}
contains() { case "$1" in *"$2"*) return 0;; *) return 1;; esac; }

SOCK="$(mktemp -u /tmp/plasma-transport-XXXXXX.sock)"
TCP_PORT=18765
REQ_LOG="$(mktemp /tmp/plasma-transport-req-XXXXXX.log)"
FAKE_DOCKER_LOG="$REQ_LOG" python3 tests/fake-docker.py "$SOCK" "$TCP_PORT" >/dev/null 2>&1 &
FAKE_PID=$!
SHIM_DIR="$(mktemp -d /tmp/plasma-ssh-shim-XXXXXX)"
cleanup() { kill $FAKE_PID 2>/dev/null; rm -rf "$SHIM_DIR" "$SOCK" "$REQ_LOG"; }
trap cleanup EXIT
for i in 1 2 3 4 5 6 7 8 9 10; do [ -S "$SOCK" ] && break; sleep 0.3; done
sleep 0.5

# --- tcp:// ---
OUT="$(DOCKER_HOST="tcp://127.0.0.1:$TCP_PORT" "$BIN" doctor)"
contains "$OUT" "endpoint:   tcp://127.0.0.1:$TCP_PORT (tcp)"; check "tcp doctor" $?
contains "$OUT" "plain-HTTP Docker API"; check "tcp doctor plaintext warning" $?
DOCKER_HOST="tcp://127.0.0.1:$TCP_PORT" "$BIN" ps --json | python3 -c "
import json,sys; d=json.load(sys.stdin)
assert d['endpoint_kind']=='tcp', d['endpoint_kind']
assert len(d['containers'])==7
web=[c for c in d['containers'] if c['name']=='shop-web'][0]
assert web['cpu_known'] and web['cpu_percent_x100']>0, web"
check "tcp ps --json full stats" $?
OUT="$(DOCKER_HOST="tcp://127.0.0.1:$TCP_PORT" "$BIN" exec shop-web echo hello-over-tcp)"
contains "$OUT" "hello-over-tcp"; check "tcp exec command" $?
OUT="$(printf 'echo in-tcp-shell\nexit 5\n' | DOCKER_HOST="tcp://127.0.0.1:$TCP_PORT" "$BIN" exec shop-web)"; CODE=$?
contains "$OUT" "in-tcp-shell"; check "tcp exec shell" $?
[ "$CODE" -eq 5 ]; check "tcp exec shell exit code" $?
OUT="$(DOCKER_HOST="tcp://127.0.0.1:$TCP_PORT" "$BIN" stacks shop)"
contains "$OUT" "shop-db"; check "tcp stacks" $?
# bad tcp endpoint is a clean error, not a crash
OUT="$("$BIN" --socket "tcp://127.0.0.1:1" doctor 2>&1)"; CODE=$?
[ "$CODE" -eq 3 ]; check "tcp unreachable exit 3" $?
OUT="$("$BIN" --socket "tcp://nonsense" doctor 2>&1)"; CODE=$?
[ "$CODE" -eq 3 ]; check "tcp malformed exit 3" $?
contains "$OUT" "bad tcp:// endpoint"; check "tcp malformed explained" $?

# --- ssh:// via shim ---
cat > "$SHIM_DIR/ssh" <<'SHIM'
#!/usr/bin/env python3
"""Fake ssh: ignore options/host/remote command, bridge stdio to the
fake daemon socket named by FAKE_DOCKER_SOCK. Records argv."""
import os, socket, sys, threading
log = os.environ.get("FAKE_SSH_ARGV_LOG")
if log:
    with open(log, "a") as fh:
        fh.write(repr(sys.argv[1:]) + "\n")
delay = float(os.environ.get("FAKE_SSH_DELAY_MS", "0")) / 1000.0
if delay:
    import time; time.sleep(delay)  # simulated WAN RTT per ssh connection
sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
sock.connect(os.environ["FAKE_DOCKER_SOCK"])
def pump(src, dst):
    try:
        while True:
            data = src.recv(65536) if hasattr(src, "recv") else os.read(src, 65536)
            if not data:
                break
            if hasattr(dst, "sendall"):
                dst.sendall(data)
            else:
                os.write(dst, data)
    except OSError:
        pass
    finally:
        try:
            if hasattr(dst, "shutdown"):
                dst.shutdown(socket.SHUT_WR)
        except OSError:
            pass
t = threading.Thread(target=pump, args=(0, sock), daemon=True)
t.start()
pump(sock, 1)
SHIM
chmod +x "$SHIM_DIR/ssh"
ARGV_LOG="$(mktemp /tmp/plasma-ssh-argv-XXXXXX.log)"
export FAKE_DOCKER_SOCK="$SOCK" FAKE_SSH_ARGV_LOG="$ARGV_LOG"
SSH_PATH="$SHIM_DIR:$PATH"

OUT="$(PATH="$SSH_PATH" DOCKER_HOST="ssh://deploy@vps.example:2222" "$BIN" doctor)"
contains "$OUT" "endpoint:   ssh://deploy@vps.example:2222 (ssh)"; check "ssh doctor" $?
PATH="$SSH_PATH" DOCKER_HOST="ssh://deploy@vps.example:2222" "$BIN" ps --json | python3 -c "
import json,sys; d=json.load(sys.stdin)
assert d['endpoint_kind']=='ssh', d['endpoint_kind']
assert len(d['containers'])==7"
check "ssh ps --json" $?
OUT="$(PATH="$SSH_PATH" DOCKER_HOST="ssh://deploy@vps.example" "$BIN" exec shop-web echo hello-over-ssh)"
contains "$OUT" "hello-over-ssh"; check "ssh exec command" $?
PATH="$SSH_PATH" DOCKER_HOST="ssh://deploy@vps.example" "$BIN" exec shop-web sh -c 'exit 7' >/dev/null 2>&1
[ $? -eq 7 ]; check "ssh exec exit code passes through" $?
OUT="$(printf 'piped-over-ssh\n' | PATH="$SSH_PATH" DOCKER_HOST="ssh://deploy@vps.example" "$BIN" exec shop-web cat)"
contains "$OUT" "piped-over-ssh"; check "ssh exec stdin pipe (cat)" $?
OUT="$(printf 'echo in-ssh-shell\nexit 5\n' | PATH="$SSH_PATH" DOCKER_HOST="ssh://deploy@vps.example" "$BIN" exec shop-web)"; CODE=$?
contains "$OUT" "in-ssh-shell"; check "ssh exec shell" $?
[ "$CODE" -eq 5 ]; check "ssh exec shell exit code" $?
OUT="$(PATH="$SSH_PATH" DOCKER_HOST="ssh://deploy@vps.example" "$BIN" stacks)"
contains "$OUT" "shop"; check "ssh stacks" $?
# argv hygiene: BatchMode, -- separator, fixed remote command, no shell
grep -q "BatchMode=yes" "$ARGV_LOG"; check "ssh argv BatchMode" $?
grep -q "'--', 'deploy@vps.example', 'docker', 'system', 'dial-stdio'" "$ARGV_LOG"
check "ssh argv fixed dial-stdio command" $?
grep -q "'-p', '2222'" "$ARGV_LOG"; check "ssh argv port" $?
rm -f "$ARGV_LOG"
# ssh validation: option injection never reaches spawn
OUT="$("$BIN" --socket "ssh://-oProxyCommand=evil" doctor 2>&1)"; CODE=$?
[ "$CODE" -eq 3 ]; check "ssh injection exit 3" $?
contains "$OUT" "bad ssh:// endpoint"; check "ssh injection explained" $?

# --- latency: 20 extra running containers, classic stats 1s each ---
# Sequential classic stats (v0.3) would take >20s here. Pipelined
# one-shot rounds must land ps well under 500ms; --fast even less.
kill $FAKE_PID 2>/dev/null; sleep 0.3
SOCK2="$(mktemp -u /tmp/plasma-latency-XXXXXX.sock)"
REQ_LOG2="$(mktemp /tmp/plasma-latency-req-XXXXXX.log)"
FAKE_DOCKER_LOG="$REQ_LOG2" FAKE_DOCKER_EXTRA_RUNNING=20 \
  FAKE_DOCKER_STATS_DELAY_MS=1000 \
  python3 tests/fake-docker.py "$SOCK2" >/dev/null 2>&1 &
FAKE_PID=$!
for i in 1 2 3 4 5 6 7 8 9 10; do [ -S "$SOCK2" ] && break; sleep 0.3; done
python3 - "$BIN" "$SOCK2" <<'PY'
import json, os, subprocess, sys, time
binp, sock = sys.argv[1], sys.argv[2]
env = dict(os.environ, PLASMA_SOCKET=sock)
def timed(args):
    t0 = time.perf_counter()
    out = subprocess.run([binp] + args, env=env, capture_output=True, text=True, timeout=30)
    return (time.perf_counter() - t0) * 1000, out
ms, out = timed(["ps", "--json"])
d = json.loads(out.stdout)
running = [c for c in d["containers"] if c["state"] == "running"]
print(f"ps full: {ms:.0f} ms, {len(running)} running containers")
assert len(running) >= 20, len(running)
assert all(c["cpu_known"] for c in running), "full mode must know CPU"
assert ms < 500, f"ps full took {ms:.0f} ms (target <500)"
ms_fast, out = timed(["ps", "--fast", "--json"])
d = json.loads(out.stdout)
running = [c for c in d["containers"] if c["state"] == "running"]
print(f"ps --fast: {ms_fast:.0f} ms")
assert all(c["ram_bytes"] > 0 for c in running)
assert not any(c["cpu_known"] for c in running), "--fast CPU must be unknown vs one-shot daemon"
assert ms_fast < 500, f"ps --fast took {ms_fast:.0f} ms"
ms_doc, _ = timed(["doctor"])
print(f"doctor (no stats): {ms_doc:.0f} ms")
assert ms_doc < 500
PY
check "latency 20 containers ps<500ms full+fast, doctor no-stats" $?
grep -q "one-shot=true" "$REQ_LOG2"; check "stats use one-shot" $?
if grep "stats" "$REQ_LOG2" | grep -qv "one-shot=true"; then
  check "no classic sequential stats requests" 1
else
  check "no classic sequential stats requests" 0
fi

# --- ssh parallel: 100ms simulated RTT per ssh connection, 24 running ---
# Sequential per-request ssh (v0.4) pays ~52 connections x 100ms = ~5.2s
# for ps (lists + 2 stats rounds). Parallel batches (16) must land far
# under that; bound is generous for slow CI.
export FAKE_DOCKER_SOCK="$SOCK2"
python3 - "$BIN" "$SSH_PATH" <<'PYEOF'
import json, os, subprocess, sys, time
binp, ssh_path = sys.argv[1], sys.argv[2]
env = dict(os.environ, PATH=ssh_path, DOCKER_HOST="ssh://deploy@vps.example",
           FAKE_SSH_DELAY_MS="100")
env.pop("PLASMA_SOCKET", None)
t0 = time.perf_counter()
out = subprocess.run([binp, "ps", "--json"], env=env, capture_output=True, text=True, timeout=60)
ms = (time.perf_counter() - t0) * 1000
d = json.loads(out.stdout)
running = [c for c in d["containers"] if c["state"] == "running"]
print(f"ssh ps (100ms RTT/conn): {ms:.0f} ms, {len(running)} running")
assert len(running) >= 20 and all(c["cpu_known"] for c in running)
assert ms < 3000, f"ssh ps took {ms:.0f} ms - parallel batches regressed?"
PYEOF
check "ssh ps parallel under simulated WAN RTT" $?
rm -f "$SOCK2" "$REQ_LOG2"

# --- TLS tcp:// (mTLS via system openssl, docker CLI cert layout) ---
# Real certs, real TLS handshake, client-cert required by the server,
# IP verification on. Wrong CA must be refused.
if command -v openssl >/dev/null 2>&1; then
  TLS_DIR="$(mktemp -d /tmp/plasma-tls-XXXXXX)"
  SOCK3="$(mktemp -u /tmp/plasma-tls-XXXXXX.sock)"
  python3 tests/fake-docker.py "$SOCK3" >/dev/null 2>&1 &
  FAKE_PID=$!
  for i in 1 2 3 4 5 6 7 8 9 10; do [ -S "$SOCK3" ] && break; sleep 0.3; done
  (
    cd "$TLS_DIR"
    openssl req -x509 -newkey rsa:2048 -keyout ca-key.pem -out ca.pem -days 2 -nodes -subj "/CN=plasma-test-ca" 2>/dev/null
    openssl req -newkey rsa:2048 -keyout server-key.pem -out server.csr -nodes -subj "/CN=127.0.0.1" 2>/dev/null
    printf "subjectAltName=IP:127.0.0.1,DNS:localhost\n" > ext.cnf
    openssl x509 -req -in server.csr -CA ca.pem -CAkey ca-key.pem -CAcreateserial -out server-cert.pem -days 2 -extfile ext.cnf 2>/dev/null
    openssl req -newkey rsa:2048 -keyout key.pem -out client.csr -nodes -subj "/CN=client" 2>/dev/null
    openssl x509 -req -in client.csr -CA ca.pem -CAkey ca-key.pem -CAcreateserial -out cert.pem -days 2 2>/dev/null
    mkdir bad && cp cert.pem key.pem bad/
    openssl req -x509 -newkey rsa:2048 -keyout bad/ca-key.pem -out bad/ca.pem -days 1 -nodes -subj "/CN=wrong-ca" 2>/dev/null
  )
  TLS_PORT=18766
  TLS_DIR="$TLS_DIR" SOCK3="$SOCK3" TLS_PORT="$TLS_PORT" python3 tests/tls-proxy.py >/dev/null 2>&1 &
  TLS_PID=$!
  sleep 1
  OUT="$(DOCKER_HOST="tcp://127.0.0.1:$TLS_PORT" DOCKER_TLS_VERIFY=1 DOCKER_CERT_PATH="$TLS_DIR" "$BIN" doctor)"
  contains "$OUT" "docker-tls"; check "tls doctor (verify, IP SAN)" $?
  DOCKER_HOST="tcp://127.0.0.1:$TLS_PORT" DOCKER_TLS_VERIFY=1 DOCKER_CERT_PATH="$TLS_DIR" "$BIN" ps --json | python3 -c "
import json,sys; d=json.load(sys.stdin)
assert d['endpoint_kind']=='tcp' and len(d['containers'])==7, d.get('containers')
web=[c for c in d['containers'] if c['name']=='shop-web'][0]
assert web['cpu_known'], web"
  check "tls ps --json full stats (parallel openssl)" $?
  OUT="$(DOCKER_HOST="tcp://127.0.0.1:$TLS_PORT" DOCKER_TLS_VERIFY=1 DOCKER_CERT_PATH="$TLS_DIR" "$BIN" exec shop-web echo hello-over-tls)"
  contains "$OUT" "hello-over-tls"; check "tls exec command" $?
  OUT="$(printf 'echo in-tls-shell\nexit 5\n' | DOCKER_HOST="tcp://127.0.0.1:$TLS_PORT" DOCKER_TLS_VERIFY=1 DOCKER_CERT_PATH="$TLS_DIR" "$BIN" exec shop-web)"; CODE=$?
  contains "$OUT" "in-tls-shell"; check "tls exec shell" $?
  [ "$CODE" -eq 5 ]; check "tls exec shell exit code" $?
  OUT="$(DOCKER_HOST="tcp://127.0.0.1:$TLS_PORT" DOCKER_TLS_VERIFY=1 DOCKER_CERT_PATH="$TLS_DIR/bad" "$BIN" doctor 2>&1)"; CODE=$?
  [ "$CODE" -eq 3 ]; check "tls wrong CA refused (exit 3)" $?
  OUT="$(DOCKER_HOST="tcp://127.0.0.1:$TLS_PORT" "$BIN" doctor 2>&1)"; CODE=$?
  [ "$CODE" -eq 3 ]; check "plain tcp to TLS daemon fails cleanly (exit 3)" $?
  kill $TLS_PID 2>/dev/null
  rm -rf "$TLS_DIR" "$SOCK3"
else
  echo "skip tls tests (no openssl)"
fi

echo "---"
echo "passed=$PASS failed=$FAIL"
[ "$FAIL" -eq 0 ]
