#!/usr/bin/env python3
"""Multi-machine Batch Terrain V3 pipeline for Warcraft III Classic (MPS + CUDA).

Implements the validated Terrain V3 routing matrix (167 textures):
  - SR-only (68 files): 4x-PBRify_UpscalerV4.pth (feathered cosine tiling + black mask)
      * terrainart/ matching stone/brick/tile/cliff/rock/cobble/marble/paved/ruin/wall/squares
      * outland_abyss.png, nothing.png, or all-black textures
  - SR -> Diffusion (99 files): 4x-PBRify_UpscalerV4.pth -> DreamShaper-8 + ControlNet Tile
      * remaining 91 organic terrainart/ tilesets (dirt, grass, sand, snow, ice, blight, lava, ...)
      * 8 replaceabletextures/*cliff*.png >= 128x128

Multi-machine NAS collaboration:
  - Pass --work-dir <NAS>/AI_Upscale_Tools/terrain_v3_work so Mac and Windows share
    orig/, sr/, final/, and locks/.
  - Atomic file lock per texture in locks/ (os.O_CREAT | os.O_EXCL, stale=2700s).
  - Atomic PNG write (.tmp.<worker>.png -> os.replace) so peers never read partial files.
  - --reverse lets Windows process from the end while Mac works from the start.
  - --low-vram enables sequential CPU offload + VAE tiling/slicing for 2-4 GB CUDA GPUs.
  - --deploy-each immediately mirrors PNG + encodes BLP1 to NAS (+ Mac if --deploy-mac)
    as soon as EACH texture finishes.
"""

from __future__ import annotations

import os
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

import argparse
import gc
import json
import re
import shutil
import socket
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image

_AI_DIR = Path(__file__).resolve().parent
DEFAULT_IN_DIR = Path.home() / "wc3_m1_staging" / "extracted_png"
DEFAULT_SR_DIR = Path.home() / "wc3_m1_staging" / "upscaled_terrain_v3_sr"
DEFAULT_FINAL_DIR = Path.home() / "wc3_m1_staging" / "upscaled_terrain_v3_final"
DEFAULT_LOCAL_STATUS = Path.home() / "wc3_m1_staging" / "upscaled_terrain_v3_status.json"
DEFAULT_NAS_STATUS = _AI_DIR / "upscaled_hybrid_v2" / "_TERRAIN_V3_STATUS.json"
SR_WEIGHTS = Path.home() / "wc3_m1_venv" / "weights" / "4x-PBRify_UpscalerV4.pth"
DEPLOY_SCRIPT = _AI_DIR / "deploy_terrain_v3_blp1.py"

STONE_KEYS = (
    "brick", "stone", "tile", "cliff", "rock",
    "cobble", "marble", "paved", "ruin", "wall", "squares",
)
ALWAYS_SR_ONLY = ("outland_abyss.png", "nothing.png")

STRENGTH = 0.25
CN_SCALE = 0.90
STEPS = 20
CFG = 6.5
SEED = 42
LOCK_STALE_SEC = 2700

NEGATIVE_PROMPT = (
    "photorealistic, photography, 3d render, glossy, plastic, blurry, lowres, "
    "jpeg artifacts, noisy, seams, grid lines, text, watermark, harsh specular"
)


def pick_device(choice: str) -> str:
    if choice != "auto":
        return choice
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def device_purge(dev: str) -> None:
    gc.collect()
    if dev == "mps" and torch.backends.mps.is_available():
        torch.mps.empty_cache()
    elif dev == "cuda" and torch.cuda.is_available():
        torch.cuda.empty_cache()


def device_sync(dev: str) -> None:
    if dev == "mps" and torch.backends.mps.is_available():
        torch.mps.synchronize()
    elif dev == "cuda" and torch.cuda.is_available():
        torch.cuda.synchronize()


def lock_file_for(locks_dir: Path, rel_posix: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "__", rel_posix)
    return locks_dir / f"{safe}.lock"


