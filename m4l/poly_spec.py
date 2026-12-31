"""What POLY's device (make_poly.py), its voice (poly_voice.genexpr) and the tests have to agree on."""
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = "1.7.4"
VOICES = 8
OVERSAMPLING = 4

WAVES = ["Moog Saw", "Moog Square", "TB-303 Saw", "TB-303 Square", "Juno-60 Saw", "Juno-60 Square", "SH-101 Saw", "SH-101 Square",
         "MS-20 Saw", "MS-20 Square", "808 Sine", "Sine"]

# the matrix. Sets and presets store the place in these lists
SOURCES = ["Off", "Amp Env", "Filter Env", "Pitch Env", "Velocity", "Key", "Random", "Mod Wheel", "Pressure", "Slide", "Mod Env"]
# An amount is a number from -100 to 100 in the unit of what it moves, if that has one: 12 for Pitch is 12 st, for Drive 12 dB. The others are in per cent.
OCT, TURN = 100 / 12, 100 / 360     # 100 st in octaves, 100 degrees in turns
UNITS = {"Pitch": "st.", "O2 Tune": "st.", "Cutoff": "st", "F2 Cutoff": "st", "HP Freq": "st", "Filter Env": "st", "F2 Env": "st", "Pitch Depth": "st",
         "Drive": "dB", "Mud": "dB", "Osc Phase": "deg", "Uni Phase": "deg", "Uni Detune": "ct", "Wave": "wav"}     # st.: with decimals
DESTS = [   # with what 100 adds there, in the units of the voice; in the order of the panel
    ("Off", 0), ("Pitch", 100), ("Osc Level", 1), ("Sub Level", 1), ("Osc Phase", TURN), ("Wave", 100),
    ("O2 Level", 1), ("O2 Tune", 100), ("O2 FM", 1), ("O2 X-Mod", 1), ("O2 AM", 1),
    ("Uni Phase", TURN), ("Uni Detune", 100), ("Uni Blend", 1), ("Glide", 1), ("Spread", 1),
    ("Cutoff", OCT), ("Resonance", 1), ("Filter FM", 1), ("Filter Sat", 1), ("Filter Env", 100), ("Filter Vel", 100), ("Filter Key", 100),
    ("F2 Cutoff", OCT), ("F2 Resonance", 1), ("F2 FM", 1), ("F2 Sat", 1), ("F2 Env", 100), ("F2 Vel", 100), ("F2 Key", 100), ("HP Freq", OCT),
    ("Drive", 100), ("Drive Tone", 100), ("Volume", 1), ("Mud", 100),
    ("Amp Attack", 1), ("Amp Decay", 4), ("Amp Sustain", 1), ("Amp Release", 1), ("Amp A Curve", 1), ("Amp D Curve", 1), ("Amp R Curve", 1),
    ("Flt Attack", 1), ("Filter Decay", 4), ("Flt Sustain", 1), ("Flt Release", 1), ("Flt A Curve", 1), ("Flt D Curve", 1), ("Flt R Curve", 1),
    ("Pitch Depth", 100), ("Pit Attack", 1), ("Pit Decay", 1), ("Pit Sustain", 1), ("Pit Release", 1), ("Pit A Curve", 1), ("Pit D Curve", 1), ("Pit R Curve", 1),
    ("Mod Attack", 1), ("Mod Decay", 1), ("Mod Sustain", 1), ("Mod Release", 1), ("Env Time", 4), ("LFO Time", 4),
] + [("LFO %d Depth" % (k + 1), 100) for k in range(8)] + [("Mod %d Amt" % (k + 1), 100) for k in range(6)] + [("Mod Env Amt", 100)]      # these 15 stay together: see dhold
# what the menus call them: the two filters alike
_SHOWN = {"Cutoff": "Flt1 Cutoff", "Resonance": "Flt1 Res", "Filter FM": "Flt1 FM", "Filter Sat": "Flt1 Sat", "Filter Env": "Flt1 Env", "Filter Vel": "Flt1 Vel", "Filter Key": "Flt1 Key",
          "F2 Resonance": "Flt2 Res", "Filter Decay": "Flt Decay"}
DEST_NAMES = [_SHOWN.get(d[0], d[0].replace("O2 ", "Osc 2 ").replace("F2 ", "Flt2 ")) for d in DESTS]

