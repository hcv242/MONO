#!/usr/bin/env python3
"""Runs two parts of the device's patch in a tiny simulation of the Max objects they use, because Max isn't available
in the build:
  * restoring saved presets: lists of every length released so far come back complete, new controls at their defaults
  * the ENV / MOD / ... buttons: open panels sit side by side without gaps, closed ones are out of sight, the width fits
Usage: python3 tools/check_device_logic.py   (from the repository root; exits 1 on a problem)"""
import itertools, json, math, re, shlex, sys

raw = open("m4l/MONO.amxd", "rb").read()
P = json.loads(raw[raw.index(b"{"):raw.rindex(b"}") + 1])["patcher"]
box = {b["box"]["id"]: b["box"] for b in P["boxes"]}
cords = {}
for l in P["lines"]:
    (s, so), (d, di) = l["patchline"]["source"], l["patchline"]["destination"]
    cords.setdefault((s, so), []).append((d, di))
for c in cords.values():                       # Max: right to left, then bottom to top
    c.sort(key=lambda t: (-box[t[0]]["patching_rect"][0], -box[t[0]]["patching_rect"][1]))

def atoms(text):
    out = []
    for t in shlex.split(text):
        try: out.append(int(t))
        except ValueError:
            try: out.append(float(t))
            except ValueError: out.append(t)
    return out

CODE = {}
def expr(text, args):
    t = text.replace("\\,", ",").replace("&&", " and ").replace("||", " or ")
    t = re.sub(r"\$([if])(\d+)", lambda m: "(%s(A[%s]))" % ({"i": "int", "f": "float"}[m.group(1)], int(m.group(2)) - 1), t)
    t = re.sub(r"(?<![/])/(?![/])", "//" if "$f" not in text else "/", t)
    code = CODE.get(text)
    if code is None: code = CODE[text] = compile(t.strip(), "expr", "eval")
    return eval(code, {"A": args, "max": max, "min": min, "int": int, "float": float, "exp": math.exp, "pow": pow, "abs": abs, "log10": math.log10})

class Sim:
    def __init__(self, sinks):
        self.st, self.sinks, self.got = {}, sinks, []
    def out(self, i, o, m):
        for d, di in cords.get((i, o), []): self.send(d, di, m)
    def send(self, i, inlet, m):
        """m: list of atoms, or "bang" """
        if i in self.sinks:
            self.got.append((i, inlet, m)); return
        b = box[i]; st = self.st.setdefault(i, {}); out = lambda o, v: self.out(i, o, v)
        if b["maxclass"] == "message":
            for part in b["text"].split(","): out(0, atoms(part))
            return
        if b["maxclass"] != "newobj": return
        t = atoms(b["text"].split(" ")[0]) + ([] if b["text"].startswith(("expr", "t ")) else atoms(b["text"])[1:])
        op, a = t[0], [v for v in t[1:]]
        num = lambda: m[0]
        if op == "t":
            kinds = b["text"].split()[1:]
            for k in reversed(range(len(kinds))):
                out(k, "bang" if kinds[k] == "b" else [int(m[0])] if kinds[k] == "i" else m)
        elif op == "gate":
            if inlet == 0: st["open"] = num()
            elif st.get("open", a[1] if len(a) > 1 else 0): out(st.get("open", 1) - 1, m)
        elif op == "expr":
            v = st.setdefault("v", [0] * 9)
            if m != "bang": v[inlet:inlet + len(m)] = m
            if inlet == 0:
                r = expr(b["text"][5:], v); out(0, [r if isinstance(r, float) else int(r)])
        elif op == "pak":
            v = st.setdefault("v", list(a)); v[inlet] = num(); out(0, list(v))
        elif op == "change":
            if m[0] == "set": st["v"] = m[1]
            elif st.get("v", a[0]) != num(): st["v"] = num(); out(0, m)
        elif op == "sel":
            if m[0] in a: out(a.index(m[0]), "bang")
            else: out(len(a), m)
        elif op == "unpack":
            for k in reversed(range(len(m))): out(k, [int(m[k]) if isinstance(a[k], int) else float(m[k])])
        elif op == "pack":
            v = st.setdefault("v", list(a)); v[inlet] = num()
            if inlet == 0: out(0, list(v))
        elif op in ("deferlow", "qlim"): out(0, m)
        elif op in ("sprintf", "route", "split"): pass      # the text under a knob
        elif op in ("uzi", "-", "coll"): pass               # rebuilds the menus: not looked at here
        elif op == "prepend": out(0, a + m)
        elif op == "+": out(0, [num() + a[0]])
        elif op in ("i", "f"):
            if inlet == 1: st["v"] = num()
            else:
                if m != "bang": st["v"] = num()
                out(0, [st.get("v", a[0] if a else 0)])
        elif op == "zl":
            kind = a[0]; arg = a[1] if len(a) > 1 and isinstance(a[1], int) else 0
            size = a[a.index("@zlmaxsize") + 1] if "@zlmaxsize" in a else 256
            assert m == "bang" or len(m) <= size, "list of %d atoms in '%s'" % (len(m), b["text"])
            if inlet == 1: st["r"] = m
            elif kind == "len": out(0, [len(m)])
            elif kind == "join": out(0, m + st.get("r", []))
            else:
                n = st["r"][0] if "r" in st else arg
                if kind == "slice":
                    if m[n:]: out(1, m[n:])
                    out(0, m[:n])
                elif kind == "iter":
                    for k in range(0, len(m), n): out(0, m[k:k + n])
                else: raise SystemExit("not simulated: " + b["text"])
        else: raise SystemExit("not simulated: " + b["text"])

