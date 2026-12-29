#!/usr/bin/env python3
"""Global BLP -> PNG extractor preserving Warcraft III relative paths.

Reads .blp files from AI_Upscale_Tools/extracted_blp/ on the NAS and writes
decoded RGBA/RGB PNGs to a local staging folder (default: ~/wc3_m1_staging/extracted_png)
so m1_batch_ultrasharp.py --recursive can upscale them cleanly and preserve paths
for reconversion back to BLP1 / war3.w3mod/.
"""

import argparse
import sys
import time
from pathlib import Path
from PIL import Image, BlpImagePlugin  # noqa: F401 (registers BLP plugin)

DEFAULT_SRC = Path(__file__).resolve().parent / "extracted_blp"
DEFAULT_DST = Path.home() / "wc3_m1_staging" / "extracted_png"


def main():
    parser = argparse.ArgumentParser(description="Extract WC3 .blp files to .png preserving relative paths.")
    parser.add_argument("--src", type=Path, default=DEFAULT_SRC, help="Source extracted_blp folder")
    parser.add_argument("--dst", type=Path, default=DEFAULT_DST, help="Local destination folder for PNGs")
    parser.add_argument("--categories", nargs="*", help="Optional subfolder names (e.g. units buildings terrainart)")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing PNGs")
    parser.add_argument("--limit", type=int, default=0, help="Optional max number of files to process (0 = all)")
    args = parser.parse_args()

    if not args.src.exists():
        print(f"ERROR: Source directory not found: {args.src}", file=sys.stderr)
        sys.exit(1)

    args.dst.mkdir(parents=True, exist_ok=True)

    if args.categories:
        roots = [args.src / c for c in args.categories if (args.src / c).is_dir()]
    else:
        roots = [args.src]

    files = []
    for r in roots:
        files.extend(p for p in r.rglob("*") if p.is_file() and p.suffix.lower() == ".blp")
    files.sort()

    if args.limit > 0:
        files = files[: args.limit]

    print(f"[BLP->PNG] Source: {args.src}")
    print(f"[BLP->PNG] Dest:   {args.dst}")
    print(f"[BLP->PNG] Files:  {len(files)}")

    ok = skipped = failed = 0
    errors = []
    t0 = time.time()

    for idx, src in enumerate(files, 1):
        rel = src.relative_to(args.src).with_suffix(".png")
        dst = args.dst / rel
        if dst.exists() and not args.overwrite:
            skipped += 1
            continue
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            with Image.open(src) as im:
                im.load()
                if im.mode not in ("RGB", "RGBA"):
                    im = im.convert("RGBA")
                im.save(dst, "PNG")
            ok += 1
            if ok % 250 == 0 or idx == len(files):
                print(f"[{idx}/{len(files)}] ok={ok} skipped={skipped} failed={failed}", flush=True)
        except Exception as e:
            failed += 1
            errors.append(f"{rel}: {e}")

    dt = time.time() - t0
    print(f"\nDone in {dt:.1f}s — ok={ok}, skipped={skipped}, failed={failed}")
    if errors:
        err_log = args.dst / "_extract_errors.txt"
        err_log.write_text("\n".join(errors), encoding="utf-8")
        print(f"Error log written to {err_log} ({len(errors)} files)")


if __name__ == "__main__":
    main()
