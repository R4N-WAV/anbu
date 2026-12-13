"""Anbu 2 face studies, round 3 (owner 2026-12-13): design B 'Ivory' with the capped knob, rendered with real
depth; 520 x 1240 px (a little wider and shorter than the 1 : 3.5 strip, for room); wear level 0 (clean);
four backplate designs on one improved layout.

Depth: the renderer casts shadows up to 40 units along the key and occludes over 14 units, so parts now have
real-world proportions (a knob about as tall as it is wide at this scale, wide rounded edges) and cast long,
soft shadows to the lower right under rig L1.

usage: python3 studies3.py <render_rig> <work dir> <out dir> [frames twotone dials kolam] [samples]
"""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageFont
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ['ANBU_WEAR'] = '0'
import studies as S  # noqa: E402
from studies import hw, hexc, lin, sd_rrect, sd_seg, Scene, label, el, ELEMENTS, PRINTED, F, F_CAT8, F_MET, ROLES  # noqa: E402
import strip  # noqa: E402

W, H = 520, 1240
strip.W, strip.H = W, H
S.W, S.H = W, H
strip.WEAR = 0
IVORY_T, IVORY_B = hexc('ebe3cf'), hexc('dfd5bd')
DIAL = hexc('8e2a26')
OX = hexc('6e1a1b')
CREAMINK = hexc('efe6cf')
PH = hw.PLATE_H

# ------------------------------------------------------------------ parts with real depth
def bevel(d, r):
    """rounded edge profile 0..1 over r units inside a signed distance (quarter circle, not a cone)"""
    t = np.clip(-d / r, 0, 1)
    return np.sqrt(1 - (1 - t) ** 2)

def capped_knob3(sc, cx, cy, D, ang, base=PH):
    """skirted knob with a spun aluminium cap: skirt 0.10 D tall, body 0.42 D tall with a knurled grip band,
       polished chamfer, slightly domed cap. Values proportioned like a real console knob."""
    R = D / 2
    g = sc.grid(cx - R - 2, cy - R - 2, cx + R + 2, cy + R + 2)
    sl, X, Y = g
    dx, dy = X - cx, Y - cy
    r = np.hypot(dx, dy); th = np.arctan2(dx, -dy); a = math.radians(ang)
    # skirt: low disc with a rounded lip
    ds = r - R
    hs = base + 0.10 * D * bevel(ds, 0.06 * D)
    # body: rounded top edge, knurl at the outer rim seen from above
    Rb = 0.76 * R
    db = r - Rb
    Hb = 0.42 * D
    hb = base + 0.10 * D + (Hb - 0.10 * D) * bevel(db, 0.05 * D)
    knurl = 0.012 * D * (np.abs(np.sin(36 * (th - a))) ** 0.6) * np.clip((r - 0.86 * Rb) / (0.14 * Rb), 0, 1) * (db < 0)
    hb = hb - knurl
    # cap: recessed seat with a polished chamfer, then a slightly domed spun disc
    Rc = 0.62 * R
    dc = r - Rc
    hc = base + Hb + 0.004 * D + 0.03 * D * (1 - (r / Rc) ** 2)   # the cap sits flush, slightly domed
    ms = np.clip(0.5 - ds * sc.k, 0, 1)
    h = np.where(db < 0, np.where(dc < 0, hc, hb), hs)
    sc.put(sl, ms, h=h, alb=lin([20, 19, 22]), rough=0.24)
    mbody = np.clip(0.5 - (db + 0.012 * D) * sc.k, 0, 1)
    sc.put(sl, mbody, alb=lin([22, 21, 24]), rough=0.5)        # satin body: no mirror of the dark floor
    mb = np.clip(0.5 - db * sc.k, 0, 1)
    chamf = np.clip(0.5 - dc * sc.k, 0, 1) * np.clip(1 - (Rc - r) / (0.05 * D), 0, 1)
    sc.put(sl, chamf, alb=lin([210, 210, 216]), rough=0.14, metal=1.0, aniso=0.0)
    mc = np.clip(0.5 - (dc + 0.05 * D) * sc.k, 0, 1)
    sc.put(sl, mc, alb=lin([188, 188, 194]), rough=0.30, metal=1.0, aniso=1.0, t=(-dy / (r + 1e-6), dx / (r + 1e-6)))
    sc.hgt[sl] += (0.004 * D * np.sin(r * sc.k * 2.1)) * mc * 0.1
    # index: cream line across the skirt (printed), black line engraved in the cap
    u = dx * math.sin(a) - dy * math.cos(a); v = dx * math.cos(a) + dy * math.sin(a)
    li = np.clip(0.5 - np.maximum(np.abs(v) - max(1.2, 0.02 * D), np.maximum(Rb + 1.5 - u, u - R + 1.0)) * sc.k, 0, 1)
    sc.put(sl, li, alb=hw.CREAM, rough=0.45)
    lc = np.clip(0.5 - np.maximum(np.abs(v) - max(1.0, 0.016 * D), np.maximum(0.18 * Rc - u, u - 0.9 * Rc)) * sc.k, 0, 1)
    sc.hgt[sl] -= 0.006 * D * lc
    sc.put(sl, lc, alb=hexc('151212'), rough=0.55, metal=0.0, aniso=0.0)