def acquire_lock(lock_path: Path, worker_name: str, stale_sec: int = LOCK_STALE_SEC) -> bool:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    payload = f"{worker_name}|{os.getpid()}|{time.time():.0f}\n".encode("utf-8")
    for _ in range(2):
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, payload)
            finally:
                os.close(fd)
            return True
        except FileExistsError:
            try:
                age = time.time() - lock_path.stat().st_mtime
                if age > stale_sec:
                    lock_path.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
            return False
    return False


def release_lock(lock_path: Path) -> None:
    try:
        lock_path.unlink(missing_ok=True)
    except OSError:
        pass


def get_terrain_prompt(rel_posix: str) -> str:
    n = Path(rel_posix).name.lower()
    if "cliff" in n:
        if "ice" in n:
            desc = "stylized frozen glacial cliff face and jagged blue-white ice ledges with subtle cracks"
        elif "tile" in n or "square" in n:
            desc = "stylized carved dark stone cliff wall and weathered masonry ledges with subtle crevices"
        else:
            desc = "stylized stratified rocky cliff face and steep packed earth ledges with subtle crevices"
        return (
            f"hand-painted Warcraft III fantasy RTS terrain cliff texture, {desc}, "
            "rich painterly brushwork, matte surface, game cliff tileset, crisp readable detail"
        )
    if "blight" in n:
        desc = "corrupted undead blight ground with cracked dark earth, sickly pale veins and dead patches"
    elif "lavacracks" in n:
        desc = "cracked obsidian volcanic crust with glowing orange-red magma fissures"
    elif "lava" in n:
        desc = "molten volcanic lava surface with dark cooled rock islands and glowing embers"
    elif "snow" in n and "grass" in n:
        desc = "winter meadow ground with patchy snow drifts and tufts of muted green grass"
    elif "snow" in n:
        desc = "packed winter snow ground with soft windblown drifts and subtle icy shadows"
    elif "darkice" in n or "ice" in n or "cracks" in n:
        desc = "frozen glacial ice ground with frosted fissures, pale reflections and subtle cracks"
    elif "poison" in n:
        desc = "toxic fel-green swamp soil and bubbling mossy mire with dark earthy patches"
    elif "leaves" in n or "vines" in n:
        desc = "forest floor carpeted with fallen painterly leaves, tangled roots and moss"
    elif "crops" in n:
        desc = "tilled medieval farmland soil with neat rows of golden-green stylized crops"
    elif "desert" in n:
        desc = "warm arid desert sand with wind-rippled dunes and scattered small ochre stones"
    elif "grass" in n and "dirt" in n:
        desc = "patchy meadow grass blending into packed dirt with small pebbles and grass tufts"
    elif "grass" in n:
        desc = "lush stylized meadow grass blades with earthy patches and small scattered stones"
    elif "pebbles" in n:
        desc = "packed dry earth densely scattered with smooth rounded pebbles and gravel"
    else:
        desc = "packed dirt and earthy soil with scattered small pebbles and sparse grass tufts"
    return (
        f"hand-painted Warcraft III fantasy RTS top-down ground texture, {desc}, "
        "rich painterly brushwork, matte surface, game terrain tileset, crisp readable detail"
    )


def discover_jobs(in_dir: Path) -> tuple[list[tuple[Path, int, int]], list[tuple[Path, int, int]]]:
    sr_only: list[tuple[Path, int, int]] = []
    diff_jobs: list[tuple[Path, int, int]] = []

    t_dir = in_dir / "terrainart"
    if t_dir.is_dir():
        for f in sorted(t_dir.glob("*.png")):
            if ".tmp." in f.name:
                continue
            im = cv2.imread(str(f), cv2.IMREAD_UNCHANGED)
            if im is None:
                continue
            h, w = im.shape[:2]
            rel = f.relative_to(in_dir)
            nl = f.name.lower()
            is_black = bool(im[:, :, :3].max() == 0)
            if nl in ALWAYS_SR_ONLY or is_black or any(k in nl for k in STONE_KEYS):
                sr_only.append((rel, w, h))
            else:
                diff_jobs.append((rel, w, h))

    r_dir = in_dir / "replaceabletextures"
    if r_dir.is_dir():
        for f in sorted(r_dir.glob("*cliff*.png")):
            if ".tmp." in f.name:
                continue
            im = cv2.imread(str(f), cv2.IMREAD_UNCHANGED)
            if im is None:
                continue
            h, w = im.shape[:2]
            if h >= 128 and w >= 128:
                diff_jobs.append((f.relative_to(in_dir), w, h))

    diff_jobs.sort(key=lambda item: (item[1] * item[2], 0 if "cliff" in item[0].name.lower() else 1, item[0].as_posix()))
    return sr_only, diff_jobs


