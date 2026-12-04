"""A/B test of the detail stage: Hi3D (today) against Direct3D-V3, three ways.

python tools/detail_ab.py <out_dir> name=picture [name=picture ...]

Per figure, all from the same picture and the same TRELLIS.2 seeds:
  coarse  TRELLIS.2 shape only (timed, so the detail stages can be timed on their own)
  A       TRELLIS.2 -> clean-up (2 remeshes at 1024) -> Hi3D 512 -> Hi3D 1024          (the studio today)
  B       TRELLIS.2 -> clean-up (2 remeshes at 512)  -> Direct3D-V3 1536 from the picture
  C       TRELLIS.2 -> clean-up (2 remeshes at 512)  -> Direct3D-V3 1536 from a clay picture
  D       VecShape                                   -> Direct3D-V3 1536 from a clay picture (PixelArtistry's default)
The clay picture: FLUX 3 Image Klein turns the picture into an untextured grey clay render; its
outline is compared with the picture's (BiRefNet masks) and redrawn if it drifted.
Writes <out_dir>/<name>/{A,B,C,D}.glb, clay.png, results.json, and <out_dir>/results.json.
Needs the studio's engine on port 8189 with the Direct3D-V3 and VecShape node packs installed.
"""
import asyncio
import copy
import json
import shutil
import sys
import time
from pathlib import Path

import aiohttp
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "studio"))
import imagine  # noqa: E402

COMFY = imagine.COMFY_URL
COMFY_IN = ROOT / "ComfyUI_py312" / "ComfyUI" / "input" / "detail_ab"
COMFY_OUT = ROOT / "ComfyUI_py312" / "ComfyUI" / "output"
TEMPLATE = json.loads((ROOT / "studio" / "workflow_api.json").read_text())
SEEDS = {"3": 56, "18": 42, "23": 42, "399": 4242, "402": 4243}

CLAY_PROMPT = ("Turn this exact figure into a plain, untextured matte light-grey clay sculpture render: identical "
               "silhouette, pose, proportions, camera angle and framing, every sculpted detail and fold kept as relief, "
               "no colours and no painted details, soft even studio light, plain white background.")


def pruned(outputs, picture):
    """The studio graph cut down to what ``outputs`` need (TRELLIS.2, fixed seeds, this picture)."""
    p = copy.deepcopy(TEMPLATE)
    keep, stack = set(), list(outputs)
    while stack:
        nid = stack.pop()
        if nid in keep:
            continue
        keep.add(nid)
        stack += [v[0] for v in p[nid]["inputs"].values() if isinstance(v, list) and len(v) == 2]
    g = {k: v for k, v in p.items() if k in keep}
    for nid, val in SEEDS.items():
        if nid in g:
            g[nid]["inputs"]["seed"] = val
    g["122"]["inputs"]["image"] = picture
    if "316" in g:
        g["316"]["inputs"]["value"] = True
    if "408" in g:
        g["408"]["inputs"]["always_run"] = False
    return g


def save_glb(g, mesh_ref, prefix):
    g["out"] = {"class_type": "SaveGLB", "inputs": {"mesh": mesh_ref, "filename_prefix": prefix}}


def cleanup_512(g, mesh_ref):
    """PixelArtistry's clean-up before Direct3D-V3: two solid remeshes at 512."""
    for nid, src in (("r1", mesh_ref), ("r2", ["r1", 0])):
        g[nid] = {"class_type": "RemeshMesh", "inputs": {
            "resolution": 512, "sign_mode": "solid", "sign_mode.fill": 20.0, "sign_mode.qef": False, "band": 1.0,
            "project_back": 0.0, "fix_poles": False, "smooth_iters": 0, "drop_small_components": 0.01,
            "precluster_max_verts": 20000000, "mesh": src}}
    return ["r2", 0]


def direct3d(g, mesh_ref, image_name):
    """Direct3D-V3 at 1536 (PixelArtistry: 16 steps, guidance 4), image + BiRefNet mask."""
    g["dimg"] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
    g["dbm"] = {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}}
    g["dmask"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["dbm", 0], "image": ["dimg", 0]}}
    g["d3d"] = {"class_type": "Direct3DV3Refine", "inputs": {
        "mesh": mesh_ref, "image": ["dimg", 0], "mask": ["dmask", 0], "resolution": 1536,
        "start_from": "same as resolution", "steps": 16, "guidance": 4.0, "seed": 42, "speed": "lossless",
        "max_tokens": 150000, "fit_large_meshes": True, "sharp_edges": False, "save_file": False,
        "file_format": "glb", "filename_prefix": "Direct3D-V3", "guidance_method": "cfg",
        "skip_guidance_last_steps": 0}}
    return ["d3d", 0]


