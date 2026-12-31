#!/usr/bin/env python3
"""Minimal zero-dependency WC3 Texture Review HTTP Server for Docker / Synology NAS."""
from __future__ import annotations

import json
import mimetypes
import os
import re
import struct
import threading
from collections import OrderedDict, defaultdict
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, unquote, parse_qs, quote

ROOT = Path(os.environ.get("REVIEW_DIR", "/app/review")).resolve()
REPO_ROOT = ROOT.parent.parent if len(ROOT.parts) >= 3 else ROOT
PAIRS_DIR = ROOT / "pairs"
FEEDBACK_FILE = ROOT / "feedback.json"
INDEX_FILE = ROOT / "index.html"
PORT = int(os.environ.get("PORT", "8787"))


def _resolve_dir(env_name: str, docker_default: str, local_rel: str) -> Path:
    val = os.environ.get(env_name)
    if val:
        return Path(val).resolve()
    dp = Path(docker_default)
    if dp.exists():
        return dp.resolve()
    return (REPO_ROOT / local_rel).resolve()


NAS_MDX_HD_DIR = _resolve_dir("NAS_MDX_HD_DIR", "/app/nas_mdx_hd", "HD_Mods/Custom_3D_HybridV2")
NAS_MDX_ORIG_DIR = _resolve_dir("NAS_MDX_ORIG_DIR", "/app/nas_mdx_batch/orig_mdx", "AI_Upscale_Tools/mdx_batch/orig_mdx")
NAS_TEX_V3_DIR = _resolve_dir("NAS_TEX_V3_DIR", "/app/nas_tex_v3", "AI_Upscale_Tools/upscaled_hybrid_v3_relief")
NAS_TEX_V2_DIR = _resolve_dir("NAS_TEX_V2_DIR", "/app/nas_tex_v2", "AI_Upscale_Tools/upscaled_hybrid_v2")

PAIRS_DIR.mkdir(parents=True, exist_ok=True)
if not FEEDBACK_FILE.exists():
    FEEDBACK_FILE.write_text("{}", encoding="utf-8")

# ---------------------------------------------------------------------------
# NAS MDX Explorer helpers (zero-dependency pure stdlib, MDX v800 parser)
# ---------------------------------------------------------------------------
SHARP_UNIT_KEYWORDS = (
    "heropaladin", "steam", "tank", "mortar", "wagon", "catapult",
    "ballista", "glaive", "demolisher", "gyrocopter", "flyingmachine", "siegeengine",
)
NATURE_DOODAD_KEYWORDS = (
    "tree", "bush", "shrub", "rock", "mushroom", "coral",
    "plant", "vine", "flower", "grass", "log", "stump",
)

_index_lock = threading.Lock()
_mdx_index: list[dict] | None = None
_tex_index_v3: tuple[dict, dict] | None = None
_tex_index_v2: tuple[dict, dict] | None = None
_mesh_cache: OrderedDict[str, dict] = OrderedDict()
_MESH_CACHE_MAX = 24


def _is_within(path: Path, base: Path) -> bool:
    try:
        path.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def choose_hd_mode(rel_posix: str) -> str:
    rl = rel_posix.replace("/", "\\").lower()
    if rl.startswith("units\\"):
        return "sharp_v2" if any(k in rl for k in SHARP_UNIT_KEYWORDS) else "loop_strong"
    if rl.startswith("buildings\\"):
        if rl.startswith("buildings\\nightelf\\moonwell\\"):
            return "loop_strong"
        return "sharp_v2"
    if rl.startswith("doodads\\"):
        if rl.startswith("doodads\\terrain\\") or any(k in rl for k in NATURE_DOODAD_KEYWORDS):
            return "loop_strong"
        return "sharp_v2"
    return "sharp_v2"


def _prettify_stem(stem: str) -> str:
    return re.sub(r"[_-]+", " ", stem).strip().title() or stem


