import concurrent.futures
import json
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, r'D:\WC3_Work\AI_Upscale_Tools\mdx_test')
import enhance_mdx as em

ORIG_ROOT = Path(r'D:\WC3_Work\AI_Upscale_Tools\mdx_batch\orig_mdx')
OUT_ROOT = Path(r'D:\WC3_Work\HD_Mods\Custom_3D_HybridV2')

# Units with bulky boxy/mechanical parts -> sharp_v2
SHARP_UNIT_KEYWORDS = (
    'heropaladin',
    'steam',
    'tank',
    'mortar',
    'wagon',
    'catapult',
    'ballista',
    'glaive',
    'demolisher',
    'gyrocopter',
    'flyingmachine',
    'siegeengine',
)

# Nature / vegetation doodads -> loop_strong (PN + Taubin)
NATURE_DOODAD_KEYWORDS = (
    'tree',
    'bush',
    'shrub',
    'rock',
    'mushroom',
    'coral',
    'plant',
    'vine',
    'flower',
    'grass',
    'log',
    'stump',
)


def choose_mode(rel_str: str) -> str:
    """Return 'sharp_v2' or 'loop_strong' based on asset category and user validation."""
    rl = rel_str.replace('/', '\\').lower()
    if rl.startswith('units\\'):
        if any(k in rl for k in SHARP_UNIT_KEYWORDS):
            return 'sharp_v2'
        return 'loop_strong'
    if rl.startswith('buildings\\'):
        if rl.startswith('buildings\\nightelf\\moonwell\\'):
            return 'loop_strong'
        return 'sharp_v2'
    if rl.startswith('doodads\\'):
        if rl.startswith('doodads\\terrain\\') or any(k in rl for k in NATURE_DOODAD_KEYWORDS):
            return 'loop_strong'
        return 'sharp_v2'
    return 'sharp_v2'


def process_one(rel_str: str):
    in_path = ORIG_ROOT / rel_str
    out_path = OUT_ROOT / rel_str
    mode = choose_mode(rel_str)
    rel_lower = rel_str.replace('/', '\\').lower()
    is_building = not rel_lower.startswith('units\\')

    try:
        data = in_path.read_bytes()
        if len(data) < 16 or data[:4] != b'MDLX':
            return ('skipped', mode, rel_str, 'not_mdlx', 0, 0, 0, 0)

        chunks = em.parse_top_chunks(data)
        chunk_map = dict(chunks)

        if 'VERS' not in chunk_map or struct.unpack_from('<I', chunk_map['VERS'], 0)[0] != 800:
            return ('skipped', mode, rel_str, 'not_v800', 0, 0, 0, 0)

        if 'GEOS' not in chunk_map or len(chunk_map['GEOS']) == 0:
            return ('skipped', mode, rel_str, 'no_geos', 0, 0, 0, 0)

        geosets_orig = em.parse_all_geosets(chunk_map['GEOS'])
        if not geosets_orig:
            return ('skipped', mode, rel_str, 'empty_geos', 0, 0, 0, 0)

        orig_verts = 0
        orig_tris = 0
        new_geosets = []
        modified_any = False

        for g in geosets_orig:
            vc = len(g['verts'])
            ic = len(g['indices'])
            orig_verts += vc
            orig_tris += ic // 3

            # Guardrail: leave empty or non-triangle geosets untouched
            ptyp_vals = struct.unpack(f"<{g['ptyp_cnt']}I", g['ptyp_bytes']) if g['ptyp_cnt'] > 0 else ()
            if vc == 0 or ic < 3 or any(p != 4 for p in ptyp_vals):
                new_geosets.append(g)
                continue

            if ic >= 36:
                if mode == 'sharp_v2':
                    ng = em.sharp_aware_geoset(g, is_building=is_building)
                else:
                    ng = em.loop_strong_geoset(g, is_building=is_building)
            else:
                angle = 45.0 if (mode == 'sharp_v2' and is_building) else (65.0 if mode == 'sharp_v2' else (60.0 if is_building else 80.0))
                ng = em.smooth_normals_geoset(g, angle)

            if len(ng['verts']) > 65535 or len(ng['verts']) != len(ng['norms']) or len(ng['verts']) != len(ng['gndx']):
                ng = g
            else:
                modified_any = True
            new_geosets.append(ng)

        if not modified_any:
            return ('skipped', mode, rel_str, 'no_modifiable_geoset', orig_verts, orig_tris, orig_verts, orig_tris)

        out_bytes = em.rebuild_mdx(chunks, new_geosets)

        # In-memory binary round-trip verification before writing to disk
        check_chunks = dict(em.parse_top_chunks(out_bytes))
        check_geos = em.parse_all_geosets(check_chunks['GEOS'])
        if len(check_geos) != len(geosets_orig):
            return ('skipped', mode, rel_str, 'verify_geoset_count_mismatch', orig_verts, orig_tris, 0, 0)
        new_verts = 0
        new_tris = 0
        for cg in check_geos:
            cv = len(cg['verts'])
            if cv != len(cg['norms']) or cv != len(cg['gndx']) or cv > 65535:
                return ('skipped', mode, rel_str, 'verify_invalid_counts', orig_verts, orig_tris, 0, 0)
            new_verts += cv
            new_tris += len(cg['indices']) // 3

        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(out_bytes)
        return ('ok', mode, rel_str, '', orig_verts, orig_tris, new_verts, new_tris)

    except Exception as exc:
        return ('skipped', mode, rel_str, f'{type(exc).__name__}: {exc}', 0, 0, 0, 0)


