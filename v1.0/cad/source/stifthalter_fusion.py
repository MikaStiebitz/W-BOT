# -*- coding: utf-8 -*-
"""W-BOT: Stifthalter mit Bajonett, Einstelllehre und Stiftgarage (D-059, 2026-11-27).

Bisher klemmt eine M3 IM Trommelinneren den Stift direkt im Schlitten; die Tiefe wird mit einer 5-mm-Lehre unter
der Gondel eingestellt. Wer die Kappe aufsetzen will, muss den Stift ausbauen und danach neu einstellen. Neu:

  45_Fassung (3x)       Huelse statt des Stifteinsatzes (21). Sie wird von vorn durch den Trommeldeckel in den
                        vorhandenen Schlitten (07) gesteckt, bis ihr Bund in der Fase des Schlittens sitzt, und mit der
                        vorhandenen Klemmschraube M3 fixiert (die Schraube schneidet sich in ein Kernloch der Huelse,
                        drueckt also NICHT auf den Stift). Vorn ueber dem Deckel traegt sie den Bajonettkopf.
  46_Stiftring (3x)     Wird einmal auf den Stift geklemmt (M3x8 + Mutter drueckt den Stift in ein V, passt fuer
                        15,8 bis 17,2 mm). Drei Nocken greifen in den Kopf der Fassung: einstecken, im Uhrzeigersinn
                        drehen, eine Rampe zieht den Ring auf den Kegelsitz (spielfrei, zentriert, immer gleich tief).
  47_Einstelllehre (1x) Stift mit der Spitze nach unten hineinstellen, Ring faellt auf denselben Kegelsitz wie im
                        Kopf, M3 anziehen. Die Spitze steht auf einer M4x16: eine Umdrehung verstellt die Tiefe
                        aller Stifte um 0,7 mm (Nennmass = 2 Umdrehungen herausgedreht).
  48_Stiftgarage (1x)   Drei Becher, jeder klemmt eine Kappe mit einer M4x16 in ein V (Kappen 14 bis 20 mm, Laenge
                        egal). Der Stift wird zum Parken einfach in seine Kappe gesteckt; die Kappe bleibt im Becher.

Nichts Vorhandenes wird neu gedruckt, die Trommel bleibt zu. Laeuft IN Fusion. Koordinaten der Stiftteile
schlittenlokal: Stiftachse im Ursprung, +x zeigt von der Trommelachse weg, w = z = Hoehe ueber der Unterkante des
Schlittens. gondola_v2_fusion.place_schlitten() und drum_to_world() bringen sie in die Welt.
"""
import importlib.util
import math
import os

import adsk.core
import adsk.fusion

_HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(_HERE, name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


g = _load('gondola_v2_fusion')
box, cyl, cylp, obox, C, U, I, cp, xf = g.box, g.cyl, g.cylp, g.obox, g.C, g.U, g.I, g.cp, g.xf
F = g.F

# ----------------------------------------------------------------------------
# Parameter
# ----------------------------------------------------------------------------
PEN_D = 16.9              # Lumocolor 351 (Annahme, nur fuer die Referenz; geklemmt wird einstellbar)
PEN_L = 140.0             # Spitze bis Stiftende (Annahme, nur Referenz)
TIP_W = g.Z_CAR_DN        # Spitze so weit unter der Schlittenunterkante (55,5: 1,5 mm Reserve bis zum Festanschlag)

# Fassung
T_RO = 9.4                # Huelse aussen (Schlittenbohrung 19,0; alter Einsatz 18,9)
T_RI = 8.7                # Huelse innen (Stift bis 17,2)
T_W0 = 0.0                # Unterkante = Unterkante Schlitten (taucht nicht in das Loch der unteren Trommelscheibe)
SH_R = 9.75               # Bund, sitzt in der 45-Grad-Fase oben im Schlitten (muss durch das 20er-Loch im Deckel)
PILOT_D = 2.7             # Kernloch fuer die Klemmschraube M3 des Schlittens
PILOT_W = g.CAR_H - 5.0   # Hoehe der Klemmschraube im Schlitten
HD_W0, HD_W1 = 54.0, 64.2  # Kopf (Deckel-Oberseite im CAD 103, real bis 105,7; Kopfunterkante am Festanschlag 108)
HD_RO = 13.5              # Kopf aussen (Servotraeger 14,2 von der Achse des mittleren Stifts)
HD_RI = 11.0              # Kopf innen
GR_R = 12.7               # Nutgrund (Aussenhaut 0,8)
SEAT_W0 = 56.0            # hier beginnt der 45-Grad-Sitzkegel an der Huelsenbohrung
SEAT_K = T_RI - SEAT_W0   # Kegel: r - w = SEAT_K

# Bajonett. Winkel mathematisch (0 = +x = von der Trommelachse weg), Blick von vorn auf die Gondel.
LOCK = (96.0, 192.0, 288.5)  # Lage der Nocken, wenn der Ring im Nennmass fest sitzt (vorn bleibt frei fuer die Klemmschraube)
LUG_W = (22.0, 32.0, 22.0)   # Nockenbreite: eine breite, zwei schmale -> der Ring passt nur in einer Stellung
ENTRY = 40.0                 # so weit vor dem Festsitz (gegen den Uhrzeigersinn) wird eingesteckt (0,6 mm Luft)
OVER = 20.0                  # so weit laesst sich ueber den Nennsitz hinaus drehen (Toleranzreserve 0,3 mm)
SLOT_CL = 1.5                # Luft der Einsteckschlitze je Seite (Grad)
SLOPE = 0.015                # Rampe mm je Grad (3,7 Grad Steigung bei r 11,8: selbsthemmend)
STEP = 5.0                   # Rampe als Treppe, Stufe 0,075 mm
W_L = 61.2                   # Oberseite der Nocken (Mitte) = Rampenhoehe im Nennsitz
LUG_R = 12.5                 # Nocken aussen
LUG_CL = 0.15                # Nockenunterseite bleibt so viel ueber dem Kegel (der Ring sitzt nur mit der Nase)

# Stiftring
SL_R = 10.8               # Huelse des Rings im Kopf
RN_R0 = 10.1              # ab hier traegt die Nase auf dem Kegel (darunter plane Druckflaeche)
RB_R = 9.2                # Bohrung (laesst dem Stift Platz, das V zentriert)
V_R = 8.35                # Abstand der zwei V-Flaechen von der Achse
V_DEG = 50.0              # V-Flaechen bei 180 +- V_DEG (gegenueber der Schraube)
RG_W0 = HD_W1 + 0.3       # Griff beginnt 0,3 ueber dem Kopfrand (der Ring sitzt auf dem Kegel, nicht auf dem Rand)
RG_W1 = RG_W0 + 6.5       # Oberkante Ring
RG_R = HD_RO              # Griff aussen
BOSS_X = 14.6             # Auflageflaeche fuer den Kopf der M3x8
BOSS_HW = 4.0
NUT_X0 = 10.4             # Mutterschlitz M3 (von oben einschieben)
SC_W = 64.5               # Achse der Klemmschraube: im Kopf, der dafuer vorn ausgeschnitten ist (Stift muss nur 122 mm lang sein)
BOSS_W0 = SL_R - SEAT_K   # Unterkante des Schraubenauges (45 Grad ab der Huelse)
CUT_W = BOSS_W0 - 0.4     # Ausschnitt im Kopf (und in der Lehre) bis hier herunter
CUT_HALF = math.degrees(math.asin(BOSS_HW / HD_RI)) + 2.0
CUT_A0, CUT_A1 = -OVER - CUT_HALF, ENTRY + CUT_HALF

# Einstelllehre
GA_RI = 9.3
GA_RO = 11.3
GA_SCREW = 16.0           # M4x16
GA_TURNS = 2.0            # Nennmass: so viele Umdrehungen herausgedreht
GA_PITCH = 0.7
GA_FOOT_R = 22.0

# Stiftgarage
CUP_PITCH = 30.0
CUP_RI = 11.5
CUP_RO = 13.5
CUP_H = 26.0
CUP_FLOOR = 2.4
CUP_V = 9.2               # V-Flaechen: Kappen 14 bis 20 mm
CUP_SC_Z = 9.0            # Hoehe der Klemmschraube (nahe am geschlossenen Kappenende)
PLATE_T = 4.0             # wie der Sockel des Motorhalters: M4x16 in den Klemmreiter 30c
PLATE_H = 50.0
PLATE_HOLES = 60.0        # Lochabstand des Klemmreiters 30c


# ----------------------------------------------------------------------------
# Helfer
# ----------------------------------------------------------------------------
def cone_above(k, r0, r1, wtop):
    """Alles ueber dem 45-Grad-Kegel r - w = k, zwischen den Radien 0..r1 (Kegel beginnt bei r0), bis wtop."""
    b = cyl(0, 0, r0 - k, r1 - k, r0, r1)
    if wtop > r1 - k + 1e-6:
        U(b, cyl(0, 0, r1 - k, wtop, r1))
    return b


def cyl_ch(w0, w1, r, cb=0.0, ct=0.0):
    """Zylinder mit Fase unten (cb) und oben (ct)."""
    b = cyl(0, 0, w0 + cb, w1 - ct, r)
    if cb > 0:
        U(b, cyl(0, 0, w0, w0 + cb, r - cb, r))
    if ct > 0:
        U(b, cyl(0, 0, w1 - ct, w1, r, r - ct))
    return b


def sector(a0, a1, w0, w1, R=40.0):
    return g.wedge(0, 0, a0, a1, R, w0, w1)


def steps(a_lo, a_hi, a_ref):
    """Treppenstufen zwischen a_lo und a_hi. Raster: Stufenmitten bei a_ref + n * STEP. Liefert (a0, a1, hoehe)."""
    out = []
    n = int(math.floor((a_lo - a_ref) / STEP + 0.5))
    while True:
        mid = a_ref + n * STEP
        a0, a1 = max(a_lo, mid - STEP / 2.0), min(a_hi, mid + STEP / 2.0)
        if a0 >= a_hi - 1e-6:
            break
        if a1 > a0 + 1e-6:
            out.append((a0, a1, W_L + SLOPE * (mid - a_ref)))
        n += 1
    return out


def seat_w():
    """Hoehe, auf der der Bund (SH_R) in der Fase des Schlittens aufsitzt."""
    return g.CAR_H - 1.4 + SH_R - F['pen_bore'] / 2.0


def v_cut(cx, cy, r_bore, v_r, mid_deg, w0, w1):
    """Bohrung mit V: Kreis r_bore, auf der Seite mid_deg durch zwei Flaechen im Abstand v_r begrenzt."""
    b = cyl(cx, cy, w0, w1, r_bore)
    for th in (mid_deg - V_DEG, mid_deg + V_DEG):
        n = (math.cos(math.radians(th)), math.sin(math.radians(th)))
        I(b, g.half(cx + v_r * n[0], cy + v_r * n[1], th + 90.0, w0 - 1, w1 + 1))
    return b


# ----------------------------------------------------------------------------
# Teile
# ----------------------------------------------------------------------------
def part_fassung():
    """Huelse mit Bajonettkopf. Druck kopfueber (Kopfrand auf dem Bett), ohne Stuetzen."""
    ws = seat_w()
    d = SH_R - T_RO
    b = cyl_ch(T_W0, HD_W0 + 0.01, T_RO, cb=0.4)
    U(b, cyl(0, 0, ws - d, ws, T_RO, SH_R), cyl(0, 0, ws, ws + 0.75, SH_R), cyl(0, 0, ws + 0.75, ws + 0.75 + d, SH_R, T_RO))
    U(b, cyl_ch(HD_W0, HD_W1, HD_RO, cb=0.8, ct=0.3))
    C(b, cyl(0, 0, T_W0 - 1, SEAT_W0 + 0.01, T_RI))
    C(b, cone_above(SEAT_K, T_RI, HD_RI, HD_W1 + 1))
    C(b, cyl(0, 0, HD_W1 - 0.5, HD_W1 + 0.01, HD_RI, HD_RI + 0.51))          # Einfuehrfase am Rand
    for L, lw in zip(LOCK, LUG_W):
        e0, e1 = L + ENTRY - lw / 2.0 - SLOT_CL, L + ENTRY + lw / 2.0 + SLOT_CL
        k = cone_above(SEAT_K, HD_RI - 0.3, GR_R, HD_W1 + 1)                 # Einsteckschlitz, oben offen
        C(b, I(k, sector(e0, e1, 50, 70)))
        stop = L - OVER - lw / 2.0 - SLOT_CL
        for a0, a1, h in steps(stop, e0, L):                                 # Nut unter der Rampe
            k = cone_above(SEAT_K, HD_RI - 0.3, GR_R, h)
            C(b, I(k, sector(a0 - 0.05, a1 + 0.05, 50, 70)))
    a = math.radians(g.CAR_SCREW)
    C(b, cylp((7.5 * math.cos(a), 7.5 * math.sin(a), PILOT_W), (10.5 * math.cos(a), 10.5 * math.sin(a), PILOT_W), PILOT_D / 2.0))
    # Ausschnitt vorn im Kopf: hier dreht das Schraubenauge des Rings. Beim Einbau zeigt er von der Trommelmitte weg,
    # dann liegt das Kernloch vor der Klemmschraube des Schlittens.
    C(b, sector(CUT_A0, CUT_A1, CUT_W, HD_W1 + 1))
    return b


def part_stiftring():
    """Klemmring mit drei Nocken. Druck aufrecht (Nase auf dem Bett), ohne Stuetzen."""
    w0 = RN_R0 - SEAT_K
    b = cyl(0, 0, w0, SL_R - SEAT_K, RN_R0, SL_R)
    U(b, cyl(0, 0, SL_R - SEAT_K, RG_W0 + 0.01, SL_R))
    grip = cyl_ch(RG_W0, RG_W1, RG_R, ct=0.6)
    I(grip, cyl(0, 0, RG_W0, RG_W0 + 12.0, SL_R, SL_R + 12.0))              # Unterseite 45 Grad: druckt ohne Stuetzen
    U(b, grip)
    boss = box(9.5, BOSS_X, -BOSS_HW, BOSS_HW, BOSS_W0, RG_W1)              # Schraubenauge, reicht in den Kopf hinunter
    I(boss, cyl(0, 0, BOSS_W0, BOSS_W0 + 24.0, SL_R, SL_R + 24.0))
    U(b, boss)
    kl = SEAT_K - LUG_CL
    for a_k, lw in zip(LOCK, LUG_W):
        for a0, a1, h in steps(a_k - lw / 2.0, a_k + lw / 2.0, a_k):
            lo = a0 - 0.05 if a0 > a_k - lw / 2.0 + 1e-6 else a0
            hi = a1 + 0.05 if a1 < a_k + lw / 2.0 - 1e-6 else a1
            p = I(cyl(0, 0, SL_R - kl - 0.5, h, LUG_R), sector(lo, hi, 50, 70))
            I(p, cyl(0, 0, SL_R - kl, SL_R - kl + 6.0, SL_R, SL_R + 6.0))   # Unterseite 45 Grad
            U(b, p)
    C(b, v_cut(0, 0, RB_R, V_R, 180.0, w0 - 1, RG_W1 + 1))
    C(b, cylp((7.0, 0, SC_W), (BOSS_X + 1, 0, SC_W), F['m3'] / 2.0))
    C(b, box(NUT_X0, NUT_X0 + F['m3_nh'], -F['m3_slot'] / 2.0, F['m3_slot'] / 2.0, SC_W - 2.95, RG_W1 + 1))
    for deg in range(40, 321, 20):                                           # Griffrillen
        x, y = (RG_R + 0.5) * math.cos(math.radians(deg)), (RG_R + 0.5) * math.sin(math.radians(deg))
        C(b, cyl(x, y, RG_W0 + 3.2, RG_W1 + 1, 1.3))
    return b


def ga_levels():
    """Hoehen der Lehre (w wie am Stift: Kegelsitz oben, Spitze unten)."""
    tip_nom = -TIP_W
    tip_seat = tip_nom + GA_TURNS * GA_PITCH        # Schraube ganz eingedreht
    ceil = tip_seat - GA_SCREW                      # Kopfauflage
    bottom = ceil - 4.0 - 5 * GA_PITCH - 0.5        # Kopf 4 mm + 5 Umdrehungen Stellweg
    floor = tip_nom - 2.5                           # Boden des Stiftraums
    return dict(tip_nom=tip_nom, tip_seat=tip_seat, ceil=ceil, bottom=bottom, floor=floor,
                top=HD_RI - SEAT_K, nut0=floor - 8.0, nut1=floor - 4.4)


def part_einstelllehre():
    """Lehre fuer den Stiftring. Druck stehend (Fuss auf dem Bett)."""
    Z = ga_levels()
    b = cyl(0, 0, Z['bottom'], Z['top'], GA_RO)
    fl = HD_RO - GA_RO
    U(b, cyl(0, 0, Z['top'] - fl, Z['top'], GA_RO, HD_RO))                   # oben auf Kopfdurchmesser
    U(b, cyl_ch(Z['bottom'], Z['bottom'] + 3.0, GA_FOOT_R, ct=1.0))
    U(b, cyl(0, 0, Z['bottom'] + 3.0, Z['bottom'] + 3.0 + 6.0, GA_RO + 6.0, GA_RO))
    C(b, cyl(0, 0, Z['floor'], GA_RI - SEAT_K + 0.01, GA_RI))
    C(b, cone_above(SEAT_K, GA_RI, HD_RI + 0.01, Z['top'] + 1))
    C(b, cyl(0, 0, Z['bottom'] - 1, Z['ceil'], 4.2))                         # Kopf der M4
    C(b, cyl(0, 0, Z['ceil'] - 0.5, Z['nut0'] + 0.5, F['m4'] / 2.0))
    C(b, cyl(0, 0, Z['nut1'] - 0.5, Z['floor'] + 0.5, 1.85))                 # 3,7: Gewinde schneidet sich ein, haelt die Stellung
    C(b, box(-F['m4_af'] / 2.0, F['m4_af'] / 2.0, -4.2, 20, Z['nut0'], Z['nut1']))   # Mutter M4 von der Seite
    C(b, box(-20, 20, -3.5, 3.5, Z['floor'] + 0.5, Z['floor'] + 28.0))       # zwei Fenster: Spitze sichtbar
    C(b, sector(-CUT_HALF - 3.0, CUT_HALF + 3.0, CUT_W, Z['top'] + 1))        # Platz fuer das Schraubenauge des Rings
    return b


def part_stiftgarage():
    """Drei Kappenbecher an einer Rueckwand. Lokal: Becherachsen entlang z, Rueckwand bei -y. Druck stehend."""
    yb = -(CUP_RO - 1.0)
    w = CUP_PITCH + CUP_RO + 2.5
    b = box(-w, w, yb - PLATE_T, yb, 0, PLATE_H)
    boss_y = CUP_RI + 1.6 + F['m4_nh'] + 2.0
    for i in (-1, 0, 1):
        cx = i * CUP_PITCH
        U(b, cyl(cx, 0, 0, CUP_H, CUP_RO), box(cx - CUP_RO, cx + CUP_RO, yb - 0.01, 0, 0, CUP_H))
        U(b, box(cx - 6.5, cx + 6.5, 6.0, boss_y, 0, CUP_SC_Z + 7.0))
    for i in (-1, 0, 1):
        cx = i * CUP_PITCH
        C(b, v_cut(cx, 0, CUP_RI, CUP_V, 270.0, CUP_FLOOR, CUP_H + 1))
        C(b, cyl(cx, 0, CUP_H - 1.0, CUP_H + 0.01, CUP_RI - 0.3, CUP_RI + 0.71))      # Einfuehrfase
        C(b, cyl(cx, 0, -1, CUP_FLOOR + 1, 3.0))                                       # Kappe von unten herausdruecken
        C(b, cylp((cx, 4.0, CUP_SC_Z), (cx, boss_y + 1, CUP_SC_Z), F['m4'] / 2.0))
        n0 = CUP_RI + 1.6
        C(b, box(cx - F['m4_af'] / 2.0 - 0.05, cx + F['m4_af'] / 2.0 + 0.05, n0, n0 + F['m4_nh'], -1, CUP_SC_Z + 3.7))
    for sx in (-1, 1):
        C(b, cylp((sx * PLATE_HOLES / 2.0, yb - PLATE_T - 1, PLATE_H - 10.0), (sx * PLATE_HOLES / 2.0, yb + 1, PLATE_H - 10.0), F['m4'] / 2.0))
    return b


# ----------------------------------------------------------------------------
# Referenzen
# ----------------------------------------------------------------------------
def ref_pen():
    z0 = -TIP_W
    r = PEN_D / 2.0
    p = cyl(0, 0, z0, z0 + 2, 0.9)
    U(p, cyl(0, 0, z0 + 2, z0 + 7, 0.9, 6.15), cyl(0, 0, z0 + 7, z0 + 25, 6.15, r), cyl(0, 0, z0 + 25, z0 + PEN_L, r))
    return p


def pen_shift():
    """So weit drueckt die Schraube den Nennstift im V aus der Mitte (+x)."""
    return (PEN_D / 2.0 - V_R) / math.cos(math.radians(V_DEG))


def ref_ring_screw():
    """M3x8 mit Mutter im Stiftring; die Spitze liegt am Stift an."""
    tip = pen_shift() + PEN_D / 2.0
    s = cylp((tip, 0, SC_W), (tip + 8.0, 0, SC_W), 1.5)
    U(s, cylp((tip + 8.0, 0, SC_W), (tip + 11.0, 0, SC_W), 2.75))
    U(s, g.hexx(NUT_X0 + 0.15, NUT_X0 + 2.55, 0, SC_W, 5.5))
    return s


def ref_carriage_screw():
    """Die vorhandene Klemmschraube M3x12 des Schlittens: Spitze im Kernloch der Fassung."""
    a = math.radians(g.CAR_SCREW)
    c, s = math.cos(a), math.sin(a)
    b = cylp((T_RI * c, T_RI * s, PILOT_W), ((T_RI + 12.0) * c, (T_RI + 12.0) * s, PILOT_W), 1.5)
    U(b, cylp(((T_RI + 12.0) * c, (T_RI + 12.0) * s, PILOT_W), ((T_RI + 15.0) * c, (T_RI + 15.0) * s, PILOT_W), 2.75))
    return b


def ref_gauge_screw(turns=GA_TURNS):
    Z = ga_levels()
    tip = Z['tip_seat'] - turns * GA_PITCH
    s = cyl(0, 0, tip - GA_SCREW, tip, 2.0)
    U(s, cyl(0, 0, tip - GA_SCREW - 4.0, tip - GA_SCREW, 3.5))
    U(s, g.hexz(0, 0, Z['nut0'] + 0.2, Z['nut0'] + 3.4, 7.0))
    return s


def build():
    g.set_fits('04')
    try:
        return dict(fassung=part_fassung(), ring=part_stiftring(), lehre=part_einstelllehre(), garage=part_stiftgarage())
    finally:
        g.set_fits('08')


# ----------------------------------------------------------------------------
# Pruefung
# ----------------------------------------------------------------------------
def check(slots=(-70, -66, -60, -45, -30, -15, 0, 15, 30, 45, 60, 66, 70), limit=0.02, deck=2.7):
    """Passung der neuen Teile untereinander und Kollision gegen die Gondel in allen Stellungen. deck = so viel
    sitzen Trommeldeckel und Servotraeger real hoeher als im CAD (2,0 +- 0,7; geprueft wird 0 und deck)."""
    new = build()
    worst = {}

    def note(a, b, v, tag):
        if v > limit:
            if (a, b) not in worst or worst[(a, b)][0] < v:
                worst[(a, b)] = (v, tag)

    up = lambda b, dz: xf(cp(b), g.m_tr(0, 0, dz))
    rot = lambda b, deg: xf(cp(b), g.m_rot(deg))
    g.set_fits('04')
    car = g.part_schlitten()
    g.set_fits('08')
    fas, ring = new['fassung'], new['ring']
    # 1. Passung in sich (schlittenlokal)
    note('45_Fassung', '07_Stiftschlitten', g.ivol(up(fas, 0.03), car), 'Sitz im Schlitten')
    note('45_Fassung', 'REF_Lumocolor', g.ivol(fas, ref_pen()), 'Stift in der Huelse')
    note('46_Stiftring', '45_Fassung', g.ivol(up(rot(ring, STEP), 0.03), fas), 'eine Stufe vor dem Festsitz')
    for lift in (0.03, 1.5, 3.0, 5.0, 8.0):
        note('46_Stiftring', '45_Fassung', g.ivol(up(rot(ring, ENTRY), lift), fas), 'einstecken, %.1f ueber dem Sitz' % lift)
    for deg in (ENTRY - 10, ENTRY - 20, 15.0, 10.0):
        note('46_Stiftring', '45_Fassung', g.ivol(up(rot(ring, deg), 0.03), fas), 'drehen, %d Grad vor dem Festsitz' % deg)
    wrong = [g.ivol(up(rot(ring, ENTRY + t), 3.0), fas) for t in (LOCK[1] - LOCK[0], LOCK[2] - LOCK[0])]
    lehre = new['lehre']
    note('46_Stiftring', '47_Einstelllehre', g.ivol(up(ring, 0.03), lehre), 'Ring in der Lehre')
    note('REF_Lumocolor', '47_Einstelllehre', g.ivol(ref_pen(), lehre), 'Stift in der Lehre')
    # 2. gegen die Gondel
    parts = g.build_mixed()
    rs = _load('revolver_servo_gross_fusion')
    rnew = rs.build()
    w = g.drum_to_world
    old_fix, old_drum = [], []
    for name, d in parts.items():
        if name == '03b_Klemmbacke':
            continue
        for b in d.get('fix', []):
            old_fix.append((name, b))
        for b in d.get('drum', []):
            old_drum.append((name, b))
            if name == '06_Trommel_oben':
                old_drum.append((name + ' (real)', up(b, deck)))
    for dk in (0.0, deck):
        sh, hv = rs.pose(rs.DZ_REAL, dk, 0.0)
        old_drum.append(('27_Servotraeger', up(rnew['traeger'], dk)))
        old_drum.append(('REF_Servo_A_gross', up(rs.ref_servo(), hv)))
        for b in rs.ref_schrauben(hv - dk):
            old_drum.append(('REF_Schrauben_Traeger', up(b, dk)))
        old_fix.append(('28_Antriebswelle', w(up(rnew['welle'], sh), 0.0)))
    old_fix.append(('03c_Keilfassung', w(cp(rnew['fassung']), 0.0)))

    def placed(k, cb, ring_deg=0.0):
        out = [('45_Fassung', g.place_schlitten(fas, k, cb)),
               ('46_Stiftring', g.place_schlitten(rot(ring, ring_deg), k, cb)),
               ('REF_Schraube_Stiftring', g.place_schlitten(rot(ref_ring_screw(), ring_deg), k, cb))]
        return out

    # neue Teile gegen alles, was mit der Trommel dreht (einmal), in allen Hoehen und beim Einstecken
    for i, k in enumerate(g.SLOTS):
        for cb in (g.Z_D1T, g.Z_CAR_DN, g.Z_CAR_UP):
            for rd in (0.0, ENTRY, -OVER):
                for an, ab in placed(k, cb, rd):
                    for bn, bb in old_drum:
                        note(an, bn, g.ivol(ab, bb), 'Trommel, Stift %d, Schlitten %.1f, Ring %+d' % (i + 1, cb, rd))
                    for j, k2 in enumerate(g.SLOTS):
                        if j != i:
                            for bn, bb in placed(k2, g.Z_CAR_UP, ENTRY) + [('07_Stiftschlitten', g.place_schlitten(car, k2, g.Z_CAR_UP))]:
                                note(an, bn, g.ivol(ab, bb), 'Nachbarstift %d/%d' % (i + 1, j + 1))
    # neue Teile gegen alles Feste, je Stellung; an den drei Stationen auch mit abgesenktem Stift
    for s in slots:
        down = {60.0: 0, 0.0: 1, -60.0: 2}.get(float(s))
        states = [None] if down is None else [None, down]
        for st in states:
            for i, k in enumerate(g.SLOTS):
                cbs = (g.Z_D1T, g.Z_CAR_DN) if st == i else (g.Z_CAR_UP,)
                for cb in cbs:
                    for an, ab in placed(k, cb):
                        aw = w(ab, s)
                        for bn, bb in old_fix:
                            note(an, bn, g.ivol(aw, bb), 'dreh %+d, Stift %d bei %.1f' % (s, i + 1, cb))
    msgs = ['KOLLISION %-24s x %-26s %8.2f mm3  (%s)' % (k[0], k[1], v, tag) for k, (v, tag) in sorted(worst.items(), key=lambda kv: -kv[1][0])]
    msgs = msgs or ['keine Kollisionen']
    msgs.append('falsche Stellung (um eine oder zwei Nocken versetzt) sperrt: %.1f / %.1f mm3 Ueberdeckung' % (wrong[0], wrong[1]))
    return msgs


def report():
    new = build()
    Z = ga_levels()
    out = ['Fassung: Huelse %.1f/%.1f, Bund r %.2f sitzt bei w %.2f, Kernloch w %.1f bei %d Grad, Kopf w %.1f..%.1f r %.1f'
           % (2 * T_RI, 2 * T_RO, SH_R, seat_w(), PILOT_W, g.CAR_SCREW, HD_W0, HD_W1, HD_RO),
           'Kopfunterkante: Festanschlag z %.1f, Stift unten z %.1f, Stift oben z %.1f (Deckel CAD %.1f, real bis %.1f)'
           % (g.Z_D1T + HD_W0, g.Z_CAR_DN + HD_W0, g.Z_CAR_UP + HD_W0, g.Z_D2T, g.Z_D2T + 2.7),
           'Bajonett: Nocken r %.1f in Nut r %.1f, Oberseite w %.2f, Steg unter dem Rand %.2f..%.2f mm dick, Drehweg %d + %d Grad'
           % (LUG_R, GR_R, W_L, HD_W1 - (W_L + SLOPE * (ENTRY - LUG_W[0] / 2.0)), HD_W1 - (W_L - SLOPE * (OVER + LUG_W[0] / 2.0)), ENTRY, OVER),
           'Ring: w %.2f..%.2f (z %.1f..%.1f bei Stift unten), Schraube bei w %.1f, Stift muss bis w %.1f reichen = %.0f mm ab Spitze, %.0f mm ueber dem Deckel (CAD)'
           % (RN_R0 - SEAT_K, RG_W1, g.Z_CAR_DN + RN_R0 - SEAT_K, g.Z_CAR_DN + RG_W1, SC_W, SC_W + 2.0, SC_W + 2.0 + TIP_W, g.Z_CAR_DN + SC_W + 2.0 - g.Z_D2T),
           'V-Klemmung: Stift %.1f sitzt %.2f aus der Mitte; passt von %.1f bis %.1f mm'
           % (PEN_D, pen_shift(), 2 * (7.0 + V_R / math.cos(math.radians(V_DEG))) / (1 + 1 / math.cos(math.radians(V_DEG))),
              2 * min(T_RI, (RB_R + V_R / math.cos(math.radians(V_DEG))) / (1 + 1 / math.cos(math.radians(V_DEG))))),
           'Lehre: Hoehe %.1f, Kegelsitz oben w %.2f, Spitze Nennmass w %.2f (%.0f Umdrehungen heraus), ganz eingedreht w %.2f'
           % (Z['top'] - Z['bottom'], Z['top'], Z['tip_nom'], GA_TURNS, Z['tip_seat'])]
    for k in ('fassung', 'ring', 'lehre', 'garage'):
        b = new[k]
        bb = g.bbox(b)
        out.append('%-8s vol %5.2f cm3  bbox %.1f %.1f %.1f .. %.1f %.1f %.1f' % (k, b.volume, bb[0], bb[1], bb[2], bb[3], bb[4], bb[5]))
    return out


# ----------------------------------------------------------------------------
# Drucklage, STL, Einbau in die Fusion-Datei
# ----------------------------------------------------------------------------
NAMES = (('45_Fassung_3x', 'fassung', True), ('46_Stiftring_3x', 'ring', False),
         ('47_Einstelllehre', 'lehre', False), ('48_Stiftgarage', 'garage', False))


def print_bodies():
    new = build()
    flip = g.m_rot(180, (1, 0, 0))
    res = []
    for name, key, fl in NAMES:
        b = xf(cp(new[key]), flip) if fl else cp(new[key])
        bb = g.bbox(b)
        xf(b, g.m_tr(-(bb[0] + bb[3]) / 2.0, -(bb[1] + bb[4]) / 2.0, -bb[2]))
        res.append((name, b))
    return res


def export_stl(folder):
    if not os.path.isdir(folder):
        os.makedirs(folder)
    res = []
    for name, b in print_bodies():
        tri = g.write_stl(b, os.path.join(folder, name + '.stl'))
        bb = g.bbox(b)
        res.append('%-20s %6.1f x %6.1f x %5.1f mm  %6.2f cm3  %6d Dreiecke' % (name, bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2], b.volume, tri))
    return res


