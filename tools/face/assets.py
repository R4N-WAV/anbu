"""Render the Anbu 2 plugin face (design 'Two-tone', owner 2026-12-13) into the plugin's image assets.

Writes Resources/face/*.jpg|png (2 px per design unit) and Source/FaceAssets.h (geometry for the editor).
  bg.jpg             the whole face at rest: knobs at their defaults, buttons up, lamps off, no needle, no glass
  knob_<id>.jpg      filmstrip of a knob (one frame per step), square crops around the knob
  btn_<id>.png       a latched (down) button, round crop with alpha
  lamp_<id>.png      a lit lamp with its spill, square crop with a soft round alpha
  pivot.png          the meter's pivot cover (drawn over the live needle)
  glass.png          the meter glass sheen (drawn over the needle)
usage: python3 assets.py <render_rig> <work dir> [parts...]   parts: bg knobs buttons lamps meter header (default all)
"""
import math, os, sys
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import studies3 as T  # noqa: E402
from studies3 import hw, Scene  # noqa: E402
import studies as S  # noqa: E402

# crops: a part outside the rendered region gets an empty selection instead of None (the study builders assume
# the whole face is rendered)
_grid = hw.Scene.grid
def _safe_grid(self, x0, y0, x1, y1):
    g = _grid(self, x0, y0, x1, y1)
    if g is None:
        e = np.zeros((0, 0), np.float32)
        return (slice(0, 0), slice(0, 0)), e, e
    return g
hw.Scene.grid = _safe_grid

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'Resources', 'face')
HDR = os.path.join(ROOT, 'Source', 'FaceAssets.h')
KO = hw.K_OUT
SAMPLES = int(os.environ.get('SAMPLES', 96))         # beta.2: 96 for sprites (was 32), 160 for the face, 64 per knob frame
BG_SAMPLES = int(os.environ.get('BG_SAMPLES', 160))
KNOB_SAMPLES = int(os.environ.get('KNOB_SAMPLES', 64))
VARIANT = os.environ.get('ANBU_FACE', 'twotone')   # owner 2026-12-13: "I actually meant Two-Tone"
W, H = T.W, T.H

KNOBS = {  # id: cx, cy, D, frames, default (0..1), parameter
    'pr':     (196, 548, 128, 101, 0.40, 'peakReduction'),
    'input':  (112, 836, 72, 49, 0.50, 'inputGain'),
    'color':  (260, 836, 104, 101, 0.25, 'color'),
    'output': (408, 836, 72, 49, 0.50, 'outputGain'),
    'mix':    (176, 1060, 72, 101, 1.00, 'mix'),
}
STATE_KEY = {'pr': 'pr', 'input': 'INPUT', 'color': 'COLOR', 'output': 'OUTPUT', 'mix': 'MIX'}
BUTTONS = {'compress': (396, 508, 14, 'COMPRESS'), 'limit': (396, 588, 14, 'LIMIT')}
LAMPS = {'compress': (356, 508, 6, 'COMPRESS'), 'limit': (356, 588, 6, 'LIMIT'), 'auto': (388, 1060, 6, 'AUTO')}
# beta.2: Auto Gain is a two-position latching toggle; frames from OFF (0) to ON (last), rendered in the same rig
TOGGLES = {'auto': (344, 1060, 4, 'autoGain', (318, 1028, 52, 64))}   # id: cx, cy, frames, parameter, sprite rect

def rest_state():
    st = {'needle': None, 'COMPRESS': False, 'LIMIT': False, 'AUTO': False,
          'lamp_COMPRESS': False, 'lamp_LIMIT': False, 'lamp_AUTO': False}
    for k, v in KNOBS.items(): st[STATE_KEY[k]] = v[4]
    return st

def render_region(region, st, samples=SAMPLES):
    T.ST.clear(); T.ST.update(st)
    T.ELEMENTS.clear(); T.PRINTED.clear(); S.GLASS.clear()
    sc = Scene(region, hw.K)
    T.build(sc, VARIANT)
    return S.render(sc, sys.argv[1], os.path.join(sys.argv[2], 'a'), samples)

def region_around(cx, cy, half, pad=20):
    x0, y0 = max(0, math.floor(cx - half - pad)), max(0, math.floor(cy - half - pad))
    x1, y1 = min(W, math.ceil(cx + half + pad)), min(H, math.ceil(cy + half + pad))
    return (x0, y0, x1 - x0, y1 - y0)

