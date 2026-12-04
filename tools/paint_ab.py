"""Paint and print-file a finished detail mesh (e.g. a Direct3D-V3 result from tools/detail_ab.py).

python tools/paint_ab.py <out_dir> name=mesh.glb,picture,job_id [...]

Runs the studio's own last stages on the mesh, with the settings of the studio job it came from:
seal (WTiVo) -> paint mesh -> UltraTex painting -> print file (Bambu 3MF + slice check).
Copies everything the engine wrote to <out_dir>/<name>/ and logs the time of the run.
"""
import asyncio
import copy
import json
import shutil
import sys
import time
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "studio"))
import imagine  # noqa: E402

COMFY = imagine.COMFY_URL
COMFY_IN = ROOT / "ComfyUI_py312" / "ComfyUI" / "input" / "paint_ab"
COMFY_OUT = ROOT / "ComfyUI_py312" / "ComfyUI" / "output"
TEMPLATE = json.loads((ROOT / "studio" / "workflow_api.json").read_text())


def graph(name, mesh, picture_name, params):
    p = copy.deepcopy(TEMPLATE)
    for node in p.values():
        prefix = node["inputs"].get("filename_prefix")
        if isinstance(prefix, str) and "JOB" in prefix:
            node["inputs"]["filename_prefix"] = prefix.replace("studio/JOB", f"paint_ab/{name}")
    p["122"]["inputs"]["image"] = picture_name
    p["408"]["inputs"]["always_run"] = False
    steps = 25 if params.get("colour_quality") == "best" else 4
    p["358"]["inputs"]["steps"] = p["358"]["inputs"]["extra_steps"] = steps
    p["901"]["inputs"].update(height_mm=float(params.get("height_mm", 100)), colours=int(params.get("colours", 4)),
                              printer=params.get("printer", "A1 mini 0.4"))
    if params.get("ink_cleanup"):
        p["904"] = {"class_type": "Hi3DInkCleanup", "inputs": {"image": ["122", 0], "mask": ["248", 0], "line_width": 0.008}}
        p["905"] = {"class_type": "ImageCropToMask", "inputs": dict(p["312"]["inputs"], images=["904", 0])}
        p["375"]["inputs"]["reference"] = ["904", 0]
        p["901"]["inputs"]["picture"] = ["905", 0]
    # the finished mesh takes the place of Hi3D's output (403) for the seal and the paint mesh
    p["lm"] = {"class_type": "UTXLoadMeshV2", "inputs": {"mesh_file": "(enter a custom path)",
                                                         "file_path": str(mesh.resolve()), "copy_uvs": False}}
    for nid in ("900", "903"):
        p[nid]["inputs"]["mesh"] = ["lm", 0]
    keep, stack = set(), ["386", "901"]
    while stack:
        nid = stack.pop()
        if nid in keep:
            continue
        keep.add(nid)
        stack += [v[0] for v in p[nid]["inputs"].values() if isinstance(v, list) and len(v) == 2]
    return {k: v for k, v in p.items() if k in keep}


async def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    COMFY_IN.mkdir(parents=True, exist_ok=True)
    logf = open(out / "log.txt", "a", encoding="utf-8")

    def log(msg):
        line = time.strftime("%H:%M:%S ") + msg
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()

    async with aiohttp.ClientSession() as s:
        for arg in sys.argv[2:]:
            name, rest = arg.split("=", 1)
            mesh, picture, job_id = rest.split(",")
            params = json.loads((ROOT / "studio" / "jobs" / job_id / "job.json").read_text())["params"]
            from PIL import Image
            Image.open(picture).convert("RGB").save(COMFY_IN / f"{name}.png")
            g = graph(name, Path(mesh), f"paint_ab/{name}.png", params)
            log(f"== {name}: {mesh} ({len(g)} nodes, colours {params.get('colours')}, "
                f"quality {params.get('colour_quality')}, ink clean-up {bool(params.get('ink_cleanup'))})")
            t0 = time.time()
            try:
                await imagine.run_graph(s, g, "paint_ab", timeout=7200)
                log(f"   done in {time.time() - t0:.0f} s")
            except Exception as e:  # noqa: BLE001
                log(f"   FAILED after {time.time() - t0:.0f} s: {e}")
            src = COMFY_OUT / "paint_ab" / name
            if src.exists():
                shutil.copytree(src, out / name, dirs_exist_ok=True)
            await s.post(COMFY + "/free", json={"unload_models": True})
    log("ALL DONE")


if __name__ == "__main__":
    asyncio.run(main())