ACC_X, ACC_Y = 150.0, -60.0     # Zubehoer (Lehre, Garage) steht im Modell rechts neben der Gondel


def _placed(new, slot=0.0, pen_down=1):
    w = g.drum_to_world
    fas, ring, scr, csc, pen = [], [], [], [], []
    for i, k in enumerate(g.SLOTS):
        cb = g.Z_CAR_DN if i == pen_down else g.Z_CAR_UP
        fas.append(w(g.place_schlitten(new['fassung'], k, cb), slot))
        ring.append(w(g.place_schlitten(new['ring'], k, cb), slot))
        scr.append(w(g.place_schlitten(ref_ring_screw(), k, cb), slot))
        csc.append(w(g.place_schlitten(ref_carriage_screw(), k, cb), slot))
    Z = ga_levels()
    t = g.m_tr(ACC_X, ACC_Y, -Z['bottom'])
    acc = [('47_Einstelllehre', [xf(cp(new['lehre']), t)]),
           ('REF_Lehre_M4x16', [xf(ref_gauge_screw(), t)]),
           ('REF_Lehre_Stift_mit_Ring', [xf(ref_pen(), t), xf(cp(new['ring']), t), xf(ref_ring_screw(), t)]),
           ('48_Stiftgarage', [xf(cp(new['garage']), g.m_tr(ACC_X + 90.0, ACC_Y, 0))])]
    return [('45_Fassung', fas), ('46_Stiftring', ring), ('REF_Schrauben_Stiftring', scr), ('REF_Schrauben_Schlitten', csc)], acc