def vecshape(g, image_name):
    g["vimg"] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
    g["vbm"] = {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}}
    g["vmask"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["vbm", 0], "image": ["vimg", 0]}}
    g["vload"] = {"class_type": "VecShapeModelLoader", "inputs": {
        "model": "VecShape_int8", "dit_attention": "auto", "decoder_attention": "auto",
        "dit_matmul": "fp16_accum", "decoder_matmul": "fp16_accum", "dinov2": "facebook/dinov2-large"}}
    g["vsamp"] = {"class_type": "VecShapeSampler", "inputs": {
        "vecshape_model": ["vload", 0], "image": ["vimg", 0], "mask": ["vmask", 0], "seed": 42, "steps": 50,
        "guidance_scale": 5.0, "num_latents": 4096, "mask_mode": "foreground is white (RemoveBackground)",
        "keep_on_gpu": False}}
    g["vdec"] = {"class_type": "VecShapeDecode", "inputs": {
        "vecshape_model": ["vload", 0], "latents": ["vsamp", 0], "resolution": 512, "chunk_size": 32768,
        "band_width": 0.95, "marching_cubes": "auto", "keep_on_gpu": False}}
    return ["vdec", 0]


def mask_graph(names, prefix):
    g = {"bm": {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}}}
    for i, n in enumerate(names):
        g[f"l{i}"] = {"class_type": "LoadImage", "inputs": {"image": n}}
        g[f"m{i}"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["bm", 0], "image": [f"l{i}", 0]}}
        g[f"i{i}"] = {"class_type": "MaskToImage", "inputs": {"mask": [f"m{i}", 0]}}
        g[f"s{i}"] = {"class_type": "SaveImage", "inputs": {"images": [f"i{i}", 0], "filename_prefix": f"{prefix}_{i}"}}
    return g


async def run(s, g, label, log):
    t0 = time.time()
    out = await imagine.run_graph(s, g, "detail_ab", timeout=5400)
    dt = round(time.time() - t0, 1)
    log(f"   {label}: {dt} s")
    return out, dt


