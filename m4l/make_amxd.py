#!/usr/bin/env python3
"""Generates MONO.amxd: a Max for Live instrument that hosts the MONO VST3 (vst~)
and provides its own panel UI. Every control is a Live parameter (automatable, saved with the set);
values are converted to the plugin's normalized 0..1 range (matching the VST3 knob tapers).

Usage: python3 m4l/make_amxd.py [output.amxd]
"""
import json, struct, sys

OUT = sys.argv[1] if len(sys.argv) > 1 else "MONO.amxd"
PLUGIN = "MONO.vst3"

# ------------------------------------------------------------------ palette (RGBA 0..1)
def hexc(h, a=1.0):
    h = h.lstrip("#")
    return [round(int(h[i:i+2], 16) / 255.0, 4) for i in (0, 2, 4)] + [a]

BG       = hexc("E9D8A3")   # warm beige
BODY     = hexc("ABABA6")   # panel grey
BORDER   = hexc("262626")
HEADER   = hexc("383838")
TITLE    = hexc("F3EEDF")
INK      = hexc("1C1C1C")
SLATE    = hexc("8FA3B6")
SLATE_HI = hexc("A9BACA")
ORANGE   = hexc("F4A24C")
DARKBTN  = hexc("454545")
KNOB     = hexc("151515")
KNOBRING = hexc("5C5C58")   # grey outline of the knob disc
NEEDLE   = hexc("F2F2F2")
LOGO     = hexc("A6372F")
NOFOCUS  = [0.0, 0.0, 0.0, 0.0]     # no focus frame when a control is clicked

FONT = "Ableton Sans Bold"

# ------------------------------------------------------------------ MONO parameters
DX = 38            # offset of the modules after OSC against the original layout (wider OSC, no TRANS module, OSC DET added)
# name (must match the VST3 parameter name), min, max, default, taper (0 lin, 1 log, >1 pow), kind, extra
WAVES = ["Moog Saw", "Moog Sqr", "TB-303 Saw", "TB-303 Sqr", "Juno-60 Saw", "Juno-60 Sqr", "SH-101 Saw", "SH-101 Sqr", "MS-20 Saw", "MS-20 Sqr", "808 Sine"]   # plugin: Moog / TB-303 / Juno-60 Saw / Square
ROUTES = ["Pre Filter", "Post Filter"]

# ------------------------------------------------------------------ patch building
boxes, lines = [], []
_id = [0]
def nid():
    _id[0] += 1
    return "obj-%d" % _id[0]

def add(box):
    box.setdefault("id", nid())
    boxes.append({"box": box})
    return box["id"]

def connect(src, so, dst, di):
    lines.append({"patchline": {"source": [src, so], "destination": [dst, di]}})

def newobj(text, x, y, w=120, ins=1, outs=1, outtype=None):
    return add({"maxclass": "newobj", "text": text, "patching_rect": [x, y, w, 22],
                "numinlets": ins, "numoutlets": outs, "outlettype": outtype or [""] * outs})

def message(text, x, y, w=120):
    return add({"maxclass": "message", "text": text, "patching_rect": [x, y, w, 22],
                "numinlets": 2, "numoutlets": 1, "outlettype": [""]})

def panel(rect, color, border=0, bordercolor=None, rounded=0):
    return add({"maxclass": "panel", "patching_rect": [10, 10, 20, 20], "presentation": 1,
                "presentation_rect": rect, "background": 1, "ignoreclick": 1,
                "numinlets": 1, "numoutlets": 0,
                "bgcolor": color, "bgfillcolor_type": "color", "bgfillcolor_color": color,
                "border": border, "bordercolor": bordercolor or BORDER, "rounded": rounded,
                "mode": 0})

def label(text, rect, size=9.5, color=INK, just=1, font=FONT):
    return add({"maxclass": "live.comment", "text": text, "patching_rect": [10, 10, 60, 18],
                "presentation": 1, "presentation_rect": rect, "ignoreclick": 1,
                "numinlets": 1, "numoutlets": 0, "fontname": font, "fontsize": size,
                "textcolor": color, "textjustification": just})

# patcher-side plumbing positions
PX = [20]
def px():
    PX[0] += 30
    return PX[0]

# central objects
VST = newobj("vst~ 2 2 %s" % PLUGIN, 700, 900, 200, ins=2, outs=8,
             outtype=["signal", "signal", "", "", "", "", "", ""])
OUTL = newobj("plugout~", 700, 960, 80, ins=2, outs=2, outtype=["signal", "signal"])
connect(VST, 0, OUTL, 0)
connect(VST, 1, OUTL, 1)

MIDIIN = newobj("midiin", 950, 760, 60, ins=1, outs=1, outtype=["int"])
MPARSE = newobj("midiparse", 950, 790, 90, ins=1, outs=8,
                outtype=["", "", "", "int", "int", "", "int", ""])
# MPE (on by default, the patcher's is_mpe below): Live sends each note on its own MIDI channel (2-16) with its
# own pitch bend (per-note pitch expression, +-48 st), plus channel 1 for bends that move every note. So the
# device passes whole MIDI events through, channel included: midiparse's last outlet gives each message as
# "midievent b1 b2 b3" (notes, pitch bend, CCs), the plugin picks the sounding note's channel bend.
MEVT = newobj("route midievent", 950, 830, 100, ins=2, outs=2)
# events wait NOTE_DELAY ms before reaching the plugin, so automation that Live sends
# at the same moment as a note (e.g. the Osc Phase for that note) is always applied first. Even at 0 ms the
# pipe moves the note to the next scheduler tick, after any parameter change of the same tick. Bends and CCs
# take the same pipe, so they stay in order with the notes.
NOTE_DELAY = 3                     # ms; 0 failed in bounces and larger audio buffers needed more than 1
NPIPE = newobj("pipe 0 0 0 %d" % NOTE_DELAY, 1110, 790, 90, ins=4, outs=3, outtype=["int", "int", "int"])
NPACK = newobj("pack 0 0 0", 1110, 815, 70, ins=3, outs=1)
NPRE = newobj("prepend midievent", 1110, 840, 110)
connect(MIDIIN, 0, MPARSE, 0)
connect(MPARSE, 7, MEVT, 0)
# program changes never reach the plugin: the device recalls its own preset slots (PRESETS below), and the plugin
# loading one of its own programs would leave it out of step with the device's controls
PCT = newobj("t l l", 950, 860, 50, ins=1, outs=2)
PCN = newobj("zl nth 1", 1010, 885, 60, ins=2, outs=2)
PCX = newobj("expr ($i1 & 240) != 192", 1010, 910, 150)
PCG = newobj("gate", 950, 935, 40, ins=2, outs=1)
connect(MEVT, 0, PCT, 0)
connect(PCT, 1, PCN, 0); connect(PCN, 0, PCX, 0); connect(PCX, 0, PCG, 0)
connect(PCT, 0, PCG, 1)
connect(PCG, 0, NPIPE, 0)
connect(NPIPE, 0, NPACK, 0); connect(NPIPE, 1, NPACK, 1); connect(NPIPE, 2, NPACK, 2)
connect(NPACK, 0, NPRE, 0)
# after a program change the device holds notes until the preset has loaded: the preset's controls (live.*)
# change on Max's main thread, so notes are sent through the same main-thread queue (deferlow, first in first
# out) until the recall is done, then go straight to the plugin again. Only notes right after a program change
# wait (a few ms); see PRESETS below.
NGATE = newobj("gate 2 1", 1110, 865, 60, ins=2, outs=2)
NDEFER = newobj("deferlow", 1180, 890, 60)
connect(NPRE, 0, NGATE, 1)
connect(NGATE, 0, VST, 0)
connect(NGATE, 1, NDEFER, 0); connect(NDEFER, 0, VST, 0)

