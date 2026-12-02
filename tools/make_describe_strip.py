"""The README's "Describe it" strip: idea + reference photo -> 4 pictures (the picked one marked)
-> painted model -> print colours.

python tools/make_describe_strip.py <job_dir> <renders_dir> <name> <out.jpg>
Expects <renders_dir>/<name>_painted.png and <name>_print.png (transparent, from hero_render.py).
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont


def crop_alpha(im, pad=24):
    box = im.getchannel("A").getbbox()
    im = im.crop(box)
    canvas = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
    canvas.paste(im, (pad, pad))
    return canvas


def fit(im, w, h):
    s = min(w / im.width, h / im.height)
    return im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)


def rounded(im, radius):
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width - 1, im.height - 1), radius, fill=255)
    im = im.convert("RGBA")
    im.putalpha(mask)
    return im


def font(size, bold=False):
    for name in (("segoeuib.ttf" if bold else "segoeui.ttf"), "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()

job_dir, renders, name, out = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
job = json.loads((job_dir / "job.json").read_text())
im = job["imagine"]
cands = [c for c in im["candidates"] if c.get("round") == im["candidates"][im["chosen"]]["round"]][:4]
chosen = im["candidates"][im["chosen"]]["file"]
refs = job["params"].get("refs") or []

W, H = 2400, 760
bg = Image.new("RGB", (W, H))
for y in range(H):
    t = y / H
    ImageDraw.Draw(bg).line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip((16, 19, 28), (32, 38, 54))))
bg = bg.convert("RGBA")
d = ImageDraw.Draw(bg)
label = font(30, True)
small = font(26)
accent = (160, 170, 255, 255)


def heading(x, text):
    d.text((x, 40), text, font=label, fill=(232, 235, 242, 255))


def arrow(x):
    d.text((x, H // 2 + 20), "→", font=font(72, True), fill=accent, anchor="mm")


# 1. the idea and the reference photo
heading(60, "1  Type an idea")
box = (60, 110, 470, 190)
d.rounded_rectangle(box, 16, fill=(22, 26, 36, 255), outline=(90, 100, 140, 255), width=2)
d.text((84, 150), f"“{job['params']['idea']}”", font=font(34, True), fill=(232, 235, 242, 255), anchor="lm")
if refs:
    d.text((60, 220), "+ a reference photo", font=small, fill=(139, 147, 167, 255))
    ph = rounded(Image.open(job_dir / refs[0]).convert("RGB"), 1)
    ph = fit(ph, 300, 400)
    ph = rounded(ph, 18)
    bg.alpha_composite(ph, (60 + (410 - ph.width) // 2, 270))
arrow(530)

# 2. the four pictures, the picked one outlined
heading(600, "2  FLUX 3 draws 4, the AI checks them")
x0, y0, s, gap = 600, 110, 290, 18
for i, c in enumerate(cands):
    tile = rounded(Image.open(job_dir / c["file"]).convert("RGB").resize((s, s), Image.LANCZOS), 16)
    x, y = x0 + (i % 2) * (s + gap), y0 + (i // 2) * (s + gap)
    if c["file"] == chosen:
        d.rounded_rectangle((x - 7, y - 7, x + s + 6, y + s + 6), 20, outline=(62, 207, 142, 255), width=6)
    bg.alpha_composite(tile, (x, y))
    sc = c.get("score")
    if sc is not None:
        d.rounded_rectangle((x + 10, y + s - 44, x + 128, y + s - 10), 14, fill=(11, 13, 18, 210))
        d.text((x + 69, y + s - 27), f"score {sc:.0f}", font=font(22), fill=(232, 235, 242, 255), anchor="mm")
arrow(1250)

# 3. painted model, 4. print colours
for k, (kind, title, x) in enumerate((("painted", "3  Painted 3D model", 1320), ("print", "4  As it prints", 1860))):
    heading(x, title)
    model = fit(crop_alpha(Image.open(renders / f"{name}_{kind}.png").convert("RGBA")), 480, 560)
    mx, my = x + (480 - model.width) // 2, H - 50 - model.height
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse((mx + model.width * 0.12, H - 72, mx + model.width * 0.88, H - 30), fill=(0, 0, 0, 120))
    bg = Image.alpha_composite(bg, shadow.filter(ImageFilter.GaussianBlur(16)))
    bg.alpha_composite(model, (mx, my))
    d = ImageDraw.Draw(bg)
    if k == 0:
        arrow(1810)
bg.convert("RGB").save(out, quality=90)
print("wrote", out)
