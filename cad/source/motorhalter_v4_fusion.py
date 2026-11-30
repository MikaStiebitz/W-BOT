# -*- coding: utf-8 -*-
"""W-BOT Motorhalter V4 - modular und in der Hoehe verstellbar. Generator fuer Fusion 360.

Laeuft IN Fusion (ueber den Fusion-MCP oder als Skript). Alle Masse in mm.
Welt wie im Design `V-Shape-Plotter`: Tafelmitte im Ursprung, x nach rechts, y nach oben,
z von der Tafel weg; Rahmen-Vorderseite z = 0, Rahmen-Oberkante y = 500.
Gebaut wird die linke Seite, die rechte entsteht durch Spiegeln an x = 0 (sign = -1).

Teile je Seite:
  40_Sockel          Platte am Klemmreiter (2x M4x16) mit zwei Wangen, darin Langloecher in z
  41_Motorschlitten  Motorplatte mit zwei Laschen (je 1x M4x16 + Mutter) und Achsstummel der Rolle
  42_Laufring        Ring auf einem 608ZZ, 12 mm breite Laufflaeche fuer den 6-mm-Riemen
  43_Achskappe       Scheibe unter dem Schraubenkopf der Rollenachse (M4x16 + Mutter)
Gondel:
  44_Riemenarm_Sockel  hebt den Riemenarm um RISER_H an (Riemen in die Schwerpunktebene)
"""
import math
import os
import struct

import adsk.core
import adsk.fusion

MM = 0.1
app = adsk.core.Application.get()
tm = adsk.fusion.TemporaryBRepManager.get()
BT = adsk.fusion.BooleanTypes

# ----------------------------------------------------------------------------
# Parameter
# ----------------------------------------------------------------------------
# Passungen fuer die 0,4-mm-Duese (PETG)
M4 = 4.4            # Durchgangsloch M4
M4_SLOT = 4.6       # Langloch M4
M4_AF = 7.15        # Muttertasche M4, stramm
M4_AF_DROP = 7.4    # Muttertasche M4, Mutter faellt hinein
M4_NH = 3.4         # Taschentiefe (Mutter 3,2)
M3 = 3.4
BRG_OD = 22.15      # Sitz 608ZZ im Laufring (leichter Presssitz)
BRG_W = 7.0
STUB = 7.8          # Achsstummel fuer die 8er-Bohrung (schiebt sich sicher auf, die M4 klemmt den Innenring)

# Riemenrad auf dem Motor: rb = Radius Riemenruecken, rf = Flanschradius
PULLEYS = {
    '40T': dict(rb=13.11, rf=15.6, hub_r=8.0),
    '20T': dict(rb=6.75, rf=9.0, hub_r=8.0),
}
PULLEY = '20T'           # Mika: gekauftes Alu-Rad mit 20 Zaehnen

# Klemmreiter 30c (links): Blockflaeche z = 0, Backe oben y = 505, Block oben y = 519
XR0, XR1 = -739.0, -667.0
YJ, YB = 505.0, 519.0
R_HOLES = ((-733.0, 511.0), (-673.0, 511.0))

XM, YM = -703.0, 546.0      # Motorachse (bisher y = 541)
T = 4.0                     # Grundplatte Sockel
WALL = 5.0
XW = XR0 + WALL             # Innenseite linke Wange
XE = -679.0                 # rechtes Ende obere Wange / Motorplatte
YT_IN = YM + 25.5           # Innenseite obere Wange
YT_OUT = YT_IN + WALL
ZW = 40.0                   # Oberkante der Wangen
ZB_MIN, ZB_MAX = 14.0, 33.0 # Riemenmitte ueber der Rahmen-Vorderseite (Verstellbereich)
YS = YM + 7.0               # Langloch in der linken Wange
XS = -722.0                 # Langloch in der oberen Wange
WINDOW_R = 12.0
RIB_T = 3.0                 # Rippe unter der linken Wange
RIB_Z0 = 12.0               # Hoehe der Rippe am unteren Ende

PT = 4.0                    # Motorplatte
E_BELT = 12.0               # Riemenmitte unter der Motor-Anschraubflaeche (Sollmass fuer das Rad auf der Welle)
FL = 6.0                    # Laschendicke
FL_NUT = 3.0                # Tiefe der Muttertasche in der Lasche
FL_H = 16.0                 # Laschenlaenge in z; Klemmschraube mittig = Riemenhoehe
HOLE_R = 11.3               # Mittelloch: Zentrierbund 22, das 20er-Rad passt mit dem Motor durch
NEMA = 15.5

RT = 13.0                   # Laufring-Radius
TIRE_W = 12.0
SHELF = 1.5                 # Bund im Laufring auf der Plattenseite
TIRE_GAP = 2.0              # Luft Laufring - Motorplatte
SHOULDER = TIRE_GAP + SHELF # Schulter am Achsstummel
CAP_T = 1.8
DEFLECT = 3.0               # so weit drueckt die Rolle den Riemen nach innen