def _get_mdx_index(refresh: bool = False) -> list[dict]:
    global _mdx_index
    with _index_lock:
        if _mdx_index is not None and not refresh:
            return _mdx_index
        if not NAS_MDX_HD_DIR.is_dir():
            _mdx_index = []
            return _mdx_index
        items: list[dict] = []
        base_str = str(NAS_MDX_HD_DIR)
        for dirpath, dirnames, filenames in os.walk(base_str):
            dirnames.sort()
            for fn in sorted(filenames):
                if not fn.lower().endswith(".mdx"):
                    continue
                full = Path(dirpath) / fn
                rel_posix = full.relative_to(NAS_MDX_HD_DIR).as_posix()
                parts = rel_posix.split("/")
                cat = parts[0].lower() if parts else "other"
                stem = full.stem
                slug = re.sub(r"[^a-z0-9]+", "_", rel_posix[:-4].lower()).strip("_")
                items.append({
                    "path": rel_posix,
                    "slug": slug,
                    "stem": stem,
                    "label": _prettify_stem(stem),
                    "category": cat,
                    "hdMode": choose_hd_mode(rel_posix),
                    "searchText": rel_posix.lower(),
                })
        _mdx_index = items
        return _mdx_index


def _build_tex_index(base_dir: Path) -> tuple[dict, dict]:
    by_top: dict[tuple[str, str], Path] = {}
    by_stem: dict[str, Path] = {}
    if not base_dir.is_dir():
        return by_top, by_stem
    for dirpath, dirnames, filenames in os.walk(str(base_dir)):
        dirnames.sort()
        for fn in sorted(filenames):
            if not fn.lower().endswith(".png"):
                continue
            full = Path(dirpath) / fn
            rel = full.relative_to(base_dir).as_posix()
            parts = rel.split("/")
            top = parts[0].lower() if len(parts) > 1 else ""
            stem_l = full.stem.lower()
            by_top.setdefault((top, stem_l), full)
            by_stem.setdefault(stem_l, full)
    return by_top, by_stem


def _get_tex_index(tier: str) -> tuple[dict, dict]:
    global _tex_index_v3, _tex_index_v2
    with _index_lock:
        if tier == "v3":
            if _tex_index_v3 is None:
                _tex_index_v3 = _build_tex_index(NAS_TEX_V3_DIR)
            return _tex_index_v3
        if _tex_index_v2 is None:
            _tex_index_v2 = _build_tex_index(NAS_TEX_V2_DIR)
        return _tex_index_v2


def resolve_nas_texture(blp_path: str, tier: str) -> Path | None:
    if not blp_path:
        return None
    norm = blp_path.replace("\\", "/").lstrip("/")
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return None
    top = parts[0].lower() if len(parts) > 1 else ""
    stem_l = Path(parts[-1]).stem.lower()
    by_top, by_stem = _get_tex_index(tier)
    hit = by_top.get((top, stem_l))
    if hit and hit.is_file():
        return hit
    # Direct relative match (e.g. textures/foo.blp -> textures/foo.png)
    base_dir = NAS_TEX_V3_DIR if tier == "v3" else NAS_TEX_V2_DIR
    cand = (base_dir / Path(norm).with_suffix(".png"))
    if _is_within(cand, base_dir) and cand.is_file():
        return cand
    hit = by_stem.get(stem_l)
    if hit and hit.is_file():
        return hit
    return None


def _mdx_parse_chunks(data: bytes) -> list[tuple[str, bytes]]:
    if len(data) < 4 or data[:4] != b"MDLX":
        raise ValueError("Invalid MDX magic")
    pos = 4
    chunks = []
    while pos + 8 <= len(data):
        tag = data[pos:pos + 4].decode("ascii", errors="replace")
        size = struct.unpack_from("<I", data, pos + 4)[0]
        chunks.append((tag, data[pos + 8:pos + 8 + size]))
        pos += 8 + size
    return chunks


def _mdx_parse_textures(payload: bytes) -> list[dict]:
    textures = []
    for off in range(0, len(payload), 268):
        if off + 268 > len(payload):
            break
        rep_id = struct.unpack_from("<I", payload, off)[0]
        name = payload[off + 4:off + 264].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        flags = struct.unpack_from("<I", payload, off + 264)[0]
        textures.append({"rep_id": rep_id, "path": name, "flags": flags})
    return textures


