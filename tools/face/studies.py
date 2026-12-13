"""Anbu 2 face studies: 500-series strip proportions (1.5 x 5.25 in, 1 : 3.5), four designs to choose from.

Window 460 x 1610 px at 100 % (4 UI KIT 1.4.0: 460 px = a 500-series strip; the height keeps the module's ratio).
Bar zone 80 px (two-row bar below 842 px). Rendered in the 4 Studio rig L1 (the kit's render_rig, defaults).
Every position and size on the 4 px grid (LAYOUT_SPEC). Panel print in Archivo Expanded (typography tokens).
These are design studies: controls are shown at a sample setting, the meter needle / lamps at a sample state.

usage: python3 studies.py <render_rig> <work dir> <out dir> [A B C D] [samples]
"""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageFont
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'hw'))
import hw  # noqa: E402
from hw import hexc, lin, sd_rrect, sd_seg, Scene  # noqa: E402
import strip  # noqa: E402  (noise override, wear, typography helper)
strip.W, strip.H = 460, 1610   # the global noise / fall-off fields span this face

W, H = 460, 1610
BAR = 80
FONTS = os.path.join(HERE, '..', 'hw', 'fonts')
F = {(fam, w): os.path.join(FONTS, f'{fam}-{w}.ttf') for fam in ('ArchivoExpanded', 'Archivo', 'ArchivoNarrow') for w in (500, 600, 700)}
UI = os.path.join(HERE, '..', '..', 'Resources', 'ui')
F_MET = os.path.join(UI, 'barlow600.ttf')
F_CAT8 = os.path.join(UI, 'catamaran800.ttf')
ROLES = strip.ROLES

ELEMENTS = []   # face-description boxes (LAYOUT_SPEC §3)
PRINTED = []

def el(name, kind, x, y, w, h): ELEMENTS.append(dict(name=name, kind=kind, box=[x, y, w, h]))

def label(role, text, x, y, anchor='m', slot=None):
    wgt, size, track = ROLES[role]
    fam = 'ArchivoExpanded'
    if slot is not None:
        for f in ('ArchivoExpanded', 'Archivo', 'ArchivoNarrow'):
            fnt = ImageFont.truetype(F[(f, wgt)], 100)
            wpx = (sum(fnt.getlength(c) for c in text) + track * 100 * (len(text) - 1)) * size / 100
            fam = f
            if wpx <= slot: break
        else:
            raise ValueError(f'label does not fit: {text}')
    PRINTED.append(dict(text=text, role=role, family={'ArchivoExpanded': 'Archivo Expanded', 'Archivo': 'Archivo', 'ArchivoNarrow': 'Archivo Narrow'}[fam],
                        size=size, weight=wgt, kind='print'))
    return dict(font=F[(fam, wgt)], size=size, text=text, x=x, y=y, anchor=anchor, track=track)

# ------------------------------------------------------------------ plates
def plate(sc, top, bot, rough=0.5, metal=0.0, brushed=False):
    g = sc.grid(sc.x0, sc.y0, sc.x0 + sc.w, sc.y0 + sc.h)
    sl, X, Y = g
    t = np.clip(Y / H, 0, 1)[..., None]
    col = top[None, None, :] * (1 - t) + bot[None, None, :] * t
    # beta.2 clean plate: no albedo noise (it was the measured clouding: tools/beta2/face_passes.py, plate_check.py);
    # a fine enamel normal texture only, at a third of beta.1's depth
    h = hw.PLATE_H + strip.noise(sc, sl, 'plate_h', 0.35, 0.004)
    kw = {}
    if brushed:
        kw = dict(aniso=0.8, t=(np.ones_like(X), np.zeros_like(X)))
        h = h + strip.noise(sc, sl, 'brush', 0.15, 0.004)
    sc.put(sl, np.ones_like(X), h=h, alb=col, rough=rough, metal=metal, **kw)

def border_lines(sc, inset_top, col, double=True):
    g = sc.grid(sc.x0, sc.y0, sc.x0 + sc.w, sc.y0 + sc.h)
    sl, X, Y = g
    full = np.zeros((sc.H, sc.W), np.float32)
    for ins, wid in (((8, 1.0), (11, 0.6)) if double else ((8, 1.0),)):
        d = np.abs(sd_rrect(X, Y, ins, inset_top + ins - 8, W - 2 * ins, H - inset_top - 2 * ins + 8, 2.0)) - wid / 2
        full[sl] = np.maximum(full[sl], sc.cov(d))
    return full

def stripe(sc, y, h, col):
    g = sc.grid(0, y, W, y + h)
    if g is None: return
    sl, X, Y = g
    sc.put(sl, np.ones_like(X), alb=col, rough=0.45)

def screw(sc, cx, cy, a):
    hw.screw(sc, cx, cy, a)

# ------------------------------------------------------------------ knobs
def knurl_knob(sc, cx, cy, D, ang, body=(56, 57, 62), top=(82, 84, 90), chamfer=(128, 128, 134), pointer=None):
    """the 1.0 knurled knob (hw.knob), in any anodised colour"""
    c0, c1, c2 = hw.lin(list(body)), hw.lin(list(top)), hw.lin(list(chamfer))
    old = hw.lin
    seq = iter([c0, c1, c2])
    def fake(c):
        if isinstance(c, list) and len(c) == 3 and c in ([56, 57, 62], [82, 84, 90], [128, 128, 134]):
            return next(seq)
        return old(c)
    hw.lin = fake
    try:
        if pointer is not None:
            cr = hw.CREAM; hw.CREAM = pointer
        hw.knob(sc, cx, cy, D, ang, 90 if D > 80 else 60)
    finally:
        hw.lin = old
        if pointer is not None: hw.CREAM = cr

def chicken_knob(sc, cx, cy, D, ang, col=(22, 20, 22), line=None):
    """bakelite chicken-head: a round base and a tapered pointer bar on top with an inlaid line"""
    line = hw.CREAM if line is None else line
    R = D / 2
    g = sc.grid(cx - R - 2, cy - R - 2, cx + R + 2, cy + R + 2)
    if g is None: return
    sl, X, Y = g
    dx, dy = X - cx, Y - cy
    r = np.hypot(dx, dy)
    a = math.radians(ang)
    u = dx * math.sin(a) - dy * math.cos(a)       # along the pointer (positive = pointing end)
    v = dx * math.cos(a) + dy * math.sin(a)
    base_r = 0.56 * R
    mb = sc.cov(r - base_r)
    eb = 1 - (1 - np.clip((base_r - r) / 3.0, 0, 1)) ** 2
    hb = hw.PLATE_H + 9.0 * eb
    # pointer bar: width tapers from 0.42 D at the back to 0.16 D at the tip; length -0.55 R .. +0.98 R
    t = np.clip((u + 0.55 * R) / (1.53 * R), 0, 1)
    half = (0.21 * D * (1 - t) + 0.08 * D * t)
    dbar = np.maximum(np.abs(v) - half, np.maximum(-0.55 * R - u, u - 0.98 * R))
    mbar = sc.cov(dbar)
    ebar = 1 - (1 - np.clip(-dbar / 4.0, 0, 1)) ** 2
    crown = 3.0 * (1 - (v / (half + 1e-3)) ** 2).clip(0, 1)
    hbar = hw.PLATE_H + 13.0 * ebar + 2.0 * crown * ebar - 4.0 * np.clip((u - 0.3 * R) / (0.7 * R), 0, 1) * ebar
    h = np.maximum(hb * mb, hbar * mbar)
    m = np.maximum(mb, mbar)
    sc.put(sl, m, h=np.where(m > 0, h, sc.hgt[sl]), alb=hw.lin(list(col)), rough=0.22, metal=0.0)
    lm = sc.cov(np.maximum(np.abs(v) - max(1.2, 0.025 * D), np.maximum(0.1 * R - u, u - 0.9 * R)))
    sc.put(sl, lm * mbar, alb=line, rough=0.4)