# refresh: push every control value to the plugin when the device loads
THIS = newobj("live.thisdevice", 20, 760, 100, ins=1, outs=3, outtype=["bang", "int", "int"])
DEL = newobj("delay 300", 20, 790, 70, ins=2, outs=1, outtype=["bang"])
TRIG = newobj("t b b", 20, 820, 50, ins=1, outs=2, outtype=["bang", "bang"])
# Windows: vst~ may not find "MONO.vst3" by name, so if the plugin exists in the standard Windows
# VST3 folder, load it from there by full path (on a Mac the file isn't found and nothing happens)
WIN_VST3 = "C:/Program Files/Common Files/VST3/MONO.vst3"
LOADSEQ = newobj("t b b", 200, 760, 50, ins=1, outs=2, outtype=["bang", "bang"])
WINCHK = message('symbol "%s/Contents/x86_64-win/MONO.vst3"' % WIN_VST3, 200, 790, 420)
FDATE = newobj("filedate", 200, 820, 60, ins=1, outs=1)
WINPLUG = message('plug "%s"' % WIN_VST3, 200, 850, 360)
connect(THIS, 0, LOADSEQ, 0)
connect(LOADSEQ, 1, WINCHK, 0); connect(WINCHK, 0, FDATE, 0)
connect(FDATE, 0, WINPLUG, 0); connect(WINPLUG, 0, VST, 0)
# macOS: if MONO.vst3 is in the system VST3 folder, load it from there by full path. Max does not expand "~",
# so the user folder (~/Library/...) cannot be addressed this way; there the plain "MONO.vst3" name lookup of
# vst~ is used, which is safe now that only the VST3 is built.
MACCHK = message('symbol "/Library/Audio/Plug-Ins/VST3/MONO.vst3/Contents/MacOS/MONO"', 640, 790, 400)
MACFD = newobj("filedate", 640, 820, 60, ins=1, outs=1)
MACPLUG = message('plug "/Library/Audio/Plug-Ins/VST3/MONO.vst3"', 640, 850, 300)
connect(LOADSEQ, 1, MACCHK, 0); connect(MACCHK, 0, MACFD, 0); connect(MACFD, 0, MACPLUG, 0); connect(MACPLUG, 0, VST, 0)
connect(LOADSEQ, 0, TRIG, 0)                 # then push every control value to the plugin
connect(THIS, 0, DEL, 0)
connect(DEL, 0, TRIG, 0)

# debug helpers (patcher view only)
for i, t in enumerate(["plug %s" % PLUGIN, "params", "open"]):
    m = message(t, 950 + i * 110, 900, 100)
    connect(m, 0, VST, 0)

# The plugin's own parameter names (what vst~ is addressed by) are kept to 12 characters or less:
# vst~ silently ignored "Filter Env Amount" (17), so names longer than 12 are mapped here from the
# Live dial names. tools/check_param_names.py checks every name sent to vst~ exists in the plugin.
VST_NAMES = {'Velocity Sens': 'Vel Sens', 'Filter Env Amount': 'Filter Env', 'Filter Velocity': 'Filter Vel', 'Filter Key Track': 'Filter Key', 'Drive Position': 'Drive Pos', 'Amp Attack Curve': 'Amp A Curve', 'Amp Decay Curve': 'Amp D Curve', 'Filter Attack': 'Flt Attack', 'Filter Decay': 'Flt Decay', 'Filter Attack Curve': 'Flt A Curve', 'Filter Decay Curve': 'Flt D Curve', 'Pitch Attack Curve': 'Pit A Curve', 'Pitch Decay Curve': 'Pit D Curve', 'Pitch Env Depth': 'Pitch Depth', 'Pitch Attack': 'Pit Attack', 'Pitch Decay': 'Pit Decay', 'Ignore Note Off': 'Ignore Off'}

def wire_param(ui_id, vst_name, mn, mx, taper, x, y, refresh=True):
    """ui value (plain) -> normalized -> 'Name value' -> vst~"""
    vst_name = VST_NAMES.get(vst_name, vst_name)
    rng = mx - mn
    if taper == "db":                         # value in dB, plugin's amplitude taper: normalized = linear gain
        g0 = 10 ** (mn / 20.0); g1 = 10 ** (mx / 20.0)
        expr = "expr (pow(10.\\, max($f1\\, %g) / 20.) - %g) / %g" % (mn, g0, g1 - g0)
    elif taper == "gain":                       # plugin uses the amplitude taper: normalized = linear gain
        g0 = 10 ** (mn / 20.0); g1 = 10 ** (mx / 20.0)
        expr = "expr (max($f1\\, %g) - %g) / %g" % (g0, g0, g1 - g0)
    elif taper == "amp":
        expr = "expr (max(20. * log10(max($f1\\, 0.000001))\\, %g) - (%g)) / %g" % (mn, mn, rng)
    elif taper == 1:
        expr = "expr log(max($f1\\, %g) / %g) / log(%g / %g)" % (mn, mn, mx, mn)
    elif taper > 1:
        expr = "expr pow(max(0.\\, ($f1 - (%g)) / %g)\\, 1. / %g)" % (mn, rng, taper)
    else:
        expr = "expr ($f1 - (%g)) / %g" % (mn, rng)
    e = newobj(expr, x, y + 56, 250)
    p = newobj('prepend "%s"' % vst_name, x, y + 84, 200)
    connect(ui_id, 0, e, 0)
    connect(e, 0, p, 0)
    connect(p, 0, VST, 0)
    if refresh:
        connect(TRIG, 0, ui_id, 0)   # re-send on load (not for live.text toggles: a bang would flip them)

