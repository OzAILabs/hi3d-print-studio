"""Experiment: does giving TRELLIS.2 more views of the figure make a better shape?

python tools/multiview_test.py <front picture> <out dir> [views: generate|<back>,<left>,<right>] [seed]

1. Makes back / left / right views of the figure with the picture model's reference editing
   (or takes them from files).
2. Builds the shape (TRELLIS.2 stage 1-3, exactly the studio's settings and seeds) from:
     front           the front picture only (what the studio does today)
     front+side      front and one side view
     all4            front, back, left, right
   Several views are combined the way TRELLIS does "multidiffusion": each view is its own
   conditioning, and every sampling step averages the model's predictions over them.
3. Measures each shape's depth (thinnest / middle side, as the studio's slab check) and
   renders it from the front, side and top into <out dir>/compare.png.
Needs the studio's engine running on port 8189.
"""
import asyncio
import copy
import json
import shutil
import sys
from pathlib import Path

import aiohttp
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "studio"))
import imagine  # noqa: E402

COMFY_IN = ROOT / "ComfyUI_py312" / "ComfyUI" / "input" / "mvtest"
COMFY_OUT = ROOT / "ComfyUI_py312" / "ComfyUI" / "output"
TEMPLATE = json.loads((ROOT / "studio" / "workflow_api.json").read_text())

VIEW_PROMPTS = {
    "back": "Show this exact same figurine from directly behind, rotated 180 degrees: we see its back, the back of its "
            "head and the back of its base. Identical proportions, colours, materials, lighting and plain backdrop; "
            "the whole figure and base fully visible and centered.",
    "left": "Show this exact same figurine turned 90 degrees so we see its left side in profile. Identical proportions, "
            "colours, materials, lighting and plain backdrop; the whole figure and base fully visible and centered.",
    "right": "Show this exact same figurine turned 90 degrees so we see its right side in profile. Identical proportions, "
             "colours, materials, lighting and plain backdrop; the whole figure and base fully visible and centered.",
}


def shape_graph(views, prefix, seeds=(56, 42, 42)):
    """The studio's TRELLIS.2 shape graph (up to the coarse GLB) with one conditioning per view."""
    p = copy.deepcopy(TEMPLATE)
    keep, stack = set(), ["902"]
    while stack:
        nid = stack.pop()
        if nid in keep:
            continue
        keep.add(nid)
        stack += [v[0] for v in p[nid]["inputs"].values() if isinstance(v, list) and len(v) == 2]
    g = {k: v for k, v in p.items() if k in keep}
    g["316"]["inputs"]["value"] = True                     # TRELLIS.2, not Pixal3D
    g["3"]["inputs"]["seed"], g["18"]["inputs"]["seed"], g["23"]["inputs"]["seed"] = seeds
    g["902"]["inputs"]["filename_prefix"] = prefix
    pos = neg = None
    for i, name in enumerate(views):
        g[f"L{i}"] = {"class_type": "LoadImage", "inputs": {"image": name}}
        g[f"R{i}"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["193", 0], "image": [f"L{i}", 0]}}
        g[f"C{i}"] = {"class_type": "ImageCropToMask", "inputs": dict(g["312"]["inputs"], images=[f"L{i}", 0],
                                                                       masks=[f"R{i}", 0])}
        g[f"T{i}"] = {"class_type": "Trellis2Conditioning", "inputs": {"clip_vision_model": ["15", 0], "image": [f"C{i}", 0]}}
        if pos is None:
            pos, neg = [f"T{i}", 0], [f"T{i}", 1]
        else:
            g[f"P{i}"] = {"class_type": "ConditioningCombine", "inputs": {"conditioning_1": pos, "conditioning_2": [f"T{i}", 0]}}
            g[f"N{i}"] = {"class_type": "ConditioningCombine", "inputs": {"conditioning_1": neg, "conditioning_2": [f"T{i}", 1]}}
            pos, neg = [f"P{i}", 0], [f"N{i}", 0]
    g["314"]["inputs"]["on_true"] = pos
    g["315"]["inputs"]["on_true"] = neg
    for nid in ("312", "302", "303", "122", "192", "248", "298", "299", "56", "55", "242", "319"):
        g.pop(nid, None)
    g["314"]["inputs"]["on_false"] = pos                  # Pixal3D branch unused
    g["315"]["inputs"]["on_false"] = neg
    g["318"]["inputs"]["on_false"] = ["40", 0]
    return g


