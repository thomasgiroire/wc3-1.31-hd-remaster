#!/usr/bin/env python3
"""Upscale Warcraft III 1.31.1 .avi cinematics on Apple M1 MPS GPU."""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import spandrel
import torch

INPUT_DIR = Path("/Volumes/Dev/WC3_Work/AI_Upscale_Tools/avi")
OUTPUT_DIR = Path("/Volumes/Dev/WC3_Work/HD_Mods/Custom_HD_Movies/movies")
WEIGHTS_DIR = Path("/Users/thomasgiroire/wc3_m1_venv/weights")
DEFAULT_MODEL = "4x-PBRify_UpscalerSPANV4.pth"


def probe_video(path: Path) -> dict:
    out = subprocess.check_output([
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ])
    d = json.loads(out)
    fmt = d["format"]
    vs = [s for s in d["streams"] if s["codec_type"] == "video"][0]
    return {
        "width": int(vs["width"]),
        "height": int(vs["height"]),
        "codec": vs["codec_name"],
        "fps": vs["r_frame_rate"],
        "duration": float(fmt["duration"]),
        "bitrate_kbps": int(fmt.get("bit_rate", 0)) // 1000,
        "size_bytes": path.stat().st_size,
    }


def load_model(device: torch.device, model_name: str = DEFAULT_MODEL):
    model_path = WEIGHTS_DIR / model_name
    if not model_path.exists():
        raise FileNotFoundError(f"Model not found: {model_path}")
    model = spandrel.ModelLoader().load_from_file(str(model_path)).to(device).half().eval()
    return model


def upscale_video(
    src: Path,
    dst: Path,
    model: torch.nn.Module,
    device: torch.device,
    crop_h: int = 360,
    target_w: int = 1920,
    target_h: int = 864,
    batch_size: int = 4,
) -> dict:
    t0 = time.time()
    orig = probe_video(src)
    dst.parent.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(src))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    # Encode directly via ffmpeg pipe to .avi (libvpx-vp9 matching original container/codec)
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{target_w}x{target_h}",
        "-r", orig["fps"],
        "-i", "-",
        "-an",
        "-c:v", "libvpx-vp9",
        "-pix_fmt", "yuv420p",
        "-color_range", "tv",
        "-crf", "28",
        "-b:v", "0",
        "-deadline", "good",
        "-cpu-used", "4",
        "-row-mt", "1",
        "-r", orig["fps"],
        str(dst),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    frames_buf = []
    processed = 0

    def flush_batch(buf):
        nonlocal processed
        if not buf:
            return
        arr = np.stack(buf, axis=0)  # (B, H, W, 3) RGB
        t = torch.from_numpy(arr).permute(0, 3, 1, 2).half().to(device) / 255.0
        with torch.no_grad():
            out = model(t)
            out = torch.nn.functional.interpolate(
                out, size=(target_h, target_w), mode="bicubic", align_corners=False
            )
            out = out.clamp(0.0, 1.0).mul(255.0).byte().permute(0, 2, 3, 1).cpu().numpy()
        for frame_out in out:
            proc.stdin.write(frame_out.tobytes())
        processed += len(buf)
        if processed % 240 == 0 or processed == total_frames:
            elapsed = time.time() - t0
            fps_proc = processed / elapsed if elapsed > 0 else 0
            print(f"  [{src.name}] {processed}/{total_frames} frames ({fps_proc:.1f} fps)", flush=True)

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        if crop_h and rgb.shape[0] > crop_h:
            rgb = rgb[:crop_h, :, :]
        frames_buf.append(rgb)
        if len(frames_buf) >= batch_size:
            flush_batch(frames_buf)
            frames_buf.clear()

    flush_batch(frames_buf)
    cap.release()
    proc.stdin.close()
    retcode = proc.wait()
    if retcode != 0:
        raise RuntimeError(f"ffmpeg failed ({retcode})")

    elapsed = round(time.time() - t0, 2)
    after = probe_video(dst)
    return {
        "file": src.name,
        "before": orig,
        "after": after,
        "processing_time_sec": elapsed,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", action="store_true", help="Only process introx.avi")
    parser.add_argument("--movies", nargs="+", help="Specific movie filenames to process (e.g. humaned.avi introx.avi)")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Model filename in weights dir")
    parser.add_argument("--batch-size", type=int, default=4)
    args = parser.parse_args()

    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    print(f"Using device: {device} | model: {args.model}")
    model = load_model(device, args.model)

    report_path = OUTPUT_DIR / "_movies_report.json"
    existing = {}
    if report_path.exists():
        try:
            for item in json.loads(report_path.read_text()):
                existing[item["file"]] = item
        except Exception:
            pass

    if args.movies:
        files = [INPUT_DIR / (m if m.endswith(".avi") else f"{m}.avi") for m in args.movies]
    elif args.pilot:
        files = [INPUT_DIR / "introx.avi"]
    else:
        files = sorted(INPUT_DIR.glob("*.avi"))

    for src in files:
        dst = OUTPUT_DIR / src.name
        print(f"Processing {src.name} -> {dst}...")
        entry = upscale_video(src, dst, model, device, batch_size=args.batch_size)
        entry["model"] = args.model
        existing[src.name] = entry

    report = [existing[k] for k in sorted(existing.keys())]
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)
    print(f"Done! Report saved to {report_path}")


if __name__ == "__main__":
    main()