LFOS, LFO_POINTS = 8, 32
LFO_TO = ["Cutoff", "Resonance", "O2 FM", "O2 X-Mod", "Filter FM", "Pitch", "Osc Level", "Filter Env"]      # where each LFO goes in a new device, by its name in DESTS
LFO_FIELDS = ["rate", "mode", "rise", "delay", "smooth", "bipolar", "depth", "to"]
RATE_NAMES = ["8 Bars", "4 Bars", "2 Bars", "1 Bar", "1/2D", "1/2", "1/4D", "1/2T", "1/4", "1/8D", "1/4T", "1/8", "1/16D", "1/8T",
              "1/16", "1/16T", "1/32", "0.1 Hz", "0.25 Hz", "0.5 Hz", "1 Hz", "2 Hz", "4 Hz", "6 Hz", "10 Hz"]
RATES = [32, 16, 8, 4, 3, 2, 1.5, 4 / 3, 1, 0.75, 2 / 3, 0.5, 0.375, 1 / 3, 0.25, 1 / 6, 0.125, 0.1, 0.25, 0.5, 1, 2, 4, 6, 10]   # quarters, then Hz
RATIOS = [2, 0.5, 4, 1, 2, 0.5, 4, 1.5, 0.5, 2, 3, 1, 1.5, 4, 2, 3, 4, 5, 6, 7, 8]      # Octaves, Fifths, Harmonics: copies 1..7

# the buffer~ all voices read: 32 points for each LFO, 8 places of settings for each, the matrix (source, destination, amount) and tables
SETTINGS = LFOS * LFO_POINTS
MATRIX = SETTINGS + LFOS * 8
MATRIX_ROWS = 7                 # the last one is the mod envelope's own
RATES_AT = MATRIX + MATRIX_ROWS * 3 + 3
RATIOS_AT = RATES_AT + len(RATES)
CHANNELS = 400                  # for each MIDI channel: bend in semitones, mod wheel, pressure, slide
NOTES = 464                     # for each voice its key (channel * 128 + note + 1), then for each if it is held
TIME = 480                      # the song's place in quarters, the time in seconds, the tempo, the number of the last note
PRESSURE = 512                  # polyphonic pressure for each note
# the four analog filters (a cascade of four poles): what their knobs do, as measured by the Pulp project. For each model 7 rows of 21 numbers, for
# Resonance at 0, 5 .. 100 %: feedback, its make-up, headroom, cross-modulation, level (dB), drift of the cutoff (ct) and of the feedback.
# Then the Minimoog's cutoff: 9 knob positions, log2 of their Hz, and for the knob at 0, 5 .. 100 % its level and its headroom
FILTERS = ["Para", "Juno", "Jupiter-8", "Prophet-5", "Minimoog"]
ODD = ["Comb", "Comb Odd", "Phaser 4", "Phaser 8", "Flanger", "Flanger Neg", "Distressor", "Vowel", "None"]      # after them in the menu, one entry each
SAT_DB = [14, 9.8, 8.8, 11.5, 2.4, 4.3, 14.6, 4.3, 6.2, 14.3, -1.8, 2.7, 7.9, 2, 3.3, 2, 1.6, 3.2, 3.2, 3, 2.5, 2.3, 2.3, 3.5]      # by the voice's number of the filter
COMB_SIZE = 40000              # samples: a period of 20 Hz at 4 x 192 kHz
VOWELS = [((300, 870, 2240), (1, .45, .2)), ((500, 900, 2400), (1, .5, .2)), ((730, 1090, 2440), (1, .7, .3)), ((530, 1840, 2480), (1, .55, .4)), ((270, 2290, 3010), (1, .4, .35))]       # U O A E I
FILTERS_AT = 640
KNOB_AT = FILTERS_AT + (len(FILTERS) - 1) * 7 * 21
METERS_AT = KNOB_AT + 18 + 42   # what the voices tell the device: whose turn it is, if a knob is being moved, and then METERS
TRIM = 0.4                      # the level of a voice: room for chords. A single note peaks near -10 dB, a chord of three near -3


# what a filter has for itself; filter 2 is the same code with _2 after these names, and destinations of its own
FILTER_OWN = """ftype cutoff reso filfm filenv filvel filkey snapmask scut sres sffm snapat snapon cutnow cutby kres kffm z1 z2 z3 z4 z5 z6 model mtype kfeed ksat kcross klevel
    kpole swapped swapfade dcut dfeed dseed dwait combat combfill kdamp kfb kin kq kpush kslope katt krel kblock comb apz vowg vowl dlaw cutoct noteoct sway filsat ssat ksatin ksatmix ksatout""".split()