def _mdx_parse_materials(payload: bytes) -> list[dict]:
    pos = 0
    materials = []
    while pos + 20 <= len(payload):
        inc = struct.unpack_from("<I", payload, pos)[0]
        if inc < 20 or pos + inc > len(payload):
            break
        mdata = payload[pos + 4:pos + inc]
        pos += inc
        if mdata[8:12] != b"LAYS":
            materials.append({"layers": []})
            continue
        lcount = struct.unpack_from("<I", mdata, 12)[0]
        lpos = 16
        layers = []
        for _ in range(lcount):
            if lpos + 4 > len(mdata):
                break
            linc = struct.unpack_from("<I", mdata, lpos)[0]
            if linc < 28 or lpos + linc > len(mdata):
                break
            ldata = mdata[lpos + 4:lpos + linc]
            lpos += linc
            filter_mode, shading_flags, tex_id, _ta, _cid, alpha = struct.unpack_from("<IIIIIf", ldata, 0)
            layers.append({
                "filter_mode": filter_mode,
                "shading_flags": shading_flags,
                "tex_id": tex_id,
                "alpha": alpha,
            })
        materials.append({"layers": layers})
    return materials


def _mdx_parse_geoset(gdata: bytes) -> dict:
    pos = 0
    if gdata[pos:pos + 4] != b"VRTX":
        raise ValueError("Missing VRTX")
    vcnt = struct.unpack_from("<I", gdata, pos + 4)[0]
    pos += 8
    verts = [struct.unpack_from("<fff", gdata, pos + i * 12) for i in range(vcnt)]
    pos += vcnt * 12

    if gdata[pos:pos + 4] != b"NRMS":
        raise ValueError("Missing NRMS")
    ncnt = struct.unpack_from("<I", gdata, pos + 4)[0]
    pos += 8
    norms = [struct.unpack_from("<fff", gdata, pos + i * 12) for i in range(ncnt)]
    pos += ncnt * 12

    if gdata[pos:pos + 4] != b"PTYP":
        raise ValueError("Missing PTYP")
    ptyp_cnt = struct.unpack_from("<I", gdata, pos + 4)[0]
    pos += 8 + ptyp_cnt * 4

    if gdata[pos:pos + 4] != b"PCNT":
        raise ValueError("Missing PCNT")
    pcnt_cnt = struct.unpack_from("<I", gdata, pos + 4)[0]
    pos += 8 + pcnt_cnt * 4

    if gdata[pos:pos + 4] != b"PVTX":
        raise ValueError("Missing PVTX")
    icnt = struct.unpack_from("<I", gdata, pos + 4)[0]
    pos += 8
    indices = list(struct.unpack_from(f"<{icnt}H", gdata, pos))
    pos += icnt * 2

    if gdata[pos:pos + 4] != b"GNDX":
        raise ValueError("Missing GNDX")
    gcnt = struct.unpack_from("<I", gdata, pos + 4)[0]
    pos += 8 + gcnt

    if gdata[pos:pos + 4] != b"MTGC":
        raise ValueError("Missing MTGC")
    mtgc_cnt = struct.unpack_from("<I", gdata, pos + 4)[0]
    pos += 8 + mtgc_cnt * 4

    if gdata[pos:pos + 4] != b"MATS":
        raise ValueError("Missing MATS")
    mats_cnt = struct.unpack_from("<I", gdata, pos + 4)[0]
    pos += 8 + mats_cnt * 4

    mat_id = struct.unpack_from("<I", gdata, pos)[0]
    num_ext = struct.unpack_from("<I", gdata, pos + 40)[0]
    pos += 44 + num_ext * 28

    uvs: list[tuple[float, float]] = []
    if pos + 8 <= len(gdata) and gdata[pos:pos + 4] == b"UVAS":
        uvas_cnt = struct.unpack_from("<I", gdata, pos + 4)[0]
        pos += 8
        for ui in range(uvas_cnt):
            if pos + 8 > len(gdata) or gdata[pos:pos + 4] != b"UVBS":
                break
            uvcnt = struct.unpack_from("<I", gdata, pos + 4)[0]
            pos += 8
            if ui == 0:
                uvs = [struct.unpack_from("<ff", gdata, pos + i * 8) for i in range(uvcnt)]
            pos += uvcnt * 8

    return {
        "verts": verts,
        "norms": norms,
        "indices": indices,
        "mat_id": mat_id,
        "uvs": uvs,
    }


