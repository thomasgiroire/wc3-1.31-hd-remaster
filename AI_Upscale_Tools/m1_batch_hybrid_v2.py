#!/usr/bin/env python3
"""Full hybrid v2 batch upscaler for Warcraft III Classic (Mac M1 Pro, MPS).

Routes every extracted PNG texture to the winning model pipeline validated
across 4 review rounds in AI_Upscale_Tools/review/feedback.json:

  - units/                -> m1sdusv2lite  (1x SkinDiffDetail -> 4x UltraSharpV2_Lite)
  - buildings/            -> m1sdusv2      (1x SkinDiffDetail -> 4x UltraSharpV2 DAT2)
  - terrainart/ (stone*)  -> m1sdtexdat2   (1x SkinDiffDetail -> 4x TextureDAT2_otf)
  - terrainart/ (other)   -> m1usv2lite    (4x UltraSharpV2_Lite)
  - textures/             -> m1usv2lite    (4x UltraSharpV2_Lite)
  - doodads/ (*tree*)     -> m1ultrasharp  (4x UltraSharp, copied from existing if present)
  - doodads/ (other)      -> m1sdtexdat2   (1x SkinDiffDetail -> 4x TextureDAT2_otf)
  - sharedmodels/         -> m1sdusv2lite  (1x SkinDiffDetail -> 4x UltraSharpV2_Lite)
  - environment/          -> m1sdusv2lite  (1x SkinDiffDetail -> 4x UltraSharpV2_Lite)
  - replaceabletextures/
      btn*/disbtn*/pasbtn* -> m1sdtexdat2  (1x SkinDiffDetail -> 4x TextureDAT2_otf)
      other               -> m1usv2lite    (4x UltraSharpV2_Lite)
  - ui/                   -> m1illustdat2  (4x IllustrationJaNai_V1_DAT2_190k)

Key safeguards:
  - Groups files by pipeline so each model is loaded only ONCE on MPS
  - Automatic resume (skips existing output PNGs unless --overwrite)
  - Local SSD staging then mirror copy to NAS destination
  - Automatic alpha.max() == 0 -> 255 fix (for BLP1 UI textures like alliance-gold.blp)
  - Clean bicubic upscale of original RGBA alpha channel
"""

import os
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

import argparse
import gc
import shutil
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
import torch
from spandrel import ModelLoader

WORK_ROOT = Path(__file__).resolve().parent
DEFAULT_IN_DIR = WORK_ROOT / "staging" / "extracted_png"
DEFAULT_STAGE_OUT = WORK_ROOT / "staging" / "upscaled_hybrid_v2"
DEFAULT_OUT_DIR = WORK_ROOT / "upscaled_hybrid_v2"
EXISTING_US_DIR = WORK_ROOT / "upscaled_m1ultrasharp"
WEIGHTS_DIR = Path(os.environ.get("WC3_WEIGHTS_DIR", str(WORK_ROOT / "weights")))

TERRAIN_STONE_KEYS = ("brick", "stone", "tile", "cliff", "rock", "cobble", "marble", "paved", "ruin", "wall")
ICON_PREFIXES = ("btn", "disbtn", "pasbtn", "atbtn", "dispasbtn", "att")

# pipeline_key -> (weights_file, pre_1x_file_or_None, tile_size)
PIPELINES = {
    "m1ultrasharp": ("4x-UltraSharp.pth", None, 0),
    "m1usv2lite":   ("4x-UltraSharpV2_Lite.safetensors", None, 256),
    "m1sdusv2lite": ("4x-UltraSharpV2_Lite.safetensors", "1x-ITF-SkinDiffDetail-Lite-v1.pth", 256),
    "m1sdusv2":     ("4x-UltraSharpV2.safetensors", "1x-ITF-SkinDiffDetail-Lite-v1.pth", 256),
    "m1sdtexdat2":  ("4xTextureDAT2_otf.safetensors", "1x-ITF-SkinDiffDetail-Lite-v1.pth", 256),
    "m1illustdat2": ("4x_IllustrationJaNai_V1_DAT2_190k.pth", None, 256),
}

# Execution order: fastest/smallest buckets first, heaviest last
EXEC_ORDER = [
    "m1ultrasharp",
    "m1sdusv2lite",
    "m1usv2lite",
    "m1sdusv2",
    "m1illustdat2",
    "m1sdtexdat2",
]


