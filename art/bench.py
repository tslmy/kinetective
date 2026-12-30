"""One piece of the lab bench, rendered alone on a transparent background so the
play page can line pieces up in rows over the fume-hood backdrop.

usage: python bench.py ITEM OUT.png SAMPLES PPC [mask]
  ITEM: gas-H2 | gas-O2 | ... (any key of textures.GASES) | bottle | flask |
        hotplate | lamp-on | lamp-off | backdrop
  PPC:  image pixels per centimetre
  mask: render only the inside of the glass (white, with whatever stands in
        front of it cut out), for the page to fill with colour

Every piece is seen by the same orthographic camera, tilted down by ELEV, so
the pieces line up at any size. The worktop is a shadow catcher, so pieces
keep their shadows. The last line printed is META {...}: the image size,
where the bench surface (y = 0, z = 0) falls, the rectangles of the controls
(percent of the image) and, for masks, the top and bottom of the inside.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ITEM, OUT, SAMPLES, PPC = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4])
MASK = len(sys.argv) > 5 and sys.argv[5] == "mask"
from lib import *
from PIL import Image, ImageDraw, ImageFont
from textures import GASES, INTER

ELEV = 0.15
OV: dict[str, list] = {}  # control name -> 3D points of its rectangle
GLASSY: list = []  # glass walls: hidden when rendering the mask
INSIDE: list = []  # the inside of the glass: white in the mask
LCD = (14, 18, 16)


def ifont(w, s):
    return ImageFont.truetype(os.path.join(INTER, f"Inter-{w}.otf"), int(s))


def panel_tex(name, wcm, hcm, draw, bg=(236, 236, 232), ppc=100):
    im = Image.new("RGB", (int(wcm * ppc), int(hcm * ppc)), bg)
    d = ImageDraw.Draw(im)
    P = lambda u, v: (u * ppc, (hcm - v) * ppc)
    R = lambda u0, v0, u1, v1: [u0 * ppc, (hcm - v1) * ppc, u1 * ppc, (hcm - v0) * ppc]
    draw(d, P, R, ppc)
    im.save(T + name + ".png")
    return name


def front_panel(name, cx, yf, cz, wcm, hcm, draw, rough=0.45, tilt=0.0):
    """A printed panel facing -Y (tilted back by `tilt`); returns the object and
    a function from panel cm (u from left, v from bottom) to world points."""
    panel_tex(name, wcm, hcm, draw)
    o = plane(
        name,
        wcm,
        hcm,
        img_mat(name + "m", name, rough=rough, coat=0.3),
        (cx, yf, cz),
        (math.pi / 2 - tilt, 0, 0),
    )

    def to3(u, v):
        dv = v - hcm / 2
        return (
            cx - wcm / 2 + u,
            yf - 0.02 + dv * math.sin(tilt),
            cz + dv * math.cos(tilt),
        )

    return o, to3


def rect3(to3, u0, v0, u1, v1):
    return [to3(u0, v0), to3(u1, v0), to3(u0, v1), to3(u1, v1)]


# ---------------------------------------------------------------- dose panel
DW, DH = 8.0, 5.6


def dose_draw(d, P, R, ppc):
    d.rectangle(R(0, 0, DW, DH), fill=(232, 233, 230))
    d.text(
        P(0.55, 5.05),
        "DOSE",
        font=ifont("Bold", 0.42 * ppc),
        fill=(30, 30, 30),
        anchor="lm",
    )
    d.rounded_rectangle(
        R(0.45, 2.25, DW - 0.45, 4.45), radius=0.18 * ppc, fill=(60, 62, 64)
    )
    d.rectangle(R(0.6, 2.4, DW - 0.6, 4.3), fill=LCD)
    for u0, u1, g in ((0.5, 3.85, "−"), (4.15, 7.5, "+")):
        d.rounded_rectangle(
            R(u0, 0.5, u1, 1.9),
            radius=0.3 * ppc,
            fill=(205, 207, 205),
            outline=(170, 172, 170),
            width=3,
        )
        d.text(
            P((u0 + u1) / 2, 1.2),
            g,
            font=ifont("Bold", 0.8 * ppc),
            fill=(40, 40, 40),
            anchor="mm",
        )


def dose_rects(to3):
    OV["lcd"] = rect3(to3, 0.6, 2.4, DW - 0.6, 4.3)
    OV["unit"] = rect3(to3, 4.0, 4.7, DW - 0.5, 5.4)
    OV["minus"] = rect3(to3, 0.5, 0.5, 3.85, 1.9)
    OV["plus"] = rect3(to3, 4.15, 0.5, 7.5, 1.9)


def dosebox(cx, yfront, ztop, depth=3.0):
    housing = add_noise_rough(
        pmat("housing", (0.30, 0.32, 0.35), rough=0.42, coat=0.2), 0.42, 0.06, 20
    )
    box(
        "dbox",
        (DW + 0.3, depth, DH + 0.3),
        housing,
        (cx, yfront + depth / 2, ztop - DH / 2 - 0.15),
        bevel=0.35,
    )
    _o, to3 = front_panel(
        "dpanel", cx, yfront - 0.01, ztop - DH / 2 - 0.15, DW, DH, dose_draw
    )
    dose_rects(to3)


# ---------------------------------------------------------------- pieces
def gauge(name, R, img, loc):
    cyl(
        name + "_case", R, R * 0.7, CHROME, loc, rot=(math.pi / 2, 0, 0), bevel=R * 0.08
    )
    x, y, z = loc
    disc(
        name + "_face",
        R * 0.86,
        img_mat(name + "dial", img, rough=0.3, coat=1.0),
        (x, y - R * 0.36, z),
    )


def gas_cylinder(key, h=26.0, r=3.9):
    _sym, _name, _un, _hazard, _band, paint_rgb = GASES[key]
    paint = add_noise_rough(
        pmat("paint", paint_rgb, metal=0.15, rough=0.32, coat=0.7, coat_r=0.08),
        0.32,
        0.1,
        8,
        bump=0.08,
        bscale=60,
    )
    lathe(
        "cyl",
        [
            (0, 0),
            (r * 0.92, 0),
            (r, 0.4),
            (r, h * 0.78),
            (r * 0.96, h * 0.86),
            (r * 0.78, h * 0.94),
            (r * 0.42, h * 0.985),
            (r * 0.3, h),
            (0, h),
        ],
        paint,
        (0, 0, 0),
        seg=96,
    )
    lathe(
        "ring",
        [
            (0, 0),
            (r * 0.33, 0),
            (r * 0.36, 0.6),
            (r * 0.36, 1.6),
            (r * 0.33, 2.0),
            (0, 2.0),
        ],
        STEEL,
        (0, 0, h - 0.2),
        seg=64,
        sm=1,
    )
    lh = min(7.0, h * 0.30)
    wrap("lbl", r + 0.02, h * 0.36, lh, lh * 1.6, "lbl-" + key.lower(), (0, 0, 0))
    z = h + 1.8
    cyl("valve", 0.95, 2.6, BRASS, (0, 0, z + 1.3))
    cyl("hand", 1.3, 0.5, BLACKPL, (0, 0, z + 2.9), seg=12)
    cyl("stem", 0.35, 2.2, BRASS, (0, -1.2, z + 1.6), rot=(math.pi / 2, 0, 0))
    rz = z + 1.6
    cyl("reg", 1.7, 2.8, CHROME, (0, -3.4, rz), rot=(math.pi / 2, 0, 0), bevel=0.2)
    cyl("knob", 1.15, 1.8, BLACKPL, (0, -5.6, rz), rot=(math.pi / 2, 0, 0), seg=18)
    for sx, gi in ((-2.9, "dial-hi"), (2.9, "dial-lo")):
        cyl(
            "gst" + gi,
            0.3,
            2.2,
            BRASS,
            (sx * 0.5, -3.4, rz + 0.2),
            rot=(0, math.pi / 2, 0),
        )
        gauge("g" + gi, 1.55, gi, (sx, -3.2, rz + 1.0))
    cyl("out", 0.3, 2.0, BRASS, (0, -3.4, rz - 2.4))
    ztop = rz - 3.6
    dosebox(0, -r - 2.6, ztop)
    for zb in (ztop - 1.2, ztop - 4.6):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=r + 0.12,
            minor_radius=0.22,
            location=(0, 0, zb),
            major_segments=64,
        )
        t_ = bpy.context.active_object
        t_.data.materials.append(STEEL)
        for pg in t_.data.polygons:
            pg.use_smooth = True
    cyl("feed", 0.28, 1.6, STEEL, (0, -3.6, ztop + 0.3))


def bromine_bottle():
    """Clear bottle with a bottle-top dispenser; the page draws the liquid."""
    outer = [
        (0, 0),
        (3.8, 0),
        (4.1, 0.3),
        (4.15, 1.0),
        (4.15, 11.5),
        (3.8, 13.0),
        (2.4, 14.3),
        (1.55, 14.8),
        (1.55, 16.8),
    ]
    GLASSY.append(vessel("bottle", outer, 0.28, GLASS, (0, 0, 0), sm=2))
    INSIDE.append(
        lathe(
            "inside",
            [
                (0, 0.32),
                (3.6, 0.32),
                (3.86, 0.6),
                (3.86, 11.3),
                (3.5, 12.8),
                (2.2, 14.0),
                (1.25, 14.6),
                (1.25, 16.0),
                (0, 16.0),
            ],
            pmat("in", (1, 1, 1)),
            (0, 0, 0),
            sm=1,
        )
    )
    lathe(
        "adapt",
        [(0, 16.4), (1.95, 16.4), (2.0, 18.2), (1.8, 18.4), (0, 18.4)],
        pmat("ptfeblue", (0.18, 0.35, 0.62), rough=0.45),
        (0, 0, 0),
        seg=48,
        sm=0,
        angle=30,
    )
    GLASSY.append(cyl("intake", 0.25, 17.5, GLASS, (0.8, 0, 9.0), seg=24))
    dosebox(0, -2.6, 24.6, depth=4.6)
    GLASSY.append(
        lathe(
            "barrel",
            [(0, 24.9), (1.35, 24.9), (1.35, 32.0), (0, 32.0)],
            GLASS,
            (0, 0.3, 0),
            seg=48,
            sm=0,
        )
    )
    cyl(
        "piston",
        0.95,
        2.0,
        pmat("ptfe2", (0.93, 0.93, 0.9), rough=0.4),
        (0, 0.3, 27.0),
        seg=32,
    )
    cyl("rodp", 0.22, 5.0, STEEL, (0, 0.3, 30.4), seg=16)
    lathe(
        "ptop",
        [(0, 32.0), (1.6, 32.0), (1.6, 33.4), (1.3, 33.8), (0, 33.8)],
        pmat("ptopm", (0.18, 0.35, 0.62), rough=0.45),
        (0, 0.3, 0),
        seg=48,
        sm=1,
    )
    cyl(
        "spout",
        0.35,
        6.0,
        pmat("spoutm", (0.18, 0.35, 0.62), rough=0.45),
        (6.0, 0.6, 22.6),
        rot=(0, math.radians(100), 0),
        seg=16,
    )
    cyl(
        "spout2",
        0.2,
        1.4,
        pmat("spt", (0.9, 0.9, 0.88), rough=0.4),
        (8.9, 0.6, 21.6),
        seg=16,
    )
    wrap("lblbr2", 4.17, 5.2, 5.4, 8.4, "lbl-br2", (0, 0, 0))
    return (0.32, 11.3)  # liquid can stand from the floor of the bottle to the shoulder


ERLEN = [
    (0, 0),
    (4.3, 0),
    (4.6, 0.25),
    (4.6, 0.9),
    (1.45, 10.2),
    (1.35, 12.8),
    (1.55, 13.1),
]
ERLEN_IN = [(0, 0.2), (4.42, 0.2), (4.42, 0.9), (1.28, 10.2), (1.18, 12.0), (0, 12.0)]


def erlen(name, x, z, stopper=True):
    GLASSY.append(vessel(name, ERLEN, 0.18, GLASS, (x, 0, z), sm=2))
    INSIDE.append(lathe(name + "in", ERLEN_IN, pmat("in", (1, 1, 1)), (x, 0, z), sm=1))
    if stopper:
        lathe(
            name + "st",
            [(0, 12.0), (1.1, 12.0), (1.45, 14.2), (0, 14.2)],
            RUBBER,
            (x, 0, z),
            seg=48,
            sm=0,
        )


def flask_on_balance():
    """A stoppered flask on a small dosing balance with the same dose panel."""
    shell = add_noise_rough(
        pmat("bal", (0.86, 0.86, 0.84), rough=0.38, coat=0.2), 0.38, 0.08, 12
    )
    box("balbody", (DW + 1.2, 10, 3.0), shell, (0, -1.5, 1.5), bevel=0.6)
    box(
        "balfront",
        (DW + 1.2, 1.6, DH + 0.4),
        shell,
        (0, -6.0, (DH + 0.4) / 2),
        bevel=0.4,
    )
    cyl("pan", 4.2, 0.35, STEEL, (0, -0.5, 3.18), bevel=0.1)
    _o, to3 = front_panel("dpanel", 0, -6.82, (DH + 0.4) / 2, DW, DH, dose_draw)
    dose_rects(to3)
    erlen("fl", 0, 3.35)


def hotplate():
    WHITE = WHITEPL
    box("hpbody", (17, 17, 7.6), WHITE, (0, 0, 3.8), bevel=0.9)
    top = add_noise_rough(
        pmat("ceramic", (0.025, 0.025, 0.03), rough=0.12, coat=0.8, coat_r=0.03),
        0.12,
        0.05,
        20,
    )
    box("hptop", (15.4, 15.4, 0.5), top, (0, 0, 7.75), bevel=0.3)

    def hpdraw(d, P, R, ppc):
        d.text(
            P(0.9, 5.0),
            "TEMP  K",
            font=ifont("SemiBold", 0.34 * ppc),
            fill=(90, 90, 90),
            anchor="lm",
        )
        d.rounded_rectangle(
            R(0.75, 1.25, 8.25, 4.35), radius=0.15 * ppc, fill=(55, 57, 58)
        )
        d.rectangle(R(0.9, 1.4, 8.1, 4.2), fill=(10, 6, 5))
        for u0, u1, g in ((8.75, 11.95, "−"), (12.25, 15.45, "+")):
            d.rounded_rectangle(
                R(u0, 1.4, u1, 4.2),
                radius=0.3 * ppc,
                fill=(214, 216, 213),
                outline=(176, 178, 176),
                width=3,
            )
            d.text(
                P((u0 + u1) / 2, 2.8),
                g,
                font=ifont("Bold", 0.95 * ppc),
                fill=(40, 40, 40),
                anchor="mm",
            )
        d.text(
            P(15.4, 0.55),
            "KINETECTIVE  HP-600",
            font=ifont("Bold", 0.3 * ppc),
            fill=(120, 120, 120),
            anchor="rm",
        )

    _o, to3 = front_panel("hppanel", 0, -8.52, 3.7, 16.0, 5.8, hpdraw, rough=0.35)
    OV["lcd"] = rect3(to3, 0.9, 1.4, 8.1, 4.2)
    OV["minus"] = rect3(to3, 8.75, 1.4, 11.95, 4.2)
    OV["plus"] = rect3(to3, 12.25, 1.4, 15.45, 4.2)
    erlen("hp", 0, 8.0, stopper=False)
    lathe(
        "hpsept",
        [(0, 20.2), (1.25, 20.2), (1.5, 21.8), (0, 21.8)],
        SEPTUM,
        (0, 0, 0),
        seg=48,
        sm=0,
    )
    cyl("probe", 0.17, 15.5, STEEL, (0.35, 0, 16.0))
    bpy.ops.curve.primitive_bezier_curve_add()
    c = bpy.context.active_object
    sp = c.data.splines[0]
    sp.bezier_points.add(2)
    for bp, co in zip(
        sp.bezier_points, [(0.35, 0, 23.6), (3.5, 3.0, 24.5), (6.5, 9.0, 5.0)]
    ):
        bp.co = co
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    c.data.bevel_depth = 0.22
    c.data.bevel_resolution = 4
    c.data.materials.append(BLACKPL)
    cyl(
        "stirbar",
        0.35,
        2.4,
        pmat("ptfe", (0.92, 0.92, 0.9), rough=0.5),
        (0, 0, 8.6),
        rot=(0, math.pi / 2, 0.6),
        seg=16,
    )


def lamp(lit):
    base = pmat("stand", (0.08, 0.085, 0.09), metal=0.5, rough=0.45)
    box("lbase", (9, 13, 1.2), base, (0, 2, 0.6), bevel=0.25)
    cyl("rod", 0.4, 34, STEEL, (0, 5, 17.6))

    def swdraw(d, P, R, ppc):
        d.rectangle(R(0, 0, 5.6, 3.4), fill=(40, 42, 45))
        d.text(
            P(0.4, 2.85),
            "LAMP",
            font=ifont("Bold", 0.38 * ppc),
            fill=(225, 225, 225),
            anchor="lm",
        )
        d.rounded_rectangle(
            R(0.5, 0.45, 3.3, 2.15), radius=0.15 * ppc, fill=(12, 12, 12)
        )
        on = (0.6, 0.55, 1.9, 2.05) if lit else (1.9, 0.55, 3.2, 2.05)
        d.rectangle(R(*on), fill=(34, 34, 34))
        d.text(
            P(1.25, 1.3),
            "I",
            font=ifont("Bold", 0.55 * ppc),
            fill=(235, 235, 235) if lit else (120, 120, 120),
            anchor="mm",
        )
        d.text(
            P(2.55, 1.3),
            "O",
            font=ifont("Bold", 0.5 * ppc),
            fill=(120, 120, 120) if lit else (235, 235, 235),
            anchor="mm",
        )

    bx, by = -1.2, -5.6
    box(
        "swbox",
        (6.0, 3.4, 3.8),
        pmat("swh", (0.06, 0.065, 0.07), rough=0.5),
        (bx, by + 1.7, 1.2 + 1.9),
        bevel=0.3,
    )
    _o, to3 = front_panel("swpanel", bx, by - 0.01, 3.1, 5.6, 3.4, swdraw, rough=0.5)
    led = pmat(
        "ledg",
        (0.1, 0.6, 0.2) if lit else (0.05, 0.08, 0.06),
        emit=(0.2, 1, 0.3) if lit else None,
        estr=25 if lit else 0,
    )
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.3, location=to3(4.5, 1.3))
    bpy.context.active_object.data.materials.append(led)
    OV["switch"] = rect3(to3, 0, 0, 5.6, 3.4)
    box("boss", (2, 2, 2), STEEL, (0, 5, 25), bevel=0.15)
    cyl("arm", 0.35, 7.6, STEEL, (-3.8, 5, 25), rot=(0, math.pi / 2, 0))
    hm = pmat("lamphousing", (0.12, 0.13, 0.14), metal=0.7, rough=0.3)
    head = [cyl("housing", 2.8, 5, hm, (0, 0, 0), bevel=0.2)]
    for i in range(6):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=2.9, minor_radius=0.16, location=(0, 0, -0.8 + i * 0.55)
        )
        t = bpy.context.active_object
        t.data.materials.append(hm)
        for pg in t.data.polygons:
            pg.use_smooth = True
        head.append(t)
    face = (
        pmat("ledface", (1, 0.97, 0.9), emit=(1, 0.95, 0.86), estr=40.0)
        if lit
        else pmat("ledoff", (0.75, 0.75, 0.72), rough=0.2)
    )
    head.append(cyl("ledface", 2.5, 0.1, face, (0, 0, -2.52)))
    hp = parent(head, -8.2, 5, 23)
    hp.rotation_euler = (0, math.radians(40), 0)


# ---------------------------------------------------------------- the fume hood (backdrop only)
def liner_mat():
    m = pmat("liner", (0.80, 0.81, 0.79), rough=0.55)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sx = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sx.inputs["Vector"])
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 0.03
    n.inputs["Detail"].default_value = 6
    n.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 0.4
    n2.inputs["Detail"].default_value = 10
    nt.links.new(tc.outputs["Object"], n2.inputs["Vector"])
    grad = nt.nodes.new("ShaderNodeMapRange")
    grad.inputs["From Min"].default_value = -50
    grad.inputs["From Max"].default_value = -30
    nt.links.new(sx.outputs["Y"], grad.inputs["Value"])
    m1 = nt.nodes.new("ShaderNodeMix")
    m1.data_type = "RGBA"
    m1.inputs["A"].default_value = (0.60, 0.60, 0.57, 1)
    m1.inputs["B"].default_value = (0.82, 0.83, 0.81, 1)
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.35
    mr.inputs["From Max"].default_value = 0.65
    nt.links.new(n.outputs["Fac"], mr.inputs["Value"])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(mr.outputs["Result"], mul.inputs[0])
    nt.links.new(grad.outputs["Result"], mul.inputs[1])
    mx = nt.nodes.new("ShaderNodeMath")
    mx.operation = "MAXIMUM"
    mx.inputs[1].default_value = 0.55
    nt.links.new(mul.outputs[0], mx.inputs[0])
    nt.links.new(mx.outputs[0], m1.inputs["Factor"])
    m2 = nt.nodes.new("ShaderNodeMix")
    m2.data_type = "RGBA"
    m2.inputs["Factor"].default_value = 0.06
    nt.links.new(m1.outputs["Result"], m2.inputs["A"])
    nt.links.new(n2.outputs["Color"], m2.inputs["B"])
    nt.links.new(m2.outputs["Result"], bsdf.inputs["Base Color"])
    return m


WALL_Y = 30.0
BACK_W = 180.0  # a multiple of the 30 cm panel width


def backdrop():
    epoxy = add_noise_rough(
        pmat("epoxy", (0.035, 0.037, 0.04), rough=0.3, coat=0.25, coat_r=0.15),
        0.3,
        0.1,
        3,
        bump=0.05,
        bscale=80,
    )
    plane("worktop", 600, 120, epoxy, (BACK_W / 2, 20, 0), (0, 0, 0))
    box("lip", (600, 2.0, 1.4), epoxy, (BACK_W / 2, -40, 0.7), bevel=0.5)
    plane("back", 600, 160, liner_mat(), (BACK_W / 2, WALL_Y, 70), (math.pi / 2, 0, 0))
    seam = pmat("seam", (0.5, 0.51, 0.5), rough=0.6)
    screw = pmat("screw", (0.75, 0.76, 0.77), metal=1, rough=0.3)
    for k in range(-2, 12):
        xk = k * 30.0
        box(f"seam{k}", (0.3, 0.3, 160), seam, (xk, WALL_Y - 0.2, 70))
        for zz in (3.5, 21.0, 38.5, 56.0):
            cyl(
                f"scr{k}_{zz:g}",
                0.32,
                0.25,
                screw,
                (xk + 0.9, WALL_Y - 0.25, zz),
                rot=(math.pi / 2, 0, 0),
                seg=16,
            )
    slot = pmat("slot", (0.03, 0.03, 0.032), rough=0.9)
    for k in range(-5, 40):
        box(f"slot{k}", (4.6, 1.0, 0.9), slot, (k * 8.0 + 2, WALL_Y - 0.3, 7.6))
    box(
        "cove",
        (600, 2.5, 2.5),
        pmat("cove", (0.55, 0.56, 0.56), rough=0.6),
        (BACK_W / 2, WALL_Y - 1, 1.0),
        bevel=1.0,
    )


# ---------------------------------------------------------------- build the piece
ITEMS = {
    "bottle": bromine_bottle,
    "flask": flask_on_balance,
    "hotplate": hotplate,
    "lamp-on": lambda: lamp(True),
    "lamp-off": lambda: lamp(False),
    "backdrop": backdrop,
}
if ITEM.startswith("gas-"):
    gas_cylinder(ITEM[4:])
else:
    ITEMS[ITEM]()

if not MASK:
    for o in INSIDE:
        bpy.data.objects.remove(o)
world("lab", 0.6)

UP = Vector((0, math.sin(ELEV), math.cos(ELEV)))  # screen "up" for the tilted camera
FWD = Vector((0, math.cos(ELEV), -math.sin(ELEV)))  # camera looks along this

if ITEM == "backdrop":
    x0, x1, v0, v1 = 0.0, BACK_W, -6.0, 41.0
else:
    bpy.context.view_layer.update()
    xs, vs = [], []
    for o in bpy.data.objects:
        if o.type not in ("MESH", "CURVE"):
            continue
        for c in o.bound_box:
            p = o.matrix_world @ Vector(c)
            xs.append(p.x)
            vs.append(p.dot(UP))
    x0, x1, v0, v1 = min(xs) - 3.0, max(xs) + 3.0, min(vs) - 3.5, max(vs) + 1.0
    # the shadow catcher under the piece
    sh = plane(
        "catcher", 400, 400, pmat("catch", (0.5, 0.5, 0.5)), (0, 0, 0), (0, 0, 0)
    )
    sh.is_shadow_catcher = True

# lights: the hood's ceiling strip and soft room fill. Over a single piece the
# strip is short, so its shadow stays under the piece instead of smearing sideways.
mid = (x0 + x1) / 2
if ITEM == "backdrop":
    area("hood", 400, 18, 260000, (mid, 6, 70))
    area("fill", 300, 60, 90000, (mid, -160, 60), (math.radians(70), 0, 0))
else:
    area("hood", 40, 18, 26000, (mid, 6, 70))
    area("fill", 60, 40, 22000, (mid, -160, 60), (math.radians(70), 0, 0))
W, H = round((x1 - x0) * PPC), round((v1 - v0) * PPC)
x1, v1 = x0 + W / PPC, v0 + H / PPC  # whole pixels per centimetre
cam = bpy.data.cameras.new("cam")
cam.type = "ORTHO"
cam.sensor_fit = "HORIZONTAL"
cam.ortho_scale = x1 - x0
cam.clip_start = 1
cam.clip_end = 2000
co = bpy.data.objects.new("cam", cam)
col.objects.link(co)
sc.camera = co
centre = Vector(((x0 + x1) / 2, 0, 0)) + UP * ((v0 + v1) / 2)
co.location = centre - FWD * 600
co.rotation_euler = FWD.to_track_quat("-Z", "Y").to_euler()
setup_render(W, H, OUT, SAMPLES)
sc.render.film_transparent = ITEM != "backdrop"
sc.cycles.film_transparent_glass = True

meta = {
    "item": ITEM,
    "w": W,
    "h": H,
    "cm": [round(x1 - x0, 3), round(v1 - v0, 3)],
    "ground": [round(-x0 / (x1 - x0) * 100, 3), round(v1 / (v1 - v0) * 100, 3)],
}
bpy.context.view_layer.update()
meta["controls"] = {k: proj_rect(co, v) for k, v in OV.items()}
if ITEM == "backdrop":
    meta["wall"] = round((v1 - WALL_Y * math.sin(ELEV)) / (v1 - v0) * 100, 3)

if MASK:
    # white inside the glass; everything else cuts the mask out where it stands in front
    hold = bpy.data.materials.new("hold")
    hold.use_nodes = True
    nt = hold.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    nt.links.new(
        nt.nodes.new("ShaderNodeHoldout").outputs[0],
        nt.nodes["Material Output"].inputs["Surface"],
    )
    white = pmat("white", (0, 0, 0), emit=(1, 1, 1), estr=1.0)
    for o in list(bpy.data.objects):
        if o in GLASSY or o.name == "catcher":
            bpy.data.objects.remove(o)
        elif o.type in ("MESH", "CURVE"):
            mat = white if o in INSIDE else hold
            o.data.materials.clear()
            o.data.materials.append(mat)
            for m in o.modifiers:
                pass
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.cycles.use_denoising = False
    zs: list[float] = []
    ts: list[float] = []
    for o in INSIDE:
        for c in o.bound_box:
            p = o.matrix_world @ Vector(c)
            zs.append(p.z)
    meta["inside"] = [round(min(zs), 2), round(max(zs), 2)]
    # where the floor and the top of the inside fall in the image, along its centre line
    meta["inside_v"] = [
        proj_pt(co, (INSIDE[0].location.x, 0, min(zs)))[1],
        proj_pt(co, (INSIDE[0].location.x, 0, max(zs)))[1],
    ]
print("META " + json.dumps(meta))
render_still(SAMPLES)
