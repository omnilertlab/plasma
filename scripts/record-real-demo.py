#!/usr/bin/env python3
"""Record the README demo from a REAL container daemon.

Creates real containers with the docker CLI (nginx, redis, a stopped
container, an OOM-killed container), runs the real Plasma binary against
that daemon (doctor / ps / reclaim --dry-run / why / ports), and renders
the captured output to:
  assets/demo.gif            frames rendered from the captured output
  assets/demo.cast           asciinema v2 cast of the same session
  assets/demo-transcript.txt plain-text transcript with provenance

The on-screen header and transcript state the source from
$PLASMA_DEMO_SOURCE (required — the script refuses to label a recording
it cannot attribute). Nothing here invents containers or numbers: every
line shown is byte-for-byte Plasma's stdout/stderr from that run
(truncated to fit the frame, marked in the transcript).

Usage (needs a real Docker daemon + docker CLI):
  PLASMA_DEMO_SOURCE="real Docker daemon, GitHub Actions ubuntu-24.04, 2027-01-01" \
    python3 scripts/record-real-demo.py ./plasma
Set PLASMA_DEMO_SKIP_SETUP=1 to record against containers that already
exist (the label in PLASMA_DEMO_SOURCE must then say so).
"""
import json, os, subprocess, sys, time
from PIL import Image, ImageDraw, ImageFont

BIN = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "./plasma")
OUTDIR = sys.argv[2] if len(sys.argv) > 2 else "assets"
SOURCE = os.environ.get("PLASMA_DEMO_SOURCE", "").strip()
if not SOURCE:
    sys.exit("PLASMA_DEMO_SOURCE is required: state exactly what daemon/machine/date this records.")
W, H = 1080, 640
NAVY, PANEL, INK, MUT, CYAN, VIOLET, GREEN, AMBER = (
    (10, 17, 40), (14, 23, 48), (248, 250, 252), (148, 163, 184),
    (34, 211, 238), (167, 139, 250), (52, 211, 153), (251, 191, 36))
FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 15)
FONT_B = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 15)
FONT_S = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 13)

def sh(args, check=True):
    return subprocess.run(args, capture_output=True, text=True, check=check)

def setup_containers():
    for name in ("plasma-demo-web", "plasma-demo-cache", "plasma-demo-stopped", "plasma-demo-oom"):
        sh(["docker", "rm", "-f", name], check=False)
    sh(["docker", "run", "-d", "--name", "plasma-demo-web", "-p", "18080:80", "nginx:alpine"])
    sh(["docker", "run", "-d", "--name", "plasma-demo-cache", "-p", "16379:6379", "redis:alpine"])
    sh(["docker", "run", "--name", "plasma-demo-stopped", "alpine", "true"])
    # 32 MiB limit, allocate 200 MiB: kernel OOM-kills it (exit 137).
    # (dd to /dev/null allocates nothing — verified the hard way in CI.)
    sh(["docker", "run", "--name", "plasma-demo-oom", "-m", "32m", "python:3-alpine",
        "python3", "-c", "x=bytearray(200*1024*1024); print(len(x))"], check=False)
    time.sleep(2)

def run_plasma(args):
    r = subprocess.run([BIN] + args, capture_output=True, text=True)
    return (r.stdout + r.stderr).replace("\r", "\n").rstrip("\n")

def frame(lines, caption):
    img = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([16, 16, W - 16, H - 16], 18, fill=PANEL, outline=(30, 42, 74), width=2)
    for i, c in enumerate([(248, 113, 113), (251, 191, 36), (52, 211, 153)]):
        d.ellipse([36 + i * 26, 34, 50 + i * 26, 48], fill=c)
    d.text((130, 33), f"plasma demo — {SOURCE}"[:118], font=FONT_S, fill=MUT)
    y = 66
    for text, color, bold in lines:
        if y > H - 70:
            break
        d.text((36, y), text[:118], font=FONT_B if bold else FONT, fill=color)
        y += 21
    d.rectangle([16, H - 58, W - 16, H - 16], fill=(10, 17, 40))
    d.text((36, H - 46), caption, font=FONT_B, fill=CYAN)
    return img

def scene(cmd, output, caption, max_lines=24):
    lines = [(f"$ {cmd}", GREEN, True)]
    for raw in output.splitlines()[:max_lines]:
        color = INK
        if "Reclaimed" in raw or raw.startswith("✓"):
            color = GREEN
        elif "⚠" in raw or "NOT included" in raw or "UNUSED" in raw:
            color = AMBER
        elif raw.startswith(("plasma —", "CONTAINERS", "IMAGES", "VOLUMES", "COMPOSE",
                             "BUILD", "PORT", "why did", "Reclaim", "Runtime", "Socket")):
            color = VIOLET
        lines.append((raw, color, False))
    return frame(lines, caption)

def main():
    if os.environ.get("PLASMA_DEMO_SKIP_SETUP") != "1":
        setup_containers()
    scenes = [
        ("plasma doctor", ["doctor"],
         "Auto-detects your runtime socket. Zero config.", 2200),
        ("plasma ps", ["ps"],
         "Real containers, ranked by live RAM + disk.", 3000),
        ("plasma reclaim --dry-run", ["reclaim", "--dry-run"],
         "Exact preview. Nothing deleted. Volumes excluded.", 3000),
        ("plasma why plasma-demo-oom", ["why", "plasma-demo-oom"],
         "Why did it die? Plain English + last log lines.", 2600),
        ("plasma ports", ["ports"],
         "Port map. MCP built in. No account, no telemetry.", 2200),
    ]
    frames, durations, transcript, cast = [], [], [], []
    setup_note = ("Containers: real nginx:alpine + redis:alpine running, one stopped "
                  "alpine, one OOM-killed python:3-alpine (32 MiB limit, 200 MiB allocation), created by "
                  "scripts/record-real-demo.py. "
                  if os.environ.get("PLASMA_DEMO_SKIP_SETUP") != "1"
                  else "Container setup was skipped (PLASMA_DEMO_SKIP_SETUP=1); "
                       "whatever the source above says is what was recorded. ")
    transcript.append(f"Plasma demo transcript\nSource: {SOURCE}\n{setup_note}"
                      "Every line below is Plasma's real output from that session.\n")
    t = 0.0
    for cmd, args, caption, ms in scenes:
        out = run_plasma(args)
        frames.append(scene(cmd, out, caption))
        durations.append(ms)
        transcript.append(f"$ {cmd}\n{out}\n")
        cast.append([round(t, 2), "o", f"$ {cmd}\r\n"])
        t += 0.6
        cast.append([round(t, 2), "o", out.replace("\n", "\r\n") + "\r\n\r\n"])
        t += ms / 1000
    os.makedirs(OUTDIR, exist_ok=True)
    gif = os.path.join(OUTDIR, "demo.gif")
    frames[0].save(gif, save_all=True, append_images=frames[1:],
                   duration=durations, loop=0, optimize=True)
    frames[1].save(os.path.join(OUTDIR, "demo.png"))
    with open(os.path.join(OUTDIR, "demo.cast"), "w") as f:
        f.write(json.dumps({"version": 2, "width": 118, "height": 32,
                            "title": f"Plasma demo — {SOURCE}"}) + "\n")
        for ev in cast:
            f.write(json.dumps(ev) + "\n")
    with open(os.path.join(OUTDIR, "demo-transcript.txt"), "w") as f:
        f.write("\n".join(transcript))
    print(f"wrote {gif} ({os.path.getsize(gif)} bytes, {len(frames)} frames), "
          f"demo.cast, demo-transcript.txt — source: {SOURCE}")

if __name__ == "__main__":
    main()
