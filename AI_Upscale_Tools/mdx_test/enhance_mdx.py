import json
import math
import shutil
import struct
from collections import defaultdict
from pathlib import Path
from PIL import Image


def v_add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def v_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def v_cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def v_len(a):
    return math.sqrt(v_dot(a, a))


def v_norm(a, fallback=(0.0, 0.0, 1.0)):
    l = v_len(a)
    if l < 1e-8:
        return fallback
    return (a[0] / l, a[1] / l, a[2] / l)


def parse_top_chunks(data: bytes):
    assert data[:4] == b'MDLX', f"Invalid MDX magic: {data[:4]}"
    pos = 4
    chunks = []
    while pos + 8 <= len(data):
        tag = data[pos:pos+4].decode('ascii')
        size = struct.unpack_from('<I', data, pos+4)[0]
        payload = data[pos+8:pos+8+size]
        chunks.append((tag, payload))
        pos += 8 + size
    return chunks


def parse_textures(payload: bytes):
    textures = []
    for off in range(0, len(payload), 268):
        rep_id = struct.unpack_from('<I', payload, off)[0]
        name = payload[off+4:off+264].split(b'\x00', 1)[0].decode('utf-8', errors='replace')
        flags = struct.unpack_from('<I', payload, off+264)[0]
        textures.append({'rep_id': rep_id, 'path': name, 'flags': flags})
    return textures


def parse_materials(payload: bytes):
    # Each MTLS entry: inc_size(4), priorityPlane(4), flags(4), 'LAYS'(4), count(4), layers...
    pos = 0
    materials = []
    while pos < len(payload):
        inc = struct.unpack_from('<I', payload, pos)[0]
        mdata = payload[pos+4:pos+inc]
        pos += inc
        priority, flags = struct.unpack_from('<II', mdata, 0)
        assert mdata[8:12] == b'LAYS', f"Expected LAYS, got {mdata[8:12]}"
        lcount = struct.unpack_from('<I', mdata, 12)[0]
        lpos = 16
        layers = []
        for _ in range(lcount):
            linc = struct.unpack_from('<I', mdata, lpos)[0]
            ldata = mdata[lpos+4:lpos+linc]
            lpos += linc
            filter_mode, shading_flags, tex_id, tex_anim_id, coord_id, alpha = struct.unpack_from('<IIIIIf', ldata, 0)
            layers.append({
                'filter_mode': filter_mode,
                'shading_flags': shading_flags,
                'tex_id': tex_id,
                'coord_id': coord_id,
                'alpha': alpha,
            })
        materials.append({'priority': priority, 'flags': flags, 'layers': layers})
    return materials


def parse_geoset(gdata: bytes):
    pos = 0
    assert gdata[pos:pos+4] == b'VRTX'
    vcnt = struct.unpack_from('<I', gdata, pos+4)[0]
    pos += 8
    verts = [struct.unpack_from('<fff', gdata, pos + i*12) for i in range(vcnt)]
    pos += vcnt * 12

    assert gdata[pos:pos+4] == b'NRMS'
    ncnt = struct.unpack_from('<I', gdata, pos+4)[0]
    pos += 8
    norms = [struct.unpack_from('<fff', gdata, pos + i*12) for i in range(ncnt)]
    pos += ncnt * 12

    assert gdata[pos:pos+4] == b'PTYP'
    ptyp_cnt = struct.unpack_from('<I', gdata, pos+4)[0]
    pos += 8
    ptyp_bytes = gdata[pos:pos + ptyp_cnt * 4]
    pos += ptyp_cnt * 4

    assert gdata[pos:pos+4] == b'PCNT'
    pcnt_cnt = struct.unpack_from('<I', gdata, pos+4)[0]
    pos += 8
    pcnt_bytes = gdata[pos:pos + pcnt_cnt * 4]
    pos += pcnt_cnt * 4

    assert gdata[pos:pos+4] == b'PVTX'
    icnt = struct.unpack_from('<I', gdata, pos+4)[0]
    pos += 8
    indices = list(struct.unpack_from(f'<{icnt}H', gdata, pos))
    pos += icnt * 2

    assert gdata[pos:pos+4] == b'GNDX'
    gcnt = struct.unpack_from('<I', gdata, pos+4)[0]
    pos += 8
    gndx = list(gdata[pos:pos + gcnt])
    pos += gcnt

    assert gdata[pos:pos+4] == b'MTGC'
    mtgc_cnt = struct.unpack_from('<I', gdata, pos+4)[0]
    pos += 8
    mtgc_bytes = gdata[pos:pos + mtgc_cnt * 4]
    pos += mtgc_cnt * 4

    assert gdata[pos:pos+4] == b'MATS'
    mats_cnt = struct.unpack_from('<I', gdata, pos+4)[0]
    pos += 8
    mats_bytes = gdata[pos:pos + mats_cnt * 4]
    pos += mats_cnt * 4

    # materialId(4), selectionGroup(4), selectionFlags(4), bounds(28), numExtents(4), extents(28*n)
    mat_id = struct.unpack_from('<I', gdata, pos)[0]
    num_ext = struct.unpack_from('<I', gdata, pos + 40)[0]
    header_end = pos + 44 + num_ext * 28
    mid_header_bytes = gdata[pos:header_end]
    pos = header_end

    assert gdata[pos:pos+4] == b'UVAS'
    uvas_cnt = struct.unpack_from('<I', gdata, pos+4)[0]
    pos += 8
    uv_sets = []
    for _ in range(uvas_cnt):
        assert gdata[pos:pos+4] == b'UVBS'
        uvcnt = struct.unpack_from('<I', gdata, pos+4)[0]
        pos += 8
        uvs = [struct.unpack_from('<ff', gdata, pos + i*8) for i in range(uvcnt)]
        pos += uvcnt * 8
        uv_sets.append(uvs)

    assert pos == len(gdata), f"Trailing bytes in geoset: {len(gdata) - pos}"
    return {
        'verts': verts,
        'norms': norms,
        'ptyp_cnt': ptyp_cnt,
        'ptyp_bytes': ptyp_bytes,
        'pcnt_cnt': pcnt_cnt,
        'pcnt_bytes': pcnt_bytes,
        'indices': indices,
        'gndx': gndx,
        'mtgc_cnt': mtgc_cnt,
        'mtgc_bytes': mtgc_bytes,
        'mats_cnt': mats_cnt,
        'mats_bytes': mats_bytes,
        'mid_header_bytes': mid_header_bytes,
        'mat_id': mat_id,
        'uv_sets': uv_sets,
    }