def parse_mdx_to_webgl_json(mdx_path: Path, rel_posix: str, source: str) -> dict:
    cache_key = f"{source}:{rel_posix}:{mdx_path.stat().st_mtime_ns}"
    with _index_lock:
        if cache_key in _mesh_cache:
            _mesh_cache.move_to_end(cache_key)
            return _mesh_cache[cache_key]

    data = mdx_path.read_bytes()
    chunks = _mdx_parse_chunks(data)
    chunk_map = dict(chunks)
    if "VERS" in chunk_map and len(chunk_map["VERS"]) >= 4:
        ver = struct.unpack_from("<I", chunk_map["VERS"], 0)[0]
        if ver != 800:
            raise ValueError(f"Unsupported MDX version {ver}")
    if "GEOS" not in chunk_map or not chunk_map["GEOS"]:
        raise ValueError("MDX has no GEOS chunk")

    textures = _mdx_parse_textures(chunk_map["TEXS"]) if "TEXS" in chunk_map else []
    materials = _mdx_parse_materials(chunk_map["MTLS"]) if "MTLS" in chunk_map else []

    geosets = []
    gpayload = chunk_map["GEOS"]
    pos = 0
    while pos + 4 <= len(gpayload):
        inc = struct.unpack_from("<I", gpayload, pos)[0]
        if inc < 4 or pos + inc > len(gpayload):
            break
        geosets.append(_mdx_parse_geoset(gpayload[pos + 4:pos + inc]))
        pos += inc
    if not geosets:
        raise ValueError("No geosets parsed")

    # Resolve material texture info & auto-pick main diffuse texture by triangle count
    mat_info = []
    for m in materials:
        tex_paths = []
        primary_tex = ""
        is_team = False
        blend = 0
        for layer in m["layers"]:
            tid = layer["tex_id"]
            if tid < len(textures):
                t = textures[tid]
                if t["rep_id"] == 1:
                    is_team = True
                if t["path"]:
                    tex_paths.append(t["path"])
                    if not primary_tex and t["rep_id"] != 1 and layer["filter_mode"] < 2:
                        primary_tex = t["path"]
                blend = layer["filter_mode"]
        mat_info.append({
            "primary_tex": primary_tex or (tex_paths[0] if tex_paths else ""),
            "is_team": is_team,
            "blend": blend,
        })

    tri_by_tex: dict[str, int] = defaultdict(int)
    for g in geosets:
        mi = mat_info[g["mat_id"]] if g["mat_id"] < len(mat_info) else {"primary_tex": "", "is_team": False, "blend": 0}
        if mi["primary_tex"]:
            tri_by_tex[mi["primary_tex"].lower()] += len(g["indices"]) // 3
    main_tex_lower = max(tri_by_tex.items(), key=lambda kv: kv[1])[0] if tri_by_tex else ""
    main_tex_path = ""
    if main_tex_lower:
        for mi in mat_info:
            if mi["primary_tex"].lower() == main_tex_lower:
                main_tex_path = mi["primary_tex"]
                break

    exported = []
    all_pts = []
    largest_geo_id = max(range(len(geosets)), key=lambda i: len(geosets[i]["indices"]))
    for gi, g in enumerate(geosets):
        mi = mat_info[g["mat_id"]] if g["mat_id"] < len(mat_info) else {"primary_tex": "", "is_team": False, "blend": 0}
        is_main = bool(main_tex_lower and mi["primary_tex"].lower() == main_tex_lower) if main_tex_lower else (gi == largest_geo_id)
        exported.append({
            "id": gi,
            "matId": g["mat_id"],
            "isMain": is_main,
            "isTeam": mi["is_team"],
            "blend": mi["blend"],
            "tex": mi["primary_tex"],
            "vertCount": len(g["verts"]),
            "triCount": len(g["indices"]) // 3,
            "positions": [round(c, 3) for v in g["verts"] for c in v],
            "normals": [round(c, 4) for n in g["norms"] for c in n],
            "uvs": [round(c, 4) for uv in g["uvs"] for c in uv],
            "indices": g["indices"],
        })
        if is_main or len(g["indices"]) >= 36:
            all_pts.extend(g["verts"])
    if not all_pts:
        all_pts = [v for g in geosets for v in g["verts"]]
    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    zs = [p[2] for p in all_pts]
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    cz = (min(zs) + max(zs)) * 0.5
    radius = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)) * 0.5

    # Build available texture entries
    tex_entries = []
    if main_tex_path:
        if resolve_nas_texture(main_tex_path, "v3"):
            tex_entries.append({
                "key": "v3_relief",
                "label": "HD Hybride V3 (Cavity Med)",
                "url": f"/api/nas-tex?tier=v3&path={quote(main_tex_path)}",
            })
        if resolve_nas_texture(main_tex_path, "v2"):
            tex_entries.append({
                "key": "hybrid_v2",
                "label": "HD Hybride V2",
                "url": f"/api/nas-tex?tier=v2&path={quote(main_tex_path)}",
            })
    tex_entries.append({"key": "none", "label": "Aucune (couleur unie)", "url": ""})

    orig_candidate = NAS_MDX_ORIG_DIR / rel_posix
    has_orig = _is_within(orig_candidate, NAS_MDX_ORIG_DIR) and orig_candidate.is_file()

    payload = {
        "bounds": {"center": [round(cx, 2), round(cy, 2), round(cz, 2)], "radius": round(max(radius, 1.0), 2)},
        "totalVerts": sum(g["vertCount"] for g in exported),
        "totalTris": sum(g["triCount"] for g in exported),
        "geosetCount": len(exported),
        "geosets": exported,
        "mainTexPath": main_tex_path,
        "hdMode": choose_hd_mode(rel_posix),
        "hasOrig": has_orig,
        "textures": tex_entries,
    }
    with _index_lock:
        _mesh_cache[cache_key] = payload
        _mesh_cache.move_to_end(cache_key)
        while len(_mesh_cache) > _MESH_CACHE_MAX:
            _mesh_cache.popitem(last=False)
    return payload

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
        if req_path == "/api/nas-mdx/search":
            qs = parse_qs(parsed.query)
            q = (qs.get("q", [""])[0] or "").strip().lower()
            cat = (qs.get("cat", ["all"])[0] or "all").strip().lower()
            try:
                limit = max(1, min(200, int(qs.get("limit", ["60"])[0])))
            except ValueError:
                limit = 60
            refresh = qs.get("refresh", ["0"])[0] == "1"
            idx = _get_mdx_index(refresh=refresh)
            has_orig_dir = NAS_MDX_ORIG_DIR.is_dir()
            filtered = []
            for item in idx:
                if cat != "all" and item["category"] != cat:
                    continue
                if q and q not in item["searchText"]:
                    continue
                filtered.append(item)
            out_items = []
            for item in filtered[:limit]:
                orig_cand = NAS_MDX_ORIG_DIR / item["path"]
                out_items.append({
                    "path": item["path"],
                    "slug": item["slug"],
                    "stem": item["stem"],
                    "label": item["label"],
                    "category": item["category"],
                    "hdMode": item["hdMode"],
                    "hasOrig": bool(has_orig_dir and _is_within(orig_cand, NAS_MDX_ORIG_DIR) and orig_cand.is_file()),
                })
            return self._send_json(200, {
                "available": NAS_MDX_HD_DIR.is_dir(),
                "total": len(idx),
                "matched": len(filtered),
                "hasOrigDir": has_orig_dir,
                "items": out_items,
            })
        if req_path == "/api/nas-mdx/mesh":
            qs = parse_qs(parsed.query)
            rel = (qs.get("path", [""])[0] or "").strip().replace("\\", "/").lstrip("/")
            source = (qs.get("source", ["hd"])[0] or "hd").strip().lower()
            if not rel or ".." in rel.split("/"):
                return self._send_json(400, {"error": "Invalid path"})
            base_dir = NAS_MDX_ORIG_DIR if source == "orig" else NAS_MDX_HD_DIR
            target = (base_dir / rel).resolve()
            if not _is_within(target, base_dir) or not target.is_file():
                return self._send_json(404, {"error": f"MDX not found ({source}): {rel}"})
            try:
                mesh_json = parse_mdx_to_webgl_json(target, rel, source)
                return self._send_json(200, mesh_json)
            except Exception as exc:
                return self._send_json(422, {"error": f"{type(exc).__name__}: {exc}"})
        if req_path == "/api/nas-tex":
            qs = parse_qs(parsed.query)
            tier = (qs.get("tier", ["v3"])[0] or "v3").strip().lower()
            if tier not in ("v2", "v3"):
                tier = "v3"
            blp_path = (qs.get("path", [""])[0] or "").strip()
            tex_file = resolve_nas_texture(blp_path, tier)
            if not tex_file:
                return self.send_error(404, "Texture Not Found")
            return self._send_file(tex_file)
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