def make_feather_weight_2d(h: int, w: int, ov: int, pt: bool, pb: bool, pl: bool, pr: bool) -> np.ndarray:
    wy = np.ones(h, dtype=np.float32)
    wx = np.ones(w, dtype=np.float32)
    if ov > 0:
        ramp = np.maximum(0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, ov, dtype=np.float32)), 1e-4)
        if pt and h > ov:
            wy[:ov] = ramp
        if pb and h > ov:
            wy[-ov:] = ramp[::-1]
        if pl and w > ov:
            wx[:ov] = ramp
        if pr and w > ov:
            wx[-ov:] = ramp[::-1]
    return (wy[:, None] * wx[None, :])[..., None]


def make_1d_cosine_weights(win_w: int, ov: int, pad_left: bool, pad_right: bool) -> np.ndarray:
    w = np.ones(win_w, dtype=np.float32)
    if ov > 0:
        ramp = np.maximum(0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, ov, dtype=np.float32)), 1e-4)
        if pad_left:
            w[:ov] = ramp
        if pad_right:
            w[-ov:] = ramp[::-1]
    return w


def run_tiled_sr(model, rgb_f: np.ndarray, device, tile_size: int = 256, overlap: int = 32, scale: int = 4) -> np.ndarray:
    h, w, _ = rgb_f.shape
    if tile_size <= 0 or (h <= tile_size and w <= tile_size):
        t = torch.from_numpy(rgb_f).permute(2, 0, 1).unsqueeze(0).to(device)
        with torch.no_grad():
            return model(t).squeeze(0).permute(1, 2, 0).clamp(0, 1).cpu().numpy()

    out_h, out_w = h * scale, w * scale
    acc = np.zeros((out_h, out_w, 3), dtype=np.float32)
    wgt = np.zeros((out_h, out_w, 1), dtype=np.float32)
    stride = tile_size - overlap
    ys = list(range(0, max(1, h - tile_size + 1), stride))
    xs = list(range(0, max(1, w - tile_size + 1), stride))
    if ys[-1] + tile_size < h:
        ys.append(max(0, h - tile_size))
    if xs[-1] + tile_size < w:
        xs.append(max(0, w - tile_size))

    for y0 in ys:
        y1 = min(h, y0 + tile_size)
        for x0 in xs:
            x1 = min(w, x0 + tile_size)
            t = torch.from_numpy(rgb_f[y0:y1, x0:x1]).permute(2, 0, 1).unsqueeze(0).to(device)
            with torch.no_grad():
                pred = model(t).squeeze(0).permute(1, 2, 0).clamp(0, 1).cpu().numpy()
            wmap = make_feather_weight_2d(
                pred.shape[0], pred.shape[1], overlap * scale,
                y0 > 0, y1 < h, x0 > 0, x1 < w,
            )
            acc[y0 * scale:y1 * scale, x0 * scale:x1 * scale] += pred * wmap
            wgt[y0 * scale:y1 * scale, x0 * scale:x1 * scale] += wmap
    return np.clip(acc / np.maximum(wgt, 1e-6), 0.0, 1.0)


