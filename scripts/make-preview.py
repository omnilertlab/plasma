#!/usr/bin/env python3
"""Preview video/GIF from the REAL TUI recording (site/tui-demo.gif frames).

Remotion-style composition without a JS render farm: chapter cards,
slow zoom toward the focal region, crossfades. Every terminal pixel is
from the 1 Jan 2027 PTY recording against a real Docker daemon in CI —
nothing is a mockup. Outputs site/preview.{mp4,gif} + preview-poster.png.
Needs: Pillow, ffmpeg, Space Grotesk 700 TTF (arg 1, default /tmp path).
"""
import os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
FONT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/plasma-font/sg-700.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
W, H, BAR, FPS = 1280, 620, 80, 20
PAPER, INK, RED = (244, 241, 234), (17, 17, 16), (200, 16, 46)

# frame index in tui-demo.gif, crop (x, y, w), chapter label, key hint
CHAPTERS = [
    (0,  (0, 0, 1079), "The dashboard — RAM, disk, reclaimable", "j / k"),
    (2,  (0, 0, 980),  "Why did it die? Exit 137, in plain English", "w"),
    (3,  (0, 0, 1079), "Reclaim preview — 3.78 GB, nothing deleted", "R"),
    (7,  (0, 24, 1079), "Log search — live filter inside the TUI", "/"),
    (13, (0, 0, 920),  "Exec shell — inside the container", "e"),
    (14, (0, 0, 1079), "~1 MB. One binary. No account.", "q"),
]
DUR, FADE = 2.4, 0.35

src = Image.open(os.path.join(SITE, "tui-demo.gif"))
frames = []
for i in range(src.n_frames):
    src.seek(i)
    frames.append(src.convert("RGB"))

label_f = ImageFont.truetype(FONT, 34)
num_f = ImageFont.truetype(FONT, 30)
key_f = ImageFont.truetype(MONO, 24)


def chapter_img(idx, zoom):
    fi, (cx, cy, cw), label, key = CHAPTERS[idx]
    ch = int(cw * (H - BAR) / W)
    crop = frames[fi].crop((cx, cy, cx + cw, cy + ch))
    # slow zoom toward top-left focal area (where TUI content lives)
    zw, zh = int(cw / zoom), int(ch / zoom)
    crop = crop.crop((0, 0, zw, zh)).resize((W, H - BAR), Image.LANCZOS)
    img = Image.new("RGB", (W, H), INK)
    img.paste(crop, (0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, H - BAR, W, H], fill=PAPER)
    d.rectangle([0, H - BAR, 92, H], fill=RED)
    d.text((46, H - BAR // 2), f"{idx + 1:02d}", font=num_f, fill=PAPER, anchor="mm")
    d.text((116, H - BAR // 2 + 1), label, font=label_f, fill=INK, anchor="lm")
    d.text((W - 28, H - BAR // 2 + 1), key, font=key_f, fill=RED, anchor="rm")
    return img


total = int(DUR * len(CHAPTERS) * FPS)
tmp = tempfile.mkdtemp(prefix="plasma-preview-")
poster = chapter_img(0, 1.03)
poster.save(os.path.join(SITE, "preview-poster.png"), optimize=True)
for n in range(total):
    t = n / FPS
    idx = min(int(t // DUR), len(CHAPTERS) - 1)
    local = t - idx * DUR
    zoom = 1.0 + 0.07 * (local / DUR)
    img = chapter_img(idx, zoom)
    if local < FADE and idx > 0:  # crossfade from previous chapter end
        prev = chapter_img(idx - 1, 1.07)
        img = Image.blend(prev, img, local / FADE)
    img.save(os.path.join(tmp, f"f{n:04d}.png"))

mp4 = os.path.join(SITE, "preview.mp4")
subprocess.run(["ffmpeg", "-y", "-framerate", str(FPS), "-i", f"{tmp}/f%04d.png",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "21",
                "-preset", "slow", "-movflags", "+faststart", mp4],
               check=True, capture_output=True)
gif = os.path.join(SITE, "preview.gif")
# GIF: chapter cuts only (zoom destroys GIF compression — 24 MB vs <1 MB)
stills = [chapter_img(i, 1.03).resize((960, 465), Image.LANCZOS)
          for i in range(len(CHAPTERS))]
stills[0].save(gif, save_all=True, append_images=stills[1:],
               duration=int(DUR * 1000), loop=0, optimize=True)
for p in (mp4, gif, os.path.join(SITE, "preview-poster.png")):
    print(p, os.path.getsize(p), "bytes")