def serialize_geoset(g: dict) -> bytes:
    parts = []
    vcnt = len(g['verts'])
    parts.append(b'VRTX' + struct.pack('<I', vcnt))
    parts.append(b''.join(struct.pack('<fff', *v) for v in g['verts']))

    ncnt = len(g['norms'])
    parts.append(b'NRMS' + struct.pack('<I', ncnt))
    parts.append(b''.join(struct.pack('<fff', *n) for n in g['norms']))

    parts.append(b'PTYP' + struct.pack('<I', g['ptyp_cnt']) + g['ptyp_bytes'])
    # Update PCNT if single triangle list
    if g['pcnt_cnt'] == 1:
        parts.append(b'PCNT' + struct.pack('<II', 1, len(g['indices'])))
    else:
        parts.append(b'PCNT' + struct.pack('<I', g['pcnt_cnt']) + g['pcnt_bytes'])

    icnt = len(g['indices'])
    parts.append(b'PVTX' + struct.pack('<I', icnt) + struct.pack(f'<{icnt}H', *g['indices']))

    gcnt = len(g['gndx'])
    parts.append(b'GNDX' + struct.pack('<I', gcnt) + bytes(g['gndx']))

    parts.append(b'MTGC' + struct.pack('<I', g['mtgc_cnt']) + g['mtgc_bytes'])
    parts.append(b'MATS' + struct.pack('<I', g['mats_cnt']) + g['mats_bytes'])
    parts.append(g['mid_header_bytes'])

    parts.append(b'UVAS' + struct.pack('<I', len(g['uv_sets'])))
    for uvs in g['uv_sets']:
        parts.append(b'UVBS' + struct.pack('<I', len(uvs)))
        parts.append(b''.join(struct.pack('<ff', *uv) for uv in uvs))

    body = b''.join(parts)
    return struct.pack('<I', len(body) + 4) + body


def parse_all_geosets(payload: bytes):
    pos = 0
    geosets = []
    while pos < len(payload):
        inc = struct.unpack_from('<I', payload, pos)[0]
        geosets.append(parse_geoset(payload[pos+4:pos+inc]))
        pos += inc
    return geosets


def smooth_normals_geoset(g: dict, angle_deg: float = 65.0) -> dict:
    """Area-weighted smooth normals across coincident vertices within angle threshold."""
    verts = g['verts']
    indices = g['indices']
    orig_norms = g['norms']
    cos_thresh = math.cos(math.radians(angle_deg))

    # Compute face normals (unnormalized = area-weighted)
    accum = [(0.0, 0.0, 0.0)] * len(verts)
    for t in range(0, len(indices), 3):
        i0, i1, i2 = indices[t], indices[t+1], indices[t+2]
        e1 = v_sub(verts[i1], verts[i0])
        e2 = v_sub(verts[i2], verts[i0])
        fn = v_cross(e1, e2)
        accum[i0] = v_add(accum[i0], fn)
        accum[i1] = v_add(accum[i1], fn)
        accum[i2] = v_add(accum[i2], fn)

    local_n = [v_norm(accum[i], orig_norms[i]) for i in range(len(verts))]

    # Group coincident vertices (rounded position)
    buckets = defaultdict(list)
    for i, v in enumerate(verts):
        key = (round(v[0], 2), round(v[1], 2), round(v[2], 2))
        buckets[key].append(i)

    out_norms = []
    for i, v in enumerate(verts):
        key = (round(v[0], 2), round(v[1], 2), round(v[2], 2))
        ni = local_n[i]
        s = accum[i]
        for j in buckets[key]:
            if j == i:
                continue
            if v_dot(ni, local_n[j]) >= cos_thresh:
                s = v_add(s, accum[j])
        out_norms.append(v_norm(s, ni))

    out = dict(g)
    out['norms'] = out_norms
    return out


