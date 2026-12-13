"""Anbu 2 face: the 580 px vertical strip, rendered in the 4 Studio rig L1 (4 UI KIT RENDERING_GUIDE).

Reuses the part builders of the 1.0 panel (tools/hw/hw.py: plate, zari border, knurled knobs, lamp rings, fader,
keys, jewels, meter bezel, rocker) so the face keeps Anbu's texture, colouring and parts. Panel print uses the
kit's panel typography (Archivo Expanded, tokens/typography.tokens.json) and is part of the render (RENDERING_GUIDE
§7): nothing is typed on top of the face at run time except the displays behind glass (readouts, meter).

Design units = logical px at 100 %. The window is W x H; the top 40 units are the top bar's zone (plate only).
usage: python3 strip.py <render_rig binary> <work dir> <out.png> [samples]   (a test render of the whole face)
"""
import math, os, sys, zlib
import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'hw'))
import hw  # noqa: E402  (the 1.0 part builders)
from hw import hexc, lin, sd_rrect, sd_seg, screw, knob, lamp_ring, jewel, bezel, Scene  # noqa: E402

FONTS = os.path.join(HERE, '..', 'hw', 'fonts')
UI = os.path.join(HERE, '..', '..', 'Resources', 'ui')
F_EXP = {w: os.path.join(FONTS, f'ArchivoExpanded-{w}.ttf') for w in (500, 600, 700)}
F_NOR = {w: os.path.join(FONTS, f'Archivo-{w}.ttf') for w in (500, 600, 700)}
F_NAR = {w: os.path.join(FONTS, f'ArchivoNarrow-{w}.ttf') for w in (500, 600, 700)}
F_MET5, F_MET6 = os.path.join(UI, 'barlow500.ttf'), os.path.join(UI, 'barlow600.ttf')   # meter numerals: free (display)
F_CAT8 = os.path.join(UI, 'catamaran800.ttf')

W, H = 580, 900                 # window, logical px at 100 %
BAR = 40                        # top bar zone: plate only
WEAR = int(os.environ.get('ANBU_WEAR', '1'))   # declared wear level (pending the owner's choice; see FACE.json)

# panel typography roles (tokens/typography.tokens.json 1.0.0)
ROLES = {'sectionHeading': (700, 13.0, 0.18), 'controlLabel': (600, 11.5, 0.12), 'rangeLabel': (500, 9.5, 0.06),
         'switchLabel': (600, 11.5, 0.12), 'note': (500, 9.5, 0.06)}
PRINTED = []                    # every printed label, for the face check (tools/face_check.py)

def label(role, text, x, y, anchor='m', slot=None):
    """A panel-print item in the kit's role; steps Expanded -> Archivo -> Narrow if it does not fit `slot`."""
    from PIL import ImageFont
    wgt, size, track = ROLES[role]
    family, path = 'Archivo Expanded', F_EXP[wgt]
    if slot is not None:
        for fam, p in (('Archivo Expanded', F_EXP[wgt]), ('Archivo', F_NOR[wgt]), ('Archivo Narrow', F_NAR[wgt])):
            f = ImageFont.truetype(p, 100)
            wpx = (sum(f.getlength(c) for c in text) + track * 100 * (len(text) - 1)) * size / 100
            family, path = fam, p
            if wpx <= slot: break
    PRINTED.append(dict(text=text, role=role, family=family, size=size, weight=wgt, kind='print'))
    return dict(font=path, size=size, text=text, x=x, y=y, anchor=anchor, track=track)

