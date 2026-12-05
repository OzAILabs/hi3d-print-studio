"""Run the whole print step (colours, Bambu project, slice check) again on a finished job, offline.

python tools/print_step_test.py <job id> <out dir> <palette: distinct|classic> [colours] [printer]
Uses the job's print mesh (print_*_painted.3mf, turned back into the painted model's frame), its
painted model and its cut-out picture (the "Cut-out" progress shot), like the studio's print step.
Writes the step's files to <out dir> and prints the summary.
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "comfyui_nodes" / "Hi3D-ColourPrint"))
import colour_print as cp  # noqa: E402
import recolour  # noqa: E402


def main(job, out, palette, colours=None, printer=None):
    src = ROOT / "ComfyUI_py312" / "ComfyUI" / "output" / "studio" / job
    params = json.loads((ROOT / "studio" / "jobs" / job / "job.json").read_text())["params"]
    mesh = recolour.load_painted_3mf(sorted(src.glob("print_*_painted.3mf"))[-1])
    v = np.asarray(mesh.vertices) @ cp.GLTF_TO_PRINT           # back to the painted model's frame
    s = cp.Settings(height_mm=float(params.get("height_mm", 100)), colours=int(colours or params.get("colours", 4)),
                    printer=printer or params.get("printer", "A1 mini 0.4"), palette=palette)
    from PIL import Image
    shots = sorted((ROOT / "studio" / "jobs" / job / "shots").glob("*_302.*"))
    picture = np.asarray(Image.open(shots[-1]).convert("RGB")) if shots else None
    res = cp.run(v, np.asarray(mesh.faces), sorted(src.glob("painted_*.glb"))[-1], Path(out), palette, s,
                 picture=picture)
    sm = res.report.get("summary") or {}
    print(job, palette, s.colours, s.printer, "|", res.report.get("palette_source"),
          "| sliced", sm.get("sliced"), sm.get("print_hours"), "h", sm.get("colour_changes"), "changes",
          sm.get("filament_g"), "g")
    for p in res.report.get("palette", []):
        print("   ", p["colour"], p["area_share"], p.get("name", ""))


if __name__ == "__main__":
    main(*sys.argv[1:])
