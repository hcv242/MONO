#!/usr/bin/env python3
"""Generates POLY.amxd: a polyphonic Max for Live instrument that makes its sound itself, in gen~ inside a poly~. No plugin is needed.
The panel comes from MONO's (make_amxd.py). The voice is poly_voice.genexpr, and what both sides have to agree on is in poly_spec.py.
Every control is a Live parameter (automatable, saved with the set). Its value goes to all voices as the Param of that name ("s ---poly"),
or into a buffer~ that all voices read (---polydata: the LFOs, the mod matrix, pitch bend and pressure of each channel, the song's place).

Usage: python3 m4l/make_poly.py [output.amxd]
"""
import json, math, re, struct, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import poly_spec as S

OUT = sys.argv[1] if len(sys.argv) > 1 else "POLY.amxd"
VERSION = S.VERSION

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
# four muted colours for the envelopes, shared by the LFOs: tabs, editor or curves, and the band and needle of the knob that is moved
ENV_HUES = [hexc(_h) for _h in ("C4705F", "B0A95C", "6796A8", "B3A08C")]             # amp, filter, pitch, mod
LFO_HUES = [ENV_HUES[_k] for _k in (0, 1, 2, 3, 1, 2, 0, 3)]        # neighbours differ, and LFO 6 from the filter envelope: both move the cutoff
NOFOCUS  = [0.0, 0.0, 0.0, 0.0]     # no focus frame when a control is clicked

FONT = "Ableton Sans Bold"

WAVES = S.WAVES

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

class GateIn(str): pass                        # a gate's id, where a label's is expected: messages go to its right inlet
def connect(src, so, dst, di):
    if isinstance(dst, GateIn): dst, di = str(dst), 1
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

NOTE_DELAY = 3                     # ms; with less, automation in bounces and with larger audio buffers came late in MONO
# ------------------------------------------------------------------ from the controls to the voices
SEND = newobj("s ---poly", 700, 1000, 70, outs=0)                    # "name value": a Param of every voice
POKE = newobj("peek~ ---polydata", 500, 1000, 110, ins=3, outtype=["float"])        # "place value": into the buffer~ that they all read
newobj("buffer~ ---polydata @samps %d" % S.BUFFER_SIZE, 500, 1040, 200, outs=2, outtype=["float", "bang"])
def poke_list(at, x, y):
    """gives a box that takes a list, for the places from at on"""
    f = newobj("listfunnel %d" % at, x, y, 90, outtype=["list"]); connect(f, 0, POKE, 0); return f

VOICE = "poly-voice-" + VERSION.replace(".", "")                     # its file inside the device. Another version of the device has another one
POLY = newobj("poly~ %s %d up %d" % (VOICE, S.VOICES, S.OVERSAMPLING), 700, 900, 200, ins=1, outs=2, outtype=["signal", "signal"])
OUTL = newobj("plugout~", 700, 960, 80, ins=2, outs=2, outtype=["signal", "signal"])
connect(POLY, 0, OUTL, 0); connect(POLY, 1, OUTL, 1)

THIS = newobj("live.thisdevice", 20, 760, 100, ins=1, outs=3, outtype=["bang", "int", "int"])
DEL = newobj("delay 300", 20, 790, 70, ins=2, outs=1, outtype=["bang"])
TRIG = newobj("t b b", 20, 820, 50, ins=1, outs=2, outtype=["bang", "bang"])
connect(THIS, 0, TRIG, 0); connect(THIS, 0, DEL, 0); connect(DEL, 0, TRIG, 0)
REFRESH = newobj("t b", 20, 850, 30, outtype=["bang"])         # every control sends its value (not live.text toggles: a bang would flip them)
connect(TRIG, 0, REFRESH, 0)
# what never changes in the buffer~: the rates, the ratios of the unison, a tempo to start with, and the source of the mod envelope's own row
LOADB = newobj("loadbang", 200, 790, 60, outtype=["bang"]); _start = S.buffer_start()
for _k, (_a, _z) in enumerate(((S.RATES_AT, S.RATIOS_AT + len(S.RATIOS)), (S.TIME + 2, S.TIME + 3), (S.MATRIX + (S.MATRIX_ROWS - 1) * 3, S.MATRIX + (S.MATRIX_ROWS - 1) * 3 + 1))
    + tuple((_q, min(_q + 100, S.METERS_AT)) for _q in range(S.FILTERS_AT, S.METERS_AT, 100))):
    _m = message(" ".join("%.8g" % _v for _v in _start[_a:_z]), 200 + _k * 130, 820, 120); connect(LOADB, 0, _m, 0); connect(TRIG, 1, _m, 0); connect(_m, 0, poke_list(_a, 200 + _k * 130, 850), 0)

DB = "expr ($f1 > -59.95) * pow(10.\\, $f1 / 20.)"
# the filter menu: None, the low passes of the five models, their band passes, their high passes, the odd ones. The voice has them model by model, None last
FTYPE = "expr ($i1 == 0) * 23 + ($i1 > 0) * (($i1 < 16) * ((($i1 - 1) % 5) * 3 + ($i1 - 1) / 5) + ($i1 > 15) * ($i1 - 1))"
WIRES = {                                      # control -> Param of the voice, and what its value goes through
    "Wave": "oscwave", "Osc Level dB": ("lev1", DB), "Tune": "tune", "Velocity Sens": "velsens", "Sub Level dB": ("levsub", DB), "Osc Phase": "ophase",
    "Sub Wave": "subwave", "O2 Level dB": ("lev2", DB), "O2 Semi": "semi2", "O2 Cents": "cents2", "O2 Sync": "sync2", "O2 FM": "fm2", "O2 X-Mod": "xmod", "O2 AM": "am2",
    "Unison": "umode", "Unison Voices": ("uvoices", "expr $i1 + 2"), "Unison Phase": "uphase", "Unison Detune": "udetune", "Unison Rate": ("urate", "expr $i1 + 1"),
    "Unison Blend": "ublend", "Glide": "glidems", "Spread": "spread",
    "Filter 1": ("ftype", FTYPE), "Filter 2": ("ftype_2", FTYPE), "Filter Routing": "froute", "Cutoff Hz": ("cutoff", "expr log(max($f1\\, 1.)) / log(2.)"), "Resonance": "reso", "Filter FM": "filfm", "Filter Env Amount": "filenv",
    "Filter Velocity": "filvel", "Filter Key Track": "filkey", "Drive Type": "dtype", "Drive": "drive", "Drive Tone": "dtone", "Drive Position": "dpost",
    "Output": ("outgain", DB), "Output Phase": "outphase", "Bell Gain": "mud", "HP Freq": ("hpcut", "expr log(max($f1\\, 1.)) / log(2.)"), "Ignore Note Off": "oneshot", "Pitch Env Depth": "q_depth"}
for _e, _p in (("Amp", "a_"), ("Filter", "f_"), ("Pitch", "q_"), ("Mod", "n_")):
    for _n, _q in (("Attack", "at"), ("Decay", "de"), ("Sustain", "su"), ("Release", "re"), ("Attack Curve", "ca"), ("Decay Curve", "cd"), ("Release Curve", "cr")):
        WIRES["%s %s" % (_e, _n)] = _p + _q
for _n, _q in (("Cutoff Hz", "Cutoff Hz"), ("Resonance", "Resonance"), ("FM", "Filter FM"), ("Env Amount", "Filter Env Amount"), ("Velocity", "Filter Velocity"), ("Key Track", "Filter Key Track")):
    _w = WIRES[_q]; WIRES["F2 " + _n] = (_w[0] + "_2",) + _w[1:] if isinstance(_w, tuple) else _w + "_2"
PLACES = {"Mod Env To": S.MATRIX + (S.MATRIX_ROWS - 1) * 3 + 1, "Mod Env Amount": S.MATRIX + (S.MATRIX_ROWS - 1) * 3 + 2}      # control -> its place in the buffer~
for _k in range(6):
    for _q, _n in enumerate(("From", "To", "Amount")): PLACES["Mod %d %s" % (_k + 1, _n)] = S.MATRIX + _k * 3 + _q
for _l in range(S.LFOS):
    for _q, _n in enumerate(("Rate", "Mode", "Rise", "Delay", "Smooth", "Bipolar", "Depth", "To")): PLACES["L%d %s" % (_l + 1, _n)] = S.SETTINGS + _l * 8 + _q
HERE_ONLY = ["Play Mode", "Poly Voices", "Glide Mode", "Scale Key", "F1 Scale", "F2 Scale", "Filter Model", "Filter Type", "Filter"]     # these work in the device, see TAKES
TAKES = {}                                     # control -> the box that takes its value; a preset called by a program change comes in there too
def wire_param(ui_id, name, x, y, refresh=True):
    """a control's value goes to the voices"""
    if name in HERE_ONLY: TAKES[name] = first = newobj("t i", x, y + 56, 40, outtype=["int"])
    elif name in PLACES:
        TAKES[name] = first = newobj("prepend %d" % PLACES[name], x, y + 56, 90); connect(first, 0, POKE, 0)
    else:
        w = WIRES[name]; p, e = w if isinstance(w, tuple) else (w, None)
        first = last = newobj("prepend " + p, x, y + 84, 120); connect(last, 0, SEND, 0)
        if e: first = newobj(e, x, y + 56, 250); connect(first, 0, last, 0)
        if name == "Ignore Note Off": _t = newobj("t i i", x, y + 30, 50, outs=2, outtype=["int", "int"]); connect(_t, 0, first, 0); first = _t
        TAKES[name] = first
    connect(ui_id, 0, first, 0)
    if refresh: connect(REFRESH, 0, ui_id, 0)

PIDX = [0]
def pslot():
    i = PIDX[0]; PIDX[0] += 1
    return 20 + (i % 6) * 270, 40 + (i // 6) * 130

# Live's "Update Limit (ms)" (Max's Parameter Mode docs: "Limits the rate of updates when new values are triggered by
# automation"). It applies to automation only, not to the mouse. Without it Live can send a new value about every ms,
# and each one costs a control update, and a redraw: automating the cutoff made Live stutter,
# moving it by mouse did not. The voice smooths level, cutoff, resonance and drive over 5 ms, so 5 ms steps stay smooth.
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
# Live sends automation up to about once per ms; without this, every step also computed, formatted and redrew the text. The value sent to the voices is not limited.
LABEL_MS = 50
BAND = 5.5                                     # px, the coloured band of a modulated knob
# measured in a picture of Live: live.dial turns 300 degrees around a point 13.9 below its top, and Max's dial draws its slice with 0.757 of its
# box, so the box is larger than the disc. The knob's outline is drawn again over the slices, which hides their edge whatever its exact size
DIAL_DOWN, TRAVEL, SLICE, COVER_MORE = 1.4, 300, 34, 5
METER_KNOBS = [_m[0] for _m in S.METERS]       # the knobs that the matrix, the LFOs and the envelopes can move
METERS = {}                                    # name of the knob -> its band along the knob's edge (two slices), the knob, and its least, most and exponent

def knob(name, short, mn, mx, init, rect, unitstyle, units=None, exponent=1.0, saved_style=None, inf_at=None, whole=False, snap=None):
    rx, ry, rw, rh = rect
    cx, cy = rx + rw / 2.0, ry + 12.5 * rw / 39.0
    dsz = DISC * rw / 39.0
    add({"maxclass": "panel", "patching_rect": [10, 10, 20, 20], "presentation": 1,
         "presentation_rect": [round(cx - dsz / 2, 1), round(cy - dsz / 2, 1), round(dsz, 1), round(dsz, 1)],
         "background": 1, "ignoreclick": 1, "numinlets": 1, "numoutlets": 0, "shape": 1, "mode": 0,
         "rounded": int(dsz), "border": 2, "bordercolor": KNOBRING,
         "bgcolor": KNOB, "bgfillcolor_type": "color", "bgfillcolor_color": KNOB})
    x, y = pslot()
    if name in METER_KNOBS:                    # a band along the edge, from the knob's setting to where the modulation has it: Max's own dial, as
        # a slice from the start of the travel to the higher of the two, a black one over it to the lower (it starts a little earlier, or the
        # first one's edge would show), and a black middle
        psz = SLICE * rw / 39.0
        pie, cover = [add({"maxclass": "dial", "varname": _q + name, "patching_rect": [x, y + 160, 40, 40], "presentation": 1,
             "presentation_rect": [round(cx - _z / 2, 1), round(cy - _z / 2, 1), round(_z, 1), round(_z, 1)], "ignoreclick": 1,
             "numinlets": 1, "numoutlets": 1, "outlettype": ["float"], "parameter_enable": 0, "mode": 2, "thickness": 100.0, "degrees": TRAVEL + _m, "size": _s,
             "bgcolor": NOFOCUS, "outlinecolor": NOFOCUS, "needlecolor": _c}) for _q, _z, _c, _m, _s in (("Pie ", psz, NOFOCUS, 0, 100.0), ("Cover ", psz + 1, KNOB, 2 * COVER_MORE, 10.0 * (TRAVEL + 2 * COVER_MORE)))]
        psz = dsz - 4 - 2 * BAND
        panel([round(cx - psz / 2, 1), round(cy - psz / 2, 1), round(psz, 1), round(psz, 1)], KNOB); boxes[-1]["box"].update(background=0, shape=1, rounded=int(psz) + 1)
        panel([round(cx - dsz / 2, 1), round(cy - dsz / 2, 1), round(dsz, 1), round(dsz, 1)], NOFOCUS); boxes[-1]["box"].update(background=0, shape=1, rounded=int(dsz), border=2, bordercolor=KNOBRING)
    d = add({"maxclass": "live.dial", "varname": name,
             "patching_rect": [x, y, 44, 48], "presentation": 1, "presentation_rect": [rect[0], round(rect[1] - DIAL_DOWN, 1)] + list(rect[2:]),
             "numinlets": 1, "numoutlets": 2, "outlettype": ["", "float"], "parameter_enable": 1,
             "showname": 0, "shownumber": 0, "appearance": 0,
             "fontname": FONT, "fontsize": 9.0,
             "activedialcolor": [0.0, 0.0, 0.0, 0.0], "dialcolor": [0.0, 0.0, 0.0, 0.0],   # arc hidden: only the needle is drawn
             "activefgdialcolor": NOFOCUS, "fgdialcolor": NOFOCUS,     # and the dark track under it, which covered the knob's outline but for the bottom
             "activeneedlecolor": NEEDLE, "needlecolor": NEEDLE,
             "textcolor": INK, "focusbordercolor": NOFOCUS,
             "triangle": 0,
             "saved_attribute_attributes": limit_automation(saved(name, short, 1 if whole else 0, mn, mx, init, saved_style or unitstyle, units, exponent), name)})
    wire_param(d, name, x, y + 52)
    src = newobj("qlim %d @defer 1" % LABEL_MS, x + 130, y, 60, ins=2, outs=1); connect(d, 0, src, 0)
    if snap: src, note = snap(src)             # a cutoff: outlet 0 while it has no scale, else its note goes to the label
    lab = value_label(src, rx, ry, rw, unitstyle, units, x + 130, y, inf_at, shared=not snap)
    if snap: connect(note, 0, lab, 0); box_of(d)["value_label"] = lab
    if name in METER_KNOBS: METERS[name] = (pie, cover, d, mn, mx, exponent)     # see METERS below
    return d

FORMATS = {}                                   # what a value's text depends on -> the box that takes "value number", the gate to the labels, the labels
def value_label(dial, rx, ry, rw, unitstyle, units, px_, py_, inf_at=None, shared=False):
    """value text under a knob, placed by us (Live's own number sits ~2 px too close to the disc).
    Max's sprintf ignores %.1f precision and has no %%, so numbers are built from integers."""
    lab = own = label("", [rx - 10, ry + 25.2, rw + 20, 13], size=9.0)
    P = [px_, py_]
    if shared:
        # all knobs with the same unit use the same objects: the value (from its qlim, so on the main thread) goes in as "value number", and
        # the number opens the gate to its label first
        key = (unitstyle, units, inf_at); new = key not in FORMATS
        if new:
            u = newobj("unpack 0. 0", px_, py_ + 50, 70, outs=2, outtype=["float", "int"]); g = newobj("gate 1 0", px_, py_ + 700, 200, ins=2)
            connect(u, 1, g, 0); FORMATS[key] = (u, g, [])
        u, g, labs = FORMATS[key]; labs.append(own)
        n = newobj("append %d" % len(labs), px_, py_ + 24, 70); connect(dial, 0, n, 0); connect(n, 0, u, 0); connect(g, len(labs) - 1, own, 0)
        box_of(g).update(text="gate %d 0" % len(labs), numoutlets=len(labs), outlettype=[""] * len(labs))
        if not new: return own
        dial, lab, P[1] = u, GateIn(g), py_ + 50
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
        return own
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
    elif unitstyle == 96:                      # Osc Phase: 0 is free, from there on degrees + 1
        sp = o("split 0. 0.4999", outs=2, ins=3)
        inf = o("t b"); msg = message("set FREE", P[0] + 120, P[1], 90)
        connect(dial, 0, sp, 0); connect(sp, 0, inf, 0); connect(inf, 0, msg, 0); connect(msg, 0, lab, 0)
        k = o("expr $f1 - 1.")
        connect(sp, 1, k, 0)
        integer(k, "deg")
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
        if inf_at:                             # top of the range = inf (the envelope holds the note there)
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
    return own

# How long a menu's list can be. Live opens it over or under the menu. If it fits neither way, the list lies on the menu with the chosen line under
# the mouse, so letting go of the button (later than about 0.2 s) chooses that line and the list closes again. Measured in Live 13 on a screen
# of 1440 x 900: the height of a line, the room between a menu at y = 29 and the top of the screen, and that a list higher than the screen gets columns.
def check_list(name, count, fontsize, y, umenu=False):
    line = 2.2 * fontsize - 0.8 if umenu else 2.4 * fontsize - 3.6
    columns = math.ceil(count * line / 876)
    if math.ceil(count / columns) * line + 4 > 655 + y - 29: sys.exit("the list of %s is too long to open above it: use a smaller font" % name)

def menu(name, short, items, init, rect, fontsize=10.0):
    check_list(name, len(items), fontsize, rect[1] or 999)
    x, y = pslot()
    m = add({"maxclass": "live.menu", "varname": name,
             "patching_rect": [x, y, 100, 15], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 3, "outlettype": ["", "", "float"], "parameter_enable": 1,
             "fontname": FONT, "fontsize": fontsize,
             "bgcolor": SLATE, "activebgcolor": SLATE, "bgfillcolor_type": "color",
             "bgfillcolor_color": SLATE, "textcolor": INK, "activetextcolor": INK,
             "tricolor": INK, "arrowcolor": INK, "bordercolor": BORDER, "focusbordercolor": NOFOCUS,
             "saved_attribute_attributes": saved(name, short, 2, 0, len(items) - 1, init, 0, enum=items)})
    wire_param(m, name, x, y + 52)
    return m

def tab(name, short, items, init, rect):
    x, y = pslot()
    t = add({"maxclass": "live.tab", "varname": name, "num_lines_patching": 1, "num_lines_presentation": 1,
             "patching_rect": [x, y, 80, 18], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 3, "outlettype": ["", "", "float"], "parameter_enable": 1,
             "fontname": FONT, "fontsize": 10.0,
             "bgcolor": DARKBTN, "activebgcolor": DARKBTN, "bgoncolor": ORANGE, "activebgoncolor": ORANGE,
             "textcolor": TITLE, "textoncolor": INK, "bordercolor": BORDER, "focusbordercolor": NOFOCUS,
             "rounded": 0, "spacing_x": 2,
             "saved_attribute_attributes": saved(name, short, 2, 0, len(items) - 1, init, 0, enum=items)})
    wire_param(t, name, x, y + 52)
    return t

def toggle(name, short, text, init, rect, size=10.0, oncolor=None, ontext=None, offcolor=None):
    x, y = pslot()
    t = add({"maxclass": "live.text", "varname": name, "mode": 1, "text": text, "texton": text,
             "patching_rect": [x, y, 60, 18], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""], "parameter_enable": 1,
             "fontname": FONT, "fontsize": size,
             "bgcolor": offcolor or DARKBTN, "activebgcolor": offcolor or DARKBTN, "bgoncolor": oncolor or ORANGE, "activebgoncolor": oncolor or ORANGE,
             "textcolor": ontext or INK, "textoffcolor": TITLE, "activetextcolor": ontext or INK, "activetextoncolor": ontext or INK,
             "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "rounded": 0,
             "saved_attribute_attributes": saved(name, short, 2, 0, 1, init, 0, enum=["off", "on"])})
    wire_param(t, name, x, y + 52, refresh=False)
    return t

# ------------------------------------------------------------------ curve boxes
def numbox(name, short, mn, mx, init, rect, units, taper=0):
    x, y = pslot()
    n = add({"maxclass": "live.numbox", "varname": name,
             "patching_rect": [x, y, 44, 15], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 2, "outlettype": ["", "float"], "parameter_enable": 1,
             "fontname": FONT, "fontsize": 9.0, "textjustification": 1,
             "bgcolor": DARKBTN, "activebgcolor": DARKBTN, "textcolor": TITLE, "activetextcolor": ORANGE,
             "tricolor": TITLE, "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "triangle": 0,
             "saved_attribute_attributes": limit_automation(saved(name, short, 0, mn, mx, init, 9 if units else 5, units, float(taper or 1)), name)})
    wire_param(n, name, x, y)
    return n, x, y

