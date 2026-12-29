#!/usr/bin/env python3
"""Generates MONO.amxd: a Max for Live instrument that hosts the MONO VST3 (vst~)
and provides its own panel UI. Every control is a Live parameter (automatable, saved with the set);
values are converted to the plugin's normalized 0..1 range (matching the VST3 knob tapers).

Usage: python3 m4l/make_amxd.py [output.amxd]
"""
import json, re, struct, sys
from pathlib import Path

OUT = sys.argv[1] if len(sys.argv) > 1 else "MONO.amxd"
PLUGIN = "MONO.vst3"
_vh = (Path(__file__).resolve().parent.parent / "plugins/MONO/MonoVersion.hpp").read_text()
VERSION = ".".join(re.search(r"#define MONO_VERSION_%s (\d+)" % p, _vh).group(1) for p in ("MAJOR", "MINOR", "MICRO"))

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
DX = 315           # offset of the modules after OSC against the original layout (wider OSC, no TRANS module, OSC 2 and UNISON added)
# name (must match the VST3 parameter name), min, max, default, taper (0 lin, 1 log, >1 pow), kind, extra
WAVES = ["Moog Saw", "Moog Sqr", "TB-303 Saw", "TB-303 Sqr", "Juno-60 Saw", "Juno-60 Sqr", "SH-101 Saw", "SH-101 Sqr", "MS-20 Saw", "MS-20 Sqr", "808 Sine", "Sine"]   # plugin: Moog / TB-303 / Juno-60 Saw / Square
# the Plaits models, same order as kPlaitsNames in the plugin
WAVES += ["P VA + Filter", "P Phase Dist", "P 6-Op FM 1", "P 6-Op FM 2", "P 6-Op FM 3", "P Terrain", "P Strings", "P Chiptune", "P Pair VA", "P Waveshaper", "P 2-Op FM", "P Formant", "P Additive", "P Wavetable", "P Chords", "P Speech", "P Swarm", "P Noise", "P Particles", "P String", "P Modal", "P Kick", "P Snare", "P Hi-Hat"]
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
connect(NPRE, 0, VST, 0)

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
VST_NAMES = {'Velocity Sens': 'Vel Sens', 'Filter Env Amount': 'Filter Env', 'Filter Velocity': 'Filter Vel', 'Filter Key Track': 'Filter Key', 'Drive Position': 'Drive Pos', 'Amp Attack Curve': 'Amp A Curve', 'Amp Decay Curve': 'Amp D Curve', 'Filter Attack': 'Flt Attack', 'Filter Decay': 'Flt Decay', 'Filter Attack Curve': 'Flt A Curve', 'Filter Decay Curve': 'Flt D Curve', 'Pitch Attack Curve': 'Pit A Curve', 'Pitch Decay Curve': 'Pit D Curve', 'Pitch Env Depth': 'Pitch Depth', 'Pitch Attack': 'Pit Attack', 'Pitch Decay': 'Pit Decay', 'Filter Sustain': 'Flt Sustain', 'Filter Release': 'Flt Release', 'Pitch Sustain': 'Pit Sustain', 'Pitch Release': 'Pit Release', 'Ignore Note Off': 'Ignore Off',
             'Osc Level dB': 'Osc Level', 'Osc 2 Level dB': 'Osc 2 Level', 'Sub Level dB': 'Sub Level'}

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
    # the control reaches the plugin through a gate: a program change sends the preset's values straight to the
    # converters (e) on the MIDI thread, then updates the controls on the main thread with these gates closed,
    # so that late UI update can't resend an older preset over a newer one (see PRESETS)
    g = newobj("gate 1 1", x + 260, y + 56, 60, ins=2, outs=1)
    connect(ui_id, 0, g, 1)
    connect(g, 0, e, 0)
    CTRL_PATH[ui_id] = (g, e)
    connect(e, 0, p, 0)
    connect(p, 0, VST, 0)
    if refresh:
        connect(TRIG, 0, ui_id, 0)   # re-send on load (not for live.text toggles: a bang would flip them)

CTRL_PATH = {}     # control id -> (its gate, its value -> plugin converter)

PIDX = [0]
def pslot():
    i = PIDX[0]; PIDX[0] += 1
    return 20 + (i % 6) * 270, 40 + (i // 6) * 130

# Live's "Update Limit (ms)" (Max's Parameter Mode docs: "Limits the rate of updates when new values are triggered by
# automation"). It applies to automation only, not to the mouse. Without it Live can send a new value about every ms,
# and each one costs a control update, a redraw and a plugin parameter change: automating the cutoff made Live stutter,
# moving it by mouse did not. The plugin smooths level, cutoff, resonance and drive over 5 ms, so 5 ms steps stay smooth.
# Osc Phase is left out: it isn't smoothed, and its automation has to land before the note it belongs to (NOTE_DELAY).
AUTOMATION_MS = 5
NO_AUTOMATION_LIMIT = ["Osc Phase"]
def limit_automation(attrs, longname):
    if longname not in NO_AUTOMATION_LIMIT:
        attrs["valueof"]["parameter_speedlim"] = float(AUTOMATION_MS)
    return attrs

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

# The value text under a knob follows it at most every LABEL_MS, on the main thread (qlim keeps the latest value;
# @defer 1 moves its output to the main thread).
# Live sends automation up to about once per ms; without this, every step also computed, formatted and redrew the text. The value sent to the plugin is not limited.
LABEL_MS = 50

def knob(vst_name, short, mn, mx, init, taper, rect, unitstyle, units=None, exponent=1.0, big=False, vrange=None, label_src=None, saved_style=None, inf_at=None, whole=False):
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
             "saved_attribute_attributes": limit_automation(saved(vst_name, short, 1 if whole else 0, mn, mx, init, saved_style or unitstyle, units, exponent), vst_name)})
    vmn, vmx = vrange if vrange else (mn, mx)
    wire_param(d, vst_name, vmn, vmx, taper, x, y + 52)
    if label_src:
        src = label_src(d, x + 130, y)
    else:
        src = newobj("qlim %d @defer 1" % LABEL_MS, x + 130, y, 60, ins=2, outs=1)
        connect(d, 0, src, 0)
    value_label(src, rx, ry, rw, unitstyle, units, x + 130, y, inf_at)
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
    def dec1_signed(src, suffix, n=10):        # -x.y / x.y; n = 100: two decimals
        f = "%d.%d " if n == 10 else "%d.%02d "
        tf = o("t f f", outs=2)
        A = o("expr int(abs($f1) * %d. + 0.5)" % n)
        S = o("expr ($f1 < 0.) && (int(abs($f1) * %d. + 0.5) > 0)" % n)
        pk = o("pack 0 0", ins=2)              # A S
        tl = o("t l l l", outs=3)
        ws = o("expr $i1 / %d + 0 * $i2" % n, ins=2); fr = o("expr $i1 %% %d + 0 * $i2" % n, ins=2); sg = o("expr $i2 + 0 * $i1", ins=2)
        p3 = o("pack 0 0 0", ins=3)            # S whole frac
        rt = o("route 0 1", outs=3, ins=2)
        spp = o("sprintf set " + f + suffix, ins=2); spn = o("sprintf set -" + f + suffix, ins=2)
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

    if unitstyle == 98:                        # dB, the bottom of the range = silence
        sp = o("split -100. -59.95", outs=2, ins=3)
        inf = o("t b"); msg = message("set -inf dB", P[0] + 120, P[1], 90)
        tb = o("t f")
        connect(dial, 0, sp, 0)
        connect(sp, 0, inf, 0); connect(inf, 0, msg, 0); connect(msg, 0, lab, 0)
        connect(sp, 1, tb, 0)
        dec1_signed(tb, "dB")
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
    elif unitstyle == 97:                      # semitones and cents
        dec1_signed(dial, "st", 100)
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
             "saved_attribute_attributes": limit_automation(saved(vst_name, short, 0, mn, mx, init, 9 if units else 5, units), vst_name)})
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
    curve_redraws.append(tbb)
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
    d = knob(name, short, mn, mx, init, taper, [x, y, size, size + 13], unitstyle, units, exponent, vrange=vrange, **kw)   # value text ~4 px under the disc   # taller box: value text sits below the disc
    label(caption, [x - 10, y + size - 5, size + 20, 13], size=capsize)   # just under the value text
    return d

MS = "%.1f ms"
LEVEL_EXP = 0.13790          # -60..+6 dB level knob with 0 dB at the centre
# Live writes a control's automation in the control's own unit style, so a control's value has to be the real one (Hz, dB),
# not a knob position that only the text under the knob turns into it.
def level_knob(x, y, name, short, init, caption):
    knob_at(x, y, name, short, -60, 6.0206, init, "db", caption, 98, exponent=LEVEL_EXP, saved_style=4)
PCT = None

def env_page(x, prefix, a_def, d_def, r_def, ac_def, dc_def, d_max, d_inf=False):
    """one tab of ENVELOPES: the four times and levels, the curves of the attack and of the decay (which the release shares)"""
    knob_at(x + 6, 52, prefix + " Attack", "Attack", 0, 2000, a_def, 3, "ATTACK", 9, MS, 3.0)
    knob_at(x + 6 + STEP, 52, prefix + " Decay",  "Decay", 1, d_max, d_def, 3, "DECAY", 9, MS, 3.0,
            inf_at=d_max if d_inf else None)
    knob_at(x + 6 + 2 * STEP, 52, prefix + " Sustain", "Sustain", 0, 100, 0, 0, "SUSTAIN", 5)
    knob_at(x + 6 + 3 * STEP, 52, prefix + " Release", "Release", 0, 5000 if prefix == "Pitch" else 10000, r_def, 3, "RELEASE", 9, MS, 3.0)
    curve_box(prefix + " Attack Curve", "A Crv", ac_def, [x + 10, 114, 30, 22], False)
    curve_box(prefix + " Decay Curve",  "D Crv", dc_def, [x + 10 + STEP, 114, 30, 22], True)
    if prefix not in ("Pitch", "Mod"):         # DEPTH is there in PITCH, the destination in MOD
        for k, t in enumerate(("THE DECAY CURVE", "ALSO BENDS", "THE RELEASE")):
            label(t, [x + 6 + 2 * STEP, 114 + 10 * k, 82, 12], size=7.5, color=hexc("5A5A56"))

# background
PW = 100          # PRESET module width (between DRIVE and OUT)
OX = PW + 4       # OUT, the ENV fold and ENVELOPES move right by the PRESET module
ROW1_Y, ROW2_Y = 50, 105
CAP2 = ROW2_Y + K - 5           # y of the second-row captions (same as knob captions)
NOT_IN_PRESETS = ["Note Delay", "Preset Slot"]   # device controls, not part of the sound (fold_module adds its buttons)
BGPANEL = panel([0, 0, 100, H], BG)            # widened below, once all fold modules are known

# 1 ── OSC: wave menu, LEVEL / TUNE / VEL over SUB / PHASE, toggles along the bottom
x = 4; w = 132
O0, O1, O2 = x + 6, x + 6 + STEP, x + 6 + 2 * STEP
section("OSC", x, w)
km = menu("Wave", "Wave", WAVES, 0, [x + 6, 29, w - 42, 17], fontsize=9.0)
stepper(km, len(WAVES), [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])
level_knob(O0, ROW1_Y, "Osc Level dB", "Level", 0, "LEVEL")   # silence .. 0 dB (centre) .. +6 dB
OWN_FIRST = len(boxes)                         # TUNE, VEL, SUB and PHASE make room for the four Plaits knobs (see below)
knob_at(O1, ROW1_Y, "Tune",          "Tune", -24, 24, 0, 0, "TUNE", 7)
knob_at(O2, ROW1_Y, "Velocity Sens", "Vel", 0, 100, 50, 0,  "VEL", 5)
level_knob(O0, ROW2_Y, "Sub Level dB", "Sub", -60, "SUB")      # one octave down, off by default
knob_at(O1, ROW2_Y, "Osc Phase",     "Phase", 0, 360, 0, 0, "PHASE", 9, "%.0f deg")                # start phase when RESET is on
# While Wave is one of the Plaits models ("P ..."), its four controls take the places of those four knobs: HARM for TUNE,
# TIMBRE for VEL, MORPH for PHASE and AUX for SUB. The four knobs keep their values and go on working out of sight. The ones not in
# use are parked far to the right, as with the fold modules.
PLAITS_FIRST = len(boxes)
knob_at(O1, ROW1_Y, "O1 Harmonics", "O1 Harmo", 0, 100, 50, 0, "HARM", 5)
knob_at(O2, ROW1_Y, "O1 Timbre", "O1 Timbre", 0, 100, 50, 0, "TIMBRE", 5)
knob_at(O1, ROW2_Y, "O1 Morph", "O1 Morph", 0, 100, 50, 0, "MORPH", 5)
knob_at(O0, ROW2_Y, "O1 Aux", "O1 Aux", 0, 100, 0, 0, "AUX", 5)
SWAP_PARK = 10000
_shown = lambda a, b: [q["box"] for q in boxes[a:b] if q["box"].get("presentation")]
_swaps = []
def swap_knobs(menu_id, first, own, plaits, moved=()):
    """the boxes in own are in view while the menu is below first, the ones in plaits from there on. moved: (box, its rect
    beside the Plaits knobs), for boxes that stay in view. Draw them all where they go; this parks the Plaits ones."""
    X, Y = 2600 + 400 * len(_swaps), 700
    _swaps.append(menu_id)
    isp = newobj("expr $i1 >= %d" % first, X, Y, 90, outtype=["int"])
    ch = newobj("change 0", X, Y + 25, 60, outs=3, outtype=["", "int", "int"])       # as the device is saved: MONO's own wave
    dl = newobj("deferlow", X, Y + 50, 60)
    sl = newobj("sel 0 1", X, Y + 75, 60, outs=3, outtype=["bang", "bang", ""])
    tp = newobj("thispatcher", X, Y + 200, 80, outs=2, outtype=["", ""])
    connect(menu_id, 0, isp, 0); connect(isp, 0, ch, 0); connect(ch, 0, dl, 0); connect(dl, 0, sl, 0)
    for on, (come, go) in enumerate(((own, plaits), (plaits, own))):
        places = [(b, [b["presentation_rect"][0] + SWAP_PARK] + list(b["presentation_rect"][1:])) for b in go]
        places += [(b, rect if on else b["presentation_rect"]) for b, rect in moved] + [(b, b["presentation_rect"]) for b in come]
        cm = []
        for b, q in places:
            b.setdefault("varname", "swap_" + b["id"].replace("-", "_"))
            cm.append('script sendbox "%s" presentation_rect %g %g %g %g' % ((b["varname"],) + tuple(q)))
        ms = message(", ".join(cm), X + on * 100, Y + 110, 80)
        connect(sl, on, ms, 0); connect(ms, 0, tp, 0)
    for b in plaits: b["presentation_rect"] = [b["presentation_rect"][0] + SWAP_PARK] + list(b["presentation_rect"][1:])
swap_knobs(km, len(WAVES) - 24, _shown(OWN_FIRST, PLAITS_FIRST), _shown(PLAITS_FIRST, len(boxes)))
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

# 1b ── OSC 2: a copy of osc 1's wave, or a wave of its own. DETUNE puts osc 2 a fixed number of Hz above osc 1 so the
# two beat once per note division at the host tempo; BEAT sets where in that division the beating is loudest
# (0 % = on the grid line); SEMI and CENTS set osc 2's pitch against osc 1 and +1 OCT adds an octave to it (it then
# beats against osc 1's 2nd harmonic).
# With a Plaits wave of its own, HARM takes the place of TUNE, TIMBRE that of BEAT (which does nothing for those waves), and AUX
# and MORPH come beside DETUNE, as in OSC. As Osc 1 follows osc 1's knobs.
x = 140; w = 132
section("OSC 2", x, w)
wm2 = menu("Osc 2 Wave", "Osc2 Wave", ["As Osc 1"] + WAVES, 0, [x + 6, 29, w - 42, 17], fontsize=9.0)
stepper(wm2, len(WAVES) + 1, [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])
DETUNES = ["Off", "4 Bars", "2 Bars", "1 Bar", "1/2D", "1/2", "1/4D", "1/2T", "1/4", "1/8D", "1/4T", "1/8", "1/16D", "1/8T",
           "1/16", "1/16T", "1/32"]   # same order as kDetuneNames in the plugin