# Gondel-Sockel
RISER_H = 18.0
RISER_DY = 10.0


def idler_pos():
    p = PULLEYS[PULLEY]
    d = p['rf'] + RT + 1.5
    xi = XM - p['rb'] - RT + DEFLECT
    yi = YM - math.sqrt(d * d - (XM - xi) ** 2)
    return xi, yi


def zp_of(zb):
    """Unterseite der Motorplatte fuer Riemenmitte zb."""
    return zb + E_BELT - PT


# ----------------------------------------------------------------------------
# CSG-Helfer
# ----------------------------------------------------------------------------
def P(x, y, z):
    return adsk.core.Point3D.create(x * MM, y * MM, z * MM)


def V(x, y, z):
    return adsk.core.Vector3D.create(x, y, z)


def cyl(x, y, z0, z1, r, r1=None):
    return tm.createCylinderOrCone(P(x, y, z0), r * MM, P(x, y, z1), (r if r1 is None else r1) * MM)


def cylp(p0, p1, r, r1=None):
    return tm.createCylinderOrCone(P(*p0), r * MM, P(*p1), (r if r1 is None else r1) * MM)


def box(x0, x1, y0, y1, z0, z1):
    c = P((x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0)
    obb = adsk.core.OrientedBoundingBox3D.create(c, V(1, 0, 0), V(0, 1, 0), abs(x1 - x0) * MM, abs(y1 - y0) * MM, abs(z1 - z0) * MM)
    return tm.createBox(obb)


def obox(cx, cy, cz, lx, ly, lz, ang=0.0):
    a = math.radians(ang)
    obb = adsk.core.OrientedBoundingBox3D.create(P(cx, cy, cz), V(math.cos(a), math.sin(a), 0), V(-math.sin(a), math.cos(a), 0), lx * MM, ly * MM, lz * MM)
    return tm.createBox(obb)


def gbox(c, ldir, wdir, l, w, h):
    obb = adsk.core.OrientedBoundingBox3D.create(P(*c), V(*ldir), V(*wdir), l * MM, w * MM, h * MM)
    return tm.createBox(obb)


def U(a, *bs):
    for b in bs:
        tm.booleanOperation(a, b, BT.UnionBooleanType)
    return a


def C(a, *bs):
    for b in bs:
        tm.booleanOperation(a, b, BT.DifferenceBooleanType)
    return a


def I(a, b):
    tm.booleanOperation(a, b, BT.IntersectionBooleanType)
    return a


def cp(b):
    return tm.copy(b)


def m_rot(deg, axis=(0, 0, 1), org=(0, 0, 0)):
    m = adsk.core.Matrix3D.create()
    m.setToRotation(math.radians(deg), V(*axis), P(*org))
    return m


def m_tr(dx, dy, dz):
    m = adsk.core.Matrix3D.create()
    m.translation = V(dx * MM, dy * MM, dz * MM)
    return m


def xf(b, *mats):
    for m in mats:
        tm.transform(b, m)
    return b


def hexz(x, y, z0, z1, af, rot=0.0):
    zc, h = (z0 + z1) / 2.0, z1 - z0
    b = obox(x, y, zc, af, af * 2.0, h, rot)
    I(b, obox(x, y, zc, af, af * 2.0, h, rot + 60))
    I(b, obox(x, y, zc, af, af * 2.0, h, rot + 120))
    return b


def hexp(p0, p1, af):
    """Sechskantprisma zwischen zwei Punkten (achsparallel in x oder y)."""
    dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    L = math.sqrt(dx * dx + dy * dy + dz * dz)
    b = hexz(0, 0, 0, L, af)
    m = adsk.core.Matrix3D.create()
    m.setToRotateTo(V(0, 0, 1), V(dx / L, dy / L, dz / L))
    return xf(b, m, m_tr(*p0))


def halfspace_cut(body, p0, n, size=300.0):
    """Entfernt alles auf der +n-Seite der Ebene durch p0 (n achsparallel oder 45 Grad in einer Hauptebene)."""
    ln = math.sqrt(sum(c * c for c in n))
    n = tuple(c / ln for c in n)
    # Schneidklotz mittig vor den Koerper legen: dessen Mitte auf die Ebene projizieren
    bb = bbox(body)
    q = ((bb[0] + bb[3]) / 2.0, (bb[1] + bb[4]) / 2.0, (bb[2] + bb[5]) / 2.0)
    dq = sum((q[i] - p0[i]) * n[i] for i in range(3))
    p0 = tuple(q[i] - dq * n[i] for i in range(3))
    # zwei Richtungen in der Ebene
    a = (0.0, 0.0, 1.0) if abs(n[2]) < 0.9 else (1.0, 0.0, 0.0)
    l = (n[1] * a[2] - n[2] * a[1], n[2] * a[0] - n[0] * a[2], n[0] * a[1] - n[1] * a[0])
    ll = math.sqrt(sum(c * c for c in l))
    l = tuple(c / ll for c in l)
    w = (n[1] * l[2] - n[2] * l[1], n[2] * l[0] - n[0] * l[2], n[0] * l[1] - n[1] * l[0])
    c = tuple(p0[i] + n[i] * size / 2.0 for i in range(3))
    k = gbox(c, l, w, size * 2, size * 2, size)
    C(body, k)
    return body


def vol(b):
    return b.volume * 1000.0


def bbox(b):
    bb = b.boundingBox
    return (bb.minPoint.x / MM, bb.minPoint.y / MM, bb.minPoint.z / MM, bb.maxPoint.x / MM, bb.maxPoint.y / MM, bb.maxPoint.z / MM)


def ivol(a, b):
    A, B = bbox(a), bbox(b)
    for i in range(3):
        if A[i] > B[i + 3] - 1e-6 or B[i] > A[i + 3] - 1e-6:
            return 0.0
    c = cp(a)
    try:
        tm.booleanOperation(c, b, BT.IntersectionBooleanType)
    except Exception:
        return 0.0
    if c.faces.count == 0:
        return 0.0
    return vol(c)


def mirror_x(b):
    m = adsk.core.Matrix3D.create()
    m.setCell(0, 0, -1.0)
    tm.transform(b, m)
    return b


# ----------------------------------------------------------------------------
# Sieben-Segment-Ziffern als Gravur (fuer die Skala)
# ----------------------------------------------------------------------------
SEG = {'0': 'abcdef', '1': 'bc', '2': 'abged', '3': 'abgcd', '4': 'fgbc', '5': 'afgcd'}


def seg_rects(ch, w, h, s):
    """Rechtecke (u0,u1,v0,v1) einer Ziffer; u nach rechts, v nach oben."""
    m = h / 2.0
    r = {
        'a': (0, w, h - s, h), 'g': (0, w, m - s / 2, m + s / 2), 'd': (0, w, 0, s),
        'f': (0, s, m, h), 'b': (w - s, w, m, h), 'e': (0, s, 0, m), 'c': (w - s, w, 0, m),
    }
    return [r[k] for k in SEG[ch]]


def engrave_text(body, text, org, udir, vdir, ndir, depth=0.4, w=2.2, h=4.0, s=0.6, gap=0.9):
    """Graviert text; org = linke untere Ecke auf der Flaeche, ndir zeigt aus dem Material heraus."""
    total = len(text) * w + (len(text) - 1) * gap
    for i, ch in enumerate(text):
        u_off = i * (w + gap)
        for (u0, u1, v0, v1) in seg_rects(ch, w, h, s):
            uc, vc = u_off + (u0 + u1) / 2.0, (v0 + v1) / 2.0
            c = tuple(org[k] + udir[k] * uc + vdir[k] * vc - ndir[k] * (depth / 2.0 - 0.05) for k in range(3))
            C(body, gbox(c, udir, vdir, u1 - u0, v1 - v0, depth + 0.1))
    return total


# ----------------------------------------------------------------------------
# Teile (linke Seite, Weltkoordinaten)
# ----------------------------------------------------------------------------
def part_sockel():
    xi, yi = idler_pos()
    yw0 = yi + RT + 3.0                      # linke Wange beginnt ueber dem Laufring
    b = box(XR0, XR1, YJ, YB, 0, T)
    U(b, box(XR0, XE, YB - 0.01, YT_OUT, 0, T))
    # Wangen
    U(b, box(XR0, XW, yw0, YT_OUT, T - 0.01, ZW))
    U(b, box(XR0, XE, YT_IN, YT_OUT, T - 0.01, ZW))
    # Rippe: schmale Verlaengerung der linken Wange bis auf den Reiterstreifen, oben schraeg.
    # Sie versteift die Platte dort, wo sie vom Klemmreiter frei nach oben ragt. 3 mm Luft zum Laufring.
    rib = box(XR0, XR0 + RIB_T, YB - 3.0, yw0 + 0.01, T - 0.01, ZW)
    halfspace_cut(rib, (XR0, yw0, ZW), (0.0, -(ZW - RIB_Z0), yw0 - (YB - 3.0)))
    U(b, rib)
    # Kehlen innen am Wangenfuss (2 mm)
    k = box(XW - 0.01, XW + 2.0, yw0, YT_IN + 0.01, T - 0.01, T + 2.0)
    halfspace_cut(k, (XW + 2.0, 0, T), (1, 0, 1))
    U(b, k)
    k = box(XW - 0.01, XE, YT_IN - 2.0, YT_IN + 0.01, T - 0.01, T + 2.0)
    halfspace_cut(k, (0, YT_IN - 2.0, T), (0, -1, 1))
    U(b, k)
    # Fenster hinter Riemenrad/Welle, Tasche unter dem Schraubenkopf der Rollenachse
    C(b, cyl(XM, YM, -1, T + 1, WINDOW_R))
    # Klemmreiter-Schrauben
    for (x, y) in R_HOLES:
        C(b, cyl(x, y, -1, T + 1, M4 / 2.0))
    # Langloecher
    r = M4_SLOT / 2.0
    C(b, box(XR0 - 1, XW + 1, YS - r, YS + r, ZB_MIN, ZB_MAX))
    for z in (ZB_MIN, ZB_MAX):
        C(b, cylp((XR0 - 1, YS, z), (XW + 1, YS, z), r))
    C(b, box(XS - r, XS + r, YT_IN - 1, YT_OUT + 1, ZB_MIN, ZB_MAX))
    for z in (ZB_MIN, ZB_MAX):
        C(b, cylp((XS, YT_IN - 1, z), (XS, YT_OUT + 1, z), r))
    # Skala: Striche alle 2 mm, lang bei 20 und 30
    z = 14
    while z <= 32:
        L = 4.5 if z in (20, 30) else 2.5
        C(b, box(XR0 - 0.1, XR0 + 0.4, YS + 4.6, YS + 4.6 + L, z - 0.3, z + 0.3))
        C(b, box(XS + 4.6, XS + 4.6 + L, YT_OUT - 0.4, YT_OUT + 0.1, z - 0.3, z + 0.3))
        z += 2
    return b


def engrave_scale(b, sign):
    """Zahlen 20 und 30 auf der Aussenseite der Seitenwange (nach dem Spiegeln aufrufen)."""
    x_face = sign * XR0 if sign > 0 else -XR0
    # Betrachter schaut von aussen auf die Wange: oben = +y, rechts = +z (links) bzw. -z (rechts)
    ndir = (-1.0, 0, 0) if sign > 0 else (1.0, 0, 0)
    udir = (0, 0, 1.0) if sign > 0 else (0, 0, -1.0)
    for val in (20, 30):
        txt = str(val)
        total = 2 * 2.2 + 0.9
        z0 = val - total / 2.0 if sign > 0 else val + total / 2.0
        engrave_text(b, txt, (x_face, YS + 10.2, z0), udir, (0, 1.0, 0), ndir)
    return b


def part_schlitten(zb=26.0):
    xi, yi = idler_pos()
    zp = zp_of(zb)
    yw0 = yi + RT + 3.0
    # Platte
    b = box(XW, XE, YM - 22.5, YT_IN, zp, zp + PT)
    ear = cyl(xi, yi, zp, zp + PT, 9.5)
    if yi < YM - 22.5:
        U(ear, box(xi - 9.5, xi + 9.5, yi, YM - 22.4, zp, zp + PT))
    I(ear, box(XW, XE, YJ, YT_IN, zp - 1, zp + PT + 1))
    U(b, ear)
    # Fase an den Anlagekanten der Vorderseite (Elefantenfuss)
    halfspace_cut(b, (XW + 0.6, 0, zp + PT), (-1, 0, 1))
    halfspace_cut(b, (0, YT_IN - 0.6, zp + PT), (0, 1, 1))
    # Laschen
    U(b, box(XW, XW + FL, yw0 + 0.6, YT_IN, zp - FL_H, zp + 0.01))
    U(b, box(XW, XE, YT_IN - FL, YT_IN, zp - FL_H, zp + 0.01))
    # Laschenspitzen aussen anfasen (Kehle am Wangenfuss)
    halfspace_cut(b, (XW + 2.6, 0, zp - FL_H), (-1, 0, -1))
    halfspace_cut(b, (0, YT_IN - 2.6, zp - FL_H), (0, 1, -1))
    # Aussenecke der Laschen brechen
    C(b, obox(XW, YT_IN, zp, 1.5 * math.sqrt(2), 1.5 * math.sqrt(2), 60.0, 45.0))
    # Mittelloch und Motorschrauben (unten links entfaellt: dort sitzt die Rolle)
    C(b, cyl(XM, YM, zp - 1, zp + PT + 1, HOLE_R))
    for (sx, sy) in ((-1, 1), (1, 1), (1, -1)):
        C(b, cyl(XM + sx * NEMA, YM + sy * NEMA, zp - 1, zp + PT + 1, M3 / 2.0))
    # Klemmschrauben in Riemenhoehe, Muttern innen
    zc = zp - FL_H / 2.0
    C(b, cylp((XW - 1, YS, zc), (XW + FL + 1, YS, zc), M4 / 2.0))
    C(b, hexp((XW + FL - FL_NUT, YS, zc), (XW + FL + 0.01, YS, zc), M4_AF))
    C(b, cylp((XS, YT_IN - FL - 1, zc), (XS, YT_IN + 1, zc), M4 / 2.0))
    C(b, hexp((XS, YT_IN - FL - 0.01, zc), (XS, YT_IN - FL + FL_NUT, zc), M4_AF))
    # Achsstummel der Rolle
    U(b, cyl(xi, yi, zp - SHOULDER, zp + 0.01, 5.5))
    pin_len = BRG_W - 0.3
    U(b, cyl(xi, yi, zp - SHOULDER - pin_len + 0.5, zp - SHOULDER + 0.01, STUB / 2.0))
    U(b, cyl(xi, yi, zp - SHOULDER - pin_len, zp - SHOULDER - pin_len + 0.5, STUB / 2.0 - 0.4, STUB / 2.0))
    C(b, cyl(xi, yi, zp - 20, zp + PT + 1, M4 / 2.0))
    # Muttertasche von der Motorseite, Decke in zwei Brueckenstufen
    zf = zp + PT - M4_NH
    hx = hexz(xi, yi, zf, zp + PT + 0.01, M4_AF_DROP)
    C(b, hx)
    st = box(xi - M4 / 2.0, xi + M4 / 2.0, yi - 6, yi + 6, zf - 0.2, zf + 0.01)
    I(st, hexz(xi, yi, zf - 1, zf + 1, M4_AF_DROP))
    C(b, st)
    C(b, box(xi - M4 / 2.0, xi + M4 / 2.0, yi - M4 / 2.0, yi + M4 / 2.0, zf - 0.4, zf - 0.19))
    return b


def part_laufring():
    """Drucklage: Bund unten. z = 0 ist die Plattenseite."""
    b = cyl(0, 0, 0.6, TIRE_W - 0.6, RT)
    U(b, cyl(0, 0, 0, 0.61, RT - 0.6, RT))
    U(b, cyl(0, 0, TIRE_W - 0.61, TIRE_W, RT, RT - 0.6))
    C(b, cyl(0, 0, -1, SHELF + 0.01, 7.5))
    C(b, cyl(0, 0, SHELF, TIRE_W + 1, BRG_OD / 2.0))
    C(b, cyl(0, 0, TIRE_W - 0.5, TIRE_W + 0.01, BRG_OD / 2.0, BRG_OD / 2.0 + 0.5))
    return b


def part_kappe():
    b = cyl(0, 0, 0, CAP_T, 5.75)
    C(b, cyl(0, 0, -1, CAP_T + 1, M4 / 2.0))
    return b


def part_riser():
    """Sockel unter dem Riemenarm (Gondel-Koordinaten: Stiftspitze im Ursprung)."""
    z0, z1 = 11.0, 11.0 + RISER_H
    y0, y1 = 78.0, 101.0 + RISER_DY
    b = box(-17, 17, y0, y1, z0, z1)
    # Anschlagleiste hinter dem Armfuss
    U(b, box(-17, 17, 78.0 + RISER_DY - 4.0, 78.0 + RISER_DY - 0.2, z1 - 0.01, z1 + 1.5))
    for sx in (-1, 1):
        # untere Schrauben in die vorhandenen Muttern der Grundplatte (Kopf versenkt)
        C(b, cyl(9 * sx, 90.0, z0 - 1, z0 + 10.0, M4 / 2.0 + 0.1))
        C(b, cyl(9 * sx, 90.0, z0 + 10.0, z1 + 3, 4.3))
        # obere Schrauben fuer den Arm, Muttern von der Seite
        ya = 90.0 + RISER_DY
        C(b, cyl(9 * sx, ya, z1 - 9.0, z1 + 1, M4 / 2.0 + 0.1))
        zs1 = z1 - 2.4
        C(b, box(sx * (9 - 3.7), sx * 18, ya - 3.7, ya + 3.7, zs1 - 3.5, zs1))
    return b


# ----------------------------------------------------------------------------
# Referenzkoerper (nur fuer Kollisionspruefung und Ansicht)
# ----------------------------------------------------------------------------
def ref_motor(zb):
    zf = zp_of(zb) + PT
    b = box(XM - 21.15, XM + 21.15, YM - 21.15, YM + 21.15, zf, zf + 40.0)
    U(b, cyl(XM, YM, zf - 2.0, zf + 0.01, 11.0))
    U(b, cyl(XM, YM, zf - 24.0, zf, 2.5))
    return b


def ref_pulley(zb):
    p = PULLEYS[PULLEY]
    b = cyl(XM, YM, zb - 4.0, zb + 4.0, p['rb'] - 0.6)
    U(b, cyl(XM, YM, zb - 5.2, zb - 4.0, p['rf']))
    U(b, cyl(XM, YM, zb + 4.0, zb + 5.2, p['rf']))
    U(b, cyl(XM, YM, zb - 5.2 - 8.0, zb - 5.2, p['hub_r']))      # Nabe zur Tafel hin (aussen auf der Welle)
    return b


def idler_parts(zb):
    xi, yi = idler_pos()
    zp = zp_of(zb)
    flip = m_rot(180, (1, 0, 0))
    ring = xf(part_laufring(), flip, m_tr(xi, yi, zp - TIRE_GAP))
    zbr = zp - SHOULDER
    brg = cyl(xi, yi, zbr - BRG_W, zbr, 11.0)
    C(brg, cyl(xi, yi, zbr - BRG_W - 1, zbr + 1, 4.0))
    cap = xf(part_kappe(), flip, m_tr(xi, yi, zbr - BRG_W))
    head = cyl(xi, yi, zbr - BRG_W - CAP_T - 4.0, zbr - BRG_W - CAP_T, 3.6)
    return ring, brg, cap, head


def ref_screws(zb):
    """Koepfe und Schaefte, die zum Schlitten gehoeren."""
    zp = zp_of(zb)
    zc = zp - FL_H / 2.0
    out = []
    for (sx, sy) in ((-1, 1), (1, 1), (1, -1)):
        out.append(cyl(XM + sx * NEMA, YM + sy * NEMA, zp - 3.0, zp, 2.9))
    # Klemmschrauben M4x16: Kopf aussen auf der Wange
    s1 = cylp((XR0, YS, zc), (XR0 + 16.0, YS, zc), 2.0)
    U(s1, cylp((XR0 - 4.0, YS, zc), (XR0, YS, zc), 3.6))
    s2 = cylp((XS, YT_OUT, zc), (XS, YT_OUT - 16.0, zc), 2.0)
    U(s2, cylp((XS, YT_OUT + 4.0, zc), (XS, YT_OUT, zc), 3.6))
    return out, [s1, s2]


def ref_reiter_heads():
    return [cyl(x, y, T, T + 4.0, 3.6) for (x, y) in R_HOLES]


def ref_belt(zb, margin=0.5):
    """Raum, den der Riemen ueberstreicht: Gondelseite von senkrecht bis waagerecht, freies Ende ueber die Rolle."""
    p = PULLEYS[PULLEY]
    xi, yi = idler_pos()
    rmid = p['rb'] - 0.7
    z0, z1 = zb - 3.0 - margin, zb + 3.0 + margin
    zc, h = (z0 + z1) / 2.0, z1 - z0
    th_w = 1.4 + 2 * margin
    b = None
    for k in range(0, 19):
        th = 270.0 + 5.0 * k
        a = math.radians(th)
        tx, ty = XM + rmid * math.cos(a + math.pi / 2), YM + rmid * math.sin(a + math.pi / 2)
        L = 160.0
        seg = obox(tx + math.cos(a) * L / 2, ty + math.sin(a) * L / 2, zc, L, th_w, h, th)
        b = seg if b is None else U(b, seg)
    # freies Ende: vom Rad zur Rolle und dann senkrecht nach unten
    xr = xi + RT + 0.7
    U(b, box(xr - th_w / 2, xr + th_w / 2, yi - 160.0, yi, z0, z1))
    # Stueck Rad -> Rolle
    xa, ya = XM - rmid, YM
    L = math.hypot(xr - xa, yi - ya)
    ang = math.degrees(math.atan2(yi - ya, xr - xa))
    U(b, obox((xa + xr) / 2, (ya + yi) / 2, zc, L, th_w, h, ang))
    return b


# ----------------------------------------------------------------------------
# Zusammenbau, Pruefung
# ----------------------------------------------------------------------------
def existing(names):
    """Koerper aus dem offenen Design (Weltkoordinaten) als temporaere Kopien."""
    des = adsk.fusion.Design.cast(app.activeProduct)
    out = {}
    for o in des.rootComponent.allOccurrences:
        for b in o.bRepBodies:
            key = o.fullPathName + '/' + b.name
            for n in names:
                if n in key:
                    out[key] = tm.copy(b)
    return out


def check(verbose=False):
    rep = []
    base = part_sockel()
    env = existing(['30c_Klemmreiter:1', '00_REF_Rahmenprofil'])
    heads = ref_reiter_heads()
    fixed = [('Sockel', base)] + [(k.split('/')[0], v) for k, v in env.items()] + [('Reiterschraube', h) for h in heads]
    worst = 0.0
    for zb in (14.0, 18.0, 22.0, 26.0, 30.0, 33.0):
        car = part_schlitten(zb)
        mot = ref_motor(zb)
        pul = ref_pulley(zb)
        ring, brg, cap, head = idler_parts(zb)
        mscrews, clamps = ref_screws(zb)
        belt = ref_belt(zb)
        moving = [('Schlitten', car), ('Motor', mot), ('Rad', pul), ('Laufring', ring), ('Lager', brg), ('Kappe', cap), ('Achskopf', head)]
        moving += [('Motorschraube', s) for s in mscrews]
        for na, a in moving:
            for nb, b_ in fixed:
                v = ivol(a, b_)
                if v > 0.01:
                    rep.append('zb=%.0f  %s x %s: %.2f mm3' % (zb, na, nb, v))
                    worst = max(worst, v)
        # innerhalb des Schlittens
        inner = [('Schlitten', car), ('Rad', pul), ('Laufring', ring), ('Motorschraube', mscrews[0]), ('Motorschraube', mscrews[1]), ('Motorschraube', mscrews[2]), ('Klemmschraube', clamps[0]), ('Klemmschraube', clamps[1])]
        for i in range(len(inner)):
            for j in range(i + 1, len(inner)):
                na, a = inner[i]
                nb, b_ = inner[j]
                if na == nb or set((na, nb)) == set(('Schlitten', 'Klemmschraube')) or set((na, nb)) == set(('Schlitten', 'Motorschraube')):
                    continue
                v = ivol(a, b_)
                if v > 0.01:
                    rep.append('zb=%.0f  %s x %s: %.2f mm3' % (zb, na, nb, v))
                    worst = max(worst, v)
        # Motor gegen Rolle und Rad
        for na, a in (('Laufring', ring), ('Rad', pul)):
            v = ivol(mot, a)
            if v > 0.01:
                rep.append('zb=%.0f  Motor x %s: %.2f mm3' % (zb, na, v))
        # Riemen gegen alles ausser Rad und Laufring
        for na, a in fixed + [('Schlitten', car), ('Motor', mot), ('Kappe', cap), ('Achskopf', head)] + [('Motorschraube', s) for s in mscrews] + [('Klemmschraube', s) for s in clamps]:
            v = ivol(belt, a)
            if v > 0.01:
                rep.append('zb=%.0f  RIEMEN x %s: %.2f mm3' % (zb, na, v))
                worst = max(worst, v)
        # Klemmschrauben gegen Sockel (muessen frei im Langloch liegen)
        for s in clamps:
            sh = cp(s)
            v = ivol(sh, base)
            if v > 0.01:
                rep.append('zb=%.0f  Klemmschraube x Sockel: %.2f mm3 (Kopf liegt aussen an, Schaft im Langloch?)' % (zb, v))
    rep.append('groesste Durchdringung: %.2f mm3' % worst)
    return rep


def check_riser():
    rep = []
    r = part_riser()
    gond = existing(['50_Gondel_V2:1+'])
    arm_keys = ('15_Riemenarm', '16_Riemendeckel', '24_Riemenklemme')
    moved = []
    for k, b in gond.items():
        if any(a in k for a in arm_keys):
            moved.append((k, xf(tm.copy(b), m_tr(0, RISER_DY, RISER_H))))
    for k, b in gond.items():
        if any(a in k for a in arm_keys):
            continue
        v = ivol(r, b)
        if v > 0.01:
            rep.append('Sockel x %s: %.2f mm3' % (k, v))
        for mk, mb in moved:
            v = ivol(mb, b)
            if v > 0.01:
                rep.append('Arm(neu) %s x %s: %.2f mm3' % (mk.split('+')[-1], k, v))
    for mk, mb in moved:
        v = ivol(mb, r)
        if v > 0.01:
            rep.append('Arm(neu) %s x Sockel: %.2f mm3' % (mk.split('+')[-1], v))
    rep.append('Sockel-Pruefung fertig, %d Gondelkoerper' % len(gond))
    return rep


# ----------------------------------------------------------------------------
# Drucklage und STL
# ----------------------------------------------------------------------------
def to_bed(b):
    bb = bbox(b)
    return xf(b, m_tr(-bb[0], -bb[1], -bb[2]))


def print_parts():
    """(Name, Koerper in Drucklage, Anzahl)"""
    out = []
    for sign, tag in ((1, 'links'), (-1, 'rechts')):
        s = part_sockel()
        if sign < 0:
            mirror_x(s)
        engrave_scale(s, sign)
        out.append(('40_Sockel_%s' % tag, to_bed(s), 1))
        c = part_schlitten(26.0)
        if sign < 0:
            mirror_x(c)
        xf(c, m_rot(180, (1, 0, 0)))          # Motorseite auf das Bett
        out.append(('41_Motorschlitten_%s' % tag, to_bed(c), 1))
    out.append(('42_Laufring', to_bed(part_laufring()), 2))
    out.append(('43_Achskappe', to_bed(part_kappe()), 2))
    out.append(('44_Riemenarm_Sockel', to_bed(part_riser()), 1))
    return out


def write_stl(body, path):
    calc = body.meshManager.createMeshCalculator()
    calc.setQuality(adsk.fusion.TriangleMeshQualityOptions.VeryHighQualityTriangleMesh)
    mesh = calc.calculate()
    co = mesh.nodeCoordinatesAsDouble
    idx = mesh.nodeIndices
    n = len(idx) // 3
    with open(path, 'wb') as f:
        f.write(b'W-BOT Motorhalter V4'.ljust(80, b' '))
        f.write(struct.pack('<I', n))
        for t in range(n):
            pts = []
            for k in range(3):
                i = idx[3 * t + k]
                pts.append((co[3 * i] * 10.0, co[3 * i + 1] * 10.0, co[3 * i + 2] * 10.0))
            ux, uy, uz = (pts[1][0] - pts[0][0], pts[1][1] - pts[0][1], pts[1][2] - pts[0][2])
            vx, vy, vz = (pts[2][0] - pts[0][0], pts[2][1] - pts[0][1], pts[2][2] - pts[0][2])
            nx, ny, nz = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
            ln = (nx * nx + ny * ny + nz * nz) ** 0.5 or 1.0
            f.write(struct.pack('<3f', nx / ln, ny / ln, nz / ln))
            for p in pts:
                f.write(struct.pack('<3f', *p))
            f.write(b'\x00\x00')
    return n


def export_stl(folder):
    if not os.path.isdir(folder):
        os.makedirs(folder)
    res = []
    for name, b, n in print_parts():
        tri = write_stl(b, os.path.join(folder, name + '.stl'))
        bb = bbox(b)
        res.append('%-28s %6.1f x %6.1f x %5.1f mm  %5.1f cm3  %6d Dreiecke  x%d' % (name, bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2], b.volume, tri, n))
    return res


