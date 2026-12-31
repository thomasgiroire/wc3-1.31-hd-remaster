#!/usr/bin/env python3
"""Minimal zero-dependency WC3 Texture Review HTTP Server for Docker / Synology NAS."""
import json
import mimetypes
import os
import re
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, unquote

ROOT = Path(os.environ.get("REVIEW_DIR", "/app/review")).resolve()
PAIRS_DIR = ROOT / "pairs"
FEEDBACK_FILE = ROOT / "feedback.json"
INDEX_FILE = ROOT / "index.html"
PORT = int(os.environ.get("PORT", "8787"))

PAIRS_DIR.mkdir(parents=True, exist_ok=True)
if not FEEDBACK_FILE.exists():
    FEEDBACK_FILE.write_text("{}", encoding="utf-8")

VARIANT_LABELS = {
    "orig": "Original",
    "original": "Original",
    "upscaled": "Nano Banana",
    "nanobanana": "Nano Banana",
    "classic": "Classic",
    "hd4k": "HD 4K",
    "hd4kv2": "HD 4K v2",
    "handpaintedv2": "Hand-Painted v2",
    "m1": "Mac M1",
    "m1ultrasharp": "M1 UltraSharp",
    "m1nmkd": "M1 NMKD",
    "m1twopass": "M1 Two-Pass",
    "m12pass": "M1 2-Pass",
    "m1usv2": "M1 UltraSharp v2 (DAT2)",
    "m1usv2lite": "M1 UltraSharp v2 Lite",
    "m1pbrifyspan": "M1 PBRify SPAN v4",
    "m1texdat2": "M1 Texture DAT2",
    "m1woodbc1": "M1 Wood BC1",
    "m1artfaces": "M1 ArtFaces",
    "m1skindetail": "M1 SkinDetail+US",
    "m1clearreality": "M1 ClearReality v1",
    "m1ultramix": "M1 UltraMix Balanced",
    "m1sdusv2lite": "M1 SkinDetail+USv2Lite",
    "m1scusv2lite": "M1 SkinContrast+USv2Lite",
    "m1gtav": "M1 Textures GTAV (RGT)",
    "m1pbrifydat2": "M1 PBRify DAT2 v1",
    "m1blendtexusv2l": "M1 Blend 50/50 TexDAT2+USv2L",
    "m1nomos8kdat": "M1 Nomos8k DAT",
    "m1nomos2dat2": "M1 Nomos2 HQ DAT2",
    "m1drctl": "M1 Nomos2 DRCT-L",
    "m1illustdat2": "M1 IllustrationJaNai DAT2",
    "m1sdtexdat2": "M1 SkinDetail+TexDAT2",
    "m1sdusv2": "M1 SkinDetail+USv2 (DAT2)",
    "m1sdnomos8k": "M1 SkinDetail+Nomos8kDAT",
    "m1pbrifyv4": "M1 PBRify v4 (DAT2)",
    "m1pbrnormrelief": "Iter1 · PBRifyV4 + Relief Normal/Height IA",
    "m1bldgds8s18": "Iter1 · PBRifyV4 + DS8 Tile (0.18)",
    "m1bldgds8s24": "Iter1 · PBRifyV4 + DS8 Tile (0.24)",
    "m1bldgds8blend": "Iter1 · Blend DS8/PBRifyV4 (55/45)",
    "m1bldgsdxl": "Iter1 · PBRifyV4 + DreamShaper XL Tile",
    "m1charpbrrelief": "Iter2 · USv2Lite + Relief Normal/Height IA",
    "m1chards8s15": "Iter2 · CavityMed + DS8 Tile (0.15)",
    "m1charsdxl18": "Iter2 · CavityMed + SDXL Turbo (0.18)",
    "m1charsdxl25": "Iter2 · CavityMed + SDXL Turbo (0.25)",
    "m1charsdxlblend": "Iter2 · Blend SDXL/CavityMed (50/50)",
    "m1charsdxlcav": "Iter2 · SDXL (0.18) + Cavity Soft",
    "m1hat": "M1 Real-HAT-GAN",
    "m1ground": "M1 4x Ground",
    "m1realmisc": "M1 Realistic Misc",
    "m1realmisc50": "M1 Realistic Misc 50/50",
    "m1dreamshaper": "M1 DreamShaper Tile (0.25)",
    "m1dreamshaperfast": "M1 DreamShaper Fast (fp16)",
    "hdactuel": "HD actuel (lissé)",
    "varagrain": "Var A — Grain d'origine",
    "varbequilibre": "Var B — Équilibré",
    "varctexture": "Var C — Texturé+",
}


