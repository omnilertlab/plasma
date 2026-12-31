#!/usr/bin/env python3
"""Record the README demo GIF: real Plasma binary, fake Docker fixture data.

The fixture is labelled on-screen ("demo data") — the binary, commands and
outputs are real; the containers are fictional (tests/fake-docker.py).
Usage: scripts/make-demo.py [./plasma] [assets/demo.gif]
"""
import os, subprocess, sys, time
from PIL import Image, ImageDraw, ImageFont

BIN = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "./plasma")
OUT = sys.argv[2] if len(sys.argv) > 2 else "assets/demo.gif"
SOCK = "/tmp/plasma-demo.sock"
W, H = 1080, 640
NAVY, PANEL, INK, MUT, CYAN, VIOLET, GREEN, AMBER = (
    (10, 17, 40), (14, 23, 48), (248, 250, 252), (148, 163, 184),
    (34, 211, 238), (167, 139, 250), (52, 211, 153), (251, 191, 36))
FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 15)
FONT_B = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 15)
FONT_S = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 13)

def run(args, inp=None):
    env = dict(os.environ, PLASMA_SOCKET=SOCK)
    r = subprocess.run([BIN] + args, env=env, input=inp, capture_output=True, text=True)
    return (r.stdout + r.stderr).replace("\r", "\n")

def frame(lines, caption):
    img = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([16, 16, W - 16, H - 16], 18, fill=PANEL, outline=(30, 42, 74), width=2)
    for i, c in enumerate([(248, 113, 113), (251, 191, 36), (52, 211, 153)]):
        d.ellipse([36 + i * 26, 34, 50 + i * 26, 48], fill=c)
    d.text((130, 33), "plasma — Docker Desktop, minus the desktop · 0.91 MB · demo data (fake Docker fixture)",
           font=FONT_S, fill=MUT)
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
        if raw.startswith(("✓", "Reclaimed")) or "Reclaimed" in raw:
            color = GREEN
        elif "⚠" in raw or "NOT included" in raw or "UNUSED" in raw:
            color = AMBER
        elif raw.startswith(("plasma —", "CONTAINERS", "IMAGES", "VOLUMES", "COMPOSE", "BUILD", "PORT", "why did", "Reclaim")):
            color = VIOLET
        lines.append((raw, color, False))
    return frame(lines, caption)

def main():
    if os.path.exists(SOCK):
        os.unlink(SOCK)
    fake = subprocess.Popen([sys.executable, "tests/fake-docker.py", SOCK],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(30):
            if os.path.exists(SOCK):
                break
            time.sleep(0.1)
        frames, durations = [], []
        def add(img, ms):
            frames.append(img); durations.append(ms)
        add(scene("plasma doctor", run(["doctor"]),
                  "Auto-detects Docker / Podman / Colima / OrbStack. Zero config."), 1800)
        add(scene("plasma ps", run(["ps"]),
                  "One screen: live RAM/CPU + disk per container, ranked. 11.38 GB reclaimable."), 2600)
        add(scene("plasma reclaim --dry-run", run(["reclaim", "--dry-run"]),
                  "Exact preview before anything is deleted. Volumes excluded by default."), 2600)
        add(scene("plasma reclaim   # confirmed", run(["reclaim"], inp="y\n"),
                  "Reclaimed 11.38 GB. Volumes untouched."), 2200)
        add(scene("plasma why worker-old", run(["why", "worker-old"]),
                  "Why did it die? Plain English + last log lines."), 2200)
        add(scene("plasma ports", run(["ports"]),
                  "Port map. MCP built in for your agent. No account, no telemetry."), 1800)
        os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
        frames[0].save(OUT, save_all=True, append_images=frames[1:],
                       duration=durations, loop=0, optimize=True)
        # also a still for the site / social
        frames[1].save(OUT.replace(".gif", ".png"))
        print(f"wrote {OUT} ({os.path.getsize(OUT)} bytes, {len(frames)} frames, "
              f"{sum(durations)/1000:.1f}s)")
    finally:
        fake.kill()

if __name__ == "__main__":
    main()
