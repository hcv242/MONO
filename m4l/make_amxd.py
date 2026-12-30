#!/usr/bin/env python3
"""Generates MONO.amxd: a Max for Live instrument that hosts the MONO VST3 (vst~)
and provides its own panel UI. Every control is a Live parameter (automatable, saved with the set);
values are converted to the plugin's normalized 0..1 range (matching the VST3 knob tapers).

Usage: python3 m4l/make_amxd.py [output.amxd]
"""
import json, math, re, struct, sys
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
# four muted colours for the envelopes, shared by the LFOs: tabs, editor or curves, and the band and needle of the knob that is moved
ENV_HUES = [hexc(_h) for _h in ("C4705F", "B0A95C", "6796A8", "B3A08C")]             # amp, filter, pitch, mod
LFO_HUES = [ENV_HUES[_k] for _k in (0, 1, 2, 3, 1, 2, 0, 3)]        # neighbours differ, and LFO 6 from the filter envelope: both move the cutoff
NOFOCUS  = [0.0, 0.0, 0.0, 0.0]     # no focus frame when a control is clicked

FONT = "Ableton Sans Bold"

# ------------------------------------------------------------------ MONO parameters
DX = 179           # offset of the modules after OSC against the original layout (wider OSC, no TRANS module, UNISON and PLAY added)
# name (must match the VST3 parameter name), min, max, default, taper (0 lin, 1 log, >1 pow), kind, extra
WAVES = ["Moog Saw", "Moog Sqr", "TB-303 Saw", "TB-303 Sqr", "Juno-60 Saw", "Juno-60 Sqr", "SH-101 Saw", "SH-101 Sqr", "MS-20 Saw", "MS-20 Sqr", "808 Sine", "Sine"]   # plugin: Moog / TB-303 / Juno-60 Saw / Square
# the Plaits models, same order as kPlaitsNames in the plugin
WAVES += ["P VA + Filter", "P Phase Dist", "P 6-Op FM 1", "P 6-Op FM 2", "P 6-Op FM 3", "P Terrain", "P Strings", "P Chiptune", "P Pair VA", "P Waveshaper", "P 2-Op FM", "P Formant", "P Additive", "P Wavetable", "P Chords", "P Speech", "P Swarm", "P Noise", "P Particles", "P String", "P Modal", "P Kick", "P Snare", "P Hi-Hat"]
WAVES += ["SFZ"]                             # samples: see SFZ below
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

# Loading time: Max takes about 0.05 ms to make any object and 0.025 ms for a patch cord, and Live loads the device again with every set and copy
# (tools/bench_load.py measures it). So what is repeated for many controls is made once: the value goes in with its number, and a [gate] or
# [route] with an outlet for each takes the result to its place. Only where everything arrives on the main thread, so that no two get mixed up.
def list_to_plugin(x, y, first, name):
    """gives a box that takes a list of normalized values; each goes to the plugin under a name with its number in it, the first one's is first"""
    a = newobj("listfunnel %d" % first, x, y, 90, outtype=["list"]); b = newobj("unpack 0 0.", x, y + 25, 70, outs=2, outtype=["int", "float"])
    c = newobj("sprintf symout " + name, x, y + 50, 150); d = newobj("pack s 0.", x, y + 75, 60, ins=2)
    connect(a, 0, b, 0); connect(b, 1, d, 1); connect(b, 0, c, 0); connect(c, 0, d, 0); connect(d, 0, VST, 0)
    return a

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
VST_NAMES = {'Amp Release Curve': 'Amp R Curve', 'Filter Release Curve': 'Flt R Curve', 'Pitch Release Curve': 'Pit R Curve', 'Mod Release Curve': 'Mod R Curve', 'Velocity Sens': 'Vel Sens', 'Filter Env Amount': 'Filter Env', 'Filter Velocity': 'Filter Vel', 'Filter Key Track': 'Filter Key', 'Drive Position': 'Drive Pos', 'Amp Attack Curve': 'Amp A Curve', 'Amp Decay Curve': 'Amp D Curve', 'Filter Attack': 'Flt Attack', 'Filter Decay': 'Flt Decay', 'Filter Attack Curve': 'Flt A Curve', 'Filter Decay Curve': 'Flt D Curve', 'Pitch Attack Curve': 'Pit A Curve', 'Pitch Decay Curve': 'Pit D Curve', 'Pitch Env Depth': 'Pitch Depth', 'Pitch Attack': 'Pit Attack', 'Pitch Decay': 'Pit Decay', 'Filter Sustain': 'Flt Sustain', 'Filter Release': 'Flt Release', 'Pitch Sustain': 'Pit Sustain', 'Pitch Release': 'Pit Release', 'Ignore Note Off': 'Ignore Off',
             'Osc Level dB': 'Osc Level', 'Sub Level dB': 'Sub Level', 'O2 Level dB': 'O2 Level'}

def wire_param(ui_id, vst_name, mn, mx, taper, x, y, refresh=True):
    """ui value (plain) -> normalized -> 'Name value' -> vst~"""
    vst_name = VST_NAMES.get(vst_name, vst_name)
    TUNES = [ui_id] if vst_name == "Tune" else []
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
    elif ui_id in TUNES:                       # presets from before 1.6.2 can hold two octaves: the plugin ignores what is out of range
        expr = "expr (max(%g\\, min(%g\\, $f1)) - (%g)) / %g" % (mn, mx, mn, rng)
    else:
        expr = "expr ($f1 - (%g)) / %g" % (mn, rng)
    e = newobj(expr, x, y + 56, 250)
    p = newobj('prepend "%s"' % vst_name, x, y + 84, 200)
    connect(ui_id, 0, e, 0)
    CTRL_PATH[ui_id] = (vst_name, mn, mx, taper, e)
    connect(e, 0, p, 0)
    connect(p, 0, CGATE, 1)
    if refresh: connect(REFRESH, 0, ui_id, 0)

# the controls reach the plugin through this gate: while a preset called by a program change is shown, and while presets are written to the plugin,
# it is closed, so that a late control can't put an older value over a newer one (see PRESETS)
CGATE = newobj("gate 1 1", 500, 850, 60, ins=2)
connect(CGATE, 0, VST, 0)
REFRESH = newobj("t b", 20, 850, 30, outtype=["bang"])         # every control sends its value (not live.text toggles: a bang would flip them)
connect(TRIG, 0, REFRESH, 0)

def normalizer(x, y, w, ways):
    """gives a box that takes a list of values and gives them all normalized, as the expr of wire_param does it for one of them.
    ways: (least, most, taper) of each. Their numbers are lists that it gets once, when the device loads"""
    lo, by, power, one, kind = [], [], [], [], []
    for mn, mx, t in ways:
        assert t in ("db", 0) or t >= 1, t
        g = 10 ** (mn / 20.0)
        kind.append(2 if t == "db" else 1 if t == 1 else 0); lo.append(mn if t != "db" else g)
        by.append(10 ** (mx / 20.0) - g if t == "db" else math.log(mx / mn) if t == 1 else mx - mn)
        power.append(1.0 / t if t != "db" and t > 1 else 1.0); one.append(mn if t == 1 else 1.0)
    v = newobj("vexpr ($i6 == 0) * pow(min(1.\\, max(0.\\, ($f1 - $f2) / $f3))\\, $f4) + ($i6 == 1) * log(max($f1\\, $f5) / $f5) / $f3 "
               "+ ($i6 == 2) * max(0.\\, pow(10.\\, min($f1\\, 40.) / 20.) - $f2) / $f3", x, y + 30, w, ins=6)
    lb = newobj("loadbang", x, y - 25, 60, outtype=["bang"])
    for k, q in enumerate((lo, by, power, one, kind), 1):
        m = message(" ".join("%d" % z if k == 5 else repr(float("%.10g" % z)) for z in q), x + k * 70, y, 65); connect(lb, 0, m, 0); connect(m, 0, v, k)
    return v

CTRL_PATH = {}     # control id -> (its name in the plugin, least, most, taper, its value -> plugin converter)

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
BAND = 5.5                                     # px, the coloured band of a modulated knob
# measured in a picture of Live: live.dial turns 300 degrees around a point 13.9 below its top, and Max's dial draws its slice with 0.757 of its
# box, so the box is larger than the disc. The knob's outline is drawn again over the slices, which hides their edge whatever its exact size
DIAL_DOWN, TRAVEL, SLICE, COVER_MORE = 1.4, 300, 34, 5

# the knobs that the matrix, the LFOs and the envelopes can move, in the order of kMeters in the plugin
METER_KNOBS = ["Tune", "Osc Level dB", "O2 Level dB", "O2 Semi", "Sub Level dB", "O1 Harmonics", "O1 Timbre", "O1 Morph", "O1 Aux", "Osc Phase",
               "Unison Phase", "Unison Detune", "Unison Blend", "Glide", "Spread",
               "Cutoff Hz", "Resonance", "Filter Drive", "Filter Env Amount", "Filter Key Track", "Filter Velocity",
               "F2 Cutoff", "F2 Resonance", "F2 Drive", "F2 Env", "F2 Key", "F2 Vel", "Drive", "Drive Tone", "Output", "Bell Gain"] + [
               "%s %s" % (_e, _n) for _e in ("Amp", "Filter", "Pitch") for _n in ("Attack", "Decay", "Sustain", "Release")] + ["Pitch Env Depth", "O2 FM", "O2 X-Mod", "O2 AM"]
METERS = {}                                    # name of the knob -> its band along the knob's edge (two slices), the knob, and its least, most and exponent