def skirt_knob(sc, cx, cy, D, ang, skirt=(30, 28, 30), cap=(200, 196, 186), index=None):
    """wide flat skirt with an index line, a smaller fluted cap on top"""
    index = hw.CREAM if index is None else index
    R = D / 2
    g = sc.grid(cx - R - 2, cy - R - 2, cx + R + 2, cy + R + 2)
    if g is None: return
    sl, X, Y = g
    dx, dy = X - cx, Y - cy
    r = np.hypot(dx, dy)
    th = np.arctan2(dx, -dy)
    a = math.radians(ang)
    ms = sc.cov(r - R)
    es = 1 - (1 - np.clip((R - r) / 2.5, 0, 1)) ** 2
    hs = hw.PLATE_H + 3.2 * es - 0.8 * np.clip(r / R, 0, 1) ** 4
    rc = 0.6 * R
    mc = sc.cov(r - rc)
    ec = 1 - (1 - np.clip((rc - r) / 2.0, 0, 1)) ** 2
    flutes = 0.35 * np.abs(np.sin(9 * (th - a))) ** 0.5 * np.clip((r - 0.75 * rc) / (0.25 * rc), 0, 1)
    hc = hw.PLATE_H + 3.2 + 10.0 * ec - flutes - 0.6 * (r / rc) ** 2
    h = np.where(mc > 0.5, hc, hs)
    sc.put(sl, ms, h=h, alb=hw.lin(list(skirt)), rough=0.3)
    sc.put(sl, mc, alb=hw.lin(list(cap)), rough=0.35, metal=0.0)
    u = dx * math.sin(a) - dy * math.cos(a); v = dx * math.cos(a) + dy * math.sin(a)
    lm = sc.cov(np.maximum(np.abs(v) - max(1.0, 0.02 * D), np.maximum(rc + 1 - u, u - R + 2)))
    sc.put(sl, lm, alb=index, rough=0.45)
    cm = sc.cov(np.maximum(np.abs(v) - max(1.0, 0.018 * D), np.maximum(0.15 * rc - u, u - 0.85 * rc)))
    sc.put(sl, cm, alb=hexc('201c1c'), rough=0.5)

KNOB = {'knurl': knurl_knob, 'chicken': chicken_knob, 'skirt': skirt_knob}

def ticks(sc, cx, cy, r0, n, major, length=(5.0, 3.0), width=(1.2, 0.8), bip=False):
    g = sc.grid(cx - r0 - 10, cy - r0 - 10, cx + r0 + 10, cy + r0 + 10)
    sl, X, Y = g
    m = np.zeros_like(X)
    for i in range(n):
        p = i / (n - 1); a = math.radians(-135 + 270 * p)
        maj = i in major
        L, w = (length[0], width[0]) if maj else (length[1], width[1])
        m = np.maximum(m, sc.cov(sd_seg(X, Y, cx + r0 * math.sin(a), cy - r0 * math.cos(a), cx + (r0 + L) * math.sin(a), cy - (r0 + L) * math.cos(a), w / 2)))
    full = np.zeros((sc.H, sc.W), np.float32); full[sl] = m
    return full

def ring_dots(sc, cx, cy, r0, n, lit_upto, col_on, col_off):
    """small lamp dots around a knob (an LED collar): the lit ones show the value"""
    for i in range(n):
        p = i / (n - 1); a = math.radians(-135 + 270 * p)
        x, y = cx + r0 * math.sin(a), cy - r0 * math.cos(a)
        g = sc.grid(x - 3.5, y - 3.5, x + 3.5, y + 3.5)
        sl, X, Y = g
        rr = np.hypot(X - x, Y - y)
        mk = sc.cov(rr - 2.4)
        on = p <= lit_upto + 1e-6
        sc.put(sl, mk, h=hw.PLATE_H + 0.8 * np.sqrt(np.clip(1 - (rr / 2.4) ** 2, 0, 1)), alb=col_on * 0.5 if on else col_off, rough=0.1,
               emis=(col_on[None, None, :] * 0.9 * mk[..., None]) if on else None)

# ------------------------------------------------------------------ switches
def bat_toggle(sc, cx, cy, up, horizontal=False):
    """bat-handle toggle: hex nut, chrome lever leaning toward the selected position"""
    g = sc.grid(cx - 40, cy - 40, cx + 40, cy + 40)
    sl, X, Y = g
    dx, dy = X - cx, Y - cy
    # hex nut
    ang = np.arctan2(dy, dx); rr = np.hypot(dx, dy)
    hexr = 16.0 / np.cos(((ang + math.pi / 6) % (math.pi / 3)) - math.pi / 6)
    mn = sc.cov(rr - hexr)
    sc.put(sl, mn, h=hw.PLATE_H + 3.0 * (1 - (1 - np.clip((hexr - rr) / 1.5, 0, 1)) ** 2), alb=lin([150, 150, 155]), rough=0.25, metal=1.0)
    collar = sc.cov(rr - 9.5)
    sc.put(sl, collar, h=hw.PLATE_H + 5.0, alb=lin([170, 170, 176]), rough=0.2, metal=1.0)
    # lever: a tapered capsule from the centre toward the chosen side, rising
    s = 1 if up else -1
    ax, ay = cx, cy
    bx, by = (cx + 30 * s, cy) if horizontal else (cx, cy - 30 * s)
    px, py = X - ax, Y - ay; ddx, ddy = bx - ax, by - ay
    t = np.clip((px * ddx + py * ddy) / (ddx * ddx + ddy * ddy), 0, 1)
    rad = 4.2 + 3.0 * t
    d = np.hypot(px - ddx * t, py - ddy * t) - rad
    ml = sc.cov(d)
    hl = hw.PLATE_H + 7.0 + 14.0 * t + 2.0 * np.sqrt(np.clip(1 - (np.hypot(px - ddx * t, py - ddy * t) / rad) ** 2, 0, 1))
    sc.put(sl, ml, h=np.maximum(sc.hgt[sl], hl * ml), alb=lin([196, 196, 202]), rough=0.16, metal=1.0)

def push_button(sc, cx, cy, r, down, cap=(24, 22, 26)):
    g = sc.grid(cx - r - 6, cy - r - 6, cx + r + 6, cy + r + 6)
    sl, X, Y = g
    rr = np.hypot(X - cx, Y - cy)
    collar = sc.cov(rr - (r + 4))
    sc.put(sl, collar, h=hw.PLATE_H + 1.4 * (1 - (1 - np.clip((r + 4 - rr) / 1.5, 0, 1)) ** 2), alb=lin([44, 42, 46]), rough=0.3, metal=1.0)
    hole = sc.cov(rr - (r + 1))
    sc.put(sl, hole, h=hw.PLATE_H - 1.0, alb=hexc('0a0303'), rough=0.8)
    capm = sc.cov(rr - r)
    top = 1.0 if down else 4.0
    hc = hw.PLATE_H + top + 2.0 * np.sqrt(np.clip(1 - (rr / r) ** 2, 0, 1)) ** 0.6
    sc.put(sl, capm, h=hc, alb=hw.lin(list(cap)), rough=0.28)