def crop(img, region, rect):
    x, y, w, h = rect
    ox, oy = int(round((x - region[0]) * KO)), int(round((y - region[1]) * KO))
    return img[oy:oy + int(h * KO), ox:ox + int(w * KO)]

def round_alpha(size_px, radius_px, feather_px):
    yy, xx = np.mgrid[0:size_px, 0:size_px].astype(np.float32) + 0.5
    r = np.hypot(xx - size_px / 2, yy - size_px / 2)
    return np.clip((radius_px - r) / feather_px + 0.5, 0, 1)

def save_jpg(a, name, q=93): Image.fromarray(a).save(os.path.join(OUT, name), quality=q, subsampling=0, optimize=True)
def save_png(a, name): Image.fromarray(a).save(os.path.join(OUT, name), optimize=True)

def part_bg():
    img = render_region((0, 0, W, H), rest_state(), BG_SAMPLES)
    save_jpg(img, 'bg.jpg', 95)
    print('bg', img.shape, flush=True)

def knob_rect(kid):
    cx, cy, D = KNOBS[kid][:3]
    half = D / 2 + 2
    return (int(cx - half), int(cy - half), int(2 * half), int(2 * half))

def part_knobs(only=None):
    for kid, (cx, cy, D, n, dflt, _) in KNOBS.items():
        if only and kid not in only: continue
        rect = knob_rect(kid)
        region = region_around(cx, cy, D / 2 + 2)
        frames = []
        for i in range(n):
            st = rest_state(); st[STATE_KEY[kid]] = i / (n - 1)
            frames.append(crop(render_region(region, st, KNOB_SAMPLES), region, rect))
        save_jpg(np.concatenate(frames, 0), f'knob_{kid}.jpg', 92)
        print('knob', kid, n, flush=True)

def btn_rect(bid):
    cx, cy, r, _ = BUTTONS[bid]
    half = r + 10
    return (int(cx - half), int(cy - half), int(2 * half), int(2 * half))

def part_buttons():
    for bid, (cx, cy, r, key) in BUTTONS.items():
        rect = btn_rect(bid)
        region = region_around(cx, cy, r + 10)
        st = rest_state(); st[key] = True
        a = crop(render_region(region, st), region, rect)
        al = round_alpha(a.shape[0], (r + 8.5) * KO, 1.5 * KO)
        save_png(np.concatenate([a, (al * 255 + 0.5).astype(np.uint8)[..., None]], -1), f'btn_{bid}.png')
        print('button', bid, flush=True)

def part_toggles():
    for tid, (cx, cy, n, _, rect) in TOGGLES.items():
        region = region_around(cx, cy, max(rect[2], rect[3]) / 2 + 2)
        frames = []
        for i in range(n):
            st = rest_state(); st['AUTO_POS'] = i / (n - 1); st['AUTO'] = i == n - 1
            frames.append(crop(render_region(region, st), region, rect))
        save_jpg(np.concatenate(frames, 0), f'toggle_{tid}.jpg', 93)
        print('toggle', tid, n, flush=True)

def lamp_rect(lid):
    cx, cy, r, _ = LAMPS[lid]
    half = r + 22
    return (int(cx - half), int(cy - half), int(2 * half), int(2 * half))

def part_lamps():
    for lid, (cx, cy, r, key) in LAMPS.items():
        rect = lamp_rect(lid)
        region = region_around(cx, cy, r + 22)
        st = rest_state(); st['lamp_' + key] = True
        a = crop(render_region(region, st), region, rect)
        size = a.shape[0]
        al = round_alpha(size, (r + 18) * KO, 8 * KO)
        save_png(np.concatenate([a, (al * 255 + 0.5).astype(np.uint8)[..., None]], -1), f'lamp_{lid}.png')
        print('lamp', lid, flush=True)

def _lin(a8):
    c = a8.astype(np.float64) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)

def _srgb8(lin):
    a = np.clip(lin, 0, 1)
    return (np.where(a <= 0.0031308, a * 12.92, 1.055 * np.power(a, 1 / 2.4) - 0.055) * 255 + 0.5).astype(np.uint8)

NEEDLE_REF_DB = 10.0      # the needle is rendered pointing straight up (10 dB), then rotated about the pivot