PIDX = [0]
def pslot():
    i = PIDX[0]; PIDX[0] += 1
    return 20 + (i % 6) * 270, 40 + (i // 6) * 130

def saved(longname, shortname, ptype, mn, mx, init, unitstyle=1, units=None, exponent=1.0, enum=None):
    if unitstyle == 5 and ptype == 0:
        ptype = 1          # percent values as integers
    v = {"parameter_longname": longname, "parameter_shortname": shortname, "parameter_type": ptype,
         "parameter_mmin": mn, "parameter_mmax": mx, "parameter_initial": [init],
         "parameter_initial_enable": 1, "parameter_unitstyle": unitstyle}
    if units: v["parameter_units"] = units
    if exponent != 1.0: v["parameter_exponent"] = exponent
    if enum: v["parameter_enum"] = enum
    return {"valueof": v}

DISC = 29          # black knob disc drawn behind the (transparent) live.dial arc

def knob(vst_name, short, mn, mx, init, taper, rect, unitstyle, units=None, exponent=1.0, big=False, vrange=None, label_src=None, saved_style=None, inf_at=None):
    rx, ry, rw, rh = rect
    cx, cy = rx + rw / 2.0, ry + 12.5 * rw / 39.0
    dsz = DISC * rw / 39.0
    add({"maxclass": "panel", "patching_rect": [10, 10, 20, 20], "presentation": 1,
         "presentation_rect": [round(cx - dsz / 2, 1), round(cy - dsz / 2, 1), round(dsz, 1), round(dsz, 1)],
         "background": 1, "ignoreclick": 1, "numinlets": 1, "numoutlets": 0, "shape": 1, "mode": 0,
         "rounded": int(dsz), "border": 2, "bordercolor": KNOBRING,
         "bgcolor": KNOB, "bgfillcolor_type": "color", "bgfillcolor_color": KNOB})
    x, y = pslot()
    d = add({"maxclass": "live.dial", "varname": vst_name,
             "patching_rect": [x, y, 44, 48], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 2, "outlettype": ["", "float"], "parameter_enable": 1,
             "showname": 0, "shownumber": 0, "appearance": 0,
             "fontname": FONT, "fontsize": 9.0,
             "activedialcolor": [0.0, 0.0, 0.0, 0.0], "dialcolor": [0.0, 0.0, 0.0, 0.0],   # arc hidden: only the needle is drawn
             "activeneedlecolor": NEEDLE, "needlecolor": NEEDLE,
             "textcolor": INK, "focusbordercolor": NOFOCUS,
             "triangle": 0,
             "saved_attribute_attributes": saved(vst_name, short, 0, mn, mx, init, saved_style or (1 if unitstyle == 99 else unitstyle), units, exponent)})
    vmn, vmx = vrange if vrange else (mn, mx)
    wire_param(d, vst_name, vmn, vmx, taper, x, y + 52)
    value_label(label_src(d, x + 130, y) if label_src else d, rx, ry, rw, unitstyle, units, x + 130, y, inf_at)
    return d

def value_label(dial, rx, ry, rw, unitstyle, units, px_, py_, inf_at=None):
    """value text under a knob, placed by us (Live's own number sits ~2 px too close to the disc).
    Max's sprintf ignores %.1f precision and has no %%, so numbers are built from integers."""
    lab = label("", [rx - 10, ry + 25.2, rw + 20, 13], size=9.0)
    P = [px_, py_]
    def o(text, outs=1, ins=1, w=110):
        P[1] += 24
        return newobj(text, P[0], P[1], w, ins=ins, outs=outs)
    def dec1_pos(src, suffix):                 # x.y for x >= 0
        t10 = o("expr int($f1 * 10. + 0.5)")
        ti = o("t i i", outs=2)
        whole = o("expr $i1 / 10"); frac = o("expr $i1 % 10")
        sp = o("sprintf set %d.%d " + suffix, ins=2)
        connect(src, 0, t10, 0); connect(t10, 0, ti, 0)
        connect(ti, 1, frac, 0); connect(frac, 0, sp, 1)
        connect(ti, 0, whole, 0); connect(whole, 0, sp, 0)
        connect(sp, 0, lab, 0)
    def dec1_signed(src, suffix):              # -x.y / x.y
        tf = o("t f f", outs=2)
        A = o("expr int(abs($f1) * 10. + 0.5)")
        S = o("expr ($f1 < 0.) && (int(abs($f1) * 10. + 0.5) > 0)")
        pk = o("pack 0 0", ins=2)              # A S
        tl = o("t l l l", outs=3)
        ws = o("expr $i1 / 10 + 0 * $i2", ins=2); fr = o("expr $i1 % 10 + 0 * $i2", ins=2); sg = o("expr $i2 + 0 * $i1", ins=2)
        p3 = o("pack 0 0 0", ins=3)            # S whole frac
        rt = o("route 0 1", outs=3, ins=2)
        spp = o("sprintf set %d.%d " + suffix, ins=2); spn = o("sprintf set -%d.%d " + suffix, ins=2)
        connect(src, 0, tf, 0)
        connect(tf, 1, S, 0); connect(S, 0, pk, 1)
        connect(tf, 0, A, 0); connect(A, 0, pk, 0)
        connect(pk, 0, tl, 0)
        connect(tl, 2, fr, 0); connect(fr, 0, p3, 2)
        connect(tl, 1, ws, 0); connect(ws, 0, p3, 1)
        connect(tl, 0, sg, 0); connect(sg, 0, p3, 0)
        connect(p3, 0, rt, 0)
        connect(rt, 0, spp, 0); connect(rt, 1, spn, 0)
        connect(spp, 0, lab, 0); connect(spn, 0, lab, 0)
    def integer(src, suffix, appendsym=None):
        r = o("expr int($f1 + 0.5 * (($f1 >= 0.) * 2 - 1))")
        if appendsym == "%":                   # no literal % in the patch: feed ASCII 37 into %c
            sp = o("sprintf set %d %c", ins=2)
            tc = o("t i 37", outs=2)
            connect(src, 0, r, 0); connect(r, 0, tc, 0)
            connect(tc, 1, sp, 1); connect(tc, 0, sp, 0)
            connect(sp, 0, lab, 0)
            return
        sp = o("sprintf set %d" + (" " + suffix if suffix else ""))
        connect(src, 0, r, 0); connect(r, 0, sp, 0)
        if appendsym:
            ap = o("append " + appendsym)
            connect(sp, 0, ap, 0); connect(ap, 0, lab, 0)
        else:
            connect(sp, 0, lab, 0)

    if unitstyle == 99:                        # linear amplitude 0..2 -> dB, 0 = silence
        sp = o("split 0. 0.00001", outs=2, ins=3)
        inf = o("t b"); msg = message("set -inf dB", P[0] + 120, P[1], 90)
        db = o("expr 20. * log10($f1)")
        connect(dial, 0, sp, 0)
        connect(sp, 0, inf, 0); connect(inf, 0, msg, 0); connect(msg, 0, lab, 0)
        connect(sp, 1, db, 0)
        dec1_signed(db, "dB")
        return lab
    if unitstyle == 3:                         # Hz below 1 kHz, kHz above
        sp = o("split 0. 999.4999", outs=2, ins=3)
        connect(dial, 0, sp, 0)
        integer(sp, "Hz")                      # uses outlet 0 of split
        k = o("/ 1000.", ins=2)
        connect(sp, 1, k, 0)
        dec1_pos(k, "kHz")
    elif unitstyle == 4:
        dec1_signed(dial, "dB")
    elif unitstyle == 5:
        integer(dial, "", appendsym="%")
    elif unitstyle == 7:
        integer(dial, "st")
    elif units and "ms" in units:              # < 10 ms: 0.5 ms / < 1 s: 335 ms / from 1 s: 3.7 s
        s1 = o("split 0. 9.94999", outs=2, ins=3)
        s2 = o("split 9.95 999.4999", outs=2, ins=3)
        sec = o("/ 1000.", ins=2)
        connect(dial, 0, s1, 0)
        dec1_pos(s1, "ms")
        connect(s1, 1, s2, 0)
        integer(s2, "ms")
        if inf_at:                             # top of the range = inf (the plugin holds the note there)
            s3 = o("split 999.5 %g" % (inf_at - 0.5001), outs=2, ins=3)
            inf = o("t b"); msg = message("set inf", P[0] + 120, P[1], 60)
            connect(s2, 1, s3, 0)
            connect(s3, 1, inf, 0); connect(inf, 0, msg, 0); connect(msg, 0, lab, 0)
            connect(s3, 0, sec, 0)
        else:
            connect(s2, 1, sec, 0)
        dec1_pos(sec, "s")
    else:                                      # samples etc.
        integer(dial, (units or "").replace("%.0f", "").strip())
    return lab

def menu(vst_name, short, items, init, rect, fontsize=10.0):
    x, y = pslot()
    m = add({"maxclass": "live.menu", "varname": vst_name,
             "patching_rect": [x, y, 100, 15], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 3, "outlettype": ["", "", "float"], "parameter_enable": 1,
             "fontname": FONT, "fontsize": fontsize,
             "bgcolor": SLATE, "activebgcolor": SLATE, "bgfillcolor_type": "color",
             "bgfillcolor_color": SLATE, "textcolor": INK, "activetextcolor": INK,
             "tricolor": INK, "arrowcolor": INK, "bordercolor": BORDER, "focusbordercolor": NOFOCUS,
             "saved_attribute_attributes": saved(vst_name, short, 2, 0, len(items) - 1, init, 0, enum=items)})
    wire_param(m, vst_name, 0, len(items) - 1, 0, x, y + 52)
    return m

def tab(vst_name, short, items, init, rect):
    x, y = pslot()
    t = add({"maxclass": "live.tab", "varname": vst_name, "num_lines_patching": 1, "num_lines_presentation": 1,
             "patching_rect": [x, y, 80, 18], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 3, "outlettype": ["", "", "float"], "parameter_enable": 1,
             "fontname": FONT, "fontsize": 10.0,
             "bgcolor": DARKBTN, "activebgcolor": DARKBTN, "bgoncolor": ORANGE, "activebgoncolor": ORANGE,
             "textcolor": TITLE, "textoncolor": INK, "bordercolor": BORDER, "focusbordercolor": NOFOCUS,
             "rounded": 0, "spacing_x": 2,
             "saved_attribute_attributes": saved(vst_name, short, 2, 0, len(items) - 1, init, 0, enum=items)})
    wire_param(t, vst_name, 0, len(items) - 1, 0, x, y + 52)
    return t

def toggle(vst_name, short, text, init, rect, size=10.0, oncolor=None, ontext=None, offcolor=None):
    x, y = pslot()
    t = add({"maxclass": "live.text", "varname": vst_name, "mode": 1, "text": text, "texton": text,
             "patching_rect": [x, y, 60, 18], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""], "parameter_enable": 1,
             "fontname": FONT, "fontsize": size,
             "bgcolor": offcolor or DARKBTN, "activebgcolor": offcolor or DARKBTN, "bgoncolor": oncolor or ORANGE, "activebgoncolor": oncolor or ORANGE,
             "textcolor": ontext or INK, "textoffcolor": TITLE, "activetextcolor": ontext or INK, "activetextoncolor": ontext or INK,
             "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "rounded": 0,
             "saved_attribute_attributes": saved(vst_name, short, 2, 0, 1, init, 0, enum=["off", "on"])})
    wire_param(t, vst_name, 0, 1, 0, x, y + 52, refresh=False)
    return t