def pn_subdivide_geoset(g: dict, alpha: float = 0.55) -> dict:
    """1-pass curved PN-Triangle subdivision preserving UVs, materials, and bone GNDX."""
    if len(g['indices']) < 12 or g['pcnt_cnt'] != 1:
        return smooth_normals_geoset(g, 65.0)
    # Check uint16 safety
    est_verts = len(g['verts']) + len(g['indices'])
    if est_verts > 60000:
        return smooth_normals_geoset(g, 65.0)

    # First smooth normals so curvature is clean across seams
    g_sm = smooth_normals_geoset(g, 65.0)
    verts = list(g_sm['verts'])
    norms = list(g_sm['norms'])
    gndx = list(g_sm['gndx'])
    uv_sets = [list(u) for u in g_sm['uv_sets']]
    indices = g_sm['indices']

    def pos_key(p):
        return (round(p[0], 2), round(p[1], 2), round(p[2], 2))

    # Pre-compute average normal per 3D position so duplicate seam vertices get identical PN midpoint positions
    pos_norm_accum = defaultdict(lambda: (0.0, 0.0, 0.0))
    for v, n in zip(verts, norms):
        pk = pos_key(v)
        pos_norm_accum[pk] = v_add(pos_norm_accum[pk], n)
    pos_norm = {pk: v_norm(s) for pk, s in pos_norm_accum.items()}

    # Detect open boundary edges (by welded 3D position) so border curves stay flush with neighboring parts
    pos_edge_counts = defaultdict(int)
    for t in range(0, len(indices), 3):
        pk_a, pk_b, pk_c = pos_key(verts[indices[t]]), pos_key(verts[indices[t+1]]), pos_key(verts[indices[t+2]])
        for pa, pb in ((pk_a, pk_b), (pk_b, pk_c), (pk_c, pk_a)):
            pos_edge_counts[(min(pa, pb), max(pa, pb))] += 1

    edge_cache = {}
    edge_pos_cache = {}

    def get_midpoint(a: int, b: int) -> int:
        key = (min(a, b), max(a, b))
        mid_gndx = min(gndx[a], gndx[b])
        if key in edge_cache:
            # Verify UV/GNDX compatibility across seam; if UVs differ, create a dedicated midpoint
            cand = edge_cache[key]
            ua = uv_sets[0][a]
            ub = uv_sets[0][b]
            mid_uv = ((ua[0] + ub[0]) * 0.5, (ua[1] + ub[1]) * 0.5)
            cuv = uv_sets[0][cand]
            if abs(mid_uv[0] - cuv[0]) < 1e-4 and abs(mid_uv[1] - cuv[1]) < 1e-4 and gndx[cand] == mid_gndx:
                return cand

        p0, p1 = verts[a], verts[b]
        pk0, pk1 = pos_key(p0), pos_key(p1)
        epk = (min(pk0, pk1), max(pk0, pk1))
        if epk in edge_pos_cache:
            pos = edge_pos_cache[epk]
        elif pos_edge_counts[epk] == 1:
            # Keep open boundary edges straight so neighboring geosets/plates never show gaps
            pos = v_mul(v_add(p0, p1), 0.5)
            edge_pos_cache[epk] = pos
        else:
            n0, n1 = pos_norm[pk0], pos_norm[pk1]
            # Only curve smoothly if both welded normals are compatible (avoid blowing up sharp edges)
            if v_dot(n0, n1) > 0.25:
                p21 = v_add(v_mul(p0, 2.0), p1)
                w01 = v_dot(v_sub(p1, p0), n0)
                b210 = v_mul(v_sub(p21, v_mul(n0, w01)), 1.0 / 3.0)

                p12 = v_add(v_mul(p1, 2.0), p0)
                w10 = v_dot(v_sub(p0, p1), n1)
                b120 = v_mul(v_sub(p12, v_mul(n1, w10)), 1.0 / 3.0)

                pn_mid = v_add(v_mul(p0, 0.125), v_add(v_mul(b210, 0.375), v_add(v_mul(b120, 0.375), v_mul(p1, 0.125))))
                lin_mid = v_mul(v_add(p0, p1), 0.5)
                pos = v_add(v_mul(lin_mid, 1.0 - alpha), v_mul(pn_mid, alpha))
            else:
                pos = v_mul(v_add(p0, p1), 0.5)
            edge_pos_cache[epk] = pos

        nrm = v_norm(v_add(norms[a], norms[b]), norms[a])
        new_idx = len(verts)
        verts.append(pos)
        norms.append(nrm)
        gndx.append(mid_gndx)
        for uvs in uv_sets:
            ua, ub = uvs[a], uvs[b]
            uvs.append(((ua[0] + ub[0]) * 0.5, (ua[1] + ub[1]) * 0.5))

        if key not in edge_cache:
            edge_cache[key] = new_idx
        return new_idx

    new_indices = []
    for t in range(0, len(indices), 3):
        i0, i1, i2 = indices[t], indices[t+1], indices[t+2]
        m01 = get_midpoint(i0, i1)
        m12 = get_midpoint(i1, i2)
        m20 = get_midpoint(i2, i0)
        new_indices.extend([
            i0, m01, m20,
            m01, i1, m12,
            m20, m12, i2,
            m01, m12, m20,
        ])

    if len(verts) > 65535:
        return g_sm

    out = dict(g)
    out['verts'] = verts
    out['norms'] = norms
    out['gndx'] = gndx
    out['uv_sets'] = uv_sets
    out['indices'] = new_indices
    return smooth_normals_geoset(out, 65.0)