def needle_layers(A_, B_, win, m):
    """needle.png / needle_shadow.png / needle_occlusion.png / glass.png from two linear renders of the meter window
    (A_ with the needle at NEEDLE_REF_DB, B_ without); shared by the height-field and the Blender pipelines"""
    from scipy import ndimage, optimize
    fx, fy, fw, fh = m['face']; px, py = m['pivot']; cr = m['pivot_r']; R = m['radius']
    yy, xx = np.mgrid[0:A_.shape[0], 0:A_.shape[1]].astype(np.float64)
    Xd, Yd = win[0] + (xx + 0.5) / KO, win[1] + (yy + 0.5) / KO
    class _S:
        k = KO * 4
        @staticmethod
        def cov(d): return np.clip(0.5 - d * _S.k, 0, 1)
    def cov_ss(ox, oy):                                   # 4x4 supersampled geometric coverage at output resolution
        acc = 0
        for i in range(4):
            for j in range(4):
                mm, _, _ = T.needle_mask(_S, Xd + (i + 0.5) / (4 * KO) - 0.5 / KO + ox, Yd + (j + 0.5) / (4 * KO) - 0.5 / KO + oy, px, py, 0.0, R)
                acc = acc + mm
        return acc / 16.0
    alpha = cov_ss(0, 0)
    under_dome = np.hypot(Xd - px, Yd - py) < cr + 0.5
    alpha[under_dome] = 0.0                               # the dome covers the root (drawn above the needle)
    # colour: the render where the needle fully covers the pixel; at the edges the nearest interior colour
    core = alpha > 0.85
    idx = ndimage.distance_transform_edt(~core, return_distances=False, return_indices=True)
    col = A_[idx[0], idx[1]]
    # ---- shadow: darkening ratio outside the needle, fitted by a shifted, blurred footprint
    ratio = np.clip(A_.mean(2) / np.maximum(B_.mean(2), 1e-6), 0, 1.2)
    fitmask = (alpha < 0.01) & ~under_dome & (np.hypot(Xd - px, Yd - py) < R + 14) & (np.hypot(Xd - px, Yd - py) > cr + 2)
    foot = cov_ss(0, 0); foot[under_dome] = 1.0 * (np.hypot(Xd - px, Yd - py) > 4)[under_dome] * foot[under_dome]
    # two physical terms: the key's shadow, displaced along the rig's key direction (upper left, 45 degrees: equal
    # x and y offset, so one parameter), and the blade's occlusion of the fill (centred, wide, shallow)
    def model(p):
        off, sig, dep, aosig, aodep = p
        f = ndimage.gaussian_filter(ndimage.shift(foot, (off * KO, off * KO), order=1), max(sig, 0.05) * KO)
        ao = ndimage.gaussian_filter(foot, max(aosig, 0.2) * KO)
        return (1 - dep * f) * (1 - aodep * ao / max(ao.max(), 1e-9))
    def res(p): return (model(p) - ratio)[fitmask]
    fit = optimize.least_squares(res, [2.4, 0.4, 0.8, 4.0, 0.12], bounds=([0.0, 0.05, 0.0, 0.5, 0.0], [6, 4, 1.0, 20, 0.6]))
    soff, ssig, sdep, aosig, aodep = (float(v) for v in fit.x)
    sdx = sdy = soff
    rms = float(np.sqrt(np.mean(fit.fun ** 2)))
    print(f'needle shadow fit: key offset ({sdx:.2f}, {sdy:.2f}) units, blur sigma {ssig:.2f}, depth {sdep:.3f}; '
          f'fill occlusion sigma {aosig:.2f} depth {aodep:.3f}; RMS {rms:.4f}', flush=True)
    # sprites, cropped to the needle's box (design units, 2 px per unit)
    ys, xs = np.nonzero(alpha > 0.002)
    pad = int(np.ceil((max(ssig, aosig) * 3 + soff + 1) * KO))
    y0, y1, x0, x1 = max(0, ys.min() - pad), min(alpha.shape[0], ys.max() + pad + 1), max(0, xs.min() - pad), min(alpha.shape[1], xs.max() + pad + 1)
    nrgba = np.concatenate([_srgb8(col[y0:y1, x0:x1]), (alpha[y0:y1, x0:x1] * 255 + 0.5).astype(np.uint8)[..., None]], -1)
    save_png(nrgba, 'needle.png')
    sh = ndimage.gaussian_filter(foot, ssig * KO)[y0:y1, x0:x1]
    srgba = np.zeros(sh.shape + (4,), np.uint8); srgba[..., 3] = (np.clip(sh, 0, 1) * 255 + 0.5).astype(np.uint8)
    save_png(srgba, 'needle_shadow.png')
    aog = ndimage.gaussian_filter(foot, aosig * KO); aog = aog / max(aog.max(), 1e-9)
    argba = np.zeros(sh.shape + (4,), np.uint8); argba[..., 3] = (np.clip(aog[y0:y1, x0:x1], 0, 1) * 255 + 0.5).astype(np.uint8)
    save_png(argba, 'needle_occlusion.png')
    nrect = (win[0] + x0 / KO, win[1] + y0 / KO, (x1 - x0) / KO, (y1 - y0) / KO)
    # ---- glass: a pane slightly domed (2 units of sag over the window), 4 % Fresnel at normal incidence,
    #      reflecting the rig's softbox (upper left, the key of hw.render) and a dark room; lit top / left edge,
    #      dark bottom / right edge where the pane meets the lip; a faint uniform veil
    Wp, Hp = int(fw * KO), int(fh * KO)
    gy, gx = np.mgrid[0:Hp, 0:Wp].astype(np.float64) / KO
    u, v = (gx - fw / 2) / (fw / 2), (gy - fh / 2) / (fh / 2)
    sag = 2.0
    nx, ny = -u * sag / (fw / 2) * 2, -v * sag / (fh / 2) * 2          # surface slope of the dome
    # reflected view direction (camera looks along -z): r = d - 2 (d.n) n with n ~ (nx, ny, 1)
    n = np.stack([nx, ny, np.ones_like(nx)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    d = np.array([0, 0, -1.0]); r = d - 2 * (n @ d)[..., None] * n
    key = np.array([-0.5, -0.5, 0.7071]); key /= np.linalg.norm(key)
    # the softbox as a soft disc of 0.35 rad around the key; seen at grazing through the dome's slope
    ang = np.arccos(np.clip(r @ key, -1, 1))
    box = np.clip((0.95 - ang) / 0.35, 0, 1) ** 2
    refl = 0.04 * (0.10 + 3.2 * box)                                     # Fresnel 4 %, room 0.1, softbox radiance 3.2
    # a soft-edged rectangular softbox reflection band, upper left (what a flat pane shows of a large window)
    band = np.exp(-(((gx * 0.45 + gy) - 0.30 * fh) / (0.16 * fh)) ** 2) * np.clip(1 - gx / (0.85 * fw), 0, 1)
    refl = refl + 0.085 * band
    # the inner lip seen in the pane near its edges (a dark reflected frame, softer than the edge itself)
    edge_t = np.exp(-gy / 1.0) * np.clip(1.15 - gx / fw, 0, 1)          # the pane's top edge catching the key
    edge_l = np.exp(-gx / 1.0) * np.clip(1.15 - gy / fh, 0, 1)
    lit = 0.42 * edge_t + 0.30 * edge_l
    dark = 0.35 * (np.exp(-(fh - gy) / 1.6) + np.exp(-(fw - gx) / 1.6)) + 0.10 * (np.exp(-gy / 6.0) + np.exp(-gx / 6.0)) * 0.5  # bottom / right: the lip's shade in the glass
    white = np.clip(refl + lit, 0, 1)
    rgba = np.zeros((Hp, Wp, 4), np.float64)
    # white light added where it reflects, black where the edge is dark: premultiplied into one RGBA layer
    a_w, a_k = white, np.clip(dark, 0, 0.6)
    A_tot = np.clip(a_w + a_k * (1 - a_w), 0, 1)
    rgba[..., :3] = (a_w / np.maximum(A_tot, 1e-6))[..., None]
    rgba[..., 3] = A_tot
    save_png((np.clip(rgba, 0, 1) * 255 + 0.5).astype(np.uint8), 'glass.png')
    return nrect, (sdx, sdy, ssig, sdep, rms, aosig, aodep)

def part_meter():
    """beta.2 meter layers, all from the rig:
       pivot.png         the pivot dome and rivet (crop of the face, alpha = the dome)
       needle.png        the rendered needle at 10 dB (vertical), matted against the same render without it
       needle_shadow.png the needle's shadow footprint, blurred by the fitted penumbra (alpha only, black)
       glass.png         the glass pane: Fresnel reflection of the rig's softbox, lit and dark edges (RGBA)
       The shadow offset, depth and blur are FITTED to the rig's own shadow (render with / without the needle)."""
    from scipy import ndimage, optimize
    T.METER.clear()
    render_region((0, 0, W, 8), rest_state(), 1)                  # runs the builder once (cheap strip) to fill METER
    m = dict(T.METER)
    fx, fy, fw, fh = m['face']; px, py = m['pivot']; cr = m['pivot_r']; R = m['radius']
    # ---- pivot cover: crop of the rest face around the dome, alpha = the dome inside the face
    region = region_around(px, py, cr + 4)
    img = render_region(region, rest_state())
    rect = (int(px - cr - 2), int(py - cr - 2), int(2 * cr + 4), int(2 * cr + 4))
    a = crop(img, region, rect)
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]].astype(np.float32) / KO + 0.25
    X, Y = rect[0] + xx, rect[1] + yy
    disc = np.clip((cr + 0.5 - np.hypot(X - px, Y - py)) * KO, 0, 1)
    inside = np.clip((fy + fh - 2 - Y) * KO + 0.5, 0, 1)
    save_png(np.concatenate([a, ((disc * inside) * 255 + 0.5).astype(np.uint8)[..., None]], -1), 'pivot.png')
    # ---- needle: two renders of the meter window, with and without the needle (same samples, same rig)
    win = (int(fx), int(fy), int(fw), int(fh))
    st_n = rest_state(); st_n['needle'] = NEEDLE_REF_DB
    A_ = _lin(render_region(win, st_n, max(SAMPLES, 128)))
    B_ = _lin(render_region(win, rest_state(), max(SAMPLES, 128)))
    nrect, shadow = needle_layers(A_, B_, win, m)
    return dict(face=(fx, fy, fw, fh), pivot=(px, py), radius=R, span=m['span'], pivot_r=cr, pivot_rect=rect,
                needle_rect=nrect, needle_ref=NEEDLE_REF_DB, shadow=shadow)

