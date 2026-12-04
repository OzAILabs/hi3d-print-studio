"""Side-by-side sheet of finished results: painted model and print colours, front and back.

python tools/paint_sheet.py <out.jpg> <title> "label|painted.glb|print.glb" [...]
Renders with Blender (tools/hero_render.py) next to each GLB (<glb>_front.png / _back.png).
"""
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_ab import BLENDER, ROOT, font, tile  # noqa: E402


def render(glb, azim, tag):
    png = glb.with_name(f"{glb.stem}_{tag}.png")
    if not png.exists():
        r = subprocess.run([BLENDER, "-b", "--factory-startup", "-P", str(ROOT / "tools" / "hero_render.py"), "--",
                            str(glb.resolve()), str(png.resolve()), "900", str(azim), "8", os.environ.get("EXPOSURE", "0")], capture_output=True, text=True)
        if not png.exists():
            print("render failed", glb, (r.stdout + r.stderr)[-400:], flush=True)
    return png


def main():
    out, title, rows = Path(sys.argv[1]), sys.argv[2], [a.split("|") for a in sys.argv[3:]]
    S, pad, head, left = 420, 16, 100, 300
    cols = ["painted, front", "painted, back", "print colours, front", "print colours, back"]
    W = left + (S + pad) * len(cols)
    H = head + (S + pad) * len(rows)
    img = Image.new("RGB", (W, H), (16, 19, 28))
    dr = ImageDraw.Draw(img)
    dr.text((pad, 14), title, font=font(34, True), fill=(232, 235, 242))
    for i, c in enumerate(cols):
        dr.text((left + i * (S + pad), head - 30), c, font=font(22, True), fill=(160, 170, 255))
    for r, (label, painted, printed) in enumerate(rows):
        y = head + r * (S + pad)
        dr.multiline_text((pad, y + S // 2 - 30), label.replace("\\n", "\n"), font=font(24, True), fill=(232, 235, 242))
        shots = [render(Path(painted), -25, "front"), render(Path(painted), 155, "back"),
                 render(Path(printed), -25, "front"), render(Path(printed), 155, "back")]
        for i, png in enumerate(shots):
            img.paste(tile(png, S), (left + i * (S + pad), y))
    img.save(out, quality=88)
    print("wrote", out)


if __name__ == "__main__":
    main()