def push_button3(sc, cx, cy, r, down, cap=(34, 30, 30)):
    """latching push button: knurled nickel collar, glossy black cap that sits low when latched"""
    g = sc.grid(cx - r - 9, cy - r - 9, cx + r + 9, cy + r + 9)
    sl, X, Y = g
    rr = np.hypot(X - cx, Y - cy)
    dcol = rr - (r + 7)
    sc.put(sl, np.clip(0.5 - dcol * sc.k, 0, 1), h=PH + 5.0 * bevel(dcol, 2.5), alb=lin([168, 166, 170]), rough=0.22, metal=1.0)
    dh = rr - (r + 1.5)
    sc.put(sl, np.clip(0.5 - dh * sc.k, 0, 1), h=PH + 1.0, alb=hexc('0b0606'), rough=0.85)
    dcap = rr - r
    top = 4.0 if down else 11.0
    sc.put(sl, np.clip(0.5 - dcap * sc.k, 0, 1), h=PH + top * bevel(dcap, 0.5 * r) + 1.2 * (1 - (rr / r) ** 2).clip(0, 1), alb=lin(list(cap)), rough=0.16)

def toggle3(sc, cx, cy, pos):
    """beta.2 Auto Gain switch: a latching bat-handle toggle on a hex nut. pos 0 = lever down (OFF), 1 = up (ON);
    in between, the lever swings through the vertical (towards the viewer), so its projected length shortens."""
    g = sc.grid(cx - 26, cy - 30, cx + 26, cy + 30)
    if g is None: return
    sl, X, Y = g
    dx, dy = X - cx, Y - cy
    ang = np.arctan2(dy, dx); rr = np.hypot(dx, dy)
    hexr = 11.5 / np.cos(((ang + math.pi / 6) % (math.pi / 3)) - math.pi / 6)
    mn = sc.cov(rr - hexr)
    sc.put(sl, mn, h=hw.PLATE_H + 2.0 * (1 - (1 - np.clip((hexr - rr) / 1.6, 0, 1)) ** 2), alb=lin([196, 194, 198]), rough=0.34, metal=1.0)
    washer = sc.cov(rr - 7.0)
    sc.put(sl, washer, h=hw.PLATE_H + 2.8 + 0.8 * np.sqrt(np.clip(1 - (rr / 7.0) ** 2, 0, 1)), alb=lin([210, 208, 212]), rough=0.30, metal=1.0)
    # lever: tilt phi from -38 (down) to +38 degrees (up) about the bushing; projected tip at L sin(phi) on screen
    phi = math.radians(-38 + 76 * pos)
    L = 24.0
    ax, ay = cx, cy
    bx, by = cx, cy - L * math.sin(phi)
    px, py = X - ax, Y - ay; ddx, ddy = bx - ax, by - ay
    den = ddx * ddx + ddy * ddy
    t = np.clip((px * ddx + py * ddy) / den, 0, 1) if den > 1e-6 else np.zeros_like(X)
    rad = 2.9 + 1.9 * t                                    # tapered bat handle, the ball end is the widest
    d = np.hypot(px - ddx * t, py - ddy * t) - rad
    ml = sc.cov(d)
    rise = 3.2 + 0.42 * L * math.cos(phi) * t               # stand-off (compressed: a height field has no undercut)
    hl = hw.PLATE_H + rise + 2.4 * np.sqrt(np.clip(1 - (np.hypot(px - ddx * t, py - ddy * t) / rad) ** 2, 0, 1))
    sc.put(sl, ml, h=np.maximum(sc.hgt[sl], hl * ml), alb=lin([222, 220, 224]), rough=0.24, metal=1.0)
    tip = sc.cov(np.hypot(X - bx, Y - by) - 4.8)            # the ball end
    sc.put(sl, tip, h=np.maximum(sc.hgt[sl], (hw.PLATE_H + 3.2 + 0.42 * L * math.cos(phi) + 3.6 * np.sqrt(np.clip(1 - (np.hypot(X - bx, Y - by) / 4.8) ** 2, 0, 1))) * tip),
           alb=lin([226, 224, 228]), rough=0.22, metal=1.0)