def route_pipeline(rel: Path) -> str:
    top = rel.parts[0].lower() if len(rel.parts) > 1 else ""
    name = rel.name.lower()

    if top == "units":
        return "m1sdusv2lite"
    if top == "buildings":
        return "m1sdusv2"
    if top == "terrainart":
        if any(k in name for k in TERRAIN_STONE_KEYS):
            return "m1sdtexdat2"
        return "m1usv2lite"
    if top == "textures":
        return "m1usv2lite"
    if top == "doodads":
        if "tree" in name:
            return "m1ultrasharp"
        return "m1sdtexdat2"
    if top in ("sharedmodels", "environment"):
        return "m1sdusv2lite"
    if top == "replaceabletextures":
        if name.startswith(ICON_PREFIXES):
            return "m1sdtexdat2"
        return "m1usv2lite"
    if top == "ui":
        return "m1illustdat2"
    return "m1usv2lite"


def run_tiled(model, rgb: np.ndarray, device, tile_size: int = 0, overlap: int = 16, scale: int = 4) -> np.ndarray:
    h, w, _ = rgb.shape
    if tile_size <= 0 or (h <= tile_size and w <= tile_size):
        t = torch.from_numpy(rgb).permute(2, 0, 1).unsqueeze(0).to(device)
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
            t = torch.from_numpy(rgb[y0:y1, x0:x1]).permute(2, 0, 1).unsqueeze(0).to(device)
            with torch.no_grad():
                pred = model(t).squeeze(0).permute(1, 2, 0).clamp(0, 1).cpu().numpy()
            acc[y0 * scale:y1 * scale, x0 * scale:x1 * scale] += pred
            wgt[y0 * scale:y1 * scale, x0 * scale:x1 * scale] += 1.0

    return np.clip(acc / np.maximum(wgt, 1e-6), 0.0, 1.0)