FILTER_DESTS = {"CUTOFF": "F2_CUTOFF", "RESONANCE": "F2_RESONANCE", "FILTER_FM": "F2_FM", "FILTER_ENV": "F2_ENV", "FILTER_KEY": "F2_KEY", "FILTER_VEL": "F2_VEL", "FILTER_SAT": "F2_SAT"}
def second(code):
    code = re.sub(r"\b(%s)\b" % "|".join(FILTER_OWN), r"\1_2", code)
    return re.sub(r"@(%s)@" % "|".join(FILTER_DESTS), lambda m: "@%s@" % FILTER_DESTS[m[1]], code)


# the knobs that can be moved: name, destination, the least, the most and the exponent of its travel; where the modulation has it now, in its own unit;
# if it is moved although nothing in the matrix or from an LFO goes there; and what else could be the strongest (amount, colour).
# Colours: 0 other, 1..8 the LFOs, 9..12 the envelopes
def _meters():
    timed = "peek(ddeep, @ENV_TIME@) > 0"; also_time = lambda by: [("peek(ddeep, @ENV_TIME@) * %g" % by, "peek(dhue, @ENV_TIME@)")]
    own = lambda knob, dst: "max(abs(%s), peek(ddeep, @%s@))" % (knob, dst)
    m = [("Tune", "PITCH", -12, 12, 1, "tune + peek(dmod, @PITCH@) + qv * depthnow", "depthnow != 0", [(own("q_depth", "PITCH_DEPTH"), "11")]),
         ("Osc Level dB", "OSC_LEVEL", -60, 6.0206, 0.1379, "indb(k1)", "", []),
         ("O2 Level dB", "O2_LEVEL", -60, 6.0206, 0.1379, "indb(k2)", "peek(ddeep, @OSC_LEVEL@) > 0 && levelgain != 1 && s2 > 0", [("(levelgain != 1) * peek(ddeep, @OSC_LEVEL@)", "peek(dhue, @OSC_LEVEL@)")]),
         ("O2 Semi", "O2_TUNE", -12, 12, 1, "stune2 + peek(dmod, @O2_TUNE@)", "", []),
         ("Sub Level dB", "SUB_LEVEL", -60, 6.0206, 0.1379, "indb(ksub)", "", []),
         ("Osc Phase", "OSC_PHASE", 0, 360, 1, "360 * frac1(ophase / 360 + peek(dmod, @OSC_PHASE@))", "", []),
         ("Unison Phase", "UNI_PHASE", 0, 360, 1, "360 * frac1(phs)", "", []), ("Unison Detune", "UNI_DETUNE", 0, 50, 1, "cents", "", []),
         ("Unison Blend", "UNI_BLEND", 0, 100, 1, "100 * blend", "", []),
         ("Glide", "GLIDE", 0, 2000, 3, "turned(glidems, 0, 2000, peek(dmod, @GLIDE@))", "", []), ("Spread", "SPREAD", 0, 100, 1, "100 * (sspread + peek(dmod, @SPREAD@))", "", []),
         ("Cutoff Hz", "CUTOFF", 20, 20000, 4, "exp2(cutoct)", "filenv + peek(dmod, @FILTER_ENV@) > 0 || sway != 0",
          [(own("filenv", "FILTER_ENV") + " / 12", "10")]),
         ("Resonance", "RESONANCE", 0, 100, 1, "100 * kres", "", []), ("Filter FM", "FILTER_FM", 0, 100, 1, "50 * kffm", "", []),
         ("Filter Env Amount", "FILTER_ENV", 0, 96, 1, "filenv + peek(dmod, @FILTER_ENV@)", "", []), ("Filter Velocity", "FILTER_VEL", 0, 100, 1, "filvel + peek(dmod, @FILTER_VEL@)", "", []),
         ("Filter Key Track", "FILTER_KEY", 0, 100, 1, "filkey + peek(dmod, @FILTER_KEY@)", "", []),
         ("Filter Sat", "FILTER_SAT", 0, 100, 1, "100 * clip(ssat + peek(dmod, @FILTER_SAT@), 0, 1)", "", []), ("HP Freq", "HP_FREQ", 20, 2000, 3, "exp2(shp + peek(dmod, @HP_FREQ@))", "", []),
         ("Drive", "DRIVE", 0, 36, 1, "kdrive", "", []), ("Drive Tone", "DRIVE_TONE", -100, 100, 1, "stone + peek(dmod, @DRIVE_TONE@)", "", []),
         ("Output", "VOLUME", -24, 12, 1, "indb(abs(sout)) + indb(volgain * clip(1 + peek(dmod, @VOLUME@), 0, 2))", "", []), ("Bell Gain", "MUD", -24, 0, 1, "smud + peek(dmod, @MUD@)", "", [])]
    for name, d, v, q, longest in (("Amp", "AMP", "a", "ssua", 10000), ("Filter", "FLT", "f", "ssuf", 10000), ("Pitch", "PIT", "q", "ssuq", 5000), ("Mod", "MOD", "n", "ssun", 10000)):
        dec = "FILTER_DECAY" if v == "f" else d + "_DECAY"
        m += [(name + " Attack", d + "_ATTACK", 0, 2000, 3, "turned(%s_at, 0, 2000, peek(dmod, @%s_ATTACK@))" % (v, d), "", []),
              (name + " Decay", dec, 1, longest, 3, v + "de", timed + (" && ade < 9999.5" if v == "a" else ""), also_time(1 if v in "af" else 0.25)),
              (name + " Sustain", d + "_SUSTAIN", 0, 100, 1, "100 * (%s + peek(dmod, @%s_SUSTAIN@))" % (q, d), "", []),
              (name + " Release", d + "_RELEASE", 0, 5000 if v == "q" else 10000, 3, v + "re", timed, also_time(0.25))]
    names = {"Cutoff Hz": "F2 Cutoff Hz", "Resonance": "F2 Resonance", "Filter FM": "F2 FM", "Filter Env Amount": "F2 Env Amount", "Filter Velocity": "F2 Velocity", "Filter Key Track": "F2 Key Track", "Filter Sat": "F2 Sat"}
    m += [(names[q[0]], FILTER_DESTS[q[1]]) + q[2:5] + (second(q[5]), second(q[6]), [(second(a), h) for a, h in q[7]]) for q in m if q[0] in names]
    return m + [("Pitch Env Depth", "PITCH_DEPTH", -48, 48, 1, "depthnow", "", []), ("O2 FM", "O2_FM", 0, 100, 1, "100 * (sfm + peek(dmod, @O2_FM@))", "", []),
                ("O2 X-Mod", "O2_XMOD", 0, 100, 1, "100 * (sxm + peek(dmod, @O2_XMOD@))", "", []), ("O2 AM", "O2_AM", 0, 100, 1, "100 * (sam + peek(dmod, @O2_AM@))", "", [])]