# ------------------------------------------------------------------ curve boxes
def numbox(vst_name, short, mn, mx, init, rect, units):
    x, y = pslot()
    n = add({"maxclass": "live.numbox", "varname": vst_name,
             "patching_rect": [x, y, 44, 15], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 2, "outlettype": ["", "float"], "parameter_enable": 1,
             "fontname": FONT, "fontsize": 9.0, "textjustification": 1,
             "bgcolor": DARKBTN, "activebgcolor": DARKBTN, "textcolor": TITLE, "activetextcolor": ORANGE,
             "tricolor": TITLE, "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "triangle": 0,
             "saved_attribute_attributes": saved(vst_name, short, 0, mn, mx, init, 9 if units else 5, units)})
    wire_param(n, vst_name, mn, mx, 0, x, y)
    return n, x, y

def curve_box(vst_name, short, init, rect, is_decay):
    """Box with the drawn curve: click/drag pulls the curve towards the mouse.
    The value (-100..100 %) lives in a live.numbox below the box (automatable)."""
    bx, by, W, Hh = rect
    P = 3                      # inner padding (px)
    N = 24                     # line segments
    R = Hh - 2 * P
    XW = W - 2 * P
    panel([bx - 1, by - 1, W + 2, Hh + 2], BORDER)
    n, x, y = numbox(vst_name, short, -100, 100, init, [bx - 3, by + Hh + 3, W + 6, 14], None)
    lx, ly = x + 120, y
    lcd = add({"maxclass": "lcd", "patching_rect": [lx, ly + 110, W, Hh], "presentation": 1,
               "presentation_rect": [bx, by, W, Hh], "numinlets": 1, "numoutlets": 4,
               "outlettype": ["list", "list", "int", ""], "local": 0, "idle": 0, "border": 0,
               "bgcolor": SLATE})
    # mouse -> value
    unp = newobj("unpack 0 0", lx, ly + 140, 70, ins=1, outs=2, outtype=["int", "int"])
    sign = -1.0 if is_decay else 1.0
    mexpr = newobj("expr max(-100.\\, min(100.\\, %g * (%g - $f1) / %g * 100.))" % (sign, Hh / 2.0, Hh / 2.0 - P),
                   lx, ly + 165, 250)
    connect(lcd, 0, unp, 0)
    connect(unp, 1, mexpr, 0)
    connect(mexpr, 0, n, 0)
    # value -> drawing
    K = "($f2 * 0.09 + 0.002 * (($f2 >= 0) * 2 - 1))"
    g = "((1. - exp(-%s * $i1 / %d.)) / (1. - exp(-%s)))" % (K, N, K)
    yv = ("(1. - %s)" % g) if is_decay else g
    yexpr = newobj("expr %d + (1. - %s) * %d" % (P, yv, R), x, y + 200, 250)
    xexpr = newobj("expr %d + $i1 * %g" % (P, XW / float(N)), x + 260, y + 200, 120)
    tf = newobj("t b f", x, y + 120, 40, ins=1, outs=2, outtype=["bang", "float"])
    tbb = newobj("t b b", x, y + 145, 40, ins=1, outs=2, outtype=["bang", "bang"])
    start_y = P if is_decay else Hh - P
    setup = message("brgb %d %d %d, clear, frgb 22 22 22, pensize 2 2, moveto %d %d"
                    % (int(SLATE[0] * 255), int(SLATE[1] * 255), int(SLATE[2] * 255), P, start_y),
                    x + 60, y + 145, 300)
    uzi = newobj("uzi %d" % N, x, y + 172, 50, ins=2, outs=3, outtype=["bang", "bang", "int"])
    ti = newobj("t i i", x, y + 230, 40, ins=1, outs=2, outtype=["int", "int"])
    pk = newobj("pack 0 0", x, y + 260, 60, ins=2, outs=1)
    pre = newobj("prepend lineto", x, y + 285, 90)
    connect(n, 0, tf, 0)
    connect(tf, 1, yexpr, 1)
    connect(tf, 0, tbb, 0)
    connect(tbb, 1, setup, 0)
    connect(setup, 0, lcd, 0)
    connect(tbb, 0, uzi, 0)
    connect(uzi, 2, ti, 0)
    connect(ti, 1, yexpr, 0)
    connect(yexpr, 0, pk, 1)
    connect(ti, 0, xexpr, 0)
    connect(xexpr, 0, pk, 0)
    connect(pk, 0, pre, 0)
    connect(pre, 0, lcd, 0)


# ── ◀ ▶ stepper buttons next to a menu (wrap around)
SPX = [1300]
def stepper(menu_id, count, rect_prev, rect_next):
    px_, py_ = SPX[0], 700; SPX[0] += 240
    for k, (txt, rect, expr) in enumerate((("◀", rect_prev, "expr ($i1 + %d) %% %d" % (count - 1, count)),
                                          ("▶", rect_next, "expr ($i1 + 1) %% %d" % count))):
        b = add({"maxclass": "live.text", "mode": 0, "text": txt, "texton": txt,
                 "patching_rect": [px_ + k * 110, py_, 30, 18], "presentation": 1, "presentation_rect": rect,
                 "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""], "parameter_enable": 0,
                 "fontname": FONT, "fontsize": 8.0, "bgcolor": SLATE, "activebgcolor": SLATE,
                 "bgoncolor": ORANGE, "activebgoncolor": ORANGE, "textcolor": INK, "textoffcolor": INK,
                 "activetextcolor": INK, "activetextoncolor": INK, "bordercolor": BORDER, "rounded": 0})
        r = newobj("route bang", px_ + k * 110, py_ + 25, 70, ins=2, outs=2, outtype=["", ""])
        sl = newobj("sel 1", px_ + k * 110 + 75, py_ + 25, 40, ins=2, outs=2, outtype=["bang", ""])
        st = newobj("i", px_ + k * 110, py_ + 90, 40, ins=2, outs=1, outtype=["int"])
        e = newobj(expr, px_ + k * 110, py_ + 115, 100)
        connect(menu_id, 0, st, 1)
        connect(b, 0, r, 0); connect(r, 0, st, 0); connect(r, 1, sl, 0); connect(sl, 0, st, 0)
        connect(st, 0, e, 0)
        connect(e, 0, menu_id, 0)



VPITCH, VGLYPH, VPAD = 9.0, 6.5, 3.7
def vbar_height(n):
    return round((n - 1) * VPITCH + VGLYPH + 10)
def vletters(text, bx, by, bh, keep=False):
    """stack the letters of text inside a bar (bx, by, 12, bh); returns the label ids"""
    n = len(text)
    top = by + (bh - ((n - 1) * VPITCH + VGLYPH)) / 2.0 - VPAD
    return [label(ch, [bx - 2, round(top + i * VPITCH, 1), 12, 12], size=8.0) for i, ch in enumerate(text)]   # -2: measured in Live

def phase_button(vst_name, short, bx, by):
    # measured in Live: title caps span y 11.0..22.4; live.text draws its box ~1.5 px inside its rect
    toggle(vst_name, short, "", 0, [bx, 7.5, 18, 15.5], size=9.0, oncolor=hexc("E5483A"), ontext=hexc("FFFFFF"), offcolor=LOGO)
    label("Ø", [bx, 7.75, 18, 13], size=9.0, color=TITLE)

# ------------------------------------------------------------------ layout
H = 169
TOP, PANEL_H, HEAD_H = 3, 163, 21
K = 39            # knob box size
STEP = 41

