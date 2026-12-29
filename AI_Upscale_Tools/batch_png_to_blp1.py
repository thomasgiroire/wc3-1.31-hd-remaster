#!/usr/bin/env python3
"""Batch PNG -> BLP1 converter for Warcraft III 1.31.1 (with CASC path remapping).

Key features & fixes:
  1. Power-of-2 dimensions (resized with Lanczos only when non-pow2).
  2. Full mipmap chain (picture_subtype=1; Lanczos for RGB, Bilinear for Alpha).
  3. Un-inverted raw BGRA 4-channel JPEG encoding for BLP1 (default quality 88):
     - Pillow's CMYK JPEG encoder applies Adobe CMYK;I inversion (255 - x) and
       emits an Adobe APP14 marker. Warcraft III BLP1 expects raw un-inverted
       (B, G, R, A) channels with no APP14 marker, matching Blizzard's original
       BLP1 files bit-for-bit.
  4. Strict Alpha / Team Color preservation:
     - Because PIL.BlpImagePlugin discards alpha when decoding original BLP1
       JPEG (compression=0) textures during extraction, this script reads the
       matching original .blp from --orig-blp-dir, extracts its true un-inverted
       4th JPEG channel, upscales it smoothly (Bicubic) to match the upscaled
       PNG, and preserves the original flags and picture_type.
     - For original paletted BLP1 (compression=1, e.g. UI/icons), it uses the
       upscaled PNG's alpha channel with an automatic guard against all-zero
       alpha (forced to 255).
  5. Direct WC3 1.31.1 CASC nested path remapping via wc3_paths.txt so the
     output folder is immediately usable by HD_Mods\\Switch-HDMod.ps1.
  6. Safety check on _STATUS.json (refuses to run while status != "complete"
     or PNG count < totalFiles unless --force is passed).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import io
import json
import os
import shutil
import struct
import sys
import time
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageChops
from PIL.JpegImagePlugin import JpegImageFile

_AI_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _AI_DIR.parent
DEFAULT_SRC = _AI_DIR / "upscaled_hybrid_v2"
DEFAULT_DST = _REPO_ROOT / "HD_Mods" / "Custom_AI_HybridV2"
DEFAULT_ORIG_BLP = Path(r"d:\WC3_Work\AI_Upscale_Tools\extracted_blp")
DEFAULT_LISTFILE = Path(r"d:\WC3_Work\AI_Upscale_Tools\wc3_paths.txt")
DEFAULT_EXTRACT_ERRORS = Path(
    _AI_DIR / "upscaled_m1ultrasharp" / "_extract_errors.txt"
)


def next_pow2(n: int) -> int:
    if n <= 1:
        return 1
    return 1 << (n - 1).bit_length()


def ensure_pow2(img: Image.Image) -> Image.Image:
    w, h = img.size
    nw, nh = next_pow2(w), next_pow2(h)
    if (w, h) != (nw, nh):
        return img.resize((nw, nh), Image.Resampling.LANCZOS)
    return img


def generate_mipmaps(img: Image.Image) -> list[Image.Image]:
    """Generate full RGBA mipmap chain down to 1x1 (max 16 levels).

    Uses Lanczos for RGB clarity and Bilinear for Alpha to avoid ringing halos
    around binary cutouts and team-color masks.
    """
    rgba = img.convert("RGBA")
    rgb_base = rgba.convert("RGB")
    a_base = rgba.getchannel("A")

    mips = [rgba]
    w, h = rgba.size
    while (w > 1 or h > 1) and len(mips) < 16:
        w = max(1, w // 2)
        h = max(1, h // 2)
        rgb_m = rgb_base.resize((w, h), Image.Resampling.LANCZOS)
        a_m = a_base.resize((w, h), Image.Resampling.BILINEAR)
        r, g, b = rgb_m.split()
        mips.append(Image.merge("RGBA", (r, g, b, a_m)))
    return mips


def strip_app14(jpeg_bytes: bytes) -> bytes:
    """Strip Adobe APP14 marker (FF EE) right after SOI (FF D8) if present."""
    if len(jpeg_bytes) >= 6 and jpeg_bytes[0:2] == b"\xff\xd8" and jpeg_bytes[2:4] == b"\xff\xee":
        seg_len = struct.unpack(">H", jpeg_bytes[4:6])[0]
        end = 4 + seg_len
        if end <= len(jpeg_bytes):
            return jpeg_bytes[:2] + jpeg_bytes[end:]
    return jpeg_bytes


def encode_jpeg_bgra(img: Image.Image, quality: int) -> bytes:
    """Encode RGBA image into an un-inverted raw 4-channel (B, G, R, A) JPEG stream."""
    rgba = img.convert("RGBA")
    r, g, b, a = rgba.split()
    # Pillow's CMYK JPEG encoder inverts all channels (CMYK;I = 255 - x).
    # Pre-invert so the raw DCT samples stored in the BLP1 JPEG are exact (B, G, R, A).
    bgra_inv = ImageChops.invert(Image.merge("CMYK", (b, g, r, a)))
    buf = io.BytesIO()
    bgra_inv.save(buf, format="JPEG", quality=quality, subsampling=0)
    return strip_app14(buf.getvalue())


def extract_orig_blp_meta_and_alpha(
    orig_blp: Path,
) -> tuple[int, int, int, Image.Image | None] | None:
    """Read original Blizzard BLP1 header and true alpha channel (JPEG and paletted).

    Returns (comp, flags, picture_type, alpha_L_or_None) or None if unavailable.
    """
    if not orig_blp.is_file():
        return None
    data = orig_blp.read_bytes()
    if len(data) < 160 or data[:4] != b"BLP1":
        return None
    _magic, comp, flags, w, h, ptype, _psub = struct.unpack("<4sIIIIII", data[:28])
    offsets = struct.unpack("<16I", data[28:92])
    sizes = struct.unpack("<16I", data[92:156])

    if comp == 1:
        # Paletted BLP1: PIL.BlpImagePlugin ignores the trailing alpha array and reads
        # the 4th palette byte (always 0). Read the real alpha bytes directly here.
        npix = w * h
        mip0_off = offsets[0]
        mip0_len = sizes[0]
        extra = mip0_len - npix
        if ptype == 5 or extra <= 0 or flags == 0:
            return (comp, flags, ptype, Image.new("L", (w, h), 255))
        if extra >= npix:
            # 8-bit alpha array directly following the palette indices
            alpha_bytes = data[mip0_off + npix : mip0_off + 2 * npix]
            if len(alpha_bytes) == npix:
                return (comp, flags, ptype, Image.frombytes("L", (w, h), alpha_bytes))
            return None
        if extra >= (npix + 1) // 2:
            # 4-bit packed alpha (low nibble then high nibble, scaled * 17)
            raw = data[mip0_off + npix : mip0_off + npix + (npix + 1) // 2]
            out = bytearray(len(raw) * 2)
            for i, b in enumerate(raw):
                out[2 * i] = (b & 0x0F) * 17
                out[2 * i + 1] = ((b >> 4) & 0x0F) * 17
            return (comp, flags, ptype, Image.frombytes("L", (w, h), bytes(out[:npix])))
        if extra >= (npix + 7) // 8:
            # 1-bit packed alpha (LSB-first)
            raw = data[mip0_off + npix : mip0_off + npix + (npix + 7) // 8]
            out = bytearray(len(raw) * 8)
            for i, b in enumerate(raw):
                base = i * 8
                for bit in range(8):
                    out[base + bit] = 255 if (b >> bit) & 1 else 0
            return (comp, flags, ptype, Image.frombytes("L", (w, h), bytes(out[:npix])))
        return None

    if comp != 0:
        return None

    jhs = struct.unpack("<I", data[156:160])[0]
    jraw = data[160 : 160 + jhs] + data[offsets[0] : offsets[0] + sizes[0]]
    jf = JpegImageFile(io.BytesIO(jraw))
    # Force raw un-inverted CMYK decode so channel K is the exact BLP1 alpha byte.
    jf.tile = [jf.tile[0]._replace(args=("CMYK", ""))]
    jf.load()
    alpha = jf.getchannel("K").copy()
    return (comp, flags, ptype, alpha)


def encode_blp1_jpeg(
    img: Image.Image,
    quality: int = 88,
    orig_blp: Path | None = None,
) -> tuple[bytes, dict[str, bool]]:
    """Convert a PIL image to a WC3 1.31.1 BLP1 JPEG with mipmaps and preserved alpha."""
    rgba = ensure_pow2(img.convert("RGBA"))
    w, h = rgba.size
    info = {"alpha_restored_from_orig": False, "alpha_zero_fixed": False}

    r, g, b, png_a = rgba.split()
    meta = extract_orig_blp_meta_and_alpha(orig_blp) if orig_blp else None

    if meta is not None and meta[3] is not None:
        # Original was BLP1 JPEG (comp=0) or paletted (comp=1): restore true original alpha / Team Color channel.
        _comp, orig_flags, orig_ptype, orig_a = meta
        orig_min, _orig_max = orig_a.getextrema()
        if orig_min < 255:
            if orig_a.size != (w, h):
                final_a = orig_a.resize((w, h), Image.Resampling.BICUBIC)
            else:
                final_a = orig_a
            info["alpha_restored_from_orig"] = True
        else:
            final_a = Image.new("L", (w, h), 255)
        flags = orig_flags
        picture_type = orig_ptype
    else:
        # Original was paletted BLP1 (comp=1) or unavailable: use PNG alpha with guard.
        amin, amax = png_a.getextrema()
        if amax == 0:
            final_a = Image.new("L", (w, h), 255)
            has_alpha = False
            info["alpha_zero_fixed"] = True
        else:
            final_a = png_a
            has_alpha = amin < 255
        if meta is not None:
            _comp, orig_flags, orig_ptype, _ = meta
            flags = 8 if has_alpha else orig_flags
            picture_type = 4 if has_alpha else (5 if orig_ptype == 5 else 4)
        else:
            flags = 8 if has_alpha else 0
            picture_type = 4 if has_alpha else 5

    rgba_final = Image.merge("RGBA", (r, g, b, final_a))
    mips = generate_mipmaps(rgba_final)
    jpeg_chunks = [encode_jpeg_bgra(m, quality) for m in mips]

    header_size = 0
    fixed_size = 28 + 64 + 64 + 4 + header_size
    offsets = [0] * 16
    sizes = [0] * 16

    cursor = fixed_size
    for i, chunk in enumerate(jpeg_chunks):
        offsets[i] = cursor
        sizes[i] = len(chunk)
        cursor += len(chunk)

    picture_subtype = 1  # Mipmaps enabled

    out = bytearray()
    out += struct.pack("<4sIIIIII", b"BLP1", 0, flags, w, h, picture_type, picture_subtype)
    out += struct.pack("<16I", *offsets)
    out += struct.pack("<16I", *sizes)
    out += struct.pack("<I", header_size)
    for chunk in jpeg_chunks:
        out += chunk

    return bytes(out), info


def build_casc_index(listfile: Path) -> dict[tuple[str, str], list[str]]:
    """Build (top_folder_lower, filename_lower) -> [exact war3.w3mod relative paths]."""
    index: dict[tuple[str, str], list[str]] = defaultdict(list)
    seen: set[str] = set()
    with listfile.open("r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if not line.lower().startswith("war3.w3mod:"):
                continue
            rel = line[len("war3.w3mod:") :].lstrip("/\\")
            if not rel or ":" in rel or not rel.lower().endswith(".blp"):
                continue
            norm = rel.replace("\\", "/")
            low = norm.lower()
            if low in seen:
                continue
            seen.add(low)
            parts = norm.split("/")
            top = parts[0].lower()
            name = parts[-1].lower()
            index[(top, name)].append(norm)
    return index


def load_known_extract_errors(path: Path | None) -> set[str]:
    if not path or not path.is_file():
        return set()
    known: set[str] = set()
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        rel = line.split(":", 1)[0].strip().replace("\\", "/").lower()
        if rel.endswith(".png"):
            rel = rel[:-4] + ".blp"
        known.add(rel)
    return known


def read_status_file(src: Path, force: bool) -> tuple[str | None, int]:
    status_file = src / "_STATUS.json"
    if not status_file.is_file():
        return None, 0
    try:
        data = json.loads(status_file.read_text(encoding="utf-8"))
    except Exception as e:
        if not force:
            print(f"ERROR: Could not parse {status_file}: {e}", file=sys.stderr)
            sys.exit(2)
        return None, 0

    status = str(data.get("status", "")).lower()
    expected = int(data.get("totalFiles", 0) or 0)
    print(f"[status] {status_file}: status={status!r}, totalFiles={expected}")
    if status != "complete":
        if not force:
            print(
                f"ABORT: Batch is not complete yet (status={status!r}). "
                "Wait until status=='complete' or pass --force.",
                file=sys.stderr,
            )
            sys.exit(2)
        print("WARNING: Proceeding despite non-complete _STATUS.json (--force enabled).")
    return status, expected


def verify_png_count(expected: int, png_count: int, force: bool) -> None:
    if expected > 0 and png_count < expected:
        if not force:
            print(
                f"ABORT: Expected {expected} PNGs per _STATUS.json, but found only {png_count}. "
                "Wait until all PNGs are flushed or pass --force.",
                file=sys.stderr,
            )
            sys.exit(2)
        print(f"WARNING: Only {png_count}/{expected} PNGs found (--force enabled).")


def convert_one(
    task: tuple[
        Path,
        Path,
        Path,
        Path | None,
        Path | None,
        list[str],
        int,
        bool,
    ]
) -> tuple[str, str, dict[str, int]]:
    src, src_root, dst_root, mirror_root, orig_blp_root, target_rels, quality, overwrite = task
    rel_blp = src.relative_to(src_root).with_suffix(".blp")

    dst_paths = [dst_root / Path(*t.split("/")) for t in target_rels]
    mirror_paths = [mirror_root / Path(*t.split("/")) for t in target_rels] if mirror_root else []

    if not overwrite and all(p.exists() for p in dst_paths) and all(p.exists() for p in mirror_paths):
        return ("skip", str(rel_blp), {"written": 0, "restored": 0, "zero_fixed": 0})

    orig_blp = (orig_blp_root / rel_blp) if orig_blp_root else None
    try:
        with Image.open(src) as img:
            blp_bytes, info = encode_blp1_jpeg(img, quality=quality, orig_blp=orig_blp)
        written = 0
        for p in dst_paths:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(blp_bytes)
            written += 1
        for mp in mirror_paths:
            mp.parent.mkdir(parents=True, exist_ok=True)
            mp.write_bytes(blp_bytes)
        return (
            "ok",
            str(rel_blp),
            {
                "written": written,
                "restored": 1 if info["alpha_restored_from_orig"] else 0,
                "zero_fixed": 1 if info["alpha_zero_fixed"] else 0,
            },
        )
    except Exception as e:
        return ("err", f"{rel_blp}: {e}", {"written": 0, "restored": 0, "zero_fixed": 0})


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Batch PNG -> BLP1 converter for WC3 1.31.1 with alpha recovery & CASC remapping."
    )
    parser.add_argument("--src", type=Path, default=DEFAULT_SRC, help="Input upscaled PNG folder")
    parser.add_argument("--dst", type=Path, default=DEFAULT_DST, help="Output BLP1 mod folder")
    parser.add_argument(
        "--mirror-dst",
        type=Path,
        default=None,
        help="Optional second mirror output folder (e.g. NAS HD_Mods\\Custom_AI_HybridV2)",
    )
    parser.add_argument(
        "--orig-blp-dir",
        type=Path,
        default=DEFAULT_ORIG_BLP,
        help="Original extracted Blizzard .blp folder for restoring BLP1 JPEG alpha/Team Color",
    )
    parser.add_argument(
        "--listfile",
        type=Path,
        default=DEFAULT_LISTFILE,
        help="WC3 CASC listfile (wc3_paths.txt) for direct nested path remapping",
    )
    parser.add_argument(
        "--no-remap",
        action="store_true",
        help="Keep flat input relative paths instead of remapping to WC3 CASC paths",
    )
    parser.add_argument(
        "--extract-errors",
        type=Path,
        default=DEFAULT_EXTRACT_ERRORS,
        help="Path to _extract_errors.txt listing known macOS extraction skips",
    )
    parser.add_argument("--quality", type=int, default=88, help="JPEG quality 1-100 (default: 88)")
    parser.add_argument("--workers", type=int, default=max(2, (os.cpu_count() or 4) - 1))
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--force", action="store_true", help="Ignore incomplete _STATUS.json")
    parser.add_argument(
        "--only-paletted",
        action="store_true",
        help="Reconvert only textures whose original Blizzard BLP1 is paletted (comp == 1)",
    )
    parser.add_argument("--limit", type=int, default=0, help="Optional limit for test runs")
    args = parser.parse_args()

    if not args.src.exists():
        print(f"ERROR: Source directory not found: {args.src}", file=sys.stderr)
        sys.exit(1)

    expected_total = 0
    if args.limit == 0:
        _, expected_total = read_status_file(args.src, args.force)

    sources = sorted(p for p in args.src.rglob("*.png") if p.is_file())
    if args.limit == 0:
        verify_png_count(expected_total, len(sources), args.force)
    else:
        sources = sources[: args.limit]

    casc_index: dict[tuple[str, str], list[str]] | None = None
    if not args.no_remap:
        if not args.listfile.is_file():
            print(f"ERROR: Listfile not found: {args.listfile}", file=sys.stderr)
            sys.exit(1)
        casc_index = build_casc_index(args.listfile)
        print(
            f"[batch_png_to_blp1] Loaded CASC listfile: "
            f"{sum(len(v) for v in casc_index.values())} unique war3.w3mod .blp paths"
        )

    orig_blp_root = args.orig_blp_dir if (args.orig_blp_dir and args.orig_blp_dir.is_dir()) else None
    if orig_blp_root is None:
        print("WARNING: --orig-blp-dir not found; BLP1 JPEG alpha recovery disabled!", file=sys.stderr)

    args.dst.mkdir(parents=True, exist_ok=True)
    if args.mirror_dst:
        args.mirror_dst.mkdir(parents=True, exist_ok=True)

    tasks = []
    unmatched: list[str] = []
    multi_mapped = 0
    skipped_non_paletted = 0
    for p in sources:
        rel_blp = p.relative_to(args.src).with_suffix(".blp")
        if args.only_paletted:
            if orig_blp_root is None:
                print("ERROR: --only-paletted requires --orig-blp-dir", file=sys.stderr)
                sys.exit(1)
            orig_p = orig_blp_root / rel_blp
            if not orig_p.is_file():
                skipped_non_paletted += 1
                continue
            with orig_p.open("rb") as f:
                hdr = f.read(8)
            if len(hdr) < 8 or hdr[:4] != b"BLP1" or struct.unpack("<I", hdr[4:8])[0] != 1:
                skipped_non_paletted += 1
                continue
        if casc_index is not None and len(rel_blp.parts) >= 2:
            targets = casc_index.get((rel_blp.parts[0].lower(), rel_blp.name.lower()), [])
            if not targets:
                unmatched.append(str(rel_blp))
                targets = [rel_blp.as_posix()]
            elif len(targets) > 1:
                multi_mapped += 1
        else:
            targets = [rel_blp.as_posix()]
        tasks.append(
            (p, args.src, args.dst, args.mirror_dst, orig_blp_root, targets, args.quality, args.overwrite)
        )

    total = len(tasks)
    if args.only_paletted:
        print(f"[batch_png_to_blp1] --only-paletted filter: kept {total}, skipped {skipped_non_paletted}")
    print(f"[batch_png_to_blp1] Source:   {args.src} ({total} PNGs)")
    print(f"[batch_png_to_blp1] Dest:     {args.dst}")
    if args.mirror_dst:
        print(f"[batch_png_to_blp1] Mirror:   {args.mirror_dst}")
    print(f"[batch_png_to_blp1] Orig BLP: {orig_blp_root}")
    print(f"[batch_png_to_blp1] Quality:  {args.quality}, Workers: {args.workers}, Remap: {not args.no_remap}")

    done = skipped = failed = total_written = total_restored = total_zero_fixed = 0
    errors: list[str] = []
    t0 = time.time()

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for i, (status, info, counts) in enumerate(ex.map(convert_one, tasks), 1):
            if status == "ok":
                done += 1
                total_written += counts["written"]
                total_restored += counts["restored"]
                total_zero_fixed += counts["zero_fixed"]
            elif status == "skip":
                skipped += 1
            else:
                failed += 1
                errors.append(info)
            if i % 250 == 0 or i == total:
                elapsed = time.time() - t0
                rate = i / max(elapsed, 0.001)
                print(
                    f"[{i}/{total}] ok={done} skip={skipped} err={failed} "
                    f"written={total_written} alpha_restored={total_restored} "
                    f"({rate:.1f} img/s, {elapsed:.1f}s)",
                    flush=True,
                )

    elapsed = time.time() - t0
    print(f"\n=== CONVERSION COMPLETE in {elapsed:.1f}s ===")
    print(
        f"ok={done}, skip={skipped}, err={failed}, written_blp={total_written}, "
        f"multi_mapped={multi_mapped}, unmatched={len(unmatched)}, "
        f"alpha_restored={total_restored}, alpha_zero_fixed={total_zero_fixed}"
    )

    # Cross-check against extracted_blp and known _extract_errors.txt (when running full batch)
    unexpected_missing: list[str] = []
    known_skipped_count = 0
    if args.limit == 0 and orig_blp_root is not None:
        known_errors = load_known_extract_errors(args.extract_errors)
        png_rels = {
            p.relative_to(args.src).with_suffix(".blp").as_posix().lower() for p in sources
        }
        for orig in sorted(orig_blp_root.rglob("*.blp")):
            rel_low = orig.relative_to(orig_blp_root).as_posix().lower()
            if rel_low not in png_rels:
                if rel_low in known_errors:
                    known_skipped_count += 1
                else:
                    unexpected_missing.append(rel_low)
        print(
            f"Coverage vs extracted_blp: known_mac_skips={known_skipped_count}, "
            f"unexpected_missing={len(unexpected_missing)}"
        )

    report = {
        "source": str(args.src),
        "dest": str(args.dst),
        "mirror_dest": str(args.mirror_dst) if args.mirror_dst else None,
        "quality": args.quality,
        "remapped": not args.no_remap,
        "elapsed_sec": round(elapsed, 1),
        "png_total": total,
        "ok": done,
        "skipped": skipped,
        "failed": failed,
        "written_blp": total_written,
        "multi_mapped": multi_mapped,
        "unmatched": unmatched,
        "alpha_restored_from_orig": total_restored,
        "alpha_zero_fixed": total_zero_fixed,
        "known_mac_extract_skips": known_skipped_count,
        "unexpected_missing": unexpected_missing,
        "errors": errors,
    }
    report_path = args.dst / "_convert_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Report written to: {report_path}")

    if errors:
        err_log = args.dst / "_convert_errors.txt"
        err_log.write_text("\n".join(errors), encoding="utf-8")
        print(f"Errors logged to: {err_log}")
    if unexpected_missing:
        miss_log = args.dst / "_unexpected_missing.txt"
        miss_log.write_text("\n".join(unexpected_missing), encoding="utf-8")
        print(f"Unexpected missing files logged to: {miss_log}")


if __name__ == "__main__":
    main()