METERS = _meters()
BUFFER_SIZE = METERS_AT + 2 + len(METERS)


def meter_code():
    """each knob's place in 0..99 of its travel + 128 x its colour, or 100 if nothing moves it"""
    o = ""
    for i, (name, dst, lo, hi, ex, x, on, also) in enumerate(METERS):
        o += "\t\tto = 100;\n\t\tmost = peek(ddeep, @%s@);\n\t\tif (%s(most > 0%s)) {\n\t\t\thue = peek(dhue, @%s@);\n" % (dst, "f2on && " if name.startswith("F2 ") else "", " || (%s)" % on if on else "", dst)      # none on a second filter at rest
        for amount, colour in also:
            o += "\t\t\tx = %s;\n\t\t\tif (x > most) {\n\t\t\t\tmost = x;\n\t\t\t\thue = %s;\n\t\t\t}\n" % (amount, colour)
        o += "\t\t\tto = travel(%s, %g, %.12g, %.12g) + 128 * hue;\n\t\t\tmoving = 1;\n\t\t}\n\t\tpoke(lfob, to, %d);\n" % (x, lo, hi, 1 / ex, METERS_AT + 2 + i)
    return o


def pack(x, y, curve):
    """a point of an LFO: x in 1/768 of the cycle, y in 0..100, the curve of the line that ends there in -10..10"""
    return 1 + x * 2121 + y * 21 + curve + 10