def section(title, x, w):
    panel([x, TOP, w, PANEL_H], BODY, border=2, bordercolor=BORDER, rounded=4)
    panel([x + 2, TOP + 2, w - 4, HEAD_H], HEADER)
    label(title, [x + 6, TOP + 1, w - 10, HEAD_H + 2], size=15.0, color=TITLE, just=0)

def knob_at(x, y, name, short, mn, mx, init, taper, caption, unitstyle, units=None, exponent=1.0, size=K, vrange=None, capsize=8.5, **kw):
    knob(name, short, mn, mx, init, taper, [x, y, size, size + 13], unitstyle, units, exponent, vrange=vrange, **kw)   # value text ~4 px under the disc   # taller box: value text sits below the disc
    label(caption, [x - 10, y + size - 5, size + 20, 13], size=capsize)   # just under the value text

MS = "%.1f ms"
LEVEL_EXP = 0.26303          # -60..+12 dB level knob with 0 dB at the centre
PCT = None

def env_column(x, title, prefix, a_def, d_def, ac_def, dc_def, d_max, depth=False, d_inf=False):
    label(title, [x + 5, 34, 80, 13], size=10.0, just=0)
    panel([x + 50, 40, (2 * STEP - 4) - 50 if not depth else (3 * STEP - 2) - 50, 1], BORDER)
    knob_at(x + 2, 50, prefix + " Attack", "Attack", 0, 2000, a_def, 3, "ATTACK", 9, MS, 3.0)
    knob_at(x + 2 + STEP, 50, prefix + " Decay",  "Decay", 1, d_max, d_def, 3, "DECAY", 9, MS, 3.0,
            inf_at=d_max if d_inf else None)
    curve_box(prefix + " Attack Curve", "A Crv", ac_def, [x + 6, 113, 30, 22], False)
    curve_box(prefix + " Decay Curve",  "D Crv", dc_def, [x + 6 + STEP, 113, 30, 22], True)

# background
OX = 26           # extra OUT width for the preset row (slot / LOAD / SAVE)
WIDTH = 804 + DX + OX
ROW1_Y, ROW2_Y = 50, 105
CAP2 = ROW2_Y + K - 5           # y of the second-row captions (same as knob captions)
panel([0, 0, WIDTH, H], BG)

# 1 ── OSC: wave menu, LEVEL / TUNE / VEL over SUB / PHASE / GLIDE, toggles along the bottom
x = 4; w = 132
O0, O1, O2 = x + 6, x + 6 + STEP, x + 6 + 2 * STEP
section("OSC", x, w)
km = menu("Wave", "Wave", WAVES, 0, [x + 6, 29, w - 42, 17], fontsize=9.0)
stepper(km, len(WAVES), [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])
knob_at(O0, ROW1_Y, "Osc Level",     "Level", 0, 2, 1, "gain", "LEVEL", 99, vrange=(-60, 6.0206))   # silence .. 0 dB (centre) .. +6 dB
knob_at(O1, ROW1_Y, "Tune",          "Tune", -24, 24, 0, 0, "TUNE", 7)
knob_at(O2, ROW1_Y, "Velocity Sens", "Vel", 0, 100, 50, 0,  "VEL", 5)
knob_at(O0, ROW2_Y, "Sub Level",     "Sub", 0, 2, 0, "gain", "SUB", 99, vrange=(-60, 6.0206))      # one octave down, off by default
knob_at(O1, ROW2_Y, "Osc Phase",     "Phase", 0, 360, 0, 0, "PHASE", 9, "%.0f deg")                # start phase when RESET is on
knob_at(O2, ROW2_Y, "Glide",         "Glide", 0, 2000, 0, 3, "GLIDE", 9, MS, 3.0)                    # legato is always on; legato notes slide
# bottom row: sub wave (SQR / SINE), RESET (orange = restart at PHASE on every note, off = free running)
KEY_Y = CAP2 + 12
def _restyle(bid, **kw):
    for bx_ in boxes:
        if bx_["box"]["id"] == bid:
            bx_["box"].update(kw)
def cycle_box(vst_name, short, items, shown, init, rect, px_, py_):
    """click-to-cycle box: a hidden live.menu holds the parameter, a live.text takes the clicks, a label shows it"""
    m = menu(vst_name, short, items, init, [0, 0, 60, 16], fontsize=8.0)
    for bx_ in boxes:
        if bx_["box"]["id"] == m:
            bx_["box"]["presentation"] = 0
            del bx_["box"]["presentation_rect"]
    n = len(items)
    hit = add({"maxclass": "live.text", "mode": 1, "text": "", "texton": "",
               "patching_rect": [px_, py_, 20, 60], "presentation": 1, "presentation_rect": rect,
               "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""], "parameter_enable": 0,
               "fontname": FONT, "fontsize": 8.0, "bgcolor": SLATE, "activebgcolor": SLATE,
               "bgoncolor": SLATE, "activebgoncolor": SLATE, "bordercolor": BORDER, "rounded": 0})
    tb = newobj("t b", px_, py_ + 70, 30, ins=1, outs=1, outtype=["bang"])
    st = newobj("i", px_, py_ + 100, 40, ins=2, outs=1, outtype=["int"])
    ex = newobj("expr ($i1 + 1) %% %d" % n, px_, py_ + 130, 110)
    connect(m, 0, st, 1); connect(hit, 0, tb, 0); connect(tb, 0, st, 0)
    connect(st, 0, ex, 0); connect(ex, 0, m, 0)
    lab = label(shown[init], [rect[0], rect[1] - 2, rect[2], 14], size=8.0)
    sel = newobj("sel " + " ".join(str(i) for i in range(n)), px_ + 150, py_ + 70, 90, ins=1, outs=n + 1,
                 outtype=["bang"] * n + [""])
    connect(m, 0, sel, 0)
    for i in range(n):
        mm = message("set %s" % shown[i], px_ + 150, py_ + 100 + i * 25, 80)
        connect(sel, i, mm, 0); connect(mm, 0, lab, 0)
    return m

# note delay (device only, not a plugin parameter, hidden from the panel; fixed at NOTE_DELAY): how long notes
# wait so same-time automation lands first. Same structure as the build that was tested working in Live.
_ndx, _ndy = pslot()
_nd = add({"maxclass": "live.numbox", "varname": "Note Delay",
           "patching_rect": [_ndx, _ndy, 44, 15], "presentation": 0, "presentation_rect": [O2, KEY_Y, 39, 12],
           "numinlets": 1, "numoutlets": 2, "outlettype": ["", "float"], "parameter_enable": 1,
           "fontname": FONT, "fontsize": 8.0, "textjustification": 1,
           "bgcolor": SLATE, "activebgcolor": SLATE, "textcolor": INK, "activetextcolor": INK,
           "tricolor": INK, "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "triangle": 0,
           "saved_attribute_attributes": saved("Note Delay", "NoteDly", 0, 0, 20, NOTE_DELAY, 9, "DLY %.0f")})
connect(_nd, 0, NPIPE, 3)
connect(TRIG, 0, _nd, 0)                     # re-send the saved delay on load
# report the delay to Live as the device's latency (in samples) so Delay Compensation lines MONO up with the
# other tracks: Note Delay ms x sample rate -> "latency N" -> thispatcher (deferred, as on device load the
# value is otherwise reset). The saved patcher attribute holds the default (NOTE_DELAY at 48 kHz) until then.
_dsp = newobj("dspstate~", _ndx, _ndy + 30, 70, ins=1, outs=4, outtype=["int", "float", "int", "int"])
_lpk = newobj("pak %d. 48000." % NOTE_DELAY, _ndx, _ndy + 55, 90, ins=2, outs=1)
_lex = newobj("expr int($f1 * $f2 / 1000. + 0.5)", _ndx, _ndy + 80, 190, ins=2, outs=1)
_lms = newobj("prepend latency", _ndx, _ndy + 105, 100)
_ldf = newobj("deferlow", _ndx, _ndy + 130, 60)
_ltp = newobj("thispatcher", _ndx, _ndy + 155, 80, ins=1, outs=2, outtype=["", ""])
connect(_nd, 0, _lpk, 0); connect(_dsp, 1, _lpk, 1)
connect(_lpk, 0, _lex, 0); connect(_lex, 0, _lms, 0); connect(_lms, 0, _ldf, 0); connect(_ldf, 0, _ltp, 0)
connect(THIS, 0, _dsp, 0)                    # ask for the sample rate once the device is loaded
# sub wave, one octave down: SQR / SINE
cycle_box("Sub Wave", "SubWave", ["Square", "Sine"], ["SQR", "SINE"], 1, [O0, KEY_Y, 39, 12], 3400, 700)
toggle("Phase Reset", "Reset", "RESET", 0, [O1, KEY_Y, 39, 12], size=8.0, offcolor=SLATE)
# 1-SHOT (orange = key releases are ignored: the amp envelope's decay ends each note)
toggle("Ignore Note Off", "1-Shot", "1-SHOT", 0, [O2, KEY_Y, 39, 12], size=8.0, offcolor=SLATE)