def taubin_smooth_geoset(g: dict, iterations: int = 3, lam: float = 0.55, mu: float = -0.53, protect_boundaries: bool = True, crease_cos: float = -1.0, extra_locked_pos: set | None = None) -> dict:
    """Position-welded Taubin smoothing: rounds angular corners WITHOUT shrinking or tearing UV seams."""
    verts = list(g['verts'])
    indices = g['indices']
    n_verts = len(verts)

    # Weld vertices sharing identical rounded position so UV/normal seams never split open
    pos_to_rep = {}
    rep_of = [0] * n_verts
    rep_members = defaultdict(list)
    for i, v in enumerate(verts):
        key = (round(v[0], 2), round(v[1], 2), round(v[2], 2))
        if key not in pos_to_rep:
            pos_to_rep[key] = i
        r = pos_to_rep[key]
        rep_of[i] = r
        rep_members[r].append(i)

    # Build welded adjacency + edge face count (to detect open boundary edges)
    adj = defaultdict(set)
    edge_tris = defaultdict(int)
    tri_norms = {}
    edge_tri_norms = defaultdict(list)
    for t in range(0, len(indices), 3):
        a, b, c = rep_of[indices[t]], rep_of[indices[t+1]], rep_of[indices[t+2]]
        if a == b or b == c or c == a:
            continue
        fn = v_norm(v_cross(v_sub(verts[b], verts[a]), v_sub(verts[c], verts[a])))
        for u, w in ((a, b), (b, c), (c, a)):
            adj[u].add(w)
            adj[w].add(u)
            ek = (min(u, w), max(u, w))
            edge_tris[ek] += 1
            if crease_cos > -0.99:
                edge_tri_norms[ek].append(fn)

    locked = set()
    if protect_boundaries:
        for (u, w), cnt in edge_tris.items():
            if cnt == 1:
                locked.add(u)
                locked.add(w)
    if crease_cos > -0.99:
        for (u, w), fns in edge_tri_norms.items():
            if len(fns) == 2 and v_dot(fns[0], fns[1]) < crease_cos:
                locked.add(u)
                locked.add(w)
    if extra_locked_pos:
        for r in rep_members:
            v = verts[r]
            if (round(v[0], 2), round(v[1], 2), round(v[2], 2)) in extra_locked_pos:
                locked.add(r)

    rep_pos = {r: verts[r] for r in rep_members}
    unique_reps = list(rep_members.keys())

    def laplace_step(factor: float):
        new_pos = {}
        for r in unique_reps:
            if r in locked or not adj[r]:
                new_pos[r] = rep_pos[r]
                continue
            nbrs = adj[r]
            avg = (0.0, 0.0, 0.0)
            for nb in nbrs:
                avg = v_add(avg, rep_pos[nb])
            avg = v_mul(avg, 1.0 / len(nbrs))
            delta = v_sub(avg, rep_pos[r])
            new_pos[r] = v_add(rep_pos[r], v_mul(delta, factor))
        return new_pos

    for _ in range(iterations):
        rep_pos = laplace_step(lam)
        rep_pos = laplace_step(mu)

    out_verts = [rep_pos[rep_of[i]] for i in range(n_verts)]
    out = dict(g)
    out['verts'] = out_verts
    return out


def loop_strong_geoset(g: dict, is_building: bool = False) -> dict:
    """Aggressive automatic enhancement: strong PN subdivision + welded Taubin smoothing + smooth normals."""
    if len(g['indices']) < 12 or g['pcnt_cnt'] != 1:
        return smooth_normals_geoset(g, 80.0 if not is_building else 60.0)

    # Strong curved subdivision (alpha=1.0 for characters, 0.85 for buildings)
    alpha = 0.85 if is_building else 1.0
    sub = pn_subdivide_geoset(g, alpha=alpha)

    # Position-welded Taubin smoothing with locked open boundaries (prevents holes/gaps at seams & borders)
    if is_building:
        sm = taubin_smooth_geoset(sub, iterations=2, lam=0.45, mu=-0.43, protect_boundaries=True, crease_cos=0.35)
        return smooth_normals_geoset(sm, 60.0)
    else:
        sm = taubin_smooth_geoset(sub, iterations=3, lam=0.48, mu=-0.45, protect_boundaries=True, crease_cos=-1.0)
        return smooth_normals_geoset(sm, 80.0)


def detect_hard_edges(verts, indices, crease_cos: float):
    """Detect welded hard edges (dihedral angle above threshold, open boundaries, non-manifold)."""
    def pos_key(p):
        return (round(p[0], 2), round(p[1], 2), round(p[2], 2))

    edge_tri_norms = defaultdict(list)
    for t in range(0, len(indices), 3):
        i0, i1, i2 = indices[t], indices[t+1], indices[t+2]
        p0, p1, p2 = verts[i0], verts[i1], verts[i2]
        fn = v_norm(v_cross(v_sub(p1, p0), v_sub(p2, p0)))
        pk0, pk1, pk2 = pos_key(p0), pos_key(p1), pos_key(p2)
        if pk0 == pk1 or pk1 == pk2 or pk2 == pk0:
            continue
        for pa, pb in ((pk0, pk1), (pk1, pk2), (pk2, pk0)):
            ek = (min(pa, pb), max(pa, pb))
            edge_tri_norms[ek].append(fn)

    hard_edges = set()
    hard_pos = set()
    for ek, fns in edge_tri_norms.items():
        is_hard = False
        if len(fns) != 2:
            # Open boundary (1) or non-manifold (>2)
            is_hard = True
        elif v_dot(fns[0], fns[1]) < crease_cos:
            is_hard = True
        if is_hard:
            hard_edges.add(ek)
            hard_pos.add(ek[0])
            hard_pos.add(ek[1])

    # Also build hard_verts as vertex indices touching any hard edge
    hard_verts = {i for i, v in enumerate(verts) if pos_key(v) in hard_pos}
    return hard_edges, hard_pos, hard_verts