def jewel3(sc, cx, cy, lit, r=6.0):
    g = sc.grid(cx - r - 4, cy - r - 4, cx + r + 4, cy + r + 4)
    sl, X, Y = g
    rr = np.hypot(X - cx, Y - cy)
    db = rr - (r + 2.5)
    sc.put(sl, np.clip(0.5 - db * sc.k, 0, 1), h=PH + 3.0 * bevel(db, 1.6), alb=lin([176, 174, 178]), rough=0.2, metal=1.0)
    dl = rr - r
    ml = np.clip(0.5 - dl * sc.k, 0, 1)
    hl = PH + 3.0 + 2.5 * np.sqrt(np.clip(1 - (rr / r) ** 2, 0, 1))
    if lit:
        sc.put(sl, ml, h=hl, alb=hw.LAMP * 0.6, rough=0.06, emis=hw.LAMP[None, None, :] * (0.5 + 0.55 * np.clip(1 - rr / r, 0, 1))[..., None] * ml[..., None])
    else:
        sc.put(sl, ml, h=hl, alb=hexc('4a160c'), rough=0.06)

def screw3(sc, cx, cy, a):
    r = 6.0
    g = sc.grid(cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2)
    sl, X, Y = g
    dx, dy = X - cx, Y - cy
    rr = np.hypot(dx, dy)
    m = np.clip(0.5 - (rr - r) * sc.k, 0, 1)
    dome = PH + 2.6 * np.sqrt(np.clip(1 - (rr / r) ** 2, 0, 1)) ** 0.7
    aa = math.radians(a)
    u = dx * math.cos(aa) + dy * math.sin(aa); v = -dx * math.sin(aa) + dy * math.cos(aa)
    slot = np.clip(0.5 - (np.abs(v) - 0.7) * sc.k, 0, 1) * (np.abs(u) < r - 1.0)
    sc.put(sl, m, h=dome - 1.4 * slot, alb=lin([150, 148, 150]), rough=0.3, metal=1.0)
    sc.put(sl, m * slot, alb=hexc('201c1c'), rough=0.7, metal=0.2)

NEEDLE_Z = 3.4        # the needle blade stands this far above the dial (design units)

def needle_mask(sc, X, Y, px, py, a, R):
    """coverage of the tapered needle blade at angle a (radians from vertical, clockwise): from under the pivot dome
    (r = 4) to the tip (R + 7), 2.1 units wide at the root, 0.55 at the tip"""
    ux, uy = math.sin(a), -math.cos(a)
    dx, dy = X - px, Y - py
    along = dx * ux + dy * uy
    across = np.abs(-dx * uy + dy * ux)
    t = np.clip((along - 4.0) / (R + 3.0), 0, 1)
    half = 1.05 - 0.775 * t
    d = np.maximum(across - half, np.maximum(4.0 - along, along - (R + 7.0)))
    return sc.cov(d), across / np.maximum(half, 1e-3), t