def export_preview(folder, slot=0.0):
    if not os.path.isdir(folder):
        os.makedirs(folder)
    new = build()
    res = []
    gon, acc = _placed(new, slot)
    for name, bodies in gon + acc:
        b = cp(bodies[0])
        for o in bodies[1:]:
            U(b, cp(o))
        res.append('%s %d' % (name, g.write_stl(b, os.path.join(folder, name + '.stl'))))
    # ein Satz schlittenlokal fuer Schnittbilder
    g.set_fits('04')
    car = g.part_schlitten()
    g.set_fits('08')
    for name, b in (('L_Fassung', new['fassung']), ('L_Ring', new['ring']), ('L_Schlitten', car), ('L_Stift', ref_pen()),
                    ('L_Schraube_Ring', ref_ring_screw()), ('L_Schraube_Schlitten', ref_carriage_screw()),
                    ('L_Lehre', new['lehre']), ('L_Lehre_M4', ref_gauge_screw()), ('L_Garage', new['garage'])):
        res.append('%s %d' % (name, g.write_stl(b, os.path.join(folder, name + '.stl'))))
    return res


GONDEL_NEW = ('45_Fassung', '46_Stiftring', 'REF_Schrauben_Stiftring', 'REF_Schrauben_Schlitten')
ACC = '62_Stiftzubehoer'