def pn_subdivide_sharp(g: dict, alpha: float, crease_cos: float) -> dict:
    """1-pass welded PN-Triangle subdivision that strictly keeps hard edges, boundaries, and flat planes straight."""
    if len(g['indices']) < 12 or g['pcnt_cnt'] != 1:
        return smooth_normals_geoset(g, math.degrees(math.acos(max(-1.0, min(1.0, crease_cos)))))
    est_verts = len(g['verts']) + len(g['indices'])
    if est_verts > 60000:
        return smooth_normals_geoset(g, math.degrees(math.acos(max(-1.0, min(1.0, crease_cos)))))

    angle_deg = math.degrees(math.acos(max(-1.0, min(1.0, crease_cos))))
    g_sm = smooth_normals_geoset(g, angle_deg)
    verts = list(g_sm['verts'])
    norms = list(g_sm['norms'])
    gndx = list(g_sm['gndx'])
    uv_sets = [list(u) for u in g_sm['uv_sets']]
    indices = g_sm['indices']

    def pos_key(p):
        return (round(p[0], 2), round(p[1], 2), round(p[2], 2))

    hard_edges, hard_pos, _ = detect_hard_edges(verts, indices, crease_cos)

    # Welded face-area-weighted normals per 3D position (only safe for non-hard edges)
    pos_norm_accum = defaultdict(lambda: (0.0, 0.0, 0.0))
    for t in range(0, len(indices), 3):
        i0, i1, i2 = indices[t], indices[t+1], indices[t+2]
        fn = v_cross(v_sub(verts[i1], verts[i0]), v_sub(verts[i2], verts[i0]))
        for idx in (i0, i1, i2):
            pk = pos_key(verts[idx])
            pos_norm_accum[pk] = v_add(pos_norm_accum[pk], fn)
    pos_norm = {pk: v_norm(s) for pk, s in pos_norm_accum.items()}

    edge_cache = {}
    edge_pos_cache = {}

    def get_midpoint(a: int, b: int) -> int:
        key = (min(a, b), max(a, b))
        mid_gndx = min(gndx[a], gndx[b])
        if key in edge_cache:
            cand = edge_cache[key]
            ua = uv_sets[0][a]
            ub = uv_sets[0][b]
            mid_uv = ((ua[0] + ub[0]) * 0.5, (ua[1] + ub[1]) * 0.5)
            cuv = uv_sets[0][cand]
            if abs(mid_uv[0] - cuv[0]) < 1e-4 and abs(mid_uv[1] - cuv[1]) < 1e-4 and gndx[cand] == mid_gndx:
                return cand

        p0, p1 = verts[a], verts[b]
        pk0, pk1 = pos_key(p0), pos_key(p1)
        epk = (min(pk0, pk1), max(pk0, pk1))
        if epk in edge_pos_cache:
            pos = edge_pos_cache[epk]
        elif epk in hard_edges:
            # Strictly linear midpoint for any hard edge or boundary (per-edge lock so smooth neighbors still curve)
            pos = v_mul(v_add(p0, p1), 0.5)
            edge_pos_cache[epk] = pos
        else:
            n0, n1 = pos_norm[pk0], pos_norm[pk1]
            if v_dot(n0, n1) >= min(crease_cos, 0.35):
                p21 = v_add(v_mul(p0, 2.0), p1)
                w01 = v_dot(v_sub(p1, p0), n0)
                b210 = v_mul(v_sub(p21, v_mul(n0, w01)), 1.0 / 3.0)

                p12 = v_add(v_mul(p1, 2.0), p0)
                w10 = v_dot(v_sub(p0, p1), n1)
                b120 = v_mul(v_sub(p12, v_mul(n1, w10)), 1.0 / 3.0)

                pn_mid = v_add(v_mul(p0, 0.125), v_add(v_mul(b210, 0.375), v_add(v_mul(b120, 0.375), v_mul(p1, 0.125))))
                lin_mid = v_mul(v_add(p0, p1), 0.5)
                pos = v_add(v_mul(lin_mid, 1.0 - alpha), v_mul(pn_mid, alpha))
            else:
                pos = v_mul(v_add(p0, p1), 0.5)
            edge_pos_cache[epk] = pos

        nrm = v_norm(v_add(norms[a], norms[b]), norms[a])
        new_idx = len(verts)
        verts.append(pos)
        norms.append(nrm)
        gndx.append(mid_gndx)
        for uvs in uv_sets:
            ua, ub = uvs[a], uvs[b]
            uvs.append(((ua[0] + ub[0]) * 0.5, (ua[1] + ub[1]) * 0.5))

        if key not in edge_cache:
            edge_cache[key] = new_idx
        return new_idx

    new_indices = []
    for t in range(0, len(indices), 3):
        i0, i1, i2 = indices[t], indices[t+1], indices[t+2]
        m01 = get_midpoint(i0, i1)
        m12 = get_midpoint(i1, i2)
        m20 = get_midpoint(i2, i0)
        new_indices.extend([
            i0, m01, m20,
            m01, i1, m12,
            m20, m12, i2,
            m01, m12, m20,
        ])

    if len(verts) > 65535:
        return g_sm

    out = dict(g)
    out['verts'] = verts
    out['norms'] = norms
    out['gndx'] = gndx
    out['uv_sets'] = uv_sets
    out['indices'] = new_indices
    return out


def sharp_aware_geoset(g: dict, is_building: bool = False) -> dict:
    """Sharp-Aware V2: locks hard edges (boxes/weapons/beams/roofs) while smoothing genuine curved surfaces."""
    if len(g['indices']) < 12 or g['pcnt_cnt'] != 1:
        return smooth_normals_geoset(g, 45.0 if is_building else 65.0)

    if is_building:
        # 48 deg lock for buildings/doodads — keeps walls (90 deg), beams, and roof ridges (55-75 deg) crisp; zero Taubin
        crease_cos = math.cos(math.radians(48.0))
        sub = pn_subdivide_sharp(g, alpha=0.45, crease_cos=crease_cos)
        return smooth_normals_geoset(sub, 45.0)
    else:
        # 68 deg lock for units — keeps 90 deg props (hammer, book, crates) crisp while rounding 60 deg organic forms
        crease_cos = math.cos(math.radians(68.0))
        _, orig_hard_pos, _ = detect_hard_edges(g['verts'], g['indices'], crease_cos)
        sub = pn_subdivide_sharp(g, alpha=0.80, crease_cos=crease_cos)
        sm = taubin_smooth_geoset(sub, iterations=2, lam=0.45, mu=-0.42, protect_boundaries=True, crease_cos=crease_cos, extra_locked_pos=orig_hard_pos)
        return smooth_normals_geoset(sm, 65.0)