def export_view(folder, zb=26.0):
    """Zusammenbau links als einzelne STLs in Weltlage (fuer Bilder)."""
    if not os.path.isdir(folder):
        os.makedirs(folder)
    ring, brg, cap, head = idler_parts(zb)
    ms, cl = ref_screws(zb)
    parts = [('sockel', engrave_scale(part_sockel(), 1)), ('schlitten', part_schlitten(zb)), ('motor', ref_motor(zb)), ('rad', ref_pulley(zb)),
             ('laufring', ring), ('lager', brg), ('kappe', cap), ('achskopf', head), ('riemen', ref_belt(zb, 0.0)),
             ('klemm1', cl[0]), ('klemm2', cl[1])]
    for k, v in existing(['30c_Klemmreiter:1', '00_REF_Rahmenprofil']).items():
        parts.append((k.split(':')[0].replace('/', '_'), v))
    for nm, b in parts:
        write_stl(b, os.path.join(folder, 'view_%s.stl' % nm))
    return [p[0] for p in parts]


# ----------------------------------------------------------------------------
# In das Design schreiben
# ----------------------------------------------------------------------------
TOP = '60_Motorhalter_V4'


def _new_comp(parent, name):
    occ = parent.occurrences.addNewComponent(adsk.core.Matrix3D.create())
    occ.component.name = name
    return occ