# ------------------------------------------------------------------ meters
def edgewise_meter(sc, x, y, w, h, gr_db, face='dark'):
    """a small edgewise-style GR meter: shallow arc, needle pivoting below the window"""
    bez = 6
    inner = (x + bez, y + bez, w - 2 * bez, h - 2 * bez)
    fh = hw.PLATE_H - 1.6
    if face == 'dark':
        fx, fy, fw, fhh = inner
        def falb(X, Y):
            t = np.clip(np.hypot((X - (fx + fw / 2)) / (0.7 * fw), (Y - (fy + fhh)) / (0.9 * fhh)), 0, 1)[..., None]
            return (hexc('2c1a12') * (1 - t) + hexc('120a06') * t).astype(np.float32)
        ink, glow = hw.FACE_INK, hexc('ff9a4a') * 0.04
    else:
        def falb(X, Y): return np.broadcast_to(hexc('e8dcc0'), X.shape + (3,)).astype(np.float32)
        ink, glow = hexc('2a1a14'), hexc('fff2d0') * 0.05
    hw.bezel(sc, (x, y, w, h), inner, fh, falb, 0.9)
    g = sc.grid(*inner[:2], inner[0] + inner[2], inner[1] + inner[3])
    sl, X, Y = g
    fx, fy, fw, fhh = inner
    R = fw * 0.95
    px, py = fx + fw / 2, fy + fhh * 0.82 + R * math.cos(math.radians(0)) * 0 + R - fhh * 0.55
    span = math.asin(min(0.95, (fw * 0.40) / R))
    def angle(d): return -span + 2 * span * (1 - d / 20.0)
    rr = np.hypot(X - px, Y - py); an = np.arctan2(X - px, -(Y - py))
    inside = sc.cov(sd_rrect(X, Y, *inner, 2))
    m = sc.cov(np.maximum(np.abs(rr - R) - 0.5, (np.abs(an) - span) * R)) * 0.9
    def seg(a, r0, r1, wd):
        return sc.cov(sd_seg(X, Y, px + r0 * math.sin(a), py - r0 * math.cos(a), px + r1 * math.sin(a), py - r1 * math.cos(a), wd / 2))
    for d in range(0, 21, 2): m = np.maximum(m, seg(angle(d), R - (9 if d % 4 == 0 else 5), R, 1.2 if d % 4 == 0 else 0.8))
    full = np.zeros((sc.H, sc.W), np.float32); full[sl] = m * inside
    items = [dict(font=F_MET, size=11, text=str(d), x=px + (R + 11) * math.sin(angle(d)), y=py - (R + 11) * math.cos(angle(d))) for d in (0, 4, 8, 12, 16, 20)]
    items.append(dict(font=F_MET, size=9.5, text='GR dB', x=fx + fw / 2, y=fy + fhh - 12))
    full = np.maximum(full, sc.text_mask(items))
    sc.ink(full, ink, raise_h=0.0, rough=0.7)
    gl = np.exp(-(((X - (fx + fw / 2)) / (0.6 * fw)) ** 2 + ((Y - (fy + fhh * 0.8)) / (0.6 * fhh)) ** 2))
    sc.emis[sl] += glow[None, None, :] * (gl * inside)[..., None]
    # the needle (live-drawn in the plugin; shown here at a sample reading)
    a = angle(gr_db)
    nd = sc.cov(sd_seg(X, Y, px + (R - fhh * 0.85) * math.sin(a), py - (R - fhh * 0.85) * math.cos(a), px + (R + 4) * math.sin(a), py - (R + 4) * math.cos(a), 0.8))
    sh = sc.cov(sd_seg(X, Y, px + 3 + (R - fhh * 0.85) * math.sin(a), py + 4 - (R - fhh * 0.85) * math.cos(a), px + 3 + (R + 4) * math.sin(a), py + 4 - (R + 4) * math.cos(a), 1.4))
    sc.alb[sl] *= (1 - 0.35 * (sh * inside)[..., None])
    sc.put(sl, nd * inside, alb=hexc('c8261c') if face != 'dark' else hexc('f3e8d2'), rough=0.5)

def led_ladder(sc, x, y, n, step, lit, col_on, col_off, w=14, h=8, vertical=False):
    for i in range(n):
        cx = x + (0 if vertical else i * step); cy = y - (i * step if vertical else 0)
        g = sc.grid(cx - w / 2 - 2, cy - h / 2 - 2, cx + w / 2 + 2, cy + h / 2 + 2)
        sl, X, Y = g
        d = sd_rrect(X, Y, cx - w / 2 - 1.5, cy - h / 2 - 1.5, w + 3, h + 3, 1.5)
        sc.put(sl, sc.cov(d), h=hw.PLATE_H - 0.8, alb=hexc('0a0606'), rough=0.6)
        dl = sd_rrect(X, Y, cx - w / 2, cy - h / 2, w, h, 1.0)
        ml = sc.cov(dl)
        on = i < lit
        c = col_on[i] if isinstance(col_on, list) else col_on
        sc.put(sl, ml, h=hw.PLATE_H - 0.2 + 0.6 * np.clip(-dl / 2, 0, 1), alb=(c * 0.5) if on else col_off, rough=0.08,
               emis=(c[None, None, :] * 1.0 * ml[..., None]) if on else None)

# ------------------------------------------------------------------ the four designs
def render(sc, binary, work, samples):
    return hw.to_srgb8(strip.light_falloff(sc, hw.render(sc, binary, work, samples)))

def wordmark(sc, x, y, size, mode='deboss', col=None):
    m = sc.text_mask([dict(font=F_CAT8, size=size, text='அன்பு', x=x, y=y, baseline=True)])
    if mode == 'deboss':
        lb = ndimage.gaussian_filter(m, 0.3 * sc.k)
        sc.hgt -= 0.9 * lb
        sc.alb *= (1 - 0.18 * lb)[..., None]
    else:
        sc.ink(m, col, raise_h=0.04, rough=0.42, metal=0.3)
    el('Wordmark', 'wordmark', int(x - 2.2 * size / 2), int(y - size), int(2.2 * size), int(size * 1.2))