level_knob(x + 6, ROW1_Y, "Osc 2 Level dB", "Osc2 Lvl", -60, "LEVEL")   # off by default
_own2 = len(boxes)
O2TUNE = knob_at(x + 6 + STEP, ROW1_Y, "Osc 2 Tune", "Osc2 Tune", -24, 24, 0, 0, "TUNE", 97, saved_style=7)   # against osc 1; the decimals are cents
knob_at(x + 6 + 2 * STEP, ROW1_Y, "Osc 2 Beat", "Beat", 0, 100, 0, 0, "BEAT", 5)
_pl2 = len(boxes)
knob_at(x + 6 + STEP, ROW1_Y, "O2 Harmonics", "O2 Harmo", 0, 100, 50, 0, "HARM", 5)
knob_at(x + 6 + 2 * STEP, ROW1_Y, "O2 Timbre", "O2 Timbr", 0, 100, 50, 0, "TIMBRE", 5)
knob_at(x + 6, ROW2_Y, "O2 Aux", "O2 Aux", 0, 100, 0, 0, "AUX", 5)
knob_at(x + 6 + STEP, ROW2_Y, "O2 Morph", "O2 Morph", 0, 100, 50, 0, "MORPH", 5)
_det = len(boxes)
label("DETUNE", [x + 6, 110, 120, 13], size=8.5)
menu("Osc 2 Detune", "Osc2 Det", DETUNES, 0, [x + 6, 123, 120, 17], fontsize=9.0)
swap_knobs(wm2, 1 + len(WAVES) - 24, _shown(_own2, _pl2), _shown(_pl2, _det),
           [(b, [x + 47 + STEP, b["presentation_rect"][1], 38, b["presentation_rect"][3]]) for b in _shown(_det, len(boxes))])
toggle("Osc 2 Octave", "Osc2 Oct", "+1 OCT", 0, [x + 6, KEY_Y, 58, 12], size=8.0, offcolor=SLATE)
toggle("Osc 2 Sync", "Osc2 Sync", "SYNC", 0, [x + 68, KEY_Y, 58, 12], size=8.0, offcolor=SLATE)   # hard sync to osc 1

# 1c ── UNISON: up to 7 copies of osc 1. PHASE is the angle from each copy to the next; DETUNE works in the Detune and
# Drift modes, RATE in Beat Sync. The menu has the same order as kUniModeNames in the plugin.
x = 276; w = 132
section("UNISON", x, w)
UNI_MODES = ["Off", "Phase Lock", "Detune", "Drift", "Beat Sync", "Octaves", "Fifths", "Harmonics"]
um = menu("Unison", "Unison", UNI_MODES, 0, [x + 6, 29, w - 42, 17], fontsize=9.0)
stepper(um, len(UNI_MODES), [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])
VST_NAMES.update({"Unison Voices": "Uni Voices", "Unison Phase": "Uni Phase", "Unison Detune": "Uni Detune",
                  "Unison Rate": "Uni Rate", "Unison Blend": "Uni Blend"})
knob_at(x + 6,            ROW1_Y, "Unison Phase",  "Uni Phase", 0, 360, 60, 0, "PHASE", 9, "%.0f deg")
knob_at(x + 6 + STEP,     ROW1_Y, "Unison Detune", "Uni Det", 0, 50, 12, 0, "DETUNE", 9, "%.0f ct")
knob_at(x + 6 + 2 * STEP, ROW1_Y, "Unison Blend",  "Uni Blend", 0, 100, 100, 0, "BLEND", 5)
label("VOICES", [x + 6, 110, 48, 13], size=8.5)
menu("Unison Voices", "Uni Voices", [str(_n) for _n in range(2, 9)], 1, [x + 6, 123, 48, 17], fontsize=9.0)
label("BEAT RATE", [x + 60, 110, 66, 13], size=8.5)
menu("Unison Rate", "Uni Rate", DETUNES[1:], 2, [x + 60, 123, 66, 17], fontsize=9.0)

# 1d ── PLAY: how overlapping notes are played (same order as kPlayModeNames), the voices of Poly, SPREAD (Poly: lowest note left,
# highest right) and GLIDE. GLIDE ALL: off = only notes that overlap glide, on = every note does
x = 412; w = 91
section("PLAY", x, w)
menu("Play Mode", "Play", ["Legato", "Retrig", "Poly"], 0, [x + 6, 29, w - 12, 17], fontsize=9.0)
knob_at(x + 5,        ROW1_Y, "Glide",  "Glide", 0, 2000, 0, 3, "GLIDE", 9, MS, 3.0)
knob_at(x + 5 + STEP, ROW1_Y, "Spread", "Spread", 0, 100, 0, 0, "SPREAD", 5)
label("POLY VOICES", [x + 6, 110, w - 12, 13], size=8.5)
menu("Poly Voices", "Poly", ["%d Voices" % _n for _n in range(2, 9)], 6, [x + 6, 123, w - 12, 17], fontsize=9.0)
toggle("Glide Mode", "Glide All", "GLIDE ALL", 0, [x + 6, KEY_Y, w - 12, 12], size=8.0, offcolor=SLATE)

# 2 ── FILTER: model, slope and LP / BP / HP in one menu
x = 192 + DX; w = 132
C0, C1, C2 = x + 6, x + 6 + STEP, x + 6 + 2 * STEP          # same spacing as OSC
section("FILTER", x, w)

# filter models: Juno-60 = IR3109 OTA, Fat = Moog-style ladder, Acid = 303-style diode ladder
FMODELS = ["Moog 12", "Moog 24", "TB-303", "TB-303 JC", "Juno-60 12", "Juno-60 24", "Juno-106", "SH-101", "MS-20"]   # grouped by machine
FTYPES = [m + " " + t for t in ("LP", "BP", "HP") for m in FMODELS]     # same order as kFilterModeNames in the plugin
ft = menu("Filter Mode", "Filter", FTYPES, 0, [x + 6, 29, w - 42, 17], fontsize=9.0)
stepper(ft, len(FTYPES), [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])

# up to 1.0.7 the cutoff was a position (0..100 %) on the panel knob of the chosen filter's original (cutoffKnobHz in
# MonoDSP.hpp): this turns one into Hz, for sounds saved by those versions
_FI = {n: i for i, n in enumerate(FMODELS)}
CUTOFF_HZ = ("expr min(20000.\\, "
    "($i2 == %d || $i2 == %d) * 20. * pow(1000.\\, $f1 * 0.01)" % (_FI["Moog 12"], _FI["Moog 24"]) +   # Moog
    " + ($i2 == %d || $i2 == %d) * 28. * exp(7.262 * $f1 * 0.01)" % (_FI["Juno-60 12"], _FI["Juno-60 24"]) +                 # Juno-60
    " + ($i2 == %d || $i2 == %d) * 120. * pow(19.95\\, $f1 * 0.01)" % (_FI["TB-303"], _FI["TB-303 JC"]) +                 # TB-303
    " + ($i2 == %d) * 50. * pow(300.\\, $f1 * 0.01)" % _FI["MS-20"] +                                                      # MS-20
    " + ($i2 == %d) * max(7.\\, min(11550.\\, 268.4 * pow(2.\\, 12.464 * $f1 * 0.01 - 6.232)))" % _FI["SH-101"] +        # SH-101
    " + ($i2 == %d) * pow(2.\\, ((((-20.02725 * $f1 * 0.01 + 37.656787) * $f1 * 0.01 - 24.540399) * $f1 * 0.01" % _FI["Juno-106"] +
    " + 6.543372) * $f1 * 0.01 + 13.452711) * $f1 * 0.01 + 2.534583))")              # Juno-106
CUTOFF_HZ = CUTOFF_HZ.replace("$i2 ==", "$i2 % 9 ==")                             # LP, BP and HP of a model share its range
CUTOFF_DEF = 112.468                          # the old default: 25 % on the Moog's knob
knob_at(C0, ROW1_Y, "Cutoff Hz",         "Cutoff", 5, 20000, CUTOFF_DEF, 1, "CUTOFF", 3, exponent=4.0, vrange=(4, 20000))
knob_at(C1, ROW1_Y, "Resonance",         "Res", 0, 100, 50, 0,         "RES", 5)
knob_at(C0, ROW2_Y, "Filter Env Amount", "Env", 0, 96, 48, 0,          "ENV", 7)
knob_at(C2, ROW1_Y, "Filter Drive",      "FDrive", 0, 24, 0, 0,        "DRIVE", 4)
knob_at(C1, ROW2_Y, "Filter Velocity",   "Vel", 0, 100, 0, 0,          "VEL", 5)
knob_at(C2, ROW2_Y, "Filter Key Track",  "KeyTrk", 0, 100, 0, 0,      "KEYTRK", 5)

# Versions 1.0.4 and 1.0.5 had LP / BP / HP as a control of its own, "Filter Type". It lives on without a plugin parameter,
# out of sight and off the automation list, only to open sets from those versions: if one stored BP or HP here, that
# moves into Filter Mode once the set has loaded, and this goes back to 0. (Old presets: see "restore" below.)
_ofx, _ofy = pslot()
oldtype = add({"maxclass": "live.menu", "varname": "Filter Type", "patching_rect": [_ofx, _ofy, 100, 15],
               "numinlets": 1, "numoutlets": 3, "outlettype": ["", "", "float"], "parameter_enable": 1,
               "saved_attribute_attributes": saved("Filter Type", "FltType", 2, 0, 2, 0, 0, enum=["LP", "BP", "HP"])})
boxes[-1]["box"]["saved_attribute_attributes"]["valueof"]["parameter_invisible"] = 1
_ofsel = newobj("sel 0", _ofx, _ofy + 25, 40, ins=2, outs=2, outtype=["bang", ""])
_ofdl = newobj("deferlow", _ofx, _ofy + 50, 60)
_oft = newobj("t b b i", _ofx, _ofy + 75, 50, ins=1, outs=3, outtype=["bang", "bang", "int"])
_ofz = message("0", _ofx + 60, _ofy + 100, 30)
_ofm = newobj("i", _ofx + 110, _ofy + 100, 40, ins=2, outs=1, outtype=["int"])
_ofx2 = newobj("expr $i1 + 9 * $i2 * ($i1 < 9)", _ofx + 110, _ofy + 125, 190, ins=2)
connect(oldtype, 0, _ofsel, 0); connect(_ofsel, 1, _ofdl, 0); connect(_ofdl, 0, _oft, 0)
connect(ft, 0, _ofm, 1)                                              # the filter chosen now
connect(_oft, 2, _ofx2, 1); connect(_oft, 1, _ofm, 0); connect(_ofm, 0, _ofx2, 0); connect(_ofx2, 0, ft, 0)
connect(_oft, 0, _ofz, 0); connect(_ofz, 0, oldtype, 0)

# Up to 1.0.7 these four were stored as a knob position (Cutoff, 0..100 %) or a gain (the levels, 0..2), and Live's
# automation showed those numbers. The controls in Hz and dB have names of their own, because Live would read the old
# numbers as Hz and dB. The old ones live on like Filter Type above: a set saved by an older version puts its value here,
# it is converted into the new control, and this goes back to OLD_NONE, a value no knob had. OLD_NONE = nothing to convert.
OLD_NONE = {"Cutoff": 12.34567, "Osc Level": 0.01234567, "Sub Level": 0.01234567, "Osc 2 Level": 0.01234567}
OLD_NEW = {_n: ("Cutoff Hz" if _n == "Cutoff" else _n + " dB") for _n in OLD_NONE}
OLD_IS_SET = "abs($f1 - %.8f) > 0.00001"      # expr condition: $f1 holds an old value
GAIN_DB = "expr max(-60.\\, 20. * log10(max($f1\\, 0.000001)))"
for _n, _none in OLD_NONE.items():
    _ox, _oy = pslot()
    _old = add({"maxclass": "live.numbox", "varname": _n, "patching_rect": [_ox, _oy, 44, 15],
                "numinlets": 1, "numoutlets": 2, "outlettype": ["", "float"], "parameter_enable": 1,
                "saved_attribute_attributes": saved(_n, "Old " + _n, 0, 0, 100 if _n == "Cutoff" else 2, _none, 1)})
    boxes[-1]["box"]["saved_attribute_attributes"]["valueof"]["parameter_invisible"] = 1
    _new = [b["box"]["id"] for b in boxes if b["box"].get("varname") == OLD_NEW[_n]][0]
    _tt = newobj("t f f", _ox, _oy + 20, 40, outs=2, outtype=["float", "float"])
    _is = newobj("expr " + OLD_IS_SET % _none, _ox + 60, _oy + 40, 180)
    _gt = newobj("gate", _ox, _oy + 60, 40, ins=2, outs=1)
    _dl = newobj("deferlow", _ox, _oy + 80, 60)
    _go = newobj("t b f b", _ox, _oy + 100, 50, outs=3, outtype=["bang", "float", "bang"])
    _cv = newobj(CUTOFF_HZ if _n == "Cutoff" else GAIN_DB, _ox + 60, _oy + 120, 180, ins=2 if _n == "Cutoff" else 1)
    _no = message(repr(_none), _ox, _oy + 120, 50)
    connect(_old, 0, _tt, 0); connect(_tt, 1, _is, 0); connect(_is, 0, _gt, 0); connect(_tt, 0, _gt, 1)
    connect(_gt, 0, _dl, 0); connect(_dl, 0, _go, 0)
    if _n == "Cutoff":                                               # needs the filter chosen now
        _md = newobj("i", _ox + 180, _oy + 100, 40, ins=2, outs=1, outtype=["int"])
        connect(ft, 0, _md, 1); connect(_go, 2, _md, 0); connect(_md, 0, _cv, 1)
    connect(_go, 1, _cv, 0); connect(_cv, 0, _new, 0)
    connect(_go, 0, _no, 0); connect(_no, 0, _old, 0)

# Up to 1.2.0 osc 2 had a control for its semitones and one for its cents. They live on in the same way; what an old set has
# in them is added to Osc 2 Tune, which starts at 0 in such a set.
OLD_TUNE = {"Osc 2 Semi": 0.01234567, "Osc 2 Cents": 0.01234567}
for _n, _none in OLD_TUNE.items():
    _ox, _oy = pslot()
    _old = add({"maxclass": "live.numbox", "varname": _n, "patching_rect": [_ox, _oy, 44, 15],
                "numinlets": 1, "numoutlets": 2, "outlettype": ["", "float"], "parameter_enable": 1,
                "saved_attribute_attributes": saved(_n, "Old " + _n, 0, -24 if _n == "Osc 2 Semi" else -100, 24 if _n == "Osc 2 Semi" else 100, _none, 1)})
    boxes[-1]["box"]["saved_attribute_attributes"]["valueof"]["parameter_invisible"] = 1
    _tt = newobj("t f f", _ox, _oy + 20, 40, outs=2, outtype=["float", "float"])
    _is = newobj("expr " + OLD_IS_SET % _none, _ox + 60, _oy + 40, 180)
    _gt = newobj("gate", _ox, _oy + 60, 40, ins=2, outs=1)
    _dl = newobj("deferlow", _ox, _oy + 80, 60)
    _go = newobj("t b b f", _ox, _oy + 100, 50, outs=3, outtype=["bang", "bang", "float"])
    _now = newobj("f 0.", _ox + 180, _oy + 100, 40, ins=2, outtype=["float"])
    _cv = newobj("expr max(-24.\\, min(24.\\, $f1 + $f2 * %g))" % (1 if _n == "Osc 2 Semi" else 0.01), _ox + 60, _oy + 120, 200, ins=2, outtype=["float"])
    _no = message(repr(_none), _ox, _oy + 120, 50)
    connect(_old, 0, _tt, 0); connect(_tt, 1, _is, 0); connect(_is, 0, _gt, 0); connect(_tt, 0, _gt, 1)
    connect(_gt, 0, _dl, 0); connect(_dl, 0, _go, 0)
    connect(O2TUNE, 0, _now, 1)
    connect(_go, 2, _cv, 1); connect(_go, 1, _now, 0); connect(_now, 0, _cv, 0); connect(_cv, 0, O2TUNE, 0)
    connect(_go, 0, _no, 0); connect(_no, 0, _old, 0)