def apply_black_mask_if_needed(out_rgb_f: np.ndarray, orig_rgb_u8: np.ndarray) -> tuple[np.ndarray, int]:
    black_orig = (orig_rgb_u8.max(axis=2) == 0).astype(np.float32)
    if black_orig.sum() == 0:
        return out_rgb_f, 0
    out_h, out_w = out_rgb_f.shape[:2]
    black_up = cv2.resize(black_orig, (out_w, out_h), interpolation=cv2.INTER_LINEAR)
    keep = 1.0 - np.clip((black_up - 0.5) * 2.0, 0.0, 1.0)
    masked = out_rgb_f * keep[..., None]
    masked[black_up > 0.85] = 0.0

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    eroded = cv2.erode((black_orig > 0.5).astype(np.uint8), kernel)
    eroded_up = cv2.resize(eroded, (out_w, out_h), interpolation=cv2.INTER_NEAREST) > 0
    u8 = (np.clip(masked, 0.0, 1.0) * 255.0).round().astype(np.uint8)
    leak = int((u8[eroded_up].max(axis=1) > 0).sum()) if eroded_up.any() else 0
    return masked, leak


def lab_mean_match(src_rgb_u8: np.ndarray, ref_rgb_u8: np.ndarray, valid_mask: np.ndarray) -> np.ndarray:
    if not valid_mask.any():
        return src_rgb_u8
    src_lab = cv2.cvtColor(src_rgb_u8, cv2.COLOR_RGB2LAB).astype(np.float32)
    ref_lab = cv2.cvtColor(ref_rgb_u8, cv2.COLOR_RGB2LAB).astype(np.float32)
    for c in range(3):
        s_mean = float(src_lab[:, :, c][valid_mask].mean())
        r_mean = float(ref_lab[:, :, c][valid_mask].mean())
        src_lab[:, :, c] = np.clip(src_lab[:, :, c] + (r_mean - s_mean), 0.0, 255.0)
    return cv2.cvtColor(src_lab.astype(np.uint8), cv2.COLOR_LAB2RGB)


def load_orig_rgba(path: Path) -> tuple[np.ndarray, np.ndarray | None]:
    im = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if im is None:
        raise FileNotFoundError(f"Unreadable image: {path}")
    has_real_alpha = (im.ndim == 3 and im.shape[2] == 4 and im[:, :, 3].min() < 255)
    alpha = im[:, :, 3] if has_real_alpha else None
    bgr = im[:, :, :3] if im.ndim == 3 else cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), alpha


def atomic_save_png(path: Path, rgb_u8: np.ndarray, alpha: np.ndarray | None, worker_tag: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    bgr = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2BGR)
    out = np.dstack([bgr, cv2.resize(alpha, (bgr.shape[1], bgr.shape[0]), interpolation=cv2.INTER_CUBIC)]) if alpha is not None else bgr
    ok, buf = cv2.imencode(".png", out)
    if not ok:
        raise RuntimeError(f"cv2.imencode failed for {path}")
    tmp = path.parent / f".{path.name}.tmp.{worker_tag}.{os.getpid()}"
    try:
        tmp.write_bytes(buf.tobytes())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def write_status(status_data: dict, worker_tag: str) -> None:
    status_data["worker"] = worker_tag
    status_data["updated_at"] = datetime.now(timezone.utc).isoformat()
    payload = json.dumps(status_data, indent=2, ensure_ascii=False).encode("utf-8")
    try:
        DEFAULT_LOCAL_STATUS.parent.mkdir(parents=True, exist_ok=True)
        DEFAULT_LOCAL_STATUS.write_bytes(payload)
    except Exception:
        pass
    try:
        DEFAULT_NAS_STATUS.parent.mkdir(parents=True, exist_ok=True)
        tmp = DEFAULT_NAS_STATUS.parent / f".{DEFAULT_NAS_STATUS.name}.tmp.{worker_tag}.{os.getpid()}"
        tmp.write_bytes(payload)
        os.replace(tmp, DEFAULT_NAS_STATUS)
    except Exception as e:
        print(f"[status-warn] Could not mirror status to NAS: {e}", flush=True)


