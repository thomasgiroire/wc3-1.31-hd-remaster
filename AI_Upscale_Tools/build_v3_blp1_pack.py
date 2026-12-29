#!/usr/bin/env python3
"""Build complete WC3 1.31.1 HD mod pack Custom_AI_HybridV3_Relief.

1. Reuses batch_png_to_blp1.encode_blp1_jpeg (pow2, mipmaps, raw BGRA JPEG,
   strict alpha recovery from extracted_blp).
2. Infers exact CASC nested remapping from existing Custom_AI_HybridV2 pack.
3. Converts all PNGs in upscaled_hybrid_v3_relief/ to BLP1 in Custom_AI_HybridV3_Relief/.
4. Copies all remaining .blp files identically from Custom_AI_HybridV2/ so the
   resulting pack is 100% complete and ready to deploy.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch_png_to_blp1 import encode_blp1_jpeg

_AI_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _AI_DIR.parent
DEFAULT_V3_PNG = _AI_DIR / "upscaled_hybrid_v3_relief"
DEFAULT_V2_BLP = _REPO_ROOT / "HD_Mods" / "Custom_AI_HybridV2"
DEFAULT_V3_BLP = _REPO_ROOT / "HD_Mods" / "Custom_AI_HybridV3_Relief"
DEFAULT_ORIG_BLP = _AI_DIR / "extracted_blp"


def build_index_from_v2(v2_root: Path) -> tuple[dict[tuple[str, str], list[str]], list[Path]]:
    """Scan Custom_AI_HybridV2 to map (top_folder_lower, filename_lower) -> [rel_posix]."""
    index: dict[tuple[str, str], list[str]] = defaultdict(list)
    all_v2_blps: list[Path] = []
    for p in sorted(v2_root.rglob("*.blp")):
        if not p.is_file():
            continue
        all_v2_blps.append(p)
        rel = p.relative_to(v2_root).as_posix()
        parts = rel.split("/")
        if len(parts) >= 2:
            index[(parts[0].lower(), parts[-1].lower())].append(rel)
    return index, all_v2_blps


def convert_one(task: tuple[Path, Path, Path, Path, list[str], int, bool]):
    src_png, v3_png_root, v3_blp_root, orig_blp_root, target_rels, quality, overwrite = task
    rel_blp = src_png.relative_to(v3_png_root).with_suffix(".blp")
    dst_paths = [v3_blp_root / Path(*t.split("/")) for t in target_rels]

    if not overwrite and all(p.exists() for p in dst_paths):
        return ("skip", str(rel_blp), 0, 0)

    orig_blp = orig_blp_root / rel_blp if orig_blp_root else None
    try:
        with Image.open(src_png) as img:
            blp_bytes, info = encode_blp1_jpeg(img, quality=quality, orig_blp=orig_blp)
        for dp in dst_paths:
            dp.parent.mkdir(parents=True, exist_ok=True)
            dp.write_bytes(blp_bytes)
        return ("ok", str(rel_blp), len(dst_paths), 1 if info["alpha_restored_from_orig"] else 0)
    except Exception as e:
        return ("err", f"{rel_blp}: {e}", 0, 0)


def copy_one(task: tuple[Path, Path, bool]):
    src_p, dst_p, overwrite = task
    if not overwrite and dst_p.exists():
        return ("skip", str(dst_p))
    try:
        dst_p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_p, dst_p)
        return ("ok", str(dst_p))
    except Exception as e:
        return ("err", f"{src_p}: {e}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Custom_AI_HybridV3_Relief BLP1 pack.")
    parser.add_argument("--v3-png", type=Path, default=DEFAULT_V3_PNG)
    parser.add_argument("--v2-blp", type=Path, default=DEFAULT_V2_BLP)
    parser.add_argument("--v3-blp", type=Path, default=DEFAULT_V3_BLP)
    parser.add_argument("--orig-blp", type=Path, default=DEFAULT_ORIG_BLP)
    parser.add_argument("--quality", type=int, default=88)
    parser.add_argument("--workers", type=int, default=max(4, (os.cpu_count() or 4) - 1))
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    t0 = time.time()
    print("[build_v3_blp1_pack] Scanning Custom_AI_HybridV2 for CASC paths...")
    casc_index, all_v2_blps = build_index_from_v2(args.v2_blp)
    print(f"[build_v3_blp1_pack] Found {len(all_v2_blps)} .blp files in V2 pack.")

    pngs = sorted(p for p in args.v3_png.rglob("*.png") if p.is_file())
    print(f"[build_v3_blp1_pack] Found {len(pngs)} V3 relief PNGs to convert.")

    args.v3_blp.mkdir(parents=True, exist_ok=True)
    orig_root = args.orig_blp if args.orig_blp.is_dir() else None

    convert_tasks = []
    covered_rels_lower: set[str] = set()
    for p in pngs:
        rel_blp = p.relative_to(args.v3_png).with_suffix(".blp")
        targets = casc_index.get((rel_blp.parts[0].lower(), rel_blp.name.lower()), [])
        if not targets:
            targets = [rel_blp.as_posix()]
        for t in targets:
            covered_rels_lower.add(t.lower())
        convert_tasks.append((p, args.v3_png, args.v3_blp, orig_root, targets, args.quality, args.overwrite))

    conv_ok = conv_skip = conv_err = blp_written = alpha_restored = 0
    errors: list[str] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for i, (st, info, written, restored) in enumerate(ex.map(convert_one, convert_tasks), 1):
            if st == "ok":
                conv_ok += 1
                blp_written += written
                alpha_restored += restored
            elif st == "skip":
                conv_skip += 1
            else:
                conv_err += 1
                errors.append(info)
            if i % 250 == 0 or i == len(convert_tasks):
                print(
                    f"[convert {i}/{len(convert_tasks)}] ok={conv_ok} skip={conv_skip} "
                    f"err={conv_err} blp_written={blp_written} ({time.time()-t0:.1f}s)",
                    flush=True,
                )

    copy_tasks = []
    for v2_p in all_v2_blps:
        rel = v2_p.relative_to(args.v2_blp).as_posix()
        if rel.lower() not in covered_rels_lower:
            copy_tasks.append((v2_p, args.v3_blp / Path(*rel.split("/")), args.overwrite))

    print(f"[build_v3_blp1_pack] Copying {len(copy_tasks)} unchanged .blp files from V2...")
    copy_ok = copy_skip = copy_err = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for i, (st, info) in enumerate(ex.map(copy_one, copy_tasks), 1):
            if st == "ok":
                copy_ok += 1
            elif st == "skip":
                copy_skip += 1
            else:
                copy_err += 1
                errors.append(info)
            if i % 1000 == 0 or i == len(copy_tasks):
                print(
                    f"[copy {i}/{len(copy_tasks)}] ok={copy_ok} skip={copy_skip} "
                    f"err={copy_err} ({time.time()-t0:.1f}s)",
                    flush=True,
                )

    elapsed = time.time() - t0
    report = {
        "v3_png_source": str(args.v3_png),
        "v2_blp_source": str(args.v2_blp),
        "v3_blp_dest": str(args.v3_blp),
        "quality": args.quality,
        "elapsed_sec": round(elapsed, 2),
        "png_converted_ok": conv_ok,
        "png_converted_skip": conv_skip,
        "png_converted_err": conv_err,
        "blp_written_from_v3": blp_written,
        "alpha_restored_from_orig": alpha_restored,
        "blp_copied_from_v2_ok": copy_ok,
        "blp_copied_from_v2_skip": copy_skip,
        "blp_copied_from_v2_err": copy_err,
        "total_pack_blp_expected": len(all_v2_blps),
        "errors": errors,
    }
    (args.v3_blp / "_convert_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"=== PACK COMPLETE in {elapsed:.1f}s ===")
    print(
        f"V3 BLPs written={blp_written}, V2 BLPs copied={copy_ok} (skip={copy_skip}), "
        f"errors={len(errors)}"
    )


if __name__ == "__main__":
    main()