# the plugin's own two are always 0 with this device
_oz = message('"Osc 2 Semi" 0.5, "Osc 2 Cents" 0.5', 3000, 500, 200)
connect(TRIG, 1, _oz, 0); connect(_oz, 0, VST, 0)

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
x = 418 + DX + OX; w = 68
OK_ = x + 8                                   # knob column
section("OUT", x, w)
knob_at(OK_, ROW1_Y, "Output", "Vol", -24, 12, 0, 0, "VOL", 4)
phase_button("Output Phase", "OPhase", x + 45, 9.5)
# bell fixed at the plugin defaults (300 Hz, Q 1); only the cut depth is exposed
knob_at(OK_, ROW2_Y, "Bell Gain", "Mud", -24, 0, 0, 0, "MUD", 4)

# ── fold modules: panels to the right of OUT that a button in OUT's right column opens and closes (ENV, MOD, ...).
# Any combination can be open; the open ones sit side by side in the order they are created here. The device gets
# wider by live.thisdevice's setwidth, and each panel's boxes are moved by thispatcher ("script sendbox NAME
# presentation_rect x y w h"). A closed panel is parked far to the right, so it can't be seen or clicked.
#   x = fold_module("MOD", "Mod Matrix Open", "Mod Open", width)   # creates the button; draw the panel at x, width wide
#   ... section(), knob_at(), add() ...
#   end_module()
# Everything with a presentation_rect that is created in between belongs to the panel.
COLLAPSED_W = 490 + DX + OX
FOLD_GAP = 4                    # beige gap to the right of each panel
FOLD_PARK = 6000                # how far right a closed panel is parked
folds = []                      # dicts: button id, x (as drawn), w (with the gap), first / last index in boxes
def fold_module(text, longname, shortname, width):
    k = len(folds)
    bw, bh = 12, 40                     # room for three buttons (four: 29, every 32)
    bx, by = 418 + DX + OX + 51, 30 + k * 43
    b = add({"maxclass": "live.text", "varname": longname, "mode": 1, "text": "", "texton": "",
             "patching_rect": [20 + k * 160, 700, 30, 40], "presentation": 1, "presentation_rect": [bx, by, bw, bh],
             "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""], "parameter_enable": 1,
             "fontname": FONT, "fontsize": 13.0,
             "bgcolor": SLATE, "activebgcolor": SLATE, "bgoncolor": ORANGE, "activebgoncolor": ORANGE,   # orange = open
             "textcolor": INK, "textoffcolor": INK, "activetextcolor": INK, "activetextoncolor": INK,
             "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "rounded": 0,
             "saved_attribute_attributes": {"valueof": {"parameter_longname": longname, "parameter_shortname": shortname,
                 "parameter_type": 2, "parameter_mmin": 0, "parameter_mmax": 1, "parameter_enum": ["closed", "open"],
                 "parameter_initial": [0], "parameter_initial_enable": 1, "parameter_invisible": 1}}})   # closed by default
    vletters(text, bx, by, bh)
    # no bang into the button on load: a bang flips a live.text toggle (that caused an open-then-close flash).
    # Live outputs the stored value itself when the device loads, which lays the panels out.
    x = COLLAPSED_W + sum(f["w"] for f in folds)
    NOT_IN_PRESETS.append(longname)
    folds.append({"button": b, "x": x, "w": width + FOLD_GAP, "first": len(boxes), "last": None})
    return x

def end_module():
    folds[-1]["last"] = len(boxes)

curve_redraws = []              # curve boxes: a bang here draws the curve again

