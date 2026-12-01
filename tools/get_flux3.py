"""Download FLUX 3 Image Klein for "Describe it" (run by "Get FLUX 3 Klein.bat").

The model is gated on Hugging Face: your account must have accepted its licence, and this
script needs a Read token from https://huggingface.co/settings/tokens (asked for once, then
saved by huggingface_hub in your user folder).
"""
import os
import sys
import webbrowser
from getpass import getpass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "ComfyUI_py312" / "ComfyUI" / "models"
os.environ.setdefault("HF_XET_CACHE", str(ROOT / "llm" / ".hf_home" / "xet"))   # keep caches off C:
os.environ.setdefault("HF_HUB_CACHE", str(ROOT / "llm" / ".hf_home" / "hub"))

from huggingface_hub import HfApi, get_token, hf_hub_download, login  # noqa: E402
from huggingface_hub.errors import GatedRepoError, HfHubHTTPError  # noqa: E402

REPO = "black-forest-labs/flux-3-image-klein-comfy"
FILES = ["diffusion_models/flux3-image-klein-int8-convrot.safetensors",
         "text_encoders/qwen3vl_4b_int8_convrot.safetensors"]
PAGE = f"https://huggingface.co/{REPO}"


def ask_token():
    print("Paste your Hugging Face Read token (from https://huggingface.co/settings/tokens).")
    print("Nothing shows while you paste; press Enter after it.")
    tok = getpass("Token: ").strip()
    if not tok:
        sys.exit("No token entered.")
    try:
        who = HfApi().whoami(token=tok)
    except Exception:
        sys.exit("Hugging Face did not accept that token. Check it and run this again.")
    login(token=tok, add_to_git_credential=False)
    print(f"Logged in as {who.get('name')}.")
    return tok


def has_access(tok):
    try:
        HfApi().get_paths_info(REPO, [FILES[0]], token=tok)
        hf_hub_download(REPO, "README.md", token=tok, local_dir=str(ROOT / "llm" / ".hf_home" / "check"))
        return True
    except GatedRepoError:
        return False
    except HfHubHTTPError as e:
        if getattr(e, "response", None) is not None and e.response.status_code in (401, 403):
            return False
        raise


def main():
    if all((MODELS / f).exists() for f in FILES):
        print("FLUX 3 Image Klein is already installed.")
        return
    tok = get_token()
    if tok:
        try:
            print(f"Using your saved Hugging Face login ({HfApi().whoami(token=tok).get('name')}).")
        except Exception:
            print("Your saved Hugging Face login no longer works.")
            tok = None
    if not tok:
        tok = ask_token()
    while not has_access(tok):
        print(f"\nYour account has not accepted the FLUX 3 Image Klein licence yet (or it is still pending).")
        print(f"Opening {PAGE} - log in there and click Agree.")
        webbrowser.open(PAGE)
        input("Press Enter here when you have agreed... ")
    print("\nAccess OK. Downloading about 10.7 GB into the studio's models folder:")
    for f in FILES:
        print(" ", f)
        hf_hub_download(REPO, f, token=tok, local_dir=str(MODELS))
    print("\nDone. FLUX 3 Image Klein is installed; the studio uses it for the next picture it makes.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
    except SystemExit as e:
        print(e)
    except Exception as e:
        print(f"\nSomething went wrong: {e}")