def depth(glb):
    import trimesh
    m = trimesh.load(glb, force="mesh", process=False)
    v = np.asarray(m.vertices, np.float64)
    v = v[:: max(1, len(v) // 200_000)] - v.mean(0)
    _, _, axes = np.linalg.svd(v, full_matrices=False)
    e = np.sort(np.percentile(v @ axes.T, 99, axis=0) - np.percentile(v @ axes.T, 1, axis=0))
    return round(float(e[0] / e[1]), 3)


def render(glb, size=320):
    """Front, side and top views of a mesh as shaded depth images (no GPU renderer needed)."""
    import trimesh
    from PIL import Image
    m = trimesh.load(glb, force="mesh", process=False)
    v = np.asarray(m.vertices, np.float64)
    v = v - (v.max(0) + v.min(0)) / 2
    v /= np.abs(v).max() * 1.05
    tiles = []
    # glTF frame: y up, the figure faces +z
    for proj in ((0, 1, 2), (2, 1, 0), (0, 2, 1)):          # front (x,y; depth z), side (z,y; depth x), top (x,z; depth y)
        a, b, c = proj
        img = np.zeros((size, size))
        pts = v[m.faces].mean(1)
        u = ((pts[:, a] + 1) / 2 * (size - 1)).astype(int)
        w = ((1 - (pts[:, b] + 1) / 2) * (size - 1)).astype(int)
        d = (pts[:, c] + 1) / 2
        order = np.argsort(d)
        img[w[order], u[order]] = 0.25 + 0.75 * d[order]
        tiles.append(img)
    out = np.concatenate(tiles, 1)
    return Image.fromarray((out * 255).astype(np.uint8), "L")


async def main(front, out, views_arg="generate", seed=7):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    COMFY_IN.mkdir(parents=True, exist_ok=True)
    tag = out.name
    shutil.copyfile(front, COMFY_IN / f"{tag}_front.png")
    names = {"front": f"mvtest/{tag}_front.png"}
    async with aiohttp.ClientSession() as s:
        if views_arg in ("generate", "side"):
            todo = VIEW_PROMPTS if views_arg == "generate" else {"right": VIEW_PROMPTS["right"]}
            for k, (view, prompt) in enumerate(todo.items(), start=0 if views_arg == "generate" else 2):
                g = imagine.edit_graph(prompt, [names["front"]], seed + k, f"mvtest/{tag}_{view}")
                o = await imagine.run_graph(s, g, "mvtest")
                img = imagine.images(o, "9")[0]
                src = COMFY_OUT / img["subfolder"] / img["filename"]
                shutil.copyfile(src, COMFY_IN / f"{tag}_{view}.png")
                shutil.copyfile(src, out / f"view_{view}.png")
                names[view] = f"mvtest/{tag}_{view}.png"
                print("made", view, flush=True)
        else:
            for view, f in zip(("back", "left", "right"), views_arg.split(",")):
                shutil.copyfile(f, COMFY_IN / f"{tag}_{view}.png")
                names[view] = f"mvtest/{tag}_{view}.png"
        await s.post(imagine.COMFY_URL + "/free", json={"unload_models": True, "free_memory": True})
        variants = {"front": ["front"], "front+side": ["front", "right"], "all4": ["front", "back", "left", "right"]}
        variants = {k: v for k, v in variants.items() if all(x in names for x in v)}
        report, tiles = {}, []
        for vname, vs in variants.items():
            g = shape_graph([names[v] for v in vs], f"mvtest/{tag}_{vname}")
            o = await imagine.run_graph(s, g, "mvtest")
            res = (o.get("902") or {})
            files = sorted((COMFY_OUT / "mvtest").glob(f"{tag}_{vname}_*.glb"), key=lambda p: p.stat().st_mtime)
            glb = files[-1]
            shutil.copyfile(glb, out / f"shape_{vname}.glb")
            report[vname] = {"depth": depth(glb), "views": vs}
            tiles.append(render(glb))
            print(vname, report[vname], flush=True)
    from PIL import Image, ImageDraw
    w, h = tiles[0].size
    sheet = Image.new("L", (w, h * len(tiles) + 20 * len(tiles)), 0)
    for i, (t, vname) in enumerate(zip(tiles, report)):
        sheet.paste(t, (0, i * (h + 20) + 20))
        ImageDraw.Draw(sheet).text((6, i * (h + 20) + 4), f"{vname}  depth {report[vname]['depth']}  (front | side | top)", fill=255)
    sheet.save(out / "compare.png")
    (out / "report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report))


if __name__ == "__main__":
    a = sys.argv[1:]
    asyncio.run(main(a[0], a[1], a[2] if len(a) > 2 else "generate", int(a[3]) if len(a) > 3 else 7))
