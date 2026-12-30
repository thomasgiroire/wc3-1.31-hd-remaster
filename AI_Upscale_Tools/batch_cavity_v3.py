import concurrent.futures
import json
import shutil
import sys
import time
from pathlib import Path
from PIL import Image

sys.path.insert(0, r'D:\WC3_Work\AI_Upscale_Tools')
import batch_png_to_blp1 as b2b
import cavity_relief_test as crt

SRC_ROOT = Path(r'D:\WC3_Work\HD_Mods\Custom_AI_HybridV2')
DST_ROOT = Path(r'D:\WC3_Work\HD_Mods\Custom_AI_HybridV3_Relief')

NORMAL_STRENGTH = 0.32
CAVITY_STRENGTH = 0.48
BLP_QUALITY = 88

# Excluded keywords inside textures\ (effects, particles, skies, water, shadows, splats, teamcolor)
FX_EXCLUDE_KEYWORDS = (
    'glow', 'star', 'cloud', 'smoke', 'dust', 'flame', 'fire', 'shockwave',
    'ribbon', 'lens', 'flare', 'beam', 'lightning', 'zap', 'spark', 'water',
    'ripple', 'rain', 'snow', 'blood', 'gutz', 'rune', 'aura', 'ring', 'grad',
    'black32', 'white', 'deathsmug', 'spell', 'fx', 'particle', 'sky', 'shadow',
    'splat', 'fog', 'mist', 'light', 'wave', 'generic', 'teamcolor', 'teamglow',
    'cinematic', 'weather',
)


def should_apply_relief(rel_str: str) -> bool:
    rl = rel_str.replace('/', '\\').lower()
    top = rl.split('\\', 1)[0]
    if top in ('buildings', 'units', 'doodads'):
        return True
    if top == 'textures':
        fname = Path(rl).name
        return not any(k in fname for k in FX_EXCLUDE_KEYWORDS)
    # terrainart, environment, ui, replaceabletextures, sharedmodels -> copy verbatim
    return False


def process_one(rel_str: str):
    rl = rel_str.replace('/', '\\').lower()
    if rl.startswith('ui\\minimap\\'):
        return ('skipped', rel_str, 'minimap_excluded', 0)

    src = SRC_ROOT / rel_str
    dst = DST_ROOT / rel_str
    dst.parent.mkdir(parents=True, exist_ok=True)

    if not should_apply_relief(rel_str):
        shutil.copy2(src, dst)
        return ('copied', rel_str, '', 0)

    try:
        im = Image.open(src).convert('RGBA')
        res = crt.apply_cavity_relief(im, NORMAL_STRENGTH, CAVITY_STRENGTH)
        blp_bytes, info = b2b.encode_blp1_jpeg(res, quality=BLP_QUALITY, orig_blp=src)
        dst.write_bytes(blp_bytes)
        alpha_kept = 1 if info.get('alpha_restored_from_orig') else 0
        return ('relief', rel_str, '', alpha_kept)
    except Exception as exc:
        # Fallback: copy original V2 verbatim so pack stays complete, log error
        shutil.copy2(src, dst)
        return ('error', rel_str, f'{type(exc).__name__}: {exc}', 0)


def main():
    t0 = time.time()
    all_files = sorted(
        str(p.relative_to(SRC_ROOT))
        for p in SRC_ROOT.rglob('*.blp')
        if p.is_file()
    )
    total = len(all_files)
    print(f'Found {total} BLP files in {SRC_ROOT} -> {DST_ROOT}')

    relief_cnt = 0
    copied_cnt = 0
    skipped_cnt = 0
    alpha_restored = 0
    errors = []

    with concurrent.futures.ProcessPoolExecutor() as ex:
        for i, res in enumerate(ex.map(process_one, all_files, chunksize=8), 1):
            status, rel, reason, ak = res
            if status == 'relief':
                relief_cnt += 1
                alpha_restored += ak
            elif status == 'copied':
                copied_cnt += 1
            elif status == 'skipped':
                skipped_cnt += 1
            else:
                errors.append({'file': rel, 'reason': reason})
            if i % 500 == 0 or i == total:
                print(
                    f'  Progress: {i}/{total} (relief={relief_cnt}, copied={copied_cnt}, skipped={skipped_cnt}, errors={len(errors)})',
                    flush=True,
                )

    elapsed = round(time.time() - t0, 2)
    report = {
        'pack': 'Custom_AI_HybridV3_Relief',
        'preset': 'cavitymed',
        'normal_strength': NORMAL_STRENGTH,
        'cavity_strength': CAVITY_STRENGTH,
        'blp_quality': BLP_QUALITY,
        'total': total,
        'relief_applied': relief_cnt,
        'copied_verbatim': copied_cnt,
        'skipped': skipped_cnt,
        'alpha_restored_from_orig': alpha_restored,
        'errors_count': len(errors),
        'elapsed_sec': elapsed,
        'errors_sample': errors[:40],
    }
    DST_ROOT.mkdir(parents=True, exist_ok=True)
    report_path = DST_ROOT / '_v3_relief_report.json'
    report_path.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'DONE in {elapsed}s: total={total}, relief={relief_cnt}, copied={copied_cnt}, skipped={skipped_cnt}, alpha_restored={alpha_restored}, errors={len(errors)}')
    print(f'Report: {report_path}')


if __name__ == '__main__':
    main()