def meter3(sc, x, y, w, h, gr_db, well=True):
    """beta.2 moving-coil GR meter, as real hardware behind glass: a bakelite housing 12 units proud, the dial 11 units
    down behind a chamfered lip (the rig's key and AO shade the recess), a pivot dome, a mechanical zero-adjust
    screw. The needle (gr_db not None) is a tapered enamel blade NEEDLE_Z above the dial, rendered for the needle
    sprite only (tools/face/assets.py part_meter); the glass is a separate physical layer."""
    if well:   # a recessed well in the plate around the housing
        g = sc.grid(x - 10, y - 10, x + w + 10, y + h + 10)
        sl, X, Y = g
        dw = sd_rrect(X, Y, x - 7, y - 7, w + 14, h + 14, 14)
        sc.put(sl, np.clip(0.5 - dw * sc.k, 0, 1), h=PH - 3.0 * bevel(dw, 3.0), alb=sc.alb[sl] * 0.93, rough=0.6)
    g = sc.grid(x - 3, y - 3, x + w + 3, y + h + 3)
    sl, X, Y = g
    d = sd_rrect(X, Y, x, y, w, h, 12)
    base = PH - (3.0 if well else 0.0)
    top = base + 12.0
    sc.put(sl, np.clip(0.5 - d * sc.k, 0, 1), h=base + 12.0 * bevel(d, 5.0), alb=lin([22, 20, 22]), rough=0.18)
    fx, fy, fw, fh = x + 12, y + 12, w - 24, h - 24
    # the opening: a 2.5-unit chamfered lip (satin black, catches the key at the upper left), then a straight wall
    dl = sd_rrect(X, Y, fx - 2.5, fy - 2.5, fw + 5, fh + 5, 6.5)
    lip = np.clip(0.5 - dl * sc.k, 0, 1)
    sc.put(sl, lip, h=top - 2.6 * np.clip((dl + 2.5) / 2.5, 0, 1) ** 0.8, alb=lin([30, 28, 30]), rough=0.30)
    di = sd_rrect(X, Y, fx, fy, fw, fh, 4)
    mi = np.clip(0.5 - di * sc.k, 0, 1)
    face_h = base + 1.0                                     # 11 units below the housing top
    t = np.clip(np.hypot((X - (fx + fw / 2)) / (0.75 * fw), (Y - (fy + fh)) / (1.1 * fh)), 0, 1)[..., None]
    # a cream card, very slightly warmer toward the edges (aged lacquer), no texture at all
    sc.put(sl, mi, h=face_h + 0.0 * di, alb=hexc('efe6cf') * (1 - 0.07 * t) * np.array([1.0, 0.995, 0.985]), rough=0.78)
    inside = np.clip(0.5 - sd_rrect(X, Y, fx + 2, fy + 2, fw - 4, fh - 4, 3) * sc.k, 0, 1)
    px, py = fx + fw / 2, fy + fh - 2
    R = fh - 36
    span = math.radians(48)
    def angle(db): return -span + 2 * span * (1 - db / 20.0)
    rr = np.hypot(X - px, Y - py); an = np.arctan2(X - px, -(Y - py))
    ink = sc.cov(np.maximum(np.abs(rr - R) - 0.55, (np.abs(an) - span) * R)) * 0.95
    red = sc.cov(np.maximum(np.abs(rr - (R - 3.5)) - 1.6, np.maximum(an - angle(0.0), angle(3.0) - an) * R))
    def seg(a, r0, r1, wd):
        return sc.cov(sd_seg(X, Y, px + r0 * math.sin(a), py - r0 * math.cos(a), px + r1 * math.sin(a), py - r1 * math.cos(a), wd / 2))
    for db in range(0, 21):
        mj = db % 5 == 0
        ink = np.maximum(ink, seg(angle(db), R, R + (8 if mj else 4.5), 1.2 if mj else 0.75))
    full = np.zeros((sc.H, sc.W), np.float32); full[sl] = ink * inside
    items = [dict(font=F_MET, size=11, text=str(db), x=px + (R + 17) * math.sin(angle(db)), y=py - (R + 17) * math.cos(angle(db))) for db in (0, 5, 10, 15, 20)]
    items.append(dict(font=F[('Archivo', 600)], size=9.5, text='GAIN REDUCTION', x=px, y=py - 44, track=0.12))
    items.append(dict(font=F[('Archivo', 500)], size=9.5, text='dB', x=fx + fw - 22, y=fy + fh - 14))
    full = np.maximum(full, sc.text_mask(items))
    sc.ink(full, hexc('201814'), raise_h=0.0, rough=0.7)
    sc.put(sl, red * inside, alb=hexc('9a2a26'), rough=0.6)
    if gr_db is not None and gr_db != 'none':
        # the needle: black enamel, a faint ridge along its length, standing NEEDLE_Z above the card
        m, u, tt = needle_mask(sc, X, Y, px, py, angle(float(gr_db)), R)
        ridge = np.sqrt(np.clip(1 - u ** 2, 0, 1))
        sc.put(sl, m * inside, h=face_h + NEEDLE_Z + 0.35 * ridge, alb=hexc('121010'), rough=0.34)
    # the pivot dome (bakelite) with a small brass rivet, over the needle's root
    cr = 18; rp = np.hypot(X - px, Y - py)
    sc.put(sl, np.clip(0.5 - (rp - cr) * sc.k, 0, 1) * inside, h=face_h + 6.0 * np.sqrt(np.clip(1 - (rp / cr) ** 2, 0, 1)), alb=lin([18, 16, 18]), rough=0.20)
    rv = np.hypot(X - px, Y - (py - 5.0))
    sc.put(sl, np.clip(0.5 - (rv - 2.4) * sc.k, 0, 1) * inside, h=face_h + 6.2 + 0.8 * np.sqrt(np.clip(1 - (rv / 2.4) ** 2, 0, 1)),
           alb=lin([190, 160, 96]), rough=0.25, metal=1.0)
    # mechanical zero adjust: a small slotted screw in the housing under the dial
    zx, zy, zr = px, y + h - 6.0, 3.4
    rz = np.hypot(X - zx, Y - zy)
    mz = np.clip(0.5 - (rz - zr) * sc.k, 0, 1)
    slot = np.clip(0.5 - (np.abs(X - zx) - 0.45) * sc.k, 0, 1) * (np.abs(Y - zy) < zr - 0.8)
    sc.put(sl, mz, h=top - 0.6 + 1.0 * np.sqrt(np.clip(1 - (rz / zr) ** 2, 0, 1)) - 0.9 * slot, alb=lin([150, 148, 150]), rough=0.3, metal=1.0)
    sc.put(sl, mz * slot, alb=hexc('201c1c'), rough=0.7, metal=0.2)
    S.GLASS.append((fx, fy, fw, fh))
    el('GR meter', 'display', x, y, w, h)
    METER.update(face=(fx, fy, fw, fh), pivot=(px, py), radius=R, span=span, pivot_r=cr, face_h=face_h, needle_z=NEEDLE_Z,
                 opening=(fx - 2.5, fy - 2.5, fw + 5, fh + 5))