bad = []
def find(pred):
    r = [i for i, b in box.items() if pred(b)]
    assert len(r) == 1, r
    return r[0]
is_text = lambda s: (lambda b: b.get("text", "").startswith(s))

# ---- presets
coll = [i for i, b in box.items() if b.get("text", "").startswith("coll ")]
pattr = find(is_text("pattr presetdata"))
defaults = atoms(box[find(lambda b: b.get("text", "").startswith("$1 Init "))]["text"])[2:]
FIRST = 41
MODE, TYPE = 14, 76                                        # places of Filter Mode and Filter Type in a preset
OLD = {15: 12.34567, 1: 0.01234567, 4: 0.01234567, 11: 0.01234567}   # Cutoff and the levels as saved up to 1.0.7 -> "nothing here"
NEW = {15: 109, 1: 110, 11: 111, 4: 112}                    # and where 1.0.8 keeps them, in Hz and dB
UNITS_NV = 114                                              # length of a preset from 1.0.8
def knob_hz(mode, p):                                       # cutoffKnobHz in MonoDSP.hpp
    m = mode % 9
    return min(20000.0, 20 * 1000 ** p if m < 2 else 120 * 19.95 ** p if m < 4 else 28 * math.exp(7.262 * p) if m < 6 else
               2 ** (((((-20.02725 * p + 37.656787) * p - 24.540399) * p + 6.543372) * p + 13.452711) * p + 2.534583) if m == 6 else
               max(7.0, min(11550.0, 268.4 * 2 ** (12.464 * p - 6.232))) if m == 7 else 50 * 300 ** p)
