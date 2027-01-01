#!/usr/bin/env bash
# Adversarial tests: malformed/hostile daemon responses must never
# crash Plasma (Blood trap = exit 101) or produce invalid JSON.
# Usage: tests/test-adversarial.sh [path-to-plasma-binary]
set -u
cd "$(dirname "$0")/.."
BIN="$(cd "$(dirname "${1:-./plasma}")" && pwd)/$(basename "${1:-./plasma}")"
PASS=0; FAIL=0
check() {
  if [ "$2" -eq 0 ]; then PASS=$((PASS+1)); echo "ok   $1";
  else FAIL=$((FAIL+1)); echo "FAIL $1"; fi
}

for MODE in garbage-version truncated hostile-names wrong-types; do
  SOCK="$(mktemp -u /tmp/plasma-mal-XXXXXX.sock)"
  MALFORMED_MODE="$MODE" python3 tests/fake-malformed.py "$SOCK" >/dev/null 2>&1 &
  PID=$!
  for i in 1 2 3 4 5 6 7 8 9 10; do [ -S "$SOCK" ] && break; sleep 0.3; done

  for CMD in "doctor" "ps" "ps --json" "ports" "reclaim --dry-run" "reclaim --dry-run --json" "why whatever" "inspect whatever" "logs whatever"; do
    OUT="$(PLASMA_SOCKET="$SOCK" timeout 10 "$BIN" $CMD 2>&1)"; CODE=$?
    if [ "$CODE" -eq 101 ] || [ "$CODE" -eq 124 ]; then
      check "$MODE: '$CMD' no crash/timeout (exit $CODE)" 1
    else
      check "$MODE: '$CMD' no crash (exit $CODE)" 0
    fi
    case "$OUT" in *"blood trap"*) check "$MODE: '$CMD' no trap text" 1;; esac
  done

  # JSON output, when produced with exit 0, must parse
  OUT="$(PLASMA_SOCKET="$SOCK" timeout 10 "$BIN" ps --json 2>/dev/null)"; CODE=$?
  if [ "$CODE" -eq 0 ]; then
    printf '%s' "$OUT" | python3 -c "import json,sys; json.load(sys.stdin)"
    check "$MODE: ps --json parses" $?
  fi
  OUT="$(PLASMA_SOCKET="$SOCK" timeout 10 "$BIN" doctor --json 2>/dev/null)"
  printf '%s' "$OUT" | python3 -c "import json,sys; json.load(sys.stdin)"
  check "$MODE: doctor --json parses" $?

  kill "$PID" 2>/dev/null
  rm -f "$SOCK"
done

echo "---"
echo "passed=$PASS failed=$FAIL"
[ "$FAIL" -eq 0 ]