def scale_ring(sc, cx, cy, r0, n, major, items, nums, rnum, lens=(7, 4), widths=(1.3, 0.8)):
    m = S.ticks(sc, cx, cy, r0, n, major, lens, widths)
    for v, t in nums:
        a = math.radians(-135 + 270 * v)
        items.append(label('rangeLabel', t, cx + rnum * math.sin(a), cy - rnum * math.cos(a)))
    return m

def dial_plate(sc, cx, cy, r, col, raised=True):
    """a round escutcheon under a knob: enamel disc in a thin polished rim, standing 1.2 units proud"""
    g = sc.grid(cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2)
    sl, X, Y = g
    rr = np.hypot(X - cx, Y - cy)
    d = rr - r
    sc.put(sl, np.clip(0.5 - d * sc.k, 0, 1), h=PH + (1.6 if raised else 0) * bevel(d, 1.2), alb=lin([176, 160, 120]), rough=0.22, metal=1.0)
    di = rr - (r - 2.2)
    sc.put(sl, np.clip(0.5 - di * sc.k, 0, 1), h=PH + (1.4 if raised else 0), alb=col, rough=0.28)

def trim_strip(sc, y, h):
    """brushed aluminium trim strip across the panel, screwed at both ends"""
    g = sc.grid(0, y - 2, W, y + h + 2)
    sl, X, Y = g
    d = sd_rrect(X, Y, 16, y, W - 32, h, 3)
    sc.put(sl, np.clip(0.5 - d * sc.k, 0, 1), h=PH + 2.4 * bevel(d, 1.6) + strip.noise(sc, sl, 'trim', 0.12, 0.003),
           alb=lin([206, 204, 200]), rough=0.55, metal=0.55, aniso=0.9, t=(np.ones_like(X), np.zeros_like(X)))
    for sx in (32, W - 32): screw3(sc, sx, y + h / 2, 30 + sx % 90)

def subpanel(sc, x, y, w, h, col):
    """a second plate screwed onto the panel: 2.4 units proud, rounded edges, four small screws"""
    g = sc.grid(x - 3, y - 3, x + w + 3, y + h + 3)
    sl, X, Y = g
    d = sd_rrect(X, Y, x, y, w, h, 8)
    t = np.clip((Y - y) / h, 0, 1)[..., None]
    c = col * (1.04 - 0.08 * t)                    # beta.2 clean plate: no albedo noise on the subpanel
    sc.put(sl, np.clip(0.5 - d * sc.k, 0, 1), h=PH + 2.4 * bevel(d, 2.0), alb=c, rough=0.42)
    for sx, sy in ((x + 14, y + 14), (x + w - 14, y + 14), (x + 14, y + h - 14), (x + w - 14, y + h - 14)):
        old = hw.PLATE_H; hw.PLATE_H = PH + 2.4
        screw3(sc, sx, sy, (sx * 7 + sy) % 180); hw.PLATE_H = old

