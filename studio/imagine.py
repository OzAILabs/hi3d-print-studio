"""Prompt -> picture: the front end that makes the picture when you don't supply one.

1. A local LLM (Qwen3.5-9B, served by llama.cpp at ~90 tokens/s) reads your short idea and
   fills in only the *slots* of the printable-figurine template from docs/PROMPTS.md
   (subject, body shape, pose, colours...). It returns them as JSON.
2. The code puts the slots into the fixed template, so the rules that make a picture
   printable (whole figure, flat base, chunky parts, N flat colours, soft light) can't be
   dropped or reworded by the LLM.
3. FLUX 3 Image Klein (or FLUX.2 Klein 9B, already installed for painting, as a fallback)
   makes candidate pictures in the ComfyUI engine.
4. The same LLM looks at each candidate (it sees pictures) and checks it against the
   printability rules; pixel checks catch a cropped figure. The best one is picked, or you pick.
"""
import asyncio
import base64
import json
import os
import re
import subprocess
import time
from pathlib import Path

import aiohttp
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "ComfyUI_py312" / "ComfyUI" / "models"
COMFY_URL = "http://127.0.0.1:8189"

# The LLM: llama.cpp's server (official Windows CUDA build) with a Qwen model and its vision part.
# Qwen3.8-27B knows far more about real people (hair, outfits) than Qwen3.5-9B, and takes ~7 s per prompt
# instead of ~3; it needs ~18 GB of graphics memory, so cards under 20 GB get the 9B (setup picks).
# ComfyUI's own Generate Text node can run Qwen too, but at 1-15 tokens/s instead of 40-90.
LLM_DIR = ROOT / "llm"
LLAMA_EXE = LLM_DIR / "bin" / "llama-server.exe"
LLM_CHOICES = [("Qwen3.8-27B-UD-Q4_K_M.gguf", "Qwen3.8-27B-mmproj-F16.gguf"),
               ("Qwen3.5-9B-Q6_K.gguf", "Qwen3.5-9B-mmproj-F16.gguf")]
LLM_GGUF, LLM_MMPROJ = next(((LLM_DIR / "models" / g, LLM_DIR / "models" / m) for g, m in LLM_CHOICES
                             if (LLM_DIR / "models" / g).exists() and (LLM_DIR / "models" / m).exists()),
                            (LLM_DIR / "models" / LLM_CHOICES[-1][0], LLM_DIR / "models" / LLM_CHOICES[-1][1]))
LLM_PORT = int(os.environ.get("HI3D_LLM_PORT", "8190"))
LLM_URL = f"http://127.0.0.1:{LLM_PORT}"

FLUX3_UNET = "flux3-image-klein-int8-convrot.safetensors"     # black-forest-labs/flux-3-image-klein-comfy (gated)
FLUX3_TE = ["qwen3vl_4b_int8_convrot.safetensors", "qwen3vl_4b_bf16.safetensors"]   # Qwen3-VL-4B (Apache-2.0)
FLUX2_UNET = "flux-2-klein-base-9b-Q4_0.gguf"                # installed for UltraTex
FLUX2_TE = "Qwen3-8B-Q4_K_M.gguf"
VAE = "flux2-vae.safetensors"


def has(folder, name):
    return (MODELS / folder / name).exists()


def llm_installed():
    return LLAMA_EXE.exists() and LLM_GGUF.exists() and LLM_MMPROJ.exists()


def image_model():
    """'flux3' when FLUX 3 Image Klein is installed, else 'flux2' (FLUX.2 Klein 9B base), else None."""
    if has("diffusion_models", FLUX3_UNET) and any(has("text_encoders", t) for t in FLUX3_TE) and has("vae", VAE):
        return "flux3"
    if has("diffusion_models", FLUX2_UNET) and has("text_encoders", FLUX2_TE) and has("vae", VAE):
        return "flux2"
    return None


def available():
    return llm_installed() and image_model() is not None


WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}
MODEL_NAMES = {"flux3": "FLUX 3 Image Klein", "flux2": "FLUX.2 Klein 9B"}