def HUE_BOX(c): return {"bgcolor": c, "activebgcolor": c, "textcolor": INK, "activetextcolor": INK, "tricolor": INK}
def curve_box(name, short, init, rect, is_decay, hue=SLATE):
    """Box with the drawn curve: click/drag pulls the curve towards the mouse.
    The value (-100..100 %) lives in a live.numbox below the box (automatable)."""
    bx, by, W, Hh = rect
    P = 3                      # inner padding (px)
    N = 24                     # line segments
    R = Hh - 2 * P
    XW = W - 2 * P
    panel([bx - 1, by - 1, W + 2, Hh + 2], BORDER)
    n, x, y = numbox(name, short, -100, 100, init, [bx - 3, by + Hh + 3, W + 6, 14], None)
    lx, ly = x + 120, y
    lcd = add({"maxclass": "lcd", "patching_rect": [lx, ly + 110, W, Hh], "presentation": 1,
               "presentation_rect": [bx, by, W, Hh], "numinlets": 1, "numoutlets": 4,
               "outlettype": ["list", "list", "int", ""], "local": 0, "idle": 0, "border": 0,
               "bgcolor": hue})
    # mouse -> value
    sign = -1.0 if is_decay else 1.0
    mexpr = newobj("expr max(-100.\\, min(100.\\, %g * (%g - $i2) / %g * 100.))" % (sign, Hh / 2.0, Hh / 2.0 - P),
                   lx, ly + 165, 250, ins=2)
    connect(lcd, 0, mexpr, 0)
    connect(mexpr, 0, n, 0)
    # value -> drawing, on the main thread: one drawer for all curves. It gets "value, number, 1 for a decay"
    if not CURVES:
        X, Y = 11000, 3000
        yexpr = newobj("expr %d + (1. - abs($i3 - (1. - exp(-($f2 * 0.09 + 0.002 * (($f2 >= 0) * 2 - 1)) * $i1 / %d.)) / (1. - exp(-($f2 * 0.09 + 0.002 * (($f2 >= 0) * 2 - 1)))))) * %d" % (P, N, R),
                       X, Y + 200, 600, ins=3)
        xexpr = newobj("expr %d + $i1 * %g" % (P, XW / float(N)), X + 260, Y + 230, 120)
        un = newobj("unpack 0. 0 0", X, Y, 80, outs=3, outtype=["float", "int", "int"]); tf = newobj("t b f", X, Y + 120, 40, outs=2, outtype=["bang", "float"])
        ki = newobj("t i i", X + 100, Y + 30, 40, outs=2, outtype=["int", "int"]); ks = newobj("sel 1", X + 160, Y + 60, 200, outs=2, outtype=["bang", ""])
        uzi = newobj("uzi %d" % N, X, Y + 172, 50, ins=2, outs=3, outtype=["bang", "bang", "int"])
        ti = newobj("t i i", X, Y + 185, 40, outs=2, outtype=["int", "int"]); pk = newobj("pack 0 0", X, Y + 260, 60, ins=2); pre = newobj("prepend lineto", X, Y + 285, 90)
        kg = newobj("gate 1 0", X, Y + 310, 200, ins=2)
        connect(un, 2, yexpr, 2); connect(un, 1, ki, 0); connect(ki, 1, kg, 0); connect(ki, 0, ks, 0)           # first where to, then the ground, then the line
        connect(un, 0, tf, 0); connect(tf, 1, yexpr, 1); connect(tf, 0, uzi, 0); connect(uzi, 2, ti, 0)
        connect(ti, 1, yexpr, 0); connect(yexpr, 0, pk, 1); connect(ti, 0, xexpr, 0); connect(xexpr, 0, pk, 0); connect(pk, 0, pre, 0); connect(pre, 0, kg, 1)
        CURVES.update(take=un, sel=ks, gate=kg, n=0, size=(W, Hh))
    assert CURVES["size"] == (W, Hh)
    CURVES["n"] += 1; k = CURVES["n"]
    keep = newobj("zl reg", x, y + 120, 50, ins=2, outs=2); lim = newobj("qlim 20 @defer 1", x, y + 145, 100, ins=2); ap = newobj("append %d %d" % (k, is_decay), x, y + 172, 80)
    setup = message("brgb %d %d %d, clear, frgb 22 22 22, pensize 2 2, moveto %d %d"
                    % (int(hue[0] * 255), int(hue[1] * 255), int(hue[2] * 255), P, P if is_decay else Hh - P), x + 60, y + 200, 300)
    box_of(CURVES["gate"]).update(text="gate %d 0" % k, numoutlets=k, outlettype=[""] * k)
    box_of(CURVES["sel"]).update(text="sel " + " ".join(str(q + 1) for q in range(k)), numoutlets=k + 1, outlettype=["bang"] * k + [""])
    connect(n, 0, keep, 0); connect(keep, 0, lim, 0); connect(lim, 0, ap, 0); connect(ap, 0, CURVES["take"], 0)
    connect(CURVES["sel"], k - 1, setup, 0); connect(setup, 0, lcd, 0); connect(CURVES["gate"], k - 1, lcd, 0)
    curve_redraws.append(keep)                 # a bang into it draws the curve again
CURVES = {}

# ── ◀ ▶ stepper buttons next to a menu (wrap around)
SPX = [1300]
def stepper(menu_id, count, rect_prev, rect_next, now=None):
    """now: a control that always has the current place, counted from 1, for a menu that is also set without an output"""
    px_, py_ = SPX[0], 700; SPX[0] += 240
    for k, (txt, rect, expr) in enumerate((("◀", rect_prev, "expr ($i1 + %d) %% %d" % (count - (2 if now else 1), count)),
                                          ("▶", rect_next, "expr ($i1 + %d) %% %d" % (0 if now else 1, count)))):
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
        connect(now or menu_id, 0, st, 1)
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

def phase_button(name, short, bx, by):
    # measured in Live: title caps span y 11.0..22.4; live.text draws its box ~1.5 px inside its rect
    toggle(name, short, "", 0, [bx, 7.5, 18, 15.5], size=9.0, oncolor=hexc("E5483A"), ontext=hexc("FFFFFF"), offcolor=LOGO)
    label("Ø", [bx, 7.75, 18, 13], size=9.0, color=TITLE)

# ------------------------------------------------------------------ layout
H = 169
TOP, PANEL_H, HEAD_H = 3, 163, 21
K = 39            # knob box size
STEP = 41

def section(title, x, w, bar=None):
    """bar: the colour of the title bar, with dark letters on it; without one it is the dark bar with light letters"""
    panel([x, TOP, w, PANEL_H], BODY, border=2, bordercolor=BORDER, rounded=4)
    panel([x + 2, TOP + 2, w - 4, HEAD_H], bar or HEADER)
    label(title, [x + 6, TOP + 1, w - 10, HEAD_H + 2], size=15.0, color=INK if bar else TITLE, just=0)

def knob_at(x, y, name, short, mn, mx, init, caption, unitstyle, units=None, exponent=1.0, size=K, capsize=8.5, **kw):
    d = knob(name, short, mn, mx, init, [x, y, size, size + 13], unitstyle, units, exponent, **kw)   # value text ~4 px under the disc   # taller box: value text sits below the disc
    if caption: label(caption, [x - 10, y + size - 5, size + 20, 13], size=capsize)   # just under the value text
    return d

MS = "%.1f ms"
LEVEL_EXP = 0.13790          # -60..+6 dB level knob with 0 dB at the centre
# Live writes a control's automation in the control's own unit style, so a control's value has to be the real one (Hz, dB),
# not a knob position that only the text under the knob turns into it.
def level_knob(x, y, name, short, init, caption):
    knob_at(x, y, name, short, -60, 6.0206, init, caption, 98, exponent=LEVEL_EXP, saved_style=4)
PCT = None

def env_page(x, prefix, a_def, d_def, s_def, r_def, ac_def, dc_def, d_max, d_inf=False):
    """one tab of ENVELOPES: the four times and levels, and under them the curves of the attack, the decay and the release"""
    knob_at(x + 6, 52, prefix + " Attack", "Attack", 0, 2000, a_def, "ATTACK", 9, MS, 3.0)
    knob_at(x + 6 + STEP, 52, prefix + " Decay",  "Decay", 1, d_max, d_def, "DECAY", 9, MS, 3.0,
            inf_at=d_max if d_inf else None)
    knob_at(x + 6 + 2 * STEP, 52, prefix + " Sustain", "Sustain", 0, 100, s_def, "SUSTAIN", 5)
    knob_at(x + 6 + 3 * STEP, 52, prefix + " Release", "Release", 0, 5000 if prefix == "Pitch" else 10000, r_def, "RELEASE", 9, MS, 3.0)
    for k, n, v in ((0, "Attack", ac_def), (1, "Decay", dc_def), (3, "Release", dc_def)):      # under SUSTAIN: PITCH has its DEPTH there
        curve_box("%s %s Curve" % (prefix, n), n[0] + " Crv", v, [x + 10 + k * STEP, 103, 30, 22], n != "Attack", ENV_HUES[["Amp", "Filter", "Pitch", "Mod"].index(prefix)])

# background
PW = 100          # PRESET module width (the last one, after OUT)
DX = 179           # where the modules after PLAY begin, against MONO's first panel
DRIVE_W = 98         # wide enough for the longest name in its menu
OUT_X = 332 + DX + DRIVE_W
PRESET_X = OUT_X + 72
ROW1_Y, ROW2_Y = 50, 105
CAP2 = ROW2_Y + K - 5           # y of the second-row captions (same as knob captions)
NOT_IN_PRESETS = ["Preset Slot"]   # device controls, not part of the sound (fold_module adds its buttons)
BGPANEL = panel([0, 0, 100, H], BG)            # widened below, once all fold modules are known

def _restyle(bid, **kw):
    for bx_ in boxes:
        if bx_["box"]["id"] == bid:
            bx_["box"].update(kw)
def cycle_box(name, short, items, shown, init, rect, px_, py_):
    """click-to-cycle box: a hidden live.menu holds the parameter, a live.text takes the clicks, a label shows it"""
    m = menu(name, short, items, init, [0, 0, 60, 16], fontsize=8.0)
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