def _add_bodies(comp, bodies):
    bf = comp.features.baseFeatures.add()
    bf.startEdit()
    res = []
    for nm, b in bodies:
        nb = comp.bRepBodies.add(b, bf)
        nb.name = nm
        res.append(nb)
    bf.finishEdit()
    return res


def commit(zb=26.0):
    des = adsk.fusion.Design.cast(app.activeProduct)
    root = des.rootComponent
    for o in list(root.occurrences):
        if o.component.name == TOP:
            o.deleteMe()
    top = _new_comp(root, TOP)
    n = 0
    for sign, tag in ((1, 'links'), (-1, 'rechts')):
        ring, brg, cap, head = idler_parts(zb)
        items = [
            ('40_Sockel_%s' % tag, part_sockel()),
            ('41_Motorschlitten_%s' % tag, part_schlitten(zb)),
            ('42_Laufring_%s' % tag, ring),
            ('43_Achskappe_%s' % tag, cap),
            ('REF_608ZZ_%s' % tag, brg),
            ('REF_NEMA17_%s' % tag, ref_motor(zb)),
            ('REF_Riemenrad_%s' % tag, ref_pulley(zb)),
        ]
        for nm, b in items:
            if sign < 0:
                mirror_x(b)
            if nm.startswith('40_'):
                engrave_scale(b, sign)
            occ = _new_comp(top.component, nm)
            _add_bodies(occ.component, [(nm, b)])
            n += 1
    occ = _new_comp(top.component, '44_Riemenarm_Sockel')
    _add_bodies(occ.component, [('44_Riemenarm_Sockel', part_riser())])
    return n + 1


def report():
    xi, yi = idler_pos()
    p = PULLEYS[PULLEY]
    out = ['Riemenrad %s: Rolle bei (%.1f | %.1f), Abstand zur Motorachse %.1f' % (PULLEY, xi, yi, math.hypot(xi - XM, yi - YM))]
    out.append('Motorachse (%.1f | %.1f), Riemen haengt bei x = %.1f' % (XM, YM, xi + RT + 0.7))
    return out