# ------------------------------------------------------------------ 1. the LLM fills the slots
SLOT_SYSTEM = """You plan a figure that will be 3D printed in a few filament colours. You turn the user's idea into the slots of a fixed picture template. The request gives STYLE (figurine: a chunky, stubby collectible toy; realistic: a detailed scale model with true proportions) and BASE (yes: it stands on a round display base; no: it stands by itself on the floor).

Reply with ONE JSON object and nothing else (no Markdown, no explanation) with these keys:
- "name": a short name for the figure, 1 to 4 words; a real person's or a known character's own name.
- "subject": who or what it is, as a noun phrase that would follow "a figurine of", with one or two describing words that fit THIS idea. A real person's subject always contains their full name.
- "material": "vinyl" (the default: a smooth collectible toy); "resin" only for menacing or very detailed statues, "clay" for soft round creatures, "wooden" for carved folk toys.
- "base_detail": "" with BASE no, and usually "" (a plain round disc) with BASE yes. Only when it suits the idea, a few words that describe the top of the base, e.g. "covered in grass".
- "body_shape": STYLE figurine: always a short, stubby toy: an oversized head, a short round body, thick short arms and legs and big feet (for an object: short, stubby and oversized in the same toy way). STYLE realistic: the subject's true real-world proportions and shape, simplified only where needed to print; never stubby or cartoonish. Add only parts THIS subject really has (never invent wings, tails or extra limbs).
- "likeness": only for a real, named person (politician, celebrity, historic figure): the 2 or 3 signature features that make them recognisable, such as hair, eyebrows, glasses, beard (exaggerated for STYLE figurine). For anything else: "".
- "pose_and_props": one or two full sentences starting with "He", "She" or "It": what the figure wears, holds and how it stands. A real person wears their typical, well-known outfit.
- "appearance": first think about what THIS subject really looks like, in one or two sentences: for a person their real skin tone, hair colour and the colours of their typical outfit; for a creature or object its natural or classic colours.
- "colours": then, from that appearance, a list of exactly N objects {"colour": ..., "where": ...}. Skin is painted in a natural skin tone (such as light peach, tan or brown), never white or grey. "where" names the parts that colour covers.
- "highest_point": the top of the figure, e.g. its hat, ears, horns or head.
- "dark_figure": true if most of the figure is dark or black, else false.

Rules for a printable figure:
- Keep everything the user asked for. Decide everything they left open, once and concretely. Never ask questions, never refuse.
- One single character or object. No second figure, no pet beside it, no scenery.
- Solid and printable: no capes, no flowing cloth, no hair or clothes that flare out, no flags or banners, no loose chains, no thin spikes. STYLE figurine: compact and chunky, no thin or spindly parts. STYLE realistic: thin real parts (spokes, cables, rails, straps) are kept but made a little thicker and solid. Props are short and thick and rest on the base or ground, or are pressed against the body.
- Hair is one solid sculpted shape. Glasses have thick frames sculpted onto the face. Hats sit close to the head.
- Exactly N colours (when the request says "N = up to ...", one colour for each visibly different part or material the subject really has, from 4 up to that number; see the request), each a clearly different hue: never two shades of the same colour (not two greens, not two browns, not black and dark grey, not white and cream). Only when N is 6 or more, one hue may be used twice as one clearly light and one clearly dark shade (such as sky blue and navy, or light green and dark green); never three of one hue. Every visible part, including skin, hair, eyes, clothes, props and the base, is painted in one of the N colours. If a part needs a colour you have no room for, give it one of the N colours already used.
- No text, logos, numbers, patterns or stripes.
- Real people are shown respectfully: a friendly caricature (STYLE figurine) or a realistic likeness (STYLE realistic). Never mocking, never violent.
"""


# From this many filament colours (the H3C takes 9) a subject gets as many as it really has, at least 4:
# a grey-brown monster asked for 9 different hues only made up near-duplicates (black and dark grey).
MANY = 6


def slot_request(idea, n, has_refs=False, style="figurine", base=True):
    head = f"STYLE: {style}\nBASE: {'yes' if base else 'no'}\n"
    refs = ("\nThe attached photos show the real subject, and the picture model gets them too, so the face comes "
            "from them: leave \"likeness\" empty. Describe \"appearance\" from the photos, not from memory: the skin "
            "tone, the hair colour and style, any facial hair (or none) and the clothes exactly as they look in the "
            "photos, and choose the colours from that. Give no hat, glasses or accessory the photos don't show "
            "unless it is part of the subject's best-known look."
            if has_refs else "")
    if n >= MANY:
        # Asked only for "as many as it really has", the LLM went for the minimum (a Predator got 4:
        # no silver helmet, skin, gold rings or blue lights), so it now lists the parts first.
        return (f"{head}N = up to {n}\nIdea: {idea.strip()}{refs}\n\nThis print can use up to {n} filament colours. "
                "In \"appearance\", first name every visibly different part or material of the subject and its "
                "colour (for example helmet or hat, face or skin, hair, armour or clothes, belt, boots, gloves, "
                "jewellery or trim, glowing lights or eyes, weapon or prop, base). Then give \"colours\" one entry "
                "per different colour you named: merge parts only when they really are the same colour, and give "
                "small accents (lights, eyes, rings, trim) their own colour while there is room. A detailed "
                f"character or costume usually needs 6 to {n}; a plain creature or object fewer, never under 4.\n\n"
                f"Reply with the JSON object only, with 4 to {n} colours.")
    return f"{head}N = {n}\nIdea: {idea.strip()}{refs}\n\nReply with the JSON object only, with exactly {n} colours."