def load_hf_pipeline(dev: str, low_vram: bool):
    from diffusers import ControlNetModel, StableDiffusionControlNetImg2ImgPipeline

    # Pick dtype safely:
    #  - MPS: fp32 (fp16 VAE produces NaNs on SD1.5)
    #  - CUDA cc < 7.0 (Pascal GTX 1050): fp32 (no Tensor Cores, fp16 unstable/slow)
    #  - CUDA cc >= 7.0: fp16
    dtype = torch.float32
    if dev == "cuda" and torch.cuda.is_available():
        major, minor = torch.cuda.get_device_capability(0)
        print(f"[phase-diff] CUDA GPU: {torch.cuda.get_device_name(0)} (sm_{major}{minor})", flush=True)
        if major >= 7:
            dtype = torch.float16
    print(f"[phase-diff] Loading DreamShaper-8 + ControlNet Tile (device={dev}, dtype={dtype}, low_vram={low_vram}) ...", flush=True)

    for local_only in (True, False):
        try:
            cn = ControlNetModel.from_pretrained(
                "lllyasviel/control_v11f1e_sd15_tile",
                torch_dtype=dtype,
                local_files_only=local_only,
            )
            pipe = StableDiffusionControlNetImg2ImgPipeline.from_pretrained(
                "Lykon/dreamshaper-8",
                controlnet=cn,
                torch_dtype=dtype,
                safety_checker=None,
                local_files_only=local_only,
            )
            break
        except Exception as e:
            if not local_only:
                raise
            print(f"[phase-diff] Local cache miss ({e}); downloading from HuggingFace ...", flush=True)

    pipe.enable_attention_slicing("max")
    pipe.vae.enable_slicing()
    pipe.set_progress_bar_config(disable=True)

    if low_vram and dev == "cuda":
        pipe.vae.enable_tiling()
        pipe.enable_sequential_cpu_offload()
    else:
        pipe = pipe.to(dev)
    return pipe, cn


def run_sr_phase(
    in_dir: Path,
    sr_dir: Path,
    final_dir: Path,
    sr_only_jobs: list[tuple[Path, int, int]],
    diff_jobs: list[tuple[Path, int, int]],
    overwrite: bool,
    dev: str,
    worker_tag: str,
) -> tuple[int, int, int, int]:
    from spandrel import ModelLoader

    sr_only_set = {rel.as_posix() for rel, _, _ in sr_only_jobs}
    all_jobs = sr_only_jobs + diff_jobs
    todo = []
    skipped = 0
    for rel, w, h in all_jobs:
        sr_dst = sr_dir / rel
        if not overwrite and sr_dst.is_file():
            if rel.as_posix() in sr_only_set:
                fin_dst = final_dir / rel
                if not fin_dst.is_file():
                    fin_dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(sr_dst, fin_dst)
            skipped += 1
        else:
            todo.append((rel, w, h))

    print(f"[phase-sr] total={len(all_jobs)} todo={len(todo)} skip={skipped}", flush=True)
    if not todo:
        return len(all_jobs), 0, skipped, 0

    device = torch.device(dev)
    loader = ModelLoader(device=device)
    model = loader.load_from_file(str(SR_WEIGHTS))
    model.eval()

    t0 = time.time()
    done = failed = total_leaks = 0
    for i, (rel, w, h) in enumerate(todo, 1):
        src = in_dir / rel
        sr_dst = sr_dir / rel
        ti = time.time()
        try:
            orig_rgb_u8, alpha = load_orig_rgba(src)
            if orig_rgb_u8.max() == 0:
                out_u8 = np.zeros((h * 4, w * 4, 3), dtype=np.uint8)
                leak = 0
            else:
                rgb_f = orig_rgb_u8.astype(np.float32) / 255.0
                out_f = run_tiled_sr(model, rgb_f, device, tile_size=256, overlap=32, scale=4)
                masked_f, leak = apply_black_mask_if_needed(out_f, orig_rgb_u8)
                out_u8 = (np.clip(masked_f, 0.0, 1.0) * 255.0).round().astype(np.uint8)

            atomic_save_png(sr_dst, out_u8, alpha, worker_tag)
            if rel.as_posix() in sr_only_set:
                fin_dst = final_dir / rel
                fin_dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(sr_dst, fin_dst)

            total_leaks += leak
            done += 1
            if i % 10 == 0 or i == len(todo) or leak > 0:
                elapsed = time.time() - t0
                rate = i / max(elapsed, 1e-6)
                eta = (len(todo) - i) / max(rate, 1e-6)
                print(
                    f"[sr {i}/{len(todo)}] {rel.as_posix()} {time.time()-ti:.1f}s "
                    f"({out_u8.shape[1]}x{out_u8.shape[0]}) leak={leak} ETA={eta/60:.1f}m",
                    flush=True,
                )
        except Exception as e:
            failed += 1
            print(f"[sr-ERR] {rel.as_posix()}: {e}", file=sys.stderr, flush=True)

    del model
    device_purge(dev)
    print(f"[phase-sr] DONE in {(time.time()-t0)/60:.1f}m | done={done} skip={skipped} failed={failed} leaks={total_leaks}", flush=True)
    return len(all_jobs), done, skipped, failed