def rebuild_mdx(chunks, new_geosets) -> bytes:
    out = [b'MDLX']
    for tag, payload in chunks:
        if tag == 'GEOS':
            geo_payload = b''.join(serialize_geoset(g) for g in new_geosets)
            out.append(b'GEOS' + struct.pack('<I', len(geo_payload)) + geo_payload)
        else:
            out.append(tag.encode('ascii') + struct.pack('<I', len(payload)) + payload)
    return b''.join(out)


def matches_main_tex(tex_entry: dict, main_tex_substr: str) -> bool:
    if main_tex_substr.startswith('rep:'):
        return tex_entry['rep_id'] == int(main_tex_substr.split(':', 1)[1])
    return bool(tex_entry['path']) and main_tex_substr.lower() in tex_entry['path'].lower()


def export_web_json(geosets, textures, materials, out_path: Path, main_tex_substr: str):
    # Find which material IDs map to the main diffuse texture (and mark team-color / emissive / alpha)
    mat_info = []
    for m in materials:
        tex_paths = []
        is_main = False
        is_team = False
        blend = 0
        for layer in m['layers']:
            t = textures[layer['tex_id']] if layer['tex_id'] < len(textures) else None
            if t:
                if t['path']:
                    tex_paths.append(t['path'])
                if matches_main_tex(t, main_tex_substr):
                    is_main = True
                if t['rep_id'] == 1:
                    is_team = True
                blend = layer['filter_mode']
        mat_info.append({'is_main': is_main, 'is_team': is_team, 'blend': blend, 'tex_paths': tex_paths})

    exported = []
    all_pts = []
    for gi, g in enumerate(geosets):
        mi = mat_info[g['mat_id']] if g['mat_id'] < len(mat_info) else {'is_main': False, 'is_team': False, 'blend': 0, 'tex_paths': []}
        verts_flat = [round(c, 3) for v in g['verts'] for c in v]
        norms_flat = [round(c, 4) for n in g['norms'] for c in n]
        uvs_flat = [round(c, 4) for uv in g['uv_sets'][0] for c in uv] if g['uv_sets'] else []
        exported.append({
            'id': gi,
            'matId': g['mat_id'],
            'isMain': mi['is_main'],
            'isTeam': mi['is_team'],
            'blend': mi['blend'],
            'tex': mi['tex_paths'][0] if mi['tex_paths'] else '',
            'vertCount': len(g['verts']),
            'triCount': len(g['indices']) // 3,
            'positions': verts_flat,
            'normals': norms_flat,
            'uvs': uvs_flat,
            'indices': g['indices'],
        })
        if mi['is_main'] or len(g['indices']) >= 36:
            all_pts.extend(g['verts'])

    if not all_pts:
        all_pts = [v for g in geosets for v in g['verts']]
    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    zs = [p[2] for p in all_pts]
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    cz = (min(zs) + max(zs)) * 0.5
    radius = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)) * 0.5

    payload = {
        'bounds': {'center': [round(cx, 2), round(cy, 2), round(cz, 2)], 'radius': round(max(radius, 1.0), 2)},
        'totalVerts': sum(g['vertCount'] for g in exported),
        'totalTris': sum(g['triCount'] for g in exported),
        'geosetCount': len(exported),
        'geosets': exported,
    }
    out_path.write_text(json.dumps(payload, separators=(',', ':')), encoding='utf-8')


def decode_blp_to_png(blp_path: Path, out_png: Path):
    img = Image.open(blp_path).convert('RGBA')
    img.save(out_png)
    return img.size