# 1b ── OSC DET: osc 2, a copy of the selected wave. DETUNE puts osc 2 a fixed number of Hz above osc 1 so the
# two beat once per note division at the host tempo; BEAT sets where in that division the beating is loudest
# (0 % = on the grid line); +1 OCT raises osc 2 an octave (it then beats against osc 1's 2nd harmonic).
x = 140; w = 86
section("OSC DET", x, w)
DETUNES = ["Off", "4 Bars", "2 Bars", "1 Bar", "1/2D", "1/2", "1/4D", "1/2T", "1/4", "1/8D", "1/4T", "1/8", "1/16D", "1/8T",
           "1/16", "1/16T", "1/32"]   # same order as kDetuneNames in the plugin
dd = menu("Osc 2 Detune", "Osc2 Det", DETUNES, 0, [x + 6, 29, w - 42, 17], fontsize=9.0)
stepper(dd, len(DETUNES), [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])
knob_at(x + (w - K) / 2.0, ROW1_Y, "Osc 2 Level", "Osc2 Lvl", 0, 2, 0, "gain", "LEVEL", 99, vrange=(-60, 6.0206))   # off by default
knob_at(x + (w - K) / 2.0, ROW2_Y, "Osc 2 Beat", "Beat", 0, 100, 0, 0, "BEAT", 5)
toggle("Osc 2 Octave", "Osc2 Oct", "+1 OCT", 0, [x + (w - 52) / 2.0, CAP2 + 12, 52, 12], size=8.0, offcolor=SLATE)

# 2 ── FILTER: type+slope in one menu
x = 192 + DX; w = 132
C0, C1, C2 = x + 6, x + 6 + STEP, x + 6 + 2 * STEP          # same spacing as OSC
section("FILTER", x, w)

# filter models: Juno-60 = IR3109 OTA, Fat = Moog-style ladder, Acid = 303-style diode ladder
FTYPES = ["Moog 12", "Moog 24", "TB-303", "TB-303 JC", "Juno-60 12", "Juno-60 24", "Juno-106", "SH-101", "MS-20"]   # grouped by machine; same order as the plugin
ft = menu("Filter Mode", "Filter", FTYPES, FTYPES.index("Moog 12"), [x + 6, 29, w - 42, 17])
stepper(ft, len(FTYPES), [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])

# cutoff: the knob is a position (0..100 %, sent linearly); the plugin turns it into Hz with the selected
# filter's own panel range (cutoffKnobHz in MonoDSP.hpp). The value label shows those Hz, same formulas.
_FI = {n: i for i, n in enumerate(FTYPES)}
CUTOFF_HZ = ("expr min(20000.\\, "
    "($i2 == %d || $i2 == %d) * 20. * pow(1000.\\, $f1 * 0.01)" % (_FI["Moog 12"], _FI["Moog 24"]) +   # Moog
    " + ($i2 == %d || $i2 == %d) * 28. * exp(7.262 * $f1 * 0.01)" % (_FI["Juno-60 12"], _FI["Juno-60 24"]) +                 # Juno-60
    " + ($i2 == %d || $i2 == %d) * 120. * pow(19.95\\, $f1 * 0.01)" % (_FI["TB-303"], _FI["TB-303 JC"]) +                 # TB-303
    " + ($i2 == %d) * 50. * pow(300.\\, $f1 * 0.01)" % _FI["MS-20"] +                                                      # MS-20
    " + ($i2 == %d) * max(7.\\, min(11550.\\, 268.4 * pow(2.\\, 12.464 * $f1 * 0.01 - 6.232)))" % _FI["SH-101"] +        # SH-101
    " + ($i2 == %d) * pow(2.\\, ((((-20.02725 * $f1 * 0.01 + 37.656787) * $f1 * 0.01 - 24.540399) * $f1 * 0.01" % _FI["Juno-106"] +
    " + 6.543372) * $f1 * 0.01 + 13.452711) * $f1 * 0.01 + 2.534583))")              # Juno-106
def cutoff_hz_src(dial, px_, py_):
    pk = newobj("pak 0. 0", px_ + 260, py_, 70, ins=2, outs=1)
    ex = newobj(CUTOFF_HZ, px_ + 260, py_ + 26, 400, ins=2, outs=1)
    connect(dial, 0, pk, 0); connect(ft, 0, pk, 1); connect(pk, 0, ex, 0)
    return ex
knob_at(C0, ROW1_Y, "Cutoff",            "Cutoff", 0, 100, 25, 0, "CUTOFF", 3, label_src=cutoff_hz_src, saved_style=1)
knob_at(C1, ROW1_Y, "Resonance",         "Res", 0, 100, 50, 0,         "RES", 5)
knob_at(C0, ROW2_Y, "Filter Env Amount", "Env", 0, 96, 48, 0,          "ENV", 7)
knob_at(C2, ROW1_Y, "Filter Drive",      "FDrive", 0, 24, 0, 0,        "DRIVE", 4)
knob_at(C1, ROW2_Y, "Filter Velocity",   "Vel", 0, 100, 0, 0,          "VEL", 5)
knob_at(C2, ROW2_Y, "Filter Key Track",  "KeyTrk", 0, 100, 0, 0,      "KEYTRK", 5)

# 3 ── DRIVE (own module): knob on top, type and position menus below
x = 328 + DX; w = 86
section("DRIVE", x, w)
dt = menu("Drive Type", "DrvType", ["Tanh", "Diode", "Tube", "Tape", "Fuzz", "Scream", "Trafo", "Hard", "Fold", "Rect"], 0, [x + 6, 29, w - 42, 17], fontsize=9.0)
stepper(dt, 10, [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])
knob_at(x + (w - K) / 2.0, ROW1_Y, "Drive", "Drive", 0, 36, 0, 0, "DRIVE", 4)
knob_at(x + (w - K) / 2.0, ROW2_Y, "Drive Tone", "Tone", -100, 100, 0, 0, "TONE", 5)   # darker .. flat (centre) .. brighter
# drive position: click-to-cycle box (parameter = hidden live.menu)
dm_ = menu("Drive Position", "DrvPos", ["Pre Flt", "Post Flt"], 1, [0, 0, 60, 16], fontsize=9.0)
for bx_ in boxes:
    if bx_["box"]["id"] == dm_:
        bx_["box"]["presentation"] = 0
        del bx_["box"]["presentation_rect"]
DB_W, DB_H = 52, 12
DB_X, DB_Y = x + (w - DB_W) / 2.0, CAP2 + 12          # bottom of the module, same row as OSC's toggles
dbar = add({"maxclass": "live.text", "mode": 1, "text": "", "texton": "",
            "patching_rect": [2900, 700, 20, 60], "presentation": 1, "presentation_rect": [DB_X, DB_Y, DB_W, DB_H],
            "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""], "parameter_enable": 0,
            "fontname": FONT, "fontsize": 8.0, "bgcolor": SLATE, "activebgcolor": SLATE,
            "bgoncolor": SLATE, "activebgoncolor": SLATE, "bordercolor": BORDER, "rounded": 0})
