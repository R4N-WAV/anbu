#!/usr/bin/env python3
"""Anbu's face as a real 3D scene, rendered in Blender (Cycles) under the 4 UI KIT's rig L1.

usage: <python with bpy 4.2> tools/face3d/anbu3d.py [parts...] [--samples N] [--kit <4-UI-KIT dir>]
       parts: maps bg buttons toggles lamps meter knobs header manifest (default: all)

Every visible part is a mesh lit and shadowed by the kit's own rig (tools/light_panel/blender_panel.py: the same sun,
world fill, studio reflections, orthographic camera and tone curve; RENDERING_GUIDE §9):
  plate        an enamel slab; the oxblood subpanel, the header plaque and the badge are separate bevelled plates
  print        the face's typography, scales and wordmark (the existing layout in tools/face/studies3.py) as albedo and
               roughness textures on those surfaces: print in the render, never typed on top (RENDERING_GUIDE §7)
  knobs        lathed: rounded skirt, knurled body (real flutes), polished chamfer, spun-aluminium cap (anisotropic,
               radial), cream index on the skirt, engraved line in the cap; frames rendered by turning the real knob
  buttons      nickel collar, glossy cap that sits lower when latched; jewel lamps with an emissive lens when lit
  toggle       hex nut, washer, bushing and a bat-handle lever that tilts in 3D through its travel
  meter        bakelite housing with a real recess and chamfered lip, the printed dial 11 units down, pivot dome with
               a brass rivet, a zero-adjust screw; the needle is a separate mesh (rendered for its own sprite)
  screws       domed, slotted, seated on their plates
Outputs are the same files and rectangles as tools/face/assets.py (the editor's geometry does not change).
"""
import json, math, os, sys, hashlib, platform

import bpy
import bmesh
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
args = sys.argv[1:]
def opt(name, default):
    if name in args:
        i = args.index(name); v = args[i + 1]; del args[i:i + 2]; return v
    return default
SAMPLES = int(opt('--samples', 64))
KIT = opt('--kit', os.environ.get('FOUR_UI_KIT_DIR', os.path.join(ROOT, '..', '4-UI-KIT')))
PARTS = args or ['maps', 'bg', 'buttons', 'toggles', 'lamps', 'meter', 'header', 'knobs', 'manifest']
WORK = os.path.join(HERE, 'work'); os.makedirs(WORK, exist_ok=True)

sys.path.insert(0, os.path.join(KIT, 'tools', 'light_panel'))
import blender_panel as BP                                    # noqa: E402  the kit's rig L1 in Cycles
sys.path.insert(0, os.path.join(ROOT, 'tools', 'face'))
sys.argv = [sys.argv[0], 'none', WORK]                         # tools/face/assets.py reads argv[1:3]
import assets as A                                              # noqa: E402  layout, crops, sprite helpers
T = A.T; hw = A.hw
W, H, KO = A.W, A.H, A.KO
OUT = A.OUT
P = hw.PLATE_H                                                  # the plate's top (3 units)
lin = BP.lin


def at(x, y):
    return (x - W / 2, H / 2 - y)


# ---------------------------------------------------------------------------------------------- scene and rig
def setup():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; rig = BP.TOK['rig']; k = rig['key']
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.view_settings.exposure = 0.0
    sc.render.resolution_x, sc.render.resolution_y = int(W * KO), int(H * KO); sc.render.resolution_percentage = 100
    sc.cycles.max_bounces = 2; sc.cycles.diffuse_bounces = 1; sc.cycles.glossy_bounces = 1; sc.cycles.transmission_bounces = 0
    sc.cycles.caustics_reflective = False; sc.cycles.caustics_refractive = False
    sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True; sc.cycles.seed = 4
    sc.render.film_transparent = False
    cam = bpy.data.cameras.new('cam'); cam.type = 'ORTHO'; cam.ortho_scale = H; cam.clip_end = 5000   # ortho scale = the long side
    co = bpy.data.objects.new('cam', cam); sc.collection.objects.link(co); sc.camera = co; co.location = (0, 0, 1000)
    az, el = math.radians(k['azimuthDeg']), math.radians(k['elevationDeg'])
    key_dir = (math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el))
    sun = bpy.data.lights.new('key', 'SUN'); sun.energy = k['diffuseGain'] * math.pi
    sun.angle = 2 * k['angularRadiusRad']; sun.color = tuple(k['diffuseColour'])
    so = bpy.data.objects.new('key', sun); sc.collection.objects.link(so)
    so.rotation_euler = (0.0, math.acos(key_dir[2]), math.atan2(key_dir[1], key_dir[0]))
    so.visible_glossy = False
    BP.world(sc, rig, key_dir)
    sc.render.image_settings.file_format = 'OPEN_EXR'; sc.render.image_settings.color_depth = '32'
    return sc