def design_A(sc):
    """A 'Heritage': the 1.0 oxblood, zari border and knurled knobs, set as a 500-series module.
       Edgewise GR meter at the top, Peak Reduction big, Color as a long fader, In/Out pair, Mix + Auto Gain."""
    plate(sc, hexc('9a2a26'), hexc('771b1d'))
    gold = border_lines(sc, BAR + 8, None)
    items = []
    for sx, sy, a in ((32, 108, 118), (428, 108, 37), (32, 1580, 152), (428, 1580, 64)): screw(sc, sx, sy, a)
    edgewise_meter(sc, 100, 136, 260, 120, 6.0); el('GR meter', 'display', 100, 136, 260, 120)
    # Peak Reduction
    cx, cy, D = 230, 444, 156
    items.append(label('controlLabel', 'PEAK REDUCTION', cx, 296)); el('PR label', 'label', 160, 288, 140, 16)
    hw.lamp_ring(sc, cx, cy, 100, lit=True)
    gold = np.maximum(gold, ticks(sc, cx, cy, 105, 21, set(range(0, 21, 2))))
    for v in range(0, 101, 20):
        a = math.radians(-135 + 270 * v / 100); items.append(label('rangeLabel', str(v), cx + 122 * math.sin(a), cy - 122 * math.cos(a)))
    knurl_knob(sc, cx, cy, D, -135 + 270 * 0.4); el('Peak Reduction', 'control', cx - 78, cy - 78, 156, 156)
    # mode toggle
    ty = 624
    bat_toggle(sc, 230, ty, up=False, horizontal=True); el('Mode', 'control', 196, ty - 36, 68, 72)
    items += [label('switchLabel', 'COMPRESS', 176, ty, anchor='r'), label('switchLabel', 'LIMIT', 284, ty, anchor='l')]
    # Color fader (long throw) + In/Out
    hw.FADER_X, hw.FADER_Y0, hw.FADER_Y1 = 108, 720, 1100
    hw.fader_slot(sc); hw.fader_cap(sc, 1100 - 380 * 0.3); el('Color', 'control', 84, 712, 48, 396)
    items.append(label('controlLabel', 'COLOR', 108, 680))
    g = sc.grid(130, 700, 200, 1120); sl, X, Y = g; m = np.zeros_like(X)
    for i in range(11):
        yy = 1100 - 38 * i; mj = i % 5 == 0
        m = np.maximum(m, sc.cov(sd_rrect(X, Y, 136, yy - 0.5, 12 if mj else 7, 1.0 if mj else 0.8, 0.3)))
    gold[sl] = np.maximum(gold[sl], m)
    for i, t in ((0, '0'), (5, '50'), (10, '100')): items.append(label('rangeLabel', t, 156, 1100 - 38 * i, anchor='l'))
    for name, kx, ky, pos in (('INPUT', 316, 760, 0.5), ('OUTPUT', 316, 960, 0.56)):
        items.append(label('controlLabel', name, kx, ky - 72))
        hw.lamp_ring(sc, kx, ky, 46, lit=True)
        gold = np.maximum(gold, ticks(sc, kx, ky, 51, 9, {0, 4, 8}, (4, 2.5), (1.0, 0.75)))
        items += [label('rangeLabel', '−24', kx - 48, ky + 52, anchor='r'), label('rangeLabel', '+24', kx + 48, ky + 52, anchor='l')]
        knurl_knob(sc, kx, ky, 68, -135 + 270 * pos); el(name.title(), 'control', kx - 34, ky - 34, 68, 68)
    # Mix + Auto Gain
    my = 1236
    items.append(label('controlLabel', 'MIX', 148, my - 72))
    hw.lamp_ring(sc, 148, my, 46, lit=True)
    gold = np.maximum(gold, ticks(sc, 148, my, 51, 11, {0, 5, 10}, (4, 2.5), (1.0, 0.75)))
    items += [label('rangeLabel', 'DRY', 100, my + 52, anchor='r'), label('rangeLabel', 'WET', 196, my + 52, anchor='l')]
    knurl_knob(sc, 148, my, 68, 135); el('Mix', 'control', 114, my - 34, 68, 68)
    items.append(label('controlLabel', 'AUTO GAIN', 316, my - 72))
    push_button(sc, 316, my + 4, 18, False); el('Auto Gain', 'control', 294, my - 18, 44, 44)
    hw.jewel(sc, 316, my - 38, True)
    wordmark(sc, 230, 1460, 56);
    gold = np.maximum(gold, sc.text_mask(items))
    sc.ink(gold, hw.GOLD, raise_h=0.04, rough=0.42, metal=0.35)
    return dict(plateBase='#9a2a26', inkMode='light')

def design_B(sc):
    """B 'Ivory': a cream broadcast panel with oxblood print, black chicken-head knobs, an amber LED ladder for
       GR, toggle for the mode, push buttons with lamps. Light plate -> the bar's dark ink."""
    plate(sc, hexc('e9e0cb'), hexc('ddd2b9'), rough=0.6)
    ink = hexc('6e1a1b')
    stripe(sc, BAR + 8, 4, hexc('7a2021')); stripe(sc, H - 40, 4, hexc('7a2021'))
    items = []
    for sx, sy, a in ((32, 116, 118), (428, 116, 37), (32, 1572, 152), (428, 1572, 64)): screw(sc, sx, sy, a)
    # wordmark top, in oxblood
    wordmark(sc, 230, 196, 48, mode='ink', col=ink)
    # LED ladder GR meter
    lit = 7
    cols = [hexc('ffb341')] * 8 + [hexc('ff6a2a')] * 4
    led_ladder(sc, 104, 268, 12, 22, lit, cols, hexc('3a2018'), w=16, h=8)
    el('GR meter', 'display', 92, 260, 260, 16)
    for i, t in ((0, '1'), (3, '4'), (5, '6'), (7, '10'), (9, '14'), (11, '20')): items.append(label('rangeLabel', t, 104 + 22 * i, 292))
    items.append(label('note', 'GAIN REDUCTION  dB', 230, 316))
    cx, cy = 230, 488
    items.append(label('controlLabel', 'PEAK REDUCTION', cx, 368))
    m = ticks(sc, cx, cy, 86, 11, set(range(11)), (8, 8), (1.4, 1.4))
    for v in range(0, 101, 10):
        a = math.radians(-135 + 270 * v / 100); items.append(label('rangeLabel', str(v), cx + 106 * math.sin(a), cy - 106 * math.cos(a)))
    chicken_knob(sc, cx, cy, 148, -135 + 270 * 0.4); el('Peak Reduction', 'control', cx - 74, cy - 74, 148, 148)
    # mode: two push buttons with lamps
    by = 676
    for name, bx, on in (('COMPRESS', 150, True), ('LIMIT', 310, False)):
        push_button(sc, bx, by, 16, on, cap=(40, 34, 32)); hw.jewel(sc, bx, by - 36, on)
        items.append(label('switchLabel', name, bx, by + 36)); el(name.title(), 'control', bx - 20, by - 20, 40, 40)
    # Color, big chicken head
    cy2 = 896
    items.append(label('controlLabel', 'COLOR', cx, cy2 - 108))
    m = np.maximum(m, ticks(sc, cx, cy2, 70, 11, set(range(11)), (7, 7), (1.3, 1.3)))
    for v in (0, 25, 50, 75, 100):
        a = math.radians(-135 + 270 * v / 100); items.append(label('rangeLabel', str(v), cx + 88 * math.sin(a), cy2 - 88 * math.cos(a)))
    chicken_knob(sc, cx, cy2, 120, -135 + 270 * 0.25); el('Color', 'control', cx - 60, cy2 - 60, 120, 120)
    # In / Out
    ry = 1124
    for name, kx, pos in (('INPUT', 136, 0.5), ('OUTPUT', 324, 0.55)):
        items.append(label('controlLabel', name, kx, ry - 70))
        m = np.maximum(m, ticks(sc, kx, ry, 50, 9, {0, 4, 8}, (5, 3), (1.2, 0.8)))
        items += [label('rangeLabel', '−24', kx - 42, ry + 52, anchor='r'), label('rangeLabel', '+24', kx + 42, ry + 52, anchor='l')]
        chicken_knob(sc, kx, ry, 84, -135 + 270 * pos); el(name.title(), 'control', kx - 42, ry - 42, 84, 84)
    my = 1360
    items.append(label('controlLabel', 'MIX', 136, my - 70))
    m = np.maximum(m, ticks(sc, 136, my, 50, 11, {0, 5, 10}, (5, 3), (1.2, 0.8)))
    items += [label('rangeLabel', 'DRY', 94, my + 52, anchor='r'), label('rangeLabel', 'WET', 178, my + 52, anchor='l')]
    chicken_knob(sc, 136, my, 84, 135); el('Mix', 'control', 94, my - 42, 84, 84)
    items.append(label('controlLabel', 'AUTO GAIN', 324, my - 70))
    push_button(sc, 324, my, 16, False, cap=(40, 34, 32)); hw.jewel(sc, 324, my + 36, False); el('Auto Gain', 'control', 304, my - 20, 40, 40)
    m = np.maximum(m, sc.text_mask(items))
    sc.ink(m, ink, raise_h=0.03, rough=0.45)
    return dict(plateBase='#e9e0cb', inkMode='dark')

