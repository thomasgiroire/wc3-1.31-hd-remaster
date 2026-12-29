#!/usr/bin/env python3
"""V3 Cavity / Fake Normal relief filter on Mac M1 MPS.

Applies directional Sobel relief + multi-scale Gaussian cavity on luminance
(strictly preserving the original alpha channel) to relevant WC3 HD textures
from upscaled_hybrid_v2/ and writes to upscaled_hybrid_v3_relief/.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import time
from pathlib import Path

os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

_AI_DIR = Path(__file__).resolve().parent
DEFAULT_SRC = _AI_DIR / "upscaled_hybrid_v2"
DEFAULT_DST = _AI_DIR / "upscaled_hybrid_v3_relief"

TARGET_FOLDERS = ("buildings", "units", "doodads", "terrainart", "environment", "textures")

PRESETS = {
    "soft": (0.18, 0.28),
    "med": (0.32, 0.48),
}

UI_PREFIXES = (
    "btn",
    "disbtn",
    "pasbtn",
    "dispasbtn",
    "atbtn",
    "battlenet",
    "bnet",
    "loadingscreen",
    "campaignscreen",
    "12plus",
    "esrb",
    "cursor",
    "tooltip",
    "minimap",
)

FX_PATTERNS = re.compile(
    r"(glow|flare|spark|particle|shockwave|firering|aurarune|demon_rune|"
    r"rune\d|cloud|dust|smoke|splash|ribbon|lens|halo|flash|lightningball|"
    r"bluewaves|bubble|beam|bolt|laser|caustic|wisp|nova|trail|star2|blue_star|red_star)",
    re.IGNORECASE,
)


def should_ignore(rel: Path) -> str | None:
    """Return ignore reason if texture is UI/BTN/loading or additive particle/glow."""
    stem = rel.stem.lower()
    if stem.startswith(UI_PREFIXES) or "loading" in stem or "progress-bar" in stem:
        return "ui_or_loading"
    if FX_PATTERNS.search(stem):
        return "additive_fx_or_glow"
    return None


def make_gaussian_kernel1d(sigma: float, device: torch.device) -> torch.Tensor:
    radius = max(1, int(round(3.0 * sigma)))
    x = torch.arange(-radius, radius + 1, dtype=torch.float32, device=device)
    k = torch.exp(-(x ** 2) / (2.0 * sigma * sigma))
    k /= k.sum()
    return k


def gaussian_blur_2d(img: torch.Tensor, sigma: float, kernel1d: torch.Tensor) -> torch.Tensor:
    """Separable 2D Gaussian blur on (1, 1, H, W) tensor with reflect padding."""
    r = kernel1d.numel() // 2
    kx = kernel1d.view(1, 1, 1, -1)
    ky = kernel1d.view(1, 1, -1, 1)
    padded = F.pad(img, (r, r, 0, 0), mode="reflect")
    blurred_x = F.conv2d(padded, kx)
    padded_y = F.pad(blurred_x, (0, 0, r, r), mode="reflect")
    return F.conv2d(padded_y, ky)


class CavityReliefMPS:
    def __init__(self, normal_strength: float, cavity_strength: float, device: torch.device):
        self.normal_strength = normal_strength
        self.cavity_strength = cavity_strength
        self.device = device

        # Normalized 3x3 Sobel kernels (divide by 8.0)
        sx = torch.tensor(
            [[-1.0, 0.0, 1.0], [-2.0, 0.0, 2.0], [-1.0, 0.0, 1.0]],
            dtype=torch.float32,
            device=device,
        ) / 8.0
        sy = torch.tensor(
            [[-1.0, -2.0, -1.0], [0.0, 0.0, 0.0], [1.0, 2.0, 1.0]],
            dtype=torch.float32,
            device=device,
        ) / 8.0
        self.sobel_x = sx.view(1, 1, 3, 3)
        self.sobel_y = sy.view(1, 1, 3, 3)

        # Top-left overhead light direction (normalized)
        lx, ly = -0.5, -0.8660254
        self.lx = lx
        self.ly = ly

        # Multi-scale Gaussian kernels
        self.scales = [
            (2.0, 0.45, make_gaussian_kernel1d(2.0, device)),
            (6.0, 0.35, make_gaussian_kernel1d(6.0, device)),
            (14.0, 0.20, make_gaussian_kernel1d(14.0, device)),
        ]

    @torch.no_grad()
    def apply(self, rgb_u8: np.ndarray) -> np.ndarray:
        rgb = torch.from_numpy(rgb_u8).to(self.device, dtype=torch.float32) / 255.0
        # rgb: (H, W, 3) -> lum: (1, 1, H, W)
        lum = (0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]).unsqueeze(0).unsqueeze(0)

        # Directional Sobel fake normal
        lum_pad = F.pad(lum, (1, 1, 1, 1), mode="reflect")
        gx = F.conv2d(lum_pad, self.sobel_x)
        gy = F.conv2d(lum_pad, self.sobel_y)
        relief = torch.tanh((gx * self.lx + gy * self.ly) * 4.0)

        # Multi-scale Gaussian cavity
        cavity = torch.zeros_like(lum)
        for sigma, weight, k1d in self.scales:
            blurred = gaussian_blur_2d(lum, sigma, k1d)
            cavity = cavity + weight * (lum - blurred)
        cavity = torch.tanh(cavity * 5.0)

        delta = (self.normal_strength * relief + self.cavity_strength * cavity).squeeze(0).squeeze(0).unsqueeze(-1)
        out_rgb = torch.clamp(rgb * (1.0 + delta), 0.0, 1.0)
        return (out_rgb * 255.0 + 0.5).to(torch.uint8).cpu().numpy()


def load_image(path: Path) -> tuple[np.ndarray, np.ndarray | None]:
    with Image.open(path) as img:
        if img.mode == "RGBA":
            arr = np.asarray(img, dtype=np.uint8)
            return arr[..., :3].copy(), arr[..., 3].copy()
        if "A" in img.getbands():
            rgba = img.convert("RGBA")
            arr = np.asarray(rgba, dtype=np.uint8)
            return arr[..., :3].copy(), arr[..., 3].copy()
        rgb = img.convert("RGB")
        return np.asarray(rgb, dtype=np.uint8).copy(), None


def save_image(dst: Path, rgb_u8: np.ndarray, alpha_u8: np.ndarray | None) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if alpha_u8 is not None:
        rgba = np.dstack((rgb_u8, alpha_u8))
        Image.fromarray(rgba, mode="RGBA").save(dst, format="PNG", compress_level=4)
    else:
        Image.fromarray(rgb_u8, mode="RGB").save(dst, format="PNG", compress_level=4)


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply V3 Cavity/Fake Normal relief filter on M1 MPS.")
    parser.add_argument("--src", type=Path, default=DEFAULT_SRC)
    parser.add_argument("--dst", type=Path, default=DEFAULT_DST)
    parser.add_argument("--preset", choices=list(PRESETS.keys()), default="soft")
    parser.add_argument("--normal-strength", type=float, default=None)
    parser.add_argument("--cavity-strength", type=float, default=None)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()

    ns, cs = PRESETS[args.preset]
    if args.normal_strength is not None:
        ns = args.normal_strength
    if args.cavity_strength is not None:
        cs = args.cavity_strength

    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    print(f"[v3_cavity_relief] Device: {device}, preset={args.preset} (normal={ns}, cavity={cs})")

    to_process: list[tuple[Path, Path]] = []
    ignored: list[dict[str, str]] = []

    for folder in TARGET_FOLDERS:
        fdir = args.src / folder
        if not fdir.is_dir():
            continue
        for p in sorted(fdir.rglob("*.png")):
            if not p.is_file():
                continue
            rel = p.relative_to(args.src)
            reason = should_ignore(rel)
            if reason:
                ignored.append({"path": rel.as_posix(), "reason": reason})
            else:
                to_process.append((p, args.dst / rel))

    print(f"[v3_cavity_relief] Found {len(to_process)} to process, {len(ignored)} ignored.")
    args.dst.mkdir(parents=True, exist_ok=True)

    filt = CavityReliefMPS(ns, cs, device)
    t0 = time.time()
    processed = 0
    skipped_existing = 0
    errors: list[str] = []
    widths: list[int] = []
    heights: list[int] = []

    def _read_job(item: tuple[Path, Path]):
        src_p, dst_p = item
        if not args.overwrite and dst_p.exists():
            return ("skip", src_p, dst_p, None, None, None)
        try:
            rgb, alpha = load_image(src_p)
            return ("ok", src_p, dst_p, rgb, alpha, None)
        except Exception as e:
            return ("err", src_p, dst_p, None, None, str(e))

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as read_ex, \
         concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as write_ex:
        write_futures = []
        for idx, res in enumerate(read_ex.map(_read_job, to_process), 1):
            status, src_p, dst_p, rgb, alpha, err = res
            if status == "skip":
                skipped_existing += 1
                continue
            if status == "err":
                errors.append(f"{src_p.relative_to(args.src)}: {err}")
                continue
            try:
                h, w = rgb.shape[:2]
                widths.append(w)
                heights.append(h)
                out_rgb = filt.apply(rgb)
                write_futures.append(write_ex.submit(save_image, dst_p, out_rgb, alpha))
                processed += 1
            except Exception as e:
                errors.append(f"{src_p.relative_to(args.src)}: {e}")

            if idx % 200 == 0 or idx == len(to_process):
                # Drain completed writes periodically to bound memory
                for wf in write_futures:
                    wf.result()
                write_futures.clear()
                elapsed = time.time() - t0
                print(
                    f"[{idx}/{len(to_process)}] processed={processed} skip={skipped_existing} "
                    f"err={len(errors)} ({elapsed:.1f}s)",
                    flush=True,
                )

        for wf in write_futures:
            wf.result()

    elapsed = time.time() - t0
    avg_w = round(sum(widths) / len(widths), 1) if widths else 0.0
    avg_h = round(sum(heights) / len(heights), 1) if heights else 0.0

    report = {
        "preset": args.preset,
        "normal_strength": ns,
        "cavity_strength": cs,
        "device": str(device),
        "target_folders": list(TARGET_FOLDERS),
        "processed": processed,
        "skipped_existing": skipped_existing,
        "ignored": len(ignored),
        "errors_count": len(errors),
        "avg_resolution": {"width": avg_w, "height": avg_h},
        "elapsed_sec": round(elapsed, 2),
        "errors": errors,
        "ignored_files_sample": ignored[:50],
    }
    report_path = args.dst / "_v3_relief_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"=== V3 RELIEF COMPLETE in {elapsed:.1f}s ===")
    print(f"processed={processed}, ignored={len(ignored)}, errors={len(errors)}, avg_res={avg_w}x{avg_h}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
