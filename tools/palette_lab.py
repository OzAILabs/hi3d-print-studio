"""Test bench for the print step's filament palette, on a finished job (no GPU, about a minute).

python tools/palette_lab.py <job output dir> <out dir> <method> [colours]
  method: "current" (the print step as it is) or "distinct" (tools/../colour_print.distinct_palette)
Loads the print mesh from print_*_painted.3mf and the colours from painted_*.glb (cached as
face_rgb.npz), picks the palette, cleans it up like the print step, and writes
<out>/<method>_preview.glb plus <method>.json (palette, shares, islands merged).
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "comfyui_nodes" / "Hi3D-ColourPrint"))
import colour_print as cp  # noqa: E402
import recolour  # noqa: E402


def main(job_out, out, method, colours=None):
    import trimesh

    job_out, out = Path(job_out), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    report = json.loads(sorted(job_out.glob("print_*_report.json"))[-1].read_text())
    k = int(colours or len(report["palette"]))
    s = cp.Settings(colours=k)
    mesh = recolour.load_painted_3mf(sorted(job_out.glob("print_*_painted.3mf"))[-1])
    cache = out / "face_rgb.npz"
    if cache.exists():
        face_rgb = np.load(cache)["rgb"]
    else:
        painted = trimesh.load(sorted(job_out.glob("painted_*.glb"))[-1], force="mesh")
        face_rgb = cp.transfer_colours(mesh, painted, s, {})
        np.savez_compressed(cache, rgb=face_rgb)
    t0 = time.time()
    rep = {}
    if method == "current":
        labels, palette = cp.reduce_colours(mesh, face_rgb, s, rep)
    else:
        labels, palette = cp.reduce_colours(mesh, face_rgb, s, rep, method=method)
    rep["seconds"] = round(time.time() - t0, 1)
    cp.write_preview(mesh, labels, palette, out / f"{method}_preview.glb")
    (out / f"{method}.json").write_text(json.dumps(rep, indent=1, default=str))
    print(method, rep.get("palette_source"), rep["seconds"], "s, islands", rep.get("islands_absorbed"))
    for p in rep["palette"]:
        print("   ", p["filament"], p["colour"], p["area_share"], p.get("name", ""))


if __name__ == "__main__":
    main(*sys.argv[1:])