# While a box is parked it can't be seen or clicked. A chooser moves a set of boxes: rects(state) gives where each of them is.
SWAP_PARK = 10000
PAGED = []                                     # boxes moved by a chooser: finish_folds leaves them alone
_choosers = []
def shown(a, b=None): return [q["box"] for q in boxes[a:b] if q["box"].get("presentation")]
def chooser(sources, expr, states, start=0):
    """sources: controls whose values are $i1, $i2, ... of expr. Its result n picks states[n], a list of (box, rect) to be in
    view; every other box of these states is parked. states[start] is how the device is saved."""
    X, Y = 2600 + (len(_choosers) % 12) * 420, 3000 + (len(_choosers) // 12) * 420
    _choosers.append(sources)
    pk = newobj("pak" + " 0" * len(sources), X, Y, 80, ins=len(sources))
    ex = newobj("expr " + expr, X, Y + 25, 200, ins=len(sources), outtype=["int"])
    ch = newobj("change %d" % start, X, Y + 50, 60, outs=3, outtype=["", "int", "int"])
    dl = newobj("deferlow", X, Y + 75, 60)
    sl = newobj("sel " + " ".join(map(str, range(len(states)))), X, Y + 100, 100, outs=len(states) + 1, outtype=["bang"] * len(states) + [""])
    if len(_choosers) == 1: _choosers[0:0] = [newobj("thispatcher", X, Y + 380, 80, outs=2, outtype=["", ""])]
    tp = _choosers[0]
    for i, s in enumerate(sources): connect(s, 0, pk, i)
    connect(pk, 0, ex, 0); connect(ex, 0, ch, 0); connect(ch, 0, dl, 0); connect(dl, 0, sl, 0)
    every = {b["id"]: (b, r) for s in states for b, r in s}
    for b, r in every.values(): b.setdefault("varname", "page_" + b["id"].replace("-", "_"))
    places = []
    for s in states:
        here = {b["id"]: r for b, r in s}
        places.append([(b, list(here[i]) if i in here else [r[0] % SWAP_PARK + SWAP_PARK] + list(r[1:])) for i, (b, r) in every.items()])
    for n, pl in enumerate(places):
        cm = ['script sendbox "%s" presentation_rect %g %g %g %g' % ((b["varname"],) + tuple(q)) for b, q in pl]
        for k in range(0, len(cm), 20):
            ms = message(", ".join(cm[k:k + 20]), X + 110 + (k // 20) * 60, Y + 100 + n * 25, 50)
            connect(sl, n, ms, 0); connect(ms, 0, tp, 0)
    for b, q in places[start]: b["presentation_rect"] = q
    for i in every: PAGED.append(i)
def page_tab(longname, short, items, rect, size=9.5):
    """a tab that only chooses what is in view: kept with the set, not part of the sound"""
    NOT_IN_PRESETS.append(longname)
    t = add({"maxclass": "live.tab", "varname": longname, "num_lines_patching": 1, "num_lines_presentation": 1,
             "patching_rect": [2600 + len(NOT_IN_PRESETS) * 130, 2950, 120, 18], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 3, "outlettype": ["", "", "float"], "parameter_enable": 1, "fontname": FONT, "fontsize": size,
             "bgcolor": DARKBTN, "activebgcolor": DARKBTN, "bgoncolor": ORANGE, "activebgoncolor": ORANGE,
             "textcolor": TITLE, "textoncolor": INK, "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "rounded": 0, "spacing_x": 2,
             "saved_attribute_attributes": saved(longname, short, 2, 0, len(items) - 1, 0, 0, enum=items)})
    boxes[-1]["box"]["saved_attribute_attributes"]["valueof"]["parameter_invisible"] = 1
    connect(TRIG, 0, t, 0)
    return t
def hue_tabs(t, hues, rect):
    """every tab has a strip of its colour, and the chosen one is all in it. Gives back what sends the messages for a tab: outlet = tab"""
    n = len(hues); X, Y = 2600, 2700 + 60 * len(hues)
    for k, c in enumerate(hues):
        # measured in Live: a tab's inside ends 2.6 above its box and is 3.4 narrower, and a panel this low is drawn almost 4 high
        panel([round(rect[0] + rect[2] * k / n + 1.6, 1), rect[1] + rect[3] - 6, round(rect[2] / n - 3.4, 1), 2.5], c)
        boxes[-1]["box"].update(background=0, ignoreclick=1)
    box_of(t).update(bgoncolor=hues[0], activebgoncolor=hues[0])
    s = newobj("sel " + " ".join(map(str, range(n))), X, Y, 120, outs=n + 1, outtype=["bang"] * n + [""]); connect(t, 0, s, 0)
    for k, c in enumerate(hues):
        m = message("activebgoncolor %g %g %g 1., bgoncolor %g %g %g 1." % (tuple(c[:3]) * 2), X + 150 * k, Y + 30, 140); connect(s, k, m, 0); connect(m, 0, t, 0)
    return s
def box_of(i): return next(q["box"] for q in reversed(boxes) if q["box"]["id"] == i)
def at_home(bs): return [(b, list(b["presentation_rect"])) for b in bs]

# 1 ── OSC1 and OSC2, one tab each; the tabs are the title. OSC2 plays what OSC1 plays (shape, unison) and has only a level, a tuning above
# OSC1's, hard sync to OSC1, FM, X-MOD and AM. OSC1: wave menu, LEVEL / TUNE / VEL over SUB / PHASE, toggles along the bottom
x = 4; w = 132
O0, O1, O2 = x + 6, x + 6 + STEP, x + 6 + 2 * STEP
KEY_Y = CAP2 + 12
section("", x, w, ENV_HUES[2])
OTAB = page_tab("Osc Tab", "Osc Tab", ["OSC1", "OSC2"], [x + 5, 7, 66, 16])
_a = len(boxes)
WAVEM = menu("Wave", "Wave", WAVES, 0, [x + 6, 29, w - 42, 17], fontsize=8.5)
stepper(WAVEM, len(WAVES), [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])
level_knob(O0, ROW1_Y, "Osc Level dB", "Level", 0, "LEVEL")   # silence .. 0 dB (centre) .. +6 dB
knob_at(O1, ROW1_Y, "Tune", "Tune", -12, 12, 0, "TUNE", 97, "%.2f st", saved_style=9)      # semitones, the decimals are cents
cycle_box("Sub Wave", "SubWave", ["Square", "Sine"], ["SQR", "SINE"], 1, [O0, KEY_Y, 39, 12], 3400, 700)      # one octave down
knob_at(O2, ROW1_Y, "Velocity Sens", "Vel", 0, 100, 50, "VEL", 5)
level_knob(O0, ROW2_Y, "Sub Level dB", "Sub", -60, "SUB")
knob_at(O1, ROW2_Y, "Osc Phase", "Phase", 0, 360, 0, "PHASE", 96, "%.0f", saved_style=9)     # 0 = free running, 1 = 0 degrees, 2 = 1 degree ...
# 1-SHOT (orange = key releases are ignored: the amp envelope's decay ends each note)
toggle("Ignore Note Off", "1-Shot", "1-SHOT", 0, [O2, KEY_Y, 39, 12], size=8.0, offcolor=SLATE)
_one = at_home(shown(_a))
_f = len(boxes)
level_knob(O0, ROW1_Y, "O2 Level dB", "O2 Level", -60, "LEVEL")
knob_at(O1, ROW1_Y, "O2 Semi", "O2 Semi", -12, 12, 0, "SEMI", 9, "%.0f st", whole=True)
knob_at(O2, ROW1_Y, "O2 Cents", "O2 Cents", -100, 100, 0, "CENTS", 9, "%.0f ct")
knob_at(O0, ROW2_Y, "O2 FM", "O2 FM", 0, 100, 0, "FM", 5)                 # osc 1 moves osc 2's frequency
knob_at(O1, ROW2_Y, "O2 X-Mod", "O2 XMod", 0, 100, 0, "X-MOD", 5)         # osc 2 moves osc 1's, also with LEVEL at -inf
knob_at(O2, ROW2_Y, "O2 AM", "O2 AM", 0, 100, 0, "AM", 5)                 # osc 1 moves osc 2's level
toggle("O2 Sync", "O2 Sync", "SYNC TO OSC1", 0, [x + 6, KEY_Y, w - 12, 12], size=8.0, offcolor=SLATE)
_two = at_home(shown(_f))
chooser([OTAB], "$i1 == 0", [_two, _one], start=1)

# notes wait NOTE_DELAY ms (see the notes below). Live gets told, as the device's latency in samples, so that Delay Compensation lines POLY up
# with the other tracks: the saved patcher has it for 48 kHz, and here it is set again for the rate there is
_dx, _dy = 3700, 1200
_dsp = newobj("dspstate~", _dx, _dy + 30, 70, ins=1, outs=4, outtype=["int", "float", "int", "int"])
_lex = newobj("expr int(%d. * $f1 / 1000. + 0.5)" % NOTE_DELAY, _dx, _dy + 80, 190, outtype=["int"])
_lms = newobj("prepend latency", _dx, _dy + 105, 100); _ldf = newobj("deferlow", _dx, _dy + 130, 60); _ltp = newobj("thispatcher", _dx, _dy + 155, 80, outs=2)
connect(_dsp, 1, _lex, 0); connect(_lex, 0, _lms, 0); connect(_lms, 0, _ldf, 0); connect(_ldf, 0, _ltp, 0); connect(THIS, 0, _dsp, 0)

# 1c ── UNISON: up to 7 copies of osc 1, and as many of osc 2. PHASE is the angle from each copy to the next; DETUNE works in the Detune and
# Drift modes, RATE in Beat Sync
x = 140; w = 132
section("UNISON", x, w, ENV_HUES[0])
UNI_MODES = ["Off", "Phase Lock", "Detune", "Drift", "Beat Sync", "Octaves", "Fifths", "Harmonics"]
um = menu("Unison", "Unison", UNI_MODES, 0, [x + 6, 29, w - 42, 17], fontsize=9.0)
stepper(um, len(UNI_MODES), [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])
knob_at(x + 6,            ROW1_Y, "Unison Phase",  "Uni Phase", 0, 360, 60, "PHASE", 9, "%.0f deg")
knob_at(x + 6 + STEP,     ROW1_Y, "Unison Detune", "Uni Det", 0, 50, 12, "DETUNE", 9, "%.0f ct")
knob_at(x + 6 + 2 * STEP, ROW1_Y, "Unison Blend",  "Uni Blend", 0, 100, 100, "BLEND", 5)
label("VOICES", [x + 6, 110, 48, 13], size=8.5)
menu("Unison Voices", "Uni Voices", [str(_n) for _n in range(2, 9)], 1, [x + 6, 123, 48, 17], fontsize=9.0)
label("BEAT RATE", [x + 60, 110, 66, 13], size=8.5)
menu("Unison Rate", "Uni Rate", S.RATE_NAMES[1:17], 2, [x + 60, 123, 66, 17], fontsize=9.0)

# 1d ── PLAY: how overlapping notes are played, the voices of Poly, SPREAD (Poly: lowest note left, highest right) and GLIDE. GLIDE ALL: off =
# only notes that overlap glide, on = every note does
x = 276; w = 91
section("PLAY", x, w, ENV_HUES[3])
menu("Play Mode", "Play", ["Legato", "Retrig", "Poly"], 2, [x + 6, 29, w - 12, 17], fontsize=9.0)
knob_at(x + 5,        ROW1_Y, "Glide",  "Glide", 0, 2000, 0, "GLIDE", 9, MS, 3.0)
knob_at(x + 5 + STEP, ROW1_Y, "Spread", "Spread", 0, 100, 0, "SPREAD", 5)
label("POLY VOICES", [x + 6, 110, w - 12, 13], size=8.5)
menu("Poly Voices", "Poly", ["%d Voices" % _n for _n in range(2, S.VOICES + 1)], S.VOICES - 2, [x + 6, 123, w - 12, 17], fontsize=9.0)
toggle("Glide Mode", "Glide All", "GLIDE ALL", 0, [x + 6, KEY_Y, w - 12, 12], size=8.0, offcolor=SLATE)

# 2 ── FILTER: the multi filter, low pass, band pass or high pass. FM: osc 2 moves the cutoff, also with its LEVEL at -inf
x = 192 + DX; w = 132
C0, C1, C2 = x + 6, x + 6 + STEP, x + 6 + 2 * STEP          # same spacing as OSC
section("", x, w, ENV_HUES[1])
FTAB = page_tab("Filter Tab", "Filter Tab", ["FLT1", "FLT2"], [x + 5, 7, 58, 16])      # two equal ones; the routing below counts for both
_old = ["%s %s" % (_m, _t) for _t in ("LP", "BP", "HP") for _m in S.FILTERS] + S.ODD
FTYPES = [_old[-1]] + _old[:-1]                # None first
label("HP", [x + w - 65, 8.5, 18, 13], size=9.0, color=INK, just=0)
numbox("HP Freq", "HP", 20, 2000, 20, [x + w - 49, 7, 43, 16], "%.0f Hz", 3)      # in the title bar: a gentle high pass at the end of each voice; at 20 Hz it is off
_a = len(boxes)
FTYPEM = menu("Filter 1", "Filter", FTYPES, 1, [x + 6, 29, w - 42, 17], fontsize=9.0)
stepper(FTYPEM, len(FTYPES), [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])
# Scale snap: a click on the word CUTOFF, or on the value over it, opens a menu with the key and the scale. The voice does the snapping, after the
# LFOs, the envelopes and everything else; the device keeps the choice in two hidden controls, and shows the knob's note in place of Hz.
# A right-click on the knob itself can't open it: Live keeps that click for its own menu (automation, MIDI mapping).
_sh = (Path(__file__).resolve().parent.parent / "plugins/MONO/MonoScales.hpp").read_text()
SCALES = [(g, n, sum(1 << i for i, c in enumerate(b) if c != ".")) for g, n, b in re.findall(r'^    \{ "([^"]*)",\s*"([^"]+)",\s*(?:0|scaleBits\("([x.]{12})"\)) \},$', _sh, re.M)]
KEYS = re.findall(r'"([^"]+)"', re.search(r"kKeyNames\[12\] = \{(.*?)\}", _sh).group(1))
if len(KEYS) != 12 or len(SCALES) != _sh.count("    { \""): sys.exit("can't read the scales in MonoScales.hpp")
def hidden_menu(*a):
    m = menu(*a, [0, 0, 60, 16], fontsize=9.0)
    box_of(m)["presentation"] = 0; del box_of(m)["presentation_rect"]
    return m
# The menu had two other orders: the voice's own up to 1.3.1, and None at the end up to 1.5.1. Those controls are still there, hidden, for the sets and
# presets of those versions: 120 ms after one has set them, the menu gets that filter, and they go back to 0, which is Para LP in both, as in a new device
def old_menu(name, short, items, expr, X):
    m = hidden_menu(name, short, items, 0); box_of(m)["saved_attribute_attributes"]["valueof"]["parameter_invisible"] = 1
    s = newobj("sel 0", X, 3000, 50, ins=2, outs=2, outtype=["bang", ""]); x = message("stop", X + 100, 3030, 40); t = newobj("t b i", X, 3030, 40, outs=2, outtype=["bang", "int"]); d = newobj("delay 120", X, 3060, 60, ins=2, outtype=["bang"])
    u = newobj("t b b", X, 3090, 40, outs=2, outtype=["bang", "bang"]); i = newobj("i 0", X + 100, 3090, 40, ins=2, outtype=["int"]); z = message("0", X, 3120, 30); e = newobj(expr, X + 100, 3120, 300, outtype=["int"])
    connect(m, 0, s, 0); connect(s, 0, x, 0); connect(x, 0, d, 0); connect(s, 1, t, 0); connect(t, 1, i, 1); connect(t, 0, d, 0); connect(d, 0, u, 0)
    connect(u, 1, i, 0); connect(i, 0, e, 0); connect(e, 0, FTYPEM, 0); connect(u, 0, z, 0); connect(z, 0, m, 0)
    return m
FTOLD = old_menu("Filter Type", "Old Filter", ["%s %s" % (_m, _t) for _m in S.FILTERS for _t in ("LP", "BP", "HP")] + S.ODD, "expr ($i1 < 15) * (($i1 % 3) * 5 + $i1 / 3 + 1) + ($i1 > 14) * ($i1 < 23) * ($i1 + 1)", 6400)
old_menu("Filter", "Old Filter 2", _old, "expr ($i1 < 23) * ($i1 + 1)", 6900)
# 1.1.0 had the model in a menu of its own, hidden too: 50 ms after a set or preset has set it, the one above gets the filter of that model
_h = hidden_menu("Filter Model", "Old Model", S.FILTERS, 0); box_of(_h)["saved_attribute_attributes"]["valueof"]["parameter_invisible"] = 1
_s = newobj("sel 0", 6000, 3000, 50, ins=2, outs=2, outtype=["bang", ""]); _t = newobj("t b i", 6000, 3030, 40, outs=2, outtype=["bang", "int"]); _d = newobj("delay 50", 6000, 3060, 60, ins=2, outtype=["bang"])
_u = newobj("t b b", 6000, 3090, 40, outs=2, outtype=["bang", "bang"]); _i = newobj("i 0", 6100, 3090, 40, ins=2, outtype=["int"]); _e = newobj("expr $i1 * 3 + $i2 % 3", 6100, 3120, 140, ins=2, outtype=["int"]); _z = message("0", 6000, 3120, 30)
connect(_h, 0, _s, 0); connect(_s, 1, _t, 0); connect(_t, 1, _i, 1); connect(_t, 0, _d, 0); connect(_d, 0, _u, 0); connect(FTOLD, 0, _e, 1)
connect(_u, 1, _i, 0); connect(_i, 0, _e, 0); connect(_e, 0, FTOLD, 0); connect(_u, 0, _z, 0); connect(_z, 0, _h, 0)
SCALEKEY = hidden_menu("Scale Key", "Scale Key", KEYS, 0)
SCALESEL = [hidden_menu("F%d Scale" % _k, "F%d Scale" % _k, [n for _, n, _ in SCALES], 0) for _k in (1, 2)]
def scale_menu(f, dial, caption):
    """dial: the cutoff's knob; its value and its caption are the place to click. A umenu can't look like a caption (it is at least 18 high, and cuts
    its text to make room for the arrow), so it is hidden behind a plate in the module's grey, which lets clicks through, with the two texts on it"""
    rx, ry = box_of(dial)["presentation_rect"][0], ROW1_Y
    rect = [rx - 2, ry + 28, K + 4, 19]
    X, Y = 7000 + f * 900, 3000
    def o(text, dx, dy, w=110, ins=1, outs=1, outtype=None): return newobj(text, X + dx, Y + dy, w, ins=ins, outs=outs, outtype=outtype)
    # the lines of the menu: its title, off, the keys, and the scales in their groups. Titles can't be chosen
    rows, titles, heads, at = ["CUTOFF", SCALES[0][1], "KEY"] + KEYS, [2], [], None
    first = len(rows)
    for k, (g, n, _) in enumerate(SCALES[1:], 1):
        if g != at: titles.append(len(rows)); heads.append((len(rows), k)); rows.append(g); at = g
        rows.append(n)
    its = []
    for q in rows: its += ([","] if its else []) + q.split(" ")
    check_list("scales", len(rows), 8.0, rect[1], umenu=True)
    m = add({"maxclass": "umenu", "patching_rect": [X, Y, 120, 22], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 3, "outlettype": ["int", "", ""], "parameter_enable": 0, "items": its,
             "fontname": FONT, "fontsize": 8.0, "bgcolor": BODY, "bgfillcolor_type": "color", "bgfillcolor_color": BODY,
             "textcolor": INK, "color": INK, "elementcolor": BODY, "arrow": 1, "rounded": 0, "pattrmode": 0, "textjustification": 1})
    plate = panel([rect[0] - 1, rect[1] - 0.5, rect[2] + 2, rect[3] + 2], BODY); box_of(plate)["background"] = 0
    val = box_of(dial).pop("value_label"); at_ = next(k for k, q in enumerate(boxes) if q["box"]["id"] == val); boxes.append(boxes.pop(at_))      # in front of the plate
    label(caption, [rx - 10, ry + K - 5, K + 20, 13], size=8.5)
    en = message(", ".join("enableitem %d 0" % q for q in titles), X + 130, Y, 200); connect(THIS, 0, en, 0); connect(en, 0, m, 0)
    # chosen: a key or a scale; then the title again
    t = o("t b i", 0, 30, 40, outs=2, outtype=["bang", "int"]); s0 = message("set 0", X + 60, Y + 55, 50)
    sp = o("split 3 14", 0, 80, 70, ins=3, outs=2, outtype=["int", "int"]); kx = o("- 3", 0, 105, 40, ins=2, outtype=["int"])
    sx = o("expr ($i1 >= %d) * ($i1 - %d%s)" % (first, first - 1, "".join(" - ($i1 >= %d)" % h for h, _ in heads)), 60, 105, 300, outtype=["int"])
    connect(m, 0, t, 0); connect(t, 1, sp, 0); connect(t, 0, s0, 0); connect(s0, 0, m, 0)
    connect(sp, 0, kx, 0); connect(kx, 0, SCALEKEY, 0); connect(sp, 1, sx, 0); connect(sx, 0, SCALESEL[f], 0)
    # check marks at both
    pk = o("pak 0 0", 0, 140, 60, ins=2); tl = o("t l l b", 0, 165, 60, outs=3, outtype=["", "", "bang"]); cl = message("clearchecks", X + 180, Y + 190, 80)
    ck = o("expr $i2 + 3", 90, 190, 80, outtype=["int"])
    cs = o("expr ($i1 == 0) + ($i1 > 0) * ($i1 + %d%s)" % (first - 1, "".join(" + ($i1 >= %d)" % k for _, k in heads)), 0, 215, 300, outtype=["int"])
    connect(SCALESEL[f], 0, pk, 0); connect(SCALEKEY, 0, pk, 1); connect(pk, 0, tl, 0); connect(tl, 2, cl, 0); connect(cl, 0, m, 0)
    for q, e, dx in ((1, ck, 90), (0, cs, 0)):
        c1 = message("checkitem $1 1", X + dx, Y + 240, 85); connect(tl, q, e, 0); connect(e, 0, c1, 0); connect(c1, 0, m, 0)
def scale_note(f):
    """for the knob's label: Hz while there is no scale, else the name of the note the voice takes, with Live's octaves (C3 = 60)"""
    def snap(src):
        X, Y = 7450 + f * 900, 3000
        def o(text, dy, dx=0, w=110, ins=1, outs=1, outtype=None): return newobj(text, X + dx, Y + dy, w, ins=ins, outs=outs, outtype=outtype)
        # the scale's notes as bits, turned to the key
        n1 = o("+ 1", 0, w=40, ins=2, outtype=["int"]); nt = o("t b i", 25, w=40, outs=2, outtype=["bang", "int"]); ms = message(" ".join(str(b) for _, _, b in SCALES), X, Y + 50, 200)
        nh = o("zl nth 1", 75, w=60, ins=2, outs=2); mk = o("pak 0 0", 100, w=60, ins=2)
        rot = o("expr (($i1 << $i2) | ($i1 >> (12 - $i2))) & 4095", 125, w=240, outtype=["int"])
        connect(TAKES["F%d Scale" % (f + 1)], 0, n1, 0); connect(n1, 0, nt, 0); connect(nt, 1, nh, 1); connect(nt, 0, ms, 0); connect(ms, 0, nh, 0)
        _p = o("prepend snapmask" + ("_2" if f else ""), 125, 250, 110); connect(rot, 0, _p, 0); connect(_p, 0, SEND, 0); connect(nh, 0, mk, 0); connect(TAKES["Scale Key"], 0, mk, 1); connect(mk, 0, rot, 0)
        # Hz and bits: to the label's own patch, or to the note
        pk = o("pak 0. 0", 155, w=60, ins=2); tl = o("t l l", 180, w=40, outs=2); gx = o("expr 1 + ($i2 > 0)", 205, 60, 100, outtype=["int"]); g = o("gate 2 1", 230, w=60, ins=2, outs=2)
        hz = o("expr $f1 + 0 * $i2", 255, w=110)
        connect(src, 0, pk, 0); connect(rot, 0, pk, 1); connect(pk, 0, tl, 0); connect(tl, 1, gx, 0); connect(gx, 0, g, 0); connect(tl, 0, g, 1); connect(g, 0, hz, 0)
        # the MIDI note + 24 (never below 0), the bits from its lower neighbour on, and how far the scale's next notes are, down and up
        q = o("expr 93. + 12. * log(max($f1\\, 1.) / 440.) / log(2.)", 255, 120, 240); qt = o("t f f f", 280, 120, 60, outs=3, outtype=["float"] * 3); qi = o("i", 280, 260, 40, ins=2, outtype=["int"])
        bt = o("t l l", 255, 380, 40, outs=2); bi = o("expr $i2", 280, 380, 60, outtype=["int"])
        sh = o("expr ($i2 * 4097) >> ($i1 % 12)", 330, 120, 180, ins=2, outtype=["int"])
        dn = o("expr " + " + ".join("(($i1 & %d) == 0)" % (((1 << (k + 1)) - 1) << (12 - k)) for k in range(11)), 360, 300, 300, outtype=["int"])
        up = o("expr 1 + " + " + ".join("(($i1 & %d) == 0)" % (((1 << (k + 1)) - 1) << 1) for k in range(11)), 390, 300, 300, outtype=["int"])
        nr = o("expr int($f1) + (($f1 - int($f1) + $i2) >= ($i3 - $f1 + int($f1))) * ($i3 + $i2) - $i2", 420, 120, 380, ins=3, outtype=["int"])
        connect(g, 1, bt, 0); connect(bt, 1, bi, 0); connect(bi, 0, sh, 1); connect(bt, 0, q, 0); connect(q, 0, qt, 0)
        connect(qt, 1, qi, 0); connect(qi, 0, sh, 0); connect(sh, 0, dn, 0); connect(sh, 0, up, 0); connect(dn, 0, nr, 1); connect(up, 0, nr, 2); connect(qt, 0, nr, 0)
        ot = o("t i i i", 450, 120, 60, outs=3, outtype=["int"] * 3); oc = o("expr $i1 / 12 - 4", 475, 200, 100, outtype=["int"]); pc = o("expr $i1 % 12 + 1", 475, 120, 80, outtype=["int"])
        pt = o("t b i", 500, 120, 40, outs=2, outtype=["bang", "int"]); nm = message(" ".join(KEYS), X + 120, Y + 525, 200); nn = o("zl nth 1", 550, 120, 60, ins=2, outs=2)
        sf = o("sprintf set %s%d", 575, 120, 110, ins=2)
        connect(nr, 0, ot, 0); connect(ot, 1, oc, 0); connect(oc, 0, sf, 1); connect(ot, 0, pc, 0); connect(pc, 0, pt, 0); connect(pt, 1, nn, 1); connect(pt, 0, nm, 0); connect(nm, 0, nn, 0); connect(nn, 0, sf, 0)
        return hz, sf
    return snap
def filter_knobs(f, names):
    _cd = knob_at(C0, ROW1_Y, names[0], ("Cutoff", "F2 Cutoff")[f], 20, 20000, 1000, None, 3, exponent=4.0, snap=scale_note(f))
    scale_menu(f, _cd, "CUTOFF")
    for _n, _short, _x, _y, _hi, _init, _cap, _unit in ((names[1], "Res", C1, ROW1_Y, 100, 20, "RES", 5), (names[2], "Flt FM", C2, ROW1_Y, 100, 0, "FM", 5), (names[3], "Env", C0, ROW2_Y, 96, 24, "ENV", 7),
                                                       (names[4], "Vel", C1, ROW2_Y, 100, 0, "VEL", 5), (names[5], "KeyTrk", C2, ROW2_Y, 100, 0, "KEYTRK", 5)):
        knob_at(_x, _y, _n, ("", "F2 ")[f] + _short, 0, _hi, _init, _cap, _unit)
filter_knobs(0, ["Cutoff Hz", "Resonance", "Filter FM", "Filter Env Amount", "Filter Velocity", "Filter Key Track"])
_one = at_home(shown(_a)); _f = len(boxes)
FTYPEM2 = menu("Filter 2", "Filter 2", FTYPES, 0, [x + 6, 29, w - 42, 17], fontsize=9.0)
stepper(FTYPEM2, len(FTYPES), [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])
filter_knobs(1, ["F2 Cutoff Hz", "F2 Resonance", "F2 FM", "F2 Env Amount", "F2 Velocity", "F2 Key Track"])
_two = at_home(shown(_f))
chooser([FTAB], "$i1 == 0", [_two, _one], start=1)
cycle_box("Filter Routing", "FltRoute", ["Series", "Parallel"], ["SERIES", "PARALLEL"], 0, [x + (w - 60) / 2.0, KEY_Y, 60, 12], 3900, 700)

# 3 ── DRIVE (own module): knob on top, type and position menus below
section("PRESET", PRESET_X, PW)                 # what is in it comes further down, with the preset code
x = 328 + DX; w = DRIVE_W
section("DRIVE", x, w, ENV_HUES[0])
dt = menu("Drive Type", "DrvType", ["Tanh", "Diode", "Tube", "Tape", "Fuzz", "Scream", "Trafo", "Hard", "Fold", "Rect", "Decapitator"], 0, [x + 6, 29, w - 42, 17], fontsize=9.0)
stepper(dt, 11, [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])
knob_at(x + (w - K) / 2.0, ROW1_Y, "Drive", "Drive", 0, 36, 0, "DRIVE", 4)
knob_at(x + (w - K) / 2.0, ROW2_Y, "Drive Tone", "Tone", -100, 100, 0, "TONE", 5)   # darker .. flat (centre) .. brighter
cycle_box("Drive Position", "DrvPos", ["Pre Flt", "Post Flt"], ["PRE FLT", "POST FLT"], 1, [x + (w - 52) / 2.0, KEY_Y, 52, 12], 2900, 700)

# 5 ── OUT module: VOL over REMOVE MUD, phase in the header
x = OUT_X; w = 68
OK_ = x + (w - K) / 2.0
section("OUT", x, w, ENV_HUES[2])
knob_at(OK_, ROW1_Y, "Output", "Vol", -24, 12, 0, "VOL", 4)
phase_button("Output Phase", "OPhase", x + 45, 9.5)
knob_at(OK_, ROW2_Y, "Bell Gain", "Mud", -24, 0, 0, "MUD", 4)        # a cut around 300 Hz

# ── fold modules: panels to the right of OUT that a button at the bottom of PRESET opens and closes (ENV, MOD, ...).
# Any combination can be open; the open ones sit side by side in the order they are created here. The device gets
# wider by live.thisdevice's setwidth, and each panel's boxes are moved by thispatcher ("script sendbox NAME
# presentation_rect x y w h"). A closed panel is parked far to the right, so it can't be seen or clicked.
#   x = fold_module("MOD", "Mod Matrix Open", "Mod Open", width)   # creates the button; draw the panel at x, width wide
#   ... section(), knob_at(), add() ...
#   end_module()
# Everything with a presentation_rect that is created in between belongs to the panel.
COLLAPSED_W = PRESET_X + PW + 4
FOLD_GAP = 4                    # beige gap to the right of each panel
FOLD_PARK = 6000                # how far right a closed panel is parked
folds = []                      # dicts: button id, x (as drawn), w (with the gap), first / last index in boxes
def fold_module(text, longname, shortname, width):
    k = len(folds)
    bw, bh = 28, 16                     # room for three buttons
    bx, by = PRESET_X + 6 + k * 30, 147
    b = add({"maxclass": "live.text", "varname": longname, "mode": 1, "text": text, "texton": text,
             "patching_rect": [20 + k * 160, 700, 30, 40], "presentation": 1, "presentation_rect": [bx, by, bw, bh],
             "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""], "parameter_enable": 1,
             "fontname": FONT, "fontsize": 9.5,
             "bgcolor": SLATE, "activebgcolor": SLATE, "bgoncolor": ORANGE, "activebgoncolor": ORANGE,   # orange = open, as every button that is on
             "textcolor": INK, "textoffcolor": INK, "activetextcolor": INK, "activetextoncolor": INK,
             "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "rounded": 0,
             "saved_attribute_attributes": {"valueof": {"parameter_longname": longname, "parameter_shortname": shortname,
                 "parameter_type": 2, "parameter_mmin": 0, "parameter_mmax": 1, "parameter_enum": ["closed", "open"],
                 "parameter_initial": [0], "parameter_initial_enable": 1, "parameter_invisible": 1}}})   # closed by default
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

# 4 ── ENVELOPES (amp / filter / pitch / mod), one tab each
w = 176
x = fold_module("ENV", "Envelopes Open", "Env Open", w)
section("ENVELOPES", x, w)
NOT_IN_PRESETS.append("Envelope Tab")
ETAB = add({"maxclass": "live.tab", "varname": "Envelope Tab", "num_lines_patching": 1, "num_lines_presentation": 1,
            "patching_rect": [7600, 40, 120, 18], "presentation": 1, "presentation_rect": [x + 6, 29, w - 12, 19],
            "numinlets": 1, "numoutlets": 3, "outlettype": ["", "", "float"], "parameter_enable": 1, "fontname": FONT, "fontsize": 9.5,
            "bgcolor": DARKBTN, "activebgcolor": DARKBTN, "bgoncolor": ORANGE, "activebgoncolor": ORANGE,
            "textcolor": TITLE, "textoncolor": INK, "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "rounded": 0, "spacing_x": 2,
            "saved_attribute_attributes": saved("Envelope Tab", "Env Tab", 2, 0, 3, 0, 0, enum=["AMP", "FILTER", "PITCH", "MOD"])})
boxes[-1]["box"]["saved_attribute_attributes"]["valueof"]["parameter_invisible"] = 1
connect(TRIG, 0, ETAB, 0)
hue_tabs(ETAB, ENV_HUES, [x + 6, 29, w - 12, 19])
_first, _redraw = [len(boxes)], [0]
env_page(x, "Amp", 1, 2000, 100, 200, 0, 50, 10000, d_inf=True)   # decay 10 s = inf (holds)
_first.append(len(boxes)); _redraw.append(len(curve_redraws))
env_page(x, "Filter", 1, 400, 0, 200, 0, 50, 10000)
_first.append(len(boxes)); _redraw.append(len(curve_redraws))
env_page(x, "Pitch", 0, 60, 0, 60, 0, 60, 5000)
knob_at(x + 6 + 2 * STEP, ROW2_Y, "Pitch Env Depth", "Depth", -48, 48, 0, "DEPTH", 7)
_first.append(len(boxes)); _redraw.append(len(curve_redraws))
# MOD: an envelope for any destination, here and (as the source Mod Env) in the rows of the mod matrix
env_page(x, "Mod", 1, 500, 0, 200, 0, 50, 10000)
label("TO", [x + 6, 146, 20, 13], size=8.5, just=0)                                           # the row below the curves: where to, and how much
menu("Mod Env To", "MEnv Dst", S.DEST_NAMES, 0, [x + 26, 145, 98, 16], fontsize=9.0)
box_of(numbox("Mod Env Amount", "MEnv Amt", -100, 100, 50, [x + 6 + 3 * STEP, 145, 41, 16], None)[0]).update(HUE_BOX(ENV_HUES[3]))
_first.append(len(boxes)); _redraw.append(len(curve_redraws))
# The tab in view is where it is drawn while the module is open (the first one, so always in the same place); the other tabs,
# and all of them while it is closed, are parked far to the right.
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
for _bs in _pages:
    for _b in _bs: _b["presentation_rect"] = [_b["presentation_rect"][0] + FOLD_PARK] + list(_b["presentation_rect"][1:])
end_module()

def action_menu(title, items, rect, stays=False):
    """a menu of things to do: item 0 is its title, and it shows the title again after each choice (stays: it does not). Returns the box
    whose outlets 0, 1, ... bang for items[0], items[1], ..., and the menu"""
    its = []
    for i in [title] + items: its += ([","] if its else []) + i.split(" ")
    X = 9000
    check_list(title, len(items) + 1, 9.0, rect[1], umenu=True)
    m = add({"maxclass": "umenu", "patching_rect": [X, 100, 120, 22], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 3, "outlettype": ["int", "", ""], "parameter_enable": 0, "items": its,
             "fontname": FONT, "fontsize": 9.0, "bgcolor": ORANGE, "bgfillcolor_type": "color", "bgfillcolor_color": ORANGE,
             "textcolor": INK, "color": INK, "elementcolor": ORANGE, "arrow": 1, "rounded": 0, "pattrmode": 0})
    t = newobj("t b i", X, 130, 40, outs=2, outtype=["bang", "int"])
    s0 = message("set 0", X + 60, 155, 50)
    sel = newobj("sel " + " ".join(str(i + 1) for i in range(len(items))), X, 185, 400, outs=len(items) + 1, outtype=["bang"] * len(items) + [""])
    connect(m, 0, t, 0); connect(t, 1, sel, 0); stays or connect(t, 0, s0, 0); connect(s0, 0, m, 0)
    return sel, X, m

# 5 ── LFO 1..8, one tab each: a drawn shape, its settings, and an amount for the one knob it moves. They run in the voices; the device only
# writes what is edited into the buffer~, never the modulation.
# The editor is Max's [function], one for all eight: it shows the LFO of the tab. A point is one whole number (S.pack): 0 = no point,
# else 1 + (x in 1/768 of the width) * 2121 + (y in %) * 21 + (curve in tenths) + 10.
# Each LFO's 32 points are one list. It is kept with the set by a pattr, and with the presets beside the LFO's other values.
LFOS, LFO_POINTS, LFO_POINT_MAX = S.LFOS, S.LFO_POINTS, 1631049
LFO_RATES = S.RATE_NAMES
LFO_MODES = ["Sync", "Retrig", "Envelope"]
EDGE = 1 / 48.0                                # the smallest step in x, in 16ths: an edge is that wide
def lfo_shape(points):
    """points: (x 0..16, y 0..1, curve -1..1)"""
    q = [(int(p[0] * 48 + .5), int(p[1] * 100 + .5), int(round((p[2] if len(p) > 2 else 0) * 10))) for p in points]
    assert len(q) <= LFO_POINTS and all(a[0] < b[0] for a, b in zip(q, q[1:])) and q[-1][0] <= 768, points
    return [1 + a * 2121 + b * 21 + c + 10 for a, b, c in q] + [0] * (LFO_POINTS - len(q))
def hits(times, heights=None, curve=-0.4, end=16):
    """a decay from every hit to the next one"""
    pts = [] if times[0] == 0 else [(0, 0), (times[0] - EDGE, 0)]
    for i, t in enumerate(times):
        nxt = times[i + 1] if i + 1 < len(times) else end
        pts += [(t, heights[i] if heights else 1), (nxt - EDGE, 0, curve)]
    return pts
def gates(spans):
    pts = [(0, 0), (spans[0][0] - EDGE, 0)] if spans[0][0] else []
    for i, (a, b) in enumerate(spans):
        nxt = spans[i + 1][0] if i + 1 < len(spans) else 16
        pts += [(a, 1), (b - EDGE, 1), (b, 0)] + ([(nxt - EDGE, 0)] if nxt > b + .05 else [])
    return pts
def rises(times, curve=-0.3):
    pts = []
    for i, t in enumerate(times):
        pts += [(t, 0), ((times[i + 1] if i + 1 < len(times) else 16) - EDGE, 1, curve)]
    return pts
def steps(heights):
    n = 16.0 / len(heights)
    return [q for k, h in enumerate(heights) for q in ((n * k, h), (n * (k + 1) - EDGE, h))]
LFO_PRESETS = [
    # rhythms, written for a cycle of one bar
    ("4 on the Floor", hits([0, 4, 8, 12])),
    ("Offbeats", hits([2, 6, 10, 14])),
    ("Backbeat", hits([4, 12])),
    ("8ths", hits(range(0, 16, 2))),
    ("8ths Accent", hits(range(0, 16, 2), [1, .5, .75, .5] * 2)),
    ("16ths", hits(range(16))),
    ("16ths Accent", hits(range(16), [1, .4, .7, .4] * 4)),
    ("Dotted 8ths", hits([0, 3, 6, 9, 12, 15])),
    ("Triplets", hits([16 / 6 * k for k in range(6)])),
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
    ("Gate 8ths", gates([(k, k + 1) for k in range(0, 16, 2)])),
    ("Gate 3-3-2", gates([(0, 4), (6, 10), (12, 15)])),
    ("Trance Gate", gates([(0, 1), (2, 3), (3.5, 5), (6, 7), (8, 9), (11, 13), (14, 15)])),
    ("Wobble 8-8-16", [(0, 0), (2, 1), (4, 0), (6, 1), (8, 0), (9, 1), (10, 0), (11, 1), (12, 0), (13, 1), (14, 0), (15, 1), (16, 0)]),
    ("Stairs Up", steps([.25, .5, .75, 1])),
    ("Stairs Down", steps([1, .75, .5, .25])),
    ("Random Steps", steps([.62, .15, .9, .4, .72, .05, .55, 1, .3, .8, .2, .48, .95, .1, .68, .35])),
    # plain shapes
    ("Sine", [(k, .5 - .5 * math.cos(math.pi * k / 8)) for k in range(17)]),
    ("Triangle", [(0, 0), (8, 1), (16, 0)]),
    ("Saw Up", [(0, 0), (16, 1)]),
    ("Saw Down", [(0, 1), (16, 0)]),
    ("Square", [(0, 1), (8 - EDGE, 1), (8, 0), (16 - EDGE, 0)]),
    ("Swell", [(0, 0), (12, 1, .5), (16, 0, -.4)]),
    ("Pluck", [(0, 1), (16, 0, -.6)]),
]
LFO_DEFAULT = lfo_shape([(0, 0), (8, 1), (16, 0)])        

w = 245                                        # two thirds of MONO's, so the settings have two rows
x = fold_module("LFO", "LFOs Open", "LFO Open", w)
section("LFO", x, w)
EW, EH, EY = 233, 56, 87                       # the editor, and the y of the buttons below it
LTAB = page_tab("LFO Tab", "LFO Tab", [str(_k + 1) for _k in range(LFOS)], [x + 44, 7, EW - 38, 18])
LHUE = hue_tabs(LTAB, LFO_HUES, [x + 44, 7, EW - 38, 18])
panel([x + 5, 27, EW + 2, EH + 2], BORDER)
LFN = add({"maxclass": "function", "varname": "LFO Editor", "patching_rect": [12000, 1300, 250, 60], "presentation": 1,
           "presentation_rect": [x + 6, 28, EW, EH], "hint": "Click: add a point. Shift-click: delete it. Alt-drag: curve", "numinlets": 1, "numoutlets": 4, "outlettype": ["float", "", "", "bang"],
           "parameter_enable": 0, "domain": 16.0, "range": [0.0, 1.0], "mode": 1, "classic_curve": 1, "clicksustain": 0, "autosustain": 0,
           "legend": 1, "grid": 3, "gridstep_x": 1.0, "gridstep_y": 0.25, "snap2grid": 0, "pointsize": 4.0, "linethickness": 1.5,
           "fontname": FONT, "fontsize": 8.0, "bgcolor": DARKBTN, "gridcolor": hexc("5A5A58"), "linecolor": LFO_HUES[0], "textcolor": TITLE})
for _k, _c in enumerate(LFO_HUES):
    _m = message("linecolor %g %g %g 1." % tuple(_c[:3]), 12300 + _k * 130, 1300, 120); connect(LHUE, _k, _m, 0); connect(_m, 0, LFN, 0)
LSEL, LSX, LMENU = action_menu("SHAPES", [q for q, _ in LFO_PRESETS], [x + 6, EY, 78, 16], stays=True)
# GRID: the lines in the editor, and what SNAP pulls the points to
NOT_IN_PRESETS += ["LFO Grid", "LFO Snap"]
LFO_GRIDS = [4, 6, 8, 12, 16, 24, 32]
LROT = [x + 121, x + 138]                      # the arrows that turn the shape: see below
LGRID = add({"maxclass": "live.menu", "varname": "LFO Grid", "patching_rect": [12000, 40, 60, 15], "presentation": 1,
             "presentation_rect": [x + 157, EY, 46, 16], "numinlets": 1, "numoutlets": 3, "outlettype": ["", "", "float"], "parameter_enable": 1,
             "fontname": FONT, "fontsize": 9.0, "bgcolor": SLATE, "activebgcolor": SLATE, "bgfillcolor_type": "color", "bgfillcolor_color": SLATE,
             "textcolor": INK, "activetextcolor": INK, "tricolor": INK, "arrowcolor": INK, "bordercolor": BORDER, "focusbordercolor": NOFOCUS,
             "saved_attribute_attributes": saved("LFO Grid", "Grid", 2, 0, len(LFO_GRIDS) - 1, LFO_GRIDS.index(16), 0, enum=["Grid %d" % _g for _g in LFO_GRIDS])})
boxes[-1]["box"]["saved_attribute_attributes"]["valueof"]["parameter_invisible"] = 1
LSNAP = add({"maxclass": "live.text", "varname": "LFO Snap", "mode": 1, "text": "SNAP", "texton": "SNAP",
             "patching_rect": [12100, 40, 40, 18], "presentation": 1, "presentation_rect": [x + 205, EY, 34, 16],
             "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""], "parameter_enable": 1, "fontname": FONT, "fontsize": 8.5,
             "bgcolor": SLATE, "activebgcolor": SLATE, "bgoncolor": ORANGE, "activebgoncolor": ORANGE,
             "textcolor": INK, "textoffcolor": INK, "activetextcolor": INK, "activetextoncolor": INK,
             "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "rounded": 0,
             "saved_attribute_attributes": saved("LFO Snap", "Snap", 2, 0, 1, 1, 0, enum=["off", "on"])})
boxes[-1]["box"]["saved_attribute_attributes"]["valueof"]["parameter_invisible"] = 1
connect(TRIG, 0, LGRID, 0)
_gs = newobj("sel " + " ".join(map(str, range(len(LFO_GRIDS)))), 12000, 70, 100, outs=len(LFO_GRIDS) + 1, outtype=["bang"] * len(LFO_GRIDS) + [""])
connect(LGRID, 0, _gs, 0)
for _k, _g in enumerate(LFO_GRIDS):
    _m = message("gridstep_x %.6f" % (16.0 / _g), 12000 + _k * 90, 100, 85)
    connect(_gs, _k, _m, 0); connect(_m, 0, LFN, 0)
_sv = newobj("expr $i1 * 3", 12700, 70, 80, outtype=["int"])      # 3 = both directions
SNAPI = newobj("i 3", 12700, 100, 40, ins=2, outtype=["int"])
_sp = newobj("prepend snap2grid", 12700, 130, 110)
connect(LSNAP, 0, _sv, 0); connect(_sv, 0, SNAPI, 0); connect(SNAPI, 0, _sp, 0); connect(_sp, 0, LFN, 0)

# captions of the settings: the same for all tabs
_SX = []                                       # the place of each
for _y, _set in ((104, (("RATE", 52), ("MODE", 58), ("TO", 72), ("DEPTH", 45))), (133, (("DELAY", 56), ("RISE", 56), ("SMOOTH", 56), ("", 59)))):       # the last one is BIPOLAR
    _q = x + 6
    for _t, _w in _set:
        if _t: label(_t, [_q - 4, _y, _w + 8, 12], size=8.0)
        _SX.append([_q, _y + 12, _w, 16]); _q += _w + 2

# ---- the shared editor
LX, LY = 12000, 1400
LCUR = newobj("+ 1", LX, LY, 40, ins=2, outtype=["int"])                 # the tab, 1..8
EOUT = newobj("gate 8 1", LX, LY + 330, 120, ins=2, outs=8)               # a drawn shape or a preset -> the points of that LFO
connect(LTAB, 0, LCUR, 0); connect(LCUR, 0, EOUT, 0)
# mouse edit -> points. [function] bangs its last outlet when the mouse is done; "dump" makes it list its points.
EG = newobj("gate 1 1", LX, LY + 80, 60, ins=2)                  # closed while the points are drawn from here
ET = newobj("t b b b b b", LX, LY + 110, 90, outs=5, outtype=["bang"] * 5)
DSHUT = message("0", LX + 300, LY + 110, 30); DOPEN = message("1", LX + 340, LY + 110, 30)
EDUMP = message("dump", LX + 100, LY + 140, 50)
EPAD = message(" ".join(["0"] * LFO_POINTS), LX + 160, LY + 140, 130)
EPT = newobj("expr 1 + min(768\\, int($f1 * 48. + 0.5)) * 2121 + int($f2 * 100. + 0.5) * 21 + int($f3 * 10. + 10.5)", LX, LY + 180, 480, ins=3, outtype=["int"])
EGRP = newobj("zl group 128", LX, LY + 240, 80, ins=2, outs=2)
ECUT = newobj("zl slice %d" % LFO_POINTS, LX, LY + 280, 80, ins=2, outs=2)
connect(LFN, 3, EG, 1); connect(EG, 0, ET, 0)
connect(ET, 4, DSHUT, 0); connect(ET, 3, EDUMP, 0); connect(EDUMP, 0, LFN, 0)
connect(LFN, 2, EPT, 0); connect(EPT, 0, EGRP, 0)
connect(ET, 2, EPAD, 0); connect(EPAD, 0, EGRP, 0)
connect(ET, 1, EGRP, 0); connect(EGRP, 0, ECUT, 0); connect(ECUT, 0, EOUT, 1)
connect(ET, 0, DOPEN, 0)
# points -> drawing, at most every 30 ms, on the main thread; not for an edit made in the editor
DG = newobj("gate 1 1", LX + 500, LY + 80, 60, ins=2)
connect(DSHUT, 0, DG, 0); connect(DOPEN, 0, DG, 0)
DTL = newobj("t b l", LX + 500, LY + 95, 50, outs=2, outtype=["bang", ""])
DREG = newobj("zl reg", LX + 500, LY + 200, 60, ins=2, outs=2)
DQ = newobj("qlim 30 @defer 1", LX + 500, LY + 120, 100, ins=2)
DT = newobj("t b b b b", LX + 500, LY + 145, 80, outs=4, outtype=["bang"] * 4)
DEOFF = message("0", LX + 600, LY + 170, 30); DEON = message("1", LX + 640, LY + 170, 30)
DCLR = message("snap2grid 0, clear, setdomain 16., setrange 0. 1.", LX + 680, LY + 170, 240)
DIT = newobj("zl iter 1", LX + 500, LY + 260, 70, ins=2, outs=2)
DSP = newobj("split 1 %d" % LFO_POINT_MAX, LX + 500, LY + 290, 110, ins=3, outs=2, outtype=["int", "int"])
D3 = newobj("t i i i", LX + 500, LY + 320, 60, outs=3, outtype=["int"] * 3)
DX_ = newobj("expr int(($i1 - 1) / 2121) / 48.", LX + 500, LY + 350, 170)
DY_ = newobj("expr (int(($i1 - 1) / 21) % 101) * 0.01", LX + 680, LY + 350, 190)
DC_ = newobj("expr (($i1 - 1) % 21 - 10) * 0.1", LX + 680, LY + 375, 170)
DP3 = newobj("pack 0. 0. 0.", LX + 500, LY + 400, 80, ins=3)
DXYC = newobj("prepend xyc", LX + 500, LY + 430, 80)
connect(DG, 0, DTL, 0); connect(DTL, 1, DREG, 1); connect(DTL, 0, DQ, 0); connect(DQ, 0, DT, 0)
connect(DT, 3, DEOFF, 0); connect(DEOFF, 0, EG, 0)
connect(DT, 2, DCLR, 0); connect(DCLR, 0, LFN, 0)
connect(DT, 1, DREG, 0); connect(DREG, 0, DIT, 0); connect(DIT, 0, DSP, 0); connect(DSP, 0, D3, 0)
connect(D3, 2, DC_, 0); connect(DC_, 0, DP3, 2); connect(D3, 1, DY_, 0); connect(DY_, 0, DP3, 1); connect(D3, 0, DX_, 0); connect(DX_, 0, DP3, 0)
connect(DP3, 0, DXYC, 0); connect(DXYC, 0, LFN, 0)
connect(DT, 0, DEON, 0); connect(DEON, 0, EG, 0); connect(DT, 0, SNAPI, 0)
# a full shape takes no more points (a click would add a 33rd)
LFQ = newobj("qlim 30 @defer 1", LX + 850, LY + 110, 100, ins=2)
LFL = newobj("zl nth %d" % LFO_POINTS, LX + 850, LY + 135, 70, ins=2, outs=2)
LF = newobj("expr $i1 == 0", LX + 850, LY + 160, 80, outtype=["int"])
LFP = newobj("prepend clickadd", LX + 850, LY + 185, 100)
connect(LFQ, 0, LFL, 0); connect(LFL, 0, LF, 0); connect(LF, 0, LFP, 0); connect(LFP, 0, LFN, 0)
for _i, (_name, _pts) in enumerate(LFO_PRESETS):
    _m = message(" ".join(map(str, lfo_shape(_pts))), LSX + (_i % 3) * 220, 220 + (_i // 3) * 30, 210)
    connect(LSEL, _i, _m, 0); connect(_m, 0, EOUT, 1)
# The menu shows the shape of the LFO in view, SHAPES if it is a drawn one: told by a sum over its 32 numbers. The arrows go on from the last known one
_sums = [sum(_q % 9973 * (_q % 1009) for _q in lfo_shape(_p)) for _, _p in LFO_PRESETS]
if len(set(_sums)) < len(_sums): sys.exit("two LFO shapes with the same sum")
SHQ = newobj("qlim 30 @defer 1", LX + 1500, LY, 100, ins=2); SHV = newobj("vexpr ($i1 % 9973) * ($i1 % 1009)", LX + 1620, LY, 200); SHS = newobj("zl sum", LX + 1500, LY + 25, 60, ins=2, outs=2); SHI = newobj("i", LX + 1500, LY + 50, 40, ins=2, outtype=["int"])
SHK = newobj("sel " + " ".join(map(str, _sums)), LX + 1500, LY + 75, 600, outs=len(_sums) + 1, outtype=["bang"] * len(_sums) + [""])
SHN = newobj("t i i", LX + 1500, LY + 300, 40, outs=2, outtype=["int", "int"]); SHM = message("set $1", LX + 1500, LY + 325, 50); SHO = message("set 0", LX + 1600, LY + 325, 50)
connect(SHQ, 0, SHV, 0); connect(SHV, 0, SHS, 0); connect(SHS, 0, SHI, 0); connect(SHI, 0, SHK, 0); connect(SHN, 0, SHM, 0); connect(SHM, 0, LMENU, 0); connect(SHK, len(_sums), SHO, 0); connect(SHO, 0, LMENU, 0)
for _i in range(len(_sums)): _m = message(str(_i + 1), LX + 1500 + (_i % 9) * 60, LY + 110 + _i // 9 * 30, 40); connect(SHK, _i, _m, 0); connect(_m, 0, SHN, 0)
SHP = newobj("+ 1", LX + 1700, LY + 325, 40, ins=2, outtype=["int"]); connect(SHP, 0, LMENU, 0)
stepper(SHP, len(_sums), [x + 85, EY, 15, 16], [x + 101, EY, 15, 16], now=SHN)
LRED = newobj("sel " + " ".join(str(_k + 1) for _k in range(LFOS)), LX + 1100, LY + 50, 120, outs=LFOS + 1, outtype=["bang"] * LFOS + [""])   # another tab: draw its points

# ---- the eight LFOs
LFO_NV = 8                                     # places in an LFO's list for its Live controls, as S.LFO_FIELDS
def lfo_page(pg, which):
    """boxes in view while the LFO panel is open and which (of $i1, the tab) is true"""
    others = folds[:-1]                        # the panels to the left of this one can be open or closed
    st = [[]] + [[(b, [r[0] - x + COLLAPSED_W + sum(f["w"] for i, f in enumerate(others) if s >> i & 1)] + r[1:]) for b, r in pg] for s in range(1 << len(others))]
    chooser([LTAB, folds[-1]["button"]] + [f["button"] for f in others], "(%s) * $i2 * (1 + %s)" % (which, " + ".join("$i%d * %d" % (i + 3, 1 << i) for i in range(len(others)))), st)
lfo_ctrls = []                                 # their ids, for the preset code
LFO_RECALL, LFO_FAST, LFO_SAVE, LFO_LIST = [], [], [], []       # per LFO: takes a stored list (main thread; MIDI thread), takes a number and gives it back
                                               # with the 40 values behind it (from LFO_LIST)
LFO_PAT = []
LFO_OPEN = []                                  # per LFO: gives its points while its tab is chosen
LFO_DEFAULTS = []
for l in range(LFOS):
    X, Y = 14000 + l * 1700, 1400
    _n = "L%d " % (l + 1)
    _a = len(boxes); ids = []
    _r = lambda k: list(_SX[k])
    ids.append(menu(_n + "Rate", _n + "Rate", LFO_RATES, LFO_RATES.index("1 Bar"), _r(0), fontsize=8.5))
    ids.append(menu(_n + "Mode", _n + "Mode", LFO_MODES, 0, _r(1), fontsize=8.5))
    _ri = numbox(_n + "Rise", _n + "Rise", 0, 5000, 0, _r(5), "%.0f ms", 3)[0]
    ids += [_ri, numbox(_n + "Delay", _n + "Delay", 0, 5000, 0, _r(4), "%.0f ms", 3)[0], numbox(_n + "Smooth", _n + "Smooth", 0, 500, 0, _r(6), "%.0f ms", 3)[0]]
    # off: the shape goes from 0 up to the amount; on: half of it below, half above
    ids.append(toggle(_n + "Bipolar", _n + "Bipolar", "BIPOLAR", 0, _r(7), size=8.0, offcolor=SLATE, oncolor=LFO_HUES[l]))
    ids.append(numbox(_n + "Depth", _n + "Depth", -100, 100, 0, _r(3), None)[0]); box_of(ids[-1]).update(HUE_BOX(LFO_HUES[l]))
    ids.append(menu(_n + "To", _n + "To", S.DEST_NAMES, [_d for _d, _ in S.DESTS].index(S.LFO_TO[l]), _r(2), fontsize=8.5))      # 100 % is as much as in the matrix
    _at = range(LFO_NV)                        # the place of each control in the LFO's list
    NOT_IN_PRESETS += [q["box"]["varname"] for q in boxes[_a:] if q["box"].get("parameter_enable")]
    lfo_ctrls.append(ids)
    _pg = at_home(shown(_a))
    lfo_page(_pg, "$i1 == %d" % l)
    # (chooser leaves them parked: the panel is closed in the file)
    # the points: a list, written into the buffer~, kept, and drawn while the tab shows this LFO
    PK = newobj("pack " + " ".join(map(str, LFO_DEFAULT)), X, Y + 100, 400, ins=LFO_POINTS)
    PT = newobj("t l l l l", X, Y + 130, 70, outs=4)
    PU = poke_list(l * LFO_POINTS, X, Y + 190)
    connect(EOUT, l, PK, 0); connect(TRIG, 0, PK, 0); connect(PK, 0, PT, 0); connect(PT, 0, PU, 0)
    POPEN = newobj("== %d" % (l + 1), X + 500, Y + 60, 50, ins=2, outtype=["int"])
    PDG = newobj("gate 1 %d" % (l == 0), X + 500, Y + 160, 60, ins=2)
    PREG = newobj("zl reg", X + 700, Y + 130, 60, ins=2, outs=2)
    connect(PT, 1, PDG, 1); connect(PT, 3, PREG, 1); connect(LCUR, 0, POPEN, 0); connect(POPEN, 0, PDG, 0)
    LFO_OPEN.append(PDG); connect(LRED, l, PREG, 0); connect(PREG, 0, PDG, 1); connect(PDG, 0, DG, 1); connect(PDG, 0, LFQ, 0); connect(PDG, 0, SHQ, 0)
    # kept with the set: a pattr (blob). Nothing is written until the set has loaded.
    LP = newobj("pattr lfo%ddata" % (l + 1), X + 900, Y + 260, 110, outs=3)
    boxes[-1]["box"].update(parameter_enable=1, saved_object_attributes={"parameter_enable": 1, "parameter_mappable": 0},
        saved_attribute_attributes={"valueof": {"parameter_longname": "LFO %d Data" % (l + 1), "parameter_shortname": "LFO %d Data" % (l + 1),
                                                "parameter_type": 3, "parameter_invisible": 1, "parameter_initial_enable": 0}})
    SQ = newobj("qlim 200 @defer 1", X + 900, Y + 160, 110, ins=2)
    SG = newobj("gate 1 0", X + 900, Y + 185, 60, ins=2)
    SC = newobj("zl change", X + 900, Y + 210, 70, ins=2, outs=2)
    ST = newobj("t b l b", X + 900, Y + 235, 60, outs=3, outtype=["bang", "", "bang"])
    SOFF = message("0", X + 1050, Y + 235, 30); SON = message("1", X + 1090, Y + 235, 30)
    SO = newobj("gate 1 1", X + 900, Y + 290, 60, ins=2)          # closed while the pattr is written from here
    SL = newobj("t l l l l", X + 900, Y + 315, 60, outs=4)
    SN = newobj("zl len", X + 960, Y + 340, 60, ins=2, outs=2)
    # what it gives back late, after it was written from here, is not news: neither the points it was given nor those there are now
    SE = newobj("expr ($i1 == %d) && ($i2 == 0) && ($i3 == 0)" % LFO_POINTS, X + 960, Y + 365, 180, ins=3, outtype=["int"])
    SW1 = newobj("zl compare", X + 1040, Y + 340, 70, ins=2, outs=2, outtype=["int", ""]); SW2 = newobj("zl compare", X + 1130, Y + 340, 70, ins=2, outs=2, outtype=["int", ""])
    connect(ST, 1, SW1, 1); connect(PT, 3, SW2, 1); connect(SL, 3, SW1, 0); connect(SW1, 0, SE, 1); connect(SL, 2, SW2, 0); connect(SW2, 0, SE, 2)
    SR = newobj("gate 1 0", X + 900, Y + 390, 60, ins=2)
    connect(PT, 2, SQ, 0); connect(SQ, 0, SG, 1); connect(SG, 0, SC, 0); connect(SC, 0, ST, 0)
    connect(ST, 2, SOFF, 0); connect(SOFF, 0, SO, 0); connect(ST, 1, LP, 0); connect(ST, 0, SON, 0); connect(SON, 0, SO, 0)
    connect(LP, 0, SO, 1); connect(SO, 0, SL, 0); connect(SL, 1, SN, 0); connect(SN, 0, SE, 0); connect(SE, 0, SR, 0); connect(SL, 0, SR, 1); connect(SR, 0, PK, 0)
    LFO_PAT.append((LP, SG))
    # its values as one list: a number into LV gives that number, the controls' values and the points
    _isi = [[q["box"] for q in boxes if q["box"]["id"] == i][0] for i in ids]
    _df, _int = [0.0] * LFO_NV, [False] * LFO_NV                   # places without a control: nothing
    for b, k in zip(_isi, _at): _df[k] = b["saved_attribute_attributes"]["valueof"]["parameter_initial"][0]; _int[k] = b["maxclass"] in ("live.menu", "live.text")
    _dt = " ".join("%d" % v if i else repr(float(v)) for v, i in zip(_df, _int))
    LFO_DEFAULTS.append(_dt + " " + " ".join(map(str, LFO_DEFAULT)))
    LV = newobj("pack 0 " + _dt, X, Y + 700, 600, ins=LFO_NV + 1)
    LJ = newobj("zl join", X, Y + 730, 60, ins=2, outs=2)
    LR = newobj("route 0", X, Y + 760, 60, ins=2, outs=2)          # 0: only asked for to compare, else to be stored
    for k, i in zip(_at, ids): connect(i, 0, LV, k + 1)
    connect(PT, 3, LJ, 1)
    connect(LV, 0, LJ, 0); connect(LJ, 0, LR, 0)
    LFO_SAVE.append(LV); LFO_LIST.append((LR, 1))
    # a stored list -> the controls, on the main thread; nothing happens when it is what they already show
    RT = newobj("t l l b", X, Y + 800, 60, outs=3, outtype=["", "", "bang"])
    RZ = message("0", X + 300, Y + 825, 30)
    RC_ = newobj("zl compare", X + 150, Y + 850, 70, ins=2, outs=2, outtype=["int", ""])
    RN = newobj("== 0", X + 150, Y + 875, 40, ins=2, outtype=["int"])
    RG = newobj("gate 1 0", X, Y + 900, 60, ins=2)
    RS = newobj("zl slice %d" % LFO_NV, X, Y + 925, 80, ins=2, outs=2)
    RU = newobj("unpack " + " ".join("0" if i else "0." for i in _int), X, Y + 950, 600, outs=LFO_NV, outtype=["int" if i else "float" for i in _int])
    connect(RT, 2, RZ, 0); connect(RZ, 0, LV, 0); connect(LR, 0, RC_, 1); connect(RT, 1, RC_, 0); connect(RC_, 0, RN, 0); connect(RN, 0, RG, 0)
    connect(RT, 0, RG, 1); connect(RG, 0, RS, 0); connect(RS, 1, PK, 0); connect(RS, 0, RU, 0)
    for k, i in zip(_at, ids): connect(RU, k, i, 0)
    LFO_RECALL.append(RT)
    # a stored list -> the voices, on the MIDI thread (see PRESETS: program change)
    FS = newobj("zl slice %d" % LFO_NV, X + 900, Y + 950, 80, ins=2, outs=2)
    connect(FS, 1, PU, 0); connect(FS, 0, poke_list(S.SETTINGS + l * 8, X + 900, Y + 975), 0)
    LFO_FAST.append(FS)
# ---- the two arrows turn the shape, one line of the grid at a time. Each turn starts from the shape as it was drawn (RBASE; a drawn,
# chosen or loaded one, or another tab, begins anew), so that turning on and on never wears it down. In 1/768 of the width: RX holds
# how far it is turned (r); q = 768 - r is what comes to lie at the left edge.
RX_, RY_ = 27800, 1400
def rexpr(text, dx, dy, ins, w=300): return newobj("vexpr " + text + " @scalarmode 1", RX_ + dx, RY_ + dy, w, ins=ins)
RGATE = newobj("gate 1 1", RX_ + 400, RY_, 60, ins=2)                       # closed while a turned shape goes out
RKEEP = newobj("t b l l", RX_ + 400, RY_ + 25, 60, outs=3, outtype=["bang", "", ""])
RBASE = newobj("zl reg", RX_, RY_ + 130, 60, ins=2, outs=2); RBASE0 = newobj("zl reg", RX_ + 400, RY_ + 130, 60, ins=2, outs=2)
RZERO = message("0", RX_ + 400, RY_ + 50, 30)
RX = newobj("expr ($i2 + $i1 * $i3 + 768) % 768", RX_, RY_ + 50, 220, ins=3, outtype=["int"])
RSTEP = newobj("expr 768 / (" + " + ".join("($i1 == %d) * %d" % q for q in enumerate(LFO_GRIDS)) + ")", RX_ + 250, RY_ - 30, 300, outtype=["int"])
RT1 = newobj("t i i", RX_, RY_ + 75, 40, outs=2, outtype=["int", "int"]); RSEL = newobj("sel 0", RX_, RY_ + 100, 50, ins=2, outs=2, outtype=["bang", ""])
connect(LGRID, 0, RSTEP, 0); connect(RSTEP, 0, RX, 2)
connect(RGATE, 0, RKEEP, 0); connect(RKEEP, 2, RBASE, 1); connect(RKEEP, 1, RBASE0, 1); connect(RKEEP, 0, RZERO, 0); connect(RZERO, 0, RX, 1)
for _k, _t in enumerate(("«", "»")):
    _b = add({"maxclass": "live.text", "varname": "LFO Turn " + ("Left", "Right")[_k], "mode": 0, "text": _t, "texton": _t,
              "patching_rect": [RX_ + _k * 100, RY_ - 90, 30, 18], "presentation": 1, "presentation_rect": [LROT[_k], EY, 16, 16],
              "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""], "parameter_enable": 0,
              "fontname": FONT, "fontsize": 8.0, "bgcolor": SLATE, "activebgcolor": SLATE, "bgoncolor": ORANGE, "activebgoncolor": ORANGE,
              "textcolor": INK, "textoffcolor": INK, "activetextcolor": INK, "activetextoncolor": INK, "bordercolor": BORDER, "rounded": 0})
    _q = newobj("route bang", RX_ + _k * 100, RY_ - 60, 70, ins=2, outs=2); _s1 = newobj("sel 1", RX_ + _k * 100, RY_ - 35, 40, ins=2, outs=2, outtype=["bang", ""])
    _m = message(("-1", "1")[_k], RX_ + _k * 100, RY_, 30)
    connect(_b, 0, _q, 0); connect(_q, 0, _m, 0); connect(_q, 1, _s1, 0); connect(_s1, 0, _m, 0); connect(_m, 0, RX, 0)
connect(RX, 0, RT1, 0); connect(RT1, 1, RX, 1); connect(RT1, 0, RSEL, 0); connect(RSEL, 0, RBASE0, 0)
RQT = newobj("t b i", RX_ + 60, RY_ + 130, 40, outs=2, outtype=["bang", "int"]); RQ = newobj("expr 768 - $i1", RX_ + 120, RY_ + 155, 100, outtype=["int"])
connect(RSEL, 1, RQT, 0); connect(RQT, 1, RQ, 0); connect(RQT, 0, RBASE, 0)
# every point of the turned shape is made by one of these lists, one entry for each old point, 0 = none; then they are sorted
RV = newobj("t b b b l l l l l l l", RX_, RY_ + 180, 150, outs=10, outtype=["bang"] * 3 + [""] * 7)
_X, _P = "(($i1 - 1) / 2121)", "(($i2 - 1) / 2121)"          # x of a point and of the one before it (RPREV)
_SG = "(1 - 2 * (($i1 - 1) % 21 < 10))"                      # the sign of its curve
RPRE = newobj("prepend 0", RX_ + 900, RY_ + 210, 70); RPREV = newobj("zl slice %d" % LFO_POINTS, RX_ + 900, RY_ + 235, 80, ins=2, outs=2)
# where q cuts the line to this point: 0..1 of the way, 0 = it doesn't
RCUT = rexpr("($i1 > 0 && $i2 > 0 && %s < $i3 && %s > $i3) * ($i3 - %s) * 1. / max(1\\, %s - %s)" % (_P, _X, _P, _X, _P), 800, 265, 3, 500)
# the line's curve as the exponent the voice and [function] use, and the curves of its two parts
RH = newobj("vexpr 0.91 * pow(0.12 * abs((max($i1\\, 11) - 1) % 21 - 10)\\, 0.41)", RX_ + 700, RY_ + 295, 400)
RK = newobj("vexpr max(0.01\\, $f1 / (1. - $f1))", RX_ + 700, RY_ + 320, 250)
RC1 = rexpr("int(10. * pow($f1 * $f2 / (1. + $f1 * $f2) / 0.91\\, 2.4390244) / 1.2 + 0.5)", 700, 345, 2, 450)
RC2 = rexpr("int(10. * pow($f1 * (1. - $f2) / (1. + $f1 * (1. - $f2)) / 0.91\\, 2.4390244) / 1.2 + 0.5)", 700, 370, 2, 500)
# its height there, in %
RG_ = rexpr("($i1 >= 0) * (exp($f2 * $f3) - 1.) / (exp($f2) - 1.) + ($i1 < 0) * (1. - (exp($f2 * (1. - $f3)) - 1.) / (exp($f2) - 1.))", 600, 420, 3, 600)
RSGN = newobj("vexpr ($i1 - 1) % 21 - 10", RX_ + 600, RY_ + 395, 150)
RYS = rexpr("int(($i2 - 1) %% 2121 / 21 + (($i1 - 1) %% 2121 / 21 - ($i2 - 1) %% 2121 / 21) * $f3 + 0.5)" % (), 500, 445, 3, 500)
RA0 = rexpr("($f2 > 0.) * (11 + $i1 * 21)", 500, 475, 2)                                              # the cut: a point at the left edge ...
RA1 = rexpr("($f2 > 0.) * (1628939 + $i4 * 21 + %s * $i3)" % _SG, 400, 500, 4, 400)                   # ... and one at the right edge
RA2 = rexpr("($i1 > 0 && $i2 > 0 && %s == $i3 && %s < $i3 - 1) * ($i1 + (768 - $i3) * 2121)" % (_X, _P), 300, 525, 3, 450)   # a point just there: once more at the right
RVC = rexpr("$i1 + ($f2 > 0.) * (%s * $i3 + 10 - ($i1 - 1) %% 21)" % _SG, 200, 550, 3, 400)           # the old points with the new curves
RVT = newobj("t l l l", RX_ + 200, RY_ + 575, 50, outs=3)
RLAST = newobj("maximum", RX_ + 330, RY_ + 600, 70, ins=2, outs=2, outtype=["int", "int"]); RFIRST = newobj("zl nth 1", RX_ + 250, RY_ + 600, 60, ins=2, outs=2)
RFT = newobj("t i i i i i", RX_ + 250, RY_ + 625, 80, outs=5, outtype=["int"] * 5)
# at the old ends of the shape: do they differ in height (RD); are they one point in truth (RM); the curve to the last (RLC)
_FY, _LY = "(($i1 - 1) % 2121 / 21)", "(($i2 - 1) % 2121 / 21)"; _FX, _LX = _X, _P
RD = newobj("expr %s != %s" % (_FY, _LY), RX_ + 600, RY_ + 650, 250, ins=2, outtype=["int"])
RM = newobj("expr (%s == %s) && (%s == 768) && ($i1 > 0) && (%s == 0)" % (_FY, _LY, _LX, _FX), RX_ + 500, RY_ + 675, 400, ins=2, outtype=["int"])
RLC = newobj("expr ($i2 - 1) % 21 + 0 * $i1", RX_ + 400, RY_ + 700, 180, ins=2, outtype=["int"])
RA3 = newobj("expr (%s != %s) * (%s < 767) * (11 + (767 - $i3) * 2121 + %s * 21)" % (_FY, _LY, _LX, _LY), RX_ + 300, RY_ + 725, 450, ins=3, outtype=["int"])
RA4 = newobj("expr (%s != %s) * (%s > 0) * (11 + (768 - $i3) * 2121 + %s * 21)" % (_FY, _LY, _FX, _FY), RX_ + 300, RY_ + 750, 450, ins=3, outtype=["int"])
RA5 = rexpr("($i1 > 0) * ((%s < 768) * (1 + (%s + 768 - $i3) %% 768 * 2121 + ($i1 - 1) %% 2121 + ($i5 && %s == 0) * ($i6 - ($i1 - 1) %% 21)) + (%s == 768) * (1 - $i5) * (1 - ($i4 && %s == 767)) * (1 + (768 - $i3 - $i4) * 2121 + ($i1 - 1) %% 2121))"
            % (_X, _X, _X, _X, _P), 0, 790, 6, 900)
RGRP = newobj("zl group 256", RX_, RY_ + 830, 90, ins=2, outs=2)
RUP = newobj("vexpr $i1 + 2000000", RX_, RY_ + 855, 130); RSRT = newobj("zl sort 1", RX_, RY_ + 880, 60, ins=2, outs=2)   # all with as many digits
RIT = newobj("zl iter 1", RX_, RY_ + 905, 60, ins=2, outs=2); RDN = newobj("- 2000000", RX_, RY_ + 930, 80, ins=2, outtype=["int"])
RSPL = newobj("split 1 %d" % LFO_POINT_MAX, RX_, RY_ + 955, 110, ins=3, outs=2, outtype=["int", "int"]); RGRP2 = newobj("zl group 256", RX_, RY_ + 980, 90, ins=2, outs=2)
RPAD = message(" ".join(["0"] * LFO_POINTS), RX_ + 150, RY_ + 955, 130)
RCT = newobj("t l l", RX_, RY_ + 1005, 40, outs=2); RLEN = newobj("zl len", RX_ + 100, RY_ + 1005, 60, ins=2, outs=2)
RFIT = newobj("<= %d" % (2 * LFO_POINTS), RX_ + 180, RY_ + 1005, 50, ins=2, outtype=["int"]); ROK = newobj("gate 1 0", RX_, RY_ + 1030, 60, ins=2)      # more than 32 points: nothing happens
RS32 = newobj("zl slice %d" % LFO_POINTS, RX_, RY_ + 1055, 80, ins=2, outs=2); RSND = newobj("t b l b", RX_, RY_ + 1080, 50, outs=3, outtype=["bang", "", "bang"])
RSHUT = message("0", RX_ + 200, RY_ + 1080, 30); ROPEN = message("1", RX_ + 240, RY_ + 1080, 30)
for _b, _i in ((RCUT, 2), (RA2, 2), (RA3, 2), (RA4, 2), (RA5, 2)): connect(RQ, 0, _b, _i)
connect(RBASE, 0, RV, 0)
connect(RV, 9, RPRE, 0); connect(RPRE, 0, RPREV, 0)
for _b in (RCUT, RYS, RA2, RA5): connect(RPREV, 0, _b, 1)
connect(RV, 8, RCUT, 0)
for _b, _i in ((RC1, 1), (RC2, 1), (RG_, 2), (RA0, 1), (RA1, 1), (RVC, 1)): connect(RCUT, 0, _b, _i)
connect(RV, 7, RH, 0); connect(RH, 0, RK, 0); connect(RK, 0, RC1, 0); connect(RK, 0, RC2, 0); connect(RK, 0, RG_, 1); connect(RC1, 0, RA1, 2); connect(RC2, 0, RVC, 2)
connect(RV, 6, RSGN, 0); connect(RSGN, 0, RG_, 0); connect(RG_, 0, RYS, 2)
connect(RV, 5, RYS, 0); connect(RYS, 0, RA1, 3); connect(RYS, 0, RA0, 0)
connect(RV, 4, RA1, 0); connect(RV, 4, RA2, 0)
connect(RV, 3, RVC, 0); connect(RVC, 0, RVT, 0); connect(RVT, 2, RLAST, 0); connect(RVT, 1, RFIRST, 0); connect(RVT, 0, RA5, 0)
for _b in (RD, RM, RLC, RA3, RA4): connect(RLAST, 0, _b, 1)
connect(RFIRST, 0, RFT, 0)
for _k, _b in enumerate((RA4, RA3, RLC, RM, RD)): connect(RFT, _k, _b, 0)
connect(RD, 0, RA5, 3); connect(RM, 0, RA5, 4); connect(RLC, 0, RA5, 5)
for _b in (RA0, RA1, RA2, RA3, RA4, RA5): connect(_b, 0, RGRP, 0)
connect(RV, 2, RGRP, 0); connect(RGRP, 0, RUP, 0); connect(RUP, 0, RSRT, 0); connect(RSRT, 0, RIT, 0); connect(RIT, 0, RDN, 0); connect(RDN, 0, RSPL, 0); connect(RSPL, 0, RGRP2, 0)
connect(RV, 1, RPAD, 0); connect(RPAD, 0, RGRP2, 0); connect(RV, 0, RGRP2, 0)
connect(RGRP2, 0, RCT, 0); connect(RCT, 1, RLEN, 0); connect(RLEN, 0, RFIT, 0); connect(RFIT, 0, ROK, 0); connect(RCT, 0, ROK, 1); connect(ROK, 0, RS32, 0); connect(RS32, 0, RSND, 0)
connect(RBASE0, 0, RSND, 0)
connect(RSND, 2, RSHUT, 0); connect(RSHUT, 0, RGATE, 0); connect(RSND, 1, EOUT, 1); connect(RSND, 0, ROPEN, 0); connect(ROPEN, 0, RGATE, 0)
for _g in LFO_OPEN: connect(_g, 0, RGATE, 1)
connect(LCUR, 0, LRED, 0)
end_module()

# 6 ── MOD MATRIX, the last panel: six rows of source, destination and amount. The voices do the modulation, the device only writes these settings
# into the buffer~. The LFOs have a panel and destinations of their own.
w = 188
x = fold_module("MOD", "Mod Matrix Open", "Mod Open", w)
section("MOD MATRIX", x, w)
M0, M1, M2 = x + 6, x + 70, x + 144            # columns: source, destination, amount
MOD_Y, MOD_STEP = 42, 19.5
for _t, _x, _w in (("SOURCE", M0, 62), ("DESTINATION", M1, 72), ("AMOUNT", M2 - 2, 42)):
    label(_t, [_x, 28, _w, 13], size=8.0)
for _k in range(1, 7):
    _y = MOD_Y + (_k - 1) * MOD_STEP
    menu("Mod %d From" % _k, "Mod%d Src" % _k, S.SOURCES, 0, [M0, _y, 62, 16], fontsize=8.5)
    menu("Mod %d To" % _k, "Mod%d Dst" % _k, S.DEST_NAMES, 0, [M1, _y, 72, 16], fontsize=8.5)
    numbox("Mod %d Amount" % _k, "Mod%d Amt" % _k, -100, 100, 0, [M2, _y, 38, 16], None)
end_module()

finish_folds()
_restyle(BGPANEL, presentation_rect=[0, 0, COLLAPSED_W + sum(f["w"] for f in folds), H])

# ------------------------------------------------------------------ the notes
# MIDI (with MPE: Live sends each note on its own channel, with its own bend, pressure and slide) -> which voice plays what. The voices only get
# "wake", their note's values and at last its number (p_trig: starts over), p_glide (goes on to another pitch) or p_gate 0 (let go).
NX_, NY_ = 16000, -1200
def nobj(text, dx, dy, w=110, ins=1, outs=1, outtype=None): return newobj(text, NX_ + dx, NY_ + dy, w, ins=ins, outs=outs, outtype=outtype)
def nmsg(text, dx, dy, w=110): return message(text, NX_ + dx, NY_ + dy, w)
INTS = lambda n: ["int"] * n
MIDIIN = nobj("midiin", 0, 0, 60, outtype=["int"])
MPARSE = nobj("midiparse", 0, 30, 90, outs=8, outtype=["", "", "", "int", "int", "", "int", ""])          # its last outlet: "midievent b1 b2 b3"
MEVT = nobj("route midievent", 0, 60, 100, ins=2, outs=2)
# events wait NOTE_DELAY ms, so automation that Live sends at the same moment as a note (e.g. the Osc Phase for that note) is always there first
NPIPE = nobj("pipe 0 0 0 %d" % NOTE_DELAY, 0, 90, 90, ins=4, outs=3, outtype=INTS(3)); NPACK = nobj("pack 0 0 0", 0, 120, 70, ins=3)
connect(MIDIIN, 0, MPARSE, 0); connect(MPARSE, 7, MEVT, 0); connect(MEVT, 0, NPIPE, 0)
for _k in range(3): connect(NPIPE, _k, NPACK, _k)
_t = nobj("t l l", 0, 150, 40, outs=2); _k = nobj("expr $i1 / 16 - 7", 100, 175, 110, outtype=["int"]); KIND = nobj("gate 7", 0, 200, 200, ins=2, outs=7)
connect(NPACK, 0, _t, 0); connect(_t, 1, _k, 0); connect(_k, 0, KIND, 0); connect(_t, 0, KIND, 1)
# bend, wheel, pressure and slide: into the buffer~
def to_place(src, so, place, value, dx, dy):
    t = nobj("t l l", dx, dy, 40, outs=2); v = nobj("expr " + value, dx + 60, dy + 25, 330); p = nobj("expr " + place, dx, dy + 50, 160, outtype=["int"]); k = nobj("pack 0 0.", dx, dy + 75, 60, ins=2)
    connect(src, so, t, 0); connect(t, 1, v, 0); connect(v, 0, k, 1); connect(t, 0, p, 0); connect(p, 0, k, 0); connect(k, 0, POKE, 0)
_ch = "%d + ($i1 %% 16) * 4" % S.CHANNELS
to_place(KIND, 6, _ch, "($i2 + $i3 * 128 - 8192) / 8192. * (2 + (($i1 % 16) > 0) * 46)", 1400, 250)       # +-48 semitones for a note's own channel, +-2 for all
to_place(KIND, 5, _ch + " + 2", "$i2 / 127.", 1800, 250)
to_place(KIND, 2, "%d + $i2" % S.PRESSURE, "$i3 / 127.", 2200, 250)
_t = nobj("t l l", 2600, 250, 40, outs=2); _k = nobj("expr ($i2 == 1) + ($i2 == 74) * 2 + ($i2 == 120 || $i2 == 123) * 3", 2660, 275, 330, outtype=["int"]); CCS = nobj("gate 3", 2600, 300, 80, ins=2, outs=3)
connect(KIND, 3, _t, 0); connect(_t, 1, _k, 0); connect(_k, 0, CCS, 0); connect(_t, 0, CCS, 1)
to_place(CCS, 0, _ch + " + 1", "$i3 / 127.", 2600, 350); to_place(CCS, 1, _ch + " + 3", "$i3 / 127.", 3000, 350)

# the time: twenty times a second, and with every note. While the song stands still its place goes on by itself, so that the LFOs do
CLOCK = nobj("clocker 50", 3600, 0, 70, ins=2, outtype=["float"]); connect(THIS, 0, CLOCK, 0)
_t = nobj("t b f", 3600, 30, 40, outs=2, outtype=["bang", "float"]); NOWT = nobj("transport", 3600, 60, 200, ins=2, outs=9, outtype=["int", "int", "float", "float", "float", "", "int", "float", ""])
_k = nobj("pack 120. 0. 0 0.", 3600, 90, 110, ins=4); _v = nobj("t l l l", 3600, 120, 50, outs=3)
connect(CLOCK, 0, _t, 0); connect(_t, 1, _k, 3); connect(_t, 0, NOWT, 0); connect(NOWT, 7, _k, 1); connect(NOWT, 6, _k, 2); connect(NOWT, 4, _k, 0); connect(_k, 0, _v, 0)
for _q, _e in enumerate(("($i3 != 0) * ($f2 / 480. - %.7f * $f1) + ($i3 == 0) * $f4 * $f1 / 60000." % (NOTE_DELAY / 60000), "$f4 / 1000.", "$f1")):
    _x = nobj("expr " + _e, 3600 + _q * 330, 150, 320); _p = nobj("prepend %d" % (S.TIME + _q), 3600 + _q * 330, 180, 90); connect(_v, _q, _x, 0); connect(_x, 0, _p, 0); connect(_p, 0, POKE, 0)

# a note's number in the lists below: channel * 128 + note + 1. STACK: 0, then the keys that are down, the last one last
_ID = "expr ($i1 % 16) * 128 + $i2 + 1"
MODE, HOWMANY, ALLGLIDE = TAKES["Play Mode"], TAKES["Poly Voices"], TAKES["Glide Mode"]
STACK = nobj("zl reg", 0, 700, 60, ins=2, outs=2)
ON = nobj("t b l b l l b b", 0, 330, 200, outs=7, outtype=["bang", "", "bang", "", "", "bang", "bang"])
_v = nobj("expr $i3 > 0", 200, 250, 90, outtype=["int"]); _t = nobj("t l l", 100, 225, 40, outs=2); _k = nobj("+ 1", 200, 275, 40, ins=2, outtype=["int"]); _g = nobj("gate 2", 100, 300, 60, ins=2, outs=2)
connect(KIND, 1, _t, 0); connect(_t, 1, _v, 0); connect(_v, 0, _k, 0); connect(_k, 0, _g, 0); connect(_t, 0, _g, 1); connect(_g, 1, ON, 0)
OFF = nobj("t b l", 800, 330, 60, outs=2, outtype=["bang", ""]); connect(_g, 0, OFF, 0); connect(KIND, 0, OFF, 0)
START = nobj("pack 1 0 0 0 0. 0 0. 0", 0, 1500, 200, ins=8)          # voice, note, velocity, channel, where the glide comes from, one voice only, a random number, the note's number
SLIDE = nobj("pack 0 0 0 0. 0", 300, 1500, 150, ins=5)               # -, note, channel, where the glide would come from if the voice was over, the note's number
connect(START, 0, nmsg("target $1, wake, p_slot $1, p_note $2, p_vel $3, p_ch $4, p_from $5, p_mono $6, p_rand $7, p_gate 1, p_trig $8", 0, 1530, 600), 0); _m1 = boxes[-1]["box"]["id"]
connect(SLIDE, 0, nmsg("target 1, wake, p_note $2, p_ch $3, p_from $4, p_gate 1, p_glide $5", 0, 1560, 400), 0); _m2 = boxes[-1]["box"]["id"]
connect(_m1, 0, POLY, 0); connect(_m2, 0, POLY, 0)
# ON, in this order: the time; its number and a random one; its values; its id; the keys that are down, and so where the glide comes from; the voice
connect(ON, 6, NOWT, 0)
_two = nobj("t b b", 420, 360, 40, outs=2, outtype=["bang", "bang"]); connect(ON, 5, _two, 0)
COUNT = nobj("i 0", 500, 390, 40, ins=2, outtype=["int"]); _in = nobj("+ 1", 500, 415, 40, ins=2, outtype=["int"]); COUNTED = nobj("t i i i i", 500, 440, 60, outs=4, outtype=INTS(4))
connect(_two, 1, COUNT, 0); connect(COUNT, 0, _in, 0); connect(_in, 0, COUNTED, 0); connect(COUNTED, 3, COUNT, 1); connect(COUNTED, 2, START, 7); connect(COUNTED, 1, SLIDE, 4)
_r = nobj("random 10000", 420, 390, 70, ins=2, outtype=["int"]); _x = nobj("* 0.0001", 420, 415, 60, ins=2, outtype=["float"]); connect(_two, 0, _r, 0); connect(_r, 0, _x, 0); connect(_x, 0, START, 6)
_u = nobj("unpack 0 0 0", 300, 360, 80, outs=3, outtype=INTS(3)); _z = nobj("expr %d + $i1" % S.PRESSURE, 380, 390, 100, outtype=["int"]); _y = nobj("append 0", 380, 415, 60); connect(_u, 1, _z, 0); connect(_z, 0, _y, 0); connect(_y, 0, POKE, 0)
_c = nobj("expr $i1 % 16", 300, 390, 80, outtype=["int"])
connect(ON, 4, _u, 0); connect(_u, 2, START, 2); connect(_u, 1, START, 1); connect(_u, 1, SLIDE, 1); connect(_u, 0, _c, 0); connect(_c, 0, START, 3); connect(_c, 0, SLIDE, 2)
_i = nobj(_ID, 200, 360, 170, outtype=["int"]); ID = nobj("t i i i i", 200, 400, 60, outs=4, outtype=INTS(4)); connect(ON, 3, _i, 0); connect(_i, 0, ID, 0)
_f = nobj("zl filter", 0, 730, 60, ins=2, outs=2); _s = nobj("t l l", 0, 760, 40, outs=2); _j = nobj("zl join", 0, 790, 60, ins=2, outs=2)
_l = nobj("zl len", 80, 790, 50, ins=2, outs=2); HELD = nobj("expr $i1 > 1", 80, 815, 80, outtype=["int"]); _h = nobj("t i i", 80, 840, 40, outs=2, outtype=INTS(2))
_g1 = nobj("gate 2 0", 0, 715, 60, ins=2, outs=2); _w1 = nmsg("1", 60, 690, 30); _w2 = nmsg("2", 900, 690, 30)     # who asked for the stack: a new key, or one let go
connect(STACK, 0, _g1, 1); connect(_g1, 0, _f, 0); connect(ID, 0, _f, 1); connect(ID, 1, _j, 1); connect(_f, 0, _s, 0); connect(_s, 1, _l, 0); connect(_l, 0, HELD, 0); connect(HELD, 0, _h, 0); connect(_s, 0, _j, 0); connect(_j, 0, STACK, 1)
_ask = nobj("t b b b", 30, 665, 40, outs=3, outtype=["bang"] * 3); connect(ON, 2, _ask, 0); connect(_ask, 1, _w1, 0); connect(_w1, 0, _g1, 0); connect(_ask, 0, STACK, 0)
# the glide comes from: -1 nowhere, 999 what the voice plays now (one voice only), else the last note
LAST = nobj("i -1", 300, 870, 40, ins=2, outtype=["int"]); connect(_ask, 2, LAST, 0)
GLIDES = nobj("expr ($i1 || $i2) * (($i3 == 2) * ($i4 + 1) + ($i3 != 2) * 1000 * ($i4 >= 0)) - 1", 100, 900, 480, ins=4)
OVER = nobj("expr $i2 * 1000 * ($i1 >= 0) - 1", 600, 900, 200, ins=2)       # the same for a key that goes on with the note before it, if that is over
connect(_h, 0, GLIDES, 0); connect(ALLGLIDE, 0, GLIDES, 1); connect(MODE, 0, GLIDES, 2); connect(GLIDES, 0, START, 4); connect(ALLGLIDE, 0, OVER, 1); connect(OVER, 0, SLIDE, 3)
connect(LAST, 0, GLIDES, 3); connect(LAST, 0, OVER, 0)
_n = nobj("expr $i2", 240, 845, 60, outtype=["int"]); connect(ON, 1, _n, 0); connect(_n, 0, LAST, 1)        # it goes out with the next note
# legato: 1, one voice, from the start: 2, a voice of its own: 3
WAY = nobj("expr ($i2 == 2) * 3 + ($i2 != 2) * (2 - ($i2 == 0) * ($i1 != 0))", 100, 960, 400, ins=2, outtype=["int"]); GO = nobj("gate 3 0", 0, 1000, 80, ins=2, outs=3)
connect(_h, 1, WAY, 0); connect(MODE, 0, WAY, 1); connect(WAY, 0, GO, 0); connect(ON, 0, GO, 1)
connect(GO, 0, SLIDE, 0) ; _m = nmsg("1", 60, 1040, 30); connect(GO, 1, _m, 0); connect(_m, 0, START, 0)
_x = nobj("expr $i1 != 2", 700, 960, 90, outtype=["int"]); connect(MODE, 0, _x, 0); connect(_x, 0, START, 5)
# the voices: their keys, which of them are down, and how old their notes are. A note takes the voice that has its key, else one whose key is up, the
# oldest one first, else the oldest of all; never one above POLY VOICES
N8 = " ".join(["0"] * S.VOICES); IDX = " ".join(map(str, range(S.VOICES)))
KEYL, DOWNL, AGEL = [nobj("t l l l l", 200 + 260 * _k, 1240, 60, outs=4) for _k in range(3)]     # a new list comes in here and goes to all who use it
WHICH = nobj("vexpr ($i1 >= $i5) * 536870912 + ($i2 != $i6) * ($i3 * 268435456 + $i4 * 16) + $i1 @scalarmode 1", 200, 1090, 600, ins=6)
_a = nmsg(IDX, 200, 1060, 110); connect(GO, 2, _a, 0); connect(_a, 0, WHICH, 0)
_n2 = nobj("expr $i1 + 2", 820, 1060, 80, outtype=["int"]); connect(HOWMANY, 0, _n2, 0); connect(_n2, 0, WHICH, 4); connect(ID, 2, WHICH, 5)
_l = nobj("minimum", 200, 1115, 70, ins=2, outs=2, outtype=["int", "int"]); _s = nobj("expr $i1 & 15", 200, 1140, 90, outtype=["int"]); SLOT = nobj("t i b i", 200, 1165, 70, outs=3, outtype=["int", "bang", "int"])
connect(WHICH, 0, _l, 0); connect(_l, 0, _s, 0); connect(_s, 0, SLOT, 0)
UPD = []
for _k, (_t, _q) in enumerate(((KEYL, "$i4"), (DOWNL, "1"), (AGEL, "$i4"))):
    _x = nobj("vexpr ($i1 == $i3) * %s + ($i1 != $i3) * $i2 @scalarmode 1" % _q, 200 + 260 * _k, 1215, 250, ins=4 if "4" in _q else 3); UPD.append(_x); connect(_x, 0, _t, 0); connect(_t, 3, _x, 1); connect(_t, 2, WHICH, 1 + _k)
    connect(SLOT, 2, _x, 2)
_a = nmsg(IDX, 500, 1190, 110); connect(SLOT, 1, _a, 0)
for _x in UPD: connect(_a, 0, _x, 0)
connect(ID, 3, UPD[0], 3); connect(COUNTED, 0, UPD[2], 3)
connect(KEYL, 0, poke_list(S.NOTES, NX_ + 200, NY_ + 1290), 0); connect(DOWNL, 0, poke_list(S.NOTES + S.VOICES, NX_ + 460, NY_ + 1290), 0)
_f = nobj("t i b", 0, 1200, 40, outs=2, outtype=["int", "bang"]); _p = nobj("+ 1", 0, 1260, 40, ins=2, outtype=["int"]); connect(SLOT, 0, _f, 0); connect(_f, 0, _p, 0); connect(_p, 0, START, 0)
_p = nobj("i 0", 60, 1230, 40, ins=2, outtype=["int"]); _q = nobj("prepend %d" % (S.TIME + 3), 60, 1260, 90); connect(COUNTED, 0, _p, 1); connect(_f, 1, _p, 0); connect(_p, 0, _q, 0); connect(_q, 0, POKE, 0)     # tells all of them that the chord is another one
# OFF
_i = nobj(_ID, 860, 360, 170, outtype=["int"]); GONE = nobj("t i i i i", 860, 400, 60, outs=4, outtype=INTS(4)); connect(OFF, 1, _i, 0); connect(_i, 0, GONE, 0)
_t = nobj("t b b b", 800, 430, 50, outs=3, outtype=["bang"] * 3); connect(OFF, 0, _t, 0)
ENDS = nobj("gate 1 1", 1100, 1400, 60, ins=2); _e = nobj("expr $i1 == 0", 1200, 1370, 80, outtype=["int"]); connect(TAKES["Ignore Note Off"], 1, _e, 0); connect(_e, 0, ENDS, 0)       # 1-SHOT: notes end by themselves
_m = nmsg("target $1, p_gate 0", 1100, 1430, 130); connect(ENDS, 0, _m, 0); connect(_m, 0, POLY, 0)
# .. the voice that has the key
_q = nobj("zl reg", 1000, 1300, 50, ins=2, outs=2); connect(KEYL, 1, _q, 1); connect(_t, 1, _q, 0)
_two = nobj("t l l", 1000, 1325, 40, outs=2); _v = nobj("vexpr ($i1 == $i4) * $i2 * $i3 @scalarmode 1", 1100, 1325, 230, ins=4); _d = nobj("vexpr ($i1 != $i3) * $i2 @scalarmode 1", 1000, 1350, 200, ins=3)
_num = nmsg(" ".join(str(_k + 1) for _k in range(S.VOICES)), 1350, 1300, 110); connect(TRIG, 1, _num, 0); connect(_num, 0, _v, 2)
connect(_q, 0, _two, 0); connect(_two, 1, _v, 0); connect(_two, 0, _d, 0); connect(DOWNL, 1, _v, 1); connect(DOWNL, 1, _d, 1); connect(GONE, 3, _v, 3); connect(GONE, 2, _d, 2); connect(_d, 0, DOWNL, 0)
_l = nobj("maximum", 1100, 1350, 70, ins=2, outs=2, outtype=["int", "int"]); _s = nobj("sel 0", 1100, 1375, 40, ins=2, outs=2, outtype=["bang", ""]); connect(_v, 0, _l, 0); connect(_l, 0, _s, 0); connect(_s, 1, ENDS, 1)
# .. and the keys that are still down: with one voice only the last of them is played again, if the one let go was the last
connect(_t, 2, _w2, 0); connect(_w2, 0, _g1, 0); connect(_t, 0, STACK, 0)
_a = nobj("t l l", 900, 730, 40, outs=2); _r = nobj("zl rev", 960, 755, 50, ins=2, outs=2); _n = nobj("zl nth 1", 960, 780, 60, ins=2, outs=2); TOP = nobj("expr $i1 == $i2", 960, 805, 100, ins=2, outtype=["int"])
connect(_g1, 1, _a, 0); connect(_a, 1, _r, 0); connect(_r, 0, _n, 0); connect(_n, 0, TOP, 0); connect(GONE, 1, TOP, 1)
_f = nobj("zl filter", 900, 830, 60, ins=2, outs=2); _s = nobj("t l l l", 900, 855, 50, outs=3); connect(_a, 0, _f, 0); connect(GONE, 0, _f, 1); connect(_f, 0, _s, 0); connect(_s, 2, STACK, 1)
_r = nobj("zl rev", 1000, 880, 50, ins=2, outs=2); _n = nobj("zl nth 1", 1000, 905, 60, ins=2, outs=2); BACK = nobj("i 0", 1000, 960, 40, ins=2, outtype=["int"]); connect(_s, 1, _r, 0); connect(_r, 0, _n, 0); connect(_n, 0, BACK, 1)
_l = nobj("zl len", 900, 880, 50, ins=2, outs=2); _w = nobj("expr ($i3 != 2) * (($i1 == 1) + ($i1 > 1) * $i2 * 2)", 900, 930, 260, ins=3, outtype=["int"]); _c = nobj("sel 1 2", 900, 955, 60, ins=1, outs=3, outtype=["bang", "bang", ""])
connect(_s, 0, _l, 0); connect(_l, 0, _w, 0); connect(TOP, 0, _w, 1); connect(MODE, 0, _w, 2); connect(_w, 0, _c, 0)
_m = nmsg("1", 900, 985, 30); connect(_c, 0, _m, 0); connect(_m, 0, ENDS, 1)
_g = nobj("gate 1 1", 960, 985, 60, ins=2); connect(_e, 0, _g, 0); connect(_c, 1, _g, 1); connect(_g, 0, BACK, 0)
_b = nobj("t b i i b", 1000, 1010, 60, outs=4, outtype=["bang", "int", "int", "bang"]); _n = nobj("expr ($i1 - 1) % 128", 1000, 1040, 120, outtype=["int"]); _h = nobj("expr ($i1 - 1) / 128", 1130, 1040, 120, outtype=["int"])
connect(BACK, 0, _b, 0); connect(_b, 3, COUNT, 0); connect(_b, 2, _h, 0); connect(_h, 0, SLIDE, 2); connect(_b, 1, _n, 0); connect(_n, 0, SLIDE, 1); connect(_b, 0, SLIDE, 0)
# all of them: "all notes off", another play mode or number of voices, and at the start
_a = nobj("t b b", 1500, 700, 40, outs=2, outtype=["bang", "bang"]); connect(CCS, 2, _a, 0); connect(TRIG, 1, _a, 0)
for _k, _q in enumerate((MODE, HOWMANY)): _c = nobj("change -1", 1500 + _k * 80, 670, 70, outs=3, outtype=["", "int", "int"]); _b = nobj("t b", 1500 + _k * 80, 685, 30, outtype=["bang"]); connect(_q, 0, _c, 0); connect(_c, 0, _b, 0); connect(_b, 0, _a, 0)
_m = nmsg("target 0, p_gate 0", 1600, 730, 120); connect(_a, 1, _m, 0); connect(_m, 0, POLY, 0)
_z = nmsg("0", 1500, 760, 30); connect(_a, 0, _z, 0); connect(_z, 0, STACK, 1)
_z = nmsg(N8, 1550, 760, 110); connect(_a, 0, _z, 0); connect(_z, 0, DOWNL, 0)
_z = nmsg(N8, 1700, 760, 110); connect(LOADB, 0, _z, 0); connect(_z, 0, KEYL, 0); connect(_z, 0, AGEL, 0)

# 7 ── PRESET module (between DRIVE and OUT): 32 named presets kept inside the device.
#   * the top menu lists them ("01 Init" … "32 Init"); choosing one loads it
#   * NAME: the name the next save uses (shows the loaded preset's name). If none was typed, a save to another preset makes one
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
# put a new sound control at the end. The LFOs are kept apart (see below).
PRESET_ORDER = [
    "Wave", "Osc Level dB", "Tune", "Velocity Sens", "Sub Level dB", "Osc Phase", "Sub Wave", "Ignore Note Off",
    "O2 Level dB", "O2 Semi", "O2 Cents", "O2 Sync", "O2 FM", "O2 X-Mod", "O2 AM",
    "Unison", "Unison Voices", "Unison Phase", "Unison Detune", "Unison Rate", "Unison Blend",
    "Play Mode", "Poly Voices", "Glide Mode", "Glide", "Spread",
    "Filter Type", "Cutoff Hz", "Resonance", "Filter FM", "Filter Env Amount", "Filter Velocity", "Filter Key Track", "Scale Key", "F1 Scale",
    "Drive Type", "Drive", "Drive Tone", "Drive Position", "Output", "Output Phase", "Bell Gain"] + [
    "%s %s" % (_e, _n) for _e in ("Amp", "Filter", "Pitch", "Mod") for _n in ("Attack", "Decay", "Sustain", "Release", "Attack Curve", "Decay Curve", "Release Curve")] + [
    "Pitch Env Depth", "Mod Env To", "Mod Env Amount"] + ["Mod %d %s" % (_k, _n) for _k in range(1, 7) for _n in ("From", "To", "Amount")] + [
    "Filter Model", "Filter", "HP Freq",       # what came after 1.0.1, 1.3.1, 1.4.0 and 1.5.1
    "Filter 1", "Filter 2", "Filter Routing", "F2 Cutoff Hz", "F2 Resonance", "F2 FM", "F2 Env Amount", "F2 Velocity", "F2 Key Track", "F2 Scale"]
PRESET_FIRST = 91                              # number of values in the oldest presets, those of 1.0.0
_found = {}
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
COLL = pobj("coll ---polypresets", 0, 0, 130, ins=1, outs=4, outtype=["", "", "", "bang"])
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
# values -> controls (recall): only to the controls that differ (each Live parameter change costs UI work, undo, redraws). The list of what they
# are now is asked for first; then the preset's values go through one after the other, the last one first, each beside the one there is
UNPV = pobj("t l b", 2000, 900, 40, outs=2, outtype=["", "bang"])
_rn = pobj("zl rev", 2150, 950, 50, ins=2, outs=2); _rv = pobj("zl rev", 2000, 925, 50, ins=2, outs=2); _rf = pobj("listfunnel 0", 2000, 950, 90, outtype=["list"]); _rt = pobj("t l l l", 2000, 975, 50, outs=3)
_rk = pobj("zl nth 1", 2150, 1000, 60, ins=2, outs=2); _rl = pobj("zl lookup", 2150, 1025, 70, ins=2, outs=2); _rd = pobj("expr ($f2 != $f3) + 0 * $i1", 2080, 1050, 110, ins=3, outtype=["int"]); _rg = pobj("gate 1 0", 2000, 1075, 60, ins=2)
_rr = pobj("route " + " ".join(map(str, range(NV))), 2000, 1100, 600, outs=NV + 1)
connect(UNPV, 1, PAKV, 0); connect(PAKV, 0, _rn, 0); connect(_rn, 0, _rl, 1); connect(UNPV, 0, _rv, 0); connect(_rv, 0, _rf, 0); connect(_rf, 0, _rt, 0)
connect(_rt, 2, _rk, 0); connect(_rk, 0, _rl, 0); connect(_rl, 0, _rd, 2); connect(_rt, 1, _rd, 0); connect(_rd, 0, _rg, 0); connect(_rt, 0, _rg, 1); connect(_rg, 0, _rr, 0)
for k, (bid, _, _) in enumerate(_ctrls): connect(_rr, NV - 1 - k, bid, 0)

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
x = PRESET_X; w = PW                           # (its background was drawn with DRIVE, under the panels' buttons)
MENU_STYLE = {"fontname": FONT, "fontsize": 9.0, "bgcolor": SLATE, "bgfillcolor_type": "color",
              "bgfillcolor_color": SLATE, "textcolor": INK, "color": INK, "elementcolor": SLATE_HI,
              "arrow": 1, "rounded": 0, "pattrmode": 0}
PMENU = add(dict({"maxclass": "umenu", "patching_rect": [PX0 + 200, PY0 + 500, 120, 22], "presentation": 1,
                  "presentation_rect": [x + 6, 29, w - 12, 17], "numinlets": 1, "numoutlets": 3,
                  "outlettype": ["int", "", ""], "parameter_enable": 0, "items": []}, **MENU_STYLE))
stepper(PMENU, PRESET_SLOTS, [x + w - 35, 47.5, 14, 13], [x + w - 20, 47.5, 14, 13], now=CUR)      # the preset before and after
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
STATUS = label("", [x + 4, 106, w - 8, 13], size=8.5)
label("POLY " + VERSION, [x + 4, 120, w - 8, 13], size=8.0)
label("PRG CHG 0–31", [x + 4, 134, w - 8, 13], size=7.5, color=hexc("5A5A56"))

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
connect(RSITER, 0, RSPAD, 0); connect(RSPAD, 0, RSCUT, 0); connect(RSCUT, 0, RSCH, 0)
connect(RSCH, 1, RSJOIN, 1)
connect(RSCH, 0, RSACC, 0); connect(RSACC, 0, RSINC, 0); connect(RSINC, 0, RSACC, 1); connect(RSINC, 0, RSJOIN, 0)
connect(RSJOIN, 0, COLL, 0)                                          # "n name v…" stores entry n
connect(RSGO, 0, RF, 0)                                              # then rebuild the menus

# -- the LFOs of the presets: a coll of their own, entry (preset - 1) * 8 + LFO = "that number, 7 values, 32 points". A preset that was
# never saved has no entry and gets the default LFO. The pattr keeps the entries one after the other, and entry 0, all zeros.
LSTRIDE = 1 + LFO_NV + LFO_POINTS
LMAX = LSTRIDE * (PRESET_SLOTS * LFOS + 1)
LFX, LFY = 6000, 0
LCOLL = pobj("coll ---polylfos", LFX, LFY, 130, ins=1, outs=4, outtype=["", "", "", "bang"])
LPD = pobj("pattr lfopresets", LFX, LFY + 400, 120, ins=1, outs=3)
_restyle(LPD, parameter_enable=1, saved_object_attributes={"parameter_enable": 1, "parameter_mappable": 0},
         saved_attribute_attributes={"valueof": {"parameter_longname": "Preset LFO Data", "parameter_shortname": "Preset LFOs",
                                                 "parameter_type": 3, "parameter_invisible": 1, "parameter_initial_enable": 0}})
LWT = pobj("t l l", LFX, LFY - 60, 50, outs=2); LWN = pobj("zl nth 1", LFX, LFY - 40, 60, ins=2, outs=2); LWJ = pobj("zl join", LFX, LFY - 20, 60, ins=2, outs=2)
connect(LWT, 1, LWJ, 1); connect(LWT, 0, LWN, 0); connect(LWN, 0, LWJ, 0); connect(LWJ, 0, LCOLL, 0)      # list "n v…" -> entry n
for _s, _o in LFO_LIST: connect(_s, _o, LWT, 0)
# keep: write the pattr
LPS = pobj("t b b b b b", LFX + 300, LFY, 90, outs=5, outtype=["bang"] * 5)
LGRP = pobj("zl group 256 @zlmaxsize %d" % (LMAX + 64), LFX + 300, LFY + 100, 200, ins=2, outs=2)
LGLB = pobj("loadbang", LFX + 520, LFY + 50, 60, outtype=["bang"]); LGSZ = pmsg("%d" % (LMAX + 1), LFX + 520, LFY + 75, 50)
LHEAD = pmsg(" ".join(["0"] * LSTRIDE), LFX + 420, LFY + 25, 80); LDUMP = pmsg("dump", LFX + 360, LFY + 50, 50); LFLUSH = pobj("t b", LFX + 330, LFY + 75, 30, outtype=["bang"])
LOFF = pmsg("0", LFX + 600, LFY + 25, 30); LON = pmsg("1", LFX + 640, LFY + 25, 30)
LPG = pobj("gate 1 1", LFX, LFY + 430, 60, ins=2)
connect(LGLB, 0, LGSZ, 0); connect(LGSZ, 0, LGRP, 1)
connect(LPS, 4, LOFF, 0); connect(LOFF, 0, LPG, 0); connect(LPS, 3, LHEAD, 0); connect(LHEAD, 0, LWT, 0)     # entry 0, so that there is always something to keep
connect(LPS, 2, LDUMP, 0); connect(LDUMP, 0, LCOLL, 0); connect(LCOLL, 0, LGRP, 0)
connect(LPS, 1, LFLUSH, 0); connect(LFLUSH, 0, LGRP, 0); connect(LGRP, 0, LPD, 0); connect(LPS, 0, LON, 0); connect(LON, 0, LPG, 0)
# restore: the pattr -> the coll
connect(LPD, 0, LPG, 1)
LRT = pobj("t l l", LFX, LFY + 460, 50, outs=2)
LRL = pobj("zl len @zlmaxsize %d" % (LMAX + 64), LFX + 60, LFY + 485, 150, ins=2, outs=2)
LRO = pobj("expr ($i1 %% %d == 0) && ($i1 >= %d) && ($i1 <= %d)" % (LSTRIDE, LSTRIDE, LMAX), LFX + 60, LFY + 510, 320)
LRG = pobj("gate 1 0", LFX, LFY + 535, 60, ins=2)
LRI = pobj("zl iter %d @zlmaxsize %d" % (LSTRIDE, LMAX + 64), LFX, LFY + 560, 160, ins=2, outs=2)
connect(LPG, 0, LRT, 0); connect(LRT, 1, LRL, 0); connect(LRL, 0, LRO, 0); connect(LRO, 0, LRG, 0); connect(LRT, 0, LRG, 1); connect(LRG, 0, LRI, 0)
connect(LRI, 0, LWT, 0)
def lfo_query(dx, targets):
    """returns a box: a preset number into it sends each of that preset's LFOs to its target"""
    cx = LFX + dx; cy = LFY + 700
    n = pobj("t b i", cx, cy, 40, outs=2, outtype=["bang", "int"]); u = pobj("uzi %d" % LFOS, cx, cy + 25, 60, ins=2, outs=3, outtype=["bang", "bang", "int"])
    q = pobj("t b i i i", cx, cy + 50, 70, outs=4, outtype=["bang", "int", "int", "int"]); d = pobj("sel " + " ".join(str(k + 1) for k in range(LFOS)), cx + 220, cy + 50, 100, outs=LFOS + 1, outtype=["bang"] * LFOS + [""])
    e = pobj("expr ($i2 - 1) * %d + $i1" % LFOS, cx + 60, cy + 100, 130, ins=2, outtype=["int"]); c = pobj("coll ---polylfos", cx + 60, cy + 125, 100, outs=4, outtype=["", "", "", "bang"])
    s = pobj("zl slice 1", cx + 60, cy + 150, 60, ins=2, outs=2); r = pobj("zl reg", cx, cy + 175, 50, ins=2, outs=2); g = pobj("gate %d 0" % LFOS, cx, cy + 200, 120, ins=2, outs=LFOS)
    connect(n, 1, e, 1); connect(n, 0, u, 0); connect(u, 2, q, 0)
    connect(q, 3, d, 0)
    for k, v in enumerate(LFO_DEFAULTS): m = pmsg(v, cx + 220, cy + 75 + k * 22, 100); connect(d, k, m, 0); connect(m, 0, r, 1)
    connect(q, 2, g, 0); connect(q, 1, e, 0); connect(e, 0, c, 0); connect(c, 0, s, 0); connect(s, 1, r, 1); connect(q, 0, r, 0); connect(r, 0, g, 1)
    for l, t in enumerate(targets): connect(g, l, t, 0)
    return [n]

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
LDX = pobj("t b b b", 800, 475, 60, outs=3, outtype=["bang"] * 3)
LDL = pobj("delay 1000", 900, 485, 70, ins=2, outtype=["bang"])
LDG = pmsg("1", 900, 510, 30); connect(LDL, 0, LDG, 0)     # later than the last of what loading sends, or that would be written back
connect(LDT, 1, LDX, 0)                                              # bang: the pattrs output their data -> restore
connect(LDX, 2, PDATA, 0); connect(LDX, 1, LPD, 0); connect(LDX, 0, LDL, 0)
for _p, _g in LFO_PAT: connect(LDX, 1, _p, 0); connect(LDG, 0, _g, 0)   # the LFOs' points; from now on changes to them are kept
connect(LDT, 0, RSFLAG, 0); connect(RSFLAG, 0, LDSEL, 0)
connect(LDSEL, 0, DEFT, 0)
connect(DEFT, 1, DEFU, 0); connect(DEFU, 2, DEFM, 0); connect(DEFM, 0, COLL, 0)
connect(DEFT, 0, PS, 0); connect(DEFT, 0, RF, 0)                     # keep them, show them

# -- recall n (1..32), always on the main thread: coll entry -> name field + every control
RC = pobj("t i i i b", 1000, 400, 80, ins=1, outs=4, outtype=["int", "int", "int", "bang"])
RCON = pmsg("1", 1100, 425, 30); RCOFF = pmsg("0", 1140, 425, 30)
RCGATE = pobj("gate 1 0", 1000, 450, 60, ins=2, outs=1)
RCSL = pobj("zl slice 1", 1000, 475, 70, ins=2, outs=2)
RCPOST = pobj("t i i b", 1000, 550, 60, ins=1, outs=3, outtype=["int", "int", "bang"])
RCSTAT = pobj("sprintf set LOADED %02d", 1000, 575, 140, ins=1, outs=1)
connect(RC, 3, RCON, 0); connect(RCON, 0, RCGATE, 0)
connect(RC, 2, COLL, 0)
connect(COLL, 0, RCGATE, 1); connect(RCGATE, 0, RCSL, 0)
connect(RCSL, 1, UNPV, 0)                                            # values -> controls
connect(RC, 1, RCOFF, 0); connect(RCOFF, 0, RCGATE, 0)
connect(RC, 0, RCPOST, 0)
connect(RCPOST, 1, CUR, 0)                                           # current preset (also kept with the set)
for _q in lfo_query(0, LFO_RECALL): connect(RCPOST, 1, _q, 0)
connect(RCPOST, 0, RCSTAT, 0); connect(RCSTAT, 0, STT, 0)
# the NAME field shows the current preset's name: after loading it, after a save, and when the set is opened. SHOWN keeps what was put there,
# so that a save can tell if another name was typed
NMQ = pobj("coll ---polypresets", 1200, 500, 130, ins=1, outs=4, outtype=["", "", "", "bang"])
NMSL = pobj("zl slice 1", 1200, 525, 70, ins=2, outs=2); NMSY = pobj("tosymbol", 1200, 550, 60); NMT = pobj("t l l", 1200, 575, 40, outs=2); NMSET = pobj("prepend set", 1200, 600, 80)
connect(NMQ, 0, NMSL, 0); connect(NMSL, 0, NMSY, 0); connect(NMSY, 0, NMT, 0); connect(NMT, 0, NMSET, 0); connect(NMSET, 0, NAMEF, 0)
connect(RCPOST, 1, NMQ, 0); connect(CURI, 0, NMQ, 0)
RCSHOW = pobj("- 1", 1080, 575, 40, ins=2, outs=1)
RCSHOWS = pobj("prepend set", 1080, 600, 80)
connect(RCPOST, 1, RCSHOW, 0); connect(RCSHOW, 0, RCSHOWS, 0); connect(RCSHOWS, 0, PMENU, 0)

# choosing in the top menu loads (menu index 0..31 -> preset 1..32)
PMADD = pobj("+ 1", 200, 560, 40, ins=2, outs=1)
connect(PMENU, 0, PMADD, 0); connect(PMADD, 0, RC, 0)

# -- save to n: entry "n name v…" from NAME and the current control values
SV = pobj("t i i i b b i", 1300, 400, 100, ins=1, outs=6, outtype=["int", "int", "int", "bang", "bang", "int"])
SVJ0 = pobj("zl join", 1300, 450, 60, ins=2, outs=2)                 # name + values
SVJ1 = pobj("zl join", 1300, 475, 60, ins=2, outs=2)                 # n + name + values
SVTXT = pobj("route text", 1420, 425, 70, ins=2, outs=2)
SVEMPTY = pobj("route bang", 1420, 450, 70, ins=2, outs=2)
SVSYM = pobj("tosymbol", 1420, 475, 60)
connect(SV, 4, PAKV, 0)                                              # bang: current values
connect(PAKV, 0, SVJ0, 1)
connect(SV, 3, NAMEF, 0)                                             # bang: textedit outputs its text
connect(NAMEF, 0, SVTXT, 0)
connect(SVTXT, 0, SVEMPTY, 0); connect(SVTXT, 1, SVEMPTY, 0)
connect(SVEMPTY, 1, SVSYM, 0)
# which name: the one in the field if it was typed. If it is still the one that was shown there, saving to the same preset keeps it; another
# preset, or one that is still called Init, gets a name made of its wave and its filter type ("TB-303 Saw - LP")
NX, NY = 1500, 400
SVT = pobj("t l l l b", NX, NY, 60, outs=4, outtype=["", "", "", "bang"]); SVTY = pobj("zl reg", NX, NY + 200, 50, ins=2, outs=2)
SVDEF = pobj("sel Init Untitled", NX + 200, NY + 25, 100, ins=3, outs=3, outtype=["bang", "bang", ""]); SVD0 = pmsg("0", NX + 320, NY + 25, 30); SVD1 = pmsg("1", NX + 200, NY + 50, 30)
SVEQ = pobj("zl compare", NX + 80, NY + 50, 70, ins=2, outs=2); SVWH = pobj("expr $i1 && (($i2 != $i3) || $i4)", NX + 80, NY + 100, 200, ins=4, outtype=["int"])
SVWS = pobj("sel 0", NX + 80, NY + 130, 50, ins=2, outs=2, outtype=["bang", ""]); SVAB = pobj("t b", NX + 160, NY + 160, 30, outtype=["bang"])
connect(NMT, 1, SVEQ, 1); connect(CUR, 0, SVWH, 2); connect(SV, 5, SVWH, 1)
connect(SVSYM, 0, SVT, 0); connect(SVT, 3, SVD0, 0); connect(SVD0, 0, SVWH, 3); connect(SVT, 2, SVDEF, 0)
connect(SVDEF, 0, SVD1, 0); connect(SVDEF, 1, SVD1, 0); connect(SVD1, 0, SVWH, 3); connect(SVT, 1, SVTY, 1); connect(SVT, 0, SVEQ, 0)
connect(SVEQ, 0, SVWH, 0); connect(SVWH, 0, SVWS, 0); connect(SVWS, 0, SVTY, 0); connect(SVWS, 1, SVAB, 0); connect(SVEMPTY, 0, SVAB, 0)
connect(SVTY, 0, SVJ0, 0)
# the made-up name. The values have come (SV 4) before the name is asked for (SV 3): both halves wait for that bang.
SVN1 = pobj("zl reg", NX + 400, NY + 175, 50, ins=2, outs=2); SVNS = pobj("tosymbol", NX + 400, NY + 200, 60)
SVNP = pobj("sprintf %s - %s", NX + 400, NY + 225, 100, ins=2); SVNY = pobj("tosymbol", NX + 400, NY + 250, 60)
connect(SVAB, 0, SVN1, 0); connect(SVN1, 0, SVNS, 0); connect(SVNS, 0, SVNP, 0); connect(SVNP, 0, SVNY, 0); connect(SVNY, 0, SVJ0, 0)
for _n, _names, _dx in (("Wave", WAVES, 400), ("Filter 1", FTYPES, 800)):
    _a = pobj("zl nth %d" % (PRESET_ORDER.index(_n) + 1), NX + _dx, NY, 70, ins=2, outs=2); _b = pobj("t b i", NX + _dx, NY + 25, 50, outs=2, outtype=["bang", "int"])
    _c = pobj("+ 1", NX + _dx + 60, NY + 50, 40, ins=2, outtype=["int"]); _m = pmsg(" ".join('"%s"' % _q if " " in _q else _q for _q in _names), NX + _dx, NY + 75, 140); _e = pobj("zl nth 1", NX + _dx, NY + 100, 60, ins=2, outs=2)
    connect(PAKV, 0, _a, 0); connect(_a, 0, _b, 0); connect(_b, 1, _c, 0); connect(_c, 0, _e, 1); connect(_b, 0, _m, 0); connect(_m, 0, _e, 0)
    if _n == "Wave":
        connect(_e, 0, SVN1, 1)
    else:
        _s = pobj("tosymbol", NX + _dx, NY + 125, 60); connect(_e, 0, _s, 0); connect(_s, 0, SVNP, 1)
connect(SVJ0, 0, SVJ1, 1)
connect(SV, 2, SVJ1, 0); connect(SVJ1, 0, COLL, 0)
for l in range(LFOS):
    _q = pobj("expr ($i1 - 1) * %d + %d" % (LFOS, l + 1), 1300 + l * 140, 640, 130, outtype=["int"])
    connect(SV, 2, _q, 0); connect(_q, 0, LFO_SAVE[l], 0)
SVDONE = pobj("t i b b", 1300, 525, 60, ins=1, outs=3, outtype=["int", "bang", "bang"])
SVSTAT = pobj("sprintf set SAVED %02d", 1300, 575, 140, ins=1, outs=1)
connect(SV, 1, SVDONE, 0)
connect(SVDONE, 2, LPS, 0); connect(SVDONE, 2, PS, 0)                                            # keep (pattr)
connect(SVDONE, 1, RF, 0)                                            # menus show the new name
SVCUR = pobj("t i i", 1300, 550, 40, ins=1, outs=2, outtype=["int", "int"])
connect(SVDONE, 0, SVCUR, 0)
connect(SVCUR, 1, NMQ, 0); connect(SVCUR, 1, CUR, 0)                                            # the saved preset becomes the current one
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
# The sound changes here, on the MIDI thread, so that it is there before the note, which waits NOTE_DELAY ms: the values go from the coll to where the
# controls send theirs. The controls follow on the main thread once no program change has come for 300 ms.
PCT = pobj("t i i i", 1600, 590, 60, outs=3, outtype=["int"] * 3)
connect(PCTB, 0, PCRNG, 0); connect(PCRNG, 0, PCADD, 0); connect(PCADD, 0, PCT, 0)
PCCOLL = pobj("coll ---polypresets", 1600, 640, 130, outs=4, outtype=["", "", "", "bang"]); PCSL = pobj("zl slice 1", 1600, 665, 70, ins=2, outs=2)
PCUN = pobj("unpack " + " ".join("0" if i else "0." for _, _, i in _ctrls), 1600, 690, 600, outs=NV, outtype=["int" if i else "float" for _, _, i in _ctrls])
connect(PCT, 2, PCCOLL, 0); connect(PCCOLL, 0, PCSL, 0); connect(PCSL, 1, PCUN, 0)
for k, _n in enumerate(PRESET_ORDER): connect(PCUN, k, TAKES[_n], 0)
for _q in lfo_query(600, LFO_FAST): connect(PCT, 1, _q, 0)
PCMENU = pobj("qlim 100 @defer 1", 1950, 615, 110, ins=2); connect(PCT, 0, PCMENU, 0); connect(PCMENU, 0, RCSHOW, 0)     # the menu shows the number meanwhile
PCNOW = pobj("i 1", 1750, 615, 40, ins=2, outtype=["int"]); PCWAIT = pobj("delay 300", 1750, 590, 70, ins=2, outtype=["bang"]); PCDL = pobj("deferlow", 1750, 640, 60); PCB = pobj("t b i", 1700, 565, 40, outs=2, outtype=["bang", "int"])
connect(PCT, 0, PCB, 0); connect(PCB, 1, PCNOW, 1); connect(PCB, 0, PCWAIT, 0); connect(PCWAIT, 0, PCDL, 0); connect(PCDL, 0, PCNOW, 0); connect(PCNOW, 0, RC, 0)

# ---- METERS: the coloured bands. 25 times a second the device looks in the buffer~ if a knob is being moved (the voice of the newest note writes that
# there, see meter_code in poly_spec.py), and if so, or if there was one the last time, at all the knobs' places. Only what has changed goes on. All of
# it runs on the main thread (qmetro). Only what is drawn changes: no control gets a value, so nothing reaches Live's parameters, automation or undo
if [(_m[0], _m[2], _m[3]) for _m in S.METERS] != [(_n,) + METERS[_n][3:5] for _n in METER_KNOBS if _n in METERS]: sys.exit("a meter has no knob, or another range")
if any(abs(_m[4] / METERS[_m[0]][5] - 1) > 1e-6 for _m in S.METERS): sys.exit("a meter has another curve than its knob")
MX, MY, NK = 30000, 700, len(S.METERS)
def mobj(text, dx, dy, w=110, ins=1, outs=1, outtype=None): return newobj(text, MX + dx, MY + dy, w, ins=ins, outs=outs, outtype=outtype)
def mmsg(text, dx, dy, w=110): return message(text, MX + dx, MY + dy, w)
MDEL = mobj("delay 2000", 0, 0, 70, ins=2, outtype=["bang"]); MONE = mmsg("1", 0, 25, 30); MMET = mobj("qmetro 40", 0, 50, 70, ins=2, outtype=["bang"])
connect(THIS, 0, MDEL, 0); connect(MDEL, 0, MONE, 0); connect(MONE, 0, MMET, 0)
MFL = mmsg("%d" % (S.METERS_AT + 1), 0, 75, 40); MFP = mobj("peek~ ---polydata", 0, 100, 110, ins=3, outtype=["float"]); MFT = mobj("t f f", 0, 125, 40, outs=2, outtype=["float", "float"])
MFX = mobj("expr ($f1 > 0.) || ($f2 > 0.)", 0, 150, 170, ins=2, outtype=["int"]); MSEL = mobj("sel 1", 0, 200, 40, ins=2, outs=2, outtype=["bang", ""])
MUZ = mobj("uzi %d" % NK, 0, 225, 60, ins=2, outs=3, outtype=["bang", "bang", "int"])
# the second inlet keeps the answer for the next time, after it has been used
connect(MMET, 0, MFL, 0); connect(MFL, 0, MFP, 0); connect(MFP, 0, MFT, 0); connect(MFT, 1, MFX, 0); connect(MFT, 0, MFX, 1); connect(MFX, 0, MSEL, 0); connect(MSEL, 0, MUZ, 0)
MI = mobj("t i i i i", 0, 250, 70, outs=4, outtype=["int"] * 4); MIA = mobj("+ %d" % (S.METERS_AT + 1), 0, 275, 60, ins=2, outtype=["int"]); MPK = mobj("peek~ ---polydata", 0, 300, 110, ins=3, outtype=["float"])
MIN_ = mobj("expr int($f1 + 0.5)", 0, 325, 120, outtype=["int"]); MSRC = mobj("gate %d 0" % NK, 0, 350, 600, ins=2, outs=NK); CGT = mobj("gate %d 0" % NK, 700, 550, 600, ins=2, outs=NK); MPL = mobj("gate %d 0" % NK, 0, 550, 600, ins=2, outs=NK)
connect(MUZ, 2, MI, 0); connect(MI, 3, MSRC, 0); connect(MI, 2, CGT, 0); connect(MI, 1, MPL, 0); connect(MI, 0, MIA, 0); connect(MIA, 0, MPK, 0); connect(MPK, 0, MIN_, 0); connect(MIN_, 0, MSRC, 1)
# a knob's place that has changed: first where, then its colour. 100 is "nothing moves it"
MNEW = mobj("t i i", 0, 400, 50, outs=2, outtype=["int"] * 2); MWH = mobj("expr $i1 % 128", 0, 425, 100, outtype=["int"]); MIS = mobj("split 0 99", 0, 450, 70, ins=3, outs=2, outtype=["int", "int"])
MHU = mobj("expr ($i1 != 100) * ($i1 / 128) - ($i1 == 100)", 700, 425, 250, outtype=["int"]); CSS = mobj("sel " + " ".join(map(str, range(13))), 700, 450, 200, outs=14, outtype=["bang"] * 13 + [""]); OHIDE = mmsg("needlecolor 0. 0. 0. 0.", 2200, 500, 130)
connect(MNEW, 1, MWH, 0); connect(MWH, 0, MIS, 0); connect(MIS, 0, MPL, 1); connect(MNEW, 0, MHU, 0); connect(MHU, 0, CSS, 0); connect(CSS, 13, OHIDE, 0); connect(OHIDE, 0, CGT, 1)
for k, _c in enumerate([ORANGE] + LFO_HUES + ENV_HUES):
    _m = mmsg("needlecolor %g %g %g 1." % tuple(_c[:3]), 700 + k * 110, 500, 100); connect(CSS, k, _m, 0); connect(_m, 0, CGT, 1)
for k, _n in enumerate(METER_KNOBS):
    _pie, _cover, _knob, _mn, _mx, _ex = METERS[_n]; connect(CGT, k, _pie, 0)
    _c = mobj("change 100", k * 100, 375, 70, outs=3, outtype=["", "int", "int"]); connect(MSRC, k, _c, 0); connect(_c, 0, MNEW, 0)
    for _q, (_o, _b, _by, _from) in enumerate((("max", _pie, 1, 0), ("min", _cover, 3000 / 99 * (1 - 0.1 / (TRAVEL + 2 * COVER_MORE)), 10 * COVER_MORE + 0.5))):          # the setting is only kept here until the band moves
        _e = mobj("expr int(%s($i1\\, int(pow(max(0.\\, ($f2 - (%g)) / %g)\\, %g) * 99. + 0.5)) * %.4f + %g)" % (_o, _mn, _mx - _mn, 1.0 / _ex, _by, _from), k * 100, 600 + _q * 25, 95, ins=2, outtype=["int"])
        connect(MPL, k, _e, 0); connect(_knob, 0, _e, 1); connect(_e, 0, _b, 0)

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
        "description": "POLY, a polyphonic synthesizer",
        "digest": "", "tags": "", "style": "", "subpatcher_template": "",
        "assistshowspatchername": 0,
        "boxes": list(reversed(boxes)), "lines": lines,
        "dependency_cache": [{"name": VOICE + ".maxpat", "bootpath": ".", "type": "JSON", "implicit": 1}], "is_mpe": 1,   # MPE on: Live sends per-note pitch bend (clip pitch expression)
        "latency": int(NOTE_DELAY * 48),   # Defined Latency (samples) at 48 kHz; the device resets it for the current rate on load
        "minimum_live_version": "", "minimum_max_version": "", "platform_compatibility": 0,
        "autosave": 0,
    }
}


# ------------------------------------------------------------------ the voice: a patcher of its own, which poly~ loads eight times
def voice_patcher():
    vb, vl = [], []
    def vadd(text, x, y, w, ins=1, outs=1, outtype=None, kind="newobj", **kw):
        i = "obj-%d" % (len(vb) + 1)
        vb.append({"box": dict({"id": i, "maxclass": kind, "text": text, "patching_rect": [x, y, w, 22], "numinlets": ins, "numoutlets": outs, "outlettype": outtype or [""] * outs}, **kw)}); return i
    def cord(a, o, b, i): vl.append({"patchline": {"source": [a, o], "destination": [b, i]}})
    code = S.voice_code(); assert code.isascii()
    look = {"fontname": "Arial", "fontsize": 12.0}
    ib = [{"box": {"id": "obj-1", "maxclass": "newobj", "text": "in 1", "patching_rect": [50, 14, 40, 22], "numinlets": 0, "numoutlets": 1, "outlettype": [""]}},
          {"box": {"id": "obj-2", "maxclass": "codebox", "code": code.replace("\n", "\r\n"), "fontface": 0, "fontname": "<Monospaced>", "fontsize": 12.0, "patching_rect": [50, 50, 900, 700],
                   "numinlets": 1, "numoutlets": 3, "outlettype": ["", "", ""]}}]
    il = [{"patchline": {"source": ["obj-1", 0], "destination": ["obj-2", 0]}}]
    for k in range(3):
        ib.append({"box": {"id": "obj-%d" % (3 + k), "maxclass": "newobj", "text": "out %d" % (k + 1), "patching_rect": [50 + 430 * k, 770, 40, 22], "numinlets": 1, "numoutlets": 0}})
        il.append({"patchline": {"source": ["obj-2", k], "destination": ["obj-%d" % (3 + k), 0]}})
    ver = {"major": 8, "minor": 6, "revision": 5, "architecture": "x64", "modernui": 1}
    base = {"fileversion": 1, "appversion": ver, "bglocked": 0, "openinpresentation": 0, "default_fontsize": 12.0, "default_fontface": 0, "default_fontname": "Arial",
            "gridonopen": 1, "gridsize": [15.0, 15.0], "gridsnaponopen": 1, "objectsnaponopen": 1, "statusbarvisible": 2, "toolbarvisible": 1}
    gen = vadd("gen~ @lfob ---polydata", 200, 200, 200, 1, 3, ["signal"] * 3,
               patcher=dict(base, classnamespace="dsp.gen", rect=[60.0, 100.0, 1000.0, 850.0], boxes=ib, lines=il))
    i1 = vadd("in 1", 50, 20, 40, 1, 1); rt = vadd("route wake", 50, 50, 80, 2, 2); tb = vadd("t b b", 50, 80, 40, 1, 2, ["bang", "bang"])
    dl = vadd("delay 20", 50, 110, 60, 2, 1, ["bang"]); on = vadd("mute 0", 50, 140, 50, 2, 1, kind="message"); th = vadd("thispoly~", 50, 260, 70, 1, 3, ["int", "int", "int"])
    # on now, and once more a moment later: the message that switched the voice off may have been on its way
    cord(i1, 0, rt, 0); cord(rt, 0, tb, 0); cord(tb, 1, on, 0); cord(tb, 0, dl, 0); cord(dl, 0, on, 0); cord(on, 0, th, 0); cord(rt, 1, gen, 0)
    rc = vadd("r ---poly", 250, 20, 70, 0, 1); cord(rc, 0, gen, 0)
    lb = vadd("loadbang", 400, 20, 60, 1, 1, ["bang"]); bf = vadd("lfob ---polydata", 400, 50, 120, 2, 1, kind="message"); cord(lb, 0, bf, 0); cord(bf, 0, gen, 0)
    # the voice's first output is 1 while it sounds. When it is over the voice is switched off and costs nothing
    ed = vadd("edge~", 200, 230, 50, 1, 2, ["bang", "bang"]); off = vadd("mute 1", 110, 230, 50, 2, 1, kind="message"); cord(gen, 0, ed, 0); cord(ed, 1, off, 0); cord(off, 0, th, 0)
    for k in range(2): cord(gen, 1 + k, vadd("out~ %d" % (k + 1), 280 + 60 * k, 230, 50, 1, 0), 0)
    return {"patcher": dict(base, classnamespace="box", rect=[60.0, 100.0, 640.0, 480.0], boxes=vb, lines=vl)}

# ------------------------------------------------------------------ the file, as Live writes a frozen device: the device's patcher and the files it needs
def chunk(tag, data): return tag + struct.pack(">I", len(data) + 8) + data
def frozen(files):
    """files: (name, bytes), the device itself first"""
    body, entries = b"", b""
    for k, (name, data) in enumerate(files):
        n = name.encode() + b"\0"; n += b"\0" * (-len(n) % 4)
        entries += chunk(b"dire", chunk(b"type", b"JSON") + chunk(b"fnam", n) + chunk(b"sz32", struct.pack(">I", len(data))) + chunk(b"of32", struct.pack(">I", 16 + len(body)))
                         + chunk(b"vers", struct.pack(">I", 0)) + chunk(b"flag", struct.pack(">I", 0 if k else 0x11)) + chunk(b"mdat", struct.pack(">I", MAC_DATE)))
        body += data
    head = b"mx@c" + struct.pack(">III", 16, 0, 16 + len(body))
    return head + body + chunk(b"dlst", entries)
MAC_DATE = 2082844800 + 1767139200             # always the same, so that the same sources make the same file
if __name__ == "__main__":
    pack = lambda p: json.dumps(p, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n\0"
    body = frozen([("POLY.amxd", pack(patcher)), (VOICE + ".maxpat", pack(voice_patcher()))])
    data = b"ampf" + struct.pack("<I", 4) + b"iiii" + b"meta" + struct.pack("<II", 4, 7) + b"ptch" + struct.pack("<I", len(body)) + body
    open(OUT, "wb").write(data)
    print("wrote", OUT, len(data), "bytes,", len(boxes), "boxes,", len(lines), "lines")