# ---------------------------------------------------------------------------------------------- materials
def mat(name, srgb, rough, metal=0.0, emit=None, aniso=0.0, radial_at=None, coat=0.0):
    m = BP.material(name, srgb, rough, metal, emit, aniso)
    b = m.node_tree.nodes['Principled BSDF']
    if coat:
        b.inputs['Coat Weight'].default_value = coat; b.inputs['Coat Roughness'].default_value = 0.08
    if aniso and radial_at is not None:   # spun metal: tangent around the knob's own axis
        tg = m.node_tree.nodes.new('ShaderNodeTangent'); tg.direction_type = 'RADIAL'; tg.axis = 'Z'
        m.node_tree.links.new(tg.outputs['Tangent'], b.inputs['Tangent'])
    return m


def tex_mat(name, alb_png, rough_png, metal=0.0, coat=0.0):
    """a flat surface carrying the face's print: albedo and roughness sampled at its world position"""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    b = nt.nodes['Principled BSDF']; b.inputs['IOR'].default_value = 1.5; b.inputs['Metallic'].default_value = metal
    if coat:
        b.inputs['Coat Weight'].default_value = coat; b.inputs['Coat Roughness'].default_value = 0.1
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Position'], sep.inputs[0])
    u = BP.math_node(nt, 'ADD', BP.math_node(nt, 'DIVIDE', sep.outputs['X'], W), 0.5)
    v = BP.math_node(nt, 'ADD', BP.math_node(nt, 'DIVIDE', sep.outputs['Y'], H), 0.5)
    uv = nt.nodes.new('ShaderNodeCombineXYZ'); nt.links.new(u, uv.inputs['X']); nt.links.new(v, uv.inputs['Y'])
    for path, sock, cs in ((alb_png, 'Base Color', 'sRGB'), (rough_png, 'Roughness', 'Non-Color')):
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(path); t.image.colorspace_settings.name = cs
        t.interpolation = 'Cubic'; t.extension = 'EXTEND'
        nt.links.new(uv.outputs[0], t.inputs['Vector']); nt.links.new(t.outputs['Color'], b.inputs[sock])
    return m


# ---------------------------------------------------------------------------------------------- geometry helpers
def link(bm, name, material, smooth=True, parent=None):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    o.data.materials.append(material)
    if smooth:
        for p in me.polygons: p.use_smooth = True
    if parent is not None: o.parent = parent
    return o


def bevel(o, width, segs=4, angle=40):
    if width <= 0: return o
    md = o.modifiers.new('bevel', 'BEVEL'); md.width = width; md.segments = segs
    md.limit_method = 'ANGLE'; md.angle_limit = math.radians(angle); md.harden_normals = False
    return o


def prism(outline, z0, z1, name, material, edge=0.0, smooth=False, parent=None):
    """extrude a closed 2D outline (design coordinates) from z0 to z1"""
    bm = bmesh.new()
    vs = [bm.verts.new((*at(x, y), z0)) for x, y in outline]
    f = bm.faces.new(vs)
    if f.normal.z < 0: f.normal_flip()
    ext = bmesh.ops.extrude_face_region(bm, geom=[f])
    for v in [g for g in ext['geom'] if isinstance(g, bmesh.types.BMVert)]: v.co.z = z1
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = link(bm, name, material, smooth, parent)
    for p in o.data.polygons: p.use_smooth = smooth
    return bevel(o, edge)