def main():
    parser = argparse.ArgumentParser(description="Hybrid v2 batch upscaler for WC3 Classic.")
    parser.add_argument("--in-dir", type=Path, default=DEFAULT_IN_DIR)
    parser.add_argument("--stage-dir", type=Path, default=DEFAULT_STAGE_OUT)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--outscale", type=int, default=4)
    args = parser.parse_args()

    if not args.in_dir.exists():
        print(f"ERROR: Input directory not found: {args.in_dir}", file=sys.stderr)
        sys.exit(1)

    all_pngs = sorted(p for p in args.in_dir.rglob("*.png") if p.is_file())
    buckets: dict[str, list[Path]] = defaultdict(list)
    cat_counts: Counter = Counter()

    for p in all_pngs:
        rel = p.relative_to(args.in_dir)
        pipe_key = route_pipeline(rel)
        buckets[pipe_key].append(rel)
        top = rel.parts[0].lower() if len(rel.parts) > 1 else "_root"
        cat_counts[(top, pipe_key)] += 1

    print(f"[hybrid-v2] Total PNGs found: {len(all_pngs)}", flush=True)
    print("\n--- Routing by Pipeline ---")
    for k in EXEC_ORDER:
        print(f"  {k:14s} : {len(buckets[k]):5d} files", flush=True)
    print("\n--- Routing by Folder ---")
    for (top, pk), c in sorted(cat_counts.items()):
        print(f"  {top:22s} -> {pk:14s} : {c:5d}", flush=True)

    if args.dry_run:
        return

    args.stage_dir.mkdir(parents=True, exist_ok=True)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    print(f"\n[hybrid-v2] Device: {device} | Out: {args.out_dir}", flush=True)
    loader = ModelLoader(device=device)

    pre_cache = {}
    t_all = time.time()
    done = skipped = copied = failed = alpha_fixed = 0

    for pipe_key in EXEC_ORDER:
        rels = buckets.get(pipe_key, [])
        if not rels:
            continue

        # Filter already-done files before loading model weights
        todo = []
        for rel in rels:
            dst = args.out_dir / rel
            if dst.exists() and not args.overwrite:
                skipped += 1
            else:
                todo.append(rel)

        print(f"\n=== Pipeline [{pipe_key}] total={len(rels)}, todo={len(todo)}, skip={len(rels)-len(todo)} ===", flush=True)
        if not todo:
            continue

        # Fast path: reuse already-generated 4x-UltraSharp trees
        still_todo = []
        if pipe_key == "m1ultrasharp" and EXISTING_US_DIR.exists():
            for rel in todo:
                existing = EXISTING_US_DIR / rel
                dst = args.out_dir / rel
                if existing.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(existing, dst)
                    copied += 1
                else:
                    still_todo.append(rel)
            if copied:
                print(f"  [REUSED] {copied} tree textures copied from upscaled_m1ultrasharp/", flush=True)
            todo = still_todo
            if not todo:
                continue

        wname, pre_name, tile_size = PIPELINES[pipe_key]
        wpath = WEIGHTS_DIR / wname
        if not wpath.exists():
            print(f"  [ERR] Missing weights: {wpath}", file=sys.stderr, flush=True)
            failed += len(todo)
            continue

        pre_model = None
        if pre_name:
            if pre_name not in pre_cache:
                print(f"  Loading pre-1x: {pre_name} ...", flush=True)
                pm = loader.load_from_file(str(WEIGHTS_DIR / pre_name))
                pm.eval()
                pre_cache[pre_name] = pm
            pre_model = pre_cache[pre_name]

        print(f"  Loading model: {wname} (tile={tile_size}) ...", flush=True)
        model = loader.load_from_file(str(wpath))
        model.eval()

        t_bucket = time.time()
        for idx, rel in enumerate(todo, 1):
            src = args.in_dir / rel
            stage_dst = args.stage_dir / rel
            dst = args.out_dir / rel
            try:
                img = cv2.imread(str(src), cv2.IMREAD_UNCHANGED)
                if img is None:
                    raise ValueError(f"Unreadable image: {src}")

                has_alpha = img.ndim == 3 and img.shape[2] == 4
                bgr = img[:, :, :3] if img.ndim == 3 else cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
                h, w = bgr.shape[:2]
                out_w, out_h = w * args.outscale, h * args.outscale

                alpha_chan = None
                if has_alpha:
                    alpha_chan = img[:, :, 3]
                    if alpha_chan.max() == 0:
                        alpha_chan = np.full((h, w), 255, dtype=np.uint8)
                        alpha_fixed += 1

                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
                if pre_model is not None:
                    rgb = run_tiled(pre_model, rgb, device, tile_size=0, scale=1)
                out_rgb = run_tiled(model, rgb, device, tile_size=tile_size, scale=args.outscale)

                out_bgr = cv2.cvtColor((out_rgb * 255.0).round().astype(np.uint8), cv2.COLOR_RGB2BGR)
                if out_bgr.shape[1] != out_w or out_bgr.shape[0] != out_h:
                    out_bgr = cv2.resize(out_bgr, (out_w, out_h), interpolation=cv2.INTER_LANCZOS4)

                if has_alpha and alpha_chan is not None:
                    out_alpha = cv2.resize(alpha_chan, (out_w, out_h), interpolation=cv2.INTER_CUBIC)
                    out_img = np.dstack([out_bgr, out_alpha])
                else:
                    out_img = out_bgr

                stage_dst.parent.mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(stage_dst), out_img)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(stage_dst, dst)
                done += 1

                if idx % 25 == 0 or idx == len(todo):
                    elapsed = time.time() - t_bucket
                    rate = idx / max(elapsed, 0.001)
                    eta = (len(todo) - idx) / max(rate, 0.001)
                    print(f"  [{pipe_key}] {idx}/{len(todo)} ({rate:.2f} img/s, ETA {eta/60:.1f} min) last={rel}", flush=True)
            except Exception as e:
                print(f"  [ERR] {rel}: {e}", file=sys.stderr, flush=True)
                failed += 1

        del model
        gc.collect()
        if torch.backends.mps.is_available():
            torch.mps.empty_cache()

    total = time.time() - t_all
    print(f"\n=== HYBRID V2 COMPLETE in {total/60:.1f} min ===", flush=True)
    print(f"done={done}, reused={copied}, skipped={skipped}, failed={failed}, alpha_fixed={alpha_fixed}", flush=True)


if __name__ == "__main__":
    main()