def filter_tables():
    """from core/signal/include/pulp/signal/analog_vcf.hpp of https://github.com/Generous-Corp/pulp, MIT, see THIRD_PARTY_NOTICES.md.
    All its knob positions are multiples of 5 %, so straight lines between 21 numbers give the same curves"""
    def grid(knots, values, by=1.0):
        r = []
        for i in range(21):
            x = min(max(i / 20, knots[0]), knots[-1]); k = next(k for k in range(1, len(knots)) if x <= knots[k] + 1e-9)
            r.append(by * (values[k - 1] + (x - knots[k - 1]) / (knots[k] - knots[k - 1]) * (values[k] - values[k - 1])))
        return r
    same, seven, law = (lambda v: [v] * 21), [0, .25, .5, .6, .75, .9, 1], [0, .6, .9, 1]
    t = [grid([0, .2, .3, .4, .5, .6, .7, .8, .85, .9, .95, 1], [0, .213, .314, .407, .490, .573, .653, .743, .775, .870, .93, 1], 4.3),
         same(.21), same(1), same(0), same(0), same(0), same(0),
         grid(seven, [0, .349, .579, .622, .793, .921, 1], 3.53), same(.14), same(1.5), same(0), same(0), same(0), same(0),
         grid(seven, [0, .583, .7634, .963, .975, .99, 1], 4.3), grid(law, [0, 0, .066, .083]), grid(law, [1, 1, 1.9, 2.21]), grid(law, [0, 0, .3, .33]), same(0), same(0), same(0),
         grid(seven, [.079, .079, .079, .52, .9, .97, 1], 4.3), same(0), grid(law, [1, 1, 1.3, 1.421]), grid(law, [0, 0, .26, .29]), grid(law, [0, 0, -2.3, -3.07]),
         grid(law, [0, 0, 12, 13]), grid(law, [0, 0, .0015, .0017]),
         [0, .35, .45, .55, .65, .75, .85, .95, 1], [math.log2(f) for f in (20, 126, 347, 821, 1641, 3414, 7393, 12975, 17187)],
         grid([0, .1, .3, 1], [1, 1, 1.3396, 1.3396]), grid([.35, .55, .65, .75, .85, .95, 1], [1, .72, 1.163, 1.7, .92, .752, .752], 1 / 1.3396)]
    return [v for row in t for v in row]


def buffer_start():
    """the buffer~ as the device fills it when it loads, with the LFOs at a triangle and everything off"""
    b = [0.0] * BUFFER_SIZE
    for l in range(LFOS):
        for i, p in enumerate((pack(0, 0, 0), pack(384, 100, 0), pack(768, 0, 0))):
            b[l * LFO_POINTS + i] = p
        b[SETTINGS + l * 8] = 3
        b[SETTINGS + l * 8 + 7] = [d[0] for d in DESTS].index(LFO_TO[l])
    b[TIME + 2] = 120
    b[MATRIX + (MATRIX_ROWS - 1) * 3] = SOURCES.index("Mod Env")
    b[MATRIX + (MATRIX_ROWS - 1) * 3 + 2] = 50
    b[RATES_AT:RATES_AT + len(RATES)] = RATES
    b[RATIOS_AT:RATIOS_AT + len(RATIOS)] = RATIOS
    b[FILTERS_AT:METERS_AT] = filter_tables(); assert len(b) == BUFFER_SIZE
    return b


def two_filters(code):
    """//[FILTER ... //] is there for both; the copy goes where the next //(FILTER 2) is"""
    state = ""
    for kind in ("Param", "History", "Data"):
        for line in re.findall(r"^%s ([^;]*);" % kind, code, re.M):
            for q in re.findall(r"(\w+)(\([^)]*\))?", line):
                if q[0] in FILTER_OWN: state += "%s %s_2%s;\n" % (kind, q[0], q[1] if q[0] != "ftype" else "(%d)" % (14 + len(ODD)))
    code = code.replace("//(FILTER 2 STATE)\n", state)
    parts = re.split(r"^//\[FILTER\n(.*?)^//\]\n(.*?)^//\(FILTER 2\)\n", code, flags=re.M | re.S)
    assert len(parts) == 1 + 3 * 3, len(parts)
    return parts[0] + "".join(parts[k] + parts[k + 1] + second(parts[k]) + parts[k + 2] for k in range(1, len(parts), 3))