gain_db = lambda g: max(-60.0, 20 * math.log10(max(g, 1e-6)))
def near(a, b): return len(a) == len(b) and all(x == y if isinstance(x, str) or isinstance(y, str) else abs(x - y) <= 1e-6 * max(1, abs(y)) for x, y in zip(a, b))
sim = Sim(set(coll))
# every length released so far (1.0.1, 1.0.3 .. 1.0.9, 1.1.0, 1.2.0), and this one
lengths = [len(defaults), 193, 190, 189, 183, 123, 114, 108, 107, 101, 77, 76, FIRST]
SEMI, CENTS, TUNE, NO_TUNE = 107, 108, 189, 0.01234567   # osc 2's semitones and cents, one value since 1.2.1
STEPS = 43                                                 # Seq Steps: up to 32 before 1.1.0, 16 since
for nv in lengths + [len(defaults), FIRST]:          # also shorter after longer and back
    data = [["P%d" % s] + [s * 1000 + k for k in range(nv)] for s in range(32)]
    for s, d in enumerate(data):
        d[1 + MODE] = s % 9 if s < 27 else s - 5
        if nv > TYPE: d[1 + TYPE] = s // 9 if s < 27 else 0
        for k in OLD: d[1 + k] = OLD[k] if nv >= UNITS_NV else s * 100 / 31 if k == 15 else s * 2 / 31
        if nv > TUNE: d[1 + SEMI] = d[1 + CENTS] = NO_TUNE; d[1 + TUNE] = s - 10.25
        else:
            if nv > SEMI: d[1 + SEMI] = s % 25 - 12
            if nv > CENTS: d[1 + CENTS] = 3 * s - 40
    sim.got = []
    sim.out(pattr, 0, sum(data, []))
    got = {m[0]: m[1:] for _, _, m in sim.got if len(m) > 1}
    want = {s + 1: d + defaults[nv:] for s, d in enumerate(data)}
    for w in want.values():                                # LP / BP / HP moved from Filter Type into Filter Mode
        if w[1 + MODE] < 9: w[1 + MODE] += 9 * w[1 + TYPE]
        w[1 + TYPE] = 0
        w[1 + STEPS] = min(w[1 + STEPS], 16)
        if SEMI < nv <= TUNE:
            w[1 + TUNE] = w[1 + SEMI] + (w[1 + CENTS] * 0.01 if nv > CENTS else 0)
            w[1 + SEMI] = w[1 + CENTS] = NO_TUNE
        if nv < UNITS_NV:
            for k, n in NEW.items():
                w[1 + n] = knob_hz(w[1 + MODE], w[1 + k] * 0.01) if k == 15 else gain_db(w[1 + k])
                w[1 + k] = OLD[k]
    if got.keys() != want.keys() or not all(near(got[k], want[k]) for k in want): bad.append("presets saved with %d values do not restore" % nv)
for n in (1, 32, 32 * FIRST, 32 * (len(defaults) + 2), 32 * (FIRST + 1) + 5):
    sim.got = []
    sim.out(pattr, 0, [0] * n)
    if any(len(m) > 1 for _, _, m in sim.got): bad.append("a damaged list of %d items was accepted" % n)
print("presets: %d values each, saved lists of %d to %d values restore" % (len(defaults), min(lengths), max(lengths)))

# ---- a set from 1.0.4 / 1.0.5 with BP or HP in the old Filter Type control
named = lambda n: find(lambda b: b.get("varname") == n)
fmode, ftype = named("Filter Mode"), named("Filter Type")
for old_mode, old_type, new in ((3, 2, 21), (0, 1, 9), (5, 0, None), (21, 1, 21)):
    sim = Sim({fmode, ftype, find(is_text("vst~"))})
    for d, di in cords[(fmode, 0)]:
        if box[d].get("text") == "i": sim.send(d, di, [old_mode])   # the menu's value, kept for the sum
    sim.got = []; sim.out(ftype, 0, [old_type])
    want = [] if new is None else [(fmode, 0, [new]), (ftype, 0, [0])]
    if sim.got != want: bad.append("old filter type %d with filter %d gives %s" % (old_type, old_mode, sim.got))

# ---- a set from 1.0.7 or older: the old Cutoff and level controls get their saved values, a new set's have none
for name, new, olds in (("Cutoff", "Cutoff Hz", (0.0, 25.0, 61.5, 100.0)), ("Osc Level", "Osc Level dB", (0.0, 1.0, 2.0)),
                        ("Sub Level", "Sub Level dB", (0.0, 0.5)), ("Osc 2 Level", "Osc 2 Level dB", (0.7,))):
    o, n = named(name), named(new)
    none = box[o]["saved_attribute_attributes"]["valueof"]["parameter_initial"][0]
    for mode in range(27) if name == "Cutoff" else (0,):
        sim = Sim({o, n, find(is_text("vst~"))})
        if name == "Cutoff":
            for d, di in cords[(fmode, 0)]:
                if box[d].get("text") == "i": sim.send(d, di, [mode])
        for v in olds + (none,):
            sim.got = []; sim.out(o, 0, [v])
            want = [] if v == none else [(n, [knob_hz(mode, v * 0.01) if name == "Cutoff" else gain_db(v)]), (o, [none])]
            got = [(i, m) for i, _, m in sim.got]
            if [g[0] for g in got] != [w[0] for w in want] or not all(near(g[1], w[1]) for g, w in zip(got, want)):
                bad.append("old %s %g with filter %d gives %s" % (name, v, mode, got))
