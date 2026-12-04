"""Which workflow node belongs to which user-facing stage, and what each stage costs.

Node ids refer to studio/workflow_api.json (built by build_template.py).
"""

STAGES = [
    # key, title, description, node ids, typical seconds -- in the order the engine runs them
    # typical seconds measured on the dragon (RTX PRO 5000 laptop, 2026-11-23)
    ("cutout", "Cut-out", "Removing the background", {122, 192, 193, 248, 302, 303, 312}, 15),
    ("shape", "Shape", "TRELLIS.2 builds the 3D shape", {3, 4, 15, 18, 23, 40, 55, 56, 87, 91, 92, 94, 108, 117, 119, 125, 126,
                                                         199, 242, 246, 247, 279, 298, 299, 314, 315, 316, 318, 319, 408, 902,
                                                         910, 911, 912, 913, 914, 915, 916}, 100),
    ("prep", "Clean-up", "Remeshing for Hi3D", {389, 390, 391, 392, 393, 394, 395, 396, 397}, 150),
    ("hi3d512", "Hi3D 512", "First detail pass", {398, 399, 400}, 35),
    ("hi3d1024", "Hi3D 1024", "Fine detail pass", {401, 402, 403, 407}, 155),
    ("seal", "Seal", "WTiVo makes one closed solid", {900}, 95),
    ("paintmesh", "Paint mesh", "Simplifying the detail mesh for painting", {903}, 30),
    ("paint", "Painting", "UltraTex paints colour from your picture",
     {353, 354, 355, 356, 357, 358, 359, 361, 362, 364, 365, 366, 367, 368, 369, 370, 371, 372, 373, 374, 375, 376, 377,
      378, 383, 384, 385, 386, 387, 388, 904, 905, 906}, 735),
    ("print", "Print file", "Filling hollows, filament colours, Bambu slice check", {901}, 150),
]

WORK = {
    # The nodes that do a stage's actual work. ComfyUI runs loaders and constants early,
    # so a stage only counts as started when one of these starts, and as finished when
    # all of them have finished.
    "cutout": {192, 312},
    "shape": {3, 18, 23, 92, 902},       # (MoGe only runs for Pixal3D, VoxelToMesh only for a preview)
    "prep": {390, 391, 395, 396, 397},
    "hi3d512": {398, 399, 400},
    "hi3d1024": {401, 402, 403, 407},
    "paintmesh": {903},
    "paint": {375, 358, 364, 377, 384, 385},      # (386 only saves a preview copy: nothing waits for it)
    "seal": {900},
    "print": {901},
}
WORK = {k: {str(n) for n in v} for k, v in WORK.items()}

NODE_STAGE = {str(n): key for key, _, _, nodes, _ in STAGES for n in nodes}
STAGE_NODES = {key: {str(n) for n in nodes} for key, _, _, nodes, _ in STAGES}
STAGE_SECONDS = {key: secs for key, _, _, _, secs in STAGES}

# The "VecShape + Direct3D-V3" shape model (PixelArtistry's chain, tools/detail_ab.py path D):
# VecShape builds the shape, FLUX 3 redraws the picture as grey clay, Direct3D-V3 adds the detail
# at 1536 guided by the clay picture. It replaces the shape, clean-up and both Hi3D stages; the
# seal, paint and print stages are the same. Node ids: see server.vecshape_nodes.
# typical seconds measured on Lincoln and the orc at the GPU's 55 W power cap (2026-12-04)
VECSHAPE = {
    # key: (title, description, nodes, work nodes, typical seconds)
    "shape": ("Shape", "VecShape builds the 3D shape", {920, 921, 922, 902}, {921, 922, 902}, 150),
    "prep": ("Clay picture", "FLUX 3 redraws the picture as grey clay to guide the detail",
             {931, 932, 933, 934, 935, 937, 938, 939, 9310}, {937, 938}, 45),
    "hi3d1024": ("Direct3D-V3", "Sharp detail at 1536", {941, 942, 407}, {942, 407}, 450),
}
VECSHAPE_SKIP = {"hi3d512"}

_VEC_NODE_STAGE = {**{n: k for n, k in NODE_STAGE.items() if k not in VECSHAPE and k not in VECSHAPE_SKIP},
                   **{str(n): key for key, (_, _, nodes, _, _) in VECSHAPE.items() for n in nodes}}
_VEC_WORK = {**{k: v for k, v in WORK.items() if k not in VECSHAPE_SKIP},
             **{key: {str(n) for n in work} for key, (_, _, _, work, _) in VECSHAPE.items()}}


def stage_keys(model):
    return [key for key, *_ in STAGES if not (model == "vecshape" and key in VECSHAPE_SKIP)]


def work_for(model):
    """Each stage's work nodes for a job using this shape model."""
    return _VEC_WORK if model == "vecshape" else WORK


def node_stage_for(model):
    return _VEC_NODE_STAGE if model == "vecshape" else NODE_STAGE


def stage_info(model):
    """(key, title, description, typical seconds) of each stage a job with this shape model runs."""
    out = []
    for key, title, desc, _, secs in STAGES:
        if model == "vecshape" and key in VECSHAPE_SKIP:
            continue
        if model == "vecshape" and key in VECSHAPE:
            title, desc, _, _, secs = VECSHAPE[key]
        elif model == "pixal3d":
            desc = desc.replace("TRELLIS.2", "Pixal3D")
        out.append((key, title, desc, secs))
    return out

SHOT_LABELS = {
    "302": "Cut-out",
    "303": "Mask",
    "359": "UltraTex colour views",
    "365": "UltraTex material views",
    "370": "Painting setup: normals",
    "371": "Painting setup: depth",
    "373": "Painting setup: mask",
    "906": "Outlines cleaned (experimental)",
    "916": "Side view (drawn by FLUX to rescue a flat shape)",
    "939": "Clay picture (FLUX 3, guides Direct3D-V3)",
}