def run_diffusion_phase(
    in_dir: Path,
    sr_dir: Path,
    final_dir: Path,
    locks_dir: Path | None,
    sr_only_count: int,
    diff_jobs: list[tuple[Path, int, int]],
    overwrite: bool,
    limit: int | None,
    reverse: bool,
    dev: str,
    low_vram: bool,
    worker_tag: str,
    deploy_each: bool,
    deploy_mac: bool,
) -> tuple[int, int, int, int]:
    jobs = list(reversed(diff_jobs)) if reverse else list(diff_jobs)
    candidates = [item for item in jobs if overwrite or not (final_dir / item[0]).is_file()]
    print(
        f"[phase-diff:{worker_tag}] total_diff={len(diff_jobs)} remaining={len(candidates)} "
        f"reverse={reverse} limit={limit} dev={dev} low_vram={low_vram}",
        flush=True,
    )
    if not candidates or (limit is not None and limit == 0):
        return len(diff_jobs), 0, len(diff_jobs) - len(candidates), 0

    pipe, cn = load_hf_pipeline(dev, low_vram)

    t_start = time.time()
    windows_done = 0
    done = skipped = locked_skip = failed = 0
    total_all = sr_only_count + len(diff_jobs)
    target_cap = limit if (limit is not None and limit > 0) else None

    for rel, w, h in jobs:
        if target_cap is not None and done >= target_cap:
            break
        rel_posix = rel.as_posix()
        fin_dst = final_dir / rel
        if not overwrite and fin_dst.is_file():
            skipped += 1
            continue

        lock_path = lock_file_for(locks_dir, rel_posix) if locks_dir else None
        if lock_path is not None:
            if not acquire_lock(lock_path, worker_tag):
                locked_skip += 1
                continue

        ti = time.time()
        try:
            # Double-check after acquiring lock
            if not overwrite and fin_dst.is_file():
                skipped += 1
                continue

            src_orig = in_dir / rel
            src_sr = sr_dir / rel
            if not src_sr.is_file():
                raise FileNotFoundError(f"Missing SR base: {src_sr}")

            orig_rgb_u8, alpha = load_orig_rgba(src_orig)
            base_rgb_u8, _ = load_orig_rgba(src_sr)
            bh, bw, _ = base_rgb_u8.shape

            if (bw, bh) == (1024, 1024):
                windows_x0 = (0,)
                win_size = 1024
                overlap = 0
            elif (bw, bh) == (2048, 1024):
                windows_x0 = (0, 512, 1024)
                win_size = 1024
                overlap = 512
            else:
                raise ValueError(f"Unsupported SR size {bw}x{bh} for {rel_posix}")

            prompt = get_terrain_prompt(rel_posix)
            acc = np.zeros((bh, bw, 3), dtype=np.float32)
            wgt = np.zeros((bh, bw, 1), dtype=np.float32)

            for x0 in windows_x0:
                crop_pil = Image.fromarray(base_rgb_u8[:, x0:x0 + win_size])
                gen = torch.Generator("cpu").manual_seed(SEED)
                with torch.inference_mode():
                    out_pil = pipe(
                        prompt=prompt,
                        negative_prompt=NEGATIVE_PROMPT,
                        image=crop_pil,
                        control_image=crop_pil,
                        strength=STRENGTH,
                        controlnet_conditioning_scale=CN_SCALE,
                        num_inference_steps=STEPS,
                        guidance_scale=CFG,
                        generator=gen,
                    ).images[0]
                arr = np.asarray(out_pil.convert("RGB"), dtype=np.float32) / 255.0
                device_sync(dev)
                device_purge(dev)
                if np.isnan(arr).any() or np.isinf(arr).any():
                    raise RuntimeError(f"NaN/Inf in window x0={x0} for {rel_posix}")
                wx = make_1d_cosine_weights(win_size, overlap, pad_left=(x0 > 0), pad_right=(x0 + win_size < bw))
                wmap = wx[None, :, None]
                acc[:, x0:x0 + win_size] += arr * wmap
                wgt[:, x0:x0 + win_size] += wmap
                windows_done += 1

            blended_u8 = (np.clip(acc / np.maximum(wgt, 1e-6), 0.0, 1.0) * 255.0).round().astype(np.uint8)
            black_orig = (orig_rgb_u8.max(axis=2) == 0).astype(np.float32)
            if black_orig.sum() > 0:
                black_up = cv2.resize(black_orig, (bw, bh), interpolation=cv2.INTER_LINEAR)
                valid_mask = black_up < 0.1
            else:
                valid_mask = np.ones((bh, bw), dtype=bool)
            matched_u8 = lab_mean_match(blended_u8, base_rgb_u8, valid_mask)
            masked_f, leak = apply_black_mask_if_needed(matched_u8.astype(np.float32) / 255.0, orig_rgb_u8)
            final_u8 = (np.clip(masked_f, 0.0, 1.0) * 255.0).round().astype(np.uint8)

            atomic_save_png(fin_dst, final_u8, alpha, worker_tag)
            done += 1

            elapsed = time.time() - t_start
            avg_per_win = elapsed / max(windows_done, 1)
            fin_count = sum(1 for p in final_dir.rglob("*.png") if p.is_file() and ".tmp." not in p.name)
            print(
                f"[diff:{worker_tag} {fin_count}/{total_all}] {rel_posix} {time.time()-ti:.1f}s "
                f"({len(windows_x0)}w, avg={avg_per_win:.1f}s/w, leak={leak})",
                flush=True,
            )

            write_status({
                "status": "running_diffusion",
                "total_target": total_all,
                "final_count": fin_count,
                "sr_only_count": sr_only_count,
                "diff_total": len(diff_jobs),
                "diff_done_session": done,
                "diff_locked_skip": locked_skip,
                "diff_failed": failed,
                "windows_done_session": windows_done,
                "avg_sec_per_window": round(avg_per_win, 2),
                "last_file": rel_posix,
            }, worker_tag)

            if deploy_each:
                cmd = [sys.executable, str(DEPLOY_SCRIPT), "--final-dir", str(final_dir), "--only", rel_posix]
                if deploy_mac:
                    cmd.append("--deploy-mac")
                subprocess.run(cmd, check=False)

        except Exception as e:
            failed += 1
            print(f"[diff-ERR:{worker_tag}] {rel_posix}: {e}", file=sys.stderr, flush=True)
            device_purge(dev)
        finally:
            if lock_path is not None:
                release_lock(lock_path)

    del pipe, cn
    device_purge(dev)
    print(
        f"[phase-diff:{worker_tag}] DONE in {(time.time()-t_start)/3600:.2f}h | "
        f"done={done} skip={skipped} locked_skip={locked_skip} failed={failed}",
        flush=True,
    )
    return len(diff_jobs), done, skipped, failed


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-machine Terrain V3 batch pipeline (SR + DreamShaper Tile).")
    parser.add_argument("--work-dir", type=Path, default=None, help="Shared NAS root containing orig/, sr/, final/, locks/")
    parser.add_argument("--in-dir", type=Path, default=DEFAULT_IN_DIR)
    parser.add_argument("--sr-dir", type=Path, default=DEFAULT_SR_DIR)
    parser.add_argument("--final-dir", type=Path, default=DEFAULT_FINAL_DIR)
    parser.add_argument("--phase", choices=("all", "sr", "diffusion"), default="all")
    parser.add_argument("--device", choices=("auto", "mps", "cuda", "cpu"), default="auto")
    parser.add_argument("--low-vram", action="store_true", help="Enable sequential CPU offload + VAE tiling (for 2-4GB GPUs)")
    parser.add_argument("--reverse", action="store_true", help="Process diffusion queue in reverse order")
    parser.add_argument("--worker-name", type=str, default=socket.gethostname())
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--deploy-each", action="store_true")
    parser.add_argument("--deploy-on-finish", action="store_true")
    parser.add_argument("--deploy-mac", action="store_true")
    parser.add_argument("--update-handoff", action="store_true")
    args = parser.parse_args()

    worker_tag = re.sub(r"[^A-Za-z0-9_-]", "", args.worker_name) or "worker"
    if args.work_dir is not None:
        in_dir = args.work_dir / "orig"
        sr_dir = args.work_dir / "sr"
        final_dir = args.work_dir / "final"
        locks_dir: Path | None = args.work_dir / "locks"
    else:
        in_dir = args.in_dir
        sr_dir = args.sr_dir
        final_dir = args.final_dir
        locks_dir = None

    dev = pick_device(args.device)
    sr_only_jobs, diff_jobs = discover_jobs(in_dir)
    total_all = len(sr_only_jobs) + len(diff_jobs)
    sr_dims = Counter((w, h) for _, w, h in sr_only_jobs)
    diff_dims = Counter((w, h) for _, w, h in diff_jobs)
    windows = sum(3 if w == 512 else 1 for _, w, _ in diff_jobs)

    print(f"[terrain-v3:{worker_tag}] Device={dev} | Input={in_dir} | Final={final_dir}")
    print(f"[terrain-v3:{worker_tag}] Total={total_all} | SR-only={len(sr_only_jobs)} {dict(sr_dims)} | Diff={len(diff_jobs)} {dict(diff_dims)} ({windows}w)")
    if args.dry_run:
        return

    sr_dir.mkdir(parents=True, exist_ok=True)
    final_dir.mkdir(parents=True, exist_ok=True)
    if locks_dir is not None:
        locks_dir.mkdir(parents=True, exist_ok=True)

    failed_total = 0
    if args.phase in ("all", "sr"):
        _, _, _, f_sr = run_sr_phase(in_dir, sr_dir, final_dir, sr_only_jobs, diff_jobs, args.overwrite, dev, worker_tag)
        failed_total += f_sr

    if args.phase in ("all", "diffusion"):
        _, _, _, f_diff = run_diffusion_phase(
            in_dir, sr_dir, final_dir, locks_dir,
            len(sr_only_jobs), diff_jobs,
            args.overwrite, args.limit, args.reverse,
            dev, args.low_vram, worker_tag,
            args.deploy_each, args.deploy_mac,
        )
        failed_total += f_diff

    final_count = sum(1 for p in final_dir.rglob("*.png") if p.is_file() and ".tmp." not in p.name)
    is_complete = (final_count >= total_all and failed_total == 0)
    write_status({
        "status": "complete" if is_complete else "partial",
        "total_target": total_all,
        "final_count": final_count,
        "sr_only_count": len(sr_only_jobs),
        "diff_total": len(diff_jobs),
        "failed_total": failed_total,
    }, worker_tag)

    if args.deploy_on_finish:
        cmd = [sys.executable, str(DEPLOY_SCRIPT), "--final-dir", str(final_dir)]
        if args.deploy_mac:
            cmd.append("--deploy-mac")
        if args.update_handoff and is_complete:
            cmd.append("--update-handoff")
        elif args.update_handoff and not is_complete:
            print(f"[terrain-v3:{worker_tag}] Skipping --update-handoff (final_count={final_count}/{total_all}, failed={failed_total})", flush=True)
        print(f"[terrain-v3:{worker_tag}] Running deploy: {' '.join(cmd)}", flush=True)
        subprocess.run(cmd, check=False)


if __name__ == "__main__":
    main()