def kolam_border(sc, inset, mask):
    """a printed border of kolam-like motifs: dots on a 16-unit grid joined by small looping arcs"""
    g = sc.grid(0, 0, W, H)
    sl, X, Y = g
    pitch = 16.0
    x0, y0, x1, y1 = inset, 118, W - inset, H - 52
    m = np.zeros_like(X)
    band = 12.0
    def motif_line(along_x, fixed, a0, a1):
        nonlocal m
        n = int((a1 - a0) // pitch)
        for i in range(n + 1):
            c = a0 + i * pitch
            px, py = (c, fixed) if along_x else (fixed, c)
            m = np.maximum(m, sc.cov(np.hypot(X - px, Y - py) - 1.6))            # dot
            if i < n:   # a loop between neighbours: a ring of radius pitch/2 - 2 centred between the dots
                qx, qy = (c + pitch / 2, fixed) if along_x else (fixed, c + pitch / 2)
                ring = np.abs(np.hypot(X - qx, Y - qy) - (pitch / 2 - 2.6)) - 0.55
                m = np.maximum(m, sc.cov(ring))
    motif_line(True, y0, x0, x1); motif_line(True, y1, x0, x1)
    motif_line(False, x0, y0, y1); motif_line(False, x1, y0, y1)
    for (a, b) in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):   # corner rosettes
        for k in range(4):
            ang = k * math.pi / 2 + math.pi / 4
            m = np.maximum(m, sc.cov(np.abs(np.hypot(X - (a + 5 * math.cos(ang)), Y - (b + 5 * math.sin(ang))) - 3.4) - 0.55))
    mask[sl] = np.maximum(mask[sl], m)
    el('Kolam border', 'other', int(x0 - 8), int(y0 - 8), int(x1 - x0 + 16), int(y1 - y0 + 16))

def section3(sc, x, y, w, h, title, items, rules, frame=True):
    if frame:
        S.section(sc, x, y, w, h, title, items, rules)
    else:
        from PIL import ImageFont
        wgt, size, track = ROLES['sectionHeading']
        f = ImageFont.truetype(F[('ArchivoExpanded', wgt)], 100)
        tw = (sum(f.getlength(c) for c in title) + track * 100 * (len(title) - 1)) * size / 100
        g = sc.grid(x, y - 2, x + w, y + 2)
        sl, X, Y = g
        ln = sc.cov(np.abs(Y - y) - 0.5) * 0.5 * (np.abs(X - (x + w / 2)) > tw / 2 + 12)
        rules[sl] = np.maximum(rules[sl], ln)
        items.append(label('sectionHeading', title, x + w / 2, y))

