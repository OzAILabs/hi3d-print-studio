<div align="center">

<img src="docs/logo/banner.png" alt="Hi3D Print Studio" width="800">

**A picture, or just a few words, in. A detailed, multi-colour 3D print out.**

A local web app for Windows that turns a single image (or a typed idea like "Abraham Lincoln")
into a watertight, filament-coloured Bambu Studio project — shape, fine detail, painting, sealing,
colour reduction and a slice check, with live previews and checkpoints so you never wait 30
minutes for a bad result.

![Hi3D Print Studio: picture, painted 3D model and the colours it prints with](docs/images/hero.jpg)

</div>

## What it does

| Picture | Painted 3D model | As it prints (4 filaments) |
|:---:|:---:|:---:|
| ![](docs/images/frog_input.jpg) | ![](docs/images/frog_painted.png) | ![](docs/images/frog_print.png) |
| ![](docs/images/orc_input.jpg) | ![](docs/images/orc_painted.png) | ![](docs/images/orc_print.png) |
| ![](docs/images/dragon_input.jpg) | ![](docs/images/dragon_painted.png) | ![](docs/images/dragon_print.png) |
| ![](docs/images/lincoln_input.jpg) | ![](docs/images/lincoln_painted.png) | ![](docs/images/lincoln_print.png) |

All four were made with the default settings: 100 mm tall, 4 colours, Bambu Lab A1 mini. Lincoln's picture
wasn't drawn by anyone: it came from typing "Abraham Lincoln" with one reference photo (see below).

| | Frog Knight | Orc Warlord | Dragon | Abraham Lincoln |
|---|---|---|---|---|
| Picture → print file | 14.8 min | 18 min | ~25 min (both checkpoints) | ~5 min for 4 pictures, then 55 min (sharing the PC with another AI model) |
| Print time (Bambu slice check) | 21.0 h | 24.3 h | 38.8 h | 15.8 h |
| Colour changes | 640 | 763 | 1,299 | 484 |
| Filament (in the model) | 289 g (55 g) | 242 g (75 g) | 344 g (56 g) | 200 g (39 g) |

The frog and the orc were generated with the prompts in [docs/PROMPTS.md](docs/PROMPTS.md);
the dragon is a hand-painted picture. Flat colours print much faster than painted shading.

![The Hi3D Print Studio web app](docs/images/studio.jpg)

## Features

- **Picture → print in one click**, about 15–20 minutes on an RTX-class 24 GB laptop GPU. Drop a
  picture, choose one, or paste it with **Ctrl+V**.