def parse_slots(text, n):
    """The LLM's reply as a dict of slots, or raise ValueError."""
    t = text.strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.M).strip()
    start, end = t.find("{"), t.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in the reply")
    s = json.loads(t[start:end + 1])
    need = ["subject", "body_shape", "pose_and_props", "colours", "highest_point"]
    missing = [k for k in need if not s.get(k)]
    if missing:
        raise ValueError(f"missing {missing}")
    cols = [c for c in s["colours"] if isinstance(c, dict) and c.get("colour") and c.get("where")]
    least = min(n, 4) if n >= MANY else n
    if len(cols) < least:
        raise ValueError(f"{len(cols)} colours instead of {n if n < MANY else f'4 to {n}'}")
    s["colours"] = cols[:n]
    s["material"] = s.get("material") if s.get("material") in ("vinyl", "resin", "clay", "wooden") else "vinyl"
    for k in ("name", "base_detail", "likeness"):
        s[k] = str(s.get(k) or "").strip()
    s["dark_figure"] = bool(s.get("dark_figure"))
    return s


def _clean(phrase):
    return str(phrase).strip().rstrip(".").strip()


def _sentence(phrase):
    p = _clean(phrase)
    return p[:1].upper() + p[1:] + "." if p else ""


def _and(parts):
    """"skin, hair, helmet" -> "skin, hair and helmet"."""
    bits = [b.strip() for b in re.split(r",\s*(?:and\s+)?|\s+and\s+", parts) if b.strip()]
    bits = [re.sub(r"^the\s+", "", b, flags=re.I) for b in bits]
    return bits[0] if len(bits) == 1 else ", ".join(bits[:-1]) + " and " + bits[-1]


def _pose(text):
    """A full sentence: "wearing a hat ..." -> "The figure is wearing a hat ..."."""
    t = _clean(text)
    first = t.split(" ", 1)[0].lower()
    if first.endswith("ing") or first in ("with", "in"):
        t = "The figure is " + t[:1].lower() + t[1:]
    return _sentence(t)


LIGHT = ("white", "cream", "ivory", "light grey", "light gray", "silver", "pale")


def _mostly_light(s):
    """True when most of the colours are near-white: then a dark backdrop separates the figure better."""
    light = sum(1 for c in s["colours"] if any(w in c["colour"].lower() for w in LIGHT))
    return light * 2 > len(s["colours"])


def assemble(s, n, style="figurine", base=True):
    """The printable-figure template from docs/PROMPTS.md with the slots filled in.

    style "figurine": a chunky, stubby collectible toy (the default; prints best).
    style "realistic": a detailed scale model with true proportions; thin parts are thickened.
    base: on a round display base (a flat, stable bottom to print on) or standing by itself."""
    n = len(s["colours"])                  # (from 6 asked for, the subject's own count, 4 or more)
    word = WORDS.get(n, str(n))
    real = style == "realistic"
    subject = re.sub(r"^(a|an)\s+single\s+", "a ", _clean(s["subject"]), flags=re.I)
    subject = re.sub(r"^(an?\s+)?(collectible\s+)?(\w+\s+)?(figurine|model|statue)\s+of\s+", "", subject, flags=re.I)
    if subject[:1].islower() and not re.match(r"^(a|an|the|his|her|its|my|your)\s", subject):
        subject = ("an " if subject[0] in "aeiou" else "a ") + subject      # "stubby mountain bike" -> "a stubby ..."
    top = re.sub(r"^(the\s+)?(very\s+)?top\s+of\s+", "", _clean(s["highest_point"]), flags=re.I)   # "the top of the top of"
    top = top if re.match(r"^(the|his|her|its)\s", top, flags=re.I) else "the " + top
    detail = re.sub(r"^(an?\s+)?(round,?\s+)?(flat\s+)?(display\s+)?base\s*", "", _clean(s.get("base_detail", "")), flags=re.I)
    stand = (("standing on a round, flat display base" + (f" {detail}" if detail else "")) if base else
             "standing by itself directly on the plain studio floor, with no base, stand or plinth")
    bottom = "the bottom of the base" if base else "the lowest point where it touches the floor"
    cols = [f"{_clean(c['colour'])} on the {_and(_clean(c['where']))}" for c in s["colours"]]
    col_text = "; ".join(cols)
    likeness = ""
    if s.get("likeness"):
        likeness = (f"The face is a respectful, realistic likeness, recognisable at a glance: {_clean(s['likeness'])}. "
                    if real else
                    "The face is a friendly, instantly recognisable caricature with the signature features "
                    f"sculpted big and bold: {_clean(s['likeness'])}. ")
        if "glass" in s["likeness"].lower():          # (mentioning glasses otherwise puts glasses on everyone)
            likeness += "The glasses are thick frames sculpted onto the face. "
    backdrop = "dark charcoal" if _mostly_light(s) and not s.get("dark_figure") else "light grey"
    rim = ", a subtle rim light to separate the dark figure from the backdrop" if s.get("dark_figure") else ""
    if real:
        first = (f"A studio product photograph of a single highly detailed, realistic painted resin scale model of {subject}, "
                 f"{stand}. True-to-life proportions and shapes: {_clean(s['body_shape'])}. Thin real parts such as "
                 "spokes, cables, rails or straps are modelled a little thicker and solid so they survive 3D printing; "
                 "nothing floating or sticking far out.")
        second = likeness + _pose(s["pose_and_props"]) + " No loose chains, no capes, no flowing cloth, no banners."
    else:
        first = (f"A studio product photograph of a single collectible {s['material']} figurine of {subject}, {stand}. "
                 f"The figure is compact, solid and clearly taller than it is wide, with chunky proportions: "
                 f"{_clean(s['body_shape'])}, no thin or spindly parts, nothing floating or sticking far out from the body.")
        second = (likeness + _pose(s["pose_and_props"]) +
                  " Everything is sculpted thick and chunky: no thin spikes, no loose chains, no capes, no flowing cloth, no banners.")
    paras = [
        first,
        second,
        f"The {'model' if real else 'figure'} is painted in exactly {word} solid matte colours with large clean colour "
        f"areas: {col_text}. No gradients, no weathering, no dry-brushing, no tiny painted patterns, no outlines, no text.",
        f"The whole {'model' if real else 'figure'} is centered and completely visible from {bottom} to the top of "
        f"{top}, with a small margin on all sides and nothing cropped. Straight-on front view, "
        "turned very slightly (about 15 degrees), camera at chest height, 85 mm lens, sharp focus throughout. Soft, even, "
        f"diffuse studio lighting from the front with almost no shadows on the figure and no strong highlights{rim}. "
        f"Plain {backdrop} seamless studio backdrop, clearly different from the figure's colours. Square 1:1 image, "
        "high resolution.",
    ]
    return "\n\n".join(paras)


