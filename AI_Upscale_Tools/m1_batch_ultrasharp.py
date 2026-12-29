#!/usr/bin/env python3
"""Batch upscaler using 4x-UltraSharp (m1ultrasharp) on Mac M1 (MPS).

Processes images using local staging storage for fast I/O, preserves RGBA alpha
channels, and publishes finished PNGs to the shared NAS working folder.
"""

import argparse
import os
import shutil
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from spandrel import ModelLoader

WORK_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_IN_DIR = WORK_ROOT / "queue" / "in"
DEFAULT_OUT_DIR = WORK_ROOT / "AI_Upscale_Tools" / "review" / "pairs"
DEFAULT_STAGING_DIR = Path.home() / "wc3_m1_staging"
DEFAULT_WEIGHTS = Path.home() / "wc3_m1_venv" / "weights" / "4x-UltraSharp.pth"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tga"}


def upscale_image(model, device, src_path: Path, outscale: int = 4) -> np.ndarray:
    img = cv2.imread(str(src_path), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError(f"Could not read image: {src_path}")

    has_alpha = img.ndim == 3 and img.shape[2] == 4
    bgr = img[:, :, :3] if img.ndim == 3 else cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    h, w = bgr.shape[:2]
    out_w, out_h = int(w * outscale), int(h * outscale)

    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    tensor = torch.from_numpy(rgb).permute(2, 0, 1).unsqueeze(0).to(device)
    with torch.no_grad():
        out = model(tensor).squeeze(0).permute(1, 2, 0).clamp(0, 1).cpu().numpy()

    out_bgr = cv2.cvtColor((out * 255.0).round().astype(np.uint8), cv2.COLOR_RGB2BGR)
    if out_bgr.shape[1] != out_w or out_bgr.shape[0] != out_h:
        out_bgr = cv2.resize(out_bgr, (out_w, out_h), interpolation=cv2.INTER_LANCZOS4)

    if has_alpha:
        out_alpha = cv2.resize(img[:, :, 3], (out_w, out_h), interpolation=cv2.INTER_CUBIC)
        return np.dstack([out_bgr, out_alpha])
    return out_bgr


def main():
    parser = argparse.ArgumentParser(description="Batch upscale textures with m1ultrasharp (4x-UltraSharp).")
    parser.add_argument("--in-dir", type=Path, default=DEFAULT_IN_DIR, help="Source folder of images (default: queue/in)")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="NAS destination folder (default: review/pairs)")
    parser.add_argument("--staging-dir", type=Path, default=DEFAULT_STAGING_DIR, help="Local staging folder (default: ~/wc3_m1_staging)")
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS, help="Path to 4x-UltraSharp.pth")
    parser.add_argument("--outscale", type=int, default=4, help="Upscale factor (default: 4)")
    parser.add_argument("--suffix", default="_m1ultrasharp", help="Output filename suffix (default: _m1ultrasharp)")
    parser.add_argument("--overwrite", action="store_true", help="Reprocess even if destination already exists")
    parser.add_argument("--recursive", action="store_true", help="Scan subfolders of --in-dir and preserve relative paths")
    args = parser.parse_args()

    if not args.weights.exists():
        print(f"ERROR: Weights not found: {args.weights}", file=sys.stderr)
        sys.exit(1)
    if not args.in_dir.exists():
        print(f"ERROR: Input directory not found: {args.in_dir}", file=sys.stderr)
        sys.exit(1)

    args.staging_dir.mkdir(parents=True, exist_ok=True)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    pattern = "**/*" if args.recursive else "*"
    sources = sorted(
        p for p in args.in_dir.glob(pattern)
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS
    )
    if not sources:
        print(f"No images found in {args.in_dir}")
        return

    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    print(f"[m1ultrasharp] Device: {device}")
    print(f"[m1ultrasharp] Weights: {args.weights}")
    print(f"[m1ultrasharp] Input:   {args.in_dir} ({len(sources)} files)")
    print(f"[m1ultrasharp] Staging: {args.staging_dir}")
    print(f"[m1ultrasharp] Publish: {args.out_dir}")

    loader = ModelLoader(device=device)
    model = loader.load_from_file(str(args.weights))
    model.eval()

    done = skipped = failed = 0
    t0 = time.time()

    for idx, src in enumerate(sources, 1):
        rel = src.relative_to(args.in_dir)
        base_name = src.stem.replace("_orig", "")
        out_name = f"{base_name}{args.suffix}.png"
        stage_path = args.staging_dir / rel.parent / out_name
        dst_path = args.out_dir / rel.parent / out_name

        if dst_path.exists() and not args.overwrite:
            print(f"[{idx}/{len(sources)}] SKIP (exists): {dst_path.name}")
            skipped += 1
            continue

        try:
            t_img = time.time()
            out_img = upscale_image(model, device, src, outscale=args.outscale)
            stage_path.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(stage_path), out_img)

            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(stage_path, dst_path)

            dt = time.time() - t_img
            h, w = out_img.shape[:2]
            print(f"[{idx}/{len(sources)}] OK {src.name} -> {dst_path.name} ({w}x{h}, {dt:.2f}s)")
            done += 1
        except Exception as e:
            print(f"[{idx}/{len(sources)}] ERROR {src.name}: {e}", file=sys.stderr)
            failed += 1

    total = time.time() - t0
    print(f"\nBatch finished in {total:.1f}s — done={done}, skipped={skipped}, failed={failed}")


if __name__ == "__main__":
    main()