def design_C(sc):
    """C 'Graphite': dark anodised plate, silver knurled knobs with an LED collar, a slim oxblood stripe, a
       cream-faced edgewise meter. Peak Reduction and Color as the large pair."""
    plate(sc, hexc('2e2c2e'), hexc('232123'), rough=0.42, metal=0.3, brushed=True)
    items = []
    stripe(sc, BAR + 8, 6, hexc('8a2424'))
    for sx, sy, a in ((32, 116, 118), (428, 116, 37), (32, 1572, 152), (428, 1572, 64)): screw(sc, sx, sy, a)
    edgewise_meter(sc, 92, 148, 276, 128, 6.0, face='cream'); el('GR meter', 'display', 92, 148, 276, 128)
    silver = dict(body=(150, 150, 156), top=(196, 196, 202), chamfer=(220, 220, 226), pointer=hexc('1c1a1a'))
    amber, off = hexc('ffb341'), hexc('2a1a10')
    cx = 230
    for name, cy, D, pos in (('PEAK REDUCTION', 452, 136, 0.4), ('COLOR', 760, 112, 0.25)):
        items.append(label('controlLabel', name, cx, cy - D / 2 - 52))
        ring_dots(sc, cx, cy, D / 2 + 20, 21 if D > 120 else 17, pos, amber, off)
        knurl_knob(sc, cx, cy, D, -135 + 270 * pos, **silver); el(name.title(), 'control', int(cx - D / 2), int(cy - D / 2), D, D)
        items += [label('rangeLabel', '0', cx - (D / 2 + 26) * 0.72, cy + (D / 2 + 26) * 0.72 + 8, anchor='r'),
                  label('rangeLabel', '100', cx + (D / 2 + 26) * 0.72, cy + (D / 2 + 26) * 0.72 + 8, anchor='l')]
    # mode toggle (vertical bat: up = Limit)
    ty = 940
    bat_toggle(sc, 230, ty, up=False); el('Mode', 'control', 196, ty - 36, 68, 72)
    items += [label('switchLabel', 'LIMIT', 230, ty - 52), label('switchLabel', 'COMPRESS', 230, ty + 52)]
    ry = 1144
    for name, kx, pos in (('INPUT', 124, 0.5), ('OUTPUT', 336, 0.56), ('MIX', 230, 1.0)):
        y = ry if name != 'MIX' else ry + 180
        items.append(label('controlLabel', name, kx, y - 64))
        ring_dots(sc, kx, y, 46, 13, pos, amber, off)
        knurl_knob(sc, kx, y, 64, -135 + 270 * pos, **silver); el(name.title(), 'control', kx - 32, y - 32, 64, 64)
    items.append(label('controlLabel', 'AUTO GAIN', 230, ry - 64))
    push_button(sc, 230, ry, 14, True, cap=(150, 150, 156)); hw.jewel(sc, 230, ry + 32, True); el('Auto Gain', 'control', 212, ry - 18, 36, 36)
    wordmark(sc, 230, 1500, 44, mode='ink', col=hexc('c9bfae'))
    sc.ink(sc.text_mask(items), hexc('e9dfcc'), raise_h=0.03, rough=0.45)
    return dict(plateBase='#2e2c2e', inkMode='light')

def design_D(sc):
    """D 'Oxblood twin': oxblood plate with brass trim; two LED ladders (GR and OUT) side by side at the top,
       skirted knobs with cream caps, everything centred on one axis."""
    plate(sc, hexc('8e2522'), hexc('6e1a1b'))
    gold = border_lines(sc, BAR + 8, None, double=False)
    items = []
    for sx, sy, a in ((32, 108, 118), (428, 108, 37), (32, 1580, 152), (428, 1580, 64)): screw(sc, sx, sy, a)
    wordmark(sc, 230, 184, 44, mode='ink', col=hw.GOLD)
    led_ladder(sc, 196, 456, 14, 18, 6, [hexc('ffb341')] * 10 + [hexc('ff6a2a')] * 4, hexc('2a1210'), w=18, h=7, vertical=True)
    led_ladder(sc, 264, 456, 14, 18, 9, [hexc('9fd36a')] * 10 + [hexc('ffb341')] * 2 + [hexc('ff4a2a')] * 2, hexc('2a1210'), w=18, h=7, vertical=True)
    el('GR meter', 'display', 184, 214, 92, 250)
    items += [label('note', 'GR', 196, 488), label('note', 'OUT', 264, 488)]
    cx = 230
    for name, cy, D, pos in (('PEAK REDUCTION', 676, 140, 0.4), ('COLOR', 952, 112, 0.25)):
        items.append(label('controlLabel', name, cx, cy - D / 2 - 48))
        gold = np.maximum(gold, ticks(sc, cx, cy, D / 2 + 10, 11, set(range(11)), (6, 6), (1.2, 1.2)))
        skirt_knob(sc, cx, cy, D, -135 + 270 * pos, skirt=(26, 24, 26), cap=(214, 204, 182)); el(name.title(), 'control', int(cx - D / 2), int(cy - D / 2), D, D)
    by = 1128
    for name, bx, on in (('COMPRESS', 134, True), ('LIMIT', 326, False)):
        push_button(sc, bx, by, 14, on); hw.jewel(sc, bx, by - 32, on); items.append(label('switchLabel', name, bx, by + 32))
        el(name.title(), 'control', bx - 18, by - 18, 36, 36)
    ry = 1300
    for name, kx, pos in (('INPUT', 110, 0.5), ('OUTPUT', 230, 0.55), ('MIX', 350, 1.0)):
        items.append(label('controlLabel', name, kx, ry - 60, slot=104))
        gold = np.maximum(gold, ticks(sc, kx, ry, 42, 9, {0, 4, 8}, (4, 4), (1.0, 1.0)))
        skirt_knob(sc, kx, ry, 72, -135 + 270 * pos, skirt=(26, 24, 26), cap=(214, 204, 182)); el(name.title(), 'control', kx - 36, ry - 36, 72, 72)
    items.append(label('controlLabel', 'AUTO GAIN', 230, 1440))
    push_button(sc, 230, 1484, 14, False); hw.jewel(sc, 270, 1484, False); el('Auto Gain', 'control', 212, 1466, 36, 36)
    gold = np.maximum(gold, sc.text_mask(items))
    sc.ink(gold, hw.GOLD, raise_h=0.04, rough=0.42, metal=0.35)
    return dict(plateBase='#8e2522', inkMode='light')