print("old Cutoff and level values convert to Hz and dB")

# ---- a set from 1.0.7 .. 1.2.0: semitones and cents, in either order, become Osc 2 Tune; a new set's say nothing
semi, cents, tune = named("Osc 2 Semi"), named("Osc 2 Cents"), named("Osc 2 Tune")
for s, c, want in ((7, 25, 7.25), (-12, 0, -12), (0, -30, -0.3), (5, None, 5), (None, None, 0), (24, 100, 24)):
    for order in ((semi, cents), (cents, semi)):
        sim = Sim({semi, cents, tune, find(is_text("vst~"))}); now = 0
        for o in order:
            v = s if o == semi else c
            sim.got = []; sim.out(o, 0, [NO_TUNE if v is None else v])
            for i, _, m in list(sim.got):
                if i == tune: now = m[0]; sim.out(tune, 0, [now])
            if v is not None and (o, 0, [NO_TUNE]) not in sim.got: bad.append("old osc 2 pitch isn't taken away")
        if abs(now - want) > 1e-6: bad.append("old semitones %s and cents %s give %g" % (s, c, now))

# ---- every control shows its own unit in Live's automation: nothing but these may be a bare number
for b in box.values():
    v = b.get("saved_attribute_attributes", {}).get("valueof", {})
    if v.get("parameter_type") in (0, 1) and not v.get("parameter_invisible") and v.get("parameter_unitstyle") in (0, 1, None) and v["parameter_longname"] not in ("Preset Slot", "Seq Steps"):
        bad.append("%s has no unit" % v["parameter_longname"])

# ---- fold modules
this = find(is_text("live.thisdevice"))
scripts = {i for i, b in box.items() if b.get("text") == "thispatcher"}
names = {b["varname"]: b for b in box.values() if "varname" in b}
if len(names) != sum("varname" in b for b in box.values()): bad.append("a scripting name is used twice")
buttons = sorted((i for i, b in box.items() if b.get("varname", "").endswith(" Open")),
                 key=lambda i: box[i]["presentation_rect"][1])
width0 = P["devicewidth"]
sim = Sim(scripts | {this} | {i for i, b in box.items() if b["maxclass"] == "lcd"})
# the panels as drawn: everything right of the closed device, split by the grey module frames
frames = sorted((b for b in box.values() if b["maxclass"] == "panel" and b.get("presentation") and b.get("rounded") == 4
                 and b["presentation_rect"][0] >= width0), key=lambda b: b["presentation_rect"][0])
if len(frames) != len(buttons): bad.append("%d buttons but %d panels" % (len(buttons), len(frames)))
parts = []
for k, f in enumerate(frames):
    x0 = f["presentation_rect"][0]; x1 = frames[k + 1]["presentation_rect"][0] if k + 1 < len(frames) else 1e9
    parts.append([b for b in box.values() if b.get("presentation") and b["presentation_rect"][2] < P["devicewidth"]
                  and b["presentation_rect"][0] < 5000                    # not the knobs that are swapped in OSC
                  and x0 <= b["presentation_rect"][0] + b["presentation_rect"][2] / 2 < x1])
# the tabs of ENVELOPES move by themselves
pages = {n for n in names if n.startswith("page_")} | {"%s %s" % (e, k) for e in ("Amp", "Filter", "Pitch") for k in
         ("Attack", "Decay", "Sustain", "Release", "Attack Curve", "Decay Curve")} | {"Pitch Env Depth"}