def newest(prefix, ext=".glb"):
    files = sorted(COMFY_OUT.glob(prefix + "*" + ext), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def iou(a, b):
    from PIL import Image
    A = np.asarray(Image.open(a).convert("L").resize((256, 256))) > 127
    B = np.asarray(Image.open(b).convert("L").resize((256, 256))) > 127
    return float((A & B).sum() / max(1, (A | B).sum()))


def mesh_info(path):
    import trimesh
    m = trimesh.load(path, force="mesh", process=False)
    v = np.asarray(m.vertices, float)
    v = v[:: max(1, len(v) // 200000)] - v.mean(0)
    _, _, ax = np.linalg.svd(v, full_matrices=False)
    e = np.sort(np.percentile(v @ ax.T, 99, axis=0) - np.percentile(v @ ax.T, 1, axis=0))
    return {"faces": int(len(m.faces)), "depth": round(float(e[0] / e[1]), 3), "watertight": bool(m.is_watertight)}


async def figure(s, out, name, picture, log):
    d = out / name
    d.mkdir(parents=True, exist_ok=True)
    COMFY_IN.mkdir(parents=True, exist_ok=True)
    pic_name = f"detail_ab/{name}.png"
    from PIL import Image
    Image.open(picture).convert("RGB").save(COMFY_IN / f"{name}.png")
    shutil.copyfile(COMFY_IN / f"{name}.png", d / "picture.png")
    res = {"name": name, "picture": str(picture)}
    log(f"== {name}")

    # coarse shape alone (so the detail stages can be timed without it)
    g = pruned(["92"], pic_name)
    save_glb(g, ["92", 0], f"detail_ab/{name}_coarse")
    _, res["coarse_s"] = await run(s, g, "TRELLIS.2 coarse", log)
    shutil.copyfile(newest(f"detail_ab/{name}_coarse"), d / "coarse.glb")

    # A: the studio's Hi3D path (the coarse shape is reused from the engine's cache)
    g = pruned(["403"], pic_name)
    save_glb(g, ["403", 0], f"detail_ab/{name}_A")
    _, res["A_s"] = await run(s, g, "A  Hi3D", log)
    shutil.copyfile(newest(f"detail_ab/{name}_A"), d / "A.glb")
    await s.post(COMFY + "/free", json={"unload_models": True})

    # the clay picture (FLUX 3), checked against the picture's outline
    best = None
    for k in range(3):
        cg = imagine.edit_graph(CLAY_PROMPT, [pic_name], 900 + k, f"detail_ab/{name}_clay", size_from_ref=True)
        o, dt = await run(s, cg, f"clay picture {k + 1}", log)
        img = imagine.images(o, "9")[0]
        clay = COMFY_OUT / img["subfolder"] / img["filename"]
        Image.open(clay).convert("RGB").resize(Image.open(picture).size).save(COMFY_IN / f"{name}_clay.png")
        mo, _ = await run(s, mask_graph([pic_name, f"detail_ab/{name}_clay.png"], f"detail_ab/{name}_mask"), "masks", log)
        m = [COMFY_OUT / x["subfolder"] / x["filename"] for x in (imagine.images(mo, "s0")[0], imagine.images(mo, "s1")[0])]
        score = iou(m[0], m[1])
        log(f"   clay outline match {score:.3f}")
        if best is None or score > best[0]:
            best = (score, k)
            shutil.copyfile(COMFY_IN / f"{name}_clay.png", d / "clay.png")
            shutil.copyfile(COMFY_IN / f"{name}_clay.png", COMFY_IN / f"{name}_clay_best.png")
        if score >= 0.9:
            break
    res["clay_outline_match"] = round(best[0], 3)
    clay_name = f"detail_ab/{name}_clay_best.png"
    await s.post(COMFY + "/free", json={"unload_models": True})

    # B and C: TRELLIS.2 -> clean-up -> Direct3D-V3, from the picture and from the clay picture
    for key, img_name in (("B", pic_name), ("C", clay_name)):
        g = pruned(["92"], pic_name)
        mesh = direct3d(g, cleanup_512(g, ["92", 0]), img_name)
        save_glb(g, mesh, f"detail_ab/{name}_{key}")
        try:
            _, res[f"{key}_s"] = await run(s, g, f"{key}  Direct3D-V3", log)
            shutil.copyfile(newest(f"detail_ab/{name}_{key}"), d / f"{key}.glb")
        except Exception as e:
            res[f"{key}_error"] = str(e)[:300]
            log(f"   {key} failed: {e}")
        await s.post(COMFY + "/free", json={"unload_models": True})

    # D: VecShape -> Direct3D-V3 from the clay picture
    g = {}
    mesh = direct3d(g, vecshape(g, pic_name), clay_name)
    save_glb(g, mesh, f"detail_ab/{name}_D")
    g["vsave"] = {"class_type": "SaveGLB", "inputs": {"mesh": ["vdec", 0], "filename_prefix": f"detail_ab/{name}_vecshape"}}
    try:
        _, res["D_s"] = await run(s, g, "D  VecShape + Direct3D-V3", log)
        shutil.copyfile(newest(f"detail_ab/{name}_D"), d / "D.glb")
        shutil.copyfile(newest(f"detail_ab/{name}_vecshape"), d / "vecshape.glb")
    except Exception as e:
        res["D_error"] = str(e)[:300]
        log(f"   D failed: {e}")
    await s.post(COMFY + "/free", json={"unload_models": True})

    for key in ("coarse", "A", "B", "C", "D"):
        if (d / f"{key}.glb").exists():
            res[f"{key}_mesh"] = mesh_info(d / f"{key}.glb")
    (d / "results.json").write_text(json.dumps(res, indent=1))
    log(f"   {json.dumps({k: v for k, v in res.items() if k.endswith('_s') or k.endswith('_mesh')})}")
    return res


async def main(out, items):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    logf = open(out / "log.txt", "a", encoding="utf-8")

    def log(msg):
        line = time.strftime("%H:%M:%S ") + msg
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()

    results = []
    async with aiohttp.ClientSession() as s:
        for name, picture in items:
            try:
                results.append(await figure(s, out, name, picture, log))
            except Exception as e:
                log(f"   {name} failed: {e!r}")
                results.append({"name": name, "error": str(e)[:300]})
            (out / "results.json").write_text(json.dumps(results, indent=1))
    log("ALL DONE")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], [a.split("=", 1) for a in sys.argv[2:]]))
