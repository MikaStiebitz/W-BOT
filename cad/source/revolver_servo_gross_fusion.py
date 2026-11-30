# -*- coding: utf-8 -*-
"""W-BOT: grosser Servo fuer den Revolver (Servo A), D-054, 2026-11-22.

Der MG90S im Trommelkasten schafft die Trommel mit den 0,3x4x20-Federn nicht (rund 1,8 kg cm Blockiermoment,
Bedarf geschaetzt 0,6 bis 1,2 kg cm plus Verspannung). Eine Untersetzung bringt hoechstens Faktor 1,4, weil der
Servo nur 180 Grad dreht und die Trommel 132 Grad braucht. Deshalb sitzt jetzt Mikas DS3218MG (40 x 20 mm,
25 Zaehne, rund 20 kg cm) OBEN auf dem Trommeldeckel, Welle zur Tafel. Zwei neue Druckteile, alles andere bleibt:

  27_Servotraeger   steckt mit zwei Fuessen im Kasten des MG90S und wird mit dessen 2x M2x8 in die vorhandenen
                    Muttern geschraubt. Zwei Pfosten tragen den Servo an seinen Laschen (4x M4x16 + Mutter).
  28_Antriebswelle  haengt am Servohorn: Das gekuerzte Doppelarm-Horn (je 10 mm ab Mitte) liegt in einer V-Nut
                    im Flansch, EINE M3x8 geht von unten durch die hohle Welle und das Horn in die Servowelle und
                    zieht alles zusammen (spielfrei, egal wie breit die Arme genau sind). Unten endet die Welle in
                    einem Blatt, das die vorhandenen Klemmbacken (03b) klemmen wie bisher das Horn des MG90S.

Die Hoehe des Horns ueber dem Servo ist nicht genau bekannt (dz = so viel haengt die Welle hoeher als im
Modell, wenn die Laschen auf den Pfosten liegen). Kegel und Trichter des Traegers vertragen +-FLOAT. Nach dem
ersten Einbau haengt die Welle rund 0,9 mm tiefer als im Modell (DZ_REAL).

2026-11-23, D-055, Welle v2: Mit starr verschraubtem Servo UND starr geklemmter Welle klemmt die Trommel. Sie
ist ueberbestimmt: Die Trommel laeuft nur auf einem 608 und wobbelt, die Backen ziehen das Blatt beim Klemmen
nach unten, und weil es nicht auflag, zog die Welle Servo und Trommel mit. Deshalb jetzt:
  * Das Blatt der Welle STEHT auf der Basis (03a) und nutzt die ganze Flanke der Backen. Die Backen ziehen es
    auf die Basis, nicht mehr die Trommel zur Tafel.
  * Der Servo SCHWEBT: Er sitzt nur auf der Welle, die Laschen liegen HOVER ueber den Pfosten. Die zwei M4
    neben der Welle entfallen, die zwei am fernen Ende bleiben lose und nehmen nur das Drehmoment mit
    (Drehmomentstuetze bei r 35). Versatz, Wobbeln und Hoehenfehler gehen damit nicht mehr in die Trommel.
Alle Hoehen im Code gelten fuer "Laschen liegen auf, dz = 0"; pose(dz) liefert, wie weit Welle und Servo
in der echten Lage hoeher stehen.

2026-11-23, D-056, Welle v3: v2 hat nichts geaendert. Mika sieht an der Rundung rund 2 mm Spalt zum Traeger;
stuende das Blatt wie gedacht auf der Basis, waeren es 4,0 mm (und 1,5 mm Luft unter den Laschen), liegt der
Servo auf den Pfosten, sind es 2,5 mm. Der Servo liegt also auf: Trommeldeckel und Traeger sitzen bei Mika
rund 2 mm hoeher als im CAD (DECK_UP, passt zum MG90S-Horn, das am 22.11. auch 2 mm "zu hoch" sass). Die
Backen ziehen das Blatt beim Klemmen nach unten und pressen den Servo auf die Pfosten: wieder starr verspannt.
Dazu kommt: Die einseitige Drehmomentstuetze (zwei M4 bei u = -34,75) drueckt die Welle oben mit T / 35 mm
quer, genau in der weichen Richtung der Backen (quer zum Blatt), und kippt die Trommel auf ihrem einen Lager.
  * Die Welle ist 2,0 mm laenger: Das Blatt steht, der Servo schwebt real HOVER (1,5; im Modell 3,5, weil
    der Deckel im Modell nicht angehoben ist).
  * Die Rundung ist jetzt ein LAGERBUND (r 11,4), der im vorhandenen Trichter des Traegers laeuft (r 11,7).
    Die Querkraft der Drehmomentstuetze geht ueber den Bund direkt in den Traeger zurueck, nicht mehr ueber
    die Welle in die Backen. Die Trommel hat damit oben eine zweite Lagerstelle. Der Kegel unter dem Bund
    bleibt 1,2 mm ueber dem Trichterkegel (liegt NICHT auf, vertraegt +-0,7 mm Hoehenfehler).

2026-11-23, D-058, Welle v4 + Keilfassung 03c: Auch v3/v3b klemmen, solange die Backen fest sind; mit losen Backen
dreht die Trommel. Die Backen (03b) entfallen. Zwei Fehler steckten darin:
  * Kipphebel: Sie geben unter Drehmoment nach und werden hochgedrueckt (Mika).
  * Starr geklemmt halten sie die Welle so fest, wie sie beim Anziehen gerade stand (schief, versetzt). Oben fuehrt
    der Traeger die Welle aber auch (Lagerbund, Laschenschrauben): zwei starre Fuehrungen, die nie fluchten.
Neu: EINE Scheibe (03c_Keilfassung) mit GESCHLOSSENEM Keilschlitz (12 Grad je Seite, oben weiter) auf der
vorhandenen Basis; sie zentriert sich mit einer umlaufenden Nase in deren Ringnut und wird mit denselben zwei
M3x8 in denselben Langloechern geklemmt (Nullstellung wie bisher von aussen). Das Blatt der Welle ist ein
BALLIGER Keil: Es traegt nur an zwei kurzen Stellen (A am Ende des langen Arms spielfrei, B am kurzen Arm mit
B_CL Luft) und nur auf einer Linie. Damit haelt die Fassung genau das, was sie halten soll (Drehung, Mitte,
Hoehe), und laesst die Welle um rund +-1 Grad pendeln; oben fuehrt sie der Traeger. Das Blatt steht NICHT mehr
auf der Basis (SEAT_GAP), der Keil bestimmt die Hoehe; Breitenfehler von +-0,15 mm je Seite werden zu +-0,7 mm
Sitzhoehe (SEAT_TOL). Flankenkraefte druecken die Scheibe nach unten auf die Basis, der Schlitz kann nicht aufgehen.

Laeuft IN Fusion. Koordinaten trommel-lokal (u = +x zeigt zur Station, v = y, z wie Welt, Achse im Ursprung),
bei Slot 0. gondola_v2_fusion.drum_to_world() bringt beides in die Welt. Der Traeger dreht mit der Trommel,
die Welle steht fest (sie haengt im Anker).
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
box, cyl, C, U, I, cp, xf = g.box, g.cyl, g.C, g.U, g.I, g.cp, g.xf
F = g.F

# ----------------------------------------------------------------------------
# Servo. Masse aus der Masszeichnung im Datenblatt (ANNIMOS/DSSERVO DS3218MG: 40 x 20, Laschen 54,5,
# Loecher 49,5 x 10, Boden bis Laschenunterseite 24,5, Boden bis Gehaeusestirn 37,2). Laschendicke, Rippe und
# Bund sind aus der Zeichnung herausgemessen (+-0,3).
#   L, W      Gehaeuse laengs / quer
#   ax        Wellenachse ab dem nahen Gehaeuseende
#   tab       Ueberstand einer Lasche, tab_t Dicke
#   hole_l/w  Lochbild der Laschen, hole_d Lochdurchmesser
#   nose      Laschenflaeche (Wellenseite) bis Gehaeusestirn
#   back      Laschenflaeche (Rueckseite) bis Gehaeuseboden
#   boss      Bund um die Welle (Radius, Hoehe), spl Zahnwelle ueber der Stirn
#   rib       Mittelrippe auf der Wellenseite der Laschen (halbe Breite, Hoehe)
# ----------------------------------------------------------------------------
SERVOS = {
    'MG996R': dict(L=40.7, W=19.8, ax=10.3, tab=6.9, tab_t=2.5, hole_l=49.5, hole_w=10.0, hole_d=4.4,
                   nose=7.7, back=26.8, boss=(6.5, 1.5), spl=5.7, rib=(1.0, 2.0)),
    'DS3218': dict(L=40.0, W=20.0, ax=10.0, tab=7.25, tab_t=3.0, hole_l=49.5, hole_w=10.0, hole_d=4.5,
                   nose=9.5, back=24.5, boss=(6.6, 1.6), spl=5.6, rib=(1.0, 2.3)),
}
SV = dict(SERVOS['DS3218'])

# Horn: Kunststoff-Doppelarm, 25 Zaehne (Mika grob: Nabe 12, Spitze 5,4, Laenge 38). Beide Arme auf
# HORN_CUT ab Mitte gekuerzt, weil der Pfosten am nahen Servoende bei r 11,75 um die Welle laeuft.
HORN_HUB_R = 6.0          # Nabe
HORN_TIP = (2.7, 16.3)    # Radius der Armspitze und ihr Abstand von der Mitte (ungekuerzt)
HORN_CUT = 10.0           # Arme bleiben so lang
HORN_ARM_T = 2.4          # Armdicke (Annahme)
HORN_H = 7.5              # Gehaeusestirn bis Aussenflaeche des Horns (Annahme: Bund 1,6 + Horn rund 6)
FLOAT = 3.0               # so viel darf die Welle hoeher oder tiefer haengen als im Modell (Traeger, gedruckt)
DZ_REAL = -0.9            # so haengt die Welle bei Mika wirklich (Flanschspalt 2 bis 3 statt 3,4 mm)
BL_UP = 1.0               # hoechste Hornlage dz, mit der gerechnet wird (dann liegen die Laschen auf, Blatt 0,4 ueber der Basis)
BL_DN = 2.4               # tiefste Hornlage dz, mit der gerechnet wird (der Servo schwebt dann 3,0)
HOVER = 1.8               # so hoch schwebt der Servo real ueber den Pfosten, wenn der Keil sitzt (bei DZ_REAL)
DECK_UP = 2.0             # v3: so viel sitzen Trommeldeckel und Traeger bei Mika hoeher als im CAD (aus dem Spalt an der Rundung geschaetzt, +-0,7)
J_R = 11.4                # v3: Lagerbund der Welle, laeuft im Trichter des Traegers (r 11,7 -> 0,3 Luft)
J_CONE_CL = 2.0           # so viel bleibt der Kegel unter dem Bund real ueber dem Trichterkegel des Traegers (v4: 2,0)
J_CH = 0.4                # Fase oben am Bund
J_KEY = 2.2               # Kerbe im Bund fuer den Schluessel zu den Backenschrauben (Radius)
M4_AIR = (0.35, 1.0)      # Luft unter den Koepfen der M4: neben der Welle (halbe Umdrehung, Anschlag nach oben), am fernen Ende (nur Drehmomentstuetze)
# v4 (D-058): Keilfassung und balliges Keilblatt (echte Hoehen)
WEDGE_DEG = 12.0          # Flanke des Schlitzes je Seite gegen die Senkrechte (oben weiter)
SEAT_GAP = 1.4            # so hoch bleibt die Unterkante des Blatts ueber der Basis, wenn der Keil im Nennmass sitzt
SEAT_TOL = 0.7            # so viel hoeher oder tiefer sitzt der Keil bei +-0,15 mm Breitenfehler je Seite
Z_APEX = 65.5             # Hoehe der Beruehrlinie (Scheitel der balligen Flanke) im Nennsitz
W_APEX = 2.7              # halbe Breite von Schlitz und Blatt auf dieser Hoehe
CROWN_R = 30.0            # Radius der balligen Flanke (1 Grad Kippen verschiebt die Beruehrlinie um 0,5 mm)
BALL_A = (-14.0, -9.8)    # hier traegt der lange Arm (u von..bis), spielfrei
BALL_B = (4.2, 6.0)       # hier traegt der kurze Arm, mit B_CL Luft je Seite (laesst die Welle laengs zum Blatt kippen)
B_CL = 0.08
BL_RELIEF = 0.2           # dazwischen ist das Blatt je Seite so viel schmaler (traegt nie)
BL_EF = 0.2               # unterste 0,6 mm noch einmal schmaler (Elefantenfuss vom Druckbett)
DISC_R = 18.2             # Aussenradius der Fassung (Basis 18,7)
DISC_GAP = 0.4            # Luft zwischen Fassung und Basis: sie sitzt nur mit der Nase in der Ringnut
DISC_HOLE_R = 4.75        # Loch fuer den Hals der Welle (traegt nicht)
NOSE_TIP = 0.4            # Nase endet so viel ueber dem Nutgrund
NOSE_FL = 1.2             # bis hier (ueber dem Nutgrund) hat die Nase 45-Grad-Flanken, darueber ist sie gerade
SLOT_CH = 0.5             # Einfuehrfase oben am Schlitz

# V-Nut im Flansch: 45-Grad-Flanken, im Grundriss etwas staerker verjuengt als das Horn (Kontakt an den Armenden)
G_DEPTH = 2.2             # Tiefe von Nut und Nabentasche
G_SEAT = 0.9              # so tief sitzt das Nenn-Horn (Aussenflaeche unter Flansch oben)
G_UM = 9.5                # hier passt die Nut genau zum Nenn-Horn
G_TAPER = 0.26            # Verjuengung der Nut (halbe Breite je mm), Horn rund 0,21
HUB_POCKET_R = 7.2        # Tasche fuer die Nabe
SEAT_FLOOR = 1.6          # Material zwischen Schraubenkopf und Taschenboden
BORE_R = 3.1              # Laengsbohrung fuer Schraube M3 samt Kopf und den 2,5-mm-Schluessel

Z_DECK = g.Z_D2T          # Oberseite Trommeldeckel (103)
TW = 10.5                 # halbe Breite Traeger
SH_R = 5.25               # Schaft der Welle (Kasten innen +-6,5)
NECK_R = 4.5              # Hals in der Fassung (Wand 1,4 um die Laengsbohrung; Loch der Fassung r 4,75)
FL_R = 10.5               # Flansch unter dem Horn
FL_RIM = 2.0              # zylindrischer Rand des Flansches, darunter 45-Grad-Kegel
FL_CL = 1.2               # Luft Traeger zu Flansch und Horn (der Traeger dreht um die Welle)
Z_CONE0 = Z_DECK - 0.65 + FLOAT   # hier beginnt der Flanschkegel am Schaft (bleibt auch ganz unten ueber dem Kasten)
BLOCK_GAP = 0.75          # Luft Sockel zu Servonase
FOOT_W = 6.3              # halbe Breite der Fuesse (Kasten 6,5)
FOOT_GAP = 0.3            # Fuesse enden so viel ueber dem Kastenboden, die M2 ziehen sie bei
FOOT_FLOOR = 2.5          # Bodendicke am M2-Loch (wie eine Servolasche)
M2_U = (-19.2, 8.6)       # M2-Muttern im Kasten (aus part_trommel_oben)
M2_CH = 2.3               # Radius Schraubendreher-Kanal
SLOT_V = 3.6              # halbe Breite Einfuehrschlitz fuer das Blatt
KEY_R = g.ACCESS_R        # Kanal fuer den 2,5-mm-Schluessel zu den Backenschrauben (bei v = +-ACCESS_V)
M4_LEN = 16.0             # Schraube fuer die Servolaschen

# Blatt der Welle
BL_LONG = 14.0            # langer Arm, zeigt bei Mittelstellung nach -u (wie der Kasten)
BL_SHORT = 6.0            # kurzer Arm nach +u; mehr geht nicht durch die Kastenoeffnung (bis u = +6,6)
# v2: Das Blatt steht auf der Basis. In den Modellhoehen (Laschen liegen auf, dz = 0) reicht es deshalb unter
# die Basis; in der echten Lage steht die Welle LIFT hoeher und der Servo schwebt (siehe pose()).
# v3: DECK_UP laenger, weil die Pfosten real so viel hoeher stehen als im Modell.
# v4: Das Blatt sitzt im Keilschlitz der Fassung, SEAT_GAP ueber der Basis.
Z_BL0 = g.Z_BS + SEAT_GAP - DZ_REAL - HOVER - DECK_UP   # Unterkante Blatt in Modellhoehe (58,6)
LIFT = g.Z_BS + SEAT_GAP - Z_BL0      # so viel steht die sitzende Welle ueber der Modellhoehe (2,9)
Z_BLT = g.Z_JT + 1.0 - LIFT           # Oberkante Blatt: sitzend 1,0 ueber der Fassung (70,5), Kastenboden 72,3 dreht darueber
Z_NECK1 = g.Z_JT + 0.4 + SEAT_TOL - LIFT   # bis hier Hals (sitzend 70,6; auch im tiefsten Sitz ueber der Fassung), dann 45-Grad-Kegel auf den Schaft
DISC_Z0 = g.Z_BS + DISC_GAP           # Unterseite der Fassung (60,5)


def pose(dz=DZ_REAL, deck=0.0, seat=0.0):
    """Echte Lage fuer eine Hornlage dz: (Hub der Welle, Hub des Servos) gegen die Modellhoehen der festen
    Teile. deck = so viel stehen Deckel und Traeger hoeher als im Modell (real DECK_UP, im Fusion-Modell 0).
    seat = so viel sitzt der Keil hoeher als im Nennmass (+-SEAT_TOL).
    Normalfall: Der Keil sitzt in der Fassung, der Servo schwebt (Hub des Servos - deck ueber den Pfosten).
    Reicht die Welle nicht (dz + deck > LIFT + seat), liegen die Laschen auf und der Keil sitzt nicht."""
    if dz + deck < LIFT + seat:
        return LIFT + seat, LIFT + seat - dz
    return dz + deck, deck


def journal():
    """Lagerbund der Welle v3 in Modellhoehen der Welle: (Kegelbeginn am Schaft, Unterkante Bund).
    Der Trichter des Traegers (gedruckt, bleibt) ist ein 45-Grad-Kegel von r0 bei Z_DECK bis rc, darueber
    Zylinder rc. Real steht die Welle LIFT - DECK_UP hoeher gegen den Traeger als in den Modellhoehen."""
    rc = FL_R + FL_CL
    zh = Z_CONE0 + (rc - SH_R) - (FLOAT + 0.4)
    r0 = rc - (zh - Z_DECK)
    zb = Z_DECK + (J_R - r0) + J_CONE_CL - (LIFT - DECK_UP)
    return zb - (J_R - SH_R), zb


class _Z(object):
    pass


def heights():
    z = _Z()
    z.fl1 = Z_CONE0 + (FL_R - SH_R) + FL_RIM     # Flansch oben
    z.rim0 = z.fl1 - FL_RIM
    z.gf = z.fl1 - G_DEPTH                       # Boden von Nut und Nabentasche
    z.scr = z.gf - SEAT_FLOOR                    # Auflage des Schraubenkopfes (M3 von unten)
    z.horn0 = z.fl1 - G_SEAT                     # Aussenflaeche des Horns (Nennlage in der V-Nut)
    z.face = z.horn0 + HORN_H                    # Gehaeusestirn
    z.block = z.face - BLOCK_GAP                 # Sockel oben
    z.seat = z.face + SV['nose']                 # Auflage der Laschen
    z.top = z.seat + SV['tab_t'] + SV['back']    # Servoboden (hoechster Punkt)
    z.foot0 = g.Z_LEDGE_T + FOOT_GAP
    return z


def _ends():
    un = SV['ax']
    uf = un - SV['L']
    p1 = max(un + 0.4, FL_R + FL_CL + 0.05)      # Innenflaeche Pfosten +u (frei vom Flansch)
    p1o = un + SV['tab'] + 2.6
    p2 = uf - 0.4
    p2o = uf - SV['tab'] - 2.0
    return un, uf, p1, p1o, p2, p2o


def servo_holes():
    un, uf = SV['ax'], SV['ax'] - SV['L']
    d = (SV['hole_l'] - SV['L']) / 2.0
    return [(un + d, sv * SV['hole_w'] / 2.0) for sv in (-1, 1)] + [(uf - d, sv * SV['hole_w'] / 2.0) for sv in (-1, 1)]


def _halfspace(p0, n, S=80.0):
    """Grosser Wuerfel auf der Innenseite der Ebene durch p0 mit Aussennormale n (n darf nicht parallel z sein)."""
    ln = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2)
    nx, ny, nz = n[0] / ln, n[1] / ln, n[2] / ln
    ll = math.sqrt(nx * nx + ny * ny)
    l = (ny / ll, -nx / ll, 0.0)
    w = (ny * l[2] - nz * l[1], nz * l[0] - nx * l[2], nx * l[1] - ny * l[0])     # n x l, damit l x w = n
    c = (p0[0] - nx * S / 2.0, p0[1] - ny * S / 2.0, p0[2] - nz * S / 2.0)
    return g.gbox(c, l, w, S, S, S)


def part_servotraeger():
    """Trommel-lokal. Wird kopfueber gedruckt (Laschenauflage auf dem Bett), Stuetzen nur vom Druckbett."""
    Z = heights()
    un, uf, p1, p1o, p2, p2o = _ends()
    t = box(p2o, p1o, -TW, TW, Z_DECK, Z.block)
    U(t, box(p1, p1o, -TW, TW, Z_DECK, Z.seat), box(p2o, p2, -TW, TW, Z_DECK, Z.seat))
    # Fuesse im Kasten des MG90S
    u0, u1 = g.SB_U0 + 0.25, g.SB_U1 - 0.15
    for sv in (-1, 1):
        U(t, box(u0, -6.8, sv * SLOT_V, sv * FOOT_W, Z.foot0, Z_DECK + 0.01))            # zwei Schienen -u
    U(t, box(u0, M2_U[0] + 1.7, -FOOT_W, FOOT_W, Z.foot0, Z.foot0 + FOOT_FLOOR))         # Steg mit M2
    U(t, box(6.6, u1, -FOOT_W, FOOT_W, Z.foot0, Z_DECK + 0.01))                          # Fuss +u
    # Loch fuer die Welle, Trichter unter dem Flanschkegel (auch wenn die Welle FLOAT tiefer haengt), darueber
    # Raum fuer Flansch und Horn. Kopfueber ohne Stuetzen druckbar.
    rc = FL_R + FL_CL
    zh = Z_CONE0 + (rc - SH_R) - (FLOAT + 0.4)
    C(t, cyl(0, 0, Z_DECK - 1, Z.seat + 1, SH_R + 0.75))
    C(t, cyl(0, 0, Z_DECK - 0.01, zh, rc - (zh - Z_DECK), rc))
    C(t, cyl(0, 0, zh, Z.seat + 1, rc))
    # Einfuehrschlitz fuer das Blatt (langer Arm nach -u, kurzer nach +u)
    C(t, box(-(BL_LONG + 1.2), BL_SHORT + 0.6, -SLOT_V, SLOT_V, Z_DECK - 1, Z.seat + 1))
    # Kanaele fuer den Schluessel zu den zwei Backenschrauben
    for sv in (-1, 1):
        C(t, cyl(0, sv * g.ACCESS_V, Z_DECK - 1, Z.seat + 1, KEY_R))
    # M2 in die vorhandenen Muttern des Kastens, Kanal fuer den Schraubendreher von oben
    for u in M2_U:
        C(t, cyl(u, 0, Z.foot0 - 1, Z.foot0 + FOOT_FLOOR + 1, F['m2'] / 2))
        C(t, cyl(u, 0, Z.foot0 + FOOT_FLOOR, Z.seat + 1, M2_CH))
    # Servolaschen: M4 von oben, Mutter im Schlitz von der Seite
    zn1 = Z.seat - (M4_LEN - SV['tab_t'] - F['m4_nh'] - 1.5)     # Mutter-Oberseite
    for (u, v) in servo_holes():
        sv = 1 if v > 0 else -1
        C(t, cyl(u, v, Z.seat - (M4_LEN - SV['tab_t']) - 1.0, Z.seat + 1, F['m4'] / 2))
        a = (F['m4_af'] + 0.3) / 2.0
        C(t, box(u - a, u + a, v - sv * 4.3, sv * (TW + 1), zn1 - F['m4_nh'] - 0.2, zn1))
    # Nut fuer die Mittelrippe der Laschen
    rw, rh = SV['rib']
    C(t, box(p2o - 1, p1o + 1, -(rw + 0.7), rw + 0.7, Z.seat - rh - 0.9, Z.seat + 1))
    return t


def _wedge_bar(u0, u1, z0, z1, dw=0.0):
    """Stueck des Keilblatts von u0 bis u1 (trommel-lokal, Modellhoehen): ballige Flanken mit Radius CROWN_R, die
    die 12-Grad-Flanken des Schlitzes auf der Hoehe Z_APEX beruehren. dw macht es je Seite breiter."""
    t = math.radians(WEDGE_DEG)
    za, wa = Z_APEX - LIFT, W_APEX + dw
    b = box(u0, u1, -5.0, 5.0, z0, z1)
    for sv in (-1, 1):
        cy, cz = sv * (wa - CROWN_R * math.cos(t)), za + CROWN_R * math.sin(t)
        I(b, g.cylp((u0 - 1.0, cy, cz), (u1 + 1.0, cy, cz), CROWN_R))
    return b


def blade_half_width(z_real, dw=0.0):
    """Halbe Breite des tragenden Blatts (Stelle A) auf der echten Hoehe z_real (Nennsitz)."""
    t = math.radians(WEDGE_DEG)
    cy, cz = (W_APEX + dw) - CROWN_R * math.cos(t), Z_APEX + CROWN_R * math.sin(t)
    return cy + math.sqrt(CROWN_R ** 2 - (z_real - cz) ** 2)


def slot_half_width(z_real):
    return W_APEX + (z_real - Z_APEX) * math.tan(math.radians(WEDGE_DEG))


def part_keilfassung():
    """03c: einteilige Fassung statt der zwei Klemmbacken. Trommel-lokal bei Slot 0 (steht fest), echte Hoehen.
    Sitzt nur mit der umlaufenden Nase in der 90-Grad-Ringnut der Basis (zentriert sich selbst, DISC_GAP Luft zur
    Basis), geklemmt mit den zwei M3x8 in den Langloechern bei v = +-R_CL. Wird kopfueber gedruckt (Oberseite auf
    dem Bett), ohne Stuetzen."""
    z0, z1 = DISC_Z0, g.Z_JT
    d = cyl(0, 0, z0, z1, DISC_R)
    zn = g.Z_BS - g.GROOVE_D                       # Nutgrund 58,5
    zt, zf = zn + NOSE_TIP, zn + NOSE_FL
    wa, wb = 0.15 + NOSE_TIP, 0.15 + NOSE_FL       # halbe Breite der Nase unten / am Ende der Flanken (wie die Nut)
    nose = cyl(0, 0, zt, zf, g.R_P + wa, g.R_P + wb)
    U(nose, cyl(0, 0, zf - 0.001, z0 + 0.01, g.R_P + wb))
    inner = cyl(0, 0, zt - 0.001, zf, g.R_P - wa, g.R_P - wb)
    U(inner, cyl(0, 0, zf - 0.001, z0 + 0.02, g.R_P - wb))
    C(nose, inner)
    U(d, nose)
    # Langloecher und Kopfbahnen wie bei den Backen (gleiche Schrauben, gleiche Auflagehoehe)
    n = int(g.ARC_DEG / 2.5)
    for sv in (-1, 1):
        for k in range(-n, n + 1):
            a = math.radians(90.0 * sv + k * 2.5)
            x, y = g.R_CL * math.cos(a), g.R_CL * math.sin(a)
            C(d, cyl(x, y, 50.0, z1 + 1, F['m3'] / 2 + 0.3))
            C(d, cyl(x, y, g.Z_SEAT, z1 + 1, 3.7))
    C(d, cyl(0, 0, 50.0, z1 + 1, DISC_HOLE_R))
    # geschlossener Keilschlitz: Flanken 12 Grad, oben weiter; endet rundum im vollen Material
    t = math.radians(WEDGE_DEG)
    u0, u1 = -(BL_LONG + 0.6), BL_SHORT + 0.5
    sl = box(u0, u1, -6.0, 6.0, 50.0, z1 + 1)
    ch = box(u0, u1, -6.0, 6.0, z1 - SLOT_CH, z1 + 1)
    for sv in (-1, 1):
        I(sl, _halfspace((0.0, sv * W_APEX, Z_APEX), (0.0, sv * math.cos(t), -math.sin(t))))
        I(ch, _halfspace((0.0, sv * slot_half_width(z1 - SLOT_CH), z1 - SLOT_CH), (0.0, sv * 1.0, -1.0)))
    C(d, sl)
    C(d, ch)
    return d


def _v_nut(z1):
    """Schnittkoerper der V-Nut fuer den Arm nach +u: 45-Grad-Flanken, halbe Breite oben
    G_SEAT + Nennbreite bei G_UM, nach aussen mit G_TAPER schmaler."""
    Z = heights()
    a = math.asin((HORN_HUB_R - HORN_TIP[0]) / HORN_TIP[1])
    w_um = (HORN_HUB_R - G_UM * math.sin(a)) / math.cos(a)        # halbe Nennbreite des Horns bei G_UM
    ht = w_um + G_SEAT
    cut = box(3.5, J_R + 2, -15, 15, Z.gf, z1)
    I(cut, _halfspace((G_UM, ht, Z.fl1), (G_TAPER, 1.0, -1.0)))
    I(cut, _halfspace((G_UM, -ht, Z.fl1), (G_TAPER, -1.0, -1.0)))
    return cut


def part_antriebswelle(dw=0.0):
    """Trommel-lokal bei Slot 0 (steht fest), Modellhoehen (echte Lage: pose()). Wird stehend gedruckt, Blatt auf
    dem Bett, ohne Stuetzen, mit Rand. dw macht das Keilblatt je Seite breiter (nur fuer die Pruefung)."""
    Z = heights()
    zc, zb = journal()
    s = cyl(0, 0, Z_NECK1 + (SH_R - NECK_R), zb, SH_R)
    U(s, cyl(0, 0, Z_NECK1, Z_NECK1 + (SH_R - NECK_R), NECK_R, SH_R))
    U(s, cyl(0, 0, Z_BL0 + 0.3, Z_NECK1, NECK_R))
    U(s, cyl(0, 0, Z_BL0, Z_BL0 + 0.301, NECK_R - 0.3, NECK_R))
    U(s, cyl(0, 0, zc, zb, SH_R, J_R))                         # Kegel unter dem Lagerbund (45 Grad, druckt frei)
    U(s, cyl(0, 0, zb, Z.fl1 - J_CH, J_R))                     # Lagerbund, laeuft im Trichter des Traegers
    U(s, cyl(0, 0, Z.fl1 - J_CH - 0.001, Z.fl1, J_R, J_R - J_CH))
    # Der Bund reicht ueber die Kanaele zu den zwei Backenschrauben (v = +-ACCESS_V): Kerben fuer den 2,5-mm-Schluessel.
    # Die Welle steht fest, die Kerben bleiben also immer ueber den Schrauben. Dort hat der Traeger ohnehin Fenster.
    for sv in (-1, 1):
        C(s, cyl(0, sv * g.ACCESS_V, zc - 1, Z.fl1 + 1, J_KEY))
    # Keilblatt: langer Arm nach -u, kurzer nach +u. Traegt nur bei A (Ende langer Arm) und B (kurzer Arm).
    zl = Z_BL0 + 0.6
    bl = _wedge_bar(-BL_LONG, BL_SHORT, zl, Z_BLT, dw - BL_RELIEF)
    U(bl, _wedge_bar(BALL_A[0], BALL_A[1], zl, Z_BLT, dw))
    U(bl, _wedge_bar(BALL_B[0], BALL_B[1], zl, Z_BLT, dw - B_CL))
    U(bl, _wedge_bar(-BL_LONG, BL_SHORT, Z_BL0, zl + 0.01, dw - BL_RELIEF - BL_EF))
    U(s, bl)
    # Laengsbohrung von unten bis zur Kopfauflage (45-Grad-Kegel, druckt ohne Bruecke), darueber Durchgang M3
    C(s, cyl(0, 0, Z_BL0 - 1, Z.scr - 0.35, BORE_R))
    C(s, cyl(0, 0, Z.scr - 0.351, Z.scr - 0.35 + (BORE_R - F['m3'] / 2), BORE_R, F['m3'] / 2))
    C(s, cyl(0, 0, Z.scr, Z.fl1 + 1, F['m3'] / 2))
    # Nabentasche und V-Nut fuer die zwei gekuerzten Hornarme
    C(s, cyl(0, 0, Z.gf, Z.fl1 + 1, HUB_POCKET_R))
    cut = _v_nut(Z.fl1 + 1)
    C(s, cp(cut))
    C(s, xf(cut, g.m_rot(180.0)))
    return s


def ref_horn():
    """Gekuerztes Doppelarm-Horn in Nennlage (trommel-lokal, fest), 0,05 mm kleiner gezeichnet."""
    Z = heights()
    e = 0.05
    a = math.asin((HORN_HUB_R - HORN_TIP[0]) / HORN_TIP[1])
    z0, z1 = Z.horn0 + e, Z.horn0 + HORN_ARM_T
    h = cyl(0, 0, z0, Z.face - SV['boss'][1] - 0.1, HORN_HUB_R)
    for rot in (0.0, 180.0):
        arm = box(0, HORN_CUT, -8, 8, z0, z1)
        I(arm, _halfspace((0, (HORN_HUB_R - e) / math.cos(a), z0), (math.sin(a), math.cos(a), 0.0)))
        I(arm, _halfspace((0, -(HORN_HUB_R - e) / math.cos(a), z0), (math.sin(a), -math.cos(a), 0.0)))
        U(h, xf(arm, g.m_rot(rot)))
    C(h, cyl(0, 0, Z.horn0 + 2.3, Z.face + 1, 3.0))            # Zahnbohrung
    C(h, cyl(0, 0, Z.horn0 - 1, Z.face + 1, 1.65))            # Schraubenloch
    return h


def ref_servo():
    Z = heights()
    un, uf = SV['ax'], SV['ax'] - SV['L']
    w = SV['W'] / 2.0
    s = box(uf, un, -w, w, Z.face, Z.top)
    U(s, box(uf - SV['tab'], un + SV['tab'], -w, w, Z.seat, Z.seat + SV['tab_t']))
    rw, rh = SV['rib']
    U(s, box(uf - SV['tab'] + 0.5, un + SV['tab'] - 0.5, -rw, rw, Z.seat - rh, Z.seat + 0.1))
    U(s, cyl(0, 0, Z.face - SV['boss'][1], Z.face, SV['boss'][0]))
    U(s, cyl(0, 0, Z.face - SV['spl'], Z.face, 2.95))
    return s


def ref_schrauben(lift=0.0):
    """Die vier M4x16 der Servolaschen (Koepfe M4_AIR ueber den um lift schwebenden Laschen: neben der Welle knapp,
    am fernen Ende mit mehr Luft) und die M2x8 der Fuesse, nur zur Ansicht (trommel-lokal)."""
    Z = heights()
    out = []
    for (u, v) in servo_holes():
        zh = Z.seat + SV['tab_t'] + lift + (M4_AIR[0] if u > 0 else M4_AIR[1])
        sc = cyl(u, v, zh, zh + 4.0, 3.5)
        U(sc, cyl(u, v, zh - M4_LEN, zh, 2.0))
        out.append(sc)
    for u in M2_U:
        sc = cyl(u, 0, Z.foot0 + FOOT_FLOOR, Z.foot0 + FOOT_FLOOR + 1.6, 1.9)
        U(sc, cyl(u, 0, Z.foot0 + FOOT_FLOOR - 8.0, Z.foot0 + FOOT_FLOOR, 1.0))
        out.append(sc)
    return out


def ref_schraube_welle(length=8.0):
    """Die eine M3x8: von unten durch die hohle Welle und das Horn in die Servowelle (trommel-lokal, fest)."""
    Z = heights()
    sc = cyl(0, 0, Z.scr - 3.0, Z.scr, 2.75)
    U(sc, cyl(0, 0, Z.scr, Z.scr + length, 1.5))
    return sc


def build(dw=0.0):
    """Liefert die neuen Teile (trommel-lokal) mit den Passungen der 0,4-mm-Duese."""
    g.set_fits('04')
    try:
        return dict(traeger=part_servotraeger(), welle=part_antriebswelle(dw), fassung=part_keilfassung())
    finally:
        g.set_fits('08')


# ----------------------------------------------------------------------------
# Kollisionspruefung gegen die bestehende Gondel
# ----------------------------------------------------------------------------
DECK_PARTS = ('06_Trommel_oben',)      # sitzt mit dem Traeger real DECK_UP hoeher als im Modell


def check(slots=(-70, -66, -60, -45, -30, -15, 0, 15, 30, 45, 60, 66, 70), limit=0.02, dz=0.0, deck=0.0, seat=0.0):
    """dz ist die Hornlage (-BL_DN <= dz <= BL_UP): pose(dz, deck, seat) stellt Welle samt Schraube und den Servo
    in die echte Lage (Keil sitzt, Servo schwebt). deck hebt Trommeldeckel, Traeger und dessen Schrauben an (real
    DECK_UP). seat = Keil sitzt so viel hoeher (Blatt entsprechend breiter gerechnet, 0,01 Luft). Die Fassung wird
    0,03 angehoben geprueft (ihre Nase liegt sonst Flaeche auf Flaeche in der Nut). Das Horn nur bei dz = 0."""
    new = build(seat * math.tan(math.radians(WEDGE_DEG)) - 0.01)
    parts = g.build_mixed()
    w = g.drum_to_world
    sh, hv = pose(dz, deck, seat)
    dk = g.m_tr(0, 0, deck)
    up = g.m_tr(0, 0, sh)
    fix = [('28_Antriebswelle', w(xf(cp(new['welle']), up), 0.0)),
           ('REF_Schraube_Welle', w(xf(ref_schraube_welle(), up), 0.0))]
    if abs(dz) < 1e-6:
        fix.append(('REF_Horn_A_gross', w(xf(ref_horn(), up), 0.0)))
    old_fix, old_drum = [], []
    for name, d in parts.items():
        for b in ([] if name == '03b_Klemmbacke' else d.get('fix', [])):      # die Backen entfallen (D-058)
            old_fix.append((name, b))
        for b in d.get('drum', []):
            old_drum.append((name, xf(b, dk) if (deck and name in DECK_PARTS) else b))
    ss = parts['07_Stiftschlitten']['car']
    for k in g.SLOTS:
        old_drum.append(('07_Stiftschlitten', g.place_schlitten(ss, k, g.Z_CAR_UP)))
        old_drum.append(('REF_Lumocolor', g.place_schlitten(g.ref_pen(), k, g.Z_CAR_UP)))
    for b in g.ref_schrauben_anker():
        old_fix.append(('REF_Schrauben_Anker', b))
    fas = w(xf(cp(new['fassung']), g.m_tr(0, 0, 0.03)), 0.0)
    drum_new = [('27_Servotraeger', xf(new['traeger'], dk)), ('REF_Servo_gross', xf(ref_servo(), g.m_tr(0, 0, hv)))]
    for b in ref_schrauben(hv - deck):
        drum_new.append(('REF_Schrauben_Traeger', xf(b, dk)))
    worst = {}
    FAS = '03c_Keilfassung'

    def note(a, b, v, tag):
        if v > limit:
            key = (a, b)
            if key not in worst or worst[key][0] < v:
                worst[key] = (v, tag)

    # neue Trommelteile gegen alte Trommelteile (drehen gemeinsam, einmal pruefen)
    for an, ab in drum_new:
        for bn, bb in old_drum:
            note(an, bn, g.ivol(ab, bb), 'fest zueinander')
    for i in range(len(drum_new)):
        for j in range(i + 1, len(drum_new)):
            if drum_new[i][0].startswith('REF_Schrauben') and drum_new[j][0] in ('27_Servotraeger', 'REF_Servo_gross'):
                continue
            if drum_new[j][0].startswith('REF_Schrauben'):
                continue
            note(drum_new[i][0], drum_new[j][0], g.ivol(drum_new[i][1], drum_new[j][1]), 'fest zueinander')
    # Welle, Horn, Schraube gegeneinander und gegen feste Teile
    for i in range(len(fix)):
        for j in range(i + 1, len(fix)):
            if 'REF_Schraube_Welle' in (fix[i][0], fix[j][0]) and 'REF_Horn_A_gross' in (fix[i][0], fix[j][0]):
                continue
            note(fix[i][0], fix[j][0], g.ivol(fix[i][1], fix[j][1]), 'fest')
    for an, ab in fix:
        for bn, bb in old_fix:
            if an == 'REF_Schraube_Welle' and bn == 'REF_Schrauben_Anker':
                continue
            note(an, bn, g.ivol(ab, bb), 'fest')
    for bn, bb in old_fix:                           # die Fassung gegen alles Feste
        if bn != 'REF_Schrauben_Anker':              # deren Koepfe liegen auf der (hier angehobenen) Fassung
            note(FAS, bn, g.ivol(fas, bb), 'fest')
    old_fix.append((FAS, fas))
    for an, ab in fix:
        note(an, FAS, g.ivol(ab, fas), 'fest')
    # alles Drehende gegen alles Feste, je Stellung
    for s in slots:
        dn = [(n, w(cp(b), s)) for n, b in drum_new if not n.startswith('REF_Schrauben')]
        do = [(n, w(cp(b), s)) for n, b in old_drum]
        for an, ab in fix:
            for bn, bb in dn + do:
                if bn == 'REF_Servo_gross' and an in ('REF_Schraube_Welle', 'REF_Horn_A_gross'):
                    continue      # gewollt: Schraube in der Servowelle, Horn auf der Zahnwelle
                note(an, bn, g.ivol(ab, bb), 'dreh %+d' % s)
        for an, ab in dn:
            for bn, bb in old_fix:
                note(an, bn, g.ivol(ab, bb), 'dreh %+d' % s)
        for an, ab in old_fix:                       # die Fassung gegen alles Drehende
            if an == FAS:
                for bn, bb in do:
                    note(an, bn, g.ivol(ab, bb), 'dreh %+d' % s)
    msgs = ['KOLLISION %-22s x %-22s %8.2f mm3  (%s)' % (k[0], k[1], v, tag)
            for k, (v, tag) in sorted(worst.items(), key=lambda kv: -kv[1][0])]
    return msgs or ['keine Kollisionen (dz %+.1f, Deckel %+.1f, Sitz %+.1f: Welle %+.1f, Servo schwebt %.1f)' % (dz, deck, seat, sh, hv - deck)]


def report():
    Z = heights()
    new = build()
    un, uf, p1, p1o, p2, p2o = _ends()
    out = ['Flansch oben z=%.2f, Horn aussen z=%.2f, Kopfauflage M3 z=%.2f, Gehaeusestirn z=%.2f, Laschenauflage z=%.2f, Servoboden z=%.2f'
           % (Z.fl1, Z.horn0, Z.scr, Z.face, Z.seat, Z.top),
           'Blatt sitzend z=%.2f..%.2f, Hals bis %.2f, Kegel ab %.2f, Lagerbund r %.1f z=%.2f..%.2f, Welle gesamt %.1f lang'
           % (Z_BL0 + LIFT, Z_BLT + LIFT, Z_NECK1 + LIFT, journal()[0] + LIFT, J_R, journal()[1] + LIFT, Z.fl1 + LIFT, Z.fl1 - Z_BL0),
           'gegen den Traeger (real, Deckel +%.1f): Bund z=%.2f..%.2f im Zylinder r %.1f ab %.2f, Kegel %.2f ueber dem Trichterkegel'
           % (DECK_UP, journal()[1] + LIFT - DECK_UP, Z.fl1 + LIFT - DECK_UP, FL_R + FL_CL,
              Z_CONE0 + (FL_R + FL_CL - SH_R) - (FLOAT + 0.4), J_CONE_CL),
           'Pfosten +u %.2f..%.2f, -u %.2f..%.2f, Loecher %s' % (p1, p1o, p2o, p2, servo_holes())]
    out.append('Keil: Schlitz halb %.2f (unten %.2f) .. %.2f (oben %.2f), Blatt bei A halb %.2f (unten %.2f) .. %.2f (oben %.2f)'
               % (slot_half_width(DISC_Z0), DISC_Z0, slot_half_width(g.Z_JT), g.Z_JT,
                  blade_half_width(Z_BL0 + LIFT + 0.6), Z_BL0 + LIFT + 0.6, blade_half_width(Z_BLT + LIFT), Z_BLT + LIFT))
    for dz, deck, seat in ((DZ_REAL, 0.0, 0.0), (DZ_REAL, DECK_UP, 0.0), (DZ_REAL, DECK_UP + 0.7, -SEAT_TOL),
                           (DZ_REAL, DECK_UP - 0.7, SEAT_TOL), (DZ_REAL, DECK_UP - 0.7, -SEAT_TOL),
                           (DZ_REAL, DECK_UP + 0.7, SEAT_TOL)):
        sh, hv = pose(dz, deck, seat)
        out.append('Hornlage dz %+.1f, Deckel %+.1f, Sitz %+.1f: Blatt %.1f ueber der Basis, Servo schwebt %.1f, Kegel %.1f ueber dem Trichter, Servoboden z=%.1f'
                   % (dz, deck, seat, Z_BL0 + sh - g.Z_BS, hv - deck, J_CONE_CL + (sh - LIFT) - (deck - DECK_UP), Z.top + hv))
    for k in ('traeger', 'welle', 'fassung'):
        b = new[k]
        bb = g.bbox(b)
        out.append('%-8s vol %5.2f cm3  bbox %.1f %.1f %.1f .. %.1f %.1f %.1f' % (k, b.volume, bb[0], bb[1], bb[2], bb[3], bb[4], bb[5]))
    return out


# ----------------------------------------------------------------------------
# Drucklage, STL, Einbau in die Fusion-Datei
# ----------------------------------------------------------------------------
def print_bodies():
    """Traeger kopfueber (Laschenauflage auf dem Bett), Welle stehend mit dem Blatt auf dem Bett."""
    new = build()
    flip = g.m_rot(180, (1, 0, 0))
    res = []
    for name, body in [('27_Servotraeger', new['traeger']), ('28_Antriebswelle', new['welle']),
                       ('03c_Keilfassung', new['fassung'])]:
        b = cp(body) if name.startswith('28_') else xf(cp(body), flip)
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


def _placed(new, slot, dz):
    """Neue Teile und Referenzen in Weltlage, echte Lage fuer die Hornlage dz. Das Horn steckt in der V-Nut
    und geht mit der Welle."""
    w = g.drum_to_world
    sh, hv = pose(dz)
    up, fl = g.m_tr(0, 0, sh), g.m_tr(0, 0, hv)
    return [('03c_Keilfassung', [w(cp(new['fassung']), 0.0)]),
            ('27_Servotraeger', [w(cp(new['traeger']), slot)]),
            ('28_Antriebswelle', [w(xf(cp(new['welle']), up), 0.0)]),
            ('REF_Servo_A_gross', [w(xf(ref_servo(), fl), slot)]),
            ('REF_Horn_A_gross', [w(xf(ref_horn(), up), 0.0)]),
            ('REF_Schrauben_Traeger', [w(b, slot) for b in ref_schrauben(hv)]),
            ('REF_Schraube_Welle', [w(xf(ref_schraube_welle(), up), 0.0)])]


def export_preview(folder, slot=0.0, dz=DZ_REAL):
    """Neue Teile und Referenzen in Weltlage als STL (fuer Bilder), nur lesend."""
    if not os.path.isdir(folder):
        os.makedirs(folder)
    items = _placed(build(), slot, dz)
    res = []
    for name, bodies in items:
        b = bodies[0]
        for o in bodies[1:]:
            U(b, o)
        res.append('%s %d' % (name, g.write_stl(b, os.path.join(folder, name + '.stl'))))
    return res


NEW = ('03b_Klemmbacke', '03c_Keilfassung', '27_Servotraeger', '28_Antriebswelle', '29_Horn_25T', 'REF_Servo_A_gross', 'REF_Horn_A_gross',
       'REF_Schrauben_Traeger', 'REF_Schrauben_Horn', 'REF_Schraube_Welle')
HIDE = ('REF_Servo_A', 'REF_Horn_A')


def commit(slot=0.0, dz=DZ_REAL):
    """Baut die neuen Teile in 50_Gondel_V2 ein (echte Lage: Blatt auf der Basis, Servo schwebt).
    Der MG90S und sein Horn werden nur ausgeblendet."""
    des = adsk.fusion.Design.cast(g.app.activeProduct)
    top = None
    for o in des.rootComponent.occurrences:
        if o.component.name == g.TOP:
            top = o
    if top is None:
        raise RuntimeError(g.TOP + ' nicht gefunden')
    removed, hidden = [], []
    for o in list(top.component.occurrences):
        if o.component.name in NEW:
            removed.append(o.component.name)
            o.deleteMe()
        elif o.component.name in HIDE:
            o.isLightBulbOn = False
            hidden.append(o.component.name)
    items = _placed(build(), slot, dz)
    for name, bodies in items:
        occ = g._new_comp(top.component, name)
        g._add_bodies(occ.component, [('%s_%d' % (name, i + 1) if len(bodies) > 1 else name, b) for i, b in enumerate(bodies)])
    return removed, hidden, [n for n, _ in items]