def commit(slot=0.0):
    """Baut Fassungen und Ringe in 50_Gondel_V2 ein (Stift 2 unten, 1 und 3 oben, wie die Schlitten im Modell)
    und stellt Lehre und Garage als eigene Komponente daneben."""
    des = adsk.fusion.Design.cast(g.app.activeProduct)
    root = des.rootComponent
    top = None
    for o in root.occurrences:
        if o.component.name == g.TOP:
            top = o
    if top is None:
        raise RuntimeError(g.TOP + ' nicht gefunden')
    removed = []
    for o in list(top.component.occurrences):
        if o.component.name in GONDEL_NEW:
            removed.append(o.component.name)
            o.deleteMe()
    for o in list(root.occurrences):
        if o.component.name == ACC:
            removed.append(ACC)
            o.deleteMe()
    gon, acc = _placed(build(), slot)
    for name, bodies in gon:
        occ = g._new_comp(top.component, name)
        g._add_bodies(occ.component, [('%s_%d' % (name, i + 1), b) for i, b in enumerate(bodies)])
    a = g._new_comp(root, ACC)
    for name, bodies in acc:
        occ = g._new_comp(a.component, name)
        g._add_bodies(occ.component, [('%s_%d' % (name, i + 1) if len(bodies) > 1 else name, b) for i, b in enumerate(bodies)])
    return removed, [n for n, _ in gon + acc]