def process_model(spec: dict, review_models_dir: Path, out_mdx_root: Path):
    name = spec['name']
    slug = spec['id']
    rel_game_path = spec['rel_game_path']
    main_tex_substr = spec['main_tex_substr']
    is_building = spec['is_building']
    orig_blp = Path(spec['orig_blp'])
    hybrid_v2_blp = Path(spec['hybrid_v2_blp'])

    orig_path = Path(r'D:\WC3_Work\AI_Upscale_Tools\mdx_test\orig') / f'{name}.mdx'
    data = orig_path.read_bytes()
    chunks = parse_top_chunks(data)
    geos_payload = dict(chunks)['GEOS']
    texs_payload = dict(chunks)['TEXS']
    mtls_payload = dict(chunks)['MTLS']

    textures = parse_textures(texs_payload)
    materials = parse_materials(mtls_payload)
    geosets_orig = parse_all_geosets(geos_payload)

    # Identify which geosets use the main mesh texture (safe to subdivide)
    main_mat_ids = set()
    for mid, m in enumerate(materials):
        for l in m['layers']:
            if l['tex_id'] < len(textures) and matches_main_tex(textures[l['tex_id']], main_tex_substr):
                main_mat_ids.add(mid)

    geosets_smooth = [smooth_normals_geoset(g, 65.0) for g in geosets_orig]
    geosets_subdiv = [
        pn_subdivide_geoset(g, 0.55) if (g['mat_id'] in main_mat_ids or len(g['indices']) >= 36) else smooth_normals_geoset(g, 65.0)
        for g in geosets_orig
    ]
    geosets_loop = [
        loop_strong_geoset(g, is_building=is_building) if (g['mat_id'] in main_mat_ids or len(g['indices']) >= 36) else smooth_normals_geoset(g, 65.0)
        for g in geosets_orig
    ]
    geosets_sharp = [
        sharp_aware_geoset(g, is_building=is_building) if (g['mat_id'] in main_mat_ids or len(g['indices']) >= 36) else smooth_normals_geoset(g, 40.0 if is_building else 55.0)
        for g in geosets_orig
    ]

    # Save MDX variants
    for variant, geos in (('smooth', geosets_smooth), ('subdiv_pn', geosets_subdiv), ('loop_strong', geosets_loop), ('sharp_v2', geosets_sharp)):
        vdir = out_mdx_root / variant / Path(rel_game_path).parent
        vdir.mkdir(parents=True, exist_ok=True)
        out_mdx = out_mdx_root / variant / rel_game_path
        out_bytes = rebuild_mdx(chunks, geos)
        out_mdx.write_bytes(out_bytes)
        print(f"  [{variant}] {out_mdx.name}: {len(out_bytes)} bytes, "
              f"{sum(len(g['verts']) for g in geos)} verts, {sum(len(g['indices'])//3 for g in geos)} tris")

    # Export JSON meshes for WebGL viewer
    model_web_dir = review_models_dir / slug
    model_web_dir.mkdir(parents=True, exist_ok=True)
    export_web_json(geosets_orig, textures, materials, model_web_dir / 'orig.json', main_tex_substr)
    export_web_json(geosets_smooth, textures, materials, model_web_dir / 'smooth.json', main_tex_substr)
    export_web_json(geosets_subdiv, textures, materials, model_web_dir / 'subdiv_pn.json', main_tex_substr)
    export_web_json(geosets_loop, textures, materials, model_web_dir / 'loop_strong.json', main_tex_substr)
    export_web_json(geosets_sharp, textures, materials, model_web_dir / 'sharp_v2.json', main_tex_substr)

    # Decode original and Hybrid V2 BLP textures to PNG
    orig_size = decode_blp_to_png(orig_blp, model_web_dir / 'texture_orig.png')
    hv2_size = decode_blp_to_png(hybrid_v2_blp, model_web_dir / 'texture_hybrid_v2.png')
    print(f"  [textures] orig={orig_size} -> hybrid_v2={hv2_size}")

    return {
        'id': slug,
        'label': spec['label'],
        'category': spec['category'],
        'gamePath': f'war3.w3mod\\{rel_game_path}',
        'defaultVariant': spec.get('default_variant', 'loop_strong'),
        'blackTransparent': spec.get('black_transparent', False),
        'texture': f'/models/{slug}/texture_hybrid_v2.png',
        'textures': [
            {'key': 'orig', 'label': 'Originale (BLP)', 'url': f'/models/{slug}/texture_orig.png'},
            {'key': 'hybrid_v2', 'label': 'HD Hybride V2', 'url': f'/models/{slug}/texture_hybrid_v2.png'},
            {'key': 'none', 'label': 'Aucune (couleur unie)', 'url': ''},
        ],
        'variants': [
            {'key': 'orig', 'label': 'Original (1.31.1)', 'url': f'/models/{slug}/orig.json'},
            {'key': 'smooth', 'label': 'Normales lissées', 'url': f'/models/{slug}/smooth.json'},
            {'key': 'subdiv_pn', 'label': 'PN-Subdiv ×4 (léger)', 'url': f'/models/{slug}/subdiv_pn.json'},
            {'key': 'loop_strong', 'label': 'PN + Taubin fort (×4)', 'url': f'/models/{slug}/loop_strong.json'},
            {'key': 'sharp_v2', 'label': 'Sharp-Aware V2', 'url': f'/models/{slug}/sharp_v2.json'},
        ],
    }