def manifest():
    """render provenance (Data Pack 8.6.5): renderer source and binary, scene sources, settings, every asset's hash"""
    import hashlib, json, platform
    h = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
    src = {os.path.relpath(p, ROOT): h(p) for p in [os.path.join(ROOT, 'tools', 'hw', 'render.cpp'), os.path.join(ROOT, 'tools', 'hw', 'hw.py'),
           os.path.join(HERE, 'assets.py'), os.path.join(HERE, 'studies.py'), os.path.join(HERE, 'studies3.py'), os.path.join(HERE, 'strip.py')]}
    out = dict(design=VARIANT, renderer='tools/hw/render.cpp (height-field path tracer: key softbox upper left, hemispherical fill + AO, '
                                        'GGX studio environment; orthographic frontal camera)', renderer_binary_sha256=h(sys.argv[1]),
               pixels_per_unit=KO, supersampling=hw.SS, samples=dict(face=BG_SAMPLES, sprites=SAMPLES, knob_frames=KNOB_SAMPLES),
               noise_seeds='zlib.crc32("anbu2/<field>") per procedural field (tools/face/strip.py noise)', wear_level=0,
               plate='matte enamel, no albedo noise; fine normal texture plate_h 0.004 (beta.2 clean plate)',
               python=platform.python_version(), numpy=np.__version__, sources=src,
               assets={f: h(os.path.join(OUT, f)) for f in sorted(os.listdir(OUT))})
    json.dump(out, open(os.path.join(ROOT, 'tools', 'face', 'RENDER_MANIFEST.json'), 'w'), indent=1)
    print('manifest', len(out['assets']), 'assets', flush=True)