def finish_folds():
    """the patch behind the buttons; call once, after the last panel"""
    X, Y = 5200, 40
    n = len(folds)
    # state = one bit per open panel
    pak = newobj("pak " + " ".join(["0"] * n), X, Y, 80, ins=n, outs=1)
    st = newobj("expr " + " + ".join("$i%d * %d" % (i + 1, 1 << i) for i in range(n)), X, Y + 25, 200, ins=n)
    ch = newobj("change 0", X, Y + 50, 60, ins=1, outs=3, outtype=["", "int", "int"])   # all closed: as the device is saved
    dl = newobj("deferlow", X, Y + 75, 60)
    tr = newobj("t b i i", X, Y + 100, 60, ins=1, outs=3, outtype=["bang", "int", "int"])
    tp = newobj("thispatcher", X + 500, Y + 160, 80, ins=1, outs=2, outtype=["", ""])
    for i, f in enumerate(folds):
        connect(f["button"], 0, pak, i)
    connect(pak, 0, st, 0); connect(st, 0, ch, 0); connect(ch, 0, dl, 0); connect(dl, 0, tr, 0)
    # first the panels move, then the width changes, then the curves are drawn again (an lcd may lose its picture)
    for i, f in enumerate(folds):
        mine = [b["box"] for b in boxes[f["first"]:f["last"]] if b["box"].get("presentation") and b["box"]["id"] not in PAGED]
        for b in mine:
            b.setdefault("varname", "fold_" + b["id"].replace("-", "_"))
        # 0 = closed, else 1 + the state of the panels before this one
        pos = newobj("expr (($i1 >> %d) & 1) * (1 + ($i1 & %d))" % (i, (1 << i) - 1), X + i * 700, Y + 130, 220)
        pch = newobj("change -1", X + i * 700, Y + 155, 70, ins=1, outs=3, outtype=["", "int", "int"])
        cnt = 1 + (1 << i)
        sel = newobj("sel " + " ".join(map(str, range(cnt))), X + i * 700, Y + 180, 120, ins=1, outs=cnt + 1,
                     outtype=["bang"] * cnt + [""])
        connect(tr, 2, pos, 0); connect(pos, 0, pch, 0); connect(pch, 0, sel, 0)
        for c in range(cnt):
            nx = FOLD_PARK + f["x"] if c == 0 else COLLAPSED_W + sum(g["w"] for q, g in enumerate(folds[:i]) if (c - 1) >> q & 1)
            cmds = ['script sendbox "%s" presentation_rect %g %g %g %g' % ((b["varname"], b["presentation_rect"][0] - f["x"] + nx) +
                    tuple(b["presentation_rect"][1:])) for b in mine]
            for q in range(0, len(cmds), 20):
                m = message(", ".join(cmds[q:q + 20]), X + i * 700 + (q // 20) * 60, Y + 210 + c * 25, 50)
                connect(sel, c, m, 0); connect(m, 0, tp, 0)
    wd = newobj("expr %d + " % COLLAPSED_W + " + ".join("(($i1 >> %d) & 1) * %d" % (i, f["w"]) for i, f in enumerate(folds)),
                X + 200, Y + 75, 300)
    ws = newobj("prepend setwidth", X + 200, Y + 100, 110)
    connect(tr, 1, wd, 0); connect(wd, 0, ws, 0); connect(ws, 0, THIS, 0)
    for r in curve_redraws:
        connect(tr, 0, r, 0)

MOD_DESTS = ["Off", "Pitch", "Osc Level", "Osc 2 Level", "Sub Level", "Cutoff", "Resonance", "Filter Drive", "Filter Env",
             "Filter Decay", "Drive", "Drive Tone", "Amp Decay", "Volume", "Uni Phase", "Uni Detune", "Uni Blend", "Osc 2 Pitch",
             "O1 Harmonics", "O1 Timbre", "O1 Morph", "O2 Harmonics", "O2 Timbre", "O2 Morph",
             "O1 Aux", "O2 Aux", "Osc 2 Phase", "Glide", "Filter Key", "Filter Vel", "Mud",
             "Amp Attack", "Flt Attack", "Pit Attack", "Pit Decay", "Pitch Depth",
             "Amp A Curve", "Amp D Curve", "Flt A Curve", "Flt D Curve", "Pit A Curve", "Pit D Curve",
             "Amp Sustain", "Amp Release", "Flt Sustain", "Flt Release", "Pit Sustain", "Pit Release", "Spread"]

# 4 ── ENVELOPES (amp / filter / pitch / mod), one tab each
w = 176
x = fold_module("ENV", "Envelopes Open", "Env Open", w)
section("ENVELOPES", x, w)
NOT_IN_PRESETS.append("Envelope Tab")
ETAB = add({"maxclass": "live.tab", "varname": "Envelope Tab", "num_lines_patching": 1, "num_lines_presentation": 1,
            "patching_rect": [7600, 40, 120, 18], "presentation": 1, "presentation_rect": [x + 6, 29, w - 12, 17],
            "numinlets": 1, "numoutlets": 3, "outlettype": ["", "", "float"], "parameter_enable": 1, "fontname": FONT, "fontsize": 9.5,
            "bgcolor": DARKBTN, "activebgcolor": DARKBTN, "bgoncolor": ORANGE, "activebgoncolor": ORANGE,
            "textcolor": TITLE, "textoncolor": INK, "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "rounded": 0, "spacing_x": 2,
            "saved_attribute_attributes": saved("Envelope Tab", "Env Tab", 2, 0, 3, 0, 0, enum=["AMP", "FILTER", "PITCH", "MOD"])})
boxes[-1]["box"]["saved_attribute_attributes"]["valueof"]["parameter_invisible"] = 1
connect(TRIG, 0, ETAB, 0)
_first, _redraw = [len(boxes)], [0]
env_page(x, "Amp", 0.5, 2000, 0, 0, -50, 10000, d_inf=True)   # decay 10 s = inf (holds)
_first.append(len(boxes)); _redraw.append(len(curve_redraws))
env_page(x, "Filter", 0.5, 200, 200, 0, 50, 10000)
_first.append(len(boxes)); _redraw.append(len(curve_redraws))
env_page(x, "Pitch", 0, 60, 60, 0, 60, 5000)
knob_at(x + 6 + 3 * STEP, ROW2_Y + 5, "Pitch Env Depth", "Depth", -48, 48, 0, 0, "DEPTH", 7)
_first.append(len(boxes)); _redraw.append(len(curve_redraws))
# MOD: an envelope for any destination, here and (as the source Mod Env) in the rows of the mod matrix
VST_NAMES.update({"Mod Attack Curve": "Mod A Curve", "Mod Decay Curve": "Mod D Curve", "Mod Env Dest": "Mod Env Dst", "Mod Env Amount": "Mod Env Amt"})
env_page(x, "Mod", 0.5, 500, 200, 0, 50, 10000)
label("DESTINATION", [x + 6 + 2 * STEP, 100, 82, 13], size=8.5)
menu("Mod Env Dest", "MEnv Dst", MOD_DESTS, 0, [x + 6 + 2 * STEP, 114, 82, 16], fontsize=9.0)
label("AMOUNT", [x + 6 + 2 * STEP, 137, 40, 13], size=8.0, just=0)
numbox("Mod Env Amount", "MEnv Amt", -100, 100, 50, [x + 6 + 3 * STEP, 135, 41, 16], None)
_first.append(len(boxes)); _redraw.append(len(curve_redraws))
# The tab in view is where it is drawn while the module is open (the first one, so always in the same place); the other tabs,
# and all of them while it is closed, are parked far to the right.
PAGED = []                                     # their boxes: finish_folds leaves them alone
_pages = [[q["box"] for q in boxes[a:b] if q["box"].get("presentation")] for a, b in zip(_first, _first[1:])]
_pk = newobj("pak 0 0", 7600, 70, 60, ins=2)
_px = newobj("expr $i1 * ($i2 + 1)", 7600, 95, 130, outtype=["int"])
_pc = newobj("change 0", 7600, 120, 60, outs=3, outtype=["", "int", "int"])
_pd = newobj("deferlow", 7600, 145, 60)
_ps = newobj("sel 0 1 2 3 4", 7600, 170, 90, outs=6, outtype=["bang"] * 5 + [""])
_pt = newobj("thispatcher", 7600, 300, 80, outs=2, outtype=["", ""])
connect(folds[-1]["button"], 0, _pk, 0); connect(ETAB, 0, _pk, 1)
connect(_pk, 0, _px, 0); connect(_px, 0, _pc, 0); connect(_pc, 0, _pd, 0); connect(_pd, 0, _ps, 0)
for _v in range(5):
    _cm = []
    for _p, _bs in sorted(enumerate(_pages, 1), key=lambda t: t[0] == _v):           # out with the old, then in with the new
        for _b in _bs:
            _b.setdefault("varname", "page_" + _b["id"].replace("-", "_"))
            _q = _b["presentation_rect"]
            _cm.append('script sendbox "%s" presentation_rect %g %g %g %g' % (_b["varname"], _q[0] + (0 if _p == _v else FOLD_PARK), _q[1], _q[2], _q[3]))
    _pb = newobj("t b b", 7600 + _v * 120, 200, 40, outs=2, outtype=["bang", "bang"])
    _pm = message(", ".join(_cm), 7600 + _v * 120, 230, 80)
    connect(_ps, _v, _pb, 0); connect(_pb, 1, _pm, 0); connect(_pm, 0, _pt, 0)
    if _v:
        for _r in curve_redraws[_redraw[_v - 1]:_redraw[_v]]: connect(_pb, 0, _r, 0)  # an lcd may lose its picture
for _bs in _pages: PAGED += [_b["id"] for _b in _bs]
for _bs in _pages[1:]:
    for _b in _bs: _b["presentation_rect"] = [_b["presentation_rect"][0] + FOLD_PARK] + list(_b["presentation_rect"][1:])
end_module()

# 5 ── MOD MATRIX: six rows of source, destination and amount, and two LFOs to use as sources. All of it runs inside the
# plugin (Engine::render in MonoDSP.hpp): the device only sends these settings when they change, never the modulation.
# The menus have the same order as kModSrcNames, kModDstNames, kLfoShapeNames and kLfoRateNames (tools/check_mod_menus.py).
MOD_SOURCES = ["Off", "LFO 1", "LFO 2", "Amp Env", "Filter Env", "Pitch Env", "Velocity", "Key", "Random", "Mod Wheel", "Pressure", "Slide",
               "Lane 1", "Lane 2", "Lane 3", "Mod Env"]
LFO_SHAPES = ["Sine", "Triangle", "Saw Up", "Saw Down", "Square", "Random"]
LFO_RATES = ["8 Bars", "4 Bars", "2 Bars", "1 Bar", "1/2D", "1/2", "1/4D", "1/2T", "1/4", "1/8D", "1/4T", "1/8", "1/16D", "1/8T",
             "1/16", "1/16T", "1/32", "0.1 Hz", "0.25 Hz", "0.5 Hz", "1 Hz", "2 Hz", "4 Hz", "6 Hz", "10 Hz"]
w = 292
x = fold_module("MOD", "Mod Matrix Open", "Mod Open", w)
section("MOD MATRIX", x, w)
M0, M1, M2, M3 = x + 6, x + 80, x + 158, x + 212      # columns: source, destination, amount, LFOs
MOD_Y, MOD_STEP = 42, 19.5
for _t, _x, _w in (("SOURCE", M0, 71), ("DESTINATION", M1, 75), ("AMOUNT", M2, 42)):
    label(_t, [_x, 28, _w, 13], size=8.5)
for _k in range(1, 7):
    _y = MOD_Y + (_k - 1) * MOD_STEP
    VST_NAMES.update({"Mod %d Source" % _k: "Mod%d Src" % _k, "Mod %d Dest" % _k: "Mod%d Dst" % _k, "Mod %d Amount" % _k: "Mod%d Amt" % _k})
    menu("Mod %d Source" % _k, "Mod%d Src" % _k, MOD_SOURCES, 0, [M0, _y, 71, 16], fontsize=9.0)
    menu("Mod %d Dest" % _k, "Mod%d Dst" % _k, MOD_DESTS, 0, [M1, _y, 75, 16], fontsize=9.0)
    numbox("Mod %d Amount" % _k, "Mod%d Amt" % _k, -100, 100, 0, [M2, _y, 42, 16], None)
panel([x + 205.5, 28, 1, 132], hexc("8A8A85"))
for _k, _y, _rate in ((1, 28, "1/4"), (2, 95, "1 Bar")):
    VST_NAMES.update({"LFO %d Shape" % _k: "LFO%d Shape" % _k, "LFO %d Rate" % _k: "LFO%d Rate" % _k, "LFO %d Retrig" % _k: "LFO%d Retrig" % _k})
    label("LFO %d" % _k, [M3, _y, 74, 13], size=8.5)
    menu("LFO %d Shape" % _k, "LFO%d Shp" % _k, LFO_SHAPES, 0, [M3, _y + 14, 74, 16], fontsize=9.0)
    menu("LFO %d Rate" % _k, "LFO%d Rate" % _k, LFO_RATES, LFO_RATES.index(_rate), [M3, _y + 32, 74, 16], fontsize=9.0)
    # orange = starts again with every new note; off = follows the song position (Hz rates run freely)
    toggle("LFO %d Retrig" % _k, "LFO%d Rtg" % _k, "RETRIG", 0, [M3, _y + 50, 74, 12], size=8.0, offcolor=SLATE)
end_module()

# 6 ── SEQUENCER, top row: PHASE SEQ, up to 32 start phases, one per step. The plugin does the stepping (seqStepForNote in MonoDSP.hpp), so nothing
# is sent while it plays, only when a value is edited or a preset changes it. The bars are a multislider that shows as many
# steps as STEPS says; the values live in 32 hidden, stored-only number boxes (kept with the set and in the presets).
SEQ_STEPS, SEQ_DEFAULT = 32, 16
SEQ_SNAP = 5                                   # degrees per mouse step of a bar; the PHASE box below takes every degree
SEQ_RATES = ["Per Note", "1 Bar", "1/2D", "1/2", "1/4D", "1/2T", "1/4", "1/8D", "1/4T", "1/8", "1/16D", "1/8T", "1/16",
             "1/16T", "1/32", "1/64"]          # same order as kSeqRateNames in the plugin
w = 680
x = fold_module("SEQ", "Sequencer Open", "Seq Open", w)
SX, SY, SW, SH = x + 26, 29, 512, 42           # the bars, 32 px for each of 16 steps; the lanes below have the same length
RX = SX + SW + 6                               # the settings of each row, 130 wide
section("SEQUENCER", x, w)
toggle("Phase Seq", "Seq On", "ON", 0, [RX, 28, 28, 14], size=8.5)
sqr = menu("Seq Rate", "Seq Rate", SEQ_RATES, SEQ_RATES.index("1/16"), [RX + 30, 28, 68, 14], fontsize=8.5)
stepper(sqr, len(SEQ_RATES), [RX + 100, 28, 14, 14], [RX + 116, 28, 14, 14])
label("STEPS", [RX, 43, 30, 13], size=8.0, just=0)

NOT_IN_PRESETS += ["Seq Edit", "Seq Edit Phase"]     # they only show and change one of the steps
def seq_box(vst_name, short, mn, mx, init, rect, units=None, stored_only=True):
    """whole-number box; stored_only = kept with the set, but not offered for automation"""
    px_, py_ = pslot()
    v = saved(vst_name, short, 1, mn, mx, init, 9 if units else 0, units)
    if stored_only: v["valueof"]["parameter_invisible"] = 1
    b = {"maxclass": "live.numbox", "varname": vst_name, "patching_rect": [px_, py_, 44, 15],
         "numinlets": 1, "numoutlets": 2, "outlettype": ["", "float"], "parameter_enable": 1,
         "fontname": FONT, "fontsize": 9.0, "textjustification": 1,
         "bgcolor": DARKBTN, "activebgcolor": DARKBTN, "textcolor": TITLE, "activetextcolor": ORANGE,
         "tricolor": TITLE, "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "triangle": 0,
         "saved_attribute_attributes": v}
    if rect: b.update(presentation=1, presentation_rect=rect)
    return add(b), px_, py_

SQN, _sx, _sy = seq_box("Seq Steps", "Seq Steps", 1, SEQ_STEPS, SEQ_DEFAULT, [RX + 30, 43, 22, 14], stored_only=False)
wire_param(SQN, "Seq Steps", 1, SEQ_STEPS, 0, _sx, _sy)

for _t, _y in (("360°", SY - 3), ("180°", SY + SH / 2 - 7), ("0°", SY + SH - 11)):
    label(_t, [x + 1, _y, 25, 13], size=7.5, just=2)
panel([SX - 1, SY - 1, SW + 2, SH + 2], BORDER)
SQM = add({"maxclass": "multislider", "patching_rect": [6400, 100, SW, SH], "presentation": 1,
           "presentation_rect": [SX, SY, SW, SH], "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""],
           "parameter_enable": 0, "size": SEQ_DEFAULT, "listresize": 0, "setminmax": [0.0, 360.0 / SEQ_SNAP], "settype": 0,
           "setstyle": 1, "contdata": 1, "orientation": 1, "spacing": 1, "signed": 0,
           "candycane": 4, "slidercolor": ORANGE, "candicane2": SLATE_HI, "candicane3": SLATE_HI, "candicane4": SLATE_HI,
           "bgcolor": DARKBTN})                # every 4th bar orange
label("STEP", [RX, 58, 30, 13], size=8.0, just=0)
SQE, _, _ = seq_box("Seq Edit", "Seq Edit", 1, SEQ_STEPS, 1, [RX + 30, 58, 22, 14])
label("PHASE", [RX + 54, 58, 32, 13], size=8.0, just=0)
SQP, _, _ = seq_box("Seq Edit Phase", "Seq Phase", 0, 360, 0, [RX + 86, 58, 44, 14], "%.0f deg")

def sq(text, dx, dy, w=60, ins=1, outs=1, outtype=None): return newobj(text, 6400 + dx, 200 + dy, w, ins, outs, outtype)
def sqm(text, dx, dy, w=40): return message(text, 6400 + dx, 200 + dy, w)
# bars -> values: the multislider sends all its bars on every mouse move, a [change] per step lets only the edited ones through.
SQOPEN = sq("gate 1 1", 0, 0, 60, ins=2)
SQU = sq("unpack" + " 0" * SEQ_STEPS, 0, 25, 600, outs=SEQ_STEPS, outtype=["int"] * SEQ_STEPS)
connect(SQM, 0, SQOPEN, 1); connect(SQOPEN, 0, SQU, 0)
SQBAR = sq("pack" + " 0" * SEQ_STEPS, 0, 325, 600, ins=SEQ_STEPS)    # bar heights
SQDEG = sq("pack" + " 0" * SEQ_STEPS, 700, 325, 600, ins=SEQ_STEPS)  # degrees
SQDRAW = sq("qlim 30 @defer 1", 0, 275, 100, ins=2)       # redraw at most every 30 ms, on the main thread
SQTOUCH = sq("t i i i", 1400, 100, 60, outs=3, outtype=["int"] * 3)  # number of the step just moved with the mouse
SQPUT = sq("gate %d 0" % SEQ_STEPS, 1400, 250, 600, ins=2, outs=SEQ_STEPS)   # PHASE box -> the step being edited; closed while loading
SQBOX = []
for k in range(SEQ_STEPS):
    nb, px_, py_ = seq_box("Seq %02d" % (k + 1), "Seq %02d" % (k + 1), 0, 360, 0, None, "%.0f deg")
    SQBOX.append(nb)
    wire_param(nb, "Seq %02d" % (k + 1), 0, 360, 0, px_, py_)
    dx, dy = (k % 8) * 260, 450 + (k // 8) * 160
    ch = sq("change", dx, dy, 50, outs=3, outtype=["", "int", "int"])
    tr = sq("t i b", dx, dy + 25, 40, outs=2, outtype=["int", "bang"])
    me = sqm("%d" % (k + 1), dx + 60, dy + 50, 30)
    mu = sq("* %d" % SEQ_SNAP, dx, dy + 50, 40, ins=2, outtype=["int"])
    connect(SQU, k, ch, 0); connect(ch, 0, tr, 0)
    connect(tr, 1, me, 0); connect(me, 0, SQTOUCH, 0)
    connect(tr, 0, mu, 0); connect(mu, 0, nb, 0)
    connect(SQPUT, k, nb, 0)
    # value -> bars
    vt = sq("t i i i", dx + 120, dy, 50, outs=3, outtype=["int"] * 3)
    un = sq("expr int($f1 / %d. + 0.5)" % SEQ_SNAP, dx + 120, dy + 25, 130)
    ut = sq("t i i", dx + 120, dy + 50, 40, outs=2, outtype=["int", "int"])
    st = sq("prepend set", dx + 180, dy + 75, 70)
    connect(nb, 0, vt, 0)
    connect(vt, 2, un, 0); connect(un, 0, ut, 0); connect(ut, 1, st, 0); connect(st, 0, ch, 0); connect(ut, 0, SQBAR, k)
    connect(vt, 1, SQDEG, k)
    connect(vt, 0, SQDRAW, 0)
# draw: the first STEPS bars, and the PHASE box of the step being edited
SQD = sq("t b b", 0, 300, 40, outs=2, outtype=["bang", "bang"])
SQSL = sq("zl slice %d" % SEQ_DEFAULT, 0, 350, 70, ins=2, outs=2)
SQSET = sq("prepend setlist", 0, 375, 90)
SQNTH = sq("zl nth 1", 700, 350, 60, ins=2, outs=2)
SQPSET = sq("prepend set", 700, 375, 80)
connect(SQDRAW, 0, SQD, 0)
connect(SQD, 1, SQBAR, 0); connect(SQBAR, 0, SQSL, 0); connect(SQSL, 0, SQSET, 0); connect(SQSET, 0, SQM, 0)
connect(SQD, 0, SQDEG, 0); connect(SQDEG, 0, SQNTH, 0); connect(SQNTH, 0, SQPSET, 0); connect(SQPSET, 0, SQP, 0)
# STEPS -> number of bars shown (whatever the resize itself sends is kept out of the values)
SQNL = sq("qlim 30 @defer 1", 250, 200, 100, ins=2)
SQNT = sq("t b b i i b", 250, 225, 80, outs=5, outtype=["bang", "bang", "int", "int", "bang"])
SQSHUT = sqm("0", 420, 250, 30); SQOP = sqm("1", 380, 250, 30)
SQSIZE = sq("prepend size", 300, 250, 80)
connect(SQN, 0, SQNL, 0); connect(SQNL, 0, SQNT, 0)
connect(SQNT, 4, SQSHUT, 0); connect(SQSHUT, 0, SQOPEN, 0)
connect(SQNT, 3, SQSIZE, 0); connect(SQSIZE, 0, SQM, 0)
connect(SQNT, 2, SQSL, 1)
connect(SQNT, 1, SQD, 0)
connect(SQNT, 0, SQOP, 0); connect(SQOP, 0, SQOPEN, 0)
# the step being edited: the last bar moved, or the number typed in EDIT STEP
SQESET = sq("prepend set", 1500, 150, 80)
connect(SQTOUCH, 2, SQPUT, 0); connect(SQTOUCH, 1, SQNTH, 1)
connect(SQTOUCH, 0, SQESET, 0); connect(SQESET, 0, SQE, 0)
SQET = sq("t i i i", 1600, 100, 60, outs=3, outtype=["int"] * 3)
SQEG = sq("gate 1 0", 1600, 75, 60, ins=2)
connect(SQE, 0, SQEG, 1); connect(SQEG, 0, SQET, 0)
connect(SQET, 2, SQPUT, 0); connect(SQET, 1, SQNTH, 1); connect(SQET, 0, SQDRAW, 0)
connect(SQP, 0, SQPUT, 1)
# both edit boxes stay disconnected until the set has loaded, so their stored values can't write into a step
SQLD = sq("delay 1000", 1600, 0, 70, ins=2, outtype=["bang"])
SQLT = sq("t b b", 1600, 25, 40, outs=2, outtype=["bang", "bang"])
SQLON = sqm("1", 1700, 50, 30)
connect(THIS, 0, SQLD, 0); connect(SQLD, 0, SQLT, 0)
connect(SQLT, 1, SQLON, 0); connect(SQLON, 0, SQEG, 0); connect(SQLT, 0, SQE, 0)
# Sound controls without a Live parameter of their own: an [i] that holds the value, takes it in and gives it out like a
# Live control does, so presets treat it like one. name -> (box id, default, True = whole number)
VIRTUAL = {}
PRESET_IN = []                                 # (source, outlet, control): sets a control, but only if the value is new

def action_menu(title, items, rect):
    """a menu of things to do: item 0 is its title, and it shows the title again after each choice. Returns the box whose
    outlets 0, 1, ... bang for items[0], items[1], ..."""
    its = []
    for i in [title] + items: its += ([","] if its else []) + i.split(" ")
    n = len(action_menus); X = 9000 + n * 700
    m = add({"maxclass": "umenu", "patching_rect": [X, 100, 120, 22], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 3, "outlettype": ["int", "", ""], "parameter_enable": 0, "items": its,
             "fontname": FONT, "fontsize": 9.0, "bgcolor": ORANGE, "bgfillcolor_type": "color", "bgfillcolor_color": ORANGE,
             "textcolor": INK, "color": INK, "elementcolor": ORANGE, "arrow": 1, "rounded": 0, "pattrmode": 0})
    t = newobj("t b i", X, 130, 40, outs=2, outtype=["bang", "int"])
    s0 = message("set 0", X + 60, 155, 50)
    sel = newobj("sel " + " ".join(str(i + 1) for i in range(len(items))), X, 185, 400, outs=len(items) + 1, outtype=["bang"] * len(items) + [""])
    connect(m, 0, t, 0); connect(t, 1, sel, 0); connect(t, 0, s0, 0); connect(s0, 0, m, 0)
    action_menus.append((m, X))
    return sel, X
action_menus = []

# phase presets: degrees for the steps. A list of 16 plays twice in 32 steps. The ones made by a function of the number of steps
# take the whole pattern: 16 steps, or 32 when STEPS is above 16.
import math
_n = range(16)
_5 = lambda v: int(v / 5 + .5) * 5
PHASE_PRESETS = [
    ("All 0", [0] * 16),
    ("Ramp Up", lambda n: [_5(360 * k / n) for k in range(n)]),
    ("Ramp Down", lambda n: [_5(360 * (n - 1 - k) / n) for k in range(n)]),
    ("Triangle", lambda n: [_5(720 / n * min(k, n - k)) for k in range(n)]),
    ("Sine", lambda n: [_5(180 - 180 * math.cos(2 * math.pi * k / n)) for k in range(n)]),
    ("0 180", [180 * (k % 2) for k in _n]),
    ("0 90 180 270", [90 * (k % 4) for k in _n]),
    ("0 120 240", lambda n: [120 * (k % 3) for k in range(n)]),
    ("Beats", [0 if k % 4 == 0 else 180 for k in _n]),
    ("Offbeats", [180 if k % 4 == 2 else 0 for k in _n]),
    ("Backbeat", [180 if k in (4, 12) else 0 for k in _n]),
    ("Beat Sweep", [90 * (k % 4) + 15 * (k // 4) for k in _n]),
    ("Tresillo", [0 if k % 8 in (0, 3, 6) else 180 for k in _n]),
    ("Son Clave", [0 if k in (0, 3, 6, 10, 12) else 180 for k in _n]),
    ("Acid", [0, 90, 0, 270, 180, 0, 90, 0, 0, 270, 0, 180, 90, 0, 180, 270]),
    ("Last Beat", lambda n: [0] * (n - 4) + [90, 180, 270, 315]),
    ("Random", None),                          # new values every time
]
_sel, _X = action_menu("PRESETS", [n for n, _ in PHASE_PRESETS], [RX + 54, 43, 76, 14])
SQLONG = newobj("expr $i1 > 16", _X + 500, 100, 80, outtype=["int"])
connect(SQN, 0, SQLONG, 0)
SQPRE = newobj("unpack" + " 0" * SEQ_STEPS, _X, 600, 400, outs=SEQ_STEPS, outtype=["int"] * SEQ_STEPS)
for _i, (_name, _v) in enumerate(PHASE_PRESETS):
    _mx, _my = _X + (_i % 3) * 220, 220 + (_i // 3) * 30
    if callable(_v):
        _w = newobj("i 0", _mx, _my, 30, ins=2, outtype=["int"])           # 1 = more than 16 steps
        _s = newobj("sel 0 1", _mx + 35, _my, 50, outs=3, outtype=["bang", "bang", ""])
        connect(_sel, _i, _w, 0); connect(SQLONG, 0, _w, 1); connect(_w, 0, _s, 0)
        for _o, _q in enumerate((_v(16) + [0] * 16, _v(32))):
            _m = message(" ".join(map(str, _q)), _mx + 90 + _o * 60, _my, 55)
            connect(_s, _o, _m, 0); connect(_m, 0, SQPRE, 0)
    elif _v:
        _m = message(" ".join(map(str, _v * 2)), _mx, _my, 210)
        connect(_sel, _i, _m, 0); connect(_m, 0, SQPRE, 0)
    else:
        _u = newobj("uzi %d" % SEQ_STEPS, _X, 420, 60, ins=2, outs=3, outtype=["bang", "bang", "int"])
        _r = newobj("random 72", _X + 60, 480, 60, ins=2, outtype=["int"])
        _m5 = newobj("* 5", _X + 60, 510, 40, ins=2, outtype=["int"])
        _g = newobj("gate %d" % SEQ_STEPS, _X, 540, 300, ins=2, outs=SEQ_STEPS)
        # the number of the step opens its way, then the value goes there
        _t2 = newobj("t b i", _X, 465, 40, outs=2, outtype=["bang", "int"])
        connect(_sel, _i, _u, 0); connect(_u, 2, _t2, 0); connect(_t2, 1, _g, 0); connect(_t2, 0, _r, 0)
        connect(_r, 0, _m5, 0); connect(_m5, 0, _g, 1)
        for k in range(SEQ_STEPS): PRESET_IN.append((_g, k, SQBOX[k]))
for k in range(SEQ_STEPS): PRESET_IN.append((SQPRE, k, SQBOX[k]))

# ---- SEQUENCER, below the bars: the LANES, three multi-point envelopes, each as long as the row of bars. A lane is STEPS steps wide (its LENGTH says how long that
# takes; points to the right of it stay, unseen and unheard, until STEPS shows them again or the lane is edited) and is played inside the plugin (LaneShape and Lane in MonoDSP.hpp); the device only sends points that were edited.
# The editor is Max's [function]. A point is stored as one whole number, 0..32662401 (or a bit less), or -1 for no point:
#   (x in 1/100 steps, 0..3200) * 10201 + (y in %, 0..100) * 101 + (curve in 1/50, -50..50) + 50
# The 96 points are kept with the set by a pattr of their own (like the presets), and in every preset.
LANES, LANE_POINTS = 3, 32
LANE_LENGTHS = LFO_RATES + ["Seq"]              # Seq = as long as the row of bars: its steps x its step length
LANE_MODES = ["Loop", "Retrig", "Once"]
def lane_point(px_, py_, c=0.0): return int(px_ * 100 + .5) * 10201 + int(py_ * 100 + .5) * 101 + int(c * 50 + 50.5)
def lane_shape(points):
    assert len(points) <= LANE_POINTS and all(a[0] < b[0] for a, b in zip(points, points[1:])), points
    return [lane_point(*p) for p in points] + [-1] * (LANE_POINTS - len(points))
def hits(times, heights=None, curve=-0.4, end=16):
    """a decay from every hit to the next one"""
    pts = [] if times[0] == 0 else [(0, 0), (times[0] - .01, 0)]
    for i, t in enumerate(times):
        nxt = times[i + 1] if i + 1 < len(times) else end
        pts += [(t, heights[i] if heights else 1), (round(nxt - .01, 2), 0, curve)]
    return pts
def gates(spans):
    pts = [(0, 0), (spans[0][0] - .01, 0)] if spans[0][0] else []
    for i, (a, b) in enumerate(spans):
        nxt = spans[i + 1][0] if i + 1 < len(spans) else 16
        pts += [(a, 1), (b, 1), (b + .01, 0)] + ([(nxt - .01, 0)] if nxt > b + .02 else [])
    return pts
def rises(times):
    pts = []
    for i, t in enumerate(times):
        pts += [(t, 0), ((times[i + 1] if i + 1 < len(times) else 16) - .01, 1, -0.3)]
    return pts
# Written for 16 steps. The rhythms are repeated in steps 17..32; the names in LANE_STRETCH are made as wide as STEPS instead.
LANE_STRETCH = ["Stairs Up", "Stairs Down", "Ramp Up", "Ramp Down", "Triangle", "Swell"]
LANE_PRESETS = [
    ("4 on the Floor", hits([0, 4, 8, 12])),
    ("Offbeats", hits([2, 6, 10, 14])),
    ("Backbeat", hits([4, 12])),
    ("8ths", hits(range(0, 16, 2))),
    ("8ths Accent", hits(range(0, 16, 2), [1, .5, .75, .5] * 2)),
    ("Dotted 8ths", hits([0, 3, 6, 9, 12, 15])),
    ("Triplets", hits([round(16 / 6 * k, 2) for k in range(6)])),
    ("Tresillo", hits([0, 3, 6, 8, 11, 14])),
    ("Cinquillo", hits([0, 4, 6, 10, 12])),
    ("Son Clave", hits([0, 3, 6, 10, 12])),
    ("Rumba Clave", hits([0, 3, 7, 10, 12])),
    ("Bossa", hits([0, 3, 6, 10, 13])),
    ("Gallop", hits([0, 2, 3, 8, 10, 11])),
    ("Acid", hits([0, 3, 4, 7, 10, 11, 14], [1, .6, .8, 1, .5, 1, .7])),
    ("Build Up", hits([0, 8, 12, 14, 15])),
    ("Pump", rises([0, 4, 8, 12])),
    ("Pump 8ths", rises(range(0, 16, 2))),
    ("Gate 4ths", gates([(0, 2), (4, 6), (8, 10), (12, 14)])),
    ("Gate 3-3-2", gates([(0, 4), (6, 10), (12, 15)])),
    ("Stairs Up", [q for k in range(4) for q in ((4 * k, .25 * (k + 1)), (4 * k + 3.99, .25 * (k + 1)))]),
    ("Stairs Down", [q for k in range(4) for q in ((4 * k, 1 - .25 * k), (4 * k + 3.99, 1 - .25 * k))]),
    ("Ramp Up", [(0, 0), (16, 1)]),
    ("Ramp Down", [(0, 1), (16, 0)]),
    ("Triangle", [(0, 0), (8, 1), (16, 0)]),
    ("Swell", [(0, 0), (12, 1, .5), (16, 0, -.4)]),
]
LANE_DEFAULT = lane_shape([(0, 1), (16, 0)])

label("LANES: CLICK ADD · SHIFT-CLICK DELETE · ALT-DRAG CURVE", [SX + SW - 300, TOP + 6, 300, 13], size=8.0, just=2, color=hexc("B9B5A6"))
NOT_IN_PRESETS.append("Lane Snap")
SNAP = add({"maxclass": "live.text", "varname": "Lane Snap", "mode": 1, "text": "SNAP", "texton": "SNAP",
            "patching_rect": [12000, 40, 40, 18], "presentation": 1, "presentation_rect": [RX, TOP + 6, 40, 13],
            "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""], "parameter_enable": 1, "fontname": FONT, "fontsize": 8.0,
            "bgcolor": SLATE, "activebgcolor": SLATE, "bgoncolor": ORANGE, "activebgoncolor": ORANGE,
            "textcolor": INK, "textoffcolor": INK, "activetextcolor": INK, "activetextoncolor": INK,
            "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "rounded": 0,
            "saved_attribute_attributes": saved("Lane Snap", "Snap", 2, 0, 1, 0, 0, enum=["off", "on"])})
boxes[-1]["box"]["saved_attribute_attributes"]["valueof"]["parameter_invisible"] = 1
SNAPV = newobj("expr $i1 * 3", 12000, 70, 80, outtype=["int"])      # 3 = both directions
SNAPI = newobj("i 0", 12000, 100, 40, ins=2, outtype=["int"])
SNAPP = newobj("prepend snap2grid", 12000, 130, 110)
connect(SNAP, 0, SNAPV, 0); connect(SNAPV, 0, SNAPI, 0); connect(SNAPI, 0, SNAPP, 0)

LALL = LANES * LANE_POINTS
LNPK = newobj("pack" + " 0" * (LALL + 1), 12000, 900, 900, ins=LALL + 1)           # inlet 0 only takes the bang
LNSAVE = newobj("qlim 200 @defer 1", 12300, 780, 110, ins=2)
LNUNP = newobj("unpack" + " 0" * LALL, 12000, 1150, 900, outs=LALL, outtype=["int"] * LALL)
LANE_FN = []
for l in range(LANES):
    ly = 75 + l * 30
    X, Y = 12000 + l * 1000, 1300
    _n = "Lane %d" % (l + 1)
    label(str(l + 1), [x + 6, ly + 5, 17, 16], size=11.0)
    panel([SX - 1, ly - 1, SW + 2, 28], BORDER)
    fn = add({"maxclass": "function", "varname": _n + " Editor", "patching_rect": [X, Y, 250, 60], "presentation": 1,
              "presentation_rect": [SX, ly, SW, 26], "numinlets": 1, "numoutlets": 4, "outlettype": ["float", "", "", "bang"],
              "parameter_enable": 0, "domain": 16.0, "range": [0.0, 1.0], "mode": 1, "classic_curve": 1, "clicksustain": 0, "autosustain": 0,
              "legend": 1, "grid": 3, "gridstep_x": 1.0, "gridstep_y": 0.25, "snap2grid": 0, "pointsize": 3.5, "linethickness": 1.5,
              "fontname": FONT, "fontsize": 8.0, "bgcolor": DARKBTN, "gridcolor": hexc("5A5A58"), "linecolor": ORANGE, "textcolor": TITLE})
    LANE_FN.append(fn)
    VST_NAMES.update({_n + " Dest": "Lane%d Dst" % (l + 1), _n + " Amount": "Lane%d Amt" % (l + 1), _n + " Length": "Lane%d Rate" % (l + 1), _n + " Mode": "Lane%d Mode" % (l + 1)})
    menu(_n + " Dest", "L%d Dst" % (l + 1), MOD_DESTS, 0, [RX, ly - 1, 84, 14], fontsize=8.5)
    numbox(_n + " Amount", "L%d Amt" % (l + 1), -100, 100, 100, [RX + 86, ly - 1, 44, 14], None)
    menu(_n + " Length", "L%d Len" % (l + 1), LANE_LENGTHS, LANE_LENGTHS.index("Seq"), [RX, ly + 13, 42, 14], fontsize=8.5)
    menu(_n + " Mode", "L%d Mode" % (l + 1), LANE_MODES, 0, [RX + 44, ly + 13, 34, 14], fontsize=8.5)
    sel, SX_ = action_menu("RHYTHM", [q for q, _ in LANE_PRESETS], [RX + 80, ly + 13, 50, 14])
    # mouse edit -> values. [function] bangs its last outlet when the mouse is done; "dump" makes it list its points.
    LUNP = newobj("unpack" + " 0" * LANE_POINTS, X, Y + 330, 400, outs=LANE_POINTS, outtype=["int"] * LANE_POINTS)
    EG = newobj("gate 1 1", X, Y + 80, 60, ins=2)                  # closed while the points are drawn from here
    ET = newobj("t b b b b b", X, Y + 110, 90, outs=5, outtype=["bang"] * 5)
    DSHUT = message("0", X + 300, Y + 110, 30); DOPEN = message("1", X + 340, Y + 110, 30)
    EDUMP = message("dump", X + 100, Y + 140, 50)
    EPAD = message(" ".join(["-1"] * LANE_POINTS), X + 160, Y + 140, 130)
    EPT = newobj("expr min(3200\\, int($f1 * 100. + 0.5)) * 10201 + int($f2 * 100. + 0.5) * 101 + int($f3 * 50. + 50.5)", X, Y + 180, 480, ins=3, outtype=["int"])
    EGRP = newobj("zl group 128", X, Y + 240, 80, ins=2, outs=2)
    ECUT = newobj("zl slice %d" % LANE_POINTS, X, Y + 280, 80, ins=2, outs=2)
    connect(fn, 3, EG, 1); connect(EG, 0, ET, 0)
    connect(ET, 4, DSHUT, 0); connect(ET, 3, EDUMP, 0); connect(EDUMP, 0, fn, 0)
    connect(fn, 2, EPT, 0); connect(EPT, 0, EGRP, 0)
    connect(ET, 2, EPAD, 0); connect(EPAD, 0, EGRP, 0)
    connect(ET, 1, EGRP, 0); connect(EGRP, 0, ECUT, 0); connect(ECUT, 0, LUNP, 0)
    connect(ET, 0, DOPEN, 0)
    # values -> drawing, at most every 30 ms, on the main thread; not for an edit made in this editor
    DG = newobj("gate 1 1", X + 500, Y + 80, 60, ins=2)
    connect(DSHUT, 0, DG, 0); connect(DOPEN, 0, DG, 0)
    DQ = newobj("qlim 30 @defer 1", X + 500, Y + 110, 100, ins=2)
    DT = newobj("t b b b b b", X + 500, Y + 140, 80, outs=5, outtype=["bang"] * 5)
    DEOFF = message("0", X + 600, Y + 170, 30); DEON = message("1", X + 640, Y + 170, 30)
    DCLR = message("snap2grid 0, clear, setrange 0. 1.", X + 680, Y + 170, 240)
    DPK = newobj("pack 0" + " -1" * LANE_POINTS, X + 500, Y + 200, 300, ins=LANE_POINTS + 1)
    DSL = newobj("zl slice 1", X + 500, Y + 230, 70, ins=2, outs=2)
    DIT = newobj("zl iter 1", X + 500, Y + 260, 70, ins=2, outs=2)
    DSP = newobj("split 0 %d" % (SEQ_DEFAULT * 1020100 + 10200), X + 500, Y + 290, 110, ins=3, outs=2, outtype=["int", "int"])
    D3 = newobj("t i i i", X + 500, Y + 320, 60, outs=3, outtype=["int"] * 3)
    DX_ = newobj("expr int($i1 / 10201) * 0.01", X + 500, Y + 350, 170)
    DY_ = newobj("expr (int($i1 / 101) % 101) * 0.01", X + 680, Y + 350, 190)
    DC_ = newobj("expr ($i1 % 101 - 50) * 0.02", X + 680, Y + 375, 170)
    DP3 = newobj("pack 0. 0. 0.", X + 500, Y + 400, 80, ins=3)
    DXYC = newobj("prepend xyc", X + 500, Y + 430, 80)
    connect(DG, 0, DQ, 0); connect(DQ, 0, DT, 0)
    connect(DT, 4, DEOFF, 0); connect(DEOFF, 0, EG, 0)
    connect(DT, 3, DCLR, 0); connect(DCLR, 0, fn, 0)
    # as wide as STEPS: the points beyond it are not drawn
    DW = newobj("i %d" % SEQ_DEFAULT, X + 850, Y + 230, 40, ins=2, outtype=["int"])
    DWP = newobj("prepend setdomain", X + 850, Y + 260, 100)
    DWM = newobj("expr $i1 * 1020100 + 10200", X + 850, Y + 290, 150, outtype=["int"])
    connect(SQN, 0, DW, 1); connect(DT, 2, DW, 0); connect(DW, 0, DWP, 0); connect(DWP, 0, fn, 0)
    connect(SQN, 0, DWM, 0); connect(DWM, 0, DSP, 2); connect(SQN, 0, DG, 1)
    connect(DT, 1, DPK, 0); connect(DPK, 0, DSL, 0); connect(DSL, 1, DIT, 0); connect(DIT, 0, DSP, 0); connect(DSP, 0, D3, 0)
    connect(D3, 2, DC_, 0); connect(DC_, 0, DP3, 2); connect(D3, 1, DY_, 0); connect(DY_, 0, DP3, 1); connect(D3, 0, DX_, 0); connect(DX_, 0, DP3, 0)
    connect(DP3, 0, DXYC, 0); connect(DXYC, 0, fn, 0)
    connect(DT, 0, DEON, 0); connect(DEON, 0, EG, 0); connect(DT, 0, SNAPI, 0)
    connect(SNAPP, 0, fn, 0)
    # a full lane takes no more points (a click would add a 33rd)
    LFQ = newobj("qlim 30 @defer 1", X + 850, Y + 110, 100, ins=2)
    LF = newobj("expr $i1 < 0", X + 850, Y + 140, 80, outtype=["int"])
    LFP = newobj("prepend clickadd", X + 850, Y + 170, 100)
    connect(LFQ, 0, LF, 0); connect(LF, 0, LFP, 0); connect(LFP, 0, fn, 0)
    for k in range(LANE_POINTS):
        PXX, PYY = X + (k % 4) * 240, 1800 + (k // 4) * 150
        q = l * 16 + k if k < 16 else LANES * 16 + l * 16 + k - 16       # points 1..16 of all lanes, then 17..32
        b = newobj("i %d" % LANE_DEFAULT[k], PXX, PYY, 70, ins=2, outtype=["int"])
        g = newobj("gate 1 1", PXX + 80, PYY + 25, 60, ins=2)
        e = newobj("t i i i", PXX + 80, PYY + 50, 50, outs=3, outtype=["int"] * 3)
        connect(b, 0, g, 1); connect(g, 0, e, 0); CTRL_PATH[b] = (g, e)
        for o, (axis, ex) in enumerate((("X", "expr ($i1 >= 0) * (int($i1 / 10201) * 0.01 + 1.) / 33."),
                                        ("Y", "expr ($i1 >= 0) * (int($i1 / 101) % 101) * 0.01"),
                                        ("C", "expr ($i1 >= 0) * ($i1 % 101) * 0.01 + ($i1 < 0) * 0.5"))):
            ee = newobj(ex, PXX + o * 78, PYY + 75, 76)
            pp = newobj('prepend "L%d P%02d %s"' % (l + 1, k + 1, axis), PXX + o * 78, PYY + 100, 76)
            connect(e, o, ee, 0); connect(ee, 0, pp, 0); connect(pp, 0, VST, 0)
        connect(TRIG, 0, b, 0)                                     # send again on load
        t4 = newobj("t i i i", PXX, PYY + 25, 60, outs=3, outtype=["int"] * 3)
        connect(b, 0, t4, 0); connect(t4, 2, DPK, k + 1); connect(t4, 1, LNPK, q + 1); connect(t4, 0, DG, 1); connect(t4, 0, LNSAVE, 0)
        if k == LANE_POINTS - 1: connect(b, 0, LFQ, 0)
        VIRTUAL["%s P%02d" % (_n, k + 1)] = (b, LANE_DEFAULT[k], True)
        PRESET_IN += [(LUNP, k, b), (LNUNP, q, b)]
    # x of every point times STEPS / 16
    STI = newobj("zl iter 1", SX_, 520, 70, ins=2, outs=2)
    STX = newobj("expr ($i1 >= 0) * (int(int($i1 / 10201) * $i2 / 16. + 0.5) * 10201 + $i1 % 10201) - ($i1 < 0)", SX_, 550, 500, ins=2, outtype=["int"])
    STN = newobj("i %d" % SEQ_DEFAULT, SX_ + 300, 520, 40, ins=2, outtype=["int"])
    STG = newobj("zl group %d" % LANE_POINTS, SX_, 580, 80, ins=2, outs=2)
    connect(SQN, 0, STN, 0); connect(STN, 0, STX, 1)
    connect(STI, 0, STX, 0); connect(STX, 0, STG, 0); connect(STG, 0, LUNP, 0)
    for i, (_name, pts) in enumerate(LANE_PRESETS):
        if _name not in LANE_STRETCH: pts = pts + [(q[0] + 16,) + tuple(q[1:]) for q in pts]
        m = message(" ".join(map(str, lane_shape(pts))), SX_ + (i % 3) * 220, 220 + (i // 3) * 30, 210)
        connect(sel, i, m, 0); connect(m, 0, STI if _name in LANE_STRETCH else LUNP, 0)

# -- keep the points with the set: pattr (blob), as for the presets. Nothing is written until the set has loaded.
LNPAT = newobj("pattr lanedata", 12000, 1000, 110, outs=3)
_i = [b["box"] for b in boxes if b["box"]["id"] == LNPAT][0]
_i.update(parameter_enable=1, saved_object_attributes={"parameter_enable": 1, "parameter_mappable": 0},
          saved_attribute_attributes={"valueof": {"parameter_longname": "Lane Data", "parameter_shortname": "Lanes",
                                                  "parameter_type": 3, "parameter_invisible": 1, "parameter_initial_enable": 0}})
LNGATE = newobj("gate 1 0", 12300, 810, 60, ins=2)
LNOPEN = message("1", 12400, 780, 30)
LNT = newobj("t b b b", 12300, 840, 60, outs=3, outtype=["bang"] * 3)
LNSL = newobj("zl slice 1", 12000, 930, 70, ins=2, outs=2)
LNCH = newobj("zl change", 12000, 965, 70, ins=2, outs=2)
LNOFF = message("0", 12400, 870, 30); LNON = message("1", 12440, 870, 30)
LNOUT = newobj("gate 1 1", 12000, 1030, 60, ins=2)               # closed while the pattr is written from here
LNRT = newobj("t l l", 12000, 1060, 50, outs=2)
LNLEN = newobj("zl len", 12100, 1085, 60, ins=2, outs=2)
LNOK = newobj("expr $i1 == %d || $i1 == 48" % LALL, 12100, 1110, 90, outtype=["int"])
LNRG = newobj("gate 1 0", 12000, 1125, 60, ins=2)
connect(LNSAVE, 0, LNGATE, 1); connect(LNGATE, 0, LNT, 0); connect(SQLT, 0, LNOPEN, 0); connect(LNOPEN, 0, LNGATE, 0)
connect(LNT, 2, LNOFF, 0); connect(LNOFF, 0, LNOUT, 0)
connect(LNT, 1, LNPK, 0); connect(LNPK, 0, LNSL, 0); connect(LNSL, 1, LNCH, 0); connect(LNCH, 0, LNPAT, 0)
connect(LNT, 0, LNON, 0); connect(LNON, 0, LNOUT, 0)
connect(LNPAT, 0, LNOUT, 1); connect(LNOUT, 0, LNRT, 0)
connect(LNRT, 1, LNLEN, 0); connect(LNLEN, 0, LNOK, 0); connect(LNOK, 0, LNRG, 0); connect(LNRT, 0, LNRG, 1); connect(LNRG, 0, LNUNP, 0)
end_module()

finish_folds()
_restyle(BGPANEL, presentation_rect=[0, 0, COLLAPSED_W + sum(f["w"] for f in folds), H])

# 7 ── PRESET module (between DRIVE and OUT): 32 named presets kept inside the device.
#   * the top menu lists them ("01 Init" … "32 Init"); choosing one loads it
#   * NAME: the name the next save uses (shows the loaded preset's name)
#   * SAVE TO menu: choosing a preset stores the current sound there under NAME
#   * a status line confirms each load / save for a moment
#   * MIDI program change 0..31 loads preset 1..32: the sound changes at once on the MIDI thread, the UI follows
# Storage is explicit (no pattrstorage/autopattr binding): a coll holds the 32 presets as
# "name v1 … vN" (one value per sound control, fixed order), and a pattr in parameter mode (blob) keeps a flat
# copy of the coll, so the presets are saved with the Live Set and in device presets. All 32 start as "Init" (the
# default sound). Loading sends each value straight into its control on Max's main thread, exactly like a click.
PRESET_SLOTS = 32
INT_CLASSES = ("live.menu", "live.tab", "live.text")
# The order of the values inside a stored preset. Append-only: sets and device presets saved by an older version hold
# a shorter list, and get the default values for whatever was added since. Never reorder, rename or remove an entry;
# put a new sound control at the end.
PRESET_ORDER = [
    # up to 1.0.1
    "Wave", "Osc Level", "Tune", "Velocity Sens", "Sub Level", "Osc Phase", "Glide", "Sub Wave", "Phase Reset", "Ignore Note Off",
    "Osc 2 Detune", "Osc 2 Level", "Osc 2 Beat", "Osc 2 Octave",
    "Filter Mode", "Cutoff", "Resonance", "Filter Env Amount", "Filter Drive", "Filter Velocity", "Filter Key Track",
    "Drive Type", "Drive", "Drive Tone", "Drive Position", "Output", "Output Phase", "Bell Gain",
    "Amp Attack", "Amp Decay", "Amp Attack Curve", "Amp Decay Curve",
    "Filter Attack", "Filter Decay", "Filter Attack Curve", "Filter Decay Curve",
    "Pitch Attack", "Pitch Decay", "Pitch Attack Curve", "Pitch Decay Curve", "Pitch Env Depth",
    # 1.0.3
    "Phase Seq", "Seq Rate", "Seq Steps"] + ["Seq %02d" % _k for _k in range(1, 33)] + [
    # 1.0.4
    "Filter Type",     # always 0 since 1.0.6
    # 1.0.5
    "LFO 1 Shape", "LFO 1 Rate", "LFO 1 Retrig", "LFO 2 Shape", "LFO 2 Rate", "LFO 2 Retrig",
    "Mod 1 Source", "Mod 1 Dest", "Mod 1 Amount", "Mod 2 Source", "Mod 2 Dest", "Mod 2 Amount",
    "Mod 3 Source", "Mod 3 Dest", "Mod 3 Amount", "Mod 4 Source", "Mod 4 Dest", "Mod 4 Amount",
    "Mod 5 Source", "Mod 5 Dest", "Mod 5 Amount", "Mod 6 Source", "Mod 6 Dest", "Mod 6 Amount",
    # 1.0.6
    "Unison", "Unison Voices", "Unison Phase", "Unison Detune", "Unison Rate", "Unison Blend",
    # 1.0.7
    "Osc 2 Semi",
    # 1.0.8; "Cutoff", "Osc Level", "Osc 2 Level" and "Sub Level" above are always OLD_NONE since then
    "Osc 2 Cents", "Cutoff Hz", "Osc Level dB", "Osc 2 Level dB", "Sub Level dB", "Osc 2 Sync",
    # 1.0.9
    "Osc 2 Wave", "O1 Harmonics", "O1 Timbre", "O1 Morph", "O1 Aux", "O2 Harmonics", "O2 Timbre", "O2 Morph", "O2 Aux"] + [
    # 1.1.0; Seq 17..32 above were unused from then to 1.4.1
    "Lane %d %s" % (_l, _n) for _l in (1, 2, 3) for _n in ["Dest", "Amount", "Length", "Mode"] + ["P%02d" % _k for _k in range(1, 17)]] + [
    # 1.2.0
    "Amp Sustain", "Amp Release", "Filter Sustain", "Filter Release", "Pitch Sustain", "Pitch Release",
    # 1.2.1; "Osc 2 Semi" and "Osc 2 Cents" above are always OLD_TUNE since then
    "Osc 2 Tune",
    # 1.3.0
    "Play Mode", "Poly Voices", "Glide Mode",
    # 1.4.0
    "Spread"] + [
    # 1.5.0. The list is almost full: 252 values fit
    "Lane %d P%02d" % (_l, _k) for _l in (1, 2, 3) for _k in range(17, 33)] + [
    "Mod Attack", "Mod Decay", "Mod Sustain", "Mod Release", "Mod Attack Curve", "Mod Decay Curve", "Mod Env Dest", "Mod Env Amount"]
PRESET_FIRST = 41                              # number of values in the oldest saved presets
_found = dict(VIRTUAL)
for _b in boxes:
    _bb = _b["box"]
    if _bb.get("parameter_enable") and _bb.get("varname") and _bb["varname"] not in NOT_IN_PRESETS:
        _v = _bb["saved_attribute_attributes"]["valueof"]
        _found[_bb["varname"]] = (_bb["id"], _v["parameter_initial"][0], _bb["maxclass"] in INT_CLASSES)
if set(_found) != set(PRESET_ORDER) or len(set(PRESET_ORDER)) != len(PRESET_ORDER):
    sys.exit("PRESET_ORDER does not match the sound controls: %s" % sorted(set(_found) ^ set(PRESET_ORDER)))
_ctrls = [_found[_n] for _n in PRESET_ORDER]   # (box id, default, is_int) of every sound control
NV = len(_ctrls)
SLOT_ATOMS = NV + 1                            # name + values
if SLOT_ATOMS > 253: sys.exit("too many sound controls: Max lists stop at 256 items")
def _fmt(v, is_int):
    return "%d" % int(round(v)) if is_int else repr(float(v))
DEFAULT_VALUES = " ".join(_fmt(v, i) for _, v, i in _ctrls)

PX0, PY0 = 4200, 700                           # patcher-side area
def pobj(text, dx, dy, w=110, ins=1, outs=1, outtype=None):
    return newobj(text, PX0 + dx, PY0 + dy, w, ins=ins, outs=outs, outtype=outtype)
def pmsg(text, dx, dy, w=110):
    return message(text, PX0 + dx, PY0 + dy, w)

# -- storage
COLL = pobj("coll ---monopresets", 0, 0, 130, ins=1, outs=4, outtype=["", "", "", "bang"])
PDATA = pobj("pattr presetdata", 0, 400, 120, ins=1, outs=3)
_restyle(PDATA, parameter_enable=1,
         saved_object_attributes={"parameter_enable": 1, "parameter_mappable": 0},
         saved_attribute_attributes={"valueof": {"parameter_longname": "Preset Data", "parameter_shortname": "Presets",
                                                 "parameter_type": 3, "parameter_invisible": 1,
                                                 "parameter_initial_enable": 0}})
# current values of every sound control (each control's output keeps its inlet up to date). pack, not pak: pak
# would build and send the whole list on every automation step of any knob; it is only needed by a save (bang).
PAKV = pobj("pack " + DEFAULT_VALUES, 0, 40, 600, ins=NV, outs=1)
for k, (bid, _, _) in enumerate(_ctrls):
    connect(bid, 0, PAKV, k)
# values -> controls (recall)
UNPV = pobj("unpack " + " ".join("0" if i else "0." for _, _, i in _ctrls), 0, 70, 600, ins=1, outs=NV)
# every value goes through a [change] that knows the control's current value, so loading a preset only touches
# the controls that actually differ (each Live parameter change costs UI work, undo, redraws)
for k, (bid, _, isint) in enumerate(_ctrls):
    ch = pobj("change -99999" + ("" if isint else "."), 2000 + (k % 8) * 140, 900 + (k // 8) * 60, 100, ins=1, outs=3)
    st = pobj("prepend set", 2000 + (k % 8) * 140, 925 + (k // 8) * 60, 80)
    connect(UNPV, k, ch, 0); connect(ch, 0, bid, 0)
    connect(bid, 0, st, 0); connect(st, 0, ch, 0)
    for _s, _o, _b in PRESET_IN:               # the phase and rhythm presets, the lane editors and the stored lanes
        if _b == bid: connect(_s, _o, ch, 0)

# -- current preset number (1..32): a hidden Live parameter, so the menu shows it again when the set is reopened
_cx, _cy = PX0 + 700, PY0
CUR = add({"maxclass": "live.numbox", "varname": "Preset Slot",
           "patching_rect": [_cx, _cy, 44, 15], "presentation": 0, "presentation_rect": [0, 0, 30, 12],
           "numinlets": 1, "numoutlets": 2, "outlettype": ["", "float"], "parameter_enable": 1,
           "fontname": FONT, "fontsize": 8.0,
           "saved_attribute_attributes": saved("Preset Slot", "Preset", 1, 1, PRESET_SLOTS, 1, 0)})
CURI = pobj("i 1", 700, 30, 40, ins=2, outs=1, outtype=["int"])
connect(CUR, 0, CURI, 1)

# -- UI
x = 418 + DX; w = PW
section("PRESET", x, w)
MENU_STYLE = {"fontname": FONT, "fontsize": 9.0, "bgcolor": SLATE, "bgfillcolor_type": "color",
              "bgfillcolor_color": SLATE, "textcolor": INK, "color": INK, "elementcolor": SLATE_HI,
              "arrow": 1, "rounded": 0, "pattrmode": 0}
PMENU = add(dict({"maxclass": "umenu", "patching_rect": [PX0 + 200, PY0 + 500, 120, 22], "presentation": 1,
                  "presentation_rect": [x + 6, 29, w - 12, 17], "numinlets": 1, "numoutlets": 3,
                  "outlettype": ["int", "", ""], "parameter_enable": 0, "items": []}, **MENU_STYLE))
label("NAME", [x + 6, 49, w - 12, 13], size=8.0, just=0)
NAMEF = add({"maxclass": "textedit", "patching_rect": [PX0 + 350, PY0 + 500, 120, 22], "presentation": 1,
             "presentation_rect": [x + 6, 62, w - 12, 17], "numinlets": 1, "numoutlets": 4,
             "outlettype": ["", "int", "", ""], "parameter_enable": 0, "lines": 1, "keymode": 1, "wordwrap": 0,
             "fontname": FONT, "fontsize": 9.0, "bgcolor": TITLE, "textcolor": INK, "bordercolor": BORDER,
             "border": 1, "rounded": 0, "text": "Init", "tabmode": 0})
SAVEM = add(dict({"maxclass": "umenu", "patching_rect": [PX0 + 500, PY0 + 500, 120, 22], "presentation": 1,
                  "presentation_rect": [x + 6, 88, w - 12, 17], "numinlets": 1, "numoutlets": 3,
                  "outlettype": ["int", "", ""], "parameter_enable": 0, "items": []}, **MENU_STYLE))
_restyle(SAVEM, bgcolor=ORANGE, bgfillcolor_color=ORANGE, elementcolor=ORANGE, items=["SAVE", "TO", "…"])
STATUS = label("", [x + 4, 110, w - 8, 13], size=8.5)
# version numbers: this device's own, and that of the plugin it has loaded (the two should be the same)
label("DEVICE " + VERSION, [x + 4, 122, w - 8, 13], size=8.0)
PLUGV = label("PLUGIN ?", [x + 4, 133, w - 8, 13], size=8.0)     # stays "?" with a plugin older than 1.0.1, or none
label("PRG CHG 0–31", [x + 4, 147, w - 8, 13], size=7.5, color=hexc("5A5A56"))

# The plugin's version is in the name of its last parameter ("MONO 1.0.1"). Once the plugin has loaded, "params"
# makes vst~ send every parameter name out its sixth-from-right outlet (2 here); the one that matches sets the label.
PVDEL = pobj("delay 1000", 1100, 0, 70, ins=2, outs=1, outtype=["bang"])
PVDEF = pobj("deferlow", 1100, 25, 60)
PVT = pobj("t b b", 1100, 50, 40, ins=1, outs=2, outtype=["bang", "bang"])
PVRESET = pmsg("set PLUGIN ?", 1160, 75, 90)
PVASK = pmsg("params", 1100, 75, 50)
PVSYM = pobj("tosymbol", 1100, 100, 60)
PVRE = pobj('regexp "MONO ([0-9.]+)"', 1100, 125, 140, ins=1, outs=5)
PVSET = pobj("prepend set PLUGIN", 1100, 150, 120)
connect(THIS, 0, PVDEL, 0); connect(PVDEL, 0, PVDEF, 0); connect(PVDEF, 0, PVT, 0)
connect(PVT, 1, PVRESET, 0); connect(PVRESET, 0, PLUGV, 0)
connect(PVT, 0, PVASK, 0); connect(PVASK, 0, VST, 0)
connect(VST, 2, PVSYM, 0); connect(PVSYM, 0, PVRE, 0)
connect(PVRE, 1, PVSET, 0); connect(PVSET, 0, PLUGV, 0)           # outlet 1: the part in brackets

# status line: "set …" then cleared after 1.5 s
STDEL = pobj("delay 1500", 900, 100, 70, ins=2, outs=1, outtype=["bang"])
STCLR = pmsg("set", 900, 125, 40)
STT = pobj("t l b", 900, 75, 50, ins=1, outs=2, outtype=["", "bang"])
connect(STT, 1, STDEL, 0); connect(STT, 0, STATUS, 0)
connect(STDEL, 0, STCLR, 0); connect(STCLR, 0, STATUS, 0)

# -- refresh both menus from the coll ("clear", then "append NN name" for 1..32), then show the current preset
RF = pobj("t b b b", 0, 120, 60, ins=1, outs=3, outtype=["bang"] * 3)
RFCLR = pmsg("clear", 80, 145, 40)
RFUZI = pobj("uzi %d" % PRESET_SLOTS, 0, 145, 60, ins=2, outs=3, outtype=["bang", "bang", "int"])
RFTI = pobj("t i i", 0, 170, 40, ins=1, outs=2, outtype=["int", "int"])
RFCOLL = COLL
RFSL = pobj("zl slice 1", 120, 195, 70, ins=2, outs=2)
RFSYM = pobj("tosymbol", 120, 220, 60)
RFPK = pobj("pack 0 s", 0, 245, 60, ins=2, outs=1)
RFSP = pobj("sprintf append %02d %s", 0, 270, 150, ins=2, outs=1)
RFCHK = pobj("t i", 0, 195, 30)                      # index into the coll (int -> that entry's data)
SMHEAD = pmsg("clear, append SAVE TO …", 80, 120, 150)               # item 0 of the SAVE TO menu is its title
connect(RF, 2, RFCLR, 0); connect(RFCLR, 0, PMENU, 0)
connect(RF, 2, SMHEAD, 0); connect(SMHEAD, 0, SAVEM, 0)
connect(RF, 1, RFUZI, 0)
connect(RFUZI, 2, RFTI, 0)
connect(RFTI, 1, RFCHK, 0)
RFGATE = pobj("gate 1 0", 120, 170, 60, ins=2, outs=1)    # coll output goes to the menu builder only while refreshing
RFON = pmsg("1", 200, 120, 30); RFOFF = pmsg("0", 240, 120, 30)
connect(RF, 2, RFON, 0); connect(RFON, 0, RFGATE, 0)
connect(RFCHK, 0, COLL, 0)
connect(RFGATE, 0, RFSL, 0)
connect(RFSL, 0, RFSYM, 0); connect(RFSYM, 0, RFPK, 1)
connect(RFTI, 0, RFPK, 0)
connect(RFPK, 0, RFSP, 0); connect(RFSP, 0, PMENU, 0); connect(RFSP, 0, SAVEM, 0)
RFSHOW = pobj("t b b", 0, 300, 40, ins=1, outs=2, outtype=["bang", "bang"])
connect(RF, 0, RFSHOW, 0)
connect(RFSHOW, 1, RFOFF, 0); connect(RFOFF, 0, RFGATE, 0)
# show the current preset in the top menu (no output); the SAVE TO menu shows its title (item 0)
SHOWM = pobj("- 1", 60, 325, 40, ins=2, outs=1)
SHOWS = pobj("prepend set", 60, 350, 80)
SAVECLR = pmsg("set 0", 160, 325, 50)
connect(RFSHOW, 0, CURI, 0); connect(CURI, 0, SHOWM, 0); connect(SHOWM, 0, SHOWS, 0); connect(SHOWS, 0, PMENU, 0)
connect(RFSHOW, 0, SAVECLR, 0); connect(SAVECLR, 0, SAVEM, 0)

# coll output (left outlet) feeds: the menu builder (RFGATE), the recall (RCGATE) and the persist builder (PSGATE);
# each is opened only while its job runs, so one coll serves all three.
connect(COLL, 0, RFGATE, 1)

# -- persist: flat copy of the coll -> pattr (blob). The pattr's own output is gated off while we write it.
PS = pobj("t b b b b", 300, 120, 70, ins=1, outs=4, outtype=["bang"] * 4)
PSUZI = pobj("uzi %d" % PRESET_SLOTS, 300, 145, 60, ins=2, outs=3, outtype=["bang", "bang", "int"])
PSGRP = pobj("zl group 256 @zlmaxsize %d" % (PRESET_SLOTS * SLOT_ATOMS + 64), 300, 195, 200, ins=2, outs=2)
# the group size can only go above 256 once zlmaxsize is set, so it is sent after loading; one more than the data,
# so it never outputs by itself: only the flush bang (after the last slot) outputs the whole list
PSLB = pobj("loadbang", 520, 170, 60, ins=1, outs=1, outtype=["bang"])
PSSZ = pmsg("%d" % (PRESET_SLOTS * SLOT_ATOMS + 1), 520, 195, 50)
PSGATE = pobj("gate 1 0", 420, 170, 60, ins=2, outs=1)
PSON = pmsg("1", 500, 120, 30); PSOFF = pmsg("0", 540, 120, 30)
PSOUTOFF = pmsg("0", 580, 145, 30); PSOUTON = pmsg("1", 620, 145, 30)
PSFLUSH = pobj("t b", 300, 170, 30, outtype=["bang"])
connect(PS, 3, PSON, 0); connect(PSON, 0, PSGATE, 0)
connect(PS, 3, PSOUTOFF, 0)
connect(PS, 2, PSUZI, 0); connect(PSUZI, 2, COLL, 0)
connect(COLL, 0, PSGATE, 1); connect(PSGATE, 0, PSGRP, 0)
connect(PS, 1, PSFLUSH, 0); connect(PSFLUSH, 0, PSGRP, 0)           # bang: output what was collected
connect(PSGRP, 0, PDATA, 0)
connect(PSLB, 0, PSSZ, 0); connect(PSSZ, 0, PSGRP, 1)
connect(PS, 0, PSOFF, 0); connect(PSOFF, 0, PSGATE, 0)
connect(PS, 0, PSOUTON, 0)
# the gate on the pattr's output (open except while we write)
PDGATE = pobj("gate 1 1", 0, 430, 60, ins=2, outs=1)
connect(PSOUTOFF, 0, PDGATE, 0); connect(PSOUTON, 0, PDGATE, 0)
connect(PDATA, 0, PDGATE, 1)

# -- restore: pattr blob (32 x the atoms per preset of the version that saved it) -> coll. A shorter preset is filled
# up with the default values of the controls added since; anything that isn't 32 equal presets is ignored.
RSFLAG = pobj("i 0", 200, 460, 40, ins=2, outs=1, outtype=["int"])
RST = pobj("t l l", 0, 460, 50, ins=1, outs=2)
RSLEN = pobj("zl len @zlmaxsize %d" % (PRESET_SLOTS * SLOT_ATOMS + 64), 60, 485, 150, ins=2, outs=2)
RSOK = pobj("expr ($i1 %% %d == 0) && ($i1 >= %d) && ($i1 <= %d)" % (PRESET_SLOTS, PRESET_SLOTS * (PRESET_FIRST + 1), PRESET_SLOTS * SLOT_ATOMS), 60, 510, 320)
RSG = pobj("gate", 0, 535, 40, ins=2, outs=1)
RSGO = pobj("t b l b", 0, 560, 60, ins=1, outs=3, outtype=["bang", "", "bang"])
RSONE = pmsg("1", 200, 585, 30)
RSZERO = pmsg("0", 260, 585, 30)
RSITER = pobj("zl iter %d @zlmaxsize %d" % (SLOT_ATOMS, PRESET_SLOTS * SLOT_ATOMS + 64), 60, 585, 160, ins=2, outs=2)
RSCH = pobj("t b l", 60, 610, 50, ins=1, outs=2, outtype=["bang", ""])
RSACC = pobj("i 0", 60, 635, 40, ins=2, outs=1, outtype=["int"])
RSINC = pobj("+ 1", 60, 660, 40, ins=2, outs=1)
RSJOIN = pobj("zl join", 60, 685, 60, ins=2, outs=2)
connect(PDGATE, 0, RST, 0)
connect(RST, 1, RSLEN, 0); connect(RSLEN, 0, RSOK, 0); connect(RSOK, 0, RSG, 0)
# atoms per saved preset: sets the size of the pieces, and which defaults are missing. The list of defaults has one
# extra item at its end, so there is always a tail to append; the final slice takes it off again.
RSN = pobj("expr max(1\\, $i1 / %d)" % PRESET_SLOTS, 400, 485, 120)
RSNT = pobj("t b i i", 400, 510, 60, ins=1, outs=3, outtype=["bang", "int", "int"])
RSDEF = pmsg("0 " + DEFAULT_VALUES + " 0", 400, 535, 600)
RSTAIL = pobj("zl slice 1", 400, 560, 70, ins=2, outs=2)
RSPAD = pobj("zl join", 230, 610, 60, ins=2, outs=2)
RSCUT = pobj("zl slice %d" % SLOT_ATOMS, 230, 635, 80, ins=2, outs=2)
connect(RSLEN, 0, RSN, 0); connect(RSN, 0, RSNT, 0)
connect(RSNT, 1, RSTAIL, 1); connect(RSNT, 0, RSDEF, 0); connect(RSDEF, 0, RSTAIL, 0); connect(RSTAIL, 1, RSPAD, 1)
connect(RST, 0, RSG, 1)
connect(RSG, 0, RSGO, 0)
connect(RSGO, 2, RSONE, 0); connect(RSONE, 0, RSFLAG, 1)             # restored: no defaults needed
connect(RSGO, 2, RSZERO, 0); connect(RSZERO, 0, RSACC, 1)            # slot counter from 0
connect(RSGO, 1, RSITER, 0)
connect(RSNT, 2, RSITER, 1)
connect(RSITER, 0, RSPAD, 0); connect(RSPAD, 0, RSCUT, 0)
# a preset from 1.0.4 / 1.0.5 has LP / BP / HP in "Filter Type": move it into "Filter Mode" (see oldtype above)
RSNAME = pobj("zl slice 1", 230, 660, 70, ins=2, outs=2)
RSVALS = pobj("unpack " + " ".join("0" if i else "0." for _, _, i in _ctrls), 230, 710, 600, ins=1, outs=NV)
RSMERGE = pobj("expr $i1 + 9 * $i2 * ($i1 < 9)", 330, 735, 190, ins=2)
RSBACK = pobj("pack " + " ".join(repr({**OLD_NONE, **OLD_TUNE}[_n]) if _n in OLD_NONE or _n in OLD_TUNE else "0" if i else "0." for _n, (_, _, i) in zip(PRESET_ORDER, _ctrls)), 230, 760, 600, ins=NV)
RSWHOLE = pobj("zl join", 230, 785, 60, ins=2, outs=2)
connect(RSCUT, 0, RSNAME, 0); connect(RSNAME, 1, RSVALS, 0); connect(RSNAME, 0, RSWHOLE, 0)
_fm, _ot = PRESET_ORDER.index("Filter Mode"), PRESET_ORDER.index("Filter Type")
for k in range(NV):                            # unpack goes from right to left: Filter Type arrives before Filter Mode
    if k == _ot: connect(RSVALS, k, RSMERGE, 1)
    elif k == _fm: connect(RSVALS, k, RSMERGE, 0); connect(RSMERGE, 0, RSBACK, k)
    elif PRESET_ORDER[k] in OLD_NONE or PRESET_ORDER[k] in OLD_NEW.values() or PRESET_ORDER[k] in OLD_TUNE or PRESET_ORDER[k] == "Osc 2 Tune": pass
    else: connect(RSVALS, k, RSBACK, k)
# a preset from before 1.0.8 has a value in the old Cutoff and level places: convert it, else keep the new control's.
# The new controls are further right in the list, so their values are here first; Filter Mode comes just after Cutoff.
for _k, (_n, _none) in enumerate(OLD_NONE.items()):
    _io, _in = PRESET_ORDER.index(_n), PRESET_ORDER.index(OLD_NEW[_n])
    _cx = 900 + _k * 330
    _pick = pobj("expr (%s) * $f2 + (1 - (%s)) * $f3" % (OLD_IS_SET % _none, OLD_IS_SET % _none), _cx, 785, 320, ins=3)
    connect(RSVALS, _in, _pick, 2); connect(_pick, 0, RSBACK, _in)
    if _n == "Cutoff":
        _hold = pobj("f", _cx, 710, 40, ins=2)
        _tr = pobj("t b i", _cx + 60, 710, 40, outs=2, outtype=["bang", "int"])
        _t2 = pobj("t f f", _cx, 735, 40, outs=2, outtype=["float", "float"])
        _cv = pobj(CUTOFF_HZ, _cx + 60, 760, 250, ins=2)
        connect(RSVALS, _io, _hold, 1); connect(RSVALS, _fm, _tr, 0)
        connect(_tr, 1, _cv, 1); connect(_tr, 0, _hold, 0); connect(_hold, 0, _t2, 0)
    else:
        _t2 = pobj("t f f", _cx, 735, 40, outs=2, outtype=["float", "float"])
        _cv = pobj(GAIN_DB, _cx + 60, 760, 250)
        connect(RSVALS, _io, _t2, 0)
    connect(_t2, 1, _cv, 0); connect(_cv, 0, _pick, 1); connect(_t2, 0, _pick, 0)
# semitones and cents up to 1.2.0: into Osc 2 Tune (from right to left: the tune, the cents, then the semitones, which set it off)
_s, _c = OLD_IS_SET % OLD_TUNE["Osc 2 Semi"], (OLD_IS_SET % OLD_TUNE["Osc 2 Cents"]).replace("$f1", "$f2")
_pick = pobj("expr max(-24.\\, min(24.\\, (%s) * $f1 + (%s) * $f2 * 0.01 + (1 - (%s)) * (1 - (%s)) * $f3))" % (_s, _c, _s, _c), 2220, 785, 500, ins=3, outtype=["float"])
for _q, _n in enumerate(("Osc 2 Semi", "Osc 2 Cents", "Osc 2 Tune")): connect(RSVALS, PRESET_ORDER.index(_n), _pick, _q)
connect(_pick, 0, RSBACK, PRESET_ORDER.index("Osc 2 Tune"))
connect(RSBACK, 0, RSWHOLE, 1); connect(RSWHOLE, 0, RSCH, 0)
connect(RSCH, 1, RSJOIN, 1)
connect(RSCH, 0, RSACC, 0); connect(RSACC, 0, RSINC, 0); connect(RSINC, 0, RSACC, 1); connect(RSINC, 0, RSJOIN, 0)
connect(RSJOIN, 0, COLL, 0)                                          # "n name v…" stores entry n
connect(RSGO, 0, RF, 0)                                              # then rebuild the menus

# -- on device load: ask the pattr for its data; if nothing valid came back, fill all 32 with the default sound
LD = pobj("delay 300", 700, 400, 70, ins=2, outs=1, outtype=["bang"])
LDT = pobj("t b b b", 700, 425, 60, ins=1, outs=3, outtype=["bang"] * 3)
LDZ = pmsg("0", 780, 450, 30)
LDSEL = pobj("sel 0", 700, 475, 40, ins=2, outs=2, outtype=["bang", ""])
DEFU = pobj("uzi %d" % PRESET_SLOTS, 700, 500, 60, ins=2, outs=3, outtype=["bang", "bang", "int"])
DEFM = pmsg("$1 Init " + DEFAULT_VALUES, 700, 525, 600)
DEFT = pobj("t b b", 640, 500, 40, ins=1, outs=2, outtype=["bang", "bang"])
connect(THIS, 0, LD, 0); connect(LD, 0, LDT, 0)
connect(LDT, 2, LDZ, 0); connect(LDZ, 0, RSFLAG, 1)
connect(LDT, 1, LNPAT, 0)                                            # the lanes too
connect(LDT, 1, PDATA, 0)                                            # bang: the pattr outputs its data -> restore
connect(LDT, 0, RSFLAG, 0); connect(RSFLAG, 0, LDSEL, 0)
connect(LDSEL, 0, DEFT, 0)
connect(DEFT, 1, DEFU, 0); connect(DEFU, 2, DEFM, 0); connect(DEFM, 0, COLL, 0)
connect(DEFT, 0, PS, 0); connect(DEFT, 0, RF, 0)                     # keep them, show them

# -- recall n (1..32), always on the main thread: coll entry -> name field + every control
RC = pobj("t i i i b", 1000, 400, 80, ins=1, outs=4, outtype=["int", "int", "int", "bang"])
RCON = pmsg("1", 1100, 425, 30); RCOFF = pmsg("0", 1140, 425, 30)
RCGATE = pobj("gate 1 0", 1000, 450, 60, ins=2, outs=1)
RCSL = pobj("zl slice 1", 1000, 475, 70, ins=2, outs=2)
RCNAME = pobj("prepend set", 1000, 500, 80)
RCPOST = pobj("t i i b", 1000, 550, 60, ins=1, outs=3, outtype=["int", "int", "bang"])
RCSTAT = pobj("sprintf set LOADED %02d", 1000, 575, 140, ins=1, outs=1)
connect(RC, 3, RCON, 0); connect(RCON, 0, RCGATE, 0)
connect(RC, 2, COLL, 0)
connect(COLL, 0, RCGATE, 1); connect(RCGATE, 0, RCSL, 0)
connect(RCSL, 1, UNPV, 0)                                            # values -> controls
connect(RCSL, 0, RCNAME, 0); connect(RCNAME, 0, NAMEF, 0)            # name -> NAME field
connect(RC, 1, RCOFF, 0); connect(RCOFF, 0, RCGATE, 0)
connect(RC, 0, RCPOST, 0)
connect(RCPOST, 1, CUR, 0)                                           # current preset (also kept with the set)
connect(RCPOST, 0, RCSTAT, 0); connect(RCSTAT, 0, STT, 0)
RCSHOW = pobj("- 1", 1080, 575, 40, ins=2, outs=1)
RCSHOWS = pobj("prepend set", 1080, 600, 80)
connect(RCPOST, 1, RCSHOW, 0); connect(RCSHOW, 0, RCSHOWS, 0); connect(RCSHOWS, 0, PMENU, 0)

# choosing in the top menu loads (menu index 0..31 -> preset 1..32)
PMADD = pobj("+ 1", 200, 560, 40, ins=2, outs=1)
connect(PMENU, 0, PMADD, 0); connect(PMADD, 0, RC, 0)

# -- save to n: entry "n name v…" from NAME and the current control values
SV = pobj("t i i i b b", 1300, 400, 100, ins=1, outs=5, outtype=["int", "int", "int", "bang", "bang"])
SVJ0 = pobj("zl join", 1300, 450, 60, ins=2, outs=2)                 # name + values
SVJ1 = pobj("zl join", 1300, 475, 60, ins=2, outs=2)                 # n + name + values
SVTXT = pobj("route text", 1420, 425, 70, ins=2, outs=2)
SVEMPTY = pobj("route bang", 1420, 450, 70, ins=2, outs=2)
SVUNT = pmsg("symbol Untitled", 1500, 475, 100)
SVSYM = pobj("tosymbol", 1420, 475, 60)
connect(SV, 4, PAKV, 0)                                              # bang: current values
connect(PAKV, 0, SVJ0, 1)
connect(SV, 3, NAMEF, 0)                                             # bang: textedit outputs its text
connect(NAMEF, 0, SVTXT, 0)
connect(SVTXT, 0, SVEMPTY, 0); connect(SVTXT, 1, SVEMPTY, 0)
connect(SVEMPTY, 0, SVUNT, 0); connect(SVUNT, 0, SVJ0, 0)
connect(SVEMPTY, 1, SVSYM, 0); connect(SVSYM, 0, SVJ0, 0)
connect(SVJ0, 0, SVJ1, 1)
connect(SV, 2, SVJ1, 0); connect(SVJ1, 0, COLL, 0)
SVDONE = pobj("t i b b", 1300, 525, 60, ins=1, outs=3, outtype=["int", "bang", "bang"])
SVSTAT = pobj("sprintf set SAVED %02d", 1300, 575, 140, ins=1, outs=1)
connect(SV, 1, SVDONE, 0)
connect(SVDONE, 2, PS, 0)                                            # keep (pattr)
connect(SVDONE, 1, RF, 0)                                            # menus show the new name
SVCUR = pobj("t i i", 1300, 550, 40, ins=1, outs=2, outtype=["int", "int"])
connect(SVDONE, 0, SVCUR, 0)
connect(SVCUR, 1, CUR, 0)                                            # the saved preset becomes the current one
connect(SVCUR, 0, SVSTAT, 0); connect(SVSTAT, 0, STT, 0)
SVSHOW = pobj("- 1", 1400, 575, 40, ins=2, outs=1)
SVSHOWS = pobj("prepend set", 1400, 600, 80)
connect(SVCUR, 1, SVSHOW, 0); connect(SVSHOW, 0, SVSHOWS, 0); connect(SVSHOWS, 0, PMENU, 0)
# SAVE TO menu: item 0 is the title, items 1..32 save to that preset; then the menu shows its title again
SMADD = pobj("sel 0", 500, 560, 40, ins=2, outs=2, outtype=["bang", ""])
SMT = pobj("t b i", 500, 585, 40, ins=1, outs=2, outtype=["bang", "int"])
SMCLR = pmsg("set 0", 560, 610, 50)
connect(SAVEM, 0, SMADD, 0); connect(SMADD, 1, SMT, 0)
connect(SMT, 1, SV, 0)
connect(SMT, 0, SMCLR, 0); connect(SMCLR, 0, SAVEM, 0)

# -- MIDI program change, parsed from the raw MIDI bytes: status 0xC0..0xCF, then one data byte = program 0..127
PCSPL = pobj("split 192 207", 1600, 400, 90, ins=3, outs=2)
PCDAT = pobj("split 0 127", 1700, 430, 80, ins=3, outs=2)
PCON = pmsg("1", 1600, 430, 30); PCOFF = pmsg("0", 1780, 460, 30)
PCGATE = pobj("gate", 1600, 490, 40, ins=2, outs=1)
PCTB = pobj("t i b", 1600, 515, 50, ins=1, outs=2, outtype=["int", "bang"])
PCOFF2 = pmsg("0", 1660, 540, 30)
PCRNG = pobj("split 0 %d" % (PRESET_SLOTS - 1), 1600, 540, 80, ins=3, outs=2)
PCADD = pobj("+ 1", 1600, 565, 40, ins=2, outs=1)
connect(MIDIIN, 0, PCSPL, 0)
connect(PCSPL, 0, PCON, 0); connect(PCON, 0, PCGATE, 0)              # program change status: open for one byte
connect(PCSPL, 1, PCDAT, 0)
connect(PCDAT, 1, PCOFF, 0); connect(PCOFF, 0, PCGATE, 0)            # any other status byte: close
connect(PCDAT, 0, PCGATE, 1)                                         # data bytes pass only after 0xCn
connect(PCGATE, 0, PCTB, 0)
connect(PCTB, 1, PCOFF2, 0); connect(PCOFF2, 0, PCGATE, 0)
# Sound first, on the MIDI thread, so it is in place before the note (notes wait 3 ms): the preset's values go
# from a second view of the same coll straight into each control's converter -> plugin. The knobs, menus, NAME
# and menu follow on the main thread (deferlow), with the control -> plugin gates closed, so that update never
# resends anything to the plugin (a newer program change may already have played).
PCT = pobj("t i i", 1600, 590, 50, ins=1, outs=2, outtype=["int", "int"])
HPCOLL = pobj("coll ---monopresets", 1700, 615, 130, ins=1, outs=4, outtype=["", "", "", "bang"])
HPSL = pobj("zl slice 1", 1700, 640, 70, ins=2, outs=2)
HPUNP = pobj("unpack " + " ".join("0" if i else "0." for _, _, i in _ctrls), 1700, 665, 600, ins=1, outs=NV)
connect(PCTB, 0, PCRNG, 0); connect(PCRNG, 0, PCADD, 0); connect(PCADD, 0, PCT, 0)
connect(PCT, 1, HPCOLL, 0); connect(HPCOLL, 0, HPSL, 0); connect(HPSL, 1, HPUNP, 0)
# only values that differ from what the plugin has now are sent ([change] per control, kept in step with
# everything that reaches the plugin through the control's gate)
for k, (bid, _, isint) in enumerate(_ctrls):
    if bid not in CTRL_PATH: continue          # Filter Type: not a plugin parameter
    g, e = CTRL_PATH[bid]
    ch = pobj("change -99999" + ("" if isint else "."), 2000 + (k % 8) * 140, 1500 + (k // 8) * 60, 100, ins=1, outs=3)
    st = pobj("prepend set", 2000 + (k % 8) * 140, 1525 + (k // 8) * 60, 80)
    connect(HPUNP, k, ch, 0); connect(ch, 0, e, 0)
    connect(g, 0, st, 0); connect(st, 0, ch, 0)
PCDEF = pobj("qlim 40", 1600, 615, 60, ins=2, outs=1)   # main thread, at most every 40 ms, latest preset only
UIT = pobj("t b i b", 1600, 700, 60, ins=1, outs=3, outtype=["bang", "int", "bang"])
UICLOSE = pmsg("0", 1660, 725, 30); UIOPEN = pmsg("1", 1600, 725, 30)
connect(PCT, 0, PCDEF, 0); connect(PCDEF, 0, UIT, 0)
connect(UIT, 2, UICLOSE, 0)
connect(UIT, 1, RC, 0)
connect(UIT, 0, UIOPEN, 0)
for bid, (g, _) in CTRL_PATH.items():
    if bid in [c[0] for c in _ctrls]:
        connect(UICLOSE, 0, g, 0); connect(UIOPEN, 0, g, 0)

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
        "devicewidth": float(COLLAPSED_W),   # opens collapsed; live.thisdevice setwidth widens it when a fold module is open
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