def voice_code():
    """poly_voice.genexpr with its constants"""
    norm = 1 / (1 - math.exp(-1.6))
    dc = 2 * (1 - (1 - math.exp(-1.6)) / 1.6) * norm - 1
    bias = math.tanh(0.35)
    names = {"ACID_NORM": norm, "ACID_DC": dc, "ACID_PEAK": 1 / (1 + dc), "TANH08": 1 / math.tanh(0.8), "TANH11": 1 / math.tanh(1.1),
             "TANH13": 1 / math.tanh(1.3), "TUBE": 1 / (1 - bias * bias), "TRIM": TRIM, "SETTINGS": SETTINGS, "MATRIX": MATRIX, "CHANNELS": CHANNELS, "NOTES": NOTES, "TIME": TIME, "PRESSURE": PRESSURE,
             "RATES": RATES_AT, "RATIOS": RATIOS_AT, "T1": 1.12, "T2": 1.12, "T3": 1.6, "T4": 0.86,      # as loud as the Para one at a low resonance
              "FILTERS": FILTERS_AT, "KNOB": KNOB_AT, "COMB_SIZE": COMB_SIZE, "TCOMB": 0.54, "TPHASER": 0.62, "TFLANGER": 0.62, "TDISTRESS": 0.95, "TVOWEL": 1.7, "TNONE": 0.75,      # as loud as the others
             "VOWELS": "\n".join("\tpoke(vowels, %.6f, %d);" % (x, v * 6 + i) for v, (f, g) in enumerate(VOWELS) for i, x in enumerate([math.log2(q) for q in f] + list(g))),
             "SATDB": "\n".join("\tpoke(satdb, %g, %d);" % (x, i) for i, x in enumerate(SAT_DB)),
             "DESTS": len(DESTS), "METERS_AT": METERS_AT, "METER_COUNT": len(METERS),
             "DSCALES": "\n".join("\tpoke(dscale, %.12g, %d);" % (s, i) for i, (_, s) in enumerate(DESTS) if s)}
    for i, (n, _) in enumerate(DESTS):
        names[re.sub("[ -]", "_", n.upper()).replace("X_MOD", "XMOD")] = i
    code = open(os.path.join(HERE, "poly_voice.genexpr")).read().replace("@METERS@\n", meter_code()); code = two_filters(code)
    code = re.sub("@([A-Z0-9_]+)@", lambda m: names[m[1]] if isinstance(names[m[1]], str) else "%.15g" % names[m[1]], code)
    # several results at once go to plain variables first, and from there to the Historys
    histories = {n for d in re.findall(r"^History ([^;]*);", code, re.M) for n in re.findall(r"(\w+)\(", d)}
    count = 0

    def split(m):
        nonlocal count
        left, after = [], ""
        for n in m[2].split(", "):
            if n in histories:
                count += 1
                after += " %s = got%d;" % (n, count)
                n = "got%d" % count
            left.append(n)
        return m[1] + ", ".join(left) + " = " + m[3] + ";" + after
    return plain_calls(re.sub(r"^(\t*)(\w+(?:, \w+)+) = ([^;]*);", split, code, flags=re.M))


def plain_calls(code):
    """Every peek and every call of a function of our own becomes a statement by itself, before the one that uses it. In the middle of an
    expression (after ? or ||, in a condition) Max's compiler can lose the result: "variable tmp_peek_355 is not defined", and no sound."""
    own = re.findall(r"^(\w+)\([^)]*\) \{", code, re.M)
    call = re.compile(r"\b(?:%s)\(" % "|".join(["peek"] + own))
    count = 0

    def close(text, at):
        depth = 0
        for k in range(at, len(text)):
            depth += {"(": 1, ")": -1}.get(text[k], 0)
            if not depth:
                return k + 1

    def lift(text, tab):
        """(the statements before it, the text with their results)"""
        nonlocal count
        before, at = "", 0
        whole = re.match(r"[\w, ]+ = (?=(?:%s)\()" % "|".join(["peek"] + own), text)
        if whole and close(text, text.index("(", whole.end())) == len(text):
            at = text.index("(", whole.end()) + 1            # already by itself: only what is inside its brackets
        while True:
            found = [m for m in call.finditer(text, at)]
            if not found:
                return before, text
            m = found[-1]                                    # the last one has no other inside it
            end = close(text, m.end() - 1)
            count += 1
            before += "val_%d = %s;\n%s" % (count, text[m.start():end], tab)
            text = text[:m.start()] + "val_%d" % count + text[end:]

    out, start, at, depth = "", 0, 0, 0
    while at < len(code):
        ch = code[at]
        if code.startswith("//", at) and not code[start:at].strip():
            at = code.index("\n", at); out += code[start:at]; start = at
            continue
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if ch in ";{}" and not depth:
            text = code[start:at]; body = text.strip(); lead = text[:len(text) - len(text.lstrip())]
            if ch == "{" and not body.startswith("if ("):
                assert not call.search(body) or re.fullmatch(r"\w+\([^)]*\) ?", body + " "), "needs a line of its own: " + body
            elif body and call.search(body):
                before, body = lift(body, lead.rsplit("\n", 1)[-1])
                text = lead + before + body + (" " if ch == "{" else "")
            out += text + ch; start = at + 1
        at += 1
    return out + code[start:]