DESIGNS = {'A': ('Heritage', design_A), 'B': ('Ivory', design_B), 'C': ('Graphite', design_C), 'D': ('Oxblood twin', design_D)}

def _main():
    binary, work, outdir = sys.argv[1:4]
    if 'round2' in sys.argv[4:]:
        os.makedirs(outdir, exist_ok=True)
        round2(binary, work, outdir, int(next((a for a in sys.argv[4:] if a.isdigit()), '16')))
        return
    which = [a for a in sys.argv[4:] if a in DESIGNS] or list(DESIGNS)
    samples = int(next((a for a in sys.argv[4:] if a.isdigit()), '16'))
    os.makedirs(outdir, exist_ok=True)
    for key in which:
        ELEMENTS.clear(); PRINTED.clear()
        name, fn = DESIGNS[key]
        sc = Scene((0, 0, W, H), hw.K)
        info = fn(sc)
        strip.wear(sc)
        img = render(sc, binary, os.path.join(work, key), samples)
        Image.fromarray(img).save(os.path.join(outdir, f'study_{key}.png'))
        json.dump(dict(product='Anbu', study=f'{key} {name}', window=[W, H], barRows=2, wearLevel=strip.WEAR, elements=ELEMENTS, texts=PRINTED, **info),
                  open(os.path.join(outdir, f'study_{key}.json'), 'w'), indent=1)
        print(key, name, img.shape, flush=True)


# ================================================================== round 2: design B refined (owner, 2026-12-12)
# "I like B the best. meter looks horrible: it's supposed to be an analog meter rendered in the same way as the rest
#  of the plugin parts. knobs are 'wrong' ... associate the chosen type of knobs with values that have a 'lock on'
#  them. layout feels weird - maybe the backplate is lacking design?"
GLASS = []   # windows that get a glass sheen in post (x, y, w, h)

def fluted_knob(sc, cx, cy, D, ang, body=(20, 19, 21), line=None, flutes=None):
    """continuous control knob: black bakelite, fluted grip, domed top with an inlaid index line"""
    line = hw.CREAM if line is None else line
    R = D / 2
    n = flutes or (24 if D > 100 else 18)
    g = sc.grid(cx - R - 2, cy - R - 2, cx + R + 2, cy + R + 2)
    sl, X, Y = g
    dx, dy = X - cx, Y - cy
    r = np.hypot(dx, dy); th = np.arctan2(dx, -dy); a = math.radians(ang)
    edge = R * (1 - 0.035 * np.abs(np.sin(n / 2 * (th - a))) ** 0.7)       # scalloped silhouette (rotates with the knob)
    m = sc.cov(r - edge)
    e = 1 - (1 - np.clip((edge - r) / 2.2, 0, 1)) ** 2
    Ht = 6.0 + 0.10 * D
    dome = 0.9 * (1 - (r / R) ** 2)
    rim = np.clip((r - 0.78 * R) / (0.22 * R), 0, 1)
    h = hw.PLATE_H + (Ht + dome) * e - 1.2 * rim ** 2
    sc.put(sl, m, h=h, alb=hw.lin(list(body)), rough=0.2, metal=0.0)
    u = dx * math.sin(a) - dy * math.cos(a); v = dx * math.cos(a) + dy * math.sin(a)
    lm = sc.cov(np.maximum(np.abs(v) - max(1.3, 0.022 * D), np.maximum(0.12 * R - u, u - (R - 1.5))))
    sc.hgt[sl] -= 0.25 * lm
    sc.put(sl, lm * m, alb=line, rough=0.45)

def capped_knob(sc, cx, cy, D, ang, skirt=(22, 20, 22), index=None):
    """continuous knob: black skirt with an index line, spun aluminium cap insert"""
    index = hw.CREAM if index is None else index
    R = D / 2
    g = sc.grid(cx - R - 2, cy - R - 2, cx + R + 2, cy + R + 2)
    sl, X, Y = g
    dx, dy = X - cx, Y - cy
    r = np.hypot(dx, dy); th = np.arctan2(dx, -dy); a = math.radians(ang)
    body_r = 0.74 * R
    ms = sc.cov(r - R)
    es = 1 - (1 - np.clip((R - r) / 2.0, 0, 1)) ** 2
    hs = hw.PLATE_H + 3.0 * es
    mb = sc.cov(r - body_r)
    eb = 1 - (1 - np.clip((body_r - r) / 2.0, 0, 1)) ** 2
    grip = 0.3 * np.abs(np.sin(30 * (th - a))) ** 0.6 * np.clip((r - 0.86 * body_r) / (0.14 * body_r), 0, 1)
    hb = hw.PLATE_H + 3.0 + (9.0 + 0.06 * D) * eb - grip
    h = np.where(mb > 0.5, hb, hs)
    sc.put(sl, ms, h=h, alb=hw.lin(list(skirt)), rough=0.26)
    cap_r = 0.62 * R
    mc = sc.cov(r - cap_r)
    sc.put(sl, mc, h=hb - 0.4, alb=lin([186, 186, 192]), rough=0.3, metal=1.0, aniso=1.0, t=(-dy / (r + 1e-6), dx / (r + 1e-6)))
    sc.hgt[sl] += (0.005 * np.sin(r * sc.k * 2.1)) * mc
    u = dx * math.sin(a) - dy * math.cos(a); v = dx * math.cos(a) + dy * math.sin(a)
    lm = sc.cov(np.maximum(np.abs(v) - max(1.0, 0.018 * D), np.maximum(body_r + 1.5 - u, u - R + 1.5)))
    sc.put(sl, lm, alb=index, rough=0.45)
    cm = sc.cov(np.maximum(np.abs(v) - max(1.0, 0.016 * D), np.maximum(0.2 * cap_r - u, u - 0.92 * cap_r)))
    sc.put(sl, cm, alb=hexc('1a1616'), rough=0.5, metal=0.0)

def round_knob(sc, cx, cy, D, ang):
    """continuous knob: the 1.0 knurled knob in gloss black, cream index"""
    knurl_knob(sc, cx, cy, D, ang, body=(26, 25, 28), top=(40, 40, 44), chamfer=(90, 90, 96))

B_KNOBS = {'fluted': fluted_knob, 'capped': capped_knob, 'round': round_knob}