# ------------------------------------------------------------------ graphs
def picture_graph(prompt, seed, count, prefix, model=None, width=1024, height=1024):
    """``count`` candidate pictures of one prompt (one batch: each gets its own noise)."""
    model = model or image_model()
    g = {}
    if model == "flux3":
        te = next(t for t in FLUX3_TE if has("text_encoders", t))
        g["1"] = {"class_type": "UNETLoader", "inputs": {"unet_name": FLUX3_UNET, "weight_dtype": "default"}}
        g["2"] = {"class_type": "CLIPLoader", "inputs": {"clip_name": te, "type": "flux3", "device": "default"}}
        steps, cfg, sampler = 16, 1.0, "er_sde"
    elif model == "flux2":
        g["1"] = {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": FLUX2_UNET}}
        g["2"] = {"class_type": "CLIPLoaderGGUF", "inputs": {"clip_name": FLUX2_TE, "type": "flux2"}}
        steps, cfg, sampler = 28, 4.0, "euler"
    else:
        raise RuntimeError("No picture model is installed")
    g["3"] = {"class_type": "VAELoader", "inputs": {"vae_name": VAE}}
    g["4"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": prompt}}
    g["5"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": ""}}
    g["6"] = {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": width, "height": height, "batch_size": count}}
    g["7"] = {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0],
                                                   "latent_image": ["6", 0], "seed": int(seed), "steps": steps,
                                                   "cfg": cfg, "sampler_name": sampler, "scheduler": "simple",
                                                   "denoise": 1.0}}
    g["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}}
    g["9"] = {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": prefix}}
    return g


# Direct3D-V3 refines a shape guided by a picture; an untextured clay version of the picture shows it
# the relief without painted-on detail (PixelArtistry's workflow; tools/detail_ab.py).
CLAY_PROMPT = ("Turn this exact figure into a plain, untextured matte light-grey clay sculpture render: identical "
               "silhouette, pose, proportions, camera angle and framing, every sculpted detail and fold kept as relief, "
               "no colours and no painted details, soft even studio light, plain white background.")

# A second view for TRELLIS.2 when a front picture gives a flat slab (tools/multiview_test.py:
# a slab of depth 0.10 came back 0.46 with it; shapes that were already fine stay about the same).
SIDE_VIEW_PROMPT = ("Show this exact same figure turned 90 degrees so we see its right side in profile. Identical "
                    "proportions, colours, materials, lighting and plain backdrop; the whole figure and its base fully "
                    "visible and centered.")


def edit_graph(prompt, ref_image_names, seed, prefix, model=None, count=1, width=1024, height=1024,
               size_from_ref=True, cutout=False, ref_megapixels=1.0):
    """Multi-reference edit: a new picture guided by reference pictures (<ref_image_0>, ...).

    size_from_ref: the new picture takes the first reference's size (a side view of a picture);
    otherwise ``count`` square pictures (figurines guided by reference photos).
    cutout: first cut each reference out of its background (BiRefNet) onto a plain light grey,
    so the photo's scenery and lighting don't leak into the figurine.
    ref_megapixels: each reference costs about as much as drawing a picture of that size; a face
    is recognisable at a third of a megapixel."""
    model = model or image_model()
    g = picture_graph(prompt, seed, count, prefix, model, width, height)
    refs = {}
    if cutout:
        g["rb"] = {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}}
    for i, name in enumerate(ref_image_names):
        g[f"r{i}"] = {"class_type": "LoadImage", "inputs": {"image": name}}
        refs[f"images.image{i}"] = [f"r{i}", 0]
        if cutout:
            g[f"rm{i}"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["rb", 0], "image": [f"r{i}", 0]}}
            g[f"rc{i}"] = {"class_type": "ImageCropToMask", "inputs": {
                "width": 1024, "height": 1024, "pad_factor": 1.15, "grow_mask": 0, "background": "#D0D0D0",
                "images": [f"r{i}", 0], "masks": [f"rm{i}", 0]}}
            g[f"rp{i}"] = {"class_type": "PreviewImage", "inputs": {"images": [f"rc{i}", 0]}}
            refs[f"images.image{i}"] = [f"rc{i}", 0]
    g["5"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}}
    g["10"] = {"class_type": "ReferenceMultiLatent", "inputs": {"positive": ["4", 0], "negative": ["5", 0],
                                                                "vae": ["3", 0], "resolution": "resize",
                                                                "resolution.megapixels": ref_megapixels, **refs}}
    g["7"]["inputs"].update(positive=["10", 0], negative=["10", 1])
    if size_from_ref:
        g["7"]["inputs"]["latent_image"] = ["10", 2]
    return g


def ref_sentence(n, model=None):
    """Tells the picture model who the reference photos show (FLUX 3 addresses them as <ref_image_N>)."""
    if (model or image_model()) == "flux3":
        tags = ", ".join(f"<ref_image_{i}>" for i in range(n))
        where = f"the reference picture{'s' if n > 1 else ''} {tags}"
    else:
        where = f"the reference picture{'s' if n > 1 else ''}"
    return (f"The figurine portrays exactly the subject shown in {where}: keep their recognisable face shape, "
            "hairline, hair and features, turned into a friendly caricature. Where the reference face is "
            "clean-shaven, the figurine's chin, jaw and cheeks are smooth and painted in exactly the same skin "
            "colour as the rest of the face. Use the reference only for who it is, not for its colours, "
            "background, lighting, camera or pose. ")


CHECK_SYSTEM = """You are a strict inspector. A picture will be turned into a multi-colour 3D print of a small, chunky figurine, so anything thin breaks off and anything cut off is lost. Look carefully at the whole picture, then answer with ONE JSON object and nothing else:
{
 "figurine_photo": true only if it looks like a photo or render of a physical figurine or statue, not a flat drawing,
 "single_subject": true only if there is exactly one character or object (no second figure, no scenery),
 "whole_figure": true only if the entire figure AND its base are inside the picture with space around them,
 "on_base": true only if it stands on a flat display base,
 "thin_parts": true if ANY part is thinner than a finger: a cane, staff, walking stick, sword, spear, pole, antenna, thin tail, thin horn, string or similar,
 "loose_cloth": true if it has a cape, scarf, flowing robe, flag or hair that flares away from the body,
 "plain_backdrop": true only if the background is plain and clearly different from the figure,
 "flat_colours": true only if it is painted in a few flat colours, without gradients, weathering, patterns or text,
 "stubby": true only if it has toy proportions: a big head and short, thick arms and legs,
 "matches_idea": 0 to 10: how well it shows the idea. It is a cartoon caricature toy, so judge the recognisable features, not realism: for a real person their hair, facial hair, glasses or not, hat and typical outfit; 10 = anyone would recognise it, 5 = partly right, 0 = something else.
 "problem": a few words naming the biggest problem, or ""
}"""

CHECK_KEYS = ["figurine_photo", "single_subject", "whole_figure", "on_base", "plain_backdrop", "flat_colours", "stubby"]
BAD_KEYS = ["thin_parts", "loose_cloth"]


def parse_check(text):
    t = text.strip()
    start, end = t.find("{"), t.rfind("}")
    try:
        d = json.loads(t[start:end + 1])
    except Exception:
        return None
    out = {k: bool(d.get(k)) for k in CHECK_KEYS + BAD_KEYS}
    try:
        out["matches_idea"] = max(0.0, min(10.0, float(d.get("matches_idea", 5))))
    except Exception:
        out["matches_idea"] = 5.0
    out["problem"] = str(d.get("problem") or "")[:120]
    return out


# ------------------------------------------------------------------ the LLM server
class Llm:
    """llama.cpp's server, started when a picture is needed and stopped before the 3D work
    so it never holds graphics memory (about 9 GB) while the engine needs it."""

    def __init__(self):
        self.proc = None
        self.lock = asyncio.Lock()

    async def up(self, session):
        try:
            async with session.get(LLM_URL + "/health", timeout=aiohttp.ClientTimeout(total=2)) as r:
                return r.status == 200
        except Exception:
            return False

    async def ensure(self, session):
        async with self.lock:
            if await self.up(session):
                return
            if not llm_installed():
                raise RuntimeError("The picture LLM is not installed: run setup/install_imagine.sh")
            log = open(LLM_DIR / "llm_server.log", "ab")
            self.proc = subprocess.Popen(
                [str(LLAMA_EXE), "-m", str(LLM_GGUF), "--mmproj", str(LLM_MMPROJ), "-ngl", "99", "-c", "16384",
                 "-np", "2", "--host", "127.0.0.1", "--port", str(LLM_PORT), "--jinja", "-fa", "on", "--no-webui"],
                cwd=LLM_DIR, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for _ in range(180):
                await asyncio.sleep(1)
                if await self.up(session):
                    return
                if self.proc.poll() is not None:
                    break
            raise RuntimeError("The picture LLM did not start; see llm/llm_server.log")

    def stop(self):
        """Stop the server (whoever started it), so its graphics memory is free again."""
        import psutil
        pids = {c.pid for c in psutil.net_connections("tcp")
                if c.laddr and c.laddr.port == LLM_PORT and c.status == psutil.CONN_LISTEN and c.pid}
        if self.proc and self.proc.poll() is None:
            pids.add(self.proc.pid)
        procs = []
        for pid in pids:
            try:
                procs.append(psutil.Process(pid))
            except psutil.NoSuchProcess:
                pass
        for pr in procs:
            try:
                pr.kill()
            except psutil.NoSuchProcess:
                pass
        psutil.wait_procs(procs, timeout=10)
        self.proc = None
        return bool(procs)

    async def chat(self, session, system, content, seed, temperature=0.7, max_tokens=1200):
        body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
                "temperature": temperature, "max_tokens": max_tokens, "seed": int(seed) % (2 ** 31),
                "chat_template_kwargs": {"enable_thinking": False}}
        async with session.post(LLM_URL + "/v1/chat/completions", json=body,
                                timeout=aiohttp.ClientTimeout(total=300)) as r:
            if r.status != 200:
                raise RuntimeError(f"The picture LLM failed: {(await r.text())[:300]}")
            res = await r.json()
        return res["choices"][0]["message"]["content"] or ""


llm = Llm()

# Colour families: two filament colours from one family get merged by the print step's
# colour reduction (and print as one), so the LLM's choice must use different families.
FAMILIES = [
    ("skin", r"skin|peach|flesh"),
    ("black", r"black|charcoal|dark gr[ae]y|jet|ebony"),
    ("white", r"white|cream|ivory|off-white|snow|pearl"),
    ("grey", r"gr[ae]y|silver|steel|slate|ash"),
    ("brown", r"brown|tan|beige|chocolate|khaki|bronze|wood|coffee|caramel|chestnut|sand"),
    ("red", r"red|crimson|scarlet|maroon|burgundy|cherry|ruby"),
    ("orange", r"orange|saffron|rust|copper|amber|tangerine|coral|terracotta"),
    ("yellow", r"yellow|gold|mustard|brass|lemon|ochre"),
    ("green", r"green|olive|emerald|lime|mint|jade|moss|sage|forest"),
    ("blue", r"blue|navy|teal|turquoise|cyan|azure|cobalt|sky|denim|indigo"),
    ("purple", r"purple|violet|lavender|magenta|plum|lilac|mauve"),
    ("pink", r"pink|rose|fuchsia|salmon|blush"),
]


def colour_family(colour, where=""):
    c = colour.lower()
    if re.search(r"\b(skin|face|hands)\b", where.lower()) and not re.search(r"black|white|gr[ae]y|blue|green|purple", c):
        return "skin"
    for fam, pat in FAMILIES:
        if re.search(pat, c):
            return fam
    return None


LIGHT_SHADE = r"light|pale|pastel|baby|sky|bright|lemon|mint|lime|cream"
DARK_SHADE = r"dark|deep|navy|forest|maroon|burgundy|chocolate|charcoal|olive|midnight|plum|indigo"


def merge_close_shades(slots):
    """With many colours: fold a colour into an earlier one of its family instead of rejecting the answer.

    Rejecting made the LLM shrink a Predator from 7 colours (silver, black, dark grey, red...) to 4 over
    retries; merging dark grey into black keeps the other six. A light and a dark shade of one family
    stay apart (once per family), as colour_problem allows."""
    kept, fams = [], {}
    for c in slots["colours"]:
        f = colour_family(c["colour"], c["where"])
        j = fams.get(f) if f else None
        if j is not None:
            first = kept[j[0]]["colour"].lower()
            b = c["colour"].lower()
            light_dark = ((re.search(LIGHT_SHADE, first) and re.search(DARK_SHADE, b))
                          or (re.search(DARK_SHADE, first) and re.search(LIGHT_SHADE, b)))
            if light_dark and len(j) == 1:
                fams[f] = j + [len(kept)]
                kept.append(dict(c))
                continue
            target = kept[j[0]]
            target["where"] = f"{target['where']} and {c['where']}"
            continue
        if f:
            fams[f] = [len(kept)]
        kept.append(dict(c))
    merged = len(slots["colours"]) - len(kept)
    slots["colours"] = kept
    return merged


def colour_problem(slots, asked=None):
    """Why the colours won't print as separate filaments, or ''.

    Up to 5 colours each must be its own colour family. With 6 or more (the H3C takes 9) one family
    may appear twice, as one clearly light and one clearly dark shade, which the print step keeps apart."""
    many = (asked or len(slots["colours"])) >= MANY
    seen = {}
    for c in slots["colours"]:
        f = colour_family(c["colour"], c["where"])
        if not f:
            continue
        if f in seen:
            first = seen[f]
            pair = isinstance(first, tuple)
            a, b = (first[0] if pair else first).lower(), c["colour"].lower()
            light_dark = ((re.search(LIGHT_SHADE, a) and re.search(DARK_SHADE, b))
                          or (re.search(DARK_SHADE, a) and re.search(LIGHT_SHADE, b)))
            if not many or pair or not light_dark:
                name = first[0] if isinstance(first, tuple) else first
                return (f"{name} and {c['colour']} are the same colour family and would print as one filament; "
                        + ("use clearly different hues, or one clearly light and one clearly dark shade"
                           if many else "use clearly different hues"))
            seen[f] = (first, c["colour"])         # a light/dark pair: no third of this family
        else:
            seen[f] = c["colour"]
    return ""


async def write_slots(session, idea, n, seed, tries=4, has_refs=False, style="figurine", base=True, ref_paths=()):
    """The LLM's slots for an idea, checked; a few attempts with new seeds if one is unusable.
    With reference photos the LLM sees them, so colours (hair!) come from the photos, not its memory."""
    await llm.ensure(session)
    has_refs = has_refs or bool(ref_paths)
    photos = [{"type": "image_url", "image_url": {"url": _data_url(p, 640)}} for p in ref_paths]
    why = ""
    close_shades = None                          # the last answer whose only fault was two close shades
    for i in range(tries + 1):
        if i == tries:
            # With many colours (6+), two close shades only print as similar filaments, and the print
            # step merges them if the picture paints them as one: use that answer rather than stop.
            if close_shades is None or n < MANY:
                break
            slots, note = close_shades
            slots["colour_note"] = note
        else:
            request = slot_request(idea, n, has_refs, style, base)
            if why:                              # tell it what was wrong with the last answer
                request += f"\n\nYour previous answer could not be used: {why}. Fix that."
            content = photos + [{"type": "text", "text": request}] if photos else request
            text = await llm.chat(session, SLOT_SYSTEM, content, seed + i)
            try:
                slots = parse_slots(text, n)
            except (ValueError, json.JSONDecodeError) as e:
                why = str(e)
                continue
            if n >= MANY:
                before = [c["colour"] for c in slots["colours"]]
                if merge_close_shades(slots):
                    slots["colour_note"] = f"merged close shades: {', '.join(before)}"
                if len(slots["colours"]) < 4:
                    why = (f"only {len(slots['colours'])} clearly different colours ({', '.join(before)}); "
                           "name more parts of the subject that have their own colour")
                    continue
            why = colour_problem(slots, n)
            if why:
                close_shades = (slots, why)
                continue
        slots["attempts"] = min(i + 1, tries)
        name = idea.strip().rstrip(".")
        if has_refs:
            slots["likeness"] = ""                     # the photos carry the face
        if has_refs and not photos:
            # The LLM's memory of facial hair is unreliable (it gave Churchill a beard), so
            # without seeing the photos it doesn't get to paint any.
            for c in slots["colours"]:
                where = re.sub(r"\b(beards?|moustaches?|mustaches?|stubble|goatees?|whiskers|sideburns)\b", "",
                               c["where"], flags=re.I)
                where = re.sub(r"\s*(,\s*|\band\b\s*)+(?=$)|^\s*(,\s*|\band\b\s*)+", "", where.strip(), flags=re.I)
                c["where"] = re.sub(r"\s*,\s*(,\s*)+|\band\s+and\b", ", ", where).strip(" ,") or "small details"
        if (slots.get("likeness") or has_refs) and len(name) <= 60 and name.lower() not in slots["subject"].lower():
            # a real person: FLUX knows the face by name, so the name must be in the prompt
            slots["subject"] = f"{name}, {slots['subject']}"
        return slots
    raise RuntimeError(f"The LLM did not give usable figure details ({why})")


def _data_url(path, size=None):
    if size:
        import io
        from PIL import Image
        im = Image.open(path).convert("RGB")
        im.thumbnail((size, size))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    return "data:image/png;base64," + base64.b64encode(Path(path).read_bytes()).decode()


async def check_picture(session, path, idea, seed, refs=(), style="figurine", base=True):
    """The LLM's printability check of one candidate picture. With reference photos it sees them
    first and judges the likeness against them instead of from memory."""
    await llm.ensure(session)
    content = []
    if refs:
        content += [{"type": "image_url", "image_url": {"url": _data_url(r, 640)}} for r in refs]
        text = (f"The idea was: {idea.strip()}\n\nThe first {len(refs)} picture{'s are reference photos' if len(refs) > 1 else ' is a reference photo'} "
                "of the real subject. The LAST picture is the figurine to check. For matches_idea, judge how much the "
                "figurine looks like the subject in the reference photo (face, hair, facial hair, glasses, typical "
                "clothes), as a caricature toy. Check the last picture. JSON only.")
    else:
        text = f"The idea was: {idea.strip()}\n\nCheck this picture. JSON only."
    if style == "realistic":
        text = text.replace("JSON only.", "It is meant as a realistic scale model, so true proportions are right. JSON only.")
    content += [{"type": "image_url", "image_url": {"url": _data_url(path)}}, {"type": "text", "text": text}]
    return parse_check(await llm.chat(session, CHECK_SYSTEM, content, seed, temperature=0.2, max_tokens=400))


# ------------------------------------------------------------------ pixel checks
def pixel_check(path):
    """Deterministic checks on a candidate: is the figure cut off at an edge, how much of the
    height does it fill, and is the backdrop plain?

    Studio backdrops have soft gradients and vignettes, so the backdrop is modelled as a smooth
    (quadratic) surface fitted to the picture's border; the figure is what differs sharply from it."""
    from PIL import Image
    n = 128
    im = np.asarray(Image.open(path).convert("RGB").resize((n, n)), dtype=float)
    y, x = np.mgrid[0:n, 0:n] / (n - 1.0)
    border = np.zeros((n, n), bool)
    border[:3], border[-3:], border[:, :3], border[:, -3:] = True, True, True, True
    basis = lambda xx, yy: np.stack([np.ones_like(xx), xx, yy, xx * xx, xx * yy, yy * yy], -1)  # noqa: E731
    A = basis(x[border], y[border])
    coef, *_ = np.linalg.lstsq(A, im[border], rcond=None)
    bg = basis(x, y) @ coef
    diff = np.abs(im - bg).sum(2)
    fg = diff > 75
    low = int(n * 0.78)                 # floor shadows reach the sides near the bottom: not the figure
    edge = {"top": fg[:2], "bottom": fg[-2:], "left": fg[:low, :2], "right": fg[:low, -2:]}
    touches = [side for side, e in edge.items() if e.mean() > 0.03]
    rows = np.nonzero(fg.mean(1) > 0.02)[0]
    fill = float((rows.max() - rows.min() + 1) / n) if len(rows) else 0.0
    return {"cropped": bool(touches), "touches": ",".join(touches), "fill": round(fill, 3),
            "plain_backdrop": float(np.percentile(diff[border], 90)) < 40}


def score(check, pix, style="figurine", base=True):
    """Higher is better. Hard failures (cut off, several figures, not a figurine) sink a candidate."""
    s = 0.0
    if check:
        keys = [k for k in CHECK_KEYS if not (k == "stubby" and style == "realistic") and not (k == "on_base" and not base)]
        s += sum(2.0 for k in keys if check.get(k)) * len(CHECK_KEYS) / len(keys)
        s -= sum(6.0 for k in BAD_KEYS if check.get(k))
        s += check.get("matches_idea", 5) * 1.2
        for hard in ("single_subject", "whole_figure", "figurine_photo"):
            if not check.get(hard):
                s -= 6
    if pix:
        if pix["cropped"]:
            s -= 8
        if not pix["plain_backdrop"]:
            s -= 2
        s -= abs(pix["fill"] - 0.8) * 6          # the figure should fill most of the height
    return round(s, 2)


# ------------------------------------------------------------------ running graphs
class GraphError(RuntimeError):
    pass


async def run_graph(session, graph, client_id, timeout=1800, on_prompt_id=None):
    """Submit an API prompt to the engine and wait for it; returns the history outputs."""
    async with session.post(COMFY_URL + "/prompt", json={"prompt": graph, "client_id": client_id}) as r:
        res = await r.json()
    if "prompt_id" not in res:
        raise GraphError("The engine refused the job: " + json.dumps(res.get("error") or res.get("node_errors"))[:600])
    pid = res["prompt_id"]
    if on_prompt_id:
        on_prompt_id(pid)
    t0 = time.time()
    while time.time() - t0 < timeout:
        await asyncio.sleep(1.0)
        async with session.get(f"{COMFY_URL}/history/{pid}") as r:
            hist = (await r.json()).get(pid)
        if not hist:
            continue
        st = hist.get("status") or {}
        if st.get("status_str") not in ("success", "error") and not st.get("completed"):
            continue
        if st.get("status_str") != "success":
            msgs = [m for m in st.get("messages", []) if m[0] in ("execution_error", "execution_interrupted")]
            if msgs and msgs[0][0] == "execution_interrupted":
                raise GraphError("Cancelled.")
            err = msgs[0][1] if msgs else {}
            raise GraphError(f"{err.get('node_type', 'engine')}: "
                             f"{str(err.get('exception_message', 'failed')).strip()[:500]}")
        return hist.get("outputs") or {}
    raise GraphError("The engine took too long")


def texts(outputs, prefix):
    """PreviewAny results by node id, for nodes whose id starts with ``prefix``."""
    return {nid: o["text"][0] for nid, o in outputs.items() if nid.startswith(prefix) and o.get("text")}


def images(outputs, nid):
    return [i for i in (outputs.get(nid) or {}).get("images", []) if isinstance(i, dict) and "filename" in i]