def knob(vst_name, short, mn, mx, init, taper, rect, unitstyle, units=None, exponent=1.0, big=False, vrange=None, label_src=None, saved_style=None, inf_at=None, whole=False, snap=None):
    rx, ry, rw, rh = rect
    cx, cy = rx + rw / 2.0, ry + 12.5 * rw / 39.0
    dsz = DISC * rw / 39.0
    add({"maxclass": "panel", "patching_rect": [10, 10, 20, 20], "presentation": 1,
         "presentation_rect": [round(cx - dsz / 2, 1), round(cy - dsz / 2, 1), round(dsz, 1), round(dsz, 1)],
         "background": 1, "ignoreclick": 1, "numinlets": 1, "numoutlets": 0, "shape": 1, "mode": 0,
         "rounded": int(dsz), "border": 2, "bordercolor": KNOBRING,
         "bgcolor": KNOB, "bgfillcolor_type": "color", "bgfillcolor_color": KNOB})
    x, y = pslot()
    if vst_name in METER_KNOBS:                # a band along the edge, from the knob's setting to where the modulation has it: Max's own dial, as
        # a slice from the start of the travel to the higher of the two, a black one over it to the lower (it starts a little earlier, or the
        # first one's edge would show), and a black middle
        psz = SLICE * rw / 39.0
        pie, cover = [add({"maxclass": "dial", "varname": _q + vst_name, "patching_rect": [x, y + 160, 40, 40], "presentation": 1,
             "presentation_rect": [round(cx - _z / 2, 1), round(cy - _z / 2, 1), round(_z, 1), round(_z, 1)], "ignoreclick": 1,
             "numinlets": 1, "numoutlets": 1, "outlettype": ["float"], "parameter_enable": 0, "mode": 2, "thickness": 100.0, "degrees": TRAVEL + _m, "size": _s,
             "bgcolor": NOFOCUS, "outlinecolor": NOFOCUS, "needlecolor": _c}) for _q, _z, _c, _m, _s in (("Pie ", psz, NOFOCUS, 0, 100.0), ("Cover ", psz + 1, KNOB, 2 * COVER_MORE, 10.0 * (TRAVEL + 2 * COVER_MORE)))]
        psz = dsz - 4 - 2 * BAND
        panel([round(cx - psz / 2, 1), round(cy - psz / 2, 1), round(psz, 1), round(psz, 1)], KNOB); boxes[-1]["box"].update(background=0, shape=1, rounded=int(psz) + 1)
        panel([round(cx - dsz / 2, 1), round(cy - dsz / 2, 1), round(dsz, 1), round(dsz, 1)], NOFOCUS); boxes[-1]["box"].update(background=0, shape=1, rounded=int(dsz), border=2, bordercolor=KNOBRING)
    d = add({"maxclass": "live.dial", "varname": vst_name,
             "patching_rect": [x, y, 44, 48], "presentation": 1, "presentation_rect": [rect[0], round(rect[1] - DIAL_DOWN, 1)] + list(rect[2:]),
             "numinlets": 1, "numoutlets": 2, "outlettype": ["", "float"], "parameter_enable": 1,
             "showname": 0, "shownumber": 0, "appearance": 0,
             "fontname": FONT, "fontsize": 9.0,
             "activedialcolor": [0.0, 0.0, 0.0, 0.0], "dialcolor": [0.0, 0.0, 0.0, 0.0],   # arc hidden: only the needle is drawn
             "activefgdialcolor": NOFOCUS, "fgdialcolor": NOFOCUS,     # and the dark track under it, which covered the knob's outline but for the bottom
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
    if snap: src, note = snap(src)             # a cutoff: outlet 0 while it has no scale, else its note goes to the label
    lab = value_label(src, rx, ry, rw, unitstyle, units, x + 130, y, inf_at, shared=not label_src and not snap)
    if snap: connect(note, 0, lab, 0); box_of(d)["value_label"] = lab
    if vst_name in METER_KNOBS: METERS[vst_name] = (pie, cover, d, mn, mx, exponent)     # see METERS below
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
    return own

# How long a menu's list can be. Live opens it over or under the menu. If it fits neither way, the list lies on the menu with the chosen line under
# the mouse, so letting go of the button (later than about 0.2 s) chooses that line and the list closes again. Measured in Live 13 on a screen
# of 1440 x 900: the height of a line, the room between a menu at y = 29 and the top of the screen, and that a list higher than the screen gets columns.
def check_list(name, count, fontsize, y, umenu=False):
    line = 2.2 * fontsize - 0.8 if umenu else 2.4 * fontsize - 3.6
    columns = math.ceil(count * line / 876)
    if math.ceil(count / columns) * line + 4 > 655 + y - 29: sys.exit("the list of %s is too long to open above it: use a smaller font" % name)

def menu(vst_name, short, items, init, rect, fontsize=10.0):
    check_list(vst_name, len(items), fontsize, rect[1] or 999)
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
def numbox(vst_name, short, mn, mx, init, rect, units, taper=0):
    x, y = pslot()
    n = add({"maxclass": "live.numbox", "varname": vst_name,
             "patching_rect": [x, y, 44, 15], "presentation": 1, "presentation_rect": rect,
             "numinlets": 1, "numoutlets": 2, "outlettype": ["", "float"], "parameter_enable": 1,
             "fontname": FONT, "fontsize": 9.0, "textjustification": 1,
             "bgcolor": DARKBTN, "activebgcolor": DARKBTN, "textcolor": TITLE, "activetextcolor": ORANGE,
             "tricolor": TITLE, "bordercolor": BORDER, "focusbordercolor": NOFOCUS, "triangle": 0,
             "saved_attribute_attributes": limit_automation(saved(vst_name, short, 0, mn, mx, init, 9 if units else 5, units, float(taper or 1)), vst_name)})
    wire_param(n, vst_name, mn, mx, taper, x, y)
    return n, x, y

def HUE_BOX(c): return {"bgcolor": c, "activebgcolor": c, "textcolor": INK, "activetextcolor": INK, "tricolor": INK}
def curve_box(vst_name, short, init, rect, is_decay, hue=SLATE):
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

def phase_button(vst_name, short, bx, by):
    # measured in Live: title caps span y 11.0..22.4; live.text draws its box ~1.5 px inside its rect
    toggle(vst_name, short, "", 0, [bx, 7.5, 18, 15.5], size=9.0, oncolor=hexc("E5483A"), ontext=hexc("FFFFFF"), offcolor=LOGO)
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

def knob_at(x, y, name, short, mn, mx, init, taper, caption, unitstyle, units=None, exponent=1.0, size=K, vrange=None, capsize=8.5, **kw):
    d = knob(name, short, mn, mx, init, taper, [x, y, size, size + 13], unitstyle, units, exponent, vrange=vrange, **kw)   # value text ~4 px under the disc   # taller box: value text sits below the disc
    if caption: label(caption, [x - 10, y + size - 5, size + 20, 13], size=capsize)   # just under the value text
    return d

MS = "%.1f ms"
LEVEL_EXP = 0.13790          # -60..+6 dB level knob with 0 dB at the centre
# Live writes a control's automation in the control's own unit style, so a control's value has to be the real one (Hz, dB),
# not a knob position that only the text under the knob turns into it.
def level_knob(x, y, name, short, init, caption):
    knob_at(x, y, name, short, -60, 6.0206, init, "db", caption, 98, exponent=LEVEL_EXP, saved_style=4)
PCT = None

def env_page(x, prefix, a_def, d_def, r_def, ac_def, dc_def, d_max, d_inf=False):
    """one tab of ENVELOPES: the four times and levels, and under them the curves of the attack, the decay and the release"""
    knob_at(x + 6, 52, prefix + " Attack", "Attack", 0, 2000, a_def, 3, "ATTACK", 9, MS, 3.0)
    knob_at(x + 6 + STEP, 52, prefix + " Decay",  "Decay", 1, d_max, d_def, 3, "DECAY", 9, MS, 3.0,
            inf_at=d_max if d_inf else None)
    knob_at(x + 6 + 2 * STEP, 52, prefix + " Sustain", "Sustain", 0, 100, 0, 0, "SUSTAIN", 5)
    knob_at(x + 6 + 3 * STEP, 52, prefix + " Release", "Release", 0, 5000 if prefix == "Pitch" else 10000, r_def, 3, "RELEASE", 9, MS, 3.0)
    for k, n, v in ((0, "Attack", ac_def), (1, "Decay", dc_def), (3, "Release", dc_def)):      # under SUSTAIN: PITCH has its DEPTH there
        curve_box("%s %s Curve" % (prefix, n), n[0] + " Crv", v, [x + 10 + k * STEP, 103, 30, 22], n != "Attack", ENV_HUES[["Amp", "Filter", "Pitch", "Mod"].index(prefix)])

# background
PW = 100          # PRESET module width (the last one, after OUT)
DRIVE_W = 98         # wide enough for the longest name in its menu
OUT_X = 332 + DX + DRIVE_W
PRESET_X = OUT_X + 72
ROW1_Y, ROW2_Y = 50, 105
CAP2 = ROW2_Y + K - 5           # y of the second-row captions (same as knob captions)
NOT_IN_PRESETS = ["Note Delay", "Preset Slot"]   # device controls, not part of the sound (fold_module adds its buttons)
BGPANEL = panel([0, 0, 100, H], BG)            # widened below, once all fold modules are known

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

# 1 ── OSC1 and OSC2, one tab each; the tabs are the title. OSC2 plays what OSC1 plays (shape, knobs, unison) and has only a level, a
# tuning above OSC1's, hard sync to OSC1, FM, X-MOD and AM. OSC1: wave menu, LEVEL / TUNE / VEL over SUB / PHASE, toggles along the bottom. While the wave is one of the Plaits models
# ("P ..."), its four controls take the places of three knobs and the empty one: HARM for VEL, TIMBRE for SUB, MORPH for PHASE, and
# AUX. The three keep their values and go on working out of sight. While it is SFZ, the empty place has the button that loads a
# file, the title bar shows the file's name, and PHASE (where in the samples a note starts) is called START.
x = 4; w = 132
O0, O1, O2 = x + 6, x + 6 + STEP, x + 6 + 2 * STEP
KEY_Y = CAP2 + 12
section("", x, w, ENV_HUES[2])
OTAB = page_tab("Osc Tab", "Osc Tab", ["OSC1", "OSC2"], [x + 5, 7, 66, 16])
_a = len(boxes)
WAVEM = menu("Wave", "Wave", WAVES, 0, [x + 6, 29, w - 42, 17], fontsize=8.0)     # 8: see check_list
stepper(WAVEM, len(WAVES), [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])
level_knob(O0, ROW1_Y, "Osc Level dB", "Level", 0, "LEVEL")   # silence .. 0 dB (centre) .. +6 dB
knob_at(O1, ROW1_Y, "Tune", "Tune", -12, 12, 0, 0, "TUNE", 97, "%.2f st", saved_style=9)      # semitones, the decimals are cents
# bottom row: sub wave, one octave down (SQR / SINE)
cycle_box("Sub Wave", "SubWave", ["Square", "Sine"], ["SQR", "SINE"], 1, [O0, KEY_Y, 39, 12], 3400, 700)
_b = len(boxes)
knob_at(O2, ROW1_Y, "Velocity Sens", "Vel", 0, 100, 50, 0,  "VEL", 5)
level_knob(O0, ROW2_Y, "Sub Level dB", "Sub", -60, "SUB")
knob_at(O1, ROW2_Y, "Osc Phase", "Phase", 0, 360, 0, 0, "PHASE", 96, "%.0f", saved_style=9)     # 0 = free running, 1 = 0 degrees, 2 = 1 degree ...
_c = len(boxes)
for _n, _s, _i, _cx, _cy, _t in (("Harmonics", "Harmo", 50, O2, ROW1_Y, "HARM"), ("Timbre", "Timbre", 50, O0, ROW2_Y, "TIMBRE"),
                                 ("Morph", "Morph", 50, O1, ROW2_Y, "MORPH"), ("Aux", "Aux", 0, O2, ROW2_Y, "AUX")):
    knob_at(_cx, _cy, "O1 " + _n, "O1 " + _s, 0, 100, _i, 0, _t, 5)
_d = len(boxes)
label("START", [O1 - 10, ROW2_Y + K - 5, K + 20, 13], size=8.5)
SFBTN = add({"maxclass": "live.text", "varname": "SFZ Load", "mode": 0, "text": "LOAD", "texton": "LOAD",
             "patching_rect": [3400, 1000, 40, 18], "presentation": 1, "presentation_rect": [O2, ROW2_Y + 5, 39, 18],
             "numinlets": 1, "numoutlets": 2, "outlettype": ["", ""], "parameter_enable": 0, "fontname": FONT, "fontsize": 9.0,
             "bgcolor": ORANGE, "activebgcolor": ORANGE, "bgoncolor": SLATE, "activebgoncolor": SLATE, "textcolor": INK, "textoffcolor": INK,
             "activetextcolor": INK, "activetextoncolor": INK, "bordercolor": BORDER, "rounded": 0})
SFSTAT = label("NO FILE", [O2 - 5, ROW2_Y + K - 14, 50, 13], size=8.0)
_e = len(boxes)
SFNAME = label("", [x + 73, TOP + 5, w - 77, 13], size=8.0, color=INK, just=2)
_own, _pl, _sf = at_home(shown(_b, _c)), at_home(shown(_c, _d)), at_home(shown(_d, _e))
_g = len(boxes)
# 1-SHOT (orange = key releases are ignored: the amp envelope's decay ends each note)
toggle("Ignore Note Off", "1-Shot", "1-SHOT", 0, [O2, KEY_Y, 39, 12], size=8.0, offcolor=SLATE)
_both = at_home(shown(_a, _b)) + at_home(shown(_g))
_f = len(boxes)
level_knob(O0, ROW1_Y, "O2 Level dB", "O2 Level", -60, "LEVEL")
knob_at(O1, ROW1_Y, "O2 Semi", "O2 Semi", -12, 12, 0, 0, "SEMI", 9, "%.0f st", whole=True)
knob_at(O2, ROW1_Y, "O2 Cents", "O2 Cents", -100, 100, 0, 0, "CENTS", 9, "%.0f ct")
knob_at(O0, ROW2_Y, "O2 FM", "O2 FM", 0, 100, 0, 0, "FM", 5)                 # osc 1 moves osc 2's frequency
knob_at(O1, ROW2_Y, "O2 X-Mod", "O2 XMod", 0, 100, 0, 0, "X-MOD", 5)         # osc 2 moves osc 1's, also with LEVEL at -inf
knob_at(O2, ROW2_Y, "O2 AM", "O2 AM", 0, 100, 0, 0, "AM", 5)                 # osc 1 moves osc 2's level
toggle("O2 Sync", "O2 Sync", "SYNC TO OSC1", 0, [x + 6, KEY_Y, w - 12, 12], size=8.0, offcolor=SLATE)
_two = at_home(shown(_f))
WAVE_SFZ = WAVES.index("SFZ")
chooser([OTAB, WAVEM], "($i1 == 0) * (1 + ($i2 >= %d) + ($i2 == %d))" % (WAVES.index("P VA + Filter"), WAVE_SFZ),
        [_two, _both + _own, _both + _pl, _both + [q for q in _own if q[0].get("text") != "PHASE"] + _sf], start=1)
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
wire_param(_nd, "Song Delay", 0, 20, 0, _ndx, _ndy + 700, refresh=False)       # the LFOs follow the song: they wait as long as the notes
connect(REFRESH, 0, _nd, 0)                   # re-send the saved delay on load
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

DETUNES = ["Off", "4 Bars", "2 Bars", "1 Bar", "1/2D", "1/2", "1/4D", "1/2T", "1/4", "1/8D", "1/4T", "1/8", "1/16D", "1/8T",
           "1/16", "1/16T", "1/32"]   # same order as kDetuneNames in the plugin

# 1c ── UNISON: up to 7 copies of osc 1, and as many of osc 2. PHASE is the angle from each copy to the next; DETUNE works in the Detune and
# Drift modes, RATE in Beat Sync. The menu has the same order as kUniModeNames in the plugin.
x = 140; w = 132
section("UNISON", x, w, ENV_HUES[0])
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
x = 276; w = 91
section("PLAY", x, w, ENV_HUES[3])
menu("Play Mode", "Play", ["Legato", "Retrig", "Poly"], 0, [x + 6, 29, w - 12, 17], fontsize=9.0)
knob_at(x + 5,        ROW1_Y, "Glide",  "Glide", 0, 2000, 0, 3, "GLIDE", 9, MS, 3.0)
knob_at(x + 5 + STEP, ROW1_Y, "Spread", "Spread", 0, 100, 0, 0, "SPREAD", 5)
label("POLY VOICES", [x + 6, 110, w - 12, 13], size=8.5)
menu("Poly Voices", "Poly", ["%d Voices" % _n for _n in range(2, 9)], 6, [x + 6, 123, w - 12, 17], fontsize=9.0)
toggle("Glide Mode", "Glide All", "GLIDE ALL", 0, [x + 6, KEY_Y, w - 12, 12], size=8.0, offcolor=SLATE)

# 2 ── FILTER: two filters with the same controls, one tab each; model, slope and LP / BP / HP in one menu
x = 192 + DX; w = 132
C0, C1, C2 = x + 6, x + 6 + STEP, x + 6 + 2 * STEP          # same spacing as OSC
section("FILTER", x, w, ENV_HUES[1])
FMODELS = ["Moog 12", "Moog 24", "TB-303", "TB-303 JC", "Juno-60 12", "Juno-60 24", "Juno-106", "SH-101", "MS-20"]   # grouped by machine
FTYPES = ["Off"] + [m + " " + t for t in ("LP", "BP", "HP") for m in FMODELS] + [
         "Flanger +", "Flanger -", "Phaser 4", "Phaser 8", "Comb +", "Comb -", "Vowel Low", "Vowel High", "Notch", "Peak", "Ring Mod", "Bitcrush", "Disperser"]
# same order as kFilterModeNames and kFxNames in the plugin
FTAB = page_tab("Filter Tab", "Flt Tab", ["1", "2"], [x + 74, 7, w - 79, 16])
VST_NAMES.update({"Filter Type": "Filter Mode", "F2 Type": "F2 Mode"})   # "Filter Mode" up to 1.8.0, when the list had another order
CUTOFF_DEF = 112.468                          # 25 % on the Moog's knob
# Scale snap: a click on the word CUTOFF, or on the value over it, opens a menu with the key (one for both filters) and the scale (one for each). The plugin does the snapping, after the
# LFOs, the envelopes and everything else; the device keeps the choice in three hidden controls, and shows the knob's note in place of Hz.
# A right-click on the knob itself can't open it: Live keeps that click for its own menu (automation, MIDI mapping).
_sh = (Path(__file__).resolve().parent.parent / "plugins/MONO/MonoScales.hpp").read_text()
SCALES = [(g, n, sum(1 << i for i, c in enumerate(b) if c != ".")) for g, n, b in re.findall(r'^    \{ "([^"]*)",\s*"([^"]+)",\s*(?:0|scaleBits\("([x.]{12})"\)) \},$', _sh, re.M)]
KEYS = re.findall(r'"([^"]+)"', re.search(r"kKeyNames\[12\] = \{(.*?)\}", _sh).group(1))
if len(KEYS) != 12 or len(SCALES) != _sh.count("    { \""): sys.exit("can't read the scales in MonoScales.hpp")
def hidden_menu(*a):
    m = menu(*a, [0, 0, 60, 16], fontsize=9.0)
    box_of(m)["presentation"] = 0; del box_of(m)["presentation_rect"]
    return m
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
    rows, titles, heads, at = ["CUTOFF", SCALES[0][1], "KEY (BOTH FILTERS)"] + KEYS, [2], [], None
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
    """for the knob's label: Hz while there is no scale, else the name of the note the plugin takes (ScaleSnap), with Live's octaves (C3 = 60)"""
    def snap(src):
        X, Y = 7450 + f * 900, 3000
        def o(text, dy, dx=0, w=110, ins=1, outs=1, outtype=None): return newobj(text, X + dx, Y + dy, w, ins=ins, outs=outs, outtype=outtype)
        # the scale's notes as bits, turned to the key
        n1 = o("+ 1", 0, w=40, ins=2, outtype=["int"]); nt = o("t b i", 25, w=40, outs=2, outtype=["bang", "int"]); ms = message(" ".join(str(b) for _, _, b in SCALES), X, Y + 50, 200)
        nh = o("zl nth 1", 75, w=60, ins=2, outs=2); mk = o("pak 0 0", 100, w=60, ins=2)
        rot = o("expr (($i1 << $i2) | ($i1 >> (12 - $i2))) & 4095", 125, w=240, outtype=["int"])
        connect(SCALESEL[f], 0, n1, 0); connect(n1, 0, nt, 0); connect(nt, 1, nh, 1); connect(nt, 0, ms, 0); connect(ms, 0, nh, 0)
        connect(nh, 0, mk, 0); connect(SCALEKEY, 0, mk, 1); connect(mk, 0, rot, 0)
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
for _f in range(2):
    _fn = (lambda a, b: b) if _f else (lambda a, b: a)
    _a = len(boxes)
    _fm = menu(_fn("Filter Type", "F2 Type"), _fn("Filter", "Filter 2"), FTYPES, 0 if _f else 1, [x + 6, 29, w - 42, 17], fontsize=8.0)
    stepper(_fm, len(FTYPES), [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])
    if _f: _cd = knob_at(C0, ROW1_Y, "F2 Cutoff", "F2 Cutoff", 20, 20000, 1000, 1, None, 3, exponent=4.0, snap=scale_note(1))
    else:  _cd = knob_at(C0, ROW1_Y, "Cutoff Hz", "Cutoff", 5, 20000, CUTOFF_DEF, 1, None, 3, exponent=4.0, vrange=(4, 20000), snap=scale_note(0))
    scale_menu(_f, _cd, "CUTOFF")
    knob_at(C1, ROW1_Y, _fn("Resonance", "F2 Resonance"),        _fn("Res", "F2 Res"), 0, 100, _fn(50, 0), 0,   "RES", 5)
    knob_at(C0, ROW2_Y, _fn("Filter Env Amount", "F2 Env"),      _fn("Env", "F2 Env"), 0, 96, _fn(48, 0), 0,    "ENV", 7)
    knob_at(C2, ROW1_Y, _fn("Filter Drive", "F2 Drive"),         _fn("FDrive", "F2 Drive"), 0, 24, 0, 0,        "DRIVE", 4)
    knob_at(C1, ROW2_Y, _fn("Filter Velocity", "F2 Vel"),        _fn("Vel", "F2 Vel"), 0, 100, 0, 0,            "VEL", 5)
    knob_at(C2, ROW2_Y, _fn("Filter Key Track", "F2 Key"),       _fn("KeyTrk", "F2 KeyTrk"), 0, 100, 0, 0,      "KEYTRK", 5)
    _pg = at_home(shown(_a))
    chooser([FTAB], "$i1 == %d" % _f, [[], _pg], start=0 if _f else 1)
# how they are connected: 1 into 2, or side by side. A filter that is Off changes nothing either way
VST_NAMES["Filter Route"] = "Filt Route"
cycle_box("Filter Route", "Flt Route", ["Serial", "Parallel"], ["SERIAL: 1 INTO 2", "PARALLEL: 1 + 2"], 0, [x + 6, KEY_Y, w - 12, 12], 4200, 700)

# 3 ── DRIVE (own module): knob on top, type and position menus below
section("PRESET", PRESET_X, PW)                 # what is in it comes further down, with the preset code
x = 328 + DX; w = DRIVE_W
section("DRIVE", x, w, ENV_HUES[0])
dt = menu("Drive Type", "DrvType", ["Tanh", "Diode", "Tube", "Tape", "Fuzz", "Scream", "Trafo", "Hard", "Fold", "Rect", "Decapitator"], 0, [x + 6, 29, w - 42, 17], fontsize=9.0)
stepper(dt, 11, [x + w - 34, 29, 14, 17], [x + w - 19, 29, 14, 17])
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

# 5 ── OUT module: VOL over REMOVE MUD, phase in the header
x = OUT_X; w = 68
OK_ = x + (w - K) / 2.0
section("OUT", x, w, ENV_HUES[2])
knob_at(OK_, ROW1_Y, "Output", "Vol", -24, 12, 0, 0, "VOL", 4)
phase_button("Output Phase", "OPhase", x + 45, 9.5)
# bell fixed at the plugin defaults (300 Hz, Q 1); only the cut depth is exposed
knob_at(OK_, ROW2_Y, "Bell Gain", "Mud", -24, 0, 0, 0, "MUD", 4)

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

MOD_DESTS = ["Off", "Pitch", "Osc Level", "Sub Level", "Cutoff", "Resonance", "Filter Drive", "Filter Env", "Filter Decay", "Drive", "Drive Tone",
             "Amp Decay", "Volume", "Uni Phase", "Uni Detune", "Uni Blend", "Harmonics", "Timbre", "Morph", "Aux", "Osc Phase", "Glide",
             "Filter Key", "Filter Vel", "Mud", "Amp Attack", "Flt Attack", "Pit Attack", "Pit Decay", "Pitch Depth",
             "Amp A Curve", "Amp D Curve", "Flt A Curve", "Flt D Curve", "Pit A Curve", "Pit D Curve", "Amp Sustain", "Amp Release", "Flt Sustain",
             "Flt Release", "Pit Sustain", "Pit Release", "Spread", "Cutoff 2", "Resonance 2", "Flt 2 Drive", "Flt 2 Env", "Flt 2 Key", "Flt 2 Vel", "Wave",
             "Osc 2 Level", "Osc 2 Tune", "Osc 2 FM", "Osc X-Mod", "Osc 2 AM", "Amp R Curve", "Flt R Curve", "Pit R Curve", "Env Time", "LFO Time"]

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
env_page(x, "Amp", 0.5, 2000, 0, 0, -50, 10000, d_inf=True)   # decay 10 s = inf (holds)
_first.append(len(boxes)); _redraw.append(len(curve_redraws))
env_page(x, "Filter", 0.5, 200, 200, 0, 50, 10000)
_first.append(len(boxes)); _redraw.append(len(curve_redraws))
env_page(x, "Pitch", 0, 60, 60, 0, 60, 5000)
knob_at(x + 6 + 2 * STEP, ROW2_Y, "Pitch Env Depth", "Depth", -48, 48, 0, 0, "DEPTH", 7)
_first.append(len(boxes)); _redraw.append(len(curve_redraws))
# MOD: an envelope for any destination, here and (as the source Mod Env) in the rows of the mod matrix
VST_NAMES.update({"Mod Attack Curve": "Mod A Curve", "Mod Decay Curve": "Mod D Curve", "Mod Env To": "Mod Env Dst", "Mod Env Amount": "Mod Env Amt"})
env_page(x, "Mod", 0.5, 500, 200, 0, 50, 10000)
label("TO", [x + 6, 146, 20, 13], size=8.5, just=0)                                           # the row below the curves: where to, and how much
menu("Mod Env To", "MEnv Dst", MOD_DESTS, 0, [x + 26, 145, 98, 16], fontsize=9.0)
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

def action_menu(title, items, rect):
    """a menu of things to do: item 0 is its title, and it shows the title again after each choice. Returns the box whose
    outlets 0, 1, ... bang for items[0], items[1], ..."""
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
    connect(m, 0, t, 0); connect(t, 1, sel, 0); connect(t, 0, s0, 0); connect(s0, 0, m, 0)
    return sel, X

# 5 ── LFO 1..8, one tab each: a drawn shape, its settings, and an amount for the one knob it moves. They run inside
# the plugin (Engine::render in MonoDSP.hpp); the device only sends what is edited, never the modulation.
# The editor is Max's [function], one for all eight: it shows the LFO of the tab. A point is one whole number, the plugin's own
# parameter value (lfoPack): 0 = no point, else 1 + (x in 1/768 of the width) * 2121 + (y in %) * 21 + (curve in tenths) + 10.
# Each LFO's 32 points are one list. It is kept with the set by a pattr, and with the presets beside the LFO's other values.
LFOS, LFO_POINTS, LFO_POINT_MAX = 8, 32, 1631049
LFO_RATES = ["8 Bars", "4 Bars", "2 Bars", "1 Bar", "1/2D", "1/2", "1/4D", "1/2T", "1/4", "1/8D", "1/4T", "1/8", "1/16D", "1/8T",
             "1/16", "1/16T", "1/32", "0.1 Hz", "0.25 Hz", "0.5 Hz", "1 Hz", "2 Hz", "4 Hz", "6 Hz", "10 Hz"]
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
    ("Sine", [(k, .5 - .5 * __import__("math").cos(__import__("math").pi * k / 8)) for k in range(17)]),
    ("Triangle", [(0, 0), (8, 1), (16, 0)]),
    ("Saw Up", [(0, 0), (16, 1)]),
    ("Saw Down", [(0, 1), (16, 0)]),
    ("Square", [(0, 1), (8 - EDGE, 1), (8, 0), (16 - EDGE, 0)]),
    ("Swell", [(0, 0), (12, 1, .5), (16, 0, -.4)]),
    ("Pluck", [(0, 1), (16, 0, -.6)]),
]
LFO_DEFAULT = lfo_shape([(0, 0), (8, 1), (16, 0)])        # as in kParamInfo

w = 300
x = fold_module("LFO", "LFOs Open", "LFO Open", w)
section("LFO", x, w)
EW = 288                                       # the editor, and the settings below it
LTAB = page_tab("LFO Tab", "LFO Tab", [str(_k + 1) for _k in range(LFOS)], [x + 44, 7, EW - 38, 18])
LHUE = hue_tabs(LTAB, LFO_HUES, [x + 44, 7, EW - 38, 18])
label("CLICK: ADD   SHIFT: DELETE   ALT: CURVE", [x + 126, 151, 170, 12], size=7.5, just=2, color=hexc("5E5E5A"))
panel([x + 5, 27, EW + 2, 74], BORDER)
LFN = add({"maxclass": "function", "varname": "LFO Editor", "patching_rect": [12000, 1300, 250, 60], "presentation": 1,
           "presentation_rect": [x + 6, 28, EW, 72], "numinlets": 1, "numoutlets": 4, "outlettype": ["float", "", "", "bang"],
           "parameter_enable": 0, "domain": 16.0, "range": [0.0, 1.0], "mode": 1, "classic_curve": 1, "clicksustain": 0, "autosustain": 0,
           "legend": 1, "grid": 3, "gridstep_x": 1.0, "gridstep_y": 0.25, "snap2grid": 0, "pointsize": 4.0, "linethickness": 1.5,
           "fontname": FONT, "fontsize": 8.0, "bgcolor": DARKBTN, "gridcolor": hexc("5A5A58"), "linecolor": LFO_HUES[0], "textcolor": TITLE})
for _k, _c in enumerate(LFO_HUES):
    _m = message("linecolor %g %g %g 1." % tuple(_c[:3]), 12300 + _k * 130, 1300, 120); connect(LHUE, _k, _m, 0); connect(_m, 0, LFN, 0)
LSEL, LSX = action_menu("SHAPES", [q for q, _ in LFO_PRESETS], [x + 6, 104, 70, 16])
# GRID: the lines in the editor, and what SNAP pulls the points to
NOT_IN_PRESETS += ["LFO Grid", "LFO Snap"]
LFO_GRIDS = [4, 6, 8, 12, 16, 24, 32]
label("GRID", [x + 128, 105, 28, 13], size=8.0, just=0)
LROT = [x + 81, x + 102]                       # the arrows that turn the shape: see below
LGRID = add({"maxclass": "live.menu", "varname": "LFO Grid", "patching_rect": [12000, 40, 60, 15], "presentation": 1,
             "presentation_rect": [x + 154, 104, 38, 16], "numinlets": 1, "numoutlets": 3, "outlettype": ["", "", "float"], "parameter_enable": 1,
             "fontname": FONT, "fontsize": 9.0, "bgcolor": SLATE, "activebgcolor": SLATE, "bgfillcolor_type": "color", "bgfillcolor_color": SLATE,
             "textcolor": INK, "activetextcolor": INK, "tricolor": INK, "arrowcolor": INK, "bordercolor": BORDER, "focusbordercolor": NOFOCUS,
             "saved_attribute_attributes": saved("LFO Grid", "Grid", 2, 0, len(LFO_GRIDS) - 1, LFO_GRIDS.index(16), 0, enum=[str(_g) for _g in LFO_GRIDS])})
boxes[-1]["box"]["saved_attribute_attributes"]["valueof"]["parameter_invisible"] = 1
LSNAP = add({"maxclass": "live.text", "varname": "LFO Snap", "mode": 1, "text": "SNAP", "texton": "SNAP",
             "patching_rect": [12100, 40, 40, 18], "presentation": 1, "presentation_rect": [x + 196, 104, 40, 16],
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
_SET = (("RATE", 52), ("MODE", 58), ("DEPTH", 40), ("DELAY", 43), ("RISE", 43), ("SMOOTH", 40))       # and BIPOLAR: x of each in _SX
_SX, _q = [], x + 6
for _t, _w in _SET:
    label(_t, [_q - 4, 124, _w + 8, 12], size=8.0); _SX.append((_q, _w)); _q += _w + 2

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
LRED = newobj("sel " + " ".join(str(_k + 1) for _k in range(LFOS)), LX + 1100, LY + 50, 120, outs=LFOS + 1, outtype=["bang"] * LFOS + [""])   # another tab: draw its points

# ---- the eight LFOs
# what each LFO moves (kLfoWires in the plugin): name, most, unit, what the line at the bottom says, and the amount's place in the LFO's
# list (the places are from 1.6.0, whose LFOs had thirty amounts each: its presets keep what still fits. Place 2 was the phase)
LFO_KNOBS = [("O1 Level", 100, None, "THE LEVEL", 1), ("O1 Harm", 100, None, "HARM (P WAVES)", 2), ("O1 Timbre", 100, None, "TIMBRE (P WAVES)", 3),
             ("O1 Morph", 100, None, "MORPH (P) OR PHASE", 4), ("O1 Aux", 100, None, "AUX (P WAVES)", 5), ("F1 Cutoff", 96, "%.0f st", "CUTOFF 1", 18),
             ("F1 Reso", 100, None, "RES 1", 19), ("F1 Env", 96, "%.0f st", "ENV OF FILTER 1", 21)]
LFO_NV = 7 + 30                                # places in an LFO's list for its Live controls. LFO_KNOBS says which are used
def lfo_page(pg, which):
    """boxes in view while the LFO panel is open and which (of $i1, the tab) is true"""
    others = folds[:-1]                        # the panels to the left of this one can be open or closed
    st = [[]] + [[(b, [r[0] - x + COLLAPSED_W + sum(f["w"] for i, f in enumerate(others) if s >> i & 1)] + r[1:]) for b, r in pg] for s in range(1 << len(others))]
    chooser([LTAB, folds[-1]["button"]] + [f["button"] for f in others], "(%s) * $i2 * (1 + %s)" % (which, " + ".join("$i%d * %d" % (i + 3, 1 << i) for i in range(len(others)))), st)
lfo_ctrls = []                                 # their ids, for the preset code
LFO_GATES = []                                 # per LFO: the gate its points go through, closed together with CGATE
FAST = newobj("t l l", 13000, 3000, 40, outs=2)     # an LFO's stored controls (LFO_NV places, the LFO, the place of its amount) -> the plugin, see below the loop
FAST_WAYS, FAST_NAMES = {}, {}
LFO_RECALL, LFO_FAST, LFO_SAVE, LFO_LIST = [], [], [], []       # per LFO: takes a stored list (main thread; MIDI thread), takes a number and gives it back
                                               # with the 69 values behind it (from LFO_LIST)
LFO_PAT = []
LFO_KEEP = {}                                  # an LFO's points -> a bang into this gives them once more, to the plugin only
LFO_NEW = []                                   # per LFO: a bang, and its next list is sent even if it was the last one
LFO_OPEN = []                                  # per LFO: gives its points while its tab is chosen
LFO_DEFAULTS = []
for l in range(LFOS):
    X, Y = 14000 + l * 1700, 1400
    _n = "L%d " % (l + 1)
    _a = len(boxes); ids = []
    _r = lambda k, wd=None: [_SX[k][0], 137, _SX[k][1], 16]
    ids.append(menu(_n + "Rate", _n + "Rate", LFO_RATES, LFO_RATES.index("1 Bar"), _r(0), fontsize=8.5))
    ids.append(menu(_n + "Mode", _n + "Mode", LFO_MODES, 0, _r(1), fontsize=8.5))
    _ri = numbox(_n + "Rise", _n + "Rise", 0, 5000, 0, _r(4), "%.0f ms", 3)[0]
    ids += [_ri, numbox(_n + "Delay", _n + "Delay", 0, 5000, 0, _r(3), "%.0f ms", 3)[0], numbox(_n + "Smooth", _n + "Smooth", 0, 500, 0, _r(5), "%.0f ms", 3)[0]]
    # off: the shape goes from 0 up to the amount; on: half of it below, half above
    ids.append(toggle(_n + "Bipolar", _n + "Bipolar", "BIPOLAR", 0, [x + 240, 104, 54, 16], size=8.0, offcolor=SLATE, oncolor=LFO_HUES[l]))
    _t, _m, _u, _cap, _p0 = LFO_KNOBS[l]
    label("LFO %d MOVES %s" % (l + 1, _cap), [x + 6, 151, 140, 12], size=7.5, just=0)
    ids.append(numbox(_n + _t, _n + _t, -_m, _m, 0, _r(2), _u)[0]); box_of(ids[-1]).update(HUE_BOX(LFO_HUES[l]))
    _at = [0, 1, 3, 4, 5, 6, 7 + _p0]          # the place of each control in the LFO's list
    NOT_IN_PRESETS += [q["box"]["varname"] for q in boxes[_a:] if q["box"].get("parameter_enable")]
    lfo_ctrls.append(ids)
    _pg = at_home(shown(_a))
    lfo_page(_pg, "$i1 == %d" % l)
    # (chooser leaves them parked: the panel is closed in the file)
    # the points: a list, sent to the plugin, kept, and drawn while the tab shows this LFO
    PK = newobj("pack " + " ".join(map(str, LFO_DEFAULT)), X, Y + 100, 400, ins=LFO_POINTS)
    PT = newobj("t l l l l", X, Y + 130, 70, outs=4)
    PG = newobj("gate 1 1", X, Y + 160, 60, ins=2)                # closed while a program change updates the panel
    PV = newobj("vexpr $i1 / %d." % LFO_POINT_MAX, X, Y + 190, 140)
    PU = list_to_plugin(X, Y + 220, 1, _n + "P%02d")
    connect(EOUT, l, PK, 0); connect(TRIG, 0, PK, 0); connect(PK, 0, PT, 0); connect(PT, 0, PG, 1); connect(PG, 0, PV, 0); connect(PV, 0, PU, 0)
    POPEN = newobj("== %d" % (l + 1), X + 500, Y + 60, 50, ins=2, outtype=["int"])
    PDG = newobj("gate 1 %d" % (l == 0), X + 500, Y + 160, 60, ins=2)
    PREG = newobj("zl reg", X + 700, Y + 130, 60, ins=2, outs=2)
    connect(PT, 1, PDG, 1); connect(PT, 3, PREG, 1); connect(LCUR, 0, POPEN, 0); connect(POPEN, 0, PDG, 0)
    LFO_OPEN.append(PDG); connect(LRED, l, PREG, 0); connect(PREG, 0, PDG, 1); connect(PDG, 0, DG, 1); connect(PDG, 0, LFQ, 0)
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
    # a stored list -> the plugin, on the MIDI thread, unless it is what the plugin was sent last (see PRESETS: program change)
    FT = newobj("t l l", X + 900, Y + 800, 60, outs=2)
    FC = newobj("zl compare", X + 1050, Y + 850, 70, ins=2, outs=2, outtype=["int", ""])
    FN = newobj("== 0", X + 1050, Y + 875, 40, ins=2, outtype=["int"])
    FG = newobj("gate 1 0", X + 900, Y + 900, 60, ins=2)
    FL = newobj("t l l", X + 900, Y + 925, 60, outs=2)
    FS = newobj("zl slice %d" % LFO_NV, X + 900, Y + 950, 80, ins=2, outs=2)
    FU = newobj("append %d %d" % (l + 1, 7 + _p0), X + 900, Y + 975, 80)          # to all the LFOs' FAST, below
    FX = message("-1", X + 1200, Y + 825, 30)                      # something else was sent since: compare with nothing
    connect(FT, 1, FC, 0); connect(FC, 0, FN, 0); connect(FN, 0, FG, 0); connect(FT, 0, FG, 1); connect(FG, 0, FL, 0)
    connect(FL, 1, FC, 1); connect(FL, 0, FS, 0); connect(FS, 1, PV, 0); connect(FS, 0, FU, 0); connect(FU, 0, FAST, 0)
    for k, i in zip(_at, ids):
        FAST_WAYS[k] = CTRL_PATH[i][1:4]; FAST_NAMES[k] = CTRL_PATH[i][0][3:]; assert CTRL_PATH[i][0][:3] == _n
        connect(i, 0, FX, 0)
    LFO_KEEP[PK] = newobj("zl reg", X + 300, Y + 130, 50, ins=2, outs=2); connect(PT, 3, LFO_KEEP[PK], 1); connect(LFO_KEEP[PK], 0, PG, 1)
    connect(PG, 0, FX, 0); connect(FX, 0, FC, 1); LFO_NEW.append(FX)
    LFO_GATES.append(PG)
    LFO_FAST.append(FT)
# FAST: all places are normalized at once, then those that this LFO has go out: its settings, and its one amount
_x, _y = 13000, 3000
_v = normalizer(_x, _y + 60, 600, [FAST_WAYS.get(k, (0, 1, 0)) for k in range(LFO_NV)]); _s = newobj("zl slice %d" % LFO_NV, _x, _y + 25, 80, ins=2, outs=2); _s2 = newobj("zl slice %d" % LFO_NV, _x + 700, _y + 25, 80, ins=2, outs=2)
_u = newobj("unpack 0 0", _x + 760, _y + 50, 70, outs=2, outtype=["int", "int"]); _f = newobj("listfunnel 0", _x, _y + 120, 90, outtype=["list"]); _t = newobj("t l l", _x, _y + 145, 40, outs=2)
_ok = newobj("expr ($i1 < 7 && $i1 != 2) || $i1 == $i3 + 0 * $i2", _x + 100, _y + 170, 230, ins=3, outtype=["int"]); _g = newobj("gate 1 0", _x, _y + 195, 60, ins=2)
_u2 = newobj("unpack 0 0.", _x, _y + 220, 70, outs=2, outtype=["int", "float"]); _nm = newobj("zl lookup", _x, _y + 245, 70, ins=2, outs=2)
_sy = newobj("tosymbol", _x, _y + 270, 60); _sp = newobj("sprintf symout L%d %s", _x, _y + 320, 150, ins=2); _p = newobj("pack s 0.", _x, _y + 345, 60, ins=2); _sb = newobj("t b s", _x, _y + 295, 40, outs=2, outtype=["bang", ""]); _l = newobj("i 1", _x + 60, _y + 295, 40, ins=2, outtype=["int"])
_lb = newobj("loadbang", _x + 200, _y + 220, 60, outtype=["bang"]); _nl = message(" ".join('"%s"' % FAST_NAMES.get(k, "none") for k in range(LFO_NV)), _x + 200, _y + 245, 300)
connect(_lb, 0, _nl, 0); connect(_nl, 0, _nm, 1)
connect(FAST, 1, _s2, 0); connect(_s2, 1, _u, 0); connect(_u, 1, _ok, 2); connect(_u, 0, _l, 1); connect(FAST, 0, _s, 0); connect(_s, 0, _v, 0); connect(_v, 0, _f, 0); connect(_f, 0, _t, 0)
connect(_t, 1, _ok, 0); connect(_ok, 0, _g, 0); connect(_t, 0, _g, 1); connect(_g, 0, _u2, 0); connect(_u2, 1, _p, 1); connect(_u2, 0, _nm, 0); connect(_nm, 0, _sy, 0)
connect(_sy, 0, _sb, 0); connect(_sb, 1, _sp, 1); connect(_sb, 0, _l, 0); connect(_l, 0, _sp, 0); connect(_sp, 0, _p, 0); connect(_p, 0, VST, 0)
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
for _k, _t in enumerate(("◀", "▶")):
    _b = add({"maxclass": "live.text", "varname": "LFO Turn " + ("Left", "Right")[_k], "mode": 0, "text": _t, "texton": _t,
              "patching_rect": [RX_ + _k * 100, RY_ - 90, 30, 18], "presentation": 1, "presentation_rect": [LROT[_k], 104, 19, 16],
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
# the line's curve as the exponent the plugin and [function] use, and the curves of its two parts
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

# 6 ── MOD MATRIX, the last panel: six rows of source, destination and amount. All of it runs inside the plugin (Engine::render in MonoDSP.hpp): the
# device only sends these settings when they change, never the modulation. The LFOs have a panel and destinations of their own.
# The menus have the same order as kModSrcNames and kModDstNames (tools/check_mod_menus.py).
MOD_SOURCES = ["Off", "Amp Env", "Filter Env", "Pitch Env", "Velocity", "Key", "Random", "Mod Wheel", "Pressure", "Slide", "Mod Env"]
w = 188
x = fold_module("MOD", "Mod Matrix Open", "Mod Open", w)
section("MOD MATRIX", x, w)
M0, M1, M2 = x + 6, x + 70, x + 144            # columns: source, destination, amount
MOD_Y, MOD_STEP = 42, 19.5
for _t, _x, _w in (("SOURCE", M0, 62), ("DESTINATION", M1, 72), ("AMOUNT", M2 - 2, 42)):
    label(_t, [_x, 28, _w, 13], size=8.0)
for _k in range(1, 7):
    _y = MOD_Y + (_k - 1) * MOD_STEP
    # up to 1.5.1 the sources were "Mod 1 Source" ..., up to 1.8.0 the destinations "Mod 1 Dest" ...: other names now, because the lists changed
    VST_NAMES.update({"Mod %d From" % _k: "Mod%d Src" % _k, "Mod %d To" % _k: "Mod%d Dst" % _k, "Mod %d Amount" % _k: "Mod%d Amt" % _k})
    menu("Mod %d From" % _k, "Mod%d Src" % _k, MOD_SOURCES, 0, [M0, _y, 62, 16], fontsize=8.5)
    menu("Mod %d To" % _k, "Mod%d Dst" % _k, MOD_DESTS, 0, [M1, _y, 72, 16], fontsize=8.5)
    numbox("Mod %d Amount" % _k, "Mod%d Amt" % _k, -100, 100, 0, [M2, _y, 38, 16], None)
end_module()

finish_folds()
_restyle(BGPANEL, presentation_rect=[0, 0, COLLAPSED_W + sum(f["w"] for f in folds), H])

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
V3_ORDER = [                                   # 1.9.0, kept in the pattr "presetdata3"
    "Wave", "Osc Level dB", "Tune", "Velocity Sens", "Sub Level dB", "Osc Phase", "Sub Wave", "Phase Reset",
    "O1 Harmonics", "O1 Timbre", "O1 Morph", "O1 Aux",
    "Ignore Note Off", "Unison", "Unison Voices", "Unison Phase", "Unison Detune", "Unison Rate", "Unison Blend",
    "Play Mode", "Poly Voices", "Glide Mode", "Glide", "Spread",
    "Filter Type", "Cutoff Hz", "Resonance", "Filter Env Amount", "Filter Drive", "Filter Velocity", "Filter Key Track",
    "F2 Type", "F2 Cutoff", "F2 Resonance", "F2 Env", "F2 Drive", "F2 Vel", "F2 Key", "Filter Route",
    "Drive Type", "Drive", "Drive Tone", "Drive Position", "Output", "Output Phase", "Bell Gain"] + [
    "%s %s" % (_e, _n) for _e in ("Amp", "Filter", "Pitch", "Mod") for _n in ("Attack", "Decay", "Sustain", "Release", "Attack Curve", "Decay Curve")] + [
    "Pitch Env Depth", "Mod Env To", "Mod Env Amount"] + ["Mod %d %s" % (_k, _n) for _k in range(1, 7) for _n in ("From", "To", "Amount")]
PRESET_ORDER = [_n for _n in V3_ORDER if _n != "Phase Reset"] + [     # since 1.10.0 a part of Osc Phase
    "O2 Level dB", "O2 Semi", "O2 Cents", "O2 Sync",           # 1.16.0
    "O2 FM", "O2 X-Mod", "O2 AM"] + [                          # 1.17.0
    "%s Release Curve" % _e for _e in ("Amp", "Filter", "Pitch", "Mod")] + [      # 1.20.0
    "Scale Key", "F1 Scale", "F2 Scale"]                       # 1.22.0
PRESET_FIRST = 90                              # number of values in the oldest presets of this kind
# The list of 1.6.0 to 1.8.0 (kept in the pattr "presetdata2"): it had two more oscillators, which are left out, and other lists of
# filters and destinations.
OLD_ORDER = V3_ORDER[:12] + [""] * 24 + V3_ORDER[12:]
OLD_FIRST = 109                                # number of values in the oldest of those
OLD_FILTER = "expr ($i1 < 27) * ($i1 + 1) + ($i1 > 27) * $i1"
_gone = [3, 17, 21, 22, 23, 25, 26, 49, 51, 52, 53, 54, 55, 56, 57, 58, 59]            # as newDest() in the plugin
OLD_DEST = "expr (" + " && ".join("$i1 != %d" % _g for _g in _gone + [50]) + ") * ($i1 + ($i1 > 26 && $i1 < 50) - " + " - ".join("($i1 > %d)" % _g for _g in _gone) + ") + ($i1 == 50) * 20"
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
COLL = pobj("coll ---monopresets", 0, 0, 130, ins=1, outs=4, outtype=["", "", "", "bang"])
PDATA = pobj("pattr presetdata4", 0, 400, 120, ins=1, outs=3)
_restyle(PDATA, parameter_enable=1,
         saved_object_attributes={"parameter_enable": 1, "parameter_mappable": 0},
         saved_attribute_attributes={"valueof": {"parameter_longname": "Preset Data 4", "parameter_shortname": "Presets",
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
# version numbers: this device's own, and that of the plugin it has loaded (the two should be the same)
label("DEVICE " + VERSION, [x + 4, 116, w - 8, 13], size=8.0)
PLUGV = label("PLUGIN ?", [x + 4, 125, w - 8, 13], size=8.0)     # stays "?" with a plugin older than 1.0.1, or none
label("PRG CHG 0–31", [x + 4, 134, w - 8, 13], size=7.5, color=hexc("5A5A56"))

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
connect(RSITER, 0, RSPAD, 0); connect(RSPAD, 0, RSCUT, 0); connect(RSCUT, 0, RSCH, 0)
connect(RSCH, 1, RSJOIN, 1)
connect(RSCH, 0, RSACC, 0); connect(RSACC, 0, RSINC, 0); connect(RSINC, 0, RSACC, 1); connect(RSINC, 0, RSJOIN, 0)
connect(RSJOIN, 0, COLL, 0)                                          # "n name v…" stores entry n
connect(RSGO, 0, RF, 0)                                              # then rebuild the menus

# -- presets saved with an older version are in a pattr of their own, which is only read. They are taken over like above, value by value, oldest
# first, before the ones in PDATA (if this set has been saved since) take their places.
def take_over(which, ORDER, first, OX_, defaults, change):
    """which: number of the pattr; first: number of values in the shortest of its presets; change(name): the expr for its values, or None"""
    ONV = len(ORDER)
    OLDP = pobj("pattr presetdata%d" % which, OX_, 400, 120, ins=1, outs=3)
    _restyle(OLDP, parameter_enable=1, saved_object_attributes={"parameter_enable": 1, "parameter_mappable": 0},
             saved_attribute_attributes={"valueof": {"parameter_longname": "Preset Data %d" % which, "parameter_shortname": "Old Presets %d" % which,
                                                     "parameter_type": 3, "parameter_invisible": 1, "parameter_initial_enable": 0}})
    _omax = PRESET_SLOTS * (ONV + 1)
    OT = pobj("t l l", OX_, 460, 50, outs=2)
    OLEN = pobj("zl len @zlmaxsize %d" % (_omax + 64), OX_ + 60, 485, 150, ins=2, outs=2)
    OOK = pobj("expr ($i1 %% %d == 0) && ($i1 >= %d) && ($i1 <= %d)" % (PRESET_SLOTS, PRESET_SLOTS * (first + 1), _omax), OX_ + 60, 510, 320)
    OG = pobj("gate", OX_, 535, 40, ins=2)
    OGO = pobj("t b l b", OX_, 560, 60, outs=3, outtype=["bang", "", "bang"])
    ON_ = pobj("expr max(1\\, $i1 / %d)" % PRESET_SLOTS, OX_ + 400, 485, 120)
    ONT = pobj("t b i i", OX_ + 400, 510, 60, outs=3, outtype=["bang", "int", "int"])
    whole = lambda n: not n or n == "Phase Reset" or _found[n][2]
    _olddef = " ".join(defaults[_n] if _n in defaults else _fmt(*_found[_n][1:]) if _n else "0" for _n in ORDER)
    ODEF = pmsg("0 " + _olddef + " 0", OX_ + 400, 535, 600)
    OTAIL = pobj("zl slice 1", OX_ + 400, 560, 70, ins=2, outs=2)
    OITER = pobj("zl iter %d @zlmaxsize %d" % (ONV + 1, _omax + 64), OX_ + 60, 585, 160, ins=2, outs=2)
    OPAD = pobj("zl join", OX_ + 230, 610, 60, ins=2, outs=2)
    OCUT = pobj("zl slice %d" % (ONV + 1), OX_ + 230, 635, 80, ins=2, outs=2)
    ONAME = pobj("zl slice 1", OX_ + 230, 660, 70, ins=2, outs=2)
    OVALS = pobj("unpack " + " ".join("0" if whole(_n) else "0." for _n in ORDER), OX_ + 230, 710, 600, outs=ONV)
    OBACK = pobj("pack " + DEFAULT_VALUES, OX_ + 230, 760, 600, ins=NV)
    OWHOLE = pobj("zl join", OX_ + 230, 785, 60, ins=2, outs=2)
    connect(OLDP, 0, OT, 0); connect(OT, 1, OLEN, 0); connect(OLEN, 0, OOK, 0); connect(OOK, 0, OG, 0); connect(OT, 0, OG, 1)
    connect(OLEN, 0, ON_, 0); connect(ON_, 0, ONT, 0)
    connect(ONT, 2, OITER, 1); connect(ONT, 1, OTAIL, 1); connect(ONT, 0, ODEF, 0); connect(ODEF, 0, OTAIL, 0); connect(OTAIL, 1, OPAD, 1)
    connect(OG, 0, OGO, 0); connect(OGO, 2, RSONE, 0); connect(OGO, 2, RSZERO, 0); connect(OGO, 1, OITER, 0); connect(OGO, 0, RF, 0)
    connect(OITER, 0, OPAD, 0); connect(OPAD, 0, OCUT, 0); connect(OCUT, 0, ONAME, 0)
    # the values come out from right to left; the new list goes out once all are in (its first place is Wave, as in the old one)
    assert ORDER[0] == PRESET_ORDER[0]
    connect(ONAME, 1, OVALS, 0); connect(ONAME, 0, OWHOLE, 0)
    for k, _n in enumerate(ORDER):
        if not _n or _n == "Phase Reset": continue
        _m = change(_n)
        if _n == "Osc Phase":                                            # degrees and a switch; the switch comes first
            _q = pobj("expr ($i2 != 0) * min(int($f1 + 1.5)\\, 360)", OX_ + 900 + k * 5, 735, 330, ins=2, outtype=["int"])
            connect(OVALS, ORDER.index("Phase Reset"), _q, 1); connect(OVALS, k, _q, 0); connect(_q, 0, OBACK, PRESET_ORDER.index(_n))
        elif _m:
            _q = pobj(_m, OX_ + 900 + k * 5, 735, 330, outtype=["int"])
            connect(OVALS, k, _q, 0); connect(_q, 0, OBACK, PRESET_ORDER.index(_n))
        else: connect(OVALS, k, OBACK, PRESET_ORDER.index(_n))
    connect(OBACK, 0, OWHOLE, 1); connect(OWHOLE, 0, RSCH, 0)
    return OLDP
OLDP2 = take_over(2, OLD_ORDER, OLD_FIRST, 2400, {"F2 Type": "27", "Phase Reset": "0", "Filter Type": "0"},           # 1.6.0 to 1.8.0
                  lambda n: OLD_FILTER if n in ("Filter Type", "F2 Type") else OLD_DEST if n.endswith(" To") else None)
OLDP3 = take_over(3, V3_ORDER, len(V3_ORDER), 2400 + 1500, {"Phase Reset": "0"}, lambda n: None)                    # 1.9.0

# -- the LFOs of the presets: a coll of their own, entry (preset - 1) * 8 + LFO = "that number, 37 values, 32 points". A preset that was
# never saved has no entry and gets the default LFO. The pattr keeps the entries one after the other, and entry 0, all zeros.
LSTRIDE = 1 + LFO_NV + LFO_POINTS
LMAX = LSTRIDE * (PRESET_SLOTS * LFOS + 1)
LFX, LFY = 6000, 0
LCOLL = pobj("coll ---monolfos", LFX, LFY, 130, ins=1, outs=4, outtype=["", "", "", "bang"])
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
    assert len(set(LFO_DEFAULTS)) == 1
    cx = LFX + dx; cy = LFY + 700
    n = pobj("t b i", cx, cy, 40, outs=2, outtype=["bang", "int"]); u = pobj("uzi %d" % LFOS, cx, cy + 25, 60, ins=2, outs=3, outtype=["bang", "bang", "int"])
    q = pobj("t b i i b", cx, cy + 50, 70, outs=4, outtype=["bang", "int", "int", "bang"]); d = pmsg(LFO_DEFAULTS[0], cx + 220, cy + 75, 100)
    e = pobj("expr ($i2 - 1) * %d + $i1" % LFOS, cx + 60, cy + 100, 130, ins=2, outtype=["int"]); c = pobj("coll ---monolfos", cx + 60, cy + 125, 100, outs=4, outtype=["", "", "", "bang"])
    s = pobj("zl slice 1", cx + 60, cy + 150, 60, ins=2, outs=2); r = pobj("zl reg", cx, cy + 175, 50, ins=2, outs=2); g = pobj("gate %d 0" % LFOS, cx, cy + 200, 120, ins=2, outs=LFOS)
    connect(n, 1, e, 1); connect(n, 0, u, 0); connect(u, 2, q, 0)
    connect(q, 3, d, 0); connect(d, 0, r, 1); connect(q, 2, g, 0); connect(q, 1, e, 0); connect(e, 0, c, 0); connect(c, 0, s, 0); connect(s, 1, r, 1); connect(q, 0, r, 0); connect(r, 0, g, 1)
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
LDX = pobj("t b b b b b", 800, 475, 80, outs=5, outtype=["bang"] * 5)
LDL = pobj("delay 1000", 900, 485, 70, ins=2, outtype=["bang"])
LDG = pmsg("1", 900, 510, 30); connect(LDL, 0, LDG, 0)     # later than the last of what loading sends, or that would be written back
connect(LDT, 1, LDX, 0)                                              # bang: the pattrs output their data -> restore
connect(LDX, 4, OLDP2, 0); connect(LDX, 3, OLDP3, 0); connect(LDX, 2, PDATA, 0); connect(LDX, 1, LPD, 0); connect(LDX, 0, LDL, 0)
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
NMQ = pobj("coll ---monopresets", 1200, 500, 130, ins=1, outs=4, outtype=["", "", "", "bang"])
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
# preset, or one that is still called Init, gets a name made of its wave and its filter type ("TB-303 Saw - TB-303 LP")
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
# the made-up name. The values have come (SV 4) before the name is asked for (SV 3): both halves wait for that bang. For the SFZ wave: the file's name
SVN1 = pobj("zl reg", NX + 400, NY + 175, 50, ins=2, outs=2); SVNS = pobj("tosymbol", NX + 400, NY + 200, 60)
SVNP = pobj("sprintf %s - %s", NX + 400, NY + 225, 100, ins=2); SVNY = pobj("tosymbol", NX + 400, NY + 250, 60)
SVFILE = pobj("zl reg", NX + 550, NY + 150, 50, ins=2, outs=2); SVFL = pobj("loadbang", NX + 550, NY + 100, 60, outtype=["bang"]); SVFM = pmsg("SFZ", NX + 550, NY + 125, 40)
connect(SVFL, 0, SVFM, 0); connect(SVFM, 0, SVFILE, 1); connect(SVFILE, 0, SVN1, 1)
connect(SVAB, 0, SVN1, 0); connect(SVN1, 0, SVNS, 0); connect(SVNS, 0, SVNP, 0); connect(SVNP, 0, SVNY, 0); connect(SVNY, 0, SVJ0, 0)
for _n, _names, _dx in (("Wave", WAVES, 400), ("Filter Type", ["No Filter"] + FTYPES[1:], 800)):
    _a = pobj("zl nth %d" % (PRESET_ORDER.index(_n) + 1), NX + _dx, NY, 70, ins=2, outs=2); _b = pobj("t i b i", NX + _dx, NY + 25, 50, outs=3, outtype=["int", "bang", "int"])
    _c = pobj("+ 1", NX + _dx + 60, NY + 50, 40, ins=2, outtype=["int"]); _m = pmsg(" ".join('"%s"' % _q if " " in _q else _q for _q in _names), NX + _dx, NY + 75, 140); _e = pobj("zl nth 1", NX + _dx, NY + 100, 60, ins=2, outs=2)
    connect(PAKV, 0, _a, 0); connect(_a, 0, _b, 0); connect(_b, 2, _c, 0); connect(_c, 0, _e, 1); connect(_b, 1, _m, 0); connect(_m, 0, _e, 0)
    if _n == "Wave":
        _s = pobj("sel %d" % WAVE_SFZ, NX + _dx + 80, NY + 125, 50, ins=2, outs=2, outtype=["bang", ""])
        connect(_e, 0, SVN1, 1); connect(_b, 0, _s, 0); connect(_s, 0, SVFILE, 0)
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

# -- SFZ: the file of the wave of that name. LOAD opens the file dialog; the file's path goes to the plugin, which reads the samples (and
# keeps a copy of them, see MonoSfz.cpp), in 120 parameters of two bytes each: nothing in the device touches the samples. The path is
# kept with the set by a pattr, and with each preset in a coll of its own: entry n = "n path". A preset that was saved before any file was
# chosen leaves the file as it is.
SX, SY = 9000, 600
def sobj(text, dx, dy, w=110, ins=1, outs=1, outtype=None): return pobj(text, SX + dx, SY + dy, w, ins=ins, outs=outs, outtype=outtype)
def smsg(text, dx, dy, w=110): return pmsg(text, SX + dx, SY + dy, w)
SFB1 = sobj("route bang", 0, 0, 70, ins=2, outs=2); SFB2 = sobj("sel 1", 80, 0, 40, ins=2, outs=2, outtype=["bang", ""]); SFB3 = sobj("t b", 0, 25, 30, outtype=["bang"])
SFDLG = sobj("opendialog", 0, 50, 80, outs=2, outtype=["", "bang"]); SFSYM = sobj("tosymbol", 0, 75, 60)
connect(SFBTN, 0, SFB1, 0); connect(SFB1, 0, SFB3, 0); connect(SFB1, 1, SFB2, 0); connect(SFB2, 0, SFB3, 0); connect(SFB3, 0, SFDLG, 0); connect(SFDLG, 0, SFSYM, 0)
SFP = sobj("pattr sfzfile", 0, 110, 100, outs=3)
_restyle(SFP, parameter_enable=1, saved_object_attributes={"parameter_enable": 1, "parameter_mappable": 0},
         saved_attribute_attributes={"valueof": {"parameter_longname": "SFZ File", "parameter_shortname": "SFZ File",
                                                 "parameter_type": 3, "parameter_invisible": 1, "parameter_initial_enable": 0}})
connect(SFSYM, 0, SFP, 0); connect(TRIG, 0, SFP, 0); connect(LDX, 1, SFP, 0)
# the path as UTF-8 bytes; what is too short to be one (nothing chosen yet) or too long goes no further
SFS = sobj("tosymbol", 0, 135, 60); SFT = sobj("t s l", 0, 160, 50, outs=2); SFR = sobj("route symbol", 160, 185, 80, ins=2, outs=2)
SFA = sobj("atoi @utf8 1", 160, 210, 90, ins=2); SFAT = sobj("t l l", 160, 235, 40, outs=2); SFBYTES = sobj("zl reg @zlmaxsize 2048", 160, 385, 150, ins=2, outs=2)
SFL = sobj("zl len @zlmaxsize 2048", 260, 260, 150, ins=2, outs=2); SFLK = sobj("expr ($i1 > 3) + ($i1 > 240)", 260, 285, 170, outtype=["int"])
SFG = sobj("gate 2 0", 0, 310, 60, ins=2, outs=2); SFLONG = smsg("set TOO LONG", 100, 335, 90)
connect(SFP, 0, SFS, 0); connect(SFS, 0, SFT, 0); connect(SFT, 1, SFR, 0); connect(SFR, 0, SFA, 0); connect(SFR, 1, SFA, 0); connect(SFA, 0, SFAT, 0)
connect(SFAT, 1, SFL, 0); connect(SFL, 0, SFLK, 0); connect(SFLK, 0, SFG, 0); connect(SFAT, 0, SFBYTES, 1); connect(SFT, 0, SFG, 1)
connect(SFG, 1, SFLONG, 0); connect(SFLONG, 0, SFSTAT, 0)
SFGT = sobj("t b s s b", 0, 335, 70, outs=4, outtype=["bang", "", "", "bang"])
connect(SFG, 0, SFGT, 0)
SFONE = smsg("1", 300, 360, 30); SFSVG = sobj("gate 1 0", 300, 385, 60, ins=2); SFPK = sobj("pack 0 s", 300, 410, 60, ins=2)     # a path to save with the presets
connect(SFGT, 3, SFONE, 0); connect(SFONE, 0, SFSVG, 0); connect(SFGT, 2, SFPK, 1); connect(SFSVG, 0, SFPK, 0)
SFSP = sobj("strippath", 60, 360, 70); SFFS = sobj("fromsymbol", 60, 385, 80); SFSET = sobj("prepend set", 60, 410, 80)                 # its name in the title bar
connect(SFGT, 1, SFSP, 0); connect(SFSP, 0, SVFILE, 1); connect(SFSP, 0, SFFS, 0); connect(SFFS, 0, SFSET, 0); connect(SFSET, 0, SFNAME, 0)
SFTT = sobj("t b b", 0, 410, 40, outs=2, outtype=["bang", "bang"]); connect(SFGT, 0, SFTT, 0); 
SFZ_BYTES = 240
SFPAD = sobj("zl join @zlmaxsize 512", 160, 435, 140, ins=2, outs=2); SFCUT = sobj("zl slice %d @zlmaxsize 512" % SFZ_BYTES, 160, 460, 170, ins=2, outs=2)
SFNUL = smsg(" ".join(["0"] * SFZ_BYTES), 340, 435, 200); SFLB = sobj("loadbang", 340, 410, 60, outtype=["bang"])
SFDL = sobj("zl delace", 160, 485, 70, ins=2, outs=2); SFV = sobj("vexpr ($i1 * 256 + $i2) / 65535.", 160, 510, 200, ins=2)
SFU = list_to_plugin(PX0 + SX + 160, PY0 + SY + 535, 0, "SFZ %03d")
connect(SFLB, 0, SFNUL, 0); connect(SFNUL, 0, SFPAD, 1)
connect(SFBYTES, 0, SFPAD, 0); connect(SFPAD, 0, SFCUT, 0); connect(SFCUT, 0, SFDL, 0); connect(SFDL, 1, SFV, 1); connect(SFDL, 0, SFV, 0); connect(SFV, 0, SFU, 0)
# ---- METERS: the coloured bands (their ends are the needles of the names below). 25 times a second the device asks the plugin which knobs are being moved ("Meters 1..3", bits), and then only for
# those ("Meter 01..24": two needles each, 0..99 for the knob's travel, 100 = not to be seen). Every answer has its own number in its higher
# digits. "Meter Hue 01..16" have the needles' colours, three in each (MeterHue: 0 = orange, the LFOs, the envelopes); two of them are asked for
# each time, so all of them three times a second. vst~ reports every value that is set (automation, knobs) from the same outlet and in the same form, "number value", so only the numbers
# of the meters may pass: METER_AT is the first one's place in the plugin's list, from 1 (tools/check_device_logic.py compares it with the plugin).
# Only what is drawn changes: no control gets a value, so nothing reaches Live's parameters, automation or undo history.
MROOM, MPAIRS, MMASKS, MHUES = 101 * 101, 24, 3, 16
METER_AT = 540
MN = MPAIRS + MMASKS + MHUES
if set(METERS) != set(METER_KNOBS): sys.exit("a meter has no knob: %s" % sorted(set(METER_KNOBS) ^ set(METERS)))
MX, MY = 30000, 700
def mobj(text, dx, dy, w=110, ins=1, outs=1, outtype=None): return newobj(text, MX + dx, MY + dy, w, ins=ins, outs=outs, outtype=outtype)
def mmsg(text, dx, dy, w=110): return message(text, MX + dx, MY + dy, w)
MDEL = mobj("delay 2000", 0, 0, 70, ins=2, outtype=["bang"]); MONE = mmsg("1", 0, 25, 30); MMET = mobj("qmetro 40", 0, 50, 70, ins=2, outtype=["bang"])
connect(THIS, 0, MDEL, 0); connect(MDEL, 0, MONE, 0); connect(MONE, 0, MMET, 0)
MGATE = mobj("gate 1 1", 400, 50, 60, ins=2)      # closed while SFZ State is asked for, which answers from the same outlet
MREV = mobj("zl rev", 400, 75, 50, ins=2, outs=2); MNTH = mobj("zl nth 1", 400, 100, 60, ins=2, outs=2)
MINT = mobj("expr int($f1 * %d. + 0.5)" % (MN * MROOM - 1), 400, 125, 180, outtype=["int"]); MTT = mobj("t i i", 400, 150, 50, outs=2, outtype=["int", "int"])
MWHO = mobj("expr $i1 / %d + 1" % MROOM, 520, 175, 120, outtype=["int"]); MVAL = mobj("expr $i1 %% %d" % MROOM, 400, 175, 120, outtype=["int"])
MSPL = mobj("t l l", 560, 50, 40, outs=2, outtype=["", ""]); MNUM = mobj("zl nth 1", 640, 75, 60, ins=2, outs=2)
MOWN = mobj("expr ($f1 < 1.) || ($f1 >= %d. && $f1 <= %d.)" % (METER_AT, METER_AT + MN - 1), 640, 100, 260, outtype=["int"]); MPASS = mobj("gate 1 0", 560, 125, 60, ins=2)
connect(VST, 3, MGATE, 1); connect(MGATE, 0, MSPL, 0); connect(MSPL, 1, MNUM, 0); connect(MNUM, 0, MOWN, 0); connect(MOWN, 0, MPASS, 0); connect(MSPL, 0, MPASS, 1); connect(MPASS, 0, MREV, 0); connect(MREV, 0, MNTH, 0); connect(MNTH, 0, MINT, 0); connect(MINT, 0, MTT, 0)
# From here on an answer is a list "number value". The needles' places and colours, and the answers themselves, are kept by their numbers, each kind in a
# [coll], and only what is new goes on. All of it runs on the main thread (qmetro), so one set of objects does it for all knobs
def news(dx, dy, name, start):
    """lets "number value" through if this number had another value; at first all have the value start. Returns the box it goes into and the one it comes out of"""
    a = mobj("t l l l b", dx, dy, 70, outs=4, outtype=["", "", "", "bang"]); m = mmsg(str(start), dx + 200, dy + 25, 50); n = mobj("zl nth 1", dx + 120, dy + 25, 60, ins=2, outs=2)
    c = mobj("coll ---mono" + name, dx + 120, dy + 50, 100, outs=4, outtype=["", "", "", "bang"]); e = mobj("expr ($i2 != $i3) + 0 * $i1", dx + 60, dy + 75, 150, ins=3, outtype=["int"])
    g = mobj("gate 1 0", dx, dy + 100, 60, ins=2); t = mobj("t l l", dx, dy + 125, 40, outs=2)
    connect(a, 3, m, 0); connect(m, 0, e, 2); connect(a, 2, n, 0); connect(n, 0, c, 0); connect(c, 0, e, 2); connect(a, 1, e, 0); connect(e, 0, g, 0); connect(a, 0, g, 1)
    connect(g, 0, t, 0); connect(t, 1, c, 0)
    return a, t
def spread(src, dx, dy, dst, parts):
    """makes several lists of one. parts: (number, value) as terms with $i1 and $i2, the number and value there are"""
    t = mobj("t" + " l" * (2 * len(parts)), dx, dy, 100, outs=2 * len(parts)); p = mobj("pack 0 0", dx, dy + 60, 60, ins=2); connect(src, 0, t, 0); connect(p, 0, dst, 0)
    for k, (n, v) in enumerate(parts):
        for q, w in enumerate((n, v)):
            e = mobj("expr %s + 0 * $i%d" % (w, 1 if q else 2), dx + (2 * k + q) * 110, dy + 30, 105, ins=2, outtype=["int"]); connect(t, 2 * k + q, e, 0); connect(e, 0, p, q)
MPK = mobj("pack 0 0", 400, 200, 60, ins=2); MPT = mobj("t l l", 400, 225, 40, outs=2); MKIND = mobj("expr 1 + ($i1 > %d) + ($i1 > %d) + 0 * $i2" % (MPAIRS, MPAIRS + MMASKS), 460, 250, 200, ins=2, outtype=["int"]); MOUT = mobj("gate 3 0", 400, 275, 60, ins=2, outs=3)
connect(MTT, 1, MVAL, 0); connect(MVAL, 0, MPK, 1); connect(MTT, 0, MWHO, 0); connect(MWHO, 0, MPK, 0); connect(MPK, 0, MPT, 0); connect(MPT, 1, MKIND, 0); connect(MKIND, 0, MOUT, 0); connect(MPT, 0, MOUT, 1)
for k in range(MMASKS):
    _m = mmsg('get "Meters %d"' % (k + 1), k * 100, 80, 95); connect(MMET, 0, _m, 0); connect(_m, 0, VST, 0)
MHT = mobj("t b", 0, 75, 30, outtype=["bang"]); MHI = mobj("i 0", 0, 100, 40, ins=2, outtype=["int"]); MHN = mobj("expr ($i1 + 1) % 8", 0, 125, 100, outtype=["int"])
MASK = mobj("prepend get", 0, 230, 80); MHS = mobj("t i i", 0, 150, 40, outs=2, outtype=["int", "int"]); MHA = mobj("+ 1", 0, 175, 40, ins=2, outtype=["int"]); MHB = mobj("+ 9", 60, 175, 40, ins=2, outtype=["int"]); MHM = mobj("sprintf symout Meter Hue %02d", 0, 200, 170)
connect(MMET, 0, MHT, 0); connect(MHT, 0, MHI, 0); connect(MHI, 0, MHN, 0); connect(MHN, 0, MHI, 1); connect(MHI, 0, MHS, 0); connect(MHS, 1, MHB, 0); connect(MHS, 0, MHA, 0)
connect(MHA, 0, MHM, 0); connect(MHB, 0, MHM, 0); connect(MHM, 0, MASK, 0); connect(MASK, 0, VST, 0)
NK = 2 * MPAIRS                                # needles; the last one has no knob
# the answers with the bits: ask for the pairs that they name
MBU = mobj("unpack 0 0", 0, 300, 70, outs=2, outtype=["int", "int"]); MBT = mobj("t b i", 0, 325, 40, outs=2, outtype=["bang", "int"]); MBB = mobj("expr ($i1 - %d) * 8" % (MPAIRS + 1), 60, 350, 130, outtype=["int"])
MBZ = mobj("uzi 8", 0, 375, 50, ins=2, outs=3, outtype=["bang", "bang", "int"]); MBI = mobj("t i i", 0, 400, 40, outs=2, outtype=["int", "int"]); MBE = mobj("expr ($i2 >> ($i1 - 1)) & 1", 60, 425, 170, ins=2, outtype=["int"])
MBG = mobj("gate 1 0", 0, 450, 60, ins=2); MBA = mobj("+ 0", 0, 475, 40, ins=2, outtype=["int"]); MBM = mobj("sprintf symout Meter %02d", 0, 500, 150)
connect(MOUT, 1, MBU, 0); connect(MBU, 1, MBE, 1); connect(MBU, 0, MBT, 0); connect(MBT, 1, MBB, 0); connect(MBB, 0, MBA, 1); connect(MBT, 0, MBZ, 0); connect(MBZ, 2, MBI, 0)
connect(MBI, 1, MBE, 0); connect(MBE, 0, MBG, 0); connect(MBI, 0, MBG, 1); connect(MBG, 0, MBA, 0); connect(MBA, 0, MBM, 0); connect(MBM, 0, MASK, 0)
# the pairs -> "needle place" (100 = not to be seen); first whether it is in view, which shows its colour or hides it, then where
PIN, POUT = news(400, 320, "pairs", MROOM - 1); NIN, NOUT = news(400, 600, "places", 100); OIN, OOUT = news(1100, 600, "inview", 0)
connect(MOUT, 0, PIN, 0); spread(POUT, 400, 480, NIN, (("$i1 * 2 - 1", "$i2 / 101"), ("$i1 * 2", "$i2 % 101")))
NT = mobj("t l l l", 400, 760, 50, outs=3); NF = mobj("expr ($i2 < 100) + 0 * $i1", 520, 785, 140, ins=2, outtype=["int"]); NI = mobj("zl nth 1", 460, 785, 60, ins=2, outs=2); NIT = mobj("t i i", 460, 810, 40, outs=2, outtype=["int", "int"])
NP = mobj("pack 0 0", 520, 835, 60, ins=2); NV_ = mobj("zl nth 2", 400, 785, 60, ins=2, outs=2); NS = mobj("split 0 99", 400, 810, 70, ins=3, outs=2, outtype=["int", "int"]); NGATE = mobj("gate %d 0" % NK, 400, 860, 600, ins=2, outs=NK)
connect(NOUT, 0, NT, 0); connect(NT, 2, NF, 0); connect(NF, 0, NP, 1); connect(NT, 1, NI, 0); connect(NI, 0, NIT, 0); connect(NIT, 1, NGATE, 0); connect(NIT, 0, NP, 0); connect(NP, 0, OIN, 0)
connect(NT, 0, NV_, 0); connect(NV_, 0, NS, 0); connect(NS, 0, NGATE, 1)
# the colours -> "needle colour"
HIN, HOUT = news(1800, 320, "hues", 0); CIN, COUT = news(1800, 600, "colors", 0); _b0 = "($i1 - %d) * 3" % (MPAIRS + MMASKS + 1)
connect(MOUT, 2, HIN, 0); spread(HOUT, 1800, 480, CIN, ((_b0 + " + 1", "$i2 / 169"), (_b0 + " + 2", "$i2 / 13 % 13"), (_b0 + " + 3", "$i2 % 13")))
# show the colour of a needle: its number into CS
CGT = mobj("gate %d 0" % NK, 1100, 1000, 600, ins=2, outs=NK); CS = mobj("t b i i b", 1100, 850, 70, outs=4, outtype=["bang", "int", "int", "bang"]); CS0 = mmsg("0", 1300, 875, 30)
CSC = mobj("coll ---monocolors", 1160, 875, 110, outs=4, outtype=["", "", "", "bang"]); CSI = mobj("i 0", 1100, 910, 40, ins=2, outtype=["int"]); CSS = mobj("sel " + " ".join(map(str, range(13))), 1100, 935, 200, outs=14, outtype=["bang"] * 13 + [""])
connect(CS, 3, CS0, 0); connect(CS0, 0, CSI, 1); connect(CS, 2, CGT, 0); connect(CS, 1, CSC, 0); connect(CSC, 0, CSI, 1); connect(CS, 0, CSI, 0); connect(CSI, 0, CSS, 0)
for k, _c in enumerate([ORANGE] + LFO_HUES + ENV_HUES):
    _m = mmsg("needlecolor %g %g %g 1." % tuple(_c[:3]), 1100 + k * 110, 965, 100); connect(CSS, k, _m, 0); connect(_m, 0, CGT, 1)
# when it comes into view or goes ...
OT_ = mobj("t l l", 1100, 750, 40, outs=2); OI = mobj("zl nth 1", 1160, 775, 60, ins=2, outs=2); OIT = mobj("t i i", 1160, 800, 40, outs=2, outtype=["int", "int"]); OK_I = mobj("i 0", 1160, 825, 40, ins=2, outtype=["int"])
OV = mobj("zl nth 2", 1100, 775, 60, ins=2, outs=2); OS = mobj("sel 0 1", 1100, 800, 50, outs=3, outtype=["bang", "bang", ""]); OHIDE = mmsg("needlecolor 0. 0. 0. 0.", 1000, 825, 130)
connect(OOUT, 0, OT_, 0); connect(OT_, 1, OI, 0); connect(OI, 0, OIT, 0); connect(OIT, 1, CGT, 0); connect(OIT, 0, OK_I, 1); connect(OT_, 0, OV, 0); connect(OV, 0, OS, 0); connect(OS, 0, OHIDE, 0); connect(OHIDE, 0, CGT, 1); connect(OS, 1, OK_I, 0); connect(OK_I, 0, CS, 0)
# ... and when its colour changes while it is in view
CT = mobj("zl nth 1", 1800, 750, 60, ins=2, outs=2); CTT = mobj("t i i b", 1800, 775, 50, outs=3, outtype=["int", "int", "bang"]); CT0 = mmsg("0", 1950, 800, 30); CTC = mobj("coll ---monoinview", 1860, 800, 110, outs=4, outtype=["", "", "", "bang"]); CTG = mobj("gate 1 0", 1800, 825, 60, ins=2)
connect(COUT, 0, CT, 0); connect(CT, 0, CTT, 0); connect(CTT, 2, CT0, 0); connect(CT0, 0, CTG, 0); connect(CTT, 1, CTC, 0); connect(CTC, 0, CTG, 0); connect(CTT, 0, CTG, 1); connect(CTG, 0, CS, 0)
for k, _n in enumerate(METER_KNOBS):
    _pie, _cover, _knob, _mn, _mx, _ex = METERS[_n]; connect(CGT, k, _pie, 0)
    for _q, (_o, _b, _by, _from) in enumerate((("max", _pie, 1, 0), ("min", _cover, 3000 / 99 * (1 - 0.1 / (TRAVEL + 2 * COVER_MORE)), 10 * COVER_MORE + 0.5))):          # the setting is only kept here until the needle moves
        _e = mobj("expr int(%s($i1\\, int(pow(max(0.\\, ($f2 - (%g)) / %g)\\, %g) * 99. + 0.5)) * %.4f + %g)" % (_o, _mn, _mx - _mn, 1.0 / _ex, _by, _from), 400 + k * 100, 900 + _q * 25, 95, ins=2, outtype=["int"])
        connect(NGATE, k, _e, 0); connect(_knob, 0, _e, 1); connect(_e, 0, _b, 0)

# how the loading went: the plugin says it in its parameter "SFZ State" (SfzState), which is asked for while the wave is SFZ, first half a
# second after something changed and then again as long as it is loading. vst~ answers from its fifth outlet from the right.
SFW = sobj("== %d" % WAVE_SFZ, 700, 0, 50, ins=2, outtype=["int"]); SFWT = sobj("t b i", 700, 25, 40, outs=2, outtype=["bang", "int"]); SFQG = sobj("gate 1 0", 700, 60, 60, ins=2)
SFQT = sobj("t b b", 700, 85, 40, outs=2, outtype=["bang", "bang"]); SFQ0 = smsg("0", 760, 110, 30); SFQN = sobj("i 0", 860, 260, 40, ins=2, outtype=["int"])
SFQD = sobj("delay 500", 700, 135, 70, ins=2, outtype=["bang"]); SFQF = sobj("deferlow", 700, 160, 60); SFQ3 = sobj("t b b b", 700, 185, 60, outs=3, outtype=["bang"] * 3)
SFQON = smsg("1", 800, 185, 30); SFQOFF = smsg("0", 640, 210, 30); SFASK = smsg('get "SFZ State"', 700, 210, 100)
SFRG = sobj("gate 1 0", 700, 235, 60, ins=2); SFRV = sobj("zl rev", 700, 260, 50, ins=2, outs=2); SFRN = sobj("zl nth 1", 700, 285, 60, ins=2, outs=2)
SFST = sobj("expr int($f1 * 2000000. + 0.5)", 700, 310, 180, outtype=["int"])
connect(WAVEM, 0, SFW, 0); connect(SFW, 0, SFWT, 0); connect(SFWT, 1, SFQG, 0); connect(SFWT, 0, SFQG, 1); connect(SFTT, 0, SFQG, 1)
connect(SFQG, 0, SFQT, 0); connect(SFQT, 1, SFQ0, 0); connect(SFQ0, 0, SFQN, 1); connect(SFQT, 0, SFQD, 0); connect(SFQD, 0, SFQF, 0); connect(SFQF, 0, SFQ3, 0)
connect(SFQ3, 2, SFQON, 0); connect(SFQON, 0, SFRG, 0); SFQM0 = smsg("0", 840, 210, 30); SFQM1 = smsg("1", 880, 210, 30); connect(SFQ3, 2, SFQM0, 0); connect(SFQM0, 0, MGATE, 0); connect(SFQ3, 0, SFQM1, 0); connect(SFQM1, 0, MGATE, 0); connect(SFQ3, 1, SFASK, 0); connect(SFASK, 0, VST, 0); connect(SFQ3, 0, SFQOFF, 0); connect(SFQOFF, 0, SFRG, 0)
connect(VST, 3, SFRG, 1); connect(SFRG, 0, SFRV, 0); connect(SFRV, 0, SFRN, 0); connect(SFRN, 0, SFST, 0)
# 0 nothing, 1 loading, 2 not found, 3 no samples in it, 4 all there, 5 some missing, 6 all there but no copy could be kept
SFSTT = sobj("t i i i", 700, 335, 50, outs=3, outtype=["int"] * 3)
SFHAVE = sobj("expr $i1 / 1000 % 1000", 860, 360, 140, outtype=["int"]); SFWANT = sobj("expr $i1 % 1000 - 10", 960, 385, 140, outtype=["int"])
SFKIND = sobj("expr ($i1 < 10) * $i1 + ($i1 >= 10) * (4 + ($i1 / 1000 % 1000 != $i1 % 1000 - 10) + 2 * ($i1 / 1000 % 1000 == $i1 % 1000 - 10 && $i1 < 1000000))", 700, 410, 500, outtype=["int"])
SFKS = sobj("sel 0 1 2 3 4 5 6", 700, 440, 130, outs=8, outtype=["bang"] * 7 + [""])
SFHI = sobj("i", 860, 440, 40, ins=2, outtype=["int"]); SFHP = sobj("pack 0 0", 960, 440, 60, ins=2); SFHN = sobj("i", 1040, 440, 40, ins=2, outtype=["int"])
connect(SFST, 0, SFSTT, 0); connect(SFSTT, 2, SFWANT, 0); connect(SFSTT, 1, SFHAVE, 0); connect(SFSTT, 0, SFKIND, 0); connect(SFKIND, 0, SFKS, 0)
connect(SFWANT, 0, SFHP, 1); connect(SFHAVE, 0, SFHI, 1); connect(SFHAVE, 0, SFHN, 1)
for k, _t in enumerate(("NO FILE", "LOADING", "NOT FOUND", "NO SOUND")):
    _m = smsg("set " + _t, 700 + k * 90, 470, 85); connect(SFKS, k, _m, 0); connect(_m, 0, SFSTAT, 0)
_m = sobj("sprintf set %d LOADED", 1060, 470, 130); connect(SFKS, 4, SFHI, 0); connect(SFHI, 0, _m, 0); connect(_m, 0, SFSTAT, 0)
_m = sobj("sprintf set %d OF %d", 1200, 470, 130, ins=2); SFH5 = sobj("i", 1150, 440, 40, ins=2, outtype=["int"]); connect(SFHAVE, 0, SFH5, 1); connect(SFKS, 5, SFH5, 0); connect(SFH5, 0, SFHP, 0); connect(SFHP, 0, _m, 0); connect(_m, 0, SFSTAT, 0)
_m = sobj("sprintf set %d (NO COPY)", 1340, 470, 150); connect(SFKS, 6, SFHN, 0); connect(SFHN, 0, _m, 0); connect(_m, 0, SFSTAT, 0)
# loading: ask again. Nothing yet: a few times more, the plugin may still be starting
SFNI = sobj("+ 1", 860, 285, 40, ins=2, outtype=["int"]); SFNS = sobj("split 1 20", 860, 310, 80, ins=3, outs=2, outtype=["int", "int"]); SFNT = sobj("t b i", 860, 335, 40, outs=2, outtype=["bang", "int"])
connect(SFKS, 1, SFQD, 0); connect(SFKS, 0, SFQN, 0); connect(SFQN, 0, SFNI, 0); connect(SFNI, 0, SFNS, 0); connect(SFNS, 0, SFNT, 0); connect(SFNT, 1, SFQN, 1); connect(SFNT, 0, SFQD, 0)
# with the presets: a list "n path" is stored as entry n, with its number in it, so that the pattr can be a dump of the coll
SCOLL = sobj("coll ---monosfz", 1700, 0, 120, outs=4, outtype=["", "", "", "bang"])
SWT = sobj("t l l", 1700, -60, 50, outs=2); SWN = sobj("zl nth 1", 1700, -40, 60, ins=2, outs=2); SWJ = sobj("zl join", 1700, -20, 60, ins=2, outs=2)
connect(SWT, 1, SWJ, 1); connect(SWT, 0, SWN, 0); connect(SWN, 0, SWJ, 0); connect(SWJ, 0, SCOLL, 0)
connect(SV, 2, SFSVG, 1); connect(SFPK, 0, SWT, 0)
SPD = sobj("pattr sfzpresets", 1700, 130, 110, outs=3)
_restyle(SPD, parameter_enable=1, saved_object_attributes={"parameter_enable": 1, "parameter_mappable": 0},
         saved_attribute_attributes={"valueof": {"parameter_longname": "Preset SFZ Data", "parameter_shortname": "Preset SFZs",
                                                 "parameter_type": 3, "parameter_invisible": 1, "parameter_initial_enable": 0}})
SPS = sobj("t b b b b b", 1850, 0, 90, outs=5, outtype=["bang"] * 5); SPOFF = smsg("0", 2000, 25, 30); SPON = smsg("1", 2040, 25, 30)
SPHEAD = smsg("0 none", 1960, 50, 50); SPDUMP = smsg("dump", 1900, 50, 50); SPFL = sobj("t b", 1850, 75, 30, outtype=["bang"])
SPGRP = sobj("zl group 256", 1850, 100, 90, ins=2, outs=2); SPG = sobj("gate 1 1", 1700, 160, 60, ins=2)
connect(SPS, 4, SPOFF, 0); connect(SPOFF, 0, SPG, 0); connect(SPS, 3, SPHEAD, 0); connect(SPHEAD, 0, SWT, 0); connect(SPS, 2, SPDUMP, 0); connect(SPDUMP, 0, SCOLL, 0)
connect(SCOLL, 0, SPGRP, 0); connect(SPS, 1, SPFL, 0); connect(SPFL, 0, SPGRP, 0); connect(SPGRP, 0, SPD, 0); connect(SPS, 0, SPON, 0); connect(SPON, 0, SPG, 0)
connect(SVDONE, 2, SPS, 0)
SPT = sobj("t l l", 1700, 185, 40, outs=2); SPL = sobj("zl len", 1760, 210, 50, ins=2, outs=2); SPO = sobj("expr ($i1 % 2 == 0) && ($i1 <= 66)", 1760, 235, 200, outtype=["int"])
SPOG = sobj("gate 1 0", 1700, 260, 60, ins=2); SPI = sobj("zl iter 2", 1700, 285, 60, ins=2, outs=2)
connect(SPD, 0, SPG, 1); connect(SPG, 0, SPT, 0); connect(SPT, 1, SPL, 0); connect(SPL, 0, SPO, 0); connect(SPO, 0, SPOG, 0); connect(SPT, 0, SPOG, 1); connect(SPOG, 0, SPI, 0); connect(SPI, 0, SWT, 0)
connect(LDX, 1, SPD, 0)
SRC = sobj("coll ---monosfz", 1850, 160, 120, outs=4, outtype=["", "", "", "bang"]); SRN = sobj("zl nth 2", 1850, 185, 60, ins=2, outs=2)      # recall
connect(RCPOST, 1, SRC, 0); connect(SRC, 0, SRN, 0); connect(SRN, 0, SFSYM, 0)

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
# The plugin holds the presets too (DevicePresets in MonoPresets.hpp), so here, on the MIDI thread, a program change is one value: Preset Load,
# 1..32 or 33..64 in turn, so that the same preset twice in a row are two different values. It is there before the note, which waits 3 ms.
# The controls follow on the main thread once no program change has come for 300 ms, with the control -> plugin gates closed. When it has
# been quiet for longer, every control is sent once (PUSH), so that the plugin and the panel agree whatever happened.
UX, UY = 14000, 300                            # patcher-side area
def uobj(text, dx, dy, w=110, ins=1, outs=1, outtype=None): return newobj(text, UX + dx, UY + dy, w, ins=ins, outs=outs, outtype=outtype)
def umsg(text, dx, dy, w=30): return message(text, UX + dx, UY + dy, w)
PCT = pobj("t b i i i i", 1600, 590, 80, ins=1, outs=5, outtype=["bang", "int", "int", "int", "int"])
PCNOW = pobj("i 1", 1750, 615, 40, ins=2, outtype=["int"])           # the last preset that was called
PCNEW = pobj("i 0", 1850, 660, 40, ins=2, outtype=["int"])           # 1: the panel doesn't show it yet
PCONE = pmsg("1", 1850, 615, 30); PCZERO = pmsg("0", 1890, 615, 30)
PCSET = pobj("t i b", 1600, 640, 40, outs=2, outtype=["int", "bang"]); PCFLIP = pobj("i 0", 1680, 665, 40, ins=2, outtype=["int"]); PCNOT = pobj("expr 1 - $i1", 1680, 690, 80, outtype=["int"])
PCVAL = pobj("expr ($i1 + 32 * $i2) / 64.", 1600, 715, 170, ins=2, outtype=["float"]); PCSEND = pobj('prepend "Preset Load"', 1600, 740, 130)
connect(PCTB, 0, PCRNG, 0); connect(PCRNG, 0, PCADD, 0); connect(PCADD, 0, PCT, 0)
connect(PCT, 4, PCNOW, 1); connect(PCT, 3, PCONE, 0); connect(PCONE, 0, PCNEW, 1); connect(PCT, 2, PCSET, 0)
connect(PCSET, 1, PCFLIP, 0); connect(PCFLIP, 0, PCNOT, 0); connect(PCNOT, 0, PCFLIP, 1); connect(PCNOT, 0, PCVAL, 1); connect(PCSET, 0, PCVAL, 0)
connect(PCVAL, 0, PCSEND, 0); connect(PCSEND, 0, VST, 0)
PCMENU = pobj("qlim 100 @defer 1", 1950, 615, 110, ins=2); connect(PCT, 1, PCMENU, 0); connect(PCMENU, 0, RCSHOW, 0)     # the menu shows the number meanwhile
# the panel. While presets are being written to the plugin it waits
PCWAIT = pobj("delay 300", 1600, 790, 70, ins=2, outtype=["bang"]); PCDL = pobj("deferlow", 1600, 815, 60); PCFREE = pobj("gate 2 1", 1600, 840, 60, ins=2, outs=2)
UIT = pobj("t b b b b", 1600, 870, 70, outs=4, outtype=["bang"] * 4)
UICLOSE = pmsg("0", 1680, 895, 30); UIOPEN = pmsg("1", 1600, 895, 30)
PUWAIT = pobj("delay 1200", 1750, 895, 70, ins=2, outtype=["bang"]); PUDL = pobj("deferlow", 1750, 920, 60); PUFREE = pobj("gate 2 1", 1750, 945, 60, ins=2, outs=2)
PUNEW = pobj("sel 0", 1850, 945, 50, ins=2, outs=2, outtype=["bang", ""])
connect(PCT, 0, PCWAIT, 0); connect(PCWAIT, 0, PCDL, 0); connect(PCDL, 0, PCFREE, 1); connect(PCFREE, 1, PCWAIT, 0); connect(PCFREE, 0, UIT, 0)
connect(UIT, 3, PCZERO, 0); connect(PCZERO, 0, PCNEW, 1); connect(UIT, 3, UICLOSE, 0); connect(UIT, 2, PCNOW, 0); connect(PCNOW, 0, RC, 0); connect(UIT, 1, UIOPEN, 0); connect(UIT, 0, PUWAIT, 0)
# PUSH: every control once more. A toggle flips with a bang, so a copy of its value is sent. If a program change came in the meantime,
# what was sent is the preset before: call the new one again
PUSH = pobj("t b b", 1950, 970, 40, outs=2, outtype=["bang", "bang"]); PUASK = pobj("sel 1", 1950, 1020, 50, ins=2, outs=2, outtype=["bang", ""]); PUNOW = pobj("i 1", 1950, 1045, 40, ins=2, outtype=["int"])
PUNEWG = pobj("gate 2 1", 1850, 1000, 60, ins=2, outs=2)             # what the answer of PCNEW is for: 1 = quiet for long, 2 = after a push
PUG1 = pmsg("1", 1780, 975, 30); PUG2 = pmsg("2", 2010, 995, 30); PUGT = pobj("t b b", 1750, 970, 40, outs=2, outtype=["bang", "bang"]); PUGU = pobj("t b b", 1950, 995, 40, outs=2, outtype=["bang", "bang"])
connect(PUWAIT, 0, PUDL, 0); connect(PUDL, 0, PUFREE, 1); connect(PUFREE, 0, PUGT, 0); connect(PUGT, 1, PUG1, 0); connect(PUG1, 0, PUNEWG, 0); connect(PUGT, 0, PCNEW, 0)
connect(PCNEW, 0, PUNEWG, 1); connect(PUNEWG, 0, PUNEW, 0); connect(PUNEW, 0, PUSH, 0)
connect(PUSH, 0, PUGU, 0); connect(PUGU, 1, PUG2, 0); connect(PUG2, 0, PUNEWG, 0); connect(PUGU, 0, PCNEW, 0); connect(PUNEWG, 1, PUASK, 0); connect(PUASK, 0, PUNOW, 0); connect(PCADD, 0, PUNOW, 1); connect(PUNOW, 0, PCSET, 0)
_kind = {q["box"]["id"]: q["box"]["maxclass"] for q in boxes}
for g in [CGATE] + LFO_GATES: connect(UICLOSE, 0, g, 0); connect(UIOPEN, 0, g, 0)
connect(PUSH, 1, REFRESH, 0)
for q in LFO_KEEP.values(): connect(PUSH, 1, q, 0)
for bid in CTRL_PATH:
    if _kind[bid] == "live.text":
        _i = uobj("i 0", 1500 + len(boxes) % 40 * 45, 0, 40, ins=2, outtype=["int"]); connect(bid, 0, _i, 1); connect(PUSH, 1, _i, 0)
        connect(_i, 0, CTRL_PATH[bid][4], 0)
SFGATE = sobj("gate 1 1", 60, 435, 60, ins=2); connect(SFTT, 1, SFGATE, 1); connect(SFGATE, 0, SFBYTES, 0)            # the path of the SFZ file as well
connect(UICLOSE, 0, SFGATE, 0); connect(UIOPEN, 0, SFGATE, 0); connect(PUSH, 1, SFP, 0)

# -- writing the presets to the plugin, on the main thread: all of them once the set has loaded or the sound engine started, one after it was
# saved. "Preset Write" 1 tells the plugin that what follows is not for the sound; then come a preset's values, its LFOs and its file, and
# "Preset Write" n + 1 (n + 33 with a file) stores them. Only presets that are something else than the default sound are
# written; it comes last, for all the others (66). In between it waits longer than an audio buffer lasts. At the end 0, and the controls are sent again.
UGAP = 80
UREQ = uobj("gate 2 1", 0, 0, 60, ins=2, outs=2)                      # a number: 0 = all, 1..32. While it is writing: all of them once more, afterwards
UAGAIN = uobj("i 0", 200, 60, 40, ins=2, outtype=["int"]); UATB = uobj("t b", 200, 25, 30, outtype=["bang"]); UA1 = umsg("1", 240, 40); UA0 = umsg("0", 280, 40)
UST = uobj("t b i i b", 0, 30, 70, outs=4, outtype=["bang", "int", "int", "bang"])
UBUSY = umsg("2", 400, 40); UIDLE = umsg("1", 440, 40)
UEND = uobj("expr $i1 + ($i1 == 0) * %d" % (PRESET_SLOTS + 1), 100, 60, 90, outtype=["int"]); UBEG = uobj("expr max($i1\\, 1)", 40, 75, 90, outtype=["int"]); UN = uobj("i 0", 0, 100, 40, ins=2, outtype=["int"])
UWR = uobj("expr $i1 / 66.", 500, 60, 80, outtype=["float"]); UWP = uobj('prepend "Preset Write"', 500, 90, 130); UHOLD = umsg("1", 500, 30); UDONE = umsg("0", 540, 30)
UD1 = uobj("delay %d" % UGAP, 0, 65, 60, ins=2, outtype=["bang"]); UL1 = uobj("deferlow", 0, 82, 60)
connect(UREQ, 1, UATB, 0); connect(UATB, 0, UA1, 0); connect(UA1, 0, UAGAIN, 1); connect(UREQ, 0, UST, 0)
connect(UST, 3, UBUSY, 0); connect(UST, 3, UICLOSE, 0); connect(UST, 3, UA0, 0); connect(UA0, 0, UAGAIN, 1); connect(UST, 3, UHOLD, 0); connect(UHOLD, 0, UWR, 0); connect(UWR, 0, UWP, 0); connect(UWP, 0, VST, 0)
for _m in (UBUSY, UIDLE): connect(_m, 0, UREQ, 0); connect(_m, 0, PCFREE, 0); connect(_m, 0, PUFREE, 0)
connect(UST, 2, UEND, 0); connect(UST, 1, UBEG, 0); connect(UBEG, 0, UN, 1); connect(UST, 0, UD1, 0); connect(UD1, 0, UL1, 0); connect(UL1, 0, UN, 0)
# number UN: past the end, the defaults (33), or a preset
UT = uobj("t i i", 0, 125, 40, outs=2, outtype=["int", "int"]); UGO = uobj("expr ($i1 <= $i2) + 1", 100, 145, 130, ins=2, outtype=["int"]); UG = uobj("gate 2 1", 0, 170, 60, ins=2, outs=2)
connect(UEND, 0, UGO, 1); connect(UN, 0, UT, 0); connect(UT, 1, UGO, 0); connect(UGO, 0, UG, 0); connect(UT, 0, UG, 1)
US0 = uobj("sel %d" % (PRESET_SLOTS + 1), 60, 200, 40, ins=2, outs=2, outtype=["bang", ""])
connect(UG, 1, US0, 0)
# a preset's values: normalized all at once, then each with its name. They don't pass the controls' gate, which is closed
HPUNP = normalizer(PX0, UY + 1450, 600, [CTRL_PATH[bid][1:4] for bid, _, _ in _ctrls])
_hf = uobj("listfunnel 0", 0, 1510, 90, outtype=["list"]); _hu = uobj("unpack 0 0.", 0, 1535, 70, outs=2, outtype=["int", "float"]); _hn = uobj("zl lookup", 0, 1560, 70, ins=2, outs=2); _hs = uobj("tosymbol", 0, 1585, 60); _hp = uobj("pack s 0.", 0, 1610, 60, ins=2)
_hb = uobj("loadbang", 200, 1510, 60, outtype=["bang"]); _hl = umsg(" ".join('"%s"' % CTRL_PATH[bid][0] for bid, _, _ in _ctrls), 200, 1535, 300)
connect(_hb, 0, _hl, 0); connect(_hl, 0, _hn, 1); connect(HPUNP, 0, _hf, 0); connect(_hf, 0, _hu, 0); connect(_hu, 1, _hp, 1); connect(_hu, 0, _hn, 0); connect(_hn, 0, _hs, 0); connect(_hs, 0, _hp, 0); connect(_hp, 0, VST, 0)
UQ = uobj("i", 700, 400, 40, ins=2, outtype=["int"])                   # a preset's LFOs (100: there is none, so the default ones)
for _q in lfo_query(1100, LFO_FAST): connect(UQ, 0, _q, 0)
UCOM = uobj("i 0", 300, 450, 40, ins=2, outtype=["int"])               # what Preset Write will be
UD2 = uobj("delay %d" % UGAP, 200, 450, 60, ins=2, outtype=["bang"]); UL2 = uobj("deferlow", 200, 475, 60); UT2 = uobj("t b b", 200, 500, 40, outs=2, outtype=["bang", "bang"])
UD3 = uobj("delay %d" % UGAP, 200, 525, 60, ins=2, outtype=["bang"]); UL3 = uobj("deferlow", 200, 550, 60)
connect(UD2, 0, UL2, 0); connect(UL2, 0, UT2, 0); connect(UT2, 1, UCOM, 0); connect(UCOM, 0, UWR, 0); connect(UT2, 0, UD3, 0); connect(UD3, 0, UL3, 0)
UINC = uobj("i 0", 60, 575, 40, ins=2, outtype=["int"]); UPL = uobj("+ 1", 60, 600, 40, ins=2, outtype=["int"]); UNX = uobj("t b i", 60, 625, 40, outs=2, outtype=["bang", "int"]); UL4 = uobj("deferlow", 60, 650, 60)
connect(UN, 0, UINC, 1); connect(UL3, 0, UINC, 0); connect(UINC, 0, UPL, 0); connect(UPL, 0, UNX, 0); connect(UNX, 1, UN, 1); connect(UNX, 0, UL4, 0); connect(UL4, 0, UN, 0)
# the defaults. The LFOs compare with what was sent last (FC): from here on with nothing, the plugin may be a new one
UZ = uobj("t b b b b b", 60, 230, 80, outs=5, outtype=["bang"] * 5); UZV = umsg(DEFAULT_VALUES, 0, 390, 300); UZQ = umsg("100", 740, 370); UZC = umsg("66", 340, 420)
connect(US0, 0, UZ, 0); connect(UZ, 3, UZC, 0); connect(UZC, 0, UCOM, 1); connect(UZ, 2, UZV, 0); connect(UZV, 0, HPUNP, 0); connect(UZ, 1, UZQ, 0); connect(UZQ, 0, UQ, 0); connect(UZ, 0, UD2, 0)
for _f in LFO_NEW: connect(UST, 3, _f, 0)
# a preset: is it something else than the defaults (its values, or LFOs that were saved)?
UP = uobj("t b i i i b", 160, 230, 80, outs=5, outtype=["bang", "int", "int", "int", "bang"])
UF0 = umsg("0", 420, 255); UF1 = umsg("1", 460, 330); UF = uobj("i 0", 420, 355, 40, ins=2, outtype=["int"])
ULQ = uobj("expr ($i1 - 1) * %d + 1" % LFOS, 420, 280, 130, outtype=["int"]); ULC = uobj("coll ---monolfos", 420, 305, 100, outs=4, outtype=["", "", "", "bang"]); ULB = uobj("t b", 540, 305, 30, outtype=["bang"])
HPCOLL = uobj("coll ---monopresets", 160, 260, 130, ins=1, outs=4, outtype=["", "", "", "bang"]); HPSL = uobj("zl slice 1", 160, 285, 70, ins=2, outs=2)
UV = uobj("t l l b", 160, 310, 50, outs=3, outtype=["", "", "bang"]); UREG = uobj("zl reg", 160, 390, 50, ins=2, outs=2); UCMP = uobj("zl compare", 240, 335, 70, ins=2, outs=2, outtype=["int", ""]); UC0 = uobj("sel 0", 240, 360, 40, ins=2, outs=2, outtype=["bang", ""])
UDEF = umsg(DEFAULT_VALUES, 320, 335, 90)
connect(US0, 1, UP, 0); connect(UP, 4, UF0, 0); connect(UF0, 0, UF, 1); connect(UP, 3, ULQ, 0); connect(ULQ, 0, ULC, 0); connect(ULC, 0, ULB, 0); connect(ULB, 0, UF1, 0); connect(UF1, 0, UF, 1)
connect(UP, 2, HPCOLL, 0); connect(HPCOLL, 0, HPSL, 0); connect(HPSL, 1, UV, 0); connect(UV, 2, UDEF, 0); connect(UDEF, 0, UCMP, 1); connect(UV, 1, UREG, 1); connect(UV, 0, UCMP, 0); connect(UCMP, 0, UC0, 0); connect(UC0, 0, UF1, 0)
UWHO = uobj("i 0", 620, 330, 40, ins=2, outtype=["int"]); UYES = uobj("sel 1 0", 420, 380, 50, ins=3, outs=3, outtype=["bang", "bang", ""])
connect(UP, 1, UWHO, 1); connect(UP, 0, UF, 0); connect(UF, 0, UYES, 0); connect(UYES, 1, UINC, 0)       # nothing in it: the next
UY1 = uobj("t b b b", 420, 400, 50, outs=3, outtype=["bang"] * 3); UWT = uobj("t i i i", 620, 355, 50, outs=3, outtype=["int"] * 3)
UPC = uobj("+ 1", 640, 380, 40, ins=2, outtype=["int"]); USQ = uobj("coll ---monosfz", 800, 380, 110, outs=4, outtype=["", "", "", "bang"]); USN = uobj("zl nth 2", 800, 405, 60, ins=2, outs=2); USS = uobj("tosymbol", 800, 430, 60)
UST2 = uobj("t s b", 800, 455, 40, outs=2, outtype=["", "bang"]); USA = uobj("atoi @utf8 1", 800, 510, 90, ins=2); USR = uobj("route symbol", 800, 480, 80, ins=2, outs=2); USF = uobj("i 0", 900, 455, 40, ins=2, outtype=["int"]); USP = uobj("+ %d" % (PRESET_SLOTS + 1), 900, 480, 60, ins=2, outtype=["int"])
connect(UYES, 0, UY1, 0); connect(UY1, 2, UREG, 0); connect(UREG, 0, HPUNP, 0); connect(UY1, 1, UWHO, 0); connect(UWHO, 0, UWT, 0); connect(UWT, 2, UPC, 0); connect(UPC, 0, UCOM, 1); connect(UWT, 1, USF, 1); connect(UWT, 1, UQ, 0)
connect(UWT, 0, USQ, 0); connect(USQ, 0, USN, 0); connect(USN, 0, USS, 0); connect(USS, 0, UST2, 0); connect(UST2, 1, USF, 0); connect(USF, 0, USP, 0); connect(USP, 0, UCOM, 1); connect(UST2, 0, USR, 0)
connect(USR, 0, USA, 0); connect(USR, 1, USA, 0); connect(USA, 0, SFPAD, 0); connect(UY1, 0, UD2, 0)
# done: back to the sound
UFT = uobj("t b", 0, 200, 30, outtype=["bang"]); UD5 = uobj("delay %d" % UGAP, 0, 250, 60, ins=2, outtype=["bang"]); UL5 = uobj("deferlow", 0, 275, 60); UFIN = uobj("t b b b", 0, 300, 50, outs=3, outtype=["bang"] * 3); UAS = uobj("sel 1", 0, 350, 40, ins=2, outs=2, outtype=["bang", ""])
connect(UG, 0, UFT, 0); connect(UFT, 0, UDONE, 0); connect(UDONE, 0, UWR, 0); connect(UFT, 0, UD5, 0); connect(UD5, 0, UL5, 0); connect(UL5, 0, UFIN, 0)
connect(UFIN, 2, UIDLE, 0); connect(UFIN, 2, UIOPEN, 0); connect(UFIN, 1, PUSH, 0); connect(UFIN, 0, UAGAIN, 0); connect(UAGAIN, 0, UAS, 0)
UALL = umsg("0", 0, -30); connect(UAS, 0, UALL, 0); connect(UALL, 0, UREQ, 1)
# when: the set has loaded; from then on also when the sound engine starts or the device is turned on (values may not arrive while it is off)
connect(SVDONE, 0, UREQ, 1)
USD = uobj("delay 1500", 100, -60, 70, ins=2, outtype=["bang"]); USDL = uobj("deferlow", 100, -35, 60); USG = uobj("gate 1 0", 0, -60, 60, ins=2); USON = uobj("sel 1", 100, -90, 40, ins=2, outs=2, outtype=["bang", ""])
connect(_dsp, 0, USON, 0); connect(THIS, 1, USON, 0); connect(USON, 0, USD, 0); connect(USD, 0, USDL, 0); connect(USDL, 0, USG, 1); connect(USG, 0, UALL, 0)
connect(LDG, 0, USG, 0); connect(LDG, 0, UALL, 0)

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
        "description": "MONO bassline synth (hosts MONO.vst3)",
        "digest": "", "tags": "", "style": "", "subpatcher_template": "",
        "assistshowspatchername": 0,
        "boxes": list(reversed(boxes)), "lines": lines,
        "dependency_cache": [], "is_mpe": 1,   # MPE on: Live sends per-note pitch bend (clip pitch expression)
        "latency": int(NOTE_DELAY * 48),   # Defined Latency (samples) at 48 kHz; the device resets it for the current rate on load
        "minimum_live_version": "", "minimum_max_version": "", "platform_compatibility": 0,
        "autosave": 0,
    }
}

body = json.dumps(patcher, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n\x00"
data = (b"ampf" + struct.pack("<I", 4) + b"iiii" +
        b"meta" + struct.pack("<I", 4) + b"\x00\x00\x00\x00" +
        b"ptch" + struct.pack("<I", len(body)) + body)
open(OUT, "wb").write(data)
print("wrote", OUT, len(data), "bytes,", len(boxes), "boxes,", len(lines), "lines")