parts = [[b for b in q if b.get("varname") not in pages] for q in parts]
pos = {}
rect = lambda b: pos.get(b.get("varname"), b["presentation_rect"])
states = list(itertools.product((0, 1), repeat=len(buttons)))
state, width = [0] * len(buttons), width0
for target in states + states[::-1] + states[1::2] + states[::2]:
    for k, v in enumerate(target):
        if state[k] == v: continue
        state[k] = v; sim.got = []
        sim.out(buttons[k], 0, [v])
        for i, _, m in sim.got:
            if i == this: assert m[0] == "setwidth"; width = m[1]
            elif m[0] == "script":
                assert m[1] == "sendbox" and m[3] == "presentation_rect" and m[2] in names, m
                pos[m[2]] = m[4:]
        x = width0
        for j, f in enumerate(frames):
            r, home = rect(f), f["presentation_rect"]
            off = r[0] - home[0]
            if any(abs(rect(b)[0] - b["presentation_rect"][0] - off) > 0.01 or list(rect(b)[1:]) != list(b["presentation_rect"][1:]) for b in parts[j]):
                bad.append("panel %d comes apart in state %s" % (j + 1, state))
            if state[j]:
                if abs(r[0] - x) > 0.01: bad.append("panel %d is at %g, not %g, in state %s" % (j + 1, r[0], x, state))
                x = r[0] + r[2] + 4
            elif sum(state) and r[0] < width: bad.append("closed panel %d is in view in state %s" % (j + 1, state))
        if abs(width - x) > 0.01: bad.append("width %g, not %g, in state %s" % (width, x, state))
print("fold modules: %s, %d states checked" % (", ".join(box[b]["varname"] for b in buttons), len(states)))

# ---- ENVELOPES: one tab in view while open, none while closed
where = lambda n: pos.get(n, names[n]["presentation_rect"])[0]
tab = named("Envelope Tab"); x0 = names["Amp Attack"]["presentation_rect"][0]
for target, t in [(o, t) for o in (0, 1, 1, 0, 1) for t in (0, 1, 2, 0, 2)]:
    sim.got = []; sim.out(buttons[0], 0, [target]); sim.out(tab, 0, [t])
    for i, _, m in sim.got:
        if m[0] == "script": pos[m[2]] = m[4:]
    for k, e in enumerate(("Amp", "Filter", "Pitch")):
        for n, dx in ((e + " Attack", 0), (e + " Release", 123)):
            if (where(n) == x0 + dx) != bool(target and t == k) or not (where(n) == x0 + dx or where(n) > 5000):
                bad.append("%s is at %g with the panel %s and tab %d" % (n, where(n), "open" if target else "closed", t))
print("envelope tabs checked")

# ---- OSC and OSC 2: with a Plaits wave its knobs stand where others are otherwise, and back again
for menu_name, first, pairs in (("Wave", 12, (("Tune", "O1 Harmonics"), ("Velocity Sens", "O1 Timbre"), ("Osc Phase", "O1 Morph"), ("Sub Level dB", "O1 Aux"))),
                                ("Osc 2 Wave", 13, (("Osc 2 Tune", "O2 Harmonics"), ("Osc 2 Beat", "O2 Timbre")))):
    home = [list(names[a]["presentation_rect"]) for a, _ in pairs]
    sim = Sim(scripts | {find(is_text("vst~"))} | {i for i, b in box.items() if b["maxclass"].startswith("live.")})
    at = {b["varname"]: list(b["presentation_rect"]) for b in box.values() if b.get("presentation") and b.get("varname")}
    for w in (0, first, first + 1, 35, first - 1, 3, 20, 0):
        sim.got = []; sim.out(named(menu_name), 0, [w])
        for i, _, m in sim.got:
            if m[0] == "script": at[m[2]] = m[4:]
        for (own, plaits), h in zip(pairs, home):
            seen, gone = (plaits, own) if w >= first else (own, plaits)
            if at[seen] != h or at[gone][0] < 5000: bad.append("%s %d: %s is at %s, %s at %s" % (menu_name, w, seen, at[seen], gone, at[gone]))
        if menu_name != "Wave":
            for n in ("O2 Morph", "O2 Aux"):
                m, d = at[n], at["Osc 2 Detune"]
                if (m[0] < 5000) != (w >= first) or (m[0] < d[0] + d[2] and d[0] < m[0] + m[2]): bad.append("wave %d: %s at %s, DETUNE at %s" % (w, n, m, d))
print("osc 1 and osc 2 knobs swap with the Plaits waves")

for b in sorted(set(bad)): print("FAIL:", b)
sys.exit(1 if bad else 0)
