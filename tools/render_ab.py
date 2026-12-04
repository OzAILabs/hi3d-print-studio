"""Comparison sheets for tools/detail_ab.py: every result rendered front and back, side by side.

python tools/render_ab.py <out_dir>
Renders <out_dir>/<name>/{A,B,C,D}.glb with Blender (tools/hero_render.py) and writes
<out_dir>/<name>_sheet.jpg (picture, clay picture, then A-D front and back with time and faces).
"""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
LABELS = {"A": "A  Hi3D (today)", "B": "B  Direct3D-V3", "C": "C  Direct3D-V3 + clay", "D": "D  VecShape + D3D + clay"}


def font(size, bold=False):
    for name in (("segoeuib.ttf" if bold else "segoeui.ttf"), "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def light_copy(glb):
    """The detail meshes have 7-17M faces, too many for Blender to render: a 800k-face copy."""
    small = glb.with_name(glb.stem + "_800k.glb")
    if not small.exists():
        import fast_simplification
        import numpy as np
        import trimesh
        m = trimesh.load(glb, force="mesh", process=False)
        v, f = np.asarray(m.vertices, np.float32), np.asarray(m.faces, np.int32)
        if len(f) > 800_000:
            v, f = fast_simplification.simplify(v, f, target_count=800_000)
        clay = trimesh.Trimesh(v, f, process=False)
        clay.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(
            baseColorFactor=[140, 140, 146, 255], metallicFactor=0.0, roughnessFactor=0.55, doubleSided=True))
        clay.export(small)
    return small


def render(glb, png, azim):
    if png.exists():
        return
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "-P", str(ROOT / "tools" / "hero_render.py"), "--",
                        str(light_copy(glb).resolve()), str(png.resolve()), "900", str(azim), "8", "-1.8"], capture_output=True, text=True)
    if not png.exists():
        print("render failed", glb.name, (r.stdout + r.stderr)[-400:], flush=True)


def tile(path, size):
    canvas = Image.new("RGB", (size, size), (34, 38, 50))
    if path and Path(path).exists():
        im = Image.open(path)
        if im.mode == "RGBA":
            box = im.getchannel("A").getbbox()
            im = im.crop(box) if box else im
        im.thumbnail((size - 20, size - 20))
        bg = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        bg.paste(im, ((size - im.width) // 2, (size - im.height) // 2))
        canvas.paste(bg, (0, 0), bg)
    return canvas


def sheet(d):
    res = json.loads((d / "results.json").read_text())
    S, pad, head = 420, 16, 70
    keys = ["A", "B", "C", "D"]
    W = pad + (S + pad) * (1 + len(keys))
    H = head + (S + pad) * 2 + 60
    img = Image.new("RGB", (W, H), (16, 19, 28))
    dr = ImageDraw.Draw(img)
    dr.text((pad, 18), res["name"], font=font(34, True), fill=(232, 235, 242))
    img.paste(tile(d / "picture.png", S), (pad, head))
    img.paste(tile(d / "clay.png", S), (pad, head + S + pad))
    dr.text((pad + 6, head + S - 30), "picture", font=font(20), fill=(200, 205, 220))
    dr.text((pad + 6, head + 2 * S + pad - 30), f"clay (outline {res.get('clay_outline_match', 0):.2f})",
            font=font(20), fill=(200, 205, 220))
    for i, k in enumerate(keys):
        x = pad + (S + pad) * (i + 1)
        glb = d / f"{k}.glb"
        for j, azim in enumerate((-25, 155)):
            png = d / f"{k}_{'front' if j == 0 else 'back'}.png"
            if glb.exists():
                render(glb, png, azim)
            img.paste(tile(png if glb.exists() else None, S), (x, head + j * (S + pad)))
        dr.text((x, head - 34), LABELS[k], font=font(24, True), fill=(160, 170, 255))
        m = res.get(f"{k}_mesh") or {}
        t = res.get(f"{k}_s")
        note = (f"{t:.0f} s · {m.get('faces', 0) / 1e6:.1f}M faces" if t and m else res.get(f"{k}_error", "failed")[:40])
        dr.text((x, head + 2 * (S + pad) + 6), note, font=font(22), fill=(200, 205, 220))
    out = d.parent / f"{res['name']}_sheet.jpg"
    img.save(out, quality=88)
    return out


if __name__ == "__main__":
    out = Path(sys.argv[1])
    for d in sorted(p for p in out.iterdir() if p.is_dir() and (p / "results.json").exists()):
        print("wrote", sheet(d), flush=True)
