#!/usr/bin/env python3
"""Record an interactive Plasma TUI session as an asciinema cast.

Drives the real TUI in a PTY with real keystrokes: navigate, why
(OOM), reclaim preview, inspect, log search, exec shell, back, quit.
Works against a real daemon (CI) or the fixture socket (local check);
the cast header records which. The output is a standard asciinema
v2 cast — play it with `asciinema play`, embed it with the player on
the site, or render a GIF with `agg`.

Usage: scripts/record-tui.py [./plasma] [out.cast]
Env:   PLASMA_SOCKET (optional; unset = auto-detect real daemon)
       PLASMA_DEMO_SOURCE (caption recorded in the cast header)
"""
import fcntl, json, os, pty, re, select, struct, subprocess, sys
import termios, time

BIN = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "./plasma")
OUT = sys.argv[2] if len(sys.argv) > 2 else "assets/tui-demo.cast"
COLS, ROWS = 110, 36

# (delay_before, keys, note) — keys sent as-is to the PTY.
# Selection starts on the highest-RAM container; CI arranges names so
# the scripted journey lands on interesting rows regardless: w/i/l/e
# act on whatever is selected, which is always a real container.
SCRIPT = [
    (6.0, b"", "dashboard settles (first snapshot vs real daemon)"),
    (0.8, b"j", "select next"),
    (0.8, b"k", "select previous"),
    (1.2, b"G", "jump to bottom (CI: the OOM-killed container)"),
    (1.2, b"w", "why did it die?"),
    (2.5, b"b", "back"),
    (1.2, b"R", "reclaim preview (dry-run)"),
    (2.5, b"b", "back — nothing deleted"),
    (1.2, b"g", "jump to top (a running container)"),
    (1.2, b"i", "inspect: env/mounts/health"),
    (2.0, b"b", "back"),
    (1.2, b"l", "logs"),
    (1.2, b"/", "log search"),
    (0.9, b"e", "type search text"),
    (0.9, b"\x1b", "finish search (live filter)"),
    (1.6, b"b", "back"),
    (1.2, b"e", "exec shell in selected container"),
    (2.2, b"echo hello-from-inside\r", "inside the container"),
    (1.6, b"exit\r", "leave shell, TUI returns"),
    (6.0, b"q", "quit (TUI re-entry refetches snapshot first)"),
]

def main():
    env = dict(os.environ, TERM="xterm-256color")
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
    proc = subprocess.Popen([BIN], stdin=slave, stdout=slave,
                            stderr=slave, env=env, close_fds=True)
    os.close(slave)
    events = []
    t0 = time.time()
    buf = b""

    def drain(duration):
        nonlocal buf
        end = time.time() + duration
        while time.time() < end:
            r, _, _ = select.select([master], [], [], 0.05)
            if r:
                try:
                    data = os.read(master, 65536)
                except OSError:
                    return False
                if not data:
                    return False
                buf += data
                events.append([round(time.time() - t0, 3), "o",
                               data.decode(errors="replace")])
        return True

    alive = True
    for delay, keys, _note in SCRIPT:
        if not drain(delay):
            alive = False
            break
        if keys:
            try:
                os.write(master, keys)
            except OSError:
                alive = False
                break
    drain(1.0)
    try:
        rc = proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        rc = proc.wait()
    header = {
        "version": 2,
        "width": COLS,
        "height": ROWS,
        "timestamp": int(t0),
        "env": {"TERM": "xterm-256color"},
        "title": "Plasma TUI — " + os.environ.get(
            "PLASMA_DEMO_SOURCE", "interactive session"),
    }
    with open(OUT, "w") as f:
        f.write(json.dumps(header) + "\n")
        for ev in events:
            f.write(json.dumps(ev) + "\n")
    plain = re.sub(rb"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07]*\x07|\r", b"", buf)
    print(f"cast: {OUT} events={len(events)} bytes={len(buf)} rc={rc} alive={alive}")
    for needle in (b"plasma", b"Reclaim", b"inspect", b"hello-from-inside"):
        print(f"  contains {needle!r}: {needle.lower() in plain.lower()}")
    if rc != 0:
        print("--- last screen text ---")
        print(plain[-3000:].decode(errors="replace"))
    return 0 if rc == 0 else 1

if __name__ == "__main__":
    sys.exit(main())