dtb = newobj("t b", 2900, 770, 30, ins=1, outs=1, outtype=["bang"])
dst = newobj("i", 2900, 800, 40, ins=2, outs=1, outtype=["int"])
dex = newobj("expr ($i1 + 1) % 2", 2900, 830, 110)
connect(dm_, 0, dst, 1)
connect(dbar, 0, dtb, 0); connect(dtb, 0, dst, 0)
connect(dst, 0, dex, 0); connect(dex, 0, dm_, 0)
DPOS = ["PRE FLT", "POST FLT"]
dlab = label(DPOS[0], [DB_X, DB_Y - 2, DB_W, 14], size=8.0)
dsl = newobj("sel 0 1", 3050, 770, 70, ins=1, outs=3, outtype=["bang", "bang", ""])
connect(dm_, 0, dsl, 0)
for opt in range(2):
    mm = message("set %s" % DPOS[opt], 3050, 800 + opt * 25, 80)
    connect(dsl, opt, mm, 0); connect(mm, 0, dlab, 0)

# 5 ── OUT module: VOL over REMOVE MUD, phase next to VOL, ENV fold in the header
x = 418 + DX; w = 68 + OX
OK_ = x + 8 + OX / 2.0                        # knob column
section("OUT", x, w)
knob_at(OK_, ROW1_Y, "Output", "Vol", -24, 12, 0, 0, "VOL", 4)
phase_button("Output Phase", "OPhase", x + 45 + OX, 9.5)
# bell fixed at the plugin defaults (300 Hz, Q 1); only the cut depth is exposed
knob_at(OK_, ROW2_Y, "Bell Gain", "Mud", -24, 0, 0, 0, "MUD", 4)

# ── fold handle: hides / shows the ENVELOPES box by resizing the device (live.thisdevice setwidth)
COLLAPSED_W = 490 + DX + OX
fold = add({"maxclass": "live.text", "varname": "Envelopes Open", "mode": 1, "text": "", "texton": "",
            "patching_rect": [20, 700, 30, 40], "presentation": 1, "presentation_rect": [418 + DX + OX + 51, 91 - vbar_height(3) / 2.0, 12, vbar_height(3)],
            "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""], "parameter_enable": 1,
            "fontname": FONT, "fontsize": 13.0,
            "bgcolor": SLATE, "activebgcolor": SLATE, "bgoncolor": ORANGE, "activebgoncolor": ORANGE,   # orange = envelopes open
            "textcolor": INK, "textoffcolor": INK, "activetextcolor": INK, "activetextoncolor": INK,
            "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "rounded": 0,
            "saved_attribute_attributes": {"valueof": {"parameter_longname": "Envelopes Open", "parameter_shortname": "Env Open",
                "parameter_type": 2, "parameter_mmin": 0, "parameter_mmax": 1, "parameter_enum": ["closed", "open"],
                "parameter_initial": [0], "parameter_initial_enable": 1, "parameter_invisible": 1}}})   # envelopes closed by default
fexpr = newobj("expr $i1 * %d + %d" % (WIDTH - COLLAPSED_W, COLLAPSED_W), 20, 750, 140)
fpre = newobj("prepend setwidth", 20, 778, 110)
connect(fold, 0, fexpr, 0)
connect(fexpr, 0, fpre, 0)
connect(fpre, 0, THIS, 0)
# no bang into the fold toggle on load: a bang flips a live.text toggle (that caused the open-then-close flash).
# Live outputs the stored value itself when the device loads, which sets the width.
vletters("ENV", 418 + DX + OX + 51, 91 - vbar_height(3) / 2.0, vbar_height(3))

# 4 ── ENVELOPES (amp / filter / pitch)
x = 490 + DX + OX; w = 310
section("ENVELOPES", x, w)
env_column(x + 6,                "AMP",    "Amp",    0.5, 2000, 0, -50, 10000, d_inf=True)   # 10 s = inf (holds)
env_column(x + 6 + 2 * STEP,     "FILTER", "Filter", 0.5, 200, 0, 50, 10000)
env_column(x + 6 + 4 * STEP,     "PITCH",  "Pitch",  0,   60,   0, 60, 5000, depth=True)
knob_at(x + 8 + 6 * STEP, 50, "Pitch Env Depth", "Depth", -48, 48, 0, 0, "DEPTH", 7)
for sx in (x + 8 + 2 * STEP - 1.5, x + 8 + 4 * STEP - 1.5):
    panel([sx, 28, 1, 132], hexc("8A8A85"))


# 6 ── PRESETS: 32 slots kept in the device (pattrstorage in parameter mode: saved with the Live set and in
# device presets). Every slot starts as the default sound. The slot box picks a slot (no sound change),
# LOAD recalls it, SAVE stores the current sound in it. MIDI program change 0..31 recalls slot 1..32 (and shows
# it in the slot box), so a sequencer or clip can switch sounds. Same slots and numbering as the plugin's programs.
PRESET_SLOTS = 32
NOT_IN_PRESETS = ["Envelopes Open", "Note Delay", "Preset Slot", "presets"]   # device controls (and the storage), not part of the sound
PS = newobj("pattrstorage ---monopresets @savemode 0 @autorestore 0", 3300, 1000, 330, ins=1, outs=5)
_restyle(PS, varname="presets", parameter_enable=1,
         saved_object_attributes={"parameter_enable": 1, "parameter_mappable": 0,
                                  "client_rect": [100, 100, 500, 400], "storage_rect": [200, 200, 800, 500]},
         saved_attribute_attributes={"valueof": {"parameter_longname": "Preset Slots Data", "parameter_shortname": "Presets",
                                                 "parameter_type": 3, "parameter_invisible": 1,
                                                 "parameter_initial_enable": 0}})
AP = newobj("autopattr @autoname 0", 3300, 940, 140, ins=1, outs=4)
# keep the device controls out of the presets
PSACT = message(", ".join('active "%s" 0' % n for n in NOT_IN_PRESETS), 3300, 970, 420)
connect(THIS, 0, PSACT, 0); connect(PSACT, 0, PS, 0)

# UI: OUT module, bottom row (slot box, LOAD, SAVE)
_ox = 418 + DX
pslot_ = add({"maxclass": "live.numbox", "varname": "Preset Slot",
              "patching_rect": [3300, 1060, 44, 15], "presentation": 1, "presentation_rect": [_ox + 5, KEY_Y, 24, 12],
              "numinlets": 1, "numoutlets": 2, "outlettype": ["", "float"], "parameter_enable": 1,
              "fontname": FONT, "fontsize": 8.0, "textjustification": 1,
              "bgcolor": SLATE, "activebgcolor": SLATE, "textcolor": INK, "activetextcolor": INK,
              "tricolor": INK, "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "triangle": 0,
              "saved_attribute_attributes": saved("Preset Slot", "Slot", 1, 1, PRESET_SLOTS, 1, 9, "%d")})
SLOTI = newobj("i 1", 3300, 1090, 40, ins=2, outs=1, outtype=["int"])
connect(pslot_, 0, SLOTI, 1)
def preset_button(text, rect, px_, verb):
    b = add({"maxclass": "live.text", "mode": 0, "text": text, "texton": text,
             "patching_rect": [px_, 1120, 34, 15], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""], "parameter_enable": 0,
             "fontname": FONT, "fontsize": 8.0, "bgcolor": SLATE, "activebgcolor": SLATE,
             "bgoncolor": ORANGE, "activebgoncolor": ORANGE, "textcolor": INK, "textoffcolor": INK,
             "activetextcolor": INK, "activetextoncolor": INK, "bordercolor": BORDER, "rounded": 0})
    r = newobj("route bang", px_, 1145, 70, ins=2, outs=2, outtype=["", ""])
    sl = newobj("sel 1", px_ + 75, 1145, 40, ins=2, outs=2, outtype=["bang", ""])
    st = newobj("i", px_, 1170, 40, ins=2, outs=1, outtype=["int"])
    pre = newobj("prepend " + verb, px_, 1195, 90)
    connect(b, 0, r, 0); connect(r, 0, st, 0); connect(r, 1, sl, 0); connect(sl, 0, st, 0)
    connect(SLOTI, 0, st, 1)
    connect(st, 0, pre, 0); connect(pre, 0, PS, 0)
preset_button("LOAD", [_ox + 31, KEY_Y, 28, 12], 3400, "recall")
preset_button("SAVE", [_ox + 61, KEY_Y, 28, 12], 3520, "store")