def main():
    t0 = time.time()
    all_files = sorted(
        str(p.relative_to(ORIG_ROOT))
        for p in ORIG_ROOT.rglob('*.mdx')
        if p.is_file()
    )
    total = len(all_files)
    print(f"Found {total} MDX files in {ORIG_ROOT} -> {OUT_ROOT}")

    ok_count = 0
    mode_counts = {'loop_strong': 0, 'sharp_v2': 0}
    skipped = []
    sum_ov = sum_ot = sum_nv = sum_nt = 0

    with concurrent.futures.ProcessPoolExecutor() as ex:
        for i, res in enumerate(ex.map(process_one, all_files, chunksize=16), 1):
            status, mode, rel, reason, ov, ot, nv, nt = res
            if status == 'ok':
                ok_count += 1
                mode_counts[mode] = mode_counts.get(mode, 0) + 1
                sum_ov += ov
                sum_ot += ot
                sum_nv += nv
                sum_nt += nt
            else:
                skipped.append({'file': rel, 'mode': mode, 'reason': reason})
            if i % 250 == 0 or i == total:
                print(
                    f"  Progress: {i}/{total} (ok={ok_count}, loop_strong={mode_counts['loop_strong']}, "
                    f"sharp_v2={mode_counts['sharp_v2']}, skipped={len(skipped)})",
                    flush=True,
                )

    elapsed = round(time.time() - t0, 2)
    report = {
        'pack': 'Custom_3D_HybridV2',
        'total': total,
        'ok': ok_count,
        'loop_strong_count': mode_counts['loop_strong'],
        'sharp_v2_count': mode_counts['sharp_v2'],
        'skipped_count': len(skipped),
        'orig_verts': sum_ov,
        'orig_tris': sum_ot,
        'new_verts': sum_nv,
        'new_tris': sum_nt,
        'elapsed_sec': elapsed,
        'skipped_sample': skipped[:50],
    }
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    report_path = OUT_ROOT / '_mdx_batch_report.json'
    report_path.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f"DONE in {elapsed}s: ok={ok_count}/{total} (loop_strong={mode_counts['loop_strong']}, sharp_v2={mode_counts['sharp_v2']}, skipped={len(skipped)})")
    print(f"  Verts: {sum_ov:,} -> {sum_nv:,}")
    print(f"  Tris : {sum_ot:,} -> {sum_nt:,}")
    print(f"  Report: {report_path}")


if __name__ == '__main__':
    main()
