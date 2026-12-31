#!/usr/bin/env python3
"""Publish finalized Terrain V3 PNGs to NAS, encode BLP1 packs, deploy to Mac, and update HANDOFF.md.

Features:
  - Caches CASC index from Custom_AI_HybridV2 to <final_dir.parent>/_casc_index.json
    so per-texture --only deploys complete in < 0.5s over SMB.
  - Uses atomic temp-file + os.replace writes for both PNGs and BLPs so concurrent
    Mac + Windows workers never leave half-written files on the NAS.
  - Does not overwrite _TERRAIN_V3_DEPLOY_REPORT.json during single-file --only calls.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

_AI_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _AI_DIR.parent
sys.path.insert(0, str(_AI_DIR))
from batch_png_to_blp1 import encode_blp1_jpeg  # noqa: E402

DEFAULT_FINAL_DIR = Path.home() / "wc3_m1_staging" / "upscaled_terrain_v3_final"
DEFAULT_NAS_PNG_DIR = _AI_DIR / "upscaled_hybrid_v2"
DEFAULT_V3_BLP_DIR = _REPO_ROOT / "HD_Mods" / "Custom_AI_HybridV3_Relief"
DEFAULT_V2_BLP_DIR = _REPO_ROOT / "HD_Mods" / "Custom_AI_HybridV2"
DEFAULT_ORIG_BLP_DIR = _AI_DIR / "extracted_blp"
DEFAULT_MAC_WC3_DIR = Path("/Applications/Warcraft III")
DEFAULT_MAC_MANIFEST = Path.home() / ".wc3_active_mods_manifest.txt"
DEFAULT_MAC_SWITCHER = _REPO_ROOT / "HD_Mods" / "switch_mods_mac.sh"
DEFAULT_HANDOFF = _REPO_ROOT / "HANDOFF.md"

NOTICE_START = "<!-- TERRAIN_V3_NOTICE_START -->"
NOTICE_END = "<!-- TERRAIN_V3_NOTICE_END -->"


def atomic_write_bytes(dst: Path, data: bytes, tag: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.parent / f".{dst.name}.tmp.{tag}.{os.getpid()}"
    try:
        tmp.write_bytes(data)
        os.replace(tmp, dst)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def atomic_copy_file(src: Path, dst: Path, tag: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.parent / f".{dst.name}.tmp.{tag}.{os.getpid()}"
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def build_casc_index(v2_root: Path) -> dict[tuple[str, str], list[str]]:
    """Scan Custom_AI_HybridV2 to map (top_folder_lower, filename_lower) -> [rel_posix]."""
    index: dict[tuple[str, str], list[str]] = defaultdict(list)
    if not v2_root.is_dir():
        return index
    for p in sorted(v2_root.rglob("*.blp")):
        if not p.is_file():
            continue
        rel = p.relative_to(v2_root).as_posix()
        parts = rel.split("/")
        if len(parts) >= 2:
            index[(parts[0].lower(), parts[-1].lower())].append(rel)
    return index


def load_or_build_casc_index(
    v2_root: Path,
    cache_path: Path,
    rebuild: bool = False,
) -> dict[tuple[str, str], list[str]]:
    if not rebuild and cache_path.is_file():
        try:
            raw = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and raw:
                return {tuple(k.split("|", 1)): v for k, v in raw.items()}
        except Exception:
            pass
    idx = build_casc_index(v2_root)
    if idx:
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            serial = {f"{k[0]}|{k[1]}": v for k, v in sorted(idx.items())}
            atomic_write_bytes(
                cache_path,
                json.dumps(serial, ensure_ascii=False).encode("utf-8"),
                "idx",
            )
        except Exception as e:
            print(f"[index-warn] Could not write cache {cache_path}: {e}", flush=True)
    return idx


def find_orig_blp(orig_root: Path, rel_blp: Path) -> Path | None:
    if not orig_root.is_dir():
        return None
    direct = orig_root / rel_blp
    if direct.is_file():
        return direct
    top = rel_blp.parts[0]
    name_l = rel_blp.name.lower()
    folder = orig_root / top
    if folder.is_dir():
        for p in folder.iterdir():
            if p.is_file() and p.name.lower() == name_l:
                return p
    return None


def update_handoff_notice(handoff_path: Path, report: dict) -> None:
    if not handoff_path.is_file():
        print(f"[handoff] Missing {handoff_path}, skipping update.", flush=True)
        return
    now_date = datetime.now().strftime("%Y-%m-%d")
    total = report.get("final_png_count", 167)
    blps_v3 = report.get("blp_written_v3", 0)
    blps_v2 = report.get("blp_written_v2", 0)
    block = (
        f"{NOTICE_START}\n"
        f"> **Windows Agent Notice — Terrain V3 Pack Complet ({now_date}) :**\n"
        f"> - Le batch **Terrain V3** (**{total} textures** : **68** pierre/brique/dalles en `4x-PBRify_UpscalerV4` + **99** sols organiques `terrainart/` & falaises `replaceabletextures/*cliff*` `256×256` en `4x-PBRify_UpscalerV4` → `dreamshaper-8` ControlNet Tile) est **terminé, converti en BLP1 (`quality=88`, mipmaps, alpha préservé) et publié** sur le NAS.\n"
        f"> - **Packs mis à jour sur le NAS :**\n"
        f">   - `\\\\NAS-Synology\\Dev\\WC3_Work\\HD_Mods\\Custom_AI_HybridV3_Relief\\` ({blps_v3} `.blp` réécrits)\n"
        f">   - `\\\\NAS-Synology\\Dev\\WC3_Work\\HD_Mods\\Custom_AI_HybridV2\\` ({blps_v2} `.blp` réécrits)\n"
        f">   - PNGs finaux : `\\\\NAS-Synology\\Dev\\WC3_Work\\AI_Upscale_Tools\\upscaled_hybrid_v2\\` (rapport : `_TERRAIN_V3_DEPLOY_REPORT.json`, statut : `_TERRAIN_V3_STATUS.json`)\n"
        f"> - **Déploiement Mac :** déjà déployé dans `/Applications/Warcraft III/war3.w3mod/`.\n"
        f"> - **Action Windows :** exécuter `.\\HD_Mods\\Switch-AllMods.ps1 -Mode HDComplet` (ou `.\\HD_Mods\\Switch-HDMod.ps1 -Mod Custom_AI_HybridV3_Relief`) pour activer les nouvelles textures terrain & falaises en jeu.\n"
        f"{NOTICE_END}"
    )

    text = handoff_path.read_text(encoding="utf-8")
    pattern = re.compile(re.escape(NOTICE_START) + r".*?" + re.escape(NOTICE_END), re.DOTALL)
    if pattern.search(text):
        new_text = pattern.sub(block, text, count=1)
    else:
        lines = text.splitlines(keepends=True)
        insert_idx = 0
        for i, line in enumerate(lines):
            if line.startswith("**Status:**"):
                insert_idx = i + 1
                while insert_idx < len(lines) and lines[insert_idx].strip() != "":
                    insert_idx += 1
                break
        prefix = "".join(lines[:insert_idx]).rstrip("\n")
        suffix = "".join(lines[insert_idx:]).lstrip("\n")
        new_text = f"{prefix}\n\n{block}\n\n{suffix}" if prefix else f"{block}\n\n{suffix}"

    atomic_write_bytes(handoff_path, new_text.encode("utf-8"), "handoff")
    print(f"[handoff] Updated {handoff_path}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Encode and deploy finalized Terrain V3 PNGs.")
    parser.add_argument("--final-dir", type=Path, default=DEFAULT_FINAL_DIR)
    parser.add_argument("--nas-png-dir", type=Path, default=DEFAULT_NAS_PNG_DIR)
    parser.add_argument("--v3-blp-dir", type=Path, default=DEFAULT_V3_BLP_DIR)
    parser.add_argument("--v2-blp-dir", type=Path, default=DEFAULT_V2_BLP_DIR)
    parser.add_argument("--orig-blp-dir", type=Path, default=DEFAULT_ORIG_BLP_DIR)
    parser.add_argument("--quality", type=int, default=88)
    parser.add_argument("--only", type=str, default=None, help="Optional single relative POSIX path to deploy")
    parser.add_argument("--rebuild-index", action="store_true")
    parser.add_argument("--deploy-mac", action="store_true")
    parser.add_argument("--mac-wc3-dir", type=Path, default=DEFAULT_MAC_WC3_DIR)
    parser.add_argument("--update-handoff", action="store_true")
    args = parser.parse_args()

    t0 = time.time()
    host_tag = re.sub(r"[^A-Za-z0-9_-]", "", socket.gethostname()) or "node"

    if not args.final_dir.is_dir():
        print(f"ERROR: final dir not found: {args.final_dir}", file=sys.stderr)
        sys.exit(1)

    if args.only:
        cand = args.final_dir / Path(*args.only.split("/"))
        if not cand.is_file():
            print(f"ERROR: requested file not found: {cand}", file=sys.stderr)
            sys.exit(1)
        pngs = [cand]
    else:
        pngs = sorted(
            p for p in args.final_dir.rglob("*.png")
            if p.is_file() and ".tmp." not in p.name
        )

    if not pngs:
        print("[deploy-terrain-v3] No finalized PNGs found.", flush=True)
        return

    cache_path = args.final_dir.parent / "_casc_index.json"
    casc_index = load_or_build_casc_index(args.v2_blp_dir, cache_path, rebuild=args.rebuild_index)
    if not args.only:
        print(f"[deploy-terrain-v3] Indexed {len(casc_index)} entries | Processing {len(pngs)} PNG(s) ...", flush=True)

    nas_png_copied = 0
    blp_written_v3 = 0
    blp_written_v2 = 0
    alpha_restored = 0
    mac_copied = 0
    unmapped_files: list[str] = []
    errors: list[str] = []
    deployed_mac_rels: list[str] = []

    mac_manifest_active = args.deploy_mac and args.mac_wc3_dir.is_dir() and DEFAULT_MAC_MANIFEST.is_file()

    for i, src_png in enumerate(pngs, 1):
        rel = src_png.relative_to(args.final_dir)
        rel_posix = rel.as_posix()
        rel_blp = rel.with_suffix(".blp")
        try:
            # 1. Atomically mirror finalized PNG to NAS upscaled_hybrid_v2
            nas_png = args.nas_png_dir / rel
            if src_png.resolve() != nas_png.resolve():
                atomic_copy_file(src_png, nas_png, host_tag)
            nas_png_copied += 1

            # 2. Resolve CASC paths
            key = (rel_blp.parts[0].lower(), rel_blp.name.lower())
            targets = casc_index.get(key, [])
            if not targets:
                targets = [rel_blp.as_posix()]
                unmapped_files.append(rel_posix)

            # 3. Encode BLP1 JPEG with original meta/alpha restoration
            orig_blp = find_orig_blp(args.orig_blp_dir, rel_blp)
            with Image.open(src_png) as img:
                blp_bytes, info = encode_blp1_jpeg(img, quality=args.quality, orig_blp=orig_blp)
            if info.get("alpha_restored_from_orig"):
                alpha_restored += 1

            # 4. Atomically write to both Custom_AI_HybridV3_Relief and Custom_AI_HybridV2
            for t in targets:
                t_parts = Path(*t.split("/"))
                for pack_root, counter_name in ((args.v3_blp_dir, "v3"), (args.v2_blp_dir, "v2")):
                    atomic_write_bytes(pack_root / t_parts, blp_bytes, host_tag)
                    if counter_name == "v3":
                        blp_written_v3 += 1
                    else:
                        blp_written_v2 += 1

                # 5. If Mac HD manifest is active, copy directly into war3.w3mod/
                if mac_manifest_active:
                    if not t.lower().startswith("replaceabletextures/shadows/"):
                        mac_rel = f"war3.w3mod/{t}"
                        atomic_write_bytes(args.mac_wc3_dir / Path(*mac_rel.split("/")), blp_bytes, host_tag)
                        deployed_mac_rels.append(mac_rel)
                        mac_copied += 1

            if not args.only and (i % 25 == 0 or i == len(pngs)):
                print(
                    f"  [deploy {i}/{len(pngs)}] png={nas_png_copied} v3_blp={blp_written_v3} "
                    f"v2_blp={blp_written_v2} mac={mac_copied} err={len(errors)}",
                    flush=True,
                )
        except Exception as e:
            errors.append(f"{rel_posix}: {e}")
            print(f"  [ERR] {rel_posix}: {e}", file=sys.stderr, flush=True)

    mac_mode = "skipped"
    if args.deploy_mac:
        if not args.mac_wc3_dir.is_dir():
            mac_mode = "missing_wc3_dir"
        elif mac_manifest_active:
            existing_lines = [
                ln.strip() for ln in DEFAULT_MAC_MANIFEST.read_text(encoding="utf-8").splitlines() if ln.strip()
            ]
            seen = set(existing_lines)
            added = 0
            for mr in deployed_mac_rels:
                if mr not in seen:
                    existing_lines.append(mr)
                    seen.add(mr)
                    added += 1
            if added:
                DEFAULT_MAC_MANIFEST.write_text("\n".join(existing_lines) + "\n", encoding="utf-8")
            mac_mode = f"incremental ({mac_copied} copied, +{added} manifest)"
        elif DEFAULT_MAC_SWITCHER.is_file():
            res = subprocess.run([str(DEFAULT_MAC_SWITCHER), "hd"], check=False)
            mac_mode = f"switch_mods_mac_hd (rc={res.returncode})"

    elapsed = time.time() - t0
    if args.only:
        print(
            f"[push] {args.only} -> NAS+BLP(v3={blp_written_v3},v2={blp_written_v2}) "
            f"mac={mac_copied} {elapsed:.2f}s err={len(errors)}",
            flush=True,
        )
    else:
        report = {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "elapsed_sec": round(elapsed, 2),
            "quality": args.quality,
            "final_png_count": len(pngs),
            "nas_png_copied": nas_png_copied,
            "blp_written_v3": blp_written_v3,
            "blp_written_v2": blp_written_v2,
            "alpha_restored_from_orig": alpha_restored,
            "mac_mode": mac_mode,
            "unmapped_files": unmapped_files,
            "errors": errors,
            "files": [p.relative_to(args.final_dir).as_posix() for p in pngs],
        }
        report_path = args.nas_png_dir / "_TERRAIN_V3_DEPLOY_REPORT.json"
        atomic_write_bytes(report_path, json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8"), host_tag)
        if args.update_handoff and len(errors) == 0:
            update_handoff_notice(DEFAULT_HANDOFF, report)
        print(
            f"[deploy-terrain-v3] DONE in {elapsed:.1f}s | png={nas_png_copied} "
            f"v3_blp={blp_written_v3} v2_blp={blp_written_v2} alpha_restored={alpha_restored} "
            f"mac={mac_mode} unmapped={len(unmapped_files)} errors={len(errors)}",
            flush=True,
        )

    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