def variant_info(key: str, url: str) -> dict:
    k = key.lower()
    if k in ("orig", "original"):
        norm = "original"
    else:
        norm = k
    label = VARIANT_LABELS.get(norm, key.replace("-", " ").title())
    return {"key": norm, "label": label, "url": url}


def discover_pairs() -> list:
    groups: dict[str, list[dict]] = {}
    if not PAIRS_DIR.exists():
        return []

    # Flat <name>_<variant>.png files
    for entry in sorted(PAIRS_DIR.iterdir()):
        if entry.is_file() and entry.suffix.lower() == ".png":
            stem = entry.stem
            m = re.match(r"^(.+?)_([^_]+)$", stem)
            if not m:
                continue
            name, var = m.group(1), m.group(2)
            url = f"/pairs/{entry.name}"
            groups.setdefault(name, []).append(variant_info(var, url))
        elif entry.is_dir():
            name = entry.name
            for f in sorted(entry.iterdir()):
                if f.is_file() and f.suffix.lower() == ".png":
                    url = f"/pairs/{entry.name}/{f.name}"
                    groups.setdefault(name, []).append(variant_info(f.stem, url))

    result = []
    for name in sorted(groups.keys()):
        vars_list = groups[name]
        # Deduplicate by key, keeping last
        by_key = {v["key"]: v for v in vars_list}
        ordered = []
        if "original" in by_key:
            ordered.append(by_key.pop("original"))
        for k in sorted(by_key.keys()):
            ordered.append(by_key[k])
        orig_url = next((v["url"] for v in ordered if v["key"] == "original"), ordered[0]["url"] if ordered else "")
        result.append({
            "id": name,
            "name": name,
            "original": orig_url,
            "variants": ordered,
        })
    return result


class ReviewHandler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, data):
        body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path):
        if not path.exists() or not path.is_file():
            self.send_error(404, "Not Found")
            return
        mime, _ = mimetypes.guess_type(str(path))
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        req_path = unquote(parsed.path)

        if req_path in ("/", "/index.html"):
            return self._send_file(INDEX_FILE)
        if req_path == "/api/pairs":
            return self._send_json(200, discover_pairs())
        if req_path == "/api/feedback":
            try:
                content = json.loads(FEEDBACK_FILE.read_text(encoding="utf-8"))
            except Exception:
                content = {}
            return self._send_json(200, content)
        if req_path.startswith("/pairs/"):
            rel = req_path[len("/pairs/"):]
            target = (PAIRS_DIR / rel).resolve()
            if not str(target).startswith(str(PAIRS_DIR.resolve())):
                self.send_error(403, "Forbidden")
                return
            return self._send_file(target)

        # Static fallback inside ROOT
        target = (ROOT / req_path.lstrip("/")).resolve()
        if str(target).startswith(str(ROOT)) and target.is_file():
            return self._send_file(target)
        self.send_error(404, "Not Found")

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/feedback":
            self.send_error(404, "Not Found")
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8")
        try:
            payload = json.loads(raw)
        except Exception:
            return self._send_json(400, {"error": "Invalid JSON"})
        item_id = payload.get("id")
        if not item_id:
            return self._send_json(400, {"error": "Missing id"})

        try:
            db = json.loads(FEEDBACK_FILE.read_text(encoding="utf-8"))
        except Exception:
            db = {}
        existing = db.get(item_id, {}) if isinstance(db.get(item_id), dict) else {}
        entry = {
            "id": item_id,
            "status": payload.get("status", existing.get("status", "pending")),
            "comment": payload.get("comment", existing.get("comment", "")),
            "updatedAt": payload.get("updatedAt", ""),
        }
        if payload.get("selectedVariant"):
            entry["selectedVariant"] = payload["selectedVariant"]
        elif existing.get("selectedVariant"):
            entry["selectedVariant"] = existing["selectedVariant"]

        if payload.get("selectedTexture"):
            entry["selectedTexture"] = payload["selectedTexture"]
        elif existing.get("selectedTexture"):
            entry["selectedTexture"] = existing["selectedTexture"]

        votes = dict(existing.get("votes", {})) if isinstance(existing.get("votes"), dict) else {}
        if isinstance(payload.get("votes"), dict):
            for vk, vv in payload["votes"].items():
                if vv in ("up", "down"):
                    votes[vk] = vv
                elif vv is None:
                    votes.pop(vk, None)
        if votes:
            entry["votes"] = votes

        db[item_id] = entry
        FEEDBACK_FILE.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
        return self._send_json(200, {"ok": True, "entry": entry})

    def log_message(self, fmt, *args):
        print(f"[{self.address_string()}] {fmt % args}", flush=True)


if __name__ == "__main__":
    print(f"WC3 Texture Review Server running on http://0.0.0.0:{PORT}/ (root={ROOT})", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), ReviewHandler).serve_forever()