# ------------------------------------------------------------------ the shared layout, four backplates
def build(sc, variant):
    ink_main = OX
    S.plate(sc, IVORY_T, IVORY_B, rough=0.62)
    rules = np.zeros((sc.H, sc.W), np.float32)      # oxblood print on ivory
    rules_c = np.zeros((sc.H, sc.W), np.float32)    # cream print (on oxblood areas)
    items, items_c = [], []
    for sx, sy, a in ((32, 100, 118), (W - 32, 100, 37), (32, H - 28, 152), (W - 32, H - 28, 64)): screw3(sc, sx, sy, a)
    lower_on_ox = variant == 'twotone'
    # header
    if variant == 'dials':
        trim_strip(sc, 92, 20)
        wm = sc.text_mask([dict(font=F_CAT8, size=46, text='அன்பு', x=W / 2, y=180, baseline=True)])
        sc.ink(wm, OX, raise_h=0.04, rough=0.4); el('Wordmark', 'wordmark', 180, 130, 160, 60)
        items.append(label('note', 'OPTICAL  LEVELLER', W / 2, 204))
    elif variant == 'kolam':
        wm = sc.text_mask([dict(font=F_CAT8, size=42, text='அன்பு', x=W / 2, y=178, baseline=True)])
        sc.ink(wm, OX, raise_h=0.04, rough=0.4); el('Wordmark', 'wordmark', 184, 136, 152, 52)
        items.append(label('note', 'OPTICAL  LEVELLER', W / 2, 202))
    else:
        g = sc.grid(60, 100, W - 60, 216); sl, X, Y = g
        band = sc.cov(sd_rrect(X, Y, 64, 104, W - 128, 104, 8))
        sc.put(sl, band, alb=hexc('7a2021'), rough=0.5); sc.hgt[sl] += 0.02 * band
        sc.ink(sc.text_mask([dict(font=F_CAT8, size=46, text='அன்பு', x=W / 2, y=170, baseline=True)]), CREAMINK, raise_h=0.0, rough=0.45)
        items_c.append(label('note', 'OPTICAL  LEVELLER', W / 2, 194))
        el('Header band', 'wordmark', 64, 104, W - 128, 104)
    meter3(sc, 140, 232, 240, 132, ST.get('needle', 6.0), well=variant != 'kolam')
    # ---- DYNAMICS: Peak Reduction with the mode buttons beside it
    if variant == 'kolam': section3(sc, 60, 404, W - 120, 0, 'DYNAMICS', items, rules, frame=False)
    elif variant != 'dials': section3(sc, 28, 404, W - 56, 272, 'DYNAMICS', items, rules)
    pr = (196, 548, 128)
    items.append(label('controlLabel', 'PEAK REDUCTION', pr[0], 432))
    if variant == 'dials': dial_plate(sc, pr[0], pr[1], 108, DIAL)
    tgt, tit = (rules_c, items_c) if variant == 'dials' else (rules, items)
    tgt[:] = np.maximum(tgt, scale_ring(sc, pr[0], pr[1], 76, 21, set(range(0, 21, 2)), tit, [(v / 100, str(v)) for v in range(0, 101, 20)], 94))
    if ST.get('knobs', True): capped_knob3(sc, pr[0], pr[1], pr[2], -135 + 270 * ST.get('pr', 0.4), base=PH + (1.4 if variant == 'dials' else 0)); el('Peak Reduction', 'control', pr[0] - 64, pr[1] - 64, 128, 128)
    for name, by, on in (('COMPRESS', 508, True), ('LIMIT', 588, False)):
        on = ST.get(name, on); push_button3(sc, 396, by, 14, on); jewel3(sc, 356, by, ST.get('lamp_' + name, on))
        items.append(label('switchLabel', name, 396, by + 32)); el(name.title(), 'control', 378, by - 18, 36, 36)
    # ---- GAIN & TONE: Input, Color, Output in signal order
    y1 = 700
    lower_items, lower_rules = (items_c, rules_c) if lower_on_ox else (items, rules)
    if lower_on_ox:
        subpanel(sc, 24, 696, W - 48, 440, hexc('7a2021'))
        section3(sc, 44, 724, W - 88, 0, 'GAIN  &  TONE', items_c, rules_c, frame=False)
    elif variant == 'kolam': section3(sc, 60, y1, W - 120, 0, 'GAIN  &  TONE', items, rules, frame=False)
    elif variant != 'dials': section3(sc, 28, y1, W - 56, 252, 'GAIN  &  TONE', items, rules)
    ry = 836
    xs = {'dials': (100, 260, 420)}.get(variant, (112, 260, 408))
    for name, kx, D, pos, ends in (('INPUT', xs[0], 72, 0.5, ('−24', '+24')), ('COLOR', xs[1], 104, 0.25, ('0', '100')), ('OUTPUT', xs[2], 72, 0.55, ('−24', '+24'))):
        rr = D / 2 + 12
        lower_items.append(label('controlLabel', name, kx, ry - rr - 30))   # the same distance above every control
        if variant == 'dials': dial_plate(sc, kx, ry, rr + 17, DIAL)
        t2, ti2 = (rules_c, items_c) if variant == 'dials' else (lower_rules, lower_items)
        n = 11 if name == 'COLOR' else 9
        t2[:] = np.maximum(t2, S.ticks(sc, kx, ry, rr, n, {0, n // 2, n - 1} if name != 'COLOR' else set(range(0, 11, 2)), (6, 3.5), (1.2, 0.8)))
        a0, a1 = math.radians(-135), math.radians(135)
        if variant == 'dials':   # on the plate, inside its rim
            ti2 += [label('rangeLabel', ends[0], kx + (rr + 9) * math.sin(a0) + 6, ry - (rr + 9) * math.cos(a0) + 2),
                    label('rangeLabel', ends[1], kx + (rr + 9) * math.sin(a1) - 6, ry - (rr + 9) * math.cos(a1) + 2)]
        else:
            ti2 += [label('rangeLabel', ends[0], kx + (rr + 14) * math.sin(a0) - 2, ry - (rr + 14) * math.cos(a0) + 4, anchor='r'),
                    label('rangeLabel', ends[1], kx + (rr + 14) * math.sin(a1) + 2, ry - (rr + 14) * math.cos(a1) + 4, anchor='l')]
        if ST.get('knobs', True): capped_knob3(sc, kx, ry, D, -135 + 270 * ST.get(name, pos), base=PH + (1.4 if variant == 'dials' else (2.4 if lower_on_ox else 0)))
        el(name.title(), 'control', int(kx - D / 2), int(ry - D / 2), D, D)
    # ---- BLEND: Mix and Auto Gain
    y2 = 964
    if lower_on_ox: section3(sc, 44, y2, W - 88, 0, 'BLEND', items_c, rules_c, frame=False)
    elif variant == 'kolam': section3(sc, 60, y2, W - 120, 0, 'BLEND', items, rules, frame=False)
    elif variant != 'dials': section3(sc, 28, y2, W - 56, 152, 'BLEND', items, rules)
    my = 1060 if variant != 'dials' else 1052
    lower_items.append(label('controlLabel', 'MIX', 176, my - 48 - 30))
    if variant == 'dials': dial_plate(sc, 176, my, 65, DIAL)
    t3, ti3 = (rules_c, items_c) if variant == 'dials' else (lower_rules, lower_items)
    t3[:] = np.maximum(t3, S.ticks(sc, 176, my, 48, 11, {0, 5, 10}, (6, 3.5), (1.2, 0.8)))
    a0, a1 = math.radians(-135), math.radians(135)
    if variant == 'dials':
        ti3 += [label('rangeLabel', 'DRY', 176 + 57 * math.sin(a0) + 8, my - 57 * math.cos(a0) + 2), label('rangeLabel', 'WET', 176 + 57 * math.sin(a1) - 8, my - 57 * math.cos(a1) + 2)]
    else:
        ti3 += [label('rangeLabel', 'DRY', 176 + 62 * math.sin(a0) - 2, my - 62 * math.cos(a0) + 4, anchor='r'),
                label('rangeLabel', 'WET', 176 + 62 * math.sin(a1) + 2, my - 62 * math.cos(a1) + 4, anchor='l')]
    if ST.get('knobs', True): capped_knob3(sc, 176, my, 72, -135 + 270 * ST.get('MIX', 1.0), base=PH + (1.4 if variant == 'dials' else (2.4 if lower_on_ox else 0))); el('Mix', 'control', 140, my - 36, 72, 72)
    lower_items.append(label('controlLabel', 'AUTO GAIN', 344, my - 48 - 30))
    # beta.2: a two-position latching toggle (owner: "Auto Gain looks like a button"); ON above, OFF below, lamp beside
    lower_items += [label('switchLabel', 'ON', 344, my - 38), label('switchLabel', 'OFF', 344, my + 42)]
    old = hw.PLATE_H
    if lower_on_ox: hw.PLATE_H = PH + 2.4
    toggle3(sc, 344, my, float(ST.get('AUTO_POS', 1.0 if ST.get('AUTO', False) else 0.0))); jewel3(sc, 388, my, ST.get('lamp_AUTO', False))
    hw.PLATE_H = old
    el('Auto Gain', 'control', 320, my - 30, 48, 60)
    if variant == 'kolam': kolam_border(sc, 28, rules)
    if variant == 'dials': trim_strip(sc, H - 64, 20)
    S.badge(sc, W / 2, {'dials': 1160, 'kolam': 1152}.get(variant, 1168), 116, 30, 'ANBU')
    sc.ink(np.maximum(rules, sc.text_mask(items)), ink_main, raise_h=0.03, rough=0.45)
    if items_c or rules_c.max() > 0:
        sc.ink(np.maximum(rules_c, sc.text_mask(items_c)), CREAMINK, raise_h=0.03, rough=0.45)
    return dict(plateBase='#ebe3cf', inkMode='dark')

VARIANTS = ['frames', 'twotone', 'dials', 'kolam']
ST = {}       # plugin asset state (tools/face/assets.py); empty = the study defaults
METER = {}    # meter geometry for the editor

if __name__ == '__main__':
    binary, work, outdir = sys.argv[1:4]
    which = [a for a in sys.argv[4:] if a in VARIANTS] or VARIANTS
    samples = int(next((a for a in sys.argv[4:] if a.isdigit()), '32'))
    os.makedirs(outdir, exist_ok=True)
    for v in which:
        ELEMENTS.clear(); PRINTED.clear(); S.GLASS.clear()
        sc = Scene((0, 0, W, H), hw.K)
        info = build(sc, v)
        img = S.glass_sheen(S.render(sc, binary, os.path.join(work, 'r3' + v), samples))
        Image.fromarray(img).save(os.path.join(outdir, f'study3_{v}.png'))
        json.dump(dict(product='Anbu', study=f'round 3 {v}', window=[W, H], barRows=2, wearLevel=0, elements=ELEMENTS, texts=PRINTED, **info),
                  open(os.path.join(outdir, f'study3_{v}.json'), 'w'), indent=1)
        print(v, flush=True)