def analog_meter(sc, x, y, w, h, gr_db, label='GAIN REDUCTION'):
    """a moving-coil GR meter: black bakelite housing, recessed cream dial with printed scale, needle with its
       shadow, pivot cover; the glass sheen is added after the render (the renderer has no transparency)"""
    g = sc.grid(x - 3, y - 3, x + w + 3, y + h + 3)
    sl, X, Y = g
    d = sd_rrect(X, Y, x, y, w, h, 10)
    m = sc.cov(d)
    e = 1 - (1 - np.clip(-d / 4.0, 0, 1)) ** 2
    sc.put(sl, m, h=hw.PLATE_H + 5.0 * e, alb=lin([24, 22, 24]), rough=0.2)
    fx, fy, fw, fh = x + 12, y + 12, w - 24, h - 24
    di = sd_rrect(X, Y, fx, fy, fw, fh, 4)
    mi = sc.cov(di)
    wall = np.clip(-di / 1.4, 0, 1)
    face_h = hw.PLATE_H + 0.6
    t = np.clip(np.hypot((X - (fx + fw / 2)) / (0.75 * fw), (Y - (fy + fh)) / (1.1 * fh)), 0, 1)[..., None]
    alb = hexc('efe6cf') * (1 - 0.10 * t)
    sc.put(sl, mi, h=face_h + (hw.PLATE_H + 5.0 - face_h) * (1 - wall), alb=alb, rough=0.75)
    inside = sc.cov(sd_rrect(X, Y, fx + 2, fy + 2, fw - 4, fh - 4, 3))
    px, py = fx + fw / 2, fy + fh - 2              # the movement's pivot, under the cover at the bottom edge
    R = fh - 36                                    # scale radius
    span = math.radians(48)
    def angle(db): return -span + 2 * span * (1 - db / 20.0)
    rr = np.hypot(X - px, Y - py); an = np.arctan2(X - px, -(Y - py))
    ink = sc.cov(np.maximum(np.abs(rr - R) - 0.55, (np.abs(an) - span) * R)) * 0.95
    red = sc.cov(np.maximum(np.abs(rr - (R - 3.5)) - 1.6, np.maximum(an - angle(0.0), angle(3.0) - an) * R))   # 0-3 dB: the working range
    def seg(a, r0, r1, wd):
        return sc.cov(sd_seg(X, Y, px + r0 * math.sin(a), py - r0 * math.cos(a), px + r1 * math.sin(a), py - r1 * math.cos(a), wd / 2))
    for db in range(0, 21):
        mj = db % 5 == 0
        ink = np.maximum(ink, seg(angle(db), R, R + (8 if mj else 4.5), 1.2 if mj else 0.75))
    full = np.zeros((sc.H, sc.W), np.float32); full[sl] = ink * inside
    items = [dict(font=F_MET, size=11, text=str(db), x=px + (R + 17) * math.sin(angle(db)), y=py - (R + 17) * math.cos(angle(db))) for db in (0, 5, 10, 15, 20)]
    items.append(dict(font=F[('Archivo', 600)], size=9.5, text=label, x=px, y=py - 44, track=0.12))   # inside the arc, above the cover
    items.append(dict(font=F[('Archivo', 500)], size=9.5, text='dB', x=fx + fw - 22, y=fy + fh - 14))
    full = np.maximum(full, sc.text_mask(items))
    sc.ink(full, hexc('201814'), raise_h=0.0, rough=0.7)
    sc.put(sl, red * inside, alb=hexc('9a2a26'), rough=0.6)
    # needle shadow (soft, lower right) and needle
    a = angle(gr_db)
    r0, r1 = 6, R + 6                              # from the pivot (under the cover) to just past the scale
    sh = ndimage.gaussian_filter(seg(a, r0, r1, 2.0).astype(np.float32), 1.2 * sc.k)
    sh = np.roll(np.roll(sh, int(3 * sc.k), 0), int(3 * sc.k), 1)
    sc.alb[sl] *= (1 - 0.45 * (sh * inside)[..., None])
    sc.put(sl, seg(a, r0, r1, 1.0) * inside, h=face_h + 2.0, alb=hexc('141010'), rough=0.4)
    # pivot cover: a black half-dome at the bottom edge of the dial
    cr = 18
    dm = sc.cov(np.hypot(X - px, Y - py) - cr) * inside
    sc.put(sl, dm, h=face_h + 3.0 * np.sqrt(np.clip(1 - (np.hypot(X - px, Y - py) / cr) ** 2, 0, 1)), alb=lin([18, 16, 18]), rough=0.2)
    GLASS.append((fx, fy, fw, fh))
    el('GR meter', 'display', x, y, w, h)

def section(sc, x, y, w, h, title, items, rules):
    """printed section frame (1 px ink, 50 %) with its heading breaking the top line (typography sectionHeading)"""
    from PIL import ImageFont
    wgt, size, track = ROLES['sectionHeading']
    f = ImageFont.truetype(F[('ArchivoExpanded', wgt)], 100)
    tw = (sum(f.getlength(c) for c in title) + track * 100 * (len(title) - 1)) * size / 100
    g = sc.grid(x - 2, y - 2, x + w + 2, y + h + 2)
    sl, X, Y = g
    d = np.abs(sd_rrect(X, Y, x, y, w, h, 6)) - 0.5
    fr = sc.cov(d) * 0.5
    gap = (np.abs(X - (x + w / 2)) < tw / 2 + 10) & (Y < y + 4)
    fr = np.where(gap, 0, fr)
    rules[sl] = np.maximum(rules[sl], fr)
    items.append(label('sectionHeading', title, x + w / 2, y))
    el(title.title() + ' section', 'section', x, y, w, h)

def nameplate(sc, cx, cy, w, h, lines):
    g = sc.grid(cx - w / 2 - 2, cy - h / 2 - 2, cx + w / 2 + 2, cy + h / 2 + 2)
    sl, X, Y = g
    d = sd_rrect(X, Y, cx - w / 2, cy - h / 2, w, h, 3)
    m = sc.cov(d)
    e = 1 - (1 - np.clip(-d / 1.2, 0, 1)) ** 2
    sc.put(sl, m, h=hw.PLATE_H + 0.9 * e, alb=lin([176, 174, 170]), rough=0.34, metal=1.0, aniso=0.9, t=(np.ones_like(X), np.zeros_like(X)))
    for rx in (cx - w / 2 + 8, cx + w / 2 - 8):
        rr = np.hypot(X - rx, Y - cy)
        rv = sc.cov(rr - 2.6)
        sc.put(sl, rv, h=hw.PLATE_H + 0.9 + 0.8 * np.sqrt(np.clip(1 - (rr / 2.6) ** 2, 0, 1)), alb=lin([150, 148, 146]), rough=0.25, metal=1.0, aniso=0.0)
    mk = sc.text_mask(lines)
    sc.hgt -= 0.12 * mk
    sc.ink(mk, hexc('1c1818'), raise_h=0.0, rough=0.6)
    el('Nameplate', 'other', int(cx - w / 2), int(cy - h / 2), w, h)

def badge(sc, cx, cy, w, h, text):
    """an oxblood enamel badge in a polished rim, the product name in cream (the product's own wordmark space)"""
    g = sc.grid(cx - w / 2 - 3, cy - h / 2 - 3, cx + w / 2 + 3, cy + h / 2 + 3)
    sl, X, Y = g
    d = sd_rrect(X, Y, cx - w / 2, cy - h / 2, w, h, 5)
    m = sc.cov(d)
    e = 1 - (1 - np.clip(-d / 1.6, 0, 1)) ** 2
    sc.put(sl, m, h=hw.PLATE_H + 1.4 * e, alb=lin([190, 168, 120]), rough=0.22, metal=1.0)
    di = sd_rrect(X, Y, cx - w / 2 + 3, cy - h / 2 + 3, w - 6, h - 6, 3)
    sc.put(sl, sc.cov(di), h=hw.PLATE_H + 1.1, alb=hexc('6e1a1b'), rough=0.18)
    mk = sc.text_mask([dict(font=F[('ArchivoExpanded', 700)], size=13, text=text, x=cx, y=cy, track=0.24)])
    sc.ink(mk, hexc('efe6cf'), raise_h=0.0, rough=0.4)
    PRINTED.append(dict(text=text, role='sectionHeading', family='Archivo Expanded', size=13, weight=700, kind='print'))
    el('Badge', 'wordmark', int(cx - w / 2), int(cy - h / 2), w, h)