# ------------------------------------------------------------------ layout
METER_BEZEL = (78, 108, 424, 206)
METER_FACE = (86, 116, 408, 190)
PIV = (290, 116 + 190 + 50)
METER_R = 170
SPAN = math.radians(38)
KNOBS = {   # cx, cy, D, rr (lamp ring radius), bipolar, frames
    'pr':     dict(cx=168, cy=438, D=104, rr=66, bip=False, n=101),
    'input':  dict(cx=338, cy=640, D=58, rr=38, bip=True, n=49),
    'output': dict(cx=478, cy=640, D=58, rr=38, bip=True, n=49),
    'mix':    dict(cx=338, cy=806, D=58, rr=38, bip=False, n=101),
}
MODE_KEYS = {'compress': (330, 398, 150, 34), 'limit': (330, 446, 150, 34)}
MODE_LAMPS = {'compress': (312, 415), 'limit': (312, 463)}
FADER_X, FADER_Y0, FADER_Y1 = 118, 612, 820
ROCKER = (478, 806, 64, 28)
AG_LAMP = (478, 776)
READOUTS = {   # display windows behind glass (outer bezel), value drawn live as an emissive display
    'pr':     (138, 524, 60, 24),
    'color':  (88, 852, 60, 24),
    'input':  (308, 690, 60, 24),
    'output': (448, 690, 60, 24),
    'mix':    (308, 856, 60, 24),
}
DIVIDER_Y = 556
SCREWS = [(24, 60, 118), (556, 60, 37), (24, 880, 152), (556, 880, 64)]

def readout_screen(r):
    x, y, w, h = r
    return (x + 3, y + 3, w - 6, h - 6)

def vu_frac(d): return (10 ** (d / 20) - 0.1) / (10 ** (3 / 20) - 0.1)
def meter_angle(f): return -SPAN + 2 * SPAN * f
def gr_angle(d): return meter_angle(1 - d / 20.0)

# ------------------------------------------------------------------ global fields (whole face, so crops match)
_NOISE = {}
def noise(sc, sl, name, sigma_u, amp):
    key = (name, sc.k)
    if key not in _NOISE:
        rng = np.random.default_rng(zlib.crc32(('anbu2/' + name).encode()))
        n = ndimage.gaussian_filter(rng.standard_normal((int(round((H + 8) * sc.k)), int(round((W + 8) * sc.k)))).astype(np.float32), sigma_u * sc.k)
        _NOISE[key] = n / (n.std() + 1e-9)
    ox, oy = int(round((sc.x0 + 4) * sc.k)), int(round((sc.y0 + 4) * sc.k))
    f = _NOISE[key]
    return f[sl[0].start + oy:sl[0].stop + oy, sl[1].start + ox:sl[1].stop + ox] * amp
hw.noise = noise

def light_falloff(sc, img):
    """RENDERING_GUIDE §2: brightest at the upper left, about 0.85x at the lower right"""
    xs = sc.x0 + (np.arange(sc.W) + 0.5) / sc.k
    ys = sc.y0 + (np.arange(sc.H) + 0.5) / sc.k
    X, Y = np.meshgrid(xs, ys)
    d = np.hypot((X + 90) / W, (Y + 120) / H) / math.hypot((W + 90) / W, (H + 120) / H)
    f = 1.06 - 0.21 * np.clip(d, 0, 1)
    return img * f[..., None].astype(np.float32)

# ------------------------------------------------------------------ wear (RENDERING_GUIDE §5): level 1 'handled'
def wear(sc):
    if WEAR <= 0: return
    g = sc.grid(sc.x0, sc.y0, sc.x0 + sc.w, sc.y0 + sc.h)
    sl, X, Y = g
    # fine dust: sparse, soft, slightly lighter specks, more toward the lower edge (never over the bar zone's ink)
    dust = np.clip(noise(sc, sl, 'dust', 0.25, 1.0) - 2.6, 0, None) * 0.05 * (0.6 + 0.4 * np.clip((Y - BAR) / H, 0, 1))
    if WEAR >= 2: dust *= 2.0
    sc.alb[sl] = sc.alb[sl] * (1 - dust[..., None]) + hexc('b8a48c')[None, None, :] * dust[..., None]
    sc.rough[sl] = np.clip(sc.rough[sl] + dust * 2.0, 0, 1)

# ------------------------------------------------------------------ parts
def plate_full(sc):
    hw.MOD_TOP, hw.MOD_H = -8, H + 16
    hw.plate(sc, -8, W + 16)

def zari_border(sc):
    hw.MOD_TOP, hw.MOD_H = 46, H - 46 - 8
    z = hw.zari(sc, 8, W - 16)
    hw.MOD_TOP, hw.MOD_H = -8, H + 16
    return z