def header(meter):
    L = ['#pragma once', '// generated by tools/face/assets.py from the rendered face (design "Two-tone"). Design units = px at 100 %;',
         '// the images are 2 px per unit.', 'namespace anbu::face', '{',
         'struct Rect { int x, y, w, h; };',
         'struct Knob { const char* id; const char* param; const char* strip; float cx, cy, diameter; int frames; Rect sprite; };',
         'struct Button { const char* id; const char* sprite; float cx, cy, radius; Rect rect; };',
         'struct Toggle { const char* id; const char* param; const char* strip; float cx, cy; int frames; Rect sprite; };',
         f'inline constexpr int width = {W}, height = {H};',
         'inline constexpr float scale = 2.0f;']
    ks = []
    for kid, (cx, cy, D, n, d, param) in KNOBS.items():
        r = knob_rect(kid)
        ks.append(f'    {{ "{kid}", "{param}", "knob_{kid}_jpg", {cx}.0f, {cy}.0f, {D}.0f, {n}, {{ {r[0]}, {r[1]}, {r[2]}, {r[3]} }} }}')
    L.append(f'inline constexpr Knob knobs[{len(ks)}] = {{\n' + ',\n'.join(ks) + ' };')
    bs = []
    for bid, (cx, cy, r, _) in BUTTONS.items():
        rr = btn_rect(bid)
        bs.append(f'    {{ "{bid}", "btn_{bid}_png", {cx}.0f, {cy}.0f, {r}.0f, {{ {rr[0]}, {rr[1]}, {rr[2]}, {rr[3]} }} }}')
    L.append(f'inline constexpr Button buttons[{len(bs)}] = {{\n' + ',\n'.join(bs) + ' };')
    ls = []
    for lid in LAMPS:
        rr = lamp_rect(lid)
        ls.append(f'    {{ "{lid}", "lamp_{lid}_png", {LAMPS[lid][0]}.0f, {LAMPS[lid][1]}.0f, {LAMPS[lid][2]}.0f, {{ {rr[0]}, {rr[1]}, {rr[2]}, {rr[3]} }} }}')
    L.append(f'inline constexpr Button lamps[{len(ls)}] = {{\n' + ',\n'.join(ls) + ' };')
    ts = []
    for tid, (cx, cy, n, param, r) in TOGGLES.items():
        ts.append(f'    {{ "{tid}", "{param}", "toggle_{tid}_jpg", {cx}.0f, {cy}.0f, {n}, {{ {r[0]}, {r[1]}, {r[2]}, {r[3]} }} }}')
    L.append(f'inline constexpr Toggle toggles[{len(ts)}] = {{\n' + ',\n'.join(ts) + ' };')
    f = meter['face']; p = meter['pivot']; pr = meter['pivot_rect']
    L.append(f'inline constexpr Rect meterFace {{ {int(f[0])}, {int(f[1])}, {int(f[2])}, {int(f[3])} }};')
    L.append(f'inline constexpr float pivotX = {float(p[0])!r}f, pivotY = {float(p[1])!r}f, scaleRadius = {float(meter["radius"])!r}f, span = {float(meter["span"])!r}f;  // span: radians each side')
    L.append(f'inline constexpr Rect pivotRect {{ {pr[0]}, {pr[1]}, {pr[2]}, {pr[3]} }};')
    nr = meter['needle_rect']; sd = meter['shadow']
    L.append('// the rendered needle (needle.png) at needleRefDb (pointing straight up); its shadow (needle_shadow.png) is the')
    L.append('// same footprint blurred by the rig\'s penumbra, offset by shadowDx / shadowDy and darkening by shadowDepth (fitted)')
    L.append(f'inline constexpr float needleX = {float(nr[0]):.4f}f, needleY = {float(nr[1]):.4f}f, needleW = {float(nr[2]):.4f}f, needleH = {float(nr[3]):.4f}f, needleRefDb = {float(meter["needle_ref"]):.1f}f;')
    L.append(f'inline constexpr float shadowDx = {sd[0]:.4f}f, shadowDy = {sd[1]:.4f}f, shadowDepth = {sd[3]:.4f}f;  // key shadow: blur sigma {sd[2]:.3f}; fit RMS {sd[4]:.4f}')
    L.append(f'inline constexpr float occlusionDepth = {sd[6]:.4f}f;  // the blade shading the fill (needle_occlusion.png, sigma {sd[5]:.2f})')
    L.append('}')
    open(HDR, 'w').write('\n'.join(L) + '\n')

if __name__ == '__main__':
    parts = sys.argv[3:] or ['bg', 'knobs', 'buttons', 'toggles', 'lamps', 'meter', 'header', 'manifest']
    os.makedirs(OUT, exist_ok=True)
    only = None
    for p in parts:
        if p.startswith('only='): only = p.split('=')[1].split(',')
    if 'bg' in parts: part_bg()
    if 'buttons' in parts: part_buttons()
    if 'toggles' in parts: part_toggles()
    if 'lamps' in parts: part_lamps()
    meter = part_meter() if ('meter' in parts or 'header' in parts) else None
    if 'header' in parts: header(meter)
    if 'knobs' in parts: part_knobs(only)
    if 'manifest' in parts: manifest()
    print('done', flush=True)