# MIDI program change, parsed from the raw MIDI bytes: status 0xC0..0xCF, then one data byte = program 0..127
PCSPL = newobj("split 192 207", 3700, 1000, 90, ins=3, outs=2)
PCDAT = newobj("split 0 127", 3800, 1030, 80, ins=3, outs=2)
PCON = message("1", 3700, 1030, 30); PCOFF = message("0", 3880, 1060, 30)
PCGATE = newobj("gate", 3700, 1090, 40, ins=2, outs=1)
PCTB = newobj("t i b", 3700, 1115, 50, ins=1, outs=2, outtype=["int", "bang"])
PCOFF2 = message("0", 3760, 1140, 30)
PCRNG = newobj("split 0 %d" % (PRESET_SLOTS - 1), 3700, 1140, 80, ins=3, outs=2)
PCADD = newobj("+ 1", 3700, 1165, 40, ins=2, outs=1)
PCTI = newobj("t b i i", 3700, 1190, 60, ins=1, outs=3, outtype=["bang", "int", "int"])
PCREC = newobj("prepend recall", 3700, 1215, 100)
connect(MIDIIN, 0, PCSPL, 0)
connect(PCSPL, 0, PCON, 0); connect(PCON, 0, PCGATE, 0)              # program change status: open for one byte
connect(PCSPL, 1, PCDAT, 0)
connect(PCDAT, 1, PCOFF, 0); connect(PCOFF, 0, PCGATE, 0)            # any other status byte: close
connect(PCDAT, 0, PCGATE, 1)                                         # data bytes pass only after 0xCn
connect(PCGATE, 0, PCTB, 0)
connect(PCTB, 1, PCOFF2, 0); connect(PCOFF2, 0, PCGATE, 0)
# MIDI arrives on Max's high-priority thread; a recall from there changed the menus and boxes but left the knobs
# (live.dial) behind. LOAD (a click, on the main thread) worked, so program changes take the same thread.
# Notes that come after the program change wait in the same main-thread queue until the recall is done (NGATE).
PCDEF = newobj("deferlow", 3760, 1165, 60)
PCHOLD = newobj("t i b", 3820, 1140, 50, ins=1, outs=2, outtype=["int", "bang"])
PCHOLDM = message("2", 3880, 1165, 30)       # notes -> main-thread queue
PCFREE = message("1", 3820, 1240, 30)        # notes -> straight to the plugin
connect(PCTB, 0, PCRNG, 0); connect(PCRNG, 0, PCADD, 0); connect(PCADD, 0, PCHOLD, 0)
connect(PCHOLD, 1, PCHOLDM, 0); connect(PCHOLDM, 0, NGATE, 0)
connect(PCHOLD, 0, PCDEF, 0); connect(PCDEF, 0, PCTI, 0)
connect(PCTI, 2, pslot_, 0)                                          # show the slot (feeds SAVE / LOAD too)
connect(PCTI, 1, PCREC, 0); connect(PCREC, 0, PS, 0)
connect(PCTI, 0, PCFREE, 0); connect(PCFREE, 0, NGATE, 0)

# all 32 slots start as the default sound: when the device's preset data is empty (a new device, or a set saved
# before presets existed), keep the current sound in a spare slot, set every control to its default, store that
# in slots 1..32, then bring the current sound back.
_defaults = []
for _b in boxes:
    _bb = _b["box"]
    _v = _bb.get("saved_attribute_attributes", {}).get("valueof", {})
    if _bb.get("parameter_enable") and _bb.get("varname") and _bb["varname"] not in NOT_IN_PRESETS and _v.get("parameter_type") != 3:
        _defaults.append((_bb["id"], _v["parameter_initial"][0]))
PSDEL = newobj("delay 500", 3300, 1250, 70, ins=2, outs=1, outtype=["bang"])
PSGET = message("getslotlist", 3300, 1275, 80)
PSRT = newobj("route slotlist", 3300, 1300, 90, ins=2, outs=2)
PSEMPTY = newobj("route bang", 3300, 1325, 70, ins=2, outs=2)
PSINIT = newobj("t b b b b", 3300, 1350, 90, ins=1, outs=4, outtype=["bang"] * 4)
PSKEEP = message("store %d" % (PRESET_SLOTS + 1), 3500, 1375, 70)
PSDEF = newobj("t b", 3420, 1375, 30, ins=1, outs=1, outtype=["bang"])
PSUZI = newobj("uzi %d" % PRESET_SLOTS, 3340, 1400, 60, ins=2, outs=3, outtype=["bang", "bang", "int"])
PSSTO = newobj("prepend store", 3340, 1425, 90)
PSBACK = message("recall %d, delete %d" % (PRESET_SLOTS + 1, PRESET_SLOTS + 1), 3300, 1450, 140)
connect(THIS, 0, PSDEL, 0); connect(PSDEL, 0, PSGET, 0); connect(PSGET, 0, PS, 0)
for _o in range(5):                                                  # slotlist arrives on one of the outlets
    connect(PS, _o, PSRT, 0)
connect(PSRT, 0, PSEMPTY, 0)
connect(PSEMPTY, 0, PSINIT, 0)
connect(PSINIT, 3, PSKEEP, 0); connect(PSKEEP, 0, PS, 0)
connect(PSINIT, 2, PSDEF, 0)
connect(PSINIT, 1, PSUZI, 0); connect(PSUZI, 2, PSSTO, 0); connect(PSSTO, 0, PS, 0)
connect(PSINIT, 0, PSBACK, 0); connect(PSBACK, 0, PS, 0)
for _k, (_bid, _init) in enumerate(_defaults):
    _m = message("%g" % _init, 3600 + (_k % 8) * 60, 1400 + (_k // 8) * 25, 50)
    connect(PSDEF, 0, _m, 0); connect(_m, 0, _bid, 0)


patcher = {
    "patcher": {
        "fileversion": 1,
        "appversion": {"major": 8, "minor": 6, "revision": 0, "architecture": "x64", "modernui": 1},
        "classnamespace": "box",
        "rect": [80.0, 80.0, 1400.0, 1000.0],
        "openrect": [0.0, 0.0, float(COLLAPSED_W), 169.0],
        "bglocked": 0, "openinpresentation": 1,
        "default_fontsize": 10.0, "default_fontface": 0, "default_fontname": "Arial Bold",
        "gridonopen": 1, "gridsize": [8.0, 8.0], "gridsnaponopen": 1, "objectsnaponopen": 1,
        "statusbarvisible": 2, "toolbarvisible": 1, "lefttoolbarpinned": 0, "toptoolbarpinned": 0,
        "righttoolbarpinned": 0, "bottomtoolbarpinned": 0, "toolbars_unpinned_last_save": 0,
        "tallnewobj": 0, "boxanimatetime": 200, "enablehscroll": 1, "enablevscroll": 1,
        "devicewidth": float(COLLAPSED_W),   # opens collapsed; live.thisdevice setwidth widens it when ENV is open
        "description": "MONO kick synth (hosts MONO.vst3)",
        "digest": "", "tags": "", "style": "", "subpatcher_template": "",
        "assistshowspatchername": 0,
        "boxes": list(reversed(boxes)), "lines": lines,
        "dependency_cache": [], "is_mpe": 1,   # MPE on: Live sends per-note pitch bend (clip pitch expression)
        "latency": int(NOTE_DELAY * 48),   # Defined Latency (samples) at 48 kHz; the device resets it for the current rate on load
        "minimum_live_version": "", "minimum_max_version": "", "platform_compatibility": 0,
        "autosave": 0,
    }
}

body = json.dumps(patcher, indent=1, ensure_ascii=False).encode("utf-8") + b"\n\x00"
data = (b"ampf" + struct.pack("<I", 4) + b"iiii" +
        b"meta" + struct.pack("<I", 4) + b"\x00\x00\x00\x00" +
        b"ptch" + struct.pack("<I", len(body)) + body)
open(OUT, "wb").write(data)
print("wrote", OUT, len(data), "bytes,", len(boxes), "boxes,", len(lines), "lines")