def scale_ticks(sc, kid, kk, items):
    cx, cy, rr = kk['cx'], kk['cy'], kk['rr']
    g = sc.grid(cx - rr - 16, cy - rr - 16, cx + rr + 16, cy + rr + 16)
    if g is None: return None
    sl, X, Y = g
    m = np.zeros_like(X)
    def tick(pos, r0, r1, w):
        a = math.radians(-135 + 270 * pos)
        return sc.cov(sd_seg(X, Y, cx + r0 * math.sin(a), cy - r0 * math.cos(a), cx + r1 * math.sin(a), cy - r1 * math.cos(a), w / 2))
    r0 = rr + 4.5
    if kid == 'pr':
        for i in range(21):
            maj = i % 2 == 0
            m = np.maximum(m, tick(i / 20, r0, r0 + (5.5 if maj else 3.2), 1.1 if maj else 0.8))
        for v in range(0, 101, 20):
            a = math.radians(-135 + 270 * v / 100); rn = rr + 18
            items.append(label('rangeLabel', str(v), cx + rn * math.sin(a), cy - rn * math.cos(a)))
    else:
        nt = 9 if kid in ('input', 'output') else 11
        for i in range(nt):
            maj = i in (0, nt - 1, (nt - 1) // 2)
            m = np.maximum(m, tick(i / (nt - 1), r0, r0 + (4.2 if maj else 2.8), 1.0 if maj else 0.75))
        ends = ('−24', '0', '+24') if kid in ('input', 'output') else ('DRY', '50', 'WET')
        rn = rr + 10
        for pos, t, side in ((0.0, ends[0], 'r'), (1.0, ends[2], 'l')):
            a = math.radians(-135 + 270 * pos)
            ex, ey = cx + rn * math.sin(a), cy - rn * math.cos(a)
            items.append(label('rangeLabel', t, ex + (3.0 if side == 'r' else -3.0), ey + 7.5, anchor=side))
        items.append(label('rangeLabel', ends[1], cx, cy - rr - 14))
    full = np.zeros((sc.H, sc.W), np.float32); full[sl] = m
    return full

def mode_key(sc, rect, down):
    x, y, w, h = rect
    g = sc.grid(x - 1, y - 1, x + w + 1, y + h + 1)
    if g is None: return
    sl, X, Y = g
    d = sd_rrect(X, Y, x, y, w, h, 3)
    m = sc.cov(d)
    top = (hw.PLATE_H - 0.6) if down else (hw.PLATE_H + 1.1)
    base = hw.PLATE_H - 2.6
    e = 1 - (1 - np.clip(-d / 1.6, 0, 1)) ** 2
    dome = 0.25 * (1 - ((X - (x + w / 2)) / (w / 2)) ** 2) * (1 - ((Y - (y + h / 2)) / (h / 2)) ** 2)
    t = np.clip((Y - y) / h, 0, 1)[..., None]
    c0, c1 = (hexc('6e1a1b'), hexc('7a2021')) if down else (hexc('a8352f'), hexc('8a2424'))
    sc.put(sl, m, h=base + (top - base + dome) * e, alb=c0[None, None, :] * (1 - t) + c1[None, None, :] * t, rough=0.3)

def key_bank(sc, rect):
    x, y, w, h = rect
    g = sc.grid(x - 2, y - 2, x + w + 2, y + h + 2)
    if g is None: return
    sl, X, Y = g
    d = sd_rrect(X, Y, x, y, w, h, 5)
    sc.put(sl, sc.cov(d), h=hw.PLATE_H - 2.6 * np.clip(-d / 1.0, 0, 1), alb=hw.RECESS, rough=0.7)

def rocker(sc, on):
    """Auto Gain rocker (1.0 part): the pressed half sits low; legends are print, never lit (state: tilt + lamp)"""
    cx, cy, w, h = ROCKER
    x0, y0 = cx - w / 2, cy - h / 2
    g = sc.grid(x0 - 2, y0 - 2, x0 + w + 2, y0 + h + 2)
    if g is None: return
    sl, X, Y = g
    d = sd_rrect(X, Y, x0, y0, w, h, 4)
    m = sc.cov(d)
    e = 1 - (1 - np.clip(-d / 1.6, 0, 1)) ** 2
    sc.put(sl, m, h=hw.PLATE_H + 1.5 * e, alb=lin([30, 28, 31]), rough=0.34, metal=0.6)
    di = sd_rrect(X, Y, x0 + 3, y0 + 3, w - 6, h - 6, 2.5)
    sc.put(sl, sc.cov(di), h=hw.PLATE_H - 1.2, alb=hexc('070303'), rough=0.8)
    pw, ph = w - 8, h - 8
    dp = sd_rrect(X, Y, cx - pw / 2, cy - ph / 2, pw, ph, 2)
    mp = sc.cov(dp)
    u = np.clip((X - cx) / (pw / 2), -1, 1)
    tilt = (-u if on else u) * 4.2
    dish = -0.35 * (1 - (2 * np.abs(u) - 1) ** 2)
    edge = 1 - (1 - np.clip(-dp / 1.2, 0, 1)) ** 2
    sc.put(sl, mp, h=hw.PLATE_H + 1.4 + (tilt + dish + 0.9) * edge, alb=lin([26, 24, 27]), rough=0.3)
    sc.put(sl, sc.cov(np.abs(X - cx) - 0.35) * mp, alb=lin([8, 7, 8]), rough=0.6)

def meter_face(sc, out_mode):
    FACE_H = hw.PLATE_H - 1.6
    hw.FACE = METER_FACE
    bezel(sc, METER_BEZEL, METER_FACE, FACE_H, hw.face_albedo, 0.95)
    g = sc.grid(METER_FACE[0], METER_FACE[1], METER_FACE[0] + METER_FACE[2], METER_FACE[1] + METER_FACE[3])
    if g is None: return
    sl, X, Y = g
    px, py = PIV
    inside = sc.cov(sd_rrect(X, Y, *METER_FACE, 3))
    ink = np.zeros_like(X)
    def seg(a, r0, r1, w):
        return sc.cov(sd_seg(X, Y, px + r0 * math.sin(a), py - r0 * math.cos(a), px + r1 * math.sin(a), py - r1 * math.cos(a), w / 2))
    rr = np.hypot(X - px, Y - py); ang = np.arctan2(X - px, -(Y - py))
    ink = np.maximum(ink, sc.cov(np.maximum(np.abs(rr - METER_R) - 0.6, (np.abs(ang) - SPAN) * METER_R)) * 0.9)
    labels = []
    if not out_mode:
        for d in range(0, 21, 2): ink = np.maximum(ink, seg(gr_angle(d), METER_R - 12, METER_R, 1.4))
        for d in range(1, 20, 2): ink = np.maximum(ink, seg(gr_angle(d), METER_R - 7, METER_R, 1.0) * 0.8)
        for d in range(0, 21, 4):
            a = gr_angle(d); labels.append((str(d), px + (METER_R + 15) * math.sin(a), py - (METER_R + 15) * math.cos(a)))
        cap = 'GAIN REDUCTION'
    else:
        for d in (-20, -10, -7, -5, -3, -2, -1, 0, 1, 2, 3): ink = np.maximum(ink, seg(meter_angle(vu_frac(d)), METER_R - 12, METER_R, 1.4))
        for d in (-15, -6, -4, -0.5, 0.5, 1.5, 2.5): ink = np.maximum(ink, seg(meter_angle(vu_frac(d)), METER_R - 6, METER_R, 0.9) * 0.75)
        for d in (-20, -10, -5, -3, 0, 3):
            a = meter_angle(vu_frac(d)); t = ('+' + str(d)) if d > 0 else str(d).replace('-', '−')
            labels.append((t, px + (METER_R + 15) * math.sin(a), py - (METER_R + 15) * math.cos(a)))
        cap = 'OUTPUT LEVEL'
    full = np.zeros((sc.H, sc.W), np.float32); full[sl] = ink * inside
    items = [dict(font=F_MET6, size=14, text=t, x=x, y=y) for t, x, y in labels]
    fx, fy, fw, fh = METER_FACE
    items.append(dict(font=F_MET5, size=10, text=cap, x=fx + 18, y=fy + fh - 16, anchor='l', track=0.14))
    items.append(dict(font=F_MET5, size=10, text='dB', x=fx + fw - 18, y=fy + fh - 16, anchor='r', track=0.06))
    full = np.maximum(full, sc.text_mask(items))
    sc.ink(full, hw.FACE_INK, raise_h=0.0, rough=0.7)
    cx, cy = fx + fw / 2, fy + fh * 0.78
    glow = np.exp(-(((X - cx) / 180) ** 2 + ((Y - cy) / 100) ** 2))
    sc.emis[sl] += (hexc('ff9a4a') * 0.035)[None, None, :] * (glow * inside)[..., None]
    # GR / OUT legends on the scale (display text, lit from behind): a click on them switches the needle
    for t, x, on in (('GR', fx + fw - 64, not out_mode), ('OUT', fx + fw - 28, out_mode)):
        mk = sc.text_mask([dict(font=F_MET6, size=11, text=t, x=x, y=fy + 18, track=0.1)])
        if on: sc.ink(mk, hw.FACE_INK, raise_h=0.0, rough=0.6, emis=hexc('ffe9c4') * 0.55)
        else: sc.ink(mk, hw.FACE_INK * 0.22, raise_h=0.0, rough=0.7)
    g2 = sc.grid(px - 58, fy + fh - 12, px + 58, fy + fh + 1)
    if g2 is not None:
        sl2, X2, Y2 = g2
        r2 = np.hypot(X2 - px, Y2 - py)
        dm = sc.cov(r2 - 56) * sc.cov(sd_rrect(X2, Y2, *METER_FACE, 3))
        sc.put(sl2, dm, h=FACE_H + 5.0 * np.sqrt(np.clip(1 - (r2 / 56) ** 2, 0, 1)), alb=lin([8, 6, 5]), rough=0.22)

def fader(sc, pos):
    hw.FADER_X, hw.FADER_Y0, hw.FADER_Y1 = FADER_X, FADER_Y0, FADER_Y1
    hw.fader_slot(sc)
    if pos is not None:
        return hw.fader_cap(sc, FADER_Y1 - (FADER_Y1 - FADER_Y0) * pos)
    return None

# ------------------------------------------------------------------ state + whole face
def default_state():
    return dict(knob_pos={'pr': 0.0, 'input': 0.5, 'output': 0.5, 'mix': 1.0}, lamp_rings={}, keys_down={'compress': False, 'limit': False},
                lamps={'compress': False, 'limit': False, 'ag': False}, rocker=False, out_mode=False, fader=None, knobs=True)

def build(region, state, k=hw.K):
    PRINTED.clear()
    sc = Scene(region, k)
    plate_full(sc)
    gold = np.zeros((sc.H, sc.W), np.float32)
    z = zari_border(sc)
    if z is not None: gold = np.maximum(gold, z)
    items = []
    # wordmark: the Tamil அன்பு, debossed (free per product, BRAND N4); the 4 is not on the face (B8)
    logo = sc.text_mask([dict(font=F_CAT8, size=40, text='அன்பு', x=W / 2, y=94.0, baseline=True)])
    if logo.max() > 0:
        lb = ndimage.gaussian_filter(logo, 0.3 * sc.k)
        sc.hgt -= 0.9 * lb
        sc.alb *= (1 - 0.18 * lb)[..., None]
    # labels (controlLabel: centred above the control)
    items += [label('controlLabel', 'PEAK REDUCTION', KNOBS['pr']['cx'], 340),
              label('controlLabel', 'INPUT', KNOBS['input']['cx'], KNOBS['input']['cy'] - 70),
              label('controlLabel', 'OUTPUT', KNOBS['output']['cx'], KNOBS['output']['cy'] - 70),
              label('controlLabel', 'MIX', KNOBS['mix']['cx'], KNOBS['mix']['cy'] - 70),
              label('controlLabel', 'COLOR', FADER_X, KNOBS['input']['cy'] - 70),
              label('controlLabel', 'AUTO GAIN', ROCKER[0], KNOBS['mix']['cy'] - 70),
              label('rangeLabel', 'OFF', ROCKER[0] - 44, ROCKER[1], anchor='r'),
              label('rangeLabel', 'ON', ROCKER[0] + 44, ROCKER[1], anchor='l')]
    for kid, kk in KNOBS.items():
        m = scale_ticks(sc, kid, kk, items)
        if m is not None: gold = np.maximum(gold, m)
    # fader scale: ticks every 10, numbers at 0 / 50 / 100
    g = sc.grid(FADER_X + 20, FADER_Y0 - 12, FADER_X + 80, FADER_Y1 + 12)
    if g is not None:
        sl, X, Y = g
        m = np.zeros_like(X)
        for i in range(11):
            y = FADER_Y1 - (FADER_Y1 - FADER_Y0) * i / 10
            maj = i % 5 == 0
            m = np.maximum(m, sc.cov(sd_rrect(X, Y, FADER_X + 28, y - 0.5, 12 if maj else 7, 1.0 if maj else 0.8, 0.3)))
        gold[sl] = np.maximum(gold[sl], m)
    for i in (0, 5, 10):
        y = FADER_Y1 - (FADER_Y1 - FADER_Y0) * i / 10
        items.append(label('rangeLabel', f'{i * 10} %' if i == 10 else str(i * 10), FADER_X + 46, y, anchor='l'))
    # divider between the dynamics and the tone / level sections
    g = sc.grid(24, DIVIDER_Y - 2, W - 24, DIVIDER_Y + 2)
    if g is not None:
        sl, X, Y = g
        gold[sl] = np.maximum(gold[sl], sc.cov(sd_rrect(X, Y, 28, DIVIDER_Y - 0.5, W - 56, 1.0, 0.3)) * 0.5)
    gold = np.maximum(gold, sc.text_mask(items))
    sc.ink(gold, hw.GOLD, raise_h=0.04, rough=0.42, metal=0.35)
    for sx, sy, a in SCREWS: screw(sc, sx, sy, a)
    for kid, kk in KNOBS.items():
        lamp_ring(sc, kk['cx'], kk['cy'], kk['rr'], lit=state['lamp_rings'].get(kid, False))
    if state['knobs']:
        for kid, kk in KNOBS.items():
            knob(sc, kk['cx'], kk['cy'], kk['D'], -135 + 270 * state['knob_pos'][kid], 90 if kk['D'] > 80 else 60)
    fader(sc, state['fader'])
    key_bank(sc, (MODE_KEYS['compress'][0] - 5, MODE_KEYS['compress'][1] - 5, MODE_KEYS['compress'][2] + 10, 92))
    for kid, r in MODE_KEYS.items():
        mode_key(sc, r, state['keys_down'][kid])
    # the key legends are print on the key tops (the same ink up and down)
    leg = sc.text_mask([dict(it, y=it['y'] + (0.3 if state['keys_down'][n] else 0.0)) for it, n in
                        ((label('switchLabel', 'COMPRESS', MODE_KEYS['compress'][0] + MODE_KEYS['compress'][2] / 2, MODE_KEYS['compress'][1] + 17), 'compress'),
                         (label('switchLabel', 'LIMIT', MODE_KEYS['limit'][0] + MODE_KEYS['limit'][2] / 2, MODE_KEYS['limit'][1] + 17), 'limit'))])
    sc.ink(leg, hexc('e3a596') * 0.85, raise_h=0.0, rough=0.42)
    for n, (x, y) in MODE_LAMPS.items(): jewel(sc, x, y, state['lamps'][n])
    jewel(sc, *AG_LAMP, state['lamps']['ag'])
    rocker(sc, state['rocker'])
    for r in READOUTS.values():
        bezel(sc, r, readout_screen(r), hw.PLATE_H - 1.2, hexc('130506'), 0.3)
    meter_face(sc, state['out_mode'])
    wear(sc)
    return sc

def render_srgb(binary, work, state, region, samples=24):
    sc = build(region, state)
    return hw.to_srgb8(light_falloff(sc, hw.render(sc, binary, work, samples))), sc

if __name__ == '__main__':
    binary, work, out = sys.argv[1:4]
    samples = int(sys.argv[4]) if len(sys.argv) > 4 else 12
    st = default_state()
    st['knob_pos'].update(pr=0.40, input=0.5, output=0.5, mix=1.0)
    st['fader'] = 0.25; st['keys_down']['compress'] = True; st['lamps']['compress'] = True
    st['lamp_rings'] = {k: True for k in KNOBS}
    img, _ = render_srgb(binary, work, st, (0, 0, W, H), samples)
    Image.fromarray(img).save(out)
    print('rendered', img.shape)