- **Or just describe it** (optional install, [see below](#describe-it-no-picture-needed)): type
  "Abraham Lincoln" or "a grumpy wizard cat" and a local AI writes a printable prompt, FLUX 3 draws 4
  pictures one by one, the AI checks them and the best one goes on to the print. One idea per line makes
  an overnight batch.
  - **Figurine or realistic** style, with or without a **display base**.
  - **Reference photos** (up to 3, dropped or pasted) make it look like a particular person, pet or toy;
    their background is cut away first, and the checker judges the likeness against them.
- **Live progress**: every stage with its own step count (12/50), timing and a pulsing marker, an
  overall ETA, progress shots (the candidate pictures, cut-out, UltraTex's painted views) and a 3D
  viewer that adds each model as it is made.
- **Checkpoints**: optional stops at the *picture* (pick 1 of 4), after the *shape* (~3 min) and after the
  *detail* (~7 min). Continue, *try another* (re-run just that step with a new seed), or stop — before the
  long painting step. Continuing reuses everything already made. The shape checkpoint warns when the shape
  came out as a flat slab (a cardboard cut-out).
- **Flat-slab rescue**: when a flat cartoon gives a cardboard cut-out, FLUX draws a side view of it and
  TRELLIS.2 builds the shape again from both views — by itself in unattended runs, or with *Try with a side
  view* at the shape checkpoint (in a test, a slab of depth 0.10 came back at 0.46; shapes that were already
  fine don't change much, so it is only used for slabs). Needs a FLUX model (see *Describe it*).
- **Optional sharp-detail path, *VecShape + D3D*** (optional install, [see below](#optional-vecshape--direct3d-v3)):
  VecShape builds the shape, FLUX 3 redraws the picture as grey clay, and Direct3D-V3 adds the detail at
  1536 instead of Hi3D. The sharpest, cleanest surfaces, and it turns flat cartoons into real 3D figures, but it
  makes up the parts the picture doesn't show.
- **Unattended runs recover**: a job whose work is lost with an engine restart runs that step again, a print
  step that runs out of RAM is retried with the models unloaded, and pictures being made carry on after a
  studio restart.
- **Batch**: pick several pictures at once and each becomes its own print, queued back to back —
  untick the checkpoints and leave it running overnight.
- **Real filament colours**: each filament is matched to a real Bambu PLA colour and named (Sunflower
  Yellow, Bambu Green, Dark Chocolate...), and every clearly different colour gets one, even a small red
  light. *Classic* keeps the earlier method ([details](#use)).
- **Choose the filament colours** of a finished print: change, drop or add colours and the print
  file is remade in about a minute, without re-painting (for example, drop a near-black that only
  paints smudges).
- **Experimental: clean up cartoon outlines** before painting, so a line-art picture's black ink
  doesn't come back as dark smudges on the sides and back.
- **Stop everything**: one button cancels every job, stops the engine and frees the graphics memory.
- **Experimental: split into pieces** (optional install, see below): cuts a finished print into 2–8
  closed pieces along its parts, with a peg and matching hole at each joint, as its own Bambu project.
- **Two printers**: *A1 mini · 4 colours* (AMS lite) or *H3C · up to 9*. The H3C's nine print tools each hold
  their own filament, so 5–9 colour prints don't purge between colours. The studio remembers your choice; *Describe
  it* plans exactly as many colours as you pick up to 5; from 6 it uses as many as the subject really has (at
  least 4, up to your number: a parrot pirate got 7, a grey-brown monster 4) instead of making up near-duplicates, and
  *Change filament colours* goes up to the printer's limit. The H3C needs Bambu Studio 2.9.1 or later for its
  presets; until then the studio says so.
- **Real print files**: the Hi3D detail mesh is sealed with WTiVo, enclosed hollows (open-bottomed
  busts, shells with windows) are filled solid automatically, colours are reduced to your filament
  count, and Bambu Studio builds and slices the project as a check.
- **Results that matter**: print time, colour changes, filament per colour in grams, size, slicer
  warnings — and an **Open in Bambu Studio** button.
- **History** of every job with its files, re-openable any time.

## Requirements

| | |
|---|---|
| OS | Windows 10 / 11 |
| GPU | NVIDIA, **16 GB+ VRAM** recommended. Tested on a 24 GB RTX PRO 5000 laptop, where a print was seen using about 13 GB; 16 GB cards have not been tested yet |
| RAM | **32 GB+** (peaks around 33 GB during sealing and the print step) |
| Disk | ~60 GB (ComfyUI, PyTorch, ~33 GB of models); *Describe it* adds ~29 GB |
| Software | [Git for Windows](https://git-scm.com/download/win), [Bambu Studio](https://bambulab.com/en/download/studio) |
| Printer | Bambu Lab A1 mini with AMS lite (up to 4 colours), or **Bambu Lab H3C** (up to 9 colours; needs Bambu Studio 2.9.1+). A1, P1S and X1C presets are included in the print node |

These are for the studio itself. The two optional installs: **Describe it** runs its LLM only while a
picture is made and stops it before the 3D work, so the numbers above don't change (it uses Qwen3.8-27B on
cards with 20 GB+, Qwen3.5-9B below). **VecShape + D3D** adds about 13 GB on disk and runs within the same
24 GB. The experimental **Split into pieces** is off and hidden unless you
install it, and only then needs a 24 GB card (see [Experimental: split into pieces](#experimental-split-into-pieces)).

## Install

```powershell
git clone https://github.com/OzAILabs/hi3d-print-studio
```

Then double-click **`Setup.bat`**. It builds everything inside the repo folder and asks nothing:

1. Embedded Python 3.12.10, PyTorch 2.8.0 + CUDA 12.8, ComfyUI v0.46.0 (the versions MostAadTech's
   WTiVo watertight node is compiled for), Triton and the Python headers it needs.
2. AeroX's native Hi3D nodes, VisualBruno's ComfyUI-Trellis2 (CuMesh), PixelArtistry's
   Watertight-Meshes, Image-to-3D-Print and Animated-Characters packs (WTiVo, UltraTex) — each at
   the version its author tested — and this repo's **Hi3D-ColourPrint** node.
3. All models (~33 GB). Hi3D, TRELLIS.2, Pixal3D, MoGe, DINO, CLIP and BiRefNet are checked against
   their SHA-256.

It ends with a GPU self-test. Expect 30–60 minutes, mostly downloads. Safe to re-run.

## Use

1. Double-click **`Start Hi3D Print Studio.bat`** — the page opens at http://127.0.0.1:7870.
2. Drop a picture (or paste one with Ctrl+V), or switch to **Describe it** and type an idea. Pick the printer,
   height, filament colours, colour quality (Best = 25 steps, Fast = 4) and whether to stop at the checkpoints.
   Click **Make it**.
3. Watch the stages, previews and 3D models. At a checkpoint, spin the model and decide. Click ⤢ on a picture
   (or double-click it) to see it full size.
4. When it's done: **Open in Bambu Studio**, turn on supports if it says so, print.

The picture matters most. **[Prompts that print well](docs/PROMPTS.md)** has a modular prompt
template for any image generator: fixed blocks that keep a picture printable, and slots you
replace with your own subject, pose, colours, base and material. It includes the full frog and
orc prompts from the gallery, slot swaps for a robot, a baby dragon, a wizard gnome, a mimic chest
and a space cat, and a list of what usually goes wrong.

**Filament colours** (*Filament colours from* in New print):

- **Real Bambu colours** (the default): with a flat-painted picture, the paints are read from the picture
  (a frog's cream belly, an orc's tan horns); otherwise every clearly different colour gets a filament, small
  strong ones like a red light included, instead of the largest areas getting several shades of one colour.
  Each is then matched to the nearest of Bambu's own PLA Basic and Matte colours (from your Bambu Studio),
  named in the result, so the preview shows what will really print and you know which spool to load. It
  may use fewer filaments than you picked when more wouldn't look different. Example: a realistic Predator
  went from nine muddy browns and olives (no silver helmet, no red eye) to seven named filaments with both.
- **Classic**: the earlier method, the picture's paint colours (else the model's main colours by area) as
  averages.

## How it works

```
(idea ─► LLM prompt ─► FLUX 3 pictures ─► LLM check ─►) picture
        ─► cut-out (BiRefNet) ─► shape (TRELLIS.2 or Pixal3D) ─► remesh ─► Hi3D 512 ─► Hi3D 1024
        ─► WTiVo seal ─► paint mesh ─► UltraTex painting (FLUX.2 Klein)
        ─► fill hollows ─► 1M faces ─► colours from the painting ─► filament colours
        ─► Bambu Studio project + slice check
```

| Stage | Typical time | |
|---|---|---|
| Picture | ~1–4 min | only with *Describe it*: prompt, 4 pictures, checks |
| Cut-out | seconds | BiRefNet background removal |
| Shape | ~1.5 min | TRELLIS.2 at 1024 (Pixal3D selectable) |
| Clean-up | ~3 min | two remesh passes (AeroX's tip) |
| Hi3D 512 → 1024 | ~3 min | Hi3D adds hair-fine detail |
| Seal | ~2 min | WTiVo: one closed solid |
| Paint mesh | ~30 s | detail mesh simplified to 60k faces for painting |
| Painting | ~4 min | UltraTex paints colour from your picture, all the way round |
| Print file | ~2.5 min | hollows filled, colours copied, reduced to filaments, Bambu slice check |

With the optional **VecShape + D3D** shape model, *Shape*, *Clay picture* (FLUX 3, ~45 s) and *Direct3D-V3*
(~5 min) take the place of the shape, clean-up and both Hi3D stages; the rest is the same.

The studio (`studio/`) is a small aiohttp server that runs ComfyUI hidden in the background and
drives the workflow through its API; the browser gets live state over Server-Sent Events. The
print step is a ComfyUI node in `comfyui_nodes/Hi3D-ColourPrint/`.

## Describe it: no picture needed

![Describe it: type "Abraham Lincoln" and add a reference photo; FLUX 3 draws 4 pictures, the AI picks the best; then the painted model and the print colours](docs/images/lincoln_describe.jpg)

With **Describe it** (next to *Picture* in New print) you type an idea instead of dropping a picture:

1. **Prompt.** A local LLM, Qwen3.8-27B run by [llama.cpp](https://github.com/ggml-org/llama.cpp) (Qwen3.5-9B on
   cards under 20 GB), turns the idea into the slots of the [printable-figurine template](docs/PROMPTS.md): subject,
   stubby body, pose and props, and exactly as many colours as you have filaments, each a different hue. The
   code fills those slots into the fixed template, so the rules that make a picture printable (whole figure,
   flat base, chunky parts, flat colours, soft light) are always there. It takes about 7 seconds (3 with the 9B).
2. **Pictures.** FLUX 3 Image Klein draws 4 candidates, one at a time so each shows up as soon as it is
   drawn (FLUX.2 Klein 9B, already installed for painting, if FLUX 3 isn't).
3. **Check.** The same LLM looks at each picture and checks it: one figurine, whole figure in frame, on its
   base, no thin parts or capes, plain backdrop, flat colours, matches the idea. Pixel checks catch a figure
   cut off at the edge. If none passes, it draws 4 more.
4. **Pick.** With the *Picture* checkpoint ticked you choose, draw more, or edit the prompt and redraw;
   unticked, the best-scoring picture is used and the normal run continues.

**Style and base.** *Figurine* (the default) makes a chunky, stubby collectible toy, which prints best.
*Realistic* makes a detailed scale model with true proportions; thin real parts (spokes, cables, rails) are
asked to be a little thicker, but very fine detail can still be lost or break in printing (a realistic bike's
spokes, for example). *Display base* (on by default) stands the figure on a round base, which gives the print
a flat, stable bottom; without it the figure stands on its own feet or wheels and may need supports.

**Reference photos** (optional, up to 3; drop, pick or paste them) make it look like someone or something in
particular: a person, your pet, a toy. FLUX 3 uses them for *who* it is while the template still decides the figurine look, and the
checker then judges the likeness against the photo instead of from memory. *Remove the photos' background*
(on by default) cuts the subject out first, so the photo's scenery and lighting don't leak in. A close-up of the
face works much better than a full-length shot. In a test, Churchill from his name alone came out as a generic
white-haired man with a moustache (likeness 2–4/10 by the checker); with his 1941 portrait as reference he was
clearly himself (8–9/10). With photos, the LLM also looks at them, so hair, skin and clothing colours come
from the photo, not from its memory (it had given Churchill a beard and Reagan white hair).

The LLM only runs while a picture is being made; it is stopped before the 3D work, so the requirements
above don't change. Install it with:

```bash
bash setup/install_imagine.sh
```

That downloads llama.cpp's official CUDA build and the LLM (about 18 GB, or 8.5 GB for the 9B, into `llm/`).
FLUX 3 Image Klein (~11 GB) is gated: log in at Hugging Face, accept its licence on the
[model page](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy), create a Read token
(avatar → Access Tokens → Create new token → Read), then double-click **`Get FLUX 3 Klein.bat`** and paste
the token. FLUX 3
Image Klein uses the FLUX Kommunity License: free for non-commercial use and for businesses under
US$5M revenue.

## Optional: VecShape + Direct3D-V3

![Bunny from a flat cartoon: today's path (top) comes out as a 7 mm cut-out; VecShape + Direct3D-V3 (bottom) as a real figure](docs/images/vecshape_bunny.jpg)

A third choice under **Shape model**, after TRELLIS.2 and Pixal3D, built on
[PixelArtistry's Direct3D-V3 workflow](https://github.com/pixelartistry/PixelArtistry-Direct3D-V3) and
[MostAadTech's](https://github.com/Mstafa-awad) low-VRAM nodes:

1. **VecShape** (DreamTech) builds the shape from the picture.
2. **FLUX 3** redraws the picture as an untextured grey clay sculpture, so the next step sees the relief without
   painted-on detail.
3. **Direct3D-V3** (DreamTech) refines the shape at 1536, guided by the clay picture.

Sealing, painting and the print file are the same as always. In a test on five figures (frog, orc, dragon,
Lincoln, bunny), against today's path:

- **Better:** the sharpest and cleanest surfaces of everything tried (faces, hair, belts and scales), and the only
  path that turned a flat cartoon into a real figure (the bunny: 24 mm deep instead of a 7 mm cut-out).
- **Worse:** VecShape makes up what the picture doesn't show: it added a tail to the frog, redesigned the orc's
  back armour and cut the dragon bust flat at the back. The painted backs are guesswork too, and fine painted
  details (Lincoln's pupils) came out weaker in the print colours.
- **Slower:** about twice as long as Hi3D on big, detailed figures; about the same on simple ones.

Direct3D-V3 on TRELLIS.2's shape (without VecShape) was tested as well and left torn patches on the backs, so it
isn't offered. It needs FLUX 3 Image Klein (see *Describe it*) and a separate install (about 13 GB, and 17 GB
downloaded for a while):

```bash
bash setup/install_vecshape.sh
```

The choice stays hidden until it is installed.

## Experimental: split into pieces

Finished prints have a **Split into pieces** section. It finds the model's parts with Tencent's
[P3-SAM](https://github.com/Tencent-Hunyuan/Hunyuan3D-Part) part finder, merges them down to the
number of pieces you pick, cuts the solid along them (a flat cut where it separates the parts
cleanly, a smooth curved cut where parts wrap around each other), adds the largest peg that fits
at each joint with a hole 0.15 mm larger in the neighbouring piece, and builds a separate Bambu
project. Pieces keep their painted colours.

It needs a separate install (about 7 GB, all inside `parts/`):

```bash
bash setup/install_split.sh
```

It stays hidden in the studio until this install is done, and only runs when you press **Split**.
Its part finder needs about 21 GB of graphics memory, so it wants a 24 GB card and only runs while
nothing else is (the studio unloads its own engine first). Other limits: borders follow the AI's parts and can be ragged; organic busts (like the dragon) often come
back as one big part; peg fit is untested on real prints. Code: `split/`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| UltraTex: *sparse backend unavailable* | Triton could not compile: re-run `Setup.bat` (it installs the Python headers Triton needs). |
| A job sits at one stage forever with no GPU use | Check `studio/comfyui.log`. The engine runs with UTF-8 output; WTiVo stalls if it can't print a character. |
| Port 7870 / 8189 already in use | Another studio or ComfyUI is running; close it or set `HI3D_STUDIO_PORT`. |
| Continuing from a checkpoint redoes the clean-up and Hi3D | Fixed: the Memory Cleaner node's *always run* made the engine re-run everything after it; the studio now turns it off. Update to the latest version. |
| Print takes 40 h | Colour changes drive print time. Fewer colours, larger colour areas, less painted shading (see the prompt guide), or a smaller print. |

## Credits and licences

The code in this repository is MIT-licensed. Hi3D Print Studio downloads and runs:

- **Hi3D v1.0** (OCEANO HK HOLDING LIMITED) via **AeroX's** native ComfyUI nodes and int8 weights — Hi3D Open License Agreement v1.0.
- **PixelArtistry** workflows and installers (MIT) — the Hi3D chain, remesh settings and pack setup this builds on.
- **MostAadTech**: WTiVo, LODTailor, Bake Forger, Fast Merge, Memory Cleaner and the low-VRAM **UltraTex** nodes.
- **UltraTex** (SIGGRAPH Asia 2026) on **FLUX.2 Klein base 9B** by Black Forest Labs — **FLUX Non-Commercial License v2.1**: the painting step is for non-commercial use.
- **FLUX 3 Image Klein** by Black Forest Labs (FLUX Kommunity License), **Qwen3.8-27B / Qwen3.5-9B** by Alibaba Qwen (Apache-2.0, GGUF by Unsloth) and **llama.cpp** (MIT) — only with the optional *Describe it* install.
- **VecShape** and **Direct3D-V3** by DreamTech, run with **MostAadTech**'s INT8 nodes and PixelArtistry's workflow settings — only with the optional *VecShape + D3D* install; check their licences on Hugging Face.
- **TRELLIS.2** and **MoGe** by Microsoft, **Pixal3D** by Tsinghua University and Tencent ARC, **DINOv2/v3** by Meta, **CLIP** by OpenAI, **BiRefNet** — Comfy-Org repackagings.
- **VisualBruno**'s ComfyUI-Trellis2 (CuMesh), **ComfyUI**, **Bambu Studio** (CLI for project building and the slice check).

Each keeps its own licence; check them before commercial use.