MODELS = [
    {
        'name': 'Rifleman',
        'id': 'rifleman',
        'label': 'Rifleman (Fusilier)',
        'category': 'Humain · Unité',
        'rel_game_path': r'units\human\rifleman\rifleman.mdx',
        'main_tex_substr': 'rifleman.blp',
        'is_building': False,
        'orig_blp': r'D:\WC3_Work\AI_Upscale_Tools\extracted_blp\units\rifleman.blp',
        'hybrid_v2_blp': r'D:\WC3_Work\HD_Mods\Custom_AI_HybridV2\units\human\rifleman\rifleman.blp',
    },
    {
        'name': 'Rifleman_Portrait',
        'id': 'rifleman_portrait',
        'label': 'Rifleman (Portrait)',
        'category': 'Humain · Portrait',
        'rel_game_path': r'units\human\rifleman\rifleman_portrait.mdx',
        'main_tex_substr': 'rifleman.blp',
        'is_building': False,
        'orig_blp': r'D:\WC3_Work\AI_Upscale_Tools\extracted_blp\units\rifleman.blp',
        'hybrid_v2_blp': r'D:\WC3_Work\HD_Mods\Custom_AI_HybridV2\units\human\rifleman\rifleman.blp',
    },
    {
        'name': 'Footman',
        'id': 'footman',
        'label': 'Footman (Fantassin)',
        'category': 'Humain · Unité',
        'rel_game_path': r'units\human\footman\footman.mdx',
        'main_tex_substr': 'footman.blp',
        'is_building': False,
        'orig_blp': r'D:\WC3_Work\AI_Upscale_Tools\extracted_blp\textures\footman.blp',
        'hybrid_v2_blp': r'D:\WC3_Work\HD_Mods\Custom_AI_HybridV2\textures\footman.blp',
    },
    {
        'name': 'HeroPaladin',
        'id': 'heropaladin',
        'label': 'Paladin',
        'category': 'Humain · Héros',
        'rel_game_path': r'units\human\heropaladin\heropaladin.mdx',
        'main_tex_substr': 'heropaladin.blp',
        'is_building': False,
        'default_variant': 'sharp_v2',
        'orig_blp': r'D:\WC3_Work\AI_Upscale_Tools\extracted_blp\units\heropaladin.blp',
        'hybrid_v2_blp': r'D:\WC3_Work\HD_Mods\Custom_AI_HybridV2\units\human\heropaladin\heropaladin.blp',
    },
    {
        'name': 'Grunt',
        'id': 'grunt',
        'label': 'Grunt',
        'category': 'Orc · Unité',
        'rel_game_path': r'units\orc\grunt\grunt.mdx',
        'main_tex_substr': 'grunt.blp',
        'is_building': False,
        'orig_blp': r'D:\WC3_Work\AI_Upscale_Tools\extracted_blp\units\grunt.blp',
        'hybrid_v2_blp': r'D:\WC3_Work\HD_Mods\Custom_AI_HybridV2\units\orc\grunt\grunt.blp',
    },
    {
        'name': 'Huntress',
        'id': 'huntress',
        'label': 'Huntress (Chasseresse)',
        'category': 'Elfe de la nuit · Unité',
        'rel_game_path': r'units\nightelf\huntress\huntress.mdx',
        'main_tex_substr': 'sentinel.blp',
        'is_building': False,
        'orig_blp': r'D:\WC3_Work\AI_Upscale_Tools\extracted_blp\textures\sentinel.blp',
        'hybrid_v2_blp': r'D:\WC3_Work\HD_Mods\Custom_AI_HybridV2\textures\sentinel.blp',
    },
    {
        'name': 'Acolyte',
        'id': 'acolyte',
        'label': 'Acolyte',
        'category': 'Mort-vivant · Ouvrier',
        'rel_game_path': r'units\undead\acolyte\acolyte.mdx',
        'main_tex_substr': 'acolyte.blp',
        'is_building': False,
        'orig_blp': r'D:\WC3_Work\AI_Upscale_Tools\extracted_blp\textures\acolyte.blp',
        'hybrid_v2_blp': r'D:\WC3_Work\HD_Mods\Custom_AI_HybridV2\textures\acolyte.blp',
    },
    {
        'name': 'FrostWyrm',
        'id': 'frostwyrm',
        'label': 'Frost Wyrm (Wyrm de givre)',
        'category': 'Mort-vivant · Volant',
        'rel_game_path': r'units\undead\frostwyrm\frostwyrm.mdx',
        'main_tex_substr': 'frostwyrm.blp',
        'is_building': False,
        'orig_blp': r'D:\WC3_Work\AI_Upscale_Tools\extracted_blp\units\frostwyrm.blp',
        'hybrid_v2_blp': r'D:\WC3_Work\HD_Mods\Custom_AI_HybridV2\units\undead\frostwyrm\frostwyrm.blp',
    },
    {
        'name': 'TownHall',
        'id': 'townhall',
        'label': 'Town Hall (Hôtel de ville)',
        'category': 'Humain · Bâtiment',
        'rel_game_path': r'buildings\human\townhall\townhall.mdx',
        'main_tex_substr': 'townhallcastlekeep.blp',
        'is_building': True,
        'default_variant': 'sharp_v2',
        'orig_blp': r'D:\WC3_Work\AI_Upscale_Tools\extracted_blp\buildings\townhallcastlekeep.blp',
        'hybrid_v2_blp': r'D:\WC3_Work\HD_Mods\Custom_AI_HybridV2\buildings\human\townhall\townhallcastlekeep.blp',
    },
    {
        'name': 'AltarOfKings',
        'id': 'altarofkings',
        'label': 'Altar of Kings (Autel)',
        'category': 'Humain · Bâtiment',
        'rel_game_path': r'buildings\human\altarofkings\altarofkings.mdx',
        'main_tex_substr': 'altarofkings.blp',
        'is_building': True,
        'default_variant': 'sharp_v2',
        'orig_blp': r'D:\WC3_Work\AI_Upscale_Tools\extracted_blp\buildings\altarofkings.blp',
        'hybrid_v2_blp': r'D:\WC3_Work\HD_Mods\Custom_AI_HybridV2\buildings\human\altarofkings\altarofkings.blp',
    },
    {
        'name': 'MoonWell',
        'id': 'moonwell',
        'label': 'Moon Well (Puits de lune)',
        'category': 'Elfe de la nuit · Bâtiment',
        'rel_game_path': r'buildings\nightelf\moonwell\moonwell.mdx',
        'main_tex_substr': 'moonwell.blp',
        'is_building': True,
        'orig_blp': r'D:\WC3_Work\AI_Upscale_Tools\extracted_blp\buildings\moonwell.blp',
        'hybrid_v2_blp': r'D:\WC3_Work\HD_Mods\Custom_AI_HybridV2\buildings\nightelf\moonwell\moonwell.blp',
    },
    {
        'name': 'AshenTree0',
        'id': 'ashentree0',
        'label': 'Ashenvale Tree (Arbre)',
        'category': 'Décor · Doodad',
        'rel_game_path': r'doodads\terrain\ashentree\ashentree0.mdx',
        'main_tex_substr': 'rep:32',
        'is_building': True,
        'default_variant': 'loop_strong',
        'black_transparent': True,
        'orig_blp': r'D:\WC3_Work\AI_Upscale_Tools\extracted_blp\replaceabletextures\ashentree.blp',
        'hybrid_v2_blp': r'D:\WC3_Work\HD_Mods\Custom_AI_HybridV2\replaceabletextures\ashenvaletree\ashentree.blp',
    },
]


def main():
    review_models_dir = Path(r'D:\WC3_Work\AI_Upscale_Tools\review\models')
    out_mdx_root = Path(r'D:\WC3_Work\AI_Upscale_Tools\mdx_test\out')

    manifest = []
    for spec in MODELS:
        print(f"Processing {spec['name']}...")
        manifest.append(process_model(spec, review_models_dir, out_mdx_root))

    (review_models_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(f"Done! Exported {len(manifest)} models to {review_models_dir}")


if __name__ == '__main__':
    main()