def design_B2(sc, knob_style='fluted'):
    """B 'Ivory', round 2: analog meter, continuous knobs, printed section frames, header band, nameplate"""
    kfn = B_KNOBS[knob_style]
    ink = hexc('6e1a1b')
    plate(sc, hexc('e9e0cb'), hexc('ddd2b9'), rough=0.6)
    rules = np.zeros((sc.H, sc.W), np.float32)
    items = []
    for sx, sy, a in ((36, 100, 118), (424, 100, 37), (36, 1584, 152), (424, 1584, 64)): screw(sc, sx, sy, a)
    # header band: oxblood print, the wordmark reversed out of it
    g = sc.grid(56, 88, 404, 224); sl, X, Y = g
    band = sc.cov(sd_rrect(X, Y, 60, 92, 340, 128, 8))
    sc.put(sl, band, alb=hexc('7a2021'), rough=0.5)
    sc.hgt[sl] += 0.02 * band
    wm = sc.text_mask([dict(font=F_CAT8, size=50, text='அன்பு', x=230, y=172, baseline=True)])
    sc.ink(wm, hexc('efe6cf'), raise_h=0.0, rough=0.45)
    sub = sc.text_mask([label('note', 'OPTICAL  LEVELLER', 230, 200)])
    sc.ink(sub, hexc('e6c98e'), raise_h=0.0, rough=0.45)
    el('Header band', 'wordmark', 60, 92, 340, 128)
    analog_meter(sc, 104, 256, 252, 140, 6.0)
    # DYNAMICS: Peak Reduction + mode
    section(sc, 28, 432, 404, 380, 'DYNAMICS', items, rules)
    cx, cy = 230, 584
    items.append(label('controlLabel', 'PEAK REDUCTION', cx, 464))
    rules = np.maximum(rules, ticks(sc, cx, cy, 86, 21, set(range(0, 21, 2)), (7, 4), (1.3, 0.8)))
    for v in range(0, 101, 20):
        a = math.radians(-135 + 270 * v / 100); items.append(label('rangeLabel', str(v), cx + 106 * math.sin(a), cy - 106 * math.cos(a)))
    kfn(sc, cx, cy, 144, -135 + 270 * 0.4); el('Peak Reduction', 'control', cx - 72, cy - 72, 144, 144)
    by = 740
    for name, bx, on in (('COMPRESS', 150, True), ('LIMIT', 310, False)):
        push_button(sc, bx, by, 16, on, cap=(40, 34, 32)); hw.jewel(sc, bx - 36, by, on)
        items.append(label('switchLabel', name, bx, by + 36)); el(name.title(), 'control', bx - 20, by - 20, 40, 40)
    # TONE: Color
    section(sc, 28, 844, 404, 248, 'TONE', items, rules)
    cy2 = 980
    items.append(label('controlLabel', 'COLOR', cx, 876))
    rules = np.maximum(rules, ticks(sc, cx, cy2, 70, 11, set(range(0, 11, 2)), (7, 4), (1.3, 0.8)))
    for v in (0, 25, 50, 75, 100):
        a = math.radians(-135 + 270 * v / 100); items.append(label('rangeLabel', str(v), cx + 88 * math.sin(a), cy2 - 88 * math.cos(a)))
    kfn(sc, cx, cy2, 116, -135 + 270 * 0.25); el('Color', 'control', cx - 58, cy2 - 58, 116, 116)
    # LEVEL: Input, Output, Mix, Auto Gain
    section(sc, 28, 1124, 404, 336, 'LEVEL', items, rules)
    for name, kx, ky, pos, ends in (('INPUT', 136, 1220, 0.5, ('−24', '+24')), ('OUTPUT', 324, 1220, 0.55, ('−24', '+24')),
                                    ('MIX', 136, 1372, 1.0, ('DRY', 'WET'))):
        items.append(label('controlLabel', name, kx, ky - 70))
        rules = np.maximum(rules, ticks(sc, kx, ky, 50, 9 if name != 'MIX' else 11, {0, 4, 8} if name != 'MIX' else {0, 5, 10}, (6, 3.5), (1.2, 0.8)))
        items += [label('rangeLabel', ends[0], kx - 42, ky + 52, anchor='r'), label('rangeLabel', ends[1], kx + 42, ky + 52, anchor='l')]
        kfn(sc, kx, ky, 80, -135 + 270 * pos); el(name.title(), 'control', kx - 40, ky - 40, 80, 80)
    items.append(label('controlLabel', 'AUTO GAIN', 324, 1302))
    push_button(sc, 324, 1372, 16, False, cap=(40, 34, 32)); hw.jewel(sc, 324 - 36, 1372, False); el('Auto Gain', 'control', 304, 1352, 40, 40)
    badge(sc, 230, 1512, 120, 32, 'ANBU')
    m = np.maximum(rules, sc.text_mask(items))
    sc.ink(m, ink, raise_h=0.03, rough=0.45)
    return dict(plateBase='#e9e0cb', inkMode='dark')

def glass_sheen(img, k_out=2):
    """the meter glass: a broad upper-left sheen, a soft band and a lit top edge (after the render)"""
    a = img.astype(np.float32) / 255
    for (x, y, w, h) in GLASS:
        X0, Y0, Wp, Hp = int(x * k_out), int(y * k_out), int(w * k_out), int(h * k_out)
        yy, xx = np.mgrid[0:Hp, 0:Wp].astype(np.float32) / k_out
        dd = (xx * 0.35 + yy) / (h + w * 0.35)
        s = 0.09 * np.clip(1 - dd / 0.5, 0, 1) ** 1.6 + np.exp(-((yy - 0.22 * h - xx * 0.10) / (0.05 * h)) ** 2) * 0.035
        s += 0.10 * np.exp(-yy / 1.2) * np.clip(1 - xx / w, 0.3, 1)
        reg = a[Y0:Y0 + Hp, X0:X0 + Wp]
        a[Y0:Y0 + Hp, X0:X0 + Wp] = reg + (1 - reg) * s[..., None]
    return (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)

def round2(binary, work, outdir, samples):
    for style in ('fluted', 'capped', 'round'):
        ELEMENTS.clear(); PRINTED.clear(); GLASS.clear()
        sc = Scene((0, 0, W, H), hw.K)
        info = design_B2(sc, style)
        strip.wear(sc)
        img = glass_sheen(render(sc, binary, os.path.join(work, 'B2' + style), samples))
        Image.fromarray(img).save(os.path.join(outdir, f'study_B2_{style}.png'))
        json.dump(dict(product='Anbu', study=f'B2 Ivory, {style} knobs', window=[W, H], barRows=2, wearLevel=strip.WEAR, elements=ELEMENTS,
                       texts=PRINTED, **info), open(os.path.join(outdir, f'study_B2_{style}.json'), 'w'), indent=1)
        print('B2', style, flush=True)


if __name__ == '__main__':
    _main()