def rrect(x, y, w, h, r, n=10):
    pts = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n); pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def circle(cx, cy, r, n=96, wobble=None):
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n; rr = r * (wobble(i) if wobble else 1.0)
        pts.append((cx + rr * math.sin(a), cy - rr * math.cos(a)))
    return pts


def lathe(profile, cx, cy, name, material, n=128, parent=None, z0=0.0):
    """revolve a (r, z) profile (from the axis outwards and up) about the vertical axis at (cx, cy)"""
    bm = bmesh.new()
    ring_prev = None
    rings = []
    for r, z in profile:
        ring = [bm.verts.new((*at(cx + r * math.sin(2 * math.pi * i / n), cy - r * math.cos(2 * math.pi * i / n)), z0 + z)) for i in range(n)]
        rings.append(ring)
    for a, b in zip(rings[:-1], rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            try: bm.faces.new((a[i], a[j], b[j], b[i]))
            except ValueError: pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link(bm, name, material, True, parent)


def dome(cx, cy, r, z0, hgt, name, material, n=64, rings=12, parent=None):
    prof = [(r * math.sin(0.5 * math.pi * i / rings) if i else 0.0, z0 + hgt * math.cos(0.5 * math.pi * i / rings)) for i in range(rings + 1)]
    prof = [(0.0, z0 + hgt)] + prof[1:] + [(r, z0 - 0.2)]
    prof = sorted(set(prof), key=lambda p: (-p[1], p[0]))
    return lathe([(0.0, z0 + hgt)] + [(r * math.sin(0.5 * math.pi * i / rings), z0 + hgt * math.cos(0.5 * math.pi * i / rings)) for i in range(1, rings + 1)] + [(r, z0 - 0.3)],
                 cx, cy, name, material, n, parent)


def empty(name, cx, cy, z=0.0):
    e = bpy.data.objects.new(name, None); bpy.context.collection.objects.link(e)
    e.location = (*at(cx, cy), z); bpy.context.view_layer.update(); return e


def rel(e, o):
    """parent o to e keeping its world placement"""
    o.parent = e; o.matrix_parent_inverse = e.matrix_world.inverted()
    return o


# ---------------------------------------------------------------------------------------------- the parts
M = {}


def materials():
    M['bakelite'] = mat('bakelite', (22, 20, 22), 0.22)
    M['skirt'] = mat('skirt', (20, 19, 22), 0.26)
    M['body'] = mat('body', (22, 21, 24), 0.46)
    M['chrome'] = mat('chrome', (214, 214, 220), 0.12, 1.0)
    M['spun'] = mat('spun', (190, 190, 196), 0.28, 1.0, aniso=0.85, radial_at=True)
    M['cream'] = mat('cream', (233, 217, 184), 0.45)
    M['engrave'] = mat('engrave', (21, 18, 18), 0.55)
    M['nickel'] = mat('nickel', (176, 174, 178), 0.24, 1.0)
    M['nickel_satin'] = mat('nickel_satin', (200, 198, 202), 0.32, 1.0)
    M['screw'] = mat('screw', (150, 148, 150), 0.30, 1.0)
    M['slot'] = mat('slot', (32, 28, 28), 0.7)
    M['capblack'] = mat('capblack', (34, 30, 30), 0.14, coat=0.6)
    M['hole'] = mat('hole', (11, 6, 6), 0.85)
    M['lens_off'] = mat('lens_off', (74, 22, 12), 0.06, coat=1.0)
    M['lens_on'] = mat('lens_on', (255, 179, 65), 0.06, emit=tuple(np.array(lin((255, 160, 60))) * 2.2), coat=1.0)
    M['brass'] = mat('brass', (190, 160, 96), 0.25, 1.0)
    M['needle'] = mat('needle', (18, 16, 16), 0.34)
    M['gold'] = mat('gold', (190, 168, 120), 0.22, 1.0)


def screw(cx, cy, z, a, r=6.0, name='screw'):
    dome(cx, cy, r, z, 2.4, name, M['screw'])
    aa = math.radians(a); ux, uy = math.cos(aa), math.sin(aa); vx, vy = -uy, ux
    L, wd = r - 0.8, 0.75
    pts = [(cx - ux * L - vx * wd, cy - uy * L - vy * wd), (cx + ux * L - vx * wd, cy + uy * L - vy * wd),
           (cx + ux * L + vx * wd, cy + uy * L + vy * wd), (cx - ux * L + vx * wd, cy - uy * L + vy * wd)]
    prism(pts, z + 1.2, z + 2.45, name + '_slot', M['slot'])


def knob(kid, cx, cy, D, ang):
    """the face's capped console knob, proportioned as tools/face/studies3.capped_knob3"""
    R = D / 2; Rb = 0.76 * R; Rc = 0.62 * R; Hs = 0.10 * D; Hb = 0.42 * D
    e = empty('knob_' + kid, cx, cy, 0.0)
    base = P + (2.4 if cy > 690 else 0.0)                     # the lower knobs stand on the oxblood subpanel
    lip = 0.06 * D
    skirt = [(0.0, Hs)] + [(R - lip + lip * math.sin(0.5 * math.pi * i / 6), Hs - lip + lip * math.cos(0.5 * math.pi * i / 6)) for i in range(7)] + [(R, 0.0)]
    rel(e, lathe(skirt, cx, cy, kid + '_skirt', M['skirt'], 160, z0=base))
    # body: 72 real flutes on its side, rounded top edge
    tb = 0.05 * D
    n = 144
    bm = bmesh.new(); rings = []
    zs = [Hs - 0.5] + [Hb - tb + tb * math.sin(0.5 * math.pi * i / 5) for i in range(6)]
    rs = [Rb] + [Rb - tb + tb * math.cos(0.5 * math.pi * i / 5) for i in range(6)]
    for rr, zz in zip(rs, zs):
        ring = []
        for i in range(n):
            a = 2 * math.pi * i / n
            fl = 1.0 - (0.022 if i % 2 else 0.0) * (1.0 if rr > Rb - 0.6 * tb else 0.0)
            ring.append(bm.verts.new((*at(cx + rr * fl * math.sin(a), cy - rr * fl * math.cos(a)), base + zz)))
        rings.append(ring)
    for a_, b_ in zip(rings[:-1], rings[1:]):
        for i in range(n): bm.faces.new((a_[i], a_[(i + 1) % n], b_[(i + 1) % n], b_[i]))
    top = bm.faces.new(rings[-1]); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    rel(e, link(bm, kid + '_body', M['body'], True))
    # polished chamfer and the spun cap (slightly domed)
    rel(e, lathe([(Rc - 0.2, Hb + 0.15), (Rc + 0.05 * D, Hb - 0.02 * D + 0.15), (Rc + 0.05 * D + 0.1, Hb - 0.04 * D)], cx, cy, kid + '_chamfer', M['chrome'], 160, z0=base))
    capp = [(0.0, Hb + 0.004 * D + 0.03 * D)] + [(Rc * i / 8, Hb + 0.004 * D + 0.03 * D * (1 - (i / 8) ** 2)) for i in range(1, 9)] + [(Rc, Hb)]
    rel(e, lathe(capp, cx, cy, kid + '_cap', M['spun'], 160, z0=base))
    # index: a cream line across the skirt top, a black engraved line in the cap
    wl = max(1.2, 0.02 * D)
    rel(e, prism([(cx - wl, cy - R + 1.0), (cx + wl, cy - R + 1.0), (cx + wl, cy - Rb - 1.5), (cx - wl, cy - Rb - 1.5)],
                 base + Hs - 0.6, base + Hs + 0.25, kid + '_index', M['cream']))
    wc = max(1.0, 0.016 * D)
    rel(e, prism([(cx - wc, cy - 0.9 * Rc), (cx + wc, cy - 0.9 * Rc), (cx + wc, cy - 0.18 * Rc), (cx - wc, cy - 0.18 * Rc)],
                 base + Hb + 0.004 * D + 0.03 * D * 0.4, base + Hb + 0.004 * D + 0.03 * D + 0.06, kid + '_line', M['engrave']))
    e.rotation_euler = (0, 0, -math.radians(ang))
    return e


def push_button(bid, cx, cy, r, down):
    rel_e = empty('btn_' + bid, cx, cy)
    lathe([(r + 1.5, 5.0), (r + 4.5, 5.0), (r + 6.4, 4.2), (r + 7.0, 2.0), (r + 7.0, 0.0)], cx, cy, bid + '_collar', M['nickel'], 96, z0=P)
    prism(circle(cx, cy, r + 1.6, 64), P + 0.5, P + 1.0, bid + '_hole', M['hole'], smooth=True)
    top = 4.0 if down else 11.0
    cap = [(0.0, top + 1.2)] + [(r * math.sin(0.5 * math.pi * i / 8), top + 1.2 * math.cos(0.5 * math.pi * i / 8) - 0.5 * r * (1 - math.cos(0.5 * math.pi * i / 8)) * 0.4) for i in range(1, 9)] + [(r, 0.8)]
    lathe(cap, cx, cy, bid + '_cap', M['capblack'], 96, z0=P)
    return rel_e


def jewel(lid, cx, cy, lit, r=6.0, z=P):
    lathe([(r - 0.2, 3.0), (r + 1.2, 3.0), (r + 2.5, 1.6), (r + 2.5, 0.0)], cx, cy, lid + '_bezel', M['nickel'], 64, z0=z)
    dome(cx, cy, r, z + 3.0, 2.5, lid + '_lens', M['lens_on'] if lit else M['lens_off'])


def toggle(cx, cy, pos, z=P + 2.4):
    """hex nut, washer, bushing and a bat-handle lever tilting -38..+38 degrees (0 = down/OFF, 1 = up/ON)"""
    hexo = [(cx + 13.28 * math.cos(math.radians(30 + 60 * i)), cy + 13.28 * math.sin(math.radians(30 + 60 * i))) for i in range(6)]
    bevel(prism(hexo, z, z + 2.2, 'tg_nut', M['nickel_satin']), 0.5, 3, 30)
    lathe([(0.0, 0.9), (6.8, 0.9), (7.0, 0.5), (7.0, 0.0)], cx, cy, 'tg_washer', M['nickel_satin'], 64, z0=z + 2.2)
    lathe([(0.0, 3.2), (4.3, 3.2), (4.5, 2.9), (4.5, 0.0)], cx, cy, 'tg_bushing', M['chrome'], 64, z0=z + 3.1)
    piv = empty('tg_lever', cx, cy, z + 6.0)
    L = 22.0
    lev = [(0.0, L), (2.6, L - 0.1)] + [(2.6 - 0.95 * t, L * (1 - t)) for t in (0.25, 0.5, 0.75, 1.0)] + [(0.0, 0.0)]
    lev = [(r, zz) for r, zz in lev]
    o = lathe([(0.0, L + 0.01)] + [(1.65 + 0.95 * (zz / L), zz) for zz in np.linspace(L, 0, 9)] + [(0.0, -0.01)], cx, cy, 'tg_stem', M['chrome'], 48, z0=z + 6.0)
    rel(piv, o)
    ball = dome(cx, cy, 3.9, z + 6.0 + L - 3.9, 3.9, 'tg_ball', M['chrome'], 48)   # upper half
    lower = lathe([(3.9 * math.sin(0.5 * math.pi * i / 8), -3.9 * math.cos(0.5 * math.pi * i / 8)) for i in range(9)], cx, cy, 'tg_ball2', M['chrome'], 48, z0=z + 6.0 + L - 3.9)
    rel(piv, ball); rel(piv, lower)
    phi = math.radians(-38 + 76 * pos)
    piv.rotation_euler = (-phi, 0, 0)
    return piv


def needle_obj(m, db):
    fx, fy, fw, fh = m['face']; px, py = m['pivot']; R = m['radius']
    a = -m['span'] + 2 * m['span'] * (1 - db / 20.0)
    ux, uy = math.sin(a), -math.cos(a); vx, vy = -uy, ux
    pts = []
    for t, side in ((0.0, 1), (1.0, 1), (1.0, -1), (0.0, -1)):
        al = 4.0 + t * (R + 3.0); half = 1.05 - 0.775 * t
        pts.append((px + ux * al + side * vx * half, py + uy * al + side * vy * half))
    zf = m['face_h3']
    o = prism(pts, zf + m['needle_z'] - 0.12, zf + m['needle_z'] + 0.12, 'needle', M['needle'])
    return o


def build(state):
    """the whole face at a state (assets.rest_state() keys plus 'needle')"""
    sc = setup(); materials()
    alb, rough = os.path.join(WORK, 'albedo.png'), os.path.join(WORK, 'rough.png')
    plate_m = tex_mat('plate', alb, rough)
    prism([(0, 0), (W, 0), (W, H), (0, H)], 0.0, P, 'plate', plate_m)
    for sx, sy, a in ((32, 100, 118), (W - 32, 100, 37), (32, H - 28, 152), (W - 32, H - 28, 64)): screw(sx, sy, P, a)
    # header plaque (oxblood enamel, the wordmark printed on it)
    prism(rrect(64, 104, W - 128, 104, 8), P - 0.2, P + 1.2, 'plaque', tex_mat('plaque', alb, rough, coat=0.25), edge=0.9, smooth=False)
    # the oxblood subpanel and its screws
    prism(rrect(24, 696, W - 48, 440, 8), P - 0.2, P + 2.4, 'subpanel', tex_mat('subpanel', alb, rough, coat=0.15), edge=1.4)
    for sx, sy in ((38, 710), (W - 38, 710), (38, 1122), (W - 38, 1122)): screw(sx, sy, P + 2.4, (sx * 7 + sy) % 180)
    # badge: polished rim and an enamel inset carrying the printed name
    prism(rrect(260 - 58, 1168 - 15, 116, 30, 5), P - 0.2, P + 1.4, 'badge_rim', M['gold'], edge=0.8)
    prism(rrect(260 - 55, 1168 - 12, 110, 24, 3), P + 1.0, P + 1.75, 'badge', tex_mat('badge', alb, rough, coat=0.4), edge=0.3)
    # meter
    m = state['_meter']
    x, y, w, h = 140, 232, 240, 132
    fx, fy, fw, fh = m['face']; px, py = m['pivot']
    zb, top = P, P + 12.0
    housing = prism(rrect(x, y, w, h, 12, 12), zb - 0.5, top, 'housing', M['bakelite'], smooth=False)
    cut = prism(rrect(fx - 2.5, fy - 2.5, fw + 5, fh + 5, 6.5, 10), zb + 0.6, top + 5, 'cut', M['bakelite'])
    bo = housing.modifiers.new('opening', 'BOOLEAN'); bo.object = cut; bo.operation = 'DIFFERENCE'; bo.solver = 'EXACT'
    bpy.context.view_layer.objects.active = housing; bpy.ops.object.modifier_apply(modifier='opening')
    bpy.data.objects.remove(cut)
    bevel(housing, 2.2, 5, 35)
    zf = zb + 1.0
    m['face_h3'] = zf
    prism(rrect(fx - 2.5, fy - 2.5, fw + 5, fh + 5, 6.5), zb + 0.4, zf, 'dial', tex_mat('dial', alb, rough))
    dome(px, py, m['pivot_r'], zf, 6.0, 'pivot', M['bakelite'])
    dome(px, py - 5.0, 2.4, zf + 5.7, 0.9, 'rivet', M['brass'], 32)
    screw(px, y + h - 6.0, top - 0.6, 90, r=3.4, name='zero')
    if state.get('needle') is not None:
        needle_obj(m, float(state['needle']))
    # controls
    for kid, (cx, cy, D, n, dflt, _) in A.KNOBS.items():
        knob(kid, cx, cy, D, -135 + 270 * state[A.STATE_KEY[kid]])
    for bid, (cx, cy, r, key) in A.BUTTONS.items():
        push_button(bid, cx, cy, r, state[key])
    for lid, (cx, cy, r, key) in A.LAMPS.items():
        jewel(lid, cx, cy, state['lamp_' + key], z=P + (2.4 if cy > 690 else 0.0))
    toggle(344, 1060, float(state.get('AUTO_POS', 1.0 if state.get('AUTO') else 0.0)))
    return sc


# ---------------------------------------------------------------------------------------------- rendering
def render(sc, rect=None, name='r'):
    """renders the camera view (or only rect, in design units) and returns tone-mapped sRGB8, full size"""
    if rect is not None:
        x, y, w, h = rect
        sc.render.use_border = True; sc.render.use_crop_to_border = False
        sc.render.border_min_x = max(0.0, (x - 2) / W); sc.render.border_max_x = min(1.0, (x + w + 2) / W)
        sc.render.border_min_y = max(0.0, 1 - (y + h + 2) / H); sc.render.border_max_y = min(1.0, 1 - (y - 2) / H)
    else:
        sc.render.use_border = False
    exr = os.path.join(WORK, name + '.exr'); sc.render.filepath = exr
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(exr, check_existing=False)
    a = np.array(img.pixels[:], np.float32).reshape(img.size[1], img.size[0], 4)[::-1, :, :3]
    bpy.data.images.remove(img)
    return a


def to8(a):
    return BP.tone_to_srgb8(a)


def crop8(a, rect):
    x, y, w, h = rect
    return a[int(round(y * KO)):int(round((y + h) * KO)), int(round(x * KO)):int(round((x + w) * KO))]


def meter_geom():
    T.METER.clear()
    sc0 = A.Scene((0, 0, W, 8), hw.K); T.ST.clear(); T.ST.update(A.rest_state()); T.build(sc0, A.VARIANT)
    return dict(T.METER)


def part_maps():
    """the print: the face's albedo and roughness from the layout builder (knobs off: they are meshes)"""
    st = A.rest_state(); st['knobs'] = False
    T.ST.clear(); T.ST.update(st); T.ELEMENTS.clear(); T.PRINTED.clear(); A.S.GLASS.clear()
    sc = A.Scene((0, 0, W, H), hw.K)
    # hardware is modelled, never painted: the layout builder's painted toggle, buttons, lamps and screws are left out
    saved = {n: getattr(T, n) for n in ('toggle3', 'push_button3', 'jewel3', 'screw3')}
    for n in saved: setattr(T, n, lambda *a, **k: None)
    try:
        T.build(sc, A.VARIANT)
    finally:
        for n, f in saved.items(): setattr(T, n, f)
    Image.fromarray(A._srgb8(sc.alb)).save(os.path.join(WORK, 'albedo.png'))   # linear albedo -> sRGB texture
    Image.fromarray((np.clip(sc.rough, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(WORK, 'rough.png'))
    print('maps', sc.alb.shape, flush=True)


def state_with(**kw):
    st = A.rest_state(); st.update(kw); st['_meter'] = dict(METER); return st


def part_bg():
    sc = build(state_with())
    img = to8(render(sc, None, 'bg'))
    A.save_jpg(img, 'bg.jpg', 95)
    print('bg', img.shape, flush=True)
    return img


def part_buttons():
    for bid, (cx, cy, r, key) in A.BUTTONS.items():
        sc = build(state_with(**{key: True}))
        rect = A.btn_rect(bid)
        a = crop8(to8(render(sc, rect, 'btn')), rect)
        al = A.round_alpha(a.shape[0], (r + 8.5) * KO, 1.5 * KO)
        A.save_png(np.concatenate([a, (al * 255 + 0.5).astype(np.uint8)[..., None]], -1), f'btn_{bid}.png')
        print('button', bid, flush=True)


def part_lamps():
    for lid, (cx, cy, r, key) in A.LAMPS.items():
        sc = build(state_with(**{'lamp_' + key: True}))
        rect = A.lamp_rect(lid)
        a = crop8(to8(render(sc, rect, 'lamp')), rect)
        al = A.round_alpha(a.shape[0], (r + 18) * KO, 8 * KO)
        A.save_png(np.concatenate([a, (al * 255 + 0.5).astype(np.uint8)[..., None]], -1), f'lamp_{lid}.png')
        print('lamp', lid, flush=True)


def part_toggles():
    for tid, (cx, cy, n, _, rect) in A.TOGGLES.items():
        frames = []
        sc = build(state_with())
        lever = bpy.data.objects['tg_lever']
        for i in range(n):
            pos = i / (n - 1)
            lever.rotation_euler = (-math.radians(-38 + 76 * pos), 0, 0)
            frames.append(crop8(to8(render(sc, rect, 'tg')), rect))
        A.save_jpg(np.concatenate(frames, 0), f'toggle_{tid}.jpg', 93)
        print('toggle', tid, n, flush=True)


def part_knobs():
    for kid, (cx, cy, D, n, dflt, _) in A.KNOBS.items():
        sc = build(state_with())
        e = bpy.data.objects['knob_' + kid]
        rect = A.knob_rect(kid)
        frames = []
        for i in range(n):
            e.rotation_euler = (0, 0, -math.radians(-135 + 270 * i / (n - 1)))
            frames.append(crop8(to8(render(sc, rect, 'knob')), rect))
        A.save_jpg(np.concatenate(frames, 0), f'knob_{kid}.jpg', 92)
        print('knob', kid, n, flush=True)


def part_meter(bg):
    m = dict(METER)
    fx, fy, fw, fh = m['face']; px, py = m['pivot']; cr = m['pivot_r']
    rect = (int(px - cr - 2), int(py - cr - 2), int(2 * cr + 4), int(2 * cr + 4))
    a = crop8(bg, rect)
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]].astype(np.float32) / KO + 0.25
    X, Y = rect[0] + xx, rect[1] + yy
    disc = np.clip((cr + 0.5 - np.hypot(X - px, Y - py)) * KO, 0, 1)
    inside = np.clip((fy + fh - 2 - Y) * KO + 0.5, 0, 1)
    A.save_png(np.concatenate([a, ((disc * inside) * 255 + 0.5).astype(np.uint8)[..., None]], -1), 'pivot.png')
    win = (int(fx), int(fy), int(fw), int(fh))
    sc = build(state_with(needle=A.NEEDLE_REF_DB))
    An = render(sc, win, 'needle_a')
    bpy.data.objects.remove(bpy.data.objects['needle'])
    Bn = render(sc, win, 'needle_b')
    lin8 = lambda img: A._lin(to8(img))
    nrect, shadow = A.needle_layers(lin8(crop8(An, win)), lin8(crop8(Bn, win)), win, m)
    return dict(face=(fx, fy, fw, fh), pivot=(px, py), radius=m['radius'], span=m['span'], pivot_r=cr, pivot_rect=rect,
                needle_rect=nrect, needle_ref=A.NEEDLE_REF_DB, shadow=shadow)


def manifest():
    h = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
    src = {os.path.relpath(p, ROOT): h(p) for p in [os.path.abspath(__file__), os.path.join(ROOT, 'tools', 'face', 'assets.py'),
                                                    os.path.join(ROOT, 'tools', 'face', 'studies3.py')]}
    out = dict(design=A.VARIANT, renderer=f'Blender {bpy.app.version_string} Cycles (CPU), rig {BP.TOK["rig"]["id"]} from the 4 UI KIT '
               '(tools/light_panel/blender_panel.py: sun key, world fill, studio reflections, orthographic camera, kit tone curve)',
               kit=os.path.abspath(KIT), samples=SAMPLES, denoiser='OpenImageDenoise', seed=4, pixels_per_unit=KO,
               scene='tools/face3d/anbu3d.py: every part a mesh; print as albedo/roughness textures from tools/face/studies3.py',
               python=platform.python_version(), sources=src,
               assets={f: h(os.path.join(OUT, f)) for f in sorted(os.listdir(OUT))})
    json.dump(out, open(os.path.join(ROOT, 'tools', 'face3d', 'RENDER_MANIFEST.json'), 'w'), indent=1)
    print('manifest', len(out['assets']), 'assets', flush=True)


if __name__ == '__main__':
    METER = meter_geom()
    if 'maps' in PARTS: part_maps()
    bg = part_bg() if 'bg' in PARTS else np.asarray(Image.open(os.path.join(OUT, 'bg.jpg')))
    if 'buttons' in PARTS: part_buttons()
    if 'toggles' in PARTS: part_toggles()
    if 'lamps' in PARTS: part_lamps()
    meter = part_meter(bg) if ('meter' in PARTS or 'header' in PARTS) else None
    if 'header' in PARTS: A.header(meter)
    if 'knobs' in PARTS: part_knobs()
    if 'manifest' in PARTS: manifest()
    print('done', flush=True)
